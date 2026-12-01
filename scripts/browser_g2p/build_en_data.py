#!/usr/bin/env python3
"""Build the English G2P tables the browser port (`en_g2p.mjs`) reads.

What goes in:

* `lex`  -- misaki's `Lexicon` dictionaries (us_gold + us_silver, gold wins on a collision),
            *un-grown*: the port re-creates `Lexicon.grow_dictionary()` at load, so shipping the
            title-case duplicates would only cost bytes.
* `oov`  -- words that misaki phonemizes through the espeak fallback (proper nouns, inflections
            the lexicon misses).  Computed here, once, because the browser has no espeak: this is
            the same `EspeakFallback` the Python runtime uses, so the shipped phonemes are the
            Python ones, not an approximation.
* `letters` -- the single-letter entries `Lexicon.get_NNP()` spells acronyms with.

The tables are deterministic: same packages in, same JSON out (`--check` re-builds and diffs).

Run from the repo root:
    export HF_HUB_OFFLINE=1
    vendor/paradee/training/.venv/bin/python scripts/browser_g2p/build_en_data.py
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "data" / "en_g2p.json"
SIZES = Path(__file__).resolve().parent / "data" / "sizes_en.json"

# Words are collected from text we actually ship or test, plus the system dictionary. The system
# dictionary is optional: a machine without /usr/share/dict/words still builds, it just has fewer
# fallback words (the build prints the counts so a silent shrink is visible).
DICT_PATHS = ["/usr/share/dict/words", "/usr/share/dict/propernames"]
TEXT_GLOBS = ["docs/en/*.md", "README.md", "README.zh-CN.md", "CONTRIBUTING.md", "CONTRIBUTING.zh-CN.md",
              "DEPLOY.md", "docs/zh-CN/*.md", "release/README.md", "demo/*.md",
              "scripts/browser_g2p/README.md", "reference/research/browser-g2p-port.md"]
CORPORA = ["data/sents/en.json", "data/sents/cs.json"]
EVAL_SETS = ["release/benchmarks/eval_set.jsonl"]

WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\u2019-]*")


def collect_words() -> tuple[set[str], dict[str, int]]:
    """Surface forms (case preserved) worth a phoneme entry, plus where they came from."""
    words: set[str] = set()
    src = {"dict": 0, "corpus": 0, "docs": 0, "eval": 0}
    for p in DICT_PATHS:
        f = Path(p)
        if not f.exists():
            print(f"WARN  no {p} (fallback vocabulary will be smaller)", file=sys.stderr)
            continue
        for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            w = line.strip()
            if WORD_RE.fullmatch(w):
                words.add(w.lower())          # espeak is case-insensitive (measured)
                src["dict"] += 1
    for p in CORPORA:
        f = ROOT / p
        if not f.exists():
            continue
        for row in json.loads(f.read_text(encoding="utf-8")):
            for w in WORD_RE.findall(row["text"]):
                v = w.lower()
                if v not in words:
                    words.add(v)
                    src["corpus"] += 1
    for g in TEXT_GLOBS:
        for f in sorted(ROOT.glob(g)):
            if not f.is_file():
                continue
            txt = re.sub(r"```.*?```", " ", f.read_text(encoding="utf-8", errors="ignore"), flags=re.S)
            txt = re.sub(r"`[^`]*`", " ", txt)
            for w in WORD_RE.findall(txt):
                v = w.lower()
                if v not in words:
                    words.add(v)
                    src["docs"] += 1
    for p in EVAL_SETS:
        f = ROOT / p
        if not f.exists():
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            for w in WORD_RE.findall(json.loads(line).get("text", "")):
                v = w.lower()
                if v not in words:
                    words.add(v)
                    src["eval"] += 1
    return words, src


def build() -> dict:
    from misaki import en, espeak            # noqa: E402  (import inside so --help works anywhere)

    t0 = time.time()
    lex = en.Lexicon(british=False)          # grown dictionaries: what misaki actually looks up
    golds, silvers = lex.golds, lex.silvers

    # Un-grow: keep one key per lower/title pair. `Lexicon.grow_dictionary` makes the pair
    # symmetric, so a title-case key whose lowercase twin has the same value is redundant.
    def ungrow(d):
        out = {}
        for k, v in d.items():
            if len(k) >= 2 and k == k.lower().capitalize() and d.get(k.lower()) == v:
                continue
            out[k] = v
        return out

    gold_raw, silver_raw = ungrow(golds), ungrow(silvers)

    words, src = collect_words()
    merged = dict(gold_raw)
    for k, v in silver_raw.items():
        merged.setdefault(k, v)
    print(f"lexicon: gold {len(golds)} -> {len(gold_raw)}, silver {len(silvers)} -> {len(silver_raw)}, "
          f"merged {len(merged)}; candidates {len(words)}")

    # Fallback words: everything misaki would send to espeak. Batch the phonemizer (one call per
    # word is ~1 ms; batches are ~20x faster).
    fb = espeak.EspeakFallback(british=False)
    need = []
    for w in sorted(words):
        if w in merged:
            continue
        if not w.replace("'", "").replace("\u2019", "").isalpha():
            continue
        if w.isupper() and len(w) > 1:        # acronyms are spelled from letters, not phonemized
            continue
        need.append(w)

    class Tok:
        __slots__ = ("text",)

        def __init__(self, t):
            self.text = t

    has = {w: False for w in need}
    batch = fb.backend.phonemize(need)
    oov = {}
    for w, ps in zip(need, batch):
        if not ps:
            continue
        ps = ps.strip()
        for old, new in type(fb).E2M:
            ps = ps.replace(old, new)
        ps = re.sub(r"(\S)\u0329", r"ᵊ\1", ps).replace(chr(809), "")
        ps = ps.replace("o^ʊ", "O").replace("ɜːɹ", "ɜɹ").replace("ɜː", "ɜɹ")
        ps = ps.replace("ɪə", "iə").replace("ː", "").replace("o", "ɔ")
        ps = ps.replace("ɾ", "T").replace("ʔ", "t").replace("^", "")
        if ps:
            oov[w] = ps
    print(f"oov: {len(need)} candidates -> {len(oov)} entries")

    letters = {}
    for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        v = golds.get(c)
        if isinstance(v, str):
            letters[c] = v
    data = {
        "version": 1,
        "built_from": {"misaki": _pkg_version("misaki"), "espeakng_loader": _pkg_version("espeakng-loader")},
        "lex": merged,
        "oov": oov,
        "letters": letters,
        "stats": {"lex": len(merged), "oov": len(oov), "sources": src},
    }
    print(f"built in {time.time() - t0:.1f} s")
    return data


def _pkg_version(name: str) -> str:
    try:
        from importlib.metadata import version
        return version(name)
    except Exception:
        return "?"


def dump(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="rebuild and diff against the files on disk")
    a = ap.parse_args()

    data = build()
    raw = dump(data)
    # gzip -9 like the manifest measures it
    gz = gzip.compress(raw, 9)
    sizes = {
        "en_g2p.json": {"bytes": len(raw), "gzip": len(gz)},
        "stats": data["stats"],
        "version": data["version"],
    }
    if a.check:
        old = OUT.read_bytes() if OUT.exists() else b""
        if old != raw:
            print(f"CHECK FAIL: {OUT} is stale ({len(old)} B on disk, {len(raw)} B rebuilt)")
            return 1
        print(f"CHECK OK: {OUT} is up to date ({len(raw)} B, {len(gz)} B gzip)")
        return 0

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(raw)
    SIZES.write_text(json.dumps(sizes, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}  {len(raw)} B  ({len(gz)} B gzip, "
          f"{len(gz) / len(raw):.1%})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
