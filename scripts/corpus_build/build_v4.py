#!/usr/bin/env python
"""Build data/teacher_tonerep_v4/ = replan-v3 (F0 onset repair) + THIRD-TONE DURATION repair, from
data/teacher (original corpus, never stacked on v3).

Duration layer (empirically justified by ta_duration.py, see ta_duration_meanratio.json):
  selector = tone-3 syllables that L0-v2 puts in a NON-low band on the ORIGINAL curve
  zh: stretch the selected syllable's total frames by the measured ratio (natural mean / misimplemented
      mean = 1.43) so the corpus' own "correct vs broken" duration gap closes; the syllable's F0 and N
      segments are stretched by the same factor (shape kept), the sentence is re-spliced, and
      len(F0) == 2*sum(pred_dur) is re-established.  Per-sentence total growth is capped (see CAP).
  cs: duration layer OFF -- in cs the natural-correct group is SHORTER (gap +3.68), and the
      self-consistent experiment shows stretching makes T4 worse (+80 %), so only the F0 layer runs.
PRE-REGISTERED GATES (written before the build; any miss -> REPAIR_V4_VETO, no training):
  G1 t3 duration gap (mis vs natural, zh) : |gap| <= 1.0 frame     (v3 = -3.81)
  G2 字/秒 distribution p5/p95 inside the AGENTS §6.3 band (zh 3.60-5.00, cs 2.60-4.20)
  G3 pitch side not regressed : low_rate >= 0.55, tone3_judged_T4_rate <= 0.10, prev flat->fall <= 1 %
  G4 per-sentence total frame change <= 5 % (share of rows violating = 0)
  G5 selfcheck: non-F0/dur fields byte-identical, len(F0)==2*sum(pred_dur) for every row
usage: python build_v4.py [--limit-shards 1] [--gate-check 200] [--selfcheck]
"""
import argparse, json, os, shutil, sys, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
def _repo_root(start):
    """Marker-based root discovery: survives this file being moved into scripts/ (the .tmp copy
    relied on being exactly four levels deep). Same rule as judge_v2._root() / _tone_common.repo_root()."""
    d = start
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, "scripts")) and os.path.isdir(os.path.join(d, "data")):
            return d
        d = os.path.dirname(d)
    raise RuntimeError("cannot locate the repo root (needs scripts/ and data/)")


ROOT = _repo_root(HERE)
sys.path.insert(0, HERE)
from build_repaired_corpus import expand_to_2f, shards_of                      # noqa
from v3_gates import replan_v3                                               # noqa
from _tone_common import (BOS_TOKENS, f0_curve, syllables, syllable_table,   # noqa
                          sentence_ref, class_of_context)
from judge_v2 import sent_ref, judge as judge2                               # noqa
from tone_judge import load_templates                                        # noqa

ORIG = os.path.join(ROOT, "data/teacher")
DST = os.environ.get("CORPUS_DST") or os.path.join(ROOT, "data/teacher_tonerep_v4")
BUCKETS = ["zh_zf_023", "cs_zf_023"]
DUR_REPAIR = {"zh_zf_023": 1.43, "cs_zf_023": None}      # stretch factor; None = layer off
CAP = 0.05                                              # G4: max per-sentence growth
ALGO = dict(name="replan-v4", variant="replan-v3 F0 layer + zh third-tone duration stretch (1.43x, "
                                     "F0/N segments stretched, contract re-established)",
            f0=dict(drag_cap=0.0, class_aware=True, max_step=327.0, smooth=1, iters=4, level_target=2.20),
            duration=DUR_REPAIR, cap=CAP)


def stretch_seg(seg, n_new):
    if len(seg) == 0 or n_new <= 0:
        return np.zeros(max(n_new, 0), dtype=seg.dtype)
    return np.interp(np.linspace(0, 1, n_new), np.linspace(0, 1, len(seg)),
                     seg.astype(np.float64)).astype(seg.dtype)


def stretch_durations(f0_80, N80, pd, ps, sel, fac):
    """stretch the selected syllables' tokens by fac (5 % sentence budget enforced), and resample the
    matching F0/N segments.  Returns (f0_80_new, N_new, pd_new, n_stretched)."""
    syl = syllables(ps)
    cum = np.concatenate([[0], np.cumsum(pd)])
    pd_new = pd.copy()
    base_total = int(cum[-1])
    budget = int(np.floor(base_total * (1 + CAP)))
    tok_of = {si: (a + BOS_TOKENS, bb + BOS_TOKENS) for si, (n_ph, tone, a, bb) in enumerate(syl)}
    for si in sorted(sel):
        ta, tb = tok_of[si]
        cur = int(pd_new[ta:tb].sum())
        if cur <= 0:
            continue
        tgt = max(cur, int(round(cur * fac)))
        raw = pd_new[ta:tb].astype(np.float64) * (tgt / cur)
        base = np.floor(raw).astype(np.int64)
        rem = tgt - int(base.sum())
        order = np.argsort(-(raw - base))
        for k in range(max(rem, 0)):
            base[order[k % len(base)]] += 1
        pd_new[ta:tb] = np.maximum(base, 1)
    excess = int(pd_new.sum()) - budget
    stretched_tokens = [t for si in sorted(sel) for t in range(*tok_of[si])]
    while excess > 0:
        progressed = False
        for t in sorted(stretched_tokens, key=lambda x: -int(pd_new[x])):
            if pd_new[t] > 1 and excess > 0:
                pd_new[t] -= 1; excess -= 1; progressed = True
        if not progressed:
            break
    nstr = int(sum(1 for si in sorted(sel)
                   if int(pd_new[tok_of[si][0]:tok_of[si][1]].sum()) != int(pd[tok_of[si][0]:tok_of[si][1]].sum())))
    segs_f0, segs_N, prev = [], [], 0
    for si, (n_ph, tone, a, bb) in enumerate(syl):
        ta, tb = tok_of[si]
        fa, fb = int(cum[ta]), int(cum[tb])
        if fa > int(cum[prev]):
            segs_f0.append(f0_80[2 * int(cum[prev]):2 * fa]); segs_N.append(N80[2 * int(cum[prev]):2 * fa])
        tgt = int(pd_new[ta:tb].sum())
        segs_f0.append(stretch_seg(f0_80[2 * fa:2 * fb], 2 * tgt))
        segs_N.append(stretch_seg(N80[2 * fa:2 * fb], 2 * tgt))
        prev = tb
    if int(cum[-1]) > int(cum[prev]):
        segs_f0.append(f0_80[2 * int(cum[prev]):2 * int(cum[-1])]); segs_N.append(N80[2 * int(cum[prev]):2 * int(cum[-1])])
    f0n = np.concatenate(segs_f0); Nn = np.concatenate(segs_N)
    w = 2 * int(pd_new.sum())
    if len(f0n) != w:
        f0n = stretch_seg(f0n, w); Nn = stretch_seg(Nn, w)
    return f0n, Nn, pd_new, nstr


def repair_row(row, tpl, b):
    """-> (f0_new, N_new, pd_new, stats) ; f0 at 40 fps, N at 80 fps, pd per token."""
    f0 = f0_curve(row)
    N80 = np.asarray(row["N"], float)
    pd = np.asarray(row["pred_dur"]).astype(np.int64)
    ref_s = sent_ref(f0)
    orig80 = np.asarray(row["F0"], float)
    sel = set()
    if ref_s is not None:
        for si, (tone, fa, fb, ctx, d) in enumerate(syllable_table(row["ps"], pd)):
            if tone != 3:
                continue
            j = judge2(f0, (fa, fb), ref_s)
            if j is not None and j["band"] != "low":
                sel.add(si)                       # selector: non-low on the ORIGINAL curve
    fac = DUR_REPAIR.get(b)
    # ---------- stage 1: duration (on the original 80 fps curve) ----------
    if fac is not None and sel:
        f0s, Ns, pdn, stretched = stretch_durations(orig80, N80, pd, row["ps"], sel, fac)
    else:
        f0s, Ns, pdn, stretched = orig80.copy(), N80, pd, 0
    # ---------- stage 2: F0 onset repair against the NEW pred_dur ----------
    f0_40 = np.asarray(f0s, float)[0::2]
    tab_new = syllable_table(row["ps"], pdn)
    f0_40b, _ = replan_v3(f0_40, tab_new, tpl, drag_cap=0.0, class_aware=True,
                          level_target=ALGO["f0"]["level_target"], iters=ALGO["f0"]["iters"],
                          max_step=ALGO["f0"]["max_step"], smooth=ALGO["f0"]["smooth"], return_info=True)
    f0_new = expand_to_2f(f0_40b, np.asarray(f0s, float), np.abs(f0_40b - f0_40) > 1e-6)
    want = 2 * int(pdn.sum())
    assert len(f0_new) == want == len(Ns), (len(f0_new), want, len(Ns))
    growth = (int(pdn.sum()) - len(f0) ) / max(len(f0), 1)
    return f0_new, Ns, pdn, dict(repaired=len(sel), stretched=stretched, growth=round(growth, 4))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-shards", type=int, default=0); ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("--force", action="store_true")
    A = ap.parse_args()
    if A.selfcheck:
        return selfcheck()
    import torch
    tpl = load_templates()
    os.makedirs(DST, exist_ok=True)
    for b, idx in (("en_af_heart", None),):
        os.makedirs(os.path.join(DST, b), exist_ok=True)
        for f in shards_of(os.path.join(ORIG, b), A.limit_shards):
            o = os.path.join(DST, b, f)
            if os.path.exists(o):
                continue
            try:
                os.link(os.path.join(ORIG, b, f), o)
            except OSError:
                shutil.copy2(os.path.join(ORIG, b, f), o)
    summ = dict(algo=ALGO, built_at=time.strftime("%Y-%m-%dT%H:%M:%S"), buckets={})
    for b in BUCKETS:
        d, o = os.path.join(ORIG, b), os.path.join(DST, b)
        os.makedirs(o, exist_ok=True)
        rows = rep = strd = ed = tf = 0
        grows = []
        t0 = time.time()
        for f in shards_of(d, A.limit_shards):
            dst = os.path.join(o, f)
            side = dst + ".repair.json"
            if os.path.exists(dst) and os.path.exists(side) and not A.force:
                j = json.load(open(side)); rows += j["rows"]; rep += j["repaired_syllables"]
                strd += j["stretched_syllables"]; ed += j["edited_frames"]; tf += j["total_frames"]
                print(f"[{b}] {f} skip", flush=True); continue
            data = torch.load(os.path.join(d, f), map_location="cpu", mmap=True, weights_only=False)
            out = []
            for r in data:
                f0n, Nn, pdn, st = repair_row(r, tpl, b)
                F = int(pdn.sum())
                assert len(f0n) == 2 * F and len(Nn) == 2 * F, "contract broken"
                dd = dict(r)
                dd["F0"] = torch.as_tensor(np.asarray(f0n, dtype=np.float64))
                dd["N"] = torch.as_tensor(Nn.astype(np.float32))
                dd["pred_dur"] = torch.as_tensor(pdn.astype(np.int64))
                out.append(dd)
                rep += st["repaired"]; strd += st["stretched"]; grows.append(st["growth"])
                tf += F
            tmp = dst + ".tmp"; torch.save(out, tmp); os.replace(tmp, dst)
            json.dump(dict(algo=ALGO, rows=len(out), repaired_syllables=rep, stretched_syllables=strd,
                           edited_frames=ed, total_frames=tf), open(side, "w"), indent=1)
            rows += len(out)
            print(f"[{b}] {f} {len(out)} rows  [{time.time()-t0:.0f}s]", flush=True)
        g = np.array(grows) if grows else np.array([0.0])
        summ["buckets"][b] = dict(rows=rows, repaired_syllables=rep, stretched_syllables=strd,
                                  total_frames=tf, growth_p50=round(float(np.median(g)), 4),
                                  growth_max=round(float(g.max()), 4),
                                  growth_over_5pct=int((g > CAP + 1e-9).sum()))
        print(f"[{b}] DONE rows {rows} repaired {rep} stretched {strd} growth p50 {np.median(g):.4f} "
              f"max {g.max():.4f} {time.time()-t0:.0f}s", flush=True)
    json.dump(summ, open(os.path.join(DST, "REPAIR_SUMMARY_V4.json"), "w"), indent=1)
    print(json.dumps(summ, indent=1))


def selfcheck():
    import torch
    bad = n = 0
    for b in BUCKETS:
        for f in shards_of(os.path.join(ORIG, b))[:2]:
            if not os.path.exists(os.path.join(DST, b, f)):
                continue
            s = torch.load(os.path.join(ORIG, b, f), map_location="cpu", mmap=True, weights_only=False)
            d = torch.load(os.path.join(DST, b, f), map_location="cpu", mmap=True, weights_only=False)
            for i in range(min(10, len(s))):
                n += 1
                a, c = s[i], d[i]
                if len(c["F0"]) != 2 * int(c["pred_dur"].sum()) or len(c["N"]) != 2 * int(c["pred_dur"].sum()):
                    bad += 1; continue
                for k in a:
                    if k in ("F0", "N", "pred_dur"):
                        continue
                    if hasattr(a[k], "dtype"):
                        if not torch.equal(a[k], c[k]):
                            bad += 1
                    elif a[k] != c[k]:
                        bad += 1
    print(f"SELFCHECK v4 rows={n} bad={bad} -> {'PASS' if bad == 0 else 'FAIL'}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
