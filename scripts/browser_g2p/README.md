# browser_g2p — this project's G2P, ported to plain JavaScript

**Status: shipped in the browser demo (2026-12-01, decision #22; English added the same day).**
`demo/` imports `g2p.mjs` (Chinese) and `en_g2p.mjs` (English) lazily, and fetches only the tables
the typed text needs; the preset buttons keep using Python-computed phonemes. This directory is
where the two claims are **testable**:

* **Chinese is character-for-character** — `check_parity.py` (public 198-row gate) and the
  full 16,589-sentence bench. Latin runs are stubbed `<EN:…>` in this module.
* **English is a measured approximation** — `check_en_parity.py` (n=300 default sample):
  **99.66 % character accuracy overall**, 99.51 % on English rows, 99.96 % on code-switched rows,
  86.24 % of rows character-identical. spaCy's neural tokenizer/tagger have no JS equivalent, so
  those are rule-based; everything else (`Lexicon`, stress, stems, numbers, acronym spelling) is a
  line-by-line port.

Numbers, decisions and the rejected alternative (espeak-ng wasm: GPL + worse phonemes) are in
[reference/research/browser-g2p-port.md](../../reference/research/browser-g2p-port.md).

## What it does

`g2p.mjs` takes Chinese text and returns the same phoneme string the delivery runtime
(`scripts/paradee_zh.py` → `misaki.zh.ZHG2P(version="1.1")`) produces. It is a line-by-line port
of the whole chain:

```text
normalize_text(text, "zh")      numbers, currency, dates, times, ranges   (runtime layer)
cn2an.transform(text, "an2cn")  digits -> Han characters
ZHG2P.map_punctuation           CJK punctuation -> ASCII
en/zh split                     Latin runs are stubbed: <EN:…>  (the page swaps in en_g2p.mjs)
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

## English: `en_g2p.mjs`

misaki's English front end (`misaki.en.G2P`) is a different beast: a lexicon of ~180k words, a
neural tokenizer and a neural POS tagger, an espeak fallback, and number/currency handling on top.
The port keeps everything that is data or rules and replaces the two neural pieces:

| part | how it is handled | fidelity |
|---|---|---|
| `Lexicon` (lookup, special cases, -s/-ed/-ing, `get_NNP` acronym spelling, `get_number`) | line-by-line port over a shipped table | exact for every word in the table |
| `apply_stress`, `merge_tokens`, `retokenize`, `resolve_tokens`, `ɾ→T`, `ʔ→t` | line-by-line port | exact |
| `num2words` cardinal / ordinal / year / float | ported (the subset `get_number` uses), reference-tested | exact |
| espeak fallback | **precomputed at build time** into the table (135,993 entries); `build_en_data.py` runs the same `EspeakFallback` | exact |
| spaCy tokenizer | rule tokenizer (contractions, initials, ordinals, numbers, `hit.311`, hyphens, quotes) | measured below |
| spaCy POS tagger | rule tagger (closed-class sets, suffixes, a few context rules) | measured below |

Data (`data/en_g2p.json`, git-ignored, built by `build_en_data.py`):

| part | entries | note |
|---|---|---|
| `lex` | 178,815 | misaki `us_gold` + `us_silver`, un-grown (the port rebuilds `grow_dictionary()` at load) |
| `oov` | 135,993 | words the lexicon misses, phonemized once by `EspeakFallback` at build time |
| `letters` | 26 | for spelling unknown acronyms, from misaki's gold entries |
| **size** | **9,680,040 B → 2,575,693 B gzip** | loaded only when the text contains Latin letters |

Where the residual 0.5 % comes from (n=300: 465 rows, en 99.51 % / mix 99.96 % character accuracy):
homographs whose reading depends on the tag (`close`, `consist`, `record`) and weak forms of
function words (`that` as DT vs IN, `the` before a vowel). Those are the tagger, not the port.
Words outside the table are spelled from letters and recorded in `engine.stats.miss` — the demo
surfaces that count instead of silently dropping the word.

## Reproduce

```bash
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python      # any env with the zh extras works

$PY scripts/browser_g2p/build_data.py            # export the Chinese tables (~35 s)
$PY scripts/browser_g2p/check_parity.py          # gate: exit 0 only on exact parity
# rows=198  exact_match=198  mismatch=0
# PARITY PASS (character-for-character)

$PY scripts/browser_g2p/build_en_data.py         # export the English table (~5 s)
$PY scripts/browser_g2p/check_en_parity.py --n 300   # gate: exit 0 only above the thresholds
# rows=465  exact=401 (86.24%)  char_accuracy=99.6569%
#   en  : exact=80.13%  char_accuracy=99.5077%
#   mix : exact=98.69%  char_accuracy=99.9613%
# PARITY PASS
```

`check_parity.py` runs on `release/benchmarks/eval_set.jsonl` — 198 Mandarin rows with no Latin
letters. Those sentences were authored **after** this port and never used to tune it, so passing
is evidence rather than a fit. Add `--set your.jsonl` to check your own text.

The full measurement (16,589 sentences: corpus + goldens + input battery + out-of-corpus docs)
needs the un-shipped training corpus; its runner is `.tmp/bench/browser_g2p/parity.py` on the
development machine and its numbers are quoted in the research doc.

## Known gaps (stated, not hidden)

1. **English is approximate, not exact.** `en_g2p.mjs` reproduces the Python phonemes for
   99.5 % of characters on our corpus; the gap is the rule tokenizer/tagger standing in for
   spaCy's neural ones. Character-for-character code-switch parity still requires the Python
   runtime (`scripts/paradee_zh.py`).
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
