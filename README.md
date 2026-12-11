# Paradee-zh — an 8M bilingual TTS (Mandarin + English, code-switching inside a sentence)

[![CI](https://github.com/green-dalii/paradee-zh/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/paradee-zh/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![Model: 8.46 MB int8](https://img.shields.io/badge/model-8.46%20MB%20int8-2f6f4e.svg)](release/README.md)
[![Native Runtime: v2.0.0 Rust · 16.7 MiB](https://img.shields.io/badge/v2.0.0%20Rust-16.7%20MiB%20full%20stack-1f6f50.svg)](native/README.md)
[![ONNX Runtime 1.30](https://img.shields.io/badge/onnxruntime-1.30.0-005ced.svg)](release/requirements.txt)
[![Hugging Face](https://img.shields.io/badge/%F0%9F%A4%97%20model%20card-yellow)](https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual)
[![HF Space](https://img.shields.io/badge/%F0%9F%A4%97%20Space-demo-yellow)](https://huggingface.co/spaces/greenerdalii/paradee-zh-demo)

**English** | [中文](README.zh-CN.md) · [Hear it in a browser](https://green-dalii.github.io/paradee-zh/) · [Model card](release/README.md) · [v2.0.0 Native Rust Runtime](native/README.md)

An **8M-parameter (7.885M)** text-to-speech model that speaks Mandarin, English,
and Chinese sentences containing English words — one Mandarin voice reads the English words inside the
sentence instead of switching voice or dropping them. It is a distilled student of
[Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh), built on the two-half
architecture of [Paradee](https://github.com/sahilmahendrakar/paradee).

Two production runtimes ship for the exact same `v1.2` weights:

- **`v2.0.0` Pure-Rust Native Runtime (Recommended for local / edge / embedded):** **16.7 MiB full stack**
  (`8.14 MB` zero-copy `.p8m` weights + `7.83 MB` mmap `paradee_g2p.bin` + `1.49 MB` CLI / `1.41 MB` C ABI),
  **0 Python, 0 ONNX Runtime, 0 spaCy, 0 espeak-ng, 0 GPL**. Runs at **76.6× real time on 1 CPU thread**
  (Apple Accelerate) or **50.4× on 1 thread** (100% portable pure Rust), loads in **15.4 ms**, streams
  first audio in **37.7 ms cold**, and peaks at **55.6 MB RSS** (single utterance) / **98 MB** (400-utterance bilingual batch).
  Also includes a stdlib-only zero-dependency Python wrapper (`scripts/paradee_native.py`).
- **`v1.2.1` int8 ONNX Runtime (Browser / Python compat):** `8.46 MB` single `paradee_int8.onnx` file,
  **35–37× real time on 1 CPU thread** (`53–55×` on 2), also runs client-side in browsers via ONNX Runtime Web.

| | `v2.0.0` Pure-Rust Native ([`native/`](native/README.md)) | `v1.2.1` int8 ONNX (`scripts/paradee_zh.py`) |
|---|---|---|
| Full-stack disk | **16.7 MiB** (weights + G2P + CLI, 0 Python/ORT) | 374.7 MiB fresh `pip install` (138.8 MiB runtime) |
| Weight file | `paradee_v12.p8m` — 8.14 MB (7.8 MiB), 64B-aligned mmap | `paradee_int8.onnx` — 8.46 MB (8.1 MiB), opset 17 |
| Cold load / TTFA | **15.4 ms** load (`5.8 ms` warm) · **37.7 ms** cold TTFA | 260 ms ORT load + ~2.4 s first call |
| Speed (Apple M1 Pro, CPU) | **76.6× RT** (1T Accelerate) · **50.4× RT** (1T pure Rust) | 35–37× RT (1T) · 47–55× RT (2T) |
| Peak RSS | **55.6 MB** (longest single utt) · **98 MB** (400-utt bilingual batch) | 567 MB (Mandarin only) · 1,570 MB (bilingual batch) |
| Audio & features | 24 kHz mono, byte-deterministic; `--b1`, `--tolerant`, `--timestamps`, `--stream-pcm`, C ABI + zero-dep Python | 24 kHz mono, byte-deterministic; Python API + browser ORT-Web |
| Voices | `zf_023` (Mandarin + in-sentence English) and `af_heart` (English) | same |
| License | **Apache-2.0, 0 GPL** (code, G2P tables, weights) | Apache-2.0 (`espeak-ng` fallback via wheel is GPL-3.0) |

**Best place to start:** the seven-chapter illustrated guide at
<https://green-dalii.github.io/paradee-zh/> (English and 中文) builds the model up — data, architecture,
training, benchmarks, limits — and plays samples as it goes. It is static HTML and works offline.

## Contents

- [What it is, and what it is not](#what-it-is-and-what-it-is-not)
- [Quickstart](#quickstart)
- [Run it in a browser, no install](#run-it-in-a-browser-no-install)
- [Evaluation](#evaluation)
- [Built on Paradee](#built-on-paradee)
- [Model weights and release package](#model-weights-and-release-package)
- [Project status](#project-status)
- [Documentation](#documentation)
- [Repository layout](#repository-layout)
- [Contributing](#contributing)
- [License and citation](#license-and-citation)

## What it is, and what it is not

**It is** a small, fast, deterministic TTS for on-device and edge use: one graph, CPU only, with
bilingual code-switching treated as a first-class case rather than a fallback.

**It is not:**

- **Not end-to-end.** Text passes through a real G2P front end (pypinyin + jieba for Mandarin, misaki
  for English) — that front end, not the weights, is where 567 MB of RAM goes.
- **Not a voice-cloning model.** Two fixed voices, no zero-shot speaker, no dialogue.
- **Not better-sounding than its teacher.** A pure distillation student cannot exceed its teacher on
  the teacher's distribution: Mandarin scores **0.38 lower on the UTMOS22 instrument** (3.57 vs 3.95 on
  the held-out set; note that UTMOS22 is a relative sanity signal only and reverses on real human
  Mandarin recordings — see [instrument calibration](reference/research/instrument-calibration-2026-12.md)).
- **Not validated by human listeners.** There is no MOS panel — a deliberate limit, documented in the
  [model card](release/README.md#bias-risks-and-limitations) and the [FAQ](docs/en/faq.md#is-there-a-human-mos).

## Quickstart

### Option A — `v2.0.0` Pure-Rust Native Runtime (16.7 MiB full stack, 0 Python/ORT)

Build the standalone CLI and C shared library (`native/README.md` covers packing `.p8m` + `paradee_g2p.bin`, C ABI `include/paradee.h`, and zero-dependency `scripts/paradee_native.py`):

```bash
cargo build --manifest-path native/Cargo.toml --release
./native/target/release/paradee-cli \
  --model paradee_v12.p8m --g2p paradee_g2p.bin \
  --voice zh --b1 --tolerant \
  --text "这个 PR 我下午再 review 一下，订单金额 12,500 元。" \
  --out out.wav
# Streaming 24 kHz s16le PCM to stdout (37.7 ms cold TTFA): add --stream-pcm
# Zero-dependency Python (stdlib ctypes only, works with bare /usr/bin/python3):
#   from paradee_native import ParadeeNative
```

### Option B — `v1.2.1` Python + ONNX Runtime

**Requirements:** Python 3.11 or newer (onnxruntime 1.30 ships no cp310 wheel), any x86-64 or arm64
CPU, no GPU. The English front end installs `espeakng-loader`, which bundles the espeak-ng library, so
no system package is needed.

```bash
git clone https://github.com/green-dalii/paradee-zh && cd paradee-zh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[zh,en]"                  # onnxruntime + numpy + misaki[zh,en] + spacy
python -m spacy download en_core_web_sm    # English only; pip cannot install spaCy models
```

The weights are not in git (see [Model weights](#model-weights-and-release-package)). Download the
three files the model repository ships and point the code at them:

```bash
mkdir -p models/paradee_zh_en_v1.2.1
gh release download v1.2.1 -R green-dalii/paradee-zh --pattern '*' --dir models/paradee_zh_en_v1.2.1
```

```python
import wave
import numpy as np
from paradee_zh import ParadeeZhEn

tts = ParadeeZhEn("models/paradee_zh_en_v1.2.1/paradee_int8.onnx",
                  "models/paradee_zh_en_v1.2.1/config.json", threads=2)

wav = tts("今天天气很好，我们一起去公园散步吧。", voice="zh")     # Mandarin, 24 kHz float32
wav = tts("这个 PR 我下午再 review 一下。", voice="zh")           # code-switching, same voice

with wave.open("out.wav", "wb") as f:
    f.setnchannels(1); f.setsampwidth(2); f.setframerate(24000)
    f.writeframes((np.clip(wav, -1, 1) * 32767).astype("<i2").tobytes())
```

The first call costs ~2.4 s (front end + graph warm-up); after that a 5-second sentence takes ~140 ms
on one thread. If the text is already phonemised, `tts.synth_phonemes(ps)` needs only `onnxruntime`
and `numpy` — see the [API reference](docs/en/api.md). Deployment details, the memory breakdown and
the error table are in [docs/en/deployment.md](docs/en/deployment.md).

## Run it in a browser, no install

The same int8 graph runs in the visitor's browser through onnxruntime-web (WebAssembly) with no server
in the loop — the guide at <https://green-dalii.github.io/paradee-zh/> does exactly that, and a hosted
copy lives at <https://huggingface.co/spaces/greenerdalii/paradee-zh-demo> (a static Space with
cross-origin isolation on, so the wasm runtime gets multiple threads). The graph is 8.46 MB and the
browser dictionaries are ~29 MB, so neither is in git; from a fresh clone, four steps:

```bash
mkdir -p models/paradee_zh_en_v1.2.1
gh release download v1.2.1 -R green-dalii/paradee-zh --pattern '*' --dir models/paradee_zh_en_v1.2.1
python scripts/browser_g2p/build_data.py && python scripts/browser_g2p/build_en_data.py  # ~29 MB, gitignored
python scripts/build_web_demo.py && python3 -m http.server -d out/demo 8000
# --gzip also ships .gz copies for hosts that do not compress in transit (see demo/README.md)
# open http://127.0.0.1:8000/        (HTTP, not file://)
```

Presets use **pre-phonemised text** on purpose. Typed text goes through two JavaScript G2P ports: the
Chinese one reproduces the Python phonemes **character for character** (verified on 16,589 sentences);
the English one is a measured approximation at **99.5 % character accuracy** on our corpus, because
spaCy's neural tokenizer and tagger have no JS equivalent
([assessment](reference/research/browser-g2p-port.md)). Tables load on demand: 6.43 MB gzip for
Chinese, 2.58 MB gzip for English. Details in [demo/README.md](demo/README.md).

## Evaluation

Held-out set: 600 sentences (200 Mandarin / 200 English / 200 code-switch), synthesized by the teacher,
never seen in training. The same instrument measures both arms; lower is better for CER and WER.

| Metric | Student | Teacher (Kokoro-82M-v1.1-zh) |
|---|---|---|
| Mandarin CER (Paraformer-zh) ↓ | **8.49 %** | 8.84 % |
| English WER (Whisper large-v3) ↓ | **3.31 %** | 3.45 % |
| Code-switch CER (Whisper) ↓ | **3.79 %** | 5.75 % |
| Code-switch English-word recall ↑ | **0.8467** | 0.7983 |
| UTMOS22 zh ↑ | 3.57 | 3.95 |
| UTMOS22 en ↑ | 4.38 | 4.52 |
| Speaker similarity vs teacher (CAM++) ↑ | 0.9445 | — |

![Quality against the teacher](release/figures/fig_heldout_vs_teacher.png)

*What to look at.* Left: the student gives up nothing on intelligibility — level with the teacher on
Mandarin CER and English WER, and **1.96 pp better on code-switch CER** (5.75 → 3.79). Right: on the
UTMOS22 instrument the student reads **0.38 lower than the teacher on Mandarin** (3.57 vs 3.95) and
0.14 lower on English — stated rather than hidden, with the caveat that UTMOS22 is not a calibrated
human MOS on Mandarin ([instrument calibration](reference/research/instrument-calibration-2026-12.md)).

A **horizontal table on a fixed public set** — this model against Kokoro, Piper, MeloTTS and PrimeTTS,
same machine, same sentences, same instruments — is in [release/benchmarks](release/benchmarks/README.md).
Read the aggregate with its split: on ordinary Mandarin text the student is slightly behind the teacher
(core-text CER **1.58 % vs 1.13 %**); the aggregate flips because this runtime normalises numbers,
currency, dates and times before the G2P. Model quality and front-end capability are reported
separately for that reason.

![Size vs Mandarin accuracy](release/figures/fig_horizontal.png)

*What to look at.* Lower-left is the good corner: fewer MiB, fewer errors. This model sits there alone
— **8.1 MiB, 47× real time** — and it is the only system in the set that also reads code-switched
zh+en sentences (Piper has no such voice, so it has no code-switch row at all). Numbers are from the
fixed 400-sentence public set, **not** the held-out 600 above.

UTMOS is reported for completeness only: on this stack it is **monotone in silence duration**
(r = +0.977), so it does not rank systems. See [docs/en/deployment.md §5](docs/en/deployment.md).

## Built on Paradee

The architecture is **not ours**. This is a downstream derivative of
[Paradee](https://github.com/sahilmahendrakar/paradee) —
[*Paradee: Distilling Kokoro-82M into an 8M-Parameter Single-Voice Text-to-Speech Model*](https://arxiv.org/abs/2610.06817),
[model](https://huggingface.co/sahilmahendrakar/Paradee-8M-v1.3), Apache-2.0. Inherited unchanged: the
two-half split (a text side predicts durations / F0 / energy / phoneme features, a decoder turns them
into audio), the ~8M parameter budget, the teacher-synthesised-corpus distillation recipe, and the
v1.3 `text_side.pt` + `decoder.pt` checkpoints this project hot-starts from.

**What upstream does not do — and therefore what this project adds — is Mandarin and in-sentence
zh↔en code-switching.** Upstream v1.3 speaks English, Hindi, French and Spanish, one language per
sentence; the paper describes v1.0 (one English voice). Everything that makes *this* model
bilingual-with-code-switching is our part: the Mandarin teacher, the 178-slot shared vocabulary, the
24,022-sentence zh/en/cs corpus, the tone-3 repair, the int8 export and the runtime. The structure and
the distillation method are theirs. See [NOTICE](NOTICE) for the full attribution chain.

## Model weights and release package

Weights are not committed to git. The HuggingFace-style release directory is **built, not copied**:

```bash
python scripts/build_hf_release.py
# -> out/hf_release/paradee-zh-8m-bilingual-v1.2.1/
#    onnx + config + tokens.txt + runtime + license + samples + SHA256SUMS
python self_check.py --dir out/hf_release/paradee-zh-8m-bilingual-v1.2.1
```

The build enforces the size gate (≤ 9 MB), the frozen-config hash and the sample-audio hashes, then
runs the same self-check a user runs after downloading. The published model card is
[release/README.md](release/README.md); the published repositories ship the int8 graph only.

![What an install really costs](release/figures/fig_footprint.png)

*What to look at.* An 8.1 MiB graph is **not** an 8.1 MiB deployment: the text front end (pypinyin's
polyphone table plus jieba) is what the runtime actually costs. If the target cannot afford it, feed
phonemes directly with `synth_phonemes()` and the runtime drops to `onnxruntime` + `numpy`.

## Project status

`v1.2.1` (2026-11-25) is the current release: weights byte-identical to `v1.2`, runtime-only changes
(lazy English front end, junction trimming, opt-in tolerant input).

- **The quality line is closed.** The last quality change was `v1.2` (third-tone misclassification
  17.90 % → 5.79 %); further gains were measured at or below the audibility threshold, so budget moved
  to engineering. The student cannot pass its teacher, and that gap is reported above.
- **What is stable:** the graph I/O, `config.json`, the two voices, the runtime API, and
  byte-identical repeat calls. Frozen hashes are in [baseline/](baseline/README.md).
- **The engineering record is in Chinese by design:** [ROADMAP.md](ROADMAP.md) (gates and current
  state), [CHANGELOG.md](CHANGELOG.md) (per version) and
  [reference/research/](reference/research/README.md) (every measured number with its source).

## Documentation

| Document | Language | Answers |
|---|---|---|
| [docs/en/quickstart.md](docs/en/quickstart.md) | EN | five minutes from clone to audio, plus failure modes |
| [docs/en/api.md](docs/en/api.md) | EN | every method, graph I/O, environment variables, determinism |
| [docs/en/deployment.md](docs/en/deployment.md) · [中文](docs/zh-CN/deployment.md) | EN / 中文 | dependencies, memory breakdown, error table, contracts |
| [docs/en/faq.md](docs/en/faq.md) | EN | why 8 MB but 567 MB RAM, polyphones, licenses, Android, MOS |
| [release/benchmarks/README.md](release/benchmarks/README.md) | EN | the fixed public set, the horizontal table, measurement contracts |
| [release/README.md](release/README.md) | EN / 中文 | the HuggingFace model card |
| [docs/presentations/index.html](docs/presentations/index.html) | EN / [中文](docs/presentations/zh-CN/index.html) | the model explained for a first-time reader — 7 chapters, offline, interactive |
| [demo/README.md](demo/README.md) | EN | the browser demo: WebAssembly, G2P ports, `--verify` |
| [docs/README.md](docs/README.md) | EN | index of everything in this repository |
| [ROADMAP.md](ROADMAP.md) · [AGENTS.md](AGENTS.md) · [CHANGELOG.md](CHANGELOG.md) | 中文 | goals and gates · repository rules · per-version history |
| [reference/research/](reference/research/README.md) | 中文 | one-line conclusion, key numbers and reproduction entry for each finding |

## Repository layout

```
paradee_zh.py        runtime (single file, onnxruntime only)   release/   HF release source
scripts/             training, evaluation, export, release     docs/en/   user docs (English)
tests/               contract / runtime / G2P golden tests     demo/      browser demo
baseline/            frozen artifact manifests (hash-locked)   reference/ research + evidence
docs/presentations/  the illustrated guide (EN + zh-CN)        configs/   frozen config + vocab
```

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first — it covers the
docs-first workflow, the checks to run before pushing (links, hygiene, tests) and how to build the
release. By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md); for questions and
support see [SUPPORT.md](SUPPORT.md).

## License and citation

Code and weights are **Apache-2.0**. Upstream attribution is in [NOTICE](NOTICE); third-party licenses
and the GPL-family front-end dependency are in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
Cite via [CITATION.cff](CITATION.cff):

```bibtex
@misc{paradee_zh_2026,
  title  = {Paradee-zh: an 8M bilingual (Mandarin + English) TTS distilled from Kokoro-82M-v1.1-zh},
  author = {the Paradee-zh authors},
  year   = {2026},
  note   = {Model v1.2.1}
}
```
