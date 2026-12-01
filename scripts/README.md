# scripts/

Everything here is either the **shipped runtime** or a **tool that produces or checks an artifact**.
Nothing in this directory is a fixture; data-only golden inputs live in `tests/fixtures/` and the
tracked canonical config lives in `configs/`.

## What is what

| group | files | notes |
|---|---|---|
| **Runtime (shipped)** | `paradee_zh.py`, `large_pinyin_corpus.json` | `paradee_zh.py` is the installed module (`pyproject.toml` maps `py-modules` from this directory); `large_pinyin_corpus.json` is the optional reduced-dictionary data it loads from its own directory, and is copied next to it in the release package |
| **Pipeline** | `make_configs.py`, `prepare_corpus.py`, `gen_teacher_multi.py`, `merge_teacher_shards.py`, `train_text.py`, `train_vhead.py`, `hotstart.py`, `export_paradee_zh_en.py` | corpus → train → export; see AGENTS.md §5 |
| **Evaluation** | `make_eval_set.py`, `eval_report.py`, `asr_zh_cer.py`, `asr_en_wer.py`, `utmos_score.py`, `spk_sim.py`, `whisper_cs.py`, `tone_check.py`, `cs_cer_split.py`, `rtf_bench.py`, `public_bench.py`, `bench_size.py`, `reproduce_key_numbers.py` | numbers in the README / model card are recomputed from frozen artifacts by `reproduce_key_numbers.py` |
| **Gates** | `check_doc_links.py`, `check_docs_i18n.py`, `check_release_hygiene.py`, `check_repo_structure.py`, `check_teacher.py`, `corpus_gate.py`, `g2p_consistency.py`, `golden_check.py`, `input_battery.py`, `verify_artifact.sh` | CI + pre-flight; each exits non-zero on failure |
| **Release build** | `build_hf_release.py`, `build_web_demo.py`, `freeze_baseline.py` | the release directory is built, never hand-edited |
| **Orchestration** | `run_*.sh`, `watch_m3.sh` | long unattended chains; they assume the repository root as CWD |
| **Subdirectories** | `browser_g2p/` (JS G2P port + parity data), `corpus_build/` (historical corpus builders) | self-contained; see their READMEs |

## Rules

- Run everything **from the repository root**: scripts resolve `data/`, `models/`, `out/` relative
  to CWD, not to their own file.
- Data-only test inputs belong in `tests/fixtures/`, not here. `scripts/golden_zh_en.json` is the
  one exception: it is frozen-baseline input for `golden_check.py` / `verify_artifact.sh` and its
  sha256 is recorded in `baseline/v1.2.1_manifest.json`.
- Do not add a second copy of a number or a document here; point at the owning document instead.
