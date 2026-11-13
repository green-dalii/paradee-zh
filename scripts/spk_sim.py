"""Speaker similarity (CAM++ / 3D-Speaker, ONNX via sherpa-onnx) and its self-similarity baseline.

Plan section 10 requires reporting a *baseline* next to the absolute number: CAM++ already scores
only ~0.91-0.93 between two different sentences by the same speaker, and 0.325 across speakers, so
"student vs teacher >= 0.95" is only meaningful relative to "teacher vs teacher on another sentence".
This script always prints both:

    self_sim    mean cosine between different sentences of the SAME group (the ceiling for any
                cross-condition comparison, e.g. teacher self-similarity)
    vs_ref      mean cosine between each student wav and its paired teacher reference wav
    ratio       vs_ref / self_sim   (use this, not the raw cosine)

Runs in the conda `ai` env (sherpa-onnx lives there, not in the training venv):
    ~/miniconda3/envs/ai/bin/python scripts/spk_sim.py --manifest M.jsonl --out R.json

Manifest rows: {"wav": path, "ref_wav": path (optional), "group": label (optional)}.
Anything may be 16k/24k/mono/stereo -- it is resampled to 16 kHz here.
"""
import argparse, json, os
import numpy as np, soundfile as sf

DEFAULT_MODEL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "models/eval/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx")


def read16k(path):
    wav, sr = sf.read(path, dtype="float32", always_2d=False)
    if wav.ndim > 1:
        wav = wav.mean(1)
    if sr != 16000:
        from math import gcd
        from scipy.signal import resample_poly
        g = gcd(int(sr), 16000)
        wav = resample_poly(wav, 16000 // g, int(sr) // g).astype(np.float32)
    return np.ascontiguousarray(wav, dtype=np.float32)


def load_extractor(model=DEFAULT_MODEL, threads=2):
    import sherpa_onnx
    cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=model, num_threads=threads)
    return sherpa_onnx.SpeakerEmbeddingExtractor(cfg)


def embed(ex, wav16):
    s = ex.create_stream()
    s.accept_waveform(16000, wav16)
    s.input_finished()
    e = np.asarray(ex.compute(s), dtype=np.float32)
    return e / max(np.linalg.norm(e), 1e-8)


def cos(a, b):
    return float((a * b).sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--group-key", default="group", help="row field used as the group label (default: group)")
    A = ap.parse_args()
    ex = load_extractor(A.model, A.threads)
    rows = [json.loads(l) for l in open(A.manifest, encoding="utf-8")]
    emb, cache = {}, {}

    def get(path):
        if path not in emb:
            cache[path] = read16k(path)
            emb[path] = embed(ex, cache[path])
        return emb[path]

    out = []
    for r in rows:
        e = get(r["wav"])
        row = dict(r)
        if r.get("ref_wav"):
            row["cos_vs_ref"] = round(cos(e, get(r["ref_wav"])), 4)
        out.append(row)

    # self-similarity baseline: all pairs inside a group, excluding the same file
    groups = {}
    for r in out:
        groups.setdefault(r.get(A.group_key) or "_all", []).append(r)
    summary = {}
    for g, rs in groups.items():
        paths = [r["wav"] for r in rs]
        vals = []
        for i in range(len(paths)):
            for j in range(i + 1, len(paths)):
                vals.append(cos(get(paths[i]), get(paths[j])))
        vs = [r["cos_vs_ref"] for r in rs if "cos_vs_ref" in r]
        d = dict(n=len(rs), self_sim_pairs=len(vals),
                 self_sim_mean=round(float(np.mean(vals)), 4) if vals else None,
                 self_sim_min=round(float(np.min(vals)), 4) if vals else None,
                 self_sim_max=round(float(np.max(vals)), 4) if vals else None)
        if vs:
            d.update(vs_ref_mean=round(float(np.mean(vs)), 4), vs_ref_min=round(float(np.min(vs)), 4),
                     vs_ref_max=round(float(np.max(vs)), 4),
                     ratio=(round(float(np.mean(vs)) / max(float(np.mean(vals)), 1e-6), 4)
                            if vals else None))
        summary[g] = d
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    if A.out:
        json.dump(dict(summary=summary, rows=out), open(A.out, "w"), indent=1, ensure_ascii=False)
        print("wrote", A.out)


if __name__ == "__main__":
    main()
