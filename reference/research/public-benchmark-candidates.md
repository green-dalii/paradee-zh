# 公开基准第 2 轮：系统选择与预注册（2026-12-01）

> 单一职责：回答「**第 2 轮横向表里放谁、为什么是它、跑之前把口径写死**」。
> 结果是 [public-benchmark.md](public-benchmark.md) §8 追加；句子表仍是
> `release/benchmarks/eval_set.jsonl`（400 句不变，所以新旧行可直接比）。

---

## 0. 为什么有第 2 轮

第 1 轮（2026-12-01 上午）只有三行：ours / Kokoro / Piper。用户三点质疑全部成立：

1. **Piper 不是"小体积双语 TTS"**：一个音色一种语言，中文只有 `huayan` 一个说话人，
   前端是 espeak-ng（无分词、无多音字、无变调、无儿化），且中文音色是**从英文 lessac 微调**、
   训练数据许可 **Unknown**。它只能当"VITS + 弱前端"基线，不能当"小体积 SOTA"。
2. **Kokoro 那行不是原始 v1.0**：中文/混读用 `Kokoro-82M-v1.1-zh`（音色 `zf_023`），
   英文用 `Kokoro-82M` v1.0（`af_heart`）；两份权重各 312.1 MB。标签写成 "Kokoro-82M" 会被
   读成"原始 v1.0 也会中文"，而 v1.0 根本不会中文。**必须注明 checkpoint 与音色。**
3. **只支持英文的系统没有比较意义**：本项目目标是"小体积**中英** TTS"，
   phonon-31m / pocket-tts 一类英文-only 系统一律不进表。

同时更正上一版调研里的两条事实错误（都写在这里留痕）：

| 上一版说 | 事实 |
|---|---|
| ZONOS3-Mini「没有 CPU 路径」 | **错**。`servers/ggml` 是 C++/ggml，支持 CPU/Metal，运行时不需要 Python；自带 2 个中文音色（Meilin/Haoran）与 9 个英文音色，不需要参考音频 |
| MeloTTS「HF 上没有官方权重」 | **错**。`myshell-ai/MeloTTS-Chinese`（198.1 MB，MIT）与 `MeloTTS-English-v3` 都在 HF |

## 1. 选择方法

入口：HF 模型列表 `pipeline_tag=text-to-speech`、`num_parameters ≤ 1B`、按 trending 排序取前 100。
再过五条硬条件（任一不满足即淘汰）：

1. **中文可用**（本项目是中文项目；英文-only 一律不进表）。
2. 能在本机 **CPU 离线**跑（不依赖 GPU、不依赖云）。
3. **不需要参考音频**（零样本克隆会把"音色选择"变成额外变量）。
4. 许可允许公开发布对比数字。
5. 有确定的安装路径（pip / wheel / ONNX），可复现。

## 2. 候选评估

### 2.1 入选

| 系统 | 参数 | 权重 | 语言 | CPU 路径 | 许可 | 入选理由 |
|---|---|---|---|---|---|---|
| **MeloTTS-Chinese + MeloTTS-English-v3** | ≈49.5 M/模型 | 198.1 MB ×2 | 中 + 中英混读 + 英 | torch CPU | MIT | 主流（2.2 万下载）、小、CPU 实时、官方称中文模型支持中英混读 |
| **PrimeTTS v2.1** | 37.9 M | 111.5 MB ONNX | 中文（台湾腔）+ 英 + 句内混读 + 实体规范化 | onnxruntime CPU | Apache-2.0 | **唯一同能力同量级**（4.8× 我们）：也做混读、也读号码/日期/价格 |
| **ZONOS3-Mini**（阶段 B） | 100 M 激活（MoE）/ 总权重约 0.4 B | CPU 包 ≈1.11 GB | 43 语含中英，内置中文音色 | C++/ggml，CPU/Metal | Apache-2.0 | 最火的一个（HF 687 赞）；回答"为什么不用 ZONOS3-Mini" |
| **Qwen3-TTS-0.6B**（阶段 B） | 0.9 B | 2,378 MB | 中 + 英 + 8 语 | Transformers CPU（待验证） | Apache-2.0 | 当代主流开源小 TTS 的上限参照 |
| **PrimeTTS v1b**（可选） | 5.0 M | 19.2 MB | 同上 | onnxruntime CPU | Apache-2.0 | 唯一比我们更小的双语音色：回答"8 M 是否必要" |

基线（保留）：本模型、Kokoro 教师组合、Piper（VITS + espeak）。

### 2.2 淘汰（附理由，避免"为什么没试 X"）

| 系统 | 为什么不进表 |
|---|---|
| phonon-31m / pocket-tts | **只支持英文**（用户明确要求排除） |
| CosyVoice3-0.5B | 9.08 GB + 参考音频 + 重依赖（pynini 类），装环境就要 2–3 天，收益与 Qwen 重复 |
| OmniVoice | 权重 **CC-BY-NC** + 需要参考音频；可在后续以"非商用参照"单列 |
| F5-TTS / Spark-TTS | CC-BY-NC / CC-BY-NC-SA + 零样本克隆 |
| IndexTTS-2 | 许可不明 + 需 GPU |
| Zyphra/ZONOS3-Mini 的完整 gguf 目录 | 9.3 GB 含完整解码器与教师模型；CPU 部署只需 1.11 GB 子集 |
| Piper x_low | 同一 espeak 前端，只改数字不改结论；文档注明存在即可 |

## 3. 预注册口径（跑数之前写死）

1. **原始文本输入**：不借我们的 `normalize_text`、不借我们的音素串。前端能力就是被测项。
2. **各自文档默认路径 + 各自最好的中文音色**（和本项目用 `zf_023`+`af_heart` 同理）：
   - MeloTTS：`language='ZH'` / `'EN'`，speaker `ZH` / `EN-US`。
   - PrimeTTS：`v21_mbistft_16k`，`sid=0`（Xinran，官方旗舰音色）。
3. 同一 400 句、同一 ASR、同一 UTMOS 调用、同一机时窗口。
4. `cs` 桶只有原生支持才算；否则 `n/a` + 理由。**不许记 0，不许记 FAIL。**
5. 输出采样率不做预重采样（仪器自己重采样到 16 kHz）。
6. 随机系统每句渲染一次，不挑样本。
7. **两处已声明的适配器偏差**（都只改运行配置，不改算法；逐句输出可复核）：
   - PrimeTTS：`G2PWConverter.num_workers = 0`。默认值 2 在 macOS 上每次调用要 spawn
     进程池，实测 **8.0 s/句**；改成 0 后 **20–190 ms/句**，同一模型同一 batch 语义。
     默认路径的 8 s 也会记录在案，不藏。
   - MeloTTS：`torch.backends.mps.is_available = lambda: False`。它的 BERT 分支硬编码
     "有 MPS 就用 MPS"，与 `device='cpu'` 冲突直接报错（`Placeholder storage has not been
     allocated on MPS device`）。关掉 MPS 检测即走它的 CPU 路径。
8. 每个新数字必须能指向 `release/benchmarks/results/<system>.jsonl` 的一句一行。

## 4. 中止规则（预注册）

| 系统 | 中止条件 | 记录方式 |
|---|---|---|
| MeloTTS | 装不上 / 逐句崩溃 >2/20 | 该列 `n/a`，原因写本文件 |
| PrimeTTS | 前端崩溃 >2/20；或简体中文无法过 bopomofo | 同上；必要时只报其自带 zh-TW 评测集（单列，不混主表） |
| ZONOS3-Mini | 编译失败超过 1 天 → 退 MLX server → 仍失败 | `n/a` + 原因 |
| Qwen3-TTS | 10 句冒烟 CPU RTF < 1/20 实时或 OOM | `n/a` + 原因 |

## 5. 体积口径（四列，全部可复测）

| 列 | 定义 |
|---|---|
| 参数 | 权重张量个数；MoE 另注激活参数 |
| 权重 | 磁盘上的模型文件 |
| 运行时 | 权重 + 必需前端数据（词典/发音表/音色嵌入）+ 推理引擎库，即设备上必须存在的文件 |
| 安装 | 全新环境 `du -sh`（venv + 模型 + 数据） |

`scripts/bench_size.py` 逐系统测量并写 `release/benchmarks/sizes.json`，表与文档只引用它。

> 这张表会暴露我们的"8.46 MB"是**权重口径**：按"运行时 / 安装"算，我们会被 onnxruntime、
> jieba/pypinyin 数据、英文前端（spaCy + `en_core_web_sm`）拉到几百 MB 量级。
> README 与模型卡必须写成「权重 8.46 MB / 安装 X MB」，不能只写 8.46 MB。

## 6. 已完成的冒烟读数（2026-12-01，M1 Pro，CPU）

| 系统 | 加载 | 合成 RTF | 前端 | 峰值 RSS | 备注 |
|---|---|---|---|---|---|
| MeloTTS ZH | 1.5 s | **3.6–5.6×** 实时 | BERT（ZH 用 `bert-base-multilingual-uncased`） | 待测 | 44.1 kHz；首句冷启动 0.14× |
| MeloTTS EN | — | **5.6×** 实时 | BERT（`bert-base-uncased`） | 待测 | 44.1 kHz |
| PrimeTTS v2.1 | — | **29–32×** 实时 | g2pw BERT（`bert-base-chinese`）+ g2p_en | **1.89 GB** | 16 kHz；G2P 20–190 ms/句（`num_workers=0`） |

两个系统都真实出声、都过 400 句集的类别覆盖检查（zh / en / cs）。

## 7. 阶段划分

- **阶段 A（本次）**：MeloTTS + PrimeTTS v2.1 → 400 句渲染 → ASR/UTMOS → 表格 + 体积四列。
- **阶段 B（阶段 A 收口后）**：ZONOS3-Mini + Qwen3-TTS。
- **阶段 C（收口）**：测试契约、README 口径、审核、commit。

## 8. 已知风险

1. **台湾腔**：PrimeTTS 是 zh-TW 音色读简体普通话文本，两岸读音差会抬高 CER；同时报它自带的
   `eval_big.jsonl` 域内数做交叉验证。
2. **BERT 依赖**：MeloTTS 的中文/英文 BERT 是它运行时的一部分（合计 >1 GB），必须进"运行时/安装"两列。
3. **跨采样率**：16 / 22.05 / 24 / 44.1 kHz 四种输出；仪器各自重采样到 16 kHz，UTMOS 仍只做相对比较。
4. **中文音色只有一个**（MeloTTS ZH、PrimeTTS sid=0）：不评音色，只评读音与流式能力。
