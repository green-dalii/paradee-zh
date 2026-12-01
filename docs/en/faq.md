# FAQ

Short answers, with the number that backs each one. If a claim here conflicts with
[ROADMAP.md](../../ROADMAP.md), ROADMAP wins — it is the internal source of truth.

## Is the model really 8 MB?

The **weights** are 8,462,409 B. The **runtime** is not small: a Mandarin-only process peaks at
**567 MB** of RSS. The model is ~59 MB of that; the rest is Python, onnxruntime's arena, and the
Chinese front end (pypinyin's 411,957-entry polyphone table plus the jieba dictionary, ~270 MB).
An English-containing sentence additionally builds the English front end lazily (spaCy and
espeak-ng); the default `.[zh,en]` extra no longer installs torch, so that stack is no longer part
of the footprint (the `en-full` extra keeps it for comparison).

If 567 MB is too much:

| option | saves | costs |
|---|---|---|
| feed phonemes yourself (`synth_phonemes`) | **everything** except ~106 MB | you own the G2P |
| `PARADEE_ZH_REDUCED_PINYIN=1` | ~195 MB (→ ~372 MB) | polyphones **outside the training corpus** fall back to single-character defaults |
| nothing else | — | the table *is* the front end; there is no smaller free lunch |

## Why not end-to-end (characters in, audio out)?

Because pronunciation is not learned by the decoder in any production Chinese TTS. Kokoro-82M-zh,
F5-TTS, XTTS, CosyVoice and GPT-SoVITS all ship pypinyin (or an equivalent dictionary) at
inference time. The teacher this model distills also carries the same ~217 MB phrase table.
"End-to-end" would mean retraining the whole chain with a character input and accepting worse
polyphone readings — measured headroom for a learned pronunciation layer on this stack is
**0.15–0.18 percentage points**, not a redesign. See
[reference/research/tts-frontend-survey.md](../../reference/research/tts-frontend-survey.md).

## Does it read numbers, currency, dates, times correctly?

The Mandarin path normalises them before G2P: `1,280元`, `999.5元`, `10%-20%`, `10%–20%`,
`2024–03–05`, `2026-11-25`, `9:30`, `-$5`, `268,000人`, `℃`, and phone/ticket-number shapes.
These were bug classes that used to read "负三负五" or "二百六十,零八"; all are fixed and covered
by the 34-sentence golden gate. If you see one fail, file the exact string and the version.

## How good is the English?

English WER on 200 held-out English sentences, Whisper large-v3, same instrument on both arms:
**student 3.31 %**, **teacher 3.45 %**. That is the first valid English number this project has —
earlier reports used a Chinese ASR for the English bucket, which is not an English measurement.

## Can it read a Chinese sentence with English words inside?

Yes — that is the capability this model was built for. On 200 held-out code-switch sentences:
English-word recall **0.8467** (teacher 0.7983), code-switch CER **3.79 %** (teacher 5.75 %).
The English words are read by the Mandarin voice, through `en_callable`. If you construct
`misaki.zh.ZHG2P` yourself and forget `en_callable`, the English words are **dropped silently**;
always go through `ParadeeZhEn`.

## How are polyphones (多音字) handled?

By pypinyin's phrase table, exactly as the teacher does. A higher-accuracy reading layer exists
(B1: tone-sandhi over-correction plus 18 phrase patches) and raises surface reading accuracy from
**76.89 % to 95.15 %**, but it is **off by default** and must be enabled on both the training-time
and deployment-time G2P (`PARADEE_ZH_READING_REV=1` **and** `PARADEE_B1=1`), because the two sides
must stay the same source. It changes readings — try it on your own text before shipping it.

## Why int8, and where is fp16/int4?

Weight-only int8 is **inside the measurement noise floor** (Δ UTMOS zh −0.013 / en +0.002 against a
±0.011 floor; weight relative error 1.1e−4), so quantization-aware training buys nothing. fp16
would double the file to ~17.6 MB for no measured quality gain and does not run on the WebGPU path
(6 LSTMs and several shape ops are outside the operator set). int4 was assessed and rejected on
capacity grounds. See [reference/research/quantization-audit.md](../../reference/research/quantization-audit.md)
and [int4-capacity-assessment.md](../../reference/research/int4-capacity-assessment.md).

## Is the output deterministic?

Yes. The graph takes the excitation noise as an **input**, and the runtime derives it from
`(PARADEE_ZH_NOISE_SEED, crc32(phonemes), voice row, speed)`. Same request ⇒ byte-identical audio.
This matters because an unseeded `RandomNormalLike` used to make the same sentence differ by up to
0.38 UTMOS between calls. Changing `threads` changes the waveform by 0.001× RMS (inaudible).

## Can it run on a phone / in a browser?

- **Browser**: yes for the graph. onnxruntime-web (WebAssembly) covers 56/56 operators in use, and
  `durations` matches Python element for element in Node. The shipping demo runs the int8 model
  with pre-phonemised sentences. A JavaScript port of the Chinese G2P was **measured**, not
  assumed: 16,589 sentences character-identical, 6.43 MB gzip of dictionaries — so *typing*
  Chinese in a browser is a size decision, not a blocker. English words inside a Chinese sentence
  are the part a browser build cannot match (spaCy has no JS equivalent).
- **Phone**: there is no Android/iOS package. A sherpa-onnx integration was evaluated and judged
  **not worth it** for this project (6–9 person-days, loses `durations`, pronunciation gates have
  to be redone).

## Is there a human MOS?

**No.** There is no listener panel — not n=20, not n=8. Internal listening was used as an
**admissibility check** (does this change sound *worse*?), never as a quality score. This page,
the model card and the benchmark README all say so on purpose: an unmeasured naturalness claim is
worth less than no claim. Adding a panel is a P1 item in
[reference/research/hf-release-readiness.md](../../reference/research/hf-release-readiness.md).

## Why does the benchmark show UTMOS if it means nothing?

Because readers look for it, and hiding it invites the wrong conclusion more than showing it does.
On this stack UTMOS is **monotone in silence duration** — a four-point sweep of pause lengths
(159 / 290 / 570 / 800 ms) produced MOS 2.9086 / 2.9461 / 2.9882 / 3.0079, **r = +0.977**. It
rewards dead air. It is reported as a relative instrument only; it ranks nothing between systems.

## What about the licenses? (GPL)

Weights and code are Apache-2.0, derived from Kokoro-82M-v1.1-zh and Paradee (both Apache-2.0).
Two runtime dependencies sit on the GPL side: `phonemizer-fork` (GPL-3.0+) and `espeakng-loader`
(which bundles espeak-ng, GPL-3). They are imported by the English G2P path. Distribution
obligations for a *distributed application* including them are **not** settled here — read
[THIRD_PARTY_LICENSES.md](../../THIRD_PARTY_LICENSES.md), which is written to be handed to a lawyer,
and decide for your own distribution. The `synth_phonemes` path does not need them.

## Can I fine-tune it, or add voices?

Possible in principle (the training scripts are in `scripts/`), but out of scope for this release:

- Training needs the teacher corpus (~45.5 h of synthesized audio) and a specific recipe; the
  README's training section and `reference/` describe it.
- Adding voices means new corpus, new style rows and retraining the text side; the two-half
  architecture makes that a project, not a flag.
- The project's own quality line is **closed** (2026-11-17): measured remaining headroom on the
  quality axis was ≤0.05 UTMOS, the same size as the audibility threshold.

## How do I reproduce the numbers on this page?

Every number points to a script:

```bash
bash scripts/verify_artifact.sh                    # size / golden / G2P / CER / UTMOS / RTF
python scripts/public_bench.py report --dir out/bench/p13   # the horizontal table
python scripts/freeze_baseline.py --verify v1.2    # the weights have not been touched
```

The instrument caveats (what each metric can and cannot decide) are collected in
[reference/research/measurement-caveats.md](../../reference/research/measurement-caveats.md).
