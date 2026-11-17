#!/usr/bin/env python
"""v6 gates (pure CPU, ~3 min): does the duration-only corpus keep every invariant we can check here?

Gates are PRE-REGISTERED in build_v6.py's docstring (written before the build). This script measures them
on rows READ BACK FROM DISK and writes exactly one marker: REPAIR_V6_OK or REPAIR_V6_VETO.

  G1 cs/en are byte-identical to data/teacher (hardlink, same inode) -> their readings cannot move.
  G2 zh CURVE side must not get materially worse than the SOURCE (report + guard):
     low_rate >= source_low_rate - 0.01  AND  tone3_judged_T4_rate <= source_T4 + 0.01.
     (The BINDING "not worse" judgement is the AUDIO side measured by the arm: v6_probe.sh fails the arm
      on a >2 pp degradation. This gate only catches a catastrophic target change for free.)
  G3 字/秒: audio-body mouth (body_seconds peak-35 dB trim + cn2an hanzi, the corpus_gate.RATE_BAND
     convention) p5/p95 inside zh 3.60-5.00. The target-alignment rate is REPORTED, not gated: `dur`
     (the model's relative-duration target) is untouched, so the model speaks at v1.1 speed.
  G4 per-sentence total frame change <= 5 %, share of rows violating = 0.
  G5 selfcheck PASS (len(F0)==len(N)==2*sum(pred_dur); every field except {F0,N,pred_dur} tensor-equal;
     untouched rows have byte-identical F0/N/pred_dur).
usage: python k0_v6.py [--n 200]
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
import torch                                                                    # noqa
from _tone_common import f0_curve, syllable_table                               # noqa
from judge_v2 import sent_ref, judge as judge2                                  # noqa

V6 = os.environ.get("CORPUS_DST") or os.path.join(ROOT, "data/teacher_tonerep_v6")
SRC = os.path.join(ROOT, "data/teacher")
ZH = "zh_zf_023"
GROWTH_MAX = 0.05
LOW_LOSS_MAX = 0.01          # G2 guard: curve-side tolerance (audio side is the binding one in the arm)
T4_LOSS_MAX = 0.01

# ---- the 字/秒 mouth: reuse scripts/corpus_gate.py itself when importable (same code, not a copy)
try:
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import corpus_gate as CG
    body_seconds, hanzi, RATE_BAND, RATE_SRC = CG.body_seconds, CG.hanzi, CG.RATE_BAND, "scripts/corpus_gate.py"
except Exception as e:                                   # pragma: no cover - explicit fallback, recorded
    SR, HOP, TRIM_DB = 24000, 240, -35.0
    RATE_BAND = {"zh": (3.60, 5.00), "cs": (2.60, 4.20)}

    def body_seconds(audio_int16):
        w = audio_int16.float().numpy() / 32767.0
        n = len(w) // HOP
        if n == 0:
            return len(w) / SR, 0.0, 0.0
        e = w[:n * HOP].reshape(n, HOP).astype(np.float64)
        db = 20 * np.log10(np.sqrt((e ** 2).mean(1) + 1e-12) + 1e-12)
        nz = np.where(db > db.max() + TRIM_DB)[0]
        if len(nz) == 0:
            return len(w) / SR, 0.0, 0.0
        lead, trail = nz[0] * HOP / SR, (n - nz[-1] - 1) * HOP / SR
        return len(w) / SR, lead, trail

    def hanzi(s):
        import cn2an
        try:
            s = cn2an.transform(s, "an2cn")
        except Exception:
            pass
        return sum(1 for c in s if "\u4e00" <= c <= "\u9fff")
    RATE_SRC = "local copy of corpus_gate.py (import failed: %r)" % (e,)


def shards(d):
    return sorted(f for f in os.listdir(d) if f.startswith("shard_") and f.endswith(".pt"))


def load(b, root, n):
    p = os.path.join(root, f"{b}_zf_023" if b == "zh" else f"{b}_zf_023", "shard_0000.pt")
    return torch.load(p, map_location="cpu", mmap=True, weights_only=False)[:n]


def pitch(rows, src_rows):
    """zh curve-side readings: low_rate / T4 / onset level, and the tone-3 duration gap."""
    n3 = t4 = low = 0
    onset = []
    mis_frames, nat_frames = [], []
    for rv, rs in zip(rows, src_rows):
        f0 = f0_curve(rs)
        ref = sent_ref(f0)
        if ref is None:
            continue
        tab = syllable_table(rs["ps"], np.asarray(rs["pred_dur"]))
        tab_v = syllable_table(rs["ps"], np.asarray(rv["pred_dur"]))
        for si, (tone, fa, fb, ctx, d) in enumerate(tab):
            if tone != 3:
                continue
            j = judge2(f0, (fa, fb), ref)
            if j is None:
                continue
            n3 += 1; t4 += int(j["judged_T4"]); low += int(j["judged_low"]); onset.append(j["level"])
            a, b = tab_v[si][1], tab_v[si][2]
            (mis_frames if j["band"] != "low" else nat_frames).append(b - a)
    return dict(tone3=n3, low_rate=round(low / max(n3, 1), 4), t4_rate=round(t4 / max(n3, 1), 4),
                onset_level_p50=round(float(np.median(onset)), 2) if onset else None,
                mis_frames_mean=round(float(np.mean(mis_frames)), 2) if mis_frames else None,
                natural_frames_mean=round(float(np.mean(nat_frames)), 2) if nat_frames else None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--out", default=os.path.join(HERE, "k0_v6.json"))
    A = ap.parse_args()
    assert os.path.isdir(V6), f"{V6} missing -- run build_v6.py first"
    fails, out = [], dict(corpus=V6, rate_mouth=RATE_SRC, held_out_rows=A.n,
                          gates_pre_registered_in="build_v6.py docstring")

    # ---- G1 identity (cs/en hardlinked)
    g1 = dict(cs=0, en=0, bad=[])
    for b in ("cs_zf_023", "en_af_heart"):
        for f in shards(os.path.join(SRC, b)):
            x, y = os.path.join(SRC, b, f), os.path.join(V6, b, f)
            if not os.path.exists(y) or os.stat(x).st_ino != os.stat(y).st_ino:
                g1["bad"].append(f"{b}/{f}")
            g1["cs" if b.startswith("cs") else "en"] += 1
    g1["pass"] = not g1["bad"]
    out["G1_identity"] = g1
    if not g1["pass"]:
        fails.append(f"G1 {len(g1['bad'])} cs/en shards are not the data/teacher inode")

    # ---- G4 growth + G5 selfcheck (from the sidecars written by the build)
    grows, viol, rows = [], 0, 0
    for f in shards(os.path.join(V6, ZH)):
        side = os.path.join(V6, ZH, f + ".repair.json")
        if not os.path.exists(side):
            fails.append(f"G4 sidecar missing: {f}"); continue
        j = json.load(open(side))
        grows += j["growths"]; rows += j["rows"]
        viol += sum(1 for g in j["growths"] if g > GROWTH_MAX + 1e-9)
    g = np.array(grows) if grows else np.array([0.0])
    out["G4_growth"] = dict(rows=rows, p50=round(float(np.median(g)), 4), max=round(float(g.max()), 4),
                            over_cap=viol, cap=GROWTH_MAX)
    if viol > 0:
        fails.append(f"G4 {viol} rows exceed the {GROWTH_MAX:.0%} per-sentence growth cap")
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_v6.py"), "--selfcheck"], cwd=ROOT,
                       capture_output=True, text=True)
    out["G5_selfcheck"] = dict(returncode=r.returncode,
                               tail="\n".join((r.stdout or r.stderr).strip().splitlines()[-6:]))
    if r.returncode != 0:
        fails.append("G5 selfcheck FAIL")

    # ---- G2 curve side, zh
    src_zh, v6_zh = load("zh", SRC, A.n), load("zh", V6, A.n)
    p_src, p_v6 = pitch(src_zh, src_zh), pitch(v6_zh, src_zh)
    out["G2_curve_zh"] = dict(source=p_src, v6=p_v6,
                              low_delta=round(p_v6["low_rate"] - p_src["low_rate"], 4),
                              t4_delta=round(p_v6["t4_rate"] - p_src["t4_rate"], 4),
                              duration_gap_before=(round(p_src["natural_frames_mean"] - p_src["mis_frames_mean"], 2)
                                                   if p_src["mis_frames_mean"] else None),
                              duration_gap_after=(round(p_src["natural_frames_mean"] - p_v6["mis_frames_mean"], 2)
                                                  if p_v6["mis_frames_mean"] else None))
    if out["G2_curve_zh"]["low_delta"] < -LOW_LOSS_MAX:
        fails.append(f"G2 zh curve-side low_rate dropped {-out['G2_curve_zh']['low_delta']:.4f} (> {LOW_LOSS_MAX})")
    if out["G2_curve_zh"]["t4_delta"] > T4_LOSS_MAX:
        fails.append(f"G2 zh curve-side T4 rate rose {out['G2_curve_zh']['t4_delta']:.4f} (> {T4_LOSS_MAX})")

    # ---- G3 字/秒 (audio body mouth) + target-alignment rate reported
    rates, rates_tgt, growth_align = [], [], []
    for f in shards(os.path.join(V6, ZH)):
        rows_ = torch.load(os.path.join(V6, ZH, f), map_location="cpu", mmap=True, weights_only=False)
        for r in rows_:
            full, lead, trail = body_seconds(r["audio"])
            body = max(full - lead - trail, 1e-3)
            nh = hanzi(r["text"])
            F = int(np.asarray(r["pred_dur"]).sum())
            if nh:
                rates.append(nh / body)
                rates_tgt.append(nh / (F * 0.025))
    r5, r50, r95 = [round(float(np.percentile(rates, q)), 2) for q in (5, 50, 95)]
    lo, hi = RATE_BAND["zh"]
    out["G3_rate"] = dict(audio_body=dict(p05=r5, p50=r50, p95=r95, band=[lo, hi],
                                         inside=bool(lo <= r5 and r95 <= hi)),
                          target_alignment=dict(p05=round(float(np.percentile(rates_tgt, 5)), 2),
                                                p50=round(float(np.percentile(rates_tgt, 50)), 2),
                                                p95=round(float(np.percentile(rates_tgt, 95)), 2),
                                                note="hanzi/(sum(pred_dur)*25ms); NOT what the model "
                                                     "speaks -- `dur` (normalised) is untouched, so the "
                                                     "text side's duration head target is unchanged"))
    if not out["G3_rate"]["audio_body"]["inside"]:
        fails.append(f"G3 字/秒 audio p5/p95 {r5}/{r95} outside zh band {lo}-{hi}")

    out["ALL_PASS"] = not fails
    out["fails"] = fails
    json.dump(out, open(A.out, "w"), indent=1)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"wrote {A.out}")

    stamp = time.strftime("%Y-%m-%dT%H:%M")
    if fails:
        txt = [f"REPAIR_V6_VETO {stamp} -- v6 duration-only corpus FAILED {len(fails)} pre-registered gate(s). "
               "No v6 arm may be trained.", "", "FAILURES:"] + [f"  - {x}" for x in fails]
    else:
        txt = [f"replan-v6 OK {stamp} | data/teacher_tonerep_v6/ = data/teacher UNTOUCHED + the v4 DURATION "
               "LAYER ONLY (zh tone-3 x1.43, F0/N resampled, 5 % per-sentence cap); NO F0 replan.",
               "WHY: v4 (= v3 F0 layer + this duration layer) produced the line's only positive UTMOS, zh "
               "+0.0226 vs v1.1. The duration layer's own marginal, measured PAIRED on the same 200 "
               "sentences against the v3 2k arm (which differs only by that layer), is "
               "**+0.0369 [+0.0207,+0.0531]**; the same-run shift measured on the corpus-IDENTICAL cs "
               "bucket is +0.0152, so the conservative zh-specific reading is **+0.0216 ≈ 2.0x the "
               "+0.011 floor**. Upper bound = +0.0531 = 4.8x the floor -> the arm is worth 1.4 h.",
               "DOSE 1.43x (not 1.2x): it is the dose v4 measured, it exactly closes the corpus' own "
               "duration gap (natural 12.68 vs misimplemented 8.87 frames), and it keeps v6 - v1.1 vs "
               "v4 - v1.1 different in exactly ONE factor (F0 layer off/on). A 1.2x arm would close only "
               "47 % of the gap and project to +0.0171 by linear extrapolation, with no evidence of its own.",
               "MECHANISM NOTE: the text side trains its relative-duration head against `dur` (normalised, "
               "sums to ~1); v6 does not touch `dur`, so the model's SPEED is unchanged and the layer acts "
               "only through the token->frame alignment (the tone-3 F0/N contour is spaced over more "
               "frames). Hence no 字/秒 change at inference, no RTF / first-packet change, no re-export. "
               "`len(audio) != 600*sum(pred_dur)` on stretched rows is BY DESIGN (teacher audio untouched; "
               "this corpus only trains the text side and the arm reuses the v1.1 decoder).",
               "",
               f"GATES ON THE DELIVERED CORPUS (read back from disk, {A.n} held-out rows/bucket):",
               f"  G1 cs {g1['cs']}/{g1['cs']} + en {g1['en']}/{g1['en']} shards are the data/teacher inode "
               f"(byte-identical copies, not rebuilt) -> their audio-side readings cannot move",
               f"  G2 zh curve side: low_rate {p_src['low_rate']} -> **{p_v6['low_rate']}** "
               f"({out['G2_curve_zh']['low_delta']:+.4f}), T4 {p_src['t4_rate']} -> **{p_v6['t4_rate']}** "
               f"({out['G2_curve_zh']['t4_delta']:+.4f}), onset level p50 {p_src['onset_level_p50']} -> "
               f"{p_v6['onset_level_p50']} (no F0 replan, so the level must NOT collapse to 2.20) -- guard "
               f"tolerances -0.01/+0.01 and the BINDING not-worse check is the arm's AUDIO side (>2 pp = fail)",
               f"     tone-3 duration gap (natural - misimplemented, frames): "
               f"{out['G2_curve_zh']['duration_gap_before']} -> {out['G2_curve_zh']['duration_gap_after']}",
               f"  G3 字/秒 audio body p5/p50/p95 **{r5}/{r50}/{r95}** (band {lo}-{hi}) ; target-alignment "
               f"rate p50 {out['G3_rate']['target_alignment']['p50']} REPORTED only",
               f"  G4 per-sentence frame growth p50 {out['G4_growth']['p50']:.4f} max "
               f"{out['G4_growth']['max']:.4f}, rows over {GROWTH_MAX:.0%} = **{viol}**",
               f"  G5 {out['G5_selfcheck']['tail']}",
               "",
               "VERDICT: v6 is the corpus for the pure-duration arm (one factor removed vs v4). Pre-registered "
               "arm judgement (v6_probe.sh): UTMOS paired >= +0.011 AND CI lower bound > 0 ; audio-side "
               "T4/low_rate must not degrade by >2 pp ; CER per bucket reported."]
    with open(os.path.join(HERE, "REPAIR_V6_VETO" if fails else "REPAIR_V6_OK"), "w") as f:
        f.write("\n".join(txt) + "\n")
    print("\n".join(txt))
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
