#!/usr/bin/env python3
"""Pack stripped Paradee-8M checkpoints + config.json into a zero-copy 64-byte-aligned .p8m binary.

Format (P8M1):
  [0..4]   b"P8M1"
  [4..8]   u32 LE: n_voices
  [8..12]  u32 LE: json_len
  [12..16] u32 LE: data_offset (64-byte aligned)
  [16..16+json_len] UTF-8 JSON header:
    {
      "voices": ["af_heart", "zf_023"],
      "vocab": { "<phoneme>": <id>, ... },
      "tensors": {
        "<name>": { "dtype": "f32"|"i8", "shape": [...], "offset": u64, "nbytes": u64, "scale_offset": u64? }
      }
    }
  [data_offset..] 64-byte aligned raw tensor payloads (i8 per-output-channel + f32 scales, f32 biases/norms)

Usage (repo root):
  python scripts/native_g2p/pack_p8m.py \
      --text checkpoints/baseline_v1.2/text_side.pt \
      --dec checkpoints/baseline_v1.2/decoder.pt \
      --config checkpoints/baseline_v1.2/config.json \
      --out .tmp/native/paradee_v12.p8m
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys
import warnings

import numpy as np
import torch
from torch.nn.utils import remove_weight_norm
from torch.nn.utils.parametrize import is_parametrized, remove_parametrizations

warnings.filterwarnings("ignore")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "vendor", "paradee", "training", "scripts"))


def strip_weight_norm(m):
    for x in m.modules():
        try:
            remove_weight_norm(x)
        except Exception:
            pass
        if is_parametrized(x, "weight"):
            try:
                remove_parametrizations(x, "weight", leave_parametrized=True)
            except Exception:
                pass


def align64(n: int) -> int:
    return (n + 63) & ~63


def pack(text_ckpt: str, dec_ckpt: str, config_path: str, out_path: str, fp32: bool = False) -> dict:
    from student import TextStudent
    from vhead import VDecoder

    cfg = json.load(open(config_path, encoding="utf-8"))
    voices = list(cfg["voices"])
    vocab = dict(cfg["vocab"])
    assert len(vocab) == 171, f"AGENTS.md #1: expected 171 vocab symbols, got {len(vocab)}"

    ts = TextStudent("s+mlp", n_voices=len(voices)).eval()
    ts.load_state_dict(torch.load(text_ckpt, map_location="cpu")["model"])
    vd = VDecoder(head="v2", dim=160, blocks=4, n_voices=len(voices)).eval()
    vd.load_state_dict(torch.load(dec_ckpt, map_location="cpu")["model"])
    strip_weight_norm(ts)
    strip_weight_norm(vd)

    raw_tensors = {}
    for k, v in ts.state_dict().items():
        if k.startswith("bert.pooler."):
            continue
        raw_tensors["ts." + k] = v.detach().cpu().contiguous().float().numpy()
    for k, v in vd.state_dict().items():
        if k in ("head.window", "head.M", "head.wb", "head.Mb"):
            continue
        raw_tensors["vd." + k] = v.detach().cpu().contiguous().float().numpy()

    payload = bytearray()
    index = {}
    n_i8 = n_f32 = total_params = 0

    for name in sorted(raw_tensors.keys()):
        arr = raw_tensors[name]
        total_params += arr.size
        if (not fp32) and arr.ndim >= 2 and arr.size >= 1024 and not name.endswith(".style"):
            rows = arr.shape[0]
            flat = arr.reshape(rows, -1)
            sc = np.abs(flat).max(axis=1) / 127.0
            sc[sc == 0] = 1.0
            q = np.clip(np.round(flat / sc[:, None]), -127, 127).astype(np.int8)

            off_q = align64(len(payload))
            payload.extend(b"\x00" * (off_q - len(payload)))
            qb = q.tobytes()
            payload.extend(qb)

            off_s = align64(len(payload))
            payload.extend(b"\x00" * (off_s - len(payload)))
            sb = sc.astype("<f4").tobytes()
            payload.extend(sb)

            index[name] = {
                "dtype": "i8",
                "shape": list(arr.shape),
                "offset": off_q,
                "nbytes": len(qb),
                "scale_offset": off_s,
            }
            n_i8 += 1
        else:
            off = align64(len(payload))
            payload.extend(b"\x00" * (off - len(payload)))
            fb = arr.astype("<f4").tobytes()
            payload.extend(fb)
            index[name] = {
                "dtype": "f32",
                "shape": list(arr.shape),
                "offset": off,
                "nbytes": len(fb),
            }
            n_f32 += 1

    header_obj = {
        "voices": voices,
        "vocab": vocab,
        "tensors": index,
    }
    meta_bytes = json.dumps(header_obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    data_offset = align64(16 + len(meta_bytes))
    header = struct.pack("<4sIII", b"P8M1", len(voices), len(meta_bytes), data_offset)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(header)
        f.write(meta_bytes)
        f.write(b"\x00" * (data_offset - 16 - len(meta_bytes)))
        f.write(payload)

    sz = os.path.getsize(out_path)
    sha = hashlib.sha256(open(out_path, "rb").read()).hexdigest()
    return {
        "path": out_path,
        "bytes": sz,
        "sha256": sha,
        "voices": voices,
        "vocab_len": len(vocab),
        "active_params": total_params,
        "tensors": len(index),
        "n_i8": n_i8,
        "n_f32": n_f32,
    }


def main():
    ap = argparse.ArgumentParser(description="Pack Paradee-8M checkpoints into zero-copy .p8m binary.")
    ap.add_argument("--text", default=os.path.join(ROOT, "checkpoints", "baseline_v1.2", "text_side.pt"))
    ap.add_argument("--dec", default=os.path.join(ROOT, "checkpoints", "baseline_v1.2", "decoder.pt"))
    ap.add_argument("--config", default=os.path.join(ROOT, "checkpoints", "baseline_v1.2", "config.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, ".tmp", "native", "paradee_v12.p8m"))
    ap.add_argument("--fp32", action="store_true", help="Keep all weights in f32 (reference build)")
    args = ap.parse_args()

    info = pack(args.text, args.dec, args.config, args.out, fp32=args.fp32)
    print(f"Packed {info['path']}: {info['bytes']:,d} B ({info['bytes']/1e6:.3f} MB)  sha256={info['sha256'][:12]}")
    print(f"  voices={info['voices']}  vocab={info['vocab_len']}  params={info['active_params']:,d}  "
          f"tensors={info['tensors']} ({info['n_i8']} i8, {info['n_f32']} f32)")


if __name__ == "__main__":
    main()
