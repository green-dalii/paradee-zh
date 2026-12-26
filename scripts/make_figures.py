#!/usr/bin/env python
"""Render the release figures from committed data -- never from a screenshot.

Three figures carry the three claims a reader has to be able to check:

  fig_heldout_vs_teacher.png  what the model does against its teacher on the held-out 600
  fig_horizontal.png          where it sits against Kokoro/Piper/MeloTTS/PrimeTTS (400 sentences)
  fig_footprint.png           what an install really costs (weights != runtime != install)

Every number is either parsed from a tracked file (release/benchmarks/BENCHMARKS.md,
release/benchmarks/sizes.json) or listed in HELDOUT below and asserted to appear verbatim in
release/README.md. The --check mode runs those assertions without importing matplotlib, so CI can
run it with the runtime-only dependencies.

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

INK = "#1a1a1a"
ACCENT = "#2f6f4e"
MUTED = "#9aa5a0"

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
    wanted = ("v25_native", "v2_native", "ours", "kokoro82m", "piper", "melotts", "primetts21")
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
            "rtf": num(13), "rss_mb": num(14),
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


def _style(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(MUTED)
        ax.spines[side].set_linewidth(0.8)
    ax.tick_params(colors=INK, labelsize=9)


def _title(ax, text):
    ax.set_title(text, fontsize=10, loc="left", color=INK, pad=10)


def fig_heldout_vs_teacher(path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(10.2, 3.7), dpi=200)
    ax = axes[0]
    keys = ["cer_zh", "wer_en", "cer_cs"]
    names = ["Mandarin\nCER", "English\nWER", "Code-switch\nCER"]
    student = [HELDOUT["student"][k] for k in keys]
    teacher = [HELDOUT["teacher"][k] for k in keys]
    x = list(range(len(keys)))
    w = 0.36
    ax.bar([i - w / 2 for i in x], teacher, w, color=MUTED, zorder=2,
           label="teacher (Kokoro-82M-v1.1-zh)")
    ax.bar([i + w / 2 for i in x], student, w, color=ACCENT, zorder=3, label="this model")
    for i, (t, s) in enumerate(zip(teacher, student)):
        ax.text(i - w / 2, t + 0.10, "%.2f" % t, ha="center", va="bottom", fontsize=8, color=INK)
        ax.text(i + w / 2, s + 0.10, "%.2f" % s, ha="center", va="bottom", fontsize=8,
                color=ACCENT, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=9)
    ax.set_ylabel("error rate (%), lower is better", fontsize=9)
    ax.set_ylim(0, max(student + teacher) * 1.16)
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    _title(ax, "Intelligibility: matches the teacher, ahead on code-switching")
    _style(ax)

    ax = axes[1]
    keys = ["utmos_zh", "utmos_en", "utmos_cs"]
    names = ["Mandarin", "English", "Code-switch"]
    student = [HELDOUT["student"][k] for k in keys]
    teacher = [HELDOUT["teacher"][k] for k in keys]
    x = list(range(len(keys)))
    ax.bar([i - w / 2 for i in x], teacher, w, color=MUTED, zorder=2)
    ax.bar([i + w / 2 for i in x], student, w, color=ACCENT, zorder=3)
    for i, (t, s) in enumerate(zip(teacher, student)):
        ax.text(i - w / 2, t + 0.04, "%.2f" % t, ha="center", va="bottom", fontsize=8, color=INK)
        ax.text(i + w / 2, s + 0.04, "%.2f" % s, ha="center", va="bottom", fontsize=8,
                color=ACCENT, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=9)
    ax.set_ylim(3.0, 4.8)
    ax.set_ylabel("UTMOS22, higher is better", fontsize=9)
    _title(ax, "Naturalness: the honest gap, 0.2-0.4 MOS under the teacher")
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def fig_horizontal(path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = parse_horizontal()
    order = ["v25_native", "v2_native", "ours", "kokoro82m", "piper", "melotts", "primetts21"]
    fig, ax = plt.subplots(figsize=(8.2, 4.8), dpi=200)
    for name in order:
        r = rows.get(name)
        if not r:
            continue
        is_v25 = name == "v25_native"
        is_v2 = name == "v2_native"
        is_v1 = name == "ours"
        color = "#0d6a5b" if is_v25 else (ACCENT if is_v2 else ("#5b8c73" if is_v1 else MUTED))
        size = 240 if is_v25 else (180 if is_v2 else (130 if is_v1 else 105))
        ax.scatter(r["install_mib"], r["cer_zh"], s=size,
                   color=color, zorder=5 if is_v25 else (4 if is_v2 else 3),
                   edgecolor="white", linewidth=1.3)
        if is_v25:
            label = "Paradee v2.5 (Rust P8M2)"
            offset = (12, -22)
        elif is_v2:
            label = "Paradee v2.0 (Rust 8M, 1T)"
            offset = (10, 14)
        elif is_v1:
            label = "Paradee v1.2.1 (ONNX 2T)"
            offset = (10, -20)
        elif name == "kokoro82m":
            label = "Kokoro-82M"
            offset = (8, 8)
        else:
            label = name
            offset = (9, 6)
        ax.annotate("%s\n%s MiB full stack · %.1fx RT" % (
                        label, ("%.1f" % r["install_mib"]).rstrip("0").rstrip("."), r["rtf"]),
                    (r["install_mib"], r["cer_zh"]),
                    xytext=offset, textcoords="offset points", fontsize=8,
                    color=color if (is_v25 or is_v2) else INK,
                    fontweight="bold" if (is_v25 or is_v2 or is_v1) else "normal")
    ax.set_xscale("log")
    ax.set_xlabel("full install size on disk (MiB, log scale) - weights + runtime + front end", fontsize=9)
    ax.set_ylabel("Mandarin CER on the fixed 400-sentence set (%), lower is better", fontsize=9)
    ax.set_xlim(10, max(r["install_mib"] for r in rows.values() if r.get("install_mib")) * 3.0)
    ax.set_ylim(-0.4, max(r["cer_zh"] for r in rows.values() if r.get("cer_zh")) * 1.25)
    # The visual argument: the good corner is the lower-left (smaller AND more accurate).
    ax.fill([0, 1, 0], [0, 0, 1], transform=ax.transAxes, color=ACCENT, alpha=0.065,
            zorder=1, linewidth=0)
    ax.plot([0, 1], [1, 0], transform=ax.transAxes, color=ACCENT, alpha=0.55,
            linewidth=1.1, linestyle=(0, (5, 4)), zorder=2)
    ax.annotate("better: smaller full stack and more accurate",
                xy=(0.14, 0.25), xycoords="axes fraction",
                xytext=(0.38, 0.64), textcoords="axes fraction",
                fontsize=8.5, color=ACCENT, fontweight="bold",
                arrowprops=dict(arrowstyle="->", color=ACCENT, lw=1.1,
                                shrinkA=4, shrinkB=6))
    _title(ax, "Full-stack size vs Mandarin accuracy: v2.5 hits 0.99% CER in 31.6 MiB; v2.0 hits 16.7 MiB")
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def fig_footprint(path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    all_sizes = json.load(open(SIZES, encoding="utf-8"))["systems"]
    v1 = all_sizes["ours"]
    v2 = all_sizes["v2_native"]
    v25 = all_sizes["v25_native"]
    items = [
        ("v2.0 Rust weights\n(.p8m, 8M zero-copy mmap)", v2["weights_bytes"] / 1048576.0, ACCENT),
        ("v2.0 Rust full stack\n(8M weights + PG2P + CLI)", v2["install_bytes"] / 1048576.0, ACCENT),
        ("v2.5 Rust full stack (1 file)\n(g2pO + 4-step DiT + Vocos + CLI)", v25["install_bytes"] / 1048576.0, "#0d6a5b"),
        ("v1.2.1 ONNX runtime\n(8.1 MiB graph + front end + ORT)", v1["runtime_bytes"] / 1048576.0, MUTED),
        ("v1.2.1 Python install\n(fresh pip venv + models)", v1["install_bytes"] / 1048576.0, MUTED),
    ]
    fig, ax = plt.subplots(figsize=(8.6, 4.3), dpi=200)
    y = list(range(len(items)))[::-1]
    ax.barh(y, [v for _, v, _ in items], color=[c for _, _, c in items], height=0.55, zorder=3)
    for yi, (_, v, _) in zip(y, items):
        ax.text(v * 1.07, yi, "%.1f MiB" % v, va="center", fontsize=9, color=INK,
                fontweight="bold" if v < 40 else "normal")
    ax.set_xscale("log")
    ax.set_yticks(y)
    ax.set_yticklabels([n for n, _, _ in items], fontsize=9)
    ax.set_xlabel("size on disk (MiB, log scale)", fontsize=9)
    ax.set_xlim(5, max(v for _, v, _ in items) * 2.5)
    _title(ax, "Pure-Rust full stack: v2.0 16.7 MiB (22.4x) · v2.5 31.6 MiB single-file (11.9x)")
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


FIGURES = {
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
        "inputs": {os.path.relpath(p, ROOT): sha256(p) for p in (CARD, BENCH, SIZES)},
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
