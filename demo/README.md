# demo/ — 浏览器演示（ORT Web / WebAssembly）

把交付的 int8 模型放进访客浏览器里跑：没有服务器、没有 API、不上传任何东西。
**这不是部署方案，是"能听见"的演示**——它故意只做浏览器该做的那一半，边界见下。

## 两条路径，同一个合成函数

| 路径 | 音素从哪来 | 首屏代价 |
|---|---|---|
| 7 句预置句 + 1 句接缝演示（中文 / 英文 / 混读） | `sentences.json` 里 Python 预先算好的音素串 | 0（一直如此） |
| **输入框：任意中文文字** | 浏览器里的 JS G2P（`scripts/browser_g2p/g2p.mjs` + 6 张数据表），**首次点「合成」时才 `import()` + fetch** | 0（首屏不请求 `/g2p/`） |

两条路径拿到音素后走**同一个 `synthesise()`**（`demo/app.js`）：同样的切块、激励噪声、接缝处理、
播报和统计。所以预置句、任意文字、重复播放的行为完全一致——同一句话重播仍然**逐字节相同**。

中文 G2P 是 `scripts/paradee_zh.py` 那条链的逐行 JS 移植（`normalize_text` → `cn2an` →
jieba/POS → tone_sandhi → pypinyin 短语表 → 儿化），与 Python **逐字符一致**的证据在
[browser-g2p-port](../reference/research/browser-g2p-port.md)：16,589 句 100 %、公开集 198/198。

## 一条命令跑起来

```bash
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python

# 一次：装上 ORT Web 的 JS 产物（只用于取 dist 里的 wasm 文件）
(cd .tmp/bench/browser && npm i onnxruntime-web@1.31.1)

$PY scripts/browser_g2p/build_data.py       # 一次：生成中文 G2P 的 6 张表（git-ignored，约 35 s）
$PY scripts/build_web_demo.py               # 生成 out/demo（43.5 MB on disk）
python3 -m http.server -d out/demo 8000     # 打开 http://localhost:8000/
```

`build_web_demo.py` 会把 `g2p.mjs` 与 **全量**短语表（不是裁剪表）复制到 `out/demo/g2p/`，
并写 `g2p/manifest.json`（逐文件 bytes / sha256 / gzip + 合计）。数据目录缺失时**构建直接报错**
并提示去跑 `build_data.py`，不会静默少文件。

`file://` 打不开：wasm 需要 HTTP。构建产物在 `out/`（不入库）；入库的只有
`demo/{index.html,app.js,core.mjs}`、`scripts/build_web_demo.py` 与 `tests/test_demo_g2p.py`。

## 体积口径（唯一）

| 项 | 数值 | 口径 |
|---|---|---|
| **首屏**（index/app/core/sentences/config + onnx + ORT wasm） | **10.86 MB gzip** | 假设服务端 gzip；本机 `http.server` 不压缩 |
| 首屏里模型 + wasm | 7.03 + 3.79 MB gzip | int8 权重基本不可压 |
| **任意文字功能的增量** | **+6.45 MB gzip**（词典 **6.43 MB** + `g2p.mjs` 19 KB） | 只在首次输入时下载 |
| 增量词典的数据量 | **20,040,062 B → 6,426,165 B gzip** | = `scripts/browser_g2p/data/sizes.json` 的 `total_shipped_full` |
| 短语表 | `pinyin_phrases.json`，**411,967 条**，全量 | 只发全量表**或**裁剪表，本页发全量 |

页面脚注也写着这个数：首屏 gzip 约 10.86 MB、任意文字 **+6.45 MB**。没有第二个口径：
`--verify` 的 BUDGET 项会拿 `out/demo/g2p/manifest.json` 的 gzip 合计去对 `sizes.json`，
容差 1 KB，并断言只存在一套短语表。

## 浏览器里到底跑了什么

| 部分 | 位置 | 说明 |
|---|---|---|
| 图执行 | `ort.wasm.min.js` + `ort-wasm-simd-threaded.wasm`（14.9 MB） | 纯 wasm EP，**56/56 算子齐全**（[browser-deployment §3](../reference/research/browser-deployment.md)） |
| 权重 | `paradee_int8.onnx`（8,462,409 B） | 与 Python 交付**同一个 sha256** |
| token / 激励 / 切块 / 接缝 | `demo/core.mjs` | 逐条镜像 `scripts/paradee_zh.py`；Python 是唯一真源 |
| **中文 G2P** | `out/demo/g2p/`（`g2p.mjs` + 6 张表），**按需加载** | 与 Python 逐字符一致；算法语义未改，只是数据加载器改成可注入（Node 用 fs、浏览器用 fetch） |
| 输入闸门（空 / 英文段 / 过长） | `demo/core.mjs` 的 `checkInputText` / `checkPhonemes` | 页面与 `--verify` 共用同一份判断，英文段**拒绝合成**而不是读出乱码 |

**英文段不支持（设计边界，不是 bug）**：JS G2P 把拉丁字母段替换成 `<EN:…>` 桩。页面一旦在音素串里
看到这个桩，就**明确报错并拒绝合成**（文案：浏览器端暂不支持英文，请改用 Python 运行时
`scripts/paradee_zh.py`）。没有"静默合成乱读"这条路径。预置的英文/混读句不受影响：它们的音素
是 Python 预先算好、已经带英文音素的。

**激励噪声**：Python 用 numpy PCG64，JS 用 mulberry32 + Box–Muller。**分布相同、字节不同** ⇒
同一次页面会话里重复播放**逐字节相同**，但与 Python 的输出**不完全一样**（两者的 UTMOS 差异在噪声地板内）。

## 验证（不是"目测"）

```bash
$PY scripts/build_web_demo.py --verify
tests/test_demo_g2p.py                        # 同一命令的快速 wrapper（node 缺失时 skip）
```

Node 端 5 项确定性断言，逐项 PASS/FAIL（2026-12-01 实测）：

```
INFO g2p_load 1035 ms, rss 450 MB, dict gzip 6 files
PASS p1 PARITY preset_g2p 7/7 non-seam + 1/1 seam char-exact vs Python (stub-en reference for the 3 Latin rows); 5/5 Han-only also == real sentences.json ps
PASS p2 STUB english_refusal 3/3; empty=empty; phonemes>1200=too_long; text>1000=too_long
PASS p3 PARITY fixed_case char-exact vs Python [normalize_text(text, 'zh') -> cn2an.transform(text, 'an2cn') -> misaki.zh.ZHG2P(version='1.1')]
PASS p4 BUDGET manifest_gzip 6426165 B vs sizes.total_shipped_full 6426165 B (delta 0 B, tolerance 1024 B); 6 files on disk and in manifest, one phrase table 411967 entries, pruned absent
PASS p5 CHUNK legacy 9 chunk checks, 0 failures
INFO g2p_ms total 32 ms for 8 presets (4.0 ms/sentence)
VERIFY PASS
```

- p1 的 3 条英文/混读句用 **stub-en 参照**（Python 侧同一个 `<EN:…>` 合约），因为浏览器不实现
  misaki.en；纯中文的 5 条同时与 `sentences.json` 里真实的 Python 音素串逐字符相同。
- p3 的固定句是 `订单金额是 12,500 元，2026-08-14 前付清。`；Python 参照严格走 AGENTS #12 的两步
  （`normalize_text` → `cn2an.transform` → `ZHG2P`），并与 `ParadeeZhEn.phonemize` 交叉断言。
- p5 是原有的 9 条 chunk 断言（`durations` 逐元素相同 + `sum(durations)*600 == len(wave)`），不许回归。

## 实测（2026-12-01，本机 Chrome/Tabbit，1 wasm 线程，localhost）

| 指标 | 实测 |
|---|---|
| 首屏：模型加载 | **594–852 ms**（接入前同一会话 **852 ms**；差异在噪声内） |
| 首屏：新增请求 | **0**（`/g2p/` 无请求）；页面代码 gzip +**3.7 KB** |
| 词典首次加载（7 个文件 = 19.6 MB 未压缩 / 6.43 MB gzip） | **4,431 ms** 冷启动；同一浏览器再次访问（HTTP 缓存命中）**1,091 ms**（fetch + JSON.parse + 前缀树构建） |
| G2P 耗时 | 固定数字/货币/日期句 **3 ms**（首次冷启动含 JIT 为 19 ms）；短句 **0–1 ms**（p50 ≈ 1 ms） |
| 浏览器 JS 堆（词典加载后） | **约 154 MB**（`performance.memory.usedJSHeapSize`；Node 侧 RSS 约 450 MB 含 Node 基线） |
| 合成（中文 80 音素，5.97 s 音频） | 预热后 **367–387 ms**；首次冷启动 6,611 ms（当时机器 load ≈ 5，另一任务在跑） |
| 预置句回归 | 中文句 4.35 s 音频 / **266 ms**；英文句 5.30 s / **335 ms**（都不需要词典） |
| 错误分类 | 英文 `kind=english`、空输入 `kind=empty`、超长 `kind=too_long`（音素 1799 > 1200） |
| 重复播放 | 同一句两次 `waveHash` 相同（118440427），逐字节一致；刷新页面后仍相同 |
| 实时率 | 首句（含 ORT wasm 首次编译/预热）仍是 **约 1.6×** 实时；预热后同会话快一个数量级（4.35 s 音频 266 ms） |

## 已知限制

1. **首句慢**：wasm 单线程 + 首次编译，短句约 **1.6×** 实时（原生 CPU 是 35×）；预热后快得多。
   要再快得上 WebGPU（图会切成 27 个 CPU 岛，见 [browser-deployment §4](../reference/research/browser-deployment.md)）。
2. **英文段不支持**：见上；混读/英文请用 Python 运行时。
3. **词典内存**：6 张表在 JS 堆里约 154 MB（Node 侧 RSS 450 MB 量级）。产品化要换 typed-array trie，
   本演示没做。
4. **首次输入多等 4.4 s**（冷启动：6.43 MB gzip 词典 + 解析 + 建树；浏览器 HTTP 缓存命中约 1.1 s）；之后同一会话 0 ms。
5. **噪声流与 Python 不同**（见上）。
6. 演示页不参与 `verify_artifact.sh` 的 6 门，也不在 `release/` 包内。
