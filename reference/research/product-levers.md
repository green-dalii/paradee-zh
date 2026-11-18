# 工程 / 产品面杠杆：哪些改动用户真的能感知，以及怎么量化（2026-11-17 18:20）

> **一句话**：模型本身已经不是瓶颈（8.46 MB、35× 实时、同句两次调用逐字节相同、合成只要音频时长的 3 %）；
> 用户能感知的瓶颈**几乎全在模型外面**——首次出声约 6 s、长句中间插 870 ms 静音、每两句之间 0.8–0.9 s 死气、
> 贴一段带网址/emoji 的文本直接报错。**本文只做判据与排序，不开工**；开工与否由用户拍板。
>
> 约束：8M / int8 8.46 MB / 中英（含句内混读）/ M1 Pro 32 GB / **不重训**（只动推理、前端、打包、文档）。
> 音质线已关闭（`ROADMAP` 决策 #17），本文**不再提音质/多音色**。
> 所有数字是本文件新测的（除非标明"已有实测"），探针脚本在 `.tmp/bench/lever2/product_probe*.py`，
> 读数落 `.tmp/bench/lever2/product_probe{,2,3,4,5,6}.json`。
> ⚠️ 测量时机器上有训练在跑（MPS 占用），**纯 CPU 的延迟/内存读数按"量级"读**；门禁口径仍以空载 `scripts/rtf_bench.py` 为准。

## 0. 一句话结论

**用户能感知的瓶颈几乎全部在模型外面**：首次出声 **6.1–6.4 s**（其中 5.2 s 是中文前端在建 spacy/torch）、长句中间插入 **870 ms 静音**、每两句之间 **0.8–0.9 s 死气（占音频 19.8%）**、贴一段带网址/emoji 的文本**直接抛 OOV 崩溃**。而模型本身（8.46 MB、35× 实时、两次调用逐字节相同）已经不是瓶颈——合成 66 s 音频只要 2.1 s（**0.03× 音频时长**）。

---

## 1. 候选总表（先看这张）

| 顺序 | 候选 | 用户感知（具体场景） | 现状实测 | 改动代价 | 风险 |
|---|---|---|---|---|---|
| **1** | **冷启动 / 前端瘦身** | 点"朗读"后**干等 6 秒**才出第一个字；App 冷启动内存 ~950 MB | 首段音频 **6392 ms**、峰值 RSS **953 MB**、**torch 被导入** | **5 行**（把 `from misaki import en` 移进惰性 callable）+ 预热调用；0 字节、0 训练 | 低：音素**逐字不变**（已实测 zh-only 与混读两种） |
| **2** | **长句接缝 + 句间死气** | 超过约 130 汉字的句子，**中间卡 0.9 秒**；多句朗读时每句之间像"犹豫一下" | 接缝静音 **870 ms**（570 尾 + 300 头）；句间 755–935 ms；死气占 **19.8 %** | 拼接器 ~80 行 + 阈值常数；0 字节 | 中：P2 的"裁静音"曾让 UTMOS −0.04 ⇒ 只在**接缝**裁、必须耳测 |
| **3** | **文本前端容错 + 发布自检** | 贴一条带 **URL / emoji / 生僻字** 的句子 → **整句报错**；发布门默认路径指向 **v1.0 而不是 v1.2** | 29 条输入电池：**5 类硬 ERR**；`verify_artifact.sh:28` 默认 sha `7a0de5…` ≠ 交付 `1edd55…` | 容错层 ~120 行 + `self_check.py` ~80 行 + `NOTICE`/lock 文件 | 低（不改音频），但**不改就一定会在用户手里炸** |
| 4 | 确定性推理 | 同一句两次播放**完全一样**（已达成）；但"换线程数就变"会影响回归测试 | 两次调用逐字节 **相同**；threads 1 vs 4 **max\|Δ\|=9.4e-5（0.001×RMS，不可听）**；换 `NOISE_SEED` max\|Δw\|=0.174（2.74×RMS） | 文档 + 测试约定；0 字节 | 低（把"同 threads"写进契约） |
| 5 | 首包 / 流式 | 已预热后**首字 74–215 ms**；长文播报**不会卡** | 首包：单句 82–165 ms、段落 75 ms、278 字长段 215 ms；66 s 音频合成 2.1 s | 只需"启动预热"，不需改流式 | 低 |
| 6 | 语速控制 | 用户拖 0.7×–1.3×，**不变调**（不是快进磁带） | 0.7/1.0 时长比 **1.435**（理想 1.429）；F0 比 **0.981** | 暴露参数 + 极端 speed 的 CER 复核 | 低-中：speed≠1 超出训练分布（未测 CER） |
| 7 | 时间戳 / 字幕 | 卡拉OK 高亮**中文早 90 ms**；英文有 0.25 s 头部偏移（但正确） | en 首词 0.25 vs 有声 0.26 ✓；zh 首字 0.00 vs 有声 0.09；覆盖 en 67.6 % / zh 93.3 % | 偏移校正 ~20 行 | 低（但对外必须写"中文为近似"） |
| 8 | 打包交付 | 下载到 **48.7 MB 的目录**（16 个 wav + fp32）而不是 8.46 MB；许可不明 | 目录 48.68 MB；无根 `LICENSE`/`NOTICE`/`requirements`；`espeak-ng` 是 **GPL-3** 家族 | 打包清单 + NOTICE + lock | 中：GPL 链条需要法务结论（**未核实**） |

---

## 2. 冷启动 / 前端瘦身（顺序 1，用户感知最强）

### 2.1 用户感知（具体场景）

用户点"朗读"→ **6 秒内什么都没发生**（不是"慢"，是"像卡死了"）。在 60 秒的会议纪要里这是可接受的；在"点一下听一句"的交互里是致命的——用户很可能以为没响应而再点一次（**这是推测，没有行为实测**）。

### 2.2 为什么是 6 秒：分解（独立进程实测）

| 阶段 | 耗时 | 累计 |
|---|---|---|
| `import paradee_zh`（numpy + onnxruntime） | 47 MB（这是 RSS，不是耗时） | — |
| ONNX session（8.46 MB int8, 1 thread） | **280–305 ms** | 305 ms |
| `g2p("zh")` ← **`from misaki import en, espeak` 在函数顶层** | **5846 ms** | 6.15 s |
| 第一次 `phonemize` | 440 ms | 6.6 s |
| **端到端：全新进程 → 第一段音频** | | **6126 ms**（墙钟 7417 ms 含解释器启动） |

拆开看它到底在给谁付钱（`import X` 单独计时）：

| import | 耗时 | 拉起 torch？ | 拉起 spacy？ |
|---|---|---|---|
| `misaki.zh`（中文 G2P 本身） | **228 ms** | 否 | 否 |
| `misaki.espeak` | 243 ms | 否 | 否 |
| **`spacy`** | **1278 ms** | **是** | 是 |
| **`misaki.en`** | **1381 ms** | **是** | 是 |
| `zh.ZHG2P()`（只建中文，不给 en_callable） | 1170 ms | 否 | 否 |

⇒ **纯中文会话根本不需要 spacy/torch**，但 `scripts/paradee_zh.py:206-213` 在 `g2p()` 的第一行就 `from misaki import en, espeak`，并且**立刻构造** `en.G2P(...)`（因为它要当 `en_callable` 塞进 `ZHG2P`）。中文句子一个英文字母都没有时，这 5 秒+450 MB 白付。

### 2.3 三个形态的对比（独立进程，同一台机器）

| 形态 | 首段音频 | 峰值 RSS | torch 被导入？ |
|---|---|---|---|
| **A 现状**（顶层 import + 立刻构造 en G2P） | **6392 ms** | **953 MB** | 是 |
| **B 只把"构造"推迟**（import 仍急） | 3751 ms | 817 MB | 是 |
| **C import 和构造都推迟**（推荐） | **2433 ms** | **589 MB** | **否** |

**C 的改法（零字节、无训练）**：`scripts/paradee_zh.py:206-241` 的 `g2p()` 里

```python
from misaki import zh
holder = {}
def call(t):
    if "en" not in holder:                       # 只有真出现拉丁字母才建
        from misaki import en, espeak            # ← import 也必须在这里
        holder["en"] = en.G2P(trf=False, british=False,
                              fallback=espeak.EspeakFallback(british=False), unk="")
    return holder["en"](t)[0]
self._g2p[lang] = zh.ZHG2P(version="1.1", en_callable=call)
```

**正确性已实测**：纯中文句与混读句（`帮我 check 一下 latency，然后 ping 我。`）的音素串与现状**逐字相同**（`product_probe4.json` 的 `音素与急切一致: True` / `混读音素逐字一致: True`）。⇒ 不破坏 G4 G2P 门（`scripts/g2p_consistency.py` 比的是音素串，不是 import 图）。

### 2.4 怎么量化

| 项 | 指标 | 仪器 | 能测到的最小差 |
|---|---|---|---|
| 冷启动 | **`first_audio_ms`**（新进程 → 第一个音频样本） | 独立子进程 + `time.perf_counter()`（见 `product_probe6.py`） | 单次复现性 ~±5 %（今天 3 次读数 6013/6139/6392 ms，机器非空载）⇒ 判 <200 ms 的改动要 **5 次取中位** |
| 内存 | **`ru_maxrss`**（峰值 RSS） | `resource.getrusage` | 粒度 1 MB；判 <20 MB 的改动要多次 |
| 依赖 | **`"torch" in sys.modules`** | 同一进程断言 | 二值（0/1） |
| 回归 | 音素串 sha256（zh-only + 混读 + 金句 34 句） | `scripts/golden_check.py`（已有） | 逐字符 |

### 2.5 代价与风险

- 代价：**改 5 行**（`scripts/paradee_zh.py`），加一个"启动即预热"的调用约定（App `onCreate` 里跑一次 `tts.phonemize("预热。","zh")`）；人时 <1 h，0 机时，0 字节。
- 风险：① 混读首句会多付 1.5–3.5 s（首次遇到英文词时构造 en G2P）——对"中英混排文档"要**预热时同时喂一句混读**；② `misaki.zh` 的 `en_callable` 契约是返回**字符串**（返回 tuple 会 `TypeError`，我第一版就踩了）⇒ 必须在 `call` 里取 `[0]`。
- 附带收益：RSS 589 MB 仍不低（jieba + pypinyin 大词典），但**峰值降到 953 MB 的 62 %**——理论上能进 1 GB 容器（**未在容器里实测**）；953 MB 时很多轻量运行时会被 OOM 直接杀掉。

---

## 3. 长句接缝 + 句间死气（顺序 2，最像"卡顿"）

### 3.1 用户感知（具体场景）

1. 用户粘一段 200 字没有句号的中文（会议转写、字幕稿）→ 播到一半**卡住 0.9 秒**，像缓冲/像断流。
2. 正常多句朗读：每句之间停 **0.8–0.9 s**，整体像"说一句、想一下"。对照感知阈值：**流利停顿中位 186 ms、最小"犹豫"停顿 505 ms**（Ruder & Jensen 1973, [doi:10.2466/pms.1973.36.1.47](https://doi.org/10.2466/pms.1973.36.1.47)）⇒ 我们的句间停顿**全部落在"犹豫"档**。

### 3.2 实测（10 ms 能量帧，−40 dB 门限）

**块内接缝**（`scripts/paradee_zh.py:291-302` 的 `_split`，`MAX_PHONEMES=510`）：

| 输入 | 音素 | 块 | 接缝静音 |
|---|---|---|---|
| 204 字无标点中文 | 683 | [509, 173] | **570 ms（上块尾）+ 300 ms（下块头）= 870 ms** |

**句间死气**（`scripts/paradee_zh.py:333-351` 的 `stream()` 逐句 yield，客户端直接拼接播放）：

| 句对 | 尾静音 | 下句头静音 | 合计 |
|---|---|---|---|
| 0→1 | 675 ms | 260 ms | **935 ms** |
| 1→2 | 705 ms | 140 ms | **845 ms** |
| 2→3 | 675 ms | 80 ms | **755 ms** |
| 3→4 | 90 ms | 240 ms | **330 ms** |
| **段落合计** | | | **2.87 s / 14.45 s = 19.8 %** |

（对照：单句「你好。」音频 1.35 s，其中头 240 ms + 尾 770 ms = 1.01 s 是静音。这是教师遗产，不是 bug；但**逐句拼接时它会被复制 N 次**。）

### 3.3 怎么量化

| 项 | 指标 | 仪器 | 最小可测差 |
|---|---|---|---|
| 接缝静音 | 边界左右连续"非可听帧"的毫秒数 | 10 ms 能量帧（`product_probe2.py` 的 `env_silence`） | **±10 ms** |
| 死气占比 | Σ句间静音 / 总音频 | 同上 | ±1 pp（n≈5 句段落） |
| 爆音/削波 | 边界 ±30 ms 内 RMS 突变、样本级 max\|Δ\| | 同上 + 波形差分 | 单样本级 |
| 可听性 | 用户是否把停顿判成"卡顿/怪" | **否决式耳测**（n≥24，见 §11） | 1 句 |

### 3.4 代价与风险

- 代价：拼接器 ~80 行（裁剪 + 20 ms 交叉淡化）；人时 0.5 天，0 机时，**0 字节**（纯运行时）。
- 风险（必须写清楚）：**P2 的 NO-GO 不能直接搬来否掉这条**。P2 做的是"头 ≤80 ms、尾 ≤250 ms 全裁"、判据是 UTMOS，结果 zh −0.061（`p2-silence-trim.md`）。本条是"**只在多句/多块拼接处**把上块尾巴裁到 ≤300 ms、末块不动"，是**不同的实验**，且必须用**产品判据**（等待时间 / 否决式耳测）判，不能再用 UTMOS 当门。
- 别忘了另一半：`MAX_PHONEMES=510` 而**语料是按 ≤250 音素切句训练的**（AGENTS §2 #3）⇒ 509 音素一块已经**超出训练分布 2 倍**，这既可能带来接缝，也可能带来"抢节奏"。**把常数降到 250** 是一行改动，但会**增加**接缝数量——必须和拼接器一起做。

---

## 4. 文本前端容错 + 发布自检（顺序 3，会崩在用户手里）

### 4.1 用户感知（具体场景）

用户在输入框里贴了「详见 https://…」「好的👍」或一句带生僻字/韩文的话 → **整句报 `OOVError`**（不是少读一个字，是什么都不读）。这是**当前唯一会直接把用户挡在外面的行为**。

### 4.2 实测：29 条输入电池（`product_probe.py` §6）

| 类别 | 例句 | 结果 |
|---|---|---|
| 货币 / 千分位 / ISO 日期 / 中文日期 | `¥1,280`、`268,000`、`2024-03-05` | ✅ 读对（`1280元`、`268000`、`2024年3月5日`） |
| 负数 / 摄氏度 / 乘号 / 约等号 / 时钟 | `-5℃`、`3×5`、`≈20`、`9:30` | ✅ `负5摄氏度`、`3乘以5`、`约20`、`9点30分` |
| 电话 / 长数字 | `400-800-1234`、`20240305001` | ✅ 逐位（`四零零八零零一二三四`） |
| 百分比 / 小数 / 分数 | `12.5%`、`3/4` | ✅ `百分之十二点五`、`四分之三` |
| 破折号范围 | `3-5天`、`3 – 5 天` | ✅ `3到5天` |
| **百分比范围（半角连字符）** | `10%-20%` | ❌ **读成「百分之十负百分之二十」**（连字符被当负号；`_RANGE` 要求"数字-数字"） |
| **百分比范围（en dash）** | `10%–20%` | ❌ **硬崩 `OOVError`**（`–` 不在 `_SYMBOLS`，`_RANGE` 也够不着） |
| **en-dash 日期** | `2024–03–05` | ❌ 读成「2024到03到05」（`_ISO_DATE` 只认 `-` 和 `/`） |
| **网址** | `详见 https://example.com/a?b=1` | ❌ **硬崩**（`:` `/` 走 en G2P 出 `❓`） |
| **emoji** | `好的👍我们明天见。` | ❌ **硬崩**（`👍` → `❓`） |
| **生僻字 / 韩文** | `这个字 𠮷 很少见。`、`안녕하세요.` | ❌ **硬崩** |
| 换行走 `stream()` | `第一行\n第二行` | ✅ 正常（`split_sentences` 会在 `\n` 切）——但 `phonemize()` 直接调用会崩 |
| 英文侧（必须原样） | `$ 31 million`、`2013 - 2015`、`March 5, 2024` | ✅ 全部原样返回（`normalize_text(text,"en-us")` 的门控正确） |

⇒ **该保的是"崩"这件事不该发生**：OOV 抛错本身是项目的一条硬约束（AGENTS §2 #2，防"静默丢词"），**不是 bug**；但产品层需要的是 **strict / tolerant 两档**：tolerant 下 URL→"链接"、emoji→丢弃（可选读名）、无音素的字→跳过并在返回值里报 `dropped` 列表，**绝不静默**。

### 4.3 发布自检：一个已经存在的静默错（**2026-11-17 18:15 已修**）

`scripts/verify_artifact.sh:28`（修前）：

```bash
ONNX=${ONNX:-models/paradee_zh_en/paradee_int8.onnx}      # ← 这是 v1.0
```

实测 sha256 短码：`models/paradee_zh_en/` = **`7a0de59c…`**（v1.0），交付物 `models/paradee_zh_en_v1.2/` = **`1edd554d…`**。⇒ **不带 `ONNX=` 跑发布验收，验的是 v1.0**，而且六项全 PASS（因为 v1.0 也是合格产物）。这正是 AGENTS §6.2 说的"默认值就是契约"：默认值指向旧版本 = 一个会静默通过的错。

**修法（已进仓库，`scripts/verify_artifact.sh`）**：默认值改成 `models/paradee_zh_en_v1.2/paradee_int8.onnx`，并在 `say "verifying ..."` 之后**打出 sha256 前 16 位与字节数**，让日志本身能回答"验的是哪一个产物"。这正是 AGENTS §6.2 的原则 6"脚本打印的每个路径必须能 `ls` 到"的同类要求：**验收日志必须自证对象**。注意这不是"改成自动找最新版本"——自动发现会带来新的静默错，显式常量更好：

> 冻结新基准的那个 commit 里必须同步改这一行（**一个 commit 只做一件事**，所以那是"发版"那一步的一部分）。

同一类问题还有三处**未修**（留档，见 §11 之外的清理项）：`scripts/golden_check.py:44`、`scripts/rtf_bench.py:124`、`scripts/paradee_zh.py:29` 的默认 `--onnx` 仍指向 v1.0；`models/` 下并存 `cand_p4/ smoke_int8/ smoke_m6/ smoke_v2/`（4 个历史目录）；交付目录 `models/paradee_zh_en_v1.2/` 里混着 **16 个 `held_*.wav`（5.44 MB）与 fp32（34.78 MB）**，目录 **48.68 MB**，而对外声称的"单文件 8.46 MB"只有 `paradee_int8.onnx` 成立。

### 4.4 怎么量化

| 项 | 指标 | 仪器 | 最小可测差 |
|---|---|---|---|
| 前端容错 | **电池通过率**（n=60 条真实输入：URL/emoji/生僻字/范围/日期/混读…） | 新建 `input_battery.py`（现在只有探针） | **1 条**（二值） |
| 读音正确性回归 | 金句 34 句的 G2P 逐字符一致性 + 中文 CER | **已有** `scripts/golden_check.py`、`scripts/g2p_consistency.py` | 逐字符 / 0.1 pp |
| 版本正确 | 目录内 onnx sha256 == `baseline/<ver>_manifest.json` 里的 sha256 | **已有** `scripts/freeze_baseline.py --verify`；缺一个"用户可跑"的薄壳 | 二值 |
| 体积 | 交付集（onnx+config）字节数 | `os.path.getsize` | 1 B |

### 4.5 代价与风险

- 代价：容错层 ~120 行（`normalize_text` 之后、G2P 之前插一层 sanitize）；`self_check.py` ~80 行；`NOTICE` + `requirements-lock.txt` + 最小示例。人时 **1–1.5 天**，0 机时，0 字节。
- 风险：容错层**不能改正常文本的音素**（否则 G4 G2P 门与 `g2p_consistency` 会按设计 FAIL）⇒ 必须"默认 strict、tolerant 显式开"，且 tolerant 的输出必须带 `dropped` 列表（不许静默）。

---

## 5. 确定性推理（顺序 4：已经达成，要做的是"写进契约"）

### 5.1 实测

| 检查 | 结果 |
|---|---|
| 同一句话调两次（v1.2 int8） | **逐字节相同**（max\|Δ\| = 0.0） |
| 换 `PARADEE_ZH_NOISE_SEED` | max\|Δw\| = **0.1735**（**2.74× RMS**）⇒ 噪声 seed 是可听级的旋钮，**不能**在同一次对比里换 |
| `threads=1` vs `threads=4` | **逐字节不同**，但 max\|Δ\| = **9.4e-5 = 0.001× RMS**（−60 dB，不可听） |
| 同 threads 重复 | 相同（1 与 4 都稳定） |

### 5.2 用户感知与量化

用户**感知不到**（这正是目的：同一句话今天听和明天听一样）。真正的收益在**测试与支持**：用户可以"缓存一句音频"、客服可以复现同一个 bug、A/B 可以配对。
量化：**逐字节相等**（0/1，n 次调用）；跨机器/跨线程时改成"**max\|Δ\|/RMS ≤ 1e-3**"的相对判据（今天实测 0.001×RMS 差 1 个数量级余量）。

风险：**任何"换线程数就不同"的读法都会让"逐字节回归"变成噪声**。契约应写成："确定性 = 同一 model sha + 同一 threads + 同一 `PARADEE_ZH_NOISE_SEED` + 同一 onnxruntime 版本"。

---

## 6. 首包 / 流式（顺序 5：已够用，别再优化吞吐）

| 场景 | 首包 | 全量 | 音频 | 合成/音频 |
|---|---|---|---|---|
| 单句（28 音素） | **81.8 ms** | 87.0 ms | 2.50 s | 0.035 |
| 单句（75 音素） | 165.3 ms | 183.8 ms | 5.78 s | 0.032 |
| 英文单句（66 音素） | 123.2 ms | 122.5 ms | 3.98 s | 0.031 |
| 段落（3 句） | **74.6 ms** | 285.5 ms | — | — |
| 长段落（278 字 / 10 段） | 215 ms | **2099 ms** | **66.10 s** | **0.032** |
| **地板**（音素已算好，只跑图） | **148 ms** | — | 4.45 s | 0.033 |

⇒ **流式已经"一劳永逸"**：合成只要音频时长的 3 %，播放消费永远追不上。**不需要**做"预取下一句/多线程流水线"（收益 0，复杂度 +1）。
**唯一值得做的**：把 §2 的冷启动从交互路径里挪走（启动预热）。预热后首包就是 75–215 ms，与"人类感知的即时"（<200 ms）同档。

代价：0（只需约定"启动时预热"）；风险：预热线程若与首句并发，会争 1 个 ORT 线程 ⇒ 建议**同线程顺序预热**，或预热时 threads=1、正式请求再按需。

---

## 7. 语速控制（顺序 6：可以直接做成产品功能）

| speed | 音频时长 | 中位 F0 |
|---|---|---|
| 0.70 | 4.12 s | 222.2 Hz |
| 0.85 | 3.23 s | 218.2 Hz |
| 1.00 | 2.88 s | 226.4 Hz |
| 1.15 | 2.55 s | 222.2 Hz |
| 1.30 | 2.08 s | 222.2 Hz |

- 时长比 0.7/1.0 = **1.435**（理想 1/0.7 = 1.429）⇒ 线性度误差 **0.4 %**（同一支粗糙跟踪器在 5 个 speed 上 F0 读数散布 ±1.8 %，可当仪器噪声的量级估计，**不是精确标定**）；
- F0 比 = **0.981**（我的粗糙跟踪器噪声 ±2 %）⇒ **不变调**，不是"磁带快进"。
- 量化：时长比线性度（R² 拟合 speed→dur，最小可测差 1 %）；极端 speed 下的 **CER**（`scripts/asr_zh_cer.py`，判 0.5 pp）。
- 代价：暴露参数 + 一次 CER 复核（0.5 h）；**风险**：训练语料只覆盖 speed=1，0.7/1.3 是"外推"——**没用实测证明** CER 不掉，这是一条必须先测再上线的护栏。

---

## 8. 时间戳 / 字幕（顺序 7）

| 语言 | 首条起点 vs 首个有声 | 末条结束 vs 最后有声 | 覆盖率（Σ词时长/音频） | 条目 |
|---|---|---|---|---|
| en（词级，misaki tokens） | 0.25 s vs **0.26 s** ✓ | 1.50 s vs 1.36 s | 67.6 % | 5 |
| zh（字级近似） | 0.00 s vs **0.09 s**（早 90 ms） | 3.25 s vs 2.86 s | 93.3 % | 16 |

- 用途：字幕/卡拉OK/高亮。en 是**词级准确**（`_word_times`，`:402-429`）；zh 是**按音素占比摊到字**（`_zh_words`，`:431-444`），**不是强制对齐**——代码注释已经这么写，对外必须照抄。
- 量化：字/词边界与 10 ms 能量包络的**偏移中位 + p95**；最小可测差 ±10 ms。
- 代价：把"首条起点"减去头部静音（~20 行）；风险：**别把 zh 的时间戳当逐字对齐卖**（0.09 s 只是今天这一句；长句会累积）。

---

## 9. 打包交付（顺序 8，做的是"可信"）

现状（实测）：

| 项 | 现状 | 问题 |
|---|---|---|
| 交付目录 | `models/paradee_zh_en_v1.2/` **48.68 MB** = int8 8.46 + fp32 34.78 + **16 个 wav 5.44** + config 2.5 KB | 与"单文件 8.46 MB"的声称不符；用户可以只拿 3 个文件 |
| 版本校验 | `baseline/v1.2_manifest.json`（**已有**，含 4 个文件的 sha256） | 没有面向用户的薄壳；`verify_artifact.sh` 默认曾指向 **v1.0**（18:15 已修，见 §4.3） |
| 依赖声明 | 仓库**没有** `requirements.txt` / `pyproject` | 复现环境只能读 README |
| 关键依赖版本 | onnxruntime **1.30.0**、misaki 0.9.4、pypinyin 0.55.0、jieba 0.42.1、spacy 3.8.16 | ORT 版本必须锁（图优化/算子差异会影响结果与 RTF） |
| 许可 | vendor/paradee **Apache-2.0**（`vendor/paradee/LICENSE` + `pyproject`）；misaki/kokoro **Apache-2.0**；pypinyin/jieba/spacy **MIT**；numpy BSD-3；**phonemizer-fork GPL-3.0+**、`espeakng-loader`（license 字段为空，内含 espeak-ng） | 仓库根**没有** `LICENSE`/`NOTICE`；**GPL 链条需要法务结论**（`未核实`：具体是"作为依赖动态链接"还是"随包分发二进制"决定义务） |
| 模型来源 | `config.json` 里 `teacher: hexgrad/Kokoro-82M-v1.1-zh`（**Apache-2.0**，本地 HF 缓存 README 的 front-matter 可查）+ Paradee v1.3（上游仓库 Apache-2.0；**HF 权重卡片的 license 未在本地缓存，未核实**） | 发布前应把两处 attribution 落到 NOTICE |

怎么做：① `scripts/self_check.py`（读 manifest 校 sha256 → 3 句合成 → 能量/时长断言 → G2P 哈希）；② `examples/quickstart.py`（10 行，只用 `onnx` + `config` 两个文件）；③ `requirements-lock.txt`（锁 ORT）；④ `NOTICE` + `THIRD_PARTY_LICENSES.md`；⑤ `verify_artifact.sh` 默认已指向 v1.2（§4.3，18:15 已修）；**还可以再加一条**：`self_check.py` 把"目录内 onnx sha == manifest sha"做成面向用户的一个命令。

量化：`self_check.py` 退出码（0/1）；sha256 是否相等；交付集字节数（判 1 B）。
代价：1 天；**0 机时、0 字节**（除了 NOTICE 几 KB）。风险：GPL 结论可能需要替换 `espeak` 路径（若真需要，那是**唯一**可能影响音素串的改动 ⇒ 必须重过 G4 G2P 门）。

---

## 10. 排序结论（如果只做三件事）

**① 冷启动/前端瘦身 → ② 长句接缝 + 句间死气 → ③ 前端容错 + 发布自检。**
理由（每条都对应一个用户语言里的症状，而不是一个指标）：
- ① 是**唯一"用户会以为程序坏了"**的一项：6.4 s 空白 → 2.4 s，内存 953 → 589 MB，**5 行、零字节、零训练、音素逐字不变**，风险收益比最好。
- ② 是**唯一出现在成品音频里**的缺陷：句内 870 ms 静音、句间 20 % 死气，而感知阈值（流利停顿 186 ms / 犹豫 505 ms）说明我们已经越线；代价是纯运行时拼接器，**不动模型**。
- ③ 是**唯一会真的把用户挡在门外 + 唯一会让发布流程发错模型**的一项：URL/emoji/生僻字直接抛错，`verify_artifact.sh` 默认曾验 v1.0（已修，§4.3）。它不产生"更好听"，但决定"能不能用、发的对不对"。
> 剩下的（确定性、流式、语速、时间戳、打包细节）要么**已经达标**（确定性逐字节相同、首包 75–215 ms、合成 0.03× 音频），要么是**锦上添花**（时间戳偏移 90 ms、语速外推）。把它们写成文档与自检项即可，**不要再开优化项目**。

---

## 11. 未核实 / 风险清单（8 条）

1. **GPL 链条的法律结论**：`phonemizer-fork` 是 GPL-3.0+，`espeakng-loader` 的 `License` 字段为空且内含 espeak-ng（GPL-3）。"随包分发二进制"与"作为依赖"的义务不同，**需要法务判断**，我没有结论。
2. **Paradee v1.3 权重卡片的 license**：本地没有该 HF 仓库的 README 缓存，只有上游**代码仓库**的 Apache-2.0；**未核实**权重是否同为 Apache-2.0。
3. **机器非空载**：所有延迟读数是训练在跑时测的（纯 CPU 路径），绝对值和空载 `rtf_bench.py`（1T 35.3× / 2T 53.2× / 4T 71.8×，`baseline/v1.2_manifest.json`）不可混用。
4. **`speed≠1` 的 CER**：没测。0.7/1.3 是训练分布外，**上产品功能前必须补**（`asr_zh_cer.py`，600 句 ≈ 5 min）。
5. **接缝裁剪后的可听性**：只测了"静音有多长"，**没测"裁到 300 ms 后听起来是否被截断"**——需要否决式耳测（n≥24，见 `AUDIBILITY_THRESHOLDS.md` §3.2）。
6. **并发/多请求**：ORT 单 session 多线程并发行为没测（`threads=1` 的 RTF 有 35× 余量，理论上可以 3–4 路并发；**未测**）。
7. **`MAX_PHONEMES=510` 是否真的害了长句质量**：只从 AGENTS §2 #3（语料 ≤250）推断"超出训练分布"，**没有做 250 vs 510 的音频对比**。
8. **冷启动读数的复现性**：同一形态 3 次 6013/6139/6392 ms（±5 %），"6.4 s"应写成"约 6 秒"而不是精确值。

---

## 12. 复现

```bash
cd /Users/greener/project/paradee-zh
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
$PY .tmp/bench/lever2/product_probe.py    # 冷启动/单句/确定性/语速/时间戳/长句/29 条前端电池
$PY .tmp/bench/lever2/product_probe2.py   # 冷启动分解、接缝静音、线程数、读对了没、时间戳原点
$PY .tmp/bench/lever2/product_probe3.py   # 句间死气、长段落可流式性、峰值 RSS
$PY .tmp/bench/lever2/product_probe4.py   # 惰性 en_callable：节省 + 音素逐字一致（同进程）
$PY .tmp/bench/lever2/product_probe5.py   # eager vs lazy 的**独立进程** RSS/torch
$PY .tmp/bench/lever2/product_probe6.py   # A/B/C 三形态 + 首包地板
```

读数：`.tmp/bench/lever2/product_probe{,2,3,4,5,6}.json`。
已有仪器（不新建）：`scripts/golden_check.py`（34 句金句）、`scripts/g2p_consistency.py`（G2P 逐字符）、`scripts/asr_zh_cer.py`（CER）、`scripts/verify_artifact.sh`（6 项验收）、`scripts/rtf_bench.py`（空载 RTF）、`baseline/v1.2_manifest.json`（sha256 清单）。

---

## 13. 本文的状态与边界

- **定位**：这是"下一阶段（工程 / 产品面）"的调研底稿，**不是承诺**。三条优先事（§10）**都还没开工**。
- **已落实的一件事**：§4.3 的默认值缺陷已修（`scripts/verify_artifact.sh`，2026-11-17 18:15，同一 commit 记入 CHANGELOG 的 `Fixed`）。
  其余（前端惰性 import、接缝裁剪、容错层、打包）**只有判据与探针，没有改动任何交付文件**。
- **和已关闭的音质线不重叠**：本文每一项都**不改权重、不改解码器、不提升 UTMOS**。
  ① 只改 import 时机（音素串逐字不变，§2.3）；② 只改句间拼接（模型输入不变）；③ 只改输入清洗与打包。
  所以它不受"重开音质线需要预期可听幅度 ≥1.5× 阈值"这条约束的限制，但**必须走自己的预注册判据**。
- **② 需要耳测，但判据是"否决式"**：问的是"裁剪后听起来是否被截断/突兀"（有/没有），不是"更好听"。
  这类问题用 **n≥24、0 差**就能给出劣化率上界 11.7 %（[audibility-thresholds §3](audibility-thresholds.md)），
  与音质线的 n≥60 增益判据**不是同一把尺子**，别混用。
- **纪律不变**：任何一项开工前先写预注册判据（期待值 / 门 / 停止规则），跑完写 `reference/research/` 并在 ROADMAP §5 留痕；
  一个 commit 只做一件事（§4.3 的修复就是这么拆的：改脚本 + 改一行文档）。

---

## 14. 运行时瘦身：为什么"蚂蚁心脏拖恐龙身躯"是准确诊断，以及三条路线（2026-11-17 20:50）

> 用户原话：「运行时也太大了吧，把轻量化优势全吃完了……像蚂蚁小心脏驱动恐龙身躯」。
> **这个诊断是对的**：我们已经把**模型**从 82M/fp32 做到 8M/int8（磁盘 330 MB → 8.46 MB，**39 倍**），但**前端一行没动**，
> 而前端占进程内存的 **99 %**。本节给上游事实、我们的实测、三条可选路线，以及每条的代价与未核实项。

### 14.1 上游（母模型）自己更重，不是更轻

**Kokoro 官方 Python 包的依赖（本地 venv 实测 `kokoro-0.9.4.dist-info/METADATA`）**：

```
Requires-Dist: huggingface-hub
Requires-Dist: loguru
Requires-Dist: misaki[en]>=0.9.4
Requires-Dist: numpy
Requires-Dist: torch
Requires-Dist: transformers
```

⇒ 官方 Kokoro 的运行栈 = **torch + transformers + 82M fp32 权重（约 330 MB）+ 同一套 misaki 前端**。
我们比它轻的地方只有模型（8.46 MB vs 330 MB）与省掉 transformers；**前端是同一套、甚至更全**（我们额外挂了读音修订层 B1）。
所以「母模型也要这么大吗」——**要，而且更大**；我们不是把上游变重了，是**没把上游的前端换掉**。

### 14.2 那 600 MB 到底是谁：import 链（本地实测）

| 事实 | 证据 |
|---|---|
| `misaki.en` 在**模块顶层** `import spacy` | `site-packages/misaki/en.py:10` |
| `misaki[en]` 的额外依赖含 **`spacy-curated-transformers`** | `misaki-0.9.4.dist-info/METADATA` |
| `import spacy` 时**真的会把 torch 拉进来**（不是我们主动 import） | 实测 `python -c "import sys,spacy; 'torch' in sys.modules"` → **True**；机制：spacy 加载 entry point 时导入 `spacy_curated_transformers`，后者 import torch |
| 中文侧的大头不是代码是**词典** | `misaki.zh` 单独 import 82 MB；构造 `ZHG2P` 后 **357 MB**（pypinyin 41 万条短语 + jieba 词典 + `pypinyin_dict.large_pinyin`） |

⇒ **英文栈（spacy + torch + en.G2P）≈330 MB、中文字典 ≈270 MB**，两者合计就是那 600 MB。
**它们都不是"推理"需要的**：推理只需要音素串。

### 14.3 零风险的 5 行（已实测，未合并）

把 `scripts/paradee_zh.py:206-213` 的 `from misaki import en, espeak` 与 `en.G2P(...)` 构造一起挪进惰性 callable：
纯中文 **6392 ms → 2433 ms**、峰值 **953 MB → 589 MB**、**torch 不再被导入**，且音素串**逐字相同**（[§2.3](#) 已实测）。
这是唯一"改 5 行、零风险、用户第一秒就能感觉到"的一项；**但它只吃掉英文那 364 MB，中文字典 270 MB 仍在**。

### 14.4 真正换身躯的三条路线

| 路线 | 做法 | 预期峰值 | 代价 | 风险 | 状态 |
|---|---|---|---|---|---|
| **A** 惰性前端 | 5 行，`en_callable` 用到才建 | **589 MB**（纯中文） | 0 机时、0 字节 | 无（音素逐字不变） | **已实测**，未合并 |
| **B** 借 sherpa-onnx 前端 + 运行时 | 用 `lexicon-zh.txt`（2.12 MB）+ jieba `dict/` + `number-zh.fst` 替掉 pypinyin/jieba，用 sherpa-onnx C++/ORT 跑图 | **估 100–250 MB** | 中（重新导出 + 接 G2P + 重跑读音门） | **读音等价性**（见 §14.6） | **未做**，本节只做可行性判断 |
| **C** 自研薄 runner + 自带 lexicon | 保留我们的图，自己写 C++/Rust 或在 Python 里只留 ORT + 一个紧凑词典 | 估 150–300 MB | 大（自己维护前端） | 同 B | 未做 |

### 14.5 sherpa-onnx 到底行不行：**前端可以借，模型接口不兼容**

**它支持 Kokoro，而且是官方支持的模型类型**（[模型页](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/kokoro.html)、[代码](https://github.com/k2-fsa/sherpa-onnx/blob/master/sherpa-onnx/csrc/offline-tts-kokoro-model.cc)）。模型仓里有
`kokoro-multi-lang-v1_0`（53 音色）、`kokoro-multi-lang-v1_1`、**`kokoro-int8-multi-lang-v1_1.tar.bz2`**。

它的文件组成（[HF 列表](https://huggingface.co/csukuangfj/kokoro-multi-lang-v1_1/tree/main)）：`model.onnx`（**326 MB**，fp32 82M）、`voices.bin`（**26 MB**，53 音色的 style 向量）、`tokens.txt`（687 B）、
`lexicon-us-en.txt`（5.96 MB）、`lexicon-zh.txt`（**2.12 MB**）、`number-zh.fst`（64.5 kB）、`dict/`、`espeak-ng-data/`。

**关键不兼容点（读源码确认，不是猜）**：sherpa-onnx 的 Kokoro 推理**按位置喂三个输入**：

```cpp
Ort::Value inputs[3] = { std::move(x) /*input_ids*/, std::move(style_embedding), std::move(speed_tensor) };
```

其中 `style_embedding` 是从 `voices.bin` 里按说话人 id 与 token 数**切片**出来的 1×256 向量；它还要求模型元数据里有
`style_dim`（3 维，`style_dim[0]` = 最大 token 数）、`n_speakers`、`sample_rate`、`voice`。
**我们的图签名是**（本地实测）：

```
inputs : input_ids int64[1,tokens] · speed float32[1] · voice int64[1] · noise float32[1,noise_len]
outputs: waveform float32 · durations int64[1,tokens]
```

⇒ 我们的模型是「**voice 索引 + 图内选行**」，sherpa-onnx 期望的是「**外部 style 向量**」⇒ **当前这份 ONNX 不能直接喂给 sherpa-onnx**。
两个小发现（都对我们有利）：
- sherpa-onnx 只取 `out[0]`（波形），**多出来的 `durations` 第二输出不碍事**；
- **v2.0.0 起 sherpa-onnx 不再使用 espeak-ng**（源码注释：`Ignored since v2.0.0: espeak-ng is no longer used`）⇒ 走这条路**能把 GPL 的 espeak 链整条去掉**。

**要让它跑起来，需要一次"只导出、不重训"的改造**：把图重新导出成 Kokoro 的输入契约（`input_ids` / `style` / `speed` + 上面那几个 metadata），
权重一个字节不动。这是**中等工程量的活**，不是"拷过去就能跑"。

### 14.6 走 B 路线必须先过的三道门（最大的风险不是工程，是读音）

sherpa-onnx 的中文 G2P 是**词典驱动**（jieba 分词 → `lexicon-zh.txt` 查音素 → `number-zh.fst` 处理数字），
而我们现在的读音**不是**标准 pypinyin 默认：v1.1.1 的 **B1 层**做了 `tone_sandhi` 过度中和修正、4 个 A 级单字 POS 默认、18 条短语补丁（表面读音 76.89 % → **95.15 %**）。
换前端 ⇒ **读音会整体变**，所以必须：

1. **符号表逐字对齐**：我们的 171 符号/178 槽位 vs sherpa 的 `tokens.txt`（687 B，疑似同一套 Kokoro 表，但**必须逐符号核对**，尤其 9 个被声调复用的 id 与「月/十/压/言/阳/要/阴/应/用/又/中/外/万/王/为/文/瓮/我/元/云」这些特殊槽）。
2. **读音金标回归**：`g2p_consistency.py` + 34 句金句 + 515 条读音金标（B1 的双口径 95.15 % / 94.59 %）必须在新前端上**重跑并达到同等水平**，否则等于用内存换读音。
3. **声调侧对照**：v1.2 的立项理由是"三声读法更准"（17.90 → 5.79 %），换前端后这条**必须重测**，因为它依赖音素串。

⇒ **结论**：B 路线能把恐龙身躯换成蚂蚁身躯（预期 589 → 100–250 MB），但代价是**读音与声调的全部回归**，而且要先做一次导出改造。
它**不是**"换个 import"的活，是"换一整条前端 + 重跑三套门"的活。

### 14.7 本节的未核实项（别当结论用）

1. sherpa-onnx 用**我们的** 8.46 MB 模型跑起来之后的**真实峰值内存**——没有任何实测，100–250 MB 是**按组件大小推的量级**。
2. ~~sherpa 的 `tokens.txt` 与我们 171 符号是否逐字相同~~ **已核实（2026-11-17，[sherpa-onnx-feasibility](sherpa-onnx-feasibility.md)）**：[csukuangfj/kokoro-multi-lang-v1_1/tokens.txt](https://huggingface.co/csukuangfj/kokoro-multi-lang-v1_1/resolve/main/tokens.txt) 与 `config.json` 的 `vocab` **逐符号逐 id 完全一致**（171/178；7 个空槽 0/8/26/27/28/29/174）。**不是阻碍。**
3. `lexicon-zh.txt` 覆盖我们语料/金句的**覆盖率与读音准确率**——完全没测。
4. `voices.bin` 的 style 向量与 Paradee 内部 style 表**是否同源**（若不同源，重导出时要把我们的 style 表导成 `voices.bin`，格式要现查）。
5. sherpa-onnx 的 Python 包（`pip install sherpa-onnx`）**未安装、未测**（本地 `import sherpa_onnx` → ModuleNotFoundError）。
6. 中文 `number-zh.fst` 与我们 `normalize_text()` 的数字规则（货币/千分位/ISO 日期/区间/时刻）**是否等价**——未比对；不等价就会出现 v1.0 时代那类数字误读。
7. Kokoro 官方栈的**真实 RSS** 未测；"比我们更重"是从依赖清单推的（torch + transformers + 82M fp32 权重）。

### 14.8 建议顺序（若用户批准开工）——完整 ROI 见 [runtime-slimming-plan.md](runtime-slimming-plan.md)

1. **先合并 A**（5 行、零风险、立竿见影 −364 MB）——**今天就能做**，不涉及任何重训与读音风险。
2. 可选半天 **B 的离线 spike**（不接产品）：装 `sherpa-onnx`、跑官方 Kokoro int8、量真实内存/首次出声；只输出一份 ≤200 行 `SHERPA_SPIKE.md`。Spike 不过就不投 6–9 人天。
3. **C1（英文 → espeak-only，~70 MB 常驻、逐句材料已测一致）**、**C2（多音字短语表懒加载）**合并在 A 之后，全部走现成的 34 句 + 515 条读音金标门。
   ⇒ **A+C1+C2 预计 1.5–3 人天、峰值 ≈150–250 MB**，是 ROI 最高的组合；B 只在「要 C++/移动端/WASM 分发」时才值得。
4. **C3（中文换小词典 + 删 large_pinyin）不推荐**：改读音，515 金标大概率打穿。
