#!/usr/bin/env python3
"""Assemble (and optionally upload) the ShuoTTS v3.2.1 runtime/demo patch (v3.2.0 model) Pure-Rust WebAssembly static Space.

Ships ONLY the pure-Rust SIMD128 WASM engine (`shuotts_wasm.wasm`, ~1.00 MB), the single
self-contained `shuotts_v3.2.bin` model (`29.94 MiB`, FST TN + Shortcut-Free NeuralG2P v3.2 +
2-step Tapered Log-STFT DiT + MIT Vocos), the 13 A/B studio WAV samples, and vanilla HTML/JS.

Usage:
  python3 scripts/build_v3_space.py
  python3 scripts/build_v3_space.py --upload --repo-id greenerdalii/shuo-tts-demo
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MODEL_ID = "greenerdalii/shuo-tts"
WASM_REL = "native/target/wasm32-unknown-unknown/release/shuotts_wasm.wasm"
MODEL_REL = "models/shuotts_v3.2/shuotts_v3.2.bin"
MODEL_OUT = "shuotts_v3.2.bin"
SPACE_README = os.path.join(ROOT, "release", "space", "README.md")


def size_of(path):
    return sum(os.path.getsize(os.path.join(dp, f)) for dp, _dn, fn in os.walk(path) for f in fn)

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def check_worker_model_identity(out):
    """The worker's persistent cache name is keyed to this exact model file."""
    problems = []
    worker = open(os.path.join(out, "v3_worker.js"), encoding="utf-8").read()
    model = os.path.join(out, MODEL_OUT)
    size = os.path.getsize(model)
    sha = sha256_file(model)
    if f"const MODEL_BYTES = {size};" not in worker:
        problems.append(f"v3_worker.js MODEL_BYTES does not match {MODEL_OUT} ({size} B)")
    if f"const MODEL_SHA256 = '{sha}';" not in worker:
        problems.append(f"v3_worker.js MODEL_SHA256 does not match {MODEL_OUT} ({sha})")
    return problems


def build(out_rel, rebuild_wasm=False):
    wasm_src = os.path.join(ROOT, WASM_REL)
    if rebuild_wasm or not os.path.exists(wasm_src):
        env = dict(os.environ)
        env["RUSTFLAGS"] = "-D warnings -C target-feature=+simd128"
        subprocess.run(
            ["cargo", "build", "--manifest-path", "native/Cargo.toml",
             "--target", "wasm32-unknown-unknown", "--release", "-p", "shuotts-wasm"],
            cwd=ROOT, env=env, check=True,
        )
    model_src = os.path.join(ROOT, MODEL_REL)
    if not os.path.exists(model_src):
        raise SystemExit(f"missing {MODEL_REL}")

    out = os.path.join(ROOT, out_rel)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(os.path.join(out, "samples"), exist_ok=True)
    os.makedirs(os.path.join(out, "brand"), exist_ok=True)

    for fn in ("index.html", "v3_app.js", "v3_worker.js"):
        shutil.copy2(os.path.join(ROOT, "demo", fn), os.path.join(out, fn))
    for fn in ("favicon.svg", "logo-mark.svg", "logo-lockup-light.svg", "logo-lockup-dark.svg"):
        shutil.copy2(os.path.join(ROOT, "release", "brand", fn), os.path.join(out, "brand", fn))
    shutil.copy2(wasm_src, os.path.join(out, "shuotts_wasm.wasm"))
    shutil.copy2(model_src, os.path.join(out, MODEL_OUT))
    shutil.copy2(SPACE_README, os.path.join(out, "README.md"))

    samples_src = os.path.join(ROOT, "release", "samples")
    for fn in sorted(os.listdir(samples_src)):
        if fn.endswith(".wav"):
            shutil.copy2(os.path.join(samples_src, fn), os.path.join(out, "samples", fn))
    return out


def check(out):
    problems = []
    for rel in ("index.html", "v3_app.js", "v3_worker.js", "shuotts_wasm.wasm",
                MODEL_OUT, "README.md", "samples/v3_polyphone.wav",
                "brand/favicon.svg", "brand/logo-lockup-light.svg", "brand/logo-lockup-dark.svg"):
        if not os.path.exists(os.path.join(out, rel)):
            problems.append(f"missing {rel}")
    html = open(os.path.join(out, "index.html"), encoding="utf-8").read()
    # Every <audio src="..."> must include crossorigin="anonymous" to pass COEP on HF LFS redirects
    for m in re.finditer(r"<audio\b[^>]*src=", html):
        tag = html[m.start():html.find(">", m.start()) + 1]
        if 'crossorigin="anonymous"' not in tag:
            problems.append(f"audio tag missing crossorigin=anonymous: {tag[:80]}")
    card = open(os.path.join(out, "README.md"), encoding="utf-8").read()
    m = re.match(r"^---\n(.*?)\n---\n", card, re.S)
    front = m.group(1) if m else ""
    for needle in ("sdk: static", "app_file: index.html",
                   "cross-origin-resource-policy: cross-origin",
                   "models:\n  - " + MODEL_ID):
        if needle not in front:
            problems.append(f"space card lacks {needle!r}")
    total = size_of(out)
    if total > 40e6:
        problems.append(f"payload {total/1e6:.1f} MB > 40 MB budget")
    problems.extend(check_worker_model_identity(out))
    return problems, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out/space_v3")
    ap.add_argument("--rebuild-wasm", action="store_true")
    ap.add_argument("--upload", action="store_true")
    ap.add_argument("--repo-id", default="greenerdalii/shuo-tts-demo")
    A = ap.parse_args()

    out = build(A.out, rebuild_wasm=A.rebuild_wasm)
    problems, total = check(out)
    n = sum(len(fn) for _dp, _dn, fn in os.walk(out))
    print(f"ShuoTTS v3.2.1 Space payload (v3.2.0 model): {total/1e6:.2f} MB in {n} files -> {A.out}")
    if problems:
        for p in problems:
            print("  FAIL " + p)
        raise SystemExit("space payload rejected")

    if not A.upload:
        print("dry run: pass --upload to publish")
        return

    os.environ["HF_HUB_DISABLE_XET"] = "1"
    os.environ.pop("HF_ENDPOINT", None)
    os.environ.pop("HF_HUB_OFFLINE", None)
    from huggingface_hub import HfApi
    api = HfApi(endpoint="https://huggingface.co")
    print("user:", api.whoami()["name"])
    try:
        api.repo_info(A.repo_id, repo_type="space")
    except Exception:
        api.create_repo(A.repo_id, repo_type="space", space_sdk="static", exist_ok=True)
    # Clean legacy v1.2.1 ORT-Web/G2P files so Space is 100% pure ShuoTTS v3.2 WASM.
    commit = api.upload_folder(
        repo_id=A.repo_id,
        repo_type="space",
        folder_path=out,
        delete_patterns=["app.js", "core.mjs", "config.json", "sentences.json", "shuotts_v3.0.bin", "shuotts_v3.1.bin", "ort/**", "g2p/**", "gz/**"],
        commit_message="release(demo): ShuoTTS v3.2.1 runtime patch — cache-first loading + persistent cache",
    )
    print("Uploaded:", commit.commit_url)
    print(f"https://huggingface.co/spaces/{A.repo_id}")


if __name__ == "__main__":
    main()
