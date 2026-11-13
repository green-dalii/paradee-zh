# Paradee 中英双语 8M TTS：可行性与实施方案（v2 深度版）

> 版本：2026-11-13 ｜ 机器：Apple M1 Pro / 32 GB / macOS 27.0.1 ｜ 结论：**可行，推荐"热启动 v1.3 权重 + 双教师语料"路线，约 1.5–2 天机时 + 3–5 人天工程**
>
> **本文是 2026-11-13 的方案快照（详细依据与数据），「活」的进度/阶段/决策以 [ROADMAP.md](../ROADMAP.md) 为准；工作约定见 [AGENTS.md](../AGENTS.md)。**
>
> 本文取代旧文档 `paradee_zh_en_distillation_plan.md`（旧版基于论文与推理，未做本机实测与源码审计；勘误见 §14）。
> 本文所有关键结论都标注了证据来源：**[实测]** = 本机跑出来的数字；**[源码]** = 逐行读过上游代码；**[文档]** = 官方 README/模型卡；**[审计]** = 子代理报告 `reference/research/*.md`。

---

## 0. 一页结论（TL;DR）

1. **做法成立，而且比旧方案更省**。上游仓库 `sahilmahendrakar/paradee`（tag `v1.3`，代码 Apache-2.0）的训练管线可跑在本机 MPS 上：我们已在本机 `uv sync` 装好 torch 2.14.0 环境并通过 MPS 实测（§2）。
2. **最大的好消息（本次新发现，且已实测验证）**：Kokoro-82M(v1.0) 与 Kokoro-82M-v1.1-zh 的词表**不是"两套互不相干的词表"**——171 个符号里 **105 个符号的 id 完全相同**，0 个冲突，只有 9 个 v1.0 专属符号被复用作注音符号。并且在 3000 句 WikiText 上统计，**英文 G2P 只用到 58 个符号，全部都在中文词表里，OOV 为 0**。因此：
   - **可以只用一个词表（v1.1-zh 的 178 槽位）同时装下中英文**，不需要"并集重映射"；
   - **官方 Paradee v1.3 的 PyTorch 两半可以热启动**：text side 202 个 key 里 201 个 shape 完全一致（只差 style 行数 8→2），decoder 139 个 key 全部一致（只差 style 行数 8→2），只需把 105 个同 id 的词嵌入行拷过去。
3. **推荐路线 R2（热启动）**：以 `hexgrad/Kokoro-82M-v1.1-zh` 的 `zf_001` 作中文教师、`hexgrad/Kokoro-82M` 的 `af_heart` 作英文教师，把两者的语料都映射进中文词表，热启动 v1.3 的两半，用 2 个音色行（row0=英文、row1=中文）继续训练。**训练侧机时约为论文路线的 1/4–1/6**。
4. **本机实测时间账**（§2.4、§13）：训练侧约 4–6 h；语料合成约 4–8 h（多进程，可过夜）；评测/导出 2–3 h。**总计 1.5–2 天机时**——论文作者在 M4 Pro 上跑完整条流程，本机慢约 2 倍，量级一致。
5. **真正的瓶颈不是算力，而是三块"仓库没发布的代码"**（§7）：多音色语料生成、多音色训练循环、中文评测。合计约 600–800 行改动，3–5 人天。
6. **Unsloth 不适用**（§5.1）：本机装的 Unsloth Studio 2026.11.4 走 MLX-LLM 通道，只支持 LLM/VLM/音频 token-LM，**不支持 Kokoro/StyleTTS2/iSTFTNet 这类网络**（`FastModel` 要求 transformers `PreTrainedModel`，且官方明确 "Apple/Silicon/MLX is in the works"）。它唯一正当用途是**微调小 LLM 来生成中英混读语料**，不是蒸馏模型本身。
7. **LiquidCodec / LFM3-Audio-2B 不是本任务的替代方案**（§15）：它是 codec-LM 路线（74M codec + 2B 主干），英文 TTS UTMOSv2 仅 3.83，比 Kokoro(4.52)/Paradee(4.41) 低，且给不出论文方法需要的"教师中间量"。它可以当**中文 CER 的独立交叉验证器**（用户已缓存 `LFM3-Audio-2B-MLX-4bit`，零额外下载）。

---

## 1. 调研方法与证据

| 工作流 | 产出（本仓库内文件） | 关键手段 |
|---|---|---|
| 上游代码审计 | `reference/research/repo-audit.md`（387 行） | clone `sahilmahendrakar/paradee@v1.3`，全量读 `training/`，解析参数/数据格式/设备路径 |
| 中文教师审计 | `reference/research/kokoro-zh.md`（850 行） | 读本地 HF 快照 config/voices，跑 `KPipeline('z')` 真实 G2P，导出 171 行词表表 |
| Unsloth 评估 | `reference/research/unsloth.md`（394 行） | 本机文件系统取证 + PyPI/官方文档 + 实测 `FastModel` 拒绝 VITS |
| 数据/评测调研 | `reference/research/data-eval.md` | 语料来源许可、Whisper/SenseVoice/UTMOS 可行性 |
| 本机实测 | 本文 §2、脚本在 `.tmp/bench/` | MPS 微基准、真实模型 fwd+bwd、教师吞吐、词表交集、热启动 shape 校验 |

关键外部事实（已核对）：Paradee v1.3 = 7.88M 参数（text 4.23M + vhead decoder 3.65M），int8 单文件 **8.46 MB**，M4 Pro 单核 **62× 实时**，8 音色 / 4 语言（en/hi/fr/es），Apache-2.0 [文档]。训练代码只覆盖 v1.0/v1.1 的单音色英文路径 [源码]。

---

## 2. 本机环境：实测结论

### 2.1 硬件与软件基线

| 项目 | 值 | 备注 |
|---|---|---|
| CPU/GPU | Apple **M1 Pro**（MPS 可用） | 论文用 M4 Pro 24 GB；本机为 M4 前代，GPU 约 0.5–0.6× |
| 内存 | 32 GB 统一内存 | 足够跑 1–2 个 trainer（仓库建议 24 GB 最多 2 个） |
| 磁盘 | `/` 剩 91 GiB | 语料约 10–12 GB，模型 <1 GB，宽裕 |
| Python | brew py3.13/3.14、conda `ai`(torch 2.8)、`whisper` 环境 | 训练用 `uv` 独立 venv |
| 训练环境 | `vendor/paradee/training/.venv`：**torch 2.14.0 / torchaudio 2.11.0 / kokoro 0.9.4 / misaki 0.9.4 / transformers 5.17 / openai-whisper** | `uv sync` 一次成功 [实测] |
| espeak-ng | 系统未装；`espeakng-loader 0.2.4` wheel 自带 dylib + data | **import 级硬依赖**：`from kokoro import KPipeline` 就必须有它 [审计] |
| Unsloth | `~/.unsloth/studio/unsloth_studio`（2026.11.4，darwin-arm64，MLX 通道） | 见 §5.1 |

### 2.2 MPS 算子可用性 [实测 torch 2.14.0]

| 算子 | 结果 |
|---|---|
| `matmul` fp32 / fp16 / bf16 | OK，4096³ fp32 **3.41 TFLOPS** |
| `conv1d`（decoder 尺寸） | OK，1.1–1.9 TFLOP/s |
| `LSTM` fwd+bwd（3 层双向 192，B16×T200） | OK，626 ms |
| `torch.stft(return_complex=True)` / `istft` / `polar` / `conv_transpose1d` | OK（stft 内部回落 CPU 计算） |
| **float64 张量** | **不支持**（`TypeError`）。vhead 的 `sine_bank` 因此刻意 `.cpu().double()`，每步有一次 CPU↔MPS 往返 |

### 2.3 学生模型单步耗时（bs/段长与仓库默认一致）[实测]

| 模块 | 前向+反向 | 对应训练量 | 预估 |
|---|---|---|---|
| `TextStudent("s+mlp")` 4.23M，bs32×T120 | **760 ms/step** | 8,000 步 | **1.7 h** |
| `StudentDecoder("A")` 3.85M，bs16×64 帧 | **986 ms/step** | 50,000 + 10,000 步 | **13.7 h + ~3 h** |
| `VDecoder(head="v2")` 3.65M，bs16×64 帧 | **222 ms/step** | 40,000 + 15,000 步 | **2.5 h + ~1.2 h** |

> 结论：**v1.0 的 iSTFT 解码器阶段是本机最贵的一步（≈16 h）**；v1.1 的 head 便宜 4.4 倍。这正是推荐"热启动 + 直接训 head"的核心算力理由。

### 2.4 教师（Kokoro-82M-v1.1-zh, `zf_001`）真实吞吐 [实测]

- 两次独立实测：**短句 + 含 jieba G2P = 2.74× 实时**（4.72 s 音频 / 1.72 s 墙钟，逐句调用开销占比大）；**长句纯合成 = 7.5× 实时**（46.8 s 音频 / 6.21 s，`reference/research/data-eval.md`）。规划按 **5× 实时** 保守取值。
- **MPS 反而更慢（4.5× vs CPU 7.5×）**：小模型 + 逐句调用被 kernel 启动/同步开销吃掉。**语料合成就用 CPU**——这同时天然满足论文"教师波形必须是 CPU 版本"的约束。
- 单句 G2P 耗时：中文 10–400 ms（随句长增长，jieba 首次加载约 0.4 s）。
- 推算（≈36 h 音频，5× 实时）：单进程 **7–8 h**；**3–4 个进程并行（各限 2–3 线程）≈ 2.5–4 h**（过夜绰绰有余）。分片可断点续跑。
- **重要工程结论**：既然 CPU 速度与 MPS 相当，就别走"先 MPS 合成再 `regen_audio.py` 在 CPU 重渲染"的两遍流程（会多花约 1 倍机时），**直接把教师放 CPU 一遍合成**，天然满足"教师波形必须是 CPU 版本"的约束 [源码：`regen_audio.py`、`common.cpu_source_stft`]。

---

## 3. 上游事实：能复用什么、不能复用什么

### 3.1 论文方法（v1.0）一句话
教师（Kokoro，冻住）跑 N 句 → 存下 `phonemes / dur / F0 / N(能量) / 512 维音素特征 t_en / 波形` → **两半分别**监督：文本端回归教师的 dur/F0/N/t_en；解码器拿教师的 dur/F0/N/t_en 重建教师波形（先谱损失 50k 步，再 GAN 10k 步，mel 权重 45→10→3）→ **拼装不做联合训练** → int8 权重-only 量化。

### 3.2 v1.3 的"加语言"配方（我们要照抄的部分）
模型形状完全不变，只是每半的 `style` 表从 `[4, ·]` 扩到 `[8, ·]`；从上一版权重热启动；每个新音色配 12,000 句教师语料；末轮弱语言 3× 过采样；导出仍是 8.5 MB [文档]。

### 3.3 仓库缺口（**必须自己写的三块**）[源码/审计]

| # | 缺口 | 证据 | 影响 |
|---|---|---|---|
| 1 | **多音色语料生成不存在** | `gen_teacher.py:8-11` 写死 `lang_code="a"`、`af_heart`、`DEV="mps"`，无 CLI | 中文/英文/混读三套语料都要改源码 |
| 2 | **多音色训练循环不存在** | `train_text.py:71`、`train_vhead.py:55` 从不传 `n_voices`；loss 里没有 voice 张量；`git diff v1.2.1 HEAD` 显示 `training/` 未改 | 两个音色的 style 行无法被分别训练 |
| 3 | **中文评测不存在** | `wer.py:5` 归一化只保留 `[a-z0-9 ]` 且 `language="en"`；无 CER、无 NISQA、无说话人相似度；`onnx_eval.py:13` 缺 `voice` 入参 | 中文无法验收 |

其他坑（已在方案中规避）：`train_vhead.py` 的 `--shards` 默认 **8**（忘改就只训 4000 句）；`train_decoder.py` 的 `--mel-weight` 默认 45（README 的 10→3 是显式覆盖）；`vhead` 从零训练**未经端到端验证**（README 明确写了）；`d` 张量落盘后从不被读（占总语料约 19%）。

### 3.4 可原样复用（省下大部分工作）
教师前向与中间量落盘、全部损失函数、GAN 判别器、v1.1 head 设计与统计损失、ONNX 导出/int8 量化全家桶、UTMOS/DTW/RTF 脚本、`load_voices`/`load_ckpt` 的"新音色行从第 0 行复制"工具、`eval_full`/`vh_ab`/`onnx_eval` 骨架。

---

## 4. 教师与词表：决定成败的两个事实

### 4.1 教师选型（结论：**双教师**）

| 方案 | 中文教师 | 英文教师 | 词表 | 混读 | 热启动 | 评价 |
|---|---|---|---|---|---|---|
| A | Kokoro-82M v1.0 的 `zf_*`（官方评级 **D**） | 同模型 `af_heart`（A 级） | v1.0（114） | ❌ 拉丁字母会被静默丢弃 | ✅ | 中文上限被 D 级教师锁死，**不选** |
| B | **v1.1-zh `zf_001`**（100 名专业说话人、>100 h） | 同模型 `af_maple`（仅 1 h 众包合成） | v1.1-zh（171） | ✅ `en_callable` | ✅（§4.2） | 简单，但英文质量一般 |
| **C（推荐）** | **v1.1-zh `zf_001`** | **v1.0 `af_heart`（A 级）** | **v1.1-zh 一套词表即可** | ✅ 中文句内英文走 misaki-en IPA，落在同一套 id 上 | ✅ | 中英都取最强音色，代价只是"两个教师的前向" |

为什么 C 的"两个教师"不会打架：两半共享的是**特征空间**而非音色，v1.1-zh 本身是 v1.0 的继续训练（同架构、同 512 维 t_en），v1.3 也已证明一个共享骨干能容纳 8 个差异很大的音色/语言。用 **row0=英文、row1=中文** 两个 style 行隔离音色，风险可控（§12 风4 有回退）。

### 4.2 词表兼容性：本次最关键的实测

在 `data/wikitext_sents.json` 前 3000 句上跑 v1.0 英文 G2P，统计与中文词表的关系 [实测]：

```
v1.0 vocab=114 符号；v1.1-zh vocab=171 符号
同符号同 id：105 个   ｜  同符号不同 id：0 个（关键！）
v1.0 专属：9 个 = ꭧ(23) ɚ(85) ɥ(99) ɻ(126) ɤ(140) ↓(169) →(171) ↗(172) ↘(173)
                  （它们在中文词表里被复用为：ㄓ ㄦ 月 ㄖ ㄜ 声调3 声调1 声调2 声调4）
v1.1-zh 新增：66 个（65 个注音/声调/汉字 + "/"）
英文 3000 句：出现 58 个不同符号，对中文词表 OOV = 0 个（0/337,257 次）
上述 9 个 v1.0 专属符号在英文里出现次数：全为 0
```

**推论（这是整个方案的支点）**：
1. 学生词表直接用 **v1.1-zh 的 178 槽位**（实际 171 个符号，0=pad，id 8/26/27/28/29/174 空闲）。
2. 中文、英文、混读三种语料的 id 映射完全一致，**不需要并集、不需要重映射表**。
3. 热启动时：**105 个同 id 行直接拷**；其余 73 行（66 个中文新符号 + 9 个被复用的槽位，包含 4 个高频声调数字）随机初始化。

### 4.3 热启动可行性：在真实发布权重上验证过 [实测]

下载 `Paradee-8M-v1.3` 的 `pytorch/text_side.pt`(17 MB)、`pytorch/decoder.pt`(15 MB) 后，与本仓库的模型类实例化对比：

| 权重 | key 数 | shape 完全一致 | 缺失/多余 | 唯一不一致 |
|---|---|---|---|---|
| `text_side.pt`（`TextStudent("s+mlp")`） | 202 | **201** | 0 / 0 | `style` (8,32) vs (2,32) → 切 2 行 |
| `decoder.pt`（`VDecoder(head="v2", dim=160, blocks=4)`） | 139 | **139** | 0 / 0 | `style` (8,16) vs (2,16) → 切 2 行 |

即：**热启动只需约 20 行代码**（拷 105 行嵌入 + 切 style 行），而不是旧方案设想的"符号交集重映射 + 大量随机初始化"。

### 4.4 中文 G2P 的真实输出（必须知道的三件事）[实测]

```
纯中文：  今天天气很好，我们一起去公园散步吧。
        → ㄐ阴1ㄊ言1ㄊ言1ㄑㄧ4/ㄏㄣ2ㄏㄠ3, 我3ㄇㄣ5/...        （全部在词表内，OOV=0）
数字日期：2024年12月，公司营收达到4.2亿元 → 经 cn2an 转成中文读法后注音  （OOV=0）
混读无 en_callable：帮我 check 一下 latency → ㄅㄤ1/我3 ❓ ㄧ2ㄒ压4 ❓ ...  ❓ 不在词表 → 被静默丢弃
混读有 en_callable：                              → ... ʧˈɛk ... lˈAtᵊnsi ...               （OOV=0）
```

- **必须显式传 `en_callable`**（`KPipeline(lang_code='z', en_callable=...)`），否则英文词变成 `❓` 并被 `if c in m.vocab` **无警告丢弃**。
- `KPipeline` 对 `z` 按 **400 字符**切块，而中文约 **3.27 音素/字** → 300 字会产出 ~980 音素，**静默截断到 510**。语料生成必须**按音素数切句**（建议 ≤250，硬上限 510）。
- 长句 >83 音素会"抢拍"（rushing），官方补丁 `speed_callable`（≤83→1.0；83..183→线性降到 0.8；再乘 1.1），语料合成时要带上。

---

## 5. 技术路线对比与选择

### 5.1 Unsloth 能不能用（用户记忆的核对）

**结论：不能用于本任务的主体，只能当"造混读语料的 LLM 工具"。** 证据 [审计 `reference/research/unsloth.md`]：

- 本机确实装了 Unsloth（Studio 2026.11.4），但它 **darwin-arm64 的依赖替换成了 mlx / mlx-lm**，`FastLanguageModel.from_pretrained` 实测打印 `"Unsloth: Loading ... via mlx-lm"`——**走 MLX 而不是 PyTorch/MPS**。
- 官方 Requirements 页：Unsloth Core "Works on Linux and Windows"，"Apple/Silicon/MLX is in the works"。
- `FastModel` 要求 transformers `PreTrainedModel`；实测 `FastModel.from_pretrained("facebook/mms-tts-eng")` → `ValueError: Model type vits not supported.`。全包 grep `styletts|kokoro|vits|istftnet|hifigan` → 0 命中。
- Unsloth 的加速点（Triton RoPE/RMSNorm/SwiGLU/FlashAttn/fused CE、LoRA/QLoRA）与"8M 卷积+LSTM 声码器 + log-mel L1 + 多分辨率 STFT + GAN"**没有交集**；它也不提供 ONNX 导出/int8 量化。

> 正确的工具链就是论文作者用的：**PyTorch 2.14 + MPS → torch.onnx → onnxruntime int8**。MLX 也不需要。

### 5.2 三条蒸馏路线

| 路线 | 内容 | 训练机时（本机实测推算） | 风险 | 适用 |
|---|---|---|---|---|
| **R1 忠实复刻** | 照论文/README 从零跑：text 8k + decoder 60k + vhead 55k | 1.7 + 16 + 4 ≈ **22 h** | 中（vhead 从零训练作者自己也没端到端验证过） | 对照基线、复现论文数字 |
| **R2 热启动（推荐）** | 热启动 v1.3 两半 → text 8–10k 步 + vhead 20–30k 步（含 GAN） | **4–6 h** | 中低（主要是"中文特征域偏移"和"多音色代码"） | **主线方案** |
| R3 单教师兜底 | 只用 v1.1-zh（`zf_001` + `af_maple`），不做双教师 | 比 R2 更少（少一套英文语料） | 低 | 想最快看到中文效果时的 M0 演示 |

**推荐组合：先 R3 打通链路（M0，1 天）→ 再 R2 出正式版（M1–M4）→ R1 只在需要学术对照时跑。**

### 5.3 澄清两个容易误解的点

#### (a) "热启动" ≠ "跳过蒸馏"

R2 改的只是**权重初始化**，不改训练信号：

| 环节 | R1 从零 | R2 热启动 | 是否相同 |
|---|---|---|---|
| 教师合成 24k 句语料（dur/F0/N/512 维特征/波形） | ✅ 必须 | ✅ **照样必须**（这是蒸馏的全部监督信号） | 相同 |
| 学生每步损失（拟合教师 dur/F0/N/t_en + 声学重建） | ✅ | ✅ | 相同 |
| 两半拼装不联合训练、int8 导出 | ✅ | ✅ | 相同 |
| **第 0 步权重** | 随机 | **v1.3 的 201/202 + 139/139 个 key** | **唯一差别** |
| 跳过的是 | — | 解码器 60k 步"从噪声学出声码器基本功" | — |

这正是 v1.3 自己做的事（"started from v1.2 and trained further on Kokoro reading 12,000 sentences per new voice"），也是工业界标准做法。**中文仍然是从零学的**：73 行中文词嵌入是随机初始化，中文的声韵调、韵律、口音全部由中文语料的蒸馏过程学出来——热启动只是让"英文能力 + 通用声码器能力"不用重学一遍。

#### (b) v1.3 的印地/法/西能力怎么办

v1.3 的 8 个音色 = 8 行 style 向量 `[8,32]`（text 侧）+ `[8,16]`（解码器侧），**总共不到 400 个参数**，全语种共享同一套主干。所以三个选项：

| 方案 | 做法 | 体积 | 训练成本 | 风险 | 适用 |
|---|---|---|---|---|---|
| **A（推荐）只做中英** | `n_voices=2`：row0=`af_heart`(en)、row1=`zf_001`(zh)；导出 `voices=["af_heart","zf_001"]` | **仍 8.5 MB**（多两行 style 几乎不占空间） | 最低 | 放弃 hi/fr/es，但**语义干净**（不会留下"能出声但读不对"的残留音色） | 目标就是中英双语产品 |
| **B 保留全语种** | `n_voices=9`：row0–7 沿用 v1.3 的 8 行，row8 新增中文；训练混料里**必须加入 hi/fr/es 的复训语料**（每音色 1–2k 句做 rehearsal） | 仍 ~8.5 MB | 语料合成 **+3 门语言**（约 +9k 句 / +14 h 音频 / +2–3 h CPU），训练 +10–20% | 主干被中文特征拉动后，弱语言（尤其 Hindi）会回退；需按语言分别设门限 | 真的要做 5 语种产品 |
| C 保留 8 行但不复训 | 只训练 en/zh，却仍导出 8 个 voice 索引 | 8.5 MB | 最低 | **最差**：hi/fr/es 三个 style 行对应的主干已被改过，但没数据校正 → 输出可能"能发音但走调" | ❌ 不要 |

**代价对比的正确直觉**：体积从来不是约束（style 表可忽略），约束是**语料合成时间**和**多语言互相回退**。所以建议：
- **先按 A 做**，把中英做到最好（这是你的核心需求）；
- 之后若需要多语种，再按 B **加回 3 门语言 + rehearsal 混料**，扩充是乘法成本但对已有中英能力影响可控（v1.3 就是这么一步步加起来的）；
- 千万不要 C。

另外注意：**"中英混读"在 A 方案里已经包含**——中文音色（row1）的语料中有 4k 句混读句，同一个音色行就能读"帮我 check 一下 latency"；纯英文句子则由 row0 用 `af_heart` 音色朗读。两者是**两个音色**，不是一个音色硬转。<br>若你想要"中文音色说英文句子"（中式口音英文），只需把英文语料也放进 row1 的训练混料即可，不额外加参数。

---

## 6. 目标模型规格与验收标准

| 指标 | 目标 | 依据 |
|---|---|---|
| 参数量 | ≤ 8.0 M（text 4.23 M + decoder 3.65 M） | v1.3 = 7.88 M |
| 体积 | int8 单 ONNX **≤ 9 MB** | v1.3 = 8.46 MB |
| 采样率 / 接口 | 24 kHz；`input_ids[1,T] + speed[1] + voice[1] → waveform[1,S]` | 与 v1.3 契约一致 |
| 音色数 | 2（row0 英文 `af_heart`，row1 中文 `zf_001`），可扩到 N | v1.2/v1.3 机制 |
| 中文 CER | **≤ 8%**（主力 Paraformer-zh int8，Whisper large-v3 交叉；归一化后） | v1.3 多语种 CER 2–7% |
| 中文声调错误率 | **≤ 3%**（以教师 F0 为参考的逐字声调比较，见 §10） | 自定，倒字是中文 TTS 的硬伤 |
| 英文 WER | ≤ 教师 +2 pp（large-v3: 教师 2.7–3.0%） | v1.3 表 |
| 英文 UTMOS | ≥ 4.2（教师 4.52） | v1.3 英文 4.35–4.38 |
| 说话人相似度 | ≥ 0.90（Resemblyzer 余弦，对教师同句） | 论文 0.958 |
| 速度 | 单核 CPU **≥ 40× 实时** | v1.3 在 M4 Pro 62×，M1 Pro 折损 |
| 中英混读 | "帮我 check 一下 latency" 类句子可懂、切换边界自然 | 超越 v1.3 的句级单语言限制 |
| 人耳 | 无金属感/嗡嗡声（vhead 天然免掉相位滤波） | 论文 §7 教训 |

---

## 7. 代码改造清单（本项目的真实工作量）

以下按依赖顺序排列。`文件:行` 指 `vendor/paradee/training/scripts/`（已 clone 在 `vendor/paradee`）。

### 7.1 `gen_teacher.py` → `gen_teacher_multi.py`（约 150 行，1 人天）

| 现状 | 改法 |
|---|---|
| `DEV="mps"`、`lang_code="a"`、`af_heart`、`data/wikitext_sents.json` 全写死 | 加 `--repo --lang --voice --sents --out --voice-row --device --max-phon --en-g2p`；教师用 `KPipeline(lang_code=args.lang, repo_id=args.repo, device="cpu", en_callable=...)` |
| 每行不记录音色 | 每行加 `"voice": row`、`"lang": tag`、`"source": text` |
| 落盘 `d`（512×T fp16）但训练从不读 | **不落盘**（省 ~19% 磁盘） |
| `len(ps) > 400` 过滤 | 改为按音素切句：**单段 ≤ 250**，超长按标点切（硬上限 510）；`>83` 时套 `speed_callable` |
| 词表外符号静默丢弃 | **改成断言**：`bad=[c for c in ps if c not in m.vocab]; assert not bad`，并打印计数 |
| 波形来源不统一 | 直接 `--device cpu` **一遍合成**（§2.4），不再需要 `regen_audio.py` |

```python
# 核心片段（双教师 + 混读）
pipes = {
  "zh": KPipeline(lang_code='z', repo_id='hexgrad/Kokoro-82M-v1.1-zh', device='cpu',
                  en_callable=lambda t: next(KPipeline(lang_code='a', repo_id='hexgrad/Kokoro-82M-v1.1-zh').g2p(t))[1]),
  "en": KPipeline(lang_code='a', repo_id='hexgrad/Kokoro-82M', device='cpu'),
}
VOICE = {"en": ("af_heart", 0), "zh": ("zf_001", 1), "cs": ("zf_001", 1)}
def speed_callable(len_ps):            # 官方 zh 补丁
    speed = 0.8 if len_ps > 183 else (1 - (len_ps - 83) / 500 if len_ps > 83 else 1)
    return speed * 1.1
```

### 7.2 多音色训练循环（约 250 行，1.5 人天，**本方案最关键改动**）

- `train_text.py`：加 `--voices en_af_heart,zh_zf_001`；`collate()` 里 `voice = torch.tensor([r["voice"] for r in batch])`；三处 `model(...)` 调用补 `voice=voice`（`train_text.py:54,105,107`）。
- `train_vhead.py`：同上，`--voices` → `VDecoder(..., n_voices=len(V))`；`collate` 返回 6 元组加 voice（`train_vhead.py:35-41,127`）。
- `train_decoder.py`（**仅 R1 路线需要**）：`StudentDecoder` 的 `style` 是 `[1,16]`（`student_decoder.py:83`），要扩成 `[n_voices,16]` 并把 `forward` 改成 `self.style[voice]`。
- 学习率/步数：text 端 `--steps 8000 --bs 32 --lr 5e-4`（原样）；vhead `--steps 20000 --bs 16 --lr 2e-4`，GAN 阶段 `--mel-weight 3 --bs 8 --steps 10000`。

```python
# train_text.py collate 里
voices = torch.tensor([r["voice"] for r in batch], device=DEV)
pd, pF0, pN, pasr = model(ids, L, aln, voice=voices)   # 原来: model(ids, L, aln)
```

### 7.3 热启动加载器（约 40 行，0.5 人天）

```python
# scripts/hotstart.py
import torch, json
from student import TextStudent
from vhead import VDecoder

ZH = json.load(open("data/config_zh.json"))["vocab"]        # v1.1-zh 词表
EN = json.load(open("data/config_en.json"))["vocab"]        # v1.0 词表
SHARED_IDS = [i for i, ch in EN.items() if ZH.get(ch) == i]  # 实测 105 个

def load_text_side(path, preset="s+mlp", n_voices=2, rows=(0, 1)):
    ck = torch.load(path, map_location="cpu", weights_only=False)
    m = TextStudent(preset, n_token=178, n_voices=n_voices)
    sd = m.state_dict(); src = ck["model"]
    for k in sd:
        if sd[k].shape != src[k].shape:
            continue                      # 只有 style 会进这里
        if k.endswith(("word_embeddings.weight", "text_encoder.embedding.weight")):
            # 仅拷贝 105 个同 id 行；其余 73 行保持随机初始化
            sd[k][SHARED_IDS] = src[k][SHARED_IDS]
        else:
            sd[k] = src[k].clone()
    sd["style"] = src["style"][list(rows)].clone()   # (8,32) -> (2,32)
    m.load_state_dict(sd); return m
# VDecoder 同理：key 全一致，只切 style (8,16) -> (2,16)
```

### 7.4 导出、推理与部署（约 120 行，1 人天）

| 文件 | 改动 |
|---|---|
| `export_paradee_v1_2.py` | 直接用 `--voices af_heart,zf_001 --config data/config_zh.json`；**保证 `--voices` 顺序 == 训练时 style 行顺序**；保持内部张量名 `/Clip_output_0` 契约 |
| `config_zh.json` | 用 v1.1-zh 的 `vocab`（171 项）+ `n_token: 178` + `voices: ["af_heart","zf_001"]` + 每音色 `language` 字段 |
| `paradee/tts.py` | 加中文分支：`z` → `misaki.zh.ZHG2P` + `en_callable`；`LANGUAGES` 加 `"z": "zh"`；`VOICES` 加中文音色；发音符断言 |
| `eval/*` | `wer.py` 加 CER 分支；新增 `speaker_sim.py`；`onnx_eval.py` 补 `voice` 输入 |

### 7.5 评测脚本（约 150 行，1 人天）
中文 CER/声调错误率/说话人相似度/混读专项，见 §10。

> **合计：约 700 行、3–5 人天**（熟悉 PyTorch + 中文 TTS 的开发者）。这是本项目唯一的"硬工程"。

---

## 8. 数据方案

### 8.1 配比（总量 24,000 句 ≈ 36 h 音频）

| 桶 | 句数 | 教师/音色 | 作用 | 备注 |
|---|---|---|---|---|
| 纯中文 | 12,000 | v1.1-zh `zf_001` | 声韵调全覆盖（四声+轻声+儿化+多音字） | 与 v1.3 每新音色 12k 的量级一致 |
| 纯英文 | 8,000 | v1.0 `af_heart` | 承接 A 级英文能力 | 直接复用 `data/wikitext_sents.json` 的子集 |
| 中英混读 | 4,000 | v1.1-zh `zf_001` + `en_callable` | 句内 code-switching | 2,400 模板 + 1,600 LLM，见下 |
| held-out | 每桶 200 | 同上 | 永不进训练 | 沿用"shard 0 前 200 行"约定 |

**中文句源（四个 licensing-clean 池子；详见 `reference/research/data-eval.md` §A.2）**

| 优先级 | 来源 | 规模/形态 | License | 用法 |
|---|---|---|---|---|
| 主力 | **中文维基百科** `wikimedia/wikipedia`，config `20231101.zh` | 137 万行 / 1.72 GB / 6 个 parquet（**只下 126.8 MB 的 `train-00002` 就够 5k 句**）；每行是整篇文章（中位 6142 字）→ 必须自己切句 | CC BY-SA（站点 4.0 / dump 3.0）+ GFDL | 百科体、术语与数字多；需 `opencc t2s` 繁简统一 |
| 次选 | **中文维基新闻** `wikimedia/wikipedia` 之外的 Wikinews 类目，或新闻站公开 RSS | 短句多、最好清洗 | CC BY 4.0 / 站点条款 | 短句与陈述句韵律 |
| 补多样性 | **公版文学**（Wikisource：四大名著、民国前作品） | 对话、语气词、儿化、长句 | 公共领域 | 口语化韵律 |
| 口语域 | **AISHELL-3 转写文本** | 88k 条语料级转录 | Apache-2.0 | 短句、自然语速分布 |
| ❌ 不用 | THUCNews | — | **无明确 license** | — |

**清洗顺序（缺一不可）**：① 去 `#REDIRECT/{{}}/[[]]/<ref>/表格行/== 标题 ==`；② 去空括号与连续空格；③ 按 `。！？…；` + 右引号切句，中文引号内的句号不切；④ **繁→简** `opencc -c t2s`（整句转，避免多音字被逐词改读音）；⑤ 精确去重 + 3-gram MinHash；⑥ **长度 6–45 汉字**（>60 字 → >200 音素，教师会 rushing）；⑦ **多音字/数字/儿化专项抽样**：`行/重/了/的/和`、`一点儿/事儿`、日期百分比各留 50–100 句；⑧ **入库前对每句跑一次中文 G2P 自检**（多音字读音对照词典、`assert 无 OOV`），G2P 出错的句子直接丢——学生会照抄教师的错误。

**混读句构造**（公开语料没有可训练用的干净来源：SEAME 是普通话-英语但走 LDC 付费协议、CS-FLEURS `cmn-eng` 仅 1,321 句且 **CC BY-NC 4.0** 只能当评测参照 → **必须自己造**）：
- **2,400 条模板 + 1,600 条 LLM 生成**；8 个类别（开发/工程、AI/算法、办公/会议、手机/电商、金融/职场、校园/学术、医疗/健康、出行/生活），每类 30–80 个术语；同一模板最多用 3 次。
- 例：*"这个 PR 我下午再 review 一下，merge 之前记得把 debug 日志删掉。" / "帮我把这份 deck 的第三页改成最新数据，deadline 是明天中午。" / "训练的时候 batch size 设成十六，跑完记得存 checkpoint。" / "帮我 check 一下 latency，如果超过两百毫秒就先回滚。"*
- **四条硬 gate**：① 6–45 汉字且**英文占比 5–35%**（按 `len(latin)/len(all)`）；② 教师合成后 **3.2–6.8 字/秒**（超界说明抢拍或乱拼）；③ **ASR 回环**：Whisper large-v3 `language="zh"` 转写后中文 CER < 8% **且英文词召回 = 1.0**（专抓"把 latency 读成拉腾西"）；④ 3-gram 去重 0.6。英文词要覆盖句首/句中/句尾三种位置（韵律边界不同）。

### 8.2 目录与分片（沿用仓库格式 + 加字段）

```
data/teacher/en_af_heart/shard_0000.pt ...   # list[dict] 每 500 句一片
data/teacher/zh_zf_001/shard_0000.pt ...
data/teacher/cs_zf_001/shard_0000.pt ...
# 每条: {ids, dur, pred_dur, t_en(fp16), F0, N, audio(int16), ps, text, voice, lang}
```
磁盘：约 **10–12 GB**（不落 `d` 后）。`held-out = 每个桶 shard_0000 的前 200 行`。

### 8.3 合成耗时
CPU 实测 **5–7.5× 实时**（长句纯合成 7.5×；含 G2P 逐句 2.7×）→ 34–38 h 音频：单进程 **6–8 h**，**3–4 进程并行 ≈ 2.5–4 h**（过夜）。分片可断点续跑（`shard_*.pt` 存在即跳过）。

---

## 9. 训练执行计划（R2 主线）

### 9.1 前置（M0，半天）
```bash
cd vendor/paradee/training && uv sync            # 已完成（torch 2.14.0 / kokoro 0.9.4）
uv pip install --python .venv/bin/python "misaki[zh]"
uv pip install --python .venv/bin/python \
  https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl
# 坑 1：misaki 的 spacy 自动下载会装进 $CONDA_PREFIX（本机 miniconda3），必须手动装进 venv，否则 en G2P 报 E050
# 坑 2：~/.zshrc 的 HF_ENDPOINT=hf-mirror.com 会让 huggingface_hub>=1.x 的 snapshot_download 报错；
#       Kokoro/v1.3 权重已在本地缓存，跑训练前 export HF_HUB_OFFLINE=1 即可
# 坑 3：espeakng-loader wheel 自带 dylib，无需 brew 装 espeak-ng；但 `import kokoro` 强依赖它（不能省）
```

### 9.2 分阶段命令（改造后）

```bash
# ① 语料（三遍，CPU，可并行；--out 决定目录）
uv run python scripts/gen_teacher_multi.py --lang z  --repo hexgrad/Kokoro-82M-v1.1-zh --voice zf_001 \
    --sents data/zh_sents.json  --voice-row 1 --out data/teacher/zh_zf_001 --device cpu
uv run python scripts/gen_teacher_multi.py --lang a  --repo hexgrad/Kokoro-82M      --voice af_heart \
    --sents data/en_sents.json  --voice-row 0 --out data/teacher/en_af_heart --device cpu
uv run python scripts/gen_teacher_multi.py --lang z  --repo hexgrad/Kokoro-82M-v1.1-zh --voice zf_001 \
    --sents data/cs_sents.json  --voice-row 1 --en-g2p --out data/teacher/cs_zf_001 --device cpu

# ② 文本端（热启动 + 双音色，约 1.5–2 h）
uv run python scripts/train_text.py s+mlp --steps 10000 \
    --voices en_af_heart,zh_zf_001 --data-roots data/teacher \
    --init-hot hf/paradee13/text_side.pt --tag _zh_en

# ③ 解码器（热启动 v1.3 的 vhead，跳过 v1.0 的 16 h 谱损失阶段）
uv run python scripts/train_vhead.py --head v2 --dim 160 --blocks 4 --fine-stft \
    --harm-weight 2 --mod-weight 5 --shards 999 --bs 16 --steps 20000 --eval-every 5000 \
    --voices en_af_heart,zh_zf_001 --init-from hf/paradee13/decoder.pt \
    --trunk hf/paradee13/decoder.pt --tag _zh_en_full
uv run python scripts/train_vhead.py --head v2 --dim 160 --blocks 4 --fine-stft \
    --harm-weight 2 --mod-weight 5 --shards 999 --gan --mel-weight 3 --bs 8 --steps 10000 \
    --voices en_af_heart,zh_zf_001 --init-from checkpoints/vh_zh_en_full/last.pt --tag _zh_en_gan

# ④ 导出 int8（1 分钟）
uv run python scripts/export_paradee_v1_2.py checkpoints/vh_zh_en_gan/last.pt \
    --text checkpoints/text_s+mlp_zh_en/last.pt --config data/config_zh.json \
    --voices af_heart,zf_001
```

### 9.3 超参要点（相对论文的调整）
- **F0 损失加权 1.5–2×**：中文是声调语言，`train_text.py:56` 里 `l_f0/100` 的归一化系数建议改成可配 `--f0-weight 1.5`。
- **`--asr-weight 1.0` 保持**（特征监督是论文的核心结论，不能换成音频损失）。
- **弱侧过采样**：若英文（或中文）评测落后，末轮按 v1.3 做法对该桶 2–3× 过采样。
- **步数**：text 8–10k；vhead 20k + GAN 10k（热启动下，v1.3 也只用"12k 句/音色 + 继续训练"的量级）。
- **冻结策略（可选）**：热启动后的前 2k 步只训 style 行 + head 输出层（`--freeze-trunk 2000`），避免中文特征域偏移把英文能力带崩。
- **禁止**：text 端用"过教师解码器的音频损失"训练（论文实测 4.52→3.78 的翻车点）；把 style 做成常量以外的形状（会破坏 ONNX 契约）。

---

## 10. 评测方案（中文是新写的重点）

> 本机网络有两个硬坑（实测）：① `~/.zshrc` 里 `HF_ENDPOINT=https://hf-mirror.com` 会让 `huggingface_hub>=1.x` 的 `snapshot_download()` 报 `FileMetadataError`；已缓存的模型加 **`HF_HUB_OFFLINE=1`** 可正常用，新权重一律 **`curl` 从 mirror/GitHub Releases 落到 `~/models/` 并传本地路径**。② `torch.hub.load` 拉 UTMOS 在本网络 **不可用**（raw.githubusercontent 1.9 KB/s）→ 改用 ONNX 版。详见 `reference/research/data-eval.md` §B.0。

| 维度 | 工具（本机可跑） | 实测/预算 | 阈值 |
|---|---|---|---|
| 英文 WER | **mlx-whisper large-v3 fp16**（权重 3.08 GB，curl 自 mirror）+ Whisper base 作 v1.3 口径对照 | large-v3 的 M1 Pro RTF **待实测**（权重下载中）；预算 2 音色×200 句 30–70 min | ≤ 教师 +2 pp（large-v3 教师 2.7–3.0%） |
| **中文 CER（主力）** | **sherpa-onnx + Paraformer-zh int8**（234 MB，仅需 onnxruntime） | **实测：纯中文 5 句 CER = 0.00%，RTF 0.016**（≈60× 实时） | ≤ 8% |
| 中文 CER（第二意见） | Whisper large-v3 `language="zh"`；或本机已缓存的 **LFM3-Audio-2B-MLX-4bit**（§15） | 与主力偏差 ≤2 pp | 交叉一致 |
| 混读 | Paraformer 对句内英文很差（实测 15.15% CER）→ **Whisper 转写 + 英文词 recall 单独算** | — | 英文词召回 = 1.0，中文 CER < 8% |
| 自然度 | `utmos22_strong.onnx`（411 MB，`TigreGotico/utmos-onnx`）；NISQA 作第二指标 | **实测 0.23–0.34 s/条 → 200 条约 110 s** | 英文 ≥4.2；中文**仅相对**比较（v1.3 明确说 UTMOS 主要用英文评分训练） |
| 说话人相似度 | **3D-Speaker CAM++ ONNX**（28 MB）或 Resemblyzer | 200 句 <2 min；实测同人异句 0.91–0.93、跨人 0.325 | ≥0.90，并报教师自相似基线 |
| 节奏/韵律 | DTW log-mel（仓库 `common.compare`） | 已有 | ≤0.40（>0.4 人耳可辨；教师自比 0.09） |
| **声调错误（倒字）** | **ASR 测不出声调**（输出是无调汉字）。用**教师 F0 作参考**：语料分片里已存教师 `F0/pred_dur`，按音节取 F0 三/五点斜率，与教师同字轮廓比对；辅以 `pypinyin` 无声调/带调两级 CER | 纯 Python，分钟级 | 声调不一致率 ≤3%，人耳抽检 50 句 ≤1% |
| 多音字专项 | 50 句定集（`行/重/了/的/和/长/发`），人工确认 G2P 与读音 | — | 全对 |
| 人耳 | 每轮盲听 ≥20 句 + 100 句混读听切换边界 | 必须 | 无嗡嗡声/金属感、无吞字 |

**中文 CER 归一化（必须自己写；仓库 `wer.py` 的 `[a-z0-9 ]` 会把汉字全删成空串）**：
```python
import re, opencc
cc = opencc.OpenCC("t2s")
def norm_zh(s):
    s = cc.convert(s).lower()
    return re.sub(r"[\s，。、！？；：“”‘’（）《》【】…—·,.!?;:\"'()\[\]-]", "", s)
# jiwer 的 tokenizer 按空格切 → 中文必须先 list(s)，或直接用字符级 Levenshtein
```
**三条实测纪律**：① **必须逐句解码**（88.9 s 整段一次解码 CER 20.5%，同样的 6 句逐句解码 3.2%）；② **归一化不是可选项**（whisper-small 同一批音频：原始 CER 33.3% → 归一化后 7.05%）；③ 中文 CER **用 Paraformer**、英文词召回**用 Whisper**，两者不可互换。

> 论文教训：UTMOS 对 2–8 kHz 嗡嗡声几乎不敏感（只差 0.13），**最终裁决必须靠人耳**。
> 一轮全量评测（2 音色 × 200 句）约 **45–90 min**，瓶颈是 Whisper；提速办法：Whisper 只跑中英各 1 个音色，其余音色只跑 UTMOS/CAM++/CER。

---

## 11. 导出与部署

### 11.1 ONNX 契约
`input_ids int64[1,T≤512]`（首尾各一个 0 pad）+ `speed float32[1]` + `voice int64[1]` → `waveform float32[1,S]@24kHz`；时长张量 `/Clip_output_0` 保留（`with_timestamps` 依赖它，属隐性契约）。

### 11.2 量化
仅 **权重** int8（每输出通道 + fp16 scale），其余 fp16；**Snake 激活参数保持 fp32**（量化会把小值舍入成 0 → NaN）；STFT 用 Paradee 自带 `ConvSTFT`，不要用 Kokoro 的 `CustomSTFT`（差 ~0.5 UTMOS）。导出后自检 ONNX vs PyTorch 输出一致，再测 int8 质量与单线程 RTF。

### 11.3 中文 G2P 的端上落地（**项目第二大风险**）
| 方案 | 做法 | 工作量 | 评价 |
|---|---|---|---|
| **P1 Python 服务/桌面** | 直接 `misaki[zh]` + `misaki[en]`（训练期同版本锁死） | 0.5 天 | ✅ 推荐，WER 不会因 G2P 不一致崩掉（论文：2%→31%） |
| P2 原生 App 内嵌 | 打包 Python 或 C++ port | 3–5 天 | 可行 |
| P3 浏览器/JS | misaki-zh 移植：jieba-wasm + pinyin-pro + 拼音→注音映射 + PaddleSpeech 变调规则 | 1–2 周 | 可做但贵；`web/misaki.js` 只有英文 |
| P4 预音素化 API | 服务端出 `input_ids`，端侧只跑 8.5 MB ONNX | 1 天 | 折中，离线场景不适用 |

**许可注意**：`espeak-ng-data` 是 GPL-3.0；纯中文推理可以完全绕开 espeak（`misaki.zh` 只依赖 jieba/pypinyin/cn2an，均为 MIT/Apache），但 `import kokoro` 会因 `misaki.espeak` 顶层 import 而强制要求它。上游有未合并分支 `g2p-without-espeak`（v1.3.1）正是为此。若产品闭源分发，**部署端不要带 espeak**，用纯中文 G2P + misaki 词典处理英文。

---

## 12. 风险矩阵与阶段门

| # | 风险 | 概率 | 影响 | 检测 | 缓解 / 回退 |
|---|---|---|---|---|---|
| 风1 | 多音色训练代码写错（voice 张量没进 loss / style 行不更新） | 中 | 高（两音色串味） | 训练 1k 步后检查 `style` 两行梯度范数 >0 且互不相等；用同一句文本切换 voice 听差异 | 代码评审 + 单测：`voice=0/1` 输出应不同 |
| 风2 | **中文特征域偏移**（v1.3 decoder 见过的是 v1.0 特征，v1.1-zh 特征略有偏移） | 中 | 中（音质/相似度下降） | 前 2k 步 DTW 曲线；zh/en 分开报告 | 前 2k 步冻结 trunk 只训 head/style；或回退 R1 从零训 decoder（+16 h） |
| 风3 | 中文声调/倒字 | 中高 | 高（不可接受） | 声调错误率（§10） | F0 损失加权 1.5–2×；增加中文句数与步数；必要时 text 端换 `m+mlp`（但会到 11 M，**不做**）→ 改为加步数 |
| 风4 | 双教师特征冲突 | 中低 | 中 | 分语言 DTW/UTMOS 对比 | 回退到「单教师」方案 B（`af_maple` 唱英文）；或英文改用 v1.1-zh 的 `af_sol` |
| 风5 | 长句 rushing / 510 截断 | 高（若不处理） | 中 | 合成时长/字数比异常、句尾吞字 | 按音素切句 ≤250 + `speed_callable` |
| 风6 | 词表 OOV 静默丢弃 | 高（若不处理） | 高（中英混读变哑） | `assert not bad` + 统计 | 生成期硬断言；部署期同样断言 |
| 风7 | 热启动后英文能力回退（灾难性遗忘） | 中 | 中 | 每 2k 步跑英文 WER | 混入 35% 英文语料；末轮英文过采样；冻结策略 |
| 风8 | int8 量化掉点/NaN | 低 | 中 | fp32 vs int8 UTMOS/CER | 只量化权重、Snake fp32（仓库已处理） |
| 风9 | 部署端 G2P 与训练不一致 | 中 | 高（WER 2%→31%） | 金句集逐句比对 phonemes 字符串 | 锁 misaki/kokoro 版本；端侧同一套代码；CI 回归 |
| 风10 | 教师本身质量不足（zh 音色无官方评级） | 中 | 高（上限=教师） | 先做音色 A/B：8 个候选 `zf_*` 各 20 句，听 + CER + F0 稳定性 | 换音色；必要时换教师（代价高） |
| 风11 | 磁盘/内存不够 | 低 | 低 | `df -h`、训练常驻约 5–6 GB | 不落 `d`；语料 10–12 GB，剩 80 GB |

**阶段门（每关不过就停，不要硬推）**
- **G0（半天）**：环境 + 中文 G2P + 教师单句合成 + 词表断言 + 100 句语料。门：OOV=0、音频听感正常。
- **G1（1 天）**：text 端训完。门：`dur_mae < 15 ms`、`f0_rmse` 合理、经教师解码器 DTW ≤0.6。
- **G2（1 天）**：vhead 训完。门：DTW ≤0.40；英文 UTMOS ≥4.2；听感无嗡嗡声。
- **G3（1 天）**：拼装评测。门：中文 CER ≤8%、声调错误 ≤3%、英文 WER ≤教师+2pp、混读可懂。
- **G4（0.5 天）**：int8 导出 + 部署联调。门：体积 ≤9 MB、单核 ≥40× 实时、ONNX vs PyTorch 一致、端侧 G2P 金句比对通过。

---

## 13. 时间与算力预算

| 阶段 | 内容 | 机时 | 人日 |
|---|---|---|---|
| M0 | 环境 + G2P + 教师验证 + 100 句试合成 | 0.5 h | 0.5 |
| M1 | 代码改造（语料/训练/热启动/导出/评测） | — | **3–5** |
| M2 | 语料合成 24k 句（CPU 多进程，可过夜） | **2.5–8 h** | 0.5 |
| M3 | 文本端训练 10k 步 | **1.5–2 h** | 0.2 |
| M4 | vhead 热启动 20k + GAN 10k | **3–4 h** | 0.2 |
| M5 | 评测（中英 + 混读 + 人耳）迭代 2–3 轮 | **2–6 h** | 1–2 |
| M6 | int8 导出 + 部署联调 | 0.5 h | 1 |
| **合计** | | **约 1.5–2 天机时**（含过夜） | **6–9 人日** |

对比：R1 忠实复刻只多 decoder 的 ~16 h 机时，工程改动相同；所以**先 M0–M2 打通，再决定走 R2 还是 R1**。

---

## 14. 对旧方案（`paradee_zh_en_distillation_plan.md`）的勘误

| # | 旧说法 | 实测/源码结论 |
|---|---|---|
| 1 | 硬件按 "M4 Pro 24 GB" 估算 | 实机是 **M1 Pro 32 GB**；单步耗时见 §2.3，decoder 阶段比旧方案估计更贵（50k 步 ≈13.7 h），但 head 很便宜 |
| 2 | "官方 Paradee 权重不能直接换词表复用，跨词表只迁移非 embedding" | **偏悲观**：105 个符号 id 完全相同、0 冲突；热启动只需跳过 9 行嵌入 + 切 style 行（§4.2/4.3，已在真实权重上验证 201/202、139/139） |
| 3 | "加语言不加参数，只要教师能说该语言" | 对 v1.3（同一教师加音色）成立；**对中文不成立**——必须换教师（v1.1-zh），词表语义有 9 个槽位被复用，所以必须做行级过滤 |
| 4 | "换 v1.1 head 免掉相位滤波器" | 正确；但需补充：**vhead 从零训练未经端到端验证**（README 明说），必须热启动或先跑 v1.0 trunk |
| 5 | 语料合成"GPU 上合成 + CPU 重渲染" | 本机实测 **CPU 7.5× 实时、MPS 4.5×（反而更慢）**，直接一遍 CPU 合成即可，省掉一倍机时 |
| 6 | 依赖清单 `uv sync` + `misaki[zh]` | 还差 `spacy en_core_web_sm`，且 misaki 的自动下载会装进 `$CONDA_PREFIX`（本机 miniconda3）→ 必须手动装进 venv，否则英文 G2P 报 `E050` |
| 7 | 未提及 `KPipeline` 按 400 字符切块导致 >510 音素静默截断 | 已补（§4.4），中文 300 字≈980 音素，必须自己按音素切 |
| 8 | "UTMOS 对中文只作相对参考" | 正确，补充用 LFM3-Audio / SenseVoice 做 CER 交叉验证（§10） |
| 9 | 未评估 Unsloth 是否适用 | 已补（§5.1）：**不适用**，仅可当混读语料生成器 |

---

## 15. 关于 LiquidCodec / LFM3-Audio（用户提供的线索）

帖子（`x.com/liquidai/status/2120947649994228088`，2026-11-12）：Liquid AI 发布 **LiquidCodec**，~74M 流式音频 codec，驱动 LFM3-Audio-2B / LFM3-Omni-2B；单核 CPU（M4 Max）编码 ~361× 实时、解码 ~87× 实时；每 80 ms 语音用 12 个离散 token。配套模型卡显示：LFM3-Audio-2B 支持 18 种语言（含中文）的 ASR/TTS/翻译，英文 TTS 的 UTMOSv2 为 **3.83**。

对本站任务的价值判断：

| 用途 | 结论 |
|---|---|
| 当**教师**来蒸馏 Paradee | ❌ 不行。Paradee 方法依赖教师的中间量（dur/F0/N/512 维特征）；codec-LM 只给离散 token，且 2B 参数、英文 TTS 质量 3.83 低于 Kokoro 4.52 / Paradee 4.41 |
| 替代路线：codec-LM 端侧 TTS | ⚠️ 可行但违背目标：2B 模型 vs 8M 目标（大 ~250×），本机已有 MLX 4-bit 可试听，适合"先有个能用的中英 TTS demo"，不适合"8M 单文件离线" |
| **中文 CER 的独立 ASR 交叉验证** | ✅ **推荐**。本机已缓存 `LiquidAI/LFM3-Audio-2B-MLX-4bit`，用 `mlx-vlm` 本地跑 "Perform ASR in Chinese."，与 Whisper large-v3 互校（Whisper 中文有插入/幻觉倾向），零额外下载 |
| 速度基准参考 | ✅ 87× 实时解码（M4 Max）是很好的"同类系统"参照系；Paradee 目标 40–62× |
| 语料压缩（可选） | ⚠️ 理论可行：12 tok/80 ms ≈ 150 tok/s ≈ 300 B/s，比 int16 PCM(48 KB/s) 小 ~160×，可把 38 h 语料压到 ~40 MB；但解码 87× 实时仍要额外算力、且引入有损目标，**不建议**（磁盘 80 GB 富余） |

**结论：不要因为它改变主线**；把它当 §10 评测环节的一个中文 ASR 裁判即可。（模型许可为 LFM Open License v1.0，仅评测用无碍。）

---

## 16. 接下来 48 小时行动清单

1. **确认音色**（0.5 h）：`zf_001`、`zf_002`、`zf_003`、`zf_017`、`zf_021`、`zm_010` 各合成 20 句 → 听 + CER + F0 稳定性，定 1 个中文音色（默认 `zf_001`）。
2. **写 `gen_teacher_multi.py`**（0.5–1 天）：先只做中文 500 句（`--device cpu`），跑通"断言无 OOV → 落盘 → 听音频"。
3. **写多音色训练补丁 + 热启动加载器**（1–1.5 天）：先用 500 句语料训 200 步，验证 loss 下降、两个 style 行都在更新、热启动权重被正确加载。
4. **决定 R2 vs R1**：若 500 句小规模上 DTW 与听感正常 → 走 R2；若中文听感明显不对 → 先跑 R1 的 decoder 阶段定位问题。
5. **中文语料落地**（与 2/3 并行）：按 §8.1 选源、清洗、生成混读 3k 句。
6. **开跑**：语料合成（过夜）→ text 端 → vhead → 评测（G1–G3）。

---

## 附录 A：本机实测原始数据（可复现）

脚本：`.tmp/bench/{mps_bench.py, mps_ops.py, bench_paradee.py, teacher_bench3.py, pipe.py, hotstart.py, vocab_overlap.py}`

```
MPS: matmul 4096^3 fp32 3.41 TFLOPS (40.3 ms); fp16 3.17 TFLOPS; bf16 OK
     conv1d [16,256,1200]k3 1.82 TFLOP/s; [16,128,2400]k11 1.79; [8,512,1200]k3 1.90
     LSTM(3xbi192) B16 T200 fwd+bwd 626 ms; stft/istft/polar/convT OK; float64 不支持
TextStudent s+mlp 4.23M  bs32 T120 fwd+bwd 760 ms/step
StudentDecoder A 3.85M   bs16 seg64 fwd+bwd 986 ms/step
VDecoder(v2)   3.65M     bs16 seg64 fwd+bwd 222 ms/step
教师 Kokoro-82M-v1.1-zh zf_001：CPU 短句含 G2P 2.74x / 长句纯合成 7.5x（data-eval 实测）/ MPS 4.5x（更慢）
评测栈实测：sherpa-onnx Paraformer-zh int8 纯中文 CER 0.00%、RTF 0.016；
            整段 88.9s 解码 CER 20.5% vs 逐句 3.2%（必须逐句）；Paraformer 混读句 CER 15.15%
            3D-Speaker CAM++ 同人异句 0.913/0.933、跨人 0.325
            UTMOS(ONNX) 0.23–0.34 s/条（200 条约 110 s）；whisper-small 原始 CER 33.3% → 归一化 7.05%
            未完成项：whisper large-v3 的 M1 Pro RTF 尚未实测（权重下载中止，代码与 API 坑已记录）
词表：v1.0=114 符号，v1.1-zh=171 符号，同符号同 id 105，同符号异 id 0，v1.0 专属 9，v1.1-zh 新增 66
英文 3000 句：58 个不同符号，中文词表 OOV 0（0/337,257）
热启动：text_side 201/202 key 同 shape（仅 style 8->2）；decoder 139/139 key 同 shape（仅 style 8->2）
```

## 附录 B：词表示例（v1.1-zh）

| 组 | 例子 | 数量 |
|---|---|---|
| 标点/空格 | `; : , . ! ? / — … " ( ) " " ' '` | 15 |
| 声调数字 | `3`=169 `5`=170 `1`=171 `2`=172 `4`=173（无 0 声 → 轻声用 5） | 5 |
| 注音声母 | `ㄅ ㄆ ㄇ ㄈ ㄉ ㄊ ㄋ ㄌ ㄍ ㄎ ㄏ ㄐ ㄑ ㄒ ㄓ ㄔ ㄕ ㄖ ㄗ ㄘ ㄙ` | 21 |
| 注音韵母 | `ㄚ ㄛ ㄜ ㄝ ㄞ ㄟ ㄠ ㄡ ㄢ ㄣ ㄤ ㄥ ㄦ ㄧ ㄨ ㄩ ㄭ` | 17 |
| 合体韵（借汉字表示） | 十=apical-i、月=üe、压=ia、言=ian、阳=iang、要=iao、阴=in、应=ing、用=iong、又=iou、中=ong、穵=ua、外=uai、万=uan、王=uang、为=uei、文=uen、瓮=ueng、我=uo、元=üan、云=ün | 21 |
| 儿化 | `R` | 1 |
| 英文 IPA | 与 v1.0 完全相同的 58 个符号（含 `ˈ ˌ ʧ ʤ A I O Q T W Y` 等） | 91 中含 58 |
| 空槽 | id 0(pad)、8、26、27、28、29、174 | 7 |

## 附录 C：证据与文件索引

| 内容 | 路径 |
|---|---|
| 上游代码（v1.3） | `vendor/paradee/`（`training/README.md` 136 行是权威命令表） |
| 训练环境（已 synced） | `vendor/paradee/training/.venv`（torch 2.14.0, kokoro 0.9.4） |
| v1.3 发布权重 | `hf/paradee13/{text_side.pt,decoder.pt,config.json}` |
| 两份教师 config | `hf/koko10_config.json`、`hf/koko11zh_config.json` |
| 审计报告 | `reference/research/{repo-audit,kokoro-zh,unsloth,data-eval}.md` |
| 论文（已转 MD） | `reference/Paradee- Distilling Kokoro-82M into an 8M-Parameter Single-Voice Text-to-Speech Model.pdf.md` |
| 旧方案（已被本文取代） | `reference/paradee_zh_en_distillation_plan.md` |
| 实测脚本 | `.tmp/bench/` |
