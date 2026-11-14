# Paradee-zh：8M 中英双语 TTS 蒸馏

> 在本机（Apple M1 Pro / 32 GB / macOS）用 Paradee 的两半解耦蒸馏方法，把 Kokoro 系教师蒸馏成 **8M 参数、int8 单文件 ≈8.5 MB、中英双语（支持句内混读）** 的端侧 TTS。

| 项 | 值 |
|---|---|
| 状态 | ✅ **M0–M4 / M6 交付验收 6/6 PASS**：语料 24022 行 / 45.46 h，文本端 8000 步，解码器 stage1+GAN，**int8 产物 8.46 MB**（G4 金句/G2P、金句 CER 4.53%、RTF 1T 33.2× / 2T 53.2×）｜✅ **G3**：3/5 PASS，两条 FAIL 是门/判据问题（**门槛校准待用户拍板**）｜✅ **R1 归因**：教师文本端 → DTW 0.867（−19.3%）；2×2 分解后 **解码器 52% / 文本端 48%**（两半各约一半）｜❌ **R2 已 REJECT**（DTW 1.0748→1.0982、UTMOS(en) 4.1975、cs CER +1.16 pp）—— 解码器短程再训两次都失败，**v1.0 继续是交付物**｜🔄 **R8 读音通道**（多音字念错）金标审计中 —— 见 [ROADMAP](ROADMAP.md) |
| 主线路线 | **R2 热启动**：双教师语料 + 从 Paradee v1.3 权重继续训练（不是从零） |
| 目标产物 | `models/paradee_zh_en/paradee_int8.onnx`，**8.46 MB**，2 音色：`af_heart`(en, 行0) / `zf_002`(zh, 行1) |
| 词表 | 直接沿用 `Kokoro-82M-v1.1-zh` 的 178 槽位（中英共用，无需并集） |
| 上游 | [sahilmahendrakar/paradee](https://github.com/sahilmahendrakar/paradee) v1.3（Apache-2.0）+ [hexgrad/Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh)（Apache-2.0） |

## 文档地图（每份只回答一个问题）

| 文件 | 只回答 | 何时读 |
|---|---|---|
| [README.md](README.md) | 这是什么、从哪开始 | 第一次 |
| [ROADMAP.md](ROADMAP.md) | **做什么、什么算完成**（阶段/验收门/决策） | 每次开工 |
| [AGENTS.md](AGENTS.md) | **怎么做、什么绝对不能做**（约束/环境/坑/纪律） | 每次动手前 |
| [CHANGELOG.md](CHANGELOG.md) | 已经发生了什么 | 接手 / 复盘 |
| [baseline/README.md](baseline/README.md) | **当前最优基准**与替换规则（只读） | 做任何优化前 |
| [reference/research/optimization-plan.md](reference/research/optimization-plan.md) | 下一步优化什么、判据是什么（含 R1 结果与 DTW 底噪） | 规划实验 |
| [reference/research/teacher-g2p-tokenizer.md](reference/research/teacher-g2p-tokenizer.md) | 教师中文 G2P：jieba 决定什么、pypinyin 决定什么、能改哪些旋钮 | 怀疑「分词不自然」时 |
| [reference/paradee_zh_en_feasibility_v2.md](reference/paradee_zh_en_feasibility_v2.md) | 为什么这么做、全部细节与数据 | 设计 / 遇阻 |
| [reference/research/](reference/research/) | 证据：代码审计、教师内核、Unsloth、数据与评测、M0 基线、M1 代码、**能否换教师**、**分词机制与实测** | 质疑某结论时 |
| [reference/paradee_zh_en_distillation_plan.md](reference/paradee_zh_en_distillation_plan.md) | 旧版方案（已被 v2 取代） | 只查勘误（v2 §14） |

## 目录结构

```
paradee-zh/
├── README.md / ROADMAP.md / AGENTS.md / CHANGELOG.md   # 项目元文档（git 跟踪）
├── reference/                    # 方案与证据（git 跟踪）
│   ├── paradee_zh_en_feasibility_v2.md    # ★ 方案主文档（612 行）
│   └── research/{repo-audit,kokoro-zh,unsloth,data-eval,m0-baseline}.md
├── scripts/                      # 自研代码 11 个（git 跟踪，清单见 AGENTS §5.0）
├── vendor/paradee/               # 上游代码 clone（不入库）
├── hf/                           # 已下载的 v1.3 两半权重 + 两份教师 config（不入库）
├── .tmp/bench/                   # 可行性实测脚本（不入库）
├── .venvs/g2p/                   # G2P 实验环境（不入库）
├── data/                         # 句源 + 配置 + 教师语料分片（不入库）
├── checkpoints/  models/  out/   # 训练产物 / 评测权重与导出 ONNX / 试听包（不入库）
└── .gitignore
```

## 快速开始（重建已被 .gitignore 排除的环境）

```bash
# 1) 上游代码（固定到审计时的提交）
git clone --depth 1 https://github.com/sahilmahendrakar/paradee vendor/paradee
cd vendor/paradee && git log --oneline -1   # 期望 af5ca1a
cd ../../

# 2) 训练环境（torch 2.14.0 / kokoro 0.9.4 / misaki 0.9.4）
cd vendor/paradee/training && uv sync
uv pip install --python .venv/bin/python "misaki[zh]"
uv pip install --python .venv/bin/python \
  https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl
cd ../../../

# 3) 运行前必须设置（原因见 AGENTS.md §4）
export HF_HUB_OFFLINE=1
```

教师权重（`hexgrad/Kokoro-82M`、`hexgrad/Kokoro-82M-v1.1-zh`）已在 `~/.cache/huggingface` 缓存；
Paradee v1.3 两半权重的下载命令见 [AGENTS.md](AGENTS.md#env)。

```bash
# 4) 评测权重（已落盘 models/eval/；丢失后重下）
mkdir -p models/eval && cd models/eval
curl -LO https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-paraformer-zh-2023-09-14.tar.bz2
tar xf sherpa-onnx-paraformer-zh-2023-09-14.tar.bz2
curl -LO https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx
curl -L -o utmos22_strong.onnx https://hf-mirror.com/TigreGotico/utmos-onnx/resolve/main/utmos22_strong.onnx
```

CER 依赖 `sherpa-onnx`，装在 conda 的 `ai` 环境（不是训练 venv）：
`~/miniconda3/envs/ai/bin/python scripts/asr_zh_cer.py --manifest M.jsonl`

## 怎么用（交付后的端侧用法）

产物是一个 **int8 ONNX（8.46 MB）+ 一份 config.json**（导出时自动拷到同目录）。运行期依赖：
`onnxruntime` + `misaki` + **`torch`**（misaki 的英文 G2P 经 spacy 间接 `import torch`，实测
`'torch' in sys.modules` 为 True）+ `espeakng-loader`（`import kokoro` 强依赖它）。**不需要 GPU**：
**注意**：早期版本这里写的是"不需要 torch"，2026-11-14 的文档审计实测否掉了这句话——按那句话做端侧镜像会跑不起来。

```python
# 中英双语 + 句内混读，一个模型一把搞定
import sys; sys.path.insert(0, "scripts")
from paradee_zh import ParadeeZhEn

tts = ParadeeZhEn("models/paradee_zh_en/paradee_int8.onnx",
                 "models/paradee_zh_en/config.json")   # 导出时从 data/config_zh.json 拷过去的

tts("今天天气很好，我们一起去公园散步吧。", voice="zh")   # 中文（voice 也可写逻辑标签）
tts("The weather was terrible, so we stayed inside.", voice="en")
tts("这个 PR 我下午再 review 一下，merge 之前记得把 debug 日志删掉。", voice="zh")  # 句内混读

wav, words = tts.with_timestamps("hello there", voice="en")   # 词级时间戳
```

要点（都由代码强制执行，不靠自觉）：

- **音色**：`voice=` 接受音色名或逻辑标签 `zh`/`cs`/`en`，从包内 `config.json` 解析；未知名字**抛错**而不是
  静默回落到第 0 行（AGENTS #7）。
- **OOV**：推理期对音素做词表断言，缺字直接抛 `OOVError`——宁可报错，也不要生成"静默丢字"的音频。
- **长句**：按音素边界切块（≤510），不会截断。
- **自检**：每次导出必跑 `bash scripts/run_m6_export.sh`，它把体积门（≤9 MB）、G4 金句回归、
  G4 端侧 G2P 一致性、单线程 RTF 四道检查串起来，任一失败即中止——**半成品模型不允许出厂**。

## 当前进度一句话

M0/M1 已收口（560 句闭环、热启动 strict load、voice 路由证明、fp32/int8 导出 + ONNX↔PyTorch 逐字节等价 +
端侧 G2P 一致性门，证据见 [m0-baseline](reference/research/m0-baseline.md)）。

**M2 已完成**：按新音色 `zf_002` 合成 **24,022 行 / 45.46 h / 10.41 GB**（zh 12000 / en 8022 / cs 4000），
**G0b 语料门 0 problems**（OOV=0、voice 行正确、语速分布带内）。音色为什么换：`zf_002` 比原 `zf_001`
在两套测试料上 UTMOS 分别 **+0.49 / +0.42**（证据 `out/voice_screen/{utmos,cer2}.json`（16 音色 × 10 难料）
+ `out/voice_screen_smooth/utmos.json`（6 音色 × 20 平滑料），汇总见 [AGENTS §8.2](AGENTS.md)）。

**M3 文本端已训完**（8000 步 × bs 32）：`dur_mae` 3.74 ms、两音色 style 分离、经教师解码器 DTW 0.8315
（论文自己学生 0.91 → 比论文好）。**M4 解码器**两阶段（20k 谱损失 + 3000 GAN）已完成并被导出；
stage 3（让解码器吃自己上游的特征）**已被否证并回退**（见 [stage3-cascade-experiment](reference/research/stage3-cascade-experiment.md)）。
**全程由看门狗脚本无人值守串起来**（`scripts/watch_m3.sh` 死了就续跑、跑完接力下一阶段）。
训练曲线实时看 `out/reports/dashboard/index.html`。

这一夜踩过的坑（六次训练夭折、两处静默通过、`done` 行契约等）全部记在
[silent-pass-audit](reference/research/silent-pass-audit.md)，**下次不用重踩**。详见 [ROADMAP §5](ROADMAP.md)。

> ⚠️ 实测提醒：热启动的 v1.3 解码器**完全不会说中文**（中文 CER >100%，听到的是英语腔），
> 所以 M4 不是"微调"而是"重学中文音色"。不要拿热启动权重出试听给用户。

## 硬约束（先记住这五条，完整 10 条在 [AGENTS.md §2](AGENTS.md#invariants)）

1. 词表唯一：学生 `n_token=178`，词表 = v1.1-zh 的 171 个符号，**禁止并集/改 id**。
2. 语料生成 **必须断言无 OOV**（`❓` 会被静默丢弃，是混读变哑的头号原因）。
3. 按**音素**切句（≤250，硬上限 510），不要按字符；>83 音素带 `speed_callable`。
4. 教师波形**一律 CPU 生成**一遍（MPS 反而更慢，且与 CPU 版本有相位差）。
5. 音色行顺序 == 导出 `--voices` 顺序 == `config.json` 的 `voices` 顺序。
