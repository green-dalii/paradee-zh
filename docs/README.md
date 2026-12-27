# Documentation index

Everything in this repository that explains the model, the runtime, or the engineering decisions
behind them. Start with [README.md](../README.md) if you have not read it yet.

## User documentation (English)

| Document | Answers |
|---|---|
| [quickstart](en/quickstart.md) | clone → audio in five minutes; failure modes |
| [api](en/api.md) | every method, graph I/O, environment variables, determinism |
| [deployment](en/deployment.md) | files, dependencies, memory breakdown, error table, contracts (ShuoTTS v3.0.0 single-file P8M2, legacy v2.0.0 P8M1, & v1.2.1 ONNX) |
| [native runtime](../native/README.md) | **`ShuoTTS v3.0.0` & legacy `v2.0.0` pure-Rust native runtime**: single-file `29.94 MiB` `shuotts_v3.0.bin` (`0.99%` zh CER, `39.5×` 1T) & ultra-tiny `16.7 MiB` `P8M1` (`76.6×` 1T), `shuotts` CLI, C ABI (`paradee.h`), zero-dependency `shuotts.py` |
| [FAQ](en/faq.md) | 8 MB vs 567 MB RAM, polyphones, licenses, Android, MOS |
| [presentations/](presentations/README.md) | **presentations/**: seven illustrated pages (EN / 中文) explaining background, architecture (v1.2→v2.0→v3.0), training, benchmarks, versions and limits to a first-time reader |
| [benchmarks](../release/benchmarks/README.md) | fixed public evaluation set and horizontal table |
| [model card](../release/README.md) | the HuggingFace model card |
| [example.py](../release/example.py) · [self_check.py](../release/self_check.py) | runnable code shipped with the release |

## Project documentation

| Document | Language | Answers |
|---|---|---|
| [README.md](../README.md) / [README.zh-CN.md](../README.zh-CN.md) | EN / ZH | overview, quickstart, evaluation |
| [CONTRIBUTING.md](../CONTRIBUTING.md) / [CONTRIBUTING.zh-CN.md](../CONTRIBUTING.zh-CN.md) | EN / ZH | layout, rules, pre-flight checks, release build |
| [docs/zh-CN/deployment.md](zh-CN/deployment.md) | ZH | Chinese counterpart of the deployment guide |
| [CODE_OF_CONDUCT.md](../CODE_OF_CONDUCT.md) | EN | community standards |
| [SECURITY.md](../SECURITY.md) · [SUPPORT.md](../SUPPORT.md) | EN | vulnerability reports · where to ask |
| [CITATION.cff](../CITATION.cff) | — | how to cite |
| [LICENSE](../LICENSE) · [NOTICE](../NOTICE) · [THIRD_PARTY_LICENSES.md](../THIRD_PARTY_LICENSES.md) | EN | licensing and attribution |

## Engineering record (Chinese, authoritative)

These are the working documents of the project. They are deliberately kept in Chinese and are the
authoritative source for numbers, gates and decisions; user documentation links into them instead of
duplicating them.

| Document | Answers |
|---|---|
| [ROADMAP.md](../ROADMAP.md) | goals, phases, gates, current state, next steps |
| [AGENTS.md](../AGENTS.md) | hard constraints, environment, scripts, pitfalls, discipline |
| [CHANGELOG.md](../CHANGELOG.md) | what changed in every version |
| [reference/research/](../reference/research/README.md) | evidence index: every measured number and its source |
| [reference/paradee_zh_en_feasibility_v2.md](../reference/paradee_zh_en_feasibility_v2.md) | the design document ("why") |
| [reference/research/hf-release-readiness.md](../reference/research/hf-release-readiness.md) | release-readiness audit and remaining work |

## How documentation is maintained

- **English is the default** for documents a first-time user reads; Chinese counterparts use the
  `.zh-CN.md` suffix (`README.zh-CN.md`, `CONTRIBUTING.zh-CN.md`) or live under `docs/zh-CN/`, and
  are linked from the English document (and back).
- **Internal engineering documents stay Chinese** and are linked, not duplicated.
- Links and anchors are checked by `scripts/check_doc_links.py`; the English/Chinese pair and the
  required-document set are checked by `scripts/check_docs_i18n.py`; the illustrated guide under
  `docs/presentations/` is checked by `scripts/check_presentations.py` (generated pages match
  their sources, no external resources, every link resolves). All three run in CI.
- Numbers in user documentation are recomputed from frozen artifacts by
  `scripts/reproduce_key_numbers.py`; if that script reports a mismatch, the document is wrong,
  not the artifact.
