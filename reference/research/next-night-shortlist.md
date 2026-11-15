# 下一夜候选清单（5 份侦察报告 + 我方复核的合成，2026-11-16 00:10）

> 输入：lit-scout2（文献）、method-scout（约束内发散）、route-audit（路线审计）、metric-gap（尺子与竞品）、
> titl-deepdive（TiTL 一手复核）；harm-mech / soup-inventory 仍在跑。
> 本文只写**结论与判据**，不重复各报告的原始表（各报告落盘在 `.tmp/bench/<名字>/`）。

## 0. 我复核过、且**改变了决策前提**的三条

| # | 报告说法 | 我的复核 | 影响 |
|---|---|---|---|
| 1 | method-scout：**RTF 余量是 2T 的 +8~11 %，不是 +25 %** | ✅ `out/reports/rtf.json`：1T worst **35.7×**（门 30）、2T worst **53.4×**（门 48 → +11 %） | **路线 B（加宽 head/trunk）有踩门风险**：blocks 4→6 = +11.3 % decoder FLOP、dim 160→192 = +12.5 %，一口吃光 2T 余量 |
| 2 | method-scout：**9 MB 门只剩 0.538 MB**，10 MB 门剩 1.538 MB | ✅ int8 = 8,462,135 B | 任何 >0.5 MB 的候选本质上是"新建 v1.1 基准"，不是"在 9 MB 里加东西" |
| 3 | lit-scout2：小 Kokoro 的残余缺陷是**2 kHz 以上**谐波对比度 | ❌ **本栈不成立**：分带实测（`harmonic-band-profile.md`）缺口在 **1–2 kHz**（en −0.613 / zh −0.270 / cs −0.236），≥5 kHz 教师自己≈0 | "2–8 kHz 子带判别器"会给错方向；要用就在 1–2 kHz |

另复核通过（与报告一致）：text 4.232 M（predictor 2.163 / bert 0.846 / text_encoder 0.812 / asr_proj 0.361）、
decoder 3.653 M（encode 0.752 / decode 1.878 / **head 0.990**）、style 行 `(2,32)` 与 `(2,16)`、
`harm_loss` 的 8 个 1 kHz 带**等权**且归一化除以 `v.sum()*8`。

## 1. 最重要的一条：**TiTL 的 +0.096 不是"配方"，是"预算"**

titl-deepdive 读一手论文（Table 5）+ 训练代码后分解：

| 配置（en af_heart，200 句） | UTMOS | Δ |
|---|---|---|
| Paradee released decoder（= 我们 v1.0 的起点，4.3701 vs 4.371 同分） | 4.371 | — |
| 新配方 @ **同预算**（目标重渲染 + 头蒸馏） | 4.372 | **+0.001** |
| + stage-1 谱损失 20k→50k（其中 20k 是 warm restart） | 4.414 | +0.043 |
| + GAN3 **5k→30k**（final recipe） | 4.467 | +0.053 |

→ **配方 1 %，步数 99 %**。且我们自己的配置只有 **stage1 20k + GAN3 3k**，而 vendor v1.1 配方是 **40k + 15k**
（权威出处 `vendor/paradee/training/README.md:77,79`；我们脚本自己写的是 20k/10k/3k，`run_m4_vhead.sh:59`、`run_m4_stage2.sh:20`）
——**我们只跑了 vendor 预算的 1/2 与 1/5**。

recipe-gap 的逐参数对账（`--mel-weight 3` / `--harm-weight 2` / `--mod-weight 5` / lr 2e-4+warmup 500 / seg 64 / shards 999 /
MPD+MRD 判别器 / LSGAN / 无 EMA）**全部就是 vendor 自己的值**——我们**没有偷偷改过任何默认值**，故 zh 的 0.24 缺口不能归给配方。
两个结构性差异：① 每桶只覆盖 **13.7 epoch（vendor 53，差 3.9×）**；② 起点是 v1.3 热启动，vendor 是 `dec_A_gan3`（血统不同，未知）。
术语澄清：**warm restart（在已冷却权重上重热）是复现论文 Table 5 那行的正确形状**；"直接跑满 40k"是另一个实验（模型与 Adam 状态都不同）。

三条"不可移植/不需要"（已核）：
1. **显式 inverse-STFT 头蒸馏**：论文前提是 "the student's generator has exactly the same head"。
   我们头是 80 fps × gain/phase/noise-gain（n_fft 600/hop 150），教师头是 4800 fps × 22 bin log-mag/sin-phase
   → **坐标轴、帧率、物理量都不同，L1 无定义**。移植必须换回 Kokoro iSTFTNet generator（>1 天 + 涨体积，AGENTS #6 禁止）。
2. **source module 拷入**：我们没有 source module（解析 sine bank，0 参数）；"学生拿到教师激励"在结构上已成立，
   注入 `nz` 后目标 L1 Δ = **−0.0003**（自检）。
3. **"回归到平均值"病灶**：我们到存量目标 **0.5513**、UTMOS 4.37，论文 released decoder 是 0.550 / 4.36 → 同一个健康区间。

## 2. 排序后的候选（按"每个 GPU 小时能买到多少"）

| 序 | 候选 | 预期 | 成本 | 为什么它可能有效（与我们已封死路线的**关键差异**） | 预注册判据 |
|---|---|---|---|---|---|
| **1** | **S1b：谱损失 warm restart +20k**（从 `vh_zh_en/last.pt` step20000，peak lr **1e-4**，fresh cosine） | 论文对应 **+0.043**；保守按我们边际打五折 +0.02 | **1.8 h**（0.33 s/步） | 我们 20k 结束时 lr=0（同一余弦尾巴）；**从未在峰值 lr 上继续训谱损失**。与 S1（片段加长）、P-R0（GAN 峰值 lr）都不同族 | zh UTMOS ≥ 3.6903+0.020 且配对 bootstrap 95 % CI 下界 > 0；en/cs ≥ −0.010 |
| **2** | **soup：交付解码器 + E2 两臂平均**（β∈{0.3,0.5,0.7}；另两个候选：相位扫参三臂均值、EMA 式） | +0.01~0.03（可能在地板内） | **2.3 h**（粗扫 39 min + 复核 100 min） | 只压噪声球中心，不改轨迹；我们只试过 lr 重热（改轨迹），**从没做过权重平均**。⚠️ soup-inventory 的量化先验**下调**：本仓库**没有多 seed 同配方族**（所有解码器是同一条轨迹分叉，`rel_ls` vs `rel_rel` 的位移 5.69 % 但相关 cos≈0.21），文本端晚期 ckpt 平均位移只有 **0.17 %**（几乎无信息）；最像文献设定的只有 decoder 三成员（内插位移 2.34 %） | 配对 ΔUTMOS ≥ +0.020 且 CI 下界 > 0；cs CER 不劣 0.3 pp；**β 非单调 = 判未测出**（噪声主导） |
| **3** | **P2 静音整形（推理期）** | UTMOS ±0，段落时长 **−8.7 %**（实测 600 句：3902.5→3563.3 s；头部均值 80 ms、尾部均值 365 ms、最大 565 ms） | **0 GPU h** | 纯波形后处理；产品侧直接可感（首尾死气） | body 字/秒 p50 变 ≤0.1；zh CER 不劣 0.1 pp；配对 UTMOS ≥ −0.02；20 句抽听无截断 |
| **4** | **E-V3：style_dim 16→64（零填充，函数保持）+ 只训 style 行** | 把"冻结网络表达不了 zf_023"从**条件容量**侧排除 | **1.8 h** | E-V2 的 0.754 只否证"16 维行 + SGD"；64 维零填充第 0 步**逐位等于 v1.0**（自检 `max|\|Δw\|\| < 1e-6`），是干净的容量变量 | CAM++ ratio ≥ 0.90 → 行优化可行；≤ 0.80 → 才允许加宽 trunk |
| **5** | **GAN10（recon×10）5k 前置** | 论文 +0.014 | 4.3 h | 全仓 `--mel-weight` 只有 3（和历史 45），**从没跑过 10** | 同 1 的主/不劣门；且曲线必须 谱点 → gan10 单调 |
| **6** | **GAN3 长程 fresh cosine（8k，8.6→9.5 h 按 3.42 s/步实测）** | 我们的 GAN 边际 1k→3k = **+0.068**，但 3k→6k≈0 是在 lr→0 尾巴上量的（不合法起点）；fresh cosine 10k 未测 | **8.6 h** | 与"对抗延长"实验的关键差异：那条是 resume 已跑完的 run（lr 已≈0） | ΔUTMOS ≥ +0.03 且单调；否则判"GAN 预算已吃满"并关线 |
| ~~7~~ | ~~harm_loss 频带加权（1–2 kHz ×5）~~ **撤回 00:25** | — | — | 目标本身是伪影：1–2 kHz 缺口 85–95 % 来自掩码/F0（F0 误差 109–169 音分 vs 掩码容差 20 音分），真值 ≤1 dB | 由 §4c 的 P-L1/L2/L3 取代 |
| 8 | **谐波路径反事实消融**（head 的 `gb`/`gn`/`a` 逐项置零，纯推理期） | 诊断：一句决定 1–2 kHz 是"损失指错地方"还是"容量" | 0.7 h | 不改损失、不改权重，只做反事实；与 E1b（改损失）正交 | gb=0 或 gn=0 使 \|gap\| ≥ 30 % → 进 #7；< 10 % → 判容量，改走 #4/加宽 |
| 9 | 1–2 kHz **子带判别器** | \|gap\| −15 %，UTMOS +0~0.02 | 3.5 h | 文献是 2–8 kHz；我们实测缺口在 1–2 kHz | 同上；**且 E2 若 CLOSE，不允许再叠第二个判别器改动** |
| ~~9~~ | ~~1–2 kHz 子带判别器~~ **撤回 00:25** | — | — | 同上：会去优化一个不存在的缺口 | 同上 |

## 3. 明确不做（本次新增，附理由）

- **decoder trunk 256→320 / blocks 4→6 / dim 160→192**：+0.6~1.2 MB 且 **+11~12 % FLOP** → 吃光 2T 的 +11 % 余量，
  且外部证据（论文 Table 8）加宽无效。**路线 B 必须先解决 RTF，再谈加宽。**
- **两阶段顺序调换**：没有 ≤1 GPU h 的最小实验（要 4.4 h），与 #1/#2 抢槽位。
- **62 GB 池 / 头蒸馏 / from-scratch 重训**：在我们头上分别"不需要 / 不可移植 / 我们已经不在那个坑里"。
- **PTQ 精修**：独立文献（arXiv 2609.28974）与我们实测都落在噪声地板 → **永久关线**。

## 4. 建议的下一夜 = S-TiTL-1（8.3 h，两个真缺口，各带判据）

```bash
export HF_HUB_OFFLINE=1; PY=vendor/paradee/training/.venv/bin/python
V=$($PY scripts/voices.py | awk '/^--voices/{print $2}')
# ① 谱损失 warm restart +20k（1.8 h）—— 全表性价比最高且完全未测
$PY scripts/train_vhead.py --head v2 --dim 160 --blocks 4 --fine-stft --harm-weight 2 --mod-weight 5 \
  --voices "$V" --init-from checkpoints/vh_zh_en/last.pt --steps 20000 --lr 1e-4 --bs 16 --shards 999 \
  --data-glob 'data/teacher/*/shard_*.pt' --eval-every 2500 --device mps --tag _zh_en_s1b
# ② GAN10 5k（4.3 h，recon×10；先把 run_m4_stage2.sh 的 --mel-weight 3 复制改成 10）
# ③ GAN3 2.5k（2.2 h，fresh cosine）
# ④ 600 句配对评测（0.4 h）
```

**判决（写死）**：主门 zh ≥ +0.030 且 CI 下界 > 0；不劣 en/cs ≥ −0.010；**曲线必须单调**（GAN10 低于谱点 = 立即 FAIL）；
Δ ∈ [+0.015, +0.030) 只保留动了的那一项；Δ < +0.015 或非单调 → 判"TiTL 增益不可迁移到热启动栈"，**关线**。

**先验（别抱期望）**：我们自己的边际率 1k→2k→3k GAN = 3.6225/3.6715/3.6903（递减），P-R0 在峰值 lr 上 400 步饱和（+0.0218）。
最可能的结局是 FAIL → 关线；这个夜的价值是**用一个夜把它钉死**。

## 4b. soup 的合法性硬边界（soup-inventory 实测）

- **style 行数是硬边界**：v1.0 全族 2 行；`*_v3` / `*_zf023` / `v3stub` 是 3 行 → 不同参数空间，**拒绝**（补齐/截断都会改行语义）。
- **只平均 `model`**：`D`（120 键 3.25 M）+ `optD` 只在 `last.pt`，判别器永不导出，平均其优化器状态无意义；`opt` 一律丢弃换新。
- **重复文件必须去重**：`flat` ≡ `gan`、`gan3/step3000` ≡ `gan/step3000`、`baseline/*` ≡ `last.pt`（sha256 相同）——否则隐性双倍权重。
- **`--train-style-row` 产物不能当成员**：非 style 键 138/138 逐字节相同（trunk 0 位移），平均只会破坏 row2 语义。
- **评估陷阱**：`data/config_zh.json` 现为 3 音色 → `make_eval_set` 的 `n_voices=len(voices)` 会让 2 行 ckpt **shape mismatch**；草案已写死 `--voices en_af_heart,zh_zf_002`。另：`make_eval_set` 的噪声种子按**序号**而非句子 → soup 臂之间噪声不配平，**只信配对 CI 下界**。

## 4c. 谐波仪器修正（P-L 系列，2026-11-16 00:25）

发现（[harmonic-band-profile](harmonic-band-profile.md) §6 勘误）：1–2 kHz “缺口” 85–95 % 是**掩码/F0 伪影**，
真值 ≤1 dB；`train_vhead.harm_loss` 用的是同一条错位映射（帧配窗口起点的 F0，错 1024 采样 = 42.7 ms；
掩码宽度在 1–2 kHz 只容 20 音分，而 tracker F0 误差 109–169 音分）。

| 任务 | 内容 | 成本 | 判据 |
|---|---|---|---|
| **P-L1** | `harm_metric.py` 改窗口中心 + 逐帧 F0 精修；输出 published / corpus / refined 三口径 | 20 min CPU | 回归自检必须复现 gap_pub（−0.57/−0.25/−0.42）与 gap_truth（−0.08/0.00/−0.12） |
| **P-L2** | 修 `train_vhead.harm_loss` 同一条映射 → 700 步热 lr 探针 A/B | 50 min GPU | 修好指标后 gap 不复原 **且** 配对 UTMOS CI ≥ 0；若无变化 → **删掉该损失** |
| **P-L3** | 只把 `gn` 在 1–2 kHz 降 3 dB 后重渲染 60 句 | 20 min CPU | 指标改善 ≥0.05 且谱平坦度差 ≤0.01 且 UTMOS 不降 |

**E1b（相位损失）从 CLOSE 降级为 UNKNOWN**：那条零结果是在伪影主导的仪器上测的（“相位不改幅度谱”的量纲论证仍成立，
但“实验证明相位损失无用”不成立）。

## 5. route-audit 的口径问题（必须修，否则会继续误导预算）

| # | 问题 | 修法 |
|---|---|---|
| 1 | **D2「接缝统计正则」被判 NO-GO，但没有任何产物/日志/verdict**——那三个数字逐字是 R1 半调换（TS 臂）的读数 | 标为「D2 未跑」，撤掉判决 |
| 2 | TiTL 在 CHANGELOG 顶部仍写"唯一突破方向、尚未开跑"；18:15 的自检已把**片段级**前提否证；本文又把"配方 vs 预算"分开 | 三处统一为"配方 +0.001 / 预算 +0.095；片段级目标否证；`titl-stage1-rerender.md` 进 research 索引" |
| 3 | **CAM++ 三个锚点（0.9740 / 0.9243 / 0.7055）没有落盘文件**；落盘同仪器值是 G2 zh **0.9495**（n=200）、G1 zh 0.9843、ev2 0.9187/0.7535（n=8） | 文档改引落盘值，v1.1 门锚改为 **≥0.90 vs 0.9495** |
| 4 | **RTF 三套锚点**：manifest 33.2/53.2、验收日志 35.1/52.0、`rtf.json` 35.7/53.4 | 统一只引 `rtf.json`（空载），其余标"不同负载下的测量" |
| 5 | `AGENTS.md` #11「73 行必须随机」→ 实际 178−106 = **72 行** | 改 72 |
| 6 | `CHANGELOG.md:382` 链接 `AGENTS.md#state-r8` 不存在（`check_doc_links.py` EXIT=1） | 改锚点或删链 |
| 7 | 封死路线**无一经人耳**（全项目只有两处人耳记录） | 在封死清单加一行口径注："仪器判决，非听感判决" |
