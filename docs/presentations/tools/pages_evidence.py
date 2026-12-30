#!/usr/bin/env python3
"""Chapters 4-6 of docs/presentations: Benchmarks, Evolution, Limits & Glossary.

ShuoTTS v3.0.0 edition — 12-system Public-400 horizontal comparison (edge CPU vs
0.35B-1.9B GPU models), 3-generation lineage (Paradee-zh v1/v2 -> ShuoTTS v3.0),
honest limits, v3.1.0 polish backlog, measurement traps, and v3.0-first glossary.

Every page is written once and rendered twice (English + zh-CN) so structure,
figure numbers, tables and numbers stay 100% identical across languages.
"""
from site_lib import (FACTS, L, loc, t, table, fig, reset_figs, plain, note, warn,
                      bench_table, esc, fmt_int, load_bench, CATEGORY_LABELS, CATEGORY_N,
                      page_layout, data_table, fold, stepper, check, char_diff,
                      tone_contour, pub_img)

SHORT = {
    "v25_native": "v3.0 P8M2", "v2_native": "v2.0 Rust", "ours": "v1.2.1",
    "kokoro82m": "Kokoro", "piper": "Piper", "melotts": "Melo", "primetts21": "Prime",
    "qwen3_17b": "Qwen3-1.7B", "qwen3_06b": "Qwen3-0.6B", "voxcpm15": "VoxCPM1.5",
    "cosyvoice2": "Cosy2", "f5tts": "F5-TTS",
}

ARTIFACT_ZH = {
    "v25_native": "ShuoTTS v3.0.0 纯 Rust 单文件 P8M2（大陆神经 g2pO + 4 步 Harmonic-Sharp DiT + MIT Vocos INT8，1 核 Accelerate）",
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
    """Colour-coded table: rows are sentence categories, columns are all 12 systems."""
    key = {"zh": "zh_by_cat", "en": "en_by_cat", "cs": "cs_by_cat"}[lang]
    order = list(CATEGORY_N[lang].keys())
    vals = []
    for s in systems:
        d = s.get(key) or {}
        for c in order:
            v = d.get(c)
            if v is not None:
                vals.append(v)
    # Cap heat scale at p90/20 so F5-TTS 55% outlier doesn't wash out normal contrast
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
        '<div class="eyebrow">' + L("Chapter 04 · 12-System Benchmarks", "第 04 章 · 12 系统横评") + '</div>'
        '<h1>' + L("How ShuoTTS v3.0 compares", "和 11 个对手正面比，结果如何") + '</h1>'
        '<p class="lede">' + L(
            "One frozen exam paper of 400 sentences taken by <b>twelve systems</b> — spanning compact "
            "edge engines on Apple M1 Pro CPU and five modern 0.35B–1.9B bilingual models on NVIDIA Tesla T4 GPU — "
            "graded by the exact same local ASR instruments. First the full visual scorecard, then the diagnostic X-ray, "
            "then honest trade-offs.",
            "一张冻结的 400 句考卷，同时交由 <b>十二套系统</b> 作答——覆盖 Apple M1 Pro CPU 端侧轻模型与 "
            "NVIDIA Tesla T4 GPU 上的五个现代 0.35B–1.9B 主流双语大模型——全部由同一套本地 ASR 仪器统一阅卷。"
            "先看完整可视化成绩单，再做核心模型 vs 前端诊断透视，最后摊开客观取舍。") + '</p>'
        '</div>'
    )

    worked_body = (
        '<p class="diff-note" style="margin:0 0 4px"><b>zh-142</b> &middot; '
        + L("polyphone, Mandarin set", "多音字，普通话集") + '</p>'
        + char_diff(
            zh_w["ref"], zh_w["hyp"],
            L("what was written", "原文"),
            L("what the ASR heard", "ASR 听到的"),
            note=L(
                "Punctuation and case are stripped before counting, so only one character differs — "
                "and both 她 and 他 are pronounced <b>t&#257;</b>. The audio is identical, yet the "
                "recogniser wrote a homophone and CER records 8.33 %. That is why CER is a spelling test "
                "for the transcriber, not an ear test.",
                "计数前会去掉标点与空格，因此只记错一字——而「她」和「他」都读 <b>t&#257;</b>。"
                "音频分毫不差，识别器写了同音字，CER 仍记为 8.33 %。这正是「CER 是听写测验而非听力测验」的直观例子。"),
            recorded=zh_w["recorded_cer"],
            source="release/benchmarks/results/ours.jsonl")
        + '<p class="diff-note" style="margin:26px 0 4px"><b>cs-058</b> &middot; '
        + L("two English terms, code-switch set", "两个英文术语，混读集") + '</p>'
        + char_diff(
            cs_w["ref"], cs_w["hyp"],
            L("what was written", "原文"),
            L("what the ASR heard", "ASR 听到的"),
            note=L(
                "Code-switched English terms are measured twice: once as characters inside CER, and once "
                "as whole words in <b>English-word recall</b> — asking how many English terms survived as "
                "recognisable English instead of turning into Mandarin homophones or vanishing.",
                "混读里的英文词会被量两遍：一遍计入 CER 字符编辑距离，另一遍算<b>英文词召回率</b>——"
                "检验混进中文里的英文术语有多少完整活了下来，而没有被吞掉或听成汉字谐音。"),
            recorded=cs_w["recorded_cer"],
            source="release/benchmarks/results/ours.jsonl",
            recall_note=L(
                "English-word recall: 2 English terms in the reference, 1 kept intact = 0.50 (matches recorded value).",
                "英文词召回：原文 2 个英文术语，转写保留 1 个 = 0.50（与记录值完全一致）。"))
    )

    body = (
        '<section class="chapter">'
        '<h2 id="scorecard">' + L("1. The 12-system Public-400 scorecard", "1. 十二系统 Public-400 可视化成绩单") + '</h2>'
        '<div class="prose">'
        '<p>' + L(
            "Every arm rendered the exact same frozen 400 held-out sentences (200 Mandarin, 100 English, "
            "100 code-switch; <code>sha256 fadc4d50&hellip;</code>) and was scored by identical local instruments "
            "(<code>Paraformer-zh</code> for Mandarin, <code>Whisper large-v3</code> for English and code-switching). "
            "Compact engines ran on <b>Apple M1 Pro CPU</b>; modern 0.35B–1.9B models ran on <b>NVIDIA Tesla T4 GPU "
            "(BS=1)</b> because 400 utterances on CPU exceed 10 hours (<code>VoxCPM1.5</code> was additionally "
            "calibrated on M1 Pro CPU at <b>0.194&times; RT / 5,016 MB RSS</b>).",
            "全部 12 个系统跑的都是同一份冻结的 400 句留出集（200 普通话 / 100 英文 / 100 混读；"
            "<code>sha256 fadc4d50&hellip;</code>），并用同一套本地仪器打分（普通话 <code>Paraformer-zh</code>，"
            "英文与混读 <code>Whisper large-v3</code>）。端侧轻模型在 <b>Apple M1 Pro CPU</b> 实测；"
            "现代 0.35B–1.9B 大模型因纯 CPU 跑完需超 10 小时故在 <b>NVIDIA Tesla T4 GPU（BS=1）</b> 实测"
            "（其中 <code>VoxCPM1.5</code> 另在同台 M1 Pro CPU 标定为 <b>0.194&times; / 5,016 MB RSS</b>）。") + '</p>'
        '</div>'
        + fig(L("Public-400 Visual Benchmark Scorecard — All 12 Systems",
                "Public-400 十二系统可视化评测成绩单"),
              pub_img("fig_benchmark_scorecard.png",
                      L("Visual benchmark scorecard across 12 TTS systems on Public-400",
                        "12 套语音合成系统在 Public-400 上的可视化评测成绩单")),
              L("<b>Headline result:</b> 28M <b>ShuoTTS v3.0.0</b> ranks <b>#1 of all 12 systems</b> on "
                "Mandarin CER (<b>0.99%</b> total / <b>0.98%</b> core), code-switch CER (<b>2.71%</b>), "
                "and code-switch EN recall (<b>92.1%</b>), running <b>21–120&times; faster on 1 CPU core</b> "
                "than 0.35B–1.9B models on a T4 GPU. <b>Honest trade-off:</b> large models lead on pure "
                "English WER (<b>0.31–0.39%</b> vs <b>0.78%</b>) and offer zero-shot voice cloning.",
                "<b>核心结论：</b>仅 28M 的 <b>ShuoTTS v3.0.0</b> 在普通话 CER（总计 <b>0.99%</b> / 核心 <b>0.98%</b>）、"
                "中英混读 CER（<b>2.71%</b>）与混读英文词召回（<b>92.1%</b>）全部位列 <b>12 系统第 1</b>，"
                "单核 CPU 速度比 0.35B–1.9B 大模型跑在 T4 GPU 上仍快 <b>21–120 倍</b>。"
                "<b>客观取舍：</b>大参数模型在纯英文 WER（<b>0.31–0.39%</b> vs <b>0.78%</b>）与零样本音色克隆上领先。"))
        + fig(L("Interactive 12-System Metric Explorer", "交互式 12 系统多指标浏览器"),
              '<div class="chart" data-chart="metrics"></div>',
              L("Switch between all ten metrics above to inspect exact rankings across all three tiers "
                "(ShuoTTS Family · Compact Edge CPU · 0.35B–1.9B T4 GPU). Every bar is rendered live from "
                "<code>release/benchmarks/table.json</code>.",
                "点击上方任意指标按钮，实时切换查看三个梯队（ShuoTTS 家族 · 端侧 CPU · 0.35B–1.9B GPU）的精确排序。"
                "每根柱子均由 <code>release/benchmarks/table.json</code> 实时绘制。"),
              table_html=fold(bench_table(systems, "zh_cer")))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="pareto">' + L("2. Pareto frontier: full-stack size vs Mandarin accuracy",
                               "2. 帕累托前沿：全栈体积 vs 普通话准确率") + '</h2>'
        '<div class="prose"><p>' + L(
            "Plotting true full-stack disk footprint (log scale) against Mandarin CER shows the three-generation "
            "arc at a glance: <b>ShuoTTS v3.0.0</b> sits alone in the optimal lower-left corner — <b>31.6 MiB</b> "
            "total and <b>0.99%</b> CER, simultaneously smaller and more accurate than every edge baseline and "
            "every 0.35B–1.9B large model.",
            "以真实全栈磁盘占用为横轴（对数刻度）、普通话 CER 为纵轴，三代演进与 12 系统格局一目了然："
            "<b>ShuoTTS v3.0.0</b> 独占左下角帕累托最优区——全栈仅 <b>31.6 MiB</b>、普通话 CER 仅 <b>0.99%</b>，"
            "同时在体积与中文准确率两项上压过全部端侧与 0.35B–1.9B 大参数对手。") + '</p></div>'
        + fig(L("Full-Stack Size vs Mandarin CER Across All 12 Systems + v1.0 → v3.0 Trajectory",
                "12 系统全栈体积 vs 普通话 CER 帕累托前沿与 v1.0 → v3.0 演进曲线"),
              pub_img("fig_horizontal.png",
                      L("2D scatter plot of full-stack size vs Mandarin CER across 12 systems with v1.0 to v3.0 zoom inset",
                        "12 系统全栈体积 vs 普通话 CER 二维散点图及 v1.0 到 v3.0 放大子图")),
              L("Inset upper-left zooms into our three-generation trajectory: v1.0 (908 MiB) → v1.2.1 (375 MiB) "
                "→ v2.0 (16.7 MiB pure Rust) → ShuoTTS v3.0.0 (31.6 MiB single file, 0.99% CER).",
                "左上角放大子图完整记录了我们的三代轨迹：v1.0（908 MiB）→ v1.2.1（375 MiB）→ v2.0（16.7 MiB 纯 Rust）"
                "→ ShuoTTS v3.0.0（31.6 MiB 单文件，0.99% CER）。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="frontend">' + L("3. Diagnostic X-ray: pure model quality vs front-end formatting",
                                 "3. 诊断透视：纯声学模型能力 vs 前端格式处理") + '</h2>'
        '<div class="prose">'
        '<p>' + L(
            "A sharp reviewer always asks: <i>\"Did ShuoTTS v3.0 only win because it normalised numbers and dates, "
            "or is its core acoustic model genuinely #1 too?\"</i> Splitting the 200 Mandarin sentences into "
            "<b>156 ordinary core sentences</b> and <b>44 formatting sentences</b> (digits, currency, dates, "
            "symbols) answers both halves cleanly:",
            "内行评审一定会追问：<i>「ShuoTTS v3.0 拿第一，是不是只靠前端把数字日期规范化了？纯声学模型到底行不行？」</i>"
            "把 200 句普通话拆成 <b>156 句纯正文</b> 与 <b>44 句数字/日期/金额/符号</b> 后，答案没有任何模糊空间：") + '</p>'
        '</div>'
        + fig(L("Diagnostic Split Across All 12 Systems: 156 Core Sentences vs 44 Formatting Sentences",
                "12 系统诊断拆分：156 句核心正文 vs 44 句数字与符号格式句"),
              pub_img("fig_core_vs_frontend.png",
                      L("Core acoustic CER vs front-end formatting CER across 12 TTS systems",
                        "12 系统核心声学 CER 对比前端格式 CER")),
              L("<b>ShuoTTS v3.0.0 wins BOTH halves:</b> <b>0.98%</b> on the 156 ordinary core sentences "
                "(beating Kokoro-82M 1.13%, Qwen3-0.6B 1.32%, VoxCPM1.5 1.35%, F5-TTS 1.54%, Qwen3-1.7B 1.69%, "
                "and CosyVoice2 1.90%) <i>and</i> <b>1.00%</b> on formatting (vs 2.71%–51.40% for large models).",
                "<b>ShuoTTS v3.0.0 在两半全都排第一：</b>156 句纯正文仅 <b>0.98%</b>（击败 Kokoro-82M 的 1.13%、"
                "Qwen3-0.6B 的 1.32%、VoxCPM1.5 的 1.35%、F5-TTS 的 1.54%、Qwen3-1.7B 的 1.69% 与 CosyVoice2 的 1.90%），"
                "44 句数字格式句也稳在 <b>1.00%</b>（大模型普遍在 2.71%–51.40%）。"))
        + fig(L("Interactive Core vs Formatting Breakdown", "交互式核心 vs 前端拆分条图"),
              '<div class="chart" data-chart="frontend"></div>',
              L("Interactive mirror of the exact <code>zh_slices</code> values from <code>table.json</code>.",
                "与 <code>table.json</code> 中 <code>zh_slices</code> 逐字节一致的交互式条图。"),
              table_html=data_table(L("system", "系统"), L("core CER (156) / front (44)", "核心 CER / 格式 CER"), [
                  (s["name"], "%.2f %% / %.2f %%" % (s["zh_core_cer"], s["zh_front_cer"])) for s in systems]))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="size">' + L("4. True full-stack footprint &amp; peak memory (RAM + VRAM)",
                             "4. 真实全栈体积（堆积柱状）与峰值内存/显存") + '</h2>'
        '<div class="prose"><p>' + L(
            "Every stacked bar below is strictly linear and proportional to exact bytes in "
            "<code>release/benchmarks/sizes.json</code>. Notice how ShuoTTS v3.0.0 puts <b>94.8%</b> into "
            "pure model weights (29.9 MiB model + 1.6 MiB CLI + 0 dicts), achieving <b>45–206&times; smaller "
            "full-stack disk</b> and <b>55–97&times; lower RAM + VRAM</b> than modern 0.35B–1.9B models.",
            "下方所有堆积柱均严格按 <code>release/benchmarks/sizes.json</code> 精确字节线性绘制。"
            "ShuoTTS v3.0.0 将 <b>94.8%</b> 空间用于纯模型本体（29.9 MiB 模型 + 1.6 MiB CLI + 0 词典），"
            "全栈磁盘比对手小 <b>45–206 倍</b>，峰值内存+显存比 0.35B–1.9B 大模型低 <b>55–97 倍</b>。") + '</p></div>'
        + fig(L("Full-Stack Footprint &amp; Peak Memory (RAM + VRAM) Across All 12 Systems",
                "12 系统全栈堆积磁盘开销与峰值内存（RAM + 显存）"),
              pub_img("fig_footprint.png",
                      L("Stacked disk footprint and peak memory across all 12 TTS systems",
                        "12 套语音合成系统的堆积磁盘体积与峰值内存显存对比")),
              L("Large-model disk is a conservative lower bound (weights + core Python packages, excluding "
                "~2–3 GiB of nvidia-cuda-* wheels).",
                "大参数模型磁盘为保守下界（仅计权重与核心 Python 包，未计入约 2–3 GiB 的 nvidia-cuda-* 运行时库）。"))
        + fig(L("Interactive 3-Segment Stacked Disk Footprint", "交互式三段堆积全栈磁盘图"),
              '<div class="chart" data-chart="sizes"></div>',
              L("Dark = model weights, mid-gray = external front-end/dicts/BERT, light-gray = engine/Python/PyTorch.",
                "深色 = 模型本体，中灰 = 外置前端/词典/BERT，浅灰 = 推理引擎/Python/PyTorch 开销。"),
              table_html=fold(table([L("system", "系统"), L("params", "参数量"),
                                     L("weights", "权重"), L("full stack", "全栈磁盘"),
                                     L("peak RSS", "主机内存"), L("speed", "单流速度")], [
                  ([esc(s["name"]),
                    "%.2f M" % s["params_m"],
                    "%.1f MiB" % s["weights_mib"],
                    "%.1f MiB" % s["install_mib"],
                    "%d MB" % round(s["rss_mb"]),
                    "%.2f&times;" % s["rtf"] if s["rtf"] < 2 else "%.1f&times;" % s["rtf"]],
                   "ours" if s["id"] in ("v25_native", "v2_native", "ours") else "") for s in systems],
                  numeric=(1, 2, 3, 4, 5))))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="where">' + L("5. Per-category heatmaps across all 12 systems",
                              "5. 按句型分类热力图（全 12 系统）") + '</h2>'
        '<div class="prose"><p>' + L(
            "Averages hide failure patterns. Read each row horizontally to see which specific sentence types "
            "(Beijing erhua, polyphones, numbers, dense English tech terms) trip each engine:",
            "总均值会掩盖短板形状。请横着读每一行，看每种特定句型（北京儿化、多音字、数字金额、密集英文技术词）"
            "到底绊倒了哪个系统：") + '</p></div>'
        + fig(L("Mandarin by category (CER, % — 12 systems)", "普通话按类别拆分（CER，% · 全 12 系统）"),
              heat_table(systems, "zh"),
              L("Look at <b>erhua</b> (2.69% for ShuoTTS v3.0 vs 10.04% in legacy v2.0 and 4.54–7.61% in large models), "
                "<b>short phrases</b> (0.00%), <b>news</b> (0.34%), and <b>numbers</b> (0.50% vs 2.22–55.36% in large models).",
                "重点看<b>儿化</b>（ShuoTTS v3.0 压至 2.69%，较历史 v2.0 的 10.04% 暴降，且优于大模型的 4.54–7.61%）、"
                "<b>短句</b>（0.00%）、<b>新闻</b>（0.34%）与<b>数字</b>（0.50% 对比大模型的 2.22–55.36%）。"),
              kicker=t("table"))
        + fig(L("Code-switch by category (CER, % — 12 systems)", "中英混读按类别拆分（CER，% · 全 12 系统）"),
              heat_table(systems, "cs"),
              L("ShuoTTS v3.0.0 excels especially on multi-term sentences (<code>cs3</code> 1.32%) and dense "
                "technical jargon (<code>cs_term</code> 4.43% vs 5.03–13.91% on large models). Piper has no CS voice.",
                "ShuoTTS v3.0.0 在多英文词混读（<code>cs3</code> 1.32%）与密集技术术语（<code>cs_term</code> 4.43%，"
                "对比大模型的 5.03–13.91%）上优势显著。Piper 无混读音色。"),
              kicker=t("table"))
        + fig(L("English by category (WER, % — 12 systems)", "纯英文按类别拆分（WER，% · 全 12 系统）"),
              heat_table(systems, "en"),
              L("Honest diagnostic: on pure English, ShuoTTS v3.0.0 gets <b>0.00%</b> on questions and quotes, "
                "and almost its entire 0.78% WER comes from <code>number_spelled</code> (6.00% on 10 sentences) — "
                "a clear, actionable target for v3.1.0.",
                "诚实诊断：纯英文里 ShuoTTS v3.0.0 在疑问句与引语上都是 <b>0.00%</b>，整体 0.78% WER 几乎全部来自 "
                "<code>number_spelled</code>（10 句拼读数字 6.00%）——这是 v3.1.0 非常明确的可修项。"),
              kicker=t("table"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="worked">' + L("6. How CER actually counts — plus exact run manifest &amp; historical v1.2 continuity",
                               "6. 错误率到底怎么数——以及完整运行清单与历史 v1.2 对照") + '</h2>'
        '<div class="prose"><p>' + L(
            "An ASR error rate is a dictation test, not a human listening panel. These two verbatim sentences "
            "from our committed JSONL illustrate how character edits and English-word recall are computed at build time:",
            "基于 ASR 的错误率本质上是一场听写测验，而不是真人主观打分。下面两句直接取自已提交 JSONL 的真实样本，"
            "在构建本站时现算复核：") + '</p></div>'
        + fig(L("Two real sentences, counted character by character", "两句真样本，逐字数一遍"),
              worked_body,
              L("Recomputed from <code>release/benchmarks/results/ours.jsonl</code> at build time; any mismatch fails CI.",
                "构建时从 <code>release/benchmarks/results/ours.jsonl</code> 实时重算，哪怕小数点差一位都会让 CI 报错。"))
        + table([L("system", "系统"), L("what actually ran", "实际运行配置"),
                 L("licence", "许可证"), L("deterministic", "确定性")], [
            ([esc(s["name"]) + ('<span class="sub">' + L("this project", "本项目") + '</span>'
                                if s["id"] in ("v25_native", "v2_native", "ours") else ""),
              esc(_artifact(s)), esc(_licence(s)),
              L("yes", "是") if s["deterministic"] else L("no", "否")],
             "ours" if s["id"] in ("v25_native", "v2_native", "ours") else "") for s in systems])
        + fig(L("Historical Lineage: Legacy v1.2 / v2.0 (7.885M) vs Kokoro-82M Teacher (Held-Out 600)",
                "历史血缘档案：旧版 v1.2 / v2.0（7.885M）对比 Kokoro-82M 教师（600 句留出集）"),
              '<div class="chart" data-chart="eval600"></div>',
              L("Preserved for historical continuity of our earlier Paradee-zh 8M lineage (200 zh / 200 en / 200 cs). "
                "ShuoTTS v3.0.0 replaced both Kokoro and the 8M backbone entirely.",
                "保留作为早期 Paradee-zh 8M 路线（200 中 / 200 英 / 200 混读）的历史档案。ShuoTTS v3.0.0 已彻底替换 "
                "Kokoro 教师与 8M 声学主干。"),
              table_html=fold(table([L("metric", "指标"), L("legacy 8M", "历史 8M"),
                                     L("Kokoro-82M", "Kokoro 教师"), L("better", "方向")], [
                  ([esc(loc(m[0])) + '<span class="sub">' + esc(loc(m[5])) + '</span>',
                    fmt_eval(m[1], m[3]), ("-" if m[2] is None else fmt_eval(m[2], m[3])),
                    L("lower", "越低越好") if m[4] == "lower" else L("higher", "越高越好")],
                   "ours" if i == 0 else "")
                  for i, m in enumerate(FACTS["eval600"])], numeric=(1, 2))))
        + '</section>'

        + check([
            (L("Does ShuoTTS v3.0.0 only beat 0.35B–1.9B models on numbers/dates, or on ordinary core Mandarin too?",
               "ShuoTTS v3.0.0 只是在数字日期上赢了 0.35B–1.9B 大模型，还是纯正文普通话也排第一？"),
             L("Both. On the 156 ordinary Mandarin core sentences (zero formatting tricks), ShuoTTS v3.0.0 scores "
               "0.98% CER — #1 of all 12 systems, ahead of Kokoro-82M (1.13%), Qwen3-0.6B (1.32%), VoxCPM1.5 (1.35%), "
               "F5-TTS (1.54%), Qwen3-1.7B (1.69%), and CosyVoice2 (1.90%).",
               "两半全赢。在不含数字格式干扰的 156 句纯正文普通话上，ShuoTTS v3.0.0 仅 0.98% CER——位列全部 12 系统第 1，"
               "领先 Kokoro-82M（1.13%）、Qwen3-0.6B（1.32%）、VoxCPM1.5（1.35%）、F5-TTS（1.54%）、Qwen3-1.7B（1.69%）与 CosyVoice2（1.90%）。")),
            (L("Where do 0.35B–1.9B large models clearly outperform ShuoTTS v3.0.0?",
               "0.35B–1.9B 大参数模型在哪些方面明显强于 ShuoTTS v3.0.0？"),
             L("Pure English WER (0.31–0.39% vs 0.78%, largely from 10 spelled-number sentences in v3.0), plus "
               "zero-shot voice cloning, multi-speaker dialogue, and emotional/expressive control.",
               "纯英文 WER（0.31–0.39% vs 0.78%，v3.0 误差主要集中在 10 句拼读数字），以及零样本音色克隆、多说话人与情感控制。")),
            (L("Why were the 5 large models benchmarked on an NVIDIA T4 GPU instead of Apple M1 Pro CPU?",
               "为什么 5 个大模型是在 NVIDIA T4 GPU 而不是 Apple M1 Pro CPU 上跑的？"),
             L("Because rendering 400 sentences on CPU takes over 10 hours for 0.6B–1.9B models. We also calibrated "
               "VoxCPM1.5 directly on M1 Pro CPU: 0.194x RT / 5,016 MB RSS — 204x slower than ShuoTTS v3.0.0 on the same CPU.",
               "因为 0.6B–1.9B 模型在纯 CPU 上跑完 400 句需超 10 小时。我们在同台 M1 Pro CPU 实测标定了 VoxCPM1.5："
               "仅 0.194× 实时、占 5,016 MB 内存——比同 CPU 上的 ShuoTTS v3.0.0 慢 204 倍。")),
        ])
    )
    return page_layout(body, blob), ""


# ===========================================================================
# CHAPTER 5 — EVOLUTION & LINEAGE (journey.html)
# ===========================================================================
def _layers_svg(active):
    """Three layers a release can touch: Front End, Acoustic+Vocoder Weights, Runtime."""
    rows = [
        ("front end", L("FRONT END", "读音前端"),
         L("v1–v2: external dict / PG2P  ·  v3.0: embedded 1.99M Mainland g2pO",
           "v1–v2：外置词典 / PG2P · v3.0：内嵌 1.99M 大陆神经前端 g2pO")),
        ("weights", L("ACOUSTIC + VOCODER", "声学主干与声码器"),
         L("v1–v2: 8M Kokoro student  ·  v3.0: 4-step DiT + MIT Vocos-24kHz",
           "v1–v2：8M Kokoro 学生 · v3.0：4 步流匹配 DiT + MIT Vocos-24kHz")),
        ("runtime", L("RUNTIME ENGINE", "推理运行时"),
         L("v1: Python + ORT  ·  v2–v3: zero-dep pure Rust (CLI / C ABI / 986 KB WASM)",
           "v1：Python + ORT · v2–v3：零依赖纯 Rust（CLI / C ABI / 986 KB 浏览器 WASM）")),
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
        '<div class="eyebrow">' + L("Chapter 05 · Evolution &amp; Lineage", "第 05 章 · 架构演进与沿革") + '</div>'
        '<h1>' + L("From Paradee-zh v1.0 to ShuoTTS v3.0", "从 Paradee-zh v1.0 到 ShuoTTS v3.0") + '</h1>'
        '<p class="lede">' + L(
            "ShuoTTS did not appear out of thin air. Across three major generations and seven public deliveries, "
            "every single layer of the stack was systematically replaced — until v3.0.0 retained 0% original "
            "Paradee/Kokoro weights, front end, or vocoder and graduated into its own clean name.",
            "ShuoTTS 并非凭空诞生。横跨三代架构、七次公开交付，整套技术栈的每一层被逐一推倒重造——"
            "直到 v3.0.0 已 0% 复用早期 Paradee / Kokoro 权重、前端与声码器，由此正式独立更名为 ShuoTTS。") + '</p>'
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
        (L("Gen 1 · v1.0.0–v1.1.0 (Paradee-zh): Proving 8M Kokoro Distillation",
           "第一代 · v1.0.0–v1.1.0（Paradee-zh）：跑通 8M Kokoro 热启动蒸馏"),
         '<p>' + L("Started by distilling Kokoro-82M-v1.1-zh onto Sahil Mahendrakar's 8M two-half Paradee "
                   "architecture (8.46 MB int8 ONNX), then swapped the Mandarin voice from zf_002 to zf_023 "
                   "via blind listening (CAM++ 0.9493).",
                   "起步于 Sahil Mahendrakar 的 8M 两段式 Paradee 架构，热启动蒸馏 Kokoro-82M-v1.1-zh（8.46 MB int8 ONNX），"
                   "随后通过盲听将普通话音色从 zf_002 切换至 zf_023（CAM++ 0.9493）。") + '</p>' + _layers_svg("weights")),
        (L("Gen 1 · v1.1.1: B1 Reading Layer (Zero Weight Bytes Changed)",
           "第一代 · v1.1.1：B1 读音修复层（权重零字节改动）"),
         '<p>' + L("Fixed Mandarin tone sandhi and polyphones in the front end alone — lifting word-reading "
                   "accuracy from <b>76.89% → 95.15%</b> on 515 attributable cases without changing a single "
                   "weight byte.",
                   "仅在前端修复变调与多音字，在不改模型一个字节的前提下把 515 条可归属读音准确率从 "
                   "<b>76.89% 提升至 95.15%</b>。") + '</p>' + _layers_svg("front end")),
        (L("Gen 1 · v1.2.0: The Third-Tone Contour Fix",
           "第一代 · v1.2.0：三声轮廓修复"),
         '<p>' + L("Retrained only the text side with a dedicated onset-weighted F0 loss — slashing third-tone "
                   "misreadings (Tone 3 → Tone 4) from <b>17.90% → 5.79%</b> (audio check 2.28% → 0.97%).",
                   "只重训文本端并引入起音加权 F0 损失，将三声误读成四声的比例从 <b>17.90% 砍至 5.79%</b>"
                   "（音频侧复核 2.28% → 0.97%）。") + '</p>' + _layers_svg("weights")),
        (L("Gen 1 · v1.2.1: Slimmed Python Runtime (908 → 374.7 MiB)",
           "第一代 · v1.2.1：Python 运行时瘦身（908 → 374.7 MiB）"),
         '<p>' + L("Dropped PyTorch from inference, made the English front end load lazily (Mandarin RSS "
                   "953 → 567 MB), trimmed inter-segment dead air (810 → 150 ms), and exposed the hidden "
                   "cost of Python dictionaries.",
                   "推理期去 PyTorch、英文前端惰性加载（纯中文内存 953 → 567 MB）、裁剪段间死气（810 → 150 ms），"
                   "也彻底暴露出 Python 词典栈的体积瓶颈。") + '</p>' + _layers_svg("runtime")),
        (L("Gen 2 · v2.0.0 (Paradee-zh): Zero-Dependency Pure-Rust Engine (16.7 MiB)",
           "第二代 · v2.0.0（Paradee-zh）：零依赖纯 Rust 引擎（16.7 MiB）"),
         '<p>' + L("Kept the exact v1.2 8M weights (<code>P8M1</code>) and replaced Python, ONNX Runtime, "
                   "spaCy, and espeak-ng with a 5-crate pure-Rust runtime — shrinking disk <b>22.4&times;</b> "
                   "(374.7 → 16.7 MiB), RAM <b>16.1&times;</b> (1,570 → 98 MB), and accelerating 1T CPU to "
                   "<b>76.6&times; RT</b> with 0 GPL.",
                   "沿用 v1.2 的 8M 权重（<code>P8M1</code>），用 5 个纯 Rust Crate 彻底替代 Python、ONNX Runtime、"
                   "spaCy 与 espeak-ng——磁盘缩小 <b>22.4 倍</b>（374.7 → 16.7 MiB）、内存降 <b>16.1 倍</b>"
                   "（1,570 → 98 MB）、单核飙至 <b>76.6&times; 实时</b>，全链路零 GPL。") + '</p>' + _layers_svg("runtime")),
        (L("Gen 3 · v3.0.0 (ShuoTTS): All Three Layers Reborn Inside ONE 29.9 MiB File",
           "第三代 · v3.0.0（ShuoTTS）：三层全部推倒重造，封入单个 29.9 MiB 文件"),
         '<p>' + L("Replaced Kokoro teacher with <b>Qwen3-TTS-1.7B V7c</b>, replaced external dictionaries with "
                   "embedded Mainland neural <b>g2pO</b>, replaced Paradee 8M with 4-step <b>Harmonic-Sharp "
                   "Flow-Matching DiT</b>, and replaced vhead with <b>MIT Vocos-24kHz</b> inside one <b>29.94 MiB "
                   "P8M2</b> file — plus compiled the pure-Rust engine to <b>986 KB Chrome WASM SIMD128 (6.0&times;)</b>. "
                   "With 0% legacy Paradee/Kokoro components left, the project graduated into <b>ShuoTTS</b>.",
                   "用 <b>Qwen3-TTS-1.7B V7c</b> 取代 Kokoro 教师，用内嵌大陆神经 <b>g2pO</b> 取代外挂词典，用 4 步 "
                   "<b>Harmonic-Sharp 流匹配 DiT</b> 取代 Paradee 8M，用 <b>MIT Vocos-24kHz</b> 取代 vhead，全部封入单个 "
                   "<b>29.94 MiB P8M2</b> 文件，并直接编译为 <b>986 KB Chrome WASM SIMD128（6.0× 实时）</b>。"
                   "至此 0% 复用原 Paradee/Kokoro 组件，正式独立更名为 <b>ShuoTTS</b>。") + '</p>' + _layers_svg("all")),
    ], caption=L("A version number tells you something changed, not which layer changed. Watch how v3.0.0 finally fused all three layers into one zero-dependency file.",
                 "版本号只告诉你变了，不告诉你动了哪一层。看三代演进如何一步步把全部三层融进单个零依赖文件。"))

    body = (
        '<section class="chapter">'
        '<h2 id="generations">' + L("Three generations at a glance", "三代架构跃迁一览") + '</h2>'
        + table(
            [L("Generation", "代际"), L("Project Name", "项目名称"), L("What Changed", "核心突破"),
             L("Full Stack", "全栈磁盘"), L("Peak RSS", "双语内存"), L("zh CER", "普通话 CER")],
            [
                (["<b>v1.0 – v1.2.1</b>", "Paradee-zh",
                  L("Kokoro 8M distillation · zf_023 · B1 · tone-3 fix · slim Python+ONNX",
                    "Kokoro 8M 蒸馏 · zf_023 · B1 · 三声修复 · Python+ONNX 瘦身"),
                  "908 → 374.7 MiB", "1,570 MB", "1.21 → 1.36%"], ""),
                (["<b>v2.0.0</b>", "Paradee-zh",
                  L("Brand-new 5-crate pure-Rust runtime · P8M1 + PG2P mmap · 76.6&times; 1T · 0 GPL",
                    "全新 5-Crate 纯 Rust 运行时 · P8M1 + PG2P · 单核 76.6&times; · 零 GPL"),
                  "<b>16.7 MiB</b>", "<b>98 MB</b>", "1.64%"], ""),
                (["<b>v3.0.0</b>", "<b>ShuoTTS</b>",
                  L("Clean-slate g2pO + 4-step Flow-Matching DiT + MIT Vocos in 1 file + 986 KB WASM",
                    "彻底换代：g2pO + 4 步流匹配 DiT + MIT Vocos 三合一单文件 + 986 KB WASM"),
                  "<b>31.6 MiB</b>", "<b>147 MB</b>", "<b>0.99%</b> (#1)"], "ours"),
            ],
            numeric=(3, 4, 5),
        )
        + '</section>'

        '<section class="chapter">'
        '<h2 id="layers">' + L("Which layer changed in each release", "每次发布究竟改了哪一层") + '</h2>'
        + versions
        + '</section>'

        '<section class="chapter">'
        '<h2 id="timeline">' + L("All seven public deliveries", "七次公开交付完整时间轴") + '</h2>'
        '<div class="timeline">' + "".join(items) + '</div>'
        '</section>'

        '<section class="chapter">'
        '<h2 id="tone">' + L("Case study: the third-tone fix (why we measure acoustics directly)",
                             "工程案例：三声修复（为什么不能只看 ASR 分数）") + '</h2>'
        '<div class="prose"><p>' + L(
            "One lesson from Gen 1 carried straight into ShuoTTS v3.0.0: <b>never trust a proxy that cannot see "
            "the bug</b>. In v1.1, Mandarin ASR looked healthy while listeners heard Tone 3 collapsing into Tone 4 "
            "on 17.90% of syllables. Measuring pitch curves directly led to a targeted fix (17.90% → 5.79%), and "
            "the exact same physical-forensics mindset later solved v3.0's Harmonic-Sharp echo.",
            "第一代留下的一条铁律一直贯彻到了 ShuoTTS v3.0.0：<b>绝不轻信看不见病灶的代理指标</b>。"
            "在 v1.1 时普通话 ASR 分数看似很低，但人耳听出 17.90% 的三声塌成了四声。直接量音高曲线把误判率砍到 "
            "5.79%，而这套「声学物理取证」方法论后来直接帮我们在 v3.0 定位并消除了 Harmonic-Sharp 回声。") + '</p></div>'
        + fig(L("Four Mandarin tones (why flattening Tone 3 turns it into Tone 4)",
                "普通话四声调型（为什么抹平三声就会变成四声）"),
              tone_contour(),
              L("Schematic textbook five-level pitch contours (55 / 35 / 214 / 51).",
                "教科书五度音高示意图（55 / 35 / 214 / 51）。"))
        + fig(L("Third tone read as fourth tone: v1.1 vs v1.2", "三声误读成四声：v1.1 对比 v1.2"),
              '<div class="chart" data-chart="tone"></div>',
              L("Reading-side error fell from 17.90% to 5.79%; audio-side check fell from 2.28% to 0.97%.",
                "读音侧错误从 17.90% 降至 5.79%；音频侧复核从 2.28% 降至 0.97%。"),
              table_html=data_table(L("check", "测法"), L("error rate", "错误率"), [
                  (L("reading side, v1.1", "读音侧，v1.1"), "17.90 %"),
                  (L("reading side, v1.2", "读音侧，v1.2"), "5.79 %"),
                  (L("audio side, v1.1", "音频侧，v1.1"), "2.28 %"),
                  (L("audio side, v1.2", "音频侧，v1.2"), "0.97 %")]))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="beyond">' + L("Deliverables beyond weights", "模型文件之外的工程资产") + '</h2>'
        '<div class="grid three">'
        '<div class="card"><span class="tag">' + L("In Chrome · 6.0x RT", "浏览器直跑 · 6.0× 实时") + '</span>'
        '<h4>' + L("986 KB Pure-Rust WASM Engine", "986 KB 纯 Rust WebAssembly 引擎") + '</h4><p>'
        + L("ShuoTTS v3.0.0 itself compiles to <code>wasm32-unknown-unknown</code> with SIMD128 (360 KB gzipped) "
            "and runs live in a browser Web Worker — zero ONNX Runtime, zero backend, zero API key.",
            "ShuoTTS v3.0.0 本体直接编译为 <code>wasm32</code> SIMD128（gzip 后仅 360 KB），在浏览器 Web Worker "
            "单线程实时跑出 6.0×——零 ONNX Runtime、零后端、零密钥。") + '</p></div>'
        '<div class="card"><span class="tag">' + L("Public-400 · 12 Systems", "Public-400 · 12 系统") + '</span>'
        '<h4>' + L("Reproducible Benchmark Suite", "全可复现 12 系统评测基准") + '</h4><p>'
        + L("400 frozen sentences, 12 system arms (edge CPU + 0.35B–1.9B GPU), committed per-utterance JSONL, "
            "exact byte ledgers, and CI-verified charts generated directly from JSON.",
            "400 句冻结句集、12 组系统（端侧 CPU + 0.35B–1.9B GPU）、逐句 JSONL 存档、精确字节账本，以及由 JSON "
            "自动生成并受 CI 守门的 9 张发布图表。") + '</p></div>'
        '<div class="card"><span class="tag">' + L("Zero-Dep SDKs", "零依赖多语言接入") + '</span>'
        '<h4>' + L("CLI, C ABI &amp; Bare Python", "CLI、C ABI 与纯标准库 Python") + '</h4><p>'
        + L("One <code>shuotts_v3.0.bin</code> powers the 1.65 MiB native CLI, <code>libparadee_ffi</code> for "
            "C/Swift/Kotlin/Go, and <code>scripts/shuotts.py</code> on bare <code>/usr/bin/python3</code>.",
            "同一份 <code>shuotts_v3.0.bin</code> 直接驱动 1.65 MiB 原生 CLI、供 C/Swift/Kotlin/Go 调用的 "
            "<code>libparadee_ffi</code>，以及系统自带 <code>/usr/bin/python3</code> 零依赖接口。") + '</p></div>'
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
        '<div class="eyebrow">' + L("Chapter 06 · Honest Boundaries &amp; Glossary", "第 06 章 · 诚实边界与术语表") + '</div>'
        '<h1>' + L("What ShuoTTS v3.0 cannot do — and how to read metrics",
                   "ShuoTTS v3.0 做不到什么——以及数字该怎么读") + '</h1>'
        '<p class="lede">' + L(
            "An honest release states its limits as clearly as its wins. Here are the six boundaries of "
            "ShuoTTS v3.0.0, our transparent v3.1.0 polish backlog, the UTMOS silence trap, troubleshooting, "
            "and a plain-words glossary of every term used in this guide.",
            "负责任的发布，会把边界写得和成绩一样清楚。这一章列出 ShuoTTS v3.0.0 的六条诚实边界、"
            "公开的 v3.1.0 听感打磨清单、UTMOS 静音陷阱、常见排错，以及通俗术语表。") + '</p>'
        '</div>'
    )

    terms = [
        (L("P8M2 (shuotts_v3.0.bin)", "P8M2 单文件格式"),
         L("ShuoTTS v3.0.0's 64-byte-aligned zero-copy mmap container (29.94 MiB, 480 tensors + 3 aux blobs) "
           "packing g2pO, S3-v2 Harmonic-Sharp DiT, and MIT Vocos-24kHz into one file requiring zero external dictionaries.",
           "ShuoTTS v3.0.0 的 64 字节对齐零拷贝 mmap 单文件格式（29.94 MiB，480 张张量 + 3 个辅助块），"
           "把 g2pO、S3-v2 Harmonic-Sharp DiT 与 MIT Vocos-24kHz 全部封装进单文件，彻底告别外挂词典。")),
        (L("Mainland g2pO", "大陆神经前端 g2pO"),
         L("The embedded 1.99M INT8 4-layer RoPE Conformer (+ 168 KB gzip compounds) that reads full sentence "
           "context to disambiguate Mandarin polyphones in 0.86 ms, eliminating jieba and pypinyin.",
           "内置于单文件的 1.99M INT8 4 层 RoPE Conformer（+ 168 KB 多音词表），0.86 ms 看懂整句上下文消歧多音字，"
           "彻底淘汰 jieba 与 pypinyin。")),
        (L("Rectified Flow Matching (DiT)", "整流流匹配（Flow Matching DiT）"),
         L("A non-autoregressive generative model that transports Gaussian noise to a clean 100-bin Mel spectrogram "
           "along straight paths. ShuoTTS v3.0.0 distills 8-step CFG=1.7 down to 4 single passes (39.5&times; on 1 CPU core).",
           "一种非自回归生成模型，沿直线路径把高斯噪声积分成 100 维 Mel 声谱。ShuoTTS v3.0.0 将 8 步 CFG=1.7 "
           "蒸馏至 4 步单路前向（单核 CPU 39.5&times; 实时）。")),
        (L("Harmonic-Sharp", "Harmonic-Sharp 谐波锐化"),
         L("Time-weighted (t²) frequency-gradient and time-transient L1 loss added to Flow Matching to eliminate "
           "the subtle hollow echo caused by plain MSE smoothing (lifting CPP to 0.1864).",
           "叠加在流匹配上的 t² 加权频域/时域梯度 L1 损失，用于消除普通 MSE 平滑造成的空洞回声（CPP 升至 0.1864）。")),
        (L("Vocos-24kHz", "Vocos-24kHz 声码器"),
         L("Official MIT-licensed ConvNeXt-iSTFT neural vocoder (13.53M, per-channel INT8 13.04 MiB) that "
           "predicts 93.75 Hz STFT magnitude + phase and synthesizes crisp 24 kHz audio via exact realfft iSTFT.",
           "MIT 许可的 ConvNeXt-iSTFT 声码器（13.53M，按通道 INT8 仅 13.04 MiB），在 93.75 Hz 预测幅度与相位并经 "
           "realfft 精确逆变换还原温润 24 kHz 波形。")),
        (L("Per-Channel Weight-Only INT8", "按通道纯权重 INT8 量化"),
         L("Stores large weight matrices at 1 byte per weight with one scale per output channel while keeping "
           "norms, biases, Hann windows, and matrix accumulation in FP16/FP32 (~3.7&times; smaller, CAM++ 0.9895 vs FP32).",
           "大权重矩阵按输出通道存为 1 字节 int8，小偏置/归一化/Hann 窗与矩阵累加保持 FP16/FP32"
           "（体积缩约 3.7 倍，对比 FP32 保持 CAM++ 0.9895）。")),
        (L("WebAssembly SIMD128", "浏览器 WebAssembly SIMD128"),
         L("Compiling ShuoTTS's zero-dependency Rust engine to <code>wasm32-unknown-unknown</code> with 128-bit "
           "vector instructions produces a 986 KB .wasm (360 KB gz) running live in Chrome at 6.0&times; RT with zero server.",
           "将零依赖纯 Rust 引擎编译为开启 128 位向量指令的 <code>wasm32</code> 模块，产出仅 986 KB 的 .wasm"
           "（gzip 360 KB），在 Chrome 浏览器单核实测 6.0× 实时、无需后端。")),
        (L("Text Normalisation (TN)", "文本规范化（TN）"),
         L("Deterministic pure-Rust rules that rewrite numbers, currency (¥1,280), ISO dates (2026-08-14), "
           "ranges, and symbols into spoken words before G2P — preventing the 2.7%–51.4% formatting failures of raw models.",
           "纯 Rust 确定性规则，在转音素前将数字、金额（¥1,280）、ISO 日期（2026-08-14）、区间与符号改写成口语词，"
           "避免端到端模型 2.7%–51.4% 的格式错误。")),
        (L("Code-Switching (CS)", "句内中英混读"),
         L("Switching smoothly between Mandarin and English inside a single sentence with one unified voice "
           "(V7c) and one shared phoneme space (0 OOV).",
           "在一句话内部用同一统一音色（V7c）与共享音素空间自然切换中英文，零漏词。")),
        (L("CER / WER & EN-Word Recall", "CER / WER 与英文词召回"),
         L("Edit distance between reference text and ASR transcript divided by length (lower is better). "
           "EN-word recall tracks the fraction of code-switched English terms preserved as English (higher is better).",
           "参考文本与 ASR 转写之间的编辑距离除以原文长度（越低越好）；英文词召回统计混读英文词被完整保留的比例（越高越好）。")),
        (L("UTMOS22 vs Human MOS", "UTMOS22 与真人 MOS"),
         L("UTMOS22 is an automated naturalness proxy that rewards silence monotonically (r=+0.977) on this stack. "
           "Real human MOS requires a listening panel; we never fabricate human MOS numbers.",
           "UTMOS22 是自动代理指标，在本系统上对静音长度单调递增（r=+0.977）。真人 MOS 必须来自盲听小组，我们绝不虚构。")),
        (L("SI-SDR & CAM++", "SI-SDR 与 CAM++"),
         L("Scale-Invariant Signal-to-Distortion Ratio measures waveform match (PyTorch↔Rust achieves +81..+95 dB). "
           "CAM++ measures cosine similarity between speaker voiceprints (1.0 = identical speaker).",
           "SI-SDR 衡量波形逐点还原精度（PyTorch↔Rust 达 +81..+95 dB）；CAM++ 衡量说话人声纹余弦相似度（1.0 为完全同一人）。")),
        (L("Real-Time Factor (RTF)", "实时倍率（RTF）"),
         L("Seconds of audio generated per second of wall clock (higher is better). 39.5&times; means generating "
           "39.5 seconds of studio speech in 1.0 second on a single CPU core.",
           "每秒墙钟耗时能生成多少秒音频（越高越好）。39.5× 表示单核 CPU 1 秒可产出 39.5 秒棚录音频。")),
        (L("Deterministic Inference", "逐字节确定性推理"),
         L("Fixed noise seed + deterministic pure-Rust math means the exact same request always produces "
           "byte-identical WAV output across runs.",
           "固定噪声种子配合纯 Rust 确定性算子，保证同一请求多次运行产出逐字节完全一致的音频。")),
    ]

    silence_line = " &middot; ".join("%d ms &rarr; %.4f" % (g, m) for g, m in FACTS["silence_mos"])

    body = (
        '<section class="chapter">'
        '<h2 id="nots">' + L("Six honest limits of ShuoTTS v3.0.0", "ShuoTTS v3.0.0 的六条诚实边界") + '</h2>'
        '<div class="grid two">'
        '<div class="card"><span class="tag">1</span><h4>'
        + L("One fixed studio voice (V7c)", "单一固定棚录音色（V7c）") + '</h4><p>'
        + L("No zero-shot voice cloning, no multi-speaker cast, no singing, and no emotional style prompt. "
            "If you need voice cloning or expressive acting, use a 0.6B–1.9B model like Qwen3-TTS or VoxCPM1.5.",
            "不支持零样本音色克隆、多说话人对话、歌唱或情感提示词控制。若业务需要音色克隆或强情感表演，"
            "请选用 Qwen3-TTS 或 VoxCPM1.5 等大参数模型。") + '</p></div>'
        '<div class="card"><span class="tag">2</span><h4>'
        + L("Pure English WER trails 1B+ models", "纯英文 WER 略逊于 1B 级大模型") + '</h4><p>'
        + L("Unified single-voice v3.0.0 scores <b>0.78%</b> English WER vs <b>0.31–0.39%</b> for VoxCPM1.5 / "
            "Qwen3-TTS (and 0.16% for legacy dual-voice v2.0), mostly from spelled numbers and a light Mandarin accent.",
            "统一单音色 v3.0.0 纯英文 WER 为 <b>0.78%</b>，略逊于 VoxCPM1.5 / Qwen3-TTS 的 <b>0.31–0.39%</b>"
            "（以及双音色历史 v2.0 的 0.16%），误差主要来自拼读数字与轻微中文腔。") + '</p></div>'
        '<div class="card"><span class="tag">3</span><h4>'
        + L("Structured neural front end, not raw-text end-to-end", "结构化神经前端，非纯原始文本端到端") + '</h4><p>'
        + L("Text passes through deterministic TN + embedded neural <code>g2pO</code>. That is why numbers and "
            "polyphones are rock-solid — but rare proper nouns or dialect slang outside Mandarin/English can still miss.",
            "文本先过确定性 TN 与内嵌神经 <code>g2pO</code>。这换来了极高的数字与多音字可靠性，但生僻人名或方言俗语仍可能误读。") + '</p></div>'
        '<div class="card"><span class="tag">4</span><h4>'
        + L("No manufactured human MOS", "不虚构真人 MOS 分") + '</h4><p>'
        + L("All human checks are blind A/B preference tests (e.g. confirming 4-step INT8 matches 8-step FP32 "
            "and rejecting pruned Vocos). Automated UTMOS22 scores are always marked as relative proxies.",
            "全部人耳检验为盲听偏好测试（如签收 4 步 INT8 一致性与淘汰剪枝 Vocos）。自动 UTMOS22 始终标注为相对代理指标。") + '</p></div>'
        '<div class="card"><span class="tag">5</span><h4>'
        + L("Split long documents into sentences", "长文需按句切分（运行时自动完成）") + '</h4><p>'
        + L("Single clauses above ~250 phonemes leave the training length distribution. The pure-Rust runtime "
            "and WASM worker automatically split long text on punctuation and join audio cleanly.",
            "单句超过约 250 个音素会超出训练分布。纯 Rust 运行时与 WASM Worker 会自动按标点分句并平滑拼接。") + '</p></div>'
        '<div class="card"><span class="tag">6</span><h4>'
        + L("Not a safety-critical broadcast system", "非安全攸关播报系统") + '</h4><p>'
        + L("Compact edge neural TTS is great for apps, assistants, screen readers, and offline devices — "
            "keep human verification in the loop for medical, legal, or emergency broadcasts.",
            "紧凑端侧 TTS 非常适合 App、离线助手、无障碍朗读与端侧硬件；医疗、法律或应急播报仍需人工复核。") + '</p></div>'
        '</div>'
        '</section>'

        '<section class="chapter">'
        '<h2 id="v31">' + L("Transparent v3.1.0 polish roadmap", "公开透明的 v3.1.0 听感打磨清单") + '</h2>'
        '<div class="prose"><p>' + L(
            "During final blind listening sign-off of ShuoTTS v3.0.0, we openly logged three naturalness polish "
            "items for <b>v3.1.0</b> (none of them break intelligibility, all three will make everyday listening feel "
            "even closer to a native studio announcer):",
            "在 ShuoTTS v3.0.0 最终盲听签收时，我们公开记录了三项留待 <b>v3.1.0</b> 打磨的听感细节（均不影响可懂度，"
            "解决后将进一步逼近真人播音自然度）：") + '</p></div>'
        '<div class="grid three">'
        '<div class="card"><span class="tag">v3.1 · 01</span><h4>'
        + L("Calibrate default pace", "校准默认语速") + '</h4><p>'
        + L("Default rate feels slightly relaxed. Calibrate duration prior to <b>~1.08–1.12&times;</b> for crisper conversational tempo.",
            "默认语速略偏舒缓，计划在时长先验层校准至约 <b>1.08–1.12&times;</b>，令日常播报更干脆利落。") + '</p></div>'
        '<div class="card"><span class="tag">v3.1 · 02</span><h4>'
        + L("Smooth word-boundary flow", "强化词组连读与语流") + '</h4><p>'
        + L("Reduce mild syllable-by-syllable separation on some clauses via stronger co-articulation and phrase-level prosody.",
            "减轻部分短语略带「一字一顿」的切分感，加强协同发音与连续韵律短语连贯度。") + '</p></div>'
        '<div class="card"><span class="tag">v3.1 · 03</span><h4>'
        + L("Native English &amp; CS accent", "减弱英文轻微中文腔") + '</h4><p>'
        + L("Expand native-accent EN/CS distillation mix, strengthen stress/reduction modeling, and fix spelled-number WER.",
            "扩大母语感英文/混读配比、强化重音弱读建模，并专项修复纯英文拼读数字（<code>number_spelled</code>）。") + '</p></div>'
        '</div>'
        '</section>'

        '<section class="chapter">'
        '<h2 id="utmos">' + L("The UTMOS silence trap (why we never rank models by UTMOS)",
                             "UTMOS 静音陷阱（为什么我们绝不用 UTMOS 排高低）") + '</h2>'
        '<div class="prose">'
        '<p>' + L(
            "UTMOS22 is a popular automated naturalness model. When we tested four versions of the exact same "
            "audio differing <i>only</i> in the length of inserted silence, UTMOS rose monotonically every single "
            "time (<b>" + silence_line + "</b>; correlation <b>r = +0.977</b>) — even though human listeners "
            "preferred the tighter, pause-trimmed audio! Worse, on real human Mandarin recordings UTMOS can invert.",
            "UTMOS22 是业界常见的自动自然度模型。但当我们把同一批音频仅改变段间插入静音长度做对照时，UTMOS 竟然"
            "随着死气越长一路单调飙升（<b>" + silence_line + "</b>，相关系数 <b>r = +0.977</b>）——而人耳恰恰更喜欢紧凑的短停顿！"
            "更糟的是，在真人普通话录音上 UTMOS 甚至会出现反转。") + '</p>'
        '<p>' + L(
            "That is why we never optimize UTMOS during training and never use it to crown winners in our "
            "12-system scorecard — relying instead on ASR intelligibility, physical spectral forensics (CPP, "
            "SI-SDR, harmonic flatness), and human blind listening.",
            "因此我们严禁把 UTMOS 放进训练奖励或 12 系统胜负排名，而是坚持用 ASR 可懂度、物理频谱取证（CPP / SI-SDR / 谱平坦度）"
            "与人耳盲听共同拍板。") + '</p>'
        '</div>'
        + fig(L("UTMOS22 versus inserted pause length (monotone r = +0.977)",
                "UTMOS22 随插入静音长度变化曲线（单调相关 r = +0.977）"),
              '<div class="chart" data-chart="silence"></div>',
              L("Identical speech samples with only inter-segment pause varied. Removing dead air improves human "
                "listening while lowering UTMOS — proof that proxies must be calibrated before trusting them.",
                "完全相同的语音样本，仅改变段间静音长度。裁掉死气让听感明显变好，UTMOS 却下降——这提醒我们任何自动指标都必须先标定再相信。"),
              table_html=data_table(L("pause", "停顿"), "UTMOS22", [
                  (str(g) + " ms", "%.4f" % m) for g, m in FACTS["silence_mos"]]))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="failure">' + L("Practical troubleshooting FAQ", "实际使用常见排错") + '</h2>'
        '<div class="qa">'
        '<details><summary>' + L("Do I still need --g2p or Python for ShuoTTS v3.0.0?",
                                 "使用 ShuoTTS v3.0.0 还需要 --g2p 词库或安装 Python 吗？") + '</summary>'
        '<div class="a"><p>' + L(
            "No! <code>shuotts_v3.0.bin</code> (29.94 MiB) embeds Mainland <code>g2pO</code>, compound polyphones, "
            "and English PG2P inside one file. Pass only <code>--model shuotts_v3.0.bin</code> to <code>shuotts</code> "
            "(or <code>g2p_path = NULL</code> in C ABI). Cold load is <b>11.6 ms</b> and single-utterance RSS is <b>63.8 MB</b>.",
            "完全不需要！<code>shuotts_v3.0.bin</code>（29.94 MiB）已内嵌大陆 <code>g2pO</code>、多音词表与英文 PG2P。"
            "运行 <code>shuotts</code> 只需传 <code>--model shuotts_v3.0.bin</code>（C ABI 传 <code>g2p_path = NULL</code>），"
            "冷加载 <b>11.6 ms</b>，单句峰值内存仅 <b>63.8 MB</b>。") + '</p></div></details>'
        '<details><summary>' + L("When should I choose Legacy v2.0.0 (16.7 MiB) instead of ShuoTTS v3.0.0?",
                                 "什么时候该选历史超轻 v2.0.0（16.7 MiB）而不是 ShuoTTS v3.0.0？") + '</summary>'
        '<div class="a"><p>' + L(
            "Choose <b>ShuoTTS v3.0.0</b> (31.6 MiB) by default for studio sound, sub-1% Mandarin CER, and single-file "
            "simplicity. Choose <b>v2.0.0</b> (16.7 MiB) only on hard <code>&lt;20 MiB</code> flash targets or when you "
            "need <b>76.6&times;</b> 1T speed / <b>37.7 ms</b> streaming TTFA.",
            "默认首选 <b>ShuoTTS v3.0.0</b>（31.6 MiB）：音质最佳、普通话 CER 破 1%、单文件免配。只有在闪存硬限制 "
            "<code>&lt;20 MiB</code> 或极端追求 <b>76.6&times;</b> 单核速度 / <b>37.7 ms</b> 冷启首包时才选 <b>v2.0.0</b>。") + '</p></div></details>'
        '<details><summary>' + L("Can I adjust speaking speed cleanly?",
                                 "可以调节语速吗？推荐范围是多少？") + '</summary>'
        '<div class="a"><p>' + L(
            "Yes — pass <code>--speed 1.08</code> (CLI) or drag the Speed slider in the live browser WASM Space. "
            "Values in <code>0.85–1.25</code> stay natural; extreme ratios well outside that range distort rhythm.",
            "可以——CLI 传 <code>--speed 1.08</code> 或在浏览器 WASM Demo 中拖动语速滑块。推荐范围 <code>0.85–1.25</code>，"
            "过度偏离会拉伸韵律。") + '</p></div></details>'
        '<details><summary>' + L("Why did an unreadable character raise an error instead of playing silently?",
                                 "遇到生僻怪符号为什么报错而不是悄悄跳过？") + '</summary>'
        '<div class="a"><p>' + L(
            "By design: strict mode refuses to silently drop words. Pass tolerant mode to strip/normalise "
            "unsupported symbols while explicitly logging every removed character.",
            "这是刻意设计：strict 严格模式拒绝静默丢字。开启 tolerant 模式可自动清洗怪符号并明文记录被移除的字符。") + '</p></div></details>'
        '</div></section>'

        '<section class="chapter">'
        '<h2 id="glossary">' + L("Plain-words glossary", "通俗术语表") + '</h2>'
        '<p class="lead-in">' + L(
            "Every concept in this guide, defined once in plain language.",
            "本站用到的每个技术词，用一句大白话收在这里。") + '</p>'
        '<dl class="terms">' + "".join(
            '<div><dt>' + esc(term) + '</dt><dd>' + desc + '</dd></div>' for term, desc in terms)
        + '</dl></section>'

        '<section class="chapter">'
        '<h2 id="sources">' + L("Where every number comes from", "每个数字的原始出处") + '</h2>'
        + table([L("Claim", "论断"), L("Source File in Repo", "仓库原始出处")], [
            ([L("12-system Public-400 accuracy, speed, memory &amp; categories",
                "12 系统 Public-400 准确率、速度、内存与分类明细"),
              '<span class="mono">release/benchmarks/table.json</span>, <span class="mono">BENCHMARKS.md</span>'], ""),
            ([L("Exact full-stack disk bytes (weights / front-end / engine)",
                "全栈精确字节拆分（模型 / 前端 / 运行时）"),
              '<span class="mono">release/benchmarks/sizes.json</span>'], ""),
            ([L("v3.0.0 S0–S3 training logs, Harmonic-Sharp, g2pO, rejected branches &amp; v3.1 backlog",
                "v3.0.0 S0–S3 训练日志、Harmonic-Sharp、g2pO、负结果与 v3.1 待办"),
              '<span class="mono">reference/research/v25-strong-teacher-exploration.md</span>'], ""),
            ([L("Three-generation delivery history &amp; frozen hashes", "三代交付历史与冻结哈希"),
              '<span class="mono">CHANGELOG.md</span>, <span class="mono">baseline/README.md</span>'], ""),
            ([L("UTMOS silence-monotonicity proof (r = +0.977)", "UTMOS 静音单调性实证（r = +0.977）"),
              '<span class="mono">reference/research/runtime-join-tolerance.md</span>'], ""),
        ])
        + '</section>'
    )
    return page_layout(body, blob), ""
