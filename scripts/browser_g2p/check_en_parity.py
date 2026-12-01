#!/usr/bin/env python3
"""Gate: how close is the browser English G2P (`en_g2p.mjs`) to the Python runtime?

The Chinese port is character-for-character (`check_parity.py`). English cannot be, because
misaki's English front end needs spaCy's neural tokenizer + POS tagger. This gate measures the
gap instead of hiding it:

* `ref`  -- phonemes from the Python runtime: `misaki.en.G2P` for English rows, and
            `misaki.zh.ZHG2P(en_callable=...)` after `normalize_text(...)` for mixed rows.
* `js`   -- the same rows through the shipped JS (Node), using the page's options.
* report -- sentence-level exact match, character accuracy, and the token-level diff classes.

The numbers are quoted in `reference/research/browser-g2p-port.md`; `tests/test_demo_g2p.py`
runs this gate in CI with the thresholds recorded at the top.

Run from the repo root:
    vendor/paradee/training/.venv/bin/python scripts/browser_g2p/check_en_parity.py
"""
from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))

# The thresholds are a contract: raise them only with a measurement, never lower them silently.
# Measured 2026-12-01, n=300 (465 rows): sentence-exact 86.2 % overall / 80.1 % English / 98.7 %
# mixed; character accuracy 99.66 % overall. The exact rate moves a few points with the sample, so
# the gate is on character accuracy (stable) plus a loose floor on exact sentences.
MIN_SENTENCE_EXACT = 0.80      # fraction of rows whose phoneme string is character-identical
MIN_CHAR_ACCURACY = 0.995      # characters identical after a best-effort alignment (see below)

EDGE_CASES = [
    "Hello world, this is a test.",
    "The read is 1,250 dollars.",
    "ONNX Runtime Web",
    "it's a state-of-the-art model, 3.5 percent",
    "We don't have $31 left.",
    "Dr. Smith arrived on 4 August 1999.",
    "The 1st and 2nd place teams scored 17th.",
    "A U.S. company, e.g. Apple, can't do that.",
    "COVID-19 changed 2020's plans.",
    "I read the paper yesterday, and I read it again today.",
    "He lives here; she lives there.",
    "Please check the attachment.",
    "帮我 check 一下 latency。",
    "这个 PR 我下午再 review 一下。",
    "Hello there, 你好！",
]


def py_reference(rows):
    """Python phonemes for each row, through the same two front ends the runtime uses."""
    from misaki import en, espeak
    import paradee_zh

    en_g2p = en.G2P(trf=False, british=False, fallback=espeak.EspeakFallback(british=False), unk="")
    cfg = json.loads((ROOT / "models/paradee_zh_en_v1.2.1/config.json").read_text())
    tts = paradee_zh.ParadeeZhEn.__new__(paradee_zh.ParadeeZhEn)
    tts.vocab, tts.voices, tts.languages = cfg["vocab"], cfg["voices"], cfg["languages"]
    tts.sample_rate = 24000
    tts._g2p = {}

    out = []
    for row in rows:
        kind, text = row["kind"], row["text"]
        if kind == "en":
            ps = en_g2p(text)[0]
        else:                          # runtime path for a zh-voice sentence with English inside
            norm = paradee_zh.normalize_text(text, "zh")
            ps = tts.g2p("zh")(norm)[0]
        out.append({"text": text, "kind": kind, "ps": ps})
    return out


def collect_rows(n, seed=0):
    rng = random.Random(seed)
    rows = []
    en_rows = json.loads((ROOT / "data/sents/en.json").read_text())
    cs_rows = json.loads((ROOT / "data/sents/cs.json").read_text())
    rows += [{"kind": "en", "text": r["text"]} for r in rng.sample(en_rows, n)]
    rows += [{"kind": "mix", "text": r["text"]} for r in rng.sample(cs_rows, max(1, n // 2))]
    rows += [{"kind": ("en" if r["text"].isascii() else "mix"), "text": r["text"]} for r in
             ({"text": t} for t in EDGE_CASES)]
    return rows


def run_js(ref, tmpdir):
    ref_path = Path(tmpdir) / "ref.json"
    out_path = Path(tmpdir) / "js.json"
    ref_path.write_text(json.dumps(ref, ensure_ascii=False))
    cmd = ["node", str(HERE / "en_g2p.mjs"), "--in", str(ref_path), "--out", str(out_path)]
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT))
    if p.returncode != 0:
        print(p.stdout[-4000:])
        print(p.stderr[-4000:], file=sys.stderr)
        raise SystemExit(f"node failed with rc={p.returncode}")
    return json.loads(out_path.read_text())


def align_accuracy(a, b):
    """Character accuracy with Levenshtein distance (insertions + deletions + substitutions)."""
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        for j in range(1, lb + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] != b[j - 1]))
        prev = cur
    return 1.0 - prev[lb] / max(la, lb, 1)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=60, help="English corpus rows (plus n/2 mixed rows)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--show", type=int, default=8, help="print this many mismatches")
    ap.add_argument("--report", default="", help="write the JSON report here")
    ap.add_argument("--no-gate", action="store_true", help="print numbers, do not fail the build")
    a = ap.parse_args()

    rows = collect_rows(a.n, a.seed)
    ref = py_reference(rows)
    js = run_js(ref, tempfile.mkdtemp(prefix="en_parity_"))
    js_rows = js["results"]

    exact = 0
    char_sum = 0.0
    diffs = []
    for r, j in zip(ref, js_rows):
        same = r["ps"] == j["ps"]
        acc = align_accuracy(r["ps"], j["ps"])
        exact += same
        char_sum += acc
        if not same:
            diffs.append((r, j, acc))
    n = len(ref)
    stats = {"rows": n, "exact": exact, "exact_rate": exact / n, "char_accuracy": char_sum / n,
             "by_kind": {}}
    for kind in ("en", "mix"):
        sub = [(r, j) for r, j in zip(ref, js_rows) if r["kind"] == kind]
        if sub:
            stats["by_kind"][kind] = {
                "rows": len(sub),
                "exact": sum(1 for r, j in sub if r["ps"] == j["ps"]),
                "char_accuracy": sum(align_accuracy(r["ps"], j["ps"]) for r, j in sub) / len(sub),
            }
    print(f"rows={n}  exact={exact} ({exact / n:.2%})  char_accuracy={char_sum / n:.4%}")
    for kind, s in stats["by_kind"].items():
        print(f"  {kind:4s}: rows={s['rows']:3d} exact={s['exact']:3d} ({s['exact'] / s['rows']:6.2%}) "
              f"char_accuracy={s['char_accuracy']:.4%}")
    js_stats = js.get("stats", {})
    print(f"  fallback hits={js_stats.get('fallback', 0)}  approx={js_stats.get('approx', 0)}  "
          f"misses={len(js_stats.get('miss', []))} {js_stats.get('miss', [])[:8]}")
    # AGENTS #2: every phoneme character must exist in the delivery vocabulary, or the runtime
    # silently drops the word ("❓" is not in the vocab, so the token disappears from the audio).
    vocab = set(json.loads((ROOT / "models/paradee_zh_en_v1.2.1/config.json").read_text())["vocab"])
    oov = {}
    for j in js_rows:
        for c in j["ps"]:
            if c not in vocab:
                oov[c] = oov.get(c, 0) + 1
    stats["oov_chars"] = oov
    if oov:
        print(f"  OOV characters (not in the delivery vocab): {oov}")
    else:
        print(f"  vocab: all {sum(len(j['ps']) for j in js_rows)} phoneme characters are in the "
              f"{len(vocab)}-symbol delivery vocab")
    for r, j, acc in diffs[:a.show]:
        i = 0
        while i < min(len(r["ps"]), len(j["ps"])) and r["ps"][i] == j["ps"][i]:
            i += 1
        print(f"  DIFF [{r['kind']}] {r['text'][:60]!r} acc={acc:.2%}")
        print(f"        py={r['ps'][max(0, i - 20):i + 30]!r}")
        print(f"        js={j['ps'][max(0, i - 20):i + 30]!r}")

    if a.report:
        Path(a.report).write_text(json.dumps({"stats": stats, "js": js_stats,
                                              "misses": diffs[:50] and []}, ensure_ascii=False, indent=1))
    ok = (stats["exact_rate"] >= MIN_SENTENCE_EXACT
          and stats["char_accuracy"] >= MIN_CHAR_ACCURACY
          and not stats["oov_chars"])
    print(("PARITY PASS" if ok else "PARITY FAIL") +
          f"  (gate: exact>={MIN_SENTENCE_EXACT:.0%}, char_accuracy>={MIN_CHAR_ACCURACY:.1%})")
    return 0 if (ok or a.no_gate) else 1


if __name__ == "__main__":
    raise SystemExit(main())
