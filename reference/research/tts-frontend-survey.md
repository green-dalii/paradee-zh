# TTS 前端调研：文字→音素这一步放在哪里

> **日期**：2026-11-25。**任务边界**：只调研，不改代码。本文不训练、不评测、不改任何已有文件、不 git add/commit。
> **唯一问题**：别的 TTS 怎么做"文字→音素"？端到端 TTS 是不是已经把这一步内化进模型权重？
> **口径**：外部事实在 2026-11-25 用 `curl` 读公开仓库源码、模型卡与论文确认，逐条给路径。未核实项见 §5。
> **"端到端"在本文的定义**：字或子词进、波形出、推理链里**不显式产生音素**。这不是严格的 text-to-wave。

## 0. 术语（首次出现处给定义）

- **G2P**（grapheme-to-phoneme，字形到音素）：把文字转成音素或注音串的模块。本项目的中文 G2P 是 misaki.zh（内含 pypinyin + jieba）。
- **音素进（phoneme-in）**：模型输入是音素、IPA 或注音符号。G2P 在模型**外**。
- **字/BPE 进（char/BPE-in）**：模型输入是汉字或子词。模型权重里必须含"字形→声音"的映射。
- **外挂词典**：模型之外的可查表数据，例如多音字短语表、分词词典、发音词典。
- **"内化"**：读音知识只存在于权重里，推理不查任何外部词表。

## 1. 结论表

| # | 类别 | 代表 | 中文前端是什么 | 要外挂词典吗 | 读音在权重里吗 |
|---|---|---|---|---|---|
| 1 | ① 音素进 | Kokoro-82M-zh | misaki.zh：pypinyin **411,957 条**短语表 + jieba，输出注音符号 | **要**（≈217 MB + ≈110 MB） | 否。权重只学音素→波形 |
| 2 | ① 音素进 | Piper | 内嵌 espeak-ng 做音素化；官方有 4 个 `zh_CN` 音色 | 要（espeak 自带词典，随引擎） | 否 |
| 3 | ① 音素进 | VITS 原版 | `symbols.py` 定符号集，官方英文配方用 espeak 音素 | 要（espeak/phonemizer） | 否 |
| 4 | ① 音素进 | eSpeak 系 | espeak-ng 规则 + 词典直接出 IPA（含 `cmn` 文件） | 要 | 否 |
| 5 | ② 字/BPE 进 | Tortoise | 无中文前端：BPE 词表 255，只有英文 cleaners | 中文不支持 | — |
| 6 | ② 字/BPE 进 | Bark | 多语言 BERT 词表 **119,547**，汉字直接进 | 不要读音词典 | 部分（常见字） |
| 7 | ② 字/BPE 进 | ChatTTS | 中文 BERT WordPiece 词表 **21,128**，汉字直接进 | **不要**（无 pypinyin/jieba） | 部分（常见字） |
| 8 | ② 字/BPE 进 | XTTS-v2 | BPE 词表 6,681，但中文先经 **pypinyin** 转拼音 | **要**（pypinyin） | 只学拼音→声音 |
| 9 | ② 字/BPE 进 | CosyVoice | Qwen 系 BPE；可选 **ttsfrd** 前端包（339 MB） | 要（可选资源包） | 部分 |
| 10 | ② 字/BPE 进 | F5-TTS | 拼音词表 **2,545**；推理用 jieba + pypinyin 造拼音 | **要**（jieba + pypinyin） | 只学拼音→声音 |
| 11 | ② 字/BPE 进 | GPT-SoVITS | pypinyin + jieba_fast 转声母/韵母，共 **322** 符号 | **要** | 否（输入就是拼音） |

**一句话读表**：只有第 6、7 行是"字直接进、不查读音词典"。第 8–11 行虽然壳是"端到端 LLM/DiT"，推理代码里仍然调 pypinyin 或等价的 G2P。**所以"端到端"不等于"读音已内化"。**

## 2. 分类

### 2.1 ① 音素进：读音在模型外

- **Kokoro-82M-v1.1-zh**：`kokoro/pipeline.py:5` 直接 `from misaki import en, espeak`，`:133` 用 `misaki.zh.ZHG2P` 产音素；`misaki/pyproject.toml:30` 写明 `zh` 依赖 = `jieba, ordered-set, pypinyin, cn2an, pypinyin-dict`。中文词表是 **178 槽位 / 171 符号**（本仓 [kokoro-zh.md](kokoro-zh.md) §0）。⇒ 前端就是 pypinyin 大表 + 分词器，和本项目同源。
- **Piper**：上游 README 原文 "embeds espeak-ng for phonemization"（[OHF-Voice/piper1-gpl](https://github.com/OHF-Voice/piper1-gpl)；旧仓 [rhasspy/piper](https://github.com/rhasspy/piper) 已迁走）。中文音色 4 个：`zh_CN-chaowen-medium`、`zh_CN-huayan-medium`、`zh_CN-huayan-x_low`、`zh_CN-xiao_ya-medium`（[voices.json](https://huggingface.co/rhasspy/piper-voices/resolve/main/voices.json)）。⇒ 读音责任交给 espeak-ng，不交权重。
- **VITS 原版**：`text/__init__.py` 只是 `symbols → id` 查表；`text/cleaners.py:88` 的英文路径是 `phonemize(text, language='en-us', backend='espeak')`。⇒ 结构上"符号集可换"，官方配方是音素进。
- **eSpeak 系**：espeak-ng 自带规则与词典，`espeak-ng-data/lang/sit/cmn` 存在（中文普通话音色定义）。它是最典型的"外挂 G2P"：连我们纯中文路径也要装 `espeakng-loader`（本仓 [kokoro-zh.md](kokoro-zh.md) §0 第 7 条）。

### 2.2 ② 字或 BPE 进：读音应该在权重里，但多数项目仍外挂

- **Tortoise**：`tortoise/utils/tokenizer.py` 用 `tokenizers` 的 BPE（`vocab: 255`），cleaners 只有英文规则；无中文。⇒ 不能当中文样本。
- **Bark**：`bark/generation.py:244` `BertTokenizer.from_pretrained("bert-base-multilingual-cased")`，词表 119,547（[config.json](https://huggingface.co/bert-base-multilingual-cased/resolve/main/config.json)）；能编码汉字，推理无 pypinyin。⇒ 字进的真实样本，读音全靠权重。
- **ChatTTS**：`ChatTTS/model/tokenizer.py:22-27` 用 `BertTokenizerFast`；权重里 `asset/tokenizer/tokenizer.json` 是 WordPiece，词表 **21,128**；requirements 无 pypinyin/jieba，只在 Linux 装 WeTextProcessing 做文本归一化。⇒ 同样字进，**不查读音词典**。
- **XTTS-v2**：`TTS/tts/layers/xtts/tokenizer.py:6` `import pypinyin`，`:572-574` `chinese_transliterate()` 把汉字压成 TONE3 拼音，`:631-634` 中文路径先过它再进 BPE（`vocab: 6,681`，[vocab.json](https://huggingface.co/coqui/XTTS-v2/resolve/main/vocab.json)）；同文件 `char_limits["zh"] = 82`。⇒ 壳是 BPE，读音仍是 pypinyin 给的。
- **CosyVoice**：`cosyvoice/cli/frontend.py:57-63` 可加载 `ttsfrd` 前端并 `set_lang_type('pinyinvg')`，`:137-140` 用它的输出拼回文本；文本 tokenizer 是 `AutoTokenizer`（Qwen 系 BPE，`cosyvoice/tokenizer/tokenizer.py:311`）。ttsfrd 资源包 `resource.zip` = **338,914,555 B（≈339 MB）**（[CosyVoice-ttsfrd](https://huggingface.co/FunAudioLLM/CosyVoice-ttsfrd)）。⇒ 外挂没消失，只是从"词典"换成"G2P 引擎包"。
- **F5-TTS**：发布权重的词表是**拼音字符**（`data/Emilia_ZH_EN_pinyin/vocab.txt`，2,545 行；论文写 2,546 含 filler）。`src/f5_tts/model/utils.py:12,148` 的 `convert_char_to_pinyin()` 用 `rjieba.cut` + `lazy_pinyin(style=TONE3, tone_sandhi=True)`。⇒ 推理必装 jieba 系 + pypinyin。
- **GPT-SoVITS**：`GPT_SoVITS/text/chinese2.py:5-6` `from pypinyin import lazy_pinyin, Style`，`:20-24` `jieba_fast` + `posseg`，`:31` 可选 `g2pw` 多音字消歧；`text/symbols.py` 共 **322** 个符号（声母/韵母/调 + 英文 phone）。⇒ 严格说它是"拼音进"，不是汉字进；列在 ② 只按"非 IPA、端到端训练"的大类。

## 3. 中文侧实证（3 条，含来源）

### E1 F5-TTS：论文自己承认用 jieba + pypinyin 造读音标签

- **依赖**：`src/f5_tts/model/utils.py:12` `from pypinyin import Style, lazy_pinyin`；同文件 `:148` 起 `convert_char_to_pinyin()` 先 `rjieba.cut(text)`，再按词 `lazy_pinyin(..., tone_sandhi=True)`。
- **词表**：拼音字符表 2,545 行（仓库 `data/Emilia_ZH_EN_pinyin/vocab.txt`）；论文写 **2,546**（含 filler）。
- **训练标签怎么造**：训练数据准备脚本 `src/f5_tts/train/datasets/prepare_csv_wavs.py:37,101` 直接 import 同一个 `convert_char_to_pinyin`，把整句文本批量转拼音后建词表。
- **论文原话**：F5-TTS 论文正文写"we directly use alphabets and symbols for English... use jieba and pypinyin to process raw Chinese characters to full pinyins"（[arXiv:2410.06885](https://arxiv.org/abs/2410.06885)）。
- **含义**：模型是"拼音字母序列进"，多音字消歧发生在 **pypinyin + jieba**，不在权重。

### E2 XTTS-v2：BPE 壳，中文路径先转拼音

- **依赖**：`TTS/tts/layers/xtts/tokenizer.py:6,572-574`；`chinese_transliterate()` 用 `pypinyin.pinyin(style=TONE3, heteronym=False, neutral_tone_with_five=True)`。
- **调用点**：同文件 `:631-634`，`lang == "zh"` 时 `multilingual_cleaners()` 之后串 `chinese_transliterate()`，然后才 BPE `encode()`。
- **词表**：BPE **6,681**（`coqui/XTTS-v2` 的 `vocab.json`）。
- **含义**：`heteronym=False` ⇒ 只用 pypinyin 的**默认读音**，多音字靠 pypinyin 的短语表兜底。推理链路已核实；训练侧是否共用同一 cleaners 未核实（见 §5）。

### E3 GPT-SoVITS：读音标签由 pypinyin + jieba_fast 在训练前生成

- **依赖**：`GPT_SoVITS/text/chinese2.py:5-6` pypinyin；`:20-24` `jieba_fast` + `posseg`；`:31` 可选 `g2pw`（另一套多音字模型）；`requirements.txt` 含 `pypinyin`、`jieba_fast`、`jieba`、`cn2an`、`g2p_en`。
- **词表**：`GPT_SoVITS/text/symbols.py` = **322** 个符号（拼音声母/韵母/调 + 英文 phone + 标点）。
- **训练标签怎么造**：`GPT_SoVITS/prepare_datasets/1-get-text.py:92` 调 `clean_text()`，后者走 `text/chinese2.py` 的同一条 pypinyin 路径（`:84-85` `lazy_pinyin(style=INITIALS/FINALS_TONE3)`）。⇒ 训练与推理共用同一份前端，读音知识在代码里。
- **对照**：ChatTTS（WordPiece 21,128）与 Bark（BERT 119,547）是"无 G2P"的反例；它们能读常见字，但没有任何多音字消歧模块。⇒ "内化"在工程上存在，只覆盖高频字。

## 4. 对我们的启示（只给判定）

**判定：不是"架构上不可能"，是"数据量不够"。**

- 存在纯字进、不查读音词典的模型（ChatTTS 21,128 词表、Bark 119,547），说明"字→音"可以被权重学。架构不是墙。
- 但外挂的那张表是**查表型知识**：我们实测读音错误集中在词表级（训练分布 19.1% 高风险字错、`为` 55.3%），而补丁式前端能把表面读音 76.89% → 95.15%（[polyphone-audit.md](polyphone-audit.md)、[v111-release.md](v111-release.md)）。这类知识要靠权重学，需要把这些上下文都放进训练分布。
- 规模对不上：411,957 条短语表 ≈217 MB，而全模型 int8 只有 8.46 MB；语料只有 zh 12k 句。⇒ 判定为**数据量/覆盖面不够**，不是网络结构不允许。
- 一个前提要说清：本项目学生输入是 **178 槽音素**（硬约束 #1），"字进"要先换词表。那是工程选择，不改变上面的判定。

## 5. 未核实清单

| 项 | 状态 |
|---|---|
| Bark 中文发音质量、官方是否承诺中文 | 未核实（只核实了分词器是 BERT 多语言） |
| CosyVoice 的 ttsfrd 输出到底是拼音还是汉字（`pinyinvg` 的字面含义） | 未核实（代码只看到 JSON 的 `text` 字段被拼回） |
| Piper `zh_CN` 音色的多音字正确率 | 未核实（只核实了音色存在、音素化靠 espeak-ng） |
| VITS 中文复现仓库是否统一用 pypinyin | 未核实（只核实官方英文配方用 espeak） |
| ChatTTS 训练语料是否做过读音标注 | 未核实 |
| XTTS-v2 训练侧是否用同一 pypinyin cleaners | 未核实（只核实了推理路径） |
| XTTS-v2 中文实际读音错误率 | 未核实（代码路径已核实） |
| 各仓库行号会随后续 commit 漂移 | 已知风险，见 §6 |

## 6. 交接

**结论**
1. 读音这一步只有 ① 音素进把它完全放在模型外；② 里只有少数纯字进模型（ChatTTS、Bark）把它放进权重。
2. 主流"端到端"中文 TTS（XTTS / F5-TTS / GPT-SoVITS / CosyVoice）推理代码仍依赖 pypinyin 或等价 G2P；CosyVoice 的外挂包是 339 MB。
3. 对本项目的判定：8M 权重内化读音**不是架构问题，是数据量问题**（见 §4）。

**文件**
- 本文是唯一新增文件：`reference/research/tts-frontend-survey.md`。未改任何已有文件，未 git add/commit。
- 本地数字来源：[docs/zh-CN/deployment.md](../../docs/zh-CN/deployment.md) §5（567 MB 分解）、[runtime-slimming-plan.md](runtime-slimming-plan.md)（217 MB / 110 MB）、[runtime-slimming-acceptance.md](runtime-slimming-acceptance.md)（C2 411,957→22,469）、[kokoro-zh.md](kokoro-zh.md)（178/171）。

**复现**（外部事实都是公开文件，直接读）
```bash
curl -sS https://raw.githubusercontent.com/hexgrad/misaki/main/pyproject.toml | grep -A2 '^zh'
curl -sS https://raw.githubusercontent.com/coqui-ai/TTS/dev/TTS/tts/layers/xtts/tokenizer.py | grep -n pypinyin
curl -sS https://raw.githubusercontent.com/SWivid/F5-TTS/main/src/f5_tts/model/utils.py | sed -n '148,160p'
curl -sS https://raw.githubusercontent.com/RVC-Boss/GPT-SoVITS/main/GPT_SoVITS/text/chinese2.py | sed -n '1,35p'
curl -sSL https://huggingface.co/2Noise/ChatTTS/resolve/main/asset/tokenizer/tokenizer.json | python3 -c "import json,sys;d=json.load(sys.stdin);print(d['model']['type'],len(d['model']['vocab']))"
curl -sSL https://huggingface.co/coqui/XTTS-v2/resolve/main/vocab.json | python3 -c "import json,sys;d=json.load(sys.stdin);print(len(d['model']['vocab']))"
```
- 词表行数：`curl -sS .../F5-TTS/main/data/Emilia_ZH_EN_pinyin/vocab.txt | wc -l` → 2545。

**风险**
- 外部仓库默认分支与行号会漂移；引用时以函数名/文件名为准，行号只当 2026-11-25 的快照。
- Piper 主仓已迁到 `OHF-Voice/piper1-gpl`，旧 README 只剩一句迁移提示。
- Hugging Face 大文件下载依赖网络；`gated` 状态与文件路径可能变化。
- 本文不评估各系统音质，只回答"读音在哪"。
