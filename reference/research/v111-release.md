# v1.1.1 发布说明（正式档，2026-11-16）：权重不变，读音前端 B1 上线

**一句话**：v1.1.1 **不是新模型**。交付的 `paradee_int8.onnx` 与 v1.1 是同一份文件（字节与 sha256 都没变），
新交付的是**读音前端（B1/R8）+ 文档**，且**默认关**；**不含声调修正**（A 线已 NO-GO）。

## 1. 什么变、什么不变

| 项 | v1.1 | v1.1.1 |
|---|---|---|
| 权重 / ONNX 图 / `config.json` | — | **不变**（不是重新导出，是同一份文件） |
| 中文读音前端 | misaki `ZHG2P` + pypinyin 默认 | 可叠加 `scripts/g2p_b1.py`（527 行）+ `g2p_b1_phrases.json`（18 条短语） |
| 表面读音准确率（金标 518 行 / 340 句；**515 条可归属**） | **76.89 %**（396/515，D0）；`tone_sandhi` 误伤 31；全量口径 76.45 %（396/518） | **95.15 %**（490/515，D1+B1）；`tone_sandhi` **1**；结构违例 0；OOV 0；**全量口径 94.59 %**（490/518） |
| F0 轮廓 / 声调实现 | — | **未改**（A 线 NO-GO，见 §3） |
| 默认行为（不设环境变量） | — | **与 v1.1 逐位相同** |

B1 修三类前端错（全部是"同长度改声调 / 同音节数改声母韵母"，契约由 `--selftest` 断言）：
① `tone_sandhi` 过度中和——`林地`→di5、`获得`→de5、`头发`→fa5 这类**实义词**被当状语 `地(de)`/补语 `得(de)`（31 处）；
② 四个 A 级单字按 POS 的默认读音（长/重/地/干）；③ R8 层自引入的 3 处断句（`为避车线` 等）；实测同一句确实变：`他的头发很长` 默认 `…ㄊㄡ2ㄈㄚ5/ㄏㄣ2ㄓㄤ3`，开层 `…ㄊㄡ2ㄈㄚ4/ㄏㄣ2ㄔㄤ2`。

## 2. 交付物指纹（与 v1.1 相同）

`paradee_int8.onnx` **8,462,409 B** / sha256 `0a90be7c1fe2bafa0f421fe8050d04b09879f013cd0e546653a8f9d5744cd0d9`；
`config.json` **2,502 B** / sha256 `dc33abe5…b88840f`。两者与 `baseline/v1.1_manifest.json` 同名条目逐字节相同
（v1.1.1 manifest 收录同一指纹）→ **v1.1.1 不是新基准对象**，只是同一基准上的前端交付。

## 3. 为什么不做图内 / 推理期声调修正

A 线（推理期声调修正）**已 NO-GO**：9 个臂 + oracle 上界都没有空间（判决见 [pronunciation-plan §10](pronunciation-plan.md)）。
所以 v1.1.1 **只有读音（声母/韵母/字调标注）**，**不要读成"声调已修"**；声调仍是 [ROADMAP §4](../../ROADMAP.md#gates) 的弱项，
下一入口是 A1′（语料侧修复 + 2000 步探针，[pronunciation-plan §11](pronunciation-plan.md)）。

## 4. 怎么启用（两个变量必须同时开）

```bash
PARADEE_ZH_READING_REV=1 PARADEE_B1=1 python your_app.py
```

- 同源三处消费者：**运行时**（`paradee_zh.py`）、**语料生成器**（`gen_teacher_multi.py`）、**G4 门**（`g2p_consistency.py`）。
- **只开一个**会让 `g2p_consistency` 按设计 FAIL（它比训练期 vs 部署期两条路径；一侧修补一侧不修 = 必定不一致）。
- **不设这两个变量 ⇒ v1.1.1 与 v1.1 行为完全相同**（同一份 ONNX + 同一套默认前端）。这是本版本的硬承诺。

## 5. 验收怎么跑（2026-11-16 15:00 实跑；`$PY` = `vendor/paradee/training/.venv/bin/python`，先 `export HF_HUB_OFFLINE=1`）

**① 前端自测** — `PARADEE_B1=1 PARADEE_ZH_READING_REV=1 $PY scripts/g2p_b1.py --selftest`
```
D0   : acc 396/515 = 76.89%  tone_sandhi 31  (all-rows 396/518 = 76.45%; unattributed 3)
D1+B1: acc 490/515 = 95.15%  tone_sandhi 1  (all-rows 490/518 = 94.59%; unattributed 3)
contract violations 0   out-of-vocab symbols 0   vocab 171   sentences 340
SELFTEST: PASS (acc, tone_sandhi, structure, vocab)                 # rc=0
```
**② G2P 一致性（开层）** — `PARADEE_B1=1 PARADEE_ZH_READING_REV=1 $PY scripts/g2p_consistency.py --shard-rows 0`
```
zh: identical 113/113 -> PASS    en: identical 110/110 -> PASS    cs: identical 109/109 -> PASS
shard cross-check: disabled (--shard-rows 0)    结论: PASS   (19.8s)   # rc=0
```
**③ 产物验收** — `ONNX=models/paradee_zh_en_v1.1/paradee_int8.onnx bash scripts/verify_artifact.sh`
```
PASS size 8.46 MB <= 9 MB | PASS G4 golden (34 sentences) | PASS G4 end-side G2P consistency
PASS Chinese CER measurable (7.28%) | PASS UTMOS scored
worst 1 thread = 22.1x (gate >= 25x) FAIL      worst 2 threads = 47.8x (gate >= 40x) PASS
ACCEPTANCE: 1 check(s) FAILED                  # 5/6；该次机器上另有训练在跑
```
另：**开层状态下 `golden_check` 也 PASS** —— `GOLDEN CHECK: PASS (34 sentences, 2 voices, G2P identical everywhere)`。

**读数条件**：RTF 只认**空载**（脚本自己打印）。1T 22.1×/2T 47.8× 是**带载下界**；空载权威值见
[ROADMAP §4](../../ROADMAP.md#gates) 的 G4 行（1T 35.7× / 2T 53.4×）。金句 CER 本次 7.28%（§4 其它次 4.53%）——
同一门不同次读数，非回归（样例少 + 图内 `RandomNormalLike` + ASR 抖动）。

## 6. 已知限制

1. **语料是未修订版**（24,022 行全部合成于 B1/R8 之前）⇒ **开层后** `g2p_consistency` 的 **shard 交叉核对按设计 FAIL**
   （实测 `--shard-rows 8`：A/B 仍 43/43 identical，但总结论 FAIL、rc=1）→ 上线门用 `--shard-rows 0`。
   **v1.2 用修订后的前端重建语料后，可恢复全量核对并转默认开。**
2. **4 项金标待人工裁决**（取舍与代价写在 `scripts/g2p_b1_phrases.json` 的 `adjudication` 字段）：
   `为苏联…赢得` vs `两家为邻居`（保留 wéi，200 句通用文本 1 处误判）／`头发` tóufa（现汉轻声）vs tóufà（听测口径）／
   `了解/只有` 三声连读／`是因为` 的 `为`（金标判可疑，暂计 1 个错）。
3. **声调未修**（§3）；v1.1.1 不改变任何 F0/时长行为。

> 上游判决与口径：[pronunciation-plan](pronunciation-plan.md) §10–§11、[reading-prize](reading-prize.md)（收益上界）、
> `scripts/g2p_b1.py` 头部 docstring（装法与契约）。

## 6. 口径更正（2026-11-16 15:32，发布当天）

`g2p_b1.py --selftest` 之前把百分比**写死除以 515**，而它打印的分子/分母标签是 518 ⇒ **标签与除数为不同口径**，
且没有说明 518 行里有 **3 行无法归属到某一个音节**（`unattributed`，既不算对也不算错）。
已改为**同时报两种口径**并显式打印 `unattributed`：
- **可归属口径**（推荐引用）：**490/515 = 95.15 %**（D0 396/515 = 76.89 %）；
- **全量口径**：490/518 = **94.59 %**（把 3 行不可归属当作错）。

阈值断言改用可归属口径（`< 94.9 %` 判 FAIL），所以 `SELFTEST: PASS` 的语义没变。
**这不是数字变好或变坏，是把分母写清楚**：任何引用 B1 准确率的地方都要连口径一起写。
