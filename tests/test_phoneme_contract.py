"""The model's alphabet is the delivery vocab — enforced at one boundary, in both runtimes.

The front ends can emit `❓` for any input symbol they cannot read (`/`, `^`, `_`, `{`, `©`, `★`, ...).
That set is open-ended, so the contract is not "enumerate the symbols": it is

  * **strict** (default): raise `OOVError` with the offending characters — a silent hole is a bug;
  * **tolerant** (`PARADEE_ZH_TOLERANT=1`, and the browser demo): drop the input characters behind
    those phonemes, re-run, record every drop in `last_dropped`, warn.

`demo/core.mjs::repairPhonemes` is the browser port of the tolerant policy and
`scripts/build_web_demo.py --verify` p6 CONTRACT runs the same battery through it. This file is the
Python half of that contract: it fails if either policy regresses.
"""
import json
import os

import pytest

BATTERY = [
    "模型在你的浏览器里跑（ONNX Runtime Web / WebAssembly）。没有服务器、没有 API、没有上传。",
    "Web / WebAssembly",
    "A/B 测试",
    "价格 ￥99 与 €20",
    "©2026 ★ 版本",
    "符号 ^_`{}[] 结束",
    "访问 https://example.com/a/b 看看",
    "Hello / 你好",
    "3/4 的人",
]


def make_tts(model_dir, **kw):
    pytest.importorskip("numpy")
    pytest.importorskip("onnxruntime")
    # Every test here goes through phonemize(), i.e. the Mandarin front end. Without misaki the
    # right answer is "not measured", not "failed": the CI contract job installs runtime deps only.
    pytest.importorskip("misaki", reason="Mandarin G2P is not installed (pip install -e '.[zh]')")
    import paradee_zh
    tts = paradee_zh.ParadeeZhEn(os.path.join(model_dir, "paradee_int8.onnx"),
                                 os.path.join(model_dir, "config.json"), threads=1, **kw)
    return tts


def test_strict_raises_and_points_at_the_tolerant_switch(model_dir):
    import paradee_zh
    tts = make_tts(model_dir, tolerant=False)
    with pytest.raises(paradee_zh.OOVError) as e:
        tts.phonemize("Web / WebAssembly", "zf_023")
    assert "PARADEE_ZH_TOLERANT=1" in str(e.value), "the error must say how to opt into repair"


def test_tolerant_output_is_always_inside_the_model_alphabet(model_dir):
    tts = make_tts(model_dir, tolerant=True)
    vocab = set(tts.vocab)
    repaired = 0
    kinds = set()
    for text in BATTERY:
        tts.last_dropped = []
        ps, _tokens = tts.phonemize(text, "zf_023")
        bad = sorted({c for c in ps if c not in vocab})
        assert not bad, f"{text!r} leaked {bad!r} into the graph"
        if tts.last_dropped:
            repaired += 1
            kinds.update(d.get("kind") for d in tts.last_dropped)
    assert repaired >= 5, f"expected the symbol rows to be repaired, got {repaired}"
    assert "oov_phoneme" in kinds, f"the unreadable symbols must be recorded, saw {kinds}"


def test_tolerant_keeps_the_user_sentence_readable(model_dir):
    # The 2026-12-02 report: this sentence used to raise "phonemes ❓ are not in the vocabulary".
    tts = make_tts(model_dir, tolerant=True)
    text = BATTERY[0]
    tts.last_dropped = []
    ps, _ = tts.phonemize(text, "zf_023")
    assert ps.strip(), "the sentence must still produce audio"
    assert len(ps) > 100
    dropped = "".join(d.get("text", "") for d in tts.last_dropped)
    assert dropped, "what was skipped must be recorded, never silent"


def test_repair_keeps_characters_that_are_readable_in_context(model_dir):
    """The 2026-12-02 lesson: an offender is a character whose REMOVAL removes bad phonemes.

    "￥" alone cannot be read (the currency rule needs the digits after it), but in "价格 ￥99" it
    has already been rewritten to "99元". Probing in isolation would drop it and delete a word.
    """
    tts = make_tts(model_dir, tolerant=True)
    tts.last_dropped = []
    ps, _ = tts.phonemize("价格 ￥99 与 €20；符号 ^_ 结束。", "zf_023")
    dropped = "".join(d.get("text", "") for d in tts.last_dropped)
    assert "￥" not in dropped and "€" not in dropped, f"over-dropped a readable symbol: {dropped!r}"
    assert "^" in dropped and "_" in dropped, f"the unreadable symbols must be dropped: {dropped!r}"
    assert ps.strip()


def test_demo_verify_contract_matches_the_python_battery():
    """The browser half runs the same battery in --verify p6; keep the lists in sync."""
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "scripts", "build_web_demo.py"), encoding="utf-8").read()
    for text in BATTERY:
        assert text.replace("'", "\\'") in src or text in src, f"verify p6 battery is missing {text!r}"
