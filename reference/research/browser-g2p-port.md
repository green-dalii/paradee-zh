# 浏览器端中文 G2P：能不能和 Python 逐字符一样，代价多少（2026-12-01）

> 单一职责：回答「**把中文 G2P 搬进浏览器，能不能做到与 Python 逐字符相同、体积多大、要多少人天**」。
> 不重复渲染/部署（[browser-deployment](browser-deployment.md)）、不重复前端调研（[tts-frontend-survey](tts-frontend-survey.md)）。
> 交付物：`scripts/browser_g2p/`（原型 + 数据导出 + 一致性门）、本文。
> 逐字符同一性与消融数字由 `.tmp/bench/browser_g2p/parity.py` 一条命令跑出（16,589 句，需要未入库的
> 训练语料）；**体积数字由 `scripts/browser_g2p/build_data.py` 产出的 `data/sizes.json` 得到**（可复跑）；
> 公开可复跑的一致性门是 `scripts/browser_g2p/check_parity.py`（198 句，见 §7）。

---

## 0. 结论

| 问题 | 答案 |
|---|---|
| 纯 JS 能做到逐字符一致吗 | **能，实测 16,589/16,589 = 100.00%**（zh 12,000 + cs 4,000 + 金句 26 + 电池 31 + 语料外 532） |
| 代价是什么 | **数据体积，不是算法难度**：全量短语表 **6.43 MB gzip / 4.71 MB brotli**；裁到语料子集 **3.38 / 2.66 MB** |
| 不做 jieba 行不行 | **不行。** 去掉分词（pypinyin 最长匹配 + 无词性）只有 **12.10%**；保留分词但没有词性 **92.45%** |
| 「只做汉字+标点」能省体积吗 | **不能**，体积一点不省（cn2an 是纯代码零数据），却让 **31.1%** 的句子读错 |
| 值得做吗 | 要**自由输入中文** → 值得（方案 A，发全量表）。只要**固定话术** → 维持预音素化（0 人天 0 字节）。混读英文要 100% → 只能服务端 |
| 工作量 | 中文链路本体 **3–5 人日**（本原型已跑通）；含英文/B1/内存/打包合计 **13–22 人日**（估算） |

**一句话**：**同算法 + 同词表 ⇒ 一致是构造性质**，不是"对齐"出来的。任何换掉 jieba/pypinyin
词表的方案（含 `jieba-wasm`、`pinyin-pro`、`Intl.Segmenter`）都拿不到这个数——这就是选型边界。

> **2026-12-01 晚补充（决策 #22）**：用户拍板把「任意文字输入」做进演示。落地后 `demo/` 走
> `createG2PBrowser()` 懒加载（首屏零 `/g2p/` 请求，首次点击才拉 6.43 MB gzip）；预置句路径不变；
> 英文段检测到 `<EN:…>` 桩即拒绝。`scripts/build_web_demo.py --verify` 的 p1/p3/p4 三项把
> "7/7 预置句逐字符 + 固定用例与 Python 全等 + 体积 == sizes.json" 固化成门。

## 1. 这推翻了 2026-11-16 的旧结论（并解释了为什么）

[browser-deployment](browser-deployment.md) §7 当时记的是"纯 JS 复刻 15–25 人日，**到不了 100%**"，
依据是外部最好样本 `@uzen/kokoro-js` 的 **164 句 143 一致 = 87.2%**。本次实测：

| 项 | 旧结论 | 本次实测 | 判定 |
|---|---|---|---|
| 能否逐字符 100% | 到不了（87.2% 外部样本） | **中文路径 16,589/16,589 = 100%** | **推翻** |
| 87.2% 那个量级可信吗 | 归因"分词 + 缺 POS + 长尾归一化" | 我们复现出同一量级：有分词无 POS **92.45%**、无分词 **12.10%** | 归因正确 |
| 行为等价的数据量 | 三张表 gzip **≈5.9 MB** | **6.43 MB**；差的 0.5 MB 是旧估漏算的 POS HMM（0.78）与字级 HMM（0.26） | 修正（旧估低 9 %） |
| 工作量 | 15–25 人日 | 中文链路本体 **3–5 人日**；总量 13–22 人日 | 总量近似，**精度风险归零** |

**差别在方法**：旧估假设"用现成 JS 词表近似"（换实现、换词表 ⇒ 必然长尾差异）；本次是
**照抄算法 + 照抄数据**——pypinyin 的最大正向匹配、jieba 0.42.1 的 DAG+HMM 与 POS、`tone_sandhi`
的规则、`_merge_erhua`、`ZH_MAP` 逐行移植，数据从部署运行时同一份 site-packages 导出。

## 2. 逐字符同一性（分桶）

参照物 = `ParadeeZhEn.phonemize` 的中文路径（= 部署运行时）。英文段两侧都用同一占位符，比的是中文链路。

| 桶 | 句数 | exact match |
|---|---|---|
| zh 语料全量 | 12,000 | 12,000（**100.00%**） |
| cs 混读全量 | 4,000 | 4,000（**100.00%**） |
| 金句中的中文句 | 26 | 26（**100.00%**） |
| 输入电池 31 条 | 31 | 31（**100.00%**） |
| **四项必测合计** | **16,057** | **16,057（100.00%）** |
| 语料外诊断集（本仓中文文档抽 532 句） | 532 | 532（**100.00%**） |
| **总计** | **16,589** | **16,589（100.00%）** |

- mismatch 分类计数 **= 0**（分类器按「数字/cn2an → 分词 → 变调 → 儿化 → 短语表 → 其他」归因）。
- **独立复核（不同任务、不同作者）**：公开评测集 `release/benchmarks/eval_set.jsonl` 里
  **198 句**"中文且不含拉丁"的行（该集在本移植完成**之后**撰写、从未用于调参）→ **198/198 一致**。
  这是"通过"而不是"拟合"的证据。命令见 §7。
- 加不加运行时的 `normalize_text` 预处理层：**加** 则三项全 100%；**不加** 时电池只有 13/31、
  金句 18/26 ⇒ 这一层不是可选项（它改写了 31.0% 的语料句子）。

## 3. 组件消融（给每件依赖定价）

口径 16,057 句；"错句数" = 拿掉该件后由一致变为不一致的句子数。

| 臂 | exact match | 率 | 错句数 |
|---|---|---|---|
| 完整链路 | 16,057/16,057 | 100.00% | 0 |
| (a) 去 jieba（最长匹配 + POS 固定 `n`） | 1,943 | 12.10% | **14,114** |
| (a') 保留分词、去词性 | 14,844 | 92.45% | 1,213 |
| (a'') 单字退化 | 7 | 0.04% | 16,050 |
| (b) 短语表换 C2 裁剪表 | 16,057 | 100.00% | 0（语料内）／语料外 24/532 |
| (c) 关声调变调 | 6,296 | 39.21% | 9,761 |
| (d) 关 cn2an | 11,068 | 68.93% | 4,989 |
| 关儿化 | 15,994 | 99.61% | 63 |

读法：**分词最值钱**（三声变调、一/不、轻声、儿化全部按"词"为单位生效），其次是变调、cn2an、词性；
短语表在语料内免费，在语料外才付 0.117% 音素字符的账；儿化最便宜。

## 4. 体积与性能

| 可下发的一档 | minify | gzip | brotli |
|---|---|---|---|
| 全量短语表（20.04 MB） | 20.04 MB | **6.43 MB** | **4.71 MB** |
| 裁剪短语表（11.83 MB） | 11.83 MB | **3.38 MB** | **2.66 MB** |

> 口径：一个浏览器构建只发**其中一档**（全量表与裁剪表二选一），所以"合计"不能把两份短语表相加
> （初版 `sizes.json` 就是这么算的，虚高 0.17 MB；2026-12-01 已改为 `total_shipped_full`）。
> gzip 用 Python `gzip.compress(…, 9)`，brotli 用 Node `zlib.brotliCompressSync` quality 11；
> 换工具会差 1–3 %。

对照（同一压缩口径）：交付 int8 模型 8,462,409 B，gzip ≈7.01 MB、brotli ≈7.03 MB；
全量 G2P 数据 = **gzip 6.43 / 7.01 = 0.92 倍**、**brotli 4.71 / 7.03 = 0.67 倍**。

Node 侧（M 系列 mac，未优化）：首次加载 **991 ms**（裁剪表 476 ms）；每句 G2P **p50 0.244 ms /
p95 0.903 ms**（Python 侧同进程 1.58 ms/句 ⇒ JS 快约 4.7–8.6 倍，因把「短语 → 音节码」预编码成查表）。
**内存是短板**：载入 404 MB、跑完 625 MB（裁剪表 295/462 MB），因为 412k 条短语是 JS `Map` 树。
生产化要换 typed-array 静态双数组 trie（未做，§6）。

## 5. 三种方案与推荐

| | **A. JS 移植（本原型）** | B. Pyodide 跑真 Python | C. 维持预音素化 |
|---|---|---|---|
| 中文一致率 | **100.00%（实测）** | 100%（构造即一致，未实测） | 100% |
| 混读英文 | **做不到 100%**（spaCy 无 JS 等价物） | 也做不到（Pyodide 装不了 spaCy） | 100% |
| 下载量 | **6.43 MB gzip / 4.71 brotli（全表）**；3.38 / 2.66（裁剪） | +8–14 MB（估算，外部引用） | 0 |
| 首次加载 | 0.99 s / 0.48 s | 1.8 s 冷 / 0.6 s 缓存（外部引用） | 0 |
| 内存 | 404–625 MB（需改造） | 估算 60–120 MB（未测） | 0 |
| 人天（估算） | **13–22** | 3–5 | 0 |
| 维护 | 双份实现 | 单份代码（唯一结构优势） | 无 |

**推荐**

1. **要浏览器端自由输入中文 → 做 A，发全量表**（6.43 MB gzip / 4.71 brotli；同口径下 brotli 是
   模型传输量的 0.67 倍、gzip 是 0.92 倍）。预算紧可发裁剪表（3.38 / 2.66 MB），但那是**静默错读**（语料外 0.117 % 音素字符），
   必须显式记录。
2. **只要固定话术 / 可控文本 → 维持 C。** 现在的浏览器演示就是这一档。
3. **混读英文也要 100% → 服务端 G2P**（+2–3 人日、一次 RTT）。浏览器端 A/B 都到不了。
4. **不首发 Pyodide**：它买的是"单份代码"，代价 +8–14 MB 与秒级冷启；而中文一致性 A 已解决。

## 6. 原型 → 产品还差什么（估算 13–22 人日）

| 子项 | 人日 | 说明 |
|---|---|---|
| 中文链路本体 | 3–5 | 本次原型已跑通（`g2p.mjs` 1,328 行 + `build_data.py` + 对照台架） |
| 英文 G2P（misaki.en 等价） | 2–4 | 要替 spaCy POS；+1.43 MB gzip；**不可能逐字一致** |
| B1 / 读音修订层 | 2–3 | 默认关；一旦打开必须两边同源 |
| 内存/体积工程 | 2–3 | 短语 trie → 静态双数组 / 按需分片，目标 <100 MB（未实测） |
| 打包 / Worker / 缓存 / 真机 | 3–5 | 沿用 [browser-deployment](browser-deployment.md) §8 |
| 双份维护门禁 | 1–2 | `g2p_consistency` 扩成 Python vs JS 两条路径（本仓已有 `check_parity.py` 的雏形） |

**已知不精确（写死在这里，不藏）**：Python `\d` 是 Unicode 十进制数字而 JS `\d` 是 ASCII（本语料
未触发，改法 `[\p{Nd}]`）；astral 汉字在"儿化 not_erhua"等边缘路径上可能有 1 个字符偏差；
JS `Math.log` 与 libm 末位差异理论上能翻转概率平局（16,589 句实测无差异）。

## 7. 复现

```bash
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python

# 公开可复跑的一致性门（198 句，中文、无拉丁）
$PY scripts/browser_g2p/build_data.py         # 导出 data/（≈35 s，不入库）
$PY scripts/browser_g2p/check_parity.py       # rows=198 exact_match=198 mismatch=0 → PARITY PASS

# 全量 16,589 句（需要未入库的训练语料）
$PY .tmp/bench/browser_g2p/parity.py          # ≈2 min，写 parity.json / diff_cases.jsonl
```

## 8. 文件

| 路径 | 是什么 |
|---|---|
| `scripts/browser_g2p/g2p.mjs` | 原型本体：cn2an / 标点映射 / jieba(posseg+finalseg) / tone_sandhi / pypinyin / 儿化 / ZH_MAP / `normalize_text`；CLI 带消融开关 |
| `scripts/browser_g2p/build_data.py` | 从**部署运行时同一份**包导出 7 个 JSON + 体积统计 |
| `scripts/browser_g2p/check_parity.py` | 一致性门：Python vs JS，逐字符，exit 0/1 |
| `scripts/browser_g2p/README.md` | 用法、数据体积、已知缺口、数据许可 |
| `.tmp/bench/browser_g2p/` | 全量台架（`parity.py`、`parity.json`、`diff_cases.jsonl`、REPORT 原文） |

---

## 9. 英文链路（2026-12-01 追加）：不是逐字符，但可测、可门禁

**结论**：`scripts/browser_g2p/en_g2p.mjs` 把 `misaki.en` 的英文前端移植到纯 JS。它**不是逐字符**
——spaCy 的分词器与词性标注器是神经网络件，没有等价 JS 实现——但差异可测量、可门禁：

| 口径（n=300 → 465 行） | 整句完全相同 | 字符精度 |
|---|---|---|
| 全部 | **86.24 %** | **99.6569 %** |
| 纯英文行（en 语料 312 行） | 80.13 % | 99.5077 % |
| 中英混读行（cs 语料 153 行） | 98.69 % | 99.9613 % |
| 表外词被静默丢弃 | **0**（`misses=0`） | — |
| 音素字符不在交付词表 | **0**（195 行 / 17,766 字符；另测 600 行 / 58,458 字符也是 0） | AGENTS #2 的硬约束 |

demo 的 `--verify` 还直接拿三条预置英文/混读句（Python 预先算好的音素）比对：**字符精度 1.0000**。

### 9.1 为什么不用 espeak-ng wasm（更省事的那条路）

浏览器里跑 espeak 只需要一个 wasm 包，但它解决不了问题：

* **音素不一样**：`PARADEE_ZH_EN_BACKEND=espeak` 与 Python 默认（lexicon + spaCy）在 100 句上
  **逐句相同 0/100、Levenshtein 字符精度 92.24 %** —— 改的是英文读音本身（`during` 多一个 ɹ、
  `has` 读 həz、`officers` 元音不同、`before` 重音位置错）。模型的英文音素是照 lexicon 路径训的。
* **许可证**：espeak-ng 是 **GPL-3.0**，发布件的一贯口径是"用户自己 pip 装、我们不打包"
  （[docs/zh-CN/deployment.md §许可](../../docs/zh-CN/deployment.md)）。往 demo 里塞 GPL wasm 会推翻这条口径。

对照：我们的 JS 移植在英文行上是 **99.51 %**（vs espeak-only 92.24 %），所以"移植 lexicon + 规则分词/词性"
比"整个换 espeak"更接近 Python，也避开许可证问题。

### 9.2 三层做法

1. **词表**：misaki 的 `us_gold` + `us_silver`（**不预展开** `grow_dictionary`，移植端加载时重建）→ 178,815 条。
2. **OOV**：把 lexicon 覆盖不到的词（`/usr/share/dict/words` 237k + 语料 + 文档 + 评测集）在**构建期**
   过一遍 `EspeakFallback`，结果写成表 → 135,993 条。浏览器里没有 espeak，但这批词的音素与 Python 一致。
3. **算法**：`Lexicon`（special case / `-s -ed -ing` / `get_NNP` 缩写拼读 / 货币 / `apply_stress`）、
   `merge_tokens` / `retokenize` / `resolve_tokens` / `ɾ→T` / `ʔ→t`、`num2words`（cardinal/ordinal/year/float）
   逐行移植；只有分词器与词性标注器换成规则版（唯一近似处）。

体积：`en_g2p.json` **9,680,040 B → 2,575,693 B gzip**（26.6 %）；只在文本含拉丁字母时下载，
纯中文不下载。页面首屏不变（10.87 MB gzip）。

### 9.3 已知不精确（写死，不藏）

* **规则分词器 vs spaCy**：contractions / initials（`U.S.`）/ ordinal（`17th`）/ 数字所有格（`1996's`）/
  `hit.311` / 连字符 / 引号方向都已覆盖；仍有稀有形态差异（`C++`、`AT&T` 之类被拆开后再合并，
  多数在下游 `merge_tokens` 里复原）。
* **规则词性 vs spaCy**：残留差异集中在**同形异读词**（`close` / `consist` / `record`）与**弱读虚词**
  （`that` 作 DT/IN、`the` 后接元音）。99.5 % 里那 0.5 % 主要来自这里。
* **spaCy 的 markdown-link 注释**（方括号词后面跟圆括号数值，如 词 + `(0.5)`，用来标重音/音素）被接受但忽略；输入里几乎不会出现。
* **表外生词**按字母拼读，并记进 `engine.stats.miss`（页面 `console.warn` + `window.__demo.last.enMiss`）；
  本测集 `misses=0`。
* **Unicode**：`unicodedata.normalize('NFKC')` 与 Unicode 数字未完整移植（ASCII 文本不受影响）。

### 9.4 复现

```bash
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python

$PY scripts/browser_g2p/build_en_data.py             # ≈5 s；写 data/en_g2p.json + sizes_en.json
$PY scripts/browser_g2p/check_en_parity.py --n 300   # 公开门：字符精度 ≥99.5 % 且整句 ≥80 %
$PY scripts/build_web_demo.py --verify               # 页面路径：p1/p2 现在覆盖英文与混读
tests/test_en_g2p.py                                 # 同一门 + 词表体积自检
```

台架：`.tmp/bench/en_g2p/`（`probe_tagger.py` 量词性近似代价、`backend_lev.py` 量 espeak-only 对照、
`probe_tok.py` 量分词器 vs spaCy）。

---

## 10. 音素契约（2026-12-02）：前端可能产出模型读不出的符号

**现象**：e2e 输入「…ONNX Runtime Web / WebAssembly…」点合成 → 页面抛
`phonemes ❓ are not in the vocabulary`。根因不是某一条规则：中文前端对**任何读不出的符号**
都返回 `❓`（`/`、`^`、`_`、`` ` ``、`{}`、`©`、`★`、全角货币符号……），而 `❓` 不在交付词表（171 符号）里。

**契约（一条，代替逐符号补丁）**：模型只接受交付词表里的符号；G2P 是生产者，边界必须保证
`ps ⊆ vocab`。两种策略，与运行时现状一致：

| 策略 | 谁在用 | 行为 |
|---|---|---|
| **strict** | Python 运行时（默认） | 抛 `OOVError`，报出具体字符（静默丢词是缺陷） |
| **tolerant** | `PARADEE_ZH_TOLERANT=1` **与浏览器演示** | 删掉"去掉它就不再有坏音素"的**输入字符**、重跑 G2P、记录 `last_dropped` 并 warn |

浏览器端 `demo/core.mjs::repairPhonemes` 是同一算法的移植，页面与 `--verify` 共用一份实现；
丢弃的字符显示在状态行与「跳过的符号」一行（`window.__demo.last.dropped`），**绝不静默**。

**一个反例教训（别再写单独探测）**：第一版把每个字符**单独**喂 G2P 看它是否产出 `❓`。
`￥` 单独喂必然读不出（货币规则要后面的数字），于是在「价格 ￥99 与 €20；符号 ^_」里把 `￥`、`€`
一起删了——等于删掉两个词。改成**在上下文里判**：只有"去掉它之后坏音素变少"的字符才算 offender。
结果同句只丢 `^` `_`，`￥`/`€` 保留（读作 99 元 / 20 欧元）。

**实测**（2026-12-02，headless Chrome 158 + CDP，本机）：

| 输入 | 结果 |
|---|---|
| e2e 报告句（模型在你的浏览器里跑…） | 一次成功：**508,200 样本（≈21.2 s）**，丢 `/` 1 个，中文音色 |
| 纯英文句 | 127,200 样本，英文音色，0 丢弃 |
| 价格 ￥99 与 €20；符号 ^_`{}[] 结束。 | 丢 7 个（`^ _ ` { } [ ]`），`￥`/`€` 保留 |
| 10 条符号电池（`--verify` p6） | oov **0**、桩 **0**、空 **0**；7 条触发修复；over-drop **0** |

同时修掉一个**过度丢弃**的隐患（tolerant 模式在 Python 侧同样存在）：探针必须在上下文里判，
否则会把"仅单独不可读、但在句子里已被 normalize 改写"的符号删掉。

**复现**：

```bash
# headless Chrome + CDP（脚本头有启动命令）
node .tmp/bench/en_g2p/e2e_cdp.mjs 9333 "<text>" <tag>
$PY scripts/build_web_demo.py --verify        # p6 CONTRACT
tests/test_phoneme_contract.py                # Python 侧同一契约 + over-drop 回归
```
