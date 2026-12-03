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
    # figures: the same PNGs the README and the model card embed, shipped with the weights so the
    # card renders them on the Hub and a reader can re-check them against benchmarks/.
    fig_src = os.path.join(ROOT, "release", "figures")
    if os.path.isdir(fig_src):
        fdir = os.path.join(staging, "figures")
        os.makedirs(fdir, exist_ok=True)
        for name in sorted(os.listdir(fig_src)):
            if name.endswith(".png"):
                copy(os.path.join(fig_src, name), fdir, name)
        print("ok  figures/ (%d files)" % len(os.listdir(fdir)))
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

    # importing the staged module above wrote __pycache__ into the dir; hash only what ships
    if purge_junk(staging):
        print("ok  purged interpreter junk written while generating samples")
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


# ---------------------------------------------------------------------------------------------
# Integrity vs freshness. SHA256SUMS only says the directory is consistent with itself -- a staging
# dir can be perfectly self-consistent and still older than the sources it was built from (that is
# how a stale runtime could have shipped on 2026-12-01). Every copied file is therefore re-hashed
# against its CURRENT source, and junk is banned, before the dir is accepted.
# ---------------------------------------------------------------------------------------------
JUNK_DIRS = {"__pycache__", ".ipynb_checkpoints"}
JUNK_FILES = {".DS_Store", "Thumbs.db"}


def source_pairs(model_dir, fp32_dir, no_fp32=False):
    """(path inside the staging dir, path in this repository) for every file copied verbatim."""
    pairs = [
        ("README.md", "release/README.md"),
        ("example.py", "release/example.py"),
        ("self_check.py", "release/self_check.py"),
        ("requirements.txt", "release/requirements.txt"),
        ("samples.json", "release/samples.json"),
        ("paradee_zh.py", "scripts/paradee_zh.py"),
        ("LICENSE", "LICENSE"),
        ("NOTICE", "NOTICE"),
        ("THIRD_PARTY_LICENSES.md", "THIRD_PARTY_LICENSES.md"),
        ("config.json", os.path.join(model_dir, "config.json")),
        ("paradee_int8.onnx", os.path.join(model_dir, "paradee_int8.onnx")),
    ]
    if not no_fp32:
        pairs.append(("paradee_fp32.onnx", os.path.join(fp32_dir, "paradee.onnx")))
    bench = os.path.join("release", "benchmarks")
    for name in ("README.md", "eval_set.jsonl", "eval_set.meta.json", "unreadable_probe.jsonl",
                 "BENCHMARKS.md", "table.json", "sizes.json"):
        pairs.append((os.path.join("benchmarks", name), os.path.join(bench, name)))
    res = os.path.join(bench, "results")
    if os.path.isdir(os.path.join(ROOT, res)):
        for name in sorted(os.listdir(os.path.join(ROOT, res))):
            if name.endswith(".jsonl"):
                pairs.append((os.path.join("benchmarks", "results", name), os.path.join(res, name)))
    figs = os.path.join("release", "figures")
    if os.path.isdir(os.path.join(ROOT, figs)):
        for name in sorted(os.listdir(os.path.join(ROOT, figs))):
            if name.endswith(".png"):
                pairs.append((os.path.join("figures", name), os.path.join(figs, name)))
    return [(rel, os.path.join(ROOT, src)) for rel, src in pairs]


def assert_sources_fresh(staging, model_dir, fp32_dir, no_fp32=False):
    stale, missing, checked = [], [], 0
    for rel, src in source_pairs(model_dir, fp32_dir, no_fp32):
        if not os.path.exists(src):
            continue
        dst = os.path.join(staging, rel)
        checked += 1
        if not os.path.exists(dst):
            missing.append(rel)
        elif sha256(src) != sha256(dst):
            stale.append(rel)
    if stale or missing:
        lines = ["release dir is NOT current -- rebuild: python scripts/build_hf_release.py"]
        lines += ["  stale   " + r for r in sorted(stale)]
        lines += ["  missing " + r for r in sorted(missing)]
        raise SystemExit(chr(10).join(lines))
    print("ok  freshness: %d copied files match their current source" % checked)


def purge_junk(staging):
    removed = []
    for dirpath, dirnames, filenames in os.walk(staging, topdown=False):
        for d in list(dirnames):
            if d in JUNK_DIRS:
                shutil.rmtree(os.path.join(dirpath, d))
                removed.append(os.path.join(dirpath, d))
        for f in filenames:
            if f in JUNK_FILES or f.endswith((".pyc", ".pyo")):
                os.remove(os.path.join(dirpath, f))
                removed.append(os.path.join(dirpath, f))
    return removed


def verify_sums(staging):
    sums = os.path.join(staging, "SHA256SUMS")
    if not os.path.exists(sums):
        raise SystemExit("SHA256SUMS missing in the release dir")
    want = {}
    for line in open(sums, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        h, rel = line.split("  ", 1)
        want[rel] = h
    have = {}
    for dirpath, _, names in os.walk(staging):
        for n in names:
            p = os.path.join(dirpath, n)
            rel = os.path.relpath(p, staging)
            if rel != "SHA256SUMS":
                have[rel] = sha256(p)
    extra = sorted(set(have) - set(want))
    gone = sorted(set(want) - set(have))
    bad = sorted(r for r in set(want) & set(have) if want[r] != have[r])
    if extra or gone or bad:
        lines = ["release dir does not match its own SHA256SUMS:"]
        lines += ["  unlisted " + r for r in extra]
        lines += ["  absent   " + r for r in gone]
        lines += ["  changed  " + r for r in bad]
        raise SystemExit(chr(10).join(lines))
    print("ok  sha256: %d files match SHA256SUMS" % len(want))


def upload(staging, repo_id, private=False):
    hf = shutil.which("hf")
    if not hf:
        raise SystemExit("hf CLI not found (pip install -U huggingface_hub)")
    endpoint = os.environ.get("HF_ENDPOINT", "")
    if "hf-mirror" in endpoint:
        raise SystemExit("HF_ENDPOINT=" + endpoint + " is a read mirror; unset it before uploading")
    who = subprocess.run([hf, "auth", "whoami"], capture_output=True, text=True)
    if who.returncode != 0:
        raise SystemExit("not logged in to the Hub: run 'hf auth login' first")
    cmd = [hf, "upload", repo_id, staging, ".",
           "--commit-message", "paradee-zh v" + VERSION]
    if private:  # hf upload has no --public: repos are public unless --private is passed
        cmd.append("--private")
    print("RUN " + " ".join(cmd))
    proc = subprocess.run(cmd, text=True, capture_output=True)
    tail = (proc.stdout + proc.stderr).strip().splitlines()
    for line in tail[-6:]:
        print("    " + line)
    if proc.returncode != 0:
        hint = ""
        blob = proc.stdout + proc.stderr
        if "403" in blob or "rights to create" in blob:
            hint = ("\n  the stored token cannot write to " + repo_id.split("/")[0] +
                    " -- create a WRITE token at https://huggingface.co/settings/tokens,")
            hint += "\n  then: unset HF_ENDPOINT && hf auth login --force"
        raise SystemExit("hf upload FAILED (exit %d)%s" % (proc.returncode, hint))
    print("OK  uploaded -> https://huggingface.co/" + repo_id)

def check(staging, model_dir=None, fp32_dir=None, no_fp32=False):
    staging = os.path.abspath(staging)
    print(f"checking {staging}")
    removed = purge_junk(staging)
    if removed:
        print(f"ok  purged {len(removed)} junk entries (__pycache__ / *.pyc / .DS_Store)")
    if model_dir:
        assert_sources_fresh(staging, os.path.abspath(model_dir),
                             os.path.abspath(fp32_dir or os.path.join(ROOT, "models", "paradee_zh_en_v1.2")),
                             no_fp32)
    verify_sums(staging)
    out = subprocess.run([sys.executable, os.path.join(staging, "self_check.py"),
                          "--dir", staging], capture_output=True, text=True)
    print(out.stdout.strip())
    if out.returncode != 0:
        print(out.stderr.strip())
        raise SystemExit(f"self_check FAILED (exit {out.returncode})")
    # self_check imports the staged module, which writes __pycache__ into the dir: purge again so
    # what gets uploaded is exactly what was hashed.
    if purge_junk(staging):
        print("ok  purged __pycache__ written by self_check")
    verify_sums(staging)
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
    ap.add_argument("--upload", action="store_true",
                    help="upload the verified staging dir to the Hub (needs hf auth login)")
    ap.add_argument("--repo-id", help="Hub repo id for --upload, e.g. user/paradee-zh-8m-bilingual")
    ap.add_argument("--private", action="store_true", help="create the Hub repo private on first upload")
    ap.add_argument("--public", action="store_true",
                    help="create the Hub repo public on first upload (the default; accepted for symmetry)")
    A = ap.parse_args()
    if A.check:
        check(A.out, A.model_dir, A.fp32_dir, A.no_fp32)
        if A.upload:
            if not A.repo_id:
                raise SystemExit("--upload needs --repo-id user/name")
            upload(A.out, A.repo_id, A.private)
        return
    staging = build(A)
    check(staging, A.model_dir, A.fp32_dir, A.no_fp32)
    print("BUILD OK ->", staging)
    if A.upload:
        if not A.repo_id:
            raise SystemExit("--upload needs --repo-id user/name")
        upload(staging, A.repo_id, A.private)


if __name__ == "__main__":
    main()
