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

# ShuoTTS v3.0.0 — Live Pure-Rust WebAssembly Bilingual TTS Demo

**ShuoTTS `v3.0.0`** runs **100% locally inside your browser tab** via pure-Rust WebAssembly SIMD128
(`shuotts_wasm.wasm`, `986 KB`, **zero JS imports, zero ONNX Runtime, zero external dictionaries**)
loading the exact same **`29.94 MiB` single-file `shuotts_v3.0.bin`** (`28.0M` INT8) shipped for desktop/edge:

- **Real-time in-browser synthesis (up to 10,000 characters)**: Embedded neural polyphone reader `g2pO` (`1.99M`,
  standard Mandarin, zero `jieba`/`pypinyin`) + 4-step `S3-v2 Harmonic-Sharp` Flow-Matching DiT (`12.48M`, distilled
  from `Qwen3-TTS-1.7B V7c`) + MIT `Vocos-24kHz` (`13.53M`). Measured **`6.0×` real time** on 1 browser WASM thread
  (Chrome, Apple M1 Pro) with automatic sentence chunking, live progress, and cancel support — zero server, zero upload.
- **Instant zero-wait A/B showcase** below comparing `ShuoTTS v3.0.0` directly against legacy `v1.2.1` (`8.46 MB` ONNX).

**Model card:** <https://huggingface.co/greenerdalii/shuo-tts> ·
**Source & docs:** <https://github.com/green-dalii/shuo-tts> ·
**Illustrated guide (EN / 中文):** <https://green-dalii.github.io/shuo-tts/>

### 中文

**ShuoTTS `v3.0.0`** 已直接编译为**纯 Rust WebAssembly SIMD128**（`shuotts_wasm.wasm` 仅 `986 KB`，零外部依赖、零 ONNX Runtime、零外挂词典），在你的浏览器标签页内直接加载 **`29.94 MiB` 单文件 `shuotts_v3.0.bin`** 实时合成任意中文、英文、中英混读及**最长 10,000 字长段落**：

- **纯浏览器实测**：Chrome 单线程 WASM 实时倍率 **`6.0×`**（初始化仅 39 ms），支持自动分句、实时进度条与随时停止，无服务器、永不休眠、不上传任何文字；
- 页面下方同时保留免等待 `ShuoTTS v3.0.0` vs 历史 `v1.2.1` 的 A/B 样本直接试听。
