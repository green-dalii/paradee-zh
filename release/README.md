---
license: apache-2.0
language:
  - zh
  - en
library_name: onnx
pipeline_tag: text-to-speech
pretty_name: ShuoTTS v3.2.0 — 29.9 MiB Single-File Pure-Rust Bilingual TTS (2-Step · 62.1× CPU · 8.73× WASM)
base_model:
  - Qwen/Qwen3-TTS-12Hz-1.7B-Base
  - charactr/vocos-mel-24khz
  - hexgrad/Kokoro-82M-v1.1-zh
  - sahilmahendrakar/Paradee-8M-v1.3
tags:
  - text-to-speech
  - tts
  - shuotts
  - flow-matching
  - vocos
  - neural-g2p
  - single-file
  - rust
  - wasm
  - native
  - zero-dependency
  - no-gpl
  - streaming
  - int8
  - quantized
  - distillation
  - code-switching
  - bilingual
  - mandarin
  - chinese
  - english
  - edge
  - cpu
  - onnx
metrics:
  - cer
  - wer
  - utmos
  - speaker-similarity
model-index:
  - name: ShuoTTS-v3.2.0
    results:
      - task:
          type: text-to-speech
          name: Text-to-Speech
        dataset:
          name: ShuoTTS Public-400 (Fair Benchmark Protocol v2 — 200 Mandarin / 100 English / 100 code-switch)
          type: shuotts-public-400
        metrics:
          - type: cer
            value: 0.88
            name: Mandarin CER ↓ (ShuoTTS v3.2.0, 2-step, Fair v2)
          - type: wer
            value: 0.62
            name: English WER ↓ (ShuoTTS v3.2.0, 2-step, Fair v2)
          - type: cer
            value: 1.90
            name: Code-switch CER ↓ (ShuoTTS v3.2.0, 2-step, Fair v2)
      - task:
          type: text-to-speech
          name: Text-to-Speech
        dataset:
          name: Legacy v1.2 / v2.0 held-out set (200 Mandarin / 200 English / 200 code-switch)
          type: paradee-zh-heldout-600
        metrics:
          - type: cer
            value: 8.49
            name: Legacy 8M Mandarin CER ↓ (Paraformer-zh)
          - type: wer
            value: 3.31
            name: Legacy 8M English WER ↓ (Whisper large-v3)
          - type: cer
            value: 3.79
            name: Legacy 8M Code-switch CER ↓ (Whisper large-v3)
          - type: speaker-similarity
            value: 0.9445
            name: Legacy 8M Speaker similarity vs Kokoro teacher ↑ (CAM++)
          - type: utmos
            value: 3.57
            name: Legacy 8M UTMOS22 zh ↑ (relative only)
---

<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://huggingface.co/greenerdalii/shuo-tts/resolve/main/brand/hero-dark.jpg">
  <source media="(prefers-color-scheme: light)" srcset="https://huggingface.co/greenerdalii/shuo-tts/resolve/main/brand/hero-light.jpg">
  <img alt="ShuoTTS · 说 — 29.9 MiB Single-File Pure-Rust Bilingual TTS" src="https://huggingface.co/greenerdalii/shuo-tts/resolve/main/brand/hero-light.jpg" width="100%">
</picture>

# ShuoTTS · 说 `v3.2.0`

**Single-file `29.94 MiB` pure-Rust bilingual (Mandarin + English + code-switching) edge TTS.**  
*No Python · No ONNX Runtime · No external dictionaries · No GPL*

**English** · [中文摘要](#中文摘要) · [GitHub Repo](https://github.com/green-dalii/shuo-tts) · [Interactive 7-Chapter Guide](https://green-dalii.github.io/shuo-tts/)

[![v3.2.1 runtime/demo PATCH](https://img.shields.io/badge/v3.2.1-runtime%2Fdemo%20PATCH-0b6e61.svg?style=flat-square)](https://github.com/green-dalii/shuo-tts/releases/tag/v3.2.1)
[![Live WASM Demo](https://img.shields.io/badge/%F0%9F%A4%97%20Live%20Demo-ShuoTTS%20v3.2%20WASM%208.73%C3%97-0b6e61.svg?style=flat-square)](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)
[![ModelScope Model](https://img.shields.io/badge/ModelScope-Model-624aff.svg?style=flat-square)](https://www.modelscope.cn/models/greener/shuo-tts)
[![ModelScope Studio](https://img.shields.io/badge/ModelScope%20Studio-Live%20Demo-197a4b.svg?style=flat-square)](https://www.modelscope.cn/studios/greener/shuo-tts-demo)
[![GitHub](https://img.shields.io/github/stars/green-dalii/shuo-tts?style=flat-square&label=GitHub&logo=github&color=16202a)](https://github.com/green-dalii/shuo-tts)
[![CI](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml)
[![v3.2.0: 29.9 MiB](https://img.shields.io/badge/v3.2.0-29.9%20MiB%202--step%2062.1%C3%97-0b6e61.svg?style=flat-square)](https://huggingface.co/greenerdalii/shuo-tts)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0%20%7C%200%20GPL-52606d.svg?style=flat-square)](https://github.com/green-dalii/shuo-tts/blob/main/LICENSE)

</div>

> **Runtime/demo PATCH `v3.2.1`** — model weights, `shuotts_v3.2.bin` bytes and all metrics on this card are unchanged from `v3.2.0`. The browser demo now uses a persistent local cache (cache-first, single-stream loading). See [CHANGELOG](https://github.com/green-dalii/shuo-tts/blob/main/CHANGELOG.md#v321).

---

| **29.94 MiB** (`shuotts_v3.2.bin`) | **62.1×** 1T CPU · **8.73×** WASM | **0.88%** ZH · **1.90%** CS (Fair v2) | **11.9 ms** Cold Load |
| :---: | :---: | :---: | :---: |
| `31.6 MiB` full stack (`94.7%` pure model, `0` dicts) | **`+45%`** faster (2-step DiT) · `34–188×` faster than T4 GPU | Symmetric 14-system audit · beats `Qwen3-1.7B` (`1.81%`) | **`127 MB`** batch RSS (`72.3 MB` 1-utt) · **3W–2L–19T** blind A/B vs v3.1 |

**▶ [Run ShuoTTS v3.2.0 live in Chrome](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) · [ModelScope Studio](https://www.modelscope.cn/studios/greener/shuo-tts-demo)** — compiled to a **`1.00 MB` pure-Rust WebAssembly SIMD128 engine** running locally in your browser at **`8.73×`** real time (supports up to 10,000 characters, zero server, zero upload, zero ONNX Runtime).

**Jump to:** [Architecture](#architecture) · [Quickstart](#quickstart) · [Audio Samples](#samples) · [14-System Fair v2 Benchmarks](#evaluation) · [Footprint & Deployment](#footprint) · [Lineage & Legacy](#legacy) · [Limits & v3.3](#limits) · [中文摘要](#中文摘要)

![ShuoTTS v3.2.0, v3.1.0 & v3.0.0 Overview](figures/fig_v3_overview.png)

<a id="architecture"></a>
<a id="training"></a>
## Single-File Architecture (`shuotts_v3.2.bin` · `29.94 MiB` · 2-Step)

**`ShuoTTS v3.2.0`** packs three compact INT8 neural engines (`28.00M` params, `480` 64B-aligned tensors + `3` aux blobs, `default_steps=2`, `SHA256=d82f3ffc6a8a39b54bceae60b941079149a5a412147be9c55cd87f4cbf8e2125`) into one self-contained `mmap`-ready file:

![ShuoTTS v3.2.0 Single-File Architecture](figures/fig_architecture_v3.png)

![How 2-Step Frequency-Tapered Flow Matching Works](figures/fig_flow_matching_explainer.png)

- **Generalizable FST Normaliser + Shortcut-Free `NeuralG2P v3.2` + EN PG2P (`1.99M` · `4.64 MiB`)**: Reads technical filenames & operators (`shuotts_wasm.wasm + shuotts_v3.2.bin`, `=`, `!=`, `<=`, `>=`) via a finite-state grammar, resolves Mandarin polyphones and erhua per clause with Bayesian log-prior fusion (`92.28%` B1-gold, `97.33%` unseen Erhua, `227/227 = 100%` ZH Py↔Rust parity, zero hardcoded character blacklists), and separates adjacent vowels in spelled acronyms (`CER`, `WER`, `API`, `IEEE`) via a 10-line IPA rule.
- **2-Step Frequency-Tapered Flow-Matching DiT (`12.48M` · `12.19 MiB`)**: Dual-stream Hanzi + phoneme encoder with global RoPE duration locking, distilled from 8→2 straight Euler passes using frequency-tapered CFG (`1.7 → 1.0` above 3 kHz) and aligned frozen-Vocos Log-STFT loss. Cuts 4–12 kHz harshness (`−10.2% / −11.4%`) while jumping speed **`+45.4%`** (`42.7× → 62.1×`) and winning **`3–2–19`** over 4-step `v3.1.0` in blind human A/B (`22/24` win or tie).
- **Locked Untouched MIT `Vocos-24kHz` (`13.53M` · `13.04 MiB`)**: Per-channel Weight-Only INT8 quantization of official `charactr/vocos-mel-24khz` (`CAM++ 0.9895` vs FP32). Blind human A/B (`0–23–1`) showed small single-speaker Vocos fine-tuning introduces buzz, so official 100h MIT Vocos is permanently locked.
- **Zero-Copy Pure-Rust Runtime (`+84.7..+94.4 dB SI-SDR` parity)**: **`62.1×` 1T CPU** (M1 Pro Accelerate), **`8.73×` WASM SIMD128** (`+20.6%`), **`127 MB`** batch RSS (`72.3 MB` 1-utt), `11.9 ms` `mmap` load.

<a id="quickstart"></a>
## Quickstart

### Pure-Rust Single-File CLI (`0` Python · `0` Dicts · `0` GPL)

```bash
git clone https://github.com/green-dalii/shuo-tts && cd shuo-tts
cargo build --manifest-path native/Cargo.toml --release

# Mandarin, English, technical symbols, or code-switching — ONE file, zero --g2p needed:
./native/target/release/shuotts \
  --model shuotts_v3.2.bin \
  --text "网页端只加载 shuotts_wasm.wasm 1.0 MB + shuotts_v3.2.bin，数据零上传！" \
  --out out.wav

# Pure English:
./native/target/release/shuotts \
  --model shuotts_v3.2.bin --voice en \
  --text "The quick brown fox jumps over the lazy dog." \
  --out en.wav
```

**Zero-dependency Python (`scripts/shuotts.py`, stdlib `ctypes` only — works on bare `/usr/bin/python3`):**

```python
import sys; sys.path.insert(0, "scripts")
from shuotts import ShuoTTS

tts = ShuoTTS("shuotts_v3.2.bin")
tts.to_wav("这个 PR 我下午再 review 一下，订单金额 12,500 元。", "out.wav")
```

For C / C++ / Swift / Kotlin / Go embedding, link `libparadee_ffi` against `native/crates/paradee-ffi/include/paradee.h` (`g2p_path = NULL`). Legacy `v3.1.0`, `v3.0.0`, `v2.0.0` (`16.7 MiB` Rust 8M), and `v1.2.1` (`8.46 MB` ONNX) remain hosted in this repo for compatibility.

<a id="samples"></a>
## Audio Samples (`ShuoTTS v3.2.0` vs Legacy `v1.2.1`)

| Scenario | Text | ShuoTTS `v3.2.0` (24 kHz) | Legacy `v1.2.1` (`8.46 MB` ONNX) |
|---|---|---|---|
| Polyphone + CS | 你得做个称职的母亲，帮我 check 一下 latency！ | [▶ v3_polyphone.wav](samples/v3_polyphone.wav) | — |
| Daily Mandarin | 今天天气很好，我们一起去公园散步吧。 | [▶ v3_zh_invite.wav](samples/v3_zh_invite.wav) | [zh_invite.wav](samples/zh_invite.wav) |
| Meeting / Time | 会议改到明天下午三点，请提前十分钟到。 | [▶ v3_zh_meeting.wav](samples/v3_zh_meeting.wav) | [zh_meeting.wav](samples/zh_meeting.wav) |
| Numbers & Currency | 订单金额是 1,280 元，优惠后 999.5 元。 | [▶ v3_zh_numbers.wav](samples/v3_zh_numbers.wav) | [zh_numbers.wav](samples/zh_numbers.wav) |
| Code-Switch (Dev) | 这个 PR 我下午再 review 一下，CI 通过就 merge。 | [▶ v3_zh_mixed.wav](samples/v3_zh_mixed.wav) | [zh_mixed.wav](samples/zh_mixed.wav) |
| Code-Switch (Latency) | 把这个 API 的 latency 从 120 毫秒降到 80 毫秒。 | [▶ v3_cs_latency.wav](samples/v3_cs_latency.wav) | [cs_latency.wav](samples/cs_latency.wav) |
| Pure English | The quick brown fox jumps over the lazy dog. | [▶ v3_en_demo.wav](samples/v3_en_demo.wav) | [en_demo.wav](samples/en_demo.wav) |

<a id="evaluation"></a>
<a id="whats-new"></a>
## 14-System Public-400 Benchmarks (Fair Benchmark Protocol v2)

All **14 systems** (`v3.2.0`, `v3.1.0`, `v3.0.0`, `v2.0.0`, `v1.2.1`, 4 compact edge baselines on **Apple M1 Pro CPU**, and 5 modern `0.35B–1.9B` models on **NVIDIA Tesla T4 GPU, `BS=1`**) are evaluated symmetrically on the frozen **Public-400** set (`200 zh / 100 en / 100 cs`, Apache-2.0) using **Fair Benchmark Protocol v2** (`scripts/fair_eval.py`) so valid spoken variants and Whisper digit formatting never bias against rival models. Frozen historical `v1.x–v3.1.0` per-utterance JSONLs remain untouched in [`benchmarks/README.md`](benchmarks/README.md).

![Public-400 Executive Highlights Symmetric Fair v2 Heatmap Matrix](figures/fig_executive_heatmap.png)

![Public-400 14-System Visual Benchmark Scorecard](figures/fig_benchmark_scorecard.png)

![Full-stack size vs Mandarin accuracy across 14 systems](figures/fig_horizontal.png)

![Core Acoustic Model vs Front-End Formatting Across 14 Systems](figures/fig_core_vs_frontend.png)

<details>
<summary><b>Full 14-system Fair Benchmark Protocol v2 table (for verification & citation)</b></summary>

| System | Params | Model | Full Stack | Peak Memory | Load | Speed (1-stream) | zh Core ↓ (All / FE) | en WER ↓* | cs CER ↓ | cs EN recall ↑ | UTMOS22 EN ↑ | UTMOS22 ZH† |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **★ ShuoTTS `v3.2.0` (2-step `P8M2`)** | **28.0M** | **29.9 MiB** | **31.6 MiB** | **127 MB** (72.3 1-utt) | 11.9 ms | **62.1×** (1T CPU) | **0.93%** (0.88% / 0.68%) | 0.62% | **1.90%** | 0.921 | 4.02 | 3.37 |
| ShuoTTS `v3.1.0` (4-step `P8M2`) | 28.0M | 29.9 MiB | 31.6 MiB | 147 MB (63.8 1-utt) | 11.8 ms | 42.7× (1T CPU) | **0.88%** (0.79% / 0.46%) | 0.46% | 2.12% | **0.926** | 4.02 | 3.40 |
| ShuoTTS `v3.0.0` (4-step `P8M2`) | 28.0M | 29.9 MiB | 31.6 MiB | 147 MB (63.8 1-utt) | **11.6 ms** | 39.5× (1T CPU) | 0.98% (0.99% / 1.00%) | 0.62% | **1.81%** | 0.921 | 3.97 | 3.33 |
| Legacy `v2.0.0` (Rust 8M) | 7.9M | 7.8 MiB | **16.7 MiB** | **98 MB** (55.6 1-utt) | 15.4 ms | **76.6×** (1T CPU) | 1.91% (1.64% / 0.68%) | 0.08% | 2.50% | 0.899 | 4.34 | 3.60 |
| Legacy `v1.2.1` (ONNX) | 7.9M | 8.1 MiB | 374.7 MiB | 1,570 MB (567 zh) | 260 ms | 47.0× (2T CPU) | 1.58% (1.36% / 0.59%) | 0.08% | 2.84% | 0.877 | 4.33 | 3.59 |
| Kokoro-82M (fp32) | 82.0M | 624.1 MiB | 1,424.2 MiB | 4,120 MB | 3.18 s | 8.5× (CPU) | 1.13% (2.19% / 5.95%) | **0.00%** | 3.54% | 0.864 | **4.51** | 4.01 |
| Piper (VITS fp32, no CS) | 15.7M | 120.5 MiB | 268.9 MiB | 768 MB | 0.39 s | 39.0× (CPU) | 8.46% (10.03% / 15.57%) | 0.15% | n/a | n/a | 4.34 | 3.74 |
| PrimeTTS v2.1 (16 kHz) | 37.9M | 111.5 MiB | 1,595.6 MiB | 1,988 MB | 3.97 s | 17.2× (CPU) | 7.65% (8.62% / 12.08%) | 3.46% | 9.99% | 0.724 | 4.38 | 4.15 |
| MeloTTS (VITS + 2×BERT) | 51.9M | 396.1 MiB | 3,814.5 MiB | 5,166 MB | 2.99 s | 5.3× (CPU) | 3.86% (5.93% / 13.28%) | 0.77% | 12.43% | 0.633 | 3.91 | 2.86 |
| Qwen3-TTS-1.7B (`v3` teacher) | 1,916.7M | 4,310.8 MiB | 5,537.9 MiB | 6.0 GB + 8.3 GB VRAM | 19.47 s | 0.33× (T4 GPU) | 1.69% (1.81% / 2.22%) | 0.31% | 3.28% | 0.850 | 4.28 | 3.35 |
| Qwen3-TTS-0.6B | 905.8M | 2,382.6 MiB | 3,609.8 MiB | 4.4 GB + 6.5 GB VRAM | 2.68 s | 0.33× (T4 GPU) | 1.32% (1.47% / 1.98%) | 0.31% | 3.49% | 0.862 | 4.40 | 3.34 |
| VoxCPM1.5 (44.1 kHz) | 888.2M | 1,862.9 MiB | 3,089.2 MiB | 8.2 GB + 2.8 GB VRAM | 17.28 s | 0.83× T4 (0.19× CPU) | 1.35% (2.44% / 6.28%) | 0.23% | 1.87% | 0.897 | 4.21 | 3.19 |
| CosyVoice2-0.5B | 639.2M | 4,631.5 MiB | 6,525.0 MiB | 5.8 GB + 2.8 GB VRAM | 23.34 s | 0.90× (T4 GPU) | 1.91% (2.44% / 4.32%) | 0.62% | 10.86% | 0.603 | 4.42 | 3.44 |
| F5-TTS Base (no ZH TN) | 350.6M | 1,337.8 MiB | 2,564.1 MiB | 6.0 GB + 2.0 GB VRAM | 14.60 s | 1.83× (T4 GPU) | 1.54% (12.52% / 51.46%) | 0.31% | 4.28% | 0.833 | 4.01 | 3.27 |

*\*EN WER ceiling: Public-400 EN (100 short textbook sentences, 1,300 words, 0 digits/proper nouns) saturates near 0% (1 word = 0.08%; Kokoro 0.00%). †UTMOS22 (VoiceMOS-22, 16 kHz VITS-era) is unranked across architectures: adding 500 ms silence inflates the same clip by +0.35 MOS, and it scores 10%-CER Piper (3.74) & 8.6%-CER PrimeTTS (4.15) above 1.9B Qwen3 (3.35) & VoxCPM1.5 (3.19).*

</details>

<a id="footprint"></a>
## Footprint & Deployment Frontier

`ShuoTTS v3.2.0` puts **`94.7%` of its `31.6 MiB` full stack into pure model weights** (`45–206×` smaller disk, **`63–112×` lower RAM+VRAM** than `0.35B–1.9B` baselines) and cold-loads in **`11.9 ms`** (`1,636×` faster than `Qwen3-TTS-1.7B`):

![Full-stack footprint across all 14 systems](figures/fig_footprint.png)

![Memory-Accuracy Pareto Frontier and Cold-Start Load Latency](figures/fig_speed_memory_frontier.png)

<a id="legacy"></a>
## Evolution & Lineage (`Paradee-zh` → `ShuoTTS`)

- **`v1.0 – v1.2.1` (`Paradee-zh`, Python + ONNX)**: Distilled `Kokoro-82M-v1.1-zh` onto 8M `Paradee` (`7.885M` params, `8.46 MB` int8 ONNX), adding `zf_023`, B1 polyphone layer, and third-tone repair (`17.90% → 5.79%`).
- **`v2.0.0` (`Paradee-zh`, Pure-Rust 8M)**: Kept exact `v1.2` 8M weights (`P8M1`) and eliminated Python, ONNX Runtime, spaCy, and GPL (`16.7 MiB`, `76.6×` 1T).
- **`v3.0.0` (`ShuoTTS`, Single-File `P8M2`)**: Clean-slate replacement of teacher (`Qwen3-TTS-1.7B V7c`), front end (embedded neural `g2pO`), acoustic model (`S3-v2 Harmonic-Sharp` 4-step DiT), and vocoder (MIT `Vocos-24kHz`) in one `29.94 MiB` file (`0.99%` zh CER, `39.5×` 1T).
- **`v3.1.0` (`ShuoTTS`, Pure-Neural `NeuralG2P v3.1` + `S3-v3` Prosody + Kernel Opt)**: Joint neural polyphone + erhua frontend (`0` hardcoded character blacklists), `S3-v3` rhythm/erhua (`12W–0L–12T` blind A/B), and lossless SIMD/cache kernels (`0.79%` zh CER, `42.7×` 1T CPU, `7.24×` WASM).
- **`v3.2.0` (`ShuoTTS`, 2-Step Clean-Harmonic Flow Matching + Shortcut-Free Frontend)**: Generalizable FST structural TN, clause-scoped Bayesian `NeuralG2P v3.2`, acronym vowel-hiatus, and 4→2 step tapered-CFG Log-STFT DiT (`62.1×` 1T CPU, `8.73×` WASM, `127 MB` batch RSS, `0.88%` ZH / `1.90%` CS Fair v2, `3W–2L–19T` blind A/B vs `v3.1.0`).

<details>
<summary><b>Historical Continuity: Legacy v1.2 / v2.0 Held-Out 600 vs Kokoro-82M Teacher</b></summary>

| Metric | Student (`v1.2 / v2.0`) | Teacher (Kokoro-82M-v1.1-zh) |
|---|---:|---:|
| Mandarin CER (Paraformer-zh) ↓ | **8.49 %** | 8.84 % |
| English WER (Whisper large-v3) ↓ | **3.31 %** | 3.45 % |
| Code-switch CER (Whisper) ↓ | **3.79 %** | 5.75 % |
| Code-switch English-word recall ↑ | **0.8467** | 0.7983 |
| UTMOS22 zh ↑ | **3.57** | 3.95 |
| UTMOS22 en ↑ | **4.38** | 4.52 |
| UTMOS22 cs ↑ | **3.99** | 4.22 |
| Speaker similarity vs teacher (CAM++) ↑ | 0.9445 | — (self 0.9272) |

![Legacy v1.2/v2.0 quality against Kokoro teacher](figures/fig_heldout_vs_teacher.png)

</details>

<a id="bias-risks-and-limitations"></a>
<a id="limits"></a>
## Uses, Honest Limits & `v3.3+` Roadmap

- **Ideal for**: Offline desktop, mobile, embedded, server CPU, and browser WASM Mandarin + English + code-switching where **`29.9 MiB` single-file packaging**, **`62.1×` 1T speed**, **`127 MB` batch / `72.3 MB` 1-utt RAM**, determinism, and **0 GPL** matter.
- **Out of scope**: Voice cloning, multi-speaker dialogue, singing, emotional control, languages beyond Mandarin and English. On English naturalness & WER, `Kokoro-82M` (`4.51 UTMOS / 0.00%*`), `CosyVoice2` (`4.42`), `Qwen3` (`4.28–4.40 / 0.31%`), and `VoxCPM1.5` (`4.21 / 0.23%`) beat single-voice `v3.2.0` (`4.02 / 0.62%`).
- **Evaluation caveats (Issues `#19` & `#20`)**: `Public-400` EN (100 short textbook sentences, 1,300 words) saturates near 0% (`1 word = 0.08%`); `Public-400` ZH packs 22% (44/200) frontend number/symbol rows, and single-ASR CER measures intelligibility rather than naturalness (and can invert on natural erhua). External `Seed-TTS-Eval` + Dual-ASR + `NISQA` (`NOI/DIS/COL`) is being added as Benchmark v3 (`#20`).
- **No fabricated human MOS**: Blind preference tests only (`v3.2.0` vs `v3.1.0`: **`3W–2L–19T`** across 24 scenarios, RMS `-23 dBFS`); UTMOS22 is shown as an unranked reference only (16 kHz VITS & silence-padding bias `+0.35 MOS`, ranking 10%-CER Piper above 1.9B Qwen3/VoxCPM).
- **`v3.3+` roadmap** (GitHub Issues `#6`–`#8`, `#10`–`#15`, `#20`): Benchmark v3 (`Seed-TTS-Eval` + `NISQA`, `#20`), intra-sentence chunked streaming (`TTFA ≤ 80 ms`, `#6`), ultra-light multi-voice (`#7`), explicit pause/style tags (`#8`), integer dot-product SIMD GEMM (`#11`), English timbre/plosive clarity (`#12`), and `pip`/`npm`/Homebrew distribution (`#14`).

<a id="license-and-attribution"></a>
## Licence, Attribution & Citation

- **ShuoTTS `v3.2.0` (`shuotts_v3.2.bin` + pure-Rust runtime): Apache-2.0, with MIT `Vocos-24kHz` vocoder weights — zero GPL.**
- **Credits**: `Qwen3-TTS-1.7B` (Apache-2.0), `Vocos` (MIT, Hubert Siuzdak), and legacy `v1–v2` lineage `Paradee` (Apache-2.0, Sahil Mahendrakar) & `Kokoro-82M-v1.1-zh` (Apache-2.0).

```bibtex
@software{shuotts_2026,
  title   = {ShuoTTS: Single-File Pure-Rust Bilingual (Mandarin + English) Edge TTS},
  author  = {the ShuoTTS authors},
  year    = {2026},
  version = {3.2.1},
  url     = {https://github.com/green-dalii/shuo-tts}
}
```

---

## 中文摘要

**ShuoTTS `v3.2.0`**（由 `Paradee-zh` 全面架构换代独立而来）将**泛化 FST 结构符号分词 + 去捷径纯神经前端 `NeuralG2P v3.2`（`1.99M` INT8，分句贝叶斯融合 + 通用缩写元音连缀隔离，零硬编码黑名单）+ 2 步频带渐变流匹配 DiT（`12.48M`，由 `Qwen3-TTS-1.7B V7c` 蒸馏）+ 原版锁定 MIT `Vocos-24kHz`（`13.53M`）**装进**单个 `29.94 MiB` 的 `shuotts_v3.2.bin`**，配合纯 Rust 零拷贝引擎（全栈 **`31.6 MiB`**、**`94.7%` 纯模型本体**，零外挂词典、零 Python、零 ONNX Runtime、零 GPL）。

- **Public-400 全 14 系统 Fair Benchmark Protocol v2 对称公平实测**：普通话 CER **`0.88%`**（micro `0.79%`、核心 `0.93%`，显著胜过 `Qwen3-1.7B 1.81%`、`Qwen3-0.6B 1.47%`、`VoxCPM1.5 2.44%` 与 `Kokoro 2.19%`），混读 CER 压至 **`1.90%`**（优于 `v3.1.0` 的 `2.12%`，英文词召回 `92.1%`），英文 WER `0.62%`；24 场景双盲对比 4 步 `v3.1.0` 达成 **`3 胜 2 负 19 平`**；单核 CPU 飙升至 **`62.1×`**（`+45%`，比 T4 GPU 大模型快 `34–188×`），浏览器 WASM SIMD128 单核 **`8.73×`**（`+20.6%`，支持最长 10,000 字），冷加载 **`11.9 ms`**，400 句批峰值内存降至 **`127 MB`**（单句 `72.3 MB`）。
- **入口**：[GitHub 中文 README](https://github.com/green-dalii/shuo-tts/blob/main/README.zh-CN.md) · [浏览器 WASM 在线试听](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) · [ModelScope 模型卡](https://www.modelscope.cn/models/greener/shuo-tts) · [ModelScope 创空间](https://www.modelscope.cn/studios/greener/shuo-tts-demo) · [中英七章交互式图解导览](https://green-dalii.github.io/shuo-tts/zh-CN/)
