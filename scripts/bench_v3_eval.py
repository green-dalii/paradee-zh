#!/usr/bin/env python3
"""Benchmark v3 (Issue #20): Independent External Eval (Seed-TTS-Eval ZH/EN + Dual-ASR + Pinyin PER + DNSMOS P.835).

Why Benchmark v3 exists
-----------------------
First-principles audit of Public-400 (Issues #19 & #20) surfaced four structural limits:
  1. Home-field / FE weighting: Public-400 was self-authored with 22% (44/200) Chinese number/symbol
     rows, inflating gaps against end-to-end models without an external Chinese TN.
  2. English ceiling effect: Public-400 EN (100 short textbook sentences, 1,300 words, 0 proper nouns)
     saturates near 0% WER (1 word = 0.08%; Kokoro hits 0.00%).
  3. Single-ASR alignment & Goodhart inversion: Paraformer-zh alone penalizes natural Mandarin erhua
     and rewards hyper-articulated/robotic readings, while overlapping with distillation filtering.
  4. UTMOS22 cross-architecture bias: VoiceMOS-22 (16 kHz VITS-era) shifts +0.35 MOS from 500 ms
     silence padding alone and ranks 10%-CER Piper above 1.9B Qwen3 / VoxCPM1.5.

Benchmark v3 protocol (mandatory baseline for ShuoTTS v3.3+)
------------------------------------------------------------
  * External third-party test set: official `Seed-TTS-Eval` (`zh/meta.lst` & `en/meta.lst`) —
    real-world internet Mandarin and CommonVoice English (length-stratified deterministic subset
    or full 2,020 ZH / 1,088 EN).
  * Dual-ASR on Mandarin: BOTH `Paraformer-zh` AND `Whisper large-v3` (independent second opinion),
    reporting Hanzi CER + Pinyin+Tone PER + No-Erhua Pinyin PER (separating genuine pronunciation
    errors from ASR homophone/erhua noise).
  * Real-world English WER: `Whisper large-v3` on CommonVoice `Seed-TTS-Eval` with symmetric
    `fair_eval.canon_en_words` corpus WER.
  * Silence-invariant perceptual cleanliness: Microsoft `DNSMOS P.835` (`SIG`, `BAK`, `OVRL` —
    verified delta <= 0.002 across 0..500 ms silence padding and -1.74 BAK drop on -35 dB buzz).
  * Unranked legacy reference: `UTMOS22` recorded only as a non-ranking diagnostic column.

Usage
-----
  python scripts/bench_v3_eval.py --selftest
  python scripts/bench_v3_eval.py prepare --n-zh 200 --n-en 200 --out data/bench_v3/seed_eval_400.jsonl
  python scripts/bench_v3_eval.py synth --arm v32_native --set data/bench_v3/seed_eval_400.jsonl --out out/bench_v3/v32_native
  ~/miniconda3/envs/ai/bin/python scripts/bench_v3_eval.py score --dir out/bench_v3/v32_native --set data/bench_v3/seed_eval_400.jsonl
  python scripts/bench_v3_eval.py report --root out/bench_v3 --arms v32_native,v31_native,v30_native,kokoro82m --out out/bench_v3/BENCHMARK_V3.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import fair_eval as fe

# Official Microsoft DNS-Challenge P.835 polynomial calibration (dnsmos_local.py)
_DNSMOS_LEN = 144160  # 9.01 s @ 16 kHz
_DNSMOS_P_OVR = (-0.06766283, 1.11546468, 0.04602535)
_DNSMOS_P_SIG = (-0.08397278, 1.22083953, 0.0052439)
_DNSMOS_P_BAK = (-0.13166888, 1.60915514, -0.39604546)

NATIVE_MODELS = {
    "v32_native": ROOT / "models/shuotts_v3.2/shuotts_v3.2.bin",
    "v31_native": ROOT / "models/shuotts_v3.1/shuotts_v3.1.bin",
    "v30_native": ROOT / "models/shuotts_v3.0/shuotts_v3.0.bin",
}

_PY_MAP = None
_HAS_PYPINYIN = None


def _poly2(coeffs: tuple[float, float, float], x: float) -> float:
    a, b, c = coeffs
    return a * x * x + b * x + c


def _load_pinyin_fallback() -> dict[str, str]:
    """Build single-char Hanzi -> tone3 pinyin map from scripts/large_pinyin_corpus.json (zero external dep)."""
    global _PY_MAP
    if _PY_MAP is not None:
        return _PY_MAP
    mp: dict[str, str] = {}
    p = ROOT / "scripts/large_pinyin_corpus.json"
    if p.exists():
        raw = json.load(open(p, encoding="utf-8"))
        # Format: {"一": [["yī", ...], ...]} or {"char": "yi1"}
        tone_map = {
            "ā": ("a", "1"), "á": ("a", "2"), "ǎ": ("a", "3"), "à": ("a", "4"),
            "ē": ("e", "1"), "é": ("e", "2"), "ě": ("e", "3"), "è": ("e", "4"),
            "ī": ("i", "1"), "í": ("i", "2"), "ǐ": ("i", "3"), "ì": ("i", "4"),
            "ō": ("o", "1"), "ó": ("o", "2"), "ǒ": ("o", "3"), "ò": ("o", "4"),
            "ū": ("u", "1"), "ú": ("u", "2"), "ǔ": ("u", "3"), "ù": ("u", "4"),
            "ǖ": ("v", "1"), "ǘ": ("v", "2"), "ǚ": ("v", "3"), "ǜ": ("v", "4"),
            "ü": ("v", ""),
        }

        def mark_to_tone3(syl: str) -> str:
            if syl and syl[-1].isdigit():
                return syl.replace("ü", "v")
            tone = "5"
            out = []
            for ch in syl:
                if ch in tone_map:
                    base, t = tone_map[ch]
                    out.append(base)
                    if t:
                        tone = t
                else:
                    out.append(ch)
            return "".join(out) + tone

        if isinstance(raw, dict):
            from collections import Counter
            freq: dict[str, Counter] = {}
            for word, pys in raw.items():
                if not isinstance(pys, list) or len(word) != len(pys):
                    continue
                for ch, item in zip(word, pys):
                    if not ("\u4e00" <= ch <= "\u9fff"):
                        continue
                    syl = item[0] if isinstance(item, list) and item else (item if isinstance(item, str) else "")
                    if syl:
                        freq.setdefault(ch, Counter())[mark_to_tone3(syl)] += 1
            for ch, cnt in freq.items():
                mp[ch] = cnt.most_common(1)[0][0]
    _PY_MAP = mp
    return _PY_MAP


def text_to_pinyin_tokens(text: str, strip_tone: bool = False, drop_erhua: bool = False) -> list[str]:
    """Convert canonicalized Mandarin text to per-syllable pinyin tokens (uses pypinyin if present, else fallback)."""
    global _HAS_PYPINYIN
    s = fe.canon_zh(text)
    if drop_erhua:
        s = s.replace("儿", "")
    if not s:
        return []
    if _HAS_PYPINYIN is None:
        try:
            import pypinyin  # noqa: F401
            _HAS_PYPINYIN = True
        except Exception:
            _HAS_PYPINYIN = False

    if _HAS_PYPINYIN:
        from pypinyin import Style, pinyin
        style = Style.NORMAL if strip_tone else Style.TONE3
        toks = [p[0] for p in pinyin(s, style=style, heteronym=False)]
        return toks

    mp = _load_pinyin_fallback()
    toks = []
    for ch in s:
        py = mp.get(ch, ch)
        if strip_tone and py and py[-1].isdigit():
            py = py[:-1]
        toks.append(py)
    return toks


def score_zh_multi(ref_text: str, hyp_text: str) -> dict[str, float | int]:
    """Return Hanzi CER, Pinyin+Tone PER, and No-Erhua No-Tone PER symmetrically."""
    rc = fe.canon_zh(ref_text)
    hc = fe.canon_zh(hyp_text)
    hz_ed = fe.edit_distance(rc, hc)
    hz_len = max(len(rc), 1)

    rp = text_to_pinyin_tokens(rc, strip_tone=False, drop_erhua=False)
    hp = text_to_pinyin_tokens(hc, strip_tone=False, drop_erhua=False)
    py_ed = fe.edit_distance(rp, hp)
    py_len = max(len(rp), 1)

    rpn = text_to_pinyin_tokens(rc, strip_tone=True, drop_erhua=True)
    hpn = text_to_pinyin_tokens(hc, strip_tone=True, drop_erhua=True)
    pyn_ed = fe.edit_distance(rpn, hpn)
    pyn_len = max(len(rpn), 1)

    return {
        "hanzi_cer": hz_ed / hz_len,
        "hanzi_edits": hz_ed,
        "hanzi_len": len(rc),
        "pinyin_tone_per": py_ed / py_len,
        "pinyin_edits": py_ed,
        "pinyin_len": len(rp),
        "subst_per": pyn_ed / pyn_len,
        "subst_edits": pyn_ed,
        "subst_len": len(rpn),
    }


def stratified_select(items: list[dict], n: int, seed: int) -> list[dict]:
    """Deterministic length-stratified sampling across quartiles so short/medium/long sentences are balanced."""
    if n <= 0 or n >= len(items):
        return list(items)
    rng = random.Random(seed)
    ordered = sorted(items, key=lambda r: (len(r["text"]), r["id"]))
    k = 4
    buckets = [ordered[i * len(ordered) // k : (i + 1) * len(ordered) // k] for i in range(k)]
    base = n // k
    rem = n % k
    picked = []
    for bi, b in enumerate(buckets):
        take = base + (1 if bi < rem else 0)
        b_copy = list(b)
        rng.shuffle(b_copy)
        picked.extend(b_copy[:take])
    picked.sort(key=lambda r: r["id"])
    return picked


def prepare_seed_eval(seed_dir: Path, out_path: Path, n_zh: int = 200, n_en: int = 200, seed: int = 20270101):
    """Build deterministic stratified Seed-TTS-Eval subset JSONL."""
    rows = []
    for lang, n_take in (("zh", n_zh), ("en", n_en)):
        meta = seed_dir / lang / "meta.lst"
        if not meta.exists():
            raise SystemExit(f"missing {meta}; download zhaochenyang20/seed-tts-eval {lang}/meta.lst first")
        seen_text = set()
        pool = []
        for idx, line in enumerate(open(meta, encoding="utf-8")):
            line = line.strip()
            if not line:
                continue
            parts = line.split("|")
            if len(parts) < 4:
                continue
            utt_id, target_text = parts[0].strip(), parts[3].strip()
            if not target_text or target_text in seen_text:
                continue
            seen_text.add(target_text)
            pool.append({"id": f"seed_{lang}_{idx:04d}", "source_id": utt_id, "lang": lang, "text": target_text})
        picked = stratified_select(pool, n_take, seed + (0 if lang == "zh" else 17))
        rows.extend(picked)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    h = hashlib.sha256(out_path.read_bytes()).hexdigest()[:16]
    zh_n = sum(1 for r in rows if r["lang"] == "zh")
    en_n = sum(1 for r in rows if r["lang"] == "en")
    print(f"Prepared {out_path}: {zh_n} ZH + {en_n} EN = {len(rows)} utterances (sha256={h}..., seed={seed})")


def _find_native_cli() -> Path:
    for name in ("shuotts", "paradee-cli"):
        p = ROOT / "native/target/release" / name
        if p.exists():
            return p
    raise SystemExit("native CLI not built: run `cargo build --manifest-path native/Cargo.toml --release`")


def synth_arm(arm: str, set_path: Path, out_dir: Path, model_override: str = ""):
    """Synthesize all utterances in set_path for one system arm."""
    rows = [json.loads(l) for l in open(set_path, encoding="utf-8") if l.strip()]
    wav_dir = out_dir / "wav"
    wav_dir.mkdir(parents=True, exist_ok=True)

    if arm in NATIVE_MODELS or model_override:
        model_path = Path(model_override) if model_override else NATIVE_MODELS[arm]
        if not model_path.exists():
            raise SystemExit(f"missing model: {model_path}")
        cli = _find_native_cli()
        reqs_path = out_dir / "reqs.jsonl"
        with open(reqs_path, "w", encoding="utf-8") as f:
            for r in rows:
                wav = str(wav_dir / f"{r['id']}.wav")
                f.write(json.dumps({
                    "id": r["id"], "text": r["text"], "voice": r["lang"], "out": wav
                }, ensure_ascii=False) + "\n")
        t0 = time.perf_counter()
        res = subprocess.run(
            [str(cli), "--model", str(model_path), "--synth-jsonl", str(reqs_path), "--tolerant"],
            capture_output=True, text=True, check=True,
        )
        wall_s = time.perf_counter() - t0
        print(f"[{arm}] CLI synth done in {wall_s:.2f}s\n{(res.stderr or res.stdout).strip()}")
        manifest_rows = []
        for r in rows:
            wav = str(wav_dir / f"{r['id']}.wav")
            if not os.path.exists(wav):
                raise RuntimeError(f"missing wav for {r['id']}")
            manifest_rows.append({**r, "wav": wav})
        with open(out_dir / "manifest.jsonl", "w", encoding="utf-8") as f:
            for m in manifest_rows:
                f.write(json.dumps(m, ensure_ascii=False) + "\n")
        (out_dir / "synth_stats.json").write_text(
            json.dumps({"arm": arm, "model": str(model_path), "n": len(rows), "wall_s": round(wall_s, 3)}, indent=2),
            encoding="utf-8",
        )
        return

    if arm == "kokoro82m":
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        import numpy as np
        import soundfile as sf
        from kokoro import KPipeline
        from misaki import en as misaki_en, espeak as misaki_espeak

        en_g2p = misaki_en.G2P(trf=False, british=False, fallback=misaki_espeak.EspeakFallback(british=False), unk="")
        pipes = {
            "zh": KPipeline(lang_code="z", repo_id="hexgrad/Kokoro-82M-v1.1-zh", en_callable=lambda t: en_g2p(t)[0]),
            "en": KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M"),
        }
        vmap = {"zh": "zf_023", "en": "af_heart"}
        t0 = time.perf_counter()
        manifest_rows = []
        for i, r in enumerate(rows, 1):
            wav_p = wav_dir / f"{r['id']}.wav"
            if not wav_p.exists():
                parts = [np.asarray(a, dtype="float32") for _, _, a in pipes[r["lang"]](r["text"], voice=vmap[r["lang"]])]
                if not parts:
                    raise RuntimeError(f"kokoro produced empty audio on {r['id']}")
                sf.write(str(wav_p), np.concatenate(parts), 24000, subtype="PCM_16")
            manifest_rows.append({**r, "wav": str(wav_p)})
            if i % 50 == 0 or i == len(rows):
                print(f"[kokoro82m] {i}/{len(rows)} ({time.perf_counter()-t0:.1f}s)", flush=True)
        wall_s = time.perf_counter() - t0
        with open(out_dir / "manifest.jsonl", "w", encoding="utf-8") as f:
            for m in manifest_rows:
                f.write(json.dumps(m, ensure_ascii=False) + "\n")
        (out_dir / "synth_stats.json").write_text(
            json.dumps({"arm": arm, "n": len(rows), "wall_s": round(wall_s, 3)}, indent=2),
            encoding="utf-8",
        )
        return

    raise SystemExit(f"unsupported arm {arm!r}; pass --model <path.bin> or use one of {list(NATIVE_MODELS) + ['kokoro82m']}")


def _dnsmos_score(sess, wav16) -> tuple[float, float, float]:
    import numpy as np
    x = np.asarray(wav16, dtype=np.float32)
    if len(x) == 0:
        return 0.0, 0.0, 0.0
    while len(x) < _DNSMOS_LEN:
        x = np.concatenate([x, x])
    hops = max(1, int(math.floor((len(x) - _DNSMOS_LEN) / 16000)) + 1)
    sigs, baks, ovrs = [], [], []
    for i in range(hops):
        seg = x[i * 16000 : i * 16000 + _DNSMOS_LEN]
        if len(seg) < _DNSMOS_LEN:
            break
        raw = sess.run(None, {"input_1": seg[None, :]})[0][0]
        sigs.append(_poly2(_DNSMOS_P_SIG, float(raw[0])))
        baks.append(_poly2(_DNSMOS_P_BAK, float(raw[1])))
        ovrs.append(_poly2(_DNSMOS_P_OVR, float(raw[2])))
    return float(np.mean(sigs)), float(np.mean(baks)), float(np.mean(ovrs))


def _read16k(path: str):
    import numpy as np
    import soundfile as sf
    from scipy.signal import resample_poly
    w, sr = sf.read(path, dtype="float32", always_2d=False)
    if w.ndim > 1:
        w = w.mean(1)
    dur_s = len(w) / float(sr)
    if sr != 16000:
        g = math.gcd(int(sr), 16000)
        w = resample_poly(w, 16000 // g, int(sr) // g).astype(np.float32)
    return np.ascontiguousarray(w, dtype=np.float32), dur_s


def score_arm(arm_dir: Path, skip_whisper_zh: bool = False, limit_per_lang: int = 0):
    """Score utterances in arm_dir/manifest.jsonl using Dual-ASR + Pinyin PER + DNSMOS P.835 + UTMOS22 ref.

    Supports incremental flush & automatic resume via `scores_v3.jsonl`, and calls `mx.clear_cache()`
    periodically to prevent Apple Silicon Metal allocator memory growth across long batches.
    """
    import mlx.core as mx
    import mlx_whisper
    import onnxruntime as ort
    import asr_en_wer
    import asr_zh_cer
    import utmos_score as us

    manifest_path = arm_dir / "manifest.jsonl"
    if not manifest_path.exists():
        raise SystemExit(f"missing {manifest_path}")
    all_rows = [json.loads(l) for l in open(manifest_path, encoding="utf-8") if l.strip()]
    if limit_per_lang > 0:
        zh_r = [r for r in all_rows if r["lang"] == "zh"][:limit_per_lang]
        en_r = [r for r in all_rows if r["lang"] == "en"][:limit_per_lang]
        rows = zh_r + en_r
    else:
        rows = all_rows

    out_jsonl = arm_dir / "scores_v3.jsonl"
    done_by_id: dict[str, dict] = {}
    if out_jsonl.exists():
        for line in open(out_jsonl, encoding="utf-8"):
            if line.strip():
                rec = json.loads(line)
                done_by_id[rec["id"]] = rec
    todo = [r for r in rows if r["id"] not in done_by_id]
    if not todo:
        print(f"[score {arm_dir.name}] all {len(rows)} rows already scored in {out_jsonl}")
        return

    # Load all scorers once
    para = asr_zh_cer.load_recognizer(threads=4)
    whisper_model = asr_en_wer.resolve_model(asr_en_wer.WHISPER_DIR)
    dns_path = ROOT / "models/eval/dnsmos/sig_bak_ovr.onnx"
    if not dns_path.exists():
        raise SystemExit(f"missing DNSMOS model at {dns_path}")
    so = ort.SessionOptions()
    so.intra_op_num_threads = 4
    so.inter_op_num_threads = 1
    dns_sess = ort.InferenceSession(str(dns_path), so, providers=["CPUExecutionProvider"])
    ut_sess = us.load_session(threads=4) if (ROOT / "models/eval/utmos22_strong.onnx").exists() else None

    t0 = time.perf_counter()
    with open(out_jsonl, "a", encoding="utf-8") as fout:
        for idx, r in enumerate(todo, 1):
            w16, dur_s = _read16k(r["wav"])
            sig, bak, ovrl = _dnsmos_score(dns_sess, w16)
            ut = us.score(ut_sess, w16) if ut_sess is not None else None
            rec = {
                "id": r["id"],
                "source_id": r.get("source_id", ""),
                "lang": r["lang"],
                "text": r["text"],
                "dur_s": round(dur_s, 3),
                "dnsmos_sig": round(sig, 4),
                "dnsmos_bak": round(bak, 4),
                "dnsmos_ovrl": round(ovrl, 4),
                "utmos22_unranked": round(ut, 4) if ut is not None else None,
            }
            if r["lang"] == "zh":
                s = para.create_stream()
                s.accept_waveform(16000, w16)
                para.decode_stream(s)
                hyp_para = s.result.text.strip()
                mp = score_zh_multi(r["text"], hyp_para)
                rec.update(
                    hyp_para=hyp_para,
                    para_cer=round(float(mp["hanzi_cer"]), 5),
                    para_edits=int(mp["hanzi_edits"]),
                    ref_len=int(mp["hanzi_len"]),
                    para_pinyin_per=round(float(mp["pinyin_tone_per"]), 5),
                    para_subst_per=round(float(mp["subst_per"]), 5),
                )
                if not skip_whisper_zh:
                    hyp_wh = mlx_whisper.transcribe(
                        w16, path_or_hf_repo=whisper_model, language="zh",
                        task="transcribe", temperature=0.0, condition_on_previous_text=False,
                        word_timestamps=False,
                    )["text"].strip()
                    mw = score_zh_multi(r["text"], hyp_wh)
                    rec.update(
                        hyp_whisper=hyp_wh,
                        whisper_cer=round(float(mw["hanzi_cer"]), 5),
                        whisper_edits=int(mw["hanzi_edits"]),
                        whisper_pinyin_per=round(float(mw["pinyin_tone_per"]), 5),
                        whisper_subst_per=round(float(mw["subst_per"]), 5),
                    )
            elif r["lang"] == "en":
                hyp_en = mlx_whisper.transcribe(
                    w16, path_or_hf_repo=whisper_model, language="en",
                    task="transcribe", temperature=0.0, condition_on_previous_text=False,
                    word_timestamps=False,
                )["text"].strip()
                wer, ed, rlen = fe.score_utterance(r["text"], hyp_en, "en")
                rec.update(hyp_whisper=hyp_en, en_wer=round(wer, 5), en_edits=ed, en_ref_words=rlen)

            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fout.flush()
            if idx % 20 == 0 or idx == len(todo):
                try:
                    mx.clear_cache()
                except Exception:
                    pass
                print(f"[score {arm_dir.name}] {len(done_by_id)+idx}/{len(rows)} ({time.perf_counter()-t0:.1f}s)", flush=True)
    print(f"Wrote {out_jsonl} ({len(done_by_id)+len(todo)} rows total in {time.perf_counter()-t0:.1f}s)")


def summarize_arm(scores_path: Path) -> dict:
    rows = [json.loads(l) for l in open(scores_path, encoding="utf-8") if l.strip()]
    zh = [r for r in rows if r["lang"] == "zh"]
    en = [r for r in rows if r["lang"] == "en"]

    def avg(xs):
        xs = [x for x in xs if x is not None]
        return sum(xs) / len(xs) if xs else None

    out = {"n_zh": len(zh), "n_en": len(en), "zh_by_id": {}, "en_by_id": {}}
    if zh:
        p_ed = sum(r["para_edits"] for r in zh)
        p_len = sum(r["ref_len"] for r in zh)
        out["zh_para_cer_corpus"] = p_ed / max(p_len, 1)
        out["zh_para_cer_mean"] = avg([r["para_cer"] for r in zh])
        out["zh_para_pinyin_per"] = avg([r["para_pinyin_per"] for r in zh])
        out["zh_para_subst_per"] = avg([r["para_subst_per"] for r in zh])
        if "whisper_cer" in zh[0]:
            w_ed = sum(r["whisper_edits"] for r in zh)
            out["zh_whisper_cer_corpus"] = w_ed / max(p_len, 1)
            out["zh_whisper_cer_mean"] = avg([r["whisper_cer"] for r in zh])
            out["zh_whisper_pinyin_per"] = avg([r["whisper_pinyin_per"] for r in zh])
            out["zh_whisper_subst_per"] = avg([r["whisper_subst_per"] for r in zh])
            out["zh_dual_cer_mean"] = 0.5 * (out["zh_para_cer_corpus"] + out["zh_whisper_cer_corpus"])
        out["zh_dnsmos_sig"] = avg([r["dnsmos_sig"] for r in zh])
        out["zh_dnsmos_bak"] = avg([r["dnsmos_bak"] for r in zh])
        out["zh_dnsmos_ovrl"] = avg([r["dnsmos_ovrl"] for r in zh])
        out["zh_utmos22_unranked"] = avg([r.get("utmos22_unranked") for r in zh])
        out["zh_by_id"] = {r["id"]: r for r in zh}

    if en:
        e_ed = sum(r["en_edits"] for r in en)
        e_len = sum(r["en_ref_words"] for r in en)
        out["en_wer_corpus"] = e_ed / max(e_len, 1)
        out["en_wer_mean"] = avg([r["en_wer"] for r in en])
        out["en_ref_words"] = e_len
        out["en_edits"] = e_ed
        out["en_dnsmos_sig"] = avg([r["dnsmos_sig"] for r in en])
        out["en_dnsmos_bak"] = avg([r["dnsmos_bak"] for r in en])
        out["en_dnsmos_ovrl"] = avg([r["dnsmos_ovrl"] for r in en])
        out["en_utmos22_unranked"] = avg([r.get("utmos22_unranked") for r in en])
        out["en_by_id"] = {r["id"]: r for r in en}
    return out


def build_report(root_dir: Path, arms: list[str], ref_arm: str, out_md: Path):
    sums = {}
    for a in arms:
        p = root_dir / a / "scores_v3.jsonl"
        if not p.exists():
            raise SystemExit(f"missing {p}")
        sums[a] = summarize_arm(p)

    def fp(v):
        return "n/a" if v is None else f"{100*v:.2f}%"

    def ff(v):
        return "n/a" if v is None else f"{v:.3f}"

    lines = [
        "# Benchmark v3 — Independent External Evaluation (`Seed-TTS-Eval` + Dual-ASR + DNSMOS P.835)",
        "",
        "Protocol: external third-party `Seed-TTS-Eval` (`test_zh` & `test_en`, deterministic length-stratified subset), "
        "Dual-ASR on Mandarin (`Paraformer-zh` + `Whisper large-v3`), Hanzi CER + Pinyin+Tone PER + Substantive PER, "
        "real CommonVoice English WER, and silence-invariant `DNSMOS P.835 (SIG / BAK / OVRL)`. "
        "`UTMOS22` is retained strictly as an unranked legacy diagnostic reference.",
        "",
        "## 1. Mandarin (`Seed-TTS-Eval test_zh`)",
        "",
        "| Arm | Paraformer CER ↓ | Whisper CER ↓ | Dual-ASR Avg ↓ | Pinyin+Tone PER ↓ | Subst PER ↓ | DNSMOS OVRL ↑ | DNSMOS SIG ↑ | DNSMOS BAK ↑ | UTMOS22† (unranked) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for a in arms:
        s = sums[a]
        lines.append(
            f"| `{a}` | {fp(s.get('zh_para_cer_corpus'))} | {fp(s.get('zh_whisper_cer_corpus'))} | "
            f"{fp(s.get('zh_dual_cer_mean'))} | {fp(s.get('zh_para_pinyin_per'))} | {fp(s.get('zh_para_subst_per'))} | "
            f"**{ff(s.get('zh_dnsmos_ovrl'))}** | {ff(s.get('zh_dnsmos_sig'))} | {ff(s.get('zh_dnsmos_bak'))} | "
            f"{ff(s.get('zh_utmos22_unranked'))} |"
        )

    lines += [
        "",
        "## 2. English (`Seed-TTS-Eval test_en`, CommonVoice)",
        "",
        "| Arm | Corpus WER ↓ (edits / words) | Mean Utt WER ↓ | DNSMOS OVRL ↑ | DNSMOS SIG ↑ | DNSMOS BAK ↑ | UTMOS22† (unranked) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for a in arms:
        s = sums[a]
        ew = f"{fp(s.get('en_wer_corpus'))} ({s.get('en_edits', 0)}/{s.get('en_ref_words', 0)})"
        lines.append(
            f"| `{a}` | {ew} | {fp(s.get('en_wer_mean'))} | **{ff(s.get('en_dnsmos_ovrl'))}** | "
            f"{ff(s.get('en_dnsmos_sig'))} | {ff(s.get('en_dnsmos_bak'))} | {ff(s.get('en_utmos22_unranked'))} |"
        )

    if ref_arm in sums:
        lines += ["", f"## 3. Paired Bootstrap 95% CI (`{ref_arm} − rival`, n=5,000)", ""]
        ref_s = sums[ref_arm]
        for a in arms:
            if a == ref_arm:
                continue
            riv = sums[a]
            zh_ids = sorted(ref_s["zh_by_id"])
            en_ids = sorted(ref_s["en_by_id"])
            if zh_ids:
                m1, lo1, hi1 = fe.paired_bootstrap_ci(
                    [ref_s["zh_by_id"][i]["para_cer"] for i in zh_ids],
                    [riv["zh_by_id"][i]["para_cer"] for i in zh_ids],
                )
                sig1 = "SIGNIF" if hi1 < 0 or lo1 > 0 else "ns"
                m2, lo2, hi2 = fe.paired_bootstrap_ci(
                    [ref_s["zh_by_id"][i]["dnsmos_ovrl"] for i in zh_ids],
                    [riv["zh_by_id"][i]["dnsmos_ovrl"] for i in zh_ids],
                )
                sig2 = "SIGNIF" if hi2 < 0 or lo2 > 0 else "ns"
                lines.append(
                    f"- vs `{a}` (ZH): Para CER `{100*m1:+.2f} pp [{100*lo1:+.2f}, {100*hi1:+.2f}]` ({sig1}) · "
                    f"DNSMOS OVRL `{m2:+.3f} [{lo2:+.3f}, {hi2:+.3f}]` ({sig2})"
                )
            if en_ids:
                m3, lo3, hi3 = fe.paired_bootstrap_ci(
                    [ref_s["en_by_id"][i]["en_wer"] for i in en_ids],
                    [riv["en_by_id"][i]["en_wer"] for i in en_ids],
                )
                sig3 = "SIGNIF" if hi3 < 0 or lo3 > 0 else "ns"
                m4, lo4, hi4 = fe.paired_bootstrap_ci(
                    [ref_s["en_by_id"][i]["dnsmos_ovrl"] for i in en_ids],
                    [riv["en_by_id"][i]["dnsmos_ovrl"] for i in en_ids],
                )
                sig4 = "SIGNIF" if hi4 < 0 or lo4 > 0 else "ns"
                lines.append(
                    f"- vs `{a}` (EN): WER `{100*m3:+.2f} pp [{100*lo3:+.2f}, {100*hi3:+.2f}]` ({sig3}) · "
                    f"DNSMOS OVRL `{m4:+.3f} [{lo4:+.3f}, {hi4:+.3f}]` ({sig4})"
                )

    md = "\n".join(lines) + "\n"
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(md, encoding="utf-8")
    summary_json = {a: {k: v for k, v in s.items() if not k.endswith("_by_id")} for a, s in sums.items()}
    out_md.with_suffix(".json").write_text(json.dumps(summary_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(md)


def selftest() -> int:
    # 1. Homophone pair ("她看着那封信" vs "他看着那封信") must give >0 Hanzi CER but 0.0 Pinyin+Tone PER
    m_hom = score_zh_multi("她看着那封信", "他看着那封信")
    assert m_hom["hanzi_edits"] == 1 and m_hom["pinyin_edits"] == 0, f"homophone check failed: {m_hom}"

    # 2. Genuine pronunciation error must penalize BOTH Hanzi and Pinyin+Tone PER
    m_err = score_zh_multi("今年前两个月", "七年前两个月")
    assert m_err["hanzi_edits"] == 1 and m_err["pinyin_edits"] == 1, f"real error check failed: {m_err}"

    # 3. Erhua-only omission drops in subst_per while visible in hanzi_cer
    m_erh = score_zh_multi("外头冷着呢你多穿点儿", "外头冷着呢你多穿点")
    assert m_erh["hanzi_edits"] == 1 and m_erh["subst_edits"] == 0, f"erhua check failed: {m_erh}"

    # 4. Deterministic length-stratified selection
    fake = [{"id": f"id_{i:03d}", "text": "a" * (10 + i)} for i in range(40)]
    s1 = stratified_select(fake, 12, seed=42)
    s2 = stratified_select(fake, 12, seed=42)
    assert s1 == s2 and len(s1) == 12
    lens = [len(x["text"]) for x in s1]
    assert min(lens) < 20 and max(lens) >= 40, f"not stratified: {lens}"

    # 5. DNSMOS polynomial calibration sanity (maps [3.0..4.0] to sensible MOS range)
    assert 3.0 < _poly2(_DNSMOS_P_OVR, 3.5) < 3.6
    assert 3.0 < _poly2(_DNSMOS_P_SIG, 3.5) < 3.6
    assert 3.2 < _poly2(_DNSMOS_P_BAK, 3.8) < 4.2

    print("ok  bench_v3_eval.py selftest PASS (pinyin PER + erhua separation + stratified sampling + DNSMOS calibration)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Benchmark v3 (Seed-TTS-Eval + Dual-ASR + Pinyin PER + DNSMOS P.835)")
    ap.add_argument("--selftest", action="store_true")
    sub = ap.add_subparsers(dest="cmd")

    p_prep = sub.add_parser("prepare")
    p_prep.add_argument("--seed-dir", default="data/bench_v3/seed_tts_eval")
    p_prep.add_argument("--out", default="data/bench_v3/seed_eval_400.jsonl")
    p_prep.add_argument("--n-zh", type=int, default=200)
    p_prep.add_argument("--n-en", type=int, default=200)
    p_prep.add_argument("--seed", type=int, default=20270101)

    p_syn = sub.add_parser("synth")
    p_syn.add_argument("--arm", required=True)
    p_syn.add_argument("--set", dest="set_path", default="data/bench_v3/seed_eval_400.jsonl")
    p_syn.add_argument("--out", required=True)
    p_syn.add_argument("--model", default="")

    p_sc = sub.add_parser("score")
    p_sc.add_argument("--dir", dest="arm_dir", required=True)
    p_sc.add_argument("--skip-whisper-zh", action="store_true")
    p_sc.add_argument("--limit-per-lang", type=int, default=0, help="Score first N rows per language (0=all)")

    p_rep = sub.add_parser("report")
    p_rep.add_argument("--root", default="out/bench_v3")
    p_rep.add_argument("--arms", required=True, help="comma-separated arm names")
    p_rep.add_argument("--ref", default="v32_native")
    p_rep.add_argument("--out", default="out/bench_v3/BENCHMARK_V3.md")

    A = ap.parse_args()
    if A.selftest:
        return selftest()
    if A.cmd == "prepare":
        prepare_seed_eval(Path(A.seed_dir), Path(A.out), A.n_zh, A.n_en, A.seed)
        return 0
    if A.cmd == "synth":
        synth_arm(A.arm, Path(A.set_path), Path(A.out), A.model)
        return 0
    if A.cmd == "score":
        score_arm(Path(A.arm_dir), A.skip_whisper_zh, A.limit_per_lang)
        return 0
    if A.cmd == "report":
        build_report(Path(A.root), [x.strip() for x in A.arms.split(",") if x.strip()], A.ref, Path(A.out))
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
