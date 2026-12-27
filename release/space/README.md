---
title: ShuoTTS — Bilingual Edge TTS (Mandarin + English)
emoji: 🔊
colorFrom: green
colorTo: teal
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

# ShuoTTS v3.0.0 — Bilingual Edge TTS Showcase & In-Browser Sandbox

**ShuoTTS `v3.0.0`** (evolved from `Paradee-zh v1–v2`) is a single-file, zero-dependency pure-Rust
bilingual (Mandarin + English + in-sentence code-switching) TTS engine:

- **Flagship `ShuoTTS v3.0.0` (`shuotts_v3.0.bin`, `29.94 MiB`):** embeds Mainland neural `g2pO`
  (`1.99M`, zero `jieba`/`pypinyin`), `S3-v2 Harmonic-Sharp` 4-step Flow-Matching DiT (`12.48M`,
  distilled from Qwen3-TTS-1.7B `V7c`), and official MIT `Vocos-24kHz` (`13.53M`). Full stack with
  CLI is **`31.6 MiB`** (`94.8%` pure model, 0 external dictionaries, 0 Python, 0 GPL). Public-400:
  **`0.99%` zh CER (`0.98%` core)**, **`0.78%` en WER**, **`2.71%` cs CER (`0.921` recall)**,
  **`39.5×` 1T CPU**, **`63.8 MB`** single-utt RSS.
- **Instant A/B audio showcase** at the top of this Space comparing `ShuoTTS v3.0.0` directly against
  legacy `v1.2.1` (`8.46 MB` ONNX), plus a **live client-side WebAssembly sandbox** below that runs
  entirely in your tab (no backend, no API, your text never leaves your browser).

**Model card:** <https://huggingface.co/greenerdalii/shuo-tts> ·
**Source & docs:** <https://github.com/green-dalii/shuo-tts> ·
**Illustrated guide (EN / 中文):** <https://green-dalii.github.io/shuo-tts/>

### 中文

**ShuoTTS `v3.0.0`**（由 `Paradee-zh` 演进而来）是单文件、零依赖纯 Rust 中英双语（含句内混读）端侧 TTS：

- **旗舰 `v3.0.0`（`shuotts_v3.0.bin`，`29.94 MiB`）**：单文件内嵌大陆神经前端 `g2pO`（零 `jieba`/零外挂词典）+ 4 步流匹配 DiT（Qwen3-TTS-1.7B `V7c` 蒸馏）+ MIT `Vocos-24kHz`，含 CLI 全栈仅 **`31.6 MiB`**、单核 **`39.5×`**、Public-400 普通话 CER **`0.99%`**（核心 `0.98%`）、英文 WER **`0.78%`**、混读 CER **`2.71%`**（英文词召回 **`0.921`**），零 GPL。
- 页面上方可直接试听 `ShuoTTS v3.0.0` 与历史 `v1.2.1` 的 A/B 棚录对比，下方提供浏览器 WebAssembly 实时合成沙盒（无服务器、不上传文字）。
