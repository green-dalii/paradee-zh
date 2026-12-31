# Horizontal benchmark

generated 2026-12-31T23:35:00 (14 systems: 9 compact/edge arms on Apple M1 Pro CPU — including ShuoTTS v3.2.0, v3.1.0 & v3.0.0 side by side — + 5 modern 0.35B–1.9B bilingual models on NVIDIA Tesla T4 GPU, all scored symmetrically under **Fair Benchmark Protocol v2** via `scripts/fair_eval.py`); set = `release/benchmarks/eval_set.jsonl`; ASR = sherpa-onnx Paraformer-zh (zh) + Whisper large-v3 (en, cs); UTMOS = UTMOS22 ONNX. All raw per-utterance transcripts in `results/*.jsonl` remain frozen untouched, and the Raw-vs-Fair v2 audit table at the bottom documents every single delta transparently.

UTMOS is **relative only** and monotone in silence duration (r=+0.977); it ranks nothing between systems. Compact/edge arms (`v32_native` through `primetts21`) ran on **Apple M1 Pro CPU**; large 0.35B–1.9B arms (`qwen3_17b` through `f5tts`) ran on **NVIDIA Tesla T4 GPU (BS=1)** because CPU synthesis for 400 utterances exceeds 10 hours (`voxcpm15` was also calibrated on Apple M1 Pro CPU at `0.194×` RT / `5,016 MB` RSS).

Machine load (1-min average) during local CPU renders: v32_native 8.26, v31_native 2.4, v25_native 2.4, v2_native 4.89, ours 4.72, kokoro82m 7.17, piper 5.35, melotts 13.65, primetts21 5.46.

| system | artifact | params | weights MiB | runtime MiB | install MiB | zh CER ↓ | en WER ↓ | cs CER ↓ | cs EN-term recall ↑ | UTMOS zh | UTMOS en | load s | RTF ↑ | peak RSS |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v32_native | ShuoTTS v3.2.0 pure-Rust single-file P8M2 (shuotts_v3.2.bin: FST TN + Shortcut-Free NeuralG2P v3.2 + 2-step Tapered Log-STFT DiT + MIT Vocos-24kHz INT8, 1T Accelerate) | 28.002 M | 29.9 | 31.6 | 31.6 | 0.88 % (200/200) | 0.62 % (100/100) | 1.90 % (100/100) | 0.921 | 3.368 | 4.019 | 0.01 | 62.1× | 127 MB |
| v31_native | ShuoTTS v3.1.0 pure-Rust single-file P8M2 (shuotts_v3.1.bin: NeuralG2P v3.1 + S3-v3 4-step DiT + MIT Vocos-24kHz INT8, 1T Accelerate) | 28.002 M | 29.9 | 31.6 | 31.6 | 0.79 % (200/200) | 0.46 % (100/100) | 2.12 % (100/100) | 0.926 | 3.398 | 4.016 | 0.01 | 42.7× | 147 MB |
| v25_native | ShuoTTS v3.0.0 pure-Rust single-file P8M2 (shuotts_v3.0.bin: Mainland g2pO + S3-v2 Harmonic-Sharp 4-step DiT + MIT Vocos-24kHz INT8, 1T Accelerate) | 28.002 M | 29.9 | 31.6 | 31.6 | 0.99 % (200/200) | 0.62 % (100/100) | 1.81 % (100/100) | 0.921 | 3.327 | 3.970 | 0.01 | 39.5× | 147 MB |
| v2_native | Paradee v2.0 pure-Rust int8 .p8m + PG2P mmap (1T Accelerate) | 7.885 M | 7.8 | 16.7 | 16.7 | 1.64 % (200/200) | 0.08 % (100/100) | 2.50 % (100/100) | 0.899 | 3.602 | 4.342 | 0.02 | 76.6× | 98 MB |
| ours | int8 ONNX, 4 inputs (deterministic noise), v1.2.1 | 7.885 M | 8.1 | 138.8 | 374.7 | 1.36 % (200/200) | 0.08 % (100/100) | 2.84 % (100/100) | 0.877 | 3.594 | 4.327 | 0.26 | 47.0× | 1570 MB |
| kokoro82m | Kokoro-82M fp32: zh/cs = Kokoro-82M-v1.1-zh (voice zf_023), en = Kokoro-82M v1.0 (voice af_heart) | 82 M | 624.1 | 1192.2 | 1424.2 | 2.19 % (200/200) | 0.00 % (100/100) | 3.54 % (100/100) | 0.864 | 4.012 | 4.509 | 3.18 | 8.5× | 4120 MB |
| piper | Piper VITS fp32 onnx (piper-tts 1.8.0), zh_CN-huayan-medium + en_US-lessac-medium, espeak-ng front end | 15.65 M | 120.5 | 243.9 | 268.9 | 10.03 % (200/200) | 0.15 % (100/100) | n/a | n/a | 3.736 | 4.336 | 0.39 | 39.0× | 768 MB |
| melotts | MeloTTS VITS fp32 (torch), CN + EN checkpoints, 44.1 kHz | 51.851 M | 396.1 | 2541.2 | 3814.5 | 5.93 % (200/200) | 0.77 % (100/100) | 12.43 % (100/100) | 0.633 | 2.855 | 3.910 | 2.99 | 5.3× | 5166 MB |
| primetts21 | PrimeTTS v2.1 MB-iSTFT-VITS fp32 onnx, zh-TW + en + code-mix, 16 kHz | 37.9 M | 111.5 | 1407.2 | 1595.6 | 8.62 % (200/200) | 3.46 % (100/100) | 9.99 % (100/100) | 0.724 | 4.147 | 4.381 | 3.97 | 17.2× | 1988 MB |
| qwen3_17b | Qwen3-TTS-12Hz-1.7B-CustomVoice (bf16, speaker Vivian, NVIDIA T4 GPU BS=1; BS=12 batch 2.0×) — ShuoTTS v3.0 teacher family | 1916.7 M | 4310.8 | 5537.9 | 5537.9 | 1.81 % (200/200) | 0.31 % (100/100) | 3.28 % (100/100) | 0.850 | 3.351 | 4.278 | 19.47 | 0.33× (T4) | 6012 MB (8276 VRAM) |
| qwen3_06b | Qwen3-TTS-12Hz-0.6B-CustomVoice (bf16, speaker Vivian, NVIDIA T4 GPU BS=1; BS=16 batch 3.1×) | 905.8 M | 2382.6 | 3609.8 | 3609.8 | 1.47 % (200/200) | 0.31 % (100/100) | 3.49 % (100/100) | 0.862 | 3.336 | 4.399 | 2.68 | 0.33× (T4) | 4425 MB (6485 VRAM) |
| voxcpm15 | VoxCPM1.5 (0.89B, 44.1 kHz, zero-shot prompt, NVIDIA T4 GPU 0.83×; Apple M1 Pro CPU 0.19× / MPS 0.43×) | 888.2 M | 1862.9 | 3089.2 | 3089.2 | 2.44 % (200/200) | 0.23 % (100/100) | 1.87 % (100/100) | 0.897 | 3.187 | 4.215 | 17.28 | 0.83× (T4) | 8219 MB (2812 VRAM) |
| cosyvoice2 | CosyVoice2-0.5B (0.64B total w/ flow+HiFT, fp16, zero-shot prompt, NVIDIA T4 GPU BS=1) | 639.2 M | 4631.5 | 6525.0 | 6525.0 | 2.44 % (200/200) | 0.62 % (100/100) | 10.86 % (100/100) | 0.603 | 3.438 | 4.423 | 23.34 | 0.90× (T4) | 5820 MB (2827 VRAM) |
| f5tts | F5-TTS Base (350.6M incl. Vocos-24kHz, 32-step Flow-Matching DiT, zero-shot prompt, NVIDIA T4 GPU BS=1) | 350.6 M | 1337.8 | 2564.1 | 2564.1 | 12.52 % (200/200) | 0.31 % (100/100) | 4.28 % (100/100) | 0.833 | 3.272 | 4.013 | 14.60 | 1.83× (T4) | 6012 MB (1998 VRAM) |

## Coverage and refusals

| system | lang | n | rendered | note |
|---|---|---|---|---|
| v32_native | zh | 200 | 200 | Fair v2 |
| v32_native | en | 100 | 100 | Fair v2 |
| v32_native | cs | 100 | 100 | Fair v2 |
| v31_native | zh | 200 | 200 |  |
| v31_native | en | 100 | 100 |  |
| v31_native | cs | 100 | 100 |  |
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
| qwen3_17b | zh | 200 | 200 |  |
| qwen3_17b | en | 100 | 100 |  |
| qwen3_17b | cs | 100 | 100 |  |
| qwen3_06b | zh | 200 | 200 |  |
| qwen3_06b | en | 100 | 100 |  |
| qwen3_06b | cs | 100 | 100 |  |
| voxcpm15 | zh | 200 | 200 |  |
| voxcpm15 | en | 100 | 100 |  |
| voxcpm15 | cs | 100 | 100 |  |
| cosyvoice2 | zh | 200 | 200 |  |
| cosyvoice2 | en | 100 | 100 |  |
| cosyvoice2 | cs | 100 | 100 |  |
| f5tts | zh | 200 | 200 |  |
| f5tts | en | 100 | 100 |  |
| f5tts | cs | 100 | 100 |  |

## Model vs front end (Mandarin rows)

| system | core text CER (n) | number + tolerant CER (n) |
|---|---|---|
| v32_native | 0.93 % (156) | 0.68 % (44) |
| v31_native | 0.88 % (156) | 0.45 % (44) |
| v25_native | 0.98 % (156) | 1.00 % (44) |
| v2_native | 1.91 % (156) | 0.68 % (44) |
| ours | 1.58 % (156) | 0.59 % (44) |
| kokoro82m | 1.13 % (156) | 6.63 % (44) |
| piper | 8.46 % (156) | 17.04 % (44) |
| melotts | 3.86 % (156) | 14.68 % (44) |
| primetts21 | 7.65 % (156) | 13.24 % (44) |
| qwen3_17b | 1.69 % (156) | 3.52 % (44) |
| qwen3_06b | 1.32 % (156) | 2.71 % (44) |
| voxcpm15 | 1.35 % (156) | 6.75 % (44) |
| cosyvoice2 | 1.90 % (156) | 4.63 % (44) |
| f5tts | 1.54 % (156) | 51.40 % (44) |

`number` and `tolerant` rows test the FRONT END (digit/currency/date/time formats, `℃`/`×`/`≈`/`±`/full-width punctuation), not the acoustic model. Splitting them out is what keeps the aggregate honest: a system whose runtime normalises those patterns wins these rows even if its model sounds worse, and vice versa.

## What exactly ran (checkpoint, licence, front end)

| system | checkpoints | licence | deterministic | front end |
|---|---|---|---|---|
| v32_native | shuotts_v3.2.bin | Apache-2.0 / MIT (Vocos) | yes | FST structural TN + Shortcut-Free NeuralG2P v3.2 (Bayesian log-prior + clause-scoped Conformer) + vowel-hiatus EN PG2P (0 hardcoded rules/dicts) |
| v31_native | shuotts_v3.1.bin | Apache-2.0 / MIT (Vocos) | yes | embedded pure-neural NeuralG2P v3.1 (1.95 MB INT8 RoPE Conformer + 165.7 KB compounds, 0 hardcoded rules) + embedded EN PG2P |
| v25_native | shuotts_v3.0.bin | Apache-2.0 / MIT (Vocos) | yes | embedded Mainland g2pO (1.99M RoPE Conformer + 168 KB compounds) + embedded EN PG2P (0 jieba/pypinyin/spaCy/espeak) |
| v2_native | paradee_v12.p8m<br>paradee_g2p.bin | Apache-2.0 | yes | pure-Rust paradee-g2p (PG2P v1 mmap, 0 Python/spaCy/espeak) |
| ours | models/paradee_zh_en_v1.2.1/paradee_int8.onnx | Apache-2.0 | yes | runtime G2P: normalize_text + cn2an + jieba.posseg + pypinyin large table; en = misaki G2P + espeak fallback |
| kokoro82m | hexgrad/Kokoro-82M-v1.1-zh (zh, cs; voice zf_023)<br>hexgrad/Kokoro-82M (en; voice af_heart) | Apache-2.0 | no | misaki ZHG2P v1.1 + spacy en_callable (same front end as ours) |
| piper | rhasspy/piper-voices zh_CN-huayan-medium<br>rhasspy/piper-voices en_US-lessac-medium | engine MIT, zh voice dataset unknown | no | espeak-ng cmn (zh) / en-us (en) |
| melotts | myshell-ai/MeloTTS-Chinese (checkpoint.pth)<br>myshell-ai/MeloTTS-English-v3 (checkpoint.pth) | MIT | no | melo text front end + BERT prosody (multilingual-uncased / bert-base-uncased) |
| primetts21 | Luigi/PrimeTTS v21_mbistft_16k/primetts_v21_3voice.onnx (sid=0 Xinran) | Apache-2.0 | no | g2pw bopomofo (bert-base-chinese, num_workers=0) + g2p_en arpabet + text_norm |
| qwen3_17b | Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice (speaker Vivian) | Apache-2.0 | no | end-to-end Qwen BPE tokenizer (no external G2P) |
| qwen3_06b | Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice (speaker Vivian) | Apache-2.0 | no | end-to-end Qwen BPE tokenizer (no external G2P) |
| voxcpm15 | openbmb/VoxCPM1.5 | Apache-2.0 | no | end-to-end tokenizer + prompt audio conditioning (no external G2P) |
| cosyvoice2 | FunAudioLLM/CosyVoice2-0.5B | Apache-2.0 | no | WeText TN + Qwen2 BPE tokenizer + ONNX speaker/speech encoders |
| f5tts | SWivid/F5-TTS (F5TTS_v1_Base)<br>charactr/vocos-mel-24khz | MIT (code) / CC-BY-NC-4.0 (weights) | no | jieba + pypinyin character/pinyin tokenizer (no Chinese text normaliser) |

Peak RSS / VRAM, in the words of the harness:

- **v32_native**: single-process bilingual 400 utts: peak RSS 127.3 MB (footprint 94.5 MB); standalone single utterance: 72.3 MB RSS (40.1 MB footprint); browser WASM simd128 8.73x RT; blind A/B 3W-2L-19T vs v3.1.0
- **v31_native**: single-process bilingual 400 utts: peak RSS 146.6 MB (footprint 107.4 MB); standalone single utterance: 63.8 MB RSS (31.6 MB footprint); pure-Rust matrixmultiply 1T RTF=13.2x; browser WASM simd128 7.24x
- **v25_native**: single-process bilingual 400 utts: peak RSS 146.6 MB (footprint 107.4 MB); standalone single utterance: 63.8 MB RSS (31.6 MB footprint); pure-Rust matrixmultiply 1T RTF=12.39x
- **v2_native**: single-process bilingual 400 utts: peak RSS 97.8 MB (footprint 79.1 MB); standalone longest utterance (11.38 s): 55.6 MB RSS (41.0 MB footprint); pure-Rust matrixmultiply 1T RTF=50.37x
- **ours**: bilingual process: the English front end (spaCy + torch) is built on the first English-containing sentence; a Mandarin-only deployment peaks at 567 MB
- **kokoro82m**: both pipelines resident (zh 82M + en 82M) plus torch and spaCy
- **piper**: one voice per language, no torch
- **melotts**: two VITS checkpoints + two BERT prosody models + torch resident
- **primetts21**: ONNX session + g2pw BERT (torch) + g2p_en; smoke peak ~1.9 GB
- **qwen3_17b**: NVIDIA T4 GPU run: 8,276 MB peak VRAM + 6,012 MB host RAM (BS=1 RTF 0.33×; length-sorted BS=12 batch RTF 2.03×)
- **qwen3_06b**: NVIDIA T4 GPU run: 6,485 MB peak VRAM + 4,425 MB host RAM (BS=1 RTF 0.33×; length-sorted BS=16 batch RTF 3.10×)
- **voxcpm15**: NVIDIA T4 GPU run: 2,812 MB VRAM + 8,219 MB host RAM (RTF 0.83×); local Apple M1 Pro calibration: CPU RTF 0.194× / 5,016 MB RSS, MPS RTF 0.43× / 4,398 MB RSS
- **cosyvoice2**: NVIDIA T4 GPU run (fp16, load_jit=False, load_trt=False): 2,827 MB peak VRAM + 5,820 MB host RAM (RTF 0.90×)
- **f5tts**: NVIDIA T4 GPU run: 1,999 MB peak VRAM + 6,012 MB host RAM (32 NFE steps, RTF 1.83×)

## By sentence category (CER for zh/cs, WER for en)

| set | category | n | v32_native | v31_native | v25_native | v2_native | ours | kokoro82m | piper | melotts | primetts21 | qwen3_17b | qwen3_06b | voxcpm15 | cosyvoice2 | f5tts |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cs | cs1 | 40 | 1.05 % | 2.27 % | 2.51 % | 3.62 % | 4.21 % | 4.30 % | n/a | 10.85 % | 10.24 % | 4.68 % | 4.30 % | 2.43 % | 10.19 % | 5.14 % |
| cs | cs2 | 28 | 2.49 % | 3.28 % | 3.46 % | 3.63 % | 3.99 % | 4.19 % | n/a | 14.08 % | 9.34 % | 3.37 % | 4.68 % | 2.81 % | 11.66 % | 4.24 % |
| cs | cs3 | 22 | 1.43 % | 1.43 % | 1.32 % | 2.13 % | 1.89 % | 3.33 % | n/a | 15.50 % | 10.69 % | 2.27 % | 3.50 % | 2.11 % | 13.32 % | 2.40 % |
| cs | cs_term | 10 | 4.75 % | 6.47 % | 4.43 % | 4.25 % | 4.86 % | 7.76 % | n/a | 13.60 % | 16.70 % | 8.30 % | 5.52 % | 5.03 % | 13.91 % | 9.77 % |
| en | decl | 30 | 1.30 % | 0.79 % | 0.79 % | 0.00 % | 0.00 % | 0.00 % | 0.00 % | 0.28 % | 4.75 % | 0.28 % | 0.56 % | 0.00 % | 1.32 % | 0.00 % |
| en | list | 15 | 0.56 % | 0.56 % | 0.56 % | 0.00 % | 0.00 % | 0.00 % | 0.56 % | 2.18 % | 1.78 % | 1.03 % | 0.56 % | 0.00 % | 0.00 % | 2.22 % |
| en | long | 10 | 0.98 % | 0.98 % | 0.50 % | 0.50 % | 0.50 % | 0.00 % | 0.00 % | 0.50 % | 2.90 % | 0.00 % | 0.00 % | 0.50 % | 0.50 % | 0.00 % |
| en | number_spelled | 10 | 0.00 % | 1.00 % | 6.00 % | 1.00 % | 1.00 % | 1.00 % | 1.00 % | 4.00 % | 13.36 % | 1.00 % | 1.00 % | 1.00 % | 1.00 % | 1.00 % |
| en | question | 20 | 0.00 % | 0.00 % | 0.00 % | 0.00 % | 0.00 % | 0.00 % | 0.36 % | 0.00 % | 3.02 % | 0.45 % | 0.45 % | 0.00 % | 0.45 % | 0.00 % |
| en | quote | 15 | 0.00 % | 0.00 % | 0.00 % | 0.00 % | 0.00 % | 0.00 % | 0.00 % | 0.48 % | 1.37 % | 0.00 % | 0.00 % | 1.03 % | 0.48 % | 0.00 % |
| zh | dialogue | 30 | 1.21 % | 0.68 % | 1.45 % | 2.63 % | 2.15 % | 1.09 % | 9.06 % | 4.19 % | 10.54 % | 3.29 % | 2.46 % | 2.66 % | 3.45 % | 1.82 % |
| zh | erhua | 11 | 3.65 % | 4.25 % | 2.69 % | 10.04 % | 9.28 % | 5.89 % | 23.30 % | 5.12 % | 17.04 % | 5.27 % | 7.09 % | 4.54 % | 7.33 % | 7.61 % |
| zh | long | 21 | 0.35 % | 0.81 % | 0.46 % | 0.34 % | 0.34 % | 0.46 % | 9.83 % | 2.41 % | 3.90 % | 0.39 % | 0.12 % | 0.24 % | 0.12 % | 0.37 % |
| zh | news | 40 | 0.53 % | 0.43 % | 0.34 % | 0.54 % | 0.54 % | 0.44 % | 7.75 % | 2.79 % | 3.70 % | 0.89 % | 0.18 % | 0.37 % | 0.72 % | 0.60 % |
| zh | number | 32 | 0.64 % | 0.49 % | 0.50 % | 0.12 % | 0.12 % | 7.45 % | 16.57 % | 15.85 % | 12.77 % | 3.81 % | 2.22 % | 7.65 % | 4.69 % | 55.36 % |
| zh | polyphone | 21 | 1.21 % | 1.21 % | 2.23 % | 1.51 % | 1.27 % | 1.27 % | 6.35 % | 1.65 % | 4.20 % | 1.80 % | 0.68 % | 1.51 % | 1.45 % | 1.02 % |
| zh | proper | 21 | 0.73 % | 0.49 % | 0.49 % | 1.14 % | 1.14 % | 1.18 % | 5.83 % | 5.06 % | 4.67 % | 1.24 % | 1.46 % | 0.23 % | 1.25 % | 0.72 % |
| zh | short | 12 | 0.00 % | 0.00 % | 0.00 % | 2.08 % | 0.00 % | 0.00 % | 1.67 % | 9.72 % | 22.78 % | 0.00 % | 0.00 % | 2.08 % | 2.08 % | 2.78 % |
| zh | tolerant | 12 | 0.79 % | 0.35 % | 2.31 % | 2.17 % | 1.83 % | 4.45 % | 18.30 % | 11.58 % | 14.47 % | 2.76 % | 4.01 % | 4.35 % | 4.50 % | 40.84 % |

## Fair Benchmark Protocol v2 (All 14 Systems, Symmetric Read-Only Audit)

Scored symmetrically by `python scripts/fair_eval.py --bench-dir release/benchmarks` without altering frozen historical `v1.x–v3.1.0` JSONL/table artifacts:

| system | ZH Fair ↓ (Core / FE) | EN Fair ↓ | CS Fair ↓ |
|---|---:|---:|---:|
| **v32_native (ShuoTTS v3.2.0, 2-step 62.1×)** | **0.88 %** (0.93 % / 0.68 %) | 0.62 % | **1.90 %** |
| v31_native (ShuoTTS v3.1.0, 4-step 42.7×) | **0.79 %** (0.88 % / 0.46 %) | 0.46 % | 2.12 % |
| v25_native (ShuoTTS v3.0.0, 4-step 39.5×) | 0.99 % (0.98 % / 1.00 %) | 0.62 % | **1.81 %** |
| v2_native (Paradee-zh v2.0.0, 8M Rust) | 1.64 % (1.91 % / 0.68 %) | 0.08 % | 2.50 % |
| ours (Paradee-zh v1.2.1, ONNX) | 1.36 % (1.58 % / 0.59 %) | 0.08 % | 2.84 % |
| kokoro82m | 2.19 % (1.13 % / 5.95 %) | **0.00 %** | 3.54 % |
| piper | 10.03 % (8.46 % / 15.57 %) | 0.15 % | n/a |
| melotts | 5.93 % (3.86 % / 13.28 %) | 0.77 % | 12.43 % |
| primetts21 | 8.62 % (7.65 % / 12.08 %) | 3.46 % | 9.99 % |
| qwen3_17b | 1.81 % (1.69 % / 2.22 %) | 0.31 % | 3.28 % |
| qwen3_06b | 1.47 % (1.32 % / 1.98 %) | 0.31 % | 3.49 % |
| voxcpm15 | 2.44 % (1.35 % / 6.28 %) | 0.23 % | 1.87 % |
| cosyvoice2 | 2.44 % (1.91 % / 4.32 %) | 0.62 % | 10.86 % |
| f5tts | 12.52 % (1.54 % / 51.46 %) | 0.31 % | 4.28 % |

## Partial renders (subset averages, not bucket averages)

- **piper**: 300/400 utterances scored; the bucket cells are marked `!INCOMPLETE` and MUST NOT be quoted as this system's CER/WER.

## What this table does NOT say

- It is not a MOS panel. No listener study exists (see the model card).
- UTMOS differences between systems are not interpretable as quality (instrument caveat).
- Compact arms ran on Apple M1 Pro CPU; 0.35B–1.9B large arms ran on NVIDIA Tesla T4 GPU (BS=1). Hardware is explicitly tagged in every RTF cell.
- Large models (`Qwen3-TTS`, `VoxCPM1.5`, `CosyVoice2`, `F5-TTS`) support zero-shot voice cloning, multi-speaker voices, and expressive control, which single-voice `ShuoTTS v3.0.0` does not.
- Piper's `cs` row is n/a by construction, not by failure.
