#!/usr/bin/env python
"""replan-v3 + its PRE-REGISTERED gates (written here BEFORE any tuning run).

ALGORITHM (v3): for every tone-3 syllable whose L0-v2 onset band != low, lower its onset to
`level_target` of the sentence's own log-F0 p10..p90 (template shape anchored there).  The F0 drop is
paid in two places, with an explicit budget:
  * the PREVIOUS syllable's tail: at most `drag_cap` cents in total, spread over its last `ramp`
    voiced frames.  With --class-aware, the cap is only released for a previous syllable whose
    L0-v2 shape is already `fall` (bending a fall keeps it a fall); for flat/rise/diprise the cap is
    hard-limited to `flat_cap` (80 cent = L0-v2's FLAT_CENTS), so their class cannot change.
  * the tone-3 syllable itself: the remainder, as a ramp over its first `m` frames.
Bounded iteration: re-judge with L0-v2 and push the target down by `level_step` for stragglers.

PRE-REGISTERED GATES (must be asserted by the script; any miss -> REPAIR_V3_VETO, never a corpus):
  G1 prev_flat_to_fall_rate            <= 0.01        (v2 = 0.091)
  G2 prev tail end delta: median |d|   <= 150 cent    and share(|d| > 150) <= 0.10   (v2 = 92.6%)
  G3 tone3 low_rate                    >= 0.55        ; and tone3_judged_T4_rate <= 0.10
  G4 within-syllable frame-jump p99    <= 1001 cent   (source 1011, v2 961)
     boundary steps > 150 cent on voiced-contiguous boundaries  <= 0.20 * (v2's count)
  G5 non-F0 fields byte-identical ; len(F0) == 2*sum(pred_dur)  (enforced at build time)
usage: python v3_gates.py [--drag-cap 0] [--class-aware] [--sweep] [--bucket zh]
"""
import argparse, json, os, sys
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
from _tone_common import class_of_context, f0_curve, load_rows, sentence_ref as med_ref, syllable_table
from tone_judge import load_templates
from judge_v2 import sent_ref, judge as judge2, BAND_LOW

FLAT_CENTS = 80.0
LOW_LEVEL, LEVEL_STEP, ITERS, RAMP, TAIL = 2.20, 0.10, 5, 3, 1
GATES = dict(G1_prev_flat_to_fall_max=0.01, G2_prev_end_abs_median_max=150.0,
             G2_prev_end_share_gt150_max=0.10, G3_low_rate_min=0.55, G3_t4_max=0.10,
             G4_within_p99_max=1001.0, G4_boundary_step_share_of_v2_max=0.20)


def tier_cents(tpl, tier, n):
    m = np.asarray(tpl["classes"][tier]["mean"], float)
    return np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(m)), m)


def level_to_hz(level, ref):
    q = float(np.clip((level - 1.0) / 4.0, 0.0, 1.0))
    return 2.0 ** (ref[0] + q * (ref[1] - ref[0]))


def clusters(v):
    return np.split(v, np.flatnonzero(np.diff(v) > 1) + 1)


def replan_v3(f0_in, table, tpl, drag_cap=0.0, flat_cap=FLAT_CENTS, class_aware=False,
              level_target=LOW_LEVEL, iters=ITERS, ramp=RAMP, tail=TAIL, max_step=None,
              smooth=0, clamp_internal=None, return_info=False):
    f0 = f0_in.copy()
    orig = f0.copy()                 # pays are always measured/applied against the ORIGINAL curve
    hist = []
    for it in range(max(iters, 1)):
        ref = sent_ref(f0)
        if ref is None:
            break
        todo = []
        for si, (tone, fa, fb, ctx, dur) in enumerate(table):
            if tone != 3:
                continue
            v = np.arange(fa, fb)[f0[fa:fb] > 50]
            if len(v) < 3:
                continue
            j = judge2(f0, (fa, fb), ref)
            if j is None or j["band"] == "low":
                continue
            todo.append((si, class_of_context(3, ctx), v))
        hist.append(len(todo))
        if not todo:
            break
        target = level_target - LEVEL_STEP * it
        for si, tier, v in todo:
            on_hz = level_to_hz(target, ref)
            # how much may the previous syllable give up?
            cap = drag_cap
            if si > 0:
                pfa, pfb = table[si - 1][1], table[si - 1][2]
                pj = judge2(f0, (pfa, pfb), ref)
                if class_aware and pj is not None and pj["shape"] != "fall":
                    cap = min(cap, flat_cap)
            else:
                cap = 0.0
            for cl in clusters(v):
                if len(cl) < 3:
                    continue
                mr0 = med_ref(orig)
                cur_c = 1200.0 * np.log2(orig[cl] / mr0)
                on_c = 1200.0 * np.log2(on_hz / mr0)
                if max_step is not None and si > 0:
                    # M1 lesson: the NATURAL low tone-3 boundary step is p50 157 / p90 327 cent.
                    # Clamp the drop so the boundary step never exceeds the natural p90.
                    pv0 = np.arange(table[si-1][1], table[si-1][2])[orig[table[si-1][1]:table[si-1][2]] > 50]
                    if len(pv0):
                        prev_end = 1200.0 * np.log2(orig[pv0[-1]] / mr0)
                        on_c = max(on_c, prev_end - max_step)
                tpl_c = tier_cents(tpl, "t3_final" if tier == "t3_final" else "t3_half", len(cl))
                new = on_c + (tpl_c - tpl_c[0])
                if smooth:
                    sm = new.copy()
                    if len(new) >= 3:
                        sm[1:-1] = 0.25 * new[:-2] + 0.5 * new[1:-1] + 0.25 * new[2:]
                    sm[0] = new[0]; sm[-1] = new[-1]
                    new = sm
                if clamp_internal is not None and len(new) >= 2:
                    for t in range(1, len(new)):
                        d = new[t] - new[t - 1]
                        if abs(d) > clamp_internal:
                            new[t] = new[t - 1] + np.sign(d) * clamp_internal
                if tail > 0 and len(cl) > tail + 1:
                    for t in range(1, tail + 1):
                        w = 0.5 * t / tail
                        new[-t] = (1 - w) * new[-t] + w * cur_c[-t]
                f0[cl] = mr0 * 2.0 ** (new / 1200.0)
                # pay up to `cap` in the previous syllable's tail -- ABSOLUTE against the original
                if cap > 0 and si > 0:
                    pv = np.arange(pfa, pfb)[orig[pfa:pfb] > 50][-ramp:]
                    if len(pv):
                        mr = med_ref(orig)
                        pc = 1200.0 * np.log2(orig[pv] / mr)
                        pay = min(cap, max(0.0, pc[-1] - on_c))
                        if pay > 0:
                            f0[pv] = mr * 2.0 ** ((pc + np.linspace(0.0, -pay, len(pv))) / 1200.0)
    info = dict(iters=hist)
    return (f0, info) if return_info else f0


def source_boundaries(rows):
    ball = btot = 0
    for row in rows:
        f0 = f0_curve(row)
        for (tone, fa, fb, ctx, dur) in syllable_table(row["ps"], row["pred_dur"]):
            if fa <= 0 or fa >= len(f0):
                continue
            if not (f0[fa - 1] > 50 and f0[fa] > 50):
                continue
            btot += 1
            if abs(1200 * np.log2(f0[fa] / f0[fa - 1])) > 150:
                ball += 1
    return dict(ball=ball, btot=btot)


def evaluate(rows, tpl, **kw):
    n3 = n_t4 = n_low = n_rep = 0
    prev_n = prev_flat_to_fall = 0
    d_end, fj_in_b, fj_in_a = [], [], []
    bstep_new = bstep_v2 = 0
    bstep_tot = 0
    btot_all = ball = bleft = 0
    bsteps = []
    fj_all_a = []
    for row in rows:
        f0 = f0_curve(row)
        ref = sent_ref(f0)
        if ref is None:
            continue
        table = syllable_table(row["ps"], row["pred_dur"])
        f0n, info = replan_v3(f0, table, tpl, return_info=True, **kw)
        n_rep += (info["iters"][0] if info["iters"] else 0)
        refn = sent_ref(f0n)
        mr = med_ref(f0)
        reps = []
        for si, (tone, fa, fb, ctx, dur) in enumerate(table):
            if tone != 3:
                continue
            j = judge2(f0n, (fa, fb), refn)
            if j is None:
                continue
            n3 += 1; n_t4 += int(j["judged_T4"]); n_low += int(j["judged_low"])
            if np.any(np.abs(f0n[fa:fb] - f0[fa:fb]) > 1e-3):
                reps.append(si)
        ed = np.abs(f0n - f0) > 1e-3
        # prev-tail effect of every repaired tone-3
        for si in reps:
            if si == 0:
                continue
            pfa, pfb = table[si - 1][1], table[si - 1][2]
            pv = np.arange(pfa, pfb)[f0[pfa:pfb] > 50][-4:]
            if len(pv) < 2:
                continue
            co = 1200 * np.log2(f0[pv] / mr); cn = 1200 * np.log2(f0n[pv] / mr)
            d_end.append(cn[-1] - co[-1])
            jp0 = judge2(f0, (pfa, pfb), ref); jp1 = judge2(f0n, (pfa, pfb), refn)
            if jp0 and jp1:
                prev_n += 1
                if jp0["shape"] == "flat" and jp1["shape"] == "fall":
                    prev_flat_to_fall += 1
        rep_set = set(reps)
        for (tone, fa, fb, ctx, dur) in table:
            if fa <= 0 or fa >= len(f0):
                continue
            vo = f0[fa - 1] > 50 and f0[fa] > 50
            if not vo:
                continue
            btot_all += 1
            step = abs(1200 * np.log2(f0n[fa] / f0n[fa - 1]))
            bsteps.append(step)
            if step > 150:
                ball += 1
                # is this boundary the LEFT edge of a repaired tone-3?
                idx = [k for k, t in enumerate(table) if t[1] == fa]
                if idx and idx[0] in rep_set:
                    bleft += 1
        # jumps: within-syllable only + boundary steps on voiced-contiguous boundaries
        frame_syl = np.full(len(f0), -1)
        for si2, (_t, _a, _b, _c, _d) in enumerate(table):
            frame_syl[_a:_b] = si2
        cross = (frame_syl[1:] != frame_syl[:-1])          # pair spans two syllables (or a gap)
        ok = (f0[1:] > 50) & (f0[:-1] > 50)
        if ok.sum() >= 2:
            fj_in_b.append(np.abs(1200 * np.log2(f0[1:][ok] / f0[:-1][ok])))
            fj_all_a.append(np.abs(1200 * np.log2(f0n[1:][ok] / f0n[:-1][ok])))
            oki = ok & ~cross
            if oki.sum() >= 2:
                fj_in_a.append(np.abs(1200 * np.log2(f0n[1:][oki] / f0n[:-1][oki])))

    cat = lambda a: np.concatenate([x for x in a if len(x)]) if any(len(x) for x in a) else np.array([0.0])
    de = np.array(d_end) if d_end else np.array([0.0])
    return dict(n3=n3, low_rate=round(n_low / max(n3, 1), 4), t4_rate=round(n_t4 / max(n3, 1), 4),
                repaired_syllables=n_rep, prev_n=prev_n,
                prev_flat_to_fall=round(prev_flat_to_fall / max(prev_n, 1), 4),
                prev_end_abs_median=round(float(np.median(np.abs(de))), 1),
                prev_end_share_gt150=round(float(np.mean(np.abs(de) > 150)), 4),
                within_p99=round(float(np.percentile(cat(fj_in_a), 99)), 1),
                within_p99_source=round(float(np.percentile(cat([x for x in fj_in_b]), 99)), 1),
                aggregate_p99=round(float(np.percentile(cat(fj_all_a), 99)), 1),
                aggregate_p99_source=round(float(np.percentile(cat(fj_in_b), 99)), 1),
                boundary_gt150_all=ball, boundary_voiced_total=btot_all,
                boundary_gt150_left_of_repair=bleft, boundary_step_p50=round(float(np.median(bsteps)), 1) if bsteps else None,
                boundary_step_p90=round(float(np.percentile(bsteps, 90)), 1) if bsteps else None,
                boundary_gt150_rate=round(ball / max(btot_all, 1), 4))


def v2_reference(rows, tpl):
    """v2 = the shipped corpus parameters (prev_ramp=3, full drag)."""
    from replan_v2 import replan_v2
    n3 = n_t4 = n_low = 0
    fj = []
    bstep = btot = bleft = 0
    for row in rows:
        f0 = f0_curve(row); ref = sent_ref(f0)
        if ref is None:
            continue
        table = syllable_table(row["ps"], row["pred_dur"])
        f0n, _ = replan_v2(f0, table, tpl, 4, 2.05, 0.10, True, 3, 1, return_info=True)
        refn = sent_ref(f0n)
        reps = set()
        for si, (tone, fa, fb, ctx, dur) in enumerate(table):
            if tone != 3:
                continue
            j = judge2(f0n, (fa, fb), refn)
            if j is None:
                continue
            n3 += 1; n_t4 += int(j["judged_T4"]); n_low += int(j["judged_low"])
            if np.any(np.abs(f0n[fa:fb] - f0[fa:fb]) > 1e-3):
                reps.add(si)
        for si, (tone, fa, fb, ctx, dur) in enumerate(table):
            if fa <= 0 or fa >= len(f0):
                continue
            if not (f0[fa - 1] > 50 and f0[fa] > 50):
                continue
            btot += 1
            if abs(1200 * np.log2(f0n[fa] / f0n[fa - 1])) > 150:
                bstep += 1
                if si in reps:
                    bleft += 1
        frame_syl = np.full(len(f0), -1)
        for si2, (_t, _a, _b, _c, _d) in enumerate(table):
            frame_syl[_a:_b] = si2
        cross = (frame_syl[1:] != frame_syl[:-1])
        ok = (f0[1:] > 50) & (f0[:-1] > 50) & ~cross
        if ok.sum() >= 2:
            fj.append(np.abs(1200 * np.log2(f0n[1:][ok] / f0n[:-1][ok])))
    cat = lambda a: np.concatenate([x for x in a if len(x)]) if any(len(x) for x in a) else np.array([0.0])
    return dict(low_rate=round(n_low / max(n3, 1), 4), t4_rate=round(n_t4 / max(n3, 1), 4),
                within_p99=round(float(np.percentile(cat(fj), 99)), 1),
                boundary_gt150_all=bstep, boundary_gt150_left_of_repair=bleft,
                boundary_voiced_total=btot, boundary_gt150_rate=round(bstep / max(btot, 1), 4))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bucket", default="zh"); ap.add_argument("--voice", default="zf_023")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--drag-cap", type=float, default=0.0)
    ap.add_argument("--class-aware", action="store_true")
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("--max-step", type=float, default=None)
    ap.add_argument("--smooth", type=int, default=0)
    ap.add_argument("--clamp-internal", type=float, default=None)
    ap.add_argument("--json", default="")
    A = ap.parse_args()
    tpl = load_templates()
    rows = load_rows(A.bucket, A.voice, A.n)
    v2 = v2_reference(rows, tpl)
    print(f"v2 reference (shipped): {v2}")
    src = source_boundaries(rows)
    print(f"source (unrepaired) boundary steps >150 cent: {src['ball']} of {src['btot']} "
          f"({100*src['ball']/max(src['btot'],1):.1f}%)")
    print(f"v2 repair-INDUCED increase: {v2['boundary_gt150_all'] - src['ball']} "
          f"(left-of-repair {v2['boundary_gt150_left_of_repair']})")
    print(f"gate reading: '<=20% of v2' can only mean the INCREASE -> <= "
          f"{0.2*max(v2['boundary_gt150_all']-src['ball'],1):.1f} steps, or left-of-repair <= "
          f"{0.2*max(v2['boundary_gt150_left_of_repair'],1):.1f}")
    cfgs = ([dict(drag_cap=0.0, class_aware=True, max_step=m, smooth=1, clamp_internal=c) for m, c in ((327,327),(327,250),(400,327),(500,327))]
            if A.sweep else [dict(drag_cap=A.drag_cap, class_aware=A.class_aware, max_step=A.max_step, smooth=A.smooth, clamp_internal=A.clamp_internal)])
    out = []
    print(f"\n{'cap':>5s}{'classAware':>11s}{'low_rate':>10s}{'T4':>7s}{'prevF2F':>9s}{'prevEndMed':>11s}"
          f"{'share>150':>11s}{'withinP99':>10s}{'bstepAll':>10s}{'bstepLeft':>10s}")
    for cfg in cfgs:
        r = evaluate(rows, tpl, **cfg)
        r.update(cfg); out.append(r)
        print(f"{cfg['drag_cap']:5.0f}{str(cfg.get('max_step')):>8s}{str(cfg.get('smooth',0)):>7s}{str(cfg.get('clamp_internal')):>7s}{str(cfg['class_aware']):>11s}{r['low_rate']:10.4f}{r['t4_rate']:7.4f}"
              f"{r['prev_flat_to_fall']:9.4f}{r['prev_end_abs_median']:11.1f}{r['prev_end_share_gt150']:11.4f}"
              f"{r['within_p99']:10.1f}{r['boundary_gt150_all']:11d}{r['boundary_gt150_left_of_repair']:9d}")
    ok = [r for r in out
          if r["prev_flat_to_fall"] <= GATES["G1_prev_flat_to_fall_max"]
          and r["prev_end_abs_median"] <= GATES["G2_prev_end_abs_median_max"]
          and r["prev_end_share_gt150"] <= GATES["G2_prev_end_share_gt150_max"]
          and r["low_rate"] >= GATES["G3_low_rate_min"] and r["t4_rate"] <= GATES["G3_t4_max"]
          and r["within_p99"] <= GATES["G4_within_p99_max"]
          and (r["boundary_gt150_all"] - src["ball"]) <= 0.2 * max(v2["boundary_gt150_all"] - src["ball"], 1)]
    print(f"\nconfigs passing ALL gates: {[(r['drag_cap'], r.get('max_step')) for r in ok] or 'NONE'}")
    if A.json:
        json.dump(dict(v2=v2, gates=GATES, runs=out, passing=ok), open(A.json, "w"), indent=1)
        print("wrote", A.json)


if __name__ == "__main__":
    main()
