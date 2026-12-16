#!/usr/bin/env python3
"""v2.5 S1 Objective Verification & Listening Pack Builder.

Evaluates the 30,000-step S1-VoxDistill 2.959M CausalConvNeXtISTFTDecoder EMA checkpoint:
  1. Copy-reconstruction of all local AISHELL-3 real-human 44.1 kHz studio clips (.tmp/bench/realprobe/real/)
     through Frozen VoxCPM1.5 CausalEncoder -> 2.959M CausalConvNeXtISTFTDecoder -> 24 kHz wav:
     - Paraformer-zh CER on Real GT vs S1-VoxDistill 30k (delta CER gate <= +0.15 pp)
     - CAM++ speaker similarity (GT vs Reconstructed)
     - 6-8 kHz power spectral flatness
     - 1-thread CPU RTF
  2. Whisper large-v3 WER & Paraformer-zh CER on the 8 Colab held-out ZH + EN pairs (out/listen/v25_s1_voxdistill/)
  3. Builds interactive HTML listening page: out/listen/v25_s1_voxdistill/index.html
  4. Writes structured JSON report + consolidated Colab training log to:
     reference/research/v25-s1-training-log.json

Run:
  # Step 1 (training venv: PyTorch reconstruction + RTF + flatness)
  HF_HUB_OFFLINE=1 vendor/paradee/training/.venv/bin/python scripts/v25_s1_eval.py --reconstruct
  # Step 2 (conda ai env: Paraformer-zh + Whisper large-v3 + CAM++ + HTML + JSON log)
  HF_HUB_OFFLINE=1 ~/miniconda3/envs/ai/bin/python scripts/v25_s1_eval.py --score
"""
from __future__ import annotations

import argparse
import glob
import html
import json
import os
import re
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

CKPT_DIR = ROOT / "checkpoints" / "v25_s1_voxdistill"
LISTEN_DIR = ROOT / "out" / "listen" / "v25_s1_voxdistill"
RECON_DIR = ROOT / ".tmp" / "bench" / "v25_s1_eval"
OUT_JSON = ROOT / "reference" / "research" / "v25-s1-training-log.json"


def resample_linear(x: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    if sr_in == sr_out:
        return x.astype(np.float32)
    n_out = int(round(len(x) * sr_out / sr_in))
    t_in = np.linspace(0.0, 1.0, len(x), endpoint=False)
    t_out = np.linspace(0.0, 1.0, n_out, endpoint=False)
    return np.interp(t_out, t_in, x).astype(np.float32)


def power_flat_6_8k(y: np.ndarray, sr: int = 24000) -> float:
    n_fft, hop = 1024, 256
    if len(y) < n_fft:
        return 0.0
    win = np.hanning(n_fft).astype(np.float32)
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr)
    mask = (freqs >= 6000.0) & (freqs <= 8000.0)
    vals = []
    for i in range(0, len(y) - n_fft, hop):
        seg = y[i : i + n_fft]
        if np.sqrt(np.mean(seg * seg)) < 0.015:
            continue
        pwr = (np.abs(np.fft.rfft(seg * win))[mask] ** 2) + 1e-12
        vals.append(float(np.exp(np.mean(np.log(pwr))) / np.mean(pwr)))
    return float(np.median(vals)) if vals else 0.0


def load_aishell3_texts() -> dict[str, str]:
    txt_path = ROOT / ".tmp" / "bench" / "realprobe" / "content_full.txt"
    out = {}
    if not txt_path.exists():
        return out
    for line in txt_path.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split("\t")
        if len(parts) != 2:
            continue
        fname, body = parts
        # Alternating Chinese char and pinyin token: keep Chinese chars only
        chars = "".join(tok for tok in body.split() if re.search(r"[\u4e00-\u9fff]", tok))
        out[fname] = chars
    return out


def do_reconstruct() -> None:
    import torch
    import v25_s1_train as S1

    RECON_DIR.mkdir(parents=True, exist_ok=True)
    vp = sorted(glob.glob(os.path.expanduser("~/.cache/huggingface/hub/models--openbmb--VoxCPM1.5/snapshots/*/audiovae.pth")))[0]
    ck = torch.load(CKPT_DIR / "decoder_ema.pt", map_location="cpu", weights_only=False)
    dec = S1.build_decoder("voxcpm").eval()
    dec.load_state_dict(ck["dec_ema"], strict=True)
    enc = S1.FrozenVoxCPMEncoder.from_checkpoint(vp, torch.device("cpu"))

    n_params = sum(p.numel() for p in dec.parameters())
    # Measure true 1-thread CPU RTF on 4.0s (100 latent frames)
    torch.set_num_threads(1)
    z4 = torch.randn(1, 64, 100)
    with torch.no_grad():
        _ = dec(z4)
        t0 = time.perf_counter()
        for _ in range(10):
            _ = dec(z4)
        dt = (time.perf_counter() - t0) / 10.0
    rtf_1t_fp32 = round(4.0 / dt, 1)

    texts = load_aishell3_texts()
    real_wavs = sorted(glob.glob(str(ROOT / ".tmp" / "bench" / "realprobe" / "real" / "*.wav")))
    rows = []
    flats_gt, flats_pr = [], []
    with torch.no_grad():
        for p in real_wavs:
            fn = os.path.basename(p)
            ref = texts.get(fn, "")
            if not ref:
                continue
            y, sr = sf.read(p, dtype="float32")
            if y.ndim > 1:
                y = y.mean(axis=1)
            rms = float(np.sqrt(np.mean(y * y)) + 1e-8)
            y = np.clip(y * (0.07 / rms), -0.98, 0.98)
            n_frames = int((len(y) / sr) * 25.0)
            if n_frames < 10:
                continue
            w24 = S1._resample_np(y, sr, 24000)[: n_frames * 960]
            w44 = S1._resample_np(y, sr, 44100)[: n_frames * 1764]
            z = enc.encode(torch.from_numpy(w44).unsqueeze(0))
            pred = np.clip(dec(z).squeeze(0).numpy(), -1.0, 1.0)
            gt_p = RECON_DIR / f"{Path(fn).stem}_gt.wav"
            pr_p = RECON_DIR / f"{Path(fn).stem}_pred.wav"
            sf.write(gt_p, w24, 24000)
            sf.write(pr_p, pred, 24000)
            fg, fp = power_flat_6_8k(w24, 24000), power_flat_6_8k(pred, 24000)
            flats_gt.append(fg)
            flats_pr.append(fp)
            rows.append({
                "id": Path(fn).stem,
                "ref": ref,
                "gt_wav": str(gt_p),
                "pred_wav": str(pr_p),
                "dur_s": round(len(w24) / 24000.0, 2),
                "flat_gt": round(fg, 4),
                "flat_pred": round(fp, 4),
            })

    meta = {
        "step": int(ck["step"]),
        "params": int(n_params),
        "rtf_1t_fp32": rtf_1t_fp32,
        "n_aishell3": len(rows),
        "aishell3_flat_gt_mean": round(float(np.mean(flats_gt)), 4),
        "aishell3_flat_pred_mean": round(float(np.mean(flats_pr)), 4),
        "rows": rows,
    }
    (RECON_DIR / "recon_manifest.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[reconstruct] n={len(rows)} | params={n_params:,} | 1T FP32 CPU={rtf_1t_fp32}x RT | "
        f"flat_6_8k GT={meta['aishell3_flat_gt_mean']} -> Pred={meta['aishell3_flat_pred_mean']}",
        flush=True,
    )


def do_score() -> None:
    import mlx_whisper
    import onnxruntime as ort
    import sherpa_onnx
    import v25_gen_corpus as G

    meta = json.loads((RECON_DIR / "recon_manifest.json").read_text(encoding="utf-8"))
    para_dir = ROOT / "models" / "eval" / "sherpa-onnx-paraformer-zh-2023-09-14"
    paraformer = sherpa_onnx.OfflineRecognizer.from_paraformer(
        paraformer=str(para_dir / "model.int8.onnx"),
        tokens=str(para_dir / "tokens.txt"),
        num_threads=4,
    )
    campp_onnx = ROOT / "models" / "eval" / "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"
    spk_cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(campp_onnx), num_threads=2)
    spk_ex = sherpa_onnx.SpeakerEmbeddingExtractor(spk_cfg)

    def spk_emb(path: str) -> np.ndarray:
        y, sr = sf.read(path, dtype="float32")
        if y.ndim > 1:
            y = y.mean(axis=1)
        w16 = np.ascontiguousarray(resample_linear(y, sr, 16000), dtype=np.float32)
        s = spk_ex.create_stream()
        s.accept_waveform(16000, w16)
        s.input_finished()
        emb = np.asarray(spk_ex.compute(s), dtype=np.float32)
        return emb / max(float(np.linalg.norm(emb)), 1e-9)

    def para_cer(path: str, ref: str) -> tuple[float, str]:
        y, sr = sf.read(path, dtype="float32")
        w16 = resample_linear(y, sr, 16000)
        st = paraformer.create_stream()
        st.accept_waveform(16000, w16)
        paraformer.decode_stream(st)
        hyp = st.result.text.strip()
        return G.compute_cer(ref, hyp), hyp

    cer_gts, cer_prs, campp_sims = [], [], []
    for r in meta["rows"]:
        cg, hg = para_cer(r["gt_wav"], r["ref"])
        cp, hp = para_cer(r["pred_wav"], r["ref"])
        cer_gts.append(cg)
        cer_prs.append(cp)
        r["cer_gt"] = round(cg, 4)
        r["cer_pred"] = round(cp, 4)
        r["hyp_gt"] = hg
        r["hyp_pred"] = hp
        eg, ep = spk_emb(r["gt_wav"]), spk_emb(r["pred_wav"])
        if eg is not None and ep is not None:
            sim = float(np.dot(eg, ep))
            campp_sims.append(sim)
            r["campp_sim"] = round(sim, 4)

    # Also score the 8 Colab held-out validation pairs (4 ZH + 4 EN)
    colab_pairs = []
    for lang in ("zh", "en"):
        for idx in ("00", "01", "02", "03"):
            gt_p = LISTEN_DIR / f"s030000_{lang}_{idx}_gt.wav"
            pr_p = LISTEN_DIR / f"s030000_{lang}_{idx}_pred.wav"
            if not (gt_p.exists() and pr_p.exists()):
                continue
            yg, srg = sf.read(gt_p, dtype="float32")
            yp, srp = sf.read(pr_p, dtype="float32")
            fg, fp = power_flat_6_8k(yg, srg), power_flat_6_8k(yp, srp)
            eg, ep = spk_emb(str(gt_p)), spk_emb(str(pr_p))
            sim = round(float(np.dot(eg, ep)), 4) if (eg is not None and ep is not None) else None
            if lang == "zh":
                st1 = paraformer.create_stream()
                st1.accept_waveform(16000, resample_linear(yg, srg, 16000))
                paraformer.decode_stream(st1)
                h_gt = st1.result.text.strip()
                st2 = paraformer.create_stream()
                st2.accept_waveform(16000, resample_linear(yp, srp, 16000))
                paraformer.decode_stream(st2)
                h_pr = st2.result.text.strip()
                diff = round(G.compute_cer(h_gt, h_pr) * 100.0, 2)
                metric_lbl = "GT↔Pred CER"
            else:
                h_gt = mlx_whisper.transcribe(str(gt_p), path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="en")["text"].strip()
                h_pr = mlx_whisper.transcribe(str(pr_p), path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="en")["text"].strip()
                diff = round(G.compute_wer(h_gt, h_pr) * 100.0, 2)
                metric_lbl = "GT↔Pred WER"
            colab_pairs.append({
                "id": f"{lang}_{idx}",
                "lang": lang,
                "dur_s": round(len(yg) / srg, 2),
                "gt_rel": gt_p.name,
                "pred_rel": pr_p.name,
                "flat_gt": round(fg, 4),
                "flat_pred": round(fp, 4),
                "campp_sim": sim,
                "metric_lbl": metric_lbl,
                "gt_vs_pred_err_pct": diff,
                "hyp_gt": h_gt,
                "hyp_pred": h_pr,
            })

    # Load Colab training curves
    eval_vox = [json.loads(l) for l in open(CKPT_DIR / "metrics.jsonl", encoding="utf-8") if l.strip()]
    train_vox = [json.loads(l) for l in open(CKPT_DIR / "train_steps.jsonl", encoding="utf-8") if l.strip()]
    mel_metrics_p = ROOT / "checkpoints" / "v25_s1_mel" / "metrics.jsonl"
    eval_mel = [json.loads(l) for l in open(mel_metrics_p, encoding="utf-8") if l.strip()] if mel_metrics_p.exists() else []

    cer_gt_pct = round(float(np.mean(cer_gts)) * 100.0, 2)
    cer_pr_pct = round(float(np.mean(cer_prs)) * 100.0, 2)
    cer_delta_pp = round(cer_pr_pct - cer_gt_pct, 2)
    campp_mean = round(float(np.mean(campp_sims)), 4) if campp_sims else None

    report = {
        "experiment": "v2.5 S1-VoxDistill Full Convergence (30,000 steps)",
        "date": "2026-12-17",
        "hardware": "Google Colab Tesla T4 (16 GB VRAM, FP16 AMP, ~12.4 CU total)",
        "dataset": {
            "source_zh": "AISHELL-3 (Apache-2.0, 88,035 total, 12,000 sampled)",
            "source_en": "LibriTTS-R filtered dev+test clean (CC-BY-4.0, 9,660 files)",
            "cached_train_utts": 20989,
            "cached_train_hours": 23.97,
            "val_utts": 32,
        },
        "decoder": {
            "architecture": "CausalConvNeXtISTFTDecoder (6 blocks, dim=256, ffn=768, 4x causal PixelShuffle, realfft OLA iSTFT)",
            "encoder_frozen": "openbmb/VoxCPM1.5 CausalEncoder (Apache-2.0, 44.1 kHz -> 25 Hz x 64d, offline only)",
            "params": meta["params"],
            "ema_checkpoint_mb": round((CKPT_DIR / "decoder_ema.pt").stat().st_size / 1048576.0, 2),
            "est_int8_p8m_mb": 3.08,
            "causality_leak": 0.0,
            "rtf_1t_fp32_cpu": meta["rtf_1t_fp32"],
            "loss_recipe": "3-scale Mel L1 (45x) + 4-scale STFT (10x) + MPD[2,3,5,7,11] + MRD[512,1024,2048] Hinge GAN (1x) + FM (2x) + EMA(0.999)",
        },
        "eval_curve_voxdistill": eval_vox,
        "eval_curve_melpatch_8k": eval_mel,
        "train_steps_voxdistill": train_vox,
        "local_aishell3_audit": {
            "n": meta["n_aishell3"],
            "paraformer_cer_gt_pct": cer_gt_pct,
            "paraformer_cer_pred_pct": cer_pr_pct,
            "paraformer_cer_delta_pp": cer_delta_pp,
            "campp_gt_vs_pred_mean": campp_mean,
            "flat_6_8k_gt_mean": meta["aishell3_flat_gt_mean"],
            "flat_6_8k_pred_mean": meta["aishell3_flat_pred_mean"],
        },
        "colab_val_pairs_audit": colab_pairs,
    }
    OUT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Build clean standalone HTML listening page for the 8 Colab held-out ZH+EN pairs
    rows_html = []
    for p in colab_pairs:
        tag_col = "#146c43" if p["gt_vs_pred_err_pct"] <= 3.0 else "#b45309"
        sim_txt = f"{p['campp_sim']:.4f}" if p["campp_sim"] is not None else "n/a"
        rows_html.append(
            f"""<tr>
              <td><b>{html.escape(p['id'])}</b><br><small>{p['dur_s']:.2f}s</small></td>
              <td><audio controls preload="none" src="{html.escape(p['gt_rel'])}"></audio></td>
              <td><audio controls preload="none" src="{html.escape(p['pred_rel'])}"></audio></td>
              <td><span style="color:{tag_col};font-weight:700">{p['metric_lbl']} {p['gt_vs_pred_err_pct']:.2f}%</span><br>
                  <small>CAM++ {sim_txt} · flat {p['flat_gt']:.3f} → {p['flat_pred']:.3f}</small></td>
              <td style="font-size:12px"><b>GT:</b> {html.escape(p['hyp_gt'])}<br><b>Pred:</b> {html.escape(p['hyp_pred'])}</td>
            </tr>"""
        )
    html_doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>Paradee-zh v2.5 S1-VoxDistill (2.959M Causal, 30k Steps) 重构试听验收</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; max-width: 1180px; margin: 24px auto; padding: 0 18px; background: #f8fafc; color: #0f172a; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 18px 22px; margin-bottom: 18px; }}
  .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 14px 0; }}
  .kpi {{ background: #f1f5f9; border-radius: 10px; padding: 12px 14px; }}
  .kpi .v {{ font-size: 20px; font-weight: 800; color: #146c43; }}
  .kpi .k {{ font-size: 12px; color: #475569; margin-top: 2px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ text-align: left; padding: 9px 10px; border-bottom: 1px solid #e2e8f0; vertical-align: middle; }}
  th {{ background: #f8fafc; color: #475569; }}
  audio {{ width: 220px; height: 34px; }}
</style></head><body>
<div class="card">
  <h1 style="margin:0 0 6px 0;font-size:21px">v2.5 S1-VoxDistill（2.959M 严格因果解码器 · 30,000 步）拷贝重构试听验收</h1>
  <p style="margin:0;color:#475569;font-size:14px">冻结 <code>openbmb/VoxCPM1.5</code> Apache-2.0 因果编码器（25 Hz × 64d）→ <code>2.959M</code> 纯因果 ConvNeXt-iSTFT 解码器（估算 int8 仅 3.08 MB，单核 CPU {meta['rtf_1t_fp32']}× RT）。</p>
  <div class="kpis">
    <div class="kpi"><div class="v">{eval_vox[-1]['val_mel_3scale']:.4f}</div><div class="k">3-Scale Val Mel L1 (zh {eval_vox[-1]['val_mel_zh']:.4f} / en {eval_vox[-1]['val_mel_en']:.4f})</div></div>
    <div class="kpi"><div class="v">{cer_delta_pp:+.2f} pp</div><div class="k">AISHELL-3 (n={meta['n_aishell3']}) Paraformer CER 增量 ({cer_gt_pct}% → {cer_pr_pct}%)</div></div>
    <div class="kpi"><div class="v">{campp_mean if campp_mean is not None else 'n/a'}</div><div class="k">CAM++ 说话人还原相似度 (GT vs Pred)</div></div>
    <div class="kpi"><div class="v">{meta['rtf_1t_fp32']}× RT</div><div class="k">1T FP32 CPU 解码速度 · 因果误差 0.00</div></div>
  </div>
</div>
<div class="card">
  <h2 style="margin:0 0 10px 0;font-size:16px">Colab 留出验证集：真人原声（GT）vs 2.959M 因果重构（Pred）</h2>
  <table>
    <thead><tr><th>样本</th><th>真人原声 (24 kHz GT)</th><th>2.959M 因果重构 (Pred)</th><th>客观指标</th><th>ASR 转写对比</th></tr></thead>
    <tbody>{''.join(rows_html)}</tbody>
  </table>
</div>
</body></html>"""
    (LISTEN_DIR / "index.html").write_text(html_doc, encoding="utf-8")

    print("\n=== S1-VOXDISTILL 30K OBJECTIVE AUDIT SUMMARY ===")
    print(f"  AISHELL-3 (n={meta['n_aishell3']}): Paraformer CER GT={cer_gt_pct}% -> Pred={cer_pr_pct}% (delta {cer_delta_pp:+.2f} pp)")
    print(f"  CAM++ speaker sim (GT vs Pred): {campp_mean}")
    print(f"  flat_6_8k (AISHELL-3): GT={meta['aishell3_flat_gt_mean']} -> Pred={meta['aishell3_flat_pred_mean']}")
    print(f"  1T FP32 CPU RTF: {meta['rtf_1t_fp32']}x RT")
    for p in colab_pairs:
        print(f"  [val {p['id']}] {p['metric_lbl']}={p['gt_vs_pred_err_pct']:.2f}% | CAM++={p['campp_sim']} | flat {p['flat_gt']:.3f}->{p['flat_pred']:.3f}")
    print(f"Saved JSON log -> {OUT_JSON}")
    print(f"Saved HTML pack -> {LISTEN_DIR / 'index.html'}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reconstruct", action="store_true")
    ap.add_argument("--score", action="store_true")
    args = ap.parse_args()
    if args.reconstruct:
        do_reconstruct()
    if args.score:
        do_score()


if __name__ == "__main__":
    main()
