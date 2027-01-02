# scripts/

Everything here is either the **shipped runtime** or a **tool that produces or checks an artifact**.
Nothing in this directory is a fixture; data-only golden inputs live in `tests/fixtures/` and tracked
canonical configs live in `configs/`.

## Layout

| group | location | notes |
|---|---|---|
| **Runtime (shipped)** | `shuotts.py`, `paradee_native.py`, `paradee_zh.py`, `voices.py`, `g2p_b1.py`, `g2p_reading.py`, `large_pinyin_corpus.json` | `shuotts.py` is the zero-dependency Python SDK wrapping the pure-Rust `libparadee_ffi` / `shuotts` binary; `paradee_zh.py` is the legacy ONNX runtime module mapped by `pyproject.toml` |
| **Evaluation** | `public_bench.py`, `asr_zh_cer.py`, `asr_en_wer.py`, `utmos_score.py`, `spk_sim.py`, `whisper_cs.py`, `tone_check.py`, `rtf_bench.py`, `bench_size.py`, `reproduce_key_numbers.py`, `listen_pack.py` | Public-400 benchmark suite and metric scripts; numbers in the README / model card are recomputed from frozen artifacts |
| **CI & Release Gates** | `check_doc_links.py`, `check_docs_i18n.py`, `check_presentations.py`, `check_release_hygiene.py`, `check_repo_structure.py`, `golden_check.py`, `make_figures.py`, `build_hf_release.py`, `build_v3_space.py`, `build_modelscope_release.py`, `build_modelscope_studio.py`, `build_web_demo.py`, `freeze_baseline.py` | CI + pre-flight gates and release/Space builders; each gate exits non-zero on failure |
| **Training & Export (`train/`)** | `train/v25_*.py`, `train/v31_*.py` | Active ShuoTTS v3.x (`S3-v2/v3` Flow-Matching + 1.95 MB INT8 `NeuralG2P` + Vocos-24kHz) corpus, training, distillation, `P8M2` export, and blind A/B scripts |
| **Legacy Archive (`archive/v1/`)** | `archive/v1/*.py`, `archive/v1/*.sh` | Superseded v1.x Kokoro-distillation training, export, and unattended shell chain scripts kept for historical reproducibility |
| **Subdirectories** | `browser_g2p/` (JS G2P port + parity data), `native_g2p/` (`PG2P` builder), `corpus_build/` (historical v1.x corpus builders) | self-contained; see their READMEs |

## Dual-platform release (GitHub + Hugging Face + ModelScope)

Both model repositories carry the same current release. The card is maintained per platform:
`release/README.md` (Hugging Face) and `release/modelscope/README.md` (ModelScope). The browser
demo uses the same pure-static payload on both platforms; only the card differs:
`release/space/README.md` (Hugging Face Space) and `release/modelscope/studio/README.md`
(ModelScope Studio).

```bash
python3 scripts/build_v3_space.py [--upload]              # Hugging Face Space
python3 scripts/build_modelscope_release.py [--upload]    # ModelScope model (v3.2.0 only)
python3 scripts/build_modelscope_studio.py [--upload]     # ModelScope Studio (Static)
```

ModelScope uploads use the saved `modelscope login` session or `MODELSCOPE_API_TOKEN`; the Studio
script also needs `git-lfs` because the `.bin` / `.wasm` assets are LFS objects. `--upload` is
opt-in for all three builders; without it they only assemble and validate `out/...`.

The static Space/Studio builders assert the worker's `MODEL_BYTES` / `MODEL_SHA256` against the
shipped model; bump both constants when replacing `shuotts_v3.2.bin` (the cache name follows the
hash, so a stale constant fails the build rather than serving the wrong model from Cache Storage).
The default loader is cache-first with one streaming download; a 4-way Range experiment was
measured and removed because it produced no reliable speedup.

## Rules

- Run everything **from the repository root**: scripts resolve `data/`, `models/`, `out/` relative
  to CWD, not to their own file.
- Data-only test inputs belong in `tests/fixtures/`, not here. `scripts/golden_zh_en.json` is the
  one exception: it is frozen-baseline input for `golden_check.py` and its sha256 is recorded in
  `baseline/v1.2.1_manifest.json`.
- Do not add a second copy of a number or a document here; point at the owning document instead.
