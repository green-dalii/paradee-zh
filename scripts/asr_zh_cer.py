"""Chinese CER (character error rate) with sherpa-onnx + Paraformer-zh int8.

Why this lives in a separate file run by another interpreter: sherpa-onnx is installed in
~/miniconda3/envs/ai, while training/G2P run in vendor/paradee/training/.venv. Mixing them
would drag onnxruntime versions around, so this script only needs sherpa_onnx + soundfile +
librosa and is invoked as:

    ~/miniconda3/envs/ai/bin/python scripts/asr_zh_cer.py --manifest M.jsonl --out R.json

Manifest = JSONL of {"wav": path, "ref": text, ...}; extra keys (voice, idx) are echoed back.
Input wav may be any sample rate: it is resampled to 16 kHz (the Paraformer-zh front end).

Three measurement disciplines from plan section 10, all enforced here:
  1. one wav per utterance (never decode a whole concatenated file -- that alone was 20.5% vs 3.2%)
  2. normalise both sides before comparison (raw CER 33% -> 7% on the same audio)
  3. character-level Levenshtein, not jiwer's space tokenizer (Chinese has no spaces)

usage:
  asr_zh_cer.py --manifest out/voice_ab/manifest.jsonl --out out/voice_ab/cer.json
  asr_zh_cer.py --manifest m.jsonl --group-key voice      # per-group summary
"""
import argparse, json, os, re, sys
import numpy as np
import soundfile as sf

MODEL_DIR = os.environ.get(
    "PARAFORMER_DIR",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 "models/eval/sherpa-onnx-paraformer-zh-2023-09-14"))

# --- normalisation (plan section 10) ---------------------------------------
PUNCT = re.compile(r"[\s，。、！？；：“”‘’（）《》【】…—·,.!?;:\"'()\[\]<>~`|/\\-]")
def norm_zh(s):
    """Keep CJK + latin alphanumerics only, lower-case latin, drop everything else."""
    s = s.lower()
    s = PUNCT.sub("", s)
    # keep hanzi, ascii letters/digits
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

def cer(ref, hyp):
    r, h = norm_zh(ref), norm_zh(hyp)
    return edit_distance(r, h) / max(len(r), 1), r, h

def load_recognizer(model_dir=MODEL_DIR, threads=4):
    import sherpa_onnx
    onnx = os.path.join(model_dir, "model.int8.onnx")
    if not os.path.exists(onnx):
        onnx = os.path.join(model_dir, "model.onnx")
    assert os.path.exists(onnx), f"no Paraformer onnx under {model_dir}"
    return sherpa_onnx.OfflineRecognizer.from_paraformer(
        paraformer=onnx,
        tokens=os.path.join(model_dir, "tokens.txt"),
        num_threads=threads,
        sample_rate=16000,
        feature_dim=80,
        decoding_method="greedy_search",
        debug=False,
    )

def read16k(path):
    import librosa
    wav, sr = sf.read(path, dtype="float32", always_2d=False)
    if wav.ndim > 1:
        wav = wav.mean(1)
    if sr != 16000:
        wav = librosa.resample(wav, orig_sr=sr, target_sr=16000)
    return np.ascontiguousarray(wav, dtype=np.float32)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--model-dir", default=MODEL_DIR)
    ap.add_argument("--group-key", default="voice")
    ap.add_argument("--threads", type=int, default=4)
    A = ap.parse_args()
    rows = [json.loads(l) for l in open(A.manifest, encoding="utf-8")]
    rec = load_recognizer(A.model_dir, A.threads)
    out = []
    for r in rows:
        wav = read16k(r["wav"])
        s = rec.create_stream()
        s.accept_waveform(16000, wav)
        rec.decode_stream(s)
        hyp = s.result.text
        c, nr, nh = cer(r.get("ref_norm") or r["ref"], hyp)
        r = dict(r); r.update(hyp=hyp, cer=round(c, 4), ref_norm=nr, hyp_norm=nh)
        out.append(r)
    groups = {}
    for r in out:
        groups.setdefault(r.get(A.group_key, "_all"), []).append(r)
    summary = {}
    for g, rs in groups.items():
        cs = np.array([r["cer"] for r in rs])
        summary[g] = dict(n=len(rs), cer_mean=round(float(cs.mean()), 4),
                          cer_median=round(float(np.median(cs)), 4),
                          cer_p90=round(float(np.percentile(cs, 90)), 4),
                          perfect=int((cs == 0).sum()), worst=round(float(cs.max()), 4))
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    if A.out:
        json.dump(dict(summary=summary, rows=out), open(A.out, "w"), indent=1, ensure_ascii=False)
        print("wrote", A.out)
    # show the worst three so failures are visible, not just averaged away
    for r in sorted(out, key=lambda x: -x["cer"])[:3]:
        print(f"WORST cer={r['cer']:.3f} {os.path.basename(os.path.dirname(r['wav']))}\n"
              f"  ref: {r['ref_norm']}\n  hyp: {r['hyp_norm']}")

if __name__ == "__main__":
    main()
