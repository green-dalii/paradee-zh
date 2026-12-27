# Horizontal benchmark

generated 2026-12-26T23:55:00 (v25_native appended to the v2_native & 2026-12-01 baseline table) by `scripts/public_bench.py report`; set = `release/benchmarks/eval_set.jsonl`; ASR = sherpa-onnx Paraformer-zh (zh) + Whisper large-v3 (en, cs); UTMOS = UTMOS22 ONNX.

UTMOS is **relative only** and monotone in silence duration (r=+0.977); it ranks nothing between systems. RTF excludes model load and needs an idle machine.

Machine load (1-min average) during each render: v25_native 2.4, v2_native 4.89, ours 4.72, kokoro82m 7.17, piper 5.35, melotts 13.65, primetts21 5.46.

| system | artifact | params | weights MiB | runtime MiB | install MiB | zh CER ↓ | en WER ↓ | cs CER ↓ | cs EN-term recall ↑ | UTMOS zh | UTMOS en | load s | RTF ↑ | peak RSS |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v25_native | ShuoTTS v3.0.0 pure-Rust single-file P8M2 (`shuotts_v3.0.bin`: Mainland g2pO + S3-v2 Harmonic-Sharp 4-step DiT + MIT Vocos-24kHz INT8, 1T Accelerate) | 28.002 M | 29.9 | 31.6 | 31.6 | 0.99 % (200/200) | 0.78 % (100/100) | 2.71 % (100/100) | 0.921 | 3.327 | 3.970 | 0.01 | 39.5× | 147 MB |
| v2_native | Paradee v2.0 pure-Rust int8 .p8m + PG2P mmap (1T Accelerate) | 7.885 M | 7.8 | 16.7 | 16.7 | 1.64 % (200/200) | 0.16 % (100/100) | 3.36 % (100/100) | 0.899 | 3.602 | 4.342 | 0.02 | 76.6× | 98 MB |
| ours | int8 ONNX, 4 inputs (deterministic noise), v1.2.1 | 7.885 M | 8.1 | 138.8 | 374.7 | 1.36 % (200/200) | 0.16 % (100/100) | 3.70 % (100/100) | 0.877 | 3.594 | 4.327 | 0.26 | 47.0× | 1570 MB |
| kokoro82m | Kokoro-82M fp32: zh/cs = Kokoro-82M-v1.1-zh (voice zf_023), en = Kokoro-82M v1.0 (voice af_heart) | 82 M | 624.1 | 1192.2 | 1424.2 | 2.34 % (200/200) | 0.08 % (100/100) | 4.40 % (100/100) | 0.864 | 4.012 | 4.509 | 3.18 | 8.5× | 4120 MB |
| piper | Piper VITS fp32 onnx (piper-tts 1.8.0), zh_CN-huayan-medium + en_US-lessac-medium, espeak-ng front end | 15.65 M | 120.5 | 243.9 | 268.9 | 10.35 % (200/200) | 0.23 % (100/100) | n/a | n/a | 3.736 | 4.336 | 0.39 | 39.0× | 768 MB |
| melotts | MeloTTS VITS fp32 (torch), CN + EN checkpoints, 44.1 kHz | 51.851 M | 396.1 | 2541.2 | 3814.5 | 6.24 % (200/200) | 0.85 % (100/100) | 13.05 % (100/100) | 0.633 | 2.855 | 3.910 | 2.99 | 5.3× | 5166 MB |
| primetts21 | PrimeTTS v2.1 MB-iSTFT-VITS fp32 onnx, zh-TW + en + code-mix, 16 kHz | 37.9 M | 111.5 | 1407.2 | 1595.6 | 8.88 % (200/200) | 3.81 % (100/100) | 10.73 % (100/100) | 0.724 | 4.147 | 4.381 | 3.97 | 17.2× | 1988 MB |

## Coverage and refusals

| system | lang | n | rendered | note |
|---|---|---|---|---|
| v25_native | zh | 200 | 200 |  |
| v25_native | en | 100 | 100 |  |
| v25_native | cs | 100 | 100 |  |
| v2_native | zh | 200 | 200 |  |
| v2_native | en | 100 | 100 |  |
| v2_native | cs | 100 | 100 |  |
| ours | zh | 200 | 200 |  |
| ours | en | 100 | 100 |  |
| ours | cs | 100 | 100 |  |
| kokoro82m | zh | 200 | 200 |  |
| kokoro82m | en | 100 | 100 |  |
| kokoro82m | cs | 100 | 100 |  |
| piper | zh | 200 | 200 |  |
| piper | en | 100 | 100 |  |
| piper | cs | 100 | 0 | RuntimeError: unsupported: Piper has no code-switched zh+en voice |
| melotts | zh | 200 | 200 |  |
| melotts | en | 100 | 100 |  |
| melotts | cs | 100 | 100 |  |
| primetts21 | zh | 200 | 200 |  |
| primetts21 | en | 100 | 100 |  |
| primetts21 | cs | 100 | 100 |  |

## Model vs front end (Mandarin rows)

| system | core text CER (n) | number + tolerant CER (n) |
|---|---|---|
| v25_native | 0.98 % (156) | 1.00 % (44) |
| v2_native | 1.91 % (156) | 0.68 % (44) |
| ours | 1.58 % (156) | 0.59 % (44) |
| kokoro82m | 1.13 % (156) | 6.63 % (44) |
| piper | 8.46 % (156) | 17.04 % (44) |
| melotts | 3.86 % (156) | 14.68 % (44) |
| primetts21 | 7.65 % (156) | 13.24 % (44) |

`number` and `tolerant` rows test the FRONT END (digit/currency/date/time formats, `℃`/`×`/`≈`/`±`/full-width punctuation), not the acoustic model. Splitting them out is what keeps the aggregate honest: a system whose runtime normalises those patterns wins these rows even if its model sounds worse, and vice versa.

## What exactly ran (checkpoint, licence, front end)

| system | checkpoints | licence | deterministic | front end |
|---|---|---|---|---|
| v25_native | shuotts_v3.0.bin | Apache-2.0 / MIT (Vocos) | yes | embedded Mainland g2pO (1.99M RoPE Conformer + 168 KB compounds) + embedded EN PG2P (0 jieba/pypinyin/spaCy/espeak) |
| v2_native | paradee_v12.p8m<br>paradee_g2p.bin | Apache-2.0 | yes | pure-Rust paradee-g2p (PG2P v1 mmap, 0 Python/spaCy/espeak) |
| ours | models/paradee_zh_en_v1.2.1/paradee_int8.onnx | Apache-2.0 | yes | runtime G2P: normalize_text + cn2an + jieba.posseg + pypinyin large table; en = misaki G2P + espeak fallback |
| kokoro82m | hexgrad/Kokoro-82M-v1.1-zh (zh, cs; voice zf_023)<br>hexgrad/Kokoro-82M (en; voice af_heart) | Apache-2.0 | no | misaki ZHG2P v1.1 + spacy en_callable (same front end as ours) |
| piper | rhasspy/piper-voices zh_CN-huayan-medium<br>rhasspy/piper-voices en_US-lessac-medium | engine MIT, zh voice dataset unknown | no | espeak-ng cmn (zh) / en-us (en) |
| melotts | myshell-ai/MeloTTS-Chinese (checkpoint.pth)<br>myshell-ai/MeloTTS-English-v3 (checkpoint.pth) | MIT | no | melo text front end + BERT prosody (multilingual-uncased / bert-base-uncased) |
| primetts21 | Luigi/PrimeTTS v21_mbistft_16k/primetts_v21_3voice.onnx (sid=0 Xinran) | Apache-2.0 | no | g2pw bopomofo (bert-base-chinese, num_workers=0) + g2p_en arpabet + text_norm |

Peak RSS, in the words of the harness:

- **v25_native**: single-process bilingual 400 utts: peak RSS 146.6 MB (footprint 107.4 MB); standalone single utterance: 63.8 MB RSS (31.6 MB footprint); pure-Rust matrixmultiply 1T RTF=12.39x
- **v2_native**: single-process bilingual 400 utts: peak RSS 97.8 MB (footprint 79.1 MB); standalone longest utterance (11.38 s): 55.6 MB RSS (41.0 MB footprint); pure-Rust matrixmultiply 1T RTF=50.37x
- **ours**: bilingual process: the English front end (spaCy + torch) is built on the first English-containing sentence; a Mandarin-only deployment peaks at 567 MB
- **kokoro82m**: both pipelines resident (zh 82M + en 82M) plus torch and spaCy
- **piper**: one voice per language, no torch
- **melotts**: two VITS checkpoints + two BERT prosody models + torch resident
- **primetts21**: ONNX session + g2pw BERT (torch) + g2p_en; smoke peak ~1.9 GB

## By sentence category (CER for zh/cs, WER for en)

| set | category | n | v25_native | v2_native | ours | kokoro82m | piper | melotts | primetts21 |
|---|---|---|---|---|---|---|---|---|---|
| cs | cs1 | 40 | 2.51 % | 3.62 % | 4.21 % | 4.30 % | n/a | 10.85 % | 10.24 % |
| cs | cs2 | 28 | 3.46 % | 3.63 % | 3.99 % | 4.19 % | n/a | 14.08 % | 9.34 % |
| cs | cs3 | 22 | 1.32 % | 2.13 % | 1.89 % | 3.33 % | n/a | 15.50 % | 10.69 % |
| cs | cs_term | 10 | 4.43 % | 4.25 % | 4.86 % | 7.76 % | n/a | 13.60 % | 16.70 % |
| en | decl | 30 | 0.79 % | 0.00 % | 0.00 % | 0.00 % | 0.00 % | 0.28 % | 4.75 % |
| en | list | 15 | 0.56 % | 0.00 % | 0.00 % | 0.00 % | 0.56 % | 2.18 % | 1.78 % |
| en | long | 10 | 0.50 % | 0.50 % | 0.50 % | 0.00 % | 0.00 % | 0.50 % | 2.90 % |
| en | number_spelled | 10 | 6.00 % | 1.00 % | 1.00 % | 1.00 % | 1.00 % | 4.00 % | 13.36 % |
| en | question | 20 | 0.00 % | 0.00 % | 0.00 % | 0.00 % | 0.36 % | 0.00 % | 3.02 % |
| en | quote | 15 | 0.00 % | 0.00 % | 0.00 % | 0.00 % | 0.00 % | 0.48 % | 1.37 % |
| zh | dialogue | 30 | 1.45 % | 2.63 % | 2.15 % | 1.09 % | 9.06 % | 4.19 % | 10.54 % |
| zh | erhua | 11 | 2.69 % | 10.04 % | 9.28 % | 5.89 % | 23.30 % | 5.12 % | 17.04 % |
| zh | long | 21 | 0.46 % | 0.34 % | 0.34 % | 0.46 % | 9.83 % | 2.41 % | 3.90 % |
| zh | news | 40 | 0.34 % | 0.54 % | 0.54 % | 0.44 % | 7.75 % | 2.79 % | 3.70 % |
| zh | number | 32 | 0.50 % | 0.12 % | 0.12 % | 7.45 % | 16.57 % | 15.85 % | 12.77 % |
| zh | polyphone | 21 | 2.23 % | 1.51 % | 1.27 % | 1.27 % | 6.35 % | 1.65 % | 4.20 % |
| zh | proper | 21 | 0.49 % | 1.14 % | 1.14 % | 1.18 % | 5.83 % | 5.06 % | 4.67 % |
| zh | short | 12 | 0.00 % | 2.08 % | 0.00 % | 0.00 % | 1.67 % | 9.72 % | 22.78 % |
| zh | tolerant | 12 | 2.31 % | 2.17 % | 1.83 % | 4.45 % | 18.30 % | 11.58 % | 14.47 % |

## Partial renders (subset averages, not bucket averages)

- **piper**: 300/400 utterances scored; the bucket cells are marked `!INCOMPLETE` and MUST NOT be quoted as this system's CER/WER.

## What this table does NOT say

- It is not a MOS panel. No listener study exists (see the model card).
- UTMOS differences between systems are not interpretable as quality (instrument caveat).
- RTF is one machine (M1 Pro, CPU, idle). No x86 / phone rows.
- Piper's `cs` row is n/a by construction, not by failure.
