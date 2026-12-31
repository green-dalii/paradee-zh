#!/usr/bin/env python3
"""Build docs/presentations from its sources.

    python3 docs/presentations/tools/build_site.py          # write both language builds
    python3 docs/presentations/tools/build_site.py --check   # verify they are up to date

Why a generator: the seven chapters share one head, one navigation, one footer and one
figure component, and each chapter exists in two languages. Duplicating that markup
fourteen times is how the two sites this replaces drifted apart. Each page function is
written once and rendered twice: once into index.html (English, the default) and once
into zh-CN/index.html, with the same structure, the same figure numbers and the same
numbers, and a different string table.

The build is deterministic - it reads only the benchmark JSON and the constants in
site_lib.py, and embeds no timestamp.

Exit codes: 0 = written (or up to date), 1 = --check found stale output.
"""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(SITE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# Reusable publication figures synced deterministically from release/figures/ so GitHub Pages
# (which publishes only docs/presentations/) renders the exact same visuals offline with zero drift.
SYNC_FIGURES = [
    "fig_v3_overview.png",
    "fig_executive_heatmap.png",
    "fig_architecture_v3.png",
    "fig_flow_matching_explainer.png",
    "fig_benchmark_scorecard.png",
    "fig_core_vs_frontend.png",
    "fig_speed_memory_frontier.png",
    "fig_horizontal.png",
    "fig_footprint.png",
    "fig_heldout_vs_teacher.png",
]

# Brand identity assets synced deterministically from release/brand/ (VI v1.0)
# so GitHub Pages stays 100% offline and visually unified with README & Model Card.
SYNC_BRAND = [
    "favicon.svg",
    "logo-mark.svg",
    "logo-lockup-light.svg",
    "logo-lockup-dark.svg",
    "hero-light.jpg",
    "hero-dark.jpg",
    "ip-spec.jpg",
    "vi-guidelines.jpg",
    "mascot.png",
]

import site_lib  # noqa: E402
from site_lib import FACTS, LANGS, LANG_DIR, Z, build_data, render, set_lang, write  # noqa: E402
import pages_story  # noqa: E402
import pages_evidence  # noqa: E402

# slug, file name, title, description, page function
PAGES = [
    ("index", "index.html",
     Z("Overview - compact bilingual TTS in pure Rust", "总览 - 纯 Rust 端侧中英双语语音合成"),
     Z("From 8.46 MB ONNX to v2.0 (16.7 MiB) to ShuoTTS v3.2 (29.9 MiB 2-step Flow-Matching + Shortcut-Free NeuralG2P + Vocos, 62.1x 1T CPU, 8.73x WASM, Fair v2 0.88% ZH / 1.90% CS, 0 GPL).",
       "从 8.46 MB ONNX 到 v2.0（16.7 MiB）再到 ShuoTTS v3.2（29.9 MiB 单文件 2 步流匹配 + 去捷径 NeuralG2P + Vocos，单核 62.1×、浏览器 8.73×、Fair v2 0.88% 普通话 / 1.90% 混读，零 GPL）。"),
     pages_story.page_index),
    ("background", "background.html",
     Z("Background - why a small bilingual voice is hard", "背景 - 又小又准的双语语音难在哪里"),
     Z("Why writing is not pronunciation, why pitch carries meaning in Mandarin, and why 2-step Flow Matching beats speech-LM hallucinations.",
       "为什么写出来的字不等于读出来的音、普通话里音高为什么就是词义，以及 2 步流匹配为什么既快又不复读。"),
     pages_story.page_background),
    ("model", "model.html",
     Z("Model - inside the 29.9 MiB ShuoTTS v3.2 file", "模型 - 拆开 29.9 MiB 单文件引擎"),
     Z("Interactive byte explorer, FST normaliser & shortcut-free NeuralG2P v3.2, 2-step Flow-Matching lab, locked MIT Vocos-24kHz, INT8 compression, and 8.73x pure-Rust WASM.",
       "交互式字节浏览器、泛化 FST 与去捷径 NeuralG2P v3.2、流匹配实验室、原版锁定 MIT Vocos-24kHz、INT8 量化与 8.73× 纯 Rust 浏览器 WASM。"),
     pages_story.page_model),
    ("training", "training.html",
     Z("Training - how ShuoTTS v3.2 was made, and what failed", "训练 - ShuoTTS v3.2 怎么练成，以及亲手否决的弯路"),
     Z("How ShuoTTS v3.2 distilled 2-step tapered-CFG Flow Matching & shortcut-free NeuralG2P — plus six dead ends we tested and killed (including CleanVocos 0:23).",
       "ShuoTTS v3.2 如何炼成 2 步频带渐变流匹配与去捷径纯神经前端，以及六条被数据与人耳否决的弯路（含小数据 Vocos 微调 0:23 实证）。"),
     pages_story.page_training),
    ("benchmarks", "benchmarks.html",
     Z("Benchmarks - 14 systems on a strictly fair ruler", "评测 - 14 个系统在公平新尺子上的同场较量"),
     Z("400 fixed sentences, 14 system arms (ShuoTTS v3.2, v3.1 & v3.0 side by side, legacy v2.0/v1.2.1, edge baselines, and 0.35B-1.9B GPU models) audited with symmetric Fair Benchmark Protocol v2.",
       "400 句固定测试集、14 组系统（ShuoTTS v3.2 / v3.1 / v3.0 完整并列、历史 v2.0/v1.2.1、端侧轻模型及 0.35B–1.9B 大模型），全部用对称 Fair Benchmark Protocol v2 公平打分。"),
     pages_evidence.page_benchmarks),
    ("journey", "journey.html",
     Z("Versions - what changed from v1.0 to ShuoTTS v3.2", "版本 - 从 v1.0 到 ShuoTTS v3.2，改了什么，没改什么"),
     Z("Nine public deliveries across three generations: voice swap, reading layer, tone fix, slimmed Python, v2.0 pure-Rust runtime, v3.0 single-file leap, v3.1 pure-neural polish, and v3.2 2-step acceleration.",
       "三代九次公开交付：换音色、补读音层、修声调、Python 瘦身、v2.0 纯 Rust、v3.0 单文件跃迁、v3.1 纯神经打磨，以及 v3.2 两步极速与公平评测。"),
     pages_evidence.page_journey),
    ("limits", "limits.html",
     Z("Limits - honest boundaries, v3.3 roadmap & glossary", "边界 - 诚实边界、v3.3 路线图与通俗术语表"),
     Z("Honest limits of v3.2, the v3.3+ roadmap (Issues #6-#15), the UTMOS silence trap, failure modes, and a jargon-free glossary.",
       "v3.2 的诚实边界、v3.3+ 路线图（Issues #6–#15）、会奖励静音的 UTMOS 陷阱、常见排错与通俗术语表。"),
     pages_evidence.page_limits),
]


def expected_files():
    """Everything the build owns, as {relative path: text}."""
    out = {}
    for lang in LANGS:
        set_lang(lang)
        prefix = (LANG_DIR[lang] + "/") if LANG_DIR[lang] else ""
        for slug, name, title, desc, fn in PAGES:
            layout, hero = fn()
            out[prefix + name] = render(slug, title, desc, layout, hero)
    set_lang("en")
    data = build_data()
    js = ("/* Generated by tools/build_site.py - do not edit by hand.\n"
          "   Sources: release/benchmarks/table.json, release/benchmarks/sizes.json,\n"
          "   and the constants in tools/site_lib.py. */\n"
          "window.PD = " + json.dumps(data, ensure_ascii=False, sort_keys=True,
                                      separators=(",", ":")) + ";\n")
    out[os.path.join("assets", "data.js")] = js
    return out


def main(argv):
    check = "--check" in argv
    files = expected_files()
    stale = []
    for rel, text in sorted(files.items()):
        full = os.path.join(SITE, rel)
        if check:
            old = open(full, encoding="utf-8").read() if os.path.exists(full) else None
            if old != text:
                stale.append(rel)
        else:
            write(rel, text)
            print("wrote", rel, "(" + str(len(text)) + " B)")
    if check:
        for fname in SYNC_FIGURES:
            src = os.path.join(REPO, "release", "figures", fname)
            dst = os.path.join(SITE, "assets", "figures", fname)
            if not os.path.exists(dst) or open(src, "rb").read() != open(dst, "rb").read():
                stale.append("assets/figures/" + fname)
        for fname in SYNC_BRAND:
            src = os.path.join(REPO, "release", "brand", fname)
            dst = os.path.join(SITE, "assets", "brand", fname)
            if not os.path.exists(dst) or open(src, "rb").read() != open(dst, "rb").read():
                stale.append("assets/brand/" + fname)
        if stale:
            print("STALE: " + ", ".join(stale))
            print("run: python3 docs/presentations/tools/build_site.py")
            return 1
        print("OK: " + str(len(files)) + " generated files + " + str(len(SYNC_FIGURES))
              + " synced figures + " + str(len(SYNC_BRAND)) + " brand assets match their sources")
        return 0
    fig_dir = os.path.join(SITE, "assets", "figures")
    os.makedirs(fig_dir, exist_ok=True)
    for fname in SYNC_FIGURES:
        src = os.path.join(REPO, "release", "figures", fname)
        dst = os.path.join(fig_dir, fname)
        shutil.copyfile(src, dst)
    brand_dir = os.path.join(SITE, "assets", "brand")
    os.makedirs(brand_dir, exist_ok=True)
    for fname in SYNC_BRAND:
        src = os.path.join(REPO, "release", "brand", fname)
        dst = os.path.join(brand_dir, fname)
        shutil.copyfile(src, dst)
    print("done:", len(files), "files +", len(SYNC_FIGURES), "figures +",
          len(SYNC_BRAND), "brand assets, version " + FACTS["version"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
