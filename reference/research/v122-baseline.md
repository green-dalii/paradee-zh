# v1.2.2 基准：把"运行时的当下字节"登记进基准（2026-12-06）

> **一句话**：v1.2.2 **不是新模型**。权重与 v1.2 / v1.2.1 逐字节相同（同一个 `1edd554d…` int8、同一个 `dc33abe5…` config），
> 它存在的唯一理由是：v1.2.1 冻结之后运行时脚本被两个有意提交改过，而 `baseline/README.md` 禁止原地改写已冻结的 manifest。
> 所以新建版本号，把"今天磁盘上真实的运行时字节"记进去，并顺手补上 v1.2.1 手写 manifest 时留下的缺口。

## 1. 问题：v1.2.1 的 `--verify` 一直 FAIL

2026-12-06 实测：

```
$ python3 scripts/freeze_baseline.py --verify v1.2.1
paradee_zh.py   51,063   f4315fd3d15a   27e3e35bb12d   MISMATCH
VERDICT: FAIL  (2 problem(s), 11 file(s) checked)
  - paradee_zh.py: size 51063 != manifest 49924
  - paradee_zh.py: sha256 f4315fd3… != manifest 27e3e35b…
```

**权重和配置没有漂移**（`paradee_int8.onnx` 与 `config.json` 两项都是 OK）。漂移的只有运行时。
`--verify v1.2` 仍然是 PASS（8/8），所以"模型产物没被改"这件事没受影响；坏的只是 v1.2.1 这份 manifest 的记录。

### 漂移来自两个提交，都是有意的

| 提交 | 日期 | 对 `scripts/paradee_zh.py` 做了什么 | 是否影响交付行为 |
|---|---|---|---|
| `be3dc5e` | 2026-11-25 | **v1.2.1 冻结点**（46,660 B / `770fb0e5…`） | — |
| `2551361` | 2026-11-29 | 加 `__version__` + `_selftest()`，**纯新增** | 否：不进入合成路径 |
| `43033fc` | 2026-12-02 | tolerant 模式的 OOV 修复改成**按上下文判断**（51,063 B / `f4315fd3…`） | **仅 `PARADEE_ZH_TOLERANT=1` 一档**；strict 仍是默认，默认路径不变 |

`2551361` 当时已经用 manifest 的 `corrections` 字段"重钉"过一次（只改记录、不动产物）。
`43033fc` 之后没有重钉，于是 `--verify` 从那天起就是红的。

### 为什么不能就地修 v1.2.1

`baseline/README.md` 与工具本身都写死一条：

> 只读基准。**禁止原地覆盖**这些文件。要改基准就新建版本号。

就地改 manifest 有三个后果：

1. **隐藏漂移**。改完之后 manifest 说"磁盘与记录一致"，但没人知道它曾经不一致过，也看不出是哪次提交造成的。
2. **破坏可比性**。别人手里的 v1.2.1 与改完的 v1.2.1 不是同一份记录。
3. **这条规则本身就是为此存在**：防止"一次 `cp` 悄悄换掉基准"。

⇒ **新建 v1.2.2**，`supersedes: v1.2.1`，并把"权重就是 v1.2 那一份"写成机器可校验的字段。

## 2. 工具扩展：让"权重不变"可以被断言，而不是被声称

v1.2.1 当时只能**手写** manifest（manifest 里 `tool` 字段留了 `hand-written for v1.2.1` 的证词），因为 `freeze_baseline.py`
只会冻"新候选"：它要求 `--text-ckpt/--decoder/--onnx/--config`，并把它们当成一套新东西搬进快照。
它没有语言去表达"我要登记的是运行时，权重请对着已有基准验一遍"。

本次给工具加了两个能力（`scripts/freeze_baseline.py`，schema 2 → **3**；旧 manifest 仍可读、仍可 `--verify`）：

| 新参数 | 做什么 | 为什么这样做 |
|---|---|---|
| `--weights-identical-to VERSION` | **在任何拷贝之前**断言候选 onnx 与 config 的 sha256/字节数等于 `baseline/<VERSION>_manifest.json`，不等就 ABORT 并列出两边哈希 | 让"本版无新权重"成为一个**会失败**的检查，而不是 note 里的一句话。崩在拷贝之前，就不会留下半冻结的快照 |
| `--include PATH` | 把交付运行时的字节（代码 + 测量证据）落到 `checkpoints/baseline_<v>/runtime/`，哈希进 `runtime[]`，参与 `--verify` | v1.2.1 的教训是"登记了权重、没登记运行时"⇒ 下次运行时漂移**无法被检测**。这正是本文 §1 的来源 |

`--verify` 同时做两件反向检查：`runtime[]` 逐个重算哈希；`weights_identical_to` 的 `onnx_sha256`/`config_sha256`
必须与 `files[]` 自洽（防止 manifest 自相矛盾）。

**自检 8 → 14 项全绿**（`python3 scripts/freeze_baseline.py --selftest`），新增 6 项：

| 用例 | 断言 |
|---|---|
| S9 | 带 `--weights-identical-to` + `--include` 能冻结成功 |
| S9b | `weights_identical_to` 三字段、`runtime[]` 条目/副本/路径 7/7 |
| S10 | `--verify` 通过（runtime 也被哈希） |
| S11 | 改 `runtime/` 里一个字节 ⇒ `--verify` **必须红** |
| S12 | onnx 与被声称的基准不同 ⇒ 冻结**必须拒绝**（exit≠0） |
| S12b | 拒绝之后**不得**留下 manifest / staging / 目录 |

## 3. v1.2.2 冻结了什么

`--weights-identical-to v1.2` 预检输出（这是"本版没有新权重"的证明）：

```
权重文件               字节数        sha256[:12]   v1.2          结果
paradee_int8.onnx  8,462,409  1edd554dd60a  1edd554dd60a  OK
config.json        2,502      dc33abe55ee6  dc33abe55ee6  OK
```

`--verify v1.2.2`：**PASS，10 个文件哈希一致**。

| 文件 | 字节 | sha256[:12] | 说明 |
|---|---|---|---|
| `text_side.pt` | 50,493,819 | `cc732522b06c` | 与 v1.2 同一份（2000 步，`--f0-onset-weight 2`） |
| `decoder.pt` | 83,124,171 | `c0e89f730f69` | 与 v1.2 / v1.1 同一份（stage1 20k + GAN 3000） |
| **`paradee_int8.onnx`** | **8,462,409** | **`1edd554dd60a`** | **交付产物，与 v1.2 / v1.2.1 逐字节相同** |
| `config.json` | 2,502 | `dc33abe55ee6` | 与 v1.1 逐字节相同 |
| `reports/g3.report.{json,md}` | 5,705 / 2,014 | `cfef3b1f3615` / `5d8babcaa017` | 与 v1.2 冻结的 G3 报告**逐字节相同**（权重相同 ⇒ 快照相同） |
| `reports/g3.set.json` | 389 | `f9d3b38f4afd` | 同上 |
| `reports/rtf.json` | 1,310 | `38eeaa4e74bf` | **本次重测**：1T **37.4×** / 2T **53.3×** / 4T 75.6×（空载） |
| `runtime/paradee_zh.py` | **51,063** | **`f4315fd3d15a`** | **本次要登记的主角**（12-02 的当前字节） |
| `runtime/input_battery.py` | 10,155 | `291380e9d624` | 前端容错门 |

`weights_identical_to`: `v1.2`（`onnx_sha256 = 1edd554d…2013c9a3`、`config_sha256 = dc33abe5…3b88840f`）。
`supersedes`: `v1.2.1`。`tool.schema`: 3。

## 4. 运行时证据：全部重测，不接受 11-25 的旧读数

v1.2.2 登记的是 12-02 的运行时，所以它的证据**不能**引用 11-25 那批（`out/reports/input_battery.json` 就是 11-25 的，
早于 tolerant 改动）。本次在**当前运行时 + 交付产物**上重跑了四件事：

| 项 | 结果 | 命令 |
|---|---|---|
| 交付验收 | **6/6 PASS**：8.46 MB ≤ 9 MB / 金句 **34 句 PASS** / G4 G2P **zh 113 + en 110 + cs 109 identical, OOV 0** / 金句合成 / 金句中文 CER **6.32 %** / RTF 门 | `bash scripts/verify_artifact.sh` |
| RTF（空载） | 1T **37.4×**（en 37.5 / zh 38.7 / cs 37.4）、2T **53.3×**、4T **75.6×**；G2P 2.7 ms/句 | `$PY scripts/rtf_bench.py --threads 1,2,4 --reps 5 --json out/reports/rtf_v122.json` |
| 前端容错 | **31/31 输入 0 失败**；**24,000 句语料 0 句被改写** | `$PY scripts/input_battery.py --corpus --out out/reports/input_battery_v122.json` |
| G4 端侧 G2P | `pass_ = true`，n=100 | `$PY scripts/verify_artifact.sh` 第 3 项 |

**两条旧读数与本次的关系**（不能混用）：
- 11-25 的 `out/reports/rtf.json` 是 **v1.0 时期**的空载测量（`onnx: models/paradee_zh_en/…`，1T 35.7×），
  v1.2 基准冻的是另一个会话的 35.3×/53.2×。本次 v1.2.2 用的是**本机当下空载**的 37.4×/53.3×，
  并写进 `reports/rtf.json` —— manifest 与产物同源。
- 11-25 的 `input_battery.json` 判定相同（31/31、24,000/0），但**不得**当作 12-02 运行时的证据；
  `rows` 逐条相同，说明 tolerant 的上下文修复没有改变这 31 条输入与 24k 语料的判定（这是一条有用的附加结论：
  修复只影响"符号在上下文里本来能读"的情形，而 24k 语料里没有这种情形）。

## 5. 这次冻结**没有**改变什么（防止过度解读）

- **交付产物零改动**：`models/paradee_zh_en_v1.2.1/` 一个字节没动；v1.2.2 指向的是同一份 onnx/config。
- **没有新模型候选**：没有训练、没有导出、没有量化。G3 快照与 v1.2 逐字节相同，因为权重逐字节相同。
- **v1.2.1 manifest 原样保留**：它仍然是 FAIL（`paradee_zh.py` 对不上），这是**如实记录**，不是待修的 bug。
  它的 `corrections` 字段记录着 12-01 那次重钉；12-02 之后没有再重钉，因此它的漂移是历史事实。
  ⇒ 今后 `--verify` 的现行基准看 **v1.2.2**；`--verify v1.2.1` 红是**预期**的。
- **v1.0 / v1.1 / v1.1.1 / v1.2 全部不受影响**：本次逐个跑过 `--verify`，v1.0/v1.1/v1.1.1/v1.2 全 PASS。

## 6. 复现

```bash
cd <repo-root>
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python

# 0) 冻结工具自身的 14 项自检
python3 scripts/freeze_baseline.py --selftest

# 1) 现行基准验哈希（应 PASS 10/10）
python3 scripts/freeze_baseline.py --verify v1.2.2

# 2) 旧基准逐版本验（v1.0/v1.1/v1.1.1/v1.2 应 PASS；v1.2.1 按设计 FAIL）
for v in v1.0 v1.1 v1.1.1 v1.2 v1.2.1; do python3 scripts/freeze_baseline.py --verify $v; done

# 3) 重跑 v1.2.2 的运行时证据（四件事，见 §4）
bash scripts/verify_artifact.sh
$PY scripts/rtf_bench.py --threads 1,2,4 --reps 5 --json out/reports/rtf_v122.json
$PY scripts/input_battery.py --corpus --out out/reports/input_battery_v122.json
```

重新冻结的完整命令（若将来需要：先删 `checkpoints/baseline_v1.2.2/` 与 `baseline/v1.2.2_manifest.json`，
因为工具按设计拒绝覆盖）：

```bash
python3 scripts/freeze_baseline.py --freeze --version v1.2.2 \
  --weights-identical-to v1.2 \
  --include scripts/paradee_zh.py --include scripts/input_battery.py \
  --text-ckpt checkpoints/baseline_v1.2/text_side.pt \
  --decoder   checkpoints/baseline_v1.2/decoder.pt \
  --onnx      models/paradee_zh_en_v1.2.1/paradee_int8.onnx \
  --config    models/paradee_zh_en_v1.2.1/config.json \
  --reports-dir <含 g3.report.json 与 rtf.json 的证据目录> \
  --supersedes v1.2.1
```

## 7. 教训（写给下一次）

1. **"权重不变"必须是一个会失败的断言**，不能是 note 里的一句话。`--weights-identical-to` 就是为了它。
2. **交付运行时也是交付物**。只登记权重、不登记运行时 ⇒ 运行时漂移不可检测。v1.2.1 手写 manifest 时漏了 `paradee_zh.py` 的
   持续跟踪（只钉了一次），代价是一个一直红的 `--verify`。
3. **冻结之后任何对运行时的改动，要么当场新建基准，要么明确"这个基准就是会红"**。中间态（改了、没记、没人知道）最糟：
   红色的 `--verify` 会训练人忽略它，那基地就烂了。
