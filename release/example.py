#!/usr/bin/env python
"""Minimal release example: 8 lines to audio, no training code, no torch.

    python example.py                       # synthesises samples/example_zh.wav (+ en, mixed)
    python example.py --text "你好" --voice zh --out out.wav

Requires: numpy, onnxruntime, and (for the text front end) misaki + pypinyin + jieba.
That is all: pip install -r requirements.txt
"""
import argparse
import os
import sys
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from paradee_zh import ParadeeZhEn  # noqa: E402  (local module, shipped next to this file)


def write_wav(path, wav, sr=24000):
    pcm = np.clip(wav, -1.0, 1.0)
    pcm = (pcm * 32767.0).astype("<i2")
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with wave.open(path, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes(pcm.tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--onnx", default=os.path.join(HERE, "paradee_int8.onnx"))
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--text", default=None)
    ap.add_argument("--voice", default="zh", help="'zh'/'en' or a voice name from config.json")
    ap.add_argument("--out", default=None)
    A = ap.parse_args()

    tts = ParadeeZhEn(A.onnx, A.config)

    if A.text is not None:
        wav = tts(A.text, voice=A.voice)
        out = A.out or "out.wav"
        write_wav(out, wav, tts.sample_rate)
        print(f"{out}: {len(wav) / tts.sample_rate:.2f} s, {len(wav)} samples")
        return

    demos = [
        ("example_zh.wav", "今天天气很好，我们一起去公园散步吧。", "zh"),
        ("example_mixed.wav", "这个 PR 我下午再 review 一下，CI 通过就 merge。", "zh"),
        ("example_en.wav", "The quick brown fox jumps over the lazy dog.", "en"),
    ]
    for name, text, voice in demos:
        wav = tts(text, voice=voice)
        out = os.path.join(HERE, "samples", name)
        write_wav(out, wav, tts.sample_rate)
        print(f"{out}: {len(wav) / tts.sample_rate:.2f} s  [{voice}] {text}")


if __name__ == "__main__":
    main()
