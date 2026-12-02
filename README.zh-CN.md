# Paradee-zh：8M 中英双语 TTS 蒸馏

> 在本机（Apple M1 Pro / 32 GB）用 Paradee 的两半解耦蒸馏，把 Kokoro 系教师蒸馏成 **8M 参数、int8 单文件 8.46 MB、中英双语（含句内混读）** 的端侧 TTS。
>
> **English**: [README.md](README.md) ｜ 中文文档：[部署](docs/zh-CN/deployment.md) · [贡献](CONTRIBUTING.zh-CN.md) · [文档索引](docs/README.md)

| 项 | 值 |
|---|---|
| 交付物 | **v1.2.1**（当前）：`models/paradee_zh_en_v1.2.1/` = `paradee_int8.onnx` **8.46 MB**（8,462,409 B，sha256 `1edd554d…2013c9a3`，**与 v1.2 逐字节相同**）+ `config.json` + `scripts/paradee_zh.py`（运行时）；参数 7.885M；基准 `baseline/v1.2.1_manifest.json`。<br>**v1.2**（权重质量版本）：`models/paradee_zh_en_v1.2/`（int8 + fp32 34.78 MB），基准 `baseline/v1.2_manifest.json`。**v1.1 / v1.1.1**：`models/paradee_zh_en_v1.1/`（8,462,409 B / sha256 `0a90be7c…4cd0d9`，v1.1.1 = 同一文件 + 读音前端）。v1.0 仍在 `models/paradee_zh_en/`（冻结、未改） |
| 状态 | **v1.2.1 已发布**（2026-11-25）：**权重与 v1.2 逐字节相同，只改运行时**——① 惰性英文前端（纯中文峰值 **953 → 567 MB**、算音素 **5.8 → 1.3 s**、音素串逐字相同）；② **接缝/句间死气**（长句接缝 **810 → 150 ms**、句间 **0.76–0.94 s → 290 ms**、死气 **15.5 → 8.19 %**，语音样本逐样本不变）；③ **前端容错 strict/tolerant**（strict 仍默认，tolerant 31/31 不崩、24k 语料 0 句被改写）。交付目录 **8.1 MB**、`verify_artifact` **6/6 PASS**、RTF **1T 37.3× / 2T 54.5×**。见 [runtime-join-tolerance](reference/research/runtime-join-tolerance.md)。<br>**v1.2**（2026-11-17，`baseline/v1.2_manifest.json`，supersedes v1.1.1）：**只换文本端权重**（三声修复语料 replan-v3 重训 2000 步 + onset 帧加权，解码器与 v1.1 完全相同）。三声被判成四声的比例（L0-v2，**三档口径全同向**）zh **17.90 % → 5.79 %**、cs 15.18 % → 8.31 %；渲染波形侧 zh 2.28 % → 0.97 %；CER zh 8.67 → **8.44 %**（en/cs 各 +0.41/+0.32 pp，CI 全含 0）；UTMOS zh −0.0150（CI 含 0）；CAM++ zh 0.9445；体积/结构/音色**不变**，RTF **1T 35.3× / 2T 53.2×**（与 v1.1 同会话交替实测 35.1/53.3 ⇒ 差在散布内；图拓扑逐节点相同）。**口径诚实**：这是**读音正确率**版本，**不是"更好听"版本**——预注册的可听性判据（8 句里 ≥6 判更好）实测 **2–3/8 未达到**，耳朵 3 包 24 句**0 句更差**；见 [v12-release](reference/research/v12-release.md)。<br>**音质改进线已于 2026-11-17 关闭**（实测：0.02 分档是混合结果、不是稳定可辨；剩余办法的预期幅度 ≤0.05 分，与这个量级同档） ⇒ **v1.2 是最后一个「质量」版本**；后续工作转工程与产品面，见 [ROADMAP](ROADMAP.md) 与 [audibility-thresholds](reference/research/audibility-thresholds.md)；工程/产品面这三条已在 **v1.2.1** 落地（惰性前端 / 接缝死气 / 前端容错）；底稿 [product-levers](reference/research/product-levers.md)。<br>**v1.1.1**（2026-11-16 15:10，权重同 v1.1）：读音前端 B1，**默认关**（`PARADEE_ZH_READING_REV=1 PARADEE_B1=1`）→ 表面读音 76.89 % → **95.15 %**，见 [v111-release](reference/research/v111-release.md)。<br>**v1.1 本体**：主音色换 zf_023（人耳判定更清晰自然，en 不可分），CER 全线更好（cs 混读 −2.46 pp）、DTW 1.075→1.020、CAM++ 0.9493；**已知 trade-off：UTMOS zh −0.132**（无可测声学成因，见 [v11-g3-result](reference/research/v11-g3-result.md)）。 |
| 音色 | 2 行 style：`af_heart`（en，行 0）/ `zf_023`（zh，行 1）；`voice=` 也收逻辑标签 `zh`/`cs`/`en` |
| 词表 | 沿用 `Kokoro-82M-v1.1-zh` 的 178 槽位（中英共用，无并集） |
| 上游 | [sahilmahendrakar/paradee](https://github.com/sahilmahendrakar/paradee) v1.3 + [hexgrad/Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh)（均 Apache-2.0） |

## 现在能干什么

- 一个 int8 ONNX 出一段音频，**端侧实时**（门 1T ≥25× / 2T ≥40×，实测值见 [ROADMAP §4](ROADMAP.md#gates)）。
- 中英混读不丢英文词（推理期 OOV 直接抛 `OOVError`，不静默丢字）；长句按音素切块，不截断。
- 可懂度与教师同级、混读好于教师；**中文自然度仍低于教师 0.38 MOS**（3.57 vs 3.95，`out/eval/g3_v12`；教师是上限）。数字与口径 → [reference/research/README.md](reference/research/README.md)。
- 每份产物都过同一套门：`bash scripts/run_m6_export.sh`（体积 ≤9 MB → G4 金句 → G4 G2P 一致性 → RTF）。
## 产物在哪

- `models/paradee_zh_en/`：交付 ONNX（int8 + fp32）与 `config.json`；`checkpoints/`：文本端 + 解码器 stage1/2（stage 3 已否证）。
- `checkpoints/baseline_v1.{0,1,1.1,1.2}/` + `baseline/`：只读基准（权重 + 产物 + 报告 + 哈希 + 替换规则；**v1.0 / v1.1 / v1.1.1 / v1.2 都在，禁止原地覆盖**）；`out/eval/*/`：各门评测集与 `report.{md,json}`。
- `out/listen/`、`out/voice_screen*/`：试听包与音色选型证据。
- **发布**：`release/` 是 HuggingFace 发布源（model card / example / self-check / samples.json）；
  `python scripts/build_hf_release.py` 在 `out/hf_release/` 组装出自检通过的发布目录（含 SHA256SUMS）。
## 怎么跑一次

```bash
export HF_HUB_OFFLINE=1                       # 理由见 AGENTS §4
PY=vendor/paradee/training/.venv/bin/python   # 训练/评测环境（torch 2.14.0）
bash scripts/run_m2_corpus.sh                 # 1) 语料（≈3.7 h，4 进程 × 2 线程）
bash scripts/run_m2_m3_chain.sh               # 2) 归并 → G0b → M3 文本端
bash scripts/run_g1_then_m4.sh                # 3) G1 → M4 解码器两阶段 → G2
bash scripts/run_g3_eval.sh                   # 4) G3 全指标 + 试听包
bash scripts/run_m6_export.sh                 # 5) 导出 + 四道门（交付用）
```

## 端侧用法

> **读音前端（v1.1.1 起，默认关）**：下面这段代码**不设环境变量时，v1.2 与 v1.1 的行为完全相同**（v1.2 只换文本端权重，前端代码一字未动）。
> 要启用 B1 读音层（+ 配套的 R8 层），在**进程环境**里同时设置两个变量——缺一个会让 G4 G2P 门按设计 FAIL（训练侧与部署侧必须同源）：
> ```bash
> PARADEE_ZH_READING_REV=1 PARADEE_B1=1 python your_app.py    # 两个一起开
> # 不设这两个变量 ⇒ 前端行为与 v1.1 完全相同（模型权重是 v1.2 的）
> ```

```python
import sys; sys.path.insert(0, "scripts")
from paradee_zh import ParadeeZhEn
tts = ParadeeZhEn("models/paradee_zh_en_v1.2.1/paradee_int8.onnx", "models/paradee_zh_en_v1.2.1/config.json")
tts("今天天气很好，我们一起去公园散步吧。", voice="zh")
tts("这个 PR 我下午再 review 一下。", voice="zh")                        # 句内混读
wav, words = tts.with_timestamps("hello there", voice="en")            # 词级时间戳
```

运行期依赖 `onnxruntime` + `misaki` + `spacy`（英文 G2P）+ `espeakng-loader`；**不需要 torch、不需要 GPU**（默认 `.[zh,en]` 不装 torch，英文路径也用不到；`en-full` 才保留重栈）。**完整部署说明（依赖版本、接口表、内存分解、常见错误、自检、契约）→ [docs/zh-CN/deployment.md](docs/zh-CN/deployment.md)**。重建环境（上游 clone、`uv sync`、评测权重）→ [AGENTS §4](AGENTS.md#env)。

## 文档地图（每份只有一个职责；动手前必读 [硬约束](AGENTS.md#invariants) / [脚本清单](AGENTS.md#scripts-list) / [坑](AGENTS.md#pitfalls)）

| 文件 | 只回答 | 何时读 |
|---|---|---|
| [README.md](README.md) + [docs/en/](docs/en/) | **英文默认入口**：5 分钟 quickstart、API、部署、FAQ（面向国际读者；`README.md` 是默认首页，本文件是中文版） | 对外介绍 / 英文用户 |
| [docs/README.md](docs/README.md) | **文档总索引**：用户文档（英）与工程文档（中）分流，一次找齐 | 第一次读 / 找不到某份文档时 |
| [release/benchmarks/README.md](release/benchmarks/README.md) | **固定公开评测集**（400 句，原创、Apache-2.0）+ **横向基线表**（本模型 / Kokoro 教师组合 / Piper / MeloTTS / PrimeTTS 同机同集，含**参数·权重·运行时·安装**四列体积）+ 测量契约 | 回答"为什么不用 Kokoro/Piper/MeloTTS"时 |
| [ROADMAP.md](ROADMAP.md) | 目标/阶段/**验收门**/当前进度/待决策/下一步 | 每次开工 |
| [AGENTS.md](AGENTS.md) | **怎么做、什么绝对不能做**（硬约束/环境/脚本/坑/纪律/最近 3 段状态） | 每次动手前 |
| [demo/README.md](demo/README.md) | **浏览器演示**：8.46 MB 模型在访客浏览器里跑（ORT Web / wasm）；点预置句，或**输入任意中英文**（中文 JS G2P 逐字符一致、+6.43 MB gzip；英文 99.5 % 字符一致、+2.58 MB gzip；按语言按需下载）；`--verify` 逐块断言 `durations` 与 Python 逐元素相同 | 想不装环境就听一段时 |
| [docs/zh-CN/deployment.md](docs/zh-CN/deployment.md) | **部署与运行**：交付哪几个文件、依赖版本、十行最小示例、接口表、**内存为什么是 567 MB 而不是 8.46 MB**（实测分解）、七类常见错误、自检四连、契约与限制 | 拿到模型要接进自己程序时 |
| [CHANGELOG.md](CHANGELOG.md) | **按版本**发生了什么（`0.0.1 → 0.1.0 → 0.2.0 → 0.3.0 → 0.4.0 → 1.0.0 → 1.1.0 → 1.1.1 → 1.2.0`，只追加） | 接手 / 复盘 |
| [CONTRIBUTING.md](CONTRIBUTING.md)（英）/ [CONTRIBUTING.zh-CN.md](CONTRIBUTING.zh-CN.md)（中） | 仓库**目录结构** + 一次改动怎么进仓库（提交前自查）+ 发布构建命令 | 加文件 / 提交前 |
| [release/README.md](release/README.md) | **HuggingFace 模型卡**（英文主 + 中文摘要）：用法/接口/评测表/占用/限制/许可/引用 | 对外发布 / 第一次拿到模型 |
| [reference/research/hf-release-readiness.md](reference/research/hf-release-readiness.md) | **发布就绪度审计**：模型/证据/打包/合规逐维评分 + P0/P1/P2 工作项与验收判据 | 发布前 / 排期 |
| [docs/presentations/index.html](docs/presentations/index.html) | **图解导览（7 章 × 中英双语，面向第一次来的读者）**：英文 [index.html](docs/presentations/index.html) / 中文 [zh-CN/index.html](docs/presentations/zh-CN/index.html)；：背景 → 模型结构 → 训练过程 → 指标对比 → 版本演进 → 局限与读数口径；每一章回答一个问题，每张图的数字都由 bench JSON 生成并带出处；生成而非手写；零外链、离线可读、支持深色模式与打印 | 想了解这个项目到底在做什么时看它 |
| [reference/research/README.md](reference/research/README.md) | **证据索引**：每个数字的出处与复现命令 | 质疑某结论时 |
| [reference/paradee_zh_en_feasibility_v2.md](reference/paradee_zh_en_feasibility_v2.md) | 为什么这么做（方案主文档，细节都在这里） | 设计 / 遇阻 |
| [baseline/README.md](baseline/README.md) | 当前最优基准与替换规则（只读） | 做任何优化前 |
