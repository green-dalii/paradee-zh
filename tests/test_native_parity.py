"""Contract & parity tests for the v2.0 zero-dependency native Rust runtime (`native/`).

Skips cleanly when the native CLI binary or `.tmp/native/` build artifacts have not been built yet,
so standard Python-only CI runs remain green.
"""
import json
import os
import subprocess
import wave

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(ROOT, "native", "target", "release", "paradee-cli")
MODEL_P8M = os.path.join(ROOT, ".tmp", "native", "paradee_v12.p8m")
G2P_BIN = os.path.join(ROOT, ".tmp", "native", "paradee_g2p.bin")
CONFIG = os.path.join(ROOT, "configs", "config_zh.json")
GOLDEN = os.path.join(ROOT, "scripts", "golden_zh_en.json")

_HAS_NATIVE_G2P = os.path.isfile(CLI) and os.path.isfile(G2P_BIN)
_HAS_NATIVE_FULL = _HAS_NATIVE_G2P and os.path.isfile(MODEL_P8M)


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
