#!/usr/bin/env python3
"""Verify every relative markdown link and #anchor in the public documents.

    python scripts/check_doc_links.py [file.md ...]     # default: the public doc set
    exit 0 = all reachable, 1 = broken (each printed with file + link)

Why in scripts/ and not .tmp/: CONTRIBUTING.md tells contributors to run this before
committing, so it has to be in the repository (it used to live in the gitignored .tmp/).
Anchors are resolved approximately like GitHub does (headings + <a id="...">), which is
enough to catch the class of errors we actually produce: renamed sections and moved files.
"""
import os
import re
import sys
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT = [
    "README.md", "README.zh-CN.md", "ROADMAP.md", "AGENTS.md", "CHANGELOG.md",
    "CONTRIBUTING.md", "CONTRIBUTING.zh-CN.md", "DEPLOY.md", "docs/zh-CN/deployment.md",
    "CODE_OF_CONDUCT.md", "SUPPORT.md", "SECURITY.md",
    # user-facing docs (English layer + release + benchmark + demo)
    "docs/README.md", "docs/en/quickstart.md", "docs/en/api.md", "docs/en/faq.md",
    "docs/en/deployment.md",
    "release/README.md", "release/benchmarks/README.md", "demo/README.md",
    "scripts/browser_g2p/README.md",
    # evidence index + the two docs that carry published numbers
    "reference/research/README.md",
    "reference/research/modelscope-release.md",
    "reference/research/demo-loading-cache.md",
    "reference/research/hf-release-readiness.md",
    "reference/research/public-benchmark.md",
    "reference/research/public-benchmark-candidates.md",
    "reference/research/browser-g2p-port.md",
]

LINK = re.compile(r"\]\(([^)\s]+)\)")
AID = re.compile(r'<a id="([^"]+)"></a>')
HEAD = re.compile(r"^(#{1,6})\s+(.*)$")


def slug(text):
    text = re.sub(r"<[^>]+>", "", text).strip().lower()
    text = "".join(c for c in text
                   if c.isalnum() or c in " -_" or unicodedata.east_asian_width(c) in "WF")
    return re.sub(r"\s+", "-", text).strip("-")


def anchors(path):
    out = set()
    text = open(path, encoding="utf-8").read()
    out.update(AID.findall(text))
    for line in text.splitlines():
        m = HEAD.match(line)
        if m:
            out.add(slug(m.group(2)))
    return out


def check(path):
    bad = []
    text = open(path, encoding="utf-8").read()
    cache = {}
    for raw in LINK.findall(text):
        if raw.startswith(("http://", "https://", "mailto:", "#")):
            continue
        target, _, frag = raw.partition("#")
        if not target:
            continue
        tpath = os.path.normpath(os.path.join(ROOT, os.path.dirname(path), target))
        if not os.path.exists(tpath):
            bad.append(f"{path}: MISSING {raw}")
            continue
        if frag and tpath.endswith(".md"):
            if tpath not in cache:
                cache[tpath] = anchors(tpath)
            if frag not in cache[tpath]:
                bad.append(f"{path}: BAD-ANCHOR {raw}")
    return bad


def main():
    files = sys.argv[1:] or DEFAULT
    bad = []
    for p in files:
        if not os.path.exists(os.path.join(ROOT, p)):
            bad.append(f"{p}: FILE MISSING")
            continue
        bad += check(p)
    print(f"checked {len(files)} files: {len(bad)} problem(s)")
    for b in bad:
        print("  " + b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
