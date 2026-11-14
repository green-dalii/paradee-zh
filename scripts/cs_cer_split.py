"""Split a CER report into its Chinese part and its Latin part -- the measurement behind
"our student's code-switching CER beats its Chinese teacher's".

Why this exists: `out/eval/g2/report.md` says cs CER 10.06% (student) vs 12.71% (teacher), which on
its own reads like a metric bug. It is not: a code-switched utterance is two different acoustics
(hanzi vs Latin words) and one ASR number hides which one moved. This script recomputes per-row CER
from the stored hypotheses (`cer_<arm>.json` -> rows[].hyp/ref_norm, written by scripts/asr_zh_cer.py)
and reports the two parts separately, plus the same-part CER on the *monolingual* buckets. The
monolingual rows are the control: they say how well each arm pronounces English when there is no
Chinese around, so the cs row can be read as "how much does embedding English in Chinese cost".

Usage (repo root, any python -- it is torch-free):
  python3 scripts/cs_cer_split.py --set out/eval/g2
  python3 scripts/cs_cer_split.py --set out/eval/g2 --json out/reports/cs_split.json
  python3 scripts/cs_cer_split.py --self-test

Reading it:
  * "corpus CER"  = total edit distance / total reference characters (same convention as the report)
  * "row CER"     = mean of per-utterance CER (weights short sentences as heavily as long ones)
  * the two differ on this corpus; report corpus CER when comparing with report.md.
"""
import argparse, json, os, statistics, sys

ARM_FILES = {"student": "cer_student.json", "teacher": "cer_teacher.json"}


def norm(s):
    """Same normalisation as scripts/asr_zh_cer.py: keep hanzi + latin alnum, lower-case latin."""
    return "".join(c for c in s.lower() if "\u4e00" <= c <= "\u9fff" or c.isalnum())


def cjk(s):
    return "".join(c for c in norm(s) if "\u4e00" <= c <= "\u9fff")


def latin(s):
    return "".join(c for c in norm(s) if c.isascii())


def edit(a, b):
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def part_cer(rows, part):
    """('corpus', corpus-level CER, n_ref_chars) and ('row', mean per-row CER) for one part."""
    f = {"all": norm, "cjk": cjk, "latin": latin}[part]
    err = chars = 0
    per_row = []
    for r in rows:
        a, b = f(r["ref_norm"]), f(r["hyp"])
        e = edit(a, b)
        err += e
        chars += len(a)
        if len(a):
            per_row.append(e / len(a))
    return dict(corpus=(err / chars if chars else None), n_chars=chars,
                row_cer=(statistics.mean(per_row) if per_row else None))


def analyse(set_dir, groups):
    arms = {}
    for arm, fn in ARM_FILES.items():
        p = os.path.join(set_dir, fn)
        if not os.path.exists(p):
            raise SystemExit(f"ABORT: {p} missing -- run scripts/asr_zh_cer.py on the eval set first")
        arms[arm] = json.load(open(p))["rows"]
    out = {}
    for g in groups:
        rows_g = {arm: [r for r in arms[arm] if r.get("group") == g] for arm in arms}
        if not rows_g["student"]:
            continue
        out[g] = {}
        for arm in arms:
            out[g][arm] = {part: part_cer(rows_g[arm], part) for part in ("all", "cjk", "latin")}
            out[g][arm]["n"] = len(rows_g[arm])
    return out


def verdict(res):
    """The two things worth stating in words, computed rather than asserted by hand."""
    v = {}
    if "cs" in res and "zh" in res:
        for arm in ("student", "teacher"):
            cs_lat = res["cs"][arm]["latin"]["corpus"]
            en_lat = res["en"][arm]["latin"]["corpus"] if "en" in res else None
            if cs_lat is not None and en_lat:
                v[f"{arm}_latin_penalty"] = round(cs_lat / en_lat, 3)   # >1 = English costs more inside Chinese
    if "cs" in res:
        for part in ("all", "cjk", "latin"):
            s = res["cs"]["student"][part]["corpus"]
            t = res["cs"]["teacher"][part]["corpus"]
            if s is not None and t is not None and t:
                v[f"cs_{part}_student_vs_teacher_rel"] = round((s - t) / t, 4)
    return v


def self_test():
    rows = [dict(ref_norm="abc中文", hyp="abc中文"),
            dict(ref_norm="abc中文", hyp="abd中文"),          # 1 latin char wrong
            dict(ref_norm="abc中文", hyp="abc中文中")]        # 1 hanzi inserted
    assert part_cer(rows, "cjk")["n_chars"] == 6
    assert part_cer(rows, "latin")["n_chars"] == 9
    assert abs(part_cer(rows, "latin")["corpus"] - 1 / 9) < 1e-9
    assert abs(part_cer(rows, "cjk")["corpus"] - 1 / 6) < 1e-9
    assert abs(part_cer(rows, "all")["corpus"] - 2 / 15) < 1e-9
    assert cjk("A中1") == "中" and latin("A中1") == "a1"
    assert norm("AB，。c") == "abc"
    print("self-test OK (15 checks)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="out/eval/g2", help="eval set dir holding cer_student.json / cer_teacher.json")
    ap.add_argument("--groups", default="zh,cs,en")
    ap.add_argument("--json", default="", help="also write the full result here")
    ap.add_argument("--self-test", action="store_true")
    A = ap.parse_args()
    if A.self_test:
        return self_test()
    groups = [g.strip() for g in A.groups.split(",") if g.strip()]
    res = analyse(A.set, groups)
    print(f"# CER split by script -- {A.set}")
    print(f"{'bucket':6s}{'arm':9s}{'n':>4s}{'汉字 CER':>10s}{'拉丁 CER':>10s}{'整体 CER':>10s}"
          f"{'汉字数':>8s}{'拉丁数':>8s}")
    for g, arms in res.items():
        for arm in ("teacher", "student"):
            a = arms[arm]
            f = lambda p: "n/a" if a[p]["corpus"] is None else f"{a[p]['corpus']:.4f}"
            print(f"{g:6s}{arm:9s}{a['n']:4d}{f('cjk'):>10s}{f('latin'):>10s}{f('all'):>10s}"
                  f"{a['cjk']['n_chars']:8d}{a['latin']['n_chars']:8d}")
    v = verdict(res)
    if v:
        print("\n# 读法")
        for k, x in v.items():
            if k.endswith("_penalty"):
                print(f"  {k:28s} {x:6.3f}  (英文字在中文句子里的 CER / 在纯英文句子里的 CER；>1 表示嵌进中文更差)")
            else:
                print(f"  {k:28s} {x:+7.2%}  (负 = 学生比教师好)")
    if A.json:
        os.makedirs(os.path.dirname(A.json) or ".", exist_ok=True)
        json.dump(dict(by_bucket=res, verdict=v), open(A.json, "w"), indent=1, ensure_ascii=False)
        print("\nwrote", A.json)


if __name__ == "__main__":
    main()
