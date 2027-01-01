---
title: ShuoTTS — Bilingual Edge TTS (Mandarin + English)
emoji: 🔊
colorFrom: green
colorTo: gray
sdk: static
app_file: index.html
# Declaring the model here is what puts this Space on the model page ("Spaces using this
# model"): Hugging Face reads the association from the Space card, not from the model card.
models:
  - greenerdalii/shuo-tts
pinned: false
license: apache-2.0
custom_headers:
  # All three are required for the page to be EMBEDDED in huggingface.co/spaces: the parent page
  # sends COEP: require-corp, so a cross-origin iframe document without CORP is blocked outright.
  # COOP+COEP keep the direct URL cross-origin isolated, which is what multi-threaded wasm needs.
  cross-origin-embedder-policy: require-corp
  cross-origin-opener-policy: same-origin
  cross-origin-resource-policy: cross-origin
---

# ShuoTTS v3.2.0 — Live Pure-Rust WebAssembly Bilingual TTS Demo

**ShuoTTS `v3.2.0`** runs **100% locally inside your browser tab** via pure-Rust WebAssembly SIMD128
(`shuotts_wasm.wasm`, `~1.00 MB`, **zero JS imports, zero ONNX Runtime, zero external dictionaries**)
loading the exact same **`29.94 MiB` single-file `shuotts_v3.2.bin`** (`28.0M` INT8, **2-step**) shipped for desktop/edge:

- **Real-time in-browser synthesis (up to 10,000 characters, sentence-level streaming playback)**: Generalizable FST structural normaliser (`shuotts_wasm.wasm + shuotts_v3.2.bin`) + shortcut-free `NeuralG2P v3.2` (clause-scoped Conformer + Bayesian log-prior fusion, zero hardcoded blacklists) + vowel-hiatus acronym reader (`CER`/`WER`/`API`) + **2-step** frequency-tapered Flow-Matching DiT (`12.48M`) + untouched MIT `Vocos-24kHz` (`13.53M`). Measured **`8.73×` real time** in WASM SIMD128 (`+20.6%` vs v3.1) and **`62.1×` RT** on 1T native CPU (`+45.4%`) — zero server, zero upload.
- **Public-400 Fair Benchmark Protocol v2**: Mandarin CER **`0.88%`** (`0.79%` micro, beats all five `0.35B–1.9B` GPU baselines significantly), Code-Switch CER **`1.90%`** (`92.1%` EN-term recall), English WER **`0.62%`**, Blind A/B **`3W–2L–19T`** vs 4-step `v3.1.0`.
- **Instant zero-wait A/B showcase** below comparing `ShuoTTS v3.2.0` directly against legacy `v1.2.1` (`8.46 MB` ONNX).
- **Faster loads after the first visit (`v3.2.1` PATCH)**: the browser keeps the verified model bytes in Cache Storage, so repeat visits skip the 30 MB model download (first visit remains a single streaming download).

**Model card:** <https://huggingface.co/greenerdalii/shuo-tts> ·
**ModelScope model card:** <https://www.modelscope.cn/models/greener/shuo-tts> ·
**Source & docs:** <https://github.com/green-dalii/shuo-tts> ·
**Illustrated guide (EN / 中文):** <https://green-dalii.github.io/shuo-tts/> ·
**ModelScope Studio (国内镜像):** <https://www.modelscope.cn/studios/greener/shuo-tts-demo>

### 中文

**ShuoTTS `v3.2.0`** 已直接编译为**纯 Rust WebAssembly SIMD128**（`shuotts_wasm.wasm` 仅 `1.00 MB`，零外部依赖、零 ONNX Runtime、零外挂词典），在你的浏览器标签页内直接加载 **`29.94 MiB` 单文件 `shuotts_v3.2.bin`** 实时边算边播任意中文、英文、文件名/运算符、中英混读及**最长 10,000 字长段落**：

- **纯浏览器 2 步极速实测**：单线程 WASM SIMD128 实时倍率跃升至 **`8.73×`**（`+20.6%`，原生单核 **`62.1×`** `+45.4%`），Fair v2 公平基准普通话 CER **`0.88%`**、混读 CER **`1.90%`**（英文召回 `92.1%`），支持自动分句流式播放与随时停止，无服务器、永不休眠、数据零上传；
- 页面下方同时保留免等待 `ShuoTTS v3.2.0` vs 历史 `v1.2.1` 的 A/B 样本直接试听；
- **首次加载后更快（`v3.2.1` PATCH）**：浏览器会把校验后的模型字节写入 Cache Storage，再次访问无需重新下载 30 MB 模型（首次仍为单流下载）。

**国内镜像：** [ModelScope 模型卡](https://www.modelscope.cn/models/greener/shuo-tts) · [ModelScope 创空间](https://www.modelscope.cn/studios/greener/shuo-tts-demo) · [Hugging Face Space](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)
