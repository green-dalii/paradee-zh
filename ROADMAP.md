# ROADMAP

> **单一职责：目标与阶段、验收门、当前进度、待决策、下一步（只写当前，不写历史）。**
> 「怎么做 / 不能做什么」→ [AGENTS.md](AGENTS.md) ｜「为什么这么做」→ [方案 v2](reference/paradee_zh_en_feasibility_v2.md) ｜「发生了什么」→ [CHANGELOG.md](CHANGELOG.md) ｜「数字出处」→ [research 索引](reference/research/README.md)

## 0. 北极星目标

产出 **一个 int8 单 ONNX（≤9 MB、7.885M 参数、端侧实时）**，同时满足：

| 能力 | 验收线（现行） | 状态 | 依据 |
|---|---|---|---|
| 中文 TTS | CER **不高于教师 +1 pp**（现行门 ≤8%，比教师 8.66% 还严 → **待拍板**）；声调 decisive ≤3%（legacy ≤3% 仍默认） | ⚠️ 两条 FAIL 都是门的问题 | [§4](#gates) |
| 英文 TTS | UTMOS ≥4.2；CER 不劣于教师 +2 pp | ✅ | [§4](#gates) |
| 句内中英混读 | 可懂、边界自然；英文词召回 ≥ 教师 | ✅ | [§4](#gates) |
| 音色 | 2 行 style：`af_heart`(en, row0) / `zf_002`(zh, row1) | ✅ | 决策 D3 |
| 体积/速度 | ≤9 MB、int8；**1 线程 ≥25×（论文 Table 2 锚点）+ 2 线程 ≥40×（端侧目标）** | ✅ | [§4](#gates) |

## 1. 状态图例

`⬜ 待开始` ｜ `🔄 进行中` ｜ `✅ 已完成` ｜ `❌ REJECT`（已判否证） ｜ `⏭️ 跳过/可选`

## 2. 关键决策（已定；改动必须在此记录）

| ID | 决策 | 一句话理由 | 细节 |
|---|---|---|---|
| **D1** | 双教师：中文 `v1.1-zh`（音色后由 D3 定为 `zf_002`）+ 英文 `v1.0/af_heart` | 中文要专业数据音色，英文要 A 级音色；两教师同源同架构 | 方案 §4.1 |
| **D2** | **热启动 Paradee v1.3（方案 R2）为主线**，不从零训 | 省解码器 16 h，且 v1.3 就是这么迭代的；中文仍是从零学 | 方案 §5.2/§5.3 |
| **D3** | 只做中英 **2 音色**（方案 A），放弃 v1.3 的 hi/fr/es；中文音色 **2026-11-13 定为 `zf_002`**（原 `zf_001`） | 16 音色 × 10 难料 + 6 音色 × 20 平滑料：`zf_002` 比 `zf_001` **+0.49/+0.42 MOS**，CER 最低、padding 最短、jitter 最低 | 方案 §5.3(b)；数字权威 → [voice-selection.md](reference/research/voice-selection.md) |
| **D4** | 用 v1.1 **vhead**，不用 v1.0 iSTFT + 相位滤波 | 速度快 4×，天生免掉嗡嗡声 | 方案 §7.2 |
| **D5** | 语料**一遍 CPU 合成**，不走"MPS 合成 + CPU 重渲染" | MPS 实测更慢（4.5× vs 7.5×），两遍纯浪费 | 方案 §2.4 |
| **D6** | 词表 = v1.1-zh **178 槽位**，不建并集 | 105 个符号 id 完全相同、英文 OOV=0 | 方案 §4.2 |
| **D7** | 评测主力：Paraformer-zh（CER）/ Whisper（WER 与英文词召回）/ UTMOS-ONNX / CAM++ | 本机全部可跑且都实测过 | 方案 §10 |

> **两个 R2 不是一回事**（历史命名冲突，读文档时先分清）：**方案 R2** = 热启动主线（D2）；
> **实验 R2** = 解码器适配学生特征（2026-11-14 **REJECT**，见 §4/§5）。方案 R1（从零复刻）只作对照实验。

<a id="m0"></a>
## 3. 阶段总览（当前）

| 阶段 | 内容 | 验收门 | 状态 |
|---|---|---|---|
| **M0** | 基线打通：环境 + 音色选型 + 560 句闭环 | **G0** | ✅ 2026-11-13 |
| **M1** | 自研代码：语料/训练/热启动/导出/评测 | 冒烟 | ✅ |
| **M2** | 语料合成（zh 12k / en 8k / cs 4k） | **G0b** | ✅ 24,022 行 / 45.46 h / 10.4 GB，0 problems |
| **M3** | 文本端 8k 步（热启动 + 双音色） | **G1** | ✅ |
| **M4** | 解码器 stage1 20k + stage2 GAN 3000 | **G2** | ✅ stage1/2 = 交付解码器；**stage 3 ❌ REJECT** |
| **M5** | 拼装评测与迭代 | **G3** | ✅ 3/5 PASS（2 条 FAIL = 门的问题）|
| **M6** | int8 导出 + 部署联调 | **G4** | ✅ **6/6 PASS**（2026-11-14 14:22） |
| **R1'** | 从零复刻论文（对照） | — | ⏭️ 可选，+22 h |

**实验线（不是阶段，判完即止）**：

| 实验 | 问题 | 判决 |
|---|---|---|
| **stage 3** | 解码器改吃自己的上游预测特征，能否修级联失配？ | ❌ REJECT → [证据](reference/research/stage3-cascade-experiment.md) |
| **R1** | 教师文本端 + 我们的解码器（对调一格） | 完成：DTW **0.867**（−19.3%），落进预注册带 0.80–0.95 → 触发 R2 |
| **R2**（实验） | 解码器短程 GAN 微调适配学生特征 | ❌ REJECT（DTW 变差、cs CER +1.16 pp、UTMOS(en) 4.1975）→ [证据](reference/research/optimization-plan.md) |
| **R8** | 读音通道（多音字念错） | 🔄 金标审计完成；**Tier 1 补丁层已落地（默认关闭）**，等端到端 A/B |

## 4. 验收门现状（数字的唯一权威处；底层数据在 `out/eval/*/report.json`、`out/reports/*.json`、`baseline/v1.0_manifest.json`） <a id="gates"></a>

| 门 | 测什么（规模） | 实测 | 判决 |
|---|---|---|---|
| **G0** | 560 句闭环、热启动 strict load、voice 路由 | OOV=0；`perturb_row0_moves [143.3, 0.0]` | ✅ |
| **G0b** | 语料行数/时长/契约/OOV/语速分布 | 24,022 行 / 45.46 h / 10.4 GB / **0 problems** | ✅ |
| **G1** | 文本端 + 教师解码器（600 句） | `dur_mae` **3.74 ms**；style 两行分离；DTW **0.8315** | dur/style ✅；**DTW 门 0.60 FAIL → 门待重校准到 0.90** |
| **G2** | 完整学生（600 句） | UTMOS(en) **4.3686**；DTW **1.0748**；CER zh 8.83 / cs 10.06 / en 14.38%（Paraformer 逐句均值）；UTMOS 3.72/4.05/4.37；说话人比值 1.018–1.021 | utmos_en ✅；**DTW 门 0.40 FAIL → 门待重校准** |
| **G3** | 交付解码器（600 句） | zh CER **8.83%** vs 教师 **8.66%**；cs CER **5.41%** vs 7.04%（Whisper 混读通道）；混读召回 **0.8067** vs 0.7667；声调 legacy **8.60%** / decisive **1.36%** | **3/5 PASS**；两条 FAIL 是门/判据问题（门槛低于教师、legacy 声调口径） |
| **G4** | 交付产物（`verify_artifact.sh`） | 8.46 MB；G4 金句 PASS；G2P 一致性 PASS（n=100）；金句 CER **4.53%**（6 zh + 2 cs）；UTMOS 已打分；RTF 1T **35.7×** / 2T **53.4×**（空载 `out/reports/rtf.json`） | ✅ **6/6 PASS**（其它时间点/负载的测量：manifest 33.2×/53.2×、验收日志 35.1×/52.0×，**不混用**） |
| **v1.1.1 前端门** | 读音前端 B1（**零字节、默认关；2026-11-16 已发布**）：`g2p_b1.py --selftest`（518 字次 / 340 句）+ `golden_check`（34 句）+ `g2p_consistency --shard-rows 0` | `--selftest` **PASS 95.15 %**（D0 76.89 % → D1+B1 95.15 %；`tone_sandhi` 31 → **1**；结构违例 0、OOV 0）；`golden_check` **PASS 34 句**（开层 / 默认关两种状态都 PASS）；`g2p_consistency --shard-rows 0` **PASS**（zh 113 / en 110 / cs 109 identical） | ✅ 三门前端 PASS；**shard 全量核对 = N/A 直到 v1.2 语料重建**（24,022 行语料是未修订版，开层后 shard 门**按设计 FAIL** → 上线门用 `--shard-rows 0`，理由见 [v111-release](reference/research/v111-release.md)） |

> **口径警告（引用前必读）**：
> ① 声调有三套数（legacy 8.60% / 新窗口 9.09% / decisive 1.36%）**必须一起报** → [measurement-caveats §1](reference/research/measurement-caveats.md)。
> ② `f0_rmse_hz` 旧值（51 那一串）= 现在的 `f0_rmse_hz_free`；教师轴真值 **14.25 Hz** → 同上 §2。
> ③ cs CER 有三套数：**Paraformer 逐句均值 10.06%**（报告 `cer_mean`，教师 12.71%）、**Paraformer 字级语料 9.91%**（`cs_cer_split` 的 `corpus` 口径，教师 12.64%，混读归因用它）、**Whisper 混读通道 5.41%**（G3 门口径，教师 7.04%）——**三套都真实，仪器/口径不同，引用时必须写明**。
> ④ DTW 绝对值只在本仓库这套栈内可比（mel clamp 改一个量级可让 TT 0.308→0.940）→ 同上 §3。

## 5. 当前进度（2026-11-17 10:20）

### 2026-11-17 上午（最新）

- **语料可复现性 = 仓库属性**：`scripts/corpus_build/`（17 个 .py + 4 个数据文件）入库 = v3→v7b 全部构建器 + 各自 K0 闸 + L0-v2 判官闭包；
  改动只有 4 处路径适配（`ROOT` 标记发现、`.tmp` 的 `sys.path` 扁平化、`CORPUS_DST` 覆盖、`judge_v2` 的 L0 回退），逻辑零改动。
  **实测**：从该目录重建的 shard 与历史产物**逐字节相同**（v3/v4/v5/v6），**clone 级**也验证过（`git clone` + 软链 `data/teacher` → 同一 sha256）。
- **磁盘回收 23 GiB**：删掉两份已关线语料（v5 cs 重夹、v6 纯时长层），保留 `data/teacher`、`_v3`（A1′ 基准）、`_v4`（v7 在用）、`_v7b`（B1 在飞）。谱系与哈希 → [tone-repair-v3 §6](reference/research/tone-repair-v3.md)。
- **B1 边界时长语料（v7b）= K0 两轮过 + K0b 渲染端 PASS**：逐调边界/句中 **T1/T2/T3 = 1.429、T4 1.333、T5 1.75**，tone-matched pooled **1.429**（= 判据原文"same-tone"口径）；
  契约 12000 行、总帧增长**恰好 0**、字每秒与源**逐位相同**；`raw absolute pooled 1.286` 降为报告项（tone-mix 伪影，root 独立复算确认）。
  **第一轮失败的真因是重采样吃掉 1 个发声帧（240/1065 音节），不是取整** —— 我最初的诊断是错的，已改正。K0b：teacher-forced 末音节浊音段 **+30.3 %**、20/20 变长、总时长不变。
  覆盖 **87.7 %**（25918/29556）边界音节。K1 臂脚本已就绪，等 v7 之后排队。证据 [duration-survey §7](reference/research/duration-survey.md)。
- **v7 叠加臂 = 四门 WIN（2026-11-17 10:43）**：zh 配对 UTMOS **+0.0207 [+0.0006,+0.0406]**、曲线侧 T4 zh **5.94 %** / cs 9.78 %、
  **音频侧 T4 zh 2.28 → 1.12 %**（cs 2.82 → 1.83 %）、zh CER +0.291 pp（配对 CI 含 0）；zh 三口径三档全降、**cs 在 span −1 反向 +0.80 pp ⇒ cs 声调记 AMBIGUOUS**。
  判决串 `WIN_BUT_TONE_CONVENTION_AMBIGUOUS`。候选 **C = `out/candidates/v1.2_v7/`（int8 8,462,409 B，6/6 ACCEPTANCE PASS，RTF 35.0×/51.6×，CAM++ zh 0.9438，金句 CER 6.92 %）**。
  证据 [v12-candidate §9](reference/research/v12-candidate.md)。
  **首判 NOT_WIN 是判决脚本的工具错误**（"没测"被当成"失败"）——已修并写进 AGENTS §6.4。
- **B1 的 K1 臂在跑**（11:08 起，2000 步，≈13:00 训完 / ≈13:10 判决；判决器 `.tmp/bench/night/v7b_verdict.sh` 干跑 10 场景全过）。
- **deck 第十八轮**（8 页离线讲解站）：按问题重构（`experiments.html` 1184 → 810 行，时间流水降级为附录、原锚点保留）、26 词术语表、新增 5 张数据图；
  F1 森林图改为**生成式**（`tools/build_figures.py`），并更正"v4 无 CI"的错（v4 zh 配对 UTMOS **+0.0226 [+0.0037,+0.0419] 显著为正**，但它自己的声调门没过）。
- **判决速查与复现命令** → [运行状态交接 2026-11-17](reference/research/run-state-2026-11-17.md)（compact / 新会话先读）。
- **评测功效的硬事实（2026-11-17 10:55）**：200 句/桶、逐臂 sd **0.131–0.157** ⇒ MDE(80 %) **0.026–0.031**、CI 半宽 ≈0.020。
  **"+0.011 增益门"在 n=200 下的功效只有 0.18–0.52** ⇒ 已有七臂里 **3 条完整降级（候选 A、候选 B、v5 的 zh 侧）+ 1 条部分降级（v4 的幅度）**，
  两条正是 v1.2 候选。**新口径**：增益门（+0.011，低功效，`NOT_WIN` = 没证明）+ **劣化门（`CI_lo > −δ`，δ=0.030 默认，n≈196 即够）**，
  见 AGENTS §6.4 与 [eval-power-protocol](reference/research/eval-power-protocol.md)。
  ⇒ **三个候选的自然度排序因此重排**：A −0.0142 / B −0.0150 / **C=v7 +0.0207（显著为正）** ⇒ **只有 C 不丢自然度**。
  ⚠️ **口径限定（审计修正）**："A/B 扩样到 n≈320 即显著为负"是**按 iid 外推的预期**（sd≈0.14、同一批句子的逐句差），**不是已测事实**；真要主张它，必须按 `extend_eval.sh` 实扩 450–800 句/桶。当前可确证的是"A/B 的点估计为负且 CI 含 0，C 的点估计为正且 CI 排 0"。


- **v1.1.1 已发布**（2026-11-16，**权重与 v1.1 相同**）：交付物 = **读音前端 B1 + 文档**，`paradee_int8.onnx` 仍是 **8,462,409 B** / sha256 不变
  （`baseline/v1.1.1_manifest.json`）；B1 **默认关**（`PARADEE_ZH_READING_REV=1 PARADEE_B1=1`），表面读音 76.89 % → **95.15 %**、`tone_sandhi` 31 → 1；
  门见 §4「v1.1.1 前端门」，启用/验收/限制见 [v111-release](reference/research/v111-release.md)。**不含**推理期声调修正（A 线 NO-GO），**不是新模型**。
- **D1 免费容量形状 = LOSS（2026-11-16 15:40）**：`--head-dilation 1,2,4`（参数/FLOPs 不变）配对 zh UTMOS **−0.131 [−0.152,−0.109]（9/91）**，
  en −0.031、cs −0.095 ⇒ 不交付；**但该臂同时改了 `--harm-weight 2→0`，机理未归属** ⇒ 「dilation + harm 2」2 h 对照未跑，**配方继续用 harm 2**。
  证据 [dilation-rf-experiment](reference/research/dilation-rf-experiment.md)。
- **A1′ 2000 步探针 = PROMISING（2026-11-16 17:43）**：replan-v3 语料 + **只重训文本端** + **现役 v1.1 解码器**渲染 ⇒
  `tone3_judged_T4_rate` zh **17.90 % → 7.36 %（相对 −58.9 %）**、cs **15.18 % → 9.25 %（−39.1 %）**；起音 p50 3.00→**2.45**；
  UTMOS −0.014/−0.001/−0.017（门 −0.020）、zh CER **8.67→8.49 %**。上下文分解：zh「非三声前」**20.0 %→8.51 %**、「三声前」6.25 %→0 %。
  ⇒ 病因判断被证实（病灶在**目标**不在曲线），且**重渲教师/解码器重训可能不必买**。证据 [a1p-probe-2k](reference/research/a1p-probe-2k.md)。
  **残留的下一步入口**：`low_rate` 0.372 vs 语料目标 0.613、起音 level 2.45 vs 目标 2.15 ⇒ 模型在"尺子关心的前 2 帧"上欠拟合，
  已加 `train_text --f0-onset-weight`（默认 0 = 交付配方不变）并排了 2000 步探针（等满臂释放 GPU 后自动跑）。
- **满臂 8000 步 = NOT_WIN（2026-11-17 00:05）**：zh T4 **5.81 %**（v1.1 17.90 %，相对 −67.5 %）、zh CER 8.61 % 都过，
  但 **zh 配对 UTMOS −0.0363 [−0.058,−0.015] 排 0**（门 −0.020）⇒ 判 NOT_WIN。
  **但并排看 2k 臂，"更长的训练只买到 band 指标"**：听感相关的三个量（配对 UTMOS、TEI、**音频侧 T4**）2k 打平或更好，
  8k 只在 band 判定的 T4 率 / `low_rate` / 起音 p50 上更好，而 band 指标本身 ±1 帧摆 ~30 pp。
  第一性解释：v3 目标是合成轨迹，训越久越贴合它 ⇒ band 上行、自然度下行 ⇒ **2k 是拐点**。
  ⇒ **v1.2 候选 = 2000 步配置**（v3 语料 + 2k 文本端 + 复用 v1.1 解码器）：三门全过（T4 7.36 %、UTMOS −0.0142 CI 含 0、zh CER 8.49 %）。
  证据 [a1p-probe-2k §13](reference/research/a1p-probe-2k.md)。**不再加预算**；下一步转 [hard-case-targeting](reference/research/hard-case-targeting.md) 的 A-θ + placebo。
- **⚠️ compact / 新会话先读 [运行状态交接 2026-11-17](reference/research/run-state-2026-11-17.md)**：今晚所有判决速查、v1.2 三个候选形态与数字、在飞（v7 / B1 / 归因五臂）、**等用户的两件事**、5 条复现命令、8 条新坑、agent 上下文索引。
- **两条研究线（2026-11-16 夜 → 11-17 上午）**：
  **① 三声修复成立**（v3 语料重写 F0 目标 + 2000 步 + **onset 帧加权** ⇒ T4 率 17.90 %→**5.79 %**、音频侧 2.28 %→**0.97 %**、UTMOS −0.015 CI 含 0、CER 全在噪声内 ⇒ **v1.2 主候选**）；
  **② 自然度出现真实增益但机制已更正**（v6"纯时长"语料 ⇒ zh UTMOS **+0.0517**，但复测证明 `pred_dur` 只差 0.030 帧、变的是 **F0 时间基/形状** ⇒ **"时长"不是卖点**；真正的时长缺陷在**边界 final lengthening 为负**，已立项 B1）。
- **关闭线**：D1 感受野（LOSS，dilation 是主嫌）、C1 F0 目标形式（NO-GO）、量化全档（fp16+0.0009/int8−0.0126/int4−0.2467 悬崖、混精双 FAIL）、**cs 目标侧边界台阶**（v5 NOT_WIN，语料 clamp 不约束渲染）、推理期时长拉伸（−0.369）。
- **v1.2 候选（两版，都过 `verify_artifact` 6/6）**：① 普通 2k（T4 7.36 %、金句 CER 6.83 %）；② **2k + onset 帧加权（推荐，T4 5.79 %、音频侧 0.97 %、金句 CER 6.32 %、UTMOS −0.015 CI 含 0、RTF 34.3×/49.8×）**
  —— 加权把"4 倍预算才买到的 band 指标"在 2000 步内拿到且无自然度代价；**但其主判据 `low_rate` 未过 ⇒ 属"实测更强"，不是机理被证实**。证据 [v12-candidate §8](reference/research/v12-candidate.md)。
- **v4（三声时长层）= 声调中性、自然度 +0.023 UTMOS**：曲线侧 T4 略差是 span 改变导致的**口径伪影**（音频侧 1.28 % 与普通 2k 打平、`low_rate` 0.928 最高）⇒ 不作三声修复，但作为**独立自然度旋钮**保留（新假设：纯时长可能是不花钱的 UTMOS 来源，未验证）。
- **v5（cs 按自己的自然 p90 252.5¢ 重夹边界）**：语料已建过 K0；单臂在跑，判据用**时长不敏感**的 TEI∞ 臂差（只 T4 降而 TEI∞ 不动 ⇒ 判伪影）。
- **C1 F0 头探针 = NO-GO（已跑完）**（`run_f0probe.sh`，只训 F0/N 块 2000 步 ≈0.7 h，判据 [f0-contour-fidelity §7.4](reference/research/f0-contour-fidelity.md)）／
  **A1′ 探针（v3 语料就绪）**：v2 被 `REPAIR_V2_CAVEAT` 拦下（会教模型压前字韵尾、9.1 % 前字 flat→fall）；
  **replan-v3 已建成**（`data/teacher_tonerep_v3/` + `REPAIR_V3_OK`）：由**自然参照**定门（自然正确三声 52.8 % 的边界台阶 >150¢、0 帧进 low 带 ⇒ 台阶是自然现象、起音窗 2 帧不是缺陷），
  修复 = 前字零拖动 + 台阶夹到自然 p90(327¢)；六门过 5.5 条（`prev flat→fall` 0 %、T4 0.055/0.022、`low_rate` 0.613/0.751），唯一未达是音节内 p99 超 1.3¢（参照即源语料 1001.5）见 [tone-repair-v3](reference/research/tone-repair-v3.md)。
- **v1.0 已交付并冻结**：`models/paradee_zh_en/paradee_int8.onnx`（8.46 MB）+ `baseline/v1.0_manifest.json`；规则见 [baseline/README.md](baseline/README.md)（**禁止原地覆盖**；新候选同集对比；换基准新建 v1.1）。
- **两条最强的负结果已定**：stage 3 与实验 R2 都是 REJECT →「解码器这一半不是靠短程再训能修的」。原因归因在 [optimization-plan](reference/research/optimization-plan.md) 与 [measurement-caveats](reference/research/measurement-caveats.md)。
- **R1/2×2 归因**：解码器 **52%** / 文本端 **48%**（两半各约一半）；早期「解码器占 73%」已**撤回**（算法错）。
- **当前活动线 = R8 读音通道**：金标审计（词表级错 **19.1%**）→ [polyphone-audit](reference/research/polyphone-audit.md)；`scripts/g2p_reading.py` 修订层已落地但**默认关闭**（`PARADEE_ZH_READING_REV=1` 开启），G4 G2P 门已加 `--reading-rev`。**Tier 1 端到端 A/B 已过（2026-11-14 20:25）：判决=可以启用，范围限 `为`**
（T1 CER −1.20 pp、p=0.0034、mel-L1 2.62× 地板；证据 [reading-rev-ab](reference/research/reading-rev-ab.md)）。
上生产前还差两件：修 `为我`/`为人民` 的 wèi 守卫（T2 误伤 2/6）+ 人耳过 montage。
- 交付链一条命令顺序（重建产物时）：`run_m2_corpus.sh` → `run_m2_m3_chain.sh` → `run_g1_then_m4.sh` → `run_g3_eval.sh` → `run_m6_export.sh`。

## 6. 决策记录（**2026-11-14 21:15 用户已拍板**；改动必须在此追加）

| # | 事项 | 决定 | 依据 |
|---|---|---|---|
| 1 | 声调门切 decisive 口径 | ✅ **照建议改**（decisive 1.36%，三个数一起报） | [measurement-caveats §1](reference/research/measurement-caveats.md) |
| 2 | G1/G2 的 DTW 门按论文锚点重校准 | ✅ **照建议改**：G1 0.60→**0.90**（论文 0.91）、G2 0.40→**0.90**（论文 0.81） | 论文 Table 4/§6.3 |
| 3 | 中文 CER 门改为「不高于教师 +1 pp」 | ✅ **照建议改**（现行 ≤8% 比教师 8.66% 还严） | [§4](#gates) |
| 4 | R8 Tier 1（读音修订）默认开 or 文档写可选 | ⏳ **先做完 P0 再定**：① 修 `为我`/`为人民` 守卫；② 人耳过 montage；③ 再按下面 trade-off 表选"默认开"或"文档可选" | [reading-rev-ab](reference/research/reading-rev-ab.md) |
| 5 | P3（文本端特征统计对齐，≈5 h GPU） | ⏳ **等 P1 结果再定** | [optimization-plan §4](reference/research/optimization-plan.md) |
| 6 | **stage-1 目标重渲染（TiTL 路线）** | ✅ **2026-11-15 10:30 用户批准"走这条路尝试"**；预注册计划见 [stage1-target-rerender-plan](reference/research/stage1-target-rerender-plan.md)。⚠️ **2026-11-15 18:15 的 20 句自检否证「片段级重渲染」口径**（前提在本栈不成立，见 [titl-stage1-rerender](reference/research/titl-stage1-rerender.md)：片段目标自身 L1 **1.1448**、目标自身 DTW **1.4937**；激励只占 11 %，整句 AdaIN 统计占 100 %）；**仍可选的是「整句重渲染再裁」池（未开跑）** | 对抗预算已饱和（[adversarial-budget §10](reference/research/adversarial-budget.md)）；"唯一有外部证据"的前提已被自检否证（论文 Table 5：+0.096 = 配方 +0.001 + 谱步 +0.043 + GAN 步 +0.053） |
| 7 | **确定性推理（P4）** | ✅ **2026-11-15 10:30 用户批准"也可以做"**；定位=**工程价值**（可复现/可回归/可缓存/可配对 A/B），**不是听感提升**（人耳听不出随机激励差异，见 [caveats §9](reference/research/measurement-caveats.md)） | 同链接 |
| 8 | **音色 2 → 6–8** | ✅ **最小验证 PASS（14:45）**；⏸️ **但扩音色已暂停（用户 16:40："项目不要求这么多音色当卖点"）**。守卫数据：3 音色文本端 vs v1.0 同夜同集 100 句/桶配对 + bootstrap —— zh +0.0132 / −0.01 pp、en +0.0042 / −1.15 pp（仪器 artifact）、**cs −0.0144 / +0.79 pp 不显著（11 vs 21，弱负）** → 无桶触发完整 G-B 规则 → PASS。**新线索（用户人耳）**：**zf_023 比 zf_002 更自然/更清晰**，而两套料 UTMOS 均值只差 **+0.006（不可分）**、CER 差 0.03 pp → **D3 需复议**，但先用 **V1 探针**（只训解码器 row2、其余冻结、1.5 h、已交付行不可动）回答"差距能否过蒸馏"。详见 [voice-expansion §6/§7](reference/research/voice-expansion.md) |
| 9 | **平台期 vs 局部最优** | ✅ **决定：先做探针（现为 P-R0），在它出结果前不再跑任何「同参数延长」训练**。**2026-11-15 11:20 更正**：原计划（1e-3 热重启 800 步）**判据与设计都有缺陷**——审计发现交付点（step3000）与 3k→6k 延长段**都落在 `lr→0` 的余弦尾巴上**（延长段 lr ≤1e-4，末 1000 步 ≤1.3e-5），所以"对抗 3k 已饱和"**不是已证结论**。P-R0 改为**同一峰值 lr 2e-4 恒值 700 步 + 退火 100 步**，**只看退火终点 step6800** 与 step6000 同尺对比；判据 P-R1（zh ≥ 3.7403）/ P-R2（3.6903±0.015 → 关线）。细节 [plateau-vs-local-minimum §8](reference/research/plateau-vs-local-minimum.md#schedule-audit) | 全局 `sched()` 按**绝对步/绝对预算**归一化，`step==--steps` 时 lr=0；resume 时加载的 param_groups 每步都被重写，所以"调大 `--lr`"会被调度稀释成 3.4e-5。代码已加 `--lr-restart/--lr-kick/--lr-hold/--lr-decay` + `lr` 进日志 | **→ 已跑完（12:29）：VERDICT = MIDDLE**。峰值 lr 2e-4 上 700 步后 zh **+0.0218**（en +0.0116、cs −0.0027，G-B PASS），P-R1（≥3.7403）与 P-R2（±0.015）**都 FAIL** → 平台**不只是**调度，且 **400 步内就饱和**（6400 +0.0202 → 6800 +0.0166）。**结论：对抗阶段可动空间 ≈0.02 上限，离 G-C 的 0.05 差一半 → 关线，GPU 转 stage-1 重渲染**；第二臂（1e-3）不做。结果 → [plateau §9](reference/research/plateau-vs-local-minimum.md#pr0-result)
| 10 | **「UTMOS 看不见的改进」怎么判** | ✅ **2026-11-15 13:31 用户批准选项 B**：**门一个字不改**（G-A/G-B/G-C/G-D 原样），但对「G-B 过 + G-C 未过 + 机制读数（`harm_metric`/`flat_metric`）移动 ≥5 %」的候选，开一条**盲测人耳**的晋级通道：zh/en/cs = 8/6/6 共 **20 对**、每对随机 a/b、强制二选一；**≥14/20 才算 PASS**（单侧二项 p=0.058），且任一桶偏好率 >30 %；≤9/20 判 FAIL 关线；10–13/20 判「不可察觉」且不扩大样本。协议预注册在 [beyond-plateau-levers §6.5](reference/research/beyond-plateau-levers.md) | 现有门只能奖励轴①（UTMOS 能看见的那一面），而轴② 是 UTMOS 盲区（TiTL + 我们 4 个对照点）；若直接把 `harm_metric` 当门 → 它连 +0.068 的 UTMOS 提升都测不出，会同时放进假阳/假阴 |
| 11 | **v1.1：主音色换 zf_023** | ✅ **2026-11-15 22:05 用户批准**：① 先做 **E-V2**（20 min，高 lr 只训 style 行，判「冻结网络能否表达 zf_023」：CAM++ 从 0.7535 到 ≥0.90（锚：学生 vs 教师 zf_002 = 0.9495，G2 zh n=200）则行优化可行）；② **无论 E-V2 结果如何**，凌晨无人干扰时段用**同一套流程全网络重训** zf_023 作对照组（≈10.6 h），出**同类型 A/B 音频**交用户人耳核验；③ 人耳 PASS + 全门 PASS → **v1.1 交付（新目录，v1.0 原样保留）**，不过 → 转 B（加宽 head/trunk）。执行手册 → [v11-zf023-plan](reference/research/v11-zf023-plan.md) | 依据：用户人耳认定 zf_023 更好而仪器不可分（UTMOS +0.006）；我们复现 zf_002 达 **CAM++ 0.9495**（G2 zh n=200，`out/eval/g2/spk.json`），事后插一行只有 **0.7535**（ev2_selftest n=8） → 必须联合重训 |

### 6.1 打开读音修订的 trade-off（决定第 4 项时要权衡的只有这三条）

| 维度 | 影响 | 量级 |
|---|---|---|
| **体积** | **零**（ONNX 文件不变，8.46 MB；只是文本侧多两张 pypinyin 表补丁） | 0 B |
| **性能** | **零到可忽略**（G2P 是 CPU 字典查表，每次合成多几次查表；整条合成 RTF 由解码器主导） | <1 ms/句 |
| **质量（收益）** | 受影响子集 CER **−1.20 pp**（p=0.0034），语料 **14.31%**（1,717/12,000）的句子受益；控制组无变化。**折算到全语料只有 0.15–0.17 pp**（[reading-prize](reference/research/reading-prize.md)） | 见 A/B |
| **风险①：训练/部署分布不一致** | 语料音频是按**旧读音**合成的，部署用新读音 → 逐字分布偏移（`ㄨ���2` 语料里有 1,303 次，属见过的音节；A/B 音频信噪 2.62× 证明可渲染） | 已量化，中低 |
| **风险②：残余误伤** | `为我`/`为人民` 之类 jieba 切开的单字 `为` 会被读成 wéi（T2 六句守卫 **2 错**）→ P0 必须先修 | 4.6% 出现位，修后≈0 |
| **风险③：新增配置面** | 多一个环境变量 + G4 门要带 `--reading-rev`；忘带会误报 FAIL | 文档+门已支持 |
| **可回退性** | **完全可回退**（不设环境变量即旧行为），不需要重新导出 | — |

**结论**：成本在"体积/性能"上为零，全部风险都集中在"读音正确性"这一条，而它已经被 A/B 量化过；
所以决定点不是成本，而是**你听那 10 句 montage 后觉得 wéi 是否自然**。

⚠️ **两个事后补充**（2026-11-14 23:30，细节见 [reading-prize](reference/research/reading-prize.md)）：
① 收益按全语料折算是 **0.15–0.17 pp**，且读音是**共模**（教师学生同吃一串音素）→ **不改变 `+1 pp` 相对门**，只抬高绝对正确性；
② ASR 对这类错读只有 **19 %** 的可见率（最小对测试 81.2 % 听不出）→ **CER 不是裁决这个开关的合适仪器，人耳是**。

## 7. 下一步（用户 21:15 批准的 P0→P1→P2；P3 等 P1 结果）

| 序 | 阶段 | 做什么 | 成本 | 预注册判据 |
|---|---|---|---|---|
| **P0**（①②已完成 21:40） | R8 Tier 1 收尾 | ① ✅ `RevFrontend`：单字 `为` + 代词/称谓 → 强制 `为4`；`enable()` 固定「先 frontend 后字典」顺序 ② ✅ `--selftest` 覆盖 4 句守卫 + 5 句系词，PASS ③ ⏳ **人耳听** `out/analyze/reading/e2e/montage_AB.wav` ④ ⏳ 按 §6.1 决定「默认开 / 文档可选」+ 重跑 G4（`--reading-rev`；**注意**：`g2p_consistency.py` 目前只调 `apply()` 打字典补丁，P0 新增的 `RevFrontend` 守卫还没进 G4 的两条路径——应改成两边都调 `enable()`，否则门不覆盖守卫） | 剩 ≈20 min | 守卫全 wèi、系词全 wéi、结构 0 违例（已达成）；G4 PASS |
| **P1** | 口语语料 + 语料侧读音修复（**已批准**） | 写/采 2–4k 口语句（覆盖 `得 děi`、`着`、`长`、`了`、儿化、口语语序），用修订层读音合成 → 混入训练集 → 文本端短程重训 2–3 h | 合成 1–2 h + 训练 2–3 h + G3 25 min | 与 v1.0 **同 600 句**对比：zh/cs/en CER 均不劣（cs 允许 +0.5 pp）、UTMOS 均不劣、decisive 声调不劣、听感不劣；否则 v1.0 继续交付 |
| **P2** | 测量与门禁收口（**已批准**，不占 GPU） | §6 的 1–3 条门固化进 `eval_report.py` 默认值，重跑 G1/G2/G3 出"按新尺子"的判决 | ≈1 h | 三个门都有锚点；G3 从 3/5 → 5/5 且没有一条被"放松到不成立" |
| P3 | 文本端特征统计对齐（界面修复） | 只加特征一阶/二阶统计正则（**不碰音频损失**，AGENTS #8） | ≈5 h GPU | DTW ≤0.95 且 UTMOS/CER 不劣；不成立就关线 |
| ❌ | 不做 | 解码器再训（两次证否）／为分词重建语料（收益 0.021%）／换教师（架构约束） | — | — |

<a id="opt-matrix"></a>
## 7.1 综合优化（2026-11-14 23:44 起）：约束 → 门 → 实验矩阵

> **先写后测**。任何候选在跑之前必须先落这张表；判据不得事后修改。

### 四道门（用户四条约束的可判定形式）

| 门 | 约束原文 | 判定 | 依据 |
|---|---|---|---|
| **G-A 体积** | 总体积不过分增大，最大 ≤10 MB，尽量 8–9 MB | 交付 ONNX **≤10,000,000 B**（硬）；**≤9,000,000 B**（目标） | 用户 23:44 |
| **G-B 不劣** | 中英评价不低于 v1.0（底线） | 三桶 CER **与** UTMOS 均不劣：**实质劣化 = CER 差 ≥0.3 pp 或 UTMOS 差 ≥0.05**，且配对检验显著 | `out/eval/g3` |
| **G-C 有价值** | 体积/成本换来提升必须可察觉 | 至少一项达最小可察觉差：**UTMOS +≥0.05** 或 **CER −≥0.3 pp**（配对 p<0.05），且**无其它桶劣化** | 同上 |
| **G-D 性能** | 不能劣化 | RTF **1T ≥30×**（v1.0 空载 35.7× 的 84%）、**2T ≥48×**；RTF 必须空载测（唯一口径 = `out/reports/rtf.json`） | `rtf_bench.py` |

**基线锚点（禁止漂移）**：v1.0 = zh **8.83** / en **14.38** / cs **10.06** %；
UTMOS **3.72 / 4.37 / 4.05**；说话人 1.018–1.020；RTF **35.7× / 53.4×**（空载 `out/reports/rtf.json`；manifest 记录 33.2×/53.2×、验收日志 35.1×/52.0× 是不同时间点/负载的测量，不混用）；**8,462,135 B**。
**上限提醒**：教师 zh UTMOS 只有 3.94 → 学生在此桶的天花板是 **+0.22**；"明显提升"的现实区间是 **+0.05 ~ +0.10**。

### 实验矩阵（按 ROI 排序）

| ID | 杠杆 | 体积代价 | 成本 | 状态 |
|---|---|---|---|---|
| **S0** | **检查点选择 + 权重平均（SWA/EMA）** —— 交付解码器是 GAN step3000，但 step1000/2000 与 stage1 全链 8 个 ckpt 都在盘上，从未用真实指标比过 | **0** | 0 GPU（只导出+评测） | 🔄 |
| **Q1** | int8 量化配置扫描（per-channel / percentile / 排除敏感层 / 只量化权重） | **0 或 −0.1** | 0 | 🔄 |
| **Q2** | QAT（仅当 Q1 显示残留损失 ≥0.05 UTMOS） | **0** | 2–4 h | ⏳ 取决于 Q1 |
| **D1** | 教师解码器**中间层特征蒸馏**（修接缝） | **0** | 4–6 h | ⏳ |
| **D2** | 接缝**分布对齐**（P3 特征统计正则，不碰音频损失） | **0** | ≈5 h | ⏳ |
| **D3** | 感知损失（WavLM/wav2vec 特征匹配） | **0** | 4–6 h | ⏳ |
| **G1** | stage2 GAN **3k→10k**（论文配方唯一没跑满的格子） | **0** | ≈6 h | ⏳ |
| **C1** | **容量再分配**（文本端↓ / 解码器↑，总参数不变） | **0** | ≈10 h | ⏳ 待证据 |
| **P1** | 产品条件（长文本稳定性 / 首包延迟） | 0 | 0 | 🔄 测量中 |

**为什么全是"零体积代价"**：G-A 只剩 1.5 MB，而任何"加参数"的方案都要在 G-C 上证明自己值这 1.5 MB。
先榨干**不花钱**的空间（选择/量化/蒸馏/损失），再用余量做架构；顺序反了就是拿体积换噪声。

### 停止规则（预注册）

1. 任何候选破 **G-B** → 立即回滚，记负结果，**不改基准**。
2. 连续两个实验对 **G-C** 无贡献 → 停线，把预算给收口（阶段没结束比指标不好更糟）。
3. 训练器内 **8 句读数只能当健康检查**（已三次与 600 句结论反向），判决一律用 600 句。
4. 任何对比必须在**同一 600 句**上成对做，不得换集；不得引用跨栈的 DTW 绝对值。

---

<a id="opt-night1"></a>
## 7.2 第一夜（2026-11-14 23:44 → 11-15）结果与第二波

### 已判决（全部有实测证据，见各链接）

| ID | 杠杆 | 判决 | 关键数字 |
|---|---|---|---|
| **S0** | 检查点选择（GAN 1k/2k/3k 用真指标比） | ✅ | zh **3.6225→3.6715→3.6903**、cs **4.0052→4.0366→4.0502** 单调上升；en 4.374/4.383/4.370 饱和 → **对抗阶段没跑够** |
| **G1** | 对抗续训 3k→6k | ❌ **REJECT（KEEP v1.0）** | step5000/6000 的 Δ = zh **−0.001/−0.005**、en +0.012/+0.009、cs +0.006/+0.004 → **G-B 过、G-C 失败**；→ 原判「对抗阶段在 3k 已饱和」。**⚠️ 2026-11-15 11:20 更正**：该延长段 lr 为 1e-4→0（末 1000 步 ≤1.3e-5），所以只证明了「**加在余弦尾巴上的预算**无收益」，**不能**推出「饱和」；是否真饱和由 P-R0 判（决策 9 / [§8.4](reference/research/plateau-vs-local-minimum.md#schedule-audit)）。[adversarial-budget §10](reference/research/adversarial-budget.md) |
| **P-R0** | **峰值 lr 重加热**（2e-4 × 700 步 + 退火 100，起点 step6000） | ⚠️ **MIDDLE（关线）** | 配对 6800−6000：zh **+0.0218**、en +0.0116、cs −0.0027（G-B PASS）；P-R1（≥3.7403）/ P-R2（±0.015，实测 +0.0166）**双 FAIL**；6400 +0.0202 → 6800 +0.0166 = **400 步内饱和** → 平台不是调度造成的，可动空间 ≈0.02（[§9](reference/research/plateau-vs-local-minimum.md#pr0-result)） |
| **Q1** | int8 量化配置扫描（17 种） | ❌ **null** | Δ UTMOS zh **−0.013** / en **+0.002**，低于测量自身 RNG 地板 **±0.011**；[quantization-audit](reference/research/quantization-audit.md) |
| **Q2** | QAT | ❌ **NO-GO** | 剩余可回收 ≤0.02 UTMOS；同链接 |
| **D2** | 接缝特征统计正则（原 P3） | ⏳ **未跑（待复核）** | 原判「UTMOS −0.04/−0.01、cs CER +1.72 pp」系 **R1 半调换读数误植**（同一组数字见 [optimization-plan §R1](reference/research/optimization-plan.md)）：没有 `out/eval`、没有日志、没有 verdict；§7.1 矩阵（[D2 行](#opt-matrix)）与 [pipeline-anatomy §5](reference/research/pipeline-anatomy.md) 也一直标「没试过」。要判须先跑 ≈5 h GPU 并预注册 G-B/G-C |
| **D1/D3** | 中间层蒸馏 / 感知损失 | ⏸️ 低优先 | 只影响 DTW（非产品指标）；感知损失还要下载 360–380 MB 权重 |
| **F1** | **高带谐波对比**（`--flat-weight`，历史从未启用） | ❌ **REJECT（negative）** | 平坦度差 **0.311** 在 GAN 1k/2k/3k 完全不动；开 weight 8 训 400 步**目标值本身也不动**（前8点=后8点=0.1940）→ 架构问题（[high-band-deficit](reference/research/high-band-deficit.md)） |
| **R8** | 读音通道（含"学习式消歧器"） | ❌ **关闭** | 全通道上界 **0.15–0.18 pp**；`为` 的**补丁覆盖率 98 %**（1,952/1,985；错误份额 **89.7 %**）；**67 %** 的错音结构上够不着（61/91，`.tmp/bench/g2p_arch/report.md:172`）；[reading-prize](reference/research/reading-prize.md)、[polyphone-audit §9](reference/research/polyphone-audit.md) |
| **P1 运行时** | 切句 bug + 文本规范化 + 流式 | ✅ **三项已入库** | 数字句 CER **25.47 %→3.44 %**；TTFC **645→121 ms**；`¥1,280` 由硬 OOV 变可用；[runtime-contract-audit](reference/research/runtime-contract-audit.md) |

### 第二波（**P4/P3 已完成；其余未做，已估价**；按"价值/体积"排序）

| ID | 杠杆 | 体积代价 | 成本 | 为什么值得 |
|---|---|---|---|---|
| **C2** | **音色 2 → 6–8**（✅ 2026-11-15 11:55 用户批准 → **+1 音色最小验证进行中**：候选 `zf_023`，见 [voice-expansion](reference/research/voice-expansion.md)） | **≈192 B/音色**（文本端 style 32 + 解码器 style 16 个浮点） | 每音色 4k 句 CPU 合成 ≈**26 min**（45.46 h 音频实测 2.65 h/4 进程，**外推**；直接实测被配置断言挡住——`gen_teacher_multi` 会要求先把该音色写进 `data/config_zh.json`，这是决策不是测量）＋文本端重训 **3–5 h** | 竞品在 8–18 MB 档是 **30–118 音色**，我们只有 2；这是唯一"一眼看出差距"的维度，且体积几乎免费 |
| **C1** | 容量再分配（文本端↓ / 解码器↑，总参数不变） | **0** | 两半重训 ≈**10 h** | E4 显示文本端完美化对 UTMOS 是 0（甚至负），而解码器侧还有 **+0.15~+0.22** 的 UTMOS 空间 → 方向明确 |
| ~~G1+~~ | ~~对抗阶段 6k → 30k~~ | — | — | ❌ **已作废（原判）**；**2026-11-15 11:20 部分撤回**：3k→6k 的 +0.01 是在 lr≤1e-4 的尾巴上测的，不足以否定「峰值 lr 预算」。**P-R0 已裁决（12:29）**：峰值 lr 700 步只值 **+0.0218** 且 400 步内饱和 → **此线维持作废**；TiTL 的收益主因仍是**目标重渲染**不是步数（[teacher-in-the-loop](reference/research/teacher-in-the-loop.md)、[plateau §9](reference/research/plateau-vs-local-minimum.md#pr0-result)） |
| **P2** | pad 裁剪 / 句间静音整形 | 0 | 0（运行时） | 死气 **25.7 %**（教师遗产）→ ~10 %，段落时长 **−15 %** |
| **P4** | **确定性激励**（噪声导出成图输入 + 运行时固定 seed） | **0** | ✅ **已完成（2026-11-15 14:50）**：`models/cand_p4` 8,462,409 B（+274 B）、7/7 过门、同输入逐字节一致 | 现模型同一句两次可差 **0.38 UTMOS**（[caveats §8](reference/research/measurement-caveats.md)）→ 回归/缓存/A-B 不可靠；修完 A/B 噪声地板归零 |
| **P3** | 文本规范化补完：电话/工单号按位读、货币单位语序 | 0 | ✅ **已完成（2026-11-15 20:45，4/4）** | `010-6234-5678` / `20240305001` 已逐位读（[runtime-contract-audit §11](reference/research/runtime-contract-audit.md)）；CER 测不出，判据 = 金句门 |
| **H1** | **难例挖掘 + 课程式对抗训练**（把学生自己评分最差的句子加权/组成专用分片再训；跨学科借自目标检测与 LLM 课程学习） | **0** | 先给学生音频打分 24k 行 ≈40 min，再 3k 步对抗 ≈2.7 h | 本夜已证对抗增益**集中在最差 25% 句子**（zh +0.090 vs +0.058，corr −0.17）→ 若把预算偏向难例，理论上同预算收益更高；**未验证** |

<a id="next-start"></a>
### 7.3 compact 之后的起点（用户 2026-11-15 22:05 决定：**执行 v1.1 = 主音色换 zf_023**）

> 执行手册（命令、判据、时间盒、回滚）→ **[v11-zf023-plan](reference/research/v11-zf023-plan.md)**。这里只列顺序。

0. **E2 已收（2026-11-16 00:29）= CLOSE** —— 相对判别 + R1：zh **−0.0127** / cs −0.0100、cs CER **+0.75 pp**、**G-C 与 G-B 双 FAIL**；训练侧损失线关闭（[CHANGELOG](CHANGELOG.md#unreleased) 2026-11-16 00:29 条）。
   判据：zh UTMOS ≥ +0.05 且 CI 下界 > 0；不过就记负结果（零体积的损失侧也就此关线）。
1. **E-V2（20 min）**：`--train-style-row 2 --lr 1e-2` 跑 500 步 → 测 CAM++ 相似度。
   ≥0.90 → 换音色可用"长行优化"（≈4 h）；≤0.80 → 必须全网络重训。
2. **无论 E-V2 结果如何都做**：`make_configs.py --zh-voice zf_023` → `run_m2_voice.sh zf_023`（zh 12k + cs 4k，≈1.8 h）→ merge → G0b。
   **只重做 zh/cs 两个桶；en 桶与音色无关，原样沿用 v1.0 语料**（所以英文侧不会因这次换音色而变）。
3. 文本端 **8000 步** bs 32（`--voices en_af_heart,zh_zf_023 --ignore-unlisted-corpora`，热启动 v1.3 文本端）——
   **实测 2.39 s/步 ≈5.3 h**（早前手册写的"3.5 h"是乐观吞吐，以 checkpoint 步数/日志为准）。
4. 解码器 stage1 **20k 步** bs 16 + stage2 GAN **3k 步** bs 8（实测 0.33 / 3.10 s/步 ≈4.4 h；不覆盖 `vh_zh_en*`）。
5. 门：**CAM++ 学生 vs 教师 zf_023 ≥0.90**（v1.0 对 zf_002 = **0.9495**，`out/eval/g2/spk.json` n=200）+ G-B（同夜 100 句/桶成对）+ G3 600 句 + 导出/体积/RTF/G4 **34 句**。
6. **A/B 音频**（与 P4 同一套、同噪声条件）→ 用户人耳 → PASS 则 **v1.1 交付**（`models/paradee_zh_en_v1.1/` + `baseline/v1.1_manifest.json`，v1.0 不动）；FAIL 则转 B。
7. **M2 已与 E2/E-V2 并行启动**（23:13，用户建议）：5 片（zh 4000×3 + cs 2000×2）、`--store-config data/config_v11.json`
   绕开"实验态配置必须保持 3 音色"的冲突；实测总吞吐 **2.03 行/秒**、E2 步时只 +1.4 %、内存无压力 → M2 **≈2.2 h**（原估 3.3 h+）。
   详见 [v11-zf023-plan §2b](reference/research/v11-zf023-plan.md)。
8. **一条命令跑完 2–5**：`ALLOW_CONFIG_SWITCH=1 bash scripts/run_v11_chain.sh`（带"别的训练器在跑就拒绝启动"、
   `voices[1]` 断言、逐阶段 exit code + **checkpoint step 断言**、`v11_status.txt` 的 `done` 行；实测总时长 **≈11.5 h**）。

9. **今夜已关闭的三条线**（详见 [research 索引](reference/research/README.md)）：E2 相对判别+R1 = **CLOSE**（zh −0.0127 / cs −0.0100、cs CER +0.75 pp）；
   P2 静音整形 = **NO-GO**（−0.0398，511/600 变差）；谐波对比度轴 = **CLOSE**（旧仪器 3.4 帧错位 + 跨音高比较，真实差 ≤1 dB）。
   新增待查线 **F0 轮廓保真度 → 2026-11-16 09:58 已判：GAP（真缺口）**：精确曲线（不用估 F0，CPU 2 min，与解码器无关）
   corr **0.81/0.74/0.86**、音分 RMSE **273/351/235¢**；用**语料时长**去掉时长误差后 0.90/0.81/0.91、195/306/193¢（仍是 GAP），换句 chance 0.04–0.17
   → **主源是 F0 头**（时长只吃 ~0.07 corr）；仪器经训练器自身 `f0_rmse_hz` 逐位校验。v1.0≈v1.1 → **继承的已知上限，不进 v1.1 门**。
   改损失形式才算训练口（corr ≥+0.15 且 RMSE ≥−50¢ + 20 对 ABX，≈10 h = v1.2 量级）；禁止用 UTMOS 或音频侧估计器判
   → [f0-contour-fidelity §7](reference/research/f0-contour-fidelity.md)。
   可视化站点已同步到 24 节：`reference/pipeline-deck/`。

**9d. v1.1 已交付（2026-11-16 13:05）**：`models/paradee_zh_en_v1.1/paradee_int8.onnx` **8.46 MB**，基准 `baseline/v1.1_manifest.json`
（`--verify` PASS）；**v1.0 原样保留**。交付依据 = 预注册 R5（人耳）：用户盲听后判定 **zh 与中英混读 v1.1 更清晰自然、en 不可分**；
客观面 CER 全线更好（cs **−2.46 pp**）、DTW 1.0748→**1.0198**、CAM++ **0.9493**、RTF 1T 34.6×/2T 52.5×。
**已知 trade-off**：UTMOS zh **−0.132**（配对 CI [−0.161,−0.103]），57 项声学量无一能解释 → UTMOS 降为诊断读数，不再单独当门。
**当前活动线换成"读音/声调正确性"**（用户听测发现两类问题）：① `为`（误译为）两版都读 wei4 = **前端多音字消歧**错（语料里也是 wei4，学生忠实模仿）；
② `感`（感情）符号对但实现成降调 = **半三声 21 被读成 51**，与 F0 缺口同源。**根因之一是尺子**：CER 字级、看不见声调。
路线与判据 → **[pronunciation-plan](reference/research/pronunciation-plan.md)**（L0 尺子 → L1 前端词表 → L2 声调感知 F0 修正 → L3 v1.2）。

**9c. v1.1 跑完时的 HOLD 读数（2026-11-16 12:13，已由 9d 的交付决定覆盖，保留为证据）**：zf_023 版 G3 与 v1.0 逐句配对后 —— **R1 CAM++ PASS（zh 0.9493）**、
**R2 配对 UTMOS FAIL（zh −0.132、cs −0.051；en +0.011）**、**R3 CER PASS（zh −0.17 pp、cs −2.46 pp）**；
DTW 1.0748→1.0198。教师反而略好 ⇒ 是"对这个音色的克隆"变差；en 桶（语料未变）Δ+0.011 ⇒ 管线可复现。
**v1.0 交付物未动**，人耳盲测 `out/listen/ab_v10_vs_v11/` 待用户拍板（A 按耳朵交付 / B 维持 v1.0 记负结果 / C 补一枪）。
详见 [v11-g3-result](reference/research/v11-g3-result.md)。

**9b. 今夜执行状态（快照 10:10；实时进度看 [v11-run-state](reference/research/v11-run-state.md) 的第一条命令）**：语料 ✅（G0b 三门）、文本端 ✅ 8000 步（loss 0.2977）、解码器 stage1 ✅ 20000 步、
GAN 跑到 ≈step 1000/3000（3.5 s/步 → ETA ≈11:50）；**主链已在 GAN 阶段 ABORT 一次**（证据语料放在 `data/teacher/` 下被训练数据 glob 命中），
所以 G3 改为手工接管（**已用 `.tmp/bench/v2/after_gan.sh` 挂在 GAN 之后自动跑 G3 + 验收臂**） `.tmp/bench/v2/run_g3_v11.sh`（checkpoint 审计+断言 → 200 句/桶 + P-F0-a npz 断言 600 → `eval_report --gate G3` → 状态文件写**判决**而不是 `done`）。
接管脚本与 S1b 两臂脚本已过离线预检（`.tmp/bench/s1b/PREFLIGHT.md`，修掉 5 处会把崩溃/FAIL/半成品读成成功的缺陷，
其中一条是 `run_s1b_eval.sh` 对 `voices` **字符串按字符迭代**导致审计永远 abort）。

**继承清单（回答"已验证的优化能不能留到 v1.1"）** → [v11-zf023-plan §9](reference/research/v11-zf023-plan.md#inherit)：
运行时修复（normalize_text 两轮 / SENT_END 小数点 / 句级流式 / P4 确定性）**自动继承**（与权重无关）；
语料侧继承 normalize_text（**zh 105 句 = 0.88%** 读法修正，cs 0 句；en 桶不重做）；**读音修订不启用**（R8 已关闭）。

**不要再做（都已实测封死）**：对抗延长、峰值 lr 重加热、相位损失（量纲不可能）、训练片段加长、高带平坦度损失、接缝正则（**未跑，待复核**）、int8 配置/QAT、读音消歧、best-of-N、TiTL 片段级重渲染（本栈前提不成立）、只训 style 行换音色（row2 vs 教师 **0.7535** ≪ 门 0.90；0.9187 是 row1 vs row2 自相似）。

<a id="opt-limits"></a>
### 三句话总结这一夜的边界

1. **可测量的质量差距只剩一个**：解码器音色（UTMOS zh 差教师 0.24、en 0.15），而它**只能靠对抗训练预算和架构**，
   零体积的招（量化/读音）已实测为 null 或 NO-GO；**接缝正则未跑**（原判系 R1 读数误植，待复核）。
2. **体积不是约束**：8.46 MB 已在 ≤10 MB 档第一梯队；剩 1.5 MB 买不到能过 G-C 的质量（论文 Table 8 + 本夜 Q1 都指向同一结论）。
3. **真正的产品短板在运行时**：切句 bug（已修，−22 pp）、首包（已修，5.3×）、文本规范化（已修 3 类）、静音占比（未做）。

---

## 7.4 v1.2 规划（2026-11-16 13:35，v1.1 交付后）

> 唯一计划 → **[v12-plan](reference/research/v12-plan.md)**。这里只留四条主线的名字与发布阶梯，细节/判据/预算都在那份文档里。

- **A 声调实现**（最高优先）：教师自己就把 **20–26 %** 的三声在"非三声前"实现成降调，学生 ≈ 教师 ⇒ 是**继承**。
  推理期零体积 `ToneShaping`（图内、无新输入）先做，判据 `tone3_judged_T4_rate 22.6 % → ≤10 %`；不足再走 training 侧。
- **B 读音前端**：`G2P-tone-acc 0.9855`，6/414 错**全是「为」**；闭类词表（≤300 条）+ 黑名单，KPI 是**声调级**不是 CER。
- **C F0 轮廓**：精确曲线 corr 0.81 / 273¢，后处理全 NO-GO；`--f0-loss cents` 探针 0.7 h 先判。
- **D 免费容量形状**：`--head-dilation 1,2,4`（核恒 7，参数/FLOPs 不变）已实现，1.5 k 步 GAN + 300 句配对判；`head.out` 路由专家 ΔFLOPs=0。
- **发布阶梯**：**v1.1.1**（权重不变：前端词表 + 图内声调修正）→ **v1.2**（仅当训练侧 WIN）。两档都用 `freeze_baseline.py` 新建基准，**不覆盖前版**。
- **不做**：放宽门扩容 / int4 / 判别器族 / 谐波轴 / P2 / 片段级 TiTL / 用 CER 判读音 / 用 UTMOS 单独当音色门。

---

## 8. 实测常数（别再重算；权威在 [m0-baseline](reference/research/m0-baseline.md) 与 `out/reports/g0b.json`）

| 项 | 值 | 影响 |
|---|---|---|
| 教师合成吞吐 | 单进程 4.4×；3 进程 8.4×；**4 进程 × 2 线程 11.0×**（聚合） | M2 预算 = 音频小时 / 11 |
| 24k 句音频量 | **45.46 h**（zh 23.27 / en 16.37 / cs 5.82） | 旧的 42.4 h 是估算值，勿用 |
| 语料磁盘 | **10.4 GB**（≈9.69 GiB；zh 5.23 / en 3.85 / cs 1.32 GB） | 与方案估的 10–12 GB 吻合 |
| M4 常驻内存 | ≈10.4 GB（`load_rows()` 保留 audio+t_en+dur/F0/N） | `run_m4_vhead.sh` 门槛 ≥14 GB，留 3.6 GB 余量 |
| 每条音频 | `600 × F` 样本；含 0.30 s 头 + 0.76 s 尾近静音 | 字/秒门按正文算 |
| 训练速度 | 文本端 MPS bs 8 → **1.45–1.75 s/步**；vhead 0.33 s/步；GAN 3.16 s/步 | 10k 步 ≈ 4–5 h |
| 模型体量 | text 4.232M + vhead 3.653M = **7.885M** | ≤8M 达标 |
| 评测机时 | CER 0.016 RTF；UTMOS 0.23 s/条 | 200 句全量 <5 min（不含 Whisper） |
