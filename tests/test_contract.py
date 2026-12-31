"""Release contract: files that must exist, model metadata, version and hygiene.

These tests need no model weights and no front end, so CI runs them on every push.
They are the cheapest possible defence against "we shipped a directory that is missing the
license / has the wrong voice order / whose version drifted from the runtime".
"""
import json
import os
import re
import tomllib

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "models", "paradee_zh_en_v1.2.1", "config.json")


def test_root_release_files_exist():
    for name in ("LICENSE", "NOTICE", "THIRD_PARTY_LICENSES.md", "pyproject.toml",
                 "reference/research/hf-release-readiness.md", "release/README.md",
                 "release/example.py", "release/self_check.py", "release/requirements.txt",
                 "release/samples.json", "scripts/build_hf_release.py",
                 "scripts/asr_en_wer.py"):
        assert os.path.exists(os.path.join(ROOT, name)), f"missing release file: {name}"


def test_license_is_apache():
    head = open(os.path.join(ROOT, "LICENSE"), encoding="utf-8").read(400)
    assert "Apache License" in head and "Version 2.0" in head


def test_package_version_matches_runtime():
    py = tomllib.load(open(os.path.join(ROOT, "pyproject.toml"), "rb"))
    assert py["project"]["name"] == "paradee-zh"
    assert py["project"]["dynamic"] == ["version"]
    sys_path = os.path.join(ROOT, "scripts")
    import sys
    sys.path.insert(0, sys_path)
    import paradee_zh
    assert paradee_zh.__version__ == "1.2.1"
    assert py["project"]["dependencies"], "runtime dependencies must be declared"


def test_config_vocab_and_voice_contract():
    if not os.path.exists(CONFIG):
        pytest.skip("config.json not present (artifacts are gitignored)")
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    assert cfg["n_token"] == 178
    assert len(cfg["vocab"]) == 171
    ids = sorted(cfg["vocab"].values())
    unused = sorted(set(range(cfg["n_token"])) - set(ids))
    assert unused == [0, 8, 26, 27, 28, 29, 174], f"slot contract changed: {unused}"
    assert cfg["voices"] == ["af_heart", "zf_023"]
    assert cfg["languages"] == {"af_heart": "en-us", "zf_023": "zh"}
    assert cfg["sample_rate"] == 24000
    assert cfg["teacher"] == "hexgrad/Kokoro-82M-v1.1-zh"


def test_card_front_matter():
    text = open(os.path.join(ROOT, "release", "README.md"), encoding="utf-8").read()
    assert text.startswith("---\n")
    front = text.split("---\n", 2)[1]
    for key in ("license: apache-2.0", "pipeline_tag: text-to-speech", "library_name: onnx",
                "  - zh", "  - en", "base_model:"):
        assert key in front, f"model card front matter missing {key!r}"


def test_samples_manifest():
    spec = json.load(open(os.path.join(ROOT, "release", "samples.json"), encoding="utf-8"))
    assert spec["version"] == "1.2.1"
    assert len(spec["items"]) >= 6
    for it in spec["items"]:
        assert re.fullmatch(r"[0-9a-f]{64}", it["sha256"]), it
        assert it["file"].startswith("samples/")
        assert it["voice"] in ("zf_023", "af_heart")


def test_no_local_absolute_paths_in_tracked_docs():
    """A public repo must not leak /Users/<name>; it also makes every command copy-pasteable."""
    offenders = []
    for dirpath, dirnames, names in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in
                       (".git", "vendor", ".tmp", "out", "checkpoints", "models", "hf",
                        "data", ".venvs", "__pycache__", "node_modules", "target")]
        for n in names:
            if not n.endswith((".md", ".py", ".sh", ".toml", ".yml", ".yaml", ".cff", ".json")):
                continue
            p = os.path.join(dirpath, n)
            try:
                txt = open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            # these two files contain the pattern by design (they are the checkers)
            if n in ("test_contract.py", "check_release_hygiene.py"):
                continue
            if "/Users/" in txt or "/home/" in txt:
                offenders.append(os.path.relpath(p, ROOT))
    assert not offenders, f"absolute local paths in: {offenders}"

def test_default_en_extra_is_torch_free():
    """`en` must not pull torch (it did until 2026-12-01: 566 MiB, never imported).

    The runtime only imports spaCy (`en_core_web_sm` is a tok2vec pipeline). If a future edit
    switches the extra back to `misaki[en]`, `spacy-curated-transformers` -> curated-transformers
    -> torch comes back. The heavy stack is `en-full`, by design.
    """
    import tomllib
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as f:
        extra = tomllib.load(f)["project"]["optional-dependencies"]
    en = " ".join(extra["en"]).lower()
    assert "misaki[en]" not in en, "the en extra must not use misaki[en] (pulls torch)"
    assert "spacy-curated-transformers" not in en, "torch comes back through spacy-curated-transformers"
    assert "torch" not in en, "the default en extra must stay torch-free; use en-full for the heavy stack"
    assert any("misaki[en]" in d.lower() for d in extra["en-full"]), "en-full must keep the heavy stack"


def test_normalize_text_v301_regressions():
    """Step 1 TN regressions (GitHub #1): alphanumeric hyphens, × multiplier vs multiply, versions."""
    import sys
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import paradee_zh

    n = paradee_zh.normalize_text
    assert n("Public-400 实测", "zh") == "Public 400 实测"
    assert n("超越 Kokoro-82M", "zh") == "超越 Kokoro 82M"
    assert n("Qwen3-0.6B 与 GPT-4", "zh") == "Qwen3 0.6B 与 GPT 4"
    assert n("单核 39.5× 实时", "zh") == "单核 39.5倍 实时"
    assert n("提速 4×，更快", "zh") == "提速 4倍，更快"
    assert n("尺寸 2.4×1.2×0.9 米", "zh") == "尺寸 2.4乘以1.2乘以0.9 米"
    assert n("ShuoTTS v3.0.0 发布", "zh") == "ShuoTTS v 3点0点0 发布"
    # True negatives, ISO dates, ranges, and English passthrough stay intact
    assert n("气温从 -5℃ 回升到 12℃", "zh") == "气温从 负5摄氏度 回升到 12摄氏度"
    assert n("2026-08-14 发布", "zh") == "2026年8月14日发布"
    assert n("需要 3-5 天", "zh") == "需要 3到5 天"
    assert n("Public-400 -5", "en") == "Public-400 -5"


def test_normalize_text_v32_structural_fst():
    """Issue #9A: generalizable context-sensitive structural FST (dot, +, =, <, >)."""
    import sys
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import paradee_zh

    n = paradee_zh.normalize_text
    assert n("shuotts_wasm.wasm 998 KB + shuotts_v3.1", "zh") == "shuotts_wasm 点 wasm 998 KB 加 shuotts_v3.1"
    assert n("shuotts_v3.1.bin 29.94 MiB", "zh") == "shuotts_v3.1 点 bin 29.94 MiB"
    assert n("v3.1.0.bin 已发布", "zh") == "v 3点1点0 点 bin 已发布"
    assert n("访问 api.github.com 与 demo/index.html", "zh") == "访问 api 点 github 点 com 与 demo/index 点 html"
    assert n("a + b = c，3 + 5 = 8", "zh") == "a 加 b 等于 c，3 加 5 等于 8"
    assert n("v3.2+ 提速，延迟 < 1 ms，准确率 >= 99%", "zh") == "v3.2加 提速，延迟 小于 1 ms，准确率 大于等于 99%"
    assert n("C++ 与 CAM++", "zh") == "C加加 与 CAM加加"
    # Guards: abbreviations, sentence periods, markup tags, divider lines, English passthrough
    assert n("例如 e.g. 和 U.S. 保持原样", "zh") == "例如 e.g. 和 U.S. 保持原样"
    assert n("停顿标签 <pause:300ms> 不被破坏", "zh") == "停顿标签 <pause:300ms> 不被破坏"
    assert n("分割线 === 不读等于", "zh") == "分割线 === 不读等于"
    assert n("shuotts_wasm.wasm + v3.1", "en") == "shuotts_wasm.wasm + v3.1"
