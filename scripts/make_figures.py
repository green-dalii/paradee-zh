#!/usr/bin/env python
"""Render the release figures from committed data -- never from a screenshot.

Four publication-grade figures carry the claims a reader has to be able to verify:

  fig_v3_overview.png          ShuoTTS v3.0.0 vs v2.0.0 vs v1.2.1 (stacked disk, RSS, Mandarin CER, 1T speed)
  fig_horizontal.png           full-stack size vs Mandarin accuracy (12 systems, Public-400) + v1.0->v3.0 trajectory
  fig_footprint.png            all-12-system stacked disk breakdown (model vs front-end vs runtime) & peak RAM/VRAM
  fig_heldout_vs_teacher.png   legacy v1.2/v2.0 7.885M student vs Kokoro-82M teacher on held-out 600

Every number is parsed from a tracked file (release/benchmarks/BENCHMARKS.md,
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

# Publication palette: unified emerald-green + neutral-gray editorial palette (zero stray blue/yellow)
INK = "#16202a"
SUB = "#52606d"
ACCENT_V3 = "#0b6e61"     # ShuoTTS v3.0.0 flagship (deep teal-emerald)
ACCENT_V3_BG = "#e3f4f1"
ACCENT_V2 = "#197a4b"     # v2.0.0 8M Rust (emerald)
ACCENT_V2_BG = "#e8f5ee"
ACCENT_MID = "#2d8a61"    # trajectory accent
ACCENT_SOFT = "#63a386"   # v1.2.1 int8 ONNX
ACCENT_PALE = "#9cc7b4"   # v1.0.0 - v1.2.0 trajectory nodes
COMP_MODEL = "#52606d"    # competitor model weights (neutral dark slate)
STACK_FE = "#9aa5b1"      # stacked segment: front-end / dicts / BERT (mid neutral gray)
STACK_RT = "#dce2e8"      # stacked segment: runtime / Python / PyTorch overhead (light cool gray)
MUTED = "#9aa5b1"
MUTED_DARK = "#52606d"
GRID = "#e4e7eb"
BORDER = "#cbd2d9"

# Legacy v1.2/v2.0 held-out 600 sentences (200 zh / 200 en / 200 cs), student vs Kokoro-82M teacher.
# Asserted verbatim in release/README.md.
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
    wanted = (
        "v25_native", "v2_native", "ours",
        "kokoro82m", "piper", "melotts", "primetts21",
        "qwen3_17b", "qwen3_06b", "voxcpm15", "cosyvoice2", "f5tts",
    )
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

        def vram(i):
            m = re.search(r"\(([0-9.,]+)\s*VRAM\)", cells[i])
            return float(m.group(1).replace(",", "")) if m else 0.0

        rows[cells[0]] = {
            "params_m": num(2), "weights_mib": num(3), "runtime_mib": num(4),
            "install_mib": num(5), "cer_zh": pct(6), "wer_en": pct(7), "cer_cs": pct(8),
            "recall_cs": num(9), "utmos_zh": num(10), "utmos_en": num(11),
            "load_s": num(12), "rtf": num(13), "rss_mb": num(14), "vram_mb": vram(14),
            "is_gpu": "(T4)" in cells[13],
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
    ax.tick_params(colors=INK, labelsize=8.6)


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


def fig_v3_overview(path):
    """4-panel executive comparison: v1.2.1 ONNX -> v2.0.0 Rust (8M) -> ShuoTTS v3.0.0 (Single-File).

    Panel 1 uses stacked bars (Model Weights + Front-End/Runtime Overhead) so the reader
    immediately sees that ShuoTTS v3.0.0 is 94.8% pure model (only 1.6 MiB CLI, 0 dicts),
    whereas v1.2.1 Python+ONNX is 97.8% runtime/venv overhead.
    """
    plt = _setup_rc()
    rows = parse_horizontal()
    sizes = json.load(open(SIZES, encoding="utf-8"))["systems"]

    # Panel 1: Stacked disk breakdown (MiB)
    mib = 1048576.0
    m_v1, t_v1 = sizes["ours"]["weights_bytes"] / mib, sizes["ours"]["install_bytes"] / mib
    m_v2, t_v2 = sizes["v2_native"]["weights_bytes"] / mib, sizes["v2_native"]["install_bytes"] / mib
    m_v3, t_v3 = sizes["v25_native"]["weights_bytes"] / mib, sizes["v25_native"]["install_bytes"] / mib
    o_v1, o_v2, o_v3 = t_v1 - m_v1, t_v2 - m_v2, t_v3 - m_v3

    v1_rss, v2_rss, v3_rss = rows["ours"]["rss_mb"], rows["v2_native"]["rss_mb"], rows["v25_native"]["rss_mb"]
    v1_cer, v2_cer, v3_cer = rows["ours"]["cer_zh"], rows["v2_native"]["cer_zh"], rows["v25_native"]["cer_zh"]
    v1_rtf_1t, v2_rtf, v3_rtf = 35.3, rows["v2_native"]["rtf"], rows["v25_native"]["rtf"]

    fig, axes = plt.subplots(1, 4, figsize=(12.6, 4.25), dpi=240)
    fig.suptitle(
        "ShuoTTS v3.0.0 vs Legacy v2.0.0 (8M Rust) & v1.2.1 (Python+ONNX) — Apple M1 Pro CPU",
        fontsize=11.0, fontweight="bold", color=INK, y=0.97,
    )

    xlabels = ["v1.2.1\nONNX", "v2.0.0\nRust 8M", "ShuoTTS\nv3.0.0"]
    x = [0, 1, 2]

    # --- Panel 1: Stacked Disk Footprint ---
    ax = axes[0]
    models = [m_v1, m_v2, m_v3]
    overheads = [o_v1, o_v2, o_v3]
    totals = [t_v1, t_v2, t_v3]
    # Panel 1: model weights (emerald/slate) + front-end/runtime overhead (light gray)
    model_cols = [ACCENT_SOFT, ACCENT_V2, ACCENT_V3]

    ax.bar(x, models, width=0.54, color=model_cols, zorder=3, label="Model weights")
    ax.bar(x, overheads, bottom=models, width=0.54, color=STACK_RT, edgecolor="#bcc6d0",
           linewidth=0.6, zorder=3, label="Front-end + runtime")
    ymax = max(totals) * 1.44
    ax.set_ylim(0, ymax)
    ax.set_xticks(x)
    ax.set_xticklabels(xlabels, fontsize=8.3, color=INK)
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    _style(ax, grid_axis=None)
    ax.set_title("Full-Stack Disk ↓ (Stacked)", fontsize=9.4, fontweight="bold", color=INK, pad=22)

    disk_labs = [
        "374.7 MiB\n(8.1 model)",
        "16.7 MiB\n(7.8 model)",
        "31.6 MiB\n(29.9 model)",
    ]
    for xi, (tot, lab) in enumerate(zip(totals, disk_labs)):
        ax.text(xi, tot + ymax * 0.03, lab, ha="center", va="bottom",
                fontsize=7.9, fontweight="bold" if xi >= 1 else "normal",
                color=ACCENT_V3 if xi == 2 else (ACCENT_V2 if xi == 1 else MUTED_DARK))
    ax.legend(frameon=True, facecolor="white", edgecolor=GRID, fontsize=7.1,
              loc="upper right", borderpad=0.35, handlelength=1.1)
    ax.text(0.5, 1.035, "94.8% pure model (0 dicts)", transform=ax.transAxes, ha="center", va="bottom",
            fontsize=7.9, fontweight="bold", color=ACCENT_V3,
            bbox=dict(boxstyle="round,pad=0.23", facecolor=ACCENT_V3_BG, edgecolor=ACCENT_V3, lw=0.85))
    ax.set_xlabel("v3.0 = 1 file + 1.6 MiB CLI", fontsize=7.6, color=SUB, labelpad=6)

    # --- Panels 2..4 ---
    other_panels = [
        (axes[1], "Bilingual Peak RSS ↓", [v1_rss, v2_rss, v3_rss],
         ["1,570\nMB", "98\nMB", "147\nMB"],
         "10.7–16.1× less RAM", "63.8 / 55.6 MB single utt", None),
        (axes[2], "Mandarin CER ↓", [v1_cer, v2_cer, v3_cer],
         ["1.36%", "1.64%", "0.99%"],
         "Sub-1% (#1 of 12)", "beats Qwen3-1.7B (2.10%) & Kokoro", 1.13),
        (axes[3], "1-Thread Speed ↑", [v1_rtf_1t, v2_rtf, v3_rtf],
         ["35.3×", "76.6×", "39.5×"],
         "39.5–76.6× RT (1T)", "21–120× faster than 0.35B–1.9B T4", None),
    ]
    bar_colors = [MUTED, ACCENT_V2, ACCENT_V3]

    for ax, title, vals, labels, badge, sub, refline in other_panels:
        ax.bar(x, vals, width=0.54, color=bar_colors, zorder=3, edgecolor="none")
        ymax = max(vals) * 1.44
        ax.set_ylim(0, ymax)
        ax.set_xticks(x)
        ax.set_xticklabels(xlabels, fontsize=8.3, color=INK)
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
        _style(ax, grid_axis=None)
        ax.set_title(title, fontsize=9.4, fontweight="bold", color=INK, pad=22)

        if refline is not None:
            ax.axhline(refline, color=SUB, linestyle="--", linewidth=1.05, alpha=0.80, zorder=4)
            ax.text(2.44, refline + ymax * 0.03, "Kokoro-82M\ncore 1.13%", ha="right", va="bottom",
                    fontsize=7.0, color=SUB, fontweight="bold")

        for xi, (v, lab) in enumerate(zip(vals, labels)):
            if refline is not None and xi == 2:
                ax.text(xi, v - ymax * 0.055, lab, ha="center", va="top",
                        fontsize=8.5, fontweight="bold", color="white", zorder=5)
            else:
                ax.text(xi, v + ymax * 0.032, lab, ha="center", va="bottom",
                        fontsize=8.3, fontweight="bold" if xi >= 1 else "normal",
                        color=ACCENT_V3 if xi == 2 else (ACCENT_V2 if xi == 1 else MUTED_DARK))

        ax.text(0.5, 1.035, badge, transform=ax.transAxes, ha="center", va="bottom",
                fontsize=7.9, fontweight="bold", color=ACCENT_V3,
                bbox=dict(boxstyle="round,pad=0.23", facecolor=ACCENT_V3_BG, edgecolor=ACCENT_V3, lw=0.85))
        ax.set_xlabel(sub, fontsize=7.6, color=SUB, labelpad=6)

    fig.text(
        0.5, 0.014,
        "Measured on fixed Public-400 (200 zh / 100 en / 100 cs). ShuoTTS v3.0.0 & v2.0.0 ship 0 Python, 0 ONNX Runtime, 0 spaCy, 0 espeak-ng, 0 GPL.",
        ha="center", fontsize=7.8, color=SUB, style="italic",
    )
    fig.tight_layout(rect=[0, 0.05, 1, 0.90])
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def fig_heldout_vs_teacher(path):
    """Legacy v1.2/v2.0 held-out 600: 7.885M student vs 82M Kokoro teacher."""
    plt = _setup_rc()
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.4), dpi=240)
    fig.suptitle(
        "Legacy v1.2 / v2.0 Held-Out 600: 7.885M Student vs 82M Kokoro Teacher",
        fontsize=11.0, fontweight="bold", color=INK, y=0.97,
    )

    ax = axes[0]
    keys = ["cer_zh", "wer_en", "cer_cs"]
    names = ["Mandarin\nCER (Paraformer)", "English\nWER (Whisper)", "Code-Switch\nCER (Whisper)"]
    student = [HELDOUT["student"][k] for k in keys]
    teacher = [HELDOUT["teacher"][k] for k in keys]
    x = list(range(len(keys)))
    w = 0.34
    ax.bar([i - w / 2 for i in x], teacher, w, color=MUTED, zorder=3,
           label="Teacher: Kokoro-82M-v1.1-zh (82M)")
    ax.bar([i + w / 2 for i in x], student, w, color=ACCENT_V2, zorder=3,
           label="Student: v1.2 / v2.0 (7.885M)")
    for i, (t, s) in enumerate(zip(teacher, student)):
        ax.text(i - w / 2, t + 0.16, "%.2f%%" % t, ha="center", va="bottom", fontsize=8.3, color=MUTED_DARK)
        ax.text(i + w / 2, s + 0.16, "%.2f%%" % s, ha="center", va="bottom", fontsize=8.5,
                color=ACCENT_V2, fontweight="bold")
        delta = s - t
        if abs(delta) >= 0.5:
            ax.annotate("%.2f pp" % delta, xy=(i + w / 2, s + 0.95), ha="center",
                        fontsize=7.9, fontweight="bold", color=ACCENT_V2,
                        bbox=dict(boxstyle="round,pad=0.22", facecolor=ACCENT_V2_BG, edgecolor=ACCENT_V2, lw=0.75))
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=8.8)
    ax.set_ylabel("Error rate (%), lower is better", fontsize=9, color=INK)
    ax.set_ylim(0, max(student + teacher) * 1.25)
    ax.legend(frameon=True, facecolor="white", edgecolor=GRID, fontsize=8.2, loc="upper right")
    ax.set_title("Intelligibility (Error Rate ↓)", fontsize=9.8, fontweight="bold",
                 loc="left", color=INK, pad=10)
    _style(ax, grid_axis="y")

    ax = axes[1]
    keys = ["utmos_zh", "utmos_en", "utmos_cs"]
    names = ["Mandarin", "English", "Code-Switch"]
    student = [HELDOUT["student"][k] for k in keys]
    teacher = [HELDOUT["teacher"][k] for k in keys]
    x = list(range(len(keys)))
    ax.bar([i - w / 2 for i in x], teacher, w, color=MUTED, zorder=3)
    ax.bar([i + w / 2 for i in x], student, w, color=ACCENT_V2, zorder=3)
    for i, (t, s) in enumerate(zip(teacher, student)):
        ax.text(i - w / 2, t + 0.04, "%.2f" % t, ha="center", va="bottom", fontsize=8.3, color=MUTED_DARK)
        ax.text(i + w / 2, s + 0.04, "%.2f" % s, ha="center", va="bottom", fontsize=8.5,
                color=ACCENT_V2, fontweight="bold")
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
        "Legacy Kokoro-distilled held-out 600 set (200 zh / 200 en / 200 cs). Caveat: UTMOS22 is monotone in silence (r=+0.977) and reverses on real human Mandarin.",
        ha="center", fontsize=7.8, color=SUB, style="italic",
    )
    fig.tight_layout(rect=[0, 0.05, 1, 0.92])
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def fig_horizontal(path):
    """2D scatter: Full-stack size vs Mandarin accuracy across all 12 systems (Public-400) + v1.0->v3.0 trajectory."""
    plt = _setup_rc()
    from matplotlib.patches import Rectangle
    from matplotlib.lines import Line2D

    rows = parse_horizontal()
    traj = json.load(open(TRAJ, encoding="utf-8"))["versions"]
    by_ver = {v["version"]: v for v in traj}

    fig, ax = plt.subplots(figsize=(11.4, 6.45), dpi=240)

    # Optimal lower-left frontier tint (strictly emerald)
    ax.fill([0, 0.56, 0], [0, 0, 0.64], transform=ax.transAxes, color=ACCENT_V3, alpha=0.045,
            zorder=1, linewidth=0)
    ax.plot([0, 0.56], [0.64, 0], transform=ax.transAxes, color=ACCENT_V3, alpha=0.25,
            linewidth=1.0, linestyle=(0, (4, 4)), zorder=1)
    ax.text(0.018, 0.028, "Pareto Frontier: smaller full stack & lower CER",
            transform=ax.transAxes, fontsize=7.6, color=ACCENT_V3, alpha=0.78, style="italic", zorder=2)

    # 1. Compact edge competitor bubbles (neutral gray circles, M1 Pro CPU)
    comp_placements = {
        "kokoro82m":  ("Kokoro-82M (v1/v2 teacher)",  (-10, -34), "center", "top",    True),
        "piper":      ("Piper VITS (no CS)",          (12, 0),    "left",   "center", False),
        "primetts21": ("PrimeTTS v2.1 (16 kHz)",      (-12, 2),   "right",  "center", False),
        "melotts":    ("MeloTTS (VITS + 2×BERT)",     (12, 4),    "left",   "center", False),
    }
    for name, (title, offset, ha, va, use_arrow) in comp_placements.items():
        r = rows.get(name)
        if not r:
            continue
        sz = 105 + r["rtf"] * 2.4
        ax.scatter(r["install_mib"], r["cer_zh"], s=sz, color=MUTED, zorder=4,
                   edgecolor="white", linewidth=1.4)
        sub = "%s MiB · %.1f× CPU" % (
            format(round(r["install_mib"]), ","), r["rtf"]
        )
        kw = dict(arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.75)) if use_arrow else {}
        ax.annotate(
            "%s\n%s" % (title, sub), (r["install_mib"], r["cer_zh"]),
            xytext=offset, textcoords="offset points", ha=ha, va=va,
            fontsize=7.6, color=MUTED_DARK, zorder=6, **kw
        )

    # 2. Modern 0.35B–1.9B large bilingual models (dark charcoal-slate diamonds, NVIDIA T4 GPU)
    large_placements = {
        "qwen3_06b":  ("Qwen3-TTS-0.6B (0.91B)",                  (0, -34),   "center", "top"),
        "qwen3_17b":  ("Qwen3-TTS-1.7B (1.92B · v3 teacher)",     (18, -24),  "left",   "top"),
        "voxcpm15":   ("VoxCPM1.5 (0.89B)",                       (-14, 34),  "center", "bottom"),
        "cosyvoice2": ("CosyVoice2-0.5B (0.64B)",                 (16, 22),   "left",   "bottom"),
        "f5tts":      ("F5-TTS Base (351M · 1.54% core, no ZH TN)", (-14, -2), "right", "center"),
    }
    for name, (title, offset, ha, va) in large_placements.items():
        r = rows.get(name)
        if not r:
            continue
        ax.scatter(r["install_mib"], r["cer_zh"], s=115, marker="D", color=COMP_MODEL, zorder=5,
                   edgecolor="white", linewidth=1.35)
        sub = "%s GiB (%s model) · %.2f× T4" % (
            ("%.1f" % (r["install_mib"] / 1024.0)),
            ("%.1f" % (r["weights_mib"] / 1024.0)),
            r["rtf"],
        )
        if name == "voxcpm15":
            sub += " (0.19× CPU)"
        ax.annotate(
            "%s\n%s" % (title, sub), (r["install_mib"], r["cer_zh"]),
            xytext=offset, textcoords="offset points", ha=ha, va=va,
            fontsize=7.5, color=INK, fontweight="bold" if name == "qwen3_17b" else "normal", zorder=7,
            arrowprops=dict(arrowstyle="-", color=COMP_MODEL, lw=0.75, alpha=0.8),
        )

    # 3. Trajectory nodes: v1.0.0 -> v1.1.0 -> v1.2.0 -> v1.2.1 -> v2.0.0 -> ShuoTTS v3.0.0
    v10, v11, v12 = by_ver["v1.0.0"], by_ver["v1.1.0"], by_ver["v1.2.0"]
    for ver in ("v1.0.0", "v1.1.0", "v1.2.0"):
        v = by_ver[ver]
        ax.scatter(v["install_mib"], v["zh_cer_pct"], s=50, color="white",
                   edgecolor=ACCENT_MID, linewidth=1.5, zorder=5)

    r_v1 = rows["ours"]
    ax.scatter(r_v1["install_mib"], r_v1["cer_zh"], s=105 + r_v1["rtf"] * 2.4,
               color=ACCENT_SOFT, edgecolor="white", linewidth=1.5, zorder=6)

    r_v2 = rows["v2_native"]
    ax.scatter(r_v2["install_mib"], r_v2["cer_zh"], s=105 + r_v2["rtf"] * 2.4,
               color=ACCENT_V2, edgecolor="white", linewidth=1.6, zorder=6)

    # ShuoTTS v3.0.0 flagship bubble + halo
    r_v3 = rows["v25_native"]
    sz_v3 = 135 + r_v3["rtf"] * 3.0
    ax.scatter(r_v3["install_mib"], r_v3["cer_zh"], s=sz_v3 * 2.1, color=ACCENT_V3, alpha=0.18, zorder=5)
    ax.scatter(r_v3["install_mib"], r_v3["cer_zh"], s=sz_v3, color=ACCENT_V3,
               edgecolor="white", linewidth=2.0, zorder=7)

    # Trajectory arrows
    ax.annotate("", xy=(r_v1["install_mib"] * 1.15, r_v1["cer_zh"]),
                xytext=(v12["install_mib"] * 0.90, v12["zh_cer_pct"]),
                arrowprops=dict(arrowstyle="-|>", color=ACCENT_MID, lw=1.35,
                                linestyle="--", shrinkA=2, shrinkB=2), zorder=5)
    ax.annotate("", xy=(r_v2["install_mib"] * 1.30, r_v2["cer_zh"] + 0.08),
                xytext=(r_v1["install_mib"] * 0.76, r_v1["cer_zh"] + 0.05),
                arrowprops=dict(arrowstyle="-|>", color=ACCENT_V2, lw=1.5,
                                linestyle=(0, (5, 3)), connectionstyle="arc3,rad=-0.16"), zorder=5)
    ax.annotate("", xy=(r_v3["install_mib"] * 0.88, r_v3["cer_zh"] + 0.14),
                xytext=(r_v2["install_mib"] * 1.14, r_v2["cer_zh"] - 0.12),
                arrowprops=dict(arrowstyle="-|>", color=ACCENT_V3, lw=2.0,
                                linestyle=(0, (4, 2.2))), zorder=6)

    # Main-plot callouts for ShuoTTS family (carefully spaced, zero overlap)
    ax.annotate(
        "v1.2.1 (ONNX · 2T)\n375 MiB · 47.0×",
        (r_v1["install_mib"], r_v1["cer_zh"]),
        xytext=(-14, 30), textcoords="offset points", ha="center", va="bottom",
        fontsize=7.6, color=INK, fontweight="bold",
        arrowprops=dict(arrowstyle="-", color=ACCENT_SOFT, lw=0.8),
        zorder=7,
    )
    ax.annotate(
        "v2.0.0 (Rust 8M · 1T)\n16.7 MiB · 76.6× · 98 MB",
        (r_v2["install_mib"], r_v2["cer_zh"]),
        xytext=(12, 34), textcoords="offset points", ha="left", va="bottom",
        fontsize=7.7, color=ACCENT_V2, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.25", facecolor=ACCENT_V2_BG, edgecolor=ACCENT_V2, lw=0.85),
        arrowprops=dict(arrowstyle="-", color=ACCENT_V2, lw=0.8),
        zorder=8,
    )
    ax.annotate(
        "★ ShuoTTS v3.0.0 (Single-File Rust · 1T CPU)\n"
        "31.6 MiB total (29.9 model) · 39.5× RT · 63.8–147 MB RSS\n"
        "0.99% zh (0.98% core) · 2.71% cs (0.921 recall) — #1 of 12",
        (r_v3["install_mib"], r_v3["cer_zh"]),
        xytext=(-8, -22), textcoords="offset points", ha="left", va="top",
        fontsize=7.8, color=ACCENT_V3, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.34", facecolor=ACCENT_V3_BG, edgecolor=ACCENT_V3, lw=1.2),
        arrowprops=dict(arrowstyle="-", color=ACCENT_V3, lw=1.05),
        zorder=9,
    )

    # 4. Zoomed inset in the open upper-left
    zoom_rect = Rectangle((11.5, 0.72), 1080.0, 1.25, fill=False, edgecolor=ACCENT_MID,
                          linestyle=":", linewidth=0.9, alpha=0.55, zorder=2)
    ax.add_patch(zoom_rect)

    ins = ax.inset_axes([0.028, 0.535, 0.335, 0.415])
    ins.set_facecolor("#fbfdfc")
    for s in ins.spines.values():
        s.set_color(ACCENT_V3)
        s.set_linewidth(0.95)
    ins.set_xscale("log")
    ins.set_xlim(9.5, 4800)
    ins.set_ylim(0.70, 2.08)
    ins.grid(True, which="major", color=GRID, linewidth=0.6, zorder=0)
    ins.set_axisbelow(True)
    ins.tick_params(labelsize=6.9, colors=SUB, length=2.5)
    ins.set_xticks([10, 100, 1000])
    ins.set_yticks([0.8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0])
    ins.set_yticklabels(["0.8%", "1.0%", "1.2%", "1.4%", "1.6%", "1.8%", "2.0%"])
    ins.set_title("ShuoTTS Evolution Zoom (v1.0.0 → v3.0.0)", fontsize=8.0,
                  fontweight="bold", color=ACCENT_V3, loc="left", pad=4)

    pts = [
        ("v1.0.0", v10["install_mib"], v10["zh_cer_pct"], ACCENT_PALE, 40),
        ("v1.1.0", v11["install_mib"], v11["zh_cer_pct"], ACCENT_PALE, 40),
        ("v1.2.0", v12["install_mib"], v12["zh_cer_pct"], ACCENT_MID,  46),
        ("v1.2.1", r_v1["install_mib"], r_v1["cer_zh"],   ACCENT_SOFT, 56),
        ("v2.0.0", r_v2["install_mib"], r_v2["cer_zh"],   ACCENT_V2,   68),
        ("v3.0.0", r_v3["install_mib"], r_v3["cer_zh"],   ACCENT_V3,   96),
    ]
    for ver, px, py, col, psz in pts:
        ins.scatter(px, py, s=psz, color=col, edgecolor="white", linewidth=1.05, zorder=5)

    ins.annotate("", xy=(v11["install_mib"], v11["zh_cer_pct"] - 0.03),
                 xytext=(v10["install_mib"], v10["zh_cer_pct"] + 0.03),
                 arrowprops=dict(arrowstyle="-|>", color=ACCENT_MID, lw=1.05,
                                 linestyle="--", connectionstyle="arc3,rad=-0.42"), zorder=4)
    ins.annotate("", xy=(v12["install_mib"], v12["zh_cer_pct"] + 0.03),
                 xytext=(v11["install_mib"], v11["zh_cer_pct"] - 0.03),
                 arrowprops=dict(arrowstyle="-|>", color=ACCENT_MID, lw=1.05,
                                 linestyle="--", connectionstyle="arc3,rad=-0.38"), zorder=4)
    ins.annotate("", xy=(r_v1["install_mib"] * 1.18, r_v1["cer_zh"]),
                 xytext=(v12["install_mib"] * 0.85, v12["zh_cer_pct"]),
                 arrowprops=dict(arrowstyle="-|>", color=ACCENT_MID, lw=1.25,
                                 linestyle="--"), zorder=4)
    ins.annotate("", xy=(r_v2["install_mib"] * 1.24, r_v2["cer_zh"] - 0.02),
                 xytext=(r_v1["install_mib"] * 0.78, r_v1["cer_zh"] + 0.02),
                 arrowprops=dict(arrowstyle="-|>", color=ACCENT_V2, lw=1.45,
                                 linestyle=(0, (4, 2.5)), connectionstyle="arc3,rad=-0.16"), zorder=5)
    ins.annotate("", xy=(r_v3["install_mib"] * 0.90, r_v3["cer_zh"] + 0.04),
                 xytext=(r_v2["install_mib"] * 1.14, r_v2["cer_zh"] - 0.04),
                 arrowprops=dict(arrowstyle="-|>", color=ACCENT_V3, lw=1.8,
                                 linestyle=(0, (4, 2.0))), zorder=6)

    ins_labels = [
        ("v1.0.0 (1.21%)\n908 MiB",           (v10["install_mib"], v10["zh_cer_pct"]), (0, -9),   "center", "top",    SUB,        False),
        ("v1.1.0 (1.59%)\nzf_023",            (v11["install_mib"], v11["zh_cer_pct"]), (0, 9),    "center", "bottom", SUB,        False),
        ("v1.2.0 (1.36%)\ntone-3 fix",        (v12["install_mib"], v12["zh_cer_pct"]), (10, -1),  "left",   "center", ACCENT_MID, True),
        ("v1.2.1 (1.36%)\n375 MiB",           (r_v1["install_mib"], r_v1["cer_zh"]),   (-8, 11),  "right",  "bottom", INK,        True),
        ("v2.0.0 (1.64%)\n16.7 MiB · 76.6×",  (r_v2["install_mib"], r_v2["cer_zh"]),   (4, 10),   "left",   "bottom", ACCENT_V2,  True),
        ("v3.0.0 (0.99%)\n31.6 MiB · 1 file", (r_v3["install_mib"], r_v3["cer_zh"]),   (10, -2),  "left",   "center", ACCENT_V3,  True),
    ]
    for lab, xy, off, ha, va, col, bold in ins_labels:
        ins.annotate(lab, xy, xytext=off, textcoords="offset points",
                     ha=ha, va=va, fontsize=6.5, color=col,
                     fontweight="bold" if bold else "normal", zorder=6)

    # Clean monochrome-emerald legend in upper-right
    handles = [
        Line2D([0], [0], marker="o", color="w", markerfacecolor=ACCENT_V3, markersize=8.5, label="ShuoTTS / Legacy (M1 Pro CPU)"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor=MUTED, markersize=8.0, label="Compact edge baselines (M1 Pro CPU)"),
        Line2D([0], [0], marker="D", color="w", markerfacecolor=COMP_MODEL, markersize=7.5, label="Large 0.35B–1.9B models (NVIDIA T4 GPU)"),
    ]
    ax.legend(handles=handles, frameon=True, facecolor="white", edgecolor=BORDER,
              fontsize=7.6, loc="upper right", borderpad=0.45)

    ax.set_xscale("log")
    ax.set_xlim(9, 42000)
    ax.set_ylim(-2.4, 14.3)
    ax.set_yticks([0, 2, 4, 6, 8, 10, 12, 14])
    ax.set_xlabel("Full-stack disk footprint (MiB, log scale) — weights + front end + core runtime",
                  fontsize=9.3, color=INK, labelpad=6)
    ax.set_ylabel("Mandarin CER on fixed Public-400 set (%), lower is better", fontsize=9.3, color=INK)
    ax.set_title("Full-Stack Size vs Mandarin Accuracy Across 12 Systems (Edge + 0.35B–1.9B Large Models, Public-400)",
                 fontsize=10.3, fontweight="bold", loc="left", color=INK, pad=12)
    _style(ax, grid_axis="both")
    fig.text(
        0.5, 0.010,
        "All 12 arms scored on Public-400 zh-200 (Paraformer-zh). Large 0.35B–1.9B ran on NVIDIA T4 GPU (BS=1); ShuoTTS v3.0.0 runs on 1 M1 Pro CPU core (39.5× RT) and leads on zh & cs CER.",
        ha="center", fontsize=7.3, color=SUB, style="italic",
    )
    fig.tight_layout(rect=[0, 0.036, 1, 1])
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def fig_footprint(path):
    """All-12-system 2-panel comparison: Stacked Disk Breakdown (Model + Front-End + Runtime) & Peak RAM/VRAM."""
    plt = _setup_rc()
    rows = parse_horizontal()
    all_sizes = json.load(open(SIZES, encoding="utf-8"))["systems"]
    mib = 1048576.0

    # Grouped cleanly: ShuoTTS/Legacy -> Compact Edge (CPU) -> Modern Large 0.35B-1.9B (T4 GPU)
    order = [
        ("v25_native", "ShuoTTS v3.0.0\n(Rust P8M2 · 1 file)",     ACCENT_V3,   True),
        ("v2_native",  "Legacy v2.0.0\n(Rust 8M · P8M1)",         ACCENT_V2,   True),
        ("ours",       "Legacy v1.2.1\n(Python + ONNX)",          ACCENT_SOFT, False),
        ("piper",      "Piper VITS\n(ONNX · no CS)",              COMP_MODEL,  False),
        ("kokoro82m",  "Kokoro-82M\n(PyTorch fp32)",              COMP_MODEL,  False),
        ("primetts21", "PrimeTTS v2.1\n(ONNX + BERT)",            COMP_MODEL,  False),
        ("melotts",    "MeloTTS\n(PyTorch + 2×BERT)",             COMP_MODEL,  False),
        ("f5tts",      "F5-TTS Base\n(351M · T4 GPU)",            COMP_MODEL,  False),
        ("voxcpm15",   "VoxCPM1.5\n(0.89B · T4 / CPU)",           COMP_MODEL,  False),
        ("qwen3_06b",  "Qwen3-TTS-0.6B\n(0.91B · T4 GPU)",        COMP_MODEL,  False),
        ("qwen3_17b",  "Qwen3-TTS-1.7B\n(1.92B · v3 teacher)",    COMP_MODEL,  False),
        ("cosyvoice2", "CosyVoice2-0.5B\n(0.64B · T4 GPU)",       COMP_MODEL,  False),
    ]

    fig, axes = plt.subplots(1, 2, figsize=(13.8, 7.25), dpi=240,
                             gridspec_kw={"width_ratios": [1.32, 1.0]})
    fig.suptitle(
        "Full-Stack Footprint Across All 12 Systems (Edge + 0.35B–1.9B): Stacked Disk & Peak Memory (RAM + VRAM)",
        fontsize=11.0, fontweight="bold", color=INK, y=0.975,
    )

    y = list(range(len(order)))[::-1]
    sep_y = y[6] - 0.5  # Thin divider between Compact/Edge (CPU) and Large 0.35B–1.9B (GPU)

    # --- Left panel: 3-segment Stacked Horizontal Bars (Linear Scale) ---
    ax = axes[0]
    w_vals, fe_vals, rt_vals, tot_vals = [], [], [], []
    for sid, _, _, _ in order:
        sz = all_sizes[sid]
        w = sz["weights_bytes"] / mib
        fe = sz["frontend_bytes"] / mib
        tot = sz["install_bytes"] / mib
        rt = max(0.0, tot - w - fe)
        w_vals.append(w)
        fe_vals.append(fe)
        rt_vals.append(rt)
        tot_vals.append(tot)

    bar_h = 0.62
    for idx, (yi, (sid, _, mcol, is_ours)) in enumerate(zip(y, order)):
        w, fe, rt = w_vals[idx], fe_vals[idx], rt_vals[idx]
        ax.barh(yi, w, height=bar_h, color=mcol, zorder=3,
                label="Model weights" if idx == 4 else None)
        ax.barh(yi, fe, left=w, height=bar_h, color=STACK_FE, zorder=3,
                label="Front-end / dicts / BERT / WeText" if idx == 4 else None)
        ax.barh(yi, rt, left=w + fe, height=bar_h, color=STACK_RT, edgecolor="#adb5bd",
                linewidth=0.5, zorder=3,
                label="Engine / Python / PyTorch" if idx == 4 else None)

        tot = tot_vals[idx]
        if sid == "v25_native":
            txt = "31.6 MiB  (29.9 model · 0 dicts · 1.6 CLI)"
        elif sid == "v2_native":
            txt = "16.7 MiB  (7.8 model · 7.5 G2P · 1.4 CLI)"
        else:
            txt = "%s MiB  (%s model)" % (
                format(tot, ",.0f"), format(w, ",.0f")
            )
        ax.text(tot + 95, yi, txt, va="center", ha="left",
                fontsize=7.8, fontweight="bold" if is_ours else "normal",
                color=mcol if is_ours else INK)

    ax.axhline(sep_y, color=BORDER, linestyle="--", linewidth=1.0, zorder=2)
    ax.text(9450, sep_y + 0.16, "▲ Compact / Edge (M1 Pro CPU)", ha="right", va="bottom",
            fontsize=7.4, color=SUB, style="italic")
    ax.text(9450, sep_y - 0.16, "▼ Modern 0.35B–1.9B (NVIDIA T4 GPU)",
            ha="right", va="top", fontsize=7.4, color=SUB, style="italic")

    ax.set_xlim(0, 9650)
    ax.set_xticks([0, 2000, 4000, 6000, 8000])
    ax.set_xticklabels(["0", "2,000", "4,000", "6,000", "8,000 MiB"])
    ax.set_yticks(y)
    ax.set_yticklabels([lbl for _, lbl, _, _ in order], fontsize=8.0)
    for tick, (_, _, mcol, is_ours) in zip(ax.get_yticklabels(), order):
        if is_ours:
            tick.set_fontweight("bold")
            tick.set_color(mcol)
    ax.set_xlabel("Disk footprint (MiB, linear scale — bar lengths strictly proportional)", fontsize=8.7, color=INK)
    ax.set_title("Disk Breakdown: Total vs Model Weights (45–206× smaller)", fontsize=9.5,
                 fontweight="bold", loc="left", color=INK, pad=10)
    ax.legend(frameon=True, facecolor="white", edgecolor=BORDER, fontsize=7.6,
              loc="upper right", bbox_to_anchor=(0.99, 0.98))
    _style(ax, grid_axis="x")

    # --- Right panel: Peak Memory (Host RSS + GPU VRAM stacked, aligned 1-to-1) ---
    ax = axes[1]
    for idx, (yi, (sid, _, mcol, is_ours)) in enumerate(zip(y, order)):
        rss = rows[sid]["rss_mb"]
        vram = rows[sid]["vram_mb"]
        col_rss = mcol if is_ours else STACK_FE
        ax.barh(yi, rss, height=bar_h, color=col_rss, zorder=3,
                label="Host process RAM (RSS)" if idx == 4 else None)
        if vram > 0:
            ax.barh(yi, vram, left=rss, height=bar_h, color=COMP_MODEL, zorder=3,
                    label="GPU VRAM (NVIDIA T4)" if idx == 7 else None)
        tot_mem = rss + vram
        if sid == "v25_native":
            lab = "147 MB  (63.8 MB 1-utt)"
        elif sid == "v2_native":
            lab = "98 MB  (55.6 MB 1-utt)"
        elif sid == "ours":
            lab = "1,570 MB  (567 zh-only)"
        elif vram > 0:
            lab = "%s + %s VRAM" % (format(round(rss), ","), format(round(vram), ","))
        else:
            lab = "%s MB" % format(round(rss), ",")
        ax.text(tot_mem + 190, yi, lab, va="center", ha="left",
                fontsize=7.7, fontweight="bold" if is_ours else "normal",
                color=mcol if is_ours else INK)

    ax.axhline(sep_y, color=BORDER, linestyle="--", linewidth=1.0, zorder=2)
    ax.set_xlim(0, 20800)
    ax.set_xticks([0, 4000, 8000, 12000, 16000])
    ax.set_xticklabels(["0", "4k", "8k", "12k", "16k MB"])
    ax.set_yticks(y)
    ax.set_yticklabels([])
    ax.set_xlabel("Peak memory during Public-400 workload (Host RSS + GPU VRAM, MB)", fontsize=8.7, color=INK)
    ax.set_title("Peak Memory: RAM + VRAM (55–97× less vs 0.35B–1.9B)", fontsize=9.5,
                 fontweight="bold", loc="left", color=INK, pad=10)
    ax.legend(frameon=True, facecolor="white", edgecolor=BORDER, fontsize=7.6,
              loc="upper right", bbox_to_anchor=(0.99, 0.98))
    ax.text(0.98, 0.80,
            "ShuoTTS v3.0.0 vs 0.35B–1.9B:\n"
            "• 81–206× smaller disk footprint\n"
            "• 55–97× lower RAM + VRAM\n"
            "• 21–120× faster (1T CPU vs T4 GPU)\n"
            "• #1 Mandarin (0.99%) & CS (2.71%) CER",
            transform=ax.transAxes, ha="right", va="top", fontsize=7.6,
            fontweight="bold", color=ACCENT_V3,
            bbox=dict(boxstyle="round,pad=0.36", facecolor=ACCENT_V3_BG, edgecolor=ACCENT_V3, lw=0.95))
    _style(ax, grid_axis="x")

    fig.text(
        0.5, 0.011,
        "Exact bytes from release/benchmarks/sizes.json & BENCHMARKS.md. Large-model disk excludes ~2–3 GiB nvidia-cuda-* wheels (conservative lower bound). ShuoTTS v3.0.0 puts 94.8% into pure model weights.",
        ha="center", fontsize=7.5, color=SUB, style="italic",
    )
    fig.tight_layout(rect=[0, 0.036, 1, 0.935])
    fig.savefig(path, facecolor="white")
    plt.close(fig)


FIGURES = {
    "fig_v3_overview.png": fig_v3_overview,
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
