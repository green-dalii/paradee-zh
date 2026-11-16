# v1.1 运行状态交接 → **v1.2 起点**（2026-11-16 13:40 更新；v1.1 已交付）

> **compact / 新会话从这里开始（3 分钟）**：① 本文 §1 看当前状态；② [v12-plan](v12-plan.md) 看**接下来做什么、判据、预算**；
> ③ [v11-g3-result](v11-g3-result.md) 看 v1.1 的交付读数与其 trade-off；④ [pronunciation-plan](pronunciation-plan.md) 看读音/声调线的归因与 L0 尺子。
> 后台还有 agent 在跑（tone-diagnosis 的 L2 声调修正、polyphone-gold 的 L1 词表、quant-gap 的 int4 敏感性、g2p-arch 的泛化/内化评估），
> 产物目录：`.tmp/bench/tone-diag/v11/L2/`、`.tmp/bench/g2p/poly/L1/`、`.tmp/bench/quant/int4/`、`.tmp/bench/g2p/arch2/`。

> 目的：让下一位接手者（或压缩后的我）**不用重新推理**就知道：跑到哪、下一步敲什么、哪些坑已踩过。

## 0. 最新三条（2026-11-16 13:45；**compact 后先看这里**）

1. **读音线改主攻方向**：实测 91 个读音错里 **规则值 65.9 % / 词表 12.1 % / 开类 7.7 %**，且"背下来的表"**跨分布是负收益**（词表型映射 净 −11）。
   ⇒ v1.2 主线 B 改成 **B1a 先打开仓库里已有、已 A/B 过的 R8 规则层**（`PARADEE_ZH_READING_REV`；实测把「误译为」的 `为4→为2`，表面读音 **76.31 %→85.63 %**）
   → **B1b `tone_sandhi` 过度中性化 31 处**（地13/得11/发4/了1/只1/行1，+6.0 pp、从未 A/B）→ 词表 ≤300 条 → 只有新音节 `得 děi` 才需要动语料/权重。
   证据 `.tmp/bench/g2p/arch2/`（REPORT.md + 五个可复现脚本）。
2. **L2 声调修正：八个臂全没动**（base **0.1959**、α 0.25/0.5/0.75 = 0.1991/0.2006/0.1991、register-only 200/400 = **0.1975/0.2006**，
   realized acc 0.557–0.570）⇒ 现在的"朝模板拉"无效。**已布置三个诊断**（① 修正到底有没有落到音频上：报该音节 |ΔF0| 与中位偏移；
   ② **oracle 上界**：直接替换成规范 T3 模板看判定翻不翻；③ 被判 T4 的三声是否**起音更高**）→ 有空间就按 oracle 的 50–70% 幅度重做，
   **没空间就直接判 L2 NO-GO**（理由写死：后处理式 F0 编辑改不了三声的实现判定，得上训练侧 tone 条件化）。
   判据不变（`tone3_judged_T4_rate_next_non3 ≤10 %`）。
3. **int4 早期实测**（torch 侧 4-bit 分组量化模拟，300 句配对）：`q4_g64` **ΔMOS −0.0535**、`q4_g64_mse` **−0.0283**、只量化 `bert` **+0.0023**
   ⇒ 比 int8 的地板（±0.011）大 3–5 倍，也大于"多 31 % 参数"能买到的 ≈+0.01 ⇒ **与"int4 净负"的结论一致**。

## 1. 一句话状态

**v1.1 已交付并冻结**（2026-11-16 13:05，`models/paradee_zh_en_v1.1/` + `baseline/v1.1_manifest.json`，v1.0 原样保留）；
主音色 zf_002 → **zf_023**（人耳：zh/混读更清晰自然、en 不可分）；客观面 CER 全线更好（cs **−2.46 pp**）、DTW **1.0198**、CAM++ **0.9493**、
RTF **1T 34.6× / 2T 52.5×**；**已知 trade-off：UTMOS zh −0.132**（无可测成因 → 降为诊断读数）。
**下一条线 = 读音/声调**（用户听测发现两类问题）→ [v12-plan](v12-plan.md)。

<details><summary>历史（追述 v1.1 训练过程，可跳过）</summary>

v1.1（主音色 zf_002 → **zf_023**）的 **文本端已完成（step 8000）、解码器 stage1 已完成（step 20000）**，
**GAN stage2 正在跑**（**截至 10:10 快照** step 1300/3000、3.46 s/步 → 预计 ≈11:45；**看实时进度用下面这行，别信快照数字**）：
`grep -E '^step ' .tmp/logs/m4_stage2.log | tail -1`（ETA ≈ 剩余步数 × 该行的 s/步）；**主链已死**（GAN 阶段 ABORT 后不会再自动继续），
后续 G3、S1b 都要**手工接管**。
**今晚已就绪、只等 GPU 的四条命令**：G3 接管（已加 5 处断言）→ v1.1 验收臂（R1–R5）→ S1b 两臂 → v1.1 导出。
另外 **F0 轮廓线今晚已判完（GAP + 后处理 NO-GO）**，见 §7。

## 2. 产物与位置（都在 `checkpoints/`，非入库）

| 产物 | 路径 | 状态 |
|---|---|---|
| 文本端 | `checkpoints/text_s+mlp_zh_en_zf023/last.pt` | step 8000，voices `en_af_heart,zh_zf_023` |
| 解码器 stage1 | `checkpoints/vh_zh_en_zf023/last.pt` | step 20000，voices 同上（已核） |
| 解码器 GAN | `checkpoints/vh_zh_en_zf023_gan/last.pt` | 跑中（3000 步） |
| 语料 | `data/teacher/{zh_zf_023(24 片/12000),cs_zf_023(8/4000),en_af_heart}` | G0b 三门已过 |
| 旧 3 音色证据语料 | `data/evidence_voice3/_voice3_{zh,cs}_zf_023` | **已移出训练 glob**（见坑 3） |
| 配置 | `data/config_zh.json` = `["af_heart","zf_023"]`；3 音色副本在 `.tmp/cfg3_keep.json` | ✅ |

## 3. 下一步命令（按序，全部已加固）

```bash
# 1) GAN 结束后（≈11:45）：G3 评测（链已死，手工跑）
bash .tmp/bench/v2/run_g3_v11.sh
#   断言：文本端 step 8000 / GAN step 3000 / voices 逐字一致 / f0 npz 必须 =600 / 抓 report.md 末行判决
#   → out/eval/g3_v11/{report.md,report.json,spk.json} + out/eval/G3_V11_STATUS.txt（写判决，不写 done）
#   读法：G3 FAIL 不等于 v1.1 坏了 —— v1.0 自己在这张表上就是 FAIL（cer_zh 8.83% > 8%、tone 8.6% > 3%），
#   这两把尺子比参考实现还严；v1.1 的判决只看下面第 2 步的 R1–R3 + 人耳

# 2) 立即：v1.1 验收臂（R1 CAM++ **zh/en/cs 每桶都 ≥0.90**，锚是 v1.0 的 zh 0.9495 / R2 配对 UTMOS 每桶 Δ≥−0.010 且 CI 下界 ≥−0.020 / R3 中文 CER 点 ≤+0.50 pp 且 CI 上界 ≤+1.00 pp /
#    R4 G3 只报不判 / R5 人耳盲测）→ verdict DELIVER_CANDIDATE 或 HOLD
bash .tmp/bench/v2/run_v11_accept.sh
#   同时产出盲测包 out/listen/ab_v10_vs_v11（每桶 6 句 + montage + key.json，key 最后再看）

# 3) 通过后：导出 v1.1（新目录，v1.0 不动；前置断言含"目标目录已存在就拒绝"与"config voices 顺序一致"）
bash .tmp/bench/v2/run_m6_v11.sh            # run_m6_export（staging+体积/G4/G2P/RTF）+ verify_artifact（+CER/UTMOS）

# 4) 之后（GPU 空闲）：S1b 两臂（谱 warm restart 20k，1.85 h）
bash .tmp/bench/s1b/run_s1b.sh && bash .tmp/bench/s1b/run_s1b_eval.sh
#   已知：S1b = "+20k 步 **且峰值 lr 减半**"（v1.0 stage1 用默认 2e-4，S1b 用 1e-4），不要写成"只差步数"

# 5) 可选、便宜（0.7 h，判决免费）：F0 目标探针
bash .tmp/bench/f0/run_f0probe.sh           # 只训 F0/N 块 0.88M，cents 目标；判决用 --f0-only（2 min CPU）
```

判据（预注册，都不改）：**S1b**：zh ΔUTMOS ≥ +0.020 且 CI 下界 > 0，en/cs ≥ −0.010（[s1b-protocol](s1b-protocol.md)）；
**v1.1 验收**：R1+R2+R3 全过才 `DELIVER_CANDIDATE`（脚本文件头写死）；**F0 探针**：Δcorr ≥ **+0.10** 且 Δ居中RMSE ≤ **−100¢**（三桶全中；门槛在任何一臂训练前从 +0.05/−50¢ 抬到可听量级，
理由见 [f0 §7.10](f0-contour-fidelity.md) —— −50¢ 只有轮廓 JND 的 1/3–1/6）。另：探针脚本会 `grep F0_OBJECTIVE` 硬断言目标真的生效。

## 4. 队列与已关闭

- **已关闭**：训练侧目标/判别器族（E2 **CLOSE**：zh −0.0127 / cs −0.0100，cs CER +0.75 pp）、谐波轴（**≤1 dB，仪器误差 100×**）、
  静音整形（**NO-GO**，−0.040）、int8/QAT、读音通道、片段加长、flat 损失、TiTL 片段级重渲染。
- **排队**：S1b（预算，1.85 h）→ **F0 目标探针**（0.7 h，判决免费）→ E-V3（style_dim 16→64 零填充，0.5 h，需重建 3 行 stub + `cp .tmp/cfg3_keep.json`）→
  SWA（0.9 h）→ epoch/配比 A/B（1.5 h）→ trunk 中间层蒸馏（1.5 h）。
- **今晚新增关闭**：**F0 推理期后处理**（10 种变换全不达标，最好的 ma3 +0.014/−3.5¢）；F0 线只剩"改 F0 目标/掩码重训"（≈10 h，v1.2 量级，见 §7）。
- **不投**：加宽 head/trunk（+11~12 % FLOP，2T 只剩 +11 %）、G 网格加密（+21.5 % FLOP）、任何判别器改动（E2 规则）。

## 5. 今夜踩过的坑（都已修，别再踩）

1. **`merge_teacher_shards` 是 move 不是 copy**，且归并是**追加式**（`shard_{have+k}`）→ 重建语料前必须把旧目录改名移开；
   旧 `voice=2` 分片混入 `voice=1` 目录由 **G0b voice 归属**抓到（01:46）。
2. **`make_eval_set` 的 `--voices` 缺省读现行 config** → 不显式传参会**静默换语料与教师参考**（protocol 里已写死必须传）。
3. **"移开但保留"的目录不能留在训练 glob 的父目录下**（`data/teacher/_voice3_*` 让 GAN 阶段 ABORT，08:48）；改放 `data/evidence_*/`。
4. **`pgrep -f` / `ps|grep` 会被检查命令自身的文本污染**（今夜两次假警报）→ 用 `ps -Ao pid,command | awk '$2 ~ /python/ && /train_x/'`。
5. `.tmp/bench/<子目录>/x.sh` 的 `cd "$(dirname "$0")/../.."` 少一层（三级目录要 `../../..`）。
6. `run_m4_stage2.sh` 默认 `TAG=_zh_en_gan` 且 `rm -rf checkpoints/vh$TAG` → **必须显式传 TAG**，否则删 v1.0 交付解码器。

## 6. 观测口径

- `STYLE_GRAD` 是文本端的真门（两行须非零）：v1.0 0.047/0.113，v1.1 **0.0378/0.0536**（同号同构）。
- 训练内 8 句 EVAL **只作"没崩"检查**（曾三次与 600 句结论反向）；判决只看 G3 的 600 句。
- `harm_metric` 旧绝对值**全部作废**（错位仪器）；如需谐波读数用 `.tmp/bench/harm/harm_metric2.py`（带 `--selftest`）。

</details>

## 7. 今晚已判完的 F0 轮廓线（10:00 前完成，**不要再重算**）

- 仪器：`make_eval_set.py --f0-only`（只落精确 F0 曲线，**不加载解码器、不合成音频**）→ 600 对 **≈2 min CPU**；
  判决 `.tmp/bench/f0/pf0_analyze.py`（`--selftest` 4/4）、归因 `pf0_decomp.py`、后处理筛查 `pf0_postproc.py`、两臂 `pf0_pair.py`。
- 校验：同 4 行 B 臂 Hz RMSE = 10.04/15.74/14.80，与 `train_text` 的 `EVAL step 8000` **逐位一致**；n=200 = 12.76/17.36/12.63 Hz。
- 判决 **GAP**：出厂 corr **0.808/0.736/0.859**、音分 RMSE **273/351/235¢**；用语料时长 **0.901/0.808/0.908、195/306/193¢**；chance 0.04–0.17
  → **主源是 F0 头**（时长只吃 ~0.07 corr）。
- 后处理 **NO-GO**：10 种"不用教师"的变换无一过门（最好 ma3 +0.014/−3.5¢）；`clip3` 让 corr 0.81→0.52 ⇒ 曲线里有大量 >3 半音跳变
  → 指向"F0 损失用的是**填充掩码**而非浊音掩码"。
- **对 v1.1 无影响**：同句配对 corr +0.003/0.000/−0.008（CI 跨 0）、居中 RMSE +38/−2.4/+38¢（低于轮廓 JND 150–300¢ 一个量级）→ 继承上限，不进验收门。
- 详情 → [f0-contour-fidelity §7](f0-contour-fidelity.md)。

## 8. 已就绪但**未跑**的加固（预检产物）

- `.tmp/bench/s1b/PREFLIGHT.md`：三脚本离线预检 PASS 11 / RISK 8 / FAIL 5；5 处已修，最硬一条是
  `run_s1b_eval.sh` 对 checkpoint 里的 `voices`（逗号**字符串**）逐字符迭代 → 审计永远 abort。
- `run_g3_v11.sh` 现已断言 checkpoint step/voices、`f0/*.npz`=600、`report.md` 末行判决（`eval_report.py` **没有 sys.exit**，退出码恒 0）。
- `run_m6_v11.sh` 已用 v1.1 stage1 解码器空跑验证过整条导出链：int8 **8.46 MB**、G4 34 句 PASS、G2P PASS、RTF 1T 36.2×/2T 54.9×（带训练负载，属下限）。
