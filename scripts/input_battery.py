#!/usr/bin/env python
"""Input battery (G4, v1.2.1): does the front end survive REAL user input, in both modes?

Why this exists: `product-levers.md` 4.2 measured that 5 classes of ordinary pasted text (URL, e-mail,
emoji, rare CJK, Korean) made the strict front end raise `OOVError` and read NOTHING. That behaviour is
correct for the training/deployment contract (AGENTS.md #2: a silently dropped word is an inaudible
hole) and wrong for a product surface. v1.2.1 therefore adds a TOLERANT mode and this battery is its
gate. Strict stays the default.

For every input the battery reports, for each mode:
  strict   (default)      reads it, or raises OOVError. `exp` below is the FROZEN expectation: the set
                          of inputs strict refuses must not grow (a fix may shrink it, never enlarge it).
  tolerant (opt-in)       must never raise. It must either produce non-empty audio, or record the drop
                          in `last_dropped` and emit a warning. Silent dropping is a FAIL.

usage:
  $PY scripts/input_battery.py                       # gate against the shipped v1.2.1 artifacts
  $PY scripts/input_battery.py --corpus              # also prove well-formed text is untouched
  $PY scripts/input_battery.py --emit                # print measured outcomes (to re-freeze `exp`)
"""
import argparse
import json
import os
import sys
import warnings

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import paradee_zh as P  # noqa: E402

# id, class, text, voice, exp      exp: "ok" = strict reads it | "oov" = strict must raise
BATTERY = [
    ("cur_rmb",       "money",     "这件大衣 ¥1,280。",                     "zh", "ok"),
    ("cur_usd",       "money",     "预算 US$ 3,200。",                      "zh", "ok"),
    ("thousands",     "number",    "共有 268,000 人参加。",                  "zh", "ok"),
    ("iso_date",      "date",      "会议定在 2024-03-05。",                  "zh", "ok"),
    ("iso_date_endash", "date",    "会议定在 2024–03–05。",                  "zh", "ok"),
    ("cn_date",       "date",      "2024年3月5日 上午九点。",                "zh", "ok"),
    ("neg_temp",      "unit",      "今天 -5℃。",                            "zh", "ok"),
    ("multiply",      "unit",      "面积 3×5 平方米。",                      "zh", "ok"),
    ("approx",        "unit",      "大约 ≈20 人。",                          "zh", "ok"),
    ("clock",         "time",      "9:30 开会。",                           "zh", "ok"),
    ("phone",         "id",        "电话 400-800-1234。",                    "zh", "ok"),
    ("long_digits",   "id",        "订单号 20240305001。",                   "zh", "ok"),
    ("percent",       "number",    "增长了 12.5%。",                         "zh", "ok"),
    ("decimal",       "number",    "比例是 3.14。",                          "zh", "ok"),
    ("fraction",      "number",    "有 3/4 的人同意。",                       "zh", "ok"),
    ("dash_range",    "number",    "需要 3-5 天。",                          "zh", "ok"),
    ("dash_range_sp", "number",    "第 3 – 5 章。",                          "zh", "ok"),
    ("pct_range_hyphen", "number", "增长 10%-20%。",                         "zh", "ok"),
    ("pct_range_endash", "number", "增长 10%–20%。",                         "zh", "ok"),
    ("newline",       "layout",    "第一行\n第二行",                          "zh", "ok"),
    ("mixed_en",      "code-switch", "帮我 check 一下 latency。",            "zh", "ok"),
    ("en_currency",   "money",     "$ 31 million",                          "af_heart", "ok"),
    ("en_range",      "number",    "2013 - 2015",                           "af_heart", "ok"),
    ("url",           "url",       "详见 https://example.com/a?b=1",         "zh", "oov"),
    # "www.x.com" does NOT crash: the English G2P reads it as words. Wrong pronunciation, no error;
    # tolerant mode removes it (P-T1 freezes the strict SET, and this item is not in it).
    ("url_www",       "url",       "访问 www.example.com 查看",              "zh", "ok"),
    ("email",         "email",     "联系 a.b@example.com 就行",              "zh", "oov"),
    ("emoji",         "emoji",     "好的👍我们明天见。",                       "zh", "oov"),
    ("emoji_zwj",     "emoji",     "家庭👨‍👩‍👧合影",                          "zh", "oov"),
    ("rare_cjk",      "rare",      "这个字 𠮷 很少见。",                      "zh", "oov"),
    ("korean",        "script",    "안녕하세요.",                             "zh", "oov"),
    ("zero_width",    "layout",    "你好\u200b世界",                          "zh", "oov"),
]


def run_one(tts, text, voice):
    """(ok, dropped, warned, audio_samples). Never raises for the tolerant arm; strict raises upward."""
    warnings.simplefilter("always")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        wav = tts(text, voice)
        dropped = list(getattr(tts, "last_dropped", []))
        warned = [str(w.message)[:60] for w in caught]
    return len(wav) > 0, dropped, warned, len(wav)


INTENTIONAL_REMOVAL = {"url", "url_www", "email", "emoji", "emoji_zwj",
                       "rare_cjk", "korean", "zero_width"}


def corpus_identity(paths):
    """P-T4: sanitize_text must return well-formed text UNCHANGED."""
    bad = []
    n = 0
    for path in paths:
        with open(path, encoding="utf-8") as f:
            rows = json.load(f)
        for r in rows:
            n += 1
            t = r["text"] if isinstance(r, dict) else r
            if P.sanitize_text(t) != t:
                bad.append((os.path.basename(path), t[:40], P.sanitize_text(t)[:40]))
    return n, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--onnx", default="models/paradee_zh_en_v1.2.1/paradee_int8.onnx")
    ap.add_argument("--config", default="models/paradee_zh_en_v1.2.1/config.json")
    ap.add_argument("--out", default="out/reports/input_battery.json")
    ap.add_argument("--corpus", action="store_true", help="also check 24k corpus sentences are unchanged")
    ap.add_argument("--emit", action="store_true", help="print measured outcomes instead of judging")
    A = ap.parse_args()

    onnx = A.onnx if os.path.isabs(A.onnx) else os.path.join(ROOT, A.onnx)
    cfg = A.config if os.path.isabs(A.config) else os.path.join(ROOT, A.config)
    strict = P.ParadeeZhEn(onnx, cfg, threads=1, tolerant=False)
    tol = P.ParadeeZhEn(onnx, cfg, threads=1, tolerant=True)
    for t in (strict, tol):
        t.g2p("zh")                                     # build the front end once, outside the timing

    rows, fails = [], []
    for bid, cls, text, voice, exp in BATTERY:
        rec = {"id": bid, "class": cls, "text": text, "voice": voice, "exp": exp}
        try:
            ok_s, drop_s, warn_s, n_s = run_one(strict, text, voice)
            rec["strict"] = {"ok": ok_s, "samples": n_s}
        except P.OOVError as e:
            rec["strict"] = {"ok": False, "oov": True, "why": str(e)[:90]}
        try:
            ok_t, drop_t, warn_t, n_t = run_one(tol, text, voice)
            rec["tolerant"] = {"ok": True, "audio": ok_t, "samples": n_t,
                               "dropped": drop_t, "warned": len(warn_t)}
        except Exception as e:                          # noqa: BLE001 -- that IS the failure
            rec["tolerant"] = {"ok": False, "exc": f"{type(e).__name__}: {e}"[:120]}
        rows.append(rec)

        if rec["strict"]["ok"] and bid not in INTENTIONAL_REMOVAL:
            # P-T4: tolerant must not change ONE phoneme of text that strict already reads correctly.
            # Items whose whole point is removal (URL / e-mail / emoji / rare / Korean / zero-width) are
            # excluded: tolerant is SUPPOSED to read less there.
            same = strict.phonemize(text, voice)[0] == tol.phonemize(text, voice)[0]
            rec["same_phonemes"] = same
            if not same:
                fails.append(f"{bid}: tolerant changes the phonemes of text strict reads correctly")

        got = "ok" if rec["strict"]["ok"] else "oov"
        if got != exp:
            fails.append(f"{bid}: strict is {got}, frozen expectation is {exp}")
        t = rec["tolerant"]
        if not t["ok"]:
            fails.append(f"{bid}: tolerant raised {t.get('exc')}")
        elif not t["audio"]:
            if not t["dropped"]:
                fails.append(f"{bid}: tolerant produced no audio and recorded no drop (silent drop)")
            elif not t["warned"]:
                fails.append(f"{bid}: tolerant dropped text without a warning")

    report = {"n": len(rows), "fails": fails, "rows": rows}

    if A.corpus:
        n, bad = corpus_identity([os.path.join(ROOT, "data/sents", f) for f in ("zh.json", "en.json", "cs.json")])
        report["corpus"] = {"n": n, "changed": len(bad), "examples": bad[:5]}
        if bad:
            fails.append(f"corpus: {len(bad)}/{n} sentences would be rewritten by sanitize_text")

    if A.emit:
        for r in rows:
            s, t = r["strict"], r["tolerant"]
            print(f"{r['id']:<18} exp={r['exp']:<4} strict={'ok ' if s['ok'] else 'OOV'} "
                  f"tol_audio={'Y' if t.get('audio') else 'n'} dropped={len(t.get('dropped', []))}")
    else:
        for f in fails:
            print("FAIL", f)
        print(f"{'PASS' if not fails else 'FAIL'}: input battery {len(rows)} inputs, "
              f"{len(fails)} failures"
              + (f", corpus {report['corpus']['n']} sentences {report['corpus']['changed']} changed"
                 if A.corpus else ""))
    out = A.out if os.path.isabs(A.out) else os.path.join(ROOT, A.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    report["verdict"] = "PASS" if not fails else "FAIL"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("wrote", out)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
