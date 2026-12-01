#!/usr/bin/env python
"""Public benchmark harness (release-readiness P1-3): one frozen sentence set, three systems,
the same instruments, the same idle machine.

Why this file exists
--------------------
Every number in the repo so far compares *our student against our teacher* on sentences drawn
from the training corpus. That answers "did distillation preserve the teacher", not "why should
anyone run this model instead of Kokoro-82M or Piper". A horizontal table needs the opposite:
each system driving its own user-facing runtime, on one fixed list, measured by instruments we
already validated (`asr_zh_cer.py`, `asr_en_wer.py`, `whisper_cs.py`, `utmos_score.py`).

Two subcommands, so that "render" and "measure" stay separate (a renderer bug must not be able
to hide inside a scoring script):

  synth  --system {ours,kokoro82m,piper} --set S.jsonl --out DIR
         Render audio for the frozen set with ONE system. Writes DIR/manifest.jsonl + DIR/wav/.
         Run it with the interpreter that can import that system: ours/kokoro82m -> training
         venv; piper -> a venv with `piper-tts` (see release/benchmarks/README.md).

  report --dir BENCH_ROOT [--systems ours,kokoro82m,piper]
         Score every system dir with the repo's instruments and emit table.json + BENCHMARKS.md.

Measurement contract (the same discipline as the rest of the repo)
------------------------------------------------------------------
  * `ref` is the sentence as written; `ref_norm` is what the front end actually spoke, so
    AGENTS.md #12 applies: cn2an for zh/cs, untouched for en (make_eval_set.py has the long
    version of that argument).
  * RTF = wall synth time / audio duration, measured over the batch, model load EXCLUDED and
    reported separately. It is only meaningful on an idle machine (`rtf_bench.py` refuses when
    busy; this script records `load_avg` so a reader can tell).
  * Peak RSS = `ru_maxrss` at exit (macOS reports bytes). One system per process, by design.
  * Three-valued results: a bucket a system cannot do (Piper has no code-switched zh/en model)
    is written as "n/a" with a reason. It is never 0 and never PASS. A missing wav is INCOMPLETE.
  * No voice name is hardcoded: names and language tags come from `scripts/voices.py`, which
    derives them from `data/config_zh.json` (AGENTS.md #7).

usage (repo root):
  # ours (training venv, CPU, 2 threads)
  vendor/paradee/training/.venv/bin/python scripts/public_bench.py synth \
      --system ours --set release/benchmarks/eval_set.jsonl --out out/bench/v121/ours --threads 2

  # Kokoro-82M upstream (same venv; uses the pip `kokoro` package = the user path)
  vendor/paradee/training/.venv/bin/python scripts/public_bench.py synth \
      --system kokoro82m --set release/benchmarks/eval_set.jsonl --out out/bench/v121/kokoro82m

  # Piper (a venv with piper-tts; zh + en voices, cs unsupported)
  .tmp/bench/piper/venv/bin/python scripts/public_bench.py synth \
      --system piper --set release/benchmarks/eval_set.jsonl --out out/bench/v121/piper \
      --piper-zh .tmp/bench/piper/voices/zh_CN-huayan-medium.onnx \
      --piper-en .tmp/bench/piper/voices/en_US-lessac-medium.onnx

  # score everything
  vendor/paradee/training/.venv/bin/python scripts/public_bench.py report \
      --dir out/bench/v121 --out out/bench/v121
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

LANGS = ("zh", "en", "cs")
SYSTEMS = ("ours", "kokoro82m", "piper", "melotts", "primetts21")

# documented checkpoint identity, printed in the "what exactly ran" table. A row labelled only
# "Kokoro-82M" would be read as the stock v1.0 checkpoint -- which cannot speak Chinese at all.
CHECKPOINTS = {
    "ours": ["models/paradee_zh_en_v1.2.1/paradee_int8.onnx"],
    "kokoro82m": ["hexgrad/Kokoro-82M-v1.1-zh (zh, cs; voice zf_023)",
                  "hexgrad/Kokoro-82M (en; voice af_heart)"],
    "piper": ["rhasspy/piper-voices zh_CN-huayan-medium",
              "rhasspy/piper-voices en_US-lessac-medium"],
    "melotts": ["myshell-ai/MeloTTS-Chinese (checkpoint.pth)",
                "myshell-ai/MeloTTS-English-v3 (checkpoint.pth)"],
    "primetts21": ["Luigi/PrimeTTS v21_mbistft_16k/primetts_v21_3voice.onnx (sid=0 Xinran)"],
}

# what each system cannot do, stated once. The table prints this instead of a fake number.
UNSUPPORTED = {
    "piper": {"cs": "Piper has no code-switched zh+en voice; a Chinese voice reads English letters "
                   "as pinyin, which is not the capability under test."},
}


# ----------------------------------------------------------------------------- shared helpers
def load_set(path, limit=0):
    """Read + validate the frozen set. Anything ambiguous fails here, not three hours later."""
    rows = []
    seen_ids, seen_text = set(), {}
    with open(path, encoding="utf-8") as f:
        for ln, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            r = json.loads(line)
            for k in ("id", "lang", "category", "text"):
                if not r.get(k):
                    raise SystemExit(f"{path}:{ln}: missing {k!r}")
            if r["lang"] not in LANGS:
                raise SystemExit(f"{path}:{ln}: lang {r['lang']!r} not in {LANGS}")
            if r["id"] in seen_ids:
                raise SystemExit(f"{path}:{ln}: duplicate id {r['id']}")
            t = r["text"]
            if t != t.strip() or "\n" in t:
                raise SystemExit(f"{path}:{ln}: text has outer whitespace or newline: {t!r}")
            key = (r["lang"], t)
            if key in seen_text:
                raise SystemExit(f"{path}:{ln}: duplicate sentence (also {seen_text[key]})")
            seen_ids.add(r["id"])
            seen_text[key] = r["id"]
            rows.append(r)
    if limit:
        keep = {}
        out = []
        for r in rows:
            if keep.get(r["lang"], 0) < limit:
                keep[r["lang"]] = keep.get(r["lang"], 0) + 1
                out.append(r)
        rows = out
    if not rows:
        raise SystemExit(f"{path}: no rows")
    return rows


def add_refs(rows):
    """Attach `ref` (as written) and `ref_norm` (as spoken) to every row.

    AGENTS.md #12: the reference must be the text the G2P actually read. For text that has
    already been normalised (the training corpus), `cn2an.transform` alone is enough -- that is
    what make_eval_set.py does. A *public* set has raw user-facing text, so the rule needs one
    more step: the runtime's own `normalize_text(text, "zh")` first. Measured difference on this
    set (2026-12-01): without it, `12,500元` became "十二,五百", `14:05` became "十四:五" and
    `2026-08-14` became "二千零二十六负八负十四" -- a wrong reference that penalises whichever
    system reads the number correctly. Upstream Kokoro then looks *better* on number rows
    because it makes the same mistake as the broken reference.

    So: ref_norm = cn2an.transform(normalize_text(text, "zh"), "an2cn") for zh/cs, text for en.
    `ref_spoken` keeps the intermediate so a reader can audit the rewrite.
    """
    import cn2an
    import paradee_zh
    for r in rows:
        r["ref"] = r["text"]
        if r["lang"] in ("zh", "cs"):
            try:
                spoken = paradee_zh.normalize_text(r["text"], "zh")
                r["ref_spoken"] = spoken
                r["ref_norm"] = cn2an.transform(spoken, "an2cn")
                if r["ref_norm"] == r["text"] and spoken != r["text"]:
                    r["ref_norm_error"] = "normalize_text rewrote the text but cn2an did not fold it"
            except Exception as e:                      # noqa: BLE001 - recorded, never silent
                r["ref_norm"] = r["text"]
                r["ref_norm_error"] = repr(e)
        else:
            r["ref_norm"] = r["text"]
    return rows


def write_wav(path, audio, sr):
    import numpy as np
    a = np.asarray(audio, dtype="float32").reshape(-1)
    if a.size == 0:
        raise RuntimeError("empty waveform")
    pcm = (np.clip(a, -1.0, 1.0) * 32767.0).astype("<i2")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(int(sr))
        f.writeframes(pcm.tobytes())


def wav_dur(path):
    with wave.open(path, "rb") as f:
        return f.getnframes() / float(f.getframerate())


def peak_rss_bytes():
    import resource
    v = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return v if sys.platform == "darwin" else v * 1024      # macOS: bytes, Linux: KiB


def load_avg():
    try:
        return round(os.getloadavg()[0], 2)
    except OSError:
        return None


def sha256(path, limit=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(limit)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def voice_names():
    import voices
    return {"zh": voices.voice_for_lang("zh"), "en": voices.voice_for_lang("en"),
            "cs": voices.voice_for_lang("cs")}


def synth_loop(rows, out, synth_one, sr, label):
    """The only loop. One row -> one wav; any failure is recorded and never becomes a silent 0."""
    os.makedirs(os.path.join(out, "wav"), exist_ok=True)
    man_path = os.path.join(out, "manifest.jsonl")
    n_ok = n_err = 0
    total_audio = total_wall = 0.0
    t_all0 = time.time()
    with open(man_path, "w", encoding="utf-8") as f:
        for i, r in enumerate(rows, 1):
            wav_path = os.path.join(out, "wav", f"{r['id']}.wav")
            rec = dict(r, system=label, wav="", bucket=r["lang"], group=r["lang"],
                       student_wav="", dur=None, wall_s=None, rtf=None, error="")
            t0 = time.time()
            try:
                audio = synth_one(r)
                wall = time.time() - t0
                write_wav(wav_path, audio, sr)
                dur = wav_dur(wav_path)
                if not (0.2 <= dur <= 120.0):
                    raise RuntimeError(f"implausible duration {dur:.2f}s")
                rec.update(wav=wav_path, student_wav=wav_path, dur=round(dur, 3),
                           wall_s=round(wall, 4), rtf=round(wall / max(dur, 1e-9), 3))
                total_audio += dur
                total_wall += wall
                n_ok += 1
            except Exception as e:                      # noqa: BLE001 - recorded, never silent
                rec["error"] = f"{type(e).__name__}: {e}"
                n_err += 1
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            if i % 25 == 0 or i == len(rows):
                print(f"[{label}] {i}/{len(rows)} ok={n_ok} err={n_err} "
                      f"audio={total_audio:.1f}s wall={total_wall:.1f}s "
                      f"rtf={total_audio/max(total_wall,1e-9):.1f}x", flush=True)
    stats = dict(system=label, n=len(rows), n_ok=n_ok, n_err=n_err,
                 audio_s=round(total_audio, 2), wall_s=round(total_wall, 2),
                 rtf_batch=round(total_audio / max(total_wall, 1e-9), 2),
                 t_wall_incl_load_s=round(time.time() - t_all0, 2),
                 peak_rss_mb=round(peak_rss_bytes() / 2**20, 1),
                 load_avg_1m=load_avg(), platform=sys.platform, python=sys.version.split()[0])
    return stats


# ------------------------------------------------------------------------------- systems
def run_ours(rows, out, A):
    import numpy as np
    import paradee_zh

    cfg = os.path.join(ROOT, "data", "config_zh.json")
    model = A.model or os.path.join(ROOT, "models", "paradee_zh_en_v1.2.1", "paradee_int8.onnx")
    assert os.path.exists(model), f"no artifact at {model}"
    t0 = time.time()
    tts = paradee_zh.ParadeeZhEn(model, cfg, threads=A.threads)
    load_s = time.time() - t0
    vmap = voice_names()
    sr = tts.sample_rate

    def synth_one(r):
        wave_ = tts(r["text"], voice=vmap[r["lang"]], speed=1.0)     # join ON (v1.2.1 default)
        return np.asarray(wave_, dtype="float32")

    stats = synth_loop(rows, out, synth_one, sr, "ours")
    stats.update(load_s=round(load_s, 2), threads=A.threads, model=os.path.relpath(model, ROOT),
                 model_bytes=os.path.getsize(model), sample_rate=sr,
                 artifact="int8 ONNX, 4 inputs (deterministic noise), v1.2.1",
                 deterministic=True,
                 frontend="runtime G2P: normalize_text + cn2an + jieba.posseg + pypinyin large table; "
                          "en = misaki G2P + espeak fallback",
                 rss_note="bilingual process: the English front end (spaCy + torch) is built on the "
                          "first English-containing sentence; a Mandarin-only deployment peaks at 567 MB")
    return stats


def run_kokoro(rows, out, A):
    import numpy as np
    from kokoro import KPipeline

    # Fairness: Kokoro's zh G2P needs an `en_callable` for in-sentence English, and the pip
    # default passes None ("Warning: en_callable is None, so English may be removed"). That
    # would score the code-switching bucket against a front end that cannot read the English
    # words -- a front-end defect, not a model difference. So both arms get the SAME zh front
    # end (misaki ZHG2P v1.1 + spacy English G2P), which is exactly what our runtime builds.
    from misaki import en as misaki_en, espeak as misaki_espeak
    en_g2p = misaki_en.G2P(trf=False, british=False,
                           fallback=misaki_espeak.EspeakFallback(british=False), unk="")

    def en_callable(t):
        return en_g2p(t)[0]

    vmap = voice_names()
    t0 = time.time()
    pipes = {"zh": KPipeline(lang_code="z", repo_id="hexgrad/Kokoro-82M-v1.1-zh",
                             en_callable=en_callable),
             "en": KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")}
    load_s = time.time() - t0
    sr = 24000

    def synth_one(r):
        lang = "en" if r["lang"] == "en" else "zh"
        parts = [np.asarray(a, dtype="float32") for _, _, a in pipes[lang](r["text"], voice=vmap[r["lang"]])]
        if not parts:
            raise RuntimeError("KPipeline produced no audio")
        return np.concatenate(parts)

    stats = synth_loop(rows, out, synth_one, sr, "kokoro82m")
    stats.update(load_s=round(load_s, 2), threads=None, sample_rate=sr,
                 artifact="Kokoro-82M fp32: zh/cs = Kokoro-82M-v1.1-zh (voice zf_023), en = Kokoro-82M v1.0 (voice af_heart)",
                 frontend="misaki ZHG2P v1.1 + spacy en_callable (same front end as ours)",
                 rss_note="both pipelines resident (zh 82M + en 82M) plus torch and spaCy")
    return stats


def run_piper(rows, out, A):
    import numpy as np
    from piper import PiperVoice

    assert A.piper_zh and A.piper_en, "--piper-zh and --piper-en are required for --system piper"
    t0 = time.time()
    v = {"zh": PiperVoice.load(A.piper_zh, download_dir=os.path.dirname(A.piper_zh)),
         "en": PiperVoice.load(A.piper_en, download_dir=os.path.dirname(A.piper_en))}
    rates = {k: int(x.config.sample_rate) for k, x in v.items()}
    assert len(set(rates.values())) == 1, f"voices disagree on sample rate: {rates}"
    sr = rates["zh"]
    load_s = time.time() - t0
    tmp = os.path.join(out, "wav", "_tmp.wav")
    os.makedirs(os.path.dirname(tmp), exist_ok=True)

    def synth_one(r):
        if r["lang"] == "cs":
            raise RuntimeError("unsupported: Piper has no code-switched zh+en voice")
        voice = v["en"] if r["lang"] == "en" else v["zh"]
        with wave.open(tmp, "wb") as f:
            voice.synthesize_wav(r["text"], f)
        with wave.open(tmp, "rb") as f:
            sr_ = f.getframerate()
            pcm = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2").astype("float32") / 32768.0
        if sr_ != sr:
            raise RuntimeError(f"voice reported sample rate {sr_} but config said {sr}")
        return pcm

    stats = synth_loop(rows, out, synth_one, sr, "piper")
    if os.path.exists(tmp):
        os.remove(tmp)
    stats.update(load_s=round(load_s, 2), threads=None, sample_rate=sr,
                 voices=[os.path.basename(A.piper_zh), os.path.basename(A.piper_en)],
                 voice_bytes=[os.path.getsize(A.piper_zh), os.path.getsize(A.piper_en)],
                 artifact="Piper VITS fp32 onnx (piper-tts %s), zh_CN-huayan-medium + en_US-lessac-medium, espeak-ng front end" % _piper_version(),
                 rss_note="one voice per language, no torch",
                 unsupported=UNSUPPORTED["piper"])
    return stats


def _piper_version():
    try:
        import importlib.metadata as md
        return md.version("piper-tts")
    except Exception:                                    # noqa: BLE001
        return "?"


def _hf_snapshot(repo_id, required=()):
    """Locate a downloaded HF snapshot without importing huggingface_hub in the bench venv.

    Model files live in the Hugging Face default cache (HF_HOME/hub). The bench never copies
    weights into the repo; this only resolves the path for the adapter.
    """
    import glob
    hub = os.path.join(os.path.expanduser(os.environ.get("HF_HOME") or "~/.cache/huggingface"), "hub")
    slug = "models--" + repo_id.replace("/", "--")
    for snap in reversed(sorted(glob.glob(os.path.join(hub, slug, "snapshots", "*")))):
        if all(os.path.exists(os.path.join(snap, r)) for r in required):
            return snap
    raise SystemExit(f"{repo_id} not found under {hub}; run the download commands in "
                     f"release/benchmarks/README.md first")


def _size_info(system, stats):
    """Merge the measured size table (release/benchmarks/sizes.json) into a stats dict.

    Four columns, all re-measurable with `scripts/bench_size.py`: params, weights, runtime
    (weights + required front-end data + engine library), install (fresh venv + models).
    """
    path = os.path.join(ROOT, "release", "benchmarks", "sizes.json")
    if os.path.exists(path):
        sn = (json.load(open(path, encoding="utf-8")).get("systems") or {}).get(system) or {}
        for k in ("params_m", "weights_bytes", "runtime_bytes", "install_bytes"):
            if sn.get(k) is not None:
                stats[k] = sn[k]
    stats.setdefault("license", {"ours": "Apache-2.0", "kokoro82m": "Apache-2.0",
                                 "piper": "engine MIT, zh voice dataset unknown",
                                 "melotts": "MIT", "primetts21": "Apache-2.0"}.get(system, ""))
    stats["checkpoints"] = CHECKPOINTS.get(system, [])
    return stats


def run_melotts(rows, out, A):
    """MeloTTS (VITS + BERT prosody), 44.1 kHz, one checkpoint per language.

    Two runtime-config deviations, both recorded in public-benchmark-candidates.md §3.7:
      * MPS detection is disabled. melo's BERT branch hardcodes "use MPS when available" and then
        crashes against device='cpu' (`Placeholder storage has not been allocated on MPS device`).
      * speaker ids come from each checkpoint's own config (ZH / EN-US).
    """
    import numpy as np
    import soundfile as sf
    import torch
    torch.backends.mps.is_available = lambda: False
    from melo.api import TTS

    t0 = time.time()
    zh = TTS(language="ZH", device="cpu")
    en = TTS(language="EN", device="cpu")
    load_s = time.time() - t0
    models = {"zh": zh, "en": en, "cs": zh}
    spk = {"zh": "ZH", "en": "EN-US", "cs": "ZH"}
    sr = int(zh.hps.data.sampling_rate)
    params = int(sum(p.numel() for p in zh.parameters()))
    tmp = os.path.join(out, "wav", "_tmp_melo.wav")
    os.makedirs(os.path.dirname(tmp), exist_ok=True)

    def synth_one(r):
        m = models[r["lang"]]
        m.tts_to_file(r["text"], m.hps.data.spk2id[spk[r["lang"]]], tmp)
        wav, sr_ = sf.read(tmp, dtype="float32")
        if sr_ != sr:
            raise RuntimeError(f"read {sr_} Hz but config said {sr}")
        return np.asarray(wav, dtype="float32")

    stats = synth_loop(rows, out, synth_one, sr, "melotts")
    if os.path.exists(tmp):
        os.remove(tmp)
    stats.update(load_s=round(load_s, 2), threads=None, sample_rate=sr,
                 params_m=round(params / 1e6, 3), params_source="sum(p.numel())",
                 artifact="MeloTTS VITS fp32 (torch), CN + EN checkpoints, 44.1 kHz",
                 frontend="melo text front end + BERT prosody (multilingual-uncased / bert-base-uncased)",
                 rss_note="two VITS checkpoints + two BERT prosody models + torch resident",
                 deterministic=False)
    return stats


def run_primetts(rows, out, A):
    """PrimeTTS v2.1: zh-TW + English + in-sentence code-mix, ONNX CPU, 16 kHz.

    Documented deviation: g2pw's DataLoader workers default to 2, which on macOS spawns a process
    pool per call (measured 8.0 s/sentence). `num_workers=0` keeps the same model and the same
    batch semantics; measured 20-190 ms/sentence. Output identity is checked before publishing.
    """
    import numpy as np
    import onnxruntime as ort

    snap = A.primetts_dir or _hf_snapshot("Luigi/PrimeTTS",
                                          ("v21_mbistft_16k/primetts_v21_3voice.onnx",))
    # g2pw downloads its 600 MB model into the CURRENT DIRECTORY by default; keep all bench
    # artifacts in the cache instead of dropping a stray directory into the repo.
    os.environ.setdefault("NLTK_DATA", os.path.expanduser("~/.cache/paradee-bench/nltk_data"))
    g2pw_dir = os.path.expanduser("~/.cache/paradee-bench/primetts/G2PWModel")
    sys.path.insert(0, os.path.join(snap, "scripts"))
    import frontend_bopomofo as F

    t0 = time.time()
    if os.path.isdir(g2pw_dir):
        from g2pw import G2PWConverter
        from g2p_en import G2p
        F._g2pw = G2PWConverter(model_dir=g2pw_dir + "/")
        F._g2pen = G2p()
    else:
        F._lazy()
        F._g2pw.model_dir = g2pw_dir + "/"      # recorded; the model stays where the user put it
    F._g2pw.num_workers = 0
    onnx_path = os.path.join(snap, "v21_mbistft_16k", "primetts_v21_3voice.onnx")
    sess = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
    load_s = time.time() - t0
    sr = 16000
    blank = lambda s: np.array([[0] + [v for x in s for v in (x, 0)]], np.int64)  # noqa: E731

    def synth_one(r):
        o = F.text_to_ids(r["text"])
        if not o["phone_ids"]:
            raise RuntimeError("frontend produced no phones")
        wav = sess.run(None, {
            "x": blank(o["phone_ids"]), "tone": blank(o["tone_ids"]), "lang": blank(o["lang_ids"]),
            "x_lengths": np.array([2 * len(o["phone_ids"]) + 1], np.int64),
            "sid": np.array([0], np.int64),
            "noise_scale": np.array([0.667], np.float32),
            "length_scale": np.array([1.0], np.float32)})[0]
        return np.asarray(wav, dtype="float32").reshape(-1)

    stats = synth_loop(rows, out, synth_one, sr, "primetts21")
    stats.update(load_s=round(load_s, 2), threads=None, sample_rate=sr,
                 model="hf://Luigi/PrimeTTS/v21_mbistft_16k/primetts_v21_3voice.onnx",
                 model_bytes=os.path.getsize(onnx_path),
                 params_m=37.9, params_source="model card (37.9 M deploy)",
                 artifact="PrimeTTS v2.1 MB-iSTFT-VITS fp32 onnx, zh-TW + en + code-mix, 16 kHz",
                 frontend="g2pw bopomofo (bert-base-chinese, num_workers=0) + g2p_en arpabet + text_norm",
                 rss_note="ONNX session + g2pw BERT (torch) + g2p_en; smoke peak ~1.9 GB",
                 deterministic=False)
    return stats


# --------------------------------------------------------------------------------- report
FRONTEND_CATEGORIES = ("number", "tolerant")
FRONTEND_WHY = ("`number` and `tolerant` rows test the FRONT END (digit/currency/date/time formats, "
                "`℃`/`×`/`≈`/`±`/full-width punctuation), not the acoustic model. Splitting them out "
                "is what keeps the aggregate honest: a system whose runtime normalises those patterns "
                "wins these rows even if its model sounds worse, and vice versa.")


def _slices(rows, frontend=FRONTEND_CATEGORIES):
    """Split the rows into 'core text' and 'front-end patterns' and average each."""
    import numpy as np
    core = [r["cer"] for r in rows if r.get("category") not in frontend and r.get("cer") is not None]
    front = [r["cer"] for r in rows if r.get("category") in frontend and r.get("cer") is not None]
    out = {}
    if core:
        out["core"] = {"n": len(core), "cer_mean": round(float(np.mean(core)), 4)}
    if front:
        out["frontend"] = {"n": len(front), "cer_mean": round(float(np.mean(front)), 4)}
    return out


def _by_cat(rows, key):
    """Aggregate one instrument's per-utterance rows by the sentence category."""
    import numpy as np
    acc = {}
    for r in rows:
        if r.get(key) is None:
            continue
        acc.setdefault(r.get("category", "_all"), []).append(float(r[key]))
    return {k: {"n": len(v), "mean": round(float(np.mean(v)), 4),
                "p90": round(float(np.percentile(v, 90)), 4)}
            for k, v in sorted(acc.items())}


def _subset(rows, langs, dst):
    keep = [r for r in rows if r["lang"] in langs]
    with open(dst, "w", encoding="utf-8") as f:
        for r in keep:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return len(keep)


def _run(cmd, label):
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        rc, out, err = p.returncode, p.stdout, p.stderr
    except OSError as e:                     # missing interpreter: an instrument error, not a crash
        rc, out, err = 127, "", f"{type(e).__name__}: {e}"
    dt = time.time() - t0
    ok = rc == 0
    print(f"  [{label}] rc={rc} {dt:.1f}s", flush=True)
    if not ok:
        tail = (err or out or "").strip().splitlines()[-6:]
        print("    " + "\n    ".join(tail), flush=True)
    return ok, dt


def _fresh(out_path, man_path):
    """True when an instrument output is newer than the manifest it was computed from."""
    try:
        return os.path.getmtime(out_path) >= os.path.getmtime(man_path)
    except OSError:
        return False


def run_report(A):
    import numpy as np

    asr_py = A.asr_python
    bench = A.dir
    requested = A.systems or list(SYSTEMS)
    missing = [s for s in requested if not os.path.isdir(os.path.join(bench, s))]
    if missing:
        raise SystemExit(
            f"missing system dir(s) {missing} under {bench}; a table with fewer rows than "
            f"requested is not the table anyone agreed on -- run `synth --system ...` first "
            f"(or pass --systems with the ones you really have)")
    systems = requested
    table = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "bench_dir": bench,
             "set": None, "set_sha256": None,
             "asr_python": asr_py, "systems": {}}
    for s in systems:
        d = os.path.join(bench, s)
        man = os.path.join(d, "manifest.jsonl")
        rows_all = [json.loads(l) for l in open(man, encoding="utf-8")]
        rows = [r for r in rows_all if r.get("wav")]
        res = {"n": len(rows_all), "n_scored": len(rows), "by_lang": {},
               "instrument_errors": []}
        okman = os.path.join(d, "manifest_ok.jsonl")
        with open(okman, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        stats_path = os.path.join(d, "stats.json")
        if os.path.exists(stats_path):
            res["stats"] = json.load(open(stats_path))
            table["set"] = table["set"] or res["stats"].get("set")
            table["set_sha256"] = table["set_sha256"] or res["stats"].get("set_sha256")
        for lang in LANGS:
            sub = [r for r in rows_all if r["lang"] == lang]
            res["by_lang"][lang] = {"n": len(sub), "ok": sum(1 for r in sub if r.get("wav")),
                                    "err": [r["error"] for r in sub if r.get("error")][:5]}
        # ---- zh CER
        sub = os.path.join(d, "manifest_zh.jsonl")
        if _subset(rows, ("zh",), sub):
            out = os.path.join(d, "cer_zh.json")
            ok = bool(A.reuse and _fresh(out, man))
            if not ok:
                ok, _ = _run([asr_py, "scripts/asr_zh_cer.py", "--manifest", sub, "--out", out,
                              "--group-key", "lang"], f"{s}:zh-cer")
            if not ok:
                res["instrument_errors"].append("zh-cer")
            if ok and os.path.exists(out):
                payload = json.load(open(out))
                res["zh_cer"] = payload["summary"].get("zh")
                res["zh_by_category"] = _by_cat(payload["rows"], "cer")
                res["zh_slices"] = _slices(payload["rows"], ("number", "tolerant"))
        # ---- en WER
        sub = os.path.join(d, "manifest_en.jsonl")
        if _subset(rows, ("en",), sub):
            out = os.path.join(d, "wer_en.json")
            ok = bool(A.reuse and _fresh(out, man))
            if not ok:
                ok, _ = _run([asr_py, "scripts/asr_en_wer.py", "--manifest", sub, "--bucket", "en",
                              "--which", "student", "--out", out], f"{s}:en-wer")
            if not ok:
                res["instrument_errors"].append("en-wer")
            if ok and os.path.exists(out):
                rep = json.load(open(out))
                arm = rep["arms"].get("student")
                if arm:
                    # per-utterance WER rows carry no category: zip them with the manifest subset,
                    # which is emitted in the same bucket-filtered order.
                    man_en = [json.loads(l) for l in open(sub, encoding="utf-8")]
                    if len(man_en) == len(arm["utterances"]):
                        cat = {}
                        for m, u in zip(man_en, arm["utterances"]):
                            cat.setdefault(m["category"], []).append(u["wer"])
                        res["en_by_category"] = {k: {"n": len(v), "wer_mean": round(float(np.mean(v)), 4)}
                                                 for k, v in sorted(cat.items())}
                    res["en_wer"] = {k: arm[k] for k in
                                     ("corpus_wer", "mean_utterance_wer", "ci95_corpus_wer", "ref_words")}
                    res["en_wer"]["n"] = len(arm["utterances"])
        # ---- cs (code-switching): CER + English-term recall
        sub = os.path.join(d, "manifest_cs.jsonl")
        if _subset(rows, ("cs",), sub):
            out = os.path.join(d, "cs.json")
            ok = bool(A.reuse and _fresh(out, man))
            if not ok:
                ok, _ = _run([asr_py, "scripts/whisper_cs.py", "--manifest", sub, "--out", out,
                              "--group-key", "lang"], f"{s}:cs")
            if not ok:
                res["instrument_errors"].append("cs")
            if ok and os.path.exists(out):
                payload = json.load(open(out))
                res["cs"] = payload["summary"].get("cs")
                res["cs_by_category"] = _by_cat(payload["rows"], "cer")
        # ---- UTMOS (relative only; this instrument is monotone in silence, see DEPLOY.md)
        out = os.path.join(d, "utmos.json")
        ok = bool(A.reuse and _fresh(out, man))
        if not ok:
            ok, _ = _run([sys.executable, "scripts/utmos_score.py", "--manifest", okman,
                          "--out", out, "--group-key", "lang"], f"{s}:utmos")
        if not ok:
            res["instrument_errors"].append("utmos")
        if ok and os.path.exists(out):
            res["utmos"] = json.load(open(out))["summary"]
        # ---- RTF from the synth stats (not re-measured here: an idle machine was required then)
        table["systems"][s] = res

    os.makedirs(A.out or bench, exist_ok=True)
    tj = os.path.join(A.out or bench, "table.json")
    _sanitize(table)
    json.dump(table, open(tj, "w"), indent=1, ensure_ascii=False)
    md = render_md(table)
    mp = os.path.join(A.out or bench, "BENCHMARKS.md")
    open(mp, "w", encoding="utf-8").write(md)
    print(md)
    print("wrote", tj, "and", mp)
    return table


def _pct(x, n=None, total=None, nd=2):
    if x is None:
        return "n/a"
    txt = f"{100.0 * x:.{nd}f} %"
    if n is not None:
        txt += f" ({n}/{total})" if total else f" ({n})"
        if total and n < total:
            txt += " !INCOMPLETE"
    return txt


PARAMS_FALLBACK = {"ours": 7.885, "kokoro82m": 82.0, "piper": 15.65,
                   "melotts": 49.5, "primetts21": 37.9}


def _mib(b):
    return "n/a" if not b else f"{b / 2**20:.1f}"


def _params(st):
    p = st.get("params_m") or PARAMS_FALLBACK.get(st.get("system"))
    return f"{p:g} M" if p else "n/a"


def render_md(t):
    L = ["# Horizontal benchmark", "",
         f"generated {t['generated_at']} by `scripts/public_bench.py report`; "
         f"set = `{t.get('set') or 'release/benchmarks/eval_set.jsonl'}`; "
         f"ASR = sherpa-onnx Paraformer-zh (zh) + Whisper large-v3 (en, cs); "
         f"UTMOS = UTMOS22 ONNX.",
         "",
         "UTMOS is **relative only** and monotone in silence duration (r=+0.977); it ranks nothing "
         "between systems. RTF excludes model load and needs an idle machine.", "",
         "Machine load (1-min average) during each render: " + _loads(t) + ".",
         "",
         "| system | artifact | params | weights MiB | runtime MiB | install MiB | zh CER ↓ | en WER ↓ | "
         "cs CER ↓ | cs EN-term recall ↑ | UTMOS zh | UTMOS en | load s | RTF ↑ | peak RSS |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s, r in t["systems"].items():
        st = r.get("stats") or {}
        cer = (r.get("zh_cer") or {}).get("cer_mean")
        wer = (r.get("en_wer") or {}).get("corpus_wer")
        cs = r.get("cs") or {}
        ut = r.get("utmos") or {}
        art = st.get("artifact", "")
        nzh = (r.get("zh_cer") or {}).get("n")
        nzh_t = (r.get("by_lang") or {}).get("zh", {}).get("n")
        nen = (r.get("en_wer") or {}).get("n")
        nen_t = (r.get("by_lang") or {}).get("en", {}).get("n")
        ncs = (r.get("cs") or {}).get("n")
        ncs_t = (r.get("by_lang") or {}).get("cs", {}).get("n")
        L.append("| {s} | {art} | {p} | {w} | {rt} | {ins} | {cer} | {wer} | {cs} | {rec} | {uz} | {ue} | {load} | {rtf} | {rss} |".format(
            s=s, art=art, p=_params(st),
            w=_mib(st.get("weights_bytes")), rt=_mib(st.get("runtime_bytes")),
            ins=_mib(st.get("install_bytes")),
            cer=_pct(cer, nzh, nzh_t), wer=_pct(wer, nen, nen_t),
            cs=_pct(cs.get("cer_mean"), ncs, ncs_t),
            rec=("n/a" if cs.get("latin_recall_mean") is None else f"{cs['latin_recall_mean']:.3f}"),
            uz=_f(ut.get("zh", {}).get("mos_mean")), ue=_f(ut.get("en", {}).get("mos_mean")),
            load=("n/a" if st.get("load_s") is None else f"{st['load_s']:.2f}"),
            rtf=("n/a" if not st.get("rtf_batch") else f"{st['rtf_batch']:.1f}×"),
            rss=("n/a" if not st.get("peak_rss_mb") else f"{st['peak_rss_mb']:.0f} MB")))
    L += ["", "## Coverage and refusals", "",
          "| system | lang | n | rendered | note |", "|---|---|---|---|---|"]
    for s, r in t["systems"].items():
        for lang, v in r["by_lang"].items():
            note = ""
            if v["err"]:
                note = v["err"][0][:120]
            L.append(f"| {s} | {lang} | {v['n']} | {v['ok']} | {note} |")
    split = [(s, r["zh_slices"]) for s, r in t["systems"].items() if r.get("zh_slices")]
    if split:
        L += ["", "## Model vs front end (Mandarin rows)", "",
              "| system | core text CER (n) | number + tolerant CER (n) |",
              "|---|---|---|"]
        for s_, sl in split:
            c, f_ = sl.get("core"), sl.get("frontend")
            L.append("| {} | {} | {} |".format(
                s_,
                "n/a" if not c else f"{100.0 * c['cer_mean']:.2f} % ({c['n']})",
                "n/a" if not f_ else f"{100.0 * f_['cer_mean']:.2f} % ({f_['n']})"))
        L += ["", FRONTEND_WHY]
    # exact identity of every row: a table without checkpoints invites the "is that the stock
    # model?" confusion that the first version of this table shipped with.
    ident = [(s_, st_) for s_, st_ in
             ((s_, (r.get("stats") or {})) for s_, r in t["systems"].items())
             if st_.get("checkpoints")]
    if ident:
        L += ["", "## What exactly ran (checkpoint, licence, front end)", "",
              "| system | checkpoints | licence | deterministic | front end |",
              "|---|---|---|---|---|"]
        for s_, st_ in ident:
            L.append("| {} | {} | {} | {} | {} |".format(
                s_, "<br>".join(st_["checkpoints"]), st_.get("license") or "n/a",
                {True: "yes", False: "no"}.get(st_.get("deterministic"), "n/s"),
                st_.get("frontend") or "n/s"))
    notes = [(s, (r.get("stats") or {}).get("rss_note")) for s, r in t["systems"].items()
             if (r.get("stats") or {}).get("rss_note")]
    if notes:
        L += ["", "Peak RSS, in the words of the harness:", ""]
        L += [f"- **{s}**: {n}" for s, n in notes]
    cats = {}
    for s_, r in t["systems"].items():
        for lang, key, field in (("zh", "zh_by_category", "mean"), ("cs", "cs_by_category", "mean"),
                                 ("en", "en_by_category", "wer_mean")):
            for k, v in (r.get(key) or {}).items():
                cats.setdefault((lang, k), {})[s_] = (v[field], v["n"])
    if cats:
        names = list(t["systems"])
        L += ["", "## By sentence category (CER for zh/cs, WER for en)", "",
              "| set | category | n | " + " | ".join(names) + " |",
              "|---|---|---|" + "---|" * len(names)]
        for (lang, cat), vals in sorted(cats.items()):
            n = next((v[1] for v in vals.values()), "")
            L.append(f"| {lang} | {cat} | {n} | " + " | ".join(
                (f"{100.0 * vals[s_][0]:.2f} %" if s_ in vals else "n/a") for s_ in names) + " |")
    partial = [(s_, r) for s_, r in t["systems"].items() if r.get("n_scored", 0) < r.get("n", 0)]
    if partial:
        L += ["", "## Partial renders (subset averages, not bucket averages)", ""]
        for s_, r in partial:
            L.append(f"- **{s_}**: {r['n_scored']}/{r['n']} utterances scored; the bucket cells are "
                     f"marked `!INCOMPLETE` and MUST NOT be quoted as this system's CER/WER.")
    fails = [(s_, e) for s_, r in t["systems"].items() for e in (r.get("instrument_errors") or [])]
    if fails:
        L += ["", "## Measurement failures (a failed instrument is NOT a pass)", ""]
        L += [f"- **{s_}**: `{e}` failed -- that column is n/a because nothing was measured" for s_, e in fails]
    L += ["", "## What this table does NOT say", "",
          "- It is not a MOS panel. No listener study exists (see the model card).",
          "- UTMOS differences between systems are not interpretable as quality (instrument caveat).",
          "- RTF is one machine (M1 Pro, CPU, idle). No x86 / phone rows.",
          "- Piper's `cs` row is n/a by construction, not by failure."]
    return "\n".join(L) + "\n"


ASR_LABEL = "conda env 'ai' (sherpa-onnx Paraformer-zh + mlx Whisper large-v3)"


def _sanitize(t):
    """Strip machine-specific paths before the table is written or published.

    `check_release_hygiene.py` scans tracked JSON for home-directory paths, and a released table
    is a public artifact -- the developer's interpreter path is neither useful nor ours to ship.
    """
    t["asr_python"] = ASR_LABEL
    bd = t.get("bench_dir") or ""
    try:
        t["bench_dir"] = os.path.relpath(bd, ROOT) if os.path.isabs(bd) or bd else bd
    except (TypeError, ValueError):
        t["bench_dir"] = os.path.basename(bd)
    return t


def _loads(t):
    out = []
    for k, v in t["systems"].items():
        la = (v.get("stats") or {}).get("load_avg_1m")
        out.append(f"{k} {la if la is not None else 'n/a'}")
    return ", ".join(out)


def _f(x):
    return "n/a" if x is None else f"{x:.3f}"


# --------------------------------------------------------------------------------- publish
def run_publish(A):
    """Copy the rendered table into the repo and emit per-utterance rows for audit.

    The point is that every published number can be traced to one utterance without shipping
    audio: `results/<system>.jsonl` carries id, category, hypothesis and the score. Audio stays
    in `out/` (never committed) -- the fixed sentence list plus the scores are enough to re-run.
    """
    src = os.path.join(A.dir, "BENCHMARKS.md")
    tjson = os.path.join(A.dir, "table.json")
    assert os.path.exists(src), f"run `report` first: no {src}"
    dst = A.out
    os.makedirs(os.path.join(dst, "results"), exist_ok=True)
    shutil.copy2(src, os.path.join(dst, "BENCHMARKS.md"))

    table = _sanitize(json.load(open(tjson, encoding="utf-8")))
    json.dump(table, open(os.path.join(dst, "table.json"), "w"), indent=1, ensure_ascii=False)
    for s in table["systems"]:
        d = os.path.join(A.dir, s)
        rows = {}
        def merge(fname, fields):
            p = os.path.join(d, fname)
            if not os.path.exists(p):
                return
            for r in json.load(open(p, encoding="utf-8"))["rows"]:
                e = rows.setdefault(r["id"], {"id": r["id"], "lang": r["lang"],
                                              "category": r["category"]})
                for f in fields:
                    if r.get(f) is not None:
                        e[f] = r[f]
        merge("cer_zh.json", ("cer", "hyp"))
        merge("cs.json", ("cer", "latin_recall", "latin_missed", "hyp"))
        merge("utmos.json", ("mos",))
        wp = os.path.join(d, "wer_en.json")
        if os.path.exists(wp):
            man = [json.loads(l) for l in open(os.path.join(d, "manifest_en.jsonl"), encoding="utf-8")]
            arm = json.load(open(wp, encoding="utf-8"))["arms"].get("student")
            if arm and len(arm["utterances"]) == len(man):
                for m, u in zip(man, arm["utterances"]):
                    e = rows.setdefault(m["id"], {"id": m["id"], "lang": m["lang"],
                                                  "category": m["category"]})
                    e.update(wer=round(u["wer"], 4), hyp=u["hyp"],
                             ref_words=u.get("ref_words"), edits=u.get("edits"))
        out = os.path.join(dst, "results", f"{s}.jsonl")
        with open(out, "w", encoding="utf-8") as f:
            for rid in sorted(rows):
                f.write(json.dumps(rows[rid], ensure_ascii=False) + "\n")
        print(f"ok  {out} ({len(rows)} rows)")
    print("published to", dst)


# ----------------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("synth")
    s.add_argument("--system", required=True, choices=SYSTEMS)
    s.add_argument("--set", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--limit", type=int, default=0)
    s.add_argument("--threads", type=int, default=2)
    s.add_argument("--model", default="")
    s.add_argument("--piper-zh", default="")
    s.add_argument("--piper-en", default="")
    s.add_argument("--primetts-dir", default="",
                   help="PrimeTTS snapshot dir (default: Hugging Face cache)")

    r = sub.add_parser("report")
    r.add_argument("--dir", required=True)
    r.add_argument("--systems", default="")
    r.add_argument("--out", default="")
    r.add_argument("--asr-python", default=os.path.expanduser("~/miniconda3/envs/ai/bin/python"))
    r.add_argument("--reuse", action="store_true",
                   help="reuse instrument outputs newer than the manifest instead of re-running ASR/UTMOS")

    pub = sub.add_parser("publish")
    pub.add_argument("--dir", required=True, help="output of `report` (out/bench/p13)")
    pub.add_argument("--out", default=os.path.join(ROOT, "release", "benchmarks"))

    A = ap.parse_args()
    if A.cmd == "synth":
        rows = add_refs(load_set(A.set, A.limit))
        os.makedirs(A.out, exist_ok=True)
        fn = {"ours": run_ours, "kokoro82m": run_kokoro, "piper": run_piper,
              "melotts": run_melotts, "primetts21": run_primetts}[A.system]
        stats = _size_info(A.system, fn(rows, A.out, A))
        stats["set"] = os.path.relpath(A.set, ROOT)
        stats["set_sha256"] = sha256(A.set)
        json.dump(stats, open(os.path.join(A.out, "stats.json"), "w"), indent=1, ensure_ascii=False)
        print(json.dumps(stats, indent=1, ensure_ascii=False))
        return 0
    if A.cmd == "report":
        A.systems = [x for x in A.systems.split(",") if x] if A.systems else []
        run_report(A)
    else:
        run_publish(A)
    return 0


if __name__ == "__main__":
    sys.exit(main())
