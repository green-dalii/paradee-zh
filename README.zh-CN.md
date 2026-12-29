# ShuoTTS（说）

**单文件、零依赖、纯 Rust 中英双语（含句内混读）端侧语音合成引擎。**

[English](README.md) | **简体中文**

[![Release: v3.0.0](https://img.shields.io/badge/release-v3.0.0-0b6e61.svg)](https://github.com/green-dalii/shuo-tts/releases/tag/v3.0.0)
[![HF Model: ShuoTTS](https://img.shields.io/badge/%F0%9F%A4%97%20Model-greenerdalii%2Fshuo--tts-0b6e61.svg)](https://huggingface.co/greenerdalii/shuo-tts)
[![HF Space: 在线试听](https://img.shields.io/badge/%F0%9F%A4%97%20Space-live%20demo-yellow.svg)](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)
[![在线图解导览](https://img.shields.io/badge/%E5%9B%BE%E8%A7%A3%E5%AF%BC%E8%A7%88-%E4%B8%AD%E8%8B%B1%E4%B8%83%E7%AB%A0-197a4b.svg)](https://green-dalii.github.io/shuo-tts/zh-CN/)
[![CI](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml)
[![License: Apache-2.0 / 0 GPL](https://img.shields.io/badge/license-Apache--2.0%20%7C%200%20GPL-blue.svg)](LICENSE)

> **从 `Paradee-zh` 到 `ShuoTTS v3.0.0`：** `v3.0.0` 完成了与 `v1–v2`（Kokoro / Paradee-8M 血缘）的全面架构脱钩——前端 G2P、声学主干、声码器与封装格式全部重构并整合进**单个 `29.94 MiB` 自包含二进制文件（`shuotts_v3.0.bin`，`28.0M` INT8）**，配合纯 Rust 零拷贝推理引擎（含 CLI 全栈仅 **`31.6 MiB`** —— **94.8% 为纯模型本体，零外挂词典、零 Python、零 ONNX Runtime、零 GPL**），并已直接编译为 **`986 KB` 纯 Rust WebAssembly SIMD128 引擎在 Chrome 浏览器单线程实时跑出 `6.0×`**（[在线体验 Space](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)）。在固定 **12 系统 Public-400 横向基准**（同时覆盖端侧轻模型与 **`Qwen3-TTS-1.7B`、`Qwen3-TTS-0.6B`、`VoxCPM1.5`、`CosyVoice2-0.5B`、`F5-TTS`** 等现代 `0.35B–1.9B` 大参数主流模型）上，`ShuoTTS v3.0.0` 在**普通话 CER（`0.99%` / 核心 `0.98%`）**、**中英混读 CER（`2.71%`）**与**混读英文词召回（`0.921`）**三项全部位列 **12 系统第 1**，单核 CPU **`39.5×` 实时**（比 `0.35B–1.9B` 模型跑在 NVIDIA T4 GPU 上仍快 **`21–120×`**），单句峰值内存仅 **`63.8 MB` RSS**。

![ShuoTTS v3.0.0 对比历史版本核心指标](release/figures/fig_v3_overview.png)

## 为什么做 ShuoTTS v3.0.0

许多标榜「轻量」的开源 TTS 只报权重文件大小，却把 **250 MiB – 3.4 GiB** 的 Python、PyTorch、BERT 韵律模型、`jieba`/`pypinyin`、`spaCy` 与 GPL `espeak-ng` 藏在依赖树里。**ShuoTTS v3.0.0** 把整条双语 TTS 链路压缩进 **1 个可直接 `mmap` 的单文件（`29.94 MiB`）+ 1 个 `1.65 MiB` 原生二进制**：

| `shuotts_v3.0.bin`（`29.94 MiB`）内部构成 | 参数量（INT8） | 体积 | 核心能力 |
|---|---:|---:|---|
| **大陆普通话神经前端 `g2pO` + 内嵌英文 `PG2P`** | `1.99M` | `4.64 MiB` | 4 层 RoPE Conformer 多音字/韵律预测器 + `168 KB` gzip 复合词表 + `2.40 MB` 英文 PG2P。**彻底去 `jieba` / `pypinyin` / `spaCy` / `espeak-ng`，无需 `--g2p` 第二文件。** 根治大陆多音字误读（`你得=děi`、`称职=chèn`、`和=hé`）。 |
| **`S3-v2 Harmonic-Sharp` 4 步流匹配 DiT** | `12.48M` | `12.19 MiB` | 双流「汉字 + 音素」编码、全局 RoPE 时长预测器、4 步 CFG（`1.7`）整流流匹配 DiT，蒸馏自 Apache-2.0 强教师 **Qwen3-TTS-1.7B (`V7c`)**。 |
| **原版 MIT `Vocos-24kHz` ConvNeXt-iSTFT** | `13.53M` | `13.04 MiB` | 按通道对称 INT8 100-Mel 93.75 Hz → 24 kHz 神经声码器（对比 FP32 说话人相似度 `CAM++ 0.9895`），清晰温润、无毛刺与金属叠音。 |
| **纯 Rust `P8M2` 零拷贝引擎（`native/`）** | — | `1.65 MiB` CLI | 64B 对齐 `mmap` 冷加载（`11.6 ms`）、复写 `Scratch` 缓冲、macOS Accelerate BLAS（`39.5×` 1T）与跨平台纯 Rust 回退（`12.4×` 1T）、C ABI（`libparadee_ffi`）、纯标准库 Python（`scripts/shuotts.py`）。**PyTorch INT8 ↔ Rust 数值对齐：`+81..+95 dB` SI-SDR。** |

### 三条交付线（按目标硬件选型）

| 交付线 | 产物 | 全栈磁盘 | 双语峰值 RSS | 速度（M1 Pro 单核） | Public-400 实测 | 适用场景 |
|---|---|---:|---:|---:|---|---|
| **★ `ShuoTTS v3.0.0`（旗舰首选）** | `shuotts_v3.0.bin`（`29.94 MiB`）+ `shuotts` CLI（`1.65 MiB`）/ `shuotts_wasm.wasm`（`986 KB`） | **31.6 MiB**（`0` 词典） | **63.8 MB** 单句 · **147 MB** 批 | **39.5×**（1T Acc）· **6.0×**（Chrome WASM） | **0.99%** zh（核心 **0.98%**）· **0.78%** en · **2.71%** cs（**0.921** 召回） | 最高音质与识别率、单文件本地 / 端侧 / CPU 服务 / 浏览器 WASM（零 GPL） |
| **`v2.0.0` 超轻 8M（兼容线）** | `paradee_v12.p8m` + `paradee_g2p.bin` + CLI | **16.7 MiB** | **55.6 MB** 单句 · **98 MB** 批 | **76.6×**（Acc）/ **50.4×**（Rust） | 1.64% zh · **0.16%** en · 3.36% cs（0.899 召回） | 硬约束 `<20 MiB` 闪存或极速 `37.7 ms` 冷启流式首包（零 GPL） |
| **`v1.2.1` 历史 ONNX（兼容线）** | `paradee_int8.onnx`（`8.46 MB`）+ `config.json` | 374.7 MiB（pip） | 567 MB zh · 1,570 MB 双语 | 35.3×（1T）/ 47.0×（2T） | 1.36% zh · **0.16%** en · 3.70% cs（0.877 召回） | 既有 Python ONNX Runtime 管线兼容 |

## 试听样本（`v3.0.0` 对比历史 `v1.2.1`）

点击下方任意音频即可直接对比 **`ShuoTTS v3.0.0`**（24 kHz 统一双语棚录音色 `V7c`）与历史 `v1.2.1`（`8.46 MB` Kokoro 蒸馏版），也可以打开 [**在线 Demo Space**](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) 一键试听与体验：

| 场景 | 文本 | ShuoTTS `v3.0.0` | 历史 `v1.2.1` |
|---|---|---|---|
| 多音字 + 中英混读 | 你得做个称职的母亲，帮我 check 一下 latency！ | [v3_polyphone.wav](release/samples/v3_polyphone.wav) | — |
| 日常普通话 | 今天天气很好，我们一起去公园散步吧。 | [v3_zh_invite.wav](release/samples/v3_zh_invite.wav) | [zh_invite.wav](release/samples/zh_invite.wav) |
| 会议 / 时间 | 会议改到明天下午三点，请提前十分钟到。 | [v3_zh_meeting.wav](release/samples/v3_zh_meeting.wav) | [zh_meeting.wav](release/samples/zh_meeting.wav) |
| 数字 / 金额 | 订单金额是 1,280 元，优惠后 999.5 元。 | [v3_zh_numbers.wav](release/samples/v3_zh_numbers.wav) | [zh_numbers.wav](release/samples/zh_numbers.wav) |
| 中英混读（研发） | 这个 PR 我下午再 review 一下，CI 通过就 merge。 | [v3_zh_mixed.wav](release/samples/v3_zh_mixed.wav) | [zh_mixed.wav](release/samples/zh_mixed.wav) |
| 中英混读（指标） | 把这个 API 的 latency 从 120 毫秒降到 80 毫秒。 | [v3_cs_latency.wav](release/samples/v3_cs_latency.wav) | [cs_latency.wav](release/samples/cs_latency.wav) |
| 纯英文 | The quick brown fox jumps over the lazy dog. | [v3_en_demo.wav](release/samples/v3_en_demo.wav) | [en_demo.wav](release/samples/en_demo.wav) |

## 快速开始

### 1. ShuoTTS `v3.0.0` 单文件纯 Rust CLI（首选 —— 零 Python、零词典、零 GPL）

从 [Hugging Face（`greenerdalii/shuo-tts`）](https://huggingface.co/greenerdalii/shuo-tts) 或 [GitHub Releases](https://github.com/green-dalii/shuo-tts/releases/tag/v3.0.0) 下载单个 `shuotts_v3.0.bin`（`29.94 MiB`），编译原生二进制即可运行：

```bash
git clone https://github.com/green-dalii/shuo-tts && cd shuo-tts
cargo build --manifest-path native/Cargo.toml --release

# 中文、英文或句内混读 —— 只需这一个模型文件，不需要 --g2p：
./native/target/release/shuotts \
  --model shuotts_v3.0.bin \
  --text "你得做个称职的母亲，帮我 check 一下 latency！" \
  --out out.wav

# 纯英文（同一统一音色）：
./native/target/release/shuotts \
  --model shuotts_v3.0.bin --voice en \
  --text "ShuoTTS runs in thirty megabytes of pure Rust with zero Python dependencies." \
  --out en.wav
```

### 2. 零依赖 Python API（系统自带 `/usr/bin/python3` 直接跑，纯标准库 `ctypes`）

无需 `pip install`，不装 `numpy` / `torch` / `onnxruntime`：

```python
import sys; sys.path.insert(0, "scripts")
from shuotts import ShuoTTS

tts = ShuoTTS("shuotts_v3.0.bin")
tts.to_wav("这个 PR 我下午再 review 一下，订单金额 12,500 元。", "out.wav")
```

C / C++ / Swift / Kotlin / Go 嵌入请直接链接 `native/target/release/libparadee_ffi` 与 [`native/crates/paradee-ffi/include/paradee.h`](native/crates/paradee-ffi/include/paradee.h)（加载 `shuotts_v3.0.bin` 时 `g2p_path` 传 `NULL`）。完整 CLI 参数、流式 PCM 以及历史 `v2.0.0` / `v1.2.1` 用法见 [`native/README.md`](native/README.md) 与 [`docs/zh-CN/deployment.md`](docs/zh-CN/deployment.md)。

## 评测基准

### 1. Public-400 横向基准（12 个系统：端侧轻模型 + 现代 `0.35B–1.9B` 大参数主流模型）

固定公开 400 句集（200 普通话 / 100 英文 / 100 中英混读，Apache-2.0），全部采用同一套本地 ASR 仪器打分（普通话 `sherpa-onnx Paraformer-zh`，英文与混读 `Whisper large-v3`）。端侧轻模型在 **Apple M1 Pro CPU** 实测；`0.35B–1.9B` 大参数模型因纯 CPU 跑完 400 句需超 10 小时，故在 **NVIDIA Tesla T4 GPU（`BS=1`）** 实测（其中 **`VoxCPM1.5`** 另在同台 M1 Pro CPU 实测标定为 **`0.194×` RT / `5,016 MB` RSS**）。全部 12 臂逐句预测存档于 [`release/benchmarks/`](release/benchmarks/README.md)：

| 系统 | 参数量 | 模型体积 | **全栈磁盘** | 峰值内存（RAM + VRAM） | 冷加载 | 单流速度 | **普通话 CER ↓**（核心 156） | 英文 WER ↓ | **混读 CER ↓** | **混读英文召回 ↑** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **★ ShuoTTS `v3.0.0`（Rust `P8M2`）** | **28.0M** | **29.9 MiB** | **31.6 MiB** | **147 MB**（单句 63.8） | **11.6 ms** | **39.5×**（1T CPU） | **0.99%**（**0.98%**） | 0.78% | **2.71%** | **0.921** |
| 历史 `v2.0.0`（Rust 8M `P8M1`） | 7.9M | 7.8 MiB | **16.7 MiB** | **98 MB**（单句 55.6） | 15.4 ms | **76.6×**（1T CPU） | 1.64%（1.91%） | **0.16%** | 3.36% | 0.899 |
| 历史 `v1.2.1`（Python + ONNX） | 7.9M | 8.1 MiB | 374.7 MiB | 1,570 MB（纯中 567） | 260 ms | 47.0×（2T CPU） | 1.36%（1.58%） | **0.16%** | 3.70% | 0.877 |
| *端侧轻模型基线（M1 Pro CPU）* | | | | | | | | | | |
| Kokoro-82M（fp32 PyTorch） | 82.0M | 624.1 MiB | 1,424.2 MiB | 4,120 MB | 3.18 s | 8.5×（CPU） | 2.34%（1.13%） | **0.08%** | 4.40% | 0.864 |
| Piper（VITS fp32，无混读） | 15.7M | 120.5 MiB | 268.9 MiB | 768 MB | 0.39 s | 39.0×（CPU） | 10.35%（8.46%） | 0.23% | n/a | n/a |
| PrimeTTS v2.1（ONNX + BERT, 16k） | 37.9M | 111.5 MiB | 1,595.6 MiB | 1,988 MB | 3.97 s | 17.2×（CPU） | 8.88%（7.65%） | 3.81% | 10.73% | 0.724 |
| MeloTTS（PyTorch + 2×BERT） | 51.9M | 396.1 MiB | 3,814.5 MiB | 5,166 MB | 2.99 s | 5.3×（CPU） | 6.24%（3.86%） | 0.85% | 13.05% | 0.633 |
| *2025–2026 大参数主流模型（T4 GPU）* | | | | | | | | | | |
| **Qwen3-TTS-1.7B**（`v3` 教师族） | 1,916.7M | 4,310.8 MiB | 5,537.9 MiB\* | 6.0 GB + 8.3 GB 显存 | 19.47 s | 0.33×（T4 GPU） | 2.10%（1.69%） | 0.39% | 4.15% | 0.850 |
| **Qwen3-TTS-0.6B** | 905.8M | 2,382.6 MiB | 3,609.8 MiB\* | 4.4 GB + 6.5 GB 显存 | 2.68 s | 0.33×（T4 GPU） | 1.63%（1.32%） | 0.39% | 4.35% | 0.862 |
| **VoxCPM1.5**（44.1 kHz） | 888.2M | 1,862.9 MiB | 3,089.2 MiB\* | 8.2 GB + 2.8 GB 显存 | 17.28 s | 0.83× T4（**0.19×** CPU） | 2.54%（1.35%） | 0.31% | 2.73% | 0.897 |
| **CosyVoice2-0.5B**（含 Flow+HiFT） | 639.2M | 4,631.5 MiB | 6,525.0 MiB\* | 5.8 GB + 2.8 GB 显存 | 23.34 s | 0.90×（T4 GPU） | 2.51%（1.90%） | 0.70% | 11.66% | 0.603 |
| **F5-TTS Base**（32 步 DiT，无中文 TN） | 350.6M | 1,337.8 MiB | 2,564.1 MiB\* | 6.0 GB + 2.0 GB 显存 | 14.60 s | 1.83×（T4 GPU） | 12.51%（1.54%） | 0.39% | 4.75% | 0.833 |

*\*大参数模型全栈体积为保守下界：仅计模型权重 + 核心 Python 包（`torch`、`transformers`、模型包），未计入约 `2–3 GiB` 的 `nvidia-cuda-*` CUDA 运行时库。*

> **为什么 `28M` 的 `ShuoTTS v3.0.0` 能在普通话与中英混读上反超 `0.6B–1.9B` 大模型？** 自回归语音大模型（`Qwen3-TTS`、`VoxCPM1.5`、`CosyVoice2`）在复杂数字、金额与生僻术语上偶发幻觉或重复（如把「245 万元」读成「两千四百五十元分分」）。`ShuoTTS v3.0.0` 通过强教师闭环筛选蒸馏 + 确定性文本规范化 + 大陆普通话神经 `g2pO` + 非自回归 4 步流匹配 DiT，以 **`1/68` 参数量** 与 **`1/175` 磁盘占用** 根除了自回归幻觉，并在纯 CPU 上比 `VoxCPM1.5` 快 **`204×`**（`39.5×` vs `0.194×`）。**客观取舍**：大参数模型在纯英文 WER（`0.31%–0.39%` vs `0.78%`）以及零样本音色克隆、多说话人与情感表现力方面仍有明显优势，单音色的 `ShuoTTS v3.0.0` 聚焦极致端侧效率与高可靠朗读。

![全 12 系统全栈体积 vs 普通话准确率与 v1.0.0 到 ShuoTTS v3.0.0 演进曲线](release/figures/fig_horizontal.png)

### 2. 真实全栈开销：模型体积 vs 前端与运行时膨胀（全 12 系统堆积柱状图）

下图所有堆积柱均严格按 [`release/benchmarks/sizes.json`](release/benchmarks/sizes.json) 精确字节线性绘制。`ShuoTTS v3.0.0` **94.8% 都是纯模型本体（`29.9 MiB` 模型 + `1.6 MiB` CLI + `0` 外挂词典）**——全栈磁盘比 PyTorch/BERT 端侧基线小 **45–121×**、比现代 `0.35B–1.9B` 大模型小 **81–206×**，峰值内存（RAM + 显存）低 **55–97×**：

![全 12 系统堆积磁盘开销（模型 vs 前端 vs 运行时）与峰值内存/显存对比](release/figures/fig_footprint.png)

### 3. 已知边界与 `v3.1.0` 打磨路线

- **单一固定棚录音色（`V7c`）**：不支持音色克隆、多说话人对话、歌唱或情感控制。
- **不虚构真人 MOS**：全部人耳检验为盲听偏好/可接受性测试；UTMOS22 仅作同尺参考（在静音时长上单调 `r = +0.977`，且在真人普通话录音上会反向，见 [`instrument-calibration`](reference/research/instrument-calibration-2026-12.md)）。
- **`v3.1.0` 听感打磨清单**（来自 `v3.0.0` 盲听签收记录）：
  1. 默认语速略偏慢 → 标定时长先验（约 `1.08–1.12×`）；
  2. 部分短语的分词停顿略带「一字一顿」感 → 强化协同发音与连续语流韵律；
  3. 纯英文与混读英文较 GT 略显「中文腔」 → 扩大母语感英文/混读配比并加强重音/弱读建模。

## 历史沿革（从 `Paradee-zh` 到 `ShuoTTS`）

**`ShuoTTS`** 脱胎于我们早期的 **`Paradee-zh`** 项目：最初是从 Sahil Mahendrakar 的 8M 两段式 [Paradee](https://github.com/sahilmahendrakar/paradee) 架构起步，蒸馏 [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) 打造端侧中英双语 TTS。历经三代演进，整套技术栈的每一层被逐步重构替换，至 **`v3.0.0`** 已彻底完成与 Paradee / Kokoro 的架构脱钩（0% 原始权重、0% 原始声学/声码器、0% `jieba`/`pypinyin` 前端），因此正式独立更名为 **`ShuoTTS`**：

| 代际 | 当时名称 | 核心架构与里程碑 | 全栈磁盘 | 双语峰值 RSS | 普通话 CER |
|---|---|---|---:|---:|---:|
| **`v1.0.0` – `v1.2.1`** | `Paradee-zh` | 从 `Paradee-8M-v1.3` 热启动蒸馏 Kokoro-82M（`7.885M` 参数）；完成音色筛选（`zf_023`）、B1 多音字层、三声轮廓修复（`17.90% → 5.79%`）、Python+ONNX 瘦身去 torch（`908 → 374.7 MiB`）与浏览器 WebAssembly 演示。 | `908 → 374.7 MiB` | `1,570 MB`（纯中 `567 MB`） | `1.21% → 1.36%` |
| **`v2.0.0`** | `Paradee-zh` | 沿用 `v1.2` 8M 权重重打包为 `P8M1`，**全新自研 5-Crate 零依赖纯 Rust 运行时**（`paradee-dsp`、`paradee-infer`、`paradee-g2p`、CLI、C ABI）——彻底移除 Python、ONNX Runtime、spaCy、espeak-ng 与 GPL（磁盘缩 `22.4×`、内存降 `16.1×`、单核 `76.6×`）。 | **`16.7 MiB`** | **`98 MB`**（单句 `55.6 MB`） | `1.64%` |
| **`v3.0.0`** | **`ShuoTTS`** | **彻底架构换代**：全面替换 Kokoro 教师、Paradee 8M 主干、`vhead` 解码器与 `jieba`/`pypinyin` 词典前端，升级为 Qwen3-TTS-1.7B `V7c` 蒸馏、大陆神经前端 `g2pO`、4 步 `S3-v2 Harmonic-Sharp` 流匹配 DiT 与 MIT `Vocos-24kHz`，三合一封入**单个 `29.94 MiB` `P8M2` 文件**。 | **`31.6 MiB`**（`0` 词典） | **`147 MB`**（单句 `63.8 MB`） | **`0.99%`**（核心 `0.98%`） |

> 完整提交历史、`v1.2.1` 留出 600 句对照 Kokoro-82M 数据以及 `v2.0.0` / `v1.2.1` 兼容能力均完整保留在本仓库与[图解导览「版本演进」一章](https://green-dalii.github.io/shuo-tts/zh-CN/journey.html)中。

## 文档导航

| 文档 | 内容 |
|---|---|
| [**在线图解导览（中英七章）**](https://green-dalii.github.io/shuo-tts/zh-CN/) | 零外部依赖静态站点，深入浅出讲清背景、架构、训练、12 系统横向评测、版本演进与边界（源码见 [`docs/presentations/`](docs/presentations/README.md)） |
| [**在线试听与浏览器 Demo（HF Space）**](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) | `ShuoTTS v3.0.0` 纯 Rust WebAssembly SIMD128 浏览器实时合成（`986 KB` `.wasm`，Chrome 单核 `6.0×`）+ 棚录样本 A/B 对比 |
| [**纯 Rust 原生运行时文档（`native/README.md`）**](native/README.md) | `shuotts` CLI、C ABI `libparadee_ffi`、`shuotts.py`、跨平台编译与流式 PCM |
| [**部署与运行说明**](docs/zh-CN/deployment.md) · [**文档总索引**](docs/README.md) | 英文完整文档：[Quickstart](docs/en/quickstart.md) / [API](docs/en/api.md) / [Deployment](docs/en/deployment.md) / [FAQ](docs/en/faq.md) |
| [**Hugging Face 模型卡**](release/README.md) · [**Public-400 评测集**](release/benchmarks/README.md) | 逐句 JSONL、体积明细、哈希与历史 `v1.2 / v2.0` 600 句对照 |
| [**路线图（ROADMAP）**](ROADMAP.md) · [**变更日志（CHANGELOG）**](CHANGELOG.md) · [**研究档案**](reference/research/README.md) | 完整 S0–S3 探索记录、负结果留档与 `v3.1.0` 规划 |

## 参与贡献

欢迎提交 Issue、x86/ARM/移动端性能测试、C/Swift/Kotlin 封装以及 `v3.1.0` 韵律研究，请阅读 [CONTRIBUTING.zh-CN.md](CONTRIBUTING.zh-CN.md)（[English](CONTRIBUTING.md)）、[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)、[SUPPORT.md](SUPPORT.md) 与 [SECURITY.md](SECURITY.md)。

## 许可与致谢

- **`ShuoTTS v3.0.0` 纯 Rust 运行时、`shuotts_v3.0.bin` 权重及 `v2.0.0` 运行时采用 Apache-2.0（内嵌 `Vocos-24kHz` 声码器权重为 MIT）——全链路零 GPL。**
- **致谢与演进渊源**：
  - `ShuoTTS v3.0.0` 的双语蒸馏语料由 [Qwen3-TTS-1.7B](https://github.com/QwenLM/Qwen3-TTS)（Apache-2.0）合成，声码器采用 Hubert Siuzdak 的 [Vocos-24kHz](https://github.com/gemelo-ai/vocos)（MIT）。
  - 本项目早期 `v1.0–v2.0`（曾用名 `Paradee-zh`）起步于 [Paradee](https://github.com/sahilmahendrakar/paradee)（Apache-2.0, Sahil Mahendrakar）与 [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh)（Apache-2.0）的 8M 蒸馏路线。完整第三方许可见 [`NOTICE`](NOTICE) 与 [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md)。

```bibtex
@software{shuotts_2026,
  title   = {ShuoTTS: Single-File Pure-Rust Bilingual (Mandarin + English) Edge TTS},
  author  = {the ShuoTTS authors},
  year    = {2026},
  version = {3.0.0},
  url     = {https://github.com/green-dalii/shuo-tts}
}
```
