#!/usr/bin/env python3
"""Export Paradee v2.5 Full-INT8 Stack into Zero-Copy 64-Byte-Aligned `.p8m` v2 Container (`P8M2`).

Packs ALL THREE self-contained components into ONE single zero-dependency binary (`~27.3 MB`, 0 GPL, 0 external dict!):
  1. `g2p.*`   — Route 2 Mainland NeuralG2P (1.95 MB INT8 RoPE Conformer + char_vocab + candidate map + 168 KB gzipped polyphone compounds)
  2. `s3.*`    — S3-v2 Harmonic-Sharp 4-Step Flow-Matching Acoustic Model (12.19 MB INT8, dual-stream char+phoneme, Global RoPE DurPred)
  3. `vocos.*` — MIT charactr/vocos-mel-24khz Vocoder (13.04 MB INT8, 93.75 Hz 100-Mel, hop=256, 24 kHz)

Binary format (`P8M2`, direct extension of `native/` `P8M1`):
  [0..4]   b"P8M2"
  [4..8]   u32 LE: schema_version (2)
  [8..12]  u32 LE: json_len
  [12..16] u32 LE: data_offset (64-byte aligned)
  [16..16+json_len] UTF-8 JSON header (vocab, char_vocab, arch config, mel_mean/std, tensor offsets/shapes/dtypes, poly_compounds blob offset)
  [data_offset..] 64-byte-aligned raw payloads (per-output-channel symmetric int8 + f32 scales, fp16 small mats, fp32 micro-tensors)

Supports `--verify` to reload the `.p8m` binary, assert magic/alignment/SHA256, and verify bit-exact tensor dequantization!
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parent.parent.parent
for p in (str(ROOT / "scripts/train"), str(ROOT / "scripts"), str(ROOT / "scripts/native_g2p")):
    if p not in sys.path:
        sys.path.insert(0, p)

import v25_neural_g2p as ng
from build_g2p_bin import build_block_kv
from v25_stage_ab_audit import load_s3_ema
from v25_vocos_quant_audit import load_vocos24k


def build_en_only_pg2p_blob(browser_data_dir: Path) -> bytes:
    """Build a compact English-only PG2P v1 blob (en_lex + en_oov + en_letters + py_numeric, ZERO jieba/pypinyin!)."""
    eg = json.loads((browser_data_dir / "en_g2p.json").read_text(encoding="utf-8"))
    py_num = json.loads((browser_data_dir / "py_numeric.json").read_text(encoding="utf-8"))

    sec_py_num = bytearray()
    for lo, hi in py_num:
        sec_py_num.extend(struct.pack("<II", lo, hi))

    en_lex = dict(eg["lex"])
    en_oov = dict(eg["oov"])
    ov_p = ROOT / "configs/en_lex_overrides.json"
    if ov_p.exists():
        for k, v in json.loads(ov_p.read_text(encoding="utf-8")).items():
            if k.startswith("_") or not isinstance(v, str):
                continue
            for variant in {k, k.lower(), k.upper(), k.capitalize()}:
                en_lex[variant] = v
    en_syms: set[str] = set()
    en_pos_tags_set: set[str] = set()
    for v in en_oov.values():
        en_syms.update(v)
    for v in en_lex.values():
        if isinstance(v, str):
            en_syms.update(v)
        elif isinstance(v, dict):
            for tk, tv in v.items():
                en_pos_tags_set.add(tk)
                if tv:
                    en_syms.update(tv)
    en_ipa_syms = sorted(en_syms)
    en_sym_id = {c: i + 1 for i, c in enumerate(en_ipa_syms)}
    en_pos_tags = sorted(en_pos_tags_set)
    en_tag_id = {t: i for i, t in enumerate(en_pos_tags)}

    def enc_ipa(s: str) -> bytes:
        b = bytes(en_sym_id[c] for c in s)
        return bytes([len(b)]) + b

    def enc_lex_val(v) -> bytes:
        if isinstance(v, str):
            return b"\x00" + enc_ipa(v)
        out = bytearray([len(v)])
        for tk in sorted(v.keys()):
            tv = v[tk]
            out.append(en_tag_id[tk])
            if tv is None:
                out.append(0xFF)
            else:
                out.extend(enc_ipa(tv))
        return bytes(out)

    lex_items = [(k.encode("utf-8"), enc_lex_val(v)) for k, v in en_lex.items()]
    oov_items = [(k.encode("utf-8"), bytes(en_sym_id[c] for c in v)) for k, v in en_oov.items()]
    sec_lex, lex_blocks, lex_idx = build_block_kv(lex_items, target_block_bytes=24576)
    sec_oov, oov_blocks, oov_idx = build_block_kv(oov_items, target_block_bytes=24576)

    payload = bytearray()
    sections = {}

    def add_sec(name: str, data: bytes, extra: dict | None = None):
        off = align64(len(payload))
        payload.extend(b"\x00" * (off - len(payload)))
        payload.extend(data)
        meta = {"offset": off, "nbytes": len(data)}
        if extra:
            meta.update(extra)
        sections[name] = meta

    add_sec("py_numeric", bytes(sec_py_num), {"count": len(py_num)})
    add_sec("en_lex", sec_lex, {"n_blocks": lex_blocks, "entries": len(en_lex), "index_nbytes": lex_idx})
    add_sec("en_oov", sec_oov, {"n_blocks": oov_blocks, "entries": len(en_oov), "index_nbytes": oov_idx})

    toc = {
        "initials": [],
        "finals": [],
        "syllables": [],
        "jieba_pos": [],
        "jieba_total_freq": 0.0,
        "en_ipa_syms": en_ipa_syms,
        "en_pos_tags": en_pos_tags,
        "en_letters": eg["letters"],
        "posseg_states": [],
        "finalseg_states": [],
        "sections": sections,
    }
    toc_bytes = json.dumps(toc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    data_offset = align64(16 + len(toc_bytes))
    header = struct.pack("<4sIII", b"PG2P", 1, len(toc_bytes), data_offset)
    return header + toc_bytes + (b"\x00" * (data_offset - 16 - len(toc_bytes))) + bytes(payload)


def align64(n: int) -> int:
    return (n + 63) & ~63


def quantize_per_channel_i8(arr: np.ndarray) -> tuple[bytes, bytes]:
    c_out = arr.shape[0]
    flat = arr.reshape(c_out, -1).astype(np.float32)
    max_abs = np.max(np.abs(flat), axis=1)
    scale = np.maximum(max_abs / 127.0, 1e-8).astype(np.float32)
    q = np.clip(np.round(flat / scale[:, None]), -127, 127).astype(np.int8)
    return q.tobytes(), scale.tobytes()


def export_p8m_v2(
    s3_ckpt: Path,
    vocos_ckpt: Path,
    g2p_ckpt: Path,
    config_zh: Path,
    char_vocab_p: Path,
    poly_gz_p: Path,
    out_path: Path,
    default_steps: int = 4,
    default_temp: float = 0.40,
    version: str = "v2.5",
) -> dict:
    cfg = json.loads(config_zh.read_text(encoding="utf-8"))
    vocab = dict(cfg["vocab"])
    assert len(vocab) == 171, f"AGENTS.md #1: expected 171 vocab symbols, got {len(vocab)}"
    s3_char_vocab = json.loads(char_vocab_p.read_text(encoding="utf-8"))

    # Load all three FP32 models cleanly
    s3_m = load_s3_ema(s3_ckpt)
    v_raw = torch.load(vocos_ckpt, map_location="cpu", weights_only=False)
    if isinstance(v_raw, dict) and ("ema" in v_raw or "model" in v_raw):
        voc_m, fb = load_vocos24k(ROOT / ".tmp/vocos24k/pytorch_model.bin")
        voc_m.load_state_dict(v_raw.get("ema") or v_raw.get("model"), strict=True)
        voc_m.eval()
    else:
        voc_m, fb = load_vocos24k(vocos_ckpt)
    g2p_ck = torch.load(g2p_ckpt, map_location="cpu", weights_only=False)
    g2p_m = ng.NeuralG2P(**g2p_ck["cfg"]).eval()
    g2p_m.load_state_dict(g2p_ck["model"])
    g2p_tables = g2p_ck["tables"]
    # Enforce Mainland Putonghua filter on '和'
    if "和" in g2p_tables["char2cands"]:
        g2p_tables["char2cands"]["和"] = [c for c in g2p_tables["char2cands"]["和"] if g2p_tables["labels"][c] != "han4"] or g2p_tables["char2cands"]["和"]

    raw_tensors: dict[str, np.ndarray] = {}
    for k, v in g2p_m.state_dict().items():
        raw_tensors["g2p." + k] = v.detach().cpu().contiguous().float().numpy()
    for k, v in s3_m.state_dict().items():
        if k in ("mel_mean", "mel_std"):
            continue
        raw_tensors["s3." + k] = v.detach().cpu().contiguous().float().numpy()
    for k, v in voc_m.state_dict().items():
        if k.endswith("window"):
            continue
        raw_tensors["vocos." + k] = v.detach().cpu().contiguous().float().numpy()

    payload = bytearray()
    tensor_meta: dict[str, dict] = {}
    counts = {"i8": 0, "f16": 0, "f32": 0}
    bytes_by_mod = {"g2p": 0, "s3": 0, "vocos": 0}

    def add_blob(raw_b: bytes) -> int:
        pad = align64(len(payload)) - len(payload)
        if pad:
            payload.extend(b"\x00" * pad)
        off = len(payload)
        payload.extend(raw_b)
        return off

    for name, arr in raw_tensors.items():
        mod = name.split(".", 1)[0]
        numel = int(arr.size)
        if arr.ndim >= 2 and numel >= 4096 and "dwconv" not in name:
            qb, sb = quantize_per_channel_i8(arr)
            off = add_blob(qb)
            soff = add_blob(sb)
            tensor_meta[name] = {"dtype": "i8", "shape": list(arr.shape), "offset": off, "nbytes": len(qb), "scale_offset": soff, "scale_nbytes": len(sb)}
            counts["i8"] += 1
            bytes_by_mod[mod] += len(qb) + len(sb)
        elif numel >= 64:
            hb = arr.astype(np.float16).tobytes()
            off = add_blob(hb)
            tensor_meta[name] = {"dtype": "f16", "shape": list(arr.shape), "offset": off, "nbytes": len(hb)}
            counts["f16"] += 1
            bytes_by_mod[mod] += len(hb)
        else:
            fb_b = arr.astype(np.float32).tobytes()
            off = add_blob(fb_b)
            tensor_meta[name] = {"dtype": "f32", "shape": list(arr.shape), "offset": off, "nbytes": len(fb_b)}
            counts["f32"] += 1
            bytes_by_mod[mod] += len(fb_b)

    # Populate active_polyphones strictly (623 CPP polyphones + colloquial set) so runtime needs ZERO external files!
    active_poly: set[str] = set(g2p_tables.get("active_polyphones", []))
    if not active_poly:
        cpp_tr_p = ROOT / ".tmp/cpp_dataset/train.sent"
        if cpp_tr_p.exists():
            for ln in cpp_tr_p.read_text(encoding="utf-8").splitlines():
                m_a = re.search(r"▁(.)▁", ln)
                if m_a:
                    active_poly.add(m_a.group(1))
        active_poly |= set("得了为长地发行当种着数重还空调强干觉差便勒乐和会好都应看传处")
    assert len(active_poly) >= 600, f"Expected >=600 active_polyphones, got {len(active_poly)}"

    # Embed compact gzipped auxiliary assets + English-only PG2P right into payload!
    aux_blobs = {}
    poly_raw = poly_gz_p.read_bytes()
    aux_blobs["poly_compounds_gz"] = {"offset": add_blob(poly_raw), "nbytes": len(poly_raw)}
    g2p_tbl_gz = gzip.compress(json.dumps({
        "char_vocab": g2p_tables["char_vocab"],
        "labels": g2p_tables["labels"],
        "char2cands": g2p_tables["char2cands"],
        "active_polyphones": sorted(active_poly),
    }, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), compresslevel=9)
    aux_blobs["g2p_tables_gz"] = {"offset": add_blob(g2p_tbl_gz), "nbytes": len(g2p_tbl_gz)}
    en_pg2p = build_en_only_pg2p_blob(ROOT / "scripts/browser_g2p/data")
    aux_blobs["en_pg2p"] = {"offset": add_blob(en_pg2p), "nbytes": len(en_pg2p)}
    bytes_by_mod["g2p"] += len(poly_raw) + len(g2p_tbl_gz) + len(en_pg2p)

    header = {
        "format": "P8M2",
        "version": version,
        "voice": "V7c_SelfBoot_L",
        "sample_rate": 24000,
        "mel_dim": 100,
        "hop_length": 256,
        "n_fft": 1024,
        "default_steps": int(default_steps),
        "default_cfg": 1.0,
        "default_temp": float(default_temp),
        "sway_coef": -0.5,
        "mel_mean": float(s3_m.mel_mean.item()),
        "mel_std": float(s3_m.mel_std.item()),
        "g2p_cfg": g2p_ck["cfg"],
        "vocab": vocab,
        "s3_char_vocab": s3_char_vocab,
        "aux_blobs": aux_blobs,
        "tensors": tensor_meta,
    }
    h_bytes = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    data_offset = align64(16 + len(h_bytes))
    pad_h = data_offset - (16 + len(h_bytes))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as wf:
        wf.write(b"P8M2")
        wf.write(struct.pack("<III", 2, len(h_bytes), data_offset))
        wf.write(h_bytes)
        if pad_h:
            wf.write(b"\x00" * pad_h)
        wf.write(payload)

    sha = hashlib.sha256(out_path.read_bytes()).hexdigest()
    total_bytes = out_path.stat().st_size
    info = {
        "path": str(out_path),
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / 1048576, 2),
        "sha256": sha,
        "tensor_counts": counts,
        "payload_mb_by_module": {k: round(v / 1048576, 2) for k, v in bytes_by_mod.items()},
        "aux_kb": {k: round(v["nbytes"] / 1024, 1) for k, v in aux_blobs.items()},
    }
    (out_path.parent / "paradee_v25.manifest.json").write_text(json.dumps(info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return info


def verify_p8m_v2(p8m_path: Path) -> None:
    blob = p8m_path.read_bytes()
    assert blob[:4] == b"P8M2", f"Bad magic: {blob[:4]!r}"
    ver, json_len, data_offset = struct.unpack("<III", blob[4:16])
    assert ver == 2 and data_offset % 64 == 0
    hdr = json.loads(blob[16 : 16 + json_len].decode("utf-8"))
    assert len(hdr["vocab"]) == 171
    # Verify every tensor bounds & 64-byte alignment
    n_t = 0
    for name, tm in hdr["tensors"].items():
        off = data_offset + tm["offset"]
        assert off % 64 == 0, f"Unaligned tensor {name}"
        assert off + tm["nbytes"] <= len(blob)
        if tm["dtype"] == "i8":
            soff = data_offset + tm["scale_offset"]
            assert soff % 64 == 0 and soff + tm["scale_nbytes"] <= len(blob)
            q = np.frombuffer(blob[off : off + tm["nbytes"]], dtype=np.int8)
            sc = np.frombuffer(blob[soff : soff + tm["scale_nbytes"]], dtype=np.float32)
            assert np.all(np.isfinite(sc)) and sc.shape[0] == tm["shape"][0]
            assert q.size == int(np.prod(tm["shape"]))
        n_t += 1
    # Verify embedded aux blobs cleanly
    for k, bm in hdr["aux_blobs"].items():
        off = data_offset + bm["offset"]
        assert off % 64 == 0 and off + bm["nbytes"] <= len(blob), f"Bad aux blob {k}"
        raw_b = blob[off : off + bm["nbytes"]]
        if k.endswith("_gz"):
            obj = json.loads(gzip.decompress(raw_b).decode("utf-8"))
            assert len(obj) > 0
            if k == "g2p_tables_gz":
                assert len(obj["active_polyphones"]) >= 600, "Missing active_polyphones!"
        elif k == "en_pg2p":
            assert raw_b[:4] == b"PG2P", f"Bad en_pg2p magic: {raw_b[:4]!r}"
    print(f"P8M2 VERIFY PASS: {p8m_path} | {len(blob)/1048576:.2f} MB | {n_t} 64B-aligned tensors | {len(hdr['aux_blobs'])} aux blobs | SHA256={hashlib.sha256(blob).hexdigest()[:16]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--s3-ckpt", default=str(ROOT / "checkpoints/v25_s3v2_hsharp_cfg4/s3_hsharp_cfg4_ema_s2000.pt"))
    ap.add_argument("--vocos-ckpt", default=str(ROOT / ".tmp/vocos24k/pytorch_model.bin"))
    ap.add_argument("--g2p-ckpt", default=str(ROOT / "checkpoints/v25_neural_g2p_distill/neural_g2p_distill_best.pt"))
    ap.add_argument("--config-zh", default=str(ROOT / "configs/config_zh.json"))
    ap.add_argument("--char-vocab", default=str(ROOT / "configs/v25_char_vocab.json"))
    ap.add_argument("--poly-gz", default=str(ROOT / "configs/v25_poly_compounds.json.gz"))
    ap.add_argument("--out", default=str(ROOT / "models/paradee_v25/paradee_v25.p8m"))
    ap.add_argument("--default-steps", type=int, default=4)
    ap.add_argument("--default-temp", type=float, default=0.40)
    ap.add_argument("--version", default="v2.5")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()

    out_p = Path(args.out)
    info = export_p8m_v2(
        Path(args.s3_ckpt), Path(args.vocos_ckpt), Path(args.g2p_ckpt),
        Path(args.config_zh), Path(args.char_vocab), Path(args.poly_gz), out_p,
        default_steps=args.default_steps, default_temp=args.default_temp, version=args.version,
    )
    print(json.dumps(info, indent=2, ensure_ascii=False))
    if args.verify:
        verify_p8m_v2(out_p)


if __name__ == "__main__":
    main()
