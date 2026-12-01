#!/usr/bin/env python3
"""Measure the four size columns of the horizontal benchmark, once, reproducibly.

The table used to print one size number per system, and that number meant different things in
different rows (our 8.46 MB is weights only; a competitor's "117 MB" may include its front end).
A reader comparing those cells is comparing different quantities. This script measures all four
columns the same way for every system:

  params   weight tensors (counted, or the model card's published number with the source named)
  weights  the model files on disk
  runtime  weights + required front-end data (dictionaries, speaker embeddings) + inference engine
           library -- i.e. the files that must exist on the device to synthesise one sentence
  install  a fresh venv with the system's documented install, plus the model files

Every path is explicit. A missing file is an error, never a silent zero.

Usage:
    $PY scripts/bench_size.py                 # measure, write release/benchmarks/sizes.json
    $PY scripts/bench_size.py --check         # re-measure and diff the committed file
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.expanduser("~/.cache/paradee-bench")
HF = os.path.join(os.path.expanduser(os.environ.get("HF_HOME") or "~/.cache/huggingface"), "hub")
OUT = os.path.join(ROOT, "release", "benchmarks", "sizes.json")


def _sz(path):
    """Recursive size of a file or directory (0 for an absent path is NOT allowed: callers check)."""
    if os.path.isfile(path):
        return os.path.getsize(path)
    total = 0
    for dirpath, _, files in os.walk(path):
        for f in files:
            p = os.path.join(dirpath, f)
            if os.path.isfile(p) and not os.path.islink(p):
                total += os.path.getsize(p)
    return total


def _sum(paths, label, optional=False):
    """Sum a list of paths. A missing required path raises; optional ones are reported as missed."""
    total, missed = 0, []
    for p in paths:
        hits = [p] if os.path.exists(p) else glob.glob(p)
        if not hits:
            if optional:
                missed.append(p)
                continue
            raise SystemExit(f"{label}: required path missing: {p}")
        total += sum(_sz(h) for h in hits)
    return total, missed


def _venv(system):
    p = os.path.join(CACHE, system, "venv")
    if not os.path.isdir(p):
        raise SystemExit(f"{system}: no install venv at {p}; build it first (release/benchmarks/README.md)")
    return p


def _hf(repo, *rel):
    slug = "models--" + repo.replace("/", "--")
    snaps = sorted(glob.glob(os.path.join(HF, slug, "snapshots", "*")))
    for s in reversed(snaps):
        if all(os.path.exists(os.path.join(s, r)) for r in rel):
            return os.path.join(s, *rel)
    raise SystemExit(f"Hugging Face snapshot for {repo} missing ({rel}); run the download commands")


def spec():
    """One entry per system: what counts as weights / front end / engine / install."""
    return {
        "ours": {
            "params_m": 7.885, "params_source": "model card (7.885 M)",
            "weights": [os.path.join(ROOT, "models/paradee_zh_en_v1.2.1/paradee_int8.onnx")],
            # zh front end data (pypinyin phrase table + jieba dict), en front end (spaCy model,
            # espeak-ng dylib), and the ONNX Runtime shared library.
            "frontend": [
                os.path.join(_venv("ours"), "lib/python*/site-packages/pypinyin/*.py"),
                os.path.join(_venv("ours"), "lib/python*/site-packages/pypinyin/*.json"),
                os.path.join(_venv("ours"), "lib/python*/site-packages/jieba/dict.txt"),
                os.path.join(_venv("ours"), "lib/python*/site-packages/cn2an"),
                os.path.join(_venv("ours"), "lib/python*/site-packages/misaki"),
                os.path.join(_venv("ours"), "lib/python*/site-packages/espeakng_loader"),
                os.path.join(_venv("ours"), "lib/python*/site-packages/en_core_web_sm"),
            ],
            "engine": [os.path.join(_venv("ours"), "lib/python*/site-packages/onnxruntime")],
            "install": [_venv("ours")],
        },
        "kokoro82m": {
            "params_m": 82.0, "params_source": "model card (82 M)",
            "weights": [_hf("hexgrad/Kokoro-82M-v1.1-zh", "kokoro-v1_1-zh.pth"),
                        _hf("hexgrad/Kokoro-82M", "kokoro-v1_0.pth")],
            "frontend": [os.path.join(_venv("kokoro82m"), "lib/python*/site-packages/misaki"),
                         os.path.join(_venv("kokoro82m"), "lib/python*/site-packages/espeakng_loader"),
                         os.path.join(_venv("kokoro82m"), "lib/python*/site-packages/en_core_web_sm")],
            "engine": [os.path.join(_venv("kokoro82m"), "lib/python*/site-packages/torch")],
            "install": [_venv("kokoro82m")],
        },
        "piper": {
            "params_m": 15.65, "params_source": "sum(onnx initializers), measured 2026-12-01",
            "weights": [os.path.join(CACHE, "piper/voices/zh_CN-huayan-medium.onnx"),
                        os.path.join(CACHE, "piper/voices/en_US-lessac-medium.onnx")],
            "frontend": [os.path.join(_venv("piper"), "lib/python*/site-packages/piper"),
                         os.path.join(_venv("piper"), "lib/python*/site-packages/espeakng_loader")],
            "engine": [os.path.join(_venv("piper"), "lib/python*/site-packages/onnxruntime")],
            "install": [_venv("piper")],
        },
        "melotts": {
            "params_m": None, "params_source": "sum(p.numel()) of the ZH checkpoint, read from stats.json",
            "weights": [_hf("myshell-ai/MeloTTS-Chinese", "checkpoint.pth"),
                        _hf("myshell-ai/MeloTTS-English-v3", "checkpoint.pth")],
            # BERT prosody models are required at inference (ZH: multilingual-uncased, EN: base),
            # plus the unidic dictionary the JA module imports at package import time.
            "frontend": [os.path.join(HF, "models--bert-base-multilingual-uncased"),
                         os.path.join(HF, "models--bert-base-uncased"),
                         os.path.join(_venv("melotts"), "lib/python*/site-packages/unidic/dicdir"),
                         os.path.join(CACHE, "nltk_data")],
            "engine": [os.path.join(_venv("melotts"), "lib/python*/site-packages/torch")],
            "install": [_venv("melotts")],
        },
        "primetts21": {
            "params_m": 37.9, "params_source": "model card (37.9 M deploy)",
            "weights": [_hf("Luigi/PrimeTTS", "v21_mbistft_16k/primetts_v21_3voice.onnx")],
            # g2pw's 600 MB polyphone model + g2p_en's cmudict are part of its documented front end.
            "frontend": [os.path.join(CACHE, "primetts/G2PWModel"),
                         os.path.join(CACHE, "nltk_data")],
            "engine": [os.path.join(_venv("primetts"), "lib/python*/site-packages/onnxruntime"),
                       os.path.join(_venv("primetts"), "lib/python*/site-packages/torch")],
            "install": [_venv("primetts")],
        },
    }


def measure():
    out = {"measured_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "method": ("params = count or model card; weights = model files; runtime = weights + "
                      "required front-end data + inference engine library; install = fresh venv + "
                      "models. Strict: a missing required path aborts instead of reporting 0."),
           "systems": {}}
    for name, sp in spec().items():
        w, _ = _sum(sp["weights"], f"{name}/weights")
        f_, f_missed = _sum(sp["frontend"], f"{name}/frontend", optional=True)
        e, _ = _sum(sp["engine"], f"{name}/engine")
        inst, _ = _sum(sp["install"], f"{name}/install")
        # install = venv + weights + only the data that lives OUTSIDE the venv (front-end data
        # already inside the venv must not be counted twice).
        venv = os.path.abspath(sp["install"][0])
        outside = [x for x in sp["frontend"] + sp["engine"]
                   if not os.path.abspath(x if not any(ch in x for ch in "*?[") else os.path.dirname(x)).startswith(venv)]
        extra, _ = _sum(outside, f"{name}/install-extra", optional=True)
        params = sp["params_m"]
        if params is None:
            st = os.path.join(ROOT, "out/bench/p13", name, "stats.json")
            params = json.load(open(st))["params_m"]
        out["systems"][name] = {
            "params_m": params, "params_source": sp["params_source"],
            "weights_bytes": w, "frontend_bytes": f_, "runtime_bytes": w + f_ + e,
            "install_bytes": inst + w + extra,
            "engine_bytes": e,
            "frontend_missing_optional": [os.path.basename(m) for m in f_missed],
        }
        s = out["systems"][name]
        print(f"{name:10s} params {s['params_m']:>7g} M | weights {w/2**20:9.1f} MiB | "
              f"runtime {s['runtime_bytes']/2**20:9.1f} MiB | install {s['install_bytes']/2**20:9.1f} MiB")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="re-measure and diff the committed file")
    A = ap.parse_args()
    got = measure()
    if A.check:
        if not os.path.exists(OUT):
            raise SystemExit(f"{OUT} missing")
        old = json.load(open(OUT))
        bad = []
        for name, cur in got["systems"].items():
            prev = (old.get("systems") or {}).get(name) or {}
            for k in ("params_m", "weights_bytes", "runtime_bytes"):
                if prev.get(k) != cur[k]:
                    bad.append(f"{name}.{k}: {prev.get(k)} -> {cur[k]}")
        if bad:
            raise SystemExit("size drift:\n  " + "\n  ".join(bad))
        print("SIZES OK (no drift)")
        return 0
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(got, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
