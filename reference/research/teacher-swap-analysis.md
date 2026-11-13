# 换教师：可行性分析（2026-11-13）

> 问题：能不能换一个中文效果更好的教师模型来提升蒸馏质量？
> 结论先给：**在"Paradee/8M 两半解耦"这条路线里，几乎没有可换的教师；Qwen3-TTS 这类模型不能当教师，但它是本项目最有价值的"质量上界参照"。**
> 状态与决策 → [ROADMAP](../../ROADMAP.md) ｜ 约束 → [AGENTS](../../AGENTS.md) ｜ 教师内核 → [kokoro-zh.md](kokoro-zh.md)

## 1. 为什么"换教师"不等于换一个 repo_id

学生的两个半边不是通用 TTS，而是 **Kokoro 自己的模块按宽度缩小**（`CustomAlbert` + `ProsodyPredictor` + `TextEncoder`，加上 `StudentDecoder`/vhead）。蒸馏不是"教师说一句、学生学一句"，而是**学生逐项回归教师的中间量**。所以教师必须暴露同样的五个接口：

| # | 接口 | 学生怎么用 | 能不能从"音频"反推 |
|---|---|---|---|
| 1 | **音素 id 空间** | 我们锁死 v1.1-zh 的 178 槽位（171 符号，AGENTS #1） | 可以，但必须有人做 G2P 并对齐到我们的符号表；换表就等于放弃热启动 |
| 2 | **每音素时长** `dur[T]` | 文本端的第一号损失（`l_dur`） | 可以（强制对齐），但会引入对齐误差，且丢失教师的"内部时长决策" |
| 3 | **每帧 F0**（2×帧率） | `l_f0` | 可以（基频跟踪），我们已有带倍频抑制的跟踪器 |
| 4 | **每帧 N**（Kokoro 的噪声/非周期包络） | `l_n`，且是解码器输入之一 | **不可以**。N 是教师模型内部的谐波-噪声分解量，不是音频的稳定泛函；换成任意音频后无法重建 |
| 5 | **`t_en [512,T]`** | 解码器的输入特征，也是 `l_asr` 的目标 | **不可以**。这是教师 text encoder 的私有空间；换成别的模型就是另一个空间 |

**第 4、5 条是决定性的**：只要教师不是 Kokoro 家族（同一套 `F0Ntrain` + `text_encoder` 语义），就没法产出学生要回归的目标。这不是工程量问题，是接口不存在。

> 已实现体检脚本：[`scripts/check_teacher.py`](../../scripts/check_teacher.py)。给任意候选 repo，它逐条打印 5 个接口的检查结果并给判定（`COMPATIBLE` / `INCOMPATIBLE` + 阻断原因）。**下载前先跑它。**

## 2. 候选分类矩阵（HF API 实查，2026-11-13）

| 类别 | 实例 | 判定 | 依据 |
|---|---|---|---|
| Kokoro 家族 · 中文新检查点 | hexgrad 只发布过 **两个** Kokoro：`Kokoro-82M`(1264 万下载) 与 `Kokoro-82M-v1.1-zh`(7.7 万) | **不存在** | HF API `author=hexgrad` 全量列举 |
| Kokoro 社区中文微调 | 搜索无中文微调，现有 fork 全是格式转换（ONNX/CoreML/MLX）或其他语种（ru/vi） | 不存在 | HF 搜索 `kokoro` + `text-to-speech` 前 20 |
| 其他 StyleTTS2 中文 | HF 上 StyleTTS2 只有英文（LJSpeech 微调、CoreML 移植），**没有中文 StyleTTS2** | 不存在 | HF 搜索 `styletts2` |
| 非 StyleTTS2 中文 TTS | MeloTTS-Chinese(VITS)、CosyVoice2、F5-TTS、Spark-TTS、GPT-SoVITS、IndexTTS、**Qwen3-TTS** | **架构不兼容** | 拿不到接口 4/5（见 §1） |
| 商业 API | Azure / 火山 | 更不可能 | 只给音频 |

**所以"更好的教师"在本项目里 = "更好的音色"（同一模型内），而不是"更好的模型"。**

## 3. Qwen3-TTS 专项：它是什么，能不能用

### 3.1 事实（HF API + 模型卡）

- 家族：**Qwen3-TTS**，官方 6 个变体（0.6B/1.7B × Base/CustomVoice/VoiceDesign）+ `Qwen3-TTS-Tokenizer-12Hz`。
  下载量最高的 `1.7B-Base` 380 万、`1.7B-CustomVoice` 127 万、`0.6B-CustomVoice` 73 万 → 是真实热门模型，不是玩具。
- 你提到的 `mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-4bit` 是官方 `Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice` 的 **MLX 4-bit 转换**（`library_name: mlx-audio`，apache-2.0）。
- 架构标签：`Qwen3TTSForConditionalGeneration` / `model_type: qwen3_tts`，仓库里带一个**独立的 `speech_tokenizer/`**，token 率 **12 Hz**。
- 能力：10 种语言（含中英）、9 个预置音色、**自然语言指令控制风格/情绪**、流式生成端到端延迟 **97 ms**、支持音色克隆（voice cloning）。
- 官方 PyTorch 用法 `qwen_tts.Qwen3TTSModel`，示例里 `device_map="cuda:0"` + `flash_attention_2` → **Mac 上没有这条路**，只能用 MLX 版（或 GGUF/llama.cpp 版）。

### 3.2 判定：**不能当 Paradee 教师**

| 阻断 | 说明 |
|---|---|
| 没有音素粒度时长 | 它是 **AR 语言模型**在 12 Hz 离散语音 token 上自回归，没有 Kokoro 的 `duration_proj`。时长只能靠强制对齐反推（误差 + 丢"教师决策"） |
| 没有 F0/N 中间量 | 韵律被压在离散 token 里，没有逐帧 F0，更没有 N |
| 没有 Kokoro 的 `t_en` 空间 | 它的 text 侧是 Qwen3 的 BPE 文本 token，不是 bopomofo 音素串 |
| 音素表不同 | 违反 AGENTS #1（178 槽位锁死）；它压根不吃音素串，吃文本 token |
| 引擎不同 | MLX 4-bit 只能走 MLX；我们的训练/评测全部是 PyTorch+MPS。批量造 24k 句要另起一套推理栈 |
| 量化变量 | 4-bit 再来一层质量不确定 |

一句话：**它不是"更好的 Kokoro"，它是另一种东西（LLM + 神经编解码器）。**

### 3.3 但它有三个真实用途

| 用途 | 价值 | 成本 |
|---|---|---|
| **① 中文质量上界参照**（最推荐） | 用同一批 20 句金句 + 100 句 held-out 合成，比 UTMOS/CER，再人耳听。**这直接回答"我们离更好的中文 TTS 有多远"**，决定后面要不要推翻路线 | 下载 **1.69 GB**（已完成 → `hf/qwen3tts/`）+ 装 `mlx-audio` + 跑 20 句，约 30–60 min |
| ② 产品级替代方案 | 如果 8 MB 这个约束可以松：Qwen3-TTS-0.6B-**4bit** 实测体积 **1.69 GB**（LM `model.safetensors` 1006.8 MB + `speech_tokenizer` 682.3 MB）＝ **我们的 8.5 MB 的约 200 倍**（4-bit 只压 LM 的线性层，词表与编解码器仍是高精度）。它支持流式（97 ms 首包）、10 语种、9 音色、指令控风格，M 系列上 MLX 跑得动 | 直接换产品形态，不涉及蒸馏 |
| ③ 合成数据引擎（Plan C） | 用它造 40–80 h 中文语料，**从零训一个 VITS/MeloTTS 式的学生**（20–50 MB，不走 Kokoro 接口）。质量上界 = Qwen3-TTS，代价是换整套训练栈 | 周级工程；M1 Pro 上从零训 VITS 数天；结果不确定 |

## 4. 三条路与成本（现状对照）

| 方案 | 做法 | 质量预期 | 成本 | 风险 |
|---|---|---|---|---|
| **A 留在 Kokoro-zh，换/加音色**（当前） | ① 换 `zf_002`（UTMOS 4.106 vs zf_001 3.694）或 `zf_021`（CER 0.00%）② 或 **多音色**：3 个中文音色各 4k 句 → 学生 4 行 style | 中文 UTMOS 上界仍是 ~3.5–4.1（教师天花板） | 重合成 zh+cs ≈2.5 h（en 桶 8k 可复用，与中文音色无关）；多音色模式参数几乎不变（style 只有 32/16 维） | 低。UTMOS 对中文不可靠，**必须人耳裁决** |
| **B 换另一个 Kokoro 兼容教师** | 只能等社区真出中文 Kokoro 微调 | 未知 | 换 `--repo` 一行 + 重合成 | 不存在候选 |
| **C 放弃 Kokoro 接口** | ① 直接上 Qwen3-TTS（产品转向）② 或用它造语料从零训 VITS（计划 C） | 上限最高 | ① 无（但体积 ×40）② 周级 | 高（等于另起项目） |

## 5. 建议的决策流程（先量化，再决定）

1. **（30–60 min）跑 Qwen3-TTS 参照基准**：同一批句子、同一套 CER/UTMOS、加你人耳听。
   - 若 Qwen3-TTS 只比教师高 0.2–0.4 MOS → **留在 A**，因为蒸馏损失通常就这个量级，换赛道不值。
   - 若高 1.0 MOS 以上 → 讨论 C 或产品转向。
2. **（10 min，可与 1 并行）中文音色"硬料" A/B**：用长句/数字/多术语混读这些**难料**而不是 20 句平滑句，比较 `zf_001 / zf_002 / zf_021`。若 `zf_002` 明显更自然 → 现在换最便宜（M2 未完成，en 桶可复用）。
3. **（决策点）** 如果选多音色，需要把 ROADMAP 决策 D3 从"2 音色"改成"4 音色（en 1 + zh 3）"，无代码改动（`--voices en_af_heart,zh_zf_001,zh_zf_002,zh_zf_021` + 对应语料目录 + 导出 `--voices` 顺序一致）。

## 6. 复现与工具

| 事项 | 命令 |
|---|---|
| 教师兼容性体检 | `python scripts/check_teacher.py --repo <id> --load` |
| Qwen3-TTS 模型已下载位置 | `hf/qwen3tts/`（MLX 4-bit，`speech_tokenizer/` 子目录是编解码器） |
| 需要另装的环境 | `.venvs/qwen3tts`（`pip install mlx-audio`）——**不要装进训练 venv** |
| 音色 A/B（客观） | `python scripts/voice_ab.py --voices zf_001,zf_002,zf_021` |
| 音色 A/B（人多句听感） | `python scripts/listen_pack.py --shards ...` 或 `.tmp/bench/seg_ab.py` 的做法 |
