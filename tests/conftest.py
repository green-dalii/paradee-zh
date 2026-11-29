"""Test bootstrap: make the repo's scripts/ importable without installing the package."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

MODEL_DIR = os.environ.get("PARADEE_ZH_MODEL_DIR", os.path.join(ROOT, "models", "paradee_zh_en_v1.2.1"))


@pytest.fixture(scope="session")
def model_dir():
    if not os.path.exists(os.path.join(MODEL_DIR, "paradee_int8.onnx")):
        pytest.skip(f"model artifacts not present ({MODEL_DIR}); release tests need the ONNX file")
    return MODEL_DIR
