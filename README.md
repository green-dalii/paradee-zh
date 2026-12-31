<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="release/brand/hero-dark.jpg">
  <source media="(prefers-color-scheme: light)" srcset="release/brand/hero-light.jpg">
  <img alt="ShuoTTS · 说 — 29.9 MiB Pure-Rust Offline Bilingual TTS" src="release/brand/hero-light.jpg" width="100%">
</picture>

# ShuoTTS · 说

**Offline Mandarin, English, and code-switching TTS in one `29.9 MiB` pure-Rust file.**  
*No Python · No ONNX Runtime · No external dictionaries · No GPL*

**English** · [简体中文](README.zh-CN.md) · [Interactive 7-Chapter Guide](https://green-dalii.github.io/shuo-tts/) · [Live Browser WASM Demo](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)

[![Release: v3.1.0](https://img.shields.io/badge/release-v3.1.0-0b6e61.svg?style=flat-square)](https://github.com/green-dalii/shuo-tts/releases/tag/v3.1.0)
[![HF Model](https://img.shields.io/badge/%F0%9F%A4%97%20Model-greenerdalii%2Fshuo--tts-0b6e61.svg?style=flat-square)](https://huggingface.co/greenerdalii/shuo-tts)
[![HF Space](https://img.shields.io/badge/%F0%9F%A4%97%20Live%20Demo-WASM%20SIMD128-197a4b.svg?style=flat-square)](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)
[![Guide](https://img.shields.io/badge/Guide-7%20Chapters%20(EN%2F%E4%B8%AD%E6%96%87)-2d8a61.svg?style=flat-square)](https://green-dalii.github.io/shuo-tts/)
[![CI](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0%20%7C%200%20GPL-52606d.svg?style=flat-square)](LICENSE)

</div>

---

| **29.9 MiB** single file | **#1 / 12** Mandarin & CS Recall | **42.7×** on 1 CPU core | **11.8 ms** cold load |
| :---: | :---: | :---: | :---: |
| `31.6 MiB` full stack (`94.7%` model, `0` dicts) | **`0.79%`** zh (`0.88%` core) · **`0.54%`** en · **`92.6%`** CS recall | **`7.24×`** in WASM SIMD128 (`+20.7%`) · `23–129×` faster than T4 GPU | **`63.8 MB`** 1-utt RSS · blind A/B **12–0–12** vs v3.0 |

**`ShuoTTS v3.1.0`** (evolved from `Paradee-zh v1–v2` into a clean-slate architecture) packs the entire bilingual speech pipeline into one memory-mapped file (`shuotts_v3.1.bin`, `28.0M` INT8 parameters): a pure-neural Mandarin polyphone & erhua reader (`NeuralG2P v3.1`), a prosody-refined 4-step Flow-Matching acoustic model distilled from `Qwen3-TTS-1.7B`, and the MIT `Vocos-24kHz` vocoder.

On our fixed **12-system Public-400 benchmark** (edge CPU engines alongside modern `0.35B–1.9B` models on GPU), it ranks **#1 on Mandarin CER (`0.79%`), core Mandarin CER (`0.88%`), formatting CER (`0.45%`), and code-switch English-word recall (`92.6%`)** at **`1/68` the parameters** and **`1/81–1/206` the disk footprint** — while winning **`12–0–12`** ($p = 0.00024$) against `v3.0.0` in blind listening.

![ShuoTTS v3.1.0 vs Legacy v2.0.0 & v1.2.1 Executive Overview](release/figures/fig_v3_overview.png)

---

## Inside `shuotts_v3.1.bin` (`29.94 MiB`)

Most "lightweight" open-source TTS releases quote only a raw checkpoint while pulling in **250 MiB – 3.4 GiB** of Python, PyTorch, BERT prosody models, `jieba`/`pypinyin`, `spaCy`, and GPL `espeak-ng`. **ShuoTTS v3.1.0** bundles every stage into one 64-byte-aligned binary executed directly in pure Rust — on native CPUs or inside a browser Web Worker:

![ShuoTTS v3.1.0 Single-File Architecture](release/figures/fig_architecture_v3.png)

- **Embedded Pure-Neural `NeuralG2P v3.1` + EN PG2P (`1.99M` · `4.64 MiB`)** — A 4-layer INT8 RoPE Conformer reads full sentence context in `<1 ms` (`97.84%` CPP-test, `93.33%` unseen Erhua generalization) to resolve both Mandarin polyphones (`你得=děi`, `称职=chèn`, `调好=tiáo`) and true erhua (`花儿`, `玩儿`, `一点儿`) with **zero hardcoded character blacklists**, plus lexicon-guarded CamelCase splitting (`ShuoTTS`, `FastAPI`) and technical TN (`Public-400`, `Llama-3.1-8B`, `5×`). No `jieba`, `pypinyin`, `spaCy`, `espeak-ng`, or separate `--g2p` dictionary file.
- **4-Step Flow-Matching DiT (`S3-v3 Prosody + Harmonic-Sharp`, `12.48M` · `12.19 MiB`)** — Reads both Hanzi characters and phonemes, plans every syllable duration and natural pause up front with global RoPE attention, then generates 100-bin Mel spectrograms in 4 straight Euler steps (`CFG=1.7` distilled) with real retroflex erhua `'R'` acoustics — winning **`12–0–12`** over `v3.0.0` in blind A/B.
- **MIT `Vocos-24kHz` Vocoder (`13.53M` · `13.04 MiB`)** — Untouched ConvNeXt-iSTFT weights quantized per-channel to INT8 (`CAM++ 0.9895` vs FP32), synthesizing clean 24 kHz audio through pure-Rust `realfft` without metallic buzz.
- **Lossless Zero-Copy Pure-Rust Runtime (`1.68 MiB` CLI / `1.01 MB` WASM)** — `11.8 ms` `mmap` startup, small-vector cache + branchless fast-exp GELU/Softmax + reusable scratch buffers (`SI-SDR = +83.91 dB`), achieving **`42.7×` 1T** on macOS Accelerate, **`13.2×` 1T** portable Rust (`+14.8%`), **`7.24×`** WASM SIMD128 (`+20.7%`), C ABI (`libparadee_ffi`), and bare-Python `ctypes` wrapper.

### Why 4-Step Non-Autoregressive Flow Matching Avoids Speech-LM Hallucinations

Autoregressive speech LMs (`Qwen3-TTS`, `VoxCPM1.5`, `CosyVoice2`) emit audio one token at a time and can occasionally loop or garble dense numbers and currency (`245万元 → 两千四百五十元分分`). `ShuoTTS v3.1.0` locks every syllable's exact frame length before generation starts, then refines all frames in parallel over **4 straight Euler steps** — making repetition loops structurally impossible while running **`23–129×` faster on 1 CPU core than `0.35B–1.9B` models on an NVIDIA T4 GPU**:

![How 4-Step Harmonic-Sharp Flow Matching Works](release/figures/fig_flow_matching_explainer.png)

---

## Audio Samples & Live Browser Demo

▶ **[Try ShuoTTS v3.1.0 live in your browser (Pure-Rust WASM SIMD128 · `7.24×` RT · up to 10,000 chars · Zero Server)](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)** — or listen to pre-rendered 24 kHz samples comparing `ShuoTTS v3.1.0` against legacy `v1.2.1`:

| Scenario | Input Text | ShuoTTS `v3.1.0` (24 kHz) | Legacy `v1.2.1` |
|---|---|---|---|
| **Polyphone + Code-Switch** | 你得做个称职的母亲，帮我 check 一下 latency！ | [▶ v3_polyphone.wav](release/samples/v3_polyphone.wav) | — |
| **Daily Mandarin** | 今天天气很好，我们一起去公园散步吧。 | [▶ v3_zh_invite.wav](release/samples/v3_zh_invite.wav) | [zh_invite.wav](release/samples/zh_invite.wav) |
| **Meeting / Time** | 会议改到明天下午三点，请提前十分钟到。 | [▶ v3_zh_meeting.wav](release/samples/v3_zh_meeting.wav) | [zh_meeting.wav](release/samples/zh_meeting.wav) |
| **Numbers & Currency** | 订单金额是 1,280 元，优惠后 999.5 元。 | [▶ v3_zh_numbers.wav](release/samples/v3_zh_numbers.wav) | [zh_numbers.wav](release/samples/zh_numbers.wav) |
| **Code-Switch (Dev)** | 这个 PR 我下午再 review 一下，CI 通过就 merge。 | [▶ v3_zh_mixed.wav](release/samples/v3_zh_mixed.wav) | [zh_mixed.wav](release/samples/zh_mixed.wav) |
| **Code-Switch (Metrics)** | 把这个 API 的 latency 从 120 毫秒降到 80 毫秒。 | [▶ v3_cs_latency.wav](release/samples/v3_cs_latency.wav) | [cs_latency.wav](release/samples/cs_latency.wav) |
| **Pure English** | The quick brown fox jumps over the lazy dog. | [▶ v3_en_demo.wav](release/samples/v3_en_demo.wav) | [en_demo.wav](release/samples/en_demo.wav) |

---

## Quickstart

### 1. Single-File Pure-Rust CLI (Recommended — No Python, No Dicts, No GPL)

Download `shuotts_v3.1.bin` (`29.94 MiB`) from [Hugging Face](https://huggingface.co/greenerdalii/shuo-tts) or [GitHub Releases](https://github.com/green-dalii/shuo-tts/releases/tag/v3.1.0):

```bash
git clone https://github.com/green-dalii/shuo-tts && cd shuo-tts
cargo build --manifest-path native/Cargo.toml --release

# Mandarin, English, or in-sentence code-switching — one file, no --g2p needed:
./native/target/release/shuotts \
  --model shuotts_v3.1.bin \
  --text "你得做个称职的母亲，帮我 check 一下 latency！" \
  --out out.wav

# Pure English (same unified studio voice):
./native/target/release/shuotts \
  --model shuotts_v3.1.bin --voice en \
  --text "ShuoTTS runs in thirty megabytes of pure Rust with zero Python dependencies." \
  --out en.wav
```

### 2. Zero-Dependency Python (`stdlib ctypes` only — works on bare `/usr/bin/python3`)

```python
import sys; sys.path.insert(0, "scripts")
from shuotts import ShuoTTS

tts = ShuoTTS("shuotts_v3.1.bin")
tts.to_wav("这个 PR 我下午再 review 一下，订单金额 12,500 元。", "out.wav")
```

For **C / C++ / Swift / Kotlin / Go**, link `libparadee_ffi` against [`native/crates/paradee-ffi/include/paradee.h`](native/crates/paradee-ffi/include/paradee.h) (`g2p_path = NULL`). See [`native/README.md`](native/README.md) and [`docs/en/quickstart.md`](docs/en/quickstart.md) for streaming PCM, WASM builds, and legacy `v2.0.0` (`16.7 MiB` ultra-compact 8M) / `v1.2.1` (ONNX) tracks.

<details>
<summary><b>Compare all three delivery tracks (v3.1.0 Flagship vs Legacy v2.0.0 & v1.2.1)</b></summary>

| Track | Artifacts | Full-Stack Disk | Peak RSS | Speed (1T M1 Pro) | Public-400 | Best For |
|---|---|---:|---:|---:|---|---|
| **★ `ShuoTTS v3.1.0`** | `shuotts_v3.1.bin` (`29.9 MiB`) + CLI / WASM | **31.6 MiB** (`0` dicts) | **63.8 MB** 1-utt · **147 MB** batch | **42.7×** CPU · **7.24×** WASM | **0.79%** zh · 0.54% en · 2.79% cs (**92.6%** rec) | Highest quality, single-file native / edge / server / browser |
| **`v2.0.0` Compact 8M** | `paradee_v12.p8m` + `paradee_g2p.bin` + CLI | **16.7 MiB** | **55.6 MB** 1-utt · **98 MB** batch | **76.6×** (Acc) / **50.4×** (Rust) | 1.64% zh · **0.16%** en · 3.36% cs | Hard `<20 MiB` flash / `37.7 ms` cold TTFA (0 GPL) |
| **`v1.2.1` Legacy ONNX** | `paradee_int8.onnx` (`8.46 MB`) + `config.json` | 374.7 MiB (pip) | 567 MB zh · 1,570 MB bi | 35.3× (1T) / 47.0× (2T) | 1.36% zh · **0.16%** en · 3.70% cs | Existing Python ONNX Runtime pipelines |

</details>

---

## Evaluation

All **12 systems** — 7 compact/edge arms on **Apple M1 Pro CPU** and 5 modern `0.35B–1.9B` bilingual models on **NVIDIA Tesla T4 GPU (`BS=1`)** — were scored on the frozen **Public-400** set (`200 zh / 100 en / 100 cs`, Apache-2.0) using identical local ASR (`Paraformer-zh` + `Whisper large-v3`). Every cell is backed by committed per-utterance JSONL under [`release/benchmarks/`](release/benchmarks/README.md).

### 1. Executive Highlights — Heatmap Matrix

![Public-400 Executive Highlights Heatmap Matrix](release/figures/fig_executive_heatmap.png)

<details>
<summary><b>View full 12-system Public-400 numerical table (all columns for verification & citation)</b></summary>

| System | Params | Model | Full-Stack Disk | Peak Memory | Load | Speed | zh CER ↓ (core) | en WER ↓ | cs CER ↓ | cs EN Recall ↑ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **★ ShuoTTS `v3.1.0` (Rust `P8M2`)** | **28.0M** | **29.9 MiB** | **31.6 MiB** | **147 MB** (63.8 1-utt) | 11.8 ms | **42.7×** (1T CPU) | **0.79%** (**0.88%**) | 0.54% | 2.79% | **0.926** |
| ShuoTTS `v3.0.0` (Rust `P8M2`) | 28.0M | 29.9 MiB | 31.6 MiB | 147 MB (63.8 1-utt) | **11.6 ms** | 39.5× (1T CPU) | 0.99% (0.98%) | 0.78% | **2.71%** | 0.921 |
| Legacy `v2.0.0` (Rust 8M `P8M1`) | 7.9M | 7.8 MiB | **16.7 MiB** | **98 MB** (55.6 1-utt) | 15.4 ms | **76.6×** (1T CPU) | 1.64% (1.91%) | **0.16%** | 3.36% | 0.899 |
| Legacy `v1.2.1` (Python + ONNX) | 7.9M | 8.1 MiB | 374.7 MiB | 1,570 MB (567 zh) | 260 ms | 47.0× (2T CPU) | 1.36% (1.58%) | **0.16%** | 3.70% | 0.877 |
| Kokoro-82M (fp32 PyTorch) | 82.0M | 624.1 MiB | 1,424.2 MiB | 4,120 MB | 3.18 s | 8.5× (CPU) | 2.34% (1.13%) | **0.08%** | 4.40% | 0.864 |
| Piper (VITS fp32, no CS) | 15.7M | 120.5 MiB | 268.9 MiB | 768 MB | 0.39 s | 39.0× (CPU) | 10.35% (8.46%) | 0.23% | n/a | n/a |
| PrimeTTS v2.1 (ONNX + BERT, 16k) | 37.9M | 111.5 MiB | 1,595.6 MiB | 1,988 MB | 3.97 s | 17.2× (CPU) | 8.88% (7.65%) | 3.81% | 10.73% | 0.724 |
| MeloTTS (PyTorch + 2×BERT) | 51.9M | 396.1 MiB | 3,814.5 MiB | 5,166 MB | 2.99 s | 5.3× (CPU) | 6.24% (3.86%) | 0.85% | 13.05% | 0.633 |
| Qwen3-TTS-1.7B (`v3` teacher) | 1,916.7M | 4,310.8 MiB | 5,537.9 MiB\* | 6.0 GB + 8.3 GB VRAM | 19.47 s | 0.33× (T4 GPU) | 2.10% (1.69%) | 0.39% | 4.15% | 0.850 |
| Qwen3-TTS-0.6B | 905.8M | 2,382.6 MiB | 3,609.8 MiB\* | 4.4 GB + 6.5 GB VRAM | 2.68 s | 0.33× (T4 GPU) | 1.63% (1.32%) | 0.39% | 4.35% | 0.862 |
| VoxCPM1.5 (44.1 kHz) | 888.2M | 1,862.9 MiB | 3,089.2 MiB\* | 8.2 GB + 2.8 GB VRAM | 17.28 s | 0.83× T4 (0.19× CPU) | 2.54% (1.35%) | 0.31% | 2.73% | 0.897 |
| CosyVoice2-0.5B (Flow + HiFT) | 639.2M | 4,631.5 MiB | 6,525.0 MiB\* | 5.8 GB + 2.8 GB VRAM | 23.34 s | 0.90× (T4 GPU) | 2.51% (1.90%) | 0.70% | 11.66% | 0.603 |
| F5-TTS Base (32-step DiT, no ZH TN) | 350.6M | 1,337.8 MiB | 2,564.1 MiB\* | 6.0 GB + 2.0 GB VRAM | 14.60 s | 1.83× (T4 GPU) | 12.51% (1.54%) | 0.39% | 4.75% | 0.833 |

*\*Conservative lower bound for large models: weights + core Python packages, excluding `~2–3 GiB` of `nvidia-cuda-*` wheels.*

</details>

### 2. Full 12-System Scorecard & Pareto Frontier

![Public-400 12-System Benchmark Scorecard](release/figures/fig_benchmark_scorecard.png)

Across three generations, `ShuoTTS` moved downward and leftward into the Pareto-optimal corner — **`31.6 MiB` full stack** and **`0.79%` Mandarin CER**:

![Full-Stack Size vs Mandarin Accuracy Across 12 Systems](release/figures/fig_horizontal.png)

### 3. Diagnostic Split: Core Acoustic Quality vs Front-End Formatting

Does `ShuoTTS v3.1.0` only win because it normalizes numbers and dates? Splitting Mandarin into **156 ordinary sentences** and **44 formatting sentences** shows it leads **both halves** — **#1 of 12 on pure core text (`0.88%`)** and **#1 on formatting (`0.45%`)** while avoiding the `2.7%–51.4%` formatting errors seen in larger models:

![Core Acoustic Model vs Front-End Formatting Across 12 Systems](release/figures/fig_core_vs_frontend.png)

### 4. True Full-Stack Footprint & Deployment Frontier

Raw checkpoint sizes hide `55–98%` runtime overhead in Python/PyTorch stacks. `ShuoTTS v3.1.0` puts **`94.7%` into pure model weights** (`45–206×` smaller disk, `55–97×` less RAM+VRAM), cold-loads in **`11.8 ms`** (`1,657×` faster than `Qwen3-TTS-1.7B`), and runs **`220×` faster on CPU** than `VoxCPM1.5`:

![Full-Stack Footprint Stacked Bars and Peak Memory Across All 12 Systems](release/figures/fig_footprint.png)

![Memory-Accuracy Pareto Frontier and Cold-Start Load Latency](release/figures/fig_speed_memory_frontier.png)

### 5. Honest Trade-Offs & `v3.2.0` Roadmap

- **Where `0.35B–1.9B` models lead**: Pure English WER (`0.31–0.39%` vs `0.54%`), `VoxCPM1.5` edges out CS CER (`2.73%` vs `2.79%`), plus zero-shot voice cloning, multi-speaker voices, and emotional style control. `ShuoTTS v3.1.0` ships one fixed studio voice (`V7c`) focused on fast, reliable offline speech.
- **No fabricated human MOS**: Listening checks are blind A/B preference tests (`v3.1.0` vs `v3.0.0`: **`12 wins, 0 losses, 12 ties`**, $p = 0.00024$); UTMOS22 is strictly relative (`r = +0.977` monotone in silence — see [`instrument-calibration`](reference/research/instrument-calibration-2026-12.md)).
- **`v3.2.0` roadmap** (tracked on GitHub Issues `#5`–`#8`): 4→2-step MeanFlow/Shortcut distillation (`#5`), true chunked streaming with `≤80 ms` TTFA (`#6`), lightweight multi-voice expansion (`#7`), and explicit pause / paralinguistic control tags (`#8`).

---

## Evolution & Lineage (`Paradee-zh` → `ShuoTTS`)

`ShuoTTS` grew out of our earlier **`Paradee-zh`** project (originally distilling [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) onto Sahil Mahendrakar's 8M [Paradee](https://github.com/sahilmahendrakar/paradee) architecture). Over three generations, every layer of the stack was replaced until **`v3.0.0`** retained 0% original Paradee/Kokoro weights, front end, or vocoder — earning the independent **`ShuoTTS`** name:

| Generation | Name | Architectural Milestone | Full-Stack Disk | Bilingual RSS | Mandarin CER |
|---|---|---|---:|---:|---:|
| **`v1.0 – v1.2.1`** | `Paradee-zh` | Hot-started 8M (`7.885M`) Kokoro distillation; `zf_023` voice, B1 polyphone layer, third-tone repair (`17.90% → 5.79%`), slim Python+ONNX (`908 → 374.7 MiB`). | `908 → 374.7 MiB` | `1,570 MB` (`567` zh) | `1.21% → 1.36%` |
| **`v2.0.0`** | `Paradee-zh` | Same 8M weights in `P8M1` + brand-new 5-crate zero-dependency pure-Rust runtime (`76.6×` 1T, `0` Python/ORT/GPL). | **`16.7 MiB`** | **`98 MB`** (`55.6` 1-utt) | `1.64%` |
| **`v3.0.0`** | **`ShuoTTS`** | **Clean-slate rewrite**: `Qwen3-TTS-1.7B` `V7c` distillation, embedded neural `g2pO`, 4-step Flow-Matching DiT, MIT `Vocos-24kHz` in **one `29.9 MiB` `P8M2` file** + Chrome WASM engine. | **`31.6 MiB`** (`0` dicts) | **`147 MB`** (`63.8` 1-utt) | `0.99%` (`0.98%` core) |
| **`v3.1.0`** | **`ShuoTTS`** | **Pure-neural frontend + prosody & kernel polish**: joint polyphone + erhua `NeuralG2P v3.1` (`0` hardcoded rules), `S3-v3` rhythm/erhua (`12W–0L–12T` blind A/B), lossless SIMD/cache kernels (`42.7×` 1T / `7.24×` WASM). | **`31.6 MiB`** (`0` dicts) | **`147 MB`** (`63.8` 1-utt) | **`0.79%`** (`0.88%` core) |

---

## Documentation

| Resource | Audience | What You'll Find |
|---|---|---|
| [**Interactive 7-Chapter Illustrated Guide (EN / 中文)**](https://green-dalii.github.io/shuo-tts/) | Everyone | First-principles visual guide to `ShuoTTS v3.1.0` with interactive labs (offline static site under [`docs/presentations/`](docs/presentations/README.md)) |
| [**Live Browser Demo (HF Space)**](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) | Everyone | Pure-Rust WebAssembly SIMD128 sandbox (`1.01 MB` `.wasm`, `7.24×` RT, up to 10,000 chars) + A/B showcase |
| [**Native Rust Runtime (`native/README.md`)**](native/README.md) | App / edge devs | `shuotts` CLI, C ABI `libparadee_ffi`, `shuotts.py`, cross-compilation, streaming PCM |
| [**Quickstart**](docs/en/quickstart.md) · [**API**](docs/en/api.md) · [**Deployment**](docs/en/deployment.md) ([中文](docs/zh-CN/deployment.md)) · [**FAQ**](docs/en/faq.md) | Developers | Full docs index in [`docs/README.md`](docs/README.md) |
| [**Hugging Face Model Card**](release/README.md) · [**Public-400 Benchmarks**](release/benchmarks/README.md) | Evaluators | Per-utterance JSONL, exact byte ledgers, hashes, and legacy held-out 600 table |
| [**Roadmap**](ROADMAP.md) · [**Changelog**](CHANGELOG.md) · [**Research Notes**](reference/research/README.md) | Contributors | Full S0–S3 engineering logs, `v3.1.0` audit & honest negative results, and `v3.2.0` roadmap |

## Contributing

Bug reports, benchmarks on x86/ARM/mobile, C/Swift/Kotlin bindings, and `v3.2.0` 2-step / streaming / multi-voice work are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) ([中文贡献指南](CONTRIBUTING.zh-CN.md)), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [SUPPORT.md](SUPPORT.md), and [SECURITY.md](SECURITY.md).

## License and citation

- **ShuoTTS `v3.1.0` pure-Rust runtime, `shuotts_v3.1.bin` weights, and `v2.0.0` runtime: Apache-2.0 (with MIT `Vocos-24kHz` vocoder weights) — zero GPL dependencies.**
- **Acknowledgements & lineage**: `ShuoTTS v3.x` uses synthetic bilingual speech from [Qwen3-TTS-1.7B](https://github.com/QwenLM/Qwen3-TTS) (Apache-2.0) and pairs with [Vocos-24kHz](https://github.com/gemelo-ai/vocos) (MIT, Hubert Siuzdak). Earlier generations (`v1.0–v2.0`, formerly `Paradee-zh`) were distilled from [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) (Apache-2.0) on [Paradee](https://github.com/sahilmahendrakar/paradee) (Apache-2.0, Sahil Mahendrakar). Full attributions live in [`NOTICE`](NOTICE) and [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md).

```bibtex
@software{shuotts_2026,
  title   = {ShuoTTS: Single-File Pure-Rust Bilingual (Mandarin + English) Edge TTS},
  author  = {the ShuoTTS authors},
  year    = {2026},
  version = {3.1.0},
  url     = {https://github.com/green-dalii/shuo-tts}
}
```
