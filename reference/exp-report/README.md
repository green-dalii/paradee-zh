# exp-report — Paradee-zh 实验汇报（读者视角的单页叙事站）

> 这一页是**重新叙事**的结果：把项目内部的结构（约束→链路→方法→量具→地图→归因→平移→交付→现状）
> 换成**读者的问题顺序**（它是什么 → 为什么这么小 → 怎么变成声音 → 怎么学会 → 怎么知道学会了 →
> 变好了吗 → 试过但没成的路 → 交付了什么 → 接下来做什么 → 怎么自己查）。
> 接手人的地图仍然是 [../pipeline-deck/](../pipeline-deck/index.html)。

**打开方式**：`open reference/exp-report/index.html`（离线可读，不需要服务器）。
**数据快照**：2026-11-19。**叙事契约**：见 [NARRATIVE.md](NARRATIVE.md)（先定问题，再定句子）。

---

## 1. 目录

```
reference/exp-report/
├── index.html            # 页面本体（11 章 · 13 张主线图 · 5 张 Plotter 插画 · 1 份证据附录）
├── NARRATIVE.md          # 叙事契约：读者画像 / 章节骨架 / 黑话翻译表 / 视觉规范 / 验收清单
├── assets/
│   ├── report.css        # 设计系统 v2（墨蓝黑 + 纸色两套主题；图表排版类）
│   ├── report.js         # 旧引擎（附录用的密集图）+ 章节导航 + 滚动进场
│   ├── charts_main.js    # 主线 8 张图的引擎（一图一事 · 日常话标签 · 数字全部来自 data.js）
│   ├── data.js           # 数据层（唯一真源，每个数字带 src 出处）
│   └── fig/*.svg         # 5 张 Plotter 单线插画（源码；构建时内联进 index.html）
├── tools/
│   ├── build_figs.py         # 把 assets/fig/*.svg 内联进 index.html（幂等）
│   ├── check_report.py       # 结构门：外链 / 图表键 / 出处存在 / 插画一致 / JS 语法
│   ├── lint_prose.py         # 黑话与叙事门：正文行话 / 章节问句 / 图注 / 「更准」口径
│   ├── audit_data.py         # 数据门：把每个数字与 manifest / research 逐位对账
│   └── build_forest_data.py  # 从 .tmp/bench/night/*VERDICT.json 重抽森林图数据
└── README.md             # 本文件
```

**零外链**：没有 CDN、没有 web font、没有远程图片；全部图表是 inline SVG / CSS，字体走系统栈。

---

## 2. 这一版和上一版的区别（为什么要重写）

| 上一版 | 这一版 |
|---|---|
| 按**项目内部结构**分章（约束 / 链路 / 方法 / 量具 / 地图 / 归因 / 平移） | 按**读者会问的问题**分章，标题全是问句 |
| 正文直接用行话缩写（UTMOS / DTW / 门禁 / 口径 / 负结果） | 正文只说日常话；缩写进术语表；`lint_prose.py` 强制 |
| 一章塞 6 个百分比 | 一章只有**一个主数字**，其余进图注或折叠区 |
| 图是「一图多结论」，信息密度高 | 一图一件事，标题下先写「这张图要你看的一件事」 |
| 没有插画，全是数据图 | 5 张 Plotter 单线技术制图（体积对照 / 阶梯与两把尺子 / 接班 / 刻度 / 三声的两种走法） |
| 深度散在主线里 | 每章一段「深一层」默认收起（行话允许出现在那里） |

---

## 3. 叙事纪律（改任何东西之前先读）

1. **每章 = 一个问题 + 一个答案 + 一个主数字 + 一张主视觉 + 一句「记住这句」。**
2. **正文不用行话**（53 个禁用词见 `tools/lint_prose.py`）；术语表与「深一层」里允许，但第一次出现要跟一句日常话解释。
3. **数字只从证据文件抄**。`assets/data.js` 是本页唯一的数字真源，每个条目都带 `src`（落盘路径 + 节）。
4. **本页不是真源**，仓库里的证据文件才是。改数字的顺序：先改证据 → 再改 `data.js` → 再跑三道门。
5. **不许写「人耳已通过」**。v1.2 的口径是「更准」，不是「更好听」。
6. **图上的数字不许手打**：所有图由 `charts_main.js` / `report.js` 从 `data.js` 生成。
7. **试过但没成的路一条都不许删**。
8. **插画源码在 `assets/fig/`**，改动后必须跑 `tools/build_figs.py` 重新内联，否则页面与源码会漂移。

---

## 4. 自检（三道门 + 渲染自检）

### 4.1 结构门

```
python3 reference/exp-report/tools/check_report.py
```
检查：零外链 / 零网络字体、章节 id 唯一、资产齐全、两个 JS 过 `node --check`、
页面用到的图表键都已注册、`src` 指向的文件真实存在、5 张插画的画布与内联状态一致。

### 4.2 黑话与叙事门

```
python3 reference/exp-report/tools/lint_prose.py
```
检查：正文（不含「深一层」、术语表、附录、页脚）没有 53 个行话禁用词与 7 个禁用套话；
每章标题是问句；每章有「记住这句」；每张主线图都先说「这张图要你看的一件事」；
没有把 v1.2 写成「更好听」。

### 4.3 数据门

```
python3 reference/exp-report/tools/audit_data.py
```
交付物指标与 `baseline/*_manifest.json` 逐位相等；森林图每条臂的 Δ 与 95% CI 与
`.tmp/bench/night/*_VERDICT.json` 相等（没有落盘 CI 的臂，页面也不许凭空有区间）；
关键常数必须在 ROADMAP.md / AGENTS.md / reference/research/ 原文里出现。
当前：**237 项检查，0 项不符**。

### 4.4 渲染自检（可选）

```
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --headless=new --disable-gpu --no-sandbox --user-data-dir=/tmp/rd_check \
  --virtual-time-budget=12000 --dump-dom \
  "file://$PWD/reference/exp-report/index.html?static=1" > /tmp/rd_dom.html
grep -c "<svg" /tmp/rd_dom.html      # 图 + 插画都渲染出来
```

改完插画后：`python3 reference/exp-report/tools/build_figs.py`（幂等，可反复跑）。

---

## 5. 森林图数据怎么复现

附录里九条臂的读数来自 `.tmp/bench/night/*_VERDICT.json`。重抽：

```
python3 reference/exp-report/tools/build_forest_data.py
```
输出 `.tmp/bench/forest_arms_dump.json`（点估计 + CI + 来源路径），回填进 `assets/data.js` 的 `forest.arms`。
**没有落盘 CI 的臂画成菱形，不假装有区间。**
