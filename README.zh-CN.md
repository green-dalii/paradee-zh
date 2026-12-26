# Paradee-zh：纯 Rust 紧凑中英双语 TTS（普通话 + 英文 + 句内混读）

[![CI](https://github.com/green-dalii/paradee-zh/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/paradee-zh/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![v2.5.0 Rust: 29.9 MiB 单文件 · 0.99% 中文 CER](https://img.shields.io/badge/v2.5.0%20Rust-29.9%20MiB%20%E5%8D%95%E6%96%87%E4%BB%B6-146c43.svg)](native/README.md)
[![v2.0.0 Rust: 16.7 MiB · 76.6× 单核](https://img.shields.io/badge/v2.0.0%20Rust-16.7%20MiB%20%C2%B7%2076.6%C3%97%201T-1f6f50.svg)](native/README.md)
[![v1.2.1 ONNX: 8.46 MB int8](https://img.shields.io/badge/v1.2.1%20ONNX-8.46%20MB%20int8-2f6f4e.svg)](release/README.md)
[![Hugging Face](https://img.shields.io/badge/%F0%9F%A4%97%20model%20card-yellow)](https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual)
[![HF Space](https://img.shields.io/badge/%F0%9F%A4%97%20Space-demo-yellow)](https://huggingface.co/spaces/greenerdalii/paradee-zh-demo)

**中文** | [English](README.md) · [图解导览（中英）](https://green-dalii.github.io/paradee-zh/zh-CN/index.html) · [模型卡](release/README.md) · [纯 Rust 原生运行时（`v2.5.0` & `v2.0.0`）](native/README.md)

离线、逐字节确定、零 GPL 的端侧中英双语语音合成引擎：支持普通话、英文以及**中文句内夹杂英文词**
（`这个 PR 我下午再 review 一下`），纯 CPU 运行，不换音色、不丢词。

同一仓库并行交付三条生产级路线：

- **`v2.5.0` 旗舰单文件纯 Rust（`P8M2`，本地/端侧首选）**：**单个 `29.94 MiB` 自包含 `paradee_v25.p8m`**
  （含 CLI 全栈仅 **`31.6 MiB`**）——**零 Python、零 ONNX Runtime、零 `jieba`、零 `pypinyin`、零 `spaCy`、零 `espeak-ng`、零 GPL**。
  由强教师 **Qwen3-TTS-1.7B**（`V7c` 统一双语棚录音色）蒸馏，三合一内嵌 **大陆普通话神经前端 `g2pO`**（`1.99M` INT8）+
  **4 步 `S3-v2 Harmonic-Sharp` 流匹配 DiT**（`12.48M` INT8）+ 官方 MIT **`Vocos-24kHz`**（`13.53M` INT8）。
  Public-400 全量评测中普通话 CER 首次跌破 1%（**总计 `0.99%` / 核心正文 `0.98%`**，超越 Kokoro-82M 的 `1.13%`），
  英文 WER **`0.78%`**、混读 CER **`2.71%`**、混读英文词召回 **`0.921`**，单核 CPU **`39.5×` 实时**（单句 `63.8 MB` RSS / `31.6 MB` footprint，加载 `11.6 ms`）。
- **`v2.0.0` 超轻 8M 纯 Rust（`P8M1`，极致体积与吞吐）**：**全栈仅 16.7 MiB**
  （`8.14 MB` `.p8m` + `7.83 MB` mmap `paradee_g2p.bin` + CLI），单核 **76.6×**（Accelerate）/ **50.4×**（纯 Rust），
  冷启首包 **37.7 ms**，单句 RSS **55.6 MB**，零 GPL。同一二进制自动识别 `P8M2` 与 `P8M1`。
- **`v1.2.1` int8 ONNX（`8.46 MB`，浏览器 / 既有 Python 兼容）**：单个 `paradee_int8.onnx`（`7.885M` 参数），
  单核 **35–37×** / 双核 **47–55×**，支持浏览器侧 ONNX Runtime Web 免安装运行。

| 项 | **`v2.5.0` 单文件纯 Rust（`P8M2`）** | `v2.0.0` 超轻 8M 纯 Rust（`P8M1`） | `v1.2.1` int8 ONNX（`paradee_zh.py`） |
|---|---|---|---|
| 架构 | `g2pO` + `S3-v2 Harmonic-Sharp` 4 步 DiT + MIT `Vocos-24kHz`（`28.0M` INT8） | Paradee-8M（`7.885M` INT8）+ `PG2P` mmap | Paradee-8M（`7.885M` INT8）+ Python G2P |
| 全栈磁盘体积 | **31.6 MiB**（**单文件 `29.9 MiB`**，零 `--g2p` / `jieba`） | **16.7 MiB**（权重 + 词库 + CLI，零 Python/ORT） | 374.7 MiB 全新 `pip install`（运行时 138.8 MiB） |
| 冷加载 / 首包 | **11.6–24.2 ms** `mmap` 加载 | **15.4 ms** 加载（热启 5.8 ms）· **37.7 ms** 冷启首包 | 260 ms ORT 加载 + 约 2.4 s 首次调用 |
| 速度（M1 Pro，CPU） | **39.5×**（1 核 Accelerate）· **12.4×**（1 核纯 Rust） | **76.6×**（1 核 Accelerate）· **50.4×**（1 核纯 Rust） | 35–37×（1 核）· 47–55×（2 核） |
| 峰值内存（RSS） | **63.8 MB** 单句（`31.6 MB` footprint）· **147 MB** 400 句批 | **55.6 MB** 单句 · **98 MB** 400 句批 | 567 MB（纯中文）· 1,570 MB（双语批） |
| Public-400 准确率 | **`zh` 0.99%**（核心 `0.98%`）· **`en` 0.78%** · **`cs` 2.71%**（召回 `0.921`） | `zh` 1.64% · `en` 0.16% · `cs` 3.36%（召回 `0.899`） | `zh` 1.36% · `en` 0.16% · `cs` 3.70%（召回 `0.877`） |
| 音色 | `V7c_SelfBoot_L`（中英统一棚录单音色） | `zf_023`（中+混）与 `af_heart`（英） | `zf_023`（中+混）与 `af_heart`（英） |
| 许可 | **Apache-2.0 + MIT (Vocos)，零 GPL** | **Apache-2.0，零 GPL** | Apache-2.0（`espeak-ng` wheel 为 GPL-3.0） |

![Paradee-zh v2.0.0 纯 Rust 原生 vs v1.2.1 Python + ONNX 核心对比](release/figures/fig_v2_overview.png)

**想先听效果：** <https://green-dalii.github.io/paradee-zh/> 是一份七章图解导览（中英双语），
按"数据 → 结构 → 训练 → 指标 → 局限"的顺序把模型讲出来，每章都能直接试听；纯静态页面，离线可读。

## 目录

- [这是什么](#这是什么)
- [快速上手](#快速上手)
- [在浏览器里试用](#在浏览器里试用)
- [评测](#评测)
- [上游 Paradee](#上游-paradee)
- [权重与发布包](#权重与发布包)
- [项目状态](#项目状态)
- [文档](#文档)
- [仓库结构](#仓库结构)
- [参与贡献](#参与贡献)
- [许可与引用](#许可与引用)

## 这是什么

**它是什么：** 一个为端侧/边缘/嵌入式场景打造的小而快、且结果确定的双语 TTS——纯 CPU 运行，
在 **`v2.0.0` 纯 Rust 原生运行时**下实现 **全栈 16.7 MiB、单句 55.6 MB RSS、单核 76.6× 实时、零 Python / 零 ONNX Runtime / 零 GPL**，
把句内中英混读当作**一等公民**而不是兜底路径。

**它不是什么：**

- **不是端到端模型。** 文本要先过真正的 G2P 前端。在 **`v2.0.0`（纯 Rust）**里，中英双语前端已打包为一个 `7.83 MB` mmap `paradee_g2p.bin`（零 Python / 零 spaCy / 零 espeak-ng / 零 GPL，单句峰值仅 `55.6 MB`）；在既有 `v1.2.1` Python/ONNX 运行时里，`pypinyin + jieba + misaki` 仍占 `567–1,570 MB` 内存。
- **不是音色克隆模型。** 只有两个固定音色，没有零样本说话人，没有对话能力。
- **不比它的教师更好听。** 纯蒸馏学生不可能超过教师分布：在留出集上，普通话 **UTMOS22 仪器读数比教师低 0.38**
  （3.57 vs 3.95；注意 UTMOS22 仅为相对完整性信号，在真人普通话录音上会反向，见
  [仪器标定](reference/research/instrument-calibration-2026-12.md)）。
- **没有经过真人听测验证。** 项目不做 MOS 听测——这是刻意的边界，写在
  [模型卡](release/README.md#bias-risks-and-limitations) 与 [FAQ](docs/en/faq.md#is-there-a-human-mos) 里。

## 快速上手

### 方式 A — `v2.5.0` 与 `v2.0.0` 纯 Rust 原生运行时（零 Python / 零 ORT / 零 GPL）

一次构建独立 CLI 与 C 动态库（`paradee_v25.p8m` 导出、C 头文件 `include/paradee.h` 及零依赖 `scripts/paradee_native.py` 详见 [`native/README.md`](native/README.md)）：

```bash
cargo build --manifest-path native/Cargo.toml --release

# v2.5.0 旗舰版：单个自包含文件（29.94 MiB，无需 --g2p！）
./native/target/release/paradee-cli \
  --model paradee_v25.p8m --voice zh \
  --text "你得做个称职的母亲，帮我 check 一下 latency！" \
  --out out_v25.wav

# v2.0.0 超轻 8M 版（全栈 16.7 MiB，单核 76.6×）
./native/target/release/paradee-cli \
  --model paradee_v12.p8m --g2p paradee_g2p.bin \
  --voice zh --b1 --tolerant \
  --text "这个 PR 我下午再 review 一下，订单金额 12,500 元。" \
  --out out_v20.wav

# 零依赖 Python（仅用标准库 ctypes，裸 /usr/bin/python3 直接跑）：
#   from paradee_native import ParadeeNative
#   with ParadeeNative("paradee_v25.p8m") as tts:
#       tts.to_wav("帮我 check 一下 latency。", "out.wav")
```

### 方式 B — `v1.2.1` Python + ONNX Runtime

**环境要求：** Python 3.11 以上（onnxruntime 1.30 没有 cp310 轮子）、任意 x86-64 或 arm64 CPU，
不需要 GPU。英文前端会装 `espeakng-loader`（自带 espeak-ng 动态库），因此不用另装系统包。

```bash
git clone https://github.com/green-dalii/paradee-zh && cd paradee-zh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[zh,en]"                  # onnxruntime + numpy + misaki[zh,en] + spacy
python -m spacy download en_core_web_sm    # 仅英文需要；pip 装不了 spaCy 模型
```

权重不入库（见[权重与发布包](#权重与发布包)）。下载发布包里那三个文件，让代码指向它们：

```bash
mkdir -p models/paradee_zh_en_v1.2.1
gh release download v1.2.1 -R green-dalii/paradee-zh --pattern '*' --dir models/paradee_zh_en_v1.2.1
```

```python
import wave
import numpy as np
from paradee_zh import ParadeeZhEn

tts = ParadeeZhEn("models/paradee_zh_en_v1.2.1/paradee_int8.onnx",
                  "models/paradee_zh_en_v1.2.1/config.json", threads=2)

wav = tts("今天天气很好，我们一起去公园散步吧。", voice="zh")     # 普通话，24 kHz float32
wav = tts("这个 PR 我下午再 review 一下。", voice="zh")           # 句内中英混读，同一个音色

with wave.open("out.wav", "wb") as f:
    f.setnchannels(1); f.setsampwidth(2); f.setframerate(24000)
    f.writeframes((np.clip(wav, -1, 1) * 32767).astype("<i2").tobytes())
```

第一次调用约 2.4 s（前端加载 + 计算图预热），之后单线程 5 秒句子约 140 ms。若已有音素串，
`tts.synth_phonemes(ps)` 只需要 `onnxruntime` 和 `numpy`——见 [API 参考](docs/en/api.md)。
依赖明细、内存分解与错误对照表见 [docs/en/deployment.md](docs/en/deployment.md)（中文：
[docs/zh-CN/deployment.md](docs/zh-CN/deployment.md)）。

## 在浏览器里试用

同一个 int8 模型可以直接在访客的浏览器里跑（onnxruntime-web / WebAssembly，链路里没有服务器）——
<https://green-dalii.github.io/paradee-zh/> 就是这么做的；另有一份托管版
<https://huggingface.co/spaces/greenerdalii/paradee-zh-demo>（静态 Space，开了跨源隔离，
所以 wasm 运行时可多线程）。计算图 8.46 MB、浏览器词典约 29 MB，两者都不入库；从干净 clone 开始四步：

```bash
mkdir -p models/paradee_zh_en_v1.2.1
gh release download v1.2.1 -R green-dalii/paradee-zh --pattern '*' --dir models/paradee_zh_en_v1.2.1
python scripts/browser_g2p/build_data.py && python scripts/browser_g2p/build_en_data.py  # 约 29 MB，不入库
python scripts/build_web_demo.py && python3 -m http.server -d out/demo 8000
# 加 --gzip 会额外产出 .gz 副本，给不做传输压缩的静态托管用（见 demo/README.md）
# 打开 http://127.0.0.1:8000/       （必须走 HTTP，不能用 file://）
```

预置句刻意使用**已经算好音素的文本**。用户自己输入的文字会走两套 JavaScript G2P 移植：中文那套
与 Python 音素串**逐字符一致**（16,589 句上验证过）；英文那套是**实测近似**，语料上字符准确率
**99.5 %**——因为 spaCy 的神经分词器/词性标注器没有 JS 等价物（[评估](reference/research/browser-g2p-port.md)）。
词典按需加载：中文 gzip 6.43 MB、英文 gzip 2.58 MB。细节见 [demo/README.md](demo/README.md)。

## 评测

留出集：600 句（普通话 / 英文 / 混读各 200 句），由教师合成，训练中从未见过。两条臂用同一套仪器；
CER / WER 越低越好。

| 指标 | 学生 | 教师（Kokoro-82M-v1.1-zh） |
|---|---|---|
| 普通话 CER（Paraformer-zh）↓ | **8.49 %** | 8.84 % |
| 英文 WER（Whisper large-v3）↓ | **3.31 %** | 3.45 % |
| 混读 CER（Whisper）↓ | **3.79 %** | 5.75 % |
| 混读英文词召回 ↑ | **0.8467** | 0.7983 |
| UTMOS22 zh ↑ | 3.57 | 3.95 |
| UTMOS22 en ↑ | 4.38 | 4.52 |
| 与教师的说话人相似度（CAM++）↑ | 0.9445 | — |

![与教师的质量对比](release/figures/fig_heldout_vs_teacher.png)

*看图重点。* 左图：可懂度一项没让步——普通话 CER 与英文 WER 与教师同级，混读 CER **好 1.96 pp**
（5.75 → 3.79）。右图：在 UTMOS22 仪器读数上，**普通话比教师低 0.38**（3.57 vs 3.95）、英文低 0.14；
写出来而不是藏起来，同时须知 UTMOS22 在普通话上不是经标定的真人 MOS
（见 [仪器标定](reference/research/instrument-calibration-2026-12.md)）。

**固定公开集上的横向表**——**`v2.0.0` 纯 Rust 原生**与 **`v1.2.1` int8 ONNX** 对标 Kokoro-82M、Piper、MeloTTS、PrimeTTS，同机、同 400 句（200 zh / 100 en / 100 cs）、同仪器——见 [release/benchmarks](release/benchmarks/README.md)（[完整总表](release/benchmarks/BENCHMARKS.md)）：

| 系统 | 全栈体积 | 峰值内存 | 冷加载 | 速度（M1 Pro） | zh CER ↓ | en WER ↓ | cs CER ↓ | cs 英文召回 ↑ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`v2.5.0` 单文件纯 Rust（`v25_native`）** | **31.6 MiB**（单文件 `29.9 MiB`） | **147 MB**（单句 63.8 MB） | **11.6 ms** | **39.5×（1 核 Acc）/ 12.4×（纯 Rust）** | **0.99 %**（核心 `0.98 %`） | **0.78 %** | **2.71 %** | **0.921** |
| **`v2.0.0` 纯 Rust（`v2_native`）** | **16.7 MiB** | **98 MB**（单句 55.6 MB） | **15.4 ms** | **76.6×（1 核 Acc）/ 50.4×（1 核纯 Rust）** | 1.64 % | **0.16 %** | 3.36 % | 0.899 |
| `v1.2.1` int8 ONNX（`ours`） | 374.7 MiB | 1,570 MB（纯中 567 MB） | 260 ms | 47.0×（2 核 ORT） | **1.36 %** | **0.16 %** | 3.70 % | 0.877 |
| Kokoro-82M（教师，fp32） | 1,424.2 MiB | 4,120 MB | 3.18 s | 8.5× | 2.34 % | 0.08 % | 4.40 % | 0.864 |
| Piper（VITS fp32） | 268.9 MiB | 768 MB | 0.39 s | 39.0× | 10.35 % | 0.23 % | n/a | n/a |
| MeloTTS（VITS + BERT） | 3,814.5 MiB | 5,166 MB | 2.99 s | 5.3× | 6.24 % | 0.85 % | 13.05 % | 0.633 |
| PrimeTTS v2.1（16 kHz） | 1,595.6 MiB | 1,988 MB | 3.97 s | 17.2× | 8.88 % | 3.81 % | 10.73 % | 0.724 |

读总表要连带读拆分：**`v2.5.0`（`P8M2`）在普通中文散文正文上首次跌破 1%**（核心正文 CER **`0.98 %`**，超越 Kokoro-82M 的 **`1.13 %`** 与 `v1.2.1` `1.58 %` / `v2.0.0` `1.91 %`），并在**句内中英混读**上拿下全表第一（**CER `2.71 %`**、**英文词召回 `0.921`**），单一统一音色英文 WER 仅 **`0.78 %`**。模型质量与前端能力分开报，正是为了透明。

![全栈体积与普通话准确率](release/figures/fig_horizontal.png)

*看图重点。* 左下角是"更好"的方向：**全栈安装体积**（权重 + 运行时 + 前端）更小、错误更少。**`v2.5.0`（单文件纯 Rust `P8M2`，全栈 31.6 MiB，单核 39.5×）** 拿下最低普通话与混读错误率；**`v2.0.0`（纯 Rust，16.7 MiB，单核 76.6×）** 守住极左极限体积与单核速度。数字来自固定 400 句公开集，**不是**上面的留出 600 句。

UTMOS 只作完整性参考：在本栈上它**随静音时长单调**（r = +0.977）且在真人普通话上反向，不能用来给系统排序。见 [仪器标定](reference/research/instrument-calibration-2026-12.md)。

## 上游 Paradee

**架构不是我们的。** 这是 [Paradee](https://github.com/sahilmahendrakar/paradee) 的下游衍生——
[*Paradee: Distilling Kokoro-82M into an 8M-Parameter Single-Voice Text-to-Speech Model*](https://arxiv.org/abs/2610.06817)，
[模型](https://huggingface.co/sahilmahendrakar/Paradee-8M-v1.3)，Apache-2.0。原样继承的部分：两半式切分
（文本端预测时长 / F0 / 能量 / 音素特征，解码器把特征变成音频）、约 8M 的参数预算、教师合成语料的
蒸馏配方，以及本项目热启动所用的 v1.3 `text_side.pt` + `decoder.pt`。

**上游没有做、因此本项目补上的部分，是普通话、句内 zh↔en 混读，以及 `v2.0.0` 零依赖纯 Rust 原生运行时。**
上游 v1.3 说英语、印地语、法语、西班牙语，且一句只用一种语言；论文描述的是 v1.0（单一英文音色）。让本项目成为
16.7 MiB 独立端侧双语 TTS 的全部增量工作都在这里：普通话教师、178 槽共享词表、24,022 句 zh/en/cs 语料、B1 读音层、
三声修复、int8 ONNX 导出与 5 crate 纯 Rust 运行时（`native/`）。完整归属链见 [NOTICE](NOTICE)。

## 权重与发布包

权重不入库。**`v2.0.0` 原生产物**（`paradee_v12.p8m` + `paradee_g2p.bin` + `paradee_native.py` + `paradee.h`）与
**`v1.2.1` ONNX 产物**（`paradee_int8.onnx` + `config.json` + `paradee_zh.py`）均由 `scripts/build_hf_release.py` 构建并
全量 SHA-256 校验，发布至 [Hugging Face](https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual) 与
[GitHub Releases](https://github.com/green-dalii/paradee-zh/releases)：

```bash
python scripts/build_hf_release.py
# -> out/hf_release/paradee-zh-8m-bilingual-v2.0.0/
#    paradee_v12.p8m + paradee_g2p.bin + paradee_native.py + include/paradee.h
#    paradee_int8.onnx + config.json + paradee_zh.py + benchmarks/ + figures/ + samples/ + SHA256SUMS
```

![全栈体积对比：v2.0.0 纯 Rust vs v1.2.1 ONNX](release/figures/fig_footprint.png)

*看图重点。* 在 `v1.2.1` 里，8.1 MiB 的 ONNX 文件实际需要 **374.7 MiB** 全新 Python 安装与 **567–1,570 MB** 内存
（大头在 ONNX Runtime、pypinyin 41 万短语表、jieba 与 spaCy）。**`v2.0.0` 用 5 个纯 Rust crate 彻底替换整套栈**，
把全栈磁盘压缩 **22.4×**（至 **16.7 MiB**）、双语内存压缩 **16.1×**（单句 **55.6 MB** / 400 句批 **98 MB**），且 **零 GPL**。

## 项目状态

- **当前旗舰发布 `v2.5.0`（2026-12-26）**：单文件自包含 `29.94 MiB` `P8M2` 纯 Rust 交付（大陆神经前端 `g2pO` + 4 步 `S3-v2 Harmonic-Sharp` 流匹配 DiT + 官方 MIT `Vocos-24kHz` INT8，由 Qwen3-TTS-1.7B `V7c` 蒸馏），Public-400 普通话 CER 跌破 1%（**`0.99%` / 核心正文 `0.98%`**）、英文 WER **`0.78%`**、单核 **`39.5×`**、零外挂词典、零 GPL。下一阶段 **`v2.6`** 聚焦听感打磨（默认语速微提、消除词边界「一字一顿」初学感、增强纯英/混读英文母语感，见 [v25-strong-teacher-exploration §10](reference/research/v25-strong-teacher-exploration.md)）。
- **`v2.0.0`（2026-12-11）与 `v1.2.1`（2026-11-25）并行保留**：`v2.0.0` 提供 `16.7 MiB` / `76.6×` 单核超轻 8M 纯 Rust 运行时；`v1.2.1` 提供 `8.46 MB` int8 ONNX 用于浏览器 ORT-Web 与既有 Python 集成。冻结哈希见 [baseline/](baseline/README.md)。
- **工程记录用中文写，是刻意的：** [ROADMAP.md](ROADMAP.md)（验收门与当前进度）、
  [CHANGELOG.md](CHANGELOG.md)（按版本）、[reference/research/](reference/research/README.md)（每个数字的出处）。

## 文档

| 文档 | 语言 | 回答什么 |
|---|---|---|
| [native/README.md](native/README.md) | EN | **`v2.0.0` 纯 Rust 运行时**：编译、CLI、`.p8m`/`paradee_g2p.bin` 打包、C ABI、零依赖 Python |
| [docs/en/quickstart.md](docs/en/quickstart.md) | EN | 五分钟从 clone 到出声，以及失败模式 |
| [docs/en/api.md](docs/en/api.md) | EN | 每个方法、计算图 I/O、环境变量、确定性 |
| [docs/en/deployment.md](docs/en/deployment.md) · [中文](docs/zh-CN/deployment.md) | EN / 中文 | `v2.0.0` Rust 与 `v1.2.1` ONNX 文件、内存分解、错误对照表、契约 |
| [docs/en/faq.md](docs/en/faq.md) | EN | 体积对比（16.7 MiB Rust vs 567 MB Python）、多音字、许可、移动端、MOS |
| [release/benchmarks/README.md](release/benchmarks/README.md) | EN | 固定 400 句公开集、6 组横向表、测量契约 |
| [release/README.md](release/README.md) | EN / 中文 | HuggingFace 模型卡 |
| [docs/presentations/index.html](docs/presentations/index.html) | [中文](docs/presentations/zh-CN/index.html) / EN | 图解导览：写给第一次接触这个模型的人（7 章、离线、可交互） |
| [demo/README.md](demo/README.md) | EN | 浏览器 demo：WebAssembly、G2P 移植、`--verify` |
| [docs/README.md](docs/README.md) | EN | 全仓库文档索引 |
| [ROADMAP.md](ROADMAP.md) · [AGENTS.md](AGENTS.md) · [CHANGELOG.md](CHANGELOG.md) | 中文 | 目标与门 · 仓库规则 · 版本历史 |
| [reference/research/](reference/research/README.md) | 中文 | 每条结论的一句话摘要、关键数字与复现入口 |

## 仓库结构

```
native/              v2.0.0 纯 Rust 5-crate 原生运行时（CLI、C ABI、DSP、G2P、7 算子引擎）
scripts/             paradee_native.py（零依赖）、paradee_zh.py（ONNX）、训练/评测/导出
release/             HF 模型卡、发布图表、Public-400 横向基准与逐句结果
docs/                用户文档（EN + zh-CN）与 14 页双语图解站 presentations/
demo/                浏览器免安装演示（ORT-Web / WASM）
tests/               契约 / 文档 / G2P 金标 / 原生 Rust 一致性测试
baseline/            冻结的产物基准（SHA-256 哈希锁）
configs/             规范冻结 config 与 178 槽词表
reference/           架构方案与实证研究记录
```

## 参与贡献

欢迎 issue 与 PR。动手前先读 [CONTRIBUTING.zh-CN.md](CONTRIBUTING.zh-CN.md)（英文：
[CONTRIBUTING.md](CONTRIBUTING.md)）——它讲清了 docs-first 流程、提交前要跑的自检（链接、仓库卫生、
测试）以及发布包怎么构建。参与即表示同意 [行为准则](CODE_OF_CONDUCT.md)；提问与支持见
[SUPPORT.md](SUPPORT.md)。

## 许可与引用

代码与权重均为 **Apache-2.0**。上游归属见 [NOTICE](NOTICE)；第三方许可与 GPL 系前端依赖见
[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)。引用请用 [CITATION.cff](CITATION.cff)：

```bibtex
@misc{paradee_zh_2026,
  title  = {Paradee-zh: compact pure-Rust bilingual (Mandarin + English) TTS},
  author = {the Paradee-zh authors},
  year   = {2026},
  note   = {v2.5.0 (P8M2 single-file) / v2.0.0 (P8M1 8M) / v1.2.1 (ONNX)}
}
```
