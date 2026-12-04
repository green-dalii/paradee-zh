---
title: Paradee-zh — 8M bilingual TTS (Mandarin + English)
emoji: 🔊
colorFrom: green
colorTo: indigo
sdk: static
app_file: index.html
pinned: false
license: apache-2.0
custom_headers:
  cross-origin-embedder-policy: require-corp
  cross-origin-opener-policy: same-origin
---

# Paradee-zh — runs entirely in your browser

An **8.46 MB int8 ONNX** text-to-speech model (7.885M parameters) that reads Mandarin, English, and
Chinese sentences containing English words, synthesized **on your device** with ONNX Runtime Web
(WebAssembly). No API, no upload, no server-side inference: the page loads the graph and the Chinese
G2P dictionary and does everything locally.

- **Try it**: type anything in Chinese or English, or press one of the preset sentences.
- **First screen** is ~11 MB (the graph and the WebAssembly runtime ship pre-compressed as `.gz`;
  the page decompresses them itself because static Spaces do not compress on the fly).
- Typing Chinese loads a **6.43 MB** dictionary; typing English loads **2.58 MB** — only the one your
  text needs, only on first use.
- Cross-origin isolation is enabled through this Space's `custom_headers`, so the wasm runtime can use
  multiple threads when the device allows it.

**Model card:** <https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual> ·
**Source, docs and benchmarks:** <https://github.com/green-dalii/paradee-zh> ·
**Illustrated guide (EN / 中文):** <https://green-dalii.github.io/paradee-zh/>

### 中文

**8.46 MB / 7.885M 参数**的中英双语（含句内混读）int8 ONNX 语音合成模型，在**你的浏览器里**用 ONNX
Runtime Web（WebAssembly）推理：没有服务器、没有 API、不上传任何文字。图与中文词表都在本地加载。

- 直接输入中文/英文，或点预置句试听；
- 首屏约 11 MB（模型与 wasm 以 `.gz` 预压缩随页发布，页面自己解压——静态 Space 不做传输压缩）；
- 中文词表 6.43 MB、英文词表 2.58 MB，按需、只下载一次；
- 本 Space 用 `custom_headers` 开了跨源隔离，wasm 运行时可以用多线程。

模型只有两个固定音色、不支持克隆，自然度低于教师约 0.38 MOS；这些限制与数字都在模型卡里。
