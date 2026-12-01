"""Test bootstrap: make the repo's scripts/ importable without installing the package."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

MODEL_DIR = os.environ.get("PARADEE_ZH_MODEL_DIR", os.path.join(ROOT, "models", "paradee_zh_en_v1.2.1"))

# The tracked canonical config comes first so CI (which has no gitignored artifacts) can run the
# front-end tests; the local working copy and the deployed package are fallbacks.
CONFIG_CANDIDATES = [
    os.path.join(ROOT, "configs", "config_zh.json"),
    os.path.join(ROOT, "data", "config_zh.json"),
    os.path.join(MODEL_DIR, "config.json"),
]


@pytest.fixture(scope="session")
def model_dir():
    if not os.path.exists(os.path.join(MODEL_DIR, "paradee_int8.onnx")):
        pytest.skip(f"model artifacts not present ({MODEL_DIR}); release tests need the ONNX file")
    return MODEL_DIR


@pytest.fixture(scope="session")
def config_path():
    for p in CONFIG_CANDIDATES:
        if os.path.exists(p):
            return p
    pytest.skip("no config.json found (configs/config_zh.json is tracked; this should not happen)")
