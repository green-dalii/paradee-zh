#!/usr/bin/env python
"""Parity gate: the JS Chinese G2P must produce the SAME phoneme string as the Python runtime.

Why a gate and not a one-off measurement
----------------------------------------
`browser-deployment.md` §7-2 says the browser port may not ship on "character agreement of
99.x %". Pronouncing a word differently is a silent failure: nothing raises, only CER or a human
ear notices. So the port needs a gate that fails loudly, the same way `g2p_consistency.py` fails
for the training-vs-deployment G2P.

What this compares
------------------
Python: `scripts/paradee_zh.py` -> `ParadeeZhEn.phonemize(text, "zh")` (the delivery path:
`normalize_text` then `misaki.zh.ZHG2P(version="1.1")`).
JS    : `scripts/browser_g2p/g2p.mjs --prenorm` (the same two layers, ported).

Scope note: the prototype stubs English segments (`<EN:…>`) because misaki.en + spaCy have no JS
equivalent, so this gate only covers rows whose comparison is well defined -- Mandarin rows that
contain no Latin letters. That is stated, not hidden: the code-switch capability of the browser
build is *not* covered by this gate (see reference/research/browser-g2p-port.md §6).

Provenance note: by default this runs on `release/benchmarks/eval_set.jsonl`, which was authored
*after* the port, on text the port was never tuned on. That is deliberate -- it is the only
sentence list in the repo that is both public and independent of the port's author.

usage (repo root):
    python scripts/browser_g2p/build_data.py             # once: export the data tables (~35 s)
    python scripts/browser_g2p/check_parity.py           # gate: exit 0 only on exact parity
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

DEFAULT_SET = os.path.join(ROOT, "release", "benchmarks", "eval_set.jsonl")


def load_texts(path, langs):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if r.get("lang") in langs and not re.search(r"[A-Za-z]", r["text"]):
                rows.append(r)
    return rows


def run_js(texts, data_dir):
    if not os.path.isdir(data_dir):
        raise SystemExit(
            f"no data tables at {data_dir}; run: python scripts/browser_g2p/build_data.py")
    node = os.environ.get("NODE", "node")
    if not shutil.which(node):
        raise SystemExit(f"{node!r} not found; install Node or set NODE=/path/to/node")
    import tempfile
    with tempfile.TemporaryDirectory(prefix="paradee-g2p-") as tmp:
        inp = os.path.join(tmp, "in.json")
        out = os.path.join(tmp, "out.json")
        with open(inp, "w", encoding="utf-8") as f:
            json.dump(texts, f, ensure_ascii=False)
        p = subprocess.run([node, os.path.join(HERE, "g2p.mjs"), "--in", inp, "--out", out,
                            "--stub-en", "--prenorm"], capture_output=True, text=True)
        if p.returncode != 0:
            raise SystemExit(f"g2p.mjs failed (rc={p.returncode}):\n{(p.stderr or p.stdout)[-1200:]}")
        res = json.load(open(out, encoding="utf-8"))
    return [r["ps"] if isinstance(r, dict) else r for r in res["results"]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default=DEFAULT_SET, help="JSONL with id/lang/category/text")
    ap.add_argument("--langs", default="zh", help="comma list; 'cs' is only valid with Latin-free rows")
    ap.add_argument("--data-dir", default=os.path.join(HERE, "data"))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--show", type=int, default=5, help="how many mismatches to print")
    A = ap.parse_args()

    rows = load_texts(A.set, [x for x in A.langs.split(",") if x])
    if A.limit:
        rows = rows[: A.limit]
    if not rows:
        raise SystemExit(f"no eligible rows in {A.set}")

    import paradee_zh                                    # noqa: E402  (needs the zh extras)
    tts = paradee_zh.ParadeeZhEn.phonemize_only(os.path.join(ROOT, "data", "config_zh.json"))
    want = [tts.phonemize(r["text"], "zh")[0] for r in rows]
    got = run_js([r["text"] for r in rows], A.data_dir)
    if len(got) != len(rows):
        # A short reply (crashed row, filtered result, truncated file) must not silently compare
        # only the prefix: zip() would drop the tail and the gate would print PASS.
        print(f"rows={len(rows)}  js_returned={len(got)}  -> PARITY FAIL (row count mismatch)")
        return 1

    bad = [(r, w, g) for r, w, g in zip(rows, want, got) if w != g]
    print(f"rows={len(rows)}  exact_match={len(rows) - len(bad)}  mismatch={len(bad)}")
    if any(not g for g in got):
        print("PARITY FAIL (at least one row produced an empty phoneme string)")
        return 1
    for r, w, g in bad[: A.show]:
        print(f"\nMISMATCH {r['id']}  {r['text']}")
        print(f"  python {w}")
        print(f"  js     {g}")
    if bad:
        print("\nPARITY FAIL")
        return 1
    print("PARITY PASS (character-for-character)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
