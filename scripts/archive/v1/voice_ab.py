"""M0.6 voice A/B: synthesize a fixed 20-sentence Chinese probe set with several
Kokoro-82M-v1.1-zh voices and report objective per-voice statistics.

Decision this feeds: ROADMAP D3 (which zh voice becomes style row 1 / the corpus teacher).

Metrics per voice (all computed here, no ASR needed):
  chars_per_sec   spoken rate; the corpus gate is 3.2-6.8 (plan 8.1)
  duration        mean clip length in seconds
  peak/rms/clip   level sanity (a voice that clips is unusable)
  f0_mean/f0_std  pitch centre and spread in semitones over voiced frames
  jitter          mean |dF0|/F0 between consecutive voiced frames (tremolo proxy; lower is steadier)
  voiced_ratio    fraction of frames with detectable pitch (higher = less breathy)
  silence_ratio   fraction of frames below -45 dBFS (pauses; very high = dropped words)

CER is measured separately by scripts/asr_zh_cer.py (needs the sherpa-onnx venv), which reads
out/voice_ab/manifest.jsonl written here.

usage: voice_ab.py [--voices zf_001,zf_002,...] [--limit N] [--out out/voice_ab]
"""
import argparse, json, os, re, sys, time, warnings
warnings.filterwarnings("ignore")
import numpy as np, soundfile as sf, torch, torchaudio
import cn2an
from kokoro import KPipeline

# Fixed probe set: declarative / question / numbers / dates / code-switch / idiom / erhua /
# polyphone / emotional / literary. Kept short (<200 phonemes) so no chunking happens and all
# voices see the identical text.
SENTS = [
    "今天天气很好，我们一起去公园散步吧。",
    "这家店的牛肉面味道不错，就是有点咸。",
    "根据2024年的统计，全国共有约三千二百万人参加了这项调查。",
    "你能帮我把窗户关一下吗？外面风很大。",
    "会议定在下周三下午三点，地点是十二楼的会议室。",
    "他一边听音乐一边写作业，结果把数学题算错了两道。",
    "这个问题看起来很简单，实际上并不容易解决。",
    "小孩子特别喜欢 Colourful 的气球。",
    "请大家把手机调成静音，谢谢配合。",
    "我姐姐在北京大学读研究生，专业是计算机科学。",
    "一年之计在于春，一日之计在于晨。",
    "花儿开得正好，一点儿也不怕冷。",
    "银行的行长说，重要的事情要重新考虑。",
    "这只小猫的毛色是灰白相间的。",
    "请问最近的地铁站怎么走？我有点着急。",
    "他每天早上六点半起床，然后跑步半小时。",
    "这部电影的结局让很多观众都哭了。",
    "我们需要在三天内完成这份报告的修改。",
    "秋天到了，树叶慢慢变黄，风吹过来凉凉的。",
    "孩子们的笑声在校园里回荡，听着让人心情很好。",
]

def zh_chars(s):
    return len([c for c in s if '\u4e00' <= c <= '\u9fff'])

def f0_stats(wav, sr=24000, fmin=60.0, fmax=500.0, hop=240, win=720, thresh=0.30):
    """Autocorrelation pitch track -> semitone-domain stability stats.

    torchaudio.functional.detect_pitch_frequency is broken in torchaudio 2.11 (its internal
    win_length unfold fails for any clip length), so this is a small numpy tracker: 30 ms window
    (720 samples), 10 ms hop, normalised autocorrelation peak in [fmin, fmax] with parabolic
    interpolation. It only needs to rank voices against each other, not be a lab-grade tracker.
    """
    x = np.asarray(wav, dtype=np.float64).flatten()
    if len(x) < win:
        return dict(f0_mean=0.0, f0_std=0.0, jitter=0.0, voiced_ratio=0.0, n_frames=0)
    lo, hi = int(sr / fmax), int(sr / fmin)
    n = 1 + (len(x) - win) // hop
    idx = np.arange(n)[:, None] * hop + np.arange(win)[None, :]
    fr = x[idx]
    fr = fr - fr.mean(1, keepdims=True)
    fr = fr * np.hanning(win)[None, :]
    # autocorrelation via rFFT, zero-padded so every lag up to hi has a full overlap
    nfft = 1 << int(np.ceil(np.log2(2 * win)))
    spec = np.fft.rfft(fr, nfft, axis=1)
    ac = np.fft.irfft(spec * np.conj(spec), nfft, axis=1)[:, :hi + 2]
    ac = ac / np.maximum(ac[:, :1], 1e-12)
    seg = ac[:, lo:hi + 1]
    lag = seg.argmax(1) + lo
    peak = seg.max(1)
    # parabolic refinement around the integer lag
    a = np.clip(lag - 1, lo, hi); b = np.clip(lag, lo, hi); c = np.clip(lag + 1, lo, hi)
    denom = (ac[np.arange(n), a] - 2 * ac[np.arange(n), b] + ac[np.arange(n), c])
    off = np.where(np.abs(denom) > 1e-12, 0.5 * (ac[np.arange(n), a] - ac[np.arange(n), c]) / denom, 0.0)
    f0 = sr / np.clip(lag + np.clip(off, -1, 1), 1, None)
    ok = (peak > thresh) & (f0 >= fmin) & (f0 <= fmax)
    # octave-error rejection: autocorrelation happily locks onto 2*f0 on low male voices, which
    # would show up as fake 12-semitone jitter. Roll a 5-frame median over log2(f0) and drop frames
    # further than 6 semitones from it.
    lg = np.where(ok, np.log2(np.maximum(f0, 1e-6)), np.nan)
    med = np.copy(lg)
    for k in range(1, 3):
        med = np.fmax(med, np.roll(lg, k)); med = np.fmax(med, np.roll(lg, -k))
    # med above is a crude max-of-neighbourhood; use a true median instead
    padded = np.pad(lg, (2, 2), constant_values=np.nan)
    win = np.stack([padded[2 - k: 2 - k + len(f0)] for k in range(-2, 3)], 1)
    med = np.nanmedian(win, 1)
    ok = ok & ~np.isnan(med) & (np.abs(lg - med) < 0.5)
    v = f0[ok & ~np.isnan(f0)]
    if len(v) < 8:
        return dict(f0_mean=0.0, f0_std=0.0, jitter=0.0,
                    voiced_ratio=float(len(v) / max(n, 1)), n_frames=int(n))
    st = 12 * np.log2(v / 100.0)
    jit = float(np.mean(np.abs(np.diff(v)) / v[:-1])) if len(v) > 1 else 0.0
    return dict(f0_mean=float(np.mean(v)), f0_std=float(np.std(st)),
                jitter=jit, voiced_ratio=float(len(v) / max(n, 1)), n_frames=int(n))

def body_trim(wav, sr=24000, hop=240, rel_db=-35.0):
    """Energy-based speech body: returns (leading_s, trailing_s, body_dur_s).

    Kokoro always emits ~0.29 s of leading and ~0.77 s of trailing near-silence (the duration model
    gives the '.' and EOS tokens real frames -- audio length is exactly 600*F, so it is acoustic, not
    an iSTFT artefact). The corpus rate gate must therefore be measured on the body, not the file.
    """
    n = len(wav) // hop
    if n == 0:
        return 0.0, 0.0, len(wav) / sr
    e = np.asarray(wav[:n * hop], dtype=np.float64).reshape(n, hop)
    db = 20 * np.log10(np.sqrt((e ** 2).mean(1) + 1e-12) + 1e-12)
    nz = np.where(db > db.max() + rel_db)[0]
    if len(nz) == 0:
        return 0.0, 0.0, len(wav) / sr
    lead, trail = nz[0] * hop / sr, (n - nz[-1] - 1) * hop / sr
    return float(lead), float(trail), float(len(wav) / sr - lead - trail)


def silence_ratio(wav, sr=24000, hop=480, thr_db=-45.0):
    n = len(wav) // hop
    if n == 0:
        return 0.0
    e = wav[:n * hop].reshape(n, hop).astype(np.float64)
    rms = np.sqrt((e ** 2).mean(1) + 1e-12)
    db = 20 * np.log10(rms + 1e-12)
    return float((db < thr_db).astype(np.float64).mean())

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voices", default="zf_001,zf_002,zf_003,zf_017,zf_021,zm_010")
    ap.add_argument("--limit", type=int, default=0, help="only first N sentences")
    ap.add_argument("--out", default="out/voice_ab")
    ap.add_argument("--repo", default="hexgrad/Kokoro-82M-v1.1-zh")
    ap.add_argument("--sents-file", default="", help="JSON [{'text'}] to probe with instead of the built-in 20")
    ap.add_argument("--hard", action="store_true",
                    help="with --sents-file: keep the hardest sentences first (digits, long, mixed) instead of "
                         "the file order -- naturalness problems show up on hard material, not on smooth prose")
    ap.add_argument("--n-sents", type=int, default=0)
    ap.add_argument("--skip-audio-exists", action="store_true")
    A = ap.parse_args()
    if A.sents_file:
        raw = json.load(open(A.sents_file, encoding="utf-8"))
        pool = [r["text"] if isinstance(r, dict) else r for r in raw]
        if A.hard:
            def hardness(t):
                d = sum(c.isdigit() for c in t)
                h = sum(1 for c in t if "\u4e00" <= c <= "\u9fff")
                la = sum(c.isascii() and c.isalpha() for c in t)
                return d * 3 + h * 0.2 + la * 1.5
            pool = sorted(pool, key=hardness, reverse=True)
        k = A.n_sents or (A.limit if A.limit else 20)
        sents = pool[:k]
    else:
        sents = SENTS[:A.limit] if A.limit else SENTS
    os.makedirs(A.out, exist_ok=True)

    # English G2P for the in-sentence English word (AGENTS #4: zh path must pass en_callable)
    en = KPipeline(lang_code="a", repo_id=A.repo, device="cpu", model=False)
    pipe = KPipeline(lang_code="z", repo_id=A.repo, device="cpu",
                     en_callable=lambda t: en.g2p(t)[0])
    m = pipe.model.eval()

    manifest, report = [], {}
    for voice in A.voices.split(","):
        pack = pipe.load_voice(voice)
        rows, t0, secs = [], time.time(), 0.0
        for i, text in enumerate(sents):
            path = f"{A.out}/{voice}/{i:02d}.wav"
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if A.skip_audio_exists and os.path.exists(path):
                wav, sr = sf.read(path, dtype="float32")
            else:
                audio = []
                ps_all = ""
                for gs, ps, audio_chunk in pipe(text, voice=voice, speed=1.0):
                    audio.append(audio_chunk)
                    ps_all += ps
                wav = torch.cat([torch.as_tensor(a).float().flatten() for a in audio]).numpy()
                sr = 24000
                sf.write(path, wav, sr)
            # OOV invariant (AGENTS #2): assert the teacher vocabulary covers every phoneme
            ps, _ = pipe.g2p(text)
            bad = [c for c in ps if c not in m.vocab]
            assert not bad, f"OOV symbols {bad!r} in {text!r}"
            # CER reference must be the text the G2P actually spoke: ZHG2P runs cn2an an2cn first,
            # so "2024" is spoken as 二零二四. Comparing against raw digits gives a fake 14% CER.
            ref_norm = cn2an.transform(text, "an2cn")
            nc = max(zh_chars(text), 1)
            dur = len(wav) / sr
            lead, trail, body = body_trim(wav, sr)
            rows.append(dict(text=text, chars=nc, phonemes=len(ps), samples=len(wav),
                             dur=dur, chars_per_sec=nc / max(dur, 1e-6),
                             lead_s=lead, trail_s=trail, body_dur=body,
                             chars_per_sec_body=nc / max(body, 1e-6),
                             peak=float(np.abs(wav).max()), rms=float(np.sqrt((wav ** 2).mean())),
                             clip=float((np.abs(wav) > 0.999).astype(np.float64).mean()),
                             silence_ratio=silence_ratio(wav), **f0_stats(wav, sr)))
            secs += dur
            manifest.append(dict(voice=voice, idx=i, wav=os.path.abspath(path), ref=text, ref_norm=ref_norm))
        agg = {k: float(np.mean([r[k] for r in rows])) for k in
               ("chars_per_sec", "chars_per_sec_body", "lead_s", "trail_s", "dur",
                "peak", "rms", "clip", "silence_ratio",
                "f0_mean", "f0_std", "jitter", "voiced_ratio")}
        agg["wall_s"] = round(time.time() - t0, 1)
        agg["rt_factor"] = round(secs / max(time.time() - t0, 1e-6), 2)
        report[voice] = agg
        print(f"{voice}: {agg['chars_per_sec']:.2f} 字/秒 (正文 {agg['chars_per_sec_body']:.2f})  "
              f"pad {agg['lead_s']:.2f}+{agg['trail_s']:.2f}s  f0 {agg['f0_mean']:.0f}Hz "
              f"std {agg['f0_std']:.2f}st jitter {agg['jitter']:.3f} "
              f"voiced {agg['voiced_ratio']:.2f} silence {agg['silence_ratio']:.2f} "
              f"peak {agg['peak']:.2f} clip {agg['clip']:.4f}  "
              f"[{agg['wall_s']}s wall, {agg['rt_factor']}x RT]", flush=True)

    with open(f"{A.out}/report.json", "w") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    with open(f"{A.out}/manifest.jsonl", "w") as f:
        for r in manifest:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("wrote", f"{A.out}/report.json", f"{A.out}/manifest.jsonl", flush=True)

if __name__ == "__main__":
    main()
