# demo/ — 浏览器演示（ORT Web / WebAssembly）

把交付的 int8 模型放进访客浏览器里跑：没有服务器、没有 API、不上传任何东西。
**这不是部署方案，是"能听见"的演示**——它故意只做一半，原因见下。

## 一条命令跑起来

```bash
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python

# 一次：装上 ORT Web 的 JS 产物（只用于取 dist 里的 wasm 文件）
(cd .tmp/bench/browser && npm i onnxruntime-web@1.31.1)

$PY scripts/build_web_demo.py            # 生成 out/demo（23.4 MB）
python3 -m http.server -d out/demo 8000  # 打开 http://localhost:8000/
```

`file://` 打不开：wasm 需要 HTTP。构建产物在 `out/`（不入库）；入库的只有
`demo/{index.html,app.js,core.mjs}` 与 `scripts/build_web_demo.py`。

## 它为什么只做一半

真实部署的「文字 → 音素」这一步需要中文读音词典（多音字短语表 **411,957 条 ≈217 MB**）
+ jieba 分词，**没有浏览器可用的构建**。所以演示里每句话都**预先算好音素**
（`sentences.json`，由 Python 的 `scripts/paradee_zh.py` 生成），页面只负责「音素 → 波形」。
想输入任意文字请用 Python 运行时。

## 浏览器里到底跑了什么

| 部分 | 位置 | 说明 |
|---|---|---|
| 图执行 | `ort.wasm.min.js` + `ort-wasm-simd-threaded.wasm`（14.9 MB） | 纯 wasm EP，**56/56 算子齐全**（[browser-deployment §3](../reference/research/browser-deployment.md)） |
| 权重 | `paradee_int8.onnx`（8,462,409 B） | 与 Python 交付**同一个 sha256** |
| token / 激励 / 切块 / 接缝 | `demo/core.mjs` | 逐条镜像 `scripts/paradee_zh.py`；Python 是唯一真源 |
| 中文 G2P | **不在浏览器里** | 见上 |

**激励噪声**：Python 用 numpy PCG64，JS 用 mulberry32 + Box–Muller。**分布相同、字节不同** ⇒
同一次页面会话里重复播放**逐字节相同**，但与 Python 的输出**不完全一样**（两者的 UTMOS 差异在噪声地板内）。

## 验证（不是"目测"）

```bash
$PY scripts/build_web_demo.py --verify
```

它用 Node + onnxruntime-web 跑**与页面同一份 core.mjs**，逐块断言
`durations` 与 Python **逐元素相同**、且 `sum(durations)*600 == len(wave)`：

```
9 chunk checks, 0 failures
VERIFY PASS
```

实测 2026-11-30（本机 Chrome，Tabbit，1 wasm 线程）：

| 句子 | 切块 | 合成耗时 | 音频 | 实时率 |
|---|---|---|---|---|
| 日常中文（54 音素） | 1 | 2,714 ms | 4.35 s | **1.6×** |
| 200+ 字无标点（732 音素） | **2** | 3,257 ms | **50.27 s** | **15.4×** |
| 同上，关掉接缝处理 | 2 | — | 50.90 s | — |

接缝那两行是这次演示的重点：**同一段文本，开接缝处理少 15,000 样本（625 ms）**，
与 Python 侧的 50.27 s / 50.90 s 完全一致。模型加载 **835 ms**（wasm 编译 + 8.46 MB 权重）。

## 已知限制

1. **慢**：wasm 单线程只有 **1.6×** 实时（原生 CPU 是 35×）。要快得上 WebGPU（图会切成 27 个 CPU 岛，
   见 [browser-deployment §4](../reference/research/browser-deployment.md)）。
2. **只能听预置句**（7 句 zh/en/混读 + 1 句接缝演示）。
3. **噪声流与 Python 不同**（见上）。
4. 演示页不参与 `verify_artifact.sh` 的 6 门，也不在 `release/` 包内。
