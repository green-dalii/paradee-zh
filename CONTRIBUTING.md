# Contributing to Paradee-zh

Thanks for taking the time to contribute. This repository is a research-grade TTS distillation
project with a **frozen release artifact** and an unusual amount of measurement discipline; the
rules below exist to keep the published numbers trustworthy.

**English** | [中文](CONTRIBUTING.zh-CN.md)

## Before you start

Read [AGENTS.md](AGENTS.md). It is written in Chinese and is the authoritative list of hard
constraints (vocabulary IDs, OOV behaviour, voice ordering, quantization rules, evidence rules).
If your change touches any of those, expect review pushback; they were derived from documented
failures.

Read [ROADMAP.md](ROADMAP.md) §4 for the current gates and §5 for what is in progress, so you do not
redo work that is already measured or already rejected.

## Repository layout

```
scripts/paradee_zh.py  runtime (single file; onnxruntime only)  release/    HF release source + model card
scripts/             training, evaluation, export, release    docs/en/    user documentation (English)
tests/               contract / runtime / G2P golden tests    docs/zh-CN/ Chinese user documentation
tests/fixtures/      data-only golden inputs                 demo/       browser demo (ORT Web wasm)
configs/             tracked canonical config_zh.json         reference/  plan, research, evidence
baseline/            frozen artifact manifests (hash-locked)  docs/README.md  documentation index
docs/presentations/  generated 7-page illustrated guide     scripts/check_presentations.py  its gate
```

Weights, corpora, evaluation outputs and virtualenvs are **not** tracked (`.gitignore`).
See the tree in [CONTRIBUTING.zh-CN.md](CONTRIBUTING.zh-CN.md) §1 for the full annotated layout.

## Ground rules

1. **Do not change the phoneme vocabulary or its IDs.** The student vocabulary is the teacher's
   178-slot / 171-symbol vocabulary; changing it silently mis-maps every phoneme.
2. **Never let out-of-vocabulary phonemes be dropped silently.** The runtime raises
   `OOVError` on purpose; tolerant mode records every drop in `tts.last_dropped`.
3. **Do not commit** weights, corpora, logs, generated audio, or virtualenvs.
4. **One logical change per commit/PR**; keep release artifacts reproducible
   (`scripts/build_hf_release.py` builds them, nothing is copied by hand).
5. **Published numbers need a reproducible source.** Every number in a user-facing document must be
   recomputable with a script in `scripts/` (internal probes under `.tmp/bench/` must be labelled as
   internal and are not part of the public evidence trail).
6. **Docs-first:** when a change alters behaviour or numbers, update the document that owns that
   fact in the same PR (`README.md` / `docs/en/` / `release/README.md` / `ROADMAP.md` / `CHANGELOG.md`).

## Development setup

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[zh,en,dev]"
python -m spacy download en_core_web_sm          # English front end only
python scripts/paradee_zh.py --selftest           # front-end self-test, no model needed
python -m pytest -q                                # contract tests; model/G2P tests skip if absent
```

Training and evaluation additionally need the upstream furnace described in [AGENTS.md](AGENTS.md)
§4 (vendored upstream checkout, teacher weights, evaluation models). Those artifacts are large and
local; the contract tests are designed to run without them.

## Pre-flight checks

Run these before pushing (CI runs the same set):

```bash
python scripts/check_doc_links.py                 # every relative link and anchor
python scripts/check_docs_i18n.py                 # EN default + zh-CN parity, required docs exist
python scripts/check_release_hygiene.py           # license, no absolute paths, sizes, card front matter
python scripts/check_repo_structure.py            # root allowlist, docs index, fixtures placement
python scripts/paradee_zh.py --selftest            # 11 front-end checks
python -m pytest -q                                # tests
```

For changes that touch artefacts or published numbers:

```bash
python scripts/build_hf_release.py                 # build + hash + self-check the release package
python scripts/reproduce_key_numbers.py            # recompute the model card/README numbers
```

## Pull requests

- Describe **what changed and why**, and which numbers moved (before/after, with the command).
- Keep the diff focused; separate refactors from behaviour changes.
- If you add a document, add it to [docs/README.md](docs/README.md) and to the link check list in
  `scripts/check_doc_links.py`.
- If you add a user-facing document, add the English default and (optionally) a zh-CN counterpart;
  if you add a zh-CN counterpart, link it from the English document and vice versa.

## Documentation language policy

- **Default language is English** for documents a first-time user reads: `README.md`,
  `docs/README.md`, `docs/en/*`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SUPPORT.md`,
  `release/README.md`.
- **Chinese counterparts** use the `.zh-CN.md` suffix (`README.zh-CN.md`,
  `CONTRIBUTING.zh-CN.md`) or live under `docs/zh-CN/` (`docs/zh-CN/deployment.md`); they are
  linked from the English document and vice versa.
- **Internal engineering docs stay Chinese** (`ROADMAP.md`, `AGENTS.md`, `CHANGELOG.md`,
  `reference/`): they are the authoritative record and are linked, not duplicated.

## Release build

```bash
python scripts/build_hf_release.py            # int8 + fp32 + config + runtime + card + samples + SHA256SUMS
python self_check.py --dir out/hf_release/paradee-zh-8m-bilingual-v1.2.1
```

The build refuses to ship if the size gate, the frozen-config hash, the sample hashes, or the
self-check fail. Do not edit files inside `out/hf_release/`; fix the source and rebuild.

## Reporting bugs and security issues

Open an issue for ordinary bugs (template included). For security-sensitive reports, follow
[SECURITY.md](SECURITY.md) instead of opening a public issue. Questions go to
[SUPPORT.md](SUPPORT.md). All participation is covered by the
[Code of Conduct](CODE_OF_CONDUCT.md).
