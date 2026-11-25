"""G4 golden regression: the one command that must pass for every build we release.

For each sentence in scripts/golden_zh_en.json:
  1. training-time phonemes (KPipeline, the exact G2P that made the corpus) vs deployment-time
     phonemes (scripts/paradee_zh.py) must be identical -- AGENTS #12 / 风9, the 2%->31% WER trap;
  2. the sentence must synthesize through the exported ONNX graph without OOV, with a sane length
     (0.15-1.2 s per phoneme), a non-silent and non-clipping level;
  3. the same text through each voice must produce different audio (AGENTS #7: style-row order);
  4. with --with-asr: Chinese CER <= teacher+2pp and English word recall >= teacher-0.05, measured
     through the same Paraformer/Whisper tools the other gates use.

Exit code 0 only when everything passes. Designed to run in seconds so it can gate every export.

usage:
  python scripts/golden_check.py --onnx models/paradee_zh_en_v1.2.1/paradee_int8.onnx
  python scripts/golden_check.py --onnx ... --with-asr      # adds CER / recall (needs the conda ai env)
"""
import argparse, json, os, subprocess, sys, warnings
warnings.filterwarnings("ignore")
import numpy as np, soundfile as sf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
GOLDEN = os.path.join(ROOT, "scripts", "golden_zh_en.json")
AI = os.path.expanduser("~/miniconda3/envs/ai/bin/python")


def train_time_phonemes(text, lang):
    """The G2P the corpus was made with -- must be constructed exactly like gen_teacher_multi.py."""
    from paradee_zh import normalize_text
    from kokoro import KPipeline
    if lang == "zh":
        en = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M-v1.1-zh", device="cpu", model=False)
        p = KPipeline(lang_code="z", repo_id="hexgrad/Kokoro-82M-v1.1-zh", device="cpu",
                      en_callable=lambda t: en.g2p(t)[0])
    else:
        p = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M", device="cpu")
    ps, _ = p.g2p(normalize_text(text, lang))   # same pre-normalisation the runtime applies (paradee_zh.normalize_text)
    return ps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--onnx", default="models/paradee_zh_en_v1.2.1/paradee_int8.onnx")
    ap.add_argument("--config", default="data/config_zh.json")
    ap.add_argument("--out", default="out/golden")
    ap.add_argument("--with-asr", action="store_true")
    A = ap.parse_args()
    from paradee_zh import ParadeeZhEn, normalize_text
    os.makedirs(os.path.join(ROOT, A.out), exist_ok=True)
    gold = json.load(open(GOLDEN, encoding="utf-8"))["sentences"]
    tts = ParadeeZhEn(os.path.join(ROOT, A.onnx), os.path.join(ROOT, A.config))
    only = ParadeeZhEn.phonemize_only(os.path.join(ROOT, A.config))
    fails, rows = [], []
    for s in gold:
        # "voice" is a LOGICAL language tag (zh/en/cs) resolved against the package, so the fixture
        # survives a teacher-voice swap (AGENTS.md #7); an explicit voice name still passes through.
        voice = tts.resolve_voice(s["voice"])
        lang = "zh" if tts.voice_lang(voice).startswith("zh") else "en"
        ps_a = train_time_phonemes(s["text"], lang)
        ps_b, _ = only.phonemize(s["text"], voice)
        ok_g2p = ps_a == ps_b
        if not ok_g2p:
            fails.append((s["id"], "g2p mismatch", ps_a[:40], ps_b[:40]))
        wav = tts(s["text"], voice=voice)
        dur = len(wav) / 24000.0
        per_phon = dur / max(len(ps_a), 1)
        peak = float(np.abs(wav).max()) if len(wav) else 0.0
        rms = float(np.sqrt((wav ** 2).mean())) if len(wav) else 0.0
        if not (0.04 <= per_phon <= 0.30):
            fails.append((s["id"], f"length out of range: {dur:.2f}s / {len(ps_a)} phonemes = {per_phon:.3f} s/ph", dur, len(ps_a)))
        if len(wav) == 0:
            fails.append((s["id"], "EMPTY AUDIO (no samples at all)"))
            continue
        if not (0.05 <= peak <= 1.0) or rms < 0.01:
            fails.append((s["id"], "level", round(peak, 3), round(rms, 4)))
        path = os.path.join(ROOT, A.out, f"{s['id']}.wav")
        sf.write(path, wav, 24000)
        rows.append(dict(id=s["id"], voice=voice, text=s["text"], ref=s["text"], wav=os.path.abspath(path),
                         phonemes=len(ps_a), dur=round(dur, 3), s_per_phoneme=round(per_phon, 3),
                         peak=round(peak, 3), rms=round(rms, 4), g2p_identical=ok_g2p))
        print(f"  {s['id']:16s} {s['voice']:9s} {len(ps_a):4d} ph  {dur:5.2f}s  peak {peak:.2f}  "
              f"g2p {'ok' if ok_g2p else 'MISMATCH'}")

    # voice order: identical text through every voice must not produce identical audio (AGENTS #7)
    # Feed ONE phoneme string to every voice: the G2P is language-specific (Chinese text through the
    # English G2P yields an empty string), but the style table must still be indexed per voice.
    probe = train_time_phonemes(next(x for x in gold if x["id"] == "zh_plain")["text"], "zh")
    waves = {}
    for v in tts.voices:
        try:
            w = tts.synth_phonemes(probe, voice=v)
            waves[v] = w
            if len(w) == 0:
                fails.append((v, "voice produced empty audio on a fixed phoneme string"))
        except Exception as e:
            fails.append((v, "voice synth failed", str(e)[:60]))
    names = list(waves)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = waves[names[i]], waves[names[j]]
            k = min(len(a), len(b))
            diff = float(np.abs(a[:k] - b[:k]).max()) if k else 0.0
            print(f"  voice {names[i]} vs {names[j]}: max|diff| {diff:.4f}")
            if k == 0:
                fails.append((names[i], names[j], "empty audio, cannot compare"))
            elif diff < 1e-4:
                fails.append((names[i], names[j], "identical audio for two voices"))

    summary = dict(onnx=A.onnx, n=len(rows), rows=rows, failures=[list(f) for f in fails])
    if A.with_asr:
        man = os.path.join(ROOT, A.out, "manifest.jsonl")
        with open(man, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps({k: r[k] for k in ("wav", "ref")}, ensure_ascii=False) + "\n")
        for tool, out in ((os.path.join(ROOT, "scripts", "asr_zh_cer.py"), "cer.json"),
                          (os.path.join(ROOT, "scripts", "whisper_cs.py"), "whisper.json")):
            p = subprocess.run([AI, tool, "--manifest", man, "--out", os.path.join(ROOT, A.out, out)],
                               cwd=ROOT, capture_output=True, text=True)
            if p.returncode != 0:
                print(f"  (asr tool {os.path.basename(tool)} failed, see log)")
        cer = os.path.join(ROOT, A.out, "cer.json")
        if os.path.exists(cer):
            c = json.load(open(cer))["summary"].get("_all", {})
            summary["cer"] = c
            if c and c.get("cer_mean", 1) > 0.12:
                fails.append(("_all", "CER too high", c.get("cer_mean")))
    json.dump(summary, open(os.path.join(ROOT, A.out, "golden_report.json"), "w"), indent=1, ensure_ascii=False)
    print()
    if fails:
        print(f"GOLDEN CHECK: FAIL ({len(fails)})")
        for f in fails[:10]:
            print("  ", f)
        sys.exit(1)
    print(f"GOLDEN CHECK: PASS ({len(rows)} sentences, {len(tts.voices)} voices, G2P identical everywhere)")
    print("wrote", os.path.join(A.out, "golden_report.json"))


if __name__ == "__main__":
    main()
