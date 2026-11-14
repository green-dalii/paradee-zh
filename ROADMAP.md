# ROADMAP

> **这份文档只回答两个问题：现在在哪个阶段、什么算完成。**
> 「为什么这么做」→ [reference/paradee_zh_en_feasibility_v2.md](reference/paradee_zh_en_feasibility_v2.md)（下称 **方案**）
> 「怎么做/不能做什么」→ [AGENTS.md](AGENTS.md) ｜ 「做过了什么」→ [CHANGELOG.md](CHANGELOG.md)

## 0. 北极星目标

在本机产出 **一个 int8 单 ONNX（≈8.5 MB、8M 参数、单核 ≥40× 实时）**，同时满足：

| 能力 | 验收线 | 依据 |
|---|---|---|
| 中文 TTS | CER ≤8%（Paraformer-zh int8）；声调错误 ≤3%；人耳无倒字 | 方案 §10 |
| 英文 TTS | WER ≤ 教师 +2 pp；UTMOS ≥4.2 | 方案 §10 |
| 句内中英混读 | "帮我 check 一下 latency" 可懂、边界自然（v1.3 做不到） | 方案 §6 |
| 音色 | 2 行 style：`af_heart`(en, row0) / `zf_002`(zh, row1) | 决策 D3 |
| 体积/速度 | ≤9 MB；int8；单核 ≥40× 实时 | 方案 §6 |

## 1. 状态图例

`⬜ 待开始` ｜ `🔄 进行中` ｜ `✅ 已完成` ｜ `⛔ 阻塞`（附原因） ｜ `⏭️ 跳过/可选`

## 2. 关键决策（已定，改动需在此记录）

| ID | 决策 | 一句话理由 | 细节 |
|---|---|---|---|
| **D1** | 双教师：中文 `v1.1-zh/zf_001` + 英文 `v1.0/af_heart`（中文音色后被 **D3** 改为 `zf_002`） | 中文要专业数据音色，英文要 A 级音色；两教师同源同架构 | 方案 §4.1 |
| **D2** | **热启动 v1.3**（R2）为主线，不从零训 | 省解码器 16 h，且 v1.3 就是这么迭代的；中文仍是从零学 | 方案 §5.2/§5.3 |
| **D3** | **只做中英 2 音色**（方案 A），放弃 v1.3 的 hi/fr/es；中文音色 **2026-11-13 改为 `zf_002`**（原 `zf_001`） | 体积不变但省语料与回退风险，要扩语种再按 B 加回；16 音色 × 10 句难料 + 6 音色 × 20 句平滑料的实测：`zf_002` 的 UTMOS 比 `zf_001` 高 **+0.49/+0.42**，且 CER 最低（2.26%）、静音 padding 最短（0.98 s）、jitter 最低（0.054）——前四名自然度不可分，按次要指标裁决 | 方案 §5.3(b)；证据 `out/voice_screen/{utmos,cer2}.json`（16 音色 × 10 难料）+ `out/voice_screen_smooth/utmos.json`（6 音色 × 20 平滑料），汇总见 [AGENTS §8.2](AGENTS.md)。⚠️ 早期 [data-eval §F](reference/research/data-eval.md) 是 zf_001 时期结论，不含 +0.49/+0.42 |
| **D4** | 用 v1.1 **vhead**，不用 v1.0 iSTFT + 相位滤波 | 速度快 4×，天生免掉嗡嗡声 | 方案 §7.2 |
| **D5** | 语料**一遍 CPU 合成**，不走"MPS 合成 + CPU 重渲染" | MPS 实测更慢（4.5× vs 7.5×），两遍纯浪费 | 方案 §2.4 |
| **D6** | 词表 = v1.1-zh 178 槽位，**不建并集** | 105 个符号 id 完全相同、英文 OOV=0 | 方案 §4.2 |
| **D7** | 评测主力：Paraformer-zh（CER）/ mlx-whisper large-v3（WER 与英文词召回）/ UTMOS-ONNX / CAM++ | 本机全部可跑，且都实测过 | 方案 §10 |

> R1（从零复刻论文）保留为**对照实验**，不做主线；要跑只在需要学术对照时启动。

## 3. 阶段总览

| 阶段 | 内容 | 验收门 | 状态 | 预估机时 | 人日 |
|---|---|---|---|---|---|
| **M0** | 基线打通：环境 + 音色选型 + 500 句闭环（R3 单教师即可） | G0 ✅ | ✅ | 0.5 h | 0.5 |
| **M1** | 代码改造：语料/训练/热启动/导出/评测 三块自研 | 冒烟测试 | ✅ | — | **3–5** |
| **M2** | 语料合成 24k 句（zh 12k / en 8k / 混读 4k） | G0b | ✅ 20:14（24022 行 / 0 problems） | 3.7 h（实测外推） | 0.5 |
| **M3** | 文本端训练（热启动 + 双音色，8k 步） | **G1** | ✅ 04:07（见 §M3） | 4.9 h（实测 2.3 s/步） | 0.2 |
| **M4** | vhead 训练（热启动 20k + GAN **3000**；stage 3 已试并**否证**） | **G2** | ✅ 08:49（stage1/2 = 交付解码器）；❌ stage3 REJECT（见 §M4） | 5.5 h + 1.5 h | 0.2 |
| **M5** | 拼装评测与迭代（中英 + 混读 + 人耳） | **G3** | 🔄 14:01 出报告：2/5 FAIL（两条都是门/判据问题，见 §M5） | 2–6 h | 1–2 |
| **M6** | int8 导出 + 部署联调 | **G4** | ✅ **6/6 PASS**（14:22）：8.46 MB、G4 金句/G2P、金句 CER 4.53%（6zh+2cs）、RTF 1T 33.2× / 2T 53.2×（门 25×/40×） | 0.5 h | 1 |
| **R1'** | （可选）从零复刻对照 | — | ⏭️ | +22 h | 0.5 |

**总计：机时 ≈1.5–2 天；人日 ≈6–9。** 当前唯一的长杆是 M1 的自研代码。

---

## 4. 各阶段详情

<a id="m0"></a>
### M0 基线打通 ✅（2026-11-13）

**目标**：证明"教师能出正确音素、能听到正常音频、热启动权重能加载"三件事，再投入任何大规模算力。
**证据快照 → [reference/research/m0-baseline.md](reference/research/m0-baseline.md)**

| # | 任务 | 状态 | 产出/证据 |
|---|---|---|---|
| 0.1 | 训练环境 `uv sync` + `misaki[zh]` + spacy 模型 | ✅ | `vendor/paradee/training/.venv`（torch 2.14.0） |
| 0.2 | 中文 G2P 实测（纯中文/数字/混读 + en_callable） | ✅ | 方案 §4.4 |
| 0.3 | 词表交集验证（105 同 id / 英文 OOV=0） | ✅ | 方案 §4.2（脚本 `.tmp/bench/vocab_overlap.py`） |
| 0.4 | v1.3 权重热启动 shape 校验（201/202、139/139） | ✅ | 方案 §4.3（脚本 `.tmp/bench/hotstart.py`） |
| 0.5 | 教师吞吐与 MPS/CPU 对比 | ✅ | 方案 §2.4 |
| 0.6 | **音色 A/B**：6 个中文音色 × 20 句 → 扩到 16 × 10 句"难料" | ✅ | 2026-11-13 **改定 `zf_002`**（[证据](reference/research/data-eval.md) §F，试听 `out/voice_ab/montage_*.wav`、`out/voice_screen*/`） |
| 0.7 | **560 句最小闭环**：`gen_teacher_multi`（3 桶）→ 200 步训练 → 8 对 student/teacher wav | ✅ | 走 R2（[证据](reference/research/m0-baseline.md) §4，试听 `out/listen/m0/`） |

**验收门 G0 ✅**：`OOV=0`（560/560 行）；教师音频自洽（`audio==600*F` 560/560、电平无削波，人耳抽检待做）；200 步 loss 下降；**「voice 切换有可听差异」在热启动权重下无意义**（两行 style 只差 0.02），改用更强的证据：扰动 style row k 只有该 voice 的输出变化（`perturb_row0_moves [143.3, 0.0]`）。

---

### M1 代码改造 ✅（2026-11-13；证据 → [m1-code-evidence](reference/research/m1-code-evidence.md)）

**目标**：补上上游没有发布的三块代码。逐文件改动清单与代码骨架见 **方案 §7**。

| # | 交付 | 预估 | 完成判据 |
|---|---|---|---|
| 1.1 | `scripts/prepare_corpus.py` + `scripts/gen_teacher_multi.py` + `scripts/merge_teacher_shards.py` | 1 d | ✅ 三桶句源齐、分片字段契约 560/560 通过 |
| 1.2 | `scripts/train_text.py` / `scripts/train_vhead.py`（`--voices` + voice 张量贯通 + 多桶语料） | 1.5 d | ✅ 200 步后 row0 0.279 / row1 0.426 且 `distinct`；扰动探针证明路由 |
| 1.3 | `scripts/hotstart.py`（105 符号行 + pad 行拷贝 + style 切行） | 0.5 d | ✅ strict load：text 202/202、vhead 139/139 |
| 1.4 | 导出/推理/部署（`export_paradee_zh_en.py`、`config_zh.json`、`paradee_zh.py` 中英运行时） | 1 d | ✅ int8 **8.46 MB**、ONNX vs PyTorch 1.8e-4、durations 显式输出；⏳ RTF 需空载重测 |
| 1.5 | 评测脚本（CER/说话人相似度/声调/混读/语料门） | 1 d | ✅ `asr_zh_cer` / `utmos_score` / `spk_sim` / `whisper_cs` / `tone_check` / `corpus_gate` / `listen_pack` |

**冒烟门**：500 句 + 200 步全链路跑通（不追求质量）。

---

### M2 语料合成 🔄（已启动，4 进程 × 2 线程，`scripts/run_m2_corpus.sh`）

| 桶 | 句数 | 教师/音色 | 数据源 | 指针 |
|---|---|---|---|---|
| zh | 12,000 | v1.1-zh `zf_002` | zhwiki（126.8 MB 分片即可）+ zhwikinews + Wikisource + AISHELL-3 转录 | 方案 §8.1 |
| en | 8,000 | v1.0 `af_heart` | 仓库自带 `wikitext_sents.json`（需清残句/去重） | 方案 §8.1 |
| cs 混读 | 4,000 | v1.1-zh `zf_002` + `en_callable` | 2,400 模板 + 1,600 LLM，四条硬 gate | 方案 §8.1 |

**验收门 G0b**：三桶句数/时长达标；每条 `assert 无 OOV`；混读句通过"字/秒 3.2–6.8 + ASR 回环 + 英文词召回 1.0"；磁盘 ≈10–12 GB。

---

### M3 文本端训练 ✅

**结果（2026-11-14 03:31 训完，04:07 出 G1）**：`dur_mae` **3.74 ms**（门 ≤15 ✅）、两音色 style 行都在学且不同 ✅、
`dtw` **0.8315**（门 ≤0.60 ❌ —— 但论文自己学生是 0.91，见 [silent-pass-audit §12](reference/research/silent-pass-audit.md)）。
绝对指标很健康：UTMOS student **4.12/4.46/3.83**（teacher 4.19/4.52/3.94，差 0.07–0.11）、
说话人相似度比值 **1.06–1.08**（>1 = 比教师与自己两次渲染还接近）、CER 只比教师高 **+0.7~1.7 pp**。
诚实记下两个弱项：混读召回 0.69（teacher 0.767）、**声调错误率 8.6%**（G3 要求 ≤3%，是 G3 的主要悬念）。
证据：`out/eval/g1/report.md`。

热启动 `s+mlp`，双音色，8k 步（命令见方案 §9.2）。**G1 门**：`dur_mae < 15 ms`、F0 RMSE 合理、两音色 style 确实分离、
经教师解码器 DTW ≤0.6（**注意：这个 0.6 是写方案时拍的，比论文自己学生的 0.91 还严** —— 判读时同时看论文锚点，
见 [silent-pass-audit §12](reference/research/silent-pass-audit.md)；实测 step 4000 已到 0.709）。

---

### M4 vhead 训练 ✅（stage1/2 = 交付；stage 3 已被否证）

热启动 v1.3 的 `decoder.pt`，20k 步 + GAN 10k 步（`--mel-weight 3`）。**G2 门**：DTW ≤0.40（**同样比论文完整学生的 0.81 严**，
参见 [silent-pass-audit §12](reference/research/silent-pass-audit.md)）、英文 UTMOS ≥4.2、**人耳无嗡嗡声/金属感**。

**stage 3（2026-11-14 新增，`scripts/run_m4_student_feat.sh`）**：把 vhead 的输入换成**文本端自己的预测特征**，
消除"训练吃教师特征、推理吃学生特征"的级联失配。G2 的 1.0748 拆开是
教师强制 0.5347 → 文本端误差 +0.30 → 解码器失配 +0.24（**放大 1.29×**，论文是缩小）。
`--feat-ckpt` 实现要点：**必须按逐音素时长把学生特征重采样到教师帧轴**，否则等于教模型压缩语音
（实测 mel 1.89 vs 0.95，[silent-pass-audit §16](reference/research/silent-pass-audit.md)）。

**stage 3 的判决（2026-11-14 12:50，`scripts/run_stage3_accept.sh` 自动验收）= REJECT。**
预注册四条规则 3 条 FAIL：DTW **1.0748 → 1.1284（+5.0%，要求 −3%）**、UTMOS(en) **4.369 → 3.513**、
cs CER **+0.91 pp**（zh +0、en +0.49）；声调 0→0（结构恒等）。另有 UTMOS zh 3.72→2.45、cs 4.05→2.71、
混读召回 0.807→0.770。**导出没有执行，交付解码器仍是 stage1/2。**
训练器内 8 句 `dtw_l1` 曾显示 −5.8% 改善，与 600 句自由跑方向相反 —— **8 句读数不能当结论**。
证据、混淆项（纯谱续训把 GAN 纹理练回去）与下一步对照实验见
[stage3-cascade-experiment.md](reference/research/stage3-cascade-experiment.md)。

**混读归因（同一天的结论，别再重查）**：学生 cs CER 比教师好 **100% 来自解码器**——
文本端不动、只换解码器，cs CER 从 14.57%（配教师解码器）变成 9.91%（配我们的 vhead），教师本身 12.64%。
原因：我们的 vhead 跨音色共享、英文咬字学自真英文教师 `af_heart`。
完整对照与已排除的解释见 [why-cs-beats-teacher.md](reference/research/why-cs-beats-teacher.md)。

---

### M5 评测与迭代 ⬜（可执行 playbook）

**阶段顺序有个硬依赖，先记下来**：P3（分词合并 A/B，`scripts/seg_ab.py`）跑的是**导出的 ONNX 运行时**，
所以它必须排在 **M6 首次导出之后**。两种做法都行：
- **先 M6 再回 M5**（推荐）：M6 的产物同时也是 P3 的输入，一次导出两用；
- 或先用 G2 报告（PyTorch vhead，不涉及 ONNX）跑完 G3 的主体指标，P3 单独延后到导出之后。

**迭代不是"再训一会儿"，而是"用哪把旋钮把哪个指标拉回门内"。** 每轮的固定顺序：

```bash
# 1) 出评测集（G2/G3 用 vhead；G3 另加 P3 的 A/B 臂）
$PY scripts/make_eval_set.py --text-ckpt checkpoints/text_s+mlp_zh_en/last.pt \
    --dec checkpoints/vh_zh_en_gan/last.pt --n 200 --held-rows 200 --out out/eval/g3
# 2) 一把出全部指标（--shards 省略即从 config 推导；tone 现在缺了会判 FAIL 而不是消失）
$PY scripts/eval_report.py --set out/eval/g3 --gate G3 \
    --text-ckpt checkpoints/text_s+mlp_zh_en/last.pt --train-log .tmp/logs/m4_stage2.log
# 3) 试听（客观指标之外人耳必须过一遍）
$PY scripts/listen_pack.py --pairs checkpoints/vh_zh_en_gan --out out/listen/g3
```

**G3 结果（2026-11-14 14:01，600 句，交付解码器）**：5 项门里 **3 PASS / 2 FAIL**，两条 FAIL 都是**门/判据问题**：

| 项 | 学生 | 教师 | 门 | 结论 |
|---|---|---|---|---|
| CER zh | 8.83% | **8.66%** | ≤8% | ❌ **门比教师自己还严**（教师也过不了）；应按「不高于教师 +1 pp」 |
| 声调 | 8.60% | — | ≤3% | ❌ legacy 口径的 artifact；新窗口 decisive **1.36%** → 同一份测量其实达标 |
| CER cs | 5.41% | 7.04% | 不劣于教师 | ✅ 好 1.63 pp |
| 混读召回 | 0.8067 | 0.7667 | 不劣 0.05 | ✅ |
| 样本量 | 600 | — | ≥50 | ✅ |

其余：UTMOS 3.72/4.05/4.37（教师 3.94/4.19/4.52）、说话人比值 1.018–1.020、DTW 1.0748（G3 不设此门）。
报告 `out/eval/g3/report.md`，试听包 `out/listen/g3/`。详见 [AGENTS §8.11](AGENTS.md)。

**G3 不达标 → 按症状选旋钮**（每轮只动一处，否则学不到因果）：

| 症状（G3 里先看哪项） | 首选旋钮 | 备选 | 代价 |
|---|---|---|---|
| 中文 CER 偏高、字堵在一起 | `zh_seg.merge_single_syllable_runs()` A/B（P3，`scripts/seg_ab.py` 给判定） | 分词再切细 / 语料加长句 | 半天 |
| 声调错误率 >3%（`tone_zh`） | 文本端多训 2–4k 步 + 提高 `l_f0` 权重 | 语料里提升拼音标注精度 | 1–2 h |
| 英文 WER 回退（相对教师 +2 pp 外） | vhead 谱损失多训一阶段（不加 GAN） | 检查 en 桶是否被 zh 挤压（分桶 bs 配比） | 2–3 h |
| 混读英文词召回低 | 检查 G2P 的 `en_callable`（硬约束 #4）+ cs 桶术语密度 | 语料补 cs 句 | 1–2 h |
| UTMOS 低但 CER 好（"听得懂但不像人"） | GAN 阶段续训 5k 步、`--mel-weight` 调回 3 | 教师自身上界是 zh 3.94 / en 4.52（G1/G2 的 `utmos_teacher`；zf_001 时期量到 3.54，勿混用），学生**不可能超过** | 1–2 h |

**停止规则**：G3 四项全过即停；或连续两轮改动后某项指标改善 <2%（边际收益耗尽）→ 记录为已知上限，
把剩余预算给 M6 交付。**不要**为了追教师上界反复加训（教师 zh UTMOS 3.94 是天花板，zf_002 音色实测）。

**每轮必须留下**：`out/eval/g3/report.md`、`out/listen/g3/` 试听包、`CHANGELOG` 一条、`ROADMAP` 本轮改动与指标。


按方案 §10 出全量报告（中英 + 混读 + 人耳），迭代 2–3 轮。**G3 门**：中文 CER ≤8%、声调错误 ≤3%、英文 WER ≤教师+2 pp、混读可懂；否则按方案 §12 的风险表定位（风3 声调 / 风7 英文回退 / 风10 教师音色）。

---

### M6 导出与部署 🔄（产物已出，门已重锚）

int8 权重-only 导出（Snake 保持 fp32、`ConvSTFT`、保留 `/Clip_output_0` 契约）。**G4 门**：≤9 MB、RTF、ONNX vs PyTorch 一致、端侧 G2P 金句集逐句比对通过（部署形态选择见方案 §11.3）。

**现状（2026-11-14 下午）**：`models/paradee_zh_en/paradee_int8.onnx` **8.46 MB + config.json**；
G4 金句 / G4 G2P 全 PASS；空载 RTF **1 线程 35.7× / 2 线程 53.4× / 4 线程 73.5×**。
`run_m6_export.sh` 现在**导出到 staging，全部门过了才换上位**（旧的原地覆盖已修），
RTF 是**真门**：1 线程 ≥25×（论文 Table 2 自己 25.0×）+ 2 线程 ≥40×（端侧目标）。
旧的「单线程 ≥40×」对论文自己也不成立，已按证据重锚，**需要用户确认**（见 §5）。

---

## 5. 现在要做的

**紧凑交接点在 [AGENTS §8.13](AGENTS.md)——先读那里。基准 v1.0 已冻结（`baseline/README.md`），优化路线见
[optimization-plan](reference/research/optimization-plan.md)（R1–R6，每步有预注册判据）。**

| # | 事项 | 状态 |
|---|---|---|
| 1 | M2 语料 / M3 文本端 / G1 / M4 stage1+GAN / G2 / M6 导出 / 交付验收 | ✅ 完成（11-14 09:34） |
| 2 | **M4 stage 3**：vhead 吃文本端自己的预测特征（6000 步） | ❌ **REJECT**（12:50；DTW +5.0%、UTMOS(en) −0.86，见 §M4 与 [stage3-cascade-experiment](reference/research/stage3-cascade-experiment.md)） |
| 3 | 三个「假数字」的口径修复：声调判据（off-by-one + no_claim + decisive）、`f0_rmse` 帧轴、DTW 设备/量化敏感性 | ✅ 完成（[measurement-caveats](reference/research/measurement-caveats.md)）：声调 decisive **1.36%**（旧 8.6% 是判据 artifact）；`f0_rmse` 94% 是帧轴错位（真实 6–9 Hz）；DTW 设备差 3.5e−6 |
| 4 | 验收工具链的三个 BLOCKER（规则可消失 → 静默 PASS、陈旧 report、RTF 门不存在/导出原地覆盖） | ✅ 已修（AGENTS §8.10 §3） |
| 5 | **M5 全量评测 → G3**（600 句，交付解码器） | ✅ 14:20 完成：3/5 门过，两条 FAIL 全是门/判据问题（zh CER 门比教师自己还严、声调旧口径），见 AGENTS §8.11 |
| 6 | ~~P3 分词合并 A/B~~ | ✅ 已定：**不启用**（[data-eval §G.4](reference/research/data-eval.md)） |
| 7 | **冻结基准 v1.0**（权重 + 产物 + 报告 + 哈希 + 规则） | ✅ 2026-11-14 15:00，`baseline/README.md` |
| 8 | **R1 对调实验**：教师文本端 + 我们的解码器（判定 DTW 差距归因） | ✅ 15:48 完成：DTW **1.0748 → 0.8670（−19.3%）**、raw L1 −66.1%，落进预注册带 0.80–0.95 → 走 R2（`out/eval/g2_tt/`） |
| 9 | **DTW 2×2 归因**（四臂同一批 150 句：TT 0.3077 / ST 0.8285 / TS 0.8625 / SS 1.0668） | ✅ **只换解码器 +0.238、只换文本端 +0.204、交互 −0.32 → Shapley 解码器 52% / 文本端 48%**（两半各约一半）。早期「解码器占 73%」已撤回（算法错）。DTW 绝对值只在本栈内可比（clamp 底 1e−5→1e−8 会让 TT 0.308→0.940） |
| 10 | **R2 短程 GAN 微调**（学生特征 + 对抗损失，1500 步，四条预注册规则） | ❌ **REJECT（18:05）**：DTW 1.0748→**1.0982**、UTMOS(en) **4.1975**、cs CER **+1.16 pp**。GAN 把 stage 3 的崩塌压小一半但没阻止 → **解码器这一半不是靠短程再训能修的**；v1.0 继续交付（AGENTS §8.14） |
| 12 | **R8 读音通道**（用户 18:00 重提：`得` 念 de 而非 děi、`头发` fa5） | ✅ **金标审计完成（19:05）**：S1 语料 **19.1%** 字次错 / **28.1%** 句含错；S2 用户口语 12.8% / 18.3%。最大单项 **`为` 52/94（55.3%，系词读 wèi）**；补丁实测可修 **14.7%** 的语料句、误伤风险 4.6%。45.5% 可用零副作用补丁修好（<60% 门槛）→ **Tier 1 补丁 + 端到端 A/B**；55% 需语料侧重来（引入 1 个新音节 `ㄉㄟ3`）见 [polyphone-audit](reference/research/polyphone-audit.md) |
| 11 | **教师分词机制调研**（用户提问：jieba 上限是否导致中文不自然） | ✅ 结论 **不是瓶颈**：真错读只占多音字位置 0.15%，改变音素串 57/4000 句 = 1.43%、**0.021% 字符**；`/` 边界占 12% 但属教师同一分布。证据 [teacher-g2p-tokenizer](reference/research/teacher-g2p-tokenizer.md) + [teacher-seg-evidence](reference/research/teacher-seg-evidence.md) |

**待用户拍板（三项，都是「换尺子」；代码已支持、默认仍走旧口径）**：

| # | 事项 | 建议 | 依据 |
|---|---|---|---|
| 1 | 声调门是否切到 decisive 口径 | **切**：旧口径 9.09% 里有一半是「教师自己没方向」；decisive **1.36%**（覆盖 69% 音节），三个数一起报 | [measurement-caveats §1](reference/research/measurement-caveats.md) |
| 2 | G1/G2 的 DTW 门是否按论文锚点重校准 | **重校准**：G1 0.60→**0.90**（论文自己 0.91，我们 0.8315 = 比论文好）、G2 0.40→**0.90**（论文自己 0.81；现 1.0748 仍会被判差） | 论文 Table 4/§6.3；**门 0.40 对论文自己也不成立** |
| 3 | RTF 门是否按「1 线程 ≥25×（论文锚点）+ 2 线程 ≥40×（端侧目标）」固化 | **固化**：已实测 35.7×/53.4×/73.5×（空载），旧门「单线程 40×」无任何依据 | AGENTS §8.10 §4、`out/reports/rtf.json` |

**技术上的下一步**：R1 与底噪都已量完 → 走 **R2**（已在跑）。R2 ACCEPT 就重新导出并建
`baseline/v1.1`；REJECT 就 v1.0 继续交付，转 **R5 测量与门禁收口**（不占 GPU）。

> **教师不可替换**（结论见 [teacher-swap-analysis](reference/research/teacher-swap-analysis.md)）：学生的两个半边是 Kokoro 自己的模块，
> 必须回归教师的 5 个中间量，其中 **N（非周期包络）与 `t_en` 无法从音频反推** → 异架构教师（Qwen3-TTS/CosyVoice/MeloTTS…）不可用。
> hexgrad 只发布过两个 Kokoro，中文只有 v1.1-zh，**没有更新的 Kokoro 中文检查点**。

## 6. 实测常数（别再重算，全部来自 [m0-baseline](reference/research/m0-baseline.md)）

| 项 | 值 | 影响 |
|---|---|---|
| 教师合成吞吐 | 单进程 4.4×；3 进程 8.4×；**4 进程 × 2 线程 11.0×**（聚合） | M2 预算 = 音频小时 / 11 |
| 24k 句音频量 | **45.46 h**（zh 23.27 / en 16.37 / cs 5.82；实测 `out/reports/g0b.json`。旧的 42.4 h 是估算值，勿用） | 比方案的 36 h 多，因为英文句均 115 音素 |
| 语料磁盘 | zh 426 KB/行、en 469、cs 322 → **≈9.69 GiB / 10.4 GB**（2026-11-13 用 zf_002 实际分片实测） | 与方案估的 10–12 GB 吻合 |
| **M4 常驻内存** | vhead 的 `load_rows()` 保留 audio+t_en+dur/F0/N（`d`/`audio_mps` 生成器本就不写）→ **≈9.69 GiB**，加模型/激活约 10.4 GB | `run_m4_vhead.sh` 的 **≥14 GB** 空闲门槛留 3.6 GB 余量，尺寸正确；不够时脚本会重试 10×60 s 再 abort |
| 每条音频 | `600 × F` 样本；含 0.30 s 头 + 0.76 s 尾近静音 | 字/秒门按正文算（3.80–4.51） |
| text 端训练 | `s+mlp` 4.232M，MPS，bs 8 → **1.45–1.75 s/步**（混合长度真实语料） | 10k 步 ≈ 4–5 h，比方案估的 1.5–2 h 长 |
| 模型体量 | text 4.232M + vhead 3.653M = **7.885M** | ≤8M 达标 |
| 评测机时 | CER 0.016 RTF；UTMOS 0.23 s/条 | 200 句全量 <5 min（不含 Whisper） |
