#!/usr/bin/env python
"""Dump the Python-side G2P data into the JSON files `g2p.mjs` loads.

Everything here is derived from the SAME packages the deployment runtime uses, in the SAME
initialisation order (`misaki.zh_frontend.ZHFrontend.__init__` -> large_pinyin.load() ->
load_phrases_dict(15 overrides) -> load_single_dict(地)), so the tables are the runtime's tables.

Outputs (all minified JSON, in `data/` next to this file; the directory is git-ignored -- it is
 ~20 MB and fully regenerable):
  pinyin_chars.json    char -> compact code (initials index + finals-tone3 index)
  pinyin_phrases.json  full pypinyin phrase table (411,967 entries) as compact codes
  pinyin_pruned.json   the C2 corpus-derived subset (scripts/large_pinyin_corpus.json)
  jieba_dict.json      word -> [freq, pos_tag]
  posseg_model.json    char_state_tab / start / trans / emit  (jieba.posseg HMM)
  finalseg_model.json  start / trans / emit                   (jieba.finalseg HMM)
  sizes.json           measured byte counts (original source / minified / gzip) + load timings

Run (any interpreter that has the `zh` extras installed, e.g. `pip install -e ".[zh]"`):
     python scripts/browser_g2p/build_data.py
"""
import gzip
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")


def site_packages_of(modname):
    """Directory that holds a package's parent -- used only to report original source sizes."""
    import importlib.util
    spec = importlib.util.find_spec(modname)
    if spec is None or not spec.origin:
        raise SystemExit(f"missing dependency: {modname!r} (pip install -e \".[zh]\")")
    return os.path.dirname(os.path.dirname(os.path.abspath(spec.origin)))


SP = site_packages_of("pypinyin")
if SP not in sys.path:
    sys.path.insert(0, SP)

os.makedirs(OUT, exist_ok=True)

from pypinyin import lazy_pinyin, Style            # noqa: E402
from pypinyin.constants import PINYIN_DICT, PHRASES_DICT   # noqa: E402
from misaki.zh_frontend import ZHFrontend          # noqa: E402

t0 = time.time()
FE = ZHFrontend()                                  # exact runtime init order; do not reorder
print("[init] runtime-identical frontend ready in %.1fs" % (time.time() - t0))


def jdump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def save(name, text):
    p = os.path.join(OUT, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    raw = os.path.getsize(p)
    gz = len(gzip.compress(text.encode("utf-8"), 9))
    print("[data] %-22s %9d B minified  %9d B gzip" % (name, raw, gz))
    return raw, gz


def src_bytes(*names):
    n = 0
    for x in names:
        n += os.path.getsize(os.path.join(SP, x))
    return n


def py_lp(word, style):
    return lazy_pinyin(word, style=style, neutral_tone_with_five=True)


# ---------------------------------------------------------------- pypinyin tables
B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def check_alphabet():
    # grow the alphabets with everything the phrase table needs, not just single chars
    global INITIALS, FINALS, FIND, IIND
    ini = set()
    fin = set()
    for n in PINYIN_DICT:
        ini.add(py_lp(chr(n), Style.INITIALS)[0])
        fin.add(py_lp(chr(n), Style.FINALS_TONE3)[0])
    for k in PHRASES_DICT:
        for i, f in zip(py_lp(k, Style.INITIALS), py_lp(k, Style.FINALS_TONE3)):
            ini.add(i)
            fin.add(f)
    INITIALS = sorted(ini)
    FINALS = sorted(fin)
    FIND = {x: i for i, x in enumerate(FINALS)}
    IIND = {x: i for i, x in enumerate(INITIALS)}
    assert len(INITIALS) <= len(B64), len(INITIALS)
    assert len(FINALS) <= len(B64) ** 2, len(FINALS)
    print("[tbl] initials=%d finals=%d" % (len(INITIALS), len(FINALS)))


check_alphabet()


def code_of(word):
    ii = py_lp(word, Style.INITIALS)
    ff = py_lp(word, Style.FINALS_TONE3)
    assert len(ii) == len(ff), (word, ii, ff)
    out = []
    for i, f in zip(ii, ff):
        b = FIND[f]
        out.append(B64[IIND[i]] + B64[b // 64] + B64[b % 64])
    return "".join(out)


t0 = time.time()
chars = {chr(n): code_of(chr(n)) for n in PINYIN_DICT}
chars_raw, chars_gz = save("pinyin_chars.json",
                           jdump({"initials": INITIALS, "finals": FINALS, "chars": chars}))
print("[tbl] chars %d in %.1fs" % (len(chars), time.time() - t0))

t0 = time.time()
phrases = {k: code_of(k) for k in PHRASES_DICT}
phr_raw, phr_gz = save("pinyin_phrases.json", jdump(phrases))
print("[tbl] phrases %d in %.1fs" % (len(phrases), time.time() - t0))

pruned_src = os.path.join(os.path.dirname(os.path.dirname(HERE)), "scripts",
                           "large_pinyin_corpus.json")
with open(pruned_src, encoding="utf-8") as f:
    pruned_keys = json.load(f)
missing = [k for k in pruned_keys if k not in PHRASES_DICT]
pruned = {k: code_of(k) for k in pruned_keys if k in PHRASES_DICT}
prn_raw, prn_gz = save("pinyin_pruned.json", jdump(pruned))
print("[tbl] pruned %d entries (input %d, missing-in-full-table %d)"
      % (len(pruned), len(pruned_keys), len(missing)))

# ---------------------------------------------------------------- jieba dict + HMMs
import jieba                      # noqa: E402
import jieba.posseg as psg        # noqa: E402
t0 = time.time()
psg.dt.initialize()
print("[init] jieba dict ready in %.1fs" % (time.time() - t0))

dict_path = os.path.join(os.path.dirname(jieba.__file__), "dict.txt")
wordcat = {}
for line in open(dict_path, "rb"):
    line = line.strip().decode("utf-8")
    if not line:
        continue
    w, fr, tg = line.split(" ")
    wordcat[w] = [int(fr), tg]
jb_raw, jb_gz = save("jieba_dict.json", jdump(wordcat))
print("[tbl] jieba words %d" % len(wordcat))

from jieba.posseg.char_state_tab import P as PSTATE   # noqa: E402
from jieba.posseg.prob_start import P as PSTART      # noqa: E402
from jieba.posseg.prob_trans import P as PTRANS      # noqa: E402
from jieba.posseg.prob_emit import P as PEMIT        # noqa: E402


def st(s):
    return s[0] + s[1]


posseg = {
    "cst": {c: [st(x) for x in v] for c, v in PSTATE.items()},
    "start": {st(k): v for k, v in PSTART.items()},
    "trans": {st(k): {st(k2): v2 for k2, v2 in v.items()} for k, v in PTRANS.items()},
    "emit": {st(k): v for k, v in PEMIT.items()},
}
ps_raw, ps_gz = save("posseg_model.json", jdump(posseg))
print("[tbl] posseg states=%d emit=%d" % (len(PEMIT), sum(len(v) for v in PEMIT.values())))

from jieba.finalseg.prob_start import P as FSTART     # noqa: E402
from jieba.finalseg.prob_trans import P as FTRANS     # noqa: E402
from jieba.finalseg.prob_emit import P as FEMIT       # noqa: E402
finseg = {"start": FSTART, "trans": FTRANS, "emit": FEMIT}
fs_raw, fs_gz = save("finalseg_model.json", jdump(finseg))
print("[tbl] finalseg chars=%d" % len(FEMIT["B"]))

# ---------------------------------------------------------------- python str.isnumeric() ranges
# tone_sandhi uses word[i].isnumeric() (一/个 rules). JS has no Numeric_Type property escape, so we
# ship the exact code-point set as ranges instead of guessing.
rng = []
cp = 0
while cp <= 0x10FFFF:
    if chr(cp).isnumeric():
        lo = cp
        while cp + 1 <= 0x10FFFF and chr(cp + 1).isnumeric():
            cp += 1
        rng.append([lo, cp])
    cp += 1
nm_raw, nm_gz = save("py_numeric.json", jdump(rng))
print("[tbl] isnumeric ranges %d (code points %d)" % (len(rng), sum(b - a + 1 for a, b in rng)))

sizes = {
    "files": {
        "pinyin_chars.json": {
            "bytes": chars_raw, "gzip": chars_gz,
            "original": src_bytes("pypinyin_dict/pinyin_data/pinyin.py"),
            "original_what": "pypinyin_dict/pinyin_data/pinyin.py"},
        "pinyin_phrases.json": {
            "bytes": phr_raw, "gzip": phr_gz,
            "original": src_bytes(*[f"pypinyin_dict/phrase_pinyin_data/large_pinyin_{i}.py"
                                    for i in range(11)],
                                  "pypinyin_dict/phrase_pinyin_data/large_pinyin.py"),
            "original_what": "pypinyin_dict/phrase_pinyin_data/large_pinyin_0..10.py"},
        "pinyin_pruned.json": {
            "bytes": prn_raw, "gzip": prn_gz,
            "original": os.path.getsize(pruned_src),
            "original_what": "scripts/large_pinyin_corpus.json (C2 corpus subset)"},
        "jieba_dict.json": {
            "bytes": jb_raw, "gzip": jb_gz,
            "original": os.path.getsize(dict_path),
            "original_what": "jieba/dict.txt"},
        "posseg_model.json": {
            "bytes": ps_raw, "gzip": ps_gz,
            "original": src_bytes("jieba/posseg/char_state_tab.py", "jieba/posseg/prob_start.py",
                                  "jieba/posseg/prob_trans.py", "jieba/posseg/prob_emit.py"),
            "original_what": "jieba/posseg/{char_state_tab,prob_start,prob_trans,prob_emit}.py"},
        "py_numeric.json": {
            "bytes": nm_raw, "gzip": nm_gz, "original": 0,
            "original_what": "derived (str.isnumeric() code points), no source file"},
        "finalseg_model.json": {
            "bytes": fs_raw, "gzip": fs_gz,
            "original": src_bytes("jieba/finalseg/prob_start.py", "jieba/finalseg/prob_trans.py",
                                  "jieba/finalseg/prob_emit.py"),
            "original_what": "jieba/finalseg/{prob_start,prob_trans,prob_emit}.py"},
    },
    "pruned_entries": len(pruned),
    "full_phrase_entries": len(phrases),
    "chars": len(chars),
    "jieba_words": len(wordcat),
}
sizes["total"] = {
    "bytes": sum(v["bytes"] for v in sizes["files"].values()),
    "gzip": sum(v["gzip"] for v in sizes["files"].values()),
    "original": sum(v["original"] for v in sizes["files"].values()),
}
# without the full phrase table (i.e. the pruned C2 variant that a browser build would ship)
# Two shippable bundles. `sizes["total"]` above sums EVERY file produced, which double-counts
# the phrase table (both the full and the pruned variant are on disk). A browser build ships
# exactly one of them, so the numbers a reader needs are these two -- not `total`.
sizes["total_shipped_full"] = {
    "bytes": sizes["total"]["bytes"] - prn_raw,
    "gzip": sizes["total"]["gzip"] - prn_gz,
    "original": sizes["total"]["original"] - sizes["files"]["pinyin_pruned.json"]["original"],
}
sizes["total_pruned"] = {
    "bytes": sizes["total_shipped_full"]["bytes"] - phr_raw + prn_raw,
    "gzip": sizes["total_shipped_full"]["gzip"] - phr_gz + prn_gz,
    "original": sizes["total_shipped_full"]["original"]
    - sizes["files"]["pinyin_phrases.json"]["original"]
    + sizes["files"]["pinyin_pruned.json"]["original"],
}
with open(os.path.join(OUT, "sizes.json"), "w", encoding="utf-8") as f:
    json.dump(sizes, f, indent=1, sort_keys=True)
print("[data] shipped bundle (full phrase table) %d B minified / %d B gzip"
      % (sizes["total_shipped_full"]["bytes"], sizes["total_shipped_full"]["gzip"]))
print("[data] shipped bundle (pruned phrase table)    %d B minified / %d B gzip"
      % (sizes["total_pruned"]["bytes"], sizes["total_pruned"]["gzip"]))
print("[done] %.1fs" % (time.time() - t0))
