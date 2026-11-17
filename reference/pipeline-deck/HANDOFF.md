# HANDOFF — pipeline-deck（第二十一轮：v1.2 发布同步 · 边界层机制更正 · 两条判断口径 · 两张生成图）

> 给接手 agent：本文件只记「deck」这件事的**已交付状态、口径纪律、下一步**。**只改 `reference/pipeline-deck/`，不 commit（root 统一提交）。**
> 快照：**2026-11-17 14:40（第二十一轮同步）**，8 页页脚/顶栏全部是本时间戳（grep `14:40（第二十一轮同步）` 每页应命中 2 次）。
> 证据基准：`reference/research/v12-candidate.md §10.6–§10.7`、`utmos-is-a-global-shift.md`、`retrain-variance.md`、`duration-survey.md §11/§11.1`、
> `.tmp/bench/night/{V7B_VERDICT.json,ONSETW_VERDICT.json,D_VS_B_DOMINANCE.md,release_note_B.txt}`、`.tmp/logs/{release_v12*.log,verify_onsetw.log,v3b1_train.log}`、
> `models/paradee_zh_en_v1.2/`、`out/candidates/v1.2{,_onsetw,_v7}/`。**未改** README.md / ROADMAP.md / CHANGELOG.md / `reference/research/` 的任何文件。

## 0. 当前状态（一句话）

**v1.2 已发布**（`models/paradee_zh_en_v1.2/`，2026-11-17；**只换文本端权重**，解码器/音色/体积/前端开关与 v1.1 相同）：
三声被判成四声的比例 zh **17.90 % → 5.79 %**（音频侧 2.28 % → 0.97 %）、中文 CER **8.44 %**、音色 0.9445、验收 **6/6**、体积 **8,462,409 B**。
发布的是「**三声读法更准**」，**不是「更好听」**（预注册 ≥6/8 可听性判据实测 2–3/8，未达到；三包 24 句 **0 句更差**）。
同轮钉死两条判断口径：**自然度在臂间不可排序**（±0.05 是全局平移）、**重训方差未测**（训练脚本无种子）⇒ 选型只按「声调 + CER + 耳朵」。
**v1.3 候选（D = v3 语料 + 边界层）已判：WIN，但按预注册五条不替换 v1.2**（15:24，自判 + 独立判官一致）：三门全过（zh 自然度 +0.0365 [+0.0157,+0.0574]、CER −0.107 pp、语速 0.9905、机制读数 1.34×），但**第 2 条（两口径都不差于 B）失败**（曲线侧 7.55 % vs 5.79 %、音频侧 1.66 % vs 0.97 %）⇒ **留档为 v1.3 候选**。**RTF 已统一为门径口径 1T 35.3× / 2T 53.2× / 4T 71.8×**（`baseline/v1.2_manifest.json` 的 `metrics.rtf`）。


## 0b. round 21b 回填（2026-11-17 15:45，同一快照的增量）

1. **候选 D 判决回填**（`V3B1_VERDICT.json` / `V3B1_PROBE_VERDICT.json`，15:24）：**WIN 但不替换 v1.2**。
   三门全过（zh 配对自然度 **+0.0365 [+0.0157,+0.0574]**、zh CER **−0.107 pp**、语速比 **0.9905**、机制读数渲染端末音节浊音段 **1.34×**），
   但**预注册第 2 条失败**：曲线侧 T4 zh **7.55 % vs B 5.79 %**、cs **10.14 % vs 8.31 %**（且 D 的 cs 在 span −1 **反向 +1.68 pp**）、
   音频侧 **1.66 % vs 0.97 %**、cs CER **+0.63 pp vs +0.32 pp** ⇒ **v1.2 保持，D 留档为 v1.3 候选**。
   它比 v1.2 高的自然度差 **0.0515** 正好落在"±0.05 不可排序"带内 ⇒ **不能仅凭 UTMOS 为它再发一版**。
   回填位置：`index#now` 第 4 卡 + 30 秒版；`results#v12` 的候选卡 + **新增 `results#d-vs-b` 逐轴对照表**；`experiments#b1` 去向段、`#path`（节点改橙色 `!`："D WIN·不替换"）、`#log` round21；
   `directions` 泳道 D 行 + `#nextsteps` + 候选卡；`dashboard` 快照说明；`reference#sources`（E 组新增 v12-release / §11 / RTF 口径行）。
   森林图同步加**第九臂 D**（`V3B1_VERDICT.json`）⇒ 18 行。
2. **RTF 改门径口径**：全站 v1.2 的 RTF 由 02:00 验收读数 **34.3×/49.8×** 改为 **1T 35.3× / 2T 53.2× / 4T 71.8×**（`baseline/v1.2_manifest.json` 的 `metrics.rtf`），
   并写死"**不同时点的 RTF 不混用**"：`verify_artifact` 15:04 读 34.7×/50.7×、02:00 读 34.3×/49.8× 只作历史记录；
   同会话 **A/B/A/B** 交替 v1.1 **35.1×/53.3×** vs v1.2 **35.2×/52.8×**（比 1.004 / 0.991，会话内散布 1.1 % / 1.9 % ＞差）⇒ **无回退**。
   改动位置：`index` 数字卡、`results#ship` 卡、`results#candidates`（B 行）、`results#eval` 四臂表、`results#gates` 的 G-D 仪表（35.3/30 = 118 %）、`reference#sources` 与口径提醒、本文件 §3。
3. **三处"待回填"全部消掉**：`index`「待回填：v1.3 候选」→「已判：v1.3 候选（D）WIN 但不替换」；`dashboard`「判决 15:27 落盘、本页尚未回填」→「判决已落盘：WIN 但按预注册不替换」；`directions` 泳道 D 行「训完·待回填」→「已判 WIN·不替换」。
4. **口径纠错（写进页面）**：**机制读数成立（渲染端确实变长 1.34×）≠ 机制解释成立**——独立判官那行"收益可记在 final lengthening 名下"是脚本旧措辞，
   剂量-收益关系已被 `duration-survey §11.1` 证否；页面只写"机制读数成立、解释不成立"。D 的 cs 在 span −1 反向 ⇒ 同样**不许单引 span 0**。

## 0c. round 21c 数值自审（2026-11-17 17:00）

**唯一交付物 = `NUMBERS-AUDIT.md`**（同目录）：8 页共 **945 个去重数字型断言**，逐个追到证据；**无出处 0 条**；人工语义核对 **118 条**，发现并修掉 **12 处**：
- **数值/口径 4 条**：v1.2 起音 p50 误用候选 C 的 1.35（→**音频侧 1.29**，并分出曲线侧 3.00→2.41）；`low_rate` 行误把候选 A 的 0.372 当成 v1.1（→**"—（未落盘）"**，v1.2 = 0.4096）；说话人比值 1.018–1.021 与 v1.2 manifest **1.0188/1.0196/1.0224** 不符（→**1.019–1.022**）；金句中文 CER 标签"（34 句）"会读成全集（→**"34 句中的 6 句中文"**，v12-release §3 明确"一个字≈2 pp"）。
- **计数/口径 4 条**：`index` 快捷入口 21 条→**22 条**；`index` 站点地图 26 个术语→**32 个**；`directions` "三行已进交付"→**两行已交付 + 一行研究收益**（v6 未单独发布）；关线"7 行 / 8 条"→**7 行 / 9 条**（原文漏了"推理期时长拉伸"）。
- **状态/快照 4 条**：看板 17 run/1704 点/15:03 → **20 run/1718 点/16:40**（新增空臂 rep1/rep2、T4 三个状态行后重生成）；`index` 地图"在跑的 v1.3 候选"→**已判不替换**；`dashboard`/`reference` 的"判决未出"→**已判（WIN 但不替换）**；RTF 复核确认全站只认门径口径 **35.3/53.2/71.8**（34.7/50.7、34.3/49.8 只作历史）。

**顺手做的两件小事**：
1. **`assets/data.js` 加 3 条状态**（只加状态、不编读数）：空臂 **rep1**（`.tmp/logs/null2000_rep1_train.log`，running）、空臂 **rep2**（`.tmp/logs/null2000_rep2_train.log`，queued）、**T4**（`.tmp/logs/t4_probe.log` 尚无新产物，queued）；`site.js` 新增 `queued → 「排队」` 渲染；`build_data.py` 的 status 白名单相应扩展（`queued` 不算 nodata）。
2. **`NUMBERS-AUDIT.md`** 进 deck 目录（不是第 9 个页面、不加导航），只作接手指南里的对账底稿。

**下一轮注意**：空臂 rep1 约 **17:39** 训完、rep2 约 **19:14**、链 DONE 后 T4 才起跑（`t4_watch.sh`）——**回填时先看 `null_arm.log` 的 `DONE` 行**，再看 `V*_VERDICT`；`data.js` 里 queued 的两个 run 在它们真正开跑前**不该有曲线**。

## 0d. round 21d 内容补充（2026-11-17 17:30）

**新增 `experiments#audibility`（在 `#method` 之后）**，把 `reference/research/audibility-thresholds.md` 讲成三件事 + 两张表 + 一张生成图：
1. **（round 21e 已撤回）当时把这条当成"耳朵分辨率"的具体数值**；保留的结论：候选 C 的 +0.0207 被听成 **1 好 / 6 平 / 1 差**（混合结果），以及 **0.05 从未被耳测过**（v6 +0.0517 / 边界层 +0.0596 / D +0.0365 都没有听音记录）。
2. **三声修复为什么听不出来**：起音 +60¢ 对"语流音高移动分辨 &lt;400¢" = **0.15–0.4×**；且"三声起音该抬多少音分"文献里没有一手数字。
3. **听音要多少句**：否决式表（n=8/24/60/100 × 0/1/2 句差的上界；**0/24 ⇒ 11.7 %**、0/60 ⇒ 4.9 %）＋证明式表（n=24/40/60/100 × 判据/下界/功效；**n≈100** 才有 80 % 功效检出 25 % 偏好；**8 句需真实偏好率 89.6 %**）＋三条选句/剂量规则＋仪器前置。
   - **F7 生成图**：`tools/build_figures.py` 新增 `build_audib()`，数据来自 `audibility-thresholds.md` 的阈值/剂量表，写 `assets/fig_audib.svg` 并 inline 到 `<!-- BEGIN/END fig:audib -->`；图下"读数摘要"同样由生成器写（4 行：三声音高 0.15–0.4×、T4 局部 2.9–5.5×、T4 整句 0.92×、其它办法 0–2.4×）。
   - 术语：`reference#g-audib`（可听性阈值）、`#g-ear`（0.02 分档 / 不稳定可辨；round 21e 改名）新增；`#g-veto` 由"否决式耳测"扩写为**否决式听音测试**（保留 id，补 n/上界规则）⇒ 术语表 **32 → 34 词**；出处表加 `audibility-thresholds.md` 一行。
**`directions#nextsteps` 新增一行**：**停止改进音质**——理由一句话（剩余办法预期收益是耳朵分辨率的 0–2.4 倍；再打一发拿到"可交付更好听"概率中位 ≈5 %、最乐观 ≈30 %），T4 只作归因。
⚠️ 口径更新：派活时要求标"root 建议、等用户拍板"，但 **AGENTS §8 / ROADMAP 决策 #17 已更新为"2026-11-17 17:20 用户批准先暂停改音质"** ⇒ 页面按**最新证据**写"已获用户批准（root 16:40 首提），可随时重开；重开条件 = 预期可听幅度 ≥1.5× 阈值 + n=60 否决式听测"。
**`results#v12` 与 `#ship` 各补一句**："24 句 0 句更差"的准确含义 = **劣化率 95 % 上界 11.7 %**，不是"没有劣化"；要写"劣化率 &lt;5 %"需 n=60 且 0–1 句差。
**`dashboard` 快照**按最新 `data.js` 更新为 **20 run / 1735 点 / 17:23**（空臂 rep1 已到 step 1550，rep2/T4 排队）；**`index` 的"下一步"三句**按"质线收口已获批 + 空臂在跑 + 等用户 cs 取舍"重写，并加"可听性阈值"快捷入口。

## 0e. round 21e 更正（2026-11-17 17:45）：撤掉「耳朵分辨率」的具体数值声称

**为什么要撤**：round 21d 把候选 C 的 1 好 / 6 平 / 1 差写成了"耳朵分辨率"的一个具体数值。按精确二项（Clopper-Pearson），
判"更好"1/8 的 95 % CI 是 **[0.3 %, 52.7 %]**、判"更差"同样 ⇒ 8 句**既排除不了"五成更好"也排除不了"五成更差"**；
这个样本只能支持一句：**0.02 分这一档不是稳定可辨的**。权威更正见 `reference/research/audibility-thresholds.md §2.1`。

**改了哪里**：
1. **全站说法**：`experiments#audibility` 标题/首段/勘误框、`index` 的"下一步"、`directions#nextsteps` 的理由句、`reference#g-ear` 与出处表、`README` 纪律第 11 条，全部改为
   **「0.02 分档：混合结果（1 好 / 6 平 / 1 差，8 句 CI 宽到 [0.3 %, 52.7 %]）/ 不稳定可辨」**；数字 **0.0207 本身保留**。
   `#audibility` 里新增一段**勘误**（写明"曾写成分辨率数值 = 过度声称"并链 §2.1）。
2. **F7 条形图**：`tools/build_figures.py` 的 `AUDIB` 第 4 行标签从"÷ 分辨率"改成"**÷ 已测到的 0.02 分档**"；**比值全部不动**（0.15–0.4× / 2.9–5.5× / 0.92× / 0–2.4×），重新生成 `assets/fig_audib.svg` 并目检。
3. **`reference#g-ear` 改名**：`0.02 分档 / 不稳定可辨`（不再叫"耳朵分辨率"）；术语总数仍 34。
4. **结论不变**：音质线仍"已获用户批准暂停"；关线理由按 §2.1 的三条重述（文献阈值最硬：60¢ = 0.15–0.4×、句子级 +4.61 % = 0.92×；经验：32 句无稳定偏好、0/24 只界到 11.7 %；性价比：预期 ≤0.05 分与 0.02 档同档）。
5. **给下一轮的句法**：**禁止**出现"耳朵分辨率 = 某个数"；要引就用"**0.02 分档是混合结果 / 不稳定可辨**（n=8，CI [0.3 %, 52.7 %]）"。

## 1. 这一轮改了什么（逐页一句话）

| 页 | 改了什么 |
|---|---|
| `index.html` | 30 秒版改成 v1.2 已发布 +「只敢说更准」；`#now` 四卡全换（v1.2 发布 / 耳朵三包记分 / 边界层 WIN 但机制不成立 / **D 判 WIN 但不替换**）；数字卡换成 8,462,409 B / 三声 17.90→5.79 / **RTF 35.3×·53.2×（4T 71.8×）** / **±0.05 全局平移**；站点地图与快捷入口的「14 条线」改 15 条。 |
| `results.html` | **顺手修掉一个旧渲染 bug**：预算图两个 `data-tip` 属性里含 ASCII 双引号（`即"上半身"`）会提前关闭属性 ⇒ 整张 SVG 被拆成一行乱字（HEAD 就有，之前没人对着图看）。改成 `&quot;`；新增 **`#v12`** 节（v1.2 全套读数表 + 耳朵记分 + 「更好听/更准」两条声称拆分 + 下一版候选五条判据 + 四条不声称）；`#candidates` 重写成 **三种形态最终去向**（B=发布 / A=留档 / C=留档且被耳朵否决）；**`#d-vs-b` 逐轴对照表**（B vs D，六行，判"不替换"的依据）；`#ship` 换成四版冻结 + v1.2 数字卡（RTF 门径口径）；四臂表头改成"上一版/留档/（= v1.2）"。 |
| `experiments.html` | `#b1` **整节重写**：三门全过 = WIN + **机制被推翻**（剂量 ρ、未拉长 8 句、真正相关的是"原来多差"）+ 语料门/解码器门 + 去向（并进 v1.3 候选）+ "下一步做空臂"；`#method` 新增 **④ 全局平移 / ⑤ 重训方差** 两块证据 + **F6 生成图**；`#forest` 改成 **9 臂**（加边界层 + D）、prose 去掉手写数字改指生成读数；`#q-tone` 人耳卡换成三包记分；`#q-natural` 的 v6 卡加"不可当机制证据"；`#v7` 卡补"留档 + B 已发版"；`#path` 主机点改"v1.2 已发布"、⑤ 加权节点改"= v1.2"、⑥ 边界层改"✓（机制否）"、⑨ 队列新增"D（v1.3 候选）判 WIN 但不替换"（橙色 `!`，节点文案 `D WIN·不替换`）；`#log` 新增 **`#round21`**。 |
| `directions.html` | leadconc 改 15 条线/三行已进交付；泳道：声调行→"已发布 = v1.2"、v7 行→"耳朵否决·留档"、边界层行→"有收益（机制不成立）"、**新增 v1.3 候选行（已判 WIN·不替换）**；`#nextsteps` 三句话重写（四版冻结 / 本轮三条改判 / 已判不替换+未跑+等用户）。 |
| `reference.html` | 术语表 27→**32 词**（新增 `#g-global` 全局平移、`#g-var` 重训方差/种子、`#g-veto` 否决式耳测、`#g-swap` 替换判据五条、`#g-twin` 同名不同量）；出处表新增 **E 组（判断口径与发版）5 行**、更新 v12-candidate / 看板 / 试听包 / 边界层 4 行；takeaway 三张卡改 v1.2 + 全局平移 + "赢了也要问机制"；口径提醒补两条。 |
| `dashboard.html` | 顶栏/正文/页脚快照改 **20 run / 1735 点 / 17:23**；唯一「训练中」= **空臂 rep1**（step 1550），空臂 rep2 与 T4 显示「排队」；v1.3 候选（D）已判 WIN 但不替换。 | |
| `pipeline.html` / `background.html` | 只改时间戳（正文未动）。 |
| `tools/build_figures.py` | 加**第八臂（边界层，读 `V7B_VERDICT.json`）**、生成**森林图读数摘要**（写进 BEGIN/END 之间，杜绝手写）、新增 **F6 全局平移图**（`SHIFT` 数据表 + 生成式读数摘要 + `assets/fig_shift.svg`）；`inline()` 的 marker 正则改成不要求换行的写法。 |
| `tools/build_data.py` | RUNS 加五行：`v7b`（done）、`v3b1`（done，已判）、`null1`（running）、`null2`/`t4q`（queued）；`site.js` 支持 `queued` 状态渲染；重生成 `assets/data.js` = **20 run / 1718 点 / 16:40**。 |
| `README.md`（deck 自己的） | 快照/目录树/§3 图清单（+F6）/§4 两个生成器（含"读数摘要也是生成物"）/§5 刷新流程/§6 新增第 9、10 条纪律/§9 历史指针。 |

**没碰**：`BEGIN/END fig:forest` 之外的森林图 SVG（由生成器写）、`ROUND18-PLAN.md`、任何 `reference/research/`、仓库其它目录。

## 2. 每页唯一职责（新增内容前先查这张表，写第二遍就是 bug）

| 页 | 唯一职责 | 这轮新增的归属 |
|---|---|---|
| `index.html` | 一屏导航 + 在飞/未决（≤6 行结论，各带链接） | v1.2 发布 / 耳朵记分 / 边界层更正 / v1.3 候选（**只有一行结论 + 链接**） |
| `dashboard.html` | 过程：6 张联动小图（交互） | 只写数据快照与"哪个 run 还没被判" |
| `background.html` | 为什么：两个模型 / 原论文 / 我们改了什么 | 无 |
| `pipeline.html` | 怎么做：两半解耦 / 帧阶梯 / 语料 / 训练链 | 无 |
| `results.html` | **数字**：四版交付物、体积/参数、门禁、五把尺子、三口径、四臂表、上界 | **v1.2 全套读数**、三种形态去向、下一版候选五条判据 |
| `experiments.html` | **怎么证明**：森林图 → 路径图 → 记账法（含两条判断口径）→ 按问题分节 → 负结果 → 附录流水 | 边界层 WIN+机制否、UTMOS 全局平移、重训方差、耳朵三包、round21 流水 |
| `directions.html` | 决策：15 条研究线泳道 / 现在在哪 / 未决 / 机会地图 | v1.2 已发布、边界层"有收益（机制不成立）"、D"WIN 但不替换" |
| `reference.html` | 对照：术语（32 词）+ 数字出处 + 维护 | 5 个新术语、E 组出处、两条新口径提醒 |

## 3. 数据从哪来（每个数字 → 文件；**不许自己算、不许圆整**）

| 数字 | 出处 |
|---|---|
| int8 **8,462,409 B**、fp32 **34,779,522 B**、config **2,502 B**、sha256 `1edd554d…c9a3` / `dc33abe5…840f`（与 v1.1 逐字节相同） | `models/paradee_zh_en_v1.2/`（与 `out/candidates/v1.2_onsetw/` 逐字节相同）· `.tmp/logs/verify_onsetw.log` · `release_note_B.txt` |
| 三声判错率 **曲线侧** zh 17.90→5.79 %、cs 15.18→8.31 %；**音频侧** zh 2.28→0.97 %、cs 2.82→1.85 %；起音 p50 1.62→1.35；`low_rate` 0.372→0.4096 | `.tmp/bench/night/ONSETW_VERDICT.json` · `v12-candidate.md §8/§10.6` |
| CER zh 8.67→8.44（−0.23 pp）、en 14.17→14.58（+0.41 pp）、cs 7.60→7.92（+0.32 pp），配对区间全含 0；配对 UTMOS zh **−0.0150** / en +0.0039 / cs −0.0084；CAM++ 0.9445/0.9340/0.9429；金句中文 CER 6.32 %；验收 **6/6**；RTF **35.3×/53.2×（4T 71.8×，门径口径）** | `.tmp/bench/night/ONSETW_VERDICT.json` · `.tmp/logs/verify_onsetw.log` · `.tmp/logs/rtf_v12_b.log` · `baseline/v1.2_manifest.json` · `release_note_B.txt` · `v12-candidate.md §6/§8` |
| 耳朵：三包 24 句 **0 句更差**；`a1p_v7` = 1 好/6 平/1 差；`a1p_b_v2` = 全部"不明显"；`a1p_b_v3` = **好 2–3 / 平 5–6 / 差 0**；预注册 **≥6/8 未达到** | `out/listen/{a1p_onsetw,a1p_b_v2,a1p_b_v3,a1p_v7}/PACK.md` · `v12-candidate.md §10.1/§10.6/§10.7` |
| 边界层 WIN：zh 配对 **+0.0596 [+0.0399,+0.0795]**、CER **−0.193 pp**、语速 **0.9905**（−0.95 %）、机制读数 **1.333**、`frames_added=0`；cs +0.0220 / en +0.0136 | `.tmp/bench/night/V7B_VERDICT.json` · `duration-survey.md §11` |
| 机制被推翻：ρ(剂量,收益)=**+0.0515**（CI **[−0.0867,+0.1892]** 含 0，p≈0.47）、四桶 +0.0603/+0.0320/+0.0673/+0.0786（不单调）、未拉长 8 句 **+0.0667**、ρ(收益, v1.1 分数)=**−0.2617** | `duration-survey.md §11.1` · `.tmp/bench/night/{k1_attribution.py,k1_mech_pairs.py,v7b_mech.json}` |
| 全局平移：六臂 ρ **−0.156…−0.292**、最差四分位 **+0.0117…+0.1034**、最好四分位 **−0.0739…+0.0026** | `utmos-is-a-global-shift.md`（**唯一落盘处**；F6 的 `SHIFT` 表与它逐项对应）· 复现 `.tmp/bench/attr/quality_dependence.py` |
| 重训方差：训练脚本无种子（`scripts/train_text.py:580` `random.sample`、vendor dropout）；未种子 ×2 分叉 max\|Δw\| **5.7e-5**；加种子 ×2 sha 逐位相同、max\|Δw\| 0.0；评测侧 **600/600 全等**、配对差 0.0000 | `retrain-variance.md §2–§4` · `.tmp/bench/lever2/{repcheck_shas.json,seeded_train.py,REPLICATE_VARIANCE_PLAN.md}` · `.tmp/logs/repcheck_{u1,u2,s1,s2}.log` |
| v1.3 候选 D：训练 14:59 完成 2000/2000；**15:24 判决 WIN 但不替换**（zh 自然度 +0.0365、CER −0.107 pp、语速 0.9905、机制 1.34×；第 2 条失败：曲线侧 7.55 vs 5.79 %、音频侧 1.66 vs 0.97 %、cs span −1 反向 +1.68 pp）；自然度差 0.0515 落在 ±0.05 不可排序带内 | `.tmp/bench/night/V3B1_VERDICT.{json,md}` · `V3B1_PROBE_VERDICT.json` · `v12-candidate.md §11.1–§11.3` · `D_VS_B_DOMINANCE.md` |

## 4. 口径与纪律（照抄，别自行改）

1. **v1.2 只许写「三声读法更准；可听性未达判据」**，**全站禁止**出现"v1.2 听起来更好 / 更好听 / 人耳已通过"。耳朵记录只写三包记分（0 句更差）。
2. **边界层：WIN 是真的，机制不成立**。凡是"收益来自边界被拉长"的写法都是 bug（旧 `V7B_VERDICT.md:8` 就是这么写的，已被 §11.1 推翻）；只能写"有收益、机制不成立、更像质量依赖/重训平移"。
3. **自然度不可排序**：任何"某臂比某臂 UTMOS 高 0.02–0.05 ⇒ 更好"都是 bug；±0.05 是全局平移。臂间差 <0.03 一律写"未分辨"。
4. **三声判错率两个键同名不同量**：曲线侧（对预测 F0 曲线）与音频侧（渲染波形反推 F0），同一臂差约 5 倍，**不许互换、不许相乘、不许跨口径比较**。引用必须写"曲线侧/音频侧"。
5. **未回填不写成结论**：v1.3 候选只写"已训完 2000/2000（14:59）+ 判决已落盘但本页未回填 + 五条预注册判据"，**不许编它的任何读数**（回填时先核五条判据，`WIN` 本身不等于可替换）。
6. **负结果一条不删**（`experiments#dead` 与各问题节）；**候选一个不删**（A/C 原件都在 `out/candidates/`）。
7. **生成图旁边的引擎级数字不许手写**：森林图 / 全局平移图的「读数摘要」是 `tools/build_figures.py` 写的；手写文案只留定性判断。上一轮的缺陷就是"手写 prose 与图上数字对不上"。
8. **8 句读数只能当体检**；**"仪器 WIN ≠ 能交付"**（v7 是唯一"仪器赢、交付没赢"的节点，两条判决必须分开写）。
9. **`data-tip` 里禁止出现 ASCII 双引号**（会提前关闭属性、把整张 SVG 拆成文本；本轮修了预算图 2 处）。要引号就用 `&quot;` 或中文引号。改完**必须用 headless Chrome `--dump-dom` 数 `<svg>` / `</svg>` 是否配平**，别只看源码。
10. **同名代号要消歧**：读音前端叫 **B1**（`g2p_b1.py`，v1.1.1 交付件），边界时长层的**研究代号也叫 B1** —— 页面里后者一律写「**边界时长层（研究代号 B1）**」，首次出现处明确说"和读音前端 B1 不是同一个东西"。
11. **去黑话**：正文不许出现内部代号当主语（不写"K1c 过 / TEI∞ 臂差"）；门的代号一律先说人话（语料门 / 解码器门 / 自然度 / 可懂度 / 语速），代号只作括号注。
12. **零外链**（`grep -n "http" *.html` 必须为空）；新图一律 inline SVG。
13. **禁写自报上下文百分比**（AGENTS §7.6）。

## 5. 下一轮待办（按优先级）

1. ~~v1.3 候选判决回填~~ **已完成（round 21b）**：D 判 WIN 但不替换，v1.2 保持主体，D 留档。**下一轮不需要再动它**；只在新证据（耳朵包 / 新一轮对照）出现时才重开。出数后改 `experiments#b1` 的去向段 + `#log`、`directions` 泳道 D 行与 `#nextsteps`、`index#now` 第 4 卡、`results#v12` 的"下一版候选"卡、`dashboard` 的状态（本轮已把 `v3b1` 标 `done` 并重生成，判决出来后只需补文案）。
   **五条判据全过才换主体**；即使赢了，**也不许把原因归给"边界层"**（机制已否）。判决前不许写任何读数。
2. **"空臂"对照（重训方差）**：同配方 2000 步、语料不动（`data/teacher` 原样，≈3.7 h）。它是本轮 ⑤ 里唯一还没读数的一半；出数后回填 `experiments#method` ⑤ 与 `reference#g-var`。
3. **G3 重跑确认**：v1.2 发版时 `eval_report.py` 漏传 `--text-ckpt`，声调分支会被静默跳过（`out/eval/onsetw/report.json` 14:50 正在被重生成）。**deck 的三声数字来自 `ONSETW_VERDICT.json` 的独立仪器，不受影响**；但若有人引用 G3 report 的 tone 行，先确认它是重跑后的。
4. **基准冻结已确认**：`baseline/v1.2_manifest.json`（15:04 冻结，supersedes v1.1.1）。deck 已按"v1.2 基准"写；下一轮**`--verify` 一遍**并把 `release_v12.log` 的状态补一条（或注明冻结是单独跑的）。
5. **看板**：本轮已收录 v7b（done）与 v3b1（running）。下轮 v1.3 训完后把 `RUNS` 里 `v3b1` 的 status 改 `done` 并重生成；四个保留 id（m3/stage1/stage2/pr0）不许动。
6. **森林图**：现为 8 臂（16 行）。若 v1.3 候选进图，改 `build_figures.py` 的 `ARMS` 加一行（读 `V3B1_VERDICT.json`），**别手改 SVG**。
7. **cs 取舍**仍等用户拍板（v1.2 混读桶 CER +0.32 pp 区间含 0；cs 三声跨口径符号不一致）。

## 6. 已知不一致 / 风险（**本轮发现但没改**，都在 deck 之外，按边界不许动）

1. **发版日志与磁盘状态不符**：`baseline/v1.2_manifest.json` **已在 15:04 冻结**（`supersedes: v1.1.1`；int8 sha256 `1edd554d…`、config `dc33abe5…`、`git_commit 073fdbd`），
   但 **`.tmp/logs/release_v12.log:5` 仍只有 `ABORT: freeze failed`**、`.tmp/logs/release_v12_freeze.log:1` 仍是 `out/eval/onsetw has no *.report.json`（14:05 那次失败）。
   ⇒ 冻结是**绕开 `release_v12.sh` 单独跑的**，日志没补。**看日志会误以为 v1.2 没冻结**；以 `baseline/v1.2_manifest.json` 的 `frozen_at` 为准。同理，AGENTS §8 写的"14:30"是交付时刻，manifest 的 `frozen_at` 是 **15:04**。
2. **`.tmp/bench/night/V7B_VERDICT.md:8`** 仍写"B1 的收益可以记在 final lengthening 名下（仍需人耳）"——与 13:30 的 §11.1 归因（剂量无关、机制不成立）矛盾。**deck 已按 §11.1 写**；该 md 是证据文件，按边界未改，建议下一轮由 root 追加勘误（不改历史结论、只追加）。
3. **`.tmp/bench/night/RELEASE_v12_DRAFT.md:15`** 的判定顺序仍是"≥6/8 判 C 更好 ⇒ 发 C"，且 `:34/:48` 还写"发 B 要换 `NOTE_FILE`"。这份是发版前的草稿（历史），保留可以，但**别再按它执行**；`release_v12.sh:17` 的 `NOTE_FILE` 默认值仍指向 `release_note.txt`（那是候选 A 的数字），**重跑必须显式 `NOTE_FILE=.tmp/bench/night/release_note_B.txt`**。
4. **`evaluate`/报告目录时间戳混**：`out/eval/onsetw/` 的 `cer_*.json`、`spk.json`、`tone_zh.json`、`report.json` 在 14:09–14:50 之间被**分步重生成**，中途读会拿到混合批次；引用前看 `report.json` 的 mtime 与 `set.json` 的 text_ckpt 是否一致。
5. **`assets/data.js` 是快照**：15:03 之后 v1.3 候选还在前进（写这份文件时已 1875+ 步）。看板页自身已写清"解析时刻快照，不会自动刷新"；**别把看板步数当实时读数**，要看 `.tmp/logs/v3b1_train.log`。
6. **两条 `tone3_judged_T4_rate` 的键名冲突是上游事实**（`caveats §10`）：deck 已在 `reference#g-twin`、`results#v12` 提示里写死；下一轮若有人新增表格，**必须带"曲线侧/音频侧"前缀**，否则会重犯。
7. **v1.1 与 v1.1.1 的 config/权重关系**没变，但 `models/` 下现在有四个目录（v1.0 在 `paradee_zh_en/`），`index/results` 的路径文案以 `models/paradee_zh_en_v1.1|v1.1.1|v1.2/` 为准，别把 v1.2 写成 `models/paradee_zh_en/`。

## 7. 自检方法（每轮收尾必跑；本轮全绿）

```bash
cd reference/pipeline-deck
python3 - <<'EOF'   # 站内链接 + 锚点 + div 配对 + assets 存在
import re,glob,io,os
pages=sorted(glob.glob("*.html")); ids={p:set(re.findall(r'id="([^"]+)"',io.open(p,encoding="utf-8").read())) for p in pages}
bad=[]
for p in pages:
    s=io.open(p,encoding="utf-8").read()
    for h in re.findall(r'href="([^"]+)"',s):
        if h.startswith(("http://","https://","mailto:")): bad.append((p,h,"external"));continue
        if h.startswith("#"):
            if h[1:] not in ids[p]: bad.append((p,h,"own-anchor"))
            continue
        pg,_,fr=h.partition("#")
        if not os.path.exists(pg) or (fr and fr not in ids.get(pg,set())): bad.append((p,h,"link"))
    d1=len(re.findall(r'<div\b',s)); d2=len(re.findall(r'</div>',s))
    if d1!=d2: bad.append((p,'div %d vs %d'%(d1,d2),'divpair'))
    for m in re.findall(r'(?:src|href)="(assets/[^"]+)"',s): assert os.path.exists(m),(p,m)
print("BAD:",bad or "none")
EOF
grep -n "http" *.html                          # 必须为空
grep -c "14:40（第二十一轮同步）" *.html       # 每页应为 2
grep -n "听起来更好\|人耳已通过" *.html        # 只许出现在"不许写…"的否定句里
node --check assets/site.js
# 生成器幂等 + 非空
cd /Users/greener/project/paradee-zh
python3 reference/pipeline-deck/tools/build_figures.py   # 应输出 8 臂 16 行读数
python3 reference/pipeline-deck/tools/build_data.py      # 应输出 runs=20 points=1735
ls -la reference/pipeline-deck/assets/fig_{forest,shift}.svg reference/pipeline-deck/assets/data.js   # 三者都非空
```

另外跑过 `html.parser` 标签配对 + 重复 id 检查（8 页全部 0 未闭合 / 0 重复 id），并用 headless Chrome 目检 **F1 森林图**（**18 行 / 9 臂**、无标签碰撞）、**F6 全局平移图**（右侧 ρ/平均两列不再被裁）、**F5 路径图**（"边界层 ✓（机制否）"与"D WIN·不替换"两个节点，无碰撞）、**dashboard**（17 个 run chip 正常渲染、含"B1 边界层"与"候选 D"）。
截图临时文件在 `/tmp/deckchk/`（**不在 deck 目录**），可删。

## 8. 生成器用法（唯一允许的"改数据/改图"入口）

- `tools/build_figures.py`：**一次生成 F1 + F6**（各自 SVG + 生成式读数摘要 + `assets/fig_{forest,shift}.svg`）。
  F1 的 8 个臂数据源全在 `.tmp/bench/**`；**F6 的数据源是文档表** `utmos-is-a-global-shift.md`（改 `SHIFT` 时两边必须同步）。
  ⚠️ `<!-- BEGIN/END fig:forest|shift -->` 之间的一切都是生成物，**手改会被覆盖**；手写散文只写定性判断。
- `tools/build_data.py`：只重写 `assets/data.js`。本轮 RUNS 末两行是 `v7b`(done) / `v3b1`(running)；四个保留 id 不动。
- **改生成器后必须重跑并 `ls -la` 确认三个产物的字节数非零**，再按 §3 的表逐项核数字（上一轮的教训）。

## 9. 改前 → 改后（规模参考）

| 页 | 行数（前 → 后） | 结构变化 |
|---|---|---|
| `index.html` | 124 → 135 | 30 秒版 3 段重写；`#now` 4 卡全换；数字卡 2 张换内容 |
| `results.html` | 550 → 639 | +`#v12` 整节（读数表 + 4 卡 + **B vs D 逐轴对照表**）；`#candidates` 由"三候选"改"三去向"；`#ship` 换四版 |
| `experiments.html` | 854 → 968 | `#b1` 2563 → ~7.1k 字符重写；`#method` +2 卡 +F6 +1 表；`#forest` **9 臂**（边界层 + D）+ 生成读数；`#path` 4 节点；+`#round21` |
| `directions.html` | 392 → 402 | 泳道 +1 行（15 条）、4 行状态改写；`#nextsteps` 三行重写 |
| `reference.html` | 242 → 282 | 术语 27→32（5 新词）；出处表 +E 组 5 行、更新 4 行；takeaway 3 卡 |
| `dashboard.html` | 173 → 173 | 只改快照文案（15:03 / 17 run / 1704 点） |
| `pipeline.html` / `background.html` | 406 / 258 | 只改时间戳（h3 标题因上面的统一包裹也有改动，渲染不变） |
| `tools/build_figures.py` | 188 → 317 | +第八/第九臂、+F6、+两段读数生成、marker 正则 |
| `tools/build_data.py` | 160 → 164 | RUNS +2 行 |
| `assets/site.css` | 344 → 345 行 | `.card h3` 加 `flex-wrap:wrap` + `.card h3 .h3t{min-width:0}`；**所有卡片 h3 的标题文字都包进 `<span class="h3t">`**（`.card h3` 是 flex，手写 `<b>`/纯文本会被拆成多个 flex 列 ⇒ 标题错位）。下一轮改写 h3 时**必须保留这层 span**。 |
