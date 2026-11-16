# HANDOFF — pipeline-deck 同步（第十四 / 十五 / 十六轮）

> 给接手 agent：本文件只记「deck 同步」这件事的已交付状态、口径与下一步。**只改 `reference/pipeline-deck/`，不 commit。**

## 1. 已交付（三轮，均未 commit）

- **第十四轮（快照 2026-11-16 22:30）**：`experiments.html` 新增 `#round14`（8 卡：当时的在飞/A1′ 终判/逐上下文与副作用/判决仪器 ±1 帧缺陷/TEI·TEI∞ TARGETED/人耳与写错的判据/H1 判掉/v4 已建）；`results.html#eval` +1 卡（span ±1 帧 30 pp、三口径 AMBIGUOUS）；`index.html` 在飞卡、`directions.html` ③ 卡、`reference.html` +8 行出处；8 页页脚统一 22:30（第十四轮）。
- **第十五轮（快照 2026-11-17 00:45）**：`experiments.html` 新增 `#round15`（5 卡：满臂 NOT_WIN / 2k 是拐点不再加预算 / v1.2 候选过验收 6/6 / G3+两条探针在飞 / 难例定向 A-θ）；`#round14` 的在飞卡改为「当时的在飞 · 已判决」并指向 §15；`index.html` 在飞卡、`directions.html` ③ 卡、`reference.html` +9 行出处；8 页页脚统一 00:45（第十五轮）。
- **第十六轮（快照 2026-11-17 02:10）**：`experiments.html` 新增 `#round16`（**7 卡**：第二候选 onset 加权 2k 过验收 6/6 + 四臂表 / 诚实限定（主判据 `low_rate` +0.038 未过 ⇒「实测更强不是机理被证实」，并写取法）/ v5 cs 重夹语料过 K0 / G1 口径改判（原门 284.2 超线、下行 252.5、上行结构性不可消除）/ 真门在渲染端 / 在飞（v4 750/2000、v5 排队、等耳朵）/ 这一轮的账）；`#round15` 的在飞卡改为「当时的在飞 · 已回填 §16」；`results.html#eval` 新增「四臂同口径」fig（v1.1 / 普通 2k / 8000 / 加权 2k）；`index.html` 在飞卡 → **「两个候选都过验收 + v4/v5 在飞 + 等耳朵」**、现在到哪卡、sitemap 附录 → `#round16`；`directions.html` 新增 `#defects`（10 条候选表 + 判不做 9 条 + 下一个 = cs 重夹，耳机阈 θ*=1.22 半音）+ ③ 卡改写；`reference.html` +8 行出处并把 `g3_v12` 改为已出数；8 页页脚统一 02:10（第十六轮）。
- 顺带修一处既有坏锚点：`dashboard.html` 的 `#v11` → `results.html#v11`（round13 起就断）。

## 2. 口径与纪律（照抄，别自行改）

- 数字只从证据文件抄，不估算：`reference/research/{v12-candidate.md §8, next-defect-survey.md, a1p-probe-2k.md §13, hard-case-targeting.md}`、`.tmp/bench/night/{ONSETW_VERDICT,FULL_ARM_VERDICT,FULL_ARM_READOUT,full_audio}.json`、`.tmp/bench/harm/v11m2/{REPAIR_V5_OK,k0_v5.json,k0_v5_frontier.json,H1_NO_RERENDER.md,ear_explain.json,tei_inf.json}`、`.tmp/logs/{verify_onsetw.log,verify_v12b.log,g3_v12.log,v4_train.log,v5_probe.log}`、`out/listen/{a1p_onsetw,a1p_focus,a1p_budget}/PACK.md`、`CHANGELOG.md`（01:05 / 01:45 / 02:00 三条）。
- 在飞一律写「进行中 + ETA + 预注册判据」，不写成结论；人耳包写「只准备、不判」。
- 已正确的老卡不改写，只更新过期状态 + 追加新卡；样式只用 `assets/site.css` 现有类（`card`/`badge ok|wait|no`/`mono`/`sup.s`/`tbl`/`nums`/`fig`），零外链。
- **普通 2k 候选（`out/candidates/v1.2/`）是备选，任何时候都不要从页面删掉**（判据：耳朵 ≤3/8 判 B 时回退到它）。
- 单臂/多臂的"自己的门没过"必须写出来（第十六轮 onset 加权的 `low_rate` 就是例子）；判据改口径必须写原门实测值 + 改判理由 + marker 首行。

## 3. 下一轮要同步的开口（截至 2026-11-17 02:10 仍未落盘）

1. **v4 时长层探针**（≈03:00 训完 / ≈03:15 判决）：T4 ≤7.36%(zh)/≤10.25%(cs)、zh `low_rate` +≥0.03、UTMOS ≥−0.020。判完要回填 `#round16` 在飞卡的 v4 行。
2. **v5 单臂**（排在 v4 之后、2000 步）：判据 = **时长不敏感**尺子（TEI∞ 臂差 CI 排 0 且为负 + 起音 level ≥0.10）；**必须自测渲染端**左边界台阶 p90，仍 >281¢ 就关线；只 T4 降而 TEI∞ 不动 ⇒ 判尺子伪影。
3. **人耳**：`out/listen/a1p_onsetw/`（A=v1.1、B=加权 2k，8 句，≥6/8 用它交付；≤3/8 回普通 2k；中间按仪器差推荐 B）。这是 v1.2 发布的**最后一道门**。
4. **基准冻结**：人耳不报变差才 `freeze_baseline.py --freeze --version v1.2`（**不覆盖 v1.1**）；产物从 `out/candidates/` 进 `models/paradee_zh_en_v1.2/`。两个候选都还在暂存。
5. **线收口**：`next-defect-survey` 已判 9 条不做；若 v4 用 TEI∞ 不过 ⇒ 整条「改目标」线应收口，预算转交付收尾。仍待用户拍板的换尺子项见 ROADMAP §6。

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

- `dashboard.html` 的曲线数据 `assets/data.js` 快照仍是 2026-11-15 14:06（**未重生成**），页首/页脚已注明，别把它当当前状态。
- ETA 只能当"预计"：满臂 8k 的 ETA 曾是线性外推、实际判 NOT_WIN；v4 的 03:00/03:15 同样是线性外推（02:03 在 750/2000、≈2.5 s/步）。
- 判决仪器对 span ±1 帧敏感 ~30 pp：任何"T4 降了多少"都要同尺子同口径配对，别跨口径引用。
- `a1p_focus` 包内实测 11 句（8 判别 + 1 对照 + 2 混读），PACK.md 头部文字写"2 句对照"是笔误；以 `expectations.json` 为准。
- 第十六轮的 G1 卡片写的是"原门超线 + 改判下行"，**不要**为了让页面好看把它改成"通过"。
