# browser_g2p — the Chinese G2P of this project, ported to plain JavaScript

**Status: shipped in the browser demo (2026-12-01, decision #22).** `demo/` imports `g2p.mjs`
lazily on the first arbitrary-text click and fetches the six data files; the preset buttons keep
using Python-computed phonemes. The 6.43 MB gzip dictionary is the whole cost, and the English
stub (`<EN:…>`) is refused by the page instead of being read wrong. This directory remains the
place where the claim "a JS port reproduces the Python phonemes character for character" is
**testable** — `check_parity.py` is the public gate. Numbers and the decision record are in
[reference/research/browser-g2p-port.md](../../reference/research/browser-g2p-port.md).

## What it does

`g2p.mjs` takes Chinese text and returns the same phoneme string the delivery runtime
(`scripts/paradee_zh.py` → `misaki.zh.ZHG2P(version="1.1")`) produces. It is a line-by-line port
of the whole chain:

```text
normalize_text(text, "zh")      numbers, currency, dates, times, ranges   (runtime layer)
cn2an.transform(text, "an2cn")  digits -> Han characters
ZHG2P.map_punctuation           CJK punctuation -> ASCII
en/zh split                     Latin runs are stubbed: <EN:…>  (out of scope, see below)
ZHFrontend                      jieba.posseg.lcut (DAG + POS HMM + finalseg)
                                tone_sandhi (pre_merge + 3rd-tone / 不 / 一 / neutral)
                                pypinyin lazy_pinyin + large_pinyin phrase table
                                erhua merge, ZH_MAP -> Zhuyin + tone digits
```

No npm dependencies, no network, no `eval`. Data files live in `./data` and are generated from
the very packages the runtime imports.

## Why the data tables, and what they cost

The tables *are* the front end — the algorithm is a few hundred lines, the dictionaries are the
weight. Gzipped, as a browser would download them:

| file | content | gzip |
|---|---|---|
| `pinyin_phrases.json` | pypinyin phrase table, 411,967 entries | 3.21 MB |
| `jieba_dict.json` | jieba dictionary, 349,045 words + POS tags | 1.99 MB |
| `posseg_model.json` | jieba POS HMM | 0.78 MB |
| `finalseg_model.json` | jieba character HMM | 0.26 MB |
| `pinyin_chars.json` | single-character pinyin (41,923) | 0.18 MB |
| `py_numeric.json` | `str.isnumeric()` code points (derived) | 0.001 MB |
| **total (one bundle)** | | **6.43 MB** |

Brotli q11 (what a server actually serves) is **4.71 MB** for the whole bundle. Swapping the phrase
table for the corpus-derived subset (`pinyin_pruned.json`, 22,469 entries) gives **3.38 MB gzip /
2.66 MB brotli**, at the price of a measured **0.117 %** of phoneme characters differing on
out-of-corpus text. That is a silent misreading, so it must be a recorded decision, not a default.

> A build ships **either** the full table **or** the pruned one, so do not add the two rows above.
> `data/sizes.json` reports both bundles (`total_shipped_full`, `total_pruned`); its `total` field
> sums every file on disk and therefore double-counts the phrase table.

## Reproduce

```bash
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python      # any env with the zh extras works

$PY scripts/browser_g2p/build_data.py            # export data/ from installed packages (~35 s)
$PY scripts/browser_g2p/check_parity.py          # gate: exit 0 only on exact parity
# rows=198  exact_match=198  mismatch=0
# PARITY PASS (character-for-character)
```

`check_parity.py` runs on `release/benchmarks/eval_set.jsonl` — 198 Mandarin rows with no Latin
letters. Those sentences were authored **after** this port and never used to tune it, so passing
is evidence rather than a fit. Add `--set your.jsonl` to check your own text.

The full measurement (16,589 sentences: corpus + goldens + input battery + out-of-corpus docs)
needs the un-shipped training corpus; its runner is `.tmp/bench/browser_g2p/parity.py` on the
development machine and its numbers are quoted in the research doc.

## Known gaps (stated, not hidden)

1. **English is not ported.** Latin runs are stubbed. misaki.en needs spaCy, which has no JS
   equivalent; a browser build would read English words with a different G2P, so code-switching
   would not be character-identical. The Python runtime remains the only path with exact
   code-switch parity.
2. **Memory.** Loading the tables costs ~404 MB in Node (~625 MB after 16.6k sentences) because
   the phrase table is a JS `Map`. A product port would move to a typed-array trie; that work has
   not been done.
3. **Reading layers (B1 / R8)** are off by default in the delivery runtime and are not ported. If
   either switch is enabled, this module must be updated in the same change.
4. **Unicode details.** Python `\d` is Unicode decimal digits, JS `\d` is ASCII; the port handles
   the cases the corpus hits but does not replace `\d` with `[\p{Nd}]` everywhere. Astral-plane
   characters (e.g. 𠮷) work, but a couple of two-character look-behinds still index UTF-16 units.

## Data licensing

The tables are derived from pypinyin / pypinyin-dict (MIT), jieba (MIT) and misaki (Apache-2.0),
installed by the user rather than vendored here (the `data/` directory is git-ignored and
regenerated by `build_data.py`). If you *ship* these tables inside a browser bundle, carry the
upstream notices — the same rule as [THIRD_PARTY_LICENSES.md](../../THIRD_PARTY_LICENSES.md).
