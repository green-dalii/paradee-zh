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
    "fig_architecture_v3.png",
    "fig_flow_matching_explainer.png",
    "fig_benchmark_scorecard.png",
    "fig_core_vs_frontend.png",
    "fig_speed_memory_frontier.png",
    "fig_horizontal.png",
    "fig_footprint.png",
    "fig_heldout_vs_teacher.png",
]

import site_lib  # noqa: E402
from site_lib import FACTS, LANGS, LANG_DIR, Z, build_data, render, set_lang, write  # noqa: E402
import pages_story  # noqa: E402
import pages_evidence  # noqa: E402

# slug, file name, title, description, page function
PAGES = [
    ("index", "index.html",
     Z("Overview - compact bilingual TTS in pure Rust", "总览 - 纯 Rust 端侧中英双语语音合成"),
     Z("From 8.46 MB ONNX to v2.0 (16.7 MiB, 76.6x) to v3.0 (29.9 MiB single-file Flow-Matching + g2pO + Vocos, 0.99% zh CER, 39.5x 1T, 0 GPL).",
       "从 8.46 MB ONNX 到 v2.0（16.7 MiB，76.6×）再到 v3.0（29.9 MiB 单文件流匹配 + g2pO + Vocos，0.99% 中文 CER，39.5× 单核，零 GPL）。从零讲起。"),
     pages_story.page_index),
    ("background", "background.html",
     Z("Background - why a small bilingual voice is hard", "背景 - 一个又小又会两种语言的嗓子难在哪"),
     Z("Text is not sound: what a TTS pipeline does, why code-switching inside a sentence is "
       "four problems at once, and what distillation means.",
       "文字不是声音：一条语音合成流水线到底做了什么，为什么句内混读同时是四个问题，"
       "以及「蒸馏」究竟是什么意思。"),
     pages_story.page_background),
    ("model", "model.html",
     Z("Model - inside v3.0 single-file P8M2 and 8M", "模型 - 拆开 v3.0 单文件与 8M 模型"),
     Z("How v3.0 packs neural g2pO + 4-step Flow-Matching DiT + MIT Vocos into one 29.9 MiB file (zero external dictionaries), contrasted with v2.0 (16.7 MiB) and v1.2.1 (8.46 MB ONNX).",
       "v3.0 如何把神经前端 g2pO、4 步流匹配 DiT 与 MIT Vocos 装进单个 29.9 MiB 文件（零外挂词典），以及它与 v2.0（16.7 MiB）和 v1.2.1（8.46 MB ONNX）的对照。"),
     pages_story.page_model),
    ("training", "training.html",
     Z("Training - how v1.2 and v3.0 were made", "训练 - v1.2 与 v3.0 是怎么练出来的"),
     Z("Both recipes in plain words: Kokoro-82M two-half distillation (v1.2), and how v3.0 broke that ceiling with Qwen3-TTS-1.7B, Mainland g2pO, Harmonic-Sharp 4-step Flow-Matching and MIT Vocos.",
       "两代配方讲清楚：v1.2 如何从 Kokoro-82M 热启动蒸馏，以及 v3.0 如何借助 Qwen3-TTS-1.7B、大陆神经前端 g2pO、4 步 Harmonic-Sharp 流匹配与 MIT Vocos 打破上限。"),
     pages_story.page_training),
    ("benchmarks", "benchmarks.html",
     Z("Benchmarks - how it compares", "评测 - 和其他引擎比怎么样"),
     Z("400 fixed sentences, twelve system arms (ShuoTTS v3.0, legacy v2.0/v1.2.1, compact edge baselines, and modern 0.35B-1.9B models Qwen3-TTS, VoxCPM1.5, CosyVoice2, F5-TTS). Model quality separated from front-end quality.",
       "400 句固定测试集、十二组系统（ShuoTTS v3.0、历史 v2.0/v1.2.1、端侧轻模型及现代 0.35B–1.9B 大模型 Qwen3-TTS / VoxCPM1.5 / CosyVoice2 / F5-TTS）。把模型质量和前端质量分开看。"),
     pages_evidence.page_benchmarks),
    ("journey", "journey.html",
     Z("Versions - what changed, and what did not", "版本 - 改了什么，没改什么"),
     Z("Seven deliveries: voice swap, reading layer, tone fix, slimmed Python, v2.0 pure-Rust runtime, and v3.0 single-file Flow-Matching leap.",
       "七次交付：换音色、补读音层、修声调、Python 瘦身、v2.0 纯 Rust 原生运行时，以及 v3.0 单文件流匹配架构跃迁。"),
     pages_evidence.page_journey),
    ("limits", "limits.html",
     Z("Limits - what it cannot do", "边界 - 它做不到什么"),
     Z("Honest limits of v3.0 and v1.2, the v3.1 polish backlog, the metric that rewards dead air, small-sample reading, failure modes and a glossary.",
       "v3.0 与 v1.2 的诚实边界、v3.1 打磨方向、会奖励死气的指标、小样本该怎么读、失败模式，以及术语表。"),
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
        if stale:
            print("STALE: " + ", ".join(stale))
            print("run: python3 docs/presentations/tools/build_site.py")
            return 1
        print("OK: " + str(len(files)) + " generated files + " + str(len(SYNC_FIGURES))
              + " synced figures match their sources")
        return 0
    fig_dir = os.path.join(SITE, "assets", "figures")
    os.makedirs(fig_dir, exist_ok=True)
    for fname in SYNC_FIGURES:
        src = os.path.join(REPO, "release", "figures", fname)
        dst = os.path.join(fig_dir, fname)
        shutil.copyfile(src, dst)
    print("done:", len(files), "files +", len(SYNC_FIGURES), "figures, version " + FACTS["version"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
