# 部署与运行说明（中文）

**中文** ｜ [English](../en/deployment.md)

> **只回答一件事：拿到交付文件后，怎么把它跑起来、它吃什么参数、它会占多少内存、出错时看哪里。**
> 为什么这样做 / 训练怎么复现 → [README](../../README.md) 与 [AGENTS](../../AGENTS.md)；数字出处 → [research 索引](../../reference/research/README.md)。
> 本文每个数字都有落盘出处；新增读数与复现命令见文末 [§8](#sec8)。

<a id="sec0"></a>
## 0. `ShuoTTS v3.0.0`（与历史 `v2.0.0`）纯 Rust 原生运行时（本地 / 端侧 / 嵌入式首选）

如果希望在 **零 Python、零 ONNX Runtime、零 spaCy、零 espeak-ng、零 GPL** 的前提下运行中英双语（含句内混读）TTS，
请直接使用 [`native/`](../../native/README.md) 纯 Rust 原生运行时（含独立 `shuotts` CLI、C ABI `libparadee_ffi` / `include/paradee.h`
以及仅用 Python 标准库的 [`scripts/shuotts.py`](../../scripts/shuotts.py)）。同一份二进制自动识别 **`ShuoTTS v3.0.0` 单文件 `P8M2`** 与 **历史 `v2.0.0` 超轻 `P8M1`**：

| 指标 | **★ `ShuoTTS v3.0.0` 单文件 `P8M2`** | 历史 `v2.0.0` 超轻 8M `P8M1` | 历史 `v1.2.1` Python + ONNX |
|---|---|---|---|
| 架构 | 大陆神经前端 `g2pO` + `S3-v2 Harmonic-Sharp` 4 步 DiT + MIT `Vocos-24kHz`（`28.0M` INT8） | Paradee-8M（`7.885M` INT8）+ `PG2P` mmap | Paradee-8M（`7.885M` INT8）+ Python G2P |
| 全栈磁盘体积 | **31.6 MiB**（单个 `29.94 MiB` `shuotts_v3.0.bin` + `1.65 MiB` CLI，**零 `--g2p` / `jieba`**） | **16.7 MiB**（8.14 MB `.p8m` + 7.83 MB `paradee_g2p.bin` + 1.49 MB CLI） | 374.7 MiB（全新 `pip`）/ 138.8 MiB 运行时 |
| 峰值内存（RSS） | **63.8 MB** 单句（`31.6 MB` footprint）· **146.6 MB** 400 句批（`107.4 MB` footprint） | **55.6 MB**（最长单句）· **98 MB**（400 句双语批） | 567 MB（纯中文）· 1,570 MB（双语批） |
| 冷加载 | **11.6–24.2 ms**（`mmap`） | **15.4 ms** 加载（热启 5.8 ms）· **37.7 ms** 冷启首包 | 260 ms ORT 加载 + 约 2.4 s 首次调用 |
| 速度（M1 Pro，CPU） | **39.5×**（1 核 Accelerate）· **12.4×**（1 核纯 Rust） | **76.6×**（1 核 Accelerate）· **50.4×**（1 核纯 Rust） | 35.3×（1 核）· 47.0–53.2×（2 核） |
| Public-400 准确率 | **`zh` 0.99%**（核心 `0.98%`）· **`en` 0.78%** · **`cs` 2.71%**（召回 `0.921`）（单音色 `V7c`） | `zh` 1.64% · `en` 0.16% · `cs` 3.36%（召回 `0.899`）（2 音色） | `zh` 1.36% · `en` 0.16% · `cs` 3.70%（召回 `0.877`）（2 音色） |
| 许可 | **Apache-2.0 + MIT (Vocos)，零 GPL** | **Apache-2.0，零 GPL** | Apache-2.0（`espeak-ng` wheel 为 GPL-3.0） |

```bash
cargo build --manifest-path native/Cargo.toml --release

# ShuoTTS v3.0.0：单文件直出，无需 --g2p
./native/target/release/shuotts --model shuotts_v3.0.bin \
  --voice zh --text "你得做个称职的母亲，帮我 check 一下 latency！" --out out_v3.wav

# 历史 v2.0.0：超轻 8M（P8M1 + PG2P）
./native/target/release/shuotts --model paradee_v12.p8m --g2p paradee_g2p.bin \
  --voice zh --b1 --tolerant --text "这个 PR 我下午再 review 一下。" --out out_v20.wav
```

下文 §1–§8 为 **`v1.2.1` Python + ONNX Runtime** 部署路径的详细说明。

<a id="sec1"></a>
## 1. 交付物只有三个文件

| 文件 | 大小 | 作用 | 备注 |
|---|---|---|---|
| `paradee_int8.onnx` | **8,462,409 B（8.46 MB）** | **推理用**（只量化 `size ≥ 1024` 权重为 int8；小向量/bias 存 fp16；微张量与 Hann 窗保 fp32） | sha256 `1edd554d…2013c9a3` |
| `config.json` | **2,502 B** | 音色表 `["af_heart","zf_023"]` + 词表 171 符号 + `teacher` 字段 | sha256 `dc33abe5…3b88840f`（与 v1.1 **逐字节相同**） |
| `paradee.onnx` | 34,779,522 B（34.78 MB） | fp32 版，**只为对照与复现**，部署不要用 | 体积超 9 MB 门 |

交付目录：`models/paradee_zh_en_v1.2/`；基准与哈希清单：`baseline/v1.2_manifest.json`。
⚠️ 该目录里还躺着 **16 个 `held_*.wav`（5.44 MB）与 fp32**，整个目录 48.68 MB。**对外只发上面这两/三个文件**（`paradee_int8.onnx` + `config.json`），不要整目录打包。

**校验三个文件没被改过**（任选一条）：

```bash
shasum -a 256 models/paradee_zh_en_v1.2/paradee_int8.onnx   # 应为 1edd554d…2013c9a3
vendor/paradee/training/.venv/bin/python scripts/freeze_baseline.py --verify v1.2   # 8/8 PASS（收版本号，不是路径）
```

<a id="sec2"></a>
## 2. 运行环境

| 组件 | 本机实测版本 | 是否必需 | 说明 |
|---|---|---|---|
| Python | **3.12.9** | 必需 | **必须 3.11+**（`onnxruntime==1.30.0` 没有 cp310 wheel）；发布数字用的是 3.12 |
| `onnxruntime` | **1.30.0** | 必需 | **版本要锁**：图优化与算子实现会改数值与 RTF |
| `numpy` | 2.5.3 | 必需 | |
| `misaki` | **0.9.4** | 必需 | 中文 G2P（`misaki.zh`）与英文 G2P（`misaki.en`） |
| `pypinyin` / `jieba` | 0.55.0 / 0.42.1 | 必需 | 中文前端；`jieba` 首次会建前缀词典（缓存到临时目录，≈0.4 s） |
| `espeakng-loader` | — | **必需** | 英文 `en_callable` 的回退音素化；wheel 自带 `espeak-ng` 的 dylib |
| `spacy` | 3.8.16 | 英文路径必需 | 英文 G2P；纯中文时惰性构造，不付它的内存 |
| `torch` | — | **不需要** | 默认 `.[zh,en]` 不装；只有 `en-full` 保留这份重栈。运行时从未 import 它 |
| GPU | — | **不需要** | 纯 CPU；图里没有 CUDA kernel |

> **依赖口径（2026-12-01 修正）**：旧版 `.[zh,en]` 会因为 `misaki[en]` 间接装上 torch（566 MB）；
> 默认 `en` extra 现在直接列依赖，**不装 torch**，`.[zh,en]` 全新安装 **963 MB → 348 MB**；
> `en-full` 才保留 `misaki[en]` 重栈。运行时也从不在纯中文路径 import torch。
> **惰性英文前端（v1.2.1 起）**：英文 `en.G2P` 改成"用到才建"的 callable ⇒
> **纯中文峰值内存 953 → 567 MB、算音素 5.8 s → 1.3 s，且纯中文不再导入 torch**；音素串与原版**逐字相同**（zh 12,000 / cs 4,000 / en 8,000 句全等），验收 6/6 PASS。
> 详见 [runtime-slimming-acceptance](../../reference/research/runtime-slimming-acceptance.md)。

<a id="sec3"></a>
## 3. 十行跑起来

```python
import sys; sys.path.insert(0, "scripts")          # 只需 scripts/paradee_zh.py 这一个运行时文件
from paradee_zh import ParadeeZhEn

tts = ParadeeZhEn("models/paradee_zh_en_v1.2.1/paradee_int8.onnx",
                  "models/paradee_zh_en_v1.2.1/config.json")  # threads=1 默认；provider 默认 CPU

wav = tts("今天天气很好，我们一起去公园散步吧。", voice="zf_023")   # float32 numpy，24 kHz
tts("这个 PR 我下午再 review 一下。", voice="zf_023")               # 句内中英混读（同一句里换语种）
wav, words = tts.with_timestamps("hello there", voice="af_heart")   # words = [("hello",0.25,0.55), ...]
```

- **`voice` 可以写音色名，也可以写语言别名**：`"zh"` → `zf_023`、`"en"` → `af_heart`（`resolve_voice()` 实测）。
- **`voice` 决定语言**：中文音色走中文 G2P，英文音色走英文 G2P。**混读句一律用中文音色**（中文路径自带 `en_callable`）。
- 采样率 **24,000 Hz**；"你好。" 出 1.35 s 音频（32,400 样本）。
- **单句输入逐字节不变**：首尾静音是教师遗产（头 ≈0.24 s、尾 ≈0.77 s），v1.2.1 **不裁**。
- **多句 / 长句拼接：v1.2.1 自动处理接缝**。`__call__` 与 `stream()` 都只裁每段的**内侧边**，并把停顿补成固定长度：
  句内接缝 **170 ms**、句间 **290 ms**（实测：长句接缝 810 → 150 ms，句间 0.76–0.94 s → 290 ms，死气占比 15.5 % → 8.19 %）。
  被丢弃的只有 −40 dB 以下的静音（实测最大帧 −41.37 dB），**语音样本逐样本不变**。
- **要回 v1.2 行为**：`PARADEE_ZH_JOIN=0` 或 `ParadeeZhEn(..., join=False)`（逐字节复现 v1.2）。
- **要自己控制停顿**：`ParadeeZhEn(..., pause_sentence_ms=..., pause_seam_ms=..., edge_tail_keep_ms=..., edge_head_keep_ms=...)`。

<a id="sec4"></a>
## 4. 接口表

| 方法 | 输入 → 输出 | 用在哪 |
|---|---|---|
| `ParadeeZhEn(onnx, config, threads=1, provider="CPUExecutionProvider", join=None, tolerant=None, ...)` | 构造；加载 ONNX 并断言音色顺序。`join` 默认开、`tolerant` 默认**关**（strict） | 启动一次 |
| `__call__(text, voice=None, speed=1.0)` | → `np.float32` 波形（整段，**等全部合成完才返回**） | 短句 |
| `stream(text, voice=None, speed=1.0)` | → 生成器 `(句子, 波形)` 逐句 yield | **长文/要首包快**（首包 74–215 ms） |
| `synth_phonemes(phonemes, voice=None, speed=1.0)` | 音素串 → 波形 | 已自己算好音素时 |
| `with_timestamps(text, voice=None, speed=1.0)` | → `(波形, [(词/字, 起, 止)])` | 字幕/卡拉OK |
| `phonemize(text, voice)` | 文本 → 音素串（字符串） | 调试、缓存 |
| `ParadeeZhEn.phonemize_only(config_path)` | 类方法：**不加载 ONNX**、只建 G2P | 只算音素（训练侧对齐用） |
| `resolve_voice(voice)` / `voice_lang(voice)` | 别名 → 音色名 / 语言 | 解析用户输入 |
| `normalize_text(text, lang="zh")` | 文本规范化（货币/千分位/ISO 日期/符号/电话/区间/时刻/百分比区间） | 语料与部署**同源**；非 zh 原样返回 |
| `strip_links(text, dropped=None)` / `strip_unreadable(text, dropped=None)` / `sanitize_text(...)` | tolerant 前端的两段清洗（顺序：链接 → 规范化 → 不可读字） | 产品侧兜底；见 [§6](#sec6) |
| `tts.last_dropped` | 最近一次 `phonemize`/`stream` 丢了什么、为什么（list[dict]，可为空） | tolerant 模式下**必须**读它记账 |
| `OOVError`（`AssertionError` 子类） | 出现词表外音素时**抛错**（strict 模式） | 见 [§6](#sec6) |

**参数**：`speed` 实测 0.7–1.3 线性度好（时长比 1.435，理想 1.429）、**不变调**（F0 比 0.981）；⚠️ 但 `speed≠1` 的 CER **没测**，上线前要补（训练分布只有 1.0）。

<a id="sec5"></a>
## 5. 它到底占多少内存（为什么模型 8.46 MB、却要 ~570 MB）

**8.46 MB 是磁盘上的 int8 权重。**进程的内存峰值不是模型大小——**模型只占约 10 %（59 MB）**，其余是解释器、中文前端的词典与框架、以及首次合成的缓冲区。
**当前版本（v1.2.1，惰性英文前端已随包）纯中文峰值 = 567 MB**、算音素 1.3 s。
下面这张表是 **A 合并之前**（v1.2 当年）的分解，留作对照——它就是"为什么纯中文也曾经要 950 MB"的答案：

| 步骤 | 峰值 RSS | 本步增量 | 主要是什么 |
|---|---|---|---|
| 0 起解释器 | 16 MB | — | CPython 本身 |
| 1 `import paradee_zh`（numpy + onnxruntime） | 47 MB | +31 | 数值库 + ORT 运行时 |
| 2 建 ORT session（8.46 MB int8） | 106 MB | **+59** | **模型权重 8.46 MB + ORT arena/工作区** |
| 3 建中文 G2P（`g2p("zh")`） | 712 MB | **+606** | **中文字典 ≈270 MB**（pypinyin 41 万条短语 + jieba 词典）+ **英文栈 ≈330 MB**（spacy + torch + en G2P，v1.2 当年是 eager 构造；**v1.2.1 起这 330 MB 不再出现**） |
| 4 第一次算音素 | 759 MB | +47 | 音素化中间量 |
| 5 第一次合成（4.03 s 中文） | **854 MB** | +95 | mel/波形缓冲 + ORT arena 增长 |
| 6 再来一句混读 | 856 MB | +2 | 已热 |

另一个探针在更长输入上读到 **953 / 954 MB**（`product_probe5.json` 的 `eager_zh`）。两者差别来自输入长度与探针口径，**量级一致**。

复现：

```bash
HF_HUB_OFFLINE=1 vendor/paradee/training/.venv/bin/python .tmp/bench/lever2/mem_breakdown.py
```

**已经降了多少（实测，2026-11-20 合并后）**：纯中文 **953 → 567 MB**（英文 330 MB 那笔不再付）、算音素 **5.8 s → 1.3 s**、纯中文不导入 torch，**音素串逐字相同**。
**还能再降**：把 pypinyin 的 411,957 条多音字表裁剪到语料派生的 22,469 条（`scripts/large_pinyin_corpus.json`），再省 **195 MB**（→ **372 MB**）、算音素再快 1.7 倍；语料内读音逐字相同，**代价**是语料外新词的多音字退回单字默认 ⇒ 默认关（`PARADEE_ZH_REDUCED_PINYIN=1` 才开），要按场景决定。
**首次出声**：全新进程 → 第一段音频 **约 6 s**（其中 5.2 s 花在 §3 第 3 步）；**合并惰性前端后约 2.4 s**（纯中文，已实测）。
**混读注意**：中文会话里第一次遇到英文时才建英文前端，那一句会多 **1.5–3.5 s**；启动时预热一句含英文的文本即可。

<a id="sec6"></a>
## 6. 常见错误与处理

| 现象 | 原因 | 处理 |
|---|---|---|
| `OOVError`（整句不读） | strict 模式下输入里有词表外的东西：**网址、emoji、生僻字、韩文、零宽字符** | 三选一：① 自己清洗；② 开 tolerant（`PARADEE_ZH_TOLERANT=1` 或 `ParadeeZhEn(..., tolerant=True)`）——它**不抛错**，会丢字并记进 `tts.last_dropped`；③ 保留 strict 并让用户改输入。**strict 仍是默认**：项目硬约束是"宁可报错，也不许静默丢词"（AGENTS §2 #2） |
| `10%-20%` / `10%–20%` / `2024–03–05` 读错 | v1.2.1 **已修**（`normalize_text` 的 `_PCT_RANGE` + ISO 日期接受 en dash） | 无需处理；若还错请报路径与版本 |
| 长句听起来"抢拍"或缺字 | 单段音素超过 **510** 会被静默截断；>250 已超出训练分布 | 用 `stream()`（内部按 ≤510 分块）或自己按标点切句；训练分布是 **≤250 音素** |
| 英文单词被读成乱码 / 被丢掉 | 中文路径没传 `en_callable`（自己拿 `ZHG2P` 裸构造就会） | 用 `ParadeeZhEn`，不要自己拼 G2P |
| `spacy` 报 `E050` | `misaki` 的模型进了 conda 而非 venv | 见 [AGENTS §4](../../AGENTS.md#env) |
| `huggingface_hub` 报 `FileMetadataError` | 环境里设了镜像端点 | `export HF_HUB_OFFLINE=1`（教师权重已本地缓存） |
| `import espeakng_loader` 失败 | 缺 dylib（系统没装 espeak-ng） | 装 `espeakng-loader` wheel，**不要**另装系统包 |
| 退出时偶发 `libc++abi: recursive_mutex lock failed` | 2026-11-17 见过 **1 次**（同一进程先中文再英文，且脚本用 stdin 喂入） | **未能复现**（3/3 次 exit=0）。若遇到：把调用拆成"纯中文"与"含英文"两个进程；有稳定复现请记录命令与版本 |

<a id="sec7"></a>
## 7. 出问题前后各跑什么（自检四连）

```bash
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python

$PY scripts/freeze_baseline.py --verify v1.2                  # v1.2 权重没被改（8/8）
$PY scripts/golden_check.py                                   # 34 句金句：G2P 一致 / 不空音频 / 电平 / 逐音色不同
$PY scripts/g2p_consistency.py                                # 训练期 G2P vs 部署期 G2P 逐字符
$PY scripts/input_battery.py --corpus                         # 31 条真实输入 x strict/tolerant + 24k 语料同一性
bash scripts/verify_artifact.sh                               # 体积 / 金句 / G2P / 中文 CER / UTMOS / RTF（6 项；默认已指向 v1.2.1）
```

`verify_artifact.sh` 会先打印 `sha256` 前 16 位与字节数——**看那一行**再读 PASS/FAIL，否则你不知道它验的是哪个产物。

**拿到发布目录时**（只有 `paradee_int8.onnx` + `config.json` + `paradee_zh.py` + 哈希清单）不用仓库也能自检：

```bash
python self_check.py        # sha256 → 加载 → 3 句合成 → 同请求逐字节一致 → OOV 抛错
```

模型卡（英文主 + 中文摘要）、样例音频与 `requirements.txt` 在 [release/](../../release/README.md)；发布目录由
`python scripts/build_hf_release.py` 组装（不是手工拷贝）。

<a id="sec8"></a>
## 8. 契约与已知限制（别踩）

1. **确定性契约**：同一 `onnx` 文件 + 同一 `threads` + 同一 `PARADEE_ZH_NOISE_SEED` + 同一 onnxruntime 版本 ⇒ **同一句逐字节相同**（实测两次调用 `max|Δ| = 0`）。换 `threads` 会变，但 `threads=1` vs `4` 的差只有 `9.4e-5 = 0.001×RMS`（不可听）。换噪声 seed 的差是 `0.1735 = 2.74×RMS`（**可听**，别在同一次对比里换）。
2. **中文时间戳是"按音素占比摊到字"，不是强制对齐**：首个时间戳比真正出声早 **约 90 ms**；英文是词级（`misaki` tokens），实测准（0.25 vs 0.26 s），但覆盖率只有 67.6 %。对外不要当逐字对齐卖。
3. **静音的契约（v1.2.1 有变）**：单句首尾静音是教师遗产（头 ≈0.24 s / 尾 ≈0.77 s），**不动**；多句/长句的**内侧**接缝会被裁成固定停顿（句内 170 ms、句间 290 ms）。任何"按总时长推算字数"的逻辑要按 `JOIN` 开关重算（实测段落总时长 −7.8 %）。
4. **不要用 UTMOS 判"接缝/静音"类改动**：实测该仪器在本栈对静音时长**单调**（缝隙 159/290/570/800 ms → MOS 2.9086/2.9461/2.9882/3.0079，r = +0.977）⇒ 它奖励死气。见 [runtime-join-tolerance §3.2](../../reference/research/runtime-join-tolerance.md)。
5. **`speed≠1` 未做 CER 复核**（训练只覆盖 1.0）。
6. **上限**：单段 ≤510 音素（硬截断），建议 ≤250。
7. 本文的内存/启动数字在**机器非空载**时测的（纯 CPU 路径），绝对值按"量级"读；门禁口径的 RTF 必须空载测（`scripts/rtf_bench.py`）。
8. **tolerant 的边界**：它**不保证读对**，只保证"不崩 + 每次丢弃可查"。丢字会改变那句话的意思（这是产品取舍，不是 bug）。中文语料的 24,000 句实测**一句都不会被它改写**。
9. **许可证**：上游代码 Apache-2.0；`phonemizer-fork` 是 GPL-3.0+、`espeakng-loader` 内含 espeak-ng（GPL-3）——**分发义务尚无结论**，商用前请自查（[product-levers §9](../../reference/research/product-levers.md) 与 §11 的未核实项）。

> 本文读数来源：`.tmp/bench/lever2/mem_breakdown.{py,json}`（§5 表）、`product_probe5.json`（953/954 MB）、`product-levers.md §2/§3/§4`（启动、死气、容错）、`runtime-slimming-acceptance.md`（A/C1/C2 的实测验收）、**`runtime-join-tolerance.md`（v1.2.1 的接缝/死气/容错验收 + UTMOS 单调性）**、`baseline/v1.2.1_manifest.json`（v1.2.1 哈希与体积）。
