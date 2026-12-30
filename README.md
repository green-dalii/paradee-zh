<div align="center">

# ShuoTTS

**Studio-grade Mandarin, English & code-switching TTS in one `29.9 MiB` pure-Rust file.**  
*Zero Python · Zero ONNX Runtime · Zero external dictionaries · Zero GPL*

**English** · [简体中文](README.zh-CN.md) · [Interactive 7-Chapter Guide](https://green-dalii.github.io/shuo-tts/) · [Live Browser WASM Demo](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)

[![Release: v3.0.0](https://img.shields.io/badge/release-v3.0.0-0b6e61.svg?style=flat-square)](https://github.com/green-dalii/shuo-tts/releases/tag/v3.0.0)
[![HF Model](https://img.shields.io/badge/%F0%9F%A4%97%20Model-greenerdalii%2Fshuo--tts-0b6e61.svg?style=flat-square)](https://huggingface.co/greenerdalii/shuo-tts)
[![HF Space](https://img.shields.io/badge/%F0%9F%A4%97%20Live%20Demo-WASM%20SIMD128-197a4b.svg?style=flat-square)](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)
[![Guide](https://img.shields.io/badge/Guide-7%20Chapters%20(EN%2F%E4%B8%AD%E6%96%87)-2d8a61.svg?style=flat-square)](https://green-dalii.github.io/shuo-tts/)
[![CI](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0%20%7C%200%20GPL-52606d.svg?style=flat-square)](LICENSE)

</div>

---

| **29.9 MiB** single file | **#1 / 12** Mandarin & CS | **39.5×** on 1 CPU core | **11.6 ms** cold load |
| :---: | :---: | :---: | :---: |
| `31.6 MiB` full stack (`94.8%` model, `0` dicts) | **`0.99%`** zh (`0.98%` core) · **`2.71%`** cs (`92.1%` recall) | **`6.0×`** in Chrome WASM (`986 KB`) · `21–120×` faster than T4 GPU models | **`63.8 MB`** 1-utt RSS · deterministic · `0` GPL |

**`ShuoTTS v3.0.0`** (graduated from `Paradee-zh v1–v2` into an independent architecture) collapses an entire modern bilingual TTS stack — **Mainland neural `g2pO`**, **4-step `Harmonic-Sharp` Flow-Matching DiT** distilled from `Qwen3-TTS-1.7B`, and **MIT `Vocos-24kHz`** — into **one zero-copy `mmap` file (`shuotts_v3.0.bin`, `28.0M` INT8)**. On the fixed **12-system Public-400 benchmark** (edge CPU engines + modern `0.35B–1.9B` models on GPU), it ranks **#1 overall on Mandarin CER, code-switch CER, and code-switch English recall** at **`1/68` the parameters** and **`1/81–1/206` the disk footprint**.

![ShuoTTS v3.0.0 vs Legacy v2.0.0 & v1.2.1 Executive Overview](release/figures/fig_v3_overview.png)

---

## Inside `shuotts_v3.0.bin` (`29.94 MiB`)

Most "lightweight" open-source TTS models report only a raw checkpoint while hiding **250 MiB – 3.4 GiB** of Python, PyTorch, BERT prosody models, `jieba`/`pypinyin`, `spaCy`, and GPL `espeak-ng`. **ShuoTTS v3.0.0** embeds every stage into one 64-byte-aligned binary and executes it directly in pure Rust — natively or inside a browser Web Worker:

![ShuoTTS v3.0.0 Single-File Architecture](release/figures/fig_architecture_v3.png)

- **Mainland Neural `g2pO` + Embedded EN PG2P (`1.99M` · `4.64 MiB`)** — 4-layer RoPE Conformer reads full sentence context in `0.86 ms` (`97.3%` CPP-test, `91.5%` B1-gold), fixing Mainland polyphones (`你得=děi`, `称职=chèn`, `和=hé`) with **zero `jieba`, zero `pypinyin`, zero `spaCy`, zero `espeak-ng`, and zero `--g2p` file**.
- **`S3-v2 Harmonic-Sharp` 4-Step Flow-Matching DiT (`12.48M` · `12.19 MiB`)** — Dual-stream Hanzi + phoneme encoder, global RoPE duration predictor, and 4-step rectified-flow DiT (`CFG=1.7` distilled) trained on loopback-gated `Qwen3-TTS-1.7B` (`V7c`) studio speech.
- **Official MIT `Vocos-24kHz` (`13.53M` · `13.04 MiB`)** — Untouched ConvNeXt-iSTFT vocoder quantized per-channel to INT8 (`CAM++ 0.9895` vs FP32), delivering crisp 24 kHz studio harmonics without metallic buzz or ringing.
- **Zero-Copy Pure-Rust Engine (`1.65 MiB` CLI / `986 KB` WASM)** — `11.6 ms` `mmap` load, reusable scratch buffers (`63.8 MB` 1-utt RSS), macOS Accelerate BLAS (`39.5×` 1T) & portable pure-Rust fallback (`12.4×` 1T), C ABI (`libparadee_ffi`), bare-Python `ctypes` wrapper, and **`+81..+95 dB` SI-SDR parity** vs PyTorch INT8.

### Why 4-Step Non-Autoregressive Flow Matching Beats Speech LMs on Reliability

Autoregressive speech LMs (`Qwen3-TTS`, `VoxCPM1.5`, `CosyVoice2`) generate audio one token at a time and occasionally stutter or hallucinate on long numbers and currency (`245万元 → 两千四百五十元分分`). `ShuoTTS v3.0.0` plans exact syllable durations up front with global RoPE attention, then refines all Mel frames in parallel across **4 straight Euler steps** — eliminating loops and dropped words while running **`21–120×` faster on 1 CPU core than `0.35B–1.9B` models on an NVIDIA T4 GPU**:

![How 4-Step Harmonic-Sharp Flow Matching Works](release/figures/fig_flow_matching_explainer.png)

---

## Audio Samples & Live Browser Demo

▶ **[Try ShuoTTS v3.0.0 live in Chrome (Pure-Rust WASM SIMD128 · `6.0×` RT · Zero Backend)](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)** — or click any studio 24 kHz sample below to compare `ShuoTTS v3.0.0` against legacy `v1.2.1`:

| Scenario | Input Text | ShuoTTS `v3.0.0` (24 kHz) | Legacy `v1.2.1` |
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

### 1. Single-File Pure-Rust CLI (Recommended — 0 Python, 0 Dicts, 0 GPL)

Download `shuotts_v3.0.bin` (`29.94 MiB`) from [Hugging Face](https://huggingface.co/greenerdalii/shuo-tts) or [GitHub Releases](https://github.com/green-dalii/shuo-tts/releases/tag/v3.0.0):

```bash
git clone https://github.com/green-dalii/shuo-tts && cd shuo-tts
cargo build --manifest-path native/Cargo.toml --release

# Mandarin, English, or in-sentence code-switching — ONE file, zero --g2p needed:
./native/target/release/shuotts \
  --model shuotts_v3.0.bin \
  --text "你得做个称职的母亲，帮我 check 一下 latency！" \
  --out out.wav

# Pure English (same unified studio voice):
./native/target/release/shuotts \
  --model shuotts_v3.0.bin --voice en \
  --text "ShuoTTS runs in thirty megabytes of pure Rust with zero Python dependencies." \
  --out en.wav
```

### 2. Zero-Dependency Python (`stdlib ctypes` only — bare `/usr/bin/python3`)

```python
import sys; sys.path.insert(0, "scripts")
from shuotts import ShuoTTS

tts = ShuoTTS("shuotts_v3.0.bin")
tts.to_wav("这个 PR 我下午再 review 一下，订单金额 12,500 元。", "out.wav")
```

For **C / C++ / Swift / Kotlin / Go**, link `libparadee_ffi` against [`native/crates/paradee-ffi/include/paradee.h`](native/crates/paradee-ffi/include/paradee.h) (`g2p_path = NULL`). See [`native/README.md`](native/README.md) and [`docs/en/quickstart.md`](docs/en/quickstart.md) for streaming PCM, WASM builds, and legacy `v2.0.0` (`16.7 MiB` ultra-compact 8M) / `v1.2.1` (ONNX) tracks.

<details>
<summary><b>Compare all three delivery tracks (v3.0.0 Flagship vs Legacy v2.0.0 & v1.2.1)</b></summary>

| Track | Artifacts | Full-Stack Disk | Peak RSS | Speed (1T M1 Pro) | Public-400 | Best For |
|---|---|---:|---:|---:|---|---|
| **★ `ShuoTTS v3.0.0`** | `shuotts_v3.0.bin` (`29.9 MiB`) + CLI / WASM | **31.6 MiB** (`0` dicts) | **63.8 MB** 1-utt · **147 MB** batch | **39.5×** CPU · **6.0×** WASM | **0.99%** zh · 0.78% en · **2.71%** cs | Highest quality, single-file native / edge / server / browser |
| **`v2.0.0` Compact 8M** | `paradee_v12.p8m` + `paradee_g2p.bin` + CLI | **16.7 MiB** | **55.6 MB** 1-utt · **98 MB** batch | **76.6×** (Acc) / **50.4×** (Rust) | 1.64% zh · **0.16%** en · 3.36% cs | Hard `<20 MiB` flash / `37.7 ms` cold TTFA (0 GPL) |
| **`v1.2.1` Legacy ONNX** | `paradee_int8.onnx` (`8.46 MB`) + `config.json` | 374.7 MiB (pip) | 567 MB zh · 1,570 MB bi | 35.3× (1T) / 47.0× (2T) | 1.36% zh · **0.16%** en · 3.70% cs | Existing Python ONNX Runtime pipelines |

</details>

---

## Evaluation

All **12 systems** — 7 compact/edge arms on **Apple M1 Pro CPU** and 5 modern `0.35B–1.9B` bilingual models on **NVIDIA Tesla T4 GPU (`BS=1`)** — were scored on the frozen **Public-400** set (`200 zh / 100 en / 100 cs`, Apache-2.0) using identical local ASR (`Paraformer-zh` + `Whisper large-v3`). Every cell is backed by committed per-utterance JSONL under [`release/benchmarks/`](release/benchmarks/README.md).

### 1. Public-400 12-System Visual Scorecard

![Public-400 12-System Benchmark Scorecard](release/figures/fig_benchmark_scorecard.png)

#### Executive Highlights (5 Representative Systems)

| System | Hardware | Full-Stack Disk | 1-Stream Speed | **Mandarin CER ↓** (Core 156) | **CS CER ↓** (EN Recall ↑) | English WER ↓ |
|---|---|---:|---:|---:|---:|---:|
| **★ ShuoTTS `v3.0.0`** (`28M`, 1 file) | M1 Pro 1T CPU | **31.6 MiB** | **39.5×** | **0.99%** (**0.98%**) `#1` | **2.71%** (**92.1%**) `#1` | 0.78% |
| Legacy `v2.0.0` (`7.9M`, Rust 8M) | M1 Pro 1T CPU | **16.7 MiB** | **76.6×** | 1.64% (1.91%) | 3.36% (89.9%) | **0.16%** |
| Kokoro-82M (`82M`, v1/v2 teacher) | M1 Pro CPU | 1,424.2 MiB | 8.5× | 2.34% (1.13%) | 4.40% (86.4%) | **0.08%** |
| Qwen3-TTS-1.7B (`1.92B`, v3 teacher) | T4 GPU (`BS=1`) | 5,537.9 MiB\* | 0.33× | 2.10% (1.69%) | 4.15% (85.0%) | 0.39% |
| VoxCPM1.5 (`0.89B`, 44.1 kHz) | T4 GPU (`0.19×` CPU) | 3,089.2 MiB\* | 0.83× | 2.54% (1.35%) | 2.73% (89.7%) | 0.31% |

<details>
<summary><b>View full 12-system Public-400 numerical table (all columns for verification & copy-paste)</b></summary>

| System | Params | Model | Full-Stack Disk | Peak Memory | Load | Speed | zh CER ↓ (core) | en WER ↓ | cs CER ↓ | cs EN Recall ↑ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **★ ShuoTTS `v3.0.0` (Rust `P8M2`)** | **28.0M** | **29.9 MiB** | **31.6 MiB** | **147 MB** (63.8 1-utt) | **11.6 ms** | **39.5×** (1T CPU) | **0.99%** (**0.98%**) | 0.78% | **2.71%** | **0.921** |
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

### 2. Pareto Frontier & `v1.0 → v3.0` Evolution

Across three generations, `ShuoTTS` pushed downward and leftward to occupy the Pareto-optimal corner — **`31.6 MiB` full stack** and **`0.99%` Mandarin CER**:

![Full-Stack Size vs Mandarin Accuracy Across 12 Systems](release/figures/fig_horizontal.png)

### 3. Diagnostic X-Ray: Pure Model Quality vs Front-End Formatting

Does `ShuoTTS v3.0.0` only win on numbers and dates? Splitting Mandarin into **156 ordinary sentences** and **44 formatting stress-tests** proves it wins **both halves** — ranking **#1 of 12 on pure core text (`0.98%`)** while avoiding the `2.7%–51.4%` formatting failures of larger models:

![Core Acoustic Model vs Front-End Formatting Across 12 Systems](release/figures/fig_core_vs_frontend.png)

### 4. True Full-Stack Footprint & Real-World Deployment Frontier

Raw model sizes hide `55–98%` runtime bloat in Python/PyTorch stacks. `ShuoTTS v3.0.0` puts **`94.8%` into pure model weights** (`45–206×` smaller disk, `55–97×` less RAM+VRAM), loads in **`11.6 ms`** (`1,678×` faster than `Qwen3-TTS-1.7B`), and runs **`204×` faster on CPU** than `VoxCPM1.5`:

![Full-Stack Footprint Stacked Bars and Peak Memory Across All 12 Systems](release/figures/fig_footprint.png)

![Deployment Frontier: Speed vs Total Memory and Cold-Start Load Latency](release/figures/fig_speed_memory_frontier.png)

### 5. Honest Trade-Offs & `v3.1.0` Polish Roadmap

- **Where large `0.35B–1.9B` models lead**: Pure English WER (`0.31–0.39%` vs `0.78%`), zero-shot voice cloning, multi-speaker voices, and expressive/emotional control. `ShuoTTS v3.0.0` ships one fixed studio voice (`V7c`) optimized for ultra-reliable offline edge deployment.
- **No manufactured human MOS**: All listening checks are blind A/B preference tests; UTMOS22 is strictly relative (`r = +0.977` monotone in silence — see [`instrument-calibration`](reference/research/instrument-calibration-2026-12.md)).
- **`v3.1.0` polish backlog** (logged from `v3.0.0` blind listening): (1) calibrate slightly relaxed default speaking pace (`~1.08–1.12×`); (2) smooth mild word-boundary separation ("character-by-character" cadence); (3) reduce slight Mandarin accent on English & code-switched words.

---

## Evolution & Lineage (`Paradee-zh` → `ShuoTTS`)

`ShuoTTS` evolved out of our earlier **`Paradee-zh`** project (originally distilling [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) onto Sahil Mahendrakar's 8M [Paradee](https://github.com/sahilmahendrakar/paradee) architecture). Across three generations, every layer of the stack was replaced until **`v3.0.0`** retained 0% original Paradee/Kokoro weights, front end, or vocoder — earning the independent **`ShuoTTS`** name:

| Generation | Name | Architectural Milestone | Full-Stack Disk | Bilingual RSS | Mandarin CER |
|---|---|---|---:|---:|---:|
| **`v1.0 – v1.2.1`** | `Paradee-zh` | Hot-started 8M (`7.885M`) Kokoro distillation; `zf_023` voice, B1 polyphone layer, third-tone repair (`17.90% → 5.79%`), slim Python+ONNX (`908 → 374.7 MiB`). | `908 → 374.7 MiB` | `1,570 MB` (`567` zh) | `1.21% → 1.36%` |
| **`v2.0.0`** | `Paradee-zh` | Same 8M weights in `P8M1` + brand-new 5-crate zero-dependency pure-Rust runtime (`76.6×` 1T, `0` Python/ORT/GPL). | **`16.7 MiB`** | **`98 MB`** (`55.6` 1-utt) | `1.64%` |
| **`v3.0.0`** | **`ShuoTTS`** | **Complete clean-slate break**: `Qwen3-TTS-1.7B` `V7c` distillation, Mainland neural `g2pO`, 4-step `Harmonic-Sharp` DiT, MIT `Vocos-24kHz` in **one `29.9 MiB` `P8M2` file** + `986 KB` Chrome WASM engine. | **`31.6 MiB`** (`0` dicts) | **`147 MB`** (`63.8` 1-utt) | **`0.99%`** (`0.98%` core) |

---

## Documentation

| Resource | Audience | What You'll Find |
|---|---|---|
| [**Interactive 7-Chapter Illustrated Guide (EN / 中文)**](https://green-dalii.github.io/shuo-tts/) | Everyone | Feynman + 3Blue1Brown visual walkthrough of `ShuoTTS v3.0.0` (offline static site under [`docs/presentations/`](docs/presentations/README.md)) |
| [**Live Browser Demo (HF Space)**](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) | Everyone | Pure-Rust WebAssembly SIMD128 sandbox (`986 KB` `.wasm`, `6.0×` RT in Chrome) + studio A/B showcase |
| [**Native Rust Runtime (`native/README.md`)**](native/README.md) | App / edge devs | `shuotts` CLI, C ABI `libparadee_ffi`, `shuotts.py`, cross-compilation, streaming PCM |
| [**Quickstart**](docs/en/quickstart.md) · [**API**](docs/en/api.md) · [**Deployment**](docs/en/deployment.md) ([中文](docs/zh-CN/deployment.md)) · [**FAQ**](docs/en/faq.md) | Developers | Full docs index in [`docs/README.md`](docs/README.md) |
| [**Hugging Face Model Card**](release/README.md) · [**Public-400 Benchmarks**](release/benchmarks/README.md) | Evaluators | Per-utterance JSONL, exact byte ledgers, hashes, and legacy held-out 600 table |
| [**Roadmap**](ROADMAP.md) · [**Changelog**](CHANGELOG.md) · [**Research Notes**](reference/research/README.md) | Contributors | Full S0–S3 engineering logs, honest negative results, and `v3.1.0` roadmap |

## Contributing

Bug reports, benchmarks on x86/ARM/mobile, C/Swift/Kotlin bindings, and `v3.1.0` prosody research are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) ([中文贡献指南](CONTRIBUTING.zh-CN.md)), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [SUPPORT.md](SUPPORT.md), and [SECURITY.md](SECURITY.md).

## License and citation

- **ShuoTTS `v3.0.0` pure-Rust runtime, `shuotts_v3.0.bin` weights, and `v2.0.0` runtime: Apache-2.0 (with MIT `Vocos-24kHz` vocoder weights) — zero GPL dependencies.**
- **Acknowledgements & lineage**: `ShuoTTS v3.0.0` uses synthetic bilingual speech from [Qwen3-TTS-1.7B](https://github.com/QwenLM/Qwen3-TTS) (Apache-2.0) and pairs with [Vocos-24kHz](https://github.com/gemelo-ai/vocos) (MIT, Hubert Siuzdak). Earlier generations (`v1.0–v2.0`, formerly `Paradee-zh`) were distilled from [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) (Apache-2.0) on [Paradee](https://github.com/sahilmahendrakar/paradee) (Apache-2.0, Sahil Mahendrakar). Full attributions live in [`NOTICE`](NOTICE) and [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md).

```bibtex
@software{shuotts_2026,
  title   = {ShuoTTS: Single-File Pure-Rust Bilingual (Mandarin + English) Edge TTS},
  author  = {the ShuoTTS authors},
  year    = {2026},
  version = {3.0.0},
  url     = {https://github.com/green-dalii/shuo-tts}
}
```
