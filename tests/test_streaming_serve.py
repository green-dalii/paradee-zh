"""Integration tests for ShuoTTS chunk-level streaming (Issue #6) & `shuotts serve` (Issue #14)."""
from __future__ import annotations

import http.client
import json
import socket
import subprocess
import time
import wave
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "native/target/release/shuotts"
MODEL = ROOT / "models/shuotts_v3.2/shuotts_v3.2.bin"

HAVE_NATIVE = CLI.exists() and MODEL.exists()


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.skipif(not HAVE_NATIVE, reason="requires local release `shuotts` binary and v3.2 model")
def test_chunk_stream_exact_length_and_smooth_seams(tmp_path: Path):
    text = "欢迎使用 ShuoTTS 块级流式语音合成，系统在极短延迟内即可开始输出自然流畅的音频。"
    full_wav = tmp_path / "full.wav"
    stream_wav = tmp_path / "stream.wav"

    subprocess.run(
        [str(CLI), "--model", str(MODEL), "--voice", "zh", "--text", text, "--out", str(full_wav)],
        check=True,
        capture_output=True,
    )
    res = subprocess.run(
        [
            str(CLI),
            "--model",
            str(MODEL),
            "--voice",
            "zh",
            "--text",
            text,
            "--chunk-stream",
            "--out",
            str(stream_wav),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "ttfa=" in res.stderr

    def load_f32(p: Path) -> np.ndarray:
        with wave.open(str(p)) as wf:
            assert wf.getframerate() == 24000
            assert wf.getnchannels() == 1
            return np.frombuffer(wf.readframes(wf.getnframes()), np.int16).astype(np.float32) / 32768.0

    y_full = load_f32(full_wav)
    y_stream = load_f32(stream_wav)
    assert len(y_stream) == len(y_full), f"sample count drift: {len(y_stream)} vs {len(y_full)}"
    # Verify no sharp click spikes at sample-to-sample jumps
    max_diff_full = float(np.max(np.abs(np.diff(y_full))))
    max_diff_stream = float(np.max(np.abs(np.diff(y_stream))))
    assert max_diff_stream <= max_diff_full * 1.5 + 0.05


@pytest.mark.skipif(not HAVE_NATIVE, reason="requires local release `shuotts` binary and v3.2 model")
def test_openai_serve_streaming_pcm_and_buffered_wav():
    port = _free_port()
    proc = subprocess.Popen(
        [str(CLI), "serve", "--model", str(MODEL), "--host", "127.0.0.1", "--port", str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        # Wait for server ready
        ready = False
        for _ in range(40):
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1.0)
                conn.request("GET", "/health")
                resp = conn.getresponse()
                if resp.status == 200:
                    data = json.loads(resp.read().decode())
                    assert data["status"] == "ok"
                    assert data["sample_rate"] == 24000
                    assert data["streaming"] is True
                    ready = True
                    conn.close()
                    break
                conn.close()
            except OSError:
                time.sleep(0.05)
        assert ready, "shuotts serve did not become healthy in time"

        # 1) Streaming PCM with real HTTP TTFA measurement
        t0 = time.perf_counter()
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10.0)
        payload = json.dumps(
            {
                "model": "shuotts-v3",
                "input": "你好，这是 OpenAI 兼容接口的实时流式语音测试。",
                "voice": "alloy",
                "response_format": "pcm",
                "stream": True,
            }
        )
        conn.request("POST", "/v1/audio/speech", body=payload, headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        assert resp.status == 200
        assert resp.getheader("X-ShuoTTS-Voice") == "zh"
        first_chunk = resp.read(4096)
        ttfa_http_ms = (time.perf_counter() - t0) * 1000.0
        rest = resp.read()
        conn.close()
        total_pcm = first_chunk + rest
        assert len(total_pcm) > 24000  # > 0.5s of s16le 24kHz audio
        assert ttfa_http_ms < 250.0, f"HTTP TTFA too slow: {ttfa_http_ms:.1f} ms"

        # 2) Buffered WAV
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10.0)
        payload_wav = json.dumps(
            {
                "model": "tts-1",
                "input": "Streaming edge TTS works cleanly.",
                "voice": "nova",
                "response_format": "wav",
                "stream": False,
            }
        )
        conn.request("POST", "/v1/audio/speech", body=payload_wav, headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        assert resp.status == 200
        assert resp.getheader("X-ShuoTTS-Voice") == "en"
        wav_bytes = resp.read()
        conn.close()
        assert wav_bytes[:4] == b"RIFF"
        assert wav_bytes[8:12] == b"WAVE"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
