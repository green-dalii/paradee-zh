#!/usr/bin/env python
"""Build data/teacher_tonerep_v5/ = v3's zh + en byte-identical (hardlink) + cs rebuilt with the SAME
replan-v3 machine but clamped to cs's OWN natural p90.

WHY (fixed, see reference/research/next-defect-survey.md #2):
  v3 clamps the left-boundary step of every repaired tone-3 to 327 cent -- that is the NATURAL p90 of
  **zh** (m1_natural.py --bucket zh: p50 157.1 / p90 327.3, n=161/174; reproduced exactly on 2026-11-17
  with the same script). cs's own natural p90 is lower: m1_natural.py --bucket cs, same instrument, the
  corpus' OWN already-low tone-3 syllables, reads p50 126.4 / p90 **252.5** cent (n=162 selected, n=159
  with a voiced-contiguous left edge; robustness on 500 rows -> 249.6; the render-side natural reading in
  a1p-probe-2k §6.3 is 255.5). So v3 allowed cs steps 29 % steeper than cs natively has, and the repaired
  render came out at p90 411.3 vs natural 255.5 = +156 cent = 1.56 semitone > theta* = 1.22 semitone.
  zh is NOT touched (v3's zh already passes its own gates; 327.3 is zh's real natural p90).

ALGORITHM: the replan-v3 machine unchanged -- drag_cap=0 (previous syllable NEVER touched),
class_aware, onset to level 2.20 of the sentence's own p10..p90, 3-tap smoothing, 4 bounded iterations,
the 2F write rule (even = replanned, odd = original ratio, untouched frames bit-identical).
ONE parameter differs from v3: max_step 327.0 -> CS_NATURAL_P90 (252.5).
zh + en are hardlinked, never rebuilt (same inode as v3 / data/teacher).

PRE-REGISTERED K0 GATES -- written HERE, BEFORE the build. Any miss -> REPAIR_V5_VETO (never OK).
  G1  cs left-boundary step p90 (repaired tone-3 syllables, read back from disk) <= 1.10 * cs natural
      p90 = **277.8 cent**.  v3 on the same statistic reads the 327.3 clamp, i.e. v3 itself FAILS G1 --
      that IS the defect this version removes.
  G2  zh byte-identical to data/teacher_tonerep_v3 (sha256 over every .pt, 24 shards);
      en same inode as data/teacher/en_af_heart (hardlink, not a copy).
  G3  cs low_rate >= 0.55 ; cs tone3_judged_T4 <= 0.10 ; cs prev_flat_to_fall <= 1 % ;
      cs prev-tail end |delta|: median and share > 150 cent REPORTED (no gate; v3 = 0.0 / 7.5 %).
  G4  cs within-syllable jump p99 <= 1002.3 (v3's reading = 1002.3 zh / the corpus bound; must not get
      worse) ; zh p99 must equal v3's zh p99 ; aggregate p99 REPORTED.
  G5  字/秒 (corpus_gate.RATE_BAND mouth: body_seconds peak-35 dB trim + cn2an hanzi count):
      zh p5/p95 inside [3.60, 5.00], cs inside [2.60, 4.20].
  G6  contracts on every row: len(F0) == 2*sum(pred_dur) ; every non-F0 field tensor-equal to
      data/teacher (v5 only ever writes F0).
usage: python build_v5.py [--limit-shards 1] [--selfcheck] [--force]
"""
import argparse, hashlib, json, os, shutil, sys, time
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
from build_repaired_corpus import expand_to_2f, shards_of            # noqa
from v3_gates import replan_v3                                       # noqa
from _tone_common import f0_curve, syllable_table, sentence_ref      # noqa
from tone_judge import load_templates                                # noqa

SRC = os.path.join(ROOT, "data/teacher")             # ORIGINAL corpus (never stacked on v3)
V3 = os.path.join(ROOT, "data/teacher_tonerep_v3")
DST = os.environ.get("CORPUS_DST") or os.path.join(ROOT, "data/teacher_tonerep_v5")

# M1 on cs's own already-low tone-3 syllables, same script/mouth as the zh number v3 used.
CS_NATURAL_P90 = 252.5
M1_CS = dict(source="data/teacher/cs_zf_023/shard_0000.pt[:200] rows, instrument m1_natural.py",
             natural_boundary_step_p50=126.4, natural_boundary_step_p90=CS_NATURAL_P90,
             natural_boundary_share_gt150=0.4214, natural_selected=162, natural_measured=159,
             robustness_n500_p90=249.6, render_side_natural_p90=255.5,
             zh_reference_p50=157.1, zh_reference_p90=327.3)
ALGO = dict(name="replan-v5", variant="replan-v3 machine with max_step = CS's OWN natural p90 (252.5) "
                                     "instead of zh's (327.0); drag_cap=0, onset level 2.20, 3-tap smooth, "
                                     "4 bounded iterations; zh/en hardlinked from v3",
            drag_cap=0.0, class_aware=True, max_step=CS_NATURAL_P90, smooth=1, iters=4, level_target=2.20)
REBUILT = ["cs_zf_023"]
LINK_ZH = "zh_zf_023"
LINK_EN = "en_af_heart"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def hardlink(src, dst, force=False):
    """hardlink src -> dst (same inode); returns True when the link was created now."""
    if os.path.exists(dst):
        if not force and os.stat(dst).st_ino == os.stat(src).st_ino:
            return False
        os.remove(dst)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)             # cross-device fallback (never expected inside data/)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-shards", type=int, default=0)
    ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("--force", action="store_true")
    A = ap.parse_args()
    if A.selfcheck:
        return selfcheck(A)
    import torch
    tpl = load_templates()
    os.makedirs(DST, exist_ok=True)
    # ---------------------------------------------------------------- zh: v3 verbatim (hardlink)
    zd, zo = os.path.join(V3, LINK_ZH), os.path.join(DST, LINK_ZH)
    os.makedirs(zo, exist_ok=True)
    n_zh = 0
    for f in shards_of(zd, A.limit_shards):
        hardlink(os.path.join(zd, f), os.path.join(zo, f), A.force)
        side = f + ".repair.json"                     # v3 provenance sidecar, also v3's own bytes
        if os.path.exists(os.path.join(zd, side)):
            hardlink(os.path.join(zd, side), os.path.join(zo, side), A.force)
        n_zh += 1
    # ---------------------------------------------------------------- en: data/teacher verbatim (hardlink)
    ed, eo = os.path.join(SRC, LINK_EN), os.path.join(DST, LINK_EN)
    os.makedirs(eo, exist_ok=True)
    n_en = 0
    for f in shards_of(ed, A.limit_shards):
        hardlink(os.path.join(ed, f), os.path.join(eo, f), A.force)
        n_en += 1
    print(f"[zh] {n_zh} shards hardlinked from v3 (untouched) ; [en] {n_en} hardlinked from data/teacher",
          flush=True)
    summary = dict(algo=ALGO, m1_natural_reference_cs=M1_CS,
                   zh="hardlinked from data/teacher_tonerep_v3, byte-identical (not rebuilt)",
                   en="hardlinked from data/teacher, same inode (not rebuilt)",
                   built_at=time.strftime("%Y-%m-%dT%H:%M:%S"), buckets={})
    # ---------------------------------------------------------------- cs: rebuild, v3 machine, cs p90
    for b in REBUILT:
        d, o, v3d = os.path.join(SRC, b), os.path.join(DST, b), os.path.join(V3, b)
        os.makedirs(o, exist_ok=True)
        fs = shards_of(d, A.limit_shards)
        rows = rep = ed_frames = tf = 0
        diff_frames = diff_pairs = 0
        dabs, dn = [], 0
        t0 = time.time()
        for f in fs:
            dst = os.path.join(o, f)
            side = dst + ".repair.json"
            if os.path.exists(dst) and os.path.exists(side) and not A.force:
                j = json.load(open(side))
                rows += j["rows"]; rep += j["repaired_syllables"]
                ed_frames += j["edited_frames"]; tf += j["total_frames"]
                print(f"[{b}] {f} skip", flush=True); continue
            data = torch.load(os.path.join(d, f), map_location="cpu", mmap=True, weights_only=False)
            v3p = os.path.join(v3d, f)
            v3 = torch.load(v3p, map_location="cpu", mmap=True, weights_only=False) if os.path.exists(v3p) else None
            out, n_rep, n_ed, n_tot = [], 0, 0, 0
            for i, r in enumerate(data):
                f0 = f0_curve(r)
                table = syllable_table(r["ps"], r["pred_dur"])
                n_tot += len(f0)
                if sentence_ref(f0) is None:
                    f0n = f0
                else:
                    f0n, info = replan_v3(f0, table, tpl, drag_cap=0.0, class_aware=True,
                                          level_target=ALGO["level_target"], iters=ALGO["iters"],
                                          max_step=ALGO["max_step"], smooth=ALGO["smooth"],
                                          return_info=True)
                    n_rep += (info["iters"][0] if info["iters"] else 0)
                    n_ed += int((np.abs(f0n - f0) > 1e-3).sum())
                F = int(sum(r["pred_dur"]))
                assert len(f0n) == F and len(r["F0"]) == 2 * F
                ed_mask = np.abs(f0n - f0) > 1e-6
                dd = dict(r)
                dd["F0"] = torch.as_tensor(expand_to_2f(f0n, r["F0"].numpy(), ed_mask))
                out.append(dd)
                if v3 is not None and i < len(v3):        # diff against the v3 corpus (the thing v5 replaces)
                    a2 = np.asarray(dd["F0"], float); b2 = np.asarray(v3[i]["F0"], float)
                    if a2.shape == b2.shape:
                        ch = np.abs(a2 - b2) > 1e-6
                        diff_frames += int(ch.sum()); diff_pairs += len(ch)
                        if ch.any():
                            dabs.append(np.abs(1200.0 * np.log2(np.maximum(a2[ch], 1e-6) /
                                                                np.maximum(b2[ch], 1e-6))))
            tmp = dst + ".tmp"; torch.save(out, tmp); os.replace(tmp, dst)
            json.dump(dict(algo=ALGO, rows=len(out), repaired_syllables=n_rep, edited_frames=n_ed,
                           total_frames=n_tot), open(side, "w"), indent=1)
            rows += len(out); rep += n_rep; ed_frames += n_ed; tf += n_tot
            print(f"[{b}] {f} rows {len(out)} repaired {n_rep} frames {n_ed}/{n_tot} "
                  f"({100*n_ed/max(n_tot,1):.2f}%) [{time.time()-t0:.0f}s]", flush=True)
        da = np.concatenate(dabs) if dabs else np.array([0.0])
        summary["buckets"][b] = dict(
            rows=rows, repaired_syllables=rep, edited_frames=ed_frames, total_frames=tf,
            edited_frame_share=round(ed_frames / max(tf, 1), 4),
            vs_v3=dict(compared_2f_samples=diff_pairs, differing_2f_samples=diff_frames,
                       differing_share=round(diff_frames / max(diff_pairs, 1), 4),
                       abs_delta_cents_p50=round(float(np.percentile(da, 50)), 1),
                       abs_delta_cents_p90=round(float(np.percentile(da, 90)), 1),
                       abs_delta_cents_max=round(float(da.max()), 1)),
            seconds=round(time.time() - t0, 1))
        print(f"[{b}] DONE rows {rows} repaired {rep} frames {ed_frames}/{tf} "
              f"({100*ed_frames/max(tf,1):.2f}%) {time.time()-t0:.0f}s | vs v3: {diff_frames}/{diff_pairs} "
              f"2f samples differ", flush=True)
    json.dump(summary, open(os.path.join(DST, "REPAIR_SUMMARY_V5.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in summary.items() if k != "m1_natural_reference_cs"}, indent=1))
    print(f"wrote {os.path.join(DST, 'REPAIR_SUMMARY_V5.json')}")


def selfcheck(A):
    """G6 contracts + G2 identity. Reads back from disk (never trusts the build's own counters)."""
    import torch
    bad, n = [], 0
    # G2a: zh sha256 == v3
    for f in shards_of(os.path.join(V3, LINK_ZH), A.limit_shards):
        a = os.path.join(V3, LINK_ZH, f); c = os.path.join(DST, LINK_ZH, f)
        if not os.path.exists(c):
            bad.append(("zh", f, "missing")); continue
        if sha(a) != sha(c) or os.stat(a).st_ino != os.stat(c).st_ino:
            bad.append(("zh", f, "not byte-identical / not same inode"))
    # G2b: en same inode as data/teacher
    for f in shards_of(os.path.join(SRC, LINK_EN), A.limit_shards):
        a = os.path.join(SRC, LINK_EN, f); c = os.path.join(DST, LINK_EN, f)
        if not os.path.exists(c) or os.stat(a).st_ino != os.stat(c).st_ino:
            bad.append(("en", f, "not the same inode as data/teacher"))
    # G6: contracts on cs (and zh for good measure) against the original corpus
    for b in [LINK_ZH] + REBUILT:
        sd = os.path.join(SRC, b)                # data/teacher keeps the same dir names
        dd = os.path.join(DST, b)
        for f in shards_of(dd, A.limit_shards):        # ALL shards: the contract is claimed for the corpus
            s = torch.load(os.path.join(sd, f), map_location="cpu", mmap=True, weights_only=False)
            d = torch.load(os.path.join(dd, f), map_location="cpu", mmap=True, weights_only=False)
            for i in range(len(d)):
                n += 1
                a, c = s[i] if i < len(s) else None, d[i]
                if a is None:
                    bad.append((b, f, i, "row missing in source")); continue
                if len(c["F0"]) != 2 * int(sum(c["pred_dur"])):
                    bad.append((b, f, i, "len(F0) != 2*sum(pred_dur)"))
                if len(c["F0"]) != len(a["F0"]):
                    bad.append((b, f, i, "F0 length changed"))
                for k in a:
                    if k == "F0":
                        continue
                    if hasattr(a[k], "dtype"):
                        if not (a[k].dtype == c[k].dtype and a[k].shape == c[k].shape
                                and torch.equal(a[k], c[k])):
                            bad.append((b, f, i, f"field {k}"))
                    elif a[k] != c[k]:
                        bad.append((b, f, i, f"field {k}"))
    print(f"SELFCHECK v5 rows={n} -> {'PASS' if not bad else 'FAIL'}")
    for x in bad[:8]:
        print("  FAIL", x)
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
