#!/usr/bin/env python3
"""Chapters 0-3 of docs/presentations: Overview, Background, Model, Training.

Ground-up ShuoTTS v3.0.0 edition written in Feynman + 3Blue1Brown style:
intuition first, concrete worked example, visual mechanism, honest numbers,
and a short self-check at the end of every chapter.

Every page is written once and rendered twice (English + zh-CN) from one
structure so section ids, figures, charts and numbers can never drift apart.
"""
from site_lib import (FACTS, table, keynums, fig, reset_figs, plain, note, warn,
                      esc, fmt_int, page_layout, L, loc, stepper, check, t,
                      tone_contour, bit_tiles, pub_img, get_lang, load_s1_log)

# Worked bilingual examples (kept identical in both builds so code-switching stays authentic)
HERO_SENT = "你得做个称职的母亲，帮我 check 一下 latency！"
MIXED = "这个 PR 我下午再 review 一下，CI 通过就 merge。"
MIXED_SHORT = "这个 PR 我下午再 review 一下"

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
    """Walkthrough Step 1: Deterministic Text Normaliser + Script Split."""
    return "".join([
        '<div class="chart"><svg viewBox="0 0 640 126" width="100%" role="img" aria-label="',
        esc(L("Raw bilingual sentence normalised and split into Chinese and English spans",
              "双语原句经过确定性规范化并按中英文切段")),
        '">',
        _box(4, 14, 210, 92, L("Raw Input", "原始输入"),
             ("你得做个称职的母亲，", "帮我 check 一下 latency！",
              L("(+ ¥1,280 / dates / ranges)", "（含 ¥1,280 / 日期 / 区间）"))),
        _right(216, 244, 60),
        _box(248, 14, 168, 92, L("Pure-Rust TN", "纯 Rust 规范化"),
             (L("numbers → words", "数字金额 → 读法词"),
              L("script boundary split", "中英边界切分"),
              L("0 Python · 0 OOV", "零 Python · 零漏词")), hi=True),
        _right(418, 446, 60),
        _box(450, 14, 186, 42, L("ZH Span → g2pO", "中文段 → g2pO"),
             ("你得做个称职的母亲…",)),
        _box(450, 64, 186, 42, L("EN Span → PG2P", "英文段 → PG2P"),
             ("check · latency",)),
        '</svg></div>',
    ])


def _svg_step_g2po():
    """Walkthrough Step 2: Mainland Neural g2pO disambiguating polyphones from context."""
    return "".join([
        '<div class="chart"><svg viewBox="0 0 640 132" width="100%" role="img" aria-label="',
        esc(L("4-layer RoPE Conformer g2pO reads full sentence context to disambiguate polyphones",
              "4 层 RoPE Conformer g2pO 结合整句上下文消除多音字歧义")),
        '">',
        _box(4, 12, 194, 102, L("Context Ambiguity", "多音字歧义"),
             ("「你得」→ dé / děi / de ?", "「称职」→ chēng / chèn ?", "「和」→ hé / hàn ?")),
        _right(200, 228, 63),
        _box(232, 12, 200, 102, L("Mainland g2pO", "大陆神经前端 g2pO"),
             (L("1.99M INT8 Conformer", "1.99M INT8 Conformer"),
              L("+ 168 KB compounds", "+ 168 KB 复合多音词表"),
              L("0.86 ms / sentence", "每句仅 0.86 ms"),
              L("0 jieba · 0 pypinyin", "彻底告别 jieba/pypinyin")), hi=True),
        _right(434, 462, 63),
        _box(466, 12, 170, 102, L("Exact Phonemes", "精准双语音素"),
             ("你得 → děi ✓", "称职 → chèn ✓", "check → tʃɛk ✓", "latency → lˈeɪtənsi ✓")),
        '</svg></div>',
    ])


def _svg_step_flow():
    """Walkthrough Step 3: Dual-Stream + Global RoPE Duration + 4-Step Flow-Matching DiT."""
    return "".join([
        '<div class="chart"><svg viewBox="0 0 640 132" width="100%" role="img" aria-label="',
        esc(L("Dual-stream Hanzi and phoneme encoder feeds Global RoPE duration and 4-step Flow-Matching DiT",
              "汉字+音素双流编码送入全局 RoPE 时长预测与 4 步流匹配 DiT")),
        '">',
        _box(4, 12, 176, 102, L("Dual-Stream Input", "双流语义输入"),
             (L("Hanzi semantic IDs", "汉字语义旁路"),
              L("+ clean phonemes", "+ 洁净双语音素"),
              L("→ Global RoPE Dur", "→ 全局 RoPE 停顿韵律"))),
        _right(182, 208, 63),
        _box(212, 12, 224, 102, L("4-Step Harmonic-Sharp DiT", "4 步 Harmonic-Sharp DiT"),
             (L("12.48M INT8 (12.19 MiB)", "12.48M INT8（12.19 MiB）"),
              L("4 straight Euler jumps", "4 次直线欧拉积分"),
              L("CFG 1.7 distilled", "CFG=1.7 在轨蒸馏"),
              L("0 AR loops / stutters", "非自回归 · 零幻觉复读")), hi=True),
        _right(438, 464, 63),
        _box(468, 12, 168, 102, L("100-Bin Mel Frame", "100 维 Mel 声谱"),
             (L("93.75 Hz frame rate", "93.75 Hz 帧率"),
              L("sharp harmonics", "谐波条纹刀刻清晰"),
              L("CPP 0.1864 (#1)", "谐波度 CPP 0.1864"))),
        '</svg></div>',
    ])


def _svg_step_vocos():
    """Walkthrough Step 4: MIT Vocos-24kHz ConvNeXt-iSTFT -> 24 kHz studio waveform."""
    wave = ("486,68 494,48 502,86 510,54 518,78 526,46 534,88 542,56 550,76 "
            "558,52 566,84 574,58 582,74 590,50 598,86 606,58 614,76 622,62")
    return "".join([
        '<div class="chart"><svg viewBox="0 0 640 132" width="100%" role="img" aria-label="',
        esc(L("MIT Vocos-24kHz turns 93.75 Hz Mel spectrograms into crisp 24 kHz studio audio via realfft iSTFT",
              "MIT Vocos-24kHz 通过 ConvNeXt 与 realfft 逆傅里叶变换将 93.75 Hz Mel 还原为 24 kHz 波形")),
        '">',
        _box(4, 14, 164, 98, L("93.75 Hz Mel", "93.75 Hz 声谱"),
             (L("100 frequency bins", "100 维梅尔频带"),
              L("10.7 ms per frame", "每帧 10.7 ms"))),
        _right(170, 198, 63),
        _box(202, 14, 240, 98, L("MIT Vocos-24kHz", "原版 MIT Vocos-24kHz"),
             (L("13.53M INT8 (13.04 MiB)", "13.53M INT8（13.04 MiB）"),
              L("predicts mag + phase → realfft", "预测幅度+相位 → realfft iSTFT"),
              L("CAM++ 0.9895 vs FP32", "对比 FP32 相似度 0.9895")), hi=True),
        _right(444, 472, 63),
        '<rect x="476" y="14" width="160" height="98" rx="8" ' + _RECT + '/>',
        '<polyline points="' + wave + '" fill="none" style="stroke:var(--accent)" '
        'stroke-width="2.0" stroke-linejoin="round"/>',
        '<text x="556" y="102" text-anchor="middle" font-size="10.5" fill="currentColor" '
        'fill-opacity="0.65">' + L("24,000 samples/sec", "24,000 采样点/秒") + '</text>',
        '</svg></div>',
    ])


def _svg_bytemap():
    """Proportional byte-map of shuotts_v3.0.bin (29.94 MiB = 31,395,036 B)."""
    # g2pO + EN PG2P = 4.64 MiB (15.5%), S3-v2 = 12.19 MiB (40.7%), Vocos = 13.04 MiB (43.6%), Header = 0.07 MiB
    return (
        '<div class="chart">'
        '<div style="display:flex;height:52px;border-radius:10px;overflow:hidden;border:1px solid var(--rule)">'
        '<div style="flex:464;background:#2d8a61;display:flex;flex-direction:column;justify-content:center;'
        'padding:0 10px;color:#fff;font-size:12px;font-weight:600;white-space:nowrap">'
        '<span>g2pO + EN</span><span style="font-size:10.5px;opacity:.85">4.64 MiB (15.5%)</span></div>'
        '<div style="flex:1219;background:#0b6e61;display:flex;flex-direction:column;justify-content:center;'
        'padding:0 12px;color:#fff;font-size:12.5px;font-weight:600;white-space:nowrap">'
        '<span>S3-v2 Harmonic-Sharp DiT</span><span style="font-size:10.5px;opacity:.85">12.19 MiB (40.7%) · 12.48M</span></div>'
        '<div style="flex:1304;background:#334155;display:flex;flex-direction:column;justify-content:center;'
        'padding:0 12px;color:#fff;font-size:12.5px;font-weight:600;white-space:nowrap">'
        '<span>MIT Vocos-24kHz</span><span style="font-size:10.5px;opacity:.85">13.04 MiB (43.6%) · 13.53M</span></div>'
        '</div>'
        '<p class="diff-note" style="margin-top:10px">'
        + L("Total file size: <b>31,395,036 bytes (29.94 MiB)</b> — 480 tensors aligned on 64-byte boundaries + "
            "3 embedded G2P tables. Add the <b>1.65 MiB</b> pure-Rust binary (or <b>986 KB</b> browser WASM) and "
            "you have the entire offline stack: <b>31.6 MiB total, 94.8% pure model</b>.",
            "单文件精确大小：<b>31,395,036 字节（29.94 MiB）</b>——包含 480 张 64 字节对齐张量 + 3 份内嵌读音表。"
            "加上 <b>1.65 MiB</b> 纯 Rust 可执行文件（或 <b>986 KB</b> 浏览器 WASM），整套离线栈仅 <b>31.6 MiB</b>，"
            "其中 <b>94.8% 都是纯模型本体</b>。")
        + '</p></div>'
    )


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
                 % ((px0 + px1) / 2.0, H - 6, esc(L("Training step (Colab Tesla T4, bs=16) — stepping stone that led us to MIT Vocos-24kHz",
                                                    "训练步数（Colab Tesla T4，bs=16）——正是这组实测让我们果断转向原版 MIT Vocos-24kHz"))))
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
        + L("ShuoTTS v3.0.0 · Single-File Pure-Rust Bilingual TTS · Apache-2.0 / 0 GPL",
            "ShuoTTS v3.0.0 · 单文件纯 Rust 中英双语语音合成 · Apache-2.0 / 零 GPL")
        + '</div>'
        '<h1 class="display">'
        + L("Studio bilingual speech in <em>one 29.9 MiB file</em>.",
            "把棚录级中英双语嗓子装进<em>一个 29.9 MiB 文件</em>。")
        + '</h1>'
        '<p class="lede">'
        + L("Mandarin, English, and sentences that mix them — <strong>one unified studio voice, zero cloud, "
            "zero Python, zero ONNX Runtime, zero external dictionaries</strong>. "
            "This seven-chapter visual guide explains from first principles how 28M parameters beat "
            "0.6B–1.9B speech LMs on Mandarin &amp; code-switching accuracy — at 39.5&times; real time on 1 CPU core "
            "and 6.0&times; inside Chrome WebAssembly.",
            "普通话、英文与句内中英混读——<strong>统一棚录音色、不连云端、零 Python、零 ONNX Runtime、零外挂词典</strong>。"
            "这份七章图解导览从第一性原理出发，深入浅出讲清：为什么 28M 单文件模型能在普通话与混读准确率上反超 "
            "0.6B–1.9B 语音大模型，同时在单核 CPU 跑出 39.5&times;、在 Chrome 浏览器 WASM 跑出 6.0&times; 实时。")
        + '</p>'
        + keynums([
            ("29.9", L("MiB single-file P8M2", "MiB 单文件全包"),
             L("31.6 MiB full stack (94.8% model, 0 dicts)", "全栈仅 31.6 MiB（94.8% 纯模型，零词典）"), "MiB"),
            ("0.99%", L("Mandarin CER (#1 of 12)", "普通话 CER（12 系统第 1）"),
             L("0.98% core · 2.71% CS (92.1% EN recall)", "核心 0.98% · 混读 2.71%（92.1% 英文召回）"), ""),
            ("39.5&times;", L("Speed on 1 CPU core", "单核 CPU 实时倍率"),
             L("6.0× Chrome WASM · 21–120× faster than T4 GPU", "浏览器 WASM 6.0× · 比 T4 大模型快 21–120×"), ""),
            ("11.6", L("ms zero-copy cold load", "ms 零拷贝冷加载"),
             L("63.8 MB 1-utt RSS · deterministic · 0 GPL", "单句 63.8 MB 内存 · 逐字节确定性 · 零 GPL"), "ms"),
        ])
        + '</div></div>'
    )

    steps = [
        (L("Stage 0: Deterministic Text Normaliser (Pure Rust)",
           "第 0 步：确定性文本规范化（纯 Rust）"),
         '<p>'
         + L("Computers cannot pronounce <span class=\"mono\">¥1,280</span> or <span class=\"mono\">2026-08-14</span> "
             "literally. Before any neural network runs, pure Rust deterministically expands numbers, currency, "
             "dates, ranges, and symbols into spoken words, then splits the sentence along script boundaries "
             "so Chinese and English spans never collide — and asserts zero out-of-vocabulary characters.",
             "计算机无法直接读出 <span class=\"mono\">¥1,280</span> 或 <span class=\"mono\">2026-08-14</span>。"
             "在任何神经网络启动之前，纯 Rust 引擎会确定性地把数字、金额、日期、区间与符号展开成口语词，再按中英文"
             "边界切段，并严格断言零未登录词（绝不静默丢字）。")
         + '</p>' + _svg_step_tn()),
        (L("Stage 1: Mainland Neural g2pO + Embedded EN PG2P (4.64 MiB inside the file)",
           "第 1 步：大陆神经前端 g2pO + 内嵌英文 PG2P（内嵌于单文件，4.64 MiB）"),
         '<p>'
         + L("In Chinese, one character can have multiple pronunciations depending on meaning: "
             "<b>你得</b> is <i>děi</i> (must), while <b>跑得快</b> is <i>de</i>. Instead of shipping hundreds of "
             "megabytes of <code>jieba</code> + <code>pypinyin</code> + BERT dictionaries, ShuoTTS v3.0 embeds a "
             "<b>1.99M INT8 4-layer RoPE Conformer (<code>g2pO</code>)</b> right inside the model file. It reads "
             "the whole sentence in <b>0.86 ms</b> and picks the exact Mainland reading.",
             "中文里同一个字在不同语境下读音截然不同：「<b>你得</b>」读 <i>děi</i>，「<b>跑得快</b>」读 <i>de</i>；"
             "「<b>称职</b>」读 <i>chèn</i>，「<b>名称</b>」读 <i>chēng</i>。ShuoTTS v3.0 彻底抛弃数百 MB 的 "
             "<code>jieba</code>/<code>pypinyin</code>/BERT 外挂，把一颗 <b>1.99M INT8 的 4 层 RoPE Conformer（<code>g2pO</code>）</b>"
             "直接塞进模型文件里，0.86 毫秒看懂整句上下文、精准挑出大陆普通话标准读音。")
         + '</p>' + _svg_step_g2po()),
        (L("Stage 2: 4-Step Harmonic-Sharp Flow-Matching DiT (12.19 MiB inside the file)",
           "第 2 步：4 步 Harmonic-Sharp 流匹配 DiT（内嵌于单文件，12.19 MiB）"),
         '<p>'
         + L("Now we have clean phonemes <i>and</i> the original Hanzi characters. A dual-stream encoder feeds a "
             "<b>Global RoPE Duration Predictor</b> that plans every syllable's exact frame length up front "
             "(making autoregressive stutter loops mathematically impossible). Then a 12.48M Transformer paints "
             "all 100-bin Mel frames in parallel in just <b>4 straight Euler steps</b> — starting from seeded "
             "noise so two runs agree byte for byte.",
             "拿到精准音素与原始汉字双流信号后，<b>全局 RoPE 时长预测器</b>先统筹全句节奏、锁死每个音节的精确帧数"
             "（从数学上杜绝自回归模型的复读与吞字）。接着 12.48M DiT 从带种子的高斯噪声出发，仅用 <b>4 步直线欧拉积分</b>"
             "并行绘出清晰的 100 维 Mel 声谱——同一输入跑两次，结果逐字节一致。")
         + '</p>' + _svg_step_flow()),
        (L("Stage 3: Official MIT Vocos-24kHz iSTFT (13.04 MiB inside the file)",
           "第 3 步：原版 MIT Vocos-24kHz 声码器（内嵌于单文件，13.04 MiB）"),
         '<p>'
         + L("Finally, a per-channel INT8 <b>Vocos-24kHz</b> ConvNeXt network converts those 93.75 Hz Mel frames "
             "into magnitude and phase spectra, and pure-Rust <code>realfft</code> inverse-STFT turns them into "
             "24,000 audio samples per second — crisp, warm, and artifact-free, running natively at <b>39.5&times;</b> "
             "on 1 CPU core or <b>6.0&times;</b> inside Chrome WebAssembly.",
             "最后，按通道对称量化的原版 MIT <b>Vocos-24kHz</b>（ConvNeXt 网络）把 93.75 Hz Mel 声谱映射为幅度谱与相位谱，"
             "经纯 Rust <code>realfft</code> 逆傅里叶变换还原为每秒 24,000 点的温润 24 kHz 波形——在单核 CPU 上跑出 "
             "<b>39.5&times;</b> 实时，编译成 986 KB WASM 在 Chrome 浏览器里也能跑出 <b>6.0&times;</b> 实时。")
         + '</p>' + _svg_step_vocos()),
    ]

    body = (
        '<section class="chapter">'
        '<h2 id="what">' + L("The big idea, in plain words", "用大白话讲清核心思路") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Most open-source TTS systems force an uncomfortable trade-off: either ship a fragile tiny model "
            "that hides <b>300 MiB – 3.8 GiB</b> of Python, PyTorch, BERT and GPL dictionaries behind a small "
            "checkpoint number, or deploy a <b>1B–2B autoregressive speech LM</b> that requires a GPU, loads in "
            "20 seconds, and still occasionally hallucinates on numbers and currency.",
            "绝大多数开源语音合成把开发者逼进两难：要么选「表面很轻」的小模型，背后却藏着 <b>300 MiB – 3.8 GiB</b> 的 "
            "Python、PyTorch、BERT 与 GPL 词典；要么上 <b>10 亿～20 亿参数的自回归语音大模型</b>，既吃 GPU 显存、"
            "冷启动动辄 20 秒，还会在复杂数字与金额上偶发复读幻觉。")
        + '</p>'
        '<p>'
        + L("<b>ShuoTTS v3.0.0</b> takes a third path: distill the studio expressiveness of a 1.9B teacher "
            "(<b>Qwen3-TTS-1.7B</b>) into <b>three compact INT8 neural engines</b> — a neural polyphone reader "
            "(<code>g2pO</code>), a 4-step non-autoregressive Flow-Matching painter (<code>S3-v2 Harmonic-Sharp</code>), "
            "and a studio vocoder (<code>Vocos-24kHz</code>) — and weld all three into <b>one 29.94 MiB zero-copy file</b> "
            "executed by pure Rust.",
            "<b>ShuoTTS v3.0.0</b> 走了第三条路：将 1.9B 强教师（<b>Qwen3-TTS-1.7B</b>）的棚录质感蒸馏进"
            "<b>三颗极度紧凑的 INT8 神经引擎</b>——神经多音字朗读员（<code>g2pO</code>）、4 步非自回归流匹配画家"
            "（<code>S3-v2 Harmonic-Sharp</code>）与原版棚录声码器（<code>Vocos-24kHz</code>）——全部焊进"
            "<b>单个 29.94 MiB 零拷贝文件</b>，由纯 Rust 直接驱动。")
        + '</p>'
        '</div>'
        + plain(L("Imagine replacing a 10-kilogram studio rack (Python + PyTorch + GPU + external dictionaries) "
                  "with a single pocket synthesizer: one 29.9 MiB cartridge, 11.6 ms power-on, zero internet, "
                  "and it speaks <span class=\"pin\">" + HERO_SENT + "</span> in one seamless breath.",
                  "打个比方：别人要扛一台 10 公斤的机柜（Python + PyTorch + GPU + 外挂词典），ShuoTTS v3.0.0 "
                  "把它浓缩成了一块 29.9 MiB 的口袋芯片——11.6 毫秒通电即用、不联网，一口气把 "
                  "<span class=\"pin\">" + HERO_SENT + "</span> 读得字正腔圆。"))
        + fig(L("ShuoTTS v3.0.0 vs Legacy v2.0.0 &amp; v1.2.1 — Executive Leap",
                "ShuoTTS v3.0.0 对比历史 v2.0.0 与 v1.2.1 核心跃迁"),
              pub_img("fig_v3_overview.png",
                      L("ShuoTTS v3.0.0 overview comparing full-stack disk, RSS, Mandarin CER, and 1-thread speed",
                        "ShuoTTS v3.0.0 全栈磁盘、峰值内存、普通话 CER 与单核速度总览")),
              L("Every generation pushed a hard wall down: v2.0.0 deleted Python/ONNX bloat; "
                "v3.0.0 replaced the entire acoustic stack inside one self-contained 29.94 MiB file, "
                "pushing Mandarin CER below 1% (#1 of 12 systems).",
                "每一代都在推倒一堵硬墙：v2.0.0 删掉了 Python/ONNX 运行时膨胀；v3.0.0 在单个 29.94 MiB "
                "自包含文件里重构整条声学链路，把普通话 CER 首次压进 1% 以内（12 系统第 1）。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="walk">' + L("One sentence, all the way through", "一句话，看穿四个环节") + '</h2>'
        '<p class="lead-in">'
        + L("Follow <span class=\"pin\">" + HERO_SENT + "</span> from raw UTF-8 bytes to 24,000 audio samples "
            "per second. Click through the four hand-offs — notice that <b>all three neural engines live inside "
            "the exact same 29.94 MiB file</b>.",
            "跟着 <span class=\"pin\">" + HERO_SENT + "</span> 从原始文本一路走到每秒 24,000 个采样点。"
            "点开下面四步——注意：<b>全部三颗神经网络都住在同一个 29.94 MiB 文件里，零外部词典</b>。")
        + '</p>'
        + stepper(steps, caption=L(
            "Four deterministic stages, one file, zero Python. Because every stage is pure Rust reading "
            "64-byte-aligned mmap weights, the exact same binary powers both the native CLI (39.5x) and "
            "the live Chrome WebAssembly Space (6.0x).",
            "四个确定性阶段、一个文件、零 Python。由于全程由纯 Rust 直接零拷贝映射 64 字节对齐权重，"
            "同一份模型文件同时驱动本地原生 CLI（39.5×）与 Chrome 浏览器 WebAssembly（6.0×）。"))
        + fig(L("Inside shuotts_v3.0.bin: One Binary, Four Zero-Dependency Targets",
                "shuotts_v3.0.bin 全景图：一个单文件，驱动四大零依赖平台"),
              pub_img("fig_architecture_v3.png",
                      L("ShuoTTS v3.0.0 single-file architecture and four deployment targets",
                        "ShuoTTS v3.0.0 单文件架构与四大零依赖部署目标")),
              L("Every number in this diagram is exact: 29.94 MiB model file (31,395,036 bytes) + 1.65 MiB native CLI "
                "= 31.6 MiB total stack (94.8% pure model). Compiled to wasm32 SIMD128, the engine itself is 986 KB.",
                "图中每个数字均为实测精确值：29.94 MiB 模型文件（31,395,036 字节）+ 1.65 MiB 原生 CLI = 全栈 31.6 MiB"
                "（94.8% 为纯模型本体）。编译为 wasm32 SIMD128 后，纯引擎体积仅 986 KB。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="chapters">' + L("Read this guide in six chapters", "分六章读透它") + '</h2>'
        '<p class="lead-in">'
        + L("Each chapter answers one concrete question — starting from intuition, then mechanism, then honest proof.",
            "每一章只回答一个核心问题：先给直觉，再拆机制，最后摆出可核验的硬证据。")
        + '</p>'
        '<div class="chapter-index">'
        '<a href="background.html"><span class="num">01</span><span><span class="t">'
        + L("Background: why bilingual edge TTS is hard", "背景：又小又准的双语语音难在哪") + '</span><span class="d">'
        + L("Polyphones, Mandarin tones, code-switching physics, and why autoregressive speech LMs hallucinate.",
            "多音字歧义、声调即词义、中英混读物理边界，以及为什么自回归语音大模型会幻觉。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '<a href="model.html"><span class="num">02</span><span><span class="t">'
        + L("Model: inside the 29.9 MiB P8M2 engine", "模型：拆开 29.9 MiB 单文件引擎")
        + '</span><span class="d">'
        + L("Byte-map anatomy, interactive 4-step Flow-Matching lab, Vocos iSTFT, INT8 tiles, and Rust WASM.",
            "逐字节解剖、3Blue1Brown 交互式 4 步流匹配实验室、Vocos 声码器、INT8 量化与纯 Rust WASM。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '<a href="training.html"><span class="num">03</span><span><span class="t">'
        + L("Training: how v3.0 was built — and what failed", "训练：v3.0 怎么练成——以及我们踩过的坑")
        + '</span><span class="d">'
        + L("Qwen3-TTS-1.7B loopback corpus, g2pO distillation, Harmonic-Sharp, 8→4 CFG distill, and 4 rejected dead ends.",
            "Qwen3-TTS-1.7B 回环黄金语料、g2pO 蒸馏、Harmonic-Sharp 消回声、8→4 步自蒸馏，以及 4 条诚实淘汰的弯路。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '<a href="benchmarks.html"><span class="num">04</span><span><span class="t">'
        + L("Benchmarks: 12 systems (Edge CPU vs 0.35B–1.9B GPU)", "评测：12 系统横评（端侧 CPU 对决 0.35B–1.9B GPU）")
        + '</span><span class="d">'
        + L("Public-400 visual scorecard, Pareto frontier, core vs front-end X-ray, stacked footprint, and honest trade-offs.",
            "Public-400 可视化成绩单、帕累托前沿、核心模型 vs 前端透视、堆积体积与客观取舍。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '<a href="journey.html"><span class="num">05</span><span><span class="t">'
        + L("Evolution: from Paradee-zh v1.0 to ShuoTTS v3.0", "演进：从 Paradee-zh v1.0 到 ShuoTTS v3.0")
        + '</span><span class="d">'
        + L("Three generations, seven deliveries, why we rebranded, and the iconic third-tone repair case study.",
            "三代架构跃迁、七次交付档案、为什么独立更名 ShuoTTS，以及经典的三声轮廓修复案例。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '<a href="limits.html"><span class="num">06</span><span><span class="t">'
        + L("Limits: honest boundaries, v3.1 backlog &amp; glossary", "边界：诚实短板、v3.1 打磨清单与术语表")
        + '</span><span class="d">'
        + L("Where 1B+ models still win, the UTMOS silence trap (r=+0.977), v3.1 roadmap, FAQ, and plain-English glossary.",
            "大模型仍领先的地方、UTMOS 静音陷阱（r=+0.977）、v3.1 听感打磨清单、排错与术语表。")
        + '</span></span><span class="arrow">&rarr;</span></a>'
        '</div></section>'

        '<section class="chapter">'
        '<h2 id="size">' + L("The hidden bloat illusion", "最容易被误读的「轻量」幻觉") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("When an open-source TTS announces a \"10 MB model\", check the actual install folder and RAM meter. "
            "In our own legacy <code>v1.2.1</code> (Python + ONNX), an 8.1 MiB weight file expanded into "
            "<b>374.7 MiB on disk</b> and <b>1,570 MB bilingual RAM</b> because <code>jieba</code>, "
            "<code>pypinyin</code>, <code>spaCy</code>, and ONNX Runtime dominated the process. "
            "Modern <code>0.35B–1.9B</code> models expand further to <b>2.5–6.5 GiB</b> and <b>8–14 GB RAM+VRAM</b>.",
            "每当你看到某个开源 TTS 宣称「仅 10 MB」，请顺手看一眼它的虚拟环境磁盘与进程内存。就连我们自己的历史 "
            "<code>v1.2.1</code>（Python + ONNX），8.1 MiB 权重文件也会膨胀成 <b>374.7 MiB 磁盘</b>与 <b>1,570 MB 双语内存</b>，"
            "因为 <code>jieba</code>、<code>pypinyin</code>、<code>spaCy</code> 与 ONNX Runtime 吃掉了 97.8% 的空间；"
            "而现代 <code>0.35B–1.9B</code> 大模型更需要 <b>2.5–6.5 GiB 磁盘</b>与 <b>8–14 GB 内存+显存</b>。")
        + '</p>'
        '<p>'
        + L("<b>ShuoTTS v3.0.0 flips that ratio upside down:</b> <b>94.8%</b> of its <b>31.6 MiB</b> full stack "
            "is pure neural model (<code>29.94 MiB</code> single file + <code>1.65 MiB</code> static binary, "
            "<code>0</code> external dictionaries), peaking at <b>63.8 MB RSS</b> for a single utterance.",
            "<b>ShuoTTS v3.0.0 把这个比例彻底倒转：</b>全栈 <b>31.6 MiB</b> 中高达 <b>94.8% 都是纯模型本体</b>"
            "（<code>29.94 MiB</code> 单文件 + <code>1.65 MiB</code> 原生二进制，<code>0</code> 外挂词典），"
            "单句合成峰值内存仅 <b>63.8 MB RSS</b>。")
        + '</p>'
        '</div>'
        + keynums([
            ("94.8%", L("Pure model share (v3.0)", "纯模型占比（v3.0）"),
             L("29.9 MiB model / 31.6 MiB total (vs 2.2% in v1.2.1)", "29.9 MiB 模型 / 31.6 MiB 全栈（对比 v1.2.1 仅 2.2%）"), ""),
            ("45–206&times;", L("Smaller full-stack disk", "全栈磁盘缩减倍数"),
             L("vs PyTorch/BERT edge & 0.35B–1.9B large models", "对比 PyTorch/BERT 端侧与 0.35B–1.9B 主流大模型"), ""),
            ("55–97&times;", L("Lower RAM + VRAM", "总内存+显存降低倍数"),
             L("63.8–147 MB vs 8.0–14.3 GB on large models", "63.8–147 MB 对比大模型的 8.0–14.3 GB"), ""),
            ("16.7", L("MiB Legacy v2.0 track", "MiB 历史超轻 v2.0 线"),
             L("kept for <20 MiB flash & 76.6× 1T speed", "保留用于 <20 MiB 闪存与 76.6× 极速场景"), "MiB"),
        ])
        + '</section>'
    )

    body = body + check([
        (L("What three neural engines live inside the single 29.94 MiB shuotts_v3.0.bin file?",
           "单个 29.94 MiB 的 shuotts_v3.0.bin 文件里装了哪三颗神经网络？"),
         L("1) Mainland neural front end g2pO (1.99M INT8 + 168 KB compounds + 2.40 MB EN PG2P), "
           "2) S3-v2 Harmonic-Sharp 4-step Flow-Matching DiT (12.48M INT8), and "
           "3) Official MIT Vocos-24kHz ConvNeXt-iSTFT vocoder (13.53M INT8).",
           "1）大陆普通话神经前端 g2pO（1.99M INT8 + 168 KB 多音词表 + 2.40 MB 英文 PG2P）；"
           "2）S3-v2 Harmonic-Sharp 4 步流匹配 DiT（12.48M INT8）；"
           "3）原版 MIT Vocos-24kHz ConvNeXt-iSTFT 声码器（13.53M INT8）。")),
        (L("Why can the exact same 29.94 MiB file run offline in Chrome with zero server?",
           "为什么同一份 29.94 MiB 模型文件无需后端就能直接在 Chrome 浏览器里跑？"),
         L("Because the inference engine is zero-dependency pure Rust with zero Python or ONNX Runtime — "
           "compiling the exact same crates to wasm32-unknown-unknown with SIMD128 produces a 986 KB .wasm "
           "module running at 6.0x real time inside a browser Web Worker.",
           "因为整套推理引擎是零依赖纯 Rust（不依赖 Python 或 ONNX Runtime），将同一套 crate 直接编译为 "
           "wasm32 SIMD128 即得到 986 KB 的 .wasm 模块，在浏览器 Web Worker 单核即可跑出 6.0× 实时。")),
        (L("Why does ShuoTTS v3.0.0 put 94.8% of its footprint into model weights while Python TTS stacks put only 2–45%?",
           "为什么 ShuoTTS v3.0.0 有 94.8% 体积是纯模型本体，而 Python TTS 往往只有 2–45%？"),
         L("Python stacks drag in hundreds of megabytes to gigabytes of PyTorch, ONNX Runtime, jieba, pypinyin, "
           "spaCy, BERT prosody models, and espeak-ng. ShuoTTS replaces all of them with a 1.65 MiB static Rust "
           "binary and an embedded 1.99M neural g2pO.",
           "Python 技术栈背着几百 MB 到数 GB 的 PyTorch、ONNX Runtime、jieba、pypinyin、spaCy、BERT 与 espeak-ng；"
           "ShuoTTS 用 1.65 MiB 纯 Rust 静态二进制与内嵌 1.99M 神经前端 g2pO 将它们彻底替代。")),
    ])

    return page_layout(body), hero


# ===========================================================================
# CHAPTER 1 — BACKGROUND (background.html)
# ===========================================================================
def page_background():
    reset_figs()
    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">' + L("Chapter 01 · First Principles", "第一章 · 第一性原理") + '</div>'
        '<h1>' + L("Why bilingual edge TTS is hard", "又小又准的双语语音，究竟难在哪") + '</h1>'
        '<p class="lede">'
        + L("Humans read aloud effortlessly, so text-to-speech looks like one step. Under the hood it is "
            "four distinct physics and linguistics puzzles — and mixing Mandarin with English inside one "
            "sentence makes every single one sharper.",
            "人类张嘴就能朗读，所以语音合成看起来好像只有一步。掀开盖子，它其实是四道截然不同的语言学与声学物理题——"
            "而一旦在一句话里混入普通话和英文，每一道题的难度都会瞬间拉满。")
        + '</p></div>'
    )

    body = (
        '<section class="chapter">'
        '<h2 id="reading">' + L("Puzzle 1: Writing is not pronunciation", "难题一：写出来的字，不等于读出来的音") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Give a naive speech model the string <span class=\"mono\">你得做个称职的母亲，订单 ¥1,280</span>. "
            "Two traps spring immediately before any audio wave is even imagined:",
            "把一句 <span class=\"mono\">你得做个称职的母亲，订单 ¥1,280</span> 交给朴素语音模型，"
            "还没开始合成波形，两道陷阱就已经触发：")
        + '</p>'
        '<ul>'
        '<li><b>' + L("Formatting trap (Text Normalisation): ", "格式陷阱（文本规范化）：") + '</b>'
        + L("<span class=\"mono\">¥1,280</span>, <span class=\"mono\">2026-08-14</span>, and "
            "<span class=\"mono\">36.5℃</span> have no phonetic spelling of their own. Skip deterministic "
            "normalisation and even a 350M neural model (<code>F5-TTS</code>) jumps from <b>1.54%</b> core error "
            "to <b>51.40%</b> error on numbers and symbols.",
            "<span class=\"mono\">¥1,280</span>、<span class=\"mono\">2026-08-14</span>、<span class=\"mono\">36.5℃</span> "
            "本身没有发音。如果跳过确定性规范化，哪怕 350M 参数的神经模型（<code>F5-TTS</code>），错误率也会从正文的 "
            "<b>1.54%</b> 飙升到数字格式句的 <b>51.40%</b>。")
        + '</li>'
        '<li><b>' + L("Polyphone trap (Context Disambiguation): ", "多音字陷阱（上下文消歧）：") + '</b>'
        + L("The character <b>得</b> is <i>děi</i> in <b>你得去</b> (must), <i>de</i> in <b>跑得快</b> (complement), "
            "and <i>dé</i> in <b>得到</b> (obtain). The character <b>称</b> is <i>chèn</i> in <b>称职</b> but "
            "<i>chēng</i> in <b>名称</b>. Old dictionary tools (<code>jieba</code> + <code>pypinyin</code>) guess "
            "locally and fail on hundreds of phrases — while costing 400+ MB of RAM. ShuoTTS v3.0 replaces them "
            "with a tiny <b>1.99M 4-layer RoPE Conformer (<code>g2pO</code>)</b> that reads the entire sentence.",
            "汉字「<b>得</b>」在「<b>你得去</b>」里读 <i>děi</i>、在「<b>跑得快</b>」里读 <i>de</i>、在「<b>得到</b>」里读 <i>dé</i>；"
            "「<b>称</b>」在「<b>称职</b>」里读 <i>chèn</i>、在「<b>名称</b>」里读 <i>chēng</i>。老式词典方案（<code>jieba</code> + "
            "<code>pypinyin</code>）只看局部词切分，既要吃掉 400+ MB 内存，又屡屡漏判。ShuoTTS v3.0 用一颗仅 "
            "<b>1.99M 的 4 层 RoPE Conformer（<code>g2pO</code>）</b>看完整句上下文，0.86 ms 一步消歧。")
        + '</li>'
        '</ul>'
        '</div>'
        + plain(L("Think of g2pO as a fast, tiny proofreader sitting right in front of the voice box: "
                  "it never paints audio — its only job is to hand the acoustic model the exact Mainland syllable "
                  "and tone every single time.",
                  "把 g2pO 想象成声带前面的一位高速校对员：它不负责发声，只负责在 0.86 毫秒内看懂整句话的意思，"
                  "把百分之百准确的大陆普通话音节和声调交给声学模型。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="tone">' + L("Puzzle 2: In Mandarin, pitch IS the word", "难题二：普通话里，音高不是装饰，音高就是词") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("English uses pitch for mood and emphasis: rise at the end for a question, push higher on a stressed "
            "word. Mandarin is fundamentally different: <i>mā</i> (妈 mother), <i>má</i> (麻 hemp), <i>mǎ</i> "
            "(马 horse), and <i>mà</i> (骂 scold) share the exact same consonant and vowel <span class=\"mono\">/ma/</span>. "
            "<b>Only the pitch curve separates four completely unrelated words.</b>",
            "英文用音高表达语气和重音：句尾上扬是疑问，高音是强调。普通话完全不同：<i>mā</i>（妈）、<i>má</i>（麻）、"
            "<i>mǎ</i>（马）、<i>mà</i>（骂）的声母韵母完全一样，都是 <span class=\"mono\">/ma/</span>。"
            "<b>把四个毫不相干的词分开的，只有那条音高曲线。</b>")
        + '</p>'
        '<p>'
        + L("That is why a Mandarin TTS can sound silky smooth in timbre and still say the wrong sentence — "
            "and why standard ASR word-error scores are blind to tone errors unless you inspect the pitch contour directly.",
            "所以普通话语音可以音色极好听、却把词说错；而普通语音识别打分（CER）往往会自动脑补纠偏，根本看不见声调错——"
            "除非你直接去测音频里的音高曲线。")
        + '</p>'
        '</div>'
        + fig(L("Four Mandarin tones on five relative pitch levels (Chao 55 / 35 / 214 / 51)",
                "普通话四个声调的五度相对音高曲线（55 / 35 / 214 / 51）"),
              '<div class="chart">' + tone_contour() + '</div>',
              L("Schematic textbook contours (no Hz axis: pitch height is relative to each speaker). "
                "Notice Tone 3 (214): it is the only tone that dips low before rising. If a model blurs that "
                "dip, listeners hear Tone 4 (51) instead — which was the exact bug our v1.2 tone fix cut from "
                "17.90% down to 5.79%.",
                "教科书五度标记示意图（无绝对 Hz 轴：音高高度因说话人而异）。注意三声（214）是唯一先降后升的调型——"
                "一旦模型把它抹平，耳朵就会听成下降的四声（51）。这正是我们在 v1.2 将三声误判率从 17.90% 砍到 5.79% 的核心原因。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="codemix">' + L("Puzzle 3: Two languages, one breath", "难题三：两种语言，共用一口气") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Real bilingual speakers do not stop, switch voices, and resume. They say "
            "<span class=\"pin\">" + MIXED + "</span> with one timbre, one rhythm, and zero audible seam. "
            "Beneath that effortless sentence sit three clashes:",
            "真实的双语使用者绝不会说到一半停下来换个人声，而是用同一个音色、同一口气自然说出 "
            "<span class=\"pin\">" + MIXED + "</span>。在这句看似平常的话背后，藏着三重底层冲突：")
        + '</p>'
        '</div>'
        + stepper([
            (L("1. Syllable-timed meets stress-timed rhythm", "1. 音节计时撞上重音计时"),
             '<p>' + L("Mandarin paces syllables fairly evenly; English stretches stressed syllables and squeezes "
                       "unstressed ones (<i>re-<b>VIEW</b></i>, <i><b>LA</b>-ten-cy</i>). One global duration "
                       "predictor must negotiate both rhythms seamlessly across the language boundary.",
                       "普通话每个音节时长相对均匀，而英文拉长重读音节、压缩弱读音节（<i>re-<b>VIEW</b></i>、"
                       "<i><b>LA</b>-ten-cy</i>）。同一个全局时长预测器必须在语言切换点上无缝衔接两种节奏。") + '</p>'),
            (L("2. One shared phoneme space — zero silent drops", "2. 统一音素空间——绝不静默吞词"),
             '<p>' + L("Both Mainland g2pO and embedded EN PG2P write into the exact same phoneme inventory, "
                       "and the runtime enforces <code>assert OOV == 0</code>. In naive pipelines, an unmapped "
                       "English symbol silently vanishes — the sentence plays with the English word missing.",
                       "大陆 g2pO 与内嵌英文 PG2P 写入同一份双语音素词表，且运行时强制断言 <code>OOV == 0</code>。"
                       "在粗糙管线里，表外英文符号会被悄无声息地丢弃——音频照常播完，只是英文词凭空消失。") + '</p>'),
            (L("3. One unified speaker identity (V7c)", "3. 同一套说话人声纹（V7c 自举单音色）"),
             '<p>' + L("Early experiments that spliced a Chinese speaker prompt with a different English speaker "
                       "created an audible 'channel jump' at every English word. ShuoTTS v3.0 solved this via "
                       "<b>same-voice self-bootstrapping (V7c)</b> from a single studio voice so timbre never snaps.",
                       "早期实验把中文真人参考音与另一个英文真人拼在一起，结果每次切英文都像换了麦克风。"
                       "ShuoTTS v3.0 通过<b>同声线自举（V7c）</b>锁定单一棚录声纹，跨语种切换毫无割裂感。") + '</p>'),
        ], caption=L("Why ShuoTTS v3.0.0 reaches 2.71% code-switch CER and 92.1% English-term recall — #1 across all 12 benchmarked systems.",
                     "这三点合力让 ShuoTTS v3.0.0 跑出 2.71% 混读 CER 与 92.1% 英文词召回——位列全部 12 个评测系统第 1。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="arvsflow">' + L("Puzzle 4: Why 1.9B speech LMs hallucinate — and why 4-step Flow Matching doesn't",
                                "难题四：为什么 19 亿参数语音大模型会幻觉，而 4 步流匹配不会？") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("In 2025–2026, giant autoregressive speech language models (<code>Qwen3-TTS</code>, <code>VoxCPM1.5</code>, "
            "<code>CosyVoice2</code>) achieved remarkable expressiveness and zero-shot voice cloning. "
            "Yet on our fixed Public-400 test set, <b>28M ShuoTTS v3.0.0 beat all five 0.35B–1.9B models on both "
            "Mandarin CER (0.99%) and Code-Switch CER (2.71%)</b>. Why?",
            "2025–2026 年，大参数自回归语音大模型（<code>Qwen3-TTS</code>、<code>VoxCPM1.5</code>、<code>CosyVoice2</code>）"
            "带来了惊艳的音色克隆与表现力。但在固定 400 句 Public-400 测试集上，<b>仅 28M 的 ShuoTTS v3.0.0 在普通话 CER"
            "（0.99%）与中英混读 CER（2.71%）上反超了全部五个 0.35B–1.9B 大模型</b>。根因在哪里？")
        + '</p>'
        '<p>'
        + L("An autoregressive LM predicts audio one tiny token at a time, using attention to guess where it is "
            "in the text. On dense numbers or currency, a momentary attention slip causes stutters or hallucinations "
            "(for example, reading <i>245 万元</i> as <i>两千四百五十元分分</i>). Worse, token-by-token decoding is "
            "inherently sequential — capping single-stream speed at <b>0.33–0.90&times; even on an NVIDIA T4 GPU</b>.",
            "自回归大模型每次只吐一个极短的音频 token，靠注意力机制边读边猜「我念到哪了」。遇到长数字或金额时，"
            "注意力只要一瞬漂移就会触发复读或幻觉（例如把「245 万元」读成「两千四百五十元分分」）。更要命的是，"
            "逐 token 生成天然串行——即便跑在 NVIDIA T4 GPU 上，单流速度也只有 <b>0.33–0.90&times;</b>。")
        + '</p>'
        '<p>'
        + L("<b>Non-autoregressive Flow Matching solves both at the architectural root:</b> an explicit duration "
            "predictor locks every syllable's exact frame count <i>before</i> sound generation begins, and 4 parallel "
            "DiT passes paint the entire spectrogram at once. Zero loops, zero skipped words, and <b>39.5&times; on 1 CPU core</b>.",
            "<b>非自回归流匹配从架构根上同时破掉这两关：</b>显式时长预测器在发声之前就把每个音节占几帧钉死，"
            "随后 4 次并行 DiT 前向同时绘出整张声谱图——物理上不可能死循环或漏词，单核 CPU 直接跑到 <b>39.5&times; 实时</b>。")
        + '</p>'
        '</div>'
        + fig(L("Rectified Flow vs Curved Diffusion &amp; Autoregressive LM vs Non-AR ShuoTTS v3.0.0",
                "整流流匹配 vs 弯曲扩散，以及自回归语音大模型 vs 非自回归 ShuoTTS v3.0.0"),
              pub_img("fig_flow_matching_explainer.png",
                      L("Visual explanation of 4-step Flow Matching, Harmonic-Sharp echo fix, and Non-AR vs Autoregressive LMs",
                        "4 步流匹配、Harmonic-Sharp 消回声与非自回归对比自回归大模型原理图")),
              L("The honest trade-off is just as clear: autoregressive 0.6B–1.9B models excel at zero-shot voice cloning, "
                "pure English WER (0.31–0.39% vs 0.78%), and emotional variety; ShuoTTS v3.0.0 trades cloning for "
                "rock-solid determinism, 29.9 MiB size, and 21–120x faster edge execution.",
                "硬币的另一面同样清晰：0.6B–1.9B 自回归大模型在零样本音色克隆、纯英文 WER（0.31–0.39% vs 0.78%）"
                "与情感表现力上占优；ShuoTTS v3.0.0 舍弃了克隆，换来了零幻觉确定性、29.9 MiB 单文件与快 21–120 倍的端侧速度。"))
        + '</section>'
    )

    body = body + check([
        (L("Why can an autoregressive 1.9B speech LM lose to a 28M non-AR model on Mandarin CER?",
           "为什么 19 亿参数的自回归语音大模型，在普通话 CER 上可能输给 28M 非自回归模型？"),
         L("Autoregressive LMs decode token-by-token without a hard duration lock, so attention slips on numbers "
           "and currency can produce stutters or repetitions. ShuoTTS v3.0.0 combines deterministic text normalisation, "
           "Mainland g2pO, and explicit Global RoPE duration + parallel 4-step Flow Matching, making loops impossible.",
           "自回归大模型逐 token 解码且无硬时长锁定，遇到数字金额时注意力偶发漂移会产生复读幻觉；ShuoTTS v3.0.0 "
           "通过确定性文本规范化 + 大陆 g2pO + 全局 RoPE 显式时长 + 并行 4 步流匹配，从架构上消除了循环幻觉。")),
        (L("Why are ASR-based CER scores nearly blind to Mandarin tone errors?",
           "为什么基于语音识别（ASR）的 CER 分数几乎看不见普通话声调错误？"),
         L("Because ASR uses strong language context to recover the intended character even when its pitch contour "
           "drifts (e.g. a flattened Tone 3 sounding like Tone 4). Measuring tone fidelity requires inspecting the "
           "acoustic pitch curve itself.",
           "因为 ASR 会利用上下文语言模型自动脑补出正确的汉字，哪怕声调曲线已经滑偏（如三声抹平成四声）。"
           "检验声调必须直接量音频里的基频曲线。")),
        (L("What goes wrong if you splice two different humans (one Chinese, one English) as a bilingual prompt?",
           "如果把一个中文真人和另一个英文真人的声音拼在一起当双语提示音，会发生什么？"),
         L("Code-switched sentences exhibit an audible 'voice/channel snap' whenever the language switches. "
           "ShuoTTS v3.0.0 avoided this via same-voice self-bootstrapping (V7c) from a single studio voice.",
           "句内中英混读会在每次切换英文词时出现明显的声道/换人割裂感。ShuoTTS v3.0.0 用同声线自举（V7c）锁定单一棚录声纹彻底解决。")),
    ])

    return page_layout(body, blob), ""


# ===========================================================================
# CHAPTER 2 — MODEL (model.html)
# ===========================================================================
def page_model():
    reset_figs()
    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">' + L("Chapter 02 · Inside the Engine", "第二章 · 拆开引擎") + '</div>'
        '<h1>' + L("Inside the 29.9 MiB P8M2 single file", "拆开 29.9 MiB 单文件引擎") + '</h1>'
        '<p class="lede">'
        + L("Open up <code>shuotts_v3.0.bin</code> byte by byte: three specialized neural modules, "
            "an interactive 4-step Flow-Matching lab you can step through yourself, per-channel INT8 "
            "quantization, and how one pure-Rust engine runs everywhere from M1 Pro to Chrome WebAssembly.",
            "逐字节剖开 <code>shuotts_v3.0.bin</code>：三颗各司其职的小模型、一个可以亲手步进的 3Blue1Brown "
            "交互式 4 步流匹配实验室、按通道 INT8 量化，以及纯 Rust 如何让同一份文件同时跑在本地 CPU 与 Chrome 浏览器。")
        + '</p></div>'
    )

    body = (
        '<section class="chapter">'
        '<h2 id="anatomy">' + L("1. Byte-map anatomy of shuotts_v3.0.bin", "1. 逐字节剖开 shuotts_v3.0.bin") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Instead of scattering Python scripts, ONNX graphs, 400k-entry phrase dictionaries, and GPL shared "
            "libraries across a filesystem, <b>P8M2</b> packs everything into one flat, 64-byte-aligned binary "
            "that the OS maps straight into memory via <code>mmap</code> in <b>11.6 ms</b>:",
            "与其在磁盘上散落一堆 Python 脚本、ONNX 图、41 万条多音字大词表与 GPL 动态库，<b>P8M2</b> 把全部资产"
            "封进一个 64 字节对齐的平坦二进制文件，操作系统通过 <code>mmap</code> 仅用 <b>11.6 毫秒</b>即可零拷贝挂入内存：")
        + '</p>'
        '</div>'
        + fig(L("Exact byte budget inside shuotts_v3.0.bin (29.94 MiB = 31,395,036 bytes)",
                "shuotts_v3.0.bin 精确字节预算（29.94 MiB = 31,395,036 字节）"),
              _svg_bytemap(),
              L("Notice the balanced three-way split: 15.5% for reading text accurately (g2pO + EN PG2P), "
                "40.7% for painting expressive 100-bin Mel spectrograms in 4 steps (S3-v2 DiT), and 43.6% "
                "for artifact-free 24 kHz audio synthesis (MIT Vocos-24kHz).",
                "看这个极度克制的三分比例：15.5% 用来精准读字（g2pO + 英文 PG2P），40.7% 用来 4 步速绘 100 维 Mel 声谱"
                "（S3-v2 DiT），43.6% 留给原版收敛的棚录声码器（MIT Vocos-24kHz）。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="g2po">' + L("2. Engine 1: Mainland Neural g2pO (1.99M, zero jieba/pypinyin)",
                            "2. 引擎一：大陆神经前端 g2pO（1.99M，彻底告别 jieba/pypinyin）") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Why did we replace 411,957-entry dictionary tables with a 1.99M neural network? Because dictionaries "
            "are brittle 'whack-a-mole' patches: they miss novel phrasing, drag hundreds of megabytes into RAM, "
            "and in Kokoro-derived pipelines injected 61,784 <code>jieba /</code> word-split markers that forced "
            "unnatural pauses mid-noun (like <i>加拿大｜魁北克省</i>).",
            "为什么要用一颗 1.99M 神经网络替代 41 万条词典？因为词典本质上是「打地鼠」：一遇新词就漏判、吃掉数百 MB 内存，"
            "而且沿袭 Kokoro 的 <code>jieba /</code> 切分在全库注入了 61,784 个硬停顿符，经常把完整专名切得支离破碎（例如把「加拿大｜魁北克省」生生断开）。")
        + '</p>'
        '<p>'
        + L("<b>Mainland <code>g2pO</code></b> is a <b>4-layer RoPE Conformer</b> (dim=160, 4 heads) with "
            "candidate-masked softmax over valid readings per character, fused with a compact <b>168 KB gzip</b> "
            "compound table and a <b>2.40 MB</b> embedded English PG2P lexicon. It strips Taiwanese variants "
            "(like <code>和=han4</code>), runs in <b>0.86 ms/sentence</b>, scores <b>97.34%</b> on CPP-test and "
            "<b>91.51%</b> on B1-gold, and hits <b>226/226 = 100.00%</b> exact parity between PyTorch and Rust.",
            "<b>大陆普通话 <code>g2pO</code></b> 是一颗 <b>4 层 RoPE Conformer</b>（dim=160，4 头），输出端仅对当前汉字的合法候选音"
            "做掩码 Softmax，再融合 <b>168 KB gzip</b> 多音词专属表与 <b>2.40 MB</b> 内嵌英文 PG2P。它剔除了台湾口音"
            "（如 <code>和=han4</code>），每句仅耗 <b>0.86 ms</b>，在 CPP-test 达 <b>97.34%</b>、B1 金标达 <b>91.51%</b>，"
            "且 PyTorch 与纯 Rust 实测 <b>226/226 = 100.00%</b> 逐字一致。")
        + '</p>'
        '</div>'
        + '</section>'

        '<section class="chapter">'
        '<h2 id="flowlab">' + L("3. Engine 2: Interactive 4-Step Flow-Matching Lab (12.48M DiT)",
                               "3. 引擎二：交互式 4 步流匹配实验室（12.48M DiT）") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Here is the core magic of ShuoTTS v3.0.0 — stripped of equations and shown visually like a "
            "3Blue1Brown animation. Suppose you want to turn pure random static <code>x₀</code> into a crisp "
            "100-bin Mel spectrogram <code>x₁</code>:",
            "这是 ShuoTTS v3.0.0 最迷人的核心——剥掉晦涩公式，用 3Blue1Brown 式的几何直觉看懂：怎样把一团纯随机雪花噪声 "
            "<code>x₀</code>，精准雕成一张清晰的 100 维 Mel 声谱图 <code>x₁</code>？")
        + '</p>'
        '<ul>'
        '<li><b>' + L("Step A — Dual-Stream Understanding &amp; Global RoPE Duration: ",
                      "第一步 · 双流语义编码 + 全局 RoPE 时长：") + '</b>'
        + L("The text encoder sees <b>both</b> the clean phonemes <i>and</i> a lightweight Hanzi semantic embedding "
            "(2,048 frequent characters, just 0.13 MB), then a 2-layer Global RoPE Self-Attention predictor reads "
            "the whole clause to decide natural phrase boundaries and exact frame counts.",
            "文本编码器同时看<b>洁净音素</b>与<b>汉字语义旁路</b>（2,048 个高频字，仅占 0.13 MB），再由 2 层全局 RoPE "
            "自注意力通览整句语法结构，一次性定好自然的呼吸停顿与每个音节的精确帧数。")
        + '</li>'
        '<li><b>' + L("Step B — Straight Optimal-Transport Velocity Field (4 Euler Jumps): ",
                      "第二步 · 直线最优传输速度场（4 次欧拉跳跃）：") + '</b>'
        + L("Instead of meandering along a curved 32-step diffusion trajectory, Rectified Flow trains the "
            "U-Net Conv-DiT to point straight from noise <code>x₀</code> toward target Mel <code>x₁</code>: "
            "<code>x(t + Δt) = x(t) + Δt · v_θ(x, t, c)</code>. After 8→4 step CFG=1.7 self-distillation, "
            "<b>just 4 straight jumps</b> reconstruct the full spectrogram.",
            "传统扩散模型沿着弯曲路径走 32～50 小步；整流流匹配（Rectified Flow）训练 U-Net Conv-DiT 直接预测从噪声 "
            "<code>x₀</code> 指向目标声谱 <code>x₁</code> 的直线速度矢量：<code>x(t + Δt) = x(t) + Δt · v_θ(x, t, c)</code>。"
            "经过 8→4 步 CFG=1.7 在轨自蒸馏后，<b>仅 4 次直线跳跃</b>就能一步到位。")
        + '</li>'
        '<li><b>' + L("Step C — Harmonic-Sharp Spectral Sculpting: ", "第三步 · Harmonic-Sharp 谐波锐化：") + '</b>'
        + L("Plain L2 MSE averages neighboring frequencies slightly, leaving a subtle hollow echo. Adding "
            "<code>t²</code>-weighted frequency and time-transient gradient loss restores razor-sharp horizontal "
            "harmonics — toggle <b>4-Step Harmonic-Sharp</b> vs <b>Plain MSE</b> below to see the difference!",
            "纯 L2 MSE 损失会轻微平均相邻频带，听起来略带空洞回声。叠加 <code>t²</code> 加权的频域梯度与时域瞬态梯度损失后，"
            "水平谐波条纹瞬间如刀刻般清晰——点击下方切换 <b>4 步 Harmonic-Sharp</b> 与 <b>普通 MSE</b> 亲眼看差别！")
        + '</li>'
        '</ul>'
        '</div>'
        + fig(L("Interactive Lab: Watch 4-Step Flow Matching Sculpt Noise into Crisp Harmonics",
                "交互实验室：亲眼看 4 步流匹配如何把噪声雕成清晰谐波"),
              '<div class="chart" data-chart="flowmatch"></div>',
              L("Click any time step <code>t = 0.00 … 1.00</code>, press <b>▶ Animate 4 steps</b>, or toggle "
                "<b>4-Step Harmonic-Sharp</b> vs <b>Plain MSE</b>. Notice how the syllable pause in the center is "
                "already locked at t=0.00 by the Global RoPE Duration predictor — no autoregressive loop is possible.",
                "点击任意时间步 <code>t = 0.00 … 1.00</code>、点击 <b>▶ 动画演示 4 步</b>，或切换 <b>4 步 Harmonic-Sharp</b> "
                "与 <b>普通 MSE</b>。注意正中间的词间停顿在 t=0.00 就已由全局 RoPE 时长锁死，彻底杜绝自回归复读。"),
              kicker=L("Interactive · 3Blue1Brown Lab", "交互实验室 · 3Blue1Brown 视角"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="vocos">' + L("4. Engine 3: Why Untouched MIT Vocos-24kHz Won",
                             "4. 引擎三：为什么最终锁定原版 MIT Vocos-24kHz？") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Turning a 93.75 Hz Mel spectrogram back into 24,000 samples per second is where most small TTS "
            "models sound metallic or buzzy. Traditional source-filter vocoders (like our legacy v1/v2) inject "
            "synthetic sine buzz; tiny time-domain upsamplers suffer high-frequency aliasing.",
            "把 93.75 Hz Mel 频谱还原成每秒 24,000 点波形，是大多数小模型暴露机械音与毛刺感的重灾区。"
            "传统源-滤波声码器（如历史 v1/v2）自带高频蜂鸣天花板；超小参数时域反卷积又容易产生高频混叠毛刺。")
        + '</p>'
        '<p>'
        + L("<b>Vocos-24kHz</b> (13.53M, MIT license) takes an extraordinarily clean mathematical shortcut: "
            "a compact stack of 1D ConvNeXt blocks predicts complex STFT magnitude and phase directly at frame "
            "rate (93.75 Hz), then lets an exact, zero-parameter <b>inverse FFT (<code>realfft</code>)</b> "
            "synthesize the time-domain waveform. No learned upsampling artifacts, no sine buzz — and quantized "
            "per-channel to INT8 (<b>13.04 MiB</b>) it preserves <b>CAM++ 0.9895</b> vs FP32 while running "
            "transpose-free in pure Rust at <b>152&times; RT</b> on 1 CPU core.",
            "<b>Vocos-24kHz</b>（13.53M，MIT 许可）走了一条极其优雅的数学捷径：几层 1D ConvNeXt 直接在帧率层（93.75 Hz）"
            "预测复数 STFT 的幅度与相位，然后交给零参数的精确<b>逆傅里叶变换（<code>realfft</code>）</b>合成波形——"
            "没有反卷积棋盘效应，没有正弦蜂鸣。按输出通道对称量化到 INT8（<b>13.04 MiB</b>）后，对比 FP32 仍保持 "
            "<b>CAM++ 0.9895</b>，在纯 Rust 里免转置复用缓冲跑出单核 <b>152&times; 实时</b>。")
        + '</p>'
        '</div>'
        + '</section>'

        '<section class="chapter">'
        '<h2 id="quant">' + L("5. One byte per weight — and byte-exact Rust parity",
                             "5. 每个权重一字节，且与 PyTorch 逐层对齐") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Training produces 32-bit floats (~112 MB for 28.00M parameters). ShuoTTS v3.0.0 applies "
            "<b>per-output-channel symmetric Weight-Only INT8</b> to every large matrix while keeping small "
            "LayerNorms, biases, and STFT Hann windows in FP16/FP32. Unlike dynamic activation quantization "
            "(which dropped Vocos SI-SDR to +10.2 dB), weight-only INT8 preserves <b>+21.54 dB</b> vs FP32 "
            "and shrinks the entire 3-model bundle to <b>29.94 MiB</b>.",
            "训练产物是 32 位浮点（28.00M 参数约 112 MB）。ShuoTTS v3.0.0 对所有大矩阵做<b>逐输出通道对称 Weight-Only INT8</b>，"
            "同时保留小偏置、LayerNorm 与 Hann 窗为 FP16/FP32。相比会把 Vocos 精度打崩到 +10.2 dB 的动态激活量化，"
            "纯权重量化保持 <b>+21.54 dB</b>，把整套三合一引擎稳稳压进 <b>29.94 MiB</b>。")
        + '</p>'
        '<p>'
        + L("Crucially, we verified the pure-Rust <code>P8M2</code> engine tensor-by-tensor against PyTorch INT8 "
            "with identical seeded noise: <b>100% exact integer duration match</b>, <code>mel_mae = 1e-6</code>, "
            "and <b>+80.99 to +95.01 dB SI-SDR</b> waveform identity across Mandarin, code-switching, and English.",
            "更关键的是，我们对纯 Rust <code>P8M2</code> 引擎与 PyTorch INT8 做了同噪声种子逐层对齐：三语时长 "
            "<b>100% 逐整数相等</b>、<code>mel_mae = 1e-6</code>、最终波形对齐高达 <b>+80.99 ~ +95.01 dB SI-SDR</b>。")
        + '</p>'
        '</div>'
        + fig(L("One weight: 32 bits (FP32) vs 8 bits (Per-Channel INT8 P8M2)",
                "一个权重：32 位（FP32）对比 8 位（按通道 INT8 P8M2）"),
              bit_tiles(),
              L("Weight-only quantization cuts file size and memory bandwidth ~3.7x while keeping runtime matrix "
                "accumulation in clean 32-bit float (macOS Accelerate BLAS, portable Rust matrixmultiply, or WASM SIMD128).",
                "纯权重量化把磁盘体积与内存带宽压低约 3.7 倍，同时运行时矩阵累加仍保持干净的 32 位浮点"
                "（支持 macOS Accelerate BLAS、跨平台纯 Rust matrixmultiply 与浏览器 WASM SIMD128）。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="runtime">' + L("6. One binary across Native CPU, C ABI, Python &amp; Chrome WASM",
                               "6. 同一份文件：横跨原生 CPU、C ABI、零依赖 Python 与浏览器 WASM") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Because the runtime is 100% zero-dependency Rust (<code>paradee-dsp</code>, <code>paradee-g2p</code>, "
            "<code>paradee-infer</code>, <code>shuotts</code> CLI, <code>paradee-ffi</code>, <code>shuotts-wasm</code>), "
            "it cold-loads <code>shuotts_v3.0.bin</code> in <b>11.6 ms</b> (1,678&times; faster than Qwen3-TTS-1.7B's "
            "19.47 s) and runs in <b>63.8 MB</b> single-utterance RSS (<b>147 MB</b> over a 400-utterance batch, "
            "thanks to reusable scratch buffers). The exact same Rust code compiles to a <b>986 KB WebAssembly SIMD128</b> "
            "engine running live in Chrome at <b>6.0&times; real time</b>.",
            "整套运行时由零外部依赖的纯 Rust Crate 组成，冷加载 <code>shuotts_v3.0.bin</code> 仅需 <b>11.6 ms</b>"
            "（比 Qwen3-TTS-1.7B 的 19.47 秒快 <b>1,678 倍</b>），凭借复用 <code>Scratch</code> 缓冲将单句峰值内存压在 "
            "<b>63.8 MB RSS</b>（400 句双语批仅 <b>147 MB</b>）。同一份 Rust 源码直接编译为 <b>986 KB WebAssembly SIMD128</b>，"
            "在 Chrome 浏览器单核实测 <b>6.0&times; 实时</b>。")
        + '</p>'
        '</div>'
        + fig(L("Deployment Frontier: Speed vs Total Memory &amp; Cold-Start Load Latency",
                "部署前沿：12 系统速度 vs 总内存（RAM+显存）与冷加载耗时"),
              pub_img("fig_speed_memory_frontier.png",
                      L("Deployment frontier comparing speed vs total memory and cold-start load time across 12 systems",
                        "12 系统单流速度 vs 总内存前沿与冷启加载耗时对比")),
              L("Left: ShuoTTS v3.0.0 (native CPU and Chrome WASM) and Legacy v2.0.0 sit alone in the upper-left "
                "Edge Real-Time Zone (<300 MB, >6–76x RT). Right: 11.6 ms zero-copy mmap load vs 2.7–23.3 s for "
                "PyTorch/GPU stacks.",
                "左图：ShuoTTS v3.0.0（原生 CPU 与浏览器 WASM）及历史 v2.0.0 独占左上角「端侧实时区」（<300 MB、6–76× 实时）。"
                "右图：11.6 ms 零拷贝 mmap 加载对比 Python/GPU 栈的 2.7–23.3 秒。"))
        + table(
            [L("Delivery Track", "交付线"), L("Architecture", "核心架构"), L("Full Stack", "全栈体积"),
             L("1-Utt / Batch RSS", "单句 / 批 RSS"), L("1T Speed", "单核速度")],
            [
                (["<b>★ ShuoTTS v3.0.0</b>",
                  L("g2pO + 4-step Harmonic-Sharp DiT + MIT Vocos (1 file)", "g2pO + 4 步流匹配 DiT + MIT Vocos（单文件）"),
                  "<b>31.6 MiB</b>", "<b>63.8 / 147 MB</b>", "<b>39.5&times;</b> CPU · 6.0&times; WASM"], "ours"),
                ([L("Legacy v2.0.0 (Rust 8M)", "历史 v2.0.0（纯 Rust 8M）"),
                  L("Kokoro-distilled 8M P8M1 + external PG2P dict", "Kokoro 蒸馏 8M P8M1 + 外置 PG2P 词库"),
                  "<b>16.7 MiB</b>", "<b>55.6 / 98 MB</b>", "<b>76.6&times;</b> (Acc) · 50.4&times; (Rust)"], ""),
                ([L("Legacy v1.2.1 (ONNX)", "历史 v1.2.1（ONNX）"),
                  L("Same 8M weights in opset-17 ONNX + Python front end", "同 8M 权重 ONNX + Python 前端"),
                  "374.7 MiB", "567 zh / 1,570 bi", "35.3&times; (1T) · 47.0&times; (2T)"], ""),
            ],
            numeric=(2, 3, 4),
        )
        + '</section>'
    )

    body = body + check([
        (L("Why does S3-v2 feed BOTH Hanzi characters AND clean phonemes into the encoder?",
           "为什么 S3-v2 要把「汉字」和「音素」双流同时送进编码器？"),
         L("Phonemes guarantee exact pronunciation (zero OOV), while the lightweight 2,048-char Hanzi stream "
           "gives the Global RoPE Duration predictor semantic syntax cues so it places natural pauses without "
           "relying on brittle jieba word splits.",
           "音素保证 100% 精准发音（零 OOV），而轻量的 2,048 高频汉字旁路为全局 RoPE 时长预测器提供语义语法线索，"
           "彻底摆脱脆弱的 jieba 切词停顿。")),
        (L("Why did we pick weight-only per-channel INT8 over dynamic activation INT8?",
           "为什么选用按通道 Weight-Only INT8，而不用动态激活 INT8？"),
         L("On Vocos-24kHz, dynamic activation quantization degraded SI-SDR to +10.20 dB and slowed CPU speed "
           "(60.4x); weight-only per-channel INT8 achieved +21.54 dB SI-SDR, CAM++ 0.9895, smaller size (13.04 MB), "
           "and 119–152x RT.",
           "在 Vocos-24kHz 上，动态激活量化会把 SI-SDR 打降到 +10.20 dB 且拖慢速度（60.4×）；按通道纯权重量化达到 "
           "+21.54 dB SI-SDR、CAM++ 0.9895、体积更小（13.04 MB）且快至 119–152× 实时。")),
        (L("What proves the pure-Rust engine runs the exact same math as PyTorch INT8?",
           "有什么证据说明纯 Rust 引擎跑出的数学结果和 PyTorch INT8 完全一致？"),
         L("Injecting identical noise into both engines yields 100% identical integer durations, mel MAE of 1e-6, "
           "and +80.99 to +95.01 dB SI-SDR waveform parity across Mandarin, code-switching, and English.",
           "注入相同随机种子后，两端预测的整数时长 100% 完全相等、Mel 误差 1e-6、最终三语波形对齐达 +80.99 ~ +95.01 dB SI-SDR。")),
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
        '<div class="eyebrow">' + L("Chapter 03 · How It Was Built", "第三章 · 训练与证伪") + '</div>'
        '<h1>' + L("How ShuoTTS v3.0 was trained — and what failed",
                   "ShuoTTS v3.0 怎么练出来的——以及我们淘汰的弯路") + '</h1>'
        '<p class="lede">'
        + L("Great engineering is half recipe and half knowing when to kill a dead end. "
            "Here is the exact five-step recipe that built ShuoTTS v3.0.0 — followed by the four "
            "tempting ideas we tested, measured, listened to, and honestly rejected.",
            "好的工程一半靠正确配方，一半靠敢于及时止损。这一章按顺序讲清 ShuoTTS v3.0.0 的五步训练配方，"
            "然后把四条看似诱人、实测后被耳朵和数据共同否决的弯路完整摊开。")
        + '</p></div>'
    )

    def _build_s1_fig():
        if not s1:
            return ""
        ds = s1["dataset"]
        return fig(
            L("Negative-result evidence: S1-VoxDistill 30k convergence curve (why we pivoted to MIT Vocos)",
              "负结果实证：S1-VoxDistill 30k 收敛曲线（为什么我们果断转向原版 MIT Vocos）"),
            _svg_s1_curve(s1),
            L("Even after 30,000 steps on %s real studio utterances (%.2f h AISHELL-3 + LibriTTS-R, Colab T4), "
              "inverting a 25 Hz black-box encoder with a 3M decoder hit a physical harmonic/aliasing wall "
              "(CAM++ 0.67–0.78). One blind listening check against untouched MIT Vocos-24kHz (CAM++ 0.9801) "
              "settled the architecture instantly." % (fmt_int(ds["cached_train_utts"]), ds["cached_train_hours"]),
              "即便在 %s 条真人棚录音频（%.2f 小时 AISHELL-3 + LibriTTS-R，Colab T4）上训满 30,000 步，"
              "拿 3M 小网络硬逆 25 Hz 黑盒编码器依然撞上了物理谐波与混叠天花板（CAM++ 0.67–0.78）。"
              "与原版 MIT Vocos-24kHz（CAM++ 0.9801）同页盲听一轮，架构立刻拍板。"
              % (fmt_int(ds["cached_train_utts"]), ds["cached_train_hours"])),
            kicker=L("Honest R&D Log · Colab T4", "诚实研发实录 · Colab T4"),
        )

    body = (
        '<section class="chapter">'
        '<h2 id="corpus">' + L("1. Strong teacher + automatic ASR loopback gate (S2)",
                              "1. 强教师 + 自动 ASR 回环质检语料（S2）") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("A distilled student inherits its teacher's ceiling. Legacy v1/v2 learned from Kokoro-82M, whose "
            "source-filter audio had a synthetic −80 dB dead-silent floor and high-frequency buzz. For "
            "<b>ShuoTTS v3.0.0</b>, we upgraded to Apache-2.0 <b>Qwen3-TTS-1.7B</b> — locked to a single "
            "self-bootstrapped studio speaker (<b><code>V7c_SelfBoot_L</code></b>) seeded from real AISHELL-3 "
            "studio recordings so natural room warmth (around −55 dB) replaced synthetic silence.",
            "蒸馏学生的上限由教师决定。历史 v1/v2 学的是 Kokoro-82M，自带 −80 dB 死寂底噪与高频蜂鸣。"
            "<b>ShuoTTS v3.0.0</b> 升级为 Apache-2.0 强教师 <b>Qwen3-TTS-1.7B</b>，并锁定由真实 AISHELL-3 "
            "棚录声纹同声线自举的单一双语音色（<b><code>V7c_SelfBoot_L</code></b>），把 −55 dB 的自然棚录呼吸感带进语料。")
        + '</p>'
        '<p>'
        + L("Because autoregressive teachers still make random mistakes on 3–5% of sentences, we built a strict "
            "<b>two-stage quality gate</b>: every sentence is pre-normalised before hitting the teacher, and "
            "every generated WAV must pass an automatic <b>Paraformer-zh + Whisper large-v3 + CAM++ loopback gate</b> "
            "(rejecting any stutter, dropped English term, dead-air gap, or voice drift). Out of 12,000 raw draws "
            "we retained <b>10,551 zero-hallucination golden utterances</b> (10,351 train / 200 val = <b>18.76 hours</b>, "
            "with <code>0</code> OOV and <code>0</code> alignment failures).",
            "由于自回归教师仍有 3–5% 随机失误率，我们设了两道硬闸：入教师前全部先过确定性文本规范化；"
            "每条生成的音频必须通过 <b>Paraformer-zh + Whisper large-v3 + CAM++ 自动回环门</b>（任何复读、吞掉英文词、"
            "超长死气或声纹漂移直接淘汰重滚）。12,000 句初生成最终精选 <b>10,551 条零幻觉黄金语料</b>（10,351 训练 / 200 验证，"
            "合计 <b>18.76 小时</b>，<code>0</code> OOV、<code>0</code> 对齐失败）。")
        + '</p>'
        '</div>'
        + fig(L("ShuoTTS v3.0.0 Loopback-Gated Golden Corpus (10,351 train utterances · 18.76 h)",
                "ShuoTTS v3.0.0 回环质检黄金语料（10,351 训练句 · 18.76 小时）"),
              '<div class="chart" data-chart="corpus"></div>',
              L("Balanced deliberately across four buckets: Mandarin long/core (3,699), Mandarin short phrases ≤7 chars "
                "(1,376 — fixing short-phrase clipping), dense code-switching (2,476 — 100% EN recall), and pure English (2,800). "
                "Zero overlap with Public-400 or Golden-34.",
                "刻意按四桶配比：普通话中长句（3,699）、≤7 字短句（1,376，专攻短句吞音）、高密中英混读（2,476，100% 英文词召回）"
                "与纯英文（2,800）。与 Public-400 及 34 金句严格零重叠。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="g2potrain">' + L("2. Teaching the eyes: Mainland g2pO distillation",
                                 "2. 先炼「眼睛」：大陆神经前端 g2pO 蒸馏") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("To permanently eliminate <code>jieba</code> and <code>pypinyin</code> without losing Mainland "
            "accuracy, we distilled Apache-2.0 <code>g2pW</code> plus 99,264 CPP polyphone sentences into a "
            "<b>1.99M 4-layer RoPE Conformer</b>. Two surgical Mainland cleanups made all the difference: "
            "(1) stripping Taiwanese reading priors like <code>和=han4</code>, and (2) restricting output heads "
            "to active modern polyphones while fusing a <b>168 KB gzip compound table</b>. Accuracy climbed "
            "from <b>80.50%</b> (raw CPP) → <b>88.42%</b> (distilled) → <b>91.51%</b> (B1-gold) and "
            "<b>97.34%</b> on CPP-test, passing <b>7/7</b> notorious edge cases (你得/称职/五班和阿齐/卡勒/勒紧).",
            "为了彻底砍掉 <code>jieba</code> 与 <code>pypinyin</code> 又不牺牲大陆普通话准确度，我们将 Apache-2.0 "
            "<code>g2pW</code> 与 99,264 句 CPP 多音字数据蒸馏进一颗 <b>1.99M 4 层 RoPE Conformer</b>，并做了两处关键纠偏："
            "（1）清除 <code>和=han4</code> 等台湾口音先验；（2）限定现代活跃多音字集合屏蔽康熙冷僻鬼音，融合 <b>168 KB gzip</b> "
            "多音词表。B1 金标准确率一路从 <b>80.50%</b> → <b>88.42%</b> → <b>91.51%</b>，CPP-test 达 <b>97.34%</b>，"
            "7 项老大难探针（你得/称职/五班和阿齐/卡勒/勒紧）全绿通过。")
        + '</p>'
        '</div>'
        + '</section>'

        '<section class="chapter">'
        '<h2 id="s3stages">' + L("3. Three-stage S3-v2 Flow-Matching recipe (20k → 4k → 2k)",
                                "3. 三阶段 S3-v2 流匹配炼成记（20k → 4k → 2k）") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Notice how cheap and surgical the training budget is — the entire v3.0 acoustic backbone converged "
            "on a single Colab Tesla T4 GPU for under ~12 compute units across three targeted phases:",
            "整颗 v3.0 声学主干的算力预算非常克制——在单张 Colab Tesla T4 上分三阶段精准发力，合计仅耗约 12 CU：")
        + '</p>'
        '</div>'
        + stepper([
            (L("Phase A: Dual-Stream Optimal-Transport Flow Matching (20,000 steps)",
               "阶段 A：双流最优传输流匹配底座（20,000 步）"),
             '<p>' + L("We upgraded from single-stream phonemes (<code>S3-v1</code>) to <b>dual-stream Hanzi + "
                       "clean phonemes</b> (scrubbing all 61,784 legacy <code>jieba /</code> tokens) with a 2-layer "
                       "Global RoPE Duration predictor and C-accelerated Monotonic Alignment Search (MAS). "
                       "On our 40-utterance four-bucket validation set, end-to-end synthesis Mel L1 dropped "
                       "<b>−10.5%</b> and code-switch CER plunged from <b>2.10% → 0.27%</b> (EN recall <b>96.7%</b>).",
                       "我们从纯音素单流（<code>S3-v1</code>）升级为<b>汉字 + 洁净音素双流</b>（彻底清除 61,784 个历史 "
                       "<code>jieba /</code> 假停顿），配合 2 层全局 RoPE 时长预测器与 C 加速单调对齐搜索（MAS）。"
                       "40 句四桶留出评测中，端到端合成 Mel L1 骤降 <b>−10.5%</b>，混读 CER 从 <b>2.10% 暴跌至 0.27%</b>"
                       "（英文词召回 <b>96.7%</b>）。") + '</p>'),
            (L("Phase B: Harmonic-Sharp Echo Removal (4,000 steps)",
               "阶段 B：Harmonic-Sharp 谐波锐化消回声（4,000 步）"),
             '<p>' + L("Blind listening caught a subtle hollow/metallic echo in plain MSE flow models. "
                       "Frame-by-frame forensics revealed why: L2 MSE smoothed frequency gradients by <b>−12.0%</b>, "
                       "time transients by <b>−22.7%</b>, and 45 Hz modulation by <b>−71%</b>. Fine-tuning only the "
                       "DiT decoder for 4,000 steps with <code>t²</code>-weighted frequency &amp; time gradient L1 "
                       "lifted harmonic <b>CPP to 0.1864</b> (beating even Vocos(GT) 0.1774) and <b>CAM++ to 0.8616</b>. "
                       "Ears confirmed immediately: warm, natural, zero hollow echo.",
                       "盲听抓到了普通 MSE 流模型残留的一丝空洞电音感。逐帧声谱取证锁定了物理根因：L2 MSE 让频域梯度损失 "
                       "<b>−12.0%</b>、时域瞬态损失 <b>−22.7%</b>、45 Hz 调制能量损失 <b>−71%</b>。只微调 DiT 解码器 4,000 步，"
                       "加入 <code>t²</code> 加权频域/时域梯度 L1 后，谐波清晰度 <b>CPP 飙升至 0.1864</b>（超越 Vocos(GT) "
                       "的 0.1774），<b>CAM++ 升至 0.8616</b>——人耳盲听立刻拍板：温润自然，回声消除。") + '</p>'),
            (L("Phase C: Exact On-Trajectory 8→4 Step CFG Self-Distillation (2,000 steps)",
               "阶段 C：精确在轨 8→4 步 CFG 自蒸馏（2,000 步）"),
             '<p>' + L("Using classifier-free guidance (<code>CFG=1.7</code>) at 8 steps required <b>16 forward passes</b> "
                       "(conditional + unconditional × 8). Because <code>sway_grid(8)[::2] == sway_grid(4)</code>, "
                       "we distilled two teacher CFG steps into each single student step directly on the teacher's "
                       "exact trajectory — cutting 16 passes down to <b>4 single passes</b> (Mel L1 vs 8-step teacher: "
                       "<b>0.2032 → 0.0479, −76.4%</b>). Blind listening confirmed 4-step Full INT8 matches 8-step FP32.",
                       "8 步带无分类器引导（<code>CFG=1.7</code>）需要跑 <b>16 次前向</b>（有条件 + 无条件 × 8）。"
                       "巧用 <code>sway_grid(8)[::2] == sway_grid(4)</code> 的网格对齐性质，我们在教师真实在轨状态上把每两步 CFG "
                       "压缩成学生一步单路前向——16 次前向直降至 <b>4 次单路前向</b>（对比 8 步教师 Mel L1 从 <b>0.2032 降到 0.0479，"
                       "−76.4%</b>）。盲听确认 4 步 Full INT8 与 8 步 FP32 听感一致。") + '</p>'),
        ], caption=L("Every phase solved one specific failure caught by ears and spectrograms — never blind hyperparameter tuning.",
                     "每一阶段都精准对应人耳与频谱图抓出的真实物理病灶，绝不盲目调参。"))
        + fig(L("ShuoTTS v3.0.0 training step budget by stage", "ShuoTTS v3.0.0 各训练阶段步数预算"),
              '<div class="chart" data-chart="stages"></div>',
              L("Only 32,000 total gradient steps across the entire v3.0 neural pipeline — because loopback-gated "
                "data, targeted spectral losses, and untouched MIT Vocos-24kHz did the heavy lifting.",
                "整套 v3.0 神经管线加起来只花了 32,000 个梯度步——因为回环精选黄金数据、直击物理病灶的频谱损失与原版收敛的 "
                "MIT Vocos-24kHz 承担了最重的基础功。"))
        + '</section>'

        '<section class="chapter">'
        '<h2 id="rejected">' + L("4. Honest negative results: four dead ends we killed with proof",
                                "4. 诚实负结果：四条被耳朵和数据共同否决的弯路") + '</h2>'
        '<div class="prose">'
        '<p>'
        + L("Most launch blogs hide every failed experiment. We document ours because knowing <i>why</i> an "
            "attractive shortcut fails saves months for anyone building compact speech models:",
            "多数模型发布文章只秀成功曲线。我们把四条实测失败的支线完整写出来，因为知道一条看似诱人的捷径「为什么行不通」，"
            "往往比成功配方更有价值：")
        + '</p>'
        '</div>'
        '<div class="grid two">'
        '<div class="card"><span class="tag">' + L("Rejected · Physics Wall", "已淘汰 · 物理不可辨识") + '</span><h4>'
        + L("1. 25 Hz latent → iSTFT (S1-v1 / v2)", "1. 25 Hz 潜向量直出 iSTFT（S1-v1 / v2）") + '</h4><p>'
        + L("At 25 Hz (40 ms/frame), one frame spans 8–10 female vocal cycles. Even with APNet2 anti-wrapping "
            "phase loss, phase error stayed deadlocked at <b>3.115 ≈ π</b> (random phase), smearing harmonics "
            "above 1.2 kHz into a double-voice chorus echo.",
            "25 Hz 下每帧长达 40 ms，横跨女声 8–10 个完整声带周期。哪怕叠满 APNet2 反缠绕相位损失，相位误差仍死锁在 "
            "<b>3.115 ≈ π</b>（等同随机相位），把 1.2 kHz 以上谐波糊成双人重音回声。")
        + '</p></div>'
        '<div class="card"><span class="tag">' + L("Rejected · Aliasing Buzz", "已淘汰 · 混叠毛刺天花板") + '</span><h4>'
        + L("2. 3M time-domain Snake decoder (S1-v3/v4/v5)", "2. 3M 时域 Snake 解码器（S1-v3/v4/v5）") + '</h4><p>'
        + L("Switching to time-domain Snake1d + SI-SDR lifted reconstruction from <b>−0.29 → +8.48 dB</b> and "
            "killed the chorus echo — yet forcing a 3M network to upsample 960&times; still left high-frequency "
            "aliasing buzz (CAM++ <b>0.777</b> vs MIT Vocos <b>0.9801</b>).",
            "改用时域 Snake1d + 相位锁相把 SI-SDR 从 <b>−0.29 拉升到 +8.48 dB</b>、显著缓解了回声，但强压 3M 网络做 "
            "960 倍上采样仍存在高频混叠毛刺（CAM++ <b>0.777</b> 对比 MIT Vocos <b>0.9801</b>）。")
        + '</p></div>'
        '<div class="card"><span class="tag">' + L("Rejected · Blind Listening", "已淘汰 · 盲听一票否决") + '</span><h4>'
        + L("3. Pruned Vocos-7.23M (Option B)", "3. 结构化剪枝 Vocos-7.23M（方案 B）") + '</h4><p>'
        + L("Saved 6 MB (7.00 MB INT8, 186&times; RT) and passed every automated metric (CAM++ 0.9833) — "
            "but human blind listening immediately caught severe metallic ringing caused by phase-L1 competing "
            "with GAN discriminators. Killed on the spot.",
            "虽然省了 6 MB（7.00 MB INT8、186× 实时）且客观指标全绿（CAM++ 0.9833），但人耳盲听立刻检出严重金属电音叠声泛音——"
            "相位 L1 与 GAN 判别器对抗撕裂了基频脉冲。果断一票否决。")
        + '</p></div>'
        '<div class="card"><span class="tag">' + L("Rejected · Harmonic Blur", "已淘汰 · 谐波糊化") + '</span><h4>'
        + L("4. Fine-tuning Vocos on stochastic S3 Mel", "4. 拿随机 S3-Mel 联调 Vocos-v2") + '</h4><p>'
        + L("Co-adapting Vocos on stochastic Flow-Matching Mel against ground-truth WAVs blurred fine harmonics "
            "(<b>CPP 0.1785 → 0.1494</b>, <b>CAM++ 0.8544 → 0.8359</b>) because tiny F0 timing jitter smeared "
            "spectral targets. Locking untouched MIT Vocos + sharpening Mel directly won decisively.",
            "把随机流匹配生成的 Mel 喂给 Vocos 对齐真值波形微调，反而因微小 F0 相位抖动系统性糊掉了谐波"
            "（<b>CPP 0.1785 → 0.1494</b>，<b>CAM++ 0.8544 → 0.8359</b>）。永久锁定原版 MIT Vocos、直接在 Mel 域锐化大获全胜。")
        + '</p></div>'
        '</div>'
        + _build_s1_fig()
        + '</section>'

        '<section class="chapter">'
        '<h2 id="gates">' + L("5. Five release gates — nothing ships on vibes", "5. 五道硬验收门——绝不凭感觉发版") + '</h2>'
        + table([L("Gate", "验收门"), L("Verified v3.0.0 Result", "v3.0.0 实测通过结果")], [
            ([L("1. Single-file budget &amp; 0 GPL", "1. 单文件体积与零 GPL"),
              L("<code>shuotts_v3.0.bin</code> = <b>29.94 MiB</b>; full stack = <b>31.6 MiB</b>; 0 external dicts, 0 GPL",
                "<code>shuotts_v3.0.bin</code> = <b>29.94 MiB</b>；全栈 = <b>31.6 MiB</b>；零外挂词典、零 GPL")], "ours"),
            ([L("2. PyTorch INT8 ↔ Rust parity", "2. PyTorch INT8 ↔ 纯 Rust 对齐"),
              L("100% exact integer durations, <code>mel_mae = 1e-6</code>, <b>+80.99..+95.01 dB SI-SDR</b>",
                "整数时长 100% 完全一致、<code>mel_mae = 1e-6</code>、波形 <b>+80.99..+95.01 dB SI-SDR</b>")], "ours"),
            ([L("3. Bilingual G2P parity (434 utts)", "3. 双语前端一致性（434 句）"),
              L("Mandarin <b>226/226 = 100.00%</b> exact character parity in <b>0.86 ms/sentence</b>",
                "中文 <b>226/226 = 100.00%</b> 逐字一致，每句仅 <b>0.86 ms</b>")], "ours"),
            ([L("4. Golden-34 + Public-400 idle bench", "4. 34 金句 + Public-400 空载评测"),
              L("Golden-34 CER <b>1.12%</b> (−82% vs v2.0); Public-400 zh <b>0.99%</b> (#1/12), cs <b>2.71%</b> (#1/12), <b>39.5&times;</b> 1T",
                "34 金句 CER <b>1.12%</b>（比 v2.0 降 82%）；Public-400 普通话 <b>0.99%</b>、混读 <b>2.71%</b>（均第 1），单核 <b>39.5&times;</b>")], "ours"),
            ([L("5. Blind human listening &amp; browser WASM", "5. 盲听签收 + 浏览器 WASM 实测"),
              L("4-step Full INT8 matched 8-step FP32; Chrome WASM SIMD128 verified at <b>6.02&times; RT</b>",
                "盲听确认 4 步 Full INT8 与 8 步 FP32 听感一致；Chrome WASM SIMD128 实测 <b>6.02&times; 实时</b>")], "ours"),
        ])
        + '</section>'
    )

    body = body + check([
        (L("Why did we run every Qwen3-TTS-1.7B teacher utterance through an automatic ASR loopback gate?",
           "为什么要把 Qwen3-TTS-1.7B 教师合成的每条语料都过一遍自动 ASR 回环门？"),
         L("Autoregressive speech LMs still suffer 3–5% random stutters, dead air, or dropped technical words. "
           "Filtering 12,000 raw draws down to 10,551 clean utterances prevented teacher hallucinations from ever "
           "entering the student's training distribution.",
           "自回归语音大模型仍有 3–5% 的随机复读、长死气或吞词。把 12,000 句初生成严格筛到 10,551 条零幻觉黄金料，"
           "从源头杜绝把教师幻觉教给学生。")),
        (L("Pruned Vocos-7.23M passed CAM++ (0.9833) and saved 6 MB. Why was it still rejected?",
           "剪枝版 Vocos-7.23M 过了 CAM++（0.9833）还省了 6 MB，为什么仍然被淘汰？"),
         L("Human blind listening immediately detected metallic ringing from phase-L1 competing with GAN "
           "discriminators. Objective proxies never override ears — so we locked untouched MIT Vocos-24kHz INT8.",
           "人耳盲听立刻听出了相位 L1 与 GAN 判别器对抗引发的金属电音叠声泛音。客观代理指标永远不能凌驾于耳朵之上，因此永久锁定原版 MIT Vocos-24kHz INT8。")),
        (L("How did 8→4 step CFG self-distillation cut compute by 4x without losing quality?",
           "8→4 步 CFG 自蒸馏怎么做到算力降 4 倍而不掉音质？"),
         L("It exploited sway_grid(8)[::2] == sway_grid(4) to match two guided teacher steps (4 passes) with one "
           "unguided student step (1 pass) directly on the teacher's exact trajectory, shrinking Mel L1 error by 76.4%.",
           "它巧用 sway_grid(8)[::2] == sway_grid(4) 的网格对齐，在教师精确在轨状态下用学生 1 次单路前向对齐教师 2 步 CFG（4 次前向），将 Mel L1 误差压缩 76.4%。")),
    ])

    return page_layout(body, blob), ""
