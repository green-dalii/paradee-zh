#!/usr/bin/env python
"""Build data/teacher_tonerep_v7b/ = data/teacher UNTOUCHED + **BOUNDARY-SYLLABLE FINAL-LENGTHENING**
layer (zh only).  One factor.  No F0 replan; no v3/v4/v6 layer stacked.

WHY (reference/research/duration-survey.md, 2026-11-17): the duration head already imitates the teacher to
0.16 frames, so there is no "imitation gap" left to close.  The corpus' own defect sits at prosodic
boundaries: the syllable before a comma/period carries 14.5-19 frames of PURE SILENCE inside its budget
(the duration model parks the pause on that syllable's tone token), so its PHONATED core is only 5.2-8.0
frames -- final lengthening is 0 to -21 % where natural Mandarin shows +30-60 %, and 19.7 % of zh frames
are digital silence.  The student inherits all of it 1:1.

WHAT CHANGES (one factor, zh only): for every zh syllable IMMEDIATELY FOLLOWED BY a prosodic boundary
(，,、;:。.!?；： -- NOT "/"), the syllable's VOICED core is stretched to
    TARGET[tone] = FAC * (corpus' own MID-SENTENCE phonated-core median for that tone)
and the DEAD frames (mute suffix = the parked pause) give up exactly the same count.  Consequences:
  * pred_dur / dur / ids / t_en / audio / total frames are BYTE-IDENTICAL (no speed, RTF, size or export
    change) -- the corpus is still used by the text side only;
  * only the F0/N samples INSIDE that syllable move; len(F0)==2*sum(pred_dur) holds because the total is
    unchanged, so later syllables never need re-splicing;
  * the audible pause at the boundary shrinks by the same 2-4 frames (comma 355 ms -> ~260-300 ms, still
    natural) -- that is the "dead frames give way" half of the trade.
The voiced contour is STRETCHED (slower F0 movement per frame = real final lengthening); the mute part is
COMPRESSED (inaudible).  The only compression that could bite is a syllable running out of dead frames,
hence MIN_DEAD and DEAD_KEEP; `--measure` reports the s_d distribution BEFORE anything is written.

ROUNDING (fixed 2026-11-17, second build): every "mid x fac -> integer frames" conversion goes through
round_half_up() = floor(x+0.5), NOT Python's round-half-to-even: F0 lives on a 50 Hz integer frame grid,
so the boundary target must not depend on the parity of the tone's mid median (mid 7 x 1.40 = 9.8 -> 10;
with round-half-even a mid of 7.5 would give 10 instead of 11).  NOTE the first build's G2 failure
(T3 boundary p50 9.0 instead of 10) was NOT a rounding artefact -- the target was already 10.0; the
warp smeared the last voiced sample (the ~122 Hz fade frame) into the silence, so 240/1065 touched
syllables measured one voiced frame FEWER than intended (distribution of measured-minus-intended:
{-1: 240, 0: 822, -2: 2, -3: 1}).  The warp is now SEGMENT-WISE (mute head / voiced run / mute tail,
each resampled with its endpoints preserved), which keeps the phonated count exact; the rebuild asserts
measured == intended per touched syllable and k0_v7b.py re-measures it on disk.

PRE-REGISTERED GATES (written HERE, before the build; any miss -> REPAIR_V7B_VETO, never a corpus claim):
  G1 identity   : cs + en shards are the data/teacher inode; every zh non-{F0,N} tensor is equal.
  G2 the point  : zh boundary-syllable phonated-core p50 >= **1.30x** the same-tone mid-sentence p50
                  (the build targets 1.40x; 1.30 is the pass line), POOLED and PER TONE with n >= 50.
  G3 contract   : pred_dur/dur/audio/t_en/ids byte-identical on every zh row;
                  len(F0)==len(N)==2*sum(pred_dur); per-row total frames UNCHANGED (growth exactly 0).
  G4 字/秒      : audio-body mouth (scripts/corpus_gate.py) p5/p95 inside the zh band 3.60-5.00 -- the
                  audio is untouched, so this must reproduce data/teacher exactly.
  G5 selfcheck  : independent re-read of every row (field equality + inode identity + row did move).
usage: python build_v7b.py [--measure] [--limit-shards N] [--selfcheck] [--force]
"""
import argparse
import json
import os
import shutil
import sys
import time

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
from probe import parse                                              # noqa: E402
from build_repaired_corpus import shards_of                          # noqa: E402

ORIG = os.path.join(ROOT, "data/teacher")
DST = os.environ.get("CORPUS_DST") or os.path.join(ROOT, "data/teacher_tonerep_v7b")
ZH, CS, EN = "zh_zf_023", "cs_zf_023", "en_af_heart"
BOS = 1                       # ids = [BOS] + ps chars + [EOS]  (verified: len(ids) == len(ps)+2)
FAC = 1.40                    # target = FAC x the same tone's mid-sentence phonated median
VOICE_HZ = 50.0               # frame is "phonated" iff F0 > this (same threshold as the survey)
MIN_DEAD = 6                  # never leave < 6 mute frames (150 ms) inside the syllable
DEAD_KEEP = 0.60              # and never remove more than 40 % of the parked pause
PUNCT = set("，,、;:。.!?；：”)》")
ALGO = dict(name="v7b-final-lengthening",
            variant="data/teacher untouched; zh boundary syllables: phonated core -> 1.40x the same-tone "
                    "mid-sentence median, dead frames give way; pred_dur/dur/audio unchanged",
            boundary="syllable immediately followed by PUNCT (not '/')", fac=FAC,
            min_dead=MIN_DEAD, dead_keep=DEAD_KEEP, voice_hz=VOICE_HZ)


# ---------------------------------------------------------------- model
def round_half_up(x):
    """the ONE rounding rule of this build (F0 is a 50 Hz integer frame grid).

    Python's builtin round() is round-half-to-EVEN (round(10.5) == 10, round(11.5) == 12), which makes
    the target depend on the parity of the tone's mid median.  Every "mid x fac -> integer frames"
    conversion in this file goes through this helper: floor(x + 0.5).  Examples at fac = 1.40:
    mid 7 -> 9.8 -> 10, mid 6 -> 8.4 -> 8, mid 4 -> 5.6 -> 6, mid 7.5 -> 10.5 -> 11 (half-up, not 10).
    """
    return int(np.floor(float(x) + 0.5))


def _resample_frames(seg2, n_frames):
    """endpoint-preserving linear resample of a [F, 2] frame array to n_frames frames.

    Interpolation is PER CHANNEL over frames (not over the flattened 2F sample stream): the flattened
    version mixed channel 0 of one frame with channel 1 of the next, and channel 1 can be 0 on a
    phonated fade frame -- that is how the first build lost one voiced frame on 22 % of syllables."""
    seg2 = np.asarray(seg2, float)
    F = seg2.shape[0]
    if n_frames <= 0:
        return np.zeros((0, 2), np.float64)
    if F == 0:
        return np.zeros((n_frames, 2), np.float64)
    if F == n_frames:
        return seg2.copy()
    x_in = np.linspace(0.0, 1.0, F)
    x_out = np.linspace(0.0, 1.0, n_frames)
    return np.stack([np.interp(x_out, x_in, seg2[:, c]) for c in (0, 1)], axis=1)


def f0_curve(row):
    """first F0 channel, one value per text frame (the 80 fps curve has 2 values per frame)."""
    return np.asarray(row["F0"], float)[0::2]


def boundary_flags(ps, syl):
    """[bool] per syllable: is it immediately followed by a prosodic punctuation run?"""
    out = []
    for (tone, a, b) in syl:
        j = b
        while j < len(ps) and (ps[j] in PUNCT or ps[j] == " "):
            j += 1
        out.append(any(c in PUNCT for c in ps[b:j]))
    return out


def phonated_core(f0, fa, fb):
    """(v, F, mask[F]); v = frames whose F0 is voiced, F = the syllable's frame budget."""
    m = f0[fa:fb] > VOICE_HZ
    return int(m.sum()), int(fb - fa), m


def warp(f0_2, N_2, F, m, v_new):
    """resample a 2F-sample F0/N segment so that its phonated frames become exactly v_new.

    Resampling is SEGMENT-WISE (mute head / voiced run / mute tail), each run resampled FRAME-wise with
    its endpoints preserved, then concatenated: the voiced->mute step stays where it was, so the
    phonated count is exact (a single piecewise map across the fade smeared the ~122 Hz last voiced
    sample into the silence and lost one voiced frame on 22 % of syllables -- see the ROUNDING note).
    Length is conserved by construction: v_new + (F-v_new) == F frames == 2F samples."""
    v = int(m.sum())
    d = F - v
    if v < 2 or d < 1:
        return None
    idx = np.where(m)[0]
    a0, a1 = int(idx[0]), int(idx[-1]) + 1                # voiced run [a0, a1)
    d_head, d_tail = a0, F - a1
    d_new = F - v_new
    if d_new < 1:
        return None
    head_new = min(max(round_half_up(d_head * d_new / max(d, 1)), 0), d_new)
    tail_new = d_new - head_new
    f2 = np.asarray(f0_2, float).reshape(-1, 2)
    n2 = np.asarray(N_2, float).reshape(-1, 2)
    parts_f, parts_N = [], []
    for sa, sb, nnew in ((0, a0, head_new), (a0, a1, v_new), (a1, F, tail_new)):
        parts_f.append(_resample_frames(f2[sa:sb], nnew))
        parts_N.append(_resample_frames(n2[sa:sb], nnew))
    out_f = np.concatenate(parts_f).reshape(-1)
    out_N = np.concatenate(parts_N).reshape(-1)
    if len(out_f) != 2 * F or len(out_N) != 2 * F:
        raise AssertionError(("warp length", len(out_f), 2 * F))
    return out_f, out_N


# ---------------------------------------------------------------- targets
def mid_medians():
    """per-tone MID-SENTENCE phonated-core median, computed from the corpus itself (every row)."""
    import torch
    acc = {}
    for f in shards_of(os.path.join(ORIG, ZH)):
        for r in torch.load(os.path.join(ORIG, ZH, f), map_location="cpu", mmap=True, weights_only=False):
            ps = r["ps"]
            pd = np.asarray(r["pred_dur"]).astype(np.int64)
            cum = np.concatenate([[0], np.cumsum(pd)])
            f0 = f0_curve(r)
            syl, _, _ = parse(ps)
            bd = boundary_flags(ps, syl)
            for i, (tone, a, b) in enumerate(syl):
                if tone == 0 or bd[i]:
                    continue
                v, F, _ = phonated_core(f0, int(cum[a + BOS]), int(cum[b + BOS]))
                if F >= 2:
                    acc.setdefault(tone, []).append(v)
    return ({t: float(np.median(v)) for t, v in acc.items()}, {t: len(v) for t, v in acc.items()})


# ---------------------------------------------------------------- the layer
def repair_row(row, target):
    """-> (f0 bytes, N bytes, info) with pred_dur/dur/audio untouched."""
    ps = row["ps"]
    pd = np.asarray(row["pred_dur"]).astype(np.int64)
    f0_80 = np.asarray(row["F0"], float)
    N80 = np.asarray(row["N"], float)
    f0 = f0_80[0::2]
    if len(f0) != int(pd.sum()):
        raise AssertionError(("f0/frames", len(f0), int(pd.sum())))
    cum = np.concatenate([[0], np.cumsum(pd)])
    syl, _, _ = parse(ps)
    bd = boundary_flags(ps, syl)
    out_f0, out_N = f0_80.copy(), N80.copy()
    info = dict(bd_n=0, touched=0, skip_struct=0, skip_floor=0, skip_notone=0, mismatch=0,
                dv=[], s_d=[], v_before=[], v_after=[], after_by_tone={})
    for i, (tone, a, b) in enumerate(syl):
        if not bd[i]:
            continue
        info["bd_n"] += 1
        if tone == 0 or tone not in target:
            info["skip_notone"] += 1
            continue
        fa, fb = int(cum[a + BOS]), int(cum[b + BOS])
        v, F, m = phonated_core(f0, fa, fb)
        d = F - v
        if v < 2 or d < 1:
            info["skip_struct"] += 1
            continue
        tgt = round_half_up(target[tone] * FAC)
        v_new = min(max(tgt, v + 1), F - max(MIN_DEAD, int(np.ceil(DEAD_KEEP * d))))
        if v_new <= v:
            info["skip_floor"] += 1
            continue
        w = warp(f0_80[2 * fa:2 * fb], N80[2 * fa:2 * fb], F, m, v_new)
        if w is None:
            info["skip_struct"] += 1
            continue
        out_f0[2 * fa:2 * fb], out_N[2 * fa:2 * fb] = w
        got = int((out_f0[2 * fa:2 * fb][0::2] > VOICE_HZ).sum())      # measured on the NEW curve
        if got != v_new:                                                # the fade must not smear
            info["mismatch"] = info.get("mismatch", 0) + 1
            out_f0[2 * fa:2 * fb], out_N[2 * fa:2 * fb] = (
                np.asarray(row["F0"], float)[2 * fa:2 * fb], N80[2 * fa:2 * fb])
            continue
        info["touched"] += 1
        info["dv"].append(v_new - v)
        info["s_d"].append((F - v_new) / d)
        info["v_before"].append(v)
        info["v_after"].append(v_new)
        info["after_by_tone"].setdefault(tone, []).append(v_new)
    F_all = int(pd.sum())
    if not (len(out_f0) == 2 * F_all == len(out_N)):
        raise AssertionError(("contract", len(out_f0), 2 * F_all, len(out_N)))
    return out_f0.astype(np.float32), out_N.astype(np.float32), info


def _iter_rows(limit=0, shards=None):
    import torch
    for f in (shards or shards_of(os.path.join(ORIG, ZH), limit)):
        yield f, torch.load(os.path.join(ORIG, ZH, f), map_location="cpu", mmap=True, weights_only=False)


def measure(limit):
    """small numerical check before committing to the dose (task requirement) -- writes nothing."""
    target, n_mid = mid_medians()
    agg = dict(bd_n=0, touched=0, skip_struct=0, skip_floor=0, skip_notone=0, mismatch=0, dv=[], s_d=[],
               v_before=[], v_after=[], after_by_tone={})
    contig = []
    for f, rows in _iter_rows(limit):
        for r in rows:
            ps = r["ps"]
            pd = np.asarray(r["pred_dur"]).astype(np.int64)
            cum = np.concatenate([[0], np.cumsum(pd)])
            f0 = f0_curve(r)
            syl, _, _ = parse(ps)
            bd = boundary_flags(ps, syl)
            for i, (tone, a, b) in enumerate(syl):
                if tone == 0 or not bd[i]:
                    continue
                v, F, m = phonated_core(f0, int(cum[a + BOS]), int(cum[b + BOS]))
                idx = np.where(m)[0]
                contig.append(bool(len(idx) and idx.max() + 1 == len(idx)))
            _, _, info = repair_row(r, target)
            for k in ("bd_n", "touched", "skip_struct", "skip_floor", "skip_notone", "mismatch"):
                agg[k] += info[k]
            for k in ("dv", "s_d", "v_before", "v_after"):
                agg[k] += info[k]
            for t, v in info["after_by_tone"].items():
                agg["after_by_tone"].setdefault(t, []).extend(v)
    dv = np.array(agg["dv"]) if agg["dv"] else np.array([0])
    sd = np.array(agg["s_d"]) if agg["s_d"] else np.array([1.0])
    # 句中同调的中位（分母）
    out = dict(target_per_tone=target, mid_n_per_tone=n_mid, fac=FAC,
               voiced_is_prefix_frac=round(float(np.mean(contig)), 4) if contig else None,
               boundary_syllables=agg["bd_n"], touched=agg["touched"],
               skipped=dict(struct=agg["skip_struct"], floor=agg["skip_floor"], notone=agg["skip_notone"],
                            warp_mismatch=agg["mismatch"]),
               dv_frames=dict(p10=float(np.percentile(dv, 10)), p50=float(np.median(dv)),
                              p90=float(np.percentile(dv, 90)), max=int(dv.max())),
               mute_compression_s_d=dict(p10=round(float(np.percentile(sd, 10)), 3),
                                         p50=round(float(np.median(sd)), 3), min=round(float(sd.min()), 3)),
               v_before_p50=float(np.median(agg["v_before"])) if agg["v_before"] else None,
               v_after_p50=float(np.median(agg["v_after"])) if agg["v_after"] else None,
               after_by_tone_p50={str(t): float(np.median(v)) for t, v in sorted(agg["after_by_tone"].items())},
               ratio_after_over_mid={str(t): round(float(np.median(v) / target[t]), 3)
                                     for t, v in sorted(agg["after_by_tone"].items()) if target.get(t)})
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-shards", type=int, default=0)
    ap.add_argument("--measure", action="store_true")
    ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("--force", action="store_true")
    A = ap.parse_args()
    if A.selfcheck:
        return selfcheck(A)
    if A.measure:
        measure(A.limit_shards)
        return 0
    import torch
    target, n_mid = mid_medians()
    print("targets", json.dumps(target), "mid n", json.dumps(n_mid), flush=True)
    os.makedirs(DST, exist_ok=True)
    for b in (CS, EN):
        os.makedirs(os.path.join(DST, b), exist_ok=True)
        for f in shards_of(os.path.join(ORIG, b), A.limit_shards):
            o = os.path.join(DST, b, f)
            if os.path.exists(o) and not A.force:
                continue
            if os.path.exists(o):
                os.remove(o)
            try:
                os.link(os.path.join(ORIG, b, f), o)
            except OSError:
                shutil.copy2(os.path.join(ORIG, b, f), o)
    summ = dict(algo=ALGO, built_at=time.strftime("%Y-%m-%dT%H:%M:%S"), target_per_tone=target,
                mid_n_per_tone=n_mid, buckets={},
                note="zh rebuilt (F0/N only); cs/en hardlinked from data/teacher")
    o = os.path.join(DST, ZH)
    os.makedirs(o, exist_ok=True)
    rows = touched = 0
    grows = []
    t0 = time.time()
    for f, data in _iter_rows(A.limit_shards):
        dst = os.path.join(o, f)
        side = dst + ".repair.json"
        if os.path.exists(dst) and os.path.exists(side) and not A.force:
            j = json.load(open(side))
            rows += j["rows"]; touched += j["touched_syllables"]; grows += j["growths"]
            print(f"[zh] {f} skip", flush=True)
            continue
        out, s_touch, s_g = [], 0, []
        for r in data:
            f0n, Nn, info = repair_row(r, target)
            dd = dict(r)
            dd["F0"] = torch.as_tensor(f0n)
            dd["N"] = torch.as_tensor(Nn)
            out.append(dd)
            s_touch += info["touched"]
            F_all = int(np.asarray(r["pred_dur"]).sum())
            s_g.append(round((len(f0n) - 2 * F_all) / max(2 * F_all, 1), 9))
        tmp = dst + ".tmp"
        torch.save(out, tmp)
        os.replace(tmp, dst)
        json.dump(dict(algo=ALGO, rows=len(out), touched_syllables=s_touch, growths=s_g), open(side, "w"))
        rows += len(out); touched += s_touch; grows += s_g
        print(f"[zh] {f} rows {len(out)} touched {s_touch} [{time.time()-t0:.0f}s]", flush=True)
    g = np.array(grows) if grows else np.array([0.0])
    summ["buckets"][ZH] = dict(rows=rows, touched_syllables=touched, growths_all_zero=bool(np.all(g == 0)),
                               growth_absmax=round(float(np.abs(g).max()), 6), frames_added=0,
                               seconds=round(time.time() - t0, 1))
    summ["buckets"][CS] = dict(mode="hardlink to data/teacher")
    summ["buckets"][EN] = dict(mode="hardlink to data/teacher")
    json.dump(summ, open(os.path.join(DST, "REPAIR_SUMMARY_V7B.json"), "w"), indent=1)
    print(json.dumps(summ, indent=1))


def selfcheck(A):
    import torch
    bad, n, moved = [], 0, 0
    for f in shards_of(os.path.join(ORIG, ZH), A.limit_shards):
        a, c = os.path.join(ORIG, ZH, f), os.path.join(DST, ZH, f)
        if not os.path.exists(c):
            bad.append(("zh", f, "missing")); continue
        s = torch.load(a, map_location="cpu", mmap=True, weights_only=False)
        d = torch.load(c, map_location="cpu", mmap=True, weights_only=False)
        for i in range(len(d)):
            n += 1
            a0, c0 = s[i], d[i]
            F = int(np.asarray(c0["pred_dur"]).sum())
            if len(c0["F0"]) != 2 * F or len(c0["N"]) != 2 * F:
                bad.append((f, i, "len(F0)/len(N) != 2*sum(pred_dur)")); continue
            for k in a0:
                if k in ("F0", "N"):
                    continue
                if hasattr(a0[k], "dtype"):
                    if not (a0[k].dtype == c0[k].dtype and a0[k].shape == c0[k].shape
                            and torch.equal(a0[k], c0[k])):
                        bad.append((f, i, f"field {k}"))
                elif a0[k] != c0[k]:
                    bad.append((f, i, f"field {k}"))
            if not torch.equal(a0["F0"], c0["F0"]):
                moved += 1
            if len(a0["F0"]) != len(c0["F0"]) or len(a0["N"]) != len(c0["N"]):
                bad.append((f, i, "F0/N length changed"))
    if moved == 0:
        bad.append(("zh", "-", "no row moved -- the layer did nothing"))
    for b in (CS, EN):
        for f in shards_of(os.path.join(ORIG, b), A.limit_shards):
            x, y = os.path.join(ORIG, b, f), os.path.join(DST, b, f)
            if not os.path.exists(y) or os.stat(x).st_ino != os.stat(y).st_ino:
                bad.append((b, f, "not the same inode as data/teacher"))
    print(f"SELFCHECK v7b rows={n} moved={moved} -> {'PASS' if not bad else 'FAIL'}")
    for x in bad[:8]:
        print("  FAIL", x)
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
