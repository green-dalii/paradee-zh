# docs 漂移审计 #2 — F0 线 / v1.1 运行状态 / 新开关 / 未记录项

> 只读审计（2026-11-16 10:20–10:45，CPU；训练在 MPS 上跑，未启任何训练/评测/合成）。
> 范围：`f0-contour-fidelity.md` §7、`reference/research/README.md` 索引、`ROADMAP.md` §7.3（9/9b）、
> `CHANGELOG.md` [Unreleased] 的 F0/E2/P2/预检/空跑条目、`v11-run-state.md`、`reference/pipeline-deck/README.md`、
> `AGENTS.md` §5.0 两行新增、以及 `scripts/{make_eval_set,train_text}.py` 与 `.tmp/bench/{f0,v2,s1b}/*` 的实现。
> **本文件是唯一被写的文件**（未改其它任何文件）。

## ① 检查表

| # | 检查项 | 结论 | 证据（文件:行 ｜ 原文片段） |
|---|---|---|---|
| 1 | F0 出厂路径 corr / 音分 RMSE（zh/en/cs = 0.808/0.736/0.859、273/351/235¢） | **PASS** | `f0-contour-fidelity.md:117`「0.808｜273¢｜0.736｜351¢｜0.859｜235¢」；`README.md:44`「0.81/0.74/0.86、273/351/235」；`ROADMAP.md:231` 同；`CHANGELOG.md:29` 同、`:41`「0.808/0.736/0.859、273/351/235」 |
| 2 | 用语料时长（0.901/0.808/0.908、195/306/193¢） | **PASS** | `f0:118`；`README.md:44`「0.90/0.81/0.91、195/306/193」；`ROADMAP.md:231`；`CHANGELOG.md:30`、`:42` |
| 3 | chance 0.04–0.17 | **PASS** | `f0:119`「0.117/0.039/0.174」+ `:128`「chance 只有 0.04–0.17」；`README.md:44`；`ROADMAP.md:231`；`CHANGELOG.md:30`、`:42` |
| 4 | 仪器校验：同 4 行 10.04/15.74/14.80 Hz | **PASS** | `f0:105-107`（**zh/en/cs 有标签**）；`CHANGELOG.md:39`（有标签）；`README.md:44`、`v11-run-state.md:80`（**无标签**，按 zh/en/cs 读） |
| 5 | 仪器校验：n=200 12.76/17.36/12.63 Hz | **DRIFT（顺序陷阱）** | `f0:108-109`：本行数值按 **zh/en/cs** 写，但紧接着「正是 `measurement-caveats` 里的 `f0_rmse` **12.63/17.36/12.76**」——`measurement-caveats.md:75-78` 那张表列序是 **cs｜en｜zh**。同一串数字在两句里语义顺序相反，读者极易把 12.63 当 zh。`CHANGELOG.md:40` 重复同一陷阱（「n=200 上 = 12.76/17.36/12.63 Hz，正是 …常数」） |
| 6 | 配对 v1.1−v1.0：corr +0.003/0.000/−0.008、RMSE +38.0/−2.4/+38.3¢ | **DRIFT（符号 typo + 精度）** | `f0:166`「+38.0¢（CI +19.4/+57.1）、−2.4¢（…）、+38.3¢」= 正确；`CHANGELOG.md:46` 写成「+38.0/**+−2.4**/+38.3¢」（符号重复，应为 −2.4）；`v11-run-state.md:85` 写成「+38/−2.4/+38¢」（把 +38.3 压成 +38，可接受但丢精度）。三处桶序都是 zh/en/cs（未标注） |
| 7 | 后处理最好 ma3 +0.014/−3.5¢、clip3 0.81→0.52 | **PASS（附口径注）** | `f0:196,203-204,208`；`README.md:44`；`CHANGELOG.md:49`；`v11-run-state.md:83` —— 四处一致。注：`+0.014/−3.5¢` 是 **v1.0 zh 臂**的一对；同表 en 为 +0.013/+0.3¢、cs 为 +0.011/−6.4¢（`f0:196`），"最好"未写是哪个桶 |
| 8 | 探索性探针 0.698/0.561/0.722、0.724/0.532/0.710、出厂头 0.873/0.730/0.873 | **PASS（仅单处）** | 只在 `f0:248-250`（zh/en/cs 列头明确）；README/ROADMAP/CHANGELOG/run-state **零引用** —— §7.11 自述 "inconclusive，未用于任何决策"，摘要层省略属合理 |
| 9 | 是否仍写「P-F0-a 待跑/待判」或旧判据 `+0.05 / −10¢` 未改 | **PASS** | 全仓 grep 无"P-F0-a 待"；旧判据只残留在 `f0:29`（§3 预注册原文），`:65` 明写「原 +0.05 / −10¢ **撤回**」，`README.md:44`「旧判据（+0.05/−10¢）已撤回」。属"预注册留档"不是"未改" |
| 10 | 术语「帧/词」 | **DRIFT（措辞）** | `CHANGELOG.md:43`「token 级 corr 0.97–0.99，**0.12–0.16 帧/词**」；`f0:120` 是「每 **token** 平均差 0.16 帧」。这里的 token 是 40 fps 文本帧（≈音素级），不是"词" |
| 11 | GAN 进度（ROADMAP 9b / run-state / deck） | **DRIFT（三处两个数、两个 ETA）** | `ROADMAP.md:237-238`「10:00 快照 … GAN 跑到 ≈step 1000/3000（3.5 s/步 → ETA ≈11:50）」；`deck/README.md:3,13,63,107` 同「≈1,000/3,000、ETA ≈11:50」；`v11-run-state.md:1,8`「**10:10 更新** …（**10:07** step **1300**/3000，3.46 s/步 → ≈**11:45** 完成）」。**实测**（审计时 10:25）：`.tmp/logs/m4_stage2.log` 末行 `step 1650 … 3.39s/step` —— 三个快照数全已过期，且 run-state 与另两处不同源 |
| 12 | run-state 是否教读者"怎么确认当前进度" | **MISSING** | `v11-run-state.md:8` 只有会过期的绝对数；全文无 `grep -E '^step ' .tmp/logs/m4_stage2.log \| tail -1` 这类命令（`§3` 命令块只有"GAN 结束后 bash …"） |
| 13 | `run_g3_v11.sh` 断言项 vs 文档 | **PASS** | 脚本实有：`:19` `want={0:(8000,…),1:(3000,…)}`、`:26-27` step/voices **assert**、`:35-36` `npz=600` 硬 abort、`:43` `grep -o '\*\*G3: \(PASS\|FAIL\)\*\*'`、`:48` 状态写判决。文档 `CHANGELOG.md:72-74`、`v11-run-state.md:29,92`、`ROADMAP.md:239` 一致 |
| 14 | v1.0 G3 自己是 FAIL（cer_zh 8.83%、tone 8.6%） | **MISSING（run-state 未写）** | `CHANGELOG.md:74`、`deck/README.md:14`、`run_v11_accept.sh:10-11` 都写；`v11-run-state.md` 只有 `:33`「R4 G3 只报不判」，没给"v1.0 自己就 FAIL"的读数 → 接手者可能误以为 G3 FAIL 是 v1.1 的锅 |
| 15 | 8.46 MB | **PASS** | `CHANGELOG.md:52,54`「int8 **8,462,409 B**（8.46 MB，与 v1.0 同架构同尺寸）」；`v11-run-state.md:93`「int8 8.46 MB」；deck 只有 v1.0 的 `8,462,135 B`（`:56,96`）——deck 是 10:00 快照，早于 10:05 空跑，属可接受缺项 |
| 16 | RTF 1T 36.2× / 2T 54.9× | **PASS（附口径）** | `CHANGELOG.md:56`「RTF 1T 36.2× / 2T 54.9×（带 GAN 训在跑，属下限）」；`v11-run-state.md:93` 同；deck 无（同 #15 的时点）。注：`run_m6_export.sh:80-105` 内联 RTF 只有"IDLE 机器"提示、无 `rtf_bench.py` 的忙检查（`:132-139`），所以"全过"的 RTF 是**带负载下限**，不是门禁口径 |
| 17 | ROADMAP 9b ↔ run-state 是否互指/同源 | **DRIFT** | `ROADMAP.md:237-241` 的 9b 与 `v11-run-state.md` 描述同一状态却给不同进度数（#11），且 ROADMAP 9b **不链接** run-state（`:243` 只链 v11-plan §9） |
| 18 | `make_eval_set.py --f0-only` = 不加载解码器/不合成音频 | **PASS** | `make_eval_set.py:66-70` 帮助；`:99-104` 分支只 `print`，`teacher_packs=None`/`vd=None`；`:186-188` `audio=None`；`:226-232` 置空 student/teacher wav。AGENTS.md:110 描述一致 |
| 19 | `--train-only f0` 冻结范围 = `predictor.F0*` / `predictor.N*` | **PASS** | `train_text.py:349-358`：`want=("predictor.F0" in n_) or ("predictor.N" in n_)`，打印 `TRAIN_ONLY f0: … of …`；AGENTS.md:94、`f0:226`、`CHANGELOG.md:64,67` 描述一致（0.88M/4.23M） |
| 20 | **`--f0-loss cents` 是否真的改成音分目标** | **DRIFT（致命：flag 是空操作）** | `train_text.py:78-84` 只定义 argparse；**全文再无 `f0_loss`/`cents` 的消费点**，`:297` `l_f0 = (F.l1_loss(pF0,F0,…)*fm).sum()/fm.sum()/100` **仍是交付配方 Hz-L1/100**。`run_f0probe.sh:49` 会传 `--f0-loss cents`，但训练行为与 hz 完全相同且**无任何警告** |
| 21 | `--f0-weight` 是否生效 | **DRIFT（同为空操作）** | `train_text.py:85-87` 定义，全仓无第二处引用；`:297` 未乘任何 weight |
| 22 | 默认路径是否逐位等于改动前（重点 `l_f0`） | **PASS** | `git show 46f2507 -- scripts/train_text.py` 的 diff **只**改了 argparse 与 `--train-only` 冻结/优化器段，`losses()` 一字未动；默认 `train_only="all"` 时 `[p for p in model.parameters() if p.requires_grad]` 与改前 `model.parameters()` 同集合同顺序 → 优化器等价 |
| 23 | AGENTS / f0 §7.10 / CHANGELOG 对 cents 的描述 | **DRIFT（同 #20 根因，3 处）** | `AGENTS.md:94`「cents = 浊音帧上按音分算 + 其余帧保留旧 Hz 项」；`f0:224-227`「已落地 … `--f0-loss {hz,cents}`（cents = 浊音帧 …）+ CPU 冒烟三组合」；`CHANGELOG.md:62-68`「目标改成浊音帧上的音分 L1 … CPU 冒烟三组合均正常」→ 三处都描述了不存在的行为；冒烟"正常"只证明旧目标能跑 |
| 24 | 5 处脚本断言修复是否有 CHANGELOG 条目 | **PASS** | `CHANGELOG.md:71-80`（run_g3_v11 step/voices/npz/verdict、run_s1b_eval voices 字符迭代/tee rc/failed、run_s1b 守卫/STEP0/日志改名），并写 PASS 11/RISK 8/FAIL 5 |
| 25 | 5 处修复是否真的落地 | **PASS** | `run_g3_v11.sh:19,26-27,36,43,48`；`run_s1b_eval.sh:7,20-31,33-34,55,68-72`（voices 分割比列表、rc 先取再 tee、失败写 failed、忙检查、tokens 自检）；`run_s1b.sh:11,24,25-27`（root 守卫、STEP0 abort、旧日志 `mv .prev.log`）。PREFLIGHT 计数见 `.tmp/bench/s1b/PREFLIGHT.md:38` |
| 26 | 导出链空跑是否有 CHANGELOG 条目 | **PASS** | `CHANGELOG.md:52-60`（8,462,409 B / G4 34 句 / G2P / RTF 36.2/54.9 / `run_m6_v11.sh` 前置断言） |
| 27 | 验收臂 R1–R5 的定义是否有 CHANGELOG 条目 | **MISSING** | `grep -n "ab_pack\|验收臂\|run_v11_accept" CHANGELOG.md` **零命中**；定义只在 `run_v11_accept.sh:6-13`（文件头）、`v11-run-state.md:32-33`、`deck/README.md:14`。新增了一整个验收协议却没进 CHANGELOG（违反 AGENTS §7.1） |
| 28 | R1 的适用范围：文档写 zh，代码门三个桶 | **DRIFT** | 文件头 `run_v11_accept.sh:6`「R1 CAM++ … **zh** >= 0.90」；实现 `:50` `… for b in ("zh","en","cs")`、`:66` `R1_ok = all(...)` → **en/cs 也各要 ≥0.90**。`v11-run-state.md:32`、`deck:14` 都只写「R1 CAM++≥0.90（锚 0.9495/n=200）」（锚是 zh 值）→ 若 v1.1 的 en/cs CAM++ 落在 0.90 以下会**意外 HOLD**，而文档没预警 |
| 29 | 是否把"未跑"写成"通过" | **PASS** | F0 探针标「就绪、**未跑**」（`f0:217`、`CHANGELOG.md:69`）；验收臂标「就绪」且状态文件写判决不写 done（`run_v11_accept.sh:94`）；导出空跑明确写"空跑/没有任何东西上位"（`CHANGELOG.md:53`） |

## ② 必须改（精确到 文件:行）

**A. 最高优先：F0 探针当前是无效实验（`--f0-loss cents` / `--f0-weight` 未实现）**

1. `scripts/train_text.py:297` —— 在 `losses()` 里实现分派，默认分支保持**逐字**不变：
   ```python
   if A.f0_loss == "cents":
       voiced = (F0 > 10) & (pF0 > 10)
       l_f0_c = (F.l1_loss(12.0 * torch.log2((pF0.clamp_min(1e-3) + 1e-9) / 100.0),
                           12.0 * torch.log2((F0.clamp_min(1e-3) + 1e-9) / 100.0), reduction="none") * voiced * fm).sum() \
                / (voiced * fm).sum().clamp_min(1)
       l_f0 = (A.f0_weight * l_f0_c
               + (F.l1_loss(pF0, F0, reduction="none") * fm * (~voiced)).sum() / (fm * (~voiced)).sum().clamp_min(1) / 100)
   else:
       l_f0 = (F.l1_loss(pF0, F0, reduction="none") * fm).sum() / fm.sum() / 100
   ```
   （参考基频取 100 Hz 只是常数项，不改变梯度；关键是 log 域 + 浊音掩码。）
2. 同文件加**启动行断言**：`print(f"F0_LOSS {A.f0_loss} weight={A.f0_weight}", flush=True)`；cents 分支命中参数数为 0 时 `raise SystemExit`。
3. `run_f0probe.sh:45-52` —— 训练后加一步：`grep -q '^F0_LOSS cents' "$L/f0probe_train.log" || ABORT`，否则"cents 探针"实际跑的是 Hz 目标，判决不能归因。
4. 在 `f0:217-229`、`CHANGELOG.md:62-69`、`AGENTS.md:94` 的现状描述后加一行**修正**（不改历史句）：`⚠️ 2026-11-16 10:4x 复核：cents/weight 的 argparse 已加但 losses() 未接（commit 46f2507 只改了解析器）；修复前探针无效，已修于 <commit>`。
5. 若暂不修代码：把三处文档的"已落地/已就绪"改成"**开关已加，目标函数未接**"，并把探针从"就绪"降回"未就绪"——否则 0.7 h 的 GPU 预算会买到一个被误读为 NO-GO 的结果。

**B. R1 适用范围（会改判决）**

6. `run_v11_accept.sh:6` —— 二选一写死：要么改实现为 zh-only（`:50` 只对 zh 求和），要么把注释改成「R1 CAM++ **每桶** ≥ 0.90（锚 zh 0.9495 / en 0.9318 / cs 0.9475，`out/eval/g2/spk.json` n=200）」。
7. `v11-run-state.md:32` 与 `deck/README.md:14` 同步写成同一口径；`deck:14` 的 R2/R3 也补限定词（R2「**每桶** ≥−0.010」、R3「**仅 zh** CER ≤+0.30 pp」）。

**C. 进度数字（会过期）**

8. `v11-run-state.md:8` —— 改成：`GAN stage2 进行中；**截至 10:10 快照** ≈1300/3000（3.46 s/步）。当前进度请跑：grep -E '^step ' .tmp/logs/m4_stage2.log | tail -1（本文件不追写实时数）`；`:27` 的「≈11:45」同理改为「完成后立即执行」。
9. `ROADMAP.md:237-238` —— 保留 10:00 快照但把「ETA ≈11:50」删掉或改「（相对时间：剩 ~2k 步 × 3.5 s ≈1.9 h，从快照时刻起算）」，并加一句「实时进度 → `v11-run-state.md` §1 + 上面的 grep」。
10. `v11-run-state.md:1` 与 `:8` 的时点统一（头写 10:10、正文写 10:07 → 统一成 10:10 快照，或删掉 10:07）。
11. `deck/README.md:13,63,107` —— deck 是 10:00 快照，可保留 `≈1,000/3,000`，但把 `ETA ≈11:50` 改成「（从 10:00 起算）」或标注「本页为快照，实时见 `reference/research/v11-run-state.md`」。

**D. 记录缺口与符号**

12. `CHANGELOG.md` 在 `:52` 之前插一条 `### feat（v1.1 验收臂 R1–R5 定义 + 盲测包协议，2026-11-16 10:05）`，写死：R1 CAM++（**范围以 #6 为准**）、R2 每桶配对 UTMOS ≥−0.010、R3 仅 zh CER ≤+0.30 pp、R4 G3 只报不判（v1.0 自己 FAIL：cer_zh 8.83%>8%、tone 8.6%>3%）、R5 人耳盲测（6 句/桶 + montage + key.json）；`DELIVER_CANDIDATE` 条件 = R1+R2+R3；状态文件写判决不写 done。
13. `CHANGELOG.md:46` —— `+38.0/+−2.4/+38.3¢` → `+38.0/−2.4/+38.3¢`；并在句末补桶序「（zh/en/cs）」。
14. `f0-contour-fidelity.md:108-109` 与 `CHANGELOG.md:40`、`README.md:44` —— 给所有多桶数字加 `（zh/en/cs）`；引用 caveats 常数时写成「`measurement-caveats.md:75-78` 的 **cs/en/zh = 12.63/17.36/12.76 Hz**（= zh/en/cs 的 12.76/17.36/12.63）」。
15. `CHANGELOG.md:43` —— `0.12–0.16 帧/词` → `0.12–0.16 帧/token（40 fps 文本帧）`。
16. `v11-run-state.md:85` —— `+38/−2.4/+38¢` 补成 `+38.0/−2.4/+38.3¢（zh/en/cs）`。
17. `v11-run-state.md:33`（R4 行）补 v1.0 G3 的 FAIL 读数（cer_zh 8.83%、tone 8.6%），与 `CHANGELOG.md:74` 一致。

## ③ 可接受的历史残留（不改）

1. `f0-contour-fidelity.md:29` 的旧通过线 `corr ≥ +0.05 / RMSE ≤ −10¢`：§3 预注册原文，且 `:65` 已显式撤回、`README.md:44` 已注明"已撤回"。
2. `f0-contour-fidelity.md:120` 的"时长预测本身"行格式错位（corr 与帧差挤在同一格）——渲染问题，数字无争议。
3. `f0-contour-fidelity.md:122` 的 A 臂 v1.1 cs `0.850` 与 §7.7 配对差 `−0.008`（由 0.859 相减看似 −0.009）：配对差是逐句配对量、不是两个均值之差，允许 0.001 级不一致。
4. `deck/README.md` 不含 10:05 之后的两件事（导出空跑尺寸/RTF、R1–R5 的 CHANGELOG 条目）：deck 自述是 10:00 快照。
5. `CHANGELOG.md:89-90` 对 E-V2 的"v3stub 目录只剩空壳"描述：10:00 前已知的事实更正（`deck:105` 已改为"从未被删、cd 少一级"），CHANGELOG 该条属历史记录；如需可在其后追加一行"（2026-11-16 00:55 已更正：文件未删）"。
6. `f0-contour-fidelity.md:248-250` 的探索性探针数字未进摘要层：§7.11 自述 inconclusive、未用于决策，省略合理。
7. `run_m6_export.sh:80-105` 内联 RTF 没有 `rtf_bench.py` 的忙检查（`:132-139`）：脚本行为问题，非文档漂移；CHANGELOG/run-state 已把 36.2/54.9 标为"带负载=下限"，故不改文档。
8. `f0-contour-fidelity.md:203-204` 的「ma3 最好 +0.014/−3.5¢」只取 zh 臂：与筛查规则（三桶全中）不冲突，且四份文档一致；若要更严谨可在括号里加"（zh 臂）"。
