# Paradee-zh：8M 中英双语 TTS 蒸馏

> 在本机（Apple M1 Pro / 32 GB / macOS）用 Paradee 的两半解耦蒸馏方法，把 Kokoro 系教师蒸馏成 **8M 参数、int8 单文件 ≈8.5 MB、中英双语（支持句内混读）** 的端侧 TTS。

| 项 | 值 |
|---|---|
| 状态 | ✅ **M0 / M1**（G0、导出+int8+部署链路已验证）｜✅ **M2 语料完成 + G0b PASS**（24022 行 / 45.46 h / 10.41 GB）｜🔄 **M3 文本端训练中** —— 见 [ROADMAP](ROADMAP.md) |
| 主线路线 | **R2 热启动**：双教师语料 + 从 Paradee v1.3 权重继续训练（不是从零） |
| 目标产物 | `models/paradee_zh_en_int8.onnx`，≈8.5 MB，2 音色：`af_heart`(en, 行0) / `zf_002`(zh, 行1) |
| 词表 | 直接沿用 `Kokoro-82M-v1.1-zh` 的 178 槽位（中英共用，无需并集） |
| 上游 | [sahilmahendrakar/paradee](https://github.com/sahilmahendrakar/paradee) v1.3（Apache-2.0）+ [hexgrad/Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh)（Apache-2.0） |

## 文档地图（每份只回答一个问题）

| 文件 | 只回答 | 何时读 |
|---|---|---|
| [README.md](README.md) | 这是什么、从哪开始 | 第一次 |
| [ROADMAP.md](ROADMAP.md) | **做什么、什么算完成**（阶段/验收门/决策） | 每次开工 |
| [AGENTS.md](AGENTS.md) | **怎么做、什么绝对不能做**（约束/环境/坑/纪律） | 每次动手前 |
| [CHANGELOG.md](CHANGELOG.md) | 已经发生了什么 | 接手 / 复盘 |
| [reference/paradee_zh_en_feasibility_v2.md](reference/paradee_zh_en_feasibility_v2.md) | 为什么这么做、全部细节与数据 | 设计 / 遇阻 |
| [reference/research/](reference/research/) | 证据：代码审计、教师内核、Unsloth、数据与评测、M0 基线、M1 代码、**能否换教师** | 质疑某结论时 |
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

## 当前进度一句话

M0/M1 已收口（560 句闭环、热启动 strict load、voice 路由证明、fp32/int8 导出 + ONNX↔PyTorch 逐字节等价 +
端侧 G2P 一致性门，证据见 [m0-baseline](reference/research/m0-baseline.md)）。

**M2 已完成**：按新音色 `zf_002` 合成 **24,022 行 / 45.46 h / 10.41 GB**（zh 12000 / en 8022 / cs 4000），
**G0b 语料门 0 problems**（OOV=0、voice 行正确、语速分布带内）。音色为什么换：`zf_002` 比原 `zf_001`
在两套测试料上 UTMOS 分别 **+0.49 / +0.42**（[data-eval](reference/research/data-eval.md) §F）。

**M3 文本端正在训练**（8000 步 × bs 32，2.2–2.3 s/步），完成后自动出 **G1** 报告 → **M4** 解码器两阶段 →
**G2** 报告，全部由看门狗脚本无人值守串起来（`scripts/watch_m3.sh` 负责"死了就续跑 + 跑完接力"）。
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
