<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="release/brand/hero-dark.jpg">
  <source media="(prefers-color-scheme: light)" srcset="release/brand/hero-light.jpg">
  <img alt="ShuoTTS · 说 — 29.9 MiB 纯 Rust 离线双语语音合成" src="release/brand/hero-light.jpg" width="100%">
</picture>

# ShuoTTS · 说

**单个 `29.9 MiB` 纯 Rust 文件，离线合成自然清晰的普通话、英文与句内中英混读语音。**  
*无需 Python · 无需 ONNX Runtime · 无需外挂词典 · 零 GPL*

[English](README.md) · **简体中文** · [中英七章交互式图解导览](https://green-dalii.github.io/shuo-tts/zh-CN/) · [浏览器 WASM 在线试听](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) · [ModelScope 在线试听](https://www.modelscope.cn/studios/greener/shuo-tts-demo)

[![Release: v3.2.1](https://img.shields.io/badge/release-v3.2.1-0b6e61.svg?style=flat-square)](https://github.com/green-dalii/shuo-tts/releases/tag/v3.2.1)
[![HF Model](https://img.shields.io/badge/%F0%9F%A4%97%20Model-greenerdalii%2Fshuo--tts-0b6e61.svg?style=flat-square)](https://huggingface.co/greenerdalii/shuo-tts)
[![HF Space](https://img.shields.io/badge/%F0%9F%A4%97%20%E5%9C%A8%E7%BA%BF%E8%AF%95%E5%90%AC-WASM%208.73%C3%97-197a4b.svg?style=flat-square)](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)
[![ModelScope 模型](https://img.shields.io/badge/ModelScope-%E6%A8%A1%E5%9E%8B-624aff.svg?style=flat-square)](https://www.modelscope.cn/models/greener/shuo-tts)
[![ModelScope 创空间](https://img.shields.io/badge/ModelScope-%E5%88%9B%E7%A9%BA%E9%97%B4-197a4b.svg?style=flat-square)](https://www.modelscope.cn/studios/greener/shuo-tts-demo)
[![图解导览](https://img.shields.io/badge/%E5%9B%BE%E8%A7%A3%E5%AF%BC%E8%A7%88-%E4%B8%AD%E8%8B%B1%E4%B8%83%E7%AB%A0-2d8a61.svg?style=flat-square)](https://green-dalii.github.io/shuo-tts/zh-CN/)
[![CI](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/shuo-tts/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0%20%7C%200%20GPL-52606d.svg?style=flat-square)](LICENSE)

</div>

---

| **29.9 MiB** 单文件全包 | **62.1×** 单核 CPU 实时 | **0.88%** 普通话 · **1.90%** 混读（Fair v2） | **11.9 ms** 零拷贝冷启 |
| :---: | :---: | :---: | :---: |
| 全栈仅 `31.6 MiB`（`94.7%` 纯模型，`0` 词典） | **2 步流匹配提速 +45%** · 浏览器 WASM **`8.73×`** | 全 14 系统公平同尺审计 · 显著胜过 `Qwen3-1.7B`（`1.81%`） | 批内存 **`127 MB`**（单句 `72.3 MB`）· 盲听 **3 胜 2 负 19 平** 胜 v3.1 |

**`ShuoTTS v3.2.0`** 由早期的 `Paradee-zh v1–v2` 彻底换代独立而来，把整条普通话 + 英文语音合成链路装进**单个零拷贝文件（`shuotts_v3.2.bin`，`28.0M` INT8 参数）**：去捷径纯神经注音前端 `NeuralG2P v3.2`、仅需 **2 步**的频带渐变流匹配声学模型（由 `Qwen3-TTS-1.7B` 蒸馏），以及原版未动刀的 MIT `Vocos-24kHz` 声码器。

> **v3.2.1 运行时/Demo PATCH**：`shuotts_v3.2.bin` 权重、字节与全部基准数字均与 v3.2.0 相同。本次只新增浏览器 Demo 的缓存优先与本地持久缓存（首次仍单流下载），并合入图解站移动端导航与 ModelScope 镜像。详见 [CHANGELOG](CHANGELOG.md#v321)。

**升级到 `v3.2.0`，你实际能听到和感受到的变化：**
- **速度暴涨 45%（单核 `62.1×`、浏览器 `8.73×`），听感反而更干净**：声学生成从 4 步砍半到 **2 步**，并在 3 kHz 以上柔和收敛高频引导强度，批处理内存从 `147 MB` 降至 **`127 MB`**；96 对 RMS 对齐盲听中，2 步版反而以 **`3 胜 2 负 19 平`** 小胜 4 步 `v3.1.0`（22/24 胜或平）。
- **不再漏念文件名、运算符和英文缩写，也不再被标点带偏——全程零硬编码黑名单**：泛化语法自然念出 `shuotts_wasm.wasm 1.0 MB + shuotts_v3.2.bin` 里的「点」与「加」；`CER`、`WER`、`API`、`IEEE` 等全大写缩写不再吞掉相邻元音；多音字按分句独立判断并采用贝叶斯概率融合，根治「数据零上传，…续传，…自传」被标点误导与跨词覆盖的老毛病。
- **改用真正公平的新尺子（Fair Benchmark Protocol v2）重审全部 14 个系统**：过去拿单一引擎的规范文本打分，会误伤大模型合法的口语表达（如「十四点五分」vs「十四点零五分」）。新尺子对全部 14 个系统严格对称；即便把这些冤枉扣分全部还给竞品，`ShuoTTS v3.2.0` 在普通话 CER（`0.88%` vs `Qwen3-1.7B 1.81%` / `Qwen3-0.6B 1.47%` / `Kokoro 2.19%`）依然统计显著领先，混读 CER 压至 **`1.90%`**（优于 `v3.1.0` 的 `2.12%`）。

![ShuoTTS v3.2.0、v3.1.0 与 v3.0.0 对比历史版本核心指标](release/figures/fig_v3_overview.png)

---

## 拆开 `shuotts_v3.2.bin`（`29.94 MiB`）

市面上不少「轻量」开源 TTS 只报裸权重大小，背后却拖着 **250 MiB – 3.4 GiB** 的 Python、PyTorch、BERT 韵律模型、`jieba`/`pypinyin`、`spaCy` 和 GPL 协议的 `espeak-ng`。**ShuoTTS v3.2.0** 把文本理解、声学建模与声码还原全部压进一个 64 字节对齐的单文件，用纯 Rust 在本机 CPU 或浏览器 Web Worker 中零依赖直接运行：

![ShuoTTS v3.2.0 单文件架构与全平台部署](release/figures/fig_architecture_v3.png)

- **泛化 FST 结构分词 + 去捷径 `NeuralG2P v3.2` + 英文 `PG2P`（`1.99M` · `4.64 MiB`）** — 用通用有限状态语法自然口语化文件名与运算符（`IDENT.IDENT`、`+`、`=`、`!=`、`<=`、`>=`）；4 层 INT8 RoPE Conformer 按分句独立推理并以贝叶斯对数先验替代贪婪跨词覆盖（`B1-gold 92.28%`、未见儿化 `97.33%`、437 句中文 Py↔Rust **`227/227 = 100%`** 一致，零硬编码黑名单）；英文侧用 10 行通用元音连缀隔离规则根治 `CER`/`WER`/`API`/`IEEE` 吞音。
- **2 步频带渐变流匹配声学模型（`12.48M` · `12.19 MiB`）** — 同时读取汉字与音素，先锁定每个音节的精确时长，再仅用 **2 步直线并行欧拉迭代** 绘出 100 维 Mel 声谱。3 kHz 以上渐变收敛 CFG（`1.7 → 1.0`）叠加冻结 Vocos 对齐的多分辨率 Log-STFT 蒸馏，在削减 `4–12 kHz` 高频过冲（`−10% ~ −11%`）的同时把单核速度推高 **`+45.4%`**。
- **原版锁定 MIT `Vocos-24kHz` 声码器（`13.53M` · `13.04 MiB`）** — 永久锁定原版 100 小时多说话人 ConvNeXt-iSTFT 权重并做按通道 INT8 量化（`CAM++ 0.9895` vs FP32）。我们在 `v3.2` 盲听中以 **`0–23–1`** 证伪了小数据单人 Vocos 微调，因此绝不破坏其洁净相位。
- **零拷贝纯 Rust 运行时（`1.68 MiB` CLI / `1.00 MB` WASM）** — `11.9 ms` `mmap` 秒开，Apple M1 Pro 单核 **`62.1×`**、浏览器 WASM SIMD128 **`8.73×`**（`+20.6%`）、400 句批峰值内存 **`127 MB`**（与 PyTorch INT8 波形重合度 **`+84.7..+94.4 dB SI-SDR`**），提供 C ABI 与纯标准库 Python `ctypes` 接口。

### 为什么 2 步非自回归流匹配既比大模型稳，又快几十到上百倍？

自回归语音大模型（`Qwen3-TTS`、`VoxCPM1.5`、`CosyVoice2`）逐 token 生成声音，遇到复杂数字或金额时偶尔会注意力漂移、出现复读或幻觉（例如把「245 万元」读成「两千四百五十元分分」）。`ShuoTTS v3.2.0` 在发声前就把每个音节的帧数钉死，接着只用 **2 步直线并行前向** 一次性画完所有帧——从结构上杜绝循环复读，单核 CPU 速度也比 `0.35B–1.9B` 大模型在 NVIDIA T4 GPU 上快 **`34–188×`**：

![2 步频带渐变流匹配原理解析与自回归对比](release/figures/fig_flow_matching_explainer.png)

---

## 试听样本与浏览器实时体验

▶ **[在浏览器直接实时合成 ShuoTTS v3.2.0（纯 Rust WASM SIMD128 · `8.73×` 实时 · 支持最长 10,000 字 · 零服务器）](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo)** · **[ModelScope 创空间](https://www.modelscope.cn/studios/greener/shuo-tts-demo)** —— 或点击下方 24 kHz 预合成样本对比 `ShuoTTS v3.2.0` 与历史 `v1.2.1`：

| 场景 | 输入文本 | ShuoTTS `v3.2.0`（24 kHz） | 历史 `v1.2.1` |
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

从 [Hugging Face](https://huggingface.co/greenerdalii/shuo-tts)、[ModelScope](https://www.modelscope.cn/models/greener/shuo-tts) 或 [GitHub Releases](https://github.com/green-dalii/shuo-tts/releases/tag/v3.2.0) 下载单个 `shuotts_v3.2.bin`（`29.94 MiB`）：

```bash
git clone https://github.com/green-dalii/shuo-tts && cd shuo-tts
cargo build --manifest-path native/Cargo.toml --release

# 中文、英文、文件名运算符或句内混读 —— 只需这一个模型文件，无需 --g2p：
./native/target/release/shuotts \
  --model shuotts_v3.2.bin \
  --text "网页端只加载 shuotts_wasm.wasm 1.0 MB + shuotts_v3.2.bin，数据零上传！" \
  --out out.wav

# 纯英文（同一统一音色）：
./native/target/release/shuotts \
  --model shuotts_v3.2.bin --voice en \
  --text "ShuoTTS runs in thirty megabytes of pure Rust with zero Python dependencies." \
  --out en.wav
```

### 2. 零依赖 Python API（仅用标准库 `ctypes`，系统自带 `/usr/bin/python3` 直接运行）

```python
import sys; sys.path.insert(0, "scripts")
from shuotts import ShuoTTS

tts = ShuoTTS("shuotts_v3.2.bin")
tts.to_wav("这个 PR 我下午再 review 一下，订单金额 12,500 元。", "out.wav")
```

C / C++ / Swift / Kotlin / Go 嵌入请链接 `libparadee_ffi` 与 [`native/crates/paradee-ffi/include/paradee.h`](native/crates/paradee-ffi/include/paradee.h)（`g2p_path = NULL`）。流式 PCM、WASM 构建及历史 `v3.1.0` / `v3.0.0` / `v2.0.0`（`16.7 MiB` 超轻 8M）/ `v1.2.1`（ONNX）说明见 [`native/README.md`](native/README.md) 与 [`docs/zh-CN/deployment.md`](docs/zh-CN/deployment.md)。

<details>
<summary><b>全部交付线并列对比（旗舰 v3.2.0 vs v3.1.0 / v3.0.0 / v2.0.0 / v1.2.1）</b></summary>

| 交付线 | 产物 | 全栈磁盘 | 峰值 RSS | 单核速度（M1 Pro） | Public-400（Fair v2） | 适用场景 |
|---|---|---:|---:|---:|---|---|
| **★ `ShuoTTS v3.2.0`** | `shuotts_v3.2.bin`（`29.9 MiB`，2 步）+ CLI / WASM | **31.6 MiB**（`0` 词典） | **72.3 MB** 单句 · **127 MB** 批 | **62.1×** CPU · **8.73×** WASM | **0.88%** zh · 0.62% en · **1.90%** cs（92.1% 召回） | 旗舰推荐：极速单文件本地 / 端侧 / CPU 服务 / 浏览器 |
| **`ShuoTTS v3.1.0`** | `shuotts_v3.1.bin`（`29.9 MiB`，4 步）+ CLI / WASM | 31.6 MiB（`0` 词典） | 63.8 MB 单句 · 147 MB 批 | 42.7× CPU · 7.24× WASM | **0.79%** zh · 0.46% en · 2.12% cs（**92.6%** 召回） | 上代 4 步基线（保留并列对照） |
| **`ShuoTTS v3.0.0`** | `shuotts_v3.0.bin`（`29.9 MiB`，4 步）+ CLI / WASM | 31.6 MiB（`0` 词典） | 63.8 MB 单句 · 147 MB 批 | 39.5× CPU · 6.02× WASM | 0.99% zh · 0.62% en · **1.81%** cs（92.1% 召回） | 首个单文件 `P8M2` 换代版本 |
| **`v2.0.0` 超轻 8M** | `paradee_v12.p8m` + `paradee_g2p.bin` + CLI | **16.7 MiB** | **55.6 MB** 单句 · **98 MB** 批 | **76.6×**（Acc）/ **50.4×**（Rust） | 1.64% zh · **0.08%** en · 2.50% cs | 硬约束 `<20 MiB` 闪存或 `37.7 ms` 极速首包（零 GPL） |
| **`v1.2.1` 历史 ONNX** | `paradee_int8.onnx`（`8.46 MB`）+ `config.json` | 374.7 MiB（pip） | 567 MB zh · 1,570 MB 双语 | 35.3×（1T）/ 47.0×（2T） | 1.36% zh · **0.08%** en · 2.84% cs | 既有 Python ONNX Runtime 管线兼容 |

</details>

---

## 评测基准（Fair Benchmark Protocol v2 · 全 14 系统公平同尺）

从 **`v3.2.0`** 起，全部 **14 个系统**——9 组端侧轻模型（**Apple M1 Pro CPU**，完整并列保留 `v3.2.0`、`v3.1.0`、`v3.0.0`、`v2.0.0` 与 `v1.2.1`）与 5 个现代 `0.35B–1.9B` 双语大模型（**NVIDIA Tesla T4 GPU, `BS=1`**）——均在冻结的 **Public-400** 句集上由严格对称的 **Fair Benchmark Protocol v2**（`scripts/fair_eval.py`，受 `tests/test_fair_eval.py` CI 守卫）统一打分。

为什么要换公平新尺子？早期用单一引擎的规范文本当参考，会误伤竞品合法的普通话口语同义读法（「十四点五分」↔「十四点零五分」、「一千两百」↔「一千二百」、「零下五度」↔「负五摄氏度」）以及 Whisper 的随机数字输出。Fair v2 对参考与转写双侧做完全对称归一，同时对漏负号、数字幻觉、句首赘字、同音错别字**一律严格扣分**。历史冻结的 `v1.x–v3.1.0` 逐句预测文件保持一字节不动，完整存档于 [`release/benchmarks/`](release/benchmarks/README.md)。

### 1. 核心亮点热力图（Fair v2 对称同尺）

![Public-400 核心亮点 Fair v2 对称热力图矩阵](release/figures/fig_executive_heatmap.png)

<details>
<summary><b>展开完整 14 系统 Public-400 Fair Benchmark Protocol v2 原始数值表（便于核对与引用）</b></summary>

| 系统 | 参数量 | 模型体积 | 全栈磁盘 | 峰值内存（RAM + 显存） | 冷加载 | 单流速度 | 普通话核心 ↓（全量 / FE） | 英文 WER ↓* | 混读 CER ↓ | 混读英文召回 ↑ | UTMOS22 EN ↑ | UTMOS22 ZH† |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **★ ShuoTTS `v3.2.0`（2 步 `P8M2`）** | **28.0M** | **29.9 MiB** | **31.6 MiB** | **127 MB**（单句 72.3） | 11.9 ms | **62.1×**（1T CPU） | **0.93%**（0.88% / 0.68%） | 0.62% | **1.90%** | 0.921 | 4.02 | 3.37 |
| ShuoTTS `v3.1.0`（4 步 `P8M2`） | 28.0M | 29.9 MiB | 31.6 MiB | 147 MB（单句 63.8） | 11.8 ms | 42.7×（1T CPU） | **0.88%**（0.79% / 0.46%） | 0.46% | 2.12% | **0.926** | 4.02 | 3.40 |
| ShuoTTS `v3.0.0`（4 步 `P8M2`） | 28.0M | 29.9 MiB | 31.6 MiB | 147 MB（单句 63.8） | **11.6 ms** | 39.5×（1T CPU） | 0.98%（0.99% / 1.00%） | 0.62% | **1.81%** | 0.921 | 3.97 | 3.33 |
| 历史 `v2.0.0`（Rust 8M `P8M1`） | 7.9M | 7.8 MiB | **16.7 MiB** | **98 MB**（单句 55.6） | 15.4 ms | **76.6×**（1T CPU） | 1.91%（1.64% / 0.68%） | 0.08% | 2.50% | 0.899 | 4.34 | 3.60 |
| 历史 `v1.2.1`（Python + ONNX） | 7.9M | 8.1 MiB | 374.7 MiB | 1,570 MB（纯中 567） | 260 ms | 47.0×（2T CPU） | 1.58%（1.36% / 0.59%） | 0.08% | 2.84% | 0.877 | 4.33 | 3.59 |
| Kokoro-82M（fp32 PyTorch） | 82.0M | 624.1 MiB | 1,424.2 MiB | 4,120 MB | 3.18 s | 8.5×（CPU） | 1.13%（2.19% / 5.95%） | **0.00%** | 3.54% | 0.864 | **4.51** | 4.01 |
| Piper（VITS fp32，无混读） | 15.7M | 120.5 MiB | 268.9 MiB | 768 MB | 0.39 s | 39.0×（CPU） | 8.46%（10.03% / 15.57%） | 0.15% | n/a | n/a | 4.34 | 3.74 |
| PrimeTTS v2.1（ONNX + BERT, 16k） | 37.9M | 111.5 MiB | 1,595.6 MiB | 1,988 MB | 3.97 s | 17.2×（CPU） | 7.65%（8.62% / 12.08%） | 3.46% | 9.99% | 0.724 | 4.38 | 4.15 |
| MeloTTS（PyTorch + 2×BERT） | 51.9M | 396.1 MiB | 3,814.5 MiB | 5,166 MB | 2.99 s | 5.3×（CPU） | 3.86%（5.93% / 13.28%） | 0.77% | 12.43% | 0.633 | 3.91 | 2.86 |
| Qwen3-TTS-1.7B（`v3` 教师族） | 1,916.7M | 4,310.8 MiB | 5,537.9 MiB\* | 6.0 GB + 8.3 GB 显存 | 19.47 s | 0.33×（T4 GPU） | 1.69%（1.81% / 2.22%） | 0.31% | 3.28% | 0.850 | 4.28 | 3.35 |
| Qwen3-TTS-0.6B | 905.8M | 2,382.6 MiB | 3,609.8 MiB\* | 4.4 GB + 6.5 GB 显存 | 2.68 s | 0.33×（T4 GPU） | 1.32%（1.47% / 1.98%） | 0.31% | 3.49% | 0.862 | 4.40 | 3.34 |
| VoxCPM1.5（44.1 kHz） | 888.2M | 1,862.9 MiB | 3,089.2 MiB\* | 8.2 GB + 2.8 GB 显存 | 17.28 s | 0.83× T4（0.19× CPU） | 1.35%（2.44% / 6.28%） | 0.23% | 1.87% | 0.897 | 4.21 | 3.19 |
| CosyVoice2-0.5B（含 Flow+HiFT） | 639.2M | 4,631.5 MiB | 6,525.0 MiB\* | 5.8 GB + 2.8 GB 显存 | 23.34 s | 0.90×（T4 GPU） | 1.91%（2.44% / 4.32%） | 0.62% | 10.86% | 0.603 | 4.42 | 3.44 |
| F5-TTS Base（32 步 DiT，无中文 TN） | 350.6M | 1,337.8 MiB | 2,564.1 MiB\* | 6.0 GB + 2.0 GB 显存 | 14.60 s | 1.83×（T4 GPU） | 1.54%（12.52% / 51.46%） | 0.31% | 4.28% | 0.833 | 4.01 | 3.27 |

*\*英文饱和说明：Public-400 英文桶仅 100 句教科书级短句（1,300 词、无数字/专有名词），1 词 = 0.08%，各模型在 Whisper 下普遍触顶饱和（故 Kokoro 出现 0.00%）。†UTMOS22（VoiceMOS-22，16 kHz VITS 时代训练）**不可用于跨架构排名**：受控微扰实测仅给同一音频加 500 ms 静音就可虚高 +0.35 分，且它会把 10% CER 的 Piper（3.74）与 8.6% CER 的 PrimeTTS（4.15）排在 1.9B Qwen3（3.35）与 VoxCPM1.5（3.19）之前，故热力图中仅作中性无色标参考列。大模型全栈磁盘不含约 `2–3 GiB` 的 `nvidia-cuda-*` 库。*

</details>

### 2. 全 14 系统可视化成绩单与帕累托前沿

![Public-400 十四系统可视化评测成绩单](release/figures/fig_benchmark_scorecard.png)

历经三代演进（`v1.0.0 → v3.2.0`），`ShuoTTS` 持续向左下角推进，以 **`31.6 MiB` 全栈体积**、**`<1%` 普通话 CER** 与 **`62.1×` 单核速度** 占据 14 系统帕累托最优区（历史各版完整并列保留）：

![全 14 系统全栈体积 vs 普通话准确率与 v1.0.0 到 ShuoTTS v3.2.0 演进曲线](release/figures/fig_horizontal.png)

### 3. 诊断拆分：纯声学模型能力 vs 前端格式处理

即使在 Fair v2 消除格式偏置之后，把 200 句普通话拆分为 **156 句纯正文** 与 **44 句数字/日期/金额/符号**，结果依然清晰：`ShuoTTS v3.x` 全系在**两半都处于最前列**——纯正文 **`0.88%–0.98%`**（优于 `Kokoro-82M 1.13%` 及 `0.35B–1.9B` 大模型的 `1.32%–1.91%`），格式句 **`0.46%–1.00%`**：

![14 系统核心声学模型 vs 前端格式处理诊断拆分](release/figures/fig_core_vs_frontend.png)

### 4. 真实全栈开销与部署前沿

在 Python / PyTorch 栈中，裸权重文件掩盖了 `55–98%` 的运行时与词典膨胀。`ShuoTTS v3.2.0` 有 **`94.7%` 是纯模型本体**（磁盘小 `45–206×`、RAM+显存低 **`63–112×`**，批内存仅 **`127 MB`**），冷加载仅 **`11.9 ms`**（比 `Qwen3-TTS-1.7B` 快 **`1,636×`**），纯 CPU 推理比 `VoxCPM1.5` 快 **`320×`**：

![全 14 系统堆积磁盘开销与峰值内存/显存对比](release/figures/fig_footprint.png)

![14 系统内存-准确率帕累托前沿与冷启加载耗时](release/figures/fig_speed_memory_frontier.png)

### 5. 客观取舍、评测局限透明说明与后续路线图（`v3.3+`）

- **大参数模型与 `Kokoro` 的优势区间**：纯英文自然度与 WER 上，`Kokoro`（`UTMOS 4.51 / WER 0.00%*`）、`CosyVoice2`（`4.42`）、`Qwen3`（`4.28–4.40 / 0.31%`）和 `VoxCPM1.5`（`4.21 / 0.23%`）明显领先单音色 `ShuoTTS v3.2.0`（`4.02 / 0.62%`）；`VoxCPM1.5` 混读 CER（`1.87%` vs `1.90%`）与我们基本持平，且大模型提供零样本音色克隆、多说话人与情绪控制。
- **诚实解读 `Public-400` 的方法论局限（Issues `#19` & `#20`）**：
  1. *英文桶饱和效应*：`Public-400` 英文集仅含 100 句教科书级短句（1,300 词、零数字与专有名词），1 个词即占 `0.08%`，在 Whisper large-v3 下出现天花板饱和（因此 Kokoro 出现 `0.00%`，并非超越所有闭源大模型）。
  2. *自编句集 22% 前端权重与单 ASR 偏置*：`Public-400` 中文有 44/200（22%）为数字/符号前端句，会拉低无外挂中文 TN 的大模型总分（例如 `VoxCPM1.5` 去掉前端数字与儿化/同音字噪声后，中文核心实质误率仅 `0.31%`，而非总分 `2.44%`）；同时 CER 仅衡量字面可懂度而非自然度，单一 `Paraformer-zh` 对自然儿化/口语助词甚至会出现反向扣分。
  3. *Benchmark v3 升级计划（`Issue #20`）*：正在接入行业独立第三方标准集 **`Seed-TTS-Eval`（`test_zh` / `test_en`）**、**双 ASR 交叉 + 拼音声调误率（Pinyin+Tone PER）** 以及专门捕捉高频电音/失真的 **`NISQA`（`NOI/DIS/COL`）**，与 UTMOS22、盲听 A/B 共同构成 `v3.3+` 评测基准。
- **`v3.2.0` 诚实负结果留档**：小数据单人 Vocos GAN 微调在人耳双盲中 **`0 胜 23 负 1 平`**（引入高频毛刺，已淘汰并永久锁定原版 MIT Vocos）；双倍长尾多音字过采样拉低全局准确率——全部实验证据均完整记录于 [`v32-release-report.md`](reference/research/v32-release-report.md)。
- **不虚构真人 MOS**：全部人耳检验为 RMS `-23 dBFS` 对齐双盲偏好测试（`v3.2.0` 共 96 对；最终 `v3.2.0` vs `v3.1.0`：**`3 胜 2 负 19 平`**）。UTMOS22 透明展示但**不作跨架构排名**——受控实测证实其强烈偏好 2022 派 16 kHz VITS 与首尾静音留白（同一音频加 500 ms 静音即涨 `+0.35` 分，导致 10% CER 的 Piper 得分高于 1.9B Qwen3 与 VoxCPM1.5）。
- **后续演进（`v3.3+`，GitHub Issues `#6`–`#8`、`#10`–`#15`、`#20`）**：Benchmark v3（`Seed-TTS-Eval` + `NISQA`，`#20`）、真·块级流式（`TTFA ≤ 80 ms`，`#6`）、极简多说话人（`#7`）、可控停顿/副语言标签（`#8`）、真整数点积 SIMD GEMM（`#11`）、英文音色与尾爆破音清晰度（`#12`）与一键分发（`pip`/`npm`/Homebrew，`#14`）。

---

## 历史沿革（从 `Paradee-zh` 到 `ShuoTTS`）

**`ShuoTTS`** 脱胎于早期 **`Paradee-zh`**（最初基于 Sahil Mahendrakar 的 8M [Paradee](https://github.com/sahilmahendrakar/paradee) 架构蒸馏 [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh)）。三代演进中每一层逐步重构替换，至 **`v3.0.0`** 已 0% 复用原 Paradee / Kokoro 权重、前端或声码器，因此正式独立更名为 **`ShuoTTS`**：

| 代际 | 当时名称 | 架构里程碑 | 全栈磁盘 | 双语峰值 RSS | 普通话 CER（Fair v2） | 单核 CPU 速度 |
|---|---|---|---:|---:|---:|---:|
| **`v1.0 – v1.2.1`** | `Paradee-zh` | 热启动 8M（`7.885M`）Kokoro 蒸馏；`zf_023`、B1 多音字层、三声轮廓修复（`17.90% → 5.79%`）、Python 瘦身。 | `908 → 374.7 MiB` | `1,570 MB`（纯中 `567`） | `1.21% → 1.36%` | `35.3×`（2T `47×`） |
| **`v2.0.0`** | `Paradee-zh` | 沿用 8M 权重封入 `P8M1` + 5-Crate 零依赖纯 Rust 运行时（零 Python/ORT/GPL）。 | **`16.7 MiB`** | **`98 MB`**（单句 `55.6`） | `1.64%` | **`76.6×`** |
| **`v3.0.0`** | **`ShuoTTS`** | **彻底架构换代**：`Qwen3-TTS-1.7B` `V7c` 蒸馏、内嵌神经注音 `g2pO`、4 步流匹配 DiT、MIT `Vocos-24kHz` 装入**单个 `29.9 MiB` `P8M2` 文件** + 浏览器 WASM（`6.02×`）。 | `31.6 MiB`（`0` 词典） | `147 MB`（单句 `63.8`） | `0.99%`（核心 `0.98%`） | `39.5×` |
| **`v3.1.0`** | **`ShuoTTS`** | **纯神经前端 + 韵律与内核打磨**：多音字+儿化联合神经前端 `NeuralG2P v3.1`（零硬编码规则）、`S3-v3` 自然语流与儿化声学（盲听 `12–0–12`）、无损 SIMD/缓存内核（`7.24×` WASM）。 | `31.6 MiB`（`0` 词典） | `147 MB`（单句 `63.8`） | **`0.79%`**（核心 `0.88%`） | `42.7×` |
| **`v3.2.0`** | **`ShuoTTS`** | **2 步洁净流匹配 + 去捷径前端**：泛化 FST 结构符号分词、分句贝叶斯 `NeuralG2P v3.2`、缩写元音连缀隔离、4→2 步频带渐变 Log-STFT 蒸馏（盲听 `3–2–19` 胜 v3.1）、**`8.73×` WASM**。 | **`31.6 MiB`**（`0` 词典） | **`127 MB`**（单句 `72.3`） | **`0.88%`**（micro `0.79%`） | **`62.1×`**（`+45%`） |

---

## 文档导航

| 文档 | 内容 |
|---|---|
| [**中英七章交互式图解导览**](https://green-dalii.github.io/shuo-tts/zh-CN/) | 费曼学习法 + 3Blue1Brown 交互动画实验室，深入浅出讲清 `ShuoTTS v3.2.0` 原理、2 步流匹配、训练与 14 系统公平评测（源码 [`docs/presentations/`](docs/presentations/README.md)） |
| [**在线试听与浏览器 Demo（HF Space）**](https://huggingface.co/spaces/greenerdalii/shuo-tts-demo) · [**ModelScope 创空间**](https://www.modelscope.cn/studios/greener/shuo-tts-demo) | `ShuoTTS v3.2.0` 纯 Rust WebAssembly SIMD128 浏览器实时合成（`1.00 MB` `.wasm`、`8.73×`、支持 10,000 字长文本）+ A/B 对比 |
| [**纯 Rust 原生运行时（`native/README.md`）**](native/README.md) | `shuotts` CLI、C ABI `libparadee_ffi`、`shuotts.py`、跨平台编译与流式 PCM |
| [**部署与运行说明**](docs/zh-CN/deployment.md) · [**文档总索引**](docs/README.md) | 英文文档：[Quickstart](docs/en/quickstart.md) / [API](docs/en/api.md) / [Deployment](docs/en/deployment.md) / [FAQ](docs/en/faq.md) |
| [**Hugging Face 模型卡**](release/README.md) · [**ModelScope 模型卡**](https://www.modelscope.cn/models/greener/shuo-tts) · [**Public-400 评测集**](release/benchmarks/README.md) | Fair v2 公平审计、逐句 JSONL、精确字节账本、哈希与历史 `v1.2 / v2.0` 600 句对照 |
| [**路线图（ROADMAP）**](ROADMAP.md) · [**变更日志（CHANGELOG）**](CHANGELOG.md) · [**研究档案**](reference/research/README.md) | 完整 S0–S3 与 `v3.2.0` 工程报告、96 对盲听记录、诚实负结果留档及 `v3.3+` 路线图 |

## 参与贡献

欢迎提交 Issue、x86/ARM/移动端性能测试、C/Swift/Kotlin 封装以及 `v3.3+` 块级流式 / 多音色 / 整数 SIMD GEMM 研究，详见 [CONTRIBUTING.zh-CN.md](CONTRIBUTING.zh-CN.md)（[English](CONTRIBUTING.md)）、[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)、[SUPPORT.md](SUPPORT.md) 与 [SECURITY.md](SECURITY.md)。

## 许可与致谢

- **`ShuoTTS v3.2.0` 纯 Rust 运行时、`shuotts_v3.2.bin` 权重及历史 `v2.0.0–v3.1.0` 发布采用 Apache-2.0（内嵌 `Vocos-24kHz` 声码器权重为 MIT）——全链路零 GPL。**
- **致谢与演进渊源**：`ShuoTTS v3.x` 双语蒸馏语料由 [Qwen3-TTS-1.7B](https://github.com/QwenLM/Qwen3-TTS)（Apache-2.0）合成，声码器采用 Hubert Siuzdak 的 [Vocos-24kHz](https://github.com/gemelo-ai/vocos)（MIT）；早期 `v1.0–v2.0`（曾用名 `Paradee-zh`）起步于 [Paradee](https://github.com/sahilmahendrakar/paradee)（Apache-2.0）与 [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh)（Apache-2.0）。完整第三方许可见 [`NOTICE`](NOTICE) 与 [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md)。

```bibtex
@software{shuotts_2026,
  title   = {ShuoTTS: Single-File Pure-Rust Bilingual (Mandarin + English) Edge TTS},
  author  = {the ShuoTTS authors},
  year    = {2026},
  version = {3.2.0},
  url     = {https://github.com/green-dalii/shuo-tts}
}
```
