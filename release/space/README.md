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

# ShuoTTS v3.1.0 — Live Pure-Rust WebAssembly Bilingual TTS Demo

**ShuoTTS `v3.1.0`** runs **100% locally inside your browser tab** via pure-Rust WebAssembly SIMD128
(`shuotts_wasm.wasm`, `~1.0 MB`, **zero JS imports, zero ONNX Runtime, zero external dictionaries**)
loading the exact same **`29.94 MiB` single-file `shuotts_v3.1.bin`** (`28.0M` INT8) shipped for desktop/edge:

- **Real-time in-browser synthesis (up to 10,000 characters, sentence-level streaming playback)**: Embedded pure-neural `NeuralG2P v3.1` (`1.95 MB` INT8 RoPE Conformer — standard Mandarin polyphones + retroflex erhua `R` + code-switch context, zero hardcoded rules, zero `jieba`/`pypinyin`) + 4-step `S3-v3` Flow-Matching DiT (`12.48M`, anti-collapse rhythm & natural pace) + MIT `Vocos-24kHz` (`13.53M`). Measured **`7.24×` real time** in WASM SIMD128 (Node.js V8 / Chrome, Apple M1 Pro) and **`42.65×` RT** on 1T native CPU — zero server, zero upload.
- **Public-400 accuracy**: Mandarin CER **`0.79%`** (`#1 / 12`), English WER **`0.54%`**, Code-Switch CER **`2.79%`** (`0.926` EN-term recall), Blind A/B **`12–0–12`** vs `v3.0.0` ($p = 0.00024$).
- **Instant zero-wait A/B showcase** below comparing `ShuoTTS v3.1.0` directly against legacy `v1.2.1` (`8.46 MB` ONNX).

**Model card:** <https://huggingface.co/greenerdalii/shuo-tts> ·
**Source & docs:** <https://github.com/green-dalii/shuo-tts> ·
**Illustrated guide (EN / 中文):** <https://green-dalii.github.io/shuo-tts/>

### 中文

**ShuoTTS `v3.1.0`** 已直接编译为**纯 Rust WebAssembly SIMD128**（`shuotts_wasm.wasm` 仅 `1.0 MB`，零外部依赖、零 ONNX Runtime、零外挂词典），在你的浏览器标签页内直接加载 **`29.94 MiB` 单文件 `shuotts_v3.1.bin`** 实时边算边播任意中文、英文、中英混读及**最长 10,000 字长段落**：

- **纯浏览器实测**：单线程 WASM SIMD128 实时倍率升至 **`7.24×`**（原生单核 **`42.65×`**），Public-400 普通话 CER **`0.79%`**（12 系统第一）、英文 WER **`0.54%`**、混读英文词召回 **`0.926`**，支持自动分句流式播放与随时停止，无服务器、永不休眠、不上传任何文字；
- 页面下方同时保留免等待 `ShuoTTS v3.1.0` vs 历史 `v1.2.1` 的 A/B 样本直接试听。
