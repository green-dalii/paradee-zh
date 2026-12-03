# Paradee-zh — 8M bilingual TTS (Mandarin + English, in-sentence code-switching)

[![CI](https://github.com/green-dalii/paradee-zh/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/paradee-zh/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![Model: 8.46 MB int8](https://img.shields.io/badge/model-8.46%20MB%20int8-2f6f4e.svg)](release/README.md)
[![ONNX Runtime 1.30](https://img.shields.io/badge/onnxruntime-1.30.0-005ced.svg)](release/requirements.txt)
[![Hugging Face](https://img.shields.io/badge/%F0%9F%A4%97%20model%20card-yellow)](https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual)

**English** | [中文](README.zh-CN.md)

An **8.46 MB int8 ONNX** text-to-speech model with **7.885M parameters** that speaks Mandarin,
English, and sentences that mix them — a Mandarin voice reads the English words inside a Chinese
sentence. It is a distilled student of
[Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh), built on the two-half
architecture of [Paradee](https://github.com/sahilmahendrakar/paradee), and it runs on one CPU
thread at 35–37× real time.

| | |
|---|---|
| Artifact | `paradee_int8.onnx` — 8,462,409 B, 7.885M parameters, weight-only int8, ONNX opset 17 |
| Speed | **35–37× real time on one CPU thread**, **53–55× on two** (Apple M1 Pro, onnxruntime 1.30.0, idle) |
| Output | 24 kHz mono `float32`; the same request twice is byte-identical |
| Voices | `zf_023` (Mandarin) and `af_heart` (English); the Mandarin voice also reads in-sentence English |
| Runtime | `paradee_zh` — `pip install -e ".[zh,en,dev]"`; version `1.2.1` |
| License | Apache-2.0 (weights and code) — see [NOTICE](NOTICE) and [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) |

**Read it online:** the illustrated seven-chapter guide (EN / 中文) lives at
<https://green-dalii.github.io/paradee-zh/> - it explains the model by building it up, not by
listing features.

## Contents

- [What it is / is not](#what-it-is--is-not)
- [Quickstart](#quickstart)
- [Listen in a browser](#listen-in-a-browser)
- [Evaluation](#evaluation)
- [Model weights and release package](#model-weights-and-release-package)
- [Documentation](#documentation)
- [Repository layout](#repository-layout)
- [Contributing](#contributing)
- [License and citation](#license-and-citation)

## What it is / is not

**It is** a small, fast, deterministic TTS for edge and on-device use: one ONNX file, one process,
CPU only, with bilingual code-switching handled as a first-class case.

**It is not:**

- **Not end-to-end.** Text goes through a real G2P front end (pypinyin + jieba + misaki); that is
  where the 567 MB of RAM goes. The *weights* are 8.46 MB; the *runtime* is not.
- **Not a voice-cloning model.** Two fixed voices, no zero-shot speaker, no multi-speaker dialogue.
- **Not better-sounding than its teacher.** A pure distillation student cannot exceed it; Mandarin
  naturalness stays ~0.38 MOS below the teacher.
- **Not measured by human listeners.** There is no MOS panel (deliberate, documented in the
  [model card](release/README.md#bias-risks-and-limitations) and [FAQ](docs/en/faq.md#is-there-a-human-mos)).

## Built on Paradee

The architecture is **not ours**. This is a downstream derivative of
[Paradee](https://github.com/sahilmahendrakar/paradee) —
[*Paradee: Distilling Kokoro-82M into an 8M-Parameter Single-Voice Text-to-Speech Model*](https://arxiv.org/abs/2610.06817),
[model](https://huggingface.co/sahilmahendrakar/Paradee-8M-v1.3), Apache-2.0. Inherited unchanged:
the two-half split (text side → durations / F0 / energy / phoneme features, then an iSTFT decoder),
the ~8M parameter budget, the teacher-synthesised-corpus distillation recipe, and the v1.3
`text_side.pt` + `decoder.pt` checkpoints we hot-start from.

**What upstream does not do — and therefore what this project adds — is Mandarin and in-sentence
zh↔en code-switching.** Upstream v1.3 speaks English, Hindi, French and Spanish, one language per
sentence; the paper describes v1.0 (one English voice). Everything that makes *this* model
bilingual-with-code-switching (the Mandarin teacher, the 178-slot vocabulary, the 24,022-sentence
zh/en/cs corpus, the tone-3 repair, the int8 export and runtime) is our part; the structure and the
distillation method are theirs. See [`NOTICE`](NOTICE) for the full attribution chain.
## Quickstart

```bash
git clone https://github.com/green-dalii/paradee-zh && cd paradee-zh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[zh,en,dev]"              # onnxruntime + numpy + misaki[zh]/[en] + spacy/espeak
python -m spacy download en_core_web_sm    # English only; pip cannot install spaCy models
```

The model file is not in git (weights are built and published as a release package, see
[below](#model-weights-and-release-package)). Point the code at the file you downloaded:

```python
import wave
import numpy as np
from paradee_zh import ParadeeZhEn

tts = ParadeeZhEn("paradee_int8.onnx", "config.json", threads=2)

wav = tts("今天天气很好，我们一起去公园散步吧。", voice="zh")     # float32, 24 kHz
wav = tts("这个 PR 我下午再 review 一下。", voice="zh")           # in-sentence code-switching

with wave.open("out.wav", "wb") as f:
    f.setnchannels(1); f.setsampwidth(2); f.setframerate(24000)
    f.writeframes((np.clip(wav, -1, 1) * 32767).astype("<i2").tobytes())
```

First call is slow (~2.4 s: front end + graph warm-up). After that a 5-second sentence takes
~140 ms on one thread. If you already have phonemes, `tts.synth_phonemes(ps)` needs only
`onnxruntime` + `numpy` — see the [API reference](docs/en/api.md).

## Listen in a browser

The same int8 model runs in a visitor's browser (onnxruntime-web, WebAssembly, no server):

The graph is 8.46 MB and the browser dictionaries are ~29 MB, so neither is in git. From a fresh
clone, four steps:

```bash
# 1) weights: the same three files the model repository ships
mkdir -p models/paradee_zh_en_v1.2.1
gh release download v1.2.1 -R green-dalii/paradee-zh --pattern '*' --dir models/paradee_zh_en_v1.2.1
# 2) browser dictionaries (built once, gitignored, ~29 MB)
python scripts/browser_g2p/build_data.py && python scripts/browser_g2p/build_en_data.py
# 3) build and serve
python scripts/build_web_demo.py && python3 -m http.server -d out/demo 8000
# open http://127.0.0.1:8000/    (HTTP, not file://)
```

Presets use **pre-phonemised text** on purpose. Typed text goes through two JavaScript G2P ports:
the Chinese one reproduces the Python phonemes **character for character** (16,589 sentences), the
English one is a measured approximation — **99.5 % character accuracy** on our corpus, because
spaCy's neural tokenizer/tagger have no JS equivalent ([assessment](reference/research/browser-g2p-port.md)).
Tables load on demand: 6.43 MB gzip for Chinese, 2.58 MB gzip for English. See [demo/README.md](demo/README.md).

## Evaluation

Held-out set: 600 sentences (200 Mandarin / 200 English / 200 code-switch), synthesized by the
teacher, never seen in training. Same instrument on both arms; lower is better for CER/WER.

| Metric | Student | Teacher (Kokoro-82M-v1.1-zh) |
|---|---|---|
| Mandarin CER (Paraformer-zh) ↓ | **8.49 %** | 8.84 % |
| English WER (Whisper large-v3) ↓ | **3.31 %** | 3.45 % |
| Code-switch CER (Whisper) ↓ | **3.79 %** | 5.75 % |
| Code-switch English-word recall ↑ | **0.8467** | 0.7983 |
| UTMOS22 zh ↑ | 3.57 | 3.95 |
| Speaker similarity vs teacher (CAM++) ↑ | 0.9445 | — |

![Quality against the teacher](release/figures/fig_heldout_vs_teacher.png)

*What to look at.* Left: the student gives up nothing on intelligibility — level with the teacher on
Mandarin CER and English WER, and **1.96 pp better on code-switch CER** (5.75 → 3.79). Right: the
one axis where it loses is naturalness, 0.2–0.4 MOS below the teacher — the price of the parameter
cut, stated rather than hidden.
A **horizontal table on a fixed public set** — this model vs Kokoro, Piper, MeloTTS and PrimeTTS,
same machine, same sentences, same instruments — is in
[release/benchmarks](release/benchmarks/README.md). Read the aggregate with its split: on ordinary
Mandarin text the student is slightly behind the teacher (core-text CER **1.58 % vs 1.13 %**); the
aggregate flips because this runtime normalises numbers, currency, dates and times before the G2P.
Model quality and front-end capability are reported separately for that reason.

![Size vs Mandarin accuracy](release/figures/fig_horizontal.png)

*What to look at.* Lower-left is the good corner: fewer MiB and fewer errors. This model sits
there alone — **8.1 MiB, 47× real time** — and it is the only system in the set that also reads
code-switched zh+en sentences (Piper has no such voice, so it has no code-switch row at all).
Numbers are the fixed 400-sentence public set, **not** the held-out 600 above.

UTMOS is reported for completeness only: on this stack it is **monotone in silence duration**
(r = +0.977), so it ranks nothing between systems. See [docs/en/deployment.md §5](docs/en/deployment.md).

## Model weights and release package

Weights are not committed to git. The HuggingFace-style release directory is **built, not copied**:

```bash
python scripts/build_hf_release.py
# -> out/hf_release/paradee-zh-8m-bilingual-v1.2.1/
#    onnx + config + tokens.txt + runtime + license + samples + SHA256SUMS
python self_check.py --dir out/hf_release/paradee-zh-8m-bilingual-v1.2.1
```

The build enforces the size gate (≤ 9 MB), the frozen-config hash, the sample-audio hashes, and runs
the same self-check a user runs after downloading. The model card is
[release/README.md](release/README.md).

![What an install really costs](release/figures/fig_footprint.png)

*What to look at.* The 8.1 MiB graph is **not** an 8.1 MiB deployment: the text front end (pypinyin
polyphone table + jieba) is what the runtime actually costs. If the target cannot afford that, feed
phonemes directly with `synth_phonemes()` and the runtime drops to onnxruntime + numpy.

## Documentation

**User documentation (English)**

| Document | Answers |
|---|---|
| [docs/en/quickstart.md](docs/en/quickstart.md) | five minutes from clone to audio; failure modes |
| [docs/en/api.md](docs/en/api.md) | every method, graph I/O, environment variables, determinism |
| [docs/en/deployment.md](docs/en/deployment.md) | dependencies, memory breakdown, error table, contracts |
| [docs/en/faq.md](docs/en/faq.md) | why 8 MB but 567 MB RAM, polyphones, licenses, Android, MOS |
| [release/benchmarks/README.md](release/benchmarks/README.md) | the fixed public set and the horizontal table |
| [release/README.md](release/README.md) | the HuggingFace model card |
| [docs/presentations/index.html](docs/presentations/index.html) | the model explained for a first-time reader: background, model, training, benchmarks, limits (7 chapters, offline, **English and [中文](docs/presentations/zh-CN/index.html)**) |
| [docs/README.md](docs/README.md) | index of all documentation in this repository |

**Project and internal documentation (Chinese)** — kept as the authoritative engineering record:

| Document | Answers |
|---|---|
| [ROADMAP.md](ROADMAP.md) | goals, gates, current state, next steps |
| [AGENTS.md](AGENTS.md) | hard constraints and working rules for this repository |
| [CHANGELOG.md](CHANGELOG.md) | what changed in every version |
| [docs/zh-CN/deployment.md](docs/zh-CN/deployment.md) | deployment details (Chinese counterpart of `docs/en/deployment.md`) |
| [reference/research/](reference/research/README.md) | every measured number, with its source |

## Repository layout

```
paradee_zh.py        runtime (single file, onnxruntime only)   release/   HF release source
scripts/             training, evaluation, export, release     docs/en/   user docs (English)
tests/               contract / runtime / G2P golden tests     demo/      browser demo
baseline/            frozen artifact manifests (hash-locked)   reference/ research + evidence
```

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first — it covers the
docs-first workflow, the checks to run before pushing (links, hygiene, tests), and how to build the
release. By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).
For questions and support, see [SUPPORT.md](SUPPORT.md).

## License and citation

Code and weights are **Apache-2.0**. Upstream attribution is in [NOTICE](NOTICE); third-party
licenses and the GPL-family front-end dependency are in
[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md). Cite via [CITATION.cff](CITATION.cff):

```bibtex
@misc{paradee_zh_2026,
  title  = {Paradee-zh: an 8M bilingual (Mandarin + English) TTS distilled from Kokoro-82M-v1.1-zh},
  author = {the Paradee-zh authors},
  year   = {2026},
  note   = {Model v1.2.1}
}
```
