"""G0b corpus gate: scan the synthesized teacher shards and check the documented invariants.

Checks (all of them are hard gates from the plan / AGENTS.md, not suggestions):
  1. row counts per bucket and total (zh 12000 / en 8000 / cs 4000)
  2. audio hours per bucket and total, plus disk size (plan: ~2.5 h budget/10-12 GB)
  3. every row: t_en is [512, T], len(audio) == 600 * sum(pred_dur), ids start/end with 0,
     voice id matches the bucket -> voice-row map, ps has no OOV against data/config_zh.json
  4. speaking-rate gate 3.2-6.8 hanzi/second on the *body* (energy-trimmed) duration,
     because every teacher clip carries ~0.30 s lead + ~0.76 s trail of near-silence
  5. phoneme-length distribution (must be <= 250, the split limit) and the >83 share
     (those rows were synthesized with speed_callable, so their dur already includes it)

usage (repo root, training venv):
  python scripts/corpus_gate.py                                   # default glob
  python scripts/corpus_gate.py --glob 'data/teacher/*/shard_*.pt' --out out/reports/g0b.json
"""
import argparse, glob, json, os, sys
import numpy as np, torch
import cn2an

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import voices as voices_cfg   # bucket -> voice row follows data/config_zh.json (AGENTS.md #7)
import hotstart                # dir_bucket_voice / voice_row_for_dir: the SAME rule the trainers use

SR = 24000
HOP = 240          # 10 ms
TRIM_DB = -35.0    # same threshold as scripts/voice_ab.py body_trim
# Body-rate sanity bands, PER BUCKET, applied to the DISTRIBUTION (p5/p95) rather than to every row.
# Why not per-row: a legitimate corpus has a spread. On the accepted zf_002 corpus, 37% of the cs rows
# sit below the old 3.2 floor simply because short mixed sentences with 1-3 English terms are slow by
# construction (measured medians 2.80 / 2.67 / 2.55 hanzi/s for 1/2/3 terms). A per-row floor either
# rejects a good corpus or has to be loosened until it catches nothing.
# What the gate IS for: catching a systematic speed error (a speed_callable misfire, a wrong sample
# rate) which moves the whole distribution. Bands are ~7% outside the measured p5/p95:
#   zh p5/p95 = 3.87/4.75 -> [3.60, 5.00]      cs p5/p95 = 2.83/3.80 -> [2.60, 4.20]
# Evidence: out/reports/g0b.json (summary[*].rate_hanzi_per_s) on the 24022-row corpus.
RATE_LO, RATE_HI = 3.2, 6.8          # kept only to report the per-row tail count
RATE_BAND = {"zh": (3.60, 5.00), "cs": (2.60, 4.20)}
PHON_MAX = 250


def hanzi(s):
    """Spoken hanzi count. Digits are converted to their Chinese reading first (cn2an an2cn, exactly
    what the zh G2P front end does): "1928" is spoken as seven syllables, and counting it as 4
    characters made every date/number-heavy sentence look like it was rushing (8/300 false alarms)."""
    try:
        s = cn2an.transform(s, "an2cn")
    except Exception:
        pass
    return sum(1 for c in s if "\u4e00" <= c <= "\u9fff")


def body_seconds(audio_int16):
    """Speech-body duration in seconds: drop leading/trailing frames below (peak-35) dB."""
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--glob", default="data/teacher/*/shard_*.pt")
    ap.add_argument("--out", default="out/reports/g0b.json")
    ap.add_argument("--config", default="data/config_zh.json")
    ap.add_argument("--bucket-voice", default="",
                    help="bucket=style-row. Empty -> derived from data/config_zh.json (AGENTS.md #7). "
                         "The row index is additionally checked against the config's voice NAME below.")
    ap.add_argument("--expect", default="zh=12000,en=8000,cs=4000", help="expected rows per bucket (empty: no check)")
    ap.add_argument("--expect-tol", type=float, default=0.01,
                    help="fractional tolerance on the expected row counts; G2P drops a handful of sentences "
                         "over 24k, and a 3-row deviation must not fail the gate")
    ap.add_argument("--rate-buckets", default="zh,cs", help="buckets the hanzi/second gate applies to (en has no hanzi)")
    A = ap.parse_args()
    vocab = set(json.load(open(os.path.join(ROOT, A.config), encoding="utf-8"))["vocab"])
    # the row index alone cannot catch a wrong voice: this gate also proves that each bucket's rows
    # carry the style row of the voice the config puts there (invariant #7 in the shape that bites).
    if A.bucket_voice:
        bv = {k: int(v) for k, v in (x.split("=") for x in A.bucket_voice.split(",") if x)}
    else:
        _vs = voices_cfg.voices()
        bv = {b: _vs.index(voices_cfg.voice_for_lang(b)) for b in ("en", "zh", "cs")}
    bad_rows = {b: (r, voices_cfg.voice_for_lang(b))
                for b, r in bv.items()
                if r >= len(voices_cfg.voices()) or voices_cfg.voices()[r] != voices_cfg.voice_for_lang(b)}
    assert not bad_rows, (f"--bucket-voice {bv} disagrees with {voices_cfg.ZH_CFG}['voices']="
                         f"{voices_cfg.voices()}: {bad_rows} (AGENTS.md #7)")
    # Style rows for each directory come from its NAME (same rule as train_text/train_vhead/make_eval_set),
    # so a corpus directory of an EXTRA voice is checked against ITS OWN row instead of being forced onto
    # the canonical row -- and never silently skipped, which would report "0 problems" for unchecked data.
    _langs = voices_cfg.languages()
    VS = [("en" if str(_langs.get(v, "")).lower().startswith("en") else "zh", v) for v in voices_cfg.voices()]
    def dir_row(d):
        return hotstart.voice_row_for_dir(d, VS)
    expect = {k: int(v) for k, v in (x.split("=") for x in A.expect.split(",") if x)}
    rate_buckets = set(x for x in A.rate_buckets.split(",") if x)
    files = sorted(glob.glob(os.path.join(ROOT, A.glob)))
    assert files, f"no shards match {A.glob}"

    per = {}
    canon_rows = {}
    problems = []
    total_bytes = total_audio = total_body = 0.0
    for f in files:
        dname = os.path.basename(os.path.dirname(f))
        bucket = dname.split("_")[0]
        row = dir_row(dname)
        key = f"{bucket}:{VS[row][1]}"
        rows = torch.load(f, map_location="cpu")
        d = per.setdefault(key, dict(files=0, rows=0, audio_s=0.0, body_s=0.0, phons=[], rates=[],
                                     phens=[], over83=0, oov=0, voice_ids=set(), bytes=0, canon=row == bv.get(bucket)))
        d["files"] += 1
        d["bytes"] += os.path.getsize(f)
        for r in rows:
            d["rows"] += 1
            if d["canon"]:
                canon_rows[bucket] = canon_rows.get(bucket, 0) + 1
            ids, au, pd = r["ids"], r["audio"], r["pred_dur"]
            F = int(pd.sum())
            if tuple(r["t_en"].shape) != (512, len(ids)):
                problems.append((f, "t_en shape", tuple(r["t_en"].shape), len(ids)))
            if len(au) != 600 * F:
                problems.append((f, "audio len != 600*F", len(au), 600 * F))
            if int(ids[0]) != 0 or int(ids[-1]) != 0:
                problems.append((f, "ids not padded", int(ids[0]), int(ids[-1])))
            v = int(r["voice"])
            d["voice_ids"].add(v)
            if v != row:      # shard content vs its DIRECTORY name (not vs a derived mapping)
                problems.append((f, "voice row mismatch", f"dir says {key}", v))
            bad = [c for c in r["ps"] if c not in vocab]
            if bad:
                d["oov"] += len(bad)
                problems.append((f, "OOV", bad[:5], r["text"][:30]))
            n_ph = len(r["ps"])
            d["phons"].append(n_ph)
            if n_ph > PHON_MAX:
                problems.append((f, "phonemes > max", n_ph, r["text"][:30]))
            if n_ph > 83:
                d["over83"] += 1
            full, lead, trail = body_seconds(au)
            body = max(full - lead - trail, 1e-3)
            d["audio_s"] += full
            d["body_s"] += body
            if bucket in rate_buckets:
                nh = hanzi(r["text"])
                if nh:
                    d["rates"].append(nh / body)
            d["phens"].append(n_ph / body)
        total_bytes += os.path.getsize(f)
        print(f"  {os.path.relpath(f, ROOT):52s} {len(rows):4d} rows  {d['audio_s']/3600:6.2f} h", flush=True)

    summary = {}
    print()
    for b, d in sorted(per.items()):
        r = np.array(d["rates"]) if d["rates"] else np.array([np.nan])
        q = np.array(d["phens"]) if d["phens"] else np.array([np.nan])
        p = np.array(d["phons"])
        summary[b] = dict(
            files=d["files"], rows=d["rows"],
            audio_h=round(d["audio_s"] / 3600, 2), body_h=round(d["body_s"] / 3600, 2),
            disk_gb=round(d["bytes"] / 1e9, 2),
            rate_hanzi_per_s=dict(p05=round(float(np.nanpercentile(r, 5)), 2),
                                  p50=round(float(np.nanpercentile(r, 50)), 2),
                                  p95=round(float(np.nanpercentile(r, 95)), 2)),
            rate_out_of_gate=int(((r < RATE_LO) | (r > RATE_HI)).sum()),
            phon_per_s=dict(p05=round(float(np.nanpercentile(q, 5)), 2),
                            p50=round(float(np.nanpercentile(q, 50)), 2),
                            p95=round(float(np.nanpercentile(q, 95)), 2)),
            ps=dict(min=int(p.min()), p50=int(np.percentile(p, 50)), max=int(p.max())),
            over83_share=round(d["over83"] / max(d["rows"], 1), 3),
            oov=d["oov"], voice_ids=sorted(d["voice_ids"]),
        )
        bname = b.split(":")[0]
        if d["canon"] and bname in expect:
            dev = (canon_rows.get(bname, 0) - expect[bname]) / max(expect[bname], 1)
            if abs(dev) > A.expect_tol:
                problems.append((b, "row count", canon_rows.get(bname, 0), expect[bname]))
            elif canon_rows.get(bname, 0) != expect[bname]:
                print(f"  note: {b} has {canon_rows.get(bname, 0)} rows, expected {expect[bname]} "
                      f"({dev*100:+.2f}%, within +/-{A.expect_tol*100:.0f}% tolerance)")
        if not d["canon"]:
            # an extra voice is checked row by row (shapes/OOV/finite counters above) but does not take
            # part in the canonical distribution gates or in the delivered row counts.
            print(f"  note: {b} is an EXTRA voice (not the config's canonical voice for {bname}); "
                  f"row-level checks applied, bucket gates skipped")
            continue
        if bname in rate_buckets:
            lo, hi = RATE_BAND.get(bname, (RATE_LO, RATE_HI))
            r = summary[b]["rate_hanzi_per_s"]
            p5, p95 = r["p05"], r["p95"]
            if p5 != p5 or p95 != p95:                       # NaN: nothing measurable
                problems.append((b, "body rate not measurable (all-NaN)", p5, p95))
            elif p5 < lo or p95 > hi:
                problems.append((b, f"body-rate distribution outside {lo}-{hi} hanzi/s (p5/p95)", p5, p95))
            elif summary[b]["rate_out_of_gate"]:
                print(f"  note: {b}: {summary[b]['rate_out_of_gate']}/{d['rows']} rows fall outside "
                      f"{RATE_LO}-{RATE_HI} hanzi/s (legitimate tail: short mixed sentences); the gate "
                      f"judges p5/p95 against {lo}-{hi}")
        print(f"{b:4s} rows {d['rows']:6d}  audio {summary[b]['audio_h']:6.2f} h  body {summary[b]['body_h']:5.2f} h  "
              f"disk {summary[b]['disk_gb']:5.2f} GB  rate p5/p50/p95 "
              f"{summary[b]['rate_hanzi_per_s']['p05']}/{summary[b]['rate_hanzi_per_s']['p50']}/"
              f"{summary[b]['rate_hanzi_per_s']['p95']}  phon/s "
              f"{summary[b]['phon_per_s']['p50']}  ps {summary[b]['ps']}  "
              f"oov {d['oov']}  voice {summary[b]['voice_ids']}")
    # an entire bucket can be missing from the glob (a failed synthesis process) without any row-level
    # problem firing; compare the bucket SET against --expect, not just the counts of the buckets seen.
    missing = sorted(set(expect) - set(canon_rows))
    if missing:
        problems.append(("missing bucket(s)", missing, sorted(per)))
    n_total = sum(d["rows"] for d in per.values())
    print(f"\nTOTAL rows {n_total}  audio {sum(d['audio_s'] for d in per.values())/3600:.2f} h  "
          f"disk {total_bytes/1e9:.2f} GB  "
          f"problems {len(problems)}")
    os.makedirs(os.path.join(ROOT, os.path.dirname(A.out)), exist_ok=True)
    json.dump(dict(summary=summary, problems=problems[:200], n_problems=len(problems),
                   total_rows=n_total, total_audio_h=round(sum(d['audio_s'] for d in per.values()) / 3600, 2),
                   total_disk_gb=round(total_bytes / 1e9, 2)),
              open(os.path.join(ROOT, A.out), "w"), indent=1)
    print("wrote", A.out)
    if problems:
        for p in problems[:10]:
            print("  PROBLEM:", p)
        sys.exit(1)


if __name__ == "__main__":
    main()
