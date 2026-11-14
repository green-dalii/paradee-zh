#!/usr/bin/env python
"""g2p_patch.py -- EXPERIMENTAL clause-level Chinese reading frontend (text only, CPU).

Only-one-new-file experiment: it does NOT modify `scripts/paradee_zh.py`,
`scripts/gen_teacher_multi.py`, or the installed `misaki` package.  The variant
is a *subclass* that replaces one thing: how a word's (initial, final) pairs are
produced.

Baseline (`misaki.zh_frontend.ZHFrontend.__call__`): the reading of every jieba
word is read in isolation:

    sub_initials, sub_finals = self._get_initials_finals(word)      # pypinyin on ONE word

Variant (`ClauseReadFrontend`): the *reading channel* is widened to a
punctuation-delimited clause while the *boundary channel* (jieba word
segmentation, POS tags, `/` insertion, punctuation / whitespace handling) is
copied verbatim:

    clause = maximal run of text between two chars of `self.punc`
    read every maximal Han run inside the clause ONCE with
        self._get_initials_finals(han_run)                          # pypinyin on a CLAUSE
    then slice that per-character result by the jieba word's char offsets

so pypinyin's own phrase dictionary gets a longer context than a single jieba
word.  Tone sandhi / erhua still run per word afterwards, unchanged.

Hard contract (asserted by `--selftest`; the whole point is that it CAN fail):
for any text, current and clause phoneme strings have
  * the same length,
  * the same number of `/` separators,
  * the same characters at every punctuation / whitespace position.
Only the phonemes attached to Han characters may differ.

Usage (from the repo root; the training venv is required):
    export HF_HUB_OFFLINE=1
    PY=vendor/paradee/training/.venv/bin/python

    $PY scripts/g2p_patch.py --text "由于热胀冷缩，精确的长度测量需要在确定的温度下进行。"
    $PY scripts/g2p_patch.py --selftest
    $PY scripts/g2p_patch.py --selftest --inject-contract-bug slash   # MUST exit 1
    $PY scripts/g2p_patch.py --file data/sents/zh.json --n 500 --out out/analyze/seg/
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import sys
import time
from collections import Counter

# The teacher weights are already in the local HF cache; never hit the network.
os.environ.setdefault("HF_HUB_OFFLINE", "1")

import jieba.posseg as psg  # noqa: E402  (the inherited code path uses it too)

from misaki.token import MToken  # noqa: E402
from misaki.zh import ZHG2P  # noqa: E402
from misaki.zh_frontend import ZH_MAP, ZHFrontend  # noqa: E402

UNK = "❓"

# --------------------------------------------------------------------------- #
# Han detection for the clause read
# --------------------------------------------------------------------------- #
# pypinyin returns exactly one item per *Han* character, but collapses every
# maximal non-Han run into a single item ("check" -> 1 item, "3.5" -> 1 item).
# We therefore only ever hand pypinyin maximal Han runs; that keeps the returned
# lists one-to-one with characters, which is what makes slicing by word offsets
# exact.
_HAN_RANGES = (
    (0x3400, 0x4DBF),    # CJK ext A
    (0x4E00, 0x9FFF),    # CJK unified ideographs (the range the baseline tests)
    (0xF900, 0xFAFF),    # CJK compatibility ideographs
    (0x20000, 0x2FA1F),  # CJK ext B..F
    (0x30000, 0x3134F),  # CJK ext G/H
)


def is_han(ch: str) -> bool:
    """True if `ch` is a CJK ideograph (the only chars pypinyin reads 1:1)."""
    o = ord(ch)
    for lo, hi in _HAN_RANGES:
        if lo <= o <= hi:
            return True
    return False


# --------------------------------------------------------------------------- #
# The variant
# --------------------------------------------------------------------------- #
class ClauseReadFrontend(ZHFrontend):
    """ZHFrontend with the reading channel decoupled from the boundary channel.

    Only `__call__` (plus three private helpers) are new.  `_get_initials_finals`,
    `_merge_erhua`, `tone_modifier`, `ZH_MAP`, `punc`, `phrases_dict`,
    `must_erhua`, `not_erhua` all come from the parent class unchanged.

    Fallbacks: whenever a jieba word cannot be sliced out of the clause read
    (non-Han word, unrecoverable offset, length mismatch) the word is read
    exactly like the baseline does and the event is counted.  A fallback cannot
    change the output; it only means "this word got no clause context".
    """

    def __init__(self, unk: str = UNK, inject: str | None = None):
        super().__init__(unk=unk)
        self.fallbacks = 0
        self.fallback_reasons: Counter = Counter()
        self.fallback_words: list[tuple[str, str]] = []
        self.clause_reads = 0          # _get_initials_finals calls on Han runs
        self.align_failures = 0        # pypinyin returned != 1 item per Han char
        # `inject` deliberately corrupts the output so that `--selftest` can be
        # shown to actually FAIL.  Modes: None | 'slash' | 'drop' | 'punc'.
        self.inject = inject

    # -- clause read ------------------------------------------------------- #
    def _read_clauses(self, text: str):
        """Per-character (initial, final) for the whole text; None where unread.

        Splitting rule (per spec): clauses are the maximal runs between two
        consecutive characters of the parent class's `self.punc` set.  Inside a
        clause pypinyin is called once per maximal *Han run* (a non-Han char is
        a barrier for pypinyin anyway, so this matches what
        `lazy_pinyin(clause)` does internally, but keeps the alignment exact).
        """
        n = len(text)
        initials: list[str | None] = [None] * n
        finals: list[str | None] = [None] * n
        i = 0
        while i < n:
            if text[i] in self.punc:          # punctuation: boundary, no reading
                i += 1
                continue
            j = i
            while j < n and text[j] not in self.punc:
                j += 1
            # [i, j) is one clause; walk its maximal Han runs
            k = i
            while k < j:
                if not is_han(text[k]):
                    k += 1
                    continue
                m = k
                while m < j and is_han(text[m]):
                    m += 1
                run = text[k:m]
                ri, rf = self._get_initials_finals(run)
                self.clause_reads += 1
                if len(ri) == len(run) and len(rf) == len(run):
                    for t in range(len(run)):
                        initials[k + t] = ri[t]
                        finals[k + t] = rf[t]
                else:                          # pragma: no cover - defensive
                    self.align_failures += 1   # leave None -> per-word fallback
                k = m
            i = j
        return initials, finals

    @staticmethod
    def _word_offsets(seg_cut, text: str):
        """Char span of every jieba word inside `text`; None if unrecoverable."""
        offs: list[tuple[int, int]] = []
        cur = 0
        for word, _pos in seg_cut:
            if not text.startswith(word, cur):
                p = text.find(word, cur)
                if p < 0:
                    return None
                cur = p
            offs.append((cur, cur + len(word)))
            cur += len(word)
        return offs

    def _fallback(self, word: str, reason: str):
        self.fallbacks += 1
        self.fallback_reasons[reason] += 1
        if len(self.fallback_words) < 200:
            self.fallback_words.append((word, reason))
        return self._get_initials_finals(word)

    # -- the override ------------------------------------------------------ #
    # -- phone building (shared by both channels) --------------------------- #
    def _phones(self, sub_initials, sub_finals):
        """The parent's phone/`ZH_MAP` tail, factored out so both channels can be compared."""
        phones = []
        for c, v in zip(sub_initials, sub_finals):
            if c:
                phones.append(c)
            if v and (v not in self.punc or v != c):
                phones.append(v)
        phones = '_'.join(phones).replace('_eR', '_er').replace('R', '_R')
        phones = re.sub(r'(?=\d)', '_', phones).split('_')
        return ''.join(ZH_MAP.get(p, self.unk) for p in phones)

    def __call__(self, text: str, with_erhua: bool = True):
        """Identical to ZHFrontend.__call__ except for the reading channel."""
        tokens: list[MToken] = []

        # ---- boundary channel: VERBATIM copy of the baseline ------------- #
        seg_cut = psg.lcut(text)
        # fix wordseg bad case for sandhi
        seg_cut = self.tone_modifier.pre_merge_for_modify(seg_cut)

        # ---- reading channel: one pypinyin pass per Han run of each clause - #
        offsets = self._word_offsets(seg_cut, text)
        if offsets is None:
            initials_by_pos, finals_by_pos = None, None
        else:
            initials_by_pos, finals_by_pos = self._read_clauses(text)

        initials = []
        finals = []
        for idx, (word, pos) in enumerate(seg_cut):
            # ---- boundary channel: VERBATIM copy of the baseline --------- #
            if pos == 'x' and '\u4E00' <= min(word) and max(word) <= '\u9FFF':
                pos = 'X'
            elif pos != 'x' and word in self.punc:
                pos = 'x'
            tk = MToken(text=word, tag=pos, whitespace='')
            if pos in ('x', 'eng'):
                if not word.isspace():
                    if pos == 'x' and word in self.punc:
                        tk.phonemes = word
                    tokens.append(tk)
                elif tokens:
                    tokens[-1].whitespace += word
                continue
            elif tokens and tokens[-1].tag not in ('x', 'eng') and not tokens[-1].whitespace:
                tokens[-1].whitespace = '/'

            # ---- reading channel: clause slice, else per-word fallback --- #
            sub_initials = sub_finals = None
            reason = None
            clause_used = False
            if initials_by_pos is not None:
                a, b = offsets[idx]
                if b - a == len(word) and all(
                        initials_by_pos[t] is not None for t in range(a, b)):
                    sub_initials = initials_by_pos[a:b]
                    sub_finals = finals_by_pos[a:b]
                    clause_used = True
                elif any(is_han(c) for c in word):
                    reason = 'align_mismatch'      # Han word with a gap -> safety net
                else:
                    reason = 'non_han_word'        # e.g. jieba (word='2024', pos='m')
            else:
                reason = 'offsets_unavailable'
            if sub_initials is None:
                sub_initials, sub_finals = self._fallback(word, reason)

            # ---- baseline tail: VERBATIM --------------------------------- #
            def _finish(ini, fin):
                fin = self.tone_modifier.modified_tone(word, pos, fin)
                if with_erhua:
                    ini, fin = self._merge_erhua(ini, fin, word, pos)
                return ini, fin, self._phones(ini, fin)

            sub_initials, sub_finals, tk.phonemes = _finish(sub_initials, sub_finals)

            # ---- contract guard: a clause read may only change READING, never the ---- #
            # number of phones.  Tone sandhi / erhua depend on the finals, so the count can
            # still diverge (e.g. a clause read turns 儿 into er2 and triggers the erhua
            # merge that the per-word read did not).  Measured 2026-11-14: 3/1000 corpus
            # sentences with 《》 quotes + digits violated the length contract.  Whenever the
            # counts differ, keep the baseline word (a fallback cannot change the output).
            if clause_used:
                bi, bf, base_phones = _finish(*self._get_initials_finals(word))
                if len(base_phones) != len(tk.phonemes):
                    self.fallbacks += 1
                    self.fallback_reasons['len_mismatch'] += 1
                    if len(self.fallback_words) < 200:
                        self.fallback_words.append((word, 'len_mismatch'))
                    sub_initials, sub_finals, tk.phonemes = bi, bf, base_phones

            initials.append(sub_initials)
            finals.append(sub_finals)
            tokens.append(tk)

        result = ''.join(
            (self.unk if tk.phonemes is None else tk.phonemes) + tk.whitespace
            for tk in tokens)

        if self.inject:                    # test-only corruption of the output
            result = _corrupt(result, self.inject)
        return result, tokens


def _corrupt(result: str, mode: str) -> str:
    """Deliberately break the contract; used only to prove --selftest can fail."""
    if mode == 'slash':
        return result.replace('/', ' ', 1)
    if mode == 'drop':
        return result[:-1] if result else result + 'x'
    if mode == 'punc':
        return (' ' + result[1:]) if result else result
    raise SystemExit(f'unknown --inject-contract-bug mode: {mode!r}')


# --------------------------------------------------------------------------- #
# G2P pair: baseline ZHG2P vs ZHG2P whose frontend is the clause variant
# --------------------------------------------------------------------------- #
class _CaptureTokens:
    """Proxy that records the MToken list of every frontend call."""

    def __init__(self, fe):
        self.fe = fe
        self.calls: list[list[MToken]] = []

    def __call__(self, *a, **k):
        result, tokens = self.fe(*a, **k)
        self.calls.append(tokens)
        return result, tokens


def g2p_with_tokens(g2p, text: str):
    """Run one ZHG2P instance once and return (phoneme str, all MToken)."""
    cap = _CaptureTokens(g2p.frontend)
    g2p.frontend = cap                    # instance attribute only; no file edited
    try:
        ps, _ = g2p(text)
    finally:
        g2p.frontend = cap.fe
    return ps, [tk for chunk in cap.calls for tk in chunk]


class G2PPair:
    """Two ZHG2P instances: baseline frontend vs clause frontend, all else equal."""

    def __init__(self, en_callable=None, unk: str = UNK, inject: str | None = None):
        with contextlib.redirect_stderr(io.StringIO()):
            self._cur = ZHG2P(version='1.1', unk=unk, en_callable=en_callable)
            self._cla = ZHG2P(version='1.1', unk=unk, en_callable=en_callable)
        self.clause = ClauseReadFrontend(unk=unk, inject=inject)
        self._cla.frontend = self.clause      # instance-level swap, no file is edited
        self.punc = self.clause.punc

    def current(self, text: str) -> str:
        return self._cur(text)[0]

    def clause_read(self, text: str) -> str:
        return self._cla(text)[0]


def make_en_callable():
    """Same construction as scripts/gen_teacher_multi.py:make_g2p()."""
    from kokoro import KPipeline
    quiet = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M-v1.1-zh", model=False)

    def en_call(t):  # misaki en G2P: KPipeline.g2p returns (phonemes, tokens)
        return quiet.g2p(t)[0]

    return en_call


def build_pair(no_en: bool = False, inject: str | None = None) -> G2PPair:
    en_call = None if no_en else make_en_callable()
    return G2PPair(en_callable=en_call, inject=inject)


# --------------------------------------------------------------------------- #
# Hard contract
# --------------------------------------------------------------------------- #
# Characters that must stay at the *same position* in the phoneme string.
# (phoneme symbols are single chars; only the symbols attached to Han chars may
#  change, everything structural must not move)
FIXED_EXTRA = set(' \t\n\r/;,.:!?—“”"‘’()、，。！？：；《》「」【】（）')
# Structural chars (no UNK): a reading change can never *produce* one of these,
# so they must also not appear at a position where the baseline had a phoneme.
STRUCT_EXTRA = set(' \t\n\r/;,.:!?—“”"‘’()、，。！？：；《》「」【】（）')


def fixed_chars(punc) -> set:
    return set(punc) | FIXED_EXTRA | {UNK}


def struct_chars(punc) -> set:
    return set(punc) | STRUCT_EXTRA


def check_contract(ps_cur: str, ps_cla: str, punc) -> list[str]:
    """Return a list of human-readable contract violations ([] == pass)."""
    problems: list[str] = []
    if len(ps_cur) != len(ps_cla):
        problems.append(f'len differs: current={len(ps_cur)} clause={len(ps_cla)}')
    if ps_cur.count('/') != ps_cla.count('/'):
        problems.append(f"'/' count differs: current={ps_cur.count('/')} "
                        f"clause={ps_cla.count('/')}")
    fixed = fixed_chars(punc)
    struct = struct_chars(punc)
    for i in range(min(len(ps_cur), len(ps_cla))):
        a, b = ps_cur[i], ps_cla[i]
        if a == b:
            continue
        if a in fixed:
            problems.append(f'fixed char moved at {i}: current={a!r} clause={b!r}')
        elif b in struct:
            problems.append(f'structural char moved into slot {i}: '
                            f'current={a!r} clause={b!r}')
        if len(problems) > 20:
            problems.append('... (truncated)')
            break
    return problems


def check_token_structure(tokens_cur, tokens_cla) -> list[str]:
    """Token text / tag / whitespace must be identical between the variants.

    Per-token phoneme length must be identical too: every phone maps to exactly
    one character (`ZH_MAP.get(p, unk)`), so "only the Han phonemes change" means
    each syllable still occupies the same span.  Without this, a one-character
    shift that keeps the total length would slip through the positional checks.
    """
    m_cur = [(t.text, t.tag, t.whitespace) for t in tokens_cur]
    m_cla = [(t.text, t.tag, t.whitespace) for t in tokens_cla]
    if m_cur != m_cla:
        for i, (a, b) in enumerate(zip(m_cur, m_cla)):
            if a != b:
                return [f'token {i} differs: current={a!r} clause={b!r}']
        return [f'token count differs: current={len(m_cur)} clause={len(m_cla)}']
    problems: list[str] = []
    for i, (a, b) in enumerate(zip(tokens_cur, tokens_cla)):
        la = len(a.phonemes or '')
        lb = len(b.phonemes or '')
        if la != lb:
            problems.append(
                f'token {i} ({a.text!r}) phoneme length {la}->{lb}')
            if len(problems) >= 6:
                problems.append('... (truncated)')
                break
    return problems


def compare(pair: G2PPair, text: str) -> dict:
    """One sentence through both variants + all contract checks (one pass each)."""
    ps_cur, tk_cur = g2p_with_tokens(pair._cur, text)
    ps_cla, tk_cla = g2p_with_tokens(pair._cla, text)
    problems = check_contract(ps_cur, ps_cla, pair.punc)
    problems += check_token_structure(tk_cur, tk_cla)
    diff = [i for i, (a, b) in enumerate(zip(ps_cur, ps_cla)) if a != b]
    return {
        'text': text,
        'ps_current': ps_cur,
        'ps_clause': ps_cla,
        'same': ps_cur == ps_cla,
        'diff_positions': diff,
        'contract_ok': not problems,
        'contract_problems': problems,
    }


# --------------------------------------------------------------------------- #
# CLI modes
# --------------------------------------------------------------------------- #
def read_sentences(path: str, n: int | None) -> list[str]:
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    if isinstance(data, dict):
        data = data.get('sentences') or data.get('data') or list(data.values())
    out = []
    for row in data:
        if isinstance(row, str):
            out.append(row)
        elif isinstance(row, dict):
            out.append(row.get('text') or row.get('sentence') or '')
        else:
            out.append(str(row))
        if n is not None and len(out) >= n:
            break
    return out


def summarize(rows: list[dict], fallbacks: int, fallback_reasons: Counter,
              align_failures: int, seconds: float) -> dict:
    n_total = len(rows)
    n_nonempty = sum(1 for r in rows if r['text'].strip())
    changed = [r for r in rows if not r['same']]
    diffs = [len(r['diff_positions']) for r in changed]
    viol = [r for r in rows if not r['contract_ok']]
    return {
        'n_sentences': n_total,
        'n_nonempty': n_nonempty,
        'n_changed': len(changed),
        'changed_ratio': round(len(changed) / n_nonempty, 4) if n_nonempty else 0.0,
        'changed_ratio_denominator': 'non-empty sentences',
        'n_contract_violations': len(viol),
        'avg_diff_phonemes_all': round(sum(diffs) / n_nonempty, 3) if n_nonempty else 0.0,
        'avg_diff_phonemes_changed': round(sum(diffs) / len(diffs), 3) if diffs else 0.0,
        'max_diff_phonemes': max(diffs) if diffs else 0,
        'fallbacks': fallbacks,
        'fallback_reasons': dict(fallback_reasons),
        'align_failures': align_failures,
        'seconds': round(seconds, 2),
    }


def print_diff(row: dict, limit: int = 12) -> None:
    ps_c, ps_k = row['ps_current'], row['ps_clause']
    print(f'text      : {row["text"]!r}')
    print(f'current   : {ps_c}')
    print(f'clause    : {ps_k}')
    changed = set(row['diff_positions'])
    mark = ''.join('^' if i in changed else ' ' for i in range(max(len(ps_c), len(ps_k))))
    print(f'diff      : {mark}  ({len(row["diff_positions"])} positions)')
    if row['diff_positions']:
        pos = row['diff_positions'][:limit]
        chunks = [f'@{i}: {ps_c[i]!r}->{ps_k[i]!r}' for i in pos]
        print('changes   : ' + ', '.join(chunks)
              + (' ...' if len(row['diff_positions']) > limit else ''))
    if row['contract_problems']:
        print('CONTRACT  : ' + '; '.join(row['contract_problems']))
    else:
        print('contract  : OK (len, "/" count and fixed positions preserved)')


def mode_text(pair: G2PPair, text: str) -> int:
    row = compare(pair, text)
    print_diff(row, pair)
    print(f'fallbacks : {pair.clause.fallbacks} '
          f'{dict(pair.clause.fallback_reasons)}')
    return 0 if row['contract_ok'] else 1


# --- selftest ------------------------------------------------------------- #
def _long_sentence() -> str:
    base = ('科学研究的进步依赖于可重复的实验和开放的交流。'
            '我们需要在确定的温度下精确测量长度，并把结果写进报告。')
    return base * 12 + '帮我 check 一下 latency 数据 2024 年的变化。'


def mode_selftest(pair: G2PPair, args) -> int:
    t0 = time.time()
    fixed_cases = [
        ('pure_zh', '由于热胀冷缩，精确的长度测量需要在确定的温度下进行。'),
        ('punc', '他说：“好。”然后走了——真的走了……你信吗？'),
        ('mixed_en', '帮我 check 一下 latency'),
        ('numbers', '2024'),
        ('numbers_in_sent', '这个模型在 2024 年 3 月把延迟降低了 30%。'),
        ('single_char', '好'),
        ('empty', ''),
        ('whitespace_only', '   '),
        ('erhua', '小院儿里的花儿真好看。'),
        ('polyphone', '银行行长在财务部重新核算了这笔借款。'),
        ('latin_only', 'check the latency'),
        ('long', _long_sentence()),
        # -- regression cases for the 2026-11-14 contract guard -------------------- #
        # These three failed `len` equality before the mount-a-guard change (the clause read
        # turned a char into a tone-final that then tripped tone sandhi / erhua, adding a
        # phone).  They must stay byte-identical in length and '/' count.
        ('quote_digit', '《爱在阳光下》是2003年拍摄的音乐电影。'),
        ('quote_digit_long', '是次专辑除了沿用之前的班底外，还邀约了以往未合作过的音乐人，'
                             '包括黄伟文、林一峰、陈咏谦等。'),
        ('percent_comma', '增长了50%，达到1,200万元。'),
    ]
    failures: list[str] = []
    print('=' * 78)
    print('{:<16} {:>6} {:>4} {:>8}  contract'.format('case', 'len', '/', 'changed'))
    print('-' * 78)
    for name, text in fixed_cases:
        row = compare(pair, text)
        ok = row['contract_ok']
        print('{:<16} {:>6} {:>4} {:>8}  {}'.format(
            name, len(row['ps_current']), row['ps_current'].count('/'),
            len(row['diff_positions']), 'OK' if ok else 'FAIL'))
        if not ok:
            failures.append(f'{name}: ' + '; '.join(row['contract_problems']))
        if row['ps_current'] != row['ps_clause'] and name in (
                'pure_zh', 'punc', 'mixed_en', 'numbers_in_sent', 'polyphone', 'erhua'):
            print(f'   changed reading: {row["text"]!r}')
            print(f'     current: {row["ps_current"]}')
            print(f'     clause : {row["ps_clause"]}')

    # ---- real corpus: 200 sentences, contract must hold ------------------ #
    sents = read_sentences('data/sents/zh.json', 200)
    if sents:
        print('-' * 78)
        print(f'real corpus: {len(sents)} sentences from data/sents/zh.json')
        bad = changed = 0
        for text in sents:
            if not text.strip():
                continue
            row = compare(pair, text)
            if not row['contract_ok']:
                bad += 1
                if bad <= 3:
                    failures.append(f'corpus {text!r}: '
                                    + '; '.join(row['contract_problems']))
            if not row['same']:
                changed += 1
        print(f'real corpus: contract_failures={bad} changed={changed}/{len(sents)}')
        if bad:
            failures.append(f'real corpus: {bad} contract violations')
    else:
        failures.append('data/sents/zh.json missing: cannot run the 200-sentence check')

    # ---- injected corruption must be caught ----------------------------- #
    if pair.clause.inject and not failures:
        failures.append(f'injected bug {pair.clause.inject!r} was NOT detected -> '
                        'the contract assertions are too weak')

    print('-' * 78)
    print(f'fallbacks={pair.clause.fallbacks} {dict(pair.clause.fallback_reasons)} '
          f'clause_reads={pair.clause.clause_reads} '
          f'align_failures={pair.clause.align_failures}')
    if failures:
        print('\nSELFTEST: FAIL')
        for f in failures:
            print('  - ' + f)
        return 1
    print(f'\nSELFTEST: PASS ({time.time() - t0:.1f}s, '
          f'contract asserted on {len(fixed_cases)} fixed + {len(sents)} corpus sentences)')
    return 0


def mode_file(pair: G2PPair, args) -> int:
    sents = read_sentences(args.file, args.n)
    t0 = time.time()
    rows = []
    for i, text in enumerate(sents):
        if text.strip():
            row = compare(pair, text)
        else:
            row = {'text': text, 'ps_current': '', 'ps_clause': '', 'same': True,
                   'diff_positions': [], 'contract_ok': True, 'contract_problems': []}
        rows.append(row)
        if (i + 1) % 200 == 0:
            print(f'  ... {i + 1}/{len(sents)}', flush=True)
    summary = summarize(rows, pair.clause.fallbacks, pair.clause.fallback_reasons,
                        pair.clause.align_failures, time.time() - t0)
    out_dir = args.out
    os.makedirs(out_dir, exist_ok=True)
    name = args.name or 'g2p_variants.json'
    path = os.path.join(out_dir, name)
    payload = {
        'meta': {
            'file': args.file,
            'n_requested': args.n,
            'variant': 'ClauseReadFrontend (clause-level reading, jieba boundaries kept)',
            'baseline': 'misaki.zh_frontend.ZHFrontend.__call__ (per-jieba-word reading)',
            'en_callable': 'none' if args.no_en else
                           "KPipeline(lang_code=a, hexgrad/Kokoro-82M-v1.1-zh, model=False)",
            'created': time.strftime('%Y-%m-%d %H:%M:%S'),
        },
        'summary': summary,
        'sentences': rows,
    }
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False)
    print(f'\nsummary: n={summary["n_nonempty"]} changed={summary["n_changed"]} '
          f'({summary["changed_ratio"] * 100:.2f}% of non-empty) '
          f'avg_diff_all={summary["avg_diff_phonemes_all"]} '
          f'avg_diff_changed={summary["avg_diff_phonemes_changed"]}')
    print(f'fallbacks={summary["fallbacks"]} {summary["fallback_reasons"]} '
          f'violations={summary["n_contract_violations"]}')
    print(f'wrote {path}')
    return 0 if summary['n_contract_violations'] == 0 else 1


def mode_examples(pair: G2PPair, path: str, n: int | None, topk: int) -> int:
    """Print the most typical changed sentences (largest diff first)."""
    rows = []
    for text in read_sentences(path, n):
        if not text.strip():
            continue
        row = compare(pair, text)
        if not row['same']:
            rows.append(row)
    rows.sort(key=lambda r: -len(r['diff_positions']))
    for row in rows[:topk]:
        print('-' * 78)
        print_diff(row)
    print('-' * 78)
    print(f'changed={len(rows)} printed={min(topk, len(rows))} '
          f'fallbacks={pair.clause.fallbacks} {dict(pair.clause.fallback_reasons)}')
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description='Experimental clause-level Chinese reading frontend (CPU, text only).')
    ap.add_argument('--text', help='print current vs clause phonemes for one text')
    ap.add_argument('--selftest', action='store_true',
                    help='assert the hard contract (exit 0 pass / non-0 fail)')
    ap.add_argument('--file', help='JSON sentence file (list of str or {text:...})')
    ap.add_argument('--n', type=int, default=None, help='first N sentences')
    ap.add_argument('--out', default='out/analyze/seg/',
                    help='output directory (default: out/analyze/seg/)')
    ap.add_argument('--name', default=None,
                    help='output json name (default: g2p_variants.json)')
    ap.add_argument('--examples', type=int, default=0,
                    help='with --file: print up to N changed sentences')
    ap.add_argument('--inject-contract-bug', default=None,
                    choices=['slash', 'drop', 'punc'],
                    help='TEST ONLY: corrupt the variant so --selftest must FAIL')
    ap.add_argument('--no-en', action='store_true',
                    help='skip the kokoro en G2P (pure zh only; english becomes unk)')
    args = ap.parse_args(argv)

    if not (args.text or args.selftest or args.file):
        ap.error('one of --text / --selftest / --file is required')

    pair = build_pair(no_en=args.no_en, inject=args.inject_contract_bug)

    if args.selftest:
        return mode_selftest(pair, args)
    if args.text:
        return mode_text(pair, args.text)
    if args.examples:
        return mode_examples(pair, args.file, args.n, args.examples)
    return mode_file(pair, args)


if __name__ == '__main__':
    sys.exit(main())
