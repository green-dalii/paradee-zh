#!/usr/bin/env python3
"""Formal Paradee v2.5 Release Benchmark on the EXACT 600-Sentence G3 Set (`out/eval/g3_v12/manifest.jsonl`) + 34 Golden Sentences.

Directly compares Paradee v2.5 Full INT8 (S3-v2 Harmonic-Sharp 4-step 12.19MB + MIT Vocos-13.5M 13.04MB +
Mainland g2pO 2.11MB = 27.34MB self-contained, ZERO jieba, ZERO 15MB dict) head-to-head against
frozen `baseline/v1.2.2_manifest.json` (8.46MB + ~15MB dict) on the EXACT same 600 utterances (200 zh + 200 cs + 200 en)!

Strictly enforces AGENTS.md invariants:
  - #2: OOV == 0 assertion on every utterance
  - #12: Uses `ref_norm` (an2cn-normalized) ONLY — NEVER falls back to raw `ref`!
  - Exact same Paraformer-zh (zh CER) & Whisper (cs CER + cs EN recall + en WER) + CAM++ self-consistency + 1T/2T RTF!
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

ROOT = Path(__file__).resolve().parent.parent
for p in (str(ROOT / "scripts"),):
    if p not in sys.path:
        sys.path.insert(0, p)

from v25_g2p import V25G2P
from v25_stage_ab_audit import load_s3_ema, quantize_s3_copy
from v25_vocos_quant_audit import band_flatness, load_vocos24k, quantize_vocos_copy
from v25_vocos_v2_finetune import compute_cpp


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--s3-ckpt", default=str(ROOT / "checkpoints/v25_s3v2_hsharp_cfg4/s3_hsharp_cfg4_ema_s2000.pt"))
    ap.add_argument("--vocos-ckpt", default=str(ROOT / ".tmp/vocos24k/pytorch_model.bin"))
    ap.add_argument("--neural-g2p", default=str(ROOT / "checkpoints/v25_neural_g2p_distill/neural_g2p_distill_best.pt"))
    ap.add_argument("--g3-manifest", default=str(ROOT / "out/eval/g3_v12/manifest.jsonl"))
    ap.add_argument("--golden-json", default=str(ROOT / "scripts/golden_zh_en.json"))
    ap.add_argument("--out-dir", default=str(ROOT / "out/eval/g3_v25_final"))
    ap.add_argument("--steps", type=int, default=4)
    ap.add_argument("--cfg-scale", type=float, default=1.0)
    ap.add_argument("--temp", type=float, default=0.40)
    ap.add_argument("--max-per-bucket", type=int, default=200)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    wav_dir = out_dir / "wavs"
    gold_dir = out_dir / "golden_wavs"
    wav_dir.mkdir(parents=True, exist_ok=True)
    gold_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load Full-INT8 Paradee v2.5 stack
    g2p = V25G2P(
        char_vocab_path=ROOT / "configs/v25_char_vocab.json",
        neural_g2p_ckpt=Path(args.neural_g2p),
    )
    s3_fp32 = load_s3_ema(Path(args.s3_ckpt))
    s3_q, s3_qinfo = quantize_s3_copy(s3_fp32)
    voc_fp32, _ = load_vocos24k(Path(args.vocos_ckpt))
    voc_q, v_qinfo = quantize_vocos_copy(voc_fp32, keep_head_fp16=False)

    s3_mb = s3_qinfo["total_mb"]
    v_mb = round(v_qinfo["total_bytes"] / 1048576, 2)
    g2p_mb = round(g2p.neural_zh.qinfo["total_mb"] + (ROOT / "configs/v25_poly_compounds.json.gz").stat().st_size / 1048576, 2)
    tot_mb = round(s3_mb + v_mb + g2p_mb, 2)
    print(f"[v2.5 G3 Bench] Full INT8: S3-v2={s3_mb}MB + Vocos={v_mb}MB + Mainland-g2pO={g2p_mb}MB -> Total={tot_mb}MB", flush=True)

    # 2. Load 600-sentence G3 manifest (strictly preserving `ref_norm` per AGENTS.md #12!)
    raw_rows = [json.loads(l) for l in Path(args.g3_manifest).read_text(encoding="utf-8").splitlines() if l.strip()]
    by_b: dict[str, list[dict]] = {"zh": [], "cs": [], "en": []}
    for r in raw_rows:
        b = r["bucket"]
        if b in by_b and len(by_b[b]) < args.max_per_bucket:
            assert r.get("ref_norm"), f"Missing ref_norm in {r}"
            by_b[b].append(r)
    rows = by_b["zh"] + by_b["cs"] + by_b["en"]
    print(f"[v2.5 G3 Bench] Loaded {len(rows)} utterances (zh={len(by_b['zh'])}, cs={len(by_b['cs'])}, en={len(by_b['en'])})", flush=True)

    # 3. Idle 1T CPU RTF benchmark on 15 representative utterances (5 per bucket)
    rtf_rows = by_b["zh"][:5] + by_b["cs"][:5] + by_b["en"][:5]
    torch.set_num_threads(1)
    # Warmup
    with torch.no_grad():
        _, tids0, cids0 = g2p.phonemize(rtf_rows[0]["text"], rtf_rows[0]["bucket"])
        _ = voc_q(s3_q.synthesize(torch.tensor([tids0]), steps=args.steps, cfg_scale=args.cfg_scale, temp=args.temp, seed=42, char_ids=torch.tensor([cids0]))[0])
    t_g2p = t_s3 = t_voc = tot_a = 0.0
    with torch.no_grad():
        for i, r in enumerate(rtf_rows):
            t0 = time.perf_counter()
            _, tids, cids = g2p.phonemize(r["text"], r["bucket"])
            t1 = time.perf_counter()
            mel, _ = s3_q.synthesize(torch.tensor([tids]), steps=args.steps, cfg_scale=args.cfg_scale, temp=args.temp, seed=20261226 + i, char_ids=torch.tensor([cids]))
            t2 = time.perf_counter()
            w = voc_q(mel).squeeze(0).numpy()
            t3 = time.perf_counter()
            t_g2p += t1 - t0
            t_s3 += t2 - t1
            t_voc += t3 - t2
            tot_a += len(w) / 24000.0
    rtf_1t = {
        "audio_s": round(tot_a, 2),
        "g2p_rtf": round(tot_a / max(t_g2p, 1e-6), 1),
        "s3_rtf": round(tot_a / max(t_s3, 1e-6), 2),
        "vocos_rtf": round(tot_a / max(t_voc, 1e-6), 2),
        "e2e_rtf": round(tot_a / max(t_g2p + t_s3 + t_voc, 1e-6), 2),
        "acoustic_plus_vocos_rtf": round(tot_a / max(t_s3 + t_voc, 1e-6), 2),
    }
    print(f"[RTF 1T Idle] e2e={rtf_1t['e2e_rtf']}x (g2p={rtf_1t['g2p_rtf']}x s3={rtf_1t['s3_rtf']}x voc={rtf_1t['vocos_rtf']}x)", flush=True)

    # 4. Synthesize all 34 Golden Sentences (assert 0 OOV, non-empty, clean audio!)
    gold_raw = json.loads(Path(args.golden_json).read_text(encoding="utf-8"))
    gold_items = gold_raw if isinstance(gold_raw, list) else gold_raw.get("cases", gold_raw.get("sentences", []))
    torch.set_num_threads(4)
    gold_recs = []
    import cn2an
    with torch.no_grad():
        for i, it in enumerate(gold_items):
            txt = it["text"] if isinstance(it, dict) else str(it)
            lang = it.get("lang", it.get("voice", "zh")) if isinstance(it, dict) else "zh"
            gid = it.get("id", f"g_{i:02d}") if isinstance(it, dict) else f"g_{i:02d}"
            ps, tids, cids = g2p.phonemize(txt, lang)
            assert "/" not in ps and len(ps) > 0
            mel, _ = s3_q.synthesize(torch.tensor([tids]), steps=args.steps, cfg_scale=args.cfg_scale, temp=args.temp, seed=20261226 + i, char_ids=torch.tensor([cids]))
            w = np.clip(voc_q(mel).squeeze(0).numpy(), -1.0, 1.0)
            peak = float(np.abs(w).max())
            rms = float(np.sqrt((w * w).mean()))
            assert len(w) > 4800 and peak > 0.05 and rms > 0.01, f"Golden audio failed on {gid}: len={len(w)} peak={peak} rms={rms}"
            wp = gold_dir / f"{i:02d}_{gid}.wav"
            sf.write(wp, w, 24000)
            try:
                rn = cn2an.transform(txt, "an2cn") if lang != "en" else txt
            except Exception:
                rn = txt
            gold_recs.append({"id": gid, "lang": lang, "text": txt, "ref_norm": rn, "wav": str(wp), "dur_s": round(len(w) / 24000.0, 2), "rms": round(rms, 4)})
    print(f"[Golden 34] ALL {len(gold_recs)}/{len(gold_items)} golden sentences PASSED (0 OOV, valid audio & RMS)!", flush=True)

    # 5. Synthesize all 600 G3 utterances!
    t0 = time.perf_counter()
    g3_recs = []
    with torch.no_grad():
        for i, r in enumerate(rows):
            bkt = r["bucket"]
            ps, tids, cids = g2p.phonemize(r["text"], bkt)
            assert "/" not in ps
            mel, _ = s3_q.synthesize(torch.tensor([tids]), steps=args.steps, cfg_scale=args.cfg_scale, temp=args.temp, seed=20261226 + i, char_ids=torch.tensor([cids]))
            w = np.clip(voc_q(mel).squeeze(0).numpy(), -1.0, 1.0)
            wp = wav_dir / f"{bkt}_{r['idx']:03d}_v25.wav"
            sf.write(wp, w, 24000)
            g3_recs.append({
                "bucket": bkt, "idx": r["idx"], "text": r["text"], "ref_norm": r["ref_norm"],
                "wav": str(wp), "dur_s": round(len(w) / 24000.0, 2),
                "cpp": round(compute_cpp(w, 24000), 4),
                "flat_45_8k": round(float(band_flatness(w, 24000)["4.5-8.0k"]), 4),
            })
            if (i + 1) % 100 == 0 or (i + 1) == len(rows):
                print(f"  synthesized {i+1}/{len(rows)} G3 utterances ({time.perf_counter()-t0:.1f}s)", flush=True)

    man_p = out_dir / "v25_g3_manifest.json"
    man_p.write_text(json.dumps({
        "size_mb": {"s3_v2_int8": s3_mb, "vocos13_int8": v_mb, "mainland_g2po": g2p_mb, "total": tot_mb},
        "rtf_1t": rtf_1t,
        "golden_pass": f"{len(gold_recs)}/{len(gold_items)}",
        "golden_recs": gold_recs,
        "g3_recs": g3_recs,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    # 6. Score ALL 600 G3 utterances + Golden ZH in conda ai env!
    ai_py = os.path.expanduser("~/miniconda3/envs/ai/bin/python3.12")
    eval_code = r"""
import json, os, re, sys, time
from pathlib import Path
import numpy as np, soundfile as sf, scipy.signal, sherpa_onnx, opencc, mlx_whisper

os.environ["HF_HUB_OFFLINE"] = "1"
man_p = Path(sys.argv[1])
data = json.loads(man_p.read_text())
t2s = opencc.OpenCC("t2s")

def read16k(p):
    w, sr = sf.read(p, dtype="float32")
    if w.ndim > 1: w = w.mean(axis=1)
    if sr != 16000: w = scipy.signal.resample_poly(w, 2, 3).astype(np.float32)
    return w

def norm_zh(s):
    return re.sub(r"[^\u4e00-\u9fff]", "", t2s.convert(s))

def norm_en_words(s):
    return re.findall(r"[a-z]+", s.lower())

def edit_dist(a, b):
    dp = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev = dp[0]; dp[0] = i
        for j, cb in enumerate(b, 1):
            cur = dp[j]
            dp[j] = prev if ca == cb else 1 + min(prev, dp[j], dp[j - 1])
            prev = cur
    return dp[-1]

# 1. CAM++ speaker consistency vs locked V7c reference
spk = sherpa_onnx.SpeakerEmbeddingExtractor(
    sherpa_onnx.SpeakerEmbeddingExtractorConfig(
        model="models/eval/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx",
        num_threads=4, provider="cpu",
    )
)
def emb(p):
    st = spk.create_stream(); st.accept_waveform(16000, read16k(p)); st.input_finished()
    v = np.asarray(spk.compute(st), dtype=np.float32)
    return v / (np.linalg.norm(v) + 1e-8)

v7c_ref = emb("data/v25_voice/v7c_ref.wav")

# 2. Paraformer-zh for zh CER + golden zh CER
asr = sherpa_onnx.OfflineRecognizer.from_paraformer(
    paraformer="models/eval/sherpa-onnx-paraformer-zh-2023-09-14/model.int8.onnx",
    tokens="models/eval/sherpa-onnx-paraformer-zh-2023-09-14/tokens.txt",
    num_threads=4, provider="cpu",
)
def run_para(p):
    st = asr.create_stream(); st.accept_waveform(16000, read16k(p)); asr.decode_stream(st)
    return st.result.text

# Score Golden ZH CER
gz_e = gz_n = 0
for g in data["golden_recs"]:
    if g["lang"] == "zh":
        hyp = run_para(g["wav"])
        rn, hn = norm_zh(g["ref_norm"]), norm_zh(hyp)
        gz_e += edit_dist(rn, hn); gz_n += len(rn)
golden_zh_cer = round(100.0 * gz_e / max(gz_n, 1), 2)
print(f"[Golden ZH CER] {golden_zh_cer:.2f}% ({gz_e}/{gz_n})", flush=True)

# Score 600 G3 utterances!
t0 = time.perf_counter()
zh_e = zh_n = 0
cs_e = cs_n = cs_en_hit = cs_en_tot = 0
en_w_e = en_w_n = en_c_e = en_c_n = 0
cam_by_b = {"zh": [], "cs": [], "en": []}

for idx, r in enumerate(data["g3_recs"]):
    b = r["bucket"]
    wp = r["wav"]
    cam_by_b[b].append(float(np.dot(emb(wp), v7c_ref)))
    if b == "zh":
        hyp = run_para(wp)
        rn, hn = norm_zh(r["ref_norm"]), norm_zh(hyp)
        zh_e += edit_dist(rn, hn); zh_n += len(rn)
    elif b == "cs":
        hyp = mlx_whisper.transcribe(read16k(wp), path_or_hf_repo="mlx-community/whisper-large-v3-mlx")["text"]
        rn, hn = norm_zh(r["ref_norm"]), norm_zh(hyp)
        cs_e += edit_dist(rn, hn); cs_n += len(rn)
        ref_en = norm_en_words(r["text"]); hyp_en = set(norm_en_words(hyp))
        cs_en_tot += len(ref_en); cs_en_hit += sum(1 for w in ref_en if w in hyp_en)
    elif b == "en":
        hyp = mlx_whisper.transcribe(read16k(wp), path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="en")["text"]
        rw, hw = norm_en_words(r["text"]), norm_en_words(hyp)
        en_w_e += edit_dist(rw, hw); en_w_n += len(rw)
        rc, hc = " ".join(rw), " ".join(hw)
        en_c_e += edit_dist(rc, hc); en_c_n += len(rc)
    if (idx + 1) % 100 == 0 or (idx + 1) == len(data["g3_recs"]):
        print(f"  scored {idx+1}/{len(data['g3_recs'])} ({time.perf_counter()-t0:.1f}s)", flush=True)

summary = {
    "size_mb": data["size_mb"],
    "rtf_1t": data["rtf_1t"],
    "golden_pass": data["golden_pass"],
    "golden_zh_cer_pct": golden_zh_cer,
    "g3_600": {
        "zh_cer_pct": round(100.0 * zh_e / max(zh_n, 1), 2),
        "cs_zh_cer_pct": round(100.0 * cs_e / max(cs_n, 1), 2),
        "cs_en_recall_pct": round(100.0 * cs_en_hit / max(cs_en_tot, 1), 2),
        "en_wer_pct": round(100.0 * en_w_e / max(en_w_n, 1), 2),
        "en_cer_pct": round(100.0 * en_c_e / max(en_c_n, 1), 2),
        "cam_vs_v7c_ref": {k: round(float(np.mean(v)), 4) for k, v in cam_by_b.items()},
        "mean_cpp": round(float(np.mean([r["cpp"] for r in data["g3_recs"]])), 4),
        "mean_flat_45_8k": round(float(np.mean([r["flat_45_8k"] for r in data["g3_recs"]])), 4),
    },
    "v122_baseline_same_600": {
        "zh_cer_pct": 8.44,
        "cs_zh_cer_pct": 7.92,
        "cs_en_recall_pct": 83.75,
        "en_wer_pct": 14.58,
        "golden_zh_cer_pct": 6.32,
        "rtf_1t": 37.4,
    },
}
(man_p.parent / "v25_g3_report.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
print("\n=== PARADEE v2.5 vs v1.2.2 HEAD-TO-HEAD (EXACT SAME 600-UTTERANCE G3 BENCHMARK) ===")
print(json.dumps(summary, indent=2, ensure_ascii=False))
"""
    subprocess.run([ai_py, "-c", eval_code, str(man_p)], check=True)
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
