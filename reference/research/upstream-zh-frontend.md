# 官方 Kokoro 中文运行时也带大字典吗

日期 2026-11-25。任务边界：只调研不改代码；不改任何已有文件；不 `git add`、不 commit；不跑训练；不碰 `models/`。
所有数字来自本机 `vendor/paradee/training/.venv/bin/python`（misaki 0.9.4 / pypinyin 0.55.0 / jieba 0.42.1 / kokoro 0.9.4）。
脚本与原始输出放在 `.tmp/bench/`。禁止联网，`HF_HUB_OFFLINE=1`。

## 1 结论表

| 问题 | 回答 | 依据 |
|---|---|---|
| 官方中文 Kokoro 运行时要不要 200 MB 级字典外挂 | **要，但只在 v1.1-zh 模型这一支**。默认 `Kokoro-82M` 的 `lang_code='z'` 走老路径，不装 411,957 条短语表；`Kokoro-82M-v1.1-zh` 走新前端，装同一张表。 | 本机实测；源码 `kokoro/pipeline.py:125` |
| 我们的运行时比官方差吗 | **不差，反而更省**。我们纯中文峰值 567 MB；官方 v1.1-zh 前端安静模式 794 MB，老路径带模型 1520 MB。差别来自我们用 onnxruntime、英文前端惰性化；官方在 `import kokoro` 时就载入 torch 与 spacy（+391 MB）。 | 本机实测；本文件 §3 |
| 这条 200+ MB 是什么 | **文本前端脚手架**：pypinyin 的多音字/词组读音表。它把汉字转成音素，与神经网络权重无关，不是"模型能力"。 | 源码 `pypinyin/converter.py:254-262`；本文件 §4 |
| 能不能照抄官方老路径来省内存 | **不能直接抄**。老路径输出 IPA 箭头音素（`ʨi→n…`），v1.1-zh 模型需要中文符号音素（`ㄐ阴1…`）。换过去等于换音素词表，要重训。 | 本机实测音素串；本文件 §3 |

一句话：**原始中文 Kokoro 同样背 200+ MB 的字典包袱，我们不是特例；我们的运行时还比它轻。**

## 2 实测方法

步骤 1：`kokoro/pipeline.py:125` 决定前端版本。原文：

```python
self.g2p = zh.ZHG2P(
    version=None if repo_id.endswith('/Kokoro-82M') else '1.1',
    en_callable=en_callable
)
```

- 默认 `repo_id='hexgrad/Kokoro-82M'`，以 `/Kokoro-82M` 结尾 → `version=None`。
- `hexgrad/Kokoro-82M-v1.1-zh` 不以 `/Kokoro-82M` 结尾 → `version='1.1'`。

`misaki/zh.py:14-18`：`version='1.1'` 才构造 `ZHFrontend`；否则 `frontend=None`，`__call__` 走 `legacy_call()`。
`ZHFrontend.__init__` → `_init_pypinyin()` → `large_pinyin.load()`（`misaki/zh_frontend.py:79-88`）。这是大表唯一的加载点。

步骤 2：三个独立进程，用真解释器跑 `KPipeline(lang_code='z')`。峰值 RSS 取 `resource.getrusage(...).ru_maxrss/(1024*1024)`（macOS 单位是字节）。脚本：`.tmp/bench/upstream_zh_kpipeline_probe.py`。
命令：

```bash
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
$PY .tmp/bench/upstream_zh_kpipeline_probe.py | tee .tmp/bench/upstream_zh_kpipeline_probe.out
```

## 3 数字表

### 3.1 官方路径峰值 RSS（本机实测，MiB）

| 阶段 | 官方老路径 `Kokoro-82M`<br>`version=None` | 官方 v1.1-zh<br>`version='1.1'` | 官方带模型<br>`Kokoro-82M` |
|---|---|---|---|
| 空解释器 | 17.3 | 17.2 | 17.3 |
| `import kokoro` 后 | 408.6 | 408.5 | 410.3 |
| `KPipeline` 构造后 | 465.4 | 740.8 | 1297.0 |
| 首句 G2P 后 | **531.6** | **794.0** | **1520.3** |
| 大表是否加载 | 否 | 是 | 否 |
| 音素串（"今天天气不错…"） | `ʨi→ntʰjɛ→…` IPA 箭头 | `ㄐ阴1ㄊ言1…` 中文符号 | 同老路径 |

读法：

- `import kokoro` 一步 +391 MB。原因：`kokoro/pipeline.py:5` 顶层 `from misaki import en, espeak`；`misaki/en.py:10` 顶层 `import spacy`；`misaki[en]` 带 `spacy-curated-transformers` → torch。中文路径也付这笔钱。
- 老路径构造只 +57 MB（jieba + pypinyin 模块），首句再 +66 MB（jieba 前缀词典首次惰性建表）。
- v1.1-zh 构造相对老路径 +275 MB。其中约 225 MB 是 411,957 条短语表，约 52 MB 是 `jieba.posseg`（`zh_frontend.py:21` 顶层导入；老路径不导入）。首句 +53 MB 同为 jieba 前缀词典。
- 带模型时构造相对安静老路径 +831.6 MB（1297.0 − 465.4；KModel 权重 327 MB 落盘，载入后内存更大），首次合成再 +223.3 MB。

### 3.2 磁盘体积（本机实测，MB）

| 组件 | 磁盘 | 说明 |
|---|---|---|
| `hexgrad/Kokoro-82M` 权重 | 327（`kokoro-v1_0.pth`） | HF 缓存已齐 |
| `hexgrad/Kokoro-82M-v1.1-zh` 权重 | 327（`kokoro-v1_1-zh.pth`） | HF 缓存已齐 |
| `large_pinyin_0..10.py` 源码 | 16.8（11 个分片合计） | 411,957 条短语的源文件 |
| `pypinyin_dict/phrase_pinyin_data/` 整目录 | 109 | 含 59 MB `__pycache__` 与别的词典族；中文前端只用上面 11 片 |
| `jieba/dict.txt` | 4.84 | 前缀词典；运行时另建 8.8 MB 缓存 |
| `jieba/` 整目录 | 41 | 含缓存 |
| `misaki/` 整目录 | 16 | 其中 `data/` 15 MB 是英文 gold/silver 词典 |
| 我们的 int8 ONNX | 8.46（`models/paradee_zh_en_v1.2/paradee_int8.onnx`） | 不碰 `models/`，只列已知数 |

要点：**源字典只有 17 MB，进内存涨到约 225 MB**。这是 Python 对象开销，不是磁盘搬运。

### 3.3 三条路线对照（磁盘 / 峰值 RSS）

| 路线 | 模型磁盘 | 前端磁盘 | 峰值 RSS | 读音风险 |
|---|---|---|---|---|
| 官方 `KPipeline('z')` 老路径 | 327 MB | jieba 4.84 + pypinyin 模块（小） | 531.6 MB 安静 / 1520.3 MB 带模型，**已实测** | 音素格式是 IPA 箭头，不适配 v1.1-zh 词表 |
| 官方 `KPipeline('z')` v1.1-zh | 327 MB | + 短语表源 16.8 MB | 794.0 MB 安静，**已实测**；带模型未测 | 官方基准 |
| 我们当前部署 | 8.46 MB | 同一张短语表（未裁剪时） | 567 MB 纯中文，**已实测**（来自 `runtime-slimming-acceptance.md`） | 34 句金句、G2P 一致性门已过 |
| sherpa-onnx（参考） | 8.46 MB int8（同一图，未实测） | `lexicon-zh.txt` 2.12 MB + `number-zh.fst` + `dict/`（具体体积未测） | **100–250 MB 仅量级估计，未实测**（`sherpa-onnx-feasibility.md:168-170`） | lexicon 由 pypinyin+misaki 离线生成，POS 写死 `"v"`，丢掉 B1 修正；518 行金标准确率未测 |

未实测项一律标"未实测"，不拿估计数当实测数。

## 4 机制解释

术语定义：
- **音素**：语音的最小单位。中文前端把汉字转成音素串，模型再读音素串合成声音。
- **多音字**：同一个汉字在不同词里读音不同。例如"行"在"银行"读 háng，在"行走"读 xíng。
- **短语表**：一份"词 → 每个字该读什么"的对照表。

谁在查表：`misaki/zh_frontend.py:96-99` 调 `pypinyin.lazy_pinyin(...)`。pypinyin 内部 `converter.py:254-262` 先查 `PHRASES_DICT`：

```python
if phrase in PHRASES_DICT:
    pinyin_list = deepcopy(PHRASES_DICT[phrase])
else:
    for han in phrase:
        py = self._single_pinyin(han, ...)   # 单字默认音
```

查什么：查整个词（如"为着""银行""重播"），拿到每个字的声调标注。表来自 `pypinyin_dict` 的 411,957 条条目，由 `misaki/zh_frontend.py:85` 的 `large_pinyin.load()` 灌进 `PHRASES_DICT`，同时 `mmseg.retrain(mmseg.seg)` 重训分词器。

查不到时：退回单字默认音。本机对照（同一解释器，加载表前后）：

| 词 | 带短语表 | 不带短语表 |
|---|---|---|
| `为着` | `wei2 zhe5` | `wei4 zhe5`（错） |
| `更为` | `geng4 wei2` | `geng4 wei2` |
| `银行` | `yin2 hang2` | `yin2 hang2` |

这证明表只服务"文本→音素"的读音消歧。神经网络权重里没有这张表；表不在模型文件里。它是**前端脚手架**，不是模型能力。
我们已实现的裁剪（C2，默认关）：411,957 → 22,469 条，再省 195 MB；语料内读音逐字相同，代价是语料外新词退回单字默认音。

依赖链（回答"谁把 pypinyin、jieba 拉进来"）：

```
kokoro 0.9.4
  └─ misaki[en]  → spacy, spacy-curated-transformers → torch
                 → espeakng-loader, phonemizer-fork, num2words
  └─ (lang_code='z' 时 from misaki import zh)
       misaki[zh] → pypinyin, pypinyin-dict, jieba, cn2an, ordered-set
```

`kokoro` 的 METADATA 只写 `misaki[en]`；中文前端要的 pypinyin/jieba 来自 misaki 自己的 `zh` extra（`misaki-0.9.4.dist-info/METADATA` 的 `Provides-Extra: zh`）。调用 `KPipeline(lang_code='z')` 时 `pipeline.py:123` 主动 `from misaki import zh`，于是这些包进入进程。

## 5 未核实清单

1. 官方 v1.1-zh **带模型**的总峰值 RSS：本次只跑到首句 G2P（794.0 MB），未加载 KModel，故未测。
2. `sherpa-onnx` 的真实峰值 RSS、启动时间、RTF：只有 100–250 MB 量级估计，未实测。
3. sherpa `lexicon-zh.txt` 对我们 518 行金标 / 4000 句语料的覆盖率与准确率：未测。
4. `number-zh.fst` 与我们 `normalize_text(text, lang)` 的货币/千分位/ISO 日期规则是否等价：未比对。
5. 官方各语言前端（ja/vi）的内存占用：不在本次范围。
6. 老路径音素串能否通过改词表映射适配 v1.1-zh 模型：未做，属重训范畴。

## 6 交接

**结论**：官方中文 Kokoro 也带 200+ MB 级字典外挂，只在 v1.1-zh 这一支；我们不比官方差，且运行时更省（567 MB vs 794 MB 安静模式）。

**关键数字**：老路径安静 531.6 MB / v1.1-zh 安静 794.0 MB / 老路径带模型首句 1520.3 MB；`import kokoro` 一次 +391 MB；短语表 411,957 条、源 16.8 MB、内存约 225 MB；磁盘模型 327 MB；我们 567 MB。

**文件**：本报告 `reference/research/upstream-zh-frontend.md`；脚本 `.tmp/bench/upstream_zh_kpipeline_probe.py`；原始输出 `.tmp/bench/upstream_zh_kpipeline_probe.out`；已有证据 `reference/research/runtime-slimming-acceptance.md`、`reference/research/runtime-slimming-plan.md`、`reference/research/sherpa-onnx-feasibility.md`。

**复现命令**：

```bash
cd /Users/greener/project/paradee-zh
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
$PY .tmp/bench/upstream_zh_kpipeline_probe.py
# 依赖链核对
grep -i "^Requires-Dist\|^Provides-Extra" \
  vendor/paradee/training/.venv/lib/python3.12/site-packages/{kokoro,misaki}-*.dist-info/METADATA
# 磁盘体积
du -sh vendor/paradee/training/.venv/lib/python3.12/site-packages/pypinyin_dict/phrase_pinyin_data/ \
      vendor/paradee/training/.venv/lib/python3.12/site-packages/jieba/
```

**风险**：

- 照抄官方老路径会换掉音素格式（IPA 箭头 vs 中文符号），等于换词表，需重训；不要当作零成本省内存手段。
- 官方安静模式也要先付 torch+spacy 的 391 MB；只比"前端字典"会低估官方总体占用。
- sherpa 路线的 100–250 MB 是估计，不是实测；拿它当承诺数字会误导决策。
