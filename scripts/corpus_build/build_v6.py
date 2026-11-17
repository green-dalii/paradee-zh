#!/usr/bin/env python
"""Build data/teacher_tonerep_v6/ = data/teacher UNTOUCHED + the v4 DURATION layer ONLY (no F0 replan).

WHY (2026-11-17, v4 probe): v4 = v3's F0 layer + zh third-tone duration x1.43 scored NOT_WIN on the curve
gates but produced the ONLY positive UTMOS on this whole line: zh paired **+0.0226** [CI +0.0037,+0.0419]
against v1.1, with the audio side reading T4 1.28 % / low_rate 0.928 (best of all arms). The v3 arm
(F0 layer only, same start/recipe/steps) read zh UTMOS -0.014. v4 and v3(2k) differ ONLY by the duration
layer, so the measured marginal dose of the duration layer at this dose is +0.0226-(-0.014) = **+0.0366**.
The open question this corpus exists to test: does the duration layer alone (WITHOUT the F0 replan) carry
any of it? -- i.e. is "pure duration" a free UTMOS source?

WHAT CHANGES (one factor only): the v4 duration layer, byte-for-byte the same code (`build_v4.
stretch_durations`): selector = zh tone-3 syllables that L0-v2 puts in a NON-low band on the ORIGINAL
curve; the syllable's token durations are scaled by 1.43 (= the corpus' own natural/misimplemented mean
duration ratio 12.68/8.87, ta_duration.py), per-sentence growth capped at 5 %, and the syllable's F0/N
segments are resampled to the new span. NO F0 replan, NO onset move, NO other change.
Dose = 1.43x on purpose: it is the dose v4 measured (+0.0226) and it closes the corpus' own duration gap;
a 1.2x arm would close only 63 % of the gap, would have no independent evidence, and would confound the
one-factor comparison v6-vs-v4. So v6 - v1.1 and v4 - v1.1 differ in exactly ONE factor (F0 layer on/off).

IMPORTANT MECHANISM NOTE (why this is cheap and safe): the text side trains its relative-duration head
against `dur` (StyleTTS2 normalised, sums to ~1) and only `pred_dur`/`aln` are in frames
(train_text.py:249-250, 331). v6 does NOT touch `dur`, so the model's SPEED is unchanged -- the
intervention acts purely through the token->frame alignment (the tone-3 F0/N contour is spaced over more
frames). Consequences: no 字/秒 change at inference, no RTF / first-packet change, no re-export. It also
means `len(audio) != 600*sum(pred_dur)` on stretched rows BY DESIGN (the v4 corpus had the same property):
the teacher audio is untouched, and this corpus is only used to train the text side (the arm reuses the
v1.1 decoder), so the decoder-side row contract of corpus_gate does not apply.

PRE-REGISTERED GATES (written HERE, before the build; any miss -> REPAIR_V6_VETO, never a corpus claim):
  G1 cs + en are byte-identical to data/teacher (hardlinked) -> their audio-side readings cannot move.
  G2 zh CURVE side (L0-v2, 200 held-out rows) must not get materially worse than the source:
     low_rate >= source_low_rate - 0.01  AND  tone3_judged_T4_rate <= source_T4 + 0.01.
     (Report only, by instruction: the BINDING judgement is the AUDIO side measured by the arm, where
      v6_probe.sh fails the arm on a >2 pp degradation. The curve side is measured here so that a
      catastrophic target change is caught in 5 CPU-minutes instead of 1.4 GPU-hours.)
  G3 字/秒: audio-body mouth (corpus_gate.RATE_BAND) p5/p95 inside zh 3.60-5.00 ; the target-alignment
     rate (hanzi / (sum(pred_dur)*25 ms)) REPORTED with its growth (it is not what the model speaks).
  G4 per-sentence total frame change <= 5 %, share of rows violating = 0.
  G5 selfcheck: len(F0) == len(N) == 2*sum(pred_dur) on every row; every field except
     {F0, N, pred_dur} tensor-equal to data/teacher; untouched rows byte-identical in F0/N/pred_dur;
     no row changes the *number of tokens* or the audio.
usage: python build_v6.py [--limit-shards 1] [--selfcheck]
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
from build_repaired_corpus import shards_of                                    # noqa
from build_v4 import CAP, stretch_durations                                    # noqa  (SAME code as v4)
from _tone_common import f0_curve, syllable_table, sentence_ref                # noqa
from judge_v2 import sent_ref, judge as judge2                                # noqa

ORIG = os.path.join(ROOT, "data/teacher")
DST = os.environ.get("CORPUS_DST") or os.path.join(ROOT, "data/teacher_tonerep_v6")
ZH = "zh_zf_023"
FAC = 1.43
ALGO = dict(name="replan-v6", variant="data/teacher untouched + v4 duration layer only (zh tone-3 "
                                     "x1.43, F0/N resampled, 5 % sentence cap); no F0 replan",
            f0_layer=False, duration={ZH: FAC}, cap=CAP)


def stretch_row(row):
    """-> (F0_2f_new, N_new, pred_dur_new, stats). Only the duration layer; F0 values are NOT re-planned."""
    f0 = f0_curve(row)
    N80 = np.asarray(row["N"], float)
    pd = np.asarray(row["pred_dur"]).astype(np.int64)
    ref = sent_ref(f0)
    sel = set()
    if ref is not None:
        for si, (tone, fa, fb, ctx, d) in enumerate(syllable_table(row["ps"], pd)):
            if tone != 3:
                continue
            j = judge2(f0, (fa, fb), ref)
            if j is not None and j["band"] != "low":
                sel.add(si)                     # v4's selector, unchanged
    if not sel:
        return np.asarray(row["F0"], float), N80, pd, dict(repaired=0, stretched=0, growth=0.0)
    f0s, Ns, pdn, stretched = stretch_durations(np.asarray(row["F0"], float), N80, pd, row["ps"], sel, FAC)
    F = int(pdn.sum())
    assert len(f0s) == 2 * F == len(Ns), ("contract", len(f0s), 2 * F, len(Ns))
    growth = (F - len(f0)) / max(len(f0), 1)
    return f0s, Ns, pdn, dict(repaired=len(sel), stretched=int(stretched), growth=round(growth, 4))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-shards", type=int, default=0)
    ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("--force", action="store_true")
    A = ap.parse_args()
    if A.selfcheck:
        return selfcheck(A)
    import torch
    os.makedirs(DST, exist_ok=True)
    # cs + en: untouched, hardlinked (same inode as data/teacher)
    for b in ["cs_zf_023", "en_af_heart"]:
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
    summ = dict(algo=ALGO, built_at=time.strftime("%Y-%m-%dT%H:%M:%S"), buckets={},
                zh="rebuilt with the duration layer only; cs/en hardlinked from data/teacher")
    b = ZH
    d, o = os.path.join(ORIG, b), os.path.join(DST, b)
    os.makedirs(o, exist_ok=True)
    rows = strd = rep = 0
    grows, dframes = [], []
    t0 = time.time()
    for f in shards_of(d, A.limit_shards):
        dst = os.path.join(o, f)
        side = dst + ".repair.json"
        if os.path.exists(dst) and os.path.exists(side) and not A.force:
            j = json.load(open(side)); rows += j["rows"]; strd += j["stretched_syllables"]
            rep += j["selected_syllables"]; grows += j["growths"]; dframes += j["delta_frames"]
            print(f"[{b}] {f} skip", flush=True); continue
        data = torch.load(os.path.join(d, f), map_location="cpu", mmap=True, weights_only=False)
        out, s_rows, s_str, s_rep, s_g, s_df = [], 0, 0, 0, [], []
        for r in data:
            f0n, Nn, pdn, st = stretch_row(r)
            dd = dict(r)
            dd["F0"] = torch.as_tensor(np.asarray(f0n, dtype=np.float32))
            dd["N"] = torch.as_tensor(Nn.astype(np.float32))
            dd["pred_dur"] = torch.as_tensor(pdn.astype(np.int64))
            out.append(dd)
            s_str += st["stretched"]; s_rep += st["repaired"]; s_g.append(st["growth"])
            s_df.append(int(pdn.sum()) - int(np.asarray(r["pred_dur"]).sum()))
        tmp = dst + ".tmp"; torch.save(out, tmp); os.replace(tmp, dst)
        json.dump(dict(algo=ALGO, rows=len(out), selected_syllables=s_rep, stretched_syllables=s_str,
                       growths=s_g, delta_frames=s_df), open(side, "w"), indent=1)
        rows += len(out); strd += s_str; rep += s_rep; grows += s_g; dframes += s_df
        print(f"[{b}] {f} rows {len(out)} selected {s_rep} stretched {s_str} "
              f"growth p50 {np.median(s_g):.4f} [{time.time()-t0:.0f}s]", flush=True)
    g = np.array(grows) if grows else np.array([0.0])
    summ["buckets"][b] = dict(rows=rows, selected_syllables=rep, stretched_syllables=strd,
                              growth_p50=round(float(np.median(g)), 4), growth_max=round(float(g.max()), 4),
                              growth_over_cap=int((g > CAP + 1e-9).sum()),
                              frames_added=int(sum(dframes)), seconds=round(time.time() - t0, 1))
    json.dump(summ, open(os.path.join(DST, "REPAIR_SUMMARY_V6.json"), "w"), indent=1)
    print(json.dumps(summ, indent=1))


def selfcheck(A):
    import torch
    bad, n = [], 0
    for f in shards_of(os.path.join(ORIG, ZH), A.limit_shards):
        a = os.path.join(ORIG, ZH, f); c = os.path.join(DST, ZH, f)
        if not os.path.exists(c):
            bad.append(("zh", f, "missing")); continue
        s = torch.load(a, map_location="cpu", mmap=True, weights_only=False)
        d = torch.load(c, map_location="cpu", mmap=True, weights_only=False)
        for i in range(len(d)):
            n += 1
            a0, c0 = s[i], d[i]
            if len(c0["F0"]) != 2 * int(c0["pred_dur"].sum()) or len(c0["N"]) != 2 * int(c0["pred_dur"].sum()):
                bad.append((f, i, "len(F0)/len(N) != 2*sum(pred_dur)")); continue
            for k in a0:
                if k in ("F0", "N", "pred_dur"):
                    continue
                if hasattr(a0[k], "dtype"):
                    if not (a0[k].dtype == c0[k].dtype and a0[k].shape == c0[k].shape
                            and torch.equal(a0[k], c0[k])):
                        bad.append((f, i, f"field {k}"))
                elif a0[k] != c0[k]:
                    bad.append((f, i, f"field {k}"))
            if len(c0["F0"]) == len(a0["F0"]):          # untouched row -> must be byte-identical
                for k in ("F0", "N"):
                    if not torch.equal(a0[k], c0[k]):
                        bad.append((f, i, f"{k} changed although the span did not"))
                if not torch.equal(a0["pred_dur"], c0["pred_dur"]):
                    bad.append((f, i, "pred_dur changed although the span did not"))
    for b in ("cs_zf_023", "en_af_heart"):
        for f in shards_of(os.path.join(ORIG, b), A.limit_shards):
            x, y = os.path.join(ORIG, b, f), os.path.join(DST, b, f)
            if not os.path.exists(y) or os.stat(x).st_ino != os.stat(y).st_ino:
                bad.append((b, f, "not the same inode as data/teacher"))
    print(f"SELFCHECK v6 rows={n} -> {'PASS' if not bad else 'FAIL'}")
    for x in bad[:8]:
        print("  FAIL", x)
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
