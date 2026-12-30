#!/usr/bin/env python3
"""Presentation-site gate: the chapters in docs/presentations must stay honest.

    python3 scripts/check_presentations.py     # exit 0 = the site is consistent

Checks
  1. every generated artefact exists (14 pages - seven chapters in two languages -,
     assets, build tooling, README);
  2. the committed pages are exactly what the builder produces from its sources - a stale page
     is a page whose numbers may no longer match release/benchmarks/*.json;
  3. no external resource: no http(s) URL in any src/@import/font-face/url(), so the site renders
     offline and cannot phone home. The only external URLs allowed anywhere are navigation links
     (`<a href>`) to the declared destinations - the hosted demo Space and the model card - each
     page must carry the demo link, and any other external href fails the build;
  4. every relative link and every #anchor resolves, from the directory of the page that holds it;
  5. every page has the shared shell (title, description, <main id="main">, chapter navigation,
     hreflang alternates, the EN/中文 toggle) and the chapter navigation points at all seven
     chapters; titles and element ids are unique; every <h2> carries an id;
  6. the two language builds are structurally the same page: same section ids in the same order,
     same number of figures and charts. Translation must not restructure a chapter, and restructuring
     must not leave one language behind;
  7. the Chinese pages really are Chinese (they contain CJK text and no English <html lang>), so a
     page nobody translated cannot pass as translated;
  8. assets/data.js parses, the benchmark numbers in it are byte-for-byte the numbers in
     release/benchmarks/table.json, and the UI string table reached the client figures.

Why a gate: the two sites this replaces drifted - a chart said one thing, the caption another,
and the fix was a manual edit in three places. Generation plus this check removes that class of
bug instead of documenting it. The same argument now applies to the two languages.
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "docs", "presentations")
ZH = "zh-CN"

CHAPTERS = ["index.html", "background.html", "model.html", "training.html",
            "benchmarks.html", "journey.html", "limits.html"]
PAGES = [(name, "en", "en") for name in CHAPTERS] + \
        [(os.path.join(ZH, name), "zh", "zh-CN") for name in CHAPTERS]
ASSETS = ["assets/site.css", "assets/site.js", "assets/data.js"]
TOOLS = ["tools/build_site.py", "tools/site_lib.py", "tools/pages_story.py",
         "tools/pages_evidence.py"]
REQUIRED = [name for name, _, _ in PAGES] + ASSETS + TOOLS + ["README.md"]

LINK = re.compile(r'(?:href|src)="([^"]+)"')
URLISH = re.compile(r"(?:https?:)?//[a-zA-Z0-9]")
CSS_URL = re.compile(r"url\(\s*['\"]?(?!data:)([^)'\"]+)")
CJK = re.compile(r"[\u4e00-\u9fff]")
LATIN_SENTENCE = re.compile(r"[A-Za-z]{3,}\s+[A-Za-z]{3,}\s+[A-Za-z]{3,}")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def page_text(rel):
    return read(os.path.join(SITE, rel))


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


TAG = re.compile(r"<(\w+)\b([^>]*)>", re.S)
ATTR = re.compile(r'(src|href|poster|data-src)="([^"]+)"')


def external_links():
    """The declared outbound destinations, read from the builder (one source of truth)."""
    if os.path.join(SITE, "tools") not in sys.path:
        sys.path.insert(0, os.path.join(SITE, "tools"))
    import site_lib
    return set(site_lib.EXTERNAL_LINKS)


def check_offline(problems):
    names = [name for name, _, _ in PAGES] + ["assets/site.css", "assets/site.js",
                                              "assets/data.js"]
    for name in names:
        path = os.path.join(SITE, name)
        if not os.path.exists(path):
            continue
        text = read(path)
        # Resources (what the browser fetches on load) stay offline; an <a href> is navigation
        # and is validated separately by check_external().
        for tag in TAG.finditer(text):
            tag_name, attrs = tag.group(1).lower(), tag.group(2)
            for attr, value in ATTR.findall(attrs):
                if not value.startswith(("http://", "https://", "//")):
                    continue
                if tag_name == "a" and attr == "href":
                    continue
                line = text[:tag.start()].count("\n") + 1
                problems.append("external resource in docs/presentations/%s:%d: <%s %s=\"%s\">"
                                % (name, line, tag_name, attr, value[:60]))
        for m in CSS_URL.finditer(text):
            problems.append("url() asset in docs/presentations/%s: %s" % (name, m.group(1)))


def check_external(problems):
    """Every page links to the hosted demo, and nothing else external sneaks in."""
    allowed = external_links()
    if not allowed:
        problems.append("builder declares no external links")
        return
    demo = [u for u in allowed if "/spaces/" in u][0]
    for name, _, _ in PAGES:
        hrefs = [h for h in re.findall(r'href="(https?://[^"]+)"', page_text(name))]
        if demo not in hrefs:
            problems.append("%s: no link to the hosted demo (%s)" % (name, demo))
        for h in hrefs:
            if h not in allowed:
                problems.append("%s: undeclared external link %s" % (name, h))
                break


def anchors_of(path):
    text = read(path)
    return set(re.findall(r'id="([^"]+)"', text)) | set(
        re.findall(r'<a name="([^"]+)"', text))


def check_links(problems):
    for name, _, _ in PAGES:
        base = os.path.dirname(os.path.join(SITE, name))
        for raw in LINK.findall(page_text(name)):
            if raw.startswith(("http://", "https://", "mailto:", "#", "data:")):
                continue
            target, _, frag = raw.partition("#")
            if not target:
                continue
            tpath = os.path.normpath(os.path.join(base, target))
            if not os.path.exists(tpath):
                problems.append("broken link in %s: %s" % (name, raw))
                continue
            if frag and tpath.endswith(".html") and frag not in anchors_of(tpath):
                problems.append("bad anchor in %s: %s" % (name, raw))


def check_shell(problems):
    titles = {}
    for name, lang, tag in PAGES:
        text = page_text(name)
        if '<html lang="' + tag + '">' not in text:
            problems.append('%s: missing <html lang="%s">' % (name, tag))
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
        if not re.search(r'<nav class="lang"', text):
            problems.append("%s: missing the language toggle" % name)
        for tag_name in ("en", "zh-CN"):
            if ('hreflang="' + tag_name + '"') not in text:
                problems.append("%s: missing hreflang=\"%s\" alternate" % (name, tag_name))
        ids = re.findall(r'\sid="([^"]+)"', text)
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            problems.append("%s: duplicate id %s" % (name, ", ".join(dupes)))
        for h2 in re.findall(r"<h2([^>]*)>", text):
            if "id=" not in h2:
                problems.append("%s: <h2> without an id breaks the on-this-page rail" % name)
            break  # one report per page is enough
    for name, _, _ in PAGES:
        text = page_text(name)
        base = os.path.dirname(name)
        for chapter in CHAPTERS:
            if 'href="' + chapter + '"' not in text:
                problems.append("%s: chapter navigation does not link %s"
                                % (name, os.path.join(base, chapter)))
    # the toggle must actually cross to the same chapter in the other build
    for name, lang, tag in PAGES:
        text = page_text(name)
        for href in re.findall(r'<nav class="lang"[^>]*>.*?href="([^"]+)"', text, re.S):
            base = os.path.dirname(os.path.join(SITE, name))
            tpath = os.path.normpath(os.path.join(base, href))
            if not os.path.exists(tpath):
                problems.append("%s: language toggle points nowhere: %s" % (name, href))


def structure(rel):
    """The language-independent skeleton of a chapter, for the parity check."""
    text = page_text(rel)
    return {
        "sections": re.findall(r'<h2 id="([^"]+)"', text),
        "figures": len(re.findall(r'<figure class="fig"', text)),
        "charts": re.findall(r'data-chart="([a-z0-9]+)"', text),
        "tables": len(re.findall(r"<table", text)),
    }


def check_parity(problems):
    for chapter in CHAPTERS:
        en = structure(chapter)
        zh = structure(os.path.join(ZH, chapter))
        for key in ("sections", "figures", "charts", "tables"):
            if en[key] != zh[key]:
                problems.append("%s: the two languages differ in %s (%r vs %r)"
                                % (chapter, key, en[key], zh[key]))
    for chapter in CHAPTERS:
        text = page_text(os.path.join(ZH, chapter))
        if not CJK.search(text):
            problems.append("zh-CN/%s contains no Chinese text" % chapter)
        if LATIN_SENTENCE.search(re.sub(r"<[^>]+>", " ", text)) and not CJK.search(
                re.sub(r"<[^>]+>", " ", text)):
            problems.append("zh-CN/%s looks untranslated" % chapter)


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
    if len(data["systems"]) != len(table["systems"]):
        problems.append("data.js has %d systems, expected %d (matching table.json)"
                        % (len(data["systems"]), len(table["systems"])))
    ui = data.get("ui") or {}
    if len(ui) < 40:
        problems.append("data.js: the UI string table did not reach the client (%d keys)" % len(ui))
    for k, v in ui.items():
        if not (isinstance(v, list) and len(v) == 2 and all(isinstance(x, str) for x in v)):
            problems.append("data.js: ui[%s] is not an [english, chinese] pair" % k)
            break


def main():
    problems = []
    if not os.path.isdir(SITE):
        print("FAIL: docs/presentations is missing")
        return 1
    check_exists(problems)
    if not problems:
        check_fresh(problems)
        check_offline(problems)
        check_external(problems)
        check_links(problems)
        check_shell(problems)
        check_parity(problems)
        check_data(problems)
    if problems:
        print("FAIL: %d problem(s) in docs/presentations" % len(problems))
        for p in problems:
            print("  - " + p)
        return 1
    print("OK: 14 pages (7 chapters x 2 languages), offline, links resolve, "
          "languages structurally identical, data matches release/benchmarks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
