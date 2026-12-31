"""Contract test for Fair Benchmark Protocol v2 (scripts/fair_eval.py)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import fair_eval  # noqa: E402


def test_fair_eval_selftest_passes():
    assert fair_eval.selftest() == 0
