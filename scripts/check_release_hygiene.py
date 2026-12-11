#!/usr/bin/env python3
"""Release hygiene gate: cheap checks that must pass before anything is published.

    python scripts/check_release_hygiene.py

Checks (each printed; one failure = exit 1):
  1. mandatory files exist (license, notice, model card, runtime, examples);
  2. no local absolute paths (/Users/..., /home/...) in tracked text files;
  3. no .DS_Store or *.log tracked by git;
  4. no tracked file larger than 2 MB (repo stays cloneable);
  5. the model card has YAML front matter with the required keys;
  6. release/samples.json hashes are well-formed and files are listed;
  7. the runtime version and the model card version agree.
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXT_EXT = (".md", ".py", ".sh", ".toml", ".yml", ".yaml", ".cff", ".json", ".txt")
SKIP_DIRS = {".git", "vendor", ".tmp", "out", "checkpoints", "models", "hf", "data",
             ".venvs", "__pycache__", "node_modules", "target"}
MANDATORY = ["LICENSE", "NOTICE", "THIRD_PARTY_LICENSES.md", "pyproject.toml",
             "README.md", "README.zh-CN.md",
             "CONTRIBUTING.md", "CONTRIBUTING.zh-CN.md",
             "CODE_OF_CONDUCT.md", "SUPPORT.md", "SECURITY.md",
             "docs/README.md", "docs/en/quickstart.md", "docs/en/api.md",
             "docs/en/faq.md", "docs/en/deployment.md", "docs/zh-CN/deployment.md",
             "configs/config_zh.json", "configs/README.md",
             "release/README.md", "release/example.py", "release/self_check.py",
             "release/samples.json", "scripts/build_hf_release.py", "scripts/asr_en_wer.py",
             "scripts/paradee_zh.py", "tests/test_contract.py"]


def tracked():
    try:
        out = subprocess.run(["git", "-C", ROOT, "ls-files"], capture_output=True,
                             text=True, check=True).stdout
        return [p for p in out.splitlines() if p]
    except Exception:
        return []


def main():
    problems = []

    def ok(name, cond, detail=""):
        print(("ok   " if cond else "FAIL ") + name + ((" " + detail) if not cond and detail else ""))
        if not cond:
            problems.append(name)

    for f in MANDATORY:
        ok(f"file {f}", os.path.exists(os.path.join(ROOT, f)))

    files = tracked()
    leaks, junk, big = [], [], []
    for rel in files:
        p = os.path.join(ROOT, rel)
        base = os.path.basename(rel)
        if base in (".DS_Store",) or base.endswith((".log", ".pyc")):
            junk.append(rel)
        if os.path.exists(p) and os.path.getsize(p) > 2 * 1024 * 1024:
            big.append(f"{rel} ({os.path.getsize(p)/1e6:.1f} MB)")
        if os.path.exists(p) and rel.endswith(TEXT_EXT) and not any(
                rel.startswith(d + "/") for d in SKIP_DIRS):
            try:
                txt = open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            if base in ("check_release_hygiene.py", "test_contract.py"):
                continue  # the checkers contain the pattern by design
            if "/Users/" in txt or "/home/" in txt:
                leaks.append(rel)
    ok("no /Users or /home absolute paths", not leaks, str(leaks[:5]))
    ok("no junk files tracked", not junk, str(junk[:5]))
    ok("no tracked file > 2 MB", not big, str(big[:5]))

    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    ok("README.md is the English default", "](README.zh-CN.md)" in readme and "README.en.md" not in readme)
    ok("README has quickstart/evaluation/license", all(s in readme for s in
       ("## Quickstart", "## Evaluation", "## License and citation")))

    card = open(os.path.join(ROOT, "release", "README.md"), encoding="utf-8").read()
    front = card.split("---\n", 2)[1] if card.startswith("---\n") else ""
    for key in ("license: apache-2.0", "language:", "library_name: onnx",
                "pipeline_tag: text-to-speech", "base_model:"):
        ok(f"card front matter {key}", key in front)
    # Parse the card metadata when PyYAML is available (dev extra); a malformed model-index would
    # upload fine as text but break the Hub's rendered metrics, so grep is not enough.
    try:
        import yaml
    except ImportError:
        ok("card front matter parses as YAML", "model-index:" in front,
           "pyyaml missing; install .[dev] to parse")
    else:
        try:
            meta = yaml.safe_load(front)
        except Exception as exc:  # noqa: BLE001 - report, do not crash the gate
            ok("card front matter parses as YAML", False, str(exc)[:120])
        else:
            ok("card front matter parses as YAML", isinstance(meta, dict))
            ok("card has model-index results",
               bool(meta.get("model-index") and meta["model-index"][0].get("results")),
               "add model-index so the Hub renders the evaluation table")

    spec = json.load(open(os.path.join(ROOT, "release", "samples.json"), encoding="utf-8"))
    ok("samples >= 6", len(spec.get("items", [])) >= 6)
    ok("sample hashes well-formed",
       all(re.fullmatch(r"[0-9a-f]{64}", it.get("sha256", "")) for it in spec["items"]))

    import tomllib
    ver = tomllib.load(open(os.path.join(ROOT, "pyproject.toml"), "rb"))["project"]
    rt_src = open(os.path.join(ROOT, "scripts", "paradee_zh.py"), encoding="utf-8").read()
    m_ver = re.search(r'^__version__\s*=\s*"([^"]+)"', rt_src, re.M)
    rt_ver = m_ver.group(1) if m_ver else ""
    ok("runtime version present", bool(rt_ver), "missing __version__ in scripts/paradee_zh.py")
    ok("card version matches", bool(rt_ver) and f"v{rt_ver}" in card,
       f"expected v{rt_ver} in release/README.md")
    ok("pyproject version dynamic", ver.get("dynamic") == ["version"])

    print(f"\n{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
