#!/usr/bin/env python
"""Build data/teacher_tonerep_v3/ with replan-v3 (drag_cap=0, class-aware, max_step=327, smooth=1).

v3 = v2 minus the previous-syllable drag: the tone-3 onset is lowered to level 2.20 but the resulting
step at the syllable's left boundary is CLAMPED to the natural p90 (327 cent, measured by M1 on the
corpus' own already-low tone-3 syllables), and the previous syllable is never touched.
Only `F0` changes; the 2F write rule is the same as v2 (even = replanned, odd = original ratio,
untouched frames bit-identical).
usage: python build_v3.py [--limit-shards 1] [--selfcheck]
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
from build_repaired_corpus import expand_to_2f, shards_of            # noqa
from v3_gates import replan_v3                                       # noqa
from _tone_common import f0_curve, syllable_table, sentence_ref      # noqa
from tone_judge import load_templates                                # noqa

SRC = os.path.join(ROOT, "data/teacher")             # ORIGINAL corpus (never the v2 repair)
DST = os.environ.get("CORPUS_DST") or os.path.join(ROOT, "data/teacher_tonerep_v3")
ORIG = os.path.join(ROOT, "data/teacher")
ALGO = dict(name="replan-v3", variant="v2 minus prev-syllable drag; onset to level 2.20; left boundary "
                                     "step clamped to the NATURAL p90 (327 cent, M1); prev syllable untouched",
            drag_cap=0.0, class_aware=True, max_step=327.0, smooth=1, iters=4, level_target=2.20)
BUCKETS = ["zh_zf_023", "cs_zf_023"]
M1 = dict(natural_boundary_step_p50=157.1, natural_boundary_step_p90=327.3,
          natural_boundary_share_gt150=0.528, natural_frames_to_low_p50=0.0,
          natural_frames_to_low_le1=0.8966,
          source_all_boundary_share_gt150=0.384, source_all_boundary_count=[1776, 4625])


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
    # en: untouched, hardlinked from data/teacher (same bytes as v2)
    for b in ["en_af_heart"]:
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
    summary = dict(algo=ALGO, m1_natural_reference=M1, built_at=time.strftime("%Y-%m-%dT%H:%M:%S"), buckets={})
    for b in BUCKETS:
        d, o = os.path.join(SRC, b), os.path.join(DST, b)
        os.makedirs(o, exist_ok=True)
        fs = shards_of(d, A.limit_shards)
        rows = rep = ed = tf = 0
        t0 = time.time()
        for f in fs:
            dst = os.path.join(o, f)
            side = dst + ".repair.json"
            if os.path.exists(dst) and os.path.exists(side) and not A.force:
                j = json.load(open(side))
                rows += j["rows"]; rep += j["repaired_syllables"]; ed += j["edited_frames"]; tf += j["total_frames"]
                print(f"[{b}] {f} skip", flush=True); continue
            data = torch.load(os.path.join(d, f), map_location="cpu", mmap=True, weights_only=False)
            out, n_rep, n_ed, n_tot = [], 0, 0, 0
            for r in data:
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
            tmp = dst + ".tmp"; torch.save(out, tmp); os.replace(tmp, dst)
            json.dump(dict(algo=ALGO, rows=len(out), repaired_syllables=n_rep, edited_frames=n_ed,
                           total_frames=n_tot), open(side, "w"), indent=1)
            rows += len(out); rep += n_rep; ed += n_ed; tf += n_tot
            print(f"[{b}] {f} rows {len(out)} repaired {n_rep} frames {n_ed}/{n_tot} "
                  f"({100*n_ed/max(n_tot,1):.2f}%) [{time.time()-t0:.0f}s]", flush=True)
        summary["buckets"][b] = dict(rows=rows, repaired_syllables=rep, edited_frames=ed, total_frames=tf,
                                     edited_frame_share=round(ed / max(tf, 1), 4),
                                     seconds=round(time.time() - t0, 1))
        print(f"[{b}] DONE rows {rows} repaired {rep} frames {ed}/{tf} "
              f"({100*ed/max(tf,1):.2f}%) {time.time()-t0:.0f}s", flush=True)
    # gate readings produced by v3_gates.py are merged in by --gate-json
    if os.path.exists(os.path.join(HERE, "v3_final_zh.json")):
        summary["gates_zh"] = json.load(open(os.path.join(HERE, "v3_final_zh.json")))["runs"][0]
        summary["gates_zh_v2_reference"] = json.load(open(os.path.join(HERE, "v3_final_zh.json")))["v2"]
    json.dump(summary, open(os.path.join(DST, "REPAIR_SUMMARY_V3.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in summary.items() if k != "m1_natural_reference"}, indent=1))


def selfcheck(A):
    import torch
    bad, n = [], 0
    for b in BUCKETS:
        sd, dd = os.path.join(SRC, b), os.path.join(DST, b)
        for f in shards_of(sd)[:2]:
            if not os.path.exists(os.path.join(dd, f)):
                continue
            s = torch.load(os.path.join(sd, f), map_location="cpu", mmap=True, weights_only=False)
            d = torch.load(os.path.join(dd, f), map_location="cpu", mmap=True, weights_only=False)
            for i in range(min(10, len(s))):
                n += 1
                a, c = s[i], d[i]
                if len(c["F0"]) != 2 * int(sum(c["pred_dur"])):
                    bad.append((b, f, i, "F0 length"))
                for k in a:
                    if k == "F0":
                        continue
                    if hasattr(a[k], "dtype"):
                        if not (a[k].dtype == c[k].dtype and a[k].shape == c[k].shape and torch.equal(a[k], c[k])):
                            bad.append((b, f, i, f"field {k}"))
                    elif a[k] != c[k]:
                        bad.append((b, f, i, f"field {k}"))
    print(f"SELFCHECK v3 rows={n} -> {'PASS' if not bad else 'FAIL'}")
    for x in bad[:8]:
        print("  FAIL", x)
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
