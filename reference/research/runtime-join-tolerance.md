# v1.2.1 运行时：接缝 / 句间死气 / 前端容错（预注册 + 验收记录）

日期：2026-11-25。任务边界：只改运行时（`scripts/paradee_zh.py`），**不动任何权重、不改 `models/paradee_zh_en_v1.2/`**。
本文分两半：§1 是**先写死的判据**（写于动手之前），§2 起是验收结果。判据不改、只追加。

触发：用户 2026-11-25 要求把「接缝 + 句间死气」与「前端容错」做完，连同已合并的 **A（惰性英文前端）** 一起发 **v1.2.1**。
底稿：[product-levers](product-levers.md) §3（接缝/死气）、§4（容错）。前序：[runtime-slimming-acceptance](runtime-slimming-acceptance.md)（A 的验收）。

---

## 1. 预注册判据（2026-11-25 动手前写死）

### 1.1 仪器（与 product-levers §3.2 同一把尺，数字才可比）

| 项 | 定义 |
|---|---|
| 静音帧 | 10 ms 帧（240 samples @ 24 kHz），帧 RMS 低于**该段音频峰值帧** −40 dB |
| `head_ms` / `tail_ms` | 一段音频开头 / 结尾的连续静音帧长度 |
| `gap_ms`（缝合处） | 成品音频上，第 i 段的 `tail_ms` + 第 i+1 段的 `head_ms` |
| `dead_air_pct` | Σ 句间静音 / 总音频时长（**不含**段落首头与末尾，与 product-levers §3.2 同口径） |
| 配对 UTMOS | 同一段落、同一 `NOISE_SEED`、join 开/关两臂逐段配对，自举 CI |

### 1.2 接缝与死气（join）

现状（product-levers §3.2 实测）：块间接缝 **870 ms**（570 尾 + 300 头）；句间 **755–935 ms**；`dead_air_pct` **19.8 %**。

| # | 判据 | 通过条件 | 怎么测 |
|---|---|---|---|
| **P-J1** | 长句接缝 | 无标点中文被切成 ≥2 块时，**每个**句内接缝 `gap_ms ≤ 200` | `join_probe.py` |
| **P-J2** | 句间停顿 | 5 句段落，**每个**句间 `gap_ms ∈ [240, 340]`；`dead_air_pct ≤ 10 %` | 同上 |
| **P-J3** | 不截语音（可证明，不靠听） | ① 每个被丢弃区间内峰值 ≤ 0.01 × 全段峰值（即 −40 dB）；② 保留区间与原始音频**逐样本相同**（只允许丢弃区间边缘 5 ms 余弦淡出，且该段能量 ≤ −35 dB） | 同上，断言式 |
| **P-J4** | 不劣化（客观） | n=100 段落、两臂配对 UTMOS：**CI_lo > −0.030**（δ=0.030，AGENTS §6.4-2）；逐句 CER 两臂差 ≤ 0.5 pp | `join_eval.py` + `utmos_score.py` + `asr_zh_cer.py` |
| **P-J5** | 契约不变 | `np.concatenate(stream())` 与 `__call__` **逐字节相同**；`golden_check.py` 34 句 PASS；`with_timestamps` 时间轴不越界、单调 | 现有门 |
| **P-J6** | 退路 | `PARADEE_ZH_JOIN=0` 复现 v1.2 音频**逐字节相同** | `join_probe.py` |
| **P-J7** | 人耳（否决式，用户执行） | 24 对音箱里**判"更差/被截断"的句数 = 0** ⇒ 劣化率上界 11.7 % | `out/listen/v121_join/` |

**P-J4 的样本口径说明**：单句输入 join 不生效（首段即末段），所以**必须用多句段落**测；若用单句测，两臂逐字节相同，"通过"没有信息量。

### 1.3 前端容错（tolerance）

现状（product-levers §4.2，29 条电池）：URL / emoji / 生僻字 / 韩文 / en-dash 百分比范围 → **硬崩 `OOVError`**，整句不发音。

| # | 判据 | 通过条件 |
|---|---|---|
| **P-T1** | strict 契约不变 | 29 条电池里，strict 模式**报错的集合与今天完全相同**（崩溃不是 bug，是 AGENTS §2 #2 的硬约束） |
| **P-T2** | tolerant 不崩 | 29 条**全部**不抛 `OOVError`；每条要么出非空音频，要么被显式记为"丢弃"并在 `last_dropped` 里给出原因与字符 |
| **P-T3** | 不许静默 | tolerant 下每次丢弃都进 `self.last_dropped`（列表，可为空）并 `warnings.warn` 一次；**没有任何丢弃是完全无声的** |
| **P-T4** | 正常文本零影响 | ① 34 句金句 tolerant 与 strict 的音素串**逐字节相同**；② 语料全量 24,000 句 `sanitize_text()` 返回原串（`==`）；③ 随机 500 句语料 tolerant 音素串与 strict 逐字节相同 |
| **P-T5** | 默认值 | 不设 `PARADEE_ZH_TOLERANT` 时 = **strict**（默认必须是最严的那个，AGENTS §6.2-2） |

### 1.4 发布（v1.2.1）

| # | 判据 |
|---|---|
| **P-R1** | 权重零改动：`paradee_int8.onnx` sha256 仍为 `1edd554d…2013c9a3`；`freeze_baseline.py --verify v1.2` PASS 8/8 |
| **P-R2** | 体积不变：单文件 **8,462,409 B**；v1.2.1 交付目录 = onnx + config + `VERSION.txt`，**不含** fp32 与 `held_*.wav` |
| **P-R3** | RTF 不退化：`rtf_bench.py` 1T ≥25×、2T ≥40×（空载） |
| **P-R4** | 默认值自证：`verify_artifact.sh` / `golden_check.py` / `rtf_bench.py` / `paradee_zh.py` 文档串的默认 ONNX **全部**指向 v1.2.1（AGENTS §6.2 原则 2、6） |

---

## 2. 实现

（待填：改动点、常数、为什么只裁内侧边、淡出长度）

## 3. 验收结果

（待填）
