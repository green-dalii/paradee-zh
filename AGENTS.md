# AGENTS.md — 工作约定

> **单一职责：只回答"怎么做、什么绝对不能做"。**
> 目标与阶段 → [ROADMAP.md](ROADMAP.md) ｜ 为什么这样做 → [reference/paradee_zh_en_feasibility_v2.md](reference/paradee_zh_en_feasibility_v2.md)（下称 **方案**） ｜ 历史 → [CHANGELOG.md](CHANGELOG.md)

## 0. 上下文恢复（compact / 新会话先做这三步，预算 <5 分钟）

1. 读 [README.md](README.md)（1 屏）→ 项目是什么、文档地图。
2. 读 [ROADMAP.md](ROADMAP.md) 的 §3 阶段总览 + §5「现在要做的五件事」→ 现在该干什么。
3. 读本文件 **§2 硬约束** + **§4 环境** → 再动手。

**不要**一上来读 575 行的方案全文；用指针按需查。

## 1. 项目一句话

把 Kokoro 系教师蒸馏成 **8M / int8 ≈8.5 MB / 中英双语（含句内混读）** 的端侧 TTS。
主线 **R2**：双教师语料（zh `v1.1-zh/zf_001` + en `v1.0/af_heart`）+ 从 Paradee v1.3 两半**热启动**继续训练。

<a id="invariants"></a>
## 2. 硬约束（不可违反）

| # | 约束 | 违反的后果 | 自检方式 |
|---|---|---|---|
| 1 | 学生词表 = `Kokoro-82M-v1.1-zh` 的 **178 槽位**（171 符号）。**禁止并集、禁止改 id** | 与教师词表语义错位，输出胡读 | `TextStudent(n_token=178)`；打印 `len(vocab)==171` |
| 2 | 语料/推理**必须断言无 OOV**：`bad=[c for c in ps if c not in m.vocab]; assert not bad` | 混读中的英文词变 `❓` 并被**静默丢弃**（无声、无警告） | 每 shard 打印 OOV 计数，必须为 0 |
| 3 | 切句按**音素**：单段 ≤250（硬上限 510），>83 音素套 `speed_callable` | >510 被静默截断（中文 300 字≈980 音素，丢 48%）；长句"抢拍" | `assert len(ps) <= 250`；日志打印 `len(ps)` 分布 |
| 4 | 中文路径**必须传 `en_callable`** | 句内英文全丢（同 #2），混读能力归零 | 用"帮我 check 一下 latency"做金句回归 |
| 5 | 教师波形**一律 CPU 一遍合成**；不要"MPS 合成 + `regen_audio.py` 重渲染" | 两倍机时，且 MPS 与 CPU 波形有相位差（DTW ≈0.3） | `--device cpu` |
| 6 | vhead **只热启动**（`hf/paradee13/decoder.pt`），**不从零训**（R1 对照实验除外） | 从零训 vhead 上游自己都没端到端验证过，可能白跑 4 h | `--init-from` + `--trunk` 都指向 v1.3 权重 |
| 7 | **音色行顺序 == 导出 `--voices` 顺序 == `config.json` 的 `voices` 顺序** | 音色/语言串位（中文音色读英文） | 导出后逐 voice 跑金句 |
| 8 | 文本端**禁止**用"过教师解码器的音频损失"训练 | 论文实测 UTMOS 4.52→3.78（特征过拟合到教师解码器） | 只用 dur/F0/N/t_en 的 L1 |
| 9 | 量化：**只量化权重** int8、**Snake 参数保持 fp32**、用 `ConvSTFT`、保留内部张量 `/Clip_output_0` | NaN / 掉 ~0.5 UTMOS / `with_timestamps` 静默失效 | fp32 vs int8 对比；ONNX 输出 vs PyTorch 逐字节 |
| 10 | **不入库**语料/权重/日志/venv（见 `.gitignore`）；不改写 `reference/research/` 的历史结论（只追加） | 仓库膨胀、证据被污染 | 每次 commit 前 `git status` 检查 |

> 另：**不要引入新训练框架**（Unsloth / MLX 都不适用，理由见方案 §5.1）；**不要整段解码**做中文 CER（必须逐句，方案 §10）。

<a id="env"></a>
## 3. 目录与职责

| 路径 | 职责 | 是否入库 |
|---|---|---|
| `README.md` / `ROADMAP.md` / `AGENTS.md` / `CHANGELOG.md` | 项目元文档（本文件四件套） | ✅ |
| `reference/paradee_zh_en_feasibility_v2.md` | 方案主文档（唯一"为什么 + 细节"来源） | ✅ |
| `reference/research/*.md` | 证据：`repo-audit` / `kokoro-zh` / `unsloth` / `data-eval` | ✅ |
| `reference/paradee_zh_en_distillation_plan.md` | 旧方案（历史，勘误见方案 §14） | ✅ |
| `scripts/`（M1 新建） | 自研代码：`gen_teacher_multi.py`、`hotstart.py`、评测脚本、训练补丁 | ✅ |
| `vendor/paradee/` | 上游 clone（不改上游代码，改动放 `scripts/` 或 patch 文件） | ❌ |
| `hf/` | 已下载的 v1.3 两半权重 + 两份教师 config | ❌ |
| `.tmp/bench/` | 可行性实测脚本（证据可复现） | ❌ |
| `data/ checkpoints/ models/ out/` | 语料 / 训练产物 / 导出 ONNX / 试听 wav | ❌ |

## 4. 环境

```bash
# 训练环境（已就绪；重建见 README「快速开始」）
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

## 5. 常用命令（骨架；完整参数见方案 §9.2）

```bash
# 语料（三遍，CPU，可并行）
uv run python scripts/gen_teacher_multi.py --lang z --repo hexgrad/Kokoro-82M-v1.1-zh --voice zf_001 \
    --sents data/zh_sents.json --voice-row 1 --out data/teacher/zh_zf_001 --device cpu
# 文本端（热启动 + 双音色）
uv run python scripts/train_text.py s+mlp --steps 10000 --voices en_af_heart,zh_zf_001 \
    --init-hot hf/paradee13/text_side.pt --tag _zh_en
# vhead（热启动 + GAN）
uv run python scripts/train_vhead.py --head v2 --dim 160 --blocks 4 --fine-stft \
    --harm-weight 2 --mod-weight 5 --shards 999 --voices en_af_heart,zh_zf_001 \
    --init-from hf/paradee13/decoder.pt --trunk hf/paradee13/decoder.pt --steps 20000 --tag _zh_en_full
# 导出
uv run python scripts/export_paradee_v1_2.py checkpoints/vh_zh_en_gan/last.pt \
    --text checkpoints/text_s+mlp_zh_en/last.pt --config data/config_zh.json --voices af_heart,zf_001
```

## 6. 已知坑（Top 10，完整 12 条见方案 §11 / `reference/research/repo-audit.md` §11）

| 坑 | 现象 | 解法 |
|---|---|---|
| `train_vhead.py --shards` 默认 **8** | 只训 4,000 句，白跑 | 显式 `--shards 999` |
| `train_decoder.py --mel-weight` 默认 **45** | UTMOS 卡 3.0、机器人声 | 显式 `--mel-weight 10 → 3` |
| `gen_teacher.py` 写死 mps/lang/voice | 无法多语料 | 用 `scripts/gen_teacher_multi.py` |
| `d` 张量落盘但从不被读 | 语料虚胖 ~19% | 自研生成器不落 `d` |
| `regen_audio.py` 部分重算会整片重写 | 波形不一致 | 直接 CPU 一遍合成（约束 #5） |
| `onnx_eval.py` 缺 `voice` 入参 | v1.2/v1.3 ONNX 直接报错 | 补 `"voice": np.array([vi], np.int64)` |
| `wer.py` 归一化 `[a-z0-9 ]` | 中文被抹成空串，CER=0/NaN | 用方案 §10 的 `norm_zh()` |
| 整段解码做中文 CER | CER 20.5%（真实 3.2%） | 一句一个 wav |
| `tts.py` 依赖内部张量名 `/Clip_output_0` | `with_timestamps` 静默失效 | 导出图保持该节点名 |
| 音色行顺序与导出顺序不一致 | 串语种 | 约束 #7 |

## 7. 文档纪律（docs-first）

1. **每个阶段结束**必须更新两处：[ROADMAP.md](ROADMAP.md) 状态/验收门 + [CHANGELOG.md](CHANGELOG.md) 一条记录。没更新 = 阶段没结束。
2. **新结论**写进 `reference/research/`（追加小节，保留历史结论；若推翻，在 CHANGELOG 记 `Fixed` 并注明）。
3. **方案主文档不轻易改**；确需变更决策时，改 [ROADMAP.md](ROADMAP.md) 的「关键决策」并在此留痕，而不是散落各处。
4. **commit**：`<type>: <scope> - <summary>`，type ∈ `docs|feat|fix|data|eval|chore`；一次 commit 只做一件事；提交前 `git status` 确认没带进 `data/ checkpoints/ hf/ vendor/`。
5. **证据可复现**：任何实测数字必须能指向一个脚本（`.tmp/bench/` 或未来 `scripts/`）。

## 8. 当前状态

🔄 **M0**：环境/G2P/词表/热启动/吞吐均已验证 ✅；**待做**：音色 A/B + 500 句闭环（详见 [ROADMAP §5](ROADMAP.md)）。
下一步动作**只做 ROADMAP §5 的五件事**，做完再进 M1。
