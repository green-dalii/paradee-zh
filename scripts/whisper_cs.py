"""Code-switch ASR round-trip gate (plan gate 3): Chinese CER *and* English word recall.

Paraformer-zh cannot be used for this: it turns "Colourful" into "color风" (measured 21.1% CER,
6 of 6 voices) because it translates in-sentence English instead of transcribing it. Whisper
large-v3 with language="zh" does transcribe the Latin words, so it is the only tool that can check
the failure mode we care about -- the teacher reading "latency" as "拉腾西" would keep CER low but
drop English word recall to 0.

Two independent numbers per utterance:
  cer            character error rate on normalised Chinese+Latin text (must be < 8%)
  latin_recall   fraction of the reference's Latin words that appear in the hypothesis
                 (case-insensitive, trailing s/es/ed/ing tolerated) -- must be 1.0

Runs in the conda `ai` env (mlx-whisper lives there):
    ~/miniconda3/envs/ai/bin/python scripts/whisper_cs.py --manifest M.jsonl --out R.json

Manifest rows: {"wav": path, "ref": text} (optionally "ref_norm", "group").
"""
import argparse, json, os, re
import numpy as np, soundfile as sf

WHISPER_DIR = os.environ.get(
    "WHISPER_MLX", os.path.expanduser("~/.cache/huggingface/hub/models--mlx-community--whisper-large-v3-mlx/snapshots"))
LATIN = re.compile(r"[A-Za-z][A-Za-z'\-]*")
PUNCT = re.compile(r"[\s，。、！？；：“”‘’（）《》【】…—·,.!?;:\"'()\[\]<>~`|/\\-]")
# Whisper large-v3 frequently emits Traditional Chinese for Mandarin audio ("團隊/晚點/處理"),
# which against a Simplified reference inflates CER badly (measured 0.438 -> 0.0 on one clip).
_CC = None


def t2s(s):
    global _CC
    if _CC is None:
        from opencc import OpenCC
        _CC = OpenCC("t2s")
    return _CC.convert(s)


def norm(s):
    s = t2s(s).lower()
    s = PUNCT.sub("", s)
    return "".join(c for c in s if "\u4e00" <= c <= "\u9fff" or c.isalnum())


def edit_distance(a, b):
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def latin_words(s):
    return [w.lower().strip("'-") for w in LATIN.findall(s) if len(w.strip("'-")) >= 2]


def recall(ref, hyp):
    r = latin_words(ref)
    if not r:
        return None, [], []
    h = set(latin_words(hyp))
    # tolerate inflection: "checks"/"checked"/"checking" count for "check"
    def hit(w):
        if w in h:
            return True
        for suf in ("s", "es", "ed", "ing", "d"):
            if w + suf in h:
                return True
            if w.endswith(suf) and w[: -len(suf)] in h:
                return True
        return False
    found = [w for w in r if hit(w)]
    return len(found) / len(r), r, [w for w in r if w not in found]


def read16k(path):
    wav, sr = sf.read(path, dtype="float32", always_2d=False)
    if wav.ndim > 1:
        wav = wav.mean(1)
    if sr != 16000:
        import librosa
        wav = librosa.resample(wav, orig_sr=sr, target_sr=16000)
    return np.ascontiguousarray(wav, dtype=np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--model", default=WHISPER_DIR)
    ap.add_argument("--group-key", default="group")
    ap.add_argument("--max-cer", type=float, default=0.08)
    ap.add_argument("--min-recall", type=float, default=1.0)
    A = ap.parse_args()
    import mlx_whisper
    model = A.model
    if model.endswith("snapshots") or not os.path.exists(os.path.join(model, "config.json")):
        # pick the single cached snapshot directory
        subs = [os.path.join(model, d) for d in os.listdir(model)] if os.path.isdir(model) else []
        subs = [d for d in subs if os.path.exists(os.path.join(d, "config.json"))]
        assert subs, f"no whisper snapshot found from {A.model!r}; set WHISPER_MLX to the snapshot dir"
        model = subs[0]
    rows = [json.loads(l) for l in open(A.manifest, encoding="utf-8")]
    out = []
    for r in rows:
        wav = read16k(r["wav"])
        hyp = mlx_whisper.transcribe(wav, path_or_hf_repo=model, language="zh", task="transcribe",
                                     condition_on_previous_text=False, temperature=0.0)["text"]
        ref = r.get("ref_norm") or r["ref"]
        nr, nh = norm(ref), norm(hyp)
        row = dict(r)
        row.update(hyp=hyp.strip(), cer=round(edit_distance(nr, nh) / max(len(nr), 1), 4))
        rec, terms, missed = recall(ref, hyp)
        row.update(latin_recall=rec, latin_terms=terms, latin_missed=missed)
        out.append(row)
    groups = {}
    for r in out:
        groups.setdefault(r.get(A.group_key) or "_all", []).append(r)
    summary = {}
    for g, rs in groups.items():
        cers = np.array([r["cer"] for r in rs])
        recs = [r["latin_recall"] for r in rs if r["latin_recall"] is not None]
        d = dict(n=len(rs), cer_mean=round(float(cers.mean()), 4), cer_p90=round(float(np.percentile(cers, 90)), 4),
                 cer_ok=int((cers <= A.max_cer).sum()),
                 latin_rows=len(recs))
        if recs:
            d.update(latin_recall_mean=round(float(np.mean(recs)), 4),
                     latin_recall_full=int(sum(1 for x in recs if x >= A.min_recall)),
                     missed_terms=[r["latin_missed"] for r in rs if r["latin_missed"]][:10])
        d["pass"] = bool(d["cer_ok"] == len(rs) or (d.get("latin_recall_full", 0) == len(recs) and d["cer_mean"] <= A.max_cer))
        summary[g] = d
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    if A.out:
        json.dump(dict(summary=summary, rows=out), open(A.out, "w"), indent=1, ensure_ascii=False)
        print("wrote", A.out)
    for r in sorted(out, key=lambda x: -(x["latin_recall"] if x["latin_recall"] is not None else 1))[:3]:
        print(f"WORST recall={r['latin_recall']} cer={r['cer']:.3f} missed={r['latin_missed']}\n"
              f"  ref: {r['ref']}\n  hyp: {r['hyp']}")


if __name__ == "__main__":
    main()
