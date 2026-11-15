# CHANGELOG

格式：[Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。版本号跟**阶段/产物**走，不跟 commit：
同一版本里可以有几十条改动，只有 `1.0.0` 是**可交付物**，其余都是同一条链上的过程版本。

| 版本 | 对应阶段 | 含义 | 落地 |
|---|---|---|---|
| `0.0.1` | M0 之前 | 调研、方案、环境、可行性验证（音色候选、教师能力上界） | 2026-11-13 |
| `0.1.0` | M0 + M1.1–1.3 | 基线打通（音色定稿 + 500 句闭环）+ 主体代码 | 2026-11-13 |
| `0.2.0` | M1 | 自研代码全就绪（导出/部署/评测/门禁/无人值守）+ 首次长训练的工程前置 | 2026-11-13 → 11-14 01:25 |
| `0.3.0` | M2–M4 | 语料 **24,022 句 / 45.46 h** + 文本端 + vhead 两阶段；**首条端到端链跑通** | 2026-11-14 03:31 → 07:20 |
| `0.4.0` | M5 | **首个可评测的中英模型**（G1/G2 有指标；fp32 + int8 产物落地） | 2026-11-14 09:40 → 11:10 |
| **`1.0.0`** | M6 | **交付版**：int8 ONNX **8.46 MB**，验收 **6/6 PASS**，基准冻结 | 2026-11-14 14:22 |
| `Unreleased` | 1.1.0 候选 | 交付之后：优化实验（**多数为负结果**）+ 运行时修复 + 口径更正 | 2026-11-14 15:00 → |

> 读法：只想用模型 → 直接看 [`1.0.0`](#v100)；想接续工作 → 看 [`Unreleased`](#unreleased) 顶部五行 + [ROADMAP §7.3](ROADMAP.md#next-start)。

---

<a id="unreleased"></a>
## [Unreleased] — 1.1.0 候选（v1.0 交付之后的一切）

**先读这五行**（细节在下面的小节里，按时间倒序）：

1. **交付物没有变**：仍然只有 `1.0.0`（8.46 MB，6/6 PASS）。本段是候选线，**绝大多数是负结果与测量更正**，不要当成"已在改进"。
2. **唯一经人耳确认的改进**（都零体积、零 RTF）：数字/小数点读法（切句 bug → 数字句 CER **25.47 % → 3.44 %**）、文本规范化（货币/千分位/ISO 日期）、句级流式（首包 **645 → 121 ms**）。
3. **四条路已封死**（都有实测）：int8 配置与 QAT（已到噪声地板 ±0.011）、接缝统计正则（负收益）、读音通道（全语料上界 **0.15–0.18 pp**）、高带平坦度损失（训练目标本身不动）。
4. **唯一有外部证据的突破方向**：stage-1 目标重渲染（TiTL）——计划与判据已预注册，**尚未开跑**。
5. **一条旧结论被推翻**：「对抗 3k 已饱和」不成立——3k→6k 那段的 lr 是 **1e-4 → 0**（末 1000 步 ≤1.3e-5），见 `fix（学习率调度审计）` 与 [plateau §8](reference/research/plateau-vs-local-minimum.md#schedule-audit)。

### eval（E1b 相位损失线 CLOSE：机制不可达，不是"没跑够"；2026-11-15 17:30）
- 3 臂 × 600 步（`--phase-weight` 0 / 0.05 / 0.2，均从交付解码器 `--lr-restart` 锚 2e-4 热重启）：
  `harm_metric |gap|` 对照 **0.1161** → p05 **0.1161（+0.0 %）** → p20 **0.1160（−0.1 %）**，**预注册的 5 % 门槛一动没动 → CLOSE**，
  不进入 300 句评测（省 ≈1.5 h）。p20 的 +0.019 UTMOS（n=100，地板 ±0.011）**不作结论**。
- **负结果给出了机制（比数字更有用）**：`harm_metric` 是**频带能量比**，而**相位损失只重排谐波间相对相位、不改任何频带能量**
  → "用相位损失提高谐波对比"**在量纲上不成立**。与 `--harm-weight`（配方里已有、训不动）、`--flat-weight`（训练目标零移动）合起来，
  这条轴的可达手段只剩**加宽生成器（容量）**或**换 stage-1 目标（TiTL 重渲染）**，两条都要用户点头。
  与 TiTL 独立结论一致（"更长对抗只补 20–30 %，其余要 ×2 通道"）。
- 证据：[beyond-plateau-levers §6c/§6d](reference/research/beyond-plateau-levers.md#e1b-result)。

### research（用户人耳：zf_023 比 zf_002 更好 → D3 复议；音色扩展暂停，改做 1.5 h 的"换主音色"探针，2026-11-15 16:45）
- **用户试听 `out/listen/voice3/`（教师渲染）后的裁决**：**zf_023 在中文的自然度/清晰度都好于 zf_002**；并明确 **不扩 6–8 音色**（不作为卖点），**效果与准确度优先**。
- **这是第二次"仪器 vs 耳朵"冲突（方向相反）**：两套料 UTMOS 均值 zf_002 **3.835** vs zf_023 **3.841（差 +0.006，不可分）**、教师自身 CER 2.26 % vs 2.29 %（噪声级）、
  D3 当年就是靠这些次级指标在"三甲并列"里裁决的 → **人耳给出了不同答案，D3 需要复议**。
  （第一次是随机激励：UTMOS 逐句方差 0.38 而人耳"没太听出来"；两条一起说明 **UTMOS 必要但不充分**，与决策 10 的人耳通道设计一致。）
- **不凭试听直接换音色**：用户听到的是**教师**，要回答的是"差距能否过蒸馏"。→ 新增 **`--train-style-row N`**（`train_vhead.py`：只训该 style 行，
  其余权重冻结、weight decay 关掉，并在启动时打印 FREEZE 行），做 **V1 探针**：只训解码器 row2（1,500 GAN 步 ≈80 min），
  **已交付的 rows 0/1 逐位不可动**（`row_ab.py` 会打印非 style 张量逐位一致 + rows 0/1 bit-equal 的校验），因此**零回归风险**。
- **产出**：`out/listen/voice3_rowab/{A,B,C}.wav`（我们的学生同一句先说 zf_023 再说 zf_002）+ 两行 UTMOS；**判据是人耳**。
  过 → 全链重训 ≈11–12 h 把主音色换成 zf_023（零体积、零新增参数）；不过 → D3 维持。
- 记录：[voice-expansion §7](reference/research/voice-expansion.md#ear-verdict)（含全链代价拆解）。

### eval（P4 确定性 = 7/7 过门、交付验收 6/6；音色最小验证 G-B = PASS，2026-11-15 14:50）
- **P4（确定性推理）完成**：噪声进图（第 4 个输入）+ 运行时 seed 化噪声，**同一输入两次逐字节相同**
  （同 session / 双 session / 双独立进程三次 sha256 = `803622a0…`；v1.0 对照 `max|dw|` 0.137–0.176）。
  实现选了"单趟"：实测 ORT **不按请求剪枝**（全输出 192.5 ms vs 只要 durations 179.5 ms）→ 两趟会 1.93×/段，故运行时按 token 数给足噪声、
  图内 `Slice(Tile(noise))` 适配到 `S = 600·Σdurations`。否决图内 PRNG（会把 iid 正态换成别的分布，违反"不得改生成器数学"）。
  **数学没变**：新图 vs 老图喂同一噪声 `max|Δ| = 0.0`（247,800 样本）。**体积 8,462,409 B = +274 B**；**TTFC 135.4→132.4 ms（不变）**；
  `verify_artifact.sh`（空载、`models/cand_p4` + v1.0 config）**6/6 PASS**：G4 27 句、G2P 一致、金句 CER **4.53 %**、
  RTF **1T 35.1× / 2T 52.0×**。风险：逐位一致限定"同产物 + 同 ORT 构建 + 同线程数"（默认 1 线程）；默认 seed 的抽签恰好是 7 个里最低之一（均值差 −0.0021，非缺陷）。
- **音色最小验证 G-B = PASS**（[voice-expansion §6](reference/research/voice-expansion.md)）：`zf_023` 语料 3,500 行 / 6.12 h / G0b 零问题；
  3 音色文本端 2,500 步（`VOICE_PROBE` 证明 row2 独立接通、三行都有梯度）；同夜成对 100 句/桶 + 4,000 次配对 bootstrap：
  zh **+0.0132 / −0.01 pp**、en +0.0042 / −1.15 pp（仪器 artifact）、**cs −0.0144 / +0.79 pp（不显著，11 好转 vs 21 变差 = 弱负）** → 无桶触发完整 G-B 规则 → **PASS**。
  **自我更正**：`eval_v3.sh` 初版规则漏了"配对显著"，先打印过 `FAIL(cs)`；按 ROADMAP **原有**规则复核为 PASS，并补 `gb_significance.py`。
  **未回答**：新音色自己的听感（解码器 row2 是占位）→ 需 ≈3.5 h 解码器重训，**暂不投入**，待用户决定。

### research（决策 10 = B 已落盘；E1 相位损失**不冗余且与幅度谱损失对着干**，2026-11-15 13:45）
- **用户 13:31 批准选项 B**（[beyond-plateau-levers §6.5](reference/research/beyond-plateau-levers.md)）：**门一个字不改**，
  但对「G-B 过 + G-C 未过 + 机制读数移动 ≥5 %」的候选开一条**盲测人耳**通道：zh/en/cs = 8/6/6 = **20 对**、每对随机 a/b、强制二选一；
  **≥14/20 才算 PASS**（单侧二项 p=0.058）且任一桶偏好率 >30 %；≤9/20 判 FAIL 关线；10–13/20 判"不可察觉"且**不扩大样本**。
- **E1（相位损失冗余检查，纯 CPU 不训练，`.tmp/bench/phase/phase_redundancy.py`）**：v1.0 解码器 + 54 个真实训练行，
  比较两个损失对全部 3.65M 参数的梯度 —— **聚合 cos(g_phase, g_spec) = −0.195**（正交分量 0.96），
  逐桶 cos 0.064–0.185，`‖g_phase‖/‖g_spec‖ ≈ 8.07`；其中 **cos(g_phase, g_stft) = −0.335**。
  → 三条结论：① 相位损失**不冗余**（否掉"与复数 L1 冗余"的担心）；② 它和幅度谱损失**方向相反** ——
  幅度项想把能量抹匀、相位项想对齐谐波，这正是谐波对比被抹平的通路（与 §2.2 的机制解释一致）；
  ③ λ 要小（起始 **0.05 / 0.2**，不要 1.0）。
- **E1b 预注册**（`.tmp/bench/phase/e1b_phase_sweep.sh`）：3 臂 × 600 步（phase-weight 0 / 0.05 / 0.2），
  从交付解码器 `--lr-restart` 锚 2e-4 热重启；**主判据 = `harm_metric |gap|` 相对对照降 ≥5 %**（0.116 → ≤0.110），
  **机制没动就关线**，不花 300 句评测。等待 GPU（音色验证占着，约 14:45 释放）。

### research（越过 3.69 的候选：两个正交轴、新仪器 `harm_metric`、12 个候选排序，2026-11-15 13:15）
- **用户要求**：在四条约束（≤10 MB / 不劣 / 性能不降 / 提升可察觉）下并行、发散地找别的方法 → 本轮做文献 + 自测。
- **新仪器 `harm_metric.py`**（零体积、纯 CPU）：谐波能量/谐波间能量 的对数比，与 `train_vhead.harm_loss` 同源，F0 由教师波形估计。
  实测（300 句 held-out）：`|gap|` **0.116**（zh **0.097** / en **0.150** / cs **0.101**），且**误差随频率单调下降、最差在 1–2 kHz**
  （教师 0.51 vs 学生 0.21 → 差 **−0.30**；en 更差 −0.60）→ 学生的周期性被抹平（更"糊/沙"）。
- **对本文自己的提议做了负结果**：这把尺子对**所有已知质量变化都不动** —— GAN 1k→3k（UTMOS **+0.068**）时 0.1147→0.1161，
  P-R0（+0.022）时 0.116→0.1156（抖动 ±0.001）。→ **撤回"把 harm_metric 加进 G-C"的建议**：一个连 +0.068 都测不出的量不够格当门；
  它只够格当**机制检查**（"这个改动到底有没有碰到周期性"）。
- **两条第一性判断**：① **判别器/损失侧是零体积的**（D 从不进 ONNX），而我们至今只用过一种 HiFi-GAN 式 MPD+MSD，
  且 `--phase-weight` **从未启用** → 这是最便宜且完全没试过的象限。② 幅度谱损失是相位盲的，把能量抹匀在 log-mel/log-STFT 上更省损失 ——
  这是谐波对比低的**机制解释**，也解释了为什么 `--harm-weight`（统计量损失）按不动它（它在与方向相反的主损失拔河）。
- **记录一条被自己否证的假说**：初读导出包装以为"噪声激励绕过频谱滤波"（`gn` 看起来是标量），核对训练侧 `SourceFilterHead`
  后否证（`gh/ph/gn` 都是 per-bin per-frame）→ "加 ≤64 B per-band 噪声增益"这条不要做。
- **候选表（12 项，含证据强度 A/B/C 与不可用理由）** + **Top-3 预注册实验**：相对判别+R1（R3GAN 派）/ 幅度加权抗卷绕相位损失 / MS-SB-CQT 判别器。
  外部证据由 lit-scout 汇总（RAF 14M 打赢 112M、SCNet 相位损失 PESQ 4.02 vs 3.78、MS-SB-CQT F0RMSE 40.4→28.3 等，均标注了"训练步数与我们的差距"）。
- **待拍板（§6）**：选项 A 不动门 / **B（推荐）门不变但给"UTMOS 盲区收益"留一条人耳签字的晋级通道** / C 改主指标。
  另：加宽解码器 ×2 已被否（TiTL 自己测到 **2.2× CPU**，直接破性能门）。

### eval（P-R0 = MIDDLE：峰值 lr 重加热只值 +0.022 且 400 步内饱和 → 对抗阶段关线，2026-11-15 12:29）
- **探针**：`vh_zh_en_gan3` step6000 → `vh_zh_en_pr`，`--lr-restart 2e-4 --lr-hold 700 --lr-decay 100 --steps 6800`（其余超参与 v1.0 一致），
  800 步 × 3.4–3.8 s = **45 min**；启动日志 `LR_RESTART_SCHEDULE` 与设计逐点一致、14 条进度行落在 `lr 2.00e-04`（本次是**真在峰值 lr 上训**）。
- **读数**（同一 100 句/桶，脚本内成对）：step6000 zh 3.6851 / en 4.3794 / cs 4.0538 → step6400 **3.7105** → step6800（退火终点）**3.7069**；
  **配对 6800−6000：zh +0.0218、en +0.0116、cs −0.0027**。G-B PASS（无桶被拉坏），**P-R1（≥3.7403）/ P-R2（±0.015，实测 +0.0166）双 FAIL → MIDDLE**。
- **三条结论**：① 「平台是余弦尾巴造成的」**被否证** —— 真在峰值 lr 上训 700 步，zh 只动 +0.022（G-C 要 +0.05）；
  ② **400 步内就饱和**（6400 +0.0202 → 6800 +0.0166）→ 再跑更久连 +0.02 也拿不到；
  ③ 与 G1（余弦尾巴 3k→6k ≈ 0.000）一起定出「对抗阶段可动空间 ≈**0.02 上限**」，离 G-C 的 0.05 差一半以上。
- **执行**：按预注册中间地带规则——**记录、不做产品级投入**；**第二臂（1e-3 大扰动）不做**（已有两条反向证据：小扰动 700 步内饱和 + 训练侧目标同步平稳；
  45 min 的期望收益低于 stage-1 目标重渲染）。**v1.0 继续交付**，GPU 转 [stage1-target-rerender-plan](reference/research/stage1-target-rerender-plan.md)。
  证据 → [plateau §9](reference/research/plateau-vs-local-minimum.md#pr0-result)。

### feat（多音色管线 + 音色 2→3 的最小验证，2026-11-15 11:55；用户已批准）
- **用户拍板**：先做 **+1 中文音色**的最小验证，候选 **`zf_023`**（[voice-selection](reference/research/voice-selection.md) §4 两套料交叉确认均值 **3.841**，仅次于 `zf_078` 3.845，
  但后者 padding 1.77 s 最差，而死气 25.7 % 已是已知短板）。计划与判据 → [voice-expansion](reference/research/voice-expansion.md)。
- **代码（全部是"加法"，2 音色行为不变）**：
  - `scripts/hotstart.py`：新增 `dir_bucket_voice()` / `voice_row_for_dir()` / `primary_rows()` / `extend_style()`。
    修掉的隐患：旧 `bucket_voice_map()` 把**每个 zh 目录**都映射到第一个 zh 行 → 第二个中文音色的语料会被**静默训进 `zf_002` 的行**（AGENTS #7 那类串音色）。
  - `scripts/make_configs.py --extra-zh-voices`：追加 row 2,3,…，**rows 0/1 永不移动**；`voices.py` 的 `voice_spec()` 输出全部行，而 `pairs()`/`bucket_glob()`/`teacher_refs()` 仍只指主行（**测量只用主行**）。
  - `scripts/train_text.py` / `train_vhead.py`：语料 → style 行改为**按目录名解析**；**held-out 只属于主行**；加载时把「shard 自带的 `voice`」与「目录名解析出的行」比对，不一致**直接退出**（把数据与名字对上，而不是与产生它的映射对上）。
  - `scripts/make_eval_set.py`：跳过非主行目录并打印原因（否则新音色的句子会混进 zh 桶，而教师参考仍是 `zf_002` → 把"音色切换"测成"质量变化"）。
  - `scripts/train_text.py --init-from`：从**我们自己的**文本端继续（新优化器 + `extend_style` 原地长表），原来只能从 v1.3 教师半热启动。
- **代码自检**：`voices.py --selftest` **PASS**（新增 3 行用例：第 2 个中文音色进 `--voices`，但 globs/refs 仍指 row 1）；
  `extend_style` 单测：rows 0/1 bit-equal、新行 L2 0.071、拒绝缩表；`build_decoder3.py` 断言**138 个非 style 张量全等**、rows 0/1 bit-equal。
- **已起跑**：`data/config_zh.json` 临时改为 3 行（**实验后恢复 2 行**；实验期间交付门须用 `CFG=models/paradee_zh_en/config.json`），
  教师合成 `zh_zf_023` 2,500 句 + `cs_zf_023` 1,000 句 → 文本端 2,500 步 → 3 行解码器**占位**（rows 0/1 照抄 v1.0）→ 同集 100 句/桶成对 G-B。
- **边界（不要误读）**：新音色的解码器行是**占位**，所以本次只回答「加第三行/第三份语料会不会拖累已交付的两个音色」，**不**回答「新音色好不好听」。

### docs（CHANGELOG 按版本重划：`0.0.1 → 0.1.0 → 0.2.0 → 0.3.0 → 0.4.0 → 1.0.0 交付 → Unreleased`，2026-11-15 11:45）
- **问题**：文件开头那张"版本设计"表**一直没有落地**——实际只有 `0.0.1`、`0.1.0` 和一大坨 `[Unreleased]`；
  **v1.0 交付本身没有版本号**，只能在 `[Unreleased]` 里翻。用户 2026-11-15 11:40 指出后重划。
- **现在**：57 条 `###` 全部按阶段归位（`Unreleased` 25 / `1.0.0` 7 / `0.4.0` 3 / `0.3.0` 4 / `0.2.0` 18），
  正文**零删改**（逐行比对，只改了头部表格并新增 5 段导语）；新增锚点 `#unreleased` / `#v100` / `#040` / `#030` / `#020`。
- **`1.0.0` 新增「交付快照」**：产物（8,462,135 B / 7.885M 参数）、验收（`verify_artifact.sh` 6/6 PASS）、
  质量锚点（CER/UTMOS/说话人，指向 [ROADMAP §4](ROADMAP.md#gates)）、冻结规则（`baseline/v1.0_manifest.json`）、当时已知短板 —— 让"可交付物"只有一个入口。
- **`Unreleased` 顶部加「先读这五行」** 并明确它是 **1.1.0 候选**：交付物未变 / 唯一经人耳确认的改进 / 四条已封死的路 / 唯一有外部证据的方向 / 一条被推翻的旧结论。
- **规则同步**：AGENTS §7.1 明确"追加到 `[Unreleased]`，发版时才切版本号"；README 文档地图改为按版本描述。

### fix（学习率调度审计：平台期结论曾被 lr→0 混淆；新增 `--lr-restart` 与 `lr` 日志，2026-11-15 11:30）
- **发现的实验设计缺陷（重要，`Fixed` 一条旧结论）**：`train_vhead.py` 的全局余弦按**绝对步/绝对预算**归一化
  （`sched = lambda s: min(1,s/500)*0.5*(1+cos(pi*min(s,A.steps)/A.steps))`），所以 `step == --steps` 时 **lr 恰好为 0**。实测：
  - **v1.0 交付链**（`--steps 3000`）：lr 1.87e-4(500) → 1.0e-4(1500) → 1.3e-5(2500) → **0(3000)** → **交付点就是余弦终点**；
  - **G1 延长段 3k→6k**（`--steps 6000`）：lr **1.0e-4(3000) → 3.4e-6(5500) → 0(6000)**，末 ~1000 步 ≤1.3e-5。
- **因此修正两条结论**：① 「对抗阶段在 3k 已饱和」（G1/`adversarial-budget`）**不能成立**——它只证明"**加在余弦尾巴上的预算**无收益"；
  本模型**从未在峰值 lr 2e-4 上连续训练超过约 500 步**。② `plateau-vs-local-minimum` §2「训练侧目标同样平稳 → 更像平衡态」**作废**（lr→0 时目标必然平）。
  `ROADMAP §6` 决策 9、`§7.2` 的 G1/`G1+` 行均已加更正标注（历史结论保留、只追加）。
- **机制更正**：原记「resume 时 `opt.load_state_dict` 覆盖命令行 `--lr`」**是错的**——真正原因是每步的 `lr = A.lr*sched(step)`：
  `--lr 1e-3 --steps 6800` 从 step6000 起跑只得到 **3.38e-5 并继续衰减到 0**（低 30 倍）。
- **代码**（`scripts/train_vhead.py`）：新增 `--lr-restart/--lr-kick/--lr-hold/--lr-decay`，以 **resume 步为锚点**做
  "踢一下 → 维持峰值 → 余弦退火"，绕开全局余弦；启动打印 `LR_RESTART_SCHEDULE`（每个拐点的 lr），
  每 50 步进度行加 `lr x.xxe-0y`；窗口装不进 `--steps` 时**直接退出**（不许静默截断）。8 步冒烟已验：`{6000:0.001, 6001:0.001, 6002:0.0002, 6006:0.0002, 6007:0.0001, 6008:0.0}`。
- **探针改为 P-R0**（[`plateau §8.4`](reference/research/plateau-vs-local-minimum.md#schedule-audit)）：同峰值 **2e-4 恒值 700 步 + 退火 100 步**
  （`--steps 6800`，起点 `vh_zh_en_gan3/last.pt` = step6000，**必须带 `D`**），**只看退火终点 step6800** 与 step6000 同尺对比；
  P-R1 = zh ≥ 3.7403 / P-R2 = 3.6903 ± 0.015 → 关线。原 1e-3 热重启降为"第二臂"，理由：大扰动会破坏细节，负结果无法归因。

### docs（用户 2026-11-15 10:30 拍板：批准 stage-1 目标重渲染 + P4 确定性推理；音色扩展待定）
- **决策落盘**（`ROADMAP §6` 第 6/7/8 条）：
  1. ✅ **走 stage-1 目标重渲染（TiTL 路线）** —— 唯一有外部证据能突破 UTMOS 的方向；预注册计划
     [`reference/research/stage1-target-rerender-plan.md`](reference/research/stage1-target-rerender-plan.md)
     （方案 A 离线重渲染 / B 在线 teacher-in-the-loop 二选一，先用 200 句 + 2k 步判 **P-A：ST 臂 DTW ≤ −0.03**）。
  2. ✅ **做确定性推理（P4）** —— 定位明确为**工程价值**（可复现/可回归/可缓存/可配对 A/B），**不是听感提升**。
  3. ⏳ **音色 2 → 6–8 待拍板** —— 已向用户解释"这不是换教师音色、也不推翻决策 D3"，建议先做 **+1 个中文音色的最小验证**。
- **人耳复核（用户实际试听）**：
  - `montage_AB.wav`（切句修复）→ **「对小数点的读法确实好了很多」** = 本夜**唯一经人耳确认的改进**；
  - `montage_determinism.wav`（同句连调 3 次）→ **「人耳没太听出来明显区别」** → 校准：**UTMOS 逐句方差 ≠ 感知方差**
    （仪器在动、耳朵不动）；门禁用 100 句均值+配对仍然正确；**best-of-N 无感知收益，不做**（[caveats §9](reference/research/measurement-caveats.md)）。
- **作废一项**：矩阵里的「G1+ 对抗 6k→30k」标为作废 —— 实测 3k→6k 只值 +0.01，TiTL 的收益主因是**目标重渲染**而非步数。

### eval（G1 与 F1 双 REJECT：对抗预算已饱和、高带缺陷训不动，2026-11-15 04:25）
- **G1（对抗 3k→6k）= REJECT，v1.0 继续交付**。预注册规则自动判定：step5000/6000 的 Δ = zh **−0.001/−0.005**、
  en +0.012/+0.009、cs +0.006/+0.004 → **G-B 过、G-C 失败**。→ 对抗阶段在 **3k 已饱和**；
  "TiTL 的 4.37→4.47 靠 30k 步"这条归因**被实测否定**（缺的预算只值 ~0.01，主因是它改了 stage-1 目标）。
- **F1（高带谐波对比，`--flat-weight`）= REJECT（negative）**。新造指标：1.5–11.25 kHz 谱平坦度差（与训练 `flat_loss` 同定义）。
  基线 **0.311**，GAN 1k/2k/3k 为 0.3109/0.3107/0.3107（**完全不动**）；开 `--flat-weight 8` 续训 400 步，
  **训练目标值本身也不动**（前 8 点均值 = 后 8 点均值 = 0.1940）→ 该缺陷是**生成器容量/参数化**问题，不是优化问题。
  → 在 ≤10 MB 余量（1.5 MB）内不可解，且 UTMOS 不记录它（无法进门禁）。
- 由此明确一条边界：**UTMOS 已饱和、UMTOS 看不见的那一维也训不动** → 剩余质量差距只能靠「换更大生成器 + 从零训 head（>1 天）」
  或「重做语料改 stage-1 目标（≈13.9 h）」这类**产品级决策**。
- 证据：[adversarial-budget §10](reference/research/adversarial-budget.md)、[high-band-deficit](reference/research/high-band-deficit.md)；产物 `out/eval/g1_final{5000,6000}/`。

### feat（句级流式 API：首包延迟 645 ms → 121 ms，2026-11-15 02:25）
- 新增 `ParadeeZhEn.stream(text, voice, speed)`：按**句**（及 ≤510 音素的段）yield `(segment_text, wav)`，
  调用方可以在整段合成完之前就开始播放；`__call__` 改为它的拼接，两条路径共用同一套代码。
- **本机实测**（空载、单线程、24.75 s 段落、6 段）：
  **TTFC（到第一段音频）121–124 ms**，整段 `__call__` **645–659 ms**（RTF 37.6–38.4×）→ **首包快 5.3×**；
  拼接结果与 `__call__` **等长**，`max|Δw|` 0.17–0.19（图内 `RandomNormalLike` 的重复调用地板 0.096–0.233 之内）。
- 依据与算术（60 s 段 1670 → 172 ms、总时长 +1–2 %）见 [runtime-contract-audit §4](reference/research/runtime-contract-audit.md)。
- G4 金句门复测 **PASS（27 句、2 音色、G2P 一致、逐音色音频不同）**。

### feat（运行时文本规范化：货币符号硬 OOV、千分位、ISO 日期，2026-11-15 02:15）
- **三个实测缺陷**（`.tmp/bench/longform/` §B1，全部在正常中文之外的输入上，改它们对普通文本零影响）：
  1. **货币符号**：`¥1,280` / `$25.99` → `OOVError`（符号没有音素，**硬失败**）；
  2. **千分位**：`1,280` → 逗号留在音素流里，被念成"一 … 二百八十"；
  3. **ISO 日期**：`2024-03-05` → 被念成"二千零二十四**负**三**负**五"（连字符被当负号）。
- **修法**：新增 `normalize_text()`，在 `phonemize()` 之前把三者改写成 G2P 本来就念得对的形式
  （`¥1,280` → `1280元`、`1,280` → `1280`、`2024-03-05 ` → `2024年3月5日`）。
  **等价性验证**：`2024-03-05 发布。` 与 `2024年3月5日发布。` 的音素串**逐字符相同**（`a == b` → True）。
- **门禁同步（否则金句门会假 FAIL）**：`golden_check.py` 的"训练期 G2P"侧与 `g2p_consistency.py` 的 A 路径
  都改成先过 `normalize_text()` —— 门验的是"两条路径一致"，不是"原始文本 vs 归一化文本"。
- **回归防护**：金句集 24 → **27 句**（`zh_currency` / `zh_iso_date` / `zh_thousands`）。
- 实测：`golden_check` **PASS（27 句、2 音色、G2P 处处一致）**；`g2p_consistency` **PASS**
  （zh 113/113、en 110/110、cs 109/109 逐字符一致，OOV 两侧均 0）。
- **语料侧同源**：`gen_teacher_multi.make_g2p()` 也改成先过 `normalize_text()`（否则重建语料会读 `268,000`、
  而部署读 `268000`，正好在修好的那几种模式上 train/deploy 分叉）。⚠️ **现役 24,022 行语料早于这一行**，
  所以含千分位/货币/ISO 日期的行（评测集 600 句里 **3 句**）在重建前仍带旧读音 —— 记在案，不假装已修。
- **仍未覆盖**（记在案，不假装做了）：电话号码/工单号这类"应当逐位读"的数字串（`010-6234-5678`、`20240305001`），
  它们需要按位读策略，是产品规则不是音素问题。

### fix（运行时切句：ASCII 小数被当句号 → 数字读错；实测 CER −22.0 pp，2026-11-15 02:05）
- **缺陷**：`SENT_END = re.compile(r"(?<=[.!?…。！？；;])\s*|\n+")` 把 **ASCII `.` 也当句末**，于是
  `3.5%` 被切成 `3.` + `5%。`（念成"三…百分之五"），`v1.2.3` 被切成三段，`.env` 的前导点也被切；
  切点还插进 ~0.9 s 静音并让后半段以新 BOS 重读。
- **修法**：新增 `split_sentences()` —— `.` 只有在**下一个字符不是字母数字**时才算句末；CJK 终止符（。！？；…）照旧必切。
  删除不再使用的 `SENT_END`。
- **实测**（同一运行时、同一 8 句、逐句配对，Paraformer-zh + `ref_norm`）：
  旧切句 **CER 均值 25.47 %**（中位 22.65 %、p90 50 %）→ 新切句 **3.44 %**（中位 0 %、p90 9.67 %），**−22.03 pp**。
  12/12 单元用例通过（`3.5%` / `0.25个百分点` / `68.5/1.78` / `v1.2.3` / `.env` / `2024-03-05` / 多句 / 英文 `Hello. World.`）。
- **回归防护**：`scripts/golden_zh_en.json` 增 4 条（`zh_decimal_pct` / `zh_decimal_unit` / `zh_decimal_multi` / `en_version_dot`），
  G4 金句门从 20 句变 **24 句**，导出后实测 **PASS（2 音色、G2P 处处一致）**。
- 来源：`.tmp/bench/longform/`（运行时契约审计）；A/B 与产物在 `.tmp/bench/sentfix/`、`out/eval/sentfix_{off,on}/`。

### Fixed（读音通道收益上界实测：上界只有 0.15–0.18 pp；三处口径更正，2026-11-14 23:30）
- **新增证据** [`reference/research/reading-prize.md`](reference/research/reading-prize.md)：读音通道的全语料 CER 上界实测 = **0.15–0.18 pp**
  （bootstrap 95 % CI 0.086–0.249），而**只修 `为` 一个字就拿到 0.15–0.17 pp**——补丁改动 1,952 次 ≈ 外推错误数 1,985 的 **98 %**，
  "修全部"只比"只修 `为`"多 **1.02×**，其余 20 个高风险字合计 **≤0.02 pp**（低于仪器分辨率：配对 **±0.59 pp**、pooled 地板 0.1–0.2 pp）。
- **最小对听觉测试（40 对 / 48 槽位 / 1,030 参考字，已做完）**：错读在声学上确实存在（重复调用地板 **0/48**、方向 100 %），
  但 ASR 有 **81.2 %** 的槽位直接改写成 `为`，能区分的只有 18.8–20.8 % → **CER 结构上看不见这个通道**。
  机制：错读 `wei4` 有 138 个同音字，实测 368 个 `为` 槽位的 ASR 替代字 **100 %** 是 `wei4` 高频字（未 35 / 位 13 / 卫 13 / 魏 6）。
- **推翻的三条旧说法**（已在 [polyphone-audit §9](reference/research/polyphone-audit.md) 追加更正，不改写历史）：
  1. S1 **不是 12k 句均匀抽样**，而是从含 ≥1 高风险字的 **6,439 句（53.7 %）** 里抽的 → 19.1 % 是**条件错误率**；
  2. `为 52/94 = 55.3 %` 是**跨集合混合数**（S1 85 + S2 9），**S1 单独是 52/85 = 61.2 %**；
  3. "读音能缩小学生 vs 教师差距" —— **错**：读音是**共模**，教师学生同吃一串音素，修读音两臂同时下降 →
     **`+1 pp` 相对门不变**；前端钉住的是绝对地板，不是相对差距。
- **新发现的第二条通道**：`tone_sandhi` 过度中性化在 S1 有 **20 处**（`地` 11、`得` 9，全 `neutral_5`，实语素也被轻声化），
  字典补丁修不动（规则层）且**从未 A/B**；S1 真正"听起来调不对"的音节 = **78/304 = 25.7 %**（比字典错多 34 %）。
- **结论：不为读音层上小型学习式消歧器**（它能抢的空间 ≤0.02 pp、且 81 % 错读连 ASR 都听不出）。
  补丁不是坏工程——它就是全部收益。剩下该做的是 `tone_sandhi` 的 T1 式 A/B 与人耳 ABX。

### docs（链路解剖 + 训练上限审计，2026-11-14 23:15）
- 新增 [`reference/research/pipeline-anatomy.md`](reference/research/pipeline-anatomy.md)：文字→语音 6 段数据流全文用 **Mermaid** 表示
  （主链路 / 三档帧率阶梯 / 两半接缝 / 杠杆象限图）。本轮**新测并复现**的常数：1 时长单位 = **600 采样 = 25 ms（40 Hz）**、
  1 声码器帧 = **300 采样 = 12.5 ms（80 Hz，F0/N 与谐波源都在这一档）**、`S = 600·F`、`F0 长度 = 2·Σpred_dur`
  （探针 `.tmp/bench/pipeline_probe.py`，在真实语料分片上断言通过）。
  同时给出「三个不可逆决策点」（读音 / 时长坐标系 / 512 维接口）与「按能否被下游补救排序」的误差来源表。
- 新增 [`reference/research/training-headroom.md`](reference/research/training-headroom.md)：回答"能不能靠再训练提升教师/学生上限"。
  **判决：不是欠训练** —— 文本端与论文配方 6 项**逐项 1.00×**、语料 **1.90×**（45.46 h vs 23.9 h）、
  解码器刷新步数 0.30–0.40× 但热启动自已吃满配方的 v1.3，英文 UTMOS **4.3686** vs 上游发布 **4.38**。
  **配对 CER**（200 句中文桶，同仪器成对）：学生/教师 8.831 %/8.664 %，差 **0.167 pp、配对 SE 0.302、p=1.00**，
  64.5 % 转写逐字相同、5,247 字只差 **2 个字** → **"追教师"这个目标已经达成，那 0.17 pp 统计上不存在**。
  前端错音对 8.66 % 地板的贡献上界 **0.2–0.4 pp**（0.94 % 字符读错，其中仅 0.049 % 真换音节），
  与 `为` 修复的全局折算 **−0.18 pp** 互校一致。**教师不可提升**：无真实中文音库（0 h）/ 无 trainer / 无算力，三条独立否决；
  代价链实测 **≈13.9 h** 且 5 个中间目标全变。

### feat（R8 P0：读音修订的 `为`+代词守卫 + `enable()` 顺序，2026-11-14 21:40）
- Tier 1 A/B 发现 6 句 wèi 守卫里 2 句被误读：jieba 把 `为`+代词切成两词 → 短语表失效、翻转后的单字默认接管。
  修法 `RevFrontend`：单字 token `为` 的下一个实词以 我/你/他/她/它/您/咱/谁/民/人/此/何 开头 → 把该 token 的 `为2` 改回 `为4`（只换一个调号，结构不变）。
- `--selftest` 现覆盖 4 句守卫 + 5 句系词，PASS（结构契约 0 违例）；运行时实测 `为我/为人民/为了` 保持 wèi、系词 `为` → wéi，len 与 `/` 数不变。
- 修死顺序坑：`ZHFrontend.__init__` 会 `large_pinyin.load()`，必须**先装 frontend、再打字典补丁**；新增 `enable(g2p)` 固定这一顺序，
  `paradee_zh.py` 的 `PARADEE_ZH_READING_REV=1` 与 `g2p_reading.build_g2p(True)` 都走它。
- 记一条新坑：同进程构造两个 `ParadeeZhEn` 后退出偶发 `recursive_mutex lock failed`（exit 134），结果不受影响。

### docs（用户 2026-11-14 21:15 拍板：P0/P1/P2 批准；三项门禁照建议改；P3 等 P1）
- **决策落文档** → `ROADMAP §6`（决策记录 + **§6.1 读音修订 trade-off 表**：体积零、性能零、风险全在读音正确性）
  与 `ROADMAP §7`（P0→P1→P2 执行表 + 每项预注册判据；P3 推迟）。
- P0 = R8 Tier 1 收尾（`为我`/`为人民` 守卫 + 人耳 + 决定默认开/可选）；P1 = 口语语料 + 语料侧读音修复（唯修 `děi` 之路）；
  P2 = 三门固化（声调 decisive / G1·G2 DTW 0.90 / 中文 CER 教师+1 pp）。

### fixed（`tone_check.py --help` 崩溃：argparse 帮助里的 `%` 未转义）
- `tone_check.py --help` 抛 `ValueError: incomplete format`（帮助串里有 `8.6%`，argparse 会拿 `%` 做格式化）→ 改成 `8.6%%`。
  这条是文档正交化验收时"`--help` 28 通过 / 1 失败"抓到的真 bug；修后 `--help` 与 `--self-test` 都 exit 0。

### docs（四件套正交化：事实只留一处 + 证据索引 + 新文档 CONTRIBUTING，2026-11-14 20:50）
- **新增 [reference/research/README.md](reference/research/README.md)**（证据索引：文件名 / 一句话结论 / 关键数字 / 复现命令）；
  四件套里所有"数字去哪查"改成指向它。
- **新增 [CONTRIBUTING.md](CONTRIBUTING.md)**（仓库目录树 + 入库规则 + 一次改动的流程 + 提交前自查）；README 保留文档地图并指向它。
- **新增 [reference/research/voice-selection.md](reference/research/voice-selection.md)**：AGENTS §8.2 的音色选型数据**原样搬家**
  （16 音色 × 10 难料 + 6 音色 × 20 平滑料 + zf_002 裁决），ROADMAP D3 只留结论 + 指针。
- **搬运**：ROADMAP M5 的「按症状选旋钮」playbook → [AGENTS §5.2](AGENTS.md)；AGENTS §8.5 目录速查 → 并入 §3 与 CONTRIBUTING；
  AGENTS §8.1/§8.3 的 M 系列逐项状态 → 收敛到 ROADMAP §4「验收门现状」（门数字的唯一权威处）。
- **AGENTS 压缩**：49 KB / 533 行 → 30 KB / 290 行；§8 只留**最近 3 段**（R8 / 实验 R2 / R1+分词）+ 历史指针；
  §2 硬约束 13 条与 §7 文档纪律**逐字保留**，9 个 `<a id>` 锚点全部保留。
- **Fixed（过时数字/口径，均按证据改，未静默改）**：
  - 金句 CER：AGENTS 曾写 **0.96%**（早期只取 8 句 zh）→ 现行为 **4.53%**（6 zh + 2 cs，`.tmp/logs/verify_artifact.log` 14:19 起）。
  - 交付验收：AGENTS 曾写 **5/6** → 门按证据重锚后 **6/6 PASS**（2026-11-14 14:22）。
  - G4 G2P 一致性：AGENTS 曾写「（113/110/109）」→ 那是金句的**音素长度**，G2P 门本身是 `n=100, 全部 identical`（`out/reports/g4_g2p.json`）。
  - RTF 4 线程：AGENTS 一处写「~78×」→ `out/reports/rtf.json` 实测 **73.5×**（1T/2T = 35.7/53.4）。
  - 声调 **8.6%** 全部改标 `legacy`，与 decisive **1.36%**、新窗口 9.09% 一起引用（规则见 measurement-caveats §1）；
    训练日志的 `f0_rmse_hz 51 Hz` 改标「自由轴」（= 现在的 `f0_rmse_hz_free`，教师轴 **14.25 Hz**）。
  - cs CER 标明仪器：**Paraformer 10.06%**（G2）vs **Whisper 混读通道 5.41%**（G3 门口径），两处不再混用。
  - 单字词占比：**28.78%**（本语料 4000 句）与 **28.5%**（500 句探针）是两批样本，不再互相覆盖。
  - ROADMAP 北极星「单核 ≥40×」与已重锚的门（1T ≥25× / 2T ≥40×）矛盾 → 改为一处定义 + 门待拍板项单列。
  - ROADMAP M2/M5/M6 状态停在 🔄 → 按实测改 ✅；M4 的「GAN 10k」改「3000」。
  - README「scripts 自研代码 11 个」→ 改为不写死数量（清单在 AGENTS §5.0）；旧目录树里 research 只有 5 个文件 → 删树、改指向索引。
  - AGENTS 悬空指针 `§8.9` / `§8.10` / `§8.11` / `§8.12`（章节已压缩）→ 改为指向 ROADMAP §4 / research 证据。
- **同步并行产出**：`reference/research/reading-rev-ab.md`（Tier 1 端到端 A/B：可启用、范围限 `为`）已进证据索引，
  AGENTS §8.1 与 ROADMAP §5/§7 由「A/B 待做」改为「A/B 已过，剩守卫修复 + 人耳」。
- **新增锚点**：`AGENTS.md#docs-discipline`（§7，供 CONTRIBUTING 引用）；ROADMAP `#gates`（§4 验收门现状）。原有锚点一个未删。

### feat（G4 G2P 门支持部署期读音修订：`--reading-rev`，2026-11-14 19:56）
- 读音修订层一旦在部署期打开，「训练期 G2P == 部署期 G2P」必然不成立——门会红，但红的原因不是错位而是**刻意的修订**。
- `g2p_consistency.py --reading-rev` 在**两条路径都建好之后**应用同一份补丁，门仍在验「部署 == 训练」，只是两边都带修订；
  另打三条探针证明层真的开了（`面积约为1.54平方公里。`/`这个方案为最佳选择。` 变 CHANGED；`因为/为了` 保持 same），
  并显式警告：语料是**无修订**合成的，这个分歧只能由 Tier 1 端到端 A/B 背书。默认（不开 flag）行为不变。

### feat（R8 Tier 1：可选读音修订层，修 pypinyin 单字「为」默认 wei4 → wei2，2026-11-14 19:35）
- 机制：pypinyin 单字「为」默认 wei4，多字词（成为/认为/行为/较为）走短语表是 wei2；wiki 体的系词「X 为 Y」是单字 → 全读 wèi。
  语料 2,907 次「为」里 **73.0% 是系词位**（证据 [polyphone-audit](reference/research/polyphone-audit.md)）。
- `scripts/g2p_reading.py`：`load_single_dict` + `load_phrases_dict` 补丁，**必须在 ZHG2P 构造之后**应用
  （`ZHFrontend.__init__` 的 `large_pinyin.load()` 会覆盖补丁）；保住 wèi 的多字用法（因为/为了/为此/为何 + 为人民/为着/为他…）。
- 契约：`--selftest` 断言 len / `/` 数 / 标点位置与原版逐字相同；60 句语料 changed=10、0 违例；3000 句 changed=442 = **14.73%**、0 违例。
- `scripts/paradee_zh.py`：`PARADEE_ZH_READING_REV=1` 时启用，**默认关闭**（交付行为不变，直到端到端 A/B 通过）。
- 与 [AGENTS §8.1](AGENTS.md#state-r8) 同步：Tier 1 已落地，但**打开它之前必须先过 A/B**。

### eval（R2 → REJECT：解码器适配学生特征这条路两次都失败，2026-11-14 18:05）
- R2（v1.0 解码器热启动 + 学生特征 + **保留对抗损失** 1500 步）跑完 600 句：四条预注册规则里
  **rule1 DTW 1.0748 → 1.0982（+2.2%）FAIL**、**rule2 UTMOS(en) 4.1975 < 4.20 FAIL**、
  **rule3 cs CER 10.06 → 11.22%（+1.16 pp）FAIL**、rule4 说话人 1.001–1.004 PASS。
  UTMOS en 4.37→4.20 / zh 3.72→3.14 / cs 4.05→3.52：GAN 把 stage 3 的崩塌压小一半，但没有阻止它。
- 两次训练器 8 句 `dtw_l1` 都"变好"（stage 3 0.7884→0.7426；R2 0.7317 为三条里最好），而 600 句实测两次都变差
  —— 8 句读数与真实结论**第三次反向**，只能当"没崩"的健康检查。
- **v1.0 继续是交付物**（8.46 MB），无 v1.1、不新建基准。结论：问题在两半**相接的特征形态**，不在解码器拟合能力。

### fix（看板：R2 看不到 + 图例遮挡 + 一个静默 bug）
- `plot_training.py`：RUNS 原写死三条日志，`r2_gan.log` 从不进看板 → 现在显式列出 R2/stage3 并自动发现新 run
  （排除 chain/attempt/driver 这类"抄了一份 stdout"的日志）；legend 全部移到坐标区外/整图底部，不再压曲线。
- 静默 bug：`KNOWN_RUNS` 写成 `{path: label}` 与主表 `{label: path}` 方向相反，`update()` 后每个已知 run
  都解析成 0 步被过滤 —— 看板只剩 M0 格式样例。

### fixed（R2 驱动：崩溃被读成通过）
- `$PY - ... | tee` 的退出码来自 `tee`，R2 判决块崩溃后 driver 仍打印 `verdict exit=0 (0=ACCEPT)`。
  现在先落 `$L/r2_verdict.txt` 再 tee，保留 python 状态，并强制要求 `out/reports/r2_verdict.json` 存在。

### eval / fixed（分词改进的端到端 A/B + g2p_patch 契约护栏，2026-11-14 16:40）
- **端到端 A/B**（同一交付 ONNX，只换中文读音来源；50 目标句 + 40 对照句）：
  音频层面**确实可测**（37/50 句时长变，中位 +25 ms；mel-L1 **0.634** vs 同音素重复调用地板 **0.249**），
  但 **CER 整体不显著**：目标集 9.54% → 8.74%（Δ−0.80 pp，16 好/7 坏/27 平，**p=0.093**）；
  只有「改动确实是修复」的 35 句子集 **9.35% → 7.82%（−1.53 pp，p=0.021）**，
  含 patch 自己错的 15 句反而 9.98% → 10.91%。结论不变：不值得为此重建语料。
- **修 `g2p_patch.py` 的契约缺陷**：原先 3/1000 句（含 `《》` + 数字）宽上下文读音会让变调/儿化多吐一个音素
  （len 60→61）。现加**契约护栏**：宽上下文音素数≠逐词读法时退回逐词读法并计 `len_mismatch`；
  3 个复现句进 `--selftest` 固定用例。修后 zh 1000 句 violations=0（changed 70/1000=7.00%）、cs 14/1000=1.40%。
- **记录一个部署事实**：交付 ONNX 图含 `RandomNormalLike`，同一音素串连调两次 `max|Δw|≈0.12`
  → 任何音频 A/B 必须先测重复调用噪声地板；torch 侧评测靠 `manual_seed` 才确定。

### fixed（R5-1：`f0_rmse_hz` 的帧轴 —— 只动评测，不动损失，2026-11-14 16:20）
- 根因比原记录更具体：两边**都是 2F**，错的不因子 2，而是**两条 2F 轴被两个不同的时长向量各弯一次、中间零重采样**
  （`aln=alignment(pred_dur)` 铺学生轴 vs `r["F0"]` 的教师轴，只做 `min` 截断）。累积漂移均值 66 ms / 最大 138 ms，
  600 行里 540 行长度不同。
- `f0_rmse_hz` 改到**教师帧轴**（与 `l_f0` 同一轴）：600 行 ALL **14.25 Hz**（cs 12.63 / en 17.36 / zh 12.76）。
  旧值原样保留为 `f0_rmse_hz_free`（ALL **47.96 Hz**）。12 句老口径 51.119 → 12.633（与训练日志逐位一致）。
- 自证：教师→教师 **0.0 Hz 整**；反向对照（教师 F0 放到错轴）旧口径仍给 50.4 Hz → 旧数字几乎全是几何量。
- 新开关 `--eval-no-audio`：`--eval-only` 大批量核对时不往 `checkpoints/` 写 wav。
- 证据与「历史数字怎么读」：`reference/research/measurement-caveats.md` §2.1。

### feat（基准冻结工具，2026-11-14 16:15）
- `scripts/freeze_baseline.py`：`--freeze`（拒绝覆盖已有版本、`cp -c` clone、逐文件 sha256、从 `report.json` 抽指标快照、
  记 git commit/provenance）、`--verify`（重算哈希，任一不符 exit≠0；断言 onnx ≤9 MB）、`--selftest`（8 case，
  含「改一字节 → verify 必须红」「9.5 MB → 体积门必须红」）。实测 `--verify v1.0` = PASS。
- `baseline/v1.0_manifest.json` 增 `notes`：记录 tone decisive 两个窗口口径（0.0136 vs 冻结报告里的 0.0071）
  与两次 RTF 测量的来源差异；不改任何 sha256 或原值。

### eval（R1 对调实验 + DTW 2×2 归因：两半各约一半，2026-11-14 15:48 / 16:45）
- **R1（600 句，无训练）**：教师文本端特征 + 我们的解码器 → `out/eval/g2_tt/`。
  DTW **1.0748 → 0.8670（−19.3%）**、raw log-mel L1 **2.5676 → 0.8696（−66.1%）**、时长差 101.8 → 0 ms；
  UTMOS 几乎不动（±0.02）；**cs CER 反而变差**（10.06→11.78%），说明混读优势来自「学生文本端 + 我们的解码器」这一对。
  落进预注册带 0.80–0.95 → 执行 R2。
- **DTW 底噪**（`out/eval/floor`，150 句）：教师特征 → 教师自己的解码器 = **0.3077**（论文的底 0.12）。
  **2×2 归因（四臂同一批 150 句）**：TT 0.3077 / ST 0.8285 / TS 0.8625 / SS 1.0668 →
  只换解码器 +0.238、只换文本端 +0.204、交互 −0.32 → **Shapley 解码器 52.2% / 文本端 47.8%**（两半各约一半）。
  ⚠️ 当天早先写的「解码器占超额误差 73%」「对论文只差 11%」**已撤回**（前者把两个相对底噪的差当加性分量，
  后者只是总量之比且同批分量相反）。审计同时给出两条硬限制：重渲染对教师原音 SNR 20.8 dB，
  log-mel clamp 1e−5→1e−8 会让 TT 0.308→0.940、SS 1.067→1.936 → **DTW 绝对值只在本栈内可比**。

### fixed（两处让 R1 跑不起来/测不出来的缺陷）
- `make_eval_set.py --text-side teacher`：教师分片的 `t_en/F0/N` 在 CPU、解码器在 MPS →
  `RuntimeError: input(cpu) and weight(mps) must be on the same device`。补齐 `.to(DEV)`。
  （6 句冒烟跑在 cpu 上，掩盖了它。）
- `make_eval_set.py --dec teacher --text-side teacher`：教师分支从不给 `pasr` 赋值 →
  `UnboundLocalError`，所以「教师→教师」的底噪以前**根本测不出来**。改用两条分支都算好的 `asr`。

### feat（R2 一把过 + 中文 G2P 读音变体实验件）
- `scripts/run_r2_gan_feat.sh`：从 v1.0 解码器热启动 + `--feat-ckpt` 学生特征 + **1500 步 GAN**（对抗损失留着，
  这是它与被否证的 stage 3 的唯一区别），跑完自动 G2 并按四条预注册规则打印 ACCEPT/REJECT
  （DTW ≥3% 改善 / UTMOS(en) ≥4.20 / 任一 CER 桶恶化 ≤0.5 pp / 说话人比值 ≥1.00）。
- `scripts/g2p_patch.py`：`ClauseReadFrontend`，把中文读音上下文从「一个 jieba 词」放宽到「一个标点分句」，
  硬契约：`len(ps)`、`/` 数、标点位置与原版逐字相同（`--selftest` 12 固定 case + 200 语料句，0 违例）。

### docs（教师中文分词机制调研：结论 = 不是瓶颈）
- 新增 [teacher-g2p-tokenizer.md](reference/research/teacher-g2p-tokenizer.md)：调用链逐行、
  jieba 决定的两条通道（`/` 词边界 + POS→变调/儿化）、pypinyin 词表作用域（411,957 条短语表）、
  8 条薄弱点、7 个可优化旋钮（每个带与教师分布的一致性风险与成本）。
- 新增 [teacher-seg-evidence.md](reference/research/teacher-seg-evidence.md)：4000 句实测。
  分词确实碎（zh **28.78%** 的词是单字词、`/` 占音素串 **12.00%**），但**真错读只占多音字位置 0.15%**，
  真正改变音素串的是 **57/4000 句 = 1.43%**、**66/314,755 字符 = 0.021%**。
  系统性错误只有 `为`(23) 与 `地`(11) 两个字符。
- **决策：不为此重做语料**（收益 0.02% 音素字符；成本 3.9 h 重合成 + 5 h 文本端重训；推理期改 `/` 已被 P3 否证）。

### feat（基准冻结 + 优化路线 + R1 工具，2026-11-14 15:00）
- **基准 v1.0 冻结**：`checkpoints/baseline_v1.0/`（文本端 48M / 解码器 79M / int8 8,462,135 B / config）
  + 报告快照 + sha256 清单 `baseline/v1.0_manifest.json` + 只读规则 `baseline/README.md`。
  后续所有候选与它对比；禁止原地覆盖；换基准必须新建 v1.1。
- **优化路线落文档** `reference/research/optimization-plan.md`：差距判断 → 第一性原理（误差在解码器段）→
  R1–R6（每步预注册判据）→ 不做清单（6 项，均有证据）→ 交接命令。
- `make_eval_set.py` 新增 `--text-side {student,teacher}`：用**语料里已存的教师中间量**（`t_en/F0/N/pred_dur`）
  驱动解码器，复现论文"教师文本端 + 学生解码器"那一格。新增 `scripts/run_halfswap_eval.sh` 一条命令跑 R1
  （评测集 → 指标 → 与基准对比 → 试听包 → 打印预注册判据带）。冒烟 6 句 DTW 0.833（仅证明管线可用）。

---

<a id="v100"></a>
## [1.0.0] - 2026-11-14 — int8 ONNX 交付版

**交付快照**（本版之后每一节都是过程记录；只有这一版是可交付物）：

- **产物**：`models/paradee_zh_en/paradee_int8.onnx` **8,462,135 B（8.46 MB）**；同目录 fp32 `paradee.onnx` 34.78 MB；参数 **7.885M**（文本端 4.232M + 解码器 3.653M）。
- **验收**：`scripts/verify_artifact.sh` **6/6 PASS**（2026-11-14 14:22）—— 体积 ≤9 MB / G4 金句 / G4 端侧 G2P 一致 / 中文 CER / UTMOS / RTF（1T **35.7×**、2T **53.4×**）。
- **质量锚点**（后续一切对比的基准；权威数字在 [ROADMAP §4](ROADMAP.md#gates)）：CER zh **8.83 %** / cs **10.06 %**（en 的 14.38 % 是「Paraformer-zh 测英文」的仪器 artifact，**不得引用**，见 [measurement-caveats](reference/research/measurement-caveats.md)）；UTMOS **3.72 / 4.37 / 4.05**（教师 3.94 / 4.52 / 4.19）；说话人比值 **1.018–1.020**。
- **冻结**：`baseline/v1.0_manifest.json` + `checkpoints/baseline_v1.0/`（**禁止原地覆盖**；换基准须新建 v1.1，见 [baseline/README](baseline/README.md)）。
- **当时已知的短板**：中文自然度比教师低 **0.22 UTMOS**；交付模型**非确定**（图内 `RandomNormalLike`）；死气（pad/句间静音）占 **25.7 %**。
- **本版内容**：交付前的最后一轮纠错 —— 三个"假数字"的测量口径、三条"静默 PASS"路径、RTF 门重锚、stage 3 否证，最后是正式 G3 + 交付验收。

### eval（正式 G3 + 交付验收，2026-11-14 14:01 / 14:22）
- **G3（600 句，交付解码器 `vh_zh_en_gan`）**：`out/eval/g3/report.md`。3 PASS / 2 FAIL，**两条 FAIL 都是门/判据问题**：
  CER zh **8.83%**（教师 **8.66%**，而门是 ≤8% —— 门比教师自己还严）、声调 **8.60%**（legacy 口径 artifact；
  新窗口 decisive **1.36%** → 同一份测量达标）。PASS：CER cs **5.41%** vs 教师 7.04%、混读召回 **0.8067** vs 0.7667、
  样本量 600。UTMOS 3.72/4.05/4.37（教师 3.94/4.19/4.52），说话人比值 1.018–1.020。试听包 `out/listen/g3/`。
- **交付验收 `scripts/verify_artifact.sh` = 6/6 PASS**：8.46 MB、G4 金句、G4 G2P、金句 CER **4.53%**（修好后的
  6 zh + 2 cs 口径；旧文档 0.96% 是「只取 8 句 zh」的假口径）、UTMOS、RTF **1 线程 33.2× / 2 线程 53.2×**。

### fixed（G3 跑出来的 4 个「报告/门禁」缺陷）
- `tone_check.py` 改字段名（`syllables`→`n_syl`）让 `eval_report.py` 的 report writer `KeyError` →
  **report.json 写了、report.md 没写**。现保留两套字段名（向后兼容），writer 用 `.get` 兜底。
- `run_g3_eval.sh` / `run_g2_report.sh` 在 gate FAIL 时 abort → **最需要报告的失败 run 没有报告和试听包**。
  现在 gate FAIL 也出报告+试听包，最后再 exit 1。
- `eval_report.py` 新增 `--reuse`：复用 `--set` 里已有的逐指标 JSON，只重算判决与文本（重建 G3 报告 25 min → 3 s）。
- `verify_artifact.sh` 的 RTF 门从「单线程 ≥40×」改为**两道真门**：1 线程 ≥25×（论文 Table 2 自己 25.0×）+
  2 线程 ≥40×（端侧目标），与 `run_m6_export.sh` 一致。

### eval（stage 3 被否证：解码器吃自己的上游让一切变差，2026-11-14 12:50）
- **REJECT**（预注册四规则里 3 条 FAIL）：同一 600 句 held-out、同一文本端、只换解码器 →
  DTW **1.0748 → 1.1284（+5.0%，要求 −3%）**、UTMOS(en) **4.369 → 3.513**、cs CER **+0.91 pp**；
  另有 UTMOS zh 3.72→2.45、cs 4.05→2.71、混读召回 0.807→0.770、说话人比值 1.02→0.96–0.98。
  **导出未执行，交付解码器仍是 stage1/2。**
- 训练器内 **8 句** `dtw_l1` 曾显示 0.7884→0.7426（−5.8%），与 600 句自由跑的 **+5.0% 方向相反** ——
  8 句读数只能当「没崩」的健康检查。证据 [stage3-cascade-experiment](reference/research/stage3-cascade-experiment.md)。

### fixed（三个「假数字」的测量口径，2026-11-14 下午）
- `tone_check.py` **off-by-one**：音节窗口从 token 0 切，而语料是 `ids=[BOS]+ps+[EOS]` → 每个窗口前移 1 token
  （首音节吞 300 ms BOS）；用教师曲线量 **38.3% 的方向判定会变**。修 `BOS_TOKENS=1` + 新增
  `--new-semantics`（no_claim 不计错、decisive 子集 `|slope|>0.02`）+ 23 项零依赖 `--self-test`。
  **默认语义不变**（不传开关逐位复现 0.0860）。
- 声调实测（同 200 句）：旧口径 **0.0860** / 修窗口后全音节 **0.0909** / 有定义 **0.0552** / **decisive 0.0136**。
  → 「8.6% 是最大弱项」**结论撤回**：451 个错误里 202 个落在「教师自己近乎平」的音节上。
- `eval_report.py` 新增 `--tone-new-semantics`（默认关，历史报告可比）；`run_g3_eval.sh` 用 `TONE=decisive` 打开。
- 训练日志 `f0_rmse_hz = 51 Hz` **94% 是帧轴错位**（学生时长铺 `pF0` 却按教师时长铺的 `r["F0"]` 逐帧相减，
  累积边界漂移最大 140 ms）：真实误差 **6–9 Hz**，教师帧轴上 14.70→**12.63 Hz（−14%，其实在降）**。
  → 「F0 头偏弱、该加 `l_f0`」的判断撤回。证据 [measurement-caveats §2](reference/research/measurement-caveats.md)。
- DTW 口径：设备差异 **3.5e−6**（论文 §A 的 CPU/MPS 0.39 不适用于我们的解码器）；但 16-bit 写盘会把
  近静音 bin 的 floor 比例从 13.3% 压到 0.2%，同一段音频 DTW 动 **0.36** → 绝对 DTW 不跨写盘格式比较，
  配对比较仍有效（同一句 8 个噪声种子 sd **0.003**）。证据同文件 §3。

### fixed（验收工具链的三个「静默 PASS」路径，2026-11-14 12:40，对抗式审计）
- `run_stage3_accept.sh`：规则 3/4 是**条件 append**，指标缺失时规则整条消失而 `ok=all(...)` 仍可 True
  → 四条规则**无条件 append、缺数据判 FAIL**；新增规则 0（`all_ok`/`errors`/600 句）；
  跑前 `rm -f $SET/report.json`（陈旧报告会打印旧判决）；BASE/SET 增加「同一批句子 + 同一教师音频」断言。
- `run_m6_export.sh`：RTF 步骤 `| tee` 吞返回码且**没有阈值比较** → 改成真门（1 线程 ≥25× 论文锚点 +
  2 线程 ≥40× 端侧目标，`RTF_MIN_1T`/`RTF_MIN_T2` 可覆盖）；导出改为**先写 `.staging`，全门通过才换上位**
  （旧的原地覆盖会让 G4 失败时坏产物已经上位）。
- `run_g2_report.sh`：`TRAINLOG` 被定义但 `--train-log` 写死 `.tmp/logs/m4_stage2.log`（stage 3 的 G2 报告
  因此引用 stage 2 的损失表）→ 改用 `$TRAINLOG`。

### changed（RTF 门按证据重锚；需要用户确认）
- 空载实测（12:18 机器空闲）：**1 线程 35.7× / 2 线程 53.4× / 4 线程 73.5×**（`out/reports/rtf.json`）。
  论文自己的模型 1 线程是 **25.0×** → 旧的「单线程 ≥40×」对论文也不成立；已改成
  **1 线程 ≥25× + 2 线程 ≥40×**（两道都是真门）。旧值 34.7/53.7/68.2 是带训练负载的下界，已标注。

### docs（音色历史一致性 + 现状对账，2026-11-14 12:35）
- AGENTS：平滑料数字换成 `out/voice_screen_smooth/` 的实测值（旧的 4.106/4.016/3.694 是另一套 6 音色实验，
  `zf_021` 根本没进平滑料）；`zf_001` 标签「现用」→「换之前在用」；zf_003 padding 1.04→1.03；
  「CER 最低/voiced 最高」补上比较集；en 桶「12 片保留」补上最终 17 片。
- ROADMAP：教师 zh UTMOS 上界 3.54（zf_001 时期）→ **3.94**（G1/G2 的 `utmos_teacher`）；音频量 42.4 h → **45.46 h**；
  D3 的 `+0.49/+0.42` 证据指针从 data-eval §F（那里结论是定 zf_001）改为 `out/voice_screen*/` + AGENTS §8.2。
- README：`+0.49/+0.42` 证据指针同上；状态行从「M3 训练中」更新为「M6 产物已出，G3 在跑」。
- data-eval §F 末尾**追加**一条「后续被推翻，D3 最终 zf_002」的指针（不改动原有历史表格）。

---

<a id="040"></a>
## [0.4.0] - 2026-11-14 — M5 首个可评测的中英模型

**阶段**：M5 —— 模型第一次"可以评测"。

M4 两阶段跑完（stage1 20k 谱损失 + stage2 GAN 3k），第一次拿到全套指标：DTW / CER / UTMOS / CAM++ / 混读 / 声调一把过，
并导出 fp32 + int8 两份产物（int8 已 8.46 MB）。试听包与混读归因（`cs_cer_split`）在这一段成型。
同段还把 **P3（推理期合并单音节段）** 判成 **DISABLE**：富集样本上 F0 跨边界跳变 +15.2 %、CER +0.62 pp，无一门变好。

### eval（P3 定论：推理期合并单音节段 = 不启用，2026-11-14 11:10）
- `seg_ab.py` 在学生 + 导出 ONNX 上跑两套样本。**代表性文本：合并只删掉 −4.9% 的 `/`**（G.1b 的 −27%
  是单字词富集样本上的数）→ 判 INCONCLUSIVE（作用量不足）。**富集样本 −24.1%**：`energy_dip` 0.0%、
  平滑度 −3.4%、**F0 连续性 +15.2%**、逐对一致性 47%、**CER +0.62 pp** → **DISABLE**。
- 结论：**推理期不启用合并**；若要更少的弱边界，必须**在语料侧**合并后重训文本端（推理期改动音素串
  等于把输入挪出训练分布——这就是为什么教师侧 G.1b 看到 −6.8% 凹陷、学生侧反而变差）。
- `seg_ab.py` 两处修正：新增 `merge_has_effect` **作用量前置门**（删掉 <10% 分隔符 → INVALID/INCONCLUSIVE，
  不许让噪声把结论推成 DISABLE）；修 `seps/sent` 重复除以 n（9 个/句显示成 0.2）的打印 bug。
  证据 `out/reports/seg_ab_{repr,single}/report.md`，复盘 [data-eval §G.4](reference/research/data-eval.md)。

### fix + docs + feat（试听包修好 / 混读归因 / M4 stage 3，2026-11-14 11:00）
- **fix: `out/listen/g2` 是空目录**（用户验收时发现）。根因：G2/G3 用 `listen_pack --pairs <ckpt>`，
  而 `train_vhead.py` 把 `held_*.wav` 写在 `eval_<step>/` 子目录里 → glob 落空，而"试听包"那步仍打印成功。
  修：新增 `--manifest <eval set>/manifest.jsonl` 模式（**取报告数字真正测的那批对**，带逐条 CER 标签 +
  `listen_pack.md` 播放顺序 + `montage_<bucket>.wav`），G2/G3 脚本改用它，空包直接 `SystemExit`。
  现在 `out/listen/g2/` = 30 对 wav + 4 个 montage + 清单。
- **docs: `reference/research/why-cs-beats-teacher.md`** —— 「为什么混读比教师好」查清：
  **文本端不动、只换解码器**，cs CER 14.57%（教师解码器）→ **9.91%**（我们的 vhead），教师本身 12.64%。
  优势 **100% 来自解码器**（跨音色共享 + 英文咬字学自真英文教师 `af_heart`）。
  排除的解释：韵律更平（F0 标准差 3.807 ≥ 3.673 st，反而更有起伏）、术语越多越占优（分层不单调）、
  单套 ASR 偏好（Whisper 同方向）。新工具 `scripts/cs_cer_split.py`（汉字/拉丁拆分，torch-free，`--self-test`）。
- **feat: `train_vhead.py --feat-ckpt`** —— vhead 改吃**文本端自己预测的特征**（`scripts/run_m4_student_feat.sh`），
  并按**逐音素时长把学生特征重采样到教师帧轴**（教师音频保持精确目标）。修后 mel **0.85–1.03**、raw_l1 0.98。
- **fix: `checkpoints/vh_$TAG` 双下划线**（`run_m4_stage2.sh` / `run_m4_student_feat.sh`）→ "删旧 run" 一直是
  空操作，新阶段因此**静默 resume 上一阶段**；结尾 `next:` 路径也不存在。改成 `vh$TAG`。
- 新增 [silent-pass-audit §16–§17](reference/research/silent-pass-audit.md)：stage 3 的三个"不报错的坑"
  （padding 让文本端慢 1.8× / 裁到 min(帧数) 等于教模型压缩语音 / 路径空操作）+ 混读归因小结。

### eval + deliver（M4 完成 / G2 出报告 / M6 产物，2026-11-14 09:40）
- **M4 stage2 GAN 3000 步完成**（08:49，3.16 s/步；上游 10k 步在本机要 10 h，按实测重定预算）
- **G2 报告**（600 句，完整学生）：`utmos_en` **4.369 ≥4.2 PASS**、style 分离 PASS、样本量 PASS；
  `dtw_le` **1.0748 vs 门 0.40 FAIL**（门比论文完整学生的 0.81 还严 —— 判据问题）。
  CER：zh **8.83%**（teacher 8.66）、cs **10.06%**（teacher 12.71，比教师好 2.65 pp）、en 14.38%（teacher 14.60）；
  说话人相似度比值 **1.02**；UTMOS zh 3.72 / cs 4.05 / en 4.37
- **M6 交付产物**：`models/paradee_zh_en/paradee_int8.onnx` **8.46 MB**（fp32 34.78 MB）
- **交付验收**（`verify_artifact.sh`）6 项 5 过：体积 / G4 金句 / G4 G2P（113-110-109）/
  **中文金句 CER 0.96%** / UTMOS；❌ 单线程 RTF < 40×（2026-11-14 实测 34.7×；2 线程 53.7×、4 线程 68.2×，见 `out/reports/rtf.json`）
- **关键判读**：三个 DTW 不是一回事（教师强制 0.5347 / G1 0.8315 / G2 1.0748），只有后两个可比论文；
  我们的解码器"放大"文本端特征误差（论文是 0.81<0.91，我们 1.07>0.83）→ 下一步应"用文本端预测的特征微调 vhead"。
  详见 AGENTS §8.8 与 [silent-pass-audit §15](reference/research/silent-pass-audit.md)

---

<a id="030"></a>
## [0.3.0] - 2026-11-14 — M2 语料 + M3/M4 训练（首条端到端链）

**阶段**：M2 语料 + M3 文本端 + M4 解码器两阶段 —— **首条端到端链跑通**（本项目的"第一次全流程"）。

M2 合成 24,022 句 / **45.46 h** 教师音频 → M3 文本端训练 → vhead stage1（20k 谱损失）→ stage2（GAN，按实测 3.6 s/步把预算定到 3k 而不是上游的 10k）。
M3 训完当夜自动接 G1 报告；随后先用 M6 预演把交付链**跑通一次**（抓到 2 个 bug），并新增 `verify_artifact.sh` 把六道验收串成一条命令。

### Added（交付验收一条命令 `scripts/verify_artifact.sh`，2026-11-14 07:20）
- 六道检查串成一条命令：体积门 ≤9 MB → G4 金句 → G4 端侧 G2P 一致性 → **中文 CER（真的说出字了吗）**
  → UTMOS → 单线程 RTF；任一失败即非零退出。`ONNX=` 可指向任意产物
- 用它验 stage1 的 smoke 产物：**中文 CER 0.96%**（8 句金句，含混读）、G4 两项 PASS、体积 8.46 MB
- 诚实记录：**RTF 36.4–38.0× < 40× 门**，但这是在 stage2 训练占用 MPS 时测的，**必须空载复测**
- 写脚本时自己踩了两个刚清理过的坑（`cmd | tee` 吞掉退出码、`_` 当累加器），都被实测抓出并修掉

### fix + eval（M6 预演：交付链跑通，抓到 2 个 bug，2026-11-14 06:35）
- **`export_paradee_zh_en.py` 导出成功后 exit 139**（macOS 静态析构 SIGSEGV，与 G2P 门是同一个平台坑）
  → 加 `os._exit(0)`；否则 `run_m6_export.sh` 会把一次完美导出判成失败
- **`make_eval_set.py` 对英文参考也做 `cn2an`** → 英文 CER 虚高（实测一句读对的话被算 48.5%）；
  改为只对 zh/cs 应用。顺带确认：英文 CER 用 Paraformer-zh 测本身不准，只能做相对比较
- **预演结论（用 stage1 解码器导出的 int8）**：8.46 MB、fp32 等价性 1.7e-04、durations 自洽、
  **G4 金句 PASS**、**G4 G2P 一致性 PASS**（zh 113/113 en 110/110 cs 109/109）、
  **中文可懂度 CER 0.00%**（5 句金句）、UTMOS 4.20–4.49、单线程 RTF 35.9–36.5×（非空闲机器）

### eval（M4 stage1 完成；stage2 GAN 按实测重定预算，2026-11-14 06:15）
- **M4 stage1（20k 步谱损失）完成**（05:58:22，exit=0）：DTW 单调 0.5982→0.5784→0.5598→0.5487→**0.5452**
  （对照论文完整学生 0.81），`STYLE_GRAD_ASSERT ok`
- **stage2（GAN）实测 3.6 s/步**且**与 batch 大小无关**（bs 4 与 bs 8 都是 ~3.0–3.6 s）→ 上游 10k 步
  配方要 **10 小时**，今晚跑不完。改由新脚本 `scripts/run_m4_stage2.sh` 以**显式参数**跑 **3000 步**
  （≈3 h），理由写在脚本头注释与 [silent-pass-audit §13](reference/research/silent-pass-audit.md)
- 新增 `scripts/run_g2_report.sh`：把 G2 报告从 `run_m4_vhead.sh` 抽出，重定预算后仍产出**同一套**指标

### eval（M3 训完 + G1，2026-11-14 03:31 / 04:07）
- **M3 文本端 8000 步训完**（2.3 s/步，loss 1.72→0.30）；`STYLE_GRAD_ASSERT ok`，两音色 `used_steps=[8000,8000]`
- **G1 报告**（`out/eval/g1/report.md`，600 句 = 3 桶 × 200）：
  - ✅ `dur_mae` **3.74 ms**（门 ≤15）、两音色 style 行都在学且 distinct
  - ❌ `dtw` **0.8315**（门 ≤0.60）—— **门槛比论文自己的学生（0.91）还严**，见 silent-pass-audit §12
  - 绝对指标：UTMOS **4.12/4.46/3.83**（teacher 4.19/4.52/3.94）、说话人相似度**比值 1.06–1.08**、
    CER 比教师高 +0.7~1.7 pp、混读召回 0.69（teacher 0.767）、**声调错误率 8.6%**（G3 门 ≤3%，弱项）
- 全链自动交接验证成功：M3 done → 试听包 12 对 → `chain complete` → 看门狗拉起 G1 watcher →
  **G1 先验 ckpt step==8000** → 评测 → 报告 → 自动起 M4（04:07:46，水位 2.0）

---

<a id="020"></a>
## [0.2.0] - 2026-11-13 — M1 收口（自研代码全就绪）

**阶段**：M1 收口 —— "自研代码全就绪，可以正式跑长训练"。

`scripts/` 从 11 个扩到 40+ 个；无人值守链（`watch_m3.sh` / `run_g1_then_m4.sh`）与训练看板就位；
音色口径单一化（一切从 `data/config_zh.json` 推导）并**修掉换音色暴露的 4 处"静默通过"**；
MPS 内存策略（两次 OOM、评测期尖峰、撤销 `watermark=0.0` 改定期 flush）在这一段定型；
另有第二轮对抗审查的 5 个 HIGH 修复与夜间链路预检。
**本段结束时**：`0.2.0` 的"可正式跑长训练"成立，才有 `0.3.0` 那晚的连续训练。

### Added（无人值守流水线 + 可视化，2026-11-13）
- **训练看板** `scripts/plot_training.py`：解析训练器 stdout（每 50 步一行 + EVAL/STYLE_GRAD 行）→ `out/reports/dashboard/index.html`（总损失、损失分量、DTW/dur_mae/UTMOS 曲线、逐音色 style 梯度），`--watch 300` 每 5 分钟自动刷新，已挂后台（pid 常驻）
- **G4 的端侧 G2P 一致性门** `scripts/g2p_consistency.py`：训练期 `KPipeline.g2p` vs 部署期 `ParadeeZhEn.phonemize` 逐字符比对 + OOV 断言 + 落盘形态交叉验证。**实测 PASS**：zh 113/113、en 110/110、cs 109/109 全部逐字符相同、OOV=0，且 `stored ps == A == B`（1000 行落盘行）；脚本自带注入漂移自检（去掉重音符号 → 立即 FAIL），证明门不是空转
- `scripts/paradee_zh.py` 加 `phonemize_only()`（不建 InferenceSession 的纯 G2P 构造，供上面的门使用）
- `scripts/run_g1_then_m4.sh` / `run_m4_vhead.sh`：看门狗链，M3 结束 → G1 报告 → M4 两阶段 → G2 报告；M4 前置检查空闲内存 ≥14 GB

### Added（验收工具的自检，2026-11-13）
- `tone_check.py --self-test`：正控制（教师 vs 教师 → 方向一致率 1.000）+ 负控制（教师 vs 时间反转 → 掉到 0.04），证明声调门能真的判错
- `golden_check.py`：G4 20 句回归，含空音频/电平/时长/逐音色不同音频检查。**第一版抓到自己的假绿**——k=0（空音频）时比较被跳过直接打印 PASS，已修
- `merge_teacher_shards.py`：幂等 + 清理遗留 `.partial`（fake 2-part 目录实测）
- `eval_report.py`：G1/G2 判定补 trainer 侧证据（`dur_mae_ms ≤15`、每行 style 梯度 >0 且不等），两个看门狗已接 `--train-log`

### Added（换教师可行性，2026-11-13）
- `reference/research/teacher-swap-analysis.md`：为什么"换教师"不是换 repo_id（学生要回归 5 个中间量，
  其中 N 与 `t_en` **无法从音频反推**）、候选分类矩阵（HF 实查）、Qwen3-TTS 专项判定、三条路与成本、
  决策流程
- `scripts/check_teacher.py`：教师兼容性体检（给 repo 就打印 5 个接口的检查结果 + 判定），下载前先跑
- 结论：**Paradee 路线内没有可换的更好中文教师**（hexgrad 只有 2 个 Kokoro，中文仅 v1.1-zh；
  HF 上没有中文 StyleTTS2）；Qwen3-TTS-0.6B-4bit 不能当教师，但可做"质量上界参照"（已下载到 `hf/qwen3tts/`）
- AGENTS §8 重写为 **compact 交接页**：在跑进程、恢复后前三件事、现象→动作对照表、时间线、待决策、目录速查

### Changed（2026-11-13 17:35 用户决策：换中文音色）
- **D3 中文音色 `zf_001` → `zf_002`**。依据：16 音色 × 10 句"难料"（数字/长句）+ 6 音色 × 20 句平滑料，
  `zf_002` 在难料/平滑两套上调 UTMOS 分别为 3.552/4.119（原 `zf_001` 3.065/3.695，**+0.49/+0.42**），
  且 CER 最低 2.26%、静音 padding 最短 0.98 s、jitter 最低 0.054。前四名（zf_078/023/059/002）自然度
  统计不可分（±0.02），按次要指标裁决。证据 `out/voice_screen/`、`out/voice_screen_smooth/`
- 已按新音色重启 M2 的 zh+cs 两桶（en 桶与音色无关，当时已完成的 **12 片**保留；en 最终 **17 片 / 8022 行**）：`scripts/run_m2_voice.sh zf_002`
- `make_configs.py --zh-voice`、`make_eval_set.py`/两个看门狗改为**从 config 自动推导音色**，换音色不再需要改脚本
- Qwen3-TTS：用户决定**暂不使用**（模型 1.69 GB 已在 `hf/qwen3tts/` 备用，结论见 teacher-swap-analysis）

### Fixed（换音色暴露的 4 处"静默通过"，2026-11-13 18:10）
> 换音色是一次契约压力测试。让 subagent 只读全仓穷举硬编码音色/行号后，发现 4 处**不报错但结论错**：
> 详见 [reference/research/silent-pass-audit.md](reference/research/silent-pass-audit.md)（含失败模式表 + 复现命令）。
- `make_eval_set.py`：`cs` 桶取教师 style pack 时回落 `ref_voice["en"]` → **G1 的混读句全部用英文教师音色渲染**。
  改按 `voices.bucket_lang(b)`（cs→zh）
- `eval_report.py`：子进程返回码被丢弃 + 空 verdict 使 `all_ok=None` → **G3 可以不测声调仍打印 PASS**。
  现在失败记 `errors`、缺指标显式 `ok=False`、有 errors 则 `all_ok=False`（行为已验证：全指标 skip 时输出 `tone_zh … FAIL`）
- `g2p_consistency.py`：磁盘缺 shard 时打印 `skipped` 却不改 `all_pass` → **G4 缺唯一落盘证据仍 exit 0**；顺带把写死的
  `zf_001` 改成逻辑标签 `zh`（否则换音色后该门直接因未知音色崩）
- `export_paradee_zh_en.py`：`--voices` 默认是 v1.3 的 4 音色，docstring 声称的"asserted against the config"**并不存在**；
  现默认取 config，并在**加载模型之前**断言导出顺序 == `config['voices']`（错序导出会静默交换语种，ONNX 图里没有名字可查）
- MED 一并修：`corpus_gate.py` 只校验行号不校验**音色名**（现按 config 推导并断言名↔行一致）、
  `tone_check.py` 未映射桶**静默回落 row 0**（现报错）、`make_eval_set.py` 用 `v=="af_heart"` 当语言判别器（改用 `config['languages']`）

### Added（`--init-from` 的自述，2026-11-13 20:00）
- `train_vhead.py` 在 `--init-from` 时打印**它到底带了什么、重置了什么**：只读 `ck["model"]`，优化器/
  判别器/step 全部从零开始。原来的日志只有两行，把"继续对抗训练"悄悄变成"重新开始对抗训练"是看不见的
- 实测 M4 stage-2 的真实配置（`--gan --mel-weight 3 --init-from <stage1 风格 ckpt>`）：GAN 损失
  （adv/fm/d）正常下降，ckpt 键 `['D','model','opt','optD','step','style_used','style_win','voices']`
  → **可续跑**（M1 的修复生效）

### Fixed（预防 M4 踩同一个坑，2026-11-14 01:25）
- `train_vhead.py` 的 `evaluate()` 前后也加 `empty_cache()`（M4 的评测同样要渲染整句音频）
- `run_m4_vhead.sh` 显式 `export PYTORCH_MPS_HIGH_WATERMARK_RATIO=2.0`（与 M3 一致）：本机
  `other allocations`≈37 GiB，默认 1.7× 只剩 ~5.4 GiB，任何渲染音频的步骤都会撞墙
- 这两条是**在 M4 开跑前**加的，不是等它崩了再修（M3 已经因为同样的原因死过两次，代价是 1 小时）

### Fixed（评测期的 MPS 尖峰，2026-11-13 23:30）
- 训练步张量很小，但**训练中的评测**要用冻结的教师解码器（Kokoro iSTFTNet）渲染整句，峰值 ≈5.4 GiB；
  而 1.7× 上限在 `other allocations≈37 GiB` 时只剩 ~5.4 GiB → **两次死在第一次评测（step 2000）**。
  修法：`evaluate()` 前后各 `empty_cache()`，并把水位上限 1.7→**2.0**（护栏抬高，用量不变）
- 这次死亡顺带验证了 `watch_m3.sh`：60 s 内自动从 step 2000 续跑，且 `style_used=[2000,2000]`
  正确恢复（M8 的 ckpt 持久化在生产里生效）——"被杀→自动续跑"已是**已验证路径**

### Fixed（MPS 内存：撤销 watermark=0.0，改定期 flush，2026-11-13 22:00）
- **撤销** `PYTORCH_MPS_HIGH_WATERMARK_RATIO=0.0`：它是应急手段不是修复。实测显示解除上限后
  PyTorch 缓存分配器无约束增长（进程 RSS 仅 1 GB，但系统压缩 13.5 GB、swap 60 GB、free 0.1 GB），
  最终被 OS SIGKILL。查询证实干净进程里 `driver_allocated_memory()=0`、默认 1.7x 上限就有 42.43 GiB，
  之前那条 `other allocations 38 GiB` 是**系统级压力**的症状
- `train_text.py` / `train_vhead.py`：每 100 步 `torch.mps.empty_cache()` —— 压制缓存放大的关键
- 效果：step 2.06 s/步、swap 85 GB → 约 10 GB 且增长显著变缓
- 复盘见 [silent-pass-audit §10](reference/research/silent-pass-audit.md)

### Fixed（M3 连续两次 MPS OOM，2026-11-13 20:57）
- `run_m2_m3_chain.sh` 在 M3 前 `export PYTORCH_MPS_HIGH_WATERMARK_RATIO=0.0`。两次 OOM 的原文是
  `MPS allocated 4.19 GiB, other allocations 38.24 GiB, max allowed 42.43 GiB` —— 预算被"系统级统一
  内存占用"吃光，与机器真实空闲（18.3 GB）无关，所以无论 bs 调多小都可能随时撞线。解除软上限后
  第三次起跑顺利越过 step 250（此前两次都死在 ~130）
- 同时清掉 20:17 被误启动的 M4 留下的 `checkpoints/vh_zh_en`（step 500/1000）：留着会让真正的 M4
  走 resume 而不是热启动，绕开 AGENTS #6 的已验证路径
- 复盘见 [silent-pass-audit §9](reference/research/silent-pass-audit.md)（含"杀进程 ≠ 内存立刻回来"）

### Fixed（恢复路径与外观，2026-11-13 19:50）
- `train_text.py` / `train_vhead.py`：**续跑时 style 梯度证据丢失**。`style_used`/`style_win` 不进 ckpt，
  续跑后 `--assert-style-grads` 只覆盖续跑那一小段 → 可能**误 FAIL 一个正确的模型**，也可能只用 20 步
  就"证明"三桶都学到了。现写入 ckpt 并在 resume 时恢复（实测：`[12,0]` 继承后累加到 `[20,0]`；
  vhead 同理 `[2,2]` → `[4,4]`）
- `train_vhead.py`：NaN 中止时写的 ckpt **缺判别器状态**，导致 `--gan` 运行"重跑同一命令"报
  resume/gan mismatch（文档化的恢复手段失效）。现在中止存档与周期存档键一致
- `plot_training.py`：解析/绘图异常只 print 到 stdout，页面停在最后一版 → **"看板不动"与"训练卡住"
  无法区分**。现在把异常写进 `index.html`（红字 + traceback）并落 `DASHBOARD_ERROR` 标记文件
- `corpus_gate.py`：`total_audio` 初始化后从未累加，TOTAL 行打印空的 audio 字段（现为真实时长）

### Fixed（第二轮对抗审查的 5 个 HIGH，2026-11-13 19:20）
> 第二轮让 subagent 专门审"今晚真会跑"的训练与门禁代码；形状仍是"不报错但结论错"，但更隐蔽
> （都在恢复路径或汇总结论上）。完整表见 [silent-pass-audit §7](reference/research/silent-pass-audit.md)。
- **G1 不再为半训练模型出报告**：只检查 `last.pt` 存在是不够的——M3 每 500 步存盘，step 7999 被杀则
  `last.pt` 是 7500。现在读 `ck["step"]` 并必须等于 `M3_STEPS`（8000），否则 `G1: NOT MEASURED`
  且**不发布结论**（M4 照跑，它的半边与文本端无关）
- **G2 终于能被自己的指标判失败**：`utmos_en_min=4.2` 之前定义了却从未被引用
- **G1 的 dur_mae 缺失不再静默通过**（覆盖"日志不存在"与"字段缺"两种）
- **G2 的三条命令取返回码**，失败即 ABORT 并拒绝打印 `M4 + G2 done`
- **看门狗不再恒 exit 0**：只有 G1 与 M4 都成功才 `exit 0`
- 语料门：语速越界与非正常桶缺失都改判失败；`merge` 断点续跑不再覆盖已归并分片；
  `make_eval_set` 时长加 32 帧上限（防 DTW OOM）、教师 wav 改为每次重写（换音色后参照不再变旧）；
  看板损失分量面板改取最新两个 run、`s/step` 解析修好（原来恒为 null，看不到 ETA）

### Fixed（夜间链路预检，2026-11-13 18:15）
- `make_eval_set.py`：`--data-glob` 匹配不到任何行时会**写出一份 0 句的空评测集并 exit 0**（G1 日志照样说
  "eval set ok"，然后所有指标变 None）——与 G4/tone 同一类静默通过。现在直接 `SystemExit` 并提示"语料还在
  `teacher_raw` 就先归并，或显式传 glob"；某桶缺行只 WARN。已实测：默认 glob 无合并语料 → exit 1
- `run_m4_vhead.sh` 的内存门：原来**第一次读数**不足 14 GB 就 `exit 1`，一次瞬时抖动（M3 刚退出、页缓存未回收）
  就能把整晚 3.3 h 的 M4 白扔。改为最多重试 10 次 × 60 s，失败时打印**占用最大的进程**（实测能点名 4 个合成进程
  各 2.0–2.5 GB），阈值/次数/间隔可用 `NEED_GB`/`MEM_TRIES`/`MEM_WAIT` 覆盖；abort 路径已实测（`NEED_GB=999` → exit 1）
- 预检补测：`tone_check.py` 现在会**真的门禁 G1/G3**（修法 #2 之后不再是"失败就消失"），已用
  `checkpoints/hotstart_pair` + 真实 zh 分片跑通，且 `summary` 的 5 个键与 `eval_report` markdown 的索引完全对齐
  （缺键会 KeyError 让报告崩）；M4 的 12 个命令行开关逐一在 `train_vhead.py` 里验存在

### Added（P3 判定器，2026-11-13 18:45）
- **`scripts/seg_ab.py`**（909 行）：回答 P3「推理期是否启用分词合并」。同一批句子跑两臂（A=音素原样，
  B=`zh_seg.merge_single_syllable_runs()`），输出 `dip_frac`/`smoothness`/`f0_jump_sep_st`/总时长/
  方向一致性/CER 六类门，按**预注册阈值**给 `DECISION: ENABLE / DISABLE / INCONCLUSIVE`，
  并出 `montage_A/B` + `montage_pairs.wav` 供人耳（用户不能常听，所以把"听"这一步也做成一条 wav）
- 设计要点：**"测不到"不等于"通过"**（`UNKNOWN`/`INVALID` 与 `PASS` 严格区分，`--skip-asr` 时结论上限
  `INCONCLUSIVE`）；合并必须只删 `/` 分隔符，动到任何音素立即 `MergeCorruption`；样本无分隔符时判
  `INVALID` 而不是给一个自信的 DISABLE
- 阈值依据：0.5 pp CER = 工具噪声地板（16 音色同音频 2.26–2.68%）；10%/5% 高于 G.1b 已测的 −6.8% 凹陷
  改善，所以不会因噪声翻转；3% 时长是"分隔符变真停顿"的护栏（G.1b 实测 +0.5%）
- 验收：`--self-test` 17 项全 PASS（含 4 个负控制：改音素/丢符号/重复音节/截断都被抓；无声 tone 无凹陷；
  F0 跳到 175¢ 能被检出），`--help`/`--self-test` 均**不加载** torch/onnxruntime/kokoro/misaki
  （实测 `sys.modules` 为空）；`--self-test` 自己暴露并修掉 2 个逻辑 bug（平滑度标量让 5% 门不可达、
  空分隔符样本给出自信的 DISABLE）。**模型相关路径未执行**（等 M5 有学生权重再跑）

### Added（音色口径单一化，2026-11-13 18:10）
- **`scripts/voices.py`**：音色 / 风格行 / 教师仓库 / 语料目录的**唯一口径**（torch-free），
  `voice_spec()` / `teacher_refs()` / `bucket_glob()` / `bucket_lang()`；`--selftest` 用"假想换音色 zf_078"重写临时 config，
  验证 6 项派生值全部跟随（实测 PASS）
- 把 16 个脚本/驱动的音色默认值改为从 `data/config_zh.json` 推导（`train_text` 的 `--voices` **与 `--eval-ref-voice`**、
  `train_vhead`、`gen_teacher_multi` 的 BUCKETS、`g2p_consistency`、`listen_pack`、`save_hotstart_pair`、`tone_check`、
  `make_eval_set`、`eval_report`、`corpus_gate`、`export`、`hotstart.REPO_FOR_LANG`、4 个 `run_*.sh`、`make_configs` 的 note）。
  其中 `--eval-ref-voice` 最隐蔽：参考音色写死时 `load_voice()` 不报错，**音色差被算成学生误差**直接判错 G1 的 `dtw_le`
- `paradee_zh.py` 新增 `resolve_voice()`：部署运行时可用逻辑标签（`zh`/`cs`/`en`）而非教师音色名，未知名字仍抛错（不回落 row 0）；
  `golden_zh_en.json` 的 `voice` 字段改为逻辑标签，**换音色不再作废 G4 夹具**
- 两个看门狗在改脚本后**重启**（bash 惰性读脚本，原地改写正在运行的 .sh 不安全）

### Planned
- M2：24k 句语料合成 + 归并 + G0b
- M3/M4：文本端与 vhead 训练
- G4 的 RTF 空载重测（当前 28–29× 是在 4 个合成进程满载时测的，不能作数）

### Added（M1.4 / M1.5，2026-11-13）
- `export_paradee_zh_en.py` — 上游导出器的分叉：`durations` 作为**真正的第二输出**（上游靠内部节点名 `/Clip_output_0`，实测我们的图里没有该节点，属隐性契约），并加 `sum(durations)*600 == S` 自检。
- `paradee_zh.py` — 纯 onnxruntime + misaki 的中英运行时：中文 `ZHG2P(1.1)` + `en_callable`、推理期 OOV 断言、中文标点切句、按音素边界切块、词级时间戳（中文按字符近似）。
- `save_hotstart_pair.py` — 用热启动两半造 2 音色 checkpoint 对，把导出/量化链路的验证提前到训练之前。
- `spk_sim.py`（CAM++，始终报自相似基线）、`whisper_cs.py`（Whisper 转写 + 英文词召回，含 t2s）、`tone_check.py`（F0 轮廓斜率方向一致率 + 轮廓相关）、`corpus_gate.py`（G0b 一把过）。
- 语料升级：`cs` 桶重建为**密度分层** 1400 单术语 / 1400 双 / 1200 三（旧版每条仅 1 个英文术语，不可能通过 G3 的多术语句验收）；gate 从"拉丁字符占比 5–35%"改为**音素级英文占比 ≤40%**（原口径与多术语互斥，计划自己的示例句按字符算 48.6%）。

### Fixed（M1 实测修正）
1. `/Clip_output_0` 隐性契约 → 改为显式 `durations` 输出。
2. Whisper large-v3 对普通话常输出**繁体**，不 `t2s` 会凭空加 44% CER。
3. "英文词召回=1.0" 这条 G3 门**教师自己都做不到**（8 句 cs 教师基线 0.75，两个漏词都是句尾单术语）→ 改为相对门。
4. 字/秒门用「汉字数/整文件」会把所有数字日期句判成抢拍（8/300 误报）→ 改为 `hanzi(cn2an(text))` + 正文计时。
5. `torchaudio.functional.detect_pitch_frequency` 在 2.11 不可用（已记）→ 音色 A/B 用自写自相关；`tone_check` 直接用教师 F0，不复用该函数。
6. 热启动 2 音色 checkpoint 在 `--init-from` 路径上会因 style 尺寸崩溃（上游 `load_ckpt` 只扩不缩）→ `hotstart.style_table_for` 先重建再走 loader。

---

## [0.1.0] - 2026-11-13

### Added（M0 收口 + M1 的 1.1–1.3；`scripts/` 共 11 个脚本 + 1 个驱动 shell）
- `make_configs.py` — 从两份教师 config 生成 `data/config_zh.json`（171 符号/178 槽/2 音色）、`config_en.json`、`vocab_map.json`（105 共享 id + pad_id）。
- `prepare_corpus.py`（1835 行）— zh 12k（中文维基 → opencc t2s → 标点切句 → 6–45 汉字 → 精确+3-gram MinHash 去重 → 多音字/数字/儿化专项抽样 → G2P OOV 门）、en 8k、cs 4k（800 条手写模板 ×3 + 程序化组合，8 类场景；四条硬 gate）。
- `gen_teacher_multi.py` — 取代上游写死 mps/lang/voice 的 `gen_teacher.py`：多教师/多音色/混读（`en_callable`）/OOV 硬断言/按音素切句（≤250，硬上限 510）/官方 `speed_callable`/断点续跑 + `.meta.json` 指纹校验/不落 `d` 张量/`--offset --limit` 支持并行分片。
- `merge_teacher_shards.py` — 把并行进程的局部 shard 归并成 `data/teacher/<bucket>_<voice>/` 的全局连续编号。
- `hotstart.py` — 热启动加载器：**105 符号行 + pad 行 0** 的行级嵌入拷贝、style 表 8→2 行（row0=af_heart，row1=row0+0.02 固定种子抖动破对称）、strict load 断言；`parse_voices`/`bucket_voice_map` 供训练脚本做归属硬校验。
- `train_text.py` / `train_vhead.py` — 上游训练循环改造：`--voices` + voice 张量全链路贯通（collate→losses→model→evaluate 两处 free-running）、多桶语料 glob（每桶 shard_0000 前 N 行作 held-out）、`--init-hot`、按桶选教师 ref、`--probe-voices`（扰动 style row k 只动该 voice 输出）、`--assert-style-grads`；修掉上游 `--shards 8` / `--mel-weight 45` 两个默认坑，并把 `--init-from` 在 n_voices>1 时的 style 尺寸崩溃修好。
- `voice_ab.py` / `asr_zh_cer.py` / `utmos_score.py` — 音色 A/B 与评测三件套（自写 numpy 自相关基频跟踪，含倍频抑制；字符级 CER + `cn2an` 参考归一化；UTMOS ONNX）。
- `listen_pack.py` — 试听包生成（教师抽样 / student-teacher 对 / 同文本切换音色三种模式 + montage）。
- `run_m2_corpus.sh` — 4 进程 × 2 线程的 M2 驱动（按**音频时长**而非句数均衡四路）。

### 验证（M0 收口，全部可复现；详见 `reference/research/m0-baseline.md`）
- **音色 A/B**（6 音色 × 20 句，CER + UTMOS + F0）：`zf_001` CER 0.77%/UTMOS 3.694、`zf_002` 1.17%/4.106、`zf_003` 1.44%/4.016、`zf_017` 0.38%/3.046、`zf_021` 0.00%/3.357、`zm_010` 1.44%/3.646 → **定稿 `zf_001`**（模型卡官方展示音色；6 候选 CER 全 ≤1.5%，该轴无区分度；`zf_002`/`zf_021` 记为备选）。
- **句源**：zh 12000 / en 8000 / cs 4000，去重后 0 重复；独立抽检 300+300+300 句 **OOV=0**；cs 英文占比 0.100–0.333、英文词位置 句首 704 / 句中 2477 / 句尾 819。
- **合成器**：560 行冒烟（zh 300 / en 200 / cs 60），`oov=0`、`skipped=0`；字段契约 560/560 通过（`t_en` 恒 `(512,T)`、`audio==600*F` 恒成立、voice 行 en→0/zh→1/cs→1）。
- **并行度实测**：1 进程 4.4×、3 进程 8.4×聚合、**4 进程×2 线程 11.0×**、8 进程 8.3× → M2 用 4×2。24k 句 = **42.4 h 音频**、**≈9.9 GB**，预计 3.7 h。
- **热启动**：strict load `text_side` 202/202 + `decoder` 139/139；嵌入拷贝 **106 行**（105 符号 + pad 行）、72 行保持随机；style 8→2 行抖动量 0.0712 / 0.0555。
- **200 步冒烟训练**（470 train / 90 held-out）：loss 1.237→0.97–1.23，`STYLE_GRAD row0 0.279 / row1 0.426 distinct`；扰动探针 `perturb_row0_moves [143.3, 0.0]` / `perturb_row1_moves [0.0, 144.4]`；1.45–1.75 s/步。
- **G0 通过**（唯一未闭合：人耳抽检，音频在 `out/listen/m0/`）。

### Fixed（本轮实测推翻/修正的既有结论）
1. **热启动的解码器完全不会说中文**：热启动两半 + 中文音素，CER 1.10–1.24（>100%，ASR 听到"英语腔"）。→ 风险"风2 中文特征域偏移"从"中"升级为"确认严重"，**M4 必须真训 head**，不能靠微调。
2. **教师音频带固定 0.30 s 头 + 0.76 s 尾静音**，且 `len(audio)==600*F` 严格成立 → 是时长模型行为而非 iSTFT 伪影；语料"字/秒"门必须按正文算（整文件 3.07–3.49 会误判，正文 3.80–4.51 才对）。
3. **CER 参考必须过 `cn2an(an2cn)`**：G2P 先把 "2024" 读成"二零二四"，用原始数字当参考会给**所有**音色凭空加 14.3% CER。
4. **`text_encoder.embedding` 的 pad 行 0 是学出来的非零向量**（v1.3 里 norm 12.4，且该嵌入没有 `padding_idx`），必须一起热启动；`bert.embeddings` 的 row0 则恒为 0（拷贝是空操作）。原计划"只拷 105 行"会丢掉真实参数。
5. **`detect_pitch_frequency` 在 torchaudio 2.11 对任意长度都崩**（内部 `unfold` 尺寸断言）→ 改自写 numpy 自相关，并加倍频抑制（否则低男声假抖动 12 半音）。
6. 教师吞吐 6.15–7.64×（含 G2P）远好于方案记录的 2.74×（那次含冷启动）→ M2 预算按 11× 聚合重算。

### Known limitations
- M0 的"voice 切换有可听差异"门在热启动权重下不可达（两行 style 只差 0.02），已改用扰动探针；真正的音色分离要等 M3/M4。
- 人耳抽检（G0 的最后一项）尚未做，音频已备好：`out/listen/m0/montage.wav`、`out/voice_ab/montage_same_sentence.wav`。
- vhead 训练若 `--shards 999` 全量载入，24k 句的音频张量约 7–8 GB 常驻，32 GB 机器可跑但需要盯着；必要时改为惰性分片加载。

---

## [0.0.1] - 2026-11-13

### Added
- **方案主文档** `reference/paradee_zh_en_feasibility_v2.md`（575+ 行）：结论、本机实测、教师/词表、路线对比、代码改造清单、数据方案、训练计划、评测方案、导出部署、风险矩阵、预算、勘误、48h 行动清单。
- **四份证据报告** `reference/research/`：
  - `repo-audit.md` — 上游 `paradee@v1.3` 代码级审计（387 行，含全部命令与缺口）
  - `kokoro-zh.md` — 中文教师内核（171 行词表全表、G2P 实测、style 表语义，850 行）
  - `unsloth.md` — Unsloth 适用性取证（394 行）
  - `data-eval.md` — 中文语料来源与评测栈（424 行）
- **项目元文档**：`README.md`、`ROADMAP.md`、`AGENTS.md`、`CHANGELOG.md`、`.gitignore`；git 仓库初始化。
- **可复现实测脚本** `.tmp/bench/`：`mps_bench.py`、`mps_ops.py`、`bench_paradee.py`、`teacher_bench3.py`、`pipe.py`、`hotstart.py`、`vocab_overlap.py`。

### 验证（本机实测，M1 Pro / 32 GB）
- 训练环境 `uv sync` 成功：torch 2.14.0 / torchaudio 2.11.0 / kokoro 0.9.4 / misaki 0.9.4。
- **词表交集**：v1.0(114) vs v1.1-zh(171) → 同符号同 id **105**、同符号异 id **0**、v1.0 专属 9（被复用为注音/声调）、新增 66；3000 句英文 G2P 仅 58 符号，对中文词表 **OOV=0**（0/337,257）。
- **热启动 shape 校验**：`text_side.pt` 201/202 key 一致（仅 `style` 8→2）、`decoder.pt` 139/139 一致（仅 `style` 8→2）。
- **MPS 实测**：fp32 matmul 3.41 TFLOPS；`TextStudent(s+mlp)` 760 ms/step、`StudentDecoder(A)` 986 ms/step、`VDecoder(v2)` 222 ms/step（bs/段长同上游默认）。
- **教师吞吐**：CPU 2.7×（含 G2P 短句）～7.5×（长句纯合成）实时；MPS 反而更慢（4.5×）。
- **中文 G2P**：纯中文/数字日期 OOV=0；无 `en_callable` 时混读英文变 `❓` 并被静默丢弃（已确认为硬约束 #2/#4 的依据）。
- **评测栈**：Paraformer-zh int8 逐句 CER 0.00% / RTF 0.016；整段解码 CER 20.5% vs 逐句 3.2%；UTMOS(ONNX) 0.23–0.34 s/条；CAM++ 同人 0.91–0.93 / 跨人 0.325；whisper-small 原始 CER 33.3% → 归一化 7.05%。

### Changed（相对旧方案的关键决策）
- 路线：从"论文从零复刻"改为 **R2 热启动 v1.3** 为 主线（R1 仅作对照）。理由：架构/key 完全对齐，省解码器 ~16 h；v1.3 本身就是这么迭代的。
- 教师：改为 **双教师**（zh `v1.1-zh/zf_001` + en `v1.0/af_heart`）。
- 词表：放弃"两词表并集重映射"，改为**单一 v1.1-zh 词表**（105 符号 id 逐位相同的结果）。
- 语料：放弃"GPU 合成 + CPU 重渲染"两遍流程，改为 **CPU 一遍合成**。
- 语言范围：**只做中英 2 音色**，暂不保留 v1.3 的 hi/fr/es（体积不变，但需复训语料才不退化）。

### Fixed（旧方案勘误，详见方案 §14）
1. 硬件按 M4 Pro 24 GB → 实机 M1 Pro 32 GB，单步耗时重估。
2. "官方权重不能换词表复用" → 实测 105 个符号 id 相同，热启动仅需 20 行代码。
3. "加语言不加参数即可" → 对 v1.3 成立，对中文不成立（要换教师）。
4. "换 v1.1 head" → 需补充"vhead 从零训练未验证"，必须热启动。
5. 语料合成流程 → CPU 一遍即可（MPS 更慢）。
6. 依赖清单缺 `misaki[zh]`、`spacy en_core_web_sm`。
7. 未提及 `KPipeline` 按 400 字符切块导致 >510 音素静默截断。
8. UTMOS 中文只作相对参考 → 补充交叉验证手段（LFM3-Audio / SenseVoice）。
9. 未评估 Unsloth → 已取证：不适用。

### Known limitations
- `mlx-whisper large-v3` 在本机的 RTF 尚未实测（权重 3.08 GB 下载中止，代码与 API 坑已记录于 `data-eval.md` §B.1）。
- v1.1-zh 的 103 个音色**没有官方评级**，中文质量上限需靠 M0 的音色 A/B 确认。
- 热启动存在"中文特征域偏移"风险（v1.3 解码器基于 v1.0 特征训练），缓解与回退见方案 §12 风2。

---
