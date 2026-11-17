#!/usr/bin/env python3
"""Generate the forest plot (F1) on `experiments.html` from the verdict JSONs on disk.

WHY this exists: F1 was hand-written SVG and it drifted from the data — v4 was drawn as a bare
diamond with the note "no CI on disk" while its CI **does** exist in
`.tmp/bench/v2/tonerep_v4_pair.json`, several arms had no whiskers, and two buckets were missing
markers entirely. A figure whose whole job is "who actually won" must be generated, not typed.

WHAT it does: reads the paired-UTMOS verdicts, emits ONE inline SVG (12 rows = 6 arms x zh/cs) into
`experiments.html` between the `<!-- BEGIN/END fig:forest -->` markers, and the same SVG to
`assets/fig_forest.svg` for reference. Never invents a number: a row is drawn ONLY from a source that
exists, and a CI that is not on disk becomes a diamond (◆) with no whisker.

Run: python3 tools/build_figures.py            (from reference/pipeline-deck/)
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DECK = os.path.dirname(HERE)
ROOT = os.path.abspath(os.path.join(DECK, "..", ".."))
B = os.path.join(ROOT, ".tmp/bench")


def load(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def pair(bucket, f, key_ci=("ci", "ci_lo", "ci_hi")):
    """normalise the several shapes the verdict jsons use (delta/ci vs delta/ci_lo/ci_hi)."""
    if not f or bucket not in f:
        return None
    v = f[bucket]
    d = v.get("delta")
    if d is None:
        return None
    if isinstance(v.get("ci"), (list, tuple)) and len(v["ci"]) == 2:
        return (d, v["ci"][0], v["ci"][1])
    lo, hi = v.get("ci_lo"), v.get("ci_hi")
    return (d, lo, hi) if lo is not None and hi is not None else (d, None, None)


# ---------------------------------------------------------------- the six arms
v6 = load(os.path.join(B, "night/V6_VERDICT.json"), {})
v6r = v6.get("rulers", {}).get("UTMOS_paired_vs_v11", {}) or v6.get("utmos_pair", {})
v4 = load(os.path.join(B, "v2/tonerep_v4_pair.json"), {}).get("buckets", {})
ons = load(os.path.join(B, "night/ONSETW_VERDICT.json"), {}).get("measured", {}).get("utmos_paired_vs_v11", {})
p2k = load(os.path.join(B, "night/paired_2k.json"), {}).get("buckets", {})
v5 = load(os.path.join(B, "night/V5_VERDICT.json"), {}).get("utmos_paired_vs_v11", {})
v7 = load(os.path.join(B, "night/V7_VERDICT.json"), {}).get("utmos_paired_vs_v11", {})
fa = load(os.path.join(B, "night/FULL_ARM_VERDICT.json"), {}).get("utmos_delta", {})

# 8k arm: no CI in the json; both CIs are the paired-bootstrap read-out recorded in
# reference/research/a1p-probe-2k.md §13.1 (zh -0.0363 [-0.058,-0.015] / cs -0.0367 [-0.056,-0.019]).
EIGHTK_CI = {"zh": (-0.058, -0.015), "cs": (-0.056, -0.019)}


def with_doc_ci(d, bucket):
    if d is None or bucket not in d:
        return None
    lo, hi = EIGHTK_CI[bucket]
    return (d[bucket], lo, hi)


ARMS = [
    ("v7 叠加 2k", {"zh": pair("zh", v7), "cs": pair("cs", v7)},
     "V7_VERDICT.json · utmos_paired_vs_v11"),
    ("v6 纯时长", {"zh": pair("zh", v6r), "cs": pair("cs", v6r)},
     "V6_VERDICT.json · rulers.UTMOS_paired_vs_v11"),
    ("v4 F0+时长", {"zh": pair("zh", v4), "cs": pair("cs", v4)},
     "tonerep_v4_pair.json · buckets"),
    ("B 加权 2k", {"zh": (ons.get("zh"), *(ons.get("zh_ci") or [None, None])),
                   "cs": (ons.get("cs"), None, None)},
     "ONSETW_VERDICT.json · measured.utmos_paired_vs_v11（cs 无落盘 CI）"),
    ("A 普通 2k", {"zh": pair("zh", p2k), "cs": pair("cs", p2k)},
     "paired_2k.json · buckets"),
    ("v5 cs 重夹", {"zh": (v5.get("zh"), *(v5.get("zh_ci") or [None, None])),
                    "cs": (v5.get("cs"), *(v5.get("cs_ci") or [None, None]))},
     "V5_VERDICT.json · utmos_paired_vs_v11"),
    ("8k 满臂", {"zh": with_doc_ci(fa, "zh"), "cs": with_doc_ci(fa, "cs")},
     "FULL_ARM_VERDICT.json · utmos_delta（点）+ a1p-probe-2k §13.1（CI）"),
]

FLOOR = 0.011
XMIN, XMAX = -0.075, 0.085
X0, X1 = 232.0, 968.0
ROW0, DY = 62.0, 27.0
ZERO = X0 + (0.0 - XMIN) / (XMAX - XMIN) * (X1 - X0)


def X(v):
    return X0 + (v - XMIN) / (XMAX - XMIN) * (X1 - X0)


def color(d, lo, hi):
    if lo is None or hi is None:
        return "#6e4e63"                      # no CI -> neutral violet, drawn as a diamond
    if lo > 0:
        return "#3f6b4a"                      # significantly better
    if hi < 0:
        return "#a34a3a"                      # significantly worse
    return "#2f5d80"                          # CI crosses 0 -> "can't tell"


def row(y, label, tup, bucket):
    if tup is None or tup[0] is None:
        return (f'<text x="222" y="{y:.1f}" text-anchor="end" fill="#9a958a" font-size="11.5">{label} · {bucket}'
                f'</text><text x="{X0:.1f}" y="{y:.1f}" fill="#9a958a" font-size="11">（无落盘读数）</text>')
    d, lo, hi = tup
    c = color(d, lo, hi)
    out = [f'<text x="222" y="{y:.1f}" text-anchor="end" fill="#1c1b17" font-size="11.5">{label} · {bucket}</text>']
    if lo is not None and hi is not None:
        out.append(f'<line x1="{X(lo):.1f}" y1="{y:.1f}" x2="{X(hi):.1f}" y2="{y:.1f}" stroke="{c}" '
                   f'stroke-width="2.4" stroke-linecap="round" opacity=".55"/>')
        out.append(f'<line x1="{X(lo):.1f}" y1="{y-4:.1f}" x2="{X(lo):.1f}" y2="{y+4:.1f}" stroke="{c}" stroke-width="1.6"/>')
        out.append(f'<line x1="{X(hi):.1f}" y1="{y-4:.1f}" x2="{X(hi):.1f}" y2="{y+4:.1f}" stroke="{c}" stroke-width="1.6"/>')
        out.append(f'<circle cx="{X(d):.1f}" cy="{y:.1f}" r="4.6" fill="{c}"/>')
    else:
        out.append(f'<path d="M{X(d):.1f} {y-5.2:.1f} L{X(d)+5.2:.1f} {y:.1f} L{X(d):.1f} {y+5.2:.1f} '
                   f'L{X(d)-5.2:.1f} {y:.1f} Z" fill="{c}"/>')
    txt = f"{d:+.3f}" + ("" if lo is not None else " ◆")
    out.append(f'<text x="{X(d)+9:.1f}" y="{y+4:.1f}" fill="{c}" font-size="11" font-weight="600">{txt}</text>')
    return "".join(out)


def build():
    rows, y = [], ROW0
    for i, (label, tups, _src) in enumerate(ARMS):
        for bucket in ("zh", "cs"):
            rows.append(row(y, label, tups[bucket], bucket))
            y += DY if bucket == "zh" else DY + (4 if i < len(ARMS) - 1 else 0)
    y_end = y - DY + 4
    ticks = [-0.06, -0.02, 0.0, 0.04, 0.07]

    def tick(t):
        if t == 0:
            attrs = 'stroke="#8a857a" stroke-dasharray="3 4"'
            lab = "0"
        else:
            attrs = 'stroke="#e8e3d8"'
            lab = ("%+.2f" % t).replace("-", "−")
        return (f'<line x1="{X(t):.1f}" y1="44" x2="{X(t):.1f}" y2="{y_end:.1f}" {attrs}/>'
                f'<text x="{X(t):.1f}" y="{y_end+20:.1f}" text-anchor="middle" fill="#7d786e" '
                f'font-size="11">{lab}</text>')

    tick_svg = "".join(tick(t) for t in ticks)
    band = (f'<rect x="{X(-FLOOR):.1f}" y="40" width="{X(FLOOR)-X(-FLOOR):.1f}" height="{y_end-40+6:.1f}" '
            f'fill="#efece4" opacity=".85"/>'
            f'<text x="{ZERO:.1f}" y="30" text-anchor="middle" fill="#9a958a" font-size="10.5">'
            f'测量地板 ±{FLOOR}</text>')
    svg = (f'<svg viewBox="0 0 1000 {y_end+34:.0f}" role="img" '
           f'aria-label="相对 v1.1 的配对 Δ UTMOS（{len(ARMS)} 条实验臂 × zh/cs）：'
           f'点 = 均值，横线 = 95% 配对自举区间，灰带 = 测量地板">'
           f'<g font-family="-apple-system,BlinkMacSystemFont,\'Segoe UI\',sans-serif">'
           f'{band}{tick_svg}'
           f'<line x1="{ZERO:.1f}" y1="40" x2="{ZERO:.1f}" y2="{y_end:.1f}" stroke="#8a857a" stroke-dasharray="3 4"/>'
           f'{"".join(rows)}'
           f'<text x="{X0:.1f}" y="{y_end+34:.1f}" fill="#9a958a" font-size="10.5">'
           f'右 = 比 v1.1 更好 · ◆ = 该桶没有落盘 CI（只画点估计） · 逐句配对 n=200/桶</text>'
           f'</g></svg>')
    return svg


def main():
    svg = build()
    open(os.path.join(DECK, "assets/fig_forest.svg"), "w", encoding="utf-8").write(svg + "\n")
    page = os.path.join(DECK, "experiments.html")
    s = open(page, encoding="utf-8").read()
    pat = re.compile(r"(<!-- BEGIN fig:forest.*?-->\n).*?(\n\s*<!-- END fig:forest -->)", re.S)
    if not pat.search(s):
        raise SystemExit("markers <!-- BEGIN/END fig:forest --> not found in experiments.html")
    s = pat.sub(lambda m: m.group(1) + "  " + svg + m.group(2), s, count=1)
    open(page, "w", encoding="utf-8").write(s)
    print("wrote assets/fig_forest.svg and inlined it into experiments.html")
    for label, tups, src in ARMS:
        for b in ("zh", "cs"):
            t = tups[b]
            print(f"  {label:<10} {b}  " + (f"{t[0]:+.4f} [{t[1]:+.4f},{t[2]:+.4f}]" if t and t[1] is not None
                                             else f"{t[0]:+.4f} (no CI)" if t else "MISSING"))


if __name__ == "__main__":
    main()
