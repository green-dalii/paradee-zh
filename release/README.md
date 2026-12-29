---
license: apache-2.0
language:
  - zh
  - en
library_name: onnx
pipeline_tag: text-to-speech
pretty_name: ShuoTTS v3.0.0 — 29.9 MiB Single-File Pure-Rust Bilingual TTS (Mandarin + English)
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
  - name: ShuoTTS-v3.0.0
    results:
      - task:
          type: text-to-speech
          name: Text-to-Speech
        dataset:
          name: ShuoTTS Public-400 (200 Mandarin / 100 English / 100 code-switch)
          type: shuotts-public-400
        metrics:
          - type: cer
            value: 0.99
            name: Mandarin CER ↓ (ShuoTTS v3.0.0, Paraformer-zh)
          - type: wer
            value: 0.78
            name: English WER ↓ (ShuoTTS v3.0.0, Whisper large-v3)
          - type: cer
            value: 2.71
            name: Code-switch CER ↓ (ShuoTTS v3.0.0, Whisper large-v3)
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

# ShuoTTS v3.0.0 — Single-File Pure-Rust Bilingual Edge TTS (`29.94 MiB`, 0 External Dicts, 0 GPL)

**English** | **中文** → [中文摘要](#中文摘要) · [完整中文 README](https://github.com/green-dalii/shuo-tts/blob/main/README.zh-CN.md)

[![HF Space: Live Demo](https://img.shields.io/badge/%F0%9F%A4%97%20Space-live%20demo-yellow)](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)
[![GitHub](https://img.shields.io/github/stars/green-dalii/shuo-tts?style=flat&label=GitHub&logo=github&color=181717)](https://github.com/green-dalii/shuo-tts)
[![CI](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](https://github.com/green-dalii/shuo-tts/blob/main/LICENSE)
[![v3.0.0 Single-File: 29.9 MiB](https://img.shields.io/badge/ShuoTTS%20v3.0.0-29.9%20MiB%20single%20file-0b6e61.svg)](https://huggingface.co/greenerdalii/shuo-tts)
[![v2.0.0 Compact 8M: 16.7 MiB](https://img.shields.io/badge/Legacy%20v2.0.0-16.7%20MiB%20Rust-197a4b.svg)](https://huggingface.co/greenerdalii/shuo-tts)
[![v1.2.1 Browser ONNX: 8.46 MB](https://img.shields.io/badge/Legacy%20v1.2.1-8.46%20MB%20ONNX-2f6f4e.svg)](https://huggingface.co/greenerdalii/shuo-tts)

**▶ Listen & synthesize live in your browser:** [**ShuoTTS Live Demo Space**](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) — runs **`ShuoTTS v3.0.0`** itself compiled to a **`986 KB` pure-Rust WebAssembly SIMD128 engine (`6.0×` real time in Chrome, zero ONNX Runtime, zero backend, zero API key)** alongside studio audio A/B comparisons.

**Contents:** [At a glance](#whats-new) · [Quickstart](#quickstart) · [Audio Samples](#samples) · [Evaluation](#evaluation) · [Footprint](#footprint) · [Training & Architecture](#training) · [Legacy v2.0 / v1.2 Compatibility](#legacy) · [Uses and limits](#limits) · [License & Citation](#license-and-attribution) · [中文摘要](#中文摘要)

**ShuoTTS `v3.0.0`** (evolved from `Paradee-zh v1–v2` into an independent architecture) is a **single-file, zero-dependency pure-Rust bilingual TTS** for Mandarin, English, and in-sentence code-switching (`你得做个称职的母亲，帮我 check 一下 latency！`). Everything — neural Mandarin front end (`g2pO`), embedded English G2P, 4-step Flow-Matching DiT (`S3-v2 Harmonic-Sharp`), and MIT `Vocos-24kHz` neural vocoder — ships inside **one `29.94 MiB` mmap-ready file (`shuotts_v3.0.bin`, `28.00M` INT8 parameters)**.

<a id="whats-new"></a>
## At a glance (`ShuoTTS v3.0.0` vs Legacy `v2.0.0` & `v1.2.1`)

| Metric | **★ ShuoTTS `v3.0.0` (`shuotts_v3.0.bin`)** | Legacy `v2.0.0` (`paradee_v12.p8m`) | Legacy `v1.2.1` (`paradee_int8.onnx`) |
|---|---|---|---|
| Architecture | Mainland `g2pO` (`1.99M`) + 4-step `S3-v2 Harmonic-Sharp` DiT (`12.48M`) + MIT `Vocos-24kHz` (`13.53M`) | Kokoro-distilled 8M (`7.885M`) + external `paradee_g2p.bin` | Same 8M weights in opset-17 int8 ONNX |
| Teacher | **Qwen3-TTS-1.7B (`V7c`)** | Kokoro-82M-v1.1-zh | Kokoro-82M-v1.1-zh |
| Model file | **`shuotts_v3.0.bin` — 29.94 MiB** (`31,395,036 B`, 1 self-contained file) | `paradee_v12.p8m` (`7.8 MiB`) + `paradee_g2p.bin` (`7.5 MiB`) | `paradee_int8.onnx` (`8.1 MiB` / `8,462,409 B`) |
| **Full-stack disk** | **31.6 MiB** (`94.8%` pure model · `1.6 MiB` CLI · **0 external dicts**) | **16.7 MiB** (weights + G2P + CLI) | 374.7 MiB fresh `pip install` (138.8 MiB runtime) |
| Peak RSS (M1 Pro) | **63.8 MB** 1-utt (`31.6 MB` footprint) · **147 MB** 400-utt batch | **55.6 MB** 1-utt · **98 MB** 400-utt batch | 567 MB zh · 1,570 MB bilingual batch |
| Cold load / 1T Speed | **11.6 ms** load · **39.5× RT** (1T Acc) / 12.4× (1T Rust) | **15.4 ms** load · **76.6× RT** (1T Acc) / **50.4×** (Rust) | 260 ms load · 35.3× (1T) / 47.0× (2T) |
| **Public-400 Quality** | **0.99% zh (`0.98%` core)** · **0.78% en** · **2.71% cs** (**0.921** recall) | 1.64% zh · **0.16% en** · 3.36% cs (0.899 recall) | 1.36% zh · **0.16% en** · 3.70% cs (0.877 recall) |
| Dependencies & License | **0 Python, 0 ORT, 0 `jieba`/`pypinyin`/`spaCy`/`espeak`, 0 GPL** (Apache-2.0 + MIT Vocos) | 0 Python, 0 ORT, 0 GPL (Apache-2.0) | Python + ORT + `espeak-ng` (GPL-3.0 fallback) |

![ShuoTTS v3.0.0 Overview](figures/fig_v3_overview.png)

## Quickstart

### Option A — ShuoTTS `v3.0.0` Pure-Rust Single-File CLI & Zero-Dep Python (Recommended)

Download `shuotts_v3.0.bin` (`29.94 MiB`, `SHA256=2c86b40df0d15cd0c6284c839b184456225c2251a69b0a4d128c6c58b8131af4`) from this repo:

```bash
git clone https://github.com/green-dalii/shuo-tts && cd shuo-tts
cargo build --manifest-path native/Cargo.toml --release

# Mandarin + code-switching — one model file, zero --g2p needed:
./native/target/release/shuotts \
  --model shuotts_v3.0.bin \
  --text "你得做个称职的母亲，帮我 check 一下 latency！" \
  --out out.wav

# Pure English:
./native/target/release/shuotts \
  --model shuotts_v3.0.bin --voice en \
  --text "The quick brown fox jumps over the lazy dog." \
  --out en.wav
```

**Zero-dependency Python (`scripts/shuotts.py`, stdlib `ctypes` only — works on bare `/usr/bin/python3`):**

```python
import sys; sys.path.insert(0, "scripts")
from shuotts import ShuoTTS

tts = ShuoTTS("shuotts_v3.0.bin")
tts.to_wav("这个 PR 我下午再 review 一下，订单金额 12,500 元。", "out.wav")
```

For C / C++ / Swift / Kotlin / Go embedding, link `libparadee_ffi` against `native/crates/paradee-ffi/include/paradee.h` (`g2p_path = NULL`).

### Option B — Legacy `v2.0.0` (16.7 MiB 8M Rust) & `v1.2.1` (8.46 MB ONNX)

Both legacy runtimes remain supported for `<20 MiB` flash targets and browser WebAssembly (`paradee_v12.p8m` + `paradee_g2p.bin` for `v2.0.0`, or `paradee_int8.onnx` + `config.json` + `example.py` / `self_check.py` for `v1.2.1`).

<a id="samples"></a>
## Audio Samples (`ShuoTTS v3.0.0` vs Legacy `v1.2.1`)

| sample | text | ShuoTTS `v3.0.0` (24 kHz) | Legacy `v1.2.1` (`8.46 MB` ONNX) |
|---|---|---|---|
| polyphone + CS | 你得做个称职的母亲，帮我 check 一下 latency！ | [v3_polyphone.wav](samples/v3_polyphone.wav) | — |
| zh_invite | 今天天气很好，我们一起去公园散步吧。 | [v3_zh_invite.wav](samples/v3_zh_invite.wav) | [zh_invite.wav](samples/zh_invite.wav) |
| zh_meeting | 会议改到明天下午三点，请提前十分钟到。 | [v3_zh_meeting.wav](samples/v3_zh_meeting.wav) | [zh_meeting.wav](samples/zh_meeting.wav) |
| zh_numbers | 订单金额是 1,280 元，优惠后 999.5 元。 | [v3_zh_numbers.wav](samples/v3_zh_numbers.wav) | [zh_numbers.wav](samples/zh_numbers.wav) |
| zh_mixed | 这个 PR 我下午再 review 一下，CI 通过就 merge。 | [v3_zh_mixed.wav](samples/v3_zh_mixed.wav) | [zh_mixed.wav](samples/zh_mixed.wav) |
| cs_latency | 把这个 API 的 latency 从 120 毫秒降到 80 毫秒。 | [v3_cs_latency.wav](samples/v3_cs_latency.wav) | [cs_latency.wav](samples/cs_latency.wav) |
| en_demo | The quick brown fox jumps over the lazy dog. | [v3_en_demo.wav](samples/v3_en_demo.wav) | [en_demo.wav](samples/en_demo.wav) |

<a id="evaluation"></a>
## Evaluation

### 1. Public-400 Horizontal Benchmark (12 Systems: Compact Edge + Modern `0.35B–1.9B` Models)

Fixed public 400-sentence set (200 zh / 100 en / 100 cs, Apache-2.0) comparing **`ShuoTTS v3.0.0`**, legacy `v2.0.0` / `v1.2.1`, compact edge baselines (Apple M1 Pro CPU), and five modern `0.35B–1.9B` bilingual models (NVIDIA Tesla T4 GPU `BS=1`, scored by identical local ASR instruments; `VoxCPM1.5` also calibrated on M1 Pro CPU at `0.194×` RT / `5,016 MB` RSS). Every row is traceable to per-utterance JSONL under [`benchmarks/README.md`](benchmarks/README.md):

| System | Params | Model | Full Stack | Peak Memory | Load | Speed (1-stream) | zh CER ↓ (core) | en WER ↓ | cs CER ↓ | cs EN recall ↑ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **★ ShuoTTS `v3.0.0` (Rust `P8M2`)** | **28.0M** | **29.9 MiB** | **31.6 MiB** | **147 MB** (63.8 1-utt) | **11.6 ms** | **39.5×** (1T CPU) | **0.99%** (**0.98%**) | 0.78% | **2.71%** | **0.921** |
| Legacy `v2.0.0` (Rust 8M) | 7.9M | 7.8 MiB | **16.7 MiB** | **98 MB** (55.6 1-utt) | 15.4 ms | **76.6×** (1T CPU) | 1.64% (1.91%) | **0.16%** | 3.36% | 0.899 |
| Legacy `v1.2.1` (ONNX) | 7.9M | 8.1 MiB | 374.7 MiB | 1,570 MB (567 zh) | 260 ms | 47.0× (2T CPU) | 1.36% (1.58%) | **0.16%** | 3.70% | 0.877 |
| Kokoro-82M (fp32) | 82.0M | 624.1 MiB | 1,424.2 MiB | 4,120 MB | 3.18 s | 8.5× (CPU) | 2.34% (1.13%) | **0.08%** | 4.40% | 0.864 |
| Piper (VITS fp32, no CS) | 15.7M | 120.5 MiB | 268.9 MiB | 768 MB | 0.39 s | 39.0× (CPU) | 10.35% (8.46%) | 0.23% | n/a | n/a |
| PrimeTTS v2.1 (16 kHz) | 37.9M | 111.5 MiB | 1,595.6 MiB | 1,988 MB | 3.97 s | 17.2× (CPU) | 8.88% (7.65%) | 3.81% | 10.73% | 0.724 |
| MeloTTS (VITS + 2×BERT) | 51.9M | 396.1 MiB | 3,814.5 MiB | 5,166 MB | 2.99 s | 5.3× (CPU) | 6.24% (3.86%) | 0.85% | 13.05% | 0.633 |
| **Qwen3-TTS-1.7B** (`v3` teacher) | 1,916.7M | 4,310.8 MiB | 5,537.9 MiB | 6.0 GB + 8.3 GB VRAM | 19.47 s | 0.33× (T4 GPU) | 2.10% (1.69%) | 0.39% | 4.15% | 0.850 |
| **Qwen3-TTS-0.6B** | 905.8M | 2,382.6 MiB | 3,609.8 MiB | 4.4 GB + 6.5 GB VRAM | 2.68 s | 0.33× (T4 GPU) | 1.63% (1.32%) | 0.39% | 4.35% | 0.862 |
| **VoxCPM1.5** (44.1 kHz) | 888.2M | 1,862.9 MiB | 3,089.2 MiB | 8.2 GB + 2.8 GB VRAM | 17.28 s | 0.83× T4 (0.19× CPU) | 2.54% (1.35%) | 0.31% | 2.73% | 0.897 |
| **CosyVoice2-0.5B** | 639.2M | 4,631.5 MiB | 6,525.0 MiB | 5.8 GB + 2.8 GB VRAM | 23.34 s | 0.90× (T4 GPU) | 2.51% (1.90%) | 0.70% | 11.66% | 0.603 |
| **F5-TTS Base** (no ZH TN) | 350.6M | 1,337.8 MiB | 2,564.1 MiB | 6.0 GB + 2.0 GB VRAM | 14.60 s | 1.83× (T4 GPU) | 12.51% (1.54%) | 0.39% | 4.75% | 0.833 |

![Full-stack size vs Mandarin accuracy across 12 systems](figures/fig_horizontal.png)

<a id="footprint"></a>
## Footprint & Stacked Breakdown

![Full-stack footprint across all 12 systems](figures/fig_footprint.png)

*What to look at*: raw model file sizes hide 55–98% runtime/front-end bloat in Python/PyTorch/ONNX stacks. **`ShuoTTS v3.0.0`** puts `94.8%` of its `31.6 MiB` full stack into pure model weights (`29.9 MiB`), with `0` external dictionaries and a `1.6 MiB` static binary — **45–121× smaller on disk** than PyTorch/BERT edge baselines and **81–206× smaller** than modern `0.35B–1.9B` models (with **55–97× lower RAM + VRAM**), while leading all 12 systems on Mandarin (`0.99%`) and code-switch (`2.71%`) CER. Honest trade-off: large models lead on pure English WER (`0.31%–0.39%` vs `0.78%`) and support zero-shot voice cloning / multi-speaker synthesis.

<a id="training"></a>
## Architecture & Distillation (`ShuoTTS v3.0.0`)

- **Distillation teacher**: Apache-2.0 `Qwen3-TTS-1.7B` generating 12,000 studio-grade bilingual sentences in unified single speaker `V7c_SelfBoot_L`.
- **Front end (`g2pO`, `1.99M` INT8)**: 4-layer RoPE Conformer trained on Mainland standard Mandarin readings (stripping Taiwanese variants such as `和=han4`) + `168 KB` gzip compound table + `2.40 MB` embedded English PG2P — `226/226 = 100.00%` PyTorch↔Rust parity in `0.86 ms/sentence`.
- **Acoustic backbone (`S3-v2 Harmonic-Sharp`, `12.48M` INT8)**: dual-stream Hanzi + phoneme encoder, global RoPE duration predictor, `/` token scrubbing, harmonic-sharp spectral objective distilled to **4-step CFG=1.7** rectified-flow DiT (`temp=0.40`).
- **Vocoder (`Vocos-24kHz`, `13.53M` INT8, MIT)**: per-channel symmetric INT8 quantization of official `charactr/vocos-mel-24khz` (93.75 Hz 100-Mel → 24 kHz, `CAM++ 0.9895` vs FP32).
- **Numerical parity**: PyTorch INT8 ↔ pure-Rust `P8M2` achieves exact duration match, `mel_mae = 1e-6`, and **`+80.99 .. +95.01 dB` SI-SDR** across `zh / cs / en`.

<a id="legacy"></a>
## Evolution & Lineage (`Paradee-zh` → `ShuoTTS`)

`ShuoTTS` evolved directly out of our **`Paradee-zh`** project:
- **`v1.0.0` – `v1.2.1` (`Paradee-zh`, Python + ONNX)**: began by distilling `Kokoro-82M-v1.1-zh` onto Sahil Mahendrakar's 8M two-half `Paradee` architecture (`7.885M` params, `8.46 MB` int8 ONNX), adding voice selection (`zf_023`), the B1 polyphone layer, third-tone contour repair (`17.90% → 5.79%`), and a client-side WebAssembly demo.
- **`v2.0.0` (`Paradee-zh`, Pure-Rust 8M)**: kept the exact `v1.2` 8M weights (`P8M1`) and replaced Python, ONNX Runtime, spaCy, and espeak-ng with our 5-crate zero-dependency pure-Rust engine (`16.7 MiB` full stack, `76.6×` 1T, `0` GPL).
- **`v3.0.0` (`ShuoTTS`, Single-File `P8M2`)**: replaced the teacher (`Qwen3-TTS-1.7B V7c`), front end (Mainland neural `g2pO`, zero `jieba`/`pypinyin`), acoustic backbone (4-step `S3-v2 Harmonic-Sharp` Flow-Matching DiT), and vocoder (MIT `Vocos-24kHz`) inside one `29.94 MiB` file — 0% Paradee/Kokoro weights or architecture remaining, hence the independent **`ShuoTTS`** name.

### Legacy `v1.2 / v2.0` Held-Out 600 vs Kokoro-82M Teacher

Preserved for historical continuity of the `v1.2.1` ONNX / `v2.0.0` 8M Rust weights (`7.885M` params, derived from Paradee-8M v1.3 & Kokoro-82M-v1.1-zh):

| Metric | Student (`v1.2 / v2.0`) | Teacher (Kokoro-82M-v1.1-zh) |
|---|---|---|
| Mandarin CER (Paraformer-zh) ↓ | **8.49 %** | 8.84 % |
| English WER (Whisper large-v3) ↓ | **3.31 %** | 3.45 % |
| Code-switch CER (Whisper) ↓ | **3.79 %** | 5.75 % |
| Code-switch English-word recall ↑ | **0.8467** | 0.7983 |
| UTMOS22 zh ↑ | **3.57** | 3.95 |
| UTMOS22 en ↑ | **4.38** | 4.52 |
| UTMOS22 cs ↑ | **3.99** | 4.22 |
| Speaker similarity vs teacher (CAM++) ↑ | 0.9445 | — (self 0.9272) |

![Legacy v1.2/v2.0 quality against Kokoro teacher](figures/fig_heldout_vs_teacher.png)

<a id="bias-risks-and-limitations"></a>
<a id="limits"></a>
## Uses and limits

- **Good for**: offline desktop/mobile/embedded/server CPU Mandarin + English + code-switching synthesis where **single-file 29.9 MiB packaging**, **<65 MB single-utterance RAM**, **sub-1% Mandarin CER**, **39.5× 1T speed**, determinism, and **0 GPL** matter.
- **Out of scope**: voice cloning, multi-speaker dialogue, singing, emotional control, languages beyond Mandarin and English.
- **No human MOS**: blind preference/admissibility tests only; UTMOS22 is monotone in silence (`r = +0.977`) and reverses on real human Mandarin recordings.
- **`v3.1.0` polish items**: default pace is slightly relaxed; mild word-boundary separation on some clauses; English & code-switched English carries a slight Mandarin accent vs native GT.

<a id="license-and-attribution"></a>
## Licence, attribution, and citation

- **ShuoTTS `v3.0.0` (`shuotts_v3.0.bin` + pure-Rust runtime): Apache-2.0, with MIT `Vocos-24kHz` vocoder weights — zero GPL.**
- **Distillation & upstream credits**: `Qwen3-TTS-1.7B` (Apache-2.0), `Vocos` (MIT, Hubert Siuzdak), and legacy `v1–v2` lineage `Paradee` (Apache-2.0, Sahil Mahendrakar) & `Kokoro-82M-v1.1-zh` (Apache-2.0).

```bibtex
@software{shuotts_2026,
  title   = {ShuoTTS: Single-File Pure-Rust Bilingual (Mandarin + English) Edge TTS},
  author  = {the ShuoTTS authors},
  year    = {2026},
  version = {3.0.0},
  url     = {https://github.com/green-dalii/shuo-tts}
}
```

---

## 中文摘要

**ShuoTTS `v3.0.0`**（由 `Paradee-zh` 全面重构升级而来的独立新一代双语端侧 TTS）将**大陆普通话神经前端 `g2pO`（`1.99M`，零 `jieba`/零 `pypinyin`）+ 4 步 `S3-v2 Harmonic-Sharp` 流匹配 DiT（`12.48M`，由 Apache-2.0 强教师 Qwen3-TTS-1.7B `V7c` 蒸馏）+ 原版 MIT `Vocos-24kHz` 声码器（`13.53M`）**三合一打包为**单个 `29.94 MiB` 的 `shuotts_v3.0.bin`**，配合纯 Rust 零拷贝推理引擎（含 `shuotts` CLI 全栈仅 **`31.6 MiB`**，**94.8% 为纯模型本体**，零外挂词典、零 Python、零 ONNX Runtime、零 GPL）。

- **Public-400 12 系统横向实测（含 0.35B–1.9B 大模型对照）**：普通话 CER **`0.99%`（核心正文 `0.98%`）**、中英混读 CER **`2.71%`**、混读英文词召回 **`0.921`** 三项全面领先全部 12 系统（含 `Qwen3-TTS-1.7B`、`Qwen3-TTS-0.6B`、`VoxCPM1.5`、`CosyVoice2-0.5B`、`F5-TTS` 与 `Kokoro-82M`），单核 CPU **`39.5×` 实时**（比大参数模型在 NVIDIA T4 GPU 上快 `21–120×`），浏览器 WASM SIMD128 单核 **`6.0×` 实时**，单句峰值 **`63.8 MB` RSS**。
- **历史兼容线**：同时保留 `v2.0.0`（`16.7 MiB` 超轻 8M 纯 Rust，`76.6×` 单核）与 `v1.2.1`（`8.46 MB` int8 ONNX，支持浏览器免安装 WebAssembly 试听）。
- **入口**：[GitHub 源码与中文 README](https://github.com/green-dalii/shuo-tts/blob/main/README.zh-CN.md) · [在线试听 Demo Space](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) · [在线中英七章图解导览](https://green-dalii.github.io/shuo-tts/zh-CN/)
