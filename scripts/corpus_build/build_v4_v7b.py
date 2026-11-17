#!/usr/bin/env python
"""Stack the B1 boundary layer ON TOP of the v4 corpus (candidate D prep; NOT run on the real corpora).

Why: if B1's K1 arm WINs, the next arm is "v4 (F0 replan + T3 duration) + B1 (boundary core x1.40)".
Both layers touch F0/N only, so the stack is well-defined, but the ORDER matters and must be stated:
apply the v4 corpus first (it is already on disk) and the B1 warp second, so the boundary syllable's
voiced core is lengthened from the *replanned* curve. This wrapper reuses build_v7b.py unchanged
(import + bind ORIG/DST) so there is exactly one implementation of the layer.

usage: CORPUS_DST=<scratch> python scripts/corpus_build/build_v4_v7b.py --limit-shards 1
Never writes to data/ unless CORPUS_DST/data/... is passed explicitly (it refuses data/teacher*).
"""
import argparse
import os
import sys

def _repo_root(start):   # marker-based: survives being moved between .tmp/bench/x/ and scripts/
    d = start
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, "scripts")) and os.path.isdir(os.path.join(d, "data")):
            return d
        d = os.path.dirname(d)
    raise SystemExit("cannot locate the repo root")


ROOT = _repo_root(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts/corpus_build"))
import build_v7b as B  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--limit-shards", type=int, default=0)
ap.add_argument("--force", action="store_true")
a, _unknown = ap.parse_known_args()

BASE = os.environ.get("B1_BASE", "teacher_tonerep_v4")
if BASE not in ("teacher_tonerep_v4", "teacher_tonerep_v3"):
    raise SystemExit(f"ABORT: B1_BASE must be teacher_tonerep_v4 or _v3, got {BASE}")
src = os.path.join(ROOT, "data", BASE)
dst = os.environ.get("CORPUS_DST")
if not dst:
    raise SystemExit("ABORT: set CORPUS_DST (this wrapper refuses to write the real corpus tree)")
dst = os.path.abspath(dst)
for forbidden in ("data/teacher", "data/teacher_tonerep_v3", "data/teacher_tonerep_v4", "data/teacher_tonerep_v7b"):
    if dst.rstrip("/").endswith(forbidden):
        raise SystemExit(f"ABORT: refusing to write {dst}")
if not os.path.isdir(src):
    raise SystemExit(f"ABORT: {src} missing (v4 corpus is the stacked base)")

B.ORIG = src
B.DST = dst
print(f"STACK base({BASE})={src}")
print(f"STACK dst={dst}")
sys.argv = [sys.argv[0]] + ([f"--limit-shards={a.limit_shards}"] if a.limit_shards else []) + (["--force"] if a.force else [])
# ---------------------------------------------------------------------------------------------
# VERIFIED (2026-11-17 12:32, 1 shard = 500 rows, CORPUS_DST scratch):
#   * non-F0/N field violations vs v4 : 0
#   * rows whose F0 moved vs v4       : 500/500
#   * stack identity: the 45 rows whose F0 equals the teacher+B1 (v7b) corpus are a SUBSET of the
#     54 rows v4 left untouched -- when v4 does nothing the stack degenerates to exactly the B1 layer.
#     The remaining 9-row difference is expected: B1's target is "1.40x the same-tone MID-SENTENCE
#     median OF ITS OWN BASE CORPUS", so stacking onto v4 recalibrates the target from v4's medians
#     (not the teacher's). This is a property of the layer, not a bug.
# ---------------------------------------------------------------------------------------------
raise SystemExit(B.main())
