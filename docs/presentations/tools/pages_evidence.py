#!/usr/bin/env python3
"""Chapters 4-6 of docs/presentations: benchmarks, versions, limits."""
from site_lib import (FACTS, table, keynums, keynum, fig, reset_figs, plain, note, warn,
                      bench_table, esc, fmt_int, load_bench, CATEGORY_LABELS, CATEGORY_N,
                      page_layout, data_table, fold)

SYSTEMS_ORDER = ["ours", "kokoro82m", "piper", "melotts", "primetts21"]
SHORT = {"ours": "this model", "kokoro82m": "Kokoro", "piper": "Piper",
         "melotts": "MeloTTS", "primetts21": "PrimeTTS"}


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
    head = ('<div class="heat"><table><thead><tr><th>category</th><th class="num">n</th>'
            + "".join('<th class="num">' + SHORT[s["id"]] + '</th>' for s in systems)
            + '</tr></thead><tbody>')
    rows = []
    for c in order:
        cells = ['<td>' + CATEGORY_LABELS.get(c, c) + '</td>',
                 '<td class="num" style="padding:8px 10px">' + str(CATEGORY_N[lang][c]) + '</td>']
        for s in systems:
            v = (s.get(key) or {}).get(c)
            if v is None:
                cells.append('<td class="cell"><span class="v" style="color:var(--muted)">'
                             'n/a</span></td>')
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


def page_benchmarks():
    reset_figs()
    systems = load_bench()
    by_id = {s["id"]: s for s in systems}

    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">Chapter 04 - Benchmarks</div>'
        '<h1>How it compares</h1>'
        '<p class="lede">One fixed set of 400 sentences, five engines, one idle machine and the '
        'same measurement tools on every arm. This chapter shows the numbers, then says what '
        'they do not mean.</p>'
        '</div>'
    )

    body = (
        '<section class="chapter" id="setup">'
        '<h2 id="setup">The setup</h2>'
        '<div class="prose">'
        '<p>The public benchmark uses 400 sentences from a fixed set - 200 Mandarin, 100 '
        'English, 100 code-switch - and renders every sentence with every system on the same '
        'machine. Scores are per sentence, stored, and averaged; the set and its hash are '
        'frozen so a later run is comparable.</p>'
        '<p>Two rules make the table honest. First, the same instruments score every arm: '
        'Paraformer-zh for Mandarin, Whisper large-v3 for English and mixed text, UTMOS22 for '
        'naturalness. Second, a system that cannot render a bucket says so instead of '
        'receiving a score.</p>'
        '</div>'
        + table(["system", "what actually ran", "licence", "deterministic"], [
            ([esc(s["name"]) + ('<span class="sub">this model</span>'
                                if s["id"] == "ours" else ""),
              esc(s["artifact"] or ""), esc(s["license"] or ""),
              "yes" if s["deterministic"] else "no"],
             "ours" if s["id"] == "ours" else "") for s in systems]) +
        note('Determinism matters for a benchmark: an engine that samples differently each '
             'call makes a single run a lottery. Only this model is deterministic here; the '
             'others were measured the same way a user would run them.')
        + '</section>'

        '<section class="chapter" id="headline">'
        '<h2 id="headline">The headline numbers</h2>'
        '<div class="prose">'
        '<p>Pick a metric. The bars show every system on the same sentences; the highlighted '
        'row is this model. Lower is better for error rates, higher is better for speed, '
        'recall and naturalness.</p>'
        '</div>'
        + fig("Five systems, one sentence set",
              '<div class="chart" data-chart="metrics"></div>',
              'Read the shape, not the third decimal. On Mandarin OCR the student is slightly '
              '<b>behind</b> its teacher on plain prose and clearly ahead on numbers and symbols '
              '(next figure). On code-switch text it is ahead of every other engine in the set, '
              'including the teacher - the one place where a student can win: better reading of '
              'the input, not better audio.',
              table_html=fold(bench_table(systems, "zh_cer"))) +
        '</section>'

        '<section class="chapter" id="frontend">'
        '<h2 id="frontend">Model quality is not front-end quality</h2>'
        '<div class="prose">'
        '<p>A Mandarin sentence with a date and a currency amount tests two completely '
        'different parts of a system: the acoustic model, and the program that turns text into '
        'phonemes. Averaging them hides which part failed.</p>'
        '<p>The benchmark therefore splits the Mandarin set: 156 ordinary sentences, and 44 '
        'sentences whose difficulty is formatting - numbers, dates, currency, odd symbols. The '
        'result is the clearest single picture in this project.</p>'
        '</div>'
        + fig("Two halves of one error rate",
              '<div class="chart" data-chart="frontend"></div>',
              'On ordinary text this model is close to its teacher and far ahead of the other '
              'three engines. On formatting it is the only system whose error rate goes '
              '<b>down</b> - because the runtime normalises those patterns before the reading '
              'step, while the others hand them to the model raw.',
              table_html=data_table("system", "core CER (156)", [
                  ("this model", "1.58 %"), ("Kokoro-82M", "1.13 %"), ("Piper", "8.46 %"),
                  ("MeloTTS", "3.86 %"), ("PrimeTTS v2.1", "7.65 %")])) +
        '</section>'

        '<section class="chapter" id="size">'
        '<h2 id="size">Speed and size</h2>'
        '<div class="prose">'
        '<p>These are four different quantities that are easy to confuse. The <b>weight file</b> '
        'is what you download. The <b>runtime</b> adds the reading tables and the inference '
        'engine. The <b>install</b> is a fresh virtual environment. <b>Peak memory</b> is what '
        'the process needs while it works.</p>'
        '</div>'
        + fig("What each engine costs",
              '<div class="chart" data-chart="sizes"></div>',
              'Total install size, linear scale. This model is about <b>10&times;</b> smaller than '
              'the teacher and about <b>8&times;</b> smaller than the largest arm - and it is '
              'the only one whose install is dominated by things that are not its weights, '
              'which is why a small file does not imply a small process.',
              table_html=fold(table(["system", "params", "weights", "runtime", "install",
                                     "peak RSS", "speed"], [
                  ([esc(s["name"]),
                    "%.2f M" % s["params_m"],
                    "%.1f MiB" % s["weights_mib"],
                    "%.1f MiB" % s["runtime_mib"],
                    "%.1f MiB" % s["install_mib"],
                    "%d MB" % round(s["rss_mb"]),
                    "%.1f&times;" % s["rtf"]],
                   "ours" if s["id"] == "ours" else "") for s in systems],
                  numeric=(1, 2, 3, 4, 5, 6)))) +
        '</section>'

        '<section class="chapter" id="teacher">'
        '<h2 id="teacher">Against its own teacher, on 600 sentences</h2>'
        '<div class="prose">'
        '<p>The benchmark above compares engines. This comparison asks a different question: how '
        'much did distillation cost? Both arms ran on 600 held-out sentences the student never '
        'saw, scored by the same instruments.</p>'
        '</div>'
        + fig("Student versus teacher",
              '<div class="chart" data-chart="eval600"></div>',
              'Four of six metrics favour the student, two favour the teacher. The pattern is '
              'consistent with chapter 4: the student reads the input more carefully and sounds '
              'slightly less natural. The teacher has no code-switch advantage left, because it '
              'is the same front end on both arms.',
              table_html=table(["metric", "this model", "teacher", "better"], [
                  ([esc(m[0]) + '<span class="sub">' + esc(m[5]) + '</span>',
                    fmt_eval(m[1], m[3]), ("-" if m[2] is None else fmt_eval(m[2], m[3])),
                    m[4]], "ours" if i == 0 else "")
                  for i, m in enumerate(FACTS["eval600"])], numeric=(1, 2))) +
        '</section>'

        '<section class="chapter" id="where">'
        '<h2 id="where">Where the errors are</h2>'
        '<div class="prose">'
        '<p>Aggregates hide the shape of the problem. These tables break each language into '
        'sentence categories; darker cells are worse. Read a row, not a column: the question is '
        'which <i>kind</i> of sentence each system fails.</p>'
        '</div>'
        + fig("Mandarin by category (CER, %)",
              heat_table(systems, "zh", "CER"),
              'Erhua (the r-suffix) and dialogue are hard for everyone. Numbers and short '
              'phrases are where the front end separates systems: this model 0.12 % and 0.00 % '
              'against 7-17 % for engines that read digits literally.',
              kicker="Table") +
        fig("English by category (WER, %)",
              heat_table(systems, "en", "WER"),
              'English is close to solved for four of the five systems; PrimeTTS is behind, '
              'mostly on spelled numbers. With 100 sentences the differences here are within '
              'sampling noise except for that one column.',
              kicker="Table") +
        fig("Code-switch by category (CER, %)",
              heat_table(systems, "cs", "CER"),
              'Piper has no code-switch voice and is absent by construction, not by failure. '
              'The interesting column is the last one - dense technical terms - where the gap '
              'to the next engine is widest.',
              kicker="Table") +
        '</section>'

        '<section class="chapter" id="caveats">'
        '<h2 id="caveats">What this table does not say</h2>'
        + warn("There is no listening panel. No human rated these systems, so no claim about "
               '"which sounds better" is made anywhere on this site. Naturalness is reported '
               'through an automated proxy and marked as such.')
        + warn("UTMOS is monotone in the length of silence: a system that leaves longer pauses "
               'scores higher on this stack (correlation +0.977). It ranks nothing between '
               'systems; the <a href="limits.html#utmos">limits chapter</a> shows the curve.')
        + warn("Speed is one machine, one idle run. The harness refuses to measure when the "
               'machine is busy, but a phone or an x86 laptop will not reproduce these numbers.')
        + warn("Samples are small for English and code-switch (100 sentences each). A 0.1-point "
               'difference there is not a finding; a 2-point difference is.')
        + '<div class="prose" style="margin-top:28px"><p class="small">Full table, per-sentence '
          'scores and the harness: <span class="mono">release/benchmarks/BENCHMARKS.md</span>, '
          '<span class="mono">release/benchmarks/table.json</span>. Set: 400 sentences, sha256 '
          'fadc4d50&hellip;</p></div>'
        '</section>'
    )
    return page_layout(body, blob), ""


def page_journey():
    reset_figs()
    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">Chapter 05 - Versions</div>'
        '<h1>What changed, and what did not</h1>'
        '<p class="lede">Five deliveries in twelve days. Three replaced the weights; one changed '
        'only the reading layer; one changed only the way the process runs. Keeping that '
        'distinction visible is the point of this chapter.</p>'
        '</div>'
    )

    items = []
    for v in FACTS["versions"]:
        items.append(
            '<div class="tl-item"><div class="tl-when">' + v[1] + '</div>'
            '<div class="tl-what"><h4><span class="ver">v' + v[0] + '</span>' + esc(v[2])
            + '</h4><p>' + esc(v[3]) + '</p>'
            + '<div class="delta"><b>' + v[4] + '</b>' + ('<br><span>' + esc(v[5]) + '</span>'
                                                          if v[5] else '') + '</div></div></div>')

    body = (
        '<section class="chapter" id="timeline">'
        '<h2 id="timeline">Five deliveries</h2>'
        '<div class="prose">'
        '<p>A version number here follows the <b>deliverable</b>, not the commit. Each line '
        'below is a release that someone could download and use; between them lie weeks of work '
        'recorded in the change log.</p>'
        '</div>'
        '<div class="timeline">' + "".join(items) + '</div>'
        '</section>'

        '<section class="chapter" id="tone">'
        '<h2 id="tone">The tone fix, in one chart</h2>'
        '<div class="prose">'
        '<p>Mandarin has four tones plus a neutral one, and they are carried by the '
        '<b>shape</b> of the pitch curve, not by a different sound. Getting a tone wrong keeps '
        'the word intelligible to a reader but wrong to a listener, and speech recognition is '
        'almost blind to it: an automatic scorer that only reads the transcript cannot see the '
        'error at all.</p>'
        '<p>So the problem had to be measured twice - once as a reading question and once on '
        'the audio itself - and both measurements agreed on the same fix, which retrained only '
        'the text side.</p>'
        '</div>'
        + fig("Third tone read as fourth tone: before and after",
              '<div class="chart" data-chart="tone"></div>',
              'A drop from 17.90 % to 5.79 % of third-tone syllables, measured on the '
              'international test set; the audio-side check moved from 2.28 % to 0.97 %. '
              'Same decoder, same voices, same front end.',
              table_html=data_table("check", "error rate", [
                  ("reading side, v1.1", "17.90 %"),
                  ("reading side, v1.2", "5.79 %"),
                  ("audio side, v1.1", "2.28 %"),
                  ("audio side, v1.2", "0.97 %")])) +
        note('This release deliberately does <b>not</b> claim better sound. The '
             'pre-registered listening bar was not met, and the change was made for correctness. '
             'It is the cleanest example in the project of a fix that is measurable, narrow and '
             'honestly labelled.')
        + '</section>'

        '<section class="chapter" id="nothing">'
        '<h2 id="nothing">One release changed no weights at all</h2>'
        '<div class="prose">'
        '<p>v1.2.1 ships the byte-identical weight file from v1.2. Three runtime changes '
        'produced the whole gain:</p>'
        '<ul>'
        '<li><b>The English front end loads lazily.</b> A Mandarin-only process never pays for '
        'the English library: peak memory 953 MB &rarr; 567 MB.</li>'
        '<li><b>Pauses inside long text are trimmed.</b> Only the inner edges of segments are '
        'cut, so a single-sentence request is untouched: pause between segments 810 ms &rarr; '
        '150 ms.</li>'
        '<li><b>Unreadable input is reported, not dropped.</b> Strict mode remains the default; '
        'a tolerant mode repairs what it can and records what it removed.</li>'
        '</ul>'
        '<p>This is the least glamorous and most reusable lesson of the project: some of the '
        'user-visible quality lives outside the model, where it costs nothing in file size or '
        'speed.</p>'
        '</div>'
        + warn("Do not judge this release by UTMOS. On this stack UTMOS rewards longer silences, "
               'so trimming pauses <i>lowers</i> the score while making the audio better. The '
               'decision was made on the physical measurement and a listening check instead.')
        + '</section>'

        '<section class="chapter" id="beyond">'
        '<h2 id="beyond">Deliverables that are not weights</h2>'
        '<div class="grid three">'
        '<div class="card"><span class="tag">in the browser</span><h4>A demo that runs the same '
        'file</h4><p>The int8 graph runs in a browser tab through WebAssembly - no server. The '
        'Chinese reading step is ported to JavaScript and verified character for character '
        'against the Python one.</p></div>'
        '<div class="card"><span class="tag">in the repository</span><h4>A reproducible '
        'benchmark</h4><p>400 fixed sentences, five engines, stored per-sentence scores, and a '
        'harness that refuses to measure on a busy machine.</p></div>'
        '<div class="card"><span class="tag">for reviewers</span><h4>Frozen manifests</h4>'
        '<p>Every published number is pinned to a file hash, so "the model changed" is a '
        'checkable statement rather than a claim in a changelog.</p></div>'
        '</div></section>'
    )
    return page_layout(body, blob), ""


def page_limits():
    reset_figs()
    blob = (
        '<div class="page-head">'
        '<div class="eyebrow">Chapter 06 - Limits</div>'
        '<h1>What it cannot do, and how to read numbers</h1>'
        '<p class="lede">A benchmark is a claim with a shape. This chapter lists the edges of '
        'this model, then explains the four measurements used everywhere else on the site.</p>'
        '</div>'
    )

    terms = [
        ("phoneme", "The smallest unit of sound that distinguishes words. Mandarin syllables also "
                    "carry a tone; English syllables carry stress."),
        ("G2P", "Grapheme-to-phoneme: the program that turns written text into phonemes. A "
                "separate pip package here, not part of the model file."),
        ("distillation", "Training a small model to imitate a larger one&rsquo;s outputs and "
                         "internal measurements. The ceiling is the teacher."),
        ("hot start", "Initialising training from another model&rsquo;s weights instead of "
                      "random values, so the model does not relearn what is already known."),
        ("int8", "Storing each weight in one byte instead of four. The file shrinks about 4x; "
                 "the arithmetic still runs in 32-bit float."),
        ("CER / WER", "Character error rate and word error rate: the edit distance between what "
                      "was said and what a speech recogniser heard, divided by the length of the "
                      "reference. Lower is better."),
        ("UTMOS", "An automated naturalness score trained on human ratings. Useful inside one "
                  "instrument, not comparable across projects - and on this stack it rewards "
                  "longer silences."),
        ("CAM++ speaker similarity", "Cosine similarity between speaker embeddings. 0.94 here "
                                     "means the student sounds like the teacher&rsquo;s voice; "
                                     "1.0 would be identical."),
        ("real-time factor (RTF)", "Seconds of audio produced per second of wall clock. 35x "
                                   "means thirty-five seconds of speech per second of compute."),
        ("held-out set", "Sentences never seen during training. Every number on this site comes "
                         "from held-out sentences."),
        ("peak RSS", "The largest amount of memory the whole process used. Not the model file."),
        ("baseline manifest", "A frozen file listing hashes and key numbers for a release, so a "
                              "later run can prove nothing drifted."),
    ]

    body = (
        '<section class="chapter" id="nots">'
        '<h2 id="nots">Five things this model is not</h2>'
        '<div class="grid two">'
        '<div class="card"><span class="tag">1</span><h4>Not end-to-end</h4><p>Text goes through '
        'a real reading front end. That is where most of the memory goes, and it is the part '
        'that decides whether a date is read correctly.</p></div>'
        '<div class="card"><span class="tag">2</span><h4>Not a voice cloner</h4><p>Two fixed '
        'voices, no speaker embedding, no adaptation. Any voice it speaks is one it inherited '
        'from the teacher.</p></div>'
        '<div class="card"><span class="tag">3</span><h4>Not better than its teacher</h4>'
        '<p>Naturalness stays about 0.38 MOS below. It can be more accurate on the input, never '
        'more natural in the output.</p></div>'
        '<div class="card"><span class="tag">4</span><h4>Not measured by humans</h4><p>No MOS '
        'panel was run. All naturalness numbers are automated proxies, and are labelled that '
        'way wherever they appear.</p></div>'
        '<div class="card"><span class="tag">5</span><h4>Not for long-form text</h4><p>Beyond '
        'about 250 phonemes a sentence leaves the training distribution. Divide long text into '
        'sentences; the runtime does this for you.</p></div>'
        '<div class="card"><span class="tag">6</span><h4>Not a verified broadcast system</h4>'
        '<p>A 7.9 M student is not a safety-critical announcement channel. Keep a human in the '
        'loop where correctness matters.</p></div>'
        '</div></section>'

        '<section class="chapter" id="utmos">'
        '<h2 id="utmos">The UTMOS trap</h2>'
        '<div class="prose">'
        '<p>UTMOS is an automatic estimate of naturalness. On this project it was measured '
        'against pause length, and the result is uncomfortable: the longer the silence, the '
        'higher the score.</p>'
        '<p>The practical rule that follows: any change whose purpose is to <b>remove</b> dead '
        'air cannot be judged by UTMOS, because the metric will call it a regression. Those '
        'changes are judged by the physical quantity (how long the pause is), by a proof that '
        'speech samples were not touched, and by listening.</p>'
        '</div>'
        + fig("UTMOS versus pause length",
              '<div class="chart" data-chart="silence"></div>',
              'Four versions of one audio set differing only in the inserted pause. The score '
              'rises monotonically (correlation +0.977) even though the shorter version is the '
              'one a listener prefers. Reported here so that no reader mistakes a UTMOS gain for '
              'a quality gain.',
              table_html=data_table("pause", "UTMOS22", [
                  (str(g) + " ms", "%.4f" % m) for g, m in FACTS["silence_mos"]])) +
        '</section>'

        '<section class="chapter" id="uncertainty">'
        '<h2 id="uncertainty">Small samples, small differences</h2>'
        '<div class="prose">'
        '<p>With 100 sentences, one sentence worth of difference moves a word error rate by '
        'about one percentage point. A 0.1-point gap between two systems is not evidence; a '
        '2-point gap is. The Mandarin set (200 sentences) is tighter but still nowhere near '
        'resolving the differences you see in the third decimal of a table.</p>'
        '<p>The project handles this the boring way: it fixes thresholds <i>before</i> running '
        'an experiment, and reports "not proven" rather than "no difference" when a measurement '
        'cannot decide.</p>'
        '</div>' + plain("A benchmark cannot prove two systems are equal. It can only fail to "
                         "prove they differ. Read every small gap as silence, not as a tie.") +
        '</section>'

        '<section class="chapter" id="failure">'
        '<h2 id="failure">Failure modes you will actually hit</h2>'
        '<div class="qa">'
        '<details><summary>The first call is slow</summary><div class="a"><p>About 2.4 seconds: '
        'it imports the reading front end and warms the graph. Every later call on the same '
        'process is fast. Warm it once at startup rather than on the first user request.</p>'
        '</div></details>'
        '<details><summary>Memory is far above the file size</summary><div class="a"><p>See the '
        '<a href="model.html#size">model chapter</a>. Mandarin needs about 567 MB; a bilingual '
        'process peaks near 1.5 GB because both front ends stay resident. If memory is the '
        'constraint, feed phonemes directly.</p></div></details>'
        '<details><summary>A character is read with the wrong tone</summary><div class="a">'
        '<p>Polyphones (characters with several readings) are decided from context by a large '
        'dictionary. It is right most of the time and wrong on names and rare words. There is an '
        'optional reading layer for the known cases; it is off by default because it changes '
        'what the model says.</p></div></details>'
        '<details><summary>Something in the input is dropped silently</summary><div class="a">'
        '<p>In the default strict mode a symbol that cannot be read raises an error instead of '
        'being deleted - that is deliberate, because a silently dropped word is worse than a '
        'loud failure. Tolerant mode repairs what it can and records what it removed in '
        '<span class="mono">tts.last_dropped</span>.</p></div></details>'
        '<details><summary>Two runs of the same text do not match</summary><div class="a"><p>'
        'They should, byte for byte, for the same voice and seed. If they do not, check that the '
        'noise seed is fixed and that speed and voice are identical.</p></div></details>'
        '<details><summary>The audio gets worse when I raise speed</summary><div class="a"><p>'
        'Speed stretches the predicted durations. Well outside 0.8-1.2 the rhythm degrades, '
        'because the training data has one rate.</p></div></details>'
        '</div></section>'

        '<section class="chapter" id="glossary">'
        '<h2 id="glossary">Glossary</h2>'
        '<p class="lead-in">Every term used on this site, in one place, so the earlier chapters '
        'can stay readable.</p>'
        '<dl class="terms">' + "".join(
            '<div><dt>' + esc(t) + '</dt><dd>' + d + '</dd></div>' for t, d in terms)
        + '</dl></section>'

        '<section class="chapter" id="sources">'
        '<h2 id="sources">Where every number comes from</h2>'
        + table(["claim", "source file"], [
            (["weight file size, parameters, opset", "<span class=\"mono\">release/README.md"
              "</span>"], ""),
            (["600-sentence comparison with the teacher, speed, memory",
              "<span class=\"mono\">README.md</span> (Evaluation)"], ""),
            (["400-sentence horizontal benchmark, per-category scores",
              "<span class=\"mono\">release/benchmarks/table.json</span>"], ""),
            (["install size in four columns",
              "<span class=\"mono\">release/benchmarks/sizes.json</span>"], ""),
            (["corpus size, hot start, training stages",
              "<span class=\"mono\">release/README.md</span> (Training and distillation)"], ""),
            (["version history and what each release claimed",
              "<span class=\"mono\">CHANGELOG.md</span>"], ""),
            (["UTMOS versus pause length",
              "<span class=\"mono\">reference/research/runtime-join-tolerance.md</span>"], ""),
            (["rejected experiments and their verdicts",
              "<span class=\"mono\">ROADMAP.md</span>, <span class=\"mono\">reference/research/"
              "</span>"], ""),
        ]) +
        note('The site itself is generated: <span class="mono">python3 docs/presentations/tools/'
             'build_site.py</span> rewrites these pages from the JSON and the constants above. '
             'A CI gate fails if the committed pages and the sources disagree.') +
        '</section>'
    )
    return page_layout(body, blob), ""
