# pipeline-deck — 项目讲解页（单文件 · 离线 · 零外链）

给**没有语音背景**的读者用的项目讲解 + 可交互训练看板。内容是 2026-11-16 14:20 的夜链快照（**v1.1 已交付**、v1.0 原样保留；当晚 E2/P2/谐波轴/F0 四个判决；**v1.2 路线图已定**，且 **A 线（声调）已定案**：推理期后处理 NO-GO → 语料侧修复）。整页是**一个 HTML 文件**：
CSS / JS / SVG 全内联，训练曲线数据也内联在页面里，**不需要服务器、不需要联网**。

```bash
open reference/pipeline-deck/index.html     # macOS；或直接拖进浏览器
```

## 本轮变更（2026-11-16 14:20 · v1.2 A 线定案）

**§26 的 A 卡重写为三个判决 + 两张补充卡**：**A1 推理期 F0 后处理 = NO-GO（关线）** —— 9 个臂（α 0.25/0.5/0.75/1.0、register 200/400、onset、**oracle 无上限替换**）全落在 `tone3_judged_T4_rate_next_non3` **0.194–0.201**（base **0.1959**）；**oracle 只把 125 个变 124 个**，还把 3+3 从 **7.6% 打到 30.3%**；"只要求低位"口径 base 15.5% → reg400 12.7% → **oracle 11.4%**（仍 >10%）⇒ 不再扫参数（可导出性本身 PASS：opset 17、ORT `max|Δ|=0.0 Hz`、无新图输入）。**机制发现 D3**：被判成四声的三声起音在句内 p10–p90 的 **0.315 分位（+229¢）**，被判对的三声只有 **0.007 分位（−68¢）**，降幅几乎相同（451 vs 474¢）⇒ 判别量是**起音位置**不是形状；要判对需 ~300¢ 起音一致位移，有限幅 onset 臂只拿到 1/7（0.1959→0.1818）且破两条护栏（realized acc −1.6 pp、T4→T3 0.1633）。**仪器缺陷（比结论更值钱）**：oracle 换了整音节 **265¢**，判定器测到的"起音 Δ 中位数 = 0¢" ⇒ 切片起点偏移或只看中段 ⇒ L0 判定器必须升级**两段式（起音 register + 形状）+ 边界 ±1/±2 帧敏感性审计**，修好前"修正无效"只算半个证据。**A1′ 语料侧修复 = A 线唯一入口**（正在建语料）：改目标不改输出，窄集 **137=18.3%** / 宽集 **338=45.2%**（宽集必用，因为「感」被判 `T1_high_flat` 窄集碰不到）、改动帧 1.98%/4.76%、77% 句子至少改 1 音、|ΔF0| 均值 **314¢**；平滑性用 **blend**（帧间跳变 p99 不变、音节边界跳变逐分位完全相同、与模板距离 −40%；ramp +26% 否掉、纯替换 +8.5% 仅参照）；上界 理想 **5.58–7.62%**、叠加 σ≈110¢ 后 **9.3–10.7%**（基线 18.6–21.0%，天花板 −85%、现实 −60~65%），可听侧三声低位率 **54.0%→83.7%**、`T1_high_flat` **56→0**；成本 ≈2.4 min/16k 行（F0 增量 3.4 MB）+ 文本端 5 h（必须）+ 解码器 4.4 h（条件性）；前置三条 = 宽集 / blend / **句级重规划**。**两张补充卡**：L2 关线教训（模板来自本身有 20–26% 错误的语料 → 朝污染模板拉 = 朝平均值走；判别量在起音，后处理钉两端就钉住了判别量）与**仪器优先原则**（判决类实验先做 **oracle 上界**——先证明尺子能动）。同步：发布阶梯的"模型版"补 A1′；扉页状态条 → 「v1.1 已交付 · **v1.2 A 线定案：推理期后处理 NO-GO → 语料侧声调修复（上界 9.3–10.7%）** · D1 免费感受野实验在跑」；`§17` 新增 13:50（L2 八臂）/14:10（oracle）/14:15（A1′ 通过）/14:20（L0-v2 改造中）四节点；时间戳 → **14:20**。

## 上一轮变更（2026-11-16 13:40 · v1.2 路线图）

1. **新增 §26「v1.2 路线图：从能交付到读得对、听着顺」**（插在机会地图与术语表之间，未改动 §19–§25 编号）：四条主线按证据强度 × 成本排序 —— **A 声调实现（最高优先）**：教师自己在「非三声前」就把 **20–26%** 的三声实现成降调、学生 ≈ 教师（差 ≤1 pp）⇒ 继承而非蒸馏损失；推理期零体积 `ToneShaping(pF0, ids, pred_dur)`（图内可导出、无新输入、模板 396 浮点），判据 `tone3_judged_T4_rate` **22.6% → ≤10%** + 六条护栏（含 20 对 ABX ≥14/20）。**B 读音前端**：`G2P-tone-acc 0.9855`（414 音节，6 个错全是「为」），闭类词表 ≤300 条 + 黑名单（因为/为了），KPI 是声调级不是 CER，可选 1–3M 小模型治理开类。**C F0 目标形式**：精确曲线 corr 0.81 / 273¢，后处理十种全 NO-GO，`--f0-loss cents` 探针 0.7 h，判据 Δcorr ≥+0.10 且 ΔRMSE ≤−100¢（三桶全中）。**D 免费容量形状**：`--head-dilation 1,2,4`（核恒 7 ⇒ 参数与 FLOPs 完全不变，感受野 0.35 s→0.65 s，已实现+冒烟），1.5k 步 GAN + 300 句配对（Δzh ≥+0.030 且 CI>0 = WIN）；`head.out` 路由专家 +0.221 MB、ΔFLOPs=0。
2. **新增「发布阶梯」表（两档别混）**：**v1.1.1 运行时/数据版**（权重不变：前端词表 + 图内声调修正，重导出一次，判据 PASS 即发）/ **v1.2 模型版**（仅当训练侧改动 WIN：D1 dilation / C2 F0 目标重训 / A2 tone 条件化，≈10–12 h）；两档都用 `freeze_baseline.py --freeze --version v1.x` 新建基准、**不覆盖前版**。
3. **`§15` 新增「明确不做」四条 + 依据**：放宽体积/RTF 门去扩容（容量不是约束：R1 同宽度换教师特征 DTW 1.0748→0.8670；体积门只剩 +6.4%；+31% FLOPs 只值 +0.01 UTMOS）、**int4**（ORT 只有 `MatMulNBits`、本机 `onnx_ir` 导入失败、4-bit 先验 −0.1~−0.3）、**用 CER 判读音**（看不见声调，R8 因此被误关）、**用 UTMOS 单独当主音色门**（v1.1 zh −0.132 而人耳偏 v1.1）。
4. **同步**：`§26` 两张小卡「L0 尺子（已交付）」（纯 CPU 全链 <5 s；模板 396 浮点/8.3 KB（5211 音节自校准）；`G2P-tone-acc 0.9855`、`realized-tone-acc` 学生 0.562 ≈ 教师 0.555；「感」三方一致判为 `T1_high_flat` = 符号对、教师继承）与「capacity 调研结论」（不投容量，卡的是体积门不是 RTF）；`§18`「感」卡补三方判定并指向 §26-A；扉页状态条 → 「v1.1 已交付 … · v1.2 路线图已定（A/B/C/D）· 后台在跑 L2 原型与 L1 词表」；`§17` 新增 13:35–13:40 v1.2 计划落地节点；全页时间戳 → **13:40**；章节数 28 → 29（§26 插入，术语表→27、结尾→28）。

## 更早一轮（2026-11-16 13:05 · v1.1 交付 + 读音/声调新线）

1. **v1.1 已交付**（覆盖上一轮的 HOLD）：`models/paradee_zh_en_v1.1/paradee_int8.onnx` = **8,462,409 B（8.46 MB）**，基准 **`baseline/v1.1_manifest.json`**（`--verify` PASS，8 文件哈希一致），**v1.0 原样保留**。交付依据 = **预注册 R5 人耳终判**：用户判定「中文与中英混读 v1.1（zf_023）更清晰自然、更优；英文两版几乎听不出区别」。客观面：DTW **1.0198**、CER zh **8.67%** / en 14.17% / cs **7.60%**、CAM++ **0.9493**、声调 decisive **1.19%**、混读召回 **0.8542**、**RTF 空载 1T 34.6× / 2T 52.5×**（门 25/40）、G4 34 句 PASS、G2P PASS。**已知 trade-off**：UTMOS zh **3.7178→3.5860（−0.1318，CI [−0.161,−0.103]）**、cs −0.0509、en +0.0114 —— **UTMOS 从此降为诊断读数，不再单独当主音色质量门**；机制侧 57 项声学量 BLAMED=none、CV ridge R²=−0.26、4–8 kHz 剂量实验最多解释 1/4–1/3、保真度 1:1 跟随教师、UTMOS 前端 16 kHz 听不见 8–11 kHz。
2. **看板阶段条**改为 6 段：① 语料 ✅ ② 文本端 ✅ ③ stage1 ✅ ④ GAN ✅（3000/3000，11:39，dtw_l1 0.5778）⑤ G3 ✅（两项门 FAIL，v1.0 同项也 FAIL）⑥ 验收臂 **R1 PASS / R2 因 UTMOS FAIL / R3 PASS / R5 人耳 PASS → 交付**（R2 标注为"仪器单方面负分"）。
3. **新增产品级问题线「读音与声调：两类问题、两条零体积路线」**（写在 `§18` 内，未新开章节）：`zh_001`「…偶有**为**译为《圣荷西水星报》」两版都读 wei4（应 wéi）= **前端 G2P 多音字消歧**（音素串实测 `ㄨ4ㄧ4/为4`，改前端即可）；`zh_002`「**感**情表达丰富」两版都读四声（应 gǎn）= **声学实现**（G2P 的 `ㄍㄢ3` 正确，三声在非三声前应半三声 21，降成 51 就被听成四声）→ 与 F0 轮廓 GAP 同源。两条零体积路线：**A 前端**（pypinyin 用户词组词典+规则，KPI 必须用**声调/词级准确率**而非 CER）、**B 声学**（用 G2P 声调标签做推理期声调感知 F0 修正，零体积零重训，判据 `tone_check` decisive + 20 对 ABX）；并单独标出 **KPI 缺口：我们没有声调级的尺子**（CER 看不见错调，正是 R8 被误关的原因，`§15` ③ 已加复议注）。
4. 同步 `§11 交付物快照`（改为"v1.1 已交付、v1.0 原样保留"并加 v1.1 四张数字卡）、`§17` 夜链（新增 13:00 R5、13:05 交付、读音/声调发现）、扉页状态条与收尾卡。

## 更早一轮（2026-11-16 12:35 · v1.1 跑完 = 客观面 HOLD）

v1.1 全链跑完：GAN **3000/3000**（11:39，dtw_l1 0.5778）→ G3（600 句，12:11）→ 验收臂（12:13）→ **HOLD**。G3 对照：DTW 1.0748→**1.0198**、CER zh 8.83→**8.67%** / en 14.38→14.17% / cs 10.06→**7.60%（−2.46 pp）**、CAM++ 三桶 ≈不变且全过 0.90、声调 decisive 0.0136→0.012、混读 cs 3.56%/0.8542 胜过教师；但 **UTMOS 学生 zh 3.7178→3.5860（−0.1318，CI [−0.161,−0.103]，143/200 更差）**、cs −0.0509、en +0.0114（教师 zh 反而 3.9522）。验收臂 R1/R3 **PASS**、**R2 FAIL**、R4 只报不判、**R5 人耳盲测待用户**（`out/listen/ab_v10_vs_v11/`）。归因排除「教师变差 / 管线退化 / 语速电平F0」→ 是对该音色的克隆变差且弥散（71.5% 句子更差；差距 zh −0.225→−0.366、cs −0.141→−0.215）。看板扩为 6 阶段（+验收臂），并给出 A/B/C/D 四个待拍板选项（C = GAN 端点热重启 10k 谱 + 1k GAN，≈3 h，判据写死）。另记：导出链空跑通过（int8 **8,462,409 B**、G4 34 句 PASS、G2P PASS、RTF 1T 36.2×/2T 54.9×，带训练负载属下限）；`--f0-loss` "只解析不接线" 的 bug 已修（打印 `F0_OBJECTIVE` + 探针 grep 断言）。v1.0 交付物未动。

## 更早一轮（2026-11-16 10:00 · F0 终判 GAP + v1.1 验收臂）

1. **F0 轮廓线结案**：用精确 F0（`--f0-only`，600 对 ≈2 min CPU）重判 → **GAP（真缺口）**：出厂路径 corr 0.808/0.736/0.859、RMSE 273/351/235¢，chance 0.04–0.17，主源 F0 头；10 种推理期后处理**无一通过**（最好 ma3 +0.014/−3.5¢）→ **NO-GO**，只剩"改 F0 目标/掩码重训"（v1.2 量级，v1.1 不做）。`§22` 由"待查线"改为"已判 GAP"，`#dead` 补第 17 条。
2. **v1.1 进度刷新（10:00）**：GAN **≈1,000/3,000（3.5 s/步，ETA ≈11:50）**，其余三阶段保持 ✅；主链 ABORT 的手工接管卡补**离线预检结论**（PASS 11 / RISK 8 / FAIL 5，已修 5 处，含 `run_s1b_eval.sh` 把 `voices` 字符串逐字符迭代的致命 bug）。
3. **新增「v1.1 验收臂」小节**（在 `§18` 内）：`run_v11_accept.sh` + `ab_pack.py`；R1 CAM++≥0.90（锚 0.9495/n=200）/ R2 配对 UTMOS ≥−0.010 / R3 配对 CER ≤+0.30 pp 三条 HARD，R4 G3 门表只报不判（v1.0 自己 FAIL：cer_zh 8.83%>8%、tone 8.6%>3%），R5 人耳盲测（同噪声种子、0.35 s 静音、随机顺序 + key.json、每桶 6 句 + montage）为最终判据；R1+R2+R3 全过 = `DELIVER_CANDIDATE`，否则 `HOLD`，状态文件写**判决**不写 `done`。
4. 顺带修：上一轮章节重排后遗留的**页面内交叉引用**（`§12/§13/§15…` → 新编号）已对齐；`§22` 补 F0 重训旋钮说明（`--f0-loss cents` / `--f0-weight` / `--train-only f0`）。

## 更早一轮（2026-11-16 10:05 · 背景导读 + 看板改版）

1. **新增 3 张背景导读**（§01–§03）：`两个模型：82M → 8M`（架构对比图 + 差异表）、`原论文的思路与指标`（五段配方图 + 原版指标）、
   `我们改了什么`（三项改动 + 原版↔本仓库对照表）。目的：第一次打开的人先知道"这两个模型是什么、原版做到哪、我们动了什么"。
2. **训练看板重做**：从"一张图塞 14 个指标"改成**六张联动小图**（总损失/谱损失 · 对抗 · 正则 · 学习率 · 文本端分量 · EVAL），
   **每个指标一行、各自缩放**；悬停任意一张 → 所有图在同一 step 画竖线并出提示框；右侧给「首值 → 末值」；空面板会提示"该切哪个 run"；
   下方新增 **11 行指标字典**（每个指标是什么 + 怎么读）。
3. 章节因此从 24 节变为 **27 节**（扉页 + 27），导航与章节号已同步重排。

## 上一轮变更（2026-11-16 09:30）

v1.1 换音色链推进到 **阶段 4/5**：语料 ✅（G0b 三门全过）、文本端 ✅（8,000 步 / loss 0.2977 / `STYLE_GRAD` 0.0378·0.0536）、stage1 ✅（20,000 步 / mel 0.70→0.57）、**GAN 进行中（≈550/3000，ETA ≈11:40）**；同时记录两件事：**主链在 GAN 阶段 ABORT**（证据语料被训练数据 glob 命中）→ **G3 改为手工接管**（`run_g3_v11.sh`，斜纹条表示"不由链驱动"），以及 **P-F0-a 精确 F0 npz** 已接进评测集（路径 `out/eval/<set>/f0/`）；封死清单补两条（TiTL 片段级口径、training-side 加宽 head/trunk）→ 16 条。

## 怎么用

| 操作 | 说明 |
|---|---|
| 左侧导航 | 固定章节列表，点击平滑滚动；当前章节高亮 |
| 顶部细条 | 阅读进度 |
| 悬停虚线词 | 术语解释（点击跳到「术语表」对应条目） |
| 悬停图表 | 帧阶梯 / 两半流程 / 流水线 / 时间轴 / 四道门仪表 / 机会地图气泡都带 tooltip |
| 训练看板 | run 多选；六张联动小图（总损失/谱损失、对抗、正则、学习率、文本端分量、EVAL）；**悬停任意一张 → 所有图对齐同一 step**；每行独立缩放、右侧给「首值 → 末值」；对数 Y 与 EVAL 开关；汇总表 + 指标字典 |
| 右上「演示模式」 | 一屏一节；← / →（也可 PgUp/PgDn、空格）翻页，Esc 退出 |
| 打印 | `@media print` 隐藏导航与交互件，每节一页；数字卡片会锁定终值 |

## 章节（29 节：1 个扉页 + 28 个编号节 + 3 张背景导读）

| # | 章节 | 一句话结论 | 主要图 |
|---|---|---|---|
| 01 | 两个模型：82M → 8M | Kokoro-82M（81.8M：冻结 ALBERT 768×12 + StyleTTS2 文本端 + iSTFTNet 解码器 53.31M）vs Paradee-8M（7.88M：可训 ALBERT 256×6 + source-filter 3.65M） | 两列三层架构对比图（宽度 ∝ 参数） |
| 02 | 原论文的思路与指标 | 两段式蒸馏：文本端回归 5 个中间量 → 谱损失（1.6 s 片段）→ GAN 5,000 步 → int8 9.17 MB；原版 en UTMOS 4.37（教师 4.52）/ 语料 23.9 h / 单线程 24–26× | 五段配方流程图（悬停看每步） |
| 03 | 我们改了什么 | 三个层面：双语（双教师 + 178 槽位 + 4k 混读桶）/ 不从零训（热启动 + 45.46 h 语料）/ 测量可信（五门 + 四道优化门 + 8 类口径修正）；v1.0 8.46 MB、6-of-6 | 三项改动卡 + 原版↔本仓库对照表 |
| 04 | 问题：为什么不能上大模型 | 体积 ≤10 MB、纯 CPU 实时、中英混读三条硬约束同时成立 | — |
| 05 | 教师与学生：为什么是两半 | 82M 教师切成上半身/下半身，学生两半各自对齐 5 个中间量 | 两半 + 5 个中间量流程图 |
| 06 | 帧阶梯（全项目的钥匙） | 25 ms 时长单位 / 12.5 ms 声码器帧 / 24 kHz 采样；`S=600·F`、`F0=2·Σdur` | 三档时间尺（SVG） |
| 07 | 数据流水线 | 句源 → CPU 一遍合成 → 分片 → 归并 → G0b → 训练；24,022 行 / 45.46 h / 10.4 GB | 六段管道图（SVG） |
| 08 | 训练链时间轴 | 四段训练 + 一次导出 ≈8 h；每段都有实测 s/步 | 时间轴（悬停看实测） |
| 09 | 训练看板（交互） | **六张联动小图**（每指标一行、各自缩放，悬停共享同一 step）+ 汇总表 + 11 行指标字典；7 个 run / 710 点（v1.1 尚无曲线） | 6 × Canvas 多行小图 |
| 10 | 读数怎么看 | 四条曲线各自讲一件事（含 lr→0 尾巴的发现） | 4 张 sparkline |
| 11 | 交付物快照（两版） | **v1.1 已交付** 8,462,409 B / CAM++ 0.9493 / RTF 34.6×·52.5× / UTMOS −0.1318（trade-off）；**v1.0 原样保留** 8,462,135 B / 7.885M / 6-of-6 / 基准冻结（两版各自独立） | v1.0 三桶条形图 + v1.1 四张数字卡 |
| 12 | 门禁体系 | 五道阶段门 + 四道优化门；G-C 的最小可察觉差是 0.05 | 四个仪表环（悬停看阈值） |
| 13 | 评测栈：五把尺子 | 每个仪器都有盲区；en CER 是仪器 artifact；**仪器问题总账**（谐波 / F0 / DTW 三条旧结论都建在坏仪器上） | 三条旧结论 × 坏在哪 × 修好后读数 |
| 14 | 已知上界 | 学生已保 96–97%；zh 天花板 +0.22；"明显提升"只有 +0.05~+0.10 | 三条差距条（SVG） |
| 15 | 已封死的路（不要重做） | **17 条**封死清单 + **明确不做四条**（放宽体积门扩容 / int4 / 用 CER 判读音 / 用 UTMOS 单独当主色门）+ **3 条操作教训** | 四张最贵的负结果卡 + 17 行状态表 + 4 张"不做"卡 + 3 张坑卡 |
| 16 | P-R0 判决 | 峰值 lr 700 步只值 +0.0218，400 步内饱和 → 可动空间 ≈0.02 | UTMOS 轨迹（悬停） |
| 17 | 夜链时间线（11-15 夜→11-16 中午） | v1.1 全链跑完并交付；… → 11:39 GAN 3000/3000 → 12:11 G3（600 句）→ 12:13 验收臂（客观 HOLD）→ **13:00 R5 人耳 PASS** → **13:05 v1.1 交付 + 读音/声调新线**；4 个判决；含**事实更正**；测量地板表 | 竖向时间线（HTML） |
| 18 | v1.1 **已交付** + 读音/声调新线（6 阶段看板） | 6 阶段：语料 ✅ / 文本端 ✅ / stage1 ✅ / GAN ✅ / G3 ✅（两项门 FAIL，v1.0 同项也 FAIL）/ **验收臂：R1 PASS · R2 仪器 FAIL · R3 PASS · R5 人耳 PASS → 交付**。交付口径客观表（DTW/CER/CAM++/声调/混读/RTF/G4/G2P + UTMOS trade-off）、R1–R5 表、**trade-off 四卡**（UTMOS 降为诊断 / 57 项 BLAMED none / 4–8k 剂量 / 保真度 1:1 + 16 kHz 盲区）、**读音/声调：两类问题 + 两条零体积路线 + KPI 缺口**、产物/守卫/接管/`--f0-loss` 卡、证据附录 | 6 段进度条 + 3 张表 + 4 张 trade-off 卡 + 4 张读音声调卡 |
| 19 | E2 判决（相对判别 + R1 正则） | n=100 句/桶（每臂 300 句）；zh −0.0127 / en +0.0205 / cs −0.0100；CER +0.34、+0.75 pp → G-C/G-B 双 FAIL → CLOSE | 三桶判决表 |
| 20 | P2 判决（静音整形） | 段落时长 −8.7% 换 UTMOS −0.0398（3.6×地板，511/600 变差）→ NO-GO | 判决表 |
| 21 | 谐波缺口：终裁（轴关闭） | 两边归因都错（帧起点 42.7 ms / 跨音高比较）；各自音高 en +0.002 / zh −0.025 / cs −0.028（≤1 dB）→ 轴关闭；`--harm-weight`→0。接棒的 F0 轮廓已判 **GAP**（`§22`） | 两列错因表 + 决定性数字表 |
| 22 | F0 轮廓保真度（已判 GAP） | 精确 F0（`--f0-only`，600 对 ≈2 min CPU；与 `EVAL step 8000` 逐位一致）判 **GAP**：出厂路径 corr 0.808/0.736/0.859、RMSE 273/351/235¢；去时长误差 0.901/0.808/0.908、195/306/193¢；chance 0.04–0.17；主源 F0 头。10 种推理期后处理**无一通过**（ma3 最好 +0.014/−3.5¢；clip3 让 0.81→0.52 ⇒ 填充掩码而非浊音掩码）→ **NO-GO**；只剩改 F0 目标/掩码重训（v1.2 量级，v1.1 不做） | 判决表 + 后处理筛查表 |
| 23 | TiTL 拆账 → S1b | 论文 Table 5 归因分解：+0.096 = 配方 +0.001 / 谱步 +0.043 / GAN3 +0.053 → 下一注 S1b 20k（1.85 h）；**脚本已就绪** `.tmp/bench/s1b/run_s1b.sh` | 堆叠预算条（CSS） |
| 24 | 唯一有外部证据的方向 | stage-1 目标重渲染：教师自己重渲染也差 log-mel 1.24；已被 §20 拆账改写为"先跑 S1b" | — |
| 25 | 机会地图 | 六个方向按「体积代价 × 可能增益」摆放；⑤ P2 已移入已证否侧 | 象限图（悬停看说明） |
| 26 | **v1.2 路线图**：从"能交付"到"读得对、听着顺" | **A 线已定案**：A1 推理期后处理 **NO-GO**（9 臂 0.194–0.201、oracle 125→124、3+3 7.6%→30.3%）→ **A1′ 语料侧修复 = 唯一入口**（宽集 45.2%、blend、句级重规划；上界 9.3–10.7%、可听侧 54.0%→83.7%）；D3 机制（判别量是起音位置 0.315 vs 0.007 分位）；仪器缺陷（oracle 265¢ 判定器测 0¢ → L0-v2 两段式 + ±1/±2 帧审计）；B 前端 / C F0 / D 免费容量形状；两档发布阶梯；L0 尺子；capacity 调研 | 判决/入口/机制/仪器/L2 教训/仪器优先 6 张卡 + 阶梯表 + 2 张小卡 |
| 27 | 术语表 | 10 个词，一句话一个 | — |
| 28 | 如果只记三件事 | 交付是真的 / 差距很窄 / 下一注押"预算"（S1b） | — |

图合计 **14 张 inline SVG + 10 张 Canvas + 1 张 CSS 堆叠条**（14 张手绘图 = 两个模型 / 论文配方 / 两半 / 帧阶梯 / 流水线 / 时间轴 / 交付条形 / 上界条形 / P-R0 轨迹 / 四道门 / 机会地图等；10 张 Canvas = 训练看板 6 张多行小图 + 读数 4 张 sparkline），无图片文件；其余为 HTML 表格/卡片。

## 数字出处（每一处页内都标了上标，这里是文件级索引）

| 页内标注 | 仓库内文件 | 用到的内容 |
|---|---|---|
| `README 首段` | `README.md` | 一句话定位、8.46 MB / 7.885M / 端侧实时 |
| `kokoro-zh` / `levers p1` | `reference/research/kokoro-zh.md`、`.tmp/bench/levers/README.md` | 教师架构：81,810,022 参数、plbert 768/12 层/12 头、解码器 53.31M、24 kHz / 80 mel、178 槽位、style 向量 128+128 |
| `teacher-in-the-loop §1–§2` | `reference/research/teacher-in-the-loop.md` | 论文配方与指标：int8 9.17 MB、单线程 24–26×、en 4.37（教师 4.52）、照配方从零重跑 1.94/2.89 |
| `pipeline-anatomy §1/§4` | `reference/research/pipeline-anatomy.md` | 学生参数预算 4.232+3.653M、5 个中间量、8.07M 论文口径 |
| `ROADMAP §0/§2/§3/§4/§5/§7.1/§7.2/§7.3/§8` | `ROADMAP.md` | 验收门实测值、决策 D1–D7、四道优化门、第二波估价、实测常数（吞吐/时长/磁盘/s 每步/内存） |
| `AGENTS §2/§5.0/§6/§6.2/§6.3` | `AGENTS.md` | 13 条硬约束、脚本清单、已知坑、门禁工程原则、语速门口径 |
| `pipeline-anatomy §1–§10` | `reference/research/pipeline-anatomy.md` | 6 段数据流、三档帧率常数、参数预算、接缝、杠杆清单与象限图 |
| `stage1-plan §1/§3/§6` | `reference/research/stage1-target-rerender-plan.md` | 目标不可达性（教师自己差 1.24）、方案 A/B/C、判据 P-A~P-E |
| `plateau §2/§8/§9` | `reference/research/plateau-vs-local-minimum.md` | lr 调度审计、P-R0 读数（+0.0218 / 400 步饱和）、保留率 96–97% |
| `adversarial-budget §3/§9/§10` | `reference/research/adversarial-budget.md` | GAN 1k→3k 的 +0.0677 / +0.0450、教师 zh 3.9337 / en 4.5233 |
| `quantization-audit §1/§3/§4` | `reference/research/quantization-audit.md` | Δ UTMOS −0.013/+0.002、噪声地板 ±0.011、246/400 时长漂移、QAT NO-GO |
| `high-band-deficit §2/§3/§5` | `reference/research/high-band-deficit.md` | 0.3109/0.3107/0.3107、`--flat-weight 8` 的 0.1940、为什么训不动 |
| `caveats §1/§3/§7/§8/§9` | `reference/research/measurement-caveats.md` | 声调三套口径、DTW 可比性、en CER 仪器 artifact、单句 σ 0.036 / 极差 0.379 |
| `voice-expansion §2/§3/§4/§6.1/§7` | `reference/research/voice-expansion.md` | `zf_023` 选型、3,500 行 / 6.12 h / 1.39 GB / 38 min、占位行 138 张量全等、G-B 判据 |
| `reading-prize` / `ROADMAP §7.2 R8` | `reference/research/reading-prize.md` | 读音通道上界 0.15–0.18 pp、`为` 占 98% |
| `why-cs-beats-teacher` | `reference/research/why-cs-beats-teacher.md` | 混读优势 100% 来自解码器 |
| `baseline/v1.0_manifest.json` | `baseline/v1.0_manifest.json` | 8,462,135 B、7,885,000 参数、G1/G2/G3 指标、6/6 PASS |
| `ROADMAP §8`（表格内） | `ROADMAP.md` §8 | 24k 音频 45.46 h（zh 23.27 / en 16.37 / cs 5.82）、10.4 GB、每步耗时 |
| `§14 夜链` / `§15 v1.1` | `AGENTS.md` §8.1、`ROADMAP.md` §8.1、`reference/research/v11-zf023-plan.md` | 22:05 拍板 zf_023、22:40 第五个运行时缺陷、M2 6,000/16,000 行、1.2–2.0 行/秒、ETA 02:45、文本端 8k/解码器 20k+GAN 3k、CAM++ ≥0.90 |
| `§16 E2` | 本夜 E2 判决记录（E2 = 相对判别器 + R1 正则 γ=10、每 7 步） | n=100 句/桶（每臂 300 句）；zh 3.7044→3.6917、en 4.3705→4.3910、cs 4.0601→4.0501；CER Δ −0.10/+0.34/+0.75 pp；G-C FAIL / G-B FAIL → CLOSE。旧 `harm \|gap\|` 绝对值已作废 |
| `§17 P2` | 本夜 P2 判决记录（静音整形：裁头尾 80/250 ms） | 段落时长 −8.7%、配对 UTMOS −0.0398（zh −0.0606 / en −0.0107 / cs −0.0481）、511/600 变差 → NO-GO |
| `§18 谐波终裁` | 本夜裁决记录（harm-mech 首轮 n=20 决定性实验 + harm-grid 600 句对 32.7k/38.5k/27.9k 帧） | 两边错因：帧起点 42.7 ms / 跨音高比较；各自音高后 en +0.002 / zh −0.025 / cs −0.028（≤1 dB）；对称性 0.144≈0.147；谐波轴关闭、`--harm-weight` 退回 0（与 UTMOS 相关 +0.19 但方向相反）；G 80→160 = +21.5% FLOP → NO-GO |
| `§18 F0 轮廓（新线）` | 本夜 F0 轮廓保真度读数 | 逐帧 F0 轮廓差 146–244 音分（≈2 半音）、相关 0.23–0.37、中位 F0 只差 27–34 音分；不进 UTMOS → 判据 = `tone_check` decisive + 20 对 ABX |
| `§22 F0 判决` | `make_eval_set.py --f0-only` + `.tmp/bench/f0/pf0_analyze.py` / `pf0_decomp.py` / `pf0_postproc.py` | 出厂路径 corr 0.808/0.736/0.859、RMSE 273/351/235¢；去时长误差 0.901/0.808/0.908、195/306/193¢；chance 0.04–0.17 → GAP，主源 F0 头（时长只吃 ~0.07 corr）；v1.0≈v1.1 → 继承上限，不进 v1.1 门 |
| `§22 F0 仪器校验` | 同 4 行 B 臂 vs `train_text` 的 `EVAL step 8000` 落盘 | B 臂 Hz RMSE zh **10.04** / en **15.74** / cs **14.80**，逐位一致；n=200 = **12.76/17.36/12.63 Hz**（= measurement-caveats 的 f0_rmse 常数） |
| `§22 F0 后处理筛查` | `pf0_postproc.py` | 10 种"不用教师"变换（ma/med/clip/quant/组合）× 3 桶 × 2 套曲线 → 0 通过 Δcorr≥+0.05 且 ΔRMSE≤−50¢（最好 ma3 +0.014/−3.5¢）；clip3 让 corr 0.81→0.52 ⇒ >3 半音跳变多 ⇒ 指向填充掩码而非浊音掩码 |
| `§15 stage1 起步/完成` | 链条日志（06:56 自动接续） | 起步：内存守卫 free **25 GB ≥ 14**、`20000 steps, bs 16, tag _zh_en_zf023`；完成：20,000 步、mel 0.70→0.57、产物 `checkpoints/vh_zh_en_zf023/last.pt` |
| `§18 GAN 完成` | GAN 训练日志（v1.1） | 09:24 ≈550、10:00 ≈1,000 → **11:39 完成 3,000/3,000，dtw_l1 0.5778**；产物 `checkpoints/vh_zh_en_zf023_gan/last.pt` |
| `§18 v1.1 交付` | `models/paradee_zh_en_v1.1/` + `baseline/v1.1_manifest.json` | int8 **8,462,409 B**；`--verify` PASS（8 文件哈希一致）；v1.0 目录与基准原样保留；交付依据 = 预注册 R5 人耳终判（中文/混读更清晰自然，英文无差） |
| `§18 G3 对照` | `out/eval/g3_v11/`（600 句，同 held-out、同形状 spec+GAN） | DTW 1.0748→1.0198；CER zh 8.83→8.67%、en 14.38→14.17%、cs 10.06→7.60%（−2.46 pp）；CAM++ zh 0.9495→0.9493 / en 0.9318→0.9339 / cs 0.9475→0.9459（门 0.90）；声调 decisive 0.0136→0.012；混读 cs 学生 3.56%/0.8542(156/200) vs 教师 5.75%/0.7983；UTMOS 学生 zh 3.7178→3.5860（−0.1318，CI[−0.161,−0.103]，143/200 更差）/ cs 4.0542→4.0033 / en 4.3686→4.3801；UTMOS 教师 zh 3.9428→3.9522 / cs 4.1947→4.2183 / en 4.5205 不变；G3 门 cer_zh 8.67%(门 8) FAIL、tone 8.34%(门 3) FAIL（v1.0 也 FAIL，只报不判） |
| `§18 验收臂` | `.tmp/bench/v2/run_v11_accept.sh` + `ab_pack.py`（12:13 / R5 13:00） | R1 PASS（zh 0.9493/en 0.9339/cs 0.9459 ≥0.90）；**R2 FAIL**（zh −0.132 / cs −0.051 / en +0.011，门 −0.010）；R3 PASS（zh −0.165 pp / cs −2.463 pp）；R4 只报不判；**R5 **PASS**（`out/listen/ab_v10_vs_v11/`：18 条 + 3 montage + key.json；用户判定中文/混读更优）→ **交付** |
| `§18 UTMOS trade-off 机制` | 本夜机制探测（3 份证据） | 57 项声学量 **BLAMED = none**；5 折 CV ridge **R² = −0.26**；4–8 kHz 电平剂量 **+0.7 dB ⇒ −0.0235 / −0.7 dB ⇒ +0.0084**（灵敏度 ≈**0.034 MOS/dB**，最多解释 **1/4–1/3**）；保真度维度（0.1–11 kHz 每带 ≤0.04 dB、HNR/气声比/谐波对比度）**1:1 跟随教师**；UTMOS 前端 **16 kHz** 听不见 8–11 kHz |
| `§18 读音/声调线` | 用户点名两句 + 运行时音素串核查 | `zh_001`「为」实测 `ㄨ4ㄧ4/为4`（应 wéi）→ **前端 G2P 多音字消歧**，改前端即可；`zh_002`「感」 G2P 给 `ㄍㄢ3` 正确 → **声学实现**（三声在非三声前应半三声 21，降成 51 被听成四声），与 F0 轮廓 GAP 同源；路线 A 前端（KPI = 声调/词级准确率）、B 声学（推理期声调感知 F0 修正，`tone_check` decisive + 20 对 ABX）；**KPI 缺口：CER 看不见错调**（R8 误关原因） |
| `§26 A 线定案` | 本轮 L2 / A1′ 评估（9 臂 + oracle + 语料侧上界） | A1 NO-GO：9 臂 `tone3_judged_T4_rate_next_non3` **0.194–0.201**（base 0.1959）、oracle **125→124**、3+3 **7.6%→30.3%**、低位口径 15.5→12.7→**11.4%**；可导出 PASS（opset 17、ORT max\|Δ\|=0.0 Hz）。D3：被判四声的三声起音 **0.315 分位（+229¢）** vs 判对 **0.007 分位（−68¢）**，降幅 451 vs 474¢。仪器缺陷：oracle 265¢ → 判定器起音 Δ 中位数 **0¢** → L0-v2 两段式 + ±1/±2 帧审计 |
| `§26 A1′ 语料侧` | 语料侧修复评估（zh_zf_023 前 200 句 / 748 三声） | 窄集 **137=18.3%** / 宽集 **338=45.2%**（宽集必用）；改动帧 1.98%/4.76%；77% 句至少 1 音；\|ΔF0\| 均值 **314¢**；blend：帧间 p99 不变、边界跳变逐分位相同、模板距离 −40%（ramp +26% 否、纯替换 +8.5% 参照）；上界 理想 5.58–7.62% / 现实 **9.3–10.7%**（基线 18.6–21.0%）；可听侧 54.0%→83.7%、T1_high_flat 56→0；成本 2.4 min/16k 行（3.4 MB）+ 文本端 5 h + 解码器 4.4 h；前置：宽集 / blend / 句级重规划 |
| `§26 v1.2 路线图` | 2026-11-16 下午计划文档 | A 声调：教师非三声前 20–26% 三声降调、学生≈教师（≤1 pp）；`ToneShaping` 模板 396 浮点；判据 T4 率 →≤10% + 护栏（tone_check ≤1.19% / Δ时长 ≤2 ms / UTMOS 不降 >0.02 / 20 对 ABX ≥14/20）。B 前端：`G2P-tone-acc 0.9855`（414 音节、6 错全为「为」）、词表 ≤300 条 + 黑名单。C：corr 0.81/273¢、十种后处理全 NO-GO、`--f0-loss cents` 探针 0.7 h、Δcorr ≥+0.10 且 ΔRMSE ≤−100¢。D：`--head-dilation 1,2,4`（参数/FLOPs 不变、感受野 0.35→0.65 s）、1.5k GAN + 300 句（Δzh ≥+0.030 且 CI>0）、路由专家 +0.221 MB/ΔFLOPs=0 |
| `§26 发布阶梯` | 同上 | v1.1.1 运行时/数据版（权重不变、重导出一次、PASS 即发）/ v1.2 模型版（训练侧 WIN 才发：D1/C2/A2，≈10–12 h）；两档均新建基准、不覆盖前版 |
| `§26 L0 尺子` | 已交付的声调尺子 | 纯 CPU 全链 **<5 s**；模板 **396 浮点 / 8.3 KB**（5211 音节自校准）；`G2P-tone-acc 0.9855`、`realized-tone-acc` 学生 **0.562** ≈ 教师 **0.555**；「感」三方一致 `T1_high_flat` = 符号对、教师继承 |
| `§15 明确不做` | capacity 调研 + int4 + 尺子复盘 | 放宽体积/RTF 门扩容（R1 DTW 1.0748→0.8670；体积门 +6.4%；+31% FLOPs 只值 +0.01 UTMOS）；int4（ORT 仅 `MatMulNBits`、本机 `onnx_ir` 失败、先验 −0.1~−0.3）；用 CER 判读音（R8 误关）；用 UTMOS 单独当主色门（v1.1 zh −0.132 vs 人耳偏 v1.1） |
| `§18 归因` | 同上两份报告 + 语料统计 | ①教师未变差（zh 3.9522 / en 4.5205 不变）；②管线可复现（en 桶语料/音色/代码不变，Δ +0.011 CI 含 0）；③非语速/电平/F0（同句短 2.83%、RMS +3.8%、无削波；ΔUTMOS 相关 +0.07/+0.12；最慢/最快四分位 −0.148/−0.124）→ 克隆变差且弥散：71.5% 句子更差；差距 zh −0.225→−0.366、cs −0.141→−0.215 |
| `§18 选项` | 待用户拍板 | A 按耳朵交付（标注 UTMOS −0.13）/ B 维持 v1.0 记负结果 / C GAN 端点热重启 10k 谱 + 1k GAN（`--harm-weight 0`，≈3 h，判据 zh/cs ΔUTMOS ≥−0.010 且 zh CER 不回退 >0.30 pp = `FIXED`）/ D 双音色交付 |
| `§18 导出空跑` | `run_m6_export.sh` 空跑（未上位） | int8 **8,462,409 B = 8.46 MB**；G4 **34 句 PASS**、G2P **PASS**；RTF **1T 36.2× / 2T 54.9×**（带训练负载，属下限） |
| `§18 --f0-loss 修复` | `train_text.py` | 曾"只解析不接线"；现启动打印 `F0_OBJECTIVE` + 探针 grep 断言，参数确实生效 |
| `§15 手工接管` | `scripts/run_v11_chain.sh` + `.tmp/bench/v2/run_g3_v11.sh` | 主链在 GAN 阶段 ABORT（证据语料放在 `data/teacher/` 下被训练数据 glob 命中 → `must be named <bucket>_<voice>`），G3 不自动跑；接管：checkpoint 审计 → `make_eval_set` 200/桶（启用 P-F0-a）→ 期望 600 npz → `eval_report --gate G3` |
| `§15 G0b 守卫` | 本夜链条日志（01:45 合成完成、01:46 `G0b(zh) FAIL: voice row mismatch`、改名移开 `_voice3_{zh,cs}_zf_023` 后重拆 24/8 片） | zh 24 片/12,000 行、cs 8 片/4,000 行、en 沿用；残留 6 个 `voice=2` 旧分片（30 片里 6 片 row=2）；修复后三桶 G0b 全过 |
| `§15 语料验收` | `out/reports/g0b_v11_*.json` | 语速带 zh p5/p50/p95 = 3.87/4.32/4.75（带 3.60–5.00）、cs 2.83/3.32/3.80（带 2.60–4.20）；OOV=0；三门全过 |
| `§15 文本端读数` | `.tmp` 训练日志（文本端 v1.1） | step 3000/3550/4100/4600/5150/**8000** → loss 0.3790 / 0.3508 / 0.3541 / 0.3318 / 0.3113 / **0.2977**、dur →0.046、f0 →0.056、n →0.139、asr →0.058、步时 2.22–2.27 s（step50 的 loss 是 1.4282）；总耗时 **≈5.05 h（01:53→06:56）**；`STYLE_GRAD` row0 **0.0378** / row1 **0.0536**（window 200、used_steps 8000；v1.0 = 0.047/0.113）；`strict load, copied 202 tensors`；`VOICE_PROBE` 通过（cs→row1，`row0_vs_row1_prosody_maxdiff 24.04`）；训练内 `EVAL` step2000 0.7806 → 4000 0.7081 → 6000 **0.6957**（v1.0 同期 0.7884，健康检查不作结论） |
| `§23 链后队列` | 本夜优先级（G3 之后） | S1b（判据 zh ΔUTMOS ≥ +0.020 且 CI 下界 > 0；en/cs ≥ −0.010）→ E-V3（`style_dim` 16→64，零填充/函数保持）→ SWA → epoch/桶配比 A/B → trunk 中层蒸馏 |
| `§23 S1b 脚本` | `.tmp/bench/s1b/run_s1b.sh` + `.tmp/bench/s1b/run_s1b_eval.sh` + `reference/research/s1b-protocol.md` | 训练：`--init-from vh_zh_en/last.pt`、`--steps 20000 --lr 1e-4`；守卫：无 trainer 在跑 / 源 ckpt 存在 / 结束断言 `step==20000` / tag `_zh_en_s1b`。评测：两臂渲染 + 自检 + 配对判决；**必须显式传 `--voices/--eval-ref-voice`**，否则 `make_eval_set` 按现行 config（zf_023）静默换语料与教师参考 |
| `§15 操作教训` | `scripts/merge_teacher_shards.py` / 链条脚本 | 归并是 move（raw 被移走 → 二次启动 `SKIP_CORPUS=1`）；归并追加式（重建前先改名移开旧目录）；`pgrep -f` / `ps \| grep` 被自身命令文本污染 → 用 `ps -Ao pid,command \| awk '$2 ~ /python/ && /train_x/'` |
| `§22 P-F0-a` | `scripts/make_eval_set.py` | 每句落 `out/eval/<set>/f0/<bucket>_<idx>.npz`（`f0_student` 学生预测 F0 曲线 / `f0_teacher` 语料真 F0 / `pred_dur` / `f0_source`），manifest 增 `f0_npz` / `f0_source`；目的：不估 F0 也能判轮廓（估计器有 10–20% 八度错、80–91 音分噪声）；防御式（失败只 WARN）→ v1.1 的 G3 已启用 |
| `§13 仪器总账` | 本节汇总 `§21`/`§22`/`caveats §3` | 谐波（帧轴 42.7 ms + 跨音高 → ≤1 dB）、F0（估计器 10–20% 八度错、80–91 音分噪声 → 精确口径 0.74–0.86 / 235–351 音分，真缺口）、DTW（0.3077 → 0.124，虚高 2.6×） |
| `§20 TiTL` | TiTL **论文 Table 5**（归因分解，非本机实测） | +0.096 = 配方 +0.001 + stage-1 谱步 +0.043 + GAN3 延长 +0.053；vendor 40k/15k vs 我们 20k/3k；S1b = 1.85 h |

口径提醒（页内也写了）：**UTMOS 单句不可比**（人耳听不出随机激励差异，均值地板 ±0.011）；
**DTW 只在本栈内可比**；**en CER 14.38% 是仪器 artifact**；**声调三套数必须一起报**。

## 训练看板：每张图来自哪个日志

| run（页面上的名字） | 日志 / 数据源 | 解析到 | 点数 | 键 |
|---|---|---|---|---|
| 文本端 M3 | `.tmp/logs/m3_train.log` | step 2050 → 8000 | 120 | loss / dur / f0 / n / asr |
| stage1 谱损失 | `.tmp/logs/m4_stage1.log` | 50 → 20000 | 400 | loss / mel / stft / harm / mod |
| stage2 GAN | `.tmp/logs/m4_stage2.log` | 50 → 3000 | 60 | + adv / fm / d |
| G1 延长 3k→6k | `.tmp/logs/g1_gan3.log` + `.tmp/logs/g1_gan3b.log` | 3050 → 6000 | 60 | 同 GAN |
| flat 探针 | `.tmp/logs/g1_flatb.log` | 3050 → 3400 | 8 | + flat |
| P-R0 峰值 lr | `.tmp/bench/pr/pr0_train.log` | 6050 → 6800 | 16 | 同 GAN + **lr** |
| 音色 v3（快照停在 11-15 14:06；已被 v1.1 主线取代） | `.tmp/bench/voice3/train_v3_stdout.log` | 50 → 2300 | 46 | loss / dur / f0 / n / asr |

⚠️ 本页**没有** v1.1 文本端的曲线：快照仍是 11-15 14:06，未重新解析日志（避免占 CPU）；v1.1 的 step/步时/ETA 见 §15 看板。

⚠️ **日志可能已被 v1.1 链覆盖**：训练器用 `--tag` 写同名日志（如 `m4_stage2.log`），
v1.1 的 GAN 跑起来后同一路径已被新 run 覆盖。页面里的曲线是 **2026-11-15 14:06 的解析快照**（对应 v1.0 交付链与夜间探针），
和当前磁盘上的日志内容**不一定一致**；重跑下面的刷新脚本会读到"现在的日志"（v1.1 数据会顶进来，标签仍是旧名字）。
刷新前先确认要的是哪一版。

EVAL 散点来自同一批日志里的 `EVAL {...}` 行（`step` + `dtw_l1`），以及 `checkpoints/*/log.jsonl`
（后者是同一批数字的持久化副本）。**EVAL 只有 8 句**，页面上明确写着它只能当"没崩"的体检。

解析规则（与生成脚本一致）：

1. 只认两类行：`step ` 开头（每 50 步一行）与 `EVAL ` 开头。
2. `step` 行按 token 对解析：白名单键 `loss mel stft adv fm d harm mod flat dur f0 n asr`，特例 `step`（整数）、`lr`（科学计数），`3.18s/step` 这类尾缀丢弃。
3. 同一 step 出现多次（G1 两段日志接缝处）→ 按 step 去重后排序。
4. 每个 run 下采样到 **≤1200 点**（等步长抽稀 + 保留末点）；本次最大 400 点，未触发抽稀。
5. 日志缺失或为空 → 该 run 标 `无数据`，不画曲线（不补造数据）。
6. 页面上的「数据快照」= 生成时刻；`训练中` 的 run 是**解析时刻**的快照，不会自动刷新。

## 刷新看板数据（重新生成）

日志是**只读**的；下面这段只重写 `index.html` 里 `<script id="runs-data">` 的内容，不动其它文件。

```bash
cd /Users/greener/project/paradee-zh
python3 - <<'PY'
import re,json,os,time
os.chdir('/Users/greener/project/paradee-zh')
KEYS=('loss','mel','stft','adv','fm','d','harm','mod','flat','dur','f0','n','asr')
def fnum(t):
    try: return float(t)
    except: return None
def parse(paths):
    rows=[];evals=[]
    for p in paths:
        if not (os.path.exists(p) and os.path.getsize(p)): continue
        for line in open(p,encoding='utf-8',errors='replace'):
            if line.startswith('step '):
                d={};parts=line.split();i=0
                while i<len(parts):
                    t=parts[i]
                    if t=='step' and i+1<len(parts):
                        try: d['step']=int(parts[i+1])
                        except: pass
                        i+=2
                    elif t=='lr' and i+1<len(parts):
                        v=fnum(parts[i+1]);  i+=2
                        if v is not None: d['lr']=v
                    elif t in KEYS and i+1<len(parts):
                        v=fnum(parts[i+1]); i+=2
                        if v is not None: d[t]=v
                    else: i+=1
                if 'step' in d: rows.append(d)
            elif line.startswith('EVAL '):
                try: e=json.loads(line[5:])
                except: continue
                if 'step' in e and 'dtw_l1' in e: evals.append({'s':e['step'],'d':e['dtw_l1']})
    seen={}
    for d in rows: seen[d['step']]=d
    rows=sorted(seen.values(),key=lambda d:d['step'])
    if len(rows)>1200:
        k=max(1,len(rows)//1200); rows=sorted({d['step']:d for d in rows[::k]+[rows[-1]]}.values(),key=lambda d:d['step'])
    steps=[d['step'] for d in rows]
    series={}
    for key in sorted({k for d in rows for k in d if k!='step'}):
        series[key]=[None if d.get(key) is None else float(f"{d[key]:.4g}" if key=='lr' else f"{d[key]:.5g}") for d in rows]
    ev={};[ev.setdefault(e['s'],e) for e in evals]
    return steps,series,[ev[k] for k in sorted(ev)]

RUNS=[('m3','文本端 M3（8,000 步）','文本端 M3',['.tmp/logs/m3_train.log'],'done'),
      ('stage1','解码器 stage1 谱损失（20k 步）','stage1 谱损失',['.tmp/logs/m4_stage1.log'],'done'),
      ('stage2','解码器 stage2 GAN（3,000 步）','stage2 GAN',['.tmp/logs/m4_stage2.log'],'done'),
      ('g1','G1 对抗延长（3k→6k）','G1 延长 3k→6k',['.tmp/logs/g1_gan3.log','.tmp/logs/g1_gan3b.log'],'done'),
      ('flat','高带 flat 探针（--flat-weight 8）','flat 探针',['.tmp/logs/g1_flatb.log'],'done'),
      ('pr0','P-R0 峰值 lr 重加热（6k→6.8k）','P-R0 峰值 lr',['.tmp/bench/pr/pr0_train.log'],'done'),
      ('v3','音色 v3（3 音色，2,500 步）','音色 v3（训练中）',['.tmp/bench/voice3/train_v3_stdout.log'],'running')]
out=[];total=0
for rid,label,short,paths,status in RUNS:
    steps,series,ev=parse(paths)
    mt=max([os.path.getmtime(p) for p in paths if os.path.exists(p)] or [time.time()])
    total+=len(steps)
    out.append({'id':rid,'label':label,'short':short,'log':' + '.join(paths),'status':status if steps else 'nodata',
                'steps':steps,'series':series,'eval':ev,'has_lr':'lr' in series,
                'updated':time.strftime('%m-%d %H:%M',time.localtime(mt)),'last_step':steps[-1] if steps else 0})
payload=json.dumps({'meta':{'built':time.strftime('%Y-%m-%d %H:%M'),'points':total},'runs':out},
                   ensure_ascii=False,separators=(',',':'))
p='reference/pipeline-deck/index.html'
s=open(p,encoding='utf-8').read()
s=re.sub(r'(<script type="application/json" id="runs-data">)[\s\S]*?(</script>)',
         lambda m: m.group(1)+payload+m.group(2), s, count=1)
open(p,'w',encoding='utf-8').write(s)
print('runs=%d points=%d json=%d bytes' % (len(out),total,len(payload.encode())))
PY
```

跑完刷新浏览器即可；`训练中` 的 run 会前进到新解析到的 step。

## 自检

```bash
cd /Users/greener/project/paradee-zh
grep -c '<section' reference/pipeline-deck/index.html          # 章节数（当前 24）
grep -c 'https\?://' reference/pipeline-deck/index.html        # 必须 0（含正文文本引用）
grep -nE '\ssrc=|href="https?:' reference/pipeline-deck/index.html   # 必须无输出
wc -c reference/pipeline-deck/index.html                      # 单文件大小

# 内联 JS 语法（把 <script> 内容抽出来再检查）
mkdir -p .tmp/deck-check
node -e '
const fs=require("fs"),s=fs.readFileSync("reference/pipeline-deck/index.html","utf8");
const js=[...s.matchAll(/<script(?![^>]*type=)[^>]*>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
js.forEach((c,i)=>fs.writeFileSync(".tmp/deck-check/inline"+i+".js",c));
console.log("blocks",js.length);'
for f in .tmp/deck-check/inline*.js; do node --check "$f" && echo "syntax OK $f"; done

# 内嵌 DATA 必须能被 JSON.parse
node -e '
const fs=require("fs"),s=fs.readFileSync("reference/pipeline-deck/index.html","utf8");
const m=s.match(/<script type="application\/json" id="runs-data">([\s\S]*?)<\/script>/);
const d=JSON.parse(m[1]); console.log("runs",d.runs.length,"points",d.meta.points);'
```

约束：单文件、离线、零外链、无 web font、无外链图片；图表全部 inline SVG / Canvas；
视觉：**浅色纸感**（暖白底 + 墨黑字 + 发丝分隔线），单一主色（墨蓝）；语义色 = 墨蓝「质量」/ 赭石「体积」/ 紫褐「方向」/ 砖红「负结果」/ 灰「已证否」。

## 这个目录里有什么

```
reference/pipeline-deck/
├── index.html   # 全部内容（含内联曲线数据）
└── README.md    # 本文件
```

不改动仓库任何其它文件；不跑训练/评测；不写 `out/ data/ checkpoints/`。
