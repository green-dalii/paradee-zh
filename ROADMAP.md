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
| **M6** | int8 导出 + 部署联调 | **G4** | ✅ **6/6 PASS**（v1.0 2026-11-14 14:22；**v1.1 / v1.1.1 / v1.2 同门同判 6/6 PASS**，v1.2 = 2026-11-17） |
| **R1'** | 从零复刻论文（对照） | — | ⏭️ 可选，+22 h |

**实验线（不是阶段，判完即止）**：

| 实验 | 问题 | 判决 |
|---|---|---|
| **stage 3** | 解码器改吃自己的上游预测特征，能否修级联失配？ | ❌ REJECT → [证据](reference/research/stage3-cascade-experiment.md) |
| **R1** | 教师文本端 + 我们的解码器（对调一格） | 完成：DTW **0.867**（−19.3%），落进预注册带 0.80–0.95 → 触发 R2 |
| **R2**（实验） | 解码器短程 GAN 微调适配学生特征 | ❌ REJECT（DTW 变差、cs CER +1.16 pp、UTMOS(en) 4.1975）→ [证据](reference/research/optimization-plan.md) |
| **R8** | 读音通道（多音字念错） | 🔄 金标审计完成；**Tier 1 补丁层已落地（默认关闭）**，等端到端 A/B |

**已关闭：音质改进线（2026-11-17 17:20，用户批准）**

理由（三条，都有落地证据）：

1. **0.02 分档已被测过，结论是「混合、不稳定可辨」**：候选 C 比现役高 0.0207 分，8 句判 1 好/6 平/1 差（偏好率 95 % CI **[0.3 %, 52.7 %]** ⇒ n=8 既证明不了可辨也证明不了不可辨）。"0.05 分听不出"**从未测过**，不能再用；"分辨率 = 0.021" **也是过度声称**（[audibility-thresholds §2.1](reference/research/audibility-thresholds.md)）。
2. **剩余办法的预期收益都在 0–2.4 倍该分辨率之间**：三声音高改动只到门槛的 0.15–0.4 倍；T4 局部 2.9–5.5 倍但**整句 0.92 倍**；权重平均 ≤1.4 倍且符号不定；停顿整形可听但已实测方向为负。
3. **性价比**：再打一发拿到"可交付的更好听声称"的概率中位 **≈5 %**、最乐观 **≈30 %**，代价 2.3 h + 一次 60 句听测。

**关闭后的处置**：v1.2 作最后一个"质量"版本；**T4 跑完只写实验记录**（不发布、不作卖点、不做听测）；
排期转向工程与产品面。任何重新打开此线的提议，必须先给出一条**预期可听幅度 ≥ 1.5 倍阈值**的具体改动（[audibility-thresholds §3.3](reference/research/audibility-thresholds.md)）。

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
| **v1.2 声调门** | 交付产物 v1.2（**2026-11-17 已发布**）的三声修复：L0-v2 判官**三档口径全报**（zh+cs）+ 音频侧渲染波形 + 600 句配对 CER/UTMOS/CAM++ | 曲线侧 `curve_side_L0v2.t4` zh **17.90 → 5.79 %**（span −1 34.83→27.77、span +1 5.39→0.58，**三档同向**）；cs 15.18 → 8.31 %（span −1 26.14→25.00、+1 7.84→4.25，**三档同向**）；音频侧 zh **2.28 → 0.97 %**、cs 2.82 → 1.85 %；zh CER 8.67 → **8.44 %**（CI 含 0）、UTMOS zh −0.0150（δ=0.030 劣化门内）、CAM++ 0.9445；int8 **8,462,409 B**、验收 **6/6 PASS**、RTF **1T 35.3× / 2T 53.2×**（空载；与 v1.1 同会话交替实测 35.1/53.3，差在散布内） | ✅ 仪器三门 PASS；⚠️ **可听性判据未达到**（耳朵 2–3/8，故**不作"更好听"声称**）→ [v12-release](reference/research/v12-release.md) |

> **口径警告（引用前必读）**：
> ① 声调有三套数（legacy 8.60% / 新窗口 9.09% / decisive 1.36%）**必须一起报** → [measurement-caveats §1](reference/research/measurement-caveats.md)。
> ② `f0_rmse_hz` 旧值（51 那一串）= 现在的 `f0_rmse_hz_free`；教师轴真值 **14.25 Hz** → 同上 §2。
> ③ cs CER 有三套数：**Paraformer 逐句均值 10.06%**（报告 `cer_mean`，教师 12.71%）、**Paraformer 字级语料 9.91%**（`cs_cer_split` 的 `corpus` 口径，教师 12.64%，混读归因用它）、**Whisper 混读通道 5.41%**（G3 门口径，教师 7.04%）——**三套都真实，仪器/口径不同，引用时必须写明**。
> ④ DTW 绝对值只在本仓库这套栈内可比（mel clamp 改一个量级可让 TT 0.308→0.940）→ 同上 §3。

<a id="now"></a>
## 5. 当前进度（2026-12-08 凌晨）

### 2026-12-08 凌晨：**仪器校准 —— 我们的尺子方向是反的（不动权重、不改运行时、0 GPU）**

- **做法**：不新做听测，用**已有 31 个人耳判定**（`ceiling_round2` n=16 + `round3_protocol` n=15）校准客观指标。证据 [instrument-calibration-2026-12](reference/research/instrument-calibration-2026-12.md)。
- **发现①（最重要）**：**人耳在 8M 与 82M 之间分不出**——直接对决 **3:3**（n=6，Wilson CI [0.19,0.81]）。
  ⇒ 我们一直当作"能力不如教师"证据的 **−0.38/−0.237 UTMOS 落差，在耳朵上不存在**。
  **但**两台大模型 **25/31（p=8.8e−4）**，且**我们与教师一起落后** ⇒ **瓶颈是「Kokoro 这一族」整体，不是「教师比学生强」**。这比原判断更悲观，但更准确。
- **发现②**：**人耳偏好「短 / 死气少」**（时长 19/31 = 61.3 %，置换 **p=0.002**；**剔除 qwen17 后仍 8/16，p=0.049** ⇒ 独立于系统身份），
  而 **UTMOS 方向相反**（行内 `corr(时长,UTMOS) = −0.149`；选对率仅 **35.5 %**，4 选 1 随机 25 %，**p=0.21 不显著**）。
  ⇒ **两条偏好轴（harm / 停顿）听不出，根因是选型用了方向相反的尺子**，不是耳朵迟钝。
- **发现③**：**真人中文（AISHELL-3，Apache-2.0，HF 镜像 3.4 GB 不必下 19 GB）UTMOS 只有 2.478** < 我们 3.593 < 教师 3.924；
  英文交叉验证 LibriSpeech 真人 3.813 < 教师 4.521（同向）⇒ **MOS 回归器整类缺陷**（训练集以 TTS 为主，没见过有底噪的真人录音；
  [arXiv:2609.13150](https://arxiv.org/abs/2609.13150)："两段都干净时没有单一预测器可靠，有些还不如选最长的"）。
  已排除重采样 / 响度对齐 / 通路往返三个替代解释。
- **发现④**：**唯一量级大、且所有先前实验都没碰过的物理差 = 静音段底噪**：真人比我们高 **22–25 dB**
  （语音活动区 p5/p50：−12.5 vs −49.3 dB；静音帧条件：−22.6 vs −44.7 dB）。已排除"我们自己裁剪造成"
  （交付 int8 `zero_frac` = 0.007、最长数字静音 **1 ms**）⇒ 是教师继承的 −60 dB 底噪。
  同期测得**谱形状我们已比教师更近真人**（D_spec 3.02 vs 3.12 dB）⇒ 那条轴没空间了。
- **产出（等用户听）**：`out/listen/ours_vs_teacher/` —— **24 行强制二选一**（我们 vs 教师，同句同音色），
  两端各加 50 ms 相同房间底噪、统一 −23 dBFS、槽位 12/12；**独立核验**：长度 spread 0 ms、lead ≤50 ms、tail ≤30 ms、**HTML 零系统名泄露**。
  预注册：≥17/24（p=0.032）⇒ 可辨且更好；≤7/24 ⇒ 更差；**8–16 ⇒ 无差异**。**无「差不多」选项**。
- **明确不做**：真人语音判别器（判据自相矛盾——越像人 ⇒ UTMOS 越低，PASS 门要求改动必须失败）；
  LJSpeech（英文语料，英文桶 0.9687 已近论文锚 0.9757，不是瓶颈）；换教师（放弃 5 接口 ⇒ 音频级 −0.23 vs 教师升级 +0.103 ⇒ **净 −0.13**）；
  **继续用 UTMOS 当选型门**。
- **下一步（<5 h、0 GPU）**：① AISHELL A/B 定仪器地板（0.5 h）；② **底噪三臂否决式耳测 n=24**（2 h，零训练，验证「太干净是缺陷」；外部调研明确这是研究空白）；③ 若 PASS，修复是**运行期后处理**（10 行、0 字节）。
- **§10 追加（同日 00:40，三路调研）**：
  **① MOS 回归器整类有病**——训练集以 TTS 输出为主、没见过有底噪的真人录音（[VoiceMOS](https://arxiv.org/abs/2305.12708)）；
  两段都干净时「无单一预测器可靠，有些还不如选最长的」（[arXiv:2609.13150](https://arxiv.org/abs/2609.13150)）。
  ⇒ 换 checkpoint 解决不了，只有**参考锚定**仪器能逃出（TTSDS2 / Whisper 空间 Fréchet / DNSMOS 1.16 MB 当控制项）。
  **② 耳朵用的全是时间/韵律维度**——自陈判据是停顿、语调、语速、呼吸（n=529）；音高最难修（最好的商业系统 F1 仅 0.311）。
  **③ 8 MB 不是甜蜜点但在平坡上**：定音色区间 **≈+0.01 UTMOS/参数翻倍**，补 0.36 的 zh 差距需 ≈2³⁶ 参数 ⇒ 容量不是路；
  **降采样率是 RTF 杠杆不是字节杠杆**（mel 帧率架构里参数活在帧率）；**int4 已可商用落地但零加速**（dequant-to-float 不是 int4 卷积核）
  且我们实测 zh **−0.2467**、17M 会破 RTF 门；**唯一免费旋钮 = C1 容量再分配（文本↓解码↑，0 字节 0 RTF，已立项从未跑）**。
- **§11 追加（同日 00:50）：「韵律方差收缩」假设被否证（0 GPU，用盘上已有 F0 曲线）**
  —— 外部调研排第 2 的因子「8M 回归模型会把韵律压平」，**本栈不成立**：
  **F0 SD 学生比教师大 7 %**（zh 4.11 vs 3.84，配对 CI [+0.236,+0.308] **显著**；cs 同向），
  时长 CV **完全持平**（0.862 vs 0.863）。⚠️ 关键坑：npz 的**清音帧是 ≈0 魔数不是 0**，不滤会让 SD 冲到 26–47 半音（真人 2–4）。
  ⇒ 这解释了 A2（F0 重训）历史「0 预测力」与 T4 收益有限。**但只否证了一阶统计量**（SD/音域/CV），
  二阶结构（F0-音节对齐、重音位置、语调短语形状、停顿-句法耦合）**未测**。
- **§12 更正（同日 01:00）：§3 的「能量动态」是「死气」的代理变量**
  —— 拆开后重测（n=31，置换 1500 次）：**`deadair`（死气占比）20/31 = 64.5 %，p=0.0007** 与**时长 19/31，p=0.0013** 才是真信号；`all_sd` 35.5 %（p=0.32）与 `act_sd` 22.6 %（p=0.62）**均不显著**。§3 那个 19/31 **已作废**（重算 11/31，差异来自帧长/阈值细节）。
  **语音内能量动态我们没有缺陷**：`act_sd` 真人 8.10 / Qwen 8.11 / 我们 **7.94** / 教师 7.94（差 2 %）⇒ 这条轴已到顶。
  ⇒ 修正后：人耳偏好**「死气少」**，不是「能量动态小」；且"越短越好"仍不成立（`pause` ×0.35 反而更差）——**问题在死气，不在语速**。
- **§13 新发现（同日 01:10）：死气的大头是尾部填充，运行期就能裁** — 证据 [deadair-tail-2026-12](reference/research/deadair-tail-2026-12.md)
  死气分解（n=25，zh）：**真人 edge 12.1 %/intra 2.96 %**、**我们 edge 17.4 %/intra 10.06 %**、教师 17.4 %/10.87 %、**Qwen 2.8 %/9.10 %**。
  ⇒ **lead 已正常**（4.8 % vs 真人 6.4 %）、**tail 12.5 % 而真人 5.7 %**（长一倍多）。
  **根因**：`paradee_zh.py:682` 的 `if is_first and is_last: return wave, 0` 让单句首尾从不裁剪；
  设计依据 P2 用的是 **UTMOS**，而 UTMOS 在此轴已证反向（选对率 35.5 %）⇒ **那条读数作废**。
  **方案**：只改 `_join_piece` 单句分支，**建议 `keep_tail=120 ms`**（= 既有 `EDGE_TAIL_KEEP_MS`）⇒ **537 ms/句 = 8.7 % 时长**。
  **安全性**：前段 **25/25 逐样本相同**、唯一改动是末尾 **5 ms 淡出窗**、丢弃区最大 **−74.5 dB**（v1.2.1 接缝丢弃区 −41.37 dB 当时判安全）。
  ⚠️ **诚实定位**：这是「少扣分」不是「加分」，**不会缩小与 Qwen 的自然度差距**；句内停顿（10.06 % vs 真人 2.96 %）运行时够不到、训练侧 `l_dur` 已证够不到。
  **耳测未做** ⇒ n=24 否决式是上线必过门；**PASS 还要** `verify_artifact` 6/6 与 RTF 不变。
  **端到端已验证（01:20，未发货）**：现有构造参数 `edge_tail_keep_ms` **改不动单句**（0 样本省，因为短路在参数生效前）⇒ **必须改代码**；monkeypatch 在交付 int8 + 真实运行时上实测 **6.450 → 5.920 s（530 ms = 8.2 %）**，正文 `np.array_equal` **True**、丢弃区 **−124.9 dB**。**上线前四项已跑（§10）**：**金句门 34 句补丁后仍 PASS**；24 句实测**省 9.0 %（559 ms/句）**，**最短句 2.67 s 未变**（不会裁穿）；配对 **CER +0.124 pp（CI 含 0，3/24 行双向）**；**UTMOS −0.0020（CI 含 0）**——⚠️ **出乎预期**，原预测会明显降（依据 r=+0.977），实测在噪声内：可能因削减尾部与大幅改接缝的敏感度不同，或"更长"与"有静音"两偏好相消。**唯一还缺的门 = n=24 否决式耳测**；补丁后还需重跑 `verify_artifact` 并按规则新建 v1.2.3 基准（`paradee_zh.py` 改字节 ⇒ v1.2.2 的 `runtime[]` 会红，禁止原地改写）。
  **耳测页已就绪（01:25）**：`out/listen/tail_trim/` **23 行 × 2 臂**（12 zh + 12 cs），**故意不统一长度**（长度差 = 被测变量）；独立核验 **前段 23/23 逐样本相同**、trim 全部更短、**剔除 1 行 no-op**（r007 原尾部已短 ⇒ 两臂逐字节相同，留着是必答噪声）、零泄露。**否决式**预注册：trim 被选 **8–16/23 ⇒ PASS**（无证据说变差，可上线）；>16 ⇒ 更好；**≤7 ⇒ FAIL 回滚**。
- **第二个待听页面**：`out/listen/floor_choice/`（24 行 × 3 臂，底噪 −58.2/−33.0/−24.2 dB 单调、响度 spread **0.000 dB**、拉丁方 8/8/8、零泄露；
  床取自 AISHELL-3 真人静音段而非白噪声）。预注册：B+C ≥18 且高出 A ≥8 ⇒ 房间底噪被偏好；A ≥14 ⇒ 越干净越好，假设否证。


### 2026-12-07 中午②：**A1′ 页面就绪 —— `harm` 判据的否决式耳测（不动权重、不改运行时）**

- **A1 降级后换成 A1′**：`out/listen/a1_prime/index.html`，**24 行 × 3 档 = 72 wav**，槽位逐行随机化（seed 20261207）。
- **三臂实测**：BASE（交付原样）harm **0.1816** / flat 0.4332；**EQ**（2–4 kHz 梳状 g=1.0，零参数）harm **0.2049** / flat 0.4332；
  **NEG**（6–8 kHz 梳状 g=3.0，单参数负对照）harm **0.2042** / **flat 0.3310**。
  ⇒ EQ 与 NEG 的 harm **都越过 +0.02 门**，NEG 的 flat 甚至**低于 VoxCPM**（0.331 vs 0.348），
  而 NEG 的听感改动只是**把 6–8 kHz 抬 3 dB**。这就是"判据分不清模型更干净与后置 EQ"的现成反例。
- **一处如实更正**：初版任务书说 NEG "几乎肯定更闷"。**实测不是**——电平对齐后是 6–8 kHz **+3.05 dB**、
  其余带 ≤ ±0.05 dB，方向**更亮/更硬**。不改变负对照作用，但结论不能读成"变闷"。
- **独立核验**（用实际 wav 重测，不信构建自述）：72 个 audio 全存在、24 kHz 16-bit、
  **行内**响度 spread **0.0000 dB**、**行内** lead/tail spread **0.0/0.0 ms**、每（臂×槽）8 次、
  HTML 无身份泄露。⚠️ 少数行**整体** lead 180–240 ms（受源音频限制），行内一致 ⇒ 对比公平。
- **预注册判据**：PASS 需 ① `n_EQ − n_BASE ≥ +3` ② **`n_NEG < n_EQ`** ③ `n_dis ≥ 12` ④ 页面完整；
  FAIL = 前两条任一不满足；INCOMPLETE = 缺文件/NaN/答复<24，**禁止折成 PASS/FAIL**。
  ⚠️ FAIL 的含义是"该判据不能当决策规则"，**不是**"人耳必然不喜欢 EQ 版"。
- 证据 [preference-axes §4](reference/research/preference-axes-2026-12.md)。

### 2026-12-07 中午：**A0′ 训练侧方案否决 —— `l_dur` 够不到停顿**（原拟改运行时钳位，**当日 14:30 已作废**）

- **背景**：上一轮判定「停顿轴 PASS、倒 U、最优 ~310 ms」，并写下"A0′ 走训练侧改 `l_dur`"。**本轮否决那个实现方案**（停顿轴本身仍成立）。
- **先验证对齐**（不验证则后面全是垃圾）：`pred_dur × 25 ms / audio_ms` = **1.000，sd 0.000（n=500）**
  ⇒ token 时长**精确铺满**整段音频，静音**确实在** token 预算内。
- **决定性读数（n=200 句、739 个内部停顿段）**：
  - 每个停顿**横跨 2.85 个 token**（median 3、max 6）；**整段只是一个完整 token 的只有 2.8 %**；
  - 停顿中点落在**最长 token** 上 **0.4 %**；落在 `/` 上 **8.1 %** —— 而 `/` 的语料基准占比是 **11.7 %**
    ⇒ **低于基准，`/` 不是停顿标记**；
  - token 富集度最高只 **1.67×**（`ㄞ`），`/` 反而 **0.69×** ⇒ **没有任何 token 是停顿标记**；
  - **偏相关**：`partial(pause, sep_frames | n_sep)` = **+0.058**（几乎为零）⇒ 原始那个 `+0.856`
    全部来自"句子长 → 分隔符多 → 停顿段多"，**不是**"分隔符时长控制停顿"。
- **⇒ 不跑 A0′ 训练探针**（省 ≈2 h 训练 + 25 min 评测）：没有可拨对象（停顿摊在 ~2.8 个 token 上、
  每个 token 时长里只有 ~71 % 是静音）；真要做得重做语料（≈3.7 h 合成 + 重训），而那改的是**教师音频本身**，
  与"蒸馏"前提冲突。
- ~~**替代方案：运行时钳位** `min(pause, 310 ms)`~~ —— ⚠️ **当日 14:30 作废，见下一节。**
  它建立在三个量纲错误上：① 587.5/312.5/157.5 ms 是**行内停顿总和**（60 ms 门限），不是单个停顿；
  ② sd「7 ms」来自 `min(行总和, 310)` —— 一个**不可实现**的操作；③ 钳位改不了短停顿，
  而 73 % 的句内停顿 <100 ms，人耳偏好的改动 73 % 都在那里。
- **上一轮的哪条作废**：§4.1「A0′ 实现方式定为训练侧（改 `l_dur`）」**作废**；本节的「运行时钳位」也**作废**。
  保留的只有：停顿轴成立、**形状是倒 U**、必须与 ×0.6 对照。
- 证据 [a0prime-reject](reference/research/a0prime-reject.md) §1–§3（训练侧否决）+ §8（钳位作废）。

### 2026-12-07 19:20：**停顿轴终审 `NOT_ACCESSIBLE` —— 关闭；两条偏好轴全部关闭**

- **终审页 `pause_forced`（强制二选一、无弃权、盲、n=24）跑完**：×0.60 被选 **14/24 = 58.3 %**，
  双侧精确二项 **p = 0.5413**，bootstrapped 95% CI **[0.375, 0.792]** ⇒ **`NOT_ACCESSIBLE`**。
  按预注册 8–16 分支，**关闭句内停顿这条轴**；判据三向都写死，**无重测余地**。
- **三个辅助读数，确认不是「差一点就显著」**：
  - **无位置翻转**：交付在 A 槽 4/12、B 槽 6/12；×0.60 在 A 槽 6/12、B 槽 8/12。
    B 槽整体略高（+9 pp），但**臂间差只有 +9…+17 pp 且槽内同向**，位置效应不解释结果也不提供信息。
  - **无剂量反应**：`corr(删掉的静音比例, 选了 ×0.60) = −0.153`（每行删 33–41 %，很窄）
    ⇒ 选择与"改了多少"无关，说明每行都落在同一档"听不出"。
  - **功效本来就低**：真 60 % 胜率在 n=24 上检出概率只有 **0.192**；70 % → 0.565；80 % → 0.911。
    ⇒ CI [0.375, 0.792] 与"真 60 %"和"真 45 %"**都相容**，正确表述是「**n=24 没测出**」，不是「证明没有」。
- **为什么仍然关线（判断，非实测）**：① 两轮盲测都无方向（自由作答 ≈100 % tie；强制二选一 p=0.54）；
  ② 唯一正结果已归因于非盲；③ 检出 60 % 需 **n≈200**（power 0.86），而它反驳的是"两次盲测都没方向"；
  ④ 产物侧最好也只是"静音再压 40 %"，而运行时够不到模型内部停顿。**重开唯一合法入口**：n≥200
  强制二选一 + 预注册 60 % 功效 + 先给"为什么这次能听到"的机制假设。**不接受"再试一次"。**
- **两条偏好轴全部关闭**：`harm`（4.6 FAIL）+ 句内停顿（本节）。**倒 U、~310 ms 一并作废。**
  保留的只有**物理量结论**：v1.2.1 join 减少跨 piece 死气（逐样本可证，不依赖听感）。
  ⚠️ **`round3_protocol`（四系统比较）确认是盲的**（顺序逐行随机、页面无槽位映射），那部分结论不受影响。
- **预算转向**：音质偏好搜索已两次失败 ⇒ 后续按可判的**物理/功能目标**（混读召回、CER、RTF、体积），
  与 v1.2 定下的口径一致（选型只按「声调 + CER + 耳朵」）。
- 证据 [a0prime-reject §11](reference/research/a0prime-reject.md#pause-forced-result)、
  [preference-axes §4.6](reference/research/preference-axes-2026-12.md#a1-prime-result)；
  复现 `.tmp/bench/pause_forced/{judge,analyze,audit_page}.py`。

### 2026-12-07 16:23：**两条耳测结果：`harm` 判据 FAIL（否决门）；停顿轴全部听不出 —— 查出第三轮非盲**

**① A1′ 判 `FAIL`，`harm` 判据作废。** 24 行里 **21 行 tie（87.5 %）**、**EQ 0 次被选**、
负对照 1 次、交付原样 2 次。预注册否决门触发（`n_NEG = 1 ≥ n_EQ = 0`）⇒ `harm` 不能当决策规则。
⚠️ 否决门是**一行触发**的，所以补一条不依赖它的读数：**EQ 在 24 行里一次没被选**，
而它的 `harm` 24/24 行都上升 ⇒ **一个听不到的干预不可能是偏好判据**。A1 连同训练侧后续**关闭**。

**② 停顿轴：三档全部听不出 —— 并且第三轮的 7:0 是非盲的。**
`pause_scale`（盲、槽位随机）用户原话「全都几乎听不出区别」，无逐行选择 ⇒ 正式判 **`INCOMPLETE`**。
但同一件事被查实：**第三轮 `pause_axis` 的页面不是盲的**——说明文字明写 `A = ×1.0`、`B = ×0.6`、
`C = ×0.35`、`D = Qwen`，且顺序固定。tie 率从 **19 %（3/16）跳到 ≈100 %（24/24）**；
若真实 tie 率是 19 %，后者概率 **< 1e−6** ⇒ 两轮测的不是同一件事，最可能是**标签可见造成的期望效应**。
⇒ **第三轮的 7:0 不能作为盲测下的偏好证据；倒 U 的形状也失去盲测支持。**

**③ 两个候选偏好轴的共同教训。** `harm`（+0.0233，24/24 行上升）与句内停顿（静音 −39.4 %、时长 −5.3 %）
**指标动得都很明显，人耳都听不到**。而已有的正结果**都出现在非盲或单指标条件下**。
⇒ 此后偏好类判据一律**盲测 + 强制作答**。

**④ 终审页已就绪：`out/listen/pause_forced/`**（24 行 × 2 臂，强制二选一，**无弃权**）。
判据三向都写死：`k ≥ 17` ⇒ 站得住；`k ≤ 7` ⇒ 反向；`8 ≤ k ≤ 16` ⇒ **不可听，关线**。
`P(X≥17 | 24, 0.5) = 0.032`。**后两个分支都直接关闭这条轴**，没有"结果不好看就重测"的余地。

- 证据 [preference-axes §4.6](reference/research/preference-axes-2026-12.md#a1-prime-result)、
  [a0prime-reject §10](reference/research/a0prime-reject.md#pause-scale-result)；
  判据 `.tmp/bench/{a1_prime,pause_scale,pause_forced}/PREREGISTRATION.md`。

### 2026-12-07 15:30：**三臂耳测页就绪（交付 / ×0.75 / ×0.60），等听**

- `out/listen/pause_scale/index.html`：**24 行 × 3 臂 = 72 wav**，槽位逐行随机化且**精确发牌**（每臂每槽 **8**）。
- **为什么补 0.75**：上一轮只测 1.0 / 0.6 / 0.35，**倒 U 的右侧顶点在哪不清楚**。本轮只判「**0.75 与 0.60 之间耳朵能否分开**」：分得开 ⇒ 0.6 不是随便选的；分不开 ⇒ 默认取 **0.75**（改动更小）。
- **三臂关系可证明（比响度匹配更强）**：P075 / P060 每个 wav 都是 P100 的**样本级子序列**——只删样本、不改样本、不加增益。实测行内停顿总和比值 **0.764 / 0.609**。
  ⚠️ 三档 `active_rms` 差约 **0.2 dB** 不是音量变了：`active_rms` 取"最响 70 % 帧"均值，删静音帧改变了帧总体；按臂重归一会再引入一个增益差，故只用一个增益。
- **独立复核**（从磁盘重测）：72 个 `<audio>` 全在（missing 0 / orphans 0）、每（臂×槽）**8**、逐样本 lead/tail 行内相同、停顿顺序 **24/24**、行内三文件互不同、HTML 无臂名。
- **预注册**（听前落盘）：**P-PS1** 两档之差 **≥5 行** ⇒ `SEPARABLE`；**≤4 行** ⇒ `INDISTINGUISHABLE`（默认 **0.75**）；`n_dis < 10` ⇒ `INCOMPLETE`。**P-PS2** `n100 ≥ 5` ⇒ `AXIS_NOT_REPRODUCED`（先停，不解读 P-PS1）。判决顺序：完整性 → 冲突门 → P-PS1。判决器**七分支**已自检。
- **不能判**：机制、**cs**（本批全 zh）、显著性（n=24 需差 **≥8 行**；`≥5` 是效应量门）、可发布性。**已知混淆**：三档总时长不同（×0.60 短 **5.3 %**），"更喜欢 0.60"可能是"更短"。
- **运行时一行未改**（改了会让 `--verify v1.2.2` 变红，而功能未经耳测）；PASS 后再实现 `PARADEE_ZH_PAUSE_SCALE`（默认 1.0 = 关）。
- 证据 [a0prime-reject §9](reference/research/a0prime-reject.md#pause-scale-page)；判据 `.tmp/bench/pause_scale/PREREGISTRATION.md`。

### 2026-12-07 14:30：**钳位方案作废 —— 量纲错、且运行时够不到模型内部停顿；改为整段波形的停顿缩放器（不动权重）**

- **作废的是实现方案，不是停顿轴。** 三条实测把「钳位到 310 ms」逐条否掉：
  - **量纲错（行总和 ≠ 单个停顿）**：这 24 句平均有 **7.9 个**句内静音段，**73 % 短于 100 ms**，
    只 **10 % 超过 310 ms**。587.5 ms 是它们的**总和**，没有任何单次编辑能「把总和压到 310」。
  - **sd 7 ms 是假操作的产物**：`min(行总和, 310)` 让 15/16 行直接变成 310 ⇒ sd 自然近零。
    可实现的「每段各自钳到 310」只删掉 **8.8 %** 静音，**只覆盖人耳偏好改动量的 22 %**。
    对照：**每段 ×0.6** 删掉 **40.0 %**（= 耳测赢的那一档）。
  - **60 ms 门限使旧数字系统性偏高**：0 门限下行总和比值 = **1.000 / 0.606 / 0.341**，
    与构造倍数**完全一致**；60 门限下是 **1.000 / 0.545 / 0.271**（短段随缩短而消失，掉得更快）。
- **更根本：运行时够不到这些停顿。** 同一批 24 句 `join=True` 与 `join=False` **逐字节相同（24/24）**——
  因为 `_join_piece()` 在 `is_first and is_last` 时原样返回，而这 24 行**全是单句**。
  ⇒ 页面上所有停顿都在**一次 ONNX 调用内部**；运行时插入的固定 170/290 ms **比模型自己的停顿还短**。
  这同时说明 v1.2.1 的 join 只减少**跨 piece** 死气，对**单句内部**停顿零作用。
- **改为：整段波形的句内停顿缩放器**（胜出的 ×0.6 本来就是这么造的）。在**交付音频**上实测（n=24）：
  | 项 | 结果 |
  |---|---|
  | 行内静音总和 | 836.7 → **507.1 ms**（**−39.4 %**） |
  | 总时长 | 6.22 → 5.89 s（−5.3 %） |
  | 被删样本最响者（相对峰值） | **−34.9 dB** ⇒ 全在 −40 dB 帧门以下 |
  | 保留样本逐样本相同 | **24/24** |
  | 切点最大跳变比（后/前） | **1.0000** ⇒ 无咔哒 |
- **下一动作**：实现 `PARADEE_ZH_PAUSE_SCALE`（默认 1.0 = 关）→ 三臂耳测 **交付 / ×0.75 / ×0.60**（钳位臂取消）。
- 证据 [a0prime-reject §8](reference/research/a0prime-reject.md#correction)；复现 `.tmp/bench/a0probe/{pause_units,clamp_vs_scale,clean_unit,join_owns_it,why_identical,ship_design,click_check}.py`。


### 2026-12-07 上午：**第三轮盲听判决 —— A0′ 停顿轴 PASS（倒 U 形状）+ 落后大模型的证据变强（不动权重）**

- **A0′ 预注册判据 PASS。** `pause_axis`（同一句话同一次合成，**只改句内停顿**，顺序固定）：
  **×0.6 被选 7/13、交付原样 ×1.0 被选 0/13**；只算 A/B 两类选择的配对 **7:0，p = 0.0156**；
  A 在 13 行里 **0 次**胜出（p = 0.00024）。判据（B 或 C ≥ A+2）**满足**。
- **但形状是倒 U，不是「越短越好」。** ×0.35 只赢 **1/13**，对 ×0.6 是 **1:7**（p = 0.070）。
  ~~⇒ 最优带在 ~310 ms 附近~~ ⇒ ⚠️ **量纲更正（12-07 14:30）**：那三个数是**行内停顿总和**
  （60 ms 门限），不是单个停顿。正确表述 = 「**行内停顿总和降到约 0.6 倍**最受欢迎，再降到 0.35 倍反而变差」。
- ~~**A0′ 实现方式定为训练侧**（改 `l_dur`）~~ ⇒ **两条都作废**：`l_dur` 够不到停顿（见下一节），
  目标值量纲也错。当前方案 = **整段波形的句内停顿缩放器**。
- **round3_protocol（24 行 = 12 zh + 12 cs，四系统拉丁方）**：**Qwen1.7B 8/15、VoxCPM 5/15、
  我们 1/15、教师 1/15**；两台大模型 **13/15，p = 0.0074**；位置无偏置（A4/B4/C4/D3，p = 1.00）。
- **合并三轮 n=38**：Qwen **19** / VoxCPM **12** / 我们 **4** / 教师 **3** ⇒ 大模型 **31/38，p = 0.00012**；
  **我们 4/38 = 10.5 %（随机 25 %）**，`p(≤4 | 0.25) = 0.039`。
  ⇒ **「我们相对两台大模型显著劣势」首次得到三轮一致支持**（前两轮只有 18/23）。
  教师与我们同档 ⇒ 仍支持「差距在我们自己的解码器/目标函数，不在教师」。
- **关键方法论（本轮最容易被搞错的地方）**：round3 里「选停顿最短」是 **11/15（p = 0.00015）**，
  但四档最短的位置 **10/15 行属于大模型** ⇒ 与「选大模型」**共线**，直接引用会得出错误因果。
  **条件置换检验**（固定「是否大模型」、只在同类内打乱选哪个槽，20000 次）后仍 **73 % vs 40 %，p = 0.0031**
  （只在大模型内 n=13：9/13 vs 38 %，p = 0.0107）⇒ **停顿是独立轴**。
  系统内部对照同向：Qwen 被选时停顿 **589** vs 未被选 **899 ms（−310）**；VoxCPM −99、教师 −36；
  排位制（是否低于本行中位数）**14/15 = 93 %，p = 0.0010**（zh 8/8、cs 6/7）。
- **收回上一轮的一个说法**：上轮写「停顿偏好是桶依赖的、cs 桶反转」，本轮更强证据不支持
  （`pause_axis` zh 8/8、cs 6/7；round3 zh 6/8、cs 5/7）⇒ 那是 16 行小样本里 1–2 行的波动。
- 证据 [round3-pause-verdict](reference/research/round3-pause-verdict.md)。


### 2026-12-07 凌晨：**两条偏好轴的侦察判决 —— A1 降级 + 混读协议 v2（不动权重、不改运行时）**

- **A1「谐波/相位」降级，判据本身先被证伪。** 最重要的一条：**相位早就是按构造锁定的**
  （`vendor/paradee/training/scripts/vhead.py:1-6,12-24`：`sum(sin(2π·k·cyc))`，所有谐波共用一个 `cyc`），
  真正的"脏"是**白噪声激励**（`:100`），而噪声同时是 `flat` 的唯一来源（噪声 ×0 ⇒ `flat` 0.4329→**0.0710**，`harm` 不动）
  ⇒ 两条轴不由同一个旋钮控制。
- **判据可被零参数后置滤波刷过**（n=24，交付 int8，仪器 `hnr2.py` 未改）：**相位全打乱让 `harm` 上升 +0.0078**
  [+0.0065,+0.0092]（⇒ `harm` 对相位**不是单调依赖**）；**20 行 numpy 的 2–8k 梳状拿到 Δharm +0.0236**
  [+0.0196,+0.0276]，**已越过 +0.02 判据门**且 `flat` 不变；单参数 6–8k 梳状 +0.0213 且 `flat` −0.0976（比 VoxCPM 还"干净"，但几乎肯定更闷）；
  换音色串位 +0.0355。⇒ **拿 `harm ≥ +0.02` 当唯一 PASS 门的实验卡本身无效。**
- **判决：A1 降级为 A1′（半天、零重训）**——把"纯 EQ 刷到 harm=0.2048"的版本跟交付版做 **n=24 否决式耳测**：
  人耳也偏好 ⇒ `harm` 被确认为有效代理，**且白拿一个零成本可交付改动**；人耳不偏好 ⇒ `harm` 判据作废，A1 连同训练侧后续一并关闭。
  **在它出结果前不开训练侧探针。** 顺带纠正：`--mod-weight` 的脉冲路径在 v2 head 里**已训练并收敛**（ch4–ch7 |w|mean 0.054–0.063）。
- **混读协议 v2 + 双仪器首测**（用户指定：混读进协议、同时报两仪器）。修掉第二轮三个**真缺口**：
  ① 首尾静音**只裁不补**（只是上界；v2 补零到精确 100/150 ms，96/96 实测 spread **0.000**）；
  ② **VoxCPM 44.1 kHz 混在 24 kHz 里**（v2 统一重采样）；③ 槽位偏置（v2 用旋转拉丁方，每系统每档恰好 6/24）。
- **混读读数（n=12/桶，逐句，`ref_norm`）**：**学生 vs 教师 CONSISTENT** —— CER −0.048/−0.045、英文词召回 **+0.083/+0.083**
  （Whisper/Paraformer 同向同值），但优势**只在 2/12 行**（10 行平、0 行差）⇒ 正确表述是"10 平 2 好 0 差"，不是"83 % 更好"。
  **学生 vs Qwen1.7B INSTRUMENT-DEPENDENT** —— Whisper −0.021 vs Paraformer +0.024，**方向相反 ⇒ 不可判**。
- **抓到一个口径 bug（补进 AGENTS §2 #12）**：`ref` 与 `ref_norm` 混用。实测 24 条里仅 4 条含数字，
  就足以把 zh 桶 CER 从 **0.0490 抬到 0.1092**（共模 +4.4…+6.0 pp），而共模偏差**配对比较完全看不出**。
  已否证"ASR 假设需要过 an2cn"的说法（96 条 `hyp` 无一条含阿拉伯数字）。
- **A0′ 页面已核验**（自己测的，不信构建自述）：16 行 × 4 档 = 64 wav，零缺失零孤儿；
  内部停顿 **587/312/157 ms**，A/B/C 响度 spread **≤0.5 dB**、停顿单调 **16/16 通过**。⇒ 页面确实只动句内停顿。
- **附带发现（会改旧结论的引用方式）**：**停顿偏好是桶依赖的**——zh 桶我们最长（807 ms vs 大模型 687），
  与"停顿短被选 9/16"一致；但 **cs 桶反转**（我们 629 最短）。另：上一轮 VoxCPM `harm=0.205` 本批**未复现**（四系统 0.167–0.175），
  原因是我们这批统一重采样到 24 kHz，而**重采样会改 2–8 kHz 谐波结构** ⇒ 引用旧 `harm` 必须注明素材采样率。
- 证据 [preference-axes-2026-12](reference/research/preference-axes-2026-12.md)；页面 `out/listen/round3_protocol/`（24 行 = 12 zh + 12 cs，槽位平衡）。

### 2026-12-06 深夜：**v1.2.2 基准冻结 —— 权重零改动，登记当前运行时（不动权重）**

- **为什么新建 v1.2.2**：`freeze_baseline --verify v1.2.1` 一直 **FAIL**——`scripts/paradee_zh.py` 冻结后又被两个**有意**提交改过
  （`2551361` 加 `__version__`/`_selftest`，纯新增；`43033fc` tolerant 的 OOV 修复改成按上下文判断，**strict 仍默认**）。
  漂移的只有运行时；**权重 `1edd554d…` 与 config `dc33abe5…` 一个字节没动**（`--verify v1.2` 仍 PASS）。
  `baseline/README.md` 禁止原地改写已冻结 manifest ⇒ 新建 v1.2.2（`supersedes: v1.2.1`），**v1.2.1 原样保留、其 FAIL 是如实记录**。
- **工具扩展（schema 2→3，自检 8→14 项全绿）**：`--weights-identical-to <旧版本>` 在**拷贝之前**断言 onnx+config 哈希等于旧基准（不等即 ABORT，
  且不留 staging/manifest）；`--include PATH` 把交付运行时字节落到 `runtime/` 并哈希进 `runtime[]`，参与 `--verify`。
  动机：v1.2.1 当时只能**手写** manifest，且"只登记权重、没登记运行时"⇒ 运行时漂移不可检测。
- **冻结内容**：`--verify v1.2.2` **PASS 10/10**；`weights_identical_to: v1.2`；`runtime/paradee_zh.py` **51,063 B / `f4315fd3d15a`**。
  v1.0/v1.1/v1.1.1/v1.2 逐版本 `--verify` 全 PASS（旧基准未被碰）。
- **运行时证据全部重测**（拒用 11-25 旧读数，那批早于 tolerant 改动）：验收 **6/6 PASS**、RTF 1T **37.4×** / 2T **53.3×** / 4T 75.6×（空载）、
  `input_battery` **31/31 + 24,000 句 0 改写**、G4 G2P **113+110+109（OOV 0）**、金句 **34 句**、金句中文 CER **6.32 %**。
  附加结论：31 条输入与 24k 语料的判定 `rows` 与 11-25 **逐条相同** ⇒ tolerant 的上下文修复不影响"本来能读"的文本。
- **交付产物零改动**：`models/paradee_zh_en_v1.2.1/` 一个字节未动。证据 [v122-baseline](reference/research/v122-baseline.md)。

### 2026-12-06 晚：**第二轮盲听判决 —— 两条可测的偏好轴（不动权重、不改运行时）**

- **结果**（24 行 / 16 判定）：Qwen1.7B **7** / VoxCPM **5** / 学生 v1.2.1 **2** / 教师 **2**；合并两轮 23 判定句 = 11/7/3/2，**"两家大模型 18/23" p=0.0053**（单轮 12/16 p=0.038，位置无偏置 p=0.11）。
- **判决 1（新）**：偏好轴是**句内停顿**不是总时长——"句内停顿最短者被选中" **9/16, p=0.0075**；"总时长最短" **0/16（反向）**；音高动态 3/16、谐波 5/16、平坦度 6/16 均不显著。⇒ **A0（裁首尾静音）作废**（用户判断正确），改为 **A0′ 只压句内停顿**；若成立，改 `train_text.py` 的 `l_dur` 目标（训练侧），不是运行时剪辑。
- **判决 2（新）**：VoxCPM 的谐波突出度 **16/16 行最高**（0.205 vs 0.176–0.181），且它被选的 5 行 **5/5** 都是该项最高 ⇒ **"干净"是独立于"不拖"的第二条真轴** ⇒ **A1（相位/谐波）升级为第 2 优先**，A2（F0 重训）因 0 预测力降级。
- **页面**：`out/listen/pause_axis/index.html`（16 行，仅改句内停顿 ×1.0/×0.6/×0.35 + Qwen 参照，响度与首尾统一、顺序固定看趋势）。
- **混读**：同 12 句学生 Whisper CER 2.23 % / 召回 96.2 %，教师 3.18 %/88.5 %、Qwen 3.94 %/88.5 %、VoxCPM 4.31 %/88.5 %；200 句口径 3.71 %/86.2 % vs 5.75 %/80.9 %；漏读 **89.8 % 共模**（教师也漏）⇒ 不是解码器独有缺陷。

### 2026-12-06：**盲听复盘（用户第一轮）+ 第二轮页面（不动权重、不改运行时）**

- **用户第一轮（12 行）**：5 行"差不多"，7 行判定 = Qwen1.7B **4** / VoxCPM **2** / 学生 v1.2 **1** / 教师 **0**；n=7 功效 0.32，只看方向。
- **混淆项（已承认）**：第一轮没归一化播放条件 —— Qwen 响 **+1.4 dB**、首尾静音少 **800 ms**（12/12 最短、11/12 最响）⇒「选 Qwen」与「选最响最短」不可分。第二轮已统一 −23 dBFS + 首尾 100/150 ms。
- **流程更正**：第一轮是 torch 评测音频（`out/eval/g3_v12`），不是交付路径；交付 int8 重渲 200 句 UTMOS 3.5595 vs 3.5718（−0.0122，地板量级），结论不变。
- **新缺陷（产品面）**：交付 int8 单句首+尾静音 **933 ms = 时长 13.8 %**（lead 246 / tail 687），`join` 对单句 no-op ⇒ 单句首尾从未被裁；裁到 100/150 ms 省 **683 ms/句（10.1 %）**。判据不能用 UTMOS（奖励静音），用物理量 + n=60 否决式耳测。
- **中英混读（项目特性）**：200 句同仪器 v1.2.1 Whisper CER **3.71 %** / 英文词召回 **86.2 %** vs 教师 **5.75 % / 80.9 %**（−2.04 pp）；Qwen1.7B 2.68 %/91.5 %（n=24）、VoxCPM 4.31 %/88.5 %（n=12）。
- **页面**：`out/listen/ceiling_round2/index.html`（交付路径 + 归一化 + 12 中文 + 12 混读，24 行）、`out/listen/mixed_ceiling/index.html`（纯混读 12 行）。

### 2026-12-05 晚：**教师天花板核查 —— 四系统同音色对照（不动权重、不改运行时）**

- **用户提问**：① 之前让盲听的网页到底是哪个文件；② 实际听感怀疑"教师 Kokoro-zh 本身质量不高 → 技术路线有天花板"，要求深度发散调研还能往哪走。
- **盲听文件**：`out/listen/v121_join/index.html`（v1.2.1 接缝/死气，24 对否决式，P-J7 未做）；本轮新增 `out/listen/quality_ceiling/index.html`（12 句 × 4 系统同音色，答案 `key.json`）。
- **本机对照（zh held-out 200 句；VoxCPM 40 句）**：学生 v1.2 UTMOS **3.5718** / CER **8.49 %**；教师 **3.9522** / **8.84 %**；Qwen3-TTS-1.7B-Base-4bit 教师音色克隆 **4.0557** / **8.70 %**；VoxCPM1.5 克隆 **3.7303** / **7.71 %**；Qwen3-TTS-0.6B（异音色）**2.8180** / **10.19 %**。
- **判决**：**教师→1.7B 只 +0.103（148/52）**，**学生→教师 −0.381（196/200）** ⇒ 按仪器，最大的可测落差在**我们自己的解码器/目标函数**，不在教师；异音色 0.6B UTMOS **−1.134** 而 CER 只 +1.35 pp ⇒ **UTMOS 跨系统不可排序**，跨系统结论只能耳测。
- **方向**：门内 A1 相位/谐波 buzz 修复（0 参数，1–3 天）与 A2 F0 目标/掩码重训（≈10 h）优先；门外只有 int4 QAT 16–18M（8.8–9.5 MB）与双轨产品（8.46 MB 默认 + 可选 1.7B 质量档）；re-target 仅作"耳朵判教师明显更差"时的保留路径。证据与判据 [teacher-ceiling-2026-12](reference/research/teacher-ceiling-2026-12.md)。

### 2026-12-04 傍晚：**Pages ⇄ Space 互链 + 模型页 Space 面板（不动权重、不改运行时行为）**

- **用户提问**：别的 HF 模型页有 "Spaces using this model"，我们为什么没有。
- **答案不在模型卡**：那个面板由 **Space 卡片的 `models:` 字段**反查得到（模型页 HTML 的 `LinkedSpaceList` / `linkedSpaces:[{id:"greenerdalii/paradee-zh-demo",running:true}]`）；模型卡写多少链接都不会生成面板。修复 = `release/space/README.md` 加 `models: [greenerdalii/paradee-zh-8m-bilingual]`，并把这条纳入 `build_space.py` 的卡片门（缺了不报错、只是面板消失 —— 静默失败）。
- **双向互链**：Pages 站 14 页头部统一 **▶ Listen / ▶ 直接听** 胶囊 + 页脚 Space/模型卡两条；Space 页面页脚四条（本页 / 图解导览（中英七章）/ 模型卡 / 源码与文档）。
- **站点仍离线**：`check_presentations.py` 改为按用途判外链——资源（`src=`/`@import`/`url()`）一律禁，`<a href>` 只允许 `site_lib.EXTERNAL_LINKS` 的两个目标且每页必须带 Space 链接；负向测试（注入 example.com）复现双 FAIL。
- **验证**：模型页已出现该面板（截图 + HTML `linkedSpaces running:true`）；嵌入页 e2e 仍 4 线程 / 192 ms / 4.35 s（22.7×）/ `waveHash 3942685286` / 零 error；六道门 + `build_web_demo --verify`（p1–p7）全绿。

### 2026-12-04 下午：**修 Space 嵌入页空白（CORP）+ 模型卡徽章墙/导航（不动权重、不改运行时行为）**

- **用户报障**：Space「不能正常访问和载入」。复现：直接开 `.static.hf.space` 一切正常，开 `huggingface.co/spaces/...` 是空白。
- **根因（CDP 一手证据）**：父页 `huggingface.co` 发 `COEP: require-corp`，跨源 iframe 的**文档**必须自带 `Cross-Origin-Resource-Policy`，缺了整份文档被丢：`ERR_BLOCKED_BY_RESPONSE.NotSameOriginAfterDefaultedToSameOriginByCoep`（`type=Document`，`blockedReason=corp-not-same-origin-after-defaulted-to-same-origin-by-coep`）。原 `custom_headers` 只有 COEP + COOP。
- **修复**：① 卡片补第三条 `cross-origin-resource-policy: cross-origin`（静态 Space 允许的就是这三条）；② `demo/app.js` 的 `numThreads` 由 `window.crossOriginIsolated` 决定，拿不到就退单线程并在状态栏写明（原来会直接抛错）；③ `build_space.py` 新增两条构建门（卡片三条 header、`app.js` 有隔离回退）。
- **修复后实测**：嵌入页 `crossOriginIsolated=true`、**4 线程**、模型加载 **5,252 ms**（冷缓存走 CDN）、预置句 **211 ms / 4.35 s ⇒ 20.6×**、`waveHash 3942685286`、零 console error；裸 `http.server`（零 header）**1 线程**、12.9×、`waveHash 2239433380`——两条路径都可用。
- **上传路径再更正**：`hf repo create --exist-ok` / `hf upload --repo-type space` 在**已存在**的静态 Space 上仍 402（都重发不带 `space_sdk` 的 `POST /api/repos/create`）⇒ `build_space.py --upload` 改走 `repo_info` + `HfApi.upload_folder`。
- **模型卡（`release/README.md`）**：徽章墙 8 枚（Space / GitHub stars / CI / Apache-2.0 / 8.46 MB / 7.885M / 35–37× RTF / onnxruntime 1.30）+「▶ 无需安装，浏览器直接跑」CTA + `Contents` 导航（12 条，全部有显式 `<a id>`；上传后在线上 HTML 里逐条校验 `id` 存在）+ `## Try it` 三路由表 + 中文摘要加 Space 入口；三张图重渲（PNG 不变）。
- **验证**：嵌入页 CDP 端到端（加载 + 预置句合成）、直接 URL CDP、零 header 静态托管三条路径全过；`check_release_hygiene` / `check_doc_links` / `check_docs_i18n` / `check_repo_structure` / `make_figures --check` / `build_web_demo --verify`（含 p7）全绿。

### 2026-12-04 上午：**浏览器 demo 支持传输压缩 + HF 静态 Space 上线（不动权重、不改运行时行为）**

- **背景**：用户选择「先 B 再 A」——先把 demo 做成不依赖服务端压缩的形态，再上线静态 Space。调研结论（[hf-space-feasibility](reference/research/hf-space-feasibility.md) §0–§6）指出静态 Space **不做 gzip**，首屏会从 10.87 MB（gzip）变成原始字节；且免费账户**建不了 Gradio/Docker** Space。
- **B：`--gzip` 构建开关**（默认关，原有构建逐字节不变）：9 个大头文件额外产出 `gz/<path>.gz` + `gz/manifest.json`；页面 `createAssetLoader` 读 manifest 后自己解压并校验长度/sha256；ORT wasm 走 `env.wasm.wasmBinary` 直喂；G2P 词表走 `fetchAsset` 钩子。新增 `--prune-raw` 产出只含 `.gz` 的托管载荷，新增 **p7 COMPRESSED** 门。
- **实测**：静态托管首屏 **23.44 MB 原始字节 → 10.88 MB**（等于服务端 gzip 档位）；托管载荷 **20.07 MB / 21 文件**（裸 53.0 MB）；模型加载 738 → 746 ms（解压+校验 ≈ 8 ms）。等价性用 headless Chrome + CDP 在同一棵树上切换 manifest 验证：预置句 `waveHash 2239433380`、混读输入 `722667308`，两种模式**逐字节相同**。
- **A：静态 Space** `greenerdalii/paradee-zh-demo`：`sdk: static`、`app_file: index.html`、`custom_headers` 开 COOP/COEP（多线程 wasm）；组装脚本 `scripts/build_space.py`（断言 + 可选 `--upload`）。README / 中文 README / 模型卡都加了入口。
- **两个发布坑**：`hf upload --repo-type space` 免费账户 402（CLI 重发不带 `space_sdk` 的 create）⇒ 先建仓再 `HfApi.upload_folder`；Space 模板 `.gitattributes` 把 `*.gz` 划进 LFS 而本机无 git-lfs ⇒ 给 `gz/**` 解除 LFS 后走 API。
- **新口径**：线程数改变波形（单线程 2239433380 / 4 线程 3942685286，同句同 seed 同样本数）⇒「逐字节相同」只限同一配置。
### 2026-12-03 晚：**文档打磨 —— 中英 README 对齐重写 + 模型卡重排 + HF Space 可行性（不动权重、不改运行时）**

- **中英 README 对齐（用户指出的不一致）**：`README.zh-CN.md` 只有 **78 行**且停在「内部工程速查表」形态（版本 / 产物路径 / 训练链命令），而 `README.md` **242 行**是面向读者的结构（quickstart / 评测表 / 三张数据图 / 浏览器 demo / 许可）——两份文档讲的是两个不同的项目。以英文为基准重写两份：**12 节一一对应**（**262 / 243 行**），补 `Contents` 锚点、Python 3.11+ 与「不需要 GPU / 推理不联网」前提、**部署代价**行（8.46 MB 权重 / 138.8 MiB 运行时 / 567 MB 峰值 / 374.7 MiB 安装）、`Project status`（质量线已关、稳定契约、内部工程文档保持中文）、文档表增「语言」列。
- **HF 模型卡 396 → 354 行**：按「一句话 → At a glance → Resources → Quickstart / Samples → Evaluation → 上游关系 → 足迹 → 训练 → Uses / limits → 确定性 → 许可 → 中文摘要」重排；**新增顶部语言入口**（`#中文摘要` 锚 + GitHub 中文 README 绝对链接）；**修口径混用**（中文摘要原写「中文 CER 8.44 %（教师 8.66 %）」，那是另一套集合的读数，改回 held-out 600 的 **8.49 % / 8.84 %**）；RTF 统一为 **35–37× / 53–55×**（同权重、两次测量会话；原文只写 35.3×）；删掉已过期的「no web build ships」（浏览器 demo 与 Pages 站均已发布）。
- **HF Space 可行性（只调研，未创建）**：结论 **能做**，推荐 `sdk: static` + 直接上传 `out/demo`（现成产物、零改造）；免费账户可建、静态 Space 不跑容器故**不休眠**、`custom_headers` 可开 COOP/COEP（⇒ 多线程 wasm）；**免费账户建不了 Gradio/Docker**；**最大代价是静态 Space 不做 gzip**（首屏 **43.6 MB 原始字节** vs 文档假设的 10.9 MB gzip）⇒ 要发就发 `.gz` + `DecompressionStream`。证据 [hf-space-feasibility](reference/research/hf-space-feasibility.md)。
- **验证**：`check_doc_links` / `check_docs_i18n` / `check_release_hygiene` / `check_repo_structure` / `make_figures --check` 全绿；模型卡改动后重渲染三张图（**PNG 字节不变**，只有 `release/figures/manifest.json` 的输入哈希更新）。
### 2026-12-03 下午：**上线 GitHub + Pages + Release + HuggingFace（不动权重、不改运行时）**

- **GitHub public**：`github.com/green-dalii/paradee-zh`，408 commits / 274 文件 / 6.6 MB。首推 CI **三绿**（contract py3.11+py3.12、front end py3.12，55 s），第二次 push（Pages）同样三绿。
- **Pages**：`https://green-dalii.github.io/paradee-zh/` —— 双语图解站（14 页）直接可读；README 顶部与仓库 homepage 都指向它。
- **Release `v1.2.1`**：3 个资产（int8 onnx / config / VERSION.txt），实测 `gh release download` 后 sha256 与 `VERSION.txt` 一致；README 的「浏览器 demo」前置步骤现在真的能跑通。
- **Tag**：`v0.0.1` + 补打 `v1.0.0`/`v1.1.0`/`v1.1.1`/`v1.2.0`/`v1.2.1`（锚 = `baseline/*_manifest.json` 的 `git_commit`）。
- **HuggingFace**：`huggingface.co/greenerdalii/paradee-zh-8m-bilingual`（public）。首次真上传暴露两个坑并已修进 `--upload`：**Xet 传输在本地网络下卡死**（`HF_HUB_DISABLE_XET=1` 才通）、`hf upload` **没有 `--public`**。
- **上游归属**：模型卡 + README 新增「Relationship to Paradee / Built on Paradee」——论文 `arXiv:2610.06817`、上游模型 `Paradee-8M-v1.3`、继承项 vs 本项目增量（普通话 + 句内混读；上游 v1.3 是 en/hi/fr/es、一句一语言、不支持中文）。
- **图**：`scripts/make_figures.py` 从数据生成三张图（held-out vs 教师 / 横向 size-vs-CER / 真实占用），`--check` 断言「图里的数字仍逐字出现在模型卡里」并进 CI；三图同时嵌 README 与模型卡，随 HF 发布目录上传。
### 2026-12-03：**发布工程收口 —— CI 首推可绿、HF 产物可校验、版本标签补齐（不动权重、不改运行时）**

- **背景**：用户要求把项目推到 GitHub 与 HuggingFace，先做就绪度审计。审计结论是「内容与合规 A，工程交付链路 F」——直接 push 会 **CI 红**，直接上传会发出 **12-01 的旧产物**。
- **修 CI（两条独立红因）**：① py3.10 leg 与 `onnxruntime==1.30.0` 不兼容（PyPI 只有 cp311–cp314 轮子）⇒ `requires-python >=3.11` + matrix `[3.11,3.12]`；② `frontend` job 的 `REQUIRE_FRONTEND=1` 把「缺 gitignore 产物」判成失败（模型 onnx、浏览器词表 ×2）⇒ 新增 `PARADEE_ZH_REQUIRE_ARTIFACTS`，产物缺席 skip、前端缺席 fail；`test_phoneme_contract` 补 `importorskip("misaki")`。
- **修 HF 发布物**：`build_hf_release.py` 原来只做「自洽校验」，现在加三道 —— **与当前源逐字节比哈希**（freshness）、**目录禁 junk**、**SHA256SUMS 交叉校验**；重建后 **32 文件 / 45.13 MB / freshness 24/24 / 零 junk**，`--check` PASS。另加 `--upload`（验 `hf auth whoami`、拒绝镜像 endpoint）。
- **标签**：按 `baseline/*_manifest.json` 的 `git_commit` 补打 `v1.0.0`(`3956f42`) / `v1.1.0`(`9959b1c`) / `v1.1.1`(`da239ac`) / `v1.2.0`(`073fdbd`) / `v1.2.1`(`be3dc5e`) 五个 annotated tag；`v0.1.0`–`v0.4.0` 无 commit 锚，不补。
- **验证**：干净 clone 上 py3.12 / py3.11 两档 `pip install -e ".[dev]"`+selftest+pytest 全绿、5 个文档门全绿、`REQUIRE_FRONTEND=1` 全绿。执行记录与命令 → [hf-release-readiness §12](reference/research/hf-release-readiness.md)。
### 2026-12-02 晚：**展示层第二轮 —— 中英双语 + 费曼/3b1b 讲解升级（不动权重、不改运行时）**

- **做了什么**：给 `docs/presentations` 加**中文站**（`zh-CN/` 七页，页头 EN/中文 开关 + `hreflang`），并把七章的内容按费曼/3b1b 标准重写：**先直觉、再机制、最后可自检**。生成器改成「一页写一次、渲染两次」——`site_lib.py` 的 `L(english, chinese)` 负责正文，`UI` 表（62 键）负责标签，同一张表也序列化进 `data.js` 供前端图表用，所以**图注与图表坐标轴不会各说一套**，两种语言也不会。
- **新增教学组件**：`stepper()`（分步构建，无 JS 时全展开）、`check()`（章末 3 题自测）、`char_diff()`（真实句子逐字对齐 + 自算 CER 并断言等于记录值）、`tone_contour()`（四声示意曲线）、`bit_tiles()`（fp32 vs int8 位数）。
- **新增门**：`check_presentations.py` 扩到 14 页 + 零外链 + 按目录解析的链接/锚点 + **两语言结构逐项相同**（`h2 id` 序列、figure 数、`data-chart` 列表、table 数）+ 中文页必须真有中文；`tests/test_docs.py` 四条。
- **验收**：`check_presentations` PASS、`pytest` 全绿、14 页在 1440 / 390 两档 **无横向溢出**、stepper 交互实测可用、深色/打印/reduced-motion 可用。
- 细节与逐条清单 → [CHANGELOG](CHANGELOG.md) `[Unreleased]`。

### 2026-12-02 下午：**展示层重写 —— `docs/presentations` 七页图解站（不动权重、不改运行时）**

- **做了什么**：新站 7 页（index / background / model / training / benchmarks / journey / limits），英文正文、面向第一次来的读者；**生成**而非手写（`tools/build_site.py` + 一套外壳/图表组件），数字只来自 `release/benchmarks/table.json`、`sizes.json` 与 `site_lib.py` 里带出处的常数。
- **为什么**：旧的两份展示（`pipeline-deck` 8 页 = 接手人地图；`exp-report` 单页 = 汇报）信息组织重叠、受众混杂，且都有手工抄写 bench 数字的路径 —— 图表与图注各说一套时无法检查。新站把「数字只能来自 JSON」「图注说该看什么」「每张图附数字表」做成构建期与 CI 可验证的性质。
- **新增门**：`scripts/check_presentations.py`（产物齐全 / `--check` 与源同步 / 零外链 / 站内链接与锚点 / 七页外壳互链 / `data.js` 六指标逐系统等于 bench JSON）+ `tests/test_docs.py` 两条；CI 的 `contract` job 增加一步。
- **移除**：`reference/pipeline-deck/`、`reference/exp-report/`（内容合并进新站，历史条目保留并标注取代关系）。
- 验收：`check_presentations` PASS；无头 Chrome + CDP 在 1440 / 390 两档全页无横向溢出，深色/打印/`prefers-reduced-motion` 可用。

### 2026-12-02 凌晨：**浏览器 demo 支持中英双语 + 页面 normalize 层修复（都不动权重）**

- **Fixed 音素契约（e2e 报告）**：含 `/` 的句子点合成抛 `phonemes ❓ are not in the vocabulary`。中文前端对任何读不出的符号都返回 `❓`，而 `❓` 不在 171 符号词表里。修复 = 把「模型只收自己的字母表」做成唯一边界：`demo/core.mjs::repairPhonemes`（tolerant 策略移植，页面与 `--verify` 共用）+ Python `_repair_oov` 改成**上下文内判 offender**（单独探测会误删「价格 ￥99」里的 `￥`）。`--verify` 新增 **p6 CONTRACT**（10 条符号电池，oov=0、不过度丢弃），`tests/test_phoneme_contract.py` 钉 Python 侧。headless Chrome e2e：报告句 508,200 样本一次成功、只丢 `/`。
- **Changed 页面 UI**：结果卡片上移到输入下方，新增「▶ 播放 / ■ 停止」，统计表加「模式 / 音色」「跳过的符号」，预置句移到结果之后。

- **Fixed 页面漏掉运行时 normalize 层**：`createG2PBrowser()` 的 `prenorm` 默认 `false`，页面因此跳过
  `normalize_text(text, "zh")` —— `12,500 元` 读成「十二、五百元」、`2026-08-14` 读成「二千零二十六负八负十四」。
  现在 `g2p.mjs` 导出 `PAGE_OPTS = { prenorm: true }`，页面与 `--verify` 共用同一个对象（此前 verify 手写
  `{ prenorm: true }`，与页面不同步 ⇒ 门是绿的、页面是错的）。固定句与 Python 逐字符相同。
- **Added 英文 G2P（浏览器）**：`scripts/browser_g2p/en_g2p.mjs`（`misaki.en` 移植：lexicon / 缩写拼读 /
  `-s -ed -ing` / 数字货币 / `num2words` / `retokenize` / `resolve_tokens` 逐行；spaCy 的分词与词性换成规则版）
  + `build_en_data.py`（lexicon 178,815 + 预计算 espeak 回退 135,993）→ **2.58 MB gzip**。
  **实测**（n=300 → 465 行）：整句完全相同 **86.24 %**、字符精度 **99.66 %**；纯英文 99.51 %、中英混读 99.96 %、
  `misses=0`。**拒绝 espeak-ng wasm**：逐句相同 0/100、字符精度 92.24 %（改英文读音）+ GPL-3.0 与"发布件不打包 espeak"冲突。
- **Changed 页面按语言按需下载**：纯中文 6.43 MB、纯英文 2.58 MB、混读两份；含汉字用中文音色、纯英文用英文音色
  （与 `resolve_voice` 语义一致）。`<EN:…>` 桩从"页面拒绝"改成"页面不再产生"。
- 门：`tests/test_en_g2p.py`（一致性门 + 体积自检）；`tests/test_demo_g2p.py` 的 p2 改为"英文必须被读出"。
  细节与复现 → [browser-g2p-port §9](reference/research/browser-g2p-port.md)。

### 2026-12-01 深夜：**仓库结构收敛 —— 位置、冗余与文档一致性**

- **新门 `scripts/check_repo_structure.py`（进 CI）**：根目录 allowlist（新根文件必须有意识加进去）、
  `docs/` 与根文档必须出现在 `docs/README.md` 索引、`scripts/` 只允许代码与白名单运行期数据、
  `tests/fixtures/` 只放数据、`docs/zh-CN/` 与 `docs/en/` 必须成对同构。动机：项目把"文档随手放根目录"
  变成了默认行为，靠自觉挡不住，改成门。
- **中文部署文档归位**：`DEPLOY.md` → `docs/zh-CN/deployment.md`；根目录只留一个指向新路径的 2 行存根
  （旧书签/issue/Release note 里的链接不失效）。`check_docs_i18n.py` 新增强制项：英文/中文部署文档互链 + 存根必须指向新路径。
- **夹具与代码分开**：`scripts/g2p_b1_gold.jsonl`、`scripts/g2p_b1_phrases.json` → `tests/fixtures/`
  （新增 `tests/fixtures/README.md` 说明来源与用途）。`scripts/golden_zh_en.json` **留原处**：它是冻结基准输入
  （sha256 记在 `baseline/v1.2.1_manifest.json`），跟着 `verify_artifact.sh` 一起发。
- **新增 `scripts/README.md`**：把"为什么运行时模块在 scripts/、哪些是随包数据、哪些是工具/门禁/驱动"写清楚；
  数据白名单只保留 `golden_zh_en.json` 与 `large_pinyin_corpus.json`（后者必须与 `paradee_zh.py` 同目录）。
- **修正依赖口径（与 24630b3 对齐）**：默认 `.[zh,en]` 不再安装 torch 后，`README.zh-CN.md`、
  `docs/zh-CN/deployment.md`、`docs/en/faq.md`、`docs/en/deployment.md` 仍写"运行期需要 torch / 英文句会拉进
  spacy+torch ≈330 MB"——已改成"torch 不需要（`en-full` 才保留）"，纯中文 567 MB 的说法不变。
- **模型卡按 HF 标准补齐**：`release/README.md` 增加 `pretty_name` / `model-index`（Hub 上直接渲染评测表）、
  Resources 表（仓库/文档/评测/自检/基准/引用）、Model Details（结构、参数、量化、I/O、音色、确定性）、
  Uses（直接/下游/越界）、Bias, risks, and limitations（合并原 Limitations，补数据来源偏差与误用风险）、
  Model card contact；体积/评测数字一个没改。`check_release_hygiene.py` 在 `.[dev]` 下用 PyYAML 真解析 front matter
  （grep 不够：坏的 `model-index` 能上传但 Hub 渲染不出来）。
- **清理**：`.gitignore` 加 `.agents/`（git worktree 会在仓库内建完整 checkout，看起来像"根目录文档重复"）；
  删掉未跟踪的 `.DS_Store` / `.pytest_cache` / `egg-info`。
- **为什么**：用户问"根目录和 `.agents` 下为什么有重复的项目元文档"。核实：`.agents/worktrees/` 是**同一个仓库的
  git worktree**（不是副本，已随分支合并删除）；但审计同时确认了三处真问题——根目录 `DEPLOY.md` 与 `docs/` 体系
  不一致、测试数据混在 `scripts/`、以及依赖口径与体积修正不同步。根目录 17 个文件（README/LICENSE/
  CHANGELOG/CONTRIBUTING/CODE_OF_CONDUCT/SECURITY/SUPPORT/CITATION/NOTICE/AGENTS/ROADMAP）是 GitHub 与 agent 约定，
  保留不动。

### 2026-12-01 晚（分支 `docs/en-default`）：**文档国际化 —— 默认语言改英文**

- `README.md` 改英文默认 + `README.zh-CN.md` 中文版互链；`CONTRIBUTING.md` 英文 + `CONTRIBUTING.zh-CN.md`；`DEPLOY.md` 中文（2026-12-01 移到 `docs/zh-CN/deployment.md`）+ 新英文 `docs/en/deployment.md`。
- 新增 `docs/README.md` 文档总索引、`CODE_OF_CONDUCT.md`、`SUPPORT.md`、PR / feature-request 模板；`pyproject` 补 `readme` 与 Documentation URL。
- 新门 `scripts/check_docs_i18n.py`（默认语言 / 互链 / 必需文档）进 CI；`check_doc_links.py` 覆盖 25 文件、`check_release_hygiene.py` 覆盖双入口。
- `configs/config_zh.json` 入库（2502 B 规范 config）：CI 与前端测试不再依赖 gitignored 的 `data/config_zh.json`（`voices.py` 加 fallback，`tests/test_docs.py` 锁契约）。
- 隔离方式：独立 worktree + 分支，未触碰 `main` 上正在进行的 benchmark/demo 会话。

### 2026-12-01 晚：**演示支持任意中文输入 + 横向表第 2 轮（都不动权重）**

- **浏览器演示「任意中文输入」（决策 #22，用户拍板做）**：`scripts/browser_g2p/g2p.mjs` 接入 `demo/`，
  页面改为「预置句 / 任意文字」两条入口**共用同一个合成函数**；JS G2P 与 6.43 MB gzip 词典**懒加载**
  （首屏 `/g2p/` 请求 0，首屏 gzip 只 +3.7 KB），**英文段检测到 `<EN:…>` 桩就拒绝**（不静默乱读）。
  实测（Chrome/Tabbit，1 wasm 线程）：词典首载 **4.4 s**（HTTP 缓存 1.1–1.6 s）、G2P **p50 ≈1 ms**、
  任意文字合成 **367–387 ms**（预热）；`--verify` **5 项全 PASS**：7/7 预置句逐字符、固定用例
  （`12,500` / `2026-08-14`）与 Python 全等、体积 == `sizes.total_shipped_full`（0 B 偏差）、9 条 chunk 断言不回归。
- **横向表第 2 轮（P1-3 续）**：新增 **MeloTTS**（51.85 M / MIT / 44.1 kHz）与 **PrimeTTS v2.1**
  （37.9 M / Apache-2.0 / 16 kHz / 中英混读 + 实体规范化）；Kokoro 行改名 `v1.1-zh (zf_023) + v1.0 (af_heart)`；
  Piper 参数量修正 **15.65 M**（旧表把字节数当参数）。体积改**四列**：参数 / 权重 / 运行时 / 安装。
  结果（同 400 句同仪器）：zh CER **1.36 / 2.34 / 10.35 / 6.24 / 8.88 %**（ours/Kokoro/Piper/MeloTTS/PrimeTTS）；
  en WER 0.16 / **0.08** / 0.23 / 0.85 / 3.81 %；cs CER **3.70** / 4.40 / n-a / 13.05 / 10.73 %；英文词召回 **0.877** / 0.864 / n-a / 0.633 / 0.724。
  **核心文本**仍不如教师（1.58 vs 1.13 %），但比同量级选手好 2.4–4.8 倍；聚合第一仍来自运行时规范化。
  体积：权重 **8.1 MiB**（第二名 111.5 的 1/14）、运行时 **138.5 MiB**（第二 243.9）、
  安装 **908 MiB 不是最小**——566 MiB 是 `misaki[en]` 拉进来的 torch，中文路径不 import（README 已写清三个口径）。
  预注册与中止规则见 [public-benchmark-candidates](reference/research/public-benchmark-candidates.md)；
  结果见 [public-benchmark §8](reference/research/public-benchmark.md)。
- **英文前端不再拖 torch（体积修正）**：`misaki[en]` → `spacy-curated-transformers` → `curated-transformers`
  → torch **566 MiB**；而运行时只 `import spacy`（`en_core_web_sm` 是 tok2vec 管线），torch 从未被用到。
  默认 `en` extra 改成直接列依赖（`en-full` 保留重栈）⇒ `.[zh,en]` 全新安装 **963 MB → 348 MB**，
  纯中文 **203 MB**；证据：torch 不在环境里时 24 句（zh/en/cs）音频**逐字节相同**、英文 WER 仍 0.16 %。
  横向表的「安装」列随之 **908 → 374.7 MiB**。
- **阶段 B 未开跑**：ZONOS3-Mini（1.11 GB CPU 包）与 Qwen3-TTS-0.6B（2.33 GB），待本轮收口后再动。

### 2026-12-01：**发布工程 P1 收口 + 浏览器 G2P 评估（都不动权重）**

- **P1-3 公开评测集 + 横向基线**（`release/benchmarks/`，400 句原创 Apache-2.0 清单 + 逐句结果 + 三系统同机同集表）：
  zh CER **ours 1.36 % / Kokoro-82M 2.34 % / Piper 10.35 %**；en WER 0.16 / 0.08 / 0.23 %；cs CER 3.70 / 4.40 / n/a；
  RTF 47.0× / 8.5× / 39.0×。**但核心文本（156 句）ours 1.58 % vs Kokoro 1.13 %** ⇒ 模型本身仍不如教师，
  聚合反超 **100 % 来自运行时数字规范化**（number 类 0.12 % vs 7.45 % vs 16.57 %）——表里单列「模型 vs 前端」两张小表。
  过程中抓到**会反转结论的口径 bug**：参考文本必须 `normalize_text → cn2an` 两步（只做 cn2an 会把 `$12,500`
  变成"十二,五百"，惩罚读对的系统）。见 [public-benchmark](reference/research/public-benchmark.md)。
- **P1-4 英文文档层 + P1-6 无人耳 MOS 声明**：`README.en.md` + `docs/en/{quickstart,api,faq}.md`；卡片新增
  "There is no human MOS (deliberate)"。内部文档**不搬** `docs/internal/`（500+ 链接与发布脚本都引用，纯格式收益）。
- **浏览器端中文 G2P 评估（决策 #21）**：纯 JS 照抄同一算法 + 同一词表 ⇒ **16,589 句逐字符 100 %**
  （独立用公开评测集 198 句复核 198/198），数据 **6.43 MB gzip / 4.71 MB brotli**（裁剪表 3.38 / 2.66）、加载 0.99 s、每句 p50 0.244 ms；
  **推翻了 2026-11-16「到不了 100 %」的旧估**。默认路径不变（演示仍预音素化）——接"任意文字"输入是产品决定。
  见 [browser-g2p-port](reference/research/browser-g2p-port.md)、门 `scripts/browser_g2p/check_parity.py`。

### 2026-11-30：**浏览器演示落地 + TiTL 关线（都不动权重）**

- **浏览器演示**（`demo/` + `scripts/build_web_demo.py`）：交付的 int8 图在**访客浏览器**里跑（ORT Web / wasm），
  页面只做「音素 → 波形」——中文前端（217 MB 词典 + 分词）没有浏览器构建，所以 8 句话**预音素化**。
  实测（本机 Chrome，1 wasm 线程）：模型加载 **835 ms**；短句 **1.6×** 实时（冷）/ **13.5×**（热）；732 音素的接缝演示句 **2 块、50.27 s**，
  关掉接缝处理 **50.90 s**（**与 Python 侧完全一致**，差 625 ms）。`--verify` 用同一份 `core.mjs` 在 Node 里逐块断言
  `durations` 与 Python **逐元素相同** ⇒ **9 块 0 失败**。
- **TiTL 关线**（决策 #20）：复核发现 P-A 在唯一可行口径下**必然通过**（目标自身 DTW 0.1599 ≪ 0.8370），
  且 TiTL 只修激励那 **12.6 %**、学生已在 **0.5513** ⇒ 不投 40 h。见 [titl-verdict](reference/research/titl-verdict.md)。
- **C2 维持默认关**（决策 #19，用户 2026-11-29）。

### 2026-11-29：**发布工程 R0 落地（权重未动）**

- 按 [HF 发布就绪度审计](reference/research/hf-release-readiness.md) 执行 P0：根 `LICENSE`/`NOTICE`/`THIRD_PARTY_LICENSES.md`、
  `CITATION.cff`/`SECURITY.md`、HF model card（`release/README.md`）、`release/{example,self_check,requirements,samples.json}`、
  一键构建 `scripts/build_hf_release.py`（staging 21 文件全哈希 + 自带 self_check PASS）。
- **补齐英文可懂度仪器**：`scripts/asr_en_wer.py`（Whisper large-v3 + 官方 normalizer）→ 首次给出有效英文 WER（学生 vs 教师，同集配对）。
- **可安装化**：`pyproject.toml`（`pip install -e .` 可用，`paradee_zh.__version__` 单一来源）；`tests/` 三层（契约 / 运行时 / G2P 金标）+ `.github/workflows/ci.yml`。
- **卫生与漂移**：绝对路径 16 处清零；第三方论文 PDF 移出仓库；`AGENTS` 的 P4「未做」陈旧行改正；`CONTRIBUTING` 的检查命令从 `.tmp/bench` 迁入 `scripts/`。
- ⚠️ 未做（P1/P2）：英文 OOD 测试集、横向基线表、人耳 MOS、Space/浏览器 demo、sherpa 接入。

### 2026-11-25 夜：**v1.2.1 发布 —— 运行时三项收口**

### 2026-11-25 夜（最新）：**v1.2.1 发布 —— 运行时三项收口**

- **v1.2.1 = v1.2 的权重 + 三项纯运行时改动**（权重逐字节未变，`1edd554d…2013c9a3`）：
  ① **惰性英文前端（A）**（11-20 合并 `080ddcb`）；② **接缝 / 句间死气拼接**；③ **前端容错 strict/tolerant**。
  交付目录 `models/paradee_zh_en_v1.2.1/`（**8.1 MB**，只有 onnx + config + `VERSION.txt` + `SHA256SUMS`），基准 `baseline/v1.2.1_manifest.json`。
- **接缝 / 死气（用户能直接听见的那条）**：长句接缝 **810 → 150 ms**；5 句段落句间 **170/780/820/780 → 290/290/290/280 ms**；死气占比 **15.5 % → 8.19 %**。
  只裁每段**内侧边**（单句输入逐字节不变），被丢弃区间最大帧 **−41.37 dB**、保留样本 **7/7 逐样本相同**；`PARADEE_ZH_JOIN=0` 逐字节回退 v1.2。
- **前端容错**：strict 仍默认（拒绝集合未扩大）；tolerant 31/31 不崩、每次丢弃进 `last_dropped` 并 warn、24,000 句语料 **0 句**被改写。
  顺带修掉 `10%-20%`（原读"百分之十负百分之二十"）、`10%–20%`（原硬崩）、`2024–03–05`（原读"2024到03到05"）。
- **一条新的口径教训（重要）**：**UTMOS 在本栈对"静音时长"单调** —— 4 点扫描（缝隙 159/290/570/800 ms → MOS 2.9086/2.9461/2.9882/3.0079，**r = +0.977**）
  ⇒ 它奖励死气，**任何"减少死气 / 裁静音"的改动都不能用 UTMOS 判决**；同时**撤回 P2「裁静音 = NO-GO」**（−0.061 与本版 −0.0618 是同一个伪影）。
  判决权改由物理量（缝隙长度）、"没动语音"的逐样本证明、以及 **n=24 否决式耳测**（`out/listen/v121_join/index.html`，待用户听）承担。
- **验收**：`verify_artifact` **6/6 PASS**（8.46 MB / 金句 34 句 / G2P 113+110+109 / 金句 CER 6.32 % / RTF 1T 37.3× 2T 54.5×）；`freeze_baseline --verify v1.2` **8/8**。
- **四项并行调研**（各一份 research 文档）：**官方 Kokoro-zh 同样背 200+ MB 字典外挂**（我们 567 MB < 官方 794 MB）；**端到端 ≠ 读音已内化**（CosyVoice 前端资源包 339 MB）；
  **sherpa 不用**（A/C2 已把账算完）+ **ONNX 上游核实**（标准本体正常，下线的是 onnxruntime **源码仓库**，PyPI 仍发版 ⇒ 对我们无影响）；
  **"更优评价"不能提升效果**，读音天花板在**前端**不在教师权重，唯一够格重开音质线的是 **TiTL 整句重渲染（只值得先做 1 h 探针）**。
  证据：`upstream-zh-frontend` / `tts-frontend-survey` / `sherpa-onnx-value` / `teacher-upgrade-options` / `runtime-join-tolerance`。

### 2026-11-19 → 11-25：**工程面第一件落地 + 汇报站重写**

- **2026-11-20 合并惰性英文前端（A）**（`080ddcb`，**唯一一次改运行时行为**）：纯中文峰值 **953 → 567 MB**、算音素 **5.8 s → 1.3 s**，**音素串逐字相同**（zh 12,000 / cs 4,000 / en 8,000 句全等）、验收 **6/6 PASS**、金句 CER **6.32 %** 不变、**产物与基准零改动**。
  副作用：混读会话第一句要多 **1.5–3.5 s**（启动预热一句即可）。依据 [runtime-slimming-acceptance](reference/research/runtime-slimming-acceptance.md)。
- **C2（多音字表裁剪）已实现、默认关**：pypinyin 411,957 条 → 语料派生 **22,469** 条（`scripts/large_pinyin_corpus.json` 0.73 MB），再省 **195 MB**（→ **372 MB**）、算音素再快 1.7 倍；语料内读音逐字相同，**代价是语料外新词的多音字退回单字默认** ⇒ 开不开待用户拍板。
- **C1（英文换 espeak）不采用**：中文零影响，但英文读音变了（cs 4,000 句里 **1,975 句真实音段变化**）⇒ 属"改读音"，只留实验开关。
- **新增 `reference/exp-report/`（11-19 → 11-24）**：读者视角的单页汇报站（14 章 + 附录、13 张主线图 + 5 张 Plotter 插画、零外链离线可读）；三道门全绿：结构 **14/14 PASS**、黑话门 **FAIL 0**（53 个禁用词）、数据门 **237 项 0 项不符**。与 deck 分工：**deck = 接手人地图（8 页可跳转）**，**exp-report = 一条线读完的汇报**。⚠️ **两者已于 2026-12-02 被 [docs/presentations/](docs/presentations/README.md) 取代**（内容合并，见 §5 顶部）。
- **2026-11-25 deck + DEPLOY 补正**（`c900ab1`）：8 页与 `DEPLOY.md` 之前仍写「未开工 / 589 MB / 尚未合并」，与 11-20 的合并自相矛盾（root 自己引入的），已按实测改写并 bump 快照到 `2026-11-25 20:40（第二十三轮）`。
- **已定**：① A 已随 **v1.2.1** 发布（2026-11-25）；② **C2 仍默认关**（开不开按场景决定，代价是语料外新词多音字退化）。

### 2026-11-17 傍晚：**音质改进线关闭，转工程/产品**

- **用户 17:20 批准暂停改音质** ⇒ v1.2 是最后一个「质量」版本。依据（全部有落盘证据）：① **0.02 分档被测成混合结果**（候选 C 的 +0.0207 → 1 好/6 平/1 差，n=8 的 CI 宽到 [0.3 %, 52.7 %] ⇒ 不稳定可辨）；② 剩余办法的预期幅度 **≤0.05 分**，与这个量级同档（三声音高 0.15–0.4×、T4 局部 2.9–5.5× 但整句 0.92×）；③ 再打一发拿到「可交付的更好听」概率中位 **≈5 %** → [audibility-thresholds](reference/research/audibility-thresholds.md)。
- **T4 的用途改为「只写实验记录」**（不发布、不作卖点、不做听测）。
- **听测协议升级**：以后「未发现劣化」必须给 n 与 95 % 上界（0/24 ⇒ 11.7 %；0/60 ⇒ 4.9 %）；「更好听」需 n≥60 且 better≥15、worse≤1；**禁止再出现 n=8 的 ≥6/8**（ROADMAP 决策 #18）。
- **空臂两次都跑完（rep1 18:10 / rep2 19:43 训完、20:02 出 `d`）**，得出四个读数：
  - **`d`（两次重训之间的 UTMOS 差，zh）= 0.0003**（CI [−0.0167,+0.0160]）⇒ 落在预注册 **K2（≤0.010）**：**种子抖动比预想小一个数量级**，跨语料 ≥+0.03 的 UTMOS 差是真实的分布平移，+0.02 级仍按「未分辨」读。
  - **声调噪声**：预注册 `t_noise`（对基线偏差）= **0.64 pp ≤ 2 pp** ⇒ v1.2 的 −12.1 pp **稳健**；但**两个 rep 之间的直接差是 1.21 pp**（0.1847 vs 0.1726）⇒ **声调侧真正的种子分辨率约 1.2 pp**，1 pp 级的臂间声调差不可信。
  - **⚠️ 一处自我更正**：两个 rep 相对 v1.1 **都是 +0.011…+0.012**，而它们彼此只差 0.0003 ⇒ **这个 +0.012 不是随机抖动，是"再训 2000 步"的系统性上移**。所以"增益门第一条落在抖动里"要改成"**落在同形状再训的系统性偏移里**"；结论不变（不能用 UTMOS 选型），但机制解释变了。按同形状比较，v1.2 的 −0.0150 减去空臂 +0.0117 ≈ **−0.027**（仍在 δ=0.030 劣化门内，只作记录、不改判决）。
  - **音频侧仍未测**（链上 `--skip tone`）。证据：[retrain-variance §9/§9.1/§10](reference/research/retrain-variance.md)。
- **两个无人值守实验都收尾了**：① 空臂 rep2 19:43 训完、20:02 出 `d` = **0.0003**（K2）——见上；② **T4 判决 WIN（21:49）**：zh Δ UTMOS +0.0224 [+0.0057,+0.0397]、G2 劣化过、guard 全过、slow_p50 1.375；**只写记录、不发布不听测**（用户 17:20 定）。补测三档口径：T4 zh 34.74/18.07/5.90 vs v1.1 34.83/17.90/5.39 ⇒ **三声判错率没动**——"时间基"仍不是 v6 收益的充分解释。→ [duration-survey §12](reference/research/duration-survey.md)
- **下一阶段 = 工程 / 产品面（调研底稿已交，未开工）**：模型已不是瓶颈（合成只要音频时长的 **3 %**、同句两次调用**逐字节相同**），用户能感知的瓶颈**全在模型外面** —— 首次出声**约 6 s**（其中 5.2 s 是中文前端在给纯中文句白建 spacy/torch）、长句接缝 **870 ms 静音**、句间 **0.76–0.94 s 死气（占音频 19.8 %）**、贴带 URL/emoji/生僻字的文本**直接 OOV 崩溃**。排序与判据见 [product-levers](reference/research/product-levers.md)：① **惰性 `en_callable`（5 行）**：6.4 s→2.4 s、953→589 MB、纯中文不再导入 torch，**音素串逐字不变**（已实测）；② 接缝/死气拼接器（要否决式耳测，n≥24，**不是**音质线的增益判据）；③ 前端容错 + 打包自检。**待用户拍板是否开工**；**多音色不做**（决策 #8）。
- **运行时瘦身调研（20:50，回答"蚂蚁心脏拖恐龙"）**：诊断成立 —— 我们把**模型**从 82M/fp32 做到 8M/int8（330 MB → 8.46 MB，39 倍），但**前端一行没动**，而前端占进程内存 **99 %**（英文栈 spacy+torch+en G2P ≈330 MB、中文字典 ≈270 MB）。**上游更重**：`kokoro-0.9.4` 的依赖就含 `torch` + `transformers` + `misaki[en]` ⇒ 母模型运行比我们大，不是我们把它变重了。三条路线见 [product-levers §14](reference/research/product-levers.md)：**A 惰性前端（5 行、已实测 953→589 MB、零风险）** / **B 借 sherpa-onnx 前端+运行时（估 100–250 MB，但要重导出图 + 重跑读音三门）** / C 自研薄 runner。**sherpa-onnx 的关键发现**：它官方支持 Kokoro，但**按位置喂 `input_ids`/`style`/`speed` 三个输入**（style 从 `voices.bin` 切片），而我们的图是 `voice` int64 索引 ⇒ **当前这份 ONNX 不能直接喂**，需要一次"只导出不重训"的改造；好消息是它只取第一个输出（多出的 `durations` 不碍事）且 **v2.0.0 起不再使用 espeak-ng**（能整条去掉 GPL 链）。**待用户拍板**，建议顺序：先合并 A → 再花半天做 B 的离线可行性实验（不接产品）→ 最后才决定要不要改造。
- **顺手修掉一个静默错（18:15）**：`scripts/verify_artifact.sh` 的默认 `ONNX` 一直指向 **v1.0**，所以「不带参数跑发布验收」验的是旧模型且 6 项全 PASS。已改为默认指向 **v1.2** 并在日志里打 **sha256 前 16 位 + 字节数**（验收日志必须自证对象）。

### 2026-11-17 下午：**v1.2 发布**

- **v1.2 = 候选 B 已发布**（`models/paradee_zh_en_v1.2/`，int8 **8,462,409 B**、sha256 `1edd554d…13c9a3`；`baseline/v1.2_manifest.json`，supersedes v1.1.1；**v1.0/v1.1/v1.1.1 原样保留**）。**只换文本端权重**：replan-v3 语料 + 2000 步 + `--f0-onset-weight 2 --f0-onset-frames 2`，解码器沿用 v1.1。
- **立项理由是读音正确率，不是可听性**：三声被判成四声 zh **17.90 → 5.79 %**（三档全同向）、音频侧 **2.28 → 0.97 %**、zh CER **8.44 %**（−0.23 pp，CI 含 0）、UTMOS −0.0150、CAM++ 0.9445。耳朵 3 包 24 句 **0 句更差**，但最后一包（B 修三声最多的 8 句）**好 2–3 / 平 5–6 / 差 0** ⇒ **预注册 ≥6/8 未达到，对外不作"更好听"** → [v12-release](reference/research/v12-release.md)。
- **判据口径两次收紧**：① `utmos-is-a-global-shift` —— ±0.05 的 UTMOS 差是**全局平移**、臂间不可排序 ⇒ 选型改按「声调 + CER + 耳朵」；② `retrain-variance` —— `train_text.py` **完全没有种子**，重训方差从未测过 ⇒ 一切 ±0.02 级"更优"只能算"未分辨"。排队：**空臂对照**（`data/teacher` 原样 2000 步 ×2，≈3.7 h）。
- **候选 D（`_v3` + B1 边界层）已判：WIN 但不替换 v1.2**（15:24，自判 + 独立判官一致：K1a zh UTMOS +0.0365 [+0.0157,+0.0574]、K1b zh CER −0.107 pp、K1c 语速比 0.9905、机制 1.34× 全过）。**但它在每一条声调轴上都比 B 差**（曲线侧 zh 7.55 vs **5.79**、cs 10.14 vs **8.31** 且 span −1 反向；音频侧 1.66 vs **0.97**），cs CER 也更差 ⇒ 预注册条件 2 失败 ⇒ **v1.2 保持 B，D 转 v1.3 候选留档**（详见 [v12-candidate §11](reference/research/v12-candidate.md)）。空载 RTF 与装入路径验收：**6/6 PASS**、1T 35.3× / 2T 53.2×（与 v1.1 同会话交替 35.1/53.3 ⇒ 无回退）。

### 2026-11-17 上午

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
- **B1 边界 final lengthening = WIN（13:05）**：zh 配对 UTMOS **+0.0596 [+0.0399,+0.0795]**（128/72）、zh CER **−0.193 pp**、
  渲染端末音节可听浊音段 **1.333×**（96 % 句变长）；**不加帧**（总帧/音频长度逐句不变）；外溢 cs +0.0220 / en +0.0136（语料未变）。
  代价：声调 band 指标 **+0.5 pp 左右变差**（三口径同号）。⇒ **候选 D = `_v3` 语料 + B1 层**（`data/teacher_v3_b1`，K0 全过）**13:18 开训、≈15:15 判决**。
  **机制解释已修正**：值钱的不是"总帧/时间基"，而是**浊音发音时长**，且边界权重 ≫ 句中。证据 [duration-survey §11](reference/research/duration-survey.md)。
- **耳朵（用户）三轮**：v1.1 vs C = **1 好/6 平/1 差**（差在 `zh_094` 的"二"⇒ **C 否决**）；v1.1 vs B = zh_002 改善保持、`zh_094` 修好、**无明显劣化**；
  第三组（机制上 B 修好三声最多的 8 句）在 `out/listen/a1p_b_v3/montage_AB_all.wav` 等听。
- **`zh_094` 定为 0.8 % 稀有实现翻转，不是 v4 系统性缺陷**：语料目标三份 sha256 全等且正确；翻转率 v1.1 0.7 % / B 0.6 % / v4 0.8 %（**v4 不高**）⇒ 不修 v4。
- **deck 第十八轮**（8 页离线讲解站）：按问题重构（`experiments.html` 1184 → 810 行，时间流水降级为附录、原锚点保留）、26 词术语表、新增 5 张数据图；
  F1 森林图改为**生成式**（`tools/build_figures.py`），并更正"v4 无 CI"的错（v4 zh 配对 UTMOS **+0.0226 [+0.0037,+0.0419] 显著为正**，但它自己的声调门没过）。
- **判决速查与复现命令** → [运行状态交接 2026-11-17](reference/research/run-state-2026-11-17.md)（compact / 新会话先读）。
- **评测功效的硬事实（2026-11-17 10:55）**：200 句/桶、逐臂 sd **0.131–0.157** ⇒ MDE(80 %) **0.026–0.031**、CI 半宽 ≈0.020。
  **"+0.011 增益门"在 n=200 下的功效只有 0.18–0.52** ⇒ 按**四档**（`真正`＝CI_lo>0 / `真负`＝CI_hi<0 / `真平`＝|Δ|≤0.5·MDE 且半宽≤0.02 / `判别力不足`＝其余）重判**八臂**：
  **真正 = v6 +0.0517、v4 +0.0226**；**真负 = 8k 满臂 −0.0363、D1 −0.1306**；**真平 = S1 seg128**；
  **判别力不足 = 候选 A −0.0142、候选 B −0.0150、v5 的 zh 侧 −0.0136**（后两条正是 v1.2 候选）。
  ⚠️ 两处更正：① 早先「v4 幅度不可信（部分降级）」**已撤销**——按四档它 CI_lo>0 就是 `真正`；
  ② 上一版三档规则**漏了「真正」档**，把 v6 +0.0517 归成「判别力不足」是硬错，且七臂表漏了 v6，均已改。
  **新口径**：增益门（+0.011，低功效，`NOT_WIN` = 没证明）+ **劣化门（`CI_lo > −δ`，δ=0.030 默认，n≈196 即够）**，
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

| 12 | **v1.2 = 候选 B，立项理由是「三声读法正确率」不是可听性** | ✅ **2026-11-17 14:00 定、15:04 发布**：只换文本端（replan-v3 语料 + 2000 步 + onset 加权），解码器/音色/前端不变；**对外不作「更好听」声称**（预注册 ≥6/8 实测 2–3/8） | [v12-release](reference/research/v12-release.md) |
| 13 | **UTMOS 不再用于臂间选型** | ✅ 2026-11-17：±0.05 是**全局平移**（六臂 ρ(Δ, v1.1 逐句分数) −0.16…−0.29），选型只按「声调 + CER + 耳朵」 | [utmos-is-a-global-shift](reference/research/utmos-is-a-global-shift.md) |
| 14 | **8 句 A/B 耳测 = 否决门，不是加分门** | ✅ 2026-11-17：它能抓明显劣化/怪腔，**不能证明**「1–2 个音节的改动静好了」；要作「更好听」的声称须另做标准可听性实验 | [v12-candidate §10.7](reference/research/v12-candidate.md) |
| 15 | **候选 D 判 WIN 但不替换 v1.2** | ✅ 2026-11-17 15:24：预注册条件 2（两口径都不差于 B）失败 ⇒ v1.3 候选留档；不为「UTMOS 高 0.05」再发一版 | [v12-candidate §11](reference/research/v12-candidate.md) |
| 16 | **先量重训方差（空臂）再读后续臂的 UTMOS 门** | ✅ 2026-11-17：T4 的一号门是 +0.011，低于抖动可能量级 ⇒ 顺序必须先空臂；空臂同时给「声调侧噪声」`t_noise`（≤2 pp ⇒ v1.2 的 −12.1 pp 稳健；>4 pp ⇒ 声调臂间排序打折） | [eval-power-protocol §8](reference/research/eval-power-protocol.md) |

| 17 | **质线收口：v1.2 作为最后一个"质量"版本** | ✅ **2026-11-17 17:20 用户批准"先暂停改音质"**（16:40 首提）：**0.02 分档被测成混合结果**（候选 C 的 +0.0207 → 1 好/6 平/1 差，n=8 几乎不给信息），而**剩余质量杠杆的预期幅度 ≤0.05 分、与这个量级同档**；再打一发拿到"可交付的更好听声称"的概率中位 **≈5 %**（最乐观 ≈30 %）。T4 仍跑，但**只作归因实验**，不作发布理由 | [audibility-thresholds](reference/research/audibility-thresholds.md) |
| 19 | **C2（多音字表裁剪）保持默认关** | ✅ **2026-11-29 用户决定**："C2 先不开，不然会破坏读音效果"（用户同步做人耳实测）。技术事实不变：语料内读音**逐字相同**、再省 **195 MB**（567 → 372 MB），代价是**语料外新词的多音字退回单字默认** ⇒ 保留 `PARADEE_ZH_REDUCED_PINYIN=1` 开关，不进默认路径 | [runtime-slimming-acceptance](reference/research/runtime-slimming-acceptance.md) |
| 20 | **TiTL（stage-1 整句重渲染）不投、关线** | ✅ **2026-11-30 复核判决**（推翻"≈1 h 探针"的建议）：① 片段级目标**先天**过不了 P-A（目标自身 DTW **1.4937** > 门槛 0.8370）；② 唯一可行口径（整句重渲再裁）把它自己的 DTW 打到 **0.1599** ⇒ **P-A 变成必然通过，失去判别力**；③ TiTL 只动激励那一份（**0.1437 / 1.1448 = 12.6 %**），AdaIN 整句统计量占 100 %，而我们学生已在 **0.5513**（比片段条件教师渲染近 2.07×）；④ 真正的判决器 P-C 要 30k 步 ≈25.8 h，而本栈同类改动实测可动空间 **+0.0218**（400 步内饱和）⇒ 预期 1× 阈值 < 1.5× 重开线。**推翻条件与可执行探针规格**已写死 | [titl-verdict](reference/research/titl-verdict.md) |
| 21 | **浏览器端中文 G2P：能做、实测逐字符 100%，代价 6.4 MB 数据；是否接入演示 = 产品决定** | ✅ **2026-12-01 实测评估**（推翻了 2026-11-16「纯 JS 到不了 100%、15–25 人日」的旧估算）：照抄**同一算法 + 同一词表**的纯 JS 移植（无 npm、无网络）在 **16,589 句上句子级 exact match 100.00%**（zh 12,000 + cs 4,000 + 金句 26 + 电池 31 + 语料外 532），另用**公开评测集 198 句**（该集在移植之后撰写、从未用于调参）独立复核 **198/198**；风险上界 Clopper-Pearson 95 % **0.0187 %（≈1/5,360 句）**。代价在**数据**不在算法：全量短语表 **6.43 MB gzip / 4.71 MB brotli**（裁剪表 3.38/2.66，代价语料外 0.117 % 音素字符静默错读）；Node 加载 **0.99 s**、每句 p50 **0.244 ms**；内存 404–625 MB（原型级，需改 typed-array trie）。消融：去 jieba **12.10 %**、保留分词去词性 **92.45 %** ⇒ **分词 + 词性是不可绕过的依赖**；「只做汉字+标点」省 **0 字节**却让 31.1 % 句子读错 ⇒ 不是精简档。**混读英文仍做不到逐字一致**（spaCy 无 JS 等价物）⇒ 英文要 100 % 只能服务端 G2P。**默认路径不变**（预音素化）；给演示加"任意文字"输入是页面重量 +60 % 的产品决定，待人拍板 | [browser-g2p-port](reference/research/browser-g2p-port.md)；门 `python scripts/browser_g2p/check_parity.py` |
| 18 | **耳测协议：否决 n=60 / 证明 n≈100；只许引上界** | ✅ 2026-11-17：以后"未发现劣化"必须同时给 **n 与 95 % 上界**（0/24 ⇒ 11.7 %；0/60 ⇒ 4.9 %）；"更好听"需 **n≥60 且 better≥15、worse≤1**（80 % 功效检出 25 % 偏好需 n≈100）；**禁止再出现 n=8 的 ≥6/8**；禁止用 UTMOS 差代替偏好 | 同上 §3 |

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
