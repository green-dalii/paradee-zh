# HF Space 可行性：把 8.46 MB 中英双语 TTS 做成纯前端静态 Space（2026-12-03）

> **单一职责**：回答「Hugging Face Space 上到底能不能放、放成什么形态、代价多少」。
> 不重复浏览器运行时选型（[browser-deployment](browser-deployment.md)）、不重复 G2P 移植与一致性
> （[browser-g2p-port](browser-g2p-port.md)）、不重复模型卡内容（`release/README.md`）。
>
> **取证日 2026-12-03**。外部事实一律给**官方 URL**；本机/线上实测标「实测」并给命令（§7）；
> 没核对过的写「**未测**」，不猜。本文**只读**：未创建 Space、未上传、未改任何 README。

---

## 0. 结论

**能做，而且这是当前账户（`greenerdalii`，free）与当前成果（纯前端 demo 已跑通）之间最短的一条路。**

| 问题 | 结论 | 关键依据 |
|---|---|---|
| free 账户能建静态 Space 吗 | **能，且不需要付费计划、不需要信用卡** | 「Static Spaces are free for everyone … creating them never requires a paid plan」[static SDK 文档](https://huggingface.co/docs/hub/spaces-sdks-static) |
| 会休眠吗 | **不会**。静态 Space 不跑容器（`runtime.hardware.current = null`），没有可休眠的进程 | 同上 + §1.3 实测 |
| CPU/RAM 限额适用吗 | **不适用**。2 vCPU / 16 GB / 50 GB 是 **Gradio/Docker 容器**的额度；静态 Space 只从 CDN 发文件 | [spaces-overview#hardware-resources](https://huggingface.co/docs/hub/spaces-overview#hardware-resources) |
| 能设 COOP/COEP（开多线程 wasm）吗 | **能**，官方支持 `custom_headers`，但**只允许 COEP/COOP/CORP 三个 header**（必须全小写） | [spaces-config-reference](https://huggingface.co/docs/hub/spaces-config-reference) + §2.3 实测 |
| 8.46 MB int8 ONNX 跑得动吗 | **跑得动**，本项目 demo 已在 Chrome 158 跑通 e2e（21.2 s 音频一次成功） | [demo/README](../../demo/README.md)（§2.1） |
| 单文件/仓库体积限制 | 我们 **53 MB / 11 个文件**，离任何限制都极远（单文件硬上限 **500 GB**、仓库 **<100k 文件**） | [storage-limits](https://huggingface.co/docs/hub/storage-limits)（§1.4） |
| 模型能从 model repo 运行时拉吗 | **能**（CORS 实测放行），但**建议复制进 Space 仓库**（少一条跨域依赖） | §4.3 实测 |
| 最大风险 | **静态 Space 不做 gzip/brotli**（实测）→ 首屏 **43.6–53.3 MB 原始字节**，不是文档里的 10.9 MB gzip | §2.4 实测 |

**推荐形态**：`sdk: static` + 把 `out/demo` 整目录上传（= 现成产物，零改造）；COOP/COEP 用
`custom_headers` 打开；`disable_embedding` 按是否需要被 iframe 嵌入决定。
**不推荐** Gradio：免费账户**建不了**（§5）。

**三个数字先记住**：已构建产物 **53,263,368 B（50.8 MiB）**；按 **11 KB/s** 保守上传 **≈79 分钟**；
首屏（模型 + ORT wasm + 中文词表）**≈43.6 MB 原始字节**，弱网首句会很痛。

---

## 1. 官方事实：SDK 只有三种，`static` 免费且不跑计算

### 1.1 SDK 枚举

```
sdk : string  —  Can be either gradio, docker, or static.
```

出处：[Spaces Configuration Reference](https://huggingface.co/docs/hub/spaces-config-reference)（实测拉取的
`docs/hub/spaces-config-reference.md` 原文）。**没有第四种 SDK**，也没有"静态 + 后端"的混合档。

### 1.2 `sdk: static` 免费、无算力、可加构建步骤

原文（[Static HTML Spaces](https://huggingface.co/docs/hub/spaces-sdks-static)）：

> *"Static Spaces are free for everyone: they are served directly without running on compute, so unlike
> Gradio and Docker Spaces, **creating them never requires a paid plan**."*

同页还有两条对本案有用：

| 字段 | 作用 | 本案是否用 |
|---|---|---|
| `app_file` | 要渲染的 HTML 路径（相对仓库根） | 用：`index.html` |
| `app_build_command` | 静态 Space 的**构建期命令**（`npm run build`），产物存 `refs/convert/build` 后由 Space 提供 | **不用**：`out/demo` 已是构建产物（`scripts/build_web_demo.py` 产出），上传现成文件更省事 |

### 1.3 休眠 / 硬件额度：静态 Space 两者都不沾

- 官方休眠规则只针对**跑硬件的** Space：
  「If your Space runs on the default `cpu-basic` hardware, it will go to sleep if inactive for more than a
  set time (currently, **48 hours**).」→ [spaces-gpus#sleep-time](https://huggingface.co/docs/hub/spaces-gpus#sleep-time)
- 静态 Space 不跑容器，所以**没有可休眠的进程**；这也能从 API 直接读出来（实测 2026-12-03）：

```bash
curl -s https://huggingface.co/api/spaces/webml-community/kokoro-web | jq '.sdk,.runtime'
# "static"  { "stage": "RUNNING", "hardware": { "current": null, "requested": null }, ... }
```

  `gnumanth/sushrota-sanskrit-asr-onnx`（static，仓库 **2026-09-13** 后再没动过）现在仍是
  `stage: RUNNING`、`hardware.current: null` ⇒ **两个半月没人访问也没被停**。
- 硬件额度（**不适用于静态**）：CPU Basic = **2 vCPU / 16 GB / 50 GB 非持久盘 / $0**
  （[spaces-gpus 表格](https://huggingface.co/docs/hub/spaces-gpus)、
  [spaces-overview](https://huggingface.co/docs/hub/spaces-overview#hardware-resources)）。
  同一张表下方写明：「creating a Space that runs on compute (Gradio or Docker) requires a paid plan,
  while **Static Spaces are free for everyone**」。

### 1.4 文件与体积限制（官方表）

[Storage limits → Repository limitations and recommendations](https://huggingface.co/docs/hub/storage-limits)：

| 项 | 官方值 | 本案（53 MB 静态站） |
|---|---|---|
| 免费账户**公有**存储 | "best-effort"，不设硬额度（私有 100 GB 才计费） | 53 MB，可忽略 |
| 单文件 | 建议 **<200 GB**，**硬上限 500 GB** | 最大 **14,848,852 B**（ORT wasm） |
| 文件数 / 仓库 | 建议 **<100k** | **11 个** |
| 单目录文件数 | **≤10k** | 4 个（`g2p/data/`） |
| 每次 commit 文件数 | 建议 50–100 | 1 次 commit 11 个 |
| per-repo 硬额度 | **无**（只受账户存储配额约束） | — |

> ⚠️ **别再拿 25 MiB 说事**：那个上限是 **Cloudflare Pages/Workers Static Assets** 的单文件限制
> （[browser-deployment §5](browser-deployment.md)），**HF 没有这条**。所以 `jsep.wasm`（29.52 MB，WebGPU 档）
> 在 HF 静态 Space 上**反而合法**——这是 HF 相对 Cloudflare 的一个真实优势。

### 1.5 上传通道的一个坑（与本案直接相关）

- `hf upload` 对**超过预上传阈值（默认 10 MB）**的文件走 LFS/xet；本案 **`onnx` 8,462,409 B 低于阈值**
  （普通 git blob），但 **`ort-wasm-simd-threaded.wasm` 14,848,852 B 超过阈值** ⇒ 会走 xet。
- 本机已知：**xet 直连会卡死** ⇒ 必须 `HF_HUB_DISABLE_XET=1`（官方环境变量文档：
  [environment_variables](https://huggingface.co/docs/huggingface_hub/package_reference/environment_variables)
  —— "Set to disable using hf-xet"），并在上传前 `unset HF_ENDPOINT`（本机 shell 指向只读镜像
  `hf-mirror.com`，镜像**不能写**）。

---

## 2. 纯前端 WASM 跑这个 8.46 MB int8 ONNX：可行（已有实测，不是估算）

### 2.1 现状：demo 已跑通，产物就在 `out/demo`

- 交付模型：`models/paradee_zh_en_v1.2/paradee_int8.onnx`，**8,462,409 B**，24 kHz，4 输入
  （`input_ids/speed/voice/noise`）、2 输出（含 `durations`）。
- 浏览器端引擎：**onnxruntime-web，wasm EP，int8 权重**；算子覆盖 **56/56，0 缺**
  （[browser-deployment §3](browser-deployment.md)，`ep_coverage.json`）。
- e2e 实测（2026-12-02，headless Chrome 158 + CDP）：报告句一次成功、**508,200 样本（≈21.2 s 音频）**、
  纯英文句 127,200 样本、10 条符号电池 oov=0（[browser-g2p-port §10](browser-g2p-port.md)）。
- 构建命令：`$PY scripts/build_web_demo.py` → `out/demo/`（**53,263,368 B on disk**，见 §6.2）。

### 2.2 onnxruntime-web 版本

| 项 | 值 | 依据 |
|---|---|---|
| npm `latest` | **1.31.1**（`dev` 1.33.0-dev.…） | 实测 `npm view onnxruntime-web version dist-tags`（2026-12-03） |
| demo 实际打包 | `ort.wasm.min.js` 53,796 B + `ort-wasm-simd-threaded.mjs` 24,738 B + `ort-wasm-simd-threaded.wasm` **14,848,852 B** | 实测 `find out/demo -type f` |
| 为什么不用 jsep 构建 | 包默认入口 `ort.min.mjs` 是 jsep（WebGPU）构建，wasm 体积大；wasm-only 入口不碰 jsep | [browser-deployment §5](browser-deployment.md) |
| 后端选择 | **wasm EP 首发**；WebGPU 只当可选增强（47/56 覆盖、6 个 LSTM 把图切成 27 个 CPU 岛、int8 在 GPU 上实测更慢） | 同上 §3–§4 |

### 2.3 线程：SharedArrayBuffer 需要 crossOriginIsolated，而 **HF 静态 Space 能开**

**官方能力**（[spaces-config-reference](https://huggingface.co/docs/hub/spaces-config-reference)
的 `custom_headers` 字段，原文）：

> "Set custom HTTP headers that will be added to all HTTP responses when serving your Space. For now, only the
> **cross-origin-embedder-policy (COEP)**, **cross-origin-opener-policy (COOP)**, and
> **cross-origin-resource-policy (CORP)** headers are allowed. These headers can be used to set up a
> cross-origin isolated environment and enable powerful features like `SharedArrayBuffer` …
> *Note:* all headers and values must be lowercase."

**实测印证**（2026-12-03，`curl -D -`）：`webml-community/kokoro-web`（`sdk: static`）的
README frontmatter 里写了

```yaml
custom_headers:
  cross-origin-embedder-policy: require-corp
  cross-origin-opener-policy: same-origin
  cross-origin-resource-policy: cross-origin
```

它的 `index.html` 响应确实带 `cross-origin-embedder-policy: require-corp` +
`cross-origin-opener-policy: same-origin` + `cross-origin-resource-policy: cross-origin`；
而**没写** `custom_headers` 的 `gnumanth/sushrota-sanskrit-asr-onnx` 只有 COOP、**没有 COEP**。
⇒ **COOP/COEP 不是平台默认，是要自己声明；声明了就真的生效**（⇒ `crossOriginIsolated === true`，
多线程 wasm 可用）。

代价（必须写进实现）：COEP `require-corp` 会**拦掉**所有既不 CORS 也不带 CORP 的跨域子资源
（第三方字体、图标、统计脚本、外链图片）。要么自托管，要么别开。

demo 当前的线程设置就是照着"能开就开、开不了退化"写的：

```js
// demo/app.js:96
ort.env.wasm.numThreads = Math.max(1, Math.min(4, Math.floor((navigator.hardwareConcurrency || 2) / 2)));
```

不开隔离**不报错**，静默退单线程（本机实测慢 **2.6–3.0×**：6,318 vs 2,133 ms，
[browser-deployment §6](browser-deployment.md)）。所以页面里要**断言** `crossOriginIsolated === true`
并把档位显示出来，不能让用户以为自己在用多线程。

### 2.4 性能：WASM 大约比原生慢 2.5–3×

| 口径 | 值 | 出处 |
|---|---|---|
| 原生 CPU，1 线程 | RTF **35.7×**（交付验收 `out/reports/rtf.json`；v1.2 复测 35.3×、37.3×） | [ROADMAP §4 G4](../../ROADMAP.md)、`verify_artifact.sh` |
| 原生 CPU，2 线程 | RTF **53.4×** | 同上 |
| **浏览器 wasm，1 线程**（本机 Chrome） | 短句 **1.6× 实时（冷）/ 13.5×（热）**；模型加载 835 ms | [ROADMAP §8](../../ROADMAP.md) 实测行 |
| 推算 | `13.5 / 35.7 ≈ 0.38` ⇒ **wasm 单线程 ≈ 原生的 0.38 倍（慢 2.6×）**，与"关掉隔离慢 2.6–3.0×"两条独立测量互相印证 | 本文推算 |
| 预热后一句（80 音素 / 5.97 s 音频） | 367–387 ms（≈**16×** 实时） | [demo/README](../../demo/README.md) 实测表 |

**读法**：8M 参数 / 8.46 MB 的模型在浏览器里**够用但不宽裕**——单线程下 6 s 音频预热后要 ~0.37 s
计算，冷启动第一句要 6.6 s。多线程（隔离生效后）是本项目唯一且已量化的加速档。

### 2.5 公开同类标杆（HF 上已有，且都是同一个引擎）

| Space | SDK | 说明 | 数据 |
|---|---|---|---|
| [webml-community/kokoro-web](https://huggingface.co/spaces/webml-community/kokoro-web) | **static** | Transformers.js + ORT Web，Kokoro-82M ONNX TTS，**最接近的同类** | 227 likes；带 COEP/COOP；`hardware.current: null` |
| [Xenova/kokoro-web](https://huggingface.co/spaces/Xenova/kokoro-web) | **static** | 同上（更早版本） | 89 likes |
| [gnumanth/sushrota-sanskrit-asr-onnx](https://huggingface.co/spaces/gnumanth/sushrota-sanskrit-asr-onnx) | **static** | ORT Web（WebGPU + wasm）跑 int8 Conformer-CTC ASR | 1 like，2026-09 后未更新仍 RUNNING |

搜索口径（实测 2026-12-03）：`https://huggingface.co/api/spaces?search=tts&limit=100` →
**gradio 88 / static 7 / streamlit 4 / docker 1** ⇒ **绝大多数 "HF TTS Space" 是服务端推理，不是浏览器内**。
浏览器内的那一小撮（7 个 static）用的就是 **ORT Web**——和我们同一个引擎，不是"更适合端侧的另一个框架"。
（`search=onnx&limit=100`：static 13 / gradio 73 / docker 7 / streamlit 7。）

### 2.6 ⚠️ 静态 Space 不做压缩（本文最重要的一条新发现）

真机实测（2026-12-03，`curl -D - -H 'Accept-Encoding: gzip, deflate, br, zstd'`，浏览器 UA）：

| 文件 | 磁盘字节 | 响应 `content-length` | `content-encoding` |
|---|---|---|---|
| `…kokoro-web…/assets/index-DuLDES7z.js` | 259,624 | 259,624 | **无** |
| `…kokoro-web…/assets/worker-D_5WLGI4.js` | 2,121,613 | 2,121,613 | **无** |
| `…sushrota…/style.css` | 9,625 | 9,625 | **无** |
| `…sushrota…/index.html` | — | = 原文件 | **无** |

⇒ **HF 静态 Space 是把仓库文件按原字节从 CDN 下发**（响应只有 `vary: Origin`，没有
`vary: Accept-Encoding`），**没有 gzip/brotli**。这直接推翻 `demo/README` 里"首屏 10.87 MB gzip"
的假设（那句话本来就写着"假设服务端 gzip；本机 http.server 不压缩"）：

| 档 | 我们以为要下 | **静态 Space 实际要下** | 倍数 |
|---|---|---|---|
| 首屏（模型 8.46 + ORT wasm 14.85 + 中文词表 20.04） | 10.87 MB gzip | **43.6 MB 原始** | **4.0×** |
| 全量（再加英文词表 9.68 MB 与代码） | ≈13.5 MB gzip | **53.3 MB 原始** | 3.9× |

**三条缓解路（按性价比排序）**：

1. **发 `.gz` + 浏览器 `DecompressionStream`**（浏览器原生，无需 wasm）：解压后加载，
   中文词表 20.04 → **6.43 MB**、英文 9.68 → **2.58 MB**；代价是多一条解压路径
   （[browser-deployment §5](browser-deployment.md) 的"档 C"，但那里担心的"平台是否透传
   `Content-Encoding`"在静态 Space 上不存在——文件由我们自己命名，解码由我们自己调用）。
2. **发裁剪短语表**：中文 20.04 → **11.83 MB**（gzip 3.38 MB），首屏 53.3 → **45.1 MB**；
   代价是**语料外 0.117 % 音素字符**静默变（[browser-g2p-port §4](browser-g2p-port.md)）。
3. **词表按需**（已经是这样：英文表只有输入含拉丁才拉 9.68 MB；中文表也是首次输入才拉，
   首屏 0 个 `/g2p/` 请求）。极端做法是**首发只做预置句档**（23.4 MB，见 §6.2）。

> 备注：`huggingface.co/.../resolve/...` 的模型 CDN 也**不带 gzip**（实测响应只有 `content-length`、
> `x-linked-size: 8462409`）——不过 int8 权重本来就几乎不可压（brotli 只省 17 %，见
> browser-deployment §5），影响小；真正被浪费的是**文本型 JSON 词表**。

---

## 3. 前端 G2P 的真实瓶颈：数据体积与内存，不是算法

结论先写：**中文链路已经不是风险，是"下载多少 MB"的取舍**；**英文链路是有界的近似（99.66 % 字符）**；
真正的短板是 **JS 堆内存 ≈154 MB** 与 **首载 4.4 s**。

| 项 | 中文（`g2p.mjs`） | 英文（`en_g2p.mjs`） |
|---|---|---|
| 与 Python 一致性 | **逐字符 100 %**（16,589/16,589；公开集 198/198） | **99.66 % 字符**、86.24 % 整句（n=300）；en 行 99.51 % / 混读行 99.96 % |
| 数据体积 | **20,040,062 B → 6,426,165 B gzip / 4.71 MB brotli** | **9,680,040 B → 2,575,693 B gzip** |
| 裁剪档 | 11.83 MB → 3.38 MB gzip（语料外 0.117 % 字符差） | — |
| 首次加载（实测） | **4,431 ms 冷 / 1,091 ms 命中 HTTP 缓存**；Node `g2p_load` 931 ms（裁剪表 476 ms） | **173 ms**（Node + 本机 HTTP，fetch + JSON.parse） |
| 每句 G2P | **p50 0.244 ms / p95 0.903 ms**（Python 同进程 1.58 ms ⇒ JS 快 4.7–8.6×） | 0.3–1 ms/句（Node） |
| 内存 | 浏览器 JS 堆 **≈154 MB**；Node RSS 404 → 625 MB（412k 条短语是 JS Map） | 同一进程内（表更大但条目更少） |
| 缺口 | 未做 typed-array trie（未做） | spaCy 分词/词性用规则近似（那 0.5 % 差异的来源） |

关键判断（决定静态 Space 的形态）：

1. **没有后端 ⇒ 只能全量下发**。要"任意中文输入"就付 6.43 MB gzip（20.04 MB 原始）/ 裁剪 3.38 MB；
   预置句路径 **0 字节**（音素串预先算好放在 `sentences.json`，**11,556 B**）。
2. **数据体积和模型同量级**：中文词表 gzip **6.43 MB ≈ 0.92 × 模型 gzip 7.03 MB**（同口径）。
   所以静态站的下载预算不是"一个 8.46 MB 模型"，而是"模型 + 一份词典"。
3. **英文不需要 espeak wasm**：`en_g2p.json` 里已经**预计算**了 135,993 条 espeak 回退读音
   （构建期算好），因此浏览器里既没有 GPL 的 espeak-ng wasm，也不会因缺 spaCy 而崩
   （`misses = 0`，表外词按字母拼读并 warn，不静默丢词）——[browser-g2p-port §9](browser-g2p-port.md)。

---

## 4. 创建 / 发布静态 Space：命令、frontmatter、运行时拉模型、许可

### 4.1 命令（本机 `hf` **1.11.0** 实测 `--help`）

`hf repo` 在新版已被 `hf repos` 取代（实测提示 `Warning: hf repo is deprecated in favor of hf repos`），
两个名字当前都可用、参数相同（实测 `hf repos create --help`）：

```bash
# 0) 环境：镜像只读、xet 会卡死 —— 上传前必须做这两步
unset HF_ENDPOINT                 # 本机 ~/.zshrc 里是 https://hf-mirror.com（只读镜像，写不进去）
export HF_HUB_DISABLE_XET=1       # 官方 var：huggingface.co/docs/huggingface_hub/package_reference/environment_variables
export HF_TOKEN=hf_xxx            # 或先 hf auth login

# 1) 建仓库（静态 Space，不需要付费计划）
hf repos create greenerdalii/paradee-zh-demo --type space --space-sdk static
#   旧写法等价：hf repo create greenerdalii/paradee-zh-demo --type space --space-sdk static
#   可选：--public / --private / --protected（protected = 源码私有但页面公开）

# 2) 上传现成产物（单 commit；11 个文件，53,263,368 B）
hf upload greenerdalii/paradee-zh-demo out/demo --type space \
  --commit-message "static space: browser demo (onnx 8.46 MB + ORT wasm + JS G2P)"
```

`--space-sdk` 实测帮助原文：「Hugging Face Spaces SDK type. **Required** when `--type` is set to 'space'」。
上传后页面地址 `https://huggingface.co/spaces/greenerdalii/paradee-zh-demo`，
直连/嵌入地址 `https://greenerdalii-paradee-zh-demo.hf.space`
（子域名规则：[Embed your Space](https://huggingface.co/docs/hub/spaces-embed)）。

### 4.2 `README.md` frontmatter（可直接用）

```yaml
---
title: Paradee-zh 8M Bilingual TTS
emoji: 🗣️
colorFrom: indigo
colorTo: purple
sdk: static
app_file: index.html          # 仓库根的 index.html
header: mini                  # 全屏 + 迷你头，适合演示页
pinned: false
license: apache-2.0
short_description: 8M int8 ONNX bilingual (zh/en) TTS running fully in your browser
models:
  - greenerdalii/paradee-zh-8m-bilingual
disable_embedding: false      # 要嵌到 GitHub Pages 就保持 false（默认）
custom_headers:               # 只有这三个 header 允许，且必须全小写
  cross-origin-embedder-policy: require-corp
  cross-origin-opener-policy: same-origin
  cross-origin-resource-policy: cross-origin
---
```

字段依据：[spaces-config-reference](https://huggingface.co/docs/hub/spaces-config-reference)
（`title/emoji/colorFrom/colorTo/sdk/app_file/header/pinned/license/models/disable_embedding/custom_headers`
全部在该页）；`header: mini` 与 `models:` 的用法也见于可用的静态标杆
（`webml-community/kokoro-web` 的 README frontmatter 实测内容）。

### 4.3 运行时从 model repo 拉模型：**可以**，但建议复制进 Space

**CORS 实测**（2026-12-03）：

```bash
curl -sSI -H 'Origin: https://foo-bar.static.hf.space' \
  https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual/resolve/main/paradee_int8.onnx
# HTTP/2 302
# access-control-allow-origin: https://foo-bar.static.hf.space   ← 回显请求方 Origin
# vary: Origin, Accept
# location: https://us.aws.cdn.hf.co/xet-bridge-us/...（带签名）
```

跟随重定向后的 CDN 响应：`access-control-allow-origin: *`、`content-length: 8462409`、
`accept-ranges: bytes`。⇒ **浏览器 `fetch()` 跨域取这个文件是允许的**（302 那一跳也回显 Origin，
不会被 CORS 预检挡掉）。COEP `require-corp` 也不影响：`fetch()` 是 CORS 模式请求，成功即满足 COEP。

**两条路对比**：

| | A. 复制进 Space 仓库 | B. 运行时 `fetch` resolve URL |
|---|---|---|
| 上传体积 | +8,462,409 B（≈13 min @11 KB/s） | 0 |
| 依赖 | 只有自己的 CDN | model repo + xet CDN + CORS + 速率限制（实测响应头 `ratelimit: resolvers; q=3000; w=300`） |
| 版本一致 | 上传即钉死（可写 `VERSION.txt` / 哈希） | 需自己钉 commit（`resolve/<commit>/…`） |
| 适用 | **推荐**（首屏稳定性优先） | 想省 8.46 MB 上传时；折中做法：两处都留，页面优先本地、失败回落 CDN |

无论选哪条，frontmatter 的 `models:` 都建议写上——它让 Space 页面出现模型卡入口，
也让"这个 demo 用的是哪个模型"可追溯。

### 4.4 许可与合规

| 对象 | 状态 | 动作 |
|---|---|---|
| 权重 + 运行时 | **Apache-2.0**（`LICENSE`；`release/README.md` 的 `license: apache-2.0`） | Space frontmatter 写 `license: apache-2.0`，页面内链接 `LICENSE` |
| G2P 数据表（本项目自己生成，不发上游源码） | 派生自 pypinyin / pypinyin-dict（**MIT**）、jieba（**MIT**）、misaki（**Apache-2.0**） | **必须随包带上游 notice**（`THIRD_PARTY_LICENSES.md` 已有口径；`scripts/browser_g2p/README.md` "Data licensing" 同口径） |
| espeak-ng | **GPL-3.0**，**不打包**（英文读音在构建期预计算成表） | 保持现状；不要往 Space 塞 espeak wasm |
| 上游 Kokoro 教师 | Apache-2.0 | 已在 `NOTICE` / 模型卡注明 |
| 内容标识（面向大陆用户） | 《人工智能生成合成内容标识办法》2025-09-01 施行 | 播放器旁常驻「AI 合成语音」标识（browser-deployment §6 已有此条） |

---

## 5. 其他形态对比

| 形态 | 免费账户能建吗 | 成本 | 冷启动 | 最大风险 |
|---|---|---|---|---|
| **静态 WASM Space**（推荐） | ✅ 能（static 免费，无付费计划） | **$0**（无算力） | **无平台冷启动**（纯 CDN；首句是本地 wasm 编译 ~6.6 s，§2.4） | 不压缩 ⇒ 首屏 43.6–53.3 MB 原始字节；单线程性能 ≈ 原生 0.38× |
| **Gradio（CPU basic）** | ❌ **不能**。官方：「creating a Space that runs on compute (Gradio or Docker) **requires a paid plan**」；免费个人账户只有 **2 个 ZeroGPU** 名额 | 若升级：Space 本身 CPU basic $0，但账户需 PRO | 免费硬件 **48 h 无访问即睡眠**，访客要等容器重启（启动超时上限 30 min，实际数十秒） | 要多维护一层 Python 后端（torch/onnxruntime 装包）、每句一次 RTT；且与"纯前端无后端"的立项前提冲突 |
| **Docker Space** | ❌ 同上（需付费计划） | 同上 | 同上，且镜像构建更慢 | 最重的一条路；唯一好处是能塞任意二进制（我们不需要） |
| **iframe 嵌进 GitHub Pages** | — | **$0**（Pages 免费） | 依赖 Space 侧 | ① 嵌 `huggingface.co/spaces/...` **不行**：实测该 URL 返回 `x-frame-options: DENY`；要嵌必须用 `https://<subdomain>.hf.space`（官方 embed 文档也是这么写）。② **Pages 不能设响应头** ⇒ 父页面没有 COOP/COEP ⇒ iframe 内拿不到 `crossOriginIsolated`（规范要求**顶层文档**同时具备 COOP `same-origin` + COEP `require-corp`，[MDN](https://developer.mozilla.org/en-US/docs/Web/API/Window/crossOriginIsolated)）⇒ **嵌入版只能单线程**（**未实测**，建 Space 违反本次只读约束） |

**结论**：静态 Space 是唯一"免费 + 无后端 + 平台不睡"的组合；iframe 只适合"想在 GitHub Pages 留个入口"，
且要接受单线程。想两全（Pages 有站点 + Space 能多线程）：**Pages 放按钮 → 新标签页直开
`https://<subdomain>.hf.space`**（新标签页是顶层文档，隔离生效）。

---

## 6. 最小可行路径 + 体积/上传耗时 + 坑

### 6.1 三步（零代码改造）

```bash
# ① 产物已存在（53,263,368 B）。若不在，重建：
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
$PY scripts/browser_g2p/build_data.py && $PY scripts/browser_g2p/build_en_data.py
$PY scripts/build_web_demo.py                 # → out/demo/
$PY scripts/build_web_demo.py --verify        # 6 项全 PASS 才继续

# ② 写 out/demo/README.md（frontmatter 见 §4.2）——唯一新增的文本文件

# ③ unset HF_ENDPOINT; HF_HUB_DISABLE_XET=1; hf repos create …; hf upload …
```

### 6.2 体积与上传耗时（按 **11 KB/s** 保守估，= 11,264 B/s）

| 档 | 内容 | 字节 | 上传耗时 | 首屏原始字节 |
|---|---|---|---|---|
| **A′ 预置句档** | onnx + ORT wasm + 页面代码（不带 G2P 词表） | **23,439,351** | **≈35 min** | 23.4 MB |
| **A 全量档（推荐首发）** | A′ + 中文词表 20.04 MB + 英文表 9.68 MB + 两个 `*.mjs` | **53,263,368** | **≈79 min** | 43.6 MB（英文按需 +9.7） |
| A-裁剪 | A 的中文表换裁剪档（11.83 MB） | **45,053,306** | **≈67 min** | 35.4 MB |
| A-省模型 | A 但不传 onnx（运行时从 model repo 拉） | **44,800,959** | **≈66 min** | 43.6 MB（+8.46 从 HF CDN） |

单项：`onnx` 8,462,409（13 min）、`ort-wasm-simd-threaded.wasm` 14,848,852（22 min）、
中文 6 表 20,040,062（30 min）、`en_g2p.json` 9,680,040（14 min）。
**首次上传一次付清，之后改代码只是增量**（`hf upload` 走 git 增量，改前端只几 KB）。

### 6.3 坑清单（按踩到概率排序）

1. **忘了 `unset HF_ENDPOINT`** → 往 `hf-mirror.com` 写，报权限/404（镜像只读）。
2. **忘了 `HF_HUB_DISABLE_XET=1`** → 14.85 MB 的 wasm 走 xet，本机会**卡死**（不是报错，是挂住）。
3. **以为静态 Space 会 gzip** → 首屏实际 43.6 MB 原始；10 Mbps 弱网 ≈ **35 s**（假设 gzip 时是 8.7 s）。
4. **写了 `custom_headers` 但没开 COEP/COOP 却宣传"多线程"** → 静默退单线程（慢 2.6–3.0×）；
   页面必须断言 `crossOriginIsolated` 并把线程数显示出来。
5. **开了 COEP 又引第三方资源**（字体/CDN 图标/统计）→ 直接被拦；全自托管。
6. **`.onnx` / `.wasm` 的 MIME**：静态站对这两个扩展名的 `content-type` **未实测**；好在 ORT 走
   `fetch → ArrayBuffer`，实测 `out/demo/ort/ort.wasm.min.js` 里 `instantiateStreaming` **0 次**
   （`ort-wasm-simd-threaded.mjs` 里 1 次且有回退）⇒ MIME 错也不会白屏，但上线后仍应 `curl -I` 核对。
7. **`disable_embedding` 与"想嵌 GitHub Pages"相反**：要嵌保持 `false`；不嵌设 `true`。
8. **把 `out/demo/paradee_int8.onnx` 换成别的版本** → 页面与模型卡/基准不一致；上传前对 sha256。
9. **中英双表都发**却只演示中文 → 白付 14 min 上传与 9.7 MB 首访；可后置或首发只带中文表。
10. **把 Space 当"唯一权威入口"**：免费公有存储是 best-effort、无 SLA；GitHub Pages + 模型 repo
    仍是权威源，Space 只是演示入口。

---

## 7. 复现（本文所有"实测"的入口；全程只读，不建 Space、不上传）

```bash
# 1) 官方事实：静态 Space 免费 / 无算力（原文）
curl -s https://raw.githubusercontent.com/huggingface/hub-docs/main/docs/hub/spaces-sdks-static.md | head -5
# 2) 配置参考（custom_headers / disable_embedding / app_file / sdk 枚举）
curl -s https://raw.githubusercontent.com/huggingface/hub-docs/main/docs/hub/spaces-config-reference.md | grep -A6 custom_headers
# 3) 硬件与睡眠（48 h 只针对跑硬件的 Space）
curl -s https://raw.githubusercontent.com/huggingface/hub-docs/main/docs/hub/spaces-gpus.md | grep -E '48|cpu-basic|Static Spaces'
# 4) 仓库/文件上限（500 GB 硬上限、100k 文件）
curl -s https://raw.githubusercontent.com/huggingface/hub-docs/main/docs/hub/storage-limits.md | sed -n '/Repository limitations/,/Number of commits/p'
# 5) 实测：静态 Space 无容器（hardware.current = null）
curl -s https://huggingface.co/api/spaces/webml-community/kokoro-web | jq '.sdk,.runtime,.likes'
# 6) 实测：COOP/COEP 由 custom_headers 生效（有 vs 无 两组对照）
curl -sSI https://webml-community-kokoro-web.static.hf.space/index.html | grep -i cross-origin
curl -sSI https://gnumanth-sushrota-sanskrit-asr-onnx.static.hf.space/index.html | grep -i cross-origin
# 7) 实测：静态 Space 不压缩
curl -sS -D - -o /dev/null -H 'Accept-Encoding: gzip, br' \
  https://webml-community-kokoro-web.static.hf.space/assets/index-DuLDES7z.js | grep -i 'content-'
# 8) 实测：模型 resolve URL 的 CORS（回显 Origin + CDN ACAO:*）
curl -sSI -H 'Origin: https://foo.example' \
  https://huggingface.co/greenerdalii/paradee-zh-8m-bilingual/resolve/main/paradee_int8.onnx | grep -i access-control
# 9) 本机产物与字节口径
find out/demo -type f -exec stat -f '%z %N' {} \; | sort -rn | head
find out/demo -type f -exec stat -f '%z' {} \; | awk '{s+=$1} END {print s" B", s/1048576" MiB"}'
# 10) onnxruntime-web 版本
npm view onnxruntime-web version dist-tags
# 11) hf CLI 语法（1.11.0）
hf repos create --help | head -20;  hf upload --help | head -12
```

---

## 8. 未验证 / 明确不声称

1. **`.onnx` / `.wasm` 在 HF 静态 Space 上的 `content-type`**：未实测（要建 Space 才能测，本次只读约束下不做）。
   已确认的是：**不压缩**、`access-control-allow-origin: *`、有 `etag`、**没有 `cache-control`**
   （⇒ 复访是否 304 未测）。
2. **iframe 内 `crossOriginIsolated`**：按规范推断为 false（需顶层文档 COOP+COEP），**未在真机 iframe 读值**。
3. **静态 Space 上的真实 RTF**：现有 1.6× 冷 / 13.5× 热是"本机 Chrome、1 线程、`http.server`"实测；
   HF CDN 上的首次编译/预热、以及 COEP 生效后的多线程档都**未测**。
4. **上传耗时实测**：一律按题目给的 11 KB/s 保守估算；关掉 xet 后的真实带宽**未测**。
5. **HF 免费额度政策的稳定性**：静态 Space 免费是当前文档口径，平台可改，不作 SLA。
6. **Gradio/Docker 的付费门槛**：官方写"requires a paid plan"，本次未验证（不碰付费路径）。

---

## 附录：本文引用的官方 URL

| 主题 | URL |
|---|---|
| SDK 三种 + 全部 frontmatter 字段（含 `custom_headers` / `disable_embedding` / `app_file` / `app_build_command`） | https://huggingface.co/docs/hub/spaces-config-reference |
| 静态 Space 免费、不跑计算、可加构建步骤 | https://huggingface.co/docs/hub/spaces-sdks-static |
| Space 总览（SDK 选择、16 GB/2 vCPU/50 GB、生命周期） | https://huggingface.co/docs/hub/spaces-overview |
| 硬件与价格表 + 睡眠 48 h + 免费账户建 Gradio/Docker 需付费计划 | https://huggingface.co/docs/hub/spaces-gpus |
| 存储额度、单文件 500 GB 硬上限、100k 文件 / 10k 目录建议 | https://huggingface.co/docs/hub/storage-limits |
| iframe 嵌入（`https://<subdomain>.hf.space`） | https://huggingface.co/docs/hub/spaces-embed |
| `HF_HUB_DISABLE_XET` 等环境变量 | https://huggingface.co/docs/huggingface_hub/package_reference/environment_variables |
| ORT Web：`env.wasm.numThreads` / `wasmPaths` / `executionProviders` | https://onnxruntime.ai/docs/tutorials/web/env-flags-and-session-options.html |
| ORT Web：WebGPU EP 用法 | https://onnxruntime.ai/docs/tutorials/web/ep-webgpu.html |
| ORT Web 快速开始（条件导入 wasm/webgpu） | https://onnxruntime.ai/docs/get-started/with-javascript/web.html |
| `crossOriginIsolated`（顶层文档需 COOP+COEP） | https://developer.mozilla.org/en-US/docs/Web/API/Window/crossOriginIsolated |
| 同项目浏览器侧细节（算子覆盖 / 体积 / COOP-COEP 代价 / 验收） | [browser-deployment](browser-deployment.md) |
| 同项目 G2P 移植与一致性门 | [browser-g2p-port](browser-g2p-port.md) |

---

## 7. 实施记录（2026-12-04）：`--gzip` 与静态 Space 落地

§1–§6 是 2026-12-03 的调研；这一节是照调研结论实施后的实测读数。

### 7.1 做了什么

| 件 | 位置 | 说明 |
|---|---|---|
| 构建开关 | `scripts/build_web_demo.py --gzip` | 9 个体积大头文件额外压一份 `gz/<path>.gz` + `gz/manifest.json`（`gzip.compress(..., mtime=0)`，字节可复现）；默认构建路径逐字节不变 |
| 只发压缩件的载荷 | `--prune-raw` | 压完删掉裸文件，得到给静态托管的载荷；与 `--verify` 互斥（Node 校验要读裸文件），代码里直接拒绝 |
| 页面加载器 | `demo/core.mjs::createAssetLoader` | 没有 manifest ⇒ 原有裸文件路径（默认）；有 ⇒ `fetch('.gz')` → `DecompressionStream` → 长度 + sha256 校验 |
| wasm 直喂 | `demo/app.js` | ORT 1.31 的 dist 支持 `env.wasm.wasmBinary`（在压缩包源码里确认过分支），解压后直接给字节，**绕过 ORT 自己抓 14.85 MB 裸 wasm** |
| 词表加载 | `g2p.mjs::fetchG2PData(…, fetchAsset)` / `en_g2p.mjs::fetchEnG2PData(…, fetchAsset)` | 页面把 `g2p/data/<name>` 交给同一个加载器；Node 路径不受影响 |
| 门 | `--verify` 新增 **p7 COMPRESSED** | 逐行 gunzip + sha256 + 与盘上裸文件逐字节比较；断言 `.gz` 首屏 < 16 MB；裸构建下打印 `no gz/manifest.json` 并 PASS |
| Space 组装 | `scripts/build_space.py` | 调 `build_web_demo.py --gzip --prune-raw`，断言必需文件齐全、没有裸副本残留、无 junk、载荷 < 25 MB，再复制 `release/space/README.md`（front matter：`sdk: static` + `custom_headers`） |

### 7.2 实测数字（对照 §0 的估算）

| 口径 | 2026-12-03 估算 | 2026-12-04 实测 | 说明 |
|---|---|---|---|
| 首屏原始字节 | 43.6 MB | **23.44 MB** | 模型 + wasm + 页面；词表本来按需（估算里含了中文词表） |
| 首屏 `.gz` 模式 | 13 MB（估） | **10.88 MB** | 正好落在服务端 gzip 的 10.87 MB 档位 |
| 全量载荷 | 53.26 MB / 11 文件 | **20.07 MB / 21 文件** | `--gzip --prune-raw` |
| 9 个 `.gz` 文件 | — | 53.0 MB → **19.8 MB** | |
| 模型加载耗时 | — | 738 ms（裸） vs **746 ms**（.gz） | 解压 + sha256 合计 ≈ **8 ms** |

### 7.3 等价性证据（headless Chrome + CDP）

方法：`node .tmp/e2e/cdp_test.mjs <url> 9333`（Chrome 158 headless，`Network.setCacheDisabled(true)`，
每次新开 target）；**同一棵 `out/demo` 树**，只切换 `gz/manifest.json` 的有无，因此两次跑的是同一批字节。

| 用例 | 裸文件模式 | `.gz` 模式 | 结论 |
|---|---|---|---|
| 预置句「日常中文」 | `waveHash 2239433380`，104,400 样本 | `waveHash 2239433380`，104,400 样本 | **逐字节相同** |
| 输入框混读句「这个 PR 我下午再 review 一下。」 | `waveHash 722667308`，81,000 样本 | `waveHash 722667308`，81,000 样本 | **逐字节相同**（中英两套词表都走 `.gz`） |
| 隔离环境（COOP/COEP，4 线程）下的预置句 | — | `waveHash 3942685286` | 与单线程**不同**，见 §7.4-2 |

### 7.4 两个新坑（本次踩到并已绕开）

1. **`hf upload --repo-type space` 在免费账户上 402。** 上传时 CLI 会再发一次
   `POST /api/repos/create`，且**不带 `space_sdk`** ⇒ 服务端按 Gradio/Docker 处理 ⇒
   `402 Payment Required`（"hosting Gradio and Docker Spaces on free cpu-basic requires a PRO"）。
   而 `hf repo create <id> --type space --space-sdk static` 是成功的。可行路径：先建仓（`--space-sdk static`），
   再用 **git push** `https://<user>:<token>@huggingface.co/spaces/<id>` 上传。
   附带：`git -c http.extraHeader="Authorization: Bearer …"` 这种写法 HF 不认（`Invalid username or password`），
   必须走 URL 里的 basic auth。
2. **线程数会改变波形。** 同句、同 seed、同样本数：单线程 `waveHash 2239433380`，4 线程 `3942685286`。
   原因是 wasm 线程化的归约顺序不同。所以「同一请求逐字节相同」只能在**同一配置**内声称；
   Space 因为开了 COOP/COEP 是多线程的，与本地单线程页面**不能**做逐字节 A/B（要 A/B 就固定线程数）。


### 7.5 线上验证（2026-12-04 11:15，`https://greenerdalii-paradee-zh-demo.static.hf.space`）

| 项 | 结果 |
|---|---|
| Space 状态 | `sdk: static`、`stage: RUNNING`、`hardware.current: null`（不占算力、没有可休眠的容器） |
| 首屏 headers | `cross-origin-opener-policy: same-origin` + `cross-origin-embedder-policy: require-corp` ⇒ `crossOriginIsolated`（`custom_headers` 生效） |
| 索引页 | 200，`content-length 6652`（与本地 `index.html` 同尺寸） |
| `.gz` 文件 | `gz/paradee_int8.onnx.gz` 200，7,030,370 B，sha256 与本地**逐字节相同** |
| 裸文件 | `paradee_int8.onnx` → **404**（已 prune；页面必须走 `.gz`，这是对加载器的强约束测试） |
| 页面自检（headless Chrome + CDP） | `ver` 行显示「.gz 预压缩」；预置句 `waveHash 3942685286`（4 线程值）；输入框混读句 `waveHash 272775085`；**零 console error** |
| 冷启动耗时（本机→HF CDN 测） | 模型 28.9 s、首次混读输入的词表 45.7 s |

⚠️ 那两个几十秒是**链路**数字（本机到 HF CDN 约 300–400 KB/s），不是页面的计算开销：同一份载荷在本机
HTTP 服务上是模型 **746 ms**、词表 **1.15 s**、合成 **0.2–0.35 s/句**。CDN 预热后首屏会显著更快。

**结论**：B（`.gz` 方案）与 A（静态 Space）都已落地并有线上证据；`sdk: static` 在免费账户上确实不需要付费计划。


### 7.6 嵌入页缺陷与修复（2026-12-04 12:10–13:00）：被父页 COEP 拦死

**症状**（用户报"Space 打不开、载不进去"）：直接开 `https://greenerdalii-paradee-zh-demo.static.hf.space/`
在 headless Chrome 里一切正常（零 console error、`waveHash 3942685286`），但开
`https://huggingface.co/spaces/greenerdalii/paradee-zh-demo` 是空白页。

**根因**（CDP 抓到的第一手证据）：父页 `huggingface.co` 自己发 `cross-origin-embedder-policy: require-corp`，
而跨源 iframe 的**文档**必须自带 `Cross-Origin-Resource-Policy`，否则整份文档被 COEP 丢弃：

```
net::ERR_BLOCKED_BY_RESPONSE.NotSameOriginAfterDefaultedToSameOriginByCoep
corp-not-same-origin-after-defaulted-to-same-origin-by-coep   type=Document
```

也就是说：`custom_headers` 只写 COEP + COOP 只解决"直接访问"；要能被 `huggingface.co/spaces` **嵌进去**，
还缺第三条 **`cross-origin-resource-policy: cross-origin`**。（HF 侧已经放行：父页响应带
`permissions-policy: cross-origin-isolated=(self "https://<space>.static.hf.space")`，所以补上 CORP 后 iframe
既能加载、又真的拿到 `crossOriginIsolated`。）

**修复两处**：
1. `release/space/README.md` 的 `custom_headers` 补 `cross-origin-resource-policy: cross-origin`
   ——静态 Space 允许的自定义 header 就是这三条。
2. `demo/app.js`：`numThreads` 由 `window.crossOriginIsolated` 决定，**拿不到隔离就退单线程并在状态栏写明**，
   而不是让 `InferenceSession.create` 抛错。这样任何不带 COOP/COEP 的静态托管（`python -m http.server`、
   会剥头的 CDN）也能跑。
3. 新增门：`scripts/build_space.py` 断言卡片 front matter 含三条 header，且 `app.js` 含 `crossOriginIsolated` 回退。

**修复后实测**（同一台机、Chrome 158 headless、CDP 从 OOPIF target 里读 `window.__demo`）：

| 场景 | `crossOriginIsolated` | 线程 | 模型加载 | 预置句「日常中文」 | 结论 |
|---|---|---|---|---|---|
| **`huggingface.co/spaces/...`（嵌入 iframe）** | **true** | **4** | 5,252 ms（冷缓存、走 CDN） | 211 ms / 4.35 s ⇒ **20.6×**，`waveHash 3942685286`，零 error | **可用** |
| 直接访问 `.static.hf.space` | true | 4 | 6,580 ms | 191 ms ⇒ 22.8×，同 hash | 可用（本来就可） |
| 裸 `python -m http.server`（零 header） | **false** | **1** | 705 ms（本机） | 337 ms ⇒ 12.9×，`waveHash 2239433380` | **可用**（修复前会直接抛错） |

⚠️ 嵌入页那次 CDP 里还有两条 `type=Script` 的同一 COEP 拦截，来源是**父页自己的第三方脚本**
（Stripe），不是本 Space；判断归属要看 `sessionId`/frame，不要一看到 COEP 就以为是自己。

**顺带更正 §7.4-1**：最终可用的上传路径不是 `git push`，而是 **`HfApi.upload_folder`**——
`hf upload --repo-type space` 与 `hf repo create --exist-ok` 都会重发 `POST /api/repos/create`，
在**已存在**的静态 Space 上照样 402（CLI 不带 `space_sdk`）。`scripts/build_space.py --upload` 现在先
`repo_info` 判存在性，再 `upload_folder`，不再走 CLI。



### 7.7 模型页为什么不显示这个 Space —— 关联写在 **Space 卡片**上（2026-12-04 16:00）

**现象**（用户提问）：别的 HF 模型页会显示"Spaces using this model"，我们的模型页侧栏没有。

**机制**：那个面板来自 **Space 卡片的 `models:` 字段**，不是模型卡里的任何链接。HF 在服务端把
Space 的 `cardData.models` 反查成 `LinkedSpaceList`（模型页 HTML 里能看到
`data-target="LinkedSpaceList"` 与 `"linkedSpaces":[{"id":"greenerdalii/paradee-zh-demo","running":true}]`）。
模型卡就算贴十条 Space 链接，也只会是正文里的链接，不会生成面板。

**修复**：`release/space/README.md` 的 front matter 加

```yaml
models:
  - greenerdalii/paradee-zh-8m-bilingual
```

并在 `scripts/build_space.py` 的卡片门里加这条断言（少它不会有任何报错，只是面板不出现——典型的静默失败）。

**验证**（2026-12-04 16:05）：模型页 HTML 出现 `Spaces using greenerdalii/paradee-zh-8m-bilingual`，
`linkedSpaces` 只有一项且 `running: true`；页面截图见交接记录。

### 7.8 双向互链：Pages ⇄ Space（2026-12-04 16:10）

| 方向 | 位置 | 内容 |
|---|---|---|
| **Pages → Space** | `docs/presentations` 头部（14 页统一） | 绿色胶囊 **▶ Listen**（EN）/ **▶ 直接听**（中文），链接到 Space |
| | 页脚 "The project" / 「项目」 | ▶ Hear it in a browser (Space) · Model card on Hugging Face |
| **Space → Pages** | Space 页面页脚（`demo/index.html`） | 本页（HF Space）· 图解导览（中英七章）· 模型卡 · 源码与文档 |
| | Space 卡片正文 | Model card / Source, docs and benchmarks / Illustrated guide 三行 |

**站点仍然离线**：`check_presentations.py` 原本"任何 `http(s)` URL 都算违规"，会把外链一起判死。
改成**按用途判**：资源（`src=` / `@import` / `url()`）一律禁外链；`<a href>` 只允许
`site_lib.EXTERNAL_LINKS` 里声明的两个目标（Space + 模型卡），且**每页都必须带 Space 链接**（防止 CTA 被改没了），
其他外链直接 FAIL。负向测试：往 `index.html` 注入一条 `https://example.com/tracker` ⇒ 立刻
`undeclared external link` + `stale page` 两条 FAIL；还原后 OK。

