#!/usr/bin/env python3
"""Log 8-sample held-out milestone eval (CAM++, Paraformer/Whisper ASR, flatness) for S3 presentations."""
import argparse, json, os, sys
from math import gcd
from pathlib import Path
import numpy as np, soundfile as sf, sherpa_onnx, mlx_whisper, opencc
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parent.parent

def read16k(p: str) -> np.ndarray:
    w, sr = sf.read(p, dtype="float32")
    if w.ndim > 1: w = w.mean(axis=1)
    if sr != 16000:
        g = gcd(int(sr), 16000)
        w = resample_poly(w, 16000 // g, int(sr) // g).astype(np.float32)
    return np.ascontiguousarray(w, dtype=np.float32)

def flat45(p: str) -> float:
    w, sr = sf.read(p, dtype="float32")
    if len(w) < 1024: return 0.0
    wn = np.hanning(1024); fr = np.fft.rfftfreq(1024, 1.0 / sr)
    m = (fr >= 4500) & (fr < 8000)
    vs = [float(np.exp(np.mean(np.log(np.abs(np.fft.rfft(w[i:i+1024]*wn))[m]**2 + 1e-12))) /
                np.mean(np.abs(np.fft.rfft(w[i:i+1024]*wn))[m]**2 + 1e-12))
          for i in range(0, len(w) - 1024, 256)]
    return float(np.median(vs))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", type=int, required=True)
    ap.add_argument("--samp-dir", default=str(ROOT / "out/listen/v25_s3_flow"))
    ap.add_argument("--out-jsonl", default=str(ROOT / "checkpoints/v25_s3_flow/milestone_evals.jsonl"))
    args = ap.parse_args()

    spk_cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(
        model=str(ROOT / "models/eval/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"), num_threads=2
    )
    spk_ex = sherpa_onnx.SpeakerEmbeddingExtractor(spk_cfg)
    para = sherpa_onnx.OfflineRecognizer.from_paraformer(
        paraformer=str(ROOT / "models/eval/sherpa-onnx-paraformer-zh-2023-09-14/model.int8.onnx"),
        tokens=str(ROOT / "models/eval/sherpa-onnx-paraformer-zh-2023-09-14/tokens.txt"),
        num_threads=4, sample_rate=16000, feature_dim=80, decoding_method="greedy_search", debug=False,
    )
    t2s = opencc.OpenCC("t2s")

    def emb(p: str) -> np.ndarray:
        s = spk_ex.create_stream(); s.accept_waveform(16000, read16k(p)); s.input_finished()
        e = np.asarray(spk_ex.compute(s), dtype=np.float32)
        return e / max(float(np.linalg.norm(e)), 1e-8)

    by_b = {}
    for l in open(ROOT / "data/v25_s3_features/golden_manifest.jsonl", encoding="utf-8"):
        r = json.loads(l)
        if r.get("split") == "val": by_b.setdefault(r["bucket"], []).append(r)
    gt_map = {
        "zh_core_00": by_b["zh_core"][0]["raw_text"], "zh_core_01": by_b["zh_core"][1]["raw_text"],
        "zh_short_02": by_b["zh_short"][0]["raw_text"], "zh_short_03": by_b["zh_short"][1]["raw_text"],
        "cs_04": by_b["cs"][0]["raw_text"], "cs_05": by_b["cs"][1]["raw_text"],
        "en_06": by_b["en"][0]["raw_text"], "en_07": by_b["en"][1]["raw_text"],
    }

    ref_e = emb(str(ROOT / "data/v25_voice/v7c_ref.wav"))
    d = Path(args.samp_dir)
    spad = f"{args.step:06d}"
    rows = []
    for tag in ["zh_core_00","zh_core_01","zh_short_02","zh_short_03","cs_04","cs_05","en_06","en_07"]:
        pp = d / f"s{spad}_{tag}_pred.wav"
        gp = d / f"{tag}_gtvocos.wav"
        if not (pp.exists() and gp.exists()): continue
        ep = emb(str(pp)); eg = emb(str(gp))
        cg = float(np.dot(ep, eg)); cr = float(np.dot(ep, ref_e))
        fg = flat45(str(gp)); fp = flat45(str(pp))
        if tag.startswith("zh_"):
            st = para.create_stream(); st.accept_waveform(16000, read16k(str(pp))); para.decode_stream(st)
            hyp = st.result.text.strip()
        elif tag.startswith("cs_"):
            hyp = t2s.convert(mlx_whisper.transcribe(read16k(str(pp)), path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="zh")["text"].strip())
        else:
            hyp = mlx_whisper.transcribe(read16k(str(pp)), path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="en")["text"].strip()
        rows.append({"tag": tag, "campp_gt": round(cg, 4), "campp_v7c": round(cr, 4),
                     "flat_pred": round(fp, 4), "flat_gt": round(fg, 4), "gt": gt_map[tag], "asr": hyp})
        print(f"  {tag:12s} | CAM++ vs GT={cg:.4f} vs V7c={cr:.4f} | flat={fp:.4f} (gt={fg:.4f})")
        print(f"      ASR: {hyp}")

    if not rows:
        print(f"No WAVs found for step {args.step} yet.")
        return

    summary = {
        "step": args.step, "n": len(rows),
        "mean_campp_gt": round(float(np.mean([r["campp_gt"] for r in rows])), 4),
        "mean_campp_v7c": round(float(np.mean([r["campp_v7c"] for r in rows])), 4),
        "mean_flat_pred": round(float(np.mean([r["flat_pred"] for r in rows])), 4),
        "mean_flat_gt": round(float(np.mean([r["flat_gt"] for r in rows])), 4),
        "rows": rows,
    }
    # Deduplicate by step if re-run
    out_p = Path(args.out_jsonl)
    prev = []
    if out_p.exists():
        for l in open(out_p, encoding="utf-8"):
            if l.strip():
                obj = json.loads(l)
                if obj.get("step") != args.step:
                    prev.append(obj)
    prev.append(summary)
    prev.sort(key=lambda x: x["step"])
    with open(out_p, "w", encoding="utf-8") as f:
        for obj in prev:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")
    print("SUMMARY:", {k: v for k, v in summary.items() if k != "rows"})

if __name__ == "__main__":
    main()
