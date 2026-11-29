#!/usr/bin/env python
"""English WER for synthesized audio (the instrument the release was missing).

Why this file exists (2026-11-29, reference/research/hf-release-readiness.md P0-3):
every "English CER" in out/eval/* came from a *Chinese* ASR (Paraformer-zh). A Chinese
ASR has no English vocabulary, so that number is not English intelligibility -- it is
noise with a percentage sign. This script measures English with an English ASR
(Whisper large-v3, mlx) and reports WER with the official Whisper normalizer, so the
number can be compared with Kokoro / Piper / published tables.

Design:
  * reference = manifest 'ref' (already normalized at corpus time; we normalize again
    with Whisper's EnglishTextNormalizer so hyp and ref live in the same space);
  * corpus WER = sum(edits) / sum(ref words)  (the standard, length-weighted number);
  * mean/median per-utterance WER and a bootstrap CI over utterances (the same
    protocol family as the rest of the repo: paired by sentence, CI reported);
  * --which student,teacher both arms in ONE process, same model, same options.

Run (mlx env; NOT the training venv):
  ~/miniconda3/envs/ai/bin/python scripts/asr_en_wer.py \
      --manifest out/eval/g3/manifest.jsonl --bucket en --which student,teacher \
      --out out/eval/g3/wer_en.json

Notes:
  * Whisper normalizer is not a full number verbalizer: "$1,234.50" stays "$1234.50".
    That is applied to BOTH arms, so the student-vs-teacher comparison is fair; the
    absolute value keeps a small, documented bias on numeric sentences.
  * temperature=0 + condition_on_previous_text=False for reproducibility; a single
    greedy decode per utterance (no fallback ladder, so a failure shows up as a bad
    score instead of a hidden retry).
"""
import argparse
import json
import os
import sys

import numpy as np
import soundfile as sf

WHISPER_DIR = os.environ.get(
    "WHISPER_MLX",
    os.path.expanduser(
        "~/.cache/huggingface/hub/models--mlx-community--whisper-large-v3-mlx/snapshots"
    ),
)


def resolve_model(model):
    if model and os.path.exists(os.path.join(model, "config.json")):
        return model
    subs = []
    if os.path.isdir(model):
        subs = [os.path.join(model, d) for d in sorted(os.listdir(model))]
        subs = [d for d in subs if os.path.exists(os.path.join(d, "config.json"))]
    assert subs, f"no whisper snapshot with config.json under {model!r}"
    return subs[-1]


def words(text, normalize):
    return normalize(text).split()


def edit_distance(ref, hyp):
    """Levenshtein on word lists (substitution/insertion/deletion each cost 1)."""
    if not ref:
        return len(hyp)
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i]
        for j, h in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h)))
        prev = cur
    return prev[-1]


def bootstrap_ci(values, weights, n=2000, seed=20261129):
    """Utterance-level bootstrap of the corpus WER (sum edits / sum ref words)."""
    rng = np.random.default_rng(seed)
    vals = np.asarray(values, dtype=np.float64)
    wts = np.asarray(weights, dtype=np.float64)
    k = len(vals)
    if k == 0:
        return None
    out = np.empty(n)
    for i in range(n):
        idx = rng.integers(0, k, k)
        out[i] = vals[idx].sum() / max(wts[idx].sum(), 1e-9)
    lo, hi = np.percentile(out, [2.5, 97.5])
    return [float(lo), float(hi)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True, help="jsonl with ref + student_wav/teacher_wav")
    ap.add_argument("--bucket", default="en", choices=["en", "zh", "cs"])
    ap.add_argument("--which", default="student,teacher")
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--model", default=WHISPER_DIR)
    ap.add_argument("--language", default="en")
    A = ap.parse_args()

    import mlx_whisper
    from whisper.normalizers import EnglishTextNormalizer

    norm = EnglishTextNormalizer()
    model = resolve_model(A.model)
    rows = [json.loads(l) for l in open(A.manifest, encoding="utf-8")]
    rows = [r for r in rows if r.get("bucket") == A.bucket]
    if A.limit:
        rows = rows[: A.limit]
    assert rows, f"no {A.bucket} rows in {A.manifest}"

    report = {"manifest": A.manifest, "bucket": A.bucket, "model": model,
              "language": A.language, "n": len(rows), "arms": {}}

    for arm in A.which.split(","):
        key = f"{arm}_wav"
        per = []
        for i, r in enumerate(rows):
            wav_path = r[key]
            if not os.path.exists(wav_path):
                raise SystemExit(f"missing audio: {wav_path}")
            hyp = mlx_whisper.transcribe(
                wav_path, path_or_hf_repo=model, language=A.language,
                task="transcribe", temperature=0.0, condition_on_previous_text=False,
                word_timestamps=False,
            )["text"]
            ref_w = words(r["ref"], norm)
            hyp_w = words(hyp, norm)
            d = edit_distance(ref_w, hyp_w)
            per.append({"idx": r.get("idx"), "ref_words": len(ref_w), "edits": d,
                        "wer": d / max(len(ref_w), 1), "ref": r["ref"], "hyp": hyp})
            if (i + 1) % 25 == 0:
                print(f"[{arm}] {i+1}/{len(rows)} "
                      f"corpus_wer={sum(p['edits'] for p in per)/sum(p['ref_words'] for p in per):.4f}",
                      flush=True)

        tot_edits = sum(p["edits"] for p in per)
        tot_ref = sum(p["ref_words"] for p in per)
        vals = [p["wer"] for p in per]
        wts = [p["ref_words"] for p in per]
        report["arms"][arm] = {
            "corpus_wer": tot_edits / max(tot_ref, 1),
            "mean_utterance_wer": float(np.mean(vals)),
            "median_utterance_wer": float(np.median(vals)),
            "p90_utterance_wer": float(np.percentile(vals, 90)),
            "ci95_corpus_wer": bootstrap_ci([p["edits"] for p in per], wts),
            "ref_words": tot_ref,
            "utterances": per,
        }
        print(f"[{arm}] DONE corpus_wer={report['arms'][arm]['corpus_wer']*100:.2f}% "
              f"mean={report['arms'][arm]['mean_utterance_wer']*100:.2f}% "
              f"CI={[round(x*100,2) for x in report['arms'][arm]['ci95_corpus_wer']]}",
              flush=True)

    # paired delta (student - teacher), same sentences: bootstrap over utterances
    if "student" in report["arms"] and "teacher" in report["arms"]:
        d = [s["wer"] - t["wer"] for s, t in zip(report["arms"]["student"]["utterances"],
                                                report["arms"]["teacher"]["utterances"])]
        rng = np.random.default_rng(20261129)
        boots = [float(np.mean(rng.choice(d, len(d), replace=True))) for _ in range(2000)]
        report["paired_delta_student_minus_teacher"] = {
            "mean": float(np.mean(d)),
            "ci95": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
            "wins": int(sum(1 for x in d if x < 0)),
            "n": len(d),
        }

    os.makedirs(os.path.dirname(os.path.abspath(A.out)), exist_ok=True)
    with open(A.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("WROTE", A.out)


if __name__ == "__main__":
    main()
