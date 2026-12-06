# baseline/ — 冻结的基准（只读）

**当前基准：v1.2.2**（冻结于 2026-12-06 22:37，`baseline/v1.2.2_manifest.json`，**supersedes v1.2.1**）——
**权重与 v1.2 / v1.2.1 逐字节相同**（同一个 `1edd554d…` int8、同一个 `dc33abe5…` config，机器已断言：
`--weights-identical-to v1.2` 预检两项 OK）；它登记的是 **12-02 之后的真实运行时**（`scripts/paradee_zh.py`
**51,063 B / `f4315fd3d15a`**，tolerant 的 OOV 修复改为按上下文判断，strict 仍默认）。
**为什么不就地修 v1.2.1**：本目录规则禁止原地覆盖已冻结 manifest，而 `43033fc` 让 v1.2.1 的 `paradee_zh.py` 哈希对不上
⇒ **v1.2.1 的 `--verify` 保持 FAIL 是如实记录，不是待修的 bug**；今后现行基准看 v1.2.2。
证词：[v122-baseline](../reference/research/v122-baseline.md)。

**上一个（交付形态）基准：v1.2.1**（冻结于 2026-11-25，`baseline/v1.2.1_manifest.json`，**supersedes v1.2**）——
**权重与 v1.2 逐字节相同**（同一个 `1edd554d…` int8、同一个 `config.json`）；v1.2.1 只改**运行时**：
惰性英文前端（A）+ 接缝/句间死气拼接（长句接缝 810→150 ms、句间 290 ms、死气 15.5→8.19 %）+ 前端容错 strict/tolerant。
⇒ **它不产生新的模型候选**，所以 v1.2 仍是"权重质量"基准，v1.2.1 是"交付形态"基准。
证词：[runtime-join-tolerance](../reference/research/runtime-join-tolerance.md)。

**上一个（权重质量）基准：v1.2**（冻结于 2026-11-17 14:30，`baseline/v1.2_manifest.json`，**supersedes v1.1.1**）——
**只换文本端权重**（三声修复语料 replan-v3 重训 2000 步 + onset 帧加权），解码器 / 音色 / 读音前端与 v1.1 完全相同。
三声被判成四声（L0-v2 曲线侧）zh **17.90 → 5.79 %**（三口径同向）、音频侧 **2.28 → 0.97 %**、zh CER **8.44 %**、CAM++ 0.9445。
**口径**：这是**读音正确率**基准，**不是"更好听"**（预注册可听性判据 2–3/8 未达到）→ [v12-release](../reference/research/v12-release.md)。
**v1.0 / v1.1 / v1.1.1 / v1.2 全部完整保留、同样禁止覆盖。**

## v1.2.2（冻结于 2026-12-06；**当前基准**）

**权重零改动。** 这一版存在的唯一理由是"把当下运行时的字节登记进基准"（详见 [v122-baseline](../reference/research/v122-baseline.md)）。

| 文件 | 作用 | 字节 | sha256 |
|---|---|---|---|
| `checkpoints/baseline_v1.2.2/paradee_int8.onnx` | 交付产物 int8（**与 v1.2 / v1.2.1 逐字节相同**） | **8,462,409** | `1edd554d…2013c9a3` |
| `checkpoints/baseline_v1.2.2/config.json` | 交付配置（与 v1.1 / v1.2 / v1.2.1 逐字节相同） | 2,502 | `dc33abe5…3b88840f` |
| `checkpoints/baseline_v1.2.2/text_side.pt` / `decoder.pt` | 与 v1.2 同一份两半权重 | 50,493,819 / 83,124,171 | `cc732522…` / `c0e89f73…` |
| `checkpoints/baseline_v1.2.2/runtime/paradee_zh.py` | **本版登记的主角**：12-02 的运行时 | **51,063** | `f4315fd3d15a…` |
| `checkpoints/baseline_v1.2.2/runtime/input_battery.py` | 前端容错门 | 10,155 | `291380e9…` |
| `checkpoints/baseline_v1.2.2/reports/` | G3 报告（**与 v1.2 逐字节相同**）+ **本次重测**的 `rtf.json` | — | — |

运行时证据**全部重测**，不引用 11-25 那批（那批早于 tolerant 改动）：交付验收 **6/6 PASS**、
RTF 1T **37.4×** / 2T **53.3×** / 4T 75.6×（空载）、`input_battery` **31/31 + 24,000 句 0 改写**、
G4 G2P **zh 113 + en 110 + cs 109 identical（OOV 0）**、金句 **34 句 PASS**、金句中文 CER **6.32 %**。
manifest 记 `weights_identical_to: v1.2`、`supersedes: v1.2.1`、`tool.schema: 3`；`--verify v1.2.2` **PASS 10/10**。

## v1.2.1（冻结于 2026-11-25；已被 v1.2.2 取代，**保留且不覆盖**）

| 文件 | 作用 | 字节 | sha256 |
|---|---|---|---|
| `models/paradee_zh_en_v1.2.1/paradee_int8.onnx` | 交付产物 int8（**与 v1.2 逐字节相同**） | **8,462,409** | `1edd554d…2013c9a3` |
| `models/paradee_zh_en_v1.2.1/config.json` | 交付配置（与 v1.1 / v1.2 逐字节相同） | 2,502 | `dc33abe5…3b88840f` |
| `scripts/paradee_zh.py` | **运行时（本版唯一的交付性改动）** | — | 见 manifest `files` |
| `scripts/input_battery.py` | 前端容错门（31 条输入 × strict/tolerant + 24k 语料同一性） | — | 见 manifest `files` |

本版不含 fp32、不含 `held_*.wav` ⇒ 交付目录 **8.1 MB**（对照 v1.2 目录 46 MB）。
`verify_artifact.sh`：**ACCEPTANCE PASS 6/6**（体积 8.46 MB / 金句 34 句 / G4 G2P 113+110+109 / 金句合成 / 中文 CER 6.32 % / RTF 1T 37.3× 2T 54.5×）。
接缝与死气、容错、以及 **UTMOS 在本栈对静音时长单调（r=+0.977）** 的口径教训：`baseline/v1.2.1_manifest.json` + [runtime-join-tolerance](../reference/research/runtime-join-tolerance.md)。

## v1.2（冻结于 2026-11-17 14:30；**权重质量基准**，v1.2.1 的权重就是它）

| 文件 | 作用 | 字节 | sha256 |
|---|---|---|---|
| `checkpoints/baseline_v1.2/text_side.pt` | 文本端（**2000 步**，`s+mlp`，`data/teacher_tonerep_v3`，`--f0-onset-weight 2 --f0-onset-frames 2`） | 50,493,819 | `cc732522…db897f2f` |
| `checkpoints/baseline_v1.2/decoder.pt` | 解码器（**与 v1.1 同一份**，stage1 20k + GAN 3000） | 83,124,171 | `c0e89f73…27761c81` |
| `checkpoints/baseline_v1.2/paradee_int8.onnx` | 交付产物 int8 | **8,462,409** | `1edd554d…2013c9a3` |
| （`models/paradee_zh_en_v1.2/paradee.onnx`） | fp32（同一次导出；**不在基准哈希表里**，与 v1.1 的做法一致） | 34,779,522 | `63886782…915e90cc` |
| `checkpoints/baseline_v1.2/config.json` | 交付配置（**与 v1.1 逐字节相同**） | 2,502 | `dc33abe5…3b88840f` |
| `checkpoints/baseline_v1.2/reports/` | G3 的 `report.json` `report.md` `set.json` + `rtf.json`（`rtf` = 1T **35.3×** / 2T **53.2×** / 4T 71.8×，空载） | — | — |

v1.2 G3（600 句 = 200/桶，**评测集逐句与 v1.1 同一批**）：zh CER **8.44 %**（v1.1 8.67）、en 14.58 / cs 7.92 %（配对 CI 全含 0）、
CAM++ **zh 0.9445** / en 0.9340 / cs 0.9429、UTMOS zh **3.5709**（配对 vs v1.1 −0.0150，CI 含 0）、`verify_artifact` **6/6 PASS**、金句中文 CER **6.32 %**。
RTF 与 v1.1 **不可分辨**（int8 图 2545 节点 op/name 全等、518 个 initializer 名/形/dtype 全等，仅 215/518 个权重**值**不同）。
完整哈希、训练来源、指标快照：`baseline/v1.2_manifest.json`；`--verify v1.2` 通过。

## v1.1.1（2026-11-16；**权重与 v1.1 相同**，仅前端与文档）

`baseline/v1.1.1_manifest.json`：**同一份 8,462,409 B 的 int8**（sha256 `0a90be7c…4cd0d9`）+ **读音前端 B1**（**默认关**，
`PARADEE_ZH_READING_REV=1 PARADEE_B1=1` 启用）→ 表面读音 76.89 % → **95.15 %**（可归属口径；全量 94.59 %）。见 [v111-release](../reference/research/v111-release.md)。
v1.2 沿用这一层前端，**行为不变**。

## v1.1（2026-11-16 13:05；保留）

| 文件 | 作用 | 字节 | sha256 |
|---|---|---|---|
| `checkpoints/baseline_v1.1/text_side.pt` | 文本端（8000 步，`s+mlp`，`en_af_heart,zh_zf_023`） | 50,493,819 | `c464b7…e6de0` |
| `checkpoints/baseline_v1.1/decoder.pt` | 解码器（stage1 20k + GAN 3000） | 83,124,171 | `c0e89f…61c81` |
| `checkpoints/baseline_v1.1/paradee_int8.onnx` | 交付产物 int8 | **8,462,409** | `0a90be…cd0d9` |
| `checkpoints/baseline_v1.1/config.json` | 交付配置（`["af_heart","zf_023"]` + 171 符号词表） | 2,502 | `dc33ab…8840f` |
| `checkpoints/baseline_v1.1/reports/` | G3 的 `report.json` `report.md` `set.json` + `rtf.json`（`rtf` = 1T **34.6×** / 2T **52.5×** / 4T 68.5×） | — | — |

v1.1 G3（600 句，2026-11-16 12:11）：DTW **1.0198**、CER zh **8.67 %** / en **14.17 %** / cs **7.60 %**、
CAM++ ratio 1.0216/1.0226/1.0238（raw vs 教师 zh **0.9493**）、混读英文词召回 **0.8542**（教师 0.7983）、
声调 decisive **1.19 %**、UTMOS zh **3.586** / cs 4.0033 / en 4.3801（教师 zh **3.9522**）。
完整哈希、训练来源、指标快照：`baseline/v1.1_manifest.json`。`--verify v1.1` 已通过（8 个文件哈希一致、onnx 8.46 MB ≤ 9 MB）。

---

## v1.0（冻结于 2026-11-14 14:55，git `3956f42`；**保留**，不再作为对照基准）

## 这是什么

本项目**当前最优**的模型与结果快照。后续所有优化都以它为对照。
文件在 `checkpoints/baseline_v1.0/`（不入库）。本目录只放清单与哈希，入库以便交接。

| 文件 | 作用 | 字节 | sha256 |
|---|---|---|---|
| `checkpoints/baseline_v1.0/text_side.pt` | 文本端（8000 步，`s+mlp`，双音色） | 50,493,179 | `f4433219…28c2a` |
| `checkpoints/baseline_v1.0/decoder.pt` | 解码器（stage1 20k + GAN 3000） | 83,124,171 | `1dd6a779…07a61` |
| `checkpoints/baseline_v1.0/paradee_int8.onnx` | 交付产物 int8 | **8,462,135** | `7a0de59c…9a9e30` |
| `checkpoints/baseline_v1.0/config.json` | 交付配置（`["af_heart","zf_002"]` + 171 符号词表） | 2,502 | `00865f7f…7735f` |
| `checkpoints/baseline_v1.0/reports/` | G1 / G2 / G3 的 `report.json` `report.md` `set.json` + `rtf.json` | — | — |

完整哈希、训练来源、指标快照：`baseline/v1.0_manifest.json`。

## v1.0 的基准指标（历史快照；**权重质量的数字看 §v1.2 / `baseline/v1.2_manifest.json`**）

| 指标 | 值 | 出处 |
|---|---|---|
| 体积 / 参数 | **8.46 MB** / **7.885M**（文本 4.232M + 解码器 3.653M） | 交付验收 |
| 速度（空载） | 1 线程 **33.2×** / 2 线程 **53.2×** | `out/reports/rtf.json`、`verify_artifact.log` |
| 交付验收 | **6/6 PASS**（体积、G4 金句、G4 G2P、金句 CER 4.53%、UTMOS、速度） | `out/accept/` |
| G3 DTW | **1.0748** | `out/eval/g3/report.json` |
| G3 CER（均值口径） | zh 8.83% / cs 10.06% / en 14.38%（教师 8.66 / 12.71 / 14.60） | 同上 |
| G3 UTMOS | zh 3.72 / cs 4.05 / en 4.37（教师 3.94 / 4.19 / 4.52） | 同上 |
| 混读英文词召回 | **0.8067**（教师 0.7667） | 同上 |
| 说话人相似度比值 | 1.018–1.020 | 同上 |
| 声调 | legacy 8.60% / 修正窗口 **1.36%**（decisive） | `out/reports/tone_g3_decisive.json` |
| 文本端 G1 DTW | **0.8315**（论文 0.91） | `out/eval/g1/report.json` |

## 使用规则

1. **只读**。任何训练/导出/量化都不得写入 `checkpoints/baseline_v1.0/`。
2. 新候选必须用**同一评测集、同一评测栈**与 v1.0 对比（G3 默认 600 句）。
   对比工具：`$PY scripts/compare_reports.py --a out/eval/g3 --b out/eval/<new>`。
3. 新候选只有在**预注册规则**全过时才替换基准。规则写在对应实验的脚本文件头。
4. 替换基准 = 新建 `baseline/v1.1_manifest.json` + 复制成 `checkpoints/baseline_v1.1/`，
   并在本文件追加一节。**禁止原地改 v1.0。**
5. **冻结用工具，不手写**：`python3 scripts/freeze_baseline.py --freeze --version vX.Y.Z ...`（拒绝覆盖、`cp -c`、逐文件 sha256）。
   - **"权重不变、只改运行时"的版本**用 `--weights-identical-to <旧版本>`：工具在**拷贝之前**断言 onnx 与 config 的哈希等于旧基准，
     不等就 ABORT。这样"本版没有新权重"是一个会失败的检查，而不是 note 里的一句话。
   - **交付运行时也要登记**：`--include scripts/paradee_zh.py`（可重复）会把运行时代码与测量证据落到
     `checkpoints/baseline_<v>/runtime/` 并哈希进 `runtime[]`，参与 `--verify`。
     **v1.2.1 就是只登记了权重、没登记运行时，于是运行时漂移不可检测**（见 [v122-baseline](../reference/research/v122-baseline.md)）。
6. **冻结之后改运行时的正确做法**：当场新建版本号（本文件追加一节）。若选择不新建，
   就在本文件写清"这一版会红"，并给出原因。**中间态（改了、没记、没人知道）最糟**——
   红色的 `--verify` 会训练人忽略它。
7. `checkpoints/vh_zh_en_sf/`（stage 3）**不是基准**：2026-11-14 12:50 已判决 REJECT
   （DTW 1.1284、UTMOS(en) 3.513）。

## 复核方式

```bash
# 冻结工具自检（14 项，含"权重不一致必须拒绝""改 runtime 一个字节必须红"）
python3 scripts/freeze_baseline.py --selftest

# 逐版本验哈希（现行基准是 v1.2.2）
python3 scripts/freeze_baseline.py --verify v1.2.2      # 应 PASS 10/10
for v in v1.0 v1.1 v1.1.1 v1.2; do python3 scripts/freeze_baseline.py --verify $v; done   # 应全 PASS
python3 scripts/freeze_baseline.py --verify v1.2.1      # 按设计 FAIL（paradee_zh.py 漂移，见 v122-baseline）

# 指标（读取已有报告，不重跑）
$PY scripts/compare_reports.py --a out/eval/g3 --b out/eval/g3      # 自我对照，应全 0
# 交付验收（空载机器；约 2 min）
bash scripts/verify_artifact.sh
```
