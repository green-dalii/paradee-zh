<div align="center">

# ShuoTTS（说）

**单个 `29.9 MiB` 纯 Rust 文件，实现棚录级普通话、英文与句内中英混读语音合成。**  
*零 Python · 零 ONNX Runtime · 零外挂词典 · 零 GPL*

[English](README.md) · **简体中文** · [中英七章交互式图解导览](https://green-dalii.github.io/shuo-tts/zh-CN/) · [浏览器 WASM 在线试听](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)

[![Release: v3.0.0](https://img.shields.io/badge/release-v3.0.0-0b6e61.svg?style=flat-square)](https://github.com/green-dalii/shuo-tts/releases/tag/v3.0.0)
[![HF Model](https://img.shields.io/badge/%F0%9F%A4%97%20Model-greenerdalii%2Fshuo--tts-0b6e61.svg?style=flat-square)](https://huggingface.co/greenerdalii/shuo-tts)
[![HF Space](https://img.shields.io/badge/%F0%9F%A4%97%20%E5%9C%A8%E7%BA%BF%E8%AF%95%E5%90%AC-WASM%20SIMD128-197a4b.svg?style=flat-square)](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)
[![图解导览](https://img.shields.io/badge/%E5%9B%BE%E8%A7%A3%E5%AF%BC%E8%A7%88-%E4%B8%AD%E8%8B%B1%E4%B8%83%E7%AB%A0-2d8a61.svg?style=flat-square)](https://green-dalii.github.io/shuo-tts/zh-CN/)
[![CI](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0%20%7C%200%20GPL-52606d.svg?style=flat-square)](LICENSE)

</div>

---

| **29.9 MiB** 单文件全包 | **第 1 / 12** 普通话与混读 | **39.5×** 单核 CPU 实时 | **11.6 ms** 零拷贝冷启 |
| :---: | :---: | :---: | :---: |
| 全栈仅 `31.6 MiB`（`94.8%` 纯模型，`0` 外挂词典） | **`0.99%`** 普通话（核心 `0.98%`）· **`2.71%`** 混读（`92.1%` 召回） | Chrome WASM **`6.0×`**（`986 KB`）· 比 T4 GPU 大模型快 `21–120×` | 单句 **`63.8 MB`** RSS · 逐字节确定性 · 零 GPL |

**`ShuoTTS v3.0.0`**（由 `Paradee-zh v1–v2` 全面架构换代独立而来）将**大陆普通话神经前端 `g2pO`**、由 `Qwen3-TTS-1.7B` 蒸馏的 **4 步 `Harmonic-Sharp` 流匹配 DiT** 与 **MIT `Vocos-24kHz` 声码器**三合一封入**单个零拷贝 `mmap` 文件（`shuotts_v3.0.bin`，`28.0M` INT8）**。在固定 **12 系统 Public-400 横向基准**（同时覆盖端侧轻模型与 `0.35B–1.9B` 主流大模型）上，以 **`1/68` 参数量**与 **`1/81–1/206` 磁盘开销**斩获**普通话 CER、中英混读 CER 与混读英文词召回三项第 1**。

![ShuoTTS v3.0.0 对比历史版本核心指标](release/figures/fig_v3_overview.png)

---

## 拆开 `shuotts_v3.0.bin`（`29.94 MiB`）

市面上许多「轻量」开源 TTS 只报权重大小，却在依赖树里藏着 **250 MiB – 3.4 GiB** 的 Python、PyTorch、BERT 韵律模型、`jieba`/`pypinyin`、`spaCy` 与 GPL `espeak-ng`。**ShuoTTS v3.0.0** 把整条双语合成链路封装进一个 64 字节对齐单文件，用纯 Rust 在原生 CPU 或浏览器 Web Worker 中直接执行：

![ShuoTTS v3.0.0 单文件架构与全平台部署](release/figures/fig_architecture_v3.png)

- **大陆普通话神经前端 `g2pO` + 内嵌英文 `PG2P`（`1.99M` · `4.64 MiB`）** — 4 层 RoPE Conformer 看整句上下文判多音字（`0.86 ms/句`，`CPP-test 97.3%`、`B1-gold 91.5%`），根治「你得=děi」「称职=chèn」「和=hé」，**彻底告别 `jieba`、`pypinyin`、`spaCy`、`espeak-ng` 与 `--g2p` 第二文件**。
- **`S3-v2 Harmonic-Sharp` 4 步流匹配 DiT（`12.48M` · `12.19 MiB`）** — 双流「汉字 + 音素」编码、全局 RoPE 韵律时长预测器与 4 步整流流匹配 DiT（`CFG=1.7` 蒸馏），由回环质检过的 `Qwen3-TTS-1.7B` (`V7c`) 棚录语料蒸馏而来。
- **原版 MIT `Vocos-24kHz`（`13.53M` · `13.04 MiB`）** — 保留原版收敛的 ConvNeXt-iSTFT 权重做按通道 INT8 量化（对比 FP32 `CAM++ 0.9895`），输出温润干净、无毛刺与金属叠音的 24 kHz 音频。
- **纯 Rust 零拷贝引擎（`1.65 MiB` CLI / `986 KB` WASM）** — `11.6 ms` `mmap` 冷启、复用 `Scratch` 缓冲（单句 `63.8 MB` RSS）、macOS Accelerate BLAS（`39.5×` 1T）与跨平台纯 Rust 回退（`12.4×` 1T）、C ABI（`libparadee_ffi`）、纯标准库 Python `ctypes` 封装，**与 PyTorch INT8 波形对齐达 `+81..+95 dB` SI-SDR**。

### 为什么 4 步非自回归流匹配在可靠性上反超语音大模型？

自回归语音大模型（`Qwen3-TTS`、`VoxCPM1.5`、`CosyVoice2`）逐 token 生成音频，在复杂数字、金额与专名上偶发重复或幻觉（如把「245 万元」读成「两千四百五十元分分」）。`ShuoTTS v3.0.0` 先用全局 RoPE 规划好每个音节的精确帧长，再通过 **4 步直线欧拉积分**并行绘出全部 Mel 帧——**从架构根上消灭复读与吞字**，同时在单核 CPU 上比 `0.35B–1.9B` 模型跑在 NVIDIA T4 GPU 上仍快 **`21–120×`**：

![4 步 Harmonic-Sharp 流匹配原理解析与自回归对比](release/figures/fig_flow_matching_explainer.png)

---

## 试听样本与浏览器实时体验

▶ **[在 Chrome 浏览器直接实时合成 ShuoTTS v3.0.0（纯 Rust WASM SIMD128 · `6.0×` 实时 · 零后端）](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)** —— 或点击下方 24 kHz 棚录样本直接对比 `ShuoTTS v3.0.0` 与历史 `v1.2.1`：

| 场景 | 输入文本 | ShuoTTS `v3.0.0`（24 kHz） | 历史 `v1.2.1` |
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

从 [Hugging Face](https://huggingface.co/greenerdalii/shuo-tts) 或 [GitHub Releases](https://github.com/green-dalii/shuo-tts/releases/tag/v3.0.0) 下载单个 `shuotts_v3.0.bin`（`29.94 MiB`）：

```bash
git clone https://github.com/green-dalii/shuo-tts && cd shuo-tts
cargo build --manifest-path native/Cargo.toml --release

# 中文、英文或句内混读 —— 只需这一个模型文件，无需 --g2p：
./native/target/release/shuotts \
  --model shuotts_v3.0.bin \
  --text "你得做个称职的母亲，帮我 check 一下 latency！" \
  --out out.wav

# 纯英文（同一统一棚录音色）：
./native/target/release/shuotts \
  --model shuotts_v3.0.bin --voice en \
  --text "ShuoTTS runs in thirty megabytes of pure Rust with zero Python dependencies." \
  --out en.wav
```

### 2. 零依赖 Python API（纯标准库 `ctypes`，系统自带 `/usr/bin/python3` 直接运行）

```python
import sys; sys.path.insert(0, "scripts")
from shuotts import ShuoTTS

tts = ShuoTTS("shuotts_v3.0.bin")
tts.to_wav("这个 PR 我下午再 review 一下，订单金额 12,500 元。", "out.wav")
```

C / C++ / Swift / Kotlin / Go 嵌入请链接 `libparadee_ffi` 与 [`native/crates/paradee-ffi/include/paradee.h`](native/crates/paradee-ffi/include/paradee.h)（`g2p_path = NULL`）。完整流式 PCM、WASM 构建及历史 `v2.0.0`（`16.7 MiB` 超轻 8M）/ `v1.2.1`（ONNX）说明见 [`native/README.md`](native/README.md) 与 [`docs/zh-CN/deployment.md`](docs/zh-CN/deployment.md)。

<details>
<summary><b>三条交付线对比（旗舰 v3.0.0 vs 历史兼容 v2.0.0 & v1.2.1）</b></summary>

| 交付线 | 产物 | 全栈磁盘 | 峰值 RSS | 单核速度（M1 Pro） | Public-400 | 适用场景 |
|---|---|---:|---:|---:|---|---|
| **★ `ShuoTTS v3.0.0`** | `shuotts_v3.0.bin`（`29.9 MiB`）+ CLI / WASM | **31.6 MiB**（`0` 词典） | **63.8 MB** 单句 · **147 MB** 批 | **39.5×** CPU · **6.0×** WASM | **0.99%** zh · 0.78% en · **2.71%** cs | 最高音质与识别率、单文件本地 / 端侧 / CPU 服务 / 浏览器 |
| **`v2.0.0` 超轻 8M** | `paradee_v12.p8m` + `paradee_g2p.bin` + CLI | **16.7 MiB** | **55.6 MB** 单句 · **98 MB** 批 | **76.6×**（Acc）/ **50.4×**（Rust） | 1.64% zh · **0.16%** en · 3.36% cs | 硬约束 `<20 MiB` 闪存或 `37.7 ms` 极速首包（零 GPL） |
| **`v1.2.1` 历史 ONNX** | `paradee_int8.onnx`（`8.46 MB`）+ `config.json` | 374.7 MiB（pip） | 567 MB zh · 1,570 MB 双语 | 35.3×（1T）/ 47.0×（2T） | 1.36% zh · **0.16%** en · 3.70% cs | 既有 Python ONNX Runtime 管线兼容 |

</details>

---

## 评测基准

全部 **12 个系统**——7 组端侧轻模型（**Apple M1 Pro CPU**）与 5 个现代 `0.35B–1.9B` 双语大模型（**NVIDIA Tesla T4 GPU, `BS=1`**）——均在冻结的 **Public-400** 句集（200 普通话 / 100 英文 / 100 混读，Apache-2.0）上采用完全一致的本地 ASR 仪器（`Paraformer-zh` + `Whisper large-v3`）打分，逐句预测完整存档于 [`release/benchmarks/`](release/benchmarks/README.md)。

### 1. Public-400 十二系统可视化成绩单

![Public-400 十二系统可视化评测成绩单](release/figures/fig_benchmark_scorecard.png)

#### 核心亮点速览（5 个代表性系统）

| 系统 | 运行硬件 | 全栈磁盘 | 单流速度 | **普通话 CER ↓**（核心 156） | **混读 CER ↓**（英文召回 ↑） | 英文 WER ↓ |
|---|---|---:|---:|---:|---:|---:|
| **★ ShuoTTS `v3.0.0`**（`28M`，单文件） | M1 Pro 单核 CPU | **31.6 MiB** | **39.5×** | **0.99%**（**0.98%**）`#1` | **2.71%**（**92.1%**）`#1` | 0.78% |
| 历史 `v2.0.0`（`7.9M`，纯 Rust 8M） | M1 Pro 单核 CPU | **16.7 MiB** | **76.6×** | 1.64%（1.91%） | 3.36%（89.9%） | **0.16%** |
| Kokoro-82M（`82M`，v1/v2 教师） | M1 Pro CPU | 1,424.2 MiB | 8.5× | 2.34%（1.13%） | 4.40%（86.4%） | **0.08%** |
| Qwen3-TTS-1.7B（`1.92B`，v3 教师） | T4 GPU（`BS=1`） | 5,537.9 MiB\* | 0.33× | 2.10%（1.69%） | 4.15%（85.0%） | 0.39% |
| VoxCPM1.5（`0.89B`，44.1 kHz） | T4 GPU（CPU `0.19×`） | 3,089.2 MiB\* | 0.83× | 2.54%（1.35%） | 2.73%（89.7%） | 0.31% |

<details>
<summary><b>展开完整 12 系统 Public-400 原始数值表（便于核对与引用）</b></summary>

| 系统 | 参数量 | 模型体积 | 全栈磁盘 | 峰值内存（RAM + 显存） | 冷加载 | 单流速度 | 普通话 CER ↓（核心） | 英文 WER ↓ | 混读 CER ↓ | 混读英文召回 ↑ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **★ ShuoTTS `v3.0.0`（Rust `P8M2`）** | **28.0M** | **29.9 MiB** | **31.6 MiB** | **147 MB**（单句 63.8） | **11.6 ms** | **39.5×**（1T CPU） | **0.99%**（**0.98%**） | 0.78% | **2.71%** | **0.921** |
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

### 2. 帕累托前沿与 `v1.0 → v3.0` 演进轨迹

历经三代演进，`ShuoTTS` 不断向左下角推进，以 **`31.6 MiB` 全栈体积**与 **`0.99%` 普通话 CER** 占据 12 系统帕累托最优位置：

![全 12 系统全栈体积 vs 普通话准确率与 v1.0.0 到 ShuoTTS v3.0.0 演进曲线](release/figures/fig_horizontal.png)

### 3. 诊断透视：纯声学模型能力 vs 前端格式处理

`ShuoTTS v3.0.0` 只是赢在数字日期吗？将普通话拆分为 **156 句纯正文** 与 **44 句数字/日期/金额/符号** 后答案一目了然：**它在两半全都拿第一**——纯正文 **`0.98%` 位列 12 系统第 1**，格式句也保持 **`1.00%`**（对比大模型的 `2.7%–51.4%`）：

![12 系统核心声学模型 vs 前端格式处理诊断拆分](release/figures/fig_core_vs_frontend.png)

### 4. 真实全栈开销与端侧部署前沿

在 Python / PyTorch 栈中，裸权重文件掩盖了 `55–98%` 的运行时与词典膨胀。`ShuoTTS v3.0.0` 将 **`94.8%` 用于纯模型本体**（磁盘小 `45–206×`、RAM+显存低 `55–97×`），冷加载仅 **`11.6 ms`**（比 `Qwen3-TTS-1.7B` 快 **`1,678×`**），纯 CPU 推理比 `VoxCPM1.5` 快 **`204×`**：

![全 12 系统堆积磁盘开销与峰值内存/显存对比](release/figures/fig_footprint.png)

![12 系统部署前沿：速度 vs 总内存与冷启加载耗时](release/figures/fig_speed_memory_frontier.png)

### 5. 客观取舍与 `v3.1.0` 打磨路线

- **大参数模型的优势区间**：`0.35B–1.9B` 大模型在纯英文 WER（`0.31–0.39%` vs `0.78%`）以及零样本音色克隆、多说话人与情感控制上明显领先；`ShuoTTS v3.0.0` 采用单一固定棚录音色（`V7c`），专注极致端侧效率与高可靠离线朗读。
- **不虚构真人 MOS**：全部人耳检验为盲听偏好测试；UTMOS22 仅作同尺代理指标（在静音时长上单调 `r = +0.977`，见 [`instrument-calibration`](reference/research/instrument-calibration-2026-12.md)）。
- **`v3.1.0` 听感打磨清单**（来自 `v3.0.0` 盲听签收）：（1）微提略显舒缓的默认语速（`~1.08–1.12×`）；（2）强化词组连读协同发音，消除局部「一字一顿」感；（3）提升英文与混读英文的母语自然度、减弱轻微中文腔。

---

## 历史沿革（从 `Paradee-zh` 到 `ShuoTTS`）

**`ShuoTTS`** 脱胎于早期 **`Paradee-zh`**（最初基于 Sahil Mahendrakar 的 8M [Paradee](https://github.com/sahilmahendrakar/paradee) 架构蒸馏 [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh)）。三代演进中每一层逐步重构替换，至 **`v3.0.0`** 已 0% 复用原 Paradee / Kokoro 权重、前端或声码器，由此正式独立更名为 **`ShuoTTS`**：

| 代际 | 当时名称 | 架构里程碑 | 全栈磁盘 | 双语峰值 RSS | 普通话 CER |
|---|---|---|---:|---:|---:|
| **`v1.0 – v1.2.1`** | `Paradee-zh` | 热启动 8M（`7.885M`）Kokoro 蒸馏；音色筛选 `zf_023`、B1 多音字层、三声轮廓修复（`17.90% → 5.79%`）、Python+ONNX 瘦身（`908 → 374.7 MiB`）。 | `908 → 374.7 MiB` | `1,570 MB`（纯中 `567`） | `1.21% → 1.36%` |
| **`v2.0.0`** | `Paradee-zh` | 沿用 8M 权重封入 `P8M1` + 全新 5-Crate 零依赖纯 Rust 运行时（`76.6×` 单核，零 Python/ORT/GPL）。 | **`16.7 MiB`** | **`98 MB`**（单句 `55.6`） | `1.64%` |
| **`v3.0.0`** | **`ShuoTTS`** | **彻底架构换代**：`Qwen3-TTS-1.7B` `V7c` 蒸馏、大陆神经 `g2pO`、4 步 `Harmonic-Sharp` DiT、MIT `Vocos-24kHz` 封入**单个 `29.9 MiB` `P8M2` 文件** + `986 KB` Chrome WASM 引擎。 | **`31.6 MiB`**（`0` 词典） | **`147 MB`**（单句 `63.8`） | **`0.99%`**（核心 `0.98%`） |

---

## 文档导航

| 文档 | 内容 |
|---|---|
| [**中英七章交互式图解导览**](https://green-dalii.github.io/shuo-tts/zh-CN/) | 费曼 + 3Blue1Brown 风格零依赖静态站点，深入浅出讲清 `ShuoTTS v3.0.0` 原理、流匹配、训练与 12 系统评测（源码 [`docs/presentations/`](docs/presentations/README.md)） |
| [**在线试听与浏览器 Demo（HF Space）**](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) | `ShuoTTS v3.0.0` 纯 Rust WebAssembly SIMD128 浏览器实时合成（`986 KB` `.wasm`，Chrome `6.0×`）+ 棚录 A/B 对比 |
| [**纯 Rust 原生运行时（`native/README.md`）**](native/README.md) | `shuotts` CLI、C ABI `libparadee_ffi`、`shuotts.py`、跨平台编译与流式 PCM |
| [**部署与运行说明**](docs/zh-CN/deployment.md) · [**文档总索引**](docs/README.md) | 英文文档：[Quickstart](docs/en/quickstart.md) / [API](docs/en/api.md) / [Deployment](docs/en/deployment.md) / [FAQ](docs/en/faq.md) |
| [**Hugging Face 模型卡**](release/README.md) · [**Public-400 评测集**](release/benchmarks/README.md) | 逐句 JSONL、精确字节账本、哈希与历史 `v1.2 / v2.0` 600 句对照 |
| [**路线图（ROADMAP）**](ROADMAP.md) · [**变更日志（CHANGELOG）**](CHANGELOG.md) · [**研究档案**](reference/research/README.md) | 完整 S0–S3 工程实验记录、诚实负结果留档与 `v3.1.0` 路线图 |

## 参与贡献

欢迎提交 Issue、x86/ARM/移动端性能测试、C/Swift/Kotlin 封装以及 `v3.1.0` 韵律研究，详见 [CONTRIBUTING.zh-CN.md](CONTRIBUTING.zh-CN.md)（[English](CONTRIBUTING.md)）、[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)、[SUPPORT.md](SUPPORT.md) 与 [SECURITY.md](SECURITY.md)。

## 许可与致谢

- **`ShuoTTS v3.0.0` 纯 Rust 运行时、`shuotts_v3.0.bin` 权重及 `v2.0.0` 运行时采用 Apache-2.0（内嵌 `Vocos-24kHz` 声码器权重为 MIT）——全链路零 GPL。**
- **致谢与演进渊源**：`ShuoTTS v3.0.0` 双语蒸馏语料由 [Qwen3-TTS-1.7B](https://github.com/QwenLM/Qwen3-TTS)（Apache-2.0）合成，声码器采用 Hubert Siuzdak 的 [Vocos-24kHz](https://github.com/gemelo-ai/vocos)（MIT）；早期 `v1.0–v2.0`（曾用名 `Paradee-zh`）起步于 [Paradee](https://github.com/sahilmahendrakar/paradee)（Apache-2.0）与 [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh)（Apache-2.0）。完整第三方许可见 [`NOTICE`](NOTICE) 与 [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md)。

```bibtex
@software{shuotts_2026,
  title   = {ShuoTTS: Single-File Pure-Rust Bilingual (Mandarin + English) Edge TTS},
  author  = {the ShuoTTS authors},
  year    = {2026},
  version = {3.0.0},
  url     = {https://github.com/green-dalii/shuo-tts}
}
```
