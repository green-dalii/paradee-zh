#!/usr/bin/env python3
"""Generate a loudness-matched, randomized blind A/B listening page comparing ShuoTTS v3.0.0 vs v3.1.0.

Usage:
  vendor/paradee/training/.venv/bin/python scripts/v31_blind_ab.py \
      --v30 models/shuotts_v3.0/shuotts_v3.0.bin \
      --v31 models/shuotts_v3.1/shuotts_v3.1.bin \
      --out out/listen/v31_vs_v30_blind_ab
"""
from __future__ import annotations

import argparse
import html
import json
import random
import subprocess
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent.parent

CASES = [
    # 1. Pace & phrasing flow (Mandarin)
    ("zh_flow_01", "日常语流", "zh", "今天天气特别好，咱们吃完午饭一起去河边散散步，顺便买杯咖啡吧。"),
    ("zh_flow_02", "新闻连读", "zh", "今年前两个月，全国新能源汽车销量同比增长超过两成，出口订单排到了下半年。"),
    ("zh_flow_03", "长句韵律", "zh", "过去的端侧语音合成常常让人陷入两难，轻模型背后藏着几百兆依赖，而大模型又离不开昂贵显卡。"),
    ("zh_flow_04", "自然对话", "zh", "别急别急，慢慢来，先把眼下最紧要的几件事处理完，剩下的咱们明天再说。"),
    # 2. Erhua & spoken polyphones
    ("zh_erhua_01", "儿化口语", "zh", "这条胡同儿走到头就是菜市场，拐个弯儿就到，早点铺儿的包子热气腾腾的。"),
    ("zh_erhua_02", "儿化对话", "zh", "要不咱先吃点东西再干活儿？我都饿得没劲儿了，这地方我熟，跟着我走准没错儿。"),
    ("zh_poly_01", "多音字回归", "zh", "他长得像他母亲，脾气却随了父亲。你得做个称职的队长，不能光图省事儿。"),
    ("zh_poly_02", "短句自然度", "zh", "小院儿里的那棵枣树今年结得特别多，外头冷着呢，你多穿点儿再出去。"),
    # 3. Demo TN & technical code-switching
    ("cs_demo_01", "Demo 实测句", "zh", "Public-400 实测普通话 CER 0.99%（核心 0.98%，超越 Kokoro-82M）、英文 WER 0.78%、M1 Pro 单核 39.5× 实时。"),
    ("cs_tech_01", "研发混读", "zh", "这个 PR 我下午再 review 一下，把 cache 和 timeout 调好，CI 通过就直接 merge。"),
    ("cs_tech_02", "指标混读", "zh", "我们把 ShuoTTS v3.0.0 的 WASM 和 ONNX 做了对比，latency 明显降下来了。"),
    ("cs_tech_03", "编号与单位", "zh", "采购清单：A4 纸 5 包、签字笔 20 支，导出后的 wav 文件大约 3.5 MB。"),
    ("cs_tech_04", "流式场景", "zh", "帮我 check 一下 README 里的 streaming demo，首包延迟和 metrics 看起来都很稳。"),
    ("cs_tech_05", "云原生混读", "zh", "这台机器没有 GPU，只能用 CPU 单核跑 inference，不过速度依然够用。"),
    # 4. Pure English & spelled numbers (accent & rhythm)
    ("en_rhythm_01", "English Flow", "en", "ShuoTTS runs in thirty megabytes of pure Rust right inside your browser, with zero Python dependencies and zero cloud calls."),
    ("en_rhythm_02", "English Conv", "en", "I'm heading out in fifteen minutes, so let's wrap up the final checklist before two thirty."),
    ("en_rhythm_03", "English Story", "en", "She's lived in Boston, Seattle, and Austin, though she says autumn in Vermont beats them all."),
    ("en_num_01", "EN Spelled Num", "en", "Our total revenue reached two million four hundred fifty thousand dollars in the fourth quarter."),
    ("en_num_02", "EN Spelled Num", "en", "The train leaves Platform Nine at seven forty-five sharp, and flight eight ninety-two is delayed by thirty-five minutes."),
    ("en_num_03", "EN Spelled Num", "en", "Between nineteen ninety-eight and twenty twenty-four, storage density improved by more than a thousandfold."),
    ("en_q_01", "EN Question", "en", "Could you double-check invoice number four oh seven nine before sending it to accounting?"),
    ("en_long_01", "EN Long Flow", "en", "You'd be surprised how much smoother a sentence flows once you stop pausing between every single word and connect the vowels naturally."),
    # 5. Numbers / currency / dates
    ("zh_num_01", "金额与日期", "zh", "订单金额是 ¥12,500，优惠后 999.5 元，请在 2026-08-14 前付清。"),
    ("zh_num_02", "温度与尺寸", "zh", "气温从 -5℃ 回升到 12℃，这台机器的尺寸是 2.4×1.2×0.9 米。"),
]


def rms_normalize(wav: np.ndarray, target_dbfs: float = -23.0) -> np.ndarray:
    rms = float(np.sqrt(np.mean(wav.astype(np.float64) ** 2)) + 1e-12)
    target_rms = 10.0 ** (target_dbfs / 20.0)
    gain = target_rms / rms
    out = wav * gain
    peak = float(np.max(np.abs(out)) + 1e-12)
    if peak > 0.98:
        out = out * (0.98 / peak)
    return out.astype(np.float32)


def read_wav(p: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(p), "rb") as wf:
        sr = wf.getframerate()
        arr = np.frombuffer(wf.readframes(wf.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
    return arr, sr


def write_wav(p: Path, arr: np.ndarray, sr: int = 24000) -> None:
    pcm = np.clip(np.round(arr * 32767.0), -32768, 32767).astype("<i2")
    with wave.open(str(p), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cli", default=str(ROOT / "native/target/release/shuotts"))
    ap.add_argument("--v30", default=str(ROOT / "models/shuotts_v3.0/shuotts_v3.0.bin"))
    ap.add_argument("--v31", default=str(ROOT / "models/shuotts_v3.1/shuotts_v3.1.bin"))
    ap.add_argument("--out", default=str(ROOT / "out/listen/v31_vs_v30_blind_ab"))
    ap.add_argument("--seed", type=int, default=20261230)
    args = ap.parse_args()

    out_dir = Path(args.out)
    wav_dir = out_dir / "wavs"
    wav_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = out_dir / "_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    # Synthesize both arms via native CLI
    for tag, mpath in [("v30", args.v30), ("v31", args.v31)]:
        in_j = raw_dir / f"{tag}.jsonl"
        with in_j.open("w", encoding="utf-8") as f:
            for cid, _cat, lang, txt in CASES:
                f.write(json.dumps({
                    "id": cid, "text": txt, "voice": lang,
                    "out": str(raw_dir / f"{cid}_{tag}.wav"),
                }, ensure_ascii=False) + "\n")
        subprocess.run([args.cli, "--model", mpath, "--synth-jsonl", str(in_j)], check=True)

    rng = random.Random(args.seed)
    key = []
    rows_html = []
    durs_30, durs_31 = [], []

    for idx, (cid, cat, lang, txt) in enumerate(CASES, 1):
        w30, sr = read_wav(raw_dir / f"{cid}_v30.wav")
        w31, _ = read_wav(raw_dir / f"{cid}_v31.wav")
        durs_30.append(len(w30) / sr)
        durs_31.append(len(w31) / sr)
        w30n = rms_normalize(w30, -23.0)
        w31n = rms_normalize(w31, -23.0)

        flip = rng.choice([False, True])
        a_sys, b_sys = ("v31", "v30") if flip else ("v30", "v31")
        a_wav, b_wav = (w31n, w30n) if flip else (w30n, w31n)

        write_wav(wav_dir / f"r{idx:02d}_A.wav", a_wav, sr)
        write_wav(wav_dir / f"r{idx:02d}_B.wav", b_wav, sr)
        key.append({"row": idx, "id": cid, "cat": cat, "lang": lang, "A": a_sys, "B": b_sys, "dur_v30": round(len(w30)/sr, 2), "dur_v31": round(len(w31)/sr, 2)})

        rows_html.append(f"""
        <tr data-row="{idx}">
          <td class="num">{idx:02d}</td>
          <td class="cat">{html.escape(cat)}</td>
          <td class="txt">{html.escape(txt)}</td>
          <td><audio controls preload="none" src="wavs/r{idx:02d}_A.wav"></audio></td>
          <td><audio controls preload="none" src="wavs/r{idx:02d}_B.wav"></audio></td>
          <td class="vote">
            <button onclick="pick({idx},'A')">选 A</button>
            <button onclick="pick({idx},'tie')">平手</button>
            <button onclick="pick({idx},'B')">选 B</button>
          </td>
        </tr>""")

    # Save blind key separately (never exposed in HTML until user clicks Reveal)
    (out_dir / "blind_key.json").write_text(json.dumps(key, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>ShuoTTS v3.1 vs v3.0 盲听 A/B（24 句）</title>
<style>
  body{{font-family:-apple-system,system-ui,sans-serif;max-width:1280px;margin:24px auto;padding:0 16px;color:#111827;background:#f8faf9}}
  h1{{color:#065f46;margin-bottom:6px}} .sub{{color:#475569;margin-bottom:18px}}
  table{{width:100%;border-collapse:collapse;background:#fff;border-radius:10px;overflow:hidden;box-shadow:0 1px 4px rgba(0,0,0,.06)}}
  th,td{{padding:10px 12px;border-bottom:1px solid #e5e7eb;text-align:left;vertical-align:middle}}
  th{{background:#ecfdf5;color:#065f46;font-size:13px}}
  .num{{font-weight:700;color:#047857;width:36px}} .cat{{font-size:12px;color:#475569;white-space:nowrap}}
  .txt{{font-size:14px;line-height:1.45;max-width:420px}}
  audio{{width:210px;height:34px}}
  .vote{{white-space:nowrap}}
  .vote button{{margin:0 2px;padding:6px 10px;border:1px solid #cbd5e1;border-radius:6px;background:#fff;cursor:pointer}}
  .vote button.on{{background:#059669;color:#fff;border-color:#059669;font-weight:600}}
  .bar{{margin:16px 0;display:flex;gap:12px;align-items:center}}
  .bar button{{padding:8px 16px;border-radius:8px;border:none;background:#059669;color:#fff;font-weight:600;cursor:pointer}}
  #summary{{background:#fff;padding:14px;border-radius:8px;border:1px solid #d1fae5;display:none;white-space:pre-wrap;font-family:monospace}}
</style></head><body>
<h1>ShuoTTS v3.1 vs v3.0 盲听 A/B 测试（24 句，−23 dBFS 响度对齐）</h1>
<p class="sub">每行 A/B 槽位已独立随机打乱，重点关注：① 语速节奏是否自然利落；② 中文是否消除「一字一顿」；③ 英文与混读是否更地道流畅。</p>
<table><thead><tr><th>#</th><th>场景</th><th>文本</th><th>候选 A</th><th>候选 B</th><th>偏好选择</th></tr></thead>
<tbody>{''.join(rows_html)}</tbody></table>
<div class="bar">
  <span id="prog">已完成 0 / {len(CASES)}</span>
  <button onclick="reveal()">揭晓盲听统计</button>
</div>
<div id="summary"></div>
<script>
const KEY = {json.dumps(key, ensure_ascii=False)};
const picks = {{}};
function pick(row, val) {{
  picks[row] = val;
  const tr = document.querySelector(`tr[data-row="${{row}}"]`);
  tr.querySelectorAll('.vote button').forEach((b, i) => {{
    const map = ['A','tie','B'][i];
    b.classList.toggle('on', map === val);
  }});
  document.getElementById('prog').textContent = `已完成 ${{Object.keys(picks).length}} / ${{KEY.length}}`;
}}
function reveal() {{
  let v31 = 0, v30 = 0, tie = 0;
  const byCat = {{}};
  for (const k of KEY) {{
    const p = picks[k.row];
    if (!p) continue;
    const win = p === 'tie' ? 'tie' : k[p];
    if (win === 'v31') v31++; else if (win === 'v30') v30++; else tie++;
    byCat[k.cat] = byCat[k.cat] || {{v31:0, v30:0, tie:0}};
    byCat[k.cat][win]++;
  }}
  const s = document.getElementById('summary');
  s.style.display = 'block';
  s.textContent = `盲听结果 (已评 ${{v31+v30+tie}} / ${{KEY.length}}):\\n  v3.1 胜: ${{v31}}  |  v3.0 胜: ${{v30}}  |  平手: ${{tie}}\\n\\n按场景:\\n` + JSON.stringify(byCat, null, 2);
}}
</script></body></html>"""
    (out_dir / "index.html").write_text(page, encoding="utf-8")
    print(f"Blind A/B page ready: {out_dir / 'index.html'}")
    print(f"Mean utterance duration: v3.0 = {np.mean(durs_30):.2f}s -> v3.1 = {np.mean(durs_31):.2f}s ({np.mean(durs_30)/np.mean(durs_31):.3f}x faster)")


if __name__ == "__main__":
    main()
