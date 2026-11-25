# HANDOFF — pipeline-deck（第二十二轮：三口径图补 v1.2 · 全站左侧本页目录 · 快照与「在飞」状态更新）

> 给接手 agent：本文件只记「deck」这件事的**已交付状态、口径纪律、下一步**。**只改 `reference/pipeline-deck/`，不 commit（root 统一提交）。**
> 快照：**2026-11-17 21:00（第二十二轮）→ 2026-11-19 10:45（第二十二轮续记）**。round 23（10:30）：仅 `results.html` 的顶栏与页脚改为 10:30（见 §0e）；**round 23b（10:45）：全站其余 7 页 14 处一并改为 `2026-11-19 10:45（第二十二轮续记）`**（用户没要求，root 判断「页面不该自相矛盾」顺手做；数字内容一字未动；旧串 11-17 21:00 在 8 页仍命中 0 处，除本文件历史引文与 NUMBERS-AUDIT 的记录外）。<br>
> **2026-11-19 10:30（第二十二轮续记，round 23）额外修订一件**：`results#ship` 的「三桶锚点」柱状图从 **v1.0 升级为 v1.2 学生 vs 教师**（UTMOS/CER 两组、坐标重算、图注含 v1.2 保留率 90.3/97.0/94.7 与 zh −0.381「学生更弱的那一支」）；**仅 results.html 的顶栏/页脚快照同步为 2026-11-19 10:30（第二十二轮续记）**（2 处）；**其余 7 页顶栏/页脚仍为 2026-11-17 21:00（第二十二轮）**（共 14 处，不在本轮授权范围，未动）。NUMBERS-AUDIT 新增 **§0d**；README 见 §9 与快照行注记。<br>
> ⚠️ **为什么不是派活时说的 18:55**：20:54 收到 lead 的状态更新（空臂两跑跑完、`d`=0.0003、T4 开跑、运行时瘦身 §14），18:55 的快照会**比它自己写的读数还旧** ⇒ 同一轮内把时间戳移到 **21:00**；**轮次仍是第二十二轮**（未开新轮）。。
> 本轮**引用了两份新落盘**：`.tmp/bench/lever2/null_rep_pair.json`（20:02，两跑 `d`）与 `reference/research/product-levers.md §14`（20:50，运行时瘦身）；其余数字来自 18:10 的两个空臂 JSON 或上一轮已有证据。
> 证据基准：`reference/research/v12-release.md §3`、`baseline/v1.2_manifest.json`（`note` 逐字列三档；⚠️ 它的 `metrics.g3.tone` 是 **legacy 口径**，**不能**用来引三档）、
> `.tmp/bench/night/onsetw_sensitivity.json`、`.tmp/bench/v2/null2000_rep1_{tone_l0v2,pair}.json`、`reference/research/retrain-variance.md §9/§9.1`、
> `reference/research/eval-power-protocol.md §8.3`、`reference/research/product-levers.md §0/§4.3/§10`、`.tmp/logs/null2000_rep{1,2}_train.log`。

> **2026-11-25 20:40（第二十三轮）**：把「运行时瘦身」的**已落地状态**同步进页面。动机：`080ddcb`（2026-11-20）已把**惰性英文前端（A）合并为默认**，
> 而 8 页仍写「未开工 / 589 MB / 尚未合并」⇒ 页面与仓库自相矛盾（这个矛盾是 root 自己引入的，不是接手人）。
> 本轮改动口径（数字全部来自 `reference/research/runtime-slimming-acceptance.md`）：
> **A 已合并**：纯中文峰值 **953 → 567 MB**、算音素 **5.8 s → 1.3 s**、音素串**逐字相同**（zh 12,000 / cs 4,000 / en 8,000 句）、验收 **6/6 PASS**、金句 CER **6.32 %** 不变、产物与基准**零改动**；**待拍板**是否命名 **v1.2.1**。
> **C2 已实现、默认关**：多音字表 411,957 → **22,469** 条，再省 **195 MB**（→ **372 MB**）、语料内读音逐字相同；代价 = 语料外新词的多音字退回单字默认 ⇒ 要用户拍板才开。
> **C1 不采用**：英文换 espeak 会改英文读音（cs 4,000 句里 1,975 句真实音段变化），只留实验开关 `PARADEE_ZH_EN_BACKEND=espeak`。
> 改在哪：`index.html`（30 秒版 + `#now` 卡片 + 地图行）、`directions.html`（`#nextsteps` 一行三档）、`reference.html`（出处表「工程/产品面」一格重写）、
> 其余 5 页**只 bump 快照串**（`2026-11-19 10:45（第二十二轮续记）` → `2026-11-25 20:40（第二十三轮）`，每页 2 处）。
> 验收：`linkcheck` **8 页 0 坏链**、`check_sidebar` **45 h2 / 0 坏**。**未目检**：无浏览器，SVG/布局靠既有结构未改。
> 另：`DEPLOY.md` 同步（§2 的「尚未合并」改成已合并 + 新数字；§5「怎么降」改成「已降多少 / 还能再降」；混读预热提醒）。

## 0. 当前状态（一句话）
> **第二十二轮评审续记（2026-11-18 10:15，T4 落盘后补）**：T4 已**跑完**：训练 21:30 结束、21:49 判决 WIN（G1 zh +0.0224 [+0.0057,+0.0397] / G2 劣化过 / guard 全过 / slow_p50 1.375）；**只写记录、不发布**（用户 2026-11-17 17:20 定）。
补测三档口径（直跑 `.tmp/bench/v2/judge_sensitivity.py`，输出 `tonerep_t4_sens.json`）：zh **34.74/18.07/5.90** vs v1.1 34.83/17.90/5.39；cs **27.87/15.72/9.50** vs 26.14/15.18/7.84 ⇒ **三声判错率一动没动**（三档同向）。
⚠️ 原因排查：`t4_probe.sh` 把 `--f0` 传成重复 flag，而工具要单个 `--f0 "a=...,b=..."` ⇒ `KeyError` ⇒ `sens.json` 没落盘（不是数据问题；§12.1 已补跑并写进 `duration-survey.md §12.1`）。
本轮对页面只做了**状态行更正**（"T4 在训/已开跑" → "已跑完·只写记录"：dashboard ×2、index ×2、directions ×1），HANDOFF 与 NUMBERS-AUDIT 的 T4 行已补；linkcheck 8 页 0 坏链、check_sidebar 8 页 ≥3 h2。
**未验证**：index.html 的 T4 句有一句内部措辞瑕疵（"三档口径 T4 zh…"的长句可读性一般），下一轮如需改就改这一句；侧栏在真实浏览器里的渲染未目检（无浏览器可用）。


**v1.2 已发布并冻结**（`models/paradee_zh_en_v1.2/`，8,462,409 B，只换文本端权重），声称只有「**三声读法更准**」（zh 曲线侧 17.90 → 5.79 %、音频侧 2.28 → 0.97 %；zh CER 8.44 %；验收 6/6）。
**音质线已于 17:20 获用户批准暂停**；**下一阶段 = 工程 / 产品面**（底稿 `product-levers.md` 已交、**未开工、待用户拍板**）。
在飞：**空臂两跑已全部跑完**（rep1 18:10 / rep2 19:43 训完、20:02 评测完、链 `DONE`；**`d` = 0.0003 ⇒ 预注册 K2**）、**T4 已开跑**（20:05 起训 2000 步，含评测 ≈22:20，**只写记录**）。
本轮把空臂两跑的读数写进页面并当作「**尺子的分辨率**」：**声调侧 对基线 0.64 pp / 两跑之间 1.21 pp**、**自然度侧 `d`=0.0003 但两跑各 +0.012（系统性上移）** —— 都**不是**改进。


## 0e. round 23 续记（2026-11-19 10:30）：`results#ship` 三桶锚点图 v1.2 化（用户直接指出的缺陷）

> 用户原话：「pipeline-deck/results.html#sb-ship 的柱状图，为什么还是只有 v1.0 和 v1.1 的？」⇒ 本轮按要求把该图升级为 **同一把尺子下的 v1.2 学生 vs 教师**，不是往旧图塞一个数。

**改在哪**（`results.html`，其余 html 一字未动）：

1. **图题**：`results.html:57` → 「三桶锚点：v1.2 学生 vs 教师（同一把尺子；v1.0/v1.1 对照见图注）」（原「v1.1 的对照见 §18」的 §18 已废弃，不再引）。
2. **整幅 SVG 重画**（原 `#ship` 第 58 行）：每个桶两根柱（学生 / 教师），**v1.2 数值**：UTMOS zh 3.5709/3.9522、en 4.3840/4.5205、cs 3.9949/4.2183；CER zh 8.44/8.84、cs 7.92/9.22、en 14.58/14.60（en 保留**虚线框 + 「仪器失真」警示**，不写成「英文退化」）。
3. **坐标重算（未手估）**：先从旧图已知柱反解两条映射 —— UTMOS `h=(v−3.4)×140 px`（ zh 3.72→44.8 验证）、CER `h=v×11.2 px`（ 8.83→98.9 验证），基线都是 `y=256`；新柱全部按映射重算（如 zh 学生 UTMOS `h=23.93, y=232.07`；CER 满格 en 学生 `h=163.30, y=92.70`），**两幅小图逐柱核对 0 重叠**（无浏览器，纯坐标算术）。
4. **图注（figcap）重写**（原 59–61 行）：v1.2 保留率 **zh 90.3 / en 97.0 / cs 94.7**（除式折算）；**zh 是学生更弱的那一支**（3.5709 vs 3.9522，**−0.381**），并写明这句与 v1.2 主声称「三声读法更准」**不是同一条轴**（自然度不给臂排序）；CER 两桶学生好于教师（zh/cs）；en 14.58 % 仍是 Paraformer-zh artifact；**v1.0/v1.1 对照全部降级为图注脚注级**（v1.0：UTMOS 3.72/3.94、4.37/4.52、4.05/4.19；CER 8.83/8.66、14.38/14.60、10.06/12.71；保留率 en 96.6/cs 96.7/zh 94.3。v1.1：学生 UTMOS zh 3.5860/cs 4.0033/en 4.3801；zh 保留率 90.7 % 历史锚点；学生 CER zh 8.67/en 14.17/cs 7.60），**不画成第三组柱子**；并明写 v1.2 的 zh 90.3 与 v1.1 的 90.7 是同一支弱桶、**不许读成「贴住教师」**。「已贴住教师」「还有 +0.22 空间」等 v1.0 时期表述**没有搬进 v1.2 图注**。
5. **`data-tip` 全部同步**（6 条热区：zh/en/cs UTMOS 桶 + zh/cs/en CER 桶），仍**不含 ASCII 双引号**（单引号 `class='k'` + 中文引号「」）；aria-label 改为「三桶 v1.2 UTMOS 与 CER 对比（学生 vs 教师）」；图例（学生/教师）未动。
6. **快照串**：仅 `results.html` 顶栏（`:14`）与页脚（`:650`）改为 **2026-11-19 10:30（第二十二轮续记）**；全站其余 7 页共 14 处仍是 2026-11-17 21:00（第二十二轮）。
7. **v1.1 的任何读数、v1.0 的旧值一个字未动**（v1.0 旧柱子数值只存在于图注对照句中）。

**已改的文件清单（round 23）**：

| 文件 | 改了什么 |
|---|---|
| `results.html` | 三桶锚点图整块重写（标题/SVG/图注/aria-label）+ 顶栏、页脚快照串 ×2 |
| `NUMBERS-AUDIT.md` | 新增 **§0d**（R21–R31：v1.2 UTMOS×3/CER×3 出处 `metrics.g3.{utmos,utmos_teacher,cer_mean,cer_teacher}`、保留率除式折算、几何反解、部分更新说明） |
| `HANDOFF.md` | 顶部 round 23 注记 + 本节 + §6 新增两条 + §9 规模参考两行 |
| `README.md` | 快照行注明 mixed 状态；§9 增加 round 23 一行；§7 不许做的事未新增 |

**验收输出（本轮实跑）**：

```
python3 .tmp/bench/deck/linkcheck.py    → 8 pages, 0 bad links          (exit 0)
python3 .tmp/bench/deck/check_sidebar.py → 8 pages, 45 h2 collectable (min per page = 3), 0 bad   (exit 0)
```

**没做到 / 不确定**：

- `results#ceiling`（「已知上界：学生已经贴住教师」+ 三桶差距图）仍是 **v1.0 学生读数**（3.72/4.37/4.05），本节 v1.0 时期 framing 与本轮无关、且用户只点名 `#ship` 这张图 ⇒ **未动**；若要动必须整节按同一批 600 句重算。
- `experiments.html:698` 仍有 `§18` 引用（本轮其它 html 不许动）；deck 内 `§18` 在 results.html 已 **0 命中**。
- 其余 7 页快照串未 bump（授权范围）；若 root 希望全站统一为 2026-11-19 10:30，需要单独派活（每页 2 处 × 7 页）。
- 侧栏真实浏览器渲染未目检（无浏览器）；本轮未动 `assets/`，linkcheck/check_sidebar 已绿。

## 1. 本轮三件活（按派活顺序）

### 活 1 · `results.html#caliber3` 补上已发布的 v1.2（用户直接指出的缺陷）

**改在哪**：`results.html` 的 `<div class="fig" id="caliber3">`（三口径区间条，标题「同一把尺子、同一批句子…」）。

1. **行数 6 → 8**，行序改成"基线 → 候选"，同语言成组：
   `v1.1 · zh → v1.2（候选 B）· zh → 候选 A 普通 2k · zh → 满臂 8k · zh → v1.1 · cs → v1.2（候选 B）· cs → 候选 A 普通 2k · cs → 满臂 8k · cs`
   （v1.2 插在**各自语言的 v1.1 之后**，这是用户要求的阅读顺序。）
2. **坐标不是手估的**：先反解图上已有的线性映射，再算新行。
   - 用 v1.1·zh 两端点 (5.39, 279.7) / (34.83, 824.4) 解出 **`x = 179.974 + 18.502 × rate`**（＝轴刻度 0→180、10→365、40→920 的那条线），
     **对全部 18 个已有点复算最大偏差 0.07 px**（图上原坐标是四舍五入到 0.1 px）。
   - v1.2 zh `−1 27.77 / 0 5.79 / +1 0.58` ⇒ `line x1=190.7 → x2=693.8`、`circle cx=287.1`；摆幅 **27.19 → 图上写 27.2 pp**。
   - v1.2 cs `−1 25.00 / 0 8.31 / +1 4.25` ⇒ `line x1=258.6 → x2=642.5`、`circle cx=333.7`；摆幅 **20.75 → 图上写 20.8 pp**。
   - ⚠️ 上一轮 HANDOFF 的复现脚本没有这条；反解代码见本文件 §6 的"几何复算"片段。
3. **配色**：v1.2 两行用**深绿**（条 `#a9c8b0`、圆点与标签 `#3f6b4a`、`font-weight:700`），与 zh（蓝）/ cs（砖红）都不同色系；脚注加一句「**绿 = 已发布的 v1.2**，插在同语言基线之后」。
4. **`data-tip`（悬停）**写清读数 + 出处，且**不含 ASCII 双引号**（用 `<span class='k'>` 与中文引号）：
   - zh：`−1 帧 27.77% / 0 帧 5.79% / +1 帧 0.58%`，摆幅 27.2 pp，**三档全部优于 v1.1**（34.83 / 17.90 / 5.39）。
   - cs：`−1 帧 25.00% / 0 帧 8.31% / +1 帧 4.25%`，摆幅 20.8 pp，**三档全部优于 v1.1**（26.14 / 15.18 / 7.84）——「**cs 的 −1 帧首次不再反向**（候选 A 与满臂都在这一档反向）」。
   - 出处写的是 `onsetw_sensitivity.json 的 onsetw.zh / onsetw.cs · v12-release.md §3`。
5. **高度与行距**：`viewBox` 360 → **430**，行 `y = 100…352`（**行距 36 px ≥ 34**），轴线下移到 `y=380`、刻度 398、脚注 420；坐标算术核对过：行→轴 24 px、轴→刻度 18、刻度→脚注 22、脚注→底 10，**无重叠**（净空 36−12=24 px）。
6. **图注同步改口径**：原文「cs 在两臂上都出现"−1 帧反向"」在加上 v1.2 后会读成错的 ⇒ 改成
   「候选 A 与满臂在 cs 的 −1 帧反向（收益不跨口径）；**已发布的 v1.2（图上两行绿）是唯一在 zh 与 cs 三档上全部同向的臂**」，出处补 `onsetw_sensitivity.json` 与 `v12-release.md §3`。
7. **顺带修的一处口径不一致**（同一页、同一件事的两个说法打架）：`results#v12` 的「v1.2 不声称的四件事」里 ② 原写
   「不声称 cs 的声调变好（**cs 的符号在不同口径下会变**）」——但 v1.2 的 cs 在三档上是**同向**的（反向的是候选 C），且 `v12-release.md §3` 明确"本版可以说 cs 的三声也变好，但只作次要卖点"。
   已改成 **「不把 cs 的声调当选点（三档虽同向，但幅度小、对语料层敏感 ⇒ 只作次要参考）**」——**声称层级不变**（仍不写进主声称），只把理由改正。

**顺手核过的"其它版本对比型图/表"（判断结果，均未改）**：

| 位置 | 内容 | 判断 |
|---|---|---|
| `results#ship` 的 `#budget` 预算构成图 | 参数/体积构成 | 用户明确说不动（只讲 v1.0/v1.1/v1.2 共同预算） |
| `results#ship` 的三桶锚点图 | v1.0 学生 vs 教师 | 用户明确说不动（标题已写"v1.1 的对照见 §18"） |
| `results#candidates` 三种形态 | B/A/C | **已有 v1.2**（B 行标「已发布 = v1.2」） |
| `results#v12` 的 `#d-vs-b` 表 | B vs D | **已有 v1.2**（三档 27.77 / 5.79 / 0.58、25.00 / 8.31 / 4.25 逐字一致，可当三口径图的交叉校验） |
| 四臂表（600 句） | v1.1 / A / 8k / **B = v1.2** | **已有 v1.2** |
| `results#v11` 的「交付口径的客观面（600 句）」 | v1.0 vs v1.1 | **故意不动**：它是「v1.1 交付」那一节的历史表，v1.2 的同类读数在 `#v12` 全表里；加一列 v1.2 会让"交付口径"表混两个版本时点 |
| `results#ceiling` 的三桶差距图 / 上界卡 | 学生 3.72 vs 教师 3.94 | **未动**（属"上界"而非版本对比；但注意它用的是 **v1.0 学生**读数，v1.2 的 zh UTMOS 是 3.5709 —— 若下一轮要动，须按 §4 口径整节重算，别只换一个数） |

### 活 2 · 8 个页面统一的「左侧本页目录」（用户直接指出的缺陷）

**实现分三处，全部在 `assets/` 里（**没有改任何页面的 body 结构**）**：

1. **`assets/site.js` 最顶部新增一段自包含 IIFE**（注释写明"自包含、不依赖页面已有 DOM 结构"）：
   - 收集：`document.querySelectorAll('section.sec')` → 每节取第一个 `h2`；**没有 id 的就地补 `sb-<父 section 的 id>`**（父节无 id 用 `sb-s<序号>`，并带冲突去重循环），写回 DOM；
   - 注入：`<aside id="sidebar" class="sidebar">` 里放「本页目录」标题 + `<nav>` + 页脚「共 N 节 · 滚动高亮」，`document.body.appendChild`；
     **注入成功后**才 `document.body.classList.add('has-sidebar')`（正文右移的开关只跟这个 class 走 ⇒ 脚本失败时正文不会被挤到右边）；
   - 条目文字 = `h2.textContent`（空白折叠），**过长由 CSS `text-overflow:ellipsis` 截断，`title` 属性放全文**；
   - 高亮：`IntersectionObserver` 观察**每个 section**（不是 h2），`rootMargin:'-25% 0px -65% 0px'`（视口 25 %–35 % 那条带），
     取"带内最靠上的那一节"；无 `IntersectionObserver` 时退化为只高亮第一项；
   - 点击：`preventDefault` + `scrollIntoView({behavior: prefers-reduced-motion ? 'auto' : 'smooth'})` + `history.replaceState` 更新 hash
     （用 replaceState 是**故意的**：不触发 `hashchange`，避免和页面既有的"折叠区自动展开"逻辑互相干扰）；
   - 少于 2 节时不注入（也不加 `has-sidebar`）。
2. **`assets/site.css` 末尾新增**（用户口径的选择器就是 `.sidebar`）：`.sidebar`（元素同时带 `id="sidebar"`）固定 `left:0; top:58px（顶栏高）; width:180px; overflow:auto; z-index:45`；
   `@media (min-width:1201px)` 下 `body.has-sidebar{padding-left:180px}` + 显示侧栏；条目样式含 `border-left` 高亮条与省略号。
3. **窄屏行为（写死在 CSS 注释里，别改）**：`@media (max-width:1200px)` 命中时**整列 `display:none`**、正文 `padding-left` 保持 0
   —— **不是**折叠成按钮。理由：每页页头本来就有 `.toc` 横向 chips 兜底，窄屏不会丢页内跳转；少一个折叠态就少一个会坏的状态。
   `body.present`（演示模式）与 `@media print` 也都隐藏侧栏并清掉左侧留白。
4. **`dashboard.html` 为达标拆了一节**：它原本只有 **2 个 h2**（验收要求每页 ≥3）。把 `<table class="tbl">` 的**指标字典**从 `#dashboard` 里拆成独立小节
   `<section class="sec" id="dict"><h2>指标字典：十四个指标，一行一个读法</h2>`（原 `#dashboard` 里的"状态提醒"段留在 `#dashboard`），
   页头 `.toc` chips 同步加一条。**这是本轮唯一改页面结构的地方**，其余 7 页 body 结构未动。

**验收（新脚本）**：`.tmp/bench/deck/check_sidebar.py`（与 `linkcheck.py` 同风格：正则简单解析 + `sys.exit`）——
8 页 × 引入 `site.css`/`site.js` × `section.sec` 里 h2 数（≥3）× 生成器契约（`querySelectorAll('section.sec')`、`aside.id='sidebar'`、
`classList.add('has-sidebar')`、`IntersectionObserver`、`prefers-reduced-motion`、`.sidebar{display:none}`、`body.has-sidebar{padding-left:180px}`、
`@media (min-width:1201px)`、`body.present .sidebar{display:none!important}`）。实测输出：

```
page               css   js    section   h2      h2 已有 id
index.html         OK    OK    4         3       0
background.html    OK    OK    4         4       0
pipeline.html      OK    OK    4         4       0
dashboard.html     OK    OK    3         3       0
results.html       OK    OK    7         7       0
experiments.html   OK    OK    14        14      0
directions.html    OK    OK    6         6       0
reference.html     OK    OK    4         4       0

8 pages, 45 h2 collectable (min per page = 3), 0 bad
```

**真浏览器侧证据**（headless Chrome，`--dump-dom`）：8 页都出现 `<aside id="sidebar">`，条目数 = **3 / 4 / 4 / 3 / 7 / 14 / 6 / 4**
（index / background / pipeline / dashboard / results / experiments / directions / reference），id 形如 `sb-now`、`sb-glossary`；
窄屏（1100 px）截图确认侧栏整列消失、正文回到左边距 0；宽屏（1440 px）截图确认侧栏在左、正文不再被压（见 §6）。

### 活 3 · 快照与「在飞」状态过期（页面自相矛盾的根因）

1. **时间戳**：8 页顶栏 `.snap` + 页脚共 16 处 → 全部 `2026-11-17 18:55（第二十二轮）`（`grep -c` 每页 2；旧串 0 命中）。
2. **`index.html`**（30 秒版 + `#now` 卡片）：
   - 「在跑：空臂 rep1」→ **「空臂 rep1 已出结果（18:10 训完 2000 步）、rep2 在训（≈19:50）、T4 排队（≈22:45，只写记录）」**；
   - **新增两条「读数下限」**（刻意写成"这不是好消息也不是坏消息，是尺子的分辨率"，**没写成改进**）：
     ① `t_noise` = **0.64 pp**（空臂 rep1 曲线侧三声 T4 zh **17.26 %** vs 同尺 v1.1 **17.90 %**）⇒ 单重复分辨率约 0.6 pp，小于它的声调"改善"不算数（v1.2 的 −12.1 pp 远大于它）；
     ② 同一次空臂的配对 UTMOS **+0.0117**（区间 **[−0.0054, +0.0286]**、**108 好 / 90 差 / 2 平**）⇒ **增值门第一条（效应量 +0.011）落在"什么都不改"的抖动里**，门没被击穿靠的是第二条（区间不跨 0）；
   - **新增「下一阶段 = 工程 / 产品面」**：底稿 `reference/research/product-levers.md`（**未开工，待用户拍板**），要点三句
     —— **首次出声约 6 s（其中 5.2 s 是中文前端白建 spacy/torch）**、**句间 0.76–0.94 s 死气（占音频 19.8 %）**、**URL / emoji / 生僻字直接 OOV 崩**；
     首选改动 **惰性 `en_callable`（5 行：6.4 s→2.4 s、953 MB→589 MB、音素串逐字不变）**。
   - 配套：`#now` 的 h2 追加「空臂量出两条"读数下限"」；新增两张卡（读数下限 / 下一阶段）；站点地图里看板那行改成"空臂 rep1 已训完、rep2 在训、T4 排队"。
3. **`directions.html#nextsteps`**（原来整节在讲"空臂还没跑"+"建议等用户拍板停音质"）：
   - 「还剩什么」行：空臂改成**已出第一半读数**（0.64 pp / +0.0117）+ rep2 在训 + T4 排队；A-θ / S1b 仍列"未跑"；
   - 「建议（root，等用户拍板）」行 → **「音质线：已收口（用户 17:20 批准暂停）」**（并保留重开条件：预期可听幅度 ≥1.5× 阈值 + n=60 否决式听测）；
   - **新增一行「下一阶段 = 工程 / 产品面（底稿已交，未开工，待拍板）」**：三句要点 + 首选改动 + 排序（前端瘦身 → 接缝/死气 → 容错与发布自检）。
   - 因为表从 4 行变 5 行，h2「三句话说完当前局面」→「**五句话**」，页头 `.toc` chip 同步。
4. **`dashboard.html`：刻意不重生成 `data.js`，但把"快照"与"此刻"拆开写**（否则与首页矛盾）。四处都改：
   - **顶栏 `.snap`**（要压短，否则 1201–1300 px 视口下会把 8 个页面链接挤成只剩 3 个）＝ `看板数据快照 2026-11-17 17:23 · 站点快照 2026-11-17 18:55（第二十二轮）· 此刻：空臂 rep1 已训完、rep2 在训、T4 排队`；
   - **页头 leadconc / 状态提醒段 / 页脚**写全：「20 run / 1735 点，曲线是**那一刻**的解析结果」「快照里唯一「训练中」= 空臂 rep1（step 1550）——**它 18:10 已训完**，看板里仍显示训练中」。
   **没有编任何新曲线**。
5. **`experiments.html`**：`#method` 的「重训方差：已测到的**两半**」→「**三半**」（表加一行空臂 rep1 的两条读数）；③「下一枪改成空臂」→「**空臂已跑出第一半**」；`#b1` 的"下一步该做什么"补一句"这条对照已跑了一半"。
6. **`reference.html`**：`#g-var` 术语更新（0.64 pp / +0.0117、`t_noise` ≠ `d`、仍 1 个重复不能当 sd）；出处表**新增 F 组（第二十二轮）两行**（空臂读数、product-levers）；
   出处表 `build_data.py` 行与维护卡补"快照 vs 此刻"和 `queued` 状态契约；维护卡加一句"侧栏自动生成 ⇒ 新加小节不用手改索引，但每页要 ≥3 个 h2"。
7. **`NUMBERS-AUDIT.md`**：新增 **§0b round 22 增量（R1–R12）**，逐个数字 → 文件 + 字段 + 判。

### 活 3b · 20:54 的状态更新（同一轮内追加，**含两处自我更正**）

派活之后 lead 又给了 20:35 的实测状态，页面上"rep2 在训、T4 排队、两条读数下限"的写法**当场过期**，所以在同一轮里改掉（未开新轮）：

1. **状态**：空臂 **两跑全部跑完** —— rep1 18:10、**rep2 19:43 训完、20:02 评测完、链 `DONE`**；**T4 20:03 启动、K0/K0b 已过、20:05 起训 2000 步**（`t4_train.log` 20:59 到 step 1250、2.61 s/步 ⇒ 训练段 ≈21:35、含评测 ≈22:20，都是外推）。
   改动位置：`index` 30 秒版的"在飞/已落盘"段 + 读数下限卡、`directions#nextsteps` 的「还剩什么」行、`experiments#method` 表与两处措辞、`reference#g-var` 与出处表、`dashboard` 四处状态文本。
2. **`d` = 0.0003（zh，区间 [−0.0167, +0.0160]、102 好 / 98 差 / 0 平、p 0.832）⇒ 预注册 K2（`d ≤ 0.010`）**：再训一次的种子抖动**小于半格** ⇒ 跨语料 **≥+0.03** 的 UTMOS 差是真实平移，**+0.02 级仍"未分辨"**。
3. **自我更正 ①（自然度）**：原写"增值门第一条（≥+0.011）落在**抖动**里" ⇒ **错**。两跑彼此只差 0.0003，但**相对 v1.1 都是 +0.011…+0.012**（rep1 +0.0117、rep2 ≈+0.0114）⇒ 那个 +0.012 是**"再训 2000 步"这个动作的系统性上移**。
   正确写法：**门的第一条被"同形状再训"的偏移填满，不是被种子噪声填满**；结论不变（UTMOS 不给臂排序：≥+0.03 才是真实平移，+0.02 级"未分辨"；一个臂比基线高 +0.012 也可能只是因为它多训了 2000 步）。
4. **自我更正 ②（声调）**：原写"**单重复分辨率约 0.6 pp**" ⇒ **错**。预注册 `t_noise` = 各跑对基线偏差取大者 = **0.64 pp**（rep1 0.1726、rep2 0.1847，基线 0.1790；≤2 pp ⇒ v1.2 的 −12.1 pp 稳健）；
   但**两跑直接差 1.21 pp 才是声调侧的种子分辨率** ⇒ **1 pp 级声调"改善"不可信**。两处文字都按 `retrain-variance.md §10.3` 的"该用哪个数"表重写。
5. **新增运行时瘦身指针**（用户 20:45 提问"运行时太大，像蚂蚁心脏拖恐龙"）：结论 = **诊断成立**：模型只占进程内存 **1 %**、**前端占 99 %**（英文栈 spacy+torch ≈330 MB、中文字典 ≈270 MB），我们只瘦了模型（330 MB → 8.46 MB）而**前端一行没动**；上游 Kokoro 官方栈更大（torch + transformers + 82M fp32）。
   三条路线：**A 惰性前端**（5 行、6392→2433 ms、953→589 MB，已实测零风险）/ **B 借 sherpa-onnx**（估 100–250 MB，但我们的图是 voice 索引 + 图内选行、它要外部 style 向量 ⇒ 须先做"只导出不重训"改造 + 重跑符号表/读音金标/声调三套门）/ **C 自研 runner**（估 150–300 MB）。
   写入位置：`index` 的「下一阶段 = 工程/产品面」卡（一段）+ `directions#nextsteps` 的同一行（一段），都标注 **B/C 的内存是量级估计、未实测**。出处 `product-levers.md §14`。
6. **审计**：`NUMBERS-AUDIT.md` 新增 **§0c（R13–R20）**，并注明它**取代 §0b 的 R8/R10/R11**（R8 是旧的在飞状态、R10 是 18:55 旧时间戳、R11 是旧的"此刻"文案）。

## 2. 8 页各改在哪（一句话）

| 页 | 改了什么 |
|---|---|
| `index.html` | 30 秒版：音质线已收口 + **两条读数下限（对基线 0.64 pp / 两跑 1.21 pp；`d`=0.0003⇒K2）** + 在飞/已落盘 + 下一阶段=工程面（**含运行时瘦身 §14 一段**）；`#now` h2 与两张卡同步；地图行状态更新；时间戳 ×2 |
| `results.html` | **`#caliber3` 六行 → 八行（v1.2 两行绿）** + `viewBox` 430 + 图注改口径 + 出处补 `onsetw_sensitivity.json`；`#v12` 四件事卡的 ② 理由改正；时间戳 ×2 |
| `experiments.html` | `#method` 重训方差卡「三半→四件」+ 空臂两跑行（d=0.0003/K2 + 声调两口径 + 系统性偏移的更正）；③ 改"已跑完两跑"；`#b1` 下一步卡补一句；时间戳 ×2 |
| `directions.html` | `#nextsteps`「还剩什么」行改"空臂跑完 + d=0.0003 K2 + T4 在训"、建议行改"已收口"、**新增"下一阶段=工程/产品面"行（含运行时瘦身三路线）**、h2/`toc` 由三句改五句；时间戳 ×2 |
| `reference.html` | `#g-var` 口径更新（d/K2 + 声调两口径 + 系统性偏移）；出处表 **F 组两行**（空臂两跑 / 运行时瘦身 §14）、`build_data` 行与维护卡补状态/侧栏契约；时间戳 ×2 |
| `dashboard.html` | **把指标字典拆成独立小节 `#dict`**（h2 2→3）+ `toc` 加一条；顶栏/页头/状态提醒/页脚把"快照 17:23"与"此刻"拆开写（此刻 = 空臂两跑跑完、T4 在训）；时间戳 ×2 |
| `pipeline.html` / `background.html` | **只改时间戳**（正文未动） |
| `assets/site.js` | 顶部新增自包含侧栏 IIFE（收集 h2 / 注入 `<aside id="sidebar" class="sidebar">` / IO 高亮 / 平滑滚动 / reduce-motion）；`node --check` 通过 |
| `assets/site.css` | 末尾新增侧栏布局 + `has-sidebar` 正文右移 + `min-width:1201px` / 窄屏 `display:none` / present / print 规则 |
| `README.md`（deck 自己的） | 快照、目录树（site.css/js 职责）、页职责（dashboard 三节、results 三口径含 v1.2）、F4 图清单（8 行 + 反解映射 + 新数据源）、§5 加侧栏/验收脚本、§6 新增第 11 条（数字型 SVG 坐标必须反解）、§7 两条新禁令 |
| `NUMBERS-AUDIT.md` | 新增 §0b（R1–R12） |

## 3. 数据从哪来（每个新数字 → 文件 + 字段；**不许自己算、不许圆整**）

| 数字 | 出处（可 `grep` 的字段） |
|---|---|
| v1.2 三档 **zh 27.77 / 5.79 / 0.58**、**cs 25.00 / 8.31 / 4.25** | `.tmp/bench/night/onsetw_sensitivity.json` → `onsetw.zh["-1"\|"0"\|"1"].t4_rate` = 0.2777/0.0579/0.0058、`onsetw.cs` = 0.25/0.0831/0.0425；`reference/research/v12-release.md §3`（"曲线侧 span −1 / span +1"两行 + 文末"三档全部改善"）；`baseline/v1.2_manifest.json` 的 `note`（逐字列出三档） |
| 摆幅 **27.2 / 20.8 pp** | 派生：27.77−0.58 = 27.19、25.00−4.25 = 20.75（与图上已有"摆幅"列同取 1 位小数；**不是实测**，页面写的是"摆幅"） |
| 图上坐标 `x = 179.974 + 18.502×rate`、v1.2 的 `190.7 / 287.1 / 693.8`、`258.6 / 333.7 / 642.5` | 派生（反解 18 个已有点，最大偏差 0.07 px）；复算片段见 §6 |
| 空臂 rep1 **曲线侧 T4 zh 17.26 %**（→ `t_noise` 0.64 pp）、**cs 15.05 %**（−0.13 pp）、`low_rate` 23.62 % | `reference/research/retrain-variance.md §9` 表；`.tmp/bench/v2/null2000_rep1_tone_l0v2.json`（`t4_rate` 0.1726）；`eval-power-protocol.md §8.3`"首个读数（18:10）" |
| 空臂 rep1 **配对 UTMOS zh +0.0117 [−0.0054,+0.0286]、108/90/2、3.5860→3.5976**；en +0.0077、cs −0.0023 | `retrain-variance.md §9.1` 表；`.tmp/bench/v2/null2000_rep1_pair.json` |
| **rep1 18:10 训完** | `.tmp/logs/null2000_rep1_train.log` 末行 `done` + 文件 mtime + §9 标题 |
| **rep2 在训、≈19:50 结束** | `.tmp/logs/null2000_rep2_train.log`（19:06 已到 step 1300、2.6 s/步、剩 700 步≈30 min）——**ETA 是线性外推，页面写"≈"** |
| **T4 排队、≈22:45** | `.tmp/logs/t4_probe.log` 仍是 12:04 的旧探针；T4 排在空臂链之后（`t4_watch.sh`）——**同样是外推，页面写"≈"且只作记录** |
| 工程/产品面：首次出声 **约 6 s（6.1–6.4）**、前端 **5.2 s**、惰性 `en_callable` **5 行 / 6.4→2.4 s / 953→589 MB**、句间 **0.76–0.94 s（19.8 %）**、长句接缝 **870 ms**、29 条电池 **5 类硬 ERR** | `reference/research/product-levers.md` §0（一句话）、§1（候选总表 6392 ms / 953 MB / 5 行）、§2.2–§2.3（分解与三种形态）、§3.2（10 ms 能量帧实测）、§4.2（输入电池）、§10（排序）；复现脚本 `.tmp/bench/lever2/product_probe{,2,3,4,5,6}.py` |
| 空臂 **`d` = 0.0003**（zh，[−0.0167, +0.0160]、102/98/0、p 0.832）⇒ **K2** | `.tmp/bench/lever2/null_rep_pair.json` → `buckets.zh.{delta,ci_lo,ci_hi,better,worse,tie,p}`；`retrain-variance.md §10.1/§10.2`；判据阈值见 §6 + `eval-power-protocol.md §8` |
| 两跑**相对 v1.1 各 +0.011…+0.012**（rep1 +0.0117、rep2 ≈+0.0114）⇒ 系统性上移 | `retrain-variance.md §10.2` 逐字 + `.tmp/bench/v2/null2000_rep{1,2}_pair.json` |
| 声调：rep1 **0.1726** / rep2 **0.1847** / 基线 **0.1790** ⇒ `t_noise` **0.64 pp**、两跑直接差 **1.21 pp** | `retrain-variance.md §10.3` 表 + `.tmp/bench/v2/null2000_rep{1,2}_tone_l0v2.json`（`t4_rate`） |
| 空臂时间线：rep2 **19:43 训完 / 20:02 评测完 / 链 `DONE`** | `.tmp/logs/null_arm.log` 末行 `[2026-11-17 20:02:43] DONE`；`.tmp/logs/null2000_rep2_train.log` 末行 `done` |
| T4：**20:03 启动 / K0/K0b 过 / 20:05 起训 2000 步 / 含评测 ≈22:20** | `.tmp/logs/t4_{k0_smoke,k0,watch,nohup}.log` + `.tmp/logs/t4_train.log`（20:59 step 1250、2.61 s/步 ⇒ 训练段 ≈21:35） |
| 运行时瘦身：模型 **1 %** vs 前端 **99 %** 进程内存；英文栈 **≈330 MB**、中文字典 **≈270 MB**；A **6392→2433 ms / 953→589 MB**；B 估 **100–250 MB** | `reference/research/product-levers.md §14.1–§14.6`（§14.2 表、§14.3 A 路线、§14.4 三路线、§14.5 图签名不兼容、§14.7 未核实 7 条） |
| 快照 **18:55（第二十二轮）** | 本轮统一改动（`grep -c` 每页 2、旧串 0 命中） |

## 4. 口径与纪律（照抄，别自行改）

1. **v1.2 只许写「三声读法更准；可听性未达判据」**；**全站禁止**"v1.2 听起来更好 / 更好听 / 人耳已通过"。耳朵记录只写三包 24 句 0 句更差 + 预注册 ≥6/8 未达。
2. **三声判错率必须带口径**：**曲线侧**（对预测 F0 曲线，L0-v2 判官）与**音频侧**（渲染波形反推 F0）是**同名不同量**（同一臂差约 5 倍），不许互换、不许相乘、不许跨口径比较；且**不许只引 span 0**（三档一起报）。
   ⚠️ `baseline/v1.2_manifest.json` 的 `metrics.g3.tone` 是 **legacy 口径**（量"像不像教师"，v1.2 修三声后它**必然变差**）——**不能**用来引三档，三档只认 `onsetw_sensitivity.json` / `v12-release.md §3`。
3. **RTF 只认门径口径 1T 35.3× / 2T 53.2× / 4T 71.8×**（`baseline/v1.2_manifest.json` 的 `metrics.rtf`）；34.7/50.7、34.3/49.8 只作历史，不同时点不混用。
4. **自然度臂间不可排序**（±0.05 是全局平移）；臂间差 <0.03 一律写"未分辨"。
5. **"赢了"≠"机制成立"**：边界时长层 WIN 是真的、机制被推翻，凡是"收益来自边界被拉长"的写法都是 bug。
6. **两条读数下限是"分辨率"不是"改进"**，且三个量**各不相同、不许互换**：
   - **`d` = 0.0003**（两次 run 之间，K2）——量的是**种子抖动**；
   - **对基线偏差 0.64 pp**（`t_noise`，声调）——量的是**单跑对基线**的漂移；
   - **两跑直接差 1.21 pp**（声调）——这才是**声调侧的种子分辨率**（1 pp 级声调差不可信）。
   旧写法"单重复分辨率约 0.6 pp"**已作废**，别再写。
7. **"+0.012 是系统性偏移，不是抖动"**：两次空臂相对 v1.1 都是 +0.011…+0.012、彼此只差 0.0003 ⇒ 增值门第一条被"同形状再训 2000 步"填满。**不许**再写"落在什么都不改的抖动里"；结论仍是"UTMOS 不给臂排序"。
8. **B/C 路线的内存是量级估计**（sherpa-onnx 100–250 MB、自研 150–300 MB）：页面必须带"估/未实测"，不许写成实测；A 路线（5 行、589 MB）是实测。
9. **在飞/排队只写"进行中 + ETA + 判据"，ETA 必须带"≈"并注明是线性外推**；不许把排队写成在跑、不许给 queued 的 run 编读数。
10. **生成图旁的引擎级数字由生成器写**（森林图 / 全局平移图 / 可听性图的"读数摘要"）；手写文案只留定性判断。
11. **`data-tip` 里禁止 ASCII 双引号**（会提前关闭属性、把整张 SVG 拆成文本）；要引号用 `&quot;` 或中文引号。改完用 headless Chrome `--dump-dom` 数 `<svg>`/`</svg>` 配平。
12. **数字型 inline SVG 的坐标必须可反解**（第 11 条纪律）：先解出线性映射再算新点，别手估。
13. **8 句读数只能当体检**；**零外链**（`grep -n "http" *.html` 必须为空）；**写第二遍就是 bug**（每类事实一个归属）。
14. **禁写自报上下文百分比**（AGENTS §7.6）。

## 5. 自检方法（本轮全绿；下一轮照跑）

```bash
cd /Users/greener/project/paradee-zh
python3 .tmp/bench/deck/linkcheck.py          # → "8 pages, 0 bad links"（exit 0）
python3 .tmp/bench/deck/check_sidebar.py      # → "8 pages, 45 h2 collectable (min per page = 3), 0 bad"（exit 0）
cd reference/pipeline-deck
node --check assets/site.js                   # → 无输出 = 语法 OK
grep -n "http" *.html                         # → 空（零外链）
grep -c "18:55（第二十二轮）" *.html           # → 每页 2
grep -n "17:30" *.html                        # → 空（旧快照串 0 命中）
python3 - <<'EOF'   # div/section/svg/span 配平 + 重复 id
import re,io,glob
for p in sorted(glob.glob('*.html')):
    s=io.open(p,encoding='utf-8').read()
    pairs=[('<div','</div>'),('<section','</section>'),('<svg','</svg>'),('<span','</span>')]
    ids=re.findall(r'id="([^"]+)"',s); dup=[i for i in set(ids) if ids.count(i)>1]
    print(p, [ (s.count(a),s.count(b)) for a,b in pairs ], 'dup:',dup or 'none')
EOF
```

**几何复算（活 1 的坐标不是手估的，这是复现脚本）**：

```bash
cd /Users/greener/project/paradee-zh
python3 - <<'EOF'
# 反解 x = a + b*rate：x1 = 「+1 帧」读数（率小、靠左）、x2 = 「−1 帧」读数（率大、靠右）
p1=(5.39,279.7); p2=(34.83,824.4)                      # v1.1·zh 的两端点
b=(p2[1]-p1[1])/(p2[0]-p1[0]); a=p1[1]-b*p1[0]
print('a=%.3f b=%.3f'%(a,b))                            # a=179.974 b=18.502
for name,r1,r0,r2 in [('v1.2 zh',0.58,5.79,27.77),('v1.2 cs',4.25,8.31,25.00)]:
    print('%s: line %.1f→%.1f, circle %.1f'%(name,a+b*r1,a+b*r2,a+b*r0))  # 190.7→693.8 / 287.1 ; 258.6→642.5 / 333.7
EOF
```

**真浏览器侧（本轮做过）**：

```bash
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
# ① 侧栏是否真的注入 + 条目数（8 页）
for p in index background pipeline dashboard results experiments directions reference; do
  "$CHROME" --headless --disable-gpu --no-sandbox --virtual-time-budget=3000 --dump-dom \
    "file://$PWD/reference/pipeline-deck/$p.html" | grep -c 'id="sidebar"'
done
# ② 版式：宽屏有侧栏 / 窄屏整列消失（截图落 /tmp/deckchk，别落 deck 目录）
"$CHROME" --headless --disable-gpu --no-sandbox --hide-scrollbars --virtual-time-budget=4000 \
  --window-size=1440,1000 --screenshot=/tmp/deckchk/wide.png "file://$PWD/reference/pipeline-deck/index.html"
"$CHROME" --headless --disable-gpu --no-sandbox --hide-scrollbars --virtual-time-budget=4000 \
  --window-size=1100,800  --screenshot=/tmp/deckchk/narrow.png "file://$PWD/reference/pipeline-deck/index.html"
# ③ 整页高窗口截图（比"程序化滚动后再截"可靠：老版 headless 程序化滚动后截图常空白）
"$CHROME" --headless --disable-gpu --no-sandbox --hide-scrollbars --virtual-time-budget=8000 \
  --window-size=1440,9000 --screenshot=/tmp/deckchk/tall.png "file://$PWD/reference/pipeline-deck/directions.html"
```

**生成器**：本轮**没有新增实验臂**，所以 `tools/build_figures.py`（F1 森林图 9 臂 / F6 平移图 / F7 可听性图）与 `tools/build_data.py`（看板）
**都没有重跑**，`assets/{fig_forest,fig_shift,fig_audib}.svg` 与 `assets/data.js` 保持上一轮产物。下一轮若加臂/刷新曲线，按 README §4 跑生成器，
并 `ls -la` 确认三个产物非零、产物内"读数摘要"是生成物。

## 6. 没做到 / 不确定 / 风险（**本轮发现但没改的，按边界都不许在这轮动**）

1. **`data.js` 仍是 17:23 快照**（20 run / 1735 点）：看板里**空臂 rep1 仍显示「训练中」**，而它 18:10 已训完、rep2 已在训。
   本轮**刻意没有重生成**（`build_data.py` 的 RUNS 里 `null1: running` / `null2: queued` 要改成 `done` / `running` 才truthful，且会牵动"20 run / 1735 点"这组数字的多页文案），
   改用**文案层面**"快照 vs 此刻"两句话避免自相矛盾。**下一轮建议重生成并同步 4 处数字**（dashboard 顶栏/页头/状态提醒/页脚 + index 地图 + reference maintain）。
2. **两个 ETA 是外推**：rep2 ≈19:50、T4 ≈22:45。页面已写"≈"并注明"只写记录"。**真读数要看 `.tmp/logs/null2000_rep2_train.log` 的 `done` 行**，别把 ETA 当结果。
3. **空臂的音频侧 `t_noise` 仍是空白**（上游链 `--skip tone`、L0-v2 判官只判曲线侧）。页面已写"音频侧同口径未测"，**不许把"音频侧噪声更小"写成实测**（那是推断，基数 2.28 % 比 17.90 % 小 8 倍）。
4. **`t_noise` 只有 1 个重复**：0.64 pp 里分不出"方向性偏移"与"随机抖动"，**不能换算成 sd**；`d`（K1/K2）要等 rep2。页面三处都写了这条限制。
5. **侧栏"滚动高亮"没有逐帧截图证据**：老版 headless 在**程序化滚动后截图会得到空白页**（试过 `--run-all-compositor-stages-before-draw`、
   禁过渡、`--headless=new`、`virtual-time-budget`，均不稳定），所以高亮只用 **IO 逻辑 + dump-dom + 整页高窗口截图**验证（整页截图里高亮项确实落在"视口 25 %–35 % 带"对应的那一节）。
   **建议下一轮用真人浏览器滚一遍**（尤其 `experiments.html` 14 节与 `#log` 的折叠区、`dashboard` 3 节）。
6. **窄屏是"整列隐藏"而不是折叠按钮**（用户允许二选一）。代价：≤1200px 时只有页头 `.toc` chips 可用；**`pipeline/background/results/...` 的 chip 列表比侧栏长**，但其中
   `results` 的 chips 是手写摘要（不是全量）⇒ 窄屏下 `results#d-vs-b` 这类"只挂在侧栏里"的小节**在窄屏没有入口**（宽屏有）。若在意，下一轮把 `.toc` 补全。
7. **`results#ceiling` 的上界卡/三桶差距图仍用 v1.0 学生读数**（3.72 / 4.37 / 4.05），而 v1.2 的 zh 是 3.5709。它属"上界"小节、不是版本对比表，**本轮未动**；
   下一轮若要改，必须整节按同一批 600 句重算（别只换一个数，否则图内自相矛盾）。
8. **`results#v11` 的"交付口径的客观面"表仍只有 v1.0 / v1.1 两列**（理由见 §1 活 1 的表）。若用户认为"任何版本对比表都必须有 v1.2"，那就该把 v1.2 列也加进去（数字在 `#v12` 全表里都有现成的）。
9. **`experiments#dead` 的"22 条"、`#q-target` 的"10 条候选"等计数**本轮没复核（不属于三件活）；上一轮 `NUMBERS-AUDIT §0` 已对过账。
10. **round 23**：`results#ceiling` 仍为 v1.0 学生读数、其余 7 页快照串仍 2026-11-17 21:00（见 §0e）；`experiments.html:698` 的 `§18` 引用仍在（不在授权范围）。
11. **仓库其它文件一个字没动**（`reference/research/`、`ROADMAP.md`、`CHANGELOG.md` 等）；`git status` 里 deck 之外没有新增/修改文件；
    临时截图与临时 HTML 副本都在 `/tmp/deckchk/`（**不在 deck 目录**，可删）。

## 7. 下一轮待办（按优先级）

1. **空臂收尾回填（最近的一件事）**：rep2 落盘后先看 `.tmp/logs/null2000_rep2_train.log` 的 `done` 行 → 算 `d = |UTMOS(rep2) − UTMOS(rep1)|`（zh，200 句/桶，配对自举，见 `retrain-variance.md §6`）
   → 判 **K1（d ≥ 0.020）/ 中间带 / K2（d ≤ 0.010）**（`eval-power-protocol.md §8`）→ 回填 `index#now` 的读数下限卡、`experiments#method` 三半表、`reference#g-var`、`directions#nextsteps`。
   ⚠️ 回填时 `t_noise` 要按新定义取**两个 run 的较大者**（`eval-power-protocol.md §8.3` 表），别只留 rep1 的 0.64。
2. **T4（≈22:45）**：它是"改变时间轴"的臂，UTMOS 管不了可听性（`eval-power-protocol §8.2`），页面只许写"节奏/拖沓"、耳测走**否决式**；出数后进 `experiments#q-tone` 或新小节 + `directions` 泳道。
3. **看板重生成**：`tools/build_data.py` 的 RUNS 把 `null1` 改 done、`null2` 改 running，重生成 `assets/data.js`，同步 4 处文案（见 §6-1）。
4. **`product-levers` 若用户拍板开工**：它是**工程/产品面**的底稿（未开工）。开工时 deck 只负责"判据与排序"页面的同步，**不要**把预期收益写成实测。
5. **v1.3 候选（D）**：已判 WIN 但不替换，**本轮不需要再动**；只有新证据（耳朵包 / 新一轮对照）才重开。
6. **生成器**：若新增臂，改 `tools/build_figures.py` 的 `ARMS` 并重跑（**别手改 BEGIN/END fig:forest 区块**）。
7. **可选**：把侧栏补成"二三级目录"（现在只收 h2）——但会撞上"窄屏只有 `.toc`"的不对称，改之前先想清楚。

## 8. 历史回合（前 21 轮）

- 第二十一轮（v1.2 发布同步、边界层机制更正、UTMOS 全局平移、重训方差、可听性阈值 F7、覆盖式 `NUMBERS-AUDIT`）见 **`NUMBERS-AUDIT.md` §0/§0b** 与 CHANGELOG 的对应条目；旧 HANDOFF 的细节已压缩进本文件 §4 的口径纪律与 `reference.html#sources` 的出处表。
- 第十八轮的结构性重构（每页唯一归属、满屏 hero 改顶栏、去重表）见 `ROUND18-PLAN.md`。
- 更早的时间流水在 `experiments.html#log`（折叠附录，原锚点 `#round13…#round17`、`#night`、`#e2`、`#p2`、`#harm`、`#f0` 全部保留）。

## 9. 规模参考（`git diff --stat`，本轮的改动量）

| 文件 | 行数（前 → 后） | 结构变化 |
|---|---|---|
| `results.html` | 643 → 653 | `#caliber3` SVG 重写（6 行→8 行、viewBox 430）+ 图注 + 一处口径修正 |
| `site.js` | 485 → 563 | **+78 行**：顶部自包含侧栏 IIFE |
| `site.css` | 345 → 372 | **+27 行**：侧栏布局 / has-sidebar / 媒体查询 / present / print |
| `index.html` | 133 → 157 | +24 行：30 秒版 +2 段、`#now` +2 卡、地图行 |
| `reference.html` | 296 → 312 | +16 行：`#g-var`、出处表 F 组、维护卡 |
| `README.md` | 179 → 189 | +10 行：F4 / 侧栏 / 纪律第 11 条 / 两条禁令 |
| `NUMBERS-AUDIT.md` | 165 → 187 | +22 行：§0b（R1–R12） |
| `dashboard.html` | 173 → 179 | 指标字典拆节 + 快照/此刻拆分 |
| `directions.html` | 406 → 412 | nextsteps 行改写 + 新增一行 |
| `experiments.html` | 1046 → 1050 | method 表 +1 行、两处措辞 |
| `pipeline.html` / `background.html` | 406 / 258 | **只改时间戳** |
| `results.html`（round 23） | 653 → 655 | 三桶锚点图整块重写（v1.2 柱 + 图注对照）+ 快照串 ×2 |
| `NUMBERS-AUDIT.md`（round 23） | 217 → 240 | 新增 §0d（R21–R31） |
| `HANDOFF.md`（round 23） | 323 → 366 | 顶部注记 + §0e + §6 第 10 条 + §9 三行 |

合计 `git diff --stat`：**13 files changed, 542 insertions(+), 268 deletions(-)**（`HANDOFF.md` 整体重写 459 行变动；其余：`assets/site.js` +78 / `site.css` +27 / `results.html` +62 / `index.html` +34 / `dashboard.html` +32 / `reference.html` +26 / `README` +24 / `NUMBERS-AUDIT` +22 / `directions.html` +22 / `experiments.html` +16 / `background.html` 与 `pipeline.html` 各 4）。
**没有 `git add` / `git commit`**（root 统一提交）。
