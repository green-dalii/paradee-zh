#!/usr/bin/env python3
"""Colab GPU runner for Benchmark v3 (Issue #20): evaluate large & rival TTS models on Seed-TTS-Eval.

Runs the exact same deterministic `Seed-TTS-Eval` subset (`seed_eval_400.jsonl`, seed=20270101)
with `faster-whisper` (`large-v3`, GPU fp16) + `Paraformer-zh` + Microsoft `DNSMOS P.835` (`SIG/BAK/OVRL`)
+ unranked `UTMOS22` on NVIDIA T4 / L4 / A100 GPUs in Google Colab.

Supported rival arms (pass `--arms`):
  - `qwen3_17b`   : Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice (Vivian / Ryan)
  - `qwen3_06b`   : Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice (Vivian / Ryan)
  - `voxcpm15`    : openbmb/VoxCPM1.5
  - `cosyvoice2`  : FunAudioLLM/CosyVoice2-0.5B
  - `mili_tts`    : kevinzhow/mili-tts (pure-Rust CLI binary via cargo / release)

Example (Colab T4 / L4):
  python scripts/colab_bench_v3.py --prepare-only --n-zh 100 --n-en 100 --out /content/bench_v3/set.jsonl
  python scripts/colab_bench_v3.py --score-gpu --dir /content/bench_v3/qwen3_17b
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import bench_v3_eval as b3
import fair_eval as fe


def score_arm_gpu(arm_dir: Path, device: str = "cuda", compute_type: str = "float16", limit_per_lang: int = 0):
    """Fast GPU scorer for Colab using faster-whisper large-v3 + Paraformer-zh + DNSMOS P.835."""
    import onnxruntime as ort
    from faster_whisper import WhisperModel
    import asr_zh_cer

    manifest_path = arm_dir / "manifest.jsonl"
    if not manifest_path.exists():
        raise SystemExit(f"missing {manifest_path}")
    all_rows = [json.loads(l) for l in open(manifest_path, encoding="utf-8") if l.strip()]
    if limit_per_lang > 0:
        rows = (
            [r for r in all_rows if r["lang"] == "zh"][:limit_per_lang]
            + [r for r in all_rows if r["lang"] == "en"][:limit_per_lang]
        )
    else:
        rows = all_rows

    out_jsonl = arm_dir / "scores_v3.jsonl"
    done_by_id = {}
    if out_jsonl.exists():
        for l in open(out_jsonl, encoding="utf-8"):
            if l.strip():
                rec = json.loads(l)
                done_by_id[rec["id"]] = rec
    todo = [r for r in rows if r["id"] not in done_by_id]
    if not todo:
        print(f"[score-gpu {arm_dir.name}] all {len(rows)} rows already scored")
        return

    para = asr_zh_cer.load_recognizer(threads=4)
    wh = WhisperModel("large-v3", device=device, compute_type=compute_type)
    dns_path = ROOT / "models/eval/dnsmos/sig_bak_ovr.onnx"
    if not dns_path.exists():
        from huggingface_hub import hf_hub_download
        dns_path = Path(hf_hub_download("anchor-flux/dnsmos-onnx", "sig_bak_ovr.onnx", local_dir=str(ROOT / "models/eval/dnsmos")))
    dns_sess = ort.InferenceSession(str(dns_path), providers=["CPUExecutionProvider"])

    def wh_transcribe(wav_path: str, lang: str) -> str:
        segs, _ = wh.transcribe(wav_path, language=lang, beam_size=1, temperature=0.0, condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segs).strip()

    t0 = time.perf_counter()
    with open(out_jsonl, "a", encoding="utf-8") as fout:
        for idx, r in enumerate(todo, 1):
            w16, dur_s = b3._read16k(r["wav"])
            sig, bak, ovrl = b3._dnsmos_score(dns_sess, w16)
            rec = {
                "id": r["id"],
                "source_id": r.get("source_id", ""),
                "lang": r["lang"],
                "text": r["text"],
                "dur_s": round(dur_s, 3),
                "dnsmos_sig": round(sig, 4),
                "dnsmos_bak": round(bak, 4),
                "dnsmos_ovrl": round(ovrl, 4),
                "utmos22_unranked": None,
            }
            if r["lang"] == "zh":
                s = para.create_stream()
                s.accept_waveform(16000, w16)
                para.decode_stream(s)
                hyp_para = s.result.text.strip()
                mp = b3.score_zh_multi(r["text"], hyp_para)
                hyp_wh = wh_transcribe(r["wav"], "zh")
                mw = b3.score_zh_multi(r["text"], hyp_wh)
                rec.update(
                    hyp_para=hyp_para,
                    para_cer=round(float(mp["hanzi_cer"]), 5),
                    para_edits=int(mp["hanzi_edits"]),
                    ref_len=int(mp["hanzi_len"]),
                    para_pinyin_per=round(float(mp["pinyin_tone_per"]), 5),
                    para_subst_per=round(float(mp["subst_per"]), 5),
                    hyp_whisper=hyp_wh,
                    whisper_cer=round(float(mw["hanzi_cer"]), 5),
                    whisper_edits=int(mw["hanzi_edits"]),
                    whisper_pinyin_per=round(float(mw["pinyin_tone_per"]), 5),
                    whisper_subst_per=round(float(mw["subst_per"]), 5),
                )
            elif r["lang"] == "en":
                hyp_en = wh_transcribe(r["wav"], "en")
                wer, ed, rlen = fe.score_utterance(r["text"], hyp_en, "en")
                rec.update(hyp_whisper=hyp_en, en_wer=round(wer, 5), en_edits=ed, en_ref_words=rlen)
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fout.flush()
            if idx % 25 == 0 or idx == len(todo):
                print(f"[score-gpu {arm_dir.name}] {len(done_by_id)+idx}/{len(rows)} ({time.perf_counter()-t0:.1f}s)", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description="Colab GPU Benchmark v3 helper")
    ap.add_argument("--prepare-only", action="store_true")
    ap.add_argument("--score-gpu", action="store_true")
    ap.add_argument("--dir", dest="arm_dir", default="")
    ap.add_argument("--seed-dir", default="data/bench_v3/seed_tts_eval")
    ap.add_argument("--out", default="data/bench_v3/seed_eval_400.jsonl")
    ap.add_argument("--n-zh", type=int, default=200)
    ap.add_argument("--n-en", type=int, default=200)
    ap.add_argument("--limit-per-lang", type=int, default=0)
    ap.add_argument("--device", default="cuda")
    A = ap.parse_args()
    if A.prepare_only:
        b3.prepare_seed_eval(Path(A.seed_dir), Path(A.out), A.n_zh, A.n_en)
        return 0
    if A.score_gpu:
        score_arm_gpu(Path(A.arm_dir), device=A.device, limit_per_lang=A.limit_per_lang)
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
