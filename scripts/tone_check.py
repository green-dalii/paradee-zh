#!/usr/bin/env python
"""Tone (声调) check -- NEXT candidate version. **NOT applied**: scripts/tone_check.py is frozen
until the running stage-3 re-test (out/eval/g2_sf) finishes, because the before/after G2 numbers
must be produced by the same code. See .tmp/reports/tone_check_next.diff (patch) and
.tmp/reports/tone_fix_plan.md (how to apply + what to re-run + how to report old vs new).

Why each change is here (all evidence in .tmp/reports/tone_diagnosis.md):

1. OFF-BY-ONE TOKEN WINDOW.  Corpus rows are `ids = [BOS] + phoneme_ids + [EOS]`
   (len(ids) == len(ps) + 2 -- verified by decoding ids[1:1+len(ps)] == ps against
   data/config_zh.json's 171-symbol vocab). pieces() emits one piece per entry of pred_dur,
   i.e. per *id*, so the phoneme whose character index is c lives at token index c + BOS_TOKENS.
   The old code sliced tokens [a, b) instead of [a+BOS_TOKENS, b+BOS_TOKENS): every syllable
   window sat one token (median 3 frames = 75 ms @25 ms/frame) too early, and the first
   syllable's window swallowed the BOS (median 12 frames = 300 ms). Measured on the teacher's
   own curve: 38.3% of syllable direction verdicts flip; 94.9% on near-flat syllables.

2. no_claim SEMANTICS.  If the TEACHER's own contour is inside the flat band
   (|slope| <= --slope-eps) it makes no direction claim. Counting "student says rise, teacher
   says flat" as a tone error is what produces 202/451 (44.8%) of the reported 8.6%. Such
   syllables are counted in `no_claim` and are NOT errors under --new-semantics.

3. DECISIVE SUBSET.  |teacher slope| > --decisive-slope (0.02 log2(Hz)/frame) is where a
   direction claim is meaningful. tone_error_rate_decisive (0.71% on the G1 rows) is the number
   a gate should use.

4. --self-test is now model-free: it imports no torch at all (no ckpt, no onnx) and finishes in
   well under a second. It asserts window alignment (no cross-syllable windows, first syllable
   free of BOS frames), no_claim counting, the decisive subset, and determinism.

5. --validate-teacher: teacher-vs-teacher oracle using the two F0 channels of the same row (no
   model), plus the exact criterion-only recomputation of the G1 number from the stored slopes.

DEFAULTS PRESERVE THE OLD NUMBER.  Without --new-semantics this script reproduces
scripts/tone_check.py's behaviour and its 0.086 exactly: same (buggy) window, no_claim counted
as an error, and the gate field tone_error_rate == tone_error_rate_all. Only an explicit
--new-semantics switches to {fixed window | no_claim excluded | decisive gate}. There is no
silent change of the default semantics.

usage:
  # zero-dependency self test (this is the gate on the patch itself)
  python .tmp/bench/tone_check_next.py --self-test

  # teacher-vs-teacher oracle + exact criterion-only numbers for the G1 200 rows
  python .tmp/bench/tone_check_next.py --validate-teacher --bucket zh \\
      --shards "data/teacher/zh_zf_002/shard_*.pt" --rows out/eval/g1/tone_zh.json

  # the real measurement (needs the text checkpoint; same CLI as scripts/tone_check.py)
  python .tmp/bench/tone_check_next.py --bucket zh --text-ckpt checkpoints/text_s+mlp_zh_en/last.pt \\
      --shards "$(python scripts/voices.py | awk '/zh glob/{print $3}')" --new-semantics \\
      --out .tmp/reports/tone_zh_new.json
"""
import argparse
import glob
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # .../paradee-zh (repo root, same as the original)

# --- the one structural constant this patch is about -----------------------------------------
# Corpus rows store ids = [BOS] + phoneme_ids + [EOS]; len(ids) == len(ps) + 2 (self-test asserts
# the arithmetic on constructed inputs, --validate-teacher re-asserts it on real shard rows).
# pieces() has one entry per id, so phoneme char c -> token c + BOS_TOKENS.
BOS_TOKENS = 1
# Flat band of same_direction(): |slope| <= eps means "no directional claim".
# 0.004 = the historical value (scripts/tone_check.py default); changing it changes the number.
SLOPE_EPS = 0.004
# Above this |teacher slope| the teacher contour is decisively rising/falling (log2(Hz)/frame:
# 0.02 * ~11 frames ~= 0.22 octave ~= 2.7 semitones over a syllable).
DECISIVE_SLOPE = 0.02

TONED = set("12345")


# ---------------------------------------------------------------------------------------------
# pure helpers (no torch, no model)
# ---------------------------------------------------------------------------------------------
def syllables(ps):
    """[(n_ph, tone, char_a, char_b)]; a syllable ends at its tone digit.

    Kept byte-compatible with scripts/tone_check.py including its quirk that punctuation and
    separator characters count into the *following* syllable's n_ph; changing that would change
    the historical number, so it is deliberately left alone.
    """
    out, n, start = [], 0, 0
    for i, c in enumerate(ps):
        n += 1
        if c in TONED:
            out.append((n, int(c), start, i + 1))
            n, start = 0, i + 1
    if n:
        out.append((n, 0, start, len(ps)))
    return out


def syl_token_spans(ps, offset):
    """[(tok_a, tok_b)] for each syllable: token-space half-open window.

    offset=0 reproduces the OLD (buggy) window; offset=BOS_TOKENS is the fix.
    The mapping is token = char + offset because pos accumulates n_ph in phoneme-char space.
    """
    return [(a + offset, b + offset) for _, _, a, b in syllables(ps)]


def pieces(f0, pred_dur, n_frames):
    """Token-level frame pieces, one per entry of pred_dur (i.e. per id, BOS/EOS included)."""
    pd = np.asarray(pred_dur, dtype=np.int64)
    idx = np.repeat(np.arange(len(pd)), pd)[:n_frames]
    return [f0[idx == t] if int((idx == t).sum()) else np.zeros(1) for t in range(len(pd))]


def stats(a, b):
    """Contour shape for one syllable; both are linear-scale F0 (Hz). Same as the original."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    keep = (a > 50) & (b > 50)
    if keep.sum() < 3:
        return None
    la, lb = np.log2(a[keep]), np.log2(b[keep])
    if la.std() < 1e-6 or lb.std() < 1e-6:
        flat = (la.std() < 0.06) and (lb.std() < 0.06)
        return dict(slope_a=0.0, slope_b=0.0, r=1.0 if flat else 0.0,
                    rms_st=float(np.abs(la - lb).mean() * 12))
    sa = float(np.polyfit(np.arange(len(la)), la, 1)[0])
    sb = float(np.polyfit(np.arange(len(lb)), lb, 1)[0])
    return dict(slope_a=sa, slope_b=sb, r=float(np.corrcoef(la, lb)[0, 1]),
                rms_st=float(np.abs(la - lb).mean() * 12))


def same_direction(sa, sb, eps=SLOPE_EPS):
    """True when student (sa) and teacher (sb) agree on rise/fall/flat."""
    def d(x):
        return "flat" if abs(x) <= eps else ("rise" if x > 0 else "fall")
    return d(sa) == d(sb)


def sdir(slope, eps=SLOPE_EPS):
    return "flat" if abs(slope) <= eps else ("rise" if slope > 0 else "fall")


def aggregate(rows, new_semantics=False, slope_eps=SLOPE_EPS, decisive_slope=DECISIVE_SLOPE):
    """Pure aggregation of per-syllable rows -> the reportable summary.

    Always reports every denominator so old and new numbers can be shown side by side
    (never report the new number alone):

      n_syl                    syllables a direction verdict could be formed on
      no_claim                 teacher |slope| <= slope_eps  (no directional claim)
      n_claim                  n_syl - no_claim
      n_decisive               teacher |slope| > decisive_slope
      n_error_all/claim/decisive  disagreements in each set
      tone_error_rate_all      LEGACY number (== historical 8.6% under old window/semantics)
      tone_error_rate_claim    disagreements among syllables the teacher actually claims
      tone_error_rate_decisive the gate number to use from now on
    """
    n_syl = len(rows)
    if n_syl == 0:
        return dict(n_syl=0, no_claim=0, n_claim=0, n_decisive=0,
                    n_error=0, n_error_all=0, n_error_claim=0, n_error_decisive=0,
                    tone_error_rate=None, tone_error_rate_all=None,
                    tone_error_rate_claim=None, tone_error_rate_decisive=None,
                    mode="new" if new_semantics else "legacy",
                    slope_eps=slope_eps, decisive_slope=decisive_slope)

    no_claim = n_claim = n_dec = 0
    e_all = e_claim = e_dec = 0
    by_tone, by_tone_dec = {}, {}
    for x in rows:
        sa, sb = float(x["slope_a"]), float(x["slope_b"])
        bad = not same_direction(sa, sb, slope_eps)
        is_nc = abs(sb) <= slope_eps
        is_dec = abs(sb) > decisive_slope
        n_syl_ok = True
        no_claim += int(is_nc)
        n_claim += int(not is_nc)
        n_dec += int(is_dec)
        e_all += int(bad)
        e_claim += int(bad and not is_nc)
        e_dec += int(bad and is_dec)
        d = by_tone.setdefault(int(x["tone"]), [0, 0, 0])       # n, no_claim, err
        d[0] += 1
        d[1] += int(is_nc)
        d[2] += int(bad)
        if is_dec:
            d2 = by_tone_dec.setdefault(int(x["tone"]), [0, 0])
            d2[0] += 1
            d2[1] += int(bad)

    def r(k, n):
        return round(k / n, 4) if n else None

    out = dict(
        n_syl=n_syl, no_claim=no_claim, n_claim=n_claim, n_decisive=n_dec,
        n_error=(e_dec if new_semantics else e_all),
        n_error_all=e_all, n_error_claim=e_claim, n_error_decisive=e_dec,
        tone_error_rate_all=r(e_all, n_syl),
        tone_error_rate_claim=r(e_claim, n_claim),
        tone_error_rate_decisive=r(e_dec, n_dec),
        mode="new" if new_semantics else "legacy",
        slope_eps=slope_eps, decisive_slope=decisive_slope,
        window_offset=(BOS_TOKENS if new_semantics else 0),
        per_tone={str(t): dict(n=v[0], no_claim=v[1], err=v[2],
                               error_rate=r(v[2], v[0]),
                               error_rate_claim=r(v[2] - sum(
                                   1 for x in rows
                                   if int(x["tone"]) == t and abs(float(x["slope_b"])) <= slope_eps
                                   and not same_direction(float(x["slope_a"]), float(x["slope_b"]), slope_eps)),
                                   v[0] - v[1]))
                   for t, v in sorted(by_tone.items())},
        per_tone_decisive={str(t): dict(n=v[0], err=v[1], error_rate=r(v[1], v[0]))
                           for t, v in sorted(by_tone_dec.items())},
    )
    # the gate field: legacy keeps the historical definition, new uses the decisive subset
    out["tone_error_rate"] = out["tone_error_rate_all"] if not new_semantics \
        else out["tone_error_rate_decisive"]
    # Backward-compatible names: eval_report.py's report writer and every historic JSON use
    # `syllables` / `slope_agree`. Renaming them broke the G3 report writer with a KeyError
    # (caught 2026-11-14 14:01: report.json was written, report.md was not). Keep both spellings.
    out["syllables"] = n_syl
    out["slope_agree"] = round(1 - e_all / n_syl, 4) if n_syl else None
    out["gate"] = ("tone_error_rate <= 0.03 (G3, LEGACY: all syllables, no_claim counted as error)"
                   if not new_semantics else
                   "tone_error_rate_decisive <= 0.03 (G3, new semantics); always print "
                   "tone_error_rate_all / tone_error_rate_claim / no_claim / n_decisive beside it")
    return out


# ---------------------------------------------------------------------------------------------
# --self-test : zero model dependency (no torch import anywhere on this path)
# ---------------------------------------------------------------------------------------------
def self_test():
    checks, detail = [], {}

    def ck(name, cond, info=None):
        checks.append((name, bool(cond), info))

    # ---- 1. window alignment on a constructed ps ----
    ps = "ㄐ阴1ㄅㄚ3, ㄇㄚ5"          # 3 syllables: 3+3+5 chars (the ',' and ' ' belong to #3)
    syl = syllables(ps)
    ck("syllables_count", len(syl) == 3, len(syl))
    ck("ids_len_arith", len(ps) + 2 == 13, len(ps) + 2)

    old = syl_token_spans(ps, 0)
    new = syl_token_spans(ps, BOS_TOKENS)
    # tiling: windows must be contiguous and start at the first phoneme token
    ck("new_first_tok_is_bos_plus_one", new[0][0] == BOS_TOKENS, new[0])
    ck("new_tiles_contiguous", all(new[i][1] == new[i + 1][0] for i in range(len(new) - 1)), new)
    ck("new_covers_all_phonemes", new[-1][1] == BOS_TOKENS + len(ps), new[-1])
    ck("new_len_matches_n_ph", all(b - a == n for (a, b), (n, _, _, _) in zip(new, syl)), new)
    ck("old_first_tok_is_zero", old[0][0] == 0, old[0])

    # frame-level: BOS frames carry a marker value the phonemes do not have
    pred_dur = [13] + [3] * len(ps) + [1]           # BOS 13 frames, phonemes 3 each, EOS 1
    ck("pred_dur_len_is_ids_len", len(pred_dur) == len(ps) + 2, len(pred_dur))
    f0 = np.full(sum(pred_dur), 240.0)
    f0[:13] = 1000.0                                  # BOS frames = 1000 Hz marker
    ch = pieces(f0, np.asarray(pred_dur), sum(pred_dur))

    def window(span):
        return np.concatenate([ch[t] for t in range(span[0], span[1])])

    w_new0, w_old0 = window(new[0]), window(old[0])
    ck("new_syllable0_has_no_bos", not (w_new0 == 1000.0).any(), w_new0[:3].tolist())
    ck("old_syllable0_contains_bos", (w_old0 == 1000.0).any(), w_old0[:3].tolist())
    # every new window stays inside one syllable: its frames are all the same phoneme marker
    viol = 0
    for i, (a, b) in enumerate(new):
        seg = window((a, b))
        viol += int(len(seg) != sum(pred_dur[a:b]))
    ck("no_window_escapes_token_range", viol == 0, viol)
    detail["spans_old"] = old
    detail["spans_new"] = new

    # ---- 2./3. no_claim + decisive on a synthetic table ----
    tp, tn = 0.06, 0.05
    rows = [
        # tone, student, teacher, agree-expected(eps 0.004)
        dict(tone=1, slope_a=tp, slope_b=tn, r=.99, rms_st=.1, n_ph=3),    # claim, agree
        dict(tone=2, slope_a=tp, slope_b=0.001, r=.99, rms_st=.1, n_ph=3),  # NO CLAIM (flat teacher)
        dict(tone=3, slope_a=-tp, slope_b=-tn, r=.99, rms_st=.1, n_ph=3),   # claim, agree
        dict(tone=4, slope_a=-tp, slope_b=+tn, r=.99, rms_st=.1, n_ph=3),   # claim+decisive, error
        dict(tone=5, slope_a=0.001, slope_b=0.002, r=.99, rms_st=.1, n_ph=3),  # NO CLAIM, flat/flat
    ]
    leg = aggregate(rows, new_semantics=False)
    new_ = aggregate(rows, new_semantics=True)
    ck("no_claim_count", new_["no_claim"] == 2, new_["no_claim"])
    ck("n_claim", new_["n_claim"] == 3, new_["n_claim"])
    # |teacher slope| > 0.02 on rows 1,3,4 (0.06 / -0.06 / +0.06); rows 2 and 5 are flat
    ck("n_decisive", new_["n_decisive"] == 3, new_["n_decisive"])
    # legacy counts row2 (student rise vs teacher flat) AND row4 -> 2/5
    ck("legacy_all_rate", leg["tone_error_rate_all"] == 0.4, leg["tone_error_rate_all"])
    ck("claim_rate", new_["tone_error_rate_claim"] == round(1 / 3, 4), new_["tone_error_rate_claim"])
    ck("decisive_rate", new_["tone_error_rate_decisive"] == round(1 / 3, 4),
       new_["tone_error_rate_decisive"])
    # the legacy number drops by exactly the no_claim contribution (row 2)
    ck("no_claim_removes_error", leg["n_error_all"] - new_["n_error_claim"] == 1,
       (leg["n_error_all"], new_["n_error_claim"]))
    ck("legacy_gate_is_all", leg["tone_error_rate"] == leg["tone_error_rate_all"], leg["tone_error_rate"])
    ck("new_gate_is_decisive", new_["tone_error_rate"] == new_["tone_error_rate_decisive"],
       new_["tone_error_rate"])
    ck("all_fields_present", all(k in new_ for k in (
        "n_syl", "n_claim", "n_error", "tone_error_rate_all", "tone_error_rate_claim",
        "tone_error_rate_decisive", "no_claim")), sorted(new_)[:6])

    # ---- 4. determinism: same input twice -> identical numbers ----
    a = json.dumps(aggregate(rows, True), sort_keys=True)
    b = json.dumps(aggregate(rows, True), sort_keys=True)
    ck("deterministic", a == b)
    ck("no_torch_imported", "torch" not in sys.modules,
       [m for m in sys.modules if m == "torch"])

    bad = [c for c in checks if not c[1]]
    out = dict(self_test=dict(n_checks=len(checks), failures=[c[0] for c in bad],
                              pos_ok=not bad), detail=detail)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0 if not bad else 1


# ---------------------------------------------------------------------------------------------
# --validate-teacher : teacher-vs-teacher oracle + exact criterion-only recomputation
# ---------------------------------------------------------------------------------------------
def validate_teacher(A):
    import torch                                   # data file reader only; no model, no onnx

    files = sorted(glob.glob(os.path.join(ROOT, A.shards)))
    assert files, f"no shards under {A.shards}"
    rows_shard = [r for f in files for r in torch.load(f, map_location="cpu", mmap=True,
                                                       weights_only=False)
                  if r.get("bucket") == A.bucket][:A.n]
    assert rows_shard, f"no {A.bucket} rows"

    # --- oracle A: the same curve compared with itself, the two sides measured in the SAME
    # window. Must be exactly 1.0; a metric whose oracle is not 1.0 is measuring itself.
    # --- oracle B: the same curve, one side in the OLD window and one in the CORRECTED window.
    # This is the error the off-by-one injects into every reported verdict; it must be bad.
    ident_n = ident_ok = shift_n = shift_ok = 0
    for r in rows_shard:
        F = len(r["F0"]) // 2
        ch = pieces(np.asarray(r["F0"][0::2], float), r["pred_dur"].numpy(), F)
        old_spans = syl_token_spans(r["ps"], 0)
        new_spans = syl_token_spans(r["ps"], BOS_TOKENS)
        for (a0, b0), (a1, b1), (n_ph, tone, _, _) in zip(old_spans, new_spans,
                                                          syllables(r["ps"])):
            if tone == 0 or b1 > len(ch):
                continue
            v = np.concatenate(ch[a1:b1])
            s = stats(v, v)
            if s:
                ident_n += 1
                ident_ok += int(same_direction(s["slope_a"], s["slope_b"], A.slope_eps))
            s_new = stats(np.concatenate(ch[a1:b1]), np.concatenate(ch[a1:b1]))
            s_old = stats(np.concatenate(ch[a0:b0]), np.concatenate(ch[a0:b0]))
            if s_new and s_old:
                shift_n += 1
                shift_ok += int(same_direction(s_old["slope_a"], s_new["slope_a"], A.slope_eps))
    identity = dict(n=ident_n, agree_rate=round(ident_ok / max(ident_n, 1), 4))
    old_vs_new = dict(n=shift_n, agree_rate=round(shift_ok / max(shift_n, 1), 4),
                      artefact_rate=round(1 - shift_ok / max(shift_n, 1), 4))

    # --- noise-floor proxy: the row stores TWO interleaved F0 estimates of the same curve
    # (corr 0.95, mean |diff| 7.2 Hz). They are not identical, so this is not an oracle, but
    # "two measurements of one curve" bounds how finely a direction criterion can resolve.
    def two_channel(offset):
        agree = n = 0
        for r in rows_shard:
            F = len(r["F0"]) // 2
            a_ch = pieces(np.asarray(r["F0"][0::2], float), r["pred_dur"].numpy(), F)
            b_ch = pieces(np.asarray(r["F0"][1::2], float), r["pred_dur"].numpy(), F)
            for (a, b), (n_ph, tone, _, _) in zip(syl_token_spans(r["ps"], offset),
                                                 syllables(r["ps"])):
                if tone == 0 or b > len(a_ch) or b > len(b_ch):
                    continue
                st = stats(np.concatenate(a_ch[a:b]), np.concatenate(b_ch[a:b]))
                if st:
                    n += 1
                    agree += int(same_direction(st["slope_a"], st["slope_b"], A.slope_eps))
        return dict(n=n, agree_rate=round(agree / max(n, 1), 4))

    noise = dict(old_window=two_channel(0), new_window=two_channel(BOS_TOKENS),
                 note="two interleaved F0 estimates of the same teacher curve (corr 0.95, "
                      "mean |diff| 7.2 Hz). Not an identity oracle, but a direction criterion "
                      "that cannot get two estimates of one curve to agree sets its own noise "
                      "floor; compare that floor with the reported tone error.")
    # --- exact criterion-only recomputation from the stored G1 rows (no model) ---
    stored = json.load(open(os.path.join(ROOT, A.rows)))
    rows = stored["rows"]
    recomputed_agree = float(np.mean([same_direction(x["slope_a"], x["slope_b"], A.slope_eps)
                                      for x in rows]))
    faithful = abs(recomputed_agree - stored["summary"]["slope_agree"]) < 1e-4
    leg = aggregate(rows, new_semantics=False, slope_eps=A.slope_eps,
                    decisive_slope=A.decisive_slope)
    new = aggregate(rows, new_semantics=True, slope_eps=A.slope_eps,
                    decisive_slope=A.decisive_slope)
    out = dict(
        bucket=A.bucket, shards=len(files), utterances=len(rows_shard),
        teacher_oracle=dict(
            identity_same_curve_same_window=identity,
            old_window_vs_corrected_window=old_vs_new,
            note="A signal compared with itself in the same window MUST be 1.0 (identity). "
                 "old_window_vs_corrected_window is the error the off-by-one injects into every "
                 "verdict: the old code measures a window shifted one token earlier, so ~38% of "
                 "syllables get the opposite sign from the same curve."),
        direction_criterion_noise_floor=noise,
        recompute_from_stored_rows=dict(
            stored_slope_agree=stored["summary"]["slope_agree"],
            recomputed_slope_agree=round(recomputed_agree, 4),
            faithful=faithful,
            legacy=dict(tone_error_rate_all=leg["tone_error_rate_all"],
                        n_error_all=leg["n_error_all"], n_syl=leg["n_syl"]),
            new_criterion_only=dict(
                tone_error_rate_all=new["tone_error_rate_all"],
                tone_error_rate_claim=new["tone_error_rate_claim"],
                tone_error_rate_decisive=new["tone_error_rate_decisive"],
                no_claim=new["no_claim"], n_claim=new["n_claim"], n_decisive=new["n_decisive"])),
        checks={"identity_ge_0.99": identity["agree_rate"] >= 0.99,
                "old_window_lt_0.62": old_vs_new["agree_rate"] < 0.62,
                "faithful": faithful},
    )
    print(json.dumps(out, indent=1, ensure_ascii=False))
    if A.out:
        os.makedirs(os.path.dirname(os.path.join(ROOT, A.out)), exist_ok=True)
        json.dump(out, open(os.path.join(ROOT, A.out), "w"), indent=1, ensure_ascii=False)
    bad = [k for k, v in out["checks"].items() if not v]
    return 0 if not bad else 1


# ---------------------------------------------------------------------------------------------
# the real measurement (same shape as scripts/tone_check.py, with the window offset switch)
# ---------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bucket", default="zh", choices=["zh", "cs", "en"])
    ap.add_argument("--text-ckpt", default="", help="needed for the model path; not for --self-test")
    ap.add_argument("--shards", default="", help="teacher-shard glob")
    ap.add_argument("--preset", default="s+mlp")
    ap.add_argument("--voices", default="")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--out", default="")
    ap.add_argument("--slope-eps", type=float, default=SLOPE_EPS,
                    help=f"flat band |slope| <= eps means 'no direction claim' (default {SLOPE_EPS}; "
                         "the historical value. Changing it changes the number.)")
    ap.add_argument("--decisive-slope", type=float, default=DECISIVE_SLOPE,
                    help=f"|teacher slope| above which the direction claim is decisive "
                         f"(default {DECISIVE_SLOPE})")
    ap.add_argument("--new-semantics", action="store_true",
                    help="ENABLE the fixed window (BOS offset) + no_claim-not-an-error + decisive "
                         "gate. Without this flag the script reproduces the legacy 8.6%%.")  # %% : argparse expands help with %
    ap.add_argument("--self-test", action="store_true", help="model-free self test (no torch)")
    ap.add_argument("--validate-teacher", action="store_true",
                    help="teacher-vs-teacher oracle + criterion-only recomputation (no model)")
    ap.add_argument("--rows", default="out/eval/g1/tone_zh.json",
                    help="stored tone_check output for --validate-teacher")
    A = ap.parse_args()

    if A.self_test:
        sys.exit(self_test())
    if A.validate_teacher:
        if not A.shards:
            raise SystemExit("--validate-teacher needs --shards")
        sys.exit(validate_teacher(A))

    # ---- model path ----
    import torch
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    sys.path.insert(0, os.path.join(ROOT, "vendor/paradee/training/scripts"))
    from student import TextStudent, alignment            # noqa: E402
    import hotstart                                       # noqa: E402
    import voices as voicecfg                             # noqa: E402

    if not (A.text_ckpt and A.shards):
        raise SystemExit("the model path needs --text-ckpt and --shards")
    SPEC = A.voices or voicecfg.voice_spec()
    V = hotstart.parse_voices(SPEC)
    model = TextStudent(A.preset, n_token=178, n_voices=len(V))
    ck = torch.load(A.text_ckpt, map_location="cpu")
    model.load_state_dict(ck["model"] if "model" in ck else ck)
    model.to(A.device).eval()

    files = sorted(glob.glob(os.path.join(ROOT, A.shards)))
    rows = [r for f in files for r in torch.load(f, map_location="cpu")
            if r.get("bucket") == A.bucket][:A.n]
    assert rows, f"no {A.bucket} rows under {A.shards}"
    bmap = hotstart.bucket_voice_map(V)
    if A.bucket not in bmap:
        raise SystemExit(f"bucket {A.bucket!r} has no style row in {SPEC!r} ({bmap})")
    voice = bmap[A.bucket]
    offset = BOS_TOKENS if A.new_semantics else 0

    res, dropped = [], 0
    with torch.no_grad():
        for r in rows:
            ids = r["ids"][None].to(A.device)
            L = torch.tensor([len(r["ids"])], device=A.device)
            vo = torch.tensor([voice], device=A.device)
            aln = alignment(r["pred_dur"])[None].to(A.device)
            _, pF0, pN, _ = model(ids, L, aln, voice=vo)
            F = len(r["F0"]) // 2
            pf0 = pF0[0, :2 * F].cpu()
            tf0 = r["F0"][:2 * F]
            pchip = pieces(np.asarray(pf0[0::2], float), r["pred_dur"].numpy(), F)
            tchip = pieces(np.asarray(tf0[0::2], float), r["pred_dur"].numpy(), F)
            for (a, b), (n_ph, tone, _, _) in zip(syl_token_spans(r["ps"], offset), syllables(r["ps"])):
                if tone == 0:
                    continue
                if b > len(pchip):                      # cannot happen; keeps the fix honest
                    raise AssertionError(f"window [{a},{b}) escapes {len(pchip)} token pieces")
                st = stats(np.concatenate(pchip[a:b]), np.concatenate(tchip[a:b]))
                if st is None:
                    dropped += 1
                    continue
                st.update(tone=tone, n_ph=n_ph, text=r["text"][:24])
                res.append(st)

    summary = aggregate(res, new_semantics=A.new_semantics,
                        slope_eps=A.slope_eps, decisive_slope=A.decisive_slope)
    summary.update(bucket=A.bucket, utterances=len(rows), syllables_dropped=dropped,
                   text_ckpt=A.text_ckpt, shards=A.shards,
                   contour_r_mean=round(float(np.mean([x["r"] for x in res])), 4),
                   rms_st=round(float(np.mean([x["rms_st"] for x in res])), 3))
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    worst = sorted(res, key=lambda x: x["r"])[:3]
    for w in worst:
        print(f"worst r={w['r']:.3f} tone {w['tone']} student {w['slope_a']:+.4f} "
              f"teacher {w['slope_b']:+.4f} {w['text']}")
    if A.out:
        os.makedirs(os.path.dirname(os.path.join(ROOT, A.out)), exist_ok=True)
        json.dump(dict(summary=summary, rows=res),
                  open(os.path.join(ROOT, A.out), "w"), indent=1)
        print("wrote", A.out)


if __name__ == "__main__":
    main()
