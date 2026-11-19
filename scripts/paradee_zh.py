"""Bilingual (English + Mandarin, including sentences that mix them) runtime for our exported
Paradee graph. Pure onnxruntime + misaki; no torch needed to synthesize.

This is our fork of vendor/paradee/paradee/tts.py, kept in scripts/ because AGENTS.md #3 forbids
editing vendor/. Differences that matter:

  * Mandarin G2P: misaki.zh.ZHG2P(version="1.1") with an `en_callable` that phonemizes in-sentence
    English with misaki's English G2P. AGENTS.md #4: without it every English word in a Chinese
    sentence is silently dropped (`❓`) -- the audio just misses those words.
  * OOV is an ASSERTION at inference as well as at corpus time (AGENTS.md #2). Upstream silently
    filters `if c in self.vocab`; a typo in a front end would then be an inaudible hole.
  * Sentence splitting understands 。！？…；（Chinese) as well as .!?… .
  * Chunking cuts on a phoneme boundary: a Chinese sentence has few spaces, so upstream's
    `ps.rfind(" ", 0, 510)` can return -1 and then hard-cut mid-syllable.
  * The graph exposes `durations` as a real output (see scripts/export_paradee_zh_en.py), so
    with_timestamps() does not depend on an internal node name like "/Clip_output_0".
    Timestamps for Mandarin are word-level-approximate: misaki's zh G2P returns no per-word tokens,
    so the durations are spread over the sentence's characters in proportion to their phoneme count.
  * P4 (deterministic inference): the v1.0 graph drew its excitation noise with `torch.randn_like`
    INSIDE the head, so the same phonemes twice gave different audio (measured max|dw| 0.13-0.24,
    0.12-0.38 UTMOS between two calls of one sentence). The P4 graph instead takes that noise as a
    4th input, and this runtime supplies it from `excitation_noise()`: iid N(0,1) exactly as in
    training, but seeded by (PARADEE_ZH_NOISE_SEED, phonemes, voice row, speed). Two calls of the
    same request are therefore byte-identical. The v1.0 graph still loads and behaves as before --
    the feed only grows when the session actually declares a `noise` input.

usage:
  from paradee_zh import ParadeeZhEn
  tts = ParadeeZhEn("models/paradee_zh_en/paradee_int8.onnx", "data/config_zh.json")
  wav = tts("帮我 check 一下 latency。", voice="zh")   # any voice of the package, or omit it
  wav, words = tts.with_timestamps("hello there", voice="af_heart")
"""
import json, math, os, re, warnings, zlib
import numpy as np
import onnxruntime as ort

SAMPLE_RATE = 24000
MAX_PHONEMES = 510
FRAME_HOP = 600              # samples per duration frame = 2 * vhead.FHOP (300); sum(durations) * FRAME_HOP == len(wave)
# P4: deterministic excitation. The seed is part of the deployed contract -- change it and every
# waveform changes (still deterministically). Override for A/B, not for shipping.
NOISE_SEED = int(os.environ.get("PARADEE_ZH_NOISE_SEED", "20261115"))
# noise frames per phoneme-token. Measured on 400 (held-out sentence, voice) pairs with the shipped
# weights: p50 2.49, p95 2.74, p99 2.80, max 2.82 -> 4.0 is a 42% margin. If a longer utterance ever
# exceeds it the GRAPH tiles the buffer (deterministic, noise repeats once) instead of failing.
NOISE_FRAMES_PER_TOKEN = 4.0
NOISE_MIN_FRAMES = 32
_warned_short_noise = False


def excitation_noise(phonemes, voice_row, speed, n_tokens, seed=None):
    """The head's excitation noise as a pure function of the request.

    iid standard normal, the same distribution the model was trained with -- only the SOURCE is now
    seeded instead of `torch.randn_like` inside the graph. Deterministic across processes and
    platforms (numpy PCG64 + SeedSequence, not Python's randomised hash()).

    Length comes from the token count because the exact length is 600 * sum(durations) and the
    durations are predicted by the text side: asking the graph for them in a first pass costs a full
    forward (ORT does not prune per requested output: 179 vs 192 ms measured), which would nearly
    double TTFC. So we send a padded buffer and let the graph Slice/Tile it to the exact length.
    """
    seed = NOISE_SEED if seed is None else seed
    frames = int(math.ceil(NOISE_FRAMES_PER_TOKEN * max(n_tokens, 1) / max(float(speed), 0.25))) + NOISE_MIN_FRAMES
    rng = np.random.default_rng([int(seed), zlib.crc32(phonemes.encode("utf-8")),
                                 int(voice_row), int(round(float(speed) * 1000))])
    return rng.standard_normal((1, frames * FRAME_HOP), dtype=np.float32)


def split_sentences(text):
    """Sentence split that does not cut through numbers or dotted tokens.

    A '.' ends a sentence only when the next character is not alphanumeric, so "3.5%", "v1.2.3" and
    ".env" survive while "Hello. World." still splits. CJK terminators (。！？；…) always split.
    """
    out, buf = [], []
    i, n = 0, len(text)
    while i < n:
        cut = False
        c = text[i]
        if c == ".":
            nxt = text[i + 1] if i + 1 < n else ""
            cut = not nxt.isalnum()
        else:
            cut = c in "。！？；;!?…\n"
        buf.append(c)
        i += 1
        if cut:
            seg = "".join(buf).strip()
            if seg:
                out.append(seg)
            buf = []
    seg = "".join(buf).strip()
    if seg:
        out.append(seg)
    return out


# --- text normalisation ---------------------------------------------------------------------------
# Input patterns the Mandarin G2P gets measurably wrong (runtime-contract-audit.md §5, §11):
#   currency   "¥1,280"  -> OOVError (the symbol has no phonemes; a loud failure, but a failure)
#   thousands  "1,280"   -> read as "one ... 280" (the comma survives into the phoneme stream)
#   ISO dates  "2024-03-05" -> "2024" + "negative three" + "negative five"
#   symbols    "-5℃"/"3×5"/"≈20" -> OOVError on ℃ ‰ ≤ ≥ ≈ × ÷ or a wrong reading
#   phone/IDs  "13800138000", "010-6234-5678" -> read as 一百三十八亿… instead of digit by digit
#   ranges     "3-5天" -> "三负五" (hyphen read as a minus sign)
#   clock      "9:30" -> the colon is dropped
# Each is rewritten into a form the G2P already reads correctly ("1280元", "2024年3月5日",
# "负5摄氏度", "13800138000" digit-by-digit, "3到5天", "9点30分").
# Ordinary Chinese/English text is returned byte-identical, so this cannot change existing behaviour.
# NOTE: the corpus generator wraps its G2P with this same function, so a future corpus rebuild shares it.
_CURRENCY = {"HK$": "港元", "US$": "美元", "¥": "元", "￥": "元", "$": "美元", "€": "欧元", "£": "英镑"}
_NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_ISO_DATE = re.compile(r"(?<!\d)(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?!\d)[ \t]*")
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_CURRENCY_NUM = re.compile("(" + "|".join(re.escape(k) for k in sorted(_CURRENCY, key=len, reverse=True)) + r")\s*(" + _NUM + ")")


_SYMBOLS = {"℃": "摄氏度", "℉": "华氏度", "‰": "千分之", "°": "度", "×": "乘以", "÷": "除以",
            "≈": "约", "≤": "小于等于", "≥": "大于等于", "±": "正负", "→": "到", "～": "到", "~": "到"}
_SYMBOLS_RE = re.compile("|".join(re.escape(k) for k in sorted(_SYMBOLS, key=len, reverse=True)))
_CN_DIGIT = "零一二三四五六七八九"
# identifier-like digit runs: a phone/order number is read digit by digit, a quantity is not.
_PHONE_GROUPS = re.compile(r"(?<![\d.])0?\d{2,4}(?:-\d{3,5}){1,3}(?![\d.])")   # 010-6234-5678, 400-800-1234
_LONG_DIGITS = re.compile(r"(?<![\d.])\d{10,}(?![\d.])")                       # 13800138000, 20240305001
_RANGE = re.compile(r"(?<=\d)\s*[-–—]\s*(?=\d)")                               # 3-5 -> 3到5 (after phones)
_NEGATIVE = re.compile(r"(?<![\d.\w])-(?=\d)")                                  # -5 -> 负5
_CLOCK = re.compile(r"(?<!\d)(\d{1,2}):(\d{2})(?![\d:])")                       # 9:30 -> 9点30分


def _digit_by_digit(m):
    return "".join(_CN_DIGIT[int(c)] for c in m.group(0) if c.isdigit())


def normalize_text(text, lang="zh"):
    """Rewrite the patterns above into what the G2P reads correctly; everything else is untouched.

    `lang` gates the rules: every rewrite below emits MANDARIN characters (元 / 到 / 负 / 点),
    so applying it to English text corrupts it -- "$ 31 million" became "31美元 million", and
    "2013 - 2015" became "2013到2015" (24/8,000 sentences = 0.30% of the en bucket). The English
    G2P (misaki) already reads currency and ranges correctly, so non-zh callers must pass their
    language and get the text back verbatim. Default stays "zh" so old call sites are unchanged.
    """
    lk = str(lang).lower()
    if not (lk.startswith("zh") or lk in ("z", "cmn")):
        return text
    if (not any(c in text for c in "¥￥$€£") and "," not in text and not _ISO_DATE.search(text)
            and not _SYMBOLS_RE.search(text) and not _PHONE_GROUPS.search(text)
            and not _LONG_DIGITS.search(text) and not re.search(r"\d\s*[-–—]\s*\d", text)
            and not re.search(r"(?<![\d.\w])-\d", text) and not _CLOCK.search(text)):
        return text                                         # fast path: nothing to do
    text = _ISO_DATE.sub(lambda m: f"{m.group(1)}年{int(m.group(2))}月{int(m.group(3))}日", text)
    text = _CURRENCY_NUM.sub(lambda m: m.group(2).replace(",", "") + _CURRENCY[m.group(1)], text)
    text = _THOUSANDS.sub("", text)
    text = _SYMBOLS_RE.sub(lambda m: _SYMBOLS[m.group(0)], text)
    text = _PHONE_GROUPS.sub(_digit_by_digit, text)         # before the range rule: a phone's '-' is not a range
    text = _LONG_DIGITS.sub(_digit_by_digit, text)
    text = _CLOCK.sub(lambda m: f"{m.group(1)}点整" if m.group(2) == "00" else f"{m.group(1)}点{m.group(2)}分", text)
    text = _RANGE.sub("到", text)
    return _NEGATIVE.sub("负", text)


class OOVError(AssertionError):
    pass


class ParadeeZhEn:
    def __init__(self, model_path, config_path, threads=1, provider="CPUExecutionProvider"):
        cfg = json.load(open(config_path, encoding="utf-8"))
        self.vocab = cfg["vocab"]
        self.voices = cfg["voices"]
        self.languages = cfg.get("languages", {})
        self.sample_rate = cfg.get("sample_rate", SAMPLE_RATE)
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.inter_op_num_threads = 1
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session = ort.InferenceSession(model_path, so, providers=[provider])
        self._out_names = [o.name for o in self.session.get_outputs()]
        # P4: the new graph declares a 4th input `noise`; the v1.0 graph does not and draws its own.
        # One code path, decided by the artifact, so old and new artifacts both run through this class.
        self._noise_in = any(i.name == "noise" for i in self.session.get_inputs())
        self._g2p = {}

    @classmethod
    def phonemize_only(cls, config_path="data/config_zh.json"):
        """Config + G2P only, NO onnxruntime session -- for the G4 G2P parity gate.

        Deploy-time G2P has to match the G2P that produced the distillation corpus character for
        character (plan risk "风9": a mismatch took WER from 2% to 31%), and that parity can be
        checked without a graph, because everything `phonemize()` touches is the config plus
        misaki: `vocab` / `voices` / `languages` / `_g2p`. `session` and `_out_names` stay unset, so
        synthesis methods are unusable on such an instance -- by design (see scripts/g2p_consistency.py).
        `__init__` is deliberately left untouched, so nothing about the deployment path changes.
        """
        self = cls.__new__(cls)
        cfg = json.load(open(config_path, encoding="utf-8"))
        self.vocab = cfg["vocab"]
        self.voices = cfg["voices"]
        self.languages = cfg.get("languages", {})
        self.sample_rate = cfg.get("sample_rate", SAMPLE_RATE)
        self._g2p = {}
        return self

    # ---------------------------------------------------------------- G2P
    # English front-end policy: the spacy-based G2P (misaki.en imports spacy, which pulls in
    # torch) is ONLY needed when English actually appears. For pure-Chinese sessions the caller
    # used to pay ~330 MB RSS and an extra ~4 s for a front-end it never uses. Keep the exact
    # same code path, but build it on first use (lazy), not at import/`g2p()` time.
    # PARADEE_ZH_EN_BACKEND: "spacy" (default) | "espeak" (experiments; espeak-only English G2P
    #   via espeakng-loader, torch never enters the process; phonemes for full sentences match
    #   the spacy path, but single weak-form words such as "a"/"I" may differ -- see
    #   .tmp/bench/lever2/espeak_probe.out and reference/research/runtime-slimming-plan.md §4).
    def _make_en_callable(self):
        backend = os.environ.get("PARADEE_ZH_EN_BACKEND", "spacy")
        if backend == "espeak":
            from misaki import espeak

            class _Tok:
                """Minimal MToken-alike: EspeakFallback reads token.text."""
                def __init__(self, t):
                    self.text = t

            def call(t):
                holder = getattr(self, "_en_backend", None)
                if holder is None:
                    self._en_backend = holder = espeak.EspeakFallback(british=False)
                ps, _rating = holder(_Tok(t))
                return ps or ""
            return call
        # spacy backend (v1.2 behavior), built on first use
        def call(t):
            holder = getattr(self, "_en_backend", None)
            if holder is None:
                from misaki import en, espeak
                self._en_backend = holder = en.G2P(
                    trf=False, british=False,
                    fallback=espeak.EspeakFallback(british=False), unk="")
            return holder(t)[0]
        return call

    def _reduce_large_pinyin(self):
        """C2 (opt-in): swap pypinyin's 411,957-phrase disambiguation table for the
        corpus-derived subset (28,306 entries; every phrase that actually occurs in
        `data/sents/{zh,cs}.json`). Saves ~200 MB RSS and ~10 s at build.

        The reduced table is BYTE-IDENTICAL for all text covered by the corpus (it is a
        strict superset of what the corpus can trigger). It is NOT identical in general:
        out-of-corpus polyphones fall back to pypinyin's single-character defaults
        (usually worse). Enable only knowingly; see reference/research/runtime-slimming-plan.md §4 (C2).
        Controlled by PARADEE_ZH_REDUCED_PINYIN=1. Data file: scripts/large_pinyin_corpus.json
        (regenerate with .tmp/bench/lever2/prune_large_pinyin4.py).
        """
        os.environ["PARADEE_ZH_REDUCED_PINYIN"] = "0"  # don't recurse if misaki reimports us
        here = os.path.dirname(os.path.abspath(__file__))
        pruned_path = os.path.join(here, "large_pinyin_corpus.json")
        if not os.path.exists(pruned_path):
            pruned_path = os.path.join(here, "..", "data", "large_pinyin_corpus.json")
        with open(pruned_path, encoding="utf-8") as f:
            pruned = json.load(f)
        import importlib, sys as _sys, types
        shim = types.ModuleType("pypinyin_dict.phrase_pinyin_data.large_pinyin")
        shim.phrases_dict = pruned

        def load():
            from pypinyin import load_phrases_dict
            load_phrases_dict(pruned)
        shim.load = load
        _sys.modules["pypinyin_dict.phrase_pinyin_data.large_pinyin"] = shim
        importlib.invalidate_caches()

    def g2p(self, voice):
        lang = self.voice_lang(voice)
        if lang not in self._g2p:
            if lang == "zh":
                if os.environ.get("PARADEE_ZH_REDUCED_PINYIN") == "1":
                    self._reduce_large_pinyin()
                from misaki import zh
                self._g2p[lang] = zh.ZHG2P(version="1.1", en_callable=self._make_en_callable())
                # OPT-IN reading revision (R8 Tier 1, default OFF): fix pypinyin's single-character
                # default for 为 (wei4 -> wei2; the copula "X 为 Y" is the dominant case in Chinese).
                # Must run AFTER construction -- `ZHFrontend.__init__` calls `large_pinyin.load()`,
                # which would overwrite the patches (see scripts/g2p_reading.py).
                if os.environ.get("PARADEE_ZH_READING_REV") == "1":
                    import g2p_reading
                    # enable() = install the pronoun-aware frontend FIRST (its __init__ reloads
                    # large_pinyin), THEN patch the dictionaries. Doing it the other way round lets
                    # the reload overwrite 为着/更为 (measured).
                    g2p_reading.enable(self._g2p[lang])
                    self.reading_rev = True
                    # B1 layer (scripts/g2p_b1.py): tone_sandhi over-neutralisation + a few POS
                    # defaults + the 18-entry phrase supplement. Must also run AFTER construction and
                    # must wrap the front end (not subclass it), for the same large_pinyin.load()
                    # reason. DEFAULT OFF on purpose: the shipped 24,022-row corpus was generated
                    # without it, and g2p_consistency's shard cross-check compares the stored corpus
                    # with the CURRENT G2P (a default-on layer would make that check fail by design).
                    # v1.1.1 therefore turns it on with PARADEE_ZH_READING_REV=1 PARADEE_B1=1 (both
                    # sides -- runtime AND corpus generator -- read the same flag); the v1.2 corpus
                    # rebuild is what lets this become the default.
                    import g2p_b1
                    if g2p_b1.enabled():
                        g2p_b1.install(self._g2p[lang])
                        self.b1 = True
            else:
                # English voice: build the English G2P eagerly (it is the language), preserving
                # previous behavior exactly.
                from misaki import en, espeak
                self._g2p[lang] = en.G2P(trf=False, british=str(lang).endswith("gb"),
                                         fallback=espeak.EspeakFallback(british=str(lang).endswith("gb")), unk="")
        return self._g2p[lang]

    def resolve_voice(self, voice):
        """Accept a voice name or a logical language tag.

        'zh' / 'cs' -> the package's Mandarin voice, 'en' -> its English voice, so deployment code
        never has to hardcode a teacher voice name (AGENTS.md #7: a renamed voice must not require
        an app change). An unknown name still raises instead of silently falling back to row 0.
        """
        if voice in self.voices:
            return voice
        if not voice:
            raise ValueError(f"empty voice; this model has {self.voices}")
        want = "zh" if voice == "cs" else str(voice)
        for v in self.voices:
            tag = str(self.languages.get(v, "")).lower()
            if tag.startswith(want) or (want == "zh" and tag == "z"):
                return v
        raise ValueError(f"no voice {voice!r}; this model has {self.voices} "
                         f"(languages {self.languages})")

    def voice_lang(self, voice):
        voice = self.resolve_voice(voice)
        if voice not in self.voices:
            raise ValueError(f"no voice {voice!r}; this model has {self.voices}")
        tag = self.languages.get(voice, "")
        if tag.startswith("zh") or tag == "z":
            return "zh"
        if tag.startswith("en"):
            return "en-gb" if "gb" in tag else "en-us"
        return tag or "en-us"

    def phonemize(self, text, voice):
        ps, tokens = self.g2p(voice)(normalize_text(text, self.voice_lang(voice)))
        self.assert_vocab(ps, text)
        return ps, tokens

    def assert_vocab(self, ps, text=""):
        bad = sorted({c for c in ps if c not in self.vocab})
        if bad:
            raise OOVError(f"phonemes {bad!r} are not in the vocabulary (text={text!r}, ps={ps!r}). "
                           f"This would be a silent hole in the audio; fix the G2P/front end instead.")

    # ------------------------------------------------------------- synthesis
    def _chunks(self, sentence, voice):
        ps, tokens = self.phonemize(sentence, voice)
        for chunk in self._split(ps):
            yield chunk, tokens

    @staticmethod
    def _split(ps):
        """Cut a phoneme string into <= MAX_PHONEMES pieces without breaking a syllable."""
        while len(ps) > MAX_PHONEMES:
            cut = ps.rfind(" ", 0, MAX_PHONEMES)          # a word boundary if there is one
            if cut < MAX_PHONEMES // 3:
                cut = ps.rfind("/", 0, MAX_PHONEMES)      # Mandarin word separator
            if cut < MAX_PHONEMES // 3:
                cut = MAX_PHONEMES                        # last resort: hard cut
            yield ps[:cut]
            ps = ps[cut:].lstrip(" /")
        if ps:
            yield ps

    def _run(self, phonemes, speed, voice):
        voice = self.resolve_voice(voice)
        ids = [0] + [self.vocab[c] for c in phonemes] + [0]
        feed = {"input_ids": np.array([ids], dtype=np.int64),
                "speed": np.array([speed], dtype=np.float32)}
        voice_row = self.voices.index(voice) if voice in self.voices else 0
        if len(self.voices) > 1:
            feed["voice"] = np.array([voice_row], dtype=np.int64)
        if getattr(self, "_noise_in", False):
            feed["noise"] = excitation_noise(phonemes, voice_row, speed, len(ids))
        out = self.session.run(None, feed)
        wave = out[0][0]
        durs = out[1].reshape(-1).astype(np.int64) if len(out) > 1 else None
        if "noise" in feed and durs is not None and int(durs.sum()) * FRAME_HOP > feed["noise"].shape[1]:
            global _warned_short_noise
            if not _warned_short_noise:
                _warned_short_noise = True
                warnings.warn(f"noise buffer short ({feed['noise'].shape[1]} samples for "
                              f"{int(durs.sum()) * FRAME_HOP} needed): the graph tiled it. Deterministic, "
                              f"but raise NOISE_FRAMES_PER_TOKEN if this happens in production.")
        if durs is not None:
            assert int(durs.sum()) * FRAME_HOP == len(wave), \
                f"duration/audio mismatch: {int(durs.sum())} frames vs {len(wave)} samples"
        return wave, durs, ids

    def __call__(self, text, voice=None, speed=1.0):
        parts = [w for _, w in self.stream(text, voice, speed)]
        return np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)

    def stream(self, text, voice=None, speed=1.0):
        """Yield (segment_text, waveform) per sentence (and per <=MAX_PHONEMES chunk).

        Why this exists: the graph is not streaming, so `__call__` returns only after the WHOLE input is
        synthesised. On a 25.8 s paragraph that is ~697 ms of silence before the first sample; a 60 s one
        is ~1.67 s. Yielding per sentence brings time-to-first-audio down to the first sentence's own
        cost (~327 ms / ~172 ms measured), and the total duration only grows 1-2 % because the per-call
        fixed cost is <10 ms and each token costs 0.42 ms
        (numbers: reference/research/runtime-contract-audit.md section 4).

        The concatenation of this generator is byte-for-byte the same audio `__call__` returns, and with
        the P4 graph both are byte-for-byte reproducible (v1.0 artifacts still have the old
        `RandomNormalLike` excitation: max|dw| ~0.12-0.24 between any two calls).
        """
        voice = self.resolve_voice(voice or self.voices[0])
        for sentence in self._sentences(text or ""):
            ps = self.phonemize(sentence, voice)[0]
            for chunk in self._split(ps):
                yield sentence, self._run(chunk, speed, voice)[0]

    def synth_phonemes(self, phonemes, voice=None, speed=1.0):
        """Waveform for an already-phonemised string. Used by the golden check to feed the SAME phonemes
        to every voice row: that is the only way to test "does voice=k really select style row k"
        without the G2P language getting in the way (Chinese text through an English G2P is empty)."""
        voice = self.resolve_voice(voice or self.voices[0])
        self.assert_vocab(phonemes)
        parts = [self._run(ps, speed, voice)[0] for ps in self._split(phonemes)]
        return np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)

    def with_timestamps(self, text, voice=None, speed=1.0):
        """(waveform, [(text, start, end)]) -- English is word-accurate (misaki tokens), Mandarin is
        per-character approximate because ZHG2P returns no per-word tokens."""
        voice = self.resolve_voice(voice or self.voices[0])
        lang = self.voice_lang(voice)
        parts, words, offset = [], [], 0.0
        for sentence in self._sentences(text):
            ps, tokens = self.phonemize(sentence, voice)
            chunk_ps = list(self._split(ps))
            per_chunk = None
            if tokens is not None:      # English: tokens carry their own phoneme strings
                per_chunk = list(self._token_chunks(tokens))
            for i, cp in enumerate(chunk_ps):
                wave, durs, _ = self._run(cp, speed, voice)
                if durs is not None:
                    if lang == "zh":
                        words += self._zh_words(sentence, cp, durs, offset, language=lang)
                    elif per_chunk and i < len(per_chunk):
                        words += [(w, offset + s, offset + e)
                                  for w, s, e in self._word_times(per_chunk[i], durs)]
                offset += len(wave) / self.sample_rate
                parts.append(wave)
        return (np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)), words

    # --------------------------------------------------------------- helpers
    @staticmethod
    def _sentences(text):
        return split_sentences(text)

    @staticmethod
    def _token_chunks(tokens):
        chunk = []
        for t in tokens:
            if chunk and len("".join(x.phonemes for x in chunk + [t])) > MAX_PHONEMES:
                yield chunk
                chunk = []
            chunk.append(t)
        if chunk:
            yield chunk

    @staticmethod
    def _word_times(tokens, durs):
        """Kokoro's half-frame bookkeeping, with the pad tokens at both ends accounted for."""
        if len(durs) < 3:
            return []
        out, i, left = [], 1, 2 * max(0, int(durs[0]) - 3)
        right = left
        for t in tokens:
            if i >= len(durs) - 1:
                break
            n = len(t.phonemes or "")
            if not n:
                if t.whitespace and i + 1 < len(durs):
                    i += 1
                    left = right = right + int(durs[i])
                    i += 1
                continue
            j = i + n
            if j >= len(durs):
                break
            start = left / 80.0                      # upstream join_timestamps: start BEFORE the update
            space = int(durs[j]) if t.whitespace and j < len(durs) else 0
            left = right + 2 * int(durs[i:j].sum()) + space
            right = left + space
            if any(c.isalnum() for c in t.text):
                out.append((t.text, start, left / 80.0))
            i = j + (1 if t.whitespace else 0)
        return out

    @staticmethod
    def _zh_words(sentence, phonemes, durs, offset, language="zh"):
        """Approximate Mandarin timing: split the sentence into characters and give each the share of
        the chunk's voiced frames proportional to its phoneme count. Punctuation gets no time."""
        chars = [c for c in sentence if c.strip()]
        if not chars:
            return []
        n = len(durs)
        # every token has at least one frame; the tokens that are not voices are punctuation and pads
        core = durs[1:-1] if n > 2 else durs
        total = float(core.sum()) or 1.0
        per = total / max(len(chars), 1)
        step = 600 / 24000  # one frame in seconds
        return [(c, offset + k * per * step, offset + (k + 1) * per * step) for k, c in enumerate(chars)]
