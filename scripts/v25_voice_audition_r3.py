#!/usr/bin/env python3
"""v2.5 Step A Round-3: Zero-Split Same-Voice Self-Bootstrap Audition (Path A vs Path C).

Fixes the mid-sentence ZH<->EN voice split identified by user audition in Round-2 (where
stitching two different humans SSB0009 + af_heart caused a vocal-tract jump on code-switching).

How Path A (Same-Voice Self-Bootstrap) eliminates cross-person seams:
  1. Using 100% pure real human SSB0009 (SSB00090015 lively long clip + SSB00090002 question clip,
     ZERO af_heart), synthesize 4 candidate clips of a disjoint English anchor sentence.
  2. Score each candidate by CAM++ similarity to real SSB0009 + Whisper EN WER; select the
     cleanest candidate that stays 100% inside SSB0009's own vocal tract.
  3. Build 4 zero-cross-person-stitching candidates:
       - V7a: Pure SSB0009 (0015 + 0002, zero EN anchor) — pure Mandarin baseline
       - V7b: SSB0009 (0015 + 0002 + self-bootstrapped EN) — Path A Flagship #1
       - V7c: SSB0009 (0015 + self-bootstrapped EN) — Path A Flagship #2 (leaner V6b style)
       - V7d: Real LibriTTS-R native female — Path C dedicated pure-EN voice reference
  4. Score every output on ASR error (Paraformer/Whisper) AND CAM++ similarity vs real SSB0009
     (directly quantifying cross-lingual voice consistency!).

Output: out/listen/v25_voice_audition_r3/index.html
Run in conda `ai` env:
    HF_HUB_OFFLINE=1 PATH="/opt/homebrew/bin:$PATH" ~/miniconda3/envs/ai/bin/python scripts/v25_voice_audition_r3.py
"""
from __future__ import annotations

import glob
import html
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import v25_gen_corpus as G  # noqa: E402

OUT_DIR = ROOT / "out" / "listen" / "v25_voice_audition_r3"

# Disjoint English anchor sentence (does NOT overlap with en_conv / en_tech test sentences!)
BOOTSTRAP_EN_TEXT = (
    "The afternoon breeze felt cool and refreshing as we walked along the quiet river path together."
)

AUDITION_SENTS = [
    {
        "id": "zh_conv",
        "bucket": "zh_core",
        "lang": "zh",
        "label": "日常口语对话（语气/自然度）",
        "text": "说实话，我本来以为今天肯定下暴雨，结果出门一看，太阳大得眼睛都睁不开。",
    },
    {
        "id": "zh_erhua1",
        "bucket": "zh_core",
        "lang": "zh",
        "label": "北京儿化难例 1（同 R1/R2 对比）",
        "text": "胡同口那家小馆儿的豆汁儿和焦圈儿特别地道，待会儿咱俩去尝尝吧。",
    },
    {
        "id": "zh_erhua2",
        "bucket": "zh_core",
        "lang": "zh",
        "label": "北京儿化难例 2（生活口语）",
        "text": "周末咱们一块儿去公园遛弯儿，顺便买点儿糖葫芦吃吧。",
    },
    {
        "id": "zh_num",
        "bucket": "zh_core",
        "lang": "zh",
        "label": "数字/金额/日期（已过 pre-TN）",
        "text": "二零二六年八月十四号下午两点零五分，订单金额一万两千五百元已经到账。",
    },
    {
        "id": "cs_tech",
        "bucket": "cs",
        "lang": "zh",
        "label": "高密技术混读 1（同 R2 对比割裂感）",
        "text": "这个 PR 我下午再 review 一下，把 Kubernetes 的 Redis cache endpoint 修好就能 merge 了。",
    },
    {
        "id": "cs_rapid",
        "bucket": "cs",
        "lang": "zh",
        "label": "高频中英交替混读 2（割裂感压力测试）",
        "text": "今天早上打开 Slack 看到 prod cluster 报 OOM，赶紧 rollback 到昨天的 stable release 了。",
    },
    {
        "id": "en_conv",
        "bucket": "en",
        "lang": "en",
        "label": "自然英语对话",
        "text": "Honestly, I thought the rain would last all afternoon, but the sky cleared up right before dinner.",
    },
    {
        "id": "en_tech",
        "bucket": "en",
        "lang": "en",
        "label": "自然英语技术句",
        "text": "Our new pure Rust runtime cuts peak memory by sixteen times while streaming audio in thirty-eight milliseconds.",
    },
]


def resample_linear(x: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    if sr_in == sr_out:
        return x.astype(np.float32)
    n_out = int(round(len(x) * sr_out / sr_in))
    t_in = np.linspace(0.0, 1.0, len(x), endpoint=False)
    t_out = np.linspace(0.0, 1.0, n_out, endpoint=False)
    return np.interp(t_out, t_in, x).astype(np.float32)


def concat_matched(paths: list[Path], out_path: Path, sr_target: int = 24000, pause_s: float = 0.22) -> Path:
    parts = []
    ref_rms = None
    for i, p in enumerate(paths):
        y, sr = sf.read(p, dtype="float32")
        if y.ndim > 1:
            y = y.mean(axis=1)
        y = resample_linear(y, sr, sr_target)
        rms = float(np.sqrt(np.mean(y * y)) + 1e-8)
        if ref_rms is None:
            ref_rms = rms
        else:
            y = np.clip(y * (ref_rms / rms), -0.95, 0.95)
        if i > 0:
            parts.append(np.zeros(int(sr_target * pause_s), dtype=np.float32))
        parts.append(y)
    sf.write(out_path, np.concatenate(parts), sr_target)
    return out_path


def make_campplus():
    import sherpa_onnx

    model = ROOT / "models" / "eval" / "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"
    cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(model), num_threads=2, provider="cpu")
    return sherpa_onnx.SpeakerEmbeddingExtractor(cfg)


def spk_emb(ext, wav_path: Path) -> np.ndarray:
    x, sr = sf.read(wav_path, dtype="float32")
    if x.ndim > 1:
        x = x.mean(axis=1)
    x16 = resample_linear(x, sr, 16000)
    s = ext.create_stream()
    s.accept_waveform(16000, x16)
    s.input_finished()
    v = np.asarray(ext.compute(s), dtype=np.float32)
    return v / (np.linalg.norm(v) + 1e-8)


def estimate_median_f0(wav_path: Path) -> float:
    x, sr = sf.read(wav_path, dtype="float32")
    if x.ndim > 1:
        x = x.mean(axis=1)
    frame = int(sr * 0.04)
    hop = int(sr * 0.02)
    f0s = []
    min_lag, max_lag = int(sr / 360), int(sr / 85)
    for i in range(0, len(x) - frame, hop):
        seg = x[i : i + frame]
        if np.sqrt(np.mean(seg * seg)) < 0.02:
            continue
        seg = seg - seg.mean()
        ac = np.correlate(seg, seg, mode="full")[frame - 1 :]
        if ac[0] <= 1e-8:
            continue
        ac = ac / ac[0]
        sub = ac[min_lag:max_lag]
        if len(sub) == 0:
            continue
        pk = int(np.argmax(sub))
        if sub[pk] > 0.45:
            f0s.append(sr / (min_lag + pk))
    return float(np.median(f0s)) if f0s else 0.0


def bootstrap_self_en(
    tts_model,
    cam_ext,
    ssb_emb: np.ndarray,
    pure_zh_ref: Path,
    pure_zh_txt: str,
    ref_dir: Path,
) -> tuple[Path, dict]:
    """Generate 4 pure-SSB0009 English anchor candidates and pick the best same-vocal-tract one."""
    from mlx_audio.tts.generate import generate_audio
    import mlx_whisper
    import mlx.core as mx

    best_wav = ref_dir / "SSB0009_self_en_best.wav"
    meta_p = ref_dir / "bootstrap_meta.json"
    if best_wav.exists() and meta_p.exists():
        return best_wav, json.loads(meta_p.read_text(encoding="utf-8"))

    cands = []
    for seed in (101, 202, 303, 404):
        mx.random.seed(seed)
        prefix = str(ref_dir / f"_boot_seed{seed}")
        generate_audio(
            text=BOOTSTRAP_EN_TEXT,
            model=tts_model,
            ref_audio=str(pure_zh_ref),
            ref_text=pure_zh_txt,
            lang_code="en",
            file_prefix=prefix,
            audio_format="wav",
            verbose=False,
        )
        gen_files = sorted(glob.glob(f"{prefix}*.wav"))
        cand_wav = ref_dir / f"SSB0009_self_en_s{seed}.wav"
        y, sr = sf.read(gen_files[0], dtype="float32")
        if y.ndim > 1:
            y = y.mean(axis=1)
        sf.write(cand_wav, y, sr)
        for gf in gen_files:
            os.remove(gf)

        wout = mlx_whisper.transcribe(str(cand_wav), path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="en")
        hyp = wout["text"].strip()
        wer = G.compute_wer(BOOTSTRAP_EN_TEXT, hyp)
        sim = float(np.dot(ssb_emb, spk_emb(cam_ext, cand_wav)))
        dur = len(y) / sr
        # Prefer WER == 0%, reasonable duration (3.5-7.5s), highest CAM++ similarity to real SSB0009!
        score = sim - 2.0 * wer - (0.3 if dur < 3.0 or dur > 8.5 else 0.0)
        rec = {
            "seed": seed,
            "wav": str(cand_wav),
            "dur_s": round(dur, 2),
            "wer_pct": round(wer * 100.0, 2),
            "cam_vs_ssb0009": round(sim, 4),
            "score": round(score, 4),
            "hyp": hyp,
        }
        cands.append(rec)
        print(
            f"[bootstrap s{seed}] dur={dur:.2f}s | WER={rec['wer_pct']:5.2f}% | "
            f"CAM++={sim:.4f} | score={score:.4f} | {hyp[:60]}",
            flush=True,
        )

    cands.sort(key=lambda r: r["score"], reverse=True)
    winner = cands[0]
    y, sr = sf.read(winner["wav"], dtype="float32")
    sf.write(best_wav, y, sr)
    info = {"winner": winner, "all_candidates": cands, "anchor_text": BOOTSTRAP_EN_TEXT}
    meta_p.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[bootstrap WINNER] seed={winner['seed']} | WER={winner['wer_pct']}% | "
        f"CAM++ vs real SSB0009 = {winner['cam_vs_ssb0009']:.4f}",
        flush=True,
    )
    return best_wav, info


def pick_real_en_female(ref_dir: Path) -> tuple[Path, str]:
    """Pick the cleanest real LibriTTS-R female clip locally and transcribe it with Whisper."""
    import mlx_whisper

    out_wav = ref_dir / "V7d_LibriTTSR_Female_ref.wav"
    txt_p = ref_dir / "V7d_LibriTTSR_Female_ref.txt"
    if out_wav.exists() and txt_p.exists():
        return out_wav, txt_p.read_text(encoding="utf-8").strip()

    en_gt_dir = ROOT / "out" / "listen" / "v25_s1_voxdistill"
    best = None
    for p in sorted(en_gt_dir.glob("s030000_en_*_gt.wav")):
        y, sr = sf.read(p, dtype="float32")
        dur = len(y) / sr
        f0 = estimate_median_f0(p)
        print(f"[en_cand] {p.name}: dur={dur:.2f}s, median_f0={f0:.1f}Hz", flush=True)
        # Prefer female pitch (165-280 Hz) & good duration (3.0-8.0s)
        is_fem = 165.0 <= f0 <= 290.0
        rank = (1 if is_fem else 0, min(dur, 7.5))
        if best is None or rank > best[0]:
            best = (rank, p, f0, dur)
    assert best is not None, "No local LibriTTS-R GT wavs found!"
    src = best[1]
    y, sr = sf.read(src, dtype="float32")
    sf.write(out_wav, y, sr)
    wout = mlx_whisper.transcribe(str(out_wav), path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="en")
    ref_text = wout["text"].strip()
    txt_p.write_text(ref_text, encoding="utf-8")
    print(f"[en_winner] {src.name} (F0={best[2]:.1f}Hz, dur={best[3]:.2f}s): {ref_text}", flush=True)
    return out_wav, ref_text


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ref_dir = OUT_DIR / "refs"
    wav_dir = OUT_DIR / "wavs"
    ref_dir.mkdir(exist_ok=True)
    wav_dir.mkdir(exist_ok=True)

    from mlx_audio.tts.generate import generate_audio
    from mlx_audio.tts.utils import load_model
    import mlx_whisper
    import opencc
    import sherpa_onnx

    tts_model = load_model(G.resolve_qwen_model(None))
    cam_ext = make_campplus()
    t2s = opencc.OpenCC("t2s")
    para_dir = ROOT / "models" / "eval" / "sherpa-onnx-paraformer-zh-2023-09-14"
    paraformer = sherpa_onnx.OfflineRecognizer.from_paraformer(
        paraformer=str(para_dir / "model.int8.onnx"),
        tokens=str(para_dir / "tokens.txt"),
        num_threads=4,
    )

    real = ROOT / ".tmp" / "bench" / "realprobe" / "real"
    p_0015 = real / "SSB00090015.wav"
    p_0002 = real / "SSB00090002.wav"
    txt_0015 = "不仅在赛事热身阶段安排型男教练带动热身。"
    txt_0002 = "阿尔泰的生物有什么？"

    # Reference embedding of real human SSB0009 (averaged over 0015 + 0002)
    ssb_emb = spk_emb(cam_ext, p_0015) + spk_emb(cam_ext, p_0002)
    ssb_emb = ssb_emb / (np.linalg.norm(ssb_emb) + 1e-8)

    # V7a: 100% pure real human SSB0009 (0015 + 0002)
    p_7a = concat_matched([p_0015, p_0002], ref_dir / "V7a_0009_PureLiveQ_ref.wav")
    txt_7a = f"{txt_0015}{txt_0002}"

    # Step 1: Same-Voice Self-Bootstrap EN anchor (100% SSB0009 vocal tract!)
    self_en_wav, boot_info = bootstrap_self_en(tts_model, cam_ext, ssb_emb, p_7a, txt_7a, ref_dir)

    # V7b: Path A Flagship #1 (0015 + 0002 + self-bootstrapped EN)
    p_7b = concat_matched([p_0015, p_0002, self_en_wav], ref_dir / "V7b_0009_SelfBoot_LQ_ref.wav")
    txt_7b = f"{txt_0015}{txt_0002} {BOOTSTRAP_EN_TEXT}"

    # V7c: Path A Flagship #2 (0015 + self-bootstrapped EN, leaner V6b cadence)
    p_7c = concat_matched([p_0015, self_en_wav], ref_dir / "V7c_0009_SelfBoot_L_ref.wav")
    txt_7c = f"{txt_0015} {BOOTSTRAP_EN_TEXT}"

    # V7d: Path C Dedicated Pure-EN Native LibriTTS-R Female reference
    p_7d, txt_7d = pick_real_en_female(ref_dir)

    voices = [
        {
            "id": "V7a_PureLiveQ",
            "title": "V7a · SSB0009 纯中文（轻快长句+问句，零拼接）",
            "note": "100% 真人 0015+0002，无任何英文拼接，检验纯中文原声基线",
            "ref_audio": str(p_7a),
            "ref_rel": f"refs/{p_7a.name}",
            "ref_text": txt_7a,
            "buckets": {"zh_core", "cs", "en"},
        },
        {
            "id": "V7b_SelfBoot_LQ",
            "title": "V7b · SSB0009 同声线自举双语（长句+问句+自举EN · 方案 A 主力）",
            "note": f"0015+0002 + SSB0009 自举英文（CAM++={boot_info['winner']['cam_vs_ssb0009']:.3f}，零异人拼接）",
            "ref_audio": str(p_7b),
            "ref_rel": f"refs/{p_7b.name}",
            "ref_text": txt_7b,
            "buckets": {"zh_core", "cs", "en"},
        },
        {
            "id": "V7c_SelfBoot_L",
            "title": "V7c · SSB0009 同声线自举双语（轻快长句+自举EN · 方案 A 精简版）",
            "note": "对标 R2 英文最优的 V6b 节奏，但把 af_heart 替换为 SSB0009 同声线自举英文",
            "ref_audio": str(p_7c),
            "ref_rel": f"refs/{p_7c.name}",
            "ref_text": txt_7c,
            "buckets": {"zh_core", "cs", "en"},
        },
        {
            "id": "V7d_LibriTTSR_EN",
            "title": "V7d · 真实 LibriTTS-R 母语女声（方案 C 独立纯英文声线参考）",
            "note": "仅用于 en_conv / en_tech 对比：验证纯英文是否需要独立 voice='en'",
            "ref_audio": str(p_7d),
            "ref_rel": f"refs/{p_7d.name}",
            "ref_text": txt_7d,
            "buckets": {"en"},
        },
    ]

    results = {}
    t_all = time.perf_counter()
    for v in voices:
        vid = v["id"]
        results[vid] = {}
        for s in AUDITION_SENTS:
            sid = s["id"]
            if s["bucket"] not in v["buckets"]:
                continue
            out_wav = wav_dir / f"{vid}__{sid}.wav"
            if not (out_wav.exists() and out_wav.stat().st_size > 1000):
                prefix = str(wav_dir / f"_tmp_{vid}_{sid}")
                generate_audio(
                    text=s["text"],
                    model=tts_model,
                    ref_audio=v["ref_audio"],
                    ref_text=v["ref_text"],
                    lang_code=s["lang"],
                    file_prefix=prefix,
                    audio_format="wav",
                    verbose=False,
                )
                gen_files = sorted(glob.glob(f"{prefix}*.wav"))
                y, sr = sf.read(gen_files[0], dtype="float32")
                if y.ndim > 1:
                    y = y.mean(axis=1)
                sf.write(out_wav, y, sr)
                for gf in gen_files:
                    os.remove(gf)
            else:
                y, sr = sf.read(out_wav, dtype="float32")

            dur_s = len(y) / sr
            m = G.measure_audio(str(out_wav), s["bucket"], s["text"])
            cam_sim = float(np.dot(ssb_emb, spk_emb(cam_ext, out_wav)))
            if s["bucket"] == "zh_core":
                st = paraformer.create_stream()
                st.accept_waveform(16000, resample_linear(y, sr, 16000))
                paraformer.decode_stream(st)
                hyp = st.result.text.strip()
                err = G.compute_cer(s["text"], hyp)
                err_name = "CER"
            elif s["bucket"] == "cs":
                wout = mlx_whisper.transcribe(str(out_wav), path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="zh")
                hyp = t2s.convert(wout["text"].strip())
                err = G.compute_cer(s["text"], hyp)
                err_name = "CS-CER"
            else:
                wout = mlx_whisper.transcribe(str(out_wav), path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="en")
                hyp = wout["text"].strip()
                hyp_exp, _ = G.make_teacher_text_and_ref(hyp, "en")
                err = min(G.compute_wer(s["text"], hyp), G.compute_wer(s["text"], hyp_exp))
                err_name = "WER"

            rec = {
                "wav_rel": f"wavs/{out_wav.name}",
                "dur_s": round(dur_s, 2),
                "floor_db": m["floor_db"],
                "cam_vs_ssb0009": round(cam_sim, 4),
                "err_name": err_name,
                "err_pct": round(err * 100.0, 2),
                "hyp": hyp,
            }
            results[vid][sid] = rec
            print(
                f"[{vid:16s} | {sid:9s}] dur={dur_s:4.2f}s | {err_name}={rec['err_pct']:5.2f}% | "
                f"CAM++={cam_sim:.3f} | {hyp[:44]}",
                flush=True,
            )

    # Also compute R2 V6b/V6c CAM++ on cs_tech & en_conv for direct quantitative voice-continuity comparison!
    r2_cam = {}
    r2_dir = ROOT / "out" / "listen" / "v25_voice_audition_r2" / "wavs"
    if r2_dir.exists():
        for rv in ("V6b_0009_LiveBi", "V6c_0009_QBi"):
            r2_cam[rv] = {}
            for sid in ("zh_conv", "cs_tech", "en_conv", "en_tech"):
                p = r2_dir / f"{rv}__{sid}.wav"
                if p.exists():
                    r2_cam[rv][sid] = round(float(np.dot(ssb_emb, spk_emb(cam_ext, p))), 4)

    voices_serial = [{k: (sorted(v) if isinstance(v, set) else v) for k, v in vc.items()} for vc in voices]
    summary = {
        "bootstrap": boot_info,
        "voices": voices_serial,
        "sentences": AUDITION_SENTS,
        "results": results,
        "r2_cam_comparison": r2_cam,
        "elapsed_s": round(time.perf_counter() - t_all, 1),
    }
    (OUT_DIR / "audition_r3.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    # Build clean side-by-side HTML player
    cards = []
    for s in AUDITION_SENTS:
        sid = s["id"]
        rows = []
        for v in voices:
            if sid not in results[v["id"]]:
                continue
            r = results[v["id"]][sid]
            col = "#146c43" if r["err_pct"] <= 4.0 else ("#b45309" if r["err_pct"] <= 10.0 else "#b91c1c")
            cam_col = "#146c43" if r["cam_vs_ssb0009"] >= 0.70 else ("#b45309" if r["cam_vs_ssb0009"] >= 0.55 else "#6b7280")
            cam_badge = (
                f"<span style='color:{cam_col};font-weight:700'>CAM++ {r['cam_vs_ssb0009']:.3f}</span>"
                if v["id"] != "V7d_LibriTTSR_EN"
                else "<span style='color:#6b7280'>独立 EN 声线</span>"
            )
            rows.append(
                f"""<tr>
                  <td style="width:270px"><b>{html.escape(v['title'])}</b><br><span class="meta">{html.escape(v['note'])}</span></td>
                  <td><audio controls preload="none" src="{html.escape(r['wav_rel'])}"></audio></td>
                  <td style="white-space:nowrap">{r['dur_s']:.2f}s<br>{cam_badge}</td>
                  <td style="white-space:nowrap;color:{col};font-weight:700">{r['err_name']} {r['err_pct']:.2f}%</td>
                  <td class="hyp">{html.escape(r['hyp'])}</td>
                </tr>"""
            )
        cards.append(
            f"""<section class="card">
              <h3>{html.escape(s['label'])} <span class="tag">{html.escape(sid)}</span></h3>
              <p class="prompt">「{html.escape(s['text'])}」</p>
              <table>{''.join(rows)}</table>
            </section>"""
        )

    ref_rows = "".join(
        f"<tr><td><b>{html.escape(v['title'])}</b><br><span class='meta'>{html.escape(v['ref_text'][:95])}</span></td>"
        f"<td><audio controls preload='none' src='{html.escape(v['ref_rel'])}'></audio></td></tr>"
        for v in voices
    )

    r2_cmp_html = ""
    if r2_cam:
        lines = []
        for rv, mp in r2_cam.items():
            lines.append(f"<li><b>R2 {rv}（异人拼接）</b> vs 真实 SSB0009 CAM++: " + " | ".join(f"{k}={val:.3f}" for k, val in mp.items()) + "</li>")
        for vid in ("V7a_PureLiveQ", "V7b_SelfBoot_LQ", "V7c_SelfBoot_L"):
            mp = {k: results[vid][k]["cam_vs_ssb0009"] for k in ("zh_conv", "cs_tech", "cs_rapid", "en_conv", "en_tech") if k in results[vid]}
            lines.append(f"<li><b>R3 {vid}（同声线零异人）</b> vs 真实 SSB0009 CAM++: " + " | ".join(f"{k}={val:.3f}" for k, val in mp.items()) + "</li>")
        r2_cmp_html = f"<section class='card'><h3>声纹一致性量化对照（CAM++ vs 真实 SSB0009 · 越高越无割裂感）</h3><ul>{''.join(lines)}</ul></section>"

    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>v2.5 旗舰音色盲听 Round-3 · 同声线自举（零异人割裂）</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif; max-width: 1180px; margin: 24px auto; padding: 0 16px; background: #f8fafc; color: #0f172a; }}
  h1 {{ margin-bottom: 6px; }}
  .sub {{ color: #475569; margin-bottom: 18px; line-height: 1.5; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 16px 20px; margin-bottom: 18px; box-shadow: 0 1px 2px rgba(0,0,0,0.04); }}
  .prompt {{ background: #f1f5f9; padding: 10px 14px; border-radius: 8px; font-size: 15px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8px; }}
  td {{ padding: 10px 8px; border-top: 1px solid #e2e8f0; vertical-align: middle; font-size: 13px; }}
  audio {{ width: 250px; height: 34px; }}
  .meta {{ color: #64748b; font-size: 12px; }}
  .hyp {{ color: #334155; font-size: 12px; max-width: 240px; }}
  .tag {{ background: #dbeafe; color: #1d4ed8; font-size: 12px; padding: 2px 8px; border-radius: 99px; margin-left: 8px; font-weight: 600; }}
</style></head><body>
<h1>v2.5 旗舰音色盲听 Round-3（消除中英切换割裂感）</h1>
<p class="sub">
  <b>核心改进</b>：彻底弃用 Round-2 的“SSB0009 + af_heart 异人拼接”，改用 <b>同声线自举（方案 A）</b>——先用 100% 纯 SSB0009 生成同声道英文锚点
  （自举胜出者 seed={boot_info['winner']['seed']}，WER={boot_info['winner']['wer_pct']}%，与真实 SSB0009 的 CAM++={boot_info['winner']['cam_vs_ssb0009']:.3f}），
  再与 0015+0002 组成单一声线双语 Prompt；同时附带 <b>V7d（真实 LibriTTS-R 女声，方案 C 纯英文对照）</b>。
  <br>注：Prompt Audio <b>仅用于离线教师合成蒸馏语料</b>，最终 v2.5 端侧模型纯文本直出、不带任何参考音频。
</p>
{r2_cmp_html}
<section class="card"><h3>离线教师参考原声（Prompt Audio · 仅供理解自举原理，非运行时组件）</h3><table>{ref_rows}</table></section>
{''.join(cards)}
</body></html>"""
    (OUT_DIR / "index.html").write_text(page, encoding="utf-8")
    print(f"\nDONE Round-3 audition in {summary['elapsed_s']}s -> {OUT_DIR / 'index.html'}", flush=True)


if __name__ == "__main__":
    main()
