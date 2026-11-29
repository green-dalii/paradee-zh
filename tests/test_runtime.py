"""Runtime behaviour that must not regress: graph contract, determinism, OOV, join.

Needs the 8.46 MB ONNX artifact (gitignored) but NOT the text front end: every test here goes
through synth_phonemes(), so CI can run it as soon as the release files are downloaded.
"""
import os
import sys

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("onnxruntime")


def make_tts(model_dir, **kw):
    import paradee_zh
    return paradee_zh.ParadeeZhEn(os.path.join(model_dir, "paradee_int8.onnx"),
                                  os.path.join(model_dir, "config.json"), **kw)


def test_graph_inputs_and_determinism(model_dir):
    import paradee_zh
    tts = make_tts(model_dir, threads=1)
    assert tts.voices == ["af_heart", "zf_023"]
    assert [i.name for i in tts.session.get_inputs()] == ["input_ids", "speed", "voice", "noise"]
    ps = "ㄋㄧ2ㄏㄠ3."
    a = tts.synth_phonemes(ps, voice="zf_023")
    b = tts.synth_phonemes(ps, voice="zf_023")
    assert len(a) > 0 and np.all(np.isfinite(a))
    assert np.array_equal(a, b), "same request must be byte-identical (P4 contract)"


def test_durations_match_audio(model_dir):
    import paradee_zh
    tts = make_tts(model_dir, threads=1)
    wave, durs, ids = tts._run("ㄋㄧ2ㄏㄠ3.", 1.0, "zf_023")
    assert int(durs.sum()) * paradee_zh.FRAME_HOP == len(wave)
    assert len(ids) == len("ㄋㄧ2ㄏㄠ3.") + 2


def test_oov_raises_not_silent(model_dir):
    import paradee_zh
    tts = make_tts(model_dir, threads=1)
    with pytest.raises(paradee_zh.OOVError):
        tts.synth_phonemes("♪", voice="zf_023")
