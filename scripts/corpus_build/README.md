# `scripts/corpus_build/` — 语料版本谱系与 K0 闸（**复现用，不参与训练/交付管线**）

一句话：把 `data/teacher_tonerep_*` 的**可复现性变成仓库属性**。
这些脚本原本散在 `.tmp/bench/{harm/v11m2,tone-diag/v11/L0*,dur}/`——**`.tmp/` 在 `.gitignore` 里**，
而语料目录也不入库，两者相加才能重建。缺了脚本，"删了也能重建"就只是一句话。

谱系与删除记录、两份已删语料的哈希、删除前后的校验哈希 → [`reference/research/tone-repair-v3.md §6`](../../reference/research/tone-repair-v3.md)。

## 1. 目录内容

| 文件 | 作用 |
|---|---|
| `build_short_sents.py` | **短句句源构建器**：把 AISHELL-3 官方转录（63,262 行）筛成 4,000 条 **4–15 字纯汉字** 短句，写 `data/sents/zh_short.json`（`--seed` 可逐字节重建）。**动机**：语料 ≤7 字仅 0.8 %，而学生 vs 教师的差距全在 ≤15 字短句上（见 [spear §22](../../reference/research/spear-instrument-2026-12.md)） |
| `build_v3.py` | v3 = F0 replan-v3（左边界台阶 clamp 到 zh 自然 p90 **327¢**） |
| `build_v4.py` | v4 = v3 + zh 三声**时长 ×1.43**（`stretch_durations` 也在这里，v6 复用同一份代码） |
| `build_v5.py` | v5 = v3 的 zh/en hardlink + cs 重夹到 **cs 自身** p90 252.5¢（**语料已删**，线已关） |
| `build_v6.py` | v6 = `data/teacher` 原样 + **只加 v4 时长层**（无 F0 重规划）（**语料已删**） |
| `build_v7b.py` | v7b = `data/teacher` 原样 + **边界音节浊音核 ×1.40**（死帧同量让出，只动 F0/N） |
| `build_v4_v7b.py` | **叠加**：以 `data/teacher_tonerep_v4` 为 base 再套 B1 边界层（候选 D 的语料；**拒绝写真实语料树**，必须给 `CORPUS_DST`）|
| `build_repaired_corpus.py` | replan 公共机器（`shards_of` / `expand_to_2f`），v2 的最小复现件 |
| `v3_gates.py` | `replan_v3()` 实现 + v3 的六门判据 |
| `replan_v2.py` / `repair.py` | 上一代（v2）重规划机器，仅作追溯 |
| `k0_v5.py` / `k0_v6.py` / `k0_v7b.py` | 各自语料的 **K0 闸**；判据写在文件头（**先注册，后看数**） |
| `judge_v2.py` / `tone_judge.py` / `_tone_common.py` | L0-v2 两段式判官（`tone3_judged_T4_rate` 的出处）与音节表 |
| `build_templates.py` / `templates.json` | 判官模板：从 zh 语料 200 行统计的真实分布（**数据文件，需入库**） |
| `probe.py` | `.tmp/bench/dur` 的 `parse(ps)`（纯函数，v7b 用） |
| `v3_final_zh.json` | `build_v3.py` 写摘要时引用的当年门读数 |
| `deltas_zh_zf023.npz` | `judge_v2.py --compare` 的被修前后增量（42 KB，只有那个分析模式用） |

## 2. 怎么跑

```bash
PY=vendor/paradee/training/.venv/bin/python

# 建语料（默认写到真实路径——会覆盖，先看第 4 节）
$PY scripts/corpus_build/build_v6.py                 # zh 约 2 min（CPU），逐 shard 写 + 摘要 json

# 只验一个 shard（不碰真实语料）
CORPUS_DST=.tmp/scratch/v6 $PY scripts/corpus_build/build_v6.py --limit-shards 1

# K0 闸（判据：文件头；`--n` 只影响判官那一项的抽样）
CORPUS_DST=.tmp/scratch/v6 $PY scripts/corpus_build/k0_v6.py
```

依赖：`numpy` / `torch` / `cn2an`；仓库内 `scripts/{corpus_gate,voices,hotstart}.py`；
上游 `vendor/paradee/training/scripts/{student,vhead}.py`。**不需要 GPU**。

## 3. 已验证：从本目录重建 → 与原始产物**逐字节相同**（2026-11-17 09:50）

`CORPUS_DST` 指到临时目录、`--limit-shards 1` 重建第一个 shard，比 sha256：

| 语料 | 重建对象 | sha256 | 对照 |
|---|---|---|---|
| v3 | `zh_zf_023/shard_0000.pt` | `5f5c8c99b8f93fa72f380d3daf04d383bbca68c4889090211945e31af5a187d6` | = 落盘 `data/teacher_tonerep_v3` |
| v4 | `zh_zf_023/shard_0000.pt` | `cb8b73a7a3713ed6364d1e7ee033b6868bbbfcae9799079874a49335578a26fc` | = 落盘 `data/teacher_tonerep_v4` |
| v5 | `cs_zf_023/shard_0000.pt` | `5b8850e913d9d8a1d40ea5446f4a284060c84715fc2faf26b6f3e33fced53555` | = 删除前的记录值 |
| v6 | `zh_zf_023/shard_0000.pt` | `84396a666bec95b8e445495e01cb82fd1c15e15fd6e59c2ce5e0c7f47732b13f` | = 删除前的记录值 |

⇒ **两份已删语料（v5 / v6）拿到本仓库 clone + 教师语料就能原样重建。**
v7b 的两份脚本是 **09:45 快照**，B1 定稿后会重新同步（同一套 k0 逻辑）。

**clone 级验证**（不是"应该能"，是跑过）：`git clone --local . <tmp>` → `ln -s <本仓库>/data/teacher <tmp>/data/teacher`
→ 在 clone 里跑 `build_v6.py --limit-shards 1` → 得到同一个 `84396a66…32b13f`。

```bash
git clone --local . /tmp/pz-clone && cd /tmp/pz-clone
mkdir -p data && ln -s /path/to/paradee-zh/data/teacher data/teacher
CORPUS_DST=/tmp/pz-clone/out $PY scripts/corpus_build/build_v6.py --limit-shards 1
shasum -a 256 /tmp/pz-clone/out/zh_zf_023/shard_0000.pt   # 84396a66…
```

## 4. 与 `.tmp` 原件的差别（**逻辑零改动**，只有路径）

为了让它们能在 `scripts/` 下直接跑，改了 4 处，其余逐字相同：

1. **`ROOT` 用标记发现**：原件是 `os.path.abspath(os.path.join(HERE, "..","..","..",".."))`（要求文件正好在
   `.tmp/bench/<x>/<y>/` 四层深，换个目录就算到仓库外）；现在向上找同时含 `scripts/` 与 `data/` 的目录 →
   与 `judge_v2._root()`、`_tone_common.repo_root()` 同一规则。
2. `.tmp/bench/{tone-diag/v11/L0,L0v2,dur}` 的 `sys.path` 插入 → 扁平化后都是 `HERE`。
3. `DST`（以及 v5/v6 的 `V5`/`V6`）加 **`CORPUS_DST` 环境变量覆盖**，默认路径不变——只用于验证/试跑，
   不会改变交付路径。
4. `judge_v2.py` 的 `L0 = os.path.join(os.path.dirname(HERE), "L0")` 加回退：扁平目录里 L0 助手就在同目录。

原件指纹（要 diff 时用）：

| 原件（`.tmp/bench/…`） | sha256 |
|---|---|
| `harm/v11m2/build_v3.py` | `54a86cbe374c7be07857a1f7bb48561f344af0b9a2323abc6405e3e9a933a412` |
| `harm/v11m2/build_v4.py` | `30cae4d2baf8d5157cfa5d375d8d6e824593ff8e02fbaece4dfb2284e67c0bf1` |
| `harm/v11m2/build_v5.py` | `04ea1afdfaf2f977031651951131ef5f5a380d5da6184360e75e67a07535069f` |
| `harm/v11m2/build_v6.py` | `a595306c3904c64b46bd4ab2f75d7d9f5746731c146ec71c30ea21d185622837` |
| `harm/v11m2/build_v7b.py` | `9475fa5512af9cc2f369b80e9a7a4f541ee523f0388646a62f48a29aafc8752c`（09:45） |
| `harm/v11m2/build_repaired_corpus.py` | `f6d43d530dd8b7545c3f76cecc596a0920ef1ad783de6db9525eb2c4febca8bf` |
| `harm/v11m2/v3_gates.py` | `6a9aeb6dee07ebfc252611ce9c1a0aeca0b0fd482f0c4d9e8fad5e3b247ae811` |
| `harm/v11m2/repair.py` | `3e54e813a9354a796815852e80f1f117ca9e424d9633b0d2674ca5c0354427b2` |
| `harm/v11m2/replan_v2.py` | `58bbcb61ca01c03b1fb9ed033fcf09d4c2e07cc17ab7a47bf143bfad5bb4847e` |
| `harm/v11m2/k0_v5.py` | `dbd161bec2c2c7acf0cb51e0f2901aa27662761dd040e0eea1aaddb5d6000679` |
| `harm/v11m2/k0_v6.py` | `9927e828b4ed48f33d0c121503e89669200147c006d75668489c2a88479b5a43` |
| `harm/v11m2/k0_v7b.py` | `db5997475860106461c5c9cdca2fea59ec084001f5c1b24d9f3b26b644ee69be`（09:45） |
| `tone-diag/v11/L0/_tone_common.py` | `5b1a7b88b383ec9e98a66feebc836b3f11c42224bb7c3a87af9b9c74c96efc82` |
| `tone-diag/v11/L0/build_templates.py` | `0e6110626b481f0014a4567d6ede172b237f17d13e5bff3a284c260e3a702c10` |
| `tone-diag/v11/L0/tone_judge.py` | `820b165ba04b25164bcb74e582b28b7dfcdb9a51dfda641327ac6ccebfda02f6` |
| `tone-diag/v11/L0v2/judge_v2.py` | `d583d4c7b396fa6d7c55834dad5bb3b5125b20e7e58af1df3954dc5541327b1b` |
| `dur/probe.py` | `9a6a0a7c025e5700febde0de784ef100908db648ed6b97d60a6ee5f579d595fd` |

## 5. 注意（用之前读这三条）

1. **默认路径会覆盖真实语料**。要试跑/验证一律 `CORPUS_DST=...`，不要裸跑。
2. **`--limit-shards 1` 只写 1 个 shard**，但脚本末尾有 corpus-wide 闸（会读整个 `DST`）——
   所以"单 shard 验证"只比 **shard 哈希**，不看闸结论；完整 K0 要在完整语料上跑。
3. **`data/teacher` 不在仓库里**（教师语料不入库）。没有它就无从复现；它由
   `scripts/gen_teacher_multi.py` + `scripts/merge_teacher_shards.py` 从教师模型合成（见 AGENTS §5.1）。
