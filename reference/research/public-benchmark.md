# 公开评测集与横向基线（P1-3，2026-12-01）

> 单一职责：回答「**每个系统在同一批固定句子上、同一台机器、同一套仪器下，各自是什么数**」，
> 以及「**这张表能说明什么、不能说明什么**」。
> 不重复模型卡（[release/README](../../release/README.md)）、不重复部署（[deployment](../../docs/zh-CN/deployment.md)）、
> 不重复内部门禁（[ROADMAP §4](../../ROADMAP.md#gates)）。
> 交付物：`release/benchmarks/`（公开句表 + 渲染表 + 逐句结果）、`scripts/public_bench.py`（harness）、
> `tests/test_benchmarks.py`（防漂移）。

---

## 0. 结论速览

| 问题 | 答案 |
|---|---|
| 句子表 | **400 句**（200 中文 / 100 英文 / 100 中英混读），**本项目原创撰写**，Apache-2.0，无第三方文本 ⇒ 可公开发布、可复现 |
| 能不能逐句追 | 能。`release/benchmarks/results/<system>.jsonl` 每个系统一行一句：id / 类别 / 转写 / 分数 |
| 横向可比 | 三个系统各自跑**自己的用户路径**（我们的 int8 运行时、`kokoro` pip 包、`piper-tts`），同机同集同仪器 |
| 最重要的发现 | **把"模型质量"和"前端能力"分开算**，否则聚合分会把运行时的文本规范化功劳记成模型更好听（§4.3） |
| 表不能证明什么 | 没有人耳 MOS；UTMOS 在本栈不可跨系统排序；单机单平台；句子由我们撰写，绝对 CER/WER **不可**与教师语料 holdout 的 8.49 % / 3.31 % 混用（§6） |

---

## 1. 为什么需要它

发布前的所有数字都是**学生 vs 教师**、在**训练同分布 holdout** 上：它回答"蒸馏保真吗"，
不回答"凭什么用你不用 Kokoro-82M / Piper"。HF 上的第一问恰恰是后者。
审计（[hf-release-readiness](hf-release-readiness.md) P1-3）把它列为"发布必须"，判据写死为
「200 zh / 100 en / 100 cs 固定清单 + 参考文本；表含本模型 / Kokoro-82M / Piper 同机同集」。

## 2. 句子表的设计（以及为什么这样设计）

### 2.1 原创撰写，不使用语料

现有评测集的句子来自训练语料（中文 = Wikipedia `20231101.zh`，**CC BY-SA 4.0**）。把 600 句
原文放进发布仓会引入署名义务，也会让"评测集"与"训练分布"分不开——测出来的是保真度，不是泛化。
所以这 400 句**为本发布新写**：没有任何一句来自语料、维基或网络，许可就是 Apache-2.0。

代价必须写明：**句子是写的，不是从真实文本里抽样的**，所以绝对分数比教师语料 holdout 好看得多
（§6.1）。它的用途是**同一批句子上的横向比较**，不是替代 holdout。

### 2.2 分层（stratification）

| 语言 | 类别（句数） |
|---|---|
| zh 200 | news 40、number 32、dialogue 30、proper 21、polyphone 21、long 21（30–48 字）、tolerant 12、short 12、erhua 11 |
| en 100 | decl 30、question 20、list 15、quote 15、long 10、number_spelled 10 |
| cs 100 | cs1 40、cs2 28、cs3 22、cs_term 10 |

三条硬规则：

1. **英文行不含阿拉伯数字**。英文数字的口语化因人而异（"2024" 读 twenty twenty-four 还是
   two thousand and twenty-four），参考文本会变成口径噪音。数字全部走中文侧的规范化。
2. **中文/混读行含数字、货币、日期、时刻、区间**——这是"真实文本"的样子，也是前端能力的分水岭。
3. **`polyphone` 每句至少含一个"靠上下文定读音"的字**（为/行/长/重/还/差/了/得/地/着），
   `erhua` 含儿化，`long` 30–48 字（英文 8–30 词）。

### 2.3 参考文本 = 前端实际读的那段（本轮的**真 bug**）

AGENTS #12 要求参考文本必须过 `cn2an.transform(text,'an2cn')`。这在**已规范化过的语料**上成立
（语料生成时先跑了 `normalize_text`），在**原始用户文本**上不成立。第一版 harness 只做 cn2an，
实测产出：

| 原句片段 | 只做 cn2an（错） | 正确读音 |
|---|---|---|
| `$12,500` | 十二,五百 | 一万二千五百美元 |
| `14:05` | 十四:五 | 十四点五分 |
| `2026-08-14` | 二千零二十六负八负十四 | 二零二六年八月十四日 |
| `42,000` | 四十二,零 | 四万二千 |

后果**不是"稍微不准"**，而是**惩罚读对的系统、奖励读错的系统**：上游 Kokoro 的 pip 管线
**不做**数字规范化，它把 `12,500` 也读成"十二,五百"，于是与错参考"对上了"，中文 `number`
类 CER 只有 0.61 %；我们读了正确的一万二千五百，反而被判错。

修正：`ref_norm = cn2an.transform(normalize_text(text,'zh'), 'an2cn')`，并把中间量
`ref_spoken` 一起写进 manifest 供审计。回归测试 `tests/test_benchmarks.py::test_reference_uses_the_runtime_normaliser`
把这三个例子钉死。

修正前后同一批音频、同一批转写的重算（离线重算，无需重新解码）：

| 系统 | zh CER（错参考） | zh CER（正确参考） |
|---|---|---|
| ours | 2.75 % | **1.36 %** |
| kokoro82m | 1.26 % | **2.51 %** |
| piper | 9.46 % | **10.07 %** |

（上表用第一次渲染的音频离线重算。最终发布那一轮重新渲染后为 **1.36 / 2.34 / 10.35**：我们的音频逐字节确定、
两轮数值完全相同；Kokoro 与 Piper 每次渲染不同，差 0.1–0.2 pp 属随机性。**方向一致，量级一致。**）

这条比表格本身更有价值：**评测口径错了，方向会反**。

### 2.4 严格模式可读性 + 策略探针

400 句全部能被交付运行时在 **strict** 模式下读出来（音素长度 min 11 / p50 68 / p95 126 /
max 157，无切块）。原本 12 条 `tolerant` 句里有 4 条（URL、邮箱、含下划线的用户名、`#工单号`）
在 strict 下**按设计**拒绝，因此移入 `unreadable_probe.jsonl` 作为**策略探针**：
strict 抛 `OOVError`、tolerant 丢字并记进 `tts.last_dropped`。它们是"行为证据"，不是质量行。

### 2.5 不放独立数据仓

400 句 = 53 KB JSONL。另开一个数据集仓只会多一份要同步的版本，不带来可复现性。
`git tag` 就是句表版本，`eval_set.meta.json` 钉住 sha256（`fadc4d50…`）。

## 3. Harness：渲染与打分分开

`scripts/public_bench.py` 两个子命令，理由是一条纪律：**渲染脚本的 bug 不许藏在打分脚本里**。

| 子命令 | 做什么 |
|---|---|
| `synth --system {ours,kokoro82m,piper}` | 用一个系统渲染整套句子 → `manifest.jsonl` + `wav/` + `stats.json`（含 RTF、峰值 RSS、load_avg） |
| `report --dir` | 用仓库既有仪器打分（`asr_zh_cer.py` / `asr_en_wer.py` / `whisper_cs.py` / `utmos_score.py`）→ `table.json` + `BENCHMARKS.md` |
| `publish --dir --out` | 把渲染表与**逐句结果**抄进 `release/benchmarks/`（音频不进库） |

测量契约（与仓库其他门同一套口径）：

- **RTF** = 批次墙钟 / 批次音频时长，**不含模型加载**；只在**空载**机器上有意义，`stats.json`
  记录 `load_avg_1m` 让读者自己判断。
- **峰值 RSS** = 进程退出时 `ru_maxrss`，**一个系统一个进程**。
- **三值**：某个系统做不了的桶（Piper 没有中英混读音色）写 `n/a` 并给理由；**缺音频记错误数，
  绝不记 0 分、绝不判 PASS**。
- **不写死音色**：名字与语言标签经 `scripts/voices.py` 从 `data/config_zh.json` 推导（AGENTS #7）。

## 4. 三个系统怎么配（公平性）

| 项 | 处理 | 理由 |
|---|---|---|
| 混读（cs）的前端 | Kokoro 也传 `en_callable`（misaki ZHG2P v1.1 + spacy） | pip 版 `KPipeline` 默认 `en_callable=None`，会**静默丢英文词**。那样测到的是前端缺陷，不是模型差异 |
| 数字/货币/日期格式 | **不做**对称加固，各按默认路径跑 | 这是产品差异：我们的运行时做规范化，上游不做。用 §4.3 的"核心文本 / 前端模式"拆分把它标清楚，而不是悄悄抹平 |
| 量化 | 我们 int8（交付件），Kokoro fp32，Piper fp32 | 交付的就是 int8；int8 与 fp32 的差已在噪声地板内 |
| 线程 | 我们 2 线程；Kokoro 与 Piper 用其默认（CPU） | 各自最优的默认路径 |
| 设备 | 全部 CPU，同一台 M1 Pro | 端侧叙事就是 CPU |

## 5. 结果

> 渲染表与逐句明细：[BENCHMARKS.md](../../release/benchmarks/BENCHMARKS.md)、`release/benchmarks/results/`。
> 数字由 `scripts/public_bench.py report` 生成，`publish` 落盘；下面这张是 2026-12-01 的发布读数。

| 系统 | 参数 | 下载体积 | zh CER ↓ | en WER ↓ | cs CER ↓ | cs 英文词召回 ↑ | UTMOS zh | load s | RTF ↑ | 峰值 RSS |
|---|---|---|---|---|---|---|---|---|---|---|
| **ours (int8 ONNX)** | 7.885 M | **8.1 MB** | **1.36 %** | 0.16 % | **3.70 %** | **0.877** | 3.594 | 0.26 | **47.0×** | 1570 MB |
| **Kokoro-82M (fp32)** | 82 M | 约 330 MB（`.pth`）+ 前端 | 2.34 % | **0.08 %** | 4.40 % | 0.864 | 4.012 | 3.18 | 8.5× | 4120 MB |
| **Piper (fp32 onnx)** | ~63 M | 60.3 MB/音色 | 10.35 % | 0.23 % | n/a | n/a | 3.736 | 0.39 | 39.0× | 768 MB |

### 5.1 聚合分与"模型分"不是一回事

| 系统 | 核心文本 CER（156 句） | number + tolerant CER（44 句） |
|---|---|---|
| ours | 1.58 % | **0.59 %** |
| kokoro82m | **1.13 %** | 6.63 % |
| piper | 8.46 % | 17.04 % |

**核心文本上教师（Kokoro）比学生好 0.45 pp，符合预期**（蒸馏学生不可能更好）。聚合分反超，
100 % 来自运行时把数字/货币/日期/时刻/符号先规范化了，而上游 pip 管线不做这件事：
`number` 类 ours **0.12 %** vs Kokoro **7.45 %** vs Piper **16.57 %**；`tolerant` 类 1.83 / 4.45 / 18.30。
**所以正确的说法是"我们的运行时更会读这些格式"，不是"我们的模型更好"。**

分项里还有两个值得记的读数：`erhua` 教师 5.89 % vs 学生 9.28 %（儿化是学生的弱项）；
`cs3`（3 个英文术语）学生 1.89 % vs 教师 3.33 %、`cs_term` 4.86 % vs 7.76 %（混读优势延续到公开集）。

### 5.2 速度与占用

- RTF（批次口径，2 线程，**渲染时机器 load 4.7–7.2**，非空载）：ours **47.0×**、Piper 39.0×、Kokoro 8.5×。
  空载验收口径的 1T/2T 读数是 **37.3× / 54.5×**（`baseline/v1.2.1_manifest.json`）。
- 峰值 RSS：ours **1570 MB**（含英文前端 spaCy+torch；**纯中文部署 567 MB**）、Kokoro **4120 MB**（zh+en 两套 82M 常驻）、Piper 768 MB。
- 加载：ours 0.26 s、Piper 0.39 s、Kokoro 3.18 s。

## 6. 威胁与不能说的话

### 6.1 绝对分数不可与 holdout 混用

这 400 句是我们写的、干净的、长度受控的文本；教师语料 holdout 是 Wikipedia 长句。同一模型在
两套集上的绝对 CER 差 2–5 倍是正常的。**跨集只许比排名，不许比数值。**

### 6.2 没有人耳 MOS

n=0。表里所有"质量"列都是仪器列，而 UTMOS 在本栈**对静音时长单调**（r=+0.977），不能跨系统排序。

### 6.3 单机单平台

RTF/RSS 只有一个平台（Apple M1 Pro，CPU）。x86、手机、浏览器都没有行。

### 6.4 句子是我们写的

好处是许可干净、类别可控；坏处是分布窄、偏书面、无方言/口音、无语速变化。它是一个**可复现的
比较器**，不是"真实世界文本的代表样本"。

### 6.5 前端差异是真实的，但不是"模型更好"

见 §4.3 的拆分。把 `number`/`tolerant` 行的优势说成"模型质量更好"是错的表述。

## 7. 复现

```bash
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
SET=release/benchmarks/eval_set.jsonl
OUT=out/bench/p13
$PY scripts/public_bench.py synth --system ours       --set $SET --out $OUT/ours --threads 2
$PY scripts/public_bench.py synth --system kokoro82m  --set $SET --out $OUT/kokoro82m
$PY scripts/public_bench.py synth --system piper      --set $SET --out $OUT/piper \
    --piper-zh …/zh_CN-huayan-medium.onnx --piper-en …/en_US-lessac-medium.onnx
$PY scripts/public_bench.py report  --dir $OUT --out $OUT
$PY scripts/public_bench.py publish --dir $OUT --out release/benchmarks
```

## 8. 文件

| 路径 | 是什么 |
|---|---|
| `release/benchmarks/eval_set.jsonl` | 400 句固定清单（Apache-2.0） |
| `release/benchmarks/eval_set.meta.json` | 计数 / sha256 / 音素长度包络 / 校验方式 |
| `release/benchmarks/unreadable_probe.jsonl` | 4 条 strict 拒绝样例（策略探针） |
| `release/benchmarks/BENCHMARKS.md` | 渲染表（含按类别、核心/前端拆分、RSS 注解） |
| `release/benchmarks/results/*.jsonl` | 逐句结果（id/类别/转写/分数） |
| `scripts/public_bench.py` | harness（synth / report / publish） |
| `tests/test_benchmarks.py` | 防漂移（sha256、计数、参考文本规则、音素包络、探针仍被拒绝） |

---

## 8. 第 2 轮：新增 MeloTTS 与 PrimeTTS v2.1（2026-12-01 晚）

### 8.1 为什么有第 2 轮

第 1 轮只有三行，用户三点质疑全部成立（逐条见
[public-benchmark-candidates](public-benchmark-candidates.md) §0）：Piper 不是"小体积双语 TTS"
（中文只有一个音色、espeak 前端、训练数据许可 Unknown）、Kokoro 那行是**两个 checkpoint 的组合**
（v1.1-zh + v1.0，标签写成 "Kokoro-82M" 会被读成纯 v1.0）、只支持英文的系统没有比较意义。

本轮改动：

1. 新增 **MeloTTS-Chinese + MeloTTS-English-v3**（≈52 M，MIT，44.1 kHz，官方称中文模型支持中英混读）。
2. 新增 **PrimeTTS v2.1**（37.9 M，Apache-2.0，16 kHz，中文台湾腔 + 英文 + 句内混读 + 实体规范化）。
3. 表格改成**四列体积**：参数 / 权重 / 运行时 / 安装（定义与测量脚本见
   `release/benchmarks/README.md` 与 `scripts/bench_size.py`）。
4. 修正两处旧错：Piper 参数量 **15.65 M**（旧表把字节数 63 MB 当成了参数量）、
   Kokoro 行标签写清 `v1.1-zh (zf_023) + v1.0 (af_heart)`。

### 8.2 结果（同一 400 句、同一仪器）

| 系统 | 参数 | 权重 | 运行时 | 安装 | zh CER | en WER | cs CER | cs 英文召回 | RTF | 峰值 RSS |
|---|---|---|---|---|---|---|---|---|---|---|
| **本模型 int8** | 7.885 M | **8.1 MiB** | **138.8 MiB** | 374.7 MiB | **1.36 %** | 0.16 % | **3.70 %** | **0.877** | 47.0× | 1570 MB |
| Kokoro（教师组合） | 82 M | 624.1 | 1192.2 | 1424 | 2.34 % | **0.08 %** | 4.40 % | 0.864 | 8.5× | 4120 MB |
| Piper（VITS + espeak） | 15.65 M | 120.5 | 243.9 | **268.9** | 10.35 % | 0.23 % | n/a | n/a | 39.0× | 768 MB |
| MeloTTS（CN+EN） | 51.851 M | 396.1 | 2541.2 | 3814 | 6.24 % | 0.85 % | 13.05 % | 0.633 | 5.3× | 5166 MB |
| PrimeTTS v2.1 | 37.9 M | 111.5 | 1407.2 | 1596 | 8.88 % | 3.81 % | 10.73 % | 0.724 | 17.2× | 1988 MB |

核心文本 vs 前端类（中文行）：

| 系统 | 核心文本 CER（156） | 数字 + 容错 CER（44） |
|---|---|---|
| 本模型 | 1.58 % | **0.59 %** |
| Kokoro | **1.13 %** | 6.63 % |
| Piper | 8.46 % | 17.04 % |
| MeloTTS | 3.86 % | 14.68 % |
| PrimeTTS | 7.65 % | 13.24 % |

### 8.3 读出来的四件事

1. **8 M 的模型仍然不如 82 M 教师（核心文本 1.58 % vs 1.13 %），但比同量级选手好**：
   MeloTTS 是 52 M（6.5×）、PrimeTTS 是 37.9 M（4.8×），核心文本 CER 分别是我们的 2.4× 与 4.8×。
2. **聚合第一名的来源仍是前端**：我们的数字/容错类 0.59 %，其余系统 6.6–17.0 %；这一栏是运行时
   规范化的功劳，不是声学模型（第 1 轮已用拆分表说明，本轮四个系统同向复现）。
3. **"能读"与"读对"是两件事**：MeloTTS 与 PrimeTTS 都自称支持中英混读，但混读 CER 是
   13.05 % / 10.73 %、英文词召回 0.633 / 0.724，而我们是 3.70 % / 0.877。混读不是"支持就行"。
4. **PrimeTTS 的英文短板**：en WER **3.81 %**（我们的 24 倍），说明它的 zh-TW 前端 + 中英混合
   训练对纯英文句不友好；它自己的模型卡宣称 held-out CER 0.059，在我们的集上是 8.88 %——
   跨语料、跨口音的绝对 CER 不可直接搬用。

### 8.4 体积：三个数字必须分开说

- **权重**：我们 8.1 MiB，是第二小（PrimeTTS 111.5）的 **1/14**，是 Piper 单音色的 **1/15**。
- **运行时**（权重 + 必需前端数据 + 推理引擎）：我们 138.5 MiB，仍最小；Piper 243.9、
  PrimeTTS 1407（g2pw 的 600 MB 多音字模型 + torch）、Kokoro 1192、MeloTTS 2541（两份 BERT）。
- **安装**（全新 venv）：我们 **374.7 MiB**，仍不是最小——**268.9 MiB 的 Piper 更小**。
  第一版量出 908 MiB，原因查清了：`misaki[en]` → `spacy-curated-transformers` →
  `curated-transformers` → **torch 566 MiB**；而运行时只 `import spacy`（`en_core_web_sm`
  是 tok2vec 管线，不是 transformer 管线），torch 从未被用到。2026-12-01 把默认 `en` extra
  改成直接列 `[en]` 的依赖、不装 torch（证据：torch 不在环境里时，24 句 zh/en/cs 音频**逐字节相同**，
  英文 WER 仍 0.16 %）；`en-full` 保留重栈。**"权重 8.46 MB / 运行时 138.8 MiB / 安装 374.7 MiB
  / 纯中文 203 MB"是四个数**，只写第一个会被合理质疑。

### 8.5 口径与限制（本轮新增）

- MeloTTS 渲染时机器负载 **13.65**（1 分钟均值），它的 RTF 5.3× 是**保守下限**；PrimeTTS 渲染时
  负载 5.46。所有 RTF 只在本表内横向比较。
- MeloTTS 与 PrimeTTS 都是随机系统（VITS 采样），每句只渲染一次，未挑样本。
- 两处适配器偏差（`num_workers=0`、关 MPS 检测）已在
  [candidates §3.7](public-benchmark-candidates.md) 预注册，只改运行配置、不改算法。
  PrimeTTS 默认 `num_workers=2` 在 macOS 上 8.0 s/句，改 0 后 20–190 ms/句。
- 台湾腔：PrimeTTS 用 zh-TW 音色读简体普通话文本，两岸读音差会计入 CER（这是它 8.88 % 的一部分）。

### 8.6 下一轮（阶段 B，未开跑）

ZONOS3-Mini（100 M 激活 MoE，CPU 包 1.11 GB）与 Qwen3-TTS-0.6B（0.9 B，2.33 GB）。
预注册与中止规则见 [candidates](public-benchmark-candidates.md) §4。
