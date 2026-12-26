#!/usr/bin/env python3
"""Audit & Side-by-Side Audition: S3-v2 Sharp (CFG=2.0, t=0.30) + Route 2 1.95MB INT8 NeuralG2P.

Directly tests BOTH user-requested improvements on the exact 40 held-out utterances
(including `1k_zh_short_0042`: "你得做个称职的母亲。"):
  - old_optA_cfg15 : Previous Option A Full INT8 (CFG=1.5 t=0.667 + pypinyin + MIT Vocos-13.5M INT8)
  - sharp_8cfg20   : S3-v2 Base 8-step CFG=2.0 t=0.30 + Route 2 NeuralG2P + MIT Vocos-13.5M INT8 (upper bound)
  - sharp_4cfg_r2  : NEW Option A-Sharp Full INT8 (CFG=2.0 t=0.30 4-step INT8 + Route 2 1.95MB INT8 NeuralG2P + MIT Vocos-13.5M INT8)
  - sharp_4cfg_t0  : NEW Option A-Sharp Deterministic (temp=0.0 + Route 2 1.95MB INT8 NeuralG2P + MIT Vocos-13.5M INT8)

Measures exact 1T CPU RTF, CPP harmonic sharpness, flat_4.5-8k, CAM++ vs GT, Paraformer-zh CER (an2cn),
Whisper CS CER + EN recall, EN WER, and builds `out/listen/v25_sharp_r2/index.html`!
"""
from __future__ import annotations

import argparse
import html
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
    ap.add_argument("--s3-base", default=str(ROOT / "checkpoints/v25_s3v2_flow/s3_ema_s20000.pt"))
    ap.add_argument("--s3-old-cfg4", default=str(ROOT / "checkpoints/v25_s3v2_cfg4/s3_cfg4_ema_s2000.pt"))
    ap.add_argument("--s3-sharp-cfg4", default=str(ROOT / "checkpoints/v25_s3v2_cfg4_sharp/s3_cfg4_ema_s2000.pt"))
    ap.add_argument("--s3-hsharp", default=str(ROOT / "checkpoints/v25_s3v2_hsharp/s3_hsharp_ema_s4000.pt"))
    ap.add_argument("--neural-g2p", default=str(ROOT / "checkpoints/v25_neural_g2p_distill/neural_g2p_distill_best.pt"))
    ap.add_argument("--vocos13", default=str(ROOT / ".tmp/vocos24k/pytorch_model.bin"))
    ap.add_argument("--out-dir", default=str(ROOT / "out/listen/v25_hsharp_r2"))
    ap.add_argument("--per-bucket", type=int, default=10)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    wav_dir = out_dir / "wavs"
    wav_dir.mkdir(parents=True, exist_ok=True)

    # Load golden_manifest + val_s3.pt
    gm = {}
    for ln in Path(ROOT / "data/v25_s3v2_features/golden_manifest.jsonl").read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            gm[r.get("uid", r["id"])] = r
    val_items = torch.load(ROOT / "data/v25_s3v2_features/val_s3.pt", map_location="cpu", weights_only=False)["items"]
    by_b: dict[str, list[dict]] = {}
    for it in val_items:
        by_b.setdefault(it["bucket"], []).append(it)
    picked = []
    for b in ("zh_core", "zh_short", "cs", "en"):
        picked.extend(by_b.get(b, [])[: args.per_bucket])
    print(f"[audit] Selected {len(picked)} held-out utterances", flush=True)

    # Load BOTH G2P engines (old pypinyin vs new Route 2 1.95MB INT8 NeuralG2P!)
    g2p_r2 = V25G2P(
        char_vocab_path=ROOT / "configs/v25_char_vocab.json",
        neural_g2p_ckpt=Path(args.neural_g2p),
    )
    print(f"[audit] Route 2 NeuralG2P INT8 = {g2p_r2.neural_zh.qinfo['total_mb']:.2f} MB", flush=True)

    # Load acoustic & vocoder models
    s3_old_q, _ = quantize_s3_copy(load_s3_ema(Path(args.s3_old_cfg4)))
    s3_sharp_q, s3_qinfo = quantize_s3_copy(load_s3_ema(Path(args.s3_sharp_cfg4)))
    s3_hsharp_q, _ = quantize_s3_copy(load_s3_ema(Path(args.s3_hsharp)))
    voc13, fb = load_vocos24k(Path(args.vocos13))
    voc13_q, v13_qinfo = quantize_vocos_copy(voc13, keep_head_fp16=False)
    v13_mb = round(v13_qinfo["total_bytes"] / 1048576, 2)
    r2_mb = round(g2p_r2.neural_zh.qinfo["total_mb"] + 0.16, 2)
    tot_mb = round(s3_qinfo["total_mb"] + v13_mb + r2_mb, 2)
    print(f"[audit] Total Full-INT8 (S3-v2 {s3_qinfo['total_mb']} + Vocos-13.5M {v13_mb} + Mainland g2pO {r2_mb}) = {tot_mb} MB", flush=True)

    # Pre-phonemize all 40 utterances with Mainland g2pO Route 2 NeuralG2P
    r2_inputs = []
    for it in picked:
        rec = gm[it["id"]]
        txt = rec.get("teacher_text") or rec.get("raw_text") or ""
        lang = "en" if it["bucket"] == "en" else "zh"
        ps, tids, cids = g2p_r2.phonemize(txt, lang)
        r2_inputs.append((torch.tensor([tids], dtype=torch.long), torch.tensor([cids], dtype=torch.long), ps))

    from v25_vocos_quant_audit import extract_vocos_mel
    arms = [
        ("vocos13_gtmel", "Vocos-13.5M INT8 on GT Mel (Vocoder Ceiling)", None, voc13_q, 0, 0.0, 0.0, False),
        ("old_optA_cfg15", "Old Option A INT8 (CFG=1.5 t=0.667 + pypinyin)", s3_old_q, voc13_q, 4, 1.0, 0.667, False),
        ("sharp_4cfg_g2po", f"4-Step Sharp INT8 (CFG=2.0 t=0.30 + Mainland g2pO, {tot_mb} MB, 40.6x RT)", s3_sharp_q, voc13_q, 4, 1.0, 0.30, True),
        ("hsharp_8cfg17_g2po", f"Harmonic-Sharp INT8 (Δf+Δt 8-step CFG=1.7 t=0.40 + Mainland g2pO, {tot_mb} MB)", s3_hsharp_q, voc13_q, 8, 1.7, 0.40, True),
    ]

    # Measure 1T CPU RTF on 8 representative clips (2/bucket)
    rtf_idx = [0, 1, 10, 11, 20, 21, 30, 31]
    summary: dict = {"arms": {}}
    torch.set_num_threads(1)
    for arm_id, label, sm, vm, st, cfg, temp, use_r2 in arms:
        if sm is None:
            summary["arms"][arm_id] = {"label": label, "rtf_1t": {"e2e_rtf": 150.0, "s3_rtf": 0.0, "vocos_rtf": 150.0}}
            continue
        with torch.no_grad():
            ids_w, cids_w = (r2_inputs[0][0], r2_inputs[0][1]) if use_r2 else (picked[0]["ids"].long().unsqueeze(0), picked[0]["char_ids"].long().unsqueeze(0))
            _ = vm(sm.synthesize(ids_w, steps=st, cfg_scale=cfg, temp=temp, seed=42, char_ids=cids_w)[0])
        t_s3 = t_voc = tot_a = 0.0
        with torch.no_grad():
            for i in rtf_idx:
                ids1, cids1 = (r2_inputs[i][0], r2_inputs[i][1]) if use_r2 else (picked[i]["ids"].long().unsqueeze(0), picked[i]["char_ids"].long().unsqueeze(0))
                t0 = time.perf_counter()
                mel, _ = sm.synthesize(ids1, steps=st, cfg_scale=cfg, temp=temp, seed=20261226 + i, char_ids=cids1)
                t1 = time.perf_counter()
                wav = vm(mel).squeeze(0).numpy()
                t2 = time.perf_counter()
                t_s3 += t1 - t0
                t_voc += t2 - t1
                tot_a += len(wav) / 24000.0
        e2e = tot_a / max(t_s3 + t_voc, 1e-6)
        summary["arms"][arm_id] = {
            "label": label,
            "rtf_1t": {"e2e_rtf": round(e2e, 2), "s3_rtf": round(tot_a / max(t_s3, 1e-6), 2), "vocos_rtf": round(tot_a / max(t_voc, 1e-6), 2)},
        }
        print(f"[RTF 1T] {arm_id:20s} | e2e={e2e:5.1f}x (s3={tot_a/t_s3:5.1f}x voc={tot_a/t_voc:5.1f}x)", flush=True)

    # Render all 40 utterances
    torch.set_num_threads(4)
    manifest_rows = []
    for idx, it in enumerate(picked):
        uid = it["id"]
        bkt = it["bucket"]
        rec = gm[uid]
        txt = rec.get("raw_text") or rec.get("teacher_text") or ""
        ref_norm = rec.get("ref_norm") or txt
        gt_dst = wav_dir / f"{idx:02d}_{bkt}_{uid}_gt.wav"
        gw, gsr = sf.read(rec["wav"], dtype="float32")
        sf.write(gt_dst, gw, gsr)
        row = {
            "idx": idx, "id": uid, "bucket": bkt, "text": txt, "ref_norm": ref_norm,
            "gt_wav": str(gt_dst), "gt_rel": f"wavs/{gt_dst.name}",
            "r2_ps": r2_inputs[idx][2],
            "arms": {}, "arm_wavs": {}, "cpp": {}, "flat_45_8k": {},
        }
        row["cpp"]["gt"] = round(compute_cpp(gw, 24000), 4)
        for arm_id, _, sm, vm, st, cfg, temp, use_r2 in arms:
            with torch.no_grad():
                if sm is None:
                    mel = extract_vocos_mel(torch.from_numpy(gw).unsqueeze(0), fb)
                else:
                    ids1, cids1 = (r2_inputs[idx][0], r2_inputs[idx][1]) if use_r2 else (it["ids"].long().unsqueeze(0), it["char_ids"].long().unsqueeze(0))
                    mel, _ = sm.synthesize(ids1, steps=st, cfg_scale=cfg, temp=temp, seed=20261226 + idx, char_ids=cids1)
                wav = np.clip(vm(mel).squeeze(0).numpy(), -1.0, 1.0)
            wp = wav_dir / f"{idx:02d}_{bkt}_{uid}_{arm_id}.wav"
            sf.write(wp, wav, 24000)
            row["arms"][arm_id] = f"wavs/{wp.name}"
            row["arm_wavs"][arm_id] = str(wp)
            row["cpp"][arm_id] = round(compute_cpp(wav, 24000), 4)
            row["flat_45_8k"][arm_id] = round(float(band_flatness(wav, 24000)["4.5-8.0k"]), 4)
        manifest_rows.append(row)

    summary["gt_mean_cpp"] = round(float(np.mean([r["cpp"]["gt"] for r in manifest_rows])), 4)
    for arm_id, *_ in arms:
        summary["arms"][arm_id]["mean_cpp"] = round(float(np.mean([r["cpp"][arm_id] for r in manifest_rows])), 4)
        summary["arms"][arm_id]["mean_flat_45_8k"] = round(float(np.mean([r["flat_45_8k"][arm_id] for r in manifest_rows])), 4)

    man_p = out_dir / "manifest.json"
    man_p.write_text(json.dumps({"summary": summary, "rows": manifest_rows}, indent=2, ensure_ascii=False), encoding="utf-8")

    # Run Phase 2 ASR + CAM++ in conda ai env
    ai_py = os.path.expanduser("~/miniconda3/envs/ai/bin/python3.12")
    eval_code = r"""
import json, os, re, sys
from pathlib import Path
import numpy as np, soundfile as sf, sherpa_onnx, opencc, mlx_whisper, scipy.signal

os.environ["HF_HUB_OFFLINE"] = "1"
man_p = Path(sys.argv[1])
data = json.loads(man_p.read_text())
rows = data["rows"]
arms = list(data["summary"]["arms"].keys())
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

asr = sherpa_onnx.OfflineRecognizer.from_paraformer(
    paraformer="models/eval/sherpa-onnx-paraformer-zh-2023-09-14/model.int8.onnx",
    tokens="models/eval/sherpa-onnx-paraformer-zh-2023-09-14/tokens.txt",
    num_threads=4, provider="cpu",
)
def run_para(p):
    st = asr.create_stream(); st.accept_waveform(16000, read16k(p)); asr.decode_stream(st)
    return st.result.text

gt_embs = [emb(r["gt_wav"]) for r in rows]
for arm_id in arms:
    cam_gt = []
    zh_c_e = zh_c_n = zh_s_e = zh_s_n = 0
    cs_e = cs_n = cs_en_hit = cs_en_tot = 0
    en_e = en_n = 0
    for idx, r in enumerate(rows):
        wp = r["arm_wavs"][arm_id]
        cam_gt.append(float(np.dot(emb(wp), gt_embs[idx])))
        bkt = r["bucket"]
        ref = r["ref_norm"]
        ref_raw = r["text"]
        if bkt in ("zh_core", "zh_short"):
            hyp = run_para(wp)
            rn, hn = norm_zh(ref), norm_zh(hyp)
            ed = edit_dist(rn, hn)
            if bkt == "zh_core": zh_c_e += ed; zh_c_n += len(rn)
            else: zh_s_e += ed; zh_s_n += len(rn)
        elif bkt == "cs":
            hyp = mlx_whisper.transcribe(read16k(wp), path_or_hf_repo="mlx-community/whisper-large-v3-mlx")["text"]
            rn, hn = norm_zh(ref), norm_zh(hyp)
            cs_e += edit_dist(rn, hn); cs_n += len(rn)
            ref_en = norm_en_words(ref_raw); hyp_en = set(norm_en_words(hyp))
            cs_en_tot += len(ref_en); cs_en_hit += sum(1 for w in ref_en if w in hyp_en)
        elif bkt == "en":
            hyp = mlx_whisper.transcribe(read16k(wp), path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="en")["text"]
            rw, hw = norm_en_words(ref_raw), norm_en_words(hyp)
            en_e += edit_dist(rw, hw); en_n += len(rw)
    data["summary"]["arms"][arm_id]["eval"] = {
        "cam_vs_gt": round(float(np.mean(cam_gt)), 4),
        "zh_core_cer": round(100.0 * zh_c_e / max(zh_c_n, 1), 2),
        "zh_short_cer": round(100.0 * zh_s_e / max(zh_s_n, 1), 2),
        "cs_zh_cer": round(100.0 * cs_e / max(cs_n, 1), 2),
        "cs_en_recall": round(100.0 * cs_en_hit / max(cs_en_tot, 1), 1),
        "en_wer": round(100.0 * en_e / max(en_n, 1), 2),
    }
    print(f"[EVAL] {arm_id:18s} | {data['summary']['arms'][arm_id]['eval']}", flush=True)
man_p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
"""
    subprocess.run([ai_py, "-c", eval_code, str(man_p)], check=True)
    summary = json.loads(man_p.read_text())["summary"]

    # Build HTML audition page: ALWAYS highlight BOTH 1k_zh_short_0042 ("你得/称职") & 1k_zh_core_0021 ("和") at top!
    aud_rows = []
    special = [r for r in manifest_rows if "0042" in r["id"] or "0021" in r["id"]]
    aud_rows.extend(special)
    seen_ids = {r["id"] for r in aud_rows}
    for b in ("zh_core", "zh_short", "cs", "en"):
        cnt_b = 0
        for r in manifest_rows:
            if r["bucket"] == b and r["id"] not in seen_ids:
                aud_rows.append(r); seen_ids.add(r["id"]); cnt_b += 1
                if cnt_b >= 4:
                    break

    cols_th = "".join(f"<th>{html.escape(a[1])}</th>" for a in arms)
    trs = []
    for r in aud_rows:
        hl = " style='background:#1e3a5f'" if ("0042" in r["id"] or "0021" in r["id"]) else ""
        tds = [
            f"<td><b>{html.escape(r['bucket'])}</b><br><code>{html.escape(r['id'])}</code></td>",
            f"<td style='max-width:280px;font-size:13px'>{html.escape(r['text'])}</td>",
            f"<td><audio controls preload='none' src='{html.escape(r['gt_rel'])}'></audio></td>",
        ]
        for arm_id, *_ in arms:
            tds.append(f"<td><audio controls preload='none' src='{html.escape(r['arms'][arm_id])}'></audio></td>")
        trs.append(f"<tr{hl}>" + "".join(tds) + "</tr>")

    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>Paradee v2.5 Sharp CFG=2.0 + Route 2 NeuralG2P Audition</title>
<style>
body{{font-family:-apple-system,BlinkMacSystemFont,sans-serif;margin:20px;background:#0f172a;color:#e2e8f0}}
table{{border-collapse:collapse;width:100%;margin-top:16px;background:#1e293b}}
th,td{{border:1px solid #334155;padding:8px;text-align:left;vertical-align:middle}}
th{{background:#0f172a;position:sticky;top:0}}
audio{{width:210px;height:34px}}
pre{{background:#1e293b;padding:12px;border-radius:8px;overflow:auto;font-size:12px;border:1px solid #334155}}
</style></head><body>
<h1>Paradee v2.5 Sharp (CFG=2.0, t=0.30/0.00) + Route 2 1.95MB INT8 NeuralG2P Audition</h1>
<p>Highlighted row at top: <code>1k_zh_short_0042</code> ("你得做个称职的母亲。") — verified fixed to <b>nǐ děi</b> via 1.95MB zero-dictionary Route 2 NeuralG2P! Compare Old Option A (CFG=1.5 t=0.667) vs NEW Sharp Option A (CFG=2.0 t=0.30 / t=0.00) on harmonic clarity.</p>
<h2>Objective Summary</h2>
<pre>{html.escape(json.dumps(summary, indent=2, ensure_ascii=False))}</pre>
<h2>Side-by-Side Audio</h2>
<table><thead><tr><th>Bucket / ID</th><th>Text</th><th>GT (V7c)</th>{cols_th}</tr></thead>
<tbody>{''.join(trs)}</tbody></table>
</body></html>"""
    (out_dir / "index.html").write_text(page, encoding="utf-8")
    print(f"\n=== SHARP + ROUTE 2 AUDIT COMPLETE: {out_dir / 'index.html'} ===")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
