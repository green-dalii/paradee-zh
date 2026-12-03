"""The English browser G2P is a measured approximation, and the measurement is the gate.

`scripts/browser_g2p/check_en_parity.py` builds Python references with the real runtime
(`misaki.en.G2P` for English rows, `misaki.zh.ZHG2P(en_callable=…)` after `normalize_text` for
mixed rows), runs the shipped JS on the same rows, and compares. The thresholds live in that
script; this test only asserts that the gate is green and that no word was dropped.

Skipped (not failed) when Node, the English tables or the Python English extras are absent --
`PARADEE_ZH_REQUIRE_FRONTEND=1` turns those skips into failures.
"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQUIRE_FRONTEND = os.environ.get("PARADEE_ZH_REQUIRE_FRONTEND") == "1"
# The English tables are built by build_en_data.py and gitignored (they are ~9.7 MB); missing here
# means "not measured", never "failed", unless someone explicitly demands artifacts.
REQUIRE_ARTIFACTS = os.environ.get("PARADEE_ZH_REQUIRE_ARTIFACTS") == "1"
CHECK = os.path.join(ROOT, "scripts", "browser_g2p", "check_en_parity.py")
DATA = os.path.join(ROOT, "scripts", "browser_g2p", "data", "en_g2p.json")
SIZES = os.path.join(ROOT, "scripts", "browser_g2p", "data", "sizes_en.json")
NODE = os.environ.get("NODE") or shutil.which("node")


def _need(ok, why):
    if ok:
        return
    if REQUIRE_FRONTEND:
        pytest.fail(why)
    pytest.skip(why)


def _need_artifact(ok, why):
    if ok:
        return
    if REQUIRE_ARTIFACTS:
        pytest.fail(why)
    pytest.skip(why)


def _has(name):
    return importlib.util.find_spec(name) is not None


def test_en_data_sizes_are_consistent():
    _need_artifact(os.path.exists(DATA) and os.path.exists(SIZES),
                   "English G2P data missing; run scripts/browser_g2p/build_en_data.py")
    sizes = json.load(open(SIZES, encoding="utf-8"))
    assert sizes["en_g2p.json"]["bytes"] == os.path.getsize(DATA)
    stats = sizes["stats"]
    assert stats["lex"] > 100_000 and stats["oov"] > 100_000
    data = json.load(open(DATA, encoding="utf-8"))
    assert len(data["lex"]) == stats["lex"] and len(data["oov"]) == stats["oov"]
    # letters are the alphabet the acronym spelling needs
    assert sorted(data["letters"]) == sorted("ABCDEFGHIJKLMNOPQRSTUVWXYZ")


def test_en_parity_gate():
    _need(NODE, "node not found (install Node or set NODE=/path/to/node)")
    _need(_has("misaki") and _has("spacy"), "misaki/spacy missing: the Python reference cannot be built")
    _need(_has("espeakng_loader"), "espeakng-loader missing: the Python reference cannot be built")
    _need_artifact(os.path.exists(DATA),
                   "English G2P data missing; run scripts/browser_g2p/build_en_data.py")

    proc = subprocess.run([sys.executable, CHECK, "--n", "120", "--show", "0"],
                          cwd=ROOT, capture_output=True, text=True, timeout=1200)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, f"check_en_parity failed:\n{out[-4000:]}"
    for needle in ("PARITY PASS", "misses=0"):
        assert needle in out, f"missing '{needle}' in parity output:\n{out[-4000:]}"
    # Character accuracy is the stable number; parse it so the assertion names the regression.
    m = re.search(r"char_accuracy=([0-9.]+)%", out)
    assert m and float(m.group(1)) >= 99.5, f"character accuracy regressed:\n{out[-2000:]}"
