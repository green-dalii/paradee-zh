#!/usr/bin/env python3
"""Chapters 4-6 of docs/presentations: Benchmarks, Evolution, Limits & Glossary.

ShuoTTS v3.0.0 edition — Executive heatmap matrix, 12-system Public-400 comparison
(edge CPU vs 0.35B-1.9B GPU), 3-generation lineage (Paradee-zh -> ShuoTTS),
honest limits, v3.1.0 backlog, UTMOS silence trap, and plain-words glossary.
"""
from site_lib import (FACTS, L, loc, t, table, fig, reset_figs, plain, note, warn,
                      bench_table, esc, fmt_int, load_bench, CATEGORY_LABELS, CATEGORY_N,
                      page_layout, data_table, fold, stepper, check, char_diff,
                      pub_img, brand_img, flow_dots, up, pull, compare_duo)

SHORT = {
    "v31_native": "v3.1 P8M2", "v25_native": "v3.0 P8M2", "v2_native": "v2.0 Rust", "ours": "v1.2.1",
    "kokoro82m": "Kokoro", "piper": "Piper", "melotts": "Melo", "primetts21": "Prime",
    "qwen3_17b": "Qwen3-1.7B", "qwen3_06b": "Qwen3-0.6B", "voxcpm15": "VoxCPM1.5",
    "cosyvoice2": "Cosy2", "f5tts": "F5-TTS",
}

ARTIFACT_ZH = {
    "v31_native": "ShuoTTS v3.1.0 纯 Rust 单文件（纯神经 NeuralG2P v3.1 + S3-v3 4 步 DiT + MIT Vocos INT8，1 核 Accelerate）",
    "v25_native": "ShuoTTS v3.0.0 纯 Rust 单文件（神经注音 g2pO + S3-v2 4 步 DiT + MIT Vocos INT8，1 核 Accelerate）",
    "v2_native": "Paradee-zh v2.0 纯 Rust int8 .p8m + PG2P mmap（1 核 Accelerate；纯 Rust 1 核 50.4×）",
    "ours": "Paradee-zh v1.2.1 int8 ONNX，4 输入（确定性噪声）+ Python 前端",
    "kokoro82m": "Kokoro-82M fp32：zh/cs = Kokoro-82M-v1.1-zh（zf_023），en = Kokoro-82M v1.0（af_heart）",
    "piper": "Piper VITS fp32 ONNX（zh_CN-huayan-medium + en_US-lessac-medium，espeak-ng 前端，无混读）",
    "melotts": "MeloTTS VITS fp32（PyTorch + 2×BERT，44.1 kHz）",
    "primetts21": "PrimeTTS v2.1 MB-iSTFT-VITS fp32 ONNX + BERT，16 kHz",
    "qwen3_17b": "Qwen3-TTS-12Hz-1.7B-CustomVoice（bf16，Vivian，NVIDIA T4 GPU BS=1；BS=12 批 2.0×）—— ShuoTTS v3.0 教师族",
    "qwen3_06b": "Qwen3-TTS-12Hz-0.6B-CustomVoice（bf16，Vivian，NVIDIA T4 GPU BS=1；BS=16 批 3.1×）",
    "voxcpm15": "VoxCPM1.5（0.89B，44.1 kHz，零样本，T4 GPU 0.83×；本机 M1 Pro CPU 0.19× / MPS 0.43×）",
    "cosyvoice2": "CosyVoice2-0.5B（含 Flow+HiFT 共 0.64B，fp16，零样本，NVIDIA T4 GPU BS=1）",
    "f5tts": "F5-TTS Base（含 Vocos 共 350.6M，32 步流匹配 DiT，零样本，NVIDIA T4 GPU BS=1）",
}
LICENSE_ZH = {
    "engine MIT, zh voice dataset unknown": "引擎 MIT，中文音色数据集未知",
    "Apache-2.0 / MIT (Vocos)": "Apache-2.0 / MIT（Vocos）",
    "MIT (code) / CC-BY-NC-4.0 (weights)": "代码 MIT / 权重 CC-BY-NC-4.0",
}


def _short(s):
    if s["id"] == "v31_native":
        return L("v3.1 P8M2", "v3.1 单文件")
    if s["id"] == "v25_native":
        return L("v3.0 P8M2", "v3.0 单文件")
    if s["id"] == "v2_native":
        return "v2.0 Rust"
    if s["id"] == "ours":
        return "v1.2.1"
    return SHORT[s["id"]]


def _artifact(s):
    return L(s["artifact"] or "", ARTIFACT_ZH.get(s["id"], s["artifact"] or ""))


def _licence(s):
    raw = s["license"] or ""
    return L(raw, LICENSE_ZH.get(raw, raw))


def heat_table(systems, lang):
    """Colour-coded category error table across all 12 systems."""
    key = {"zh": "zh_by_cat", "en": "en_by_cat", "cs": "cs_by_cat"}[lang]
    order = list(CATEGORY_N[lang].keys())
    vals = []
    for s in systems:
        d = s.get(key) or {}
        for c in order:
            v = d.get(c)
            if v is not None:
                vals.append(v)
    vmax = min(20.0, max(vals)) if vals else 1.0
    head = ('<div class="heat"><table><thead><tr><th>' + esc(L("category", "类别")) +
            '</th><th class="num">n</th>'
            + "".join('<th class="num">' + esc(_short(s)) + '</th>' for s in systems)
            + '</tr></thead><tbody>')
    rows = []
    for c in order:
        cells = ['<td>' + esc(loc(CATEGORY_LABELS.get(c, c))) + '</td>',
                 '<td class="num" style="padding:8px 10px">' + str(CATEGORY_N[lang][c]) + '</td>']
        for s in systems:
            v = (s.get(key) or {}).get(c)
            if v is None:
                cells.append('<td class="cell"><span class="v" style="color:var(--muted)">'
                             + esc(t("na")) + '</span></td>')
                continue
            a = 0.06 + 0.44 * min(1.0, v / vmax)
            cells.append('<td class="cell"><span class="v" style="background:color-mix(in srgb,'
                         'var(--accent) ' + str(round(a * 100)) + '%, transparent)">'
                         + ("%.2f" % v) + '</span></td>')
        rows.append('<tr>' + "".join(cells) + '</tr>')
    return head + "".join(rows) + '</tbody></table></div>'


def fmt_eval(value, unit):
    if unit == "%":
        return "%.2f %%" % value
    if abs(value) < 1:
        return "%.4f" % value
    return "%.2f" % value


# ===========================================================================
# CHAPTER 4 — BENCHMARKS (benchmarks.html)
# ===========================================================================
def page_benchmarks():
    reset_figs()
    systems = load_bench()
    by_id = {w["id"]: w for w in FACTS["worked"]}
    zh_w, cs_w = by_id["zh-142"], by_id["cs-058"]

    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">' + flow_dots() + ' ' + L("Chapter 04 · 13-System Benchmarks", "第四章 · 13 系统横评") + '</div>'
        '<h1>' + L("How ShuoTTS v3.1 &amp; v3.0 compare against 11 rivals", "ShuoTTS v3.1 / v3.0 与 11 个对手同场对比") + '</h1>'
        '<p class="lede">' + L(
            "One frozen test set of 400 sentences taken by <b>13 systems</b> — ShuoTTS v3.1.0 &amp; v3.0.0 alongside "
            "6 edge engines on Apple M1 Pro CPU and 5 modern 0.35B–1.9B bilingual models on NVIDIA Tesla T4 GPU — "
            "graded by the exact same local ASR tools. Start with the color-coded heatmap below, then inspect every slice and trade-off.",
            "一份冻结的 400 句测试集，交由 <b>13 个系统</b>同时作答——包含 ShuoTTS v3.1.0 与 v3.0.0 并列对照、M1 Pro CPU 上的端侧引擎，"
            "以及 NVIDIA T4 GPU 上的 5 个 0.35B–1.9B 现代双语大模型——全部用同一套本地 ASR 仪器统一打分。先看一眼热力图总览，再逐项拆开看。") + '</p>'
        '</div>'
    )

    worked_body = (
        '<p class="diff-note" style="margin:0 0 4px"><b>zh-142</b> &middot; '
        + L("polyphone, Mandarin set", "多音字，普通话集") + '</p>'
        + char_diff(
            zh_w["ref"], zh_w["hyp"],
            L("written", "原文"),
            L("ASR heard", "ASR 听写"),
            note=L(
                "Punctuation is stripped before counting, so one character differs — yet both 她 and 他 sound "
                "identical (<b>t&#257;</b>). The audio is fine, the recogniser picked the other homophone, and CER "
                "records 8.33%. That is why CER is a dictation test, not a human ear test.",
                "去掉标点后只差一字——但「她」和「他」读音完全相同（<b>t&#257;</b>）。音频没有问题，识别器写了同音字，"
                "CER 仍记 8.33%。所以 CER 是听写测验，不是人耳评分。"),
            recorded=zh_w["recorded_cer"],
            source="release/benchmarks/results/ours.jsonl")
        + '<p class="diff-note" style="margin:26px 0 4px"><b>cs-058</b> &middot; '
        + L("two English terms, code-switch set", "两个英文词，混读集") + '</p>'
        + char_diff(
            cs_w["ref"], cs_w["hyp"],
            L("written", "原文"),
            L("ASR heard", "ASR 听写"),
            note=L(
                "Code-switched English terms are scored twice: once inside CER, and once in <b>English-word recall</b> "
                "— measuring how many English terms survived as recognizable English instead of vanishing.",
                "混读里的英文词量两遍：一遍计入 CER，一遍算<b>英文词召回率</b>——看混进来的英文术语有多少完整活了下来。"),
            recorded=cs_w["recorded_cer"],
            source="release/benchmarks/results/ours.jsonl",
            recall_note=L(
                "English-word recall: 2 English terms in the reference, 1 kept = 0.50 (matches recorded value).",
                "英文词召回：原文 2 个英文词，转写保留 1 个 = 0.50（与记录值一致）。"))
    )

    body = (
        '<section class="chapter">'
        '<h2 id="scorecard">' + L("1. Executive Heatmap &amp; 13-System Scorecard", "1. 核心亮点热力图与 13 系统成绩单") + '</h2>'
        '<div class="prose">'
        '<p>' + L(
            "Every system rendered the exact same 400 held-out sentences (200 Mandarin, 100 English, 100 code-switch; "
            "<code>sha256 fadc4d50&hellip;</code>). Large 0.35B–1.9B models ran on <b>NVIDIA T4 GPU (BS=1)</b> "
            "because 400 utterances on CPU take over 10 hours (we also calibrated <code>VoxCPM1.5</code> on M1 Pro "
            "CPU at <b>0.194&times; RT / 5,016 MB RAM</b>).",
            "13 个系统跑的都是同一份 400 句留出集（200 普通话 / 100 英文 / 100 混读；<code>sha256 fadc4d50&hellip;</code>）。"
            "5 个 0.35B–1.9B 大模型在 <b>NVIDIA T4 GPU（BS=1）</b> 上测试，因为纯 CPU 跑 400 句要超过 10 小时"
            "（其中 <code>VoxCPM1.5</code> 另在同台 M1 Pro CPU 实测为 <b>0.194&times; / 5,016 MB 内存</b>）。") + '</p>'
        '</div>'
        + fig(L("Executive Highlights Heatmap Matrix (Edge CPU vs 0.35B–1.9B GPU)",
                "核心亮点热力图矩阵（端侧 CPU 对决 0.35B–1.9B GPU）"),
              pub_img("fig_executive_heatmap.png",
                      L("Color-coded emerald heatmap matrix comparing ShuoTTS v3.1.0 against compact and large models",
                        "翡翠绿色系热力图矩阵，对比 ShuoTTS v3.1.0 与端侧及大模型")),
              L("Read each column by color: deeper emerald means smaller, faster, or more accurate. Notice where "
                "ShuoTTS v3.1.0 sweeps #1 (Cold Load, Mandarin CER, CS Recall) — and where large models "
                "and legacy v2.0 honestly lead (pure English WER; VoxCPM edges CS CER 2.73% vs 2.79%).",
                "每一列按颜色深浅一眼辨高低：越深的翡翠绿越优。ShuoTTS v3.1.0 在冷加载、普通话 CER 与混读英文召回全部拿第一；"
                "也如实标出大参数模型与旧版 v2.0 在纯英文 WER 及 VoxCPM1.5 混读 CER（2.73% vs 2.79%）上的微弱领先。"))
        + fig(L("Full 13-System Visual Scorecard (v3.1 + v3.0 Side by Side)", "全 13 系统可视化成绩单（v3.1 与 v3.0 并列对照）"),
              pub_img("fig_benchmark_scorecard.png",
                      L("Visual benchmark scorecard across 13 TTS systems on Public-400",
                        "13 套语音合成系统在 Public-400 上的可视化评测成绩单")),
              L("Includes ShuoTTS v3.1.0 and v3.0.0 side by side alongside 6 compact edge arms and 5 modern large models.",
                "完整并列呈现 ShuoTTS v3.1.0 与 v3.0.0，以及 6 组端侧轻模型与 5 组现代大参数模型。"))
        + fig(L("Interactive 13-System Metric Explorer", "交互式 13 系统指标切换器"),
              '<div class="chart" data-chart="metrics"></div>',
              L("Click any metric button above to re-rank all 13 systems live from <code>release/benchmarks/table.json</code>.",
                "点击上方任意指标按钮，实时切换全部 13 系统的精确排序（数据直连 <code>table.json</code>）。"),
              table_html=fold(bench_table(systems, "zh_cer")))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="pareto">' + L("2. Pareto frontier: full-stack size vs Mandarin accuracy",
                               "2. 帕累托前沿：全栈体积 vs 普通话准确率") + '</h2>'
        '<div class="prose"><p>' + L(
            "Putting true full-stack disk size on the x-axis (log scale) and Mandarin CER on the y-axis shows "
            "the whole 13-system landscape at once. <b>ShuoTTS v3.1.0</b> occupies the lower-left corner alone: "
            "<b>31.6 MiB</b> total and <b>0.79%</b> CER (with <b>v3.0.0</b> plotted right beside it at 0.99%).",
            "横轴放真实全栈磁盘占用（对数刻度），纵轴放普通话错误率，13 个系统的站位一目了然："
            "<b>ShuoTTS v3.1.0</b> 独占左下角——全栈仅 <b>31.6 MiB</b>、普通话 CER 仅 <b>0.79%</b>（上代 <b>v3.0.0</b> 并列标在 0.99%）。") + '</p></div>'
        + fig(L("Full-Stack Size vs Mandarin CER + Three-Generation Trajectory (13 Systems)",
                "13 系统全栈体积 vs 普通话 CER 与三代演进轨迹"),
              pub_img("fig_horizontal.png",
                      L("2D scatter plot of full-stack size vs Mandarin CER across 13 systems with zoom inset",
                        "13 系统全栈体积 vs 普通话 CER 二维散点图及放大子图")),
              L("The upper-left inset zooms into our full trajectory: v1.0 (908 MiB) → v1.2.1 (375 MiB) "
                "→ v2.0 (16.7 MiB pure Rust) → v3.0 (0.99%) → ShuoTTS v3.1.0 (31.6 MiB, 0.79% CER).",
                "左上子图放大展示了完整轨迹：v1.0（908 MiB）→ v1.2.1（375 MiB）→ v2.0（16.7 MiB 纯 Rust）→ v3.0（0.99%）→ ShuoTTS v3.1.0（31.6 MiB，0.79%）。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="frontend">' + L("3. Diagnostic split: core speech quality vs number formatting",
                                 "3. 诊断拆分：赢在数字格式，还是纯正文也排第一？") + '</h2>'
        '<div class="prose">'
        '<p>' + L(
            "A fair skeptic asks: <i>\"Did ShuoTTS v3.1 only win because it normalized dates and currency?\"</i> "
            "Split the 200 Mandarin sentences into <b>156 ordinary core sentences</b> and <b>44 formatting "
            "sentences</b>, and both halves give the same answer:",
            "内行一定会问：<i>「ShuoTTS v3.1 拿第一，是不是只占了数字日期规范化的便宜？纯正文到底行不行？」</i>"
            "把 200 句普通话拆成 <b>156 句纯正文</b> 和 <b>44 句数字/日期/金额</b>，两半结果一样明确：") + '</p>'
        '</div>'
        + fig(L("156 Core Sentences vs 44 Formatting Sentences Across 13 Systems",
                "13 系统诊断拆分：156 句纯正文 vs 44 句数字与符号"),
              pub_img("fig_core_vs_frontend.png",
                      L("Core acoustic CER vs front-end formatting CER across 13 TTS systems",
                        "13 系统核心声学 CER 对比前端格式 CER")),
              L("<b>ShuoTTS v3.1.0 ranks #1 on BOTH halves:</b> <b>0.88%</b> on ordinary core text (ahead of "
                "Kokoro-82M 1.13%, Qwen3-0.6B 1.32%, VoxCPM1.5 1.35%, F5-TTS 1.54%, Qwen3-1.7B 1.69%, CosyVoice2 1.90%) "
                "and <b>0.45%</b> on formatting (vs 2.71%–51.40% for large models).",
                "<b>两半都是第 1：</b>156 句纯正文仅 <b>0.88%</b>（超过 Kokoro-82M 1.13%、Qwen3-0.6B 1.32%、VoxCPM1.5 1.35%、"
                "F5-TTS 1.54%、Qwen3-1.7B 1.69% 和 CosyVoice2 1.90%）；44 句格式句更压到 <b>0.45%</b>（大模型普遍在 2.71%–51.40%）。"))
        + fig(L("Interactive Core vs Formatting Bars", "交互式正文 vs 格式拆分图"),
              '<div class="chart" data-chart="frontend"></div>',
              L("Live mirror of <code>zh_slices</code> from <code>table.json</code>.",
                "与 <code>table.json</code> 中 <code>zh_slices</code> 完全一致的交互条图。"),
              table_html=data_table(L("system", "系统"), L("core CER (156) / front (44)", "纯正文 / 格式句"), [
                  (s["name"], "%.2f %% / %.2f %%" % (s["zh_core_cer"], s["zh_front_cer"])) for s in systems]))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="size">' + L("4. True full-stack footprint &amp; memory (RAM + VRAM)",
                             "4. 真实全栈堆积体积与内存/显存") + '</h2>'
        '<div class="prose"><p>' + L(
            "Every stacked bar below is linear and proportional to exact bytes in <code>sizes.json</code>. "
            "ShuoTTS v3.1.0 puts <b>94.7%</b> into model weights (<b>45–206&times;</b> smaller disk and "
            "<b>55–97&times;</b> less RAM+VRAM than 0.35B–1.9B baselines).",
            "下面每根堆积柱都按 <code>sizes.json</code> 精确字节线性绘制。ShuoTTS v3.1.0 有 <b>94.7%</b> 是纯模型本体，"
            "全栈磁盘小 <b>45–206 倍</b>，内存+显存低 <b>55–97 倍</b>。") + '</p></div>'
        + fig(L("Full-Stack Disk Breakdown &amp; Peak Memory (RAM + VRAM, 13 Systems)",
                "13 系统全栈堆积磁盘开销与峰值内存（RAM + 显存）"),
              pub_img("fig_footprint.png",
                      L("Stacked disk footprint and peak memory across all 13 TTS systems",
                        "13 套语音合成系统的堆积磁盘体积与峰值内存显存对比")),
              L("Large-model disk is a conservative lower bound (excluding ~2–3 GiB of nvidia-cuda-* wheels).",
                "大模型磁盘为保守下界（未计入约 2–3 GiB 的 nvidia-cuda-* 运行时库）。"))
        + fig(L("Interactive 3-Segment Stacked Disk Footprint", "交互式三段堆积磁盘图"),
              '<div class="chart" data-chart="sizes"></div>',
              L("Dark = model weights, mid-gray = external front-end/dicts/BERT, light-gray = runtime/Python/PyTorch.",
                "深色 = 模型本体，中灰 = 外置词典/BERT，浅灰 = 推理引擎/Python/PyTorch。"),
              table_html=fold(table([L("system", "系统"), L("params", "参数量"),
                                     L("weights", "权重"), L("full stack", "全栈磁盘"),
                                     L("peak RSS", "主机内存"), L("speed", "单流速度")], [
                  ([esc(s["name"]),
                    "%.2f M" % s["params_m"],
                    "%.1f MiB" % s["weights_mib"],
                    "%.1f MiB" % s["install_mib"],
                    "%d MB" % round(s["rss_mb"]),
                    "%.2f&times;" % s["rtf"] if s["rtf"] < 2 else "%.1f&times;" % s["rtf"]],
                   "ours" if s["id"] in ("v31_native", "v25_native", "v2_native", "ours") else "") for s in systems],
                  numeric=(1, 2, 3, 4, 5))))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="where">' + L("5. Per-category heatmaps across all 13 systems",
                              "5. 按句型细拆的热力图（全 13 系统）") + '</h2>'
        '<div class="prose"><p>' + L(
            "Averages hide failure modes. Read horizontally to see which specific sentence types (erhua, "
            "polyphones, numbers, dense English tech terms) trip each system:",
            "平均分会盖住短板。横着看每一行，就能看出儿化、多音字、数字、密集技术词分别绊倒了谁：") + '</p></div>'
        + fig(L("Mandarin by category (CER, % — 13 systems)", "普通话按句型拆分（CER，% · 全 13 系统）"),
              heat_table(systems, "zh"),
              L("Look at <b>short phrases</b> (0.00%), <b>tolerant symbols</b> (0.35%), <b>news</b> (0.43%), "
                "<b>numbers</b> (0.49%), and <b>polyphones</b> (1.21%, down from 2.23% in v3.0).",
                "重点看<b>短句</b>（0.00%）、<b>容错符号</b>（0.35%）、<b>新闻</b>（0.43%）、<b>数字</b>（0.49%）与<b>多音字</b>（1.21%，较 v3.0 的 2.23% 几乎腰斩）。"),
              kicker=t("table"))
        + fig(L("Code-switch by category (CER, % — 13 systems)", "中英混读按句型拆分（CER，% · 全 13 系统）"),
              heat_table(systems, "cs"),
              L("Strong on single- and multi-term sentences (<code>cs1</code> 2.27%, <code>cs3</code> 1.88%) with #1 English recall (92.6%).",
                "单/多英文词混读稳健（<code>cs1</code> 2.27%、<code>cs3</code> 1.88%），英文词召回 92.6% 位列 13 系统第 1。Piper 无混读音色。"),
              kicker=t("table"))
        + fig(L("English by category (WER, % — 13 systems)", "纯英文按句型拆分（WER，% · 全 13 系统）"),
              heat_table(systems, "en"),
              L("Big v3.1 improvement: <b>0.00%</b> on questions and quotes, and <code>number_spelled</code> plunged from 6.00% → <b>1.00%</b> (cutting total EN WER 0.78% → <b>0.54%</b>).",
                "v3.1 明显进步：疑问句与引语稳在 <b>0.00%</b>，拼读数字（<code>number_spelled</code>）从 6.00% 骤降至 <b>1.00%</b>（总英文 WER 0.78% → <b>0.54%</b>）。"),
              kicker=t("table"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="worked">' + L("6. How CER counts — plus exact run manifest &amp; v1.2 continuity",
                               "6. CER 怎么算出来的——以及完整配置清单与历史 v1.2 档案") + '</h2>'
        '<div class="prose"><p>' + L(
            "These two verbatim utterances from our committed JSONL are recomputed live at build time so you "
            "can verify exactly how character edits and English-word recall work:",
            "下面两句直接取自己提交的 JSONL，在生成本页时现算复核：") + '</p></div>'
        + fig(L("Two real sentences, counted character by character", "两句真样本，逐字核对"),
              worked_body,
              L("Recomputed from <code>release/benchmarks/results/ours.jsonl</code> at build time; any mismatch fails CI.",
                "构建时从 <code>ours.jsonl</code> 现算，误差一位都会让 CI 报错。"))
        + table([L("system", "系统"), L("what actually ran", "实际运行配置"),
                 L("licence", "许可证"), L("deterministic", "确定性")], [
            ([esc(s["name"]) + ('<span class="sub">' + L("this project", "本项目") + '</span>'
                                if s["id"] in ("v31_native", "v25_native", "v2_native", "ours") else ""),
              esc(_artifact(s)), esc(_licence(s)),
              L("yes", "是") if s["deterministic"] else L("no", "否")],
             "ours" if s["id"] in ("v31_native", "v25_native", "v2_native", "ours") else "") for s in systems])
        + fig(L("Historical Lineage: Legacy v1.2 / v2.0 (7.885M) vs Kokoro-82M Teacher (Held-Out 600)",
                "历史档案：旧版 v1.2 / v2.0（7.885M）对比 Kokoro-82M 教师（600 句留出集）"),
              '<div class="chart" data-chart="eval600"></div>',
              L("Kept for continuity with our earlier Paradee-zh 8M line. ShuoTTS v3.0.0 replaced both Kokoro and the 8M backbone.",
                "保留作为早期 Paradee-zh 8M 路线的历史对照。ShuoTTS v3.0.0 已彻底替换 Kokoro 教师与 8M 主干。"),
              table_html=fold(table([L("metric", "指标"), L("legacy 8M", "历史 8M"),
                                     L("Kokoro-82M", "Kokoro 教师"), L("better", "方向")], [
                  ([esc(loc(m[0])) + '<span class="sub">' + esc(loc(m[5])) + '</span>',
                    fmt_eval(m[1], m[3]), ("-" if m[2] is None else fmt_eval(m[2], m[3])),
                    L("lower", "越低越好") if m[4] == "lower" else L("higher", "越高越好")],
                   "ours" if i == 0 else "")
                  for i, m in enumerate(FACTS["eval600"])], numeric=(1, 2))))
        + '</section>'

        + check([
            (L("Did ShuoTTS v3.1.0 only beat large models on numbers/dates, or on ordinary Mandarin too?",
               "ShuoTTS v3.1.0 只是赢在数字日期，还是纯正文普通话也排第一？"),
             L("Both: 0.88% CER on the 156 ordinary core sentences (#1 of 13) and 0.45% on the 44 formatting sentences.",
               "两半都是第 1：156 句纯正文 0.88%（13 系统第 1），44 句格式句 0.45%。")),
            (L("Where do 0.35B–1.9B large models still clearly beat ShuoTTS v3.1.0?",
               "0.35B–1.9B 大模型在哪些地方仍明显领先？"),
             L("Pure English WER (0.31–0.39% vs 0.54%), VoxCPM1.5 CS CER (2.73% vs 2.79%), zero-shot voice cloning, multi-speaker voices, and emotional control.",
               "纯英文 WER（0.31–0.39% vs 0.54%）、VoxCPM1.5 混读 CER（2.73% vs 2.79%）、零样本音色克隆、多说话人与情感控制。")),
        ])
    )
    return page_layout(body, blob), ""


# ===========================================================================
# CHAPTER 5 — EVOLUTION & LINEAGE (journey.html)
# ===========================================================================
def _layers_svg(active):
    rows = [
        ("front end", L("FRONT END", "读音前端"),
         L("v1–v2: external dict / PG2P  ·  v3.1: embedded 1.99M pure-neural NeuralG2P v3.1",
           "v1–v2：外置词典 / PG2P · v3.1：内嵌 1.99M 纯神经多音字+儿化前端")),
        ("weights", L("ACOUSTIC + VOCODER", "声学主干与声码器"),
         L("v1–v2: 8M Kokoro student  ·  v3.1: S3-v3 4-step DiT + MIT Vocos-24kHz",
           "v1–v2：8M Kokoro 学生 · v3.1：S3-v3 4 步流匹配 DiT + MIT Vocos-24kHz")),
        ("runtime", L("RUNTIME ENGINE", "推理运行时"),
         L("v1: Python + ORT  ·  v2–v3.1: zero-dep pure Rust (42.7x 1T / 7.24x WASM)",
           "v1：Python + ORT · v2–v3.1：零依赖纯 Rust（42.7× 单核 / 7.24× 浏览器 WASM）")),
    ]
    s = ['<svg class="diagram" viewBox="0 0 560 172" width="100%" role="img" aria-label="'
         + esc(L("Three layers a release can change: front end, acoustic and vocoder weights, and runtime",
                 "一次发布可能改动的三层：读音前端、声学与声码器权重、推理运行时")) + '">']
    for i, (key, name, sub) in enumerate(rows):
        y = 6 + i * 54
        if active == "all" or key == active:
            box = 'style="fill:var(--accent-soft);stroke:var(--accent)" stroke-opacity="0.7"'
            ink = 'style="fill:var(--accent-ink)"'
        else:
            box = 'fill="currentColor" fill-opacity="0.04" stroke="currentColor" stroke-opacity="0.18"'
            ink = 'fill="currentColor" fill-opacity="0.55"'
        s.append('<rect x="1" y="%d" width="558" height="44" rx="8" stroke-width="1.1" %s/>' % (y, box))
        s.append('<text x="16" y="%d" font-size="12.5" font-weight="600" letter-spacing="0.8" %s>%s</text>'
                 % (y + 19, ink, esc(name)))
        s.append('<text x="16" y="%d" font-size="10.8" fill="currentColor" fill-opacity="0.64">%s</text>'
                 % (y + 35, esc(sub)))
    s.append('</svg>')
    return "".join(s)


def page_journey():
    reset_figs()
    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">' + flow_dots() + ' ' + L("Chapter 05 · Evolution &amp; Brand Identity", "第五章 · 历史沿革与品牌视觉") + '</div>'
        '<h1>' + L("From Paradee-zh v1.0 to ShuoTTS v3.1", "从 Paradee-zh v1.0 到 ShuoTTS v3.1") + '</h1>'
        '<p class="lede">' + L(
            "ShuoTTS grew step by step across three generations and eight releases. Each generation replaced "
            "a bottleneck — until v3.0.0 graduated into its own name, and v3.1.0 polished pure-neural front-end, "
            "rhythm/erhua acoustics, and lossless kernels.",
            "ShuoTTS 不是一步跳出来的。三代架构、八次发布，每一代都只盯着当时最大的瓶颈换零件——"
            "在 v3.0.0 彻底脱钩并更名为 ShuoTTS 后，v3.1.0 又完成了纯神经前端、韵律儿化与全端内核提速。") + '</p>'
        '</div>'
    )

    items = []
    for v in FACTS["versions"]:
        caveat = loc(v["caveat"])
        items.append(
            '<div class="tl-item"><div class="tl-when">' + esc(v["date"]) + '</div>'
            '<div class="tl-what"><h4><span class="ver">v' + esc(v["version"]) + '</span>'
            + esc(loc(v["title"])) + '</h4><p>' + esc(loc(v["what"])) + '</p>'
            + '<div class="delta"><b>' + esc(loc(v["delta"])) + '</b>'
            + ('<br><span>' + esc(caveat) + '</span>' if caveat else '') + '</div></div></div>')

    versions = stepper([
        (L("Gen 1 · v1.0.0–v1.1.0 (Paradee-zh): 8M Kokoro Distillation",
           "第一代 · v1.0.0–v1.1.0（Paradee-zh）：跑通 8M Kokoro 蒸馏"),
         '<p>' + L("Distilled Kokoro-82M-v1.1-zh onto Sahil Mahendrakar's 8M Paradee architecture (8.46 MB "
                   "int8 ONNX), then swapped the Mandarin voice from zf_002 to zf_023 after blind listening.",
                   "基于 Sahil Mahendrakar 的 8M Paradee 架构蒸馏 Kokoro-82M-v1.1-zh（8.46 MB ONNX），"
                   "随后根据盲听把普通话音色从 zf_002 换成 zf_023。") + '</p>' + _layers_svg("weights")),
        (L("Gen 1 · v1.1.1: B1 Reading Layer (Zero Weight Bytes Changed)",
           "第一代 · v1.1.1：B1 读音层（权重零改动）"),
         '<p>' + L("Fixed Mandarin tone sandhi and polyphones in the front end alone — lifting word-reading "
                   "accuracy from <b>76.89% → 95.15%</b> on 515 attributable cases.",
                   "只在前端修变调与多音字，权重一个字节没改，515 条可归属读音准确率从 <b>76.89% 升到 95.15%</b>。") + '</p>' + _layers_svg("front end")),
        (L("Gen 1 · v1.2.0: Third-Tone Contour Fix",
           "第一代 · v1.2.0：修三声轮廓"),
         '<p>' + L("Retrained the text side with onset-weighted F0 loss — slashing Tone 3 → Tone 4 misreadings "
                   "from <b>17.90% → 5.79%</b> (audio check 2.28% → 0.97%).",
                   "只重训文本端并给起音帧加权，把三声误读成四声的比例从 <b>17.90% 降到 5.79%</b>（音频侧 2.28% → 0.97%）。") + '</p>' + _layers_svg("weights")),
        (L("Gen 1 · v1.2.1: Slimmed Python Runtime (908 → 374.7 MiB)",
           "第一代 · v1.2.1：Python 运行时瘦身（908 → 374.7 MiB）"),
         '<p>' + L("Dropped PyTorch from inference, lazy-loaded the English front end (Mandarin RSS 953 → 567 MB), "
                   "and trimmed segment dead air (810 → 150 ms).",
                   "推理去掉 PyTorch、英文前端改为按需加载（纯中文内存 953 → 567 MB）、把段间死气从 810 ms 裁到 150 ms。") + '</p>' + _layers_svg("runtime")),
        (L("Gen 2 · v2.0.0 (Paradee-zh): Zero-Dependency Pure-Rust Engine (16.7 MiB)",
           "第二代 · v2.0.0（Paradee-zh）：纯 Rust 原生引擎（16.7 MiB）"),
         '<p>' + L("Kept the exact v1.2 8M weights and replaced Python, ONNX Runtime, spaCy, and espeak-ng with "
                   "5 pure-Rust crates — shrinking disk <b>22.4&times;</b> (374.7 → 16.7 MiB) and RAM <b>16.1&times;</b> "
                   "(1,570 → 98 MB) at <b>76.6&times;</b> 1T.",
                   "沿用 v1.2 的 8M 权重，用 5 个纯 Rust Crate 彻底换掉 Python、ONNX Runtime、spaCy 和 espeak-ng——"
                   "磁盘缩小 <b>22.4 倍</b>，内存降 <b>16.1 倍</b>，单核跑到 <b>76.6&times;</b>，零 GPL。") + '</p>' + _layers_svg("runtime")),
        (L("Gen 3 · v3.0.0 (ShuoTTS): All Three Layers Rebuilt Inside One 29.9 MiB File",
           "第三代 · v3.0.0（ShuoTTS）：三层全换，封进单个 29.9 MiB 文件"),
         '<p>' + L("Replaced Kokoro with <b>Qwen3-TTS-1.7B V7c</b>, replaced external dictionaries with embedded "
                   "neural <b>g2pO</b>, replaced 8M Paradee with 4-step <b>Flow-Matching DiT</b>, and replaced vhead "
                   "with <b>MIT Vocos-24kHz</b> inside one <b>29.94 MiB</b> file + <b>986 KB Chrome WASM</b>.",
                   "教师换 <b>Qwen3-TTS-1.7B V7c</b>，前端换内嵌神经 <b>g2pO</b>，声学换 4 步<b>流匹配 DiT</b>，"
                   "声码换 <b>MIT Vocos-24kHz</b>，全部放进 <b>29.94 MiB</b> 单文件，并编译出 <b>986 KB 浏览器 WASM</b>。") + '</p>' + _layers_svg("all")),
    ], caption=L("A version number only says something changed; this stepper shows which layer actually moved.",
                 "版本号只告诉你变了，这张图告诉你每一次到底换了哪一层。"))

    body = (
        '<section class="chapter">'
        '<h2 id="generations">' + L("Three generations at a glance", "三代演进总表") + '</h2>'
        + table(
            [L("Generation", "代际"), L("Name", "项目名"), L("Core Milestone", "关键变化"),
             L("Full Stack", "全栈磁盘"), L("Peak RSS", "双语内存"), L("zh CER", "普通话 CER")],
            [
                (["<b>v1.0 – v1.2.1</b>", "Paradee-zh",
                  L("Kokoro 8M distillation · zf_023 · B1 · tone-3 fix · slim Python+ONNX",
                    "Kokoro 8M 蒸馏 · zf_023 · B1 · 三声修复 · Python 瘦身"),
                  "908 → 374.7 MiB", "1,570 MB", "1.21 → 1.36%"], ""),
                (["<b>v2.0.0</b>", "Paradee-zh",
                  L("5-crate pure-Rust runtime · P8M1 + PG2P · 76.6&times; 1T · 0 GPL",
                    "5-Crate 纯 Rust 运行时 · P8M1 + PG2P · 单核 76.6&times; · 零 GPL"),
                  "<b>16.7 MiB</b>", "<b>98 MB</b>", "1.64%"], ""),
                (["<b>v3.0.0</b>", "<b>ShuoTTS</b>",
                  L("Neural g2pO + 4-step Flow-Matching DiT + MIT Vocos in 1 file + Chrome WASM",
                    "神经 g2pO + 4 步流匹配 DiT + MIT Vocos 单文件 + 浏览器 WASM"),
                  "31.6 MiB", "147 MB", "0.99%"], ""),
                (["<b>v3.1.0</b>", "<b>ShuoTTS</b>",
                  L("Pure-neural NeuralG2P v3.1 + S3-v3 prosody/erhua (12–0–12 A/B) + 42.7&times; / 7.24&times; kernels",
                    "纯神经前端 NeuralG2P v3.1 + S3-v3 韵律儿化（盲听 12–0–12）+ 42.7× / 7.24× 内核"),
                  "<b>31.6 MiB</b>", "<b>147 MB</b>", "<b>0.79%</b> (#1)"], "ours"),
            ],
            numeric=(3, 4, 5),
        )
        + '</section>'

        '<section class="chapter">'
        '<h2 id="layers">' + L("Which layer changed in each release", "每次发布动了哪一层") + '</h2>'
        + versions
        + '</section>'

        '<section class="chapter">'
        '<h2 id="timeline">' + L("All eight public deliveries", "八次公开交付时间轴") + '</h2>'
        '<div class="timeline">' + "".join(items) + '</div>'
        '</section>'

        '<section class="chapter">'
        '<h2 id="tone">' + L("Case study: how direct pitch checks fixed Tone 3",
                             "案例：为什么只看 ASR 救不了三声") + '</h2>'
        '<div class="prose"><p>' + L(
            "In v1.1, Mandarin ASR looked healthy while listeners noticed 17.90% of Tone 3 syllables collapsing "
            "into Tone 4. Measuring the pitch curve directly exposed the bug and cut it to 5.79% — the same "
            "direct-measurement habit that later caught and fixed v3.0's hollow echo.",
            "v1.1 时普通话 ASR 看起来正常，但耳朵听出 17.90% 的三声塌成了四声。直接量音高曲线把误判砍到 5.79%——"
            "后来 v3.0 定位并消除空洞回声，用的也是同一套「直接查物理声学信号」的方法。") + '</p></div>'
        + fig(L("Interactive Pitch Check: Compare Healthy Tone 3 vs Collapsed v1.1",
                "交互音高对比：正常三声 vs 塌陷成四声"),
              '<div class="chart" data-chart="tonelab"></div>',
              L("Click 'v1.1 Bug: Tone 3 → 4' above to see how flattening the low dip turns 马 into 骂.",
                "点击上方「案例：三声塌成四声」，一眼看懂抹平低谷为什么会让「马」听起来像「骂」。"))
        + fig(L("Third tone read as fourth tone: v1.1 vs v1.2", "三声误读成四声：改前 vs 改后"),
              '<div class="chart" data-chart="tone"></div>',
              L("Reading-side error dropped from 17.90% to 5.79%; audio-side check dropped from 2.28% to 0.97%.",
                "读音侧误判从 17.90% 降到 5.79%；音频侧复核从 2.28% 降到 0.97%。"),
              table_html=data_table(L("check", "测法"), L("error rate", "错误率"), [
                  (L("reading side, v1.1", "读音侧，v1.1"), "17.90 %"),
                  (L("reading side, v1.2", "读音侧，v1.2"), "5.79 %"),
                  (L("audio side, v1.1", "音频侧，v1.1"), "2.28 %"),
                  (L("audio side, v1.2", "音频侧，v1.2"), "0.97 %")]))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="brand">' + L("Visual identity: ShuoTTS · 说 (VI v1.0)", "品牌视觉系统：ShuoTTS · 说（VI v1.0）") + '</h2>'
        '<div class="prose"><p>' + L(
            "When v3.0.0 replaced the last Paradee/Kokoro weight, we designed a Swiss industrial visual identity "
            "grounded in the engineering itself: a <b>1:1 29.9 MiB acoustic module</b> contrasted against a 1000&times; "
            "mainframe rack, a restrained <code>&bull; &lt;</code> winking faceplate, and four emerald dots representing "
            "the 4-step Flow-Matching Euler trajectory.",
            "当 v3.0.0 彻底告别最后一份 Paradee / Kokoro 权重后，我们围绕工程本质建立了一套瑞士工业制图风格的视觉识别（VI v1.0）："
            "<b>1:1 比例的 29.9 MiB 声学方块</b>与千倍机房机柜并置，克制的 <code>&bull; &lt;</code> 眨眼面板，以及底部四颗翡翠圆点——"
            "直指 4 步流匹配的欧拉轨迹。") + '</p></div>'
        + fig(L("Visual Identity System Overview · Specification Sheet 01 (VI v1.0)",
                "品牌视觉识别系统总览 · 规范图版 01（VI v1.0）"),
              brand_img("vi-guidelines.jpg",
                        L("ShuoTTS · 说 Brand Identity Guidelines overview board: lockups, icon scale, VI color palette, and 4-dot Euler waveform motif",
                          "ShuoTTS · 说 品牌视觉识别总览板：标志组合、图标缩放体系、色彩系统与 4 点欧拉波形母题")),
              L("The exact same VI palette powers the README hero, the Hugging Face model card, all 10 benchmark figures, "
                "and every light/dark page of this guide. Source vector files live in <code>release/brand/</code>.",
                "同一套 VI 色彩与图形规范贯穿 GitHub README、Hugging Face 模型卡、全部 10 张评测图以及本站全部亮/暗色页面。全部矢量源文件存于 <code>release/brand/</code>。"),
              kicker=L("VI v1.0", "品牌规范"))
        + '<div class="vi-grid">'
        '<div class="vi-card">'
        '<span class="tag">' + L("01 · Isometric Module", "01 · 等轴声学模块") + '</span>'
        '<div class="vi-preview"><img src="' + up() + 'assets/brand/logo-mark.svg" alt="ShuoTTS Module Mark" width="84" height="84"></div>'
        '<h4>' + L("Single-File Cube (1:1)", "单文件方块（1:1）") + '</h4>'
        '<p>' + L("Pure-vector <code>logo-mark.svg</code> (2.0 KB): anodized Jade Teal bezel framing the self-contained 29.9 MiB binary.",
                  "纯矢量 <code>logo-mark.svg</code>（2.0 KB）：阳极氧化翡翠青边框，象征零依赖的 29.9 MiB 单文件。") + '</p>'
        '</div>'
        '<div class="vi-card">'
        '<span class="tag">' + L("02 · Icon & 4-Step Motif", "02 · 图标与 4 步母题") + '</span>'
        '<div class="vi-preview">'
        '<img src="' + up() + 'assets/brand/favicon.svg" alt="ShuoTTS Favicon 64px" width="60" height="60">'
        '<img src="' + up() + 'assets/brand/favicon.svg" alt="ShuoTTS Favicon 32px" width="32" height="32">'
        '<img src="' + up() + 'assets/brand/favicon.svg" alt="ShuoTTS Favicon 16px" width="16" height="16">'
        '</div>'
        '<h4>' + L("Crisp from 512 px to 16 px", "512 px 至 16 px 清晰可辨") + '</h4>'
        '<p>' + L("Pure-vector <code>favicon.svg</code> (969 B): four Forest Green dots encode the 4 deterministic Flow-Matching steps.",
                  "纯矢量 <code>favicon.svg</code>（969 B）：底部四颗森林绿圆点直指 4 步确定性流匹配迭代。") + '</p>'
        '</div>'
        '<div class="vi-card">'
        '<span class="tag">' + L("03 · VI Color System", "03 · VI 色彩体系") + '</span>'
        '<div class="swatch-grid">'
        '<div class="swatch"><i style="background:#0B6E61"></i><div><span>#0B6E61</span><small>Jade Teal</small></div></div>'
        '<div class="swatch"><i style="background:#197A4B"></i><div><span>#197A4B</span><small>Forest Green</small></div></div>'
        '<div class="swatch"><i style="background:#172126"></i><div><span>#172126</span><small>Slate Charcoal</small></div></div>'
        '<div class="swatch"><i style="background:#F4F4F0"></i><div><span>#F4F4F0</span><small>Drafting Paper</small></div></div>'
        '<div class="swatch"><i style="background:#0E1413"></i><div><span>#0E1413</span><small>Velvet Slate</small></div></div>'
        '<div class="swatch"><i style="background:#4DB6A4"></i><div><span>#4DB6A4</span><small>Celadon Mint</small></div></div>'
        '</div>'
        '<p>' + L("Light &amp; dark pages bind directly to these six hex tokens — zero stray blue or amber.",
                  "全站亮/暗色 CSS 变量直连这六组官方色值，图表与页面色系完全统一。") + '</p>'
        '</div>'
        '</div></section>'

        '<section class="chapter">'
        '<h2 id="beyond">' + L("Tools beyond the weight file", "除了模型文件，我们还交付了什么") + '</h2>'
        '<div class="grid three">'
        '<div class="card"><span class="tag">' + L("In Browser · 7.24x RT", "浏览器直跑 · 7.24×") + '</span>'
        '<h4>' + L("1.01 MB Pure-Rust WASM Engine", "1.01 MB 浏览器 WASM 引擎") + '</h4><p>'
        + L("Compiles straight to <code>wasm32</code> SIMD128, handling up to 10,000 characters "
            "locally inside a Web Worker with zero server calls at <b>7.24&times; RT</b> (+20.7% in v3.1).",
            "直接编译为 <code>wasm32</code> SIMD128，在浏览器里本地分段边算边播最长 10,000 字，跑出 <b>7.24× 实时</b>（v3.1 提速 +20.7%）。") + '</p></div>'
        '<div class="card"><span class="tag">' + L("Public-400 · 13 Systems", "Public-400 · 13 系统") + '</span>'
        '<h4>' + L("Reproducible Benchmark Suite", "全可复现 13 系统评测") + '</h4><p>'
        + L("400 frozen sentences, committed per-utterance JSONL, exact byte ledgers, and 10 CI-verified figures.",
            "400 句冻结句集、逐句 JSONL 存档、精确字节账本，以及 10 张由 JSON 自动生成并受 CI 校验的图表。") + '</p></div>'
        '<div class="card"><span class="tag">' + L("Zero-Dep SDKs", "零依赖接入") + '</span>'
        '<h4>' + L("CLI, C ABI &amp; Bare Python", "CLI、C 接口与纯标准库 Python") + '</h4><p>'
        + L("One <code>shuotts_v3.1.bin</code> drives the 1.68 MiB CLI, <code>libparadee_ffi</code> for "
            "C/Swift/Kotlin/Go, and <code>scripts/shuotts.py</code> on bare <code>/usr/bin/python3</code>.",
            "同一份 <code>shuotts_v3.1.bin</code> 驱动 1.68 MiB CLI、<code>libparadee_ffi</code> 以及系统自带 Python 接口。") + '</p></div>'
        '</div></section>'
    )
    return page_layout(body, blob), ""


# ===========================================================================
# CHAPTER 6 — LIMITS, v3.1 BACKLOG, TRAPS & GLOSSARY (limits.html)
# ===========================================================================
def page_limits():
    reset_figs()

    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">' + flow_dots() + ' ' + L("Chapter 06 · Limits &amp; Glossary", "第六章 · 边界与术语表") + '</div>'
        '<h1>' + L("What ShuoTTS v3.1 cannot do — and how to read metrics",
                   "ShuoTTS v3.1 的边界，以及怎么看懂这些评测数字") + '</h1>'
        '<p class="lede">' + L(
            "Six clear boundaries of v3.1.0, our v3.2.0 roadmap (Issues #5–#8), the automated metric "
            "that rewards dead air, practical FAQ, and a plain-language glossary.",
            "这里列出 v3.1.0 做不到的六件事、排进 v3.2.0 的四项演进方向（Issues #5–#8）、一个会奖励静音的自动指标陷阱、常见排错和通俗术语表。") + '</p>'
        '</div>'
    )

    terms = [
        (L("shuotts_v3.1.bin (P8M2)", "P8M2 单文件格式"),
         L("Our 29.94 MiB zero-copy binary packing pure-neural NeuralG2P v3.1, S3-v3 Flow-Matching DiT, and "
           "Vocos vocoder into one 64-byte-aligned file.",
           "我们的 29.94 MiB 单文件格式，把纯神经前端 NeuralG2P v3.1、S3-v3 流匹配声学模型和 Vocos 声码器按 64 字节对齐装在一起，直接 mmap 加载。")),
        (L("NeuralG2P v3.1", "纯神经前端 NeuralG2P v3.1"),
         L("A tiny 1.99M INT8 RoPE Conformer that reads the whole Chinese sentence in <1 ms to choose standard Mandarin "
           "polyphones and erhua without hardcoded blacklists, replacing jieba and pypinyin.",
           "一颗 1.99M INT8 小模型，不到 1 毫秒读完上下文就能同时定准普通话多音字与儿化音，彻底告别 jieba、pypinyin 和硬编码黑名单。")),
        (L("Flow Matching (DiT)", "流匹配（Flow Matching）"),
         L("A non-autoregressive way to turn noise into a spectrogram along a straight line. ShuoTTS v3.1 "
           "finishes in 4 parallel steps instead of generating one token at a time.",
           "一种非自回归生成方法，沿直线把噪声一步步修成声谱图。ShuoTTS v3.1 只需 4 步并行完成，不会像自回归那样卡住复读。")),
        (L("Harmonic-Sharp", "谐波锐化（Harmonic-Sharp）"),
         L("Extra frequency- and time-gradient loss that stops plain MSE from blurring vocal harmonics into a hollow echo.",
           "加在频域和时域梯度上的锐化损失，防止普通 MSE 把人声谐波抹平、产生空房间般的回声感。")),
        (L("Vocos-24kHz", "Vocos-24kHz 声码器"),
         L("MIT-licensed vocoder (13.53M, 13.04 MiB INT8) that predicts frequency strength and phase, then uses "
           "exact inverse FFT to synthesize clean 24 kHz audio.",
           "MIT 协议的轻量声码器，先预测每个频率的强弱与相位，再交给精确逆傅里叶变换合成干净的 24 kHz 声音。")),
        (L("Weight-Only INT8", "纯权重 INT8 量化"),
         L("Stores large weight matrices at 1 byte per number while keeping math in clean 32-bit float (~3.7&times; smaller).",
           "把大矩阵里的每个权重从 4 字节压到 1 字节存盘，运算时仍用 32 位浮点累加，体积缩小约 3.7 倍。")),
        (L("WebAssembly SIMD128", "浏览器 WASM SIMD128"),
         L("Compiles the exact same Rust engine into a 1.01 MB browser module that uses 128-bit CPU vectors "
           "to run locally at 7.24&times; real time with zero server.",
           "把同一份 Rust 代码编译成 1.01 MB 浏览器模块，借助 128 位向量指令在网页本地跑出 7.24× 实时，无需后端。")),
        (L("Text Normalisation (TN)", "文本规范化（TN）"),
         L("Deterministic rules that turn ¥1,280, Public-400, Llama-3.1-8B, or 2026-08-14 into spoken words before neural synthesis.",
           "在神经网络介入前，用确定性规则把 ¥1,280、Public-400、Llama-3.1-8B 或 2026-08-14 等格式改写成自然口语读法。")),
        (L("CER / WER & EN Recall", "CER / WER 与英文词召回"),
         L("Character or word error rate measured by local ASR (lower is better). EN recall counts what share "
           "of mixed-in English words stayed recognizable English (higher is better).",
           "用本地语音识别测出的字/词错误率（越低越好）；英文词召回统计混读里的英文术语保留了多少（越高越好）。")),
        (L("UTMOS22 vs Human MOS", "UTMOS22 与真人 MOS"),
         L("UTMOS22 is an automated score that rises just by adding silence (r=+0.977). True MOS requires "
           "human listeners; we never invent human MOS numbers.",
           "UTMOS22 是自动打分模型，在本系统上光是拉长静音就会涨分（r=+0.977）。真人 MOS 必须靠人耳盲听，我们从不虚构。")),
        (L("SI-SDR & CAM++", "SI-SDR 与 CAM++"),
         L("SI-SDR measures waveform closeness in dB (kernel optimizations hold +83.91 dB). CAM++ measures "
           "speaker voiceprint similarity (1.0 = identical speaker).",
           "SI-SDR 量两段波形有多接近（内核优化保持 +83.91 dB 无损对齐）；CAM++ 量两段音频有多像同一个人（1.0 为完全一致）。")),
        (L("Real-Time Factor (RTF)", "实时倍率（RTF）"),
         L("Seconds of audio generated per second of compute (higher is better). 42.7&times; means 1 second "
           "of CPU time produces 42.7 seconds of speech.",
           "算 1 秒能吐出多少秒音频（越高越好）。42.7× 表示单核 CPU 算 1 秒就能产出 42.7 秒声音。")),
    ]

    silence_line = " &middot; ".join("%d ms &rarr; %.4f" % (g, m) for g, m in FACTS["silence_mos"])

    body = (
        '<section class="chapter">'
        '<h2 id="nots">' + L("Six honest limits of ShuoTTS v3.1.0", "ShuoTTS v3.1.0 做不到的六件事") + '</h2>'
        '<div class="grid two">'
        '<div class="card"><span class="tag">1</span><h4>'
        + L("One fixed studio voice (V7c)", "单一固定音色（V7c）") + '</h4><p>'
        + L("No voice cloning, no multi-speaker cast, no singing, and no emotion prompts. If you need cloning "
            "or acting, pick Qwen3-TTS or VoxCPM1.5.",
            "不支持零样本克隆、多角色对话、唱歌或情绪指令。需要音色克隆或强情感表演，请选 Qwen3-TTS 或 VoxCPM1.5。") + '</p></div>'
        '<div class="card"><span class="tag">2</span><h4>'
        + L("Pure English WER trails 1B+ models", "纯英文 WER 略逊于大模型") + '</h4><p>'
        + L("Unified single-voice v3.1.0 improved English WER from 0.78% → <b>0.54%</b>, but still trails "
            "<b>0.31–0.39%</b> for large models (and 0.16% for dual-voice v2.0); VoxCPM1.5 also edges CS CER (2.73% vs 2.79%).",
            "统一单音色 v3.1.0 将纯英文 WER 从 0.78% 降至 <b>0.54%</b>，仍略逊于大模型的 <b>0.31–0.39%</b>"
            "（以及双音色 v2.0 的 0.16%）；VoxCPM1.5 在混读 CER 上也微弱领先（2.73% vs 2.79%）。") + '</p></div>'
        '<div class="card"><span class="tag">3</span><h4>'
        + L("Structured front end, not raw-text end-to-end", "依赖前端规则与注音，非纯端到端") + '</h4><p>'
        + L("Text passes through deterministic TN and pure-neural <code>NeuralG2P v3.1</code>. Numbers, erhua, and common polyphones "
            "are solid, but rare proper names or dialect slang can still miss.",
            "文本先过规范化规则与纯神经 <code>NeuralG2P v3.1</code>。数字、儿化和常见多音字非常稳，但极生僻的人名或方言俗语仍可能念偏。") + '</p></div>'
        '<div class="card"><span class="tag">4</span><h4>'
        + L("No fabricated human MOS", "不虚构真人 MOS 分") + '</h4><p>'
        + L("All listening checks are blind A/B tests (v3.1.0 vs v3.0.0: <b>12W–0L–12T</b>, p=0.00024). Automated UTMOS22 numbers are strictly relative proxies.",
            "人耳检验全部为双盲 A/B 测试（v3.1.0 vs v3.0.0 达成 <b>12 胜 0 负 12 平</b>，p=0.00024）；自动 UTMOS22 始终标明仅作相对参考。") + '</p></div>'
        '<div class="card"><span class="tag">5</span><h4>'
        + L("Long text is automatically sentence-chunked", "长文按句自动切分") + '</h4><p>'
        + L("Single clauses above ~250 phonemes leave the training length window. Both the native CLI and the "
            "browser WASM worker split long documents on punctuation (and long commas) seamlessly.",
            "单句过长会超出训练分布。原生 CLI 和浏览器 WASM 都会自动按标点与长逗号分句，再平滑拼接（浏览器支持到 10,000 字）。") + '</p></div>'
        '<div class="card"><span class="tag">6</span><h4>'
        + L("Not for safety-critical broadcasts", "不用于安全攸关播报") + '</h4><p>'
        + L("Built for apps, assistants, screen readers, and edge devices; keep human review for medical, "
            "legal, or emergency alerts.",
            "适合 App、助手、无障碍朗读和离线硬件；医疗、法律或应急广播仍需人工审核。") + '</p></div>'
        '</div>'
        '</section>'

        '<section class="chapter">'
        '<h2 id="v31">' + L("Next up: v3.2.0 roadmap (GitHub Issues #5–#8)", "下一站：v3.2.0 架构路线图（Issues #5–#8）") + '</h2>'
        '<div class="prose"><p>' + L(
            "With v3.1.0 closing the naturalness &amp; pure-neural frontend milestone (Issue #3), four high-leverage "
            "architecture tracks are queued for <b>v3.2.0</b>:",
            "随着 v3.1.0 完成听感与纯神经前端打磨（关闭 Issue #3），四条高杠杆架构路线已立项至 <b>v3.2.0</b>：") + '</p></div>'
        '<div class="grid two">'
        '<div class="card"><span class="tag">Issue #5</span><h4>'
        + L("4 → 2 step MeanFlow / Shortcut distillation", "4→2 步 MeanFlow / Shortcut 蒸馏") + '</h4><p>'
        + L("Halve DiT ODE steps from 4 to 2 — targeting <b>55–65&times;</b> 1T CPU and <b>~10&times;</b> browser WASM.",
            "把 DiT 步数从 4 步再减半至 2 步，瞄准单核 CPU <b>55–65×</b> 与浏览器 WASM <b>~10×</b> 实时。") + '</p></div>'
        '<div class="card"><span class="tag">Issue #6</span><h4>'
        + L("True chunked streaming (TTFA ≤ 80 ms)", "真·块级流式合成（TTFA ≤ 80 ms）") + '</h4><p>'
        + L("Move beyond sentence-level streaming to causal/chunked sub-sentence frames for instant voice-agent replies.",
            "从句级流式进化到子句级块流式输出，为实时语音对话 Agent 提供 80 ms 内首包响应。") + '</p></div>'
        '<div class="card"><span class="tag">Issue #7</span><h4>'
        + L("Ultra-light multi-voice expansion", "极简多说话人音色扩展") + '</h4><p>'
        + L("Add clean male/female bilingual speaker embeddings at only <b>+0.1–0.3 MiB</b> per voice inside P8M2.",
            "在 P8M2 单文件内以每音色仅 <b>+0.1–0.3 MiB</b> 的代价扩展中英双语男女声选择。") + '</p></div>'
        '<div class="card"><span class="tag">Issue #8</span><h4>'
        + L("Explicit pauses &amp; lightweight style tags", "可控停顿与轻量副语言标签") + '</h4><p>'
        + L("Add deterministic pause durations and subtle emphasis controls without sacrificing non-AR stability.",
            "在不破坏非自回归稳定性的前提下，提供显式停顿时长与轻量重音控制接口。") + '</p></div>'
        '</div>'
        '</section>'

        '<section class="chapter">'
        '<h2 id="utmos">' + L("Why we never rank models by UTMOS", "为什么我们绝不用 UTMOS 排高低") + '</h2>'
        '<div class="prose">'
        '<p>' + L(
            "When we took the exact same audio and changed <i>only</i> the length of inserted silence between "
            "sentences, UTMOS22 climbed monotonically every single time (<b>" + silence_line + "</b>; "
            "<b>r = +0.977</b>) — even though humans preferred the tighter audio!",
            "我们拿完全相同的音频，只改变句间插入的静音时长，UTMOS22 竟然随着空白越长一路涨分"
            "（<b>" + silence_line + "</b>，<b>r = +0.977</b>）——而人耳明显更喜欢紧凑的短停顿！") + '</p>'
        '<p>' + L(
            "That is why we never optimize UTMOS during training and never use it to pick winners — relying "
            "instead on ASR accuracy, spectral measurements (CPP, SI-SDR), and blind listening.",
            "所以我们不把 UTMOS 放进训练目标，也不用它判胜负，而是坚持看 ASR 可懂度、物理频谱和人耳盲听。") + '</p>'
        '</div>'
        + fig(L("UTMOS22 vs inserted pause length (monotone r = +0.977)",
                "UTMOS22 随插入静音时长变化（单调相关 r = +0.977）"),
              '<div class="chart" data-chart="silence"></div>',
              L("Same speech, only dead air changed. Trimming silence improves listening while lowering UTMOS.",
                "同一段语音只改空白长度：裁掉死气更好听，UTMOS 反而变低。"),
              table_html=data_table(L("pause", "停顿"), "UTMOS22", [
                  (str(g) + " ms", "%.4f" % m) for g, m in FACTS["silence_mos"]]))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="failure">' + L("Practical FAQ", "常见使用问答") + '</h2>'
        '<div class="qa">'
        '<details><summary>' + L("Do I need --g2p or Python for ShuoTTS v3.1.0?",
                                 "用 ShuoTTS v3.1.0 还需要 --g2p 词库或装 Python 吗？") + '</summary>'
        '<div class="a"><p>' + L(
            "No. <code>shuotts_v3.1.bin</code> embeds pure-neural <code>NeuralG2P v3.1</code>, compounds, and English PG2P "
            "inside one file. Pass only <code>--model shuotts_v3.1.bin</code> (or <code>g2p_path = NULL</code> in C).",
            "不需要。<code>shuotts_v3.1.bin</code> 已内嵌纯神经前端 <code>NeuralG2P v3.1</code>、多音词表和英文词表，"
            "只需传 <code>--model shuotts_v3.1.bin</code>（C 接口传 <code>g2p_path = NULL</code>）。") + '</p></div></details>'
        '<details><summary>' + L("How long a text can the browser WASM demo handle?",
                                 "浏览器 WASM 在线 Demo 一次能合成多长的文字？") + '</summary>'
        '<div class="a"><p>' + L(
            "Up to <b>10,000 characters</b> per run with automatic sentence chunking, live streaming playback, and a Stop "
            "button. The native CLI has no length cap.",
            "单次支持最长 <b>10,000 字</b>，后台 Worker 会自动分句、边算边播、实时显示进度并支持随时停止；本地原生 CLI 无字数上限。") + '</p></div></details>'
        '<details><summary>' + L("When should I choose Legacy v2.0.0 (16.7 MiB) instead?",
                                 "什么情况下该选旧版 v2.0.0（16.7 MiB）？") + '</summary>'
        '<div class="a"><p>' + L(
            "Pick <b>ShuoTTS v3.1.0</b> by default for best sound, 0.79% Mandarin CER, and single-file ease. "
            "Pick <b>v2.0.0</b> only on strict <code>&lt;20 MiB</code> flash or when you need <b>76.6&times;</b> 1T speed.",
            "默认首选 <b>ShuoTTS v3.1.0</b>。只有闪存硬卡在 <code>&lt;20 MiB</code> 或极端追求 <b>76.6&times;</b> 单核速度时才选 <b>v2.0.0</b>。") + '</p></div></details>'
        '<details><summary>' + L("Can I adjust speaking speed?", "可以调语速吗？") + '</summary>'
        '<div class="a"><p>' + L(
            "Yes — pass <code>--speed 1.08</code> or drag the Speed slider in the browser demo. "
            "<code>0.85–1.25</code> sounds natural.",
            "可以，传 <code>--speed 1.08</code> 或在网页 Demo 拖动语速滑块，<code>0.85–1.25</code> 内都很自然。") + '</p></div></details>'
        '</div></section>'

        '<section class="chapter">'
        '<h2 id="glossary">' + L("Plain-words glossary", "通俗术语表") + '</h2>'
        '<p class="lead-in">' + L(
            "Every technical term used in this guide, explained in one plain sentence.",
            "全站提到的技术词，用一句大白话收在这里。") + '</p>'
        '<dl class="terms">' + "".join(
            '<div><dt>' + esc(term) + '</dt><dd>' + desc + '</dd></div>' for term, desc in terms)
        + '</dl></section>'

        '<section class="chapter">'
        '<h2 id="sources">' + L("Where every number comes from", "每个数字的原始出处") + '</h2>'
        + table([L("Claim", "内容"), L("Source File in Repo", "仓库出处")], [
            ([L("13-system Public-400 accuracy, speed, memory &amp; categories",
                "13 系统 Public-400 准确率、速度、内存与分类"),
              '<span class="mono">release/benchmarks/table.json</span>, <span class="mono">BENCHMARKS.md</span>'], ""),
            ([L("Exact full-stack disk bytes", "全栈精确字节拆分"),
              '<span class="mono">release/benchmarks/sizes.json</span>'], ""),
            ([L("v3.0.0 &amp; v3.1.0 training logs, NeuralG2P v3.1, Harmonic-Sharp &amp; blind A/B",
                "v3.0.0 与 v3.1.0 训练记录、纯神经前端、消回声与盲听结果"),
              '<span class="mono">reference/research/v25-strong-teacher-exploration.md</span>, <span class="mono">v31-audit-and-plan.md</span>'], ""),
            ([L("Brand identity assets &amp; VI v1.0 specification", "品牌视觉资产与 VI v1.0 规范"),
              '<span class="mono">release/brand/README.md</span>'], ""),
            ([L("Three-generation delivery history &amp; frozen hashes", "三代交付历史与冻结哈希"),
              '<span class="mono">CHANGELOG.md</span>, <span class="mono">baseline/README.md</span>'], ""),
            ([L("UTMOS silence-monotonicity proof (r = +0.977)", "UTMOS 静音单调性实证（r = +0.977）"),
              '<span class="mono">reference/research/runtime-join-tolerance.md</span>'], ""),
        ])
        + '</section>'
    )
    return page_layout(body, blob), ""
