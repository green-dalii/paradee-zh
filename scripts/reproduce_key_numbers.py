#!/usr/bin/env python3
"""Recompute the headline numbers printed on the model card from the frozen artifacts.

    python scripts/reproduce_key_numbers.py            # uses out/eval/* and models/*
    python scripts/reproduce_key_numbers.py --strict   # exit 1 if any number is MISSING

Three-valued result per row: OK (matches the card), MISMATCH (card is wrong), MISSING
(the artifact needed to check it is not on this machine -- never silently treated as OK).
This is the public counterpart of the internal probes under .tmp/bench/: the numbers in
release/README.md must be reproducible from files a contributor is allowed to have.
"""
import argparse
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# value, tolerance, source artifact, path inside that artifact
EXPECT = [
    ("int8 bytes", 8462409, 0, "models/paradee_zh_en_v1.2.1/paradee_int8.onnx", None),
    ("zh CER", 0.0849, 0.0002, "out/eval/g3_v12/report.json", "cer_student.zh.cer_mean"),
    ("zh CER teacher", 0.0884, 0.0002, "out/eval/g3_v12/report.json", "cer_teacher.zh.cer_mean"),
    ("cs CER (whisper)", 0.0379, 0.0002, "out/eval/g3_v12/report.json", "cs_student.cs.cer_mean"),
    ("cs recall", 0.8467, 0.0002, "out/eval/g3_v12/report.json", "cs_student.cs.latin_recall_mean"),
    ("UTMOS zh", 3.5717, 0.002, "out/eval/g3_v12/report.json", "utmos_student.zh.mos_mean"),
    ("UTMOS zh teacher", 3.9522, 0.002, "out/eval/g3_v12/report.json", "utmos_teacher.zh.mos_mean"),
    ("UTMOS en", 4.3791, 0.002, "out/eval/g3_v12/report.json", "utmos_student.en.mos_mean"),
    ("CAM++ zh", 0.9445, 0.002, "out/eval/g3_v12/report.json", "spk.zh.vs_ref_mean"),
    ("en WER", 0.0331, 0.0002, "out/reports/wer_en_v12.json", "arms.student.corpus_wer"),
    ("en WER teacher", 0.0345, 0.0002, "out/reports/wer_en_v12.json", "arms.teacher.corpus_wer"),
]


def dig(obj, path):
    if not path:
        return obj
    for k in path.split("."):
        if isinstance(obj, list):
            obj = obj[int(k)]
        else:
            obj = obj[k]
    return obj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    A = ap.parse_args()
    missing = 0
    bad = 0
    for name, want, tol, rel, path in EXPECT:
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p):
            print(f"MISSING {name:18s} (no {rel})")
            missing += 1
            continue
        if rel.endswith(".onnx"):
            got = os.path.getsize(p)
            src = "size"
        else:
            try:
                got = float(dig(json.load(open(p, encoding="utf-8")), path))
            except Exception as e:
                print(f"MISSING {name:18s} ({rel}: {path} -> {type(e).__name__})")
                missing += 1
                continue
            src = path
        if abs(got - want) <= tol:
            print(f"ok      {name:18s} {got:>12.6g} == {want:g}   [{rel}:{src}]")
        else:
            print(f"MISMATCH {name:17s} {got:>12.6g} != {want:g}   [{rel}:{src}]")
            bad += 1
    print(f"\n{bad} mismatch, {missing} missing")
    return 1 if bad or (A.strict and missing) else 0


if __name__ == "__main__":
    sys.exit(main())
