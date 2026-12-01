# Paradee-zh — 8M bilingual TTS (Mandarin + English, in-sentence code-switching)

An **8.46 MB int8 ONNX** text-to-speech model with **7.885M parameters**. It speaks Mandarin,
English, and sentences that mix them — a Mandarin voice reads the English words inside a Chinese
sentence. It is a distilled student of
[Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh), built on the two-half
architecture of [Paradee](https://github.com/sahilmahendrakar/paradee).

> 中文文档：[README.md](README.md) ｜ English docs: [quickstart](docs/en/quickstart.md) ·
> [API](docs/en/api.md) · [FAQ](docs/en/faq.md) · [benchmarks](release/benchmarks/README.md)

| | |
|---|---|
| Artifact | `models/paradee_zh_en_v1.2.1/paradee_int8.onnx` — **8,462,409 B**, 7.885M parameters, weight-only int8, ONNX opset 17 |
| Package | `paradee_zh` (this repo; `pip install -e ".[zh,en,dev]"`) — version **1.2.1** |
| Speed | **35–37× real time on one CPU thread**, **53–55× on two** (Apple M1 Pro, onnxruntime 1.30.0, idle) |
| Output | 24 kHz mono `float32`; same request → byte-identical audio |
| Voices | `zf_023` (Mandarin) and `af_heart` (English); the Mandarin voice also reads in-sentence English |
| License | Apache-2.0 (weights and code) — see [NOTICE](NOTICE) and [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) |

## What it is

- A **small, fast, deterministic** TTS for edge and on-device use. One file, one process, CPU only.
- **Bilingual with in-sentence code-switching** — the case that ordinary Chinese TTS handles badly.
- **Honest about its ceiling.** Quality is bounded by the teacher; English intelligibility is on par
  with the teacher, Mandarin naturalness stays ~0.38 MOS below it. See [Evaluation](#evaluation).

## What it is not

- **Not end-to-end.** Text still goes through a real G2P front end (pypinyin + jieba + misaki),
  which is where the 567 MB of RAM goes. The *weights* are 8.46 MB; the *runtime* is not.
- **Not a voice-cloning model.** Two fixed voices. No zero-shot speaker, no multi-speaker dialogue.
- **Not better-sounding than its teacher.** A pure distillation student cannot exceed it.
- **Not measured by human listeners.** No MOS panel exists; the model card says so. See [FAQ](docs/en/faq.md#is-there-a-human-mos).

## Quickstart

```bash
git clone https://github.com/green-dalii/paradee-zh && cd paradee-zh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[zh,en,dev]"      # onnxruntime + numpy + misaki[zh]/[en] + spacy/espeak + pytest
python -m spacy download en_core_web_sm   # English only; pip cannot install spaCy models
```

```python
import wave
import numpy as np
from paradee_zh import ParadeeZhEn

tts = ParadeeZhEn("models/paradee_zh_en_v1.2.1/paradee_int8.onnx",
                  "models/paradee_zh_en_v1.2.1/config.json", threads=2)

wav = tts("今天天气很好，我们一起去公园散步吧。", voice="zh")     # float32, 24 kHz
wav = tts("这个 PR 我下午再 review 一下。", voice="zh")           # in-sentence code-switching

with wave.open("out.wav", "wb") as f:
    f.setnchannels(1); f.setsampwidth(2); f.setframerate(24000)
    f.writeframes((np.clip(wav, -1, 1) * 32767).astype("<i2").tobytes())
```

First call is slow (~2.4 s: front end + graph warm-up). After that a 5-second sentence takes
~140 ms on one thread. If you already have phonemes, `tts.synth_phonemes(ps)` needs only
`onnxruntime` + `numpy` — see [API](docs/en/api.md).

### Listen without installing anything

The same int8 model runs in a visitor's browser (onnxruntime-web, WebAssembly, no server):

```bash
python scripts/build_web_demo.py && python3 -m http.server -d out/demo 8000
# open http://127.0.0.1:8000/   (HTTP, not file://)
```

The browser demo takes **pre-phonemised sentences** on purpose. That is a product choice, not an
open problem: a JavaScript port of the Chinese G2P reproduces the Python phonemes character for
character on 16,589 sentences and costs **6.43 MB gzip / 4.71 MB brotli** of dictionaries
([assessment](reference/research/browser-g2p-port.md)). English in-sentence words are the part a
browser build cannot match yet. See [demo/README.md](demo/README.md).

## Evaluation

Held-out set: 600 sentences (200 Mandarin / 200 English / 200 code-switch) synthesized by the
teacher, never seen in training. Same instrument on both arms.

| Metric | Student | Teacher (Kokoro-82M-v1.1-zh) |
|---|---|---|
| Mandarin CER (Paraformer-zh) ↓ | **8.49 %** | 8.84 % |
| English WER (Whisper large-v3) ↓ | **3.31 %** | 3.45 % |
| Code-switch CER (Whisper) ↓ | **3.79 %** | 5.75 % |
| Code-switch English-word recall ↑ | **0.8467** | 0.7983 |
| UTMOS22 zh ↑ | 3.57 | 3.95 |
| Speaker similarity vs teacher (CAM++) ↑ | 0.9445 | — |

**A horizontal table on a fixed public set** — this model vs Kokoro (v1.1-zh + v1.0), Piper, MeloTTS and PrimeTTS v2.1, same machine,
same sentences, same instruments — is in [release/benchmarks](release/benchmarks/README.md).
That table is the honest answer to "why not use one of them", and it also lists what it does
not measure.

**Read the aggregate with its split.** On ordinary Mandarin text the student is *slightly behind*
the teacher (core-text CER **1.58 % vs 1.13 %**); the aggregate flips only because this runtime
normalises numbers, currency, dates and times before the G2P
(`number` rows 0.12 % vs 7.45 % vs 16.57 %). Model quality and front-end capability are reported
separately for exactly that reason.

UTMOS is reported for completeness only. On this stack it is **monotone in silence duration**
(r = +0.977 on a four-point sweep), so it ranks nothing between systems. Read
[DEPLOY.md §5](DEPLOY.md) for the instrument caveat and the memory breakdown.

## Documentation

| Document | Answers |
|---|---|
| [docs/en/quickstart.md](docs/en/quickstart.md) | five minutes from clone to audio; failure modes |
| [docs/en/api.md](docs/en/api.md) | every method, the graph I/O contract, environment variables, determinism |
| [docs/en/faq.md](docs/en/faq.md) | why 8 MB but 567 MB RAM, numbers, polyphones, licenses, Android, MOS |
| [release/benchmarks/README.md](release/benchmarks/README.md) | the fixed 400-sentence public set and the horizontal table |
| [release/README.md](release/README.md) | the HuggingFace model card (same numbers, card format) |
| [DEPLOY.md](DEPLOY.md) | deployment details (Chinese): dependencies, memory, errors, contracts |
| [ROADMAP.md](ROADMAP.md) · [AGENTS.md](AGENTS.md) | internal: gates, state, hard constraints (Chinese) |
| [CHANGELOG.md](CHANGELOG.md) | what changed in every version (Chinese) |

## Citation

See [CITATION.cff](CITATION.cff). Upstream: Kokoro-82M-v1.1-zh (hexgrad) and Paradee
(sahilmahendrakar), both Apache-2.0.
