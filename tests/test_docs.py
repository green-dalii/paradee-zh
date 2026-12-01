"""Documentation and canonical-config contract.

These run everywhere (no model, no front end) and fail when the public documentation layer or the
tracked config drifts. They complement scripts/check_docs_i18n.py: the script is the release gate,
this is the cheap test that runs in every pytest invocation.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def test_english_default_and_chinese_counterpart():
    assert os.path.exists(os.path.join(ROOT, "README.md"))
    assert os.path.exists(os.path.join(ROOT, "README.zh-CN.md"))
    en, zh = read("README.md"), read("README.zh-CN.md")
    assert "](README.zh-CN.md)" in en
    assert "](README.md)" in zh
    assert "README.en.md" not in en


def test_required_public_docs_exist():
    for rel in ("CONTRIBUTING.md", "CONTRIBUTING.zh-CN.md", "CODE_OF_CONDUCT.md", "SUPPORT.md",
                "SECURITY.md", "docs/README.md", "docs/en/quickstart.md", "docs/en/api.md",
                "docs/en/faq.md", "docs/en/deployment.md", "release/README.md"):
        assert os.path.exists(os.path.join(ROOT, rel)), rel


def test_tracked_config_matches_model_contract():
    cfg = json.load(open(os.path.join(ROOT, "configs", "config_zh.json"), encoding="utf-8"))
    assert cfg["n_token"] == 178
    assert len(cfg["vocab"]) == 171
    assert cfg["voices"] == ["af_heart", "zf_023"]
    assert cfg["languages"] == {"af_heart": "en-us", "zf_023": "zh"}
    assert cfg["sample_rate"] == 24000
