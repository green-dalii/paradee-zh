---
title: Paradee-zh — 8M bilingual TTS (Mandarin + English)
emoji: 🔊
colorFrom: green
colorTo: indigo
sdk: static
app_file: index.html
# Declaring the model here is what puts this Space on the model page ("Spaces using this
# model"): Hugging Face reads the association from the Space card, not from the model card.
models:
  - greenerdalii/paradee-zh-8m-bilingual
pinned: false
license: apache-2.0
custom_headers:
  # All three are required for the page to be EMBEDDED in huggingface.co/spaces: the parent page
  # sends COEP: require-corp, so a cross-origin iframe document without CORP is blocked outright
  # (measured 2026-12-04: net::ERR_BLOCKED_BY_RESPONSE.NotSameOriginAfterDefaultedToSameOriginByCoep).
  # COOP+COEP keep the direct URL cross-origin isolated, which is what multi-threaded wasm needs.
  cross-origin-embedder-policy: require-corp
  cross-origin-opener-policy: same-origin
  cross-origin-resource-policy: cross-origin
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
- Cross-origin isolation is enabled through this Space's `custom_headers` (COOP + COEP + CORP), so the
  wasm runtime can use multiple threads when the device allows it — both on the direct URL and inside
  the `huggingface.co/spaces` iframe. If isolation is unavailable the page still runs, on one thread,
  and says so in the status line.
- **Local / edge deployment (`v2.5.0` & `v2.0.0` pure-Rust runtime):** for production or embedded use
  without Python or ONNX Runtime, see `native/` in the source repo (0 GPL, CLI + C ABI + zero-dep Python):
  - **`v2.5.0` Single-File `P8M2` (Flagship):** one **29.94 MiB** `paradee_v25.p8m` (embedded neural
    Mainland `g2pO` + `S3-v2 Harmonic-Sharp` 4-step Flow-Matching + MIT `Vocos-24kHz`, 0 `jieba`/external
    dicts), **0.99%** zh CER (**0.98%** core), **0.78%** en WER, **2.71%** cs CER (**0.921** EN recall), **39.5× RT** (1T), **63.8 MB** single-utt RSS.
  - **`v2.0.0` Ultra-Compact 8M `P8M1`:** **16.7 MiB** full stack (`.p8m` + mmap `paradee_g2p.bin` + CLI),
    **55.6 MB** single-utt RSS, **37.7 ms** cold TTFA, **76.6× RT** (1T Accelerate) / **50.4× RT** pure Rust.

**Model card:** <https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual> ·
**Source, docs and benchmarks:** <https://github.com/green-dalii/paradee-zh> ·
**Illustrated guide (EN / 中文):** <https://green-dalii.github.io/paradee-zh/>

### 中文

**8.46 MB / 7.885M 参数**的中英双语（含句内混读）int8 ONNX 语音合成模型，在**你的浏览器里**用 ONNX
Runtime Web（WebAssembly）推理：没有服务器、没有 API、不上传任何文字。图与中文词表都在本地加载。

- 直接输入中文/英文，或点预置句试听（页面默认开启 tolerant 容错并如实列出跳过的符号）；
- 首屏约 11 MB（模型与 wasm 以 `.gz` 预压缩随页发布，页面自己解压——静态 Space 不做传输压缩）；
- 中文词表 6.43 MB、英文词表 2.58 MB，按需、只下载一次；
- 本 Space 用 `custom_headers` 开了跨源隔离，wasm 运行时可以用多线程；
- **本地/端侧部署（`v2.5.0` 与 `v2.0.0` 纯 Rust 原生运行时）**：见源码仓库 `native/`，零 Python / 零 ONNX Runtime / 零 GPL——旗舰 **`v2.5.0`** 单文件 `29.94 MiB` `paradee_v25.p8m`（内置 `g2pO` + 4 步 Flow-Matching + MIT Vocos，零 `jieba`/外挂词典，Public-400 `zh CER 0.99%`、`en WER 0.78%`、`cs CER 2.71%`、单核 **39.5×**）；超轻 **`v2.0.0`** 全栈仅 **16.7 MiB**、单句峰值 **55.6 MB**、单核 **76.6×**（Accelerate）/ **50.4×**（纯 Rust）。

模型只有两个固定音色、不支持克隆，在 UTMOS22 仪器读数上普通话比教师低约 0.38（UTMOS22 仅作相对参考信号，在真人普通话录音上会反向）；这些限制与完整口径都在模型卡里。
