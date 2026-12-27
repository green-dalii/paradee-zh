"""shuotts.py -- Zero-dependency Python API for ShuoTTS v3.0.0 pure-Rust native runtime.

Uses Python standard library (`ctypes`) ONLY — zero numpy required, zero PyTorch, zero ONNX Runtime,
zero spaCy, zero espeak-ng, zero GPL. Works on bare system `/usr/bin/python3`.

Quickstart:
    from shuotts import ShuoTTS

    tts = ShuoTTS("shuotts_v3.0.bin")
    tts.to_wav("你得做个称职的母亲，帮我 check 一下 latency！", "out.wav")
"""
from paradee_native import (  # noqa: F401
    FLAG_B1,
    FLAG_NO_PRENORM,
    FLAG_READING_REV,
    FLAG_TOLERANT,
    ParadeeNative as ShuoTTS,
    __version__,
)

__all__ = [
    "ShuoTTS",
    "__version__",
    "FLAG_NO_PRENORM",
    "FLAG_READING_REV",
    "FLAG_B1",
    "FLAG_TOLERANT",
]
