# 运行时瘦身改造评估方案：A（惰性前端）/ B（sherpa-onnx）/ C（自研薄 runner）（2026-11-18）

> 触发：用户 2026-11-17 问「运行时也太大了吧，像蚂蚁心脏拖恐龙身躯」。本文把三条路线的**范围、收益、成本、风险、选择条件**摆出来，供拍板。
> 只写有据可依的数字；凡未测的一律标「未实测」。地址：本文借 `product-levers.md §14`、`sherpa-onnx-feasibility.md`、`docs/zh-CN/deployment.md §5`。

## 1. 现状账目（单进程实测，`.tmp/bench/lever2/mem_breakdown.py`、`product_probe*.json`）

| 环节 | 增量 RSS | 主要是什么 |
|---|---|---|
| 起解释器 + `import paradee_zh`（numpy+ORT） | 47 MB | 运行时 |
| 建 ORT session（8.46 MB int8） | +59 | **模型全程只占这 59 MB（≈1 %）** |
| **建中文前端（`g2p('zf_023')`）** | **+605 → 712** | misaki.zh 基础 81 MB + **多音字短语表 ≈217 MB**（`pypinyin_dict` 11 个分片、411,957 条、每片 ~16–17 MB）+ **jieba 词典 ≈110 MB**（prefix dict 92 → posseg 128）|
| 第一次合成（4 s 中文） | +95 | 缓冲/arena |
| 再合成一句混读 | +2 | 已热 |

英文栈（只在需要时建）：`import misaki.en` **+192 MB**（顶层 `import spacy`，以及 misaki[en] 依赖 `spacy-curated-transformers` ⇒ `import spacy` 就把 torch 拉进来，实测 `'torch' in sys.modules == True`）；`en.G2P(trf=False)` 再 **+155 MB**（spacy 词性管线）⇒ 英文侧合计 ≈330–360 MB。
**纯 espeak 路线实测**：只用 `misaki.espeak.EspeakFallback` 出英文音素 **≈70 MB、torch 不导入、测试句输出逐字相同**（`'hello there'` → `'həlˈO ðˈɛɹ'`)；只有 'a' / 'I' 这类弱读词音素不同（espeak `ˈA` / `ˈI` vs spacy 链路 `ɐ` / `ˌI`）。

## 2. 为什么有这些脚手架：Kokoro 是「音素进、波形出」，不是端到端

- 我们的模型输入是 **178 槽位的音素 id**，不是文字。8M 参数无法学会「字→音素」，所以**前端从训练到部署都是必须的**。
- 其他常见端侧/大模型 TTS 的做法：ChatTTS、CosyVoice 系、GPT-SoVITS、Parler-TTS 等走**字符/拼音级词表 + 专用文本前端（规则+小词典）**，前端体量远小于我们的 410 MB 字典型方案；Kokoro 系选择音素级是为了训练数据效率与多语言一致性，代价就是外挂。
- 结论：这是 **Kokoro 架构属性，不是蒸馏的锅**。我们不换模型结构，前端就不能省——但**可以换形**（§4）。

## 3. 现状痛点排名（改哪一步最划算）

| 痛点 | 量 | 说明 |
|---|---|---|
| 英文栈白建（中文也付 330 MB） | −364 MB（953→589，**实测**） | 纯函数级问题，5 行改动 |
| 多音字短语表 217 MB（懒加载即可） | −180…217 MB（**估**） | 进程启动时才用到，可按首字符分片 `import` |
| jieba 词典 110 MB | −60…110 MB（**估**） | `jieba.posseg` 仅用于变调/多音字 POS；可用白名单小词典替代**但改读音**，风险高 |
| 英文栈替换为 espeak-only | −260 MB（仅对混读场景，**实测 70 MB**） | 零/小风险，但弱读词音素变 |

## 4. 三条路线

### 路线 A — 惰性前端（5 行）：不换任何部件
- **改动**：`scripts/paradee_zh.py` 的 `g2p()` 里 `from misaki import en, espeak` + 构造挪到惰性 callable；只有出现拉丁字母时才建。
- **收益**：纯中文首次出声 **6.4 s → 2.4 s**；峰值 **953 → 589 MB**；不导入 torch；**音素串逐字相同**（`product_probe4/6.json` 实测）。
- **代价/风险**：0 机时；混读首句 +1.5–3.5 s（**可预热**：`phonemize("预热。the.","zh")`）；`PARADEE_ZH_READING_REV/B1` 与惰性不冲突。回归门：G4 G2P（34 句）+ golden（34 句）。
- **工时**：**<1 天**（含门复跑）。**判定：无条件先做。**

### 路线 C — 自研薄 runner（不换模型、不重训，换前端形态）
分三个可独立合并的子步，按 ROI 排序：

**C1. 英文栈 → espeak-only**：用 `misaki.espeak.EspeakFallback` 直接出英文音素（70 MB 常驻）。
- 验证金句逐字一致（full-sentence 粒度已测过，'a'/'I' 弱读有差异）；**必须**跑 34 句 G2P 门 + cs 语料金标复核。
- 收益：混读会话 **≈−260 MB**；**工时 0.5–1 天**；风险 **低**（但弱读差异必须过金句门）。

**C2. 多音字短语表 → 懒加载**：`pypinyin_dict` 的 11 个分片按需 `import`/`dict` 加载（或直接用 pypinyin 的 lazy 入口）。
- 收益：峰值 **−180…217 MB**（估算）；**工时 0.5–1 天**；风险 **低**（读音不变，只是加载时机变了）；门：金句 + 515 条读音金标回归。

**C3. 中文字典减重**（改读音，高风险）：用约 2 MB 的 `lexicon-zh.txt` 式词典 + 单字 pypinyin 兜底、删 `large_pinyin`，或裁剪 jieba 为白名单。
- 收益：再 **−250…280 MB**；**工时 1–2 天**；**风险高**：读音会劣化（现行 B1 层靠这张表支撑 95.15% 准确率），必须重过 `g2p_consistency` + 34 句 + **515 条读音金标**。**不建议。**

### 路线 B — 借 sherpa-onnx（外部 C++ 运行时 + 词典前端）
见 [sherpa-onnx-feasibility](sherpa-onnx-feasibility.md)。要点：

**改造清单**（只导出、不重训、不动权重）：
1. 导出图改写：`voice` int64 → 外部 `style` float32 向量（我们两张 32/16 维 style 表拼成 48 维输入 + Slice）；**删掉** `noise` 第 4 输入（sherpa 只喂 3 个）；输入顺序改为 `[input_ids, style, speed]`；可选：`durations` 保留第二输出（sherpa 忽略）。
2. 写 ONNX metadata（`style_dim`/`n_speakers`/`sample_rate`/`voice`），≈几行。
3. 生成 `voices.bin`：2 音色 × 510 行 × 48/256 维（按 `max_token_len` 复制同一 style 行；≈196 KB）。
4. 中文前端换成 sherpa 的 `lexicon-zh.txt`（2.12 MB）+ jieba dict + `number-zh.fst`；英文用其 `lexicon-us-en.txt`。
5. 三道门复跑：34 句 G2P / 515 条读音金标 / 三档声调口径（**必须**，读音回退是本路线头号风险）。
6. 集成与部署：新产物形态 `paradee_onnx_48.onnx` + sherpa-onnx Python wheel 或 C++ FFI。

**收益**：峰值估 **100–250 MB**（**未实测**，仅按组件估）；**分发形态变化**（C++/移动端/WASM 都能吃）；整条 espeak-GPL 链可去掉（sherpa v2 不再用 espeak-ng）。
**成本**：**6–9 人天**；风险：读音/声调大概率劣化（sherpa lexicon 无 B1 层，POS 写死 `\"v\"`）；`with_timestamps` 将不兼容（sherpa 不消费 `durations`）；确定性合约要重设计（noise 输入不存在）。
**判定**：**先做半天 spike 再谈**——装 `sherpa-onnx`、跑官方 int8 Kokoro int8 模型、量真实 RSS / 首次出声；若 spike 就否了（例如模型不发、lexicon 覆盖差），6–9 人天直接放弃。

## 5. ROI 对比（与现状比）

| 方案 | 交付改动量级 | 峰值 RSS（实测/估） | 机时/人天 | 读音风险 | 上线门槛 | 建议 |
|---|---|---|---|---|---|---|
| **A 惰性前端** | 5 行 | **589 MB（zh）**（实测） | <1 天 | 无（音素不变） | G4+golden | **先合并** |
| **A + C1 espeak-only** | +英文路径改写 | **zh 仍 589；混读 589−260 ≈ 330 MB 量级**（估） | +0.5–1 天 | 弱读句音素变（须过门） | G4+golden+cs 金标 | **跟 A 一起** |
| **A + C2 短语表懒加载** | +加载器改动 | **≈380–400 MB**（估；589 − 217 ≈ 372） | +0.5–1 天 | 无（只改时机） | 515 读音金标 | 排 A 之后 |
| **A + C1 + C2** | 三者 | **≈150–250 MB**（估） | **1.5–3 天** | 低-中 | 全部门 | **性价比最高** |
| **B 借 sherpa-onnx** | 导出图手术 + 前端整体换 | **100–250 MB（估）** | **6–9 人天** | **高**（B1 不覆盖） | 全部门 + 声调重测 + 新产物 | **半天 spike 后再谈** |
| **C3 中文小词典** | 换字典 | ≈100–150 MB（估） | 1–2 天 | **高** | 全部门 + 金标 | 不推荐 |
| 保持现状 | 0 | 856–953 MB | 0 | — | — | 否（用户已否定） |

**结论一**：**最优 ROI = A + C1（+ C2 视需求）**，合计 **1.5–3 天**，峰值压到 **≈380–400 MB**（C1+C2 则 **≈150–250 MB**），读音与 v1.2 完全一致，全部走现成的门，零新依赖。
**结论二**：**B 只有在「目标是端侧分发形态（C++/移动/WASM）或彻底去 GPL」时才值得**。若只是为了内存，B 的 6–9 人天买不到比 C 更多的东西（同样 ≈150–250 MB）。
**结论三**：C3 不值得。

## 6. 落地顺序（若用户批准）

1. **A**：合并 → G4 G2P + golden_check → 若整数则作为 v1.2.1（仅部署代码，不动权重）。
2. **C1**：`espeak` 金句复核（34 句 + 混读 3 句）→ 合并。
3. **C2**：短语表分片懒加载 → 515 条读音金标 → 合并。
4. **（可选）半天 spike B**：装 `sherpa-onnx`、跑 `kokoro-int8-multi-lang-v1_1`（官方）、量 RSS / 首次出声 / 金句；只出一份≤200 行的 `SHERPA_SPIKE.md`；**spike 过了才谈 6–9 人天**。
5. 全部合并后按发版纪律走 `verify_artifact` + `freeze_baseline`（部署代码版本走法：先问用户）。

## 7. 未核实 / 风险

- C2 的分片懒加载对 pypinyin 内部行为的影响（是否已被调用路径缓存/预加载）——需实测，不能按"惰性就省内存"外推。
- C1 的 cs 金标（34 句金句里的混读句）音素变化——弱读差异是否可接受，过门说了算。
- B 的 RSS 100–250 MB 全部是估算；`tokens.txt` 一致性已核实（[sherpa-onnx-feasibility](sherpa-onnx-feasibility.md)），但 **lexicon 读音质量未测**。
- 上述"峰值 RSS"全部是**本机非空载测的量级**；端侧机器（手机/NAS/树莓派）表现待测。
