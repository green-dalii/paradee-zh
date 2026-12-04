"""Documentation and canonical-config contract.

These run everywhere (no model, no front end) and fail when the public documentation layer or the
tracked config drifts. They complement scripts/check_docs_i18n.py: the script is the release gate,
this is the cheap test that runs in every pytest invocation.
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def test_english_default_and_chinese_counterpart():
    assert os.path.exists(os.path.join(ROOT, "README.md"))
    assert os.path.exists(os.path.join(ROOT, "README.zh-CN.md"))
    en, zh = read("README.md"), read("README.zh-CN.md")
    assert "](README.zh-CN.md)" in en
    assert "](README.md)" in zh
    assert "README.en.md" not in en


def test_required_public_docs_exist():
    for rel in ("CONTRIBUTING.md", "CONTRIBUTING.zh-CN.md", "CODE_OF_CONDUCT.md", "SUPPORT.md",
                "SECURITY.md", "docs/README.md", "docs/en/quickstart.md", "docs/en/api.md",
                "docs/en/faq.md", "docs/en/deployment.md", "release/README.md"):
        assert os.path.exists(os.path.join(ROOT, rel)), rel


def test_fixtures_live_with_the_tests():
    # data-only golden inputs belong in tests/fixtures/, not next to the tools
    for rel in ("tests/fixtures/g2p_b1_gold.jsonl", "tests/fixtures/g2p_b1_phrases.json",
                "tests/fixtures/README.md"):
        assert os.path.exists(os.path.join(ROOT, rel)), rel
    assert not os.path.exists(os.path.join(ROOT, "scripts", "g2p_b1_gold.jsonl"))
    assert not os.path.exists(os.path.join(ROOT, "scripts", "g2p_b1_phrases.json"))


def test_deployment_guides_are_parallel_and_root_name_is_a_pointer():
    en = os.path.join(ROOT, "docs", "en", "deployment.md")
    zh = os.path.join(ROOT, "docs", "zh-CN", "deployment.md")
    assert os.path.exists(en) and os.path.exists(zh)
    assert "../zh-CN/deployment.md" in read("docs/en/deployment.md")
    stub = read("DEPLOY.md")
    assert "docs/zh-CN/deployment.md" in stub and len(stub) < 1000, "DEPLOY.md must stay a pointer"


def test_scripts_readme_documents_the_layout():
    text = read("scripts/README.md")
    assert "large_pinyin_corpus.json" in text  # shipped runtime data stays beside the runtime
    assert "tests/fixtures" in text


def test_model_card_has_hub_metadata():
    card = read("release/README.md")
    front = card.split("---\n", 2)[1]
    for key in ("pretty_name:", "model-index:", "pipeline_tag: text-to-speech", "license: apache-2.0"):
        assert key in front, key


def test_tracked_config_matches_model_contract():
    cfg = json.load(open(os.path.join(ROOT, "configs", "config_zh.json"), encoding="utf-8"))
    assert cfg["n_token"] == 178
    assert len(cfg["vocab"]) == 171
    assert cfg["voices"] == ["af_heart", "zf_023"]
    assert cfg["languages"] == {"af_heart": "en-us", "zf_023": "zh"}
    assert cfg["sample_rate"] == 24000


PRESENTATION_PAGES = ["index.html", "background.html", "model.html", "training.html",
                      "benchmarks.html", "journey.html", "limits.html"]
PRESENTATION_LANGS = {"": "en", "zh-CN/": "zh-CN"}
CJK = re.compile(r"[\u4e00-\u9fff]")


_EXTERNAL_NAV = None


def _declared_external_links():
    """The builder's declared outbound destinations (one source of truth, not a copy)."""
    global _EXTERNAL_NAV
    if _EXTERNAL_NAV is None:
        sys.path.insert(0, os.path.join(ROOT, "docs", "presentations", "tools"))
        import site_lib
        _EXTERNAL_NAV = set(site_lib.EXTERNAL_LINKS)
    return _EXTERNAL_NAV


def _external_refs(html):
    """Split external URLs into what the page loads (resources) and where it links (<a href>)."""
    resources, nav = [], []
    for tag in re.finditer(r"<(\w+)\b([^>]*)>", html, re.S):
        name, attrs = tag.group(1).lower(), tag.group(2)
        for attr, value in re.findall(r'(src|href|poster|data-src)="([^"]+)"', attrs):
            if not value.startswith(("http://", "https://", "//")):
                continue
            if name == "a" and attr == "href":
                nav.append(value)
            else:
                resources.append((name, attr, value))
    return resources, nav


def test_presentations_site_is_complete_and_offline():
    site = os.path.join(ROOT, "docs", "presentations")
    for prefix in PRESENTATION_LANGS:
        for name in PRESENTATION_PAGES:
            assert os.path.exists(os.path.join(site, prefix + name)), prefix + name
    for name in ["assets/site.css", "assets/site.js", "assets/data.js", "README.md"]:
        assert os.path.exists(os.path.join(site, name)), name
    for prefix, tag in PRESENTATION_LANGS.items():
        for name in PRESENTATION_PAGES:
            html = read("docs/presentations/" + prefix + name)
            assert '<html lang="' + tag + '">' in html, prefix + name
            assert '<main id="main">' in html, prefix + name
            assert '<nav class="lang"' in html, prefix + name
            assert 'hreflang="en"' in html and 'hreflang="zh-CN"' in html, prefix + name
            # Nothing the browser *fetches* may be external (the site renders offline); the only
            # absolute URLs allowed are <a href> navigation to the declared destinations, and every
            # page must carry the hosted-demo link. Same policy as scripts/check_presentations.py.
            body = html.replace("http://www.w3.org/", "")
            assert "http://" not in body, prefix + name
            resources, nav = _external_refs(body)
            assert not resources, (prefix + name, resources[:2])
            allowed = _declared_external_links()
            assert nav, prefix + name
            assert set(nav) <= allowed, (prefix + name, sorted(set(nav) - allowed))


def test_presentations_speak_chinese_when_they_should():
    for name in PRESENTATION_PAGES:
        zh = read("docs/presentations/zh-CN/" + name)
        assert CJK.search(zh), name


def test_presentations_languages_are_structurally_identical():
    """Translation must not restructure a chapter, and restructuring must not leave a language behind."""
    for name in PRESENTATION_PAGES:
        en = read("docs/presentations/" + name)
        zh = read("docs/presentations/zh-CN/" + name)
        for pattern in (r'<h2 id="([^"]+)"', r'data-chart="([a-z0-9]+)"'):
            assert re.findall(pattern, en) == re.findall(pattern, zh), (name, pattern)
        assert en.count('<figure class="fig"') == zh.count('<figure class="fig"'), name


def test_presentations_generated_pages_are_current():
    """A committed page that no longer matches its sources is a page with unverifiable numbers."""
    out = subprocess.run([sys.executable, "docs/presentations/tools/build_site.py", "--check"],
                         cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, (out.stdout + out.stderr)[-2000:]
