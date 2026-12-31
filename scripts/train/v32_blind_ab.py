#!/usr/bin/env python3
"""Generate a loudness-matched, randomized blind A/B listening page comparing ShuoTTS v3.2.0-rc1 vs v3.1.0.

Covers all 4 v3.2 upgrades:
  - #9A: Generalizable FST structural tokens (`.`, `+`, `=`, `<`, `>`)
  - #9B: Shortcut-free NeuralG2P v3.2 (punctuation-invariance & modern polyphones)
  - #9C: Clean timbre & buzz-free harmonics (sustained vowels, sibilants, quiet prose)
  - #5:  2-step DiT fluency parity on long Mandarin, CS, and English speech

Usage:
  vendor/paradee/training/.venv/bin/python scripts/train/v32_blind_ab.py \
      --v31 models/shuotts_v3.1/shuotts_v3.1.bin \
      --v32 models/shuotts_v3.2/shuotts_v3.2.bin \
      --out out/listen/v32_vs_v31_blind_ab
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
    # 1. #9A Structural FST tokens (`.`, `+`, `=`, `<`, `>`)
    ("fst_01", "结构符号 #9A", "zh", "网页端只加载 shuotts_wasm.wasm 998 KB + shuotts_v3.1.bin，零服务器、零上传、支持最长一万字。"),
    ("fst_02", "结构符号 #9A", "zh", "发布包包含 api.github.com 同步脚本与 v3.2+ 模型，满足 latency < 200ms 且 3 + 5 = 8。"),
    ("fst_03", "结构符号 #9A", "zh", "项目用 C++ 和 Rust 混合编译，导出产物是 model_v3.2.0.bin，整体体积 <= 30 MB。"),
    # 2. #9B Shortcut-free polyphones & punctuation invariance
    ("poly_01", "多音字泛化 #9B", "zh", "数据零上传，本地离线运行，也支持大文件断点续传，同时他的自传也很有名。"),
    ("poly_02", "多音字泛化 #9B", "zh", "这个函数支持热重载，触发异步回调后立刻记录日志，请查看第十二行并核对行号。"),
    ("poly_03", "多音字泛化 #9B", "zh", "先做好异常处理，再找处长签字；这个包重量很轻，但需要重做一遍。"),
    ("poly_04", "多音字泛化 #9B", "zh", "把 buffer 和 timeout 调好，再检查接口调用，借来的设备记得按时归还。"),
    ("poly_05", "儿化回归 #9B", "zh", "这条胡同儿拐个弯儿就到早点铺儿，女儿和儿子都很喜欢吃刚出锅的包子。"),
    # 3. #9C Buzz-sensitive clean timbre (sustained vowels, soft flow, sibilants)
    ("timbre_01", "纯净音色 #9C", "zh", "清晨的湖面非常安静，微风吹过芦苇荡，远处传来一阵柔和的钟声。"),
    ("timbre_02", "纯净音色 #9C", "zh", "雨后的山谷空气格外清新，云雾沿着山腰慢慢散开，阳光洒在青石板上。"),
    ("timbre_03", "齿音清晰度 #9C", "zh", "四十四只石狮子坐在寺庙门口，仔细数清楚数字和顺序，丝毫不能马虎。"),
    ("timbre_04", "长句温润度 #9C", "zh", "真正好的端侧语音合成不仅要字正腔圆，更要像真人在耳边娓娓道来，久听不累。"),
    ("timbre_05", "自然对话 #9C", "zh", "别急别急，咱们先把最紧要的几件事理顺，剩下的细节明天上午慢慢聊。"),
    ("timbre_06", "新闻播报 #9C", "zh", "今年前两个月，全国新能源汽车销量同比增长超过两成，海外订单排到了下半年。"),
    # 4. #5 2-step fluency on CS & technical speech
    ("cs_01", "Demo 实测句 #5", "zh", "Public-400 实测普通话 CER 0.79%、英文 WER 0.46%、M1 Pro 单核实时率再上新台阶。"),
    ("cs_02", "研发混读 #5", "zh", "这个 PR 我下午 review 一下，把 cache 和 latency 调优，CI 变绿就直接 merge。"),
    ("cs_03", "架构混读 #5", "zh", "我们在纯 Rust 里重写了 Flow-Matching 和 Vocos，去掉了所有 Python 与 ONNX 依赖。"),
    ("cs_04", "流式场景 #5", "zh", "帮我 check 一下 streaming demo 的首包延迟，还有 WASM SIMD128 下的内存占用。"),
    # 5. Pure English (#9C clean vowels + #5 2-step parity)
    ("en_01", "English Timbre", "en", "Soft morning light drifted across the quiet harbor as a lone sailboat glided through the mist."),
    ("en_02", "English Flow", "en", "ShuoTTS runs in thirty megabytes of pure Rust right inside your browser, with zero Python dependencies and zero cloud calls."),
    ("en_03", "English Conv", "en", "I'm heading out in fifteen minutes, so let's wrap up the final checklist before two thirty."),
    ("en_04", "English Sibilants", "en", "Six crisp switches sit beside the system status screen, showing steady throughput across sessions."),
    ("en_05", "EN Spelled Num", "en", "The train leaves Platform Nine at seven forty-five sharp, and flight eight ninety-two is delayed by thirty-five minutes."),
    ("en_06", "EN Long Flow", "en", "You'd be surprised how much smoother a sentence flows once you stop pausing between every single word and connect the vowels naturally."),
]


def rms_normalize(wav: np.ndarray, target_dbfs: float = -23.0) -> np.ndarray:
    rms = float(np.sqrt(np.mean(wav.astype(np.float64) ** 2)) + 1e-12)
    gain = (10.0 ** (target_dbfs / 20.0)) / rms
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
    ap.add_argument("--v31", default=str(ROOT / "models/shuotts_v3.1/shuotts_v3.1.bin"))
    ap.add_argument("--v32", default=str(ROOT / "models/shuotts_v3.2/shuotts_v3.2.bin"))
    ap.add_argument("--out", default=str(ROOT / "out/listen/v32_vs_v31_blind_ab"))
    ap.add_argument("--seed", type=int, default=20261231)
    args = ap.parse_args()

    out_dir = Path(args.out)
    wav_dir = out_dir / "wavs"
    wav_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = out_dir / "_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    for tag, mpath in [("v31", args.v31), ("v32", args.v32)]:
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
    for idx, (cid, cat, lang, txt) in enumerate(CASES, 1):
        w31, sr = read_wav(raw_dir / f"{cid}_v31.wav")
        w32, _ = read_wav(raw_dir / f"{cid}_v32.wav")
        w31n = rms_normalize(w31, -23.0)
        w32n = rms_normalize(w32, -23.0)
        flip = rng.choice([True, False])
        a_tag, a_wav = ("v32", w32n) if flip else ("v31", w31n)
        b_tag, b_wav = ("v31", w31n) if flip else ("v32", w32n)
        a_name = f"{idx:02d}_{cid}_A.wav"
        b_name = f"{idx:02d}_{cid}_B.wav"
        write_wav(wav_dir / a_name, a_wav, sr)
        write_wav(wav_dir / b_name, b_wav, sr)
        key.append({"idx": idx, "id": cid, "cat": cat, "lang": lang, "A": a_tag, "B": b_tag})
        rows_html.append(f"""
        <div class="card" data-idx="{idx}" data-a="{a_tag}" data-b="{b_tag}" data-cat="{html.escape(cat)}">
          <div class="meta"><span class="num">#{idx:02d}</span> <span class="badge">{html.escape(cat)}</span> <span class="lang">{lang.upper()}</span></div>
          <p class="txt">{html.escape(txt)}</p>
          <div class="players">
            <div class="arm"><b>Sample A</b><audio controls preload="none" src="wavs/{a_name}"></audio></div>
            <div class="arm"><b>Sample B</b><audio controls preload="none" src="wavs/{b_name}"></audio></div>
          </div>
          <div class="vote">
            <button data-pick="A">A 更好</button>
            <button data-pick="tie">平手</button>
            <button data-pick="B">B 更好</button>
          </div>
        </div>""")

    (out_dir / "key.json").write_text(json.dumps(key, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>ShuoTTS v3.2 vs v3.1 Blind A/B</title>
<style>
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;max-width:980px;margin:24px auto;padding:0 16px;background:#F4F4F0;color:#172126}}
h1{{color:#0B6E61;margin-bottom:6px}} .sub{{color:#4A5C59;margin-bottom:20px}}
.card{{background:#fff;border:1px solid #d5e0dd;border-radius:12px;padding:16px;margin-bottom:14px}}
.meta{{font-size:13px;color:#4A5C59;margin-bottom:8px;display:flex;gap:8px;align-items:center}}
.num{{font-weight:700;color:#0B6E61}} .badge{{background:#E6F4F1;color:#0B6E61;padding:2px 8px;border-radius:99px;font-weight:600}}
.txt{{font-size:16px;line-height:1.5;margin:6px 0 12px}}
.players{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}
.arm{{background:#F8FAF9;padding:10px;border-radius:8px;border:1px solid #e2ece9}}
.arm audio{{width:100%;margin-top:6px}}
.vote{{display:flex;gap:10px;margin-top:12px}}
.vote button{{flex:1;padding:8px 12px;border:1px solid #c5d6d2;border-radius:8px;background:#fff;cursor:pointer;font-weight:600}}
.vote button.active{{background:#0B6E61;color:#fff;border-color:#0B6E61}}
.panel{{position:sticky;bottom:12px;background:#172126;color:#F4F4F0;padding:14px 18px;border-radius:12px;display:flex;justify-content:space-between;align-items:center;gap:12px;box-shadow:0 8px 24px rgba(0,0,0,.18)}}
.panel button{{background:#4DB6A4;color:#0E1413;border:none;padding:8px 16px;border-radius:8px;font-weight:700;cursor:pointer}}
pre{{background:#fff;border:1px solid #d5e0dd;padding:14px;border-radius:10px;white-space:pre-wrap;display:none}}
</style></head><body>
<h1>ShuoTTS v3.2.0-rc1 vs v3.1.0 盲听 A/B（RMS -23 dBFS 对齐）</h1>
<p class="sub">共 24 句，每句 A/B 随机打乱且响度严格对齐。请重点关注：符号读法（点/加/等于）、零上传等多音字、电音/电流感消除，以及 2 步语流自然度。</p>
{"".join(rows_html)}
<div class="panel"><span id="prog">已评 0 / {len(CASES)}</span><button id="reveal">揭晓盲听结果 & 复制汇总</button></div>
<pre id="summary"></pre>
<script>
const votes = {{}};
document.querySelectorAll('.card').forEach(c => {{
  const idx = c.dataset.idx;
  c.querySelectorAll('.vote button').forEach(b => b.addEventListener('click', () => {{
    c.querySelectorAll('.vote button').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    votes[idx] = b.dataset.pick;
    document.getElementById('prog').textContent = `已评 ${{Object.keys(votes).length}} / {len(CASES)}`;
  }}));
}});
document.getElementById('reveal').addEventListener('click', () => {{
  let w32=0, w31=0, tie=0; const byCat={{}};
  document.querySelectorAll('.card').forEach(c => {{
    const p = votes[c.dataset.idx]; if(!p) return;
    const cat = c.dataset.cat; byCat[cat] = byCat[cat] || {{v32:0, v31:0, tie:0}};
    if(p==='tie'){{ tie++; byCat[cat].tie++; }}
    else {{ const win = p==='A' ? c.dataset.a : c.dataset.b; if(win==='v32'){{ w32++; byCat[cat].v32++; }} else {{ w31++; byCat[cat].v31++; }} }}
  }});
  const out = `盲听结果 (已评 ${{Object.keys(votes).length}} / {len(CASES)}):\\n  v3.2 胜: ${{w32}}  |  v3.1 胜: ${{w31}}  |  平手: ${{tie}}\\n\\n按场景:\\n${{JSON.stringify(byCat, null, 2)}}`;
  const pre = document.getElementById('summary'); pre.style.display='block'; pre.textContent=out;
  navigator.clipboard?.writeText(out).catch(()=>{{}});
}});
</script></body></html>"""
    (out_dir / "index.html").write_text(page, encoding="utf-8")
    print(f"Blind A/B page ready: {out_dir / 'index.html'} ({len(CASES)} pairs)")


if __name__ == "__main__":
    main()
