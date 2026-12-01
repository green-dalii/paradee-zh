#!/usr/bin/env python3
"""Check the bilingual documentation contract.

    python scripts/check_docs_i18n.py      # exit 0 = contract holds

The contract (see docs/README.md and CONTRIBUTING.md):
  * README.md is the English default; README.zh-CN.md is its Chinese counterpart;
    each links to the other;
  * CONTRIBUTING.md / CONTRIBUTING.zh-CN.md follow the same rule;
  * every document a first-time user is expected to find exists;
  * every English user document is linked from README.md or docs/README.md;
  * no document still points at the retired README.en.md entry point;
  * the English default keeps the sections a reader expects.

This exists because the documentation was previously Chinese-first with an English side entry,
which is the wrong default for an international project and silently drifts.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PAIRS = [("README.md", "README.zh-CN.md"), ("CONTRIBUTING.md", "CONTRIBUTING.zh-CN.md")]
REQUIRED = [
    "README.md", "README.zh-CN.md",
    "CONTRIBUTING.md", "CONTRIBUTING.zh-CN.md",
    "docs/README.md", "docs/en/quickstart.md", "docs/en/api.md",
    "docs/en/faq.md", "docs/en/deployment.md",
    "release/README.md", "release/benchmarks/README.md",
    "CODE_OF_CONDUCT.md", "SUPPORT.md", "SECURITY.md",
    "DEPLOY.md", "docs/zh-CN/deployment.md",
    "LICENSE", "NOTICE", "THIRD_PARTY_LICENSES.md", "CITATION.cff",
]
README_SECTIONS = ["## Quickstart", "## Evaluation", "## Documentation",
                   "## Contributing", "## License and citation"]


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def main():
    problems = []

    def ok(name, cond, detail=""):
        if not cond:
            problems.append(f"{name}{': ' + detail if detail else ''}")

    for name in REQUIRED:
        ok(f"required {name}", os.path.exists(os.path.join(ROOT, name)))

    for en, zh in PAIRS:
        if not (os.path.exists(os.path.join(ROOT, en)) and os.path.exists(os.path.join(ROOT, zh))):
            continue
        a, b = read(en), read(zh)
        ok(f"{en} links to {zh}", f"]({zh})" in a)
        ok(f"{zh} links to {en}", f"]({en})" in b)
        ok(f"{en} is English default", "README.en.md" not in a)

    # deployment guide: English and Chinese live in parallel directories and link to each other
    en_dep, zh_dep = "docs/en/deployment.md", "docs/zh-CN/deployment.md"
    if os.path.exists(os.path.join(ROOT, en_dep)) and os.path.exists(os.path.join(ROOT, zh_dep)):
        ok(f"{en_dep} links to {zh_dep}", "zh-CN/deployment.md" in read(en_dep))
        ok(f"{zh_dep} links to {en_dep}", "../en/deployment.md" in read(zh_dep))
    # the retired root-level filename must stay a pointer, not a second copy
    if os.path.exists(os.path.join(ROOT, "DEPLOY.md")):
        ok("DEPLOY.md points at docs/zh-CN/deployment.md",
           "docs/zh-CN/deployment.md" in read("DEPLOY.md"))

    readme = read("README.md")
    for sec in README_SECTIONS:
        ok(f"README section {sec}", sec in readme)

    # every English user doc must be reachable from the two indexes
    indexes = read("README.md") + read("docs/README.md")
    for rel in ["docs/en/quickstart.md", "docs/en/api.md", "docs/en/faq.md",
                "docs/en/deployment.md", "release/benchmarks/README.md", "release/README.md"]:
        if os.path.exists(os.path.join(ROOT, rel)):
            ok(f"documented {rel}", os.path.basename(rel) in indexes or rel in indexes)

    # retired entry point must not creep back into user-facing docs
    user_docs = ["README.md", "README.zh-CN.md", "CONTRIBUTING.md", "CONTRIBUTING.zh-CN.md",
                 "docs/README.md", "docs/en/quickstart.md", "docs/en/api.md",
                 "docs/en/faq.md", "docs/en/deployment.md", "SUPPORT.md"]
    stale = [p for p in user_docs if os.path.exists(os.path.join(ROOT, p))
             and "README.en.md" in read(p)]
    ok("no stale README.en.md links", not stale, str(stale))

    # language switch must be explicit in both entry points
    ok("English README switches to Chinese", re.search(r"\]\(README\.zh-CN\.md\)", readme) is not None)
    ok("Chinese README switches to English", re.search(r"\]\(README\.md\)", read("README.zh-CN.md")) is not None)

    print(f"checked {len(REQUIRED)} required docs: {len(problems)} problem(s)")
    for p in problems:
        print("  " + p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
