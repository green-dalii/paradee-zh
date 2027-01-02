"""CI tests for Benchmark v3 (scripts/bench_v3_eval.py, Issue #20)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import bench_v3_eval as b3


def test_selftest_passes():
    assert b3.selftest() == 0


def test_pinyin_separates_homophones_from_real_errors():
    hom = b3.score_zh_multi("她看着那封信", "他看着那封信")
    assert hom["hanzi_edits"] == 1
    assert hom["pinyin_edits"] == 0
    assert hom["subst_edits"] == 0

    tone_err = b3.score_zh_multi("自动驾驶将大幅提升出行安全", "自动加驶将大幅提升出行安全")
    assert tone_err["hanzi_edits"] == 1
    assert tone_err["pinyin_edits"] == 1
    assert tone_err["subst_edits"] == 0

    real = b3.score_zh_multi("自动驾驶将大幅提升出行安全", "自动大驶将大幅提升出行安全")
    assert real["hanzi_edits"] == 1
    assert real["pinyin_edits"] == 1
    assert real["subst_edits"] == 1


def test_stratified_select_is_deterministic_and_balanced():
    pool = [{"id": f"s_{i:04d}", "text": "x" * (5 + i)} for i in range(100)]
    a = b3.stratified_select(pool, 20, seed=12345)
    b = b3.stratified_select(pool, 20, seed=12345)
    assert a == b
    assert len(a) == 20
    # Ensure all 4 quartiles are equally represented (5 each)
    q = [0, 0, 0, 0]
    for r in a:
        idx = int(r["id"].split("_")[1])
        q[idx // 25] += 1
    assert q == [5, 5, 5, 5]
