#!/usr/bin/env python3
"""v2.5 Step A Round-2: Targeted SSB0009 Voice Audition (Warm Conversational + Bilingual Prompt).

Tests whether pairing the user's preferred timbre (AISHELL-3 SSB0009) with warmer conversational
Mandarin prompts + crisp English stitching fixes both:
  1. Stiff Beijing erhua delivery (caused by V2's broadcast-style prompt), and
  2. English / code-switching fluency (matching V4_Bilingual_A's 0.00% error).

Output: out/listen/v25_voice_audition_r2/index.html
Run in conda `ai` env:
    HF_HUB_OFFLINE=1 PATH="/opt/homebrew/bin:$PATH" ~/miniconda3/envs/ai/bin/python scripts/v25_voice_audition_r2.py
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

OUT_DIR = ROOT / "out" / "listen" / "v25_voice_audition_r2"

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
        "label": "北京儿化难例 1（同 R1 对比）",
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
        "label": "高密技术混读",
        "text": "这个 PR 我下午再 review 一下，把 Kubernetes 的 Redis cache endpoint 修好就能 merge 了。",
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


def concat_matched(paths: list[Path], out_path: Path, sr_target: int = 44100, pause_s: float = 0.22) -> Path:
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


def build_voices(ref_dir: Path) -> list[dict]:
    ref_dir.mkdir(parents=True, exist_ok=True)
    real = ROOT / ".tmp" / "bench" / "realprobe" / "real"
    en_demo = ROOT / "release" / "samples" / "en_demo.wav"
    en_txt = "Paradee is an eight million parameter bilingual text to speech model that runs fast on a single CPU thread."
    sj = ROOT / "release" / "samples.json"
    if sj.exists():
        for it in json.loads(sj.read_text(encoding="utf-8")).get("items", []):
            if it.get("id") == "en_demo":
                en_txt = it["text"]

    p_6a = concat_matched([real / "SSB00090001.wav", en_demo], ref_dir / "V6a_0009_WarmBi_ref.wav")
    p_6b = concat_matched([real / "SSB00090015.wav", en_demo], ref_dir / "V6b_0009_LiveBi_ref.wav")
    p_6c = concat_matched([real / "SSB00090001.wav", real / "SSB00090002.wav", en_demo], ref_dir / "V6c_0009_QBi_ref.wav")
    p_6d = concat_matched([real / "SSB00090001.wav", real / "SSB00090015.wav"], ref_dir / "V6d_0009_WarmZH_ref.wav")

    return [
        {
            "id": "V6a_0009_WarmBi",
            "title": "V6a · SSB0009 温暖口语 + 双语拼接（主力候选）",
            "note": "「伺候老婆是老公的责任」+ 英文参考（保留 SSB0009 音色 + V4 双语流利度）",
            "ref_audio": str(p_6a),
            "ref_rel": f"refs/{p_6a.name}",
            "ref_text": f"伺候老婆是老公的责任。 {en_txt}",
        },
        {
            "id": "V6b_0009_LiveBi",
            "title": "V6b · SSB0009 轻快长句 + 双语拼接",
            "note": "「不仅在赛事热身阶段安排型男教练带动热身」+ 英文参考（语流更连贯）",
            "ref_audio": str(p_6b),
            "ref_rel": f"refs/{p_6b.name}",
            "ref_text": f"不仅在赛事热身阶段安排型男教练带动热身。 {en_txt}",
        },
        {
            "id": "V6c_0009_QBi",
            "title": "V6c · SSB0009 口语+问句 + 双语拼接",
            "note": "加入问句语调起伏，测试儿化与日常对话生动度",
            "ref_audio": str(p_6c),
            "ref_rel": f"refs/{p_6c.name}",
            "ref_text": f"伺候老婆是老公的责任。阿尔泰的生物有什么？ {en_txt}",
        },
        {
            "id": "V6d_0009_WarmZH",
            "title": "V6d · SSB0009 纯中文温暖口语（方案 B 中文臂对照）",
            "note": "不拼英文，检验去掉僵硬播报句后儿化自然度是否明显变软",
            "ref_audio": str(p_6d),
            "ref_rel": f"refs/{p_6d.name}",
            "ref_text": "伺候老婆是老公的责任。不仅在赛事热身阶段安排型男教练带动热身。",
        },
    ]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wav_dir = OUT_DIR / "wavs"
    wav_dir.mkdir(exist_ok=True)
    voices = build_voices(OUT_DIR / "refs")

    from mlx_audio.tts.generate import generate_audio
    from mlx_audio.tts.utils import load_model
    import mlx_whisper
    import opencc
    import sherpa_onnx

    tts_model = load_model(G.resolve_qwen_model(None))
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
                "err_name": err_name,
                "err_pct": round(err * 100.0, 2),
                "hyp": hyp,
            }
            results[vid][sid] = rec
            print(f"[{vid:16s} | {sid:9s}] dur={dur_s:4.2f}s | {err_name}={rec['err_pct']:5.2f}% | floor={m['floor_db']:5.1f}dB | {hyp[:48]}", flush=True)

    summary = {"voices": voices, "sentences": AUDITION_SENTS, "results": results, "elapsed_s": round(time.perf_counter() - t_all, 1)}
    (OUT_DIR / "audition_r2.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    cards = []
    for s in AUDITION_SENTS:
        sid = s["id"]
        rows = []
        for v in voices:
            r = results[v["id"]][sid]
            col = "#146c43" if r["err_pct"] <= 4.0 else ("#b45309" if r["err_pct"] <= 10.0 else "#b91c1c")
            rows.append(
                f"""<tr>
                  <td><b>{html.escape(v['title'])}</b><br><small style="color:#64748b">{html.escape(v['note'])}</small></td>
                  <td><audio controls preload="none" src="{html.escape(r['wav_rel'])}"></audio></td>
                  <td><span style="color:{col};font-weight:700">{r['err_name']} {r['err_pct']:.2f}%</span><br>
                      <small>{r['dur_s']:.2f}s · floor {r['floor_db']} dB</small></td>
                  <td style="font-size:12px;color:#334155">{html.escape(r['hyp'])}</td>
                </tr>"""
            )
        cards.append(
            f"""<section class="card">
              <h2>{html.escape(s['label'])} <span class="tag">{html.escape(sid)}</span></h2>
              <p class="prompt">{html.escape(s['text'])}</p>
              <table><thead><tr><th>SSB0009 变体</th><th>试听</th><th>客观指标</th><th>ASR 回环转写</th></tr></thead>
              <tbody>{''.join(rows)}</tbody></table>
            </section>"""
        )

    ref_rows = "".join(
        f"""<tr><td><b>{html.escape(v['title'])}</b></td>
            <td><audio controls preload="none" src="{html.escape(v['ref_rel'])}"></audio></td>
            <td style="font-size:12px">{html.escape(v['ref_text'])}</td></tr>"""
        for v in voices
    )
    doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>Paradee-zh v2.5 音色二轮微调：SSB0009 口语 + 双语拼接对比</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; max-width: 1180px; margin: 24px auto; padding: 0 18px; background: #f8fafc; color: #0f172a; }}
  h1 {{ font-size: 22px; margin-bottom: 6px; }}
  .sub {{ color: #475569; margin-bottom: 20px; font-size: 14px; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 16px 20px; margin-bottom: 18px; }}
  h2 {{ font-size: 16px; margin: 0 0 8px 0; }}
  .tag {{ background: #e8f5ee; color: #146c43; font-size: 12px; padding: 2px 8px; border-radius: 99px; margin-left: 8px; }}
  .prompt {{ background: #f1f5f9; padding: 10px 12px; border-radius: 8px; font-size: 14px; margin: 0 0 12px 0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #e2e8f0; vertical-align: middle; }}
  th {{ color: #475569; background: #f8fafc; }}
  audio {{ width: 230px; height: 34px; }}
</style></head><body>
<h1>Paradee-zh v2.5 音色二轮微调：SSB0009 口语 + 双语拼接（R2）</h1>
<p class="sub">针对你最偏好的 <b>SSB0009</b> 音色，换掉一轮僵硬的播报参考句，改用温暖口语/问句原声 + 双语英文拼接，重点验证 <b>北京儿化自然度 + 混读 + 纯英文流畅度</b> 能否一步兼得。</p>
<section class="card"><h2>参考原声（Prompt Audio）</h2>
  <table><thead><tr><th>变体</th><th>原声</th><th>参考文本</th></tr></thead><tbody>{ref_rows}</tbody></table>
</section>
{''.join(cards)}
</body></html>"""
    (OUT_DIR / "index.html").write_text(doc, encoding="utf-8")
    print(f"\nDONE R2 in {summary['elapsed_s']}s -> {OUT_DIR / 'index.html'}")


if __name__ == "__main__":
    main()
