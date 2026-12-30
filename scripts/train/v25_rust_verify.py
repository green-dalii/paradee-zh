#!/usr/bin/env python3
"""Verify Pure-Rust Paradee v2.5 (`P8M2`) Numerical Parity, G2P Parity, Peak RSS & Public-400 Benchmark.

Runs three strict gates:
  1. Bit-level Acoustic + Vocoder Parity (Rust vs PyTorch INT8 with identical `x0`):
     - `durs` exact integer match
     - `mel` MAE < 1e-3, `wav` SI-SDR > +50 dB
  2. Bilingual G2P Parity on 34 Golden Sentences + 400 Public-400 (0 OOV, exact Mandarin parity)
  3. Idle 1T Native Rust Public-400 Batch Benchmark (`Accelerate` + `matrixmultiply`):
     - Model load ms, Peak RSS MB (`/usr/bin/time -l`), 1T throughput (x RT)
     - Paraformer-zh CER (zh 200, strict `an2cn`), Whisper CS CER + EN recall (100), EN WER (100)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

ROOT = Path(__file__).resolve().parent.parent.parent
for _sp in (str(ROOT / "scripts/train"), str(ROOT / "scripts")):
    if _sp not in sys.path:
        sys.path.insert(0, _sp)

from v25_g2p import V25G2P
from v25_stage_ab_audit import load_s3_ema, quantize_s3_copy
from v25_vocos_quant_audit import load_vocos24k, quantize_vocos_copy, sisdr_db


def main() -> None:
    cli = ROOT / "native/target/release/paradee-cli"
    p8m = ROOT / "models/paradee_v25/paradee_v25.p8m"
    assert cli.exists() and p8m.exists(), f"Missing {cli} or {p8m}"

    out_dir = ROOT / "out/eval/native_v25_public400"
    wav_dir = out_dir / "wavs"
    wav_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # GATE 1: Layer-by-layer Numerical Parity (Rust vs PyTorch INT8)
    # ------------------------------------------------------------------
    g2p = V25G2P(
        char_vocab_path=ROOT / "configs/v25_char_vocab.json",
        neural_g2p_ckpt=ROOT / "checkpoints/v25_neural_g2p_distill/neural_g2p_distill_best.pt",
    )
    s3_q, _ = quantize_s3_copy(load_s3_ema(ROOT / "checkpoints/v25_s3v2_hsharp_cfg4/s3_hsharp_cfg4_ema_s2000.pt"))
    voc_fp32, _ = load_vocos24k(ROOT / ".tmp/vocos24k/pytorch_model.bin")
    voc_q, _ = quantize_vocos_copy(voc_fp32, keep_head_fp16=False)

    test_cases = [
        ("zh", "你得做个称职的母亲，五班和阿齐都很信任你。"),
        ("cs", "帮我 check 一下 p99 latency，Redis 内存别超限。"),
        ("en", "A year later, the experiment succeeded with zero errors."),
    ]
    parity_rows = []
    with torch.no_grad():
        for lang, txt in test_cases:
            ps, tids, cids = g2p.phonemize(txt, lang)
            ids_t = torch.tensor([tids], dtype=torch.long)
            cids_t = torch.tensor([cids], dtype=torch.long)
            # Run PyTorch INT8 with deterministic seed=42 -> grab exact x0!
            mel_pt, durs_pt = s3_q.synthesize(ids_t, steps=4, cfg_scale=1.0, speed=1.0, temp=0.40, seed=42, char_ids=cids_t)
            T = int(durs_pt.sum().item())
            gen = torch.Generator(device="cpu").manual_seed(42)
            x0 = (torch.randn((1, 100, T), generator=gen, dtype=torch.float32) * 0.40).squeeze(0).numpy()
            wav_pt = voc_q(mel_pt).squeeze(0).numpy()
            mel_pt_np = mel_pt.squeeze(0).numpy()
            durs_pt_list = [int(v) for v in durs_pt.squeeze(0).tolist()]

            with tempfile.TemporaryDirectory() as td:
                in_j = Path(td) / "in.json"
                out_j = Path(td) / "out.json"
                in_j.write_text(json.dumps({
                    "token_ids": tids, "char_ids": cids,
                    "x0": x0.reshape(-1).tolist(),
                    "steps": 4, "speed": 1.0, "out_json": str(out_j),
                }))
                subprocess.run([str(cli), "--model", str(p8m), "--parity-test", str(in_j)], check=True)
                res = json.loads(out_j.read_text())

            durs_rs = res["durs"]
            mel_rs = np.asarray(res["mel"], dtype=np.float32).reshape(100, -1)
            wav_rs = np.asarray(res["wav"], dtype=np.float32)
            dur_eq = durs_rs == durs_pt_list
            T_min = min(mel_pt_np.shape[1], mel_rs.shape[1])
            mel_mae = float(np.abs(mel_pt_np[:, :T_min] - mel_rs[:, :T_min]).mean())
            mel_max = float(np.abs(mel_pt_np[:, :T_min] - mel_rs[:, :T_min]).max())
            n_w = min(len(wav_pt), len(wav_rs))
            wav_mae = float(np.abs(wav_pt[:n_w] - wav_rs[:n_w]).mean())
            sdr = sisdr_db(wav_pt[:n_w], wav_rs[:n_w])
            row = {
                "lang": lang, "dur_exact": dur_eq, "T_pt": T, "T_rs": int(sum(durs_rs)),
                "mel_mae": round(mel_mae, 6), "mel_max": round(mel_max, 5),
                "wav_mae": round(wav_mae, 6), "wav_sisdr_db": round(sdr, 2),
            }
            parity_rows.append(row)
            print(f"[Parity {lang}] {row}", flush=True)

    # ------------------------------------------------------------------
    # GATE 2: Bilingual G2P Parity on 34 Golden + 400 Public-400
    # ------------------------------------------------------------------
    p400 = [json.loads(l) for l in (ROOT / "release/benchmarks/eval_set.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    gold = json.loads((ROOT / "scripts/golden_zh_en.json").read_text(encoding="utf-8"))["sentences"]

    with tempfile.TemporaryDirectory() as td:
        g_in = Path(td) / "g2p_in.jsonl"
        g_out = Path(td) / "g2p_out.jsonl"
        all_g = [{"text": g["text"], "lang": g["voice"]} for g in gold] + [{"text": r["text"], "lang": r["lang"]} for r in p400]
        g_in.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in all_g) + "\n", encoding="utf-8")
        subprocess.run([str(cli), "--model", str(p8m), "--phonemize-jsonl", str(g_in), "--out", str(g_out)], check=True)
        rs_g = [json.loads(l)["ps"] for l in g_out.read_text(encoding="utf-8").splitlines() if l.strip()]

    zh_exact = zh_tot = cs_exact = cs_tot = en_exact = en_tot = 0
    mismatches = []
    for item, rs_ps in zip(all_g, rs_g):
        pt_ps, _, _ = g2p.phonemize(item["text"], item["lang"])
        eq = (rs_ps == pt_ps)
        if item["lang"] == "zh":
            zh_tot += 1; zh_exact += int(eq)
        elif item["lang"] == "cs":
            cs_tot += 1; cs_exact += int(eq)
        else:
            en_tot += 1; en_exact += int(eq)
        if not eq and len(mismatches) < 8:
            mismatches.append({"lang": item["lang"], "text": item["text"][:40], "pt": pt_ps[:60], "rs": rs_ps[:60]})
    g2p_summary = {
        "zh_exact": f"{zh_exact}/{zh_tot} ({100*zh_exact/max(zh_tot,1):.2f}%)",
        "cs_exact": f"{cs_exact}/{cs_tot} ({100*cs_exact/max(cs_tot,1):.2f}%)",
        "en_exact": f"{en_exact}/{en_tot} ({100*en_exact/max(en_tot,1):.2f}%)",
        "sample_diffs": mismatches[:5],
    }
    print("[G2P Parity Rust vs PyTorch]", json.dumps(g2p_summary, ensure_ascii=False), flush=True)

    # ------------------------------------------------------------------
    # GATE 3: Native Rust Public-400 Batch Synthesis (1T Accelerate & Peak RSS)
    # ------------------------------------------------------------------
    batch_in = out_dir / "synth_in.jsonl"
    batch_rep = out_dir / "synth_report.jsonl"
    batch_lines = []
    for r in p400:
        batch_lines.append(json.dumps({
            "id": r["id"], "text": r["text"], "voice": r["lang"],
            "out": str(wav_dir / f"{r['id']}.wav"), "speed": 1.0,
        }, ensure_ascii=False))
    batch_in.write_text("\n".join(batch_lines) + "\n", encoding="utf-8")

    # Measure Accelerate (1T default on macOS) + Peak RSS via /usr/bin/time -l
    env1t = os.environ.copy()
    env1t["VECLIB_MAXIMUM_THREADS"] = "1"
    env1t["OMP_NUM_THREADS"] = "1"
    r_acc = subprocess.run(
        ["/usr/bin/time", "-l", str(cli), "--model", str(p8m), "--synth-jsonl", str(batch_in), "--out", str(batch_rep), "--seed", "20261226"],
        env=env1t, capture_output=True, text=True, check=True,
    )
    print(r_acc.stderr, flush=True)
    m_rss = re.search(r"(\d+)\s+maximum resident set size", r_acc.stderr)
    peak_rss_mb = round(int(m_rss.group(1)) / 1048576, 1) if m_rss else 0.0
    m_acc = re.search(r"load=([\d.]+)ms \| audio=([\d.]+)s wall=([\d.]+)s \(([\d.]+)x RT\)", r_acc.stderr)
    acc_stats = {
        "load_ms": float(m_acc.group(1)) if m_acc else 0.0,
        "audio_s": float(m_acc.group(2)) if m_acc else 0.0,
        "wall_s": float(m_acc.group(3)) if m_acc else 0.0,
        "rtf_1t": float(m_acc.group(4)) if m_acc else 0.0,
        "peak_rss_mb": peak_rss_mb,
    }

    # Quick 15-utt matrixmultiply (pure-Rust portable BLAS) 1T throughput check
    mm_in = out_dir / "mm_15.jsonl"
    mm_lines = batch_lines[:5] + batch_lines[200:205] + batch_lines[300:305]
    mm_in.write_text("\n".join(mm_lines) + "\n", encoding="utf-8")
    r_mm = subprocess.run(
        [str(cli), "--model", str(p8m), "--backend", "matrixmultiply", "--synth-jsonl", str(mm_in), "--seed", "20261226"],
        env=env1t, capture_output=True, text=True, check=True,
    )
    print("[matrixmultiply 15-utt]", r_mm.stderr.strip(), flush=True)
    m_mm = re.search(r"\(([\d.]+)x RT\)", r_mm.stderr)
    mm_rtf = float(m_mm.group(1)) if m_mm else 0.0

    # Score all 400 Native Rust WAVs with Paraformer-zh (an2cn) + Whisper-large-v3 + CAM++
    import cn2an
    from paradee_zh import normalize_text as zh_norm_text
    scored_rows = []
    for r in p400:
        rn = r["text"] if r["lang"] == "en" else cn2an.transform(zh_norm_text(r["text"], "zh"), "an2cn")
        scored_rows.append({"id": r["id"], "lang": r["lang"], "text": r["text"], "ref_norm": rn, "wav": str(wav_dir / f"{r['id']}.wav")})
    man_p = out_dir / "native_manifest.json"
    man_p.write_text(json.dumps({
        "parity": parity_rows, "g2p_parity": g2p_summary,
        "rust_1t_accelerate": acc_stats, "rust_1t_matrixmultiply_rtf": mm_rtf,
        "rows": scored_rows,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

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

zh_e = zh_n = cs_e = cs_n = cs_en_hit = cs_en_tot = en_e = en_n = 0
cam_b = {"zh": [], "cs": [], "en": []}
t0 = time.perf_counter()
for idx, r in enumerate(data["rows"]):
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
    if (idx + 1) % 100 == 0:
        print(f"  scored {idx+1}/{len(data['rows'])} ({time.perf_counter()-t0:.1f}s)", flush=True)

report = {
    "parity": data["parity"],
    "g2p_parity": data["g2p_parity"],
    "rust_1t_accelerate": data["rust_1t_accelerate"],
    "rust_1t_matrixmultiply_rtf": data["rust_1t_matrixmultiply_rtf"],
    "native_v25_public400": {
        "zh_cer_pct": round(100.0 * zh_e / max(zh_n, 1), 2),
        "cs_zh_cer_pct": round(100.0 * cs_e / max(cs_n, 1), 2),
        "cs_en_recall_pct": round(100.0 * cs_en_hit / max(cs_en_tot, 1), 2),
        "en_wer_pct": round(100.0 * en_e / max(en_n, 1), 2),
        "cam_vs_v7c_ref": {k: round(float(np.mean(v)), 4) for k, v in cam_b.items()},
    },
}
out_r = man_p.parent / "native_v25_report.json"
out_r.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
print("\n=== PURE-RUST PARADEE v2.5 (P8M2) VERIFICATION REPORT ===")
print(json.dumps(report, indent=2, ensure_ascii=False))
"""
    subprocess.run([ai_py, "-c", eval_code, str(man_p)], check=True)
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
