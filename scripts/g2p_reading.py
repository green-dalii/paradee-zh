"""g2p_reading.py -- an opt-in READING revision layer for the Mandarin G2P (text only, CPU).

Why this exists (2026-11-14, R8):

  * `misaki`'s zh front end reads each **jieba word** with pypinyin.  pypinyin's single-character
    default for `为` is **wei4**, while its multi-character entries (成为/认为/行为/较为...) are
    wei2.  Wikipedia-style Chinese is full of the copula pattern "X 为 Y" (should be wei2) as a
    **single-character** word, so those all come out as wei4.
  * Measured on the project corpus (12,000 sentences): `为` occurs 2,907 times, **73.0% in copula
    position**, and flipping only the single-character default changes **14.7% of all sentences'**
    phoneme strings (442/3,000 sampled), while pypinyin's phrase table keeps 因为/为了/为什么 at
    wei4.
  * The gold audit (reference/research/polyphone-audit.md) puts the word-level reading error rate
    at **19.1%** of high-risk occurrences in the corpus, with `为` alone at 55.3% -- so this is the
    single largest *audible* defect, and the cheapest one to try.

What it does NOT do: it never touches the boundary channel (`/`), the phoneme inventory, or the
number of phones.  `--selftest` asserts that contract against the unrevised G2P.

Where it is applied: `scripts/paradee_zh.py` (deployment runtime) only when
`PARADEE_ZH_READING_REV=1`.  There is NO `--reading-rev` switch in `scripts/gen_teacher_multi.py`
(this docstring used to claim one existed; it does not, and an earlier doc said the generator took it).
Training corpora and the shipped artifact keep the current behaviour until an end-to-end A/B says
otherwise (Tier 1 gate in reference/research/optimization-plan.md §4 R8) -- and R8 is closed: the
whole-corpus upper bound is 0.15-0.18 pp and 67% of the wrong readings are structurally unreachable,
so corpus rebuilds must NOT quietly enable this layer.

usage:
  python scripts/g2p_reading.py --selftest
  python scripts/g2p_reading.py --text "他作为一名教师，很为学生着想。"
  python scripts/g2p_reading.py --file data/sents/zh.json --n 300     # diff vs unrevised
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# pypinyin's `load_single_dict` order decides the DEFAULT reading of a single-character word:
# wei2 first (copula, the dominant case in our corpus), wei4 still available for phrase entries.
REV_SINGLE = {ord("为"): "wei2,wei4"}

# Phrases we must NOT lose when the single-character default flips.  pypinyin's own phrase table
# already covers most of these; they are listed so `--selftest` can assert it explicitly and so a
# future pypinyin upgrade cannot silently regress them.
KEEP_WEI4 = ["因为", "为了", "为什么", "为此", "为何"]
KEEP_WEI2 = ["成为", "认为", "以为", "行为", "作为", "视为", "称为", "较为", "为止", "为生", "为所欲为"]

# Phrase-table PATCHES (pypinyin `load_phrases_dict`, tone-marked).  Two kinds:
#   * wèi words with no phrase entry (they would inherit the flipped single-char default) --
#     为人民 / 为着 / 为他 .. / 为谁;
#   * a wéi word whose existing entry is wrong -- 更为 (gèng wéi; the audit's S1 case
#     "更为次要的角色" stayed wei4 even after the single-char flip, so it comes from the phrase table).
REV_PHRASES = {
    "为人民": [["wèi"], ["rén"], ["mín"]],
    "为着": [["wèi"], ["zhe"]],
    "为他": [["wèi"], ["tā"]],
    "为她": [["wèi"], ["tā"]],
    "为我": [["wèi"], ["wǒ"]],
    "为你": [["wèi"], ["nǐ"]],
    "为它": [["wèi"], ["tā"]],
    "为谁": [["wèi"], ["shéi"]],
    "更为": [["gèng"], ["wéi"]],
}

# Copula / wéi contexts we expect to be FIXED by the revision (single-character 为).
# Single-character 为 + pronoun/person = "for somebody" = wèi; jieba splits these, so they exercise
# the pronoun-context guard (the Tier-1 A/B measured 2 of them flipping to wéi before the guard).
GUARD_WEI = [
    "他这么做全是为我考虑。",
    "政府为人民服务。",
    "这个方案不是为他准备的。",
    "你这么做到底是为了谁？",
]

FIX_TO_WEI2 = [
    # 注意：`更为` 本来就对（pypinyin 给出 geng4 wei2），不要当错例。真正的错例是单字系词。
    "这个方案为最佳选择。",
    "中共和寮小学支部活动旧址的历史年代为抗日战争时期。",
    "中心城市为沙罗什保陶克。",
    "陆家荡是一个位于中国浙江省嘉兴市的淡水湖，面积约为三百平方公里。",
    "当选为全国人大代表。",
]

# Single-character `为` followed by a pronoun / person word is the "for somebody" sense = wèi.
# jieba splits those into `为` + `我` / `为` + `人民`, so the phrase table never sees them and the
# flipped single-character default would read wéi (measured: 2 of 6 wèi guards in the Tier-1 A/B).
PRONOUN_HEADS = set("我你他她它您咱谁民人此何")

_WEI2_BARE = "为2"      # misaki ZH_MAP: uei -> 为, tone appended
_WEI4_BARE = "为4"


def make_frontend(unk="❓"):
    """A ZHFrontend that only differs from the parent in the pronoun-context rule above."""
    from misaki.zh_frontend import ZHFrontend

    class RevFrontend(ZHFrontend):
        def __call__(self, text, with_erhua=True):
            result, tokens = super().__call__(text, with_erhua)
            if "为" not in text:
                return result, tokens
            fixed = 0
            for i, tk in enumerate(tokens):
                if tk.text != "为" or tk.phonemes != _WEI2_BARE:
                    continue
                nxt = next((t for t in tokens[i + 1:] if t.tag not in ("x", "eng") and t.text), None)
                if nxt is not None and nxt.text[0] in PRONOUN_HEADS:
                    tk.phonemes = _WEI4_BARE
                    fixed += 1
            if fixed:
                # same tokens, same separators: only one tone digit differs, so length/'/' are identical
                result = "".join((unk if tk.phonemes is None else tk.phonemes) + tk.whitespace
                                 for tk in tokens)
            return result, tokens

    return RevFrontend(unk=unk)


def install(g2p, unk="❓"):
    """Swap the reading-revised frontend into an existing ZHG2P.

    ORDER MATTERS: `RevFrontend.__init__` calls `ZHFrontend._init_pypinyin()`, which runs
    `large_pinyin.load()` and therefore RE-ADDS the big phrase table (overwriting 为着/更为 etc.).
    So the dict patches must be applied AFTER this call -- use `enable()`, which does both.
    """
    g2p.frontend = make_frontend(getattr(g2p, "unk", unk) or unk)
    return g2p


def enable(g2p, unk="❓"):
    """Install the revised frontend, then patch the dictionaries (the order that survives init)."""
    install(g2p, unk)
    apply(True, force=True)
    return g2p


_APPLIED = False


def apply(revision: bool = True, force: bool = False) -> bool:
    """Mutate pypinyin's global reading tables (idempotent unless `force`).

    MUST run AFTER the front end is constructed: `ZHFrontend._init_pypinyin` calls
    `large_pinyin.load()`, which re-adds the 411,957-entry table and would overwrite our patches
    (measured: 为着/更为 stayed wrong when apply() ran first).
    """
    global _APPLIED
    if not revision:
        return False
    if _APPLIED and not force:
        return False
    from pypinyin import load_phrases_dict, load_single_dict
    load_phrases_dict(REV_PHRASES)
    load_single_dict(REV_SINGLE)
    _APPLIED = True
    return True


# ---------------------------------------------------------------------------- G2P plumbing
def build_g2p(revision: bool = False):
    """The same ZHG2P the corpus and the deployment runtime use (AGENTS.md #4: en_callable)."""
    from misaki import en, espeak, zh
    en_g2p = en.G2P(trf=False, british=False,
                    fallback=espeak.EspeakFallback(british=False), unk="")
    g2p = zh.ZHG2P(version="1.1", en_callable=lambda t: en_g2p(t)[0])
    if revision:
        enable(g2p)                      # frontend first (its __init__ reloads large_pinyin), then patches
    return g2p


def ps_of(g2p, text: str) -> str:
    ps, _ = g2p(text)
    return ps


# ---------------------------------------------------------------------------- checks
def selftest() -> int:
    """Contract + reading assertions.  Exit 0 only if every check passes."""
    from pypinyin import lazy_pinyin, Style

    def py(text):
        return lazy_pinyin(text, style=Style.TONE3, neutral_tone_with_five=True)

    plain = build_g2p(revision=False)
    base = {t: ps_of(plain, t) for t in KEEP_WEI4 + KEEP_WEI2 + FIX_TO_WEI2}
    # pypinyin's tables are GLOBAL: every baseline must be captured before the revision is applied,
    # otherwise both arms silently become the revised arm (that made an earlier version of this
    # selftest print "changed=0" and pass for the wrong reason).
    corpus = read_sentences(os.path.join(ROOT, "data/sents/zh.json"), 60)
    corpus_base = [ps_of(plain, t) for t in corpus]

    rev = build_g2p(revision=True)
    fails: list[str] = []

    # 0) phrase patches must be visible in pypinyin itself (not just in the phoneme string)
    for w, want in [("为人民", "wei4"), ("为着", "wei4"), ("为他", "wei4"), ("更为", "wei2")]:
        got = py(w)
        if want not in " ".join(got):
            fails.append(f"phrase patch not applied: {w} -> {got} (want {want})")

    # 0b) pronoun guards: single-character 为 before 我/人民/他 must stay wèi (jieba splits these).
    # Assert per TOKEN, never by substring: 谁 (shéi) is spelled ㄕ + 为2, so "为2" also occurs in
    # syllables that are not the character 为.
    def wei_tones(g2p, t):
        # ZHG2P.__call__ drops the token list (zh.py returns (str, None)), so read the FRONTEND
        # directly -- these probe sentences are pure Chinese, no cn2an/punctuation rewriting needed.
        # Return every token that STARTS with 为 (为 / 为了 / 为什么): in the guard sentences the
        # first character of each of them must be wèi.
        _ps, toks = g2p.frontend(t)
        return [tk.phonemes for tk in toks if tk.text and tk.text[0] == "为"]

    for t in GUARD_WEI:
        got = wei_tones(rev, t)
        if not got or any(not p.startswith(_WEI4_BARE) for p in got):
            fails.append(f"pronoun guard not applied: {t} -> {got}")

    # 1) the wèi words must keep wei4
    for w in KEEP_WEI4:
        got = py(w)
        if not any(p.startswith("wei4") for p in got):
            fails.append(f"KEEP_WEI4 broken: {w} -> {got}")
        if ps_of(rev, w) != base[w]:
            fails.append(f"KEEP_WEI4 phonemes changed: {w}")

    # 2) the wéi words must keep / get wei2
    for w in KEEP_WEI2:
        got = py(w)
        if not any(p.startswith("wei2") for p in got):
            fails.append(f"KEEP_WEI2 broken: {w} -> {got}")
        if ps_of(rev, w) != base[w]:
            fails.append(f"KEEP_WEI2 phonemes changed: {w}")

    # 3) copula sentences must actually change, and change towards wei2 (token-level again)
    for t in FIX_TO_WEI2:
        after = ps_of(rev, t)
        tones = wei_tones(rev, t)
        if after == base[t]:
            fails.append(f"copula NOT fixed: {t}")
        if not tones or any(not p.startswith(_WEI2_BARE) for p in tones):
            fails.append(f"copula fixed but not to wei2: {t} -> {tones}")

    # 4) HARD CONTRACT: same length, same '/' count, same punctuation positions, same token count
    PUNCT = set(';:,.!?—…"()“” ')

    def structure(ps: str):
        # len + '/' count + punctuation positions.  Do NOT try to strip "non-bopomofo": misaki's
        # ZH_MAP spells several finals with CJK ideographs (十=ʅ 月=ɥe 为=uei 我=uo 压=ia ...), so a
        # tone change (为4 -> 为2) is a same-length substitution, not a structural change.
        return len(ps), ps.count("/"), tuple(i for i, c in enumerate(ps) if c in PUNCT)
    changed = 0
    for t, a in zip(corpus, corpus_base):
        b = ps_of(rev, t)
        if a != b:
            changed += 1
        if structure(a) != structure(b):
            fails.append(f"contract broken (len/'/'/structure): {t[:30]!r} {a[:40]!r} vs {b[:40]!r}")

    # 5) idempotency
    if apply(True) is not False:
        fails.append("apply() is not idempotent")

    print(f"contract: {len(corpus)} corpus sentences, changed={changed}, "
          f"failures={sum(1 for f in fails if f.startswith('contract'))}")
    print(f"reading:  keep_wei4={len(KEEP_WEI4)} keep_wei2={len(KEEP_WEI2)} copula={len(FIX_TO_WEI2)}")
    if fails:
        print("\n".join("FAIL " + f for f in fails[:20]))
        print(f"SELFTEST: FAIL ({len(fails)} problems)")
        return 1
    print(f"SELFTEST: PASS ({changed} of {len(corpus)} corpus sentences changed; contract intact)")
    return 0


def read_sentences(path: str, n: int | None) -> list[str]:
    rows = json.load(open(path, encoding="utf-8"))
    out = []
    for r in rows:
        t = r.get("text") if isinstance(r, dict) else r
        if isinstance(t, str) and t.strip():
            out.append(t)
        if n and len(out) >= n:
            break
    return out


def diff_mode(path: str, n: int | None, out_path: str) -> int:
    plain = build_g2p(revision=False)
    base = [ps_of(plain, t) for t in read_sentences(path, n)]
    rev = build_g2p(revision=True)
    texts = read_sentences(path, n)
    rows = []
    for t, a in zip(texts, base):
        b = ps_of(rev, t)
        if a != b:
            rows.append(dict(text=t, before=a, after=b,
                             char_diff=sum(1 for x, y in zip(a, b) if x != y),
                             len_ok=len(a) == len(b), slash_ok=a.count("/") == b.count("/")))
    bad = [r for r in rows if not (r["len_ok"] and r["slash_ok"])]
    summary = dict(n=len(texts), changed=len(rows), changed_pct=round(100 * len(rows) / max(len(texts), 1), 2),
                   contract_violations=len(bad),
                   char_diff_total=sum(r["char_diff"] for r in rows))
    print(json.dumps(summary, ensure_ascii=False))
    if out_path:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        json.dump(dict(summary=summary, rows=rows), open(out_path, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print(f"wrote {out_path}")
    return 0 if not bad else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="opt-in Mandarin reading revision layer")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--text", default="")
    ap.add_argument("--file", default="")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--out", default="")
    A = ap.parse_args()
    if A.selftest:
        return selftest()
    if A.text:
        plain, rev = build_g2p(False), build_g2p(True)
        a, b = ps_of(plain, A.text), ps_of(rev, A.text)
        print(f"text    : {A.text}")
        print(f"current : {a}")
        print(f"revised : {b}" + ("   (identical)" if a == b else ""))
        return 0
    if A.file:
        return diff_mode(A.file, A.n, A.out or os.path.join(ROOT, "out/analyze/reading/rev_diff.json"))
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
