# v1.1 计划：把主音色换成 zf_023（用户 2026-11-15 22:05 批准）

> **决策**：无论 E-V2 结果如何，都要在凌晨无人干扰时段**用同一套流程复训一遍 zf_023 作为对照组**，
> 出同类型的 A/B 音频交用户人耳核验；**人耳通过 → 按 A 路线把 zf_023 设为 v1.1 交付，v1.0 原样保留（不覆盖、不冻结新基准直到验收）**；
> 达不到交付标准 → 再试 B（加宽 head/trunk）。
> 本文件是**执行手册**：下一步会话照着做即可，不需要重新设计。

---

## 0. 为什么值得做（证据链，一句话一条）

| 证据 | 数字 |
|---|---|
| 用户**人耳**听教师渲染 | **zf_023 在中文的自然度/清晰度好于 zf_002** |
| 仪器**分不出**这两个音色 | 两套料 UTMOS 均值 3.841 vs 3.835（**+0.006**）；教师自身 CER 2.29 % vs 2.26 %（噪声级） |
| 我们的学生**能忠实复现** teacher 音色 | 学生 row1 vs 教师 zf_002 **CAM++ 0.9740** |
| 但**事后插一行**学不会新音色 | 只训 style 行 1,500 步：row2 vs 教师 zf_023 只有 **0.7541**；row1 vs row2 仍 **0.9243**（≈同一个人） |
| 所以 | 换音色必须**全网络联合重训**（v1.0 的 0.974 就是这么来的），成本≈10.6 h |

## 1. 步骤 0（20 min，判决性实验 E-V2）：冻结网络到底能不能表达 zf_023？

目的：区分「网络有能力、只是学得慢」与「冻结网络表达不了」。

```bash
# 只训 style 行，但用大学习率（16 维参数，1e-2 是安全的；其余权重仍冻结）
PY=vendor/paradee/training/.venv/bin/python
$PY scripts/train_vhead.py --head v2 --dim 160 --blocks 4 --fine-stft \
  --harm-weight 2 --mod-weight 5 --voices en_af_heart,zh_zf_002,zh_zf_023 --gan --mel-weight 3 --bs 8 \
  --init-from checkpoints/vh_zh_en_v3stub/last.pt --train-style-row 2 \
  --steps 500 --lr 1e-2 --lr-restart 1e-2 --lr-kick 0 --lr-hold 400 --lr-decay 100 \
  --shards 999 --data-glob 'data/teacher/*/shard_*.pt' --eval-every 1000000 --eval-rows 4 \
  --device mps --tag _style_zf023_hi
# 然后测 CAM++：row2 vs 教师 zf_023（模板见 .tmp/bench/voice3/row_ab.py 的 emb()）
```

- **判据**：CAM++ 相似度从 **0.754** 升到 **≥0.90** → 网络有能力，可用"长一点的行优化"（≈4 h）；
  **卡在 ≤0.80** → 冻结网络表达不了新音色 → **必须全网络重训**（即步骤 1–5）。
- ⚠️ 无论 E-V2 结果如何，**步骤 1–5 照做**（用户明确要求出对照组）。

## 2. 步骤 1（≈1.8 h，CPU 4 进程）：把 zf_023 变回"主音色"并重建 zh/cs 语料

**先恢复 2 音色配置、且 row1 = zf_023**（3 音色只是实验态）：

```bash
$PY scripts/make_configs.py --zh-voice zf_023          # voices = [af_heart, zf_023]
$PY scripts/voices.py                                   # 必须打印 --voices en_af_heart,zh_zf_023
bash scripts/run_m2_voice.sh zf_023                     # 重做 zh(12k) + cs(4k)，en 桶沿用现有 corpus
$PY scripts/merge_teacher_shards.py --raw data/teacher_raw --out data/teacher
$PY scripts/corpus_gate.py --glob 'data/teacher/*/shard_*.pt' --expect 'zh=12000,en=8000,cs=4000'
```

- **不要删** `data/teacher/zh_zf_002`、`cs_zf_002`、`zh_zf_023`(2.5k 那批)：v1.0 的复现证据与回滚都要用。
- `--data-glob` 里会同时看到 zf_002/zf_023 两类目录 → **训练时用 `--voices en_af_heart,zh_zf_023` + `--ignore-unlisted-corpora`**
  （否则 loader 会对未列出的目录硬失败；这是设计：宁可吵也不要静默训错行）。
- 检查：`corpus_gate` 的 voice 归属必须是 **row 1**（zf_023 现在就是 row1）。

## 3. 步骤 2（≈3.5 h，GPU）：文本端 8k 步

```bash
$PY scripts/train_text.py s+mlp --steps 10000 --bs 32 \
  --voices en_af_heart,zh_zf_023 --ignore-unlisted-corpora \
  --data-glob 'data/teacher/*/shard_*.pt' \
  --init-hot hf/paradee13/text_side.pt \
  --probe-voices --assert-style-grads --tag _zh_en_zf023
```
（与 v1.0 的 M3 完全同配方，只换语料与音色；`--init-hot` 是 v1.3 教师文本端，AGENTS #6 要求。）

## 4. 步骤 3（≈4.5 h，GPU）：解码器 stage1 20k + stage2 GAN 3k

```bash
bash scripts/run_m4_vhead.sh     # 若脚本写死 tag，改 TAG=_zh_en_zf023；20k 谱损失
STEPS=3000 TAG=_zh_en_zf023 bash scripts/run_m4_stage2.sh
```
- 同样**不要**覆盖 `checkpoints/vh_zh_en_gan`（v1.0 交付解码器）。

## 5. 步骤 4（≈1.5 h）：门 + 对照 + A/B

| 项 | 命令/判据 |
|---|---|
| **CAM++ 音色保真**（新增关键门） | 学生 row1 vs 教师 zf_023 **≥0.90**（v1.0 对 zf_002 是 0.974 → 这是"是否真的换成功了"的唯一硬指标） |
| G-B 不劣 | 同一 100 句/桶、同夜成对：**CER ≤+0.3 pp（且配对显著）**、**UTMOS ≥−0.05** —— 锚点 v1.0：zh 3.6903 / en 4.3701 / cs 4.0502；CER 8.92/15.07(artifact)/10.27 |
| 机制读数 | `harm_metric \|gap\|`（v1.0 = 0.116）、`flat_metric`（0.311）—— 记录，不作门 |
| G3 600 句 | `DEC=... TEXT=... SET=out/eval/g3_v11 N=200 bash scripts/run_g3_eval.sh` |
| 导出 + 交付门 | `DEC=... TEXT=... OUT=models/cand_v11 bash scripts/run_m6_export.sh`（**体积 ≤9 MB、G4 32 句、RTF 1T≥30×/2T≥48×**）；`CFG=` 指向新 config |
| **A/B 音频** | 与 P4 同一套：`out/listen/v11_ab/`，**同一批 held-out 句**，候选 vs v1.0 交替；**必须同噪声条件**（P4 之后可做到逐字节可复现） |

## 6. 步骤 5：判决与交付

- **人耳 PASS**（决策 10 的协议：20 对、盲测、≥14/20）+ 所有门 PASS →
  `models/paradee_zh_en_v1.1/`（**新目录，不覆盖 v1.0**）+ `baseline/v1.1_manifest.json`（`freeze_baseline.py --freeze`）+ README/ROADMAP 更新 + CHANGELOG 记 **1.1.0**。
- **人耳 FAIL 或之门 FAIL** → 不发布；把证据写进 `voice-expansion.md` §8，然后转 **B（加宽 head/trunk）**。
- 任何情况下 **v1.0 的 ONNX / baseline / checkpoints 不动**。

## 7. 风险与停止规则（预注册）

1. **UTMOS 可能完全不动**（你听到的差别我们的门禁测不出）→ 判决必须以**人耳 + CAM++** 为主，UTMOS 只作守卫。
2. cs 桶在 3 音色实验里出现过 **+0.79 pp（不显著、11 好转/21 变差）** 的弱负信号 → 这次要**盯 cs**；若 cs 显著劣化 → 判 FAIL。
3. 语料重建后 en 桶不变，但 zh:cs 分布会变化 → 若 en 掉 >0.05 UTMOS 判 FAIL（对照 v1.0）。
4. **时间盒**：整套 ≈10.6 h。若中途某阶段 stall >2× 预估，停下来查（不要盲等）。
5. 每阶段结束必须 commit（docs-first）：ROADMAP 状态 + CHANGELOG 一条 + 证据进 `reference/research/`。

## 8. 交接清单（compact 后第一件事）

- [ ] `bash .tmp/bench/rel/e2_run.sh` 的结果先收（详见 `reference/research/beyond-plateau-levers.md §6f` 之后的追加；判决文件 `.tmp/bench/rel/e2_verdict.txt`）
- [ ] 跑 **E-V2**（步骤 0）
- [ ] 按步骤 1→5 执行；每步写文档并 commit
- [ ] **`data/config_zh.json` 现在是 3 音色临时态**（zf_002 为 row1）→ 步骤 1 会用 `--zh-voice zf_023` 覆盖它；在此之前任何交付门都要 `CFG=models/paradee_zh_en/config.json`
