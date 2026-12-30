"""Mandarin prosody helper: merge over-segmented single-syllable words in a bopomofo phoneme string.

Why this exists (evidence: reference/research/data-eval.md section G):
misaki's zh G2P runs jieba, then joins words with '/'. jieba's general-purpose dictionary splits common
collocations into single characters -- "会议定在下周三下午三点" becomes 会议|定|在|下|周三|下午|三点 -- and
the teacher spends ~50 ms at every '/' (12% of all tokens, 8.8% of all audio). Those 50 ms are NOT silence
(median energy = 29.5% of a phoneme frame, p90 = 103.9%), so they cannot simply be cut out; the only honest
lever is to give the model FEWER boundaries, i.e. merge runs of single-syllable words.

Rule: a run of consecutive one-syllable words is merged into one word, capped at `max_run` syllables so
that a whole clause cannot collapse into a single word. Two-syllable-and-longer words are never touched.

The same function must be used when generating the corpus and when synthesising at deployment time,
otherwise the student sees a boundary distribution it was not trained on (AGENTS.md 风9 / #4).

usage:
  from zh_seg import merge_single_syllable_runs
  ps2 = merge_single_syllable_runs(ps)          # 会议/定/在/下/周三 -> 会议/定在下/周三
"""
TONES = set("12345")


def syllables(word):
    """Syllable count of one bopomofo word = number of tone digits it contains."""
    return sum(1 for c in word if c in TONES)


def merge_single_syllable_runs(ps, max_run=3, sep="/", sep_out=None):
    """Merge consecutive 1-syllable words (up to max_run syllables) into one word.

    ps: the phoneme string as produced by misaki  (e.g. "ㄏ为4ㄧ4/ㄉ应4/ㄗㄞ4/…")
    Returns a phoneme string with the same symbols in the same order, only some '/' removed.
    """
    sep_out = sep if sep_out is None else sep_out
    if sep not in ps:
        return ps
    words = ps.split(sep)
    out = []
    run = []                     # syllables accumulated in the current mergeable run

    def flush():
        if run:
            out.append("".join(run))
            run.clear()

    for w in words:
        n = syllables(w)
        if n == 1:
            if run and len(run) >= max_run:
                flush()
            run.append(w)
        else:
            flush()
            out.append(w)
            run.clear()
    flush()
    return sep_out.join(out)


def stats(ps, sep="/"):
    """(n_tokens, n_words, n_separators, n_single_syllable_words) -- for before/after reporting."""
    words = ps.split(sep) if sep in ps else [ps]
    return dict(tokens=len(ps), words=len(words), separators=len(words) - 1,
                single_syllable=sum(1 for w in words if syllables(w) == 1),
                syllables=sum(syllables(w) for w in words))
