# Paradee-zh：8M 参数中英双语 TTS（句内中英混读）

[![CI](https://github.com/green-dalii/paradee-zh/actions/workflows/ci.yml/badge.svg)](https://github.com/green-dalii/paradee-zh/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![Model: 8.46 MB int8](https://img.shields.io/badge/model-8.46%20MB%20int8-2f6f4e.svg)](release/README.md)
[![原生运行时: v2.0.0 Rust · 16.7 MiB](https://img.shields.io/badge/v2.0.0%20Rust-16.7%20MiB%20%E5%85%A8%E6%A0%88-1f6f50.svg)](native/README.md)
[![ONNX Runtime 1.30](https://img.shields.io/badge/onnxruntime-1.30.0-005ced.svg)](release/requirements.txt)
[![Hugging Face](https://img.shields.io/badge/%F0%9F%A4%97%20model%20card-yellow)](https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual)
[![HF Space](https://img.shields.io/badge/%F0%9F%A4%97%20Space-demo-yellow)](https://huggingface.co/spaces/greenerdalii/paradee-zh-demo)

**中文** | [English](README.md) · [在线试听（浏览器）](https://green-dalii.github.io/paradee-zh/) · [模型卡](release/README.md) · [v2.0.0 纯 Rust 原生运行时](native/README.md)

一个 **7.885M（8M 级）参数** 的中英双语语音合成模型：既能说普通话、说英文，也能读**中文句子里夹着
英文单词**的句子——由同一个普通话音色把英文词读出来，不换音色、不丢词。它是
[Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) 的蒸馏学生，结构沿用
[Paradee](https://github.com/sahilmahendrakar/paradee) 的两半式架构。

同一份 `v1.2` 权重同时提供两套生产级运行时：

- **`v2.0.0` 纯 Rust 原生运行时（本地 / 端侧 / 嵌入式首选）**：**全栈仅 16.7 MiB**
  （`8.14 MB` 零拷贝 `.p8m` 权重 + `7.83 MB` mmap `paradee_g2p.bin` + `1.49 MB` CLI / `1.41 MB` C ABI），
  **零 Python、零 ONNX Runtime、零 spaCy、零 espeak-ng、零 GPL**。单核速度达 **76.6× 实时**（Apple Accelerate）或
  **50.4× 实时**（100% 跨平台纯 Rust），冷加载 **15.4 ms**，冷启流式首包 **37.7 ms**，峰值内存
  **55.6 MB**（最长单句）/ **98 MB**（400 句双语批）。同时提供零依赖纯标准库 Python 封装（`scripts/paradee_native.py`）。
- **`v1.2.1` int8 ONNX 运行时（浏览器 / 既有 Python 兼容）**：单个 `8.46 MB` `paradee_int8.onnx` 文件，
  **单核 35–37× 实时**（双核 53–55×），并支持浏览器侧 ONNX Runtime Web 免安装运行。

| 项 | `v2.0.0` 纯 Rust 原生（[`native/`](native/README.md)） | `v1.2.1` int8 ONNX（`scripts/paradee_zh.py`） |
|---|---|---|
| 全栈磁盘体积 | **16.7 MiB**（权重 + 词库 + CLI，零 Python/ORT） | 374.7 MiB 全新 `pip install`（运行时 138.8 MiB） |
| 权重文件 | `paradee_v12.p8m` — 8.14 MB（7.8 MiB），64B 对齐 mmap | `paradee_int8.onnx` — 8.46 MB（8.1 MiB），opset 17 |
| 冷加载 / 首包 | **15.4 ms** 加载（热启 5.8 ms）· **37.7 ms** 冷启首包 | 260 ms ORT 加载 + 约 2.4 s 首次调用 |
| 速度（M1 Pro，CPU） | **76.6×**（1 核 Accelerate）· **50.4×**（1 核纯 Rust） | 35–37×（1 核）· 47–55×（2 核） |
| 峰值内存（RSS） | **55.6 MB**（最长单句）· **98 MB**（400 句双语批） | 567 MB（纯中文）· 1,570 MB（双语批） |
| 音频与特性 | 24 kHz 单声道，逐字节确定性；`--b1`、`--tolerant`、`--timestamps`、`--stream-pcm`、C ABI 与零依赖 Python | 24 kHz 单声道，逐字节确定性；Python API + 浏览器 ORT-Web |
| 音色 | `zf_023`（普通话 + 句内英文）与 `af_heart`（英文） | 同左 |
| 许可 | **Apache-2.0，零 GPL**（代码、G2P 词库、权重） | Apache-2.0（英文 wheel 回退含 GPL-3.0 `espeak-ng`） |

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

**它是什么：** 一个为端侧/边缘场景准备的小而快、且结果确定的 TTS——一个计算图、只用 CPU，
中英混读是**一等公民**而不是兜底路径。

**它不是什么：**

- **不是端到端模型。** 文本要先过真正的 G2P 前端（普通话用 pypinyin + jieba，英文用 misaki）——
  567 MB 内存花在这个前端上，不是花在权重上。
- **不是音色克隆模型。** 只有两个固定音色，没有零样本说话人，没有对话能力。
- **不比它的教师更好听。** 纯蒸馏学生不可能超过教师分布：在留出集上，普通话 **UTMOS22 仪器读数比教师低 0.38**
  （3.57 vs 3.95；注意 UTMOS22 仅为相对完整性信号，在真人普通话录音上会反向，见
  [仪器标定](reference/research/instrument-calibration-2026-12.md)）。
- **没有经过真人听测验证。** 项目不做 MOS 听测——这是刻意的边界，写在
  [模型卡](release/README.md#bias-risks-and-limitations) 与 [FAQ](docs/en/faq.md#is-there-a-human-mos) 里。

## 快速上手

### 方式 A — `v2.0.0` 纯 Rust 原生运行时（全栈 16.7 MiB，零 Python/ORT）

构建独立 CLI 与 C 动态库（`.p8m` / `paradee_g2p.bin` 打包命令、C 头文件 `include/paradee.h` 及零依赖 `scripts/paradee_native.py` 详见 [`native/README.md`](native/README.md)）：

```bash
cargo build --manifest-path native/Cargo.toml --release
./native/target/release/paradee-cli \
  --model paradee_v12.p8m --g2p paradee_g2p.bin \
  --voice zh --b1 --tolerant \
  --text "这个 PR 我下午再 review 一下，订单金额 12,500 元。" \
  --out out.wav
# 流式输出 24 kHz s16le PCM 到 stdout（冷启首包 37.7 ms）：加 --stream-pcm
# 零依赖 Python（仅用标准库 ctypes，裸 /usr/bin/python3 直接跑）：
#   from paradee_native import ParadeeNative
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

**固定公开集上的横向表**——本模型 vs Kokoro、Piper、MeloTTS、PrimeTTS，同机、同句、同仪器——在
[release/benchmarks](release/benchmarks/README.md)。读那张总表要连带读它的拆分：普通普通话文本上
学生其实略低于教师（正文 CER **1.58 % vs 1.13 %**），总表之所以反过来，是因为本运行时在 G2P 之前
会把数字、货币、日期、时刻规范化。模型质量与前端能力分开报，正是为了这个。

![体积与普通话准确率](release/figures/fig_horizontal.png)

*看图重点。* 左下角是"更好"的方向：体积更小、错误更少。本模型独自落在那里——**8.1 MiB、47× 实时**——
而且它是表里唯一还能读中英混读句子的系统（Piper 没有这种音色，所以整行没有混读数据）。这些数字来自
固定 400 句公开集，**不是**上面的留出 600 句。

UTMOS 只作为完整性指标：在本栈上它**随静音时长单调**（r = +0.977），不能用来给系统排序。见
[docs/en/deployment.md §5](docs/en/deployment.md)。

## 上游 Paradee

**架构不是我们的。** 这是 [Paradee](https://github.com/sahilmahendrakar/paradee) 的下游衍生——
[*Paradee: Distilling Kokoro-82M into an 8M-Parameter Single-Voice Text-to-Speech Model*](https://arxiv.org/abs/2610.06817)，
[模型](https://huggingface.co/sahilmahendrakar/Paradee-8M-v1.3)，Apache-2.0。原样继承的部分：两半式切分
（文本端预测时长 / F0 / 能量 / 音素特征，解码器把特征变成音频）、约 8M 的参数预算、教师合成语料的
蒸馏配方，以及本项目热启动所用的 v1.3 `text_side.pt` + `decoder.pt`。

**上游没有做、因此本项目补上的部分，是普通话与句内 zh↔en 混读。** 上游 v1.3 说英语、印地语、法语、
西班牙语，且一句只用一种语言；论文描述的是 v1.0（单一英文音色）。让这个模型"能混读"的一切都是我们的
工作：普通话教师、178 槽共享词表、24,022 句 zh/en/cs 语料、三声修复、int8 导出与运行时。结构与蒸馏
方法来自他们。完整归属链见 [NOTICE](NOTICE)。

## 权重与发布包

权重不入库。HuggingFace 风格的发布目录是**构建出来的，不是手工拷的**：

```bash
python scripts/build_hf_release.py
# -> out/hf_release/paradee-zh-8m-bilingual-v1.2.1/
#    onnx + config + tokens.txt + runtime + license + samples + SHA256SUMS
python self_check.py --dir out/hf_release/paradee-zh-8m-bilingual-v1.2.1
```

构建过程会强制体积门（≤ 9 MB）、冻结 config 的哈希与样例音频哈希，然后跑一遍与用户下载后相同的
自检。已发布的模型卡是 [release/README.md](release/README.md)；已发布的仓库只提供 int8 计算图。

![安装到底要花多少体积](release/figures/fig_footprint.png)

*看图重点。* 8.1 MiB 的计算图**不等于** 8.1 MiB 的部署：真正的大头是文本前端（pypinyin 多音字表 +
jieba）。如果目标设备付不起这笔开销，用 `synth_phonemes()` 直接喂音素，运行时就可以退化成
`onnxruntime` + `numpy`。

## 项目状态

当前发布 **`v1.2.1`**（2026-11-25）：权重与 `v1.2` 逐字节相同，只改运行时（惰性英文前端、接缝裁剪、
可选容错输入）。

- **质量线已关闭。** 最后一次质量改进是 `v1.2`（三声误判 17.90 % → 5.79 %）；之后的改动实测幅度都在
  可听阈值附近或以下，预算转向工程面。学生无法超过教师，差距就写在上面。
- **稳定契约：** 计算图输入输出、`config.json`、两个音色、运行时 API、重复调用逐字节相同。冻结哈希在
  [baseline/](baseline/README.md)。
- **工程记录用中文写，是刻意的：** [ROADMAP.md](ROADMAP.md)（验收门与当前进度）、
  [CHANGELOG.md](CHANGELOG.md)（按版本）、[reference/research/](reference/research/README.md)（每个数字的出处）。

## 文档

| 文档 | 语言 | 回答什么 |
|---|---|---|
| [docs/en/quickstart.md](docs/en/quickstart.md) | EN | 五分钟从 clone 到出声，以及失败模式 |
| [docs/en/api.md](docs/en/api.md) | EN | 每个方法、计算图 I/O、环境变量、确定性 |
| [docs/en/deployment.md](docs/en/deployment.md) · [中文](docs/zh-CN/deployment.md) | EN / 中文 | 依赖、内存分解、错误对照表、契约 |
| [docs/en/faq.md](docs/en/faq.md) | EN | 为什么 8 MB 却要 567 MB 内存、多音字、许可、Android、MOS |
| [release/benchmarks/README.md](release/benchmarks/README.md) | EN | 固定公开集、横向表、测量契约 |
| [release/README.md](release/README.md) | EN / 中文 | HuggingFace 模型卡 |
| [docs/presentations/index.html](docs/presentations/index.html) | [中文](docs/presentations/zh-CN/index.html) / EN | 图解导览：写给第一次接触这个模型的人（7 章、离线、可交互） |
| [demo/README.md](demo/README.md) | EN | 浏览器 demo：WebAssembly、G2P 移植、`--verify` |
| [docs/README.md](docs/README.md) | EN | 全仓库文档索引 |
| [ROADMAP.md](ROADMAP.md) · [AGENTS.md](AGENTS.md) · [CHANGELOG.md](CHANGELOG.md) | 中文 | 目标与门 · 仓库规则 · 版本历史 |
| [reference/research/](reference/research/README.md) | 中文 | 每条结论的一句话摘要、关键数字与复现入口 |

## 仓库结构

```
paradee_zh.py        运行时（单文件，只依赖 onnxruntime）      release/   模型卡与发布源
scripts/             训练、评测、导出、发布                    docs/en/   英文用户文档
tests/               契约 / 运行时 / G2P 金句测试              demo/      浏览器 demo
baseline/            冻结的产物基准（哈希锁）                  reference/ 研究与证据
docs/presentations/  图解导览（中英双语）                      configs/   冻结 config 与词表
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
  title  = {Paradee-zh: an 8M bilingual (Mandarin + English) TTS distilled from Kokoro-82M-v1.1-zh},
  author = {the Paradee-zh authors},
  year   = {2026},
  note   = {Model v1.2.1}
}
```
