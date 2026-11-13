"""Tone (声调) check: does the student's predicted F0 contour follow the teacher's, syllable by syllable?

Why this and not ASR: ASR output is toneless Hanzi, so a wrong tone is invisible to CER (plan section 10).
The only available reference is the teacher's own F0 curve, which every corpus row stores. Both sides are
teacher-forced onto the same alignment (the teacher's pred_dur), so sample k of the student's F0 curve and
sample k of the teacher's curve are the same frame of the same syllable -- a direct comparison.

Two numbers per bucket:
  slope_agree    fraction of syllables where the contour direction agrees (rising / falling / flat).
                 This is the "倒字" detector: a 3rd tone read as 4th flips the sign.
  contour_r      mean Pearson correlation of the mean-removed log-F0 curve over the syllable
                 (1.0 = same shape). Tone 2 vs 3 can share a direction but differ in shape.
  rms_st         RMS difference in semitones between the two curves (absolute pitch error).

Syllables are recovered from the phoneme string: in misaki's Mandarin output every syllable ends with a
tone digit (1-5), so splitting after each digit gives syllable -> phoneme-count -> frame range.

usage:
  python scripts/tone_check.py --bucket zh --text-ckpt checkpoints/text_s+mlp_zh_en/last.pt \\
      --shards "$(python scripts/voices.py | awk '/zh glob/{print $3}')" [--n 200]
"""
import argparse, glob, json, os, sys
import numpy as np, torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "vendor/paradee/training/scripts"))
from student import TextStudent, alignment   # noqa: E402
import hotstart                                # noqa: E402
import voices as voicecfg   # voice names come from data/config_zh.json (AGENTS.md #7)

TONES = set("12345")


def syllables(ps):
    """[(phoneme_count, tone)] for one phoneme string; a syllable ends at its tone digit."""
    out, n = [], 0
    for c in ps:
        n += 1
        if c in TONES:
            out.append((n, int(c)))
            n = 0
    if n:                      # trailing toneless phonemes (punctuation)
        out.append((n, 0))
    return out


def pieces(f0, pred_dur, n_frames):
    """Split the frame-level F0 curve into token-level pieces using pred_dur (teacher alignment)."""
    idx = torch.repeat_interleave(torch.arange(len(pred_dur)), pred_dur)
    idx = idx[:n_frames]
    out = []
    for t in range(len(pred_dur)):
        sel = (idx == t)
        out.append(f0[sel.numpy()].numpy() if int(sel.sum()) else np.zeros(1, np.float64))
    return out


def stats(a, b):
    """Contour shape for one syllable; both are linear-scale F0 (Hz)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    v = (a > 50) & (b > 50)
    if v.sum() < 3:
        return None
    la, lb = np.log2(a[v]), np.log2(b[v])
    if la.std() < 1e-6 or lb.std() < 1e-6:
        # a flat syllable: agreement is about both being flat
        flat = (la.std() < 0.06) and (lb.std() < 0.06)
        return dict(slope_a=0.0, slope_b=0.0, r=1.0 if flat else 0.0, rms_st=float(np.abs(la - lb).mean() * 12))
    sa = np.polyfit(np.arange(len(la)), la, 1)[0]
    sb = np.polyfit(np.arange(len(lb)), lb, 1)[0]
    r = float(np.corrcoef(la, lb)[0, 1])
    return dict(slope_a=float(sa), slope_b=float(sb), r=r, rms_st=float(np.abs(la - lb).mean() * 12))


def same_direction(sa, sb, eps=0.004):
    fa = "flat" if abs(sa) <= eps else ("rise" if sa > 0 else "fall")
    fb = "flat" if abs(sb) <= eps else ("rise" if sb > 0 else "fall")
    return fa == fb


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bucket", default="zh", choices=["zh", "cs", "en"])
    ap.add_argument("--text-ckpt", required=True)
    ap.add_argument("--shards", required=True)
    ap.add_argument("--preset", default="s+mlp")
    ap.add_argument("--voices", default=voicecfg.voice_spec())
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--out", default="")
    ap.add_argument("--eval-ref-voice", default="", help="unused here; kept for CLI symmetry with train_text")
    ap.add_argument("--self-test", action="store_true",
                    help="positive+negative control on the METRIC itself: teacher vs teacher must give "
                         "agreement 1.0, teacher vs time-reversed-contour must give ~0. A gate that cannot "
                         "fail is not a gate (see the golden_check false-pass in the changelog).")
    A = ap.parse_args()
    DEV = A.device
    V = hotstart.parse_voices(A.voices)
    model = TextStudent(A.preset, n_token=178, n_voices=len(V))
    ck = torch.load(A.text_ckpt, map_location="cpu")
    model.load_state_dict(ck["model"] if "model" in ck else ck)
    model.to(DEV).eval()
    files = sorted(glob.glob(os.path.join(ROOT, A.shards)))
    rows = [r for f in files for r in torch.load(f, map_location="cpu") if r.get("bucket") == A.bucket][:A.n]
    assert rows, f"no {A.bucket} rows under {A.shards}"
    bmap = hotstart.bucket_voice_map(V)
    if A.bucket not in bmap:
        # a silent row-0 fallback here would score the English voice against Chinese F0 (AGENTS.md #7)
        raise SystemExit(f"bucket {A.bucket!r} has no style row in --voices {A.voices!r} "
                         f"(bucket_voice_map={bmap})")
    voice = bmap[A.bucket]

    res = []
    ctrl = {"pos": [], "neg": []}
    with torch.no_grad():
        for r in rows:
            ids = r["ids"][None].to(DEV)
            L = torch.tensor([len(r["ids"])], device=DEV)
            vo = torch.tensor([voice], device=DEV)
            aln = alignment(r["pred_dur"])[None].to(DEV)
            _, pF0, pN, _ = model(ids, L, aln, voice=vo)
            F = len(r["F0"]) // 2
            pf0 = pF0[0, :2 * F].cpu()
            tf0 = r["F0"][:2 * F]
            # the teacher's F0 has 2 values per frame (interleaved voiced/unvoiced channels in the
            # training code); take the first channel, which is what the model predicts at even indices
            pchip, tchip = pieces(pf0[0::2], r["pred_dur"], F), pieces(tf0[0::2], r["pred_dur"], F)
            pos = 0
            for n_ph, tone in syllables(r["ps"]):
                if tone == 0:
                    pos += n_ph
                    continue
                seg = slice(pos, pos + n_ph)
                if A.self_test:
                    seg_p, seg_t = np.concatenate(pchip[seg]), np.concatenate(tchip[seg])
                    ctrl["pos"].append(stats(seg_t, seg_t))            # identity: must be perfect
                    ctrl["neg"].append(stats(seg_t[::-1].copy(), seg_t))  # contour reversed in time
                    pos += n_ph
                    continue
                st = stats(np.concatenate(pchip[seg]), np.concatenate(tchip[seg]))
                if st:
                    st.update(tone=tone, n_ph=n_ph, agree=bool(same_direction(st["slope_b"], st["slope_a"])),
                              text=r["text"][:24])
                    res.append(st)
                pos += n_ph
    if A.self_test:
        out = {}
        for k, v in ctrl.items():
            v = [x for x in v if x]
            out[k] = dict(n=len(v),
                          slope_agree=round(float(np.mean([x["slope_a"] is not None and x["r"] >= -1 for x in v]
                                                          if v else [0])), 4),
                          r_mean=round(float(np.mean([x["r"] for x in v])), 4),
                          rms_st=round(float(np.mean([x["rms_st"] for x in v])), 3))
        # explicit direction check (same_direction is what the gate really uses)
        pos_ok = neg_ok = 0
        for k, v in (("pos", ctrl["pos"]), ("neg", ctrl["neg"])):
            v = [x for x in v if x]
            n = sum(1 for x in v if same_direction(x["slope_b"], x["slope_a"]))
            if k == "pos":
                pos_ok = n / max(len(v), 1)
            else:
                neg_ok = 1 - n / max(len(v), 1)
        verdict = dict(positive_control_agreement=round(pos_ok, 4), negative_control_agreement=round(neg_ok, 4),
                       pos_ok=pos_ok >= 0.99, neg_ok=neg_ok >= 0.90,
                       identity_r=out["pos"]["r_mean"], negative_r=out["neg"]["r_mean"])
        summary = dict(bucket=A.bucket, self_test=verdict, n_syllables=len([x for x in ctrl["pos"] if x]),
                       gate="pos >=0.99 and neg >=0.90, else the metric itself is broken")
        print(json.dumps(summary, indent=1, ensure_ascii=False))
        bad = not (verdict["pos_ok"] and verdict["neg_ok"])
        sys.exit(1 if bad else 0)
    agree = float(np.mean([x["agree"] for x in res]))
    by_tone = {}
    for x in res:
        d = by_tone.setdefault(x["tone"], [0, 0])
        d[0] += 1
        d[1] += int(x["agree"])
    summary = dict(bucket=A.bucket, utterances=len(rows), syllables=len(res),
                   slope_agree=round(agree, 4),
                   tone_error_rate=round(1 - agree, 4),
                   contour_r_mean=round(float(np.mean([x["r"] for x in res])), 4),
                   rms_st=round(float(np.mean([x["rms_st"] for x in res])), 3),
                   per_tone={t: dict(n=v[0], agree=round(v[1] / v[0], 4)) for t, v in sorted(by_tone.items())},
                   gate="tone_error_rate <= 0.03 (G3)")
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    worst = sorted(res, key=lambda x: x["r"])[:3]
    for w in worst:
        print(f"worst r={w['r']:.3f} tone {w['tone']} slope student {w['slope_a']:+.4f} teacher {w['slope_b']:+.4f} {w['text']}")
    if A.out:
        os.makedirs(os.path.dirname(os.path.join(ROOT, A.out)), exist_ok=True)
        json.dump(dict(summary=summary, rows=res), open(os.path.join(ROOT, A.out), "w"), indent=1)
        print("wrote", A.out)


if __name__ == "__main__":
    main()
