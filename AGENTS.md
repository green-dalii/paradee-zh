# AGENTS.md — 工作约定

> **单一职责：只回答"怎么做、什么绝对不能做"。**
> 目标/门/进度 → [ROADMAP.md](ROADMAP.md) ｜ 为什么这样做 → [reference/paradee_zh_en_feasibility_v2.md](reference/paradee_zh_en_feasibility_v2.md)（下称 **方案**） ｜ 历史 → [CHANGELOG.md](CHANGELOG.md) ｜ 数字出处 → [research 索引](reference/research/README.md) ｜ 目录结构 → [CONTRIBUTING.md](CONTRIBUTING.md)

## 0. 上下文恢复（compact / 新会话先做这三步，预算 <5 分钟）

1. 读 [README.md](README.md)（1 屏）→ 项目是什么、文档地图。
2. 读 [ROADMAP.md](ROADMAP.md) 的 **§3 阶段总览 + §4 验收门现状 + §5 当前进度 + §8 实测常数** → 现在该干什么、别再重算什么。
3. 读本文件 **§2 硬约束** + **§4 环境** → 再动手。

**不要**一上来读方案全文；用指针按需查。

## 1. 项目一句话

把 Kokoro 系教师蒸馏成 **8M / int8 8.46 MB / 中英双语（含句内混读）** 的端侧 TTS。
主线是**方案 R2（热启动）**：双教师语料（zh `v1.1-zh/zf_002` + en `v1.0/af_heart`）+ 从 Paradee v1.3 两半**热启动**继续训练。
⚠️ 与**实验 R2**（解码器适配学生特征，已 REJECT）同名但无关，见 [ROADMAP §2](ROADMAP.md)。

<a id="invariants"></a>
## 2. 硬约束（不可违反）

| # | 约束 | 违反的后果 | 自检方式 |
|---|---|---|---|
| 1 | 学生词表 = `Kokoro-82M-v1.1-zh` 的 **178 槽位**（171 符号）。**禁止并集、禁止改 id** | 与教师词表语义错位，输出胡读 | `TextStudent(n_token=178)`；打印 `len(vocab)==171` |
| 2 | 语料/推理**必须断言无 OOV**：`bad=[c for c in ps if c not in m.vocab]; assert not bad` | 混读中的英文词变 `❓` 并被**静默丢弃**（无声、无警告） | 每 shard 打印 OOV 计数，必须为 0 |
| 3 | 切句按**音素**：单段 ≤250（硬上限 510），>83 音素套 `speed_callable` | >510 被静默截断（中文 300 字≈980 音素，丢 48%）；长句"抢拍" | `assert len(ps) <= 250`；日志打印 `len(ps)` 分布 |
| 4 | 中文路径**必须传 `en_callable`** | 句内英文全丢（同 #2），混读能力归零 | 用"帮我 check 一下 latency"做金句回归 |
| 5 | 教师波形**一律 CPU 一遍合成**；不要"MPS 合成 + `regen_audio.py` 重渲染" | 两倍机时，且 MPS 与 CPU 波形有相位差（DTW ≈0.3） | `--device cpu` |
| 6 | vhead **只热启动**（`--init-hot hf/paradee13/decoder.pt`），**不从零训**（R1 对照实验除外） | 从零训 vhead 上游自己都没端到端验证过，可能白跑 4 h | 走 `hotstart.load_vdec`，它打印 hotstart report |
| 7 | **音色行顺序 == 导出 `--voices` 顺序 == `config.json` 的 `voices` 顺序**；**任何脚本都不得写死音色名/行号**，一律经 `scripts/voices.py` 从 `data/config_zh.json` 推导 | 音色/语言串位（中文音色读英文），且多为**静默**错（如 `make_eval_set` 把 cs 桶按英文教师渲染） | `$PY scripts/voices.py --selftest`；`export_paradee_zh_en.py` 在加载模型前断言顺序 |
| 8 | 文本端**禁止**用"过教师解码器的音频损失"训练 | 论文实测 UTMOS 4.52→3.78（特征过拟合到教师解码器） | 只用 dur/F0/N/t_en 的 L1 |
| 9 | 量化：**只量化权重** int8（`size >= 1024` 的 105 个大矩阵；163 个小向量/bias/norm 存 fp16，20 个 `<64` 微张量与 Hann 窗保 fp32；注：当前 `vhead v2` 已无 Snake 激活，若用含 Snake 的旧 iSTFTNet 须保 Snake 参数 fp32）、用 `ConvSTFT`、显式导出 `durations` 输出 | NaN / 掉 ~0.5 UTMOS / `with_timestamps` 静默失效 | fp32 vs int8 对比；ONNX 输出 vs PyTorch 逐字节 |
| 10 | **不入库**语料/权重/日志/venv（见 `.gitignore`）；不改写 `reference/research/` 的历史结论（只追加） | 仓库膨胀、证据被污染 | 每次 commit 前 `git status` 检查 |
| 11 | 热启动拷贝 embedding **= 105 个同 id 符号行 + pad 行 0**；72 行必须保持随机 | pad 行是学出来的非零向量（v1.3 `text_encoder.embedding` row0 norm 12.4），丢它等于丢真实参数；多拷那 9 个被声调复用的 v1.0 id 会污染声调 | `scripts/hotstart.py` 的 self-check + `data/vocab_map.json` |
| 12 | 评测的参考文本必须**先过 `cn2an.transform(text,'an2cn')`**（即 G2P 实际读的那段），且**打分只许用 `ref_norm`、禁止回退到 `ref`** | 用原始数字当参考，"2024" 会给**所有**系统凭空加 14.3% CER。⚠️ **2026-12-06 实测**：24 条里仅 4 条含数字，就足以把 zh 桶 CER 从 **0.0490 抬到 0.1092**（共模 +4.4…+6.0 pp），而因为是共模，**配对比较完全看不出来** | `manifest` 里同时存 `ref` 与 `ref_norm`；打分侧断言 `ref_norm == an2cn(ref)` 且**不许 `ref_norm or ref` 静默回退**，见 [preference-axes §2.5](reference/research/preference-axes-2026-12.md) |
| 13 | 语料"字/秒"门按**正文**（能量裁剪后）算，不按整文件；且**判分布（p5/p95）不判每一行**（分桶带：zh 3.60–5.00、cs 2.60–4.20） | 整文件算会误判抢拍（含 0.30 s 头 + 0.76 s 尾）；**按行判会误杀合法语料**——cs 是术语密度分层语料，短句多，实测 37% 的行天然低于 3.2 字/秒 | `scripts/voice_ab.py` 的 `body_trim()`；`corpus_gate.py` 的 `RATE_BAND` |

> 另：**不要引入新训练框架**（Unsloth / MLX 都不适用，理由见方案 §5.1）；**不要整段解码**做中文 CER（必须逐句，方案 §10）。

## 3. 目录与职责（完整目录树与贡献流程 → [CONTRIBUTING.md](CONTRIBUTING.md)）

| 路径 | 职责 | 是否入库 |
|---|---|---|
| `README.md`（**英文默认**）/ `README.zh-CN.md`（中文） | 对外首页：是什么/快速开始/评测/文档地图/许可 | ✅ |
| `ROADMAP.md` / `AGENTS.md` / `CHANGELOG.md` | 内部工程记录（中文，唯一权威） | ✅ |
| `CONTRIBUTING.md`（英）/ `CONTRIBUTING.zh-CN.md`（中）、`CODE_OF_CONDUCT.md`、`SUPPORT.md`、`SECURITY.md` | 贡献/社区/安全 | ✅ |
| `docs/README.md` + `docs/en/{quickstart,api,deployment,faq}.md` | **用户文档（英文）**：索引/5 分钟上手/API/部署/FAQ | ✅ |
| `docs/zh-CN/deployment.md` | **部署与运行说明（中文）**，英文对应件 = `docs/en/deployment.md`；根目录 `DEPLOY.md` 只是旧链接的转向存根 | ✅ |
| `tests/fixtures/` | 数据型夹具（B1 金标/短语表）；代码与夹具分开，`scripts/` 只放代码与随包运行期数据 | ✅ |
| `configs/config_zh.json` | **入库的规范 config**（2502 B）：词表/音色/teacher；测试与 CI 的 config 来源（`data/config_zh.json` 仍是训练期生成的工作副本） | ✅ |
| `reference/paradee_zh_en_feasibility_v2.md` | 方案主文档（唯一"为什么 + 细节"来源） | ✅ |
| `reference/research/*.md` | 证据：索引见 [research/README.md](reference/research/README.md)（每条一句话结论 + 关键数字 + 复现入口；M0/M1/G0/静默通过/口径/负结果/读音/音色/链路解剖/收益上界…） | ✅ |
| `reference/paradee_zh_en_distillation_plan.md` | 旧方案（历史，勘误见方案 §14） | ✅ |
| `scripts/` | 自研代码（清单见 §5.0） | ✅ |
| `baseline/` | v1.x 只读基准（manifest + 哈希 + 替换规则） | ✅ |
| `vendor/paradee/` | 上游 clone（不改上游代码，改动放 `scripts/` 或 patch 文件） | ❌ |
| `hf/` | 教师 config + `paradee13/`（v1.3 两半权重）；`hf/qwen3tts/` 只作备用 | ❌ |
| `.tmp/bench/` | 可行性实测脚本（证据可复现）；`.tmp/logs/` 运行日志 | ❌ |
| `data/` | `sents/`（句源）、`config_zh.json`（**唯一真源**）、`vocab_map.json`、`teacher/`（归并后分片）、`teacher_raw/`（并行临时 shard） | ❌ |
| `checkpoints/` | 训练产物（`text_s+mlp_zh_en/`、`vh_zh_en{,_gan}/`、`baseline_v1.0/`） | ❌ |
| `models/paradee_zh_en/` + `models/eval/` | 交付 ONNX + config；评测权重（Paraformer 234 MB、CAM++ 28 MB、UTMOS 411 MB） | ❌ |
| `out/` | `eval/{g1,g2,g3,g2_tt,g2_r2,g2_sf}/`、`listen/`、`reports/`、`voice_screen*/` | ❌ |
| `.tmp/logs/` | `chain.log`（归并→G0b→M3）/ `g1_then_m4.log` / `m3_train.log` / `m4_stage*.log` / `r2_full.log` | ❌ |

<a id="env"></a>
## 4. 环境

```bash
# 训练环境（已就绪；重建见 README「重建环境」）
vendor/paradee/training/.venv/bin/python     # torch 2.14.0 / kokoro 0.9.4 / misaki 0.9.4 / transformers 5.17
```

| 事项 | 事实 | 处理 |
|---|---|---|
| **`HF_ENDPOINT=https://hf-mirror.com`** 写在 `~/.zshrc` | `huggingface_hub>=1.x` 的 `snapshot_download()` 会报 `FileMetadataError` | 跑训练前 `export HF_HUB_OFFLINE=1`（教师权重已在本地缓存）；新权重用 `curl` 落本地再传路径 |
| **misaki 的 spacy 自动下载** | 会装进 `$CONDA_PREFIX`（miniconda3）而非 venv → en G2P 报 `E050` | 已手动装进 venv（README 命令） |
| **espeak-ng** | 系统未装；`espeakng-loader` wheel 自带 dylib | `import kokoro` 强依赖它；不要误以为纯中文就可以不装 |
| **torch 版本** | 锁定 2.14.0（发布 ONNX 用 2.14.1 导出，仅文件头差异） | 不要随手升级；`uv run --no-sync` 可临时绕过 |
| **MPS** | 可用（complex64 stft/istft/polar OK），**float64 不支持** | `vhead` 的 `sine_bank` 已 `.cpu().double()`，勿改 |
| **Paradee v1.3 两半权重** | `hf/paradee13/{text_side.pt,decoder.pt,config.json}` | 丢失后：`hf download sahilmahendrakar/Paradee-8M-v1.3 config.json pytorch/text_side.pt pytorch/decoder.pt --local-dir hf/paradee13` |

<a id="scripts"></a>
## 5. 脚本清单与常用命令

<a id="scripts-list"></a>
### 5.0 `scripts/` 一览（全部从**仓库根**启动，`export HF_HUB_OFFLINE=1`）

| 脚本 | 职责 | 备注 |
|---|---|---|
| `make_configs.py` | 从两份教师 config 生成 `data/config_zh.json` / `config_en.json` / `vocab_map.json` | 幂等，先跑它；`--zh-voice X` 换中文音色 |
| `voices.py` | **音色/风格行/教师仓库的唯一口径**（torch-free）：`voice_spec()` / `teacher_refs()` / `bucket_glob()` / `bucket_lang()` | 换音色后跑 `--selftest`；见 §6.1 |
| `prepare_corpus.py` | 句源：zh 12k / en 8k / cs 4k → `data/sents/*.json` | `--all` 或 `--zh/--en/--cs` |
| `gen_teacher_multi.py` | 教师合成 → 分片；OOV 断言 + 按音素切句 + 断点续跑；文本先过 `normalize_text(text, <桶语言>)`（**非 zh 桶必须原样**）| 唯一允许的语料合成器；**没有** `--reading-rev` 开关（R8 关闭，别再找）|
| `merge_teacher_shards.py` | 并行进程的局部 shard → `data/teacher/<bucket>_<voice>/` 全局连续编号 | 合成后必跑 |
| `run_m2_corpus.sh` | M2 驱动：4 进程 × 2 线程，按音频时长均衡 | 后台跑 ≈3.7 h |
| `run_m2_voice.sh` | M2 换音色驱动：`bash scripts/run_m2_voice.sh zf_002`，重做 zh + cs 两桶并等 en 桶 | 契约同 `m2_driver.log` 的 `done ` 行 |
| `watch_m3.sh` | **自动续跑看门狗**：M3/链意外死亡时从最近 checkpoint 自动重启（最多 6 次），完成即退出 | 训练期挂着；日志 `.tmp/logs/watch_m3.log` |
| `hotstart.py` | 热启动加载器 + 自检（模块，无 argparse） | 训练脚本 import 它 |
| `train_text.py` | 文本端训练（多音色/多桶/热启动/`--probe-voices`/`--assert-style-grads`/`--eval-only`/`--eval-no-audio`）；**`--f0-loss hz|cents`**（cents = 浊音帧上按音分算 + 其余帧保留旧 Hz 项）、**`--f0-weight`**、**`--train-only f0`**（只训 F0/N 块 0.88M/4.23M，探针用）、**`--f0-onset-weight W` + `--f0-onset-frames K`**（每个 token 的前 K 个 F0 帧权重变 `1+W`，默认 0 = 交付配方逐位不变；动机：L0-v2 判三声只看前 25 %（≈2/8 帧），而 L1 平均让这些帧只占 ~25 % 权重 → 模型在锚点上欠拟合）。默认 = 交付配方，逐位不变 | 主训练；F0 目标改动前先看 [f0-contour-fidelity §7](reference/research/f0-contour-fidelity.md) |
| `train_vhead.py` | vhead 训练（同上 + GAN/`--fine-stft`/`--harm-weight`/`--mod-weight`/`--feat-ckpt`；`--lr-restart/--lr-kick/--lr-hold/--lr-decay` 绕开全局余弦做热重启） | 主训练 |
| `voice_ab.py` | 音色 A/B 客观指标（字/秒、F0、jitter、正文裁剪） | 换音色时先跑；数字权威 → [voice-selection](reference/research/voice-selection.md) |
| `asr_zh_cer.py` | 中文 CER（sherpa-onnx Paraformer-zh，**用 conda ai 环境跑**） | `~/miniconda3/envs/ai/bin/python` |
| `utmos_score.py` | UTMOS22 ONNX 打分（训练 venv 即可） | 中文只做相对比较 |
| `listen_pack.py` | 试听包（`--manifest` 取报告实测那批对 / `--pairs` 兼容嵌套目录；空包直接 `SystemExit`） | 每个门都产出音频 |
| `corpus_gate.py` | **G0b**：行数/时长/磁盘/字段契约/字每秒/音素长度/OOV/voice 归属一把过 | M2 收尾必跑 |
| `spk_sim.py` | CAM++ 说话人相似度 + **自相似基线**（conda `ai` 环境） | 必须报相对值 |
| `whisper_cs.py` | 混读：Whisper 转写 + 中文 CER + **英文词召回**（conda `ai` 环境） | 含 t2s；G3 的 cs CER 5.41% 是这个仪器 |
| `tone_check.py` | 声调：F0 轮廓斜率方向一致率 + 轮廓相关（ASR 测不出声调）；`--new-semantics` 改窗口 | 三套口径一起报，见 [caveats §1](reference/research/measurement-caveats.md) |
| `save_hotstart_pair.py` | 用热启动两半造 2 音色 checkpoint，用于**训练前**验证导出链路 | M1.4 去风险 |
| `export_paradee_zh_en.py` | 导出 fp32 + int8 ONNX（`durations` 为显式第二输出；加载前断言音色顺序） | M6 |
| `run_g3_eval.sh` | **G3 一条命令**：评测集 → 全指标（DTW/CER/UTMOS/CAM++/混读/声调）→ 试听包 → PASS/FAIL 判定 | `N=100` 可缩规模；`SET=` 换目录 |
| `verify_artifact.sh` | **交付验收一条命令**：体积门 ≤9 MB → G4 金句 → G4 G2P → **中文 CER** → UTMOS → RTF（1T ≥25× + 2T ≥40×） | `ONNX=` 指向任意产物；RTF 必须空载测 |
| `run_m6_export.sh` | **M6 一把过**：导出到 staging → 体积门 → G4 金句 → G4 G2P → RTF；全过才 `mv` 上位 | 交付用；`NO_INT8=1` 只出 fp32 |
| `paradee_zh.py` | 纯 onnxruntime 中英运行时（中文 G2P + en_callable + OOV 断言 + 时间戳）；含 `normalize_text(text, lang)`（货币/千分位/ISO 日期/**符号·电话号·工单号·区间·时刻**；**按音色语言门控，非 zh 原样返回**）与句级流式 `stream()`（首包 645→121 ms）；`PARADEE_ZH_READING_REV=1` 开读音修订（模块，无 argparse） | 部署 |
| `make_eval_set.py` | 用 held-out 句合成 student/teacher 对 + `manifest.jsonl`（`--dec teacher` 走底噪，`--dec CKPT` 走 G2/G3）；**`--f0-only` 只落精确 F0 曲线**（不加载解码器、不合成音频：F0/N 是两半的输入，所以 F0 轮廓线与解码器无关 → 600 对 ≈2 min CPU） | 每个门先跑它；判 F0 轮廓用它 |
| `eval_report.py` | 一把跑完 DTW/CER/UTMOS/CAM++/Whisper-混读/声调，输出 `report.md` + 逐项 PASS/FAIL | G1/G2/G3 验收 |
| `run_g1_then_m4.sh` | 看门狗：M3 结束 → G1 报告 → M4（vhead 两阶段）+ G2 报告 | 无人值守主链 |
| `run_m4_vhead.sh` | M4 stage 1：20k 谱损失，前置检查空闲内存 ≥14 GB | vhead |
| `run_m4_stage2.sh` | M4 stage 2：GAN 微调，步数是参数（上游 10k 在本机要 10 h） | `STEPS=3000` |
| `run_m4_student_feat.sh` | **M4 stage 3**：vhead 改吃文本端自己预测的特征（`--feat-ckpt`） | **已 REJECT**，见 [ROADMAP §3](ROADMAP.md) 实验线 + [stage3 证据](reference/research/stage3-cascade-experiment.md) |
| `g2p_consistency.py` | **G4 端侧 G2P 一致性门**：训练期 KPipeline vs 部署期运行时逐字符比对；`--reading-rev` 让两条路径都带读音修订 | 已 PASS（n=100） |
| `plot_training.py` | 训练看板：解析 stdout → `out/reports/dashboard/index.html`，`--watch 300` 实时刷新 | 看曲线 |
| `golden_check.py` + `golden_zh_en.json` | **G4 金句回归**：**34 句**（中/英/混读/数字/多音字/儿化/**小数·货币·ISO日期**/英文 `$`·区间）× G2P 一致性 + 空音频/电平/时长 + 逐音色必须是不同音频；`--with-asr` 加 CER/召回 | 每次导出必跑；训练期与部署期两侧都过 `normalize_text(text, lang)` |
| `zh_seg.py` | 中文分词韵律：`merge_single_syllable_runs()`（P3 用；模块，无 argparse） | 结论=不启用，见 [data-eval §G](reference/research/data-eval.md) |
| `cs_cer_split.py` | **CER 按书写系统拆分**：汉字部分 / 拉丁部分 / 整体，逐桶逐臂；torch-free + `--self-test` | 混读归因，见 [why-cs-beats-teacher](reference/research/why-cs-beats-teacher.md) |
| `check_teacher.py` | 教师侧自检：音色/仓库/lang_code/OOV 是否与 config 一致 | 换音色后先跑 |
| `run_m2_m3_chain.sh` | M2 收尾链：归并 → G0b → M3（**契约：`m2_driver.log` 必须有以 `done ` 开头的行**） | 无人值守 |
| `run_v11_chain.sh` | **换音色一条命令**：配置切换 → 重做 zh/cs 语料 → G0b×3 → 文本端 8k → 解码器 20k+GAN 3k → G3 报告（全部 `TAG` 命名空间，不碰 v1.0 产物） | `ALLOW_CONFIG_SWITCH=1 bash scripts/run_v11_chain.sh`；有别的训练器在跑会拒绝启动；每阶段断言 checkpoint step；状态行 `v11_status.txt` |
| `run_g2_report.sh` | **G2 一条命令**：评测集 → 全指标 → 试听包；`DEC=` / `SET=` / `TRAINLOG=` / `LISTEN=` 可覆盖 | 每次换解码器都跑 |
| `run_stage3_accept.sh` | **stage 3 一把验收**：RTF → G2 重测 → 前后对比 → 四条预注册规则 → 通过才导出 | 已判 REJECT |
| `compare_reports.py` | 两次 `eval_report` 的 before/after/verdict 表（带指标方向） | `--a/--b` 指两个 eval 目录 |
| `rtf_bench.py` | **RTF 线程扫描 + 算子级 profile**；机器不空闲时拒测（`--force` 才继续） | 门禁口径用它的输出 |
| `run_halfswap_eval.sh` | **R1 对调实验**：教师文本端特征 + 我们的解码器，跑同一套 G2 指标 | 判据带写在文件头，见 [optimization-plan §4](reference/research/optimization-plan.md) |
| `run_r2_gan_feat.sh` | **实验 R2 一把过**：从 v1.0 解码器热启动 + `--feat-ckpt` + 1500 步 GAN，跑完自动 G2 + 四条预注册规则 | **已 REJECT**，见 §8.2 |
| `g2p_patch.py` | 中文 G2P 的**读音变体实验件**：把读音上下文放宽到一个标点分句，`/` 边界/长度/标点位置逐字不变（`--selftest` 契约断言） | 只作重建语料零件，**不进训练/部署**；见 §8.3 |
| `g2p_reading.py` | **R8 读音修订层**：修 pypinyin 单字 `为` 默认 wei4 → wei2，保住 wèi 短语；`--selftest` 断言结构逐字不变 | 默认关闭；`PARADEE_ZH_READING_REV=1` 打开；**R8 线已关闭**，见 [reading-prize](reference/research/reading-prize.md) |
| `g2p_b1.py` | **B1 读音层（v1.1.1 交付件）**：`tone_sandhi` 过度中和 + 4 个 A 级单字 POS 默认 + 18 条短语补丁；`--selftest` 报**双口径**准确率（可归属 490/515 = 95.15 %，全量 490/518 = 94.59 %） | 默认关闭；`PARADEE_B1=1` **且必须同时** `PARADEE_ZH_READING_REV=1`（一个开关两侧同源）；见 [v111-release](reference/research/v111-release.md) |
| `seg_ab.py` | **P3 判定器**：音素原样 vs 合并单音节连续段两臂，六类门 + 预注册阈值 → `DECISION`；出 `montage_pairs.wav` | `--self-test` 零重依赖；结论=DISABLE |
| `build_space.py` | **静态 Space 组装/上传**：调 `build_web_demo.py --gzip --prune-raw` 产出只含 `.gz` 的载荷（20.07 MB / 21 文件），断言必需文件/无裸副本/无 junk/< 25 MB + **卡片 front matter 必须含 COEP/COOP/CORP 三条 header、`app.js` 必须含 `crossOriginIsolated` 回退、卡片必须声明 `models:` 关联**（少了模型页的 "Spaces using this model" 面板就不出现，且不报错）；`--upload` 先 `repo_info` 再 `HfApi.upload_folder`（CLI 的 `repo create --exist-ok`/`upload --repo-type space` 对**已存在**的静态 Space 仍 402） | 发布浏览器 demo 时用；**少 CORP ⇒ 在 `huggingface.co/spaces` 里空白**（直接开却正常），见 hf-space-feasibility §7.6 |
| `build_modelscope_release.py` | **ModelScope 模型库组装/上传**：仅保留 v3.2.0 当前交付（61 文件 / 42.32 MB），卡片源 `release/modelscope/README.md`；断言卡片 `SHA256=` 与模型一致、无旧权重 / ONNX / 旧样本、README 相对链接可达；`--upload` 用 `HubApi` 自动建/更新公共模型 | 发布 ModelScope 模型时用；需 `modelscope login` 或 `MODELSCOPE_API_TOKEN` |
| `build_modelscope_studio.py` | **ModelScope 创空间 Static 构建/推送**：复用 `build_v3_space.build()` 后换 `release/modelscope/studio/README.md`，校验 `models: greener/shuo-tts` 等创空间卡片字段；`--upload` 用 git-lfs 推送到 `greener/shuo-tts-demo` 的 `master` | 发布 ModelScope Demo 时用；创空间需为 Static SDK |
| `freeze_baseline.py` | **基准冻结工具（schema 3）**：`--freeze`（拒绝覆盖、`cp -c` clone、逐文件 sha256、抽指标快照）/ `--verify`（重算哈希，含 `runtime[]` 与 `weights_identical_to` 自洽检查）/ `--selftest`（**14 项**）；**`--weights-identical-to <旧版本>`** 在拷贝前断言 onnx+config 与旧基准逐字节相同（运行时-only 发布用）；**`--include PATH`** 把交付运行时字节登记进 `runtime[]` | 换基准必用，**不要手写 manifest**，见 [baseline/README](baseline/README.md) 与 [v122-baseline](reference/research/v122-baseline.md) |

> `scripts/corpus_build/`（**子目录，不是单文件脚本**）：语料版本谱系 v3→v7b 的构建器 + 各自 K0 闸 + L0-v2 判官闭包，
> **只为复现，不参与训练/交付管线**。`CORPUS_DST=<临时目录>` 可试跑而不覆盖真实语料（默认路径会覆盖）。
> 从该目录重建的 shard 与历史产物**逐字节相同**（v3/v4/v5/v6 已实测）。见 [corpus_build/README](scripts/corpus_build/README.md) 与 [谱系表](reference/research/tone-repair-v3.md)。

### 5.1 命令

```bash
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python

# 0) 配置（幂等）
$PY scripts/make_configs.py

# 1) 句源
$PY scripts/prepare_corpus.py --all

# 2) 语料（M2；4 进程 × 2 线程，断点续跑）
bash scripts/run_m2_corpus.sh                 # 加 --dry-run 只做 G2P/OOV/长度统计
$PY scripts/merge_teacher_shards.py --raw data/teacher_raw --out data/teacher

# 3) 文本端（热启动 + 双音色；G0/G1 必带两个断言开关）
$PY scripts/train_text.py s+mlp --steps 8000 --bs 32 \
    --voices "$($PY scripts/voices.py | awk '/^--voices/{print $2}')" \
    --init-hot hf/paradee13/text_side.pt \
    --probe-voices --assert-style-grads --tag _zh_en

# 4) vhead（热启动 + GAN）
$PY scripts/train_vhead.py --head v2 --dim 160 --blocks 4 --fine-stft \
    --harm-weight 2 --mod-weight 5 \
    --voices "$($PY scripts/voices.py | awk '/^--voices/{print $2}')" \
    --init-hot hf/paradee13/decoder.pt --steps 20000 --tag _zh_en

# 5) 试听 / 评测
$PY scripts/listen_pack.py --pairs checkpoints/text_s+mlp_zh_en --out out/listen/g1
~/miniconda3/envs/ai/bin/python scripts/asr_zh_cer.py --manifest M.jsonl --out R.json
$PY scripts/utmos_score.py --manifest M.jsonl --out U.json
```

### 5.2 评测迭代：按症状选旋钮（每轮只动一处，否则学不到因果）

| 症状（先看哪项） | 首选旋钮 | 备选 | 代价 |
|---|---|---|---|
| 中文 CER 偏高、字堵在一起 | `zh_seg.merge_single_syllable_runs()` A/B（P3，`seg_ab.py` 判定） | 分词再切细 / 语料加长句 | 半天 |
| 声调错误率 >3%（`tone_zh`） | 文本端多训 2–4k 步 + 提高 `l_f0` 权重 | 语料拼音标注精度 | 1–2 h |
| 英文 WER 回退（相对教师 +2 pp 外） | vhead 谱损失多训一阶段（不加 GAN） | 检查 en 桶是否被 zh 挤压（分桶 bs 配比） | 2–3 h |
| 混读英文词召回低 | 检查 `en_callable`（#4）+ cs 桶术语密度 | 语料补 cs 句 | 1–2 h |
| UTMOS 低但 CER 好 | **对抗续训**（已实测：GAN 1k→3k 让 zh +0.068、cs +0.045，[adversarial-budget](reference/research/adversarial-budget.md)）；`--mel-weight` 保持 3 | 教师自身上界 zh 3.94 / en 4.52（`zf_002` 时期；`zf_001` 时期教师 zh 是 3.54，勿混），学生**不可能超过** | 1–2 h |

**停止规则**：门全过即停；或连续两轮改动后某项改善 <2%（边际收益耗尽）→ 记为已知上限，预算给交付收口。
**不要**为了追教师上界反复加训；**不要**重复 stage 3 / 实验 R2 的形状（解码器短程再训已两次证否）。

<a id="pitfalls"></a>
## 6. 已知坑（按踩坑频率排序）

### 6.1 通用坑

| 坑 | 现象 | 解法 |
|---|---|---|
| **从 `/tmp` 跑脚本** | `import h2` 被 `/tmp/h2.py` 顶替 → `httpcore`/`huggingface_hub` 崩 | 临时脚本一律放 `.tmp/bench/`，不要在 `/tmp` 里 `python x.py` |
| **`.tmp/bench/<子目录>/x.sh` 里的 `cd "$(dirname "$0")/../.."`** | 少一层就停在 `.tmp/` 里：相对路径全部错位，症状是"`data/config_v11.json` missing" 或文件写到 `.tmp/.tmp/`；`set -u` 不会拦住它（同夜踩了两次） | 用 **`../../..`**（`v2` 是三级），并在 cd 后加 `[ -d scripts ] && [ -d data ] || exit 1` 守卫（`night_chain.sh` 就是靠这行立刻暴露的）|
| `train_vhead.py --shards` 默认 **8** | 只训 4,000 句，白跑 | 显式 `--shards 999`（自研版已改默认） |
| `--mel-weight` 默认 **45** | UTMOS 卡 3.0、机器人声 | 显式 `--mel-weight 3`（自研版已改默认） |
| `gen_teacher.py` 写死 mps/lang/voice | 无法多语料 | 用 `gen_teacher_multi.py` |
| `d` 张量落盘但从不被读 | 语料虚胖 ~19% | 自研生成器不落 `d` |
| `onnx_eval.py` 缺 `voice` 入参 | v1.2/v1.3 ONNX 直接报错 | 补 `"voice": np.array([vi], np.int64)` |
| `wer.py` 归一化 `[a-z0-9 ]` | 中文被抹成空串，CER=0/NaN | 用 `asr_zh_cer.py` 的 `norm_zh()` |
| 整段解码做中文 CER | CER 20.5%（真实 3.2%） | 一句一个 wav |
| `tts.py` 依赖内部张量名 `/Clip_output_0` | `with_timestamps` 静默失效 | 导出图保持该节点名 |
| 音色行顺序与导出顺序不一致 | 串语种 | 约束 #7 |
| **`torchaudio.functional.detect_pitch_frequency`** | torchaudio 2.11 对任意长度都崩（内部 `unfold` 尺寸断言） | 用 `voice_ab.py` 的 numpy 自相关跟踪（含倍频抑制） |
| **`--out ../xxx` 写成相对父目录** | shard 落到仓库外 | `--out` 用 `data/...` 形式；合成后检查 `ls data/teacher_raw` |
| **think "热启动就能出中文试听"** | v1.3 解码器对中文 phonemes 输出"英语腔"，CER>100% | M4 必须真训 head；试听只在 M4 后才有意义 |
| **以为交付 ONNX 输出可逐字节复现** | 图里有 `RandomNormalLike`：同一音素串连调两次 `max\|Δw\|≈0.12` | 任何音频 A/B 先测「重复调用噪声地板」；torch 侧靠 `manual_seed` |
| **`--lr` 调不动学习率** | 全局余弦按**绝对步/绝对预算**归一化（`train_vhead.py:333`）：`step==--steps` 时 **lr 恰好 0**。所以 resume 一个**已跑完**的 run 再传 `--lr 1e-3` 只得到 **3.4e-5 并继续衰减到 0**——`load_state_dict` 不是原因，每步的 `lr = A.lr*sched(step)` 才是。后果：v1.0 交付点与 3k→6k 延长段**都落在 lr→0 的尾巴上**（延长段 ≤1e-4、末 1000 步 ≤1.3e-5），「加预算无收益」曾被误读成「饱和」 | 热重启用 `--lr-restart`（锚定 resume 步）+ 启动日志 `LR_RESTART_SCHEDULE`，进度行有 `lr`；判点只比**同样退火到 0 的端点**。见 [plateau §8](reference/research/plateau-vs-local-minimum.md#schedule-audit) |
| **读音修订层应用时机** | 在 `ZHG2P` 构造**之前**打补丁会被 `large_pinyin.load()` 覆盖（`为着`/`更为` 仍错） | 必须在 G2P 构造**之后**应用，见 `g2p_reading.py`；且必须过 Tier 1 A/B |
| **`--eval-only` 忘了 `--tag _zh_en`** | 加载未训练 hotstart，读出 200+ Hz、`dur_delta` 54 s | 永远带 `--tag _zh_en` |
| **语料 F0 是 40 fps、npz F0 是 80 fps** | 语料 shard 里 `f0_curve(row)` 是**每 mel 帧 1 个样本**（40 fps）；`make_eval_set --f0-only` 落盘的 `f0_student` 是**每 mel 帧 2 个样本**（80 fps）。把两者混用会取到**错位一半**的片段：实测同一晚踩了三次（`k0_t4` 把 80fps 曲线喂给 40fps 的 span ⇒ 选错音节；T4 语料剂量被读成 212 c 虚高 12×；把语料当 80fps 用 ⇒ 误判"52 % 音节没有 F0 监督"） | 从语料读：`seg = f0[s:e]`；从 npz 读：`seg = f0[2*s:2*e]`。**写任何 F0 对齐代码时先打印 `len(f0)` 与 `sum(pred_dur)` 的关系并断言**（1:1 还是 2:1） |
| **`eval_report.py` 忘了 `--text-ckpt`** | tone 分支**只在传了 `--text-ckpt` 时才会跑**，没传就**不出声地跳过**（`tone_zh: None`），G3 门把它记成 `MISSING → FAIL` —— 不是静默通过，但白跑一遍 ASR/UTMOS（25 min）。实测 2026-11-17 v1.2 发版时踩到 | 跑 G3 一律带 `--text-ckpt checkpoints/text_s+mlp<TAG>/last.pt`；补跑用 **`--reuse --text-ckpt ...`**（只重算 tone/DTW，≈4 min） |
| **`--skip` 省时间会留下空白列** | 空臂链为省 18 min 带 `--skip whisper,tone,dtw`，而 L0-v2 判官只判**曲线侧**（`--f0-dir`）⇒ **音频侧**声调读数直接没有数，事后容易被当成「没差异」。实测 2026-11-17 18:10（空臂 rep1 的音频侧 `t_noise` 因此是空白） | 任何 skip 都要在实验卡里写清「这让哪一列变成空白」；要那一列就单独补跑 **`--reuse --skip whisper,spk,utmos,cer,dtw`**（只跑 tone） |
| **`--f0` 写成重复 flag 触发 KeyError** | `judge_sensitivity.py` 显式要 `--f0 "a=...,b=..."`（逗号串），而重复传两次 `--f0 a --f0 b` 会让 argparse 只留最后一个 ⇒ `KeyError: 'v11'`，`sens.json` 没落盘。实测 2026-11-17 T4（`t4_probe.sh:219-222` 与工具不匹配），2026-11-18 09:59 直跑修好 | 调用 sensitivity 一律单 `--f0 "a=dir1,b=dir2"`；已跑完的探针脚本不回填改，补跑一次原命令即可 |
| **`git commit -m "..."` 里写反引号或 Markdown** | bash 先做**命令替换**：串里的 `` `--skip` ``、`` `foo` `` 会被当命令执行，提交信息**凭空少词**，而 commit 仍然成功（退出码 0）。实测 2026-11-17 18:40（`9e74418` 首版消息里「--skip 省时间」变成「 省时间」），靠 `git log -1 --format=%B` 才发现；同类：中文串里的 ASCII `"` 会让 python 补丁直接 `SyntaxError` | 长 message 一律**写文件再 `git commit -F file`**；提交后**回读** `git log -1 --format=%B`。body 里要示例代码就用「」或全角引号 |
| **改正在运行的 shell 脚本** | bash 按**字节偏移**增量读取脚本：运行中在文件前部插入/删除行，偏移会错位 ⇒ 脚本**从错误位置继续执行**。实测 2026-11-17：给正在跑的 `export_v7_candidate.sh` 补 7 行断言，第 3–4 步被**重跑一遍**，且新一轮里变量是空的 ⇒ `verify_artifact.sh` 的 `ONNX` 空值退回默认 `models/paradee_zh_en/`（把 v1.0 又验了一遍），并 `rm -rf` 重渲了 G3 评测集，白跑半小时 | **改脚本前先 `pgrep -f <脚本名>`**；要改就停掉→改→重启。长流程拆成"生成"与"校验"两个脚本，只改校验那个 |

### 6.2 门禁工程原则（"静默通过"防御，已修，务必保持）

换音色照出 6 类**不报错但结论错**的缺陷，逐条沉淀为原则（复现命令见 [silent-pass-audit](reference/research/silent-pass-audit.md)）：

1. 声音相关的默认值集中到 `scripts/voices.py` 从 config 推导——写死的音色/行号一定会串位（`make_eval_set` 曾把 cs 桶按英文教师渲染）。
2. 子进程返回码是证据的一部分：`run()` 的返回码不许丢弃（曾让 G3 不测声调也打印 PASS）。
3. 缺数据必须判 FAIL，不能 `skipped` 后 `all_pass` 不变（G4 曾缺唯一落盘证据仍 exit 0）。
4. 断言放在能最早失败的位置（导出脚本在**加载模型之前**断言音色顺序）。
5. 试听包必须在报告同一步用 `--manifest` 生成；空包直接 `SystemExit`（`out/listen/g2` 曾是 0 文件却打印成功）。
6. **脚本打印/删除的每个路径，下一行前必须 `ls` 得到**（`checkpoints/vh_$TAG` 的 `vh__zh_en` 删除一直是空操作）。
7. 判决类脚本先落文件再 `tee`：`... | tee` 的退出码来自 `tee`，崩溃会被读成 APPROVE。

**保持原则**：门禁必须能区分"通过"和"没测"；默认值就是契约；断言放最早处；脚本打印的路径必须真实存在。

<a id="state-rate-gate"></a>
### 6.3 语速门（G0b）的正确口径：判分布，不判每一行

合法语料必有分布：cs 是按 1/2/3 英文术语分层的混读语料，4000 行里 1465 行低于旧的 3.2 下界但语料没问题。
G0b 判 **p5/p95 是否落在分桶带内**：zh 实测 p5/p50/p95 = 3.87/4.32/4.75（带 3.60–5.00）、cs = 2.83/3.32/3.80（带 2.60–4.20）；
行级越界只作 `note`。数值权威：`out/reports/g0b.json`；实现：`corpus_gate.py` 的 `RATE_BAND`。

<a id="gates-power"></a>
### 6.4 判决器的三值语义 + 两条门（2026-11-17 定；**改评测口径前先读这节**）

1. **判决器必须三值：`PASS` / `FAIL` / **没测**（`None` → `INCOMPLETE`）**。
   把"没测"折成"失败"会**凭空造出负结果**——v7 的首判 `NOT_WIN` 就是这么来的（`--f0` 传成逗号串 → 音频侧没跑 → 脚本判 `False`）。
   把"没测"折成"通过"同样禁止（AGENTS §6.2-3）。**判决 JSON 必须有 `missing`/`why` 字段，缺输入永不放行。**
2. **两条门并存，用途不同**：
   - **增益门**（superiority）：`Δ ≥ +0.011 且 CI_lo > 0` ⇒ 判"这条改动值不值得交付"。
     ⚠️ **n=200 时它的功效只有 0.18–0.52**（逐臂 sd 0.13–0.16）⇒ **`NOT_WIN` 只许读成"没证明"，不许读成"证明没有"**。
   - **劣化门**（non-inferiority）：`CI_lo > −δ`，**默认 δ = 0.030**（≈2.7× 地板；δ=0.030 需 n≈196/桶 ⇒ 现有协议不用改）。
     δ 越小越严：δ=0.020 需 n≈442、δ=0.011 需 n≈1460。**改 δ = 改声称的严谨度，不改实验**（同一批数据重算）。
   - **不要**用"CI 上界 ≤ +0.011"这种反置门（等价性检验，样本量≈2 倍）。
3. **n=200 的分辨率事实**：sd≈0.14 ⇒ CI 半宽 ≈0.020、MDE(80 %) ≈0.028。所以"CI 含 0"**不能**当"没变"的证据；
   要判 +0.011 级别的效应需 ≈1400 句/桶（工具 `.tmp/bench/lever2/extend_eval.sh`，`MODE=merge` 可零成本复算旧读数）。
   证据 [eval-power-protocol](reference/research/eval-power-protocol.md)。

<a id="docs-discipline"></a>
## 7. 文档纪律（docs-first）

1. **每个阶段结束**必须：更新 [ROADMAP.md](ROADMAP.md) 状态/验收门 → 追加 [CHANGELOG.md](CHANGELOG.md) 的 **`[Unreleased]`** 一条 → 证据写进 `reference/research/` → **立即 commit，再进下一阶段**。阶段没写文档/没 commit = 阶段没结束。（CHANGELOG 按**版本**分节：交付之后的改动全在 `[Unreleased]`，发版时才切成新版本号。）
2. **新结论**写进 `reference/research/`（追加小节，保留历史结论；若推翻，在 CHANGELOG 记 `Fixed` 并注明）。
3. **方案主文档不轻易改**；确需变更决策时，改 [ROADMAP.md](ROADMAP.md) 的「关键决策」并在此留痕，而不是散落各处。
4. **commit**：`<type>: <scope> - <summary>`，type ∈ `docs|feat|fix|data|eval|chore`；一次 commit 只做一件事；提交前 `git status` 确认没带进 `data/ checkpoints/ hf/ vendor/ models/ out/`。
5. **证据可复现**：任何实测数字必须能指向一个脚本（`.tmp/bench/` 或 `scripts/`）。
6. **文档语言策略（2026-12-01 起）**：面向第一次来的用户的文档**默认英文**（`README.md` / `docs/en/*` / `CONTRIBUTING.md` / `release/README.md` / `CODE_OF_CONDUCT.md` / `SUPPORT.md`）；中文对应件用 `.zh-CN.md` 后缀（`README.zh-CN.md` / `CONTRIBUTING.zh-CN.md`）或 `docs/zh-CN/`（`deployment.md`），并在英文件里互链。内部工程文档（ROADMAP / AGENTS / CHANGELOG / `reference/`）**保持中文**、只链接不复制。新增或改名的用户文档必须同步 `docs/README.md` 与 `scripts/check_doc_links.py`，由 `scripts/check_docs_i18n.py` 在 CI 验（它是唯一的默认语言门）。

<a id="agent-hygiene"></a>
### 7.6 Subagent 上下文卫生（2026-11-16 起；**2026-11-17 已废止"自报 ctx%"**）

子 agent 会满，但**"满了"这件事不能靠 agent 自己报**。规则：

1. **禁止自报上下文百分比**。任何人（含 root）都不许在回话里写自己估的 `ctx≈N%`。
   实测反例（2026-11-17）：`deck-r18` 自报 **88 %**，用户在 DSH 里读到 **30 %**——差近 3 倍，而且它据此**提前收尾**，
   等于用一个编出来的数当停工依据。**编数比不报更糟**：它会把"还能干活"读成"必须交接"。
2. **唯一有效读数 = DSH 界面显示的上下文用量**，由**用户**转述；root 与子 agent 都读不到真实值。
   用户没提 = 未知，**不要写**（写 `ctx≈?` 也不构成依据）。
3. **交接由任务边界驱动，不由百分比驱动**：每次派活只给**一个可交付物**（一轮 deck 同步 / 一条实验线的 K0 / 一份调研），
   **无论上下文多少，任务收尾都要写 `HANDOFF.md`**——这样即便某个 agent 半路真被截断，损失也只有一个任务的中间步骤。
4. 交接文件必须能让"没看过这个会话的人"直接接手：含**结论 / 数字 / 文件路径 / 复现命令 / 未完成与风险**。
5. 需要长会话时，优先**换新 agent + HANDOFF 接手**（每轮 deck 一个新 agent 就是这个用法），不让单个 agent 跑到底。
6. **用户报出 DSH 占用偏高时**，root 立即让对应 agent 写 HANDOFF 并收尾——这是唯一合法的"按占用收尾"触发方式。
7. 同一 agent 连续失败 3 次（工具或传输故障）**不再复用**，改为新 agent + 交接文件接手。

## 8. 当前状态（只留最近 3 段；更早的在 [CHANGELOG](CHANGELOG.md) 与 `reference/research/`）

**上一个交付（= 权重质量版本）**：**v1.2 已交付并冻结**（2026-11-17 14:30）——`models/paradee_zh_en_v1.2/paradee_int8.onnx` **8.46 MB（8,462,409 B）**（**只换文本端权重**，解码器/音色/前端与 v1.1 相同）：
三声被判成四声 zh **17.90 → 5.79 %**（三档口径同向）、音频侧 2.28 → 0.97 %、zh CER **8.44 %**、CAM++ 0.9445；**这是"读音正确率"版本，不是"更好听"版本**（预注册可听性判据 2–3/8 未达到）。
基准 `baseline/v1.2_manifest.json`（supersedes v1.1.1），**v1.0 / v1.1 / v1.1.1 全部原样保留、禁止原地覆盖**。v1.2.1 的权重就是这一份（见下）。
另两条口径结论已生效：**UTMOS 在臂间不可排序**（±0.05 是全局平移）、**重训方差未测**（训练脚本无种子）⇒ 选型只按「声调 + CER + 耳朵」。
**音质改进线已于 2026-11-17 17:20 用户批准关闭**：**0.02 分档被测成混合结果**（1 好/6 平/1 差，n=8 不给信息），剩余办法的预期幅度 **≤0.05 分**、与这个量级同档；再打一发拿到「可交付的更好听」概率中位 **≈5 %**。重开此线必须先给「预期可听幅度 ≥1.5 倍阈值」的改动 + n=60 的否决式听测（[audibility-thresholds](reference/research/audibility-thresholds.md)）。
**当前发布：v1.2.1（2026-11-25）—— 权重与 v1.2 逐字节相同，只改运行时。** 交付目录 `models/paradee_zh_en_v1.2.1/`（**8.1 MB**：onnx + config + `VERSION.txt` + `SHA256SUMS`）。验收 `verify_artifact` **6/6 PASS**、`freeze_baseline --verify v1.2` **8/8**。
三件运行时改动（证据一律 [runtime-join-tolerance](reference/research/runtime-join-tolerance.md)、[runtime-slimming-acceptance](reference/research/runtime-slimming-acceptance.md)）：
1. **惰性英文前端（A）**（2026-11-20 合并 `080ddcb`）：纯中文峰值 **953 → 567 MB**、算音素 **5.8 → 1.3 s**、音素串**逐字相同**、产物与基准**零改动**；**混读首句多 1.5–3.5 s（启动预热一句即可）**。
2. **接缝 / 句间死气**：只裁每段**内侧边**（第一段的头、最后一段的尾**一个样本都不动** ⇒ 单句输入逐字节不变）⇒ 长句接缝 **810 → 150 ms**、句间 **0.76–0.94 s → 290 ms**、死气 **15.5 → 8.19 %**；被丢弃区间最大帧 **−41.37 dB**、保留样本 **7/7 逐样本相同**；`PARADEE_ZH_JOIN=0` 逐字节回退 v1.2。
3. **前端容错 strict/tolerant**：**strict 仍是默认**（#2 不变，拒绝集合未扩大）；`PARADEE_ZH_TOLERANT=1` 时四段流水（链接 → 规范化 → 不可读字 → 逐字修 OOV），丢弃进 `tts.last_dropped` 并 warn，**绝不静默**。常设门 = `scripts/input_battery.py`（31 条 × 两档 + 24k 语料同一性）。
**当前基准：v1.2.2（2026-12-06 冻结）—— 权重零改动，只是把 12-02 之后的运行时字节登记进基准。** `baseline/v1.2.2_manifest.json`（`supersedes: v1.2.1`、`weights_identical_to: v1.2`、`tool.schema: 3`），`--verify v1.2.2` **PASS 10/10**。⚠️ **`--verify v1.2.1` 按设计 FAIL**（`scripts/paradee_zh.py` 在冻结后被 `43033fc` 有意改过；规则禁止原地改写已冻结 manifest，故 v1.2.1 原样保留、它的红是如实记录）→ [v122-baseline](reference/research/v122-baseline.md)。
**冻结/复核命令**：`--freeze` 带 `--weights-identical-to <旧版本>`（拷贝前断言权重一致）与 `--include scripts/paradee_zh.py`（登记运行时字节）；`--selftest` **14 项**（含「权重不一致必须拒绝」「改 runtime 一字节必须红」）。**不要手写 manifest。**
**已实现但默认关**：多音字表裁剪（**C2**，411,957 → 22,469 条，再省 **195 MB** → 372 MB；语料内读音逐字相同，代价是**语料外新词的多音字退回单字默认**）⇒ 按场景决定。**C1（英文换 espeak）不采用**（改英文读音）。
⚠️ **新口径教训（别再踩）**：**UTMOS 对本栈的"静音时长"单调**（缝隙 159/290/570/800 ms → MOS 2.9086/2.9461/2.9882/3.0079，**r = +0.977**）⇒ 它**奖励死气**；任何"减少死气 / 裁静音"的改动**不能用 UTMOS 判决**，P2「裁静音 = NO-GO」的读数（−0.061）也据此作废。这条改动的判决权 = 物理量（缝隙长度）+ 逐样本"没动语音"证明 + **n=24 否决式耳测**（`out/listen/v121_join/index.html`）。
**仍待做**：讨论/长文场景的进一步产品化（浏览器部署决策已有结论但未落地）、`verify_artifact` 之外的打包自检（`NOTICE` / 依赖锁未进仓库）。
两条读数**已定案（空臂两次都跑完）**：① `d`（两次重训之间的 UTMOS 差，zh）= **0.0003** ⇒ 预注册 **K2（≤0.010）**，**种子抖动比预想小一个数量级**；② **声调侧分辨率 ≈1.2 pp**（rep2−rep1 直接差 1.21 pp；0.64 pp 是对基线的偏差，不是分辨率）——v1.2 的 −12.1 pp 远大于它，稳健。
⚠️ 更正：两个 rep 相对 v1.1 都是 +0.011…+0.012，彼此只差 0.0003 ⇒ **「+0.012」是「再训 2000 步」的系统性上移，不是随机抖动**；「增益门第一条落在抖动里」的说法作废，改成「落在同形状再训的系统性偏移里」（结论不变）。交接快照见 [run-state §17](reference/research/run-state-2026-11-17.md)。
门的实测值一律看 [ROADMAP §4](ROADMAP.md#gates)，本文件不重复。

<a id="state-opt"></a>
### 8.1 综合优化第一夜（2026-11-14 23:44 → 11-15）：三条路封死、一条待复核、一条路跑起来、三个运行时缺陷修掉

- **封死（都有实测，别再走；② 除外 = 待复核）**：① **int8 量化**已到噪声地板（Δ UTMOS zh −0.013 / en +0.002 vs 测量地板 ±0.011，权重相对误差 1.1e−4）→ QAT 判 NO-GO；
  ② **接缝统计正则**（旧 P3）：**未跑（待复核）** —— 原判的「UTMOS −0.04/−0.01、cs CER +1.72 pp」系 **R1 半调换**读数误植（无 `out/eval`、无日志、无 verdict）；
  ③ **读音通道**（含学习式消歧器）全语料上界 **0.15–0.18 pp**、`为` 的**补丁覆盖率 98 %**（1,952/1,985；错误份额 **89.7 %**）、**67 % 的错音结构上够不着**（61/91，`.tmp/bench/g2p_arch/report.md:172`）→ 关闭；
  ④ **DTW 底噪**更正为 **0.12**（原 0.3077 虚高 2.6×）→ DTW 只该当同栈相对量。
- **跑过（原判「已饱和」；11:20 曾因调度审计部分撤回，12:29 由 P-R0 定论）**：**对抗阶段**。同一 300 句逐句配对自举，GAN 1k→3k 让 zh **+0.0677 [CI +0.052,+0.083]（91/9）**、cs **+0.0450**、en 平；
  且增益**集中在最差 25 % 句子**（zh +0.090 vs +0.058，corr −0.17）。依据 [adversarial-budget](reference/research/adversarial-budget.md)。⚠️ **3k→5k 只再涨 +0.011、3k→6k 归零**，但**该延长段的 lr 是 1e-4→0**（末 1000 步 ≤1.3e-5）→ 这**不能**证明饱和，只证明「加在余弦尾巴上的预算无用」；v1.0 链同样在 `step==--steps`（lr=0）处交付，**从未在峰值 lr 上连训超过约 500 步**。TiTL 的 4.37→4.47 主因仍是它改了 stage-1 目标（teacher-in-the-loop 重渲染），不是步数。→ **P-R0 已跑（12:29）：峰值 lr 2e-4 上 700 步让 zh +0.0218、en +0.0116、cs −0.0027（G-B PASS），P-R1/P-R2 双 FAIL，且 400 步内饱和** → 「平台是调度造成的」**被否证**，可动空间 **≈0.02 上限**（G-C 要 0.05）→ **关线**。见 [plateau §9](reference/research/plateau-vs-local-minimum.md#pr0-result)。
- **已修（运行时，零体积零 RTF）**：① `SENT_END` 把 ASCII 小数点当句末 → 数字句 CER **25.47 %→3.44 %**；② `normalize_text()` 修货币符号硬 OOV / 千分位（`268,000人` 原读"二百六十,零八人"）/ ISO 日期（原读"负三负五"），语料生成器同源；
  ③ 句级流式 `stream()`，首包 **645→121 ms**；④ `normalize_text()` 第二轮：**符号（`℃`×÷≈≤≥ 等，`-5℃` 原为硬 OOVError）/电话号/工单号/区间/时刻**。
  金句门 **34 句**、两条 G2P 门全部 PASS（[runtime-contract-audit §11–§12](reference/research/runtime-contract-audit.md)）。
- **2026-11-15 22:40 第五个运行时缺陷（英文侧被中文化）**：`normalize_text()` 不区分语言，而它的每条规则都产出中文字（`元/到/负/点`）→ en 桶 **24/8000 = 0.30 %** 句子被改写（`$ 31 million → 31美元 million`、`2013 - 2015 → 2013到2015`），**v1.0 交付产物的英文音色读这类句子就是错读**。已改成 `normalize_text(text, lang)`（非 zh 原样返回），部署端按**音色语言**、生成器按**桶语言**传参，金句 32→**34**（`en_currency`/`en_range`）锁死；`golden_check` PASS 34 句、`g2p_consistency` PASS。零体积零 RTF、**不需要重训**。见 [runtime-contract-audit §12](reference/research/runtime-contract-audit.md)。
- **新发现**：交付模型**不确定** —— 同句两次调用可差 **0.38 UTMOS**（中位 0.12），成因 `RandomNormalLike`；**均值地板仍只有 ±0.011**，所以"单句听起来更好"不成立，A/B 必须成对多次。
  修法：**已交付（P4，2026-11-15 14:50）**——噪声导出成图输入 + 运行时固定 seed；交付图 4 输入（`input_ids/speed/voice/noise`），同请求逐字节一致。见 [ROADMAP §7.2](ROADMAP.md)。
- **用户 2026-11-15 10:30 已拍板**：① ✅ 走 **stage-1 目标重渲染**（计划见 [stage1-target-rerender-plan](reference/research/stage1-target-rerender-plan.md)，判据写死 P-A~P-E）——⚠️ **2026-11-15 18:15 的 20 句自检已否证「片段级」口径**（前提不成立，见 [titl-stage1-rerender](reference/research/titl-stage1-rerender.md)）；未开跑的是"整句重渲染再裁"池；论文 Table 5：+0.096 = 配方 +0.001 + 谱步 +0.043 + GAN 步 +0.053；② ✅ 做 **P4 确定性推理**（工程价值，非听感）；③ ⏳ 音色 2→6–8 **待拍板**（建议先 +1 音色最小验证；不推翻 D3）。
- **第二波（已估价，ROADMAP §7.2）**：C2 音色（**≈192 B/音色**，瓶颈是语料与训练）；C1 容量再分配（文本↓解码↑）；~~G1+ 对抗 30k~~ **已作废**；P2 静音整形（死气 25.7 %）；H1 难例挖掘。
- **2026-11-15 22:05 用户批准 v1.1 = 主音色换 zf_023**（人耳认定更好，仪器差 +0.006 分不出）：先 **E-V2**（20 min，判冻结网络能否表达），**无论结果都做全网络重训对照组**（≈10.6 h）→ 同类型 A/B 人耳 → PASS 则 v1.1 交付（**v1.0 原样保留**），FAIL 则转 B（加宽 head/trunk）。执行手册 [v11-zf023-plan](reference/research/v11-zf023-plan.md)。**新硬指标：CAM++ 学生 vs 教师目标音色 ≥0.90**（锚：v1.0 对 zf_002 = **0.9495**，`out/eval/g2/spk.json` n=200；只训 style 行 1,500 步只有 **0.7535**，ev2_selftest n=8 → 那条捷径已否证）。

<a id="state-r2"></a>
### 8.2 实验 R2 REJECT（2026-11-14 17:33–18:05；解码器适配学生特征两次都失败）

- 结果（600 句，`out/eval/g2_r2/`，规则在 `run_r2_gan_feat.sh` 文件头）：rule1 DTW **1.0748→1.0982** ❌、
  rule2 UTMOS(en) **4.1975 < 4.20** ❌、rule3 cs CER **10.06→11.22%（+1.16 pp）** ❌、rule4 说话人 1.001–1.004 ✅。
  质量面 UTMOS en 4.37→4.20 / zh 3.72→3.14 / cs 4.05→3.52：GAN 把 stage 3 的崩塌压小一半，**没阻止**。
- **最有价值的负结果**：stage 3（纯谱 6000 步）与 R2（保留 GAN 1500 步）两次独立实验都让 UTMOS 崩、cs CER 与 DTW 变差；
  而两次训练器内 **8 句 `dtw_l1` 都"变好"**（0.7884→0.7426、0.7317）→ **8 句读数与 600 句结论第三次反向**，
  **8 句只能当"没崩"的健康检查，不能当结论**。
- 归因：R1/2×2（解码器 52% / 文本端 48%）说明解码器吃教师特征没问题、吃学生特征被放大 → 问题在两半**相接的特征形态**，
  不在解码器拟合能力。**不要再走这条路**，除非有新证据（先写预注册判据）。
- 顺带修：`$PY - ... | tee` 的退出码来自 tee → 判决块崩溃也打印 `verdict exit=0`（见 §6.2-7）。

<a id="state-r1-g2p"></a>
### 8.3 R1 对调 + 2×2 归因 + 教师分词调研（2026-11-14 15:00–16:45）

- **R1（600 句，无训练）**：教师文本端 + 我们的解码器 → DTW **1.0748→0.8670（−19.3%）**、raw L1 −66.1%、
  时长差 0 ms；cs CER **变差**（10.06→11.78%）→ 混读优势来自「学生文本端 + 我们的解码器」这一对。报告 `out/eval/g2_tt/`。
- **2×2 归因（同一批 150 句）**：TT **0.1195**（底噪；12 句，**待 600 句确认**；旧 0.3077 虚高 2.6×）/ ST **0.8285** / TS **0.8625** / SS **1.0668**；
  只换解码器 **+0.238**、只换文本端 **+0.204**，相加 1.076 而实际 +0.759 → **交互项 −0.32**（按 0.12 底噪重算约 **−0.48**，见 [caveats §6](reference/research/measurement-caveats.md)；两半缺陷重叠，不能当加性分量）。
  **Shapley 解码器 52.2% / 文本端 47.8%**。**已撤回**「解码器占 73%」「对论文只差 11%」（算法错）。
- 两条硬限制：重渲染对教师原音 **SNR 20.8 dB**；log-mel clamp 1e−5→1e−8 让 TT 0.308→0.940 → **DTW 绝对值只在本栈内可比**。
- **教师分词调研（结论：不是瓶颈，不要为它重做语料）**：`/` 占音素 **12.00%**、单字词 **28.78%**（本语料；500 句探针给 28.5%）；
  改音素串 **57/4000 句 = 1.43%**、**66/314,755 = 0.021% 字符**；pypinyin 有 411,957 条短语表，跨 jieba 边界只改 **0.36%** 音节。
  证据 [teacher-g2p-tokenizer](reference/research/teacher-g2p-tokenizer.md) + [teacher-seg-evidence](reference/research/teacher-seg-evidence.md)。
- **P3（推理期合并单音节段）= DISABLE**：富集到 −24.1% 分隔符时 F0 跨边界跳变 **+15.2%**、CER +0.62 pp，无一门变好（[data-eval §G.4](reference/research/data-eval.md)）。

<a id="state-tonight"></a>
### 8.4 历史指针（2026-11-13 → 2026-11-14 下午，已压缩，细节在 CHANGELOG / research）

- **交付链跑通一次**的顺序与各门实测值 → [ROADMAP §3/§4](ROADMAP.md)；产物清单 → [CONTRIBUTING §1](CONTRIBUTING.md)。
- **换音色（`zf_001`→`zf_002`）的两套料数据** → [voice-selection](reference/research/voice-selection.md)（⚠️ 与 data-eval §F 不是同一批数字）。
- **三个"假数字"**（声调 8.6% / `f0_rmse_hz` 51 / DTW 设备差）→ [measurement-caveats](reference/research/measurement-caveats.md)；
  引用旧日志的 `f0_rmse_hz` 必须写「自由轴」（= 现在的 `f0_rmse_hz_free`）。
- **六次训练夭折 + watcher/`done` 行契约 + 语速门按行判** 的复盘 → [silent-pass-audit §8–§10](reference/research/silent-pass-audit.md)。
- **基准冻结规则**（禁止原地覆盖、新候选同集对比、换基准新建 v1.1、工具 `freeze_baseline.py`）→ [baseline/README](baseline/README.md)。
- 仍待用户拍板的换尺子项（声调 decisive / DTW 门 0.90 / 中文 CER 门）→ [ROADMAP §6](ROADMAP.md)。
