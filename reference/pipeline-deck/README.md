# pipeline-deck — 项目讲解站（8 页 · 离线 · 零外链）

给**没有语音背景**的读者看的 Paradee-zh 讲解站：8 个 HTML 页 + 本地 `assets/`，**不需要服务器、不需要联网、没有 CDN 和 web font**。
直接 `open reference/pipeline-deck/index.html` 就能读。

> 这是**给接手的人看的地图**，不是第二个站点：每页只写"它管什么、看图去哪、改动碰哪里"。
>
> **另一条线**：[../exp-report/](../exp-report/index.html) 是给**读者**看的实验汇报单页
> 内容快照与口径以页面页脚为准（当前 **2026-11-19 10:45 · 第二十二轮续记**，8 页全部）。

---

## 1. 现在是什么

```
reference/pipeline-deck/
├── index.html         # 一屏导航 + 在飞/未决（不再是"单文件内联所有内容"）
├── background.html    # 背景与对标
├── pipeline.html      # 方法与管线
├── dashboard.html     # 训练看板（交互曲线）
├── results.html       # 数字：交付物 / 门禁 / 尺子 / 上界
├── experiments.html   # 怎么证明：结论先行 → 路径图 → 按问题分节 → 负结果 → 附录日志
├── directions.html    # 决策：判决泳道 / 现状 / 未决 / 机会地图
├── reference.html     # 术语表（26 词）+ 数字出处 + 站点维护
├── assets/
│   ├── site.css       # 全部样式（浅色纸感，单主色墨蓝；含左侧「本页目录」布局）
│   ├── site.js        # 左侧本页目录（R22，自包含）/顶栏/进度条/reveal/看板绘图/折叠锚点展开
│   ├── data.js        # 看板数据（window.DECK_DATA，"生成物"，见 §4）
│   ├── fig_forest.svg # F1 森林图的独立副本（生成物，页面里用的是同源 inline 版）
│   └── fig_shift.svg  # F6 全局平移图的独立副本（生成物，同上）
├── tools/
│   ├── build_data.py  # 日志 → assets/data.js（唯一生成器）
│   └── build_figures.py # 判决 JSON → F1 森林图 + F6 全局平移图（唯一生成器；图下的「读数摘要」也由它写）
├── HANDOFF.md         # 每轮交接：改了什么、口径纪律、自检脚本、风险
├── ROUND18-PLAN.md    # 第十八轮的结构性重构方案（逐页诊断 + 去重表 + 补图计划）
├── NUMBERS-AUDIT.md   # round 21c 的逐数字对账表（945 条断言 → 证据；已修清单）
└── README.md          # 本文件
```

规模参考：8 页合计 ≈2,800 行；**零图片文件**，所有图表都是 inline SVG / Canvas / CSS。

---

## 2. 每页只管一类事实（唯一归属）

这是第十八轮定下的**去重规则**：同一个事实只在一页写全，其他地方给"一行结论 + 链接"。新增内容前先查这张表，**写第二遍就是 bug**。

| 页 | 唯一职责 | 不该出现在这里的 |
|---|---|---|
| `index.html` | 一屏导航 + **在飞/未决**（≤6 行结论，各带链接） | 全量读数、判决细节 |
| `dashboard.html` | **过程**：六张联动小图 + 指标字典 + 四条曲线怎么读（交互） | 结论、门禁判定 |
| `background.html` | **为什么**：两个模型 / 原论文 / 我们改了什么 | 方法细节、交付数字 |
| `pipeline.html` | **怎么做**：两半解耦、帧阶梯、语料、训练链（含 4 张方法图） | 判决、质量数字 |
| `results.html` | **数字**：四版交付物、体积/参数构成、五道阶段门 + 四道优化门、五把尺子、**三口径图（含 v1.2 两行）**、四臂表、上界 | 决策、时间流水 |
| `experiments.html` | **怎么证明的**：结论先行（森林图）→ 路径图 → **记账法（含 ④ 全局平移 / ⑤ 重训方差 两条"怎么判断"的证据）** → 按**问题**分节的判决 → 负结果总表 → **附录：轮次时间流水** | 交付数字全表（给链接） |
| `directions.html` | **决策**：14 条研究线的判决泳道、现在在哪、未决项、stage-1 重渲染、WebGPU、机会地图 | 实验设计细节 |
| `reference.html` | **对照**：术语表（人话→技术名→精确口径）、数字出处索引、维护约定 | 叙事与结论 |

主要锚点（外部链接常指这里，**改名前先全局 grep**）：
`results.html#ship / #budget / #candidates / #v12 / #v11 / #v111 / #gates / #eval / #caliber3 / #ceiling`、
`experiments.html#forest / #path / #method / #shift / #audibility / #q-tone / #q-natural / #b1 / #pr0 / #q-target / #q-capacity / #q-side / #dead / #s1b / #log`（附录内保留原 `#round13…#round17`、`#night`、`#e2`、`#p2`、`#harm`、`#f0`）、
`directions.html#lanes / #nextsteps / #defects / #rerender / #webgpu / #map`、`reference.html#glossary / #sources / #maintain`。

---

## 3. 第十八轮新增的 5 张图

| # | 图 | 位置 | 怎么来的 | 数据出处 |
|---|---|---|---|---|
| F1 | **森林图**：6 臂 × zh/cs 的配对 Δ UTMOS + 95% CI + 零线 + 地板带 | `experiments.html#forest` | **生成物**：`tools/build_figures.py` | `night/{V6,V5,ONSETW,FULL_ARM}_VERDICT.json`、`v2/tonerep_v4_pair.json`、`night/paired_2k.json`、`a1p-probe-2k.md §13.1`（8k CI） |
| F2 | **预算构成**：参数 4.232M + 3.653M、fp32→int8、9/10 MB 门 | `results.html#budget` | 手写 inline SVG | `pipeline-anatomy §1`、`ROADMAP §7.1/§8`、`v12-candidate.md §5` |
| F3 | **判决泳道**：14 条研究线 → 有收益/在飞/未跑/关线 | `directions.html#lanes` | 手写 HTML 网格（`.swim`） | `run-state-2026-11-17.md §1` + 各线证据文件 |
| F4 | **三口径区间图**：T4 率在 span −1/0/+1 帧下的区间条（**8 行：zh / cs 各自「v1.1 → v1.2 → 候选 A → 满臂 8k」**，v1.2 两行为绿） | `results.html#caliber3` | 手写 inline SVG，坐标由反解的线性映射 `x = 180 + 18.5 × rate` 算出（18 个旧点复算偏差 ≤0.07 px） | `v2/judge_sensitivity.json`、`night/full_sensitivity.json`、**`night/onsetw_sensitivity.json`（v1.2 两行）**、`v12-release.md §3` |
| F5 | **实验路径图**（git graph 式）：主干交付线 + 9 条支线的分叉/证否/推进 | `experiments.html#path` | 手写 inline SVG（坐标手工排） | 各问题节读数（V4/V5/V6/ONSETW/FULL_ARM/plateau §9/int4-capacity §6–§8） |
| F6 | **全局平移图**（第二十一轮新增）：6 个 2000 步臂的"最差 25% / 最好 25%"逐句 ΔUTMOS + 秩相关 | `experiments.html#shift` | **生成物**：`tools/build_figures.py` | `reference/research/utmos-is-a-global-shift.md` 的结论表（六臂 × 200 句 zh） |
| F7 | **改动量 ÷ 耳朵门槛**（第二十一轮 d 新增）：4 类剩余杠杆的"声学剂量相当于几倍可听阈值"条形图（1× = 刚好听得出） | `experiments.html#audibility` | **生成物**：`tools/build_figures.py` | `reference/research/audibility-thresholds.md` §1/§2/§4 |

另有既有图保留：`pipeline.html` 4 张方法图、`background.html` 2 张、`results.html` 三桶锚点 / 上界 / 四道门仪表、`experiments.html` TiTL 堆叠条与 P-R0 表、`directions.html` 机会地图、`dashboard.html` 6 张联动小图 + 4 张 sparkline。

**图注要求**：每张图必须有一句"这张图说人话是什么"，并给文件级出处上标。**没有落盘的数字不许画**（F1 里真正缺 CI 的只有 B 的 cs，画 ◆ 点估计）。

---

## 4. 两个生成器（唯一允许的"改数据/改图"入口）

### `tools/build_figures.py` → F1 森林图 + F6 全局平移图
```bash
cd /Users/greener/project/paradee-zh          # 仓库根
python3 reference/pipeline-deck/tools/build_figures.py
```
- **F1**：读上面那 6 类判决 JSON（现含 `V7B_VERDICT.json` = 第八臂「边界层」、`V3B1_VERDICT.json` = 第九臂「D」），现算点/CI/颜色，生成 **一个** inline SVG + **图下的「读数摘要」段落**，
  写入 `experiments.html` 的 `<!-- BEGIN fig:forest … -->` 与 `<!-- END fig:forest -->` **之间**，同时落 `assets/fig_forest.svg`。
- **F6**：读 `utmos-is-a-global-shift.md` 里的六臂表（那六个 ρ / 四分位读数是唯一落盘处），生成"最差 25% vs 最好 25%"条形图 + 生成式读数摘要，
  写入 `<!-- BEGIN/END fig:shift -->`（`experiments.html#method` 下方）并落 `assets/fig_shift.svg`。
- 颜色语义由 CI 决定：下界 > 0 绿、上界 < 0 红、跨 0 墨蓝、无 CI 紫 ◆。
- ⚠️ **不要手改这段 SVG，也不要手写图下的「读数摘要」**——它就是上一轮"prose 手写数字与图上不一致"的修法：**arm 级数字一律由生成器写**，手写文案只留定性判断。它最早一版是手写导致与证据脱节（v4 的 CI 明明在盘上却被画成"无 CI"）。
- 加/换臂：改脚本顶部的 `ARMS` 与数据加载，**每臂必须能指回一个 JSON**；没有落盘就读不到，会画成"（无落盘读数）"。
- F6 的数据源是**文档表**（不是 JSON）：换/加臂时改 `SHIFT` 列表并同步 `reference/research/utmos-is-a-global-shift.md`，两边必须一致。

### `tools/build_data.py` → `assets/data.js`（训练看板）
```bash
python3 reference/pipeline-deck/tools/build_data.py
# 输出示例：runs=15 points=1591 bytes=74866 / nodata: none
```
- 只解析 `RUNS` 表里的日志（每 50 步一行 + `EVAL` 行），每 run 下采样到 ≤1200 点，**只重写 `assets/data.js`**，不动 HTML。
- 契约（与 `site.js` 绑定）：`run.id` 必须保留 `m3 / stage1 / stage2 / pr0`（底部四张小图按 id 取数）；`status ∈ done|running|nodata`；序列键必须是 `site.js` 的 `METRICS` 白名单。
- 「训练中」只应出现在**真正在跑的那一个** run 上；本轮唯一在跑的是**空臂 rep1**；`queued`（空臂 rep2 / T4）**只表示排队、不带任何读数**，状态渲染由 `site.js` 处理。
- ⚠️ `data.js` 是**解析时刻的快照**，不是实时数据；训练器用 `--tag` 写同名日志，旧 run 的曲线可能被覆盖。

---

## 5. 刷新流程

**A. 有新的判决/回填在飞（最常见）**
> 左侧「本页目录」是 `site.js` 自动收集 `section.sec` 里的 `h2` 生成的：**加/删/改小节标题都不用动它**，
> 但每页要保证 **≥3 个 `h2`**（`dashboard.html` 因此在第二十二轮把「指标字典」拆成了独立小节）；
> 验收脚本：`python3 .tmp/bench/deck/check_sidebar.py`（8 页 × 引入 css/js × h2 数 × 生成器契约）。

1. 数字只从证据文件抄（见 §6 第一条），改对应页：`experiments.html`（怎么证明）、`directions.html`（泳道/未决）、`results.html`（若有交付数字）、`index.html`（在飞/未决三行）；
2. 若判决进了森林图 / 全局平移图的臂之一 → 跑 `tools/build_figures.py`（**图下的读数摘要也会一起重写**）；
3. 跑 §7 自检；
4. 在本轮结束前更新 `HANDOFF.md`（改了什么 + 未完成 + 风险），**不 commit**（root 统一提交）。

**B. 训练又跑了新曲线**
1. 改 `tools/build_data.py` 顶部 `RUNS`（只改状态/日志路径，别动四个保留 id）；
2. `python3 reference/pipeline-deck/tools/build_data.py`；
3. `dashboard.html` 的「数据快照」文案按 `meta.built` 同步（本轮是 20 run / 1718 点 / 16:40）。

**C. 只改文案/术语**
1. 新术语加进 `reference.html#glossary`（人话 → 括号技术名 → 精确口径可折叠），正文首次出现处 `class="term-l"` 链过去；
2. 数字出处加到 `reference.html#sources` 对应分组（A 交付/B 实验/C 仪器/D 背景）；
3. 自检。

**自检脚本**：`HANDOFF.md §4`（站内链接 + 锚点 + div 配对 + assets 存在 + `grep -n "http" *.html` 必须为空 + `node --check assets/site.js`）。每页改完就跑，别攒。

---

## 6. 口径纪律（改任何页面之前先读这一节）

1. **数字只从证据文件抄**，不估算：`reference/research/{v12-candidate,next-defect-survey,a1p-probe-2k,duration-survey,hard-case-targeting}.md`、
   `.tmp/bench/**/*.json`、`.tmp/logs/*`、`out/listen/*/PACK.md`、`baseline/*_manifest.json`。
   每个数字旁边要有出处指针；**同一个数在不同文件里以哪个为准，先看上标**。
2. **在飞不写成结论**：只写"进行中 + 预计（ETA）+ 预注册判据"，并注明 ETA 是线性外推。
3. **负结果一条都不许删**：压缩只能进泳道 / 表格 / `<details>`，读数必须还在（`experiments.html#dead`）。
4. **候选不许删**：普通 2k 与加权 2k 都在册、都过验收；v7 判决前一个都不删。
5. **人耳没有结论就写"没有结论"**：全站禁止出现"人耳已通过"。
6. **单臂"自己的门没过"必须写出来**（例：加权 2k 的 `low_rate` +0.038 < 门 0.08 ⇒ 记"实测更强"，不记"机理被证实"）。
7. **改口径必须留痕**：给原门实测值 + 改判理由 + marker 首行（例：G1 从"无符号台阶"改成"下行"，原门 284.2 超线）。
8. **零外链**：不引 CDN / web font / 外链图片；新图表一律 inline SVG 或 CSS。
9. **生成图旁边的数字由生成器写**（第二十一轮起）：森林图 / 全局平移图的 `读数摘要` 是生成物；手写文案里不许再出现 arm 级数字，只能写定性判断——
   上一轮的缺陷就是"手写 prose 与图上数字对不上"。
10. **全站禁写"人耳已通过"**；v1.2 的耳朵记录是"三包 24 句 0 句更差、可听性判据未达到"，只许写"三声读法更准"，不许写"听起来更好"。
11. **数字型 inline SVG 的坐标必须能反解（第二十二轮起）**：`results#caliber3` 的行位置不是手估的，
    而是从**已有行**反解线性映射（`x = 180 + 18.5 × rate`，18 个旧点复算偏差 ≤0.07 px）再算新行；
    加一行时同时检查 **行距 ≥34 px**（现为 36）与 `viewBox` 高度（现 430，轴标签整体下移）。
12. **可听性口径（round 21e 起）**：**0.02 分档是混合结果 / 不稳定可辨**（候选 C +0.0207 → 1 好/6 平/1 差；8 句 CI 宽 [0.3 %, 52.7 %]）——**不许再给"耳朵分辨率"一个具体数值**；0.05 也从未测过（不是"已知听不出"）；"未发现劣化"必须同时给 **n 与 95 % 上界**（0/24 ⇒ 11.7 %、0/60 ⇒ 4.9 %）；"更好听"须 **n ≥ 60 且更好 ≥15、更差 ≤1**；**禁止**再出现"8 句 ≥6/8"。

---

## 7. 不许做的事（会静默出错）

- ❌ 手改 `experiments.html` 的 `fig:forest` 区块 → 用 `tools/build_figures.py` 重生成。
- ❌ 手改 `assets/data.js` → 改 `tools/build_data.py` 再跑。
- ❌ 改 8 个 HTML 的文件名或主要锚点 id（外部链接依赖它们；附录里的 `#round13…#round17` 也算）。
- ❌ 把临时文件（截图、临时 HTML、生成中间物）留在 deck 目录里。
- ❌ 在 `site.js` 里删掉"hash 命中折叠区就自动展开 `<details>`"那段（附录锚点靠它）。
- ❌ 别手改 `results#caliber3` 的行数/坐标而不重新反解 a/b：这张图的几何是**线性映射**，手估坐标会和轴刻度对不上。
- ❌ 别把 `.sidebar` 的窄屏行为改回"折叠按钮"：现在是 **≤1200px 整列 `display:none`**（页头 `.toc` chips 仍在），
  折叠态多一个坏掉的路径；要改先改 `assets/site.css` 顶部那段注释。
- ❌ 为了让页面好看改判决（例：把"原门超线 + 改判"写成"通过"）。

---

## 8. 已知坑

| 坑 | 现象 / 处理 |
|---|---|
| **附录是折叠的** | `experiments.html` 的 6 个轮次块在 `<details>` 里；靠 `site.js` 的 hash 展开逻辑落地。删了那段 = 外部链接跳到看不见的地方 |
| **手写坐标的 SVG（F5 路径图）** | viewBox 1000×700、行距 57–68 px，再加节点/长标签一定碰撞。改之前：把 SVG 抽成临时 HTML → headless Chrome 截图 → 看图找碰撞（临时文件记得删） |
| **看板是快照** | `data.js` 的 `meta.built` 是生成时刻；「训练中」不会自己前进 |
| **同名日志被覆盖** | 训练器 `--tag` 写同名路径（如 `m4_stage2.log` 已被 v1.1 的 GAN 覆盖），旧曲线只剩页面里的历史读数 |
| **术语链接是跨页锚点** | 形如 `reference.html#g-t4`；改术语 id 要全局 grep（`term-l`、`#g-`） |
| **8 句读数** | 只能当"没崩"的体检，不能当结论（已三次与 600 句结论反向） |

---

## 9. 历史与下一步

- 第十八轮的结构性重构见 `HANDOFF.md §1` + `ROUND18-PLAN.md`；第二十一轮（v1.2 发布同步 + 两个生成图 + 判断口径）见 `HANDOFF.md` 顶部。
- 第二十二轮续记（2026-11-19 10:30，round 23）：`results#ship` 的「三桶锚点」图升为 **v1.2 学生 vs 教师**（保留率 zh 90.3 / en 97.0 / cs 94.7；zh 为学生更弱的那一支，−0.381；en 14.58 % 仍是 Paraformer-zh 仪器 artifact，不写成退化），v1.0/v1.1 数值降为图注对照；仅 `results.html` 快照串 bump；细节见 `HANDOFF.md §0e`、`NUMBERS-AUDIT.md §0d`。
- 下一轮要同步的开口（v1.3 候选判决、重训方差空臂、cs 取舍、看板刷新）：`HANDOFF.md §3`。
- 本目录**不改动仓库任何其它文件**；不跑训练/评测；不写 `out/ data/ checkpoints/ models/`。
