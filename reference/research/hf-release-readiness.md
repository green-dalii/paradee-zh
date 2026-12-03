# HF 发布就绪度审计（第一性原理版，2026-11-29）

> 单一职责：**以「高标准开源项目 + HuggingFace 优秀模型」为尺子，审计本项目当前质量，并给出发布前要做的优化/提升/补充工作清单与验收标准。**
> 不重复已有结论：训练/模型细节看 [ROADMAP](../../ROADMAP.md)、[research 索引](README.md)；部署看 [docs/zh-CN/deployment.md](../../docs/zh-CN/deployment.md)。
> 本文所有事实均在 2026-11-29 现场核对（命令见 §10）；**未核实项在文中显式标注**，不写成结论。

---

## 0. 结论速览

| 维度 | 判断 |
|---|---|
| **模型本体质量** | 在同参数档（7.885M）属于**扎实**水平：中文 CER 8.44 % 与教师 8.66 % 同级、混读召回 0.8067 **优于教师** 0.7667、CAM++ 0.9445、int8 8,462,409 B、RTF 35.3×/53.2×。**模型不必再练**，质量改进线已由项目自己判死（2026-11-17）。 |
| **研究/证据质量** | **明显高于普通个人项目**：三值判决器、预注册判据、功效分析（n=200 的 MDE 0.028）、静默通过审计、基准冻结、逐样本"没动语音"证明。这套方法论可以直接对外讲。 |
| **发布/开源工程质量** | **不达发布线**：无 LICENSE/NOTICE、无 model card、无 pip 包、无 CI/测试、78 % 证据指针指向未入库目录、英文可懂度**没有有效仪器**。当前仓库是**高质量实验记录本**，还不是**可发布产物**。 |
| **一句话** | **模型已经完成，缺的是「把模型交出去」这件事**——这是一次约 **6–8 人周**的发布工程，而不是又一轮算法迭代。 |

**发布就绪度（自评）**：模型 85 %、运行时 60 %、证据 55 %、打包 15 %、合规 10 %、社区 5 %。**加权后 ≈ 40 %**。

---

## 1. 审计方法：先把“质量”拆开

TTS 交付物的质量不是一个标量。第一性原理下它至少是 7 个正交面，每个面必须有一个**有效仪器**：

| 面 | 定义 | 本项目当前仪器 | 仪器有效性 |
|---|---|---|---|
| 可懂度-中文 | 合成语音被正确听成原文的比例 | Paraformer-zh 逐句 CER | ✅ 有效 |
| 可懂度-英文 | 同上（英文） | **Paraformer-zh 的 “en CER”（14.38 %）** | ❌ **无效**：中文 ASR 没有英文词表，这个数不能当英文可懂度 |
| 可懂度-混读 | 中英句内切换的英文词召回 | Whisper + 字级 CER 拆分 | ✅ 有效（5.41 % vs 教师 7.04 %） |
| 自然度 | 像不像人 | UTMOS22（相对）+ 内部小样本 A/B | ⚠️ 仅相对有效；已知 UTMOS **奖励静音**（r=+0.977），且无 n≥20 的 MOS 面板 |
| 音色保真 | 是否还是目标音色 | CAM++ + 自相似基线 | ✅ 有效 |
| 实时性/占用 | RTF、峰值内存、安装体积 | `rtf_bench.py`（M1 Pro 空载） | ⚠️ 单机单平台；无 x86/手机/低端 |
| 鲁棒性 | 脏输入不崩、不静默丢字 | 31 条输入电池、tolerant 记录 | ✅ 有效（但覆盖面仍小） |

而“开源发布质量”是另一组 7 个面：**许可、可复现、可安装、可验证、文档、社区、生态集成**。本项目在第一组是 A-，在第二组是 D。

---

## 2. 现场核对的事实（2026-11-29 审计时）

> ⚠️ 本节是**审计时**的状态快照。本轮已执行的修正（LICENSE/NOTICE、绝对路径、论文 PDF、P4 文档漂移等）见 §11；不要拿本节当现状。

| 项 | 实测 |
|---|---|
| Git 跟踪文件 / commit | **205 个文件 / 374 次提交** |
| 文档规模 | `CHANGELOG.md` 1,742 行、`ROADMAP.md` 440、`AGENTS.md` 357、research **71 篇** |
| 脚本 | `scripts/` 共 **58 项**（36 个 .py），其中 **9 个**带 `--selftest` |
| 证据指针完整性 | 跟踪文档里指向 `.tmp/bench/` **381 处**、`out/` **144 处**——**两个目录都在 .gitignore 里** |
| 交付模型 | `paradee_int8.onnx` **8,462,409 B**、7.885M 参数、opset 17 / IR 8、2,545 节点、105 个 `DequantizeLinear`、**metadata_props 为空** |
| 图输入 | `input_ids, speed, voice, noise`（4 输入）→ **P4 确定性已交付**（与噪声 seed 契约一致） |
| 许可证文件 | 仓库根 **无 LICENSE / NOTICE / THIRD_PARTY_LICENSES / requirements / pyproject / .github / tests** |
| 依赖许可 | `phonemizer-fork 3.3.2` = **GPL-3.0+**；`espeakng-loader 0.2.4` = **License 字段为空**（内含 espeak-ng，GPL-3）；`misaki/kokoro` Apache-2.0；其余 MIT/BSD |
| 语料文本来源 | 中文 = `wikimedia/wikipedia 20231101.zh`（**CC BY-SA**）12k 句；英文 = 上游 Paradee 的 wikitext 句表；混读 4k = 自造模板 |
| 语料重建依赖 | `prepare_corpus.py` 硬编码 `.tmp/test_zh.parquet`（未入库），`vendor/` 也未入库 |
| 个人信息 | 跟踪文档里 **16 处用户主目录绝对路径**（13 个文件，含用户名）；**无 token/密钥** |
| 内存/依赖 | 纯中文峰值 **567 MB**；安装需 `torch`+`spacy`（虽惰性不 import，但需存在）；首声 ~2.4 s |
| 浏览器 | 纯 wasm **56/56 算子齐**、Node 端 5/5 句 `durations` 与 Python 逐元素相同；**尚未交付任何 web 产物** |
| sherpa-onnx | token 表 171 符号逐项相同；但 voice/style 与 noise 输入需图手术，估 **6–9 人天**（已有调研） |
| 文档漂移实例 | `AGENTS.md:316` 仍写「P4 修法（**未做**）」，而 ROADMAP §7.2 记「已完成（2026-11-15 14:50）」 |

---

## 3. 逐维评分与差距

评分：A=可直接对外；B=能用但需补；C=明显缺陷；D=阻塞发布。

### 3.1 模型与运行时（A- / B+）

- ✅ 体积、RTF、确定性、句内混读、OOV 显式报错、句间死气修复、前端容错、逐样本不变证明——这些都是**优秀开源模型才有的证据颗粒度**。
- ⚠️ **单机单平台**：RTF 只在 M1 Pro 上测过；没有 x86、树莓派、Android 数据。HF 用户第一件事就是问“我的设备多快”。
- ⚠️ **“8 MB 端侧”叙事不完整**：权重 8.46 MB，但可用形态要 567 MB RSS + 数百 MB 依赖（torch/spacy/espeak）。这不是模型问题，是**前端问题**，但对外叙事必须解决，否则用户会觉得被骗。
- ⚠️ **API 是脚本不是库**：`sys.path.insert` + 模块级环境变量（`JOIN/TOLERANT/NOISE_SEED` 在 import 时读取）+ 无 `__version__` + 832 行单文件。没有 Python 打包、没有类型标注、没有并发安全说明。

### 3.2 评测方法论（A- 内部 / C 外部）

- ✅ 内部方法论强：三值判决、预注册、功效分析、仪器 caveat 表、负结果归档。这套东西在开源项目里罕见。
- ❌ **英文没有有效可懂度仪器**：发布声称“中英双语”，但英文唯一的读数是中文 ASR 的 14.38 %。必须用 Whisper large-v3（或 wav2vec2+CTC）在固定测试集上报 **en WER vs 教师**。
- ❌ **测试集是同分布**：600 句 held-out 全部来自教师合成语料，测的是“蒸馏保真度”，不是“真实文本泛化”。需要 OOD 集（新闻/对话/数字/URL/中英混排）与公开可复现的固定清单。
- ❌ **无人耳 MOS**：只有 n=8/24 的内部 A/B。HF 上要么给出 n≥20 的对比 MOS（vs 教师、vs Kokoro-82M），要么在 model card 明确写“no human MOS”。
- ❌ **无横向基线**：没有与 Kokoro-82M、Piper、MeloTTS、Matcha 的同机同集对比表。HF 用户需要“为什么选你”。

### 3.3 可复现性（C）

- 81 %（381+144/总指针）的证据指向**公开 clone 后不存在**的目录；`CONTRIBUTING.md` 教的 `check_doc_links.py` 本身也在未入库目录里。
- 语料无法从零重建：缺 parquet 与上游 clone；无下载脚本、无校验和。
- 训练无种子记录、无 run manifest（超参只存在于 shell 历史）；只有 9 个脚本有 selftest，没有测试套件。
- 好的一面：模型 sha256、基准冻结、`freeze_baseline --verify` 已经可用——**这是可复现性的地基，但只覆盖最终产物**。

### 3.4 打包与依赖（D）

- 无 `pyproject.toml` / `requirements-lock.txt` / `pip install`；运行时要手动拷 `scripts/paradee_zh.py`。
- 依赖版本只写在 DEPLOY 表格里；ORT 版本敏感（图优化/数值/RTF）却没有锁文件。
- 模型仓库与代码仓库没有同步机制（HF 上要放 runtime 副本，如何保证与 git 一致未定义）。

### 3.5 合规（D，**发布阻塞项**）

- 无根 LICENSE/NOTICE：代码派生自 Paradee（Apache-2.0）→ **必须**保留 Apache-2.0 + NOTICE；权重派生自 Kokoro-82M-v1.1-zh（Apache-2.0）→ 需 attribution。
- **GPL 链**：`phonemizer-fork` GPL-3.0+、`espeakng-loader` 内含 espeak-ng（GPL-3）。运行时 import 它们，分发义务需要法务结论；至少要在 NOTICE 里逐条列出并说明“可选依赖、经 pip 由用户安装”。
- **Paradee v1.3 权重卡片的 license 未核实**（只核实了代码仓库 Apache-2.0）。
- 训练文本 = Wikipedia（CC BY-SA）：模型权重通常不构成衍生，但**若发布句表/评测集，必须按 CC BY-SA 署名**。
- 仓库里提交了第三方论文 PDF（316 KB），版权状态未核实 → 公开发布前应移除或改为链接。
- 代码/文档里 16 处用户主目录绝对路径（含用户名）：泄露用户名、且让复现指令在他机失效。

### 3.6 文档（B，但不是 HF 文档）

- 深度、诚实度、数字出处都是 A 级；但**受众错位**：面向“接手的 agent/未来的我”，不是“第一次来的用户”。
- 全中文、术语密度高（“三档口径”“空臂”“热启动两半”）；无英文 README，无 model card 必备段落（用法/限制/训练数据/评测表/引用）。
- 1,742 行 CHANGELOG + 440 行 ROADMAP + 357 行 AGENTS 混在根目录，对访客是噪声。
- 存在状态漂移（P4 一处）与过期指针（v1.1 目录、默认路径）。

### 3.7 测试与 CI（F）

- 0 个单元测试、0 个 CI、0 个 release 流程。runtime 832 行近一周内改了 3 次（惰性前端/接缝/容错），**每次只靠人跑门禁**；没有 golden-hash 回归，改一行拼接逻辑就可能悄悄改变波形。
- 9 个 `--selftest` 是好习惯，但它们不覆盖 runtime 的核心路径（`__call__`/`stream`/`with_timestamps`/join）。

### 3.8 生态集成（D+）

- 不能 `pip install`；无 HF Space、无浏览器 demo（可行性已证明但零产物）、无 sherpa-onnx / Android / iOS 路径、无 transformers.js 兼容（也不该兼容，已论证）。
- 缺 `tokens.txt` 与 `voices.bin` 这类“社区通用接口”文件，导致别人接你的成本很高。

### 3.9 社区与发布工程（F）

- 无 `.github/`（issue/PR 模板、CI、SECURITY、CODE_OF_CONDUCT）、无 CITATION.cff、无 release tag 策略、无 Keep-a-Changelog、无英文贡献指南、无 roadmap 的公开版。

---

## 4. 与“优秀 HF 模型”的对标清单

优秀 TTS 模型卡（Kokoro、Piper、Parler-TTS、MeloTTS 这一类）几乎都具备：

1. YAML front matter（license / language / library_name / pipeline_tag / tags / base_model / datasets / metrics）；
2. 一张**能横向比较**的评测表（同集、同仪器、含基线）；
3. 3–5 条**可直接播放**的样例音频（文本 + 音色 + seed + 哈希）；
4. 10 行可运行示例 + 依赖清单 + 显存/内存/RTF 实测；
5. 训练数据来源与许可、蒸馏关系、已知偏差；
6. **限制与不适用场景**（本项目这块素材极好，几乎是现成的）；
7. 版本与变更记录、引用方式；
8. 一个能点的 demo（Space 或静态页）——**转化率最高的一项**。

本项目 6/8 的素材已有，缺的是 1/2/3/4/8 的**产物**。

---

## 5. 工作清单（P0 发布阻塞 / P1 发布必须 / P2 发布后增强）

> 工作量按单人估算；“验收”一栏是**可执行判据**，不是愿望。

### P0 — 不做完不许发布（约 6–9 人天）

| ID | 交付物 | 验收标准 | 估时 |
|---|---|---|---|
| P0-1 | 根 `LICENSE`（Apache-2.0）+ `NOTICE` + `THIRD_PARTY_LICENSES.md`；GPL 链结论/规避方案；移除或改链接论文 PDF；清理绝对路径 | `LICENSE` 存在且与上游兼容；NOTICE 覆盖 Paradee/Kokoro/misaki/ONNX Runtime/espeak；`python3 scripts/check_release_hygiene.py` 全绿（含绝对路径=0）；法务问题有明确“已问/未问”记录 | 1–2 d |
| P0-2 | HF model card（英文主 + 中文节）+ 4–8 条样例 wav + front matter | 卡片含：用法/评测表/限制/训练数据/许可/引用；样例 wav 带文本+seed+sha256，可复现 | 1–2 d |
| P0-3 | 英文可懂度仪器与读数 | Whisper large-v3 在固定 200 en + 200 cs 句上，报 **en WER**（学生 vs 教师，CI）；纳入 `eval_report` | 1 d |
| P0-4 | 发布物自检：`self_check.py`（sha256→3 句合成→能量/时长/G2P 哈希）+ 干净环境 `pip install` 冒烟 | 全新 venv 按 README 5 分钟内出第一段音频；自检退出码 0/1 | 1–2 d |
| P0-5 | 公开证据层：把 `.tmp/bench` 中被引用 ≥3 次的探针迁入 `tests/`/`bench/`；修 381+144 处死指针；补语料重建脚本（下载+校验） | 公开 clone 后按文档可跑通任一条关键结论；公开文档里 `.tmp/bench` 指针 = 0（或标注“内部记录”） | 2–3 d |

### P1 — 发布必须（约 10–14 人天）

| ID | 交付物 | 验收标准 | 估时 |
|---|---|---|---|
| P1-1 | `pyproject.toml` + `paradee_zh` 包（src 布局、`__version__`、lazy import、extras `[zh]`/`[en]`）+ lock | `pip install -e .` 后 `from paradee_zh import TTS` 可用；3.9–3.12 矩阵绿 | 2–3 d |
| P1-2 | 测试与 CI（GitHub Actions，CPU，无需教师权重） | 至少：金句 G2P 哈希、sha256 门、join 逐样本不变、WAV/golden 哈希、CLI selftest；PR 必须绿 | 3–4 d |
| P1-3 | 固定公开评测集（数据集仓）+ 横向基线表 | 200 zh/100 en/100 cs 固定清单 + 参考文本；表含本模型/Kokoro-82M/Piper 同机同集 | 2–3 d |
| P1-4 | 文档面向读者重排：英文 README、5 分钟 quickstart、API 参考、FAQ；内部文档移入 `docs/internal/` | 新用户 30 分钟内跑通并读懂“它是什么/不是什么” | 2–3 d |
| P1-5 | HF 仓库结构 + 版本同步（runtime 单源 → CI 复制到 HF + sha 校验） | HF 下载即用；`VERSION.txt` 与 git tag 一致 | 1–2 d |
| P1-6 | 人耳 MOS（或明确声明不做） | 若做：n≥20 听者 × 30 句，本模型 vs 教师 vs Kokoro，附协议与原始分数；若不做：卡片显式声明 | 0 / 3–5 d |

### P2 — 发布后增强（决定“有没有人用”）

| ID | 交付物 | 说明 | 估时 |
|---|---|---|---|
| P2-1 | **Gradio Space**（服务端 CPU，最省事） | 8.46 MB 模型在 Space CPU 上完全跑得动；这是最直接的曝光入口 | 1–2 d |
| P2-2 | **静态 wasm/WebGPU demo** | 可行性已实测（56/56 算子、durations 逐元素相同）；难点是浏览器端中文 G2P。先做“预音素化 + 固定 demo 句”，再考虑 JS G2P | 1–2 周 |
| P2-3 | 端侧瘦身 | 三选一：① `phoneme-in` 作为一等 API（最彻底，运行时只剩 ORT）；② reduced pinyin 默认开（−195 MB，代价：词表外多音字退默认）；③ espeak-only 英文后端（−torch/spacy，代价：读音变） | 3–5 d |
| P2-4 | sherpa-onnx 接入 | 已有调研：token 表逐项相同，需导出 style/noise 适配 + 重过读音门；换来 Android/iOS/C++ 全家桶 | 6–9 d |
| P2-5 | 多音色扩展（2→4/6） | HF 用户对“只有 2 个音色”最敏感；成本在语料+训练 | 待拍板 |
| P2-6 | 性能可移植性表 | x86 CI runner、树莓派 5、Android/ORT-Mobile；ORT 版本敏感度矩阵 | 2–3 d |

---

## 6. 建议的 HF 发布物蓝图

```
paradee-zh-8m-bilingual-v1.2.1/          # HF model repo（自包含）
├── README.md                # model card：EN 主 + 中文节 + YAML front matter
├── config.json              # 现文件 + version/date/license/noise_seed/max_phonemes/voice 元数据
├── onnx/
│   ├── model_quantized.onnx # = paradee_int8.onnx（8,462,409 B）
│   ├── model.onnx           # fp32（34.78 MB，对照用）
│   └── model_fp16.onnx      # 可选（~17.7 MB，WebGPU 档）
├── tokens.txt               # 171 符号（社区通用接口，sherpa/其他运行时可直接接）
├── voices.bin               # 可选：style 向量（sherpa 格式），需一次导出改造
├── LICENSE / NOTICE / THIRD_PARTY_LICENSES.md
├── requirements.txt         # 锁 onnxruntime 等
├── example.py               # 10 行，只用 onnxruntime + config
├── paradee_zh.py            # runtime（与 GitHub 单源同步，CI 校验 sha）
├── samples/*.wav + samples.json
├── eval/report.md + report.json + testset ids
└── CHANGELOG.md / CITATION.cff / .gitattributes(LFS)
```

Front matter 草案：

```yaml
license: apache-2.0
language: [zh, en]
library_name: onnx
pipeline_tag: text-to-speech
base_model: [hexgrad/Kokoro-82M-v1.1-zh, sahilmahendrakar/Paradee-8M-v1.3]
tags: [text-to-speech, onnx, int8, kokoro, distillation, code-switching, edge, tiny]
metrics: [cer, wer, utmos, speaker-similarity]
```

---

## 7. 路线图（建议四段，段间有门）

- **R0 合规与可信（1 周）**：P0-1/2/4。门：LICENSE+NOTICE 齐、卡片可读、干净环境 5 分钟出声。
- **R1 可复现与有效评测（1–2 周）**：P0-3/5、P1-3。门：英文 WER 报出、公开 clone 能复跑关键结论、公开测试集定版。
- **R2 可安装与可维护（1–2 周）**：P1-1/2/4/5。门：`pip install` + CI 全绿 + 英文文档。
- **R3 生态与曝光（2–4 周）**：P2-1/2/3。门：Space 上线、demo 可点、端侧占用表。

> **最小可信发布（MVP）= R0 + R1 的 P0-3**：约 2 周，即可发一个“诚实、可复现、有许可证”的 HF 模型。**不要等 R2/R3 全做完再发**。

---

## 8. 不要做的事（发布前）

1. **不要再追音质/MOS**：项目已实测判死（0.02 分档混合结果、剩余预期 ≤0.05 分、重开需 n=60 否决听测）。
2. **不要做 QAT / 再量化**：int8 已到噪声地板。
3. **不要重开 stage 3 / 实验 R2 / 读音通道**：两次独立证否。
4. **不要为发布重训模型**：v1.2.1 的权重就是要发的权重；发布问题用发布工程解决。
5. **不要把内部实验日志直接搬上 HF**：HF 仓库只放“用户需要的东西”，研究过程留在 GitHub。

---

## 9. 风险与未核实项

| 风险 | 影响 | 建议 |
|---|---|---|
| GPL 链结论 | 阻塞商用/分发 | 法务确认；同时准备“espeak 可替换”预案（sherpa v2 已去 espeak，可作为未来路径） |
| Paradee v1.3 权重 license 未核实 | 可能影响再分发 | 发布前到 HF 权重卡片核实并写入 NOTICE |
| Wikipedia CC BY-SA 文本 | 若发布句表/评测集需署名+同许可 | 数据集仓库按 CC BY-SA 4.0 发布并署名 |
| 音色（af_heart/zf_023）来源许可 | 影响声音再分发 | 核实 Kokoro 音色条目来源；只发 style 向量、不发原始音频 |
| 浏览器中文 G2P 缺失 | 静态 demo 只能做预音素化 | 先 Gradio Space，再评估 JS G2P 成本 |
| 单平台性能数据 | 用户预期错位 | 卡片明确“M1 Pro 实测；其它平台未测”，并给 ORT 版本敏感提示 |

---

## 10. 复现本文事实的命令

```bash
# 仓库规模 / 证据指针 / 缺件
git ls-files | wc -l; git log --oneline | wc -l
grep -rho '\.tmp/bench[^ )`]*' README.md ROADMAP.md AGENTS.md DEPLOY.md reference/research/*.md | wc -l
ls LICENSE NOTICE pyproject.toml requirements.txt .github tests 2>/dev/null || echo MISSING

# ONNX 结构
vendor/paradee/training/.venv/bin/python - <<'EOF'
import onnx, collections
m = onnx.load("models/paradee_zh_en_v1.2.1/paradee_int8.onnx", load_external_data=False)
print([i.name for i in m.graph.input], m.opset_import, len(m.graph.node), len(m.metadata_props))
print(collections.Counter(n.op_type for n in m.graph.node).most_common(5))
EOF

# 依赖许可
vendor/paradee/training/.venv/bin/python - <<'EOF'
import importlib.metadata as md
for p in ("phonemizer-fork","espeakng-loader","misaki","onnxruntime"):
    print(p, md.metadata(p)["Version"], (md.metadata(p).get("License") or "")[:30])
EOF

# 个人信息 / 秘密
python3 scripts/check_release_hygiene.py   # 绝对路径 / 垃圾文件 / 体积 / 卡片 front matter
```

---

## 11. 执行记录（2026-11-29，本轮实际做了什么）

> 本节是对 §5 的"执行回执"：只写已经落盘并有验证命令的东西；P1/P2 未做的部分仍留在 §5。

| ID | 状态 | 落盘物 / 验证 |
|---|---|---|
| P0-1 合规 | ✅ | `LICENSE`（Apache-2.0）、`NOTICE`、`THIRD_PARTY_LICENSES.md`（含 GPL 链单列）、`CITATION.cff`、`SECURITY.md`；论文 PDF 移出仓库；16 处本机绝对路径清零（`scripts/check_release_hygiene.py` = 0 problem） |
| P0-2 模型卡 | ✅ | `release/README.md`（front matter + 用法 + 评测表 + 占用 + 限制 + 许可 + 引用 + 中文摘要）；6 条样例 wav + `release/samples.json`（文本/seed/sha256） |
| P0-3 英文 WER | ✅ | `scripts/asr_en_wer.py`（Whisper large-v3 + 官方 normalizer，语料级 WER + 配对 CI）；v1.2 held-out 200 句：学生 **3.31 %** vs 教师 **3.45 %**（v1.1 音频同法：3.28 % vs 3.45 %，两次结论一致） |
| P0-4 发布自检 | ✅ | `release/self_check.py`（sha256→加载→3 句→确定性→OOV）；`scripts/build_hf_release.py` 组装 + 在 staging 内跑通；**21 文件全哈希、SELF-CHECK PASS、目录 44.75 MB** |
| P0-5 证据层 | 🟡 | `check_doc_links.py` 已从 `.tmp/bench/` 迁入 `scripts/`（CI 可跑）；新增 `check_release_hygiene.py`、`reproduce_key_numbers.py`（卡片数字三值复算：OK/MISMATCH/MISSING）；**381+144 处内部指针未批量改写**（见下"剩余"） |
| P1-1 打包 | ✅ | `pyproject.toml` + `paradee_zh.__version__`；干净 venv `uv pip install -e .` 实测 import 通过 |
| P1-2 测试/CI | ✅ | `tests/` 三层 + `.github/workflows/ci.yml`；本地 `pytest` 全绿（缺产物项显式 skip）；`--selftest` 11/11 |
| P1-3 公开评测集 | ✅ | **2026-12-01 完成**：`release/benchmarks/`（400 句原创清单，Apache-2.0 + 4 条 strict 拒绝探针 + 逐句结果）、`scripts/public_bench.py`（synth/report/publish）、`tests/test_benchmarks.py`（防漂移）；横向表 = 本模型 / Kokoro-82M / Piper 同机同集。**过程中抓到一个真 bug**：参考文本只做 `cn2an` 不够，原始用户文本必须先过 `normalize_text`（否则 `$12,500` → "十二,五百"，惩罚读对的系统）。证据 → [public-benchmark](public-benchmark.md) |
| P1-4 文档重排 | ✅ | **2026-12-01 完成英文层**，**2026-12-01 晚（分支 `docs/en-default`）改为英文默认**：`README.md`（英）/`README.zh-CN.md`（中）互链，`CONTRIBUTING.md`/`CONTRIBUTING.zh-CN.md` 同构，新增 `docs/README.md` 索引与 `docs/en/deployment.md`，社区健康件（CODE_OF_CONDUCT/SUPPORT/PR 模板），`scripts/check_docs_i18n.py` 进 CI；`configs/config_zh.json` 入库，使 CI 与前端测试不再依赖 gitignored 的 `data/config_zh.json`。**内部文档仍未搬迁**（ROADMAP/AGENTS/CHANGELOG/reference 被 500+ 处链接与发布脚本引用，纯格式收益、破坏面大），改为文档表显式分流「用户文档 vs 内部文档」。 |
| P1-6 人耳 MOS | ✅ 声明 | **2026-12-01 显式声明**：卡片新增「There is no human MOS (deliberate)」小节 + Limitations 一条；`docs/en/faq.md` 同步（为什么不做、内部小样本只听"是否更差"、不构成评分）。**没有做面板**，所以状态是"声明而非完成" |
| P2-1/2 demo | 🟡 | wasm 演示 **已交付**（`demo/`，2026-11-30）；**浏览器端中文 G2P 评估已补**（2026-12-01，[browser-g2p-port](browser-g2p-port.md)：JS 移植逐字符 100 %、数据 6.43 MB gzip / 4.71 MB brotli）。演示仍未接"任意文字"输入 = 产品决定。Gradio Space 未做 |

**执行中发现并修正的三处口径问题**（比新增文件更重要）：

1. **卡片不能引用"配对估计"当绝对值**：v1.2 发版文案里的 zh CER 8.44 % 是**配对 CER**，同一评估集的绝对读数是 **8.49 %**（教师 8.84 %）。卡片改用绝对值 + 同集 pair，并保留"不作更好听声称"。
2. **英文 WER 必须与音频版本绑定**：第一次跑的是 `out/eval/g3`（v1.1 音频，3.28 %）；卡片发布的是 v1.2 权重，因此重跑到 `g3_v12`（3.31 %）——两次一致，但"用旧音频测新模型"这类错必须显式避免。
3. **`reproduce_key_numbers.py` 的 MISSING 不是 0**：第一次跑出 2 mismatch / 3 missing，原因是 JSON 键名（`mos_mean` vs `mean`）与评估集版本（`g3` vs `g3_v12`）。三值语义在这里真的抓到了一次"卡片与产物不一致"。

**剩余（2026-12-01 更新）**：P0-5 的 381+144 处内部指针未批量改写；P2-1 Gradio Space；P2-3 端侧瘦身；P2-4 sherpa；P2-5 多音色；P2-6 性能可移植性表。**P1 已全部收口**（P1-3 公开评测集与横向基线、P1-4 英文文档层、P1-6 无人耳 MOS 的显式声明）。**GPL 法务结论仍是发布前置**（`THIRD_PARTY_LICENSES.md` 已写成可交法务的清单）。

*本文的 §1–§10 是审计与计划；§11 是本轮执行回执。估时未含法务与外部评审等待时间。*

---

<a id="s12"></a>
## 12. 执行回执（2026-12-03）：上线 GitHub / HuggingFace 的最后三处阻塞

审计方式：不给结论、只给可复现的读数。全部在**干净 clone**（`git archive main | tar -x`，即 GitHub 上会拿到的那 272 个文件）里跑，不在工作树里跑——工作树里有 `models/`、`.tmp/`，会把「缺产物」测成「有产物」。

### 12.1 三个阻塞（都不是内容问题）

| # | 现象（实测） | 根因 | 修法 |
|---|---|---|---|
| 1 | CI `contract` py3.10 leg 在 `pip install` 阶段无解：`onnxruntime==1.30.0 has no wheels with a matching Python implementation tag (cp310)` | PyPI 上该版本只有 `cp311/cp312/cp313/cp314` 轮子；`pyproject` 却声明 `>=3.10`、matrix 里也有 3.10 | `requires-python = ">=3.11"`；matrix `["3.11","3.12"]`；badge 与两份 deployment 文档同步 |
| 2 | `frontend` job（`PARADEE_ZH_REQUIRE_FRONTEND=1`）3 个测试红：`Failed: shipped ONNX model missing` / `English G2P data missing`×2 | 该开关把**缺 gitignore 产物**也判成失败；CI 里产物永远不存在 | 新增 `PARADEE_ZH_REQUIRE_ARTIFACTS`：产物缺席 → skip，前端缺席 → fail；`test_phoneme_contract.make_tts()` 补 `importorskip("misaki")`（「有模型、没前端」此前是 4 个 FAIL） |
| 3 | HF staging 是**旧的**：卡片缺 `pretty_name`/`model-index`，`paradee_zh.py` 少 12-02 的 `_repair_oov` 修复，目录含 `__pycache__/*.pyc`（且被打进 `SHA256SUMS`）；而 `--check` 是**绿的** | `--check` 只校验 staging 自身自洽，不比对源 | `build_hf_release.py` 加三道门：与当前源逐字节比哈希（freshness）、禁 junk、`SHA256SUMS` 三类漂移（多余/缺失/改动）；`build()` 写 manifest 前先清 `__pycache__`；另加 `--upload`（验登录 + 拒绝 `hf-mirror` endpoint） |

### 12.2 修完之后的读数

```
干净 clone · py3.12:  pip install -e ".[dev]" PASS · paradee_zh.py --selftest PASS · pytest PASS
干净 clone · py3.11:  同上 PASS
干净 clone · REQUIRE_FRONTEND=1: pytest PASS（产物类测试正确 SKIP，不再是 FAIL）
工作树 · pytest（含前端+模型）: PASS
gates: check_doc_links / check_docs_i18n / check_release_hygiene / check_repo_structure / check_presentations / build_site --check 全 PASS
build_hf_release --check: 32 files · 45.13 MB · freshness 24/24 · 零 junk · SELF-CHECK PASS
```

### 12.3 标签锚点（不编造 provenance）

`baseline/*_manifest.json` 的 `git_commit` 就是每次交付的锚：`v1.0.0 3956f42` / `v1.1.0 9959b1c` / `v1.1.1 da239ac`（权重与 v1.1 逐字节相同）/ `v1.2.0 073fdbd` / `v1.2.1 be3dc5e`。按此补打 annotated tag。
`v0.1.0`–`v0.4.0` 在 CHANGELOG 里只有「落地时间」、没有 commit 记录 ⇒ **不补**：用一个猜的时间点打 tag 等于伪造 provenance，比缺 tag 更糟。

### 12.4 上传前置（用户侧）

`hf auth whoami` → `Not logged in`；`green-dalii` 在 Hub 上 404（GitHub 与 HF 账号名不同）；shell 里 `HF_ENDPOINT=https://hf-mirror.com` 是**读镜像**，上传前必须 `unset`。命令：`unset HF_ENDPOINT && hf auth login`，然后 `python scripts/build_hf_release.py --check --upload --repo-id <HF用户>/paradee-zh-8m-bilingual --private|--public`。

---

<a id="s13"></a>
## 13. 发布回执（2026-12-03）：GitHub / Pages / Release / HuggingFace

| 去处 | 状态 | 实测 |
|---|---|---|
| GitHub | public | `github.com/green-dalii/paradee-zh` · 408 commits · 274 文件 6.6 MB · CI 三绿 |
| Pages | 已部署 | `green-dalii.github.io/paradee-zh/`（14 页 + `zh-CN/`，全部 200，deploy 19 s） |
| Release | `v1.2.1` | int8 onnx + config + VERSION.txt；下载后 sha256 `1edd554d…2013c9a3` |
| Tags | 6 个 | `v0.0.1` + `v1.0.0`/`v1.1.0`/`v1.1.1`/`v1.2.0`/`v1.2.1`（锚 = manifest 的 `git_commit`） |
| HuggingFace | public | `greenerdalii/paradee-zh-8m-bilingual`；front matter 解析正确（license / pipeline_tag / language / model-index） |

**首次真上传抓到两个只在真网络下才出现的坑**：
1. **Xet 传输卡死**：默认路径下 `hf upload` 18 分钟只发出 64 KB（`nettop` 实测），既不上报错也不超时；`HF_HUB_DISABLE_XET=1` 后同一文件稳定 ~60 KB/s。→ 已写进 `build_hf_release.py` 的文档串与发布命令；慢是网络事实，不是工具缺陷。
2. **`hf upload` 没有 `--public`**：只有 `--private/--no-private`，多传一个 `--public` 直接 usage error（exit 2）。→ CLI 保留 `--public` 作为无副作用的显式开关，内部只在 `--private` 时追加参数。

**上游归属补全**：模型卡新增 `## Relationship to Paradee (upstream)`，README 新增 `## Built on Paradee` —— 论文 `arXiv:2610.06817`、上游模型 `sahilmahendrakar/Paradee-8M-v1.3`、上游代码仓；明确「继承：两半解耦 / ~8M 预算 / 教师语料蒸馏 / v1.3 热启动权重」与「增量：普通话 + 句内 zh↔en 混读 + 178 槽词表 + 24,022 句语料 + 三声修复 + int8 导出 + 运行时」；并写明**上游 v1.3 覆盖 en/hi/fr/es、一句一语言、不支持中文**（论文描述 v1.0）。

**图**：`scripts/make_figures.py` 从 `release/README.md`、`release/benchmarks/BENCHMARKS.md`、`sizes.json` 渲染三张 PNG（held-out vs 教师、size-vs-CER 横向、真实占用），`fig_horizontal` 用「虚线前沿 + 左下三角着色 + 箭头」把「越小越准越好」表达成一个方向。`--check` 不需要 matplotlib，进 CI，并断言**图里的数字逐字仍在模型卡里**。
