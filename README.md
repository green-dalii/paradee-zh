# ShuoTTS

**Single-file, zero-dependency pure-Rust bilingual (Mandarin + English + in-sentence code-switching) edge TTS.**

**English** | [简体中文](README.zh-CN.md)

[![Release: v3.0.0](https://img.shields.io/badge/release-v3.0.0-0b6e61.svg)](https://github.com/green-dalii/shuo-tts/releases/tag/v3.0.0)
[![HF Model: ShuoTTS](https://img.shields.io/badge/%F0%9F%A4%97%20Model-greenerdalii%2Fshuo--tts-0b6e61.svg)](https://huggingface.co/greenerdalii/shuo-tts)
[![HF Space: Live Demo](https://img.shields.io/badge/%F0%9F%A4%97%20Space-live%20demo-yellow.svg)](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)
[![Illustrated Guide](https://img.shields.io/badge/guide-7%20chapters%20(EN%2F%E4%B8%AD%E6%96%87)-197a4b.svg)](https://green-dalii.github.io/shuo-tts/)
[![CI](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml)
[![License: Apache-2.0 / 0 GPL](https://img.shields.io/badge/license-Apache--2.0%20%7C%200%20GPL-blue.svg)](LICENSE)

> **What changed in `v3.0.0` (formerly `Paradee-zh`):** `ShuoTTS v3.0.0` is a ground-up architectural break from the `v1–v2` Kokoro/Paradee-8M lineage. Front end, acoustic backbone, vocoder, and packaging are all redesigned into **one `29.94 MiB` self-contained binary (`shuotts_v3.0.bin`, `28.0M` INT8)** powered by a pure-Rust zero-copy engine (**`31.6 MiB` full stack** including the CLI — **94.8% pure model, 0 external dictionaries, 0 Python, 0 ONNX Runtime, 0 GPL**). On the fixed Public-400 benchmark (Apple M1 Pro CPU, 1 thread), `ShuoTTS v3.0.0` achieves **`0.99%` Mandarin CER (`0.98%` core text — beating Kokoro-82M's `1.13%`)**, **`0.78%` English WER**, **`2.71%` code-switch CER (`0.921` EN-term recall)**, **`39.5×` real time**, and **`63.8 MB` single-utterance RSS** (`147 MB` 400-utterance bilingual batch).

![ShuoTTS v3.0.0 vs Legacy v2.0.0 & v1.2.1 Overview](release/figures/fig_v3_overview.png)

## Why ShuoTTS v3.0.0

Most "lightweight" open-source TTS models quote only a raw checkpoint size while hiding **250 MiB – 3.4 GiB** of Python, PyTorch, BERT prosody models, `jieba`/`pypinyin`, `spaCy`, and GPL `espeak-ng` runtime bloat. **ShuoTTS v3.0.0** collapses the entire bilingual TTS stack into **one mmap-ready file (`29.94 MiB`) + one `1.65 MiB` static native binary**:

| Component inside `shuotts_v3.0.bin` (`29.94 MiB`) | Params (INT8) | Size | Role |
|---|---:|---:|---|
| **Mainland Neural `g2pO` + Embedded EN PG2P** | `1.99M` | `4.64 MiB` | 4-layer RoPE Conformer polyphone/prosody predictor + `168 KB` gzip compounds + `2.40 MB` EN PG2P. **Zero `jieba`, zero `pypinyin`, zero `spaCy`, zero `espeak-ng`, zero `--g2p` file.** Fixes Mainland polyphones (`得=děi`, `称职=chèn`, `和=hé`). |
| **`S3-v2 Harmonic-Sharp` 4-Step Flow-Matching DiT** | `12.48M` | `12.19 MiB` | Dual-stream Hanzi + phoneme encoder, global RoPE duration predictor, 4-step CFG (`1.7`) rectified-flow DiT distilled from Apache-2.0 **Qwen3-TTS-1.7B (`V7c`)**. |
| **Official MIT `Vocos-24kHz` ConvNeXt-iSTFT** | `13.53M` | `13.04 MiB` | Per-channel INT8 100-Mel 93.75 Hz → 24 kHz neural vocoder (`CAM++ 0.9895` vs FP32), crisp harmonics without buzz or metallic ringing. |
| **Pure-Rust `P8M2` Zero-Copy Engine (`native/`)** | — | `1.65 MiB` CLI | 64B-aligned `mmap` loader (`11.6 ms` cold load), reusable scratch buffers, macOS Accelerate BLAS (`39.5×` 1T) & portable pure-Rust fallback (`12.4×` 1T), C ABI (`libparadee_ffi`), stdlib-only Python (`scripts/shuotts.py`). **PyTorch INT8 ↔ Rust parity: `+81..+95 dB` SI-SDR.** |

### Three Delivery Tracks (Pick What Fits Your Target)

| Track | Artifacts | Full-Stack Disk | Bilingual Peak RSS | Speed (1T M1 Pro) | Public-400 Quality | Best For |
|---|---|---:|---:|---:|---|---|
| **★ `ShuoTTS v3.0.0` (Flagship)** | `shuotts_v3.0.bin` (`29.94 MiB`) + `shuotts` CLI (`1.65 MiB`) | **31.6 MiB** (`0` dicts) | **63.8 MB** 1-utt · **147 MB** batch | **39.5×** (Acc) / 12.4× (Rust) | **0.99%** zh (`0.98%` core) · **0.78%** en · **2.71%** cs (**0.921** recall) | Highest quality, single-file local / desktop / edge / server CPU (0 GPL) |
| **`v2.0.0` Ultra-Compact 8M (Legacy)** | `paradee_v12.p8m` + `paradee_g2p.bin` + CLI | **16.7 MiB** | **55.6 MB** 1-utt · **98 MB** batch | **76.6×** (Acc) / **50.4×** (Rust) | 1.64% zh · **0.16%** en · 3.36% cs (0.899 recall) | Hard `<20 MiB` flash / ultra-fast `37.7 ms` streaming TTFA (0 GPL) |
| **`v1.2.1` Browser / ONNX (Legacy)** | `paradee_int8.onnx` (`8.46 MB`) + `config.json` | 374.7 MiB (pip) | 567 MB zh · 1,570 MB bi | 35.3× (1T) / 47.0× (2T) | 1.36% zh · **0.16%** en · 3.70% cs (0.877 recall) | In-browser WebAssembly ([live Space](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)) & legacy Python ONNX |

## Audio Samples (`v3.0.0` vs Legacy `v1.2.1`)

Click any file below to compare **`ShuoTTS v3.0.0`** (24 kHz, single unified studio voice `V7c`) directly against legacy `v1.2.1` (`8.46 MB` Kokoro-distilled ONNX), or listen interactively on the [**hosted demo Space**](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo):

| Category | Text | ShuoTTS `v3.0.0` | Legacy `v1.2.1` |
|---|---|---|---|
| Polyphone + Code-Switch | 你得做个称职的母亲，帮我 check 一下 latency！ | [v3_polyphone.wav](release/samples/v3_polyphone.wav) | — |
| Daily Mandarin | 今天天气很好，我们一起去公园散步吧。 | [v3_zh_invite.wav](release/samples/v3_zh_invite.wav) | [zh_invite.wav](release/samples/zh_invite.wav) |
| Meeting / Time | 会议改到明天下午三点，请提前十分钟到。 | [v3_zh_meeting.wav](release/samples/v3_zh_meeting.wav) | [zh_meeting.wav](release/samples/zh_meeting.wav) |
| Numbers & Currency | 订单金额是 1,280 元，优惠后 999.5 元。 | [v3_zh_numbers.wav](release/samples/v3_zh_numbers.wav) | [zh_numbers.wav](release/samples/zh_numbers.wav) |
| Code-Switch (Dev) | 这个 PR 我下午再 review 一下，CI 通过就 merge。 | [v3_zh_mixed.wav](release/samples/v3_zh_mixed.wav) | [zh_mixed.wav](release/samples/zh_mixed.wav) |
| Code-Switch (Latency) | 把这个 API 的 latency 从 120 毫秒降到 80 毫秒。 | [v3_cs_latency.wav](release/samples/v3_cs_latency.wav) | [cs_latency.wav](release/samples/cs_latency.wav) |
| Pure English | The quick brown fox jumps over the lazy dog. | [v3_en_demo.wav](release/samples/v3_en_demo.wav) | [en_demo.wav](release/samples/en_demo.wav) |

## Quickstart

### 1. ShuoTTS `v3.0.0` Single-File Pure-Rust CLI (Recommended — 0 Python, 0 Dicts, 0 GPL)

Download `shuotts_v3.0.bin` (`29.94 MiB`) from [Hugging Face (`greenerdalii/shuo-tts`)](https://huggingface.co/greenerdalii/shuo-tts) or [GitHub Releases](https://github.com/green-dalii/shuo-tts/releases/tag/v3.0.0), then build the native CLI & C ABI library:

```bash
git clone https://github.com/green-dalii/shuo-tts && cd shuo-tts
cargo build --manifest-path native/Cargo.toml --release

# Mandarin, English, or in-sentence code-switching — ONE model file, zero --g2p needed:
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

### 2. Zero-Dependency Python API (Bare System `/usr/bin/python3`, Stdlib `ctypes` Only)

No `pip install`, no `numpy`, no `torch`, no `onnxruntime`:

```python
import sys; sys.path.insert(0, "scripts")
from shuotts import ShuoTTS

tts = ShuoTTS("shuotts_v3.0.bin")
tts.to_wav("这个 PR 我下午再 review 一下，订单金额 12,500 元。", "out.wav")
```

For C / C++ / Swift / Kotlin / Go embedding, link `native/target/release/libparadee_ffi` against [`native/crates/paradee-ffi/include/paradee.h`](native/crates/paradee-ffi/include/paradee.h) (pass `g2p_path = NULL` for `shuotts_v3.0.bin`). Full CLI flags, streaming PCM, and legacy `v2.0.0` / `v1.2.1` instructions live in [`native/README.md`](native/README.md) and [`docs/en/quickstart.md`](docs/en/quickstart.md).

## Evaluation

### 1. Public-400 Horizontal Benchmark (7 Systems, Same Machine & Instruments)

Fixed public 400-sentence benchmark (`200 zh / 100 en / 100 cs`, Apache-2.0) scored on Apple M1 Pro CPU using identical ASR instruments (`sherpa-onnx Paraformer-zh` for Mandarin, `Whisper large-v3` for English & code-switching). Every row is backed by committed per-utterance JSONL under [`release/benchmarks/`](release/benchmarks/README.md):

| System | Params | Model Weights | **Full-Stack Disk** | Peak RSS | Load | Speed (CPU) | **zh CER ↓** (core 156) | en WER ↓ | **cs CER ↓** | **cs EN Recall ↑** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **★ ShuoTTS `v3.0.0` (Rust `P8M2`)** | **28.0M** | **29.9 MiB** | **31.6 MiB** | **147 MB** (63.8 MB 1-utt) | **11.6 ms** | **39.5×** (1T) | **0.99%** (**0.98%**) | 0.78% | **2.71%** | **0.921** |
| Legacy `v2.0.0` (Rust 8M `P8M1`) | 7.9M | 7.8 MiB | **16.7 MiB** | **98 MB** (55.6 MB 1-utt) | 15.4 ms | **76.6×** (1T) | 1.64% (1.91%) | **0.16%** | 3.36% | 0.899 |
| Legacy `v1.2.1` (Python + ONNX) | 7.9M | 8.1 MiB | 374.7 MiB | 1,570 MB (567 MB zh) | 260 ms | 47.0× (2T) | 1.36% (1.58%) | **0.16%** | 3.70% | 0.877 |
| Kokoro-82M (fp32 PyTorch) | 82.0M | 624.1 MiB | 1,424.2 MiB | 4,120 MB | 3.18 s | 8.5× | 2.34% (1.13%) | **0.08%** | 4.40% | 0.864 |
| Piper (VITS fp32, no CS) | 15.7M | 120.5 MiB | 268.9 MiB | 768 MB | 0.39 s | 39.0× | 10.35% (8.46%) | 0.23% | n/a | n/a |
| PrimeTTS v2.1 (ONNX + BERT, 16k) | 37.9M | 111.5 MiB | 1,595.6 MiB | 1,988 MB | 3.97 s | 17.2× | 8.88% (7.65%) | 3.81% | 10.73% | 0.724 |
| MeloTTS (PyTorch + 2×BERT) | 51.9M | 396.1 MiB | 3,814.5 MiB | 5,166 MB | 2.99 s | 5.3× | 6.24% (3.86%) | 0.85% | 13.05% | 0.633 |

![Full-Stack Size vs Mandarin Accuracy & v1.0.0 to ShuoTTS v3.0.0 Evolution](release/figures/fig_horizontal.png)

### 2. True Full-Stack Footprint: Model Weights vs Front-End & Runtime Bloat

Stacked bar lengths below are strictly linear and proportional to exact bytes in [`release/benchmarks/sizes.json`](release/benchmarks/sizes.json). `ShuoTTS v3.0.0` is **94.8% pure model (`29.9 MiB` model + `1.6 MiB` CLI + `0` external dicts)** — **45× smaller than Kokoro-82M**, **51× smaller than PrimeTTS v2.1**, and **121× smaller than MeloTTS**, while using **28–35× less peak RAM**:

![Full-Stack Footprint Stacked Bars and Peak RAM Across All 7 Systems](release/figures/fig_footprint.png)

### 3. Honest Limitations & `v3.1.0` Polish Roadmap

- **Single fixed studio voice (`V7c`)**: no voice cloning, speaker adaptation, singing, or emotional control.
- **No manufactured human MOS**: all listening checks are blind A/B preference/admissibility tests; UTMOS22 is strictly relative (`r = +0.977` monotone in silence and reverses on real human Mandarin recordings — see [`instrument-calibration`](reference/research/instrument-calibration-2026-12.md)).
- **Recorded `v3.1.0` polish backlog** (from blind listening of `v3.0.0`):
  1. Slightly relaxed default speaking pace → calibrate duration prior (`~1.08–1.12×`);
  2. Mild word-boundary separation ("character-by-character" feel on some clauses) → strengthen co-articulation and continuous phrase prosody;
  3. English & code-switched English carries a slight Mandarin accent vs native GT → expand native-accent EN/CS distillation mix and stress/reduction modeling.

## Evolution & Lineage (`Paradee-zh` → `ShuoTTS`)

`ShuoTTS` grew out of our earlier **`Paradee-zh`** project, which started by distilling [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) onto Sahil Mahendrakar's 8M two-half [Paradee](https://github.com/sahilmahendrakar/paradee) architecture. Across three major generations, every layer of the stack was progressively replaced until **`v3.0.0`** became a 100% independent architecture (0% Paradee/Kokoro weights, front end, or vocoder), motivating the clean rebrand to **`ShuoTTS`**:

| Generation | Project Name | Core Architecture & Milestone | Full-Stack Disk | Bilingual RSS | Mandarin CER |
|---|---|---|---:|---:|---:|
| **`v1.0.0` – `v1.2.1`** | `Paradee-zh` | Hot-started 8M (`7.885M`) two-half distillation from Kokoro-82M + `Paradee-8M-v1.3`; voice selection (`zf_023`), B1 polyphone layer, third-tone contour repair (`17.90% → 5.79%`), slim Python+ONNX (`-torch`, `908 → 374.7 MiB`), client-side WebAssembly demo. | `908 → 374.7 MiB` | `1,570 MB` (`567 MB` zh) | `1.21% → 1.36%` |
| **`v2.0.0`** | `Paradee-zh` | Same `v1.2` 8M weights repacked into `P8M1` + **brand-new 5-crate zero-dependency pure-Rust runtime** (`paradee-dsp`, `paradee-infer`, `paradee-g2p`, CLI, C ABI) — eliminated Python, ONNX Runtime, spaCy, espeak-ng, and GPL (`22.4×` smaller disk, `16.1×` less RAM, `76.6×` 1T). | **`16.7 MiB`** | **`98 MB`** (`55.6 MB` 1-utt) | `1.64%` |
| **`v3.0.0`** | **`ShuoTTS`** | **Complete architectural break**: replaced Kokoro teacher, Paradee 8M backbone, `vhead` decoder, and `jieba`/`pypinyin` front end with Qwen3-TTS-1.7B `V7c` distillation, Mainland neural `g2pO`, 4-step `S3-v2 Harmonic-Sharp` Flow-Matching DiT, and MIT `Vocos-24kHz` inside **one `29.94 MiB` `P8M2` file**. | **`31.6 MiB`** (`0` dicts) | **`147 MB`** (`63.8 MB` 1-utt) | **`0.99%`** (`0.98%` core) |

> Full historical commit trail, `v1.2.1` held-out 600 vs Kokoro-82M numbers, and legacy `P8M1` / ONNX support remain intact inside this repository and in the [Versions chapter of the Illustrated Guide](https://green-dalii.github.io/shuo-tts/journey.html).

## Documentation

| Document | Audience | Contents |
|---|---|---|
| [**Illustrated Guide (7 chapters, EN / 中文)**](https://green-dalii.github.io/shuo-tts/) | Everyone | Visual walkthrough of architecture, data, training, 7-arm benchmarks, version evolution, and limits (offline static site under [`docs/presentations/`](docs/presentations/README.md)) |
| [**Hosted Browser Demo (HF Space)**](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) | Everyone | `ShuoTTS v3.0.0` studio audio A/B showcase + live client-side WebAssembly sandbox |
| [**Native Rust Runtime (`native/README.md`)**](native/README.md) | App / edge developers | `shuotts` CLI, `libparadee_ffi` C ABI, `shuotts.py`, cross-compilation, streaming PCM |
| [**Quickstart**](docs/en/quickstart.md) · [**API**](docs/en/api.md) · [**Deployment**](docs/en/deployment.md) ([中文](docs/zh-CN/deployment.md)) · [**FAQ**](docs/en/faq.md) | Developers | Full docs index in [`docs/README.md`](docs/README.md) |
| [**Hugging Face Model Card**](release/README.md) · [**Public-400 Benchmarks**](release/benchmarks/README.md) | Evaluators | Per-utterance JSONL, sizes, hashes, and legacy `v1.2 / v2.0` held-out 600 table |
| [**Roadmap**](ROADMAP.md) · [**Changelog**](CHANGELOG.md) · [**Research Notes**](reference/research/README.md) | Contributors | Full S0–S3 engineering logs, negative results (`v25-strong-teacher-exploration.md`), and `v3.1.0` roadmap |

## Contributing

Bug reports, benchmarks on x86/ARM/mobile, C/Swift/Kotlin bindings, and `v3.1.0` prosody research are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) ([中文贡献指南](CONTRIBUTING.zh-CN.md)), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [SUPPORT.md](SUPPORT.md), and [SECURITY.md](SECURITY.md).

## License and citation

- **ShuoTTS `v3.0.0` pure-Rust runtime, `shuotts_v3.0.bin` weights, and `v2.0.0` runtime: Apache-2.0 (with MIT `Vocos-24kHz` vocoder weights) — zero GPL dependencies.**
- **Acknowledgements & lineage**:
  - `ShuoTTS v3.0.0` acoustic distillation uses synthetic bilingual speech from [Qwen3-TTS-1.7B](https://github.com/QwenLM/Qwen3-TTS) (Apache-2.0) and pairs with the [Vocos-24kHz](https://github.com/gemelo-ai/vocos) vocoder (MIT, Hubert Siuzdak).
  - Earlier generations (`v1.0–v2.0`, formerly published as `Paradee-zh`) were distilled from [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) (Apache-2.0) on the 8M two-half architecture of [Paradee](https://github.com/sahilmahendrakar/paradee) (Apache-2.0, Sahil Mahendrakar). Full third-party attributions live in [`NOTICE`](NOTICE) and [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md).

```bibtex
@software{shuotts_2026,
  title   = {ShuoTTS: Single-File Pure-Rust Bilingual (Mandarin + English) Edge TTS},
  author  = {the ShuoTTS authors},
  year    = {2026},
  version = {3.0.0},
  url     = {https://github.com/green-dalii/shuo-tts}
}
```
