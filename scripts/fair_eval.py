#!/usr/bin/env python3
"""Fair, symmetric benchmark scorer (Fair Benchmark Protocol v2) for ShuoTTS v3.2+.

Why this exists (GitHub Issue #4)
---------------------------------
Evaluating TTS systems against a single engine's `normalize_text()` string introduces
asymmetric reference-format bias:
  1. Valid Mandarin spoken synonyms are unfairly penalized when another system chooses a
     different equally natural verbalization:
       - `14:05` -> "十四点零五分" vs "十四点五分"
       - `18:40` -> "十八点四十" vs "十八点四十分"
       - `1200`  -> "一千两百" vs "一千二百"
       - `2.4×1.2` -> "二点四乘一点二" vs "二点四乘以一点二"
       - `≈30`   -> "约等于三十" vs "约三十"
       - `-5℃`   -> "零下五度" vs "负五摄氏度"
       - `8月14日` -> "八月十四" / "八月十四号" / "八月十四日"
  2. ASR engines (especially Whisper on `en` and `cs`) non-deterministically emit Arabic
     digits (`3`, `260`, `8.2`, `9.30`, `10`) vs spoken words (`三`, `二百六十`, `八点二`,
     `nine thirty`, `ten`), adding random noise to EVERY system.

Design contract (strict symmetry & anti-inflation)
--------------------------------------------------
  * Every canonicalization rule is applied IDENTICALLY to BOTH `ref_norm` and `hyp`.
  * Genuine TTS failures are NEVER forgiven:
      - Dropped minus signs (`-5℃` -> "五摄氏度") remain errors.
      - Digit-magnitude hallucinations (`¥2,450,000` -> "两千四百五十元分分") remain errors.
      - Spurious leading fillers (`哼`, `啊`) remain errors.
      - Chinese homophone confusions (`全角`/`拳脚`, `坐`/`做`) are NOT collapsed.
  * Used as the mandatory primary ruler for `v3.2.0+` evaluations; historical `v1.x–v3.1.0`
    published tables in `release/benchmarks/table.json` are kept frozen for reproducibility.

Usage
-----
  python scripts/fair_eval.py --selftest
  python scripts/fair_eval.py --bench-dir release/benchmarks
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

_ZH_DIG = "零一二三四五六七八九"
_ZH_NUM = "零一二三四五六七八九十百千万亿两〇"

# ---------------------------------------------------------------------------
# Pure-Python Arabic -> Chinese spoken numeral helper (zero external dep fallback)
# ---------------------------------------------------------------------------
_CN_LOW = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九"]
_CN_UNIT = ["", "十", "百", "千", "万", "十", "百", "千", "亿", "十", "百", "千", "万"]


def _int_to_zh(s: str) -> str:
    s = s.lstrip("0")
    if not s:
        return "零"
    if len(s) > len(_CN_UNIT):
        return "".join(_CN_LOW[int(c)] for c in s)
    n = len(s)
    out = []
    for i, ch in enumerate(s):
        d = int(ch)
        pos = n - i - 1
        if d != 0:
            out.append(_CN_LOW[d] + _CN_UNIT[pos])
        else:
            if pos % 4 == 0:
                out.append("零" + _CN_UNIT[pos])
            if i > 0 and (not out or not out[-1].endswith("零")):
                out.append("零")
    res = "".join(out)
    while "零零" in res:
        res = res.replace("零零", "零")
    res = res.replace("零万", "万").replace("零亿", "亿").replace("亿万", "亿")
    res = res.strip("零") or "零"
    res = re.sub(r"([万亿])零([一二三四五六七八九]千)", r"\1\2", res)
    if res.startswith("一十"):
        res = res[1:]
    return res


def _num_to_zh(s: str) -> str:
    if "." in s:
        a, b = s.split(".", 1)
        return _int_to_zh(a) + "点" + "".join(_CN_LOW[int(c)] for c in b if c.isdigit())
    # 4-digit year-like reading in e.g. 2026年 -> 二零二六年
    return _int_to_zh(s)


# ---------------------------------------------------------------------------
# Pure-Python Arabic -> English spoken words (for symmetric EN WER)
# ---------------------------------------------------------------------------
_EN_ONES = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen",
]
_EN_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def _en_int(n: int) -> str:
    if n < 0:
        return "minus " + _en_int(-n)
    if n < 20:
        return _EN_ONES[n]
    if n < 100:
        t, r = divmod(n, 10)
        return _EN_TENS[t] + (f" {_EN_ONES[r]}" if r else "")
    if n < 1000:
        h, r = divmod(n, 100)
        return f"{_EN_ONES[h]} hundred" + (f" {_en_int(r)}" if r else "")
    if n < 1_000_000:
        k, r = divmod(n, 1000)
        return f"{_en_int(k)} thousand" + (f" {_en_int(r)}" if r else "")
    return str(n)


def _en_time_repl(m: re.Match) -> str:
    hh, mm = int(m.group(1)), int(m.group(2))
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return m.group(0)
    if mm == 0:
        return _en_int(hh)
    if mm < 10:
        return f"{_en_int(hh)} oh {_en_int(mm)}"
    return f"{_en_int(hh)} {_en_int(mm)}"


_CC = None
_EN_NORM = None


def _t2s(s: str) -> str:
    """Traditional -> Simplified Chinese (matches whisper_cs.py; safe fallback if opencc absent)."""
    global _CC
    if _CC is None:
        try:
            from opencc import OpenCC
            _CC = OpenCC("t2s")
        except Exception:
            _CC = False
    if _CC:
        return _CC.convert(s)
    return s


def _whisper_en_norm(s: str) -> str:
    """Use Whisper's official EnglishTextNormalizer when installed; pure-Python fallback otherwise."""
    global _EN_NORM
    if _EN_NORM is None:
        for mod_name in ("whisper_normalizer.english", "whisper.normalizers"):
            try:
                mod = __import__(mod_name, fromlist=["EnglishTextNormalizer"])
                _EN_NORM = mod.EnglishTextNormalizer()
                break
            except Exception:
                continue
        if _EN_NORM is None:
            _EN_NORM = False
    if _EN_NORM:
        return _EN_NORM(s)
    # Lightweight deterministic contraction expansion matching EnglishTextNormalizer
    s = s.lower().replace("’", "'").replace("‘", "'")
    for pat, rep in (
        (r"\bwon't\b", "will not"),
        (r"\bcan't\b", "cannot"),
        (r"\bshan't\b", "shall not"),
        (r"n't\b", " not"),
        (r"'re\b", " are"),
        (r"'ve\b", " have"),
        (r"'ll\b", " will"),
        (r"'m\b", " am"),
        (r"\bit's\b", "it is"),
        (r"\bthat's\b", "that is"),
        (r"\bthere's\b", "there is"),
        (r"\bwhat's\b", "what is"),
        (r"\bwho's\b", "who is"),
        (r"\bhere's\b", "here is"),
        (r"\blet's\b", "let us"),
    ):
        s = re.sub(pat, rep, s)
    return s


# ---------------------------------------------------------------------------
# Symmetric canonicalizers
# ---------------------------------------------------------------------------
def canon_zh(text: str) -> str:
    """Symmetric canonicalizer for Mandarin (`zh`) applied to BOTH ref and hyp."""
    s = _t2s(text).strip().lower()
    # 1. Strip punctuation & spaces (keep CJK, ASCII alnum, %, ., :)
    s = s.replace("〇", "零")
    # Convert 4-digit year followed by 年 digit-by-digit (e.g., 2026年 -> 二零二六年)
    s = re.sub(
        r"(?<!\d)(\d{4})(?=年)",
        lambda m: "".join(_CN_LOW[int(c)] for c in m.group(1)),
        s,
    )
    # Convert fractions: 1/4 -> 四分之一
    s = re.sub(
        r"(?<!\d)(\d+)/(\d+)(?!\d)",
        lambda m: f"{_int_to_zh(m.group(2))}分之{_int_to_zh(m.group(1))}",
        s,
    )
    # Convert percentages: 3.85% -> 百分之三点八五
    s = re.sub(
        r"(\d+(?:\.\d+)?)%",
        lambda m: "百分之" + _num_to_zh(m.group(1)),
        s,
    )
    # Convert remaining Arabic numbers (integers / decimals) to Chinese spoken numerals
    s = re.sub(r"\d+(?:\.\d+)?", lambda m: _num_to_zh(m.group(0)), s)

    # Keep only CJK + ASCII letters/digits
    s = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", s)

    # 2. Valid Mandarin spoken-synonym equivalences (applied identically to ref & hyp)
    # 两 <-> 二 only in numeral magnitude positions (一千两百 <-> 一千二百; leaves 两个 untouched)
    s = re.sub(r"两([百千万亿])", r"二\1", s)
    # 约等于 <-> 约
    s = s.replace("约等于", "约")
    # 乘以 <-> 乘 (when surrounded by numerals)
    s = re.sub(rf"([{_ZH_NUM}])乘以([{_ZH_NUM}])", r"\1乘\2", s)
    # 零下 <-> 负 (before numeral)
    s = re.sub(rf"零下([{_ZH_NUM}])", r"负\1", s)
    # Time synonyms: 十四点零五分 / 十四点五分 / 十四点零五 -> 十四点五; 十八点四十分 / 十八点四十 -> 十八点四十
    s = re.sub(r"([一二三四五六七八九十]+)点零([一二三四五六七八九])分?", r"\1点\2", s)
    s = re.sub(r"([一二三四五六七八九十]+)点([一二三四五六七八九十]+)分(?!钟)", r"\1点\2", s)
    # Date synonyms: 八月十四日 / 八月十四号 / 八月十四 -> 八月十四
    s = re.sub(r"(月[一二三四五六七八九十]+)[日号]", r"\1", s)
    # Temperature & currency unit variants
    s = re.sub(rf"([{_ZH_NUM}])摄氏度", r"\1度", s)
    s = s.replace("美金", "美元")
    s = re.sub(rf"([{_ZH_NUM}])块(?!钱)", r"\1元", s)
    return s


def canon_cs(text: str) -> str:
    """Symmetric canonicalizer for Mandarin-English code-switching (`cs`)."""
    # Apply the exact same zh numeral/synonym rules while preserving Latin tokens cleanly
    return canon_zh(text)


def canon_en_words(text: str) -> list[str]:
    """Symmetric word-level canonicalizer for English (`en`) applied to BOTH ref and hyp."""
    s = text.strip().replace("’", "'").replace("‘", "'").replace("-", " ")
    # Normalize time expressions BEFORE EnglishTextNormalizer (which leaves 9.30 as 9.30)
    s = re.sub(r"\b(\d{1,2})[:.](\d{2})\b", _en_time_repl, s)
    s = _whisper_en_norm(s)
    s = s.replace("-", " ")
    # Strip commas inside numbers: 1,200 -> 1200
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)
    # Percentages: 25% -> twenty five percent
    s = re.sub(r"\b(\d+)%", lambda m: _en_int(int(m.group(1))) + " percent", s)
    # Standalone integers: 0..999999 -> spoken words (both ref & hyp!)
    s = re.sub(r"\b(\d+)\b", lambda m: _en_int(int(m.group(1))), s)
    # Strip punctuation except intra-word apostrophes
    s = re.sub(r"[^a-z0-9'\s]", " ", s)
    words = [w.strip("'") for w in s.split() if w.strip("'")]
    return words


def edit_distance(a, b) -> int:
    """Standard Levenshtein edit distance on strings or token lists."""
    n, m = len(a), len(b)
    if n == 0:
        return m
    if m == 0:
        return n
    prev = list(range(m + 1))
    for i in range(1, n + 1):
        ai = a[i - 1]
        cur = [i] + [0] * m
        for j in range(1, m + 1):
            cost = 0 if ai == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[m]


def score_utterance(ref_norm: str, hyp: str, lang: str) -> tuple[float, int, int]:
    """Return (rate, edits, ref_len) under Fair Benchmark Protocol v2."""
    if lang == "en":
        r = canon_en_words(ref_norm)
        h = canon_en_words(hyp)
    elif lang == "cs":
        r = canon_cs(ref_norm)
        h = canon_cs(hyp)
    else:
        r = canon_zh(ref_norm)
        h = canon_zh(hyp)
    if not r:
        return 0.0, 0, 0
    ed = edit_distance(r, h)
    return ed / len(r), ed, len(r)


def paired_bootstrap_ci(a: list[float], b: list[float], n_boot: int = 5000, seed: int = 42):
    """Paired bootstrap 95% CI for mean(a - b)."""
    import random
    rng = random.Random(seed)
    n = len(a)
    diffs = [x - y for x, y in zip(a, b)]
    mean_d = sum(diffs) / n
    boots = []
    for _ in range(n_boot):
        s = 0.0
        for _ in range(n):
            s += diffs[rng.randrange(n)]
        boots.append(s / n)
    boots.sort()
    lo = boots[int(0.025 * n_boot)]
    hi = boots[int(0.975 * n_boot)]
    return mean_d, lo, hi


def eval_bench_dir(bench_dir: Path, bootstrap_ref: str = "v32_native"):
    """Score all committed results/*.jsonl under Fair v2 vs Raw (read-only audit)."""
    import paradee_zh

    eval_rows = [json.loads(l) for l in open(bench_dir / "eval_set.jsonl", encoding="utf-8")]
    ev_by_id = {}
    for r in eval_rows:
        r = dict(r)
        r["ref_norm"] = paradee_zh.normalize_text(r["text"], "zh") if r["lang"] in ("zh", "cs") else r["text"]
        ev_by_id[r["id"]] = r

    table = json.load(open(bench_dir / "table.json", encoding="utf-8"))
    order = list(table["systems"].keys())

    per_sys = {}
    for s in order:
        p = bench_dir / "results" / f"{s}.jsonl"
        if not p.exists():
            continue
        rows = [json.loads(l) for l in open(p, encoding="utf-8")]
        zh_raw, zh_fair, zh_core_f, zh_fe_f = [], [], [], []
        en_ed_f = en_len_f = 0
        cs_raw, cs_fair = [], []
        zh_by_id = {}
        en_by_id = {}
        cs_by_id = {}
        for r in rows:
            ev = ev_by_id[r["id"]]
            hyp = r.get("hyp") or ""
            lang = r["lang"]
            rate, ed, rlen = score_utterance(ev["ref_norm"], hyp, lang)
            if lang == "zh":
                zh_raw.append(float(r["cer"]))
                zh_fair.append(rate)
                zh_by_id[r["id"]] = rate
                if ev["category"] in ("number", "tolerant"):
                    zh_fe_f.append(rate)
                else:
                    zh_core_f.append(rate)
            elif lang == "en":
                en_ed_f += ed
                en_len_f += rlen
                en_by_id[r["id"]] = rate
            elif lang == "cs":
                cs_raw.append(float(r["cer"]))
                cs_fair.append(rate)
                cs_by_id[r["id"]] = rate

        raw_zh = (sum(zh_raw) / len(zh_raw)) if zh_raw else (table["systems"][s].get("zh_cer") or {}).get("cer_mean")
        raw_en = (table["systems"][s].get("en_wer") or {}).get("corpus_wer")
        raw_cs = (sum(cs_raw) / len(cs_raw)) if cs_raw else (table["systems"][s].get("cs") or {}).get("cer_mean")
        per_sys[s] = {
            "raw_zh": raw_zh,
            "fair_zh": sum(zh_fair) / len(zh_fair) if zh_fair else None,
            "fair_zh_core": sum(zh_core_f) / len(zh_core_f) if zh_core_f else None,
            "fair_zh_fe": sum(zh_fe_f) / len(zh_fe_f) if zh_fe_f else None,
            "raw_en": raw_en,
            "fair_en": (en_ed_f / en_len_f) if en_len_f else None,
            "raw_cs": raw_cs,
            "fair_cs": sum(cs_fair) / len(cs_fair) if cs_fair else None,
            "zh_by_id": zh_by_id,
            "en_by_id": en_by_id,
            "cs_by_id": cs_by_id,
        }

    def fmt(v):
        return "  n/a " if v is None else f"{100*v:5.2f}%"

    def fdelta(f, r):
        if f is None or r is None:
            return "   n/a "
        return f"{100*(f-r):+6.2f}"

    print(f"\n=== Fair Benchmark Protocol v2 vs Raw (Read-Only Diagnostic Audit, {len(order)} Systems) ===")
    print(f"{'System':12s} | {'ZH Raw':>6s} {'ZH Fair':>7s} {'Δpp':>6s} (Core /  FE ) | "
          f"{'EN Raw':>6s} {'EN Fair':>7s} {'Δpp':>6s} | {'CS Raw':>6s} {'CS Fair':>7s} {'Δpp':>6s}")
    print("-" * 112)
    for s in order:
        d = per_sys[s]
        print(f"{s:12s} | {fmt(d['raw_zh'])} {fmt(d['fair_zh']):>7s} {fdelta(d['fair_zh'], d['raw_zh'])} "
              f"({fmt(d['fair_zh_core'])}/{fmt(d['fair_zh_fe'])}) | "
              f"{fmt(d['raw_en'])} {fmt(d['fair_en']):>7s} {fdelta(d['fair_en'], d['raw_en'])} | "
              f"{fmt(d['raw_cs'])} {fmt(d['fair_cs']):>7s} {fdelta(d['fair_cs'], d['raw_cs'])}")

    if bootstrap_ref not in per_sys and "v31_native" in per_sys:
        bootstrap_ref = "v31_native"
    if bootstrap_ref in per_sys:
        print(f"\n=== Paired Bootstrap 95% CI on Fair v2 ({bootstrap_ref} − rival, n=5000) ===")
        ref_d = per_sys[bootstrap_ref]
        for rival in ("qwen3_17b", "qwen3_06b", "voxcpm15", "cosyvoice2", "kokoro82m", "v31_native", "v25_native"):
            if rival not in per_sys or rival == bootstrap_ref:
                continue
            riv = per_sys[rival]
            ids = sorted(ref_d["zh_by_id"])
            m, lo, hi = paired_bootstrap_ci(
                [ref_d["zh_by_id"][i] for i in ids],
                [riv["zh_by_id"][i] for i in ids],
            )
            sig = "SIGNIF" if hi < 0 or lo > 0 else "ns"
            print(f"  ZH Fair ({bootstrap_ref} - {rival:10s}): {100*m:+6.2f} pp  95% CI [{100*lo:+6.2f}, {100*hi:+6.2f}] ({sig})")
    return per_sys


def selftest() -> int:
    # 1. Symmetric valid Mandarin synonyms MUST score 0.0
    zero_zh = [
        ("这趟车十四点五分从南站发车，十八点四十分到达终点站。",
         "这趟车十四点零五分从南站发车十八点四十到达终点站"),
        ("会场一共能坐一千二百人，今天到场的大概有八百六十位。",
         "会场一共能坐一千两百人今天到场的大概有八百六十位"),
        ("这台机器的尺寸是二点四乘以一点二乘以零点九米。",
         "这台机器的尺寸是二点四乘一点二乘零点九米"),
        ("路况好的话约三十分钟。", "路况好的话约等于三十分钟"),
        ("气温从负五摄氏度回升到十二摄氏度。", "气温从零下五度回升到十二度"),
        ("出厂编号为二零二六年八月十四日。", "出厂编号为2026年8月14号"),
        ("这份report我下午三点前发给你", "这份report我下午3点前发给你"),
        ("训练用的dataset有二百六十个小时", "训练用的DataSet有260个小时"),
        ("其中 1/4 来自外省。", "其中四分之一来自外省"),
    ]
    for a, b in zero_zh:
        rate, ed, _ = score_utterance(a, b, "zh")
        assert ed == 0, f"expected 0 edits for valid synonym:\n  A={a} -> {canon_zh(a)}\n  B={b} -> {canon_zh(b)}"

    # 2. Symmetric English numeral/time equivalences MUST score 0.0
    zero_en = [
        ("The meeting was moved from nine thirty to quarter past ten.",
         "The meeting was moved from 9.30 to quarter past 10."),
        ("It took three attempts before the bread came out.",
         "It took 3 attempts before the bread came out."),
        ("A small first-aid kit.", "A small first aid kit."),
    ]
    for a, b in zero_en:
        rate, ed, _ = score_utterance(a, b, "en")
        assert ed == 0, f"expected 0 edits for EN synonym:\n  A={a} -> {canon_en_words(a)}\n  B={b} -> {canon_en_words(b)}"

    # 3. Genuine errors MUST STILL be strictly penalized (anti-inflation guard)
    must_fail = [
        ("zh", "气温从负五摄氏度回升到十二摄氏度。", "气温从五摄氏度回升到十二摄氏度"),  # dropped minus!
        ("zh", "项目总投资二百四十五万元。", "项目总投资两千四百五十元分分"),  # magnitude hallucination!
        ("zh", "气温从负五摄氏度回升。", "哼气温从负五摄氏度回升"),  # leading filler!
        ("zh", "会场一共能坐一千二百人。", "会场一共能做一千二百人"),  # homophone NOT collapsed!
        ("en", "We spent the afternoon sorting photos.", "We spend the afternoon sorting photos."),  # real tense/plosive miss!
    ]
    for lang, a, b in must_fail:
        rate, ed, _ = score_utterance(a, b, lang)
        assert ed > 0, f"anti-inflation guard failed: {lang} {a!r} vs {b!r} got 0 edits!"

    print("ok  fair_eval.py selftest PASS (symmetry + anti-inflation guards verified)")
    return 0


def main():
    ap = argparse.ArgumentParser(description="Fair Benchmark Protocol v2 (symmetric, unbiased TTS eval)")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--bench-dir", default="", help="Read-only audit of release/benchmarks")
    ap.add_argument("--json-out", default="", help="Optional JSON output path")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if args.bench_dir:
        res = eval_bench_dir(Path(args.bench_dir))
        if args.json_out:
            out = {k: {m: v for m, v in d.items() if not m.endswith("_by_id")} for k, d in res.items()}
            Path(args.json_out).write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
