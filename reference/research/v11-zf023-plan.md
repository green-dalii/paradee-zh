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
- **语料侧会自动继承文本规范化**（生成器与部署共用 `paradee_zh.normalize_text`）：zh 12000 句里 **105 句（0.88%）**
  的读法被修正（`268,000` / `¥` / ISO 日期），cs **0 句**。en 桶不重做，所以英文侧零影响。
- 一条命令代替本节 + §3 + §4：`ALLOW_CONFIG_SWITCH=1 bash scripts/run_v11_chain.sh`（守卫 + 阶段日志 + step 断言）。

## 2b. 与 E2/E-V2 并行的 M2（用户 2026-11-15 23:00 建议；23:13 起跑，实测）

**结论：能并行，且值得。** 唯一真正的冲突不是算力，是那一个共享配置文件。

- **算力**：M2 是 CPU（每进程 ~1.2–1.5 core，5 进程共 ~6.9 core），E2/E-V2 是 MPS。
  实测 E2 步时 **3.64 → 3.69 s/步（+1.4 %）**、free+inactive 内存 **5.5 → 6.2 GB**、swap 无新增长。
- **配置冲突（关键）**：生成器要求 `data/config_zh.json` 的 `voices[1] == zf_023`，而 E2/E-V2 需要
  **3 音色实验态**（stub checkpoint 是 3 行）。解法：合成时显式
  `--store-config data/config_v11.json`（= 23:02 由 `make_configs --zh-voice zf_023` 产出的**字节副本**，
  row1 = zf_023），**实验态配置全程不动**。chain 切完配置会 `cmp` 两者，保证 shard 内嵌配置 == 训练配置。
- **分片规划（决定墙钟）**：实测 **≈0.4–0.5 行/秒/进程**，所以时间是"最长的一片"定的。
  3 片（zh 6000×2 + cs 4000）尾巴 **3.3 h**；改 **5 片（zh 4000×3 + cs 2000×2）** 后总吞吐实测
  **2.03 行/秒** → 16,000 行 **≈2.2 h**（23:13 → ~01:25）。脚本 `.tmp/bench/v2/synth_zf023.sh`（`PLAN=` 可改分片）。
- **交接**：`WAIT_FOR_SYNTH=1 SKIP_SYNTH=1 bash scripts/run_v11_chain.sh` —— chain 先等所有生成器退出
  （绝不归并半成品），完整性由 G0b 的 12000/4000 行判据兜底。
- **无人值守编排**：`.tmp/bench/v2/night_chain.sh` = 等 E2 退出 → E-V2 → chain；早上先看
  `.tmp/logs/v2_night.log` 与 `.tmp/logs/v11_status.txt`。

| 时刻（预计） | 事件 |
|---|---|
| 23:19 | E2 训练完（1500 步），eval 中 → 判决 ~23:40 |
| 23:40 → ~00:25 | E-V2（MPS，与 M2 并行） |
| ~01:25 | M2 完成 → 归并 → G0b → 文本端 8000 步（≈5.3 h）|
| ~06:50 | 解码器 stage1 20k（≈1.8 h）|
| ~08:40 | stage2 GAN 3k（≈2.6 h）|
| ~11:20 | G3 评测（200 句/桶，≈1 h）→ 12:20 出首版对照数据 |

## 3. 步骤 2（≈5.3 h，GPU）：文本端 **8000 步**（与 v1.0 逐字同配方）

```bash
$PY scripts/train_text.py s+mlp --steps 8000 --bs 32 \
  --data-glob 'data/teacher/*/shard_*.pt' --ignore-unlisted-corpora \
  --voices en_af_heart,zh_zf_023 \
  --init-hot hf/paradee13/text_side.pt --probe-voices --assert-style-grads \
  --eval-rows 12 --tag _zh_en_zf023
```
- **这就是 v1.0 的 M3**（`scripts/run_m2_m3_chain.sh:59` 逐字：`--steps 8000 --bs 32 --eval-rows 12`），只换语料与音色；
  `--init-hot` 是 v1.3 教师文本端（AGENTS #6）。
- ⏱️ **实测吞吐 2.39 s/步 → 8000 步 ≈5.3 h**（早前写 10000 步 / 3.5 h 都不对：v1.0 的 checkpoint step 就是 8000）。

## 4. 步骤 3（≈4.4 h，GPU）：解码器 stage1 20k + stage2 GAN 3k

⚠️ **不要用 `scripts/run_m4_vhead.sh`**：它把 `--tag _zh_en` / `--init-from checkpoints/vh_zh_en/last.pt` 写死，
会**覆盖 v1.0 交付的解码器 checkpoint**。直接用同配方（= `run_m4_vhead.sh:53` 逐字）另开 tag：

```bash
VOICES=en_af_heart,zh_zf_023
$PY scripts/train_vhead.py --head v2 --dim 160 --blocks 4 --fine-stft \
  --harm-weight 2 --mod-weight 5 --voices "$VOICES" --ignore-unlisted-corpora \
  --init-hot hf/paradee13/decoder.pt --steps 20000 --bs 16 --shards 999 \
  --data-glob 'data/teacher/*/shard_*.pt' --eval-every 2500 --eval-rows 8 \
  --assert-style-grads --device mps --tag _zh_en_zf023
# stage 2（这个脚本支持 SRC/TAG，且只会删 checkpoints/vh$TAG）
SRC=checkpoints/vh_zh_en_zf023/last.pt STEPS=3000 TAG=_zh_en_zf023_gan bash scripts/run_m4_stage2.sh
```
- 实测 0.33 s/步（stage1）与 3.10 s/步（stage2）→ **1.83 h + 2.58 h**。
- 同样**不要**覆盖 `checkpoints/vh_zh_en*`（v1.0 交付解码器）。

## 5. 步骤 4（≈1.5 h）：门 + 对照 + A/B

| 项 | 命令/判据 |
|---|---|
| **CAM++ 音色保真**（新增关键门） | 学生 row1 vs 教师 zf_023 **≥0.90**（v1.0 对 zf_002 是 0.974 → 这是"是否真的换成功了"的唯一硬指标） |
| G-B 不劣 | 同一 100 句/桶、同夜成对：**CER ≤+0.3 pp（且配对显著）**、**UTMOS ≥−0.05** —— 锚点 v1.0：zh 3.6903 / en 4.3701 / cs 4.0502；CER 8.92/15.07(artifact)/10.27 |
| 机制读数 | `harm_metric \|gap\|`（v1.0 = 0.116）、`flat_metric`（0.311）—— 记录，不作门 |
| G3 600 句 | `DEC=... TEXT=... SET=out/eval/g3_v11 N=200 bash scripts/run_g3_eval.sh` |
| 导出 + 交付门 | `DEC=... TEXT=... OUT=models/cand_v11 bash scripts/run_m6_export.sh`（**体积 ≤9 MB、G4 34 句、RTF 1T≥30×/2T≥48×**）；`CFG=` 指向新 config |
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
4. **时间盒**：整套 ≈**11.5 h**（语料 1.8 + 文本 5.3 + stage1 1.8 + stage2 2.6，全部用实测吞吐）。
   若中途某阶段 stall >2× 预估，停下来查（不要盲等）。
5. 每阶段结束必须 commit（docs-first）：ROADMAP 状态 + CHANGELOG 一条 + 证据进 `reference/research/`。
6. 夜里无人看管：`scripts/run_v11_chain.sh` 自带 `caffeinate`、逐阶段 exit code 与 **checkpoint step 断言**，
   `v11_status.txt` 末行 `done ...` 或 `exit=1 ... stage=<阶段>`——早上第一眼看这个文件。

## 8. 交接清单（compact 后第一件事）

- [x] `bash .tmp/bench/rel/e2_run.sh` 的结果先收（判决文件 `.tmp/bench/rel/e2_verdict.txt`）—— 跑中，`rel` 臂 step 650/1500 @22:25
- [x] 准备 `scripts/run_v11_chain.sh`（守卫 + 阶段断言 + caffeinate；22:37 用"E2 在跑"实测过拒绝分支）
- [x] M2 合成已**提前并行启动**（23:13，5 片，ETA ~01:25）——见 §2b
- [ ] 跑 **E-V2**（步骤 0，E2 结束后；它必须用 3 音色配置，所以**必须在配置切换之前**）——已交给 `night_chain.sh` 自动执行
- [ ] `ALLOW_CONFIG_SWITCH=1 bash scripts/run_v11_chain.sh`（≈11.5 h）
- [ ] 早上：导出 `models/cand_v11` → A/B 音频（v1.0 int8 vs v1.1 int8，同句同噪声）→ 门 → 人耳
- [ ] **`data/config_zh.json` 现在是 3 音色临时态**（zf_002 为 row1）→ chain 的 stage 0 会用 `--zh-voice zf_023` 覆盖它；
      在此之前任何交付门都要 `CFG=models/paradee_zh_en/config.json`

<a id="inherit"></a>
## 9. 与 v1.0 的关系：同一套流程 + 哪些已验证优化会被继承（2026-11-15 22:36 用户三问的答案）

### 9.1 是不是按 v1.0 基线方法流程训？——是，逐字同配方，只换音色（+对应语料）

| 阶段 | v1.0 实际用的（权威即脚本） | v1.1 用同样的 | 实测耗时 |
|---|---|---|---|
| M2 语料 | zh 12000（zf_002）+ cs 4000 + en 8000，4 进程 × 2 线程 | zh/cs **换 zf_023 重做**，**en 桶沿用**（音色无关） | 1.8 h |
| M3 文本端 | `--steps 8000 --bs 32 --eval-rows 12`，热启动 v1.3 文本端 | 同（`run_m2_m3_chain.sh:59`） | **5.3 h**（2.39 s/步） |
| M4 stage1 | `--head v2 --dim 160 --blocks 4 --fine-stft --harm-weight 2 --mod-weight 5 --steps 20000 --bs 16` | 同（`run_m4_vhead.sh:53`） | 1.8 h（0.33 s/步） |
| M4 stage2 | `--gan --mel-weight 3 --bs 8 --steps 3000` | 同（`run_m4_stage2.sh:35`） | 2.6 h（3.10 s/步） |
| 门 | 体积/G4/G3/CAM++/G-B/RTF | 同 + **CAM++ ≥0.90 新硬门** | ≈1 h |

**唯一差异** = 中文教师音色及其语料。**不叠加任何未验证的加成**（含 P-R0 的峰值 lr 尾巴），否则就
不再是"只换音色"的对照，A/B 也判不出因果。

### 9.2 能保留哪些已验证优化？——分三类

**A. 自动继承（运行时，与权重无关，零重训零体积零 RTF）**

| 优化 | 效果 | 为什么自动继承 |
|---|---|---|
| `normalize_text()` 两轮（货币/千分位/ISO 日期/符号/电话·工单号/区间/时刻/负号） | `-5℃` 原为**硬 OOVError** | 部署代码，v1.1 用同一份 |
| `SENT_END` ASCII 小数点修复 | 数字句 CER **25.47 % → 3.44 %** | 运行时切句，不看权重 |
| 句级流式 `stream()` | 首包 **645 → 121 ms** | 同上 |
| P4 确定性噪声（`--noise-input`） | 同输入逐字节一致（shipped v1.0 曾差 0.38 UTMOS） | 导出开关，v1.1 默认带上 |
| 金句门 34 句 / G2P 一致性门 | 32 → 34（新增 `en_currency`/`en_range`） | 门禁，不是权重 |

**B. 语料侧继承（只影响重建的那两个桶）**
- 生成器与部署共用 `normalize_text`：zh **105/12000 = 0.88 %** 句子的读法被修正；cs **0 句**；en 桶不重做。
  这是 v1.0 语料**没有**的修正（v1.0 语料早于该行代码），属于"继承的修复"，不是新加料。
- **读音修订（`g2p_reading`，`为`→wei2）不启用**：R8 线已关闭（全语料上界 0.15–0.18 pp、67 % 错音结构够不着）。
  另注：`gen_teacher_multi.py` **并没有** `--reading-rev` 开关（文档曾误称有，22:40 已改正）——语料侧只能靠改 G2P 构造。

**C. 不带（已实测证否，别再试）**
对抗延长（3k→5k +0.011、→6k 0.000）、峰值 lr 热重启（P-R0 +0.0218 是 **zf_002 上的读数**，加进来就破坏对照）、
相位损失（量纲不可能）、训练片段加长（+0.0029）、高带平坦度损失（目标本身不动）、接缝正则（−0.04）、
int8 配置/QAT（噪声地板）、读音消歧器（上界 0.18 pp）、best-of-N、TiTL 片段级重渲染（本栈前提不成立）、
只训 style 行换音色（CAM++ 0.754 vs 教师）。

> 若 v1.1 通过后还想再要 **+0.02**：另起一轮 P-R0 式"峰值 lr 尾巴"，作为 **v1.2 的独立改动**再上，不和换音色混在一起。

### 9.3 v1.1 的音色结构 = 与 v1.0 **完全相同**的 2 行

- `config.voices = ["af_heart", "zf_023"]`：**row0 = en af_heart，row1 = zh zf_023**；cs 桶走 **row1**（混读 = 中文路径 + `en_callable`）。
- 仍然是"**中文单音色 + 英文单音色**"，**不是** 6–8 音色（用户 11-15 已明确暂停扩音色）。
- 体积不变：每音色 style 只有几十个 float（文本端 32 + 解码器 16），int8 产物预计 **8.46 MB ± 几百字节**。

### 9.4 本轮顺手修掉的真缺陷（英文侧被中文化）

`normalize_text()` 原来**不区分语言**，而它的每条规则都产出中文字（`元/到/负/点`）：
en 桶 **24/8000 = 0.30 %** 句子被改写 —— `$ 31 million → 31美元 million`、`2013 - 2015 → 2013到2015`。
部署端英文音色读这些句子就是**中英混杂的错读**。

已修：`normalize_text(text, lang="zh")` 对非 zh 原样返回；部署端按**音色语言**传参；生成器按**桶语言**传参；
`golden_check` / `g2p_consistency` 同步；金句 32 → **34**（`en_currency`、`en_range`）锁死。
验证：`golden_check` **PASS 34 句**（af_heart 读 `sˈɛvən bˈɪljən dˈɑləɹz`）、`g2p_consistency` **PASS**
（zh 113 / en 110 / cs 109 逐字符一致）。零体积零 RTF，**不需要重训**（en 语料本来就是按未规范化的原文合成的）。

## 勘误（2026-11-16 10:40）：CAM++ 有三个数，别混用

本文件不同段落出现过 **0.9740**、**0.754 / 0.7535**、**≥0.90 门**，以及 `out/eval/g2/spk.json` 的 **0.9495** —— 它们是**不同量**：

| 量 | 定义 | 值 | 出处 |
|---|---|---|---|
| `vs_ref_mean`（**raw cosine**，v1.1 门用的就是这个） | 学生音频 vs **本集合教师参考音频**的余弦均值 | v1.0 zh **0.9495**（n=200） | `out/eval/g2/spk.json`（`scripts/spk_sim.py`） |
| `ratio`（**工具推荐口径**） | `vs_ref_mean / self_sim_mean`（扣掉同人自相似基线） | 同一次评测的 ratio 列 | 同上 `summary.*.ratio`；v1.0 G2 zh = **1.0205** |
| 早期/小样本数 | 不同脚本/不同 n 的读数 | **0.9740**（提案期，`student row1 vs 教师 zf_002`）、**0.7535 = ratio（raw 0.6815）**（E-V2 只训 style 行，n=8） | 本文件 §…、`out/eval/ev2_selftest/` |

**规则**：v1.1 的门 **CAM++ ≥0.90 一律指 `vs_ref_mean`（raw cosine）**，锚就是 v1.0 的 zh **0.9495**；
报数时必须写清是 raw 还是 ratio，**两者不能互相比较**（E-V2 的 0.7535 是 ratio，对应 raw 0.6815——**两种口径都 ≤0.90，结论不变**）。
`scripts/spk_sim.py:11` 自己建议"报相对值（ratio）"，所以验收报告里两个数都给，但**门只认 raw**，因为锚是 raw。
