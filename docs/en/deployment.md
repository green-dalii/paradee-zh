# Deployment guide

How to run the released model, what it costs in memory, and where to look when something fails.
Chinese counterpart: [../zh-CN/deployment.md](../zh-CN/deployment.md). API details: [api.md](api.md).

## 0. `ShuoTTS v3.0.0` (and Legacy `v2.0.0`) Pure-Rust Native Runtime (Recommended for local / edge / embedded)

If you want bilingual Mandarin + English + code-switching TTS **without Python, ONNX Runtime, spaCy, espeak-ng, or GPL**,
use the pure-Rust native runtime in [`native/`](../../native/README.md) (`shuotts` CLI, C ABI `libparadee_ffi` /
`include/paradee.h`, and stdlib-only zero-dependency [`scripts/shuotts.py`](../../scripts/shuotts.py)).
The exact same binary auto-detects both **`ShuoTTS v3.0.0` single-file `P8M2`** and **legacy `v2.0.0` ultra-compact `P8M1`**:

| Item | **★ `ShuoTTS v3.0.0` Single-File `P8M2`** | Legacy `v2.0.0` `P8M1` | Legacy `v1.2.1` Python + ONNX |
|---|---|---|---|
| Architecture | Mainland `g2pO` + `S3-v2 Harmonic-Sharp` 4-step DiT + MIT `Vocos-24kHz` (`28.0M` INT8) | Paradee-8M (`7.885M` INT8) + `PG2P` mmap | Paradee-8M (`7.885M` INT8) + Python G2P |
| Full stack on disk | **31.6 MiB** (`29.94 MiB` `shuotts_v3.0.bin` + `1.65 MiB` CLI, **0 `--g2p` / `jieba`**) | **16.7 MiB** (`8.14 MB` `.p8m` + `7.83 MB` `paradee_g2p.bin` + `1.49 MB` CLI) | 374.7 MiB (`pip install`) / 138.8 MiB runtime |
| Peak RSS | **63.8 MB** single utt (`31.6 MB` footprint) · **146.6 MB** 400-utt batch (`107.4 MB` footprint) | **55.6 MB** longest single utt · **98 MB** 400-utt batch | 567 MB (Mandarin) · 1,570 MB (bilingual) |
| Cold load | **11.6–24.2 ms** (`mmap`) | **15.4 ms** load (`5.8 ms` warm) · **37.7 ms** cold TTFA | 260 ms ORT load + ~2.4 s first call |
| Speed (Apple M1 Pro, 1T) | **39.5× RT** (Accelerate) · **12.4× RT** (pure Rust) | **76.6× RT** (Accelerate) · **50.4× RT** (pure Rust) | 35.3× RT (1T) · 47.0–53.2× RT (2T) |
| Public-400 accuracy | **`zh` 0.99%** (`0.98%` core) · **`en` 0.78%** · **`cs` 2.71%** (`0.921` EN recall) (1 voice `V7c`) | `zh` 1.64% · `en` 0.16% · `cs` 3.36% (`0.899` EN recall) (2 voices) | `zh` 1.36% · `en` 0.16% · `cs` 3.70% (`0.877` EN recall) (2 voices) |
| License | **Apache-2.0 + MIT (Vocos), 0 GPL** | **Apache-2.0, 0 GPL** | Apache-2.0 (`espeak-ng` wheel is GPL-3.0) |

Quick build & run (see [`native/README.md`](../../native/README.md) for C ABI & zero-dependency Python `ShuoTTS`):

```bash
cargo build --manifest-path native/Cargo.toml --release

# ShuoTTS v3.0.0: ONE model file, no --g2p needed
./native/target/release/shuotts --model shuotts_v3.0.bin \
  --voice zh --text "你得做个称职的母亲，帮我 check 一下 latency！" --out out_v3.wav

# Legacy v2.0.0: ultra-compact 8M (P8M1 + PG2P)
./native/target/release/shuotts --model paradee_v12.p8m --g2p paradee_g2p.bin \
  --voice zh --b1 --tolerant --text "这个 PR 我下午再 review 一下。" --out out_v20.wav
```

The sections below cover the **`v1.2.1` Python + ONNX Runtime** deployment path.

## 1. Files you need

| File | Size | Purpose |
|---|---|---|
| `paradee_int8.onnx` | 8,462,409 B (8.46 MB) | inference; weight-only int8 (`size >= 1024`), small norms/biases fp16, tiny `<64` tensors & Hann windows fp32 |
| `config.json` | 2,502 B | voice table, 171-symbol vocabulary, teacher id |
| `paradee_zh.py` | ~40 KB | runtime (single file, `onnxruntime` + `numpy` at import time) |
| `paradee_fp32.onnx` | 34,779,522 B | reference only; do not ship it for production |

The release directory also contains `tokens.txt`, `SHA256SUMS`, `VERSION.txt`, `self_check.py`,
`example.py`, `requirements.txt`, `LICENSE`/`NOTICE`/`THIRD_PARTY_LICENSES.md` and
`samples/`. Verify the downloaded files with:

```bash
python self_check.py --dir .
```

It checks every hash, loads the graph, synthesizes three sentences (Mandarin, in-sentence
code-switching, English), verifies byte-identical repeat calls, and checks that unreadable input
raises `OOVError` instead of silently producing a hole.

## 2. Environment

| Component | Version used for the published numbers | Required |
|---|---|---|
| Python | 3.12.9 | yes — **3.11+ required** (`onnxruntime==1.30.0` has no cp310 wheel); 3.12 is what the published numbers used |
| `onnxruntime` | **1.30.0** | yes — **pin it**: graph optimisation and kernels change both values and RTF |
| `numpy` | 2.5.3 | yes |
| `misaki` | 0.9.4 | yes (Mandarin and English G2P) |
| `pypinyin` / `jieba` | 0.55.0 / 0.42.1 | yes (Mandarin front end) |
| `espeakng-loader` | 0.2.4 | yes (English fallback phonemisation; ships its own espeak-ng library) |
| `spacy` + `en_core_web_sm` | 3.8.16 | English only; the spaCy model must be downloaded separately |
| `torch` | — | **not required**; the default `.[zh,en]` extra does not install it (`en-full` keeps the stack) |
| GPU | — | not needed (pure CPU graph) |

The English front end is **lazy**: a Mandarin-only process does not build it, so it does not pay the
~330 MB. The first English sentence in a session pays 1.5–3.5 s of front-end construction; warm up
with one mixed sentence at startup if that matters.

## 3. Minimal example

```python
import wave
import numpy as np
from paradee_zh import ParadeeZhEn

tts = ParadeeZhEn("paradee_int8.onnx", "config.json")   # threads=1, CPUExecutionProvider

wav = tts("今天天气很好，我们一起去公园散步吧。", voice="zh")     # float32, 24 kHz
wav = tts("这个 PR 我下午再 review 一下。", voice="zh")           # in-sentence code-switching
wav, words = tts.with_timestamps("hello there", voice="en")      # [('hello', 0.25, 0.55), ...]

with wave.open("out.wav", "wb") as f:
    f.setnchannels(1); f.setsampwidth(2); f.setframerate(24000)
    f.writeframes((np.clip(wav, -1, 1) * 32767).astype("<i2").tobytes())
```

**Voice semantics.** `voice` accepts a voice name (`zf_023`, `af_heart`) or a language alias
(`zh`, `en`). The voice decides the language, so **always use the Mandarin voice for
code-switched sentences** — the Mandarin path carries the English fallback, the English path does
not read Chinese.

**Junctions.** A single sentence keeps the teacher's onset and tail silence byte-for-byte. Multi-
sentence and long inputs are joined by trimming only the *inner* edge of each piece and inserting a
fixed pause: 170 ms inside a sentence, 290 ms between sentences. Set `PARADEE_ZH_JOIN=0` (or
`join=False`) for the old behaviour. If you need different pauses, pass
`pause_sentence_ms` / `pause_seam_ms` / `edge_head_keep_ms` / `edge_tail_keep_ms`.

## 4. API in one table

| Call | Input → output | Use it for |
|---|---|---|
| `ParadeeZhEn(onnx, config, threads=1, ...)` | load graph, assert voice order | once at startup |
| `tts(text, voice, speed)` | `float32` waveform, whole input | short text |
| `tts.stream(text, voice, speed)` | generator of `(sentence, waveform)` | long text / first audio fast |
| `tts.synth_phonemes(ps, voice)` | phoneme string → waveform | you already have phonemes |
| `tts.with_timestamps(text, voice)` | `(waveform, [(token, start, end)])` | subtitles / karaoke |
| `tts.phonemize(text, voice)` | text → phoneme string | caching, debugging |
| `normalize_text(text, lang)` | text normalisation (currency, dates, phones, ranges) | same code path as training |
| `tts.last_dropped` | list of drops and reasons (tolerant mode) | product-side accounting |

Full signatures, environment variables and the graph I/O contract: [api.md](api.md).
`speed` scales duration linearly over 0.7–1.3 (±0.4 %) without shifting pitch, but intelligibility
at non-unit speed has not been re-measured — only `speed=1.0` is covered by the evaluation.

## 5. Memory: why 8.46 MB of weights uses ~570 MB

The 8.46 MB is **disk size of the int8 weights**. Peak RSS is dominated by the front end:

| Step | Peak RSS | Delta | What |
|---|---|---|---|
| interpreter + `numpy`/`onnxruntime` | 47 MB | +31 MB | runtime libraries |
| ORT session (int8 graph) | 106 MB | **+59 MB** | weights + ORT arena |
| Mandarin G2P dictionary | 712 MB (pre-lazy English) | **+606 MB** | pypinyin phrase table + jieba + the then-eager English stack (~330 MB) |
| first synthesis | 854 MB | +95 MB | mel/wave buffers + arena growth |

Current measurement after the lazy-English change (v1.2.1): **567 MB for Mandarin-only**, first audio
in ~2.4 s. The English stack is no longer built for Mandarin-only sessions. Further reduction:
`PARADEE_ZH_REDUCED_PINYIN=1` prunes the polyphone table from 411,957 to 22,469 entries
(−195 MB, → ~372 MB); readings inside the training corpus are unchanged, but words outside it fall
back to single-character defaults, so it is opt-in.

Reproduction: `reference/research/runtime-slimming-acceptance.md` and
`reference/research/runtime-join-tolerance.md` (internal, Chinese).

## 6. Error handling

| Symptom | Cause | Fix |
|---|---|---|
| `OOVError` (nothing is read) | strict mode and the input contains characters with no phonemes: URLs, emoji, rare CJK, Korean, zero-width characters | clean the input; or enable tolerant mode (`PARADEE_ZH_TOLERANT=1`), which drops the characters and records them in `tts.last_dropped`; strict is the default by design |
| `spacy` error E050 | the spaCy model was installed outside the venv | install `en_core_web_sm` into the active environment |
| `huggingface_hub` FileMetadataError | a mirror endpoint is configured in the environment | `export HF_HUB_OFFLINE=1` |
| `import espeakng_loader` fails | missing bundled library | install the `espeakng-loader` wheel; do not install a system espeak-ng |
| long text sounds rushed or loses words | once a sentence exceeds ~510 phonemes the graph path hard-cuts | use `stream()` or split on punctuation; training distribution is ≤250 phonemes |

## 7. Self-checks

```bash
python self_check.py --dir .                    # release package: hashes, load, synthesis, determinism, OOV
python -m pytest -q                             # repository: contract tests
python scripts/paradee_zh.py --selftest          # repository: front-end checks, no model needed
```

## 8. Contracts and known limits

1. **Determinism.** Same graph + same `threads` + same `PARADEE_ZH_NOISE_SEED` + same ONNX Runtime
   version ⇒ byte-identical audio. Changing threads changes the last bits (~1e-3 RMS, inaudible);
   changing the seed changes the waveform audibly.
2. **Timestamps.** English is word-level (misaki tokens). Mandarin is approximated: each character
   gets a share of the chunk proportional to its phoneme count, and the first timestamp is ~90 ms
   early. Do not advertise it as forced alignment.
3. **Silence.** Single sentence: onset/tail are the teacher's and are not trimmed. Multi-sentence:
   inner junctions are trimmed as described in §3. Anything that estimates word counts from total
   duration must account for the `JOIN` switch.
4. **Do not use UTMOS to judge silence/junction changes.** On this stack UTMOS is monotone in
   silence duration (r = +0.977), so it rewards dead air; use physical gap length and a listener
   panel instead.
5. **`speed ≠ 1` has no CER check** (training covers 1.0 only).
6. **Hard limit:** ≤510 phonemes per chunk (hard cut), ≤250 recommended.
7. **GPL note:** the English front end depends on espeak-ng through `espeakng-loader` /
   `phonemizer-fork` (GPL-3.0 family), installed by the user via pip and not bundled with the weights.
   Read [THIRD_PARTY_LICENSES.md](../../THIRD_PARTY_LICENSES.md) before redistributing a bundled
   application.
