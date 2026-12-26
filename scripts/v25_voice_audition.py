#!/usr/bin/env python3
"""v2.5 Step A: 15-Minute Voice Audition Pack (Design A Single-Voice Bilingual vs Design B Dual-Voice).

Synthesizes the SAME 6 high-signal audition sentences across 5 candidate reference voices using
Qwen3-TTS-12Hz-1.7B-Base-4bit (Apache-2.0), measures ASR WER/CER, 6-8 kHz spectral flatness,
and silence floor dB, and writes a self-contained HTML listening pack to:
    out/listen/v25_voice_audition/index.html

Run in conda `ai` env (has mlx_audio, mlx_whisper, sherpa_onnx, opencc):
    HF_HUB_OFFLINE=1 ~/miniconda3/envs/ai/bin/python scripts/v25_voice_audition.py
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

OUT_DIR = ROOT / "out" / "listen" / "v25_voice_audition"

AUDITION_SENTS = [
    {
        "id": "zh_conv",
        "bucket": "zh_core",
        "lang": "zh",
        "label": "日常口语对话（语气/停顿）",
        "text": "说实话，我本来以为今天肯定下暴雨，结果出门一看，太阳大得眼睛都睁不开。",
    },
    {
        "id": "zh_erhua",
        "bucket": "zh_core",
        "lang": "zh",
        "label": "北京儿化难例（攻克 Public-400 短板）",
        "text": "胡同口那家小馆儿的豆汁儿和焦圈儿特别地道，待会儿咱俩去尝尝吧。",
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
        "label": "高密技术混读（核心护城河）",
        "text": "这个 PR 我下午再 review 一下，把 Kubernetes 的 Redis cache endpoint 修好就能 merge 了。",
    },
    {
        "id": "en_conv",
        "bucket": "en",
        "lang": "en",
        "label": "自然英语对话（检验纯英文口音）",
        "text": "Honestly, I thought the rain would last all afternoon, but the sky cleared up right before dinner.",
    },
    {
        "id": "en_tech",
        "bucket": "en",
        "lang": "en",
        "label": "自然英语技术句（检验专词流畅度）",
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


def spectral_flatness_6_8k(y: np.ndarray, sr: int) -> float:
    n_fft = 1024
    hop = 256
    if len(y) < n_fft:
        return 0.0
    win = np.hanning(n_fft).astype(np.float32)
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr)
    mask = (freqs >= 6000.0) & (freqs <= 8000.0)
    vals = []
    for i in range(0, len(y) - n_fft, hop):
        seg = y[i : i + n_fft]
        if np.sqrt(np.mean(seg * seg)) < 0.015:  # voiced/active frames only
            continue
        mag = np.abs(np.fft.rfft(seg * win))[mask] + 1e-10
        gmean = np.exp(np.mean(np.log(mag)))
        amean = np.mean(mag)
        vals.append(float(gmean / amean))
    return round(float(np.median(vals)), 4) if vals else 0.0


def build_reference_voices(ref_dir: Path) -> list[dict]:
    ref_dir.mkdir(parents=True, exist_ok=True)
    real_dir = ROOT / ".tmp" / "bench" / "realprobe" / "real"

    # 1) SSB0005 (studio female baseline from S2a)
    p5 = real_dir / "SSB00050005.wav"

    # 2) SSB0009 (concatenate 2 short clean clips -> ~5.6s)
    y9a, sr9 = sf.read(real_dir / "SSB00090005.wav", dtype="float32")
    y9b, _ = sf.read(real_dir / "SSB00090006.wav", dtype="float32")
    y9 = np.concatenate([y9a, np.zeros(int(sr9 * 0.25), dtype=np.float32), y9b])
    p9 = ref_dir / "ref_SSB0009.wav"
    sf.write(p9, y9, sr9)

    # 3) SSB0011 (studio speaker #3, 4.86s)
    p11 = real_dir / "SSB00110003.wav"

    # 4) Bilingual concatenated prompt (Design A test: 3.3s clean Mandarin + 3.2s crisp English)
    yzh, sr_zh = sf.read(real_dir / "SSB00050002.wav", dtype="float32")
    yen, sr_en = sf.read(ROOT / "release" / "samples" / "en_demo.wav", dtype="float32")
    yen_44 = resample_linear(yen, sr_en, sr_zh)
    # Match RMS so there is no loudness jump inside the bilingual reference prompt
    rms_zh = float(np.sqrt(np.mean(yzh * yzh)) + 1e-8)
    rms_en = float(np.sqrt(np.mean(yen_44 * yen_44)) + 1e-8)
    yen_44 = yen_44 * (rms_zh / rms_en)
    y_bi = np.concatenate([yzh, np.zeros(int(sr_zh * 0.25), dtype=np.float32), yen_44])
    p_bi = ref_dir / "ref_bilingual_A.wav"
    sf.write(p_bi, y_bi, sr_zh)

    # 5) Dedicated native English prompt (Design B test)
    p_en = ROOT / "release" / "samples" / "en_demo.wav"
    en_demo_text = "Paradee is an eight million parameter bilingual text to speech model that runs fast on a single CPU thread."
    samples_json = ROOT / "release" / "samples.json"
    if samples_json.exists():
        for it in json.loads(samples_json.read_text(encoding="utf-8")).get("items", []):
            if it.get("id") == "en_demo":
                en_demo_text = it["text"]

    return [
        {
            "id": "V1_SSB0005",
            "title": "V1 · AISHELL-3 SSB0005（S2a 基准女声）",
            "note": "单语中文真人参考（6.49s）",
            "ref_audio": str(p5),
            "ref_text": "北京万科总经理刘肖的观点极具代表性。",
        },
        {
            "id": "V2_SSB0009",
            "title": "V2 · AISHELL-3 SSB0009（候选音色 2）",
            "note": "单语中文真人参考（拼接 ~5.6s）",
            "ref_audio": str(p9),
            "ref_text": "但有人说我非常耀眼。微软推出免费增值策略。",
        },
        {
            "id": "V3_SSB0011",
            "title": "V3 · AISHELL-3 SSB0011（候选音色 3）",
            "note": "单语中文真人参考（4.86s）",
            "ref_audio": str(p11),
            "ref_text": "基层医院的医生缺乏不断学习和提高水平的动力。",
        },
        {
            "id": "V4_Bilingual_A",
            "title": "V4 · 双语拼接参考（方案 A：单音色双语测试）",
            "note": "3.3s 中文真人 + 3.2s 英文参考，测试能否消除纯英文口音",
            "ref_audio": str(p_bi),
            "ref_text": f"尊重科学规律的要求。 {en_demo_text}",
        },
        {
            "id": "V5_NativeEN_B",
            "title": "V5 · 专用英文参考（方案 B：双音色英文对照）",
            "note": "仅作纯英文标杆对照（观察英文自然度/口音上限）",
            "ref_audio": str(p_en),
            "ref_text": en_demo_text,
        },
    ]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wav_dir = OUT_DIR / "wavs"
    wav_dir.mkdir(exist_ok=True)
    voices = build_reference_voices(OUT_DIR / "refs")

    # Copy reference clips into OUT_DIR/refs for playback in HTML
    for v in voices:
        dst = OUT_DIR / "refs" / f"{v['id']}_ref.wav"
        if str(dst) != v["ref_audio"]:
            y, sr = sf.read(v["ref_audio"], dtype="float32")
            sf.write(dst, y, sr)
        v["ref_rel"] = f"refs/{dst.name}"

    from mlx_audio.tts.generate import generate_audio
    from mlx_audio.tts.utils import load_model
    import mlx_whisper
    import opencc
    import sherpa_onnx

    model_path = G.resolve_qwen_model(None)
    tts_model = load_model(model_path)
    t2s = opencc.OpenCC("t2s")
    para_dir = ROOT / "models" / "eval" / "sherpa-onnx-paraformer-zh-2023-09-14"
    paraformer = sherpa_onnx.OfflineRecognizer.from_paraformer(
        paraformer=str(para_dir / "model.int8.onnx"),
        tokens=str(para_dir / "tokens.txt"),
        num_threads=4,
    )

    results = {}
    t_all = time.perf_counter()
    for v in voices:
        vid = v["id"]
        results[vid] = {}
        for s in AUDITION_SENTS:
            sid = s["id"]
            out_wav = wav_dir / f"{vid}__{sid}.wav"
            t0 = time.perf_counter()
            if out_wav.exists() and out_wav.stat().st_size > 1000:
                y, sr = sf.read(out_wav, dtype="float32")
                wall_s = 0.0
            else:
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
                wall_s = time.perf_counter() - t0
                gen_files = sorted(glob.glob(f"{prefix}*.wav"))
                if not gen_files:
                    raise RuntimeError(f"No wav produced for {vid} / {sid}")
                y, sr = sf.read(gen_files[0], dtype="float32")
                if y.ndim > 1:
                    y = y.mean(axis=1)
                sf.write(out_wav, y, sr)
                for gf in gen_files:
                    os.remove(gf)

            # Objective metrics
            dur_s = len(y) / sr
            flat = spectral_flatness_6_8k(y, sr)
            m = G.measure_audio(str(out_wav), s["bucket"], s["text"])
            if s["bucket"] == "zh_core":
                y16 = resample_linear(y, sr, 16000)
                st = paraformer.create_stream()
                st.accept_waveform(16000, y16)
                paraformer.decode_stream(st)
                hyp = st.result.text.strip()
                err = G.compute_cer(s["text"], hyp)
                err_name = "CER"
            elif s["bucket"] == "cs":
                wout = mlx_whisper.transcribe(
                    str(out_wav), path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="zh"
                )
                hyp = t2s.convert(wout["text"].strip())
                err = G.compute_cer(s["text"], hyp)
                err_name = "CS-CER"
            else:
                wout = mlx_whisper.transcribe(
                    str(out_wav), path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="en"
                )
                hyp = wout["text"].strip()
                hyp_exp, _ = G.make_teacher_text_and_ref(hyp, "en")
                err = min(G.compute_wer(s["text"], hyp), G.compute_wer(s["text"], hyp_exp))
                err_name = "WER"

            rec = {
                "wav_rel": f"wavs/{out_wav.name}",
                "dur_s": round(dur_s, 2),
                "wall_s": round(wall_s, 2),
                "floor_db": m["floor_db"],
                "flat_6_8k": flat,
                "err_name": err_name,
                "err_pct": round(err * 100.0, 2),
                "hyp": hyp,
            }
            results[vid][sid] = rec
            print(
                f"[{vid:14s} | {sid:8s}] dur={dur_s:4.2f}s | {err_name}={rec['err_pct']:5.2f}% | "
                f"floor={m['floor_db']:5.1f}dB | flat={flat:.4f} | hyp={hyp[:50]}",
                flush=True,
            )

    summary = {"voices": voices, "sentences": AUDITION_SENTS, "results": results, "elapsed_s": round(time.perf_counter() - t_all, 1)}
    (OUT_DIR / "audition.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    # Build clean standalone HTML player
    cards = []
    for s in AUDITION_SENTS:
        sid = s["id"]
        rows_html = []
        for v in voices:
            r = results[v["id"]][sid]
            badge_col = "#146c43" if r["err_pct"] <= 4.0 else ("#b45309" if r["err_pct"] <= 10.0 else "#b91c1c")
            rows_html.append(
                f"""<tr>
                  <td><b>{html.escape(v['title'])}</b><br><small style="color:#64748b">{html.escape(v['note'])}</small></td>
                  <td><audio controls preload="none" src="{html.escape(r['wav_rel'])}"></audio></td>
                  <td><span style="color:{badge_col};font-weight:700">{r['err_name']} {r['err_pct']:.2f}%</span><br>
                      <small>{r['dur_s']:.2f}s · floor {r['floor_db']} dB · flat {r['flat_6_8k']}</small></td>
                  <td style="font-size:12px;color:#334155">{html.escape(r['hyp'])}</td>
                </tr>"""
            )
        cards.append(
            f"""<section class="card">
              <h2>{html.escape(s['label'])} <span class="tag">{html.escape(sid)}</span></h2>
              <p class="prompt">{html.escape(s['text'])}</p>
              <table>
                <thead><tr><th>候选音色</th><th>试听</th><th>客观指标</th><th>ASR 回环转写</th></tr></thead>
                <tbody>{''.join(rows_html)}</tbody>
              </table>
            </section>"""
        )

    ref_rows = "".join(
        f"""<tr><td><b>{html.escape(v['title'])}</b></td>
            <td><audio controls preload="none" src="{html.escape(v['ref_rel'])}"></audio></td>
            <td style="font-size:12px">{html.escape(v['ref_text'])}</td></tr>"""
        for v in voices
    )
    html_doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>Paradee-zh v2.5 旗舰音色海选试听包（Step A）</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; max-width: 1180px; margin: 24px auto; padding: 0 18px; background: #f8fafc; color: #0f172a; }}
  h1 {{ font-size: 22px; margin-bottom: 6px; }}
  .sub {{ color: #475569; margin-bottom: 20px; font-size: 14px; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 16px 20px; margin-bottom: 18px; box-shadow: 0 1px 2px rgba(0,0,0,.03); }}
  h2 {{ font-size: 16px; margin: 0 0 8px 0; }}
  .tag {{ background: #e8f5ee; color: #146c43; font-size: 12px; padding: 2px 8px; border-radius: 99px; margin-left: 8px; }}
  .prompt {{ background: #f1f5f9; padding: 10px 12px; border-radius: 8px; font-size: 14px; margin: 0 0 12px 0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #e2e8f0; vertical-align: middle; }}
  th {{ color: #475569; font-weight: 600; background: #f8fafc; }}
  audio {{ width: 230px; height: 34px; }}
</style></head><body>
<h1>Paradee-zh v2.5 旗舰音色海选试听包（Qwen3-TTS-1.7B-Base）</h1>
<p class="sub">对比 V1–V3 中文演播室真人、V4 双语拼接参考（方案 A：单音色双语）与 V5 专用英文对照（方案 B：双音色）。听完选定你最喜欢的音色与 A/B 路线即可开启 S2 语料量产。</p>
<section class="card">
  <h2>参考原声（Prompt Audio）</h2>
  <table><thead><tr><th>音色</th><th>原声</th><th>参考文本</th></tr></thead><tbody>{ref_rows}</tbody></table>
</section>
{''.join(cards)}
</body></html>"""
    (OUT_DIR / "index.html").write_text(html_doc, encoding="utf-8")
    print(f"\nDONE in {summary['elapsed_s']}s -> {OUT_DIR / 'index.html'}")


if __name__ == "__main__":
    main()
