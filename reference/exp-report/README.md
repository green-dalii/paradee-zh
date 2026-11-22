# exp-report — Paradee-zh 实验汇报（单页叙事站）

> 给**读者**看的汇报，不是给接手人看的地图。
> 接手人的地图是 [../pipeline-deck/](../pipeline-deck/index.html)；本页是同一条流水线的**另一种讲法**：
> 从第一性原理出发，按「约束 → 方法 → 尺子 → 实验 → 交付 → 下一步」的顺序讲一遍，并把每个数字挂到落盘证据上。

**打开方式**：`open reference/exp-report/index.html`（离线可读；不需要服务器）。
**数据快照**：2026-11-19 20:25。

---

## 1. 目录

```
reference/exp-report/
├── index.html            # 页面本体（12 章 · 20 张图）
├── assets/
│   ├── report.css        # 设计系统（深色影院主题 + 纸色阅读主题）
│   ├── report_extra.css  # HTML 型图的样式（泳道 / 术语 / 待拍板 / 运行时）
│   ├── report.js         # 图表引擎（纯 SVG，零依赖）+ 章节导航 + 滚动动画
│   └── data.js           # 数据层（唯一真源，每个数字带 src 出处）
├── tools/
│   ├── build_forest_data.py  # 从 .tmp/bench/night/*VERDICT.json 重抽森林图数据（可复现）
│   ├── audit_data.py         # 数据审计：把每个数字与 manifest / research 逐位对账
│   └── check_report.py       # 结构自检：外链 / 图表键 / 出处 / JS 语法
└── README.md             # 本文件
```

**零外链**：没有 CDN、没有 web font、没有远程图片；全部图表是 inline SVG / CSS。
所有字体用系统栈（`-apple-system` + `PingFang SC`）。

---

## 2. 叙事结构（每章同一节奏：结论 → 原理 → 证据 → 深一层）

| 章 | 标题 | 核心问题 | 图 |
|---|---|---|---|
| 00 | 开篇 | 这套东西是什么 | FIG 00 流水线 |
| 01 | 先问约束 | 9 MB / 40× / 说得对，三条约束推出 7.885M 参数 | FIG 01 预算与体积门 |
| 02 | 把语音拆开 | 两套时间轴与三条硬约束 | FIG 02 帧阶梯 |
| 03 | 方法与语料 | 两半解耦、热启动、语速门 | FIG 03 语速分位 |
| 04 | 怎么知道是真的 | 五把尺子 + **每把尺子的分辨力** + 口径纪律 + 门禁工程 | FIG 04 尺子与地板 / FIG 04b 分辨力 |
| 05 | 实验地图 | 15 条研究线 + 22 条负结果 | FIG 05 泳道 / FIG 06 时间线 |
| 06 | 深挖·归因 | 2×2 与 Shapley：欠谁 | FIG 07 |
| 07 | 深挖·平移 | UTMOS 为什么不能排序 | FIG 08 |
| 08 | 深挖·v1.2 | 三声这一仗怎么赢的 | FIG 09 三口径 / FIG 10 森林图 |
| 09 | 交付 | 四版、八道门、RTF | FIG 11–14 |
| 10 | 现在在哪 | 瓶颈在模型外面 | FIG 15–17 |
| 11 | 附录 | 术语表与出处 | FIG 18 |

**费曼式写法**：每章开头一句「一句话」（能单独成立的那句），然后才是原理与证据；
「深一层」折叠区放推导细节与勘误，主线始终可读。

---

## 3. 口径纪律（改任何东西之前先读）

1. **数字只从证据文件抄**，不估算。`assets/data.js` 是本页唯一的数字真源，每个条目都带 `src`（落盘路径 + 节）。
2. **本页不是真源**，仓库里的证据文件才是。改数字的顺序永远是：先改证据 → 再改 `data.js` → 顺手核对正文措辞。
3. **不许写「人耳已通过」**。v1.2 的耳朵记录是「三包 24 句 0 句更差、可听性判据未达到」，
   只能写「三声读法更准」。
4. **口径必须带仪器名**：中文 CER 有三套（Paraformer 逐句 / Paraformer 字级语料 / Whisper 混读通道）；
   声调有三套（legacy / 新窗口 / decisive）；DTW 只在本栈内可比。
5. **图上的数字不许手打**：所有图由 `report.js` 从 `data.js` 生成。改图不要改 SVG，改数据。
6. **不引入新依赖**、**不引外链**。工具链只要 `python3`（自检）与浏览器。
7. **负结果一条都不许删**。「22 条负结果」表是本项目最贵的资产之一。

---

## 4. 自检（两道）

### 4.1 结构自检

```
python3 reference/exp-report/tools/check_report.py
```

检查项：
- `index.html` 里**没有外链**（`http://` / `https://` / `//cdn`）；
- 所有 `data-chart="…"` 的键在 `report.js` 的 `CHARTS` 里注册；
- 所有 `data.js` 里的 `src` 指向的证据文件在仓库里**确实存在**（防止引一个已删的证据文件）；
- 章节 id 与侧栏目录一致；
- `node --check assets/report.js`。

### 4.2 数据审计（把每个数字与证据对账）

```
python3 reference/exp-report/tools/audit_data.py
```

- 交付物指标（体积 / CER / UTMOS / DTW / RTF）与 baseline/*_manifest.json 逐位相等；
- 森林图每条臂的 Δ 与 95% CI 与 .tmp/bench/night/*_VERDICT.json 相等
  （没有落盘 CI 的臂，页面也不许凭空有区间）；
- 关键常数（语料、帧率、地板、内存）必须在 ROADMAP.md / AGENTS.md / reference/research/ 原文里出现；
- 每个 src 出处指向的文件确实存在。

当前：237 项检查，0 项不符。
渲染自检（可选）：

```
# 用无头 Chrome 看一遍有没有控制台报错 + 图表是否都画出来
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --headless=new --disable-gpu --no-sandbox --user-data-dir=/tmp/rd_check \
  --virtual-time-budget=6000 --enable-logging=stderr --dump-dom \
  "file://$PWD/reference/exp-report/index.html?static=1" > /tmp/rd_dom.html
grep -c "<svg" /tmp/rd_dom.html     # 应为 15（HTML 型图不含 svg）
grep -i "CONSOLE" /tmp/rd_console.txt   # 应无输出
```

---

## 5. 森林图数据怎么复现

FIG 10 的九条臂来自 `.tmp/bench/night/*_VERDICT.json`（同一批 200 句/桶的配对 UTMOS）。重抽：

```
python3 reference/exp-report/tools/build_forest_data.py
```

输出 `.tmp/bench/forest_arms_dump.json`（点估计 + CI + 来源路径）。
把结果回填进 `assets/data.js` 的 `forest.arms` 即可。
**没有落盘 CI 的臂画成菱形（◆），不假装有区间。**
