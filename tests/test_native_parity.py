"""Contract & parity tests for the v2.0 zero-dependency native Rust runtime (`native/`).

Skips cleanly when the native CLI / FFI library or `.tmp/native/` build artifacts have not been
built yet, so standard Python-only CI runs remain green.
"""
import json
import os
import subprocess
import sys
import wave

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(ROOT, "native", "target", "release", "paradee-cli")
FFI_LIB = os.path.join(
    ROOT,
    "native",
    "target",
    "release",
    "libparadee_ffi.dylib" if sys.platform == "darwin" else "libparadee_ffi.so",
)
MODEL_P8M = os.path.join(ROOT, ".tmp", "native", "paradee_v12.p8m")
G2P_BIN = os.path.join(ROOT, ".tmp", "native", "paradee_g2p.bin")
CONFIG = os.path.join(ROOT, "configs", "config_zh.json")
GOLDEN = os.path.join(ROOT, "scripts", "golden_zh_en.json")

_HAS_NATIVE_G2P = os.path.isfile(CLI) and os.path.isfile(G2P_BIN)
_HAS_NATIVE_FULL = _HAS_NATIVE_G2P and os.path.isfile(MODEL_P8M)
_HAS_NATIVE_FFI = os.path.isfile(FFI_LIB) and os.path.isfile(MODEL_P8M) and os.path.isfile(G2P_BIN)


@pytest.mark.skipif(not _HAS_NATIVE_G2P, reason="native paradee-cli / paradee_g2p.bin not built")
def test_native_footprint_gates():
    """v2.0 hard disk gates: binary <= 4 MB, g2p <= 8 MB, full stack <= 20 MB."""
    cli_sz = os.path.getsize(CLI)
    g2p_sz = os.path.getsize(G2P_BIN)
    assert cli_sz <= 4_000_000, f"paradee-cli {cli_sz} B > 4 MB gate"
    assert g2p_sz <= 8_000_000, f"paradee_g2p.bin {g2p_sz} B > 8 MB gate"
    if os.path.isfile(MODEL_P8M):
        m_sz = os.path.getsize(MODEL_P8M)
        assert m_sz <= 9_000_000, f"paradee_v12.p8m {m_sz} B > 9 MB gate"
        assert cli_sz + g2p_sz + m_sz <= 20_000_000, f"full stack {cli_sz + g2p_sz + m_sz} B > 20 MB gate"
    if os.path.isfile(FFI_LIB):
        ffi_sz = os.path.getsize(FFI_LIB)
        assert ffi_sz <= 2_500_000, f"libparadee_ffi {ffi_sz} B > 2.5 MB"


@pytest.mark.skipif(not _HAS_NATIVE_G2P, reason="native paradee-cli / paradee_g2p.bin not built")
def test_native_golden34_zero_oov(tmp_path):
    """All 34 golden sentences must phonemize with 0 OOV against the canonical 171-symbol vocab."""
    vocab = set(json.load(open(CONFIG, encoding="utf-8"))["vocab"].keys())
    golden = json.load(open(GOLDEN, encoding="utf-8"))
    items = golden if isinstance(golden, list) else golden.get("sentences", golden.get("items", []))
    assert len(items) >= 34

    in_p = tmp_path / "in.jsonl"
    out_p = tmp_path / "out.jsonl"
    with open(in_p, "w", encoding="utf-8") as f:
        for it in items:
            lang = "zh" if it.get("voice", "zh").startswith(("zh", "zf")) else "en"
            f.write(json.dumps({"text": it["text"], "lang": lang}, ensure_ascii=False) + "\n")

    subprocess.run(
        [CLI, "--g2p", G2P_BIN, "--phonemize-jsonl", str(in_p), "--out", str(out_p)],
        check=True,
        capture_output=True,
        text=True,
    )
    rows = [json.loads(l)["ps"] for l in open(out_p, encoding="utf-8")]
    assert len(rows) == len(items)
    for i, ps in enumerate(rows):
        assert ps.strip(), f"empty phonemes for golden #{i}"
        bad = [c for c in ps if c not in vocab]
        assert not bad, f"OOV {bad!r} in golden #{i}: {ps!r}"


@pytest.mark.skipif(not _HAS_NATIVE_FULL, reason="native paradee-cli / .p8m / g2p.bin not built")
def test_native_synth_deterministic_and_distinct_voices(tmp_path):
    """P4 determinism (two calls -> byte-identical WAV) + AGENTS #7 distinct voices."""
    w1 = tmp_path / "a1.wav"
    w2 = tmp_path / "a2.wav"
    w_en = tmp_path / "en.wav"
    cmd_zh = [CLI, "--model", MODEL_P8M, "--g2p", G2P_BIN, "--voice", "zh", "--text", "帮我 check 一下 latency。"]
    subprocess.run(cmd_zh + ["--out", str(w1)], check=True, capture_output=True)
    subprocess.run(cmd_zh + ["--out", str(w2)], check=True, capture_output=True)
    assert w1.read_bytes() == w2.read_bytes(), "native synthesis must be byte-identical across repeat calls"

    subprocess.run(
        [CLI, "--model", MODEL_P8M, "--g2p", G2P_BIN, "--voice", "en", "--text", "Hello world.", "--out", str(w_en)],
        check=True,
        capture_output=True,
    )
    for p in (w1, w_en):
        with wave.open(str(p), "rb") as wf:
            assert wf.getnchannels() == 1 and wf.getframerate() == 24000
            arr = np.frombuffer(wf.readframes(wf.getnframes()), dtype="<i2").astype(np.float32) / 32767.0
        assert len(arr) > 2400 and np.isfinite(arr).all() and np.abs(arr).max() > 0.02


@pytest.mark.skipif(not _HAS_NATIVE_FULL, reason="native paradee-cli / .p8m / g2p.bin not built")
def test_native_cli_stream_timestamps_tolerant_b1(tmp_path):
    """Verify --stream-pcm matches WAV byte-for-byte, --timestamps, --tolerant, and --b1."""
    text = "今天天气真好。我们去公园散步吧！"
    wav_p = tmp_path / "multi.wav"
    ts_p = tmp_path / "multi_ts.json"
    subprocess.run(
        [CLI, "--model", MODEL_P8M, "--g2p", G2P_BIN, "--voice", "zh", "--text", text,
         "--out", str(wav_p), "--timestamps", str(ts_p)],
        check=True,
        capture_output=True,
    )
    stream_res = subprocess.run(
        [CLI, "--model", MODEL_P8M, "--g2p", G2P_BIN, "--voice", "zh", "--text", text, "--stream-pcm"],
        check=True,
        capture_output=True,
    )
    with wave.open(str(wav_p), "rb") as wf:
        wav_pcm = wf.readframes(wf.getnframes())
    assert stream_res.stdout == wav_pcm, "--stream-pcm must emit byte-identical PCM to WAV"
    ts = json.loads(ts_p.read_text(encoding="utf-8"))
    assert len(ts) >= 12 and ts[0]["start"] == 0.0 and ts[-1]["end"] > 1.0

    # Tolerant mode strips URL + email + emoji + unsupported script and still synthesizes valid WAV
    tol_p = tmp_path / "tol.wav"
    tol_res = subprocess.run(
        [CLI, "--model", MODEL_P8M, "--g2p", G2P_BIN, "--voice", "zh", "--tolerant",
         "--text", "请访问 https://example.com/a?b=1 或 test@foo.org 👍 안녕，你好。",
         "--out", str(tol_p)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "dropped=" in tol_res.stderr and '"kind":"url"' in tol_res.stderr
    with wave.open(str(tol_p), "rb") as wf:
        assert wf.getnframes() > 12000


@pytest.mark.skipif(not _HAS_NATIVE_FFI, reason="native libparadee_ffi / .p8m / g2p.bin not built")
def test_native_ffi_python_wrapper(tmp_path):
    """Verify zero-dependency scripts/paradee_native.py C ABI wrapper."""
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    from paradee_native import ParadeeNative

    with ParadeeNative(MODEL_P8M, G2P_BIN, lib_path=FFI_LIB) as tts:
        assert tts.sample_rate == 24000
        assert len(tts.voices) == 2

        # Determinism & bilingual audio
        a1 = tts("帮我 check 一下 latency。", voice="zh")
        a2 = tts("帮我 check 一下 latency。", voice="zh")
        assert a1 == a2 and len(a1) > 24000

        # B1 switch flips single-char copula 为4 -> 为2 while keeping default OFF
        ps_d0 = tts.phonemize("这个方案为最佳选择。", voice="zh", b1=False)
        ps_b1 = tts.phonemize("这个方案为最佳选择。", voice="zh", b1=True)
        assert "为4" in ps_d0 and "为2" in ps_b1 and len(ps_d0) == len(ps_b1)

        # Strict OOV fails loudly; tolerant drops and records
        with pytest.raises(RuntimeError, match="OOV"):
            tts.phonemize("你好 👍", voice="zh", tolerant=False)
        wav_bytes = tts.synth_wav_bytes("访问 https://example.com/a?b=1 👍 你好。", voice="zh", tolerant=True)
        assert wav_bytes[:4] == b"RIFF" and len(wav_bytes) > 44
        assert any(d["kind"] == "url" for d in tts.last_dropped)
        assert any(d["kind"] == "unreadable" for d in tts.last_dropped)

        # Timestamps + distinct voices on identical phonemes
        pcm, ts = tts.with_timestamps("今天天气真好。", voice="zh", as_numpy=True)
        assert pcm.dtype == np.float32 and len(pcm) > 12000 and len(ts) >= 6
        v0 = tts.synth_phonemes("həloʊ", voice=tts.voices[0])
        v1 = tts.synth_phonemes("həloʊ", voice=tts.voices[1])
        assert v0 != v1
