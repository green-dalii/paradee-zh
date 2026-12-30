#!/usr/bin/env python3
"""Unified Stage A (4-Step CFG Distillation) + Stage B (Vocos-7.23M Pruning) Audit & Audition Suite.

Evaluates arms on the exact 40 held-out utterances (10 zh_core + 10 zh_short + 10 cs + 10 en)
from `data/v25_s3v2_features/val_s3.pt` + exact 1T/2T CPU RTF profiling:
  - s3v2_8cfg_fp32_vocos13 : S3-v2 s20000 (8-step CFG=1.5 FP32) + MIT Vocos-13.5M FP32 (approved baseline)
  - s3v2_4cfg_fp32_vocos13 : S3-v2 CFG-4 (4-step CFG=1.0 FP32) + MIT Vocos-13.5M INT8 (25.23 MB)
  - s3v2_4cfg_int8_vocos13 : S3-v2 CFG-4 (4-step CFG=1.0 INT8) + MIT Vocos-13.5M INT8 (25.23 MB Full INT8 Option A)
  - s3v2_4cfg_int8_vocos7  : S3-v2 CFG-4 (4-step CFG=1.0 INT8) + Pruned Vocos-7.23M INT8 (19.19 MB Full INT8 Option B, if ckpt exists)

Phase 1 (training venv): synthesizes all 40 utterances per arm + measures exact 1T & 2T CPU RTF + spectral flatness + writes HTML audition page.
Phase 2 (conda ai env):  runs Paraformer-zh CER (with `an2cn` ref_norm!), mlx_whisper EN WER & CS CER + EN recall, and CAM++ speaker similarity vs GT & vs baseline!
"""
from __future__ import annotations

import argparse
import copy
import html
import json
import math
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

import v25_s3_flow_tts as s3
from v25_vocos_quant_audit import (
    Vocos24k,
    band_flatness,
    extract_vocos_mel,
    fake_quantize_per_channel_int8,
    load_vocos24k,
    quantize_vocos_copy,
)


def quantize_s3_copy(model: s3.ParadeeV25FlowTTS) -> tuple[s3.ParadeeV25FlowTTS, dict]:
    """Weight-only per-output-channel symmetric INT8 quantization matching Paradee .p8m v2."""
    q = copy.deepcopy(model).eval()
    n_int8, n_fp16, n_fp32 = 0, 0, 0
    with torch.no_grad():
        for name, p in q.named_parameters():
            if p.ndim >= 2 and p.numel() >= 4096 and "dwconv" not in name:
                wq, nb = fake_quantize_per_channel_int8(p.data)
                p.data.copy_(wq)
                n_int8 += nb
            elif p.numel() >= 64:
                p.data.copy_(p.data.half().float())
                n_fp16 += p.numel() * 2
            else:
                n_fp32 += p.numel() * 4
    total_b = n_int8 + n_fp16 + n_fp32
    return q, {"int8_bytes": n_int8, "fp16_bytes": n_fp16, "fp32_bytes": n_fp32, "total_mb": round(total_b / 1048576, 2)}


def load_s3_ema(ckpt_path: Path) -> s3.ParadeeV25FlowTTS:
    ck = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    arch = ck.get("arch", "v2")
    m = s3.ParadeeV25FlowTTS(
        mel_mean=float(ck.get("mel_mean", -1.650072)),
        mel_std=float(ck.get("mel_std", 1.876117)),
        arch=arch,
    ).eval()
    sd = {k: (v.float() if v.is_floating_point() else v) for k, v in ck["ema"].items()}
    m.load_state_dict(sd, strict=True)
    return m


def load_pruned_vocos(ckpt_path: Path) -> tuple[Vocos24k, int]:
    ck = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    keep_ffn = int(ck.get("keep_ffn", 768))
    m = Vocos24k(input_channels=100, dim=512, intermediate_dim=keep_ffn, num_layers=8).eval()
    sd = {k: (v.float() if v.is_floating_point() else v) for k, v in ck["ema"].items() if not k.endswith("window")}
    m.load_state_dict(sd, strict=False)
    return m, keep_ffn


def profile_rtf(model: s3.ParadeeV25FlowTTS, vocos: Vocos24k, items: list[dict], steps: int, cfg_scale: float, n_threads: int) -> dict:
    """Measure exact 1T or 2T CPU RTF with per-stage timing breakdown (warmed up)."""
    torch.set_num_threads(n_threads)
    # Warmup 2 utterances
    with torch.no_grad():
        for it in items[:2]:
            ids1 = it["ids"].long().unsqueeze(0)
            cids1 = it["char_ids"].long().unsqueeze(0) if "char_ids" in it else None
            mel, _ = model.synthesize(ids1, steps=steps, cfg_scale=cfg_scale, temp=0.667, seed=42, char_ids=cids1)
            _ = vocos(mel)

    t_s3, t_voc, tot_audio_s = 0.0, 0.0, 0.0
    with torch.no_grad():
        for i, it in enumerate(items):
            ids1 = it["ids"].long().unsqueeze(0)
            cids1 = it["char_ids"].long().unsqueeze(0) if "char_ids" in it else None
            t0 = time.perf_counter()
            mel, _ = model.synthesize(ids1, steps=steps, cfg_scale=cfg_scale, temp=0.667, seed=20261224 + i, char_ids=cids1)
            t1 = time.perf_counter()
            wav = vocos(mel).squeeze(0).numpy()
            t2 = time.perf_counter()
            t_s3 += t1 - t0
            t_voc += t2 - t1
            tot_audio_s += len(wav) / 24000.0
    t_tot = t_s3 + t_voc
    return {
        "threads": n_threads,
        "audio_s": round(tot_audio_s, 2),
        "s3_rtf": round(tot_audio_s / max(t_s3, 1e-6), 2),
        "vocos_rtf": round(tot_audio_s / max(t_voc, 1e-6), 2),
        "e2e_rtf": round(tot_audio_s / max(t_tot, 1e-6), 2),
        "s3_ms_per_s": round(1000.0 * t_s3 / max(tot_audio_s, 1e-6), 1),
        "vocos_ms_per_s": round(1000.0 * t_voc / max(tot_audio_s, 1e-6), 1),
    }


def write_audition_html(out_dir: Path, rows: list[dict], arm_meta: list[tuple[str, str]], summary: dict) -> None:
    cols_th = "".join(f"<th>{html.escape(label)}</th>" for _, label in arm_meta)
    trs = []
    for r in rows:
        tds = [
            f"<td><b>{html.escape(r['bucket'])}</b><br><code>{html.escape(r['id'])}</code></td>",
            f"<td style='max-width:280px;font-size:13px'>{html.escape(r['text'])}</td>",
            f"<td><audio controls preload='none' src='{html.escape(r['gt_rel'])}'></audio></td>",
        ]
        for arm_id, _ in arm_meta:
            rel = r["arms"][arm_id]
            tds.append(f"<td><audio controls preload='none' src='{html.escape(rel)}'></audio></td>")
        trs.append("<tr>" + "".join(tds) + "</tr>")

    sum_json = html.escape(json.dumps(summary, indent=2, ensure_ascii=False))
    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>Paradee v2.5 Stage A+B Audit (CFG-4 + Vocos-7.2M)</title>
<style>
body{{font-family:-apple-system,BlinkMacSystemFont,sans-serif;margin:20px;background:#0f172a;color:#e2e8f0}}
h1,h2{{color:#f8fafc}}
table{{border-collapse:collapse;width:100%;margin-top:16px;background:#1e293b}}
th,td{{border:1px solid #334155;padding:8px;text-align:left;vertical-align:middle}}
th{{background:#0f172a;position:sticky;top:0}}
audio{{width:210px;height:34px}}
pre{{background:#1e293b;padding:12px;border-radius:8px;overflow:auto;font-size:12px;border:1px solid #334155}}
</style></head><body>
<h1>Paradee v2.5 Stage A+B Blind Audition (4-Step CFG + Vocos-7.23M INT8)</h1>
<p>Held-out utterances across <code>zh_core</code>, <code>zh_short</code>, <code>cs</code>, <code>en</code>. Compare approved baseline (8-step CFG=1.5 + Vocos-13.5M) vs 4-step CFG=1.0 INT8 + Option A (25.2 MB) / Option B (19.2 MB).</p>
<h2>Objective Summary</h2>
<pre>{sum_json}</pre>
<h2>Side-by-Side Audio</h2>
<table><thead><tr><th>Bucket / ID</th><th>Text</th><th>GT (V7c)</th>{cols_th}</tr></thead>
<tbody>{''.join(trs)}</tbody></table>
</body></html>"""
    (out_dir / "index.html").write_text(page, encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--s3-base", default=str(ROOT / "checkpoints/v25_s3v2_flow/s3_ema_s20000.pt"))
    ap.add_argument("--s3-cfg4", default=str(ROOT / "checkpoints/v25_s3v2_cfg4/s3_cfg4_ema_s5000.pt"))
    ap.add_argument("--vocos13", default=str(ROOT / ".tmp/vocos24k/pytorch_model.bin"))
    ap.add_argument("--vocos7", default=str(ROOT / "checkpoints/v25_vocos_p768/vocos_p768_ema_s8000.pt"))
    ap.add_argument("--val-pt", default=str(ROOT / "data/v25_s3v2_features/val_s3.pt"))
    ap.add_argument("--out-dir", default=str(ROOT / "out/listen/v25_stage_ab"))
    ap.add_argument("--per-bucket", type=int, default=10)
    ap.add_argument("--skip-asr", action="store_true")
    ap.add_argument("--eval-only", action="store_true")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    wav_dir = out_dir / "wavs"
    wav_dir.mkdir(parents=True, exist_ok=True)
    man_p = out_dir / "manifest.json"

    import cn2an
    def make_ref_norm(s: str) -> str:
        try:
            return cn2an.transform(s, "an2cn")
        except Exception:
            return s

    gt_map = {}
    gm = Path("data/v25_s3v2_features/golden_manifest.jsonl")
    if gm.exists():
        for ln in gm.read_text().splitlines():
            if ln.strip():
                r = json.loads(ln)
                gt_map[r.get("uid", r["id"])] = r
                gt_map[r["id"]] = r

    if args.eval_only and man_p.exists():
        saved = json.loads(man_p.read_text())
        summary = saved["summary"]
        manifest_rows = saved["rows"]
        for r in manifest_rows:
            rec_m = gt_map.get(r["id"], {})
            if not r.get("text"):
                r["text"] = rec_m.get("raw_text") or rec_m.get("teacher_text") or ""
            r["ref_norm"] = rec_m.get("ref_norm") or make_ref_norm(r["text"])
            assert r["text"], f"Missing text for {r['id']}"
        man_p.write_text(json.dumps({"summary": summary, "rows": manifest_rows}, indent=2, ensure_ascii=False), encoding="utf-8")
        arm_meta = [(aid, info["label"]) for aid, info in summary["arms"].items()]
    else:
        val_data = torch.load(args.val_pt, map_location="cpu", weights_only=False)
        by_b: dict[str, list[dict]] = {}
        for it in val_data["items"]:
            by_b.setdefault(it["bucket"], []).append(it)
        picked: list[dict] = []
        for b in ("zh_core", "zh_short", "cs", "en"):
            picked.extend(by_b.get(b, [])[: args.per_bucket])
        print(f"[audit] Selected {len(picked)} held-out utterances ({args.per_bucket}/bucket)", flush=True)

        # Load models
        s3_base = load_s3_ema(Path(args.s3_base))
        s3_cfg4 = load_s3_ema(Path(args.s3_cfg4))
        s3_cfg4_q, s3_qinfo = quantize_s3_copy(s3_cfg4)
        print(f"[audit] S3-v2 CFG-4 INT8 size = {s3_qinfo['total_mb']} MB", flush=True)

        voc13_fp32, fb = load_vocos24k(Path(args.vocos13))
        voc13_q, v13_qinfo = quantize_vocos_copy(voc13_fp32, keep_head_fp16=False)
        v13_mb = round(v13_qinfo["total_bytes"] / 1048576, 2)
        print(f"[audit] MIT Vocos-13.5M INT8 size = {v13_mb} MB", flush=True)

        arms: list[tuple[str, str, s3.ParadeeV25FlowTTS, Vocos24k, int, float, float]] = [
            ("base_8cfg_v13", f"S3-v2 8-step CFG=1.5 + Vocos-13.5M FP32 (Base)", s3_base, voc13_fp32, 8, 1.5, 0.0),
            ("cfg4_fp32_v13q", f"CFG-4 4-step FP32 + Vocos-13.5M INT8", s3_cfg4, voc13_q, 4, 1.0, round(s3_qinfo["total_mb"] + v13_mb, 2)),
            ("cfg4_int8_v13q", f"Option A Full INT8 (4-step + Vocos-13.5M, {s3_qinfo['total_mb']+v13_mb:.2f}MB)", s3_cfg4_q, voc13_q, 4, 1.0, round(s3_qinfo["total_mb"] + v13_mb, 2)),
        ]

        voc7_p = Path(args.vocos7)
        if voc7_p.exists():
            voc7_fp32, kffn = load_pruned_vocos(voc7_p)
            voc7_q, v7_qinfo = quantize_vocos_copy(voc7_fp32, keep_head_fp16=False)
            v7_mb = round(v7_qinfo["total_bytes"] / 1048576, 2)
            print(f"[audit] Pruned Vocos-{kffn} INT8 size = {v7_mb} MB (Total Option B = {s3_qinfo['total_mb']+v7_mb:.2f} MB!)", flush=True)
            arms.append(("cfg4_int8_v7q", f"Option B Full INT8 (4-step + Vocos-7.2M, {s3_qinfo['total_mb']+v7_mb:.2f}MB)", s3_cfg4_q, voc7_q, 4, 1.0, round(s3_qinfo["total_mb"] + v7_mb, 2)))

        # Profile RTF on 8 representative utterances (2 per bucket)
        rtf_subset = []
        for b in ("zh_core", "zh_short", "cs", "en"):
            rtf_subset.extend(by_b.get(b, [])[:2])
        summary: dict = {"arms": {}}
        for arm_id, label, sm, vm, st, cfg, tot_mb in arms:
            r1 = profile_rtf(sm, vm, rtf_subset, st, cfg, n_threads=1)
            r2 = profile_rtf(sm, vm, rtf_subset, st, cfg, n_threads=2)
            summary["arms"][arm_id] = {"label": label, "int8_mb": tot_mb, "steps": st, "cfg": cfg, "rtf_1t": r1, "rtf_2t": r2}
            print(f"[RTF] {arm_id:16s} | 1T={r1['e2e_rtf']:5.1f}x (s3={r1['s3_rtf']:5.1f}x voc={r1['vocos_rtf']:5.1f}x) | 2T={r2['e2e_rtf']:5.1f}x", flush=True)

        # Synthesize all 40 utterances per arm (use 4 threads for fast batch rendering)
        torch.set_num_threads(4)
        manifest_rows = []

        for idx, it in enumerate(picked):
            uid = it["id"]
            bkt = it["bucket"]
            rec_m = gt_map.get(uid, {})
            gt_src = rec_m.get("wav", "")
            text_str = it.get("text") or rec_m.get("raw_text") or rec_m.get("teacher_text") or ""
            ref_norm_str = rec_m.get("ref_norm") or make_ref_norm(text_str)
            gt_dst = wav_dir / f"{idx:02d}_{bkt}_{uid}_gt.wav"
            if gt_src and Path(gt_src).exists():
                gw, gsr = sf.read(gt_src, dtype="float32")
                sf.write(gt_dst, gw, gsr)
            else:
                with torch.no_grad():
                    gw = voc13_fp32(it["mel"].float().unsqueeze(0)).squeeze(0).numpy()
                sf.write(gt_dst, np.clip(gw, -1.0, 1.0), 24000)

            row = {"idx": idx, "id": uid, "bucket": bkt, "text": text_str, "ref_norm": ref_norm_str, "gt_wav": str(gt_dst), "gt_rel": f"wavs/{gt_dst.name}", "arms": {}, "arm_wavs": {}, "flat_45_8k": {}}
            ids1 = it["ids"].long().unsqueeze(0)
            cids1 = it["char_ids"].long().unsqueeze(0) if "char_ids" in it else None
            for arm_id, _, sm, vm, st, cfg, _ in arms:
                with torch.no_grad():
                    mel, _ = sm.synthesize(ids1, steps=st, cfg_scale=cfg, temp=0.667, seed=20261224 + idx, char_ids=cids1)
                    wav = np.clip(vm(mel).squeeze(0).numpy(), -1.0, 1.0)
                wp = wav_dir / f"{idx:02d}_{bkt}_{uid}_{arm_id}.wav"
                sf.write(wp, wav, 24000)
                row["arms"][arm_id] = f"wavs/{wp.name}"
                row["arm_wavs"][arm_id] = str(wp)
                row["flat_45_8k"][arm_id] = round(float(band_flatness(wav, 24000)["4.5-8.0k"]), 4)
            manifest_rows.append(row)

        for arm_id, *_ in arms:
            summary["arms"][arm_id]["mean_flat_45_8k"] = round(float(np.mean([r["flat_45_8k"][arm_id] for r in manifest_rows])), 4)

        man_p.write_text(json.dumps({"summary": summary, "rows": manifest_rows}, indent=2, ensure_ascii=False), encoding="utf-8")
        arm_meta = [(a[0], a[1]) for a in arms]

    # Phase 2: Run ASR (Paraformer-zh with an2cn + mlx_whisper) + CAM++ in conda ai env!
    if not args.skip_asr:
        ai_py = os.path.expanduser("~/miniconda3/envs/ai/bin/python3.12")
        eval_code = r"""
import json, os, re, sys
from pathlib import Path
import numpy as np, soundfile as sf, sherpa_onnx, opencc, mlx_whisper

os.environ["HF_HUB_OFFLINE"] = "1"
man_p = Path(sys.argv[1])
data = json.loads(man_p.read_text())
rows = data["rows"]
arms = list(data["summary"]["arms"].keys())
t2s = opencc.OpenCC("t2s")

def read16k(p):
    w, sr = sf.read(p, dtype="float32")
    if w.ndim > 1: w = w.mean(axis=1)
    if sr != 16000:
        import scipy.signal
        w = scipy.signal.resample_poly(w, 2, 3).astype(np.float32)
    return w

def norm_zh(s):
    s = t2s.convert(s)
    return re.sub(r"[^\u4e00-\u9fff]", "", s)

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

# 1. CAM++ speaker similarity
spk_cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(
    model="models/eval/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx",
    num_threads=4, provider="cpu",
)
spk = sherpa_onnx.SpeakerEmbeddingExtractor(spk_cfg)
def emb(p):
    w = read16k(p)
    st = spk.create_stream()
    st.accept_waveform(16000, w)
    st.input_finished()
    v = np.asarray(spk.compute(st), dtype=np.float32)
    return v / (np.linalg.norm(v) + 1e-8)

# 2. Paraformer-zh ASR
asr = sherpa_onnx.OfflineRecognizer.from_paraformer(
    paraformer="models/eval/sherpa-onnx-paraformer-zh-2023-09-14/model.int8.onnx",
    tokens="models/eval/sherpa-onnx-paraformer-zh-2023-09-14/tokens.txt",
    num_threads=4, provider="cpu",
)
def run_para(p):
    w = read16k(p)
    st = asr.create_stream()
    st.accept_waveform(16000, w)
    asr.decode_stream(st)
    return st.result.text

gt_embs = [emb(r["gt_wav"]) for r in rows]
base_arm = arms[0]
base_embs = [emb(r["arm_wavs"][base_arm]) for r in rows]

for arm_id in arms:
    cam_gt, cam_base = [], []
    zh_c_e = zh_c_n = zh_s_e = zh_s_n = 0
    cs_e = cs_n = cs_en_hit = cs_en_tot = 0
    en_e = en_n = 0
    for idx, r in enumerate(rows):
        wp = r["arm_wavs"][arm_id]
        ev = emb(wp)
        cam_gt.append(float(np.dot(ev, gt_embs[idx])))
        cam_base.append(float(np.dot(ev, base_embs[idx])))
        bkt = r["bucket"]
        ref = r["ref_norm"]
        ref_raw = r["text"]
        if bkt in ("zh_core", "zh_short"):
            hyp = run_para(wp)
            rn, hn = norm_zh(ref), norm_zh(hyp)
            ed = edit_dist(rn, hn)
            if bkt == "zh_core":
                zh_c_e += ed; zh_c_n += len(rn)
            else:
                zh_s_e += ed; zh_s_n += len(rn)
        elif bkt == "cs":
            hyp = mlx_whisper.transcribe(read16k(wp), path_or_hf_repo="mlx-community/whisper-large-v3-mlx")["text"]
            rn, hn = norm_zh(ref), norm_zh(hyp)
            cs_e += edit_dist(rn, hn); cs_n += len(rn)
            ref_en = norm_en_words(ref_raw)
            hyp_en = set(norm_en_words(hyp))
            cs_en_tot += len(ref_en)
            cs_en_hit += sum(1 for w in ref_en if w in hyp_en)
        elif bkt == "en":
            hyp = mlx_whisper.transcribe(read16k(wp), path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="en")["text"]
            rw, hw = norm_en_words(ref_raw), norm_en_words(hyp)
            en_e += edit_dist(rw, hw); en_n += len(rw)

    data["summary"]["arms"][arm_id]["eval"] = {
        "cam_vs_gt": round(float(np.mean(cam_gt)), 4),
        "cam_vs_base": round(float(np.mean(cam_base)), 4),
        "zh_core_cer": round(100.0 * zh_c_e / max(zh_c_n, 1), 2),
        "zh_short_cer": round(100.0 * zh_s_e / max(zh_s_n, 1), 2),
        "cs_zh_cer": round(100.0 * cs_e / max(cs_n, 1), 2),
        "cs_en_recall": round(100.0 * cs_en_hit / max(cs_en_tot, 1), 1),
        "en_wer": round(100.0 * en_e / max(en_n, 1), 2),
    }
    print(f"[EVAL] {arm_id:16s} | {data['summary']['arms'][arm_id]['eval']}", flush=True)

man_p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
"""
        subprocess.run([ai_py, "-c", eval_code, str(man_p)], check=True)
        summary = json.loads(man_p.read_text())["summary"]

    # Pick 16 representative utterances (4 per bucket) for the HTML audition page
    aud_rows = []
    for b in ("zh_core", "zh_short", "cs", "en"):
        aud_rows.extend([r for r in manifest_rows if r["bucket"] == b][:4])
    write_audition_html(out_dir, aud_rows, arm_meta, summary)
    print(f"\n=== AUDIT COMPLETE: {out_dir / 'index.html'} ===")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
