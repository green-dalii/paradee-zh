#!/usr/bin/env python3
"""Colab GPU runner for Benchmark v3 (Issue #20): evaluate large & rival TTS models on Seed-TTS-Eval.

Runs the exact same deterministic `Seed-TTS-Eval` subset (`seed_eval_400.jsonl`, seed=20270101,
sha256=`3a048ee3253c2a1c...`) with `faster-whisper` (`large-v3`, GPU fp16) + `Paraformer-zh` +
Microsoft `DNSMOS P.835` (`SIG/BAK/OVRL`) on NVIDIA T4 / L4 / A100 GPUs in Google Colab.

Supported rival arms (`--synth-arm`):
  - `qwen3_17b` : Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice (Vivian / Ryan)
  - `qwen3_06b` : Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice (Vivian / Ryan)
  - `voxcpm15`  : openbmb/VoxCPM1.5
  - `mili_tts`  : kevinzhow/mili-tts (pure-Rust CLI binary via `--mili-cli`)

Quickstart in Google Colab (T4 / L4 / A100):
  !git clone https://github.com/green-dalii/shuo-tts.git && cd shuo-tts
  !pip -q install faster-whisper sherpa-onnx onnxruntime soundfile huggingface_hub qwen-tts voxcpm
  !python scripts/colab_bench_v3.py --prepare-only --out /content/bench_v3/seed_eval_400.jsonl
  !python scripts/colab_bench_v3.py --synth-arm qwen3_17b --set /content/bench_v3/seed_eval_400.jsonl --out-root /content/bench_v3 --limit-per-lang 100
  !python scripts/colab_bench_v3.py --score-gpu --dir /content/bench_v3/qwen3_17b --limit-per-lang 100
  !python scripts/colab_bench_v3.py --summarize --out-root /content/bench_v3 --out /content/bench_v3/colab_v3_summary.json
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import bench_v3_eval as b3
import fair_eval as fe

EXPECTED_SET_SHA16 = "3a048ee3253c2a1c"
PARAFORMER_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
    "sherpa-onnx-paraformer-zh-2023-09-14.tar.bz2"
)


def ensure_seed_meta(seed_dir: Path) -> Path:
    """Download official `zhaochenyang20/seed-tts-eval` meta.lst files if missing."""
    zh_meta = seed_dir / "zh" / "meta.lst"
    en_meta = seed_dir / "en" / "meta.lst"
    if zh_meta.exists() and en_meta.exists():
        return seed_dir
    from huggingface_hub import hf_hub_download

    seed_dir.mkdir(parents=True, exist_ok=True)
    for rel in ("zh/meta.lst", "en/meta.lst"):
        hf_hub_download(
            repo_id="zhaochenyang20/seed-tts-eval",
            repo_type="dataset",
            filename=rel,
            local_dir=str(seed_dir),
        )
    return seed_dir


def ensure_paraformer(model_dir: Path) -> Path:
    """Download Paraformer-zh ONNX bundle if missing (for zero-config Colab scoring)."""
    if (model_dir / "tokens.txt").exists() and (
        (model_dir / "model.int8.onnx").exists() or (model_dir / "model.onnx").exists()
    ):
        return model_dir
    model_dir.parent.mkdir(parents=True, exist_ok=True)
    tar_path = model_dir.parent / "sherpa-onnx-paraformer-zh-2023-09-14.tar.bz2"
    if not tar_path.exists():
        print(f"[colab] downloading Paraformer-zh from {PARAFORMER_URL} ...", flush=True)
        urllib.request.urlretrieve(PARAFORMER_URL, tar_path)
    with tarfile.open(tar_path, "r:bz2") as tf:
        tf.extractall(model_dir.parent)
    return model_dir


def _slice_rows(set_path: Path, limit_per_lang: int) -> list[dict]:
    all_rows = [json.loads(l) for l in open(set_path, encoding="utf-8") if l.strip()]
    if limit_per_lang <= 0:
        return all_rows
    return (
        [r for r in all_rows if r["lang"] == "zh"][:limit_per_lang]
        + [r for r in all_rows if r["lang"] == "en"][:limit_per_lang]
    )


def synth_arm_colab(
    arm: str,
    set_path: Path,
    out_root: Path,
    limit_per_lang: int = 100,
    mili_cli: str = "mili-tts",
    mili_voice: str = "suqing",
) -> Path:
    """Synthesize a rival arm on Colab GPU (with per-WAV resume)."""
    import soundfile as sf

    rows = _slice_rows(set_path, limit_per_lang)
    arm_dir = out_root / arm
    wav_dir = arm_dir / "wav"
    wav_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    audio_s = 0.0
    n_new = 0

    if arm in ("qwen3_17b", "qwen3_06b"):
        import torch
        from qwen_tts import Qwen3TTSModel

        repo = (
            "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"
            if arm == "qwen3_17b"
            else "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"
        )
        print(f"[{arm}] loading {repo} on cuda:0 ...", flush=True)
        model = Qwen3TTSModel.from_pretrained(repo, device_map="cuda:0", dtype=torch.bfloat16)
        for idx, r in enumerate(rows, 1):
            wp = wav_dir / f"{r['id']}.wav"
            if not wp.exists():
                lang_name = "Chinese" if r["lang"] == "zh" else "English"
                spk = "Vivian" if r["lang"] == "zh" else "Ryan"
                wavs, sr = model.generate_custom_voice(text=r["text"], language=lang_name, speaker=spk)
                sf.write(str(wp), wavs[0], sr)
                audio_s += len(wavs[0]) / float(sr)
                n_new += 1
            if idx % 20 == 0 or idx == len(rows):
                print(f"[{arm}] {idx}/{len(rows)} ({time.perf_counter() - t0:.1f}s)", flush=True)

    elif arm == "voxcpm15":
        from voxcpm import VoxCPM

        print("[voxcpm15] loading openbmb/VoxCPM1.5 ...", flush=True)
        model = VoxCPM.from_pretrained("openbmb/VoxCPM1.5")
        sr = getattr(model.tts_model, "sample_rate", 44100)
        for idx, r in enumerate(rows, 1):
            wp = wav_dir / f"{r['id']}.wav"
            if not wp.exists():
                wav = model.generate(text=r["text"])
                sf.write(str(wp), wav, sr)
                audio_s += len(wav) / float(sr)
                n_new += 1
            if idx % 20 == 0 or idx == len(rows):
                print(f"[voxcpm15] {idx}/{len(rows)} ({time.perf_counter() - t0:.1f}s)", flush=True)

    elif arm == "mili_tts":
        for idx, r in enumerate(rows, 1):
            wp = wav_dir / f"{r['id']}.wav"
            if not wp.exists():
                cmd = [mili_cli, "--voice", mili_voice, "--text", r["text"], "--output", str(wp)]
                subprocess.run(cmd, check=True)
                n_new += 1
            if idx % 25 == 0 or idx == len(rows):
                print(f"[mili_tts] {idx}/{len(rows)} ({time.perf_counter() - t0:.1f}s)", flush=True)
    else:
        raise SystemExit(f"unsupported --synth-arm {arm!r} (choose qwen3_17b, qwen3_06b, voxcpm15, mili_tts)")

    wall_s = time.perf_counter() - t0
    with open(arm_dir / "manifest.jsonl", "w", encoding="utf-8") as fm:
        for r in rows:
            fm.write(json.dumps({**r, "wav": str((wav_dir / f"{r['id']}.wav").resolve())}, ensure_ascii=False) + "\n")
    (arm_dir / "synth_stats.json").write_text(
        json.dumps(
            {
                "arm": arm,
                "n": len(rows),
                "n_new": n_new,
                "wall_s": round(wall_s, 2),
                "audio_s": round(audio_s, 2),
                "rtf_x": round(audio_s / wall_s, 2) if wall_s > 0 and audio_s > 0 else None,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[{arm}] manifest written -> {arm_dir / 'manifest.jsonl'} ({wall_s:.1f}s)")
    return arm_dir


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

    para_dir = ensure_paraformer(ROOT / "models/eval/sherpa-onnx-paraformer-zh-2023-09-14")
    para = asr_zh_cer.load_recognizer(model_dir=str(para_dir), threads=4)
    wh = WhisperModel("large-v3", device=device, compute_type=compute_type)
    dns_path = ROOT / "models/eval/dnsmos/sig_bak_ovr.onnx"
    if not dns_path.exists():
        from huggingface_hub import hf_hub_download

        dns_path = Path(
            hf_hub_download(
                "anchor-flux/dnsmos-onnx", "sig_bak_ovr.onnx", local_dir=str(ROOT / "models/eval/dnsmos")
            )
        )
    dns_sess = ort.InferenceSession(str(dns_path), providers=["CPUExecutionProvider"])

    def wh_transcribe(wav_path: str, lang: str) -> str:
        segs, _ = wh.transcribe(
            wav_path, language=lang, beam_size=1, temperature=0.0, condition_on_previous_text=False
        )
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
                print(
                    f"[score-gpu {arm_dir.name}] {len(done_by_id)+idx}/{len(rows)} ({time.perf_counter()-t0:.1f}s)",
                    flush=True,
                )


def summarize_colab(out_root: Path, out_json: Path) -> None:
    """Aggregate all scored arms under `out_root` into one compact JSON summary."""
    summary = {"protocol": "Benchmark v3 (Seed-TTS-Eval + Dual-ASR + DNSMOS P.835)", "arms": {}}
    for sp in sorted(out_root.glob("*/scores_v3.jsonl")):
        arm = sp.parent.name
        rows = [json.loads(l) for l in open(sp, encoding="utf-8") if l.strip()]
        zh = [r for r in rows if r["lang"] == "zh"]
        en = [r for r in rows if r["lang"] == "en"]
        entry: dict = {"n_zh": len(zh), "n_en": len(en)}
        if zh:
            z_len = sum(r["ref_len"] for r in zh)
            entry["zh"] = {
                "para_cer_pct": round(100.0 * sum(r["para_edits"] for r in zh) / max(z_len, 1), 2),
                "whisper_cer_pct": round(100.0 * sum(r["whisper_edits"] for r in zh) / max(z_len, 1), 2),
                "pinyin_per_pct": round(100.0 * statistics.mean(r["para_pinyin_per"] for r in zh), 2),
                "subst_per_pct": round(100.0 * statistics.mean(r["para_subst_per"] for r in zh), 2),
                "dnsmos_ovrl": round(statistics.mean(r["dnsmos_ovrl"] for r in zh), 3),
                "dnsmos_sig": round(statistics.mean(r["dnsmos_sig"] for r in zh), 3),
                "dnsmos_bak": round(statistics.mean(r["dnsmos_bak"] for r in zh), 3),
            }
        if en:
            e_len = sum(r["en_ref_words"] for r in en)
            entry["en"] = {
                "corpus_wer_pct": round(100.0 * sum(r["en_edits"] for r in en) / max(e_len, 1), 2),
                "mean_utt_wer_pct": round(100.0 * statistics.mean(r["en_wer"] for r in en), 2),
                "dnsmos_ovrl": round(statistics.mean(r["dnsmos_ovrl"] for r in en), 3),
                "dnsmos_sig": round(statistics.mean(r["dnsmos_sig"] for r in en), 3),
                "dnsmos_bak": round(statistics.mean(r["dnsmos_bak"] for r in en), 3),
            }
        summary["arms"][arm] = entry
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"Wrote {out_json}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Colab GPU Benchmark v3 helper")
    ap.add_argument("--prepare-only", action="store_true")
    ap.add_argument("--synth-arm", default="", help="qwen3_17b | qwen3_06b | voxcpm15 | mili_tts")
    ap.add_argument("--score-gpu", action="store_true")
    ap.add_argument("--summarize", action="store_true")
    ap.add_argument("--dir", dest="arm_dir", default="")
    ap.add_argument("--out-root", default="/content/bench_v3")
    ap.add_argument("--set", dest="set_path", default="/content/bench_v3/seed_eval_400.jsonl")
    ap.add_argument("--seed-dir", default="data/bench_v3/seed_tts_eval")
    ap.add_argument("--out", default="data/bench_v3/seed_eval_400.jsonl")
    ap.add_argument("--n-zh", type=int, default=200)
    ap.add_argument("--n-en", type=int, default=200)
    ap.add_argument("--limit-per-lang", type=int, default=100)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--mili-cli", default="mili-tts")
    ap.add_argument("--mili-voice", default="suqing")
    A = ap.parse_args()
    if A.prepare_only:
        sd = ensure_seed_meta(Path(A.seed_dir))
        b3.prepare_seed_eval(sd, Path(A.out), A.n_zh, A.n_en)
        return 0
    if A.synth_arm:
        synth_arm_colab(
            A.synth_arm,
            Path(A.set_path),
            Path(A.out_root),
            limit_per_lang=A.limit_per_lang,
            mili_cli=A.mili_cli,
            mili_voice=A.mili_voice,
        )
        return 0
    if A.score_gpu:
        score_arm_gpu(Path(A.arm_dir), device=A.device, limit_per_lang=A.limit_per_lang)
        return 0
    if A.summarize:
        summarize_colab(Path(A.out_root), Path(A.out))
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
