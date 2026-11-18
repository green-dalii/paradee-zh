# sherpa-onnx 能否承接我们的 Kokoro 蒸馏模型（可行性调研，2026-11-17 21:10）

日期：2026-11-17。任务边界：**只调研，不改任何已有文件，不 commit**；本报告是本轮唯一新建文件。
本调研是对 [product-levers §14](product-levers.md) 的续作：那里列了 7 条"未核实"，本报告核实了其中第 2 条（`tokens.txt`）、第 4 条（`voices.bin` 格式）与第 3 条的一半（lexicon 读音来源），其余仍列在文末"未核实清单"。

## 结论

| 问题 | 结论 |
|---|---|
| 词表 | **完全一致**：171 符号、符号集合与 `sym→id` 映射逐项相同、0 差异；178 槽位中有 7 个空槽（0/8/26/27/28/29/174）。**不是阻碍**。 |
| metadata | 我们的 ONNX `custom_metadata_map` **完全为空**。补 4 个 key 本身是"改导出脚本几行"；但把 `voice` int64 换成 sherpa 要的**外部 `style` float32 向量**、并处理第 4 个 `noise` 输入，是**图手术**（导出脚本几十行 + ONNX 节点改写）。**不动权重、不重训**，但绝不是"只补 metadata 就能跑"。 |
| 中文 G2P | sherpa 的 `lexicon-zh.txt` 由 **pypinyin 单字/词组表 + misaki.zh(ZHG2P 1.1)** 离线生成，**只有 3 条人工短语补丁**，且生成时**删掉了 `jieba.posseg.lcut()`、POS 一律写死为 `"v"`**。有 misaki 变调/`modified_tone`，但没有我们的 B1 修正层。**读音回归风险高**；sherpa 在我们 515 条金标上的准确率**未实测**。 |
| 工程量/收益 | "让它跑起来"约 **6–9 人天**（含三道读音门）；最可能失败 3 点见 §4.3。收益侧只有**预期峰值内存 100–250 MB（量级估计，未实测）**，对照我们当前实测峰值 856 MB。 |

**总判断**：接口层面**可行但需一次"只导出、不重训"的改造**；真正的风险不在工程，而在**换前端后读音/声调要全部重过门**。建议先做半天离线实验（装包、跑官方 int8 模型、量内存），再决定是否投入改造。

---

## 1. tokens.txt 比对

### 证据来源

- 我们：`models/paradee_zh_en_v1.2/config.json` L5（`n_token: 178`）、L10–L182（`vocab`）、L183（teacher = `hexgrad/Kokoro-82M-v1.1-zh`）、L188（说明 171 符号/178 槽位）。
- 远端（**成功**）：[csukuangfj/kokoro-multi-lang-v1_1/tokens.txt](https://huggingface.co/csukuangfj/kokoro-multi-lang-v1_1/resolve/main/tokens.txt)（HTTP 200，171 行）。
- 远端（失败，记录在案）：[hexgrad/Kokoro-82M-v1.1-zh/tokens.txt](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh/resolve/main/tokens.txt) → **404**；[k2-fsa/kokoro-multi-lang-v1_1/tokens.txt](https://huggingface.co/k2-fsa/kokoro-multi-lang-v1_1/resolve/main/tokens.txt) → **401**（gated/不存在）。

### 复现脚本（inline 运行，未落盘）

```python
import json, urllib.request
URL="https://huggingface.co/csukuangfj/kokoro-multi-lang-v1_1/resolve/main/tokens.txt"
raw = urllib.request.urlopen(URL, timeout=30).read().decode("utf-8")
tok = {}
for ln in raw.splitlines():
    if not ln.strip(): continue
    sym, idx = ln.rsplit(" ", 1); tok[sym] = int(idx)
cfg = json.load(open("models/paradee_zh_en_v1.2/config.json"))
vocab = cfg["vocab"]
ss_tok, ss_v = set(tok), set(vocab)
print("lines:", len(tok), "ours:", len(vocab), "n_token:", cfg["n_token"])
print("symbol sets equal:", ss_tok == ss_v)
print("only in tokens.txt:", sorted(ss_tok - ss_v), " only in ours:", sorted(ss_v - ss_tok))
print("id map equal:", tok == vocab)
diffs = [(s, tok.get(s), vocab.get(s)) for s in sorted(ss_tok|ss_v) if tok.get(s)!=vocab.get(s)]
print("id mismatches:", len(diffs), diffs)
used = set(vocab.values()); maxid = max(used)
print("unused slots:", [i for i in range(maxid+1) if i not in used])
```

### 结果

```
lines: 171   ours: 171   n_token: 178
symbol sets equal: True
only in tokens.txt: []   only in ours: []
id map equal: True
id mismatches: 0
unused slots: [0, 8, 26, 27, 28, 29, 174]
```

**结论**：逐符号、逐 id **全部一致**，差异数 = **0**。之前担心的"9 个被声调复用的 id"与"月/十/压/言/阳/要/阴/应/用/又/中/外/万/王/为/文/瓮/我/元/云"这些特殊槽（见 [product-levers §14.6 L438](../../reference/research/product-levers.md)）在这次比对中都对上了。远端 `tokens.txt` 可直接复用，不需要重新生成。

---

## 2. metadata 能否补

### 2.1 我们的 ONNX 现状（本地实测）

`onnxruntime 1.30.0`，`sess.get_modelmeta().custom_metadata_map` 输出：

```
custom_metadata_map: (EMPTY)   keys: []
has style_dim ? False   has n_speakers ? False   has sample_rate ? False   has voice ? False
inputs : input_ids int64[1,'tokens'] · speed float32[1] · voice int64[1] · noise float32[1,'noise_len']
outputs: Addwaveform_dim_0 float32['samples'] · durations int64[1,'tokens']
```

（`output_names=["waveform","durations"]` 见 `scripts/export_paradee_zh_en.py` L209；ORT 实际暴露名是 `Addwaveform_dim_0`，sherpa 按**位置**取 `out[0]`，所以不碍事，但需在离线实验中确认，见"未核实清单"。）

### 2.2 sherpa 对模型的要求（源码，非推测）

[offline-tts-kokoro-model.cc](https://github.com/k2-fsa/sherpa-onnx/blob/master/sherpa-onnx/csrc/offline-tts-kokoro-model.cc)（`raw` 链接：[源文件](https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/sherpa-onnx/csrc/offline-tts-kokoro-model.cc)）：

- `Init()` 读 `sample_rate`（必填）、`n_speakers`（必填）、`voice`（字符串，缺省 `"en-us"`）、`style_dim`（**必须 3 维**，且 `style_dim[1] == 1`）；`version`/`has_espeak`/`speaker_names` 可选。
- `voices.bin` 校验：`#floats == style_dim[0] * style_dim[2] * n_speakers`，即 `styles_` 布局 `(n_speakers, style_dim[0], 1, style_dim[2])`；`max_token_len = style_dim[0]`。
- `Run()`：断言 batch=1；`len = x.shape[1] - 2`（前后各一个 PAD）；`p = styles_ + sid*dim0*dim1 + len*dim1`，`dim1 = style_dim[2]`；**按位置**喂 3 个输入 `{x, style_embedding[1,dim1], speed[1]}`，只返回 `out[0]`。
- [add_meta_data.py](https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/scripts/kokoro/v1.1-zh/add_meta_data.py) 展示了写 metadata 的全部代码：`model.metadata_props.add()` 循环写 `sample_rate/version/voice/style_dim/n_speakers/...`，**就是几行**。
- [generate_voices_bin.py](https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/scripts/kokoro/v1.1-zh/generate_voices_bin.py)：每个 `voices/<name>.pt` 的 `m.shape == (510, 1, 256)`，按 speaker 顺序 `tobytes()` 拼接 ⇒ `style_dim = [510, 1, 256]`。

### 2.3 我们的图与它的差距（本地实测）

| 项 | sherpa 期望 | 我们的图 | 差距性质 |
|---|---|---|---|
| 输入 1 | `input_ids` int64 | `input_ids` int64[1,tokens] | 一致 |
| 输入 2 | **`style` float32[1,D]**（外部向量） | **`speed` float32[1]** | 语义/位置都不同 |
| 输入 3 | `speed` float32[1] | **`voice` int64[1]** | 语义/位置都不同 |
| 输入 4 | 无 | **`noise` float32[1,noise_len]** | 多一个必需输入，ORT 会报 missing input |
| metadata | 4 个 key | 空 | **补几行即可** |
| style 表 | 单一 D 维，按 token 长度切片 | 两张独立表：`ts.style` **[2,32]**（fp16  initializer `ts.style_16`+Cast）、`vd.style` **[2,16]**（fp32 initializer）；两个 Gather 都 indexed by `voice` | **结构不匹配** |

依据：`scripts/export_paradee_zh_en.py` L162–L171（`forward` 里 `self.ts.style[voice]` / `self.vd.style[voice]` 被用三次）、L173–L174（加载两半）、L206–L212（导出 `input_names`）、L220–L277（P4 的 `noise` 图手术）、L324–L327（运行时 feed）。

### 2.4 判定："改导出脚本的几行" vs "要动模型结构"

- **补 metadata：几行**。照抄 `add_meta_data.py` 的循环即可（`sample_rate=24000`、`n_speakers=2`、`style_dim=[maxlen,1,D]`、`voice="..."`）。
- **接口适配：要动导出图，但不动权重、不重训**。具体：
  1. 在 `Paradee2.forward` 增加 `style` 参数，删掉两个 `Gather(style_table, voice)`，改为消费外部输入；因为两张表维数不同（32 / 16），可行做法是暴露一个 **D=48** 的 `style` 输入，图内 `Slice` 成 `[0:32]` 喂文本端、`[32:48]` 喂解码端（约 10–20 行 ONNX 节点改写；需重跑 `onnx.checker`）。
  2. 把第 4 个 `noise` 输入收回图内（回退 P4  surgery，或烘成固定 initializer）——sherpa 只传 3 个张量。
  3. 输入顺序重排为 `[input_ids, style, speed]`，并核对 `speed` 方向（我们的 `n = round(dur/speed)`，即 speed↑=更快；sherpa 的 `length_scale` 逻辑是 `speed = 1/length_scale`，需实测对齐）。
  4. `voices.bin` 生成：把每个音色的 `ts.style[vi]`(32) 与 `vd.style[vi]`(16) 拼成 48 维，按 `max_token_len` 行**复制同一个向量**（我们的 style 与 token 长度无关，sherpa 却按长度切片），2 音色 × 510 行 × 48 × 4 B ≈ **196 KB**。
- **不需要重训**：style 表本身就是权重，直接导出即可；图手术只换"style 从哪来"。

---

## 3. 中文 G2P 替换的实际读音风险

### 3.1 sherpa 的 lexicon 怎么生成（直接源码证据）

[generate_lexicon_zh.py](https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/scripts/kokoro/v1.1-zh/generate_lexicon_zh.py)（`scripts/kokoro/v1.1-zh/`，逐行要点）：

- `from pypinyin import load_phrases_dict, phrases_dict, pinyin_dict` —— 词表就是 **pypinyin 的单字表 + 词组表**。
- `user_dict = {"还田":..., "行长":..., "银行行长":...}` —— **人工词库只有 3 条**，`load_phrases_dict(user_dict)` + `phrases_dict.phrases_dict.update(...)`。
- `g2p = zh.ZHG2P(version="1.1")` —— 音素化用 **misaki.zh**。
- `generate_chinese_lexicon()`：遍历 `pinyin_dict.pinyin_dict` 的汉字 key 与 `phrases_dict.phrases_dict` 的词 key，逐个 `process_text(g2p.frontend, ...)` 得到音素串。
- `process_text()` 的 docstring 明写 **"This function is modified from misaki ... Note that we have removed `jieba.posseg.lcut()`."**，并把 `seg_cut = [(text, "v")]` —— **POS 一律写死为动词**。
- 同函数调用 `self.tone_modifier.modified_tone(word, pos, sub_finals)` 和 `_merge_erhua(...)` ⇒ **变调与儿化有做**，但因为 pos 恒为 `"v"`，依赖词性的多音字消歧能力被关掉。

运行时 [offline-tts-kokoro-impl.h](https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/sherpa-onnx/csrc/offline-tts-kokoro-impl.h)：`LoadLexicon` 读 `lexicon-zh.txt` 等，`TokenizeFromLexiconStr` 做**最长匹配**；CJK 未命中则逐字查，仍 OOV 则打日志 `OOV character skipped` 并跳过；数字/日期由 `tn_list_`（`number-zh.fst` 等 rule FST）先归一化。**运行时不再有 Python / misaki / jieba 分词**。

> 附注：任务中提到的 `kokoro-multi-lang-lexicon.cc` 在**当前 master 不存在**（[raw URL](https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/sherpa-onnx/csrc/kokoro-multi-lang-lexicon.cc) → 404；GitHub tree API 列出所有 `*lexicon*`/`*kokoro*` C++ 文件均无此名）。旧版/DeepWiki 引用的是重构前的布局；当前实现在 `offline-tts-kokoro-impl.h`。这点需要纠正，不能把旧文件名当作现状证据。

### 3.2 我们的读音基线

- `scripts/g2p_b1.py` L2–L41：B1 层修 `tone_sandhi` 过度中和（L6–L10）、4 个 A 级单字 POS 默认（L11–L13）、R8 引入的 `为` 错读（L14–L16）、18 条短语补丁（L17）。
- `AGENTS.md` L133 / `reference/research/v111-release.md` L12：可归属口径 **490/515 = 95.15 %**（全量 490/518 = 94.59 %），`tone_sandhi` 误伤 31 → 1。
- v1.2 的立项理由：三声被判四声 zh **17.90 % → 5.79 %**（`README.md` L8）。

### 3.3 判断

| 维度 | sherpa 现状 | 判断 |
|---|---|---|
| 读音来源 | pypinyin 单字+词组表 → misaki.zh ZHG2P 1.1 音素化；3 条人工补丁 | **已核实**（源码） |
| 多音字 | 靠 pypinyin 词组表 + misaki；POS 被写死 `"v"`，无词性消歧；人工补丁仅 3 条 | **已核实**"没有等价于 B1 的层"；**覆盖率/准确率未实测** |
| 变调 | 调用 `tone_modifier.modified_tone` + `_merge_erhua`，即 misaki 的变调/儿化逻辑在 | **已核实**"有调用"；**具体变调对错未实测** |
| 与我们 B1 的关系 | 无 `tone_sandhi` 过度中和修复、无 4 个 A 级 POS 默认、无 18 条短语 | **风险明确**：B1 修过的 31 处 sandhi、`为/长/重/地/干` 等很可能回退 |

**诚实结论**：sherpa 的读音**不是**人工精校的大词库（只有 3 条手工补丁），它是 pypinyin + misaki 的自动派生；因此**换成 sherpa lexicon 等于丢掉 B1**，v1.2 的三声改进（17.90 → 5.79 %）与 95.15 % 的读音读数**必须重新验证**。sherpa 在我们 518 行金标上的准确率、对我们语料的覆盖率：**未核实/未实测**。若要保住读音，需把 B1 补丁移植进 sherpa 的 `process_text`（约百行脚本），这部分额外计入 §4.1。

---

## 4. 工程量与收益的诚实估计

### 4.1 "让它跑起来"的步骤清单

| # | 步骤 | 人天 | 说明 |
|---|---|---|---|
| 1 | 离线可行性实验：装 `sherpa-onnx`（或用 conda `ai` 环境已有 1.10.1）、下载官方 `kokoro-int8-multi-lang-v1_1`、跑通中文、量真实 RSS/启动时间 | 0.5 | 不动产品、不动我们的模型；先否证/确认收益 |
| 2 | 导出改造（fork `export_paradee_zh_en.py`，加 `--sherpa` 模式）：双 style 表拼 48 维外部输入 + 图内 `Slice`；收回 `noise`；输入重排 `[input_ids, style, speed]`；`onnx.checker` + 同 feed 逐字节对比 | 1.5–2 | **只导出不重训**；最易出错的一步 |
| 3 | metadata 写入（`sample_rate=24000`, `n_speakers=2`, `style_dim=[510,1,48]`, `voice`, `speaker_names`） | 0.25 | 照抄 `add_meta_data.py` |
| 4 | `voices.bin` 生成（2×510×48 float32 ≈ 196 KB）+ 与图内原 style 表的数值一致性核对 | 0.5 | 需确认按长度复制不改变音色 |
| 5 | 前端/lexicon 准备：复用已核对的 `tokens.txt`；英文 `lexicon-us-en.txt`；`number-zh.fst`/`date-zh.fst`；中文 `lexicon-zh.txt` **二选一**：(a) 用 sherpa 官方现成版（0.25 天，接受读音回退）/ (b) 把 B1 移植进 `generate_lexicon_zh.py` 重新生成（1–2 天，保读音） | 0.25 或 1–2 | 这是读音风险的实际处理点 |
| 6 | 集成接线：sid 映射（af_heart/zf_023 ↔ 0/1）、speed/length_scale 方向、native lib 构建与 Python/CLI 接入 | 1–1.5 | |
| 7 | 验证门：`g2p_consistency.py`、34 句 `golden_check`、515 行 B1 金标、`tone_check`、zh CER、混读召回、RTF、峰值 RSS；与现运行时逐句对照 | 2–3 | **不可省**；换前端三道门全要重跑 |
| **合计** | | **约 6–9 人天**（若不移植 B1 则下限 ≈5） | 属"1–1.5 人周"，非半天可成 |

### 4.2 收益侧（只有一项）

- **预期峰值内存：量级 0.1–0.25 GB（100–250 MB）—— 明确标注「未实测，按组件大小推的量级估计」。**
  依据：8.46 MB int8 模型 + 2–6 MB lexicon/FST + ORT session（本机实测 int8 session 单独 ≈107 MB，`.tmp/bench/lever2/mem_breakdown.json` L24–L29）+ native C++ 前端，去掉 Python 的 spacy/torch/misaki 字典（本机实测这部分是主要占用）。
- 对照（**已实测**）：我们当前端到端峰值 **856 MB**（`mem_breakdown.json` L100–L113）；路线 A 惰性前端实测 **589 MB**（[product-levers.md](../../reference/research/product-levers.md) L397）。
- 不在本调研范围、也不写数字：RTF/首包时延的收益（未测）、体积变化（未测）。

### 4.3 最可能失败的 3 个点

1. **style 接口结构性不匹配（硬失败/静默串音色）**：两张表 32/16 维 vs sherpa 单一 `style_dim[2]`；sherpa 还按 token 长度切片，而我们的 style 与长度无关。若拼接/切片错位，或把 32/16 顺序接反，音色会串且**不报错**——与 AGENTS #7 同类静默错。必须做"同一 style 下新旧图逐字节一致"的门。
2. **读音回归（质量失败，最可能真正否决这条路线）**：sherpa 的 lexicon 等价于"pypinyin 默认 + misaki"，POS 被写死 `"v"`，没有 B1 的 31 处 sandhi 修复与 18 条短语；v1.2 的三声改进（17.90→5.79 %）与 95.15 % 读数很可能掉回去，且**词典驱动的前端读错不报错**，只有金标/CER/耳朵看得见。
3. **输入/输出契约（加载期硬失败或丢能力）**：第 4 个 `noise` 输入若不收回，ORT 直接 missing-input；输入顺序/语义若把 `style` 与 `speed` 接反，会出无声或错速；sherpa 只取 `out[0]`，**不消费 `durations`** ⇒ 我们依赖 `durations` 的时间戳/句级流式能力（见 `scripts/export_paradee_zh_en.py` L5–L10）在这条路上**丢失**，需要单独决定是否接受。

---

## 未核实清单（不要当结论用）

1. sherpa-onnx 用**我们的**改造图跑起来后的**真实峰值 RSS 与启动时间/首包时延** —— 未测；100–250 MB 只是量级估计。
2. `lexicon-zh.txt` 对我们 **518 行读音金标 / 4000 句语料**的覆盖率与读音准确率 —— 未测（只能确认其生成机制，不能确认其效果）。
3. `number-zh.fst` 与我们 `normalize_text(text, lang)` 的货币/千分位/ISO 日期/区间/时刻规则是否等价 —— 未比对；不等价会重现 v1.0 那类数字误读。
4. `speaker_names`/`voice` 字符串对我们双音色（en `af_heart` / zh `zf_023`）的语义如何映射、跨语种句内混读（`sid` 单值）会不会退化 —— 未核实。
5. 我们图内 `voice` → 外部 style 改造后，**音色是否与旧图逐字节一致**（尤其 32/16 拼接顺序、长度复制、fp16→fp32 转换）—— 未测，必须在步骤 2/4 设门。
6. `speed` 与 sherpa `length_scale` 的方向是否一致 —— 未实测。
7. ORT 暴露的输出名是 `Addwaveform_dim_0` 而非 `waveform`；sherpa 按位置取 `out[0]` 应当不碍事 —— **未实测确认**。
8. sherpa-onnx 的 Python/TTS 路径在本机是否可用（`conda ai` 有 `sherpa_onnx 1.10.1`，但此前只用于 ASR/CAM++，TTS API 与 native lib 未跑）—— 未测。
9. "v2.0.0 起不再用 espeak-ng ⇒ 可去掉 GPL 链"沿用 [product-levers §14.5 L427](../../reference/research/product-levers.md) 的旧结论，本轮**未重新核实**。
10. `hexgrad/Kokoro-82M-v1.1-zh/tokens.txt` 本身仍 404；本轮比对用的是 **sherpa 多语种仓**的 tokens.txt（已证与我们的 vocab 完全一致）。若将来要证明"与教师词表同源"，还需另找教师仓实际词表文件。

## 证据索引（URL / 本地路径）

- 远端：`https://huggingface.co/csukuangfj/kokoro-multi-lang-v1_1/resolve/main/tokens.txt`（200）
- 远端：`https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/sherpa-onnx/csrc/offline-tts-kokoro-model.cc`
- 远端：`https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/sherpa-onnx/csrc/offline-tts-kokoro-impl.h`
- 远端：`https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/scripts/kokoro/v1.1-zh/generate_lexicon_zh.py`
- 远端：`https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/scripts/kokoro/v1.1-zh/generate_voices_bin.py`
- 远端：`https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/scripts/kokoro/v1.1-zh/add_meta_data.py`
- 远端：`https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/scripts/kokoro/v1.1-zh/run.sh`
- 本地：`models/paradee_zh_en_v1.2/config.json` L5/L10–182/L183/L188；`scripts/export_paradee_zh_en.py` L5–21/L162–171/L173–174/L206–212/L220–277/L324–327；`scripts/g2p_b1.py` L2–41；`AGENTS.md` L133；`README.md` L8；`reference/research/product-levers.md` L397/L401–443/L445–460；`reference/research/v111-release.md` L12；`.tmp/bench/lever2/mem_breakdown.json` L24–29/L100–113。
