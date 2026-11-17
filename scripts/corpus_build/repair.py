#!/usr/bin/env python
"""L2' feasibility: corpus-side tone-3 repair on the teacher F0 curves (CPU only, no audio I/O).

Instrument = the L0 judge (`.tmp/bench/tone-diag/v11/L0/`), imported unchanged.
  * syllable -> frame span via cumsum(pred_dur)                          [_tone_common.syllable_table]
  * curve = syllable F0 in cents re the sentence's voiced median, 12 pts [_tone_common.syllable_curve]
  * realized tone = nearest whitened template among 6 classes             [tone_judge.Judge]

Repair flavours
  mode=narrow : only syllables the L2 metric counts (realized == T4_fall)
  mode=wide   : every tone-3 syllable NOT realized low/dip (T1/T2/T4/T5) -- includes 感, which L0
                judges T1_high_flat and which the narrow metric never sees
  variant=ramp   : canonical tier curve (t3_half/t3_before3/t3_final) + a LINEAR BOUNDARY RAMP in cents
                   so the first/last voiced frame continues its neighbours (smooth, but the ramp
                   tilts the shape and can keep it looking like a fall)
  variant=blend  : canonical tier curve in the middle, cross-faded back to the ORIGINAL curve over the
                   first/last 15 % of the syllable (edges stay continuous, the dip stays canonical)

Ceiling = re-judge the repaired F0 with the same judge: equal to "a model that learned the target
F0 curve perfectly, rendering it with the current decoder".

usage: python repair.py --bucket zh --voice zf_023 --n 200 [--json out.json] [--write-copy 20]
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
L0 = HERE
sys.path.insert(0, L0)
from _tone_common import (N_POINTS, class_of_context, f0_curve, load_rows, sentence_ref,  # noqa: E402
                          syllable_curve, syllable_table)
from tone_judge import Judge, load_templates  # noqa: E402

CTX = ("next_non3", "next_3", "final")
LOW = {"T3_low", "T3_dip"}
EDGE = 0.15


def tier_cents(tpl, tier, n):
    m = np.asarray(tpl["classes"][tier]["mean"], float)
    return np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(m)), m)


def prev_voiced(f0, i, back=40):
    for j in range(i - 1, max(i - back, -1), -1):
        if f0[j] > 50:
            return j
    return None


def next_voiced(f0, i, fwd=40):
    for j in range(i, min(i + fwd, len(f0))):
        if f0[j] > 50:
            return j
    return None


def judge_series(f0, table, J):
    ref = sentence_ref(f0)
    out = []
    for (tone, fa, fb, ctx, dur) in table:
        cur = syllable_curve(f0, (fa, fb), ref)
        out.append(None if cur is None else J.judge(cur, expected_tone=tone)["realized"])
    return out


def repair(f0_in, table, J, tpl, mode="wide", variant="blend", policy="ctx"):
    f0 = f0_in.copy()
    ref = sentence_ref(f0)
    if ref is None:
        return f0, [], 0
    todo, skip = [], 0
    for si, (tone, fa, fb, ctx, dur) in enumerate(table):
        if tone != 3:
            continue
        cur = syllable_curve(f0, (fa, fb), ref)
        if cur is None:
            continue
        r = J.judge(cur, expected_tone=3)["realized"]
        want = (r == "T4_fall") if mode == "narrow" else (r not in LOW)
        if want:
            if (f0[fa:fb] > 50).sum() < 3:
                skip += 1
            else:
                todo.append(si)
    edited = 0
    for si in todo:
        tone, fa, fb, ctx, dur = table[si]
        tier = "t3_final" if ctx == "final" else ("t3_half" if policy == "half" else class_of_context(3, ctx))
        frames = np.arange(fa, fb)
        v = frames[f0[frames] > 50]
        n = len(v)
        if n < 3:
            skip += 1
            continue
        orig = 1200.0 * np.log2(f0[v] / ref)
        tgt = tier_cents(tpl, tier, n)
        if variant == "ramp":
            jp = prev_voiced(f0, v[0]); jn = next_voiced(f0, v[-1] + 1)
            c0 = 1200.0 * np.log2(f0[jp] / ref) if jp is not None else None
            c1 = 1200.0 * np.log2(f0[jn] / ref) if jn is not None else None
            o0 = (c0 - tgt[0]) if c0 is not None else 0.0
            o1 = (c1 - tgt[-1]) if c1 is not None else 0.0
            newc = tgt + np.linspace(o0, o1, n)
        elif variant == "pure":
            newc = tgt
        else:                                     # blend
            t = np.linspace(0.0, 1.0, n)
            w = np.clip(np.minimum(t, 1.0 - t) / EDGE, 0.0, 1.0)
            w = 0.5 - 0.5 * np.cos(np.pi * w)     # raised-cosine cross-fade
            newc = w * tgt + (1.0 - w) * orig
        f0[v] = ref * 2.0 ** (newc / 1200.0)
        edited += n
    return f0, todo, skip


def frame_jumps(f0):
    ok = (f0[1:] > 50) & (f0[:-1] > 50)
    if ok.sum() < 2:
        return np.array([])
    return np.abs(1200.0 * np.log2(f0[1:][ok] / f0[:-1][ok]))


def boundary_jumps(f0, table):
    segs = []
    for (tone, fa, fb, ctx, dur) in table:
        idx = np.flatnonzero(f0[fa:fb] > 50)
        if len(idx) >= 2:
            segs.append((fa + idx[0], fa + idx[-1]))
    return np.array([abs(1200.0 * np.log2(f0[s1] / f0[e0])) for (s0, e0), (s1, e1) in zip(segs[:-1], segs[1:])])


def summarise(rows, J, tpl, mode, variant, policy="ctx"):
    n_syl = n_t3 = 0
    n_frames = 0
    ctx_n = {c: 0 for c in CTX}
    edit_ctx = {c: 0 for c in CTX}
    edited_frames = 0
    skipped = 0
    orig_dist, new_dist = {}, {}
    tdist = ([], [])
    fj = ([], [])
    bj = ([], [])
    acc = {"all": [0, 0], **{c: [0, 0] for c in CTX}}
    comp, comp_unrep = [], []
    orig_acc = {"all": [0, 0], **{c: [0, 0] for c in CTX}}
    for row in rows:
        f0 = f0_curve(row)
        ref = sentence_ref(f0)
        table = syllable_table(row["ps"], row["pred_dur"])
        n_syl += len(table); n_frames += len(f0)
        if ref is None:
            continue
        oreal = judge_series(f0, table, J)
        for (tone, fa, fb, ctx, dur), r in zip(table, oreal):
            if tone == 3:
                n_t3 += 1; ctx_n[ctx] += 1
                if r is not None:
                    orig_dist[r] = orig_dist.get(r, 0) + 1
                    orig_acc["all"][0] += 1; orig_acc[ctx][0] += 1
                    if r == "T4_fall":
                        orig_acc["all"][1] += 1; orig_acc[ctx][1] += 1
        f0n, todo, sk = repair(f0, table, J, tpl, mode, variant, policy)
        skipped += sk
        for si in todo:
            tone, fa, fb, ctx, dur = table[si]
            edit_ctx[ctx] += 1
            v = np.arange(fa, fb)[f0[fa:fb] > 50]
            edited_frames += len(v)
            co = syllable_curve(f0, (fa, fb), ref); cn = syllable_curve(f0n, (fa, fb), ref)
            tgt = tier_cents(tpl, class_of_context(3, ctx), N_POINTS)
            if co is not None and cn is not None:
                tdist[0].append(float(np.sqrt(np.mean((co - tgt) ** 2))))
                tdist[1].append(float(np.sqrt(np.mean((cn - tgt) ** 2))))
        fj[0].append(frame_jumps(f0)); fj[1].append(frame_jumps(f0n))
        bj[0].append(boundary_jumps(f0, table)); bj[1].append(boundary_jumps(f0n, table))
        after = judge_series(f0n, table, J)
        # diagnostic composition: repaired syllables, their voiced-frame count and before/after class
        for si in todo:
            tone, fa, fb, ctx, dur = table[si]
            nv = int((f0[fa:fb] > 50).sum())
            comp.append(dict(ctx=ctx, nv=nv, before=oreal[si], after=after[si]))
        for si, ((tone, fa, fb, ctx, dur), r) in enumerate(zip(table, after)):
            if tone == 3 and r is not None and si not in set(todo):
                comp_unrep.append(dict(ctx=ctx, before=oreal[si], after=r))
        for (tone, fa, fb, ctx, dur), r in zip(table, after):
            if tone == 3 and r is not None:
                acc["all"][0] += 1; acc[ctx][0] += 1
                if r == "T4_fall":
                    acc["all"][1] += 1; acc[ctx][1] += 1
                new_dist[r] = new_dist.get(r, 0) + 1
    cat = lambda a: np.concatenate([x for x in a if len(x)]) if any(len(x) for x in a) else np.array([0.0])
    q = lambda a, p: round(float(np.percentile(cat(a), p)), 1)
    r4 = lambda d: {k: (round(v[1] / v[0], 4) if v[0] else None) for k, v in d.items()}
    return dict(
        mode=mode, variant=variant, policy=policy,
        repaired_still_T4=int(sum(1 for c in comp if c["after"] == "T4_fall")),
        repaired_class_after=dict(sorted({c["after"] or "none": sum(1 for d in comp if (d["after"] or "none") == (c["after"] or "none")) for c in comp}.items(), key=lambda kv: -kv[1])),
        repaired_short_le4=int(sum(1 for c in comp if c["nv"] <= 4)), repaired_nv_median=float(np.median([c["nv"] for c in comp])) if comp else None,
        unrepaired_still_T4=int(sum(1 for c in comp_unrep if c["after"] == "T4_fall")),
        total_syllables=n_syl, tone3_syllables=n_t3, tone3_by_ctx=ctx_n, total_frames=n_frames,
        edited_syllables_by_ctx=edit_ctx, edited_syllables=sum(edit_ctx.values()),
        skipped_no_voiced=skipped, edited_frames=int(edited_frames),
        edited_frame_share=round(edited_frames / max(n_frames, 1), 4),
        smooth_frame_jump_cents=dict(before=dict(p50=q(fj[0], 50), p90=q(fj[0], 90), p99=q(fj[0], 99),
                                                 mean=round(float(cat(fj[0]).mean()), 1)),
                                     after=dict(p50=q(fj[1], 50), p90=q(fj[1], 90), p99=q(fj[1], 99),
                                                mean=round(float(cat(fj[1]).mean()), 1))),
        smooth_boundary_jump_cents=dict(before=dict(p50=q(bj[0], 50), p90=q(bj[0], 90),
                                                    mean=round(float(cat(bj[0]).mean()), 1)),
                                        after=dict(p50=q(bj[1], 50), p90=q(bj[1], 90),
                                                   mean=round(float(cat(bj[1]).mean()), 1))),
        template_dist_cents=dict(n=len(tdist[0]),
                                 before=round(float(np.mean(tdist[0])), 1) if tdist[0] else None,
                                 after=round(float(np.mean(tdist[1])), 1) if tdist[1] else None),
        tone3_T4_rate_before=r4(orig_acc), tone3_T4_rate_after_ceiling=r4(acc),
        realized_before=dict(sorted(orig_dist.items(), key=lambda kv: -kv[1])),
        realized_after=dict(sorted(new_dist.items(), key=lambda kv: -kv[1])),
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bucket", default="zh"); ap.add_argument("--voice", default="zf_023")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--json", default="")
    ap.add_argument("--write-copy", type=int, default=0)
    A = ap.parse_args()
    tpl = load_templates(); J = Judge(tpl)
    rows = load_rows(A.bucket, A.voice, A.n)
    out = dict(bucket=A.bucket, voice=A.voice, n_rows=len(rows),
               judge_thresholds=J.thresholds, tpl_corpus=tpl["meta"].get("corpus"), runs=[])
    for mode in ("narrow", "wide"):
        for variant, policy in (("blend", "ctx"), ("blend", "half"), ("pure", "half")):
            r = summarise(rows, J, tpl, mode, variant, policy)
            out["runs"].append(r)
            print(f"\n=== {A.bucket}/{A.voice} {mode}/{variant}/{policy}: "
                  f"edited {r['edited_syllables']}/{r['tone3_syllables']} tone-3 syl, "
                  f"{r['edited_frames']}/{r['total_frames']} frames ({100*r['edited_frame_share']:.2f} %)")
            print(f"  T4 rate before {r['tone3_T4_rate_before']}")
            print(f"  T4 rate AFTER(ceiling) {r['tone3_T4_rate_after_ceiling']}")
            print(f"  frame jumps {r['smooth_frame_jump_cents']['before']} -> {r['smooth_frame_jump_cents']['after']}")
            print(f"  bnd jumps   {r['smooth_boundary_jump_cents']['before']} -> {r['smooth_boundary_jump_cents']['after']}")
            print(f"  tmpl dist   {r['template_dist_cents']}")
            print(f"  realized_after {r['realized_after']}")
            print(f"  diag: repaired_still_T4 {r['repaired_still_T4']}, short(<=4 voiced) {r['repaired_short_le4']},"
                  f" nv_median {r['repaired_nv_median']}, unrepaired_still_T4 {r['unrepaired_still_T4']}")
    if A.json:
        json.dump(out, open(A.json, "w"), indent=1, ensure_ascii=False); print("wrote", A.json)
    if A.write_copy:
        import torch
        pack = []
        for row in rows[: A.write_copy]:
            f0n, todo, sk = repair(f0_curve(row), syllable_table(row["ps"], row["pred_dur"]), J, tpl, "wide", "blend", "half")
            pack.append(dict(ps=row["ps"], pred_dur=row["pred_dur"], F0_orig=f0_curve(row),
                             F0_repaired=f0n, n_edited=len(todo)))
        p = os.path.join(HERE, f"repaired_{A.bucket}_{A.voice}_{A.write_copy}.pt")
        torch.save(pack, p); print("wrote", p, len(pack), "rows")


if __name__ == "__main__":
    main()
