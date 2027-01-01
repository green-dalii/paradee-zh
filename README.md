<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="release/brand/hero-dark.jpg">
  <source media="(prefers-color-scheme: light)" srcset="release/brand/hero-light.jpg">
  <img alt="ShuoTTS · 说 — 29.9 MiB Pure-Rust Offline Bilingual TTS" src="release/brand/hero-light.jpg" width="100%">
</picture>

# ShuoTTS · 说

**Natural offline Mandarin, English, and code-switching speech in one `29.9 MiB` pure-Rust file.**  
*No Python · No ONNX Runtime · No external dictionaries · No GPL*

**English** · [简体中文](README.zh-CN.md) · [Interactive 7-Chapter Guide](https://green-dalii.github.io/shuo-tts/) · [Live Browser WASM Demo](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) · [ModelScope Studio](https://www.modelscope.cn/studios/greener/shuo-tts-demo)

[![Release: v3.2.1](https://img.shields.io/badge/release-v3.2.1-0b6e61.svg?style=flat-square)](https://github.com/green-dalii/shuo-tts/releases/tag/v3.2.1)
[![HF Model](https://img.shields.io/badge/%F0%9F%A4%97%20Model-greenerdalii%2Fshuo--tts-0b6e61.svg?style=flat-square)](https://huggingface.co/greenerdalii/shuo-tts)
[![HF Space](https://img.shields.io/badge/%F0%9F%A4%97%20Live%20Demo-WASM%208.73%C3%97-197a4b.svg?style=flat-square)](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)
[![ModelScope Model](https://img.shields.io/badge/ModelScope-Model-624aff.svg?style=flat-square)](https://www.modelscope.cn/models/greener/shuo-tts)
[![ModelScope Studio](https://img.shields.io/badge/ModelScope%20Studio-Live%20Demo-197a4b.svg?style=flat-square)](https://www.modelscope.cn/studios/greener/shuo-tts-demo)
[![Guide](https://img.shields.io/badge/Guide-7%20Chapters%20(EN%2F%E4%B8%AD%E6%96%87)-2d8a61.svg?style=flat-square)](https://green-dalii.github.io/shuo-tts/)
[![CI](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0%20%7C%200%20GPL-52606d.svg?style=flat-square)](LICENSE)

</div>

---

| **29.9 MiB** single file | **62.1×** on 1 CPU core | **0.88%** ZH · **1.90%** CS (Fair v2) | **11.9 ms** cold load |
| :---: | :---: | :---: | :---: |
| `31.6 MiB` full stack (`94.7%` model, `0` dicts) | **`+45%`** faster (2-step DiT) · **`8.73×`** WASM SIMD128 | Symmetric 14-system audit · beats `Qwen3-1.7B` (`1.81%`) | **`127 MB`** batch RSS (`72.3 MB` 1-utt) · **3W–2L–19T** blind A/B vs v3.1 |

**`ShuoTTS v3.2.0`** (evolved from `Paradee-zh v1–v2` into an independent clean-slate engine) packs the entire Mandarin + English speech pipeline into one zero-copy file (`shuotts_v3.2.bin`, `28.0M` INT8 parameters): a shortcut-free neural reader (`NeuralG2P v3.2`), a **2-step** frequency-tapered Flow-Matching acoustic model distilled from `Qwen3-TTS-1.7B`, and the untouched MIT `Vocos-24kHz` vocoder.

> **v3.2.1 runtime/demo PATCH** — model weights, `shuotts_v3.2.bin` bytes and all benchmark numbers are unchanged from v3.2.0. This patch adds a persistent local cache to the browser demo (cache-first single-stream loading), a mobile-friendly guide menu, and ModelScope mirrors. See [CHANGELOG](CHANGELOG.md#v321).

**What you actually hear and feel in `v3.2.0`:**
- **45% faster on CPU (`62.1×` 1T) and `8.73×` in Chrome WASM — with cleaner highs**: Halving generation from 4 steps to **2 steps** while softening guidance above 3 kHz cuts memory (`147 → 127 MB`) and wins **`3–2–19`** over 4-step `v3.1.0` in blind human A/B (`22/24` win or tie).
- **Reads filenames, operators, and acronyms naturally — zero word-list hacks**: Generalizable rules speak `shuotts_wasm.wasm 998 KB + shuotts_v3.2.bin` (`dot` / `plus` / `three point two`) cleanly, keep all-caps acronyms distinct (`CER`, `WER`, `API`, `IEEE`), and scope polyphone context by clause (`数据零上传，…续传，…自传`) with Bayesian prior fusion instead of greedy cross-word overrides.
- **Re-measured on a strictly fair ruler (Fair Benchmark Protocol v2)**: Every one of the **14 systems** below is scored symmetrically with `scripts/fair_eval.py` so valid spoken variants (`14:05`, `1200`, `-5℃`, Whisper digits) never penalize rival models. Even on that level playing field, `ShuoTTS v3.2.0` significantly outperforms all five `0.35B–1.9B` GPU baselines on Mandarin CER (`0.88%` vs `1.47%–12.52%`, paired bootstrap 95% CI).

![ShuoTTS v3.2.0, v3.1.0 & v3.0.0 vs Legacy v2.0.0 & v1.2.1 Executive Overview](release/figures/fig_v3_overview.png)

---

## Inside `shuotts_v3.2.bin` (`29.94 MiB`)

Most "lightweight" open-source TTS releases quote only a raw checkpoint while pulling in **250 MiB – 3.4 GiB** of Python, PyTorch, BERT prosody models, `jieba`/`pypinyin`, `spaCy`, and GPL `espeak-ng`. **ShuoTTS v3.2.0** bundles every stage into one 64-byte-aligned binary executed directly in pure Rust — on native CPUs or inside a browser Web Worker:

![ShuoTTS v3.2.0 Single-File Architecture](release/figures/fig_architecture_v3.png)

- **Pure-Rust FST Normaliser + Shortcut-Free `NeuralG2P v3.2` + EN PG2P (`1.99M` · `4.64 MiB`)** — Reads technical identifiers & operators (`IDENT.IDENT`, `+`, `=`, `!=`, `<=`, `>=`) via a generalizable finite-state grammar, resolves Mandarin polyphones and erhua per clause with Bayesian log-prior fusion (`92.28%` B1-gold, `97.33%` unseen Erhua, `227/227 = 100%` ZH Py↔Rust parity, zero hardcoded blacklists), and prevents vowel-swallowing inside spelled acronyms (`CER`, `WER`, `API`, `IEEE`).
- **2-Step Frequency-Tapered Flow-Matching DiT (`12.48M` · `12.19 MiB`)** — Reads both Hanzi characters and phonemes, locks every syllable's exact frame length up front, then synthesizes the full 100-bin Mel spectrogram in just **2 straight parallel passes**. Softening teacher guidance above `3 kHz` (`1.7 → 1.0`) plus aligned frozen-Vocos Log-STFT distillation trims high-frequency harshness (`4–8 kHz −10.2%`, `8–12 kHz −11.4%`) while jumping single-core speed by **`+45.4%`**.
- **Untouched MIT `Vocos-24kHz` Vocoder (`13.53M` · `13.04 MiB`)** — Locked to official 100-hour multi-speaker ConvNeXt-iSTFT weights quantized per-channel to INT8 (`CAM++ 0.9895` vs FP32). Blind human A/B (`0–23–1`) proved small single-speaker Vocos fine-tuning damages phase cleanliness, so we permanently keep the untouched MIT vocoder.
- **Zero-Copy Pure-Rust Runtime (`1.68 MiB` CLI / `1.00 MB` WASM)** — `11.9 ms` `mmap` startup, **`62.1×` 1T** on Apple M1 Pro CPU (`+45%` over v3.1), **`8.73×`** in browser WebAssembly SIMD128 (`+20.6%`), **`127 MB`** batch RSS (`+84.7..+94.4 dB SI-SDR` vs PyTorch INT8), C ABI (`libparadee_ffi`), and bare-Python `ctypes` wrapper.

### Why 2-Step Non-Autoregressive Flow Matching Beats Speech LMs on Reliability & Speed

Autoregressive speech LMs (`Qwen3-TTS`, `VoxCPM1.5`, `CosyVoice2`) generate one audio token at a time and can occasionally loop or garble dense numbers and currency (`245万元 → 两千四百五十元分分`). `ShuoTTS v3.2.0` locks every syllable's exact frame count before audio synthesis begins, then refines all frames in parallel over just **2 straight Euler passes** — making repetition loops structurally impossible while running **`34–188×` faster on 1 CPU core than `0.35B–1.9B` models on an NVIDIA T4 GPU**:

![How 2-Step Frequency-Tapered Flow Matching Works](release/figures/fig_flow_matching_explainer.png)

---

## Audio Samples & Live Browser Demo

▶ **[Try ShuoTTS v3.2.0 live in your browser (Pure-Rust WASM SIMD128 · `8.73×` RT · up to 10,000 chars · Zero Server)](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)** · **[ModelScope Studio](https://www.modelscope.cn/studios/greener/shuo-tts-demo)** — or listen to pre-rendered 24 kHz samples comparing `ShuoTTS v3.2.0` against legacy `v1.2.1`:

| Scenario | Input Text | ShuoTTS `v3.2.0` (24 kHz) | Legacy `v1.2.1` |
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

Download `shuotts_v3.2.bin` (`29.94 MiB`) from [Hugging Face](https://huggingface.co/greenerdalii/shuo-tts), [ModelScope](https://www.modelscope.cn/models/greener/shuo-tts), or [GitHub Releases](https://github.com/green-dalii/shuo-tts/releases/tag/v3.2.0):

```bash
git clone https://github.com/green-dalii/shuo-tts && cd shuo-tts
cargo build --manifest-path native/Cargo.toml --release

# Mandarin, English, technical symbols, or code-switching — one file, no --g2p needed:
./native/target/release/shuotts \
  --model shuotts_v3.2.bin \
  --text "网页端只加载 shuotts_wasm.wasm 1.0 MB + shuotts_v3.2.bin，数据零上传！" \
  --out out.wav

# Pure English (same unified studio voice):
./native/target/release/shuotts \
  --model shuotts_v3.2.bin --voice en \
  --text "ShuoTTS runs in thirty megabytes of pure Rust with zero Python dependencies." \
  --out en.wav
```

### 2. Zero-Dependency Python (`stdlib ctypes` only — works on bare `/usr/bin/python3`)

```python
import sys; sys.path.insert(0, "scripts")
from shuotts import ShuoTTS

tts = ShuoTTS("shuotts_v3.2.bin")
tts.to_wav("这个 PR 我下午再 review 一下，订单金额 12,500 元。", "out.wav")
```

For **C / C++ / Swift / Kotlin / Go**, link `libparadee_ffi` against [`native/crates/paradee-ffi/include/paradee.h`](native/crates/paradee-ffi/include/paradee.h) (`g2p_path = NULL`). See [`native/README.md`](native/README.md) and [`docs/en/quickstart.md`](docs/en/quickstart.md) for streaming PCM, WASM builds, and legacy `v3.1.0` / `v3.0.0` / `v2.0.0` (`16.7 MiB` ultra-compact 8M) / `v1.2.1` (ONNX) tracks.

<details>
<summary><b>Compare all delivery tracks (v3.2.0 Flagship vs v3.1.0, v3.0.0, v2.0.0 & v1.2.1)</b></summary>

| Track | Artifacts | Full-Stack Disk | Peak RSS | Speed (1T M1 Pro) | Public-400 (Fair v2) | Best For |
|---|---|---:|---:|---:|---|---|
| **★ `ShuoTTS v3.2.0`** | `shuotts_v3.2.bin` (`29.9 MiB`, 2-step) + CLI / WASM | **31.6 MiB** (`0` dicts) | **72.3 MB** 1-utt · **127 MB** batch | **62.1×** CPU · **8.73×** WASM | **0.88%** zh · 0.62% en · **1.90%** cs (92.1% rec) | Fastest single-file edge / server / browser TTS with generalizable FST & clean highs |
| **`ShuoTTS v3.1.0`** | `shuotts_v3.1.bin` (`29.9 MiB`, 4-step) + CLI / WASM | 31.6 MiB (`0` dicts) | 63.8 MB 1-utt · 147 MB batch | 42.7× CPU · 7.24× WASM | **0.79%** zh · 0.46% en · 2.12% cs (**92.6%** rec) | Prior 4-step baseline (kept side by side for reproducibility) |
| **`ShuoTTS v3.0.0`** | `shuotts_v3.0.bin` (`29.9 MiB`, 4-step) + CLI / WASM | 31.6 MiB (`0` dicts) | 63.8 MB 1-utt · 147 MB batch | 39.5× CPU · 6.02× WASM | 0.99% zh · 0.62% en · **1.81%** cs (92.1% rec) | First clean-slate single-file `P8M2` generation |
| **`v2.0.0` Compact 8M** | `paradee_v12.p8m` + `paradee_g2p.bin` + CLI | **16.7 MiB** | **55.6 MB** 1-utt · **98 MB** batch | **76.6×** (Acc) / **50.4×** (Rust) | 1.64% zh · **0.08%** en · 2.50% cs | Hard `<20 MiB` flash / `37.7 ms` cold TTFA (0 GPL) |
| **`v1.2.1` Legacy ONNX** | `paradee_int8.onnx` (`8.46 MB`) + `config.json` | 374.7 MiB (pip) | 567 MB zh · 1,570 MB bi | 35.3× (1T) / 47.0× (2T) | 1.36% zh · **0.08%** en · 2.84% cs | Existing Python ONNX Runtime pipelines |

</details>

---

## Evaluation (Fair Benchmark Protocol v2 · 14 Systems)

Starting with **`v3.2.0`**, every comparison uses our strictly symmetric **Fair Benchmark Protocol v2** (`scripts/fair_eval.py`, verified by `tests/test_fair_eval.py`) across all **14 systems** — 9 compact/edge arms on **Apple M1 Pro CPU** (keeping `v3.2.0`, `v3.1.0`, `v3.0.0`, `v2.0.0`, and `v1.2.1` side by side) and 5 modern `0.35B–1.9B` bilingual models on **NVIDIA Tesla T4 GPU (`BS=1`)** — on the frozen **Public-400** set (`200 zh / 100 en / 100 cs`, Apache-2.0).

Why Fair v2 matters: earlier single-engine reference scoring penalized rival systems for valid Mandarin spoken synonyms (`14:05` `十四点五分` vs `十四点零五分`, `1200` `一千两百` vs `一千二百`, `-5℃` `零下五度` vs `负五摄氏度`) and random Whisper digit formatting. Fair v2 canonicalizes both reference and hypothesis identically while strictly penalizing dropped minus signs, number hallucinations, fillers, and homophones. All frozen historical `v1.x–v3.1.0` per-utterance JSONLs remain untouched under [`release/benchmarks/`](release/benchmarks/README.md).

### 1. Executive Highlights — Symmetric Fair v2 Heatmap Matrix

![Public-400 Executive Highlights Symmetric Fair v2 Heatmap Matrix](release/figures/fig_executive_heatmap.png)

<details>
<summary><b>View full 14-system Public-400 Fair Benchmark Protocol v2 table (all columns for verification & citation)</b></summary>

| System | Params | Model | Full-Stack Disk | Peak Memory | Load | Speed | zh Core ↓ (All / FE) | en WER ↓* | cs CER ↓ | cs EN Recall ↑ | UTMOS22 EN ↑ | UTMOS22 ZH† |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **★ ShuoTTS `v3.2.0` (2-step `P8M2`)** | **28.0M** | **29.9 MiB** | **31.6 MiB** | **127 MB** (72.3 1-utt) | 11.9 ms | **62.1×** (1T CPU) | **0.93%** (0.88% / 0.68%) | 0.62% | **1.90%** | 0.921 | 4.02 | 3.37 |
| ShuoTTS `v3.1.0` (4-step `P8M2`) | 28.0M | 29.9 MiB | 31.6 MiB | 147 MB (63.8 1-utt) | 11.8 ms | 42.7× (1T CPU) | **0.88%** (0.79% / 0.46%) | 0.46% | 2.12% | **0.926** | 4.02 | 3.40 |
| ShuoTTS `v3.0.0` (4-step `P8M2`) | 28.0M | 29.9 MiB | 31.6 MiB | 147 MB (63.8 1-utt) | **11.6 ms** | 39.5× (1T CPU) | 0.98% (0.99% / 1.00%) | 0.62% | **1.81%** | 0.921 | 3.97 | 3.33 |
| Legacy `v2.0.0` (Rust 8M `P8M1`) | 7.9M | 7.8 MiB | **16.7 MiB** | **98 MB** (55.6 1-utt) | 15.4 ms | **76.6×** (1T CPU) | 1.91% (1.64% / 0.68%) | 0.08% | 2.50% | 0.899 | 4.34 | 3.60 |
| Legacy `v1.2.1` (Python + ONNX) | 7.9M | 8.1 MiB | 374.7 MiB | 1,570 MB (567 zh) | 260 ms | 47.0× (2T CPU) | 1.58% (1.36% / 0.59%) | 0.08% | 2.84% | 0.877 | 4.33 | 3.59 |
| Kokoro-82M (fp32 PyTorch) | 82.0M | 624.1 MiB | 1,424.2 MiB | 4,120 MB | 3.18 s | 8.5× (CPU) | 1.13% (2.19% / 5.95%) | **0.00%** | 3.54% | 0.864 | **4.51** | 4.01 |
| Piper (VITS fp32, no CS) | 15.7M | 120.5 MiB | 268.9 MiB | 768 MB | 0.39 s | 39.0× (CPU) | 8.46% (10.03% / 15.57%) | 0.15% | n/a | n/a | 4.34 | 3.74 |
| PrimeTTS v2.1 (ONNX + BERT, 16k) | 37.9M | 111.5 MiB | 1,595.6 MiB | 1,988 MB | 3.97 s | 17.2× (CPU) | 7.65% (8.62% / 12.08%) | 3.46% | 9.99% | 0.724 | 4.38 | 4.15 |
| MeloTTS (PyTorch + 2×BERT) | 51.9M | 396.1 MiB | 3,814.5 MiB | 5,166 MB | 2.99 s | 5.3× (CPU) | 3.86% (5.93% / 13.28%) | 0.77% | 12.43% | 0.633 | 3.91 | 2.86 |
| Qwen3-TTS-1.7B (`v3` teacher) | 1,916.7M | 4,310.8 MiB | 5,537.9 MiB\* | 6.0 GB + 8.3 GB VRAM | 19.47 s | 0.33× (T4 GPU) | 1.69% (1.81% / 2.22%) | 0.31% | 3.28% | 0.850 | 4.28 | 3.35 |
| Qwen3-TTS-0.6B | 905.8M | 2,382.6 MiB | 3,609.8 MiB\* | 4.4 GB + 6.5 GB VRAM | 2.68 s | 0.33× (T4 GPU) | 1.32% (1.47% / 1.98%) | 0.31% | 3.49% | 0.862 | 4.40 | 3.34 |
| VoxCPM1.5 (44.1 kHz) | 888.2M | 1,862.9 MiB | 3,089.2 MiB\* | 8.2 GB + 2.8 GB VRAM | 17.28 s | 0.83× T4 (0.19× CPU) | 1.35% (2.44% / 6.28%) | 0.23% | 1.87% | 0.897 | 4.21 | 3.19 |
| CosyVoice2-0.5B (Flow + HiFT) | 639.2M | 4,631.5 MiB | 6,525.0 MiB\* | 5.8 GB + 2.8 GB VRAM | 23.34 s | 0.90× (T4 GPU) | 1.91% (2.44% / 4.32%) | 0.62% | 10.86% | 0.603 | 4.42 | 3.44 |
| F5-TTS Base (32-step DiT, no ZH TN) | 350.6M | 1,337.8 MiB | 2,564.1 MiB\* | 6.0 GB + 2.0 GB VRAM | 14.60 s | 1.83× (T4 GPU) | 1.54% (12.52% / 51.46%) | 0.31% | 4.28% | 0.833 | 4.01 | 3.27 |

*\*EN WER ceiling: Public-400 EN (100 short textbook sentences, 1,300 words, 0 digits/proper nouns) saturates near 0% (1 word = 0.08%; Kokoro 0.00%). †UTMOS22 (VoiceMOS-22, 16 kHz VITS-era) is non-ranking across architectures: controlled perturbation proves +0.35 MOS from 500 ms silence padding alone, and it ranks 10%-CER Piper (3.74) / 8.6%-CER PrimeTTS (4.15) above 1.9B Qwen3 (3.35) & VoxCPM1.5 (3.19). Large-model disk excludes `~2–3 GiB` of `nvidia-cuda-*` wheels.*

</details>

### 2. Full 14-System Scorecard & Pareto Frontier

![Public-400 14-System Benchmark Scorecard](release/figures/fig_benchmark_scorecard.png)

Across three generations (`v1.0.0 → v3.2.0`), `ShuoTTS` pushed into the lower-left Pareto-optimal corner — **`31.6 MiB` full stack**, **`<1%` Mandarin CER**, and **`62.1×` 1T CPU** (all prior versions kept side by side):

![Full-Stack Size vs Mandarin Accuracy Across 14 Systems](release/figures/fig_horizontal.png)

### 3. Diagnostic Split: Core Acoustic Quality vs Front-End Formatting

Even after removing reference-format bias with Fair v2, splitting Mandarin into **156 ordinary sentences** and **44 formatting sentences** shows all three `ShuoTTS v3.x` releases lead **both halves** — **`0.88%–0.98%`** on pure core text (ahead of `Kokoro-82M 1.13%` and `0.35B–1.9B` models at `1.32%–1.91%`) and **`0.46%–1.00%`** on formatting:

![Core Acoustic Model vs Front-End Formatting Across 14 Systems](release/figures/fig_core_vs_frontend.png)

### 4. True Full-Stack Footprint & Deployment Frontier

Raw checkpoint sizes hide `55–98%` runtime overhead in Python/PyTorch stacks. `ShuoTTS v3.2.0` puts **`94.7%` into pure model weights** (`45–206×` smaller disk, **`63–112×` less RAM+VRAM** at `127 MB`), cold-loads in **`11.9 ms`** (`1,636×` faster than `Qwen3-TTS-1.7B`), and runs **`320×` faster on CPU** than `VoxCPM1.5`:

![Full-Stack Footprint Stacked Bars and Peak Memory Across All 14 Systems](release/figures/fig_footprint.png)

![Memory-Accuracy Pareto Frontier and Cold-Start Load Latency](release/figures/fig_speed_memory_frontier.png)

### 5. Honest Trade-Offs, Evaluation Caveats & Next Roadmap (`v3.3+`)

- **Where `0.35B–1.9B` & `Kokoro` models lead**: Pure English naturalness & WER (`Kokoro 4.51 UTMOS / 0.00%*`, `CosyVoice2 4.42`, `Qwen3-0.6B 4.40 / 0.31%`, `Qwen3-1.7B 4.28 / 0.31%`, `VoxCPM1.5 4.21 / 0.23%` vs `ShuoTTS v3.2.0 4.02 / 0.62%`), `VoxCPM1.5` ties CS CER (`1.87%` vs `1.90%`), plus zero-shot voice cloning, multi-speaker voices, and expressive emotion control.
- **How to read `Public-400` honestly (Issues `#19` & `#20`)**:
  1. *English saturation*: `Public-400` EN has only 100 short textbook sentences (1,300 words, 0 digits/proper nouns), so `1 word = 0.08%` and Whisper large-v3 saturates near `0%` (explaining Kokoro's `0.00%` — not evidence that Kokoro beats closed-source SOTA).
  2. *Mandarin Core vs FE & single-ASR bias*: `Public-400` is self-authored with `22%` (44/200) number/symbol rows, penalizing models without an external Chinese TN (`VoxCPM1.5` drops to `1.35%` core / `0.31%` substantive once erhua & ASR homophones are excluded). Furthermore, CER measures literal ASR intelligibility — not naturalness — and single-ASR scoring (`Paraformer-zh`) can invert on natural erhua/colloquial particles.
  3. *Benchmark v3 (`Issue #20`)*: We are adding external **`Seed-TTS-Eval` (`test_zh` & `test_en`)**, **Dual-ASR + Pinyin/Tone PER**, and **`NISQA` (`NOI/DIS/COL`)** alongside UTMOS22 and blind human A/B so `v3.3+` is judged on independent third-party standards.
- **Honest negative results logged in `v3.2.0`**: Small-data single-speaker Vocos GAN fine-tuning lost **`0–23–1`** in human blind A/B (destroying phase cleanliness — so untouched MIT Vocos is permanently locked), and aggressive double-compensated rare-polyphone oversampling regressed overall accuracy — both documented openly in [`v32-release-report.md`](reference/research/v32-release-report.md).
- **No fabricated human MOS**: Listening verification uses RMS-matched (`-23 dBFS`) blind human A/B (**96 pairs** in `v3.2.0`; final `v3.2.0` vs `v3.1.0`: **`3 wins, 2 losses, 19 ties`**). UTMOS22 is reported transparently as an unranked reference only — controlled testing confirms it favors 2022-era 16 kHz VITS/silence padding (`+0.35 MOS` from 500 ms silence alone, ranking 10%-CER Piper above 1.9B Qwen3 & VoxCPM1.5).
- **Next roadmap (`v3.3+`, tracked on GitHub Issues `#6`–`#8`, `#10`–`#15`, `#20`)**: Benchmark v3 (`Seed-TTS-Eval` + `NISQA`, `#20`), true intra-sentence chunked streaming (`TTFA ≤ 80 ms`, `#6`), ultra-light multi-voice expansion (`#7`), explicit pause/style tags (`#8`), integer dot-product SIMD GEMM (`#11`), English timbre/plosive clarity (`#12`), and one-line `pip`/`npm`/Homebrew distribution (`#14`).

---

## Evolution & Lineage (`Paradee-zh` → `ShuoTTS`)

`ShuoTTS` grew out of our earlier **`Paradee-zh`** project (originally distilling [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) onto Sahil Mahendrakar's 8M [Paradee](https://github.com/sahilmahendrakar/paradee) architecture). Over three generations, every layer of the stack was replaced until **`v3.0.0`** retained 0% original Paradee/Kokoro weights, front end, or vocoder — earning the independent **`ShuoTTS`** name:

| Generation | Name | Architectural Milestone | Full-Stack Disk | Bilingual RSS | Mandarin CER (Fair v2) | 1T CPU Speed |
|---|---|---|---:|---:|---:|---:|
| **`v1.0 – v1.2.1`** | `Paradee-zh` | Hot-started 8M (`7.885M`) Kokoro distillation; `zf_023` voice, B1 polyphone layer, third-tone repair (`17.90% → 5.79%`), slim Python+ONNX. | `908 → 374.7 MiB` | `1,570 MB` (`567` zh) | `1.21% → 1.36%` | `35.3×` (`47×` 2T) |
| **`v2.0.0`** | `Paradee-zh` | Same 8M weights in `P8M1` + brand-new 5-crate zero-dependency pure-Rust runtime (`0` Python/ORT/GPL). | **`16.7 MiB`** | **`98 MB`** (`55.6` 1-utt) | `1.64%` | **`76.6×`** |
| **`v3.0.0`** | **`ShuoTTS`** | **Clean-slate rewrite**: `Qwen3-TTS-1.7B` `V7c` distillation, embedded neural `g2pO`, 4-step Flow-Matching DiT, MIT `Vocos-24kHz` in **one `29.9 MiB` `P8M2` file** + Chrome WASM (`6.02×`). | `31.6 MiB` (`0` dicts) | `147 MB` (`63.8` 1-utt) | `0.99%` (`0.98%` core) | `39.5×` |
| **`v3.1.0`** | **`ShuoTTS`** | **Pure-neural frontend + prosody & kernel polish**: joint polyphone + erhua `NeuralG2P v3.1` (`0` hardcoded rules), `S3-v3` rhythm/erhua (`12W–0L–12T` blind A/B), lossless SIMD/cache kernels (`7.24×` WASM). | `31.6 MiB` (`0` dicts) | `147 MB` (`63.8` 1-utt) | **`0.79%`** (`0.88%` core) | `42.7×` |
| **`v3.2.0`** | **`ShuoTTS`** | **2-step clean-harmonic Flow Matching + shortcut-free frontend**: FST structural TN, clause-scoped Bayesian `NeuralG2P v3.2`, acronym vowel-hiatus, 4→2 step tapered-CFG Log-STFT DiT (`3W–2L–19T` blind A/B vs v3.1), **`8.73×` WASM**. | **`31.6 MiB`** (`0` dicts) | **`127 MB`** (`72.3` 1-utt) | **`0.88%`** (`0.79%` micro) | **`62.1×`** (`+45%`) |

---

## Documentation

| Resource | Audience | What You'll Find |
|---|---|---|
| [**Interactive 7-Chapter Illustrated Guide (EN / 中文)**](https://green-dalii.github.io/shuo-tts/) | Everyone | First-principles Feynman & 3Blue1Brown visual guide to `ShuoTTS v3.2.0` with interactive labs (offline static site under [`docs/presentations/`](docs/presentations/README.md)) |
| [**Live Browser Demo (HF Space)**](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) · [**ModelScope Studio**](https://www.modelscope.cn/studios/greener/shuo-tts-demo) | Everyone | Pure-Rust WebAssembly SIMD128 sandbox (`1.00 MB` `.wasm`, `8.73×` RT, up to 10,000 chars) + A/B showcase |
| [**Native Rust Runtime (`native/README.md`)**](native/README.md) | App / edge devs | `shuotts` CLI, C ABI `libparadee_ffi`, `shuotts.py`, cross-compilation, streaming PCM |
| [**Quickstart**](docs/en/quickstart.md) · [**API**](docs/en/api.md) · [**Deployment**](docs/en/deployment.md) ([中文](docs/zh-CN/deployment.md)) · [**FAQ**](docs/en/faq.md) | Developers | Full docs index in [`docs/README.md`](docs/README.md) |
| [**Hugging Face Model Card**](release/README.md) · [**ModelScope Model Card**](https://www.modelscope.cn/models/greener/shuo-tts) · [**Public-400 Benchmarks**](release/benchmarks/README.md) | Evaluators | Fair v2 audit, per-utterance JSONL, exact byte ledgers, hashes, and legacy held-out 600 table |
| [**Roadmap**](ROADMAP.md) · [**Changelog**](CHANGELOG.md) · [**Research Notes**](reference/research/README.md) | Contributors | Full S0–S3 & `v3.2.0` engineering reports, blind A/B logs, honest negative results, and `v3.3+` roadmap |

## Contributing

Bug reports, benchmarks on x86/ARM/mobile, C/Swift/Kotlin bindings, and `v3.3+` chunked streaming / multi-voice / SIMD GEMM work are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) ([中文贡献指南](CONTRIBUTING.zh-CN.md)), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [SUPPORT.md](SUPPORT.md), and [SECURITY.md](SECURITY.md).

## License and citation

- **ShuoTTS `v3.2.0` pure-Rust runtime, `shuotts_v3.2.bin` weights, and legacy `v2.0.0–v3.1.0` releases: Apache-2.0 (with MIT `Vocos-24kHz` vocoder weights) — zero GPL dependencies.**
- **Acknowledgements & lineage**: `ShuoTTS v3.x` uses synthetic bilingual speech from [Qwen3-TTS-1.7B](https://github.com/QwenLM/Qwen3-TTS) (Apache-2.0) and pairs with [Vocos-24kHz](https://github.com/gemelo-ai/vocos) (MIT, Hubert Siuzdak). Earlier generations (`v1.0–v2.0`, formerly `Paradee-zh`) were distilled from [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) (Apache-2.0) on [Paradee](https://github.com/sahilmahendrakar/paradee) (Apache-2.0, Sahil Mahendrakar). Full attributions live in [`NOTICE`](NOTICE) and [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md).

```bibtex
@software{shuotts_2026,
  title   = {ShuoTTS: Single-File Pure-Rust Bilingual (Mandarin + English) Edge TTS},
  author  = {the ShuoTTS authors},
  year    = {2026},
  version = {3.2.0},
  url     = {https://github.com/green-dalii/shuo-tts}
}
```
