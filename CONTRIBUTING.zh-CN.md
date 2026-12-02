# CONTRIBUTING — 目录结构与贡献流程

**中文** ｜ [English](CONTRIBUTING.md)

> **单一职责：仓库长什么样、一次改动怎么进仓库。**
> 文档纪律的权威 → [AGENTS §7](AGENTS.md#docs-discipline) ｜ 硬约束 → [AGENTS §2](AGENTS.md#invariants) ｜ 数字出处 → [research 索引](reference/research/README.md)

## 1. 目录结构（✅ = git 跟踪；❌ = `.gitignore` 排除）

```
paradee-zh/
├── README.md（英，默认）/ README.zh-CN.md（中）                ✅ 对外首页（互链）
├── ROADMAP.md AGENTS.md CHANGELOG.md                            ✅ 内部工程记录（中文）
├── CONTRIBUTING.md（英）/ CONTRIBUTING.zh-CN.md（中）            ✅ 贡献指南
├── CODE_OF_CONDUCT.md SUPPORT.md SECURITY.md                    ✅ 社区健康件
├── docs/README.md + docs/en/{quickstart,api,deployment,faq}.md  ✅ 用户文档（英文）
├── docs/presentations/                                           ✅ 图解导览（7 页，由 tools/ 生成；门 = scripts/check_presentations.py）
├── configs/config_zh.json                                       ✅ 规范 config（测试/CI 用；data/ 里是生成的工作副本）
├── LICENSE NOTICE THIRD_PARTY_LICENSES.md CITATION.cff          ✅ 发布合规件（Apache-2.0）
├── pyproject.toml                 ✅ 可安装运行时包（`pip install -e .`）
├── .github/workflows/ci.yml       ✅ 契约测试 + 前端自检 + 文档链接 + 发布卫生
├── release/                       ✅ HuggingFace 发布源（model card / example / self_check / samples.json）
├── demo/                          ✅ 浏览器演示（ORT Web wasm，预音素化；构建产物在 out/demo/）
├── tests/                         ✅ 契约、运行时、G2P 金标三层测试（缺产物时显式 skip）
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
5. 证据可复现：任何实测数字必须能指到一个脚本。**公开脚本放 `scripts/`**；`.tmp/bench/` 只作内部探针，公开文档引用它时必须标注「内部探针，不入库」。发布相关数字用 `scripts/reproduce_key_numbers.py` 复算。

## 4. 提交前自查

```bash
python3 scripts/check_doc_links.py               # 公开文档 markdown 链接 / #anchor
python3 scripts/check_release_hygiene.py         # 许可证/绝对路径/体积/卡片 front matter
python3 scripts/paradee_zh.py --selftest          # 前端 11 条（无需模型、无需 misaki）
python -m pytest -q                               # 契约测试；缺 ONNX/misaki 的项显式 skip
for f in scripts/*.sh; do bash -n "$f" || echo "SYNTAX $f"; done
for f in scripts/*.py; do python3 "$f" --help >/dev/null || echo "HELP $f"; done   # 模块类脚本例外，见 AGENTS §5.0
git status --porcelain   # 只应有你打算提交的文件
```

## 5. 发布（HuggingFace）

发布物是**构建出来**的，不是手抄的：

```bash
python scripts/build_hf_release.py          # 组装 + 校验 + 在 staging 里跑 self_check.py
```

源文件在 `release/`（model card、example、self_check、samples.json）。发布清单与判据见
[reference/research/hf-release-readiness.md](reference/research/hf-release-readiness.md)。
