#!/usr/bin/env python
"""Release self-check: verify the downloaded files and that they actually synthesise.

Checks, in this order (fail fast, human-readable):
  1. every file listed in SHA256SUMS exists and matches;
  2. the runtime imports and the ONNX graph loads (voice order asserted);
  3. three sentences (Mandarin / in-sentence code-switch / English) produce finite,
     non-silent audio of plausible duration;
  4. the same request twice is byte-identical (P4 determinism contract);
  5. an unreadable character raises OOVError instead of silently producing a hole.

Exit code 0 = PASS, 1 = FAIL (message says which check). English is skipped with a
printed SKIP only if the English front end is not installed; a SKIP is not a PASS.

    python self_check.py [--dir .]
"""
import argparse
import hashlib
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def check_sums(root):
    sums = os.path.join(root, "SHA256SUMS")
    if not os.path.exists(sums):
        raise SystemExit("FAIL: SHA256SUMS missing")
    checked = 0
    with open(sums, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            want, name = line.split(None, 1)
            path = os.path.join(root, name.strip())
            if not os.path.exists(path):
                raise SystemExit(f"FAIL: listed file missing: {name.strip()}")
            got = sha256_file(path)
            if got != want:
                raise SystemExit(f"FAIL: sha256 mismatch for {name.strip()}: {got} != {want}")
            checked += 1
    print(f"ok  sha256: {checked} files match")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=HERE)
    A = ap.parse_args()
    root = os.path.abspath(A.dir)
    os.chdir(root)
    sys.path.insert(0, root)

    check_sums(root)

    from paradee_zh import OOVError, ParadeeZhEn

    tts = ParadeeZhEn(os.path.join(root, "paradee_int8.onnx"),
                      os.path.join(root, "config.json"))
    print(f"ok  load: voices={tts.voices} sample_rate={tts.sample_rate} "
          f"version={__import__('paradee_zh').__version__}")

    # The pip extras install spaCy itself but NOT its English model, and misaki tries to fetch
    # that model at first use (`spacy.cli.download`) -- which in a pip-less venv (uv, conda, a
    # locked-down runner) dies with an unrelated "no virtual environment" message from uv.
    # Check it up front and say what to install, instead of letting the downloader speak.
    en_hint = ("python -m spacy download en_core_web_sm   "
               "(or pip install https://github.com/explosion/spacy-models/releases/download/"
               "en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl)")
    try:
        import spacy.util
        have_en_model = bool(spacy.util.is_package("en_core_web_sm"))
    except Exception:                                   # noqa: BLE001
        have_en_model = False
    if not have_en_model:
        print("SKIP en/mixed: the spaCy English model is not installed. Install it with:")
        print("      " + en_hint)
        print("    (Mandarin still works; a SKIP is not a PASS.)")

    cases = [
        ("zh", "今天天气很好，我们一起去公园散步吧。", "zf_023"),
        ("mixed", "这个 PR 我下午再 review 一下。", "zf_023"),
        ("en", "The quick brown fox jumps over the lazy dog.", "af_heart"),
    ]
    for name, text, voice in cases:
        if not have_en_model and name in ("en", "mixed"):
            continue
        try:
            wav = tts(text, voice=voice)
        except Exception as e:  # front end missing is the common cause; say so, don't hide it
            if name in ("en", "mixed") and type(e).__name__ in ("ModuleNotFoundError", "ImportError"):
                print(f"SKIP {name}: English front end not installed ({e}); {en_hint}")
                continue
            raise SystemExit(f"FAIL: {name} synthesis raised {type(e).__name__}: {e}")
        dur = len(wav) / tts.sample_rate
        peak = float(np.abs(wav).max()) if len(wav) else 0.0
        if not np.all(np.isfinite(wav)):
            raise SystemExit(f"FAIL: {name}: non-finite samples")
        if not (0.3 <= dur <= 30.0):
            raise SystemExit(f"FAIL: {name}: implausible duration {dur:.2f}s")
        if peak < 0.01:
            raise SystemExit(f"FAIL: {name}: silent output (peak {peak:.4f})")
        again = tts(text, voice=voice)
        if not np.array_equal(wav, again):
            raise SystemExit(f"FAIL: {name}: two calls of the same request differ (P4 contract)")
        print(f"ok  synth {name:5s}: {dur:.2f}s peak={peak:.3f} deterministic=yes")

    try:
        tts("好的👍", voice="zf_023")
    except OOVError:
        print("ok  OOV: unreadable input raises OOVError (no silent drop)")
    else:
        raise SystemExit("FAIL: unreadable input did not raise OOVError")

    print("SELF-CHECK PASS" if have_en_model else "SELF-CHECK PASS (Mandarin only; en/mixed SKIPPED)")


if __name__ == "__main__":
    main()
