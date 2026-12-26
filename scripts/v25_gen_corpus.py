#!/usr/bin/env python3
"""v2.5 Spike S2a/S2: Strong-teacher bilingual corpus generator & automated loopback quality gate.

Architecture (two clean stages matching our split Python environments):
  1) --prepare-plan  (run in training venv where cn2an + paradee_zh live):
       Samples balanced bilingual sentences (zh_core, zh_short, cs, en) while strictly
       excluding Public-400 (`release/benchmarks/eval_set.jsonl`) and held-out tails.
       Applies canonical pre-TN (`paradee_zh.normalize_text` + safe numeric conversion)
       so the teacher never hallucinates on raw dates/currency/codes (Spike S0 finding).
       Writes `plan.jsonl` with raw_text, teacher_text, ref_norm (AGENTS.md #12), en_terms.
  2) --synth / --gate / --run-all  (run in conda `ai` env where mlx_audio + mlx_whisper + sherpa_onnx live):
       Synthesizes audio with Apache-2.0 `Qwen3-TTS-12Hz-1.7B-Base-4bit` cloned from a
       FIXED real-human AISHELL-3 studio prompt (no Kokoro -60 dB dead-air leakage).
       Verifies EVERY utterance with Paraformer-zh / Whisper large-v3 + OpenCC + CAM++
       speaker similarity + deadair/clipping/rate bounds, auto-rerolls failures up to
       `--rerolls` times, and outputs `golden_manifest.jsonl` + `gate_report.json`.

Usage:
  # 0) Self-test (zero model download, runs in <1s):
  python scripts/v25_gen_corpus.py --selftest

  # 1) Prepare 500-sentence S2a plan (training venv):
  HF_HUB_OFFLINE=1 vendor/paradee/training/.venv/bin/python scripts/v25_gen_corpus.py \
      --prepare-plan --out .tmp/bench/v25_s2a --n-zh 120 --n-short 80 --n-cs 150 --n-en 150

  # 2) Synthesize + automated loopback gate + auto-reroll (conda ai env):
  HF_HUB_OFFLINE=1 PATH="/opt/homebrew/bin:$PATH" ~/miniconda3/envs/ai/bin/python \
      scripts/v25_gen_corpus.py --run-all --out .tmp/bench/v25_s2a --rerolls 1
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import random
import re
import resource
import shutil
import sys
import time
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_REF_WAV = os.path.join(ROOT, ".tmp/bench/realprobe/real/SSB00050005.wav")
DEFAULT_REF_TXT = "北京万科总经理刘肖的观点极具代表性"
DEFAULT_QWEN_GLOB = os.path.expanduser(
    "~/.cache/huggingface/hub/models--mlx-community--Qwen3-TTS-12Hz-1.7B-Base-4bit/snapshots/*"
)
DEFAULT_PARAFORMER_DIR = os.path.join(ROOT, "models/eval/sherpa-onnx-paraformer-zh-2023-09-14")
DEFAULT_CAMPPLUS = os.path.join(ROOT, "models/eval/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx")

_EN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'-]*")
_ZH_PUNCT_RE = re.compile(r"[\s，。、！？；：“”‘’（）《》【】…—–·,.!?;:\"'()\[\]<>~`|/\\-]")
_EN_PUNCT_RE = re.compile(r"[^a-z0-9'\s]+")
_HYPHEN_CODE_RE = re.compile(r"\b([A-Za-z]{2,6})-(\d{2,4})\b")
_STANDALONE_NUM_RE = re.compile(r"(?<![A-Za-z0-9])(\d+(?:\.\d+)?)(?![A-Za-z0-9])")
_EN_ORD_RE = re.compile(r"\b(\d+)(st|nd|rd|th)\b", re.I)
_EN_NUM_RE = re.compile(r"(?<![A-Za-z0-9-])(\d+(?:,\d{3})*(?:\.\d+)?)(?![A-Za-z0-9-])")


def edit_distance(a, b) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def norm_zh_chars(s: str) -> str:
    s = _ZH_PUNCT_RE.sub("", s.lower())
    return "".join(c for c in s if "\u4e00" <= c <= "\u9fff" or c.isalnum())


def norm_en_words(s: str) -> list[str]:
    s = _EN_PUNCT_RE.sub(" ", s.lower().replace("-", " "))
    return [w for w in s.split() if w]


def compute_cer(ref: str, hyp: str) -> float:
    r, h = norm_zh_chars(ref), norm_zh_chars(hyp)
    return edit_distance(r, h) / max(len(r), 1)


def compute_wer(ref: str, hyp: str) -> float:
    r, h = norm_en_words(ref), norm_en_words(hyp)
    return edit_distance(r, h) / max(len(r), 1)


def extract_en_terms(text: str) -> list[str]:
    return [m.group(0).lower() for m in _EN_WORD_RE.finditer(text) if len(m.group(0)) >= 2]


def compute_en_recall(en_terms: list[str], hyp: str) -> float:
    if not en_terms:
        return 1.0
    hyp_low = hyp.lower()
    hyp_tokens = set(re.findall(r"[a-z0-9]+", hyp_low))
    hit = 0
    for term in en_terms:
        t_clean = re.sub(r"[^a-z0-9]", "", term)
        if t_clean in hyp_tokens or t_clean in hyp_low.replace(" ", ""):
            hit += 1
    return hit / len(en_terms)


def expand_en_hyphen_code(text: str) -> str:
    """Prevent Qwen3-TTS-1.7B alphanumeric glitch on codes like SHA-256 (Spike S0 finding)."""
    def _rep(m: re.Match[str]) -> str:
        prefix, digits = m.group(1), m.group(2)
        spelled = " ".join(
            {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four",
             "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine"}[d]
            for d in digits
        )
        return f"{prefix} {spelled}"
    return _HYPHEN_CODE_RE.sub(_rep, text)


def _int_to_en_words(n: int) -> str:
    """Zero-dependency pure-Python fallback for 0..999999 when num2words is absent (e.g. conda ai env)."""
    ones = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
            "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
            "seventeen", "eighteen", "nineteen"]
    tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
    if n < 0:
        return "minus " + _int_to_en_words(-n)
    if n < 20:
        return ones[n]
    if n < 100:
        return tens[n // 10] + ("" if n % 10 == 0 else "-" + ones[n % 10])
    if n < 1000:
        return ones[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + _int_to_en_words(n % 100))
    if n < 1_000_000:
        return _int_to_en_words(n // 1000) + " thousand" + ("" if n % 1000 == 0 else " " + _int_to_en_words(n % 1000))
    return str(n)


def _en_num_fallback(val: int, as_year: bool = False) -> str:
    if as_year and 1100 <= val <= 2099:
        hi, lo = val // 100, val % 100
        if lo == 0:
            return _int_to_en_words(hi) + " hundred"
        if 2000 <= val <= 2009:
            return "two thousand " + _int_to_en_words(lo)
        if lo < 10:
            return _int_to_en_words(hi) + " oh " + _int_to_en_words(lo)
        return _int_to_en_words(hi) + " " + _int_to_en_words(lo)
    return _int_to_en_words(val)


def make_teacher_text_and_ref(raw_text: str, bucket: str) -> tuple[str, str]:
    """Return (teacher_text, ref_norm). Works in both training venv (num2words) and conda ai (fallback)."""
    text = raw_text.strip()
    if bucket == "en":
        try:
            from num2words import num2words  # type: ignore
        except Exception:
            num2words = None

        t_txt = expand_en_hyphen_code(text)
        # Expand compact metric/unit tokens Whisper often outputs (e.g. "38ms", "24kHz", "16x", "12MB")
        _UNIT_MAP = {
            "ms": "milliseconds",
            "khz": "kilohertz",
            "hz": "hertz",
            "mb": "megabytes",
            "gb": "gigabytes",
            "kb": "kilobytes",
            "km": "kilometers",
            "cm": "centimeters",
            "mm": "millimeters",
            "kg": "kilograms",
        }
        t_txt = re.sub(
            r"(?<![A-Za-z])(\d+(?:\.\d+)?)\s*(ms|khz|hz|mb|gb|kb|km|cm|mm|kg)\b",
            lambda m: f"{m.group(1)} {_UNIT_MAP[m.group(2).lower()]}",
            t_txt,
            flags=re.IGNORECASE,
        )
        t_txt = re.sub(r"(?<![A-Za-z])(\d+)x\b", r"\1 times", t_txt, flags=re.IGNORECASE)
        t_txt = re.sub(r"(\d+(?:\.\d+)?)%", r"\1 percent", t_txt)

        def _ord_rep(m: re.Match[str]) -> str:
            val = int(m.group(1))
            if num2words is not None:
                try:
                    return num2words(val, to="ordinal")
                except Exception:
                    pass
            return _int_to_en_words(val)

        def _en_num_rep(m: re.Match[str]) -> str:
            raw_n = m.group(1).replace(",", "")
            try:
                if "." in raw_n:
                    return num2words(float(raw_n)) if num2words is not None else raw_n
                val = int(raw_n)
                is_yr = 1100 <= val <= 2099
                if num2words is not None:
                    return num2words(val, to="year" if is_yr else "cardinal")
                return _en_num_fallback(val, as_year=is_yr)
            except Exception:
                return m.group(0)

        t_txt = _EN_ORD_RE.sub(_ord_rep, t_txt)
        t_txt = _EN_NUM_RE.sub(_en_num_rep, t_txt)
        return t_txt, t_txt

    # Import lazily so --synth/--gate in conda `ai` env never needs cn2an
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import cn2an  # type: ignore
    from paradee_zh import normalize_text  # type: ignore

    normed = normalize_text(text, "zh")

    # 4-digit calendar years (e.g. 1882年 / 2026年) are read digit-by-digit in Mandarin, not 一千八百八十二年
    _DIG = "零一二三四五六七八九"
    normed = re.sub(
        r"(?<![A-Za-z0-9])(\d{4})(?=年)",
        lambda m: "".join(_DIG[int(c)] for c in m.group(1)),
        normed,
    )

    def _num_to_cn(m: re.Match[str]) -> str:
        s = m.group(1)
        try:
            if "." not in s and len(s) > 12:
                return "".join(_DIG[int(c)] for c in s)
            return cn2an.transform(s, "an2cn")
        except Exception:
            return s

    # Convert standalone numbers only (leaves p99, HTTP2, v2, UTF-8 intact)
    spoken = _STANDALONE_NUM_RE.sub(_num_to_cn, normed)
    ref_norm = spoken
    assert ref_norm.strip(), f"empty ref_norm for {raw_text!r}"
    return spoken, ref_norm


def load_excluded_texts() -> set[str]:
    """Exclude all Public-400 eval sentences and held-out tails (zero eval leakage)."""
    excl: set[str] = set()
    p400 = os.path.join(ROOT, "release/benchmarks/eval_set.jsonl")
    if os.path.exists(p400):
        with open(p400, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    excl.add(json.loads(line)["text"].strip())
    g3 = os.path.join(ROOT, "out/eval/g3_v12/manifest.jsonl")
    if os.path.exists(g3):
        with open(g3, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    excl.add(json.loads(line)["text"].strip())
    return excl


def prepare_plan(
    out_dir: str,
    n_zh: int,
    n_short: int,
    n_cs: int,
    n_en: int,
    seed: int,
    exclude_plans: list[str] | None = None,
) -> str:
    os.makedirs(out_dir, exist_ok=True)
    rng = random.Random(seed)
    excl = load_excluded_texts()
    for ep in exclude_plans or []:
        if ep and os.path.exists(ep):
            with open(ep, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        row = json.loads(line)
                        t = (row.get("raw_text") or row.get("text") or "").strip()
                        if t:
                            excl.add(t)

    def _load_pool(path: str, holdout_tail: int, min_len: int, max_len: int) -> list[dict[str, Any]]:
        rows = json.load(open(path, encoding="utf-8"))
        usable = rows[:-holdout_tail] if holdout_tail and len(rows) > holdout_tail else rows
        out = []
        for r in usable:
            t = r["text"].strip()
            if not t or t in excl:
                continue
            if not (min_len <= len(t) <= max_len):
                continue
            out.append(r)
        rng.shuffle(out)
        return out

    # Prioritize some erhua & dialogue-rich Mandarin rows inside zh_core
    zh_pool = _load_pool(os.path.join(ROOT, "data/sents/zh.json"), 200, 12, 55)
    zh_erhua = [r for r in zh_pool if "儿" in r["text"] and len(r["text"]) <= 45]
    zh_other = [r for r in zh_pool if r not in zh_erhua]
    zh_pick = zh_erhua[: min(25, n_zh // 4)] + zh_other[: max(0, n_zh - min(25, n_zh // 4))]
    zh_pick = zh_pick[:n_zh]

    short_pool = _load_pool(os.path.join(ROOT, "data/sents/zh_short.json"), 200, 4, 13)
    short_pick = short_pool[:n_short]

    cs_pool = _load_pool(os.path.join(ROOT, "data/sents/cs.json"), 200, 8, 70)
    cs_pick = cs_pool[:n_cs]

    en_pool = _load_pool(os.path.join(ROOT, "data/sents/en.json"), 200, 20, 140)
    en_pick = en_pool[:n_en]

    plan_rows = []
    specs = [
        ("zh_core", "zh", zh_pick),
        ("zh_short", "zh", short_pick),
        ("cs", "zh", cs_pick),
        ("en", "en", en_pick),
    ]
    for bucket, lang, items in specs:
        for idx, item in enumerate(items):
            raw = item["text"].strip()
            t_txt, ref_norm = make_teacher_text_and_ref(raw, bucket)
            en_terms = extract_en_terms(raw) if bucket == "cs" else []
            plan_rows.append({
                "id": f"{bucket}_{idx:04d}",
                "bucket": bucket,
                "lang": lang,
                "src": item.get("src", ""),
                "raw_text": raw,
                "teacher_text": t_txt,
                "ref_norm": ref_norm,
                "en_terms": en_terms,
            })

    plan_path = os.path.join(out_dir, "plan.jsonl")
    with open(plan_path, "w", encoding="utf-8") as f:
        for r in plan_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Export a compact CJK char -> toneless-pinyin set table for homophone-aware ASR gating in conda `ai` env
    from pypinyin import Style, pinyin  # type: ignore

    py_map: dict[str, list[str]] = {}
    for cp in range(0x4E00, 0x9FFF + 1):
        ch = chr(cp)
        pys = pinyin(ch, style=Style.NORMAL, heteronym=True, errors="ignore")
        if pys and pys[0]:
            py_map[ch] = sorted(set(pys[0]))
    py_path = os.path.join(out_dir, "zh_pinyin_map.json")
    with open(py_path, "w", encoding="utf-8") as f:
        json.dump(py_map, f, ensure_ascii=False, separators=(",", ":"))

    short_ratio = sum(1 for r in plan_rows if r["bucket"] == "zh_short") / max(
        sum(1 for r in plan_rows if r["bucket"].startswith("zh")), 1
    )
    print(
        f"prepared {len(plan_rows)} sentences -> {plan_path} "
        f"(zh_core={len(zh_pick)}, zh_short={len(short_pick)} [{short_ratio*100:.1f}% of zh], "
        f"cs={len(cs_pick)}, en={len(en_pick)}; excluded_eval={len(excl)})"
    )
    return plan_path


def measure_audio(wav_path: str, bucket: str, ref_norm: str) -> dict[str, Any]:
    import numpy as np
    import soundfile as sf

    x, sr = sf.read(wav_path, dtype="float32")
    if x.ndim > 1:
        x = x.mean(axis=1)
    dur = len(x) / sr
    peak = float(np.max(np.abs(x))) if len(x) else 0.0
    hop = int(sr * 0.02)
    n = len(x) // hop
    if n <= 0:
        return dict(sr=sr, dur_s=0.0, body_s=0.0, deadair_pct=100.0, floor_db=-120.0,
                    peak_abs=peak, body_rate=0.0)
    rms = np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    db = 20.0 * np.log10(rms)
    active = db > -40.0
    deadair_pct = float(np.mean(~active) * 100.0)
    floor_db = float(np.percentile(db, 10))
    idx = np.nonzero(active)[0]
    body_s = float((idx[-1] - idx[0] + 1) * 0.02) if idx.size else 0.0
    if bucket == "en":
        units = len(norm_en_words(ref_norm))
    else:
        units = len(norm_zh_chars(ref_norm))
    body_rate = units / max(body_s, 0.1)
    return dict(
        sr=int(sr),
        dur_s=round(dur, 3),
        body_s=round(body_s, 3),
        deadair_pct=round(deadair_pct, 1),
        floor_db=round(floor_db, 1),
        peak_abs=round(peak, 4),
        body_rate=round(body_rate, 2),
    )


def resolve_qwen_model(model_arg: str | None) -> str:
    if model_arg and os.path.exists(model_arg):
        return model_arg
    matches = sorted(glob.glob(DEFAULT_QWEN_GLOB))
    if not matches:
        raise FileNotFoundError(f"Qwen3-TTS-1.7B-Base-4bit snapshot not found at {DEFAULT_QWEN_GLOB}")
    return matches[0]


def synthesize_batch(
    plan_rows: list[dict[str, Any]],
    out_dir: str,
    model_path: str,
    ref_wav: str,
    ref_txt: str,
    only_ids: set[str] | None = None,
    attempt: int = 0,
) -> dict[str, dict[str, Any]]:
    from mlx_audio.tts.generate import generate_audio
    from mlx_audio.tts.utils import load_model

    wav_dir = os.path.join(out_dir, "wavs")
    os.makedirs(wav_dir, exist_ok=True)
    manifest_path = os.path.join(out_dir, "synth_manifest.jsonl")

    existing: dict[str, dict[str, Any]] = {}
    if os.path.exists(manifest_path):
        with open(manifest_path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    existing[rec["id"]] = rec

    todo = []
    for r in plan_rows:
        sid = r["id"]
        if only_ids is not None:
            if sid in only_ids:
                todo.append(r)
        else:
            dst = os.path.join(wav_dir, f"{sid}.wav")
            if sid in existing and os.path.exists(dst) and os.path.getsize(dst) > 2000:
                continue
            todo.append(r)

    if not todo:
        print(f"[synth] nothing to generate (existing={len(existing)})", flush=True)
        return existing

    t_load0 = time.perf_counter()
    model = load_model(model_path)
    load_s = time.perf_counter() - t_load0
    print(f"[synth] loaded Qwen3-TTS-1.7B in {load_s:.2f}s; todo={len(todo)} (attempt={attempt})", flush=True)

    t0 = time.perf_counter()
    made = 0
    tot_audio = 0.0
    tot_wall = 0.0
    for r in todo:
        sid = r["id"]
        dst = os.path.join(wav_dir, f"{sid}.wav")
        prefix = f"_tmp_{sid}_a{attempt}"
        t_u0 = time.perf_counter()
        err = ""
        try:
            generate_audio(
                model=model,
                text=r["teacher_text"],
                ref_audio=ref_wav,
                ref_text=ref_txt,
                lang_code=r["lang"],
                output_path=wav_dir,
                file_prefix=prefix,
                play=False,
                verbose=False,
            )
            src = os.path.join(wav_dir, f"{prefix}_000.wav")
            if not os.path.exists(src):
                raise RuntimeError("missing output wav")
            shutil.move(src, dst)
        except Exception as exc:  # noqa: BLE001
            err = repr(exc)[:200]
        wall = time.perf_counter() - t_u0

        rec = dict(r)
        rec["wav"] = dst
        rec["attempt"] = attempt
        rec["wall_s"] = round(wall, 3)
        rec["synth_err"] = err
        if not err and os.path.exists(dst):
            st = measure_audio(dst, r["bucket"], r["ref_norm"])
            rec.update(st)
            tot_audio += st["dur_s"]
            tot_wall += wall
        existing[sid] = rec
        made += 1
        with open(manifest_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if made % 20 == 0 or made == len(todo):
            rtf = tot_audio / max(tot_wall, 1e-6)
            eta_m = ((len(todo) - made) * (tot_wall / max(made, 1))) / 60.0
            print(
                f"[synth] {made}/{len(todo)} (attempt={attempt}) | RTF={rtf:.2f}x | "
                f"elapsed={(time.perf_counter()-t0)/60:.1f}m | eta={eta_m:.1f}m",
                flush=True,
            )

    # Rewrite deduplicated manifest keeping latest attempt per id
    with open(manifest_path, "w", encoding="utf-8") as f:
        for r in plan_rows:
            if r["id"] in existing:
                f.write(json.dumps(existing[r["id"]], ensure_ascii=False) + "\n")
    return existing


def run_loopback_gate(
    records: dict[str, dict[str, Any]],
    plan_rows: list[dict[str, Any]],
    out_dir: str,
    ref_wav: str,
    reuse_passed: bool = False,
) -> tuple[dict[str, Any], list[str]]:
    """Verify every synthesized wav with Paraformer-zh / Whisper large-v3 + CAM++ + audio health."""
    import mlx_whisper
    import numpy as np
    import opencc
    import sherpa_onnx
    import soundfile as sf
    from math import gcd
    from scipy.signal import resample_poly

    t2s = opencc.OpenCC("t2s")

    # Load compact char -> pinyin set map (generated by --prepare-plan) for homophone-aware zh gating
    py_map_path = os.path.join(out_dir, "zh_pinyin_map.json")
    py_map: dict[str, set[str]] = {}
    if os.path.exists(py_map_path):
        raw_py = json.load(open(py_map_path, encoding="utf-8"))
        py_map = {k: set(v) for k, v in raw_py.items()}

    def compute_zh_per(ref: str, hyp: str) -> float:
        """Phonetic (syllable) edit rate: homophones (e.g. 兆铭 vs 照明) count as 0 error."""
        r_s, h_s = norm_zh_chars(ref), norm_zh_chars(hyp)
        if not py_map:
            return edit_distance(r_s, h_s) / max(len(r_s), 1)
        m, n = len(r_s), len(h_s)
        prev = list(range(n + 1))
        for i, ca in enumerate(r_s, 1):
            sa = py_map.get(ca, {ca})
            cur = [i]
            for j, cb in enumerate(h_s, 1):
                sb = py_map.get(cb, {cb})
                cost = 0 if (ca == cb or bool(sa & sb)) else 1
                cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost))
            prev = cur
        return prev[n] / max(m, 1)

    # 1) Load Paraformer-zh for zh_core / zh_short
    para_onnx = os.path.join(DEFAULT_PARAFORMER_DIR, "model.int8.onnx")
    if not os.path.exists(para_onnx):
        para_onnx = os.path.join(DEFAULT_PARAFORMER_DIR, "model.onnx")
    paraformer = sherpa_onnx.OfflineRecognizer.from_paraformer(
        paraformer=para_onnx,
        tokens=os.path.join(DEFAULT_PARAFORMER_DIR, "tokens.txt"),
        num_threads=4,
        sample_rate=16000,
        feature_dim=80,
        decoding_method="greedy_search",
        debug=False,
    )

    # 2) Load CAM++ speaker extractor
    spk_cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=DEFAULT_CAMPPLUS, num_threads=2)
    spk_ex = sherpa_onnx.SpeakerEmbeddingExtractor(spk_cfg)

    def read16k(path: str) -> np.ndarray:
        w, sr = sf.read(path, dtype="float32", always_2d=False)
        if w.ndim > 1:
            w = w.mean(axis=1)
        if sr != 16000:
            g = gcd(int(sr), 16000)
            w = resample_poly(w, 16000 // g, int(sr) // g).astype(np.float32)
        return np.ascontiguousarray(w, dtype=np.float32)

    def spk_emb(path: str) -> np.ndarray:
        w16 = read16k(path)
        s = spk_ex.create_stream()
        s.accept_waveform(16000, w16)
        s.input_finished()
        e = np.asarray(spk_ex.compute(s), dtype=np.float32)
        return e / max(float(np.linalg.norm(e)), 1e-8)

    ref_emb = spk_emb(ref_wav)

    prev_passed: dict[str, dict[str, Any]] = {}
    if reuse_passed:
        gp = os.path.join(out_dir, "golden_manifest.jsonl")
        if os.path.exists(gp):
            for l in open(gp, encoding="utf-8"):
                if l.strip():
                    r0 = json.loads(l)
                    if r0.get("gate_pass"):
                        prev_passed[r0["id"]] = r0
            print(f"[gate] --reuse-passed loaded {len(prev_passed)} previously passed rows", flush=True)

    passed_rows = []
    rejected_rows = []
    failed_ids = []
    by_bucket: dict[str, list[dict[str, Any]]] = {}
    embs_by_bucket: dict[str, list[np.ndarray]] = {}
    reason_counts: dict[str, int] = {}

    t0 = time.perf_counter()
    reused_n = 0
    ordered = [records[r["id"]] for r in plan_rows if r["id"] in records]
    for idx, rec in enumerate(ordered, 1):
        sid = rec["id"]
        bucket = rec["bucket"]

        # Fast-path: unchanged passed utterance from prior pass (e.g. attempt=0 unaffected by reroll)
        pp = prev_passed.get(sid)
        if (
            pp is not None
            and pp.get("attempt", 0) == rec.get("attempt", 0)
            and pp.get("wav") == rec.get("wav")
            and os.path.exists(rec.get("wav", ""))
        ):
            rec_use = dict(pp)
            by_bucket.setdefault(bucket, []).append(rec_use)
            passed_rows.append(rec_use)
            if len(embs_by_bucket.get(bucket, [])) < 300:
                embs_by_bucket.setdefault(bucket, []).append(spk_emb(rec_use["wav"]))
            reused_n += 1
            if idx % 500 == 0 or idx == len(ordered):
                print(
                    f"[gate] {idx}/{len(ordered)} | pass={len(passed_rows)} "
                    f"({len(passed_rows)/idx*100:.1f}%) | reused={reused_n} | elapsed={time.perf_counter()-t0:.1f}s",
                    flush=True,
                )
            continue

        reasons: list[str] = []

        if rec.get("synth_err") or not os.path.exists(rec.get("wav", "")):
            reasons.append("synth_error")
            rec["gate_pass"] = False
            rec["gate_reasons"] = reasons
            rejected_rows.append(rec)
            failed_ids.append(sid)
            reason_counts["synth_error"] = reason_counts.get("synth_error", 0) + 1
            continue

        # Audio health checks
        dur_s = float(rec.get("dur_s", 0.0))
        deadair = float(rec.get("deadair_pct", 100.0))
        peak_abs = float(rec.get("peak_abs", 1.0))
        body_rate = float(rec.get("body_rate", 0.0))
        if dur_s < 0.6 or dur_s > 25.0:
            reasons.append(f"dur_out_of_range({dur_s:.2f}s)")
        if deadair > 52.0:
            reasons.append(f"high_deadair({deadair:.1f}%)")
        if peak_abs >= 0.999 or peak_abs < 0.03:
            reasons.append(f"peak_bad({peak_abs:.3f})")
        if bucket == "zh_core" and not (2.4 <= body_rate <= 6.8):
            reasons.append(f"rate_zh({body_rate:.2f})")
        elif bucket == "zh_short" and not (1.8 <= body_rate <= 7.5):
            reasons.append(f"rate_short({body_rate:.2f})")
        elif bucket == "cs" and not (1.6 <= body_rate <= 6.5):
            reasons.append(f"rate_cs({body_rate:.2f})")
        elif bucket == "en" and not (1.2 <= body_rate <= 5.0):
            reasons.append(f"rate_en({body_rate:.2f})")

        # Speaker similarity
        emb = spk_emb(rec["wav"])
        spk_cos = float(np.dot(emb, ref_emb))
        rec["campp_vs_ref"] = round(spk_cos, 4)
        # Cross-lingual en naturally scores slightly lower than same-lang zh on CAM++
        spk_min = 0.50 if bucket == "en" else 0.62
        if spk_cos < spk_min:
            reasons.append(f"low_spk_sim({spk_cos:.3f}<{spk_min})")

        # ASR loopback
        if bucket in ("zh_core", "zh_short"):
            w16 = read16k(rec["wav"])
            st = paraformer.create_stream()
            st.accept_waveform(16000, w16)
            paraformer.decode_stream(st)
            hyp = st.result.text.strip()
            err_rate = compute_cer(rec["ref_norm"], hyp)
            per_rate = compute_zh_per(rec["ref_norm"], hyp)
            rec["asr_hyp"] = hyp
            rec["asr_err"] = round(err_rate, 4)
            rec["asr_per"] = round(per_rate, 4)
            # Gate on phonetic syllable error rate (homophone-safe) + hard cap on raw CER
            n_chars = len(norm_zh_chars(rec["ref_norm"]))
            max_per = 0.04 if n_chars >= 12 else (1.0 / max(n_chars, 1) * 0.5)
            if per_rate > max_per or err_rate > 0.25:
                reasons.append(f"zh_per({per_rate*100:.1f}%,cer={err_rate*100:.1f}%)")
        elif bucket == "cs":
            wout = mlx_whisper.transcribe(
                read16k(rec["wav"]), path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="zh"
            )
            hyp = t2s.convert(wout["text"].strip())
            err_rate = compute_cer(rec["ref_norm"], hyp)
            en_rec = compute_en_recall(rec.get("en_terms", []), hyp)
            rec["asr_hyp"] = hyp
            rec["asr_err"] = round(err_rate, 4)
            rec["cs_en_recall"] = round(en_rec, 4)
            if err_rate > 0.06:
                reasons.append(f"cs_cer({err_rate*100:.1f}%)")
            if en_rec < 0.999:
                reasons.append(f"cs_en_miss({en_rec:.2f})")
        else:
            wout = mlx_whisper.transcribe(
                read16k(rec["wav"]), path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="en"
            )
            hyp = wout["text"].strip()
            # Whisper inverse-normalizes spoken numbers back to digits ("fifteen fifty-two" -> "1552").
            # Compare against both raw_text and num2words-expanded teacher_text so valid speech isn't false-rejected.
            hyp_exp, _ = make_teacher_text_and_ref(hyp, "en")
            err_rate = min(
                compute_wer(rec["raw_text"], hyp),
                compute_wer(rec["teacher_text"], hyp_exp),
                compute_wer(rec["ref_norm"], hyp),
            )
            rec["asr_hyp"] = hyp
            rec["asr_err"] = round(err_rate, 4)
            if err_rate > 0.08:
                reasons.append(f"en_wer({err_rate*100:.1f}%)")

        rec["gate_pass"] = len(reasons) == 0
        rec["gate_reasons"] = reasons
        by_bucket.setdefault(bucket, []).append(rec)
        if rec["gate_pass"]:
            passed_rows.append(rec)
            embs_by_bucket.setdefault(bucket, []).append(emb)
        else:
            rejected_rows.append(rec)
            failed_ids.append(sid)
            for rs in reasons:
                tag = rs.split("(")[0]
                reason_counts[tag] = reason_counts.get(tag, 0) + 1

        if idx % 25 == 0 or idx == len(ordered):
            print(
                f"[gate] {idx}/{len(ordered)} | pass={len(passed_rows)} "
                f"({len(passed_rows)/idx*100:.1f}%) | elapsed={time.perf_counter()-t0:.1f}s",
                flush=True,
            )

    # Compute per-bucket summary & within-bucket speaker consistency
    bucket_summary = {}
    for b, rows in sorted(by_bucket.items()):
        p = [r for r in rows if r["gate_pass"]]
        embs = embs_by_bucket.get(b, [])
        self_sim = None
        if len(embs) >= 2:
            M = np.stack(embs)
            G = M @ M.T
            iu = np.triu_indices(len(embs), k=1)
            self_sim = round(float(G[iu].mean()), 4)
        bucket_summary[b] = {
            "n": len(rows),
            "passed": len(p),
            "pass_rate": round(len(p) / max(len(rows), 1), 4),
            "all_asr_err_mean": round(float(np.mean([r.get("asr_err", 1.0) for r in rows])), 4),
            "pass_asr_err_mean": round(float(np.mean([r["asr_err"] for r in p])), 4) if p else None,
            "pass_en_recall": (
                round(float(np.mean([r.get("cs_en_recall", 1.0) for r in p])), 4)
                if (b == "cs" and p) else None
            ),
            "pass_campp_vs_ref": round(float(np.mean([r["campp_vs_ref"] for r in p])), 4) if p else None,
            "pass_campp_self_sim": self_sim,
            "pass_deadair_mean": round(float(np.mean([r["deadair_pct"] for r in p])), 1) if p else None,
            "pass_floor_db_p50": round(float(np.median([r["floor_db"] for r in p])), 1) if p else None,
            "pass_audio_s": round(float(sum(r["dur_s"] for r in p)), 1),
        }

    report = {
        "n_total": len(ordered),
        "n_passed": len(passed_rows),
        "n_rejected": len(rejected_rows),
        "pass_rate": round(len(passed_rows) / max(len(ordered), 1), 4),
        "golden_audio_min": round(sum(r["dur_s"] for r in passed_rows) / 60.0, 2),
        "reason_counts": dict(sorted(reason_counts.items(), key=lambda kv: -kv[1])),
        "by_bucket": bucket_summary,
        "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024), 1),
    }

    with open(os.path.join(out_dir, "golden_manifest.jsonl"), "w", encoding="utf-8") as f:
        for r in passed_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(out_dir, "rejected.jsonl"), "w", encoding="utf-8") as f:
        for r in rejected_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(out_dir, "gate_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print("\n=== S2a GATE REPORT ===")
    print(json.dumps(report, indent=2, ensure_ascii=False), flush=True)
    return report, failed_ids


def selftest() -> None:
    assert expand_en_hyphen_code("Verify SHA-256 and UTF-8 now") == "Verify SHA two five six and UTF-8 now"
    assert compute_cer("今天天气很好", "今天天气很好。") == 0.0
    assert abs(compute_wer("The quick fox", "the quick brown fox") - 1 / 3) < 1e-6
    assert extract_en_terms("帮我 check 一下 p99 latency 和 Rust") == ["check", "p99", "latency", "rust"]
    assert compute_en_recall(["check", "p99", "latency"], "帮我 check 一下 P99 latency") == 1.0
    assert compute_en_recall(["kubernetes", "redis"], "我们在 QberDays 集群里用 Redis") == 0.5
    en_u, _ = make_teacher_text_and_ref("streaming audio in 38ms at 24kHz", "en")
    assert "thirty-eight milliseconds" in en_u.lower() and "twenty-four kilohertz" in en_u.lower(), en_u
    print("SELFTEST PASS (7/7 assertions)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--prepare-plan", action="store_true")
    ap.add_argument("--synth", action="store_true")
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--run-all", action="store_true")
    ap.add_argument("--out", default=os.path.join(ROOT, ".tmp/bench/v25_s2a"))
    ap.add_argument("--n-zh", type=int, default=120)
    ap.add_argument("--n-short", type=int, default=80)
    ap.add_argument("--n-cs", type=int, default=150)
    ap.add_argument("--n-en", type=int, default=150)
    ap.add_argument("--limit", type=int, default=0, help="cap rows for quick smoke test")
    ap.add_argument("--rerolls", type=int, default=1, help="auto-reroll failed rows N times")
    ap.add_argument("--seed", type=int, default=20261211)
    ap.add_argument("--model", default=None)
    ap.add_argument("--ref-wav", default=DEFAULT_REF_WAV)
    ap.add_argument("--ref-txt", default=DEFAULT_REF_TXT)
    ap.add_argument("--voice-config", default="", help="JSON with relative ref_audio and ref_text (e.g. configs/v25_voice_locked.json)")
    ap.add_argument("--exclude-plan", action="append", default=[], help="Exclude raw_text already present in prior plan.jsonl(s)")
    ap.add_argument("--reuse-passed", action="store_true", help="Reuse ASR gate results for unchanged passed rows in golden_manifest.jsonl")
    args = ap.parse_args()

    if args.voice_config:
        vc_path = args.voice_config if os.path.isabs(args.voice_config) else os.path.join(ROOT, args.voice_config)
        vc = json.loads(open(vc_path, encoding="utf-8").read())
        ref_rel = vc["ref_audio"]
        args.ref_wav = ref_rel if os.path.isabs(ref_rel) else os.path.join(ROOT, ref_rel)
        args.ref_txt = vc["ref_text"]

    if args.selftest:
        selftest()
        return

    if args.prepare_plan:
        prepare_plan(args.out, args.n_zh, args.n_short, args.n_cs, args.n_en, args.seed, exclude_plans=args.exclude_plan)
        return

    plan_path = os.path.join(args.out, "plan.jsonl")
    if not os.path.exists(plan_path):
        raise SystemExit(f"missing {plan_path}; run --prepare-plan in training venv first")
    plan_rows = [json.loads(l) for l in open(plan_path, encoding="utf-8") if l.strip()]
    if args.limit > 0:
        # Stratified slice across buckets for smoke tests
        by_b: dict[str, list[dict[str, Any]]] = {}
        for r in plan_rows:
            by_b.setdefault(r["bucket"], []).append(r)
        picked = []
        i = 0
        while len(picked) < args.limit:
            added = False
            for b in ("zh_core", "zh_short", "cs", "en"):
                if i < len(by_b.get(b, [])) and len(picked) < args.limit:
                    picked.append(by_b[b][i])
                    added = True
            if not added:
                break
            i += 1
        plan_rows = picked

    model_path = resolve_qwen_model(args.model)
    records: dict[str, dict[str, Any]] = {}
    if args.synth or args.run_all:
        records = synthesize_batch(plan_rows, args.out, model_path, args.ref_wav, args.ref_txt, attempt=0)
    else:
        mpath = os.path.join(args.out, "synth_manifest.jsonl")
        for l in open(mpath, encoding="utf-8"):
            if l.strip():
                rec = json.loads(l)
                records[rec["id"]] = rec

    if args.gate or args.run_all:
        report, failed_ids = run_loopback_gate(records, plan_rows, args.out, args.ref_wav, reuse_passed=args.reuse_passed)
        if args.run_all and args.rerolls > 0 and failed_ids:
            for r_i in range(1, args.rerolls + 1):
                if not failed_ids:
                    break
                print(f"\n[reroll {r_i}/{args.rerolls}] re-synthesizing {len(failed_ids)} failed rows...", flush=True)
                records = synthesize_batch(
                    plan_rows, args.out, model_path, args.ref_wav, args.ref_txt,
                    only_ids=set(failed_ids), attempt=r_i,
                )
                report, failed_ids = run_loopback_gate(records, plan_rows, args.out, args.ref_wav, reuse_passed=True)


if __name__ == "__main__":
    main()
