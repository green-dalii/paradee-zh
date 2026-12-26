---
license: apache-2.0
language:
  - zh
  - en
library_name: onnx
pipeline_tag: text-to-speech
pretty_name: Paradee-zh 8M — bilingual (Mandarin + English) TTS
base_model:
  - hexgrad/Kokoro-82M-v1.1-zh
  - sahilmahendrakar/Paradee-8M-v1.3
tags:
  - text-to-speech
  - tts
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
  - name: Paradee-zh-8M-v1.2.1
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
---

# Paradee-zh — 8M bilingual TTS (Mandarin + English, in-sentence code-switching)

**English** | **中文** → [中文摘要](#中文摘要) · [完整中文 README](https://github.com/green-dalii/paradee-zh/blob/main/README.zh-CN.md)

[![HF Space: live demo](https://img.shields.io/badge/%F0%9F%A4%97%20Space-live%20demo-yellow)](https://huggingface.co/spaces/greenerdalii/paradee-zh-demo)
[![GitHub stars](https://img.shields.io/github/stars/green-dalii/paradee-zh?style=flat&label=GitHub&logo=github&color=181717)](https://github.com/green-dalii/paradee-zh)
[![CI](https://github.com/green-dalii/paradee-zh/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/paradee-zh/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](https://github.com/green-dalii/paradee-zh/blob/main/LICENSE)
[![v2.5.0 Single-File P8M2: 29.9 MiB](https://img.shields.io/badge/v2.5.0%20Rust-29.9%20MiB%20single%20file-146c43.svg)](https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual)
[![v2.0.0 Rust: 16.7 MiB](https://img.shields.io/badge/v2.0.0%20Rust-16.7%20MiB%20%C2%B7%2076.6%C3%97-1f6f50.svg)](https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual)
[![v1.2.1 ONNX: 8.46 MB int8](https://img.shields.io/badge/v1.2.1%20ONNX-8.46%20MB%20int8-2f6f4e.svg)](https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual)

**▶ No install, runs in your browser:** [**hosted demo**](https://huggingface.co/spaces/greenerdalii/paradee-zh-demo) — the int8 graph is executed client-side by ONNX Runtime Web (wasm); no backend, no API key, your text never leaves the tab.

**Contents:** [Try it](#try-it) · [Quickstart](#quickstart) · [Samples](#samples) · [Evaluation](#evaluation) · [Upstream relationship](#upstream) · [Footprint](#footprint) · [Training](#training) · [Uses and limits](#limits) · [Determinism](#determinism) · [License](#license-and-attribution) · [Citation](#citation) · [中文摘要](#中文摘要)

An **8.46 MB int8 ONNX** text-to-speech model with **7.885M parameters** that speaks Mandarin, English,
and sentences that mix them (`这个 PR 我下午再 review 一下`). It is a distilled student of
[Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh), built on the two-half
architecture of [Paradee](https://github.com/sahilmahendrakar/paradee): a text side predicts durations,
F0, energy and phoneme features; a decoder turns them into 24 kHz audio.

| At a glance | |
|---|---|
| Weights | `paradee_int8.onnx` — **8.46 MB** (8,462,409 B), 7.885M parameters, weight-only int8, ONNX opset 17 |
| Input / output | 178-slot token vocabulary (171 symbols) + speed + voice + excitation noise → 24 kHz mono `float32` |
| Speed | **35–37× real time on one CPU thread**, 53–55× on two (Apple M1 Pro, onnxruntime 1.30.0; same weights, two measurement sessions) |
| Voices | `zf_023` (Mandarin) and `af_heart` (English); the Mandarin voice also reads in-sentence English |
| Held-out 600 sentences | Mandarin CER **8.49 %** · English WER **3.31 %** · code-switch CER **3.79 %** · UTMOS22 zh 3.57 |
| Licence | Apache-2.0 (weights and runtime); attribution in [NOTICE](https://github.com/green-dalii/paradee-zh/blob/main/NOTICE) and [THIRD_PARTY_LICENSES.md](https://github.com/green-dalii/paradee-zh/blob/main/THIRD_PARTY_LICENSES.md) |

**Not for**: voice cloning, languages other than Mandarin/English, singing or emotional control,
long-form audiobooks. See [Uses and limits](#uses-and-limits).

<a id="try-it"></a>
## Try it

| Route | What you get | What it costs |
|---|---|---|
| **[Hosted demo](https://huggingface.co/spaces/greenerdalii/paradee-zh-demo)** — static Space, no backend | The same `paradee_int8.onnx`, executed in your tab by ONNX Runtime Web. Preset sentences plus free text: Chinese, English, or both in one sentence. | Nothing to install. First screen ≈ 10.9 MB; model load ≈ 0.7 s warm, a few seconds cold; **21–22× real time** on 4 wasm threads. |
| **[Illustrated guide](https://green-dalii.github.io/paradee-zh/)** | Seven chapters (English / 中文) that build the model up — data, architecture, training, benchmarks, limits — with samples played inline. | Static HTML, works offline. |
| **Local (`v2.5.0` flagship single-file Rust `P8M2`)** — [`native/README.md`](https://github.com/green-dalii/paradee-zh/blob/main/native/README.md) | **One self-contained `29.94 MiB` `paradee_v25.p8m` file**: Mainland neural `g2pO` (`1.99M`) + 4-step `S3-v2 Harmonic-Sharp` Flow-Matching DiT (`12.48M`) + MIT `Vocos-24kHz` (`13.53M`), distilled from Qwen3-TTS-1.7B `V7c`. Public-400 **`0.99%` zh CER (`0.98%` core)**, **`0.78%` en WER**, **`2.71%` cs CER (`0.921` EN recall)**, **39.5× RT (1T)**. | **31.6 MiB full stack** (`.p8m` + CLI), **63.8 MB** single-utt RSS (`31.6 MB` footprint), **0 `--g2p` / `jieba` / Python / ORT / GPL**. |
| **Local (`v2.0.0` ultra-compact 8M pure-Rust `P8M1`)** — [`native/README.md`](https://github.com/green-dalii/paradee-zh/blob/main/native/README.md) | Same `v1.2` weights repacked into `8.14 MB` `.p8m` + `7.83 MB` mmap `paradee_g2p.bin` + CLI / C ABI / zero-dep Python `ctypes`. **76.6× RT on 1 thread** (Accelerate) / **50.4×** pure Rust; **37.7 ms** cold TTFA. | **16.7 MiB full stack** on disk, **55.6 MB** single-utterance RSS (**98 MB** 400-utt batch), 0 Python, 0 ONNX Runtime, 0 GPL. |
| **Local (`v1.2.1` Python + ONNX)** — see [Quickstart](#quickstart) | `pip install` + one 8.46 MB ONNX file, **35–37× real time on one CPU thread**. | 374.7 MiB for a fresh install; no GPU, no network at inference. |

The Space is a **static** Space: no container, no inference server, no upload — the model is fetched once
and every phoneme, tensor and sample stays in the browser. Two details make that work: the graph, the wasm
runtime and both G2P dictionaries ship **pre-gzipped** (`.gz`, decompressed by the page, because static
hosting does not compress on the fly), and the Space sends COOP/COEP so the wasm runtime can use several
threads. Without cross-origin isolation the page still runs, on one thread, and says so in its status line.

## Resources

| What | Where |
|---|---|
| Source, issues, contribution guide | https://github.com/green-dalii/paradee-zh |
| Try it in the browser — illustrated guide with a client-side demo (7 chapters, English + 中文) | https://green-dalii.github.io/paradee-zh/ |
| **Hosted demo** — static Space, runs client-side, no backend (details in [Try it](#try-it)) | https://huggingface.co/spaces/greenerdalii/paradee-zh-demo |
| Chinese README | https://github.com/green-dalii/paradee-zh/blob/main/README.zh-CN.md |
| User documentation (quickstart, API, deployment, FAQ) | https://github.com/green-dalii/paradee-zh/tree/main/docs |
| Fixed public benchmark (400 sentences + per-utterance scores) | [benchmarks/README.md](benchmarks/README.md) · https://github.com/green-dalii/paradee-zh/tree/main/release/benchmarks |
| Runnable example and post-download self-check | [example.py](example.py) · [self_check.py](self_check.py) |
| Frozen number manifests (sha256-pinned) | https://github.com/green-dalii/paradee-zh/tree/main/baseline |
| How to cite | [CITATION.cff](https://github.com/green-dalii/paradee-zh/blob/main/CITATION.cff) |

## Quickstart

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

| API | Purpose |
|---|---|
| `tts(text, voice=None, speed=1.0)` | synthesize, returns `float32` numpy |
| `tts.stream(text, voice=None, speed=1.0)` | yield per sentence (first audio in ~100–200 ms) |
| `tts.with_timestamps(text, voice)` | `(wav, [(word, start, end)])` |
| `tts.synth_phonemes(ps, voice)` | phoneme string → wav (no G2P needed) |
| `tts.phonemize(text, voice)` | text → phoneme string |
| `tts.last_dropped` | tolerant mode: what was dropped, and why |

`voice` accepts a voice name or a language alias (`"zh"` → `zf_023`, `"en"` → `af_heart`).
Unreadable input raises `OOVError` (strict by default) instead of silently dropping words; set
`PARADEE_ZH_TOLERANT=1` to drop-and-record instead.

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

**Set**: 600 held-out sentences — 200 Mandarin, 200 English, 200 code-switch — synthesized by the
teacher and never seen in training. Same instruments on both arms; lower is better for CER/WER.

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
| Real-time factor, 1 thread / 2 threads (M1 Pro) | **35–37× / 53–55×** | — |

![Quality against the teacher](figures/fig_heldout_vs_teacher.png)

*Left*: intelligibility matches the teacher and beats it on code-switching. *Right*: naturalness is
the one axis where the student loses — 0.2–0.4 MOS — because a pure distillation student cannot
exceed its teacher.

**What this table does not say**: the student is not more natural than its teacher (on the UTMOS22
instrument Mandarin stays ~0.38 lower: 3.57 vs 3.95 on this draw; note that UTMOS22 reverses on real
human Mandarin recordings and is not a calibrated human MOS — see
[`instrument-calibration`](https://github.com/green-dalii/paradee-zh/blob/main/reference/research/instrument-calibration-2026-12.md)). English WER appears for the first time in this release:
earlier internal reports used a Chinese ASR for every bucket, whose "English CER" is not an English
measurement. Protocol and per-utterance scores: [`benchmarks/README.md`](benchmarks/README.md);
instrument caveats (UTMOS is monotone in silence on this stack):
[`measurement-caveats`](https://github.com/green-dalii/paradee-zh/blob/main/reference/research/measurement-caveats.md).

### There is no human MOS (deliberate)

No listening panel was run, and none should be inferred. The only human listening in this project was
an **admissibility veto** ("does this change sound *worse*?") on small blind pairs, which cannot
produce a rating. Every naturalness statement here is instrument-based (UTMOS22, relative only) or a
comparison against the teacher on the same instrument. We declare the gap instead of manufacturing a
number; a listener study is tracked as P1-6 in `reference/research/hf-release-readiness.md`.

### Where it sits against other systems

A fixed public 400-sentence set (200 zh / 100 en / 100 cs), same machine, same instruments: this model
vs Kokoro (v1.1-zh + v1.0), Piper, MeloTTS and PrimeTTS v2.1. The sentence list and the rendered table
ship with this model — [`benchmarks/README.md`](benchmarks/README.md) — including what it does not
measure.

![Size vs Mandarin accuracy](figures/fig_horizontal.png)

*What to look at*: the shaded lower-left corner is "smaller full stack and fewer errors". **`v2.5.0`
(single-file Rust `P8M2`, 31.6 MiB full stack, 39.5× 1T)** achieves the **lowest Mandarin CER (`0.99%`,
core text `0.98%`) and code-switch CER (`2.71%`, `0.921` recall)** of all 7 arms — surpassing Kokoro-82M
(`1.13%` core / `2.34%` aggregate). **`v2.0.0` (16.7 MiB, 76.6× 1T)** holds the smallest full stack and
highest single-thread throughput. Numbers come from the fixed 400-sentence set, **not** from the held-out
600 above.

<a id="upstream"></a>
## Relationship to Paradee (upstream)

This model is a **downstream derivative** of Paradee, the 8M two-half architecture by Sahil
Mahendrakar. It is not maintained by the upstream author and is not affiliated with them.

- **Paper**: [Paradee: Distilling Kokoro-82M into an 8M-Parameter Single-Voice Text-to-Speech Model](https://huggingface.co/papers/2610.06817)
  · [arXiv:2610.06817](https://arxiv.org/abs/2610.06817) (the paper describes v1.0)
- **Upstream model this work hot-starts from**: [sahilmahendrakar/Paradee-8M-v1.3](https://huggingface.co/sahilmahendrakar/Paradee-8M-v1.3)
- **Upstream code** (Apache-2.0, vendored at build time, not redistributed): [github.com/sahilmahendrakar/paradee](https://github.com/sahilmahendrakar/paradee)

**Inherited unchanged**: the two-half decomposition (a *text side* predicts durations, F0, energy and
phoneme features; a *decoder* is an iSTFT head), the ~8M parameter budget, the distillation recipe
(synthesise a corpus with a frozen Kokoro teacher, keep its durations / pitch / energy / features, then
train each half against those targets), and the v1.3 `text_side.pt` + `decoder.pt` checkpoints used to
hot-start both halves.

| | Upstream Paradee-8M v1.3 | This model |
|---|---|---|
| Languages | English, Hindi, French, Spanish — one language per sentence | **Mandarin + English** |
| In-sentence code-switching | no | **yes** (`这个 PR 我下午再 review 一下`) |
| Teacher | `Kokoro-82M` (the paper describes v1.0) | `Kokoro-82M-v1.1-zh` |
| Vocabulary | upstream phoneme set | **178-slot / 171-symbol Mandarin vocabulary, unchanged** |
| Voices | 8 Kokoro voices, one language each | 2 (`zf_023` Mandarin, `af_heart` English) |
| Extra work | — | 24,022-sentence zh/en/cs corpus, tone-3 register repair, weight-only int8 export + runtime |

Upstream has **no Mandarin support**, so that — plus code-switching — is the whole delta. The 8.46 MB,
7.885M parameters and the two-half structure are inherited, not invented here.

<a id="footprint"></a>
## Footprint and dependencies

| Item | Value |
|---|---|
| Weights | **8.46 MB** (8,462,409 B). An fp32 reference (34.78 MB) exists in the build tree only. |
| Runtime | **138.8 MiB** — weights + G2P data + ONNX Runtime. A fresh `.[zh,en]` **install** is **374.7 MiB**; Mandarin-only (`.[zh]`) is **203 MB**. |
| Peak RSS, Mandarin-only | **567 MB** (dictionary-dominated; the graph itself is ~59 MB) |
| First audio (cold process) | ~2.4 s; then 35–37× real time on one CPU thread (M1 Pro, onnxruntime 1.30.0) |
| Python deps | `onnxruntime==1.30.0`, `numpy`, `misaki`, `pypinyin`, `jieba`, `espeakng-loader`, `spacy` |

![What an install really costs](figures/fig_footprint.png)

*What to look at*: the 8.46 MB graph is the small bar. The text front end is the real footprint — the
pypinyin polyphone table and jieba dominate the 567 MB peak, and the English path pulls spaCy in
lazily. Feed phonemes directly with `synth_phonemes()` and only `onnxruntime` + `numpy` are required. A
reduced-dictionary mode (`PARADEE_ZH_REDUCED_PINYIN=1`, −195 MB) is implemented but off by default: it
changes readings for words outside the training corpus.

**Why only int8 is published**: the fp32 graph is a 34.78 MB reference for A/B; the measured
int8-vs-fp32 delta is inside the measurement noise floor (±0.011 UTMOS). Shipping int8 only keeps
`SHA256SUMS` small and self-consistent — `self_check.py` verifies every listed file.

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
- Quantization: weight-only int8 (`DequantizeLinear`) for matrices with `size >= 1024`; small norms/biases
  stored in fp16; tiny `<64`-element tensors and Hann STFT windows kept fp32 (`vhead v2` has no Snake ops).

<a id="bias-risks-and-limitations"></a>
<a id="limits"></a>
## Uses and limits

**Good for** — on-device / edge speech where one CPU thread matters (35–37× real time): offline apps,
screen readers, prompts, bilingual narration. Batch generation and A/B tests where determinism (same
request → byte-identical audio) and a single 8.46 MB file matter. Wrapping behind an HTTP/CLI service,
or feeding pre-computed phonemes to `synth_phonemes()` when the front end is too heavy for the target.

**Out of scope** — voice cloning, speaker adaptation, multi-speaker dialogue or impersonation (two
fixed voices, no speaker embedding); emotional control, singing, whispering, audiobook prosody
(sentences beyond ~250 phonemes leave the training distribution); languages other than Mandarin and
English; safety-critical announcements without human review.

**Measured limitations**

- **Two voices only**, one per language; no cloning, no zero-shot speaker adaptation.
- **Quality ceiling = teacher.** That teacher had a short Mandarin training run (100 added speakers), so
  Mandarin naturalness is its weak spot — and therefore this model. Reported, not hidden.
- **`speed≠1` is untested for CER.** Duration scales linearly (0.7–1.3, ±0.4 %) and pitch stays put.
- **Mandarin timestamps are approximate** (character-level, proportional to phoneme count, first
  timestamp ~90 ms early). English timestamps are word-level.
- **Strict by default**: URLs, emoji, rare characters and non-Chinese scripts raise `OOVError` unless
  tolerant mode is enabled. Silent word drops are worse than an error.
- **Native CPU only is benchmarked; the browser build is a demo, not a supported deployment.** The same
  int8 graph runs client-side through onnxruntime-web (WebAssembly, 56/56 operators) at
  <https://green-dalii.github.io/paradee-zh/> — single-threaded by default, ~10.9 MB gzip for the first
  screen, plus ~6.5 MB gzip when the Mandarin front end loads. WebGPU is not recommended (int8 there is
  bandwidth, not compute).
- **No human MOS.** See above: naturalness is bounded by instruments, not listener ratings.

**Bias and misuse.** The voices are Kokoro-82M voices, not recordings of a specific person; all
training audio is teacher-synthesized. Mandarin text came from Wikipedia and English from the
WikiText-derived list, so register skews encyclopedic/news-like: dialect, accented Mandarin and
domain-specific wording are under-represented. A fixed-voice, CPU-fast TTS lowers the cost of synthetic
speech; the two fixed voices limit impersonation, but no watermark or provenance signal is embedded —
add disclosure appropriate to your jurisdiction.

<a id="determinism"></a>
## Determinism

The graph takes excitation noise as a 4th input; the runtime derives it from
`(PARADEE_ZH_NOISE_SEED, phonemes, voice, speed)`. The same request twice is **byte-identical** (same
ORT version, same thread count), which makes A/B tests, caching and regression hashes meaningful.
Changing the seed changes the waveform (audibly) but stays deterministic.

<a id="license-and-attribution"></a>
## Licence and attribution

- Weights and runtime: **Apache-2.0**. Derived from Paradee (Apache-2.0, © Sahil Mahendrakar) and
  Kokoro-82M-v1.1-zh (Apache-2.0).
- The English front end uses espeak-ng through `espeakng-loader` / `phonemizer-fork` (GPL-3.0 family),
  installed by the user via pip, not bundled here. Read THIRD_PARTY_LICENSES.md before redistributing a
  bundled application.
- Corpus text: Wikipedia (CC BY-SA 4.0). Attribution requirements apply to the text, not to the weights.

<a id="citation"></a>
## Citation

```bibtex
@misc{paradee_zh_2026,
  title  = {Paradee-zh: an 8M bilingual (Mandarin + English) TTS distilled from Kokoro-82M-v1.1-zh},
  author = {the Paradee-zh authors},
  year   = {2026},
  note   = {Model v1.2.1}
}
@misc{mahendrakar2026paradee,
  title  = {Paradee: Distilling Kokoro-82M into an 8M-Parameter Single-Voice Text-to-Speech Model},
  author = {Sahil Mahendrakar},
  year   = {2026}
}
```

## Contact and version

- **v2.5.0** (2026-12-26): flagship single-file pure-Rust `P8M2` (`paradee_v25.p8m`, `29.94 MiB`, `28.0M` INT8) —
  Qwen3-TTS-1.7B `V7c` distillation, Mainland neural `g2pO` (zero `jieba`/`pypinyin`), 4-step `S3-v2 Harmonic-Sharp`
  Flow-Matching DiT, and MIT `Vocos-24kHz`. Public-400: **`0.99%` zh CER (`0.98%` core)**, **`0.78%` en WER**,
  **`2.71%` cs CER (`0.921` recall)**, **`39.5×` 1T**, `63.8 MB` single-utt RSS.
- **v2.0.0** (2026-12-11): pure-Rust 5-crate native runtime (`paradee_v12.p8m` + `paradee_g2p.bin`, `16.7 MiB` full
  stack, `76.6×` 1T Accelerate / `50.4×` pure Rust, `55.6 MB` single-utt RSS, 0 GPL).
- **v1.2.1** (2026-11-29): weights byte-identical to v1.2 (`paradee_int8.onnx`, `8.46 MB`); runtime adds the lazy
  English front end, junction trimming (long-sentence seam 810 → 150 ms) and opt-in tolerant input. v1.2 (2026-11-17):
  tone-repair text side (third-tone misclassification 17.90 % → 5.79 %). Hash manifest: `SHA256SUMS`;
  verify with `python self_check.py`. Problems with the card, the runtime or the published numbers:
  https://github.com/green-dalii/paradee-zh/issues. Security reports:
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

**在线试听（无需安装）**：<https://huggingface.co/spaces/greenerdalii/paradee-zh-demo> —— 静态 Space，
模型在你的标签页里跑（ONNX Runtime Web），没有后端、不上传文字；首屏约 10.9 MB，4 线程时约 21–22× 实时。

**一句话用法**：装好 `requirements.txt` 后 `tts = ParadeeZhEn("paradee_int8.onnx", "config.json")`，再
`tts("这个 PR 我下午再 review 一下。", voice="zh")` 即可；纯中文、纯英文、句内混读共用同一个接口。

**关键数字（held-out 600 句：200 中文 / 200 英文 / 200 混读，教师同集对比）**：中文 CER **8.49 %**
（教师 8.84 %）、英文 WER 3.31 %（3.45 %）、混读 CER 3.79 %（5.75 %）、混读英文词召回 0.8467
（0.7983）；单线程 **35–37× 实时**（M1 Pro）。

**代价**：模型只有 8.46 MB，但真正开销是中文前端（pypinyin 词典 + jieba）——峰值内存 **567 MB**、
运行时 138.8 MiB、全新安装 374.7 MiB；只喂音素时只需 `onnxruntime` + `numpy`。只有两个固定音色
（`zf_023` / `af_heart`），不支持克隆；普通话 UTMOS22 仪器读数比教师低约 0.38（仅作相对参考，非真人 MOS），教师即上限。

**许可与归属**：权重与运行时 Apache-2.0；上游 Paradee（论文 arXiv:2610.06817）与 Kokoro-82M-v1.1-zh
均为 Apache-2.0；英文前端经 pip 引入 GPL 系的 espeak-ng，细节见 NOTICE / THIRD_PARTY_LICENSES.md。

更多：[GitHub 中文 README](https://github.com/green-dalii/paradee-zh/blob/main/README.zh-CN.md) ·
[在线图解导览（中英）](https://green-dalii.github.io/paradee-zh/) ·
[HF Space 试听](https://huggingface.co/spaces/greenerdalii/paradee-zh-demo)
