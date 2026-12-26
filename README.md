# Paradee-zh — Compact Bilingual TTS in Pure Rust (Mandarin + English + In-Sentence Code-Switching)

[![CI](https://github.com/green-dalii/paradee-zh/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/paradee-zh/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![v2.5.0 Rust: 29.9 MiB Single File · 0.99% zh CER](https://img.shields.io/badge/v2.5.0%20Rust-29.9%20MiB%20single%20file-146c43.svg)](native/README.md)
[![v2.0.0 Rust: 16.7 MiB · 76.6× 1T](https://img.shields.io/badge/v2.0.0%20Rust-16.7%20MiB%20%C2%B7%2076.6%C3%97%201T-1f6f50.svg)](native/README.md)
[![v1.2.1 ONNX: 8.46 MB int8](https://img.shields.io/badge/v1.2.1%20ONNX-8.46%20MB%20int8-2f6f4e.svg)](release/README.md)
[![Hugging Face](https://img.shields.io/badge/%F0%9F%A4%97%20model%20card-yellow)](https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual)
[![HF Space](https://img.shields.io/badge/%F0%9F%A4%97%20Space-demo-yellow)](https://huggingface.co/spaces/greenerdalii/paradee-zh-demo)

**English** | [中文](README.zh-CN.md) · [Illustrated Guide (EN / 中文)](https://green-dalii.github.io/paradee-zh/) · [Model card](release/README.md) · [Pure-Rust Native Runtime (`v2.5.0` & `v2.0.0`)](native/README.md)

Offline, deterministic, zero-GPL bilingual text-to-speech for Mandarin, English, and **Chinese sentences
mixing English words** (`这个 PR 我下午再 review 一下`) — one voice reads both languages seamlessly on CPU.

Three production deliverables ship side-by-side from one repository:

- **`v2.5.0` Flagship Single-File Pure-Rust (`P8M2`, Recommended):** **one self-contained `29.94 MiB`
  `paradee_v25.p8m` file** (`31.6 MiB` full stack with `1.65 MiB` CLI) — **0 Python, 0 ONNX Runtime,
  0 `jieba`, 0 `pypinyin`, 0 `spaCy`, 0 `espeak-ng`, 0 GPL**. Distilled from **Qwen3-TTS-1.7B** (`V7c`
  unified bilingual studio voice) using a **Mainland neural `g2pO`** (`1.99M` INT8) + **4-step `S3-v2
  Harmonic-Sharp` Flow-Matching DiT** (`12.48M` INT8) + official MIT **`Vocos-24kHz`** (`13.53M` INT8).
  Breaks **sub-1% Mandarin CER** on Public-400 (**`0.99%` overall / `0.98%` core text**, beating Kokoro-82M's
  `1.13%`), **`0.78%` English WER**, **`2.71%` code-switch CER**, and **`0.921` EN-term recall**, at
  **`39.5×` real time on 1 CPU thread** (`63.8 MB` single-utt RSS / `31.6 MB` footprint; `11.6 ms` load).
- **`v2.0.0` Ultra-Compact 8M Pure-Rust (`P8M1`, Extreme Footprint / Speed):** **16.7 MiB full stack**
  (`8.14 MB` `.p8m` + `7.83 MB` mmap `paradee_g2p.bin` + CLI), **76.6× RT on 1 thread** (Accelerate) /
  **50.4×** pure Rust, **37.7 ms** cold TTFA, **55.6 MB** single-utt RSS, 0 GPL. Same binary auto-detects `P8M2` and `P8M1`.
- **`v1.2.1` int8 ONNX (`8.46 MB`, Browser / Python compat):** `paradee_int8.onnx` (`7.885M` params),
  **35–37× RT (1T)** / **47–55× (2T)**, also runs client-side in browsers via ONNX Runtime Web.

| | **`v2.5.0` Single-File Rust (`P8M2`)** | `v2.0.0` Ultra-Compact Rust (`P8M1`) | `v1.2.1` int8 ONNX (`paradee_zh.py`) |
|---|---|---|---|
| Architecture | `g2pO` + `S3-v2 Harmonic-Sharp` 4-step DiT + MIT `Vocos-24kHz` (`28.0M` INT8) | Paradee-8M (`7.885M` INT8) + `PG2P` mmap | Paradee-8M (`7.885M` INT8) + Python G2P |
| Full-stack disk | **31.6 MiB** (**1 model file `29.9 MiB`**, 0 `--g2p` / `jieba`) | **16.7 MiB** (2 data files + CLI, 0 Python/ORT) | 374.7 MiB fresh `pip install` (138.8 MiB runtime) |
| Cold load / TTFA | **11.6–24.2 ms** `mmap` load | **15.4 ms** load (`5.8 ms` warm) · **37.7 ms** cold TTFA | 260 ms ORT load + ~2.4 s first call |
| Speed (M1 Pro, CPU) | **39.5× RT** (1T Accelerate) · **12.4×** (1T pure Rust) | **76.6× RT** (1T Accelerate) · **50.4×** (1T pure Rust) | 35–37× RT (1T) · 47–55× RT (2T) |
| Peak RSS | **63.8 MB** single utt (`31.6 MB` footprint) · **147 MB** 400-utt batch | **55.6 MB** single utt · **98 MB** 400-utt batch | 567 MB (Mandarin) · 1,570 MB (bilingual) |
| Public-400 accuracy | **`zh` 0.99%** (`0.98%` core) · **`en` 0.78%** · **`cs` 2.71%** (`0.921` recall) | `zh` 1.64% · `en` 0.16% · `cs` 3.36% (`0.899` recall) | `zh` 1.36% · `en` 0.16% · `cs` 3.70% (`0.877` recall) |
| Voices | `V7c_SelfBoot_L` (unified studio Mandarin + English) | `zf_023` (zh + cs) and `af_heart` (en) | `zf_023` (zh + cs) and `af_heart` (en) |
| License | **Apache-2.0 + MIT (Vocos), 0 GPL** | **Apache-2.0, 0 GPL** | Apache-2.0 (`espeak-ng` wheel is GPL-3.0) |

![Paradee-zh v2.5.0 & v2.0.0 Pure-Rust Native vs v1.2.1 Python + ONNX](release/figures/fig_v2_overview.png)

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

**It is** a small, fast, deterministic TTS for on-device and edge use: CPU only, **zero Python / zero ONNX Runtime / zero GPL** in `v2.0.0` (**16.7 MiB full stack**, **55.6 MB** single-utterance RSS, **76.6×** real time on 1 CPU thread), with bilingual code-switching treated as a first-class case rather than a fallback.

**It is not:**

- **Not end-to-end.** Text passes through a real G2P front end. In **`v2.0.0` (pure Rust)**, both Mandarin and English front ends compile into one `7.83 MB` mmap `paradee_g2p.bin` (0 Python, 0 spaCy, 0 espeak-ng, 0 GPL, `55.6 MB` single-utterance RSS). In the legacy `v1.2.1` Python/ONNX runtime, `pypinyin + jieba + misaki` take `567–1,570 MB` of RAM.
- **Not a voice-cloning model.** Two fixed voices, no zero-shot speaker, no dialogue.
- **Not better-sounding than its teacher.** A pure distillation student cannot exceed its teacher on
  the teacher's distribution: Mandarin scores **0.38 lower on the UTMOS22 instrument** (3.57 vs 3.95 on
  the held-out set; note that UTMOS22 is a relative sanity signal only and reverses on real human
  Mandarin recordings — see [instrument calibration](reference/research/instrument-calibration-2026-12.md)).
- **Not validated by human listeners.** There is no MOS panel — a deliberate limit, documented in the
  [model card](release/README.md#bias-risks-and-limitations) and the [FAQ](docs/en/faq.md#is-there-a-human-mos).

## Quickstart

### Option A — `v2.5.0` & `v2.0.0` Pure-Rust Native Runtime (Zero Python, Zero ORT, Zero GPL)

Build the standalone CLI and C shared library once (`native/README.md` covers `paradee_v25.p8m` export, C ABI `include/paradee.h`, and zero-dependency `scripts/paradee_native.py`):

```bash
cargo build --manifest-path native/Cargo.toml --release

# v2.5.0 Flagship — ONE self-contained file (29.94 MiB, no --g2p needed!)
./native/target/release/paradee-cli \
  --model paradee_v25.p8m --voice zh \
  --text "你得做个称职的母亲，帮我 check 一下 latency！" \
  --out out_v25.wav

# v2.0.0 Ultra-Compact 8M (16.7 MiB full stack, 76.6x 1T)
./native/target/release/paradee-cli \
  --model paradee_v12.p8m --g2p paradee_g2p.bin \
  --voice zh --b1 --tolerant \
  --text "这个 PR 我下午再 review 一下，订单金额 12,500 元。" \
  --out out_v20.wav

# Zero-dependency Python (stdlib ctypes only, works with bare /usr/bin/python3):
#   from paradee_native import ParadeeNative
#   with ParadeeNative("paradee_v25.p8m") as tts:
#       tts.to_wav("帮我 check 一下 latency。", "out.wav")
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

A **horizontal table on a fixed public set** — **`v2.5.0` single-file Rust (`P8M2`)**, **`v2.0.0` pure-Rust (`P8M1`)**, and **`v1.2.1` int8 ONNX** against Kokoro-82M, Piper, MeloTTS and PrimeTTS, same machine, same 400 sentences (200 zh / 100 en / 100 cs), same instruments — is in [release/benchmarks](release/benchmarks/README.md) ([full table](release/benchmarks/BENCHMARKS.md)):

| System | Full stack | Peak RSS | Load | Speed (M1 Pro) | zh CER ↓ | en WER ↓ | cs CER ↓ | cs EN recall ↑ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`v2.5.0` Single-File Rust (`v25_native`)** | **31.6 MiB** (`29.9 MiB` 1 file) | **147 MB** (63.8 MB 1-utt) | **11.6 ms** | **39.5× (1T Acc) / 12.4× (1T Rust)** | **0.99 %** (`0.98 %` core) | **0.78 %** | **2.71 %** | **0.921** |
| **`v2.0.0` Pure-Rust (`v2_native`)** | **16.7 MiB** | **98 MB** (55.6 MB 1-utt) | **15.4 ms** | **76.6× (1T Acc) / 50.4× (1T Rust)** | 1.64 % | **0.16 %** | 3.36 % | 0.899 |
| `v1.2.1` int8 ONNX (`ours`) | 374.7 MiB | 1,570 MB (567 MB zh) | 260 ms | 47.0× (2T ORT) | **1.36 %** | **0.16 %** | 3.70 % | 0.877 |
| Kokoro-82M (teacher, fp32) | 1,424.2 MiB | 4,120 MB | 3.18 s | 8.5× | 2.34 % | 0.08 % | 4.40 % | 0.864 |
| Piper (VITS fp32) | 268.9 MiB | 768 MB | 0.39 s | 39.0× | 10.35 % | 0.23 % | n/a | n/a |
| MeloTTS (VITS + BERT) | 3,814.5 MiB | 5,166 MB | 2.99 s | 5.3× | 6.24 % | 0.85 % | 13.05 % | 0.633 |
| PrimeTTS v2.1 (16 kHz) | 1,595.6 MiB | 1,988 MB | 3.97 s | 17.2× | 8.88 % | 3.81 % | 10.73 % | 0.724 |

Read the aggregate with its split: **`v2.5.0` (`P8M2`) breaks sub-1% on ordinary Mandarin prose**
(core-text CER **`0.98 %`** vs Kokoro-82M **`1.13 %`**, `v1.2.1` `1.58 %`, `v2.0.0` `1.91 %`) and sets the
best score in the entire table on **code-switching (`2.71 %` CER, `0.921` EN-term recall)** while keeping
English WER at **`0.78 %`** with one unified bilingual studio voice (`V7c`). Model quality and front-end
capability are reported separately for full transparency.

![Full-stack size vs Mandarin accuracy](release/figures/fig_horizontal.png)

*What to look at.* Lower-left is the good corner: smaller **full-stack install** (weights + runtime + front
end) and fewer errors. **`v2.5.0` (single-file Rust `P8M2`, 31.6 MiB full stack, 39.5× 1T)** achieves the
lowest Mandarin and code-switch CER in the entire set; **`v2.0.0` (pure Rust, 16.7 MiB, 76.6× 1T)** holds
the smallest footprint and fastest single-thread speed. Numbers come from the fixed 400-sentence public set,
**not** the held-out 600 above.

UTMOS is reported for completeness only: on this stack it is **monotone in silence duration**
(r = +0.977) and reverses on real human Mandarin recordings, so it does not rank systems. See
[instrument calibration](reference/research/instrument-calibration-2026-12.md).

## Built on Paradee

The architecture is **not ours**. This is a downstream derivative of
[Paradee](https://github.com/sahilmahendrakar/paradee) —
[*Paradee: Distilling Kokoro-82M into an 8M-Parameter Single-Voice Text-to-Speech Model*](https://arxiv.org/abs/2610.06817),
[model](https://huggingface.co/sahilmahendrakar/Paradee-8M-v1.3), Apache-2.0. Inherited unchanged: the
two-half split (a text side predicts durations / F0 / energy / phoneme features, a decoder turns them
into audio), the ~8M parameter budget, the teacher-synthesised-corpus distillation recipe, and the
v1.3 `text_side.pt` + `decoder.pt` checkpoints this project hot-starts from.

**What upstream does not do — and therefore what this project adds — is Mandarin, in-sentence zh↔en
code-switching, and the `v2.0.0` zero-dependency pure-Rust runtime.** Upstream v1.3 speaks English, Hindi,
French and Spanish, one language per sentence; the paper describes v1.0 (one English voice). Everything that
makes *this* project a 16.7 MiB standalone bilingual TTS is our part: the Mandarin teacher, the 178-slot
shared vocabulary, the 24,022-sentence zh/en/cs corpus, the B1 reading layer, the tone-3 repair, the int8
ONNX export, and the 5-crate pure-Rust runtime (`native/`). See [NOTICE](NOTICE) for the full attribution chain.

## Model weights and release package

Weights are not committed to git. Both the **`v2.0.0` native assets** (`paradee_v12.p8m` + `paradee_g2p.bin`
+ `paradee_native.py` + `paradee.h`) and the **`v1.2.1` ONNX assets** (`paradee_int8.onnx` + `config.json` +
`paradee_zh.py`) ship on [Hugging Face](https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual) and
[GitHub Releases](https://github.com/green-dalii/paradee-zh/releases), built and SHA-256 verified by
`scripts/build_hf_release.py`:

```bash
python scripts/build_hf_release.py
# -> out/hf_release/paradee-zh-8m-bilingual-v2.0.0/
#    paradee_v12.p8m + paradee_g2p.bin + paradee_native.py + include/paradee.h
#    paradee_int8.onnx + config.json + paradee_zh.py + benchmarks/ + figures/ + samples/ + SHA256SUMS
```

![Full-stack footprint: v2.0.0 Rust vs v1.2.1 ONNX](release/figures/fig_footprint.png)

*What to look at.* In `v1.2.1`, an 8.1 MiB ONNX file still required a **374.7 MiB** Python install and
**567–1,570 MB** of RAM because of ONNX Runtime, pypinyin's 411k table, jieba, and spaCy. **`v2.0.0`
replaces that entire stack with 5 pure-Rust crates**, shrinking the complete bilingual footprint **22.4×**
(to **16.7 MiB** on disk) and peak RAM **16.1×** (to **55.6 MB** single utterance / **98 MB** 400-utt batch)
with **zero GPL** dependencies.

## Project status

- **`v2.5.0` (2026-12-26) is the current flagship release:** a single-file self-contained `29.94 MiB`
  `P8M2` pure-Rust bundle (`g2pO` + 4-step `S3-v2 Harmonic-Sharp` Flow-Matching DiT + MIT `Vocos-24kHz` INT8,
  distilled from Qwen3-TTS-1.7B `V7c`), breaking **sub-1% Mandarin CER (`0.99%` / `0.98%` core)** and
  **`0.78%` English WER** at **`39.5×` 1T CPU** with zero external dictionaries and 0 GPL. Next up: **`v2.6`**
  prosody & accent polish (default speaking rate, continuous word-boundary coarticulation, and native-like
  English/code-switch reduction — see [v25-strong-teacher-exploration §10](reference/research/v25-strong-teacher-exploration.md)).
- **`v2.0.0` (2026-12-11) & `v1.2.1` (2026-11-25) remain supported:** `v2.0.0` delivers the `16.7 MiB` /
  `76.6×` 1T ultra-compact 8M pure-Rust runtime (`P8M1` + `paradee_g2p.bin`); `v1.2.1` delivers the
  `8.46 MB` int8 ONNX graph for browser ORT-Web and existing Python integrations. Frozen hashes are in
  [baseline/](baseline/README.md).
- **The engineering record is in Chinese by design:** [ROADMAP.md](ROADMAP.md) (gates and current
  state), [CHANGELOG.md](CHANGELOG.md) (per version) and
  [reference/research/](reference/research/README.md) (every measured number with its source).

## Documentation

| Document | Language | Answers |
|---|---|---|
| [native/README.md](native/README.md) | EN | **`v2.0.0` pure-Rust runtime**: build, CLI, `.p8m`/`paradee_g2p.bin` packing, C ABI, zero-dep Python |
| [docs/en/quickstart.md](docs/en/quickstart.md) | EN | five minutes from clone to audio, plus failure modes |
| [docs/en/api.md](docs/en/api.md) | EN | every method, graph I/O, environment variables, determinism |
| [docs/en/deployment.md](docs/en/deployment.md) · [中文](docs/zh-CN/deployment.md) | EN / 中文 | `v2.0.0` Rust & `v1.2.1` ONNX files, memory breakdown, error table, contracts |
| [docs/en/faq.md](docs/en/faq.md) | EN | footprint (16.7 MiB Rust vs 567 MB Python), polyphones, licenses, mobile, MOS |
| [release/benchmarks/README.md](release/benchmarks/README.md) | EN | the fixed 400-sentence public set, 6-arm horizontal table, measurement contracts |
| [release/README.md](release/README.md) | EN / 中文 | the HuggingFace model card |
| [docs/presentations/index.html](docs/presentations/index.html) | EN / [中文](docs/presentations/zh-CN/index.html) | the model explained for a first-time reader — 7 chapters, offline, interactive |
| [demo/README.md](demo/README.md) | EN | the browser demo: WebAssembly, G2P ports, `--verify` |
| [docs/README.md](docs/README.md) | EN | index of everything in this repository |
| [ROADMAP.md](ROADMAP.md) · [AGENTS.md](AGENTS.md) · [CHANGELOG.md](CHANGELOG.md) | 中文 | goals and gates · repository rules · per-version history |
| [reference/research/](reference/research/README.md) | 中文 | one-line conclusion, key numbers and reproduction entry for each finding |

## Repository layout

```
native/              v2.0.0 pure-Rust 5-crate runtime (CLI, C ABI, DSP, G2P, 7-op engine)
scripts/             paradee_native.py (zero-dep), paradee_zh.py (ONNX), training, eval, export
release/             HF model card, figures, Public-400 benchmarks & per-utterance results
docs/                user guides (EN + zh-CN) and 14-page bilingual presentations/ site
demo/                client-side browser demo (ORT-Web / WASM)
tests/               contract, docs, G2P golden, and native Rust parity tests
baseline/            frozen artifact manifests (SHA-256 hash-locked)
configs/             canonical frozen config + 178-slot vocab
reference/           architecture design & empirical research records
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
  title  = {Paradee-zh: compact pure-Rust bilingual (Mandarin + English) TTS},
  author = {the Paradee-zh authors},
  year   = {2026},
  note   = {v2.5.0 (P8M2 single-file) / v2.0.0 (P8M1 8M) / v1.2.1 (ONNX)}
}
```
