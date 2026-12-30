#!/usr/bin/env python3
"""Official Paradee v2.5 Release Benchmark on Public-400 (`release/benchmarks/eval_set.jsonl`) + 34 Golden Sentences.

Directly compares Paradee v2.5 Full INT8 (S3-v2 Harmonic-Sharp 4-step + MIT Vocos-13.5M + Mainland g2pO,
ZERO jieba, ZERO 15 MB dict) head-to-head against Native Rust v2.0 (`native/README.md`) on the EXACT same
400 public sentences (200 zh + 100 cs + 100 en) + 34 golden sentences:
  - 4-step vs 8-step Harmonic-Sharp parity (Mel L1 + CAM++)
  - Idle 1T CPU RTF (G2P / S3-v2 / Vocos / E2E breakdown)
  - Paraformer-zh CER on zh (strict `an2cn` ref_norm per AGENTS.md #12!)
  - Whisper-large-v3-mlx CS Chinese CER + CS English word recall + EN WER
  - UTMOS22 (zh / cs / en — relative comparison vs v2.0!)
  - CAM++ speaker consistency vs locked V7c reference, CPP harmonic clarity, flat_4.5-8k
  - All 34 Golden Sentences (0 OOV, valid RMS/peak, golden ZH CER)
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

ROOT = Path(__file__).resolve().parent.parent.parent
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
    ap.add_argument("--s3-teacher", default=str(ROOT / "checkpoints/v25_s3v2_hsharp/s3_hsharp_ema_s4000.pt"))
    ap.add_argument("--vocos-ckpt", default=str(ROOT / ".tmp/vocos24k/pytorch_model.bin"))
    ap.add_argument("--neural-g2p", default=str(ROOT / "checkpoints/v25_neural_g2p_distill/neural_g2p_distill_best.pt"))
    ap.add_argument("--eval-set", default=str(ROOT / "release/benchmarks/eval_set.jsonl"))
    ap.add_argument("--golden-json", default=str(ROOT / "scripts/golden_zh_en.json"))
    ap.add_argument("--out-dir", default=str(ROOT / "out/eval/public400_v25"))
    ap.add_argument("--steps", type=int, default=4)
    ap.add_argument("--cfg-scale", type=float, default=1.0)
    ap.add_argument("--temp", type=float, default=0.40)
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
    print(f"[Public-400 v2.5] Full INT8: S3-v2={s3_mb}MB + Vocos={v_mb}MB + Mainland-g2pO={g2p_mb}MB -> Total={tot_mb}MB", flush=True)

    # 2. Verify 4-step vs 8-step Harmonic-Sharp parity on 8 val clips
    parity = {}
    if Path(args.s3_teacher).exists():
        s3_t = load_s3_ema(Path(args.s3_teacher))
        val_items = torch.load(ROOT / "data/v25_s3v2_features/val_s3.pt", map_location="cpu", weights_only=False)["items"][:8]
        l1_fp32, l1_int8 = [], []
        with torch.no_grad():
            for i, it in enumerate(val_items):
                ids1, cids1 = it["ids"].long().unsqueeze(0), it["char_ids"].long().unsqueeze(0)
                mt, _ = s3_t.synthesize(ids1, steps=8, cfg_scale=1.7, temp=args.temp, seed=42 + i, char_ids=cids1)
                m4, _ = s3_fp32.synthesize(ids1, steps=4, cfg_scale=1.0, temp=args.temp, seed=42 + i, char_ids=cids1)
                m4q, _ = s3_q.synthesize(ids1, steps=4, cfg_scale=1.0, temp=args.temp, seed=42 + i, char_ids=cids1)
                T = min(mt.shape[2], m4.shape[2], m4q.shape[2])
                l1_fp32.append(float((m4[:, :, :T] - mt[:, :, :T]).abs().mean()))
                l1_int8.append(float((m4q[:, :, :T] - mt[:, :, :T]).abs().mean()))
        parity = {"mel_l1_4step_fp32_vs_8step": round(float(np.mean(l1_fp32)), 4), "mel_l1_4step_int8_vs_8step": round(float(np.mean(l1_int8)), 4)}
        print(f"[Parity 4-step vs 8-step Harmonic-Sharp] {parity}", flush=True)

    # 3. Load Public-400 eval set (strict normalize_text + an2cn ref_norm per AGENTS.md #12!)
    import cn2an
    from paradee_zh import normalize_text as zh_norm_text

    def make_ref_norm(text: str, lang: str) -> str:
        if lang == "en":
            return text
        t = zh_norm_text(text, "zh")
        return cn2an.transform(t, "an2cn")

    raw_rows = [json.loads(l) for l in Path(args.eval_set).read_text(encoding="utf-8").splitlines() if l.strip()]
    for r in raw_rows:
        r["ref_norm"] = make_ref_norm(r["text"], r["lang"])
    by_b = {"zh": [r for r in raw_rows if r["lang"] == "zh"], "cs": [r for r in raw_rows if r["lang"] == "cs"], "en": [r for r in raw_rows if r["lang"] == "en"]}
    print(f"[Public-400 v2.5] Loaded {len(raw_rows)} utterances (zh={len(by_b['zh'])}, cs={len(by_b['cs'])}, en={len(by_b['en'])})", flush=True)

    # 4. Idle 1T CPU RTF on 15 representative utterances (5/bucket)
    rtf_rows = by_b["zh"][:5] + by_b["cs"][:5] + by_b["en"][:5]
    torch.set_num_threads(1)
    with torch.no_grad():
        _, tids0, cids0 = g2p.phonemize(rtf_rows[0]["text"], rtf_rows[0]["lang"])
        _ = voc_q(s3_q.synthesize(torch.tensor([tids0]), steps=args.steps, cfg_scale=args.cfg_scale, temp=args.temp, seed=42, char_ids=torch.tensor([cids0]))[0])
    t_g2p = t_s3 = t_voc = tot_a = 0.0
    with torch.no_grad():
        for i, r in enumerate(rtf_rows):
            t0 = time.perf_counter()
            _, tids, cids = g2p.phonemize(r["text"], r["lang"])
            t1 = time.perf_counter()
            mel, _ = s3_q.synthesize(torch.tensor([tids]), steps=args.steps, cfg_scale=args.cfg_scale, temp=args.temp, seed=20261226 + i, char_ids=torch.tensor([cids]))
            t2 = time.perf_counter()
            w = voc_q(mel).squeeze(0).numpy()
            t3 = time.perf_counter()
            t_g2p += t1 - t0; t_s3 += t2 - t1; t_voc += t3 - t2; tot_a += len(w) / 24000.0
    rtf_1t = {
        "audio_s": round(tot_a, 2),
        "g2p_rtf": round(tot_a / max(t_g2p, 1e-6), 1),
        "s3_rtf": round(tot_a / max(t_s3, 1e-6), 2),
        "vocos_rtf": round(tot_a / max(t_voc, 1e-6), 2),
        "e2e_rtf": round(tot_a / max(t_g2p + t_s3 + t_voc, 1e-6), 2),
    }
    print(f"[RTF 1T Idle] e2e={rtf_1t['e2e_rtf']}x (g2p={rtf_1t['g2p_rtf']}x s3={rtf_1t['s3_rtf']}x voc={rtf_1t['vocos_rtf']}x)", flush=True)

    # 5. Synthesize all 34 Golden Sentences
    gold_raw = json.loads(Path(args.golden_json).read_text(encoding="utf-8"))
    gold_items = gold_raw if isinstance(gold_raw, list) else gold_raw.get("cases", gold_raw.get("sentences", []))
    torch.set_num_threads(4)
    gold_recs = []
    with torch.no_grad():
        for i, it in enumerate(gold_items):
            txt = it["text"] if isinstance(it, dict) else str(it)
            lang = it.get("lang", it.get("voice", "zh")) if isinstance(it, dict) else "zh"
            gid = it.get("id", f"g_{i:02d}") if isinstance(it, dict) else f"g_{i:02d}"
            ps, tids, cids = g2p.phonemize(txt, lang)
            assert "/" not in ps and len(ps) > 0
            mel, _ = s3_q.synthesize(torch.tensor([tids]), steps=args.steps, cfg_scale=args.cfg_scale, temp=args.temp, seed=20261226 + i, char_ids=torch.tensor([cids]))
            w = np.clip(voc_q(mel).squeeze(0).numpy(), -1.0, 1.0)
            peak = float(np.abs(w).max()); rms = float(np.sqrt((w * w).mean()))
            assert len(w) > 4800 and peak > 0.05 and rms > 0.01
            wp = gold_dir / f"{i:02d}_{gid}.wav"
            sf.write(wp, w, 24000)
            rn = make_ref_norm(txt, lang)
            gold_recs.append({"id": gid, "lang": lang, "text": txt, "ref_norm": rn, "wav": str(wp), "dur_s": round(len(w) / 24000.0, 2)})
    print(f"[Golden 34] ALL {len(gold_recs)}/{len(gold_items)} PASSED (0 OOV, clean audio)!", flush=True)

    # 6. Synthesize all 400 Public-400 utterances!
    t0 = time.perf_counter()
    p400_recs = []
    utmos_lines = []
    with torch.no_grad():
        for i, r in enumerate(raw_rows):
            ps, tids, cids = g2p.phonemize(r["text"], r["lang"])
            assert "/" not in ps
            mel, _ = s3_q.synthesize(torch.tensor([tids]), steps=args.steps, cfg_scale=args.cfg_scale, temp=args.temp, seed=20261226 + i, char_ids=torch.tensor([cids]))
            w = np.clip(voc_q(mel).squeeze(0).numpy(), -1.0, 1.0)
            wp = wav_dir / f"{r['id']}.wav"
            sf.write(wp, w, 24000)
            p400_recs.append({
                "id": r["id"], "lang": r["lang"], "category": r.get("category", ""),
                "text": r["text"], "ref_norm": r["ref_norm"], "wav": str(wp),
                "dur_s": round(len(w) / 24000.0, 2),
                "cpp": round(compute_cpp(w, 24000), 4),
                "flat_45_8k": round(float(band_flatness(w, 24000)["4.5-8.0k"]), 4),
            })
            utmos_lines.append(json.dumps({"voice": r["lang"], "wav": str(wp), "id": r["id"]}, ensure_ascii=False))
            if (i + 1) % 100 == 0 or (i + 1) == len(raw_rows):
                print(f"  synthesized {i+1}/{len(raw_rows)} Public-400 ({time.perf_counter()-t0:.1f}s)", flush=True)

    man_p = out_dir / "public400_manifest.json"
    man_p.write_text(json.dumps({
        "size_mb": {"s3_v2_int8": s3_mb, "vocos13_int8": v_mb, "mainland_g2po": g2p_mb, "total": tot_mb},
        "parity": parity, "rtf_1t": rtf_1t, "golden_pass": f"{len(gold_recs)}/{len(gold_items)}",
        "golden_recs": gold_recs, "p400_recs": p400_recs,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    # 7. Run UTMOS22 (in training venv!)
    utmos_man = out_dir / "utmos_manifest.jsonl"
    utmos_man.write_text("\n".join(utmos_lines) + "\n", encoding="utf-8")
    utmos_out = out_dir / "utmos.json"
    utmos_scores = {}
    if (ROOT / "scripts/utmos_score.py").exists():
        r_u = subprocess.run([sys.executable, str(ROOT / "scripts/utmos_score.py"), "--manifest", str(utmos_man), "--group-key", "voice", "--out", str(utmos_out)], capture_output=True, text=True)
        if r_u.returncode == 0 and utmos_out.exists():
            utmos_scores = json.loads(utmos_out.read_text())
            print("[UTMOS22]", utmos_scores.get("summary", utmos_scores), flush=True)
        else:
            print("[UTMOS22] skipped:", r_u.stderr[-300:], flush=True)

    # 8. Score all 400 + Golden ZH in conda ai env (Paraformer-zh + Whisper + CAM++)!
    ai_py = os.path.expanduser("~/miniconda3/envs/ai/bin/python3.12")
    eval_code = r"""
import json, os, re, sys, time
from pathlib import Path
import numpy as np, soundfile as sf, scipy.signal, sherpa_onnx, opencc, mlx_whisper

os.environ["HF_HUB_OFFLINE"] = "1"
man_p = Path(sys.argv[1])
utmos_p = Path(sys.argv[2])
data = json.loads(man_p.read_text())
t2s = opencc.OpenCC("t2s")

def read16k(p):
    w, sr = sf.read(p, dtype="float32")
    if w.ndim > 1: w = w.mean(axis=1)
    if sr != 16000: w = scipy.signal.resample_poly(w, 2, 3).astype(np.float32)
    return w

def norm_zh(s): return re.sub(r"[^\u4e00-\u9fff]", "", t2s.convert(s))
def norm_en_words(s): return re.findall(r"[a-z]+", s.lower())
def edit_dist(a, b):
    dp = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev = dp[0]; dp[0] = i
        for j, cb in enumerate(b, 1):
            cur = dp[j]
            dp[j] = prev if ca == cb else 1 + min(prev, dp[j], dp[j - 1])
            prev = cur
    return dp[-1]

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
asr = sherpa_onnx.OfflineRecognizer.from_paraformer(
    paraformer="models/eval/sherpa-onnx-paraformer-zh-2023-09-14/model.int8.onnx",
    tokens="models/eval/sherpa-onnx-paraformer-zh-2023-09-14/tokens.txt",
    num_threads=4, provider="cpu",
)
def run_para(p):
    st = asr.create_stream(); st.accept_waveform(16000, read16k(p)); asr.decode_stream(st)
    return st.result.text

gz_e = gz_n = gp_e = gp_n = 0
for g in data["golden_recs"]:
    if g["lang"] == "zh":
        rn, hn = norm_zh(g["ref_norm"]), norm_zh(run_para(g["wav"]))
        ed = edit_dist(rn, hn)
        gz_e += ed; gz_n += len(rn)
        if not g["id"].startswith("cs_"):
            gp_e += ed; gp_n += len(rn)
golden_zh_cer = round(100.0 * gz_e / max(gz_n, 1), 2)
golden_pure_zh_cer = round(100.0 * gp_e / max(gp_n, 1), 2)

t0 = time.perf_counter()
zh_e = zh_n = cs_e = cs_n = cs_en_hit = cs_en_tot = en_e = en_n = 0
cam_b = {"zh": [], "cs": [], "en": []}
for idx, r in enumerate(data["p400_recs"]):
    b = r["lang"]; wp = r["wav"]
    cam_b[b].append(float(np.dot(emb(wp), v7c_ref)))
    if b == "zh":
        rn, hn = norm_zh(r["ref_norm"]), norm_zh(run_para(wp))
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
        en_e += edit_dist(rw, hw); en_n += len(rw)
    if (idx + 1) % 100 == 0 or (idx + 1) == len(data["p400_recs"]):
        print(f"  scored {idx+1}/{len(data['p400_recs'])} ({time.perf_counter()-t0:.1f}s)", flush=True)

utmos_b = {}
if utmos_p.exists():
    ud = json.loads(utmos_p.read_text())
    src = ud.get("summary", ud.get("by_bucket", {}))
    utmos_b = {
        k: round(float(v.get("mos_mean", v.get("student", v.get("mean", 0)))), 4) if isinstance(v, dict) else round(float(v), 4)
        for k, v in src.items()
    }

report = {
    "size_mb": data["size_mb"],
    "parity": data["parity"],
    "rtf_1t": data["rtf_1t"],
    "golden_34": {"pass": data["golden_pass"], "zh_voice_cer_pct": golden_zh_cer, "pure_zh_cer_pct": golden_pure_zh_cer},
    "public_400_v25": {
        "zh_cer_pct": round(100.0 * zh_e / max(zh_n, 1), 2),
        "cs_zh_cer_pct": round(100.0 * cs_e / max(cs_n, 1), 2),
        "cs_en_recall_pct": round(100.0 * cs_en_hit / max(cs_en_tot, 1), 2),
        "en_wer_pct": round(100.0 * en_e / max(en_n, 1), 2),
        "utmos": utmos_b,
        "cam_vs_v7c_ref": {k: round(float(np.mean(v)), 4) for k, v in cam_b.items()},
        "mean_cpp": round(float(np.mean([r["cpp"] for r in data["p400_recs"]])), 4),
        "mean_flat_45_8k": round(float(np.mean([r["flat_45_8k"] for r in data["p400_recs"]])), 4),
    },
    "native_v20_same_public400": {
        "zh_cer_pct": 1.64,
        "cs_zh_cer_pct": 3.36,
        "cs_en_recall_pct": 89.9,
        "en_wer_pct": 0.16,
        "utmos": {"zh": 3.602, "en": 4.342},
        "golden_zh_cer_pct": 6.32,
    },
}
(man_p.parent / "public400_v25_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
print("\n=== PARADEE v2.5 vs NATIVE v2.0 (OFFICIAL PUBLIC-400 + 34 GOLDEN SENTENCES) ===")
print(json.dumps(report, indent=2, ensure_ascii=False))
"""
    subprocess.run([ai_py, "-c", eval_code, str(man_p), str(utmos_out)], check=True)
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
