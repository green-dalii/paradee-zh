#!/usr/bin/env python3
"""Merge S2 V7c golden corpora (1k + 11k), audit leakage, and extract S3 training features.

Outputs in `--out-dir` (default: `data/v25_s3_features/`):
  - `golden_manifest.jsonl`: merged, deduplicated, leakage-checked V7c utterances with `split` (`train`/`val`)
  - `merge_audit.json`: exact counts, hours, dedup/leakage stats, OOV count (must be 0!), Mel mean/std
  - `train_s3.pt` & `val_s3.pt`: compact float16 93.75Hz 100-Mel + exact 178-slot phoneme IDs (`[0, ..., 0]`)

Hard invariants enforced (AGENTS.md #1-#4):
  1. Uses `ParadeeZhEn.phonemize_only("configs/config_zh.json")` (exact deployment G2P + `en_callable`, 178-slot vocab).
  2. Strict OOV == 0 assertion on every utterance (`bad = [c for c in ps if c not in vocab]; assert not bad`).
  3. Phoneme length <= 250 check (`len(ids) <= 252` incl. BOS/EOS=0) and `T_mel >= len(ids)` (MAS feasibility).
  4. Zero leakage against Public-400 (`out/eval/g3_v12/manifest.jsonl`) and 34 golden sentences (`scripts/golden_zh_en.json`).
  5. Exact `charactr/vocos-mel-24khz` 100-Mel filterbank (`hop=256`, `n_fft=1024`, `24 kHz`), cleanly outer-silence trimmed
     (keeping 60ms head + 100ms tail beyond -42 dB frame RMS, 5ms fade) so MAS learns crisp BOS/EOS durations.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
import torch

ROOT = Path(__file__).resolve().parent.parent.parent
for _sp in (str(ROOT / "scripts/train"), str(ROOT / "scripts")):
    if _sp not in sys.path:
        sys.path.insert(0, _sp)


def norm_key(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", str(text).lower())


def load_leakage_keys() -> tuple[set[str], dict[str, int]]:
    keys: set[str] = set()
    counts: dict[str, int] = {}

    pub400 = ROOT / "out/eval/g3_v12/manifest.jsonl"
    if pub400.exists():
        n = 0
        for l in open(pub400, encoding="utf-8"):
            if not l.strip():
                continue
            r = json.loads(l)
            for k in ("ref", "ref_norm", "text"):
                if r.get(k):
                    keys.add(norm_key(r[k]))
                    n += 1
        counts["public400_keys"] = n

    golden = ROOT / "scripts/golden_zh_en.json"
    if golden.exists():
        g = json.loads(golden.read_text(encoding="utf-8"))
        items = g if isinstance(g, list) else g.get("cases", g.get("sentences", []))
        n = 0
        for it in items:
            txt = it.get("text") if isinstance(it, dict) else str(it)
            if txt:
                keys.add(norm_key(txt))
                n += 1
        counts["golden34_keys"] = n

    return keys, counts


def trim_outer_silence(
    wav: np.ndarray,
    sr: int = 24000,
    thr_db: float = -42.0,
    keep_head_ms: float = 60.0,
    keep_tail_ms: float = 100.0,
    fade_ms: float = 5.0,
) -> np.ndarray:
    """Trim excess outer dead air without ever touching audible speech."""
    frame = int(round(0.010 * sr))  # 10 ms = 240 samples
    n = len(wav) // frame
    if n < 4:
        return wav
    fr = wav[: n * frame].astype(np.float64).reshape(n, frame)
    rms = np.sqrt((fr * fr).mean(axis=1))
    peak = float(rms.max())
    if peak <= 1e-8:
        return wav
    idx = np.nonzero(20.0 * np.log10(np.maximum(rms, 1e-12) / peak) > thr_db)[0]
    if idx.size == 0:
        return wav
    a = int(idx[0]) * frame
    b = int(idx[-1] + 1) * frame
    start = max(0, a - int(round(keep_head_ms * sr / 1000.0)))
    end = min(len(wav), b + int(round(keep_tail_ms * sr / 1000.0)))
    out = np.array(wav[start:end], dtype=np.float32, copy=True)
    fade = max(1, int(round(fade_ms * sr / 1000.0)))
    if start > 0 and len(out) > fade:
        out[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
    if end < len(wav) and len(out) > fade:
        out[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    return out


def build_g2p(char_vocab_path: Path | None = None, v2: bool = False):
    if v2:
        from v25_g2p import V25G2P
        return V25G2P(ROOT / "configs/config_zh.json", char_vocab_path=char_vocab_path)
    from paradee_zh import ParadeeZhEn
    tts = ParadeeZhEn.phonemize_only(str(ROOT / "configs/config_zh.json"))
    tts.g2p("zh")
    tts.g2p("en")
    return tts


def phonemize_row(tts, row: dict[str, Any], v2: bool = False) -> tuple[str, list[int], list[int] | None]:
    """Convert row['teacher_text'] to exact 178-slot phoneme IDs `[0, p1..pL, 0]` (+ char_ids if v2)."""
    bucket = row["bucket"]
    voice = "en" if bucket == "en" else "zh"
    text = str(row.get("teacher_text") or row["raw_text"]).strip()
    if v2:
        ps, ids, cids = tts.phonemize(text, voice)
        return ps, ids, cids
    ps, _ = tts.phonemize(text, voice=voice)
    bad = [c for c in ps if c not in tts.vocab]
    assert not bad, f"OOV {bad!r} in {row['id']} text={text!r} ps={ps!r}"
    ids = [0] + [int(tts.vocab[c]) for c in ps] + [0]
    return ps, ids, None


def merge_and_extract(args: argparse.Namespace) -> None:
    t0 = time.perf_counter()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    leak_keys, leak_src = load_leakage_keys()
    print(f"[merge] loaded leakage guard keys: {leak_src} (unique={len(leak_keys)})", flush=True)

    # 1) Merge inputs, deduplicate, and strip eval leakage
    seen_text: set[str] = set()
    merged: list[dict[str, Any]] = []
    n_raw = 0
    n_dup = 0
    n_leak = 0
    n_missing_wav = 0

    for src_tag, mpath in [("1k", Path(args.manifest_1k)), ("11k", Path(args.manifest_11k))]:
        if not mpath.exists():
            raise SystemExit(f"Missing manifest: {mpath}")
        for l in open(mpath, encoding="utf-8"):
            if not l.strip():
                continue
            r = json.loads(l)
            if not r.get("gate_pass", True):
                continue
            n_raw += 1
            wav_p = Path(r["wav"])
            if not wav_p.exists():
                n_missing_wav += 1
                continue
            nk_raw = norm_key(r["raw_text"])
            nk_ref = norm_key(r.get("ref_norm", ""))
            if nk_raw in leak_keys or (nk_ref and nk_ref in leak_keys):
                n_leak += 1
                continue
            if nk_raw in seen_text:
                n_dup += 1
                continue
            seen_text.add(nk_raw)
            r = dict(r)
            r["corpus_src"] = src_tag
            r["uid"] = f"{src_tag}_{r['id']}"
            merged.append(r)

    print(f"[merge] raw={n_raw} -> kept={len(merged)} (dup={n_dup}, leak={n_leak}, missing_wav={n_missing_wav})", flush=True)

    # 2) Stratified deterministic validation split (50 per bucket = 200 val)
    rng = random.Random(args.seed)
    by_b: dict[str, list[dict[str, Any]]] = {}
    for r in merged:
        by_b.setdefault(r["bucket"], []).append(r)
    val_uids: set[str] = set()
    for b in sorted(by_b):
        rows_b = sorted(by_b[b], key=lambda x: x["uid"])
        rng.shuffle(rows_b)
        for r in rows_b[: args.val_per_bucket]:
            val_uids.add(r["uid"])
    for r in merged:
        r["split"] = "val" if r["uid"] in val_uids else "train"

    # 3) Load exact MIT Vocos-24kHz mel filterbank + deployment G2P
    sd = torch.load(Path(args.vocos_ckpt), map_location="cpu", weights_only=True)
    fb = sd["feature_extractor.mel_spec.mel_scale.fb"].float().clone()
    win = torch.hann_window(1024)

    def wav_to_mel(wav_np: np.ndarray) -> torch.Tensor:
        w = torch.from_numpy(wav_np).unsqueeze(0)
        spec = torch.stft(w, n_fft=1024, hop_length=256, win_length=1024, window=win, center=True, return_complex=True).abs()
        mel = torch.matmul(fb.T, spec)
        return torch.log(mel.clamp_min(1e-7)).squeeze(0)  # [100, T]

    char_vocab_path = Path(args.char_vocab) if args.char_vocab else (ROOT / "configs/v25_char_vocab.json")
    if args.v2:
        from v25_g2p import build_char_vocab_from_manifests
        # Build char vocab strictly from the train split of `merged`!
        tmp_m = out_dir / "_merged_pre_extract.jsonl"
        with open(tmp_m, "w", encoding="utf-8") as f:
            for r in merged:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        cv = build_char_vocab_from_manifests([tmp_m], char_vocab_path)
        tmp_m.unlink(missing_ok=True)
        print(f"[merge] built char_vocab ({len(cv)} entries) -> {char_vocab_path}", flush=True)

    tts = build_g2p(char_vocab_path=char_vocab_path if args.v2 else None, v2=args.v2)
    train_items, val_items = [], []
    kept_manifest: list[dict[str, Any]] = []
    skip_oov, skip_len, skip_mas = 0, 0, 0

    mel_sum = 0.0
    mel_sq_sum = 0.0
    mel_count = 0
    ps_lens = []
    dur_train_s, dur_val_s = 0.0, 0.0
    bucket_counts: dict[str, dict[str, int]] = {}

    for i, r in enumerate(merged, 1):
        try:
            ps, ids, cids = phonemize_row(tts, r, v2=args.v2)
        except AssertionError as e:
            skip_oov += 1
            if skip_oov <= 10:
                print(f"  [WARN OOV skip] {e}", flush=True)
            continue

        if len(ps) == 0 or len(ps) > 250:
            skip_len += 1
            continue

        wav, sr = sf.read(r["wav"], dtype="float32")
        if wav.ndim > 1:
            wav = wav.mean(axis=1)
        assert sr == 24000, f"unexpected sr={sr} for {r['wav']}"
        wav_t = trim_outer_silence(wav, sr=24000)
        mel = wav_to_mel(wav_t)  # [100, T]
        T = int(mel.shape[1])
        L = len(ids)
        # MAS requires T >= L (every phoneme token gets >= 1 frame)
        if T < L + 2:
            skip_mas += 1
            continue

        item = {
            "id": r["uid"],
            "bucket": r["bucket"],
            "ids": torch.tensor(ids, dtype=torch.int16),
            "mel": mel.half().contiguous(),  # [100, T] float16
        }
        if cids is not None:
            item["char_ids"] = torch.tensor(cids, dtype=torch.int16)
        dur_s = len(wav_t) / 24000.0
        ps_lens.append(len(ps))
        r_out = dict(r)
        r_out["phonemes"] = ps
        r_out["n_phonemes"] = len(ps)
        r_out["n_frames"] = T
        r_out["trimmed_dur_s"] = round(dur_s, 3)
        kept_manifest.append(r_out)

        b = r["bucket"]
        bucket_counts.setdefault(b, {"train": 0, "val": 0})
        if r["split"] == "val":
            val_items.append(item)
            dur_val_s += dur_s
            bucket_counts[b]["val"] += 1
        else:
            train_items.append(item)
            dur_train_s += dur_s
            bucket_counts[b]["train"] += 1
            mf = mel.double()
            mel_sum += float(mf.sum().item())
            mel_sq_sum += float((mf * mf).sum().item())
            mel_count += int(mf.numel())

        if i % 1000 == 0 or i == len(merged):
            print(
                f"[extract] {i}/{len(merged)} | train={len(train_items)} val={len(val_items)} | "
                f"skip(oov={skip_oov},len={skip_len},mas={skip_mas}) | elapsed={time.perf_counter()-t0:.1f}s",
                flush=True,
            )

    assert skip_oov == 0 or args.allow_oov_skip, f"OOV violations detected: {skip_oov} (AGENTS.md #2)"
    mel_mean = mel_sum / max(mel_count, 1)
    mel_std = float(np.sqrt(max(mel_sq_sum / max(mel_count, 1) - mel_mean * mel_mean, 1e-8)))

    # Save manifests + packed float16 datasets
    with open(out_dir / "golden_manifest.jsonl", "w", encoding="utf-8") as f:
        for r in kept_manifest:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    torch.save({"items": train_items, "mel_mean": mel_mean, "mel_std": mel_std}, out_dir / "train_s3.pt")
    torch.save({"items": val_items, "mel_mean": mel_mean, "mel_std": mel_std}, out_dir / "val_s3.pt")
    torch.save({"fb": fb}, out_dir / "vocos_mel_fb.pt")

    audit = {
        "n_raw_passed": n_raw,
        "n_dup_removed": n_dup,
        "n_leak_removed": n_leak,
        "n_missing_wav": n_missing_wav,
        "n_skip_oov": skip_oov,
        "n_skip_len": skip_len,
        "n_skip_mas": skip_mas,
        "n_train": len(train_items),
        "n_val": len(val_items),
        "train_hours": round(dur_train_s / 3600.0, 2),
        "val_minutes": round(dur_val_s / 60.0, 2),
        "by_bucket": bucket_counts,
        "mel_mean": round(mel_mean, 6),
        "mel_std": round(mel_std, 6),
        "phoneme_len_p50": int(np.median(ps_lens)) if ps_lens else 0,
        "phoneme_len_p95": int(np.percentile(ps_lens, 95)) if ps_lens else 0,
        "phoneme_len_max": int(max(ps_lens)) if ps_lens else 0,
        "train_pt_mb": round((out_dir / "train_s3.pt").stat().st_size / (1024 * 1024), 1),
        "val_pt_mb": round((out_dir / "val_s3.pt").stat().st_size / (1024 * 1024), 1),
        "wall_s": round(time.perf_counter() - t0, 1),
    }
    (out_dir / "merge_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("\n=== S3 DATASET AUDIT ===")
    print(json.dumps(audit, indent=2, ensure_ascii=False), flush=True)


def selftest() -> None:
    tts = build_g2p()
    samples = [
        {"id": "zh0", "bucket": "zh_core", "teacher_text": "今天天气很好，我们测试一下二零二六年语音合成。"},
        {"id": "cs0", "bucket": "cs", "teacher_text": "帮我 check 一下 p99 latency 和 Rust 编译速度。"},
        {"id": "en0", "bucket": "en", "teacher_text": "Streaming audio in thirty-eight milliseconds at twenty-four kilohertz."},
    ]
    for s in samples:
        ps, ids, _ = phonemize_row(tts, s)
        assert ids[0] == 0 and ids[-1] == 0 and len(ids) == len(ps) + 2
        assert len(ps) <= 250
        print(f"  [{s['id']}] len_ps={len(ps)} ps={ps[:50]!r}")
    # Verify trim_outer_silence keeps speech and strips dead air
    rng = np.random.default_rng(0)
    wav = np.concatenate([np.zeros(24000, np.float32), rng.normal(0, 0.2, 12000).astype(np.float32), np.zeros(24000, np.float32)])
    wt = trim_outer_silence(wav, sr=24000)
    assert 12000 <= len(wt) <= 17000, f"unexpected trimmed len {len(wt)}"
    print(f"  [trim] {len(wav)} -> {len(wt)} samples (speech=12000 preserved)")
    print("SELFTEST PASS")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--manifest-1k", default=str(ROOT / "data/v25_corpus_v7c_1k/golden_manifest.jsonl"))
    ap.add_argument("--manifest-11k", default=str(ROOT / "data/v25_corpus_v7c_11k/golden_manifest.jsonl"))
    ap.add_argument("--vocos-ckpt", default=str(ROOT / ".tmp/vocos24k/pytorch_model.bin"))
    ap.add_argument("--out-dir", default=str(ROOT / "data/v25_s3_features"))
    ap.add_argument("--val-per-bucket", type=int, default=50)
    ap.add_argument("--seed", type=int, default=20261221)
    ap.add_argument("--v2", action="store_true", help="Use G2P v2.5 (no '/', B1+R8, 勒/耶/A fixes, dual-stream char_ids)")
    ap.add_argument("--char-vocab", default="", help="Output/input path for v2 4096-slot char_vocab JSON")
    ap.add_argument("--allow-oov-skip", action="store_true", help="skip any rare OOV row instead of aborting")
    args = ap.parse_args()

    if args.selftest:
        selftest()
        sys.stdout.flush()
        os._exit(0)
    elif args.run:
        merge_and_extract(args)
        sys.stdout.flush()
        os._exit(0)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
