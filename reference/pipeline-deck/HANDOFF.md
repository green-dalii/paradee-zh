# HANDOFF — pipeline-deck（第二十轮：耳朵判决回填 · 主线换 B · B1 的 K1 在跑）

> 给接手 agent：本文件只记「deck」这件事的已交付状态、**口径纪律**与下一步。**只改 `reference/pipeline-deck/`，不 commit。**
> 快照基准：**2026-11-17 13:00（第二十轮）**；证据基准 = `reference/research/v12-candidate.md §10`（12:35 耳朵判决）+ `.tmp/bench/night/EAR_VERDICT_v7.md` + `out/listen/{a1p_v7,a1p_onsetw}/PACK.md` + `.tmp/bench/ear/{inspect_zh094_er2.py,er_across_arms.py}` + `REPAIR_V7B_OK` + `.tmp/bench/night/v7b_probe.sh` 文件头（K1 判据）。
> 本轮诊断与设计先落盘在同目录 **`ROUND18-PLAN.md`**（逐页问题 / 目标节序 / 去重表 / 5 张图的数据出处）。

## 0. 第二十轮交付物清单（耳朵判决回填）

- **耳朵判决（2026-11-17 12:35，用户听 <span class="mono">out/listen/a1p_v7/</span> 8 句）**：明确更好 **1**（`zh_002`）/ 区别不大 **6** / 明确更差 **1**（`zh_094`）
  ⇒ 达不到预注册 **≥6/8 ⇒ 候选 C（v7）不作 v1.2 交付**。**结论只写这三档记分，不替用户外推。**
- **缺陷已定位并归因**：`zh_094`「128 声道」的"二"= 音素 **ㄦ4**（**G2P 对、模型实现错**）。该音节 #31 预测 F0 前后 25% 帧 delta：
  A **−73** / **B −101（正确）** / v4 **+87** / v6 −71 / **C +11.5** 音分；渲染音频 teacher **+60** / v1.1 −30 / C **+128** 音分。
  **归因 = v4 语料（F0 重规划 + 时长重采样）的组合，不是 onset 加权**（B 仍正确降；v6 只加时长也没翻）。
- **主线变更**：**候选 B（`out/candidates/v1.2_onsetw/`）升为首选**，但**它的耳朵包还没被听过**（`a1p_onsetw`，同 8 句）；
  **v4 语料降级**（修掉音节级缺陷前不作交付形态）；**A 仍备选、C 仍在册 ⇒ 一个都不删**。
- **在飞**：**B1（边界 final lengthening）的 K1 臂**，11:08 起跑 2000 步，**判决未出**（≈13:10，线性外推）。
  **K0 PASS**（逐调 1.429/1.429/1.429/1.333/1.75、tone-matched pooled **1.429**、12000 行动 11997、0 违例）、
  **K0b PASS**（teacher-forced 渲 20 句：末音节浊音段 **+30.3%**、**20/20** 变长、总时长不变）。K1 判据 = K1a UTMOS ≥+0.011 且 CI_lo>0 / K1b zh CER ≤+0.30 pp / K1c 语速 |Δ|≤1%。
- **改了哪些页**：`results.html#candidates`（**B 提到第一 = 首选·等耳朵**；C 加 `badge no`「耳朵未过 1好/6平/1差」；A 第三；**三行都在**）、
  `index.html#now`（四卡：耳朵判决 / 主线 B 等耳朵 / B1 K1 在跑 / cs 未决）、`directions.html`（leadconc + 泳道 v7 行改「耳朵否决」+ `#nextsteps` + 候选卡）、
  `experiments.html`（v7 卡加**耳朵复核段 + 跨臂归因表**并写明"仪器判决 ≠ 交付判决"；`#path` 的 v7 节点改 ochre「仪器 WIN / 耳朵否决」；
  **新增 `#b1` 节**（K0/K0b/K1 三卡 + 为什么不算 v4 同族风险）；附录新增 **`#round20`**）、
  `reference.html`（+4 出处行：§10 耳朵判决 / zh_094 归因脚本 / 两个 PACK / REPAIR_V7B_OK+K1 判据）、`dashboard.html`（说明在跑的 K1 还不在 `data.js`）、
  8 页快照统一 **13:00（第二十轮同步）**。
- **没碰**：`BEGIN/END fig:forest` 与 `#forest` 两段文案（`git diff` 0 命中）。

### 上一轮（第十九轮）交付物清单：v7 的仪器判决回填

## 1. 第十八轮做了什么（结构：按问题重组 + 补图 + 去黑话）

用户原话：**「内容杂乱、术语黑话过多、逻辑顺序不强、可视化不足」**。四条动作：

1. **`experiments.html` 由"按时间追加"改为"按问题组织"**（1184 → 687 行，内容没减）：
   新节序 = `#forest`（结论先行森林图）→ `#method`（记账法）→ `#q-tone` ① → `#q-natural` ② → `#pr0` ③ → `#q-target` ④ → `#q-capacity` ⑤ → `#q-side` ⑥ → `#dead`（负结果总表）→ `#s1b` → `#log`（**附录：时间流水**）。
   轮次流水全部降级进 `<details>`，**原 id 全保留**（`#round13…#round17`、`#night`、`#e2`、`#p2`、`#harm`、`#f0`、`#s1b`、`#dead`、`#pr0`）；
   `assets/site.js` 追加 ~10 行：hash 命中折叠区里的元素时**自动展开该 `<details>` 并滚过去**（外部链接不再落在折叠内容上）。
2. **新增 5 张数据图**（纯 HTML/SVG，零外链；F1 为生成物）：
   - **F1 森林图**（`experiments.html#forest`）：6 个臂 × zh/cs = 12 行，配对 Δ UTMOS 点 + 95% 自举 CI + 零线 + 地板带。
    **已改为生成式**（root 改的）：`tools/build_figures.py` 从判决 JSON 现算并 inline 进 `<!-- BEGIN/END fig:forest -->` 之间，同时落 `assets/fig_forest.svg`。
  **禁止手改这段 SVG**；改数据 → 重跑生成器。真正没有 CI 的只有 **B 的 cs**（画 ◆）。
   - **F2 预算构成图**（`results.html#budget`）：参数 4.232M + 3.653M = 7.885M 的对半分；fp32 34,779,522 B → int8 8,462,409 B；9 MB 目标门 / 10 MB 硬门；余量 0.54 / 1.5 MB。
   - **F3 判决泳道图**（`directions.html#lanes`）：**14 条研究线** → 有收益 3 / 在飞 1 / 未跑 3 / 关线 7，每行一句话 + 指向唯一归属。
   - **F4 三口径区间图**（`results.html#caliber3`）：T4 率在 span −1 / 0 / +1 帧下的区间条（v1.1 / 候选 A / 满臂 8k × zh/cs），条长 = 指标脆弱度（29.4 / 30.9 pp）。
   - **F5 实验路径图（git graph 式路线图）**（`experiments.html#path`，用户追加要求）：横轴 = 时间（v1.0 → v1.1 → v1.1.1 → 现在），中间粗线 = 交付主干；
     **4 条上方支线**（量化/精度、容量/架构、对抗/预算、谐波·静音·F0后处理）= 全部红虚线关线；**4 条下方支线**（⑤声调线、⑥时长线、⑦读音线、⑧cs目标侧）+ **⑨待跑队列**（灰虚线圈）。
     声调线在 **2k 探针**处标出**唯一分叉点**（向上加预算 ✕ / 向横加权 ✓ / 向下时长 v4→v6→v7 在飞）。
     每个节点 = 圆形状态标记（✓ 绿 / ✕ 红 / ◉ 紫在飞 / ○ 灰未跑 / ● 蓝主干）+ 悬停 tooltip（读数 + 出处）。**用 headless Chrome 渲染逐字校对过两轮**（第一版有 12 处标签碰撞，已按"表头上移 + 标签上下交错 + 缩短文字"修完）。
3. **术语表重写**（`reference.html#glossary`，10 词 → **26 词**）：每条"先人话、括号技术名、再精确口径"，四个量化指标的精确定义另放一个 `<details>`。
   用户点名的黑话全部覆盖：`T4`→`#g-t4`、`low_rate`→`#g-lowrate`、`TEI/TEI∞`→`#g-tei`、`口径`→`#g-caliber`、`尺子`→`#g-ruler`、`arm`→`#g-arm`、
   `NOT_WIN`→`#g-verdict`、`span ±1 帧`→`#g-span`、`lr 余弦尾巴`→`#g-lrtail`、`配对自举`→`#g-boot`；另加 `#g-gate`（四道门）、`#g-floor`（地板）、`#g-band`、`#g-theta`（耳朵阈）、`#g-stage`、`#g-vhead`、`#g-ten`、`#g-int8`、`#g-oov`、`#g-golden`、`#g-hot`、`#g-freeze`、`#g-prereg`、`#g-utmos`、`#g-cer`、`#g-dtw`。
   各页首次出现处链过去（`class="term-l"`），**精确定义不删**（折叠保留）。
4. **跨页去重**（唯一归属）：`index` = 一屏导航 + 在飞/未决；`results` = 数字（含四臂表、预算图、三口径图）；`directions` = 决策（泳道 + 该线结局）；
   `experiments` = 怎么证明的 + 附录流水；`pipeline` = 方法；`background` = 背景；`reference` = 术语 + 出处。
   重复处改为**一行结论 + 链接**：`index` 的巨型状态卡与三版表 → 链接；`results` 的"读音/声调新线"整节 → 一行；`results` 的 4 张交付链叙事卡 → 一行；
   `experiments` 的 10 条普查表 → 摘要（表归 `directions#defects`）；`directions` 的 v5 卡与 v6 卡 → 一行结论 + 读数链接。

## 2. 口径与纪律（照抄，别自行改）

- 数字只从证据文件抄，不估算：`reference/research/{v12-candidate.md §5–§8, next-defect-survey.md, a1p-probe-2k.md §13–§17, hard-case-targeting.md, duration-survey.md}`、
  `.tmp/bench/night/{ONSETW_VERDICT,FULL_ARM_VERDICT,FULL_ARM_READOUT,V4_VERDICT,V5_VERDICT,V6_VERDICT,PROBE_VERDICT,paired_2k,v12_pair,full_audio,onsetw_audio,judge_sensitivity,full_sensitivity}.json`、
  `.tmp/bench/harm/v11m2/{REPAIR_V4_OK,REPAIR_V5_OK,k0_v5.json,k0_v5_frontier.json,H1_NO_RERENDER.md,ear_explain.json,tei_inf.json}`、
  `.tmp/logs/{verify_onsetw.log,verify_v12b.log,g3_v12.log,v4_train.log,v5_probe.log,v7_train.log}`、`out/listen/*/PACK.md`、`baseline/*_manifest.json`、`CHANGELOG.md`。
- **在飞一律写「进行中 + 预计 + 预注册判据」**，不写成结论；人耳包写「只准备、不判」，**全站禁写"人耳已通过"**。
- **负结果一条不删**：v1.1 UTMOS −0.132、cs 重夹 NOT_WIN、量化已封、8k NOT_WIN、推理期拉伸 −0.369、E2/P2/谐波条全部在 `experiments.html#dead` 与各问题节；压缩只能进缩略/泳道/`<details>`。
- **候选不许删**：普通 2k（`out/candidates/v1.2/`）与加权 2k（`out/candidates/v1.2_onsetw/`）都在册、都过验收 6/6、都未进 `models/`。
- 单臂"自己的门没过"必须写出来（加权 2k 的 `low_rate` +0.038 < 0.08 就是例子）；改口径必须写原门实测值 + 理由（G1 284.2 超线 → 重定义为下行）。
- 8 个 html 文件名不变、主要锚点 id 不变；零外链（`grep -n "http" *.html` 必须为空）；只用本地 `assets/`。
- 新图数据纪律：**只画证据文件里有的数**；没有 CI 的臂不画 CI 条（画 ◆ 并注明）。

## 3. 下一轮要同步的开口（截至 2026-11-17 13:00 仍未落盘）

1. **等用户听 B 的耳朵包**（`out/listen/a1p_onsetw/`，A=v1.1 / B=加权 2k，同 8 句，判据 ≥6/8；`montage_AB_all.wav` 已就绪）。
   **这是 v1.2 的唯一阻塞项**。C 的包（`a1p_v7`）已判未过，别再拿它当候选。
2. **B1 的 K1 判决**（≈13:10）：K1a/K1b/K1c + 机制量（只报不判）；出数后回填 `experiments#b1`、`directions#lanes`（B1 行）、`index#now`（在飞卡）。
   **判决前不许写成结论。**
3. **v4 语料的音节级缺陷**（`zh_094` 的"二"）：机制未查（猜测经对齐/上下文传递），已记为「B1 之后值得单独做的定位」，**不阻塞发版**。
   要修的话先按 `.tmp/bench/ear/er_across_arms.py` 的口径复现，再动语料。
4. **v1.2 发版**：B 的耳朵过预注册判据后 `bash .tmp/bench/night/release_v12.sh`（`freeze_baseline --version v1.2`，**不覆盖 v1.1**）；
   届时同步 `results#candidates` / `index#now` / `directions#lanes` 三处。C 的 `config.json` 已补齐（10:58）。
5. **cs 取舍两项**等用户拍板：B 的 cs CER +0.49 pp（CI 含 0）、v7 的 cs 在 −1 帧口径 +0.80 pp 反向。
6. **看板**：`assets/data.js` 仍是 **10:52 / 15 run / 1624 点**；**B1 的 K1（v7b）不在里面**（日志格式未收录）。
   要加先读 `tools/build_data.py` 的四个保留 id 契约，只改 RUNS 表再重生成。
7. **森林图**：F1 现为 7 臂（v7 已加入），由 `tools/build_figures.py` 生成；回填新臂必须改脚本数据源，别手改 SVG。

## 4. 自检方法（每轮收尾必跑，18 轮全绿）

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
grep -n "http" *.html                      # 必须为空
grep -c "09:30（第十八轮同步）" *.html      # 每页应为 2（顶栏 + 页脚）
node --check assets/site.js                # site.js 里加了 hash→展开 <details> 的 10 行
```

另建议：`html.parser` 跑一遍标签配对（18 轮实测 8 页全绿：tag/details/section 全部配平）。

## 5. 已知风险

- **附录是折叠的**：`experiments.html` 的 6 个轮次块在 `<details>` 里；靠 `site.js` 的 hash 展开逻辑才能落到（已实现并 `node --check` 过）。若有人改 `site.js`，别删那段。
- **森林图是生成物**（`tools/build_figures.py` → `experiments.html` 的 `<details>` 之外的 `fig:forest` 区块 + `assets/fig_forest.svg`）：**别手改那段 SVG**，改数据后重跑生成器。
- **v4 的 CI 在 `tonerep_v4_pair.json`（zh +0.0226 [0.0037,0.0419]，显著为正）**，不在 `V4_VERDICT.json`；18 轮初稿曾误标"无 CI"，已更正——引用 v4 自然度必须用前者。
- 真正没有落盘 CI 的只有 **B 加权臂的 cs**（画 ◆）。**不要为了图好看补造区间**。
- **`#path` 路径图是手写坐标的 SVG**（viewBox 1000×700，行距 57–68 px）：再往里加节点/长标签一定会碰撞，改之前先按 §6 末尾的截图目检法过一遍；标签规矩 = 上下交错 + ≤8 个汉字。
- **v7 的 cs 声调不许写成"变好"**：三口径里 −1 帧反向 +0.80 pp，判决串里就带 `CONVENTION_AMBIGUOUS`；任何"cs 也改善了"的写法都要附三口径。
- **"没测 ≠ 失败"**：v7 首判 NOT_WIN 是 harness bug（`--f0` 传逗号串），不是实验失败。以后看到 NOT_WIN 先查 `missing` 字段（`V7_VERDICT.json` 里是 `missing: []`）。
- ~~`out/candidates/v1.2_v7/` 缺 `config.json`~~ **已补**。
- ⚠️ **`.tmp/logs/export_v7_accept.log` 已被一次误重跑覆盖成 v1.0 的验收**（原因：改正在运行的 shell 脚本 ⇒ bash 按字节偏移重读，见 AGENTS §6.1）。
  候选 C 的真读数保留在 `.tmp/bench/night/preserved/V7_C_ACCEPTANCE_PRESERVED.log`（来自 `export_v7.log:1–41` 与 `verify_artifact.log:354–380`）。
- **"仪器 WIN" ≠ "能交付"**：v7 是最清楚的例子——四门全过（`WIN_BUT_TONE_CONVENTION_AMBIGUOUS`），但耳朵 1 好/6 平/1 差 ⇒ 不作 v1.2。
  页面上**两条判决必须分开写**（仪器判决 / 交付判决），任何"v7 赢了"的单句都要补"但耳朵否决"。
- **耳朵结论只许写记分**：1 好 / 6 平 / 1 差 + 那句原话里的具体例子；**不许替用户外推**（不写"整体更好/更差"、不写"人耳已通过"）。
- **v4 语料已降级**：它带着一个已知可听缺陷（`zh_094` 的"二"被实现成升调）。别再把它当"v7 的语料"推荐；B1 不是同族（只动边界音节、不重规划 F0、不加帧）。
- **`experiments.html#log` 的轮次日志是"时间流水"，不是证据正文**：那里只写"当时怎么判"，读数在问题节；两者不一致时以问题节 + 证据文件为准。
- **v6 的 T4 有两个基线名在流通**：`tone3_judged_T4_rate` 里 **v1.1 = 0.1959（预注册基线）**、`baseline_same_ruler = 0.179`（页面常用的 17.90%）。写"同档"时给两个数。
- **候选 B 的"更强"只指仪器读数**：它自己的主判据（`low_rate`）没过；页面上的措辞已锁死为"实测更强 ≠ 机理被证实"，别改成"机理成立"。
- **`a1p_focus` 包内实测 11 句**（8 判别 + 1 对照 + 2 混读），`PACK.md` 头部"2 句对照"是笔误，以 `expectations.json` 为准。
- **G1 口径已改判**（原门 284.2 超线 → 重定义为下行）：**不要**为了让页面好看改成"通过"。
- ETA 只能当"预计"：满臂 8k 的 ETA 曾是线性外推、实际判 NOT_WIN；v7 的 10:20/10:50 同样是线性外推。
- 判决仪器对 span ±1 帧敏感 ~30 pp：任何"T4 降了多少"都要同尺子同口径配对，别跨口径引用。

## 6. 改前 → 改后（每页）

| 页 | 改前 | 改后 | 新增图 |
|---|---|---|---|
| `index.html` | 144 行：巨型状态卡（9 条判决 + 3 条在飞 + 候选全量读数）+ 三版表 + 8 格地图 + 6 快捷入口，与 directions/experiments 三处重复 | 131 行：一句定位 + **30 秒版（3 行结论 + 链接）** + 4 个数字卡（各带归属链接）+ **在飞/未决 3 卡** + 8 格地图（每页写清"只管哪类事实"）+ 6 快捷入口（含 3 张新图） | — |
| `dashboard.html` | 164 行，页首无归属说明 | +一行"只解读曲线"（指标/判决各归其页）+ v7 是唯一在飞 run 的提示 | 保留 6 张联动小图 + 4 张 sparkline |
| `results.html` | 460 行：交付/门禁/尺子/上界 + **混进**读音声调整节、4 张交付链叙事卡、四臂表与两轴表与 experiments 同源 | 508 行：结论先行（三版冻结 + trade-off + 保留率）+ 交付物 + **预算构成图** + v1.1 + v1.1.1 + 门禁 + **三口径区间图 + 四臂表** + 上界；重复段落压成一行 + 链接 | **F2 预算构成图**、**F4 三口径区间图**（原三桶锚点图、上界图、四道门仪表保留） |
| `experiments.html` | 1184 行，13 节按时间排（round17→13→dead→pr0→night→e2→p2→harm→f0→s1b） | 810 行，12 节按问题排：结论先行 → **路径图（导航）** → 记账法 → 6 个问题节 → 负结果 → 拆账 → **附录流水（6 个 `<details>`，原 id 保留）** | **F1 森林图**（生成物）+ **F5 实验路径图**（+ 保留 P-R0 表、TiTL 堆叠条） |
| `directions.html` | 326 行：四句话卡（与 experiments 重复）+ 10 条候选表 + v5/v6 长卡 + 机会地图 + WebGPU | 391 行：**泳道图**（14 条线）+ 三行决策表 + 改目标（候选表保留为唯一归属）+ 重渲染 + WebGPU + 机会地图；v5/v6 长卡压成"一行结论 + 读数链接" | **F3 判决泳道图**（+ 保留机会地图） |
| `pipeline.html` | 399 行，方法页 | 399 行 + 一行"只说方法"归属说明 + 5 个术语链接；**内容未改** | 保留 4 张方法图 |
| `background.html` | 250 行，背景页 | 250 行 + 一行"只说背景"归属说明 + 5 个术语链接；**内容未改** | 保留 5 张背景图 |
| `reference.html` | 162 行：术语 10 词（全是老词）+ 出处表 40 行按时间混排 + 三件事 + 维护 | 215 行：**术语 26 词**（人话 → 技术名 → 精确口径折叠）+ 出处表**按主题分 A/B/C/D 四组**（含 09:15 `duration-survey`、09:20 `run-state`、v7 状态）+ 三件事重写 + 维护（含"每类事实唯一归属"表） | — |

图合计：**原有 14 张 inline SVG + 10 张 Canvas + 1 张 CSS 堆叠条 → 新增 5 张 SVG（森林图 / 实验路径图 / 预算构成 / 判决泳道 / 三口径）**，仍为零图片文件、零外链。
**新增图的目检方法（18 轮验证过，值得复用）**：把目标 SVG 抽成临时 HTML → `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --screenshot=.png --window-size=1270,900` → 看图找标签碰撞。
⚠️ 临时文件（`.chk.*` / `.r18path.*`）**已删除**，别把它们留在 deck 目录里。
