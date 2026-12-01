# configs — canonical tracked configuration

`config_zh.json` is the **canonical configuration for the released model** (2,502 B, Apache-2.0):
voice table, 171-symbol / 178-slot vocabulary, sample rate, teacher id. It is byte-identical to
`config.json` in the release package.

Why it is tracked even though `data/` is not: tests and CI need it, and a reader who downloads only
`paradee_int8.onnx` from the release needs a config to run it. The generated working copy used by
the training pipeline is still `data/config_zh.json` (produced by `scripts/make_configs.py` from the
teacher configs); this directory is the reference copy, safe to publish.

If the teacher or the voice list changes, regenerate `data/config_zh.json`, copy it here, and rerun
`python scripts/check_docs_i18n.py` + `python -m pytest -q`. The G2P golden hashes in
`tests/test_g2p.py` are computed against this file, so a silent config change fails the tests.
