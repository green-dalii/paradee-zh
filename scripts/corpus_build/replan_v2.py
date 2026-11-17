#!/usr/bin/env python
"""replan-v2: put the third-tone ONSET into the low band (L0-v2's judged register), sentence-wise.

Why v1 failed (L0-v2 numbers): the blend pinned both ends, so the shape changed but the onset did not
(low_rate 0.2458 -> 0.2260, high->low = 0).  The judge that matters is two-stage:
    band  = 1 + 4*q(onset_hz)   q = (log2 onset - p10) / (p90 - p10)   over the SENTENCE's voiced F0
            low if level < 2.25, high if level > 3.5
    shape = flat / rise / fall / diprise from the whole syllable
    judged_T4 = (band == high) and (shape == fall)      judged_low = (band == low)

So v2 targets the *register* directly:
  * target set   = every tone-3 syllable whose current band is NOT low  (not just the T4-judged ones)
  * target onset = level `low_level` (2.05, i.e. q = 0.2625) of the SENTENCE's own log-F0 p10..p90 --
    NOT the corpus template onset: the corpus' own t3_half template starts at +49 cent re the sentence
    median, which lands at level ~3.3 (mid) for a typical sentence, so copying it cannot move
    low_rate at all (measured: that is exactly what v1 did).
  * shape        = the context template anchored at the new onset: c = onset + (tpl - tpl[0])
  * LEFT END NOT PINNED: the onset really starts at the target; the jump is absorbed by ramping the
    last `prev_ramp` voiced frames of the PREVIOUS syllable (a portamento through the consonant gap).
    The right end keeps a 1-frame taper toward the next syllable.
  * bounded iteration: re-judge with L0-v2 after each pass and push `level_step` further down for the
    stragglers, because lowering many onsets also lowers the sentence's p10 (the normaliser moves).

cli: python replan_v2.py --bucket zh --voice zf_023 --n 200 [--json out.json] [--write-copy 20]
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
L0V2 = HERE
sys.path.insert(0, L0); sys.path.insert(0, L0V2)
from _tone_common import class_of_context, f0_curve, load_rows, sentence_ref, syllable_table  # noqa
from tone_judge import Judge, load_templates                                                    # noqa
from judge_v2 import sent_ref, judge as judge2, BAND_LOW, BAND_HIGH                            # noqa

LOW_LEVEL = 2.05      # inside the low band (< 2.25) with margin
LEVEL_STEP = 0.10     # extra push per iteration for stragglers
V2_ITERS = 4
PREV_RAMP = 2         # frames of the previous syllable that absorb the onset step
TAIL = 1              # frames of taper at the right edge


def tier_cents(tpl, tier, n):
    m = np.asarray(tpl["classes"][tier]["mean"], float)
    return np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(m)), m)


def level_to_hz(level, ref, o):
    q = float(np.clip((level - 1.0) / 4.0, 0.0, 1.0))
    return 2.0 ** (ref[0] + q * (ref[1] - ref[0])) * o


def clusters(v):
    return np.split(v, np.flatnonzero(np.diff(v) > 1) + 1)


def apply_onset(f0, ref, o, v, tier, tpl, target_level, prev_ramp=PREV_RAMP, tail=TAIL):
    """rewrite the voiced frames `v` of one syllable so that its onset band becomes `target_level`."""
    if len(v) < 3:
        return
    c = np.full(len(v), np.nan)
    c[:] = 1200.0 * np.log2(f0[v] / o)
    tpl_c = tier_cents(tpl, tier, len(v))
    on_hz = level_to_hz(target_level, ref, o)
    on_c = 1200.0 * np.log2(on_hz / o)
    new = on_c + (tpl_c - tpl_c[0])                    # template shape anchored at the new onset
    # right edge: taper the last TAIL frames toward the original end value (keep continuity)
    if tail > 0 and len(v) > tail + 1:
        for t in range(1, tail + 1):
            w = 0.5 * t / tail
            new[-t] = (1 - w) * new[-t] + w * c[-t]
    f0[v] = o * 2.0 ** (new / 1200.0)
    # left edge: absorb the step in the PREVIOUS frames (do not pin the onset)
    if prev_ramp > 0:
        j = v[0] - 1
        ctx_frames = []
        while j >= 0 and len(ctx_frames) < prev_ramp:
            if f0[j] > 50:
                ctx_frames.append(j)
            j -= 1
        ctx_frames = sorted(ctx_frames)
        if ctx_frames:
            src = 1200.0 * np.log2(f0[ctx_frames[0]] / o) if f0[ctx_frames[0]] > 50 else new[0]
            ramp = np.linspace(src, new[0], len(ctx_frames) + 1)[1:]
            f0[ctx_frames] = o * 2.0 ** (ramp / 1200.0)


def replan_v2(f0_in, table, tpl, iters=V2_ITERS, low_level=LOW_LEVEL, level_step=LEVEL_STEP,
              prev_adjust=True, prev_ramp=PREV_RAMP, tail=TAIL, return_info=False):
    f0 = f0_in.copy()
    o = 1.0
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
        target = low_level - level_step * it
        for si, tier, v in todo:
            for cl in clusters(v):
                apply_onset(f0, ref, o, cl, "t3_final" if tier == "t3_final" else "t3_half",
                            tpl, target, prev_ramp if prev_adjust else 0, tail)
    info = dict(iters=hist, n_target_last=hist[-1] if hist else 0)
    return (f0, info) if return_info else f0


# ------------------------------------------------------------------ evaluation (both rulers)
def eval_rows(rows, f0s, J1, tpl):
    from repair import judge_series          # L0 (v1) instrument
    out = dict(n_t3=0, n_syl=0, v2_t4=0, v2_low=0, bands={}, shapes={}, ctx={},
               v1_t4=0, onset_levels=[], band_pairs={}, onset_pairs=[], fj=[], bj=[])
    for row, f0 in zip(rows, f0s):
        ref = sent_ref(f0)
        if ref is None:
            continue
        table = syllable_table(row["ps"], row["pred_dur"])
        v1 = judge_series(f0, table, J1)
        for (tone, fa, fb, ctx, dur), r1 in zip(table, v1):
            j = judge2(f0, (fa, fb), ref)
            if j is None:
                continue
            out["n_syl"] += 1
            out["bands"][j["band"]] = out["bands"].get(j["band"], 0) + 1
            out["shapes"][j["shape"]] = out["shapes"].get(j["shape"], 0) + 1
            if tone != 3:
                continue
            out["n_t3"] += 1
            out["v2_t4"] += int(j["judged_T4"]); out["v2_low"] += int(j["judged_low"])
            out["onset_levels"].append(j["level"])
            out["v1_t4"] += int(r1 == "T4_fall")
            d = out["ctx"].setdefault(ctx, dict(n=0, t4=0, low=0))
            d["n"] += 1; d["t4"] += int(j["judged_T4"]); d["low"] += int(j["judged_low"])
        ok = (f0[1:] > 50) & (f0[:-1] > 50)
        if ok.sum() >= 2:
            out["fj"].append(np.abs(1200 * np.log2(f0[1:][ok] / f0[:-1][ok])))
        sg = []
        for (tone, fa, fb, ctx, dur) in table:
            idx = np.flatnonzero(f0[fa:fb] > 50)
            if len(idx) >= 2:
                sg.append((fa + idx[0], fa + idx[-1]))
        out["bj"].append(np.array([abs(1200 * np.log2(f0[b] / f0[a])) for (a0, a), (b, b0) in zip(sg[:-1], sg[1:])]))
    cat = lambda a: np.concatenate([x for x in a if len(x)]) if any(len(x) for x in a) else np.array([0.0])
    q = lambda a, p: round(float(np.percentile(cat(a), p)), 1)
    return dict(n_t3=out["n_t3"], n_syl=out["n_syl"],
                v2_t4_rate=round(out["v2_t4"] / max(out["n_t3"], 1), 4),
                v2_low_rate=round(out["v2_low"] / max(out["n_t3"], 1), 4),
                v1_t4_rate=round(out["v1_t4"] / max(out["n_t3"], 1), 4),
                v2_t4_by_ctx={k: round(v["t4"] / max(v["n"], 1), 4) for k, v in out["ctx"].items()},
                v2_low_by_ctx={k: round(v["low"] / max(v["n"], 1), 4) for k, v in out["ctx"].items()},
                bands=out["bands"], shapes=out["shapes"],
                onset_level_p50=round(float(np.median(out["onset_levels"])), 2) if out["onset_levels"] else None,
                onset_level_mean=round(float(np.mean(out["onset_levels"])), 3) if out["onset_levels"] else None,
                frame_jump=dict(p50=q(out["fj"], 50), p99=q(out["fj"], 99), mean=round(float(cat(out["fj"]).mean()), 1)),
                boundary_jump=dict(p50=q(out["bj"], 50), p99=q(out["bj"], 99), mean=round(float(cat(out["bj"]).mean()), 1)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bucket", default="zh"); ap.add_argument("--voice", default="zf_023")
    ap.add_argument("--n", type=int, default=200); ap.add_argument("--iters", type=int, default=V2_ITERS)
    ap.add_argument("--low-level", type=float, default=LOW_LEVEL)
    ap.add_argument("--prev-ramp", type=int, default=PREV_RAMP)
    ap.add_argument("--tail", type=int, default=TAIL)
    ap.add_argument("--json", default=""); ap.add_argument("--write-copy", type=int, default=0)
    A = ap.parse_args()
    tpl = load_templates(); J1 = Judge(tpl)
    rows = load_rows(A.bucket, A.voice, A.n)
    f0s0, f0s1, bands0, bands1, lv0, lv1 = [], [], {}, {}, [], []
    for row in rows:
        f0 = f0_curve(row)
        f0s0.append(f0)
        f0n, info = replan_v2(f0, syllable_table(row["ps"], row["pred_dur"]), tpl,
                              A.iters, A.low_level, LEVEL_STEP, True, A.prev_ramp, A.tail,
                              return_info=True)
        f0s1.append(f0n)
        r0 = sent_ref(f0); r1 = sent_ref(f0n)
        for (tone, fa, fb, ctx, dur) in syllable_table(row["ps"], row["pred_dur"]):
            if tone != 3:
                continue
            j0 = judge2(f0, (fa, fb), r0); j1 = judge2(f0n, (fa, fb), r1)
            if j0 is None or j1 is None:
                continue
            key = f"{j0['band']}->{j1['band']}"
            bands0[key] = bands0.get(key, 0) + 1
            lv0.append(j0["level"]); lv1.append(j1["level"])
    before = eval_rows(rows, f0s0, J1, tpl); after = eval_rows(rows, f0s1, J1, tpl)
    out = dict(bucket=A.bucket, voice=A.voice, n_rows=len(rows), iters=A.iters, low_level=A.low_level,
               before=before, after=after, band_migration=dict(sorted(bands0.items(), key=lambda kv: -kv[1])),
               onset_level_before=dict(p50=round(float(np.median(lv0)), 2), mean=round(float(np.mean(lv0)), 3)),
               onset_level_after=dict(p50=round(float(np.median(lv1)), 2), mean=round(float(np.mean(lv1)), 3)),
               onset_level_delta_p50=round(float(np.median(np.array(lv1) - np.array(lv0))), 3))
    print(json.dumps(out, indent=1, ensure_ascii=False))
    if A.json:
        json.dump(out, open(A.json, "w"), indent=1, ensure_ascii=False); print("wrote", A.json)
    if A.write_copy:
        import torch
        pack = []
        for row, f0, f0n in zip(rows[:A.write_copy], f0s0[:A.write_copy], f0s1[:A.write_copy]):
            pack.append(dict(ps=row["ps"], pred_dur=row["pred_dur"], F0_orig=f0, F0_repaired=f0n))
        p = os.path.join(HERE, f"repaired_v2_{A.bucket}_{A.voice}_{A.write_copy}.pt")
        torch.save(pack, p); print("wrote", p)


if __name__ == "__main__":
    main()
