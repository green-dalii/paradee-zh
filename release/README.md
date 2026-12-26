---
license: apache-2.0
language:
  - zh
  - en
library_name: onnx
pipeline_tag: text-to-speech
pretty_name: Paradee-zh 8M (v2.0.0 Pure-Rust Native + int8 ONNX) — bilingual Mandarin + English TTS
base_model:
  - hexgrad/Kokoro-82M-v1.1-zh
  - sahilmahendrakar/Paradee-8M-v1.3
tags:
  - text-to-speech
  - tts
  - rust
  - native
  - zero-dependency
  - no-gpl
  - streaming
  - onnx
  - int8
  - quantized
  - kokoro
  - paradee
  - distillation
  - code-switching
  - bilingual
  - mandarin
  - chinese
  - english
  - edge
  - tiny
  - cpu
metrics:
  - cer
  - wer
  - utmos
  - speaker-similarity
model-index:
  - name: Paradee-zh-8M-v2.0.0
    results:
      - task:
          type: text-to-speech
          name: Text-to-Speech
        dataset:
          name: Paradee-zh held-out set (200 Mandarin / 200 English / 200 code-switch)
          type: paradee-zh-heldout-600
        metrics:
          - type: cer
            value: 8.49
            name: Mandarin CER ↓ (Paraformer-zh)
          - type: wer
            value: 3.31
            name: English WER ↓ (Whisper large-v3)
          - type: cer
            value: 3.79
            name: Code-switch CER ↓ (Whisper large-v3)
          - type: speaker-similarity
            value: 0.9445
            name: Speaker similarity vs teacher ↑ (CAM++)
          - type: utmos
            value: 3.57
            name: UTMOS22 zh ↑ (relative only)
      - task:
          type: text-to-speech
          name: Text-to-Speech
        dataset:
          name: Paradee-zh Public-400 (200 Mandarin / 100 English / 100 code-switch, v2.0.0 Rust)
          type: paradee-zh-public-400
        metrics:
          - type: cer
            value: 1.64
            name: Mandarin CER ↓ (v2.0.0 Rust, Paraformer-zh)
          - type: wer
            value: 0.16
            name: English WER ↓ (v2.0.0 Rust, Whisper large-v3)
          - type: cer
            value: 3.36
            name: Code-switch CER ↓ (v2.0.0 Rust, Whisper large-v3)
---

# Paradee-zh v2.5.0 — Bilingual Edge TTS in Pure Rust (29.9 MiB Single-File P8M2 · 16.7 MiB 8M · 8.46 MB ONNX)

**English** | **中文** → [中文摘要](#中文摘要) · [完整中文 README](https://github.com/green-dalii/paradee-zh/blob/main/README.zh-CN.md)

[![HF Space: live demo](https://img.shields.io/badge/%F0%9F%A4%97%20Space-live%20demo-yellow)](https://huggingface.co/spaces/greenerdalii/paradee-zh-demo)
[![GitHub stars](https://img.shields.io/github/stars/green-dalii/paradee-zh?style=flat&label=GitHub&logo=github&color=181717)](https://github.com/green-dalii/paradee-zh)
[![CI](https://github.com/green-dalii/paradee-zh/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/paradee-zh/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](https://github.com/green-dalii/paradee-zh/blob/main/LICENSE)
[![v2.5.0 Single-File P8M2: 29.9 MiB](https://img.shields.io/badge/v2.5.0%20Rust-29.9%20MiB%20single%20file-146c43.svg)](https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual)
[![v2.0.0 Rust: 16.7 MiB](https://img.shields.io/badge/v2.0.0%20Rust-16.7%20MiB%20%C2%B7%2076.6%C3%97-1f6f50.svg)](https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual)
[![v1.2.1 ONNX: 8.46 MB int8](https://img.shields.io/badge/v1.2.1%20ONNX-8.46%20MB%20int8-2f6f4e.svg)](https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual)

**▶ No install, runs in your browser:** [**hosted demo**](https://huggingface.co/spaces/greenerdalii/paradee-zh-demo) — executed client-side by ONNX Runtime Web (wasm); no backend, no API key, your text never leaves the tab.

**Contents:** [What's new in v2.0.0](#whats-new) · [Try it](#try-it) · [Quickstart](#quickstart) · [Samples](#samples) · [Evaluation](#evaluation) · [Upstream relationship](#upstream) · [Footprint](#footprint) · [Training](#training) · [Uses and limits](#limits) · [Determinism](#determinism) · [License](#license-and-attribution) · [Citation](#citation) · [中文摘要](#中文摘要)

An **8M-parameter (7.885M)** bilingual text-to-speech model that speaks Mandarin, English, and sentences that
mix them (`这个 PR 我下午再 review 一下`). Distilled from
[Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) on the two-half architecture of
[Paradee](https://github.com/sahilmahendrakar/paradee), this repository now ships **two production runtimes**
for the exact same `v1.2` weights:

1. **`v2.0.0` Pure-Rust Native Runtime (Recommended for local / edge / embedded):** `paradee_v12.p8m` (`8.14 MB`
   64B-aligned mmap weights) + `paradee_g2p.bin` (`7.83 MB` mmap bilingual front end) + `1.49 MB` CLI / `1.41 MB`
   C ABI (`libparadee_ffi` + `include/paradee.h`) + stdlib-only zero-dependency `paradee_native.py`.
   **Zero Python, zero ONNX Runtime, zero spaCy, zero espeak-ng, zero GPL.**
2. **`v1.2.1` int8 ONNX Runtime (Browser / legacy Python compat):** single `8.46 MB` `paradee_int8.onnx` +
   `config.json` + `paradee_zh.py`, also powers the client-side WebAssembly demo.

<a id="whats-new"></a>
## At a glance (`v2.0.0` Pure-Rust vs `v1.2.1` ONNX)

| Metric | `v2.0.0` Pure-Rust Native (`paradee_v12.p8m`) | `v1.2.1` int8 ONNX (`paradee_int8.onnx`) |
|---|---|---|
| Full-stack disk | **16.7 MiB** (22.4× smaller; weights + G2P + CLI) | 374.7 MiB fresh `pip install` (138.8 MiB runtime) |
| Weight file | **`paradee_v12.p8m` — 8.14 MB** (per-row int8, 2× lower quant error) | `paradee_int8.onnx` — 8.46 MB (8,462,409 B, opset 17) |
| Peak RSS | **55.6 MB** longest single utt · **98 MB** 400-utt bilingual batch (16.1× lower) | 567 MB (Mandarin) · 1,570 MB (bilingual batch) |
| Cold load / TTFA | **15.4 ms** load (`5.8 ms` warm) · **37.7 ms** cold `--stream-pcm` TTFA | 260 ms ORT load + ~2.4 s first call |
| Speed (Apple M1 Pro, CPU) | **76.6× RT** (1T Accelerate) · **50.4× RT** (1T portable pure Rust) | 35–37× RT (1T) · 47–55× RT (2T) |
| Public-400 quality | zh CER 1.64 % · en WER **0.16 %** · **cs CER 3.36 %** · **cs EN recall 0.899** | zh CER **1.36 %** · en WER **0.16 %** · cs CER 3.70 % · cs EN recall 0.877 |
| Features | `--b1` (340/340 exact), `--tolerant`, `--timestamps`, `--stream-pcm`, C ABI, `from_bytes()` | Python API, `stream()`, `with_timestamps()`, browser ORT-Web |
| Voices | `zf_023` (Mandarin + in-sentence English) and `af_heart` (English) | same |
| Licence | **Apache-2.0, 0 GPL** (code, G2P tables, weights) | Apache-2.0 (`espeak-ng` fallback via pip is GPL-3.0) |

![Paradee-zh v2.0.0 Pure-Rust Native vs v1.2.1 Python + ONNX](figures/fig_v2_overview.png)

**Not for**: voice cloning, languages other than Mandarin/English, singing or emotional control,
long-form audiobooks. See [Uses and limits](#uses-and-limits).

<a id="try-it"></a>
## Try it

| Route | What you get | What it costs |
|---|---|---|
| **Local (`v2.5.0` flagship single-file Rust `P8M2`)** — recommended | **One self-contained `29.94 MiB` `paradee_v25.p8m` file**: Mainland neural `g2pO` (`1.99M`) + 4-step `S3-v2 Harmonic-Sharp` Flow-Matching DiT (`12.48M`) + MIT `Vocos-24kHz` (`13.53M`), distilled from Qwen3-TTS-1.7B `V7c`. Public-400 **`0.99%` zh CER (`0.98%` core)**, **`0.78%` en WER**, **`2.71%` cs CER (`0.921` recall)**, **39.5× RT (1T)**. | **31.6 MiB full stack** (`.p8m` + CLI), **63.8 MB** single-utt RSS (`31.6 MB` footprint), **0 `--g2p` / `jieba` / Python / ORT / GPL**. |
| **Local (`v2.0.0` ultra-compact 8M pure-Rust `P8M1`)** | `paradee_v12.p8m` + `paradee_g2p.bin` + CLI / C ABI / zero-dep `paradee_native.py`. **76.6× RT on 1 thread** (Accelerate) / **50.4×** pure Rust; **37.7 ms** cold TTFA; `--b1`, `--tolerant`, `--timestamps`, `--stream-pcm`. | **16.7 MiB full stack**, **55.6 MB** single-utt RSS (**98 MB** 400-utt batch), **0 Python / 0 ONNX Runtime / 0 GPL**. |
| **[Hosted demo](https://huggingface.co/spaces/greenerdalii/paradee-zh-demo)** — static Space, no backend | `paradee_int8.onnx` executed in your tab by ONNX Runtime Web. Preset sentences plus free Chinese / English / code-switched text. | Nothing to install. First screen ≈ 10.9 MB; **21–22× real time** on 4 wasm threads. |
| **[Illustrated guide](https://green-dalii.github.io/paradee-zh/)** | Seven chapters (English / 中文) — data, architecture (`v1.2`–`v2.5`), training, 7-arm benchmarks, versions, limits. | Static HTML, works offline. |
| **Local (`v1.2.1` Python + ONNX)** — compat path | `pip install` + `paradee_int8.onnx` (`8.46 MB`), **35–37× RT on 1 CPU thread**. | 374.7 MiB fresh install; 567–1,570 MB RSS. |

## Resources

| What | Where |
|---|---|
| Source, native Rust workspace (`native/`), issues | https://github.com/green-dalii/paradee-zh |
| Native Rust runtime guide (CLI, C ABI, `paradee_native.py`) | https://github.com/green-dalii/paradee-zh/blob/main/native/README.md |
| Illustrated guide (7 chapters, English + 中文, offline) | https://green-dalii.github.io/paradee-zh/ |
| **Hosted demo** — static Space, runs client-side, no backend | https://huggingface.co/spaces/greenerdalii/paradee-zh-demo |
| Chinese README | https://github.com/green-dalii/paradee-zh/blob/main/README.zh-CN.md |
| User documentation (quickstart, API, deployment, FAQ) | https://github.com/green-dalii/paradee-zh/tree/main/docs |
| Fixed Public-400 benchmark (6 system arms + per-utterance scores) | [benchmarks/README.md](benchmarks/README.md) · https://github.com/green-dalii/paradee-zh/tree/main/release/benchmarks |
| Runnable example and post-download self-check | [example.py](example.py) · [self_check.py](self_check.py) |
| Frozen number manifests (sha256-pinned) | https://github.com/green-dalii/paradee-zh/tree/main/baseline |
| How to cite | [CITATION.cff](https://github.com/green-dalii/paradee-zh/blob/main/CITATION.cff) |

## Quickstart

### Option A — `v2.0.0` Pure-Rust Native Runtime (16.7 MiB full stack, 0 Python / 0 ORT / 0 GPL)

Download `paradee_v12.p8m` (`8.14 MB`) and `paradee_g2p.bin` (`7.83 MB`) from this repo, then build the
standalone CLI and C ABI shared library from source (`native/`):

```bash
git clone https://github.com/green-dalii/paradee-zh && cd paradee-zh
cargo build --manifest-path native/Cargo.toml --release

# Synthesize Mandarin / code-switched / English WAV:
./native/target/release/paradee-cli \
  --model paradee_v12.p8m --g2p paradee_g2p.bin \
  --voice zh --b1 --tolerant \
  --text "这个 PR 我下午再 review 一下，订单金额 12,500 元。" \
  --out out.wav

# Streaming 24 kHz s16le PCM to stdout (37.7 ms cold TTFA, byte-identical to WAV):
./native/target/release/paradee-cli \
  --model paradee_v12.p8m --g2p paradee_g2p.bin \
  --voice zh --stream-pcm --text "第一句马上出声。第二句紧随其后。" > out.pcm
```

**Zero-dependency Python (`paradee_native.py`, stdlib `ctypes` only — works on bare `/usr/bin/python3`, 0 pip packages):**

```python
from paradee_native import ParadeeNative

tts = ParadeeNative("paradee_v12.p8m", "paradee_g2p.bin", b1=True, tolerant=True)
tts.to_wav("帮我 check 一下 latency。", "out.wav", voice="zh")
pcm, words = tts.with_timestamps("今天天气很好。", voice="zh")
```

For C / C++ / Swift / Kotlin / Go embedding, link `libparadee_ffi` against `include/paradee.h`.

### Option B — `v1.2.1` Python + ONNX Runtime

```bash
pip install -r requirements.txt
python -m spacy download en_core_web_sm   # English only; pip cannot install spaCy models
python self_check.py        # sha256 -> load -> 3 sentences -> determinism -> OOV
python example.py           # writes samples/example_{zh,mixed,en}.wav
```

```python
import sys; sys.path.insert(0, ".")
from paradee_zh import ParadeeZhEn

tts = ParadeeZhEn("paradee_int8.onnx", "config.json")     # threads=1 by default
wav = tts("今天天气很好。", voice="zh")                      # float32 numpy, 24 kHz
wav = tts("这个 PR 我下午再 review 一下。", voice="zh")       # in-sentence code-switching
wav, words = tts.with_timestamps("hello there", voice="en") # word-level timestamps
```

`voice` accepts a voice name or a language alias (`"zh"` → `zf_023`, `"en"` → `af_heart`).
Unreadable input raises `OOVError` (strict by default) instead of silently dropping words; enable tolerant mode
(`--tolerant` in v2.0.0 / `PARADEE_ZH_TOLERANT=1` in v1.2.1) to drop-and-record instead.

## Samples

All samples are generated by `example.py` with the shipped graph, `threads=1` and
`PARADEE_ZH_NOISE_SEED=20261115`; `samples.json` records text, voice and sha256.

| sample | voice | text |
|---|---|---|
| [zh_invite](samples/zh_invite.wav) | zf_023 | 今天天气很好，我们一起去公园散步吧。 |
| [zh_meeting](samples/zh_meeting.wav) | zf_023 | 会议改到明天下午三点，请提前十分钟到。 |
| [zh_numbers](samples/zh_numbers.wav) | zf_023 | 订单金额是 1,280 元，优惠后 999.5 元。 |
| [zh_mixed](samples/zh_mixed.wav) | zf_023 | 这个 PR 我下午再 review 一下，CI 通过就 merge。 |
| [cs_latency](samples/cs_latency.wav) | zf_023 | 把这个 API 的 latency 从 120 毫秒降到 80 毫秒。 |
| [en_demo](samples/en_demo.wav) | af_heart | The quick brown fox jumps over the lazy dog. |

## Evaluation

### 1. Public-400 Horizontal Benchmark (6 System Arms, Same Machine & Instruments)

Fixed public 400-sentence set (200 zh / 100 en / 100 cs, Apache-2.0) comparing **`v2.0.0` pure-Rust native**
and **`v1.2.1` int8 ONNX** against Kokoro-82M, Piper, MeloTTS and PrimeTTS v2.1. Every single row is traceable
to per-utterance JSONL under [`benchmarks/results/`](benchmarks/README.md).

| System | Full stack | Peak RSS | Load | Speed (M1 Pro) | zh CER ↓ | en WER ↓ | cs CER ↓ | cs EN recall ↑ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`v2.0.0` Pure-Rust (`v2_native`)** | **16.7 MiB** | **98 MB** (55.6 MB 1-utt) | **15.4 ms** | **76.6× (1T Acc) / 50.4× (1T Rust)** | 1.64 % | **0.16 %** | **3.36 %** | **0.899** |
| `v1.2.1` int8 ONNX (`ours`) | 374.7 MiB | 1,570 MB (567 MB zh) | 260 ms | 47.0× (2T ORT) | **1.36 %** | **0.16 %** | 3.70 % | 0.877 |
| Kokoro-82M (teacher, fp32) | 1,424.2 MiB | 4,120 MB | 3.18 s | 8.5× | 2.34 % | 0.08 % | 4.40 % | 0.864 |
| Piper (VITS fp32) | 268.9 MiB | 768 MB | 0.39 s | 39.0× | 10.35 % | 0.23 % | n/a | n/a |
| MeloTTS (VITS + BERT) | 3,814.5 MiB | 5,166 MB | 2.99 s | 5.3× | 6.24 % | 0.85 % | 13.05 % | 0.633 |
| PrimeTTS v2.1 (16 kHz) | 1,595.6 MiB | 1,988 MB | 3.97 s | 17.2× | 8.88 % | 3.81 % | 10.73 % | 0.724 |

![Full-stack size vs Mandarin accuracy](figures/fig_horizontal.png)

*What to look at*: the shaded lower-left corner is "smaller **full-stack install** and fewer errors".
**`v2.0.0` Pure-Rust** sits far to the left — **16.7 MiB full stack, 76.6× real time on 1 CPU thread, 0 Python/ORT/GPL** —
and achieves the best code-switching CER (**3.36 %**) and English-term recall (**0.899**) in the entire table.
On Mandarin (`zh`), 192/200 ASR hypotheses between `v2.0.0` and `v1.2.1` are identical (the 1.64 % vs 1.36 % delta
is within deterministic noise-seed variance).

### 2. Against the Teacher (600 Held-Out Sentences)

200 Mandarin, 200 English, 200 code-switch — synthesized by the teacher, never seen in training.

| Metric | Student | Teacher (Kokoro-82M-v1.1-zh) |
|---|---|---|
| Mandarin CER (Paraformer-zh) ↓ | **8.49 %** | 8.84 % |
| English WER (Whisper large-v3) ↓ | **3.31 %** | 3.45 % |
| Code-switch CER (Whisper) ↓ | **3.79 %** | 5.75 % |
| Code-switch English-word recall ↑ | **0.8467** | 0.7983 |
| UTMOS22 zh ↑ | 3.57 | 3.95 |
| UTMOS22 en ↑ | 4.38 | 4.52 |
| UTMOS22 cs ↑ | 3.99 | 4.22 |
| Speaker similarity vs teacher (CAM++) ↑ | 0.9445 | — (self 0.9272) |
| Speed (`v2.0.0` Rust 1T / `v1.2.1` ONNX 1T–2T) | **76.6× (Acc) / 50.4× (Rust)** · 35–37× / 53–55× | — |

![Quality against the teacher](figures/fig_heldout_vs_teacher.png)

**What this table does not say**: on the UTMOS22 instrument Mandarin stays ~0.38 lower than the teacher
(3.57 vs 3.95 on this draw; note that UTMOS22 is monotone in silence `r=+0.977` and **reverses on real human
Mandarin recordings**, so it is not a calibrated human MOS — see
[`instrument-calibration`](https://github.com/green-dalii/paradee-zh/blob/main/reference/research/instrument-calibration-2026-12.md)).

### There is no human MOS (deliberate)

No MOS panel was run, and none should be inferred. Human listening in this project is strictly blind
admissibility / preference testing, never a manufactured MOS score.

### Where it sits against other systems

A fixed public 400-sentence set (200 zh / 100 en / 100 cs), same machine, same instruments: 7 system arms
(`v25_native`, `v2_native`, `ours`, Kokoro, Piper, MeloTTS, PrimeTTS v2.1). The sentence list and per-utterance
scores ship with this model — [`benchmarks/README.md`](benchmarks/README.md).

![Full-stack size vs Mandarin accuracy](figures/fig_horizontal.png)

*What to look at*: the shaded lower-left corner is "smaller full stack and fewer errors". **`v2.5.0`
(single-file Rust `P8M2`, 31.6 MiB full stack, 39.5× 1T)** achieves the **lowest Mandarin CER (`0.99%`,
core text `0.98%`) and code-switch CER (`2.71%`, `0.921` recall)** of all 7 arms — surpassing Kokoro-82M
(`1.13%` core / `2.34%` aggregate). **`v2.0.0` (16.7 MiB, 76.6× 1T)** holds the smallest full stack and
highest single-thread throughput. Numbers come from the fixed 400-sentence set, **not** from the held-out
600 above.

<a id="upstream"></a>
## Relationship to Paradee (upstream)

This model is a **downstream derivative** of Paradee, the 8M two-half architecture by Sahil Mahendrakar. It is
not maintained by the upstream author and is not affiliated with them.

- **Paper**: [Paradee: Distilling Kokoro-82M into an 8M-Parameter Single-Voice Text-to-Speech Model](https://huggingface.co/papers/2610.06817)
  · [arXiv:2610.06817](https://arxiv.org/abs/2610.06817)
- **Upstream model**: [sahilmahendrakar/Paradee-8M-v1.3](https://huggingface.co/sahilmahendrakar/Paradee-8M-v1.3)
- **Upstream code** (Apache-2.0): [github.com/sahilmahendrakar/paradee](https://github.com/sahilmahendrakar/paradee)

| | Upstream Paradee-8M v1.3 | Paradee-zh `v2.0.0` |
|---|---|---|
| Languages | English, Hindi, French, Spanish — one language per sentence | **Mandarin + English** |
| In-sentence code-switching | no | **yes** (`这个 PR 我下午再 review 一下`) |
| Teacher | `Kokoro-82M` | `Kokoro-82M-v1.1-zh` |
| Vocabulary | upstream phoneme set | **178-slot / 171-symbol Mandarin vocabulary, unchanged** |
| Voices | 8 Kokoro voices, one language each | 2 (`zf_023` Mandarin, `af_heart` English) |
| Runtime | Python / ONNX Runtime | **`v2.0.0` zero-dependency pure-Rust runtime (16.7 MiB full stack, 0 GPL)** + int8 ONNX |

<a id="footprint"></a>
## Footprint and dependencies

| Item | `v2.0.0` Pure-Rust Native | `v1.2.1` Python + ONNX |
|---|---|---|
| Weights | **`paradee_v12.p8m` — 8.14 MB** (`7.8 MiB`) | `paradee_int8.onnx` — 8.46 MB (`8.1 MiB`) |
| Bilingual front end | **`paradee_g2p.bin` — 7.83 MB** (`7.5 MiB`, 24 KB zlib block mmap, 1,075,820 entries) | pypinyin + jieba + misaki + spaCy + espeak-ng |
| Engine binary | **`paradee-cli` `1.49 MB`** / **`libparadee_ffi` `1.41 MB`** | `onnxruntime==1.30.0` + `numpy` (~101 MB) |
| Full stack on disk | **16.7 MiB** (22.4× smaller) | 374.7 MiB fresh `pip install` (138.8 MiB runtime) |
| Peak RSS | **55.6 MB** (longest single utt) · **98 MB** (400-utt bilingual batch) | 567 MB (Mandarin) · 1,570 MB (bilingual) |
| Cold load / TTFA | **15.4 ms** load · **37.7 ms** cold `--stream-pcm` TTFA | 260 ms ORT load + ~2.4 s first call |

![Full-stack footprint: v2.0.0 Rust vs v1.2.1 ONNX](figures/fig_footprint.png)

*What to look at*: in `v1.2.1`, an 8.1 MiB ONNX graph still turned into a **374.7 MiB** Python install and
**567–1,570 MB** of RAM. **`v2.0.0` replaces Python, ONNX Runtime, spaCy, and espeak-ng with 5 pure-Rust
crates** (`paradee-dsp` O(1) Dirichlet-kernel `realfft`, `paradee-infer` 7-op engine, `paradee-g2p` mmap block-KV,
`paradee-cli`, `paradee-ffi`), cutting full-stack disk **22.4×** and bilingual RAM **16.1×**.

<a id="training"></a>
## Training and distillation

- Teacher: `Kokoro-82M-v1.1-zh` (Apache-2.0). Corpus: 24,022 sentences / 45.46 h of teacher audio
  (12k Mandarin, 8k English, 4k code-switch), generated with the two teacher voices; the student never
  sees human recordings.
- Hot-start from the two published halves of `Paradee-8M-v1.3` (text side + decoder), then fine-tune the
  text side (8k steps) and the decoder (20k spectral + 3k adversarial).
- Text sources: Chinese sentences from Wikipedia `20231101.zh` (CC BY-SA 4.0), English from the
  WikiText-derived sentence list shipped with Paradee, code-switch sentences written for this project.
  No corpus text or audio is redistributed with this model.
- Quantization: weight-only int8 for matrices (`size >= 1024`); small norms/biases fp16; tiny `<64`-element
  tensors and Hann STFT windows fp32 (`vhead v2` has no Snake ops). In `v2.0.0` `.p8m`, per-row int8 scales
  halve quantization RMS error vs ONNX int8.

<a id="bias-risks-and-limitations"></a>
<a id="limits"></a>
## Uses and limits

**Good for** — on-device, embedded, desktop, and server CPU speech where **16.7 MiB full-stack disk**,
**55.6 MB RAM**, **37.7 ms cold first audio**, **76.6× 1-thread speed**, determinism, and **0 GPL** matter:
offline apps, assistants, screen readers, prompts, bilingual technical narration, and C/C++/Rust/Python/mobile
integration via `libparadee_ffi`.

**Out of scope** — voice cloning, speaker adaptation, multi-speaker dialogue or impersonation (two fixed voices,
no speaker embedding); emotional control, singing, whispering, audiobook prosody (sentences beyond ~250 phonemes
leave the training distribution); languages other than Mandarin and English; safety-critical announcements
without human review.

**Measured limitations**

- **Two voices only**, one per language; no cloning, no zero-shot speaker adaptation.
- **Quality ceiling = Kokoro teacher.** `v2.0.0` transforms the runtime (`22.4×` smaller, `16.1×` less RAM,
  `2×` faster per thread), while keeping the `v1.2` weights. Next-generation acoustic distillation from
  Apache-2.0 SOTA bilingual teachers is underway in `v2.5`.
- **`speed≠1` is untested for CER.** Duration scales linearly (0.7–1.3, ±0.4 %) and pitch stays put.
- **Mandarin timestamps are approximate** (character-level, proportional to phoneme count). English timestamps
  are word-level.
- **Strict by default**: URLs, emoji, rare characters and non-Chinese scripts raise an error unless tolerant mode
  is enabled (`--tolerant` / `PARADEE_ZH_TOLERANT=1`).
- **No human MOS.** Naturalness is bounded by instruments and blind admissibility tests, not MOS panels.

<a id="determinism"></a>
## Determinism

Both runtimes derive excitation noise deterministically from `(seed, phonemes, voice, speed)`. Repeated calls
with identical inputs produce **byte-identical audio** (including `--stream-pcm` matching the WAV `data` chunk
byte-for-byte in `v2.0.0`).

<a id="license-and-attribution"></a>
## Licence and attribution

- **`v2.0.0` pure-Rust runtime, `.p8m` weights, and `paradee_g2p.bin` tables: Apache-2.0, zero GPL.**
- Derived from Paradee (Apache-2.0, © Sahil Mahendrakar) and Kokoro-82M-v1.1-zh (Apache-2.0).
- In the legacy `v1.2.1` Python/ONNX path only, the optional English front end uses `espeak-ng` via pip
  (`espeakng-loader` / `phonemizer-fork`, GPL-3.0 family). Using `v2.0.0` removes all GPL dependencies completely.
  See `NOTICE` and `THIRD_PARTY_LICENSES.md`.

<a id="citation"></a>
## Citation

```bibtex
@misc{paradee_zh_2026,
  title  = {Paradee-zh: an 8M bilingual (Mandarin + English) TTS with a 16.7 MiB pure-Rust native runtime},
  author = {the Paradee-zh authors},
  year   = {2026},
  note   = {Release v2.0.0 (weights v1.2, native Rust runtime v2.0.0)}
}
@misc{mahendrakar2026paradee,
  title  = {Paradee: Distilling Kokoro-82M into an 8M-Parameter Single-Voice Text-to-Speech Model},
  author = {Sahil Mahendrakar},
  year   = {2026}
}
```

## Contact and version

- **`v2.5.0` (2026-12-26):** Flagship single-file pure-Rust `P8M2` (`paradee_v25.p8m`, `29.94 MiB`, `28.0M` INT8) —
  Qwen3-TTS-1.7B `V7c` distillation, Mainland neural `g2pO` (zero `jieba`/`pypinyin`), 4-step `S3-v2 Harmonic-Sharp`
  Flow-Matching DiT, and MIT `Vocos-24kHz`. Public-400: **`0.99%` zh CER (`0.98%` core)**, **`0.78%` en WER**,
  **`2.71%` cs CER (`0.921` recall)**, **`39.5×` 1T**, `63.8 MB` single-utt RSS (`147 MB` 400-utt batch), **0 GPL**.
- **`v2.0.0` (2026-12-11):** Ultra-compact 5-crate pure-Rust native runtime (`paradee_v12.p8m` 8.14 MB +
  `paradee_g2p.bin` 7.83 MB + `paradee-cli` / `libparadee_ffi` + zero-dep `paradee_native.py`).
  Full stack **16.7 MiB** (22.4× smaller), single-utt RSS **55.6 MB** (**98 MB** 400-utt batch), cold load
  **15.4 ms**, cold TTFA **37.7 ms**, 1T **76.6×** (Accelerate) / **50.4×** (pure Rust), **0 GPL**.
- **`v1.2.1` (2026-11-29):** Legacy Python + int8 ONNX runtime (`paradee_int8.onnx` 8,462,409 B, weights
  byte-identical to `v1.2`), lazy English front end, junction trimming, opt-in tolerant mode.
- **`v1.2.0` (2026-11-17):** Tone-repair text side (third-tone misclassification 17.90 % → 5.79 %).

Hash manifest: `SHA256SUMS`; verify ONNX compat files with `python self_check.py`. Issues:
https://github.com/green-dalii/paradee-zh/issues. Security:
[SECURITY.md](https://github.com/green-dalii/paradee-zh/blob/main/SECURITY.md).

---

## 中文摘要

本仓库同时交付三条中英双语（含句内混读）端侧 TTS 产物：

- **`v2.5.0` 旗舰单文件纯 Rust（`paradee_v25.p8m`，`29.94 MiB`）**：由强教师 Qwen3-TTS-1.7B `V7c` 蒸馏，
  单文件内嵌大陆神经前端 `g2pO`（零 `jieba`/零外挂词典）+ 4 步 `S3-v2 Harmonic-Sharp` 流匹配 DiT + 官方 MIT
  `Vocos-24kHz`（INT8）。Public-400 实测普通话 CER **`0.99%`（核心正文 `0.98%`，超越 Kokoro-82M）**、英文 WER
  **`0.78%`**、混读 CER **`2.71%`**（英文词召回 **`0.921`**），单核 **`39.5×` 实时**，单句 `63.8 MB` RSS，零 GPL。
- **`v2.0.0` 超轻 8M 纯 Rust（`paradee_v12.p8m` + `paradee_g2p.bin`，全栈 `16.7 MiB`）**：单核 **`76.6×`**（纯 Rust `50.4×`），冷启首包 `37.7 ms`，单句 `55.6 MB` RSS，零 GPL。
- **`v1.2.1` int8 ONNX（`paradee_int8.onnx`，`8.46 MB` / `7.885M` 参数）**：蒸馏自 Kokoro-82M-v1.1-zh，支持浏览器 ORT-Web 免安装运行与 Python 兼容。

- **`v2.0.0` 纯 Rust 原生运行时（端侧/本地首选）**：`paradee_v12.p8m`（8.14 MB 零拷贝按行 int8 权重）+
  `paradee_g2p.bin`（7.83 MB mmap 双语词库，16,200 句普通话 100.00% 一致，B1 金标 340/340 一致）+
  `1.49 MB` CLI / `1.41 MB` C ABI / 零依赖 `paradee_native.py`。**零 Python、零 ONNX Runtime、零 spaCy、
  零 espeak-ng、零 GPL**；全栈仅 **16.7 MiB**（较 v1.2.1 缩小 **22.4×**）、最长单句峰值内存 **55.6 MB**
  （400 句双语批 **98 MB**，降 **16.1×**）、冷加载 **15.4 ms**、冷启流式首包 **37.7 ms**、单核 **76.6×**
  （Accelerate）/ **50.4×**（纯 Rust 跨平台）。
- **在线免安装试听**：<https://huggingface.co/spaces/greenerdalii/paradee-zh-demo> —— 静态 Space，
  `paradee_int8.onnx` 在浏览器内跑 ONNX Runtime Web，无后端、不上传文字。
- **Public-400 横向基准（`v2.0.0` 纯 Rust）**：普通话 CER **1.64 %**、英文 WER **0.16 %**、混读 CER **3.36 %**
  （表内最优）、混读英文词召回 **0.899**（表内最优）；留出 600 句（对比 Kokoro-82M 教师）：中文 CER **8.49 %**
  （教师 8.84 %）、英文 WER **3.31 %**（3.45 %）、混读 CER **3.79 %**（5.75 %）、混读召回 **0.8467**（0.7983）。
- **边界与许可**：只有两个固定音色（`zf_023` / `af_heart`），不支持克隆；普通话 UTMOS22 读数比教师低约 0.38
  （仅作相对参考，在真人普通话录音上会反向，非真人 MOS）。**`v2.0.0` 纯 Rust 运行时与权重全链路 Apache-2.0、零 GPL**。

更多：[GitHub 中文 README](https://github.com/green-dalii/paradee-zh/blob/main/README.zh-CN.md) ·
[在线图解导览（中英）](https://green-dalii.github.io/paradee-zh/) ·
[v2.0.0 原生运行时文档](https://github.com/green-dalii/paradee-zh/blob/main/native/README.md)
