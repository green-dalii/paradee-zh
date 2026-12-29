#!/usr/bin/env python3
"""Chapters 4-6 of docs/presentations: benchmarks, versions, limits.

Three pages, written once and rendered twice: the English build is the default, the Chinese
build comes from the same functions with a different string table, so structure, figure
numbers and numbers cannot drift between them.

The prose rule is the site's own: intuition first, one idea at a time, a worked example the
reader can check on the page, and a short self-test at the end. Numbers come from site_lib
(which reads release/benchmarks/*.json) or from the constants there - they are never typed
into a sentence here.

The two worked examples on the benchmarks page are the verbatim sentence pairs in
FACTS["worked"] (from release/benchmarks/results/ours.jsonl); char_diff() recomputes their
CER from the strings and refuses to build if the arithmetic disagrees with the recorded
score.
"""
from site_lib import (FACTS, L, loc, t, table, fig, reset_figs, plain, note, warn,
                      bench_table, esc, fmt_int, load_bench, CATEGORY_LABELS, CATEGORY_N,
                      page_layout, data_table, fold, stepper, check, char_diff, tone_contour)

SYSTEMS_ORDER = [
    "v25_native", "v2_native", "ours", "kokoro82m", "piper", "melotts", "primetts21",
    "qwen3_17b", "qwen3_06b", "voxcpm15", "cosyvoice2", "f5tts",
]
SHORT = {
    "v25_native": "v3.0 P8M2", "v2_native": "v2.0 Rust", "ours": "v1.2.1",
    "kokoro82m": "Kokoro", "piper": "Piper", "melotts": "Melo", "primetts21": "Prime",
    "qwen3_17b": "Qwen3-1.7B", "qwen3_06b": "Qwen3-0.6B", "voxcpm15": "VoxCPM1.5",
    "cosyvoice2": "Cosy2", "f5tts": "F5-TTS",
}

ARTIFACT_ZH = {
    "v25_native": "ShuoTTS v3.0 纯 Rust 单文件 P8M2（大陆神经 g2pO + 4 步 Harmonic-Sharp DiT + MIT Vocos INT8，1 核 Accelerate）",
    "v2_native": "Paradee v2.0 纯 Rust int8 .p8m + PG2P mmap（1 核 Accelerate；纯 Rust 1 核 50.4×）",
    "ours": "int8 ONNX，4 个输入（确定性噪声），v1.2.1",
    "kokoro82m": "Kokoro-82M fp32：zh/cs = Kokoro-82M-v1.1-zh（音色 zf_023），"
                 "en = Kokoro-82M v1.0（音色 af_heart）",
    "piper": "Piper VITS fp32 onnx（piper-tts 1.8.0），zh_CN-huayan-medium + "
             "en_US-lessac-medium，espeak-ng 前端",
    "melotts": "MeloTTS VITS fp32（torch），CN + EN checkpoint，44.1 kHz",
    "primetts21": "PrimeTTS v2.1 MB-iSTFT-VITS fp32 onnx，zh-TW + en + 混读，16 kHz",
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
    """Name for a narrow table column: proper nouns stay, our arms are clear."""
    if s["id"] == "v25_native":
        return L("v3.0 P8M2", "v3.0 单文件")
    if s["id"] == "v2_native":
        return L("v2.0 Rust", "v2.0 Rust")
    if s["id"] == "ours":
        return L("v1.2.1 ONNX", "v1.2.1 ONNX")
    return SHORT[s["id"]]


def _artifact(s):
    return L(s["artifact"] or "", ARTIFACT_ZH.get(s["id"], s["artifact"] or ""))


def _licence(s):
    raw = s["license"] or ""
    return L(raw, LICENSE_ZH.get(raw, raw))


def heat_table(systems, lang, unit_label, better="lower"):
    """Colour-coded table: rows are sentence categories, columns are systems."""
    key = {"zh": "zh_by_cat", "en": "en_by_cat", "cs": "cs_by_cat"}[lang]
    order = list(CATEGORY_N[lang].keys())
    vals = []
    for s in systems:
        d = s.get(key) or {}
        for c in order:
            v = d.get(c)
            if v is not None:
                vals.append(v)
    vmax = max(vals) if vals else 1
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
            a = 0.08 + 0.5 * (v / vmax)
            cells.append('<td class="cell"><span class="v" style="background:color-mix(in srgb,'
                         'var(--accent) ' + str(round(a * 100)) + '%, transparent)">'
                         + ("%.2f" % v) + '</span></td>')
        rows.append('<tr>' + "".join(cells) + '</tr>')
    return head + "".join(rows) + '</tbody></table></div>'


def fmt_eval(value, unit):
    """Table formatting: percentages to 2 places, sub-unit scores to 4."""
    if unit == "%":
        return "%.2f %%" % value
    if abs(value) < 1:
        return "%.4f" % value
    return "%.2f" % value


# --------------------------------------------------------------------------
# Benchmarks
# --------------------------------------------------------------------------
def page_benchmarks():
    reset_figs()
    systems = load_bench()
    by_id = {w["id"]: w for w in FACTS["worked"]}
    zh_w, cs_w = by_id["zh-142"], by_id["cs-058"]

    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">' + L("Chapter 04 - Benchmarks", "第 04 章 · 评测") + '</div>'
        '<h1>' + L("How it compares", "跟别的引擎比，怎么样") + '</h1>'
        '<p class="lede">' + L(
            "One fixed set of 400 sentences, twelve systems — spanning compact edge engines on CPU "
            "and modern 0.35B–1.9B bilingual models on GPU — scored by the exact same ASR & UTMOS "
            "instruments. This chapter shows the numbers, then says what they do not mean.",
            "400 句固定测试集、十二套系统——同时覆盖纯 CPU 端侧轻模型与 GPU 上的现代 0.35B–1.9B "
            "主流双语大模型——每一组跑的都是同一套测量工具。这一章先把数字摆出来，再讲这些数字不意味着什么。") + '</p>'
        '</div>'
    )

    # -- the four decisions behind every number -----------------------------
    readings = stepper([
        (L("Which sentences?", "考的是哪些句子？"),
         '<p>' + L(
             "A score is only as meaningful as the sentences underneath it. Here: 400 held-out "
             "sentences, split 200 Mandarin, 100 English, 100 code-switch, frozen with a hash "
             "(sha256 fadc4d50&hellip;). The split is not decoration - the three languages fail "
             "in different ways, and an average over all 400 would hide exactly that.",
             "分数有多可信，取决于底下是哪些句子。这里是 400 句留出集，按 200 句普通话、"
             "100 句英文、100 句混读切开，并用哈希冻结（sha256 fadc4d50&hellip;）。这个切分"
             "不是装饰——三种语言出错的方式完全不同，400 句混成一个平均，恰好会把这件事盖住。"
         ) + '</p>'),
        (L("Which instrument?", "用哪把尺子量？"),
         '<p>' + L(
             "Three scorers, one per language: Paraformer-zh for Mandarin, Whisper large-v3 for "
             "English and for mixed text, UTMOS22 for naturalness. Every arm is scored by the "
             "same one. A comparison in which each candidate brings its own ruler measures the "
             "rulers.",
             "三把尺子，每种语言一把：普通话用 Paraformer-zh，英文和混读用 Whisper large-v3，"
             "自然度用 UTMOS22。每一组都由同一把尺子量。要是每个考生自带一把尺子，量出来的"
             "就是尺子，不是考生。"
         ) + '</p>'),
        (L("What does it count?", "它数的是什么？"),
         '<p>' + L(
             "An error rate is a distance between two strings: how many characters (or words) "
             "you must insert, delete or substitute to turn the transcript into the reference, "
             "divided by the length of the reference. It counts <b>symbols</b>, not sounds.",
             "错误率是两串文字之间的距离：要把转写改成原文，需要插入、删除或替换多少个字"
             "（或词），再除以原文的长度。它数的是<b>符号</b>，不是声音。"
         ) + '</p><p class="diff-note" style="font-family:var(--mono);font-size:12.5px">'
             + L("edits / reference length", "错误数 / 原文长度") + '</p>'),
        (L("What does it leave out?", "它数不到的是什么？"),
         '<p>' + L(
             "Three things a transcript cannot show. Naturalness is a separate, automated proxy. "
             "Tone is invisible: a wrong tone leaves the character intact, so the scorer cannot "
             "see it. Speed and memory are different measurements on different figures. A row in "
             "a table is one number about one of those things, never a verdict on the whole "
             "system.",
             "转写里有三样东西根本看不出来。自然度要另用一把自动尺子量。声调是隐形的：声调"
             "读错，字还是那个字，识别器看不见。速度和内存是另外两张图上的量。表里的一行，"
             "只是关于其中某一件事的一个数字，不是对整个系统的判决。"
         ) + '</p>'),
    ], caption=L(
        "The four questions, in order. The rest of this chapter is these four applied to real "
        "rows.",
        "四个问题，按顺序问。这一章剩下的部分，就是把这四条套到真实的行上。"))

    # -- the worked example --------------------------------------------------
    worked_body = (
        '<p class="diff-note" style="margin:0 0 4px"><b>zh-142</b> &middot; '
        + L("polyphone, Mandarin set", "多音字，普通话集") + '</p>'
        + char_diff(
            zh_w["ref"], zh_w["hyp"],
            L("what was written", "原文"),
            L("what the ASR heard", "ASR 听到的"),
            note=L(
                "Three things look different here: the first character, the comma after "
                "&#8220;信&#8221; and the full stop at the end. Only one of them is charged. "
                "Normalisation strips punctuation, spaces and letter case before anything is "
                "counted - that is why the count is 1 and not 3. And the two characters that "
                "differ are both read <b>t&#257;</b> (ta1 in the phoneme notation): the audio is "
                "the same, the ruler records the symbol anyway.",
                "看上去有三处不同：第一个字、&#8220;信&#8221;后面的逗号、句尾的句号。真正"
                "被记下的只有一处。计数之前会先把标点、空格和大小写全部去掉——所以数是 1 而"
                "不是 3。而这两个不同的字都读 <b>t&#257;</b>（音素记法里是 ta1）：声音一样，"
                "尺子照记不误。"),
            recorded=zh_w["recorded_cer"],
            source="release/benchmarks/results/ours.jsonl")
        + '<p class="diff-note" style="margin:26px 0 4px"><b>cs-058</b> &middot; '
        + L("two English terms, code-switch set", "两个英文术语，混读集") + '</p>'
        + char_diff(
            cs_w["ref"], cs_w["hyp"],
            L("what was written", "原文"),
            L("what the ASR heard", "ASR 听到的"),
            note=L(
                "Again three visible differences - the capital D, and the c and k inside "
                "&#8220;docker&#8221; - and again fewer than three in the count, because case "
                "and spaces never enter it. The scorer prints the same CER tag for every "
                "language; this sentence is scored in the code-switch bucket, over the mixed "
                "string, with the identical arithmetic. The English terms are scored twice: "
                "once as characters in the CER, and once as words in a recall figure that asks "
                "whether each mixed-in English term survived at all.",
                "同样有三处可见的不同——大写的 D，以及 &#8220;docker&#8221; 里的 c 和 k——"
                "计入的却少于三处，因为大小写和空格从来不算。评分器对每种语言都打印同一个 "
                "CER 标签；这一句实际是在混读桶里、用同一套算术算的。英文术语会被量两遍："
                "一遍是 CER 里的字符，另一遍是召回：问每一个混进来的英文术语到底有没有活"
                "下来。"),
            recorded=cs_w["recorded_cer"],
            source="release/benchmarks/results/ours.jsonl",
            recall_note=L(
                "English-word recall: 2 English terms in the reference, 1 kept in the "
                "transcript (in a different case) = 0.5, which is the recorded value.",
                "英文词召回：原文里 2 个英文术语，转写里留下 1 个（大小写不同）= 0.5，"
                "和记录值一致。"))
    )

    body = (
        '<section class="chapter">'
        '<h2 id="setup">' + L("The setup", "实验是怎么搭的") + '</h2>'
        '<div class="prose">'
        '<p>' + L(
            "The public benchmark is one exam paper taken by five candidates. Four hundred "
            "sentences from a fixed set - 200 Mandarin, 100 English, 100 code-switch - are "
            "rendered by every system on the same machine; each sentence is scored on its own, "
            "stored, and only then averaged. The set and its hash are frozen, so a run made "
            "next year is still comparable with this one.",
            "公开评测就像一张考卷、五个考生、一个阅卷人。固定句集里的 400 句——200 句普通话、"
            "100 句英文、100 句中英混读——每个系统都在同一台机器上逐句合成；每一句单独打分、"
            "存档，最后才取平均。句集和它的哈希都冻结了，所以明年再跑一次，结果照样和这次能比。"
        ) + '</p>'
        '<p>' + L(
            "Two rules keep the table honest. The same instruments score every arm: "
            "Paraformer-zh for Mandarin, Whisper large-v3 for English and for mixed text, "
            "UTMOS22 for naturalness. And a system that cannot render a bucket says so, instead "
            "of quietly receiving a score it did not earn.",
            "两条规矩保证这张表不虚。第一，每一组都用同一套仪器打分：普通话用 Paraformer-zh，"
            "英文和混读用 Whisper large-v3，自然度用 UTMOS22。第二，跑不了某个桶的系统会写明"
            "跑不了，而不是悄悄拿一个它没挣到的分数。"
        ) + '</p>'
        '</div>'
        + table([L("system", "系统"), L("what actually ran", "实际跑的是什么"),
                 L("licence", "许可证"), L("deterministic", "确定性")], [
            ([esc(s["name"]) + ('<span class="sub">' + L("this project", "本项目") + '</span>'
                                if s["id"] in ("v25_native", "v2_native", "ours") else ""),
              esc(_artifact(s)), esc(_licence(s)),
              L("yes", "是") if s["deterministic"] else L("no", "否")],
             "ours" if s["id"] in ("v25_native", "v2_native", "ours") else "") for s in systems])
        + note(L(
            "Determinism matters for a benchmark: an engine that samples differently on each "
            "call makes a single run a lottery. Only this model is deterministic here; the "
            "others were measured the way a user would run them.",
            "对评测来说，确定性很重要：一个每次调用都重新采样的引擎，跑一次等于抽一次奖。"
            "这里只有本模型是确定性的；其他引擎就按用户实际会用的方式测。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="reading">' + L("How to read one number on this page",
                                "这一页上的数字该怎么读") + '</h2>'
        '<div class="prose"><p>' + L(
            "Every number below is the product of the same four decisions. They are worth "
            "walking through once, because they are the four things to ask of any benchmark "
            "table, not just this one.",
            "下面每一个数字背后都是同样的四个决定。值得先走一遍，因为这四条适用于任何一张"
            "评测表，不只是这一张。") + '</p></div>'
        + readings +
        '</section>'

        '<section class="chapter">'
        '<h2 id="worked">' + L("What an error rate actually counts",
                               "一个错误率到底在数什么") + '</h2>'
        '<div class="prose">'
        '<p>' + L(
            "Here is the pipeline behind the number. A text-to-speech model is asked for audio, "
            "but nobody scores the audio directly: sound has no cheap, objective ruler. So a "
            "second model - a speech recogniser - listens to the audio and writes down what it "
            "heard. The score then compares two strings: what was written, and what the "
            "recogniser heard. It is a dictation test.",
            "先看清这个数字背后的流水线。给语音合成模型一段文字，它交出一段音频；但没有人"
            "直接给音频打分——声音没有又便宜又客观的尺子。于是让第二个模型（语音识别）去听"
            "这段音频，把它听到的写下来。打分比的就是两串文字：原文，和识别器听到的版本。"
            "这其实是一场听写测验。"
        ) + '</p>'
        '<p>' + L(
            "That is worth pausing on, because it explains most of the strange numbers on this "
            "site. A score of zero means the transcript matched the reference. It does not mean "
            "the audio was good.",
            "这句话值得停一下，因为本站大部分看起来奇怪的数字都由它解释。分数是零，只说明"
            "转写和原文对上了，不说明音频好。"
        ) + '</p>'
        '</div>'
        + fig(L("Two real sentences, counted", "两个真句子，数一遍"),
              worked_body,
              L(
                  "Both sentences are stored per sentence in the benchmark file, and the "
                  "arithmetic under each pair is recomputed from the strings on this page at "
                  "build time: if it disagreed with the recorded score, the build would fail.",
                  "两个句子都逐句存在评测文件里。每组下面那行算术，是构建时用这一页上的两串字"
                  "现算的：和记录值对不上，构建就会失败。"))
        + plain(L(
            "CER is a spelling test given to a transcriber, not a hearing test given to the "
            "voice. A low CER does not prove the audio is good; a high one does not prove it is "
            "bad. It proves one narrow thing: a recogniser, listening through its own ears, "
            "could write down something close to what was sent in.",
            "CER 是给「转写员」出的拼写测验，不是给「嗓子」做的听力测验。CER 低，不能证明"
            "音频好；CER 高，也不能证明音频差。它只证明一件很窄的事：识别器用它自己那对"
            "耳朵听完，能把收到的文字差不多写回来。"))
        + '<div class="prose" style="margin-top:22px"><p>' + L(
            "What that narrow property buys you: it is the property a speech system exists for - "
            "a listener can recover the text - and it is cheap enough to run on hundreds of "
            "sentences. What it cannot see is everything else. Whether the voice is pleasant, "
            "whether the tone was right (the <a href=\"journey.html#tone\">versions chapter</a> "
            "shows an error a transcript cannot see at all), whether the timing feels human: "
            "none of that is in the string.",
            "这么窄的一条性质，价值在哪里：它正是语音系统存在的理由——听的人能把文字还原"
            "出来——而且便宜到可以跑几百句。它看不见的是其余全部。声音好不好听、声调对不对（<a href=\""
            "journey.html#tone\">版本那一章</a>里有一个转写完全看不见的错误）、节奏像不像人："
            "这些都不在那串文字里。") + '</p></div>'
        + note(L(
            "Normalisation is not cheating. Without it, a comma would count as an error and two "
            "systems that read a sentence identically could score differently because one "
            "happened to punctuate the way the reference did. The scorer asks about words, not "
            "typography.",
            "规范化不是作弊。没有它，一个逗号就算一个错误，两个读得一模一样的系统会因为谁"
            "碰巧和原文标点一致而分数不同。尺子问的是词，不是排版。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="headline">' + L("The headline numbers", "主要的那几个数字") + '</h2>'
        '<div class="prose"><p>' + L(
            "Pick a metric. The bars show every system on the same sentences; the highlighted "
            "row is this model. Lower is better for error rates, higher is better for speed, "
            "recall and naturalness.",
            "选一个指标。条形图上是所有系统在同一批句子上的成绩，高亮的那一行是本模型。"
            "错误率越低越好，速度、召回和自然度越高越好。") + '</p></div>'
        + fig(L("Twelve system arms, one sentence set", "十二组系统，同一批句子"),
              '<div class="chart" data-chart="metrics"></div>',
              L(
                  "Read the shape, not the third decimal. Across all 12 arms — including 0.35B–1.9B "
                  "large models (<b>Qwen3-TTS-1.7B</b>, <b>Qwen3-TTS-0.6B</b>, <b>VoxCPM1.5</b>, "
                  "<b>CosyVoice2-0.5B</b>, <b>F5-TTS</b>) — <b>ShuoTTS v3.0.0 (28M single-file Rust)</b> "
                  "ranks <b>#1 overall</b> on Mandarin CER (<b>0.99 %</b> total / <b>0.98 %</b> core), "
                  "code-switch CER (<b>2.71 %</b>), and EN-term recall (<b>0.921</b>), running at "
                  "<b>39.5&times; (1T CPU)</b> vs <b>0.33–1.83&times; (NVIDIA T4 GPU)</b> for the large models. "
                  "Honest trade-off: the 0.35B–1.9B models lead on pure English WER (<b>0.31–0.39 %</b> vs "
                  "<b>0.78 %</b>) and support zero-shot voice cloning.",
                  "看形状，别看小数点后第三位。在全部 12 组系统（含 <b>Qwen3-TTS-1.7B</b>、<b>Qwen3-TTS-0.6B</b>、"
                  "<b>VoxCPM1.5</b>、<b>CosyVoice2-0.5B</b>、<b>F5-TTS</b> 五个 0.35B–1.9B 主流大模型）中，"
                  "<b>ShuoTTS v3.0.0（28M 单文件纯 Rust）</b>在普通话 CER（总计 <b>0.99 %</b> / 核心 <b>0.98 %</b>）、"
                  "中英混读 CER（<b>2.71 %</b>）与英文词召回（<b>0.921</b>）全部排第 1，单核 CPU <b>39.5&times;</b> "
                  "远超大模型在 T4 GPU 上的 <b>0.33–1.83&times;</b>。客观取舍：大参数模型在纯英文 WER（<b>0.31–0.39 %</b> "
                  "vs <b>0.78 %</b>）及零样本音色克隆上更具优势。"),
              table_html=fold(bench_table(systems, "zh_cer")))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="frontend">' + L("Model quality is not front-end quality",
                                 "模型好不好，和前端好不好不是一回事") + '</h2>'
        '<div class="prose">'
        '<p>' + L(
            "A Mandarin sentence with a date and a currency amount tests two completely "
            "different parts of a system: the acoustic model, and the program that turns text "
            "into phonemes. Averaging them hides which part failed.",
            "一句带日期和金额的普通话，同时考了系统的两个完全不同的部分：声学模型，和把文字"
            "变成音素的程序。把两者平均，就看不出到底是哪一部分坏了。") + '</p>'
        '<p>' + L(
            "The benchmark therefore splits the Mandarin set: 156 ordinary sentences, and 44 "
            "sentences whose difficulty is formatting - numbers, dates, currency, odd symbols. "
            "The result is the clearest single picture in this project.",
            "所以评测把普通话集拆成两半：156 句普通句子，和 44 句难在格式上的句子——数字、"
            "日期、金额、怪符号。结果是这个项目里最清楚的一张图。") + '</p>'
        '</div>'
        + fig(L("Two halves of one error rate", "一个错误率的两半"),
              '<div class="chart" data-chart="frontend"></div>',
              L(
                  "On ordinary text this model is close to its teacher and far ahead of the "
                  "other three engines. On formatting it is the only system whose error rate "
                  "goes <b>down</b> - because the runtime normalises those patterns before the "
                  "reading step, while the others hand them to the model raw.",
                  "普通文本上，本模型接近它的教师，远好于另外三个引擎。格式那一半，它是唯一"
                  "错误率<b>下降</b>的系统——因为运行时在进入读字环节之前就把这些模式规范化"
                  "了，而其他系统把原文直接丢给模型。"),
              table_html=data_table(L("system", "系统"), L("core CER (156)", "核心 CER（156 句）"), [
                  (s["name"], "%.2f %%" % s["zh_core_cer"]) for s in systems]))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="size">' + L("Speed and size", "速度和体积") + '</h2>'
        '<div class="prose"><p>' + L(
            "These are four different quantities that are easy to confuse. The <b>weight "
            "file</b> is what you download. The <b>runtime</b> adds the reading tables and the "
            "inference engine. The <b>install</b> is a fresh virtual environment (or standalone "
            "binary + data files for v2.0 Rust). <b>Peak memory</b> is what the process needs "
            "while it works.",
            "这是四个很容易混淆、但完全不同的量。<b>权重文件</b>是你下载下来的那个文件。"
            "<b>运行时</b>还要加上读音表和推理引擎。<b>安装体积</b>是一个全新的虚拟环境"
            "（v2.0 Rust 则是独立可执行文件 + 数据文件）。<b>峰值内存</b>是进程干活时最多占多少。") + '</p></div>'
        + fig(L("What each engine costs", "每个引擎要付出多少"),
              '<div class="chart" data-chart="sizes"></div>',
              L(
                  "Total install size, linear scale. In v1.2.1 (ONNX + Python), 8.1 MiB of weights "
                  "still expanded to a 374.7 MiB install and 1,570 MB bilingual RSS. <b>v2.0.0 "
                  "(pure Rust) removes Python, ONNX Runtime, spaCy and espeak-ng</b>: the entire "
                  "bilingual stack drops to <b>16.7 MiB</b> (22.4&times; smaller than v1.2.1, "
                  "85&times; smaller than Kokoro-82M, 228&times; smaller than MeloTTS) and "
                  "<b>98 MB</b> 400-utt RSS (<b>55.6 MB</b> for a single utterance).",
                  "总安装体积，线性刻度。在 v1.2.1（ONNX + Python）里，8.1 MiB 权重仍膨胀成 "
                  "374.7 MiB 安装与 1,570 MB 双语内存。<b>v2.0.0（纯 Rust）移除 Python、ONNX "
                  "Runtime、spaCy 与 espeak-ng 后</b>，完整双语栈降到 <b>16.7 MiB</b>（比 "
                  "v1.2.1 小 22.4 倍、比 Kokoro-82M 小 85 倍、比 MeloTTS 小 228 倍），"
                  "400 句批峰值内存仅 <b>98 MB</b>（单句 <b>55.6 MB</b>）。"),
              table_html=fold(table([L("system", "系统"), L("params", "参数量"),
                                     L("weights", "权重"), L("runtime", "运行时"),
                                     L("install", "安装"), L("peak RSS", "峰值 RSS"),
                                     L("speed", "速度")], [
                  ([esc(s["name"]),
                    "%.2f M" % s["params_m"],
                    "%.1f MiB" % s["weights_mib"],
                    "%.1f MiB" % s["runtime_mib"],
                    "%.1f MiB" % s["install_mib"],
                    "%d MB" % round(s["rss_mb"]),
                    "%.1f&times;" % s["rtf"]],
                   "ours" if s["id"] in ("v25_native", "v2_native", "ours") else "") for s in systems],
                  numeric=(1, 2, 3, 4, 5, 6))))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="teacher">' + L("Against its own teacher, on 600 sentences",
                                "和它自己的教师比，600 句") + '</h2>'
        '<div class="prose"><p>' + L(
            "The benchmark above compares engines. This comparison asks a different question: "
            "how much did distillation cost? Both arms ran on 600 held-out sentences the "
            "student never saw, scored by the same instruments.",
            "上面的评测是引擎之间的横向比较。这一组问的是另一个问题：蒸馏到底付出了多少"
            "代价？两组都在学生从未见过的 600 句留出集上跑，用同一套仪器打分。") + '</p></div>'
        + fig(L("Student versus teacher", "学生与教师"),
              '<div class="chart" data-chart="eval600"></div>',
              L(
                  "Four of six metrics favour the student, two favour the teacher. The pattern "
                  "is consistent with chapter 4: the student reads the input more carefully and "
                  "sounds slightly less natural. The teacher has no code-switch advantage left, "
                  "because it is the same front end on both arms.",
                  "六项指标里四项学生占优，两项教师占优。这个形状和第四章一致：学生把输入读得"
                  "更仔细，声音稍微没那么自然。教师在混读上已经没有优势，因为两组的文本前端"
                  "是同一个。"),
              table_html=table([L("metric", "指标"), L("this model", "本模型"),
                                L("teacher", "教师"), L("better", "谁更好")], [
                  ([esc(loc(m[0])) + '<span class="sub">' + esc(loc(m[5])) + '</span>',
                    fmt_eval(m[1], m[3]), ("-" if m[2] is None else fmt_eval(m[2], m[3])),
                    L("lower", "越低越好") if m[4] == "lower" else L("higher", "越高越好")],
                   "ours" if i == 0 else "")
                  for i, m in enumerate(FACTS["eval600"])], numeric=(1, 2)))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="where">' + L("Where the errors are", "错在哪儿") + '</h2>'
        '<div class="prose"><p>' + L(
            "Aggregates hide the shape of the problem. These tables break each language into "
            "sentence categories; darker cells are worse. Read a row, not a column: the "
            "question is which <i>kind</i> of sentence each system fails.",
            "平均值会盖住问题的形状。下面几张表把每种语言拆成句子类别，格子越深越差。"
            "要横着读一行，不要竖着读一列：真正的问题是每个系统<b>哪一种</b>句子读不好。"
        ) + '</p></div>'
        + fig(L("Mandarin by category (CER, %)", "普通话分类（CER，%）"),
              heat_table(systems, "zh", "CER"),
              L(
                  "Erhua (the r-suffix) and dialogue are hard for everyone. Numbers and short "
                  "phrases are where the front end separates systems: this model 0.12 % and "
                  "0.00 % against 7-17 % for engines that read digits literally.",
                  "儿化和对话对谁都不容易。数字和短句是前端拉开差距的地方：本模型 0.12 % 和 "
                  "0.00 %，而那些把数字逐字读出来的引擎在 7-17 %。"),
              kicker=t("table"))
        + fig(L("English by category (WER, %)", "英文分类（WER，%）"),
              heat_table(systems, "en", "WER"),
              L(
                  "English is close to solved for four of the five systems; PrimeTTS is behind, "
                  "mostly on spelled numbers. With 100 sentences the differences here are "
                  "within sampling noise except for that one column.",
                  "对五个系统里的四个来说，英文已经基本解决；PrimeTTS 落后，主要在拼读的数字"
                  "上。只有 100 句时，除了那一列，这里的差异都在抽样噪声之内。"),
              kicker=t("table"))
        + fig(L("Code-switch by category (CER, %)", "混读分类（CER，%）"),
              heat_table(systems, "cs", "CER"),
              L(
                  "Piper has no code-switch voice and is absent by construction, not by "
                  "failure. The interesting column is the last one - dense technical terms - "
                  "where the gap to the next engine is widest.",
                  "Piper 没有混读音色，它的缺席是设计使然，不是失败。有意思的是最后一列——"
                  "密集的技术术语——它和下一个引擎的差距在这里最大。"),
              kicker=t("table"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="caveats">' + L("What this table does not say", "这张表没有说的事") + '</h2>'
        + warn(L(
            "There is no listening panel. No human rated these systems, so no claim about "
            "\u201cwhich sounds better\u201d is made anywhere on this site. Naturalness is "
            "reported through an automated proxy and marked as such.",
            "没有听测小组。没有人给这些系统打过主观分，所以本站任何地方都不做「谁更好听」"
            "的断言。自然度只通过一个自动代理指标报告，并且明确标注了。"))
        + warn(L(
            "UTMOS is monotone in the length of silence: a system that leaves longer pauses "
            "scores higher on this stack (correlation +0.977). It ranks nothing between "
            "systems; the <a href=\"limits.html#utmos\">limits chapter</a> shows the curve.",
            "UTMOS 对静音长度是单调的：在这套系统上，停顿留得越长，分数越高（相关系数 "
            "+0.977）。它在系统之间排不了序；<a href=\"limits.html#utmos\">边界那一章</a>"
            "画了这条曲线。"))
        + warn(L(
            "Speed is one machine, one idle run. The harness refuses to measure when the "
            "machine is busy, but a phone or an x86 laptop will not reproduce these numbers.",
            "速度是一台机器、一次空载测量的结果。机器忙的时候评测脚本会拒绝开测，但手机或 "
            "x86 笔记本上复现不出这些数字。"))
        + warn(L(
            "Samples are small for English and code-switch (100 sentences each). A 0.1-point "
            "difference there is not a finding; a 2-point difference is.",
            "英文和混读的样本很小（各 100 句）。在那里 0.1 个百分点的差别不算发现，2 个"
            "百分点才算。"))
        + '<div class="prose" style="margin-top:28px"><p class="small">'
        + L("Full table, per-sentence scores and the harness: ", "完整表格、逐句得分和评测脚本：")
        + '<span class="mono">release/benchmarks/BENCHMARKS.md</span>, '
        '<span class="mono">release/benchmarks/table.json</span>. '
        + L("Set: 400 sentences, sha256 fadc4d50&hellip;", "句集：400 句，sha256 fadc4d50&hellip;")
        + '</p></div>'
        '</section>'

        + check([
            (L("The model said the right sound but wrote the wrong character. Did CER go up?",
               "模型读音是对的，写出来的字却错了——CER 会不会涨？"),
             L("Yes. The scorer compares symbols, not sounds. In zh-142 both characters are "
               "read t&#257; (ta1), so the audio is identical, and the count is still one wrong "
               "character out of twelve: 8.33 %.",
               "会。尺子比的是符号，不是声音。zh-142 里两个字都读 t&#257;（ta1），音频一模"
               "一样，计数照样是十二个字错一个：8.33 %。")),
            (L("This model trails its teacher on ordinary Mandarin and leads on numbers and "
               "symbols. Which half of the system does each half of the set test?",
               "本模型在普通普通话上落后教师，在数字和符号上领先。这两半句子各自考的是系统的"
               "哪一部分？"),
             L("The 156 ordinary sentences test the acoustic model: given clean phonemes, how "
               "well does it turn them into sound. The 44 formatting sentences test the text "
               "front end: whether digits, dates and symbols become the right words before the "
               "model ever sees them. It is 1.58 % against the teacher's 1.13 % on the first "
               "half, and the front end is where it wins.",
               "156 句普通句子考的是声学模型：给一串干净的音素，它能不能好好变成声音。"
               "44 句格式句考的是文本前端：数字、日期、符号有没有在模型看到之前就变成正确"
               "的词。前半部分它 1.58 % 对教师的 1.13 %，而赢的地方在前端。")),
            (L("English is measured on 100 sentences and two systems differ by 0.1 points. "
               "What can you conclude?",
               "英文只用 100 句来量，两个系统差 0.1 个百分点。你能得出什么结论？"),
             L("Nothing yet. One sentence is worth about a percentage point, so 0.1 points is "
               "a tenth of one sentence - inside sampling noise. The project's rule is to call "
               "that \u201cnot proven\u201d, never \u201cthe same\u201d, and to ask for a gap "
               "of around two points before treating it as a finding.",
               "暂时什么都得不出。一句话大约值一个百分点，0.1 个百分点就是十分之一句——"
               "在抽样噪声里。这个项目的规矩是：这种差别只能说「没被证明」，不能说「一样」，"
               "而且要接近 2 个百分点的差距才当作发现。")),
        ])
    )
    return page_layout(body, blob), ""


# --------------------------------------------------------------------------
# Versions
# --------------------------------------------------------------------------
def _layers_svg(active):
    """Where a release changed: the weights, the front end, the runtime.

    One diagram, three layers, one of them lit. Used inside the stepper so the reader sees the
    same picture five times with a different row highlighted, which is the whole point: a
    version number says a file changed, not which layer of the system changed.
    """
    rows = [
        ("weights", L("WEIGHTS", "权重"),
         L("the 8.46 MB ONNX file", "8.46 MB 的 ONNX 文件")),
        ("front end", L("FRONT END", "文本前端"),
         L("text to phonemes - a pip package", "文字到音素——一个 pip 包")),
        ("runtime", L("RUNTIME", "运行时"),
         L("the process that loads and runs the file", "加载并运行这个文件的进程")),
    ]
    s = ['<svg class="diagram" viewBox="0 0 520 170" width="100%" role="img" aria-label="'
         + esc(L("Three layers a release can change: the weight file, the text front end, the "
                 "runtime",
                 "一次发布可能改动的三层：权重文件、文本前端、运行时")) + '">']
    for i, (key, name, sub) in enumerate(rows):
        y = 6 + i * 54
        if active == "all" or key == active:
            box = ('style="fill:var(--accent-soft);stroke:var(--accent)" stroke-opacity="0.6"')
            ink = 'style="fill:var(--ink)"'
        else:
            box = ('fill="currentColor" fill-opacity="0.04" stroke="currentColor" '
                   'stroke-opacity="0.18"')
            ink = 'fill="currentColor" fill-opacity="0.55"'
        s.append('<rect x="1" y="' + str(y) + '" width="518" height="44" rx="8" '
                 'stroke-width="1" ' + box + '/>')
        s.append('<text x="18" y="' + str(y + 19) + '" font-size="13" font-weight="600" '
                 'letter-spacing="1" ' + ink + '>' + esc(name) + '</text>')
        s.append('<text x="18" y="' + str(y + 35) + '" font-size="11" fill="currentColor" '
                 'fill-opacity="0.6">' + esc(sub) + '</text>')
    s.append('</svg>')
    return "".join(s)


def page_journey():
    reset_figs()

    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">' + L("Chapter 05 - Versions", "第 05 章 · 版本") + '</div>'
        '<h1>' + L("What changed, and what did not", "改了什么，没改什么") + '</h1>'
        '<p class="lede">' + L(
            "Seven deliveries across weights, reading layer and runtime. v1.x refined an 8M "
            "Kokoro student; v2.0.0 rebuilt the runtime in pure Rust; v3.0.0 replaced all three "
            "layers inside one 29.94 MiB P8M2 file. Keeping what changed visible is the point of this chapter.",
            "横跨权重、读音层与运行时的七次交付：v1.x 打磨 8M Kokoro 学生；v2.0.0 用纯 Rust 重写运行时；"
            "v3.0.0 在单个 29.94 MiB P8M2 文件里同时革新全部三层。把「到底改了哪一层」保持可见，就是这一章的用意。") + '</p>'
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

    weight_bytes = fmt_int(FACTS["weights_bytes"])

    versions = stepper([
        (L("A version number is a promise about a file", "版本号，是关于一个文件的承诺"),
         '<p>' + L(
             "v1.0.0, 14 November. One int8 ONNX file of " + weight_bytes + " bytes, two voices, "
             "code-switching inside a sentence, 6/6 acceptance gates. Everything after this date "
             "is measured against this file.",
             "v1.0.0，11 月 14 日。一个 " + weight_bytes + " 字节的 int8 ONNX 文件，两个音色，"
             "句内中英混读，验收门 6/6 全过。从那以后所有事情都是拿这个文件当基准量出来的。"
         ) + '</p>' + _layers_svg("weights")),
        (L("v1.1.0 changed the weights - and the voice", "v1.1.0 换了权重，也换了音色"),
         '<p>' + L(
             "The Mandarin voice moved from zf_002 to zf_023 after a listening test, and the "
             "whole network was retrained with the same recipe. Speaker similarity to the target "
             "voice: 0.9493. But UTMOS on Mandarin dropped 0.13. The choice came from ears, not "
             "from a metric - which is exactly why it is labelled a different voice and not a "
             "better model.",
             "听过一轮之后，普通话音色从 zf_002 换成 zf_023，整网用同一套配方重训。对目标"
             "音色的说话人相似度 0.9493。但普通话 UTMOS 掉了 0.13。这个选择是耳朵定的，不是"
             "指标定的——所以它被标成「换了个音色」，而不是「模型更好」。"
         ) + '</p>' + _layers_svg("weights")),
        (L("v1.1.1 changed no weights at all", "v1.1.1 权重一个字节都没换"),
         '<p>' + L(
             "A reading layer for the cases the front end used to get wrong (tone sandhi, "
             "polyphones). Word-reading accuracy on the 515 attributable readings: 76.89 % to "
             "95.15 % (94.59 % counting all 518). The weight file is the same " + weight_bytes +
             " bytes. Same model, better input.",
             "针对前端原来读错的地方加了一层读音规则（变调、多音字）。515 条可归属读音上的"
             "字音准确率从 76.89 % 升到 95.15 %（把 518 条都算上是 94.59 %）。权重文件还是"
             "那 " + weight_bytes + " 字节。模型没变，送进模型的输入变好了。"
         ) + '</p>' + _layers_svg("front end")),
        (L("v1.2.0 changed the weights again - in one half", "v1.2.0 又换了权重，但只换了一半"),
         '<p>' + L(
             "Only the text side was retrained, with a new objective for the pitch curve. Third "
             "tone read as fourth tone: 17.90 % to 5.79 %; the audio-side check: 2.28 % to "
             "0.97 %. The decoder, the voices and the front end are untouched - which is why "
             "the fix is narrow enough to believe.",
             "只重训了文本端，并给音高曲线换了一个目标函数。三声读成四声：17.90 % 降到 "
             "5.79 %；音频侧复核：2.28 % 降到 0.97 %。解码器、音色、前端都没动——所以这个"
             "修法足够窄，窄到可以相信。"
         ) + '</p>' + _layers_svg("weights")),
        (L("v1.2.1 changed nothing in the file", "v1.2.1 文件里什么都没改"),
         '<p>' + L(
             "The weights are byte-identical to v1.2.0. What changed is the runtime: the "
             "English front end now loads lazily (peak memory 953 to 567 MB), the pauses between "
             "segments are trimmed (810 to 150 ms), and unreadable input is reported instead of "
             "silently dropped. Do not expect different audio; expect a smaller process and "
             "fewer dead gaps.",
             "权重和 v1.2.0 逐字节相同。改的是运行时：英文前端改成惰性加载（峰值内存 953 "
             "降到 567 MB）、段与段之间的停顿被裁掉（810 毫秒降到 150 毫秒）、读不了的输入"
             "改成报错而不是静默丢弃。不要指望声音有变化；变化在进程更小、死气更少。"
         ) + '</p>' + _layers_svg("runtime")),
        (L("v2.0.0 replaced the entire runtime stack with pure Rust", "v2.0.0 用纯 Rust 替换了整套运行时"),
         '<p>' + L(
             "Same v1.2 7.885M parameters, repacked into 8.14 MB .p8m with per-row int8 scales "
             "plus a 7.83 MB mmap PG2P dictionary (100.00 % Mandarin parity on 16,200 sentences, "
             "340/340 B1 parity) and a bespoke 7-op Rust engine + O(1) Dirichlet-kernel DSP. "
             "Zero Python, zero ONNX Runtime, zero spaCy, zero espeak-ng, zero GPL. Full stack "
             "drops 22.4&times; (374.7 to 16.7 MiB), bilingual RSS drops 16.1&times; (1,570 to "
             "98 MB; 55.6 MB single utterance), load drops 17&times; (260 to 15.4 ms), and "
             "1-thread speed reaches 76.6&times; (Accelerate) / 50.4&times; (pure Rust).",
             "沿用同一套 v1.2 7.885M 参数，按行 int8 缩放重打包为 8.14 MB .p8m，配 7.83 MB "
             "分块压缩 mmap 双语词库 PG2P（16,200 句普通话 100.00% 一致、340/340 B1 一致）与 "
             "7 算子纯 Rust 引擎 + O(1) 狄利克雷核 DSP。零 Python、零 ONNX Runtime、零 spaCy、"
             "零 espeak-ng、零 GPL。全栈缩小 22.4 倍（374.7 → 16.7 MiB）、双语内存降 16.1 倍"
             "（1,570 → 98 MB；单句 55.6 MB）、冷加载快 17 倍（260 → 15.4 ms）、单核速度达 "
             "76.6&times;（Accelerate）/ 50.4&times;（纯 Rust）。"
         ) + '</p>' + _layers_svg("runtime")),
        (L("v3.0.0 replaced all three layers inside ONE 29.94 MiB file", "v3.0.0 在单个 29.94 MiB 文件里同时革新三层"),
         '<p>' + L(
             "Instead of patching Kokoro's ceiling, v3.0.0 rebuilt the front end (Mainland neural "
             "g2pO 1.99M, zero jieba/pypinyin), the acoustic model (4-step S3-v2 Harmonic-Sharp "
             "Flow-Matching DiT distilled from Qwen3-TTS-1.7B V7c), and the vocoder (official MIT "
             "Vocos-24kHz INT8) inside ONE self-contained P8M2 file. Mandarin CER drops to 0.99 % "
             "(0.98 % core text — beating Kokoro-82M's 1.13 %), English WER is 0.78 %, code-switch "
             "CER is 2.71 % (0.921 EN recall), at 39.5&times; RT (1T) and 63.8 MB single-utt RSS.",
             "不再在 Kokoro 天花板里打补丁：v3.0.0 把读音前端（大陆神经 g2pO 1.99M，彻底去掉 jieba/pypinyin）、"
             "声学主干（Qwen3-TTS-1.7B V7c 蒸馏的 4 步 S3-v2 Harmonic-Sharp 流匹配 DiT）和声码器（原版 MIT "
             "Vocos-24kHz INT8）三合一装进单个 P8M2 文件。普通话 CER 跌至 0.99 %（核心正文 0.98 %，超越 "
             "Kokoro-82M 的 1.13 %）、英文 WER 0.78 %、混读 CER 2.71 %（召回 0.921），单核 39.5&times;、"
             "单句内存 63.8 MB。"
         ) + '</p>' + _layers_svg("all")),
    ], caption=L(
        "Three kinds of change, one column of version numbers: the weights, the text front "
        "end, the runtime. \u201cNewer\u201d means later, not automatically better on every axis.",
        "三种完全不同的改动挤在同一列版本号里：权重、文本前端、运行时。所谓「更新」，意思"
        "是更晚，不代表每条轴都自动更好。"))

    body = (
        '<section class="chapter">'
        '<h2 id="timeline">' + L("Seven deliveries", "七次交付") + '</h2>'
        '<div class="prose"><p>' + L(
            "A version number here follows the <b>deliverable</b>, not the commit. Each line "
            "below is a release that someone could download and use; between them lie weeks of "
            "work recorded in the change log.",
            "这里的版本号跟的是<b>交付物</b>，不是某一次提交。下面每一行都是别人可以下载、"
            "可以直接用的发布；行与行之间是变更记录里记着的、以周计的工作。") + '</p></div>'
        '<div class="timeline">' + "".join(items) + '</div>'
        '</section>'

        '<section class="chapter">'
        '<h2 id="versiontable">' + L("How to read a version table", "版本表该怎么读") + '</h2>'
        '<div class="prose"><p>' + L(
            "A version number tells you that something changed; it never tells you what. Three "
            "very different kinds of change are hiding in the six rows above, and reading them "
            "as one axis - newer is better - is the mistake this chapter exists to prevent.",
            "版本号只告诉你「有东西变了」，从来不告诉你变的是什么。上面那六行里藏着三种完全"
            "不同的改动；把它们当成一根「越新越好」的轴来读，正是这一章想拦住的错误。"
        ) + '</p></div>'
        + versions +
        '</section>'

        '<section class="chapter">'
        '<h2 id="tone">' + L("The tone fix, in one chart", "修声调，一张图") + '</h2>'
        '<div class="prose">'
        '<p>' + L(
            "Mandarin has four tones plus a neutral one, and they are carried by the "
            "<b>shape</b> of the pitch curve, not by a different sound. Getting a tone wrong "
            "keeps the word intelligible to a reader but wrong to a listener, and speech "
            "recognition is almost blind to it: an automatic scorer that only reads the "
            "transcript cannot see the error at all.",
            "普通话有四个声调，外加一个轻声，它们靠的是音高曲线的<b>形状</b>，不是另一个"
            "音。声调读错，字在纸面上仍然认得出，在耳朵里却是错的；而语音识别几乎看不见它："
            "一个只读转写的自动评分器，根本看不到这个错误。") + '</p>'
        '<p>' + L(
            "So the problem had to be measured twice - once as a reading question and once on "
            "the audio itself - and both measurements agreed on the same fix, which retrained "
            "only the text side.",
            "所以这个问题必须量两遍：一遍问读音，一遍直接量音频。两次测量指向同一个修法，"
            "而它只重训了文本端。") + '</p>'
        '</div>'
        + fig(L("Four tones, four shapes", "四个声调，四种形状"),
              tone_contour(),
              L(
                  "Schematic, not measured: the textbook contours of the four tones on five "
                  "pitch levels. The third tone dips and then rises; flatten the dip and the "
                  "rise, and what is left looks a lot like the falling fourth tone - which is "
                  "exactly the confusion the next chart counts.",
                  "示意图，不是实测：四个声调在五个音高水平上的教科书曲线。三声先降后升；"
                  "把这一降一升抹平，剩下的形状和下降的四声很像——下一张图数的正是这个混淆。"))
        + fig(L("Third tone read as fourth tone: before and after", "三声读成四声：改前与改后"),
              '<div class="chart" data-chart="tone"></div>',
              L(
                  "A drop from 17.90 % to 5.79 % of third-tone syllables, measured on the "
                  "international test set; the audio-side check moved from 2.28 % to 0.97 %. "
                  "Same decoder, same voices, same front end.",
                  "三声音节被读成四声的比例从 17.90 % 降到 5.79 %，测的是国际测试集；音频"
                  "侧复核从 2.28 % 降到 0.97 %。解码器、音色、前端全都没变。"),
              table_html=data_table(L("check", "测法"), L("error rate", "错误率"), [
                  (L("reading side, v1.1", "读音侧，v1.1"), "17.90 %"),
                  (L("reading side, v1.2", "读音侧，v1.2"), "5.79 %"),
                  (L("audio side, v1.1", "音频侧，v1.1"), "2.28 %"),
                  (L("audio side, v1.2", "音频侧，v1.2"), "0.97 %")]))
        + note(L(
            "This release deliberately does <b>not</b> claim better sound. The pre-registered "
            "listening bar was not met, and the change was made for correctness. It is the "
            "cleanest example in the project of a fix that is measurable, narrow and honestly "
            "labelled.",
            "这次发布刻意<b>不</b>声称更好听。预注册的听测判据没有达到，这个改动是为了"
            "「读对」，不是为了「好听」。它是整个项目里最干净的一个例子：可测量、影响面窄、"
            "标签诚实。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="nothing">' + L("One release changed no weights at all", "有一次发布没动一个权重")
        + '</h2>'
        '<div class="prose">'
        '<p>' + L(
            "v1.2.1 ships the byte-identical weight file from v1.2. Three runtime changes "
            "produced the whole gain:",
            "v1.2.1 交付的权重文件和 v1.2 逐字节相同。全部收益来自三处运行时改动：") + '</p>'
        '<ul>'
        '<li><b>' + L("The English front end loads lazily.", "英文前端改成惰性加载。") + '</b> '
        + L("A Mandarin-only process never pays for the English library: peak memory 953 MB "
            "&rarr; 567 MB.",
            "只跑普通话的进程，永远不用为英文那一套库付账：峰值内存 953 MB &rarr; 567 MB。")
        + '</li>'
        '<li><b>' + L("Pauses inside long text are trimmed.", "长文本内部的停顿被裁掉。") + '</b> '
        + L("Only the inner edges of segments are cut, so a single-sentence request is "
            "untouched: pause between segments 810 ms &rarr; 150 ms.",
            "只裁每段靠内侧的边，所以单句请求一个样本都不动：段间停顿 810 ms &rarr; 150 ms。")
        + '</li>'
        '<li><b>' + L("Unreadable input is reported, not dropped.", "读不了的输入改成报错，不再"
                                                               "丢弃。") + '</b> '
        + L("Strict mode remains the default; a tolerant mode repairs what it can and records "
            "what it removed.",
            "strict 仍然是默认；tolerant 模式能修的就修，修不掉记进日志。")
        + '</li>'
        '</ul>'
        '<p>' + L(
            "This is the least glamorous and most reusable lesson of the project: some of the "
            "user-visible quality lives outside the model, where it costs nothing in file size "
            "or speed.",
            "这是整个项目里最不性感、也最可复用的一个教训：一部分用户能感觉到的品质，活在"
            "模型之外，而且既不多占文件体积，也不拖慢速度。") + '</p>'
        '</div>'
        + warn(L(
            "Do not judge this release by UTMOS. On this stack UTMOS rewards longer silences, so "
            "trimming pauses <i>lowers</i> the score while making the audio better. The "
            "decision was made on the physical measurement and a listening check instead.",
            "别用 UTMOS 来判这次发布。在这套系统上 UTMOS 奖励更长的静音，所以裁掉停顿反而会"
            "<i>拉低</i>分数，尽管音频变好了。这次的决定是靠物理量和一个小的听测做出来的。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="beyond">' + L("Deliverables that are not weights", "不是权重的交付物") + '</h2>'
        '<div class="grid three">'
        '<div class="card"><span class="tag">' + L("in the browser", "在浏览器里") + '</span>'
        '<h4>' + L("A demo that runs the same file", "跑同一个文件的演示页") + '</h4><p>'
        + L("The int8 graph runs in a browser tab through WebAssembly - no server. The Chinese "
            "reading step is ported to JavaScript and verified character for character against "
            "the Python one.",
            "int8 计算图通过 WebAssembly 在浏览器标签页里跑，不需要服务器。中文读字这一步"
            "被移植成 JavaScript，并和 Python 版本逐字符核对过。") + '</p></div>'
        '<div class="card"><span class="tag">' + L("in the repository", "在仓库里") + '</span>'
        '<h4>' + L("A reproducible benchmark", "可复现的评测") + '</h4><p>'
        + L("400 fixed sentences, five engines, stored per-sentence scores, and a harness that "
            "refuses to measure on a busy machine.",
            "400 句固定句子、五个引擎、逐句存档的得分，以及一个在机器忙时拒绝开测的评测"
            "脚本。") + '</p></div>'
        '<div class="card"><span class="tag">' + L("for reviewers", "给评审的人") + '</span>'
        '<h4>' + L("Frozen manifests", "冻结的数字清单") + '</h4><p>'
        + L("Every published number is pinned to a file hash, so \u201cthe model changed\u201d "
            "is a checkable statement rather than a claim in a changelog.",
            "每个公开的数字都钉在一个文件哈希上，于是「模型变了」是一句可以核对的话，而不是"
            "变更日志里的一句自称。") + '</p></div>'
        '</div></section>'

        + check([
            (L("Which release could not possibly change how the model sounds?",
               "哪一次发布不可能改变模型听起来的样子？"),
             L("v1.2.1. Its weights are byte-identical to v1.2.0, and the runtime changes "
               "touch memory and the pauses between segments, not the samples for a single "
               "sentence. v1.1.1 also shipped the same weight bytes - but it changed which "
               "phonemes reached the model, so it could change the audio, and it did.",
               "v1.2.1。它的权重和 v1.2.0 逐字节相同，而运行时改动碰的是内存和段间停顿，"
               "不是单句的采样点。v1.1.1 交付的权重字节也一样——但它改变了送进模型的音素，"
               "所以声音可以变，事实上也变了。")),
            (L("v1.1.0 changed to a voice that a listening test preferred, and UTMOS on "
               "Mandarin fell 0.13. Was that a regression?",
               "v1.1.0 换成听测更偏好的音色，普通话 UTMOS 掉了 0.13。这是回退吗？"),
             L("Not in the sense the release claims. It is a different voice, not a better "
               "model - that is how the release labels it - and the naturalness proxy moved "
               "the other way. \u201cNewer\u201d is a statement about time, not about "
               "quality, which is why every line in the timeline above carries its own caveat.",
               "不是发布所声称的那种回退。它换的是音色，不是把模型变好——发布自己就是这么"
               "标的——而自然度代理指标往相反的方向动了。所谓「更新」说的是时间，不是品质"
               "，所以上面时间轴上每一行都自带一条注意事项。")),
            (L("Name the three layers a new version can touch, and one that can change while "
               "the file's bytes stay identical.",
               "说出一次新版本可能改动的三层，以及哪一层可以在文件字节完全不变的情况下改变。"),
             L("The weights (the ONNX file), the text front end (the reading layer that "
               "decides what is said), and the runtime (the process that runs the file). The "
               "runtime can change memory, latency and the silence between segments without "
               "touching a single byte of the model.",
               "权重（ONNX 文件）、文本前端（决定「说什么」的读音层）、运行时（把文件跑起来"
               "的进程）。运行时可以在模型一个字节都不改的情况下，改变内存、延迟和段间静音。")),
        ])
    )
    return page_layout(body, blob), ""


# --------------------------------------------------------------------------
# Limits
# --------------------------------------------------------------------------
def page_limits():
    reset_figs()

    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">' + L("Chapter 06 - Limits", "第 06 章 · 边界") + '</div>'
        '<h1>' + L("What it cannot do, and how to read numbers", "它做不到什么，数字该怎么读")
        + '</h1>'
        '<p class="lede">' + L(
            "A benchmark is a claim with a shape. This chapter lists the edges of this model, "
            "then explains the four measurements used everywhere else on the site.",
            "一张评测表是一个有形状的论断。这一章先列出这个模型的边界，再解释本站其他地方"
            "处处在用的那四种测量。") + '</p>'
        '</div>'
    )

    terms = [
        (L("phoneme", "音素"),
         L("The smallest unit of sound that distinguishes words. Mandarin syllables also carry "
           "a tone; English syllables carry stress.",
           "能区分词义的最小声音单位。普通话音节还带声调，英文音节带重音。")),
        (L("G2P", "G2P"),
         L("Grapheme-to-phoneme: the program that turns written text into phonemes. A separate "
           "pip package here, not part of the model file.",
           "字形到音素（grapheme-to-phoneme）：把写下来的文字变成音素的程序。在这里它是一个"
           "独立的 pip 包，不在模型文件里。")),
        (L("front end", "前端"),
         L("Everything between typed text and the model file: normalisation and G2P. It is "
           "installed with pip and carries the reading dictionaries, which is why the process is "
           "hundreds of megabytes while the file is 8.46 MB.",
           "从敲下的文字到模型文件之间的那一层：规范化和 G2P。它随 pip 装进来，还带着读音"
           "词典——所以进程有几百 MB，而文件只有 8.46 MB。")),
        (L("text normalisation", "文本规范化"),
         L("Rewriting what is written into what is said: a year becomes the spoken words for "
           "that year, a currency symbol becomes the currency word, an odd symbol becomes a "
           "name. It runs before G2P, and it often decides whether a date is read correctly.",
           "把「写出来的」改写成「读出来的」：年份变成那一年的读法，货币符号变成货币单位的"
           "读法，怪符号换成名字。它在 G2P 之前跑，一个日期读得对不对，往往在这一步就定了。")),
        (L("code-switch", "中英混读"),
         L("Switching language inside one sentence - \u201c帮我 check 一下 latency\u201d. Both "
           "languages share one phoneme vocabulary here, so the switch is a property of the "
           "text front end, not of a second model.",
           "在一句话内部换语言，比如「帮我 check 一下 latency」。这里两种语言共用一套音素"
           "表，所以这个切换是文本前端的性质，不是靠第二个模型。")),
        (L("distillation", "蒸馏"),
         L("Training a small model to imitate a larger one&rsquo;s outputs and internal "
           "measurements. The ceiling is the teacher.",
           "训练一个小模型去模仿大模型的输出和内部中间量。天花板就是教师。")),
        (L("text side", "文本端"),
         L("The half of the model file that turns phoneme ids into a duration per phoneme plus "
           "pitch, energy and a feature vector: 4.23 M of the 7.885 M parameters. It decides "
           "when things happen, not what they sound like.",
           "模型文件里把音素 id 变成「每个音素多长」以及音高、能量和特征向量的那一半："
           "7.885 M 参数里的 4.23 M。它决定「什么时候发生什么」，不决定「听起来是什么样」。")),
        (L("decoder", "解码器"),
         L("The half that turns those measurements into a waveform: 3.65 M parameters, an "
           "inverse-STFT head, with seeded noise as an explicit graph input.",
           "把那些测量值变回波形的另一半：3.65 M 参数，一个逆 STFT 头，噪声是计算图的显式"
           "输入（带种子）。")),
        (L("voice", "音色"),
         L("The timbre, chosen by one input to the graph. This release ships two - zf_023 for "
           "Mandarin, af_heart for English - and the voice also decides which language a "
           "sentence is normalised and read in.",
           "音色，由计算图的一个输入选定。这次发布带两个：普通话 zf_023、英文 af_heart。"
           "音色同时决定一句话按哪种语言规范化、按哪种语言读。")),
        (L("hot start", "热启动"),
         L("Initialising training from another model&rsquo;s weights instead of random values, "
           "so the model does not relearn what is already known.",
           "用另一个模型的权重初始化训练，而不是从随机值开始，这样模型不用把已知的东西再学"
           "一遍。")),
        (L("int8", "int8"),
         L("Storing each weight in one byte instead of four. The file shrinks about 4x; the "
           "arithmetic still runs in 32-bit float.",
           "每个权重用一个字节存，而不是四个。文件缩小约 4 倍；运算仍然在 32 位浮点里做。")),
        (L("ONNX", "ONNX"),
         L("The file format the model ships in: a computation graph plus weights, executed by "
           "ONNX Runtime (or, in a browser, by WebAssembly). The 8.46 MB file on this site is "
           "an int8 ONNX graph.",
           "模型发布的文件格式：一张计算图加权重，由 ONNX Runtime 执行（在浏览器里则由 "
           "WebAssembly 执行）。本站这个 8.46 MB 的文件就是一张 int8 ONNX 计算图。")),
        (L("CER / WER", "CER / WER"),
         L("Character error rate and word error rate: the edit distance between what was said "
           "and what a speech recogniser heard, divided by the length of the reference. Lower "
           "is better. It counts symbols, not sounds - the <a href=\"benchmarks.html#worked\">"
           "benchmarks chapter</a> works through two real examples.",
           "字符错误率与词错误率：说的内容和语音识别听到的内容之间的编辑距离，除以参考文本"
           "的长度。越低越好。它数的是符号，不是声音——<a href=\"benchmarks.html#worked\">"
           "评测那一章</a>用两个真实例子把它一步步数了一遍。")),
        (L("edit distance", "编辑距离"),
         L("The number of single-character insertions, deletions and substitutions needed to "
           "turn one string into another. Every error rate on this site is an edit distance "
           "divided by a length.",
           "把一个字符串变成另一个，需要多少次单字符的插入、删除或替换。本站每一个错误率都是"
           "「编辑距离除以长度」。")),
        (L("English-word recall", "英文词召回"),
         L("Of the English terms mixed into the Chinese, the share that the transcript kept as "
           "English. It is reported next to CER because a word can be counted as an error and "
           "still be heard.",
           "混进中文里的英文术语，有多少在转写里仍然以英文形式保留下来。它和 CER 并排报，"
           "因为一个词可能被记成错误，同时仍然被听见了。")),
        (L("UTMOS", "UTMOS"),
         L("An automated naturalness score trained on human ratings. Useful inside one "
           "instrument, not comparable across projects - and on this stack it rewards longer "
           "silences.",
           "一个用真人评分训练出来的自动自然度分数。在同一把尺子内部有用，跨项目不可比——"
           "而且在当前这套系统上，它奖励更长的静音。")),
        (L("MOS", "MOS"),
         L("Mean opinion score: the average of human 1-5 naturalness ratings. Expensive, and "
           "the only instrument that actually answers \u201cdoes it sound better\u201d. No MOS "
           "panel was run for this project, so every naturalness number on this site is an "
           "automated proxy and is labelled that way.",
           "平均主观意见分：真人按 1-5 分打自然度，再取平均。贵，而且是唯一真正回答「是不是"
           "更好听」的仪器。这个项目没有做 MOS 听测，所以本站所有自然度数字都是自动代理"
           "指标，并且都标注了。")),
        (L("monotone", "单调"),
         L("Always moving in one direction, never turning back. On this stack UTMOS rises with "
           "every extra millisecond of inserted pause - no turning point anywhere, which is why "
           "the dependence is so easy to miss.",
           "只朝一个方向走，从不回头。在这套系统上，插入的停顿每多一毫秒，UTMOS 就高一点"
           "——中间没有任何拐点，所以这种依赖特别容易被漏掉。")),
        (L("CAM++ speaker similarity", "CAM++ 说话人相似度"),
         L("Cosine similarity between speaker embeddings. 0.94 here means the student sounds "
           "like the teacher&rsquo;s voice; 1.0 would be identical.",
           "说话人嵌入之间的余弦相似度。这里的 0.94 表示学生的声音像教师的音色；1.0 就是"
           "完全一样。")),
        (L("real-time factor (RTF)", "实时率（RTF）"),
         L("Seconds of audio produced per second of wall clock. 35x means thirty-five seconds "
           "of speech per second of compute.",
           "每秒实际耗时能产出多少秒音频。35 倍就是每秒算力产出三十五秒语音。")),
        (L("held-out set", "留出集"),
         L("Sentences never seen during training. Every number on this site comes from held-out "
           "sentences.",
           "训练时从未见过的句子。本站每个数字都来自留出集。")),
        (L("deterministic", "确定性"),
         L("Same request, same bytes out. This model is deterministic once the noise seed is "
           "fixed; most engines in the benchmark are not, which is why a single run of them is "
           "a lottery.",
           "同样的请求，逐字节同样的输出。固定噪声种子之后，本模型是确定性的；评测里大多数"
           "引擎不是，所以跑一次等于抽一次奖。")),
        (L("peak RSS", "峰值 RSS"),
         L("The largest amount of memory the whole process used. Not the model file.",
           "整个进程用过的最大内存量。不是模型文件的大小。")),
        (L("baseline manifest", "基准清单"),
         L("A frozen file listing hashes and key numbers for a release, so a later run can "
           "prove nothing drifted.",
           "一个冻结的文件，记下一次发布的哈希和关键数字，好让后来的运行能证明什么都没有"
           "漂移。")),
        (L("WebAssembly", "WebAssembly"),
         L("A portable binary format that runs inside a browser tab. The int8 graph runs there "
           "through it, with no server: the demo and the Python runtime share one weight file.",
           "一种能在浏览器标签页里跑的可移植二进制格式。int8 计算图就是通过它跑起来的，"
           "不需要服务器：演示页和 Python 运行时共用同一份权重文件。")),
        (L("Flow Matching (S3-v2)", "流匹配（Flow Matching）"),
         L("A generative method that turns random noise into a clean Mel spectrogram along a "
           "straight learned path. v3.0.0 distills 8-step guidance down to 4 steps so it runs at "
           "39.5&times; real time on one CPU thread.",
           "一种沿着学出来的直线路径把随机噪声变成清晰 Mel 频谱的生成方法。v3.0.0 将 8 步引导蒸馏至 "
           "4 步，在单核 CPU 上跑到 39.5&times; 实时。")),
        (L("g2pO", "g2pO（神经多音字前端）"),
         L("The 1.99M INT8 4-layer RoPE Conformer inside v3.0.0 that predicts Mainland Mandarin "
           "readings from full sentence context in 0.86 ms, eliminating jieba and pypinyin.",
           "内置于 v3.0.0 的 1.99M INT8 4 层 RoPE Conformer，看整句上下文在 0.86 ms 内判出大陆普通话"
           "多音字读音，彻底淘汰 jieba 与 pypinyin。")),
        (L("Vocos-24kHz", "Vocos-24kHz"),
         L("An MIT-licensed ConvNeXt-iSTFT neural vocoder (13.53M, INT8 13.04 MB) used untouched "
           "inside v3.0.0 to turn 93.75 Hz Mel frames into clean 24 kHz audio.",
           "MIT 许可的 ConvNeXt-iSTFT 神经声码器（13.53M，INT8 13.04 MB），v3.0.0 原版量化使用，"
           "将 93.75 Hz Mel 帧稳定还原为干净的 24 kHz 波形。")),
        (L("P8M2", "P8M2 单文件格式"),
         L("Paradee's 64-byte-aligned zero-copy mmap bundle format for v3.0.0: packs g2pO, "
           "S3-v2, Vocos and auxiliary tables into one 29.94 MiB file requiring no --g2p argument.",
           "ShuoTTS v3.0.0 的 64 字节对齐零拷贝 mmap 单文件格式：把 g2pO、S3-v2、Vocos 与辅助表全部"
           "装进一个 29.94 MiB 文件，无需 --g2p 参数。")),
        (L("pre-registered threshold", "预注册阈值"),
         L("A bar written down before the experiment runs. It blocks the habit of moving the "
           "goal after seeing the result: when a pre-registered test fails, the release says so.",
           "实验开跑之前就写下来的判据。它挡住「看到结果再挪门槛」的习惯：预注册的测试没过，"
           "发布说明就照实写没过。")),
    ]

    silence_line = " &middot; ".join(
        "%d ms &rarr; %.4f" % (g, m) for g, m in FACTS["silence_mos"])

    body = (
        '<section class="chapter">'
        '<h2 id="nots">' + L("Six things this model is not", "它不是的六件事") + '</h2>'
        '<div class="grid two">'
        '<div class="card"><span class="tag">1</span><h4>'
        + L("Not end-to-end", "不是端到端") + '</h4><p>'
        + L("Text goes through a real reading front end. That is where most of the memory goes, "
            "and it is the part that decides whether a date is read correctly.",
            "文字要先过一整套真正的读字前端。内存大部分花在这里，而日期读得对不对，也由这里"
            "决定。") + '</p></div>'
        '<div class="card"><span class="tag">2</span><h4>'
        + L("Not a voice cloner", "不是声音克隆器") + '</h4><p>'
        + L("Two fixed voices, no speaker embedding, no adaptation. Any voice it speaks is one "
            "it inherited from the teacher.",
            "两个固定音色，没有说话人嵌入，也不做自适应。它发出的任何音色都是从教师那里"
            "继承来的。") + '</p></div>'
        '<div class="card"><span class="tag">3</span><h4>'
        + L("Not better than its teacher", "不比教师更好") + '</h4><p>'
        + L("Naturalness stays about 0.38 MOS below. It can be more accurate on the input, "
            "never more natural in the output.",
            "自然度始终低约 0.38 MOS。它可以把输入读得更准，但输出永远不会更自然。")
        + '</p></div>'
        '<div class="card"><span class="tag">4</span><h4>'
        + L("Not measured by humans", "没有经过真人测量") + '</h4><p>'
        + L("No MOS panel was run. All naturalness numbers are automated proxies, and are "
            "labelled that way wherever they appear.",
            "没有做 MOS 听测。所有自然度数字都是自动代理指标，出现在哪里就在哪里标注。")
        + '</p></div>'
        '<div class="card"><span class="tag">5</span><h4>'
        + L("Not for long-form text", "不适合长文本") + '</h4><p>'
        + L("Beyond about 250 phonemes a sentence leaves the training distribution. Divide long "
            "text into sentences; the runtime does this for you.",
            "一句超过大约 250 个音素，就离开训练分布了。长文本请按句切开；运行时会帮你切。")
        + '</p></div>'
        '<div class="card"><span class="tag">6</span><h4>'
        + L("Not a verified broadcast system", "不是经过验证的广播系统") + '</h4><p>'
        + L("A compact edge model is not a safety-critical announcement channel. Keep a human in the "
            "loop where correctness matters.",
            "紧凑端侧模型不是安全攸关场景里的播报通道。凡是正确性要紧的地方，都要"
            "留一个人在回路里。") + '</p></div>'
        '</div>'
        + note(L(
            "<b>Honest v3.0.0 caveats (logged as the v3.1 polish backlog):</b> v3.0.0 uses one fixed "
            "bilingual studio voice (<code>V7c</code>) and already passed blind listening for 4-step "
            "INT8 vs 8-step FP32. Three remaining naturalness edges are tracked openly for v3.1: "
            "(1) default speaking rate feels slightly slow, (2) word-boundary phrasing can sound mildly "
            "syllable-by-syllable compared to the 1.7B teacher, and (3) English / code-switched words "
            "carry a slight Mandarin accent compared to native English GT.",
            "<b>v3.0.0 的诚实边界（已立项为 v3.1 打磨待办）：</b>v3.0.0 使用单一固定双语棚录音色"
            "（<code>V7c</code>），4 步 INT8 与 8 步 FP32 已通过盲听确认一致。仍有三处听感细节公开记入 "
            "v3.1：（1）默认语速略慢；（2）分词停顿相比 1.7B 教师略带「一字一顿」感；（3）纯英文与"
            "混读英文词相比母语 GT 略显中文腔。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="utmos">' + L("The UTMOS trap", "UTMOS 陷阱") + '</h2>'
        '<div class="prose">'
        '<p>' + L(
            "Four measurements carry this site, and it is worth seeing them side by side before "
            "the one that misbehaves:",
            "本站的数字靠四种测量支撑。先把它们并排放在一起，再看那个会骗人的：") + '</p>'
        '</div>'
        + table([L("measurement", "测量"), L("the question it answers", "它回答的问题"),
                 L("where it is used", "用在哪")], [
            ([L("CER / WER", "CER / WER"),
              L("did the text survive the round trip through audio?",
                "文字经过音频这一圈，还回得来吗？"),
              L("headline table, per-category tables, 600-sentence comparison",
                "主表、分类表、600 句对比")], ""),
            ([L("UTMOS22", "UTMOS22"),
              L("does it sound natural? (automated proxy only)",
                "听起来自然吗？（只是自动代理指标）"),
              L("every naturalness number on this site", "本站所有自然度数字")], ""),
            ([L("CAM++ similarity", "CAM++ 相似度"),
              L("does it sound like the intended voice?", "听起来是不是那个音色？"),
              L("the 600-sentence comparison", "600 句对比")], ""),
            ([L("speed (RTF)", "速度（RTF）"),
              L("how many seconds of speech per second of compute?",
                "每秒算力能产出多少秒语音？"),
              L("the size table", "体积表")], ""),
        ])
        + '<div class="prose" style="margin-top:26px">'
        '<p>' + L(
            "UTMOS is an automatic estimate of naturalness. On this project it was measured "
            "against pause length, and the result is uncomfortable: the longer the silence, the "
            "higher the score.",
            "UTMOS 是自然度的自动估计。在这个项目里，它被拿去和停顿长度一起量，结果很不舒服："
            "静音越长，分数越高。") + '</p>'
        '<p>' + L(
            "This is the most useful kind of bad number: not noise, but a real measurement "
            "pointing the wrong way. It moves smoothly, it reproduces, and it is still the wrong "
            "thing to optimise.",
            "这是最有用的一种坏数字：它不是噪声，而是一个指向反了的真实测量。它平滑、可复现，"
            "而它仍然是那个不该被优化的东西。") + '</p>'
        '</div>'
        + stepper([
            (L("What the instrument is", "这把尺子是什么"),
             '<p>' + L(
                 "UTMOS22 is a model trained on human naturalness ratings. It scores a "
                 "clip without asking anyone. It is the only naturalness instrument this "
                 "project has - there was no listening panel (see the fourth card above).",
                 "UTMOS22 是一个用真人自然度评分训练出来的模型。它不用问任何人就能给一段"
                 "音频打分。它是这个项目唯一的自然度仪器——这里没有听测小组（看上面第四张卡）。"
             ) + '</p>'),
            (L("What was measured", "量了什么"),
             '<p>' + L(
                 "Four versions of one audio set, differing only in the pause inserted between "
                 "segments. Everything else - weights, voice, text - is held fixed, so the only "
                 "thing that can move the score is the silence.",
                 "同一套音频的四个版本，唯一的区别是段与段之间插入了多长的停顿。其余一切"
                 "——权重、音色、文本——都固定不变，所以能让分数动的只有静音。") + '</p>'),
            (L("Which way it moved", "它往哪边动"),
             '<p>' + L(
                 "Up, every time, with no turning point:",
                 "每次都往上，没有拐点：") + '</p>'
             '<p class="diff-note" style="font-family:var(--mono);font-size:12.5px">'
             + silence_line + '</p>'
             '<p>' + L(
                 "Correlation +0.977 - and the shorter version is the one a listener prefers. "
                 "The metric and the ear disagree, and the metric wins any contest decided by "
                 "numbers.",
                 "相关系数 +0.977——而听众更喜欢短的那个版本。尺子和耳朵的意见相反，而任何"
                 "由数字决定胜负的比赛，都是尺子赢。") + '</p>'),
            (L("The rule that follows", "于是有了这条规矩"),
             '<p>' + L(
                 "Any change whose purpose is to <b>remove</b> dead air cannot be judged by "
                 "UTMOS, because the metric will call it a regression. Those changes are judged "
                 "by the physical quantity (how long the pause is), by a proof that speech "
                 "samples were not touched, and by listening.",
                 "凡是目的是<b>去掉</b>死气的改动，都不能用 UTMOS 判决，因为这个指标一定会把"
                 "它读成回退。这类改动要由物理量（停顿到底多长）、「语音样本没被动过」的"
                 "证明，以及耳朵来判。") + '</p>'),
        ], caption=L(
            "A number can move in the direction you want, for a reason you do not want. The "
            "v1.2.1 release is the mirror image: trimming pauses made the audio better and made "
            "this score worse.",
            "一个数字可以朝你想要的方向动，原因却是你不想要的。v1.2.1 那次发布是它的镜像："
            "裁掉停顿让音频变好，却让这个分数变差。"))
        + fig(L("UTMOS versus pause length", "UTMOS 与停顿长度"),
              '<div class="chart" data-chart="silence"></div>',
              L(
                  "Four versions of one audio set differing only in the inserted pause. The "
                  "score rises monotonically (correlation +0.977) even though the shorter "
                  "version is the one a listener prefers. Reported here so that no reader "
                  "mistakes a UTMOS gain for a quality gain.",
                  "同一套音频的四个版本，区别只在插入的停顿。分数单调上升（相关系数 +0.977），"
                  "尽管听众更喜欢更短的那个版本。把它放在这里，是为了不让任何读者把 UTMOS "
                  "的上涨当成音质的上涨。"),
              table_html=data_table(L("pause", "停顿"), "UTMOS22", [
                  (str(g) + " ms", "%.4f" % m) for g, m in FACTS["silence_mos"]]))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="uncertainty">' + L("Small samples, small differences", "小样本，小差别")
        + '</h2>'
        '<div class="prose">'
        '<p>' + L(
            "With 100 sentences, one sentence worth of difference moves a word error rate by "
            "about one percentage point. A 0.1-point gap between two systems is not evidence; a "
            "2-point gap is. The Mandarin set (200 sentences) is tighter but still nowhere near "
            "resolving the differences you see in the third decimal of a table.",
            "只有 100 句时，一句之差就能让词错误率动大约一个百分点。两个系统差 0.1 个百分点，"
            "不算证据；差 2 个百分点才算。普通话集（200 句）更紧一些，但离分辨表里小数点后"
            "第三位那些差别还差得远。") + '</p>'
        '<p>' + L(
            "The project handles this the boring way: it fixes thresholds <i>before</i> running "
            "an experiment, and reports \u201cnot proven\u201d rather than \u201cno "
            "difference\u201d when a measurement cannot decide.",
            "这个项目的处理方式很枯燥：实验开跑<i>之前</i>就把阈值定死；测量分辨不出来时，"
            "报「没被证明」，而不是报「没有差别」。") + '</p>'
        '</div>'
        + plain(L(
            "A benchmark cannot prove two systems are equal. It can only fail to prove they "
            "differ. Read every small gap as silence, not as a tie.",
            "评测证明不了两个系统一样，它只能证明不了两者不同。把每一个小差距读成「没有"
            "信息」，而不是「打平」。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="failure">' + L("Failure modes you will actually hit", "你真正会踩到的失败模式")
        + '</h2>'
        '<div class="qa">'
        '<details><summary>' + L("The first call is slow", "第一次调用很慢") + '</summary>'
        '<div class="a"><p>' + L(
            "In the v1.2.1 Python/ONNX runtime, the first call takes ~2.4 seconds (importing the "
            "reading front end and warming the graph). In the <b>v2.0.0 pure-Rust native runtime</b>, "
            "cold load is <b>15.4 ms</b> (5.8 ms warm) and cold first audio is <b>37.7 ms</b>.",
            "在 v1.2.1 Python/ONNX 运行时里，首次调用约 2.4 秒（导入读字前端与预热图）。"
            "在 <b>v2.0.0 纯 Rust 原生运行时</b>里，冷加载仅 <b>15.4 ms</b>（热启 5.8 ms），"
            "冷启首包音频仅 <b>37.7 ms</b>。") + '</p></div></details>'
        '<details><summary>' + L("Memory is far above the file size", "内存远大于文件体积")
        + '</summary><div class="a"><p>'
        + L("See the <a href=\"model.html#size\">model chapter</a>. The v1.2.1 Python runtime "
            "needs ~567 MB (Mandarin) or ~1.5 GB (bilingual) because both Python front ends stay "
            "resident. Use the <b>v2.0.0 pure-Rust native runtime</b> (<b>55.6 MB</b> single-utterance "
            "RSS, <b>98 MB</b> 400-utterance bilingual batch, <b>16.7 MiB</b> full stack) when "
            "memory or install footprint is constrained.",
            "看<a href=\"model.html#size\">模型那一章</a>。v1.2.1 Python 运行时纯中文要约 567 MB、"
            "双语近 1.5 GB，因为两套 Python 前端常驻内存。内存或磁盘受限时，请直接使用 "
            "<b>v2.0.0 纯 Rust 原生运行时</b>（单句峰值 <b>55.6 MB</b>、400 句双语批 <b>98 MB</b>、"
            "全栈磁盘仅 <b>16.7 MiB</b>）。")
        + '</p></div></details>'
        '<details><summary>' + L("A character is read with the wrong tone", "某个字读错了声调")
        + '</summary><div class="a"><p>'
        + L("Polyphones (characters with several readings) are decided from context by a large "
            "dictionary. It is right most of the time and wrong on names and rare words. There "
            "is an optional reading layer for the known cases; it is off by default because it "
            "changes what the model says.",
            "多音字（有好几种读法的字）由一个很大的词典按上下文决定。大多数时候是对的，"
            "在人名和生僻词上会错。对已知的那些情况有一层可选读音规则；它默认关闭，因为它"
            "会改变模型「说什么」。") + '</p></div></details>'
        '<details><summary>' + L("Something in the input is dropped silently",
                                 "输入里有什么东西被悄悄丢了") + '</summary><div class="a"><p>'
        + L("In the default strict mode a symbol that cannot be read raises an error instead of "
            "being deleted - that is deliberate, because a silently dropped word is worse than "
            "a loud failure. Tolerant mode repairs what it can and records what it removed in "
            "<span class=\"mono\">tts.last_dropped</span>.",
            "默认的 strict 模式下，读不了的符号会直接报错，而不是被删掉——这是故意的，因为"
            "悄悄丢一个词，比大声失败更糟。tolerant 模式能修的就修，修掉的记在 "
            "<span class=\"mono\">tts.last_dropped</span> 里。") + '</p></div></details>'
        '<details><summary>' + L("Two runs of the same text do not match",
                                 "同一段文字两次跑出来不一样") + '</summary><div class="a"><p>'
        + L("They should, byte for byte, for the same voice and seed. If they do not, check that "
            "the noise seed is fixed and that speed and voice are identical.",
            "同一个音色、同一个种子，两次应该逐字节一样。如果不一样，检查噪声种子是不是固定"
            "的、speed 和音色是不是完全相同。") + '</p></div></details>'
        '<details><summary>' + L("The audio gets worse when I raise speed",
                                 "调高 speed 之后音频变差") + '</summary><div class="a"><p>'
        + L("Speed stretches the predicted durations. Well outside 0.8-1.2 the rhythm degrades, "
            "because the training data has one rate.",
            "speed 拉伸的是预测出来的时长。明显偏离 0.8-1.2 之后节奏会变差，因为训练数据只有"
            "一种语速。") + '</p></div></details>'
        '</div></section>'

        '<section class="chapter">'
        '<h2 id="glossary">' + L("Glossary", "术语表") + '</h2>'
        '<p class="lead-in">' + L(
            "Every term used on this site, in one place, so the earlier chapters can stay "
            "readable.",
            "本站用到的每个术语都收在这里，这样前面几章可以写得像人话。") + '</p>'
        '<dl class="terms">' + "".join(
            '<div><dt>' + esc(t) + '</dt><dd>' + d + '</dd></div>' for t, d in terms)
        + '</dl></section>'

        '<section class="chapter">'
        '<h2 id="sources">' + L("Where every number comes from", "每个数字的出处") + '</h2>'
        + table([L("claim", "论断"), L("source file", "出处文件")], [
            ([L("weight file size, parameters, opset", "权重文件大小、参数量、opset"),
              "<span class=\"mono\">release/README.md</span>"], ""),
            ([L("600-sentence comparison with the teacher, speed, memory",
                "和教师的 600 句对比、速度、内存"),
              "<span class=\"mono\">README.md</span> " + L("(Evaluation)", "（Evaluation 一节）")],
             ""),
            ([L("400-sentence horizontal benchmark, per-category scores",
                "400 句横向评测、分类得分"),
              "<span class=\"mono\">release/benchmarks/table.json</span>"], ""),
            ([L("the two worked sentences and their recorded scores",
                "两个示例句子和它们的记录分数"),
              "<span class=\"mono\">release/benchmarks/results/ours.jsonl</span>"], ""),
            ([L("install size in four columns", "四列安装体积"),
              "<span class=\"mono\">release/benchmarks/sizes.json</span>"], ""),
            ([L("corpus size, hot start, training stages", "语料规模、热启动、训练阶段"),
              "<span class=\"mono\">release/README.md</span> " +
              L("(Training and distillation)", "（Training and distillation 一节）")], ""),
            ([L("version history and what each release claimed",
                "版本历史以及每次发布声称了什么"),
              "<span class=\"mono\">CHANGELOG.md</span>"], ""),
            ([L("UTMOS versus pause length", "UTMOS 与停顿长度的关系"),
              "<span class=\"mono\">reference/research/runtime-join-tolerance.md</span>"], ""),
            ([L("rejected experiments and their verdicts", "被否掉的实验和它们的判决"),
              "<span class=\"mono\">ROADMAP.md</span>, <span class=\"mono\">reference/research/"
              "</span>"], ""),
        ])
        + note(L(
            "The site itself is generated: <span class=\"mono\">python3 "
            "docs/presentations/tools/build_site.py</span> rewrites these pages from the JSON "
            "and the constants above. A CI gate fails if the committed pages and the sources "
            "disagree.",
            "这个网站本身是生成的：<span class=\"mono\">python3 "
            "docs/presentations/tools/build_site.py</span> 用上面的 JSON 和常量把这些页面重写"
            "一遍。如果提交上去的页面和源文件对不上，CI 门就会失败。"))
        + '</section>'

        + check([
            (L("A change removes 300 ms of dead air from every sentence, and UTMOS drops. Did "
               "quality drop?",
               "一项改动给每句话去掉了 300 毫秒死气，UTMOS 随之下降。音质变差了吗？"),
             L("Probably not. On this stack UTMOS rises with the length of the inserted pause - "
               "four points, correlation +0.977 - so removing dead air lowers this score. It "
               "has to be judged by the physical quantity, by proof that the speech samples "
               "were untouched, and by listening.",
               "多半没有。在这套系统上，插入停顿越长 UTMOS 越高——四个点，相关系数 +0.977"
               "——所以去掉死气会让这个分数下降。这类改动只能用物理量、语音样本没被动过的"
               "证明，以及耳朵来判。")),
            (L("Two systems differ by 0.1 points on 100 English sentences. Which one is better?",
               "在 100 句英文上两个系统差 0.1 个百分点。哪个更好？"),
             L("The measurement cannot say. One sentence moves the rate by about a percentage "
               "point, so 0.1 points is far inside sampling noise. The honest statement is "
               "\u201cnot proven to differ\u201d, which is not the same as \u201cequal\u201d.",
               "这次测量说不出来。一句话大约值一个百分点，所以 0.1 个百分点深埋在抽样噪声里。"
               "诚实的说法是「没有证明两者不同」，这和「两者一样」不是一回事。")),
            (L("An input contains a symbol the front end cannot read. What does the default mode "
               "do, and why?",
               "输入里有一个前端读不了的符号。默认模式下会发生什么？为什么这样设计？"),
             L("It raises an error instead of deleting the symbol. Strict mode is the default on "
               "purpose: a silently dropped word is worse than a loud failure. Tolerant mode is "
               "opt-in - it repairs what it can and records what it removed in "
               "<span class=\"mono\">tts.last_dropped</span>.",
               "它会报错，而不是把符号删掉。strict 是故意设为默认的：悄悄丢掉一个词，比大声"
               "失败更糟。tolerant 模式要主动打开——能修的就修，修掉的记在 "
               "<span class=\"mono\">tts.last_dropped</span> 里。")),
        ])
    )
    return page_layout(body, blob), ""
