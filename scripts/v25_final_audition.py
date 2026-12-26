#!/usr/bin/env python3
"""Build Final Paradee v2.5 Release Audition Page & 8-Step vs 4-Step Harmonic-Sharp Spectrogram Check.

Compares:
  - GT (V7c studio reference, where available on held-out val)
  - 8-step Harmonic-Sharp (CFG=1.7, temp=0.40, FP32 teacher — user-approved baseline)
  - 4-step Harmonic-Sharp Full INT8 (Final Paradee v2.5 `.p8m` stack: 27.54 MB, ~40x RT 1T CPU)

Includes:
  1. Key held-out & previously-flagged sentences (`1k_zh_core_0021`, `1k_zh_short_0042`, + zh_core / cs / en)
  2. Representative Public-400 sentences (`zh-001`, `zh-018`, `cs-001`, `cs-015`, `en-001`, `en-010`)
  3. Narrowband spectrogram comparison `.tmp/v25_hsharp_8vs4_spec.png`
"""
from __future__ import annotations

import html
import json
import os
import sys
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
    out_dir = ROOT / "out/listen/v25_final_release"
    wav_dir = out_dir / "wavs"
    wav_dir.mkdir(parents=True, exist_ok=True)

    g2p = V25G2P(
        char_vocab_path=ROOT / "configs/v25_char_vocab.json",
        neural_g2p_ckpt=ROOT / "checkpoints/v25_neural_g2p_distill/neural_g2p_distill_best.pt",
    )
    s3_8 = load_s3_ema(ROOT / "checkpoints/v25_s3v2_hsharp/s3_hsharp_ema_s4000.pt")
    s3_4_q, _ = quantize_s3_copy(load_s3_ema(ROOT / "checkpoints/v25_s3v2_hsharp_cfg4/s3_hsharp_cfg4_ema_s2000.pt"))
    voc_fp32, _ = load_vocos24k(ROOT / ".tmp/vocos24k/pytorch_model.bin")
    voc_q, _ = quantize_vocos_copy(voc_fp32, keep_head_fp16=False)

    # 1. Held-out val diagnostics (including 1k_zh_core_0021, 1k_zh_short_0042)
    gm = {}
    for ln in (ROOT / "data/v25_s3v2_features/golden_manifest.jsonl").read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            gm[r.get("uid", r["id"])] = r
    val_items = torch.load(ROOT / "data/v25_s3v2_features/val_s3.pt", map_location="cpu", weights_only=False)["items"]
    val_by_uid = {it["id"]: it for it in val_items}

    target_uids = []
    for u in ("1k_zh_core_0021", "1k_zh_short_0042"):
        if u in val_by_uid:
            target_uids.append(u)
    for b in ("zh_core", "cs", "en"):
        cnt = 0
        for it in val_items:
            if it["bucket"] == b and it["id"] not in target_uids:
                target_uids.append(it["id"])
                cnt += 1
                if cnt >= 2:
                    break

    # 2. Public-400 representative sentences
    p400 = {r["id"]: r for r in (json.loads(l) for l in (ROOT / "release/benchmarks/eval_set.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
    p400_ids = [i for i in ("zh-001", "zh-018", "cs-001", "cs-015", "en-001", "en-010") if i in p400]

    torch.set_num_threads(4)
    cards = []
    spec_pair = None

    with torch.no_grad():
        for idx, uid in enumerate(target_uids):
            it = val_by_uid[uid]
            rec = gm[uid]
            txt = rec["raw_text"]
            lang = "en" if it["bucket"] == "en" else ("cs" if it["bucket"] == "cs" else "zh")
            ps, tids, cids = g2p.phonemize(txt, lang)
            ids_t, cids_t = torch.tensor([tids]), torch.tensor([cids])

            gt_w, sr = sf.read(rec["wav"], dtype="float32")
            if gt_w.ndim > 1:
                gt_w = gt_w.mean(axis=1)
            gt_p = wav_dir / f"{uid}_gt.wav"
            sf.write(gt_p, np.clip(gt_w, -1.0, 1.0), sr)

            m8, _ = s3_8.synthesize(ids_t, steps=8, cfg_scale=1.7, temp=0.40, seed=42 + idx, char_ids=cids_t)
            w8 = np.clip(voc_fp32(m8).squeeze(0).numpy(), -1.0, 1.0)
            p8 = wav_dir / f"{uid}_hsharp8_fp32.wav"
            sf.write(p8, w8, 24000)

            m4, _ = s3_4_q.synthesize(ids_t, steps=4, cfg_scale=1.0, temp=0.40, seed=42 + idx, char_ids=cids_t)
            w4 = np.clip(voc_q(m4).squeeze(0).numpy(), -1.0, 1.0)
            p4 = wav_dir / f"{uid}_hsharp4_int8.wav"
            sf.write(p4, w4, 24000)

            if uid == "1k_zh_core_0021" or spec_pair is None:
                spec_pair = (uid, txt, gt_w, w8, w4)

            cards.append({
                "group": f"Held-out [{it['bucket']}] {uid}",
                "text": txt,
                "ps": ps,
                "tracks": [
                    ("GT (V7c Studio)", f"wavs/{gt_p.name}", compute_cpp(gt_w, 24000), band_flatness(gt_w, 24000)["4.5-8.0k"]),
                    ("8-Step Harmonic-Sharp (FP32)", f"wavs/{p8.name}", compute_cpp(w8, 24000), band_flatness(w8, 24000)["4.5-8.0k"]),
                    ("4-Step Harmonic-Sharp Full INT8 (Final v2.5)", f"wavs/{p4.name}", compute_cpp(w4, 24000), band_flatness(w4, 24000)["4.5-8.0k"]),
                ],
            })

        for idx, pid in enumerate(p400_ids):
            r = p400[pid]
            ps, tids, cids = g2p.phonemize(r["text"], r["lang"])
            ids_t, cids_t = torch.tensor([tids]), torch.tensor([cids])

            m8, _ = s3_8.synthesize(ids_t, steps=8, cfg_scale=1.7, temp=0.40, seed=1000 + idx, char_ids=cids_t)
            w8 = np.clip(voc_fp32(m8).squeeze(0).numpy(), -1.0, 1.0)
            p8 = wav_dir / f"{pid}_hsharp8_fp32.wav"
            sf.write(p8, w8, 24000)

            m4, _ = s3_4_q.synthesize(ids_t, steps=4, cfg_scale=1.0, temp=0.40, seed=1000 + idx, char_ids=cids_t)
            w4 = np.clip(voc_q(m4).squeeze(0).numpy(), -1.0, 1.0)
            p4 = wav_dir / f"{pid}_hsharp4_int8.wav"
            sf.write(p4, w4, 24000)

            cards.append({
                "group": f"Public-400 [{r['lang']}/{r.get('category','')}] {pid}",
                "text": r["text"],
                "ps": ps,
                "tracks": [
                    ("8-Step Harmonic-Sharp (FP32)", f"wavs/{p8.name}", compute_cpp(w8, 24000), band_flatness(w8, 24000)["4.5-8.0k"]),
                    ("4-Step Harmonic-Sharp Full INT8 (Final v2.5)", f"wavs/{p4.name}", compute_cpp(w4, 24000), band_flatness(w4, 24000)["4.5-8.0k"]),
                ],
            })

    # Render narrowband spectrogram comparison
    if spec_pair is not None:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        uid, txt, w_gt, w8, w4 = spec_pair
        fig, axes = plt.subplots(3, 1, figsize=(12, 8.5), sharex=False)
        for ax, (title, w) in zip(axes, [
            (f"{uid} — GT (V7c Studio) | CPP={compute_cpp(w_gt,24000):.4f}", w_gt),
            (f"{uid} — 8-Step Harmonic-Sharp (FP32, CFG=1.7, t=0.40) | CPP={compute_cpp(w8,24000):.4f}", w8),
            (f"{uid} — 4-Step Harmonic-Sharp Full INT8 (Final v2.5, 27.54 MB) | CPP={compute_cpp(w4,24000):.4f}", w4),
        ]):
            ax.specgram(w, NFFT=2048, Fs=24000, noverlap=1792, cmap="magma", vmin=-110, vmax=-15)
            ax.set_ylim(0, 8000)
            ax.set_ylabel("Hz")
            ax.set_title(title, fontsize=10)
        axes[-1].set_xlabel("Time (s)")
        plt.tight_layout()
        spec_out = ROOT / ".tmp/v25_hsharp_8vs4_spec.png"
        fig.savefig(spec_out, dpi=140)
        plt.close(fig)
        print(f"[spec] saved {spec_out}", flush=True)

    # Render clean HTML audition page
    rows_html = []
    for c in cards:
        trs = []
        for label, rel, cpp, fl in c["tracks"]:
            badge = "final" if "Final v2.5" in label else ("gt" if "GT" in label else "teacher")
            trs.append(
                f'<div class="trk {badge}"><div class="lbl">{html.escape(label)} '
                f'<span class="m">CPP {cpp:.4f} · flat {fl:.3f}</span></div>'
                f'<audio controls preload="none" src="{rel}"></audio></div>'
            )
        rows_html.append(
            f'<div class="card"><div class="hdr">{html.escape(c["group"])}</div>'
            f'<div class="txt">{html.escape(c["text"])}</div>'
            f'<div class="ps">{html.escape(c["ps"])}</div>'
            f'<div class="grid">{"".join(trs)}</div></div>'
        )
    doc = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>Paradee v2.5 Final Release Audition — 8-Step vs 4-Step Harmonic-Sharp Full INT8</title>
<style>
body{{font-family:-apple-system,BlinkMacSystemFont,sans-serif;max-width:1100px;margin:24px auto;padding:0 16px;background:#0e1116;color:#e6edf3}}
h1{{font-size:20px;margin-bottom:6px}} .sub{{color:#8b949e;font-size:13px;margin-bottom:20px}}
.card{{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:14px 16px;margin-bottom:14px}}
.hdr{{font-size:12px;color:#58a6ff;font-weight:600;margin-bottom:4px}}
.txt{{font-size:15px;font-weight:500;margin-bottom:4px}}
.ps{{font-family:ui-monospace,monospace;font-size:11px;color:#8b949e;margin-bottom:10px;word-break:break-all}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:10px}}
.trk{{background:#0d1117;border:1px solid #21262d;border-radius:8px;padding:8px 10px}}
.trk.final{{border-color:#238636}} .trk.gt{{border-color:#388bfd}}
.lbl{{font-size:12px;font-weight:600;margin-bottom:6px}} .m{{font-weight:400;color:#8b949e;font-size:11px;margin-left:4px}}
audio{{width:100%;height:34px}}
</style></head><body>
<h1>Paradee v2.5 Final Release — 8-Step vs 4-Step Harmonic-Sharp Full INT8 (27.54 MB)</h1>
<div class="sub">Single-file P8M2 bundle: S3-v2 Harmonic-Sharp 4-step (12.19 MB) + MIT Vocos-13.5M (13.04 MB) + Mainland g2pO (2.24 MB, 0 jieba, 0 GPL).</div>
{"".join(rows_html)}
</body></html>"""
    idx_p = out_dir / "index.html"
    idx_p.write_text(doc, encoding="utf-8")
    print(f"[audition] wrote {idx_p} ({len(cards)} cards)", flush=True)
    os._exit(0)


if __name__ == "__main__":
    main()
