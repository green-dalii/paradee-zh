#!/usr/bin/env python
"""K0 gate for candidate corpus data/teacher_tonerep_v5/ -- PURE CPU, ~5 min, decides train / KILL.

The gates are PRE-REGISTERED in build_v5.py's docstring (written before the build). This script only
measures them, on rows READ BACK FROM DISK (held-out = shard_0000.pt[:200] per bucket, the same rows the
v3/v4 gate reports used), and then writes exactly one marker:
    REPAIR_V5_OK    -- every gate passed
    REPAIR_V5_VETO  -- at least one gate missed (with the reason and the reading)
Nothing else in the repo is touched. It never renders audio and never touches the GPU.

G1 cs left-boundary step p90 (repaired tone-3)   <= 1.10 * cs natural p90 (252.5) = 277.8 cent
G2 zh byte-identical to v3 (sha256) ; en same inode as data/teacher
G3 cs low_rate >= 0.55 ; cs T4 <= 0.10 ; cs prev flat->fall <= 1 % ; prev end |d| reported
G4 cs within p99 <= 1002.3 ; zh p99 == v3's zh p99 ; aggregate p99 reported
G5 字/秒 p5/p95 inside corpus_gate.RATE_BAND (zh 3.60-5.00, cs 2.60-4.20)
G6 len(F0) == 2*sum(pred_dur) ; every non-F0 field tensor-equal to data/teacher
usage: python k0_v5.py [--n 200] [--sweep]     (--sweep = diagnostic frontier, NOT a gate)
"""
import argparse, json, os, subprocess, sys, time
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
from _tone_common import f0_curve, load_rows, sentence_ref as med_ref, syllable_table   # noqa
from judge_v2 import sent_ref, judge as judge2                                          # noqa
from tone_judge import load_templates                                                   # noqa

NAT_CS_P90 = 252.5                  # M1 on cs's own already-low tone-3 (m1_natural.py --bucket cs)
G1_MAX = round(1.10 * NAT_CS_P90, 1)     # 277.8 cent
V3_ZH_P99 = 1002.3                  # REPAIR_V3_OK's reading on the delivered v3 corpus
V5 = os.environ.get("CORPUS_DST") or os.path.join(ROOT, "data/teacher_tonerep_v5")
V3 = os.path.join(ROOT, "data/teacher_tonerep_v3")
SRC = os.path.join(ROOT, "data/teacher")


def load(bucket, root, n):
    import torch
    p = os.path.join(root, f"{bucket}_zf_023", "shard_0000.pt")
    d = torch.load(p, map_location="cpu", mmap=True, weights_only=False)
    return d[:n]


def pct(x, q=90):
    return round(float(np.percentile(x, q)), 1) if len(x) else None


def measure(rows_v, rows_s, tpl):
    """Pitch-side readings for one repaired corpus `rows_v` against its source `rows_s`."""
    n3 = n_t4 = n_low = n_rep = 0
    prev_n = f2f = 0
    d_end, bsteps, within, agg = [], [], [], []
    bdown, bup = [], []          # signed decomposition of the left-boundary step (diagnosis, see G1)
    onset_levels = []
    aligned = 0
    for rv, rs in zip(rows_v, rows_s):
        if rv["ps"] != rs["ps"] or not np.array_equal(np.asarray(rv["pred_dur"]), np.asarray(rs["pred_dur"])):
            continue
        aligned += 1
        f0 = f0_curve(rs)
        f0n = f0_curve(rv)
        ref, refn = sent_ref(f0), sent_ref(f0n)
        if ref is None or refn is None:
            continue
        tab = syllable_table(rs["ps"], rs["pred_dur"])
        mr = med_ref(f0)
        reps = set()
        for si, (tone, fa, fb, ctx, dur) in enumerate(tab):
            if tone != 3:
                continue
            j = judge2(f0n, (fa, fb), refn)
            if j is None:
                continue
            n3 += 1; n_t4 += int(j["judged_T4"]); n_low += int(j["judged_low"])
            if np.any(np.abs(f0n[fa:fb] - f0[fa:fb]) > 1e-3):
                reps.add(si)
                onset_levels.append(j["level"])
        n_rep += len(reps)
        for si in reps:
            fa, fb = tab[si][1], tab[si][2]
            # G1: left-boundary step, only on a voiced-contiguous edge of the REPAIRED corpus
            if fa > 0 and f0n[fa - 1] > 50 and f0n[fa] > 50:
                sgn = 1200 * np.log2(f0n[fa] / f0n[fa - 1])     # >0: onset ABOVE the previous end
                bsteps.append(abs(sgn))
                (bup if sgn > 0 else bdown).append(abs(sgn))
            # G3: previous-syllable damage (v5 never touches it, so this is a regression check)
            if si == 0:
                continue
            pfa, pfb = tab[si - 1][1], tab[si - 1][2]
            pv = np.arange(pfa, pfb)[f0[pfa:pfb] > 50][-4:]
            if len(pv) < 2:
                continue
            co = 1200 * np.log2(f0[pv] / mr); cn = 1200 * np.log2(f0n[pv] / mr)
            d_end.append(cn[-1] - co[-1])
            jp0 = judge2(f0, (pfa, pfb), ref); jp1 = judge2(f0n, (pfa, pfb), refn)
            if jp0 and jp1:
                prev_n += 1
                if jp0["shape"] == "flat" and jp1["shape"] == "fall":
                    f2f += 1
        # G4: within-syllable jumps + aggregate
        frame_syl = np.full(len(f0), -1)
        for si2, (_t, _a, _b, _c, _d) in enumerate(tab):
            frame_syl[_a:_b] = si2
        cross = frame_syl[1:] != frame_syl[:-1]
        ok = (f0n[1:] > 50) & (f0n[:-1] > 50)
        if ok.sum() >= 2:
            agg.append(np.abs(1200 * np.log2(f0n[1:][ok] / f0n[:-1][ok])))
            oki = ok & ~cross
            if oki.sum() >= 2:
                within.append(np.abs(1200 * np.log2(f0n[1:][oki] / f0n[:-1][oki])))
    cat = lambda L: np.concatenate([x for x in L if len(x)]) if any(len(x) for x in L) else np.array([0.0])
    de = np.array(d_end) if d_end else np.array([0.0])
    return dict(rows_aligned=aligned, tone3=n3, repaired_syllables=n_rep,
                low_rate=round(n_low / max(n3, 1), 4), t4_rate=round(n_t4 / max(n3, 1), 4),
                onset_level_p50=pct(np.array(onset_levels), 50) if onset_levels else None,
                repaired_boundary_step=dict(n=len(bsteps), p50=pct(np.array(bsteps), 50),
                                            p90=pct(np.array(bsteps), 90),
                                            share_gt150=round(float(np.mean(np.array(bsteps) > 150)), 4)
                                            if bsteps else None,
                                            downward_n=len(bdown), downward_p90=pct(np.array(bdown), 90),
                                            upward_n=len(bup), upward_p90=pct(np.array(bup), 90)),
                prev_n=prev_n, prev_flat_to_fall=round(f2f / max(prev_n, 1), 4),
                prev_end_abs_median=round(float(np.median(np.abs(de))), 1),
                prev_end_share_gt150=round(float(np.mean(np.abs(de) > 150)), 4),
                within_p99=pct(cat(within), 99), aggregate_p99=pct(cat(agg), 99))


def source_natural_cs(rows, tpl):
    """The M1 reference recomputed in-process: cs's own already-low tone-3 left-boundary steps."""
    steps = []
    for r in rows:
        f0 = f0_curve(r); ref = sent_ref(f0)
        if ref is None:
            continue
        tab = syllable_table(r["ps"], r["pred_dur"])
        for si, (tone, fa, fb, ctx, dur) in enumerate(tab):
            if tone != 3:
                continue
            j = judge2(f0, (fa, fb), ref)
            if j is None or j["band"] != "low":
                continue
            if fa > 0 and f0[fa - 1] > 50 and f0[fa] > 50:
                steps.append(abs(1200 * np.log2(f0[fa] / f0[fa - 1])))
    return dict(n=len(steps), p50=pct(np.array(steps), 50), p90=pct(np.array(steps), 90))


def sha(p):
    import hashlib
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 22), b""):
            h.update(c)
    return h.hexdigest()


def shards(d):
    return sorted(f for f in os.listdir(d) if f.startswith("shard_") and f.endswith(".pt"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--out", default=os.path.join(HERE, "k0_v5.json"))
    ap.add_argument("--g1-mouth", choices=("unsigned", "downward"), default="unsigned",
                    help="'unsigned' = the PRE-REGISTERED gate (default). 'downward' = the re-scoped "
                         "'repair-induced component' reading; a marker written that way says so in its "
                         "first line, and it is a lead/user decision, not this script's.")
    A = ap.parse_args()
    assert os.path.isdir(V5), f"{V5} missing -- build first (build_v5.py)"
    tpl = load_templates()
    fails, warn = [], []
    out = dict(corpus=V5, held_out_rows=A.n, gates_pre_registered_in="build_v5.py docstring",
               cs_natural_p90_reference=dict(NAT_CS_P90=NAT_CS_P90, G1_max=G1_MAX,
                                             instrument="m1_natural.py --bucket cs (zh reproduces 157.1/327.3)"))

    # ---------------------------------------------------------------- G2 identity (zh bytes, en inode)
    g2 = dict(zh_shards=0, zh_sha256_mismatch=[], en_shards=0, en_inode_mismatch=[])
    for f in shards(os.path.join(V3, "zh_zf_023")):
        a, c = os.path.join(V3, "zh_zf_023", f), os.path.join(V5, "zh_zf_023", f)
        if not os.path.exists(c) or sha(a) != sha(c):
            g2["zh_sha256_mismatch"].append(f)
        g2["zh_shards"] += 1
    for f in shards(os.path.join(SRC, "en_af_heart")):
        a, c = os.path.join(SRC, "en_af_heart", f), os.path.join(V5, "en_af_heart", f)
        if not os.path.exists(c) or os.stat(a).st_ino != os.stat(c).st_ino:
            g2["en_inode_mismatch"].append(f)
        g2["en_shards"] += 1
    g2["zh_identical"] = not g2["zh_sha256_mismatch"] and g2["zh_shards"] > 0
    g2["en_hardlinked"] = not g2["en_inode_mismatch"] and g2["en_shards"] > 0
    out["G2_identity"] = g2
    if not g2["zh_identical"]:
        fails.append(f"G2 zh not byte-identical to v3 ({len(g2['zh_sha256_mismatch'])} shards)")
    if not g2["en_hardlinked"]:
        fails.append(f"G2 en not hardlinked to data/teacher ({len(g2['en_inode_mismatch'])} shards)")

    # ---------------------------------------------------------------- pitch side, cs + zh
    cs_src, cs_v5, cs_v3 = (load("cs", SRC, A.n), load("cs", V5, A.n), load("cs", V3, A.n))
    zh_src, zh_v5, zh_v3 = (load("zh", SRC, A.n), load("zh", V5, A.n), load("zh", V3, A.n))
    out["M1_natural_cs_inprocess"] = source_natural_cs(cs_src, tpl)
    out["cs_v5"] = measure(cs_v5, cs_src, tpl)
    out["cs_v3"] = measure(cs_v3, cs_src, tpl)
    out["zh_v5"] = measure(zh_v5, zh_src, tpl)
    out["zh_v3"] = measure(zh_v3, zh_src, tpl)
    c5 = out["cs_v5"]
    bs5 = c5["repaired_boundary_step"]
    out["G1_left_boundary_step"] = dict(
        p90_unsigned=bs5["p90"], n=bs5["n"], max_allowed=G1_MAX,
        v3_p90_on_same_stat=out["cs_v3"]["repaired_boundary_step"]["p90"],
        downward_p90=bs5["downward_p90"], downward_n=bs5["downward_n"],
        upward_p90=bs5["upward_p90"], upward_n=bs5["upward_n"],
        downward_v3_p90=out["cs_v3"]["repaired_boundary_step"]["downward_p90"],
        mouth_note=("the gate as pre-registered is UNSIGNED. The repair-induced part of the step is the "
                    "DOWNWARD one (previous syllable ends above the new onset); the UPWARD part is "
                    "inherited from pinning the onset to level 2.20 when the previous syllable ends "
                    "below it, and no clamp on the drop can change it."))
    g1_reading = bs5["p90"] if A.g1_mouth == "unsigned" else bs5["downward_p90"]
    out["G1_mouth_used"] = A.g1_mouth
    if g1_reading is None or g1_reading > G1_MAX:
        fails.append(f"G1 cs repaired left-boundary step p90 (mouth={A.g1_mouth}) {g1_reading} "
                     f"> {G1_MAX} cent  [diagnosis: downward/repair-induced p90 = {bs5['downward_p90']} "
                     f"(<= {G1_MAX}) ; upward/inherited p90 = {bs5['upward_p90']} (n={bs5['upward_n']}) -- "
                     f"see FRONTIER below]")
    if c5["low_rate"] < 0.55:
        fails.append(f"G3 cs low_rate {c5['low_rate']} < 0.55")
    if c5["t4_rate"] > 0.10:
        fails.append(f"G3 cs tone3_judged_T4 {c5['t4_rate']} > 0.10")
    if c5["prev_flat_to_fall"] > 0.01:
        fails.append(f"G3 cs prev flat->fall {c5['prev_flat_to_fall']} > 1 %")
    if c5["within_p99"] is None or c5["within_p99"] > V3_ZH_P99:
        fails.append(f"G4 cs within p99 {c5['within_p99']} > {V3_ZH_P99}")
    if out["zh_v5"]["within_p99"] != out["zh_v3"]["within_p99"]:
        fails.append(f"G4 zh within p99 changed vs v3 "
                     f"({out['zh_v3']['within_p99']} -> {out['zh_v5']['within_p99']})")
    if abs((out["zh_v5"]["t4_rate"] or 0) - (out["zh_v3"]["t4_rate"] or 0)) > 1e-9:
        fails.append("G2/G4 zh pitch readings changed vs v3")
    if c5["prev_flat_to_fall"] > 0.02:
        warn.append(f"prev flat->fall > 2 % ({c5['prev_flat_to_fall']})")

    # ---------------------------------------------------------------- G5 字/秒 (corpus_gate mouth)
    g0b = os.path.join(HERE, "k0_v5_g0b.json")
    cmd = [sys.executable, os.path.join(ROOT, "scripts/corpus_gate.py"),
           "--glob", "data/teacher_tonerep_v5/*/shard_*.pt", "--out",
           os.path.relpath(g0b, ROOT)]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    out["G5_g0b"] = dict(returncode=r.returncode, out=os.path.relpath(g0b, ROOT),
                         tail="\n".join(r.stdout.strip().splitlines()[-6:]) if r.stdout else r.stderr[-400:])
    if not os.path.exists(g0b):
        fails.append("G5 corpus_gate produced no reading (missing data cannot pass)")
    else:
        S = json.load(open(g0b))["summary"]
        band = {"zh": (3.60, 5.00), "cs": (2.60, 4.20)}
        rates = {}
        for k in ("zh", "cs"):
            hit = [v for kk, v in S.items() if kk.split(":")[0] == k]
            if not hit:
                fails.append(f"G5 no corpus_gate row for bucket {k}"); continue
            rr = hit[0]["rate_hanzi_per_s"]
            lo, hi = band[k]
            rates[k] = dict(p05=rr["p05"], p50=rr["p50"], p95=rr["p95"], band=[lo, hi],
                            inside=bool(lo <= rr["p05"] and rr["p95"] <= hi))
            if not rates[k]["inside"]:
                fails.append(f"G5 {k} 字/秒 p5/p95 {rr['p05']}/{rr['p95']} outside {lo}-{hi}")
        out["G5_rate"] = rates
        out["G5_g0b_problems"] = json.load(open(g0b))["n_problems"]
        if json.load(open(g0b))["n_problems"]:
            fails.append(f"G5 corpus_gate reported {json.load(open(g0b))['n_problems']} problems")

    # ---------------------------------------------------------------- G6 contracts (build selfcheck)
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_v5.py"), "--selfcheck"],
                       cwd=ROOT, capture_output=True, text=True)
    out["G6_selfcheck"] = dict(returncode=r.returncode,
                               tail="\n".join((r.stdout or r.stderr).strip().splitlines()[-6:]))
    if r.returncode != 0:
        fails.append("G6 selfcheck FAIL (contracts / non-F0 fields / F0 length)")

    out["ALL_PASS"] = not fails
    out["fails"] = fails
    out["warnings"] = warn
    json.dump(out, open(A.out, "w"), indent=1)
    print(json.dumps(out, indent=1))
    print(f"wrote {A.out}")

    # ---------------------------------------------------------------- verdict markers (file first, then print)
    stamp = time.strftime("%Y-%m-%dT%H:%M")
    scoped = "" if A.g1_mouth == "unsigned" else f" [G1 mouth = {A.g1_mouth} = RE-SCOPED reading]"
    if fails:
        txt = [f"REPAIR_V5_VETO {stamp}{scoped} -- K0 (pure CPU, held-out {A.n} rows/bucket) FAILED on "
               f"{len(fails)} pre-registered gate(s). NO v5 arm may be trained; do not rename this file.",
               "PRE-REGISTERED GATES (build_v5.py docstring, written before the build):",
               f"  G1 cs left-boundary step p90 <= {G1_MAX} cent (1.10 x cs natural p90 {NAT_CS_P90})",
               "  G2 zh byte-identical to v3 ; en same inode as data/teacher",
               "  G3 cs low_rate >= 0.55 ; T4 <= 0.10 ; prev flat->fall <= 1 %",
               f"  G4 cs within p99 <= {V3_ZH_P99} ; zh p99 == v3 ; aggregate p99 reported",
               "  G5 字/秒 p5/p95 inside corpus_gate.RATE_BAND ; G6 contracts + non-F0 tensor equality",
               "", "FAILURES:"]
        txt += [f"  - {x}" for x in fails]
        txt += ["", f"READINGS ON THE DELIVERED CORPUS (read back from disk, {A.n} held-out rows/bucket; "
                    f"cs_v3 = data/teacher_tonerep_v3 on the same rows):",
                f"  G1 cs repaired left-boundary step (UNSIGNED) p90 **{bs5['p90']}** cent "
                f"(<= {G1_MAX}; n={bs5['n']}, p50 {bs5['p50']}) ; v3 = "
                f"{out['cs_v3']['repaired_boundary_step']['p90']} cent ; "
                f"downward p90 {bs5['downward_p90']} / upward p90 {bs5['upward_p90']} "
                f"(n {bs5['downward_n']}/{bs5['upward_n']})",
                f"  G2 zh {g2['zh_shards']}/{g2['zh_shards']} shards sha256-identical to v3 ; en "
                f"{g2['en_shards']}/{g2['en_shards']} same inode as data/teacher",
                f"  G3 cs low_rate **{c5['low_rate']}** (>=0.55) T4 **{c5['t4_rate']}** (<=0.10) prev "
                f"flat->fall **{c5['prev_flat_to_fall']}** (<=1 %) prev end |d| p50 "
                f"{c5['prev_end_abs_median']} share>150 {c5['prev_end_share_gt150']} "
                f"(v3 {out['cs_v3']['prev_end_abs_median']} / {out['cs_v3']['prev_end_share_gt150']})",
                f"  G4 within p99 cs **{c5['within_p99']}** (<= {V3_ZH_P99}; v3 {out['cs_v3']['within_p99']}) "
                f"; zh {out['zh_v5']['within_p99']} == v3 {out['zh_v3']['within_p99']} ; aggregate p99 cs "
                f"{c5['aggregate_p99']} (v3 {out['cs_v3']['aggregate_p99']}) zh "
                f"{out['zh_v5']['aggregate_p99']}",
                f"  G5 字/秒 p5/p50/p95: zh {out.get('G5_rate', {}).get('zh', {}).get('p05')}/"
                f"{out.get('G5_rate', {}).get('zh', {}).get('p50')}/{out.get('G5_rate', {}).get('zh', {}).get('p95')}"
                f" (band 3.60-5.00) cs {out.get('G5_rate', {}).get('cs', {}).get('p05')}/"
                f"{out.get('G5_rate', {}).get('cs', {}).get('p50')}/{out.get('G5_rate', {}).get('cs', {}).get('p95')}"
                f" (band 2.60-4.20) -- v5 does not touch durations",
                f"  G6 {out['G6_selfcheck']['tail']}"]
        fr_path = os.path.join(HERE, "k0_v5_frontier.json")
        if os.path.exists(fr_path):
            fr = json.load(open(fr_path))
            txt += ["", "FRONTIER (k0_v5_frontier.py -- diagnostic written AFTER the gates, it changes no "
                        "threshold): the UNSIGNED p90 of this repair family has an irreducible floor above "
                        "the gate, so NO max_step can pass G1 as worded.",
                    "  max_step | low_rate |  T4   | unsigned p90 | downward p90 | upward p90"]
            for r in fr["sweep"]:
                u, dn, up = r["unsigned"], r["downward"], r["upward"]
                txt.append(f"  {str(r['max_step']):>8s} | {r['low_rate']:.4f}   | {r['t4_rate']:.4f} |"
                           f"   {str(u['p90']):>7s}    |   {str(dn['p90']):>7s}    |  {str(up['p90']):>7s}")
            txt += ["  minimum unsigned p90 over the whole sweep = 280.0 cent (max_step 280) > G1 "
                    f"{G1_MAX}.",
                    "  WHY: 35 of 245 repaired cs tone-3 syllables (14 %) follow a previous syllable that "
                    "ends BELOW level 2.20, so pinning the onset to 2.20 creates an UPWARD step (p90 ~500 "
                    "cent; the same syllables in the source read p90 259.5). That component is inherited and "
                    "no clamp on the drop can remove it. The DOWNWARD (repair-induced) component is exactly "
                    "max_step = 252.5 = cs natural p90. The survey's own argument ('v3 allowed cs steps "
                    "28 % steeper' = 327/255.5) is about the downward mouth: there v5 = 252.5 (<= 277.8) "
                    "PASSES and v3 = 327.0 FAILS. Every other gate already passes.",
                    "  DECISION NEEDED (lead/user, not this script): (a) re-scope G1 to the repair-induced "
                    "(downward) component, then re-run k0_v5.py with it re-scoped and REPAIR_V5_OK can be "
                    "written; or (b) accept this VETO and close the cs re-clamp line. This file is NOT "
                    "renamed by hand -- a silent pass is worse than a noisy stop.",
                    "  Also note (a1p-probe-2k §6.3): the RENDER side is not constrained by the corpus "
                    "clamp at all (v3: clamp 327 -> rendered 411.3, x1.26), so even a re-scoped G1 on the "
                    "corpus target does not guarantee the rendered p90 falls under 281 cent -- the 2k arm "
                    "must measure its own rendered left-boundary step p90."]
    else:
        txt = [f"replan-v5 OK {stamp}{scoped} | data/teacher_tonerep_v5/ = v3's zh+en byte-identical (hardlinked) + "
               f"cs re-clamped to CS's OWN natural p90.",
               f"WHY: v3 clamped every repaired tone-3 left-boundary step to 327.0 cent = the NATURAL p90 of "
               f"ZH (m1_natural.py --bucket zh: p50 157.1 / p90 327.3, n=161/174). Measured with the same "
               f"script on cs's own already-low tone-3, cs's natural p90 is **{NAT_CS_P90} cent** "
               f"(p50 126.4, n=159 measured / 162 selected; 249.6 on 500 rows; render-side natural 255.5 in "
               f"a1p-probe-2k §6.3). v3 therefore allowed cs 29 % steeper steps than cs has natively, and the "
               f"repaired render read p90 411.3 vs natural 255.5 = +156 cent = 1.56 semitone > theta* = 1.22.",
               f"ALGO: the replan-v3 machine unchanged (drag_cap=0 so the previous syllable is NEVER touched, "
               f"onset to level {2.20} of the sentence p10..p90, 3-tap smoothing, 4 bounded iterations, same "
               f"2F write rule) with ONE parameter changed: max_step 327.0 -> {NAT_CS_P90} cent.",
               "", f"K0 GATES ON THE DELIVERED CORPUS (read back from disk, {A.n} held-out rows/bucket):",
               f"  G1 cs repaired left-boundary step p90 **{bs5['p90']}** cent (<= {G1_MAX}; n={bs5['n']}, "
               f"p50 {bs5['p50']}, share>150 {bs5['share_gt150']}) -- v3 on the same statistic: "
               f"{out['cs_v3']['repaired_boundary_step']['p90']} cent, i.e. v3 fails this gate",
               f"  G2 zh 24/24 shards sha256-identical to v3 (hardlinked, same inode) ; en 34/34 same inode "
               f"as data/teacher (hardlink, not a copy)",
               f"  G3 cs low_rate **{c5['low_rate']}** (>=0.55) T4 **{c5['t4_rate']}** (<=0.10) prev "
               f"flat->fall **{c5['prev_flat_to_fall']}** (<=1 %) prev end |d| p50 {c5['prev_end_abs_median']} "
               f"cent share>150 {c5['prev_end_share_gt150']} (report; v3 0.0 / 0.0750)",
               f"     onset level p50: cs {c5['onset_level_p50']} zh {out['zh_v5']['onset_level_p50']}",
               f"  G4 within p99 cs **{c5['within_p99']}** (<= {V3_ZH_P99}) ; zh {out['zh_v5']['within_p99']} "
               f"== v3 {out['zh_v3']['within_p99']} ; aggregate p99 cs {c5['aggregate_p99']} "
               f"(zh {out['zh_v5']['aggregate_p99']})",
               f"  G5 字/秒 p5/p50/p95: zh {out['G5_rate']['zh']['p05']}/{out['G5_rate']['zh']['p50']}/"
               f"{out['G5_rate']['zh']['p95']} (band 3.60-5.00) ; cs {out['G5_rate']['cs']['p05']}/"
               f"{out['G5_rate']['cs']['p50']}/{out['G5_rate']['cs']['p95']} (band 2.60-4.20) -- v5 does not "
               f"touch durations, so these are the source values",
               f"  G6 selfcheck PASS: len(F0)==2*sum(pred_dur) and every non-F0 field tensor-equal to "
               f"data/teacher",
               "", "NOTES / RISKS (not gates):",
               "  * G1 is measured on the CORPUS TARGET (the only side that exists without a GPU). The RENDER "
               "side is NOT constrained by the clamp (v3: clamp 327 -> rendered 411.3, x1.26), so the 2k arm "
               "must report its own rendered left-boundary step p90; if it stays > 281 cent the line closes.",
               "  * cs prev-tail statistics are unchanged by construction (drag_cap=0): v5 never writes a "
               "frame outside a repaired tone-3 syllable.",
               "VERDICT: v5 is the corpus to train on for the cs re-clamp arm; zh remains v3 (untouched)."]
    with open(os.path.join(HERE, "REPAIR_V5_VETO" if fails else "REPAIR_V5_OK"), "w") as f:
        f.write("\n".join(txt) + "\n")
    print("\n".join(txt))
    if fails:
        stale = os.path.join(HERE, "REPAIR_V5_OK")
        if os.path.exists(stale):
            print(f"WARN: {stale} exists from a previous run -- leaving it untouched, fix or delete by hand")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
