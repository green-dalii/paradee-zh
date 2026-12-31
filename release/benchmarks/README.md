# Public benchmark (fixed sentence set + horizontal table)

This directory is the **frozen, public, reproducible** answer to two questions a new user asks
first: *how good is this model* and *why not Kokoro-82M or Piper*.

The artifacts are:

| file | what it is |
|---|---|
| `eval_set.jsonl` | **400 sentences** (200 zh / 100 en / 100 cs), original text, Apache-2.0 |
| `eval_set.meta.json` | counts, sha256, phoneme-length stats, the runtime used to validate it |
| `unreadable_probe.jsonl` | **4 sentences** that strict mode refuses on purpose (URL / e-mail / `_` token / `#id`) |
| `BENCHMARKS.md` + `table.json` | the rendered table for one release (see below) |
| `results/<system>.jsonl` | **per-utterance scores**: id, category, ASR hypothesis, CER/WER/MOS — every published number is traceable to one sentence, without shipping audio |

## License and provenance

- Sentences are **authored for this release**. They are not sampled from the training corpus, from
  Wikipedia, or from any website, so the file carries no third-party text and no CC BY-SA
  obligation. The set is released under **Apache-2.0** (same as the code).
- There is **no separate dataset repository**. The set is 53 KB of JSONL; a second repo would add a
  second version to keep in sync and no reproducibility. The git tag of this repository *is* the
  set version, and `eval_set.meta.json` pins its sha256.

## Schema

One JSON object per line, four required keys and nothing else:

```json
{"id": "zh-001", "lang": "zh", "category": "news", "text": "…"}
```

- `id` — `{lang}-NNN`, unique across the file.
- `lang` — `zh`, `en`, or `cs` (code-switched: a Mandarin sentence carrying English terms).
- `category` — the stratum; see the table below.
- `text` — **the text as written**, digits and symbols included. It is *not* pre-normalised: every
  system must run its own front end on it, which is the point.

## Coverage

| lang | categories (n) |
|---|---|
| zh (200) | news 40, number 32, dialogue 30, proper 21, polyphone 21, long 21, tolerant 12, short 12, erhua 11 |
| en (100) | decl 30, question 20, list 15, quote 15, long 10, number_spelled 10 |
| cs (100) | cs1 40, cs2 28, cs3 22, cs_term 10 |

Design rules that matter when reading the numbers:

- **en contains no Arabic digits.** English number verbalisation is system-specific; keeping digits
  out of the English rows keeps the reference text exactly what should be heard.
- **zh/cs do contain digits, currency, percentages, ranges, times, dates** — that is deliberate.
  The scoring reference is **the text the front end actually reads**:
  `ref_norm = cn2an.transform(normalize_text(text, "zh"), "an2cn")` for zh/cs, and the text
  unchanged for en (AGENTS.md #12; `harness.add_refs` keeps the intermediate `ref_spoken` so the
  rewrite is auditable). Measured why both steps are needed (2026-12-01): with `cn2an` alone,
  `12,500元` → "十二,五百", `14:05` → "十四:五", `2026-08-14` → "二千零二十六负八负十四" — a
  reference that is wrong for the rows it is supposed to score.
- **Front-end asymmetry, stated on purpose.** Upstream Kokoro's pip pipeline does **not** normalise
  digit formats, so it reads `12,500元` the way the broken reference above would; our runtime does
  normalise, and reads it "一万二千五百元". The table measures each system *as a user runs it*, on
  text *as written*, so the `number` rows count against Kokoro. A Kokoro user can add their own
  normaliser; that is a front-end work item, not a model difference. The per-category table (see
  `BENCHMARKS.md`) shows exactly which rows move.
- **`polyphone`** rows put at least one of 为/行/长/重/还/差/了/得/地/着 in a context that decides
  its reading; **`erhua`** rows contain 儿化 forms; **`long`** rows are 30–48 characters (zh) or 8–30 words (en).
- **`tolerant`** rows carry real-world formatting (`℃`, `×`, `≈`, `±`, `～`, full-width brackets,
  thousand separators). All 400 rows are readable by the delivery runtime in **strict** mode —
  phoneme length min 11 / p50 68 / p95 126 / **max 157** (no chunking, no 510-phoneme truncation).
- **`unreadable_probe.jsonl`** is a *policy* probe, not quality rows: strict mode raises `OOVError`
  on them instead of silently dropping the unreadable span. Tolerant mode (`PARADEE_ZH_TOLERANT=1`)
  drops it and records the drop in `tts.last_dropped`.

## How the table is produced

Six system arms (`v2_native` pure-Rust `v2.0.0`, `ours` `v1.2.1` int8 ONNX, Kokoro-82M, Piper, MeloTTS,
PrimeTTS v2.1), one machine, one process per system, the instruments this repo already uses for its
own gates (`asr_zh_cer.py`, `asr_en_wer.py`, `whisper_cs.py`, `utmos_score.py`).

```bash
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
SET=release/benchmarks/eval_set.jsonl
OUT=out/bench/$(date +%Y%m%d)

# 0) v2_native — v2.0.0 pure-Rust native runtime (1 thread, .p8m + PG2P mmap, 0 Python/ORT)
./native/target/release/paradee-cli --model paradee_v12.p8m --g2p paradee_g2p.bin \
  --synth-jsonl reqs.jsonl --out-dir $OUT/v2_native/wav

# 1) ours — the v1.2.1 int8 ONNX artifact through Python runtime (join ON, 2 threads)
$PY scripts/public_bench.py synth --system ours --set $SET --out $OUT/ours --threads 2

# 2) Kokoro-82M upstream via the pip package (zh = v1.1-zh, en = v1.0),
#    with the SAME zh front end (misaki ZHG2P v1.1 + spacy en_callable) so that the
#    code-switching rows measure the model, not a missing en_callable
$PY scripts/public_bench.py synth --system kokoro82m --set $SET --out $OUT/kokoro82m

# 3) Piper (needs a venv with `piper-tts`; see below), zh + en voices, cs not supported
$PIPER_ENV/bin/python scripts/public_bench.py synth --system piper --set $SET \
  --out $OUT/piper \
  --piper-zh $PIPER_VOICES/zh_CN-huayan-medium.onnx \
  --piper-en $PIPER_VOICES/en_US-lessac-medium.onnx

# 4) MeloTTS (needs its own venv with torch; see below), CN + EN checkpoints
$MELO_ENV/bin/python scripts/public_bench.py synth --system melotts --set $SET --out $OUT/melotts

# 5) PrimeTTS v2.1 (needs its own venv; see below), zh-TW + en + code-mix, ONNX CPU
$PRIME_ENV/bin/python scripts/public_bench.py synth --system primetts21 --set $SET \
  --out $OUT/primetts21

# 6) measure the four size columns, then score everything and render the table
$PY scripts/bench_size.py
$PY scripts/public_bench.py report --dir $OUT --out $OUT --systems ours,kokoro82m,piper,melotts,primetts21
```

Piper needs two voices from `rhasspy/piper-voices` (`zh_CN-huayan-medium`, 63.2 MB;
`en_US-lessac-medium`, 63.2 MB) and the shared manifest step needs `cn2an` in that venv:

```bash
export PIPER_ENV=$HOME/.cache/paradee-bench/piper     # outside the repo on purpose
export PIPER_VOICES=$PIPER_ENV/voices
uv venv --python 3.11 "$PIPER_ENV"
uv pip install --python "$PIPER_ENV/bin/python" piper-tts cn2an
mkdir -p "$PIPER_VOICES" && cd "$PIPER_VOICES"
BASE=https://huggingface.co/rhasspy/piper-voices/resolve/main
for v in zh/zh_CN/huayan/medium/zh_CN-huayan-medium \
         en/en_US/lessac/medium/en_US-lessac-medium; do
  curl -sL -O "$BASE/$v.onnx" && curl -sL -O "$BASE/$v.onnx.json"
done
```

`piper-tts` 1.8 does not publish wheels for every Python; 3.11 is known to work. `cn2an` is needed
only because the shared manifest step writes `ref_norm` (AGENTS.md #12) — it is not used by Piper.

MeloTTS needs its own Python 3.10 venv (its stack predates 3.11), `setuptools<81` for
`librosa==0.9.1`'s `pkg_resources`, the `unidic` dictionary, and both language checkpoints:

```bash
export MELO_ENV=$HOME/.cache/paradee-bench/melotts
uv venv --python 3.10 "$MELO_ENV/venv"
V=$MELO_ENV/venv/bin/python
uv pip install --python $V "numpy<2" "torch==2.2.2" "torchaudio==2.2.2" "setuptools<81"
uv pip install --python $V txtsplit cached_path "transformers==4.27.4" "num2words==0.5.12" \
  unidic_lite==1.0.8 unidic==1.1.0 mecab-python3==1.0.9 pykakasi==2.2.1 fugashi g2p_en==2.1.0 \
  anyascii jamo "gruut[de,es,fr]==2.2.3" g2pkk "librosa==0.9.1" pydub eng_to_ipa "inflect==7.0.0" \
  unidecode "pypinyin==0.50.0" "cn2an==0.5.22" "jieba==0.42.1" langid tqdm loguru onnxruntime
uv pip install --python $V --no-deps "git+https://github.com/myshell-ai/MeloTTS.git"
$V -m unidic download                      # 526 MB dictionary the JA module imports at load time
hf download myshell-ai/MeloTTS-Chinese checkpoint.pth config.json
hf download myshell-ai/MeloTTS-English-v3 checkpoint.pth config.json
```

PrimeTTS needs `onnxruntime`, `g2pw` (which imports torch), `g2p_en`, `cn2an`, `inflect`, and
NLTK's `cmudict` / tagger data. Its g2pw model is ~600 MB and lands **in the current working
directory** by default; the adapter points it at the cache instead:

```bash
export PRIME_ENV=$HOME/.cache/paradee-bench/primetts
uv venv --python 3.12 "$PRIME_ENV/venv"
uv pip install --python "$PRIME_ENV/venv/bin/python" numpy soundfile onnxruntime cn2an inflect \
  g2pw g2p_en torch
hf download Luigi/PrimeTTS v21_mbistft_16k/primetts_v21_3voice.onnx v21_mbistft_16k/meta.json \
  --include "scripts/*"
# NLTK data (cmudict, averaged_perceptron_tagger_eng) is fetched from
# raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages into
# ~/.cache/paradee-bench/nltk_data; NLTK's own downloader is blocked in this sandbox (SSRF guard).
```

Both adapters record their exact version in `stats.json`; `frontend` and `checkpoints` are printed
in the "what exactly ran" table in `BENCHMARKS.md`.

### Size columns (four, measured the same way for every row)

`BENCHMARKS.md` prints `params | weights | runtime | install`:

| column | meaning |
|---|---|
| params | weight tensors; MoE systems also note active parameters |
| weights | the model files on disk |
| **runtime** | weights + required front-end data (dictionaries, speaker embeddings) + inference engine library — the files that must exist on the device to synthesise one sentence |
| **install** | a fresh venv with the system's documented install, plus the model files |

`scripts/bench_size.py` measures them and writes `release/benchmarks/sizes.json`
(`--check` re-measures and fails on drift). **Our `8.46 MB` is the weights column**: the shipped
runtime adds ONNX Runtime and the G2P data (**138.8 MiB**), and a fresh `.[zh,en]` install is
**374.7 MiB** (Mandarin-only: **203 MB**). Until 2026-12-01 that install was 908 MiB because
`misaki[en]` pulled torch (566 MiB) through `spacy-curated-transformers`; the runtime never
imports it, and 24 sentences (zh/en/cs) are byte-identical without it, so the default extra no
longer installs torch (`pip install -e ".[zh,en-full]"` restores the heavy stack). Quote the
column you mean.

### How to read the Mandarin numbers

`BENCHMARKS.md` splits the Mandarin rows into **core text** and **number + tolerant**:

- **core text** = ordinary sentences (news, dialogue, proper nouns, polyphones, erhua, long, short).
  This is the honest model-vs-model comparison.
- **number + tolerant** = rows that exercise the *front end*: digit formats (`12,500`, `14:05`,
  `2026-08-14`, `10%-20%`), currency, `℃`, `×`, `≈`, `±`, full-width punctuation. A system whose
  runtime normalises those patterns wins here even if its acoustic model is weaker. That is a real
  product difference — but it is not "the model sounds better", so it must not be mixed into one
  aggregate without a label.

Both numbers are published. The aggregate is what a user experiences; the split is what the
aggregate means.

### Measurement contract

- **RTF** = wall synth time / audio duration over the batch, **model load excluded** and reported
  separately. It is only meaningful on an **idle** machine; `stats.json` records `load_avg_1m` and
  `BENCHMARKS.md` prints it, so a reader can judge. **The published table was rendered at load
  4.7–7.2 on a 10-core M1 Pro** (a shared machine, not idle), so its RTF column is a conservative
  floor and comparable only *within* one table. The idle acceptance reading for this artifact is
  37.3× / 54.5× at 1 / 2 threads (`baseline/v1.2.1_manifest.json`).
- **Peak RSS** = `ru_maxrss` at process exit, one system per process.
- **The `en WER` column is corpus WER** = `sum(edits) / sum(ref words)`. It is not the plain
  mean of the per-utterance WERs in `results/*.jsonl`, and the two can differ in either direction
  once a row has few reference words (measured: ours 0.16 % corpus vs 0.15 % mean, Kokoro
  0.08 % vs 0.10 %). `results/*.jsonl` carries `ref_words` and `edits` per English row, so the
  corpus number is recomputable.
- **UTMOS is relative only**, and on this stack it is **monotone in silence duration**
  (r = +0.977, four-point sweep in `baseline/v1.2.1_manifest.json`). It ranks nothing between
  systems. It is in the table because people look for it, not because it decides anything.
- **`n/a` is a value.** Piper has no code-switched zh+en voice; its `cs` row is `n/a` by
  construction. A missing wav is reported as an error count, never as 0 CER and never as PASS.

## What this table does not say

- It is **not a MOS panel**. No listener study exists; the model card says so explicitly (P1-6).
- One machine (Apple M1 Pro), CPU only. No x86, phone, or browser row.
- The `zh` rows are Mandarin text read by a Mandarin voice; `cs` rows are Mandarin sentences with
  English terms. English-only rows use the English voice.
- Numbers are comparable **across rows of one table only**. Re-running on another machine or another
  ORT version changes RTF; the CER/WER rows stay comparable because they are instrument-bound.

## Fair Benchmark Protocol v2 (Mandatory for `v3.2.0+`)

Historical tables for `v1.x–v3.1.0` (`table.json`, `BENCHMARKS.md`, `results/*.jsonl`) remain **frozen** for reproducibility. Starting with **`v3.2.0+`**, every benchmark run MUST be scored with **`scripts/fair_eval.py`** (Fair Benchmark Protocol v2, tracked under closed Issue `#4` and guarded in CI by `tests/test_fair_eval.py`):

- **Strict symmetry**: every canonicalization step (`canon_zh`, `canon_cs`, `canon_en_words`) is applied identically to **both** `ref_norm` and `hyp`.
- **Eliminates reference-format & ASR-script bias**:
  - Valid Mandarin spoken synonyms are treated equivalently (`14:05` `十四点零五分` ↔ `十四点五分`, `18:40` `十八点四十` ↔ `十八点四十分`, `1200` `一千两百` ↔ `一千二百`, `2.4×1.2` `乘` ↔ `乘以`, `≈30` `约等于` ↔ `约`, `-5℃` `零下五度` ↔ `负五摄氏度`, `8月14日/号`, `1/4` ↔ `四分之一`).
  - Symmetric Traditional→Simplified (`OpenCC t2s`) and Arabic-numeral ↔ spoken-word normalization removes random Whisper digit drift (`3`/`260`/`8.2`/`9.30`/`10`) across all arms.
- **Anti-inflation guards**: dropped minus signs, digit-magnitude hallucinations, spurious leading fillers, and Chinese homophone confusions remain **strictly penalized**.
- **Verify**: `python scripts/fair_eval.py --selftest` and `python scripts/fair_eval.py --bench-dir release/benchmarks`.
