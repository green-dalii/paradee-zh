# demo/ — 浏览器演示（ORT Web / WebAssembly）

把交付的 int8 模型放进访客浏览器里跑：没有服务器、没有 API、不上传任何东西。
**这不是部署方案，是"能听见"的演示**——它故意只做浏览器该做的那一半，边界见下。

## 两条路径，同一个合成函数

| 路径 | 音素从哪来 | 首屏代价 |
|---|---|---|
| 7 句预置句 + 1 句接缝演示（中文 / 英文 / 混读） | `sentences.json` 里 Python 预先算好的音素串 | 0（一直如此） |
| **输入框：任意中英文** | 浏览器里的 JS G2P（`g2p.mjs` / `en_g2p.mjs` + 词表），**首次点「合成」时才 `import()` + fetch** | 0（首屏不请求 `/g2p/`） |

两条路径拿到音素后走**同一个 `synthesise()`**（`demo/app.js`）：同样的切块、激励噪声、接缝处理、
播报和统计。所以预置句、任意文字、重复播放的行为完全一致——同一句话重播仍然**逐字节相同**。

页面顺序就是操作顺序：**输入 → 合成 → 结果（含播放/重播）→ 预置句**。结果卡片在输入正下方，
「▶ 播放」按钮可重播或停止；合成完仍会自动播放一次。

**两条 G2P 链路，按输入语言按需加载**：

| 输入 | 用哪个前端 | 下载（gzip） | 与 Python 的一致性 |
|---|---|---|---|
| 含汉字（含句内英文） | `g2p.mjs`（中文链）+ `en_g2p.mjs`（拉丁段） | 6.43 MB（+混读再 2.6 MB） | 中文**逐字符一致**：16,589 句 100 %、公开集 198/198 |
| 纯英文 | `en_g2p.mjs` | 2.58 MB | **99.51 % 字符一致**（n=300；整句完全相同 80.1 %） |

中文 G2P 是 `scripts/paradee_zh.py` 那条链的逐行 JS 移植（`normalize_text` → `cn2an` →
jieba/POS → tone_sandhi → pypinyin 短语表 → 儿化）。英文 G2P 是 `misaki.en` 的移植：lexicon /
缩写拼读 / 复数过去式 / 数字货币逐行移植，**spaCy 的分词器与词性标注器换成规则版**（没有等价 JS 实现），
这是那 0.5 % 差异的唯一来源；espeak 回退词汇在**构建期**预先算好，所以浏览器里不需要 espeak。
证据与口径：[browser-g2p-port §9](../reference/research/browser-g2p-port.md)。

## 一条命令跑起来

```bash
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python

# 一次：装上 ORT Web 的 JS 产物（只用于取 dist 里的 wasm 文件）
(cd .tmp/bench/browser && npm i onnxruntime-web@1.31.1)

$PY scripts/browser_g2p/build_data.py           # 一次：中文 G2P 的 6 张表（git-ignored，约 35 s）
$PY scripts/browser_g2p/build_en_data.py        # 一次：英文 G2P 的 1 张表（git-ignored，约 5 s）
$PY scripts/build_web_demo.py                   # 生成 out/demo（53 MB on disk）
python3 -m http.server -d out/demo 8000         # 打开 http://localhost:8000/
```

`build_web_demo.py` 会把 `g2p.mjs` / `en_g2p.mjs` 与 **全量**短语表（不是裁剪表）复制到 `out/demo/g2p/`，
并写 `g2p/manifest.json`（逐文件 bytes / sha256 / gzip + 中文/英文两个 bundle 的合计）。数据目录缺失时
**构建直接报错**并提示去跑对应的 `build_*.py`，不会静默少文件。

`file://` 打不开：wasm 需要 HTTP。构建产物在 `out/`（不入库）；入库的只有
`demo/{index.html,app.js,core.mjs}`、`scripts/build_web_demo.py`、`scripts/browser_g2p/*.mjs` 与
`tests/test_demo_g2p.py`、`tests/test_en_g2p.py`。

## 体积口径（唯一）

| 项 | 数值 | 口径 |
|---|---|---|
| **首屏**（index/app/core/sentences/config + onnx + ORT wasm） | **10.87 MB gzip** | 假设服务端 gzip；本机 `http.server` 不压缩 |
| 首屏里模型 + wasm | 7.03 + 3.79 MB gzip | int8 权重基本不可压 |
| **任意文字增量（中文）** | **+6.45 MB gzip**（词典 **6.43 MB** + `g2p.mjs` 21 KB） | 只在首次输入中文时下载 |
| **任意文字增量（英文）** | **+2.59 MB gzip**（`en_g2p.json` **2,575,693 B** + `en_g2p.mjs` **13,114 B** gzip） | 只在首次输入英文时下载 |
| 中文词典数据量 | **20,040,062 B → 6,426,165 B gzip** | = `data/sizes.json` 的 `total_shipped_full` |
| 英文词表数据量 | **9,680,040 B → 2,575,693 B gzip** | = `data/sizes_en.json` |
| 短语表 | `pinyin_phrases.json`，**411,967 条**，全量 | 只发全量表**或**裁剪表，本页发全量 |

页面脚注也写着这几个数。没有第二个口径：`--verify` 的 BUDGET 项会拿 `out/demo/g2p/manifest.json`
分别对 `sizes.json`（中文）与 `sizes_en.json`（英文），容差 1 KB，并断言只存在一套短语表。

## 浏览器里到底跑了什么

| 部分 | 位置 | 说明 |
|---|---|---|
| 图执行 | `ort.wasm.min.js` + `ort-wasm-simd-threaded.wasm`（14.9 MB） | 纯 wasm EP，**56/56 算子齐全**（[browser-deployment §3](../reference/research/browser-deployment.md)） |
| 权重 | `paradee_int8.onnx`（8,462,409 B） | 与 Python 交付**同一个 sha256** |
| token / 激励 / 切块 / 接缝 | `demo/core.mjs` | 逐条镜像 `scripts/paradee_zh.py`；Python 是唯一真源 |
| **中文 G2P** | `out/demo/g2p/g2p.mjs` + 6 张表，**按需加载** | 与 Python 逐字符一致；`PAGE_OPTS = { prenorm: true }` 保证与运行时一样先 `normalize_text` |
| **英文 G2P** | `out/demo/g2p/en_g2p.mjs` + 1 张表，**按需加载** | misaki.en 移植；词表含 lexicon 178,815 条 + 预计算 espeak 回退 135,993 条 |
| 输入闸门（空 / 过长 / 残留 `<EN:…>` 桩） | `demo/core.mjs` 的 `checkInputText` / `checkPhonemes` | 页面与 `--verify` 共用同一份判断；桩是**拒绝**而非乱读 |

**语音选择**：含汉字 → 中文音色（`zf_*`）；纯英文 → 英文音色（`af_*`）。这与运行时
`resolve_voice()` 的语义一致（`zh`/`cs` → 中文音色、`en` → 英文音色），逻辑在 `demo/app.js` 的 `runText()`。

## 音素契约（模型只收自己的字母表）

模型只接受交付词表里的 **171 个符号**。G2P 前端对**任何读不出的符号**都会返回 `❓`（`/`、`^`、
`_`、`` ` ``、`{}`、`©`、`★`、全角货币符号……），而 `❓` 不在词表里——2026-12-02 之前页面
直接把它交给图，于是抛 `phonemes ❓ are not in the vocabulary`。这类符号是**开放集合**，所以修复
放在唯一边界上，而不是逐符号补：

| 策略 | 谁在用 | 行为 |
|---|---|---|
| **strict** | Python 运行时（默认） | 抛 `OOVError`，报出具体字符；静默丢词是缺陷 |
| **tolerant** | `PARADEE_ZH_TOLERANT=1` **和本页** | 删掉"去掉它就不再有坏音素"的**输入字符**、重跑 G2P、记录并提示（`demo/core.mjs::repairPhonemes`） |

页面把丢弃的字符显示在状态行与"跳过的符号"一行（`window.__demo.last.dropped` 里也有），**绝不静默**。
判 offender 必须在**上下文**里判：`￥` 单独读不出（货币规则要后面的数字），但在「价格 ￥99」里已经
改写成「99元」——单独探测会把 `￥`/`€` 删掉，等于删两个词。`--verify` 的 p6 就钉这两件事。

**激励噪声**：Python 用 numpy PCG64，JS 用 mulberry32 + Box–Muller。**分布相同、字节不同** ⇒
同一次页面会话里重复播放**逐字节相同**，但与 Python 的输出**不完全一样**（两者的 UTMOS 差异在噪声地板内）。

## 验证（不是"目测"）

```bash
$PY scripts/build_web_demo.py --verify
tests/test_demo_g2p.py                        # 同一命令的快速 wrapper（node 缺失时 skip）
tests/test_en_g2p.py                          # 英文一致性门 + 词表体积自检
```

Node 端 5 项确定性断言，逐项 PASS/FAIL（2026-12-01 实测）：

```
INFO g2p_load 931 ms, rss 439 MB, dict gzip 6 files
PASS p1 PARITY han 5/5 char-exact; latin 3 rows mean char-accuracy 1.0000 (gate 0.99); english stubs 0
PASS p2 EN-READ english_read 4/4 (stubs 4); empty=empty; phonemes>1200=too_long; text>1000=too_long
PASS p3 PARITY fixed_case char-exact vs Python [normalize_text(text, 'zh') -> cn2an.transform(text, 'an2cn') -> misaki.zh.ZHG2P(version='1.1')]
PASS p4 BUDGET zh_gzip 6426165 B vs sizes ... (delta 0 B); en_gzip 2575693 B vs sizes_en ... (delta 0 B); 6 zh files + en_g2p.json on disk and in manifest, one phrase table 411967 entries, pruned absent
PASS p5 CHUNK legacy 9 chunk checks, 0 failures
PASS p6 CONTRACT 10 symbol-laden inputs: oov 0, stubs 0, empty 0, repaired 7 ...; over_drop 0 (￥/€ readable in context must be kept)
INFO g2p_ms total 21 ms for 8 presets (2.6 ms/sentence)
VERIFY PASS
```

- p1：5 条纯中文句与 `sentences.json` 里真实的 Python 音素串**逐字符相同**；3 条英文/混读句与 Python
  音素串的**字符精度 1.0000**（三句当前都恰好完全相同）。`ps_stub` 只剩历史字段，页面不再产生桩。
- p2：英文/混读输入必须**读出音素**（`checkPhonemes` 通过、无 `<EN:` 桩）；空与超长仍然拒绝。
- p3 的固定句是 `订单金额是 12,500 元，2026-08-14 前付清。`；Python 参照严格走 AGENTS #12 的两步
  （`normalize_text` → `cn2an.transform` → `ZHG2P`），并与 `ParadeeZhEn.phonemize` 交叉断言。
- p4：两个 bundle 的体积都对齐 `sizes.json` / `sizes_en.json`，且只有一套短语表。
- p5 是原有的 9 条 chunk 断言（`durations` 逐元素相同 + `sum(durations)*600 == len(wave)`），不许回归。
- p6 是音素契约：10 条符号密集输入，修复后**没有一个字符落在词表外**、没有 `<EN:` 桩、没有空串；
  同时钉住**不许过度丢弃**（`￥`/`€` 在上下文里可读，必须保留）。

## 实测（2026-12-01；浏览器数字沿用当日 Chrome/Tabbit 会话，英文相关为 Node + 本机 HTTP）

| 指标 | 实测 |
|---|---|
| 首屏：模型加载 | **594–852 ms** |
| 首屏：新增请求 | **0**（`/g2p/` 无请求）；`en_g2p.mjs`（43 KB 源码 / 13 KB gzip）只在输入英文时下载 |
| 中文词表首次加载（7 个文件 = 20.0 MB 未压缩 / 6.43 MB gzip） | **4,431 ms** 冷启动；HTTP 缓存命中 **1,091 ms** |
| 英文词表加载（9.68 MB 未压缩 / 2.58 MB gzip） | Node + 本机 HTTP：**173 ms**（fetch + JSON.parse）；浏览器量级相同 |
| G2P 耗时 | 中文固定数字/货币/日期句 **3 ms**；英文/混读 **0.3–1 ms/句**（Node 侧） |
| 浏览器 JS 堆（中文词典加载后） | **约 154 MB**（Node 侧 RSS 约 439–450 MB 含 Node 基线） |
| 合成（中文 80 音素，5.97 s 音频） | 预热后 **367–387 ms**；首次冷启动 6,611 ms |
| 预置句回归 | 中文句 4.35 s 音频 / **266 ms**；英文句 5.30 s / **335 ms**（都不需要词表） |
| 重复播放 | 同一句两次 `waveHash` 相同，逐字节一致；刷新页面后仍相同 |
| **真实浏览器 e2e**（headless Chrome 158 + CDP，2026-12-02） | 报告句一次成功：**508,200 样本（≈21.2 s）**、丢 `/` 1 个、中文音色；纯英文句 127,200 样本、英文音色、0 丢弃；「价格 ￥99 与 €20；符号 ^_`{}[] 结束。」丢 7 个符号、`￥`/`€` 保留 |
| 实时率 | 首句（含 ORT wasm 首次编译/预热）仍是 **约 1.6×** 实时；预热后快一个数量级 |

## 已知限制

1. **首句慢**：wasm 单线程 + 首次编译，短句约 **1.6×** 实时（原生 CPU 是 35×）；预热后快得多。
   要再快得上 WebGPU（图会切成 27 个 CPU 岛，见 [browser-deployment §4](../reference/research/browser-deployment.md)）。
2. **英文是近似**：分词 + 词性用规则近似 spaCy（99.5 % 字符一致，n=300）。残留差异集中在**同形异读词**
   与**弱读虚词**；表外新生词按字母拼读并记进 `window.__demo.last.enMiss`（本测集为 0）。
   要逐字符一致请用 Python 运行时 `scripts/paradee_zh.py`。
3. **读不出的符号会被跳过**（不是读错）：状态行与「跳过的符号」会列出它们（`/`、`^`、`©`…）；
   这是有意的——模型词表之外的符号没有任何音素，硬塞进去只会让整句失败。
4. **中文词典内存**：6 张表在 JS 堆里约 154 MB（Node 侧 RSS 450 MB 量级）。产品化要换 typed-array trie，
   本演示没做。
