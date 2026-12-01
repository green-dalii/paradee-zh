#!/usr/bin/env python
"""g2p_b1.py -- B1: a default-OFF reading layer for the Mandarin G2P (zero size, no retrain).

WHAT IT FIXES (measured on the gold in tests/fixtures/g2p_b1_gold.jsonl: 518 rows / 340 sentences,
515 scoreable -- 3 rows cannot be attributed to a single syllable)
  1. `tone_sandhi` over-neutralisation -- misaki's `_neural_sandhi` sets tone 5 on the last
     syllable of ANY word ending in 地/得 (`林地` -> di5, `获得` -> de5), on `must_neural` words
     ending in 发 (`头发`), and can even neutralise a NON-final syllable (`银行行长`).  The rule is
     meant for the adverbial 地(de) and the complement 得(de), which pypinyin already returns as
     tone 5 -- so for a content morpheme it only destroys information.  31 occurrences, restored.
  2. three A-tier single-character defaults that are wrong for their POS usage:
     长 (degree word + 长 -> cháng), 重 (重+来/新/复 -> chóng), 地 (等/各 + 地 -> dì),
     干 (degree word + 干 -> gān).
  3. three breaks introduced by the R8 layer (`g2p_reading.enable`): the single-character 为 flip
     reads the preposition 为 as wéi in `为避车线` (table entry), `共为…出场` / `只为找寻`
     (previous word is an adverb -> restore wèi).
  4. the phrase supplement `tests/fixtures/g2p_b1_phrases.json` (18 entries), loaded after the front end.

HOW IT INSTALLS (order is load-bearing)
  `install(target)` wraps the front end object in place and THEN loads the phrase table.
  Wrapping (not subclassing) matters twice: `ZHFrontend.__init__` runs `large_pinyin.load()`, which
  overwrites any phrase patch applied earlier; and a wrapper composes with the pronoun guard that
  `scripts/g2p_reading.py` installs instead of throwing it away.
  Accepted targets: a misaki ZHG2P (`.frontend`), a KPipeline (`.g2p` is the ZHG2P), or a front end
  object itself (`.frontend` is set on the holder when possible).

SWITCH
  Default OFF.  `enable()`/`disable()` flip the module switch; the environment variable
  `PARADEE_B1=1` is the cross-process switch so the training-time generator and the deployment
  runtime can be turned on by ONE flag (required: `g2p_consistency.py` compares the two paths, and a
  one-sided install makes that gate FAIL by construction).

CONTRACT
  Every edit is a same-length rewrite of tone digits (or of one syllable's initial/final, still the
  same number of phones), so length, `/` count and punctuation positions are unchanged -- asserted
  by `--selftest` against the unpatched G2P on all 340 gold sentences (518 rows, 515 scoreable).

usage:
    $PY scripts/g2p_b1.py --selftest          # gold 518 rows / 515 scoreable: acc / tone_sandhi / contract
    $PY scripts/g2p_b1.py --report            # same numbers, no assertions
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# Golden sets live with the other test fixtures (they are data, not code); see tests/fixtures/README.md.
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
PHRASES = os.path.join(FIXTURES, "g2p_b1_phrases.json")
GOLD = os.path.join(FIXTURES, "g2p_b1_gold.jsonl")
ENV_SWITCH = "PARADEE_B1"

# --------------------------------------------------------------------------- switch
_ENABLED = False


def enabled() -> bool:
    return _ENABLED or os.environ.get(ENV_SWITCH) == "1"


def enable(target=None):
    """Turn B1 on (and install it on `target` when one is given)."""
    global _ENABLED
    _ENABLED = True
    if target is not None:
        install(target)
    return target


def disable():
    """Turn B1 off for future installs.  Already-installed wrappers stay (documented, see REPORT)."""
    global _ENABLED
    _ENABLED = False


# --------------------------------------------------------------------------- rules
WÈI_ADVERBS = {"共", "只", "仅", "就", "才"}
DÉ_NEXT = set("中到了分奖名手力利救知益罪意宠逞")          # 得 + these = the verb dé
DÉ_WORDS = {"获得", "赢得", "取得", "得到", "得以", "得知", "得分", "得失", "得罪", "得体",
            "得力", "难得", "非得", "为得", "求得", "夺得", "乐得", "自得", "博得", "觅得",
            "得了"}
PARTICLE_DE_WORDS = {"忽地", "蓦地", "猛地", "腾地", "霍地", "兀地", "倏地", "悄地"}
NEVER_RESTORE = set("的了着过们子么个吧呢啊嘛呀呗")
FA4_WORDS = {"头发"}
DEGREE_CHARS = set("很太较更最挺真极")
DEGREE_WORDS = {"很", "太", "较", "更", "最", "挺", "真", "非常", "极", "十分", "相当", "不"}
VERB_AFTER_ZHONG = set("了下上过着")
CHONG_NEXT = set("来新复做写读建申")

N_SANDHI_RULES = 5      # 地 / 得 / 发 / header-final / 等·各+地
N_READ_RULES = 4        # 长 / 重 / 干 / 等·各地 (kept in one branch)


def _tables():
    from misaki.zh_frontend import ZH_MAP
    init_list = "b p m f d t n l g k h j q x zh ch sh r z c s".split()
    finals = ["a", "o", "e", "ie", "ai", "ei", "ao", "ou", "an", "en", "ang", "eng", "er",
              "i", "u", "v", "ii", "iii", "ve", "ia", "ian", "iang", "iao", "in", "ing",
              "iong", "iou", "ong", "ua", "uai", "uan", "uang", "uei", "uen", "ueng", "uo",
              "van", "vn"]
    return {ZH_MAP[k]: k for k in init_list}, {ZH_MAP[k]: k for k in finals}


def decode(phones):
    """[(start, end, initial, final+tone)] phone spans of a zhuyin chunk; None if it does not parse."""
    zh2init, zh2fin = decode.tables
    i, n, out = 0, len(phones), []
    while i < n:
        start = i
        init = ""
        ch = phones[i]
        if ch in zh2init:
            init = zh2init[ch]
            i += 1
            if i >= n:
                return None
            ch = phones[i]
        if ch not in zh2fin:
            return None
        fin = zh2fin[ch]
        i += 1
        if i < n and phones[i] == "R":
            fin += "R"
            i += 1
        if i >= n or phones[i] not in "12345":
            return None
        out.append((start, i + 1, init, fin + phones[i]))
        i += 1
    return out


decode.tables = _tables()


def restore_tone(word, idx, pre_fin, surface_tone, nxt_text=""):
    """Should the tone-5 at `idx` be replaced by pypinyin's pre-sandhi tone?  (pure function)"""
    ch = word[idx]
    if ch in NEVER_RESTORE or surface_tone != "5":
        return False
    pre = pre_fin[idx] if idx < len(pre_fin) else ""
    if not pre or pre[-1] == "5":
        return False                          # pypinyin itself chose the neutral: keep it
    if ch == "地":
        if word in PARTICLE_DE_WORDS:
            return False
        return idx == len(word) - 1 or pre[-1] == "4"
    if ch == "得":
        if word == "得":
            return bool(nxt_text and nxt_text[:1] in DÉ_NEXT)     # 得中/得了 = dé
        return word in DÉ_WORDS                                    # 获得/非得 = dé; 跑得 = de
    if ch == "发":
        return word in FA4_WORDS and pre[-1] == "4"
    if idx != len(word) - 1:
        return True                           # mid-word neutral (银行行长) is never a real neutral
    return False


def keep_wei4(prev_text):
    """R8 flipped a single-character 为 to wei2; is it the preposition (wèi) after all?"""
    return prev_text in WÈI_ADVERBS


class B1Frontend:
    """Wrap the installed front end; every edit is a same-length tone/syllable rewrite."""

    def __init__(self, fe, unk="❓"):
        self.fe = fe
        self.unk = unk
        self.n_sandhi = 0
        self.n_wei4 = 0
        self.n_read = 0
        self._read = fe._get_initials_finals      # bound before any metric recorder wraps it

    def __getattr__(self, k):
        return getattr(self.fe, k)

    def __call__(self, text, *a, **kw):
        result, tokens = self.fe(text, *a, **kw)
        if not tokens:
            return result, tokens
        changed = False
        for i, tk in enumerate(tokens):
            if tk.tag in ("x", "eng") or not tk.text or not tk.phonemes:
                continue
            changed |= self._fix_wei(tokens, i, tk)
            changed |= self._fix_read(tokens, i, tk)
            changed |= self._fix_sandhi(tokens, i, tk)
        if changed:
            result = "".join((self.unk if tk.phonemes is None else tk.phonemes) + tk.whitespace
                             for tk in tokens)
        return result, tokens

    @staticmethod
    def _prev(tokens, i):
        return next((t for t in reversed(tokens[:i]) if t.tag not in ("x", "eng") and t.text), None)

    @staticmethod
    def _next(tokens, i):
        return next((t for t in tokens[i + 1:] if t.tag not in ("x", "eng") and t.text), None)

    def _fix_wei(self, tokens, i, tk):
        if tk.text != "为" or not tk.phonemes.startswith("为2"):
            return False
        prev = self._prev(tokens, i)
        if not keep_wei4(prev.text if prev else ""):
            return False
        tk.phonemes = "为4" + tk.phonemes[2:]
        self.n_wei4 += 1
        return True

    def _fix_read(self, tokens, i, tk):
        syl = decode(tk.phonemes)
        if not syl or len(syl) != len(tk.text):
            return False
        prev, nxt = self._prev(tokens, i), self._next(tokens, i)
        prev_text = prev.text if prev else ""
        nxt_text = nxt.text if nxt else ""
        start, end, ini, fin = syl[-1]
        new = None
        if tk.text[-1] == "长":
            degree = prev_text[-1:] in DEGREE_CHARS or (
                len(tk.text) > 1 and tk.text[-2] in DEGREE_CHARS)
            if degree and ((ini, fin[:-1]) != ("ch", "ang") or fin[-1] != "2"):
                new = ("ch", "ang2")
        elif tk.text == "重" and nxt_text[:1] in CHONG_NEXT:
            if (ini, fin) == ("zh", "ong4"):
                new = ("zh", "ong2")
        elif tk.text == "干" and prev_text in DEGREE_WORDS:
            if (ini, fin) == ("g", "an4"):
                new = ("g", "an1")
        elif tk.text == "地" and prev_text[-1:] in {"等", "各"}:
            if (ini, fin) == ("d", "e5"):
                new = ("d", "i4")
        if new is None:
            return False
        from misaki.zh_frontend import ZH_MAP
        chunk = ZH_MAP[new[0]] + ZH_MAP[new[1][:-1]] + ZH_MAP.get(new[1][-1], new[1][-1])
        if end - start != len(chunk):
            return False                       # refuse any edit that would change the length
        tk.phonemes = tk.phonemes[:start] + chunk + tk.phonemes[end:]
        self.n_read += 1
        return True

    def _fix_sandhi(self, tokens, i, tk):
        syl = decode(tk.phonemes)
        if not syl or len(syl) != len(tk.text):
            return False
        ini, fin = self._read(tk.text)
        if len(fin) != len(tk.text):
            return False
        nxt = self._next(tokens, i)
        nxt_text = nxt.text if nxt else ""
        out = list(tk.phonemes)
        n = 0
        for k, (start, end, _ini, _fin) in enumerate(syl):
            if not restore_tone(tk.text, k, fin, _fin[-1], nxt_text):
                continue
            pre = fin[k]
            if not pre or pre[-1] == _fin[-1]:
                continue
            out[end - 1] = pre[-1]
            n += 1
        if not n:
            return False
        tk.phonemes = "".join(out)
        self.n_sandhi += n
        return True


# --------------------------------------------------------------------------- install
def load_phrases(path=PHRASES):
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    payload = doc["phrases"] if "phrases" in doc else doc
    for word, readings in payload.items():
        if len(readings) != len(word):
            raise ValueError(f"{path}: {word!r} has {len(readings)} readings for {len(word)} chars")
    return payload


def _frontend_holders(target):
    """(frontend_holder, frontend) -- accept a misaki ZHG2P or a KPipeline.

    ORDER MATTERS: a KPipeline also has a `.frontend` attribute once anything (e.g. an earlier
    `g2p_reading.enable(<KPipeline>)`) has set one, and that attribute is the WRONG object -- the
    callable that actually reads text is `kpipeline.g2p` (a misaki ZHG2P).  Prefer `.g2p` when it
    carries a front end, otherwise use `.frontend`.  (Measured: installing on the KPipeline's own
    `.frontend` leaves the real ZHG2P unpatched, so PathA silently kept 获得=de5 while the runtime
    rebuilt it to de2 -- 6/103 divergent sentences in the G4-style harness.)
    """
    g = getattr(target, "g2p", None)
    if g is not None and hasattr(g, "frontend"):
        return g, g.frontend
    if hasattr(target, "frontend"):
        return target, target.frontend
    if hasattr(target, "_get_initials_finals"):
        raise TypeError("pass the owner (ZHG2P/KPipeline), not the bare front end: "
                        "the wrapper has to be installed on the holder")
    raise TypeError(f"cannot find a misaki front end on {type(target).__name__}")


def install(target, phrases_path=PHRASES):
    """Wrap `target`'s front end in place and load the phrase table.  Returns `target`."""
    holder, fe = _frontend_holders(target)
    if isinstance(fe, B1Frontend):            # idempotent
        return target
    holder.frontend = B1Frontend(fe, getattr(holder, "unk", "❓"))
    from pypinyin import load_phrases_dict
    payload = load_phrases(phrases_path)
    load_phrases_dict(payload)                # AFTER construction: __init__ would reload large_pinyin
    print(f"G2P_B1 enabled: {len(payload)} phrases, tone_sandhi rules {N_SANDHI_RULES}")
    return target


# --------------------------------------------------------------------------- selftest
def _build_g2p():
    """The same ZHG2P the corpus generator and the deployment runtime build (AGENTS.md #4: en)."""
    from misaki import en, espeak, zh
    en_g2p = en.G2P(trf=False, british=False,
                    fallback=espeak.EspeakFallback(british=False), unk="")
    return zh.ZHG2P(version="1.1", en_callable=lambda t: en_g2p(t)[0])


def _build_stack(install_b1=True):
    """D0 when `install_b1` is False, else R8 (the existing layer) + B1 -- the shipping stack."""
    g2p = _build_g2p()
    if not install_b1:
        return g2p
    import g2p_reading
    g2p_reading.enable(g2p)          # B1 assumes the single-character 为 flip is on
    return install(g2p)


def _load_gold(path=GOLD):
    rows = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    return rows


def _pair(py):
    from pypinyin import load_single_dict
    cache = _pair.cache
    if py not in cache:
        fe = _pair.fe
        load_single_dict({ord("\u3007"): py})
        ini, fin = fe._get_initials_finals("\u3007")
        load_single_dict({ord("\u3007"): "ling2"})
        cache[py] = (ini[0], fin[0])
    return cache[py]


_pair.cache = {}
_pair.fe = None


def _with_tokens(g2p, text):
    """(phoneme string, tokens) -- misaki's ZHG2P drops the token list, so proxy its front end."""
    cap = []

    class Proxy:
        def __init__(self, fe):
            self.fe = fe

        def __getattr__(self, k):
            return getattr(self.fe, k)

        def __call__(self, *a, **kw):
            res, toks = self.fe(*a, **kw)
            cap.append(toks)
            return res, toks

    orig = g2p.frontend
    g2p.frontend = Proxy(orig)
    try:
        ps = g2p(text)[0]
    finally:
        g2p.frontend = orig
    return ps, (cap[-1] if cap else [])


def _reading_of(g2p, text, i):
    """Surface (initial, final+tone) of character `i`, decoded from the real phoneme string."""
    ps, tokens = _with_tokens(g2p, text)
    cursor = 0
    for tk in tokens or []:
        if not tk.text or tk.tag in ("x", "eng"):
            continue
        k = text.find(tk.text, cursor)
        if k < 0:
            continue
        cursor = k + len(tk.text)
        syl = decode(tk.phonemes or "")
        if not syl:
            continue
        if len(syl) == len(tk.text) - 1 and tk.text.endswith("儿"):
            syl = syl + [(-1, -1, "", "er5")]      # erhua: 儿 is absorbed into the previous final
        if len(syl) != len(tk.text):
            continue
        if k <= i < k + len(tk.text):
            return syl[i - k][2], syl[i - k][3]
    return None


def _structure(ps):
    return (len(ps), ps.count("/"),
            tuple(i for i, c in enumerate(ps) if c in ';:,.!?—…"()“” '))


def report(arm="b1", quiet=False):
    """Score the corrected gold for one arm.  Returns a dict (also used by --selftest)."""
    gold = _load_gold()
    g2p = _build_stack(install_b1=(arm != "d0"))
    entry = g2p.frontend
    while getattr(entry, "fe", None) is not None:
        entry = entry.fe
    _pair.fe = entry      # never build a fresh ZHFrontend: its __init__ reloads large_pinyin
    if arm == "b1":
        install(g2p)
    n = ok = sandhi = 0
    struct_bad = 0
    status = {}
    for r in gold:
        got = _reading_of(g2p, r["text"], r["i"])
        n += 1
        if got is None:
            status["unattributed"] = status.get("unattributed", 0) + 1
            continue
        want = _pair(r["gold"])
        if got == want:
            ok += 1
        elif got[1][:-1].replace("R", "") == want[1][:-1].replace("R", "") and got[1][-1] == "5":
            sandhi += 1
        status["wrong"] = status.get("wrong", 0) + 1
        if not quiet and status["wrong"] <= 5:
            print(f"  miss {r['id']} {r['char']} gold={r['gold']} got={''.join(got)}")
    n_scored = n - status.get("unattributed", 0)
    acc = ok / n_scored if n_scored else 0.0
    return {"n": n, "n_scored": n_scored, "ok": ok, "acc": acc,
            "acc_all_rows": ok / n if n else 0.0, "tone_sandhi": sandhi, "status": status}


def selftest() -> int:
    fails = []
    if not os.path.exists(GOLD):
        print(f"SELFTEST: FAIL -- gold not found: {GOLD}")
        return 1
    payload = load_phrases()
    if len(payload) != 18:
        fails.append(f"expected 18 phrase entries, got {len(payload)}")
    # rules
    for word, idx, pre, surf, nxt, want in [
            ("林地", 1, ["in2", "i4"], "5", "", True),
            ("获得", 1, ["uo4", "e2"], "5", "", True),
            ("头发", 1, ["ou2", "a4"], "5", "", True),
            ("银行行长", 2, ["in2", "ang2", "ang2", "ang3"], "5", "", True),
            ("跑得", 1, ["ao3", "e2"], "5", "快", False),
            ("得", 0, ["e2"], "5", "快", False),
            ("得", 0, ["e2"], "5", "中", True),
            ("忽地", 1, ["u1", "i4"], "5", "", False)]:
        got = restore_tone(word, idx, pre, surf, nxt)
        if got != want:
            fails.append(f"restore_tone {word}[{idx}] want {want} got {got}")
    if not keep_wei4("共") or not keep_wei4("只") or keep_wei4("两家"):
        fails.append("keep_wei4 guards")

    base = report("d0", quiet=True)
    b1 = report("b1", quiet=True)
    for tag, r in (("D0   ", base), ("D1+B1", b1)):
        print(f"  {tag}: acc {r['ok']}/{r['n_scored']} = {r['acc'] * 100:.2f}%  "
              f"tone_sandhi {r['tone_sandhi']}  "
              f"(all-rows {r['ok']}/{r['n']} = {r['acc_all_rows'] * 100:.2f}%; "
              f"unattributed {r['status'].get('unattributed', 0)})")
    if b1["acc"] < 0.949:
        fails.append(f"B1 acc {b1['acc'] * 100:.2f}% < 94.9%")
    if b1["tone_sandhi"] > 3:
        fails.append(f"tone_sandhi {b1['tone_sandhi']} > 3")
    if b1["ok"] <= base["ok"]:
        fails.append("B1 did not improve on D0 -- is the layer actually installed?")

    # structural contract + vocabulary, on every gold sentence
    cfg = json.load(open(os.path.join(ROOT, "data/config_zh.json"), encoding="utf-8"))
    vocab = cfg["vocab"]
    if len(vocab) != 171:
        fails.append(f"vocab is {len(vocab)}, expected 171")
    g0 = _build_g2p()
    g1 = _build_stack()
    bad = 0
    oov = 0
    seen = set()
    for text in {r["text"] for r in _load_gold()}:
        a, b = g0(text)[0], g1(text)[0]
        if _structure(a) != _structure(b):
            bad += 1
            if bad <= 3:
                print(f"  CONTRACT {text[:30]!r}")
        for ch in a + b:
            seen.add(ch)
    oov = len([c for c in seen if c not in vocab])
    if bad:
        fails.append(f"{bad} structural violations")
    if oov:
        fails.append(f"{oov} symbols outside the 171-symbol vocab")
    print(f"  contract violations {bad}   out-of-vocab symbols {oov}   vocab {len(vocab)}"
          f"   sentences {len({r['text'] for r in _load_gold()})}")
    if fails:
        print("SELFTEST: FAIL")
        for f in fails:
            print("  -", f)
        return 1
    print("SELFTEST: PASS (acc, tone_sandhi, structure, vocab)")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="B1 reading layer for the Mandarin G2P (default OFF).")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--report", action="store_true", help="print the two arms' numbers, no assertion")
    args = ap.parse_args(argv)
    if args.selftest or args.report:
        if args.selftest:
            return selftest()
        b, r = report("d0", quiet=True), report("b1", quiet=True)
        print(f"D0    {b['ok']}/{b['n_scored']} = {b['acc'] * 100:.2f}%  sandhi {b['tone_sandhi']}"
              f"  (all-rows {b['acc_all_rows'] * 100:.2f}%)")
        print(f"D1+B1 {r['ok']}/{r['n_scored']} = {r['acc'] * 100:.2f}%  sandhi {r['tone_sandhi']}"
              f"  (all-rows {r['acc_all_rows'] * 100:.2f}%)")
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
