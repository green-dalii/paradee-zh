# Unsloth 能否用于 Kokoro-82M → 8M 中英双语 TTS 蒸馏？

> 调查日期：2026-11-13 · 目标机器：Apple Silicon **M1 Pro / 32 GB / macOS 27.0.1 / MPS backend / 无 CUDA**
> 结论一句话：**不能用于训练/蒸馏这个 student；但本机确实装了 Unsloth Studio，且它的 MLX 路线能合法承担"训练语料生成用的小 LLM 微调"这一局部辅助任务。**

---

## 0. TL;DR 判定表

| 问题 | 判定 | 依据强度 |
|---|---|---|
| (a) Unsloth 能 train/distill Kokoro-style student（ALBERT encoder + LSTM prosody + iSTFTNet decoder，~8M）？ | **不能** | 强（源码 + 依赖 marker + 官方文档 + 本机实测报错） |
| (b) 正确 toolchain？ | **plain PyTorch + MPS**（论文本身即如此）；ONNX + int8 用量化工具链；**不需要 MLX** | 强 |
| (c) Unsloth 有任何合法辅助角色？ | **有 1 个**：用 Unsloth Studio 的 MLX LoRA 微调小 LLM，批量生成中英 code-switch 训练句子。**Whisper 微调在本机不可行** | 中—强 |
| Unsloth 提供 ONNX export / int8 量化？ | **不提供**。它只做 GGUF / NVFP4 / FP8 / LoRA safetensors | 强 |

---

## 1. 本机现状实测（不是推测，是跑出来的）

### 1.1 已安装：Unsloth Studio 2026.11.4（darwin-arm64）

`pip3 list` / `brew list` / conda env 全都没有 `unsloth`，但**它装在 Unsloth 自管的独立 venv 里**，这个 venv 不在任何标准位置，所以常规检查会漏掉它：

```
~/.unsloth/studio/unsloth_studio/          # venv prefix (python 3.13.14)
~/.unsloth/studio/unsloth_studio/bin/python
~/.local/bin/unsloth -> ~/.unsloth/studio/unsloth_studio/bin/unsloth
~/.unsloth/studio/unsloth_studio/unsloth_install_manifest.json
```

manifest 关键字段：

```json
{ "package": "unsloth", "package_version": "2026.11.4",
  "platform": "darwin-arm64", "python": "3.13.14", "no_torch": false,
  "mlx_health": { "ok": true, "mlx_lm": "0.32.2", "mlx_vlm": "0.7.12",
    "pins": ["mlx==0.32.4","mlx-metal==0.32.4",
             "mlx-lm>=0.31.3,<=0.32.2","mlx-vlm>=0.4.4,<=0.7.12"] } }
```

该 venv 内实际存在的关键包（`site-packages` 目录实测）：

| 包 | 版本 | 备注 |
|---|---|---|
| `unsloth` | **2026.11.4** | 纯 Python，`py3-none-any` |
| `unsloth_zoo` | 2026.11.4 | |
| `torch` | **2.10.0** | `mps built=True, mps available=True, cuda available=False` |
| `torchao` | 0.16.0 | |
| `bitsandbytes` | 已装 | |
| `mlx` / `mlx-metal` | **0.32.4** | Apple GPU backend |
| `mlx_lm` / `mlx_vlm` | 0.32.2 / 0.7.12 | |
| `mlx_audio` | **0.6.3** | ⚠️ 含 Kokoro 的 MLX 实现（见 §6） |
| `transformers` | 5.5.0 | |
| `triton` | **缺失** | ← 关键 |
| `xformers` | **缺失** | ← 关键 |

### 1.2 conda env 逐个查过，均无 unsloth

```
base    : (无 unsloth / mlx / torch / transformers)
ai      : mlx 0.31.0, mlx-audio 0.3.1, mlx-lm 0.30.5, mlx-whisper 0.1.0,
          torch 2.8.0, transformers 5.0.0rc3        ← 无 unsloth
whisper : mlx 0.21.1, mlx-lm 0.15.2, mlx-whisper 0.4.1, peft 0.11.1,
          torch 2.3.1, transformers 4.41.2          ← 无 unsloth
```

`find ~/miniconda3 -name "unsloth*" -path "*site-packages*"` → **空**。brew 里也没有 `unsloth`（macOS 上是 cask，非 formula）。

### 1.3 三个决定性实测

**实测 A：`import unsloth` 在本机成功**

```
$ ~/.unsloth/studio/unsloth_studio/bin/python -c "import unsloth; print(unsloth.__version__)"
unsloth import OK 2026.11.4
```

**实测 B：Apple Silicon 上 `FastLanguageModel` 被路由到 mlx-lm，而不是 PyTorch**

```
>>> from unsloth import FastLanguageModel
>>> FastLanguageModel.from_pretrained("hf-internal-testing/tiny-random-LlamaForCausalLM", ...)
Unsloth: Loading hf-internal-testing/tiny-random-LlamaForCausalLM via mlx-lm...   ← 关键
```

**实测 C：连 transformers 原生支持的 TTS 架构（VITS）都加载不了**

```
>>> from unsloth import FastModel
>>> FastModel.from_pretrained("facebook/mms-tts-eng", load_in_4bit=False, full_finetuning=False)
Unsloth: Loading facebook/mms-tts-eng via mlx-lm...
ValueError: Model type vits not supported.
```

这三条把整件事钉死了：**本机的 Unsloth 是一条 MLX/LLM 通路**，torch/LoRA/Triton 那条通路在 macOS 上不可达。

---

## 2. Unsloth 的真实能力矩阵（2026-11 版本）

### 2.1 模型家族：LLM / VLM / diffusion / embedding / decision，以及"LLM-backbone 的 TTS"

`unsloth/models/` 下存在的架构实现（源码目录实测）：

```
llama.py  llama4.py  qwen2.py  qwen3.py  qwen3_moe.py  gemma.py  gemma2.py
mistral.py  granite.py  cohere.py  falcon_h1.py  glm4_moe.py  longcat_lsa.py
diffusion*.py（一整套）  vision.py  sentence_transformer.py
```

`unsloth/registry/` 只有 `_llama / _gemma / _mistral / _phi / _qwen / _deepseek`。

**全包 grep `styletts|kokoro|vits|istftnet|hifigan` → 零命中。** Unsloth 代码库里根本不存在声学模型/声码器这一层概念。

### 2.2 TTS 支持的真实边界（官方文档原文）

Unsloth 2026 确实宣称支持 TTS 微调，README 写 "Train LLMs, diffusion, decision, **TTS**, and embedding models"，TTS 指南也写：

> "you can fine-tune **any** TTS model (`transformers` compatible) 1.5x faster with 50% less memory than other implementations with **Flash Attention 2**."
> "⭐ **Unsloth supports any `transformers` compatible TTS model.**"
> "For unsupported models, you'll only be able to save the LoRA adapter safetensors."

但列出的示例模型是：**Sesame-CSM (1B)**、**Orpheus-TTS (3B)**、**Whisper Large V3 (STT)**。文档自述 Orpheus 是 "**a Llama-based speech model**"、"its architecture makes it one of the easiest TTS models to utilize and train as it can be exported via llama.cpp"、"Orpheus will output **audio tokens** directly, which can be decoded to a waveform"。

也就是说，Unsloth 的 "TTS" = **audio-token 自回归 LLM**（Llama/Qwen backbone + 离散 codec token）。它的优化对象是 causal LM 的 attention + cross-entropy。

**Kokoro-82M / StyleTTS2 完全不属于这一类**：
- ALBERT phoneme encoder（小 transformer，但**不是** causal LM）
- prosody predictor **LSTM**（Unsloth 无 LSTM kernel）
- **iSTFTNet / HiFi-GAN decoder**（conv + Snake 激活 + 谐波激励 + STFT，纯声码器）
- 损失是 log-mel L1 + 多分辨率 STFT + adversarial GAN，**不是** token cross-entropy

### 2.3 `FastModel` 能接受任意 `nn.Module` 吗？——不能

`FastModel` 继承 `FastBaseModel`，`FastBaseModel.from_pretrained` 走的是 `transformers` 的 `AutoModelForCausalLM / AutoModelForSeq2SeqLM / AutoModelForVision2Seq` 解析链（`unsloth/models/loader.py`）。源码里对 `PreTrainedModel` 有硬性 isinstance 检查：

```python
# unsloth/models/loader.py:290-294
from transformers import PreTrainedModel
...
if not isinstance(module, PreTrainedModel):
```

它支持的是 **encoder-decoder 家族（T5/BART/Marian）** 这类 *transformers 原生*结构，而不是"任意 nn.Module"。

更关键：**Kokoro 连 transformers 原生类都没有**。本机 transformers 5.5.0 的 `models/` 里有 `vits / bark / dia / musicgen`，但 **没有 `kokoro`、没有 `styletts`** —— Kokoro-82M 必须 `trust_remote_code` 加载它自己 repo 里的建模代码。自写 `nn.Module` + custom remote code 是 Unsloth 的支持盲区。

> 官方文档 Q&A 原话（我直接查询了 docs 的 ask 接口）：
> "the docs don't specifically cover Kokoro-82M, StyleTTS2, or training an arbitrary custom `nn.Module`. They also don't describe distilling a TTS model into an 8M student. ... **the requested Kokoro-to-8M distillation workflow on Apple Silicon isn't confirmed by the available docs**."

---

## 3. 平台支持：CUDA 必须吗？macOS/MPS/MLX 到底怎样？

这里有**一个必须讲清的二分法**，这是大多数人（和大多数博客）搞错的地方：

### 3.1 Unsloth Core（`pip install unsloth` + `FastLanguageModel`，即含 Triton kernel 的那条通路）

官方 Requirements 页原文：

> **"Operating System**: Works on **Linux** and **Windows**"
> "Unsloth works on AMD and Intel GPUs (follow our specific guides). **Apple/Silicon/MLX is in the works**"
> "Your device should have `xformers`, `torch`, `BitsAndBytes` and **`triton`** support."

→ **Unsloth Core 至今不支持 Apple Silicon。** "in the works" = 尚未交付。TTS 微调指南、Flash Attention 2、Triton kernel 全部属于这条通路。

PyPI 元数据与此完全一致（`unsloth` 2026.11.4 → 2026-11-13 抓取）：

- `unsloth-2026.11.4-py3-none-any.whl`（纯 Python，**没有** macOS arm64 专属 wheel，也不需要）
- classifiers: `Environment :: GPU`, `Environment :: GPU :: NVIDIA CUDA`
- `triton>=3.0.0; "linux" in sys_platform` → **macOS 上根本不装 triton**
- `xformers>=0.0.27.post2; ("linux" in sys_platform or sys_platform == "win32") and platform_machine in ("AMD64","x86_64")` → macOS 上不装

**最硬的证据来自 `unsloth_zoo` 的 dependency marker**（决定 macOS 上到底装什么）：

```
torch>=2.4.0;            sys_platform != "darwin" or platform_machine != "arm64"
torchao>=0.13.0;         sys_platform != "darwin" or platform_machine != "arm64"
accelerate>=0.34.1;      sys_platform != "darwin" or platform_machine != "arm64"
trl>=0.18.2,<=1.15.0;    sys_platform != "darwin" or platform_machine != "arm64"
peft>=0.18.0;            sys_platform != "darwin" or platform_machine != "arm64"
cut_cross_entropy;       sys_platform != "darwin" or platform_machine != "arm64"
einops;                  sys_platform != "darwin" or platform_machine != "arm64"

mlx==0.32.4;             sys_platform == "darwin" and platform_machine == "arm64"
mlx-lm>=0.31.3,<=0.32.2; sys_platform == "darwin" and platform_machine == "arm64"
mlx-vlm>=0.4.4,<=0.7.12; sys_platform == "darwin" and platform_machine == "arm64"
```

**在 darwin+arm64 上，`peft` / `trl` / `accelerate` / `torchao` / `cut_cross_entropy` 全部被排除，改装 `mlx` / `mlx-lm` / `mlx-vlm`。** 这意味着 Apple Silicon 上**没有** PyTorch 训练栈，没有 PEFT LoRA，没有 TRL Trainer —— 只有 MLX。

（本机能 `import unsloth` 是因为 Studio 的 venv 硬塞了 torch 2.10 / torchao / bitsandbytes 给别的功能用；`mlx-lm` 才是训练路由。）

### 3.2 Unsloth Studio / Desktop（GUI app，走 MLX）

官方 Requirements：

> "**Mac:** Training, MLX and GGUF inference are **ALL supported**."
> "Unsloth Studio works on MacOS device with full support for training, MLX and GGUF inference."
> "Unsloth Studio Training currently works on NVIDIA, AMD, **MLX**, Intel devices."

官方文档 Q&A 确认：

> "**CUDA is not required for Unsloth's Mac/MLX training route.**"
> "The available documentation does **not** establish PyTorch **MPS** support for Unsloth training. It also doesn't confirm that Unsloth's Triton kernels, LoRA workflow, or Unsloth gradient checkpointing run on macOS MPS."

**即：macOS 上 Unsloth 用 MLX，不用 MPS。** 你在 M1 Pro 上跑的 `import unsloth` → 后台是 `mlx_lm`，与 `torch.backends.mps` 毫无关系。

### 3.3 时间线（MLX/Mac 不是新东西，但一直是 LLM 专用）

从 changelog 可考的演进：

- 早期：macOS 安装需 CMake/Homebrew（后来提供 prebuilt llama.cpp）
- `unsloth>=2026.7.1` 系列：加入 "MLX, safetensors, tool calling"；"macOS installs no longer require CMake or Homebrew"
- 后续版本："MLX training updates"、"Updated MLX support and **Mac LoRA exports to PEFT or GGUF**"、"Apple Silicon Improvements including batched serving, structured outputs, and **TurboQuant KV cache**"、"**Speculative decoding on Mac** for up to 2.8x faster MLX replies"、"Claude Code + Codex on MLX"
- llama.cpp prebuilt 覆盖 "Apple Silicon (M1-M4) - Mac OS 14 / 15 / 26 (Tahoe)"

→ 三年下来 Mac 支持一路加强，但**每一处都发生在 LLM/GGUF/MLX 语境**，从未出现声学模型/声码器训练。

---

## 4. Unsloth 到底优化什么？为什么一点都不可迁移到 8M conv/LSTM TTS？

Unsloth 的加速来源（全部绑定 CUDA + causal LM）：

| 优化 | 机制 | 对 Kokoro/8M student 是否可迁移 |
|---|---|---|
| **Custom Triton kernels** (RoPE / RMSNorm / SwiGLU / cross-entropy / attention) | 手写 Triton，融合 forward+backward，减少 HBM 往返 | ❌ 本机无 triton；student 里没有 RoPE/RMSNorm/SwiGLU/causal attention |
| **Fused cross-entropy / logit chunking** | 不物化 `[B,T,V]` logits | ❌ student 输出是连续频谱/波形，不是 vocab logits |
| **Unsloth gradient checkpointing** | 从 `torch.utils.checkpoint` 改为手写、省 30%+ 显存 | ❌ 针对 transformer block 结构；LSTM 的 time-step 依赖与 conv decoder 需自定义分段 |
| **QLoRA / 4-bit (bitsandbytes)** | 冻结主干，只训低秩 adapter | ❌ TTS 蒸馏要训**整个** 8M student，LoRA 无意义；且 `bitsandbytes` 4-bit 在 MPS 上无 kernel |
| **Flash Attention 2 / xformers** | 长序列 attention 重算+融合 | ❌ macOS 不装；student 无 attention（ALBERT 层若保留也远不到 FA2 收益阈值） |
| **Packing / 序列打包** | 变长 LLM 样本拼进定长 context | ❌ 音频样本已是定长 wav/spectrogram 张量 |
| **Multi-GPU / FSDP2 / PP / TP** | 分布式 | ❌ 单机 M1 Pro，无关 |

**核心矛盾**：Unsloth 优化的成本结构是 "**巨大的 vocab logits + 长 context attention**"。你的 student 是 **8M 参数的 conv/LSTM 声码器**，计算几乎全在 1D conv、Snake 激活、iSTFT，瓶颈是**显存带宽和 GAN discriminator 的反传**，而不是 attention/词表。把 Unsloth 接上去，**没有任何一个 kernel 会命中**。

而且论文作者本身就是 **M4 Pro + MPS 上用 plain PyTorch 跑完全程**的（见 `paradee_zh_en_distillation_plan.md` §4），这说明这条路的可行性已经被验证过，反而不需要 Unsloth。

---

## 5. ONNX export / int8 量化：Unsloth 完全不相关

- Unsloth 的导出格式只有：**LoRA safetensors、merged 16-bit、GGUF、NVFP4、FP8**（README "Export & Deploy" 与 Studio Export 文档）。**没有 ONNX。**
- 本机 venv 里 **没有装 `onnx` / `onnxruntime`**（`ls site-packages/onnx*` → 空）。
- Unsloth 源码里 `onnx` 仅出现 1 次（`models/_utils.py`，非导出路径）。
- Unsloth 的量化是**给 GPU 推理服务用的**（bnb 4-bit / GGUF Q4_K_M / NVFP4 / FP8），目标是"塞进更少 VRAM"，**不是**"产出端侧 int8 单文件"。

你的目标（单文件 ONNX、weight-only int8 per-output-channel + fp16 scale、Snake 参数保持 fp32、单线程 CPU 数十倍实时）应该走：

- `torch.onnx.export`（本项目已有 `scripts/export_paradee_v1_1.py`）
- `onnxruntime.quantization.quantize_dynamic` / 自定义 `QuantFormat`，或 `onnxruntime.quantization.shape_inference` + 手写 per-channel int8
- 校验：ONNX 图输出与 PyTorch 逐比特对齐（plan §9 已写）

---

## 6. 本机 `mlx_audio 0.6.3` 里其实有一个 Kokoro MLX 移植（但不是训练器）

`~/.unsloth/studio/unsloth_studio/lib/python3.13/site-packages/mlx_audio/tts/models/kokoro/` 下有：

```
kokoro.py   (13.8 KB, 含 sanitize_lstm_weights / class Model / def generate)
istftnet.py (34.4 KB)     ← iSTFTNet 声码器的 MLX 实现
modules.py  (22.8 KB)     ← ALBERT + LSTM prosody 的 MLX 实现
pipeline.py (19.6 KB)
voice.py
```

`mlx_audio` 支持 40+ TTS 模型（bark / dia / kokoro / melotts / sesame / orpheus / pocket_tts …），但：

- **只有 inference**：`Model.generate(...)`；全包 `grep -l "class .*Trainer|def train_step|optimizer"` → 训练相关代码**零命中**。
- 版本较老（`mlx_audio 0.6.3`），`ai` conda env 里还有 `mlx-audio 0.3.1`。

**可以怎么用**：作为**架构参考的 MLX 平行实现**——如果你想在 M1 Pro 上快速跑教师模型做 sanity check、或想对照 `istftnet.py` 检查你自己的 `ConvSTFT` 是否与 Kokoro 的 `CustomSTFT` 一致，这个文件很有价值。但它**不能**用来训练/蒸馏。

⚠️ 注意 plan §9 已经踩过的坑：导出必须用 Paradee 自带的精确 `ConvSTFT`，不要用 Kokoro 的 `CustomSTFT`（与训练时 `torch.stft` 不匹配，实测掉 ~0.5 UTMOS）。`mlx_audio` 的 `istftnet.py` 属于"参考实现，勿直接复用"类别。

---

## 7. 最终结论

### (a) Unsloth 能训练/蒸馏这个 Kokoro-style student 吗？

**不能。** 四重独立证据：

1. **架构层**：Unsloth 代码库无声学模型/声码器（零命中 kokoro/styletts/vits/istftnet）。它的 "TTS" 只覆盖 audio-token 自回归 LLM（Orpheus/CSM）。
2. **接口层**：`FastModel` 只吃 transformers 原生 `PreTrainedModel`；Kokoro 连 transformers 类都没有（需 `trust_remote_code`），8M student 是自写 `nn.Module`。
3. **平台层**：本机是 darwin-arm64，`unsloth_zoo` 的 marker 把 `peft/trl/accelerate/torchao` 全部排除、改装 `mlx-lm`；官方明写 Core "Apple/Silicon/MLX is in the works"。
4. **实测层**：本机 `FastModel.from_pretrained("facebook/mms-tts-eng")` → `ValueError: Model type vits not supported.`（连 VITS 都不行）。

### (b) 正确 toolchain

**plain PyTorch + MPS**，就是论文作者用的那条（M4 Pro + MPS 跑完全程；M1 Pro 32GB 内存更大、带宽略低，完全够）：

```bash
pip install torch torchaudio        # 本机已有 torch 2.10 / 2.8
export PYTORCH_ENABLE_MPS_FALLBACK=1   # 个别 op 回落 CPU
# 训练：两半解耦（text student s+mlp / m+mlp + decoder preset A）+ 多分辨率 STFT + GAN
# 导出：torch.onnx.export（scripts/export_paradee_v1_1.py）
# 量化：onnxruntime.quantization（weight-only int8 per-channel + fp16 scale；Snake 保持 fp32）
```

**不需要 MLX。** MLX 只在"想在 Apple GPU 上跑 LLM"时才有意义；你的 student 是 conv/LSTM，MLX 的 `mx.compile` 收益远不如 PyTorch MPS，且会切断与现有 `export_paradee_v1_1.py` / ONNX 契约的连续性。**更不要**为了用 MLX 重写训练代码。

MPS 上要预留的现实预期：
- 显存/统一内存共享，32GB 比论文的 24GB 宽裕，batch 可以更大；
- GAN 阶段（MPD + MRSD 共 3.2M 判别器）在 MPS 上比 CUDA 慢，plan §4 已建议语料加大后转 1×24GB GPU —— 这个判断是对的；
- `Conv1d` + `LSTM` 混合在 MPS 上部分 op 需 fallback，务必设 `PYTORCH_ENABLE_MPS_FALLBACK=1` 并逐 step 检查有无静默 CPU 回落。

### (c) Unsloth 有没有合法辅助角色？——有且只有 1 个

**✅ 合法：用本机已装的 Unsloth Studio（MLX 路线）LoRA 微调一个小 LLM，批量生成中英 code-switch 训练句子。**

这是真实可用的：Studio 在这台 M1 Pro 上支持 MLX 训练（官方 Requirements 明确 "Training, MLX and GGUF inference are ALL supported" on Mac；实测 `mlx-lm` 路由已通）。用途精确对应 plan §6.1 的语料配比（zh 为主、英文回调、混读句）——让 0.6B–1.7B 的 Qwen3/Llama 学特定句式模板（含"数字+英文缩写+中文"混读、标点节奏），比你手写模板更容易扩到 20k–25k 句。

注意这条路径的产出**只影响语料文本**，跟 student 训练完全解耦，风险极低。

**❌ 不合法（在 M1 Pro 上）：用 Unsloth 微调 Whisper 做评测。**

- Unsloth 的 Whisper notebook 属于 Unsloth Core 通路（CUDA + Triton + Flash Attention 2）；
- macOS 上路由到 `mlx-lm`，而 Whisper 是 encoder-decoder seq2seq，`mlx-lm` 不吃（实测 VITS 同样报 "Model type ... not supported"）；
- 本机的 `mlx-whisper`（`ai` env 0.1.0 / `whisper` env 0.4.1）是**纯推理**，不含训练循环。

→ 评测请直接用 **`mlx-whisper` / `faster-whisper` 推理**算 CER/WER（这本来就是评测该做的事），不要试图微调 Whisper。真要微调 Whisper 做域适配，得上 CUDA 机器。

**❌ 不合法：用 Studio 的 "Data Recipes" 建数据集。** 技术上能用（PDF/CSV/DOCX → dataset），但你的语料是脚本生成的 teacher 渲染结果，走 Studio GUI 反而绕远。用 pandas/JSONL 即可。

---

## 8. 常见误解，以及怎么跟"Unsloth 什么都能训"的用户讲

### 误解的成因（值得共情，不是用户蠢）

1. **README 的措辞太宽**：官方确实写 "Train LLMs, diffusion, decision, **TTS**, and embedding models"，TTS 指南还写 "**any** `transformers` compatible TTS model"。字面读 = 万能。
2. **"TTS" 一词被两类完全不同的技术共用**：audio-token LLM（Orpheus/Sesame）vs. 声学模型+声码器（Kokoro/StyleTTS2/VITS）。Unsloth 只覆盖前者，但两者在营销语境里都叫 TTS。
3. **"支持 macOS" 也被两类通路共用**：Studio 的 MLX-LLM 训练 vs. Core 的 CUDA-Triton 训练。前者真支持，后者明写 "in the works"。
4. **社区教程的时间差**：绝大多数 "Unsloth 微调 TTS" notebook 都是 Colab/CUDA 产物，直接搬到 M1 上必然失败。

### 推荐的沟通话术（三步，先承认再定位）

> **第一步，承认它对的部分**："Unsloth 确实是 LoRA/QLoRA 微调的最优工具之一，2026 年的版本连 TTS 都宣称支持了 —— 这些都不是假的。"
>
> **第二步，把'支持'的边界具体化**："但它支持的 TTS 是 **audio-token 自回归 LLM**（Orpheus-3B、Sesame-CSM，backbone 是 Llama，输出离散 codec token）。我们要蒸馏的 Kokoro 是**另一条技术路线**：ALBERT phoneme encoder + LSTM prosody predictor + iSTFTNet 声码器，损失是 mel L1 + 多分辨率 STFT + GAN，输出连续波形。Unsloth 的 Triton kernel（RoPE/RMSNorm/SwiGLU/fused CE）在这个结构上一个都不会命中 —— 它不是'不给我们开权限'，是**优化的对象根本不存在**。"
>
> **第三步，给出可验证的判据（不给结论，给证据）**：让用户自己在机器上跑一条命令即可自证 ——
> ```bash
> ~/.unsloth/studio/unsloth_studio/bin/python -c \
>   "from unsloth import FastModel; FastModel.from_pretrained('facebook/mms-tts-eng')"
> # → Unsloth: Loading facebook/mms-tts-eng via mlx-lm...
> # → ValueError: Model type vits not supported.
> ```
> "连 transformers 官方支持的 VITS 都不行，何况需要 `trust_remote_code` 的 Kokoro 和自写的 8M student。另外官方 Requirements 页对 Unsloth Core 写得很直白：'**Apple/Silicon/MLX is in the works**' —— 也就是说 macOS 上跑的那条是 MLX-LLM 通路，不是着 GPU 的 Triton 通路。"
>
> **收尾（把损失变成收益）**："所以这里不是'能不能用 Unsloth'的问题，而是**分工问题**：student 用 plain PyTorch + MPS（论文作者本人就是这么在 M4 Pro 上跑完的），语料生成用 Unsloth Studio 的 MLX LoRA 微调一个小 LLM —— 后者才是它在这台机器上真正擅长的活。"

### 一句话版本（贴在方案文档里）

> Unsloth 优化的是 **LLM 的 attention + 巨大 vocab logits**，且 macOS 上只提供 **MLX-LLM** 通路（Core 的 Apple Silicon 支持官方标注 "in the works"）。本项目 student 是 **conv/LSTM 声码器 + GAN 损失 + ONNX int8 交付**，与 Unsloth 的优化面零交集。正确 toolchain 是 **plain PyTorch + MPS → ONNX → onnxruntime int8**；Unsloth 唯一的合法角色是用其 Studio 的 MLX LoRA 生成中英 code-switch 训练语料。

---

## 9. 引用列表

**Unsloth 官方**

1. Unsloth README（平台与能力声明）— https://github.com/unslothai/unsloth · raw: https://raw.githubusercontent.com/unslothai/unsloth/main/README.md
2. Unsloth Requirements（**"Apple/Silicon/MLX is in the works"**、Core 需 xformers/triton；Studio on Mac 支持 MLX 训练）— https://unsloth.ai/docs/get-started/fine-tuning-for-beginners/unsloth-requirements.md
3. Text-to-Speech (TTS) Fine-tuning Guide（"any `transformers` compatible TTS model"；示例 Orpheus-3B / Sesame-CSM-1B / Whisper-Large-V3）— https://unsloth.ai/docs/basics/text-to-speech-tts-fine-tuning.md
4. Install Unsloth on macOS（Desktop / Studio / Core 三条安装路径）— https://unsloth.ai/docs/get-started/install/mac.md
5. Unsloth Changelog（MLX / Apple Silicon 演进时间线）— https://unsloth.ai/docs/new/changelog.md
6. Unsloth 文档 ask 接口回答（Kokoro/StyleTTS2/8M 蒸馏 "isn't confirmed by the available docs"；"CUDA is not required for Unsloth's Mac/MLX training route"，且不确立 MPS 训练支持）— 经 `GET https://unsloth.ai/docs/basics/text-to-speech-tts-fine-tuning.md?ask=...&goal=...` 取得
7. PyPI `unsloth` JSON（版本 2026.11.4；`py3-none-any` wheel；`Environment :: GPU :: NVIDIA CUDA`；triton 仅 linux / xformers 仅 linux+win32 x86_64）— https://pypi.org/pypi/unsloth/json
8. PyPI `unsloth-zoo` JSON（**darwin+arm64 marker 排除 torch/torchao/accelerate/trl/peft/cut_cross_entropy/einops，改装 mlx/mlx-lm/mlx-vlm**）— https://pypi.org/pypi/unsloth-zoo/json
9. Export models with Unsloth Studio（GGUF / NVFP4 / FP8，无 ONNX）— https://unsloth.ai/docs/new/studio/export.md

**本机实测（primary evidence，可复现）**

10. `~/.unsloth/studio/unsloth_studio/unsloth_install_manifest.json` — `package_version: 2026.11.4`, `platform: darwin-arm64`, `python: 3.13.14`, `mlx_health.pins: mlx==0.32.4 / mlx-lm<=0.32.2 / mlx-vlm<=0.7.12`
11. `~/.unsloth/studio/unsloth_studio/lib/python3.13/site-packages/` — torch 2.10.0（MPS built+available，CUDA unavailable）、triton **缺失**、xformers **缺失**、mlx_audio 0.6.3、transformers 5.5.0
12. `unsloth_zoo-2026.11.4.dist-info/METADATA` — 平台 marker（见第 8 条）
13. `unsloth/models/` 目录 + 全包 grep `styletts|kokoro|vits|istftnet|hifigan` → 零命中；`unsloth/models/loader.py:290-294` 的 `isinstance(module, PreTrainedModel)` 检查
14. 实测：`import unsloth` → OK 2026.11.4；`FastLanguageModel.from_pretrained(tiny-llama)` → "Loading ... via mlx-lm..."
15. 实测：`FastModel.from_pretrained("facebook/mms-tts-eng")` → "Loading ... via mlx-lm..." → `ValueError: Model type vits not supported.`
16. conda env 清点：`base` / `ai`（mlx 0.31.0, mlx-audio 0.3.1, mlx-whisper 0.1.0, torch 2.8.0）/ `whisper`（mlx 0.21.1, mlx-whisper 0.4.1, peft 0.11.1, torch 2.3.1）—— **均无 unsloth**

**相关生态**

17. Kokoro-82M 模型卡（`trust_remote_code`，StyleTTS2 系）— https://huggingface.co/hexgrad/Kokoro-82M
18. `mlx_audio`（含 `tts/models/kokoro/{kokoro,istftnet,modules,pipeline}.py`，**inference only**）— https://github.com/Blaizzy/mlx-audio
19. PyTorch MPS backend（fallback 环境变量）— https://pytorch.org/docs/stable/notes/mps.html
20. ONNX Runtime quantization（weight-only int8 / per-channel）— https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html
21. 本项目内部文档：`reference/paradee_zh_en_distillation_plan.md`（§4 训练硬件 M4 Pro+MPS、§6 语料、§7 两半解耦、§9 ONNX/int8、§11 避坑）— 同目录
22. 上游论文原始 PDF 及其转写 MD 已按发布合规移出仓库（`.tmp/archive/upstream-paper/`，不入库）；在线阅读：<https://github.com/sahilmahendrakar/paradee>
