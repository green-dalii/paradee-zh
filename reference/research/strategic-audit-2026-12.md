# 全面深度审计、踩坑全景复盘与下一代中英端侧 TTS 战略路线（2026-12-11）

> **单一职责**：基于 `HEAD ce4327c`（468 commits / 292 跟踪文件 / 85 篇研究记录）的代码级实测与 2025–2026 全球最新 SOTA 横向调研，固化三件事：① 项目真实质量与 `HEAD` 实时缺陷；② 踩坑全景与被证否的死胡同；③ **仅支持中英（含句内混读）** 约束下，跳出 Kokoro/Paradee 范式、打造「全栈体积极小（含运行时）× 听感媲美 Qwen3-TTS / IndexTTS」的 `v2.0`（极简原生运行时）与 `v3.0`（中英 `CALM-MeanFlow`）战略路线。
>
> **定位**：战略与架构权威底稿；阶段排期与门禁落 [ROADMAP.md](../../ROADMAP.md)；`v2.0` 原生运行时详细技术方案见 [v20-native-runtime-plan.md](v20-native-runtime-plan.md)。所有实测数字指向仓库内脚本或历史研究文档；外部竞品严格限定 **2025–2026 近两年**。

---

## 0. 执行摘要

| 评估维度 | 当前评级 | 核心结论 |
|---|---|---|
| **研究方法论与实验诚实度** | **S** | 三值判决、预注册判据、功效分析、静默通过审计、7 次公开自我更正与负结果留痕，属顶级工程研究规范。 |
| **模型质量（8M 档内）** | **A-** | `7.885M` 参数 / `8.46 MB` int8 / 1T `37.4×` / 2T `53.3×`；中英可懂度追平 82M 教师，**句内混读结构性超越教师**（Whisper CER `3.71%` vs `5.75%`，英文词召回 `86.2%` vs `80.9%`），直接盲测与 82M 教师 `3:3` 打平。 |
| **模型质量（对标 2026 SOTA）** | **C+** | 三轮同音色盲测中，**大模型组（Qwen3-TTS-1.7B 19 + VoxCPM1.5 12 = 31/38，`p=0.00012`）压倒性击败 Kokoro 族（学生 4 + 教师 3 = 7/38）**。差距在范式代差，不在 8M vs 82M。 |
| **全栈运行时体量** | **C-** | 权重仅 `8.46 MB`（占总运行磁盘 ~4%），但真实磁盘运行体量 **`~213 MiB`**（[bench_size.py](../../scripts/bench_size.py) 漏算了 `71.17 MB` 的 `pypinyin_dict`，对外误报 `138.8 MiB`）、全新安装 `374.7 MiB`、单进程峰值内存 **`567 MB`（纯中）至 `914–1,570 MB`（混读）**，且英文前端含 **GPL-3.0** 依赖。 |
| **工程与发布就绪度** | **B+** | 双腿 CI、SHA-256 哈希锁、不可变 APFS 基准冻结扎实；但 `HEAD` 领先 `origin/main` 50 commits，存在 4 处实时缺陷（含 1 处立即阻塞 CI 的绝对路径泄露）。 |

---

## 1. 代码级深度体检：架构、算子与全栈真实账单

### 1.1 精确参数与 ONNX 算子剖析（实测 `baseline_v1.2.2` + `paradee_int8.onnx`）

- **参数账**：训练态 **7,884,498**（含 `6,532` 个 `weight_norm` `weight_g` 标量）→ `remove_weight_norm` 折叠后 **7,877,966** → ONNX 实际生效 **7,812,174**（`CustomAlbert.pooler` 有 `65,792` 个死参数从未被 `forward()` 调用，导出时自动剪除）。
  - 文本端 `TextStudent("s+mlp")`：`4,231,860`（**53.67%**）—— `bert` 846k、`DurationEncoder`（3×BiLSTM+AdaLN）780k、`TextEncoder`（3×Conv1d+BiLSTM）812k、`F0` 439k、`N` 439k、`asr_proj` 361k、`duration_proj/lstm` 257k、`shared` BiLSTM 247k、`bert_encoder` 49k、`style[2,32]` 64。
  - 解码端 `VDecoder(A, head="v2")`：`3,652,638`（**46.33%**）—— AdaIN trunk `2,662,620`（**72.90%**）+ `SourceFilterHead2` `990,018`（**27.10%**）+ `style[2,16]` 32。
- **架构勘误（「Snake fp32」是历史遗留错误描述）**：`Snake1D` 只存在于 Kokoro iSTFTNet `Generator`，`VDecoder` 已将其彻底替换为 `SourceFilterHead2`（ConvNeXt + GELU + LeakyReLU）。**交付图 `paradee_int8.onnx` 含 0 个 Snake 算子、0 个 Snake 参数**。
- **CPU 算子热点（1T，5.90 s 音频 = `4.446 GMAC` / `1.51 GFLOP/s` 实时需求，`177.68 ms` 算子耗时）**：
  - `Conv`（49 节点）：**77.60% MAC / 41.55% 耗时**（`73.82 ms`）—— ORT 无 int4 Conv 核直接封死本架构 int4 路径。
  - `MatMul` + `FusedMatMul`（67 节点）：17.72% MAC / 13.16% 耗时（`23.39 ms`）。
  - `ConvTranspose`（7 节点）：0.03% MAC / **8.98% 耗时**（`15.96 ms`，主要为 `ConvSTFT.inverse` overlap-add 散射）。
  - **`Sin` + `Cos` + `Mul`（91 节点）**：仅 1.27% MAC，却吃掉 **14.58% 耗时**（`25.91 ms`）与 **226.43 MB 物化内存**——根因是 `sine_bank` 在 24 kHz 采样率整句构造 `[1, 64, S]`（单张量 `36.25 MB`！）。
  - **`LSTM`（6 个 BiLSTM）**：1.84% MAC / 5.51% 耗时，强串行依赖把 WebGPU 计算图切碎成 **27 个 CPU 孤岛**，且阻塞真流式首包。
  - `DequantizeLinear`（135 执行节点 / 105 权重）：6 层共享 ALBERT 展开后每次前向重复反量化 6 次，物化 `44.19 MB`。

### 1.2 全栈体积与内存真实账单（含 `bench_size.py` 漏算项）

逐目录核对 `~/.cache/paradee-bench/ours/venv` 与 [scripts/bench_size.py](../../scripts/bench_size.py)：

| 全栈层级 | 真实磁盘大小 | 真实内存增量 (RSS) | 说明 |
|---|---:|---:|---|
| 模型权重 (`paradee_int8.onnx` + `config.json`) | **8.46 MB** (`8.07 MiB`) | `+59 MB`（ORT session） | 仅占总运行磁盘 ~4% |
| 通用推理引擎 (`onnxruntime` + `numpy`) | **100.96 MB** (`78.28 + 22.68`) | `+47 MB`（含解释器） | 仅为跑 56 个静态算子 |
| 中文前端 (`pypinyin_dict` 411k + `jieba` + `misaki` + `pypinyin` + `cn2an`) | **132.95 MB** (`71.17 + 42.92 + 15.12 + 3.63 + 0.10`) | **`+461 MB`**（`pypinyin_dict` ~217 MB + `jieba` ~110 MB） | **`bench_size.py` 漏算了 `pypinyin_dict`（`67.87 MiB`）与 `jieba/posseg` HMM**，导致对外 `138.8 MiB` 实际应为 **`~213 MiB`** |
| 英文前端 (`spacy` + `en_core_web_sm` + `espeakng-loader` + `phonemizer-fork` + `num2words`) | **~150+ MB** | **`+347 MB`**（干净环境总 `914 MB`，含 torch 时 `1,570 MB`） | 含 **GPL-3.0** 依赖链（`espeakng-loader` / `phonemizer-fork`） |
| 浏览器 WASM 完整包 (`out/demo` / HF Space) | 裸 `53.27 MB` / `.gz` `20.07 MB` | **JS 堆 `404–625 MB`** | 412k 条短语存为 JS `Map` 树，移动端极易 OOM |

### 1.3 `HEAD (ce4327c)` 实时工程缺陷清单（Phase 0 修复靶点）

1. **[CI 阻塞] 绝对路径泄露**：`scripts/check_release_hygiene.py` 在 `HEAD` 实测 **FAIL**（`baseline/v1.2.2_manifest.json` 的 `provenance.runtime_sources` 含本机绝对路径）；根因是 `scripts/freeze_baseline.py` 第 489 行未用 `rel(root, e["from"])`；同时 `tests/test_contract.py` 扩展名白名单漏了 `.json`。
2. **`scripts/rtf_bench.py --profile` 崩溃**：`profile_ops()` 仍向 ONNX 传 `dict(ids=..., voice=...)`，与交付图 4 输入 `["input_ids", "speed", "voice", "noise"]` 不符。
3. **`scripts/check_release_hygiene.py:115` 永真断言 + 版本漂移**：`'"1.2.1"' == json.dumps("1.2.1")` 未读 `paradee_zh.__version__`；且 Dec 2 修改 `paradee_zh.py` 后未升版本号导致 `v1.2.1` vs `v1.2.2` 分裂。
4. **文档滞后与口径待对齐**：① `Snake fp32` 历史错误文案（`AGENTS.md` / `docs/en/deployment.md` / `docs/zh-CN/deployment.md` / `release/README.md`）；② 6 处对外「比教师低 0.38 MOS」未加 UTMOS 反向口径限定（见 [spear-instrument-2026-12.md](spear-instrument-2026-12.md) §27）；③ `bench_size.py` 漏算 `pypinyin_dict` 需注明口径边界并在下个版本统一重测。

---

## 2. 踩过的坑全景图谱与实验胜负总账

### 2.1 四大类 20+ 核心踩坑（永久避坑宪章）

1. **评测尺子反向与伪影（最致命）**：
   - **UTMOS 奖励死气 (`r=+0.977`) 且对真人反向**：AISHELL-3 真人 `2.478` < 学生 `3.593` < 教师 `3.924`，31 人耳判定选对率仅 `35.5%`（`p=0.21`）（[instrument-calibration-2026-12.md](instrument-calibration-2026-12.md)）。
   - **`ref` vs `ref_norm` 共模失真**：漏做 `normalize_text → cn2an` 抬高 zh CER `+4.4~+14.3 pp` 且配对不可见；对英文桶误施 `cn2an` 致假 CER `48.5%`（[public-benchmark.md](public-benchmark.md)、[silent-pass-audit.md](silent-pass-audit.md)）。
   - **SPEAR 三次方法学自审**：补零致 `corr(时长)=+0.965`（「÷地板」摆动 `3.3×`）；内容主导 `22.8×` 致跨内容比较全废；60 句推广测试复犯跨内容错误（[spear-instrument-2026-12.md](spear-instrument-2026-12.md) §18–§28）。
   - **声调同名不同量 + 帧率错位 + 自由轴伪影**：`tone_check.py` 只看文本端曲线不读 wav，与 `audio_tone_check.py` 差 5×；语料 40 fps vs npz 80 fps vs `f0_track` 100/50 fps 反复错位；`f0_rmse_hz=51` 里 `93.9%` 是帧轴漂移（真值 `14.25 Hz`）（[measurement-caveats.md](measurement-caveats.md)）。
   - **非盲听测期望效应 + Goodhart 指标**：第三轮 `pause_axis` 明写档位 `7:0` → 盲测 `pause_scale` `24/24` 全 tie → 强制二选一 `14/24 (p=0.5413)` 关线；A1′ `harm` 被 20 行 EQ 刷过却在盲测 `0/24`（[a0prime-reject.md](a0prime-reject.md)、[preference-axes-2026-12.md](preference-axes-2026-12.md)）。
2. **静默通过（Silent PASS）与运维阴坑**：换音色照出的 6 类静默错（`cs` 桶回落英文教师、`run()` 丢码、错序导出、空评测集 exit 0、`\| tee` 吞码、`ps` UTF-8 异常吞掉空闲守卫、`vh_$TAG` 双下划线删空气）；改正在运行的 bash 脚本字节偏移错位；`git commit -m` 反引号命令替换；protobuf 迭代删除跳过 `head.out`；`--lr` 撞全局余弦归零被误读为饱和；MPS `watermark=0.0` 触发 60 GB swap SIGKILL（[silent-pass-audit.md](silent-pass-audit.md)、[AGENTS.md](../../AGENTS.md) §6）。
3. **上游默认雷区**：`--shards 8`、`--mel-weight 45`、`d` 张量虚胖 19%、中文路径忘传 `en_callable` 静音吞英文、批处理 `duration_proj` 漏 mask padding、裁 `min(Fr_s, Fr_t)` 教模型变速压缩（[repo-audit.md](repo-audit.md)）。

### 2.2 实验胜负总账

- **已验证核心资产（下一代必须继承）**：① 双教师共享声学解码器带来的混读结构性超教师收益（[why-cs-beats-teacher.md](why-cs-beats-teacher.md)）；② B1 读音层（`76.89%→95.15%`）+ 文本归一化（数字句 CER `25.47%→3.44%`）；③ `v1.2` 三声修复（曲线 `17.90%→5.79%`，音频 `2.28%→0.97%`）；④ P4 确定性推理 + 接缝死气修剪；⑤ 纯 JS 100% 字符一致中文 G2P + **零 spaCy/零 GPL 99.66% 精度英文 G2P**（[browser-g2p-port.md](browser-g2p-port.md)）；⑥ 短句数据缺口发现（`≤7` 字 `0.8%` vs 真人 `17.5%`）。
- **已彻底证否、永不重开的死胡同（Kokoro 范式内）**：Stage 3 / Exp R2 解码器适配学生特征、TiTL 片段/整句重渲染、延长 GAN 步数/峰值 lr 重启、本架构 int4 PTQ（`head` 掉 `−0.2225`）与轻度扩容、dilation `{1,2,4}`、谐波/平坦度损失、零训练 F0 后处理、单训 F0 头 cents 损失、P3 合并单音节、best-of-N 噪声重排、A0′ 停顿轴 / A1′ `harm` 轴、A′ 降短句比例（`vh_short_v2` 陷入「UTMOS +0.13 换音频侧三声 4× 退化」的结构僵局）。

---

## 3. 第一性原理批判：四道不可逾越的旧范式死锁

三轮盲测证明 `8M 学生` vs `82M 教师` 3:3 打平，但两者合力 `7:31 (p=0.00012)` 败给 `Qwen3-TTS-1.7B` 与 `VoxCPM 1.5`。瓶颈不在 8M 容量，而在 **Kokoro/Paradee 范式的四道结构锁**：

1. **确定性点回归的条件均值坍缩**：L1 回归单一确定 $(\hat{d}, \hat{F}_0, \hat{N}, \hat{t}_{\text{en}})$，数学上把多峰韵律流形坍缩为条件期望，丢失高阶时空停顿节奏与情感焦点起伏。
2. **音素前端割裂语义与韵律**：`jieba + pypinyin` 把汉字变成 178 个扁平音素后，词性、语义重心、反问/强调结构全部丢失，6 层 256d ALBERT 只能「蒙眼猜重音」。
3. **显式源-滤波声码器天花板与渲染律漂移**：`SourceFilterHead2`（64 正弦 + 白噪声）天然缺失真实气声、换气与房间微底噪，且两半解耦导致微调解码器时对同一 `F0` 产生渲染律漂移（`vh_short_v2` 100/100 相同 `f0_student` 下三声降调翻倍）。
4. **5 接口教师锁死 + 通用运行时寄生**：`N`/`t_en` 不可反推，把模型死锁在 120 A100·h 的短训 `Kokoro-zh` 上，无法直接吸收真实人类语音与 Apache-2.0 大模型合成语料；同时 Python + ORT + 411k 词典 + spaCy/espeak 带来 `~213 MiB` 磁盘 / `567–914 MB` 内存与 GPL-3.0 隐患。

---

## 4. 2025–2026 竞品对标与战略真空带（仅限近两年 SOTA）

> 剔除 Piper (2021–2023)、MeloTTS (2024 初)、PrimeTTS 等旧基线；仅对标 2025–2026 两年内真正强者。

| 阵营 | 代表模型（2025–2026） | 参数 / 体积 | 核心范式 | 中英 / 混读 | 关键基准与启示 |
|---|---|---|---|---|---|
| **中英 SOTA 大模型** | **Qwen3-TTS** (`0.6B/1.7B`, 2026) | 0.6B–1.7B (`1.6–3.5 GB`) | **12.5 Hz** 16-RVQ + 因果 ConvNet / 25 Hz DiT | 顶级 | Seed-zh CER `0.77%`，TTFP `97 ms`，盲测 `19/38`；**Apache-2.0 可合法合成训练数据** |
| | **IndexTTS 2.0 / 2.5** (`0.8B–1.5B`, 2025–2026) | 0.8B–1.5B (`~6 GB` VRAM) | AR T2S + 25 Hz 语义编解码 + **Zipformer** S2M + **GRPO RL** | 顶级 | **字/拼音 Bernoulli 随机掩码**、时长可控、音色情感解耦（⚠️ **Bilibili 许可禁蒸馏，只学架构思想不碰权重/数据**） |
| | **VoxCPM 1.5** (`0.8B`, 2026) | 0.8B (`MiniCPM-4` + AudioVAE) | **无离散码本**：**6.25 Hz** 连续 AudioVAE + FlowLM + CFM DiT @ 44.1 kHz | 专精中英 | CER `0.93%`，盲测 `12/38` 且谐波最干净；**Apache-2.0**；验证低帧率连续空间的压倒性优势 |
| | **CosyVoice 3** (`0.5B/1.5B`, 2025–2026) | 0.5B–1.5B（+ `339 MB` `ttsfrd`） | LLM + 多任务监督 S3 Tokenizer + Chunk-aware FM | 顶级（18 方言） | 1M 小时数据，**Apache-2.0** |
| **中轻量桥梁** | **ZipVoice-Distill** (2025) / **M5-TTS** (2026) / **LeanTTS** (2026-10) | `123M` / `50M` / `18.9M` | Zipformer OT-CFM / 12Hz 离散 MTP+GRPO / **4 步 MeanFlow + Vocos** | 专精中英 | `M5-TTS` CPU 4 核仅 `1.5×` 实时（反证离散 16 码本 CPU 慢）；`LeanTTS` `18.9M` 证明少步 MeanFlow CPU 可达 `~20×` 实时 |
| **超轻端侧前沿 (欧美)** | **Kyutai Pocket TTS v4** (`2026-10`, *"10x too big"*) | **18.2M** (`15.6M` FlowLM + `2.6M` 蒸馏 Mimi) / **6.9M** / **1.9M** | **CALM**：**12.5 Hz 连续潜空间自回归 + 1 步 LSD/MeanFlow + 单文件 GGUF** | ❌ **仅英文** | **18.2M 追平原 100M 旗舰**，纯 CPU 实时 + `<200 ms` TTFA + 零样本克隆 + 无外挂 G2P |
| | **Gradium Phonon** (2026) / **KittenTTS 2** Nano & Pico (2026) | `31M` (`~64 MB` GGUF Rust) / `17M` (`8.8 MB` int4) & `7.2M` (`8 MB` int8, `40–50 MB` RAM) | CALM + Rust/WASM / QAT int4 & 1.58-bit 三值 + MeanFlow | ❌ **无中文** | 证明 **Rust/GGML 单体引擎 + 4-bit/三值量化 + 40–50 MB 级总内存** 完全工程可达 |

**战略真空带结论**：截至 2026 年末，**所有 `<30 MB` 新一代连续端侧 TTS（Pocket TTS v4 / Phonon / KittenTTS 2 Nano & Pico）均放弃中文；所有中英第一梯队都在 `0.5B–1.7B+`（全栈 1–4 GB）**。「**仅中英双语（含混读）+ 全栈含运行时 `≤20–30 MB` + 零 GPL + 媲美大模型自然度**」是当前最具壁垒的蓝海。

---

## 5. 双阶段演进战略（`v2.0` 运行时革命 → `v3.0` 范式跃迁）

### 5.1 短期：`v2.0` 极简原生运行时（不重训权重，先砍掉 90%+ 体积与 100% GPL）

详见独立技术方案 **[v20-native-runtime-plan.md](v20-native-runtime-plan.md)**：
- 用 **C++/Rust 静态 mmap 双数组 Trie** 替换 Python `pypinyin_dict`/`jieba` 和浏览器 JS `Map`（内存从 `567–625 MB` 压到 **`< 20 MB`**）；
- 将已验证 `99.66%` 精度、0 漏词的 [en_g2p.mjs](../../scripts/browser_g2p/en_g2p.mjs) 算法与词表下沉原生，**彻底移除 `spaCy` 与 `espeak-ng`（零 GPL-3.0）**；
- 评估 `ncnn` / `tract` / `ORT minimal` + **流式 `sine_bank` 核**（消灭 `36.25 MB` `[1, 64, S]` 峰值张量与 `185 MB` `Mul` 带宽），将全栈落地体积从 **`~213–375 MiB` 压至 `≤ 18–20 MB`**、峰值内存 **`≤ 50–60 MB`**、1T RTF **`≥ 40×`**。

### 5.2 中长期：`v3.0` 中英特化 `CALM-MeanFlow` 下一代模型（全栈 `18–25 MB`，冲击 Qwen3-TTS / IndexTTS 级听感）

1. **声学底座（`12.5 Hz` 或 `6.25 Hz` 连续 AudioVAE）**：无离散码本，解码器蒸馏至 **`2.5–3.5M` 因果 ConvNeXt/SEANet**（Q8_0/FP16 约 `3–5 MB`），原生帧级流式出 24 kHz PCM（首包 `60–100 ms`），自然承载呼吸、气声与真实底噪纹理。
2. **中英特化生成主干（`15M–22M`）**：
   - 词表极度收敛至 **~10,000 token**（常用汉字 + 声韵调拼音 + 英文高频 BPE + 控制/停顿/情感标签）；
   - 采用 **Stochastic Char-Pinyin Bernoulli Masking**（借鉴 IndexTTS）解决小模型汉字语义保留与多音字精准控制的矛盾——推理期默认纯字进（保留语义焦点），仅挂 `~1.5 MB` 轻量 TN + 热点多音字微模型（零 jieba / 零 pypinyin / 零 spaCy / 零 espeak）；
   - **1–2 步 MeanFlow / Lagrangian Self-Distillation (LSD)** 连续流头，单核 CPU 可达 `15–25×` 实时；
   - 模块化音色：`novc` 基础包预置多音色（`<50 KB`/音色），可选 `vc` 插件外挂 `~3–5 MB` AudioVAE Encoder 实现 3–5 秒本地 CPU 零样本克隆。
3. **合法数据飞轮 + 多奖励 GRPO（禁 UTMOS）**：
   - 真实高信噪比中英人声（AISHELL-3 + WenetSpeech/Emilia 精选 + LibriTTS-R + 短口语对话）+ **Apache-2.0 的 `Qwen3-TTS-1.7B` / `VoxCPM 1.5` / `CosyVoice 3`** 合成的 `50k–200k` 高难混读/情感/短句语料（彻底避开 IndexTTS 禁蒸馏条款）；
   - 多奖励 GRPO：`Paraformer+Whisper CER` + `音频侧 Chao 五度三声判官` + `CAM++` + `死气分布锚定` + `同句内容匹配 WavLM/HuBERT 距离`（**严禁 UTMOS 进奖励**）。
4. **单文件 GGUF + GGML/Rust 原生引擎（`~2.5 MB`）**：原生 `Q4_K` / `Q5_K` / `Q8_0` 打包 `20–25M` 参数仅占 `14–18 MB`；叠加 `~1.5 MB` 微前端 + `~2.5 MB` 引擎二进制，**全栈含运行时总计仅 `18–24 MB`、峰值内存 `< 95 MB`**。

---

## 6. 复现与依据索引

- 模型/算子/内存/发布就绪度底稿：[pipeline-anatomy.md](pipeline-anatomy.md)、[browser-deployment.md](browser-deployment.md)、[browser-g2p-port.md](browser-g2p-port.md)、[runtime-slimming-plan.md](runtime-slimming-plan.md)、[hf-release-readiness.md](hf-release-readiness.md)
- 踩坑与仪器校准依据：[silent-pass-audit.md](silent-pass-audit.md)、[measurement-caveats.md](measurement-caveats.md)、[instrument-calibration-2026-12.md](instrument-calibration-2026-12.md)、[spear-instrument-2026-12.md](spear-instrument-2026-12.md)、[a0prime-reject.md](a0prime-reject.md)、[int4-capacity-assessment.md](int4-capacity-assessment.md)、[teacher-ceiling-2026-12.md](teacher-ceiling-2026-12.md)
- 代码与门禁验证：`scripts/check_release_hygiene.py`、`scripts/bench_size.py`、`scripts/freeze_baseline.py`、`scripts/rtf_bench.py`、`tests/test_contract.py`
