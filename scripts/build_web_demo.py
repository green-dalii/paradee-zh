#!/usr/bin/env python
"""Build the self-contained browser demo (ORT Web / wasm, pre-phonemised sentences).

Why pre-phonemised: the Mandarin front end needs pypinyin's 411,957-entry phrase table (~217 MB) and
jieba; there is no browser build of it. So the demo ships N fixed sentences WITH their phoneme strings
and only re-implements the graph-facing half (ids, excitation noise, chunking, v1.2.1 join) in
`demo/core.mjs`. Python stays the source of truth: this script phonemises the sentences with
`scripts/paradee_zh.py` and records the refrence durations so `--verify` can prove the JS path is exact.

Output (gitignored):  out/demo/{index.html,app.js,core.mjs,sentences.json,config.json,
                              paradee_int8.onnx,ort/ort.wasm.min.js,ort/ort-wasm-simd-threaded.wasm}
Serve it:             python3 -m http.server -d out/demo 8000   ->  http://localhost:8000/

usage:
  $PY scripts/build_web_demo.py                     # build out/demo
  $PY scripts/build_web_demo.py --verify            # + run the same path in Node (needs ORT-web)
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

MODEL_DIR = "models/paradee_zh_en_v1.2.1"
ORT_SRC = ".tmp/bench/browser/node_modules/onnxruntime-web/dist"
ORT_FILES = ["ort.wasm.min.js", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm"]

# 8 demo sentences. The long one has no punctuation on purpose: it is >510 phonemes, so the browser
# side has to chunk it and join the pieces -- that is the v1.2.1 seam fix, made audible.
DEMO = [
    ("zh", "今天天气很好，我们一起去公园散步吧。", "zf_023", "日常中文", ""),
    ("zh", "这件大衣 ¥1,280，折扣 10%-20%。", "zf_023", "货币 / 百分比区间", "v1.2.1 修好了这两个读法"),
    ("zh", "__LONG__", "zf_023", "200+ 字无标点（接缝演示）", "关掉接缝处理对比 v1.2 的 870 ms 静音"),
    ("zh", "订单号 20240305001，电话 400-800-1234。", "zf_023", "长数字 / 电话", "逐位读，不读成数字量"),
    ("zh", "会议定在 2024–03–05 上午 9:30。", "zf_023", "en dash 日期 / 时刻", "v1.2.1 修好了 en dash 日期"),
    ("en", "Hello there. This is a tiny bilingual text to speech model, running in your browser.",
     "af_heart", "English", ""),
    ("en", "$ 31 million in 2013 - 2015", "af_heart", "English money / range",
     "英文音色必须原样传入，不能被中文规则改写"),
    ("cs", "这个 PR 我下午再 review 一下，顺便 check 一下 latency。", "zf_023", "句内中英混读", ""),
]


def long_sentence(path="data/sents/zh.json", target_chars=210):
    """A deterministic 250+ char Chinese text with no punctuation, from real corpus sentences.

    Long enough to exceed MAX_PHONEMES (510): 250 chars of Mandarin is ~700+ phonemes, so the browser
    side has to chunk and join -- which is the whole point of this demo sentence.
    """
    rows = json.load(open(os.path.join(ROOT, path), encoding="utf-8"))
    out, n = [], 0
    for r in rows[3000:]:
        t = r["text"]
        if len(t) < 35:                       # skip short sentences, they never reach the limit alone
            continue
        t = "".join(c for c in t if c not in "，。！？；：、,.!?;:")
        out.append(t)
        n += len(t)
        if n >= target_chars:
            break
    return "".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out/demo")
    ap.add_argument("--verify", action="store_true", help="also run the same path in Node and compare")
    A = ap.parse_args()

    from paradee_zh import ParadeeZhEn  # noqa: E402  (heavy: builds the zh front end)

    onnx = os.path.join(ROOT, MODEL_DIR, "paradee_int8.onnx")
    cfg = os.path.join(ROOT, MODEL_DIR, "config.json")
    if not os.path.exists(onnx):
        raise SystemExit(f"missing {onnx}: the demo ships the shipped artifact, not a copy of it")
    tts = ParadeeZhEn(onnx, cfg, threads=1)
    version = open(os.path.join(ROOT, MODEL_DIR, "VERSION.txt"), encoding="utf-8").readline().strip()

    LONG = long_sentence()
    rows = []
    for lang, text, voice, label, note in DEMO:
        if text == "__LONG__":
            text = LONG
        ps, _tokens = tts.phonemize(text, voice)
        chunks = list(tts._split(ps))
        expect = []
        for cp in chunks:                       # the reference the Node verifier must reproduce exactly
            _wav, durs, _ids = tts._run(cp, 1.0, voice)
            expect.append({"dur": [int(x) for x in durs], "samples": int(len(_wav))})
        rows.append({"lang": lang, "voice": voice, "label": label, "note": note,
                     "text": text, "ps": ps, "speed": 1.0,
                     "python_chunks": [len(c) for c in chunks], "expect": expect})
        print(f"  {label:<24} ps={len(ps):>4}  chunks={[len(c) for c in chunks]}")

    out = os.path.join(ROOT, A.out)
    os.makedirs(os.path.join(out, "ort"), exist_ok=True)
    for f in ("index.html", "app.js", "core.mjs"):
        shutil.copy2(os.path.join(ROOT, "demo", f), os.path.join(out, f))
    shutil.copy2(cfg, os.path.join(out, "config.json"))
    shutil.copy2(onnx, os.path.join(out, "paradee_int8.onnx"))
    for f in ORT_FILES:
        src = os.path.join(ROOT, ORT_SRC, f)
        if not os.path.exists(src):
            raise SystemExit(f"missing ORT asset {src}. Install onnxruntime-web first:\n"
                             f"  cd .tmp/bench/browser && npm i onnxruntime-web@1.31.1")
        shutil.copy2(src, os.path.join(out, "ort", f))
    json.dump({"version": version, "ort": "onnxruntime-web 1.31.1 (wasm)", "sentences": rows},
              open(os.path.join(out, "sentences.json"), "w", encoding="utf-8"), ensure_ascii=False)
    total = sum(os.path.getsize(os.path.join(dp, f)) for dp, _dn, fn in os.walk(out) for f in fn)
    print(f"built {A.out}  ({total/1e6:.1f} MB, {len(rows)} sentences)")
    print(f"serve:  python3 -m http.server -d {A.out} 8000   ->  http://localhost:8000/")

    if A.verify:
        ver = os.path.join(ROOT, ".tmp/bench/browser/verify_demo.mjs")
        open(ver, "w", encoding="utf-8").write(VERIFY_JS)
        r = subprocess.run(["node", ver, os.path.join(ROOT, out)], capture_output=True, text=True)
        print(r.stdout[-4000:])
        if r.returncode != 0:
            print(r.stderr[-3000:], file=sys.stderr)
            raise SystemExit("VERIFY FAILED")
        print("VERIFY PASS")


# Node verifier: loads the built demo's core.mjs + model through onnxruntime-web (wasm) and checks
# that every chunk reproduces the Python `durations` ELEMENT-WISE and the length identity
# sum(durations)*600 == len(wave). That is the same contract scripts/paradee_zh.py asserts at runtime.
VERIFY_JS = r"""
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import * as ort from 'onnxruntime-web';

const dir = resolve(process.argv[2]);
const { idsFromPhonemes, excitationNoise, splitPhonemes, joinPieces, FRAME_HOP } =
  await import(pathToFileURL(dir + '/core.mjs').href);
const S = JSON.parse(readFileSync(dir + '/sentences.json', 'utf8'));
const cfg = JSON.parse(readFileSync(dir + '/config.json', 'utf8'));
ort.env.wasm.wasmPaths = dir + '/ort/';
ort.env.wasm.numThreads = 1;
ort.env.logLevel = 'error';

const sess = await ort.InferenceSession.create(dir + '/paradee_int8.onnx',
  { executionProviders: ['wasm'], graphOptimizationLevel: 'all' });
const outName = sess.outputNames[0];
let fails = 0, checks = 0;

for (const row of S.sentences) {
  const vr = Math.max(0, cfg.voices.indexOf(row.voice));
  const chunks = splitPhonemes(row.ps);
  const got = chunks.map((c) => c.length);
  if (JSON.stringify(got) !== JSON.stringify(row.python_chunks)) {
    console.log(`FAIL ${row.label}: split ${JSON.stringify(got)} != python ${JSON.stringify(row.python_chunks)}`);
    fails++;
  }
  const pieces = [];
  for (let i = 0; i < chunks.length; i++) {
    const ids = idsFromPhonemes(chunks[i], cfg.vocab);
    const noise = excitationNoise(chunks[i], vr, row.speed, ids.length);
    const feed = {
      input_ids: new ort.Tensor('int64', BigInt64Array.from(ids.map(BigInt)), [1, ids.length]),
      speed: new ort.Tensor('float32', Float32Array.from([row.speed]), [1]),
      noise: new ort.Tensor('float32', noise, [1, noise.length]),
    };
    if (cfg.voices.length > 1) feed.voice = new ort.Tensor('int64', BigInt64Array.from([BigInt(vr)]), [1]);
    const out = await sess.run(feed);
    const wave = out[outName].data;
    const durs = Array.from(out[sess.outputNames[1]].data, (x) => Number(x));
    const want = row.expect[i];
    checks++;
    if (JSON.stringify(durs) !== JSON.stringify(want.dur)) {
      const at = durs.findIndex((v, k) => v !== want.dur[k]);
      console.log(`FAIL ${row.label} chunk ${i}: durations differ at ${at} (${durs[at]} vs ${want.dur[at]})`);
      fails++;
    }
    if (durs.reduce((a, b) => a + b, 0) * FRAME_HOP !== wave.length) {
      console.log(`FAIL ${row.label} chunk ${i}: sum(dur)*600=${durs.reduce((a,b)=>a+b,0)*FRAME_HOP} != ${wave.length}`);
      fails++;
    }
    pieces.push(wave instanceof Float32Array ? wave : new Float32Array(wave));
  }
  const on = joinPieces(pieces, pieces.map(() => true), true);
  const off = joinPieces(pieces, pieces.map(() => true), false);
  console.log(`  ${row.label.padEnd(26)} chunks=${chunks.length} join_on=${(on.length/24000).toFixed(2)}s ` +
              `join_off=${(off.length/24000).toFixed(2)}s (${(((on.length/off.length)-1)*100).toFixed(1)}%)`);
}
console.log(`${checks} chunk checks, ${fails} failures`);
process.exit(fails ? 1 : 0);
"""

if __name__ == "__main__":
    main()
