# 数字对账表（round 21c，2026-11-17 17:00）

> 范围：`reference/pipeline-deck/` 8 个 HTML 页里出现的**全部数字型断言**（体积/哈希/百分比/pp/倍数/句数/条数/日期/RTF/CI/窗口约定）。抽取时点 = **round 21b 交付后、本轮修改前**（修复后数字会少几处冲突，见 §8）。
> 方法：① 文本抽取 → **945 个去重断言**（同值同单位合并）；② 自动在证据语料（`baseline/*.json`、`.tmp/bench/**/*.json`、`.tmp/logs/*.log`、`out/eval/*/report.json`、`out/listen/*/PACK.md`、`reference/research/*.md`、`ROADMAP.md`、`CHANGELOG.md`）里定位；③ 对高风险项（v1.2 / D / 边界层 / RTF / 判断口径 / 计数）逐条人工核对**语义与口径**（不只看数值是否出现在某文件里）。
> 结果：**945 条中 941 条能落到证据文件**；4 条为特殊项（2 个 commit 短哈希、2 个派生量）。
> **人工语义核对 118 条 → 发现 12 处不一致**（4 条数值/口径、4 条计数、3 条状态/快照陈旧、1 条为 21b 已改的 RTF 口径复核确认），**无出处 0 条**（唯一"生成物对不上"的 `1704 点` 已随看板重生成修正为 `1718`）。
> **三条铁律**（本表据此判）：① 曲线侧 `curve_side_L0v2.t4` 与音频侧 `tone3_judged_T4_rate` **同名不同量**；② RTF 只认门径口径 `metrics.rtf` = **1T 35.3× / 2T 53.2× / 4T 71.8×**，34.7/50.7 与 34.3/49.8 只作历史记录；③ 声调**不许只引 span 0**（B 三档 27.77/5.79/0.58，cs 25.00/8.31/4.25）。

## 0. round 21d 增量（2026-11-17 17:30）

- 新增 `experiments#audibility` 与 F7 图：其中数字全部来自 `reference/research/audibility-thresholds.md`（§1 阈值：400¢ / 20 ms / 5 %；§2/§2.1 的 0.02 分档混合结果（§2.1 更正了此前的"分辨率"数值声称）；§3.1 上界表 0/24=11.7 %、0/60=4.9 %；§3.2 样本量表 15/60、22/100、8 句 89.6 %；§4 剂量倍数 0.15–0.4× / 2.9–5.5× / 0.92× / 0–2.4×），未新增无出处数字。
- 计数更新：术语表 **32 → 34**（新增 `#g-audib`、`#g-ear`，`#g-veto` 扩写保留 id）；看板 **20 run / 1718 → 1735 点 / 16:40 → 17:23**（空臂 rep1 前进）。
- `results#v12`/`#ship` 新增的"24 句 0 句更差 ⇒ 劣化率 95 % 上界 11.7 %"同 §3.1。

## 0b. round 22 增量（2026-11-17 18:55）

本轮新增/改动的数字只有四类：① `results#caliber3` 图上补的两行 v1.2；② 空臂 rep1 的两条读数下限；③ 工程/产品面的底稿数字；④ 全站快照时间戳。
逐个追到文件与字段（**不估算、不圆整到更好看**）：

| # | 断言（页面值） | 页 | 出处（文件 + 字段） | 判 |
|---|---|---|---|---|
| R1 | v1.2 曲线侧三档 **zh 27.77 / 5.79 / 0.58 %** | results#caliber3（绿行 + `data-tip`） | `.tmp/bench/night/onsetw_sensitivity.json` → `onsetw.zh["-1"|"0"|"1"].t4_rate` = 0.2777 / 0.0579 / 0.0058；`reference/research/v12-release.md §3` 表；`baseline/v1.2_manifest.json` 的 `note`（逐字列出三档） | 一致 |
| R2 | v1.2 曲线侧三档 **cs 25.00 / 8.31 / 4.25 %** | 同上 | 同上 JSON → `onsetw.cs` = 0.25 / 0.0831 / 0.0425；同上两处文字证据 | 一致 |
| R3 | 摆幅 **zh 27.2 pp / cs 20.8 pp** | 同上 `data-tip` | 派生：27.77−0.58 = 27.19、25.00−4.25 = 20.75（与图上已有的"摆幅"列同样取 1 位小数） | 派生（可复算） |
| R4 | 图上几何 **x = 180 + 18.5 × rate**；v1.2 zh `line 190.7→693.8`、`circle 287.1`；cs `line 258.6→642.5`、`circle 333.7` | results#caliber3 | 反解：用 v1.1·zh 两端 (5.39,279.7)/(34.83,824.4) 解出 a=179.974、b=18.502，**对 18 个已有点最大偏差 0.07 px**；新行按同一组 a/b 算（复算脚本见 §10 末段） | 派生（可复算） |
| R5 | 空臂 rep1 **声调噪声 0.64 pp**（曲线侧 T4 zh **17.26 %** vs 同尺 v1.1 **17.90 %**；cs 15.05 vs 15.18） | index#now / experiments#method / reference#g-var / directions#nextsteps | `reference/research/retrain-variance.md §9` 表；`eval-power-protocol.md §8.3`"首个读数（18:10）"段；读数文件 `.tmp/bench/v2/null2000_rep1_tone_l0v2.json`（`t4_rate` 0.1726）、训练日志 `.tmp/logs/null2000_rep1_train.log` 末行 `done` | 一致（**口径必须写"曲线侧 span 0"**） |
| R6 | 空臂 rep1 **配对 UTMOS zh +0.0117 [−0.0054, +0.0286]、108 好 / 90 差 / 2 平；3.5860 → 3.5976** | 同上四页 | `retrain-variance.md §9.1` 表；`.tmp/bench/v2/null2000_rep1_pair.json` | 一致 |
| R7 | 空臂 en **+0.0077** / cs **−0.0023**（区间见 §9.1） | reference#sources F 组 | 同 §9.1 表 | 一致 |
| R8 | **rep1 18:10 训完**（已实测）、**rep2 在训 ≈19:50 结束**、**T4 排队 ≈22:45** | index#now / directions#nextsteps / dashboard 顶栏 | rep1：日志末行 `done` + 文件 mtime 18:10 + §9 标题；rep2：`.tmp/logs/null2000_rep2_train.log`（19:06 已到 step 1300、2.6 s/步、剩 700 步）；T4：日志仍是 12:04 的旧探针、链排在空臂之后 ⇒ **两处"≈"是线性外推，不是实测** | 前两项实测；两个 ETA 标注为"≈" |
| R9 | 工程/产品面：首次出声 **约 6 s（6.1–6.4）**、其中前端 **5.2 s**；惰性 `en_callable` **6.4 → 2.4 s**、**953 → 589 MB**、**5 行**；句间 **0.76–0.94 s**、死气 **19.8 %**、长句接缝 **870 ms**；29 条电池 **5 类硬 ERR** | index 30 秒版 + #now 卡 / directions#nextsteps | `reference/research/product-levers.md` §0（一句话结论）、§1（候选总表：6392 ms / 953 MB / 5 行）、§2.2–§2.3（6.1–6.4 s 分解与 6.4→2.4、953→589）、§3.2（870 ms、755–935 ms、19.8 %）、§4.2（29 条电池 5 类 ERR）、§10（排序） | 一致（原文自己警告"机器非空载 ⇒ 按量级读"，页面已写"约"） |
| R10 | 快照 **2026-11-17 18:55（第二十二轮）** 每页 2 处 | 8 页顶栏 + 页脚 | 本轮统一改动；`grep -c` 每页 = 2、旧时间戳串 0 命中（`grep -rn` 全站为空） | 一致 |
| R11 | 看板仍写 **20 run / 1735 点 / 17:23** | dashboard | `assets/data.js` 的 `meta.built`（**本轮未重生成**）；页面已改成"快照时刻 vs 此刻"两句话，曲线不自动前进 | 一致（并已显式标注） |
| R12 | v1.2 RTF 仍是 **35.3× / 53.2× / 71.8×**（本轮无新 RTF 读数） | 全站 | `baseline/v1.2_manifest.json.metrics.rtf` | 一致（复核确认，未引入新时点） |

**本轮没有引入任何"新实测"**：两条读数下限来自已经落盘的 18:10 两个 JSON；产品面数字全部转引自 `product-levers.md`（该文件自己声明"只做判据与排序，不开工"）。

## 0c. round 22 续（2026-11-17 21:00）：空臂两跑落盘 / `d`=0.0003 → K2 / T4 开跑 / 运行时瘦身 §14

> 本节**取代** §0b 的 R8（"rep2 在训 / T4 排队"）、R10（快照 18:55）、R11（看板"此刻"）；§0b 其余行仍有效。

| # | 断言（页面值） | 页 | 出处（文件 + 字段） | 判 |
|---|---|---|---|---|
| R13 | 空臂 **`d` = 0.0003**（zh 两跑配对差），区间 **[−0.0167, +0.0160]**、**102 好 / 98 差 / 0 平**、p 0.832 | index / experiments / reference / directions | `.tmp/bench/lever2/null_rep_pair.json` → `buckets.zh.delta = −0.0003135`、`ci_lo/ci_hi = −0.016682/+0.016035`、`better/worse/tie = 102/98/0`、`p = 0.8321`（en +0.004405 / cs +0.000959 同文件） | 一致 |
| R14 | **K2 分支（`d ≤ 0.010`）** ⇒ 种子抖动 < 半格、跨语料 ≥+0.03 是真实平移、+0.02 级仍"未分辨" | 同上 | `reference/research/retrain-variance.md §10.1`（判据表 + K2 引文）、§6（K1/K2 阈值定义）、`eval-power-protocol.md §8` | 一致（判据是预注册的） |
| R15 | 两跑**相对 v1.1 各 +0.011…+0.012**（rep1 **+0.0117**、rep2 **≈+0.0114**）⇒ +0.012 是**同形状再训的系统性上移**，不是抖动 | 同上 | `retrain-variance.md §10.2`（逐字："rep1 +0.0117、rep2 ≈ +0.0114"）+ 两个 pair JSON：`.tmp/bench/v2/null2000_rep1_pair.json`、`null2000_rep2_pair.json` | 一致（**这是本轮对 §9.1 的自我更正**） |
| R16 | 声调：rep1 **0.1726** / rep2 **0.1847** / 基线 v1.1 **0.1790** ⇒ 预注册 `t_noise` = 对基线偏差 **0.64 pp**、**两跑直接差 1.21 pp** = 种子分辨率 | 同上 | `retrain-variance.md §10.3` 表（0.1726 / 0.1847 / 0.64 pp / 1.21 pp 逐字）；`.tmp/bench/v2/null2000_rep{1,2}_tone_l0v2.json`（`t4_rate` 0.1726 / 0.1847） | 一致（此前"单重复分辨率约 0.6 pp"的写法**已更正**） |
| R17 | 空臂链时间线：**rep2 19:43 训完、20:02 评测完、链 `DONE`** | 同上 | `.tmp/logs/null_arm.log` 末行 `[2026-11-17 20:02:43] DONE`；`.tmp/logs/null2000_rep2_train.log` 末行 `done`（mtime 19:43） | 一致（实测） |
| R18 | T4：**20:03 启动、K0/K0b 已过、20:05 起训 2000 步**；含评测 **≈22:20** | index / directions / experiments（只写记录） | `.tmp/logs/t4_{k0_smoke,k0,watch,nohup}.log`（20:03–20:05）、`.tmp/logs/t4_train.log`（20:59 到 step 1250、2.61 s/步 ⇒ 训练段 ≈21:35） | 时间线实测；**两个"≈"是线性外推**（页面已写） |
| R19 | 运行时瘦身：模型占进程内存 **1 %**、前端 **99 %**；英文栈 spacy+torch **≈330 MB**、中文字典 **≈270 MB**（82 MB 词典 / 构造后 357 MB）；A 路线 **6392→2433 ms / 953→589 MB / 5 行**；B 路线估 **100–250 MB** | index / directions / reference | `reference/research/product-levers.md §14.1–§14.4`（§14.2 表：`import spacy` 拉进 torch、`misaki.zh` 82 MB、`ZHG2P` 357 MB；§14.3 A 路线读数；§14.4 三路线表） | 一致；**B/C 的内存是量级估计，页面已标"估/未实测"** |
| R20 | 快照 **2026-11-17 21:00（第二十二轮）** 每页 2 处 | 8 页 | 本轮续改（`grep -c` 每页 = 2；旧串 0 命中） | 一致 |

**口径**：`d` 是**两次 run 之间**的 UTMOS 差（judge 用 K1/K2）；`t_noise` 是**单跑对基线**的声调偏差。两者同名不同量，**不许互换**（`eval-power-protocol.md §8.3` + `retrain-variance.md §10.3` 的"该用哪个数"表）。


## 0d. round 22 续记（2026-11-19 10:30）：`results#ship` 三桶锚点图 v1.2 化

用户指出旧图只有 v1.0（v1.1 仅在标题/脚注出现）⇒ 本轮把它升级为「同一把尺子下的 v1.2 学生 vs 教师」，**不是**往旧图塞一个数（柱子全部按 v1.2 重画、坐标重算）。
**全部 v1.2 数字逐字抄自 `baseline/v1.2_manifest.json → metrics.g3`**（同一批 600 句、同一评测集，与 v1.0 旧图同源）；保留率为除式折算（标注"折算"）；v1.0/v1.1 仅作图注对照。

| # | 断言（页面值） | 页 | 出处（文件 + 字段） | 判 |
|---|---|---|---|---|
| R21 | v1.2 UTMOS 学生 zh **3.5709** / en **4.3840** / cs **3.9949** | results#ship 锚点图 + `data-tip` | `metrics.g3.utmos.{zh,en,cs}` | 一致 |
| R22 | v1.2 UTMOS 教师 zh **3.9522** / en **4.5205** / cs **4.2183** | 同上 | `metrics.g3.utmos_teacher.{zh,en,cs}` | 一致 |
| R23 | v1.2 CER 学生 zh **8.44 %** / en **14.58 %** / cs **7.92 %** | 同上 | `metrics.g3.cer_mean.{zh,en,cs}`（manifest 存小数 0.0844 / 0.1458 / 0.0792，页面 ×100 为 %） | 一致 |
| R24 | v1.2 CER 教师 zh **8.84 %** / en **14.60 %** / cs **9.22 %** | 同上 | `metrics.g3.cer_teacher.{zh,en,cs}`（0.0884 / 0.1460 / 0.0922，×100） | 一致 |
| R25 | 教师保留率折算：zh **90.3 %**（3.5709÷3.9522）、en **97.0 %**（4.3840÷4.5205）、cs **94.7 %**（3.9949÷4.2183） | 图注 | **折算，由上表除式得出**（zh 按既定口径取 90.3） | 折算（可复算） |
| R26 | zh 是学生更弱的那一支：学生 3.5709 vs 教师 3.9522，**−0.381**（3.5709 − 3.9522 = −0.3813） | 图注 + `data-tip` | 派生自 R21/R22 | 派生（可复算） |
| R27 | en CER **14.58 %** 仍是 Paraformer-zh 评英文的仪器 artifact；学生 vs 教师相对比较仍成立；**不许写成「英文退化」** | 图上虚线框 + 警示 + `data-tip` | `caveats §7`；14.58 vs 14.60（同一 artifact 带内） | 一致（警示保留） |
| R28 | v1.2 CER 学生好于教师这一条**仅 zh / cs 成立**（zh 8.44<8.84、cs 7.92<9.22；en 14.58<14.60 差 0.02 pp，artifact 带内，不构成"好于"的声称） | 图注 | 由 R23/R24 比较得出 | 一致 |
| R29 | v1.0 / v1.1 对照（**图注脚注级列出，不画柱**）：v1.0 = UTMOS zh 3.72/3.94、en 4.37/4.52、cs 4.05/4.19；CER zh 8.83/8.66、en 14.38/14.60、cs 10.06/12.71（学生/教师）；v1.0 保留率 en 96.6 / cs 96.7 / zh 94.3；v1.1 = 学生 UTMOS zh 3.5860 / cs 4.0033 / en 4.3801、学生 CER zh 8.67 / en 14.17 / cs 7.60、zh 保留率 90.7 %（历史锚点） | 图注 | v1.0 旧图原值（原图未删未动）；v1.1 学生读数来自 `results#v11` 交付口径表与 `baseline/v1.1_manifest.json`（本轮未动） | 一致 |
| R30 | 快照串 **2026-11-19 10:30（第二十二轮续记）** 仅 results.html **2 处**（顶栏 + 页脚） | results.html | 本轮改动；其余 7 页仍为 **2026-11-17 21:00（第二十二轮）** 共 14 处（不在本轮授权范围，未动） | 部分更新（见 HANDOFF §6-11） |
| R31 | 图几何：UTMOS 轴 `h = (v−3.4)×140`、CER 轴 `h = v×11.2`（基线 `y=256`，刻度 3.4/3.8/4.2/4.6 与 0/5/10/15），新柱全部按此反解重算；两幅小图坐标算术核对 **0 重叠** | results#ship | 反解自旧图已知柱（zh 学生 3.72 ⇒ 44.8 = (3.72−3.4)×140；CER 8.83 ⇒ 98.9 = 8.83×11.2） | 派生（可复算） |

**纪律**：v1.2 的唯一主声称仍是「三声读法更准」；自然度在臂间不可排序（±0.05 全局平移），**不给臂排序**；「已贴住教师」只适用于 v1.0 时期，**不许搬进 v1.2 语境**；en CER 不许写成"英文退化"；本节与 `metrics.g3.tone`（legacy 口径）**无涉**，三档仍只认 `onsetw_sensitivity.json` / `v12-release.md §3`。
**保留率 zh 90.3 % 与 v1.1 的 90.7 % 是同一支弱桶**，不许读成"贴住教师"。

## 1. 交付物与版本（证据：`baseline/v1.*_manifest.json`、`models/paradee_zh_en_v1.2/`）

| # | 断言（页面值） | 页 | 证据值 | 判 |
|---|---|---|---|---|
| 1 | v1.2 int8 **8,462,409 B** | index/results/reference | manifest files sha `1edd554d…`，bytes 8,462,409 | 一致 |
| 2 | fp32 **34,779,522 B**（34.78 MB） | results/reference | v12-release §1 | 一致 |
| 3 | config **2,502 B**，sha `dc33abe5…`（与 v1.1 逐字节同） | results/reference | manifest / v12-release §1 | 一致 |
| 4 | int8 sha **`1edd554d…c9a3`** | results/reference | manifest `files[].sha256` | 一致 |
| 5 | v1.0 **8,462,135 B** / v1.1·v1.1.1 **8,462,409 B** | results/reference/index | v1.0 / v1.1 / v1.1.1 manifests | 一致 |
| 6 | 参数 **7.885M**（4.232M + 3.653M） | 全站 | pipeline-anatomy §1 / ROADMAP §8 | 一致 |
| 7 | 体积门 **9 MB 目标 / 10 MB 硬门**，余量 **0.54 / 1.5 MB** | results/background | 9e6−8,462,409=537,591 B；1e7−8,462,409≈1.54 MB | 一致（派生可复算） |
| 8 | 占硬门 **84.6%** / 目标档 **94.0%** | results#budget | 8,462,409/1e7、/9e6 | 一致（派生） |
| 9 | 四版冻结 + **baseline/v1.2_manifest.json**（supersedes v1.1.1） | results/reference | manifest `baseline: v1.2`、`frozen_at 15:04` | 一致 |
| 10 | 金句集 **34 句**（v1.0 交付时 20 句，27 句为 2026-11-15 02:15 加） | results/reference | runtime-contract-audit §11 / AGENTS §5 | 一致 |

## 2. v1.2 读数（证据：`ONSETW_VERDICT.json`、`onsetw_sensitivity.json`、`onsetw_audio.json`、`out/eval/onsetw/report.json`、`verify_onsetw.log`）

| # | 断言 | 页 | 证据值 | 判 |
|---|---|---|---|---|
| 11 | 曲线侧 T4 zh **17.90 → 5.79 %** | 全站 | sensitivity: 0.179 → 0.0579 | 一致 |
| 12 | 曲线侧 T4 cs **15.18 → 8.31 %** | results/directions | 0.1518 → 0.0831 | 一致 |
| 13 | 三档 zh **34.83 / 17.90 / 5.39 → 27.77 / 5.79 / 0.58** | results#v12 | sensitivity v11 / onsetw | 一致 |
| 14 | 三档 cs **26.14 / 15.18 / 7.84 → 25.00 / 8.31 / 4.25** | results#v12 | 同上 | 一致 |
| 15 | 音频侧 T4 zh **2.28 → 0.97 %**、cs **2.82 → 1.85 %** | results/directions | full_audio / onsetw_audio | 一致 |
| 16 | 起音 p50（音频侧）**1.62 → 1.29**；曲线侧 **3.00 → 2.41** | results#v12 | `onsetw_audio.onset_level_p50=1.29`；sensitivity onset 3.00/2.41 | **已修**（原写 1.35，那是候选 C 的音频侧读数） |
| 17 | `low_rate`（曲线侧）**0.4096**；v1.1 同口径未落盘（**0.372 是候选 A**） | results#v12 / reference#g-lowrate | tone_l0v2 low_rate 0.4096；2k 臂 0.372 | **已修**（原把 0.372 写成 v1.1） |
| 18 | CER zh **8.67 → 8.44 %**（−0.23 pp，CI 含 0） | 全站 | g3_v11 0.0867 → manifest 0.0844；配对 −0.23 | 一致 |
| 19 | CER en **14.17 → 14.58 %**（+0.41 pp，CI 含 0） | results | 0.1417 → 0.1458 | 一致 |
| 20 | CER cs **7.60 → 7.92 %**（+0.32 pp，CI 含 0） | results | 0.0760 → 0.0792 | 一致 |
| 21 | 配对 UTMOS zh **−0.0150 [−0.0333,+0.0038]**、en **+0.0039**、cs **−0.0084** | results/directions | ONSETW.measured.utmos_paired_vs_v11 | 一致 |
| 22 | CAM++ **0.9445 / 0.9340 / 0.9429**（门 0.90） | 全站 | measured.campp | 一致 |
| 23 | 说话人比值 **1.019–1.022**（v1.2 三桶 1.0188/1.0196/1.0224） | results#ship | v1.2 manifest `g3.spk_ratio` | **已修**（原写 1.018–1.021） |
| 24 | 金句中文 CER **6.32 %**（金句集 34 句中的 **6 句中文**） | results/experiments | verify_onsetw.log；v12-release §3 的"只有 6 句中文"提示 | **已修标签**（原写"34 句"，会被读成全集中文 CER） |
| 25 | 验收 **6/6 PASS**（对候选目录跑；装入后逐字节相同） | 全站 | `.tmp/logs/verify_onsetw.log` | 一致 |
| 26 | RTF **1T 35.3× / 2T 53.2× / 4T 71.8×**（门径口径） | 全站 | `baseline/v1.2_manifest.json.metrics.rtf`；`rtf_v12_b.log` | 一致 |
| 27 | RTF 历史读数 **34.7/50.7（15:04 验收）**、**34.3/49.8（02:00）** 只作记录；"不同时点不混用" | results/reference | verify_v12_installed.log / verify_onsetw.log | 一致 |
| 28 | 同会话 A/B/A/B：v1.1 **35.1/53.3** vs v1.2 **35.2/52.8**，比 **1.004/0.991**，散布 **1.1 %/1.9 %** | results/reference | `rtf_pair/A_r*.json`、`B_r*.json`；v12-release §3 | 一致 |
| 29 | DTW **1.0289**（v1.1 1.0198，+0.009 ≪ 底噪 0.12） | results | manifest `g3.dtw_l1` | 一致 |
| 30 | v1.1 的 UTMOS trade-off **−0.1318 [−0.161,−0.103]** | results/reference | v1.1 vs v1.0 manifests（3.5860 vs 3.7178） | 一致 |

## 3. 三种形态与耳朵（证据：`V7_VERDICT.json`、`paired_2k.json`、`PROBE_VERDICT.json`、`out/listen/*/PACK.md`、`v12-candidate.md §10`）

| # | 断言 | 页 | 证据值 | 判 |
|---|---|---|---|---|
| 31 | 候选 A：曲线侧 **7.36 %**、音频侧 **1.29 %**、UTMOS **−0.0142**、金句 **6.83 %** | results/directions | PROBE_VERDICT / audio_tone_check.log / paired_2k / verify_v12b.log | 一致 |
| 32 | 候选 C：UTMOS **+0.0207 [+0.0006,+0.0406]**、曲线侧 **5.94 %**、音频侧 **1.12 %**、金句 **6.92 %**、RTF **35.0/51.6** | results/directions/experiments | V7_VERDICT.json + verify_artifact.log:354–380 | 一致 |
| 33 | `zh_094` 的"二"跨臂 F0 delta：A −73 / **B −101** / v4 +87 / v6 −71 / **C +11.5** 音分；渲染音频 teacher +60 / v1.1 −30 / C +128 | results/experiments | v12-candidate §10.2/§10.4 | 一致 |
| 34 | 耳朵 **三包 24 句、0 句更差**；最近一包 **好 2–3 / 平 5–6 / 差 0**；预注册 **≥6/8 未达到**；该包合计只改 **13 个音节** | 全站 | `a1p_*` PACK.md、v12-candidate §10.7 | 一致 |
| 35 | 8 句门测不出单音节级改动：**8 句合计 13 音节（5 句×2 + 3 句×1）** | experiments/reference | v12-candidate §10.7 PACK 第 3 行 | 一致 |

## 4. 边界层与 D（证据：`V7B_VERDICT.json`、`v7b_mech.json`、`duration-survey.md §11/§11.1`、`V3B1_VERDICT.json`、`V3B1_PROBE_VERDICT.json`）

| # | 断言 | 页 | 证据值 | 判 |
|---|---|---|---|---|
| 36 | 边界层三门：UTMOS **+0.0596 [+0.0399,+0.0795]**（128/72）、CER **−0.193 pp**、语速比 **0.9905** | experiments/directions | V7B_VERDICT | 一致 |
| 37 | 机制读数 **1.333**（96 % 句变长）、`frames_added=0` | experiments | v7b_mech / V7B | 一致 |
| 38 | 机制被推翻：ρ **+0.0515 [−0.0867,+0.1892]**（p≈0.47）、四桶 **+0.0603/+0.0320/+0.0673/+0.0786**（不单调）、未拉长 8 句 **+0.0667**、ρ(Δ, v1.1) **−0.2617**（p=1.8e-4）、最好 25 % **−0.0085** | experiments/index/reference | duration-survey §11.1 | 一致 |
| 39 | 换剂量口径：正文时长 Δ ρ **+0.0525**、文本侧发声帧 Δ ρ **−0.0012** | experiments | 同上 | 一致 |
| 40 | 语料门逐调 **1.429/1.429/1.429/1.333/1.75**、pooled **1.429**、12000 行动 **11997**；解码器门 **+30.3 %**、**20/20** | experiments | REPAIR_V7B_OK / v7b 文档 | 一致 |
| 41 | D 三门：UTMOS **+0.0365 [+0.0157,+0.0574]**、CER **−0.107 pp**、语速比 **0.9905**、机制 **1.34×** | results/index/directions | V3B1_VERDICT（自判 + 独立判官一致） | 一致 |
| 42 | D 逐轴：曲线侧 zh **7.55 vs 5.79**、cs **10.14 vs 8.31**（span −1 **反向 +1.68 pp**）、音频侧 **1.66 / 2.19 vs 0.97 / 1.85**、`low_rate` **0.3608 vs 0.4096**、CER zh **−0.11 vs −0.23 pp** / cs **+0.63 vs +0.32 pp** | results#d-vs-b | V3B1_VERDICT.report_only + §11.1 | 一致 |
| 43 | D 的 UTMOS 高出 **0.0515**（= 0.0365 −(−0.0150)），落在 **±0.05 不可排序**带内 | results/index/directions/experiments | 算术 + utmos-is-a-global-shift.md | 一致（派生） |
| 44 | D 判决时间 **15:24**、训练完成 **14:59**、2000/2000 步 | 全站 | V3B1_VERDICT / v3b1_train.log | 一致 |

## 5. 判断口径（证据：`utmos-is-a-global-shift.md`、`retrain-variance.md`、`baseline/v1.2_manifest.json`）

| # | 断言 | 页 | 证据值 | 判 |
|---|---|---|---|---|
| 45 | 六臂 ρ **−0.16…−0.29**；最差四分位 **+0.056…+0.102** | experiments/reference | 六臂表 −0.156/−0.277/−0.244/−0.292/−0.234/−0.262；+0.0117…+0.1034、差 +0.056…+0.102 | 一致 |
| 46 | 六臂逐臂值（平均 Δ / Q1 / Q4 / ρ） | experiments F6 | 文档结论表逐项 | 一致（生成图 `SHIFT` 与文档表同源） |
| 47 | 重训方差：**无种子**（`train_text.py:580` `random.sample`、dropout）、未种子 ×2 分叉 **max\|Δw\| 5.7e-5**、种上 ×2 逐位相同、评测侧 **600/600 全等**、外推 ≈1e-3 | experiments/reference/index | retrain-variance.md §2–§4、`repcheck_shas.json` | 一致 |
| 48 | 地板：UTMOS 均值 **±0.011**、单句 σ **≈0.036**、DTW **0.12**、CER **±0.3 pp/100 句**；n=200 的 **MDE≈0.028** | experiments/reference/results | caveats / eval-power-protocol | 一致 |
| 49 | 劣化门 **δ=0.030**；增益门 **+0.011 且 CI_lo>0** | 全站 | AGENTS §6.4 / ROADMAP | 一致 |
| 50 | 门径 RTF 门 **25× / 40×**；G-D 门槛 **30× / 48×**（v1.0 35.7× 的 84 %） | results/index | AGENTS / ROADMAP §4 | 一致 |

## 6. 计数与结构（证据：生成物 + 页面自身）

| # | 断言 | 页 | 证据 | 判 |
|---|---|---|---|---|
| 51 | **32 个术语** | reference（toc/h2）+ index 地图 | 页内 `class="g" id=` 计数 = 32 | **已修**（index 曾写 26） |
| 52 | **15 条研究线** | directions/index | `directions` 泳道 `.row` 计数 = 15 | 一致 |
| 53 | **22 条「不要重做」**（19 有实测 + 1 UNKNOWN + 1 历史 + 1 未跑） | experiments#dead；index 快捷入口 | 表内 22 行，状态分布 19/1/1/1 | **已修**（index 曾写 21） |
| 54 | 分析段"**两行已进交付 + 一行研究收益**"；关线 **7 行 / 9 条**（原"8 条"漏了推理期拉伸） | directions leadconc | 泳道行状态统计 | **已修**（原写"三行已进交付"、"8 条"） |
| 55 | **8 页**、零外链、8 页快照 **2026-11-17 14:40（第二十一轮同步）** | 全站/README | 8 个 html + grep 无 http | 一致 |
| 56 | 看板 **20 个 run / 1718 点 / 16:40**（含空臂 rep1 running、rep2 与 T4 queued） | dashboard/index/reference | `assets/data.js` meta + runs | **已修**（原 17/1704/15:03；本轮新增 3 个状态行后重生成） |
| 57 | 17 个 run 的说法已全部移除 | 全站 | grep `17 个 run` | 一致 |

## 7. 历史读数抽样（v1.0/v1.1 时代；证据为 manifest + 旧报告 + research）

| # | 断言 | 页 | 证据 | 判 |
|---|---|---|---|---|
| 58 | v1.0 UTMOS 3.72/4.37/4.05、教师 3.94/4.52/4.19；CER 8.83/10.06/14.38（教师 8.66/12.71/14.60） | results#ship 图 | v1.0 manifest g3 + out/eval/g3/report.json | 一致 |
| 59 | v1.1 G3：CER 8.67/14.17/7.60、UTMOS 3.5860/4.3801/4.0033、CAM++ 0.9493、DTW 1.0198 | results#v11 | out/eval/g3_v11/report.json、v1.1 manifest | 一致 |
| 60 | v1.1 RTF **34.6 / 52.5**（4T 68.5） | results/background | v1.1 manifest `metrics.rtf` | 一致 |
| 61 | 教师 **81,810,022** 参数 / 解码器 **53.31M** / 论文 int8 **9.17 MB** / 单线程 **24–26×** | background | pipeline-anatomy / kokoro-zh | 一致 |
| 62 | 语料 **24,022 行 / 45.46 h**；RTF 语料 **23.9 h / 2.6 h / 16 h / 8 h** 等分项 | pipeline/background | v1.0 manifest provenance / ROADMAP §8 | 一致 |
| 63 | **10 条候选 9 条判不做**；θ* **1.22 半音**；cs 台阶 **252.5→411.3 音分（+61 %）** | directions/experiments | next-defect-survey §1–§3 | 一致 |
| 64 | 声调仪器摆幅 **29.4 / 30.9 pp**；span 三档数值 | results#caliber3 | judge_sensitivity / full_sensitivity | 一致 |
| 65 | 8k 满臂 **−0.0363**、T4 **5.81 %**、CER **8.61 %**；摆幅 **29.1 pp** | experiments | FULL_ARM_VERDICT / full_sensitivity（29.87−0.73=29.14） | 一致（派生） |
| 66 | v6 **+0.0517 [+0.0336,+0.0699]**、cs **+0.0226**、T4 中性、1.43 剂量与 p50 **1.125** | experiments/directions | V6_VERDICT / duration-survey §2 | 一致 |
| 67 | 推理期拉伸 **−0.369 [−0.412,−0.327]**、安慰剂 **−0.986**、整句 **−0.284**、均匀 **−0.097** | experiments | stretch_probe | 一致 |
| 68 | P-R0 **+0.0218**、**400 步**饱和、可动空间 ≈**0.02** | experiments/directions | plateau §9 | 一致 |
| 69 | GAN 1k→3k **+0.0677 [+0.052,+0.083]**、cs **+0.0450** | directions/pipeline/dashboard | adversarial-budget | 一致 |
| 70 | TiTL 拆账 **+0.096 = +0.001 / +0.043 / +0.053**；教师重渲染 **1.24**；**4.37→4.47**；**50 min** | directions/experiments | titl-stage1-rerender / stage1-plan | 一致 |
| 71 | 量化：int8 **−0.0126**、int4 **−0.2467**、fp16 混精 **−0.0115**、**4.95 MB / 17.70 MB / 9.431 MB** | experiments/results | quantization-audit / int4-capacity §6–8 | 一致 |
| 72 | 邻域/容量：G 80→160 **+21.5 % FLOP**、D1 **−0.1306**、加宽 head **+11–12 % FLOP**、余量 ≈11 % | experiments | dilation-rf / int4-capacity | 一致 |
| 73 | 读数旧判据：读音上界 **0.15–0.18 pp**、补丁覆盖 **98 %**、够不着 **67 %**、`tone_sandhi` 31→1、准确率 **76.89→95.15 %** | experiments/reference/directions | reading-prize / v111-release | 一致 |
| 74 | 8 句 vs 600 句三次反向；8 句 `dtw_l1` 0.7884→0.7426 等 | experiments/README | AGENTS §8.2 | 一致 |
| 75 | 蒸馏"8 类仪器/口径问题"、声调 8.6 %→1.36 % | background | caveats / silent-pass-audit | 一致 |

## 8. 已修清单（11 条新发现 + 1 条 21b 复核；逐条对应页面与证据）

| # | 页 | 改前 → 改后 | 依据 |
|---|---|---|---|
| 1 | `results#v12` | 起音 p50 v1.2 **1.35 → 1.29**（并在行内分出曲线侧 3.00→2.41） | `onsetw_audio.onset_level_p50=1.29`；1.35 是候选 C（`v7_audio`） |
| 2 | `results#v12` | `low_rate` 行的 v1.1 **0.372 → "—（同口径未落盘；0.372 是候选 A 的）"** | `onsetw_tone_l0v2` 只有 B=0.4096 与 A=0.372；v1.1 low_rate 未落盘（术语表原文即"未知口径不引用"） |
| 3 | `results#ship` | 说话人比值 **1.018–1.021 → 1.019–1.022**（并给出三桶精确值） | `v1.2 manifest g3.spk_ratio = 1.0188/1.0196/1.0224` |
| 4 | `results#v12` | 金句中文 CER 标签 **"（34 句）" → "（金句集 34 句中的 6 句中文）"** | `v12-release §3`："该门只有 6 句中文，一个字≈2 pp，只作旁证" |
| 5 | `index` 快捷入口 | 「不要重做」**21 条 → 22 条** | `experiments#dead` 表 22 行（19+1+1+1） |
| 6 | `index` 站点地图 | 术语 **26 个 → 32 个** | `reference#glossary` 32 个 `id="g-*"` |
| 7 | `directions` leadconc | "**三行已进交付**" → "**两行已进交付 + 一行研究收益**"（v6 未单独发布） | 泳道状态：v1.2 已发布、B1 已发版；v6 仅研究臂 |
| 8 | `directions` leadconc | 关线 **"7 行 / 按条目数 8 条" → "7 行 / 9 条"**（原文漏了"推理期时长拉伸"） | 泳道关线行 7 行、条目 9 条 |
| 9 | `dashboard` 顶栏/正文/页脚 + `index`/`reference` | 看板 **17 run / 1704 点 / 15:03 → 20 run / 1718 点 / 16:40** | `assets/data.js` meta（本轮新增空臂 rep1/rep2、T4 三个状态行后重生成） |
| 10 | `index` 站点地图 | "含**在跑的** v1.3 候选" → "含**训练中的空臂 rep1** 与排队的 rep2 / T4" | D 已判（不替换），空臂 rep1 才是 running |
| 11 | `dashboard`/`reference` maintain | "v1.3 候选（done，**判决未出**）" → "已判（WIN 但不替换）" | `V3B1_VERDICT.json` 15:24 |
| 12 | `results#v12` 与全站 RTF | v1.2 的 RTF 由 02:00 验收读数 **34.3/49.8 → 门径口径 35.3/53.2（+4T 71.8）**，并写死"不同时点不混用"（本轮第 21b 已做，本表复核确认） | `baseline/v1.2_manifest.json.metrics.rtf` + `rtf_pair/*.json` |

## 9. 无出处项

**0 条**。两个 commit 短哈希（`544774a` / `61385a1`）与两个派生量（`29.1 pp` 摆幅、`118 %` G-D 比值）不属"数字型断言"，已按派生处理并在本表 §7 注明算法。

## 10. 复核命令

```bash
cd /Users/greener/project/paradee-zh
python3 reference/pipeline-deck/tools/build_data.py      # runs=20 points=1718
python3 reference/pipeline-deck/tools/build_figures.py   # 9 臂 / 18 行 + F6
ls -la reference/pipeline-deck/assets/{data.js,fig_forest.svg,fig_shift.svg}
# 逐项证据
python3 - <<'EOF'
import json
for p in ('baseline/v1.2_manifest.json',
          '.tmp/bench/night/ONSETW_VERDICT.json',
          '.tmp/bench/night/onsetw_audio.json',
          '.tmp/bench/night/onsetw_sensitivity.json',
          '.tmp/bench/v2/onsetw_tone_l0v2.json',
          '.tmp/bench/night/V3B1_VERDICT.json',
          '.tmp/bench/night/V7B_VERDICT.json'):
    print(p, 'OK' if json.load(open(p)) else 'EMPTY')
EOF
```

## §0c 第二十二轮评审续记（2026-11-18 10:20，T4 落盘后回填）

| # | 数字 / 断言 | 出处 | 核实 |
|---|---|---|---|
| T1 | T4 判决 = **WIN**（G1 Δ +0.0224 [+0.0057, +0.0397]，CI_lo>0；G2 劣化过；guard CER +0.108 pp；en/cs UTMOS −0.0048/−0.0186；slow_p50 1.375） | `.tmp/bench/night/T4_VERDICT.json`（21:49）· `duration-survey.md §12` | ✓ |
| T2 | T4 的三档口径（补跑）：zh **34.74 / 18.07 / 5.90** vs v1.1 34.83/17.90/5.39；cs **27.87 / 15.72 / 9.50** vs 26.14/15.18/7.84 | `.tmp/bench/v2/tonerep_t4_sens.json`（2026-11-18 10:00 直跑，因 `t4_probe.sh` 传 f0 重复 flag ⇒ KeyError；工具自身正常）· `duration-survey.md §12.1` | ✓ |
| T3 | 三档全部同向 ⇒ **T4 慢化对三声判错率的作用 = 0**；"时间基不是 v6 收益充分解释"进一步坐实 | 同上 | ✓ |
| T4 | 音频侧 T4：zh 2.28→**2.76 %**（升）、cs 2.82→**2.46 %**（降）——慢化没有把音频侧也压下去 | `T4_VERDICT.json` `audio_side_tones` | ✓ |
| T5 | 剂量读数 `slow_p50` **1.375**、`frame_share` **0.0423**、`dose_cents_mean` **18.2 ¢**（γ=1.43，只在 T4 音节） | `.tmp/bench/night/T4_VERDICT.json` `mechanism`；`data/teacher_t4/REPAIR_SUMMARY_T4.json` | ✓ |
| T6 | 记录而非交付：UTMOS 臂间不可排序 ⇒ +0.0224 不用于任何发布依据（用户 2026-11-17 17:20 定） | `T4_READING_RULE.md §7`（17/18 章节的用户决定）；`duration-survey.md §12` | ✓ |

**结论**：本轮新增的 T4 读数全部来自 `.tmp/bench/night/` 与 `.tmp/bench/v2/` 的落盘 JSON；没有一处是估算。页面改动仅限"T4 在训→已跑完"的状态行（dashboard ×2、index ×2、directions ×1）。
