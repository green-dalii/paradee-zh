#!/usr/bin/env python
"""Build the L2' repaired corpus: data/teacher_tonerep/<bucket>_<voice>/shard_XXXX.pt

Repair = sentence-level F0 re-planning (replan.py; template-as-target + smoothness penalty inside a
+/-win frame window around every tone-3 syllable that the L0 judge does NOT realise as low/dip).
ONLY the `F0` tensor changes.  Every other field (ids, ps, text, pred_dur, N, t_en, audio, voice,
dur, lang, bucket) is copied through untouched; len(F0) == 2*sum(pred_dur) is asserted.

  zh_zf_023 / cs_zf_023 : repaired (wide set, blend-free replan: the recommended v1.2 variant)
  en_af_heart           : untouched, HARDLINKED (zero extra disk) with a copy fallback

Idempotent + resumable: a shard is skipped when both the output shard and its `.repair.json` sidecar
exist (and the sidecar's params match); --force redoes it.

usage:
  python build_repaired_corpus.py --plan                 # what would be written, sizes, ETA
  python build_repaired_corpus.py                        # build (resumable)
  python build_repaired_corpus.py --limit-shards 1       # smoke on one shard per bucket
  python build_repaired_corpus.py --selfcheck            # 20 rows: contracts + byte identity + jumps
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

REPAIR_DIRS = ["zh_zf_023", "cs_zf_023"]
COPY_DIRS = ["en_af_heart"]
SRC = os.path.join(ROOT, "data/teacher")
DST = os.environ.get("CORPUS_DST") or os.path.join(ROOT, "data/teacher_tonerep")
ALGO = dict(name="replan-v2", variant="onset-register repair: every tone-3 whose L0-v2 band != low "
                                  "gets its onset at level 2.05 of the sentence p10..p90, template shape "
                                  "anchored there, left end NOT pinned (3-frame portamento in the "
                                  "previous syllable), 1-frame right taper",
            low_level=2.05, level_step=0.10, iters=4, prev_ramp=3, tail=1,
            judge="L0v2 judge_v2.py (band<2.25 = low)")
F0_ONLY = ("ids", "dur", "pred_dur", "t_en", "N", "audio", "ps", "text", "voice", "lang", "bucket")


def expand_to_2f(f0n, orig2f, edited=None):
    """frame-level repaired contour (length F = sum(pred_dur)) -> the stored [2F] curve.

    The stored F0 is 2 values per 600-sample text frame (an 80 fps curve: the decoder feeds all 2F
    samples to its 300-sample-per-value sine bank, so BOTH interleaved samples carry pitch).  We put
    the repaired value at the even index and keep the original odd/even RATIO at the odd index, so
    (a) every edited frame gets the repaired pitch on both samples, and (b) an untouched frame comes
    out bit-identical in both samples."""
    import numpy as np
    o = orig2f.astype("float64")
    a, b = o[0::2], o[1::2]
    new = o.copy()
    n = min(len(f0n), len(a))
    ratio = np.ones(n)
    ok = (a[:n] > 50) & (b[:n] > 50)
    ratio[ok] = b[:n][ok] / a[:n][ok]
    new[0:2 * n:2] = f0n[:n]
    odd = f0n[:n] * ratio
    if edited is not None:                       # untouched frame -> BOTH stored samples bit-identical
        odd[~edited[:n]] = b[:n][~edited[:n]]
    new[1:2 * n:2] = odd
    return new.astype("float32")


def shards_of(d, limit=0):
    fs = sorted(f for f in os.listdir(d) if f.startswith("shard_") and f.endswith(".pt"))
    return fs[:limit] if limit else fs


def sidecar(out):
    return out + ".repair.json"


def done(out):
    if not (os.path.exists(out) and os.path.exists(sidecar(out))):
        return False
    try:
        j = json.load(open(sidecar(out)))
        a = j.get("algo", {})
        return (a.get("name") == ALGO["name"] and a.get("low_level") == ALGO["low_level"]
                and a.get("prev_ramp") == ALGO["prev_ramp"] and a.get("tail") == ALGO["tail"]
                and a.get("iters") == ALGO["iters"])
    except Exception:
        return False


def plan(args):
    tot = 0
    for b in REPAIR_DIRS + COPY_DIRS:
        fs = shards_of(os.path.join(SRC, b), args.limit_shards)
        sz = sum(os.path.getsize(os.path.join(SRC, b, f)) for f in fs)
        kind = "repair" if b in REPAIR_DIRS else "hardlink/copy"
        print(f"  {b:14s} {len(fs):3d} shards  {sz/2**30:.2f} GiB  [{kind}]")
        tot += 0 if b in COPY_DIRS else sz
    print(f"  -> new bytes on disk ≈ {tot/2**30:.2f} GiB (copy dirs are hardlinked)   free: ", end="")
    st = shutil.disk_usage(ROOT)
    print(f"{st.free/2**30:.1f} GiB")


def build(args):
    import torch
    from replan_v2 import replan_v2
    from tone_judge import Judge, load_templates
    from _tone_common import f0_curve, syllable_table, sentence_ref
    tpl = load_templates(); J = Judge(tpl)
    os.makedirs(DST, exist_ok=True)
    t_all = time.time()
    summary = dict(algo=ALGO, built_at=time.strftime("%Y-%m-%dT%H:%M:%S"), buckets={})
    for b in COPY_DIRS:
        sd, dd = os.path.join(SRC, b), os.path.join(DST, b)
        os.makedirs(dd, exist_ok=True)
        n = 0
        for f in shards_of(sd, args.limit_shards):
            s, o = os.path.join(sd, f), os.path.join(dd, f)
            if os.path.exists(o) and not args.force:
                n += 1; continue
            if args.force and os.path.exists(o):
                os.remove(o)
            try:
                os.link(s, o)                      # hardlink: zero extra disk, bytes identical
            except OSError:
                shutil.copy2(s, o)
            n += 1
        summary["buckets"][b] = dict(kind="hardlink/copy", shards=n)
        print(f"[{b}] {n} shards hardlinked/copied (unchanged)", flush=True)
    for b in REPAIR_DIRS:
        sd, dd = os.path.join(SRC, b), os.path.join(DST, b)
        os.makedirs(dd, exist_ok=True)
        fs = shards_of(sd, args.limit_shards)
        rows = rep_syl = ed_frames = tot_frames = 0
        t0 = time.time()
        for f in fs:
            o = os.path.join(dd, f)
            if done(o) and not args.force:
                j = json.load(open(sidecar(o)))
                rows += j["rows"]; rep_syl += j["repaired_syllables"]
                ed_frames += j["edited_frames"]; tot_frames += j["total_frames"]
                print(f"[{b}] {f} skip (done)", flush=True)
                continue
            data = torch.load(os.path.join(sd, f), map_location="cpu", mmap=True, weights_only=False)
            n_rep = n_ed = n_tot = 0
            out = []
            for r in data:
                f0 = f0_curve(r)
                table = syllable_table(r["ps"], r["pred_dur"])
                n_tot += len(f0)
                if sentence_ref(f0) is not None:
                    f0n, info = replan_v2(f0, table, tpl, ALGO["iters"], ALGO["low_level"],
                                          ALGO["level_step"], True, ALGO["prev_ramp"], ALGO["tail"],
                                          return_info=True)
                    n_rep += (info.get("iters") or [0])[0] if info.get("iters") else 0
                    n_ed += int((abs(f0n - f0) > 1e-3).sum())
                else:
                    f0n = f0
                d = dict(r)                       # shallow copy: every other tensor is shared as-is
                F = int(sum(r["pred_dur"]))
                assert len(f0n) == F and len(r["F0"]) == 2 * F, \
                    f"F0 length contract broken in {b}/{f}: f0n {len(f0n)} F {F} stored {len(r['F0'])}"
                ed = np.abs(f0n - f0) > 1e-6
                d["F0"] = torch.as_tensor(expand_to_2f(f0n, r["F0"].numpy(), ed))
                out.append(d)
            tmp = o + ".tmp"
            torch.save(out, tmp)
            os.replace(tmp, o)
            json.dump(dict(algo=ALGO, source=os.path.join("data/teacher", b, f), rows=len(out),
                           repaired_syllables=n_rep, edited_frames=n_ed, total_frames=n_tot),
                      open(sidecar(o), "w"), indent=1)
            rows += len(out); rep_syl += n_rep; ed_frames += n_ed; tot_frames += n_tot
            el = time.time() - t0
            print(f"[{b}] {f} rows {len(out)} repaired_syl {n_rep} frames {n_ed}/{n_tot} "
                  f"({100*n_ed/max(n_tot,1):.2f} %)  [{el:.0f}s elapsed]", flush=True)
        summary["buckets"][b] = dict(kind="repaired", shards=len(fs), rows=rows,
                                     repaired_syllables=rep_syl, edited_frames=ed_frames,
                                     total_frames=tot_frames,
                                     edited_frame_share=round(ed_frames / max(tot_frames, 1), 4),
                                     seconds=round(time.time() - t0, 1))
        print(f"[{b}] DONE rows {rows}, repaired syllables {rep_syl}, frames {ed_frames}/{tot_frames} "
              f"({100*ed_frames/max(tot_frames,1):.2f} %), {time.time()-t0:.0f}s", flush=True)
    summary["wall_seconds"] = round(time.time() - t_all, 1)
    summary["disk"] = {b: round(sum(os.path.getsize(os.path.join(DST, b, f)) for f in os.listdir(os.path.join(DST, b))) / 2**30, 3)
                       for b in os.listdir(DST) if os.path.isdir(os.path.join(DST, b))}
    json.dump(summary, open(os.path.join(DST, "REPAIR_SUMMARY.json"), "w"), indent=1)
    print(json.dumps(summary, indent=1))
    print("wrote", os.path.join(DST, "REPAIR_SUMMARY.json"))


def selfcheck(args):
    """Three contracts on 20 rows (10 from the first two shards of each repaired bucket):
       1. len(F0) == 2*sum(pred_dur)
       2. every non-F0 field is tensor-equal / scalar-equal to the source
       3. frame-jump p99 does not get worse: judged on the AGGREGATE over the checked rows (a single
          row's p99 is a 1-row estimate and is noisy), with a per-row outlier census reported."""
    import numpy as np, torch
    from _tone_common import f0_curve, syllable_table
    from tone_judge import Judge, load_templates
    J0 = Judge(load_templates()); TPL = load_templates()
    def jumps(x):
        ok = (x[1:] > 50) & (x[:-1] > 50)
        return np.abs(1200 * np.log2(x[1:][ok] / x[:-1][ok])) if ok.sum() >= 2 else np.array([0.0])
    bad, n_rows = [], 0
    agg_s, agg_d = [], []
    row_worse = 0
    for b in REPAIR_DIRS:
        sd, dd = os.path.join(SRC, b), os.path.join(DST, b)
        for f in [x for x in shards_of(sd)[:2] if os.path.exists(os.path.join(dd, x))]:
            src = torch.load(os.path.join(sd, f), map_location="cpu", mmap=True, weights_only=False)
            dst = torch.load(os.path.join(dd, f), map_location="cpu", mmap=True, weights_only=False)
            assert len(src) == len(dst), (b, f)
            for i in range(min(10, len(src))):
                s_, d_ = src[i], dst[i]
                n_rows += 1
                if len(d_["F0"]) != 2 * int(sum(d_["pred_dur"])):
                    bad.append((b, f, i, "F0 length")); continue
                for k in s_:
                    if k == "F0":
                        continue
                    a, c = s_[k], d_[k]
                    if hasattr(a, "dtype"):
                        if not (a.dtype == c.dtype and a.shape == c.shape and torch.equal(a, c)):
                            bad.append((b, f, i, f"field {k} differs"))
                    elif a != c:
                        bad.append((b, f, i, f"field {k} differs"))
                # 4th check (write path): stored even samples == replanned curve; odd samples == source
                # outside edited frames, == f0n*ratio inside them
                from replan_v2 import replan_v2 as _rv2
                f0s_ = f0_curve(s_)
                f0n_, _info = _rv2(f0s_, syllable_table(s_["ps"], s_["pred_dur"]), TPL,
                                   ALGO["iters"], ALGO["low_level"], ALGO["level_step"], True,
                                   ALGO["prev_ramp"], ALGO["tail"], return_info=True)
                ed = np.abs(f0n_ - f0s_) > 1e-6
                o2 = d_["F0"].numpy(); a2 = s_["F0"].numpy()
                if not np.allclose(o2[0::2], f0n_, atol=1e-4, rtol=0):
                    bad.append((b, f, i, "stored even samples != replanned curve"))
                if not np.array_equal(o2[1::2][~ed], a2[1::2][~ed]):
                    bad.append((b, f, i, "odd samples changed on an untouched frame"))
                if int((o2 != a2).sum()) > 2 * int(ed.sum()) + 2:
                    bad.append((b, f, i, f"wrote {int((o2!=a2).sum())} samples for {int(ed.sum())} edited frames"))
                js, jd = jumps(f0_curve(s_)), jumps(f0_curve(d_))
                agg_s.append(js); agg_d.append(jd)
                if np.percentile(jd, 99) > np.percentile(js, 99) * 1.25 + 1e-6:
                    row_worse += 1
    ps = float(np.percentile(np.concatenate(agg_s), 99)); pd = float(np.percentile(np.concatenate(agg_d), 99))
    ok_jump = pd <= ps * 1.02 + 1e-6
    if not ok_jump:
        bad.append(("aggregate", "", "", f"frame-jump p99 {ps:.0f} -> {pd:.0f}"))
    ok = not bad
    print(f"SELFCHECK rows={n_rows}")
    print(f"  1. F0 length == 2*sum(pred_dur): {'PASS' if not any('F0 length' in x[3] for x in bad) else 'FAIL'}")
    print(f"  2. non-F0 fields identical    : {'PASS' if not any('differs' in x[3] for x in bad) else 'FAIL'}")
    print(f"  4. write path (even=replan, odd=src outside edits): "
          f"{'PASS' if not any('samples' in x[3] or 'even' in x[3] for x in bad) else 'FAIL'}")
    print(f"  3. frame-jump p99 aggregate   : {ps:.0f} -> {pd:.0f} cent  "
          f"({'PASS' if ok_jump else 'FAIL'}; per-row >25 % worse: {row_worse}/{n_rows} rows, reported not fatal)")
    print("RESULT", "PASS" if ok else "FAIL")
    for x in bad[:10]:
        print("  FAIL", x)
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("--limit-shards", type=int, default=0)
    ap.add_argument("--force", action="store_true")
    A = ap.parse_args()
    if A.plan:
        plan(A); return
    if A.selfcheck:
        raise SystemExit(selfcheck(A))
    build(A)


if __name__ == "__main__":
    main()
