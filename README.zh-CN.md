<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="release/brand/hero-dark.jpg">
  <source media="(prefers-color-scheme: light)" srcset="release/brand/hero-light.jpg">
  <img alt="ShuoTTS · 说 — 29.9 MiB 纯 Rust 离线双语语音合成" src="release/brand/hero-light.jpg" width="100%">
</picture>

# ShuoTTS · 说

**单个 `29.9 MiB` 纯 Rust 文件，离线合成自然清晰的普通话、英文与句内中英混读语音。**  
*无需 Python · 无需 ONNX Runtime · 无需外挂词典 · 零 GPL*

[English](README.md) · **简体中文** · [中英七章交互式图解导览](https://green-dalii.github.io/shuo-tts/zh-CN/) · [浏览器 WASM 在线试听](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)

[![Release: v3.1.0](https://img.shields.io/badge/release-v3.1.0-0b6e61.svg?style=flat-square)](https://github.com/green-dalii/shuo-tts/releases/tag/v3.1.0)
[![HF Model](https://img.shields.io/badge/%F0%9F%A4%97%20Model-greenerdalii%2Fshuo--tts-0b6e61.svg?style=flat-square)](https://huggingface.co/greenerdalii/shuo-tts)
[![HF Space](https://img.shields.io/badge/%F0%9F%A4%97%20%E5%9C%A8%E7%BA%BF%E8%AF%95%E5%90%AC-WASM%20SIMD128-197a4b.svg?style=flat-square)](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)
[![图解导览](https://img.shields.io/badge/%E5%9B%BE%E8%A7%A3%E5%AF%BC%E8%A7%88-%E4%B8%AD%E8%8B%B1%E4%B8%83%E7%AB%A0-2d8a61.svg?style=flat-square)](https://green-dalii.github.io/shuo-tts/zh-CN/)
[![CI](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0%20%7C%200%20GPL-52606d.svg?style=flat-square)](LICENSE)

</div>

---

| **29.9 MiB** 单文件全包 | **第 1 / 12** 普通话与混读召回 | **42.7×** 单核 CPU 实时 | **11.8 ms** 零拷贝冷启 |
| :---: | :---: | :---: | :---: |
| 全栈仅 `31.6 MiB`（`94.7%` 纯模型，`0` 外挂词典） | **`0.79%`** 普通话（核心 `0.88%`）· **`0.54%`** 英文 · **`92.6%`** 混读召回 | WASM SIMD128 **`7.24×`**（`+20.7%`）· 比 T4 大模型快 `23–129×` | 单句 **`63.8 MB`** RSS · 盲听 **`12–0–12`** 胜 v3.0 |

**`ShuoTTS v3.1.0`** 由早期的 `Paradee-zh v1–v2` 彻底换代独立而来。它把整条中英双语语音合成链路装进**单个零拷贝 `mmap` 文件（`shuotts_v3.1.bin`，`28.0M` INT8 参数）**：负责上下文多音字与儿化音消歧的纯神经前端 `NeuralG2P v3.1`、从 `Qwen3-TTS-1.7B` 蒸馏并完成韵律精调的 4 步流匹配声学模型，以及原版 MIT `Vocos-24kHz` 声码器。

在固定的 **12 系统 Public-400 横评**（同时包含端侧 CPU 轻模型与 GPU 上的 `0.35B–1.9B` 主流大模型）上，`ShuoTTS v3.1.0` 以 **`1/68` 参数量**与 **`1/81–1/206` 磁盘开销**，在**普通话 CER（`0.79%`）、纯正文核心 CER（`0.88%`）、格式句 CER（`0.45%`）与混读英文词召回（`92.6%`）**均列第 1，并在 24 场景双盲试听中对 `v3.0.0` 取得 **`12 胜 0 负 12 平`**（$p = 0.00024$）。

![ShuoTTS v3.1.0 对比历史版本核心指标](release/figures/fig_v3_overview.png)

---

## 拆开 `shuotts_v3.1.bin`（`29.94 MiB`）

市面上不少「轻量」开源 TTS 只报权重大小，却在依赖树里藏着 **250 MiB – 3.4 GiB** 的 Python、PyTorch、BERT 韵律模型、`jieba`/`pypinyin`、`spaCy` 与 GPL 协议的 `espeak-ng`。**ShuoTTS v3.1.0** 把读音、声学与声码三个模块统一打包进一个 64 字节对齐的单文件，用纯 Rust 在本机 CPU 或浏览器 Web Worker 中直接运行：

![ShuoTTS v3.1.0 单文件架构与全平台部署](release/figures/fig_architecture_v3.png)

- **内嵌纯神经注音 `NeuralG2P v3.1` + 英文 `PG2P`（`1.99M` · `4.64 MiB`）** — 一颗 4 层 INT8 RoPE Conformer，看完整句语境后在 `<1 ms` 内联合定准普通话多音字（「你得=děi」「称职=chèn」「把 cache 调好=tiáo」）与真儿化音（「花儿」「玩儿」「一点儿」），`CPP-test 97.84%`、未见儿化测试集 `93.33%`，**零硬编码汉字黑名单**；英文侧支持词典护栏驼峰切词（`ShuoTTS`、`FastAPI`）与技术连字符/倍数归一化（`Public-400`、`Llama-3.1-8B`、`5×`），无需 `jieba`、`pypinyin`、`spaCy`、`espeak-ng` 或外置 `--g2p` 词库。
- **4 步流匹配声学模型（`S3-v3` 韵律增强 + `Harmonic-Sharp`，`12.48M` · `12.19 MiB`）** — 同时读取汉字语义与音素序列，先由全局 RoPE 预测每个音节的精确帧长与自然停顿，再通过 4 步直线欧拉积分（`CFG=1.7` 蒸馏）并行生成 100 维 Mel 声谱，补齐真实儿化卷舌音 `'R'` 声学特征——盲听对比 `v3.0.0` **`12 胜 0 负 12 平`**。
- **原版 MIT `Vocos-24kHz` 声码器（`13.53M` · `13.04 MiB`）** — 保留原版 ConvNeXt-iSTFT 权重做按通道 INT8 量化（对比 FP32 `CAM++ 0.9895`），通过纯 Rust `realfft` 逆变换输出干净自然的 24 kHz 波形。
- **无损优化纯 Rust 零拷贝引擎（`1.68 MiB` CLI / `1.01 MB` WASM）** — `11.8 ms` `mmap` 加载、小向量零分配缓存 + 无分支快速指数 GELU/Softmax + 复用暂存缓冲（`SI-SDR = +83.91 dB`），macOS Accelerate 单核达 **`42.7×`**、跨平台纯 Rust 达 **`13.2×`**（`+14.8%`）、浏览器 WASM SIMD128 达 **`7.24×`**（`+20.7%`），提供 C ABI（`libparadee_ffi`）与纯标准库 Python `ctypes` 封装。

### 为什么 4 步非自回归流匹配在稳定性上超过语音大模型？

自回归语音大模型（`Qwen3-TTS`、`VoxCPM1.5`、`CosyVoice2`）逐 token 生成音频，遇到长数字、金额或专名时偶发复读或幻觉（例如把「245 万元」读成「两千四百五十元分分」）。`ShuoTTS v3.1.0` 在发声前就先定好每个音节的精确帧数，再通过 **4 步直线欧拉积分**并行画出整张声谱图——从结构上杜绝循环复读与吞字，单核 CPU 速度也比 `0.35B–1.9B` 大模型跑在 NVIDIA T4 GPU 上快 **`23–129×`**：

![4 步 Harmonic-Sharp 流匹配原理解析与自回归对比](release/figures/fig_flow_matching_explainer.png)

---

## 试听样本与浏览器实时体验

▶ **[在浏览器直接实时合成 ShuoTTS v3.1.0（纯 Rust WASM SIMD128 · `7.24×` 实时 · 支持最长 10,000 字 · 零服务器）](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)** —— 或点击下方 24 kHz 预合成样本直接对比 `ShuoTTS v3.1.0` 与历史 `v1.2.1`：

| 场景 | 输入文本 | ShuoTTS `v3.1.0`（24 kHz） | 历史 `v1.2.1` |
|---|---|---|---|
| **多音字 + 中英混读** | 你得做个称职的母亲，帮我 check 一下 latency！ | [▶ v3_polyphone.wav](release/samples/v3_polyphone.wav) | — |
| **日常普通话** | 今天天气很好，我们一起去公园散步吧。 | [▶ v3_zh_invite.wav](release/samples/v3_zh_invite.wav) | [zh_invite.wav](release/samples/zh_invite.wav) |
| **会议 / 时间** | 会议改到明天下午三点，请提前十分钟到。 | [▶ v3_zh_meeting.wav](release/samples/v3_zh_meeting.wav) | [zh_meeting.wav](release/samples/zh_meeting.wav) |
| **数字 / 金额** | 订单金额是 1,280 元，优惠后 999.5 元。 | [▶ v3_zh_numbers.wav](release/samples/v3_zh_numbers.wav) | [zh_numbers.wav](release/samples/zh_numbers.wav) |
| **中英混读（研发）** | 这个 PR 我下午再 review 一下，CI 通过就 merge。 | [▶ v3_zh_mixed.wav](release/samples/v3_zh_mixed.wav) | [zh_mixed.wav](release/samples/zh_mixed.wav) |
| **中英混读（指标）** | 把这个 API 的 latency 从 120 毫秒降到 80 毫秒。 | [▶ v3_cs_latency.wav](release/samples/v3_cs_latency.wav) | [cs_latency.wav](release/samples/cs_latency.wav) |
| **纯英文** | The quick brown fox jumps over the lazy dog. | [▶ v3_en_demo.wav](release/samples/v3_en_demo.wav) | [en_demo.wav](release/samples/en_demo.wav) |

---

## 快速开始

### 1. 单文件纯 Rust CLI（首选 —— 零 Python、零词典、零 GPL）

从 [Hugging Face](https://huggingface.co/greenerdalii/shuo-tts) 或 [GitHub Releases](https://github.com/green-dalii/shuo-tts/releases/tag/v3.1.0) 下载单个 `shuotts_v3.1.bin`（`29.94 MiB`）：

```bash
git clone https://github.com/green-dalii/shuo-tts && cd shuo-tts
cargo build --manifest-path native/Cargo.toml --release

# 中文、英文或句内混读 —— 只需这一个模型文件，无需 --g2p：
./native/target/release/shuotts \
  --model shuotts_v3.1.bin \
  --text "你得做个称职的母亲，帮我 check 一下 latency！" \
  --out out.wav

# 纯英文（同一统一音色）：
./native/target/release/shuotts \
  --model shuotts_v3.1.bin --voice en \
  --text "ShuoTTS runs in thirty megabytes of pure Rust with zero Python dependencies." \
  --out en.wav
```

### 2. 零依赖 Python API（仅用标准库 `ctypes`，系统自带 `/usr/bin/python3` 直接运行）

```python
import sys; sys.path.insert(0, "scripts")
from shuotts import ShuoTTS

tts = ShuoTTS("shuotts_v3.1.bin")
tts.to_wav("这个 PR 我下午再 review 一下，订单金额 12,500 元。", "out.wav")
```

C / C++ / Swift / Kotlin / Go 嵌入请链接 `libparadee_ffi` 与 [`native/crates/paradee-ffi/include/paradee.h`](native/crates/paradee-ffi/include/paradee.h)（`g2p_path = NULL`）。流式 PCM、WASM 构建及历史 `v2.0.0`（`16.7 MiB` 超轻 8M）/ `v1.2.1`（ONNX）说明见 [`native/README.md`](native/README.md) 与 [`docs/zh-CN/deployment.md`](docs/zh-CN/deployment.md)。

<details>
<summary><b>三条交付线对比（旗舰 v3.1.0 vs 历史兼容 v2.0.0 & v1.2.1）</b></summary>

| 交付线 | 产物 | 全栈磁盘 | 峰值 RSS | 单核速度（M1 Pro） | Public-400 | 适用场景 |
|---|---|---:|---:|---:|---|---|
| **★ `ShuoTTS v3.1.0`** | `shuotts_v3.1.bin`（`29.9 MiB`）+ CLI / WASM | **31.6 MiB**（`0` 词典） | **63.8 MB** 单句 · **147 MB** 批 | **42.7×** CPU · **7.24×** WASM | **0.79%** zh · 0.54% en · 2.79% cs（**92.6%** 召回） | 最高音质与识别率、单文件本地 / 端侧 / CPU 服务 / 浏览器 |
| **`v2.0.0` 超轻 8M** | `paradee_v12.p8m` + `paradee_g2p.bin` + CLI | **16.7 MiB** | **55.6 MB** 单句 · **98 MB** 批 | **76.6×**（Acc）/ **50.4×**（Rust） | 1.64% zh · **0.16%** en · 3.36% cs | 硬约束 `<20 MiB` 闪存或 `37.7 ms` 极速首包（零 GPL） |
| **`v1.2.1` 历史 ONNX** | `paradee_int8.onnx`（`8.46 MB`）+ `config.json` | 374.7 MiB（pip） | 567 MB zh · 1,570 MB 双语 | 35.3×（1T）/ 47.0×（2T） | 1.36% zh · **0.16%** en · 3.70% cs | 既有 Python ONNX Runtime 管线兼容 |

</details>

---

## 评测基准

全部 **12 个系统**——7 组端侧轻模型（**Apple M1 Pro CPU**）与 5 个现代 `0.35B–1.9B` 双语大模型（**NVIDIA Tesla T4 GPU, `BS=1`**）——均在冻结的 **Public-400** 句集（200 普通话 / 100 英文 / 100 混读，Apache-2.0）上使用完全一致的本地 ASR 仪器（`Paraformer-zh` + `Whisper large-v3`）打分，逐句预测完整存档于 [`release/benchmarks/`](release/benchmarks/README.md)。

### 1. 核心亮点热力图（Executive Highlights）

![Public-400 核心亮点热力图矩阵](release/figures/fig_executive_heatmap.png)

<details>
<summary><b>展开完整 12 系统 Public-400 原始数值表（便于核对与引用）</b></summary>

| 系统 | 参数量 | 模型体积 | 全栈磁盘 | 峰值内存（RAM + 显存） | 冷加载 | 单流速度 | 普通话 CER ↓（核心） | 英文 WER ↓ | 混读 CER ↓ | 混读英文召回 ↑ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **★ ShuoTTS `v3.1.0`（Rust `P8M2`）** | **28.0M** | **29.9 MiB** | **31.6 MiB** | **147 MB**（单句 63.8） | 11.8 ms | **42.7×**（1T CPU） | **0.79%**（**0.88%**） | 0.54% | 2.79% | **0.926** |
| ShuoTTS `v3.0.0`（Rust `P8M2`） | 28.0M | 29.9 MiB | 31.6 MiB | 147 MB（单句 63.8） | **11.6 ms** | 39.5×（1T CPU） | 0.99%（0.98%） | 0.78% | **2.71%** | 0.921 |
| 历史 `v2.0.0`（Rust 8M `P8M1`） | 7.9M | 7.8 MiB | **16.7 MiB** | **98 MB**（单句 55.6） | 15.4 ms | **76.6×**（1T CPU） | 1.64%（1.91%） | **0.16%** | 3.36% | 0.899 |
| 历史 `v1.2.1`（Python + ONNX） | 7.9M | 8.1 MiB | 374.7 MiB | 1,570 MB（纯中 567） | 260 ms | 47.0×（2T CPU） | 1.36%（1.58%） | **0.16%** | 3.70% | 0.877 |
| Kokoro-82M（fp32 PyTorch） | 82.0M | 624.1 MiB | 1,424.2 MiB | 4,120 MB | 3.18 s | 8.5×（CPU） | 2.34%（1.13%） | **0.08%** | 4.40% | 0.864 |
| Piper（VITS fp32，无混读） | 15.7M | 120.5 MiB | 268.9 MiB | 768 MB | 0.39 s | 39.0×（CPU） | 10.35%（8.46%） | 0.23% | n/a | n/a |
| PrimeTTS v2.1（ONNX + BERT, 16k） | 37.9M | 111.5 MiB | 1,595.6 MiB | 1,988 MB | 3.97 s | 17.2×（CPU） | 8.88%（7.65%） | 3.81% | 10.73% | 0.724 |
| MeloTTS（PyTorch + 2×BERT） | 51.9M | 396.1 MiB | 3,814.5 MiB | 5,166 MB | 2.99 s | 5.3×（CPU） | 6.24%（3.86%） | 0.85% | 13.05% | 0.633 |
| Qwen3-TTS-1.7B（`v3` 教师族） | 1,916.7M | 4,310.8 MiB | 5,537.9 MiB\* | 6.0 GB + 8.3 GB 显存 | 19.47 s | 0.33×（T4 GPU） | 2.10%（1.69%） | 0.39% | 4.15% | 0.850 |
| Qwen3-TTS-0.6B | 905.8M | 2,382.6 MiB | 3,609.8 MiB\* | 4.4 GB + 6.5 GB 显存 | 2.68 s | 0.33×（T4 GPU） | 1.63%（1.32%） | 0.39% | 4.35% | 0.862 |
| VoxCPM1.5（44.1 kHz） | 888.2M | 1,862.9 MiB | 3,089.2 MiB\* | 8.2 GB + 2.8 GB 显存 | 17.28 s | 0.83× T4（0.19× CPU） | 2.54%（1.35%） | 0.31% | 2.73% | 0.897 |
| CosyVoice2-0.5B（含 Flow+HiFT） | 639.2M | 4,631.5 MiB | 6,525.0 MiB\* | 5.8 GB + 2.8 GB 显存 | 23.34 s | 0.90×（T4 GPU） | 2.51%（1.90%） | 0.70% | 11.66% | 0.603 |
| F5-TTS Base（32 步 DiT，无中文 TN） | 350.6M | 1,337.8 MiB | 2,564.1 MiB\* | 6.0 GB + 2.0 GB 显存 | 14.60 s | 1.83×（T4 GPU） | 12.51%（1.54%） | 0.39% | 4.75% | 0.833 |

*\*大参数模型全栈体积为保守下界（仅计权重 + 核心 Python 包，不含约 `2–3 GiB` 的 `nvidia-cuda-*` 运行时库）。*

</details>

### 2. 全 12 系统可视化成绩单与帕累托前沿

![Public-400 十二系统可视化评测成绩单](release/figures/fig_benchmark_scorecard.png)

历经三代演进，`ShuoTTS` 不断向左下角推进，以 **`31.6 MiB` 全栈体积**与 **`0.79%` 普通话 CER** 占据 12 系统帕累托最优位置：

![全 12 系统全栈体积 vs 普通话准确率与 v1.0.0 到 ShuoTTS v3.1.0 演进曲线](release/figures/fig_horizontal.png)

### 3. 诊断拆分：纯声学模型能力 vs 前端格式处理

`ShuoTTS v3.1.0` 只是赢在数字日期吗？将普通话拆分为 **156 句纯正文** 与 **44 句数字/日期/金额/符号** 后，结果很清楚：**两半都是第 1**——纯正文 **`0.88%`**，格式句 **`0.45%`**（对比大模型的 `2.7%–51.4%`）：

![12 系统核心声学模型 vs 前端格式处理诊断拆分](release/figures/fig_core_vs_frontend.png)

### 4. 真实全栈开销与部署前沿

在 Python / PyTorch 栈中，裸权重文件掩盖了 `55–98%` 的运行时与词典膨胀。`ShuoTTS v3.1.0` 有 **`94.7%` 是纯模型本体**（磁盘小 `45–206×`、RAM+显存低 `55–97×`），冷加载仅 **`11.8 ms`**（比 `Qwen3-TTS-1.7B` 快 **`1,657×`**），纯 CPU 推理比 `VoxCPM1.5` 快 **`220×`**：

![全 12 系统堆积磁盘开销与峰值内存/显存对比](release/figures/fig_footprint.png)

![13 系统内存-准确率帕累托前沿与冷启加载耗时](release/figures/fig_speed_memory_frontier.png)

### 5. 客观取舍与 `v3.2.0` 路线图

- **大参数模型的优势区间**：`0.35B–1.9B` 大模型在纯英文 WER（`0.31–0.39%` vs `0.54%`）、`VoxCPM1.5` 混读 CER（`2.73%` vs `2.79%`）以及零样本音色克隆、多说话人与情感控制上领先；`ShuoTTS v3.1.0` 采用单一固定音色（`V7c`），专注离线端侧效率与稳定朗读。
- **不虚构真人 MOS**：全部人耳检验为双盲偏好测试（`v3.1.0` vs `v3.0.0`：**`12 胜 0 负 12 平`**，$p = 0.00024$）；UTMOS22 仅作同尺代理指标（在静音时长上单调 `r = +0.977`，见 [`instrument-calibration`](reference/research/instrument-calibration-2026-12.md)）。
- **`v3.2.0` 路线图**（由 GitHub Issues `#5`–`#8` 追踪）：4→2 步 MeanFlow/Shortcut 蒸馏（`#5`）、真·块级流式合成（TTFA `≤80 ms`，`#6`）、极简多说话人音色扩展（`#7`）与轻量可控停顿/副语言标签（`#8`）。

---

## 历史沿革（从 `Paradee-zh` 到 `ShuoTTS`）

**`ShuoTTS`** 脱胎于早期 **`Paradee-zh`**（最初基于 Sahil Mahendrakar 的 8M [Paradee](https://github.com/sahilmahendrakar/paradee) 架构蒸馏 [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh)）。三代演进中每一层逐步重构替换，至 **`v3.0.0`** 已 0% 复用原 Paradee / Kokoro 权重、前端或声码器，因此正式独立更名为 **`ShuoTTS`**：

| 代际 | 当时名称 | 架构里程碑 | 全栈磁盘 | 双语峰值 RSS | 普通话 CER |
|---|---|---|---:|---:|---:|
| **`v1.0 – v1.2.1`** | `Paradee-zh` | 热启动 8M（`7.885M`）Kokoro 蒸馏；音色筛选 `zf_023`、B1 多音字层、三声轮廓修复（`17.90% → 5.79%`）、Python+ONNX 瘦身（`908 → 374.7 MiB`）。 | `908 → 374.7 MiB` | `1,570 MB`（纯中 `567`） | `1.21% → 1.36%` |
| **`v2.0.0`** | `Paradee-zh` | 沿用 8M 权重封入 `P8M1` + 全新 5-Crate 零依赖纯 Rust 运行时（`76.6×` 单核，零 Python/ORT/GPL）。 | **`16.7 MiB`** | **`98 MB`**（单句 `55.6`） | `1.64%` |
| **`v3.0.0`** | **`ShuoTTS`** | **彻底架构换代**：`Qwen3-TTS-1.7B` `V7c` 蒸馏、内嵌神经注音 `g2pO`、4 步流匹配 DiT、MIT `Vocos-24kHz` 装入**单个 `29.9 MiB` `P8M2` 文件** + Chrome WASM 引擎。 | **`31.6 MiB`**（`0` 词典） | **`147 MB`**（单句 `63.8`） | `0.99%`（核心 `0.98%`） |
| **`v3.1.0`** | **`ShuoTTS`** | **纯神经前端 + 韵律与内核全面打磨**：多音字+儿化联合神经前端 `NeuralG2P v3.1`（零硬编码规则）、`S3-v3` 自然语流与儿化声学（盲听 `12–0–12`）、无损 SIMD/缓存内核（`42.7×` 单核 / `7.24×` WASM）。 | **`31.6 MiB`**（`0` 词典） | **`147 MB`**（单句 `63.8`） | **`0.79%`**（核心 `0.88%`） |

---

## 文档导航

| 文档 | 内容 |
|---|---|
| [**中英七章交互式图解导览**](https://green-dalii.github.io/shuo-tts/zh-CN/) | 第一性原理 + 交互式动画实验室，讲清 `ShuoTTS v3.1.0` 原理、流匹配、训练与 12 系统评测（源码 [`docs/presentations/`](docs/presentations/README.md)） |
| [**在线试听与浏览器 Demo（HF Space）**](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) | `ShuoTTS v3.1.0` 纯 Rust WebAssembly SIMD128 浏览器实时合成（`1.01 MB` `.wasm`、`7.24×`、支持 10,000 字长文本）+ A/B 对比 |
| [**纯 Rust 原生运行时（`native/README.md`）**](native/README.md) | `shuotts` CLI、C ABI `libparadee_ffi`、`shuotts.py`、跨平台编译与流式 PCM |
| [**部署与运行说明**](docs/zh-CN/deployment.md) · [**文档总索引**](docs/README.md) | 英文文档：[Quickstart](docs/en/quickstart.md) / [API](docs/en/api.md) / [Deployment](docs/en/deployment.md) / [FAQ](docs/en/faq.md) |
| [**Hugging Face 模型卡**](release/README.md) · [**Public-400 评测集**](release/benchmarks/README.md) | 逐句 JSONL、精确字节账本、哈希与历史 `v1.2 / v2.0` 600 句对照 |
| [**路线图（ROADMAP）**](ROADMAP.md) · [**变更日志（CHANGELOG）**](CHANGELOG.md) · [**研究档案**](reference/research/README.md) | 完整 S0–S3 工程实验记录、`v3.1.0` 审计与诚实负结果留档及 `v3.2.0` 路线图 |

## 参与贡献

欢迎提交 Issue、x86/ARM/移动端性能测试、C/Swift/Kotlin 封装以及 `v3.2.0` 2 步蒸馏 / 真流式 / 多音色研究，详见 [CONTRIBUTING.zh-CN.md](CONTRIBUTING.zh-CN.md)（[English](CONTRIBUTING.md)）、[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)、[SUPPORT.md](SUPPORT.md) 与 [SECURITY.md](SECURITY.md)。

## 许可与致谢

- **`ShuoTTS v3.1.0` 纯 Rust 运行时、`shuotts_v3.1.bin` 权重及 `v2.0.0` 运行时采用 Apache-2.0（内嵌 `Vocos-24kHz` 声码器权重为 MIT）——全链路零 GPL。**
- **致谢与演进渊源**：`ShuoTTS v3.x` 双语蒸馏语料由 [Qwen3-TTS-1.7B](https://github.com/QwenLM/Qwen3-TTS)（Apache-2.0）合成，声码器采用 Hubert Siuzdak 的 [Vocos-24kHz](https://github.com/gemelo-ai/vocos)（MIT）；早期 `v1.0–v2.0`（曾用名 `Paradee-zh`）起步于 [Paradee](https://github.com/sahilmahendrakar/paradee)（Apache-2.0）与 [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh)（Apache-2.0）。完整第三方许可见 [`NOTICE`](NOTICE) 与 [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md)。

```bibtex
@software{shuotts_2026,
  title   = {ShuoTTS: Single-File Pure-Rust Bilingual (Mandarin + English) Edge TTS},
  author  = {the ShuoTTS authors},
  year    = {2026},
  version = {3.1.0},
  url     = {https://github.com/green-dalii/shuo-tts}
}
```
