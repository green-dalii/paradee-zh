# 教师天花板核查与方向重排（2026-12-05）

> **任务**：用户听感认为"教师 Kokoro-zh 本身质量不高 → 当前技术路线有天花板"，要求发散调研还能往哪走。
> **本文做两件事**：① 把这句话变成同句、同音色的可测数字（本机实测）；② 在"8.46 MB 门内 / 放宽门 / 换产品"三层重排方向，每条给证据、预期幅度、成本、预注册判据。
> **边界**：只新增本文件与 `out/listen/quality_ceiling/` 盲听页；**不改权重、不改交付物**。数字权威仍是 [ROADMAP §4](../../ROADMAP.md#gates)；外部数字全部附 URL，检索日期 **2026-12-05**。
> 术语：**同音色** = 用教师 `zf_023` 的音频做 zero-shot 克隆；**门内** = int8 ≤9 MB / RTF 1T ≥25× / G4 与现有门不变。

---

## 0. 结论先行（五条）

1. **按仪器，教师不是主要瓶颈。** 同音色下，2026 年 1.7B 第一梯队比教师只高 **+0.103 UTMOS**（148 好 / 52 差），CER 差 **−0.14 pp**；VoxCPM1.5 反而比教师 **低 0.194 UTMOS**、CER 好 0.58 pp。
2. **学生到教师的距离（0.381 UTMOS，教师 196/200 胜）是"教师到 1.7B"的 3.7 倍** ⇒ 当前最大的可测落差在**我们自己的解码器/目标函数**，不在教师。
3. **但这三套仪器不能给跨系统排序**：0.6B 换一个音色，UTMOS 掉 **1.13**，CER 只差 1.35 pp；VoxCPM 的 CER 最好、UTMOS 却低于教师。⇒ **跨系统质量判断只能靠耳朵**，已生成四系统同音色盲听页（§6）。
4. **门内最值得试的不是"换教师"**，而是 **① 相位/谐波 buzz 修复（0 参数，1–3 天）** 与 **② F0 目标/掩码重训（≈10 h）**；前者直接针对"机器人味"，后者是仓库自己认定的 F0 唯一入口。
5. 若耳朵判"教师也明显不行"，合法路径只有 **放宽体积（int4 QAT，16–18M ≈ 8.8–9.5 MB）** 或 **双轨产品（8.46 MB 默认 + 可选 1.7B 质量档）**；"换教师 + 同接口蒸馏"已被 **N / `t_en` 不可反推** 否证（[teacher-swap-analysis](teacher-swap-analysis.md)）。

---

## 1. 本机实测：四系统、同句、同音色

### 1.1 设计

| 项 | 内容 |
|---|---|
| 语料 | `out/eval/g3_v12/manifest.jsonl` 的 **zh 200 句**（held-out，交付评测同源） |
| 学生 | v1.2 交付音频（`g3_v12/wavs/zh_*_student.wav`） |
| 教师 | Kokoro-82M-v1.1-zh，音色 `zf_023`（同一批句的 `teacher.wav`） |
| 参照 A | **Qwen3-TTS-12Hz-1.7B-Base-4bit**（Apache-2.0），用教师音频 zero-shot 克隆 ⇒ **同音色** |
| 参照 B | **VoxCPM1.5**（0.5B），同样用教师音频克隆 ⇒ **同音色**；只跑前 40 句（CPU RTF≈3） |
| 参照 C | Qwen3-TTS-0.6B-CustomVoice-4bit，预置音色 `vivian` ⇒ **不同音色**，只用于暴露仪器偏差 |
| 仪器 | UTMOS22 strong（16 kHz 重采样）；Paraformer-zh CER（`ref_norm`）。全部**同句配对** |

仪器口径提醒：UTMOS 用英文评分训练，中文只可相对比较；CER 对难文本（人名/文言）是共模误差。**本文不拿它们做跨系统绝对排序**，只用来看"配对差的方向与量级"。

### 1.2 结果（zh，同句配对）

| 系统 | 句数 | UTMOS | vs 教师 | CER | vs 教师 |
|---|---|---|---|---|---|
| 学生 v1.2（8M / int8 8.46 MB） | 200 | **3.5718** | **−0.3805**（教师 196/200 胜） | **8.49 %** | **−0.35 pp**（更好） |
| 教师 Kokoro-zh（82M） | 200 | **3.9522** | — | **8.84 %** | — |
| Qwen3-TTS-1.7B 克隆（同音色） | 200 | **4.0557** | **+0.1034**（148/52） | **8.70 %** | −0.14 pp |
| VoxCPM1.5 克隆（同音色） | 40 | **3.7303** | **−0.1941**（8/32） | **7.71 %** | **−0.58 pp**（最好） |
| Qwen3-TTS-0.6B（vivian，异音色） | 200 | **2.8180** | **−1.1342**（0/200） | **10.19 %** | **+1.35 pp** |

> 表中"vs 教师"= 同句配对的均值差（负 = 比教师错得少 / 更差）；括号内是配对胜负句数。UTMOS 配对差 95 % CI（句子自举 5,000 次）：**学生−教师 [−0.4097, −0.3512]**、Qwen1.7B−教师 **[+0.0812, +0.1250]**、VoxCPM−教师 **[−0.2613, −0.1306]**、Qwen0.6B−教师 **[−1.1897, −1.0778]**。CER 均值：qwen 10.19 / 教师 8.84 / 学生 8.49 / Qwen1.7B 8.70 / VoxCPM 7.71 %。
> 本表由 `.tmp/bench/qwenref/{analyze.py,summary.json}` 生成；复现命令见 §7。**注意**：`out/eval/g3`（v1.1 那套）与 `g3_v12` 的教师 wav 是两次不同噪声种子渲染的，**不能混用**；本表统一用 `g3_v12`。

### 1.3 三条读数

1. **教师 → 1.7B（同音色）：+0.103 UTMOS、CER 持平。** 这是本轮最直接的反证：如果 Kokoro-zh 真是"质量不高"的弱教师，1.7B 克隆应该拉开 ≥0.4–1.0 分；实测只差 0.10，且 26 %（52/200）的句子教师反而更好。
2. **学生 → 教师：−0.3805 UTMOS（196/200 教师胜）。** 同一套仪器、同一批句子、同一音色族，**这个距离比"教师 → 1.7B"大 3.7 倍**。CER 上学生反而略好（8.49 vs 8.84）⇒ 学生的短板是**自然度/音质**，不是可懂度，与仓库既有结论一致（zh UTMOS 差 0.38；解码器谐波缺口）。
3. **异音色对照（0.6B vivian）：UTMOS −1.134（0/200），CER 只 +1.35 pp。** 一个音色变化就能让 UTMOS 掉 1.1 分，而 CER 几乎不动 ⇒ **UTMOS 对"音色/录音条件"的敏感度远高于对"自然度"**。用它给不同系统排序会把"音色不同"读成"质量差"。

### 1.4 仪器失效：这是本轮最有价值的负结果

- **同一句话，三套系统，三个"最好"**：Qwen1.7B UTMOS 最高；VoxCPM CER 最好但 UTMOS 最低；学生 CER 优于教师但 UTMOS 最低之一。
- **外部证据同向**：
  - 《Attacking UTMOS》（SLT 2026，[arXiv:2606.31105](https://arxiv.org/abs/2606.31105)）证明 **score-preserving 对抗样本**能让 UTMOS 分数不变而感知质量明显变化；
  - 《Qwen3-TTS: Beyond Benchmark》（[arXiv:2610.23678](https://arxiv.org/abs/2610.23678)）用 18 个客观指标 + 听测，结论是 **"objective measures rank systems differently from listeners"**，且**域（domain）解释的方差是 system 的 4 倍**。
- 与仓库既有口径合并后的正确用法：
  - **同族、同音色、同句配对**时，UTMOS 的 ±0.05 是"全局平移"，可用于**相对**比较（[utmos-is-a-global-shift](utmos-is-a-global-shift.md)）；
  - **跨系统/跨音色**时，UTMOS **不可用**；本轮的 −1.13 就是反例。
  - CER 只能判"可懂度"，且对难文本共模；**不能判自然度**。
- ⇒ 本轮"教师是否天花板"的最终判决权在**耳朵**（§6 的盲听页），仪器只负责把差距量级框住。

---

## 2. 外部事实：Kokoro-zh 到底是什么水平

| 事实 | 数字/条款 | 来源 |
|---|---|---|
| 教师发布说明 | 2025-02-26，**120 A100·h**（v1.0 是 500 h）、>100 h 数据、**100 个中文说话人**；模型卡原话 "not a strict upgrade … released early to gather feedback" ⇒ **短训反馈版** | [HF card](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) |
| 是否有更强中文 Kokoro | hexgrad 名下仅 4 个模型（无 v1.2/v1.3/v2）；HF 上的 "kokoro zh" 全是格式转换，**零个社区重训中文检查点** | [HF search](https://huggingface.co/models?search=kokoro%20zh) |
| 中文榜 | Seed-TTS-eval / CV3-Eval 都是 zero-shot 克隆，Kokoro 无参考音频接口；TTS Arena 公开数据卡 `language=en`。**Kokoro-zh 无公开中文 MOS/CER** | 同上 + [TTS Arena](https://huggingface.co/datasets/amaai-lab/tts-arena) |
| 已知缺陷 | 中英混读差（kokoro #238/#267 无官方答复）；中文 G2P 崩（misaki #34/#72）；非英文长 chunk 曾被截断（PR #383，2026-10） | GitHub issues |
| 2026 第一梯队（Seed test-zh CER，**跨论文不可横比**） | Qwen3-TTS 0.6B **0.92** / 1.7B **0.77**；CosyVoice3 0.5B **1.21**；VoxCPM 0.5B **0.93**；IndexTTS-2 1.5B **1.03**；VibeVoice 1.16；Higgs 3B 1.50；F5 1.52；**人类 1.26** | [CosyVoice README](https://github.com/FunAudioLLM/CosyVoice) |
| 同一系统跨论文差 | CosyVoice3 自家表 1.21 % vs Qwen 报告 0.71 %（同系统差 0.5 pp）⇒ **CER 已接近人类转写一致性，继续压意义有限** | 同上 |
| 许可（谁能当教师/合成器） | Apache-2.0：**Qwen3-TTS**（[arXiv:2601.15621](https://arxiv.org/abs/2601.15621) 摘要明示模型与 tokenizer 均 Apache-2.0）、CosyVoice3、VoxCPM；MIT：VibeVoice/GLM-TTS/GPT-SoVITS；CC-BY-NC：F5/Spark/Fish（仅非商用）；**IndexTTS 的 bilibili 许可明确禁止"用本模型改进其它 AI 模型"**（[LICENSE](https://github.com/index-tts/index-tts/blob/main/LICENSE)）；MegaTTS3/MOSS-TTSD gated | 各仓库 LICENSE |

**三条与"换教师"直接相关的结论**：

1. **Kokoro-zh 确实是"短训反馈版"**，不是质量版；但本轮实测它在中文自然度上并不比 1.7B 克隆差一截（§1）。**"弱"是相对的：它弱在数据/训练预算，不一定弱在听感。**
2. **2026 的强系统几乎都是 0.5B–3B zero-shot 克隆**，端侧 8M 无法直接承载（体积 100–200×）。
3. **换合成器是合法的**（Qwen3-TTS Apache-2.0），但**换教师 ≠ 换合成器**：Paradee 文本端的监督目标是教师的 `dur / F0 / N / t_en(512 维)`，其中 **`N` 与 `t_en` 无法从别的模型音频反推**（[teacher-swap-analysis](teacher-swap-analysis.md)）。要换，必须**重做文本端目标**（§4 B1）。

---

## 3. 天花板分解：上限在哪一层

把"效果"拆成四个可分别攻的预算：

| 层 | 含义 | 本机读数 | 结论 |
|---|---|---|---|
| **Q_T 教师质量** | 学生能回归的最好目标 | 教师 3.952；同音色 1.7B +0.103 | **不是主要瓶颈**（本轮）；上限只值 +0.10 |
| **Δ_D 蒸馏保真** | 学生离教师多远 | 学生 −0.3805（196/200） | **最大可测落差**；在解码器/目标函数 |
| **C 学生容量** | 8M 能不能装下 | 4M 以上饱和：Inflect 3.97M 4.386 vs 9.36M 4.395（[EVALUATION](https://huggingface.co/owensong/Inflect-Micro-v2/blob/main/docs/EVALUATION.md)）；Paradee 文本端 4.2M 4.36 vs 7.1M 4.35（[arXiv:2610.06817](https://arxiv.org/abs/2610.06817)）；Nix-TTS 5.23M CMOS −0.27（[arXiv:2203.15643](https://arxiv.org/abs/2203.15643)） | **容量不是瓶颈**；扩到 10.3M 只值 ≈+0.01（[int4-capacity-assessment](int4-capacity-assessment.md)） |
| **D 目标函数/相位/解码器** | 同容量下的"配方" | Paradee 谱权重 45→3：**2.98 → 4.37**；2–8 kHz 可听 buzz 有相位成分（论文 §6.3/§7）；本仓库 2×2 归因：解码器 52 % / 文本端 48 % | **真正的可动空间**；0 参数相位锁可去掉大部分 buzz（论文同节） |

**已证否清单（不要重复推荐；括号内是证据）**：换教师做同接口蒸馏（N/`t_en` 不可反推）、多教师集成、ASR critic / H1（[teacher-upgrade-options](teacher-upgrade-options.md)）、TiTL 整句重渲染（[titl-verdict](titl-verdict.md)）、stage 3 / 实验 R2（[stage3-cascade-experiment](stage3-cascade-experiment.md)）、int4 不做 QAT（工具链只有 MatMulNBits，无 4-bit Conv）、扩容到 10.3M（体积门只允许 +7 %）、谐波对比损失（[high-band-deficit](high-band-deficit.md)）、高带平坦度、P2 静音整形（[p2-silence-trim](p2-silence-trim.md)）、UTMOS 排序候选（[utmos-is-a-global-shift](utmos-is-a-global-shift.md)）、随机种子/延长对抗（[plateau-vs-local-minimum](plateau-vs-local-minimum.md)）。

**一句算术**：8.46 MB ÷ 1.073 B/参数 ≈ **7.9M 参数** ⇒ 门内没有"加容量"的空间；int4 QAT 能把 **16–18M 塞进 8.8–9.5 MB**（Kitten 2 nano 17M / 8.8 MB int4，[HF](https://huggingface.co/KittenML/kitten-tts-2-nano)），但容量本来就不是瓶颈（上表），**买了容量也买不到音质**。

---

## 4. 方向重排（三层，按"证据强度 ÷ 成本"排序）

### 4.1 A 类：门内、不动架构（推荐先做）

| # | 方向 | 证据 | 预期可听幅度 | 成本 | 风险 | 预注册判据 | 失败即关 |
|---|---|---|---|---|---|---|---|
| **A1** | **相位/谐波 buzz 修复**：0 参数 phase-locking 后滤波（或可训练最大浊音频率 HN-NSF）；先做"学生幅度 + 教师相位 2–8 kHz"诊断 | Paradee 论文 §6.3/§7 明确：2–8 kHz 的 buzz 带**相位**成分，训练侧修不掉，加 0 参数相位锁后 UTMOS 只 4.39→4.41 但**耳朵明显**；本仓库谐波缺口在 **1–2 kHz**（[beyond-plateau-levers](beyond-plateau-levers.md)） | **主观明显（buzz 减少）**；UTMOS 预计 0–0.03 | **1–3 天**（诊断 2 h + 试听包） | 低；RTF +5 % 以内 | ① 2–8 kHz 谐波相位一致性指标改善 ≥30 %；② n=60 否决式耳测"更差 ≤1"（音质线重开门槛，[audibility-thresholds](audibility-thresholds.md)）；③ RTF 1T ≥30× | 指标不动或耳测更差 |
| **A2** | **F0 目标/掩码重训**（cents + 浊音掩码，替换"填充掩码当浊音掩码"） | [f0-contour-fidelity](f0-contour-fidelity.md)：出厂 corr 0.81/0.74/0.86、音分 RMSE 273/351/235¢；10 种零训练后处理全 NO-GO；**只剩改目标/掩码重训** | corr +0.15、RMSE −50¢（预注册） | **≈10 h**（v1.2 量级） | 中（可能得不偿失） | ① corr ≥+0.15 且音分 RMSE ≥−50¢；② 20 对 ABX 判"更自然"；③ 三桶 CER 不劣 +0.3 pp | 不过即关（不追加训练） |
| **A3** | 小步组合：T4 target-stretch（1.8 h，+0.020）+ 跨臂权重 soup（1.2 h，+0.015）+ 评测功效 200→800 句（MDE 0.0297→0.0149） | [next-lever-survey-2](next-lever-survey-2.md) Top-3 | +0.02–0.04 | **≤4 h** | 低 | 各按原文预注册门 | 不过即停 |
| **A4** | 解码器损失再平衡 + **WavLM 特征匹配（仅训练期）**；保 silence 项压底噪 | 同规模证据：Kokoro-7M-Distill（7.48M，mel+MRSTFT+WavLM+GAN）UTMOS **4.18** vs Paradee 8.07M **4.41**；音频级蒸馏若无 WavLM 会"subtly robotic"（[HF card](https://huggingface.co/oddadmix/Kokoro-7M-Distill)） | +0.05–0.15（推断） | **1–3 GPU-天** | 中（过拟合教师解码器；仓库 #8 只说**文本端**禁用该损失，解码器侧未证否） | ① 解码器侧 UTMOS +0.05 且 CER 不劣；② DTW 不升；③ 听测 n=60 无劣化 | 不过即回滚 |

### 4.2 B 类：门内、要重做目标（贵，但唯一能"换教师"的合法形态）

| # | 方向 | 说明 | 预期 | 成本 | 风险 |
|---|---|---|---|---|---|
| **B1** | **Re-target：弃 `N`/`t_en`，改成"语言/音色嵌入 + 学生自有噪声分解 + dur/F0"，用 Qwen3-TTS/VoxCPM 的音频当 mel/特征目标** | 绕开"不可反推"的接口；保留 Paradee 的两半分解与热启动 | 不确定；上限=新教师质量，但 **8M 容量仍是 8M** | **15–20 h**（重做文本端目标 + 重训 + 全门重测） | **高**：丢热启动先验，CER 可能回退（现与教师持平）；`baseline/v1.2` 与全部门读数作废 |
| **B2** | 用 Qwen1.7B/VoxCPM **克隆教师音色**造同音色大语料（替换 Kokoro 合成语料） | 合成数据训 TTS 有正面证据（[arXiv:2512.17356](https://arxiv.org/abs/2512.17356)）；本项目语料本来就是纯合成 | 若 B1 成立，语料质量上移；否则无意义 | 合成 100 h ≈ 数小时–1 天（Qwen 1.7B 4bit 实测 ≈2.5 s/句） | 高（教师偏差、音色漂移、许可链） |

> **不推荐**：把 B1/B2 当成"先跑起来看看"。它会让所有基准与门读数作废，且本轮实测"教师只值 +0.11"，预期收益不足以覆盖风险。**只有 §6 的耳朵给出"教师明显更差"时才值得立项。**

### 4.3 C 类：放宽体积门

| # | 方向 | 证据 | 体积 | 预期 | 成本 | 判断 |
|---|---|---|---|---|---|---|
| **C1** | **int4 QAT + 16–18M** | Kitten 2 nano 17M / **8.8 MB int4**（QAT + block quant，opset21/ORT≥1.20）；Kitten 0.8 14M / 25 MB int8 / UTMOS 4.01–4.22 | **8.8–9.5 MB**（+4–12 %） | +0.05–0.15（低置信；容量非瓶颈） | **1–2 周** | 只在"必须加容量"时才值；ORT 4-bit Conv 需 QAT 与工具链验证（[int4-capacity-assessment](int4-capacity-assessment.md) 说当前没有可落地路径） |
| **C2** | 18.9–20M flow-matching + Vocos | LeanTTS 18.9M：zh **CER 1.57 % / UTMOS 3.03**（[arXiv:2610.34408](https://arxiv.org/abs/2610.34408)）；M5-TTS 50M：zh CER 1.37 % 但 **RTF 0.653**（[arXiv:2611.10162](https://arxiv.org/abs/2611.10162)） | int8 21–23 MB | **比现路线低**（3.03 < 3.57） | 3–6 周 | **不做**：为"更好听"是降级 |

### 4.4 D 类：产品与评测（不改权重，可能立刻改善体验）

| # | 方向 | 内容 | 收益 | 成本 |
|---|---|---|---|---|
| **D1** | **双轨产品**：8.46 MB 默认 / 可选"高质量档" = Qwen3-TTS-1.7B（2.3 GB）或 0.6B（1.6 GB） | 本机已可跑（HF 缓存就绪）；页面加"高质量"开关或服务端档 | **真实可听提升**（2026 SOTA），直接回应"教师天花板"听感 | 1–2 天工程；代价是第二档体积/RTF/产品叙事 |
| **D2** | 从零训 VITS 15.7M（Piper 级） | Piper `en_US-lessac-medium` 15.7M **UTMOS 4.36**（非蒸馏） | en 有证据；**中文未知**，且从零训 1,000 h ≈ 190–250 A100·h | 数周 + $300–2,000 | 只有在"放弃教师蒸馏"时才考虑 |
| **D3** | 评测升级：CMOS / CCR（ITU-T P.800 Annex B）+ P.808；UTMOS 降级为诊断 | 外部证据：objective ≠ listeners；本仓库 UTMOS 奖励静音（r=+0.977） | 不改声音，但把可判决幅度从 ±0.05 噪声降到可分辨 | n=40 对 × 15 听者 ≈1 天 |

---

## 5. 建议执行顺序（决策树，别跳步）

```
第 0 步（15 min，0 GPU）  耳朵听 §6 的四系统盲听页
   ├─ "学生明显差于教师" ──────────────► A1 相位/buzz 修复（1–3 天）→ 再听
   ├─ "教师也明显差于 1.7B" ───────────► 产品决策：D1 双轨（快）或 C1（研究）
   └─ "四个都差不多/听不出" ────────────► 关音质线（已有结论），预算转产品面
第 1 步（若走 A1 后仍不满意）  A2 F0 目标/掩码重训（10 h）→ 20 对 ABX
第 2 步（只在 A1/A2 都无感时）  A4 解码器 WavLM 特征匹配（1–3 GPU-天）
第 3 步（任何 B/C 立项前）    先写预注册判据 + 否决式耳测 n=60；B1 立项门槛 = 耳朵判"教师明显更差"
```

**停止规则**：A1/A2 各自不过预注册门即关；A4 不过即回滚；B1 只在耳朵证据支持时立项（因为它的代价是全部基准作废）。

---

## 6. 耳朵：四系统同音色盲听页（已生成）

| 文件 | 内容 | 怎么听 |
|---|---|---|
| **`out/listen/quality_ceiling/index.html`** | 12 句 × 4 系统（学生 v1.2 / 教师 / Qwen1.7B 克隆 / VoxCPM 克隆），**音色全部克隆自 zf_023**，每行顺序随机，答案在 `key.json` | 浏览器直接打开；每行选 A/B/C/D 中"最像真人"的一个；选完对照 `key.json` 统计 |
| `out/listen/v121_join/index.html` | v1.2.1 接缝/死气否决式听测（24 对，旧的待办 P-J7） | 同上；判据是"任一对判更差即否" |

这页回答两个问题：**① 教师 vs 2026 SOTA 差多少；② 学生 vs 教师差多少。** 两个答案决定第 0 步走哪条分支。

---

## 7. 复现命令与产物

```bash
cd /Users/greener/project/paradee-zh
export HF_HUB_OFFLINE=1

# 1) Qwen3-TTS 1.7B 同音色克隆（200 句，约 13 min，MLX 4bit，已缓存）
.venvs/qwen3tts/bin/python .tmp/bench/qwenref/synth17.py --n 200

# 2) VoxCPM1.5 同音色克隆（40 句，CPU ≈7.5 min；RTF≈3）
HF_HUB_OFFLINE=1 ~/miniconda3/envs/ai/bin/python .tmp/bench/qwenref/synth_voxcpm.py --n 40

# 3) 三系统 UTMOS + CER（200 句，约 15 min）
bash .tmp/bench/qwenref/run_eval.sh

# 4) 盲听页
.venvs/qwen3tts/bin/python .tmp/bench/qwenref/build_page4.py
open out/listen/quality_ceiling/index.html
```

产物（均在 `.tmp/bench/qwenref/`，gitignored）：`synth.py` / `synth17.py` / `synth_voxcpm.py` / `run_eval.sh` / `analyze.py` / `build_page4.py`、`summary.json`、`*_utmos.json`、`*_cer.json`。
模型位置（HF 缓存，可复用）：`~/.cache/huggingface/hub/models--mlx-community--Qwen3-TTS-12Hz-1.7B-Base-4bit`、`...-0.6B-CustomVoice-4bit`、`models--openbmb--VoxCPM1.5`；旧的 `hf/qwen3tts/`（0.6B）仍在仓库内（文档引用），1.7B 的 2.2 GB 本地副本已删除、只留缓存。

---

## 8. 限制与未核实

1. **UTMOS 跨系统不可比**（§1.4）；本文的"教师不差"是**仪器读数**，最终以 §6 耳朵为准。
2. **克隆声线是限制**：Qwen/VoxCPM 用教师 5 s 音频克隆，音色接近但不完全等同；克隆本身会带一点音质损失，**可能低估** 1.7B 的上限。
3. **样本量**：Qwen/教师/学生 n=200，VoxCPM n=40（CPU 慢）；0.6B 只作异音色对照，不参与排序。
4. **4bit 量化**：Qwen 1.7B 是 4bit MLX；全精度可能更高（差距未知）。
5. **CER 只测可懂度**，且对难文本共模；本文不据此判自然度。
6. **外部数字不可横比**：Seed-TTS-eval 的 CER 与本文的 8.5–10.2 % 不是同一批文本/协议，**只用于说明梯队**。
7. **未做**：B1 re-target 的可行性实验、C1 的 ORT 4-bit Conv 工具链验证、A1 的相位诊断。

---

## 9. 一句话交接

**教师不是本轮可测的主要瓶颈（同音色只差 0.11），学生到教师差 0.38；先花 15 分钟听四系统盲听页，再按 §5 决策树走。门内优先 A1 相位 buzz 修复与 A2 F0 重训，门外只有"双轨产品"与"int4 QAT 扩容"两条值得立项。**
