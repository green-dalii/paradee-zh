#!/usr/bin/env python3
"""Shared build helpers for docs/presentations.

The site is generated, not hand-maintained: seven pages share one HTML shell, and
every number that appears in a chart also appears in the JSON that the chart reads.
That is what makes the "no invented numbers" property checkable (see
scripts/check_presentations.py).

Run the builder from anywhere:

    python3 docs/presentations/tools/build_site.py          # write the pages
    python3 docs/presentations/tools/build_site.py --check   # fail if stale
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(SITE))

# --------------------------------------------------------------------------
# Navigation. Order is the reading order of the site.
# --------------------------------------------------------------------------
NAV = [
    ("index.html", "Overview", "The model in one page"),
    ("background.html", "Background", "The problem, in plain words"),
    ("model.html", "Model", "What is inside the 8.46 MB file"),
    ("training.html", "Training", "How the weights were made"),
    ("benchmarks.html", "Benchmarks", "How it compares to other engines"),
    ("journey.html", "Versions", "What changed, and what did not"),
    ("limits.html", "Limits", "What it cannot do, and how to read numbers"),
]

SYSTEMS = [
    # id, display name, short note shown under the name
    ("ours", "Paradee-zh 8M", "this model - int8 ONNX"),
    ("kokoro82m", "Kokoro-82M", "the teacher, fp32 PyTorch"),
    ("piper", "Piper", "VITS, one voice per language"),
    ("melotts", "MeloTTS", "VITS + BERT prosody"),
    ("primetts21", "PrimeTTS v2.1", "MB-iSTFT-VITS, 16 kHz"),
]

MIB = 1024.0 * 1024.0


# --------------------------------------------------------------------------
# Facts that are not in a JSON file: they are quoted from a named document.
# Each entry carries its source so the site can print it and a reviewer can
# check it without leaving the page.
# --------------------------------------------------------------------------
FACTS = {
    "version": "v1.2.1",
    "released": "2026-11-25",
    "bench_date": "2026-12-01",
    "weights_bytes": 8462409,
    "params_m": 7.885,
    "sample_rate": 24000,
    "vocab_slots": 178,
    "vocab_symbols": 171,
    "opset": 17,
    "voices": 2,
    "rtf_1t": 35.3,
    "rtf_2t": 53.2,
    "text_side_m": 4.232,
    "decoder_m": 3.653,
    "first_audio_s": 2.4,
    "rss_zh_mb": 567,
    # held-out 600-sentence comparison, README.md section "Evaluation"
    "eval600": [
        ("Mandarin CER", 8.49, 8.84, "%", "lower", "Paraformer-zh, 200 sentences"),
        ("English WER", 3.31, 3.45, "%", "lower", "Whisper large-v3, 200 sentences"),
        ("Code-switch CER", 3.79, 5.75, "%", "lower", "Whisper large-v3, 200 sentences"),
        ("Code-switch English-word recall", 0.8467, 0.7983, "", "higher",
         "fraction of mixed-in English words kept"),
        ("UTMOS22 (Mandarin)", 3.57, 3.95, "", "higher",
         "automated naturalness proxy; relative only"),
        ("Speaker similarity to teacher (CAM++)", 0.9445, None, "", "higher",
         "200 sentences, same voice"),
    ],
    # corpus, release/README.md section "Training and distillation"
    "corpus": [
        ("Mandarin", 12000, 23.27, "#0d6a5b"),
        ("English", 8000, 16.37, "#2f6b3f"),
        ("Code-switch", 4000, 5.82, "#b45309"),
    ],
    "corpus_sentences": 24022,
    "corpus_hours": 45.46,
    # decoder training plan, release/README.md
    "stages": [
        ("Hot start", "copy the two published halves of Paradee-8M-v1.3", 0),
        ("Text side", "8,000 steps on teacher durations, pitch, energy, features", 8000),
        ("Decoder, spectral", "20,000 steps of mel + multi-resolution STFT loss", 20000),
        ("Decoder, adversarial", "3,000 steps with a discriminator in the loop", 3000),
    ],
    # version history, CHANGELOG.md delivery table
    "versions": [
        ("1.0.0", "2026-11-14", "First delivery",
         "8.46 MB int8 ONNX, 6/6 acceptance gates. Two voices, code-switching inside a sentence.",
         "The proof that the recipe works end to end.", ""),
        ("1.1.0", "2026-11-16", "Better Mandarin voice",
         "The Mandarin voice changed from zf_002 to zf_023 after a listening test; the whole network was retrained with the same recipe.",
         "Speaker similarity to the target voice 0.9493, Mandarin CER improved across the board.",
         "A different voice, not a better model overall: UTMOS on Mandarin dropped 0.13."),
        ("1.1.1", "2026-11-16", "A reading layer, no new weights",
         "The text front end learned the readings it used to get wrong (tone sandhi, polyphones). Same 8,462,409-byte weight file.",
         "Word-reading accuracy 76.89 % to 95.15 % on the 515 attributable readings (94.59 % counting all 518).",
         "Off by default behind an environment variable, because it changes what the model says."),
        ("1.2.0", "2026-11-17", "The tone fix",
         "Only the text side was retrained, with a new objective for the pitch curve.",
         "Third tone read as fourth tone: 17.90 % to 5.79 %. Audio-side check 2.28 % to 0.97 %.",
         "Not a naturalness release: the pre-registered listening test did not reach its bar."),
        ("1.2.1", "2026-11-25", "Smaller runtime, same weights",
         "Three runtime changes: the English front end loads lazily, joins between segments are trimmed, and unreadable input is reported instead of silently dropped.",
         "Mandarin peak memory 953 MB to 567 MB; pause between segments 810 ms to 150 ms.",
         "Weights are byte-identical to 1.2.0 - do not expect different audio."),
    ],
    # runtime join tolerance, reference/research/runtime-join-tolerance.md
    "silence_mos": [
        (159, 2.9086), (290, 2.9461), (570, 2.9882), (800, 3.0079),
    ],
    # tone error rates, CHANGELOG 1.2.0
    "tone": {"before": 17.90, "after": 5.79, "before_audio": 2.28, "after_audio": 0.97},
}


def esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def fmt_int(n):
    return "{:,}".format(int(round(n)))


def fmt_1(n):
    return "{:.1f}".format(float(n))


# --------------------------------------------------------------------------
# Data assembly
# --------------------------------------------------------------------------
def load_bench():
    table = json.load(open(os.path.join(REPO, "release/benchmarks/table.json"), encoding="utf-8"))
    sizes = json.load(open(os.path.join(REPO, "release/benchmarks/sizes.json"), encoding="utf-8"))
    out = []
    for sid, name, note in SYSTEMS:
        t = table["systems"][sid]
        sz = sizes["systems"][sid]
        st = t["stats"]
        cs = t.get("cs") or {}
        row = {
            "id": sid,
            "name": name,
            "note": note,
            "params_m": sz["params_m"],
            "weights_mib": sz["weights_bytes"] / MIB,
            "runtime_mib": sz["runtime_bytes"] / MIB,
            "install_mib": sz["install_bytes"] / MIB,
            "zh_cer": t["zh_cer"]["cer_mean"] * 100,
            "zh_cer_n": t["zh_cer"]["n"],
            "en_wer": t["en_wer"]["corpus_wer"] * 100,
            "en_wer_n": t["en_wer"]["n"],
            "cs_cer": (cs["cer_mean"] * 100) if cs else None,
            "cs_recall": cs.get("latin_recall_mean") if cs else None,
            "cs_n": cs.get("n"),
            "utmos_zh": t["utmos"]["zh"]["mos_mean"],
            "utmos_en": t["utmos"]["en"]["mos_mean"],
            "rtf": st["rtf_batch"],
            "rss_mb": st["peak_rss_mb"],
            "load_s": st.get("load_s"),
            "license": st.get("license"),
            "deterministic": st.get("deterministic"),
            "artifact": st.get("artifact"),
            "zh_by_cat": {k: v["mean"] * 100 for k, v in t["zh_by_category"].items()},
            "en_by_cat": {k: v["wer_mean"] * 100 for k, v in t["en_by_category"].items()},
            "cs_by_cat": ({k: v["mean"] * 100 for k, v in t["cs_by_category"].items()}
                          if t.get("cs_by_category") else {}),
        }
        out.append(row)
    return out


CATEGORY_LABELS = {
    "dialogue": "dialogue", "erhua": "erhua (r-suffix)", "long": "long sentence",
    "news": "news", "number": "numbers", "polyphone": "polyphones",
    "proper": "proper nouns", "short": "short phrase", "tolerant": "odd symbols",
    "decl": "declarative", "list": "list", "number_spelled": "spelled numbers",
    "question": "question", "quote": "quoted speech",
    "cs1": "1 English term", "cs2": "2 English terms", "cs3": "3 English terms",
    "cs_term": "technical terms",
}
CATEGORY_N = {
    "zh": {"dialogue": 30, "erhua": 11, "long": 21, "news": 40, "number": 32,
           "polyphone": 21, "proper": 21, "short": 12, "tolerant": 12},
    "en": {"decl": 30, "list": 15, "long": 10, "number_spelled": 10,
           "question": 20, "quote": 15},
    "cs": {"cs1": 40, "cs2": 28, "cs3": 22, "cs_term": 10},
}


def build_data():
    """The single object serialised into assets/data.js and used for every table."""
    systems = load_bench()
    return {
        "meta": {
            "version": FACTS["version"],
            "released": FACTS["released"],
            "benchDate": FACTS["bench_date"],
            "n": {"zh": 200, "en": 100, "cs": 100},
        },
        "model": {k: FACTS[k] for k in (
            "weights_bytes", "params_m", "sample_rate", "vocab_slots", "vocab_symbols",
            "opset", "voices", "rtf_1t", "rtf_2t", "text_side_m", "decoder_m",
            "first_audio_s", "rss_zh_mb")},
        "systems": systems,
        "eval600": [{"name": m[0], "student": m[1], "teacher": m[2], "unit": m[3],
                     "better": m[4], "note": m[5]} for m in FACTS["eval600"]],
        "corpus": [{"bucket": b, "sentences": n, "hours": h, "color": c}
                   for b, n, h, c in FACTS["corpus"]],
        "corpusTotal": {"sentences": FACTS["corpus_sentences"],
                        "hours": FACTS["corpus_hours"]},
        "stages": [{"name": s[0], "note": s[1], "steps": s[2]} for s in FACTS["stages"]],
        "versions": [{"version": v[0], "date": v[1], "title": v[2], "what": v[3],
                      "delta": v[4], "caveat": v[5]} for v in FACTS["versions"]],
        "tone": FACTS["tone"],
        "silence": [{"gap_ms": g, "mos": m} for g, m in FACTS["silence_mos"]],
        "categories": CATEGORY_N,
    }


# --------------------------------------------------------------------------
# HTML components
# --------------------------------------------------------------------------
def keynum(value, label, note="", unit=""):
    u = (' <small>' + esc(unit) + '</small>') if unit else ''
    n = ('<div class="n">' + esc(note) + '</div>') if note else ''
    return ('<div class="keynum"><div class="v">' + value + u + '</div>'
            '<div class="k">' + esc(label) + '</div>' + n + '</div>')


def keynums(items):
    return '<div class="keynums">' + "".join(keynum(*it) for it in items) + '</div>'


def table(headers, rows, numeric=(), cls="", first_col="name"):
    """rows: list of (cells, row_cls). cells may contain ready HTML."""
    head = "".join(
        '<th class="num">' + esc(h) + '</th>' if i in numeric
        else '<th>' + esc(h) + '</th>'
        for i, h in enumerate(headers))
    body = []
    for cells, rcls in rows:
        tds = []
        for i, c in enumerate(cells):
            klass = "num" if i in numeric else (first_col if i == 0 else "")
            tds.append('<td' + (' class="' + klass + '"' if klass else '') + '>' + c + '</td>')
        body.append('<tr' + (' class="' + rcls + '"' if rcls else '') + '>' + "".join(tds) + '</tr>')
    return ('<div class="table-wrap"><table' + (' class="' + cls + '"' if cls else '') + '>'
            '<thead><tr>' + head + '</tr></thead><tbody>' + "".join(body)
            + '</tbody></table></div>')


def fold(html, label="see the numbers"):
    return ('<details class="data"><summary>' + esc(label) + '</summary>'
            '<div class="inner">' + html + '</div></details>')


def data_table(a, b, rows, align_right=True):
    """Small 'see the numbers' table folded under a figure."""
    head = '<thead><tr><th>' + esc(a) + '</th><th class="num">' + esc(b) + '</th></tr></thead>'
    body = "".join('<tr><td>' + r[0] + '</td><td class="num">' + r[1] + '</td></tr>' for r in rows)
    return ('<details class="data"><summary>see the numbers</summary>'
            '<div class="inner"><table>' + head + '<tbody>' + body + '</tbody></table></div></details>')


_fig_state = {"n": 0}


def fig(title, body, caption, kicker="Figure", table_html="", extra=""):
    _fig_state["n"] += 1
    n = _fig_state["n"]
    return ('<figure class="fig"><div class="fig-head">'
            '<span class="fig-kicker">' + esc(kicker) + ' ' + str(n) + '</span>'
            '<h3 class="fig-title" style="margin:0;text-transform:none;letter-spacing:-.005em;'
            'font-size:15.5px;color:var(--ink)">' + title + '</h3></div>'
            '<div class="fig-body">' + body + '</div>'
            + extra + table_html +
            '<figcaption class="figcap">' + caption + '</figcaption></figure>')


def reset_figs():
    _fig_state["n"] = 0


def plain(text, label="In plain words"):
    return ('<div class="plain"><span class="lbl">' + esc(label) + '</span><p>'
            + text + '</p></div>')


def note(text, label="Note"):
    return ('<div class="note"><span class="lbl">' + esc(label) + '</span><p>'
            + text + '</p></div>')


def warn(text, label="Caveat"):
    return ('<div class="warn"><span class="lbl">' + esc(label) + '</span><p>'
            + text + '</p></div>')


# --------------------------------------------------------------------------
# Server-rendered tables that sit next to the charts
# --------------------------------------------------------------------------
def bench_table(systems, metric):
    spec = {
        "zh_cer": ("Mandarin CER, lower is better", 2, "%"),
        "en_wer": ("English WER, lower is better", 2, "%"),
        "cs_cer": ("Code-switch CER, lower is better", 2, "%"),
        "cs_recall": ("Code-switch English-word recall, higher is better", 3, ""),
        "utmos_zh": ("UTMOS22 Mandarin (relative only)", 2, ""),
        "utmos_en": ("UTMOS22 English (relative only)", 2, ""),
        "rtf": ("Speed, times faster than real time", 1, "x"),
        "rss_mb": ("Peak memory", 0, " MB"),
        "weights_mib": ("Weight file", 1, " MiB"),
        "params_m": ("Parameters", 2, " M"),
    }[metric]
    rows = []
    for s in systems:
        v = s[metric]
        if v is None:
            rows.append(([s["name"], "n/a"], ""))
            continue
        txt = ("{:,}".format(int(round(v))) if spec[1] == 0 else ("{:.2f}".format(v) if spec[1] == 2 else "{:.3f}".format(v) if spec[1] == 3 else "{:.1f}".format(v)))
        rows.append(([s["name"], txt + spec[2]], "ours" if s["id"] == "ours" else ""))
    return table(["system", spec[0]], rows, numeric=(1,))


def meta_notes():
    return (FACTS["bench_date"], FACTS["version"])


# --------------------------------------------------------------------------
# Page shell
# --------------------------------------------------------------------------
TOC_H2 = re.compile(r'<h2 id="([^"]+)"[^>]*>(.*?)</h2>', re.S)


def toc(body):
    items = []
    for anchor, text in TOC_H2.findall(body):
        text = re.sub(r"<[^>]+>", "", text)
        items.append((anchor, text.strip()))
    return items


def rail(body):
    items = toc(body)
    if not items:
        return ""
    lis = "".join('<li><a href="#' + a + '">' + esc(t) + '</a></li>' for a, t in items)
    return ('<aside class="rail"><p class="rail-title">On this page</p><ol>' + lis
            + '</ol><p class="rail-foot">Every figure is generated from the same '
              'JSON that the caption quotes. Sources are listed at the bottom of each page.'
              '</p></aside>')


def nav_html(current):
    out = []
    for href, label, _ in NAV:
        cur = ' aria-current="page"' if href == current else ''
        out.append('<a href="' + href + '"' + cur + '>' + esc(label) + '</a>')
    return '<nav class="nav" aria-label="Chapters">' + "".join(out) + '</nav>'


def pager(current):
    idx = [n[0] for n in NAV].index(current)
    prev = NAV[idx - 1] if idx > 0 else None
    nxt = NAV[idx + 1] if idx + 1 < len(NAV) else None
    left = ('<a href="' + prev[0] + '"><span class="dir">Previous</span>'
            '<div class="t">' + esc(prev[1]) + '</div></a>') if prev else '<span></span>'
    right = ('<a class="next" href="' + nxt[0] + '"><span class="dir">Next</span>'
             '<div class="t">' + esc(nxt[1]) + '</div></a>') if nxt else '<span></span>'
    return '<nav class="pager" aria-label="Chapter navigation">' + left + right + '</nav>'


FOOTER = (
    '<footer class="foot"><div class="foot-in"><div class="foot-grid">'
    '<div><h5>The model</h5><ul>'
    '<li><a href="../en/quickstart.md">Quickstart (5 minutes)</a></li>'
    '<li><a href="../en/api.md">API reference</a></li>'
    '<li><a href="../en/deployment.md">Deployment and runtime</a></li>'
    '<li><a href="../en/faq.md">FAQ</a></li></ul></div>'
    '<div><h5>The evidence</h5><ul>'
    '<li><a href="../../release/benchmarks/BENCHMARKS.md">Benchmark method and full table</a></li>'
    '<li><a href="../../release/benchmarks/table.json">Per-sentence scores (JSON)</a></li>'
    '<li><a href="../../release/README.md">Model card</a></li>'
    '<li><a href="../../baseline/README.md">Frozen number manifests</a></li></ul></div>'
    '<div><h5>The project</h5><ul>'
    '<li><a href="../../README.md">README</a></li>'
    '<li><a href="../../ROADMAP.md">Roadmap and acceptance gates</a></li>'
    '<li><a href="../../CHANGELOG.md">Change log</a></li>'
    '<li><a href="README.md">About this site</a></li></ul></div>'
    '<div><h5>How to read this site</h5><ul>'
    '<li>Plain words first, terms in a <a href="limits.html#glossary">glossary</a>.</li>'
    '<li>Every number links back to the file it came from.</li>'
    '<li>No trackers, no CDN, no web fonts: works offline.</li></ul></div>'
    '</div><div class="foot-note"><span>Paradee-zh ' + FACTS["version"] +
    ' - Apache-2.0 weights and runtime. Built for first-time readers.</span>'
    '<span>Numbers as of ' + FACTS["bench_date"] + '. Rebuild: python3 docs/presentations/tools/build_site.py</span>'
    '</div></div></footer>'
)


SHELL = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<meta name="description" content="__DESC__">
<meta name="color-scheme" content="light dark">
<link rel="icon" href="data:image/svg+xml,%3Csvg%20xmlns='http://www.w3.org/2000/svg'%20viewBox='0%200%2032%2032'%3E%3Ccircle%20cx='16'%20cy='16'%20r='9'%20fill='%230d6a5b'/%3E%3Ccircle%20cx='16'%20cy='16'%20r='15'%20fill='none'%20stroke='%230d6a5b'%20stroke-opacity='.35'%20stroke-width='1.5'/%3E%3C/svg%3E">
<link rel="stylesheet" href="assets/site.css">
</head>
<body data-page="__SLUG__">
<a class="skip" href="#main">Skip to content</a>
<div class="progress" aria-hidden="true"><i></i></div>
<header class="topbar"><div class="topbar-in">
<a class="brand" href="index.html"><span class="brand-mark" aria-hidden="true"></span>Paradee-zh<span class="brand-sub">8M bilingual TTS</span></a>
__NAV__
</div></header>
<main id="main">__BODY__</main>
__FOOTER__
<script src="assets/data.js"></script>
<script src="assets/site.js"></script>
</body>
</html>
"""


def render(slug, title, desc, body, hero=""):
    page = SHELL
    page = page.replace("__TITLE__", esc(title) + " - Paradee-zh 8M")
    page = page.replace("__DESC__", esc(desc))
    page = page.replace("__SLUG__", slug)
    page = page.replace("__NAV__", nav_html(slug))
    page = page.replace("__FOOTER__", FOOTER)
    page = page.replace("__BODY__", hero + body)
    page = page.replace("<!--PAGER-->", pager(slug + ".html"))
    return page


def page_layout(body, head=""):
    """Wrap one page. head is the page title block; it sits inside the content column."""
    content = head + body
    return ('<div class="wrap"><div class="layout"><div class="content">'
            + content + '<!--PAGER--></div>' + rail(content) + '</div></div>')


def write(path, text):
    full = os.path.join(SITE, path) if not os.path.isabs(path) else path
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(text)
    return full
