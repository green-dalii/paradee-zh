"""Before/after table for two `eval_report.py` runs (report.json): did the change actually help?

Why: every decoder/text-side change so far has been judged against ONE number quoted in prose, and
that is how "dtw 1.07 (free-running)" and "dtw 0.53 (teacher-forced)" got confused (silent-pass-audit
§15). A stage must be accepted or rejected by a table that carries the metric's DIRECTION and the same
eval set on both sides -- so this prints `before / after / delta / verdict`, not a single number.

usage:
  python3 scripts/compare_reports.py --a out/eval/g2 --b out/eval/g2_sf
  python3 scripts/compare_reports.py --a out/eval/g1 --b out/eval/g2 --label-a "文本端(教师解码器)" --label-b "完整学生"
"""
import argparse, json, os, sys

# (group, key, label, better) -- better = "min" | "max"
M = [
    ("dtw", "dtw_l1", "DTW log-mel L1（自由跑）", "min"),
    ("dtw", "raw_l1", "raw log-mel L1", "min"),
    ("dtw", "dur_delta_ms", "时长差 ms", "min"),
]
for b in ("zh", "cs", "en"):
    M += [(f"cer_student:{b}", "cer_mean", f"学生 CER [{b}]", "min"),
          (f"utmos_student:{b}", "mos_mean", f"学生 UTMOS [{b}]", "max")]
M += [("cs_student:cs", "latin_recall_mean", "混读英文词召回", "max"),
      ("tone_zh", "tone_error_rate", "声调错误率", "min"),
      ("tone_zh", "slope_agree", "声调斜率一致率", "max"),
      ("tone_zh", "contour_r_mean", "F0 轮廓相关", "max"),
      ("tone_zh", "rms_st", "F0 轮廓 rms (st)", "min")]


def dig(d, path):
    """'cer_student:zh' -> d['cer_student']['zh']; 'dtw' -> d['dtw']."""
    if ":" in path:
        a, b = path.split(":", 1)
        return (d.get(a) or {}).get(b) or {}
    return d.get(path) or {}


def get(d, path, key):
    node = dig(d, path)
    v = node.get(key)
    return v if isinstance(v, (int, float)) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True, help="dir of the BEFORE eval (holds report.json)")
    ap.add_argument("--b", required=True, help="dir of the AFTER eval")
    ap.add_argument("--label-a", default="")
    ap.add_argument("--label-b", default="")
    ap.add_argument("--json", default="", help="also write the delta table here")
    A = ap.parse_args()
    pa = os.path.join(A.a, "report.json")
    pb = os.path.join(A.b, "report.json")
    for p in (pa, pb):
        if not os.path.exists(p):
            raise SystemExit(f"ABORT: {p} missing (run the eval first)")
    da, db = json.load(open(pa)), json.load(open(pb))
    la, lb = A.label_a or A.a, A.label_b or A.b
    print(f"# {la}  ->  {lb}")
    for k in ("gate", "all_ok"):
        if k in da or k in db:
            print(f"  {k}: {da.get(k)} -> {db.get(k)}")
    print(f"\n{'metric':32s}{'before':>10s}{'after':>10s}{'delta':>10s}  verdict")
    rows = []
    for path, key, label, better in M:
        a, b = get(da, path, key), get(db, path, key)
        if a is None or b is None:
            print(f"{label:32s}{'n/a' if a is None else a!s:>10s}{'n/a' if b is None else b!s:>10s}{'':>10s}  (missing)")
            continue
        d = b - a
        rel = d / abs(a) if a else float("nan")
        tol = 0.01 * abs(a) if a else 0.0            # inside 1% = "flat", never call that a win
        if abs(d) <= tol:
            v = "="
        elif (better == "min" and d < 0) or (better == "max" and d > 0):
            v = "BETTER"
        else:
            v = "WORSE"
        print(f"{label:32s}{a:10.4f}{b:10.4f}{d:+10.4f}  {v} ({rel:+.1%})")
        rows.append(dict(metric=label, before=a, after=b, delta=d, rel=rel, verdict=v, better=better))
    if A.json:
        os.makedirs(os.path.dirname(A.json) or ".", exist_ok=True)
        json.dump(dict(label_a=la, label_b=lb, rows=rows), open(A.json, "w"), indent=1, ensure_ascii=False)
        print("\nwrote", A.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
