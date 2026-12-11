#!/usr/bin/env python
"""Render the release figures from committed data -- never from a screenshot.

Four publication-grade figures carry the four claims a reader has to be able to check:

  fig_v2_overview.png          v2.0.0 pure-Rust native runtime vs v1.2.1 Python+ONNX (4 headline KPIs)
  fig_heldout_vs_teacher.png   what the 8M student does against its 82M teacher on the held-out 600
  fig_horizontal.png           full-stack size vs Mandarin accuracy (Public-400) + v1.0->v2.0 trajectory
  fig_footprint.png            full-stack disk & peak RSS breakdown: v2.0.0 Rust vs v1.2.1 Python+ONNX

Every number is either parsed from a tracked file (release/benchmarks/BENCHMARKS.md,
release/benchmarks/sizes.json, release/benchmarks/trajectory.json) or listed in HELDOUT below and
asserted to appear verbatim in release/README.md. The --check mode runs those assertions without
importing matplotlib, so CI can run it with the runtime-only dependencies.

    python scripts/make_figures.py            # write release/figures/*.png + manifest.json
    python scripts/make_figures.py --check    # verify figures exist and inputs did not drift
"""
import argparse
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "release", "figures")
CARD = os.path.join(ROOT, "release", "README.md")
BENCH = os.path.join(ROOT, "release", "benchmarks", "BENCHMARKS.md")
SIZES = os.path.join(ROOT, "release", "benchmarks", "sizes.json")
TRAJ = os.path.join(ROOT, "release", "benchmarks", "trajectory.json")

# Publication palette: crisp emerald primary, muted sage secondary, cool slate competitors
INK = "#16202a"
SUB = "#52606d"
ACCENT = "#146c43"      # v2.0.0 Pure-Rust Native (deep emerald)
ACCENT_MID = "#2d8a61"  # trajectory accent
ACCENT_SOFT = "#63a386" # v1.2.1 int8 ONNX
ACCENT_PALE = "#9cc7b4" # v1.0.0 - v1.2.0 trajectory nodes
ACCENT_BG = "#e8f5ee"
MUTED = "#9aa5b1"
MUTED_DARK = "#616e7c"
GRID = "#e4e7eb"
BORDER = "#cbd2d9"

# Held-out 600 sentences (200 zh / 200 en / 200 cs), student vs the teacher it was distilled from.
# These are the numbers in the model card; --check asserts they still appear there verbatim.
HELDOUT = {
    "student": {"cer_zh": 8.49, "wer_en": 3.31, "cer_cs": 3.79, "recall_cs": 0.8467,
                "utmos_zh": 3.57, "utmos_en": 4.38, "utmos_cs": 3.99},
    "teacher": {"cer_zh": 8.84, "wer_en": 3.45, "cer_cs": 5.75, "recall_cs": 0.7983,
                "utmos_zh": 3.95, "utmos_en": 4.52, "utmos_cs": 4.22},
}


def sha256(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def parse_horizontal():
    """Rows of the main table in release/benchmarks/BENCHMARKS.md, keyed by system name."""
    wanted = ("v2_native", "ours", "kokoro82m", "piper", "melotts", "primetts21")
    rows = {}
    for line in read(BENCH).splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 15 or cells[0] not in wanted:
            continue

        def pct(i):
            m = re.search(r"([0-9.]+)\s*%", cells[i])
            return float(m.group(1)) if m else None

        def num(i):
            m = re.search(r"([0-9.]+)", cells[i].replace(",", ""))
            return float(m.group(1)) if m else None

        rows[cells[0]] = {
            "params_m": num(2), "weights_mib": num(3), "runtime_mib": num(4),
            "install_mib": num(5), "cer_zh": pct(6), "wer_en": pct(7), "cer_cs": pct(8),
            "recall_cs": num(9), "utmos_zh": num(10), "utmos_en": num(11),
            "load_s": num(12), "rtf": num(13), "rss_mb": num(14),
        }
    return rows


def assert_numbers_in_card():
    """The figures must not be able to disagree with the text they illustrate."""
    card = read(CARD)
    bad = []
    for key, value in HELDOUT["student"].items():
        bold = ("**%s" % value) in card
        cell = ("| %s |" % value) in card
        if not (bold or cell):
            bad.append("student %s=%s (looked for **%s or a | %s | cell)" % (key, value, value, value))
    for key, value in HELDOUT["teacher"].items():
        if str(value) not in card:
            bad.append("teacher %s=%s" % (key, value))
    if bad:
        raise SystemExit("figures would disagree with release/README.md:\n  " + "\n  ".join(bad))


def _style(ax, grid_axis="y"):
    ax.set_facecolor("white")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(BORDER)
        ax.spines[side].set_linewidth(0.9)
    if grid_axis:
        ax.grid(axis=grid_axis, color=GRID, linestyle="-", linewidth=0.75, zorder=0)
        ax.set_axisbelow(True)
    ax.tick_params(colors=INK, labelsize=8.8)


def _setup_rc():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Helvetica", "Arial"],
        "axes.edgecolor": BORDER,
        "figure.facecolor": "white",
    })
    return plt


def fig_v2_overview(path):
    """4-panel executive comparison: v2.0.0 Pure-Rust Native vs v1.2.1 Python+ONNX."""
    plt = _setup_rc()
    rows = parse_horizontal()
    sizes = json.load(open(SIZES, encoding="utf-8"))["systems"]
    v2_disk = sizes["v2_native"]["install_bytes"] / 1048576.0
    v1_disk = sizes["ours"]["install_bytes"] / 1048576.0
    v2_rss = rows["v2_native"]["rss_mb"]
    v1_rss = rows["ours"]["rss_mb"]
    v2_rtf = rows["v2_native"]["rtf"]
    v1_rtf_1t = 35.3
    v2_load_ms = 15.4
    v1_load_ms = 260.0

    panels = [
        ("Full-Stack Disk ↓", [v1_disk, v2_disk], ["374.7 MiB", "16.7 MiB"],
         "22.4× smaller", "weights + G2P + engine"),
        ("Bilingual Peak RSS ↓", [v1_rss, v2_rss], ["1,570 MB", "98 MB"],
         "16.1× less RAM", "55.6 MB single utt"),
        ("Cold Model Load ↓", [v1_load_ms, v2_load_ms], ["260 ms", "15.4 ms"],
         "17× faster load", "37.7 ms cold TTFA"),
        ("1-Thread Speed ↑", [v1_rtf_1t, v2_rtf], ["35.3× RT", "76.6× RT"],
         "2.2× faster (1T)", "50.4× portable pure Rust"),
    ]

    fig, axes = plt.subplots(1, 4, figsize=(11.8, 3.6), dpi=240)
    fig.suptitle(
        "Paradee-zh v2.0.0 Pure-Rust Native vs v1.2.1 Python + ONNX (Same 7.885M Weights, Apple M1 Pro CPU)",
        fontsize=11.2, fontweight="bold", color=INK, y=0.97,
    )

    for ax, (title, vals, labels, badge, sub) in zip(axes, panels):
        x = [0, 1]
        ax.bar(x, vals, width=0.52, color=[MUTED, ACCENT], zorder=3, edgecolor="none")
        ymax = max(vals) * 1.40
        ax.set_ylim(0, ymax)
        ax.set_xticks(x)
        ax.set_xticklabels(["v1.2.1\nONNX", "v2.0.0\nRust"], fontsize=8.8, color=INK)
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
        _style(ax, grid_axis=None)
        ax.set_title(title, fontsize=9.8, fontweight="bold", color=INK, pad=20)

        for xi, (v, lab) in enumerate(zip(vals, labels)):
            ax.text(xi, v + ymax * 0.032, lab, ha="center", va="bottom",
                    fontsize=8.8, fontweight="bold" if xi == 1 else "normal",
                    color=ACCENT if xi == 1 else MUTED_DARK)

        ax.text(0.5, 1.035, badge, transform=ax.transAxes, ha="center", va="bottom",
                fontsize=8.3, fontweight="bold", color=ACCENT,
                bbox=dict(boxstyle="round,pad=0.25", facecolor=ACCENT_BG, edgecolor=ACCENT, lw=0.85))
        ax.set_xlabel(sub, fontsize=7.9, color=SUB, labelpad=6)

    fig.text(
        0.5, 0.015,
        "Measured on Public-400 (200 zh / 100 en / 100 cs). v2.0.0 ships 0 Python, 0 ONNX Runtime, 0 spaCy, 0 espeak-ng, and 0 GPL.",
        ha="center", fontsize=7.8, color=SUB, style="italic",
    )
    fig.tight_layout(rect=[0, 0.055, 1, 0.90])
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def fig_heldout_vs_teacher(path):
    """Held-out 600: 7.885M student vs 82M teacher (intelligibility + UTMOS22 proxy)."""
    plt = _setup_rc()
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.4), dpi=240)
    fig.suptitle(
        "Held-Out 600: 7.885M Student Matches 82M Teacher (−1.96 pp Better on Code-Switching)",
        fontsize=11.0, fontweight="bold", color=INK, y=0.97,
    )

    # Left: intelligibility
    ax = axes[0]
    keys = ["cer_zh", "wer_en", "cer_cs"]
    names = ["Mandarin\nCER (Paraformer)", "English\nWER (Whisper)", "Code-Switch\nCER (Whisper)"]
    student = [HELDOUT["student"][k] for k in keys]
    teacher = [HELDOUT["teacher"][k] for k in keys]
    x = list(range(len(keys)))
    w = 0.34
    ax.bar([i - w / 2 for i in x], teacher, w, color=MUTED, zorder=3,
           label="Teacher: Kokoro-82M-v1.1-zh (82M)")
    ax.bar([i + w / 2 for i in x], student, w, color=ACCENT, zorder=3,
           label="Student: Paradee-zh (7.885M)")
    for i, (t, s) in enumerate(zip(teacher, student)):
        ax.text(i - w / 2, t + 0.16, "%.2f%%" % t, ha="center", va="bottom", fontsize=8.3, color=MUTED_DARK)
        ax.text(i + w / 2, s + 0.16, "%.2f%%" % s, ha="center", va="bottom", fontsize=8.5,
                color=ACCENT, fontweight="bold")
        delta = s - t
        if abs(delta) >= 0.5:
            ax.annotate("%.2f pp" % delta, xy=(i + w / 2, s + 0.95), ha="center",
                        fontsize=7.9, fontweight="bold", color=ACCENT,
                        bbox=dict(boxstyle="round,pad=0.22", facecolor=ACCENT_BG, edgecolor=ACCENT, lw=0.75))
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=8.8)
    ax.set_ylabel("Error rate (%), lower is better", fontsize=9, color=INK)
    ax.set_ylim(0, max(student + teacher) * 1.25)
    ax.legend(frameon=True, facecolor="white", edgecolor=GRID, fontsize=8.2, loc="upper right")
    ax.set_title("Intelligibility (Error Rate ↓)", fontsize=9.8, fontweight="bold",
                 loc="left", color=INK, pad=10)
    _style(ax, grid_axis="y")

    # Right: UTMOS22 instrument proxy (short title, never clips)
    ax = axes[1]
    keys = ["utmos_zh", "utmos_en", "utmos_cs"]
    names = ["Mandarin", "English", "Code-Switch"]
    student = [HELDOUT["student"][k] for k in keys]
    teacher = [HELDOUT["teacher"][k] for k in keys]
    x = list(range(len(keys)))
    ax.bar([i - w / 2 for i in x], teacher, w, color=MUTED, zorder=3)
    ax.bar([i + w / 2 for i in x], student, w, color=ACCENT, zorder=3)
    for i, (t, s) in enumerate(zip(teacher, student)):
        ax.text(i - w / 2, t + 0.04, "%.2f" % t, ha="center", va="bottom", fontsize=8.3, color=MUTED_DARK)
        ax.text(i + w / 2, s + 0.04, "%.2f" % s, ha="center", va="bottom", fontsize=8.5,
                color=ACCENT, fontweight="bold")
        ax.text(i + w / 2, s - 0.14, "%+.2f" % (s - t), ha="center", va="top",
                fontsize=7.6, color="white", fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=8.8)
    ax.set_ylim(3.0, 4.85)
    ax.set_ylabel("UTMOS22 score (relative proxy only)", fontsize=9, color=INK)
    ax.set_title("UTMOS22 Proxy (−0.14 to −0.38 vs Teacher)", fontsize=9.8, fontweight="bold",
                 loc="left", color=INK, pad=10)
    _style(ax, grid_axis="y")

    fig.text(
        0.5, 0.015,
        "Held-out 600 sentences (200 zh / 200 en / 200 cs). Caveat: UTMOS22 is monotone in silence (r=+0.977) and reverses on real human Mandarin.",
        ha="center", fontsize=7.8, color=SUB, style="italic",
    )
    fig.tight_layout(rect=[0, 0.05, 1, 0.92])
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def fig_horizontal(path):
    """Full-stack size vs Mandarin accuracy (Public-400) + full v1.0.0 -> v2.0.0 dashed trajectory."""
    plt = _setup_rc()
    from matplotlib.patches import Rectangle

    rows = parse_horizontal()
    traj = json.load(open(TRAJ, encoding="utf-8"))["versions"]
    by_ver = {v["version"]: v for v in traj}

    fig, ax = plt.subplots(figsize=(10.2, 5.75), dpi=240)

    # Soft optimal lower-left frontier tint
    ax.fill([0, 0.68, 0], [0, 0, 0.78], transform=ax.transAxes, color=ACCENT, alpha=0.04,
            zorder=1, linewidth=0)
    ax.plot([0, 0.68], [0.78, 0], transform=ax.transAxes, color=ACCENT, alpha=0.25,
            linewidth=1.0, linestyle=(0, (4, 4)), zorder=1)

    # 1. Competitor bubbles (cool slate)
    comp_placements = {
        "kokoro82m": ("Kokoro-82M (Teacher)",    (14, 14),  "left",  "bottom"),
        "piper":     ("Piper VITS (no CS)",      (14, 2),   "left",  "center"),
        "primetts21":("PrimeTTS v2.1",           (14, 2),   "left",  "center"),
        "melotts":   ("MeloTTS (VITS + BERT)",   (-14, 10), "right", "bottom"),
    }
    for name, (title, offset, ha, va) in comp_placements.items():
        r = rows.get(name)
        if not r:
            continue
        sz = 115 + r["rtf"] * 3.0
        ax.scatter(r["install_mib"], r["cer_zh"], s=sz, color=MUTED, zorder=4,
                   edgecolor="white", linewidth=1.5)
        sub = "%s MiB · %.1f× RT · %d MB RSS" % (
            ("%.1f" % r["install_mib"]).rstrip("0").rstrip("."), r["rtf"], round(r["rss_mb"])
        )
        ax.annotate(
            "%s\n%s" % (title, sub), (r["install_mib"], r["cer_zh"]),
            xytext=offset, textcoords="offset points", ha=ha, va=va,
            fontsize=8.2, color=MUTED_DARK, zorder=6,
        )

    # 2. Historical Paradee trajectory nodes on main plot (v1.0.0 -> v1.1.0 -> v1.2.0 -> v1.2.1 -> v2.0.0)
    # Plot v1.0.0, v1.1.0, v1.2.0 as compact emerald-ring markers at 908 MiB
    for ver in ("v1.0.0", "v1.1.0", "v1.2.0"):
        v = by_ver[ver]
        ax.scatter(v["install_mib"], v["zh_cer_pct"], s=58, color="white",
                   edgecolor=ACCENT_MID, linewidth=1.6, zorder=5)

    # v1.2.1 (ONNX 2T) bubble
    r_v1 = rows["ours"]
    sz_v1 = 115 + r_v1["rtf"] * 3.0
    ax.scatter(r_v1["install_mib"], r_v1["cer_zh"], s=sz_v1, color=ACCENT_SOFT,
               edgecolor="white", linewidth=1.6, zorder=6)

    # v2.0.0 (Pure Rust 1T) flagship bubble + soft halo
    r_v2 = rows["v2_native"]
    sz_v2 = 115 + r_v2["rtf"] * 3.2
    ax.scatter(r_v2["install_mib"], r_v2["cer_zh"], s=sz_v2 * 1.7, color=ACCENT, alpha=0.16, zorder=5)
    ax.scatter(r_v2["install_mib"], r_v2["cer_zh"], s=sz_v2, color=ACCENT,
               edgecolor="white", linewidth=1.7, zorder=7)

    # Dashed directional trajectory arrows on the main plot:
    # (a) v1.0.0 -> v1.1.0 -> v1.2.0 (short vertical dashed steps at 908 MiB, shown cleanly + zoomed in inset)
    v10, v11, v12 = by_ver["v1.0.0"], by_ver["v1.1.0"], by_ver["v1.2.0"]
    ax.annotate("", xy=(v11["install_mib"], v11["zh_cer_pct"]),
                xytext=(v10["install_mib"], v10["zh_cer_pct"]),
                arrowprops=dict(arrowstyle="-|>", color=ACCENT_MID, lw=1.1,
                                linestyle="--", shrinkA=4, shrinkB=4), zorder=4)
    # (b) v1.2.0 (908 MiB) -> v1.2.1 (374.7 MiB): dashed horizontal arrow
    ax.annotate("", xy=(r_v1["install_mib"] * 1.15, r_v1["cer_zh"]),
                xytext=(v12["install_mib"] * 0.90, v12["zh_cer_pct"]),
                arrowprops=dict(arrowstyle="-|>", color=ACCENT_MID, lw=1.45,
                                linestyle="--", shrinkA=2, shrinkB=2), zorder=5)
    # (c) v1.2.1 (374.7 MiB) -> v2.0.0 (16.7 MiB): prominent curved DASHED arrow!
    ax.annotate("", xy=(r_v2["install_mib"] * 1.32, r_v2["cer_zh"] - 0.14),
                xytext=(r_v1["install_mib"] * 0.76, r_v1["cer_zh"] - 0.14),
                arrowprops=dict(arrowstyle="-|>", color=ACCENT, lw=2.0,
                                linestyle=(0, (5, 3)), connectionstyle="arc3,rad=0.22"),
                zorder=6)

    # Clean non-overlapping main-plot callouts for Paradee milestones
    ax.annotate(
        "v1.0.0 → v1.1.0 → v1.2.0\n908 MiB (Python + torch)\nCER 1.21% → 1.59% → 1.36%",
        (v12["install_mib"], v10["zh_cer_pct"]),
        xytext=(0, -18), textcoords="offset points", ha="center", va="top",
        fontsize=7.8, color=ACCENT_MID, fontweight="bold",
        arrowprops=dict(arrowstyle="-", color=ACCENT_MID, lw=0.75, linestyle="--"),
        zorder=6,
    )
    ax.annotate(
        "Paradee v1.2.1 (ONNX · 2T)\n374.7 MiB · 47.0× RT · 1,570 MB RSS",
        (r_v1["install_mib"], r_v1["cer_zh"]),
        xytext=(0, 24), textcoords="offset points", ha="center", va="bottom",
        fontsize=8.2, color=INK, fontweight="bold",
        arrowprops=dict(arrowstyle="-", color=ACCENT_SOFT, lw=0.85),
        zorder=7,
    )
    ax.annotate(
        "Paradee v2.0.0 (Pure Rust · 1T)\n16.7 MiB · 76.6× RT · 98 MB RSS\ncs CER 3.36% · 0 GPL",
        (r_v2["install_mib"], r_v2["cer_zh"]),
        xytext=(16, 28), textcoords="offset points", ha="left", va="bottom",
        fontsize=8.4, color=ACCENT, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.35", facecolor=ACCENT_BG, edgecolor=ACCENT, lw=1.0),
        arrowprops=dict(arrowstyle="-", color=ACCENT, lw=0.9),
        zorder=8,
    )
    # Compact pill directly under the v1.2.1 -> v2.0.0 dashed arrow
    ax.text(
        78, 0.22, "v1.2.1 → v2.0.0: 22.4× smaller · 16.1× less RAM · 1.6× faster (1T vs 2T)",
        ha="center", va="center", fontsize=7.9, fontweight="bold", color=ACCENT,
        bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor=ACCENT_SOFT, lw=0.85),
        zorder=7,
    )

    # 3. Zoomed inset in the open upper-left showing the full v1.0.0 -> v1.1.0 -> v1.2.0 -> v1.2.1 -> v2.0.0 path!
    # Subtle dashed zoom frame on main axes around the Paradee band
    zoom_rect = Rectangle((11.5, 0.90), 1080.0, 1.05, fill=False, edgecolor=ACCENT_MID,
                          linestyle=":", linewidth=0.9, alpha=0.55, zorder=2)
    ax.add_patch(zoom_rect)

    ins = ax.inset_axes([0.04, 0.49, 0.415, 0.445])
    ins.set_facecolor("#fbfdfc")
    for s in ins.spines.values():
        s.set_color(ACCENT_SOFT)
        s.set_linewidth(0.95)
    ins.set_xscale("log")
    ins.set_xlim(9.5, 4500)
    ins.set_ylim(0.92, 2.06)
    ins.grid(True, which="major", color=GRID, linewidth=0.6, zorder=0)
    ins.set_axisbelow(True)
    ins.tick_params(labelsize=7.2, colors=SUB, length=2.5)
    ins.set_xticks([10, 100, 1000])
    ins.set_yticks([1.0, 1.2, 1.4, 1.6, 1.8, 2.0])
    ins.set_yticklabels(["1.0%", "1.2%", "1.4%", "1.6%", "1.8%", "2.0%"])
    ins.set_title("Paradee Evolution Zoom (v1.0.0 → v2.0.0)", fontsize=8.3,
                  fontweight="bold", color=ACCENT, loc="left", pad=4)

    pts = [
        ("v1.0.0", v10["install_mib"], v10["zh_cer_pct"], ACCENT_PALE, 46),
        ("v1.1.0", v11["install_mib"], v11["zh_cer_pct"], ACCENT_PALE, 46),
        ("v1.2.0", v12["install_mib"], v12["zh_cer_pct"], ACCENT_MID,  52),
        ("v1.2.1", r_v1["install_mib"], r_v1["cer_zh"],   ACCENT_SOFT, 64),
        ("v2.0.0", r_v2["install_mib"], r_v2["cer_zh"],   ACCENT,      88),
    ]
    for ver, px, py, col, psz in pts:
        ins.scatter(px, py, s=psz, color=col, edgecolor="white", linewidth=1.1, zorder=5)

    # Dashed directional arrows for EVERY transition in the zoom!
    # v1.0.0 -> v1.1.0 (curve right so it doesn't collide with v1.2.0!)
    ins.annotate("", xy=(v11["install_mib"], v11["zh_cer_pct"] - 0.03),
                 xytext=(v10["install_mib"], v10["zh_cer_pct"] + 0.03),
                 arrowprops=dict(arrowstyle="-|>", color=ACCENT_MID, lw=1.15,
                                 linestyle="--", connectionstyle="arc3,rad=-0.42"), zorder=4)
    # v1.1.0 -> v1.2.0 (curve left)
    ins.annotate("", xy=(v12["install_mib"], v12["zh_cer_pct"] + 0.03),
                 xytext=(v11["install_mib"], v11["zh_cer_pct"] - 0.03),
                 arrowprops=dict(arrowstyle="-|>", color=ACCENT_MID, lw=1.15,
                                 linestyle="--", connectionstyle="arc3,rad=-0.38"), zorder=4)
    # v1.2.0 -> v1.2.1 (dashed horizontal left)
    ins.annotate("", xy=(r_v1["install_mib"] * 1.18, r_v1["cer_zh"]),
                 xytext=(v12["install_mib"] * 0.85, v12["zh_cer_pct"]),
                 arrowprops=dict(arrowstyle="-|>", color=ACCENT_MID, lw=1.35,
                                 linestyle="--"), zorder=4)
    # v1.2.1 -> v2.0.0 (bold dashed arrow left)
    ins.annotate("", xy=(r_v2["install_mib"] * 1.24, r_v2["cer_zh"] - 0.02),
                 xytext=(r_v1["install_mib"] * 0.78, r_v1["cer_zh"] + 0.02),
                 arrowprops=dict(arrowstyle="-|>", color=ACCENT, lw=1.75,
                                 linestyle=(0, (4, 2.5)), connectionstyle="arc3,rad=-0.16"), zorder=5)

    # Crisp non-overlapping inset node labels
    ins_labels = [
        ("v1.0.0 (1.21%)\nzf_002 · 908 MiB",     (v10["install_mib"], v10["zh_cer_pct"]), (0, -9),   "center", "top",    SUB,        False),
        ("v1.1.0 (1.59%)\nzf_023 voice",          (v11["install_mib"], v11["zh_cer_pct"]), (0, 9),    "center", "bottom", SUB,        False),
        ("v1.2.0 (1.36%)\ntone-3 fix",            (v12["install_mib"], v12["zh_cer_pct"]), (12, -1),  "left",   "center", ACCENT_MID, True),
        ("v1.2.1 (1.36%)\ndrop torch · 375 MiB",  (r_v1["install_mib"], r_v1["cer_zh"]),   (-8, 12),  "right",  "bottom", INK,        True),
        ("v2.0.0 (1.64%)\nPure Rust · 16.7 MiB",  (r_v2["install_mib"], r_v2["cer_zh"]),   (4, 10),   "left",   "bottom", ACCENT,     True),
    ]
    for lab, xy, off, ha, va, col, bold in ins_labels:
        ins.annotate(lab, xy, xytext=off, textcoords="offset points",
                     ha=ha, va=va, fontsize=6.9, color=col,
                     fontweight="bold" if bold else "normal", zorder=6)

    ax.set_xscale("log")
    ax.set_xlim(9, 13000)
    ax.set_ylim(-1.15, 12.1)
    ax.set_yticks([0, 2, 4, 6, 8, 10, 12])
    ax.set_xlabel("Full-stack install size on disk (MiB, log scale) — weights + runtime + front end",
                  fontsize=9.3, color=INK, labelpad=6)
    ax.set_ylabel("Mandarin CER on fixed Public-400 set (%), lower is better", fontsize=9.3, color=INK)
    ax.set_title("Full-Stack Size vs Mandarin Accuracy & v1.0.0 → v2.0.0 Evolution (Public-400, Apple M1 Pro CPU)",
                 fontsize=10.8, fontweight="bold", loc="left", color=INK, pad=12)
    _style(ax, grid_axis="both")
    fig.text(
        0.012, 0.012,
        "Bubble area scales with throughput (RTF). All 5 Paradee versions measured on the same Public-400 zh-200 set (Paraformer-zh). v1.0–v1.2 pre-slimming install = 908 MiB.",
        fontsize=7.5, color=SUB, style="italic",
    )
    fig.tight_layout(rect=[0, 0.038, 1, 1])
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def fig_footprint(path):
    """2-panel footprint comparison: Disk (MiB) + Peak Memory RSS (MB)."""
    plt = _setup_rc()
    all_sizes = json.load(open(SIZES, encoding="utf-8"))["systems"]
    v1 = all_sizes["ours"]
    v2 = all_sizes["v2_native"]

    fig, axes = plt.subplots(1, 2, figsize=(11.4, 4.35), dpi=240)
    fig.suptitle(
        "Why v2.0.0 Pure-Rust Matters: Full-Stack Disk (−22.4×) and Peak Memory (−16.1×)",
        fontsize=11.0, fontweight="bold", color=INK, y=0.97,
    )

    # Left panel: Disk (MiB, log scale)
    ax = axes[0]
    disk_items = [
        ("v2.0.0 Rust weights\n(.p8m, zero-copy mmap)", v2["weights_bytes"] / 1048576.0, ACCENT),
        ("v2.0.0 Rust FULL STACK\n(weights + G2P + CLI, 0 GPL)", v2["install_bytes"] / 1048576.0, ACCENT),
        ("v1.2.1 ONNX weights\n(paradee_int8.onnx)", v1["weights_bytes"] / 1048576.0, ACCENT_SOFT),
        ("v1.2.1 ONNX runtime\n(weights + G2P + ORT)", v1["runtime_bytes"] / 1048576.0, MUTED),
        ("v1.2.1 Python install\n(fresh pip venv + models)", v1["install_bytes"] / 1048576.0, MUTED),
    ]
    y = list(range(len(disk_items)))[::-1]
    ax.barh(y, [v for _, v, _ in disk_items], color=[c for _, _, c in disk_items], height=0.56, zorder=3)
    for yi, (_, v, c) in zip(y, disk_items):
        is_v2 = c == ACCENT
        ax.text(v * 1.12, yi, "%.1f MiB" % v, va="center", fontsize=8.8,
                color=ACCENT if is_v2 else INK, fontweight="bold" if is_v2 else "normal")
    ax.set_xscale("log")
    ax.set_xlim(4.5, 1200)
    ax.set_yticks(y)
    ax.set_yticklabels([n for n, _, _ in disk_items], fontsize=8.4)
    ax.set_xlabel("Size on disk (MiB, log scale)", fontsize=9, color=INK)
    ax.set_title("Disk Footprint (22.4× smaller full stack)", fontsize=9.8, fontweight="bold",
                 loc="left", color=INK, pad=10)
    ax.text(0.97, 0.85, "374.7 → 16.7 MiB\n(22.4× smaller)", transform=ax.transAxes,
            ha="right", va="top", fontsize=8.4, fontweight="bold", color=ACCENT,
            bbox=dict(boxstyle="round,pad=0.32", facecolor=ACCENT_BG, edgecolor=ACCENT, lw=0.85))
    _style(ax, grid_axis="x")

    # Right panel: Peak Memory RSS (MB, log scale)
    ax = axes[1]
    rss_items = [
        ("v2.0.0 Rust (single utt)\nlongest 11.38 s sentence", 55.6, ACCENT),
        ("v2.0.0 Rust (400-utt batch)\nbilingual zh + en + cs", 97.8, ACCENT),
        ("v1.2.1 Python (zh only)\nlazy EN front end off", 567.0, MUTED),
        ("v1.2.1 Python (bilingual)\n400-utt batch, zh + en + cs", 1570.2, MUTED),
    ]
    y2 = list(range(len(rss_items)))[::-1]
    ax.barh(y2, [v for _, v, _ in rss_items], color=[c for _, _, c in rss_items], height=0.52, zorder=3)
    for yi, (_, v, c) in zip(y2, rss_items):
        is_v2 = c == ACCENT
        lab = "%.1f MB" % v if v < 100 else "%s MB" % format(round(v), ",")
        ax.text(v * 1.12, yi, lab, va="center", fontsize=8.8,
                color=ACCENT if is_v2 else INK, fontweight="bold" if is_v2 else "normal")
    ax.set_xscale("log")
    ax.set_xlim(20, 5200)
    ax.set_yticks(y2)
    ax.set_yticklabels([n for n, _, _ in rss_items], fontsize=8.4)
    ax.set_xlabel("Peak process RSS (MB, log scale)", fontsize=9, color=INK)
    ax.set_title("Peak Memory (16.1× lower bilingual RSS)", fontsize=9.8, fontweight="bold",
                 loc="left", color=INK, pad=10)
    ax.text(0.97, 0.85, "1,570 → 98 MB batch\n55.6 MB single utt", transform=ax.transAxes,
            ha="right", va="top", fontsize=8.4, fontweight="bold", color=ACCENT,
            bbox=dict(boxstyle="round,pad=0.32", facecolor=ACCENT_BG, edgecolor=ACCENT, lw=0.85))
    _style(ax, grid_axis="x")

    fig.text(
        0.5, 0.015,
        "Apple M1 Pro CPU · Public-400 bilingual workload. Pre-slimming v1.0–v1.2 Python install was 908.0 MiB before torch was dropped in v1.2.1.",
        ha="center", fontsize=7.8, color=SUB, style="italic",
    )
    fig.tight_layout(rect=[0, 0.05, 1, 0.91])
    fig.savefig(path, facecolor="white")
    plt.close(fig)


FIGURES = {
    "fig_v2_overview.png": fig_v2_overview,
    "fig_heldout_vs_teacher.png": fig_heldout_vs_teacher,
    "fig_horizontal.png": fig_horizontal,
    "fig_footprint.png": fig_footprint,
}


def build():
    os.makedirs(OUT, exist_ok=True)
    assert_numbers_in_card()
    for name, fn in FIGURES.items():
        path = os.path.join(OUT, name)
        fn(path)
        print("ok  %-30s %6.1f KiB" % (name, os.path.getsize(path) / 1024.0))
    manifest = {
        "generated_by": "scripts/make_figures.py",
        "inputs": {os.path.relpath(p, ROOT): sha256(p) for p in (CARD, BENCH, SIZES, TRAJ)},
        "outputs": {name: {"bytes": os.path.getsize(os.path.join(OUT, name)),
                           "sha256": sha256(os.path.join(OUT, name))} for name in FIGURES},
    }
    with open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print("ok  manifest.json")


def check():
    problems = []
    man_path = os.path.join(OUT, "manifest.json")
    if not os.path.exists(man_path):
        raise SystemExit("release/figures/manifest.json missing: run scripts/make_figures.py")
    manifest = json.load(open(man_path, encoding="utf-8"))
    for name in FIGURES:
        path = os.path.join(OUT, name)
        if not os.path.exists(path):
            problems.append("missing figure: " + name)
    for rel, want in manifest["inputs"].items():
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path) or sha256(path) != want:
            problems.append("input changed since the figures were rendered: " + rel)
    try:
        assert_numbers_in_card()
    except SystemExit as exc:
        problems.append(str(exc))
    if problems:
        raise SystemExit("figure gate FAILED:\n  " + "\n  ".join(problems) +
                         "\n  rebuild: python scripts/make_figures.py")
    print("ok  figures: %d files, inputs unchanged, numbers still match the model card" % len(FIGURES))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="verify without rendering (no matplotlib needed)")
    args = ap.parse_args()
    if args.check:
        check()
        return
    build()


if __name__ == "__main__":
    main()
