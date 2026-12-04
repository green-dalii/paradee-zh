#!/usr/bin/env python
"""Assemble (and optionally upload) the Hugging Face **static** Space for the browser demo.

Why a static Space: it is the only Space kind a free account can create, it runs no container (so it
never sleeps and has no CPU/RAM quota), and the demo already runs fully client-side. The one thing it
does not do is compress on the fly, so the payload ships the graph, the wasm runtime and both G2P
dictionaries pre-gzipped and the page decompresses them itself (see demo/README.md and
reference/research/hf-space-feasibility.md).

usage:
  $PY scripts/build_space.py                        # build out/space (gz-only payload)
  $PY scripts/build_space.py --upload --repo-id greenerdalii/paradee-zh-demo
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SPACE_README = os.path.join(ROOT, "release", "space", "README.md")
DEMO_BUILDER = os.path.join(HERE, "build_web_demo.py")

# Files that must never reach the Space: their .gz version is what the page fetches.
# the model this Space demonstrates: declared in the card so the model page lists the Space
MODEL_ID = "greenerdalii/paradee-zh-8m-bilingual"

RAW_REPLACED = ["paradee_int8.onnx", "ort/ort-wasm-simd-threaded.wasm"] + [
    "g2p/data/" + f for f in ("py_numeric.json", "pinyin_chars.json", "pinyin_phrases.json",
                              "jieba_dict.json", "posseg_model.json", "finalseg_model.json",
                              "en_g2p.json")]
REQUIRED = ["index.html", "app.js", "core.mjs", "sentences.json", "config.json", "README.md",
            "g2p/g2p.mjs", "g2p/en_g2p.mjs", "ort/ort.wasm.min.js", "gz/manifest.json"]


def size_of(path):
    return sum(os.path.getsize(os.path.join(dp, f)) for dp, _dn, fn in os.walk(path) for f in fn)


def build(out_rel):
    out = os.path.join(ROOT, out_rel)
    shutil.rmtree(out, ignore_errors=True)
    cmd = [sys.executable, DEMO_BUILDER, "--gzip", "--prune-raw", "--out", out_rel]
    print("+ " + " ".join(cmd[1:]))
    subprocess.run(cmd, cwd=ROOT, check=True)
    shutil.copy2(SPACE_README, os.path.join(out, "README.md"))
    return out


def check(out):
    problems = []
    for rel in REQUIRED:
        if not os.path.exists(os.path.join(out, rel)):
            problems.append(f"missing {rel}")
    for rel in RAW_REPLACED:
        if os.path.exists(os.path.join(out, rel)):
            problems.append(f"raw copy shipped: {rel} (the page fetches {rel}.gz)")
    junk = [os.path.join(dp, f) for dp, _dn, fn in os.walk(out) for f in fn
            if f == ".DS_Store" or f.endswith(".pyc")]
    if junk:
        problems.append(f"junk files: {junk[:3]}")
    manifest = os.path.join(out, "gz", "manifest.json")
    if os.path.exists(manifest):
        import json
        m = json.load(open(manifest, encoding="utf-8"))
        if m.get("mode") != "gzip" or len(m.get("files", {})) < 9:
            problems.append("gz/manifest.json is not a full gz manifest")
        for rel in ("index.html", "app.js", "core.mjs"):
            text = open(os.path.join(out, rel), encoding="utf-8").read()
            if rel == "core.mjs" and "createAssetLoader" not in text:
                problems.append("core.mjs has no asset loader: the page would not decompress")
    # The card front matter IS the deployment: sdk, entry point and the three isolation headers.
    # A missing CORP is invisible in local tests but blocks the iframe on huggingface.co/spaces
    # (measured 2026-12-04), so assert it here instead of discovering it in a browser.
    card = os.path.join(out, "README.md")
    if os.path.exists(card):
        text = open(card, encoding="utf-8").read()
        m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
        front = m.group(1) if m else ""
        for needle in ("sdk: static", "app_file: index.html",
                       "cross-origin-embedder-policy: require-corp",
                       "cross-origin-opener-policy: same-origin",
                       "cross-origin-resource-policy: cross-origin",
                       # "Spaces using this model" on the model page comes from this association
                       "models:\n  - " + MODEL_ID):
            if needle not in front:
                problems.append(f"space card front matter lacks {needle!r}")
    app_js = os.path.join(out, "app.js")
    if os.path.exists(app_js):
        if "crossOriginIsolated" not in open(app_js, encoding="utf-8").read():
            problems.append("app.js has no crossOriginIsolated fallback (threads throw off-isolated)")
    total = size_of(out)
    if total > 25e6:
        problems.append(f"payload {total/1e6:.1f} MB > 25 MB budget")
    return problems, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out/space")
    ap.add_argument("--upload", action="store_true", help="create the Space if needed and upload")
    ap.add_argument("--repo-id", default="greenerdalii/paradee-zh-demo")
    ap.add_argument("--private", action="store_true")
    A = ap.parse_args()

    out = build(A.out)
    problems, total = check(out)
    n = sum(len(fn) for _dp, _dn, fn in os.walk(out))
    print(f"space payload: {total/1e6:.2f} MB in {n} files -> {A.out}")
    if problems:
        for p in problems:
            print("  FAIL " + p)
        raise SystemExit("space payload rejected")

    if not A.upload:
        print("dry run: pass --upload to create/refresh the Space")
        return

    # Upload through HfApi with an explicit create-only-when-missing step. Measured 2026-12-04:
    # `hf repo create --exist-ok` and `hf upload --repo-type space` both POST /api/repos/create,
    # which answers 402 for an existing *static* Space on a free account (the CLI omits space_sdk),
    # so the CLI path dies on a repo that is already there. HfApi.upload_folder has no such call.
    os.environ["HF_HUB_DISABLE_XET"] = "1"     # Xet stalls on this network (measured 2026-12-03)
    os.environ.pop("HF_ENDPOINT", None)        # a read mirror cannot write

    from huggingface_hub import HfApi          # imported here: the build itself must stay torch-free
    api = HfApi()
    print("user: " + api.whoami()["name"])
    try:
        info = api.repo_info(A.repo_id, repo_type="space")
        print(f"space exists: {info.id} (sdk={getattr(info, 'sdk', '?')})")
        if A.private and not info.private:
            raise SystemExit("refusing to flip a public Space to private implicitly")
    except Exception as e:                      # 404 -> create it
        if "404" not in str(e) and "RepositoryNotFound" not in type(e).__name__:
            raise
        print("creating Space " + A.repo_id)
        api.create_repo(A.repo_id, repo_type="space", space_sdk="static",
                        private=A.private, exist_ok=True)
    api.upload_folder(repo_id=A.repo_id, repo_type="space", folder_path=out,
                      commit_message="demo: cross-origin isolation fix (CORP) + single-thread fallback")
    print(f"https://huggingface.co/spaces/{A.repo_id}")


if __name__ == "__main__":
    main()
