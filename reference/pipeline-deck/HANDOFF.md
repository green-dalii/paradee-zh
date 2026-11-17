# HANDOFF — pipeline-deck 同步（第十四 ~ 十七轮 + 看板数据重生成）

> 给接手 agent：本文件只记「deck 同步」这件事的已交付状态、口径与下一步。**只改 `reference/pipeline-deck/`，不 commit。**

## 1. 已交付（四轮，均未 commit）

- **第十四轮（快照 2026-11-16 22:30）**：`experiments.html` 新增 `#round14`（8 卡：当时的在飞/A1′ 终判/逐上下文与副作用/判决仪器 ±1 帧缺陷/TEI·TEI∞ TARGETED/人耳与写错的判据/H1 判掉/v4 已建）；`results.html#eval` +1 卡（span ±1 帧 30 pp、三口径 AMBIGUOUS）；`index.html` 在飞卡、`directions.html` ③ 卡、`reference.html` +8 行出处；8 页页脚统一 22:30（第十四轮）。
- **第十五轮（快照 2026-11-17 00:45）**：`experiments.html` 新增 `#round15`（5 卡：满臂 NOT_WIN / 2k 是拐点不再加预算 / v1.2 候选过验收 6/6 / G3+两条探针在飞 / 难例定向 A-θ）；`#round14` 的在飞卡改为「当时的在飞 · 已判决」并指向 §15；`index.html` 在飞卡、`directions.html` ③ 卡、`reference.html` +9 行出处；8 页页脚统一 00:45（第十五轮）。
- **第十六轮（快照 2026-11-17 02:10）**：`experiments.html` 新增 `#round16`（**7 卡**：第二候选 onset 加权 2k 过验收 6/6 + 四臂表 / 诚实限定（主判据 `low_rate` +0.038 未过 ⇒「实测更强不是机理被证实」，并写取法）/ v5 cs 重夹语料过 K0 / G1 口径改判（原门 284.2 超线、下行 252.5、上行结构性不可消除）/ 真门在渲染端 / 在飞（v4 750/2000、v5 排队、等耳朵）/ 这一轮的账）；`#round15` 的在飞卡改为「当时的在飞 · 已回填 §16」；`results.html#eval` 新增「四臂同口径」fig（v1.1 / 普通 2k / 8000 / 加权 2k）；`index.html` 在飞卡 → **「两个候选都过验收 + v4/v5 在飞 + 等耳朵」**、现在到哪卡、sitemap 附录 → `#round16`；`directions.html` 新增 `#defects`（10 条候选表 + 判不做 9 条 + 下一个 = cs 重夹，耳机阈 θ*=1.22 半音）+ ③ 卡改写；`reference.html` +8 行出处并把 `g3_v12` 改为已出数；8 页页脚统一 02:10（第十六轮）。
- **第十七轮（快照 2026-11-17 09:00）**：`experiments.html` 新增 `#round17`（**6 卡**：v6 纯时长 WIN（zh UTMOS **+0.0517 [0.0336,0.0699]**、cs +0.0226、CER 全含 0、T4 中性 0.2025 vs 0.1959 / v5 NOT_WIN + cs 目标侧关线（T4 0.1022、`low_rate` 0.4939、UTMOS −0.0232）+ 方法论「先量渲染端」 / 推理期拉伸不可行（−0.369，安慰剂 −0.986、整句一次拉 −0.284、地板 −0.027~−0.042 + WSOLA/phase_vocoder 坑）/ 两条正交轴 + v7 在飞（08:46 起跑 → ≈09:53 训完 / ≈10:25 判决，四条预注册）/ 候选策略（三个形态先都留着，人耳未判）/ 这一轮的账）；`#round16` 在飞卡 →「已回填 §17」；`results.html#eval` 新增「两条正交的轴」fig；`index.html` 在飞卡 → **「v6 已 WIN（自然度），v7 在飞；v1.2 等 v7 + 人耳」** + 现在到哪 + sitemap → `#round17`；`directions.html` ③ 卡改写、`#defects` 的 cs 卡改判 NOT_WIN/关线并追加「自然度轴 v6 WIN」与「等 v7 + 耳朵」两卡、标题/lead/表②裁决同步；`reference.html` +6 行出处；8 页页脚统一 09:00（第十七轮）。
- **第二轮补（2026-11-17 09:05，看板数据重生成）**：`assets/data.js` 从 **2026-11-15 14:06 的旧快照（7 个 run，含一条永远显示"训练中"的 `v3` 音色试水）** 重生成为 **2026-11-17 09:05 / 15 个 run / 1591 点**：v1.0 链、v1.1 链（文本端 8k + stage1 20k + GAN 3k）、夜链各臂（满臂 8k、A′ 2k、加权 2k、v4、v5、v6）与**唯一在飞的 v7**。新增 **`tools/build_data.py`**（唯一生成器，RUNS 表在文件头，保留 `m3/stage1/stage2/pr0` 四个 id 给页面底部小图）；`assets/site.js` 默认选中**仍是 stage2（v1.1 GAN）**——它是唯一把六张图都填满的 run；在飞的 v7 只通过 runbar chip「v7 叠加（训练中）」打开（首屏若默认 v7，4 张图会显示"无此指标"），`#v3note` 改成通用在飞提示；`assets/site.css` 给 `#runbar` 加 flex-wrap（15 个 chip 不再溢出）；`dashboard.html` 页首/页脚快照、状态提醒、mini② 的 adv/d 区间同步；`README.md` 的「训练看板 / 刷新看板数据」两节重写（旧 heredoc 写的还是 `index.html` 的内联 `<script id="runs-data">`，早就失效）。
- 顺带修一处既有坏锚点：`dashboard.html` 的 `#v11` → `results.html#v11`（round13 起就断）。

## 2. 口径与纪律（照抄，别自行改）

- 数字只从证据文件抄，不估算：`reference/research/{v12-candidate.md §8, next-defect-survey.md, a1p-probe-2k.md §13, hard-case-targeting.md}`、`.tmp/bench/night/{ONSETW_VERDICT,FULL_ARM_VERDICT,FULL_ARM_READOUT,full_audio}.json`、`.tmp/bench/harm/v11m2/{REPAIR_V5_OK,k0_v5.json,k0_v5_frontier.json,H1_NO_RERENDER.md,ear_explain.json,tei_inf.json}`、`.tmp/logs/{verify_onsetw.log,verify_v12b.log,g3_v12.log,v4_train.log,v5_probe.log}`、`out/listen/{a1p_onsetw,a1p_focus,a1p_budget}/PACK.md`、`CHANGELOG.md`（01:05 / 01:45 / 02:00 三条）。
- 在飞一律写「进行中 + ETA + 预注册判据」，不写成结论；人耳包写「只准备、不判」。
- 已正确的老卡不改写，只更新过期状态 + 追加新卡；样式只用 `assets/site.css` 现有类（`card`/`badge ok|wait|no`/`mono`/`sup.s`/`tbl`/`nums`/`fig`），零外链。
- **普通 2k 候选（`out/candidates/v1.2/`）是备选，任何时候都不要从页面删掉**（判据：耳朵 ≤3/8 判 B 时回退到它）。
- 单臂/多臂的"自己的门没过"必须写出来（第十六轮 onset 加权的 `low_rate` 就是例子）；判据改口径必须写原门实测值 + 改判理由 + marker 首行。

## 3. 下一轮要同步的开口（截至 2026-11-17 09:00 仍未落盘）

1. **v7 叠加实验**（08:46 起跑、2000 步、≈1.96 s/步 → ≈09:53 训完 / ≈**10:25 判决**）：判据 = zh 配对 UTMOS ≥+0.011 **且 CI_lo>0**、T4 ≤7.36%(zh)/≤10.25%(cs)、音频侧 T4 劣化 ≤2 pp、zh CER ≤+0.30 pp。判完回填 `#round17` 的 v7 行。
2. **v6/v7 出货前必须补的一步**：v6（和可能的 v7）**还不是二进制产物** ⇒ 要导出 int8 + 跑 `verify_artifact.sh`（体积门 9 MB、G4 金句 34 句、G2P 三桶、金句 CER、UTMOS、RTF）才能进候选清单。
3. **人耳**：`out/listen/a1p_onsetw/`（A=v1.1、B=加权 2k，≥6/8 用它交付；≤3/8 回普通 2k；中间按仪器差推荐 B）**仍无结论**；v7 判决后可能要用**最终候选**重建试听包与交付单。**不要写"人耳已通过"。**
4. **候选取舍**：现在三个形态在册 —— A 普通 2k、B 加权 2k（都 8,462,409 B / PASS 6/6）、可能的 v7。**v7 判决前一个都不删**；若 v7 WIN，R 优先 v7，A/B 降为备选（A/B 的页面卡片不要删）。
5. **基准冻结**：人耳不报变差才 `freeze_baseline.py --freeze --version v1.2`（**不覆盖 v1.1**）；产物从 `out/candidates/` 进 `models/`.
6. **线收口**：cs 目标侧线已关（v5 NOT_WIN，measurement-caveats §9 新增「先量渲染端」）；`next-defect-survey` 的 9 条不做仍有效；下一个目标侧入口只剩 v7 的叠加与 A-θ（定向加权）。换尺子项见 ROADMAP §6。

## 4. 自检方法（每轮收尾必跑）

```bash
cd reference/pipeline-deck
python3 - <<'EOF'   # 站内链接 + 锚点 + 标签配对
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
    assert len(re.findall(r'<div\b',s))==len(re.findall(r'</div>',s)), p
    for m in re.findall(r'(?:src|href)="(assets/[^"]+)"',s): assert os.path.exists(m),(p,m)
print("BAD:",bad or "none")
EOF
grep -n "http" *.html   # 必须为空
```

另建议用 `html.parser` 跑一遍标签配对（十六轮实测 8 页全绿），并 `grep -c "02:10（第十六轮同步）" *.html` 确认页脚/快照都换了。

## 5. 已知风险

- `dashboard.html` 的曲线数据 `assets/data.js` 现在是 **2026-11-17 09:05**（`tools/build_data.py` 生成，15 个 run / 1591 点），但它是**快照**：v7 在跑，重跑生成器才会前进。改臂时**只改 `tools/build_data.py` 的 RUNS 表**，别手改 data.js。
- ETA 只能当"预计"：满臂 8k 的 ETA 曾是线性外推、实际判 NOT_WIN；v4 的 03:00/03:15 同样是线性外推（02:03 在 750/2000、≈2.5 s/步）。
- 判决仪器对 span ±1 帧敏感 ~30 pp：任何"T4 降了多少"都要同尺子同口径配对，别跨口径引用。
- `a1p_focus` 包内实测 11 句（8 判别 + 1 对照 + 2 混读），PACK.md 头部文字写"2 句对照"是笔误；以 `expectations.json` 为准。
- 第十六轮的 G1 卡片写的是"原门超线 + 改判下行"，**不要**为了让页面好看把它改成"通过"。
- **v6 的 +0.0517 是"配对 200 句均值 + CI"，不是"每句都更好"**；同理 v5 的"反向"是 cs 专属读数的整体方向，别拿单句/8 句读数去反推。
- v6 的 T4 有两个基线名在流通：`tone3_judged_T4_rate` 里 **v1.1 = 0.1959（预注册基线）**、`baseline_same_ruler = 0.179`（= 页面常用的 17.90%）。写"同档"时给两个数，别只写一个。
