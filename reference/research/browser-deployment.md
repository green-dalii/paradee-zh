# 浏览器部署决策：把 8.46 MB 中英双语 TTS 放进访客浏览器

> 交付物：`models/paradee_zh_en_v1.1/paradee_int8.onnx`（**8,462,409 B**，7.885M 参数，24 kHz，中英句内混读；fp32 34.78 MB，fp16 ≈17.7 MB）。
> 本文是**决策文档**，不是调研全文。证据在 `.tmp/bench/browser/` 的 `deploy.md`／`runtime.md`／`frameworks.md`／`frontend.md`，正文简写 `deploy §x` 等（路径见文末「复现入口」）。
> 取证日 **2026-11-16**。外部事实给 URL；没实测的写「未测」。报告之间冲突时取**实测**那版，并在原处注明勘误。

## 1 结论

1. **可行**。纯 wasm 路径已在 Node 跑通：5 句的 `durations` 与 Python **逐元素相同（5/5）**，波形长度全等（`runtime.md §4.2`）。
2. **默认技术栈**：`onnxruntime-web` + **wasm EP（SIMD + threads，`numThreads = min(4, hardwareConcurrency/2)`）** + int8 权重。WebGPU 只作可选增强档（§3、§8）。
3. **为什么不是 WebGPU 裸跑**：算力不是瓶颈（实时只要 **1.51 GFLOP/s**）。瓶颈是 **dispatch 次数 + 每次推理 44.19 MB 的 int8→fp32 物化 + 每句新 shape 重编译 + 6 个 `LSTM` 把图切成 27 个 CPU 岛**（§4）。
4. 上线必须同时解决三件：ORT 版本与入口锁定（§5）、浏览器端 G2P 与 Python 逐位一致（§7）、按能力分档下发（§3）。
5. 成本：Cloudflare 静态托管边际 **$0**（静态资产请求免费无限、无出网费，`deploy §6.3`）。

## 2 用户前提的纠正：HF Space 的 TTS 根本不在浏览器里

- 事实：`huggingface.co/api/spaces?search=tts&limit=100` 里 **90 个 `sdk=gradio`**、5 个 docker、3 个 streamlit、**只有 2 个 `static`** → **98/100 是服务端推理**（`frameworks.md §1.1`）。改用 `?search=kokoro&sdk=static` 才找到同族静态站（`webml-community/*`、`Xenova/kokoro-web`，`frameworks.md §1.3`）。
- 例：`hexgrad/Kokoro-TTS`（官方 Space，3561 likes）`sdk=gradio`、`runtime.hardware.current=zero-a10g`，`app.py` 里 `KModel().to('cuda')` + `@spaces.GPU` → A100 上跑 torch，浏览器只发文本（`frameworks.md §1.2`）。
- 真正在浏览器内跑的是另一批 `static` Space：`webml-community/kokoro-webgpu`（369 likes）、`webml-community/kokoro-web`、`Xenova/kokoro-web`（89）。它们的栈 = **Transformers.js 包着 ORT Web** → **和我们是同一个引擎**，不是"另一个更适合端侧的框架"。
- 所以「HF Space 用的框架」这个前提不成立：看到的是 Gradio（UI）+ 服务端 GPU，与端侧选型无关。
- **Transformers.js 不值得加**（源码级）：`TextToAudioPipeline._call()` 按 `config.model_type` 分派，模型必须来自 `AutoModelForTextToWaveform`／`AutoModelForTextToSpectrogram` 的注册映射（`frameworks.md §5.2`，[text-to-audio.js](https://raw.githubusercontent.com/huggingface/transformers.js/main/packages/transformers/src/pipelines/text-to-audio.js)）。我们的图是 **4 输入**（`input_ids/speed/voice/noise`）**2 输出**（含 `durations`），不是任何已注册架构。要用它得写自定义 Model 类 + 伪造 `config.json` → 收益 0，只多一层版本锁定（反例：`kokoro-js@1.2.1` 被钉在 `transformers@^3.5.1`，2025-05-03 后未动）。

## 3 目标环境现状

| 项 | 现状（实测/引证） | 出处 |
|---|---|---|
| 算子覆盖 · WebGPU EP | **47/56**；缺 `And/Constant/ConstantOfShape/Identity/IsNaN/LSTM/Min/Mod/Round`。`Constant/Identity/Mod` 被优化器提前消除 → **实际只回落 6 种** | `ep_coverage.json`、`runtime.md §1.2–1.3` |
| 算子覆盖 · 纯 wasm EP | **56/56，0 缺**（即完整 CPU 内核集编译到 wasm）；Node 已端到端跑通 | `runtime.md §5.2` |
| `LSTM×6` | 唯一有代价的回落：**9.78 ms / 177.7 ms = 5.5%**，位置在编码器中段 → 把图切成 **27 个 CPU 岛 / 54 次跨 EP 边界**，岛输出 **2.42 MB/次**要搬回 GPU | `runtime.md §3` |
| WebGPU 探针 | **7/7 全绿**：Chrome 157、`apple/metal-3`、25 个 feature（含 **`shader-f16`**）、compute round-trip 算对 `1,2,3,4→2,4,6,8` | `probe_result.json` |
| int8 图在 WebGPU 上更慢 | 外部同机实测：**int8+119 个 DQ 的图 WebGPU 359 ms，fp16 版 209 ms**（"INT8 省的是下载不是计算"）；我们是同构的 105 个 DQ | `frameworks.md §4.2`（[segmentfault](https://segmentfault.com/a/1190000048323804)） |
| `CumSum` 吃 double | 图里有 1 个 `CumSum` 输入是 **double `[1,472]`**；JSEP 的 WGSL 类型表**没有 f64**（`common.ts:216-251` 走 `Unknown data type`），而该算子注册**无类型** → 可能**编译期抛错而不是回落**。**未测** | `runtime.md §1.4-3` |
| 浏览器可用面 | WebGPU：Chrome/Edge 113+、Safari 26.0+（macOS 26+ 默认开）、iOS Safari 26.0+、Firefox 141+ 仅 Windows；`shader-f16` 覆盖率约 **93.9%** → **fp16 档不能假设可用** | `deploy §3.1–3.2`（[caniuse](https://caniuse.com/webgpu)、[web3dsurvey](https://web3dsurvey.com/webgpu/features/shader-f16)） |

## 4 性能模型

| 量 | 值 | 出处 |
|---|---|---|
| 实时所需算力 | 8.89 GFLOP ÷ 5.90 s = **1.51 GFLOP/s**（≈M1 级 fp32 峰值的 0.06%；峰值 2.6 TFLOPS 是假设值/未测） | `runtime.md §3` |
| dispatch 次数 | 文件 **2545 个节点 = 至少 2545 次算子调用**；优化后仍执行 **1095 节点 ⇒ 每次推理 ≥1095 次 dispatch**；**20.7% 的节点输出 <1 KB**、28.4% <4 KB | `runtime.md §3`、`profile_ops.json` |
| int8 反量化物化 | 执行时 **135 个 `DequantizeLinear`**（文件里 105），输出合计 **44.19 MB/次推理**；权重 int8 7.80 MB → GPU 端要存 **≈31.5 MB fp32** | `runtime.md §2.1` |
| 动态 shape | 5 句实测 `tokens = 54/67/82/88/111` → **几乎每句都是新 shape**；着色器缓存 key **含输入 dims**（`backend-webgpu.ts:95`）→ 新句长触发重编译 | `runtime.md §2.3` |
| 缓解 | `freeDimensionOverrides` 或句长分桶（`tokens ∈ {64,96,128,192}`／`{64,128,192,256}`），配 pad/trim；静态化同时是 `enableGraphCapture` 的前提 | `runtime.md §2.3`、`frontend.md §6-8` |
| 固定下限 | CPU 岛固定贡献 **9.93 ms**（其中 `LSTM` 9.78）→ **即使 GPU 无限快，这笔也在关键路径上** | `runtime.md §5.3` |
| 语义一致性 | Node 纯 wasm：`durations` 与 Python **逐元素相同 5/5**，`waveform` 长度全等，`session create` **743 / 787 ms**（1T/2T）。**这两个 ms 不是 RTF**（机器非空闲） | `run5_result_1t.json`／`_2t.json` |

> 勘误：`frameworks.md §4.1` 用 `graph_cost.json`（0.854 GFLOP / 3.84 s）给过 **0.222 GFLOP/s** 的"1× 实时"口径；本表按 per-node profile（8.89 GFLOP / 5.90 s）统一取 **1.51 GFLOP/s**。两口径差约 6.8×，原报告未解释，但**"算力不是瓶颈"的结论在两口径下都成立**。

## 5 体积与首屏预算（字节一律取 `ls -l` 实测；下表**不含** G2P 资产 ≈1 MB）

| 档 | 运行时（原始 · gzip · br） | 模型（原始 · gzip · br） | 首屏合计（原始） | 首屏：CF 只压 wasm | 首屏：全预压 br |
|---|---|---|---|---|---|
| **A · wasm + int8** | **11.28 MB** · 2.92 · 1.86（wasm 11.21 + 加载器 0.021 + 入口 0.048） | **8.46 MB** · 7.01 · 6.88 | **19.74 MB** | **10.32 MB** | **8.74 MB** |
| **B · WebGPU + fp16** | **22.27 MB** · 5.23 · 3.13（jsep wasm 21.87 + 加载器 0.045 + 入口 0.358） | **17.62 MB** · 15.93 · 14.69 | **39.89 MB** | **20.75 MB** | **17.82 MB** |

- 列定义：**「CF 只压 wasm」= 线上推荐形态**（wasm 自动压缩、`.onnx` 原样下发）；**「全预压 br」= 最省但风险最高**（透传未确认，见 §6）。
- **第三档 C（预压 `.gz` + 浏览器原生 `DecompressionStream`，列为后手、不建议首发）**：运行时同 A/B（wasm 仍由 CF 压缩，br **1.86 / 3.13 MB**）；下载的模型换成 `.onnx.gz`（gzip -9）**7.01 / 15.93 MB**；**首屏合计 8.87 / 19.06 MB**（`deploy T2` ②）。代价是多一条解压路径 + 双份产物。
- 运行时按 `onnxruntime-web@1.22.0` 计（`deploy T1–T2`、`asset_bench.json`）。**默认档也可以 pin 1.31.1**：wasm-only 是 14.85 MB，Node 5/5 PASS 就是这一版（`run5_result_*.json`）——代价是默认档体积从 11.28 → 14.85 MB。
- **25 MiB 单文件坑（=26,214,400 B）**：`1.31.1` 的 `jsep.wasm` **29.52 MB**、`asyncify.wasm` 28.75 MB，都超限；`1.22.0` 的 jsep 21.87 MB 合规。**但只在 WebGPU 增强档存在**：`wasm-only` 入口（`ort.wasm.min.mjs`）全程不碰 jsep，最大文件 11.21/14.85 MB，余量 11–15 MB（`deploy T1.2`、`frameworks.md §6.1`）。
- 最容易犯的错：包默认入口 `ort.min.mjs` **是 jsep 构建**（21.87 MB）→ 必须显式走 `onnxruntime-web/wasm`。规避超限的第二条路：wasm 放 jsDelivr/R2（`wasmPaths` 版本号必须与 bundle 同版，`deploy T3`）。
- **勘误**：第一轮把 wasm 压缩比假设成 25–35%，第二轮实测 **13.9–16.5%**（brotli），原估算把 B 档首屏高估近一倍；以本表为准。`runtime.md §5.5` 的 14.16/28.15 MB 与 `ls -l` 不符，同样按实测（14.85/29.52 MB）勘误。
- 弱网首句下载（4G 10 Mbps，`deploy T2`）：A **8.3 s** / B **16.6 s**。→ **B 档不能作为首访默认**。
- **预压不建议**：brotli 对 wasm 只压掉 13.9–16.5%；`.onnx` 几乎不可压（int8 br 只省 1.58 MB）。且 `_headers: Content-Encoding` 平台是否原样透传**未确认**，被剥离就是白屏级失败。收益 A −14%、B −8%。

## 6 Cloudflare 部署要点（清单）

- **单文件 25 MiB**（Pages 与 Workers Static Assets 同值，付费档同值）；文件数 20,000 免费已够（本案 <50）。新项目选 Workers Static Assets（Pages 首页已写「Start new projects with Workers」，`deploy §1.1`）。
- **MIME**：`.wasm → application/wasm`（`mime-db` 有映射，`instantiateStreaming` 与 ORT 加载依赖它）；`.onnx` 在 `mime-db` **0 条命中** → 推断 `application/octet-stream`，**必须在 `_headers` 显式写死**，上线后 `curl -I` 核对（`deploy §1.2`）。
- **压缩**：白名单含 `application/wasm`、**不含 `octet-stream`** → wasm 自动压、onnx 不压（Free 档实际编码是 zstd）。别指望 onnx 省流量（`deploy §1.3`）。
- **缓存头**：默认 `Cache-Control: public, max-age=0, must-revalidate`（每次回源校验）→ 覆盖成 `max-age=31536000, immutable`，且**文件名带内容 hash**；三者缺一，复访就退回重新下载。ETag/304 兜底（`deploy §1.5`）。
- **COOP/COEP 只在 wasm 多线程需要**：`SharedArrayBuffer` 要求 `crossOriginIsolated`（`Cross-Origin-Opener-Policy: same-origin` + `Cross-Origin-Embedder-Policy: require-corp`）。**不开不报错**，静默退单线程，**慢 2.6–3.0×**（同机实测 6,318 vs 2,133 ms）→ 页面里必须断言 `crossOriginIsolated === true`（`deploy §2.1–2.4`）。开隔离的代价：第三方字体/图标/统计/iframe 全要自托管或加 CORP。
- **别给权重开 `run_worker_first`**：静态请求会变 Worker 请求，超 100k/日 直接 429 且**不回退静态**。ORT 用 `fetch()` 取整个 ArrayBuffer，不需要 Range（`deploy §1.4`）。
- **Workers AI 不能当中文兜底**：TTS 只有 4 个模型，中文只 `@cf/myshell-ai/melotts`，其模型页标注 **Planned Deprecation 2026-11-20**；Aura 系列只有 en/es（`deploy §5.1`、`T5`）。兜底只能第三方 TTS 或自建。
- 合规（面向大陆）：播放器旁常驻「AI 合成语音」标识（《人工智能生成合成内容标识办法》2025-09-01 施行）；站点不要用 "Kokoro" 做品牌/域名主体（`deploy §6.1–6.2`）。

## 7 质量与一致性验收（5 条，最小可跑）

1. **OOV = 0**：两侧都断言音素串字符 ∈ 171 符号集；非 0 直接 FAIL（不在词表会被静默丢成无声，`AGENTS #2`）。
2. **34 句 × 2 音色（af_heart / zf_023，共 68 条）音素串逐字符 100%**：`scripts/golden_zh_en.json` × JS `ps` vs Python `phonemize()`；34 句里 14 句含拉丁，混读天然覆盖。**不接受"99.x% 字符一致"放行**（`frontend.md §4.4`、`§7-1`）。
3. **`durations` 逐元素相等 + 同一条 `noise` 下 `max|Δw| ≤ 1e-5`**：前者已 PASS 5/5，作为回归守卫；后者是整套里**最强的一条**（同时验证 tokenizer、音素串、切分、音色行、速度），**尚未计算，最该补**（`frontend.md §7-4`–`§7-5`）。
4. **语速与 UTMOS**：中文正文 **3.60–5.00 字/秒**带内（判 p5/p95，不判每一行）；配对 UTMOS **Δ ≤ 0.011**（噪声地板），且不劣于 Python int8 的 zh −0.013（`AGENTS #13`、`quantization-audit`）。
5. **RTF ≥ 8×（1T）**、首包（会话创建摊薄后）≤ 600 ms；浏览器 tab 内 RTF **未测**（Node 同批数据给 12.3–15.6×/1T、20.1–22.8×/2T，但 `runtime.md §4.2` 明确它们**不作 RTF 结论**——机器非空闲）。

> **2026-12-01 更新（本条的上游已改判）**：当时"纯 JS 复刻到不了 100%、15–25 人日"的估算已被实测推翻——
> 照抄算法 + 照抄词表的 JS 移植在 **16,589 句上逐字符 100%**，数据 **6.43 MB gzip / 4.71 MB brotli**（裁剪表 3.38 / 2.66 MB）。
> 见 [browser-g2p-port](browser-g2p-port.md) 与 `scripts/browser_g2p/`（含一致性门）。本文件 §7-2
> 「不接受 99.x% 字符一致」的口径不变，且现在**可以**被满足。

> **必须写：最大风险是浏览器 G2P 与训练期不一致，而它是静默错——读错不报错，只有 CER/人耳看得见。** v1.1.1 交付的 **B1 读音层**（`PARADEE_B1=1` **且** `PARADEE_ZH_READING_REV=1`，表面读音 76.89% → 95.15%）必须在浏览器端**逐位复现**同一组开关的结果；否则同一条句子在网页与试听包里读音不同，这等于把 G4「训练期 vs 部署期一致性」门在浏览器侧重新破一次。

## 8 工程量与分期（人日，估算带依据）

| 分期 | 内容 | 人日 | 依据 |
|---|---|---|---|
| **A** | ORT Web（wasm）直连：加载/缓存/Worker/句级流式/播放/降级 | **3–5** | 引擎零改造，Node 已 PASS；工作量全在 Web 侧 |
| A+ | 服务端 G2P 微服务（含 `normalize_text(text, lang)` 同源） | **+2–3**，一致率 **100%（构造即一致）** | `frontend.md §2.2` |
| **A 合计** | **首发路线** | **≈6–10** | `frameworks.md §8` |
| A++ | 加 WebGPU：fp16/fp32 权重 + `LSTM×6` 图手术 + 句长桶 | **+5–8** | `runtime.md §6`、`frontend.md §6-12` |
| A+++ | iOS：COOP/COEP、单线程退化、音频手势、内存分块、真机调试 | **+3–5** | `frameworks.md §7–§8` |
| 替代 | Pyodide 跑原 Python G2P（纯前端保 100%） | **+3–5**，另加 **6 MB 级以上**下载与 2 s 级冷启 | `frontend.md §2.4` |
| 替代 | 纯 JS 复刻 G2P | **+15–25**，且**到不了 100%**（外部最好样本 87.2%，`@uzen/kokoro-js` 164 条/143 一致） | `frontend.md §2.1` |

**首发只做三件**：① wasm-only 入口 + int8 + `freeDimensionOverrides`（语义等价已由 Node 5/5 证明）；② 服务端 G2P（构造即一致，2–3 人日换掉整个一致性风险）；③ 三道回归门（OOV → 34 句音素 → `durations`+同 noise 波形）+ `_headers`（MIME、immutable、COOP/COEP）。
**首发明确不做**：WebGPU 档（47/56 + 27 岛 + 未测真实耗时）、int4、Transformers.js、Workers AI 兜底、预压、纯 JS G2P、iOS 26 以下的 WebGPU。

## 9 明确不做 / 未验证

- **不做 WebGPU 首发**：覆盖 47/56、27 个 CPU 岛、44.19 MB/次物化、int8 在 GPU 上实测更慢；真实会话耗时**未测**。
- **不做 int4**：全量 zh **−0.2467**，head 单点占 ~90%，且 ORT 没有 int4 `Conv`（`int4-capacity-assessment`）。
- **不做 Transformers.js**：非注册架构，要用得自写 Model 类（§2）。
- **不做 Workers AI 兜底**：中文只有 melotts，2026-11-20 停用。
- **不做预压**：平台透传 `Content-Encoding` 未确认，收益 −8%~−14%（§5）。
- **不做纯 JS 复刻 G2P**：15–25 人日仍到不了逐字符 100%。
- **不做 iOS 26 以下的 WebGPU**：iOS Safari 26.0+ 才有；默认 wasm 档因此不需要 iOS 分支。
- **未验证**：① 1.31.1 上 WebGPU 会话加载本模型（含 double `CumSum` 是否抛错）；② 优化器产物 `BiasGelu×5`／`FusedMatMul×7` 是否也回落（若成立，CPU 岛 **27→39**、边界 **54→78**）；③ 真 fp16 交付件（现 `fp16_proxy.onnx` 是全图 float16、0 个 fp32 initializer，**违背 AGENTS #9「Snake 保持 fp32」**，只能当体积代理）；④ 浏览器 tab 内 RTF、同页并存两套 ORT bundle、`onnx` 实际 MIME。

## 10 待测清单

| # | 项 | 测法 | 预期耗时（估算） |
|---|---|---|---|
| 1 | **`CumSum` double（最高优先级）** | `executionProviders:['webgpu']` 建会话跑 1 句：是否抛 `Unknown data type: 11`；同时读 profile 每节点 `provider` 字段拿到真实回落清单。修法很便宜：导出时把该 `Cast` 成 fp32（值域 ≤141600，f32 尾数够） | **15 min**（`frontend.md §6-1` 建议排在所有 WebGPU 工作之前） |
| 2 | **真 fp16 计算的质量 A/B** | 重导「fp16 主体 + fp32 岛（Snake/STFT/`/Clip`）」；68 句成对 UTMOS + bootstrap CI；门 Δ ≤ 0.011，不许单句结论 | **1–2 天**（含导出与对照） |
| 3 | **shader 重编译成本** | 同一 session 依次跑 `tokens=88/88/89/89`，比第 1/2 次与第 3/4 次耗时差；再用 `freeDimensionOverrides` 固定 96 复测，差值即"可回收上界" | **0.5 天**（需空闲窗口，`bench.mjs` 自带空闲门禁） |
| 4 | **多机型 `shader-f16` 覆盖** | `probe.html` 逐机跑一次，读 `hasShaderF16`（现状只有 1 台：apple/metal-3） | **每机 5 min** |
| 5 | **iOS 内存杀** | 真机 3 分钟中英混读连续合成，看 WKWebView 是否被杀；判据 `underrun ≤ 1/分钟`、无白屏、单句 ≤250 音素 | **1 天**（真机 + 长文本矩阵） |

## 复现入口

**原始报告**（只读，均在 `.tmp/bench/browser/`，`.tmp/` 不入库，见 `AGENTS §3`）：

- `.tmp/bench/browser/deploy.md` —— 托管限额 / 25 MiB / COOP-COEP / 浏览器矩阵 / 三架构 / 合规 / 最小部署清单。**§ 编号按"第一轮 + T1–T5 追加"**，引压缩比与字节请用 T1–T2。
- `.tmp/bench/browser/runtime.md` —— ORT Web 算子覆盖 / WebGPU 探针 / 动态 shape / dispatch 与反量化成本 / Node 5 句一致性。
- `.tmp/bench/browser/frameworks.md` —— 框架横向对比 / HF Space 真相 / wasm vs WebGPU / 工程量与风险。
- `.tmp/bench/browser/frontend.md` —— 现成方案考古 / 中文 G2P 四路线 / 音频管线 / 验收清单。

**关键产物**（可重跑，同一目录）：

- `bench.mjs` —— RTF harness（1T/2T 扫描，自带空闲门禁，产出 `bench_result.json`）
- `probe.html` + `probe_run.mjs` → `probe_result.json` —— WebGPU 7 步探针
- `asset_bench.js` → `asset_bench.json` —— 逐资产 `ls -l` / gzip -9 / brotli -q11 字节
- `ep_coverage_all.py` → `ep_coverage.json` —— 四个 EP 的 56 算子覆盖
- `profile_ops.py` + `fallback_map.py` → `profile_ops.json` / `fallback_map.json` —— per-node profile、CPU 岛与边界计数
- `run5.mjs` → `run5_result_1t.json` / `run5_result_2t.json` —— ORT Web 与 Python 的 5 句逐元素比对
- 辅助：`graph_cost.py` → `graph_cost.json`（MAC/字节）、`make_fp16_proxy.py` → `fp16_proxy.onnx`（体积代理，**不可交付**）、`compress_probe.py`（gzip 压缩比）
