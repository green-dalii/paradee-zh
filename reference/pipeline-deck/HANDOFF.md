# HANDOFF — pipeline-deck 同步（第十四 / 十五轮）

> 给接手 agent：本文件只记「deck 同步」这件事的已交付状态、口径与下一步。**只改 `reference/pipeline-deck/`，不 commit。**

## 1. 已交付（两轮，均未 commit）

- **第十四轮（快照 2026-11-16 22:30）**：`experiments.html` 新增 `#round14`（8 卡：当时的在飞/A1′ 终判/逐上下文与副作用/判决仪器 ±1 帧缺陷/TEI·TEI∞ TARGETED/人耳与写错的判据/H1 判掉/v4 已建）；`results.html#eval` +1 卡（span ±1 帧 30 pp、三口径 AMBIGUOUS）；`index.html` 在飞卡、`directions.html` ③ 卡、`reference.html` +8 行出处；8 页页脚统一 22:30（第十四轮）。
- **第十五轮（快照 2026-11-17 00:45）**：`experiments.html` 新增 `#round15`（5 卡：满臂 NOT_WIN / 2k 是拐点不再加预算 / v1.2 候选过验收 6/6 / G3+两条探针在飞 / 难例定向 A-θ）；`#round14` 的在飞卡改为「当时的在飞 · 已判决」并指向 §15；`index.html` 在飞卡改为「v1.2 候选已过验收 + 三条在飞」，现在到哪/页首 h2/sitemap 附录入口同步；`directions.html` ③ 卡与 lead 同步；`reference.html` +9 行出处；8 页页脚统一 00:45（第十五轮）。
- 顺带修一处既有坏锚点：`dashboard.html` 的 `#v11` → `results.html#v11`（round13 起就断）。

## 2. 口径与纪律（照抄，别自行改）

- 数字只从证据文件抄，不估算：`reference/research/a1p-probe-2k.md`（§2/§6/§7/§8/§9/§10/§13）、`v12-candidate.md`、`hard-case-targeting.md`、`.tmp/bench/night/{PROBE_VERDICT,FULL_ARM_VERDICT,FULL_ARM_READOUT,full_audio}.json`、`.tmp/bench/v2/judge_sensitivity.json`、`.tmp/bench/harm/v11m2/{H1_NO_RERENDER.md,REPAIR_V4_OK,ear_explain.json,tei_inf.json}`、`.tmp/logs/{verify_v12b.log,g3_v12.log,onset_w_train.log}`、`out/listen/{a1p_focus,a1p_budget}/PACK.md`。
- 在飞一律写「进行中 + ETA + 预注册判据」，不写成结论；人耳包写「只准备、不判」。
- 已正确的老卡不改写，只更新过期状态 + 追加新卡；样式只用 `assets/site.css` 现有类（`card`/`badge`/`mono`/`sup.s`/`tbl`/`nums`），零外链。

## 3. 下一轮要同步的开口（截至 2026-11-17 00:45 仍未落盘）

1. **G3 600 句全指标**（`out/eval/g3_v12`，≈01:05 出数）→ 与 v1.1 同批配对；这是 v1.2 能否冻结的硬条件之一。
2. **onset 权重探针判决**（≈01:35）：`low_rate` 每桶 +≥0.08 且 T4 不超 2k 臂；卡里已写"1.61× 上限、不是定向"的设计提醒。
3. **v4 时长层探针**（≈02:40）：T4 ≤7.36%(zh)/≤10.25%(cs)、zh `low_rate` +≥0.03、UTMOS ≥−0.020。
4. **人耳**：`out/listen/a1p_focus/`（2k vs v1.1，判 ≥6/8）与 `a1p_budget/`（2k vs 8k，≥5/8 判 8k / ≥5/8 判 2k / 听不出选 2k）。
5. **基准冻结**：G3 + 人耳都过才 `freeze_baseline.py --freeze --version v1.2`（**不覆盖 v1.1**）；`out/candidates/v1.2/` 目前只是暂存，**未进 `models/`**。
6. 后续方向：A-θ vs placebo P（各 2000 步，判死点 step 800），否证条件 = T4 降 ≥3 pp 但 TEI∞ 臂差 CI 触 0 或音频侧 T4 不降。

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
print("BAD:",bad or "none")
EOF
grep -n "http" *.html   # 必须为空
```

## 5. 已知风险

- `dashboard.html` 的曲线数据 `assets/data.js` 快照仍是 2026-11-15 14:06（**未重生成**），页首/页脚已注明，别把它当当前状态。
- 满臂 8k 的 ETA 曾是线性外推，实际 00:05 判 NOT_WIN；说明 deck 里的 ETA 只能当"预计"，判决前不要写成结论。
- `a1p_focus` 包内实测 11 句（8 判别 + 1 对照 + 2 混读），PACK.md 头部文字写"2 句对照"是笔误；以 `expectations.json` 为准。
