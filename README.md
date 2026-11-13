# Paradee-zh：8M 中英双语 TTS 蒸馏

> 在本机（Apple M1 Pro / 32 GB / macOS）用 Paradee 的两半解耦蒸馏方法，把 Kokoro 系教师蒸馏成 **8M 参数、int8 单文件 ≈8.5 MB、中英双语（支持句内混读）** 的端侧 TTS。

| 项 | 值 |
|---|---|
| 状态 | 🔄 **M0 进行中**：可行性已验证，音色选型 + 500 句闭环待做（见 [ROADMAP](ROADMAP.md#m0)） |
| 主线路线 | **R2 热启动**：双教师语料 + 从 Paradee v1.3 权重继续训练（不是从零） |
| 目标产物 | `models/paradee_zh_en_int8.onnx`，≈8.5 MB，2 音色：`af_heart`(en) / `zf_001`(zh) |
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
| [reference/research/](reference/research/) | 证据：代码审计、教师内核、Unsloth、数据与评测 | 质疑某结论时 |
| [reference/paradee_zh_en_distillation_plan.md](reference/paradee_zh_en_distillation_plan.md) | 旧版方案（已被 v2 取代） | 只查勘误（v2 §14） |

## 目录结构

```
paradee-zh/
├── README.md / ROADMAP.md / AGENTS.md / CHANGELOG.md   # 项目元文档（git 跟踪）
├── reference/                    # 方案与证据（git 跟踪）
│   ├── paradee_zh_en_feasibility_v2.md    # ★ 方案主文档（575+ 行）
│   └── research/{repo-audit,kokoro-zh,unsloth,data-eval}.md
├── vendor/paradee/               # 上游代码 clone（不入库）
├── hf/                           # 已下载的 v1.3 两半权重 + 两份教师 config（不入库）
├── .tmp/bench/                   # 可行性实测脚本（不入库）
├── .venvs/g2p/                   # G2P 实验环境（不入库）
├── data/  checkpoints/  models/  out/    # 后续产物（不入库）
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

## 当前进度一句话

调研与可行性验证已完成（含本机实测、词表交集验证、v1.3 权重热启动验证）；
**下一步是 M0 的音色 A/B + 500 句最小闭环** → 见 [ROADMAP.md](ROADMAP.md#m0)。

## 硬约束（先记住这五条，完整 10 条在 [AGENTS.md §2](AGENTS.md#invariants)）

1. 词表唯一：学生 `n_token=178`，词表 = v1.1-zh 的 171 个符号，**禁止并集/改 id**。
2. 语料生成 **必须断言无 OOV**（`❓` 会被静默丢弃，是混读变哑的头号原因）。
3. 按**音素**切句（≤250，硬上限 510），不要按字符；>83 音素带 `speed_callable`。
4. 教师波形**一律 CPU 生成**一遍（MPS 反而更慢，且与 CPU 版本有相位差）。
5. 音色行顺序 == 导出 `--voices` 顺序 == `config.json` 的 `voices` 顺序。
