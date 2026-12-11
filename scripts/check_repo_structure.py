#!/usr/bin/env python3
"""Repository structure gate: keep placement deliberate.

    python scripts/check_repo_structure.py     # exit 0 = structure holds

Checks:
  1. tracked top-level entries are exactly the allowlist below (new root files are a decision, not
     an accident; put a document under docs/ or a tool under scripts/);
  2. every tracked document under docs/ and every root document is linked from docs/README.md;
  3. data-only files under scripts/ are allowlisted (fixtures belong in tests/fixtures/);
  4. tests/fixtures/ contains data only (no Python modules);
  5. docs/zh-CN/ and docs/en/ are parallel: a file in one layer has a counterpart in the other.

Why: the repository accumulated documents at the root and test data in scripts/ over time; the
cost shows up as duplicated entries and links that silently point at stale locations.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ROOT_FILES = {
    ".gitattributes", ".gitignore", "AGENTS.md", "CHANGELOG.md", "CITATION.cff", "CODE_OF_CONDUCT.md",
    "CONTRIBUTING.md", "CONTRIBUTING.zh-CN.md", "DEPLOY.md", "LICENSE", "NOTICE",
    "README.md", "README.zh-CN.md", "ROADMAP.md", "SECURITY.md", "SUPPORT.md",
    "THIRD_PARTY_LICENSES.md", "pyproject.toml",
}
ROOT_DIRS = {".github", "baseline", "configs", "demo", "docs", "native", "reference", "release",
             "scripts", "tests"}
# data-only files that legitimately live in scripts/ (shipped runtime data or corpus-builder input)
SCRIPT_DATA = {
    "scripts/golden_zh_en.json",          # frozen G4 regression set (see scripts/README.md)
    "scripts/large_pinyin_corpus.json",   # optional reduced-dictionary data, loaded beside the runtime
    "scripts/browser_g2p/README.md",
    "scripts/browser_g2p/g2p.mjs",
    "scripts/browser_g2p/en_g2p.mjs",     # English G2P module, shipped as-is to the demo
    "scripts/corpus_build/README.md",
    "scripts/corpus_build/templates.json",
    "scripts/corpus_build/v3_final_zh.json",
    "scripts/corpus_build/deltas_zh_zf023.npz",
}
# root documents that are not user entry points and need no index row
INDEX_EXEMPT = {"DEPLOY.md"}


def tracked():
    out = subprocess.run(["git", "-C", ROOT, "ls-files"], capture_output=True, text=True,
                         check=True).stdout
    return [p for p in out.splitlines() if p]


def main():
    files = tracked()
    problems = []

    top = {p for p in files if "/" not in p}
    for p in sorted(top - ROOT_FILES):
        problems.append(f"unexpected root file: {p} (put it under docs/ or add it to ROOT_FILES)")
    top_dirs = {p.split("/")[0] for p in files if "/" in p}
    for d in sorted(top_dirs - ROOT_DIRS):
        problems.append(f"unexpected top-level directory: {d}/")

    index = ""
    idx = os.path.join(ROOT, "docs", "README.md")
    if os.path.exists(idx):
        index = open(idx, encoding="utf-8").read()
    docs = [p for p in files if p.startswith("docs/") and p.endswith(".md")
            and p != "docs/README.md"]
    for p in docs:
        rel = os.path.relpath(p, "docs")          # index links are relative to docs/
        if rel not in index and p not in index:
            problems.append(f"document not in docs/README.md: {p}")

    root_md = {p for p in top if p.endswith(".md")} - INDEX_EXEMPT - {"README.md"}
    for p in sorted(root_md):
        if p not in index and os.path.basename(p) not in index:
            problems.append(f"root document not in docs/README.md: {p}")

    for p in files:
        if p.startswith("scripts/") and not p.endswith((".py", ".sh", ".md")):
            if p not in SCRIPT_DATA:
                problems.append(f"data file in scripts/: {p} (fixtures belong in tests/fixtures/)")
        if p.startswith("tests/fixtures/") and p.endswith(".py"):
            problems.append(f"python module in tests/fixtures/: {p}")

    en = {os.path.basename(p) for p in files if p.startswith("docs/en/")}
    zh = {os.path.basename(p) for p in files if p.startswith("docs/zh-CN/")}
    for name in sorted(zh - en):
        problems.append(f"docs/zh-CN/{name} has no docs/en counterpart")

    print(f"checked structure ({len(files)} tracked files): {len(problems)} problem(s)")
    for p in problems:
        print("  " + p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
