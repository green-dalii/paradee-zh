# CHANGELOG

格式：[Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号跟**阶段/产物**走（不是每次 commit 都发版）。

| 版本 | 对应阶段 | 含义 |
|---|---|---|
| `0.0.x` | M0 之前 | 调研、方案、环境、可行性验证 |
| `0.1.0` | M0 | 基线打通（音色定稿 + 500 句闭环） |
| `0.2.0` | M1 | 自研代码就绪（可正式跑训练） |
| `0.3.x` | M2–M4 | 语料 / 文本端 / vhead 迭代 |
| `0.4.x` | M5 | 可评测的中英模型（首个有指标的版本） |
| `1.0.0` | M6 | int8 ONNX 交付版 |

---

## [Unreleased]

### Planned
- M0：中文音色 A/B（`zf_001/002/003/017/021`、`zm_010`）
- M0：`gen_teacher_multi.py` 最小版 + 500 句闭环 + 200 步冒烟训练
- M1：多音色训练补丁、`hotstart.py`、导出/评测脚本

---

## [0.0.1] - 2026-11-13

### Added
- **方案主文档** `reference/paradee_zh_en_feasibility_v2.md`（575+ 行）：结论、本机实测、教师/词表、路线对比、代码改造清单、数据方案、训练计划、评测方案、导出部署、风险矩阵、预算、勘误、48h 行动清单。
- **四份证据报告** `reference/research/`：
  - `repo-audit.md` — 上游 `paradee@v1.3` 代码级审计（387 行，含全部命令与缺口）
  - `kokoro-zh.md` — 中文教师内核（171 行词表全表、G2P 实测、style 表语义，850 行）
  - `unsloth.md` — Unsloth 适用性取证（394 行）
  - `data-eval.md` — 中文语料来源与评测栈（424 行）
- **项目元文档**：`README.md`、`ROADMAP.md`、`AGENTS.md`、`CHANGELOG.md`、`.gitignore`；git 仓库初始化。
- **可复现实测脚本** `.tmp/bench/`：`mps_bench.py`、`mps_ops.py`、`bench_paradee.py`、`teacher_bench3.py`、`pipe.py`、`hotstart.py`、`vocab_overlap.py`。

### 验证（本机实测，M1 Pro / 32 GB）
- 训练环境 `uv sync` 成功：torch 2.14.0 / torchaudio 2.11.0 / kokoro 0.9.4 / misaki 0.9.4。
- **词表交集**：v1.0(114) vs v1.1-zh(171) → 同符号同 id **105**、同符号异 id **0**、v1.0 专属 9（被复用为注音/声调）、新增 66；3000 句英文 G2P 仅 58 符号，对中文词表 **OOV=0**（0/337,257）。
- **热启动 shape 校验**：`text_side.pt` 201/202 key 一致（仅 `style` 8→2）、`decoder.pt` 139/139 一致（仅 `style` 8→2）。
- **MPS 实测**：fp32 matmul 3.41 TFLOPS；`TextStudent(s+mlp)` 760 ms/step、`StudentDecoder(A)` 986 ms/step、`VDecoder(v2)` 222 ms/step（bs/段长同上游默认）。
- **教师吞吐**：CPU 2.7×（含 G2P 短句）～7.5×（长句纯合成）实时；MPS 反而更慢（4.5×）。
- **中文 G2P**：纯中文/数字日期 OOV=0；无 `en_callable` 时混读英文变 `❓` 并被静默丢弃（已确认为硬约束 #2/#4 的依据）。
- **评测栈**：Paraformer-zh int8 逐句 CER 0.00% / RTF 0.016；整段解码 CER 20.5% vs 逐句 3.2%；UTMOS(ONNX) 0.23–0.34 s/条；CAM++ 同人 0.91–0.93 / 跨人 0.325；whisper-small 原始 CER 33.3% → 归一化 7.05%。

### Changed（相对旧方案的关键决策）
- 路线：从"论文从零复刻"改为 **R2 热启动 v1.3** 为 主线（R1 仅作对照）。理由：架构/key 完全对齐，省解码器 ~16 h；v1.3 本身就是这么迭代的。
- 教师：改为 **双教师**（zh `v1.1-zh/zf_001` + en `v1.0/af_heart`）。
- 词表：放弃"两词表并集重映射"，改为**单一 v1.1-zh 词表**（105 符号 id 逐位相同的结果）。
- 语料：放弃"GPU 合成 + CPU 重渲染"两遍流程，改为 **CPU 一遍合成**。
- 语言范围：**只做中英 2 音色**，暂不保留 v1.3 的 hi/fr/es（体积不变，但需复训语料才不退化）。

### Fixed（旧方案勘误，详见方案 §14）
1. 硬件按 M4 Pro 24 GB → 实机 M1 Pro 32 GB，单步耗时重估。
2. "官方权重不能换词表复用" → 实测 105 个符号 id 相同，热启动仅需 20 行代码。
3. "加语言不加参数即可" → 对 v1.3 成立，对中文不成立（要换教师）。
4. "换 v1.1 head" → 需补充"vhead 从零训练未验证"，必须热启动。
5. 语料合成流程 → CPU 一遍即可（MPS 更慢）。
6. 依赖清单缺 `misaki[zh]`、`spacy en_core_web_sm`。
7. 未提及 `KPipeline` 按 400 字符切块导致 >510 音素静默截断。
8. UTMOS 中文只作相对参考 → 补充交叉验证手段（LFM3-Audio / SenseVoice）。
9. 未评估 Unsloth → 已取证：不适用。

### Known limitations
- `mlx-whisper large-v3` 在本机的 RTF 尚未实测（权重 3.08 GB 下载中止，代码与 API 坑已记录于 `data-eval.md` §B.1）。
- v1.1-zh 的 103 个音色**没有官方评级**，中文质量上限需靠 M0 的音色 A/B 确认。
- 热启动存在"中文特征域偏移"风险（v1.3 解码器基于 v1.0 特征训练），缓解与回退见方案 §12 风2。

---
