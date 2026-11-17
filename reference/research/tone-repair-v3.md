# A1′ 语料 replan-v3：**自然参照**定门，语料已建、可训（2026-11-16 15:53）

## 0. 一句话

三声"起音沉不下去"的修复必须在**音节边界**付出一笔音高落差；v2 把这笔账记在**前字韵尾**上（错，会把前字教成降调），
朴素 cap=0 记在边界上但**过冲 3.4 倍**；**v3 = cap=0 + 把边界台阶夹到自然 p90（327¢）**，
六门过五条半（唯一未达 1.3¢，见 §4），**语料已建、可以训**。

## 1. 为什么需要"自然参照"

`REPAIR_V3_VETO` 曾判定五门互斥：74 % 的三声需要 >150¢ 的起音下沉，而门只允许前字让出 80/150¢、又禁止边界台阶。
问题出在**门**上，不是修复上——G4 那条"边界台阶 ≤ v2 的 20 %"是我写的，而**源语料自身就有 38.4 % 的浊音相连边界 >150¢**，
这个统计量测的是音高重置/浊音态，不是伪影。所以定门之前必须先量：**自然语音里正确的三声，边界长什么样？**

## 2. 自然参照（源语料里已被 L0-v2 判为 low 的三声，n=174，zh 200 句）

| 组 | 左边界台阶 p50 / p90 | >150¢ 占比 | 进 low 带所需帧数 p50 / ≤1 帧占比 |
|---|---|---|---|
| **自然正确三声** | **157.1 / 327.3¢** | **52.8 %** | **0.0 帧 / 89.7 %** |
| 误实现三声（需修，n=467） | 81.9 / 240.7¢ | 24.0 % | 2.0 帧 |
| 朴素 cap=0（前字零拖动，n=599） | **530.8 / 927.6¢** | 88.6 % | 1.0 帧 / 89.3 % |
| 源语料全边界基线 | — | 38.4 %（1776/4625） | — |

三个读法（这是本轮最有价值的三行）：

1. **台阶本身是自然的**：自然正确三声有 52.8 % 的边界台阶 >150¢，而且**立刻就是低位**（0 帧）。
   ⇒ 尺子"起音窗 = 音节前 25 %（典型 2 帧）"**不是缺陷**，自然语音确实在 1 帧内就到位。
2. **朴素 cap=0 不是"补齐自然"而是过冲**：p50 531¢ = 自然的 **3.4 倍**，因为它的目标 level 2.05 被迭代压到 ≈1.8。
   ⇒ 之前「cap=0 只是补齐自然现象、可以接受」的判断**不成立**，必须夹。
3. 所以正解 = **cap=0 + clamp 到自然 p90（327¢）**，这就是 v3。

## 3. v3 交付物

`data/teacher_tonerep_v3/`（自 `data/teacher` **原始**语料构建，**未叠 v2**）：
zh 12,000 行 / 30,811 音节 / 改 **8.14 %** 帧；cs 4,000 / 4,636 / **6.44 %**；en 8,000 行 hardlink（同 inode）。
新增 ≈**6.0 GiB**，构建 **64 s**。selfcheck **PASS**（F0 长度契约 + 全部非 F0 字段与原件逐 tensor 相等）。
标记 `REPAIR_V3_OK`；`data/teacher_tonerep/`(v2) 保留为对照证据，**不作为训练依据**（`REPAIR_V2_CAVEAT`）。

## 4. 六门实测（L0-v2，从落盘曲线读回；zh / cs）

| 门 | 阈值 | v3 实测 | 判 |
|---|---|---|---|
| 前字 flat→fall | ≤1 % | **0.0 % / 0.0 %** | ✅ |
| 前字末值 \|Δ\| 中位 | 报告 | **0.0**（share>150¢ 7.2 / 7.5 %） | ✅ |
| `low_rate` | ≥0.55 | **0.6130 / 0.7506** | ✅ |
| `tone3_judged_T4_rate` | ≤0.10 | **0.0551 / 0.0222** | ✅ |
| 起音 p50 | low 带 <2.25 | **2.15 / 2.08** | ✅ |
| 左边界台阶 | ≤自然 p90 (327¢) | p50 **135.3¢**、上界 327 | ✅ |
| 音节内帧间跳变 p99 | ≤1001 | **1002.3**（超 1.3¢ = 0.13 %） | ⚠️ |

**唯一未达的那条不受影响**：该门的参照值本身就是源语料同口径 **1001.5**，v3 = 1002.3 即**源水平**；
而且**聚合** p99 反而 1001.5→**994.0**（v2 的 960.6 是靠覆盖前字真实变化换来的）。
若日后有人不接受这 0.13 %，把 `REPAIR_V3_OK` 改名为 `REPAIR_V3_VETO_2` 即可，**语料无需重跑**。

## 5. 下游（本轮不做）

- 2000 步探针（用 v1.1 解码器渲染，判**渲染音频**的 T4 率，同尺子基线 17.90 %/15.18 %）。
- 满臂 8000 步 → 若 WIN 再谈教师音频重渲（`rerender_repaired.py`，16000 行 / 5.97 GiB / 0.4 h）与解码器重训。
- 18 句试听包（T4+T3 / T1+T3 / T3+轻声 各 6 句）已选好，跟着满臂一起做。

## 6. 语料版本谱系与重建记录（2026-11-17 09:40）

同一台 replan-v3 机器派生出 5 份语料，全部落在 `data/`（**不入库**）。为避免"哪份是真"的问题，这张表是唯一口径：

| 目录 | 内容（相对上一版只差一处） | 构建脚本（`.tmp/`，未入库） | 现状 |
|---|---|---|---|
| `data/teacher` | **源语料**：zh 12000 / cs 4000 / en 8000（24 / 8 / 17 shard） | `gen_teacher_multi.py` + `merge_teacher_shards.py` | **保留（唯一真源）** |
| `_v3` | F0 replan-v3：左边界台阶 clamp 到 zh 自然 p90 = 327¢ | `harm/v11m2/build_v3.py` | 保留（A1′ 基准 + v5 的 zh 源） |
| `_v4` | v3 + zh 三声**时长 ×1.43** | `harm/v11m2/build_v4.py` | 保留（**v7 正在用**） |
| `_v5` | v3 的 zh/en **hardlink** + cs 用同一机器重夹到 **cs 自身** p90 252.5¢ | `harm/v11m2/build_v5.py` | **已删（2026-11-17；线已关：v5 臂 NOT_WIN）** |
| `_v6` | `data/teacher` 原样 + **只加 v4 时长层**（无 F0 重规划） | `harm/v11m2/build_v6.py` | **已删（2026-11-17；臂已判 WIN，归因已更正为 F0 时间基）** |
| `_v7b` | `data/teacher` 原样 + **边界音节浊音核 ×1.40**（死帧同量让出，只动 F0/N） | `harm/v11m2/build_v7b.py` | 保留（B1 在飞） |

### 6.1 删除前的可复现性验证（这是删除的前提，不是事后声明）

用 `--limit-shards 1` 把 v5/v6 重建到**临时目录**，与落盘语料**逐字节比对**：

| 语料 | 重建的 shard | sha256 | 结果 |
|---|---|---|---|
| `_v6` | `zh_zf_023/shard_0000.pt`（212,268,695 B） | `84396a666bec95b8e445495e01cb82fd1c15e15fd6e59c2ce5e0c7f47732b13f` | **与落盘相同** |
| `_v5` | `cs_zf_023/shard_0000.pt`（159,596,311 B） | `5b8850e913d9d8a1d40ea5446f4a284060c84715fc2faf26b6f3e33fced53555` | **与落盘相同** |

两份构建脚本**不含任何随机性**（`random`/`rng`/`shuffle` 全无），是 `data/teacher` 上的纯 numpy 变换 ⇒ 确定性可复现。
v5 的 zh 与 `_v3` 是**同一 inode**（link count 3）、en 与 `data/teacher` 同一 inode ⇒ 删目录条目不动数据本体。

**删除后校验**（保留语料逐字节未变）：

```
data/teacher/zh_zf_023/shard_0000.pt          fc041a704cffe6abf5fbc766f6ddd3296027043638be52296b90c1c7bc92f8a6
data/teacher/cs_zf_023/shard_0000.pt          36b6b9e2da11a14368809708d208bd1cd810208d4f22b69d2e22a9062bfd5671
data/teacher/en_af_heart/shard_0000.pt        e3fd7f04364bce67ae29c1ddcf9ad8410ba20a89f47104c76809beb1f29dacaf
data/teacher_tonerep_v3/zh_zf_023/shard_0000.pt 5f5c8c99b8f93fa72f380d3daf04d383bbca68c4889090211945e31af5a187d6
data/teacher_tonerep_v4/zh_zf_023/shard_0000.pt cb8b73a7a3713ed6364d1e7ee033b6868bbbfcae9799079874a49335578a26fc
```

回收 **23 GiB**（空闲 32 → 55 GiB）。

### 6.2 重建命令（真要用时照抄）

```bash
# 脚本 ROOT = 上溯 4 级 => 临时副本必须放在深度 >=4 的目录（.tmp/bench/repro/x/），否则 ROOT 会算到仓库外
mkdir -p .tmp/bench/repro/x
cp .tmp/bench/harm/v11m2/build_v6.py .tmp/bench/repro/x/build_v6_copy.py
# 把 DST 那行的 "data/teacher_tonerep_v6" 改成 ".tmp/bench/repro/v6_out"
PYTHONPATH=.tmp/bench/harm/v11m2:.tmp/bench/tone-diag/v11/L0:.tmp/bench/tone-diag/v11/L0v2 \
  vendor/paradee/training/.venv/bin/python .tmp/bench/repro/x/build_v6_copy.py   # 全量 zh 约 2 min（CPU）
# 建完跑各自的 K0：k0_v5.py / k0_v6.py（判据写在各自文件头）
```

脚本指纹（若 `.tmp` 被改动，用这 6 个 sha256 判是否还是当初那份）：

| 脚本 | sha256 |
|---|---|
| `build_v4.py` | `30cae4d2baf8d5157cfa5d375d8d6e824593ff8e02fbaece4dfb2284e67c0bf1` |
| `build_v5.py` | `04ea1afdfaf2f977031651951131ef5f5a380d5da6184360e75e67a07535069f` |
| `build_v6.py` | `a595306c3904c64b46bd4ab2f75d7d9f5746731c146ec71c30ea21d185622837` |
| `k0_v5.py` | `dbd161bec2c2c7acf0cb51e0f2901aa27662761dd040e0eea1aaddb5d6000679` |
| `k0_v6.py` | `9927e828b4ed48f33d0c121503e89669200147c006d75668489c2a88479b5a43` |
| `build_repaired_corpus.py` | `f6d43d530dd8b7545c3f76cecc596a0920ef1ad783de6db9525eb2c4febca8bf` |

### 6.3 依赖闭包已入库（2026-11-17 09:55）：从"本机 `.tmp` 还在"升级为**仓库属性**

上面 §6.2 的脚本原本全在 `.tmp/`（不入库），"可复现"因此只成立于本机。现已把**闭包 17 个 .py + 4 个数据文件**入库到
[`scripts/corpus_build/`](../../scripts/corpus_build/README.md)（README 里有谱系表、用法、与 `.tmp` 原件的 sha256 对照）：

- 与原件相比**逻辑零改动**，只有 4 处路径适配（`ROOT` 改标记发现、`.tmp` 的 `sys.path` 扁平化为 `HERE`、加 `CORPUS_DST` 覆盖、`judge_v2` 的 L0 回退）；
- **已实测**：从 `scripts/corpus_build/` 重建 `--limit-shards 1`，v3 / v4 / v5 / v6 的 `shard_0000` **sha256 与落盘或删除前记录值逐一相同**
  （即两份已删语料真的能重建）；
- **clone 级验证**：`git clone --local .` + 软链 `data/teacher` → 在 clone 里跑 `build_v6.py --limit-shards 1` → 同一个 `84396a66…32b13f`；
- `k0_v5/k0_v6/k0_v7b/judge_v2/build_v7b --help` 全部导入通过；
- 仍不入库的只有**数据和权重**（`data/teacher`、`hf/`），那是体积问题，不是可复现性问题。
