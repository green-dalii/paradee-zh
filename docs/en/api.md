# API reference

`paradee_zh` is a single module (`scripts/paradee_zh.py`, installed as the `paradee_zh` package
module). It is pure onnxruntime at inference time; the Mandarin and English front ends are
imported lazily, so a process that only calls `synth_phonemes()` never loads torch or spaCy.

```python
from paradee_zh import ParadeeZhEn, OOVError, normalize_text, split_sentences
```

## `ParadeeZhEn(model_path, config_path, threads=1, provider="CPUExecutionProvider", join=None, tolerant=None, edge_head_keep_ms=None, edge_tail_keep_ms=None, pause_seam_ms=None, pause_sentence_ms=None)`

Loads the ONNX graph and the config. Nothing else is built until it is needed.

| argument | meaning |
|---|---|
| `model_path` | `paradee_int8.onnx` (or the fp32 file — same graph shape) |
| `config_path` | `config.json` from the same release directory |
| `threads` | onnxruntime intra-op threads. 1 thread already passes the 25× RTF gate |
| `provider` | execution provider name, e.g. `"CoreMLExecutionProvider"` (CPU is the tested path) |
| `join` | `None` = default on. Trim dead air at inner junctions (see [Semantics](#silence-and-join)) |
| `tolerant` | `None` = default off. `True` drops unreadable text instead of raising `OOVError` |
| `edge_*`, `pause_*` | tune the join, in milliseconds. Defaults: head 50, tail 120, seam 0, sentence 120 |

Attributes: `vocab` (178 slots / 171 symbols), `voices` (style-row order), `languages`
(voice → language tag), `sample_rate` (24000), `join`, `tolerant`, `last_dropped`.

## Methods

| method | returns | notes |
|---|---|---|
| `tts(text, voice=None, speed=1.0)` | `np.float32`, 1-D | full utterance, joined |
| `tts.stream(text, voice=None, speed=1.0)` | iterator of `(sentence, np.float32)` | first audio in ~100–200 ms; concatenation equals `tts(text)` byte for byte |
| `tts.phonemize(text, voice)` | `(phonemes: str, tokens)` | raises `OOVError` in strict mode; `tokens` is `None` for Mandarin, `MToken` list for English |
| `tts.synth_phonemes(ps, voice=None, speed=1.0)` | `np.float32` | phoneme string in, audio out; no G2P, no front-end memory |
| `tts.with_timestamps(text, voice=None, speed=1.0)` | `(wav, [(text, start_s, end_s)])` | **English is word-level; Mandarin is per-character approximate** (see below) |
| `tts.resolve_voice(voice)` | voice name | accepts a voice name or `"zh"`/`"cs"`/`"en"`; unknown names raise |
| `tts.voice_lang(voice)` | `"zh"` / `"en-us"` / `"en-gb"` | language tag of a voice row (from `config.json` `languages`) |
| `tts.assert_vocab(ps)` | `None` | raises `OOVError` if any phoneme is outside the vocab |
| `ParadeeZhEn.phonemize_only(config_path)` | instance without a session | for G2P parity checks; synthesis methods are unusable by design |

Module-level: `split_sentences(text)` (splits on CJK terminators and on `.` only when the next
character is not alphanumeric, so `3.5%`, `v1.2.3`, `.env` survive), `normalize_text(text, lang)`
(number/currency/date/time rewrites; **pass the language** — every rule emits Mandarin characters,
so applying it to English corrupts it), and the constants `SAMPLE_RATE=24000`,
`MAX_PHONEMES=510`, `FRAME_HOP=600`.

## Error contract

- **`OOVError`** (a subclass of `AssertionError`) means the input contains something the phoneme
  vocabulary cannot express: a URL, an emoji, a rare Han character, Korean text, a zero-width
  space. Strict mode refuses the whole request **on purpose** — a silently dropped English word
  inside a Chinese sentence is the failure mode this project was built to avoid.
- `tolerant=True` (or `PARADEE_ZH_TOLERANT=1`) never raises for such input. It drops the
  unreadable span, records it in `tts.last_dropped` (`{"char", "reason", ...}` entries), and
  emits a `warnings.warn`. It does not promise the sentence still means the same thing.
- An unknown `voice` raises `ValueError`. It never falls back to row 0.

## Graph contract (if you bypass this module)

| input | dtype | shape | meaning |
|---|---|---|---|
| `input_ids` | int64 | `[1, tokens]` | phoneme ids, ≤510 per call |
| `speed` | float32 | `[1]` | 1.0 = normal |
| `voice` | int64 | `[1]` | style row index |
| `noise` | float32 | `[1, noise_len]` | deterministic excitation seed; see below |

| output | dtype | shape | meaning |
|---|---|---|---|
| `waveform` | float32 | `[1, samples]` | 24 kHz mono |
| `durations` | float32 | `[1, tokens]` | token durations in 40 fps frames; `sum(durations) * 600 == samples` |

`noise_len = ceil(4.0 * tokens / max(speed, 0.25)) + 32` frames of 600 samples. The runtime derives
it from `(PARADEE_ZH_NOISE_SEED, crc32(phonemes), voice_row, round(speed*1000))`, which is why the
same request is reproducible. The graph tiles the buffer if a longer utterance needs more than the
rule allows, so a hand-written client cannot break it by under-filling.

## Environment variables

`NOISE_SEED` / `JOIN` / `TOLERANT` are read when the module is imported, so set them **before** `import paradee_zh`. `EN_BACKEND`, `REDUCED_PINYIN`, `READING_REV` and `B1` are read on first use (first G2P build), so setting them before the first synthesis is enough.

| variable | default | effect |
|---|---|---|
| `PARADEE_ZH_NOISE_SEED` | `20261115` | part of the determinism contract. Changing it changes every waveform (audibly) |
| `PARADEE_ZH_JOIN` | `1` | trim inner dead air. `0` restores v1.2 byte-identical output |
| `PARADEE_ZH_TOLERANT` | `0` | strict / tolerant front end |
| `PARADEE_ZH_EN_BACKEND` | `spacy` | English G2P backend; `espeak` avoids importing torch but may change weak-form words |
| `PARADEE_ZH_REDUCED_PINYIN` | `0` | swap the 411,957-entry polyphone table for a 22,469-entry corpus subset (−195 MB). Out-of-corpus polyphones then fall back to single-character defaults |
| `PARADEE_ZH_READING_REV` | `0` | R8 reading-revision layer (usable alone: fixes single-character `为`) |
| `PARADEE_B1` | `0` | B1 layer; requires `PARADEE_ZH_READING_REV=1` as well (the B1 branch is not entered otherwise) |

The two reading layers are **off by default** and must be enabled together: training-time and
deployment-time G2P have to be the same source, or the G4 parity gate fails by design.

## Determinism, threads, concurrency

- Same graph + same `threads` + same seed + same onnxruntime version ⇒ **byte-identical** audio.
- Changing `threads` changes the waveform slightly: `threads=1` vs `4` differs by `9.4e-5` (0.001×
  RMS) — inaudible, but do not mix thread counts inside one A/B.
- **One instance is not thread-safe for concurrent synthesis.** `join` keeps a per-request
  `_peak_seen` reference level, and `phonemize` caches front-end objects. Use one instance per
  worker, or serialize calls.

## Silence and join

v1.2.1 trims only the **inner** edges of multi-sentence or multi-chunk input: the first piece's
head and the last piece's tail are untouched, so a single-sentence request is byte-identical to
v1.2. The audible result is a fixed 170 ms junction inside a sentence and 290 ms between
sentences, instead of the teacher's 0.76–0.94 s. It only cuts a region whose loudest 10 ms frame is below
**−40 dB relative to the loudest piece of the same request** (not an absolute dBFS floor), and it
never touches the first piece's head or the last piece's tail. Set `join=False` (or `PARADEE_ZH_JOIN=0`) to get the old behaviour.

## Timestamps

`with_timestamps` returns word times for English (from `misaki` tokens) and **approximate
per-character times for Mandarin** — the Mandarin front end returns no per-word tokens, so the
times are the character's share of the phoneme count. Two consequences: the first Mandarin
timestamp can lead the actual onset by ~90 ms, and Mandarin times are not a forced alignment.
Do not sell them as word-level for Chinese.
