#!/usr/bin/env python3
"""Chapters 0-3 of docs/presentations: Overview, Background, Model, Training.

First-principles visual guide to ShuoTTS v3.2.0:
- Plain, concrete human prose (short paragraphs, everyday examples before jargon)
- Varied editorial layouts (splits, side-by-side comparisons, pull quotes, lab cards)
- Interactive 3Blue1Brown labs (polyphone attention, AR-vs-Flow race, tone pitch,
  single-file byte explorer, continuous Flow-Matching vector field & harmonic slice)
"""
from site_lib import (FACTS, table, keynums, fig, reset_figs, plain, note, warn,
                      esc, fmt_int, page_layout, L, loc, stepper, check, t,
                      bit_tiles, pub_img, brand_img, brand_picture, flow_dots, up,
                      load_s1_log, pull, compare_duo, lab_card)

HERO_SENT = "你得做个称职的母亲，帮我 check 一下 latency！"
MIXED = "这个 PR 我下午再 review 一下，CI 通过就 merge。"

_STROKE = 'stroke="currentColor" stroke-opacity="0.45" stroke-width="1.4" fill="none"'
_RECT = ('fill="currentColor" fill-opacity="0.045" stroke="currentColor" '
         'stroke-opacity="0.22"')


def _right(x1, x2, y):
    return '<path d="M%g %g H%g m-6 -4 l6 4 l-6 4" %s/>' % (x1, y, x2, _STROKE)


def _box(x, y, w, h, title, subs=(), hi=False, size=12.5):
    style = ('style="fill:var(--accent-soft);stroke:var(--accent)" stroke-opacity="0.65"'
             if hi else _RECT)
    out = ['<rect x="%g" y="%g" width="%g" height="%g" rx="8" %s/>'
           % (x, y, w, h, style),
           '<text x="%g" y="%g" font-size="%s" font-weight="600" fill="currentColor">%s</text>'
           % (x + 12, y + 22, size, title)]
    for i, sub in enumerate(subs):
        out.append('<text x="%g" y="%g" font-size="11" fill="currentColor" '
                   'fill-opacity="0.65">%s</text>' % (x + 12, y + 40 + i * 15, sub))
    return "".join(out)


def _svg_step_tn():
    return "".join([
        '<div class="chart"><svg viewBox="0 0 640 124" width="100%" role="img" aria-label="',
        esc(L("Raw bilingual sentence expanded and split into Chinese and English spans",
              "中英混读原句经规范化并按语种切段")),
        '">',
        _box(4, 12, 210, 92, L("Raw Input", "原始输入"),
             ("你得做个称职的母亲，", "帮我 check 一下 latency！",
              L("(+ ¥1,280 / dates / ranges)", "（或 ¥1,280 / 日期 / 区间）"))),
        _right(216, 244, 58),
        _box(248, 12, 168, 92, L("Pure-Rust FST Rules", "纯 Rust FST 文本整理"),
             (L("numbers/symbols → spoken", "数字/路径/加号 → 口语"),
              L("split ZH / EN + acronyms", "切分中英 + 缩略词隔离"),
              L("0 Python · 0 OOV", "零 Python · 零漏词")), hi=True),
        _right(418, 446, 58),
        _box(450, 12, 186, 42, L("Chinese Span", "中文片段"),
             ("你得做个称职的母亲…",)),
        _box(450, 62, 186, 42, L("English Span", "英文片段"),
             ("check · latency",)),
        '</svg></div>',
    ])


def _svg_step_g2po():
    return "".join([
        '<div class="chart"><svg viewBox="0 0 640 130" width="100%" role="img" aria-label="',
        esc(L("Embedded neural g2pO disambiguates Mandarin polyphones from sentence context",
              "内嵌神经注音模型 g2pO 根据整句上下文判定多音字")),
        '">',
        _box(4, 12, 194, 100, L("Ambiguous Characters", "容易读错的多音字"),
             ("「你得」→ dé / děi / de ?", "「称职」→ chēng / chèn ?", "「和」→ hé / hàn ?")),
        _right(200, 228, 62),
        _box(232, 12, 200, 100, L("NeuralG2P v3.2", "去捷径前端 NeuralG2P v3.2"),
             (L("1.99M clause-scoped Conformer", "1.99M 分句独立 Conformer"),
              L("polyphones + erhua (0 lists)", "多音字+儿化联合（零黑名单）"),
              L("unseen Erhua 97.3% · <1 ms", "未见儿化 97.3% · < 1 ms"),
              L("0 jieba · 0 pypinyin", "不再依赖外挂词典")), hi=True),
        _right(434, 462, 62),
        _box(466, 12, 170, 100, L("Exact Sounds", "准确双语音素"),
             ("你得 → děi ✓", "称职 → chèn ✓", "check → tʃɛk ✓", "latency → lˈeɪtənsi ✓")),
        '</svg></div>',
    ])


def _svg_step_flow():
    return "".join([
        '<div class="chart"><svg viewBox="0 0 640 130" width="100%" role="img" aria-label="',
        esc(L("Duration predictor locks timing and 2-step Flow Matching paints the spectrogram",
              "时长预测先锁定节奏，2 步流匹配并行画出声谱图")),
        '">',
        _box(4, 12, 176, 100, L("Text + Sounds", "汉字 + 音素双输入"),
             (L("Hanzi meaning cues", "汉字提供语意线索"),
              L("+ exact phonemes", "+ 音素保证读准"),
              L("→ lock exact frame count", "→ 先定死每个字占几帧"))),
        _right(182, 208, 62),
        _box(212, 12, 224, 100, L("2-Step Tapered Flow DiT", "2 步频带渐变流匹配模型"),
             (L("12.48M INT8 (12.19 MiB)", "12.48M INT8（12.19 MiB）"),
              L("just 2 straight parallel sweeps", "仅 2 次直线并行去噪"),
              L("CFG tapered >3 kHz (0 buzz)", "3 kHz+ 柔和收敛（无电音）"),
              L("0 loops · 62.1× on 1 core", "零复读 · 单核 62.1× 实时")), hi=True),
        _right(438, 464, 62),
        _box(468, 12, 168, 100, L("100-Band Spectrogram", "100 维声谱图"),
             (L("93.75 frames / sec", "每秒 93.75 帧"),
              L("aligned Log-STFT clarity", "对齐 Log-STFT 洁净谐波"),
              L("deterministic seed", "同输入结果完全一致"))),
        '</svg></div>',
    ])


def _svg_step_vocos():
    wave = ("486,68 494,48 502,86 510,54 518,78 526,46 534,88 542,56 550,76 "
            "558,52 566,84 574,58 582,74 590,50 598,86 606,58 614,76 622,62")
    return "".join([
        '<div class="chart"><svg viewBox="0 0 640 130" width="100%" role="img" aria-label="',
        esc(L("Vocos-24kHz converts the spectrogram into 24 kHz audio via inverse FFT",
              "Vocos-24kHz 通过逆傅里叶变换把声谱图还原为 24 kHz 波形")),
        '">',
        _box(4, 14, 164, 96, L("Spectrogram", "声音频谱"),
             (L("100 frequency bands", "100 条频率带"),
              L("10.7 ms per frame", "每帧 10.7 毫秒"))),
        _right(170, 198, 62),
        _box(202, 14, 240, 96, L("MIT Vocos-24kHz", "MIT Vocos-24kHz 声码器"),
             (L("13.53M INT8 (13.04 MiB)", "13.53M INT8（13.04 MiB）"),
              L("magnitude + phase → iSTFT", "预测强弱与相位 → 逆傅里叶变换"),
              L("152× RT on 1 CPU core", "单核速度 152× 实时")), hi=True),
        _right(444, 472, 62),
        '<rect x="476" y="14" width="160" height="96" rx="8" ' + _RECT + '/>',
        '<polyline points="' + wave + '" fill="none" style="stroke:var(--accent)" '
        'stroke-width="2.0" stroke-linejoin="round"/>',
        '<text x="556" y="100" text-anchor="middle" font-size="10.5" fill="currentColor" '
        'fill-opacity="0.65">' + L("24,000 samples/sec", "24,000 采样点/秒") + '</text>',
        '</svg></div>',
    ])


def _svg_s1_curve(s1):
    """Offline inline SVG showing S1-VoxDistill 30k convergence vs S1-MelPatch 8k baseline."""
    W, H = 680, 256
    px0, px1, py0, py1 = 56, 650, 22, 210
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
                        "S1-VoxDistill 30k 步与 S1-MelPatch 8k 步验证集 Mel L1 曲线"))
        ),
        "".join(grid),
        '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="currentColor" stroke-opacity="0.35" stroke-width="1.2"/>' % (px0, py1, px1, py1),
        '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="currentColor" stroke-opacity="0.35" stroke-width="1.2"/>' % (px0, py0, px0, py1),
    ]
    if tr_pts:
        parts.append('<polyline fill="none" stroke="#0b6e61" stroke-opacity="0.28" stroke-width="1.4" points="%s"/>' % poly(tr_pts))
    if ev_mel:
        parts.append('<polyline fill="none" stroke="#64748b" stroke-width="2.0" stroke-dasharray="5,4" points="%s"/>' % poly(ev_mel))
        for x, y in ev_mel:
            parts.append('<circle cx="%.1f" cy="%.1f" r="3.6" fill="#64748b"/>' % (sx(x), sy(y)))
        lx, ly = ev_mel[-1]
        parts.append('<text x="%.1f" y="%.1f" font-size="10.5" font-weight="600" fill="#64748b">S1-MelPatch (8k: %.4f)</text>'
                     % (sx(lx) + 7, sy(ly) + 3.5, ly))
    if ev_vox:
        parts.append('<polyline fill="none" stroke="#0b6e61" stroke-width="2.6" points="%s"/>' % poly(ev_vox))
        for x, y in ev_vox:
            parts.append('<circle cx="%.1f" cy="%.1f" r="4.0" fill="#0b6e61" stroke="#ffffff" stroke-width="1.2"/>' % (sx(x), sy(y)))
        lx, ly = ev_vox[-1]
        parts.append('<text x="%.1f" y="%.1f" text-anchor="end" font-size="11" font-weight="700" fill="#0b6e61">'
                     'S1-VoxDistill EMA (30k: %.4f)</text>' % (sx(lx) - 6, sy(ly) - 10, ly))
    parts.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-size="11" fill="currentColor" fill-opacity="0.72">%s</text>'
                 % ((px0 + px1) / 2.0, H - 6, esc(L("Training steps (Colab T4) — this plateau proved why MIT Vocos-24kHz was the right call",
                                                    "训练步数（Colab T4）——这段平台期促使我们果断改用原版 MIT Vocos-24kHz"))))
    parts.append('<text x="14" y="%.1f" text-anchor="middle" font-size="11" fill="currentColor" fill-opacity="0.72" '
                 'transform="rotate(-90 14 %.1f)">Mel L1 ↓</text>' % ((py0 + py1) / 2.0, (py0 + py1) / 2.0))
    parts.append('</svg>')
    return "".join(parts)


# ===========================================================================
# CHAPTER 0 — OVERVIEW (index.html)
# ===========================================================================
def page_index():
    reset_figs()
    hero = (
        '<div class="hero"><div class="hero-in">'
        '<div class="eyebrow">'
        + flow_dots() + ' '
        + L("ShuoTTS · 说 v3.2.0 · Single-File 2-Step Pure-Rust Bilingual TTS · Apache-2.0 / 0 GPL",
            "ShuoTTS · 说 v3.2.0 · 单文件 2 步纯 Rust 中英双语语音合成 · Apache-2.0 / 零 GPL")
        + '</div>'
        '<div class="hero-plate">'
        + brand_picture("hero-light.jpg", "hero-dark.jpg",
                        L("ShuoTTS · 说 — 29.9 MiB 1:1 Single-File Module vs 1000x Mainframe Server",
                          "ShuoTTS · 说 — 29.9 MiB 单文件模块（1:1）对比千倍体积机房主机"))
        + '<div class="hero-plate-bar">'
        '<span>' + esc(L("SPEC 01 · 29.9 MiB MODULE (1:1) VS 1000x MAINFRAME SERVER",
                         "图版 01 · 29.9 MiB 单文件模块（1:1）对比千倍机房主机")) + '</span>'
        '<span>' + flow_dots() + ' &nbsp; ' + esc(L("2-STEP FLOW MATCHING · 62.1× 1T CPU",
                                                    "2 步流匹配 · 单核 62.1× 实时")) + '</span>'
        '</div></div>'
        '<h1 class="display">'
        + L("Natural bilingual speech in <em>one 29.9 MiB file</em> — now at <em>62.1&times;</em>.",
            "把自然清晰的中英双语语音，装进<em>一个 29.9 MiB 文件</em>——单核快至 <em>62.1&times;</em>。")
        + '</h1>'
        '<p class="lede">'
        + L("Mandarin, English, and sentences that mix them — <strong>offline, zero Python, zero ONNX Runtime, "
            "zero external dictionaries</strong>. This visual guide walks from everyday intuition to live interactive "
            "labs, showing how 28M parameters in just <b>2 Flow-Matching steps</b> beat 0.6B–1.9B speech LMs on "
            "Mandarin accuracy (<b>0.88% Fair v2 CER</b>; micro 0.79%) at <b>62.1&times;</b> on one CPU core and "
            "<b>8.73&times;</b> right inside a browser.",
            "普通话、英文和句内中英混读，全部放进一个文件里离线运行——<strong>不要 Python、不要 ONNX Runtime、也不要外挂词典</strong>。"
            "这份七章图解导览从直觉和例子出发，带你一步步看懂：为什么仅 28M 参数、<b>2 步流匹配</b>就能在公平标尺下"
            "以 <b>0.88% 普通话 CER</b>（微平均 0.79%）超过 0.6B–1.9B 语音大模型，同时在单核 CPU 跑到 <b>62.1&times;</b>、在浏览器跑到 <b>8.73&times;</b> 实时。")
        + '</p>'
        + keynums([
            ("62.1&times;", L("Speed on 1 CPU core", "单核 CPU 速度"),
             L("+45% vs v3.1 · 8.73× WASM · 34–188× faster than T4", "比 v3.1 快 45% · 浏览器 8.73× · 快过 T4 GPU 34–188×"), ""),
            ("0.88%", L("Fair v2 Mandarin CER", "Fair v2 普通话 CER"),
             L("0.93% core · 1.90% CS · 92.1% EN recall (14-sys Fair v2)", "核心 0.93% · 混读 1.90% · 英文召回 92.1%（14 系统公平尺）"), ""),
            ("29.9", L("MiB single-file model", "MiB 单文件全包"),
             L("31.6 MiB full stack (94.7% model, 0 dicts, 0 GPL)", "全栈 31.6 MiB（94.7% 纯模型，零词典，零 GPL）"), "MiB"),
            ("127", L("MB batch peak RAM", "MB 批量峰值内存"),
             L("−13% vs v3.1 · 72.3 MB 1-utt · 11.9 ms cold load", "比 v3.1 降 13% · 单句 72.3 MB · 11.9 ms 冷启"), "MB"),
        ])
        + '</div></div>'
    )

    steps = [
        (L("Step 0 · Clean up numbers, symbols, and language boundaries", "第 0 步 · 先理清数字、技术符号与中英边界"),
         '<p>'
         + L("No neural network can guess whether <span class=\"mono\">¥1,280</span> means 'one two eight zero' "
             "or 'one thousand two hundred eighty yuan', or whether <span class=\"mono\">shuotts_wasm.wasm + shuotts_v3.2</span> "
             "needs spoken 'dot' and 'plus'. A pure-Rust finite-state transducer rewrites currency, dates, filenames, "
             "and acronyms cleanly, then marks exact Chinese/English spans.",
             "看到 <span class=\"mono\">¥1,280</span> 或 <span class=\"mono\">shuotts_wasm.wasm + shuotts_v3.2</span>，"
             "得先知道按自然口语怎么念。纯 Rust 有限状态转换器（FST）先泛化地把金额、日期、文件名点号、加号与缩略词整理清楚，"
             "再划清中英文边界，确保零漏词。")
         + '</p>' + _svg_step_tn()),
        (L("Step 1 · Pick the right reading for polyphones &amp; erhua", "第 1 步 · 按分句看懂上下文，定准多音字与儿化"),
         '<p>'
         + L("In Chinese, the same character changes pronunciation with meaning: <b>你得</b> is <i>děi</i>, "
             "<b>跑得快</b> is <i>de</i>, and <b>零上传</b> is <i>chuán</i> (not <i>zhuàn</i>). Instead of external "
             "dictionaries or character blacklists, ShuoTTS embeds a <b>1.99M clause-scoped neural reader "
             "(<code>NeuralG2P v3.2</code>)</b> that resolves polyphones and erhua (<b>97.3%</b> unseen erhua) in <b>&lt;1 ms</b>.",
             "「<b>你得</b>」读 <i>děi</i>，「<b>跑得快</b>」读 <i>de</i>，「<b>零上传</b>」读 <i>chuán</i> 而非 <i>zhuàn</i>；"
             "「<b>花儿</b>」卷舌儿化，「<b>女儿</b>」不儿化。ShuoTTS 把一颗 <b>1.99M 分句独立纯神经前端（<code>NeuralG2P v3.2</code>）</b>"
             "装进文件里，零硬编码黑名单，不到 1 毫秒就能同时定准多音字与儿化（未见儿化 <b>97.3%</b>）。")
         + '</p>' + _svg_step_g2po()),
        (L("Step 2 · Lock rhythm first, then paint the spectrogram in just 2 steps", "第 2 步 · 先定节奏，再仅用 2 步并行画声谱"),
         '<p>'
         + L("Before making any sound, a global duration predictor locks exactly how many frames every syllable "
             "occupies. Then our <b>12.48M frequency-tapered Flow-Matching DiT</b> refines the entire spectrogram "
             "in parallel across just <b>2 straight passes</b> (tapering CFG above 3 kHz to eliminate high-frequency "
             "buzz) — so it never stutters and runs 45% faster than 4-step v3.1.",
             "发声前，时长预测器先通览全句，定死每个音节占几帧——结构上杜绝自回归卡顿复读。"
             "接着 <b>12.48M 频带渐变流匹配模型</b>仅用 <b>2 次直线并行前向</b>画出洁净的 100 维声谱图（3 kHz 以上柔和收敛，消除高频电音），"
             "速度较 4 步 v3.1 暴涨 45%。")
         + '</p>' + _svg_step_flow()),
        (L("Step 3 · Turn the spectrogram into 24 kHz audio", "第 3 步 · 用逆傅里叶变换还原 24 kHz 波形"),
         '<p>'
         + L("Finally, untouched <b>Vocos-24kHz</b> (MIT license, 13.53M INT8) predicts frequency magnitude and phase "
             "and hands off to pure-Rust inverse FFT — outputting crisp 24,000 samples/sec at "
             "<b>62.1&times;</b> on one CPU core or <b>8.73&times;</b> in WebAssembly SIMD128.",
             "最后，永久锁定的原版 MIT <b>Vocos-24kHz</b>（13.53M INT8）预测每个频率的强弱与相位，交给纯 Rust 逆傅里叶变换还原成每秒 "
             "24,000 点的干净波形——单核 CPU 跑 <b>62.1&times;</b>，浏览器 WASM 跑 <b>8.73&times;</b> 实时。")
         + '</p>' + _svg_step_vocos()),
    ]

    body = (
        '<section class="chapter">'
        '<h2 id="what">' + L("Why we built a third option", "为什么我们需要第三条路") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("If you want offline Chinese + English speech today, most open-source tools offer two awkward extremes:",
            "想在本地离线跑中英双语语音合成，市面上常见开源方案往往卡在两个极端：")
        + '</p>'
        '</div>'
        + compare_duo(
            L("Extreme A · 'Tiny' Python TTS", "极端一 · 表面轻量的 Python 方案"),
            L("Small checkpoint, huge hidden stack", "权重看着只有几兆，依赖却占几百兆到几 GB"),
            '<p>' + L("A 10 MB model often drags in <b>300 MiB – 3.8 GiB</b> of Python, PyTorch, BERT, "
                      "<code>jieba</code>, <code>spaCy</code>, and GPL <code>espeak-ng</code>.",
                      "哪怕权重只有 10 MB，一装环境就拖进来 <b>300 MiB – 3.8 GiB</b> 的 Python、PyTorch、BERT、"
                      "<code>jieba</code>、<code>spaCy</code> 和 GPL 协议的 <code>espeak-ng</code>。") + '</p>'
            + '<p>' + L("Even our own v1.2.1 needed 374.7 MiB on disk and 1,570 MB RAM.",
                        "连我们自己的旧版 v1.2.1，也要占 374.7 MiB 磁盘和 1,570 MB 内存。") + '</p>',
            L("Extreme B · 1B–2B Speech LMs", "极端二 · 十亿级自回归语音大模型"),
            L("Expressive, but heavy and occasionally unstable", "表现力强，但吃显卡、冷启慢、偶发复读"),
            '<p>' + L("Models like Qwen3-TTS or VoxCPM1.5 need <b>3–6.5 GiB</b> disk, <b>8–14 GB RAM+VRAM</b>, "
                      "and <b>15–23 seconds</b> just to load.",
                      "Qwen3-TTS、VoxCPM1.5 等需要 <b>3–6.5 GiB</b> 磁盘、<b>8–14 GB 内存+显存</b>，光加载就要 <b>15–23 秒</b>。") + '</p>'
            + '<p>' + L("Token-by-token decoding caps T4 GPU speed at 0.33–0.90&times; and can still stutter on numbers.",
                        "逐 token 生成在 T4 显卡上也只有 0.33–0.90×，遇到复杂金额还可能复读幻觉。") + '</p>',
        )
        + pull(
            L("ShuoTTS v3.2.0 takes a clean middle path: distill a 1.9B teacher's clarity into three focused "
              "INT8 modules — now running in just 2 Flow-Matching steps inside one 29.9 MiB pure-Rust file.",
              "ShuoTTS v3.2.0 走了第三条路：把 1.9B 强教师的清晰听感蒸馏进三个小巧的 INT8 模块，如今仅需 2 步流匹配，全部装进一个 29.9 MiB 纯 Rust 文件。"),
            L("62.1× 1T CPU · 8.73× browser WASM · 11.9 ms cold load · 127 MB batch RAM · blind A/B 3–2–19 vs 4-step v3.1.",
              "单核 62.1× · 浏览器 8.73× · 11.9 ms 冷启 · 批量 127 MB 内存 · 与 4 步 v3.1 盲听 3–2–19 无损提速。")
        )
        + fig(L("Five milestones in one glance: v1.2.1 → v2.0.0 → ShuoTTS v3.0.0 → v3.1.0 → v3.2.0",
                "五代里程碑一眼看清：v1.2.1 → v2.0.0 → ShuoTTS v3.0.0 → v3.1.0 → v3.2.0"),
              pub_img("fig_v3_overview.png",
                      L("ShuoTTS v3.2.0, v3.1.0 and v3.0.0 side-by-side overview comparing full-stack disk, RSS, Fair v2 Mandarin CER, and 1-thread speed",
                        "ShuoTTS v3.2.0、v3.1.0 与 v3.0.0 并列总览：全栈磁盘、峰值内存、Fair v2 普通话 CER 与单核速度")),
              L("Every release stays side by side on the same Fair Benchmark Protocol v2 ruler: v3.2.0 keeps the exact "
                "29.94 MiB file and sub-1% Mandarin CER (0.88%) while cutting batch RAM 147→127 MB and jumping 1T speed "
                "from 42.7× to 62.1× (+45%).",
                "全部迭代版本在同一把 Fair Benchmark Protocol v2 公平尺子下并列呈现：v3.2.0 保持完全相同的 29.94 MiB 体积与"
                "不到 1% 的普通话 CER（0.88%），同时把批内存从 147 MB 压到 127 MB、单核速度从 42.7× 跃升至 62.1×（+45%）。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="walk">' + L("Follow one sentence from text to sound", "跟着一句话，走完四个环节") + '</h2>'
        '<p class="lead-in">'
        + L("Watch <span class=\"pin\">" + HERO_SENT + "</span> turn from UTF-8 text into 24,000 audio "
            "samples per second. Notice that Steps 1, 2, and 3 all live inside the same 29.94 MiB file.",
            "看这句 <span class=\"pin\">" + HERO_SENT + "</span> 怎样从纯文本变成每秒 24,000 个采样点。"
            "点开下面四步——第 1、2、3 步对应的三个小模型，全部住在同一个 29.94 MiB 文件里。")
        + '</p>'
        + stepper(steps, caption=L(
            "One 64-byte-aligned binary powers both the native CLI (62.1x on 1 core) and the live browser WASM demo (8.73x).",
            "同一份 64 字节对齐的单文件，同时驱动本地原生 CLI（单核 62.1×）与浏览器 WASM 演示（8.73×）。"))
        + fig(L("Inside shuotts_v3.2.bin: One Binary, Four Zero-Dependency Targets",
                "shuotts_v3.2.bin 全景图：一个单文件，跑通四大零依赖平台"),
              pub_img("fig_architecture_v3.png",
                      L("ShuoTTS v3.2.0 single-file architecture and four deployment targets",
                        "ShuoTTS v3.2.0 单文件架构与四大零依赖部署目标")),
              L("Exact numbers: 29.94 MiB model file + 1.68 MiB CLI = 31.6 MiB total (94.7% model). "
                "Compiled to wasm32 SIMD128, the browser engine is 1.00 MB and runs at 8.73x RT.",
                "全部为实测值：29.94 MiB 模型文件 + 1.68 MiB CLI = 全栈 31.6 MiB（94.7% 纯模型）；编译成浏览器 WASM 仅 1.00 MB，跑出 8.73× 实时。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="chapters">' + L("Explore the six chapters", "按兴趣选一章深读") + '</h2>'
        '<div class="chapter-index">'
        '<a href="background.html"><span class="num">01</span><span><span class="t">'
        + L("First Principles: why bilingual edge TTS is tricky", "第一章 · 第一性原理：双语语音到底难在哪") + '</span><span class="d">'
        + L("Interactive polyphone attention lab, Mandarin tone curves, code-switching rhythm, and a live AR-vs-Flow race.",
            "多音字注意力交互实验、普通话四声音高曲线、中英混读节奏，以及「自回归 vs 流匹配」实时对比动画。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '<a href="model.html"><span class="num">02</span><span><span class="t">'
        + L("Inside the Engine: open the 29.9 MiB file", "第二章 · 拆开引擎：29.9 MiB 里装了什么")
        + '</span><span class="d">'
        + L("Interactive byte explorer, continuous Flow-Matching lab with harmonic cross-section, Vocos iSTFT, and INT8.",
            "交互式字节浏览器、可拖动时间轴的流匹配与谐波剖面实验室、Vocos 逆傅里叶原理与 INT8 量化。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '<a href="training.html"><span class="num">03</span><span><span class="t">'
        + L("How It Was Made — and six dead ends we killed", "第三章 · 训练配方与六条诚实淘汰的弯路")
        + '</span><span class="d">'
        + L("ASR-gated Qwen3-TTS data, shortcut-free NeuralG2P v3.2, 8→4→2 tapered distillation, and real failure logs (incl. CleanVocos 0:23).",
            "回环筛选语料、去捷径 NeuralG2P v3.2、8→4→2 步频带渐变蒸馏，以及六张真实失败记录卡（含 CleanVocos 0:23）。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '<a href="benchmarks.html"><span class="num">04</span><span><span class="t">'
        + L("Benchmarks: 14 systems under Fair Protocol v2 (CPU vs GPU)", "第四章 · 14 系统公平横评（Fair v2 · CPU 对决 GPU）")
        + '</span><span class="d">'
        + L("Symmetric Fair v2 heatmap, 14-system explorer (v3.2, v3.1 & v3.0 side by side), paired bootstrap CIs, and Pareto frontier.",
            "对称 Fair v2 热力图、14 系统交互浏览器（v3.2/v3.1/v3.0 并列）、配对自举置信区间与内存–准确率帕累托前沿。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '<a href="journey.html"><span class="num">05</span><span><span class="t">'
        + L("Evolution &amp; Brand Identity: Paradee-zh v1.0 → ShuoTTS v3.2", "第五章 · 历史沿革与品牌视觉：Paradee-zh → ShuoTTS v3.2")
        + '</span><span class="d">'
        + L("Nine deliveries across three generations, why the project earned a new name, its VI v1.0 visual identity, and the third-tone detective story.",
            "三代九次交付记录、为什么更名为 ShuoTTS、VI v1.0 品牌视觉规范，以及用物理声学曲线修好三声的经典案例。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '<a href="limits.html"><span class="num">06</span><span><span class="t">'
        + L("Honest Limits, v3.3+ Roadmap &amp; Plain Glossary", "第六章 · 诚实边界、v3.3+ 路线图与通俗术语表")
        + '</span><span class="d">'
        + L("Where 1B+ models still win, Issues #6–#15 for v3.3+, the UTMOS silence trap (r=+0.977), practical FAQ, and jargon-free definitions.",
            "大模型仍占优的地方、v3.3+ 路线图（Issues #6–#15）、会奖励静音的 UTMOS 陷阱、实用排错与通俗术语表。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '</div></section>'

        '<section class="chapter">'
        '<h2 id="size">' + L("Watch out for the 'tiny model' illusion", "别被「权重只有几兆」骗了") + '</h2>'
        '<div class="split">'
        '<div class="prose">'
        '<p>'
        + L("Whenever a TTS project advertises a \"10 MB model\", check the actual install folder and RAM meter.",
            "每当你看到某个语音项目写着「模型仅 10 MB」，顺手看一眼它的安装包和进程内存，常常会吓一跳。")
        + '</p>'
        '<p>'
        + L("In our own legacy <code>v1.2.1</code>, an 8.1 MiB weight file needed <b>374.7 MiB on disk</b> "
            "and <b>1,570 MB RAM</b> because Python, ONNX Runtime, and dictionaries took 97.8% of the stack.",
            "就连我们旧版 <code>v1.2.1</code>，8.1 MiB 的权重也要配 <b>374.7 MiB 磁盘</b>和 <b>1,570 MB 内存</b>——"
            "因为 Python、ONNX Runtime 和词典占掉了 97.8% 的体积。")
        + '</p>'
        '<p>'
        + L("<b>ShuoTTS v3.2.0 reverses that ratio:</b> out of <b>31.6 MiB</b> total, <b>94.7%</b> is pure "
            "neural model (29.94 MiB file + 1.68 MiB Rust binary), batch RAM peaks at <b>127 MB</b> (<b>72.3 MB</b> single utterance), "
            "and 1 CPU core hits <b>62.1&times;</b> real time.",
            "<b>ShuoTTS v3.2.0 把这个比例彻底翻过来：</b>全栈 <b>31.6 MiB</b> 里 <b>94.7% 都是纯模型</b>"
            "（29.94 MiB 模型 + 1.68 MiB 可执行文件），批量峰值内存仅 <b>127 MB</b>（单句 <b>72.3 MB</b>），单核 CPU 跑到 <b>62.1&times;</b> 实时。")
        + '</p>'
        '</div>'
        '<div class="split-panel">'
        + keynums([
            ("94.7%", L("Pure model share", "纯模型占比"), L("vs 2.2% in v1.2.1", "旧版 v1.2.1 仅 2.2%"), ""),
            ("45–206&times;", L("Smaller disk", "磁盘缩减倍数"), L("vs PyTorch & 0.35–1.9B", "对比 PyTorch 与大模型"), ""),
            ("63–112&times;", L("Less RAM+VRAM", "内存+显存降幅"), L("127 MB vs 8–14 GB", "对比大模型 8–14 GB"), ""),
            ("16.7", L("MiB Legacy v2.0", "MiB 历史 v2.0"), L("kept for <20 MiB flash", "保留给 <20 MiB 闪存"), "MiB"),
        ])
        + '</div></div></section>'
    )

    return page_layout(body), hero


# ===========================================================================
# CHAPTER 1 — BACKGROUND (background.html)
# ===========================================================================
def page_background():
    reset_figs()
    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">' + flow_dots() + ' ' + L("Chapter 01 · First Principles", "第一章 · 第一性原理") + '</div>'
        '<h1>' + L("Why bilingual edge TTS is actually four puzzles", "做好端侧双语语音，得先解开四道题") + '</h1>'
        '<p class="lede">'
        + L("Humans read aloud without thinking, so speech synthesis looks simple from the outside. "
            "In reality, a single mixed sentence like <strong>「" + HERO_SENT + "」</strong> tests four "
            "different mechanisms at once. Play with the interactive labs below to feel each one directly.",
            "人眼扫过文字就能张嘴读出来，所以语音合成看着像一件简单的事。其实像 <strong>「" + HERO_SENT + "」</strong> "
            "这样短短一句话，背后同时考着四道完全不同的题。下面每个小节都配了可点击的交互实验，亲手试一遍最直观。")
        + '</p></div>'
    )

    body = (
        '<section class="chapter">'
        '<h2 id="reading">' + L("1. Writing is not pronunciation", "1. 写出来的字，不等于读出来的音") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Look at two sentences with the exact same character <b>得</b>: <i>你得去</i> (<i>děi</i>, must) "
            "and <i>跑得快</i> (<i>de</i>, fast). Your brain chooses the sound instantly because you read the "
            "whole sentence for meaning.",
            "看两句都有「<b>得</b>」字的话：「<b>你得去</b>」读 <i>děi</i>，「<b>跑得快</b>」读 <i>de</i>。"
            "人脑一秒就能分清，是因为你读懂了整句话的意思。")
        + '</p>'
        '<p>'
        + L("Traditional open-source tools rely on static dictionaries (<code>jieba</code> + <code>pypinyin</code>) "
            "that guess locally and break on unfamiliar wording — while also eating hundreds of megabytes of RAM. "
            "Numbers like <span class=\"mono\">¥1,280</span> or <span class=\"mono\">2026-08-14</span> are even "
            "trickier: skip explicit text rules and even a 350M neural model (<code>F5-TTS</code>) jumps from "
            "<b>1.54%</b> core error to <b>51.40%</b> on formatted sentences.",
            "传统工具（<code>jieba</code> + <code>pypinyin</code>）靠静态词典局部查表，既吃掉几百兆内存，换个说法又常猜错。"
            "遇到 <span class=\"mono\">¥1,280</span> 或 <span class=\"mono\">2026-08-14</span> 更明显——跳过明确的文本规则，"
            "连 350M 参数的神经模型（<code>F5-TTS</code>）在数字格式句上的错误率也会从 <b>1.54%</b> 飙升到 <b>51.40%</b>。")
        + '</p>'
        '<p>'
        + L("ShuoTTS v3.2 replaces dictionary guesswork and hardcoded character lists with a compact <b>1.99M clause-scoped neural reader (<code>NeuralG2P v3.2</code>)</b> "
            "trained with IRM shortcut removal and Bayesian log-prior fusion. Click the five sentences below — including the real v3.2 "
            "「<b>数据零上传，</b>」 bug we caught and fixed — to watch how context attention picks the exact reading in <b>&lt;1 ms</b>:",
            "ShuoTTS v3.2 用一颗仅 <b>1.99M 的分句独立神经前端（<code>NeuralG2P v3.2</code>）</b>替代外挂词典与黑名单，"
            "通过 IRM 去捷径与贝叶斯先验融合消除跨分句干扰。点击下面五个真实句子（含 v3.2 修复的「<b>数据零上传，</b>」），看它不到 1 毫秒选准读音：")
        + '</p>'
        '</div>'
        + fig(L("Interactive Lab: How Context Attention Disambiguates Polyphones (5 Real Cases)",
                "交互实验：看看上下文注意力怎样在 <1 ms 内定准多音字（5 组真样本）"),
              '<div class="chart" data-chart="polyphone"></div>',
              L("Case 4 shows Taiwanese prior cleanup (和 = hé, not hàn). Case 5 shows why v3.2 switched to clause-scoped "
                "inference + IRM regularization: removing the double-&lt;PUNCT&gt; shortcut fixed 「数据零上传，」 without any phrase whitelist.",
                "第 4 句展示台湾口音先验清洗（和=hé 而非 hàn）；第 5 句展示 v3.2 为什么改按分句独立前向+IRM 去捷径：零白名单修好「数据零上传，」。"),
              kicker=L("Interactive Lab", "交互实验"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="tone">' + L("2. In Mandarin, pitch IS the word", "2. 普通话里，音高不是语气，音高就是词") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("In English, changing pitch changes your mood — raising your voice turns a statement into a question. "
            "In Mandarin, <i>mā</i> (妈 mother), <i>má</i> (麻 hemp), <i>mǎ</i> (马 horse), and <i>mà</i> (骂 scold) "
            "use the exact same mouth shape <span class=\"mono\">/ma/</span>. Only the pitch trajectory separates "
            "four unrelated words.",
            "英文里音高大多表达语气和重音。普通话完全不一样：<i>mā</i>（妈）、<i>má</i>（麻）、<i>mǎ</i>（马）、<i>mà</i>（骂）"
            "的声母韵母完全相同，把四个毫不相干的词分开的，只有那条音高曲线。")
        + '</p>'
        '<p>'
        + L("That creates a sneaky evaluation trap: a speech recogniser (ASR) often uses sentence context to "
            "silently auto-correct a wrong tone, so a model can score well on CER while sounding wrong to human ears. "
            "Click through the four tones — and the <b>v1.1 Tone 3 → 4 bug</b> — below:",
            "这也埋下了一个评测陷阱：语音识别模型（ASR）会靠上下文自动脑补出正确的字，哪怕声调已经偏了，CER 也看不出来。"
            "点一点下面四个声调——再点最右侧的「<b>三声塌成四声</b>」，一眼看懂为什么：")
        + '</p>'
        '</div>'
        + fig(L("Interactive Lab: Five-Level Mandarin Pitch Contours (55 / 35 / 214 / 51)",
                "交互实验：普通话四声五度音高曲线与三声塌陷案例"),
              '<div class="chart" data-chart="tonelab"></div>',
              L("Tone 3 (214) is the only tone that dips low before rising. If a model smooths away that dip, "
                "listeners immediately hear Tone 4 (51). Measuring pitch directly let us cut Tone 3→4 errors from 17.90% to 5.79%.",
                "三声（214）是唯一先压低再回升的调型。一旦前半段低谷被抹平，耳朵就会听成四声（51）。直接量音高帮我们把这项错误从 17.90% 降到了 5.79%。"),
              kicker=L("Interactive Lab", "交互实验"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="codemix">' + L("3. Two languages, one breath", "3. 两种语言，怎样用同一口气说完") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Real bilingual speakers say <span class=\"pin\">" + MIXED + "</span> without pausing to swap "
            "voices. Making a compact model do the same requires solving three subtle clashes at the language seam:",
            "平时说话说「<span class=\"pin\">" + MIXED + "</span>」，绝不会念到英文就突然换个人声。"
            "让一个小模型也做到自然衔接，要同时摆平三个边界问题：")
        + '</p>'
        '</div>'
        '<div class="grid three">'
        '<div class="card"><span class="tag">' + L("Rhythm", "节奏差异") + '</span><h4>'
        + L("Even syllables vs stressed beats", "均匀音节遇上英文重音") + '</h4><p>'
        + L("Mandarin spaces syllables fairly evenly; English stretches stressed syllables (<i>re-<b>VIEW</b></i>, "
            "<i><b>LA</b>-ten-cy</i>). One global duration predictor negotiates both smoothly.",
            "普通话每个字时长较均匀，英文则拉长重读、压缩弱读（<i>re-<b>VIEW</b></i>）。全局时长预测器负责统一协调两种节奏。") + '</p></div>'
        '<div class="card"><span class="tag">' + L("Vocabulary", "共享音素表") + '</span><h4>'
        + L("Zero silent dropped words", "绝不悄悄吞掉英文词") + '</h4><p>'
        + L("Both Chinese <code>g2pO</code> and embedded English PG2P write into one shared phoneme table, "
            "and the runtime asserts <code>OOV == 0</code> so no English word ever vanishes silently.",
            "中文注音与英文词表共用同一套音素表，且运行时强制检查 <code>OOV == 0</code>，不会像粗糙管线那样静默丢掉英文词。") + '</p></div>'
        '<div class="card"><span class="tag">' + L("Voiceprint", "统一声纹") + '</span><h4>'
        + L("One speaker across both languages", "中英文同属一个人") + '</h4><p>'
        + L("Splicing two different human speakers causes an audible 'channel jump' at every English word. "
            "Self-bootstrapping one studio speaker (<code>V7c</code>) keeps the timbre continuous.",
            "把中文真人和英文真人拼在一起，每次切英文都像换了麦克风。用同一声线自举训练后，跨语种切换不再割裂。") + '</p></div>'
        '</div>'
        + '</section>'

        '<section class="chapter">'
        '<h2 id="arvsflow">' + L("4. Why 28M Flow Matching beats 1.9B speech LMs on reliability",
                                "4. 为什么 28M 流匹配比 19 亿参数语音大模型更稳") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Big autoregressive speech LMs (<code>Qwen3-TTS</code>, <code>VoxCPM1.5</code>, <code>CosyVoice2</code>) "
            "sound wonderfully expressive and can clone voices. Yet even under our stricter symmetric <b>Fair Benchmark Protocol v2</b> "
            "ruler on Public-400, <b>28M 2-step ShuoTTS v3.2.0 beat all five 0.35B–1.9B models on Mandarin CER (0.88% vs 1.47–12.52%) "
            "with statistical significance (p &lt; 0.05) and led code-switch English recall (92.1%)</b>.",
            "1B–2B 级自回归语音大模型（<code>Qwen3-TTS</code>、<code>VoxCPM1.5</code>、<code>CosyVoice2</code>）"
            "表现力丰富、还能克隆音色。但在更严格对称的 <b>Fair Benchmark Protocol v2</b> 公平尺子下，"
            "<b>仅 28M、2 步推理的 ShuoTTS v3.2.0 在普通话 CER（0.88% vs 1.47–12.52%，配对检验全部显著）与混读英文词召回（92.1%）"
            "上依然稳稳超过全部五个大模型</b>。")
        + '</p>'
        '<p>'
        + L("The reason is architectural. An autoregressive LM emits audio one tiny token at a time while guessing "
            "where it is in the sentence — so on long numbers or currency, a small attention slip can trigger stutters "
            "(like reading <i>245 万元</i> as <i>两千四百五十元分分</i>). Press <b>Play</b> below to watch both "
            "architectures race through the exact same sentence:",
            "原因出在架构本身。自回归大模型逐个吐出音频 token，边读边猜「我念到哪了」，遇到复杂数字时注意力一漂移就可能复读"
            "（比如把「245 万元」读成「两千四百五十元分分」）。点一下 <b>▶ 播放对比动画</b>，直接看两种架构跑完同一句话的区别：")
        + '</p>'
        '</div>'
        + fig(L("Interactive Lab: Autoregressive Token-by-Token vs Non-AR 2-Step Flow Matching",
                "交互实验：自回归逐词串行 vs 非自回归 2 步并行流匹配"),
              '<div class="chart" data-chart="arvsflow"></div>',
              L("Because ShuoTTS v3.2.0 locks every syllable's exact length in Beat 1 and refines all frames together in "
                "just 2 parallel passes, loops and skipped words are structurally impossible — and 1 CPU core hits 62.1x real time.",
                "ShuoTTS v3.2.0 第 1 拍就锁定所有音节帧数，随后仅用 2 步并行把整句话同时画清楚——结构上不会死循环，单核 CPU 直接跑出 62.1× 实时。"),
              kicker=L("Interactive Lab", "交互实验"))
        + fig(L("The Bigger Picture: Straight 2-Step Optimal-Transport Flow vs Curved Diffusion &amp; Speech LMs",
                "原理总图：2 步直线流匹配 vs 弯曲扩散，以及非自回归对比自回归大模型"),
              pub_img("fig_flow_matching_explainer.png",
                      L("Visual explanation of 2-step Frequency-Tapered Flow Matching, Harmonic-Sharp echo fix, and Non-AR vs Autoregressive LMs",
                        "2 步频带渐变流匹配、谐波锐化消回声与非自回归对比自回归大模型原理图")),
              L("The trade-off is equally clear under Fair v2: 0.6B–1.9B models still lead on voice cloning, emotional variety, "
                "and pure English WER (0.23–0.31% vs 0.62%). ShuoTTS trades cloning for rock-solid offline reliability and 34–188× speed.",
                "在公平尺子下取舍同样透明：0.6B–1.9B 大模型在音色克隆、情感表现和纯英文 WER（0.23–0.31% vs 0.62%）上领先；"
                "ShuoTTS 舍弃克隆，换取离线稳定性、29.9 MiB 体积与快 34–188 倍的速度。"))
        + '</section>'
    )

    body = body + check([
        (L("Why can a 28M non-AR model beat a 1.9B autoregressive speech LM on Mandarin CER?",
           "为什么 28M 非自回归模型能在普通话准确率上赢过 19 亿参数的自回归大模型？"),
         L("Autoregressive LMs decode sequentially without a hard duration lock, so long numbers can trigger "
           "attention slips and repetitions. ShuoTTS v3.2 combines deterministic FST rules, shortcut-free NeuralG2P v3.2, explicit "
           "duration locking, and just 2 parallel Flow-Matching passes.",
           "自回归大模型逐 token 解码且没有硬时长锁定，遇到数字金额容易漂移复读；ShuoTTS v3.2 用确定性 FST 规则 + 去捷径 NeuralG2P v3.2 + 显式锁定时长 + 2 步并行流匹配，从结构上消除了复读。")),
        (L("Why doesn't ASR CER catch Mandarin tone mistakes reliably?",
           "为什么语音识别的 CER 分数常常看不出普通话声调错了？"),
         L("ASR uses strong language context to guess the intended character even when the pitch curve is wrong "
           "(such as a flattened Tone 3 sounding like Tone 4).",
           "ASR 会靠上下文语言模型自动脑补出正确的汉字，哪怕实际听起来三声已经滑成了四声。")),
    ])

    return page_layout(body, blob), ""


# ===========================================================================
# CHAPTER 2 — MODEL (model.html)
# ===========================================================================
def page_model():
    reset_figs()
    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">' + flow_dots() + ' ' + L("Chapter 02 · Inside the Engine", "第二章 · 拆开引擎") + '</div>'
        '<div class="page-head-split">'
        '<div>'
        '<h1>' + L("Open up the 29.9 MiB file", "逐字节拆开 29.9 MiB 单文件") + '</h1>'
        '<p class="lede">'
        + L("There is no magic black box inside <code>shuotts_v3.2.bin</code> — just three focused neural "
            "modules laid out on 64-byte boundaries so the OS maps them straight into memory in 11.9 ms. "
            "Click through the byte explorer and drag the 2-step Flow-Matching slider below to see every piece work.",
            "<code>shuotts_v3.2.bin</code> 里没有神秘黑盒，只有三个各司其职的小模型，按 64 字节对齐排成平坦二进制，"
            "系统 11.9 毫秒就能零拷贝挂进内存。点击下面的字节浏览器，再亲手拖动 2 步流匹配滑块，看清每个零件的作用。")
        + '</p></div>'
        '<div class="mascot-card">'
        '<img src="' + up() + 'assets/brand/mascot.png" alt="'
        + esc(L("ShuoTTS · 说 29.9 MiB winking acoustic module mascot with Flow Matching indicator dots",
                "ShuoTTS · 说 29.9 MiB 单文件声学模块吉祥物，带流匹配指示点")) + '">'
        '<div class="mascot-cap"><b>29.9 MiB · 1:1</b>'
        + esc(L("2-step Flow · 62.1×", "2 步流匹配 · 62.1×")) + '</div>'
        '</div>'
        '</div></div>'
    )

    body = (
        '<section class="chapter">'
        '<h2 id="anatomy">' + L("1. Click inside shuotts_v3.2.bin", "1. 点开 shuotts_v3.2.bin 的每一块") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Click any colored block below to inspect its exact parameter count, byte share, latency, "
            "and which bulky legacy dependency it replaced:",
            "点击下面任意一个色块，查看它占多少字节、参数量多大、跑一次要几毫秒，以及它替代了哪些臃肿的旧依赖：")
        + '</p>'
        '</div>'
        + fig(L("Interactive Byte Explorer: 29.94 MiB Model + 1.68 MiB Rust CLI = 31.6 MiB Full Stack",
                "交互式字节浏览器：29.94 MiB 模型 + 1.68 MiB Rust 引擎 = 31.6 MiB 全栈"),
              '<div class="chart" data-chart="bytemap"></div>',
              L("Total file size is exactly 31,392,412 bytes (480 aligned tensors + 3 embedded tables). "
                "94.7% of the entire install footprint goes straight into neural weights.",
                "单文件精确大小为 31,392,412 字节（480 张对齐张量 + 3 份内嵌词表）。整套安装包的 94.7% 都是纯模型权重。"),
              kicker=L("Interactive Lab", "交互实验"))
        + fig(L("Hardware Behavior Sheet: Idle · Speaking · 4-Step Flow · Single-File Scale",
                "声学模块行为图版：待机 · 发声 · 4 步流匹配 · 29.9 MiB 单文件"),
              brand_img("ip-spec.jpg",
                        L("ShuoTTS · 说 Light IP specification showing Idle, Speaking waveform, 4-Step Flow nodes, and 29.9 MiB single-file scale",
                          "ShuoTTS · 说 轻 IP 行为规范：待机、发声波形、4 步流匹配节点与 29.9 MiB 单文件比例")),
              L("Every visual detail of the ShuoTTS cube maps 1-to-1 onto the runtime: zero background daemons at rest, "
                "direct 24 kHz sine/waveform emission, four discrete Euler ODE steps (01 → 04), and one self-contained 29.9 MiB binary.",
                "ShuoTTS 方块的每一处视觉语言都对应真实架构：待机零常驻守护、直接输出 24 kHz 波形、四颗翡翠圆点对应 4 步流匹配欧拉迭代（01 → 04），以及 29.9 MiB 单文件自包含。"),
              kicker=L("Brand Spec", "设计图版"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="g2po">' + L("2. Module 1: Shortcut-free polyphones &amp; erhua (NeuralG2P v3.2)",
                            "2. 模块一：去捷径纯神经前端（NeuralG2P v3.2）") + '</h2>'
        '<div class="split">'
        '<div class="prose">'
        '<p>'
        + L("Rule-and-dictionary front ends are endless whack-a-mole: fix one phrase and another breaks. "
            "Even a neural reader can learn sneaky dataset shortcuts — in v3.1, a double-<code>&lt;PUNCT&gt;</code> "
            "offset made <i>数据零上传，</i> accidentally trip the classic-biography prior (<i>zhuàn</i>).",
            "靠词典和黑名单修多音字与儿化就像打地鼠：补了一条，换个语境又错。即便换成了神经网络，如果语料分布有偏，"
            "它也会偷学捷径——比如 v3.1 时一个重复 <code>&lt;PUNCT&gt;</code> 偏移就让「数据零上传，」误触《人物自传》先验（读成 zhuàn）。")
        + '</p>'
        '<p>'
        + L("ShuoTTS v3.2 solves this at the root without adding a single phrase blacklist: a <b>1.99M clause-scoped "
            "4-layer Conformer (<code>NeuralG2P v3.2</code>)</b> trained with IRM shortcut removal and Bayesian log-prior "
            "fusion, paired with a generalized FST symbol normalizer and acronym vowel-hiatus (<code>CER</code>/<code>API</code>). "
            "It reaches <b>97.60%</b> CPP-test, <b>92.30%</b> B1-gold, <b>97.33%</b> unseen erhua, and <b>100%</b> Py↔Rust parity.",
            "ShuoTTS v3.2 从根上解决而非打补丁：采用按分句独立前向的 <b>1.99M 4 层 Conformer（<code>NeuralG2P v3.2</code>）</b>，"
            "加入 IRM 去捷径与贝叶斯对数先验融合，配合泛化 FST 符号规则与英文缩略词元音连缀隔离（<code>CER</code>/<code>API</code>）。"
            "实测达到 <b>CPP-test 97.60%</b>、<b>B1-gold 92.30%</b>、未见儿化 <b>97.33%</b>，以及 <b>100%</b> 双端一致。")
        + '</p>'
        '</div>'
        '<div class="split-panel">'
        + plain(L("<b>Why standard Mandarin matters:</b> Public polyphone datasets mix Mainland and Taiwanese "
                  "readings (like <code>和=hàn</code>). Cleaning those priors once during training — and running "
                  "inference per clause — gives clean standard Mandarin out of the box with zero phrase lists.",
                  "<b>为什么坚持去捷径：</b>开源多音字数据混有台湾先验和标点分布偏置。"
                  "从数据与结构根除捷径、按分句独立预测后，用户开箱即得标准普通话，绝不用维护脆弱的词表补丁。"))
        + '</div></div>'
        + '</section>'

        '<section class="chapter">'
        '<h2 id="flowlab">' + L("3. Module 2: Drag through 2-step Frequency-Tapered Flow Matching",
                               "3. 模块二：亲手拖动时间轴，看懂 2 步频带渐变流匹配") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Imagine turning pure snowy static <code>x₀</code> into a crisp spectrogram <code>x₁</code>. "
            "Classic diffusion models meander along a curved path, needing 32–50 tiny steps. "
            "<b>Rectified Flow Matching</b> straightens that road — v3.0/v3.1 ran in 4 steps, and <b>v3.2.0 "
            "compresses the trajectory all the way to just 2 straight passes</b> (<code>t = 0 → 0.5 → 1.0</code>).",
            "把一团雪花噪声 <code>x₀</code> 修成清晰的声音频谱图 <code>x₁</code>，传统扩散模型走弯路，得走 32 到 50 步。"
            "<b>整流流匹配（Flow Matching）</b>把路线拉直——v3.0/v3.1 只需 4 步，而 <b>v3.2.0 进一步压缩到仅 2 次直线大步</b>"
            "（<code>t = 0 → 0.5 → 1.0</code>），单核直接提速 45%。")
        + '</p>'
        '<p>'
        + L("One subtle catch: aggressive classifier-free guidance (<code>CFG=1.7</code>) at high frequencies "
            "can add faint metallic buzz, while plain L2 MSE creates a hollow echo. In v3.2.0 we taper CFG smoothly "
            "from <code>1.7 → 1.0</code> above 3 kHz and train with aligned Log-STFT + Harmonic-Sharp losses. "
            "<b>Drag the slider or press Play below</b>, then toggle <b>Plain MSE</b> on the right to see the harmonic peaks flatten:",
            "这里藏着一对物理取舍：普通 MSE 会把谐波抹平（产生空房间回声），而高频过强的引导（<code>CFG=1.7</code>）又会引入轻微电流毛刺。"
            "v3.2.0 在 3 kHz 以上将 CFG 从 <code>1.7</code> 平滑渐变回 <code>1.0</code>，并叠加精确对齐 Log-STFT 与谐波锐化。"
            "<b>拖动下面滑块或点击播放</b>，再切换右侧的 <b>普通 MSE</b>，看最右边「谐波剖面」的尖峰变化：")
        + '</p>'
        '</div>'
        + fig(L("Interactive Lab: Continuous 2-Step Flow Matching + Live Harmonic Cross-Section",
                "交互实验室：连续拖动 2 步流匹配轨迹与右侧谐波剖面"),
              '<div class="chart" data-chart="flowmatch"></div>',
              L("Left: straight Optimal-Transport rail (highlighted 2-step stops at 0.00 / 0.50 / 1.00) vs curved 32-step diffusion. "
                "Center: 100-bin spectrogram with the middle pause locked from t=0.00. Right: vertical frequency cross-section showing sharp harmonic peaks vs blurred Plain MSE.",
                "左图：直线流匹配（高亮 0.00 / 0.50 / 1.00 两步节点）对比灰色弯曲扩散路径；中图：100 维声谱图，中间词间停顿从 t=0.00 起锁定；右图：频率剖面直观对比锐利谐波尖峰与普通 MSE 的糊化。"),
              kicker=L("Interactive Lab", "交互实验"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="vocos">' + L("4. Module 3: Why Vocos-24kHz sounds clean instead of metallic",
                             "4. 模块三：为什么 Vocos-24kHz 没有小模型常见的机械感") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("A spectrogram tells you which frequencies are active every 10.7 milliseconds — like sheet music. "
            "To hear audio, a vocoder must turn that sheet music into 24,000 waveform samples every second.",
            "声谱图每隔 10.7 毫秒记录一次有哪些频率在响，很像一份乐谱。要把乐谱变成耳朵能听见的声音，声码器得每秒算出 24,000 个波形采样点。")
        + '</p>'
        '<p>'
        + L("Many tiny vocoders try to guess raw time-domain samples via learned upsampling, which easily "
            "leaves high-frequency buzz or metallic ringing. <b>MIT Vocos-24kHz</b> (13.53M) takes a cleaner "
            "shortcut: a compact 1D ConvNeXt predicts frequency magnitude and phase directly, then hands off "
            "to an exact, parameter-free <b>inverse FFT (<code>realfft</code>)</b>.",
            "不少超小声码器硬用反卷积去猜原始波形，高频容易出现蜂鸣或金属味。<b>MIT Vocos-24kHz</b>（13.53M）换了条更干净的数学捷径："
            "只用轻量 1D ConvNeXt 在帧率层预测频率的强弱与相位，剩下的交给零参数的精确<b>逆傅里叶变换（<code>realfft</code>）</b>。")
        + '</p>'
        '</div>'
        + pull(
            L("Quantized per-channel to INT8 (13.04 MiB), untouched MIT Vocos keeps CAM++ 0.9895 fidelity vs FP32 "
              "and runs at 152&times; real time on a single CPU core.",
              "按通道量化到 INT8（13.04 MiB）后，原版 MIT Vocos 对比 FP32 仍保持 CAM++ 0.9895 保真度，单核 CPU 跑出 152× 实时。")
        )
        + '</section>'

        '<section class="chapter">'
        '<h2 id="quant">' + L("5. One byte per weight — with +81..+95 dB Rust parity",
                             "5. 每个权重压到 1 字节，且与 PyTorch 波形几乎逐点重合") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("In training, 28.00M weights take ~112 MB in 32-bit float. ShuoTTS stores large matrices as "
            "<b>per-output-channel Weight-Only INT8</b> (one byte per weight + one float scale per channel) "
            "while keeping LayerNorms, biases, and STFT Hann windows in FP16/FP32.",
            "训练完的 28.00M 参数用 32 位浮点存要约 112 MB。ShuoTTS 把大矩阵按输出通道压成 <b>1 字节 INT8</b>"
            "（每个通道留一个缩放因子），同时把 LayerNorm、偏置和 Hann 窗留在 FP16/FP32。")
        + '</p>'
        '<p>'
        + L("Why weight-only instead of dynamic activation INT8? Dynamic activation quantization knocked "
            "Vocos quality down to +10.2 dB SI-SDR and ran slower; weight-only INT8 held <b>+21.54 dB</b> "
            "and shrank the entire bundle to <b>29.94 MiB</b>. Verified against PyTorch INT8 with the same "
            "noise seed, our pure-Rust engine matches <b>100% of integer durations</b>, <code>mel_mae = 1e-6</code>, "
            "and <b>+81 to +95 dB SI-SDR</b>.",
            "为什么只量化权重不做动态激活量化？实测动态激活量化会把 Vocos 精度打崩到 +10.2 dB 且更慢；"
            "纯权重量化稳在 <b>+21.54 dB</b>，把三个模型合起来压到 <b>29.94 MiB</b>。用相同噪声种子与 PyTorch INT8 对拍，"
            "纯 Rust 引擎整数时长 <b>100% 相等</b>、<code>mel_mae = 1e-6</code>、波形重合度高达 <b>+81 到 +95 dB SI-SDR</b>。")
        + '</p>'
        '</div>'
        + fig(L("One weight: 32 bits (FP32) vs 8 bits (Per-Channel INT8)",
                "一个权重：32 位浮点 vs 8 位按通道整数"),
              bit_tiles(),
              L("Cutting each weight from 4 bytes to 1 byte slashes disk and memory bandwidth ~3.7x while "
                "keeping matrix math in clean 32-bit float (Accelerate BLAS, Rust fallback, or WASM SIMD128).",
                "每个权重从 4 字节缩到 1 字节，磁盘与内存带宽降约 3.7 倍，同时运行时矩阵累加保持干净的 32 位浮点。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="runtime">' + L("6. One file across Native CPU, C ABI, Python &amp; Chrome WASM",
                               "6. 同一份文件，跑通原生 CPU、C 接口、零依赖 Python 与浏览器") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Because the runtime has zero Python or C++ dependencies, one <code>shuotts_v3.2.bin</code> "
            "powers every target: <b>62.1&times;</b> on 1 M1 Pro core (<b>11.9 ms</b> load, <b>127 MB</b> "
            "batch RSS / <b>72.3 MB</b> 1-utt RSS), <b>13.2&times;+</b> on portable ARM64 Rust, and <b>8.73&times;</b> "
            "directly inside browser WebAssembly SIMD128 (<b>1.00 MB</b> <code>.wasm</code>).",
            "因为整个推理引擎是零依赖纯 Rust，同一份 <code>shuotts_v3.2.bin</code> 走到哪都能直接用："
            "M1 Pro 单核跑 <b>62.1&times;</b>（<b>11.9 ms</b> 冷启、批量 <b>127 MB</b> / 单句 <b>72.3 MB</b> 内存），"
            "编译成 <b>1.00 MB WASM</b> 在浏览器单核也能跑 <b>8.73&times;</b> 实时。")
        + '</p>'
        '</div>'
        + fig(L("Memory–Accuracy Pareto Frontier &amp; Cold-Start Load Latency (14 Systems · Fair v2)",
                "内存–准确率帕累托前沿与冷启加载耗时（14 系统 · Fair v2）"),
              pub_img("fig_speed_memory_frontier.png",
                      L("Memory vs Fair v2 Mandarin accuracy Pareto frontier (bubble size encodes speed) and cold-start load time across 14 systems",
                        "14 系统总内存 vs Fair v2 普通话准确率帕累托前沿（气泡大小代表速度）与冷启加载耗时对比")),
              L("Left: Total Peak Memory (RAM+VRAM, log x) vs Fair v2 Mandarin Accuracy (100% − CER, log-error y; bubble size ∝ 1-stream speed). "
                "ShuoTTS v3.2.0 (127 MB, 99.12%, 62.1× RT), v3.1.0 (147 MB, 99.21%, 42.7× RT), browser WASM (~110 MB), and Legacy v2.0 (98 MB) "
                "sit side by side on the upper-left Pareto envelope. Right: 11.9 ms mmap load vs 2.7–23.3 s for Python/GPU stacks.",
                "左图：总峰值内存（RAM+显存，对数横轴）vs Fair v2 普通话准确率（100% − CER，对数误差纵轴，气泡大小代表单流速度）。"
                "ShuoTTS v3.2.0（127 MB、99.12%、62.1× 实时）、v3.1.0（147 MB、99.21%、42.7×）、浏览器 WASM（~110 MB）与历史 v2.0（98 MB）并列占据左上帕累托前沿。"
                "右图：11.9 ms mmap 冷启对比 Python/GPU 栈的 2.7–23.3 秒。"))
        + table(
            [L("Track", "交付线"), L("Architecture", "架构"), L("Full Stack", "全栈体积"),
             L("1-Utt / Batch RSS", "单句 / 批内存"), L("1T Speed", "单核速度")],
            [
                (["<b>★ ShuoTTS v3.2.0</b>",
                  L("FST + NeuralG2P v3.2 + 2-step Tapered DiT + MIT Vocos (1 file)", "泛化 FST + 去捷径前端 + 2 步流匹配 + 原版 Vocos（单文件）"),
                  "<b>31.6 MiB</b>", "<b>72.3 / 127 MB</b>", "<b>62.1&times;</b> CPU · <b>8.73&times;</b> WASM"], "ours"),
                ([L("ShuoTTS v3.1.0 (4-step)", "上代 v3.1.0（4 步）"),
                  L("NeuralG2P v3.1 + S3-v3 4-step DiT + MIT Vocos (1 file)", "纯神经前端 + S3-v3 4 步 DiT + MIT Vocos（单文件）"),
                  "31.6 MiB", "63.8 / 147 MB", "42.7&times; CPU · 7.24&times; WASM"], ""),
                ([L("Legacy v2.0.0 (Rust 8M)", "历史 v2.0.0（纯 Rust 8M）"),
                  L("Kokoro-distilled 8M P8M1 + external PG2P dict", "Kokoro 蒸馏 8M + 外置 PG2P 词库"),
                  "<b>16.7 MiB</b>", "<b>55.6 / 98 MB</b>", "<b>76.6&times;</b> (Acc) · 50.4&times; (Rust)"], ""),
                ([L("Legacy v1.2.1 (ONNX)", "历史 v1.2.1（ONNX）"),
                  L("Same 8M weights in opset-17 ONNX + Python", "同 8M 权重 ONNX + Python 前端"),
                  "374.7 MiB", "567 zh / 1,570 bi", "35.3&times; (1T) · 47.0&times; (2T)"], ""),
            ],
            numeric=(2, 3, 4),
        )
        + '</section>'
    )

    body = body + check([
        (L("Why does the acoustic encoder read BOTH Hanzi characters and phonemes?",
           "为什么声学编码器要同时输入汉字和音素？"),
         L("Phonemes lock down exact pronunciation (zero OOV), while the 2,048-char Hanzi embedding gives the "
           "Global RoPE Duration predictor meaning cues for natural pauses — without brittle jieba word splits.",
           "音素负责把读音钉死（零漏词），2,048 高频汉字旁路提供语意停顿线索，让节奏预测不再依赖生硬的 jieba 分词。")),
        (L("Why did we pick Weight-Only per-channel INT8 over dynamic activation INT8?",
           "为什么选纯权重按通道 INT8，而不做动态激活 INT8？"),
         L("Dynamic activation INT8 dropped Vocos fidelity to +10.20 dB SI-SDR and slowed CPU execution; "
           "weight-only INT8 kept +21.54 dB SI-SDR, CAM++ 0.9895, and 152x RT.",
           "动态激活量化把 Vocos 精度降到 +10.20 dB 且更慢；纯权重量化保住了 +21.54 dB、CAM++ 0.9895 和 152× 实时速度。")),
    ])

    return page_layout(body, blob), ""


# ===========================================================================
# CHAPTER 3 — TRAINING (training.html)
# ===========================================================================
def page_training():
    reset_figs()
    s1 = load_s1_log()
    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">' + flow_dots() + ' ' + L("Chapter 03 · How It Was Made", "第三章 · 训练与证伪") + '</div>'
        '<h1>' + L("How ShuoTTS v3.2 was trained — and six dead ends we killed",
                   "ShuoTTS v3.2 怎么练成，以及亲手否决的六条弯路") + '</h1>'
        '<p class="lede">'
        + L("The entire v3.2 acoustic &amp; frontend pipeline converged in 35,100 steps — not "
            "because of secret tricks, but because clean ASR-gated data, shortcut-free neural frontend training, "
            "frequency-tapered 2-step distillation, and willingness to kill tempting shortcuts did the real work.",
            "整套 v3.2 声学与前端链路合计只跑了 35,100 步就收敛。靠的不是玄学调参，而是干净的回环语料、"
            "去捷径神经前端、2 步频带渐变蒸馏，以及耳朵听出不对劲时果断止损。")
        + '</p></div>'
    )

    def _build_s1_fig():
        if not s1:
            return ""
        ds = s1["dataset"]
        return fig(
            L("Negative-result proof: S1-VoxDistill 30k plateau (why we pivoted to MIT Vocos)",
              "负结果实证：S1-VoxDistill 跑满 30k 步依然撞墙（促成我们转向 MIT Vocos）"),
            _svg_s1_curve(s1),
            L("Even after 30,000 steps on %s studio utterances (%.2f h AISHELL-3 + LibriTTS-R), a 3M decoder "
              "inverting a 25 Hz encoder plateaued at CAM++ 0.67–0.78. One blind listening check against "
              "untouched MIT Vocos-24kHz (CAM++ 0.9801) settled the architecture.",
              "即便在 %s 条真人棚录音频（%.2f 小时 AISHELL-3 + LibriTTS-R）上训满 30,000 步，3M 小解码器硬逆 25 Hz "
              "潜向量仍停在 CAM++ 0.67–0.78。与原版 MIT Vocos-24kHz（0.9801）盲听一轮后，架构立刻定案。"
              % (fmt_int(ds["cached_train_utts"]), ds["cached_train_hours"])),
            kicker=L("Honest R&D Log · Colab T4", "研发实录 · Colab T4"),
        )

    body = (
        '<section class="chapter">'
        '<h2 id="corpus">' + L("1. Clean teacher data via an automatic ASR loopback gate",
                              "1. 先把训练语料洗干净：强教师 + 自动回环质检") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("A student model cannot rise above its teacher. Legacy v1/v2 learned from Kokoro-82M, which had "
            "a dead-silent −80 dB floor and light high-frequency buzz. For <b>ShuoTTS v3.0.0</b>, we switched "
            "to Apache-2.0 <b>Qwen3-TTS-1.7B</b> locked to one self-bootstrapped voice (<code>V7c_SelfBoot_L</code>) "
            "seeded from real AISHELL-3 recordings so natural room warmth (−55 dB) replaced synthetic silence.",
            "学生的上限绕不开教师。旧版 v1/v2 学的是 Kokoro-82M，底噪死寂（−80 dB）且高频偏干。<b>ShuoTTS v3.0.0</b> "
            "换用 Apache-2.0 的 <b>Qwen3-TTS-1.7B</b>，并基于真实 AISHELL-3 录音同声线自举出单一双语音色（<code>V7c_SelfBoot_L</code>），"
            "把自然的棚录空气感（约 −55 dB）带进语料。")
        + '</p>'
        '<p>'
        + L("Because autoregressive teachers still stumble on 3–5% of draws, every generated WAV had to pass "
            "an automatic <b>Paraformer-zh + Whisper large-v3 + CAM++ loopback gate</b>. Any stutter, missing "
            "English word, long dead air, or voice drift was discarded. From 12,000 raw draws we kept "
            "<b>10,551 verified golden utterances</b> (10,351 train / 200 val = <b>18.76 hours</b>, zero OOV).",
            "自回归教师本身有 3–5% 的随机失误率，所以我们加了自动回环闸：每条生成的音频都要再过一遍 "
            "<b>Paraformer-zh + Whisper large-v3 + CAM++</b>，凡是复读、漏英文词、长死气或声纹漂移的直接丢弃。"
            "12,000 句初稿最终留下 <b>10,551 条零幻觉黄金语料</b>（10,351 训练 / 200 验证，共 <b>18.76 小时</b>，零漏词）。")
        + '</p>'
        '</div>'
        + fig(L("ShuoTTS v3.0.0 Golden Corpus (10,351 train utterances · 18.76 h)",
                "ShuoTTS v3.0.0 黄金训练语料构成（10,351 句 · 18.76 小时）"),
              '<div class="chart" data-chart="corpus"></div>',
              L("Deliberately balanced across four buckets: Mandarin long/core (3,699), short phrases ≤7 chars "
                "(1,376 — fixing short-phrase clipping), dense code-switching (2,476 — 100% EN recall), and pure "
                "English (2,800). Strictly zero overlap with Public-400 or Golden-34.",
                "刻意分成四桶配比：普通话中长句（3,699）、≤7 字短句（1,376，专治短句截断）、高密中英混读（2,476，100% 英文召回）"
                "和纯英文（2,800）。与 Public-400、34 金句严格零重叠。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="g2potrain">' + L("2. Training the 1.99M shortcut-free reader (NeuralG2P v3.2)",
                                 "2. 炼成 1.99M 去捷径神经前端（NeuralG2P v3.2）") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("We distilled Apache-2.0 <code>g2pW</code> and 99,264 CPP polyphone sentences into a <b>1.99M "
            "4-layer RoPE Conformer</b>, cleaned Taiwanese reading priors (like <code>和=han4</code>), added real erhua "
            "supervision, and in <b>v3.2.0</b> eliminated dataset shortcuts via <b>clause-scoped inference</b>, "
            "<b>IRM regularization</b>, and <b>Bayesian log-prior fusion</b> — zero hardcoded phrase blacklists.",
            "我们先将 Apache-2.0 的 <code>g2pW</code> 与 99,264 句 CPP 语料蒸馏进 <b>1.99M 4 层 RoPE Conformer</b> 并洗去台湾读音先验，"
            "随后在 <b>v3.2.0</b> 通过<b>分句独立推理</b>、<b>IRM 不变风险正则</b>与<b>贝叶斯对数先验融合</b>根除标点与分布捷径——全程零黑名单。")
        + '</p>'
        '<p>'
        + L("INT8 accuracy reached <b>97.60%</b> on CPP-test, <b>92.30%</b> on B1-gold (+2.92 pp vs v3.1), "
            "<b>97.33% (146/150)</b> on unseen held-out erhua (+4.00 pp vs v3.1), and <b>100% (227/227)</b> Py↔Rust parity.",
            "INT8 达成 <b>CPP-test 97.60%</b>、<b>B1-gold 92.30%</b>（较 v3.1 升 +2.92 pp）、未见儿化测试集 <b>97.33%（146/150）</b>"
            "（较 v3.1 再升 +4.00 pp），以及 <b>227/227（100%）</b> Py↔Rust 双端一致。")
        + '</p>'
        '</div>'
        + '</section>'

        '<section class="chapter">'
        '<h2 id="s3stages">' + L("3. Four-stage acoustic recipe (20k → 4k → 2.6k → 1k steps)",
                                "3. 声学主干四步练成（20k → 4k → 2.6k → 1k 步）") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Each stage fixed one concrete issue caught by ears and spectrograms — total budget ~14 Colab T4 compute units:",
            "四个阶段各解一个由耳朵和频谱图抓出来的具体问题，合计约 14 CU（单张 Colab T4）：")
        + '</p>'
        '</div>'
        + stepper([
            (L("Phase A · Dual-Stream Flow Matching Base (20,000 steps)",
               "阶段 A · 汉字+音素双流底座（20,000 步）"),
             '<p>' + L("Upgraded from phoneme-only input to <b>Hanzi + clean phonemes</b> (removing all 61,784 "
                       "legacy <code>jieba /</code> breaks) with a 2-layer Global RoPE duration predictor. "
                       "Validation Mel L1 fell <b>−10.5%</b> and code-switch CER plunged from <b>2.10% → 0.27%</b> "
                       "(96.7% EN recall).",
                       "从纯音素升级成<b>汉字 + 洁净音素双流</b>（清掉 61,784 个旧 <code>jieba /</code> 假停顿），"
                       "配上 2 层全局 RoPE 时长预测。验证集 Mel L1 降了 <b>10.5%</b>，混读 CER 从 <b>2.10% 跌到 0.27%</b>（英文召回 96.7%）。") + '</p>'),
            (L("Phase B · Harmonic-Sharp &amp; S3-v3 Rhythm/Erhua (4,000 + 1,500 steps)",
               "阶段 B · 谐波锐化消回声 + S3-v3 韵律儿化（4,000 + 1,500 步）"),
             '<p>' + L("Blind listening caught a slight hollow echo in plain MSE output. Adding <code>t²</code>-weighted "
                       "frequency/time gradient L1 restored harmonic clarity (<b>CPP 0.1864</b>, <b>CAM++ 0.8616</b>). "
                       "S3-v3 added anti-collapse rhythm and real erhua <code>R</code> alignment (blind A/B <b>12–0–12</b> vs v3.0).",
                       "盲听抓出普通 MSE 的空洞感后，叠加 <code>t²</code> 频/时梯度 L1 让谐波清晰度 <b>CPP 升至 0.1864</b>；"
                       "随后 S3-v3 精调连读韵律与真实儿化 <code>R</code> 对齐，双盲 <b>12–0–12</b> 完胜 v3.0。") + '</p>'),
            (L("Phase C · Exact On-Trajectory 8→4 Step Distillation (2,000 + 600 steps)",
               "阶段 C · 在轨 8→4 步自蒸馏（2,000 + 600 步）"),
             '<p>' + L("Running 8 guided steps (<code>CFG=1.7</code>) cost <b>16 forward passes</b>. "
                       "Because <code>sway_grid(8)[::2] == sway_grid(4)</code>, we matched two guided teacher "
                       "steps with one unguided student step on the exact same trajectory — cutting 16 passes "
                       "down to <b>4 single passes</b> (Mel L1 −76.4%).",
                       "8 步带引导（<code>CFG=1.7</code>）要算 <b>16 次前向</b>。利用 <code>sway_grid(8)[::2] == sway_grid(4)</code> "
                       "的网格对齐，在教师真实轨迹上把两步引导压成一步单路前向，降到 <b>4 次前向</b>（Mel L1 降 76.4%）。") + '</p>'),
            (L("Phase D · 4→2 Step Frequency-Tapered Log-STFT Distillation (1,000 steps · v3.2)",
               "阶段 D · 4→2 步频带渐变 + 对齐 Log-STFT 蒸馏（1,000 步 · v3.2）"),
             '<p>' + L("In v3.2.0, we halved ODE passes again from 4 → <b>2</b> while tapering guidance <code>CFG 1.7 → 1.0</code> "
                       "above 3 kHz and matching frozen-Vocos Log-STFT on exact frame alignment — boosting speed <b>+45%</b> "
                       "(42.7× → <b>62.1×</b> CPU, 7.24× → <b>8.73×</b> WASM) while blind ears preferred 2-step <b>6–3–15</b> "
                       "over 4-step and signed off <b>3W–2L–19T</b> vs v3.1.0.",
                       "v3.2.0 把步数从 4 步再砍半到 <b>2 步</b>，同时在 3 kHz 以上将 CFG 从 <code>1.7</code> 渐变收敛回 <code>1.0</code>、"
                       "对齐原版冻结 Vocos 计算多尺度 Log-STFT——单核提速 <b>+45%</b>（42.7× → <b>62.1×</b>、WASM 7.24× → <b>8.73×</b>），"
                       "盲听反而以 <b>6–3–15</b> 略胜 4 步候选，并以 <b>3 胜 2 负 19 平</b>通过 v3.1 对照签收。") + '</p>'),
        ], caption=L("Four targeted phases, zero blind hyperparameter sweeps.",
                     "四步各有明确病灶，没有盲目堆步数。"))
        + fig(L("Training step budget by stage (35,100 steps total)", "各阶段训练步数（合计 35,100 步）"),
              '<div class="chart" data-chart="stages"></div>',
              L("Only 35,100 gradient steps across the whole v3.2 neural pipeline (including NeuralG2P v3.2 & 4→2 tapered distillation).",
                "整套 v3.2 神经链路（含 NeuralG2P v3.2 与 4→2 步频带渐变蒸馏）合计仅 35,100 步。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="rejected">' + L("4. Lab notebook: six tempting ideas we rejected",
                                "4. 实验记录本：六条亲手否决的弯路") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Knowing what failed — and why — saves more time than polished success charts. Here are six "
            "branches we built, measured, listened to, and shut down (including two in v3.2.0):",
            "知道一条看似诱人的捷径「为什么行不通」，往往比成功曲线更有用。以下是六条跑完实验后被数据与人耳共同否决的分支（含 v3.2.0 新增的两条）：")
        + '</p>'
        '</div>'
        '<div class="lab-grid">'
        + lab_card(
            L("1. 25 Hz latent → direct iSTFT", "1. 25 Hz 潜向量直出 iSTFT"),
            L("Predict magnitude &amp; phase directly from a 25 Hz encoder (40 ms/frame) with APNet2 anti-wrapping loss.",
              "试图让小网络直接从 25 Hz（每帧 40 ms）潜向量预测幅度与相位，并叠加 APNet2 反缠绕相位损失。"),
            L("One 40 ms frame spans 8–10 female vocal cycles; phase error deadlocked at <b>3.115 ≈ π</b> (random phase), creating a double-voice chorus echo.",
              "40 ms 跨度横跨女声 8–10 个声带周期，相位误差死锁在 <b>3.115 ≈ π</b>（等同随机），听起来像双人重音。"),
            L("Killed — switched to 93.75 Hz Mel + Vocos.", "淘汰——改走 93.75 Hz Mel + Vocos。"))
        + lab_card(
            L("2. 3M time-domain Snake decoder", "2. 3M 时域 Snake 解码器"),
            L("Replaced iSTFT with a 3M time-domain Snake1d upsampler trained for 30k steps on AISHELL-3 + LibriTTS-R.",
              "改用 3M 时域 Snake1d 上采样网络，在真人棚录语料上训满 30,000 步。"),
            L("Killed the chorus echo (SI-SDR −0.29 → +8.48 dB), but 960&times; upsampling still left high-frequency aliasing buzz (CAM++ <b>0.777</b>).",
              "重音消失（SI-SDR 升至 +8.48 dB），但硬做 960 倍上采样仍有高频混叠毛刺（CAM++ 仅 <b>0.777</b>）。"),
            L("Killed — untouched MIT Vocos hit CAM++ 0.9801.", "淘汰——原版 MIT Vocos 一轮盲听直接胜出（0.9801）。"))
        + lab_card(
            L("3. Pruned Vocos-7.23M (Option B)", "3. 结构化剪枝 Vocos-7.23M"),
            L("Pruned Vocos from 13.53M to 7.23M to save 6 MB (7.00 MB INT8, 186&times; RT).",
              "把 Vocos 从 13.53M 剪到 7.23M，试图再省 6 MB 体积（186× 实时）。"),
            L("Every automated metric stayed green (CAM++ <b>0.9833</b>), yet blind human ears caught severe metallic ringing.",
              "客观指标全绿（CAM++ <b>0.9833</b>），但盲听立刻听出刺耳的金属电音叠声。"),
            L("Killed on sight — ears always override proxies.", "一票否决——耳朵永远优先于代理分数。"))
        + lab_card(
            L("4. Fine-tuning Vocos on stochastic S3 Mel", "4. 拿随机 S3 Mel 联调 Vocos"),
            L("Fine-tuned Vocos on Flow-Matching Mel against ground-truth WAVs to close train/inference gap.",
              "把流匹配输出的 Mel 喂给 Vocos 对齐真值波形做联调，期望缩小域差。"),
            L("Tiny F0 timing jitter smeared fine harmonics: <b>CPP 0.1785 → 0.1494</b>, <b>CAM++ 0.8544 → 0.8359</b>.",
              "微小基频抖动反把谐波糊掉了：<b>CPP 从 0.1785 跌到 0.1494</b>，<b>CAM++ 也跟着掉</b>。"),
            L("Killed — lock untouched MIT Vocos and sharpen Mel instead.", "淘汰——永久冻结原版 MIT Vocos，只在 Mel 域做锐化。"))
        + lab_card(
            L("5. CleanVocos single-speaker fine-tune (v3.2)", "5. 单说话人 CleanVocos 微调（v3.2）"),
            L("Fine-tuned MIT Vocos on 18.76 h single-speaker Qwen3 WAVs + Multi-Resolution STFT + Hinge GAN (Issue #10).",
              "在 18.76 小时单说话人 Qwen3 语料上对原版 Vocos 做多尺度 STFT + Hinge GAN 微调，试图进一步提纯音色（Issue #10）。"),
            L("Blind human A/B failed overwhelmingly: <b>0W–23L–1T</b>. Small single-speaker data degraded the 100h multi-speaker phase prior and introduced buzz.",
              "24 句双盲听测惨败 <b>0 胜 23 负 1 平</b>：小数据单说话人破坏了原版 100 小时多说话人的相位先验，反而带入高频电音。"),
            L("Killed permanently — fix timbre upstream in Mel space.", "永久淘汰——音色提纯回归上游 Mel 域（渐变 CFG + 对齐 Log-STFT）。"))
        + lab_card(
            L("6. Double-compensated rare polyphone boost (v3.2)", "6. 罕见多音字「重采样 + 重加权」双重放大（v3.2）"),
            L("Oversampled rare polyphone readings AND applied inverse-frequency class weights simultaneously in NeuralG2P.",
              "在 NeuralG2P 训练中同时对罕见读音做过采样与反频率类加权，期望提升长尾覆盖。"),
            L("Double compensation inverted common priors (turning <i>数清楚</i> into <i>shù</i> and <i>第十二行</i> into <i>xíng</i>).",
              "双重补偿造成梯度平方级反噬，把高频常读音翻错（如把「数清楚」读成 shù、「第十二行」读成 xíng）。"),
            L("Killed — replaced with clean natural-prior Bayesian fusion.", "淘汰——改用自然先验 + 贝叶斯对数先验融合，立刻根治。"))
        + '</div>'
        + _build_s1_fig()
        + '</section>'

        '<section class="chapter">'
        '<h2 id="gates">' + L("5. Five release gates before v3.2.0 shipped", "5. 发版前的五道硬验收（v3.2.0）") + '</h2>'
        + table([L("Gate", "验收项"), L("Verified v3.2.0 Result", "v3.2.0 实测结果")], [
            ([L("1. Single-file budget &amp; 0 GPL", "1. 单文件体积与零 GPL"),
              L("<code>shuotts_v3.2.bin</code> = <b>29.94 MiB</b>; full stack = <b>31.6 MiB</b>; 0 dicts, 0 GPL",
                "<code>shuotts_v3.2.bin</code> = <b>29.94 MiB</b>；全栈 = <b>31.6 MiB</b>；零词典、零 GPL")], "ours"),
            ([L("2. 2-step speedup &amp; RSS reduction", "2. 2 步提速与内存再降"),
              L("<b>62.1&times;</b> 1T CPU (<b>+45.4%</b> vs v3.1), <b>8.73&times;</b> WASM (<b>+20.6%</b>), <b>127 MB</b> batch RSS (<b>−13%</b>)",
                "单核 CPU <b>62.1&times;</b>（<b>+45.4%</b>）、浏览器 WASM <b>8.73&times;</b>（<b>+20.6%</b>）、批内存 <b>127 MB</b>（<b>−13%</b>）")], "ours"),
            ([L("3. Shortcut-free G2P &amp; parity (227 utts)", "3. 去捷径纯神经前端与双端一致"),
              L("CPP-test <b>97.60%</b>, B1-gold <b>92.30%</b>, unseen Erhua <b>97.33%</b>, Py↔Rust <b>100% (227/227)</b>",
                "CPP-test <b>97.60%</b>、B1-gold <b>92.30%</b>、未见儿化 <b>97.33%</b>、双端一致 <b>100%（227/227）</b>")], "ours"),
            ([L("4. Fair Benchmark Protocol v2 (14 systems)", "4. Fair Benchmark Protocol v2（全 14 系统对称尺）"),
              L("zh <b>0.88%</b> (core <b>0.93%</b>, micro <b>0.79%</b>), en <b>0.62%</b>, cs <b>1.90%</b> (<b>92.1%</b> recall); beats all 5 large models (p&lt;0.05)",
                "普通话 <b>0.88%</b>（核心 <b>0.93%</b>，微平均 <b>0.79%</b>）、英文 <b>0.62%</b>、混读 <b>1.90%</b>（召回 <b>92.1%</b>）；显著胜过全部 5 个大模型")], "ours"),
            ([L("5. Blind A/B sign-off &amp; CleanVocos kill", "5. 24 句双盲签收 + 诚实止损"),
              L("2-step vs 4-step: <b>6W–3L–15T</b>; final v3.2 vs v3.1: <b>3W–2L–19T</b> (lossless +45% speed); CleanVocos killed at 0–23–1",
                "2 步对比 4 步盲听 <b>6 胜 3 负 15 平</b>；终版对比 v3.1 <b>3 胜 2 负 19 平</b>（无损提速 45%）；CleanVocos 0–23–1 果断淘汰")], "ours"),
        ])
        + '</section>'
    )

    body = body + check([
        (L("Why filter Qwen3-TTS-1.7B teacher draws through an automatic ASR loopback gate?",
           "为什么教师合成的语料还要再过一遍自动 ASR 回环门？"),
         L("Autoregressive teachers still hallucinate on 3–5% of draws. Keeping only the 10,551 clean utterances "
           "out of 12,000 prevented teacher mistakes from entering student training.",
           "自回归大模型本身有 3–5% 随机复读或吞词。从 12,000 条里筛出 10,551 条干净语料，避免把教师的错教给学生。")),
        (L("Pruned Vocos-7.23M passed CAM++ (0.9833) and saved 6 MB. Why reject it?",
           "剪枝 Vocos-7.23M 过了 CAM++（0.9833）还省了 6 MB，为什么淘汰？"),
         L("Human blind listening immediately caught metallic ringing. Objective proxies never override human ears.",
           "人耳盲听立刻听出了金属电音。代理指标永远不能替代耳朵。")),
    ])

    return page_layout(body, blob), ""
