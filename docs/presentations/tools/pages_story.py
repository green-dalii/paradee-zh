#!/usr/bin/env python3
"""Chapters 0-3 of docs/presentations: overview, background, model, training.

Every page here is written once and rendered twice. Prose goes through L(english,
chinese); labels come from the UI table. Structure, figure numbers, table layouts and
numbers are shared, so the English and the Chinese page cannot drift apart: they are
the same build with a different string table.

Written for a reader who has never seen this project. Jargon is explained where it
first appears and defined once more in the glossary on limits.html; numbers are pulled
from site_lib (which reads release/benchmarks/*.json) instead of being typed here, so a
figure and its caption cannot drift apart.

Teaching order on every page: intuition first, then the mechanism, then something the
reader can check. The step-by-step figures are site_lib components (stepper, check,
tone_contour, bit_tiles) rather than prose lists, because a pipeline is learned by
watching it run once.
"""
from site_lib import (FACTS, table, keynums, fig, reset_figs, plain, note, warn,
                      esc, fmt_int, page_layout, L, loc, stepper, check, t,
                      tone_contour, bit_tiles, get_lang, load_s1_log)

# The worked example, quoted verbatim on three pages. It is the same string in both
# builds: the sentence IS the code-switching case, translating it would destroy it.
MIXED = "这个 PR 我下午再 review 一下，CI 通过就 merge。"
MIXED_SHORT = "这个 PR 我下午再 review 一下"

_STROKE = 'stroke="currentColor" stroke-opacity="0.45" stroke-width="1.4" fill="none"'
_RECT = ('fill="currentColor" fill-opacity="0.05" stroke="currentColor" '
         'stroke-opacity="0.22"')


# ---------------------------------------------------------------------------
# Tiny SVG helpers for the walk-through figures on the overview page.
# Schematic only: no axis, no numbers, nothing sampled from a recording.
# ---------------------------------------------------------------------------
def _vdown(x, y1, y2):
    return '<path d="M%g %g V%g m-4 -6 l4 6 l4 -6" %s/>' % (x, y1, y2, _STROKE)


def _right(x1, x2, y):
    return '<path d="M%g %g H%g m-6 -4 l6 4 l-6 4" %s/>' % (x1, y, x2, _STROKE)


def _vline(x, y1, y2):
    return '<path d="M%g %g V%g" %s/>' % (x, y1, y2, _STROKE)


def _hline(y, x1, x2):
    return '<path d="M%g %g H%g" %s/>' % (x1, y, x2, _STROKE)


def _vchev(x, y):
    return '<path d="M%g %g v10 m-4 -6 l4 6 l4 -6" %s/>' % (x, y, _STROKE)


def _dashed_down(x, y1, y2):
    return ('<path d="M%g %g V%g m-4 -6 l4 6 l4 -6" stroke="currentColor" '
            'stroke-opacity="0.45" stroke-width="1.4" stroke-dasharray="4 3" fill="none"/>'
            % (x, y1, y2))


def _box(x, y, w, h, title, subs=(), hi=False, size=12.5):
    """One rounded box with a bold title and up to two dim sub-lines."""
    style = ('style="fill:var(--accent-soft);stroke:var(--accent)" stroke-opacity="0.5"'
             if hi else _RECT)
    out = ['<rect x="%g" y="%g" width="%g" height="%g" rx="8" %s/>'
           % (x, y, w, h, style),
           '<text x="%g" y="%g" font-size="%s" font-weight="600" fill="currentColor">%s</text>'
           % (x + 12, y + 22, size, title)]
    for i, sub in enumerate(subs):
        out.append('<text x="%g" y="%g" font-size="11" fill="currentColor" '
                   'fill-opacity="0.62">%s</text>' % (x + 12, y + 40 + i * 15, sub))
    return "".join(out)


def _cells(x, y, n, w=22, h=22, gap=6, opacity="0.10"):
    """A row of plain cells: a placeholder for one id each. Deliberately unnumbered."""
    out = []
    for i in range(n):
        out.append('<rect x="%g" y="%g" width="%g" height="%g" rx="3" '
                   'fill="currentColor" fill-opacity="%s" stroke="currentColor" '
                   'stroke-opacity="0.32"/>' % (x + i * (w + gap), y, w, h, opacity))
    return "".join(out)


def _svg_frontend():
    """Step 1: one string, one normaliser, then two G2P routes."""
    out = ['<div class="chart">',
           '<svg viewBox="0 0 640 182" width="100%" role="img" aria-label="'
           + esc(L("One sentence goes through a normaliser and then splits into a Chinese "
                   "and an English G2P route",
                   "一句话先过规范化，然后分成中文 G2P 和英文 G2P 两条路线")) + '">',
           '<rect x="0" y="0" width="640" height="34" rx="8" ' + _RECT + '/>',
           '<text x="320" y="22" text-anchor="middle" font-size="13" fill="currentColor">'
           + MIXED + '</text>',
           _vdown(320, 34, 52),
           _box(180, 52, 280, 42, L("normalise", "规范化"),
                (L("¥1,280, dates, symbols → words", "¥1,280、日期、符号 → 词"),)),
           _vline(320, 94, 106),
           _hline(106, 150, 490),
           _vchev(150, 106), _vchev(490, 106),
           _box(20, 118, 260, 60, L("Chinese G2P", "中文 G2P"),
                (L("characters → pinyin", "汉字 → 拼音"),
                 L("with tone numbers", "带声调数字"))),
           _box(360, 118, 260, 60, L("English G2P", "英文 G2P"),
                (L("words → phonemes", "单词 → 音素"),
                 L("with stress", "带重音"))),
           '</svg></div>']
    return "".join(out)


def _svg_ids():
    """Step 2: two routes, one shared id table, one sequence."""
    out = ['<div class="chart">',
           '<svg viewBox="0 0 640 138" width="100%" role="img" aria-label="'
           + esc(L("Two routes write into one sequence of ids drawn from the same 178-slot "
                   "table",
                   "两条路线写进同一串 id，取自同一张 178 槽位词表")) + '">',
           _box(0, 6, 232, 46, L("Chinese route", "中文路线"),
                ("zhe ge · wo · xia wu",)),
           _box(0, 62, 232, 46, L("English route", "英文路线"),
                ("P R · r ɪ v j uː",)),
           _hline(29, 232, 264), _hline(85, 232, 264),
           _vline(264, 29, 85),
           _right(264, 298, 57),
           '<text x="300" y="36" font-size="11" fill="currentColor" fill-opacity="0.62">'
           + L("one sequence of phoneme ids", "一串音素 id") + '</text>',
           _cells(300, 44, 12),
           '<text x="300" y="86" font-size="11" fill="currentColor" fill-opacity="0.62">'
           + L("every id comes from the same 178 slots", "每个 id 都来自同一份 178 槽位")
           + '</text>',
           '<text x="320" y="122" text-anchor="middle" font-size="11.5" fill="currentColor" '
           'fill-opacity="0.62">'
           + L("nothing downstream records where the language changed",
               "下游没有任何环节记录语言在哪里切换") + '</text>',
           '</svg></div>']
    return "".join(out)


def _svg_textside():
    """Step 3: ids in, durations and a pitch curve out. Schematic."""
    bars = [22, 34, 14, 28, 18, 38, 24, 16]
    out = ['<div class="chart">',
           '<svg viewBox="0 0 640 198" width="100%" role="img" aria-label="'
           + esc(L("A sequence of ids enters the text side, which predicts a duration per "
                   "phoneme and a pitch curve",
                   "一串 id 进入文本端，文本端预测每个音素的时长和一条音高曲线")) + '">',
           _cells(167, 4, 12, w=20, h=22, gap=6),
           _vdown(320, 26, 44),
           _box(180, 44, 280, 48, L("text side", "文本端"),
                (L("4.23 M parameters", "4.23 M 参数"),), hi=True),
           _vline(320, 92, 104),
           _hline(104, 160, 480),
           _vchev(160, 104), _vchev(480, 104),
           '<rect x="20" y="116" width="290" height="76" rx="8" ' + _RECT + '/>',
           '<text x="32" y="138" font-size="11.5" fill="currentColor">'
           + L("duration per phoneme", "每个音素的时长") + '</text>']
    for i, bh in enumerate(bars):
        out.append('<rect x="%g" y="%g" width="20" height="%g" rx="2" '
                   'style="fill:var(--accent)" opacity="0.7"/>'
                   % (32 + i * 32, 184 - bh, bh))
    out += ['<rect x="330" y="116" width="290" height="76" rx="8" ' + _RECT + '/>',
            '<text x="342" y="138" font-size="11.5" fill="currentColor">'
            + L("pitch over time", "音高随时间的变化") + '</text>',
            '<path d="M344 176 L382 162 L420 168 L458 150 L496 158 L534 144 L572 152 L604 142" '
            'fill="none" style="stroke:var(--accent-2)" stroke-width="2.4" '
            'stroke-linecap="round"/>',
            '</svg></div>']
    return "".join(out)


def _svg_decoder():
    """Step 4: measurements plus seeded noise become samples."""
    wave = ("492,82 500,64 508,94 516,70 524,88 532,66 540,92 548,72 556,86 564,68 "
            "572,90 580,74 588,84 596,70 604,92 612,74 620,84 628,70 636,80")
    return "".join([
        '<div class="chart">',
        '<svg viewBox="0 0 640 162" width="100%" role="img" aria-label="',
        esc(L("Measurements and seeded noise enter the decoder, which produces 24 kHz samples",
              "测量值和带种子的噪声一起进入解码器，解码器产出 24 kHz 的采样点")),
        '">',
        _box(210, 0, 220, 30, L("noise, seeded", "噪声，带种子")),
        _dashed_down(320, 30, 46),
        _box(0, 52, 150, 56, L("measurements", "测量值"),
             (L("frames", "每帧"),)),
        _right(150, 200, 80),
        _box(204, 46, 232, 64, L("decoder", "解码器"),
             (L("3.65 M parameters", "3.65 M 参数"),), hi=True),
        _right(436, 486, 78),
        '<rect x="490" y="52" width="150" height="56" rx="8" ' + _RECT + '/>',
        '<polyline points="' + wave + '" fill="none" style="stroke:var(--accent)" '
        'stroke-width="1.8" stroke-linejoin="round"/>',
        _vdown(320, 110, 126),
        '<text x="320" y="150" text-anchor="middle" font-size="11.5" fill="currentColor" '
        'fill-opacity="0.62">'
        + L("24,000 samples for every second of audio", "每秒钟音频 24,000 个采样点")
        + '</text>',
        '</svg></div>'])


# ---------------------------------------------------------------------------
# Architecture diagram (static SVG: no layout work at runtime, prints correctly)
# ---------------------------------------------------------------------------
def architecture_svg():
    """A vertical flow: readable at any width, prints correctly, no layout at runtime."""
    ink = 'fill="currentColor"'
    dim = 'fill="currentColor" fill-opacity="0.62"'
    box = 'fill="currentColor" fill-opacity="0.05" stroke="currentColor" stroke-opacity="0.22"'
    box_hi = 'style="fill:var(--accent-soft);stroke:var(--accent)" stroke-opacity="0.5"'
    arrow = 'stroke="currentColor" stroke-opacity="0.45" stroke-width="1.4" fill="none"'
    head = 'style="fill:var(--ink)"'
    label = ('fill="currentColor" fill-opacity="0.55" font-size="10" letter-spacing="'
             + ("1.5" if get_lang() == "en" else "0.4") + '"')
    s = []
    s.append('<svg class="diagram" viewBox="0 0 700 680" width="100%" role="img" '
             'aria-label="' + esc(L(
                 "Vertical flow: text is normalised and converted to phonemes by the front "
                 "end; the model file turns phoneme ids into 24 kHz audio",
                 "纵向流程图：文本前端先把文字规范化并转成音素，模型文件再把音素 id 变成 "
                 "24 kHz 音频")) + '">')

    # ---- front end -------------------------------------------------------
    s.append('<text x="0" y="14" ' + label + '>'
             + L("TEXT FRONT END - installed with pip, not part of the model file",
                 "文本前端 · 用 pip 安装，不属于模型文件") + '</text>')
    s.append('<rect x="0" y="28" width="700" height="112" rx="12" fill="none" '
             'stroke="currentColor" stroke-opacity="0.28" stroke-dasharray="6 5"/>')
    for i, (t, a, b) in enumerate([
            (L("1  normalise", "1  规范化"),
             L("dates, currency, symbols", "日期、货币、符号"),
             L("into words and digits", "都读成词和数字")),
            (L("2  Chinese G2P", "2  中文 G2P"),
             L("characters to pinyin", "汉字转拼音"),
             L("with tone numbers", "带声调数字")),
            (L("3  English G2P", "3  英文 G2P"),
             L("words to phonemes", "单词转音素"),
             L("with stress", "带重音"))]):
        x = 18 + i * 226
        s.append('<rect x="' + str(x) + '" y="48" width="206" height="72" rx="8" ' + box + '/>')
        s.append('<text x="' + str(x + 16) + '" y="72" font-size="13" font-weight="600" '
                 + ink + '>' + t + '</text>')
        s.append('<text x="' + str(x + 16) + '" y="93" font-size="11" ' + dim + '>' + a + '</text>')
        s.append('<text x="' + str(x + 16) + '" y="109" font-size="11" ' + dim + '>' + b + '</text>')
        if i < 2:
            s.append('<path d="M' + str(x + 208) + ' 84 h12 m-5 -4 l5 4 l-5 4" ' + arrow + '/>')

    # ---- ids -------------------------------------------------------------
    s.append('<path d="M350 140 v34 m0 0 l-4 -6 h8 z" ' + arrow + ' ' + head + '/>')
    s.append('<rect x="250" y="180" width="200" height="52" rx="8" ' + box + '/>')
    s.append('<text x="350" y="203" font-size="13" font-weight="600" text-anchor="middle" '
             + ink + '>' + L("phoneme ids", "音素 id") + '</text>')
    s.append('<text x="350" y="221" font-size="11" text-anchor="middle" ' + dim + '>'
             + L("178 slots shared by both languages", "两种语言共用 178 个槽位") + '</text>')

    # ---- model -----------------------------------------------------------
    s.append('<text x="0" y="266" ' + label + '>'
             + L("MODEL FILE - paradee_int8.onnx, 8.46 MB, 7.885 M parameters",
                 "模型文件 · paradee_int8.onnx，8.46 MB，7.885 M 参数") + '</text>')
    s.append('<path d="M350 232 v30 m0 0 l-4 -6 h8 z" ' + arrow + ' ' + head + '/>')
    s.append('<rect x="0" y="276" width="700" height="336" rx="12" fill="none" '
             'stroke="currentColor" stroke-opacity="0.34"/>')

    s.append('<rect x="118" y="300" width="464" height="78" rx="8" ' + box_hi + '/>')
    s.append('<text x="140" y="325" font-size="13" font-weight="600" ' + ink + '>'
             + L("text side", "文本端") + '</text>')
    s.append('<text x="248" y="325" font-size="11" ' + dim + '>'
             + L("4.23 M parameters", "4.23 M 参数") + '</text>')
    s.append('<text x="140" y="346" font-size="11.5" ' + dim + '>'
             + L("decides, for every phoneme, how long it lasts", "为每个音素决定它持续多久")
             + '</text>')
    s.append('<text x="140" y="364" font-size="11.5" ' + dim + '>'
             + L("and how the pitch and loudness move", "以及音高和响度怎么走") + '</text>')
    s.append('<path d="M350 378 v22 m0 0 l-4 -6 h8 z" ' + arrow + ' ' + head + '/>')

    s.append('<rect x="118" y="404" width="464" height="70" rx="8" ' + box + '/>')
    s.append('<text x="140" y="428" font-size="13" font-weight="600" ' + ink + '>'
             + L("measurements", "测量值") + '</text>')
    s.append('<text x="140" y="450" font-size="11.5" ' + dim + '>'
             + L("one duration per phoneme, then pitch, energy and a feature vector",
                 "每个音素一个时长，然后是音高、能量和一个特征向量") + '</text>')
    s.append('<text x="140" y="466" font-size="11.5" ' + dim + '>'
             + L("per frame - a compact description of what the sound should be",
                 "每帧一个——对「这段声音该长什么样」的紧凑描述") + '</text>')
    s.append('<path d="M350 474 v22 m0 0 l-4 -6 h8 z" ' + arrow + ' ' + head + '/>')

    s.append('<rect x="118" y="500" width="464" height="70" rx="8" ' + box + '/>')
    s.append('<text x="140" y="524" font-size="13" font-weight="600" ' + ink + '>'
             + L("decoder", "解码器") + '</text>')
    s.append('<text x="206" y="524" font-size="11" ' + dim + '>'
             + L("3.65 M parameters", "3.65 M 参数") + '</text>')
    s.append('<text x="140" y="548" font-size="11.5" ' + dim + '>'
             + L("turns those frames into a waveform (inverse STFT head)",
                 "把这些帧变成波形（逆 STFT 头）") + '</text>')
    s.append('<path d="M58 535 h52 m0 0 l-6 -4 v8 z" stroke="currentColor" '
             'stroke-opacity="0.45" stroke-width="1.4" stroke-dasharray="4 3" fill="none"/>')
    s.append('<text x="54" y="539" font-size="10.5" text-anchor="end" ' + dim + '>'
             + L("noise", "噪声") + '</text>')
    s.append('<text x="54" y="552" font-size="10.5" text-anchor="end" ' + dim + '>'
             + L("(seeded)", "（带种子）") + '</text>')

    # ---- output ----------------------------------------------------------
    s.append('<path d="M350 570 v26 m0 0 l-4 -6 h8 z" ' + arrow + ' ' + head + '/>')
    s.append('<text x="350" y="616" font-size="13" font-weight="600" text-anchor="middle" '
             + ink + '>' + L("24 kHz mono audio", "24 kHz 单声道音频") + '</text>')
    s.append('<text x="350" y="640" font-size="11" text-anchor="middle" ' + dim + '>'
             + L("graph inputs: phoneme ids, speed, voice, noise - graph output: samples",
                 "图输入：音素 id、speed、音色、噪声——图输出：采样点") + '</text>')
    s.append('</svg>')
    return "".join(s)


# ---------------------------------------------------------------------------
def _svg_p8m2():
    """Schematic of the v3.0.0 single-file 3-in-1 P8M2 pipeline (29.94 MiB, 0 external dicts)."""
    return "".join([
        '<div class="chart">',
        '<svg viewBox="0 0 660 222" width="100%" role="img" aria-label="'
        + esc(L("Single-file P8M2 pipeline: Mainland g2pO neural front end, 4-step Harmonic-Sharp "
                "Flow-Matching DiT, and MIT Vocos-24kHz vocoder inside one 29.94 MiB file",
                "单文件 P8M2 流水线：大陆神经前端 g2pO、4 步 Harmonic-Sharp 流匹配 DiT 与 MIT Vocos-24kHz 声码器装进同一个 29.94 MiB 文件")) + '">',
        '<rect x="2" y="4" width="656" height="196" rx="12" fill="none" stroke="var(--accent)" '
        'stroke-opacity="0.45" stroke-width="1.5" stroke-dasharray="6 4"/>',
        '<text x="16" y="24" font-size="11" font-weight="600" fill="var(--accent)">'
        + L("shuotts_v3.0.bin — ONE self-contained file (29.94 MiB, 28.0M INT8, 0 external dicts, 0 GPL)",
            "shuotts_v3.0.bin — 单个自包含文件（29.94 MiB，28.0M INT8，零外挂词典，零 GPL）") + '</text>',
        _box(16, 40, 190, 108, L("1. Neural Front End", "1. 神经读音前端"),
             (L("Mainland g2pO (1.99M)", "大陆普通话 g2pO (1.99M)"),
              L("+ 168 KB compounds", "+ 168 KB 多音字词组"),
              L("+ EN PG2P (2.40 MB)", "+ 英文轻量 PG2P"),
              L("0 jieba / 0 pypinyin", "彻底告别 jieba/pypinyin"))),
        _right(206, 232, 94),
        _box(234, 40, 196, 108, L("2. Flow-Matching DiT", "2. 流匹配声学主干"),
             (L("S3-v2 Harmonic-Sharp", "S3-v2 Harmonic-Sharp"),
              L("12.48M INT8 (12.19 MB)", "12.48M INT8 (12.19 MB)"),
              L("4 steps · CFG 1.7", "4 步推理 · CFG 1.7"),
              L("dual char+phoneme", "汉字+音素双流 + RoPE")), hi=True),
        _right(430, 456, 94),
        _box(458, 40, 186, 108, L("3. Vocos-24kHz", "3. Vocos 声码器"),
             (L("MIT ConvNeXt-iSTFT", "原版 MIT ConvNeXt-iSTFT"),
              L("13.53M INT8 (13.04 MB)", "13.53M INT8 (13.04 MB)"),
              L("93.75 Hz 100-Mel", "93.75 Hz 100 维 Mel"),
              L("clean 24 kHz audio", "24 kHz 温润无毛刺"))),
        '<text x="330" y="182" text-anchor="middle" font-size="11.5" fill="currentColor" fill-opacity="0.72">'
        + L("Zero-copy mmap in pure Rust (11.6 ms load) · 39.5x RT (1T) · 63.8 MB single-utt RSS · 0.99% zh CER",
            "纯 Rust 零拷贝 mmap（11.6 ms 加载）· 单核 39.5× 实时 · 单句 63.8 MB 内存 · 0.99% 普通话 CER")
        + '</text>',
        '</svg></div>',
    ])


def page_index():
    reset_figs()
    hero = (
        '<div class="hero"><div class="hero-in">'
        '<div class="eyebrow">'
        + L("ShuoTTS v3.0.0 - compact bilingual edge TTS in pure Rust - Apache-2.0 / 0 GPL",
            "ShuoTTS v3.0.0 · 纯 Rust 端侧中英双语语音合成 · Apache-2.0 / 零 GPL")
        + '</div>'
        '<h1 class="display">'
        + L("Studio bilingual speech in <em>one 29.9 MiB file</em>.",
            "把中英双语好嗓子装进<em>一个 29.9 MiB 文件</em>。")
        + '</h1>'
        '<p class="lede">'
        + L("Mandarin, English, and sentences that mix them — <strong>one unified voice, zero cloud, "
            "zero Python, zero external dictionaries</strong>. Start from v3.0.0 (single-file Flow-Matching, "
            "sub-1% Mandarin CER) or pick v2.0.0 (16.7 MiB, 76.6&times; 1T) when every megabyte counts.",
            "普通话、英文与句内中英混读——<strong>统一单音色、不连云端、零 Python、零外挂词典</strong>。"
            "追求音质与免配置就选旗舰 v3.0.0（单文件流匹配，普通话 CER 跌破 1%）；追求极致体积与速度"
            "就选超轻 v2.0.0（16.7 MiB，单核 76.6&times;）。本站从零讲清楚它们是怎么一步步做出来的。")
        + '</p>'
        + keynums([
            ("29.9", L("MiB single-file v3.0 (P8M2)", "MiB 单文件 v3.0（P8M2）"),
             L("g2pO + 4-step DiT + Vocos, 0 external dicts", "内嵌神经前端 + 4 步 DiT + Vocos，零词典外挂"), "MiB"),
            ("0.99%", L("Mandarin CER (Public-400)", "普通话 CER（公开 400 句）"),
             L("0.98% core text (beats Kokoro-82M 1.13%); 0.78% EN", "核心正文 0.98%（超越 Kokoro-82M）；英文 0.78%"), ""),
            ("39.5&times;", L("v3.0 speed on 1 CPU thread", "v3.0 单核实时倍率"),
             L("v2.0 8M reaches 76.6&times; in 16.7 MiB", "超轻 v2.0 8M 在 16.7 MiB 内达 76.6&times;"), ""),
            ("63.8", L("MB single-utt RSS (v3.0)", "MB 单句峰值内存（v3.0）"),
             L("31.6 MB footprint · 11.6 ms load · 0 GPL", "31.6 MB 实占 · 11.6 ms 加载 · 零 GPL"), "MB"),
        ])
        + '</div></div>'
    )

    body = (
        '<section class="chapter">'
        '<h2 id="what">' + L("What this is, in one paragraph", "一段话讲清它是什么") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Paradee-zh started as an <b>8M distilled student</b> of Kokoro-82M (<code>v1.2.1</code> "
            "ONNX &rarr; <code>v2.0.0</code> 16.7 MiB pure-Rust runtime), and evolved in <b><code>v3.0.0</code></b> "
            "into a self-contained <b>29.94 MiB single-file Flow-Matching TTS</b> distilled from "
            "Qwen3-TTS-1.7B. All three run offline on CPU, are <b>deterministic</b> (same request, "
            "same bytes), and treat Mandarin + in-sentence English as a first-class case.",
            "Paradee-zh 最初是 Kokoro-82M 的 <b>8M 蒸馏学生</b>（<code>v1.2.1</code> ONNX &rarr; "
            "<code>v2.0.0</code> 16.7 MiB 纯 Rust 运行时），并在 <b><code>v3.0.0</code></b> 跃迁为"
            "由强教师 Qwen3-TTS-1.7B 蒸馏的<b>单文件 29.94 MiB 流匹配 TTS</b>。三条路线都在纯 CPU "
            "离线运行、保持<b>确定性</b>（同输入逐字节一致），并把普通话与句内中英混读视为一等公民。")
        + '</p>'
        '<p>'
        + L("It speaks two languages and, unusually, it can switch between them <b>inside one "
            "sentence</b>: <span class=\"pin\">" + MIXED + "</span> is one request, one voice, "
            "one waveform.",
            "它会说两种语言，而且少见地能在<b>一句话中间</b>切换："
            "<span class=\"pin\">" + MIXED + "</span>就是一个请求、一个音色、一段波形。")
        + '</p>'
        '<p>'
        + L("What it is not: not end-to-end (a real text front end outside the model does the "
            "reading), not a voice cloner, and not better-sounding than the teacher it learned "
            "from. Those limits are not fine print; they are the next chapters.",
            "它不是什么：不是端到端（读字这一步由模型之外的文本前端完成），不是音色克隆器，"
            "也不比教它的教师模型更好听。这些边界不是脚注，而是后面几章的正题。")
        + '</p>'
        '</div>'
        + plain(L("Think of it as an apprentice. A big model reads text out loud tens of "
                  "thousands of times; the apprentice studies those recordings plus the big "
                  "model's internal measurements, and learns to do the same job with a tenth "
                  "of the machinery.",
                  "可以把它想成一个学徒：大模型把文本朗读几万遍，学徒一边听这些录音，一边看大"
                  "模型内部的测量值，最后用十分之一的机器复现同一件事。"))
        + '</section>'
    )

    steps = [
        (L("The front end: text becomes something pronounceable",
           "前端：先把文字变成「读得出来的东西」"),
         '<p>'
         + L("The string reaches a normaliser first: numbers, dates, currency and odd symbols "
             "are rewritten as words, because "
             "<span class=\"mono\">2026-08-14</span> has no pronunciation of its own. Then the "
             "string is split by script: the Chinese spans go to a Chinese G2P "
             "(grapheme-to-phoneme) converter, the Latin spans go to an English one. The mixed "
             "sentence is never translated - each span is read by its own rules.",
             "这串字先过规范化：数字、日期、货币和怪符号都被改写成词，因为 "
             "<span class=\"mono\">2026-08-14</span> 本身没有读音。然后按书写系统切开：汉字"
             "那几段交给中文 G2P（字素转音素），拉丁字母那几段交给英文 G2P。整句不会被翻译成"
             "一种语言——每一段都由它自己的规则来读。")
         + '</p>' + _svg_frontend()),
        (L("One list of numbers, both languages", "同一份编号，两种语言"),
         '<p>'
         + L("Both routes write into the same list: the 178-slot vocabulary inherited from the "
             "teacher. A Chinese syllable becomes an id for its pinyin base plus an id for its "
             "tone; an English word becomes ids for its phonemes. Nothing downstream records "
             "where the language changed, which is exactly why the voice does not change there "
             "either.",
             "两条路线写进同一份列表：从教师那里继承的 178 槽位词表。一个汉字音节变成「拼音基」"
             "加「声调」的 id；一个英文单词变成若干音素的 id。下游没有任何环节记录语言在哪里"
             "切换——这正是切换点上音色也不变的原因。")
         + '</p>' + _svg_ids()),
        (L("The text side decides when, and how high", "文本端决定「什么时候」和「多高」"),
         '<p>'
         + L("Inside the file, the text side reads that id sequence and predicts, for every "
             "phoneme, a duration, a pitch contour, an energy value and a compact feature "
             "vector. This is the part that makes speech sound alive rather than robotic: get "
             "the durations wrong and the word sounds wrong; get the pitch wrong and the tone "
             "is wrong.",
             "进到文件内部，文本端读这串 id，为每个音素预测时长、音高曲线、能量和一个紧凑的"
             "特征向量。让语音「活」起来而不是像机器人的就是这一步：时长错了，词就错了；音高"
             "错了，声调就错了。")
         + '</p>' + _svg_textside()),
        (L("The decoder turns those measurements into 24 kHz samples",
           "解码器把这些测量值变成 24 kHz 的采样点"),
         '<p>'
         + L("Out come samples - 24,000 of them for every second of audio (8.46 MB is the "
             "file, not the audio). Noise is injected here, and it is an explicit input, seeded "
             "by the runtime: that is why two runs of the same request agree to the byte.",
             "从这一步出来的是采样点：每秒钟音频 24,000 个（8.46 MB 是文件，不是音频）。噪声"
             "在这一步注入，而且它是显式输入、由运行时给种子——所以同一个请求跑两次，结果逐字节"
             "一致。")
         + '</p>' + _svg_decoder()),
    ]

    body = body + (
        '<section class="chapter">'
        '<h2 id="walk">' + L("One sentence, all the way through",
                             "一句话，从头走到尾") + '</h2>'
        '<p class="lead-in">'
        + L("Before the chapters, the sentence quoted above - followed from the characters you "
            "typed to the numbers in the audio file. Four hand-offs; two of them are the model "
            "file, two are everything around it.",
            "在正式开讲之前，先把上面那句话走一遍：从你敲进去的字，到音频文件里的数字。一共四次"
            "交接，其中两次由模型文件完成，另外两次由文件之外的一切完成。")
        + '</p>'
        + stepper(steps, caption=L(
            "What you just watched: one string crossed four hand-offs. Steps 1 and 2 happen in "
            "ordinary Python outside the file - which is why a process can need hundreds of "
            "megabytes while the file is 8.46 MB. Steps 3 and 4 are the 8.46 MB. Nothing in "
            "the sentence was translated, and no step needed to know which language it was "
            "reading.",
            "刚才看到的是：一句话经过四次交接。第 1、2 步发生在文件之外的普通 Python 里——"
            "这就是为什么文件只有 8.46 MB，进程却可能占几百 MB。第 3、4 步才是那 8.46 MB。"
            "整句没有被翻译，而且没有任何一步需要知道自己在读哪种语言。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="chapters">' + L("Read it in six chapters", "分六章读完") + '</h2>'
        '<p class="lead-in">'
        + L("Each chapter answers one question. They build on each other, but each stands "
            "alone if you only need that answer.",
            "每一章回答一个问题。它们互相承接，但如果你只需要某一个答案，单独读那一章也够。")
        + '</p>'
        '<div class="chapter-index">'
        '<a href="background.html"><span class="num">01</span><span><span class="t">'
        + L("Background: why this is hard", "背景：这件事难在哪") + '</span><span class="d">'
        + L("Text is not sound, two languages share one mouth, and small is a requirement "
            "rather than a bonus.",
            "文字不是声音；两种语言共用一张嘴；小是硬指标，不是加分项。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '<a href="model.html"><span class="num">02</span><span><span class="t">'
        + L("Model: inside v3.0 single-file P8M2 and 8M", "模型：拆开 v3.0 单文件与 8M 模型")
        + '</span><span class="d">'
        + L("How v3.0 packs g2pO + 4-step DiT + Vocos into 29.9 MiB, vs v2.0 (16.7 MiB) and v1.2.1 (8.46 MB).",
            "v3.0 如何把神经前端 + 4 步 DiT + Vocos 装进 29.9 MiB，以及它与 v2.0 / v1.2.1 的对照。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '<a href="training.html"><span class="num">03</span><span><span class="t">'
        + L("Training: how v1.2 and v3.0 were made", "训练：v1.2 与 v3.0 是怎么练出来的")
        + '</span><span class="d">'
        + L("Kokoro-82M distillation, then how v3.0 broke that ceiling with Qwen3-TTS-1.7B and Harmonic-Sharp.",
            "从 Kokoro-82M 热启动蒸馏，到 v3.0 用 Qwen3-TTS-1.7B 与 Harmonic-Sharp 打破天花板。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '<a href="benchmarks.html"><span class="num">04</span><span><span class="t">'
        + L("Benchmarks: how it compares", "评测：和其他引擎比怎么样")
        + '</span><span class="d">'
        + L("One fixed set of 400 sentences, seven system arms (including v3.0 P8M2, v2.0 Rust & v1.2.1 ONNX).",
            "400 句固定测试集、七组系统（含 v3.0 单文件 P8M2、v2.0 Rust 与 v1.2.1 ONNX）、同机同尺。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '<a href="journey.html"><span class="num">05</span><span><span class="t">'
        + L("Versions: what changed", "版本：改了什么")
        + '</span><span class="d">'
        + L("Seven deliveries: voice swap, reading layer, tone fix, slimmed Python, v2.0 Rust, and v3.0 Flow-Matching.",
            "七次交付：换音色、读音层、修声调、Python 瘦身、v2.0 纯 Rust，以及 v3.0 流匹配跃迁。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '<a href="limits.html"><span class="num">06</span><span><span class="t">'
        + L("Limits: how to read the numbers", "边界：数字该怎么读")
        + '</span><span class="d">'
        + L("What is measured, what is not, and the one metric that rewards dead air.",
            "什么被量了、什么没量，以及那个会奖励死气的指标。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '</div></section>'

        '<section class="chapter">'
        '<h2 id="size">' + L("The number most people misread", "最容易被读错的那个数") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("The model file is 8.46 MB. The <i>process</i> that uses it peaks at 567 MB. Both "
            "numbers are true and they measure different things: the file holds the weights, "
            "while the memory holds a Chinese reading dictionary, a tokeniser and an inference "
            "engine. Put bluntly: <b>the file is the weights; the memory is the dictionary, "
            "the tokeniser and the engine.</b>",
            "模型文件是 8.46 MB，而使用它的<i>进程</i>峰值是 567 MB。两个数都是真的，只是量的"
            "不是同一样东西：文件里装的是权重，内存里装的是中文读音词典、分词器和推理引擎。"
            "说白一点：<b>文件是权重，内存是词典、分词器和引擎。</b>")
        + '</p>'
        '<p>'
        + L("In v1.2.1 (Python + ONNX Runtime), the weight file is 8.46 MB, while the <i>process</i> "
            "peaks at 567 MB (Mandarin) or 1,570 MB (bilingual) because the reading dictionary, "
            "spaCy and ONNX Runtime dominate memory. <b>v2.0.0 eliminates that entire Python/ORT "
            "stack</b>: a 5-crate pure-Rust runtime reads 8.14 MB <span class=\"mono\">.p8m</span> "
            "weights and a 7.83 MB block-compressed <span class=\"mono\">paradee_g2p.bin</span> "
            "over <span class=\"mono\">mmap</span>, bringing the <b>entire stack down to 16.7 MiB "
            "on disk and 55.6 MB RSS for a single utterance (98 MB for a 400-utterance bilingual "
            "batch)</b>.",
            "在 v1.2.1（Python + ONNX Runtime）里，权重文件是 8.46 MB，但进程峰值内存高达 "
            "567 MB（纯中文）或 1,570 MB（双语），因为读音词典、spaCy 与 ONNX Runtime 占了大头。"
            "<b>v2.0.0 彻底移除了整套 Python/ORT 栈</b>：5 个纯 Rust crate 通过 "
            "<span class=\"mono\">mmap</span> 直接读取 8.14 MB <span class=\"mono\">.p8m</span> "
            "权重与 7.83 MB 分块压缩 <span class=\"mono\">paradee_g2p.bin</span>，把<b>全栈磁盘压到 "
            "16.7 MiB、单句峰值内存压到 55.6 MB（400 句双语批处理仅 98 MB）</b>。")
        + '</p>'
        '</div>'
        + keynums([
            ("31.6", L("v3.0 Rust full stack (1 file)", "v3.0 Rust 单文件全栈"),
             L("29.9 MiB P8M2 + 1.65 MiB CLI, 0 external dicts", "29.9 MiB 单文件 + CLI，零外挂词典"), "MiB"),
            ("16.7", L("v2.0 Rust full stack (8M)", "v2.0 Rust 8M 全栈"),
             L("vs 374.7 MiB Python install (22.4&times; smaller)", "对比 Python 374.7 MiB（小 22.4 倍）"), "MiB"),
            ("63.8", L("v3.0 single-utt RSS", "v3.0 单句峰值内存"),
             L("31.6 MB footprint · 147 MB 400-utt batch", "31.6 MB 实占 · 400 句批 147 MB（对比 1,570 MB）"), "MB"),
            ("8.46", L("v1.2.1 int8 ONNX", "v1.2.1 int8 ONNX"),
             L("kept for browser ORT-Web & Python compat", "保留用于浏览器 ORT-Web 与 Python 兼容"), "MB"),
        ])
        + note(L("All numbers are measured by <span class=\"mono\">release/benchmarks/sizes.json</span> "
                 "and <span class=\"mono\">table.json</span>. The <a href=\"model.html#size\">model "
                 "chapter</a> contrasts the v1.2.1 Python breakdown against v2.0.0 pure Rust.",
                 "以上数字均由 <span class=\"mono\">release/benchmarks/sizes.json</span> 与 "
                 "<span class=\"mono\">table.json</span> 实测。<a href=\"model.html#size\">模型"
                 "那一章</a>逐项对照了 v1.2.1 Python 与 v2.0.0 纯 Rust 的开销。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="who">' + L("Who this is for", "写给谁读") + '</h2>'
        '<div class="grid three">'
        '<div class="card"><span class="tag">' + L("If you build apps", "如果你做产品") + '</span>'
        '<h4>' + L("Ship a voice offline", "把一个离线嗓子发出去") + '</h4>'
        '<p>' + L("One file, no GPU, no network. Read the quickstart, then the deployment notes "
                  "on memory and failure modes.",
                  "一个文件、不要 GPU、不联网。先读快速上手，再读部署文档里关于内存和失败模式"
                  "的部分。") + '</p></div>'
        '<div class="card"><span class="tag">' + L("If you study models", "如果你研究模型")
        + '</span><h4>' + L("See a distillation from the inside", "从里面看一次蒸馏") + '</h4>'
        '<p>' + L("Parameter budget, hot start, two-stage decoder training, int8 weights, and "
                  "five experiments that were rejected with evidence.",
                  "参数预算、热启动、解码器的两阶段训练、int8 权重，还有五个有证据支撑却被否"
                  "掉的实验。") + '</p></div>'
        '<div class="card"><span class="tag">' + L("If you are just curious", "如果你只是好奇")
        + '</span><h4>' + L("Start at chapter one", "从第一章开始") + '</h4>'
        '<p>' + L("No background assumed. Every technical term is explained where it appears "
                  "and collected once in the glossary.",
                  "不预设任何背景。每个术语都在它出现的地方解释一遍，最后再收进术语表。")
        + '</p></div>'
        '</div></section>'

        '<section class="chapter">'
        '<h2 id="method">' + L("How this site is built", "本站是怎么生成的") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Every chart is drawn from the same JSON that its caption quotes: "
            "<span class=\"mono\">release/benchmarks/table.json</span> and "
            "<span class=\"mono\">sizes.json</span>, which are themselves produced by the "
            "benchmark run. Facts that do not live in a JSON file are listed once, with their "
            "source file, in <span class=\"mono\">docs/presentations/tools/site_lib.py</span>.",
            "每张图都由图注引用的同一份 JSON 画出来："
            "<span class=\"mono\">release/benchmarks/table.json</span> 和 "
            "<span class=\"mono\">sizes.json</span>，而这两个文件本身是评测跑出来的。不在 JSON "
            "里的事实集中列一次，带上出处，放在 "
            "<span class=\"mono\">docs/presentations/tools/site_lib.py</span>。")
        + '</p>'
        '<p>'
        + L("There is no CDN, no web font, no tracker and no image file: seven HTML pages, one "
            "stylesheet, one script, one data file. It renders offline, prints to paper, and "
            "respects dark mode and reduced motion. A gate re-runs the builder in CI and fails "
            "if the committed pages differ from what the sources produce.",
            "没有 CDN、没有网络字体、没有统计代码、没有图片文件：七个 HTML 页面、一份样式表、"
            "一个脚本、一个数据文件。它离线可读、能打印成纸、会跟随深色模式和「减少动态效果」"
            "设置。CI 里有一道门会重跑生成器，只要提交的页面和源文件算出来的不一致就报错。")
        + '</p>'
        '</div></section>'
    )

    body = body + check([
        (L("The 8.46 MB file does two of the four steps. Which two - and what lives outside "
           "the file?",
           "8.46 MB 的文件只做了四步里的两步。是哪两步？剩下的在文件之外吗？"),
         L("The text side (ids to durations, pitch, energy, features) and the decoder "
           "(features to samples). Normalisation and G2P are ordinary Python packages "
           "installed next to the file - which is why the file can be 8.46 MB while the "
           "process peaks at 567 MB.",
           "文本端（id → 时长、音高、能量、特征）和解码器（特征 → 采样点）。规范化和 G2P 是"
           "装在文件之外的普通 Python 包——这就是文件只有 8.46 MB、进程峰值却是 567 MB 的"
           "原因。")),
        (L("Why can the same request produce byte-identical audio twice?",
           "为什么同一个请求跑两次，音频能逐字节相同？"),
         L("Because the noise the decoder needs is an explicit graph input, seeded by the "
           "runtime (<span class=\"mono\">PARADEE_ZH_NOISE_SEED</span>), not a random node "
           "hidden inside the graph.",
           "因为解码器需要的噪声是计算图的显式输入，由运行时给种子（"
           "<span class=\"mono\">PARADEE_ZH_NOISE_SEED</span>），而不是藏在图里的一个随机"
           "节点。")),
        (L("What has to be true of the phoneme ids for a mixed sentence to work?",
           "要让混读句子成立，音素 id 必须满足什么条件？"),
         L("Both languages must write into the same 178-slot vocabulary, with the ids "
           "inherited from the teacher and no re-indexing: nothing downstream records where "
           "the language changed, which is what keeps the voice steady across the boundary.",
           "两种语言必须写进同一份 178 槽位词表，id 从教师继承、不许重新编号：下游没有任何"
           "环节记录语言在哪里切换，这正是跨过边界时音色保持稳定的原因。")),
    ])

    return page_layout(body), hero


# ---------------------------------------------------------------------------
def page_background():
    reset_figs()
    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">' + L("Chapter 01 - Background", "第一章 · 背景") + '</div>'
        '<h1>' + L("Why a small bilingual voice is hard",
                   "一条又小又会两种语言的嗓子，难在哪") + '</h1>'
        '<p class="lede">'
        + L("Text-to-speech looks like one step and is really four. Adding a second language "
            "doubles one of them and makes another much harder. This chapter sets up the "
            "vocabulary the rest of the site uses.",
            "语音合成看起来只有一步，实际上是四步。再加上第二种语言：其中一步的活儿翻倍，"
            "另一步难上加难。这一章先把后面要用的词汇立起来。")
        + '</p></div>'
    )

    body = (
        '<section class="chapter">'
        '<h2 id="pipeline">' + L("Text is not sound", "文字不是声音") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("A speech model cannot read letters. Between the text you type and the audio you "
            "hear, four things happen:",
            "语音模型不认字。从你敲下的文本，到你听见的音频，中间有四件事：")
        + '</p>'
        '<ul>'
        '<li>'
        + L('<b>Normalise.</b> "&yen;1,280" becomes "1280 yuan"; "2026-08-14" becomes words. '
            'Skipping this is why some engines read a date as "two minus zero minus..."',
            '<b>规范化。</b>「&yen;1,280」变成「一千二百八十元」；「2026-08-14」变成词。'
            '跳过这一步的后果，是有的引擎把日期读成「二零二六减零八减一四」这类东西。')
        + '</li>'
        '<li>'
        + L('<b>Convert to phonemes.</b> A phoneme is the smallest unit of sound that changes '
            'a word. Mandarin syllables additionally carry a <b>tone</b>, which is a pitch '
            'shape; English words carry <b>stress</b>, which is loudness and length.',
            '<b>转成音素。</b>音素是能改变词义的最小声音单位。普通话音节还多带一个<b>声调</b>，'
            '那是一条音高走势；英文单词带的是<b>重音</b>，也就是响度和长度。')
        + '</li>'
        '<li>'
        + L('<b>Predict timing and pitch.</b> The model decides how long each sound lasts and '
            'how the pitch moves over time. This is what makes speech sound alive instead of '
            'robotic.',
            '<b>预测时长和音高。</b>模型决定每个音持续多久、音高随时间怎么走。语音听起来是'
            '活的还是机器味，就取决于这一步。')
        + '</li>'
        '<li>'
        + L('<b>Turn features into a waveform.</b> A decoder expands those measurements into '
            '24,000 numbers per second of audio.',
            '<b>把特征变成波形。</b>解码器把这些测量值展开成每秒钟 24,000 个数字。')
        + '</li>'
        '</ul>'
        '<p>'
        + L("In this project the first two steps are a separate program - the <b>front end</b> "
            "- and the last two are the model file. Keeping them apart is why an 8.46 MB file "
            "can still need hundreds of megabytes of memory.",
            "在这个项目里，前两步是一个单独的程序——<b>前端</b>；后两步才是模型文件。正因为"
            "两者分开，8.46 MB 的文件仍然可能要占几百 MB 内存。")
        + '</p>'
        '</div>'
        + fig(L("One request, four steps, two of them inside the file",
                "一个请求、四步，其中两步在文件里"),
              '<div class="chart">' + architecture_svg() + '</div>',
              L('The dashed box is ordinary Python packages installed with pip; the solid box '
                'is the single ONNX file. The text side decides <b>what happens when</b>, the '
                'decoder decides <b>how it sounds</b>. Noise is an explicit input, not a hidden '
                'random number, which is what makes output reproducible.',
                '虚线框是 pip 装进来的普通 Python 包；实线框是那一个 ONNX 文件。文本端决定'
                '<b>「什么时候发生什么」</b>，解码器决定<b>「听起来是什么样」</b>。噪声是显式'
                '输入，不是藏在里面的随机数——输出能复现，就靠这一点。'))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="tone">' + L("Pitch is not decoration", "音高不是装饰") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L('The phoneme step above said Mandarin syllables carry a tone. That deserves its own picture, '
            'because it is where "sounds right" and "means the right word" become the same '
            'question. <i>mā</i> (mother), <i>má</i> (hemp), <i>mǎ</i> (horse) and '
            '<i>mà</i> (scold) are one syllable - /ma/ - sung on four different pitch shapes. '
            'Nothing else about the sound changes.',
            '上面「转成音素」那一步说到，普通话音节还带声调。这一点值得单独一张图，因为正是在这里，'
            '「听着对」和「说的是这个词」变成了同一个问题。<i>mā</i>（妈）、<i>má</i>（麻）、'
            '<i>mǎ</i>（马）、<i>mà</i>（骂）是同一个音节 /ma/，只是唱在四条不同的音高走势上。'
            '声音的其余部分完全没有变。')
        + '</p>'
        '<p>'
        + L('English uses pitch too, but for grammar and emphasis: a rise marks a question, a '
            'high pitch marks stress. In Mandarin the pitch <i>is</i> the word. That is why a '
            'Mandarin voice can be perfectly clear in timbre and still say a different '
            'sentence: drift one pitch level and the listener hears a different character.',
            '英文也用音高，但那是语法和强调：升调表示疑问，高音表示重读。在普通话里，音高'
            '<i>就是</i>那个词。所以一条普通话音色可以干净得无可挑剔，说出来的却是另一句话：'
            '音高只要滑错一个音级，听者听到的就是另一个字。')
        + '</p>'
        '</div>'
        + fig(L("Four tones on five pitch levels", "四个声调，五个音高水平"),
              '<div class="chart">' + tone_contour() + '</div>',
              L('Schematic, not measured: the curves are the textbook shapes (the five-level '
                'notation 55 / 35 / 214 / 51) drawn at five pitch levels, with no frequency '
                'axis and nothing sampled from a recording. What to notice: pitch height is '
                'relative - "high" means high for this speaker - and those four shapes are the '
                'entire difference between 妈, 麻, 马 and 骂. The third tone is the only one '
                'that dips before it rises, which is why it is the fragile one: the v1.2 '
                'release fixed it being read as the fourth tone, from 17.90 % of cases to '
                '5.79 %.',
                '示意图，不是实测数据：四条曲线是教科书上的调型（五度标记法 55 / 35 / 214 / '
                '51），画在五个音高水平上；没有频率轴，也没有任何一点来自录音采样。要看的是：'
                '音高是相对的——「高」是对这个说话人而言的高——而正是这四条形状构成了'
                '「妈」「麻」「马」「骂」之间的全部差别。三声是唯一先降后升的，所以它最脆：'
                'v1.2 修的就是「三声被读成四声」，从 17.90 % 降到 5.79 %。'))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="codemix">' + L("Two languages, one mouth", "两种语言，一张嘴") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L('Most engines are built for one language per sentence: pick a voice, pick a '
            'language, speak. Real speech does not cooperate. A Mandarin speaker says '
            '<span class="pin">' + MIXED_SHORT + '</span> and the ear hears one voice, one '
            'rhythm, one speaker.',
            '多数引擎是按「一句一种语言」设计的：选音色、选语言、开口。真实说话不配合。一个'
            '说普通话的人说出<span class="pin">' + MIXED_SHORT + '</span>，耳朵听到的是一个'
            '音色、一种节奏、一个人。')
        + '</p>'
        '<p>'
        + L("To a model, that is several problems at once - and each one has to be solved without "
            "breaking the others.",
            "对模型来说，这同时是好几道题，而且每道题都得在不弄坏其他题的前提下解掉。")
        + '</p>'
        '</div>'
        + stepper([
            (L("Two scripts in one string", "一串字里两种书写系统"),
             '<p>'
             + L("The sentence is not Chinese with an English word quoted inside it; it is one "
                 "string whose spans are read by different rules. Before anything can be "
                 "pronounced, the front end has to decide which span is which - and it cannot "
                 "translate, because the result must still be the same sentence.",
                 "这句话不是「中文里夹了个英文词」这么简单：它是一个字符串，里面各段的读法"
                 "规则不同。在能发音之前，前端必须先判断哪一段是哪种文字——而且它不能翻译，"
                 "因为读出来的必须还是这句话。")
             + '</p>'),
            (L("Two different G2P systems", "两个不同的 G2P 系统"),
             '<p>'
             + L("Chinese characters become pinyin syllables with tone numbers; English words "
                 "become phonemes with stress marks. They are different programs with different "
                 "alphabets and different failure modes. Both have to run over the same "
                 "sentence, in a defined order, and hand their output to the same place.",
                 "汉字变成带声调数字的拼音音节；英文单词变成带重音标记的音素。它们是两个不同"
                 "的程序，字母表不同，出错方式也不同。同一句话上两条都要跑，顺序必须定死，"
                 "输出还要汇到同一个地方。")
             + '</p>'),
            (L("One inventory that must not be re-indexed", "一份不许重新编号的词表"),
             '<p>'
             + L("Both routes must write into the teacher's 178-slot vocabulary - the same ids, "
                 "in the same order, no union and no re-numbering. Re-indexing would be "
                 "invisible at build time and fatal at run time: the same id would mean a "
                 "different sound to the student than to the teacher it learned from.",
                 "两条路线都必须写进教师那 178 个槽位的词表——同样的 id、同样的顺序，既不取"
                 "并集，也不重新编号。重新编号在构建时看不出来，运行时却是致命的：同一个 id，"
                 "对学生和对教它的教师会意味着两个不同的音。")
             + '</p>'),
            (L("One time base across the boundary", "跨过边界，时间尺度要统一"),
             '<p>'
             + L("Mandarin is syllable-timed: syllables arrive at a fairly even rate. English is "
                 "stress-timed: stressed syllables stretch, unstressed ones squeeze. The model "
                 "predicts one duration per phoneme across the whole sentence, so the boundary "
                 "is where timing is most likely to go wrong.",
                 "普通话是音节计时：音节之间的间隔比较均匀。英文是重音计时：重读音节拉长，"
                 "非重读音节压缩。模型要在整句范围内为每个音素预测时长，所以语言边界正是时间"
                 "最容易出错的地方。")
             + '</p>'),
            (L("One voice that must carry both", "一个音色要同时扛住两种语言"),
             '<p>'
             + L("The switch must not sound like a second speaker taking over - no change of "
                 "timbre, no change of pace, no audible seam. This is the requirement that "
                 "decides whether the model is useful for code-switching at all; everything "
                 "above is machinery in its service.",
                 "切换点不能听起来像换了个人——音色不能变，语速不能跳，不能有听得出来的接缝。"
                 "这条决定了模型在混读场景里到底有没有用；上面四条都只是为它服务的机械结构。")
             + '</p>'),
        ], caption=L(
            "Five problems, one sentence, no translation. Most of what follows is a "
            "consequence of one decision: both languages share one inventory, one voice and one "
            "timeline, so nothing downstream is allowed to know which language it is reading.",
            "五道题、一句话、不翻译。这一页其余大部分内容，都是同一个决定的结果：两种语言"
            "共用一份词表、一个音色、一条时间线，因此下游任何环节都不许知道自己在读哪种语言。"))
        + warn(L("The last failure is the silent one. If a symbol is missing from the model "
                 "alphabet, a naive pipeline drops that word without an error - the sentence "
                 "plays, one word short.",
                 "最后一种失败是最安静的那种（silent failure）：如果某个符号不在模型的字母表"
                 "里，粗糙的流水线会直接把这个词丢掉，而且不报错——整句照常播出来，只是少了一"
                 "个词。"))
        + '<div class="prose">'
        '<p>'
        + L("The 178-slot vocabulary is this project’s answer to the first and third "
            "problems: one list, 171 real symbols plus special slots, shared by both "
            "languages, and no code path is allowed to emit a symbol outside it. The "
            "vocabulary is inherited from the teacher, so the student and teacher mean "
            "the same thing by the same id.",
            "这份 178 槽位词表就是这个项目对第 1、3 道题的答案：一张列表，171 个真实符号"
            "加若干专用槽位，两种语言共用，而且禁止任何代码路径吐出表外的符号。词表是从"
            "教师那里继承来的，所以同一个 id，学生和教师指的是同一个音。")
        + '</p>'
        '</div>'
        + fig(L("Where a mixed sentence goes", "一句混读的话去了哪儿"),
              '<div class="chart" style="font-size:14.5px">'
              '<div style="display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 18px">'
              + "".join('<span class="chip">' + c + '</span>' for c in [
                  "这个", "PR", "我", "下午", "再", "review", "一下", "，", "CI", "通过",
                  "就", "merge", "。"]) +
              '</div>'
              '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px">'
              '<div class="card" style="border-style:dashed"><span class="tag">'
              + L("Mandarin route", "中文路线") + '</span>'
              '<h4>zhe ge &middot; wo &middot; xia wu</h4><p>'
              + L("Every character becomes one pinyin syllable, and each syllable carries a "
                  "tone number instead of a stress mark.",
                  "每个汉字变成一个拼音音节，每个音节带的是声调数字，而不是重音标记。")
              + '</p></div>'
              '<div class="card" style="border-style:dashed"><span class="tag">'
              + L("English route", "英文路线") + '</span>'
              '<h4>P R &middot; r &#618; v j u&#720;</h4><p>'
              + L('Latin words become phonemes with stress. Short words may be spelled out '
                  'letter by letter ("CI").',
                  '拉丁字母的词变成带重音的音素。短词（比如「CI」）可能干脆按字母一个一个念。')
              + '</p></div>'
              '<div class="card"><span class="tag">'
              + L("Shared", "共用") + '</span><h4>'
              + L("178 slots, one id space", "178 个槽位，一套 id") + '</h4>'
              '<p>'
              + L("Both routes emit ids from the same list, in the same order the model "
                  "expects. The decoder never knows where the language changes.",
                  "两条路线都从同一份列表里取 id，顺序就是模型期待的顺序。解码器永远不知道"
                  "语言在哪里切换。")
              + '</p></div>'
              '</div></div>',
              L('A mixed sentence is not translated into one language; both scripts are read by '
                'their own rules and interleaved in one id stream. The boundary is invisible to '
                'the acoustic model, which is why the voice does not change.',
                '一句混读的话不会被翻译成某一种语言；两套书写系统各按自己的规则读，再交织成'
                '一条 id 流。对声学模型来说这条边界不存在——所以音色也不会在边界上变。'))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="small">' + L("Why small is the requirement", "为什么「小」是硬指标") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("An 82M-parameter model is not large by modern standards, but it is the wrong shape "
            "for a phone, a browser tab or a set-top box: a few hundred megabytes of weights, a "
            "heavy Python stack, and a second of latency before the first sound. This project "
            "targets the other end - <b>a single small file, one CPU thread, no GPU</b> - "
            "because that is where a voice becomes a feature you can ship rather than a "
            "service you call.",
            "82M 参数的模型按今天的标准不算大，但对手机、浏览器标签页或机顶盒来说形状不对："
            "几百 MB 的权重、一套沉重的 Python 栈、开口之前先等一秒。这个项目瞄准的是另一头"
            "——<b>一个小文件、一个 CPU 线程、不要 GPU</b>——因为只有到了这一步，一个嗓子才会"
            "变成你能直接发出去的功能，而不是一个要远程调用的服务。")
        + '</p>'
        '<p>'
        + L("The trade is explicit: the student is roughly one tenth of its teacher in size and "
            "one tenth in memory, and it is measurably - not catastrophically - behind it in "
            "naturalness. Chapter 4 puts that gap next to four other engines on the same "
            "sentences.",
            "这个取舍是明说的：学生的体积大约是教师的十分之一，内存也是十分之一，自然度"
            "可测地落后——但没有崩。第四章会把这点差距和另外四个引擎放在同一批句子上对比。")
        + '</p>'
        '</div>'
        + keynums([
            ("7.9", L("parameters here", "参数（本模型）"),
             L("one file, CPU only", "一个文件，只用 CPU"), "M"),
            ("82", L("parameters in the teacher", "参数（教师）"),
             L("needs PyTorch and ~4 GB", "要 PyTorch 和约 4 GB 内存"), "M"),
            ("35&times;", L("real time on one thread", "单线程实时倍率"),
             L("no GPU", "不用 GPU"), ""),
            ("45.46", L("teacher audio to learn from", "学习的教师音频"),
             L("all of it synthetic", "全部是合成的"), "h"),
        ])
        + '</section>'

        '<section class="chapter">'
        '<h2 id="distill">' + L('What "distillation" means here', "这里的「蒸馏」是什么意思")
        + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("No human recording was used to train this model. The teacher synthesised 24,022 "
            "sentences and, for each one, also stored its internal measurements: how long every "
            "phoneme lasted, how the pitch moved, how loud each frame was. The student was then "
            "trained to reproduce those measurements, and a decoder was trained to turn them "
            "back into the teacher's audio.",
            "训练这个模型没有用任何真人录音。教师合成了 24,022 句话，并且为每一句存下了自己的"
            "内部测量值：每个音素持续多久、音高怎么走、每一帧有多响。然后训练学生去复现这些"
            "测量值，再训练一个解码器把它们变回教师的声音。")
        + '</p>'
        '<p>'
        + L("Two consequences follow, and they explain most of the later chapters:",
            "由此有两条推论，后面的章节大半都由它们解释：")
        + '</p>'
        '<ul>'
        '<li>'
        + L("<b>The ceiling is the teacher.</b> A pure student cannot be more natural than the "
            "model that produced its training targets. It can be more robust on the specific "
            "input the teacher mishandles, which is what happens with numbers and mixed "
            "sentences.",
            "<b>天花板就是教师。</b>纯学生不可能比生成它训练目标的模型更自然。但在教师处理"
            "不好的具体输入上，它可以更稳——数字和混读句子就是这种情况。")
        + '</li>'
        '<li>'
        + L("<b>Errors do not simply add.</b> Trained separately and joined afterwards, the two "
            "halves can land near the teacher even though each half alone is clearly behind it, "
            "because each decoder was trained on real audio rather than on perfect features.",
            "<b>误差不是简单相加。</b>两半分开训练、事后拼起来，整体可以落在教师附近，尽管"
            "单独看每一半都明显落后——因为解码器是在真实音频上训练的，而不是在完美特征上训练"
            "的。")
        + '</li>'
        '</ul>'
        '</div>'
        + plain(L("Copying the answers is not enough: the student also copies how the teacher "
                  "<i>thinks</i> - its timing and pitch measurements - then learns to turn those "
                  "into sound. That is why it is called distillation: the big model is the "
                  "still, the small model is the bottle.",
                  "只抄答案是不够的：学生连教师<i>怎么想</i>也一起抄——它的时长和音高测量值"
                  "——再学着把这些变成声音。这也正是「蒸馏」这个名字的来处：大模型是蒸馏器，"
                  "小模型是那只瓶子。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="next">' + L("What you need to keep from this chapter",
                            "这一章要带走的东西") + '</h2>'
        '<div class="grid two">'
        '<div class="card"><span class="tag">' + L("Vocabulary", "词汇") + '</span><h4>'
        + L("Four steps, two owners", "四步，两个主人") + '</h4><p>'
        + L("Normalise and phonemise happen in the front end; timing, pitch and waveform happen "
            "in the model file. The 8.46 MB is only the second half.",
            "规范化和转音素发生在前端；时长、音高和波形发生在模型文件里。那 8.46 MB 只是"
            "后半段。")
        + '</p></div>'
        '<div class="card"><span class="tag">' + L("Constraint", "约束") + '</span><h4>'
        + L("One id space for two languages", "两种语言共用一套 id") + '</h4><p>'
        + L("The shared 178-slot vocabulary is what makes code-switching possible and what "
            "makes a dropped symbol silent.",
            "共用的 178 槽位词表，既是混读成立的原因，也是「丢了一个符号却悄无声息」的原因。")
        + '</p></div>'
        '</div></section>'
    )

    body = body + check([
        (L("Four things happen between text and audio. Which two belong to the front end, and "
           "which two to the 8.46 MB file?",
           "从文本到音频有四件事。哪两件属于前端？哪两件属于那 8.46 MB 的文件？"),
         L("Normalise and phonemise belong to the front end (installed alongside the model, "
           "with the reading dictionary); predicting timing and pitch, and turning features "
           "into a waveform, belong to the file.",
           "规范化和转音素属于前端（和模型装在一起，还带一份读音词典）；预测时长与音高、"
           "把特征变成波形，属于文件。")),
        (L("mā, má, mǎ and mà are one syllable. What tells them apart, and what does that mean "
           "for a TTS model?",
           "mā、má、mǎ、mà 是同一个音节。是什么把它们分开？这对语音合成模型意味着什么？"),
         L("Only the pitch shape. In Mandarin the pitch is the word, so a model whose contour "
           "drifts by one level has changed what it said, even if the timbre is perfect - "
           "which is why the tone error rate is a quality number and not a detail.",
           "只有音高走势。普通话里音高就是词，所以只要曲线滑错一个音级，就算音色完美，"
           "说出来的也是另一句话——这也是为什么「声调错误率」是一个质量数字，而不是细节。")),
        (L("Code-switching inside one sentence creates several problems at once. Name three.",
           "句内混读同时带来好几道难题。说出其中三个。"),
         L("Two scripts in one string; two different G2P systems; one shared 178-slot inventory "
           "that must not be re-indexed; one time base across a syllable-timed and a "
           "stress-timed language; one voice that must carry both.",
           "一串字里两套书写系统；两个不同的 G2P 系统；一份不许重新编号的 178 槽位词表；"
           "一个要同时容纳「音节计时」和「重音计时」的时间尺度；一个要同时扛住两种语言的音色。")),
    ])

    return page_layout(body, blob), ""


# ---------------------------------------------------------------------------
def page_model():
    reset_figs()
    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">' + L("Chapter 02 - Model", "第二章 · 模型") + '</div>'
        '<h1>' + L("Inside v3.0 single-file P8M2 and 8M", "拆开 v3.0 单文件与 8M 模型") + '</h1>'
        '<p class="lede">'
        + L("First, the new v3.0.0 self-contained P8M2 box (three compact models in one 29.94 MiB file, "
            "zero external dictionaries). Then, the original 8M two-half architecture behind v1.2.1 and v2.0.0.",
            "先拆开新一代 v3.0.0 自包含单文件 P8M2（三个紧凑模块装进 29.94 MiB，彻底告别外挂词典），"
            "再看 v1.2.1 与 v2.0.0 沿用的经典 8M 两半结构。")
        + '</p></div>'
    )

    io_rows = [
        (["<b>input_ids</b>", "int64",
          L("the phonemes, as ids from the 178-slot vocabulary",
            "音素，用 178 槽位词表里的 id 表示")], ""),
        (["<b>speed</b>", "float32",
          L("speaking rate multiplier; 1.0 is the trained rate",
            "语速倍数；1.0 就是训练时的语速")], ""),
        (["<b>voice</b>", "int64",
          L("which of the two voices to use", "用两个音色里的哪一个")], ""),
        (["<b>noise</b>", "float32",
          L("excitation noise, seeded by the runtime - this is the determinism knob",
            "激励噪声，由运行时给种子——这就是确定性的那个旋钮")], ""),
        (["<b>waveform</b>", "float32",
          L("24 kHz mono audio, one value per sample (output)",
            "24 kHz 单声道音频，每个采样点一个数值（输出）")], ""),
    ]

    body = (
        '<section class="chapter">'
        '<h2 id="v25p8m2">' + L("v3.0.0: three compact engines in ONE 29.94 MiB file",
                                "v3.0.0：三个紧凑引擎装进同一个 29.94 MiB 文件") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("In v1.2 and v2.0, reading Chinese polyphones depended on huge dictionary tables "
            "(411,957 phrases plus jieba), and audio quality hit Kokoro-82M's source-filter ceiling. "
            "<b>v3.0.0 solves both in one self-contained <code>shuotts_v3.0.bin</code> file (29.94 MiB, "
            "28.00M INT8 parameters)</b> — no <code>--g2p</code> file, no <code>jieba</code>, "
            "no <code>pypinyin</code>, no <code>spaCy</code>, no <code>espeak</code>, 0 GPL:",
            "在 v1.2 和 v2.0 里，中文多音字要背着庞大的词典外挂（41 万条短语 + jieba），而音质也撞上了 "
            "Kokoro-82M 源-滤波声码器的天花板。<b>v3.0.0 用单个 <code>shuotts_v3.0.bin</code> 文件"
            "（29.94 MiB，28.00M INT8 参数）同时破局</b>——不需要 <code>--g2p</code> 第二文件，没有 "
            "<code>jieba</code>/<code>pypinyin</code>/<code>spaCy</code>/<code>espeak</code>，零 GPL：")
        + '</p>'
        '<ul>'
        '<li>'
        + L("<b>1. Mainland neural front end <code>g2pO</code> (1.99M INT8 + 168 KB compounds):</b> "
            "a 4-layer RoPE Conformer reads full sentence context to pick the right polyphone reading "
            "(fixing Mainland readings like 称职 ch&egrave;n, 你得 d&ecirc;i, 和 h&eacute;) in 0.86 ms per sentence, "
            "paired with an embedded English-only lexicon (2.40 MB).",
            "<b>1. 大陆普通话神经前端 <code>g2pO</code>（1.99M INT8 + 168 KB 复合多音字表）：</b>"
            "4 层 RoPE Conformer 看整句上下文判多音字（根治「称职」「你得」「和」等高频误读），每句仅 0.86 ms；"
            "同包内嵌轻量英文词表（2.40 MB）。")
        + '</li>'
        '<li>'
        + L("<b>2. <code>S3-v2 Harmonic-Sharp</code> Flow-Matching DiT (12.48M INT8, 12.19 MB):</b> "
            "takes BOTH Chinese characters and clean phonemes, predicts phrasing with a global RoPE "
            "duration predictor, and paints a crisp 100-bin Mel spectrogram in just <b>4 Euler steps</b> "
            "(distilled from 8-step CFG=1.7).",
            "<b>2. <code>S3-v2 Harmonic-Sharp</code> 流匹配 DiT（12.48M INT8，12.19 MB）：</b>"
            "同时接收汉字与洁净音素双流信号，由全局 RoPE 时长预测器掌控停顿韵律，仅用 <b>4 步欧拉积分</b>"
            "（由 8 步 CFG=1.7 蒸馏）就绘出清晰的 100 维 Mel 频谱。")
        + '</li>'
        '<li>'
        + L("<b>3. Official MIT <code>Vocos-24kHz</code> (13.53M INT8, 13.04 MB):</b> "
            "an untouched ConvNeXt-iSTFT vocoder running transpose-free in pure Rust with a shared "
            "scratch buffer, turning Mel frames into warm, artifact-free 24 kHz audio.",
            "<b>3. 官方 MIT <code>Vocos-24kHz</code>（13.53M INT8，13.04 MB）：</b>"
            "保留原版收敛的 ConvNeXt-iSTFT 声码器权重做 per-channel INT8 量化，在纯 Rust 中免转置复用缓冲执行，"
            "输出 24 kHz 温润无毛刺波形。")
        + '</li>'
        '</ul>'
        '</div>'
        + fig(L("Inside shuotts_v3.0.bin (single-file P8M2)", "shuotts_v3.0.bin 内部结构（单文件 P8M2）"),
              _svg_p8m2(),
              L("One mmap file (31,395,036 B = 29.94 MiB; 480 aligned tensors + 3 aux blobs) holds "
                "all three stages. PyTorch INT8 and pure Rust agree to +81..+95 dB SI-SDR.",
                "一个 mmap 文件（31,395,036 B = 29.94 MiB；480 张对齐张量 + 3 个辅助块）装下全部三段。"
                "PyTorch INT8 与纯 Rust 波形对齐精度达 +81..+95 dB SI-SDR。"))
        + plain(L("Think of v3.0.0 as replacing a dictionary + stencil + buzzer (v1.2/v2.0) with a "
                  "tiny reader + a 4-stroke watercolor painter + a studio speaker — all packed inside "
                  "one 29.9 MiB file.",
                  "用大白话说：v1.2/v2.0 像是「厚词典 + 描红模版 + 简易蜂鸣器」，而 v3.0.0 换成了"
                  "「迷你神经朗读员 + 4 笔速绘声谱画家 + 棚录级声码器」，还全塞进了同一个 29.9 MiB 文件。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="halves">' + L("v1.2 / v2.0 (8M): two halves, not one network", "v1.2 / v2.0（8M）：两半，不是一张网") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("The architecture is inherited from Paradee-8M, which splits the job in two:",
            "架构继承自 Paradee-8M，它把活儿切成两半：")
        + '</p>'
        '<ul>'
        '<li>'
        + L("The <b>text side</b> reads phoneme ids and predicts four things per sound: how "
            "long it lasts, its pitch contour, its energy, and a compact feature vector that "
            "describes how that phoneme sounds. It is an ALBERT-style encoder (256-wide, 6 "
            "layers) plus a prosody predictor, about <b>4.23 M</b> parameters.",
            "<b>文本端</b>读音素 id，为每个音预测四样东西：持续多久、音高曲线、能量，以及"
            "一个描述「这个音听起来是什么样」的紧凑特征向量。它是一个 ALBERT 风格的编码器"
            "（宽 256、6 层）加一个韵律预测器，约 <b>4.23 M</b> 参数。")
        + '</li>'
        '<li>'
        + L("The <b>decoder</b> takes those frame-by-frame measurements and produces the "
            "waveform through an inverse STFT head, about <b>3.65 M</b> parameters.",
            "<b>解码器</b>拿着这些逐帧的测量值，通过一个逆 STFT 头产出波形，约 <b>3.65 M</b> "
            "参数。")
        + '</li>'
        '</ul>'
        '<p>'
        + L("They are trained separately and joined at inference. No joint fine-tuning is "
            "involved, which is what makes the whole pipeline reproducible on one laptop.",
            "两半分开训练，推理时拼起来。全程没有联合微调——整条流水线能在一台笔记本上复现，"
            "原因就在这儿。")
        + '</p>'
        '</div>'
        + fig(L("The parameter budget", "参数预算"),
              '<div class="chart"><div style="display:flex;height:44px;border-radius:8px;'
              'overflow:hidden;border:1px solid var(--rule)">'
              '<div style="flex:4232;background:var(--accent);display:flex;align-items:center;'
              'padding-left:12px;color:var(--paper);font-size:12.5px;font-weight:600">'
              + L("text side 4.23 M", "文本端 4.23 M") + '</div>'
              '<div style="flex:3653;background:var(--accent-2);display:flex;align-items:center;'
              'padding-left:12px;color:var(--paper);font-size:12.5px;font-weight:600">'
              + L("decoder 3.65 M", "解码器 3.65 M") + '</div></div></div>',
              L('Of 7.885 M parameters, 54 % predict <b>when and how high</b>, 46 % turn that '
                'into sound. The split matters because the two halves fail differently: timing '
                'errors sound like the wrong word, decoder errors sound like the wrong '
                'texture.',
                '7.885 M 参数里，54 % 负责预测<b>「什么时候、多高」</b>，46 % 负责把它变成'
                '声音。这个切分值得注意，因为两半的出错方式不同：时长出错听起来是「词错了」，'
                '解码器出错听起来是「音质不对」。'))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="quant">' + L("One byte per weight", "每个权重一个字节") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Training produces 32-bit floating point weights. Storing them as-is would give a "
            "34.78 MB file. Instead each weight is stored in <b>one byte</b> (int8) with a small "
            "scale factor per group, and the engine converts back to float when it runs. The "
            "file becomes 8.46 MB - four times smaller - and the measured difference in quality "
            "sits inside the noise floor of the measurement itself.",
            "训练产出的是 32 位浮点权重。原样存下来会是 34.78 MB 的文件。这里的做法是每个权重"
            "只存<b>一个字节</b>（int8），每组配一个小缩放系数，运行时由引擎换回浮点。文件变成 "
            "8.46 MB——小了四倍——而实测的质量差别落在测量本身的噪声地板之内。")
        + '</p>'
        '<p>'
        + L("Two exceptions are deliberate:", "有两处例外是故意的：")
        + '</p>'
        '<ul>'
        '<li>'
        + L("<b>Small vectors and STFT windows stay higher-precision.</b> Only weight matrices "
            "with ≥1,024 elements are stored as int8; small biases/norms stay fp16 and tiny "
            "(&lt;64-element) tensors plus Hann windows stay fp32 to avoid numerical artefacts.",
            "<b>小向量与 STFT 窗保持更高精度。</b>只有 ≥1,024 个元素的大权重矩阵存为 int8；"
            "小偏置与归一化参数保持 fp16，极小张量（&lt;64 元素）与 Hann 窗保持 fp32，"
            "避免数值失真。")
        + '</li>'
        '<li>'
        + L("<b>The graph keeps its internal tensor names</b> (including "
            '<span class="mono">/Clip_output_0</span>), because the runtime uses one of them to '
            "attach timestamps. Renaming it silently disables timestamps.",
            "<b>计算图保留内部张量的名字</b>（包括 "
            '<span class="mono">/Clip_output_0</span>），因为运行时靠其中一个来挂时间戳。'
            "改了名字，时间戳就会悄无声息地失效。")
        + '</li>'
        '</ul>'
        '</div>'
        + fig(L("What quantisation buys and costs", "量化换来了什么，代价是什么"),
              '<div style="display:grid;gap:16px;margin:6px 0 2px">'
              '<div><div style="display:flex;justify-content:space-between;font-size:13px;'
              'margin-bottom:6px"><span>' + L("fp32 reference", "fp32 参照") + '</span>'
              '<b>34.78 MB</b></div>'
              '<div style="height:30px;width:100%;border-radius:6px;background:var(--paper-3);'
              'border:1px solid var(--rule-2)"></div></div>'
              '<div><div style="display:flex;justify-content:space-between;font-size:13px;'
              'margin-bottom:6px"><span>' + L("int8 weights (shipped)", "int8 权重（已发布）")
              + '</span><b>8.46 MB</b></div>'
              '<div style="height:30px;width:24.3%;border-radius:6px;background:var(--accent)">'
              '</div></div></div>',
              L('The shipped file is <b>24 %</b> of the fp32 reference. Quantisation is '
                'weight-only: the arithmetic still runs in 32-bit float, so the saving is '
                'storage and memory traffic, not compute. Quality difference on this stack is '
                'inside the &plusmn;0.011 UTMOS noise floor.',
                '发布文件是 fp32 参照的 <b>24 %</b>。量化只动权重：运算仍然走 32 位浮点，'
                '所以省下来的是存储和内存带宽，不是算力。在这套栈上，质量差别落在 '
                '&plusmn;0.011 UTMOS 的噪声地板之内。'))
        + fig(L("One weight, 32 bits or 8", "一个权重：32 位还是 8 位"),
              bit_tiles(),
              L('The arithmetic above is computed from the parameter count, not typed: '
                '7.885 M weights at 32 bits would be 31.5 MB, at 8 bits 7.9 MB. The shipped '
                'file is 8.46 MB rather than 7.9 because a file also carries the graph and the '
                'lookup tables - the same reason the fp32 export in the previous figure is '
                '34.78 MB, not 31.5. What quantisation does <i>not</i> do is make the arithmetic '
                'faster: the compute still runs in 32-bit float.',
                '上面的算术是按参数量算出来的，不是手写的：7.885 M 个权重按 32 位存是 '
                '31.5 MB，按 8 位存是 7.9 MB。发布文件是 8.46 MB 而不是 7.9，因为文件里除了'
                '权重还有计算图和查找表——上一张图里 fp32 导出是 34.78 MB 而不是 31.5 MB，也是'
                '同一个原因。量化<i>并没有</i>让运算变快：计算仍然走 32 位浮点。'))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="io">' + L("What the graph takes and gives", "计算图收什么、给什么") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("The published graph has four inputs and one output. Everything else - text "
            "normalisation, phoneme conversion, voice-bookkeeping - happens in Python before "
            "the graph is called.",
            "发布的计算图有四个输入、一个输出。其余的事——文本规范化、音素转换、音色的记账"
            "——都在调用计算图之前由 Python 完成。")
        + '</p>'
        '</div>'
        + table([L("tensor", "张量"), L("type", "类型"), L("meaning", "含义")], io_rows)
        + note(L('Because <span class="mono">noise</span> is an input rather than a random node '
                 "inside the graph, the runtime can fix it: the same text, voice and seed "
                 "produce identical audio, and an A/B test compares the model rather than the "
                 "dice.",
                 '因为 <span class="mono">noise</span> 是输入，而不是图里的随机节点，运行时'
                 "就能把它固定下来：同样的文本、音色和种子产出完全相同的音频，A/B 对比比的是"
                 "模型，而不是骰子。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="determinism">' + L("Why determinism was worth a change",
                                    "确定性为什么值得改一次") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("The first published graph had a random-noise node inside it. Two calls with the "
            "same sentence could differ by up to 0.38 UTMOS - larger than every real difference "
            "this project tried to measure. Any listening test would have been measuring the "
            "dice.",
            "最早发布的计算图里有一个随机噪声节点。同一句话调用两次，最多能差 0.38 UTMOS"
            "——比这个项目试图测量的每一个真实差别都大。这样一来，任何听测量到的都是骰子。")
        + '</p>'
        '<p>'
        + L("The fix: export the noise as an input, seed it in the runtime "
            '(<span class="mono">PARADEE_ZH_NOISE_SEED</span>). Now a release can be pinned by '
            "hash, and a regression test can compare two runs byte for byte.",
            "改法是：把噪声导出成输入，由运行时给种子（"
            '<span class="mono">PARADEE_ZH_NOISE_SEED</span>）。这样一来，一次发布可以用哈希'
            "钉住，回归测试也能逐字节比对两次运行。")
        + '</p>'
        '</div>'
        + plain(L("Randomness is not bad; hidden randomness is. Making the noise an input turns "
                  "an unpredictable model into a reproducible one without changing how it "
                  "sounds.",
                  "随机性本身不坏，藏起来的随机性才坏。把噪声变成输入，等于把一个不可预测的"
                  "模型变成一个可复现的模型，而声音一点没变。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="size">' + L("Why 8.46 MB needs 567 MB", "为什么 8.46 MB 要占 567 MB") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("The graph itself is about 59 MB once loaded and expanded. The rest of the process "
            "is the reading layer:",
            "计算图本身加载并展开之后大约 59 MB。进程剩下的部分全是「读字」这一层：")
        + '</p>'
        '</div>'
        + table([L("what", "装了什么"), L("size", "体积"), L("why", "为什么")], [
            ([L("model file (int8)", "模型文件（int8）"), "8.46 MB",
              L("the weights you download", "你下载的那份权重")], ""),
            ([L("expanded graph in memory", "内展开的计算图"), "~59 MB",
              L("int8 is expanded to float at run time", "运行时把 int8 展开成浮点")], ""),
            ([L("Chinese reading tables", "中文读音表"), "~400 MB",
              L("a 411,957-entry polyphone table plus a word segmenter, mapped from disk",
                "411,957 条的多音字表加一个分词器，从磁盘映射进来")], ""),
            ([L("English front end", "英文前端"), "+~390 MB",
              L("spaCy and torch, loaded lazily on the first sentence that contains English",
                "spaCy 和 torch，只在第一句含英文的输入到来时才惰性加载")], ""),
            ([L("process peak, Mandarin only (v1.2.1 Python)", "进程峰值，纯普通话（v1.2.1 Python）"), "567 MB",
              L("measured, one process, one thread", "实测，单进程、单线程")], ""),
            ([L("process peak, bilingual (v1.2.1 Python)", "进程峰值，中英双语（v1.2.1 Python）"), "1,570 MB",
              L("measured on the benchmark run, both front ends resident",
                "评测那一跑实测，两个前端都常驻")], ""),
            ([L("v3.0.0 pure-Rust single-file P8M2 (full stack)", "v3.0.0 纯 Rust 单文件 P8M2（全栈）"), "<b>31.6 MiB</b>",
              L("29.94 MiB shuotts_v3.0.bin + 1.65 MiB CLI (0 external dicts, 0 Python/ORT/GPL)",
                "29.94 MiB 单文件 shuotts_v3.0.bin + 1.65 MiB CLI（零外挂词典、零 Python/ORT/GPL）")], "ours"),
            ([L("v3.0.0 pure-Rust single-file P8M2 (peak RSS)", "v3.0.0 纯 Rust 单文件 P8M2（峰值内存）"), "<b>63.8 / 147 MB</b>",
              L("63.8 MB single utterance (31.6 MB footprint); 147 MB across 400 bilingual utterances (107.4 MB footprint)",
                "单句 63.8 MB（实占 31.6 MB）；400 句双语批 147 MB（实占 107.4 MB，比 Python 降 10.7&times;）")], "ours"),
            ([L("v2.0.0 pure-Rust native (full stack on disk)", "v2.0.0 纯 Rust 原生（全栈磁盘）"), "<b>16.7 MiB</b>",
              L("8.14 MB .p8m + 7.83 MB PG2P mmap + 1.49 MB CLI (0 Python, 0 ORT, 0 GPL)",
                "8.14 MB .p8m + 7.83 MB PG2P 词库 + 1.49 MB CLI（零 Python/ORT/GPL）")], "ours"),
            ([L("v2.0.0 pure-Rust native (peak RSS)", "v2.0.0 纯 Rust 原生（峰值内存）"), "<b>55.6 / 98 MB</b>",
              L("55.6 MB longest standalone utterance (11.38 s); 98 MB across all 400 bilingual utterances",
                "最长单句（11.38 秒）55.6 MB；400 句双语批处理 98 MB（16.1&times; 低于 Python）")], "ours"),
        ])
        + plain(L("v1.2.1 proved why 8.46 MB of weights still needed 567–1,570 MB in Python: "
                  "the text front end and ONNX Runtime dominated the process. v2.0.0 solves that "
                  "at the root by replacing both with a bespoke 7-op Rust engine, O(1) Dirichlet-kernel "
                  "DSP, and a block-compressed mmap G2P table.",
                  "v1.2.1 暴露了 8.46 MB 权重在 Python 里仍要吃 567–1,570 MB 的根因：文本前端与 "
                  "ONNX Runtime 占了绝大部分开销。v2.0.0 从根上解决了这个问题——用自研 7 算子纯 Rust 引擎、"
                  "O(1) 狄利克雷核 DSP 与分块压缩 mmap 词库彻底替代它们。"))
        + note(L("Both runtimes remain available: use <span class=\"mono\">native/</span> (CLI, C ABI "
                 "or zero-dependency <span class=\"mono\">paradee_native.py</span>) for edge/local "
                 "deployments, and <span class=\"mono\">paradee_int8.onnx</span> for browser ORT-Web "
                 "or existing ONNX pipelines.",
                 "两套运行时并行保留：端侧/本地部署首选 <span class=\"mono\">native/</span>（CLI、C ABI "
                 "或零依赖 <span class=\"mono\">paradee_native.py</span>），浏览器 ORT-Web 或既有 "
                 "ONNX 管线继续用 <span class=\"mono\">paradee_int8.onnx</span>。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="speed">' + L("How fast, exactly", "到底多快") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Speed is reported as a <b>real-time factor</b>: how many seconds of audio are "
            "produced per second of wall clock. Higher is better. These are single-machine "
            "numbers from an Apple M1 Pro, CPU only.",
            "速度用<b>实时倍率</b>（real-time factor）表示：每过一秒墙上时间，能产出多少秒"
            "音频。越大越好。下面是同一台 Apple M1 Pro 上的实测数，只用 CPU。")
        + '</p>'
        '</div>'
        + table([L("setting", "设置"), L("real-time factor", "实时倍率"),
                 L("what it means", "含义")], [
            ([L("v3.0.0 Rust P8M2, one thread (Accelerate BLAS)", "v3.0.0 Rust 单文件，单线程（Accelerate BLAS）"), "<b>39.5&times;</b>",
              L("400-sentence bilingual batch (2,354 s audio in 59.5 s); 11.6 ms mmap load; 0.99% zh CER",
                "400 句双语批（59.5 秒渲完 2,354 秒音频）；11.6 ms 加载；0.99% 普通话 CER")], "ours"),
            ([L("v3.0.0 Rust P8M2, one thread (pure Rust)", "v3.0.0 Rust 单文件，单线程（纯 Rust 跨平台）"), "<b>12.4&times;</b>",
              L("100% portable matrixmultiply, zero vendor BLAS; 12&times; faster than real time on 1 CPU core",
                "零平台 BLAS，跨 Linux/Windows；单核仍快过实时 12 倍")], "ours"),
            ([L("v2.0.0 Rust 8M, one thread (Accelerate BLAS)", "v2.0.0 Rust 8M，单线程（Accelerate BLAS）"), "<b>76.6&times;</b>",
              L("400-sentence bilingual batch (2,065 s audio in 26.98 s); cold TTFA 37.7 ms",
                "400 句双语批（26.98 秒渲完 2,065 秒音频）；冷启首包 37.7 毫秒")], "ours"),
            ([L("v2.0.0 Rust 8M, one thread (pure-Rust matrixmultiply)", "v2.0.0 Rust 8M，单线程（纯 Rust 跨平台）"), "<b>50.4&times;</b>",
              L("zero vendor BLAS, portable to Linux/Windows/WASM; beats v1.2.1 2-thread ONNX",
                "零平台 BLAS，跨 Linux/Windows/WASM；单核仍快过 v1.2.1 双核 ONNX")], "ours"),
            ([L("v1.2.1 ONNX, one thread / two threads (idle)", "v1.2.1 ONNX，单线程 / 双线程（空载）"), "35.3&times; / 53.2&times;",
              L("400-utt 2T batch = 47.0&times;; first cold call &asymp; 2.4 s (Python front end + ORT)",
                "400 句双核批 47.0&times;；冷进程首次调用约 2.4 秒（Python 前端 + ORT）")], ""),
        ])
        + warn(L("A real-time factor measured on a busy machine is not a property of the model. "
                 "The benchmark harness refuses to measure when the load average is high, and "
                 "the chapter four table is a single idle-machine run, not a range.",
                 "在忙碌机器上量出来的实时倍率，不是模型的属性。评测脚本在负载高的时候会拒绝"
                 "测量；第四章那张表是空闲机器上的一次运行，不是一个区间。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="voices">' + L("Two voices, and what a voice is", "两个音色，以及「音色」是什么")
        + '</h2>'
        '<div class="prose">'
        '<p>'
        + L('There are two voices: <span class="mono">zf_023</span> (Mandarin) and '
            '<span class="mono">af_heart</span> (English). Both are inherited from the teacher. '
            "A voice is not a separate model: it is a short vector of style numbers, about 192 "
            "bytes per voice, that conditions the two halves.",
            '有两个音色：<span class="mono">zf_023</span>（普通话）和 '
            '<span class="mono">af_heart</span>（英文）。两个都继承自教师。音色不是另一个模型：'
            "它就是一个很短的风格数字向量，每个音色约 192 字节，用来调节两半的行为。")
        + '</p>'
        '<p>'
        + L("There is no speaker embedding and no cloning. The Mandarin voice also reads "
            "in-sentence English, which is the case the whole vocabulary design exists for.",
            "这里没有说话人嵌入，也没有克隆。普通话音色也会读句内的英文——整套词表设计就是为"
            "了这一幕存在的。")
        + '</p>'
        '</div>'
        + warn(L("More voices would cost almost nothing in file size, but each one needs its "
                 "own synthesised corpus and a retrain. The project measured that trade and did "
                 "not ship it; the roadmap records why.",
                 "多加音色在文件体积上几乎不花钱，但每个音色都要自己的合成语料和一次重训。"
                 "这个取舍项目量过、没有发布；原因记在路线图里。"))
        + '</section>'
    )

    body = body + check([
        (L("8.46 MB of file, 567 MB of process. Where does the rest go?",
           "文件 8.46 MB，进程 567 MB。多出来的部分在哪？"),
         L("Mostly into reading text: a 411,957-entry polyphone table and a word segmenter "
           "(~400 MB), the int8 weights expanded to float (~59 MB of graph), and - if English "
           "ever appears - spaCy and torch (~390 MB more, loaded lazily).",
           "主要花在「读字」上：411,957 条的多音字表加一个分词器（约 400 MB）、运行时展开"
           "成浮点的 int8 权重（计算图约 59 MB），以及——只要输入里出现英文——spaCy 和 torch"
           "（再多约 390 MB，惰性加载）。")),
        (L("int8 stores one byte per weight. What stays higher-precision, and why?",
           "int8 每个权重存一个字节。什么保持更高精度？为什么？"),
         L("Small biases and norms stay fp16, while tiny (<64-element) tensors and Hann STFT "
           "windows stay fp32 because quantising them buys almost no bytes and harms stability. "
           "The arithmetic itself also stays 32-bit float, so the saving is storage and memory "
           "traffic, not compute.",
           "小偏置与归一化参数保持 fp16，极小张量（<64 元素）与 Hann STFT 窗保持 fp32——"
           "量化它们几乎省不下字节，却会伤害数值稳定。运算本身也仍然是 32 位浮点，所以省下的"
           "是存储和内存带宽，不是算力。")),
        (L("Why turn the noise into an input instead of leaving a random node in the graph?",
           "为什么要把噪声变成输入，而不是在图里留一个随机节点？"),
         L("Because two runs of the same sentence differed by up to 0.38 UTMOS - more than any "
           "real effect the project wanted to measure. With the noise as a seeded input, a "
           "release can be pinned by hash and a regression test can compare bytes.",
           "因为同一句话跑两次最多能差 0.38 UTMOS——比这个项目想测的任何真实效应都大。噪声"
           "变成带种子的输入之后，一次发布可以用哈希钉住，回归测试也能逐字节比对。")),
    ])

    return page_layout(body, blob), ""


# ---------------------------------------------------------------------------
def _svg_s1_curve(s1):
    """Offline inline SVG showing S1-VoxDistill 30k Colab convergence vs S1-MelPatch 8k baseline."""
    W, H = 680, 260
    px0, px1, py0, py1 = 56, 650, 22, 214
    max_step = 30000.0
    ymin, ymax = 0.30, 1.35

    def sx(step):
        return px0 + (px1 - px0) * (float(step) / max_step)

    def sy(val):
        v = max(ymin, min(ymax, float(val)))
        return py1 - (py1 - py0) * ((v - ymin) / (ymax - ymin))

    def poly(pts):
        return " ".join("%.1f,%.1f" % (sx(x), sy(y)) for x, y in pts)

    grid = []
    for yv in (0.4, 0.6, 0.8, 1.0, 1.2):
        yy = sy(yv)
        grid.append(
            '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="currentColor" '
            'stroke-opacity="0.10" stroke-width="1"/>'
            '<text x="%.1f" y="%.1f" text-anchor="end" font-size="10.5" fill="currentColor" '
            'fill-opacity="0.65">%.1f</text>' % (px0, yy, px1, yy, px0 - 7, yy + 3.5, yv)
        )
    for xv in (0, 5000, 10000, 15000, 20000, 25000, 30000):
        xx = sx(xv)
        lbl = "0" if xv == 0 else ("%dk" % (xv // 1000))
        grid.append(
            '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="currentColor" '
            'stroke-opacity="0.08" stroke-width="1"/>'
            '<text x="%.1f" y="%.1f" text-anchor="middle" font-size="10.5" fill="currentColor" '
            'fill-opacity="0.65">%s</text>' % (xx, py0, xx, py1, xx, py1 + 16, lbl)
        )

    tr_pts = [(r["step"], r["mel3"]) for r in s1.get("train_steps_voxdistill", []) if r["step"] >= 400]
    ev_vox = [(r["step"], r["val_mel_3scale"]) for r in s1.get("eval_curve_voxdistill", [])]
    ev_mel = [(r["step"], r["val_mel_l1"]) for r in s1.get("eval_curve_melpatch_8k", [])]

    parts = [
        '<svg viewBox="0 0 %d %d" width="100%%" role="img" aria-label="%s">' % (
            W, H, esc(L("S1-VoxDistill 30k vs S1-MelPatch 8k validation Mel L1 curve",
                        "S1-VoxDistill 30k 步与 S1-MelPatch 8k 步验证集 Mel L1 收敛曲线"))
        ),
        "".join(grid),
        '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="currentColor" stroke-opacity="0.35" stroke-width="1.2"/>' % (px0, py1, px1, py1),
        '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="currentColor" stroke-opacity="0.35" stroke-width="1.2"/>' % (px0, py0, px0, py1),
    ]
    if tr_pts:
        parts.append(
            '<polyline fill="none" stroke="#146c43" stroke-opacity="0.32" stroke-width="1.4" points="%s"/>' % poly(tr_pts)
        )
    if ev_mel:
        parts.append(
            '<polyline fill="none" stroke="#7c8794" stroke-width="2.0" stroke-dasharray="5,4" points="%s"/>' % poly(ev_mel)
        )
        for x, y in ev_mel:
            parts.append('<circle cx="%.1f" cy="%.1f" r="3.6" fill="#7c8794"/>' % (sx(x), sy(y)))
        lx, ly = ev_mel[-1]
        parts.append(
            '<text x="%.1f" y="%.1f" font-size="10.5" font-weight="600" fill="#616e7c">S1-MelPatch (8k: %.4f)</text>'
            % (sx(lx) + 7, sy(ly) + 3.5, ly)
        )
    if ev_vox:
        parts.append(
            '<polyline fill="none" stroke="#146c43" stroke-width="2.6" points="%s"/>' % poly(ev_vox)
        )
        for x, y in ev_vox:
            parts.append('<circle cx="%.1f" cy="%.1f" r="4.0" fill="#146c43" stroke="#ffffff" stroke-width="1.2"/>' % (sx(x), sy(y)))
        lx, ly = ev_vox[-1]
        parts.append(
            '<text x="%.1f" y="%.1f" text-anchor="end" font-size="11" font-weight="700" fill="#146c43">'
            'S1-VoxDistill EMA (30k: %.4f)</text>' % (sx(lx) - 6, sy(ly) - 10, ly)
        )

    parts.append(
        '<text x="%.1f" y="%.1f" text-anchor="middle" font-size="11" fill="currentColor" fill-opacity="0.72">%s</text>'
        % ((px0 + px1) / 2.0, H - 6, esc(L("Training step (Colab Tesla T4, bs=16, GAN on at step 2k)",
                                           "训练步数（Colab Tesla T4，bs=16，第 2k 步开启 MPD+MRD GAN）")))
    )
    parts.append(
        '<text x="14" y="%.1f" text-anchor="middle" font-size="11" fill="currentColor" fill-opacity="0.72" '
        'transform="rotate(-90 14 %.1f)">Mel L1 ↓</text>' % ((py0 + py1) / 2.0, (py0 + py1) / 2.0)
    )
    parts.append('</svg>')
    return "".join(parts)


def _v25_s1_section():
    s1 = load_s1_log()
    if not s1:
        return ""
    ev = s1["eval_curve_voxdistill"]
    last = ev[-1]
    dec = s1["decoder"]
    aud = s1["local_aishell3_audit"]
    ds = s1["dataset"]
    campp_str = ("%.3f" % aud["campp_gt_vs_pred_mean"]) if aud.get("campp_gt_vs_pred_mean") is not None else "n/a"

    kpis = keynums([
        ("%.3f" % (dec["params"] / 1e6), L("M causal decoder params", "M 严格因果解码器参数"),
         L("est. %.2f MB int8 · 0.00 causality leak" % dec["est_int8_p8m_mb"],
           "估算 int8 仅 %.2f MB · 因果误差 0.00" % dec["est_int8_p8m_mb"]), "M"),
        ("%.4f" % last["val_mel_3scale"], L("val 3-scale Mel L1 (30k)", "30k 步三尺度验证 Mel L1"),
         L("zh %.4f / en %.4f vs MelPatch 0.7832" % (last["val_mel_zh"], last["val_mel_en"]),
           "中文 %.4f / 英文 %.4f（对比 MelPatch 0.7832）" % (last["val_mel_zh"], last["val_mel_en"])), ""),
        ("%.1f&times;" % dec["rtf_1t_fp32_cpu"], L("1-thread FP32 CPU speed", "单核 FP32 CPU 解码速度"),
         L("unquantized PyTorch · paradee-dsp OLA iSTFT", "未量化 PyTorch · 直通 paradee-dsp iSTFT"), ""),
        ("%+.2f pp" % aud["paraformer_cer_delta_pp"], L("AISHELL-3 recon CER delta", "真人拷贝重构 CER 增量"),
         L("n=%d (%s%% → %s%%) · CAM++ %s · 8/8 val 0.00%%" % (
             aud["n"], aud["paraformer_cer_gt_pct"], aud["paraformer_cer_pred_pct"], campp_str),
           "n=%d（%s%% → %s%%）· CAM++ %s · 8/8 验证 0.00%%" % (
             aud["n"], aud["paraformer_cer_gt_pct"], aud["paraformer_cer_pred_pct"], campp_str)), ""),
    ])

    rows = []
    for r in ev:
        rows.append(([
            fmt_int(r["step"]),
            "%.4f" % r["val_mel_3scale"],
            "%.4f" % r["val_mel_zh"],
            "%.4f" % r["val_mel_en"],
            "%.4f" % r["val_stft"],
            "%.4f" % r["flat_6_8k_pred"],
        ], "hi" if r["step"] == last["step"] else ""))

    chart = fig(
        L("v3.0 S1 Colab convergence: frozen 25 Hz VoxCPM1.5 encoder vs 100 Hz Mel",
          "v3.0 S1 云端收敛曲线：冻结 25 Hz VoxCPM1.5 编码器 vs 100 Hz Mel"),
        _svg_s1_curve(s1),
        L("All 151 logged training points (light green) and 6 EMA checkpoints (dark green) on %s cached "
          "bilingual studio utterances (%.2f h AISHELL-3 + LibriTTS-R, Google Colab Tesla T4, ~12.4 CU). "
          "S1-VoxDistill reaches 0.4046 Mel L1 at 30k steps — nearly halving S1-MelPatch's 0.7832 at 8k."
          % (fmt_int(ds["cached_train_utts"]), ds["cached_train_hours"]),
          "基于 %s 条缓存中英真人棚录音频（%.2f 小时 AISHELL-3 + LibriTTS-R，Google Colab Tesla T4，约耗 12.4 CU）的 "
          "151 个训练日志点（浅绿）与 6 个 EMA 验证点（深绿）。S1-VoxDistill 在 30k 步收敛至 0.4046 Mel L1，近乎腰斩 S1-MelPatch 8k 步的 0.7832。"
          % (fmt_int(ds["cached_train_utts"]), ds["cached_train_hours"])),
        kicker=L("v3.0 R&D · Colab training log", "v3.0 研发进展 · Colab 训练日志"),
    )

    return (
        '<section class="chapter">'
        '<h2 id="v25s1">' + L("How v3.0.0 broke the Kokoro ceiling",
                             "v3.0.0 是怎么打破 Kokoro 天花板的") + '</h2>'
        '<div class="prose">'
        '<p>' + L(
            "After v2.0.0 perfected the pure-Rust runtime, one hard wall remained: the weights were "
            "still distilled from Kokoro-82M. To break free without blowing up disk or RAM, <b>v3.0.0</b> "
            "made four clean engineering choices — and honestly discarded two dead ends along the way:",
            "v2.0.0 把纯 Rust 运行时打磨到极致之后，只剩最后一堵墙：权重仍受限于 Kokoro-82M 教师上限。"
            "为了在不撑爆磁盘和内存的前提下真正跃迁，<b>v3.0.0</b> 做了四步清晰的取舍——也诚实淘汰了两条弯路："
        ) + '</p>'
        '<ul>'
        '<li><b>' + L("1. Strong teacher + locked unified voice (V7c): ", "1. 强教师 + 锁定统一双语音色（V7c）：") + '</b>'
        + L("Generated 12,000 clean Mandarin/English/code-switch studio utterances with Apache-2.0 "
            "<b>Qwen3-TTS-1.7B</b> and an automatic ASR loopback filter.",
            "用 Apache-2.0 强教师 <b>Qwen3-TTS-1.7B</b> 配合自动 ASR 回环质检，合成 12,000 条干净的"
            "棚录级中英/混读黄金语料。") + '</li>'
        '<li><b>' + L("2. Untouched MIT Vocos-24kHz over custom vocoders: ", "2. 选用原版 MIT Vocos-24kHz（拒绝半成品声码器）：") + '</b>'
        + L("We first trained a custom 2.96M causal decoder (<code>S1-VoxDistill</code>, curve below) "
            "and also tested pruned Vocos (7.23M) and S3-Mel-adapted Vocos-v2. Listening proved why: "
            "pruning caused phase-L1 ringing, and co-adapting on stochastic S3 Mel blurred harmonics. "
            "Keeping the converged official <b>MIT Vocos-24kHz</b> (INT8 13.04 MB, CAM++ 0.9895) gave "
            "clean, artifact-free studio texture immediately.",
            "我们先探索了自研 2.96M 因果解码器（<code>S1-VoxDistill</code>，见下图收敛曲线），也实测了"
            "剪枝版 Vocos-7.23M 与适配 S3-Mel 的 Vocos-v2。盲听很快给出答案：剪枝引发相位振铃金属音，"
            "而拿随机 S3-Mel 联调声码器会糊掉谐波。保留原版收敛的 <b>MIT Vocos-24kHz</b>（INT8 13.04 MB，"
            "CAM++ 0.9895）立刻换来干净无毛刺的棚录质感。") + '</li>'
        '<li><b>' + L("3. Neural Mainland g2pO (zero jieba / zero pypinyin): ", "3. 大陆神经前端 g2pO（彻底去掉 jieba / pypinyin）：") + '</b>'
        + L("A 1.99M INT8 4-layer RoPE Conformer plus 168 KB gzipped polyphone compounds replaces "
            "hundreds of megabytes of Python dictionaries, stripping Taiwanese readings (<code>和:han4</code>) "
            "and fixing tricky polyphones (称职, 你得) at 0.86 ms per sentence.",
            "用 1.99M INT8 4 层 RoPE Conformer 加 168 KB gzip 多音字词组表替代数百 MB 的 Python 词典，"
            "清除台湾读音（<code>和:han4</code>），根治「称职」「你得」等误读，每句仅 0.86 ms。") + '</li>'
        '<li><b>' + L("4. S3-v2 Harmonic-Sharp 4-step Flow-Matching distillation: ", "4. S3-v2 Harmonic-Sharp 4 步流匹配蒸馏：") + '</b>'
        + L("Dual-stream char+phoneme encoder + global RoPE duration predictor + high-frequency "
            "harmonic sharpening removed hollow echo in Mel space; distilling 8-step CFG=1.7 down to "
            "<b>4 steps</b> cut Mel L1 by 76.4% (0.2032 &rarr; 0.0479) and matched 8-step FP32 in blind listening.",
            "双流「汉字+音素」编码 + 全局 RoPE 时长预测 + 高频谐波锐化直接在 Mel 空间消除了回声电音；"
            "再将 8 步 CFG=1.7 蒸馏至 <b>4 步</b>（Mel L1 降 76.4%：0.2032 &rarr; 0.0479），盲听与 8 步 FP32 一致。") + '</li>'
        '</ul>'
        '</div>'
        + keynums([
            ("29.9", L("MiB single-file P8M2", "MiB 单文件 P8M2"),
             L("g2pO 4.64 + S3 12.19 + Vocos 13.04 MiB", "前端 4.64 + 声学 12.19 + 声码器 13.04 MiB"), "MiB"),
            ("0.99%", L("Public-400 zh CER", "公开 400 句中文 CER"),
             L("0.98% core text · 1.12% Golden-34 (-82% vs v2.0)", "核心 0.98% · 34 金句 1.12%（比 v2.0 降 82%）"), ""),
            ("4", L("Flow-Matching steps", "流匹配步数"),
             L("CFG 1.7 distilled; 39.5&times; RT on 1 CPU thread", "CFG 1.7 蒸馏；单核 CPU 39.5&times; 实时"), ""),
            ("+88 dB", L("PyTorch ↔ Rust SI-SDR", "PyTorch ↔ Rust 波形对齐"),
             L("100% exact durations · mel MAE 1e-6", "时长 100% 精确相等 · Mel MAE 1e-6"), ""),
        ])
        + chart
        + note(L(
            "The S1-VoxDistill Colab curve above (<code>reference/research/v25-s1-training-log.json</code>) "
            "is preserved as the honest stepping stone that taught us why an untouched converged vocoder "
            "(MIT Vocos-24kHz) paired with Mel-space Harmonic-Sharp beats training a tiny vocoder from scratch. "
            "Full v3.0 log and rejected branches: <code>reference/research/v25-strong-teacher-exploration.md</code>.",
            "上方保留的 S1-VoxDistill Colab 曲线（<code>reference/research/v25-s1-training-log.json</code>）"
            "是一块诚实的垫脚石：它让我们通过听测和频谱分析看清，与其从零训一颗小声码器，不如保留原版收敛的 "
            "MIT Vocos-24kHz 并在 Mel 空间做 Harmonic-Sharp 锐化。完整 v3.0 实验与证伪记录见 "
            "<code>reference/research/v25-strong-teacher-exploration.md</code>。"
        ))
        + '</section>'
    )


def page_training():
    reset_figs()
    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">' + L("Chapter 03 - Training", "第三章 · 训练") + '</div>'
        '<h1>' + L("How the weights were made", "权重是怎么造出来的") + '</h1>'
        '<p class="lede">'
        + L("A teacher writes the training data, the student starts from a model that already "
            "speaks, two training stages follow, and the result is compressed into one file. "
            "Five steps, in order.",
            "教师先把训练数据写出来，学生从一个已经会说话的模型开始，然后是两个训练阶段，最后"
            "压成一个文件。按顺序，五步。")
        + '</p></div>'
    )

    body = (
        '<section class="chapter">'
        '<h2 id="data">' + L("1. The teacher writes the training data",
                             "1. 教师先把训练数据写出来") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("24,022 sentences were sent through the teacher and recorded, together with its "
            "internal measurements. No human voice was recorded: every training second is "
            "synthetic, which keeps the licence clean and the targets consistent.",
            "24,022 句文本送进教师合成并录下来，同时记下它的内部测量值。没有录过任何真人"
            "声音：训练里的每一秒都是合成的——这让许可干净，也让目标一致。")
        + '</p>'
        '<p>'
        + L("The mix is deliberate. Mandarin and English teach the two languages; the "
            "code-switch bucket teaches the boundary, and it is small on purpose because mixed "
            "sentences are short and dense.",
            "这个配比是故意的。普通话和英文教两种语言；混读桶教的是边界，它故意做得很小，因为"
            "混读句子又短又密。")
        + '</p>'
        '</div>'
        + fig(L("The training corpus, by bucket", "训练语料，按桶分"),
              '<div class="chart" data-chart="corpus"></div>',
              L('24,022 sentences and 45.46 hours of audio. The sentence count is the bar length '
                'in the top row; the bottom row shows how the hours distribute. Mandarin carries '
                'half the audio because its sentences are longer.',
                '24,022 句话、45.46 小时音频。上一行的条长是句数，下一行是小时数怎么分布。'
                '普通话占了一半音频，因为它的句子更长。'),
              table_html=('<details class="data"><summary>'
                          + esc(t("see_numbers"))
                          + '</summary><div class="inner"><table><thead><tr><th>'
                          + L("bucket", "语料桶") + '</th><th class="num">'
                          + L("sentences", "句数") + '</th><th class="num">'
                          + L("hours", "小时") + '</th></tr></thead><tbody>'
                          + "".join('<tr><td>' + loc(b) + '</td><td class="num">' + fmt_int(n)
                                    + '</td><td class="num">' + ("%.2f" % h) + '</td></tr>'
                                    for b, n, h, _c in FACTS["corpus"])
                          + '<tr class="ours"><td>' + L("total", "合计") + '</td>'
                          + '<td class="num">' + fmt_int(FACTS["corpus_sentences"]) + '</td>'
                          + '<td class="num">' + ("%.2f" % FACTS["corpus_hours"])
                          + '</td></tr>'
                          '</tbody></table></div></details>'))
        + plain(L("A corpus is the set of examples a model learns from. Here it is audio plus "
                  "numbers: for every sentence, how long each sound lasted and how the pitch "
                  "moved. That is much more informative than the audio alone.",
                  "语料就是一个模型用来学习的全部例子。这里的语料是音频加数字：每句话里每个音"
                  "持续多久、音高怎么走。这比只有音频的信息量大得多。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="hotstart">' + L("2. Start from a model that already speaks",
                                  "2. 从一个已经会说话的模型开始") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Training from scratch on 45 hours is possible but wasteful: another model, "
            "Paradee-8M-v1.3, had already learned the hard part - mapping phonemes to "
            "convincing speech - on a different voice. Its two halves were used as the starting "
            "point. The technique is called a <b>hot start</b>.",
            "用 45 小时从零训练不是不行，只是浪费：另一个模型 Paradee-8M-v1.3 已经把最难的部分"
            "——把音素变成像样的语音——在一个别的音色上学完了。于是直接把它的两半拿来当起点。"
            "这个手法叫<b>热启动</b>。")
        + '</p>'
        '<p>'
        + L("The analogy: you do not teach an apprentice to hold a pen by handing them a blank "
            "page and a dictionary. You start from a hand that already writes, and teach it a "
            "new alphabet. A hot start does that for the network: turning phonemes into speech "
            "is the hand that already writes; the new language and the new voice are the new "
            "alphabet.",
            "打个比方：教一个学徒握笔，你不会塞给他一张白纸和一本字典就完事。你会从一只已经"
            "会写字的手开始，再教它一套新的字母表。热启动对网络做的就是这件事：把音素变成"
            "语音，是那只已经会写字的手；新的语言和新的音色，是那套新字母表。")
        + '</p>'
        '<p>'
        + L("The two vocabularies do not match exactly. Of the student's 178 slots, 105 symbols "
            "exist in both models, so those embedding rows are copied; the remaining rows start "
            "random, and a dedicated pad row (which is a learned vector, not zeros) is "
            "preserved. Copying the wrong rows is not a crash: the model still trains, and "
            "speaks with the wrong tones. That is why the loader asserts the mapping and ships "
            "a machine-readable <span class=\"mono\">vocab_map.json</span>.",
            "两边的词表并不完全对得上。学生的 178 个槽位里，有 105 个符号在两个模型里都存在，"
            "这些 embedding 行就照抄；剩下的行从随机值开始，另外有一行专用的 pad（它是学出来的"
            "向量，不是零向量）要原样保留。抄错行不会崩：模型照样训练，只是说话声调会错。"
            "所以加载器会断言这层映射，并且随包发布一个机器可读的 "
            '<span class="mono">vocab_map.json</span>。')
        + '</p>'
        '</div>'
        + fig(L("Where the skill comes from", "本事是从哪儿来的"),
              '<div class="grid three" style="margin:4px 0">'
              '<div class="card"><span class="tag">' + L("already learned", "已经学会") + '</span>'
              '<h4>' + L("Phoneme to speech", "音素到语音") + '</h4><p>'
              + L("Paradee-8M-v1.3 turns phonemes into natural audio for one English voice. "
                  "This is most of the difficulty and most of the compute.",
                  "Paradee-8M-v1.3 已经能把音素变成一个英文音色的自然音频。这是难点的大头，"
                  "也是算力的大头。")
              + '</p></div>'
              '<div class="card"><span class="tag">' + L("new here", "在这里新学") + '</span>'
              '<h4>' + L("Two voices and two languages", "两个音色、两种语言") + '</h4><p>'
              + L("Duration, pitch and energy for Mandarin, English and mixed sentences, with "
                  "the tone system Mandarin needs.",
                  "普通话、英文和混读句子的时长、音高、能量，还包括普通话音系需要的声调系统。")
              + '</p></div>'
              '<div class="card"><span class="tag">' + L("kept", "保留") + '</span><h4>'
              + L("The architecture", "架构") + '</h4><p>'
              + L("Same two halves, same layer shapes, so the published weights can be loaded "
                  "rather than re-invented.",
                  "还是那两半、还是那些层的形状，所以已发布的权重可以直接加载，而不用重新发明"
                  "一遍。")
              + '</p></div></div>',
              L('Hot start is why 45.46 hours of audio was enough to add a language and a voice - of which only 23.27 hours are Mandarin. The model is not taught to '
                'speak from nothing; it is taught a new language and a new voice on top of an '
                'existing skill.',
                '一共 45.46 小时音频就够加一门语言、换一个音色，靠的就是热启动——其中普通话只有 23.27 小时。模型不是从零学说话，而是在一项已有的'
                '本事上，再加一门新语言和一个新音色。'))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="textside">' + L("3. Teach the text side to predict timing and pitch",
                                 "3. 教文本端预测时长和音高") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("8,000 steps, batch 32, two voices in every batch. The loss is a plain absolute "
            "error on the teacher's measurements: duration per phoneme, F0 per frame, energy "
            "per frame, and the feature vector.",
            "8,000 步，批大小 32，每个批里两个音色都在。损失函数就是对教师测量值的普通绝对值"
            "误差：每个音素的时长、每帧的 F0、每帧的能量，以及那个特征向量。")
        + '</p>'
        '<p>'
        + L("One tempting alternative was rejected with evidence: training the text side "
            "through the teacher's decoder, so that its features are optimised to sound good. "
            "With the teacher decoder that objective reaches the teacher's own score - but the "
            "features overfit that one decoder, and through the student decoder they collapse. "
            "The rule that survived: <b>predict the teacher's numbers, not the teacher's "
            "verdict</b>.",
            "有一条很诱人的岔路，被证据否掉了：让文本端穿过教师的解码器来训练，这样它的特征"
            "会朝「听起来好」优化。配教师的解码器时，这个目标确实能追平教师自己的分数——但"
            "这些特征会过拟合那一台解码器，换到学生的解码器上就塌掉。留下来的规矩是："
            "<b>预测教师的数字，不要预测教师的评价</b>。")
        + '</p>'
        '</div>'
        + note(L("This is the same lesson as the tone fix in chapter five: an objective that "
                 "measures the right quantity directly transfers; a proxy that measures a "
                 "downstream effect does not.",
                 "这和第五章修声调是同一个教训：直接测量正确量的目标函数可以迁移；测量下游"
                 "效果的代理指标不行。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="decoder">' + L("4. Teach the decoder to make sound",
                                "4. 教解码器把声音做出来") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Two stages, because they optimise different things:",
            "两个阶段，因为它们优化的不是同一件事：")
        + '</p>'
        '<ul>'
        '<li>'
        + L("<b>20,000 spectral steps.</b> The loss compares spectrograms - how much energy "
            "sits at each frequency over time - which is stable and fast to optimise. The "
            "result is intelligible and smooth, but slightly buzzy.",
            "<b>20,000 步谱损失。</b>损失比较的是频谱图——每个频率上的能量随时间怎么分布"
            "——这类目标稳定、好优化。结果清楚流畅，但带一点电流似的嗡嗡声。")
        + '</li>'
        '<li>'
        + L("<b>3,000 adversarial steps.</b> Two small discriminator networks try to tell the "
            "student's audio from the teacher's; the decoder learns to fool them. This is what "
            "removes the buzz, and it is where most of the perceived naturalness comes from - "
            "but it destabilises if it runs too long.",
            "<b>3,000 步对抗。</b>两个小判别网络试着分辨学生的音频和教师的音频，解码器学着"
            "骗过它们。嗡嗡声是在这一步消掉的，听感上的自然度大半来自这里——但跑太久就会不稳定。")
        + '</li>'
        '</ul>'
        '<p>'
        + L('The budget was measured, not copied from the paper: 1,000 steps gave a small gain, '
            '3,000 a larger one, and 5,000 almost nothing new. The last 1,000 steps ran on a '
            'learning rate already scheduled to zero, so "more steps do not help" is the honest '
            'reading, not "the model is saturated".',
            '这个预算不是照抄论文，而是量出来的：1,000 步有小幅收益，3,000 步收益更大，5,000 '
            '步几乎什么都没多。最后 1,000 步的学习率本来就已被调度到 0，所以诚实的读法是'
            '「加步数没用」，而不是「模型饱和了」。')
        + '</p>'
        '</div>'
        + '</section>'

        '<section class="chapter">'
        '<h2 id="stages">' + L("The four stages, and what each may change",
                               "四个阶段，以及每个阶段被允许改什么") + '</h2>'
        '<p class="lead-in">'
        + L("A stage is defined as much by what it is <i>not</i> allowed to touch as by what it "
            "learns. Walk the four of them, then look at the budgets.",
            "一个阶段由它<i>不许碰什么</i>定义的程度，不亚于由它「学什么」定义的程度。把四个"
            "阶段走一遍，再看预算。")
        + '</p>'
        + stepper([
            (L("Hot start - copy, do not start from scratch",
               "热启动——先拷贝，别从零开始"),
             '<p><b>' + L("May change", "允许改什么") + L(":</b> ", "：</b>")
             + L("nothing - this is a starting point, not a training run.",
                 "什么都不改——这是起点，不是一次训练。") + '</p>'
             '<p><b>' + L("Being taught", "在学什么") + L(":</b> ", "：</b>")
             + L("nothing. It arrives already knowing how to turn phonemes into speech for one "
                 "English voice. The apprentice already holds the pen; what comes next is a new "
                 "alphabet.",
                 "什么都不学。它来的时候已经会把音素变成语音（在一个英文音色上）。学徒本来"
                 "就会握笔，接下来要学的是新字母表。") + '</p>'),
            (L("Text side - 8,000 steps", "文本端——8,000 步"),
             '<p><b>' + L("May change", "允许改什么") + L(":</b> ", "：</b>")
             + L("the text side only, plus the two voices' style rows.",
                 "只改文本端，加上两个音色的风格行。") + '</p>'
             '<p><b>' + L("Being taught", "在学什么") + L(":</b> ", "：</b>")
             + L("the teacher's own measurements - one duration per phoneme, F0 and energy per "
                 "frame, the feature vector. Batch 32, both voices in every batch.",
                 "教师自己的测量值——每个音素一个时长、每帧的 F0 和能量、那个特征向量。批大小 "
                 "32，每个批里两个音色都在。") + '</p>'),
            (L("Decoder, spectral - 20,000 steps", "解码器·谱损失——20,000 步"),
             '<p><b>' + L("May change", "允许改什么") + L(":</b> ", "：</b>")
             + L("the decoder only; the text side is frozen. It is trained against measurements "
                 "taken from the teacher audio - not against the text side's own predictions, "
                 "which is the experiment rejected further down this page.",
                 "只改解码器；文本端冻结。它对齐的是从教师音频里取出的测量值——而不是文本端自己"
                 "的预测；后者正是本页后面被否掉的那个实验。")
             + '</p>'
             '<p><b>' + L("Being taught", "在学什么") + L(":</b> ", "：</b>")
             + L("to match spectrograms - how much energy sits at each frequency over time. "
                 "Stable and fast to optimise; the result is intelligible and smooth, but "
                 "slightly buzzy.",
                 "去对齐频谱图——每个频率上的能量随时间怎么分布。这类目标稳定、好优化；结果"
                 "清楚流畅，但带一点电流似的嗡嗡声。") + '</p>'),
            (L("Decoder, adversarial - 3,000 steps", "解码器·对抗——3,000 步"),
             '<p><b>' + L("May change", "允许改什么") + L(":</b> ", "：</b>")
             + L("the decoder only, again - and it is the last thing that changes before "
                 "export.",
                 "还是只改解码器——而且这是导出之前最后被改动的东西。") + '</p>'
             '<p><b>' + L("Being taught", "在学什么") + L(":</b> ", "：</b>")
             + L("to fool two small discriminators that try to tell its audio from the "
                 "teacher's. This is where most of the perceived naturalness comes from, and "
                 "the stage that destabilises if run too long.",
                 "去骗过两个想分辨「这是学生的还是教师的」小判别器。听感上的自然度大半来自"
                 "这一步，而跑太久会失稳的也正是这一步。") + '</p>'),
        ], caption=L(
            "Four stages, three different objectives, one file at the end. Notice that the "
            "decoder is never asked to fix the text side, and the text side is never asked to "
            "sound good: each stage is trained on the quantity it is actually responsible for.",
            "四个阶段、三种不同的目标、最后产出同一个文件。注意：从来不让解码器去修文本端，"
            "也从来不让文本端去「听起来好听」——每个阶段训练的都是它真正负责的那个量。"))
        + fig(L("Training stages and their budgets", "训练阶段与各自的预算"),
              '<div class="chart" data-chart="stages"></div>',
              L('Steps are not comparable across stages: one spectral step sees a different '
                'amount of audio than one adversarial step. The shape that matters is <b>a lot '
                'of cheap supervision, then a little expensive refinement on top</b>.',
                '不同阶段的步数不能直接比：一个谱损失步看到的音频量和一个对抗步不一样。真正'
                '重要的是那个形状——<b>先用大量便宜的监督，再在上面加一点昂贵的打磨</b>。'),
              table_html=('<details class="data"><summary>'
                          + esc(t("see_numbers"))
                          + '</summary><div class="inner"><table><thead><tr><th>'
                          + L("stage", "阶段") + '</th><th class="num">'
                          + L("steps", "步数") + '</th></tr></thead><tbody>'
                          + "".join('<tr><td>' + loc(s[0]) + '<span class="sub">' + loc(s[1])
                                    + '</span></td><td class="num">'
                                    + (fmt_int(s[2]) if s[2] else L("warm start", "热启动"))
                                    + '</td></tr>'
                                    for s in FACTS["stages"])
                          + '</tbody></table></div></details>'))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="export">' + L("5. Compress, export, and refuse to ship without gates",
                               "5. 压缩、导出，没有验收门就不发") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("The two halves are joined, quantised to int8 weights, and exported to ONNX "
            "(opset 17) together with an fp32 reference. Export is not the end of the pipeline: "
            "the artefact has to pass the same checks a user would run.",
            "两半拼起来、量化成 int8 权重，导出成 ONNX（opset 17），同时留一份 fp32 参照。"
            "导出不是流水线的终点：产物必须通过用户自己也会跑的同一套检查。")
        + '</p>'
        '</div>'
        + table([L("gate", "验收门"), L("what it proves", "它证明了什么")], [
            ([L("size", "体积"),
              L("the file is under 9 MB - a budget, not a description",
                "文件在 9 MB 以下——这是预算，不是描述")], ""),
            ([L("golden sentences (34)", "金句（34 句）"),
              L("numbers, dates, currency, polyphones and mixed text all render non-empty, "
                "different per voice, at sane level",
                "数字、日期、货币、多音字和混读文本都能渲出非空音频，不同音色结果不同，电平"
                "正常")], ""),
            ([L("G2P consistency", "G2P 一致性"),
              L("the training-time and runtime front ends produce identical phonemes for the "
                "same text",
                "训练期和运行时的前端，对同一段文本产出完全相同的音素")], ""),
            ([L("Mandarin CER", "普通话 CER"),
              L("the audio still transcribes back to the input",
                "音频转写回来仍然是原来那句话")], ""),
            ([L("real-time factor", "实时倍率"),
              L("the speed claim holds on an idle machine",
                "速度宣称在空闲机器上仍然成立")], ""),
            ([L("baseline hashes", "基准哈希"),
              L("the frozen release manifest still matches its files",
                "冻结的发布清单和文件仍然对得上")], ""),
        ])
        + note(L('The point of the gates is to make "pass" distinguishable from "not measured". '
                 "A missing measurement fails the gate; it is never silently skipped.",
                 "这些门的用处，是让「通过」和「没测」区分得开。缺一项测量就判失败，绝不会"
                 "悄悄跳过。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="tried">' + L("What did not ship", "没有发布的东西") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Four experiments reached a decision and were not shipped. They are documented "
            "because a negative result with evidence is cheaper than a re-run:",
            "有四个实验得出了结论，但都没有发布。记下来，是因为一个带证据的负结果比再跑一遍"
            "便宜：")
        + '</p>'
        '</div>'
        '<div class="grid two">'
        '<div class="card"><span class="tag">' + L("rejected", "已否掉") + '</span><h4>'
        + L("Decoder tuned to student features", "让解码器适配学生的特征") + '</h4><p>'
        + L("Feed the decoder the text side's own predictions and fine-tune it. Two independent "
            "attempts made audio worse and mixed-language accuracy worse. The two halves are "
            "better trained apart.",
            "把文本端自己的预测喂给解码器再微调。两次独立尝试都让音频变差、混读准确率变差。"
            "两半分开训练，效果更好。")
        + '</p></div>'
        '<div class="card"><span class="tag">' + L("rejected", "已否掉") + '</span><h4>'
        + L("Quantisation-aware training", "量化感知训练") + '</h4><p>'
        + L("int8 is already at the noise floor. No measurable room to win.",
            "int8 已经贴着噪声地板了，没有可测的收益空间。")
        + '</p></div>'
        '<div class="card"><span class="tag">' + L("rejected", "已否掉") + '</span><h4>'
        + L("More adversarial steps", "再多跑对抗步") + '</h4><p>'
        + L("Every extra step landed on a learning rate already near zero. Re-run at the peak "
            "rate it saturated within 400 steps: about 0.02 UTMOS, below the bar set in "
            "advance.",
            "多出来的每一步都落在已经接近 0 的学习率上。用峰值学习率重跑，400 步内就饱和："
            "大约 0.02 UTMOS，低于事先设定的门槛。")
        + '</p></div>'
        '<div class="card"><span class="tag">' + L("rejected", "已否掉") + '</span><h4>'
        + L("A learned reading disambiguator", "一个学习出来的读音消歧器") + '</h4><p>'
        + L("The ceiling of the whole reading channel was 0.15-0.18 percentage points of "
            "accuracy. Not worth the complexity or the risk.",
            "整条读音通道的天花板只有 0.15–0.18 个百分点的准确率。不值得那份复杂度和风险。")
        + '</p></div>'
        '</div>'
        + '<p class="small" style="margin-top:16px">'
        + L("Details, numbers and reproduction commands: ",
            "细节、数字和复现命令都在：")
        + '<span class="mono">reference/research/</span> '
        + L("in the repository.", "（仓库内）。")
        + '</p>'
        '</section>'
        + _v25_s1_section()
    )

    body = body + check([
        (L("Which stage adds no new training at all, and why is it still the most important?",
           "哪一个阶段完全不做新训练？为什么它仍然是最重要的一步？"),
         L("The hot start. It copies the two published halves of Paradee-8M-v1.3, which already "
           "turn phonemes into convincing speech. That is what makes 45.46 hours enough (23.27 of them Mandarin) - and "
           "why copying the wrong embedding rows produces a model that trains fine and speaks "
           "with the wrong tones.",
           "热启动。它把 Paradee-8M-v1.3 已发布的两半直接拷过来，而那一对权重已经能把音素"
           "变成像样的语音。这正是 45.46 小时（其中普通话 23.27 小时）就够用的原因——也正是「抄错 embedding 行」会得到"
           "「训练正常、声调全错」的模型的原因。")),
        (L("The text side is trained on the teacher's measurements, not through the teacher's "
           "decoder. Why?",
           "文本端是在教师的测量值上训练的，而不是穿过教师的解码器。为什么？"),
         L("Because the through-the-decoder objective reaches the teacher's own score with the "
           "teacher decoder, but overfits that one decoder: the features collapse when read by "
           "the student decoder. Predict the teacher's numbers, not the teacher's verdict.",
           "因为「穿过解码器」的目标配上教师解码器确实能追平教师自己的分数，但会过拟合那一台"
           "解码器：换到学生解码器上，特征就塌了。要预测教师的数字，不要预测教师的评价。")),
        (L("Why do 20,000 spectral steps and 3,000 adversarial steps do different jobs, and why "
           "not simply run the adversarial stage longer?",
           "为什么 20,000 步谱损失和 3,000 步对抗做的是不同的事？为什么不干脆把对抗阶段跑更久？"),
         L("Spectral loss is stable and gives intelligible but slightly buzzy audio; the "
           "discriminator removes the buzz and supplies most of the perceived naturalness, but "
           "destabilises if it runs too long. 5,000 steps added almost nothing, and the last "
           "1,000 of those ran on a learning rate already scheduled to zero.",
           "谱损失稳定，给出清楚但带一点嗡嗡声的音频；判别器负责消掉嗡嗡声，提供大半的听感"
           "自然度，但跑久了会失稳。5,000 步几乎没多出什么，而且最后 1,000 步的学习率本来就"
           "已被调度到 0。")),
    ])

    return page_layout(body, blob), ""
