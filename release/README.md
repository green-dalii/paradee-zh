---
license: apache-2.0
language:
  - zh
  - en
library_name: onnx
pipeline_tag: text-to-speech
pretty_name: ShuoTTS v3.1.0 — 29.9 MiB Single-File Pure-Rust Bilingual TTS (Mandarin + English)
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
  - name: ShuoTTS-v3.1.0
    results:
      - task:
          type: text-to-speech
          name: Text-to-Speech
        dataset:
          name: ShuoTTS Public-400 (200 Mandarin / 100 English / 100 code-switch)
          type: shuotts-public-400
        metrics:
          - type: cer
            value: 0.79
            name: Mandarin CER ↓ (ShuoTTS v3.1.0, Paraformer-zh)
          - type: wer
            value: 0.54
            name: English WER ↓ (ShuoTTS v3.1.0, Whisper large-v3)
          - type: cer
            value: 2.79
            name: Code-switch CER ↓ (ShuoTTS v3.1.0, Whisper large-v3)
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
  <source media="(prefers-color-scheme: dark)" srcset="brand/hero-dark.jpg">
  <source media="(prefers-color-scheme: light)" srcset="brand/hero-light.jpg">
  <img alt="ShuoTTS · 说 — 29.9 MiB Single-File Pure-Rust Bilingual TTS" src="brand/hero-light.jpg" width="100%">
</picture>

# ShuoTTS · 说 `v3.1.0`

**Single-file `29.94 MiB` pure-Rust bilingual (Mandarin + English + code-switching) edge TTS.**  
*No Python · No ONNX Runtime · No external dictionaries · No GPL*

**English** · [中文摘要](#中文摘要) · [GitHub Repo](https://github.com/green-dalii/shuo-tts) · [Interactive 7-Chapter Guide](https://green-dalii.github.io/shuo-tts/)

[![Live WASM Demo](https://img.shields.io/badge/%F0%9F%A4%97%20Live%20Demo-ShuoTTS%20v3.1%20WASM%20SIMD128-0b6e61.svg?style=flat-square)](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)
[![GitHub](https://img.shields.io/github/stars/green-dalii/shuo-tts?style=flat-square&label=GitHub&logo=github&color=16202a)](https://github.com/green-dalii/shuo-tts)
[![CI](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml)
[![v3.1.0: 29.9 MiB](https://img.shields.io/badge/v3.1.0-29.9%20MiB%20single%20file-0b6e61.svg?style=flat-square)](https://huggingface.co/greenerdalii/shuo-tts)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0%20%7C%200%20GPL-52606d.svg?style=flat-square)](https://github.com/green-dalii/shuo-tts/blob/main/LICENSE)

</div>

---

| **29.94 MiB** (`shuotts_v3.1.bin`) | **#1 / 12** Mandarin & CS Recall | **42.7×** 1T CPU · **7.24×** WASM | **11.8 ms** Cold Load |
| :---: | :---: | :---: | :---: |
| `31.6 MiB` full stack (`94.7%` pure model, `0` dicts) | **`0.79%`** zh (`0.88%` core) · **`0.54%`** en · **`92.6%`** CS recall | `23–129×` faster than `0.35B–1.9B` models on T4 GPU | **`63.8 MB`** 1-utt RSS · blind A/B **12–0–12** vs v3.0 |

**▶ [Run ShuoTTS v3.1.0 live in Chrome](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)** — compiled to a **`1.01 MB` pure-Rust WebAssembly SIMD128 engine** running locally in your browser at `7.24×` real time (supports up to 10,000 characters, zero server, zero ONNX Runtime).

**Jump to:** [Architecture](#architecture) · [Quickstart](#quickstart) · [Audio Samples](#samples) · [12-System Benchmarks](#evaluation) · [Footprint & Deployment](#footprint) · [Lineage & Legacy](#legacy) · [Limits & v3.2](#limits) · [中文摘要](#中文摘要)

![ShuoTTS v3.1.0 Overview](figures/fig_v3_overview.png)

<a id="architecture"></a>
<a id="training"></a>
## Single-File Architecture (`shuotts_v3.1.bin` · `29.94 MiB`)

**`ShuoTTS v3.1.0`** packs three compact INT8 neural engines (`28.00M` params, `480` 64B-aligned tensors + `3` aux blobs, `SHA256=03899e686ebb337793e3832f850baa1e371121f32d32f079e4212ea7ecaf0ef4`) into one self-contained `mmap`-ready file:

![ShuoTTS v3.1.0 Single-File Architecture](figures/fig_architecture_v3.png)

![How 4-Step Harmonic-Sharp Flow Matching Works](figures/fig_flow_matching_explainer.png)

- **Embedded Pure-Neural `NeuralG2P v3.1` + EN PG2P (`1.99M` · `4.64 MiB`)**: 4-layer INT8 RoPE Conformer jointly resolving Mandarin polyphones and erhua directly from full-sentence context (`97.84%` CPP-test, `93.33%` unseen Erhua generalization, zero hardcoded character blacklists) + `165.7 KB` gzip compounds + `2.40 MB` EN PG2P with lexicon-guarded CamelCase splitting (`0` `jieba`, `pypinyin`, `spaCy`, or `espeak`).
- **4-Step Flow-Matching DiT (`S3-v3 Prosody + Harmonic-Sharp`, `12.48M` · `12.19 MiB`)**: Dual-stream Hanzi + phoneme encoder, global RoPE duration & natural-rhythm predictor with real erhua `'R'` acoustic alignment, and 4-step CFG=`1.7` rectified-flow DiT distilled from Apache-2.0 `Qwen3-TTS-1.7B` (`V7c_SelfBoot_L`). Blind A/B vs `v3.0.0` (24 scenarios, RMS-matched): **`12 wins, 0 losses, 12 ties`** ($p = 0.00024$).
- **Official MIT `Vocos-24kHz` (`13.53M` · `13.04 MiB`)**: Per-channel Weight-Only INT8 quantization of `charactr/vocos-mel-24khz` (`93.75 Hz` 100-Mel → 24 kHz, `CAM++ 0.9895` vs FP32).
- **Lossless Rust Engine Kernels (`SI-SDR = +83.91 dB`)**: Zero-alloc small-vector cache, branchless vectorizable fast-exp GELU/Softmax, and reusable scratch buffers — **`42.7×` 1T CPU** (Accelerate), **`13.2×` 1T portable ARM64** (`+14.8%`), **`7.24×` WASM SIMD128** (`+20.7%`).

<a id="quickstart"></a>
## Quickstart

### Pure-Rust Single-File CLI (`0` Python · `0` Dicts · `0` GPL)

```bash
git clone https://github.com/green-dalii/shuo-tts && cd shuo-tts
cargo build --manifest-path native/Cargo.toml --release

# Mandarin, English, or code-switching — ONE file, zero --g2p needed:
./native/target/release/shuotts \
  --model shuotts_v3.1.bin \
  --text "你得做个称职的母亲，帮我 check 一下 latency！" \
  --out out.wav

# Pure English:
./native/target/release/shuotts \
  --model shuotts_v3.1.bin --voice en \
  --text "The quick brown fox jumps over the lazy dog." \
  --out en.wav
```

**Zero-dependency Python (`scripts/shuotts.py`, stdlib `ctypes` only — works on bare `/usr/bin/python3`):**

```python
import sys; sys.path.insert(0, "scripts")
from shuotts import ShuoTTS

tts = ShuoTTS("shuotts_v3.1.bin")
tts.to_wav("这个 PR 我下午再 review 一下，订单金额 12,500 元。", "out.wav")
```

For C / C++ / Swift / Kotlin / Go embedding, link `libparadee_ffi` against `native/crates/paradee-ffi/include/paradee.h` (`g2p_path = NULL`). Legacy `v3.0.0`, `v2.0.0` (`16.7 MiB` Rust 8M), and `v1.2.1` (`8.46 MB` ONNX) remain hosted in this repo for compatibility.

<a id="samples"></a>
## Audio Samples (`ShuoTTS v3.1.0` vs Legacy `v1.2.1`)

| Scenario | Text | ShuoTTS `v3.1.0` (24 kHz) | Legacy `v1.2.1` (`8.46 MB` ONNX) |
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
## 12-System Public-400 Benchmarks (Edge CPU vs `0.35B–1.9B` GPU)

Fixed public 400-sentence set (`200 zh / 100 en / 100 cs`, Apache-2.0) scored by identical local ASR (`Paraformer-zh` + `Whisper large-v3`). Compact edge arms ran on **Apple M1 Pro CPU**; modern `0.35B–1.9B` baselines ran on **NVIDIA Tesla T4 GPU (`BS=1`)** (`VoxCPM1.5` also calibrated on M1 Pro CPU at `0.194×` RT / `5,016 MB` RSS). All per-utterance JSONLs live in [`benchmarks/README.md`](benchmarks/README.md).

![Public-400 Executive Highlights Heatmap Matrix](figures/fig_executive_heatmap.png)

![Public-400 12-System Visual Benchmark Scorecard](figures/fig_benchmark_scorecard.png)

![Full-stack size vs Mandarin accuracy across 12 systems](figures/fig_horizontal.png)

![Core Acoustic Model vs Front-End Formatting Across 12 Systems](figures/fig_core_vs_frontend.png)

<details>
<summary><b>Full 12-system numerical table (for verification & citation)</b></summary>

| System | Params | Model | Full Stack | Peak Memory | Load | Speed (1-stream) | zh CER ↓ (core) | en WER ↓ | cs CER ↓ | cs EN recall ↑ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **★ ShuoTTS `v3.1.0` (Rust `P8M2`)** | **28.0M** | **29.9 MiB** | **31.6 MiB** | **147 MB** (63.8 1-utt) | 11.8 ms | **42.7×** (1T CPU) | **0.79%** (**0.88%**) | 0.54% | 2.79% | **0.926** |
| ShuoTTS `v3.0.0` (Rust `P8M2`) | 28.0M | 29.9 MiB | 31.6 MiB | 147 MB (63.8 1-utt) | **11.6 ms** | 39.5× (1T CPU) | 0.99% (0.98%) | 0.78% | **2.71%** | 0.921 |
| Legacy `v2.0.0` (Rust 8M) | 7.9M | 7.8 MiB | **16.7 MiB** | **98 MB** (55.6 1-utt) | 15.4 ms | **76.6×** (1T CPU) | 1.64% (1.91%) | **0.16%** | 3.36% | 0.899 |
| Legacy `v1.2.1` (ONNX) | 7.9M | 8.1 MiB | 374.7 MiB | 1,570 MB (567 zh) | 260 ms | 47.0× (2T CPU) | 1.36% (1.58%) | **0.16%** | 3.70% | 0.877 |
| Kokoro-82M (fp32) | 82.0M | 624.1 MiB | 1,424.2 MiB | 4,120 MB | 3.18 s | 8.5× (CPU) | 2.34% (1.13%) | **0.08%** | 4.40% | 0.864 |
| Piper (VITS fp32, no CS) | 15.7M | 120.5 MiB | 268.9 MiB | 768 MB | 0.39 s | 39.0× (CPU) | 10.35% (8.46%) | 0.23% | n/a | n/a |
| PrimeTTS v2.1 (16 kHz) | 37.9M | 111.5 MiB | 1,595.6 MiB | 1,988 MB | 3.97 s | 17.2× (CPU) | 8.88% (7.65%) | 3.81% | 10.73% | 0.724 |
| MeloTTS (VITS + 2×BERT) | 51.9M | 396.1 MiB | 3,814.5 MiB | 5,166 MB | 2.99 s | 5.3× (CPU) | 6.24% (3.86%) | 0.85% | 13.05% | 0.633 |
| Qwen3-TTS-1.7B (`v3` teacher) | 1,916.7M | 4,310.8 MiB | 5,537.9 MiB | 6.0 GB + 8.3 GB VRAM | 19.47 s | 0.33× (T4 GPU) | 2.10% (1.69%) | 0.39% | 4.15% | 0.850 |
| Qwen3-TTS-0.6B | 905.8M | 2,382.6 MiB | 3,609.8 MiB | 4.4 GB + 6.5 GB VRAM | 2.68 s | 0.33× (T4 GPU) | 1.63% (1.32%) | 0.39% | 4.35% | 0.862 |
| VoxCPM1.5 (44.1 kHz) | 888.2M | 1,862.9 MiB | 3,089.2 MiB | 8.2 GB + 2.8 GB VRAM | 17.28 s | 0.83× T4 (0.19× CPU) | 2.54% (1.35%) | 0.31% | 2.73% | 0.897 |
| CosyVoice2-0.5B | 639.2M | 4,631.5 MiB | 6,525.0 MiB | 5.8 GB + 2.8 GB VRAM | 23.34 s | 0.90× (T4 GPU) | 2.51% (1.90%) | 0.70% | 11.66% | 0.603 |
| F5-TTS Base (no ZH TN) | 350.6M | 1,337.8 MiB | 2,564.1 MiB | 6.0 GB + 2.0 GB VRAM | 14.60 s | 1.83× (T4 GPU) | 12.51% (1.54%) | 0.39% | 4.75% | 0.833 |

</details>

<a id="footprint"></a>
## Footprint & Deployment Frontier

`ShuoTTS v3.1.0` puts **`94.7%` of its `31.6 MiB` full stack into pure model weights** (`45–206×` smaller disk, `55–97×` lower RAM+VRAM than `0.35B–1.9B` baselines) and cold-loads in **`11.8 ms`** (`1,657×` faster than `Qwen3-TTS-1.7B`):

![Full-stack footprint across all 12 systems](figures/fig_footprint.png)

![Memory-Accuracy Pareto Frontier and Cold-Start Load Latency](figures/fig_speed_memory_frontier.png)

<a id="legacy"></a>
## Evolution & Lineage (`Paradee-zh` → `ShuoTTS`)

- **`v1.0 – v1.2.1` (`Paradee-zh`, Python + ONNX)**: Distilled `Kokoro-82M-v1.1-zh` onto 8M `Paradee` (`7.885M` params, `8.46 MB` int8 ONNX), adding `zf_023`, B1 polyphone layer, and third-tone repair (`17.90% → 5.79%`).
- **`v2.0.0` (`Paradee-zh`, Pure-Rust 8M)**: Kept exact `v1.2` 8M weights (`P8M1`) and eliminated Python, ONNX Runtime, spaCy, and GPL (`16.7 MiB`, `76.6×` 1T).
- **`v3.0.0` (`ShuoTTS`, Single-File `P8M2`)**: Clean-slate replacement of teacher (`Qwen3-TTS-1.7B V7c`), front end (embedded neural `g2pO`), acoustic model (`S3-v2 Harmonic-Sharp` 4-step DiT), and vocoder (MIT `Vocos-24kHz`) in one `29.94 MiB` file (`0.99%` zh CER, `39.5×` 1T).
- **`v3.1.0` (`ShuoTTS`, Pure-Neural `NeuralG2P v3.1` + `S3-v3` Prosody + Kernel Opt)**: Joint neural polyphone + erhua frontend (`97.84%` CPP, `93.33%` unseen Erhua, 0 hardcoded character blacklists), `S3-v3` natural rhythm/erhua acoustics (`12W–0L–12T` blind A/B vs `v3.0.0`), and lossless SIMD/cache kernels (`0.79%` zh CER, `0.54%` en WER, `42.7×` 1T CPU, `7.24×` WASM).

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
## Uses, Honest Limits & `v3.2.0` Roadmap

- **Ideal for**: Offline desktop, mobile, embedded, server CPU, and browser WASM Mandarin + English + code-switching where **`29.9 MiB` single-file packaging**, **`<65 MB` 1-utt RAM**, **`0.79%` Mandarin CER**, **`42.7×` 1T speed**, determinism, and **0 GPL** matter.
- **Out of scope**: Voice cloning, multi-speaker dialogue, singing, emotional control, languages beyond Mandarin and English. Large `0.35B–1.9B` models lead pure English WER (`0.31–0.39%` vs `0.54%`) and `VoxCPM1.5` edges out CS CER (`2.73%` vs `2.79%`) while offering zero-shot cloning.
- **No fabricated human MOS**: Blind preference tests only (`v3.1.0` vs `v3.0.0`: `12W–0L–12T`, $p = 0.00024$); UTMOS22 is monotone in silence (`r = +0.977`).
- **`v3.2.0` roadmap** (tracked on GitHub Issues `#5`–`#8`): 4→2-step MeanFlow/Shortcut distillation (`#5`), true chunked streaming with `≤80 ms` TTFA (`#6`), lightweight multi-voice expansion (`#7`), and explicit pause / paralinguistic control tags (`#8`).

<a id="license-and-attribution"></a>
## Licence, Attribution & Citation

- **ShuoTTS `v3.1.0` (`shuotts_v3.1.bin` + pure-Rust runtime): Apache-2.0, with MIT `Vocos-24kHz` vocoder weights — zero GPL.**
- **Credits**: `Qwen3-TTS-1.7B` (Apache-2.0), `Vocos` (MIT, Hubert Siuzdak), and legacy `v1–v2` lineage `Paradee` (Apache-2.0, Sahil Mahendrakar) & `Kokoro-82M-v1.1-zh` (Apache-2.0).

```bibtex
@software{shuotts_2026,
  title   = {ShuoTTS: Single-File Pure-Rust Bilingual (Mandarin + English) Edge TTS},
  author  = {the ShuoTTS authors},
  year    = {2026},
  version = {3.1.0},
  url     = {https://github.com/green-dalii/shuo-tts}
}
```

---

## 中文摘要

**ShuoTTS `v3.1.0`**（由 `Paradee-zh` 全面架构换代独立而来）将**内嵌纯神经注音 `NeuralG2P v3.1`（`1.99M` INT8 Conformer，联合解决多音字与儿化音，零硬编码规则，零 `jieba`/`pypinyin`）+ 4 步 `S3-v3` 韵律增强流匹配 DiT（`12.48M`，由 `Qwen3-TTS-1.7B V7c` 蒸馏）+ 原版 MIT `Vocos-24kHz`（`13.53M`）**装进**单个 `29.94 MiB` 的 `shuotts_v3.1.bin`**，配合纯 Rust 零拷贝引擎（全栈仅 **`31.6 MiB`**，**`94.7%` 纯模型本体**，无需外挂词典、无需 Python、无需 ONNX Runtime、零 GPL）。

- **Public-400 12 系统实测（含 0.35B–1.9B 大模型）**：普通话 CER **`0.79%`（核心 `0.88%`、格式 `0.45%`）** 与混读英文词召回 **`0.926`** 均列第 1，英文 WER 降至 **`0.54%`**，混读 CER **`2.79%`**（端侧第 1）；24 句双盲试听对比 `v3.0.0` 达成 **`12 胜 0 负 12 平`**（$p = 0.00024$）；单核 CPU **`42.7×`**（比大模型在 T4 GPU 上快 `23–129×`），Chrome 纯 Rust WASM SIMD128 单核 **`7.24×`**（`+20.7%`，支持最长 10,000 字），冷加载 **`11.8 ms`**，单句峰值 **`63.8 MB` RSS**。
- **入口**：[GitHub 中文 README](https://github.com/green-dalii/shuo-tts/blob/main/README.zh-CN.md) · [浏览器 WASM 在线试听](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) · [中英七章交互式图解导览](https://green-dalii.github.io/shuo-tts/zh-CN/)
