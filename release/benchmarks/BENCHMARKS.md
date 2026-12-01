# Horizontal benchmark

generated 2026-12-01T10:39:55 by `scripts/public_bench.py report`; set = `release/benchmarks/eval_set.jsonl`; ASR = sherpa-onnx Paraformer-zh (zh) + Whisper large-v3 (en, cs); UTMOS = UTMOS22 ONNX.

UTMOS is **relative only** and monotone in silence duration (r=+0.977); it ranks nothing between systems. RTF excludes model load and needs an idle machine.

Machine load (1-min average) during each render: ours 4.72, kokoro82m 7.17, piper 5.35.

| system | artifact | params | size (MiB) | zh CER ↓ | en WER ↓ | cs CER ↓ | cs EN-term recall ↑ | UTMOS zh | UTMOS en | load s | RTF ↑ | peak RSS |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ours | int8 ONNX, 4 inputs (deterministic noise), v1.2.1 | 7.885 M | 8.1 | 1.36 % (200/200) | 0.16 % (100/100) | 3.70 % (100/100) | 0.877 | 3.594 | 4.327 | 0.26 | 47.0× | 1570 MB |
| kokoro82m | Kokoro-82M fp32 (upstream pip package), zh=v1.1-zh + en=v1.0 | 82 M | n/a | 2.34 % (200/200) | 0.08 % (100/100) | 4.40 % (100/100) | 0.864 | 4.012 | 4.509 | 3.18 | 8.5× | 4120 MB |
| piper | Piper VITS fp32 onnx (piper-tts 1.8.0) | ~63 M/voice | 60.3/voice | 10.35 % (200/200) | 0.23 % (100/100) | n/a | n/a | 3.736 | 4.336 | 0.39 | 39.0× | 768 MB |

## Coverage and refusals

| system | lang | n | rendered | note |
|---|---|---|---|---|
| ours | zh | 200 | 200 |  |
| ours | en | 100 | 100 |  |
| ours | cs | 100 | 100 |  |
| kokoro82m | zh | 200 | 200 |  |
| kokoro82m | en | 100 | 100 |  |
| kokoro82m | cs | 100 | 100 |  |
| piper | zh | 200 | 200 |  |
| piper | en | 100 | 100 |  |
| piper | cs | 100 | 0 | RuntimeError: unsupported: Piper has no code-switched zh+en voice |

## Model vs front end (Mandarin rows)

| system | core text CER (n) | number + tolerant CER (n) |
|---|---|---|
| ours | 1.58 % (156) | 0.59 % (44) |
| kokoro82m | 1.13 % (156) | 6.63 % (44) |
| piper | 8.46 % (156) | 17.04 % (44) |

`number` and `tolerant` rows test the FRONT END (digit/currency/date/time formats, `℃`/`×`/`≈`/`±`/full-width punctuation), not the acoustic model. Splitting them out is what keeps the aggregate honest: a system whose runtime normalises those patterns wins these rows even if its model sounds worse, and vice versa.

Peak RSS, in the words of the harness:

- **ours**: bilingual process: the English front end (spaCy + torch) is built on the first English-containing sentence; a Mandarin-only deployment peaks at 567 MB
- **kokoro82m**: both pipelines resident (zh 82M + en 82M) plus torch and spaCy
- **piper**: one voice per language, no torch

## By sentence category (CER for zh/cs, WER for en)

| set | category | n | ours | kokoro82m | piper |
|---|---|---|---|---|---|
| cs | cs1 | 40 | 4.21 % | 4.30 % | n/a |
| cs | cs2 | 28 | 3.99 % | 4.19 % | n/a |
| cs | cs3 | 22 | 1.89 % | 3.33 % | n/a |
| cs | cs_term | 10 | 4.86 % | 7.76 % | n/a |
| en | decl | 30 | 0.00 % | 0.00 % | 0.00 % |
| en | list | 15 | 0.00 % | 0.00 % | 0.56 % |
| en | long | 10 | 0.50 % | 0.00 % | 0.00 % |
| en | number_spelled | 10 | 1.00 % | 1.00 % | 1.00 % |
| en | question | 20 | 0.00 % | 0.00 % | 0.36 % |
| en | quote | 15 | 0.00 % | 0.00 % | 0.00 % |
| zh | dialogue | 30 | 2.15 % | 1.09 % | 9.06 % |
| zh | erhua | 11 | 9.28 % | 5.89 % | 23.30 % |
| zh | long | 21 | 0.34 % | 0.46 % | 9.83 % |
| zh | news | 40 | 0.54 % | 0.44 % | 7.75 % |
| zh | number | 32 | 0.12 % | 7.45 % | 16.57 % |
| zh | polyphone | 21 | 1.27 % | 1.27 % | 6.35 % |
| zh | proper | 21 | 1.14 % | 1.18 % | 5.83 % |
| zh | short | 12 | 0.00 % | 0.00 % | 1.67 % |
| zh | tolerant | 12 | 1.83 % | 4.45 % | 18.30 % |

## Partial renders (subset averages, not bucket averages)

- **piper**: 300/400 utterances scored; the bucket cells are marked `!INCOMPLETE` and MUST NOT be quoted as this system's CER/WER.

## What this table does NOT say

- It is not a MOS panel. No listener study exists (see the model card).
- UTMOS differences between systems are not interpretable as quality (instrument caveat).
- RTF is one machine (M1 Pro, CPU, idle). No x86 / phone rows.
- Piper's `cs` row is n/a by construction, not by failure.
