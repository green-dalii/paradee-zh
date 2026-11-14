# M1 代码改造：交付与实测（2026-11-13）

> M1 的五个交付项（方案 §7）全部落地并**跑通验证**。本文记录"怎么验的、验出什么"。
> 状态与后续 → [ROADMAP](../../ROADMAP.md) ｜ 命令与约束 → [AGENTS](../../AGENTS.md) ｜ M0 基线 → [m0-baseline](m0-baseline.md)

## 1. 句源（`scripts/prepare_corpus.py`，1966 行，`--all` 276 s）

| 桶 | 条数 | 字数 | 去重 | 关键 gate |
|---|---|---|---|---|
| zh | 12,000 | 汉字 6 / 23.5 / 45（p0/p50/max） | 精确唯一；3-gram MinHash J=0.6（34,558→31,689，再补 120 条精确复核） | 全量 12k G2P **OOV=0**；多音字 行923/重393/了870/的4754/和1249、数字日期 6139、儿化 83 |
| en | 8,000 | 词 5 / 18 / 30 | 11,441→8,000 | 全量 G2P 对**学生词表** OOV=0 |
| cs | 4,000 | 汉字 7 / 14 / 25 | 模板层 J=0.9（残差 max 0.812，无 ≥0.9 对） | 见下 |

**cs 密度分层（第二轮按 lead 要求重建）**：1400 句单术语 + 1400 双 + 1200 三。
- 音素级英文占比 **5.5% / 23.0% / 39.7%**（min/p50/max，gate ≤40%）
- 术语位置 句中 54.0% / 句尾 24.0% / 句首 22.0%
- 738 个互不相同的模板骨架，单骨架最多 3 次；全量 G2P OOV=0

> 为什么重建：第一版每条只有 **1 个**英文术语，而验收金句「帮我 check 一下 latency…」有 **2 个** —— 只训过单术语的模型不可能在多术语句上通过 G3 的"英文词召回=1.0"。
> 为什么把"拉丁字符占比 5–35%"换成"**音素级英文占比 ≤40%**"：原口径与多术语互斥（计划自己的示例句按字符算是 48.6%，自己违反自己的 gate）；音素占比才是模型实际感受到的"英文分量"。

## 2. 合成器与分片契约（`scripts/gen_teacher_multi.py`）

560 行冒烟（zh 300 / en 200 / cs 60）逐行验过：

| 断言 | 结果 |
|---|---|
| `oov=0`（学生词表 + 教师词表双向） | 560/560 通过，`skipped=0` |
| `t_en.shape == (512, T)` | 560/560 |
| `len(audio) == 600 * sum(pred_dur)` | 560/560 |
| `ids[0] == ids[-1] == 0` | 560/560 |
| voice 行：en→0 / zh→1 / cs→1 | 通过 |
| `len(ps) <= 250` | 通过（`>83` 占 zh 52%，已套 `speed_callable`） |

`--dry-run` 全量预检：zh ps p50 83（>83 占 49.6%）、en p50 113（>83 占 74%）、cs p50 54（全 <83，从不套 speed），三桶 OOV=0、无 >250 残留。

## 3. M2 并行度实测（这是 M2 预算的唯一依据）

| 配置 | 单进程 | 聚合 | 备注 |
|---|---|---|---|
| 1 进程 × 8 线程 | 4.4×（实测 7.8× 空载） | 4.4× | 浪费 9 核 |
| 3 × 3 | 4.43× | 8.4× | |
| **4 × 2** | **2.71–2.72×**（生产实测） | **11.0×** | ✅ 采用 |
| 8 × 1 | ~1.0× | 8.3× | 过订阅 |

生产首片实测：zh `500 rows | audio 0.880 h | 1169 s = 2.71x RT`。24k 句 ≈42.4 h 音频 → **≈3.9 h**。
⚠️ 32 GB 机器上 4 进程共约 8.8 GB 常驻；同时再跑 ONNX 导出/评测会把 swap 打满（实测 15.4 GB swap 用掉 14.2 GB），吞吐掉到 1× 级。**M2 期间不要并发重活。**

## 4. 热启动（`scripts/hotstart.py`）

- `text_side` 202/202 key strict load；`decoder` 139/139。
- 嵌入 **106 行** = 105 个同 id 符号 + **pad 行 0**；72 行保持随机。
- pad 行必须拷：`text_encoder.embedding` 无 `padding_idx`，v1.3 里 row0 的 norm 是 12.4（学出来的），每个样本都过 conv/LSTM；`bert.embeddings` 的 row0 恒为 0（拷了是空操作）。
- style 8→2 行：row0=af_heart 精确拷贝，row1=row0+0.02·N(0,1)（seed 20240913），`|row1-row0|` = 0.0712（text）/ 0.0555（decoder）。

## 5. 多音色训练（`scripts/train_text.py` / `train_vhead.py`）

**voice 路由的三层证据**（风1 的验收方式）：
1. **扰动探针** `--probe-voices`：给 style row k 加 0.5，`perturb_row0_moves [143.27, 0.0]` / `perturb_row1_moves [0.0, 144.39]` —— 只有该 voice 的输出变化，另一 voice **逐位不变**。这排除了"`voice=` 被忽略、静默走 row 0"。
2. **单桶 AI 数据**：只喂 zh 的 3 步，`row0 梯度 = 0.0`（精确零）、`row1 = 1.19` —— 证明 cs/zh 的 `voice=1` 没有污染英文行。
3. **200 步窗口**：`row0 0.279 / row1 0.426`，`distinct=true`。
4. **归属硬校验**：`--voices` 顺序与桶不符时直接 `SystemExit`（实测把 `zh_zf_001,en_af_heart` 写反会报错）。

## 6. 导出与量化（`scripts/export_paradee_zh_en.py`，M1.4）

用**热启动两半**（非训练产物，只为打通管线）跑通全链路：

```
af_heart: export vs training code, max abs diff 6.69e-05 (lengths 233400 233400, durations equal True)
zf_001:   export vs training code, max abs diff 1.76e-04 (lengths 233400 233400, durations equal True)
exported paradee.onnx: 34.8 MB
int8 for 105 tensors, fp16 for 163, 4 DFT bases generated -> paradee_int8.onnx: 8.46 MB
```

| G4 相关项 | 结果 | 判定 |
|---|---|---|
| 体积 | **8.46 MB** | ✅ ≤9 MB |
| ONNX vs PyTorch 波形 | max abs diff 1.8e-04（信号峰值 0.5） | ✅ |
| duration 一致性 | `sum(durations)*600 == waveform length`，fp32 与 int8 都成立 | ✅ |
| int8 副作用 | 一个 token 的时长 13→14 → 总长 +600 样本（+25 ms） | ⚠️ 已知，量化改变了 round 的边界 |
| 单核 RTF | 28–29×（**但机器当时在跑 4 个合成进程**） | ⚠️ **必须空载重测**，G4 要求 ≥40× |

**两处对上游的故意偏离**：
1. **`durations` 作为真正的第二个输出**。上游运行时靠 `/Clip_output_0` 这个**内部节点名**取回时长；实测我们导出的图里**没有这个节点**（torch 2.14 命名不同）。依赖内部名是隐性契约，换导出器就崩，所以直接暴露张量：`{waveform [1,S], durations [1,T]}`。
2. **切句/切块理解中文标点**，且切块按音素边界（中文少空格，上游 `rfind(" ")` 会返回 −1 然后硬切半个音节）。

## 7. 运行时（`scripts/paradee_zh.py`）

纯 onnxruntime + misaki，不需要 torch：

| 能力 | 实测 |
|---|---|
| 中文（含句内英文） | 「这个功能我 check 一下 latency，十分钟后给你 feedback。」→ 4.03 s 音频 |
| 英文 | 「The quick brown fox…」→ 3.42 s |
| 纯中文 | 「今天天气很好…」→ 3.12 s，**25× RT**（单线程，含 G2P） |
| 推理期 OOV 断言 | 通过：`OOVError: phonemes ['❓'] are not in the vocabulary` |
| 词级时间戳 | 英文 9 个词，时间单调连续（`The 0.25-0.33 / quick 0.33-0.57 / brown 0.57-0.88 …`）；中文按字符近似 |

## 8. 评测工具（M1.5）

| 工具 | 环境 | 实测 |
|---|---|---|
| `asr_zh_cer.py` | conda `ai` | 逐句 CER，字符级 Levenshtein，`ref_norm` 优先（cn2an an2cn），`norm_zh` 去标点 |
| `utmos_score.py` | 训练 venv | UTMOS22-ONNX，输入 `wave float32[batch,time]@16k`，0.23 s/条 |
| `spk_sim.py` | conda `ai` | CAM++：6 个中文音色**同人异句自相似 0.892–0.911**（与方案记录的 0.91–0.93 一致）；始终同时报 `self_sim` 基线 |
| `whisper_cs.py` | conda `ai` | Whisper large-v3 转写 + 英文词召回；**必须 t2s**（whisper 常输出繁体，不转会凭空 44% CER） |
| `tone_check.py` | 训练 venv | 按音节的 F0 轮廓斜率方向一致率 + 轮廓相关系数（ASR 测不出声调，唯一可行路径） |
| `corpus_gate.py` | 训练 venv | G0b 一把过：行数/时长/磁盘/字段契约/字每秒（正文、an2cn 口径）/音素长度/OOV/voice 归属 |
| `listen_pack.py` | 训练 venv | 试听包三种模式 + montage |

**评测口径的三条硬校准**（都会改变结论，已写进 AGENTS #12/#13）：
1. CER 的参考必须过 `cn2an(an2cn)`（"2024" 读作"二零二四"）。
2. Whisper 输出要 `t2s`（否则 44% 假 CER）。
3. **"英文词召回=1.0" 达不到**：教师自己的 8 句 cs 样本召回只有 **0.75（6/8）**，两个漏词都是**句尾单位术语**（`lab`→"啦"、`withdraw`→"再问着"）。→ G3 必须写成**相对门**：`学生 ≥ 教师基线 − 0.05`、`学生 CER ≤ 教师 CER + 2 pp`。

> 字/秒门也修过一次：用「汉字数/整文件时长」会把**所有数字日期句**判成抢拍（8/300 误报，如"中共东江党校建于1928"整文件 2.52 字/秒），因为数字读成中文后音节数远多于字符数。修正 = `hanzi(cn2an(text))` + 只按正文计时 → zh p5/p50/p95 = **4.44 / 4.86 / 5.27**，零误报。

## 9. M4 前的小规模试点：vhead 能否学会中文（风2 的去风险）

方案把「风2 中文特征域偏移」列为中等风险：v1.3 的 vhead 是在 v1.0 英文特征上训出来的，我们喂它
v1.1-zh 的中文特征，可能"学不动"。**在跑 4 小时的正式 M4 之前，先用 560 句冒烟语料跑 400 步试点**
（`--head v2 --fine-stft --harm-weight 2 --mod-weight 5 --bs 8`，MPS，0.38–0.44 s/步）：

| step | loss | mel | stft | **DTW log-mel L1** | raw L1 |
|---|---|---|---|---|---|
| 0（热启动） | — | — | — | ~1.05 | ~1.17 |
| 100 | 3.889 | 0.894 | 1.234 | **0.823** | 0.863 |
| 200 | 3.805 | 0.899 | 1.197 | **0.753** | 0.781 |
| 300 | 3.811 | 0.826 | 1.183 | **0.731** | 0.755 |
| 400 | 3.568 | 0.773 | 1.126 | **0.727** | 0.750 |

**结论：能学**。400 步（相当于 M4 的 2%）就把 DTW 从 1.05 拉到 **0.727**，仍在下降；G2 门是 ≤0.40，
配合 20k 步 + 24k 句 + 10k GAN，有现实可达性。**风2 从"中等风险"下调为"可控"**，不需要提前准备
R1（从零训解码器，+16 h）的回退方案——但仍保留该选项。

另一个副产品：`eval_buckets` 三桶都覆盖（cs/en/zh），说明评估轮转逻辑在多桶下正常。
证据：`.tmp/bench/vh_pilot.log`、`checkpoints/vh_pilot/`（临时产物）。

---

## 追加（2026-11-15 02:45）：导出链路**逐字节可复现**

- 从交付检查点 `checkpoints/vh_zh_en_gan/last.pt`（解码器）+ `text_s+mlp_zh_en/last.pt`（文本端）重新导出，
  `paradee_int8.onnx` 的 **SHA256 与交付文件完全相同**：
  `7a0de59cdab235e8d3c0cb04dc5104eb80a27ffa3f391e73fc811158a09a9e30`（**8,462,135 B**，两侧一致）。
- 含义：**交付物可以由检查点精确再生** —— 任何候选模型都能用同一条链路产出、并与 v1.0 做受控比较；
  也说明 `baseline/v1.0` 的冻结不依赖"当初那次运气"。
- 顺带复验：该 dry-run 产物过 **G4 金句门 27 句 PASS**（含新增的小数/货币/ISO 用例），
  且在**新的运行时**（`normalize_text()` + 流式 `stream()`）下正常工作。
- 复现：`scripts/export_paradee_zh_en.py checkpoints/vh_zh_en_gan/last.pt --text checkpoints/text_s+mlp_zh_en/last.pt --config data/config_zh.json --out models/_dryrun`
  然后 `golden_check.py --onnx models/_dryrun/paradee_int8.onnx --config data/config_zh.json`（用完删掉该目录）。

### 追加（2026-11-15 02:48）：改动后重跑完整验收 = **6/6 PASS**

运行时改了三处（切句、`normalize_text()`、`stream()`）后，对**交付产物本身**重跑 `bash scripts/verify_artifact.sh`：

| # | 检查 | 结果 |
|---|---|---|
| 1 | 体积 | **8.46 MB** ≤ 9 MB ✅ |
| 2 | G4 金句（现 27 句 × 2 音色） | ✅ |
| 3 | G4 端侧 G2P 一致（训练期 KPipeline vs 部署运行期） | ✅ |
| 4 | 金句句合成 | ✅ |
| 5 | 中文 CER（金句集） | **4.53 %** ✅（只报告，与教师对比） |
| 6 | RTF | **1T 35.8× / 2T 54.6×**（门 25×/40×）✅ |

⚠️ 第 6 项是在**训练并行**时测的（正常应空载）——读数仍是归档值（35.7×/53.4×）之上，只为说明
"运行时改动没有让 RTF 变差"；**要当门禁口径引用时必须空载重测**。
