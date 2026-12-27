# Quickstart — from clone to audio in five minutes

This page takes you from a fresh machine to a WAV file. It assumes Linux or macOS, and **no GPU**.

> **Want zero Python / zero ONNX Runtime / zero external dictionaries?**
> Jump to the pure-Rust native runtime in [`native/README.md`](../../native/README.md) (`shuotts` CLI, C ABI, and stdlib-only `scripts/shuotts.py`):
> - **`ShuoTTS v3.0.0` Single-File `P8M2` (Recommended):** **one `29.94 MiB` `shuotts_v3.0.bin` file** (`31.6 MiB` full stack with CLI, zero `--g2p` / `jieba` / `pypinyin`), `0.99%` Mandarin CER (`0.98%` core), `0.78%` English WER, `2.71%` code-switch CER (`0.921` recall), `39.5×` 1T CPU, `63.8 MB` single-utt RSS (`31.6 MB` footprint), 0 GPL.
> - **Legacy `v2.0.0` Ultra-Compact 8M `P8M1`:** `16.7 MiB` full stack (`paradee_v12.p8m` + `paradee_g2p.bin`), `76.6×` 1T CPU, `55.6 MB` single-utt RSS, 0 GPL.
>
> The steps below cover the **`v1.2.1` Python + ONNX Runtime** path (Python 3.11+, ~375 MiB wheels; the model weights themselves are 8.46 MB).

> Terms used below. **G2P** = grapheme-to-phoneme: turns text into phonemes. **Front end** = the
> G2P plus text normalisation (numbers, currency, dates). **int8** = 8-bit integer weights.
> **RTF** = real-time factor: audio seconds produced per second of compute, higher is faster.

## 1. Install

```bash
git clone https://github.com/green-dalii/paradee-zh && cd paradee-zh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[zh,en,dev]"
export HF_HUB_OFFLINE=1        # only needed on this project's dev box; harmless elsewhere
```

`.[zh,en]` pulls `onnxruntime`, `numpy`, `misaki[zh]` (which brings `cn2an`, `pypinyin-dict`),
`pypinyin`, `jieba` for Mandarin, and `misaki[en]` + `spacy` + `espeakng-loader` for English. If
you only need Mandarin, `.[zh]` is enough; if you feed phonemes yourself, install nothing but
`onnxruntime` and `numpy`.

**One more step for English.** pip cannot install spaCy's language model, so do it once:

```bash
python -m spacy download en_core_web_sm
# or, without network access to the GitHub release:
#   pip install https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl
```

Skip it if you only synthesise Mandarin: misaki otherwise tries to download the model on first
use, and on a venv without pip (uv, conda, some CI images) that download fails with an unrelated
error message. `release/self_check.py` checks this and prints a `SKIP`, not a pass.

Check the install:

```bash
python -c "import paradee_zh; print(paradee_zh.__version__)"    # 1.2.1
python -m pytest tests -q    # contract + G2P + runtime tests (dev extra provides pytest)
```

If you downloaded the **HuggingFace release directory** instead of cloning, verify the files with
its own self-check (hash → load → 3 sentences → determinism → OOV), run from inside that directory:

```bash
python self_check.py
```

## 2. First audio

```python
import wave
import numpy as np
from paradee_zh import ParadeeZhEn

tts = ParadeeZhEn("models/paradee_zh_en_v1.2.1/paradee_int8.onnx",
                  "models/paradee_zh_en_v1.2.1/config.json",
                  threads=2)                       # 1 thread also passes the 25x gate

wav = tts("今天天气很好，我们一起去公园散步吧。", voice="zh")

with wave.open("hello_zh.wav", "wb") as f:
    f.setnchannels(1); f.setsampwidth(2); f.setframerate(24000)
    f.writeframes((np.clip(wav, -1, 1) * 32767).astype("<i2").tobytes())
```

`voice` accepts a voice name (`zf_023`, `af_heart`) **or a language alias** (`"zh"`, `"cs"`,
`"en"`). Language aliases are the portable form: a renamed voice does not require an app change.

Expected timings on an Apple M1 Pro, 2 threads:

| step | first call | later calls |
|---|---|---|
| process start + front end build | ~1.5 s | — |
| prepare graph session | ~0.3 s | — |
| 4.35 s Mandarin sentence, 1 thread | ~1.6 s (cold, incl. front end) | **118 ms** (~37× RTF) |
| 4.35 s Mandarin sentence, 2 threads | — | **80 ms** (~54× RTF) |

## 3. Code-switching (the reason this model exists)

```python
wav = tts("这个 PR 我下午再 review 一下，CI 通过就 merge。", voice="zh")
```

A Mandarin voice reads the English words. You do **not** need to split the sentence yourself.
If you build `misaki.zh.ZHG2P` by hand instead of using `ParadeeZhEn`, the English words are
dropped silently — that is the single most common integration mistake.

## 4. Streaming (first audio in ~100–200 ms)

```python
for sentence, chunk in tts.stream(paragraph, voice="zh"):
    play(chunk)          # chunks are already joined: just concatenate or queue them
```

`stream()` yields one item per sentence (and per ≤510-phoneme piece of a long sentence). The
concatenation of all yields is **byte-identical** to `tts(paragraph, voice="zh")`.

## 5. Phonemes in, audio out (no front end, no torch)

If your app already has phonemes (for example from the browser demo, or a server-side G2P),
skip the whole Mandarin front end:

```python
ps, _ = tts.phonemize("今天天气很好。", "zh")     # inspect what the front end produced
wav = tts.synth_phonemes(ps, voice="zh")          # only onnxruntime + numpy needed
```

This path needs `onnxruntime` + `numpy` only. It is also the path to use when you want the
8.46 MB model without the ~567 MB text front end.

## 6. Browser demo

```bash
python scripts/build_web_demo.py          # assembles out/demo/ (~22 MB incl. ORT wasm)
python3 -m http.server -d out/demo 8000
# open http://127.0.0.1:8000/  — serve over HTTP, file:// will not work
```

The demo runs the same int8 graph in onnxruntime-web (WebAssembly). It accepts
**pre-phonemised** sentences only; see [demo/README.md](../../demo/README.md).

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `OOVError`, whole sentence not read | strict mode found something outside the vocab: URL, emoji, rare Han character, Korean, zero-width space | clean the input, or set `PARADEE_ZH_TOLERANT=1` (`ParadeeZhEn(..., tolerant=True)`). Tolerant **drops and records** in `tts.last_dropped`; it does not silently pass. Strict stays the default on purpose. |
| Long sentence sounds rushed or loses words | you fed the graph directly: the exported graph truncates above **510 phonemes** | go through `ParadeeZhEn` / `stream()`, which split at ≤510 before the graph. The model was trained on **≤250** phonemes per piece, so even correctly split long sentences are outside the training distribution |
| English words read as gibberish or dropped | you built `misaki.zh.ZHG2P` yourself, without `en_callable` | use `ParadeeZhEn` and keep the front end intact |
| `spacy` raises `E050` | a spaCy model landed in conda instead of the venv | install the model into the same venv |
| `huggingface_hub` raises `FileMetadataError` | a mirror endpoint is set in the environment | `export HF_HUB_OFFLINE=1` |
| `import espeakng_loader` fails | system espeak-ng missing | install the `espeakng-loader` wheel; do **not** install a system package |

More: [deployment §6](../zh-CN/deployment.md#sec6) (Chinese) and [FAQ](faq.md).

## Next

- [API reference](api.md) — every method, the graph contract, environment variables.
- [FAQ](faq.md) — why 8.46 MB needs 567 MB of RAM, and what the numbers do not say.
- [benchmarks](../../release/benchmarks/README.md) — how this model compares with Kokoro-82M and Piper.
