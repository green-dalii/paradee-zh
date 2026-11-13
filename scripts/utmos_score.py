"""UTMOS22 (strong) naturalness score from an ONNX graph -- onnxruntime only, no torch.hub.

Why: torch.hub cannot download the reference implementation on this network (github raw ~1.9 KB/s),
and the ONNX export needs no tokenizer/wav2vec2 code. Input is the raw waveform at 16 kHz
(shape [batch, time], float32), output is one MOS per clip.

Chinese caveat (plan section 10, measured earlier): UTMOS was trained mostly on English ratings, so
for Chinese the absolute value is meaningless -- the v1.1-zh teacher itself only scores 3.4-4.2 while
English Kokoro scores 4.38-4.52. Use it only to compare a student against the teacher on the SAME
sentence, and always on 3-10 s clips (long concatenations pull the score down).

usage:
  utmos_score.py --manifest M.jsonl [--out R.json] [--group-key voice]
  utmos_score.py --wav a.wav b.wav ...
Run with either interpreter that has onnxruntime + soundfile (the training venv has both).
"""
import argparse, json, os
import numpy as np, soundfile as sf, onnxruntime as ort

MODEL = os.environ.get("UTMOS_ONNX", os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models/eval/utmos22_strong.onnx"))

def load_session(model=MODEL, threads=4):
    so = ort.SessionOptions(); so.intra_op_num_threads = threads; so.inter_op_num_threads = 1
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return ort.InferenceSession(model, so, providers=["CPUExecutionProvider"])

def read16k(path):
    """UTMOS's front end is 16 kHz; resample with polyphase (no librosa dependency here)."""
    wav, sr = sf.read(path, dtype="float32", always_2d=False)
    if wav.ndim > 1:
        wav = wav.mean(1)
    if sr != 16000:
        from math import gcd
        from scipy.signal import resample_poly
        g = gcd(int(sr), 16000)
        wav = resample_poly(wav, 16000 // g, int(sr) // g).astype(np.float32)
    return np.ascontiguousarray(wav, dtype=np.float32)

def score(sess, wav):
    return float(sess.run(["mos"], {"wave": wav[None, :]})[0][0])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default="")
    ap.add_argument("--wav", nargs="*", default=[])
    ap.add_argument("--out", default="")
    ap.add_argument("--group-key", default="voice")
    ap.add_argument("--threads", type=int, default=4)
    A = ap.parse_args()
    sess = load_session(threads=A.threads)
    if A.wav:
        for w in A.wav:
            print(f"{os.path.basename(w)}  mos {score(sess, read16k(w)):.3f}")
        return
    rows = [json.loads(l) for l in open(A.manifest, encoding="utf-8")]
    for r in rows:
        r["mos"] = round(score(sess, read16k(r["wav"])), 4)
    groups = {}
    for r in rows:
        groups.setdefault(r.get(A.group_key, "_all"), []).append(r["mos"])
    summary = {g: dict(n=len(v), mos_mean=round(float(np.mean(v)), 4),
                       mos_median=round(float(np.median(v)), 4),
                       mos_min=round(float(np.min(v)), 4), mos_max=round(float(np.max(v)), 4))
               for g, v in groups.items()}
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    if A.out:
        json.dump(dict(summary=summary, rows=rows), open(A.out, "w"), indent=1, ensure_ascii=False)
        print("wrote", A.out)

if __name__ == "__main__":
    main()
