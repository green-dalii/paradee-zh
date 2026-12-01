#!/usr/bin/env python
"""Assemble the HuggingFace release directory from the frozen v1.2.1 artifacts.

The release is built, never hand-copied: one command produces the exact directory that
gets uploaded, verifies every hash, regenerates the sample audio and runs the user-facing
self-check against the staged files (not against the training tree).

    python scripts/build_hf_release.py                 # build + verify
    python scripts/build_hf_release.py --check         # verify an existing staging dir
    python scripts/build_hf_release.py --no-fp32       # int8 only

Layout produced (flat, because the runtime expects paradee_int8.onnx next to config.json):

    README.md  config.json  paradee_int8.onnx  paradee_fp32.onnx  tokens.txt
    paradee_zh.py  example.py  self_check.py  requirements.txt
    LICENSE  NOTICE  THIRD_PARTY_LICENSES.md  VERSION.txt  SHA256SUMS
    samples/*.wav  samples.json

Guarantees checked here (any failure = non-zero exit, no partial "success"):
  * int8 size gate <= 9,000,000 B;
  * config sha256 matches baseline/v1.2.1_manifest.json when present;
  * every sample wav is byte-identical to the sha256 recorded in release/samples.json;
  * staged self_check.py passes (sha256 -> load -> 3 sentences -> determinism -> OOV).
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = "1.2.1"
RELEASE_DATE = "2026-11-29"
SIZE_GATE = 9_000_000


def sha256(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def write_wav(path, wav, sr):
    pcm = (np.clip(wav, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(path, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes(pcm.tobytes())


def copy(src, dst_dir, name=None):
    dst = os.path.join(dst_dir, name or os.path.basename(src))
    shutil.copy2(src, dst)
    return dst


def write_tokens(config, staging):
    vocab = config["vocab"]
    lines = [f"{sym} {idx}" for sym, idx in sorted(vocab.items(), key=lambda kv: kv[1])]
    path = os.path.join(staging, "tokens.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def build(args):
    model_dir = os.path.abspath(args.model_dir)
    staging = os.path.abspath(args.out)
    if os.path.exists(staging):
        shutil.rmtree(staging)
    os.makedirs(os.path.join(staging, "samples"), exist_ok=True)

    onnx = os.path.join(model_dir, "paradee_int8.onnx")
    config_path = os.path.join(model_dir, "config.json")
    for p in (onnx, config_path):
        if not os.path.exists(p):
            raise SystemExit(f"missing artifact: {p}")
    size = os.path.getsize(onnx)
    if size > SIZE_GATE:
        raise SystemExit(f"int8 size gate FAILED: {size} > {SIZE_GATE}")
    print(f"ok  size gate: {size} B <= {SIZE_GATE}")

    config = json.load(open(config_path, encoding="utf-8"))
    if len(config["vocab"]) != 171 or config.get("n_token") != 178:
        raise SystemExit("config contract failed: expected 171 symbols / 178 slots")

    # frozen-artifact identity
    man = os.path.join(ROOT, "baseline", f"v{VERSION}_manifest.json")
    if os.path.exists(man):
        want = json.load(open(man, encoding="utf-8"))
        entry = None
        for f in want.get("files", []):
            if f.get("path", "").endswith("config.json"):
                entry = f
        if entry and entry.get("sha256") and entry["sha256"] != sha256(config_path):
            raise SystemExit("config.json sha256 differs from baseline manifest")
        print("ok  baseline: config.json matches baseline manifest")

    copy(onnx, staging)
    copy(config_path, staging)
    if not args.no_fp32:
        fp32 = os.path.join(args.fp32_dir, "paradee.onnx")
        if os.path.exists(fp32):
            copy(fp32, staging, "paradee_fp32.onnx")
            print(f"ok  fp32: {os.path.getsize(fp32)} B")
        else:
            print(f"WARN fp32 not found at {fp32}; release will be int8-only")

    for name, src in [
        ("README.md", os.path.join(ROOT, "release", "README.md")),
        ("example.py", os.path.join(ROOT, "release", "example.py")),
        ("self_check.py", os.path.join(ROOT, "release", "self_check.py")),
        ("requirements.txt", os.path.join(ROOT, "release", "requirements.txt")),
        ("samples.json", os.path.join(ROOT, "release", "samples.json")),
        ("paradee_zh.py", os.path.join(ROOT, "scripts", "paradee_zh.py")),
        ("LICENSE", os.path.join(ROOT, "LICENSE")),
        ("NOTICE", os.path.join(ROOT, "NOTICE")),
        ("THIRD_PARTY_LICENSES.md", os.path.join(ROOT, "THIRD_PARTY_LICENSES.md")),
    ]:
        copy(src, staging, name)

    # the published benchmark set + its rendered table travel with the model: a reader who
    # downloads the weights can re-run the same 400 sentences instead of trusting a screenshot.
    bench_src = os.path.join(ROOT, "release", "benchmarks")
    if os.path.isdir(bench_src):
        bdir = os.path.join(staging, "benchmarks")
        os.makedirs(bdir, exist_ok=True)
        for name in ("README.md", "eval_set.jsonl", "eval_set.meta.json", "unreadable_probe.jsonl",
                     "BENCHMARKS.md", "table.json", "sizes.json"):
            src = os.path.join(bench_src, name)
            if os.path.exists(src):
                copy(src, bdir, name)
                print(f"ok  benchmarks/{name}")
            elif name in ("BENCHMARKS.md", "table.json"):
                print(f"WARN benchmarks/{name} not rendered yet (run public_bench.py report)")
        # per-utterance scores: the README promises "every published number is traceable to one
        # sentence", so the rows travel with the model (the audio does not)
        res_src = os.path.join(bench_src, "results")
        if os.path.isdir(res_src):
            rdir = os.path.join(bdir, "results")
            os.makedirs(rdir, exist_ok=True)
            for name in sorted(os.listdir(res_src)):
                if name.endswith(".jsonl"):
                    copy(os.path.join(res_src, name), rdir, name)
            print(f"ok  benchmarks/results/ ({len(os.listdir(rdir))} files)")
    write_tokens(config, staging)

    # samples: regenerate from the STAGED runtime and assert the recorded bytes
    sys.path.insert(0, staging)
    from paradee_zh import ParadeeZhEn, __version__  # noqa: E402

    tts = ParadeeZhEn(os.path.join(staging, "paradee_int8.onnx"),
                      os.path.join(staging, "config.json"), threads=args.threads)
    spec = json.load(open(os.path.join(staging, "samples.json"), encoding="utf-8"))
    for item in spec["items"]:
        wav = tts(item["text"], voice=item["voice"])
        out = os.path.join(staging, item["file"])
        write_wav(out, wav, tts.sample_rate)
        got = sha256(out)
        if got != item["sha256"]:
            raise SystemExit(f"sample drift for {item['id']}: {got} != {item['sha256']} "
                             f"(runtime/ORT changed? regenerate release/samples.json deliberately)")
        # the same bytes are committed under release/samples/ so the model card's links work on
        # GitHub too; a mismatch means one of the two was regenerated without the other.
        committed = os.path.join(ROOT, "release", "samples", os.path.basename(item["file"]))
        if os.path.exists(committed) and sha256(committed) != got:
            raise SystemExit(f"committed sample {committed} drifted from the regenerated audio; "
                             f"copy it again from the staging dir")
        print(f"ok  sample {item['id']}: {len(wav)/tts.sample_rate:.2f}s sha={got[:12]}")

    version_txt = f"""paradee-zh v{VERSION} ({RELEASE_DATE})

8M-parameter bilingual (Mandarin + English, in-sentence code-switching) TTS, int8 ONNX.
Weights: {os.path.basename(onnx)} {size} B, sha256 {sha256(os.path.join(staging, 'paradee_int8.onnx'))}
Runtime: paradee_zh.py {__version__}
License: Apache-2.0 (see LICENSE / NOTICE / THIRD_PARTY_LICENSES.md)
Verify:  python self_check.py
"""
    with open(os.path.join(staging, "VERSION.txt"), "w", encoding="utf-8") as f:
        f.write(version_txt)

    files = []
    for dirpath, _, names in os.walk(staging):
        for n in sorted(names):
            p = os.path.join(dirpath, n)
            rel = os.path.relpath(p, staging)
            if rel == "SHA256SUMS":
                continue
            files.append((rel, sha256(p)))
    files.sort()
    with open(os.path.join(staging, "SHA256SUMS"), "w", encoding="utf-8") as f:
        for rel, h in files:
            f.write(f"{h}  {rel}\n")
    print(f"ok  manifest: {len(files)} files hashed")

    return staging


def check(staging):
    staging = os.path.abspath(staging)
    print(f"checking {staging}")
    out = subprocess.run([sys.executable, os.path.join(staging, "self_check.py"),
                          "--dir", staging], capture_output=True, text=True)
    print(out.stdout.strip())
    if out.returncode != 0:
        print(out.stderr.strip())
        raise SystemExit(f"self_check FAILED (exit {out.returncode})")
    total = sum(os.path.getsize(os.path.join(dp, n))
                for dp, _, ns in os.walk(staging) for n in ns)
    print(f"ok  self_check PASS; release dir {total/1e6:.2f} MB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", default=os.path.join(ROOT, "models", "paradee_zh_en_v1.2.1"))
    ap.add_argument("--fp32-dir", default=os.path.join(ROOT, "models", "paradee_zh_en_v1.2"))
    ap.add_argument("--out", default=os.path.join(ROOT, "out", "hf_release",
                                                  "paradee-zh-8m-bilingual-v1.2.1"))
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--no-fp32", action="store_true")
    ap.add_argument("--check", action="store_true", help="only verify an existing staging dir")
    A = ap.parse_args()
    if A.check:
        check(A.out)
        return
    staging = build(A)
    check(staging)
    print("BUILD OK ->", staging)


if __name__ == "__main__":
    main()
