"""M5 gate: does enabling Mandarin segment merging at inference improve prosody without hurting
intelligibility? One unattended run, one self-contained verdict.

WHY this harness exists
-----------------------
`zh_seg.merge_single_syllable_runs()` deletes some of the '/' word separators that misaki's zh G2P
inserts, without touching a single phoneme symbol. data-eval.md G.1b already measured it once on the
TEACHER: separators -27%, energy dips/s -6.8%, duration +0.5%, UTMOS +0.016 (noise). The judgement
there was explicit -- "指标不足以定论", the final call must come from ears -- and the decision was
deferred to M5, when a student exists. This is that A/B: two arms differing in exactly one thing,

    A = tts.phonemize(text, voice)          # jieba's word boundaries (current behaviour)
    B = merge_single_syllable_runs(ps_a)    # same symbols, some '/' deleted

with the decision rule written down BEFORE the numbers arrive (a threshold chosen after seeing the
result is how a gate becomes decoration). Arm B is only legitimate if it is arm A with separators
removed; `assert_merge_only_removed_separators()` fails the run loudly when anything else changed, since
a merge that rewrites a symbol is not a prosody experiment but a mispronunciation that would pass every
objective metric except CER.

UTMOS is deliberately not measured: G.1b found it blind to this layer (+0.016) and the UTMOS22 graph is
411 MB on a machine that is currently swapping. A prosody question needs prosody metrics, so this
measures the two things a '/'-boundary costs -- a short energy dip, and a pitch break.

METRIC DEFINITIONS (exact, because "energy dip" is not a standard name)
-----------------------------------------------------------------------
analysis grid: 10 ms non-overlapping blocks (240 samples @24 kHz) for RMS; 30 ms window / 10 ms hop
normalised autocorrelation for F0. The graph's own frame is 600 samples = 25 ms and it asserts
len(wave) == 600 * sum(durations), so every '/' owns an exact sample span.

* `dip_frac` -- headline statistic: over the sentence BODY, the fraction of 10 ms blocks whose RMS is
  below `median(body RMS) * 10**(-DIP_REL_DB/20)`. DIP_REL_DB = 10 dB, i.e. a dip is a block quieter
  than 31.6% of the sentence median -- not a guess: G.1b measured separator frames at a median of 29.5%
  of a speech frame (-36 vs -25.4 dBFS = -10.6 dB), so 10 dB is where "separator boundary" is what is
  being counted. The body is trimmed at -35 dB from the loudest block (the energy trim voice_ab.py uses
  for AGENTS #13), so Kokoro's fixed 0.29 s head / 0.77 s tail near-silence cannot inflate the number.
* `dips_per_s` -- the G.1b-faithful companion: maximal contiguous runs of below-threshold blocks per
  second of body. G.1b reported "能量凹陷数/秒 1.58 -> 1.47 (-6.8%)" but the one-off script behind it
  (.tmp/bench/diag_slash.py) never fixed a definition, so it is pinned down here as "count of dip
  episodes / body seconds". Use it to compare against that table; use `dip_frac` for the gate, because a
  fraction of frames cannot be gamed by how long each dip is.
* `f0_jump_sep_st` -- F0 continuity ACROSS a boundary: for each separator, the |pitch step| in SEMITONES
  from the last voiced analysis frame at/before the separator span to the first voiced one at/after it
  (each searched inside +/-30 ms); the sentence value is the mean over its separators. Semitones, not Hz,
  because a 20 Hz wobble at 100 Hz is a disaster and at 300 Hz is nothing. This is a bridge, not an
  average of all in-window frame pairs: averaging dilutes the one pair carrying the information (a
  synthetic 4.98 st step scored 0.69 st that way). A separator with no voiced frame on one side
  contributes nothing and is counted in `f0_sep_pairs`, so an arm cannot look smooth merely by turning
  every boundary into an unvoiced hole -- that shows up in `dip_frac` instead.
* `f0_jump_ctrl_st` -- the same bridge over ordinary (non-separator) phoneme boundaries, each given the
  median separator width so both span the same time. It is the scale: when the separator jump falls to
  the control level, the pitch contour no longer restarts at word boundaries.
* `smoothness` -- one scalar on a roughness index: R = dip_frac + 0.5*(f0_jump_sep_st/12), S = 1/(R+0.05),
  higher is smoother. `dip_frac` is already a fraction of the sentence and the pitch term is divided by
  12 (semitones -> octaves), so both terms are dimensionless "fraction of full scale" quantities that
  may be added; the 0.5 weight means a full octave of pitch break at every boundary costs half as much
  as dipping half the sentence, deliberately favouring the energy term because the dip is the cue the
  user described ("会议 | 定在下 | ..." reads as weak breaks, not as a melody problem). The 0.05 floor is
  the roughness of speech that is already smooth (5% dipped frames, no pitch break): it only keeps S
  finite for perfect input, and above R ~ 0.1 a relative change in S is within ~20% of that in R. This is
  the JOINT criterion -- an arm that buys dip reduction with a pitch reset gets no credit -- and the gate
  is always on its RELATIVE change. (A first draft with S = 1/(1+R) was wrong: the +1 dilation made even
  a 15% dip win move S by 3.5%, i.e. the 5% gate could never fire.)

DECISION RULE (same text in report.md; pre-registered)
-----------------------------------------------------
DISABLE if ANY gate fails; INCONCLUSIVE if none fails but a gate could not be measured (CER unavailable,
or the sample itself cannot answer the question); ENABLE otherwise.

  gate                    fails when                                  threshold
  merge_integrity         B is not A minus some '/'                  exact string comparison
  sample_has_separators   arm A has no separators (merge is a no-op)  > 0, else INVALID
  energy_dip              dip_frac falls by less than 10% relative    DIP_MIN_GAIN
  prosody_smoothness      smoothness rises by less than 5% relative    SMOOTH_MIN_GAIN
  f0_continuity           f0_jump_sep worsens by more than 5%         F0_MAX_REGRESS
  duration                total audio grows by more than 3%           DUR_MAX_GROWTH
  direction_consistency   under 60% of pairs improve dip_frac          CONSISTENCY_MIN
  intelligibility_cer     CER_B - CER_A > +0.50 percentage points      CER_SLACK

Why these numbers:
  * 0.50 pp CER: on identical audio, Paraformer-zh CER across 16 Mandarin voices spans 2.26-2.68%
    (AGENTS.md §8.2), so ~0.4 pp is this tool's noise floor, and the teacher's own wiki-sentence CER is
    6.33% (data-eval G.2). 0.5 pp is therefore "inside the noise" while leaving G3's 2 pp student-teacher
    slack intact. CER is the only metric here that can see a dropped or garbled syllable, so it is the one
    gate allowed to veto a prosody win.
  * 10% dip / 5% smoothness: G.1b's -6.8% did NOT move UTMOS and was not audible, so the bar must sit
    above the effect already measured and judged insufficient; a gate below the known noise would
    "enable" on nothing. On the composite, 5% is the same order as its inputs' 7%-scale effects.
  * 5% F0 / 3% duration are guard rails, not goals: G.1b measured duration +0.5% on the teacher, so 3%
    allows 6x that while catching the real failure mode -- the model spending the freed time on genuine
    pauses (which would raise length and dip_frac together).
  * 60% of pairs: a mean carried by fewer than 60% of the pairs is outlier-driven; matches this repo's
    habit of printing p90 and the worst three (asr_zh_cer.py) instead of trusting a mean.

The verdict is capped at INCONCLUSIVE without CER; that is why --skip-asr exists only as a quick look.
`--self-test` proves the string/numpy parts without loading any model (and exits before the graph).

OUTPUTS under --out (default out/seg_ab/): A/ and B/ wavs, montage_A.wav + montage_B.wav (one per arm,
sentence order, 0.35 s gaps) and montage_pairs.wav (A then B per sentence, the format in which a
boundary difference is reliably audible), metrics.json (per-sentence rows + per-arm summary + gates),
report.md (rule, verdict table, DECISION line), and manifest_A/B.jsonl + cer_A/B.json + logs/ for ASR.

EXIT CODES: 0 decision reached (ENABLE or DISABLE); 1 INCONCLUSIVE; 2 harness error (corrupt merge, no
synthesizable sentence, ASR requested but unusable).

usage (from the repo root):
  python scripts/seg_ab.py --self-test
  python scripts/seg_ab.py --onnx models/paradee_zh_en/paradee_int8.onnx
  python scripts/seg_ab.py --onnx ... --n 20 --skip-asr --out out/seg_ab_quick
"""
import argparse, json, math, os, shutil, subprocess, sys, tempfile
import numpy as np, soundfile as sf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import voices as voicecfg                       # the only source of voice names/rows (AGENTS.md #7)
from zh_seg import merge_single_syllable_runs

SR = 24000
HOP = 240            # 10 ms RMS block / F0 hop
WIN = 720            # 30 ms F0 window
FRAME = 600          # the graph's frame: len(wave) == 600 * sum(durations)
SEP = "/"
PUNCT = set(",.?!;:—…。，！？；：")     # prosodic punctuation in the phoneme string (G.1b's set)
DIP_REL_DB = 10.0    # dip = block below median(body RMS) * 10**(-10/20); see docstring
MONTAGE_GAP = 0.35   # seconds of silence between montage items (G.1b used 0.35)

# pre-registered thresholds -- justification per number in the module docstring
CER_SLACK = 0.005          # +0.50 pp CER allowed on arm B
DIP_MIN_GAIN = 0.10        # dip_frac must fall by >= 10% relative
MERGE_MIN_REMOVED = 0.10   # <10% of '/' removed => the two arms are effectively the same audio
SMOOTH_MIN_GAIN = 0.05     # smoothness must rise by >= 5% relative
F0_MAX_REGRESS = 0.05      # f0_jump_sep may not worsen by > 5% relative
DUR_MAX_GROWTH = 0.03      # total audio may not grow by > 3%
CONSISTENCY_MIN = 0.60     # >= 60% of (sentence, voice) pairs must improve dip_frac

ASR_TOOL = os.path.join(ROOT, "scripts", "asr_zh_cer.py")


class MergeCorruption(AssertionError):
    """Arm B changed a phoneme, not just a separator. Disqualifying, never averaged over."""


# --------------------------------------------------------------------------- merge integrity
def assert_merge_only_removed_separators(ps_a, ps_b, sep=SEP, ctx=""):
    """Assert arm B is arm A with some 'sep' deleted -- nothing added, removed, reordered or edited.

    Comparing the two strings with all separators stripped is exact and order-sensitive: catches a
    rewritten symbol, a dropped symbol, a duplicated syllable and a swap, while allowing any number of
    separators to disappear. Returns (n_sep_a, n_sep_b).
    """
    where = f" [{ctx}]" if ctx else ""
    if len(ps_b) > len(ps_a):
        raise MergeCorruption(f"arm B is longer than arm A{where}: {len(ps_b)} > {len(ps_a)} symbols")
    flat_a, flat_b = ps_a.replace(sep, ""), ps_b.replace(sep, "")
    if flat_a != flat_b:
        k = next((i for i, (x, y) in enumerate(zip(flat_a, flat_b)) if x != y),
                 min(len(flat_a), len(flat_b)))
        lo = max(0, k - 12)
        raise MergeCorruption(
            f"merge changed something other than separators{where}: first difference at symbol {k}\n"
            f"    A: ...{flat_a[lo:k + 12]!r}\n    B: ...{flat_b[lo:k + 12]!r}\n"
            f"    (A: {ps_a!r}\n     B: {ps_b!r})")
    n_a, n_b = ps_a.count(sep), ps_b.count(sep)
    if n_b > n_a:
        raise MergeCorruption(f"merge ADDED separators{where}: {n_a} -> {n_b}")
    return n_a, n_b


# --------------------------------------------------------------------------- synthesis + timing
def synth_chunks(tts, ps, voice, speed=1.0):
    """Synthesize phonemes and keep the graph's `durations` output.

    `ParadeeZhEn.synth_phonemes()` is literally `for chunk in _split(ps): _run(chunk)` and throws the
    durations away; the sample span of every '/' is only recoverable from those durations (that is how
    the separator positions are exact rather than guessed), so this mirrors that loop through the same
    two helpers. The duration/audio invariant is the one _run asserts itself.
    """
    chunks, waves, base = [], [], 0
    for chunk_ps in tts._split(ps):
        wave, durs, _ = tts._run(chunk_ps, speed, voice)
        assert durs is not None, ("the exported graph must expose `durations` as a second output "
                                  "(scripts/export_paradee_zh_en.py); without it separator timing is unknown")
        assert len(durs) == len(chunk_ps) + 2, \
            f"duration/output length mismatch: {len(durs)} vs {len(chunk_ps) + 2}"
        assert int(durs.sum()) * FRAME == len(wave), \
            f"duration/audio mismatch: {int(durs.sum())} frames vs {len(wave)} samples"
        chunks.append(dict(ps=chunk_ps, frames=durs, base=base))
        waves.append(wave)
        base += len(wave)
    wave = np.concatenate(waves) if waves else np.zeros(0, np.float32)
    return wave, chunks


def chunk_tokens(chunks):
    """[(symbol, sample_start, sample_end, frames)] in synthesis order, pad tokens excluded.

    The graph sees `[0] + phonemes + [0]`, one id per CHARACTER, so the first phoneme starts after the
    leading pad token's frames; getting this wrong would shift every separator by a quarter second.
    """
    out = []
    for ch in chunks:
        durs = ch["frames"]
        pos = ch["base"] + int(durs[0]) * FRAME
        for c, f in zip(ch["ps"], durs[1:-1]):
            s1 = pos + int(f) * FRAME
            out.append((c, pos, s1, int(f)))
            pos = s1
    return out


# --------------------------------------------------------------------------- objective metrics
def rms_frames(wav, hop=HOP):
    """Per-10 ms block RMS on a non-overlapping grid (float64 keeps the dB conversions sane)."""
    n = len(wav) // hop
    if n == 0:
        return np.zeros(0), 0
    e = np.asarray(wav[:n * hop], dtype=np.float64).reshape(n, hop)
    return np.sqrt((e ** 2).mean(1) + 1e-12), n


def body_span(rms, rel_db=-35.0):
    """(first, last) block index of the speech body: -35 dB from the loudest block (voice_ab.body_trim).

    AGENTS #13: Kokoro always emits ~0.29 s of leading and ~0.77 s of trailing near-silence because the
    duration model gives the '.' and EOS tokens real frames. Counting those as dips would swamp the
    statistic and, worse, would do it equally in both arms and hide the effect.
    """
    if len(rms) == 0:
        return 0, -1
    nz = np.where(rms > rms.max() * 10 ** (rel_db / 20.0))[0]
    if len(nz) == 0:
        return 0, len(rms) - 1
    return int(nz[0]), int(nz[-1])


def dip_stats(rms, lo, hi, sr=SR, hop=HOP, rel_db=DIP_REL_DB):
    """dip_frac / dips_per_s on blocks [lo, hi] (definitions in the module docstring)."""
    body = rms[lo:hi + 1] if hi >= lo else rms[:0]
    body_s = len(body) * hop / sr
    if len(body) < 3 or float(np.median(body)) <= 0:
        return dict(dip_frac=None, dips_per_s=None)
    below = body < float(np.median(body)) * 10 ** (-rel_db / 20.0)
    edges = np.diff(np.concatenate(([0], below.astype(np.int8), [0])))
    runs = int((edges == 1).sum())
    return dict(dip_frac=float(below.mean()), dips_per_s=runs / max(body_s, 1e-9))


def f0_track(wav, sr=SR, hop=HOP, win=WIN, fmin=60.0, fmax=500.0, thresh=0.30):
    """numpy autocorrelation F0 track -> (f0_hz, voiced_mask), one value per hop.

    Copied from voice_ab.f0_stats rather than imported: voice_ab imports torch/torchaudio/kokoro at
    module level and this harness must run with numpy + soundfile only. torchaudio's
    detect_pitch_frequency is broken in 2.11 (AGENTS.md pitfalls), so this is the house tracker: 30 ms
    normalised-autocorrelation peak in [fmin, fmax], parabolic lag refinement, then a 5-frame median over
    log2(f0) with frames >6 semitones from it dropped -- without that, locking onto 2*f0 doubles every
    jump statistic.
    """
    x = np.asarray(wav, dtype=np.float64).flatten()
    if len(x) < win:
        return np.zeros(0), np.zeros(0, dtype=bool)
    lo, hi = int(sr / fmax), int(sr / fmin)
    n = 1 + (len(x) - win) // hop
    idx = np.arange(n)[:, None] * hop + np.arange(win)[None, :]
    fr = x[idx]
    fr = fr - fr.mean(1, keepdims=True)
    fr = fr * np.hanning(win)[None, :]
    nfft = 1 << int(np.ceil(np.log2(2 * win)))
    spec = np.fft.rfft(fr, nfft, axis=1)
    ac = np.fft.irfft(spec * np.conj(spec), nfft, axis=1)[:, :hi + 2]
    ac = ac / np.maximum(ac[:, :1], 1e-12)
    seg = ac[:, lo:hi + 1]
    lag = seg.argmax(1) + lo
    peak = seg.max(1)
    a, b, c = np.clip(lag - 1, lo, hi), np.clip(lag, lo, hi), np.clip(lag + 1, lo, hi)
    rows = np.arange(n)
    denom = ac[rows, a] - 2 * ac[rows, b] + ac[rows, c]
    flat = np.abs(denom) <= 1e-12
    off = 0.5 * (ac[rows, a] - ac[rows, c]) / np.where(flat, 1.0, denom)
    off[flat] = 0.0
    f0 = sr / np.clip(lag + np.clip(off, -1, 1), 1, None)
    voiced = (peak > thresh) & (f0 >= fmin) & (f0 <= fmax)
    lg = np.where(voiced, np.log2(np.maximum(f0, 1e-6)), np.nan)
    padded = np.pad(lg, (2, 2), constant_values=np.nan)
    meds = np.nanmedian(np.stack([padded[2 - k: 2 - k + len(f0)] for k in range(-2, 3)], 1), 1)
    voiced = voiced & ~np.isnan(meds) & (np.abs(lg - meds) < 0.5)
    return f0, voiced


def f0_jump_across(f0, voiced, spans, sr=SR, hop=HOP, win=WIN, pad_ms=30.0):
    """Pitch break ACROSS each span: |semitones| from the last voiced frame at/before the span start to
    the first voiced frame at/after the span end, each searched within +/-pad_ms.

    Returns (mean_or_None, n_pairs). A span with no voiced frame on one side is skipped and counted, not
    scored as zero.
    """
    if len(f0) == 0 or not spans:
        return None, 0
    centers = np.arange(len(f0)) * hop + win // 2
    pad = int(round(pad_ms * sr / 1000.0))
    vals = []
    for s0, s1 in spans:
        pre = np.where(voiced & (centers <= s0) & (centers >= s0 - pad))[0]
        post = np.where(voiced & (centers >= s1) & (centers <= s1 + pad))[0]
        if len(pre) == 0 or len(post) == 0:
            continue
        i, j = int(pre[-1]), int(post[0])
        if j <= i or f0[i] <= 0 or f0[j] <= 0:
            continue
        vals.append(abs(12.0 * math.log2(f0[j] / f0[i])))
    return (float(np.mean(vals)) if vals else None), len(vals)


def prosody_smoothness(dip_frac, f0_jump_st):
    """S = 1 / (R + 0.05) with R = dip_frac + 0.5*(f0_jump_st/12); higher is smoother (see docstring).

    None when either input is missing, so an item with no usable measurement is excluded from the mean
    instead of being scored as perfect.
    """
    if dip_frac is None or f0_jump_st is None or not np.isfinite(f0_jump_st):
        return None
    roughness = float(dip_frac) + 0.5 * float(f0_jump_st) / 12.0
    return 1.0 / (max(roughness, 0.0) + 0.05)


def item_metrics(ps, wave, chunks):
    """All per-item numbers for one arm of one (sentence, voice) pair."""
    toks = chunk_tokens(chunks)
    sep_toks = [t for t in toks if t[0] == SEP]
    speech_toks = [t for t in toks if t[0] != SEP and t[0] not in PUNCT]
    rms, _ = rms_frames(wave)
    lo, hi = body_span(rms)
    dip = dip_stats(rms, lo, hi)
    f0, voiced = f0_track(wave)
    jump, n_pairs = f0_jump_across(f0, voiced, [(t[1], t[2]) for t in sep_toks])
    # control: the same bridge over ordinary phoneme boundaries, each as wide as the median separator,
    # so both statistics span the same amount of time (a wider span sees more contour movement).
    width = int(np.median([t[2] - t[1] for t in sep_toks])) if sep_toks else 2 * FRAME
    ctrl, _ = f0_jump_across(f0, voiced, [(t[1], t[1] + width) for t in speech_toks])
    dur_s = len(wave) / SR
    smooth = prosody_smoothness(dip["dip_frac"], jump)
    return dict(idx=None, voice=None, arm=None, text=None, wav=None,
                phonemes=len(ps), separators=len(sep_toks),
                audio_s=round(dur_s, 4),
                ms_per_phoneme=round(1000.0 * dur_s / max(len(ps), 1), 3),
                dip_frac=None if dip["dip_frac"] is None else round(dip["dip_frac"], 4),
                dips_per_s=None if dip["dips_per_s"] is None else round(dip["dips_per_s"], 3),
                f0_jump_sep_st=None if jump is None else round(jump, 3), f0_sep_pairs=n_pairs,
                f0_jump_ctrl_st=None if ctrl is None else round(ctrl, 3),
                smoothness=None if smooth is None else round(smooth, 5))


# --------------------------------------------------------------------------- aggregation + decision
SUM_KEYS = ("phonemes", "separators", "audio_s", "ms_per_phoneme", "dip_frac", "dips_per_s",
            "f0_jump_sep_st", "f0_jump_ctrl_st", "smoothness")


def summarize(rows):
    """Per-arm means over items that produced a value (a None never becomes a 0)."""
    out = {"n": len(rows), "audio_total_s": round(sum(r["audio_s"] for r in rows), 2),
           "separators_total": int(sum(r["separators"] for r in rows))}
    for k in SUM_KEYS:
        vals = [r[k] for r in rows if r.get(k) is not None and np.isfinite(r[k])]
        out[k] = round(float(np.mean(vals)), 4) if vals else None
        out[k + "_n"] = len(vals)
    return out


def rel(a, b):
    """Relative change a -> b, or None when undefined."""
    if a is None or b is None or a == 0:
        return None
    return (b - a) / abs(a)


def build_gates(sa, sb, rows_a, rows_b, merge_errors, asr):
    """The pre-registered gate table. status is PASS / FAIL / UNKNOWN / INVALID.

    UNKNOWN = could not be measured; INVALID = the sample cannot answer the question at all. Both cap the
    verdict at INCONCLUSIVE but stay distinct, so the report says which one it was: a gate that measured
    nothing must never look like a gate that passed (see the silent-pass audit in AGENTS.md §8.6).
    """
    g = {}
    g["merge_integrity"] = dict(status="PASS" if not merge_errors else "FAIL", a=None, b=None, delta=None,
                                rule="arm B == arm A with only '/' removed",
                                note="" if not merge_errors else merge_errors[0])
    n_sep_a = sa["separators"] or 0
    empty = n_sep_a <= 0
    g["sample_has_separators"] = dict(
        status="INVALID" if empty else "PASS", a=n_sep_a, b=sb["separators"], delta=None,
        rule="arm A separators > 0 (otherwise the merge is a no-op and the A/B measures nothing)",
        note="no '/' separators in the sample: the merge is a no-op, so nothing was measured" if empty else "")
    n_sep_b = sb["separators"] or 0
    removed = rel(n_sep_a, n_sep_b)
    weak = (not empty) and (removed is None or -removed < MERGE_MIN_REMOVED)
    g["merge_has_effect"] = dict(
        status="INVALID" if weak else "PASS", a=n_sep_a, b=n_sep_b, delta=removed,
        rule=f"the merge must remove >= {MERGE_MIN_REMOVED:.0%} of '/' separators",
        note=(f"the merge removed only {-removed:.1%} of separators on this sample, so arm A and arm B are "
              f"nearly the same audio and no arm-B gate can be read as a pass or a fail"
              if weak else ""))
    nothing = "sample has no separators, so this is not measurable"

    d = rel(sa["dip_frac"], sb["dip_frac"])
    g["energy_dip"] = dict(status="UNKNOWN" if d is None else ("PASS" if d <= -DIP_MIN_GAIN else "FAIL"),
                           a=sa["dip_frac"], b=sb["dip_frac"], delta=d,
                           rule=f"dip_frac falls by >= {DIP_MIN_GAIN:.0%} relative",
                           note=nothing if empty else ("" if d is not None else "dip_frac not measurable"))
    d = rel(sa["smoothness"], sb["smoothness"])
    g["prosody_smoothness"] = dict(
        status="UNKNOWN" if d is None else ("PASS" if d >= SMOOTH_MIN_GAIN else "FAIL"),
        a=sa["smoothness"], b=sb["smoothness"], delta=d,
        rule=f"smoothness rises by >= {SMOOTH_MIN_GAIN:.0%} relative",
        note=nothing if empty else ("" if d is not None else "smoothness not measurable"))
    d = rel(sa["f0_jump_sep_st"], sb["f0_jump_sep_st"])
    g["f0_continuity"] = dict(status="UNKNOWN" if d is None else ("PASS" if d <= F0_MAX_REGRESS else "FAIL"),
                              a=sa["f0_jump_sep_st"], b=sb["f0_jump_sep_st"], delta=d,
                              rule=f"f0_jump_sep may not worsen by > {F0_MAX_REGRESS:.0%}",
                              note=nothing if empty else
                                   ("" if d is not None else "no voiced pair across any separator"))
    d = rel(sa["audio_total_s"], sb["audio_total_s"])
    g["duration"] = dict(status="UNKNOWN" if d is None else ("PASS" if d <= DUR_MAX_GROWTH else "FAIL"),
                         a=sa["audio_total_s"], b=sb["audio_total_s"], delta=d,
                         rule=f"total audio may not grow by > {DUR_MAX_GROWTH:.0%}", note="")
    # direction consistency: a mean dragged up by a few outliers is not a reproducible effect
    keyed = {(r["idx"], r["voice"]): r for r in rows_a}
    pairs = [(keyed[(r["idx"], r["voice"])]["dip_frac"], r["dip_frac"]) for r in rows_b
             if (r["idx"], r["voice"]) in keyed
             and keyed[(r["idx"], r["voice"])]["dip_frac"] is not None and r["dip_frac"] is not None]
    frac = (sum(1 for a, b in pairs if b < a) / len(pairs)) if pairs else None
    g["direction_consistency"] = dict(
        status="UNKNOWN" if frac is None else ("PASS" if frac >= CONSISTENCY_MIN else "FAIL"),
        a=None, b=None, delta=frac, rule=f">= {CONSISTENCY_MIN:.0%} of pairs improve dip_frac",
        note=nothing if empty else f"{sum(1 for a, b in pairs if b < a)}/{len(pairs)} pairs improved")

    # a no-op sample measures nothing: no gate may claim PASS or FAIL off it (B == A there, so every
    # delta is exactly 0 and a naive comparison would report a confident DISABLE for an untested arm)
    if empty:
        for k in ("energy_dip", "prosody_smoothness", "f0_continuity", "direction_consistency"):
            g[k]["status"] = "UNKNOWN"

    intel = asr.get("intel") or {}
    dpp = intel.get("delta_pp")
    g["intelligibility_cer"] = dict(
        status="UNKNOWN" if dpp is None else ("PASS" if dpp <= CER_SLACK * 100 else "FAIL"),
        a=intel.get("cer_a"), b=intel.get("cer_b"), delta=dpp,
        rule=f"CER_B - CER_A <= +{CER_SLACK * 100:.2f} pp",
        note=intel.get("reason") or (f"{intel['note']}" if intel.get("note") else ""))
    return g


def decide(gates):
    """DISABLE on any failure; INCONCLUSIVE when the sample is invalid or a gate was not measured."""
    fails = [k for k, v in gates.items() if v["status"] == "FAIL"]
    invalid = [k for k, v in gates.items() if v["status"] == "INVALID"]
    unks = [k for k, v in gates.items() if v["status"] == "UNKNOWN"]
    # INVALID outranks FAIL: if the two arms are nearly the same audio (merge_has_effect) or there is
    # nothing to merge (sample_has_separators), a failing gate is noise. Reporting DISABLE there would be
    # a confident verdict from a null experiment -- exactly the silent-pass shape this harness exists to
    # avoid (2026-11-14: a representative zh sample removed only 2.2% of separators and the first version
    # of this rule returned a clean "DISABLE").
    if invalid:
        return "INCONCLUSIVE", "the sample cannot answer the question (" + ", ".join(invalid) + ")"
    if fails:
        return "DISABLE", "failed: " + ", ".join(fails)
    if unks:
        return "INCONCLUSIVE", "not measured: " + ", ".join(unks)
    return "ENABLE", "every prosody gate passed and CER did not regress"


# --------------------------------------------------------------------------- montage + ASR
def write_montage(path, wav_paths, gap_s=MONTAGE_GAP, sr=SR):
    """Concatenate existing wavs with a short silence between items, streaming (N is unbounded).

    Streaming rather than np.concatenate: a few hundred items would be hundreds of MB held in memory on a
    machine that is currently synthesizing the corpus.
    """
    gap = np.zeros(max(int(round(gap_s * sr)), 0), np.float32)
    written = 0
    with sf.SoundFile(path, "w", sr, 1) as out:
        for i, p in enumerate(wav_paths):
            if i and len(gap):
                out.write(gap)
                written += len(gap)
            w, _ = sf.read(p, dtype="float32", always_2d=False)
            if w.ndim > 1:
                w = w.mean(1)
            w = np.ascontiguousarray(w, dtype=np.float32)
            out.write(w)
            written += len(w)
    return path, written


def ref_norm(text):
    """AGENTS #12: the reference must be the text the G2P actually reads, i.e. after an2cn."""
    import cn2an
    return cn2an.transform(text, "an2cn")


def run_asr(rows_by_arm, out_dir, asr_python, log_dir):
    """Write one manifest per arm and run scripts/asr_zh_cer.py on each (that tool needs the conda `ai`
    env: sherpa-onnx lives only there).

    Reverse-engineered manifest contract of asr_zh_cer.py: JSONL, one object per utterance, `wav` (any
    sample rate; the tool resamples to 16 kHz) and `ref`, plus optional `ref_norm` which the tool PREFERS
    (`cer(r.get("ref_norm") or r["ref"], hyp)`). Extra keys are echoed into its `--out` JSON, so `arm` /
    `voice` / `idx` survive and let it group per arm via `--group-key arm`. Its output is
    {"summary": {group: {n, cer_mean, cer_median, cer_p90, perfect, worst}}, "rows": [...]}.
    """
    if not os.path.exists(asr_python):
        return dict(ok=False, intel=dict(status="UNKNOWN", reason=f"ASR interpreter not found: {asr_python}"))
    os.makedirs(log_dir, exist_ok=True)
    summaries = {}
    for arm in ("A", "B"):
        man = os.path.join(out_dir, f"manifest_{arm}.jsonl")
        with open(man, "w", encoding="utf-8") as f:
            for r in rows_by_arm[arm]:
                f.write(json.dumps(dict(wav=r["wav"], ref=r["text"], ref_norm=ref_norm(r["text"]),
                                        arm=arm, voice=r["voice"], idx=r["idx"]), ensure_ascii=False) + "\n")
        res = os.path.join(out_dir, f"cer_{arm}.json")
        log = os.path.join(log_dir, f"cer_{arm}.log")
        with open(log, "w") as lf:
            p = subprocess.run([asr_python, ASR_TOOL, "--manifest", man, "--out", res,
                                "--group-key", "arm"], cwd=ROOT, stdout=lf, stderr=subprocess.STDOUT)
        if p.returncode != 0 or not os.path.exists(res):
            return dict(ok=False, intel=dict(
                status="UNKNOWN", reason=f"asr_zh_cer.py failed for arm {arm} (exit {p.returncode}), "
                                         f"see {os.path.relpath(log, ROOT)}"))
        summaries[arm] = (json.load(open(res, encoding="utf-8")).get("summary") or {}).get(arm) or {}
    if "cer_mean" not in summaries.get("A", {}) or "cer_mean" not in summaries.get("B", {}):
        return dict(ok=False, intel=dict(status="UNKNOWN", reason="asr output has no per-arm summary"))
    delta = (summaries["B"]["cer_mean"] - summaries["A"]["cer_mean"]) * 100.0
    return dict(ok=True, summary=summaries,
                intel=dict(status="OK", cer_a=summaries["A"]["cer_mean"], cer_b=summaries["B"]["cer_mean"],
                           delta_pp=round(delta, 3), note=f"unpaired means over {summaries['A']['n']} utterances"))


# --------------------------------------------------------------------------- report
def _fmt(v, nd=3, pct=False):
    if v is None:
        return "n/a"
    return f"{v * 100:+.1f}%" if pct else f"{v:.{nd}f}"


def write_report(path, cfg, sa, sb, gates, verdict, reason, asr, montages, errors, voices):
    L = ["# seg_ab — Mandarin segment merging A/B", "",
         "Question: **does enabling `zh_seg.merge_single_syllable_runs()` at inference improve perceived "
         "prosody without hurting intelligibility?**", "",
         f"- model: `{cfg['onnx']}`   config: `{cfg['config']}`",
         f"- sentences: {cfg['n']} from `{cfg['sents']}`   voices: {', '.join(voices)}   speed: {cfg['speed']}",
         "- arms: A = raw G2P phonemes, B = merged phonemes; same graph, same voice row, same speed",
         f"- arm A separator density: {_fmt((sa['separators'] or 0) / max(sa['n'], 1), 1)} per sentence "
         f"(G.1b's hardest-material sample: 10.5)", "",
         "## Decision rule (pre-registered; each threshold justified in the module docstring)", "",
         "**DISABLE** if any gate fails; **INCONCLUSIVE** if none fails but a gate could not be measured "
         "(CER unavailable, or the sample itself cannot answer the question); **ENABLE** otherwise. "
         "A gate that measured nothing never counts as a pass.", "",
         "| # | gate | rule |", "|---|---|---|"]
    for i, (k, v) in enumerate(gates.items(), 1):
        L.append(f"| {i} | {k} | {v['rule']} |")
    L += ["", "0.5 pp CER is this tool's noise floor (2.26–2.68% across 16 voices on identical audio, "
          "AGENTS.md §8.2) and leaves G3's 2 pp student-teacher slack intact; 10% dip / 5% smoothness sit "
          "above the effect G.1b already measured (−6.8%, UTMOS unmoved) so the switch cannot flip on "
          "noise; 5% F0 and 3% duration are guard rails against boundaries being replaced by real pauses; "
          "60% pair consistency stops a mean from being carried by outliers.", "",
          "## Verdict", "", "| # | gate | A | B | delta | result |", "|---|---|---|---|---|---|"]
    for i, (k, v) in enumerate(gates.items(), 1):
        av, bv, dv = v["a"], v["b"], v["delta"]
        if k == "intelligibility_cer":
            av = "n/a" if av is None else f"{av * 100:.2f}%"
            bv = "n/a" if bv is None else f"{bv * 100:.2f}%"
            dv = "n/a" if dv is None else f"{dv:+.2f} pp"
        elif k == "duration":
            av = "n/a" if av is None else f"{av:g}s"
            bv = "n/a" if bv is None else f"{bv:g}s"
            dv = _fmt(dv, pct=True)
        elif k == "direction_consistency":
            av = bv = "n/a"
            dv = "n/a" if dv is None else f"{dv * 100:.0f}% improved"
        else:
            av = "n/a" if av is None else round(av, 4)
            bv = "n/a" if bv is None else round(bv, 4)
            dv = _fmt(dv, pct=True)
        L.append(f"| {i} | {k} | {av} | {bv} | {dv} | **{v['status']}** |")
        if v.get("note"):
            L.append(f"| | | | | | _{v['note']}_ |")
    L += ["", "## Per-arm summary", "", "| metric | A | B | delta |", "|---|---|---|---|"]
    for k in SUM_KEYS:
        L.append(f"| {k} | {_fmt(sa.get(k), 4)} | {_fmt(sb.get(k), 4)} | "
                 f"{_fmt(rel(sa.get(k), sb.get(k)), pct=True)} |")
    L += [f"| audio_total_s | {sa['audio_total_s']} | {sb['audio_total_s']} | "
          f"{_fmt(rel(sa['audio_total_s'], sb['audio_total_s']), pct=True)} |",
          f"| separators_total | {sa['separators_total']} | {sb['separators_total']} | "
          f"{_fmt(rel(sa['separators_total'], sb['separators_total']), pct=True)} |", "",
          "Full per-sentence rows are in `metrics.json`. `f0_jump_ctrl_st` is the in-word scale: a "
          "separator jump near it means the pitch contour no longer restarts at word boundaries.", ""]
    if asr.get("ok"):
        L += ["## Intelligibility (Paraformer-zh, per sentence, reference normalized with cn2an an2cn)", "",
              "| arm | n | CER mean | median | p90 | perfect |", "|---|---|---|---|---|---|"]
        for arm in ("A", "B"):
            s = asr["summary"][arm]
            L.append(f"| {arm} | {s['n']} | {s['cer_mean'] * 100:.2f}% | {s['cer_median'] * 100:.2f}% | "
                     f"{s['cer_p90'] * 100:.2f}% | {s['perfect']} |")
        L += ["", f"delta (B−A): **{asr['intel']['delta_pp']:+.2f} pp** ({asr['intel']['note']})", ""]
    else:
        L += ["## Intelligibility", "", f"not measured: {asr.get('intel', {}).get('reason', 'skipped')}", ""]
    L += ["## Listen", "", "One play per arm (same sentence order, 0.35 s gaps):", ""]
    L += [f"- `{k}`: `{p}`" for k, p in montages.items()]
    L += ["", "`montage_pairs.wav` alternates A then B on the same sentence, which is the only format in "
          "which a difference in boundary strength is reliably audible; that is the human call this "
          "harness cannot make.", ""]
    if errors:
        L += ["## Harness errors", ""] + [f"- {e}" for e in errors] + [""]
    L += ["---", "", f"**DECISION: {verdict}** — {reason}", ""]
    open(path, "w", encoding="utf-8").write("\n".join(L) + "\n")
    return path


# --------------------------------------------------------------------------- sentence loading
def load_sentences(spec, n):
    """--sents is a JSON file ([str] or [{'text': ...}], e.g. data/sents/zh.json) or a ';'-separated
    literal list; file order is kept so the sample is deterministic and unbiased."""
    path = spec if os.path.isabs(spec) else os.path.join(ROOT, spec)
    if os.path.isfile(path):
        raw = json.load(open(path, encoding="utf-8"))
        pool = [r["text"] if isinstance(r, dict) else str(r) for r in raw]
    else:
        pool = [s.strip() for s in spec.split(";") if s.strip()]
        if not pool:
            raise SystemExit(f"--sents {spec!r} is neither a file nor a ';'-separated list of sentences")
    pool = [t for t in pool if t and t.strip()]
    return pool[:n] if n > 0 else pool


# --------------------------------------------------------------------------- self-test
def run_self_test():
    """Exercise the string/numpy parts on tiny synthetic inputs. Loads no model, writes nothing in the repo."""
    ok = True

    def check(what, cond, detail=""):
        nonlocal ok
        cond = bool(cond)
        ok = ok and cond
        print(f"  {'PASS' if cond else 'FAIL':4s} {what}" + ("" if cond else f"   {detail}"))

    print("seg_ab self-test (string + numpy only; no onnx, no torch, no repo writes)")

    # (a) the separator-only assertion, and that it catches a corrupted merge
    ps_a = "ㄇㄟ2/ㄊㄧㄢ1/ㄏㄣ3/ㄏㄠ3/ㄉㄜ5/ㄒㄧㄚ4/ㄨ3/ㄊㄧㄢ1/ㄑㄧ4/ㄏㄣ3/ㄅㄨ2/ㄘㄨㄛ4"
    ps_b = merge_single_syllable_runs(ps_a)              # the real function under test
    try:
        n_a, n_b = assert_merge_only_removed_separators(ps_a, ps_b, ctx="selftest")
        check(f"(a) honest merge accepted and measured (seps {n_a}->{n_b})", n_b < n_a)
    except MergeCorruption as e:
        check("(a) honest merge accepted and measured", False, str(e))
    check("(a) the synthetic input actually exercises the merge", ps_a != ps_b)

    def expect_corruption(label, bad):
        try:
            assert_merge_only_removed_separators(ps_a, bad, ctx="selftest")
        except MergeCorruption as e:
            check(f"(a) corrupted merge detected: {label}", True)
            print(f"       caught -> {str(e).splitlines()[0][:96]}")
        else:
            check(f"(a) corrupted merge detected: {label}", False, "corruption went UNDETECTED")

    expect_corruption("one tone digit changed", ps_b.replace("ㄏㄣ3", "ㄏㄣ4", 1))
    expect_corruption("one symbol dropped", ps_b.replace("ㄏㄠ3", "ㄏㄠ", 1))
    expect_corruption("one syllable duplicated", ps_b.replace("ㄨ3", "ㄨ3ㄨ3", 1))
    swapped = ps_b.split(SEP)
    swapped[0], swapped[1] = swapped[1], swapped[0]
    expect_corruption("two tokens swapped", SEP.join(swapped))
    try:
        assert_merge_only_removed_separators(ps_a, ps_a[:-1], ctx="selftest")
    except MergeCorruption:
        check("(a) truncated arm B detected", True)
    else:
        check("(a) truncated arm B detected", False, "truncation went UNDETECTED")

    # (b) duration -> sample mapping (the bookkeeping every separator position depends on). One token per
    # CHARACTER, because the graph's id list is per character: pad, ㄇ, ㄚ, 1, /, ㄋ, ㄧ, 2, pad.
    toks = chunk_tokens([dict(ps="ㄇㄚ1/ㄋㄧ2", frames=np.array([3, 4, 2, 1, 2, 4, 4, 5, 2]), base=0)])
    want = [("ㄇ", 3 * FRAME, 7 * FRAME, 4), ("ㄚ", 7 * FRAME, 9 * FRAME, 2),
            ("1", 9 * FRAME, 10 * FRAME, 1), ("/", 10 * FRAME, 12 * FRAME, 2),
            ("ㄋ", 12 * FRAME, 16 * FRAME, 4), ("ㄧ", 16 * FRAME, 20 * FRAME, 4),
            ("2", 20 * FRAME, 25 * FRAME, 5)]
    check("(b) pad token + per-character sample spans are exact", toks == want, f"{toks} != {want}")
    sep = [t for t in toks if t[0] == SEP][0]
    check("(b) a 2-frame separator span is 50 ms (G.1b's measured cost)", sep[2] - sep[1] == 2 * FRAME)

    # (b) energy-dip and F0-continuity on a synthetic voiced tone with a silent gap
    t = np.arange(int(0.8 * SR)) / SR
    tone = (0.2 * np.sin(2 * np.pi * 150 * t)).astype(np.float32)
    gap = np.zeros(int(0.04 * SR), np.float32)
    cut = int(0.38 * SR)
    wav = np.concatenate([tone[:cut], gap, tone[cut:]])
    rms, _ = rms_frames(wav)
    lo, hi = body_span(rms)
    dip = dip_stats(rms, lo, hi)
    check("(b) energy dip measurable on a tone with a 40 ms gap",
          dip["dip_frac"] is not None and np.isfinite(dip["dip_frac"]) and dip["dip_frac"] > 0
          and np.isfinite(dip["dips_per_s"]) and 0.4 <= dip["dips_per_s"] <= 3.0,
          f"dip_frac={dip['dip_frac']} dips_per_s={dip['dips_per_s']}")
    r2, _ = rms_frames(np.concatenate([tone, tone]))
    d2 = dip_stats(r2, *body_span(r2))
    check("(b) a gapless tone has (almost) no dips", d2["dip_frac"] is not None and d2["dip_frac"] < 0.05,
          f"dip_frac={d2['dip_frac']}")
    f0, voiced = f0_track(wav)
    check("(b) F0 track voiced and near 150 Hz",
          len(f0) > 10 and voiced.mean() > 0.5 and abs(np.median(f0[voiced]) - 150.0) < 12.0,
          f"voiced={voiced.mean():.2f}")
    jump, n_pairs = f0_jump_across(f0, voiced, [(cut, cut + len(gap))])
    check("(b) F0 jump across the gap is finite and ~0 st (same pitch)",
          jump is not None and np.isfinite(jump) and jump < 1.0, f"jump={jump} pairs={n_pairs}")
    stepped = np.concatenate([tone[:cut], gap,
                              (0.2 * np.sin(2 * np.pi * 200 * (t - 0.38))).astype(np.float32)[cut:]])
    f0s, vs = f0_track(stepped)
    jump_s, np_s = f0_jump_across(f0s, vs, [(cut, cut + len(gap))])
    check("(b) F0 jump detects a 150->200 Hz break (4.98 st expected, 2-7 accepted)",
          jump_s is not None and 2.0 <= jump_s <= 7.0, f"jump={jump_s} pairs={np_s}")
    sm = prosody_smoothness(dip["dip_frac"], jump)
    check("(b) smoothness finite, positive, decreasing in roughness",
          sm is not None and np.isfinite(sm) and sm > 0
          and prosody_smoothness(dip["dip_frac"] + 0.05, jump + 2.0) < sm, f"S={sm}")

    # (c) montage assembly writes a file of the expected length
    tmp = tempfile.mkdtemp(prefix="seg_ab_selftest_")
    try:
        paths, lens = [], []
        for i, dur in enumerate((0.10, 0.20, 0.05)):
            w = (0.1 * np.sin(2 * np.pi * 220 * np.arange(int(dur * SR)) / SR)).astype(np.float32)
            p = os.path.join(tmp, f"{i}.wav")
            sf.write(p, w, SR)
            paths.append(p)
            lens.append(len(w))
        out = os.path.join(tmp, "montage.wav")
        path, written = write_montage(out, paths)
        back, bsr = sf.read(out, dtype="float32", always_2d=False)
        want_len = sum(lens) + int(round(MONTAGE_GAP * SR)) * (len(paths) - 1)
        check(f"(c) montage length {len(back)} == expected {want_len} at {SR} Hz",
              len(back) == want_len and bsr == SR and written == want_len and os.path.exists(path),
              f"len={len(back)} sr={bsr} written={written}")
        gaps = back[lens[0]:lens[0] + int(round(MONTAGE_GAP * SR))]
        check("(c) the gap between items is silence", float(np.abs(gaps).max()) == 0.0)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # (d) the decision rule: an unanswerable sample must outrank a failing gate (2026-11-14)
    def G(**kw):
        base = dict(status="PASS", a=None, b=None, delta=None, rule="", note="")
        return {k: dict(base, **v) for k, v in kw.items()}
    v, r = decide(G(energy_dip=dict(status="FAIL"), merge_has_effect=dict(status="INVALID")))
    check("(d) INVALID sample beats FAIL gate (a null experiment must not report DISABLE)",
          v == "INCONCLUSIVE" and "merge_has_effect" in r, f"{v} / {r}")
    v, r = decide(G(energy_dip=dict(status="FAIL")))
    check("(d) FAIL with a valid sample is still DISABLE", v == "DISABLE" and "energy_dip" in r, f"{v} / {r}")
    v, _ = decide(G(energy_dip=dict(status="UNKNOWN")))
    check("(d) UNKNOWN with no failure is INCONCLUSIVE", v == "INCONCLUSIVE", v)
    v, _ = decide(G(energy_dip=dict(status="PASS")))
    check("(d) all-PASS is ENABLE", v == "ENABLE", v)

    print(f"SELF-TEST: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(
        description="A/B: Mandarin phonemes as-is (A) vs merge_single_syllable_runs() applied (B), with a "
                    "pre-registered decision rule. --help and --self-test never load a model.")
    ap.add_argument("--onnx", default="", help="exported graph (required unless --self-test)")
    ap.add_argument("--config", default="data/config_zh.json")
    ap.add_argument("--sents", default="data/sents/zh.json",
                    help="JSON sentence file ([str] or [{'text':...}]) or a ';'-separated literal list")
    ap.add_argument("--n", type=int, default=40, help="how many sentences (<=0 = all)")
    ap.add_argument("--voices", default="",
                    help="comma list of voice names or logical tags; empty -> the Mandarin voice of "
                         "data/config_zh.json via scripts/voices.py")
    ap.add_argument("--out", default="out/seg_ab")
    ap.add_argument("--speed", type=float, default=1.0, help="identical in both arms")
    ap.add_argument("--seed", type=int, default=0,
                    help="recorded for reproducibility; synthesis here is deterministic (no sampling)")
    ap.add_argument("--skip-asr", action="store_true",
                    help="skip CER (fast, prosody only). The verdict is then capped at INCONCLUSIVE: a "
                         "prosody win with unmeasured intelligibility is not a decision")
    ap.add_argument("--asr-python", default="~/miniconda3/envs/ai/bin/python",
                    help="interpreter with sherpa_onnx (asr_zh_cer.py lives in a separate env)")
    ap.add_argument("--self-test", action="store_true",
                    help="exercise the string/numpy parts on synthetic inputs and exit (no model loaded)")
    A = ap.parse_args()

    if A.self_test:
        return run_self_test()
    if not A.onnx:
        ap.error("--onnx is required (or use --self-test)")
    if A.speed <= 0:
        ap.error("--speed must be > 0")

    # fail in one second, not after the synthesis: the interpreter that runs THIS script must have cn2an
    # for the CER reference (AGENTS #12), and the ASR interpreter must exist, unless CER is skipped
    if not A.skip_asr:
        try:
            import cn2an  # noqa: F401
        except ImportError:
            raise SystemExit("cn2an is required for the CER reference (AGENTS.md #12: '2024' is spoken as "
                             "二零二四; comparing raw digits invents ~14 pp of CER). Run with the training "
                             "venv: vendor/paradee/training/.venv/bin/python")
        asr_python = os.path.expanduser(A.asr_python)
        if not os.path.exists(asr_python):
            raise SystemExit(f"--asr-python not found: {asr_python} (use --skip-asr to run without CER)")

    onnx = A.onnx if os.path.isabs(A.onnx) else os.path.join(ROOT, A.onnx)
    config = A.config if os.path.isabs(A.config) else os.path.join(ROOT, A.config)
    out = A.out if os.path.isabs(A.out) else os.path.join(ROOT, A.out)
    for p, what in ((onnx, "onnx model"), (config, "config")):
        if not os.path.exists(p):
            raise SystemExit(f"{what} not found: {p}")
    dir_a, dir_b, log_dir = (os.path.join(out, d) for d in ("A", "B", "logs"))
    for d in (out, dir_a, dir_b, log_dir):
        os.makedirs(d, exist_ok=True)

    # the model is loaded only from here on: --self-test and --help already returned above
    from paradee_zh import ParadeeZhEn
    tts = ParadeeZhEn(onnx, config)

    want = [v.strip() for v in A.voices.split(",") if v.strip()] or [voicecfg.voice_for_lang("zh")]
    voices = []
    for v in want:
        rv = tts.resolve_voice(v)
        if rv not in voices:
            voices.append(rv)
    for v in voices:
        lang = tts.voice_lang(v)
        if not str(lang).startswith("zh"):
            raise SystemExit(f"voice {v!r} is {lang}, not Mandarin: a non-zh voice has no '/' separators, "
                             f"so the A/B would measure nothing. Use the zh voice of {A.config}.")

    # Phonemize once up front: Mandarin phonemes do not depend on which zh voice is used (the G2P is keyed
    # by language), and phonemize() already asserts no OOV (AGENTS.md #2).
    sents = load_sentences(A.sents, A.n)
    pre = [(t, tts.phonemize(t, voices[0])[0]) for t in sents]
    if not pre:
        raise SystemExit(f"no sentences loaded from {A.sents!r}")

    rows_a, rows_b, errors, merge_errors = [], [], [], []
    mont_a, mont_b, mont_pairs = [], [], []
    print(f"{len(pre)} sentence(s) x {len(voices)} voice(s); out={os.path.relpath(out, ROOT)}", flush=True)
    for voice in voices:
        for idx, (text, ps_a) in enumerate(pre):
            try:
                ps_b = merge_single_syllable_runs(ps_a)
                assert_merge_only_removed_separators(ps_a, ps_b, ctx=f"idx={idx} voice={voice} text={text!r}")
            except MergeCorruption as e:
                merge_errors.append(str(e).splitlines()[0])
                errors.append(f"MERGE CORRUPTION at idx={idx} voice={voice}: {e}")
                print(f"  !! MERGE CORRUPTION idx={idx} {voice}: {e}", flush=True)
                continue
            got = {}
            for tag, ps, d in (("A", ps_a, dir_a), ("B", ps_b, dir_b)):
                wave, chunks = synth_chunks(tts, ps, voice, A.speed)
                if len(wave) == 0:
                    errors.append(f"empty audio for idx={idx} voice={voice} arm={tag}")
                    continue
                path = os.path.join(d, f"{idx:03d}_{voice}.wav")
                sf.write(path, wave, SR)
                m = item_metrics(ps, wave, chunks)
                m.update(idx=idx, voice=voice, arm=tag, text=text, wav=os.path.abspath(path))
                (rows_a if tag == "A" else rows_b).append(m)
                got[tag] = m
            if len(got) == 2:
                mont_a.append(got["A"]["wav"])
                mont_b.append(got["B"]["wav"])
                mont_pairs += [got["A"]["wav"], got["B"]["wav"]]
                fa = got["A"]["dip_frac"]
                fb = got["B"]["dip_frac"]
                print(f"  {idx:03d} {voice:9s} seps {got['A']['separators']:2d}->{got['B']['separators']:2d}  "
                      f"dip {fa if fa is not None else float('nan'):.3f}->"
                      f"{fb if fb is not None else float('nan'):.3f}  "
                      f"{got['A']['audio_s']:.2f}s->{got['B']['audio_s']:.2f}s  {text[:18]}", flush=True)

    if not rows_a or not rows_b:
        raise SystemExit("no comparison could be synthesized (see errors above)")

    # montages: one per arm (sentence order, one block per voice) + alternating pairs for a single play
    mont = {}
    for name, plist in (("montage_A", mont_a), ("montage_B", mont_b), ("montage_pairs", mont_pairs)):
        p, _n = write_montage(os.path.join(out, f"{name}.wav"), plist)
        mont[name] = os.path.abspath(p)

    sa, sb = summarize(rows_a), summarize(rows_b)
    if A.skip_asr:
        asr = dict(ok=False, intel=dict(status="UNKNOWN", reason="--skip-asr: intelligibility not measured"))
    else:
        asr = run_asr({"A": rows_a, "B": rows_b}, out, os.path.expanduser(A.asr_python), log_dir)
        if not asr.get("ok"):
            errors.append(f"ASR: {asr.get('intel', {}).get('reason', 'failed')}")
    gates = build_gates(sa, sb, rows_a, rows_b, merge_errors, asr)
    verdict, reason = decide(gates)

    cfg = dict(onnx=os.path.relpath(onnx, ROOT), config=os.path.relpath(config, ROOT), sents=A.sents,
               n=len(pre), speed=A.speed, seed=A.seed, voices=voices, sample_rate=SR,
               hop_ms=HOP * 1000 // SR, dip_rel_db=DIP_REL_DB, montage_gap_s=MONTAGE_GAP,
               argv=sys.argv[1:],
               thresholds=dict(CER_SLACK=CER_SLACK, DIP_MIN_GAIN=DIP_MIN_GAIN,
                               SMOOTH_MIN_GAIN=SMOOTH_MIN_GAIN, F0_MAX_REGRESS=F0_MAX_REGRESS,
                               DUR_MAX_GROWTH=DUR_MAX_GROWTH, CONSISTENCY_MIN=CONSISTENCY_MIN))
    with open(os.path.join(out, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(dict(config=cfg, decision=dict(verdict=verdict, reason=reason, gates=gates),
                       summary=dict(A=sa, B=sb, delta={k: rel(sa.get(k), sb.get(k)) for k in SUM_KEYS}),
                       rows=rows_a + rows_b, asr=asr, montages=mont, errors=errors),
                  f, indent=1, ensure_ascii=False)
    rep = write_report(os.path.join(out, "report.md"), dict(cfg, rows_a=rows_a, rows_b=rows_b), sa, sb,
                       gates, verdict, reason, asr, mont, errors, voices)

    print()
    for arm, s in (("A", sa), ("B", sb)):
        # `separators` is already a PER-SENTENCE mean (summarize() averages SUM_KEYS); dividing by n again
        # printed 0.2 for 9 separators/sentence and made the merge look like a no-op on both arms.
        print(f"arm {arm}: seps/sent {s['separators']} (total {s['separators_total']})  dip_frac {s['dip_frac']}  "
              f"smooth {s['smoothness']}  dur {s['audio_total_s']}s")
    _eff = gates.get("merge_has_effect", {})
    if _eff.get("delta") is not None:
        print(f"effect size: the merge removed {-_eff['delta']:.1%} of '/' separators "
              f"({_eff['a']} -> {_eff['b']} per sentence); gate={_eff['status']}")
    print(f"delta: dip {_fmt(rel(sa['dip_frac'], sb['dip_frac']), pct=True)}  "
          f"smooth {_fmt(rel(sa['smoothness'], sb['smoothness']), pct=True)}  "
          f"f0_sep {_fmt(rel(sa['f0_jump_sep_st'], sb['f0_jump_sep_st']), pct=True)}  "
          f"dur {_fmt(rel(sa['audio_total_s'], sb['audio_total_s']), pct=True)}")
    print(f"wrote {os.path.relpath(os.path.join(out, 'metrics.json'), ROOT)} and {os.path.relpath(rep, ROOT)}")
    print("MONTAGE (one per arm, then the alternating pairs):")
    for k, p in mont.items():
        print(f"  {k}: {p}")
    print(f"DECISION: {verdict} — {reason}")
    if errors:
        print(f"errors ({len(errors)}):")
        for e in errors[:5]:
            print(f"  - {e[:160]}")
    if merge_errors:
        return 2
    return 0 if verdict in ("ENABLE", "DISABLE") else 1


if __name__ == "__main__":
    sys.exit(main())
