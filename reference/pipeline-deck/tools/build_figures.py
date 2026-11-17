#!/usr/bin/env python3
"""Generate the two generated figures on `experiments.html` from the evidence on disk.

WHY this exists: F1 was hand-written SVG and it drifted from the data — v4 was drawn as a bare
diamond with the note "no CI on disk" while its CI **does** exist in
`.tmp/bench/v2/tonerep_v4_pair.json`, several arms had no whiskers, and two buckets were missing
markers entirely. A figure whose whole job is "who actually won" must be generated, not typed.
The same lesson bit twice: the prose next to the figure carried hand-typed numbers that stopped
matching the picture. So the readout paragraph is generated here too (inside the same BEGIN/END
markers) and the hand-written prose is not allowed to carry arm-level numbers.

WHAT it does:
  1. F1 forest plot — reads the paired-UTMOS verdicts, emits ONE inline SVG (8 arms x zh/cs) into
     `experiments.html` between `<!-- BEGIN/END fig:forest -->`, plus a generated readout line, and
     the same SVG to `assets/fig_forest.svg`. Never invents a number: a row is drawn ONLY from a
     source that exists, and a CI that is not on disk becomes a diamond (◆) with no whisker.
  2. F6 shift plot — the "worst-quarter vs best-quarter" bars for the six 2000-step arms, from the
     table in `reference/research/utmos-is-a-global-shift.md` (that table is the evidence; the md
     is the only place the per-arm rho / quartile deltas were written down). Emitted into
     `<!-- BEGIN/END fig:shift -->` and `assets/fig_shift.svg`.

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


# ---------------------------------------------------------------- the eight arms
v7 = load(os.path.join(B, "night/V7_VERDICT.json"), {}).get("utmos_paired_vs_v11", {})
v7b = load(os.path.join(B, "night/V7B_VERDICT.json"), {}).get("utmos_paired_vs_v11", {})
v3b1 = load(os.path.join(B, "night/V3B1_VERDICT.json"), {}).get("utmos_paired_vs_v11", {})
v6 = load(os.path.join(B, "night/V6_VERDICT.json"), {})
v6r = v6.get("rulers", {}).get("UTMOS_paired_vs_v11", {}) or v6.get("utmos_pair", {})
v4 = load(os.path.join(B, "v2/tonerep_v4_pair.json"), {}).get("buckets", {})
ons = load(os.path.join(B, "night/ONSETW_VERDICT.json"), {}).get("measured", {}).get("utmos_paired_vs_v11", {})
p2k = load(os.path.join(B, "night/paired_2k.json"), {}).get("buckets", {})
v5 = load(os.path.join(B, "night/V5_VERDICT.json"), {}).get("utmos_paired_vs_v11", {})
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
    ("D v3+边界层", {"zh": pair("zh", v3b1), "cs": pair("cs", v3b1)},
     "V3B1_VERDICT.json · utmos_paired_vs_v11"),
    ("B1 边界层", {"zh": pair("zh", v7b), "cs": pair("cs", v7b)},
     "V7B_VERDICT.json · utmos_paired_vs_v11"),
    ("v7 叠加 2k", {"zh": pair("zh", v7), "cs": pair("cs", v7)},
     "V7_VERDICT.json · utmos_paired_vs_v11"),
    ("v6 纯时长", {"zh": pair("zh", v6r), "cs": pair("cs", v6r)},
     "V6_VERDICT.json · rulers.UTMOS_paired_vs_v11"),
    ("v4 F0+时长", {"zh": pair("zh", v4), "cs": pair("cs", v4)},
     "tonerep_v4_pair.json · buckets"),
    ("B 加权 2k（=v1.2）", {"zh": (ons.get("zh"), *(ons.get("zh_ci") or [None, None])),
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
XMIN, XMAX = -0.075, 0.090
X0, X1 = 260.0, 940.0
ROW0, DY = 62.0, 25.0
ZERO = X0 + (0.0 - XMIN) / (XMAX - XMIN) * (X1 - X0)
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif"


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
        return (f'<text x="250" y="{y:.1f}" text-anchor="end" fill="#9a958a" font-size="11.5">{label} · {bucket}'
                f'</text><text x="{X0:.1f}" y="{y:.1f}" fill="#9a958a" font-size="11">（无落盘读数）</text>')
    d, lo, hi = tup
    c = color(d, lo, hi)
    out = [f'<text x="250" y="{y:.1f}" text-anchor="end" fill="#1c1b17" font-size="11.5">{label} · {bucket}</text>']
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


def build_forest():
    rows, y = [], ROW0
    for i, (label, tups, _src) in enumerate(ARMS):
        for bucket in ("zh", "cs"):
            rows.append(row(y, label, tups[bucket], bucket))
            y += DY if bucket == "zh" else DY + (4 if i < len(ARMS) - 1 else 0)
    y_end = y - DY + 4
    ticks = [-0.06, -0.02, 0.0, 0.04, 0.08]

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
           f'<g font-family="{FONT}">'
           f'{band}{tick_svg}'
           f'<line x1="{ZERO:.1f}" y1="40" x2="{ZERO:.1f}" y2="{y_end:.1f}" stroke="#8a857a" stroke-dasharray="3 4"/>'
           f'{"".join(rows)}'
           f'<text x="{X0:.1f}" y="{y_end+34:.1f}" fill="#9a958a" font-size="10.5">'
           f'右 = 比 v1.1 更好 · ◆ = 该桶没有落盘 CI（只画点估计） · 逐句配对 n=200/桶</text>'
           f'</g></svg>')
    return svg


def forest_readout():
    """Prose readout computed from the SAME tuples that draw the picture (no hand-typed numbers)."""
    better, worse, flat = [], [], []
    for label, tups, _src in ARMS:
        for bucket in ("zh", "cs"):
            t = tups[bucket]
            if not t or t[0] is None:
                continue
            d, lo, hi = t
            tag = f"{label.replace('（=v1.2）', '')} {bucket}"
            if lo is not None and lo > 0:
                better.append((d, tag))
            elif hi is not None and hi < 0:
                worse.append((d, tag))
            else:
                flat.append((d, tag))
    better.sort(reverse=True)
    worse.sort()
    fmt = lambda items: "、".join(f"<b>{t} {d:+.3f}</b>" for d, t in items)
    return ('<p class="figcap" id="forest-readout"><b>读数摘要（生成物，随图更新，别手改）</b>：'
            f'区间下界在零线右侧（显著变好）{len(better)} 行 —— {fmt(better)}；'
            f'区间上界在零线左侧（显著变差）{len(worse)} 行 —— {fmt(worse)}；'
            f'其余 {len(flat)} 行的区间都跨 0 ⇒ 只能算"没动"，对这些臂只能拿别的指标（三声判错率、可懂度、耳朵）说事。</p>')


# ---------------------------------------------------------------- F6: global shift
# Evidence: reference/research/utmos-is-a-global-shift.md（结论表，六臂 × 同一批 200 句 zh）.
# 每项 = (臂名, 平均 ΔUTMOS, ρ(逐句Δ, v1.1 逐句分), Δ(最差25%), Δ(最好25%))
SHIFT = [
    ("A 普通 2k", -0.0142, -0.156, 0.0117, -0.0446),
    ("B 加权 2k（=v1.2）", -0.0150, -0.277, 0.0221, -0.0739),
    ("v4 F0+时长", 0.0226, -0.244, 0.0736, -0.0187),
    ("v6 纯时长", 0.0517, -0.292, 0.1034, 0.0026),
    ("C = v7 叠加", 0.0207, -0.234, 0.0685, -0.0231),
    ("B1 边界层", 0.0596, -0.262, 0.0939, -0.0085),
]


def build_shift():
    xmin, xmax = -0.10, 0.12
    x0, x1 = 250.0, 790.0
    row0, dy = 58.0, 44.0

    def sx(v):
        return x0 + (v - xmin) / (xmax - xmin) * (x1 - x0)

    h = row0 + dy * len(SHIFT) + 70
    out = [f'<svg viewBox="0 0 1000 {h:.0f}" role="img" '
           f'aria-label="六个 2000 步臂：最差 25% 句与最好 25% 句的逐句 ΔUTMOS">'
           f'<g font-family="{FONT}">']
    for t in (-0.10, -0.05, 0.0, 0.05, 0.10):
        c = "#8a857a" if t == 0 else "#e8e3d8"
        dash = ' stroke-dasharray="3 4"' if t == 0 else ""
        out.append(f'<line x1="{sx(t):.1f}" y1="40" x2="{sx(t):.1f}" y2="{row0+dy*len(SHIFT)-10:.0f}" '
                   f'stroke="{c}"{dash}/>')
        out.append(f'<text x="{sx(t):.1f}" y="{row0+dy*len(SHIFT)+8:.0f}" text-anchor="middle" '
                   f'fill="#7d786e" font-size="11">{("%+.2f" % t).replace("-", "−")}</text>')
    out.append(f'<text x="{sx(0.11):.1f}" y="28" text-anchor="end" fill="#9a958a" font-size="10.5">'
               f'逐句 ΔUTMOS（相对 v1.1，n=200 句/臂）</text>')
    for i, (label, mean, rho, q1, q4) in enumerate(SHIFT):
        y = row0 + dy * i
        out.append(f'<text x="240" y="{y+4:.1f}" text-anchor="end" fill="#1c1b17" font-size="11.5">{label}</text>')
        # mean marker
        out.append(f'<line x1="{sx(mean):.1f}" y1="{y-11:.1f}" x2="{sx(mean):.1f}" y2="{y+11:.1f}" '
                   f'stroke="#1c1b17" stroke-width="2"/>')
        for v, yy, fill, lab in ((q1, y - 8, "#3f6b4a", "最差 25%"), (q4, y + 8, "#a2742c", "最好 25%")):
            xa, xb = sorted((sx(0.0), sx(v)))
            out.append(f'<rect x="{xa:.1f}" y="{yy-4:.1f}" width="{max(xb-xa, 1.2):.1f}" height="8" rx="2" fill="{fill}"/>')
            tx = sx(v) + (7 if v >= 0 else -7)
            anchor = "start" if v >= 0 else "end"
            out.append(f'<text x="{tx:.1f}" y="{yy+4:.1f}" text-anchor="{anchor}" fill="{fill}" font-size="10.5">'
                       f'{v:+.3f}</text>')
        out.append(f'<text x="835" y="{y+4:.1f}" fill="#55524a" font-size="11">ρ = {rho:+.3f}</text>')
        out.append(f'<text x="995" y="{y+4:.1f}" text-anchor="end" fill="#55524a" font-size="11">{mean:+.4f}</text>')
    out.append(f'<text x="835" y="28" fill="#9a958a" font-size="10.5">ρ(Δ, v1.1 分数)</text>')
    out.append(f'<text x="995" y="28" text-anchor="end" fill="#9a958a" font-size="10.5">平均 Δ</text>')
    ly = row0 + dy * len(SHIFT) + 30
    out.append(f'<rect x="250" y="{ly-8:.0f}" width="14" height="8" rx="2" fill="#3f6b4a"/>'
               f'<text x="272" y="{ly:.0f}" fill="#55524a" font-size="11">Δ(最差 25% 句)</text>')
    out.append(f'<rect x="420" y="{ly-8:.0f}" width="14" height="8" rx="2" fill="#a2742c"/>'
               f'<text x="442" y="{ly:.0f}" fill="#55524a" font-size="11">Δ(最好 25% 句)</text>')
    out.append(f'<line x1="600" y1="{ly-11:.0f}" x2="600" y2="{ly+3:.0f}" stroke="#1c1b17" stroke-width="2"/>'
               f'<text x="610" y="{ly:.0f}" fill="#55524a" font-size="11">该臂平均 Δ</text>')
    out.append('</g></svg>')
    return "".join(out)


def shift_readout():
    """Prose readout for F6, computed from SHIFT (no hand-typed numbers)."""
    q1lo = min(s[3] for s in SHIFT)
    q1hi = max(s[3] for s in SHIFT)
    rhos = [s[2] for s in SHIFT]
    q4neg = sum(1 for s in SHIFT if s[4] < 0)
    return ('<p class="figcap" id="shift-readout"><b>读数摘要（生成物，随图更新，别手改）</b>：'
            f'六个臂的"最差四分位"收益从 {q1lo:+.4f} 到 {q1hi:+.4f}，形状一致；'
            f'"最好四分位"里有 {q4neg} 个臂反而是负的；'
            f'秩相关 ρ 全部落在 {min(rhos):+.3f} … {max(rhos):+.3f}（都在负侧、量级接近）⇒ '
            '收益集中在最差句是"2000 步重训"的通用性质，不是任何一条机制的签名；'
            '臂与臂的差别几乎只在最右列"平均 Δ"上。</p>')



# ---------------------------------------------------------------- F7: dose / threshold
# Evidence: reference/research/audibility-thresholds.md §1（阈值）与 §2/§4（本栈剂量）.
# 每项 = (标签, 低倍数, 高倍数, 单位说明)
AUDIB = [
    ("三声音高（+60¢ 对 400¢ 语流分辨）", 0.15, 0.40, "60–80¢ ÷ 400¢"),
    ("T4 局部时长（+65–110 ms 对 20 ms DL）", 2.9, 5.5, "65–110 ms ÷ 20 ms"),
    ("T4 句子级语速（+4.61 % 对 5 % JND）", 0.92, 0.92, "+4.61 % ÷ 5 %"),
    ("其它办法（UTMOS 期望 ÷ 已测到的 0.02 分档）", 0.0, 2.4, "0–0.05 ÷ 0.02 分档（期望上限）"),
]


def build_audib():
    xmax = 6.0
    x0, x1 = 300.0, 900.0
    row0, dy = 66.0, 62.0

    def sx(v):
        return x0 + v / xmax * (x1 - x0)

    h = row0 + dy * len(AUDIB) + 70
    out = [f'<svg viewBox="0 0 1000 {h:.0f}" role="img" '
           f'aria-label="四类改动量相对耳朵门槛的倍数（1.0 = 刚好能听出）">'
           f'<g font-family="{FONT}">']
    # threshold line at 1.0
    out.append(f'<line x1="{sx(1.0):.1f}" y1="30" x2="{sx(1.0):.1f}" y2="{row0+dy*len(AUDIB)-14:.0f}" '
               f'stroke="#8a857a" stroke-dasharray="3 4"/>')
    out.append(f'<text x="{sx(1.0)+6:.1f}" y="24" fill="#8a857a" font-size="10.5">门槛 1×（刚好听得出）</text>')
    for t in (0, 2, 4, 6):
        c = "#e8e3d8" if t else "#cfc8b8"
        out.append(f'<line x1="{sx(t):.1f}" y1="30" x2="{sx(t):.1f}" y2="{row0+dy*len(AUDIB)-14:.0f}" stroke="{c}"/>')
        out.append(f'<text x="{sx(t):.1f}" y="{row0+dy*len(AUDIB)+8:.0f}" text-anchor="middle" '
                   f'fill="#7d786e" font-size="11">{t}×</text>')
    for i, (label, lo, hi, unit) in enumerate(AUDIB):
        y = row0 + dy * i
        out.append(f'<text x="290" y="{y-8:.1f}" text-anchor="end" fill="#1c1b17" font-size="11.5">{label}</text>')
        out.append(f'<text x="290" y="{y+6:.1f}" text-anchor="end" fill="#8c877b" font-size="10">{unit}</text>')
        good = hi >= 1.0
        color = "#3f6b4a" if good else "#a2742c"
        xa, xb = sx(lo), sx(hi)
        bh = 18
        out.append(f'<rect x="{xa:.1f}" y="{y-bh/2:.1f}" width="{max(xb-xa, 2.0):.1f}" height="{bh}" rx="3" '
                   f'fill="{color}" opacity=".85"/>')
        if hi != lo:
            txt = f"{lo:.2g}–{hi:.2g}×"
        else:
            txt = f"{hi:.2g}×"
        tx = xb + 8
        out.append(f'<text x="{tx:.1f}" y="{y+4:.1f}" fill="{color}" font-size="11" font-weight="600">{txt}</text>')
    out.append('</g></svg>')
    return "".join(out)


def audib_readout():
    """Prose readout for F7, computed from AUDIB (no hand-typed numbers)."""
    real_over = [hi for _, _, hi, _ in AUDIB[:3] if hi >= 1.0]
    under = [hi for _, _, hi, _ in AUDIB[:3] if hi < 1.0]
    hi_max = max(hi for _, _, hi, _ in AUDIB[:3])
    ceil = AUDIB[3][2]
    return ('<p class="figcap" id="audib-readout"><b>读数摘要（生成物，随图更新，别手改）</b>：'
            f'前三条"真改动"里只有 <b>{len(real_over)} 条</b>整段过 1×（最高 {hi_max:.3g}×），'
            f'另有 <b>{len(under)} 条</b>整段在门槛以下；'
            f'第四条"其它办法"是<b>期望值的最乐观上端</b>（{ceil:.3g}×），不是实测机制。'
            '⇒ 剩下的杠杆即使全都成功，可听收益也只是"局部节奏变了、没变差"，而不是"整体更好听"。</p>')


def write_svg(name, svg):
    open(os.path.join(DECK, "assets", name), "w", encoding="utf-8").write(svg + "\n")


def inline(page, name, payload):
    s = open(page, encoding="utf-8").read()
    pat = re.compile(r"(<!-- BEGIN fig:%s.*?-->)(.*?)(<!-- END fig:%s -->)" % (name, name), re.S)
    if not pat.search(s):
        raise SystemExit(f"markers <!-- BEGIN/END fig:{name} --> not found in experiments.html")
    s = pat.sub(lambda m: m.group(1) + payload + m.group(3), s, count=1)
    open(page, "w", encoding="utf-8").write(s)


def main():
    page = os.path.join(DECK, "experiments.html")
    forest = build_forest()
    write_svg("fig_forest.svg", forest)
    inline(page, "forest", "  " + forest + "\n  " + forest_readout() + "\n")

    shift = build_shift()
    write_svg("fig_shift.svg", shift)
    inline(page, "shift", "\n      " + shift + "\n      " + shift_readout() + "\n    ")

    audib = build_audib()
    write_svg("fig_audib.svg", audib)
    inline(page, "audib", "\n      " + audib + "\n      " + audib_readout() + "\n    ")

    print("wrote assets/fig_forest.svg + fig_shift.svg + fig_audib.svg and inlined all into experiments.html")
    for label, tups, src in ARMS:
        for b in ("zh", "cs"):
            t = tups[b]
            print(f"  {label:<14} {b}  " + (f"{t[0]:+.4f} [{t[1]:+.4f},{t[2]:+.4f}]" if t and t[1] is not None
                                             else f"{t[0]:+.4f} (no CI)" if t else "MISSING"))


if __name__ == "__main__":
    main()
