"""Assemble per-process synthesis output into the canonical corpus layout.

M2 runs 4 synthesizer processes in parallel (the measured optimum on this 10-core M1 Pro:
1 process = 4.4x realtime, 3 = 8.4x, 4 = 11.0x, 8 = 8.3x, so 4x2 threads wins). Each process
writes to its own raw directory, because shard indices are local to a run. This script renames
them into the documented layout

    data/teacher/<bucket>_<voice>/shard_%04d.pt              (list[dict], 500 rows per shard)
    data/teacher/<bucket>_<voice>/shard_%04d.pt.meta.json    (fingerprint + provenance)

with *globally* contiguous shard indices and rewritten meta (shard / start / end / source), so
`train_text.py --data-glob 'data/teacher/*/shard_*.pt'` sees exactly one directory per bucket
(held-out = each bucket's shard_0000 first N rows, one directory per bucket, as documented).

usage:
  merge_teacher_shards.py --raw data/teacher_raw --out data/teacher --dry-run
  merge_teacher_shards.py --raw data/teacher_raw --out data/teacher
Raw directory names must be "<bucket>_<voice>__<part>" (e.g. zh_zf_001__p0, en_af_heart__p1);
parts of the same bucket are concatenated in --order (default: sorted part name).
"""
import argparse, glob, json, os, shutil, sys
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def plan(raw, out, order=None):
    """[(bucket_dir_name, [(src_shard, dst_shard), ...])]"""
    dirs = sorted(d for d in glob.glob(os.path.join(raw, "*")) if os.path.isdir(d))
    if not dirs:
        # already merged (or never synthesized): re-running must not abort an unattended chain
        done = sorted(glob.glob(os.path.join(out, "*", "shard_*.pt")))
        return ("already", done)
    groups = {}
    for d in dirs:
        name = os.path.basename(d)
        # "<target>__<part>" for parallel runs; a bare "<target>" is also accepted (single-run dirs,
        # e.g. the M0 smoke corpus) so the script can be dry-run against anything.
        target, part = name.split("__", 1) if "__" in name else (name, "")
        groups.setdefault(target, []).append((part, d))
    result = []
    for target in sorted(groups):
        parts = groups[target]
        if order:
            key = lambda pd: order.index(pd[0]) if pd[0] in order else 99 + order.index(target) if target in order else 99
            parts.sort(key=key)
        else:
            parts.sort()
        srcs = []
        for part, d in parts:
            srcs += [(p, part) for p in sorted(glob.glob(os.path.join(d, "shard_*.pt")))]
        assert srcs, f"{target}: no shards"
        # RESUME: this script MOVES raw shards into the merged dir, so a merge that was interrupted
        # halfway leaves only the tail in raw/. Numbering from 0 again would then overwrite the
        # already-merged shards with the tail's content (silent data corruption). Continue from the
        # number of shards already present -- moves happen in plan order, so what is left corresponds
        # exactly to indices [have:].
        have = len(glob.glob(os.path.join(out, target, "shard_*.pt")))
        if have:
            print(f"  note: {target} already has {have} merged shard(s); resuming numbering at {have}")
        dsts = []
        for k, (p, part) in enumerate(srcs):
            dsts.append((p, part, os.path.join(out, target, f"shard_{have + k:04d}.pt")))
        result.append((target, dsts, have))
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/teacher_raw")
    ap.add_argument("--out", default="data/teacher")
    ap.add_argument("--order", default="", help="comma priority for parts, e.g. p0,p1")
    ap.add_argument("--dry-run", action="store_true")
    A = ap.parse_args()
    order = [x for x in A.order.split(",") if x] or None
    plan_ = plan(A.raw, A.out, order)
    if isinstance(plan_, tuple) and plan_[0] == "already":
        n = len(plan_[1])
        print(f"nothing to merge: no raw directories under {A.raw}; {n} shard(s) already in {A.out}")
        return
    total_rows = 0
    for target, dsts, have in plan_:
        rows = 0
        # row offset too, so meta start/end stay correct when resuming
        start = 0
        if have:
            last = os.path.join(A.out, target, f"shard_{have - 1:04d}.pt.meta.json")
            try:
                start = int(json.load(open(last, encoding="utf-8"))["end"])
            except Exception:
                print(f"  WARN: {target}: could not read {last}; meta start/end restarts at 0 "
                      f"(the shard files themselves are unaffected)")
        print(f"\n{target}: {len(dsts)} shard(s) -> {os.path.join(A.out, target)}")
        for src, part, dst in dsts:
            n = len(torch.load(src, map_location="cpu"))
            meta_src = src + ".meta.json"
            meta = json.load(open(meta_src, encoding="utf-8")) if os.path.exists(meta_src) else {}
            meta.update({"shard": int(os.path.basename(dst)[6:10]), "start": start, "end": start + n,
                         "n_rows": n, "source_shard": os.path.relpath(src, ROOT),
                         "source_part": part})
            print(f"  {os.path.relpath(src, ROOT):48s} {n:4d} rows -> {os.path.basename(dst)}")
            if not A.dry_run:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                if os.path.exists(src):
                    shutil.move(src, dst)
                elif not os.path.exists(dst):
                    raise SystemExit(f"neither {src} nor {dst} exists -- the raw dir changed under us")
                # re-running after a partial merge must be a no-op, not a crash
                with open(dst + ".meta.json", "w", encoding="utf-8") as f:
                    json.dump(meta, f, indent=1)
                if os.path.exists(meta_src):
                    os.remove(meta_src)
                # an interrupted synthesizer leaves shard_NNNN.pt.partial behind; drop every partial in the
                # source dir (they are by definition incomplete and must never be mistaken for data)
                for leftover in glob.glob(os.path.join(os.path.dirname(src), "*.partial")):
                    os.remove(leftover)
            start += n
            rows += n
        total_rows += rows
        print(f"  = {rows} rows, {start} cumulative")
    print(f"\n{'DRY RUN: ' if A.dry_run else ''}{total_rows} rows in {len(plan_)} bucket(s)")
    if not A.dry_run:
        for d in glob.glob(os.path.join(A.raw, "*")):
            if os.path.isdir(d) and not glob.glob(os.path.join(d, "*")):
                os.rmdir(d)
        if os.path.isdir(A.raw) and not os.listdir(A.raw):
            os.rmdir(A.raw)


if __name__ == "__main__":
    main()
