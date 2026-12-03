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

An **8.46 MB int8 ONNX** text-to-speech model with **7.885M parameters** that speaks Mandarin,
English and sentences that mix them. It is a distilled student of
[Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh), built on the two-half
architecture of [Paradee](https://github.com/sahilmahendrakar/paradee): a text side predicts
durations / F0 / energy / phoneme features, a decoder turns them into 24 kHz audio.

- **Weights**: `paradee_int8.onnx` — 8,462,409 B, 7.885M parameters, weight-only int8
  (Snake activations stay fp32), ONNX opset 17.
- **Speed**: **35.3× real time on one CPU thread** (53.2× on two) on an Apple M1 Pro.
- **Two voices**: `zf_023` (Mandarin) and `af_heart` (English); a Mandarin voice also reads
  in-sentence English (code-switching).
- **License**: Apache-2.0 for the weights and the runtime; see NOTICE and
  THIRD_PARTY_LICENSES.md for upstream attribution and the GPL note.

## Resources

| What | Where |
|---|---|
| Source, issues, contribution guide | https://github.com/green-dalii/paradee-zh |
| User documentation (quickstart, API, deployment, FAQ) | https://github.com/green-dalii/paradee-zh/tree/main/docs |
| Fixed public benchmark (400 sentences + per-utterance scores) | [benchmarks/README.md](benchmarks/README.md) · https://github.com/green-dalii/paradee-zh/tree/main/release/benchmarks |
| Runnable example and post-download self-check | [example.py](example.py) · [self_check.py](self_check.py) |
| Frozen number manifests (sha256-pinned) | https://github.com/green-dalii/paradee-zh/tree/main/baseline |
| How to cite | [CITATION.cff](https://github.com/green-dalii/paradee-zh/blob/main/CITATION.cff) |

## Model Details

- **Model type**: pure distillation student of Kokoro-82M-v1.1-zh on the two-half architecture of
  Paradee-8M — a *text side* predicts durations, F0, energy and phoneme features, a *decoder*
  (iSTFT head) turns them into a waveform. Both halves were hot-started from Paradee-8M-v1.3 and
  fine-tuned on teacher audio.
- **Parameters / size**: 7.885 M parameters; `paradee_int8.onnx` is 8,462,409 B. Weight-only int8
  (`DequantizeLinear`); Snake activation parameters stay fp32; ONNX opset 17. **The published
  repositories ship the int8 graph only**: an fp32 reference (34.78 MB) exists in the build tree for
  A/B, and the measured int8-vs-fp32 delta is inside the measurement noise floor (±0.011 UTMOS).
  `SHA256SUMS` therefore covers exactly the files that are shipped (the self-check verifies every
  listed file).
- **Inputs / outputs**: token ids (178-slot vocabulary, 171 symbols), speed, voice id, and an
  explicit excitation-noise tensor (this is what makes output deterministic). Output is 24 kHz mono
  `float32`.
- **Voices**: `zf_023` (Mandarin) and `af_heart` (English); the Mandarin voice also reads
  in-sentence English. Two fixed voices — no speaker embedding, no cloning.
- **Languages**: Mandarin, English, and Mandarin↔English code-switching inside one sentence.
- **Runtime**: `paradee_zh.py` (single file, onnxruntime + numpy); the text front end
  (pypinyin/jieba/misaki; spaCy for English) is a pip dependency, not part of the graph.
- **License**: Apache-2.0 for weights and runtime; upstream attribution in
  [NOTICE](https://github.com/green-dalii/paradee-zh/blob/main/NOTICE), and the GPL-family front-end
  note in [THIRD_PARTY_LICENSES.md](https://github.com/green-dalii/paradee-zh/blob/main/THIRD_PARTY_LICENSES.md)
  (both files also ship in this model repository).

## Relationship to Paradee (upstream)

This model is a **downstream derivative** of Paradee, the 8M two-half architecture by Sahil
Mahendrakar. It is not maintained by the upstream author and is not affiliated with them.

- **Paper**: [Paradee: Distilling Kokoro-82M into an 8M-Parameter Single-Voice Text-to-Speech Model](https://huggingface.co/papers/2610.06817)
  · [arXiv:2610.06817](https://arxiv.org/abs/2610.06817) (the paper describes v1.0)
- **Upstream model this work hot-starts from**:
  [sahilmahendrakar/Paradee-8M-v1.3](https://huggingface.co/sahilmahendrakar/Paradee-8M-v1.3)
- **Upstream code** (Apache-2.0, vendored at build time, not redistributed):
  [github.com/sahilmahendrakar/paradee](https://github.com/sahilmahendrakar/paradee)

**Inherited unchanged.** The two-half decomposition (a *text side* that predicts durations, F0,
energy and phoneme features, and a *decoder* that is an iSTFT head), the ~8M parameter budget, the
distillation recipe (synthesise a corpus with a frozen Kokoro teacher, keep its durations / pitch /
energy / features, then train each half against those targets), and the v1.3 `text_side.pt` +
`decoder.pt` checkpoints used to hot-start both halves.

**Added by this project.**

| | Upstream Paradee-8M v1.3 | This model |
|---|---|---|
| Languages | English, Hindi, French, Spanish — one language per sentence | **Mandarin + English** |
| In-sentence code-switching | no | **yes** (`这个 PR 我下午再 review 一下`) |
| Teacher | `Kokoro-82M` (the paper's v1.0 line) | `Kokoro-82M-v1.1-zh` |
| Vocabulary | upstream phoneme set | **178-slot / 171-symbol Mandarin vocabulary, unchanged** |
| Voices | 8 Kokoro voices, one language each | 2 (`zf_023` Mandarin, `af_heart` English) |
| Extra work | — | 24,022-sentence zh/en/cs corpus, tone-3 register repair, weight-only int8 export + runtime |

Upstream has **no Mandarin support**, so that — plus code-switching — is the whole delta. The
8.46 MB / 7.885 M parameter / two-half structure is inherited, not invented here.
## Samples

All samples are generated by `example.py` with the shipped graph, `threads=1`,
`PARADEE_ZH_NOISE_SEED=20261115`; `samples.json` records text, voice and sha256.

| sample | voice | text |
|---|---|---|
| [zh_invite](samples/zh_invite.wav) | zf_023 | 今天天气很好，我们一起去公园散步吧。 |
| [zh_meeting](samples/zh_meeting.wav) | zf_023 | 会议改到明天下午三点，请提前十分钟到。 |
| [zh_numbers](samples/zh_numbers.wav) | zf_023 | 订单金额是 1,280 元，优惠后 999.5 元。 |
| [zh_mixed](samples/zh_mixed.wav) | zf_023 | 这个 PR 我下午再 review 一下，CI 通过就 merge。 |
| [cs_latency](samples/cs_latency.wav) | zf_023 | 把这个 API 的 latency 从 120 毫秒降到 80 毫秒。 |
| [en_demo](samples/en_demo.wav) | af_heart | The quick brown fox jumps over the lazy dog. |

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
Unreadable input raises `OOVError` (strict by default) instead of silently dropping words;
set `PARADEE_ZH_TOLERANT=1` to drop-and-record instead.

## Evaluation

Held-out set: 600 sentences (200 Mandarin / 200 English / 200 code-switch) synthesized by the
teacher, never seen in training. Same instrument on both arms; lower is better for CER/WER.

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
| RTF, 1 thread / 2 threads (M1 Pro) | **35.3× / 53.2×** | — |

![Quality against the teacher](figures/fig_heldout_vs_teacher.png)

*Left*: intelligibility matches the teacher and beats it on code-switching. *Right*: naturalness is
the one axis where the student loses — 0.2–0.4 MOS — because a pure distillation student cannot
exceed its teacher.
English WER is reported for the first time in this release: earlier internal reports used a
**Chinese** ASR for all buckets, whose "English CER" is not a valid English measurement.
See [`benchmarks/README.md`](benchmarks/README.md) for the protocol and the per-utterance scores
(`benchmarks/results/` ships with this model), and
[`reference/research/measurement-caveats.md`](https://github.com/green-dalii/paradee-zh/blob/main/reference/research/measurement-caveats.md)
for the instrument caveats (UTMOS rewards silence; CER instruments differ by language).

**What this number does not say**: the student is not more natural than its teacher. Mandarin
naturalness stays ~0.38 MOS below the teacher (3.57 vs 3.95 on this held-out draw), and that gap
was measured to be at the teacher's ceiling for a pure-distillation path.

### There is no human MOS (deliberate)

This release does **not** report a listening-panel score, and none should be inferred:

- No MOS panel was run — not n=8, not n=20. The only human listening in this project was an
  **admissibility veto** ("does this change sound *worse*?") on small blind pairs, which cannot
  produce a rating.
- Every naturalness statement in this card is therefore either **instrument-based** (UTMOS22,
  valid only as a relative measure — it is monotone in silence duration on this stack) or a
  **comparison against the teacher** on the same instrument.
- We chose to declare the gap instead of manufacturing a number. A listener study is tracked as
  P1-6 in `reference/research/hf-release-readiness.md`.

**A horizontal table now exists**: this model vs Kokoro (v1.1-zh + v1.0), Piper, MeloTTS and PrimeTTS v2.1, on a fixed public 400-sentence
set, same machine and same instruments. Both the sentence list and the rendered table ship with
this model: [`benchmarks/README.md`](benchmarks/README.md). It also states what it does not measure.

![Size vs Mandarin accuracy](figures/fig_horizontal.png)

*What to look at*: the shaded lower-left corner is "smaller weights and fewer errors", and this
model is alone in it — 8.1 MiB, 47x real time, and the only system in the set that also reads
code-switched zh+en sentences. Numbers come from the fixed 400-sentence public set in
[`benchmarks/`](benchmarks/README.md), not from the held-out 600 above.

## Footprint and dependencies

| Item | Value |
|---|---|
| Model file | 8.46 MB weights (fp32 reference 34.78 MB exists in the build tree only). **Runtime** (weights + G2P data + ONNX Runtime) is **138.8 MiB**. A fresh `.[zh,en]` **install** is **374.7 MiB**; Mandarin-only (`.[zh]`) is **203 MB**. The old `.[zh,en]` was 908 MiB because `misaki[en]` pulled torch (566 MiB) through `spacy-curated-transformers` — the runtime never imports it, so the default extra no longer installs it (`en-full` keeps it). Quote the column you mean. |
| Peak RSS, Mandarin-only | **567 MB** (dictionary-dominated; the graph itself is ~59 MB) |
| First audio (cold process) | ~2.4 s |
| Real-time factor | 35.3× on 1 CPU thread (M1 Pro, onnxruntime 1.30.0) |
| Python deps | `onnxruntime==1.30.0`, `numpy`, `misaki`, `pypinyin`, `jieba`, `espeakng-loader`, `spacy` |

![What an install really costs](figures/fig_footprint.png)

*What to look at*: the 8.1 MiB graph is the small bar. The runtime is dominated by the Mandarin
front-end data (pypinyin polyphone table + jieba), and a fresh install adds the wheels on top.

The weights are 8.46 MB but the **text front end is the real footprint**: pypinyin's
polyphone table and jieba dominate the 567 MB, and the English path pulls spaCy in lazily.
If you need a small runtime, feed phonemes directly with `synth_phonemes()` — then only
`onnxruntime` + `numpy` are required. A reduced-dictionary mode (`PARADEE_ZH_REDUCED_PINYIN=1`,
−195 MB) is implemented but off by default because it changes readings for words outside
the training corpus.

## Training and distillation

- Teacher: `Kokoro-82M-v1.1-zh` (Apache-2.0).
- Corpus: 24,022 sentences / 45.46 h of teacher audio (12k Mandarin, 8k English, 4k code-switch),
  generated with the two teacher voices; the student never sees human recordings.
- Hot-start from the two published halves of `Paradee-8M-v1.3` (text side + decoder), then
  fine-tune the text side (8k steps) and the decoder (20k spectral + 3k adversarial).
- Text sources: Chinese sentences from Wikipedia `20231101.zh` (CC BY-SA 4.0), English from
  Paradee's WikiText-derived sentence list, code-switch sentences written for this project.
  No corpus text or audio is redistributed with this model.
- Quantization: weight-only int8 (`DequantizeLinear`), Snake parameters kept fp32; measured
  quality delta vs fp32 is inside the measurement noise floor (±0.011 UTMOS).

## Uses

**Direct use**

- On-device / edge speech output where one CPU thread matters (35–37× real time), including
  offline apps, screen readers, prompts and bilingual narration that mixes Chinese and English
  inside a sentence.
- Batch generation and A/B testing where determinism (same request → byte-identical audio) and a
  single 8.46 MB file matter.

**Downstream use**

- Wrapping the runtime behind an HTTP/CLI service; feeding pre-computed phonemes to
  `synth_phonemes()` when the text front end is too heavy for the target device.

**Out of scope**

- Voice cloning, speaker adaptation, multi-speaker dialogue or identity impersonation (two fixed
  voices only, no speaker embedding).
- Emotional control, singing, whispering, and long-form audiobook prosody: sentences beyond ~250
  phonemes leave the training distribution.
- Languages other than Mandarin and English. Code-switching is zh↔en only.
- Safety-critical announcements without human review: the model is an 8M distillation student, not
  a verified broadcast system, and the text front end can still mis-read unusual input.

## Bias, risks, and limitations

**Bias and provenance.** The voices are Kokoro-82M voices, not recordings of a specific person;
the training audio is entirely teacher-synthesized. Mandarin text came from Wikipedia
(CC BY-SA 4.0) and English from Paradee's WikiText-derived list, so topic and register skew toward
encyclopedic/news prose; dialect, accented Mandarin, colloquial or domain-specific text are
under-represented. The code-switch bucket is small and authored for this project, so mixed-script
terminology coverage is narrower than the CER suggests.

**Risk of misuse.** A fixed-voice, CPU-fast TTS lowers the cost of synthetic speech. The two fixed
voices limit impersonation, but no watermark or provenance signal is embedded; downstream
deployments should add disclosure appropriate to their jurisdiction.

**Known limitations** (measured, not speculation):

- **Two voices only**, one per language. No voice cloning, no zero-shot speaker adaptation,
  no multi-speaker dialogue.
- **Quality ceiling = teacher.** A pure distillation student cannot exceed
  Kokoro-82M-v1.1-zh; that teacher itself had a short Mandarin training run (100 added
  speakers), so Mandarin naturalness is its weak spot. We report it rather than hide it.
- **`speed≠1` is untested for CER.** Duration scales linearly (0.7–1.3, ±0.4 %) and pitch
  stays put, but intelligibility at non-unit speed was not re-measured.
- **Mandarin timestamps are approximate** (character-level, proportional to phoneme count,
  first timestamp ~90 ms early). English timestamps are word-level.
- **Strict by default**: URLs, emoji, rare characters and non-Chinese scripts raise
  `OOVError` unless tolerant mode is enabled. This is deliberate — silent word drops are
  worse than an error.
- **CPU only** was measured. WebAssembly coverage is verified (56/56 operators) but no web
  build is shipped; WebGPU is not recommended (int8 gains are bandwidth, not compute).
- **Not evaluated for**: singing, emotional control, whispering, long-form audiobooks
  (>250 phonemes per sentence goes outside the training distribution).
- **No human MOS panel.** Naturalness is bounded by measurement instruments, not listener
  ratings; see "There is no human MOS (deliberate)" above.

## Determinism

The graph takes excitation noise as a 4th input; the runtime derives it from
`(PARADEE_ZH_NOISE_SEED, phonemes, voice, speed)`. The same request twice is **byte-identical**
(same ORT version, same thread count), which makes A/B tests, caching and regression hashes
meaningful. Changing the seed changes the waveform (audibly) but stays deterministic.

## License and attribution

- Weights and runtime: **Apache-2.0**.
- Derived from Paradee (Apache-2.0, © Sahil Mahendrakar) and Kokoro-82M-v1.1-zh (Apache-2.0).
- The English front end uses espeak-ng through `espeakng-loader` / `phonemizer-fork`
  (GPL-3.0 family), installed by the user via pip, not bundled here. Read
  THIRD_PARTY_LICENSES.md before redistributing a bundled application.
- Corpus text: Wikipedia (CC BY-SA 4.0). Attribution requirements apply to the text, not to
  the model weights.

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

## Model card contact

Open an issue at https://github.com/green-dalii/paradee-zh/issues for problems with the card, the
runtime or the published numbers. Security-sensitive reports go through the private advisory
channel described in [SECURITY.md](https://github.com/green-dalii/paradee-zh/blob/main/SECURITY.md).

## Version

**v1.2.1** (2026-11-29): weights byte-identical to v1.2; runtime adds the lazy English
front end, junction trimming (long-sentence seam 810 → 150 ms), and opt-in tolerant input.
v1.2 (2026-11-17): tone-repair text side (third-tone misclassification 17.90 % → 5.79 %).
Hash manifest: `SHA256SUMS`; verify with `python self_check.py`.

---

## 中文摘要

**8.46 MB / 7.885M 参数**的中英双语（含句内混读）int8 ONNX TTS，蒸馏自
Kokoro-82M-v1.1-zh。单线程 CPU **35.3× 实时**（M1 Pro）；中文 CER 8.44 %（教师 8.66 %）、
英文 WER 3.31 %、混读英文词召回 0.8467（教师 0.7983）。只有两个音色、不支持克隆；
中文自然度仍低于教师约 0.38 MOS（教师即上限）。运行需要 `onnxruntime` 与中文前端
（峰值内存 567 MB，主要是词典）；只喂音素时只需 `onnxruntime` + `numpy`。
许可证 Apache-2.0；上游归属与 GPL 依赖说明见 NOTICE / THIRD_PARTY_LICENSES.md。
