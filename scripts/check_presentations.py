#!/usr/bin/env python3
"""Presentation-site gate: the seven pages in docs/presentations must stay honest.

    python3 scripts/check_presentations.py     # exit 0 = the site is consistent

Checks
  1. every generated artefact exists (pages, data, build tooling, README);
  2. the committed pages are exactly what the builder produces from its sources - a stale page
     is a page whose numbers may no longer match release/benchmarks/*.json;
  3. no external resource: no http(s) URL in any src/href/@import/font-face/url(), so the site
     renders offline and cannot phone home;
  4. every relative link and every #anchor resolves inside the site;
  5. every page has the shared shell (title, description, <main id="main">, chapter navigation)
     and the chapter navigation points at all seven pages;
  6. assets/data.js parses and the benchmark numbers in it are byte-for-byte the numbers in
     release/benchmarks/table.json (the one thing the builder could silently get wrong).

Why a gate: the two sites this replaces drifted - a chart said one thing, the caption another,
and the fix was a manual edit in three places. Generation plus this check removes that class of
bug instead of documenting it.
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "docs", "presentations")

PAGES = ["index.html", "background.html", "model.html", "training.html",
         "benchmarks.html", "journey.html", "limits.html"]
ASSETS = ["assets/site.css", "assets/site.js", "assets/data.js"]
TOOLS = ["tools/build_site.py", "tools/site_lib.py", "tools/pages_story.py",
         "tools/pages_evidence.py"]
REQUIRED = PAGES + ASSETS + TOOLS + ["README.md"]

LINK = re.compile(r'(?:href|src)="([^"]+)"')
URLISH = re.compile(r"(?:https?:)?//[a-zA-Z0-9]")
CSS_URL = re.compile(r"url\(\s*['\"]?(?!data:)([^)'\"]+)")


def rel(path):
    return os.path.relpath(path, ROOT)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def check_exists(problems):
    for name in REQUIRED:
        if not os.path.exists(os.path.join(SITE, name)):
            problems.append("missing: docs/presentations/" + name)


def check_fresh(problems):
    out = subprocess.run([sys.executable, os.path.join(SITE, "tools", "build_site.py"),
                          "--check"], capture_output=True, text=True)
    if out.returncode != 0:
        detail = (out.stdout + out.stderr).strip().splitlines()[-2:]
        problems.append("generated pages are stale (run build_site.py): " + " / ".join(detail))


def check_offline(problems):
    for name in [p for p in os.listdir(SITE) if p.endswith(".html")] + \
                ["assets/site.css", "assets/site.js", "assets/data.js"]:
        path = os.path.join(SITE, name)
        if not os.path.exists(path):
            continue
        text = read(path)
        for m in URLISH.finditer(text):
            if text[m.start():m.start() + 18].startswith("http://www.w3.org/"):
                continue  # the SVG namespace, not a network reference
            line = text[:m.start()].count("\n") + 1
            problems.append("external resource in docs/presentations/%s:%d: %s"
                            % (name, line, text[max(0, m.start() - 20):m.start() + 40].strip()))
        for m in CSS_URL.finditer(text):
            problems.append("url() asset in docs/presentations/%s: %s" % (name, m.group(1)))


def anchors_of(path):
    text = read(path)
    return set(re.findall(r'id="([^"]+)"', text)) | set(
        re.findall(r'<a name="([^"]+)"', text))


def check_links(problems):
    for name in PAGES:
        path = os.path.join(SITE, name)
        for raw in LINK.findall(read(path)):
            if raw.startswith(("http://", "https://", "mailto:", "#", "data:")):
                continue
            target, _, frag = raw.partition("#")
            if not target:
                continue
            tpath = os.path.normpath(os.path.join(SITE, target))
            if not os.path.exists(tpath):
                problems.append("broken link in %s: %s" % (name, raw))
                continue
            if frag and tpath.endswith(".html") and frag not in anchors_of(tpath):
                problems.append("bad anchor in %s: %s" % (name, raw))


def check_shell(problems):
    titles = {}
    nav_pages = []
    for name in PAGES:
        text = read(os.path.join(SITE, name))
        if '<html lang="en">' not in text:
            problems.append("%s: missing <html lang=\"en\">" % name)
        m = re.search(r"<title>([^<]+)</title>", text)
        if not m:
            problems.append("%s: missing <title>" % name)
        elif m.group(1) in titles:
            problems.append("%s: duplicate title with %s" % (name, titles[m.group(1)]))
        else:
            titles[m.group(1)] = name
        if '<meta name="description" content="' not in text:
            problems.append("%s: missing meta description" % name)
        if '<main id="main">' not in text:
            problems.append("%s: missing <main id=\"main\">" % name)
        if not re.search(r'<nav class="nav"', text):
            problems.append("%s: missing chapter navigation" % name)
        else:
            nav_pages.append(name)
        ids = re.findall(r'\sid="([^"]+)"', text)
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            problems.append("%s: duplicate id %s" % (name, ", ".join(dupes)))
        for h2 in re.findall(r"<h2([^>]*)>", text):
            if "id=" not in h2:
                problems.append("%s: <h2> without an id breaks the on-this-page rail" % name)
    for name in PAGES:
        text = read(os.path.join(SITE, name))
        for other in PAGES:
            if 'href="' + other + '"' not in text:
                problems.append("%s: chapter navigation does not link %s" % (name, other))


def check_data(problems):
    path = os.path.join(SITE, "assets", "data.js")
    text = read(path)
    body = text[text.index("window.PD ="):].strip()
    body = body[body.index("=") + 1:].rstrip().rstrip(";")
    try:
        data = json.loads(body)
    except ValueError as exc:
        problems.append("assets/data.js is not valid JSON: %s" % exc)
        return
    table = json.load(open(os.path.join(ROOT, "release", "benchmarks", "table.json"),
                           encoding="utf-8"))
    sizes = json.load(open(os.path.join(ROOT, "release", "benchmarks", "sizes.json"),
                           encoding="utf-8"))
    by_id = {s["id"]: s for s in data["systems"]}

    def dig(row, *path):
        """Follow a key path; a missing bucket stays missing (Piper has no code-switch voice)."""
        for key in path:
            if not isinstance(row, dict) or key not in row:
                return None
            row = row[key]
        return row

    expect = {
        "zh_cer": lambda t: dig(t, "zh_cer", "cer_mean"),
        "en_wer": lambda t: dig(t, "en_wer", "corpus_wer"),
        "cs_cer": lambda t: dig(t, "cs", "cer_mean"),
        "utmos_zh": lambda t: dig(t, "utmos", "zh", "mos_mean"),
        "rtf": lambda t: dig(t, "stats", "rtf_batch"),
        "params_m": lambda t: dig(sizes["systems"], t["stats"]["system"], "params_m"),
    }
    scale = {"zh_cer": 100, "en_wer": 100, "cs_cer": 100}
    for sid, sysdata in table["systems"].items():
        if sid not in by_id:
            problems.append("data.js is missing system %s" % sid)
            continue
        for key, fn in expect.items():
            raw = fn(sysdata)
            want = None if raw is None else raw * scale.get(key, 1)
            got = by_id[sid].get(key)
            if want is None:
                if got is not None:
                    problems.append("data.js %s.%s should be null (source has no value), got %r"
                                    % (sid, key, got))
            elif got is None or abs(got - want) > 1e-9:
                problems.append("data.js %s.%s = %r, source says %r" % (sid, key, got, want))
    if len(data["systems"]) != 5:
        problems.append("data.js has %d systems, expected 5" % len(data["systems"]))


def main():
    problems = []
    if not os.path.isdir(SITE):
        print("FAIL: docs/presentations is missing")
        return 1
    check_exists(problems)
    if not problems:
        check_fresh(problems)
        check_offline(problems)
        check_links(problems)
        check_shell(problems)
        check_data(problems)
    if problems:
        print("FAIL: %d problem(s) in docs/presentations" % len(problems))
        for p in problems:
            print("  - " + p)
        return 1
    print("OK: 7 pages, offline, links resolve, data matches release/benchmarks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
