# CONTRIBUTING — 目录结构与贡献流程

> **单一职责：仓库长什么样、一次改动怎么进仓库。**
> 文档纪律的权威 → [AGENTS §7](AGENTS.md#docs-discipline) ｜ 硬约束 → [AGENTS §2](AGENTS.md#invariants) ｜ 数字出处 → [research 索引](reference/research/README.md)

## 1. 目录结构（✅ = git 跟踪；❌ = `.gitignore` 排除）

```
paradee-zh/
├── README.md ROADMAP.md AGENTS.md CHANGELOG.md CONTRIBUTING.md   ✅ 项目元文档（各有单一职责）
├── reference/                     ✅ 方案与证据
│   ├── paradee_zh_en_feasibility_v2.md    # 方案主文档（"为什么 + 细节"唯一来源）
│   ├── paradee_zh_en_distillation_plan.md # 旧方案（历史，勘误见方案 §14）
│   └── research/                          # 证据；索引 = research/README.md
├── scripts/                       ✅ 自研代码（清单见 AGENTS §5.0）
├── baseline/                      ✅ v1.x 只读基准（manifest + 哈希 + 替换规则）
├── vendor/paradee/                ❌ 上游 clone（不改上游；改动放 scripts/）
├── hf/                            ❌ 教师权重 + Paradee v1.3 两半（paradee13/）
├── data/                          ❌ 句源 sents/、config_*.json、teacher/（语料分片）
├── checkpoints/                   ❌ 训练产物（text_* / vh_* / baseline_v1.0/）
├── models/                        ❌ 交付 ONNX + eval/（评测权重）
├── out/                           ❌ 试听包 listen/、评测 out/eval/*、报告 out/reports/
├── .tmp/                          ❌ 一次性实验脚本 bench/、日志 logs/、报告 reports/
└── .venvs/                        ❌ G2P/实验用 Python 环境
```

## 2. 入库规则

只有源码、文档、配置模板入库；**语料 / 权重 / 日志 / venv / 产物一律不入库**（AGENTS #10）。
提交前跑 `git status` 确认没带进 `data/ checkpoints/ hf/ vendor/ models/ out/ .tmp/`。

## 3. 一次改动的流程

1. 先读 [ROADMAP §4 验收门现状](ROADMAP.md#gates) 与 [AGENTS §2](AGENTS.md#invariants)——别改已经被否证的方向。
2. 改代码 → 跑该脚本的 `--selftest` / `--help`；改门禁必须能区分「通过」和「没测」。
3. 按 [AGENTS §7](AGENTS.md#docs-discipline)：ROADMAP 状态 → CHANGELOG 一条 → 证据进 `reference/research/`（**只追加**）。
4. commit：`<type>: <scope> - <summary>`，type ∈ `docs|feat|fix|data|eval|chore`；一次 commit 只做一件事。
5. 证据可复现：任何实测数字必须能指到一个脚本（`scripts/` 或 `.tmp/bench/`）。

## 4. 提交前自查

```bash
python3 .tmp/bench/check_doc_links.py            # 四件套 markdown 链接 / #anchor
for f in scripts/*.sh; do bash -n "$f" || echo "SYNTAX $f"; done
for f in scripts/*.py; do python3 "$f" --help >/dev/null || echo "HELP $f"; done   # 模块类脚本例外，见 AGENTS §5.0
git status --porcelain   # 只应有你打算提交的文件
```
