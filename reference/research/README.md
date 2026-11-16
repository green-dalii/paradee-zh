# reference/research/ 证据索引

> **这里是数字的权威来源。** 四件套（README/ROADMAP/AGENTS/CHANGELOG）引用任何实测值时以本目录为准；
> 本目录里的历史结论**只追加/更正，不删除**（[AGENTS §2 #10](../../AGENTS.md#invariants)）。
> 「为什么这么做」在 [方案 v2](../paradee_zh_en_feasibility_v2.md)；计划与门在 [ROADMAP](../../ROADMAP.md)。

| 文件 | 一句话结论 | 关键数字 | 复现 |
|---|---|---|---|
| [repo-audit.md](repo-audit.md) | 上游 Paradee 训练管线代码级审计（HEAD `af5ca1a`）：vhead 输入契约、`d` 张量没人读、`--mel-weight` 默认 45 | 8 处会白跑/静默错的默认值 | 读代码 + `vendor/paradee/` |
| [kokoro-zh.md](kokoro-zh.md) | 教师内核：词表 178 槽位 / 171 符号，中英 105 个同 id；`/` = vocab id 7 | pad 行 norm **12.4**；105/171 同 id | `.venvs/g2p` 读快照 |
| [unsloth.md](unsloth.md) | Unsloth/MLX 不能训这个 student（结论 + 三条理由） | 无 | 只读调研 |
| [data-eval.md](data-eval.md) | 数据来源与评测栈调研；§F 是 `zf_001` 时期的 6 音色 × 20 句 | `zf_002` **4.106** / `zf_003` 4.016 | `.tmp/bench/diag*.py`、`scripts/voice_ab.py` |
| [m0-baseline.md](m0-baseline.md) | G0 证据：560 句闭环、热启动 strict load、**热启动解码器不会说中文** | 中文 CER **1.10–1.24**（>100%）；头 0.30 s / 尾 0.76 s；cn2an **14.3 pp** | `.tmp/bench/verify_sents.py` |
| [m1-code-evidence.md](m1-code-evidence.md) | M1 五项自研代码的验证记录（语料/训练/热启动/导出/评测） | int8 **8.46 MB**；ONNX↔torch **1.8e-4**；load 202/202、139/139 | `scripts/*` selftest |
| [silent-pass-audit.md](silent-pass-audit.md) | 「门禁不报错但结论错」的 6 类缺陷与修法（换音色照出来的） | 试听包空目录 0 文件仍打印成功；`vh__zh_en` 删除是空操作 | `scripts/eval_report.py` 等 selftest |
| [measurement-caveats.md](measurement-caveats.md) | 三个改结论的口径坑：声调判据、`f0_rmse` 帧轴、DTW 写盘 | 声调 8.6%→decisive **1.36%**；`f0_rmse_hz` 51→**14.25**（自由轴 47.96）；DTW 可动 **0.36** | `.tmp/bench/f0_eval_check.py`、`device_dtw_probe.py` |
| [stage3-cascade-experiment.md](stage3-cascade-experiment.md) | 解码器吃自己上游特征（纯谱 6000 步）→ **REJECT** | DTW 1.0748→**1.1284**；UTMOS(en) 4.369→**3.513** | `bash scripts/run_stage3_accept.sh` |
| [why-cs-beats-teacher.md](why-cs-beats-teacher.md) | 混读比教师好**100% 来自解码器**（文本端不动，只换解码器） | cs CER **14.57%→9.91%**，教师 12.64% | `scripts/cs_cer_split.py --self-test` |
| [optimization-plan.md](optimization-plan.md) | v1.0 之后的优化路线 R1–R8，每步带预注册判据 | 差距：中文 UTMOS −0.22、DTW +0.26 | 只读计划 |
| [teacher-swap-analysis.md](teacher-swap-analysis.md) | **教师不可换**：N 与 `t_en` 无法从音频反推，异架构教师不可用 | 5 个回归量中 2 个不可反推 | 只读分析 |
| [teacher-g2p-tokenizer.md](teacher-g2p-tokenizer.md) | jieba 伤词边界（`/`）、几乎不伤读音；pypinyin 411,957 条短语表 | `/` 占音素 **12.00%**；单字词 **28.5%**（500 句）；跨边界读音差 **0.36%** | `.tmp/bench/g2p_*.py` |
| [teacher-seg-evidence.md](teacher-seg-evidence.md) | 分词缺陷在本语料上的量级：**不是瓶颈，不要为此重建语料** | 改音素串 **57/4000 句=1.43%**、**0.021% 字符**；单字词 **28.78%** | `.tmp/bench/seg_probe.py`、`seg_verdicts.py` |
| [polyphone-audit.md](polyphone-audit.md) | 读音**金色审计**：词表级错误 **19.1%**，`为` 是最大单项 | S1 **19.1%/28.1%**；`为` **52/94=55.3%**；45.5% 可补丁修 | `.tmp/bench/polyphone_audit.py` |
| [reading-rev-ab.md](reading-rev-ab.md) | **读音修订层端到端 A/B**：可启用，范围限 `为` | T1 CER **9.04%→7.84%（−1.20 pp，p=0.0034）**；mel-L1 是地板的 **2.62×**；契约 160/160；`为我/为人民` 守卫 2/6 误伤 | `.tmp/bench/reading_ab.py` |
| [voice-selection.md](voice-selection.md) | 音色选型（决策 D3）：`zf_002` 胜出的两套料数据 | 比 `zf_001` **+0.49/+0.42 MOS**；CER 2.26%；jitter 0.054 | `scripts/voice_ab.py` |
| [pipeline-anatomy.md](pipeline-anatomy.md) | **链路解剖**：文字→语音 6 段数据流、三档帧率、误差来源、杠杆象限图（Mermaid） | 时长单位 **25 ms / 40 Hz**、声码器帧 **12.5 ms / 80 Hz**（F0/N 在此）、`S=600·F` | `.tmp/bench/pipeline_probe.py` |
| [runtime-contract-audit.md](runtime-contract-audit.md) | **运行时契约审计**：模型在真实条件下几乎不掉，短板全在运行时；小数点切句已修 | 数字句 CER **25.47%→3.44%（−22.03 pp）**；zh 段落 CER **7.33%**；首包 145 ms/5 s 句，段落 0.7–2 s；>510 音素切点 F0 **+9.1 半音** | `.tmp/bench/longform/`、`.tmp/bench/sentfix/` |
| [beyond-plateau-levers.md](beyond-plateau-levers.md) | **越过 3.69 的候选杠杆**：两个正交的质量轴 + 三把尺子 + 12 个候选的排序表 | 新仪器 `harm_metric`（谐波对比 \|gap\| **0.116**，zh 0.097/en 0.150/cs 0.101，最差 1–2 kHz）；**它对 GAN 1k→3k（UTMOS +0.068）与 P-R0（+0.022）都不动** → 结构常量、不够格当门，只能当**机制检查**；判别器侧是**零体积**（不导出），我们至今只用过一种且 `--phase-weight` 从未启用；Top-3 = 相对判别+R1 / 相位损失 / CQT 判别器 | 2026-11-15 调研轮（待拍板 §6） |
| [v11-g3-result](v11-g3-result.md) | **v1.1（zf_023）已交付（2026-11-16 13:05，R5 人耳终判）**，客观面 HOLD 的 R2 读数保留为证据：换音色换来可懂度与波形匹配，代价是 UTMOS。G3 600 句：DTW **1.0748→1.0198**、CER zh 8.83→**8.67** / en 14.38→**14.17** / cs 10.06→**7.60 %**、CAM++ zh **0.9493**（v1.0 0.9495）、**UTMOS zh 3.7178→3.5860（−0.132，CI[−0.161,−0.103]，143/200 更差）cs −0.051**、en +0.011。教师反而略好（zh 3.9428→3.9522）⇒ 是"对这个音色的克隆"变差；en 桶语料未变且 Δ+0.011 ⇒ 管线可复现；不是语速/RMS（相关 0.07/0.12）。验收臂 R1 PASS / **R2 FAIL** / R3 PASS（CER 全线改善，cs **−2.46 pp**）；人耳盲测包 `out/listen/ab_v10_vs_v11/` 待拍板 |
| [v11-zf023-plan.md](v11-zf023-plan.md) | **v1.1 执行手册**：把主音色换成 zf_023（用户人耳认定更好，仪器差 +0.006 不可分） | CAM++（落盘值）：学生 row1 vs row2 **0.9187**（ev2_selftest n=8）、学生 vs 教师 zf_002 **0.9495**（G2 n=200）、教师 vs 教师 **未落盘**、学生 row2 vs 教师 zf_023 **0.7535** → 只训 style 行换不了音色；E-V2（20 min）判可行性，然后全网络重训 ≈10.6 h；新门 **CAM++ ≥0.90**；v1.1 交付且 v1.0 保留 | 已批准，22:10 起待执行（compact 后第一件事） |
| [voice-expansion.md](voice-expansion.md) | **音色 2→6–8 的最小验证**：只回答「加第三行/第三份语料会不会拖累已交付音色」，**不**回答新音色好不好听 | 候选 `zf_023`（两套料均值 3.841，第二高且非主行）；zh 2,500 + cs 1,000；文本端 2,500 步；解码器 rows 0/1 **逐参数照抄 v1.0**（占位行）；判据 G-B（逐桶 CER ≤+0.3 pp 且 UTMOS ≥−0.05）；失败须跑 2 音色对照臂归因 | 进行中（2026-11-15） |
| [plateau-vs-local-minimum.md](plateau-vs-local-minimum.md) | **平台期 vs 局部最优怎么区分**：加轮数不能区分，扰动才能；**§8 更正：原结论被 lr→0 调度混淆** | **调度审计**：交付点(3000)与 3k→6k 段 lr 分别 1.9e-4→0 / 1.0e-4→0 →「饱和」不能由那次延长证明；**P-R0 已跑（12:29）= MIDDLE**：峰值 2e-4 上 700 步 zh **+0.0218**、en +0.0116、cs −0.0027（G-B PASS），P-R1/P-R2 双 FAIL 且 400 步内饱和 → 可动空间 **≈0.02 上限** → **关线** | 已执行（§9） |
| [stage1-target-rerender-plan.md](stage1-target-rerender-plan.md) | **stage-1 目标重渲染（TiTL 路线）预注册实施计划**：已获批准；**片段级口径已被自检否证**（见下一行索引），未开跑的是"整句重渲染再裁"池 | 目标不可达性：教师自己对同片段也差 log-mel **1.24**（自检复现 **1.1448**）；方案 A 离线重渲染（≈13.9 h）/ B 在线（实测含 generator **1.31 s/步**，不能只跑 trunk）；判据写死 P-A~P-E | 计划文档（未执行） |
| [titl-stage1-rerender.md](titl-stage1-rerender.md) | **TiTL 片段级重渲染的自检判决**：前提在本栈不成立（激励只占 11 %，整句 AdaIN 统计占 100 %） | 片段目标自身 L1 **1.1448**（学生 0.5513 = 2.07×）、目标自身 DTW **1.4937**（整句再裁 0.1599）→ 片段级口径不可用 | `.tmp/bench/titl/selfcheck20.py`、`scripts/teacher_render.py --selftest` |
| [high-band-deficit.md](high-band-deficit.md) | **高带谐波对比缺陷 = 架构决定，训不动**（negative）：UTMOS 看不见的那一维 | 平坦度差 **0.311**，GAN 1k/2k/3k 为 0.3109/0.3107/0.3107；`--flat-weight 8` 训 400 步目标值前8点=后8点=**0.1940** | `.tmp/bench/flat/flat_metric.py`、`.tmp/logs/g1_flatb.log` |
| [adversarial-budget.md](adversarial-budget.md) | **对抗预算没跑满**：v1.0 解码器不是训到顶，是 stage2 只跑了 3k 步（论文 5k、TiTL 30k） | GAN 1k→3k 配对自举：zh **+0.0677** [CI +0.052,+0.083] **91/9**、cs **+0.0450**、en 平 | `.tmp/bench/s0/screen.sh`、`.tmp/bench/g1/s0_paired_utmos.json` |
| [quantization-audit.md](quantization-audit.md) | **int8 量化审计（null）**：量化损失已低于测量噪声地板；17 配置里最好只值 en **+0.021**；唯一真差异是时长路径 | Δ UTMOS zh **−0.013**/en **+0.002** vs RNG 地板 **±0.011**；权重相对误差 **1.1e−4**；durations 不一致 **246/400** 句 | `.tmp/bench/quant/a_gap.py` |
| [teacher-in-the-loop.md](teacher-in-the-loop.md) | **Paradee 后续论文**：我们的 stage-1 目标依赖整句 AdaIN 统计 + 随机激励（教师自己也差 log-mel **1.24** = 学生误差 2 倍）；修法=目标重渲染+学逆 STFT 头+**对抗 30k 步** | en **4.37→4.47**（同 8M/同 9.17 MB/同 24–26×）；照原配方从零重跑只有 **1.94/2.89** | 只读文献（[Zenodo](https://zenodo.org/records/23400040)） |
| [reading-prize.md](reading-prize.md) | **读音通道收益上界实测**：0.15–0.18 pp CER，`为` 的补丁覆盖率 98 %（1,952/1,985；错误份额 89.7 %）；最小对测试 ASR 81.2 % 听不出；读音是共模 → 不改变 `+1 pp` 相对门 | 上界 **0.15–0.18 pp**（CI 0.086–0.249）；93.1 % 错是声调-only；`为` S1 **52/85=61.2 %**；配对 CER ±0.59 pp | `.tmp/bench/prize/{a_classify,b_arith,c_minpair}.py` |
| [training-headroom.md](training-headroom.md) | **训练还能不能提升上限**：配方对比 + 配对 CER + 教师可行性 | 文本端 **1.00×** 论文配方、数据 **1.90×**；zh CER 差 **0.167 pp 不存在**（p=1.00）；前端贡献上界 **0.15–0.18 pp**；教师代价链 **13.9 h** | `.tmp/bench/ceiling/paired_cer.py` |
| [harmonic-band-profile](harmonic-band-profile.md) | 谐波对比度的**分频带**剖面：我们缺的不是"2 kHz 以上"，而是 **1–2 kHz**（en −0.61 / zh −0.27 / cs −0.24）；≥5 kHz 教师自己≈0，`\|gap\|` 的高频部分是噪声 → 文献的"2–8 kHz 子带判别器"在本栈给错方向 |
| [p2-silence-trim](p2-silence-trim.md) | P2 静音整形 = **NO-GO**：裁到 80/250 ms 让 UTMOS −0.040（三桶同向、511/600 变差、地板 3.6×）；产品价值需换口径证明 |
| [data-safety-audit](data-safety-audit.md) | 数据安全审计：`v3stub` **从未被删**（ev2 脚本 cd 少一级误报）；全仓 rm/覆盖调用链（默认 tag 即删 v1.0）+ 不可再生清单 + 并行操作结论 |
| [next-night-shortlist](next-night-shortlist.md) | 下一夜候选合成：E2/P2/谐波出局后的重排（S1b 谱 restart 1.85 h 第一）+ S1b 执行细则（fresh optimizer、`--lr-restart` 留 0）+ 三档决策树 + zh 0.25 里步数可解释上界 +0.10 |
| [f0-contour-fidelity](f0-contour-fidelity.md) | **P-F0-a 已判：GAP（真缺口，不是仪器）**。精确曲线（不用估 F0）：出厂路径 corr **0.81/0.74/0.86**、音分 RMSE **273/351/235¢**；把时长误差拿掉（语料时长）**0.90/0.81/0.91、195/306/193¢**；换句 chance 0.04–0.17 → **主源是 F0 头，时长只吃 ~0.07 corr**。仪器经训练器自身 `f0_rmse_hz` 逐位校验（4 行 10.04/15.74/14.80 Hz；200 行 12.76/17.36/12.63 Hz）。v1.0≈v1.1 → 管线属性，**不影响 v1.1 交付**。旧判据（+0.05/−10¢）已撤回；新门槛：改损失才算（corr ≥+0.15 且 ≥−50¢ + 20 对 ABX），**禁止用 UTMOS/估计器判**。**0-GPU 后处理已筛完 = NO-GO**（十种不用教师的变换无一过 `Δcorr≥+0.05 且 ΔRMSE≤−50¢`，最好的 ma3 只有 +0.014/−3.5¢；`clip3` 让 corr 0.81→0.52 ⇒ 曲线里有大量 >3 半音跳变，指向"填充掩码当浊音掩码"）→ 只剩"改 F0 目标/掩码重训"一个入口（≈10 h，v1.2 量级） |
| [s1b-protocol](s1b-protocol.md) | S1b 两臂评测协议：`--voices/--eval-ref-voice` 必须显式传（否则 make_eval_set 会**静默改用现行 config 的 zf_023 语料**）；同形状比较只能是 spec-only vs spec-only；判据 zh Δ≥+0.020 且 CI>0；P4 后 CI 下界几乎白送、靠效应量兜底 |
| [v11-run-state](v11-run-state.md) | **运行状态交接**：v1.1 跑到哪（文本端✅/stage1✅/GAN 进行中）、链已死需手工接管、下一步三条命令、6 条已踩坑、队列与已关闭线 |
