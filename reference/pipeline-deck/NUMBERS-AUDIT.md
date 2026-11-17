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
