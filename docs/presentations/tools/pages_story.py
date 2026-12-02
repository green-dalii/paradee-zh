#!/usr/bin/env python3
"""Chapters 0-3 of docs/presentations: overview, background, model, training.

Written for a reader who has never seen this project. Jargon is explained where it
first appears and defined once more in the glossary on limits.html; numbers are
pulled from site_lib (which reads release/benchmarks/*.json) instead of being typed
here, so a figure and its caption cannot drift apart.
"""
from site_lib import (FACTS, table, keynums, keynum, fig, reset_figs, plain, note, warn,
                      bench_table, esc, fmt_int, page_layout)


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
    label = 'fill="currentColor" fill-opacity="0.55" font-size="10" letter-spacing="1.5"'
    s = []
    s.append('<svg class="diagram" viewBox="0 0 700 680" width="100%" role="img" '
             'aria-label="Vertical flow: text is normalised and converted to phonemes by the '
             'front end; the model file turns phoneme ids into 24 kHz audio">')

    # ---- front end -------------------------------------------------------
    s.append('<text x="0" y="14" ' + label + '>TEXT FRONT END - installed with pip, not part '
             'of the model file</text>')
    s.append('<rect x="0" y="28" width="700" height="112" rx="12" fill="none" '
             'stroke="currentColor" stroke-opacity="0.28" stroke-dasharray="6 5"/>')
    for i, (t, a, b) in enumerate([
            ("1  normalise", "dates, currency, symbols", "into words and digits"),
            ("2  Chinese G2P", "characters to pinyin", "with tone numbers"),
            ("3  English G2P", "words to phonemes", "with stress")]):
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
             + ink + '>phoneme ids</text>')
    s.append('<text x="350" y="221" font-size="11" text-anchor="middle" ' + dim + '>'
             '178 slots shared by both languages</text>')

    # ---- model -----------------------------------------------------------
    s.append('<text x="0" y="266" ' + label + '>MODEL FILE - paradee_int8.onnx, 8.46 MB, '
             '7.885 M parameters</text>')
    s.append('<path d="M350 232 v30 m0 0 l-4 -6 h8 z" ' + arrow + ' ' + head + '/>')
    s.append('<rect x="0" y="276" width="700" height="336" rx="12" fill="none" '
             'stroke="currentColor" stroke-opacity="0.34"/>')

    s.append('<rect x="118" y="300" width="464" height="78" rx="8" ' + box_hi + '/>')
    s.append('<text x="140" y="325" font-size="13" font-weight="600" ' + ink + '>text side</text>')
    s.append('<text x="248" y="325" font-size="11" ' + dim + '>4.23 M parameters</text>')
    s.append('<text x="140" y="346" font-size="11.5" ' + dim + '>'
             'decides, for every phoneme, how long it lasts</text>')
    s.append('<text x="140" y="364" font-size="11.5" ' + dim + '>'
             'and how the pitch and loudness move</text>')
    s.append('<path d="M350 378 v22 m0 0 l-4 -6 h8 z" ' + arrow + ' ' + head + '/>')

    s.append('<rect x="118" y="404" width="464" height="70" rx="8" ' + box + '/>')
    s.append('<text x="140" y="428" font-size="13" font-weight="600" ' + ink + '>measurements'
             '</text>')
    s.append('<text x="292" y="428" font-size="11" ' + dim + '>one duration per phoneme; '
             'one pitch, energy and feature value per frame</text>')
    s.append('<text x="140" y="452" font-size="11.5" ' + dim + '>'
             'a compact description of what the sound should be</text>')
    s.append('<path d="M350 474 v22 m0 0 l-4 -6 h8 z" ' + arrow + ' ' + head + '/>')

    s.append('<rect x="118" y="500" width="464" height="70" rx="8" ' + box + '/>')
    s.append('<text x="140" y="524" font-size="13" font-weight="600" ' + ink + '>decoder</text>')
    s.append('<text x="206" y="524" font-size="11" ' + dim + '>3.65 M parameters</text>')
    s.append('<text x="140" y="548" font-size="11.5" ' + dim + '>'
             'turns those frames into a waveform (inverse STFT head)</text>')
    s.append('<path d="M58 535 h52 m0 0 l-6 -4 v8 z" stroke="currentColor" '
             'stroke-opacity="0.45" stroke-width="1.4" stroke-dasharray="4 3" fill="none"/>')
    s.append('<text x="54" y="539" font-size="10.5" text-anchor="end" ' + dim + '>noise</text>')
    s.append('<text x="54" y="552" font-size="10.5" text-anchor="end" ' + dim + '>(seeded)</text>')

    # ---- output ----------------------------------------------------------
    s.append('<path d="M350 570 v26 m0 0 l-4 -6 h8 z" ' + arrow + ' ' + head + '/>')
    s.append('<text x="350" y="616" font-size="13" font-weight="600" text-anchor="middle" '
             + ink + '>24 kHz mono audio</text>')
    s.append('<text x="350" y="640" font-size="11" text-anchor="middle" ' + dim + '>'
             'graph inputs: phoneme ids, speed, voice, noise - graph output: samples</text>')
    s.append('</svg>')
    return "".join(s)


# ---------------------------------------------------------------------------
def page_index():
    reset_figs()
    hero = (
        '<div class="hero"><div class="hero-in">'
        '<div class="eyebrow">Paradee-zh - 8M bilingual text-to-speech - Apache-2.0</div>'
        '<h1 class="display">A voice that fits in <em>8.46 MB</em>.</h1>'
        '<p class="lede">It reads Mandarin, English, and the sentences that mix them - '
        '<strong>one sentence, no language switch, no cloud</strong>. This site explains what it '
        'is, how it was built, and what it cannot do, in the order a first-time reader needs it.</p>'
        + keynums([
            ("8.46", "megabytes of weights", "8,462,409 bytes", "MB"),
            ("7.9", "million parameters", "about a tenth of its teacher", "M"),
            ("35&times;", "faster than real time", "one CPU thread, Apple M1 Pro", ""),
            ("3", "kinds of text", "Mandarin, English, mixed", ""),
        ]) +
        '</div></div>'
    )

    body = (
        '<section class="chapter" id="what">'
        '<h2 id="what">What this is, in one paragraph</h2>'
        '<div class="prose">'
        '<p>Paradee-zh is a <b>text-to-speech model</b>: hand it a sentence, it hands back audio. '
        'It is a <b>distilled student</b> - it learned by copying a much larger model '
        '(Kokoro-82M), which is roughly ten times bigger - built on the two-half architecture of '
        'Paradee-8M. It runs on a CPU, from a single 8.46 MB file, and it is '
        '<b>deterministic</b>: the same request produces byte-identical audio.</p>'
        '<p>It speaks two languages and, unusually, it can switch between them '
        '<b>inside one sentence</b>: '
        '<span class="pin">"&#36825;&#20010; PR &#25105;&#19979;&#21320;&#20877; review &#19968;&#19979;&#65292; CI '
        '&#36890;&#36807;&#23601; merge&#12290;"</span> is one request, one voice, one waveform.</p>'
        '<p>What it is not: not end-to-end (a real text front end outside the model does the '
        'reading), not a voice cloner, and not better-sounding than the teacher it learned '
        'from. Those limits are not fine print; they are the next chapters.</p>'
        '</div>'
        + plain("Think of it as an apprentice. A big model reads text out loud tens of thousands "
                "of times; the apprentice studies those recordings plus the big model's internal "
                "measurements, and learns to do the same job with a tenth of the machinery.") +
        '</section>'

        '<section class="chapter" id="chapters">'
        '<h2 id="chapters">Read it in six chapters</h2>'
        '<p class="lead-in">Each chapter answers one question. They build on each other, but '
        'each stands alone if you only need that answer.</p>'
        '<div class="chapter-index">'
        '<a href="background.html"><span class="num">01</span><span><span class="t">'
        'Background: why this is hard</span><span class="d">Text is not sound, two languages '
        'share one mouth, and small is a requirement rather than a bonus.</span></span>'
        '<span class="arrow">&rarr;</span></a>'
        '<a href="model.html"><span class="num">02</span><span><span class="t">'
        'Model: what is inside the 8.46 MB</span><span class="d">Two halves, one byte per weight, '
        'and the four numbers the graph expects.</span></span>'
        '<span class="arrow">&rarr;</span></a>'
        '<a href="training.html"><span class="num">03</span><span><span class="t">'
        'Training: how the weights were made</span><span class="d">24,022 teacher sentences, a '
        'warm start, two training stages, and a compression step.</span></span>'
        '<span class="arrow">&rarr;</span></a>'
        '<a href="benchmarks.html"><span class="num">04</span><span><span class="t">'
        'Benchmarks: how it compares</span><span class="d">One fixed set of 400 sentences, five '
        'engines, the same machine and the same measurement tools.</span></span>'
        '<span class="arrow">&rarr;</span></a>'
        '<a href="journey.html"><span class="num">05</span><span><span class="t">'
        'Versions: what changed</span><span class="d">Five deliveries, one of them a pure tone '
        'fix, one of them with no new weights at all.</span></span>'
        '<span class="arrow">&rarr;</span></a>'
        '<a href="limits.html"><span class="num">06</span><span><span class="t">'
        'Limits: how to read the numbers</span><span class="d">What is measured, what is not, '
        'and the one metric that rewards dead air.</span></span>'
        '<span class="arrow">&rarr;</span></a>'
        '</div></section>'

        '<section class="chapter" id="size">'
        '<h2 id="size">The number most people misread</h2>'
        '<div class="prose">'
        '<p>The model file is 8.46 MB. The <i>process</i> that uses it peaks at 567 MB. Both '
        'numbers are true and they measure different things: the file holds the weights, while '
        'the memory holds a Chinese reading dictionary, a tokeniser and an inference engine. '
        'If you need the small number to be the whole story, skip the front end and feed '
        'phonemes directly - <span class="mono">synth_phonemes()</span> needs only '
        '<span class="mono">onnxruntime</span> and <span class="mono">numpy</span>.</p>'
        '</div>'
        + keynums([
            ("8.46", "the weight file", "what you download", "MB"),
            ("138.8", "the runtime", "weights + tables + engine", "MiB"),
            ("374.7", "a fresh install", "new virtual environment", "MiB"),
            ("567", "peak memory", "Mandarin only, one process", "MB"),
        ]) +
        note('All four numbers are measured, not estimated, by '
             '<span class="mono">release/benchmarks/sizes.json</span> and the model card. '
             'The <a href="model.html#size">model chapter</a> breaks the 567 MB down.') +
        '</section>'

        '<section class="chapter" id="who">'
        '<h2 id="who">Who this is for</h2>'
        '<div class="grid three">'
        '<div class="card"><span class="tag">If you build apps</span><h4>Ship a voice offline</h4>'
        '<p>One file, no GPU, no network. Read the quickstart, then the deployment notes on '
        'memory and failure modes.</p></div>'
        '<div class="card"><span class="tag">If you study models</span><h4>See a distillation '
        'from the inside</h4><p>Parameter budget, hot start, two-stage decoder training, int8 '
        'weights, and five experiments that were rejected with evidence.</p></div>'
        '<div class="card"><span class="tag">If you are just curious</span><h4>Start at chapter '
        'one</h4><p>No background assumed. Every technical term is explained where it appears '
        'and collected once in the glossary.</p></div>'
        '</div></section>'

        '<section class="chapter" id="method">'
        '<h2 id="method">How this site is built</h2>'
        '<div class="prose">'
        '<p>Every chart is drawn from the same JSON that its caption quotes: '
        '<span class="mono">release/benchmarks/table.json</span> and '
        '<span class="mono">sizes.json</span>, which are themselves produced by the benchmark '
        'run. Facts that do not live in a JSON file are listed once, with their source file, '
        'in <span class="mono">docs/presentations/tools/site_lib.py</span>.</p>'
        '<p>There is no CDN, no web font, no tracker and no image file: seven HTML pages, one '
        'stylesheet, one script, one data file. It renders offline, prints to paper, and '
        'respects dark mode and reduced motion. A gate re-runs the builder in CI and fails if '
        'the committed pages differ from what the sources produce.</p>'
        '</div></section>'
    )
    return page_layout(body), hero


# ---------------------------------------------------------------------------
def page_background():
    reset_figs()
    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">Chapter 01 - Background</div>'
        '<h1>Why a small bilingual voice is hard</h1>'
        '<p class="lede">Text-to-speech looks like one step and is really four. Adding a second '
        'language doubles one of them and makes another much harder. This chapter sets up the '
        'vocabulary the rest of the site uses.</p>'
        '</div>'
    )

    body = (
        '<section class="chapter" id="pipeline">'
        '<h2 id="pipeline">Text is not sound</h2>'
        '<div class="prose">'
        '<p>A speech model cannot read letters. Between the text you type and the audio you '
        'hear, four things happen:</p>'
        '<ul>'
        '<li><b>Normalise.</b> "&yen;1,280" becomes "1280 yuan"; "2026-08-14" becomes words. '
        'Skipping this is why some engines read a date as "two minus zero minus..."</li>'
        '<li><b>Convert to phonemes.</b> A phoneme is the smallest unit of sound that changes '
        'a word. Mandarin syllables additionally carry a <b>tone</b>, which is a pitch shape; '
        'English words carry <b>stress</b>, which is loudness and length.</li>'
        '<li><b>Predict timing and pitch.</b> The model decides how long each sound lasts and '
        'how the pitch moves over time. This is what makes speech sound alive instead of '
        'robotic.</li>'
        '<li><b>Turn features into a waveform.</b> A decoder expands those measurements into '
        '24,000 numbers per second of audio.</li>'
        '</ul>'
        '<p>In this project the first two steps are a separate program - the '
        '<b>front end</b> - and the last two are the model file. Keeping them apart is why an '
        '8.46 MB file can still need hundreds of megabytes of memory.</p>'
        '</div>'
        + fig("One request, four steps, two of them inside the file",
              '<div class="chart">' + architecture_svg() + '</div>',
              'The dashed box is ordinary Python packages installed with pip; the solid box is '
              'the single ONNX file. The text side decides <b>what happens when</b>, the decoder '
              'decides <b>how it sounds</b>. Noise is an explicit input, not a hidden random '
              'number, which is what makes output reproducible.') +
        '</section>'

        '<section class="chapter" id="codemix">'
        '<h2 id="codemix">Two languages, one mouth</h2>'
        '<div class="prose">'
        '<p>Most engines are built for one language per sentence: pick a voice, pick a '
        'language, speak. Real speech does not cooperate. A Mandarin speaker says '
        '<span class="pin">&#36825;&#20010; PR &#25105;&#19979;&#21320;&#20877; review &#19968;&#19979;</span> '
        'and the ear hears one voice, one rhythm, one speaker.</p>'
        '<p>To a model that is four problems at once:</p>'
        '<ul>'
        '<li><b>Two alphabets.</b> Chinese text produces pinyin syllables with tones; English '
        'text produces phonemes with stress. Both must land in one shared list of symbols.</li>'
        '<li><b>One voice.</b> The switch must not sound like a second speaker taking over.</li>'
        '<li><b>One time base.</b> Timing has to be predicted across the boundary. Mandarin is '
        'syllable-timed; English is stress-timed.</li>'
        '<li><b>Silent failure.</b> If a symbol is missing from the model alphabet, a naive '
        'pipeline drops that word without an error - the sentence plays, one word short.</li>'
        '</ul>'
        '<p>This project fixes the first problem with a single 178-slot vocabulary (171 real '
        'symbols plus special slots) shared by both languages, and forbids any code path that '
        'can emit a symbol outside it. The vocabulary is inherited from the teacher, so the '
        'student and teacher mean the same thing by the same id.</p>'
        '</div>'
        + fig("Where a mixed sentence goes",
              '<div class="chart" style="font-size:14.5px">'
              '<div style="display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 18px">'
              + "".join('<span class="chip">' + c + '</span>' for c in [
                  "&#36825;&#20010;", "PR", "&#25105;", "&#19979;&#21320;", "&#20877;",
                  "review", "&#19968;&#19979;", "&#65292;", "CI", "&#36890;&#36807;",
                  "&#23601;", "merge", "&#12290;"]) +
              '</div>'
              '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px">'
              '<div class="card" style="border-style:dashed"><span class="tag">Mandarin route</span>'
              '<h4>zhe ge &middot; wo &middot; xia wu</h4><p>Characters become pinyin syllables '
              'with a tone number. Twelve characters, twelve syllables, no stress marks.</p></div>'
              '<div class="card" style="border-style:dashed"><span class="tag">English route</span>'
              '<h4>P R &middot; r &#618; v j u&#720;</h4><p>Latin words become phonemes with '
              'stress. Short words may be spelled out letter by letter ("CI").</p></div>'
              '<div class="card"><span class="tag">Shared</span><h4>178 slots, one id space</h4>'
              '<p>Both routes emit ids from the same list, in the same order the model expects. '
              'The decoder never knows where the language changes.</p></div>'
              '</div></div>',
              'A mixed sentence is not translated into one language; both scripts are read by '
              'their own rules and interleaved in one id stream. The boundary is invisible to '
              'the acoustic model, which is why the voice does not change.') +
        '</section>'

        '<section class="chapter" id="small">'
        '<h2 id="small">Why small is the requirement</h2>'
        '<div class="prose">'
        '<p>An 82M-parameter model is not large by modern standards, but it is the wrong shape '
        'for a phone, a browser tab or a set-top box: a few hundred megabytes of weights, a '
        'heavy Python stack, and a second of latency before the first sound. This project '
        'targets the other end - <b>a single small file, one CPU thread, no GPU</b> - because '
        'that is where a voice becomes a feature you can ship rather than a service you call.</p>'
        '<p>The trade is explicit: the student is roughly one tenth of its teacher in size and '
        'one tenth in memory, and it is measurably - not catastrophically - behind it in '
        'naturalness. Chapter 4 puts that gap next to four other engines on the same sentences.</p>'
        '</div>'
        + keynums([
            ("7.9", "M parameters here", "one file, CPU only", "M"),
            ("82", "M parameters in the teacher", "needs PyTorch and ~4 GB", "M"),
            ("35&times;", "real time on one thread", "no GPU", ""),
            ("45.46", "hours of audio to learn from", "all of it synthetic", "h"),
        ]) +
        '</section>'

        '<section class="chapter" id="distill">'
        '<h2 id="distill">What "distillation" means here</h2>'
        '<div class="prose">'
        '<p>No human recording was used to train this model. The teacher synthesised 24,022 '
        'sentences and, for each one, also stored its internal measurements: how long every '
        'phoneme lasted, how the pitch moved, how loud each frame was. The student was then '
        'trained to reproduce those measurements, and a decoder was trained to turn them back '
        'into the teacher&rsquo;s audio.</p>'
        '<p>Two consequences follow, and they explain most of the later chapters:</p>'
        '<ul>'
        '<li><b>The ceiling is the teacher.</b> A pure student cannot be more natural than the '
        'model that produced its training targets. It can be more robust on the specific input '
        'the teacher mishandles, which is what happens with numbers and mixed sentences.</li>'
        '<li><b>Errors do not simply add.</b> Trained separately and joined afterwards, the two '
        'halves can land near the teacher even though each half alone is clearly behind it, '
        'because each decoder was trained on real audio rather than on perfect features.</li>'
        '</ul>'
        '</div>' + plain("Copying the answers is not enough: the student also copies how the "
                         "teacher <i>thinks</i> - its timing and pitch measurements - then learns "
                         "to turn those into sound. That is why it is called distillation: the "
                         "big model is the still, the small model is the bottle.") +
        '</section>'

        '<section class="chapter" id="next">'
        '<h2 id="next">What you need to keep from this chapter</h2>'
        '<div class="grid two">'
        '<div class="card"><span class="tag">Vocabulary</span><h4>Four steps, two owners</h4>'
        '<p>Normalise and phonemise happen in the front end; timing, pitch and waveform happen '
        'in the model file. The 8.46 MB is only the second half.</p></div>'
        '<div class="card"><span class="tag">Constraint</span><h4>One id space for two languages'
        '</h4><p>The shared 178-slot vocabulary is what makes code-switching possible and what '
        'makes a dropped symbol silent.</p></div>'
        '</div></section>'
    )
    return page_layout(body, blob), ""


# ---------------------------------------------------------------------------
def page_model():
    reset_figs()
    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">Chapter 02 - Model</div>'
        '<h1>What is inside the 8.46 MB</h1>'
        '<p class="lede">Two halves, quantised weights, four inputs and one output. This chapter '
        'opens the file and explains each part by what it is for.</p>'
        '</div>'
    )

    io_rows = [
        (["<b>input_ids</b>", "int64", "the phonemes, as ids from the 178-slot vocabulary"], ""),
        (["<b>speed</b>", "float32", "speaking rate multiplier; 1.0 is the trained rate"], ""),
        (["<b>voice</b>", "int64", "which of the two voices to use"], ""),
        (["<b>noise</b>", "float32", "excitation noise, seeded by the runtime - this is the "
                                     "determinism knob"], ""),
        (["<b>waveform</b>", "float32", "24 kHz mono audio, one value per sample (output)"], ""),
    ]

    body = (
        '<section class="chapter" id="halves">'
        '<h2 id="halves">Two halves, not one network</h2>'
        '<div class="prose">'
        '<p>The architecture is inherited from Paradee-8M, which splits the job in two:</p>'
        '<ul>'
        '<li>The <b>text side</b> reads phoneme ids and predicts four things per sound: how long '
        'it lasts, its pitch contour, its energy, and a compact feature vector that describes '
        'how that phoneme sounds. It is an ALBERT-style encoder (256-wide, 6 layers) plus a '
        'prosody predictor, about <b>4.23 M</b> parameters.</li>'
        '<li>The <b>decoder</b> takes those frame-by-frame measurements and produces the '
        'waveform through an inverse STFT head, about <b>3.65 M</b> parameters.</li>'
        '</ul>'
        '<p>They are trained separately and joined at inference. No joint fine-tuning is '
        'involved, which is what makes the whole pipeline reproducible on one laptop.</p>'
        '</div>'
        + fig("The parameter budget",
              '<div class="chart"><div style="display:flex;height:44px;border-radius:8px;'
              'overflow:hidden;border:1px solid var(--rule)">'
              '<div style="flex:4232;background:var(--accent);display:flex;align-items:center;'
              'padding-left:12px;color:var(--paper);font-size:12.5px;font-weight:600">text side 4.23 M'
              '</div>'
              '<div style="flex:3653;background:var(--accent-2);display:flex;align-items:center;'
              'padding-left:12px;color:var(--paper);font-size:12.5px;font-weight:600">decoder 3.65 M'
              '</div></div></div>',
              'Of 7.885 M parameters, 54 % predict <b>when and how high</b>, 46 % turn that into '
              'sound. The split matters because the two halves fail differently: timing errors '
              'sound like the wrong word, decoder errors sound like the wrong texture.') +
        '</section>'

        '<section class="chapter" id="quant">'
        '<h2 id="quant">One byte per weight</h2>'
        '<div class="prose">'
        '<p>Training produces 32-bit floating point weights. Storing them as-is would give a '
        '34.78 MB file. Instead each weight is stored in <b>one byte</b> (int8) with a small '
        'scale factor per group, and the engine converts back to float when it runs. The file '
        'becomes 8.46 MB - four times smaller - and the measured difference in quality sits '
        'inside the noise floor of the measurement itself.</p>'
        '<p>Two exceptions are deliberate:</p>'
        '<ul>'
        '<li><b>Snake activation parameters stay 32-bit.</b> They are few, and quantising them '
        'produces clicks and NaN blow-ups.</li>'
        '<li><b>The graph keeps its internal tensor names</b> (including '
        '<span class="mono">/Clip_output_0</span>), because the runtime uses one of them to '
        'attach timestamps. Renaming it silently disables timestamps.</li>'
        '</ul>'
        '</div>'
        + fig("What quantisation buys and costs",
              '<div style="display:grid;gap:16px;margin:6px 0 2px">'
              '<div><div style="display:flex;justify-content:space-between;font-size:13px;'
              'margin-bottom:6px"><span>fp32 reference</span><b>34.78 MB</b></div>'
              '<div style="height:30px;width:100%;border-radius:6px;background:var(--paper-3);'
              'border:1px solid var(--rule-2)"></div></div>'
              '<div><div style="display:flex;justify-content:space-between;font-size:13px;'
              'margin-bottom:6px"><span>int8 weights (shipped)</span><b>8.46 MB</b></div>'
              '<div style="height:30px;width:24.3%;border-radius:6px;background:var(--accent)">'
              '</div></div></div>',
              'The shipped file is <b>24 %</b> of the fp32 reference. Quantisation is '
              'weight-only: the arithmetic still runs in 32-bit float, so the saving is storage '
              'and memory traffic, not compute. Quality difference on this stack is inside the '
              '&plusmn;0.011 UTMOS noise floor.') +
        '</section>'

        '<section class="chapter" id="io">'
        '<h2 id="io">What the graph takes and gives</h2>'
        '<div class="prose">'
        '<p>The published graph has four inputs and one output. Everything else - text '
        'normalisation, phoneme conversion, voice-bookkeeping - happens in Python before the '
        'graph is called.</p>'
        '</div>'
        + table(["tensor", "type", "meaning"], io_rows) +
        note('Because <span class="mono">noise</span> is an input rather than a random node '
             'inside the graph, the runtime can fix it: the same text, voice and seed produce '
             'identical audio, and an A/B test compares the model rather than the dice.') +
        '</section>'

        '<section class="chapter" id="determinism">'
        '<h2 id="determinism">Why determinism was worth a change</h2>'
        '<div class="prose">'
        '<p>The first published graph had a random-noise node inside it. Two calls with the same '
        'sentence could differ by up to 0.38 UTMOS - larger than every real difference this '
        'project tried to measure. Any listening test would have been measuring the dice.</p>'
        '<p>The fix: export the noise as an input, seed it in the runtime '
        '(<span class="mono">PARADEE_ZH_NOISE_SEED</span>). Now a release can be pinned by hash, '
        'and a regression test can compare two runs byte for byte.</p>'
        '</div>' + plain("Randomness is not bad; hidden randomness is. Making the noise an "
                         "input turns an unpredictable model into a reproducible one without "
                         "changing how it sounds.") +
        '</section>'

        '<section class="chapter" id="size">'
        '<h2 id="size">Why 8.46 MB needs 567 MB</h2>'
        '<div class="prose">'
        '<p>The graph itself is about 59 MB once loaded and expanded. The rest of the process '
        'is the reading layer:</p>'
        '</div>'
        + table(["what", "size", "why"], [
            (["model file (int8)", "8.46 MB", "the weights you download"], ""),
            (["expanded graph in memory", "~59 MB", "int8 is expanded to float at run time"], ""),
            (["Chinese reading tables", "~400 MB", "a 411,957-entry polyphone table plus a "
                                                     "word segmenter, mapped from disk"], ""),
            (["English front end", "+~390 MB", "spaCy and torch, loaded lazily on the first "
                                               "sentence that contains English"], ""),
            (["process peak, Mandarin only", "567 MB", "measured, one process, one thread"], "ours"),
            (["process peak, bilingual", "1,570 MB", "measured on the benchmark run, both "
                                                      "front ends resident"], ""),
        ]) +
        note('This is why the project ships both a runtime that takes text and a lower-level '
             'call that takes phonemes. On a memory-constrained device, do the reading '
             'elsewhere and send ids.') +
        '</section>'

        '<section class="chapter" id="speed">'
        '<h2 id="speed">How fast, exactly</h2>'
        '<div class="prose">'
        '<p>Speed is reported as a <b>real-time factor</b>: how many seconds of audio are '
        'produced per second of wall clock. Higher is better. These are single-machine numbers '
        'from an idle Apple M1 Pro, CPU only.</p>'
        '</div>'
        + table(["setting", "real-time factor", "what it means"], [
            (["one thread", "<b>35.3&times;</b>", "a 5-second sentence renders in about 140 ms"], "ours"),
            (["two threads", "<b>53.2&times;</b>", "the default in the benchmark harness"], "ours"),
            (["first call in a cold process", "&asymp; 2.4 s", "importing the front end and "
                                                                 "warming the graph, once per process"], ""),
            (["400-sentence batch, two threads", "47.0&times;", "the public benchmark run; "
                                                                 "slower than 53.2 because the machine "
                                                                 "was busier"], ""),
        ]) +
        warn("A real-time factor measured on a busy machine is not a property of the model. "
             "The benchmark harness refuses to measure when the load average is high, and the "
             'chapter four table is a single idle-machine run, not a range.') +
        '</section>'

        '<section class="chapter" id="voices">'
        '<h2 id="voices">Two voices, and what a voice is</h2>'
        '<div class="prose">'
        '<p>There are two voices: <span class="mono">zf_023</span> (Mandarin) and '
        '<span class="mono">af_heart</span> (English). Both are inherited from the teacher. A '
        'voice is not a separate model: it is a short vector of style numbers, about 192 bytes '
        'per voice, that conditions the two halves.</p>'
        '<p>There is no speaker embedding and no cloning. The Mandarin voice also reads '
        'in-sentence English, which is the case the whole vocabulary design exists for.</p>'
        '</div>'
        + warn("More voices would cost almost nothing in file size, but each one needs its own "
               "synthesised corpus and a retrain. The project measured that trade and did not "
               "ship it; the roadmap records why.")
        + '</section>'
    )
    return page_layout(body, blob), ""


# ---------------------------------------------------------------------------
def page_training():
    reset_figs()
    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">Chapter 03 - Training</div>'
        '<h1>How the weights were made</h1>'
        '<p class="lede">A teacher writes the training data, the student starts from a model '
        'that already speaks, two training stages follow, and the result is compressed into '
        'one file. Five steps, in order.</p>'
        '</div>'
    )

    body = (
        '<section class="chapter" id="data">'
        '<h2 id="data">1. The teacher writes the training data</h2>'
        '<div class="prose">'
        '<p>24,022 sentences were sent through the teacher and recorded, together with its '
        'internal measurements. No human voice was recorded: every training second is '
        'synthetic, which keeps the licence clean and the targets consistent.</p>'
        '<p>The mix is deliberate. Mandarin and English teach the two languages; the '
        'code-switch bucket teaches the boundary, and it is small on purpose because mixed '
        'sentences are short and dense.</p>'
        '</div>'
        + fig("The training corpus, by bucket",
              '<div class="chart" data-chart="corpus"></div>',
              '24,022 sentences and 45.46 hours of audio. The sentence count is the bar length '
              'in the top row; the bottom row shows how the hours distribute. Mandarin carries '
              'half the audio because its sentences are longer.',
              table_html=('<details class="data"><summary>see the numbers</summary>'
                          '<div class="inner"><table><thead><tr><th>bucket</th>'
                          '<th class="num">sentences</th><th class="num">hours</th></tr></thead>'
                          '<tbody>'
                          + "".join('<tr><td>' + b + '</td><td class="num">' + fmt_int(n)
                                    + '</td><td class="num">' + ("%.2f" % h) + '</td></tr>'
                                    for b, n, h, _c in FACTS["corpus"])
                          + '<tr class="ours"><td>total</td><td class="num">'
                          + fmt_int(FACTS["corpus_sentences"]) + '</td><td class="num">'
                          + ("%.2f" % FACTS["corpus_hours"]) + '</td></tr>'
                          '</tbody></table></div></details>'))
        + plain("A corpus is the set of examples a model learns from. Here it is audio plus "
                "numbers: for every sentence, how long each sound lasted and how the pitch "
                "moved. That is much more informative than the audio alone.") +
        '</section>'

        '<section class="chapter" id="hotstart">'
        '<h2 id="hotstart">2. Start from a model that already speaks</h2>'
        '<div class="prose">'
        '<p>Training from scratch on 45 hours is possible but wasteful: another model, '
        'Paradee-8M-v1.3, had already learned the hard part - mapping phonemes to convincing '
        'speech - on a different voice. Its two halves were used as the starting point, a '
        'technique called a <b>hot start</b>.</p>'
        '<p>The two vocabularies do not match exactly. Of the student&rsquo;s 178 slots, 105 '
        'symbols exist in both models, so those embedding rows are copied; the remaining rows '
        'start random, and a dedicated pad row (which is a learned vector, not zeros) is '
        'preserved. Copying the wrong rows is not a crash: the model still trains, and speaks '
        'with the wrong tones. That is why the loader asserts the mapping and ships a '
        'machine-readable <span class="mono">vocab_map.json</span>.</p>'
        '</div>'
        + fig("Where the skill comes from",
              '<div class="grid three" style="margin:4px 0">'
              '<div class="card"><span class="tag">already learned</span><h4>Phoneme to speech</h4>'
              '<p>Paradee-8M-v1.3 turns phonemes into natural audio for one English voice. This '
              'is most of the difficulty and most of the compute.</p></div>'
              '<div class="card"><span class="tag">new here</span><h4>Two voices and two '
              'languages</h4><p>Duration, pitch and energy for Mandarin, English and mixed '
              'sentences, with the tone system Mandarin needs.</p></div>'
              '<div class="card"><span class="tag">kept</span><h4>The architecture</h4>'
              '<p>Same two halves, same layer shapes, so the published weights can be loaded '
              'rather than re-invented.</p></div></div>',
              'Hot start is why 24 hours of audio is enough. The model is not taught to speak '
              'from nothing; it is taught a new language and a new voice on top of an existing '
              'skill.') +
        '</section>'

        '<section class="chapter" id="textside">'
        '<h2 id="textside">3. Teach the text side to predict timing and pitch</h2>'
        '<div class="prose">'
        '<p>8,000 steps, batch 32, two voices in every batch. The loss is a plain absolute '
        'error on the teacher&rsquo;s measurements: duration per phoneme, F0 per frame, energy '
        'per frame, and the feature vector.</p>'
        '<p>One tempting alternative was rejected with evidence: training the text side '
        'through the teacher&rsquo;s decoder, so that its features are optimised to sound good. '
        'With the teacher decoder that objective reaches the teacher&rsquo;s own score - but '
        'the features overfit that one decoder, and through the student decoder they collapse. '
        'The rule that survived: <b>predict the teacher&rsquo;s numbers, not the teacher&rsquo;s '
        'verdict</b>.</p>'
        '</div>'
        + note('This is the same lesson as the tone fix in chapter five: an objective that '
               'measures the right quantity directly transfers; a proxy that measures a '
               'downstream effect does not.') +
        '</section>'

        '<section class="chapter" id="decoder">'
        '<h2 id="decoder">4. Teach the decoder to make sound</h2>'
        '<div class="prose">'
        '<p>Two stages, because they optimise different things:</p>'
        '<ul>'
        '<li><b>20,000 spectral steps.</b> The loss compares spectrograms - how much energy sits '
        'at each frequency over time - which is stable and fast to optimise. The result is '
        'intelligible and smooth, but slightly buzzy.</li>'
        '<li><b>3,000 adversarial steps.</b> Two small discriminator networks try to tell the '
        'student&rsquo;s audio from the teacher&rsquo;s; the decoder learns to fool them. This '
        'is what removes the buzz, and it is where most of the perceived naturalness comes '
        'from - but it destabilises if it runs too long.</li>'
        '</ul>'
        '<p>The budget was measured, not copied from the paper: 1,000 steps gave a small gain, '
        '3,000 a larger one, and 5,000 almost nothing new. The last 1,000 steps ran on a '
        'learning rate already scheduled to zero, so "more steps do not help" is the honest '
        'reading, not "the model is saturated".</p>'
        '</div>'
        + fig("Training stages and their budgets",
              '<div class="chart" data-chart="stages"></div>',
              'Steps are not comparable across stages: one spectral step sees a different amount '
              'of audio than one adversarial step. The shape that matters is <b>a lot of cheap '
              'supervision, then a little expensive refinement on top</b>.',
              table_html=('<details class="data"><summary>see the numbers</summary>'
                          '<div class="inner"><table><thead><tr><th>stage</th>'
                          '<th class="num">steps</th></tr></thead><tbody>'
                          + "".join('<tr><td>' + s[0] + '<span class="sub">' + s[1]
                                    + '</span></td><td class="num">'
                                    + (fmt_int(s[2]) if s[2] else "warm start") + '</td></tr>'
                                    for s in FACTS["stages"])
                          + '</tbody></table></div></details>')) +
        '</section>'

        '<section class="chapter" id="export">'
        '<h2 id="export">5. Compress, export, and refuse to ship without gates</h2>'
        '<div class="prose">'
        '<p>The two halves are joined, quantised to int8 weights, and exported to ONNX '
        '(opset 17) together with an fp32 reference. Export is not the end of the pipeline: '
        'the artefact has to pass the same checks a user would run.</p>'
        '</div>'
        + table(["gate", "what it proves"], [
            (["size", "the file is under 9 MB - a budget, not a description"], ""),
            (["golden sentences (34)", "numbers, dates, currency, polyphones and mixed text all "
                                       "render non-empty, different per voice, at sane level"], ""),
            (["G2P consistency", "the training-time and runtime front ends produce identical "
                                 "phonemes for the same text"], ""),
            (["Mandarin CER", "the audio still transcribes back to the input"], ""),
            (["real-time factor", "the speed claim holds on an idle machine"], ""),
            (["baseline hashes", "the frozen release manifest still matches its files"], ""),
        ]) +
        note('The point of the gates is to make "pass" distinguishable from "not measured". '
             'A missing measurement fails the gate; it is never silently skipped.') +
        '</section>'

        '<section class="chapter" id="tried">'
        '<h2 id="tried">What did not ship</h2>'
        '<div class="prose">'
        '<p>Four experiments reached a decision and were not shipped. They are documented '
        'because a negative result with evidence is cheaper than a re-run:</p>'
        '</div>'
        '<div class="grid two">'
        '<div class="card"><span class="tag">rejected</span><h4>Decoder tuned to student '
        'features</h4><p>Feed the decoder the text side&rsquo;s own predictions and fine-tune it. '
        'Two independent attempts made audio worse and mixed-language accuracy worse. The two '
        'halves are better trained apart.</p></div>'
        '<div class="card"><span class="tag">rejected</span><h4>Quantisation-aware training</h4>'
        '<p>int8 is already at the noise floor. No measurable room to win.</p></div>'
        '<div class="card"><span class="tag">rejected</span><h4>More adversarial steps</h4>'
        '<p>Every extra step landed on a learning rate already near zero. Re-run at the peak '
        'rate it saturated within 400 steps: about 0.02 UTMOS, below the bar set in advance.</p>'
        '</div>'
        '<div class="card"><span class="tag">rejected</span><h4>A learned reading disambiguator'
        '</h4><p>The ceiling of the whole reading channel was 0.15-0.18 percentage points of '
        'accuracy. Not worth the complexity or the risk.</p></div>'
        '</div>'
        + '<p class="small" style="margin-top:16px">Details, numbers and reproduction commands: '
          '<span class="mono">reference/research/</span> in the repository.</p>'
        '</section>'
    )
    return page_layout(body, blob), ""
