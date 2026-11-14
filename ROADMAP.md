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
| **G4** | 交付产物（`verify_artifact.sh`） | 8.46 MB；G4 金句 PASS；G2P 一致性 PASS（n=100）；金句 CER **4.53%**（6 zh + 2 cs）；UTMOS 已打分；RTF 1T **33.2×** / 2T **53.2×** | ✅ **6/6 PASS**（空载 `out/reports/rtf.json`：1T 35.7× / 2T 53.4× / 4T 73.5×） |

> **口径警告（引用前必读）**：
> ① 声调有三套数（legacy 8.60% / 新窗口 9.09% / decisive 1.36%）**必须一起报** → [measurement-caveats §1](reference/research/measurement-caveats.md)。
> ② `f0_rmse_hz` 旧值（51 那一串）= 现在的 `f0_rmse_hz_free`；教师轴真值 **14.25 Hz** → 同上 §2。
> ③ cs CER 有三套数：**Paraformer 逐句均值 10.06%**（报告 `cer_mean`，教师 12.71%）、**Paraformer 字级语料 9.91%**（`cs_cer_split` 的 `corpus` 口径，教师 12.64%，混读归因用它）、**Whisper 混读通道 5.41%**（G3 门口径，教师 7.04%）——**三套都真实，仪器/口径不同，引用时必须写明**。
> ④ DTW 绝对值只在本仓库这套栈内可比（mel clamp 改一个量级可让 TT 0.308→0.940）→ 同上 §3。

## 5. 当前进度（2026-11-14 20:30）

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

### 6.1 打开读音修订的 trade-off（决定第 4 项时要权衡的只有这三条）

| 维度 | 影响 | 量级 |
|---|---|---|
| **体积** | **零**（ONNX 文件不变，8.46 MB；只是文本侧多两张 pypinyin 表补丁） | 0 B |
| **性能** | **零到可忽略**（G2P 是 CPU 字典查表，每次合成多几次查表；整条合成 RTF 由解码器主导） | <1 ms/句 |
| **质量（收益）** | 受影响子集 CER **−1.20 pp**（p=0.0034），语料 14.7% 的句子受益；控制组无变化。**折算到全语料只有 0.15–0.17 pp**（[reading-prize](reference/research/reading-prize.md)） | 见 A/B |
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
