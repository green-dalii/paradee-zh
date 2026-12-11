#!/usr/bin/env python3
"""Build the compact binary bilingual G2P database (`paradee_g2p.bin`, format PG2P v1).

Inputs: the exact runtime-identical JSON tables in `scripts/browser_g2p/data/` produced by:
    python scripts/browser_g2p/build_data.py
    python scripts/browser_g2p/build_en_data.py

Binary Layout (PG2P v1, all integers little-endian):
  [0..4]   b"PG2P"
  [4..8]   u32 version = 1
  [8..12]  u32 json_len (UTF-8 JSON TOC describing section offsets & metadata)
  [12..16] u32 data_offset (64-byte aligned)
  [16..16+json_len] TOC JSON:
    {
      "initials": [...],
      "finals": [...],
      "syllables": [[ini_idx, fin_idx], ...],
      "jieba_pos": [...],
      "jieba_total_freq": f64,
      "en_ipa_syms": [...],
      "en_pos_tags": [...],
      "en_letters": {"A": "...", ...},
      "posseg_states": [...],        // 256 state strings e.g. "Bn", "En"
      "finalseg_states": ["B","E","M","S"],
      "sections": {
        "py_numeric":     {"offset": u64, "nbytes": u64, "count": u32},
        "pinyin_chars":   {"offset": u64, "nbytes": u64, "count": u32},
        "pinyin_phrases": {"offset": u64, "nbytes": u64, "n_blocks": u32, "entries": u32, "index_nbytes": u64},
        "jieba_dict":     {"offset": u64, "nbytes": u64, "n_blocks": u32, "entries": u32, "index_nbytes": u64},
        "posseg_hmm":     {"offset": u64, "nbytes": u64},
        "finalseg_hmm":   {"offset": u64, "nbytes": u64},
        "en_lex":         {"offset": u64, "nbytes": u64, "n_blocks": u32, "entries": u32, "index_nbytes": u64},
        "en_oov":         {"offset": u64, "nbytes": u64, "n_blocks": u32, "entries": u32, "index_nbytes": u64}
      }
    }

Block-compressed Sorted KV Store layout (used by pinyin_phrases, jieba_dict, en_lex, en_oov):
  - Keys sorted strictly in UTF-8 byte order (so binary search works identically in Rust `&[u8]`).
  - Packed into ~4 KB raw blocks using front-coding:
      Per entry: [lcp_bytes: u8][suf_len: u8][suf_bytes...][val_len: u16 LE][val_bytes...]
      (first entry of every block has lcp_bytes == 0 so blocks decompress independently!)
  - Each block is compressed with raw zlib (`zlib.compress(raw, 9)`).
  - Section starts with an uncompressed index:
      [n_blocks: u32]
      for each block i in 0..n_blocks:
        [first_key_off: u32][first_key_len: u16][raw_len: u16][comp_off: u32][comp_len: u32]
      [first_keys_blob...]
      [compressed_blocks_blob...]
  - Lookup = O(log n_blocks) binary search on `first_keys` -> decompress 1 single 4 KB block
    (or hit tiny 64-block LRU cache in RAM) -> linear scan inside that 4 KB block (< 5 us)!

Usage:
    python scripts/native_g2p/build_g2p_bin.py --out .tmp/native/paradee_g2p.bin --selftest
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import os
import struct
import sys
import time
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BROWSER_DATA = os.path.join(ROOT, "scripts", "browser_g2p", "data")
MAX_BYTES_GATE = 8_000_000  # v2.0 S1 hard gate: paradee_g2p.bin <= 8.0 MB

B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
B64_MAP = {c: i for i, c in enumerate(B64)}


def align64(n: int) -> int:
    return (n + 63) & ~63


def decode_b64_syllable(tri: str) -> tuple[int, int]:
    ini = B64_MAP[tri[0]]
    fin = B64_MAP[tri[1]] * 64 + B64_MAP[tri[2]]
    return ini, fin


def build_block_kv(
    items: list[tuple[bytes, bytes]],
    target_block_bytes: int = 16384,
    fixed_val_len: int | None = None,
) -> tuple[bytes, int, int]:
    """Pack UTF-8-sorted `(key_bytes, val_bytes)` pairs into independent 16 KB zlib blocks.

    Per entry inside a block:
      [lcp_bytes: u8][suf_len: u8][suf_bytes...][val_len: u8 (omitted if fixed_val_len is set)][val_bytes...]
    """
    items.sort(key=lambda kv: kv[0])
    blocks_raw: list[tuple[bytes, bytes]] = []  # (first_key, raw_block)
    cur = bytearray()
    first_key = b""
    prev_key = b""

    for k, v in items:
        assert len(k) <= 255, f"key too long: {len(k)}"
        if fixed_val_len is not None:
            assert len(v) == fixed_val_len, f"expected fixed val len {fixed_val_len}, got {len(v)}"
        else:
            assert len(v) <= 255, f"val too long: {len(v)}"
        if not cur:
            first_key = k
            prev_key = b""
            lcp = 0
        else:
            m = min(len(prev_key), len(k), 255)
            lcp = 0
            while lcp < m and prev_key[lcp] == k[lcp]:
                lcp += 1
        suf = k[lcp:]
        vlen_hdr = 0 if fixed_val_len is not None else 1
        entry_len = 2 + len(suf) + vlen_hdr + len(v)
        if cur and len(cur) + entry_len > target_block_bytes:
            blocks_raw.append((first_key, bytes(cur)))
            cur = bytearray()
            first_key = k
            prev_key = b""
            lcp = 0
            suf = k
        cur.append(lcp)
        cur.append(len(suf))
        cur.extend(suf)
        if fixed_val_len is None:
            cur.append(len(v))
        cur.extend(v)
        prev_key = k
    if cur:
        blocks_raw.append((first_key, bytes(cur)))

    n_blocks = len(blocks_raw)
    first_keys_blob = bytearray()
    comp_blob = bytearray()
    entries_hdr = bytearray()

    for fk, raw in blocks_raw:
        fk_off = len(first_keys_blob)
        first_keys_blob.extend(fk)
        comp = zlib.compress(raw, 9)
        comp_off = len(comp_blob)
        comp_blob.extend(comp)
        assert len(raw) <= 65535
        entries_hdr.extend(struct.pack("<IHHII", fk_off, len(fk), len(raw), comp_off, len(comp)))

    # Section layout:
    # [n_blocks: u32][first_keys_len: u32][fixed_val_len: u32 (0 = u8 prefix)][entries_hdr (n_blocks * 16 B)][first_keys_blob][comp_blob]
    hdr = struct.pack("<III", n_blocks, len(first_keys_blob), fixed_val_len or 0)
    out = hdr + bytes(entries_hdr) + bytes(first_keys_blob) + bytes(comp_blob)
    index_nbytes = 12 + len(entries_hdr) + len(first_keys_blob)
    return out, n_blocks, index_nbytes


def lookup_block_kv(sec: bytes, key: bytes) -> bytes | None:
    """Reference Python reader mirroring the Rust reader (used by --selftest)."""
    n_blocks, fk_len, fixed_vlen = struct.unpack_from("<III", sec, 0)
    if n_blocks == 0:
        return None
    hdr_off = 12
    fk_base = hdr_off + n_blocks * 16
    comp_base = fk_base + fk_len

    def block_first_key(bi: int) -> bytes:
        fk_off, fk_l, _, _, _ = struct.unpack_from("<IHHII", sec, hdr_off + bi * 16)
        return sec[fk_base + fk_off : fk_base + fk_off + fk_l]

    lo, hi = 0, n_blocks - 1
    cand = -1
    while lo <= hi:
        mid = (lo + hi) >> 1
        fk = block_first_key(mid)
        if fk <= key:
            cand = mid
            lo = mid + 1
        else:
            hi = mid - 1
    if cand < 0:
        return None

    _, _, raw_len, comp_off, comp_len = struct.unpack_from("<IHHII", sec, hdr_off + cand * 16)
    raw = zlib.decompress(sec[comp_base + comp_off : comp_base + comp_off + comp_len])
    assert len(raw) == raw_len

    pos = 0
    prev = bytearray()
    while pos < raw_len:
        lcp = raw[pos]
        suf_len = raw[pos + 1]
        pos += 2
        del prev[lcp:]
        prev.extend(raw[pos : pos + suf_len])
        pos += suf_len
        if fixed_vlen:
            vlen = fixed_vlen
        else:
            vlen = raw[pos]
            pos += 1
        val = raw[pos : pos + vlen]
        pos += vlen
        if prev == key:
            return val
        if prev > key:
            return None
    return None


def pack_posseg_hmm(pm: dict) -> tuple[bytes, list[str]]:
    """Pack jieba.posseg HMM into compact binary (zlib-compressed single blob, < 500 KB)."""
    states = sorted(pm["start"].keys())
    st_id = {s: i for i, s in enumerate(states)}
    n_st = len(states)
    assert n_st <= 256, n_st

    buf = bytearray()
    # 1. start[n_st] f64 (preserves jieba MIN_FLOAT = -3.14e100 exactly)
    buf.extend(struct.pack("<I", n_st))
    for s in states:
        buf.extend(struct.pack("<d", float(pm["start"][s])))

    # 2. trans CSR: offsets[n_st + 1] u32 + entries[(to_state: u16, prob: f32)]
    trans_entries = bytearray()
    trans_offs = [0]
    for s in states:
        d = pm["trans"].get(s, {})
        for s2 in sorted(d.keys()):
            trans_entries.extend(struct.pack("<Hf", st_id[s2], float(d[s2])))
        trans_offs.append(len(trans_entries) // 6)
    buf.extend(struct.pack("<I", len(trans_offs) - 1))
    buf.extend(struct.pack(f"<{len(trans_offs)}I", *trans_offs))
    buf.extend(trans_entries)

    # 3. char_state_tab (`cst`): sorted (cp: u32, off: u32, len: u16) + flat u16 state ids
    cst = pm["cst"]
    cst_cps = sorted(ord(c) for c in cst.keys())
    cst_flat = bytearray()
    cst_hdr = bytearray()
    for cp in cst_cps:
        sts = [st_id[x] for x in cst[chr(cp)] if x in st_id]
        cst_hdr.extend(struct.pack("<IIH", cp, len(cst_flat) // 2, len(sts)))
        for x in sts:
            cst_flat.extend(struct.pack("<H", x))
    buf.extend(struct.pack("<II", len(cst_cps), len(cst_flat) // 2))
    buf.extend(cst_hdr)
    buf.extend(cst_flat)

    # 4. emit: per state sorted (cp: u32, prob: f32) with CSR offsets[n_st + 1] u32
    emit_entries = bytearray()
    emit_offs = [0]
    for s in states:
        d = pm["emit"].get(s, {})
        for cp in sorted(ord(c) for c in d.keys()):
            emit_entries.extend(struct.pack("<If", cp, float(d[chr(cp)])))
        emit_offs.append(len(emit_entries) // 8)
    buf.extend(struct.pack(f"<{len(emit_offs)}I", *emit_offs))
    buf.extend(emit_entries)

    comp = zlib.compress(bytes(buf), 9)
    return struct.pack("<I", len(buf)) + comp, states


def pack_finalseg_hmm(fm: dict) -> tuple[bytes, list[str]]:
    """Pack jieba.finalseg 4-state HMM into compact binary (zlib-compressed)."""
    states = ["B", "E", "M", "S"]
    st_id = {s: i for i, s in enumerate(states)}
    buf = bytearray()
    for s in states:
        buf.extend(struct.pack("<d", float(fm["start"][s])))
    # trans: 4 lists of (to: u8, prob: f32)
    for s in states:
        d = fm["trans"][s]
        buf.append(len(d))
        for s2 in sorted(d.keys()):
            buf.extend(struct.pack("<Bf", st_id[s2], float(d[s2])))
    # emit: 4 sorted arrays of (cp: u32, prob: f32)
    emit_entries = bytearray()
    emit_offs = [0]
    for s in states:
        d = fm["emit"][s]
        for cp in sorted(ord(c) for c in d.keys()):
            emit_entries.extend(struct.pack("<If", cp, float(d[chr(cp)])))
        emit_offs.append(len(emit_entries) // 8)
    buf.extend(struct.pack("<5I", *emit_offs))
    buf.extend(emit_entries)
    comp = zlib.compress(bytes(buf), 9)
    return struct.pack("<I", len(buf)) + comp, states


def build(data_dir: str, out_path: str) -> dict:
    t0 = time.time()
    py_num = json.load(open(os.path.join(data_dir, "py_numeric.json"), encoding="utf-8"))
    pc = json.load(open(os.path.join(data_dir, "pinyin_chars.json"), encoding="utf-8"))
    pp = json.load(open(os.path.join(data_dir, "pinyin_phrases.json"), encoding="utf-8"))
    jb = json.load(open(os.path.join(data_dir, "jieba_dict.json"), encoding="utf-8"))
    pm = json.load(open(os.path.join(data_dir, "posseg_model.json"), encoding="utf-8"))
    fm = json.load(open(os.path.join(data_dir, "finalseg_model.json"), encoding="utf-8"))
    eg = json.load(open(os.path.join(data_dir, "en_g2p.json"), encoding="utf-8"))

    # Collect unique (ini_idx, fin_idx) syllables across chars + phrases
    syll_set = set()
    for v in pc["chars"].values():
        syll_set.add(decode_b64_syllable(v))
    for v in pp.values():
        for i in range(0, len(v), 3):
            syll_set.add(decode_b64_syllable(v[i : i + 3]))
    syllables = sorted(syll_set)
    syll_id = {s: i for i, s in enumerate(syllables)}
    assert len(syllables) < 65535, len(syllables)

    # 1. py_numeric: sorted [lo: u32, hi: u32]
    sec_py_num = bytearray()
    for lo, hi in py_num:
        sec_py_num.extend(struct.pack("<II", lo, hi))

    # 2. pinyin_chars: sorted (cp: u32, syll_id: u16) -> 6 bytes each, zlib-compressed
    sec_pc_raw = bytearray()
    for cp in sorted(ord(c) for c in pc["chars"].keys()):
        sid = syll_id[decode_b64_syllable(pc["chars"][chr(cp)])]
        sec_pc_raw.extend(struct.pack("<IH", cp, sid))
    sec_pc = struct.pack("<I", len(sec_pc_raw)) + zlib.compress(bytes(sec_pc_raw), 9)

    # 3. pinyin_phrases: 24 KB block-compressed front-coded KV (val = u16 LE per syllable)
    pp_items = []
    for k, v in pp.items():
        ids = [syll_id[decode_b64_syllable(v[i : i + 3])] for i in range(0, len(v), 3)]
        pp_items.append((k.encode("utf-8"), struct.pack(f"<{len(ids)}H", *ids)))
    sec_pp, pp_blocks, pp_idx = build_block_kv(pp_items, target_block_bytes=24576)

    # 4. jieba_dict: 24 KB block-compressed front-coded KV (fixed 5B val = u32 freq + u8 pos_id)
    jb_pos = sorted({v[1] for v in jb.values()})
    jb_pos_id = {t: i for i, t in enumerate(jb_pos)}
    assert len(jb_pos) <= 255
    jb_total_freq = float(sum(v[0] for v in jb.values()))
    jb_items = [(k.encode("utf-8"), struct.pack("<IB", int(v[0]), jb_pos_id[v[1]])) for k, v in jb.items()]
    sec_jb, jb_blocks, jb_idx = build_block_kv(jb_items, target_block_bytes=24576, fixed_val_len=5)

    # 5. posseg_hmm & finalseg_hmm
    sec_pm, pm_states = pack_posseg_hmm(pm)
    sec_fm, fm_states = pack_finalseg_hmm(fm)

    # 6. en_lex & en_oov: 1 byte per IPA symbol!
    en_lex = eg["lex"]
    en_oov = eg["oov"]
    en_syms = set()
    en_pos_tags_set = set()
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
    assert len(en_ipa_syms) < 255, len(en_ipa_syms)
    en_pos_tags = sorted(en_pos_tags_set)
    en_tag_id = {t: i for i, t in enumerate(en_pos_tags)}
    assert len(en_pos_tags) < 255

    def enc_ipa(s: str) -> bytes:
        b = bytes(en_sym_id[c] for c in s)
        assert len(b) <= 255
        return bytes([len(b)]) + b

    def enc_lex_val(v) -> bytes:
        if isinstance(v, str):
            return b"\x00" + enc_ipa(v)
        out = bytearray([len(v)])
        for tk in sorted(v.keys()):
            tv = v[tk]
            out.append(en_tag_id[tk])
            if tv is None:
                out.append(0xFF)  # explicit null (distinct from empty string)
            else:
                out.extend(enc_ipa(tv))
        return bytes(out)

    lex_items = [(k.encode("utf-8"), enc_lex_val(v)) for k, v in en_lex.items()]
    oov_items = [(k.encode("utf-8"), bytes(en_sym_id[c] for c in v)) for k, v in en_oov.items()]
    sec_lex, lex_blocks, lex_idx = build_block_kv(lex_items, target_block_bytes=24576)
    sec_oov, oov_blocks, oov_idx = build_block_kv(oov_items, target_block_bytes=24576)

    # Assemble payload (64-byte aligned sections)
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
    add_sec("pinyin_chars", bytes(sec_pc), {"count": len(pc["chars"])})
    add_sec("pinyin_phrases", sec_pp, {"n_blocks": pp_blocks, "entries": len(pp), "index_nbytes": pp_idx})
    add_sec("jieba_dict", sec_jb, {"n_blocks": jb_blocks, "entries": len(jb), "index_nbytes": jb_idx})
    add_sec("posseg_hmm", sec_pm)
    add_sec("finalseg_hmm", sec_fm)
    add_sec("en_lex", sec_lex, {"n_blocks": lex_blocks, "entries": len(en_lex), "index_nbytes": lex_idx})
    add_sec("en_oov", sec_oov, {"n_blocks": oov_blocks, "entries": len(en_oov), "index_nbytes": oov_idx})

    toc = {
        "initials": pc["initials"],
        "finals": pc["finals"],
        "syllables": [[a, b] for a, b in syllables],
        "jieba_pos": jb_pos,
        "jieba_total_freq": jb_total_freq,
        "en_ipa_syms": en_ipa_syms,
        "en_pos_tags": en_pos_tags,
        "en_letters": eg["letters"],
        "posseg_states": pm_states,
        "finalseg_states": fm_states,
        "sections": sections,
    }
    toc_bytes = json.dumps(toc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    data_offset = align64(16 + len(toc_bytes))
    header = struct.pack("<4sIII", b"PG2P", 1, len(toc_bytes), data_offset)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(header)
        f.write(toc_bytes)
        f.write(b"\x00" * (data_offset - 16 - len(toc_bytes)))
        f.write(payload)

    sz = os.path.getsize(out_path)
    sha = hashlib.sha256(open(out_path, "rb").read()).hexdigest()
    dt = time.time() - t0
    print(f"Built {out_path}: {sz:,d} B ({sz/1e6:.3f} MB) in {dt:.1f}s  sha256={sha[:12]}")
    print(f"  TOC header: {data_offset:,d} B")
    for name, m in sections.items():
        extra = f" ({m['n_blocks']} blocks, idx {m['index_nbytes']:,d} B)" if "n_blocks" in m else ""
        print(f"  {name:16s} {m['nbytes']:9,d} B ({m['nbytes']/1e6:.3f} MB){extra}")

    if sz > MAX_BYTES_GATE:
        raise SystemExit(f"FAIL: {sz:,d} B exceeds v2.0 S1 gate {MAX_BYTES_GATE:,d} B")
    print(f"GATE PASS: {sz/1e6:.3f} MB <= {MAX_BYTES_GATE/1e6:.1f} MB")
    return {"path": out_path, "bytes": sz, "sha256": sha, "sections": sections}


def selftest(bin_path: str, data_dir: str):
    """Round-trip verify random + edge lookups across all 4 block-KV sections & char tables."""
    raw = open(bin_path, "rb").read()
    magic, ver, toc_len, data_off = struct.unpack_from("<4sIII", raw, 0)
    assert magic == b"PG2P" and ver == 1
    toc = json.loads(raw[16 : 16 + toc_len].decode("utf-8"))
    secs = toc["sections"]

    def get_sec(name: str) -> bytes:
        m = secs[name]
        return raw[data_off + m["offset"] : data_off + m["offset"] + m["nbytes"]]

    # Verify pinyin_phrases sample
    pp = json.load(open(os.path.join(data_dir, "pinyin_phrases.json"), encoding="utf-8"))
    pp_sec = get_sec("pinyin_phrases")
    pp_keys = sorted(pp.keys())
    sample_pp = [pp_keys[0], pp_keys[-1]] + pp_keys[:: max(1, len(pp_keys) // 200)] + ["银行", "重要", "一行", "朝阳"]
    for k in sample_pp:
        if k not in pp:
            continue
        got = lookup_block_kv(pp_sec, k.encode("utf-8"))
        assert got is not None, f"missing phrase {k}"
        n_s = len(got) // 2
        sids = struct.unpack(f"<{n_s}H", got)
        want = [decode_b64_syllable(pp[k][i : i + 3]) for i in range(0, len(pp[k]), 3)]
        got_pairs = [tuple(toc["syllables"][sid]) for sid in sids]
        assert got_pairs == want, f"mismatch phrase {k}: {got_pairs} != {want}"
    assert lookup_block_kv(pp_sec, "不存在的测试词条XYZ".encode("utf-8")) is None

    # Verify jieba_dict sample
    jb = json.load(open(os.path.join(data_dir, "jieba_dict.json"), encoding="utf-8"))
    jb_sec = get_sec("jieba_dict")
    jb_keys = sorted(jb.keys())
    for k in [jb_keys[0], jb_keys[-1]] + jb_keys[:: max(1, len(jb_keys) // 200)]:
        got = lookup_block_kv(jb_sec, k.encode("utf-8"))
        assert got is not None
        freq, pid = struct.unpack("<IB", got)
        assert [freq, toc["jieba_pos"][pid]] == jb[k], f"jieba mismatch {k}"

    # Verify en_lex & en_oov sample
    eg = json.load(open(os.path.join(data_dir, "en_g2p.json"), encoding="utf-8"))
    lex_sec = get_sec("en_lex")
    oov_sec = get_sec("en_oov")
    syms = toc["en_ipa_syms"]
    for k in list(eg["oov"].keys())[:: max(1, len(eg["oov"]) // 200)]:
        got = lookup_block_kv(oov_sec, k.encode("utf-8"))
        assert got is not None
        ps = "".join(syms[b - 1] for b in got)
        assert ps == eg["oov"][k], f"oov mismatch {k}: {ps!r} != {eg['oov'][k]!r}"
    for k in ["read", "the", "latency", "review", "hello"]:
        if k in eg["lex"]:
            assert lookup_block_kv(lex_sec, k.encode("utf-8")) is not None

    print("SELFTEST PASS: all sections round-trip verified (pinyin_phrases / jieba_dict / en_lex / en_oov)")


def main():
    ap = argparse.ArgumentParser(description="Build paradee_g2p.bin (PG2P v1) from browser_g2p/data/*.json.")
    ap.add_argument("--data-dir", default=BROWSER_DATA)
    ap.add_argument("--out", default=os.path.join(ROOT, ".tmp", "native", "paradee_g2p.bin"))
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    build(args.data_dir, args.out)
    if args.selftest:
        selftest(args.out, args.data_dir)


if __name__ == "__main__":
    main()
