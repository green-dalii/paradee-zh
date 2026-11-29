"""Front-end golden hashes: text -> phonemes must stay identical across releases.

The distillation corpus was generated with exactly these phoneme strings. If the G2P drifts,
the model silently reads something it was never trained on; that is the failure mode this test
exists for. Skipped when misaki is not installed (CI installs it only in the optional job).

Regenerate ONLY when the G2P is intentionally changed, and re-run the corpus gates if you do.
"""
import hashlib

import pytest

pytest.importorskip("misaki")

# (name, text, voice, sha256 of the phoneme string)
GOLDEN = [
    ("zh", "今天天气很好，我们一起去公园散步吧。", "zf_023", "8a60044f4a6c528297bfc2673b197dbb25b8ff0861a5245d8a08e1cf8c1c6735"),
    ("mixed", "这个 PR 我下午再 review 一下。", "zf_023", "55c6316ed09bbe32752d8baf13287c3754d11dba7c9b24ca8fdae87a2397c068"),
    ("numbers", "订单金额是 1,280 元。", "zf_023", "6830bcf82777b01d1f749779a9fa29bd50d2efdd698f9371cf70ce4697edb4f4"),
    ("en", "The quick brown fox jumps over the lazy dog.", "af_heart", "8309d965300d8ea409943022260ad773bad862080e747a38e5e3140153aaf6c7"),
    ("cs", "把这个 API 的 latency 从 120 毫秒降到 80 毫秒。", "zf_023", "1407252c7c4ecdd7e8688680b54cdc2facc83cb4721a2700a707ecb3ee7b82c1"),
    ("simple", "你好，世界。", "zf_023", "bae6b9342a00b168177ac95ff920056a7631623aa4405d43a7d6a7fee493b5f4"),
]


@pytest.mark.parametrize("name,text,voice,want", GOLDEN)
def test_golden_phonemes(model_dir, name, text, voice, want):
    import paradee_zh
    tts = paradee_zh.ParadeeZhEn.phonemize_only(model_dir + "/config.json")
    ps, _ = tts.phonemize(text, voice)
    got = hashlib.sha256(ps.encode()).hexdigest()
    assert got == want, f"{name}: phonemes changed: {ps!r}"


def test_oov_input_raises(model_dir):
    import paradee_zh
    tts = paradee_zh.ParadeeZhEn.phonemize_only(model_dir + "/config.json")
    with pytest.raises(paradee_zh.OOVError):
        tts.phonemize("好的👍", "zf_023")
