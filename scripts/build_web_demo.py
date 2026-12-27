#!/usr/bin/env python
"""Build the self-contained browser demo (ORT Web / wasm) with arbitrary Chinese text input.

Two ways to get phonemes into the same graph-facing pipeline (demo/core.mjs):

  * 8 preset sentences ship PRE-PHONEMISED (`sentences.json`, generated here by the Python
    runtime, exactly as before);
  * the "任意中文" box phonemises in the browser with `scripts/browser_g2p/g2p.mjs` + its data
    tables, which are copied to `out/demo/g2p/` and fetched LAZILY on the first click, so the
    first screen loads exactly what it did before.

Python stays the source of truth. `--verify` proves, in Node, that the shipped JS G2P reproduces
the Python phoneme strings character for character on the 7 presets + seam demo and on a fixed
number/currency/date sentence, that English is refused (stub, not synthesised), and that the
shipped dictionary has the one size the research doc claims (`data/sizes.json`
`total_shipped_full`).

Output (gitignored):  out/demo/{index.html,app.js,core.mjs,sentences.json,config.json,
                              paradee_int8.onnx,ort/…,g2p/{g2p.mjs,data/*.json,manifest.json}}
Serve it:             python3 -m http.server -d out/demo 8000   ->  http://localhost:8000/

usage:
  $PY scripts/build_web_demo.py                     # build out/demo
  $PY scripts/build_web_demo.py --verify            # + run the same path in Node (needs ORT-web)
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

MODEL_DIR = "models/paradee_zh_en_v1.2.1"
ORT_SRC = ".tmp/bench/browser/node_modules/onnxruntime-web/dist"
ORT_FILES = ["ort.wasm.min.js", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm"]

G2P_SRC = os.path.join(HERE, "browser_g2p", "g2p.mjs")
EN_MODULE_SRC = os.path.join(HERE, "browser_g2p", "en_g2p.mjs")
G2P_DATA_SRC = os.path.join(HERE, "browser_g2p", "data")
SIZES_JSON = os.path.join(G2P_DATA_SRC, "sizes.json")
EN_DATA_NAME = "en_g2p.json"                       # the English bundle: one file
EN_DATA_SRC = os.path.join(G2P_DATA_SRC, EN_DATA_NAME)
SIZES_EN_JSON = os.path.join(G2P_DATA_SRC, "sizes_en.json")
# Exactly the six files `total_shipped_full` counts: full phrase table, never the pruned one.
G2P_DATA_FILES = ["py_numeric.json", "pinyin_chars.json", "pinyin_phrases.json",
                  "jieba_dict.json", "posseg_model.json", "finalseg_model.json"]

# The fixed verification sentence: thousands separator, currency, ISO date.
FIXED_CASE = "订单金额是 12,500 元，2026-08-14 前付清。"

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


def file_entry(path):
    """bytes / sha256 / gzip bytes -- one row of g2p/manifest.json."""
    raw = open(path, "rb").read()
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "gzip": len(gzip.compress(raw, 9))}


def check_g2p_data():
    """Refuse to build a demo whose 'arbitrary text' button would 404."""
    if not os.path.isdir(G2P_DATA_SRC):
        raise SystemExit(
            f"missing G2P data directory: {os.path.relpath(G2P_DATA_SRC, ROOT)}\n"
            "  These tables are git-ignored and generated from the installed packages:\n"
            f"    {sys.executable} scripts/browser_g2p/build_data.py\n"
            "  Refusing to build: the demo would ship a text box whose dictionary 404s.")
    missing = [f for f in G2P_DATA_FILES
               if not os.path.exists(os.path.join(G2P_DATA_SRC, f))]
    if missing:
        raise SystemExit(
            "G2P data directory is incomplete, missing: " + ", ".join(missing) + "\n"
            f"  Regenerate it with: {sys.executable} scripts/browser_g2p/build_data.py")
    if not os.path.exists(SIZES_JSON):
        raise SystemExit(f"missing {os.path.relpath(SIZES_JSON, ROOT)}; rerun build_data.py")
    if not os.path.exists(G2P_SRC):
        raise SystemExit(f"missing {os.path.relpath(G2P_SRC, ROOT)}")
    for f, hint in ((EN_MODULE_SRC, "shipped in scripts/browser_g2p/"),
                    (EN_DATA_SRC, "regenerate with scripts/browser_g2p/build_en_data.py"),
                    (SIZES_EN_JSON, "regenerate with scripts/browser_g2p/build_en_data.py")):
        if not os.path.exists(f):
            raise SystemExit(f"missing {os.path.relpath(f, ROOT)} ({hint})")


def build_g2p(out):
    """Copy the JS G2P + its six tables into out/demo/g2p/ and write the size manifest."""
    check_g2p_data()
    sizes = json.load(open(SIZES_JSON, encoding="utf-8"))
    dst = os.path.join(out, "g2p")
    shutil.rmtree(dst, ignore_errors=True)          # no stale table from an earlier build
    os.makedirs(os.path.join(dst, "data"))

    files = {}
    for f in G2P_DATA_FILES:
        src = os.path.join(G2P_DATA_SRC, f)
        shutil.copy2(src, os.path.join(dst, "data", f))
        files[f] = file_entry(os.path.join(dst, "data", f))
    shutil.copy2(G2P_SRC, os.path.join(dst, "g2p.mjs"))
    module = file_entry(os.path.join(dst, "g2p.mjs"))
    # English bundle: same directory, one module + one JSON table.
    shutil.copy2(EN_MODULE_SRC, os.path.join(dst, "en_g2p.mjs"))
    shutil.copy2(EN_DATA_SRC, os.path.join(dst, "data", EN_DATA_NAME))
    en_module = file_entry(os.path.join(dst, "en_g2p.mjs"))
    en_files = {EN_DATA_NAME: file_entry(os.path.join(dst, "data", EN_DATA_NAME))}
    sizes_en = json.load(open(SIZES_EN_JSON, encoding="utf-8"))
    want_en = sizes_en[EN_DATA_NAME]
    if (en_files[EN_DATA_NAME]["gzip"] != want_en["gzip"]
            or en_files[EN_DATA_NAME]["bytes"] != want_en["bytes"]):
        raise SystemExit(
            f"{EN_DATA_NAME} does not match data/sizes_en.json: built {en_files[EN_DATA_NAME]}, "
            f"sizes_en {want_en}; rerun scripts/browser_g2p/build_en_data.py")
    en_total_bytes = sum(v["bytes"] for v in en_files.values())
    en_total_gzip = sum(v["gzip"] for v in en_files.values())

    # The single size claim: the six full-table files, gzip. Refuse to drift silently.
    want = sizes["total_shipped_full"]
    total_gzip = sum(v["gzip"] for v in files.values())
    total_bytes = sum(v["bytes"] for v in files.values())
    if abs(total_gzip - want["gzip"]) > 1024 or total_bytes != want["bytes"]:
        raise SystemExit(
            "shipped G2P tables do not match data/sizes.json total_shipped_full:\n"
            f"  built  bytes={total_bytes} gzip={total_gzip}\n"
            f"  sizes  bytes={want['bytes']} gzip={want['gzip']}\n"
            "  (files changed? regenerate sizes.json with scripts/browser_g2p/build_data.py)")
    for f, v in files.items():
        ref = sizes["files"].get(f, {})
        if ref.get("gzip") != v["gzip"] or ref.get("bytes") != v["bytes"]:
            raise SystemExit(f"{f}: sizes.json says {ref}, built {v}; regenerate sizes.json")
    phrase_entries = len(json.load(open(os.path.join(dst, "data", "pinyin_phrases.json"),
                                       encoding="utf-8")))
    if phrase_entries != sizes["full_phrase_entries"]:
        raise SystemExit(f"phrase table has {phrase_entries} entries, sizes.json claims "
                         f"{sizes['full_phrase_entries']}")
    if os.path.exists(os.path.join(dst, "data", "pinyin_pruned.json")):
        raise SystemExit("pinyin_pruned.json must not ship alongside the full phrase table")

    manifest = {
        "bundle": "full",
        "phrase_table": "pinyin_phrases.json",
        "phrase_entries": phrase_entries,
        "files": files,
        "totals": {"bytes": total_bytes, "gzip": total_gzip},
        "module": dict(file=os.path.basename("g2p.mjs"), **module),
        "sizes_json": {"total_shipped_full": want,
                       "source": os.path.relpath(SIZES_JSON, ROOT)},
        "en": {
            "module": dict(file="en_g2p.mjs", **en_module),
            "files": en_files,
            "totals": {"bytes": en_total_bytes, "gzip": en_total_gzip},
            "sizes_json": {"source": os.path.relpath(SIZES_EN_JSON, ROOT),
                           "stats": sizes_en.get("stats", {})},
        },
    }
    with open(os.path.join(dst, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print(f"  g2p: {len(files)} files + g2p.mjs -> {total_bytes/1e6:.2f} MB on disk, "
          f"{total_gzip/1e6:.2f} MB gzip (== sizes.total_shipped_full)")
    print(f"  en : 1 file + en_g2p.mjs -> {en_total_bytes/1e6:.2f} MB on disk, "
          f"{en_total_gzip/1e6:.2f} MB gzip (== sizes_en)")
    return manifest


def python_stub_ps(stub_g2p, text):
    """The CLI contract for a text box holding arbitrary text: runtime layer -> cn2an -> ZHG2P.

    For rows that contain Latin this is the ONLY well-defined reference: the browser stubs English,
    so the Python side is asked for the same stub (`<EN:…>`) rather than for misaki.en phonemes
    that the browser cannot produce. Pure-Mandarin rows must additionally equal the real ps.
    """
    from paradee_zh import normalize_text
    import cn2an
    norm = normalize_text(text, "zh")
    ps, _ = stub_g2p(cn2an.transform(norm, "an2cn"))
    return ps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out/demo")
    ap.add_argument("--verify", action="store_true", help="also run the same path in Node and compare")
    ap.add_argument("--gzip", action="store_true",
                    help="also ship gz/<path>.gz + gz/manifest.json (hosts that do not compress)")
    ap.add_argument("--prune-raw", action="store_true",
                    help="delete the raw copies of the .gz assets (gz-only payload); refuses --verify")
    A = ap.parse_args()

    from paradee_zh import ParadeeZhEn  # noqa: E402  (heavy: builds the zh front end)
    import cn2an  # noqa: E402  (the documented an2cn step of the reference recipe)
    from misaki import zh as misaki_zh  # noqa: E402

    onnx = os.path.join(ROOT, MODEL_DIR, "paradee_int8.onnx")
    cfg = os.path.join(ROOT, MODEL_DIR, "config.json")
    if not os.path.exists(onnx):
        raise SystemExit(f"missing {onnx}: the demo ships the shipped artifact, not a copy of it")
    tts = ParadeeZhEn(onnx, cfg, threads=1)
    version = open(os.path.join(ROOT, MODEL_DIR, "VERSION.txt"), encoding="utf-8").readline().strip()

    # The Python chin of the same port: identical algorithm, stubbed English, so the Node check can
    # compare the part the browser actually implements.
    stub_g2p = misaki_zh.ZHG2P(version="1.1", en_callable=lambda en: "<EN:" + en + ">")
    from paradee_zh import normalize_text  # noqa: E402

    LONG = long_sentence()
    rows = []
    for lang, text, voice, label, note in DEMO:
        if text == "__LONG__":
            text = LONG
        ps, _tokens = tts.phonemize(text, voice)
        ps_stub = python_stub_ps(stub_g2p, text)
        if not re.search(r"[A-Za-z]", text):
            assert ps_stub == ps, f"{label}: stub reference differs on a Latin-free row"
        chunks = list(tts._split(ps))
        expect = []
        for cp in chunks:                       # the reference the Node verifier must reproduce exactly
            _wav, durs, _ids = tts._run(cp, 1.0, voice)
            expect.append({"dur": [int(x) for x in durs], "samples": int(len(_wav))})
        rows.append({"lang": lang, "voice": voice, "label": label, "note": note,
                     "text": text, "ps": ps, "ps_stub": ps_stub, "speed": 1.0,
                     "python_chunks": [len(c) for c in chunks], "expect": expect})
        print(f"  {label:<24} ps={len(ps):>4}  stub={len(ps_stub):>4}  chunks={[len(c) for c in chunks]}")

    # Fixed verification case, through the two documented steps (AGENTS #12): runtime layer, then
    # cn2an.transform(..., 'an2cn'), then the G2P the delivery runtime uses.
    norm = normalize_text(FIXED_CASE, "zh")
    an2cn = cn2an.transform(norm, "an2cn")
    fixed_ps, _ = stub_g2p(an2cn)
    delivery_ps, _ = tts.phonemize(FIXED_CASE, "zf_023")
    assert fixed_ps == delivery_ps, "fixed-case two-step path differs from ParadeeZhEn.phonemize"
    print(f"  fixed case            ps={len(fixed_ps):>4}  {FIXED_CASE}")

    out = os.path.join(ROOT, A.out)
    os.makedirs(os.path.join(out, "ort"), exist_ok=True)
    for f in ("index.html", "app.js", "core.mjs"):
        shutil.copy2(os.path.join(ROOT, "demo", f), os.path.join(out, f))
    # Ship studio showcase WAV samples (v3.0.0 vs legacy v1.2.1 A/B players in index.html)
    samples_src = os.path.join(ROOT, "release", "samples")
    samples_dst = os.path.join(out, "samples")
    if os.path.isdir(samples_src):
        os.makedirs(samples_dst, exist_ok=True)
        for fn in sorted(os.listdir(samples_src)):
            if fn.endswith(".wav"):
                shutil.copy2(os.path.join(samples_src, fn), os.path.join(samples_dst, fn))
    shutil.copy2(cfg, os.path.join(out, "config.json"))
    shutil.copy2(onnx, os.path.join(out, "paradee_int8.onnx"))
    for f in ORT_FILES:
        src = os.path.join(ROOT, ORT_SRC, f)
        if not os.path.exists(src):
            raise SystemExit(f"missing ORT asset {src}. Install onnxruntime-web first:\n"
                             f"  cd .tmp/bench/browser && npm i onnxruntime-web@1.31.1")
        shutil.copy2(src, os.path.join(out, "ort", f))
    manifest = build_g2p(out)
    json.dump({"version": version, "ort": "onnxruntime-web 1.31.1 (wasm)", "sentences": rows},
              open(os.path.join(out, "sentences.json"), "w", encoding="utf-8"), ensure_ascii=False)

    if A.prune_raw and not A.gzip:
        raise SystemExit("--prune-raw needs --gzip")
    if A.prune_raw and A.verify:
        raise SystemExit("--prune-raw deletes the raw files the Node verifier reads; run --verify first")
    gz_manifest = write_gz(out) if A.gzip else None

    total = sum(os.path.getsize(os.path.join(dp, f)) for dp, _dn, fn in os.walk(out) for f in fn)
    first_files = ["index.html", "app.js", "core.mjs", "sentences.json", "config.json",
                   "paradee_int8.onnx"] + ["ort/" + f for f in ORT_FILES]
    first_screen = sum(gz(os.path.join(out, f)) for f in first_files)        # server-side gzip
    first_raw = sum(os.path.getsize(os.path.join(out, f)) for f in first_files)
    print(f"built {A.out}  ({total/1e6:.1f} MB on disk, {len(rows)} sentences)")
    zh_extra = manifest['totals']['gzip'] + manifest['module']['gzip']
    en_extra = manifest['en']['totals']['gzip'] + manifest['en']['module']['gzip']
    print(f"  first screen: raw {first_raw/1e6:.2f} MB  ·  server gzip {first_screen/1e6:.2f} MB   "
          f"arbitrary-text extra (gzip): zh {zh_extra/1e6:.2f} MB / en {en_extra/1e6:.2f} MB")
    if gz_manifest:
        small = sum(os.path.getsize(os.path.join(out, f)) for f in
                    ["index.html", "app.js", "core.mjs", "sentences.json", "config.json"])
        gz_first = small + sum(gz_manifest["files"][r]["gz"] for r in
                               ["paradee_int8.onnx", "ort/ort-wasm-simd-threaded.wasm"])
        print(f"  .gz mode: first screen {gz_first/1e6:.2f} MB (raw {first_raw/1e6:.2f} MB) · "
              f"{len(gz_manifest['files'])} files "
              f"{gz_manifest['total']['raw']/1e6:.1f} MB -> {gz_manifest['total']['gz']/1e6:.1f} MB")
    print(f"serve:  python3 -m http.server -d {A.out} 8000   ->  http://localhost:8000/")

    if A.verify:
        bench = os.path.join(ROOT, ".tmp/bench/browser")
        os.makedirs(bench, exist_ok=True)
        ref = os.path.join(bench, "demo_python_ref.json")
        json.dump({"fixed_text": FIXED_CASE, "fixed_ps": fixed_ps,
                   "python_steps": ["normalize_text(text, 'zh')",
                                    "cn2an.transform(text, 'an2cn')",
                                    "misaki.zh.ZHG2P(version='1.1')"]},
                  open(ref, "w", encoding="utf-8"), ensure_ascii=False)
        ver = os.path.join(bench, "verify_demo.mjs")
        open(ver, "w", encoding="utf-8").write(VERIFY_JS)
        r = subprocess.run(["node", ver, out, ref, SIZES_JSON, SIZES_EN_JSON],
                           capture_output=True, text=True)
        print(r.stdout[-8000:])
        if r.returncode != 0:
            print(r.stderr[-3000:], file=sys.stderr)
            raise SystemExit("VERIFY FAILED")
        print("VERIFY PASS")

    if A.prune_raw:
        freed = prune_raw(out, gz_manifest)
        left = sum(os.path.getsize(os.path.join(dp, f)) for dp, _dn, fn in os.walk(out) for f in fn)
        print(f"pruned {len(gz_manifest['files'])} raw files ({freed/1e6:.1f} MB); payload "
              f"{left/1e6:.1f} MB - gz-only build, the page MUST see gz/manifest.json")


def gz(path):
    with open(path, "rb") as f:
        return len(gzip.compress(f.read(), 9))



# ---- compressed-asset mode (--gzip) ---------------------------------------------------------
# Rationale: a host that does not compress on the fly serves these bytes as-is. Measured on a
# Hugging Face static Space (2026-12-03): no content-encoding on .html/.js/.onnx/.json, so the
# 10.87 MB gzip first screen arrives as 43.6 MB. --gzip ships the same bytes twice (raw + .gz) and
# gz/manifest.json; the page decompresses with DecompressionStream and checks size + sha256.
GZ_TARGETS = (["paradee_int8.onnx", "ort/ort-wasm-simd-threaded.wasm"]
              + ["g2p/data/" + f for f in G2P_DATA_FILES] + ["g2p/data/" + EN_DATA_NAME])


def write_gz(out):
    """Write gz/<path>.gz for every GZ_TARGET and gz/manifest.json (reproducible bytes)."""
    files = {}
    for rel in GZ_TARGETS:
        src = os.path.join(out, rel)
        if not os.path.exists(src):
            raise SystemExit(f"--gzip: missing {src}")
        with open(src, "rb") as f:
            raw = f.read()
        blob = gzip.compress(raw, 9, mtime=0)          # mtime=0: same bytes on every build
        dst = os.path.join(out, "gz", rel) + ".gz"
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as f:
            f.write(blob)
        files[rel] = {"bytes": len(raw), "gz": len(blob),
                      "sha256": hashlib.sha256(raw).hexdigest()}
    manifest = {"mode": "gzip",
                "note": "page decompresses with DecompressionStream; see demo/README.md",
                "total": {"raw": sum(v["bytes"] for v in files.values()),
                          "gz": sum(v["gz"] for v in files.values())},
                "files": files}
    with open(os.path.join(out, "gz", "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
    return manifest


def prune_raw(out, manifest):
    """Delete the raw originals of the .gz assets: the payload a non-compressing host needs."""
    freed = 0
    for rel in manifest["files"]:
        path = os.path.join(out, rel)
        if os.path.exists(path):
            freed += os.path.getsize(path)
            os.remove(path)
    return freed


# Node verifier -- five deterministic items, each printing PASS/FAIL:
#   p1 PARITY  preset sentences: Han rows char-exact, English/mixed rows char-accuracy >= 0.99
#   p2 EN-READ English is READ (no <EN:...> stub); empty/over-long input still refused
#   p3 PARITY  fixed number/currency/date sentence: JS == Python two-step reference
#   p4 BUDGET  zh gzip == sizes.json total_shipped_full AND en gzip == sizes_en.json; one phrase table
#   p5 CHUNK   the pre-existing 9 chunk assertions (durations element-wise + length identity)
#   p6 CONTRACT symbols the front ends cannot read are dropped + reported, never sent to the graph
VERIFY_JS = r"""
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import * as ort from 'onnxruntime-web';

const dir = resolve(process.argv[2]);
const ref = JSON.parse(readFileSync(process.argv[3], 'utf8'));
const sizes = JSON.parse(readFileSync(process.argv[4], 'utf8'));
const sizesEn = JSON.parse(readFileSync(process.argv[5], 'utf8'));
const byName = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
let fails = 0;
const check = (id, tag, ok, detail) => {
  console.log(`${ok ? 'PASS' : 'FAIL'} ${id} ${tag} ${detail}`);
  if (!ok) fails++;
};
// Character accuracy (Levenshtein) for the English rows: the JS port is a measured approximation,
// so those rows are judged by accuracy, not by equality. Han-only rows stay char-exact.
const charAcc = (a, b) => {
  if (a === b) return 1;
  const la = a.length, lb = b.length;
  let prev = Array.from({ length: lb + 1 }, (_, j) => j);
  for (let i = 1; i <= la; i++) {
    const cur = [i];
    for (let j = 1; j <= lb; j++) cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1,
      prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    prev = cur;
  }
  return 1 - prev[lb] / Math.max(la, lb, 1);
};
const EN_MIN_ACC = 0.99;
const firstDiff = (a, b) => {
  let i = 0;
  while (i < Math.min(a.length, b.length) && a[i] === b[i]) i++;
  return `at ${i}: py=${JSON.stringify(a.slice(i, i + 20))} js=${JSON.stringify(b.slice(i, i + 20))}`;
};

// ---- shipped-page modules ----------------------------------------------------------------
const core = await import(pathToFileURL(dir + '/core.mjs').href);
const g2pMod = await import(pathToFileURL(dir + '/g2p/g2p.mjs').href);
const tLoad = performance.now();
// The page calls createG2PBrowser(), which applies g2pMod.PAGE_OPTS; use the same object here so a
// page-side option change cannot pass this gate while breaking the page (the 2026-12-01 bug: the
// page ran without prenorm and read "12,500 元" as 十二、五百).
const engine = g2pMod.createG2P({ ...g2pMod.PAGE_OPTS });
const loadMs = Math.round(performance.now() - tLoad);
const rssMb = process.memoryUsage ? process.memoryUsage().rss / 1e6 : 0;
console.log(`INFO g2p_load ${loadMs} ms, rss ${rssMb.toFixed(0)} MB, ` +
            `dict gzip ${g2pMod.G2P_DATA_FILES.length} files`);
const stubEn = (en) => '<EN:' + en + '>';

// ---- p1: preset parity ------------------------------------------------------------------
// Han-only rows must be character-for-character; English and code-switched rows are judged by
// character accuracy against the Python phonemes (misaki.en needs spaCy, which has no JS port).
const S = JSON.parse(readFileSync(dir + '/sentences.json', 'utf8'));
const enMod = await import(pathToFileURL(dir + '/g2p/en_g2p.mjs').href);
const en = enMod.createEnG2P({});
const enCallable = (run) => en.g2p(run);
const pagePhonemes = (row) => {
  if (row.lang === 'en') return en.g2p(row.text);           // pure English -> English front end
  if (/[A-Za-z]/.test(row.text)) return engine.g2p(row.text, enCallable);   // mixed -> zh + en
  return engine.g2p(row.text);                             // Han only
};
let nHan = 0, okHan = 0, nLat = 0, latAcc = 0, stubs = 0;
const tG = performance.now();
for (const row of S.sentences) {
  const js = pagePhonemes(row);
  if (js.includes('<EN:')) stubs++;
  if (!/[A-Za-z]/.test(row.text)) {
    nHan++;
    if (js === row.ps) okHan++;
    else console.log(`  DIFF ${row.label}: ${firstDiff(row.ps, js)}`);
  } else {
    nLat++;
    const acc = charAcc(row.ps, js);
    latAcc += acc;
    if (acc < EN_MIN_ACC) console.log(`  DIFF ${row.label}: acc ${acc.toFixed(4)} ${firstDiff(row.ps, js)}`);
  }
}
const g2pMs = Math.round(performance.now() - tG);
const latAccAvg = nLat ? latAcc / nLat : 1;
check('p1', 'PARITY', nHan === S.sentences.length - nLat && okHan === nHan && stubs === 0
  && nLat === 3 && latAccAvg >= EN_MIN_ACC,
  `han ${okHan}/${nHan} char-exact; latin ${nLat} rows mean char-accuracy ${latAccAvg.toFixed(4)} ` +
  `(gate ${EN_MIN_ACC}); english stubs ${stubs}`);

// ---- p2: English must be READ, not refused; empty/over-long still refused -----------------
const latin = ['帮我 check 一下 latency。', '这个 PR 我下午再 review 一下。', 'Hello there. 你好。',
               'Hello there. This is a test.'];
let read = 0, p2stub = 0;
for (const t of latin) {
  const ps = (/[\u4e00-\u9fff]/.test(t)) ? engine.g2p(t, enCallable) : en.g2p(t);
  if (!ps.includes('<EN:')) p2stub++;
  else console.log(`  STUBBED ${JSON.stringify(t)} -> ${JSON.stringify(ps)}`);
  const g = core.checkPhonemes(ps);
  if (g.ok && g.phonemes === ps) read++;
  else console.log(`  NOT-READ ${JSON.stringify(t)} -> ${JSON.stringify(ps)}`);
}
const empty = core.checkPhonemes(engine.g2p('   '));
const over = core.checkPhonemes('ㄓ'.repeat(core.MAX_INPUT_PHONEMES + 1));
const textEmpty = core.checkInputText('   ');
const textOver = core.checkInputText('字'.repeat(core.MAX_INPUT_CHARS + 1));
check('p2', 'EN-READ',
  read === latin.length && p2stub === latin.length && !empty.ok && empty.kind === 'empty' &&
  !over.ok && over.kind === 'too_long' &&
  !textEmpty.ok && textEmpty.kind === 'empty' && !textOver.ok && textOver.kind === 'too_long',
  `english_read ${read}/${latin.length} (stubs ${p2stub}); empty=${empty.kind}; ` +
  `phonemes>${core.MAX_INPUT_PHONEMES}=${over.kind}; text>${core.MAX_INPUT_CHARS}=${textOver.kind}`);

// ---- p3: fixed number / currency / date sentence ----------------------------------------
const jsFixed = engine.g2p(ref.fixed_text, stubEn);
check('p3', 'PARITY', jsFixed === ref.fixed_ps,
  `fixed_case ${jsFixed === ref.fixed_ps ? 'char-exact' : firstDiff(ref.fixed_ps, jsFixed)} ` +
  `vs Python [${ref.python_steps.join(' -> ')}]`);

// ---- p4: two size claims, one phrase table ----------------------------------------------
const man = JSON.parse(readFileSync(dir + '/g2p/manifest.json', 'utf8'));
const files = Object.keys(man.files).sort(byName);
const want = sizes['total_shipped_full'];
const gzipSum = files.reduce((a, f) => a + man.files[f].gzip, 0);
const byteSum = files.reduce((a, f) => a + man.files[f].bytes, 0);
const expectFiles = ['finalseg_model.json', 'jieba_dict.json', 'pinyin_chars.json',
                     'pinyin_phrases.json', 'posseg_model.json', 'py_numeric.json'];
const onDisk = readdirSync(dir + '/g2p/data').sort(byName);
const enData = man.en.files['en_g2p.json'];
const wantEn = sizesEn['en_g2p.json'];
const enBytes = Object.values(man.en.files).reduce((a, v) => a + v.bytes, 0);
const enGzip = Object.values(man.en.files).reduce((a, v) => a + v.gzip, 0);
const setOk = files.join(',') === expectFiles.join(',')
  && onDisk.join(',') === [...expectFiles, 'en_g2p.json'].sort(byName).join(',')
  && !files.includes('pinyin_pruned.json');
const perFile = files.every((f) => man.files[f].gzip === sizes.files[f].gzip
  && man.files[f].bytes === sizes.files[f].bytes);
const budgetOk = Math.abs(gzipSum - want.gzip) <= 1024 && byteSum === want.bytes
  && man.bundle === 'full' && man.phrase_table === 'pinyin_phrases.json'
  && man.phrase_entries === sizes.full_phrase_entries;
const enOk = enData.gzip === wantEn.gzip && enData.bytes === wantEn.bytes
  && man.en.totals.gzip === enGzip && man.en.totals.bytes === enBytes;
check('p4', 'BUDGET', setOk && perFile && budgetOk && enOk,
  `zh_gzip ${gzipSum} B vs sizes ${want.gzip} B (delta ${gzipSum - want.gzip} B); ` +
  `en_gzip ${enGzip} B vs sizes_en ${wantEn.gzip} B (delta ${enGzip - wantEn.gzip} B); ` +
  `${files.length} zh files + en_g2p.json in manifest and on disk, ` +
  `phrase table ${man.phrase_entries} entries, pruned absent`);

// ---- p5: the pre-existing chunk contract (regressions forbidden) ------------------------
const cfg = JSON.parse(readFileSync(dir + '/config.json', 'utf8'));
ort.env.wasm.wasmPaths = dir + '/ort/';
ort.env.wasm.numThreads = 1;
ort.env.logLevel = 'error';
const sess = await ort.InferenceSession.create(dir + '/paradee_int8.onnx',
  { executionProviders: ['wasm'], graphOptimizationLevel: 'all' });
const outName = sess.outputNames[0];
let checks = 0, chunkFails = 0;
for (const row of S.sentences) {
  const vr = Math.max(0, cfg.voices.indexOf(row.voice));
  const chunks = core.splitPhonemes(row.ps);
  const got = chunks.map((c) => c.length);
  if (JSON.stringify(got) !== JSON.stringify(row.python_chunks)) {
    console.log(`  FAIL ${row.label}: split ${JSON.stringify(got)} != python ${JSON.stringify(row.python_chunks)}`);
    chunkFails++;
  }
  const pieces = [];
  for (let i = 0; i < chunks.length; i++) {
    const ids = core.idsFromPhonemes(chunks[i], cfg.vocab);
    const noise = core.excitationNoise(chunks[i], vr, row.speed, ids.length);
    const feed = {
      input_ids: new ort.Tensor('int64', BigInt64Array.from(ids.map(BigInt)), [1, ids.length]),
      speed: new ort.Tensor('float32', Float32Array.from([row.speed]), [1]),
      noise: new ort.Tensor('float32', noise, [1, noise.length]),
    };
    if (cfg.voices.length > 1) feed.voice = new ort.Tensor('int64', BigInt64Array.from([BigInt(vr)]), [1]);
    const out = await sess.run(feed);
    const wave = out[outName].data;
    const durs = Array.from(out[sess.outputNames[1]].data, (x) => Number(x));
    const w = row.expect[i];
    checks++;
    if (JSON.stringify(durs) !== JSON.stringify(w.dur)) {
      const at = durs.findIndex((v, k) => v !== w.dur[k]);
      console.log(`  FAIL ${row.label} chunk ${i}: durations differ at ${at} (${durs[at]} vs ${w.dur[at]})`);
      chunkFails++;
    }
    if (durs.reduce((a, b) => a + b, 0) * core.FRAME_HOP !== wave.length) {
      console.log(`  FAIL ${row.label} chunk ${i}: sum(dur)*${core.FRAME_HOP} != ${wave.length}`);
      chunkFails++;
    }
    pieces.push(wave instanceof Float32Array ? wave : new Float32Array(wave));
  }
}
check('p5', 'CHUNK', chunkFails === 0 && checks === 9,
  `legacy ${checks} chunk checks, ${chunkFails} failures`);

// ---- p6: phoneme contract -----------------------------------------------------------------
// The model's alphabet is cfg.vocab. The front ends emit ❓ for input symbols they cannot read
// (slash, braces, ©, ★, ...); the page must repair that at one boundary, not crash. This battery
// is the regression for the 2026-12-02 report ("Web / WebAssembly" -> phonemes ❓ are not in the
// vocabulary).
const SYMBOL_BATTERY = [
  '模型在你的浏览器里跑（ONNX Runtime Web / WebAssembly）。没有服务器、没有 API、没有上传。',
  'Web / WebAssembly', 'A/B 测试', '价格 ￥99 与 €20', '©2026 ★ 版本', '符号 ^_`{}[] 结束',
  '访问 https://example.com/a/b 看看', 'Hello / 你好', '3/4 的人', '~-~',
];
let p6bad = 0, p6dropped = 0, p6empty = 0, p6stub = 0;
for (const text of SYMBOL_BATTERY) {
  const hasHan = /[\u3400-\u9fff]/.test(text);
  const mode = (!hasHan && /[A-Za-z]/.test(text)) ? 'en' : 'zh';
  const g2pFn = mode === 'en' ? (x) => en.g2p(x) : (x) => engine.g2p(x, enCallable);
  const r = core.repairPhonemes(text, g2pFn, cfg.vocab);
  const bad = [...r.phonemes].filter((c) => !(c in cfg.vocab));
  if (bad.length) { p6bad++; console.log(`  OOV after repair: ${JSON.stringify(bad)} from ${JSON.stringify(text)}`); }
  if (r.phonemes.includes('<EN:')) p6stub++;
  if (!r.phonemes.trim()) { p6empty++; console.log(`  EMPTY after repair: ${JSON.stringify(text)}`); }
  if (r.dropped.length) p6dropped++;
}
// Over-drop guard: "￥" alone is unreadable (the currency rule needs the digits that follow), but in
// "价格 ￥99" it is already rewritten to "99元" -- a repair that probes characters in isolation
// would drop it and delete a word. Readable-in-context symbols must survive.
const overDrop = (() => {
  const text = '价格 ￥99 与 €20；符号 ^_ 结束。';
  const r = core.repairPhonemes(text, (x) => engine.g2p(x, enCallable), cfg.vocab);
  return r.dropped.filter((c) => c === '￥' || c === '€').length;
})();
check('p6', 'CONTRACT', p6bad === 0 && p6stub === 0 && p6empty === 0 && p6dropped >= 6 && overDrop === 0,
  `${SYMBOL_BATTERY.length} symbol-laden inputs: oov ${p6bad}, stubs ${p6stub}, empty ${p6empty}, ` +
  `repaired ${p6dropped} (dropped chars reported, model only ever sees cfg.vocab); ` +
  `over_drop ${overDrop} (￥/€ readable in context must be kept)`);

// ---- p7: compressed assets (.gz mode) ------------------------------------------------------
// A host that does not compress on the fly (HF static Spaces) is served gz/<path>.gz. Prove that
// every manifest row decompresses to the exact bytes of the raw file (and of the file on disk when
// it is still there), then report what the first screen costs in .gz mode.
const gzManifestPath = dir + '/gz/manifest.json';
let p7rows = 0, p7bad = 0, p7first = 0, p7raw = 0, p7bytes = 0;
if (existsSync(gzManifestPath)) {
  const M = JSON.parse(readFileSync(gzManifestPath, 'utf8'));
  const zlib = await import('node:zlib');
  const { createHash } = await import('node:crypto');
  for (const [rel, row] of Object.entries(M.files)) {
    p7rows++;
    let raw;
    try {
      raw = zlib.gunzipSync(readFileSync(dir + '/gz/' + rel + '.gz'));
    } catch (e) {
      p7bad++; console.log(`  FAIL ${rel}: gunzip ${e.message}`); continue;
    }
    p7bytes += raw.length;
    if (raw.length !== row.bytes) { p7bad++; console.log(`  FAIL ${rel}: ${raw.length} != ${row.bytes} bytes`); }
    const sha = createHash('sha256').update(raw).digest('hex');
    if (sha !== row.sha256) { p7bad++; console.log(`  FAIL ${rel}: sha256 mismatch`); }
    const onDisk = dir + '/' + rel;
    if (existsSync(onDisk) && !readFileSync(onDisk).equals(raw)) {
      p7bad++; console.log(`  FAIL ${rel}: .gz differs from the raw file on disk`);
    }
  }
  const SMALL = ['index.html', 'app.js', 'core.mjs', 'sentences.json', 'config.json'];
  for (const f of SMALL) { const n = readFileSync(dir + '/' + f).length; p7first += n; p7raw += n; }
  for (const rel of ['paradee_int8.onnx', 'ort/ort-wasm-simd-threaded.wasm']) {
    if (!M.files[rel]) { p7bad++; console.log(`  FAIL manifest is missing ${rel}`); continue; }
    p7first += readFileSync(dir + '/gz/' + rel + '.gz').length;
    p7raw += M.files[rel].bytes;
  }
}
const p7ok = p7rows === 0 ? !existsSync(gzManifestPath) : (p7bad === 0 && p7rows >= 9 && p7first < 16e6);
check('p7', 'COMPRESSED', p7ok,
  p7rows === 0
    ? 'no gz/manifest.json (raw build; --gzip builds get this gate)'
    : `${p7rows} .gz rows, ${p7bad} bad, first screen ${(p7first / 1e6).toFixed(2)} MB via .gz ` +
      `(raw ${(p7raw / 1e6).toFixed(2)} MB, budget 16 MB), ${(p7bytes / 1e6).toFixed(1)} MB decompressed`);

console.log(`INFO g2p_ms total ${g2pMs} ms for ${S.sentences.length} presets ` +
            `(${(g2pMs / S.sentences.length).toFixed(1)} ms/sentence)`);

console.log(fails ? `VERIFY FAIL (${fails} item(s))` : 'VERIFY PASS');
process.exit(fails ? 1 : 0);
"""

if __name__ == "__main__":
    main()
