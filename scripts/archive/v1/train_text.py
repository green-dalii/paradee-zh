"""Stage A1 (bilingual / multi-voice): train the text-side student against teacher intermediates and
evaluate it through the *frozen teacher* decoder it did not train against.

Derived from vendor/paradee/training/scripts/train_text.py (same losses, optimiser, schedule, logs).
What changed, and why:

  * --voices (default en_af_heart,zh_zf_001). The upstream model already takes `voice=` but the
    training loop never passed it, so every sample was voice 0 and the second voice could never be
    learned (AGENTS.md 风1: a half-wired voice tensor trains one voice twice and the other one never).
    Here the per-sentence `voice` id travels data -> collate -> losses() -> model(ids, L, aln, voice=...)
    and is also used in evaluate()'s free-running path (both calls) to pick the style row.
  * --data-glob (default data/teacher/*/shard_*.pt): the corpus is one directory per bucket
    (zh_zf_001 / en_af_heart / cs_...). --shards counts *per bucket*. Held-out = the first
    --held-rows rows of each bucket's own shard_0000.pt, fixed forever; train = everything else.
    Rows are checked against the bucket -> voice-row map so a mislabelled shard cannot silently
    train the Chinese voice on English data.
  * --init-hot: hot-start from Paradee v1.3's text half (scripts/hotstart.py), applied right after
    construction and *before* resume; if last.pt exists, resume wins (it is the same model later on).
  * Free-running evaluation picks the teacher reference per sentence (--eval-ref-voice): the v1.0
    `af_heart` pack for en, the v1.1-zh `zf_001` pack for zh/cs. The G1 DTW gate compares against
    that teacher, so using one voice for both languages would measure the wrong thing.
  * --eval-ref-voice, per-style-row gradient norms (G0 / 风1 gate), --probe-voices (a routing
    assertion that voice=k really drives style row k).

`f0_rmse_hz` frame axis (the bug this field had, fixed 2026-11-14; ONLY the metric changed, no loss):

  * Teacher F0 lives in the corpus shard (`data/teacher/*/shard_*.pt` -> r["F0"], written by
    gen_teacher_multi.py from `predictor.F0Ntrain(en, s)`) on the TEACHER's own duration axis:
    len(r["F0"]) == 2*sum(r["pred_dur"]) == 2*mel frames (F0 runs at 2x the mel rate, StyleTTS2
    convention -- so r["F0"] is *not* a mel-rate tensor and must not be compared to anything whose
    axis was built from a different duration vector).
  * The old eval built call 2 with `aln = alignment(pred_dur)` (the STUDENT's predicted durations,
    :316) and compared that F0, index by index after `min(len)`, against `r["F0"]` (:323-324) -- no
    resampling, no warp. Both sides are 2F tensors, so the factor of 2 is NOT the bug: the bug is
    that the two 2F axes are warped by *different* duration vectors, and the resulting cumulative
    boundary drift (mean 69 ms, max 140 ms ~= half a syllable) was 94% of the reported number
    (reference/research/measurement-caveats.md §2).
  * Now: `f0_rmse_hz` = F0 from a third call whose `aln` is built from `r["pred_dur"]` (teacher axis,
    the same axis `l_f0` trains on, :229); `f0_rmse_hz_free` = the legacy student-axis value, kept
    verbatim so old logs / ROADMAP numbers still reproduce. Both use the same `r["F0"] > 30` mask,
    the same per-sentence RMSE, and the same mean over the same rows.
  * Other places in this file that touch a frame axis (audited, NOT changed):
      - `losses()` l_f0 / l_n: teacher aln from `collate()` (:172) -> correct axis already.
      - `probe_voices()` (:351): teacher `r["pred_dur"]` -> correct axis already.
      - evaluate()'s audio synthesis (:318-319: asr = pasr @ aln, pF0, pN, then `dtw_l1` /
        `dur_delta_ms`): all three share the STUDENT axis -> self-consistent, and free-running
        duration is the *intent* there (it is the paper's free-running DTW protocol). Not the bug;
        but note `dtw_l1` therefore contains the duration error on purpose.
      - no F0-correlation and no separate N-error metric exist in this file at all.

usage:
  python scripts/train_text.py s+mlp --steps 10000 --voices en_af_heart,zh_zf_001 \\
      --init-hot hf/paradee13/text_side.pt --tag _zh_en
"""
import sys, os, glob, math, time, json, argparse, warnings, random
from collections import deque
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENDOR = os.path.join(ROOT, "vendor/paradee/training/scripts")
sys.path.insert(0, VENDOR)                    # student.py / common.py, never chdir into vendor/
sys.path.insert(0, os.path.join(ROOT, "scripts"))   # hotstart.py
import torch, torch.nn.functional as F, numpy as np, soundfile as sf
from student import TextStudent, alignment
import hotstart
import voices as voicecfg   # voice names / refs come from data/config_zh.json (AGENTS.md #7)

ap = argparse.ArgumentParser()
ap.add_argument("preset")
ap.add_argument("--steps", type=int, default=20000); ap.add_argument("--bs", type=int, default=32)
ap.add_argument("--lr", type=float, default=5e-4)
ap.add_argument("--eval-only", action="store_true"); ap.add_argument("--device", default="mps")
ap.add_argument("--shards", type=int, default=999, help="shards taken PER BUCKET directory")
ap.add_argument("--tag", default="")
ap.add_argument("--through-decoder", action="store_true", help="add a log-mel loss through the frozen teacher decoder on a random segment")
ap.add_argument("--td-bs", type=int, default=8); ap.add_argument("--seg", type=int, default=48); ap.add_argument("--td-weight", type=float, default=1.0)
ap.add_argument("--asr-weight", type=float, default=1.0)
# ---- F0 objective (P-F0-a follow-up; defaults reproduce the shipped behaviour exactly) --------
ap.add_argument("--f0-onset-weight", type=float, default=0.0,
                help="Multiplier bonus on the FIRST frames of every token in the F0 loss: per-frame weight "
                     "becomes 1 + W on onset frames (0 = shipped behaviour, the default). Motivation: the "
                     "L0-v2 tone ruler judges a syllable by the register of its first 25 %% (2 of ~8 frames), "
                     "but a plain L1 over all frames gives those 2 frames only ~25 %% of the weight -- measured "
                     "on the A1' probe the model lands between the repaired target and the old corpus "
                     "(onset level 2.45 vs target 2.15, low_rate 0.372 vs target 0.613), i.e. it under-fits "
                     "exactly the frames the ruler cares about. Default 0 keeps the shipped recipe bit-identical.")
ap.add_argument("--f0-onset-frames", type=int, default=2,
                help="How many leading F0 frames (80 fps, 12.5 ms each) per token get the bonus. Default 2 = 25 ms; set 4 to cover the L0-v2 onset window (2 mel frames = 50 ms).")
ap.add_argument("--f0-loss", choices=["hz", "cents"], default="hz",
                help="how the F0/N head is scored. hz = the shipped objective, L1 in Hz divided by 100. "
                     "cents = L1 in cents ON VOICED FRAMES (teacher AND student > 10 Hz, the region where "
                     "the harmonic source actually sounds) plus the old Hz term on the remaining frames so "
                     "voicing stays supervised. Rationale: the perceptual yardstick is cents, and the shipped "
                     "objective is both linear in Hz (under-penalises low pitches) and masked by padding only, so "
                     "unvoiced frames dilute it -- see reference/research/f0-contour-fidelity.md section 7.5.")
ap.add_argument("--f0-weight", type=float, default=1.0,
                help="scale on the F0 loss only. The cents form is ~3x larger at the same error, so a run that "
                     "must keep the total-loss balance unchanged passes ~0.33.")
ap.add_argument("--train-only", choices=["all", "f0"], default="all",
                help="f0 = freeze everything except the predictor F0/N blocks (0.88M of 4.23M). A cheap probe: "
                     "if the head alone cannot close part of the measured contour gap, the upstream features are "
                     "the limit and a full text-side retrain is not worth 5 h.")
ap.add_argument("--through-student-decoder", default="", help="checkpoint of a StudentDecoder to use as the frozen decoder (preset from --dec-preset) instead of the teacher decoder")
ap.add_argument("--dec-preset", default="A")
# ---- bilingual / multi-voice --------------------------------------------------------------
ap.add_argument("--voices", default=voicecfg.voice_spec(),
                help="style-row order (== export --voices order == config.json voices order, AGENTS.md #7). "
                     "Each entry is <lang>_<teacher_voice>. Default is derived from data/config_zh.json.")
ap.add_argument("--init-hot", default="", help="hot-start from Paradee v1.3's text half, e.g. hf/paradee13/text_side.pt")
ap.add_argument("--init-from", default="", help="initialise from OUR OWN text-side checkpoint (e.g. the delivered "
                                                "checkpoints/text_s+mlp_zh_en/last.pt) with a FRESH optimiser; the style "
                                                "table is grown in place if the model has more voices (rows kept verbatim)")
ap.add_argument("--data-glob", default="data/teacher/*/shard_*.pt",
                help="one directory per bucket; held-out = each bucket's shard_0000.pt first --held-rows rows")
ap.add_argument("--held-rows", type=int, default=200, help="held-out rows per bucket (upstream fixed 200)")
ap.add_argument("--eval-ref-voice", "--eval_ref_voice", dest="eval_ref_voice",
                default=voicecfg.teacher_refs(),
                help="bucket=repo:voice for the free-running teacher comparison (cs falls back to zh). "
                     "Default comes from data/config_zh.json: the reference MUST be the voice the corpus "
                     "was synthesized with, or the eval scores a voice swap as student error.")
ap.add_argument("--eval-rows", type=int, default=8, help="held-out sentences in the free-running eval (spread over buckets)")
ap.add_argument("--eval-no-audio", action="store_true",
                help="--eval-only: skip writing held_*.wav into the run dir. Metrics are unchanged; use this "
                     "for a large metric-only check (e.g. --eval-rows 600) that must not write to checkpoints/")
ap.add_argument("--ignore-unlisted-corpora", action="store_true",
                help="skip corpus directories whose voice is not in --voices instead of failing. Needed to run a "
                     "2-voice experiment while a 3-voice corpus is on disk; every skipped directory is printed.")
ap.add_argument("--allow-voice-mismatch", action="store_true", help="do not enforce bucket -> voice-row consistency")
ap.add_argument("--style-grad-window", type=int, default=200, help="steps averaged for the per-row style gradient norms (风1 gate uses 200)")
ap.add_argument("--assert-style-grads", action="store_true", help="fail at the end unless every style row has a >0 gradient and the rows are distinct")
ap.add_argument("--probe-voices", action="store_true", help="assert voice=k really drives style row k (routing check, run before training)")
ap.add_argument("--max-skips", type=int, default=20,
                help="abort after this many consecutive non-finite losses (a NaN run otherwise burns hours silently)")
A = ap.parse_args(); DEV = A.device
RUN = os.path.join(ROOT, f"checkpoints/text_{A.preset}{A.tag}"); os.makedirs(RUN, exist_ok=True)

VOICES = hotstart.parse_voices(A.voices)
BUCKET_VOICE = hotstart.bucket_voice_map(VOICES)     # {'en': 0, 'zh': 1, 'cs': 1} -- first voice per language
PRIMARY_ROWS = hotstart.primary_rows(VOICES)         # evaluation/held-out stay on these rows only
EVAL_REF = {}
for _item in A.eval_ref_voice.split(","):
    if not _item.strip():
        continue
    _b, _spec = _item.split("=", 1); _repo, _voice = _spec.rsplit(":", 1)
    EVAL_REF[_b.strip()] = (_repo.strip(), _voice.strip())
print(f"voices: {hotstart.describe_voices(VOICES)}", flush=True)
print(f"buckets -> style row: {BUCKET_VOICE}   eval teachers: {EVAL_REF}", flush=True)


def bucket_key(r):
    b = r.get("bucket")
    return b if b else "en"


NFILES = 0


def shard_list():
    """[(bucket, style_row, [shard paths])] one entry per corpus directory.

    The VOICE comes from the directory name, not from the bucket: with one voice per language the
    two are the same thing, but a second Mandarin voice lives in `zh_<voice2>/` and mapping it to the
    bucket's first zh row would train it into the wrong style row (AGENTS.md #7, silently).
    """
    global NFILES
    paths = glob.glob(os.path.join(ROOT, A.data_glob)); NFILES = len(paths)
    dirs = sorted({os.path.dirname(p) for p in paths})
    out = []
    for d in dirs:
        sh = sorted(glob.glob(os.path.join(d, "shard_*.pt")))[:A.shards]
        if sh:
            try:
                row = hotstart.voice_row_for_dir(d, VOICES)
            except SystemExit:
                if not A.ignore_unlisted_corpora: raise
                print(f"  SKIP corpus {os.path.basename(d)} (voice not in --voices, --ignore-unlisted-corpora)", flush=True)
                continue
            out.append((hotstart.bucket_of(d), row, sh))
    return out


def save_ckpt(obj, path):
    """Atomic checkpoint write: torch.save truncates the target first, so a kill / full disk during a
    5-hour run used to leave an unreadable last.pt with no fallback."""
    tmp = path + ".tmp"
    torch.save(obj, tmp)
    os.replace(tmp, path)


FRAME_MS = 600 / 24000 * 1000      # one frame = 600 samples at 24 kHz = 25 ms


def load_rows():
    """Held-out = first --held-rows rows of each bucket's shard 0 (fixed forever); train = all the rest."""
    held, train, buckets, per_bucket = [], [], [], {}
    def lean(r, tr):   # drop what training never reads; keeps RAM at ~1/4 of the shard size
        r.pop("audio_mps", None); r.pop("d", None)
        if tr and not A.through_decoder: r.pop("audio", None)
        return r
    for bucket, row, shards in shard_list():
        rows0 = torch.load(shards[0], map_location="cpu")
        # Held-out (= what evaluate() and every gate measure) is the CANONICAL voice's job. A corpus
        # directory for an extra voice contributes training rows only, so no measurement can ever
        # compare a student speaking voice A against a teacher reference of voice B.
        canon = row == PRIMARY_ROWS.get(bucket)
        h = [lean(dict(r), False) for r in rows0[:A.held_rows]] if canon else []
        t = [lean(dict(r), True) for r in (rows0[A.held_rows:] if canon else rows0)]
        t += [lean(dict(r), True) for sh in shards[1:] for r in torch.load(sh, map_location="cpu")]
        for r in h + t:
            r.setdefault("bucket", bucket)
            v = int(r.setdefault("voice", row))
            if not A.allow_voice_mismatch and v != row:   # compare the shard's own voice to the dir name
                raise SystemExit(f"corpus directory for {bucket}:{VOICES[row][1]} holds rows with voice={v} "
                                 f"but its name resolves to style row {row}. Rename the directory to match "
                                 f"its content, or pass --allow-voice-mismatch deliberately.")
        held += h; train += t; buckets.append((f"{bucket}:{VOICES[row][1]}", len(h), len(t), len(shards)))
    return held, train, buckets


def voice_rows_seen(held, train):
    """bucket -> set of voice ids actually present in the corpus (must be exactly one each)."""
    seen = {}
    for r in held + train:
        seen.setdefault(bucket_key(r), set()).add(int(r["voice"]))
    return seen


held, train, BUCKETS = load_rows()
for b, nh, nt, ns in BUCKETS:
    print(f"  corpus {b:16s}: {nt:6d} train / {nh:4d} held-out rows from {ns} shard(s)", flush=True)
print(f"{len(train)} train / {len(held)} held-out sentences from {len(BUCKETS)} corpora", flush=True)
for b, vs in sorted(voice_rows_seen(held, train).items()):
    print(f"  voice check bucket {b}: voice rows {sorted(vs)} "
          f"(a bucket may hold several rows once it has several voices)", flush=True)
    bad = [v for v in vs if v not in range(len(VOICES))]
    if bad and not A.allow_voice_mismatch:
        raise SystemExit(f"bucket {b!r} carries voice row(s) {bad} but --voices {A.voices!r} has only "
                         f"rows 0..{len(VOICES)-1}")
if not train:
    raise SystemExit(f"no training rows under {A.data_glob} (held-out took everything? check --shards/--held-rows)")


def collate(batch):
    B = len(batch); T = max(len(r["ids"]) for r in batch); Fm = max(len(r["F0"]) for r in batch) // 2
    ids = torch.zeros(B, T, dtype=torch.long); L = torch.tensor([len(r["ids"]) for r in batch])
    dur = torch.zeros(B, T); ten = torch.zeros(B, 512, T); aln = torch.zeros(B, T, Fm)
    F0 = torch.zeros(B, 2 * Fm); N = torch.zeros(B, 2 * Fm); fm = torch.zeros(B, 2 * Fm, dtype=torch.bool)
    for i, r in enumerate(batch):
        t = len(r["ids"]); f = len(r["F0"]) // 2
        ids[i, :t] = r["ids"]; dur[i, :t] = r["dur"]; ten[i, :, :t] = r["t_en"].float()
        aln[i, :t, :f] = alignment(r["pred_dur"], f); F0[i, :2 * f] = r["F0"]; N[i, :2 * f] = r["N"]; fm[i, :2 * f] = True
    tm = torch.arange(T)[None] < L[:, None]
    # the voice id of every row is what makes this a *bilingual* batch; upstream lost it here
    voices = torch.tensor([int(r["voice"]) for r in batch], dtype=torch.long)
    nb = min(A.td_bs, B) if A.through_decoder else 0; win = torch.zeros(nb, dtype=torch.long); aud = torch.zeros(nb, 600 * A.seg); ok = torch.zeros(nb, dtype=torch.bool)
    for i in range(nb):
        f = len(batch[i]["F0"]) // 2
        if f >= A.seg:
            a = random.randint(0, f - A.seg); win[i] = a; aud[i] = batch[i]["audio"][600 * a:600 * (a + A.seg)].float() / 32767; ok[i] = True
    return ids, L, dur, ten, aln, F0, N, tm, fm, win, aud, ok, voices


_TEACHERS = {}


def teacher_bundle(repo, voice):
    """(pipe, frozen teacher model) for one (repo, voice); cached. Only used by --through-decoder
    and evaluate(), i.e. never for the corpus (that must be CPU, AGENTS.md #5)."""
    key = (repo, voice)
    if key not in _TEACHERS:
        from kokoro import KPipeline
        from common import cpu_source_stft
        lang = "z" if "zh" in repo.rsplit("/", 1)[-1].lower() else "a"
        pipe = KPipeline(lang_code=lang, device=DEV, repo_id=repo)
        mdl = pipe.model.eval().requires_grad_(False).to(DEV)
        cpu_source_stft(mdl.decoder)          # MPS == CPU for the harmonic-source STFT
        _TEACHERS[key] = (pipe, mdl)
    return _TEACHERS[key]


_STYLES = {}


def teacher_style(repo, voice):
    """The teacher style pack for one (repo, voice), cached: load_voice() hits the hub each call."""
    key = (repo, voice)
    if key not in _STYLES:
        _STYLES[key] = teacher_bundle(repo, voice)[0].load_voice(voice)
    return _STYLES[key]


def eval_ref_for(bucket):
    """Which teacher ref style row a sentence's own bucket is compared against."""
    if bucket in EVAL_REF:
        return EVAL_REF[bucket]
    row = BUCKET_VOICE.get(bucket)
    if row is not None:
        lang = VOICES[row][0]
        if lang in EVAL_REF:
            return EVAL_REF[lang]
    return EVAL_REF.get("en") or next(iter(EVAL_REF.values()))


def loss_weight_mask(aln, onset_w, onset_k):
    """per-F0-frame multiplier: 1 + onset_w on the first `onset_k` F0 frames of every token.

    IMPORTANT (bug caught 2026-11-16 22:40 before the probe ran): `dur` in the batch is the StyleTTS2
    *normalised* duration (it sums to ~1), NOT frames -- only `aln` and `pred_dur` are in frames. The first
    version of this helper integrated `dur` and would have put the whole extra weight on the first two frames
    of the sentence, i.e. the probe would have measured "nothing happens" for the wrong reason.
    Deriving the onset from `aln` (B,T,Fm at 40 fps) is exact by construction: the model consumes `aln`.
    F0 runs at 2x the mel rate, so token t starts at F0 frame 2*first_mel_frame(t).

    Returns None when the knob is off so the shipped path stays untouched.
    """
    if onset_w <= 0 or aln is None:
        return None
    B, T, Fm = aln.shape
    has = (aln > 0).any(dim=2)                                        # (B,T) real tokens
    first = (aln > 0).float().argmax(dim=2).to(aln.dtype)             # (B,T) first mel frame
    idx = torch.arange(2 * Fm, device=aln.device, dtype=aln.dtype)[None, None, :]
    s = (first * 2)[:, :, None]
    hit = (idx >= s) & (idx < s + max(1, int(onset_k))) & has[:, :, None]
    onset = hit.any(dim=1).to(aln.dtype)                              # (B, 2*Fm)
    return 1.0 + onset_w * onset


def losses(model, batch):
    ids, L, dur, ten, aln, F0, N, tm, fm, win, aud, ok, voices = [x.to(DEV) for x in batch]
    pd, pF0, pN, pasr = model(ids, L, aln, voice=voices)          # <-- the voice tensor, wired through
    f0w = loss_weight_mask(aln, A.f0_onset_weight, A.f0_onset_frames)
    l_dur = (F.l1_loss(torch.log(pd.clamp_min(1e-3)), torch.log(dur.clamp_min(1e-3)), reduction="none") * tm).sum() / tm.sum()
    if A.f0_loss == "cents":
        # Voiced = both sides above the source mute threshold (vhead.sine_bank mutes f0 <= 10 Hz); cents are
        # taken against 100 Hz so the scale is absolute, and /1200 keeps the term O(1) per semitone error.
        # The remaining (unvoiced/boundary) frames keep the shipped Hz term, so voicing itself stays supervised.
        _v = (F0 > 10) & (pF0 > 10) & (fm > 0.5)
        if _v.any():
            _cs = 1200.0 * torch.log2(pF0.clamp_min(1.0) / 100.0)
            _ct = 1200.0 * torch.log2(F0.clamp_min(1.0) / 100.0)
            _mw = _v.to(_cs.dtype) * (f0w if f0w is not None else 1.0)
            _lv = (F.l1_loss(_cs, _ct, reduction="none") * _mw).sum() / _mw.sum().clamp_min(1e-6) / 1200.0
        else:
            _lv = torch.zeros((), device=DEV)
        _u = (~_v) & (fm > 0.5)
        _uw = _u.to(pF0.dtype) * (f0w if f0w is not None else 1.0)
        _lu = (((F.l1_loss(pF0, F0, reduction="none") * _uw).sum() / _uw.sum().clamp_min(1e-6) / 100.0)
               if _u.any() else torch.zeros((), device=DEV))
        l_f0 = (_lv + _lu) * A.f0_weight
    else:
        _hw = fm * (f0w if f0w is not None else 1.0)
        l_f0 = (F.l1_loss(pF0, F0, reduction="none") * _hw).sum() / _hw.sum().clamp_min(1e-6) / 100 * A.f0_weight
    l_n = (F.l1_loss(pN, N, reduction="none") * fm).sum() / fm.sum()
    l_asr = (F.l1_loss(pasr, ten, reduction="none") * tm[:, None]).sum() / tm.sum() / 512 * A.asr_weight
    if not A.through_decoder: return l_dur, l_f0, l_n, l_asr
    l_td = torch.zeros((), device=DEV); n = 0
    for i in range(len(win)):
        if not ok[i]: continue
        a = int(win[i]); sl = aln[i][:, a:a + A.seg]
        asr_seg = (pasr[i] @ sl)[None]; F0_seg = pF0[i:i + 1, 2 * a:2 * (a + A.seg)]; N_seg = pN[i:i + 1, 2 * a:2 * (a + A.seg)]
        if A.through_student_decoder: sty = None
        else:
            lang, vname = VOICES[int(voices[i])]
            sty = teacher_style(hotstart.repo_for_lang(lang), vname)[int(L[i]) - 3].to(DEV)[:, :128]
        y = TD_DEC(asr_seg, F0_seg, N_seg, sty).squeeze(1)
        k = min(y.shape[-1], aud.shape[-1])
        l_td = l_td + F.l1_loss(torch.log(TD_MEL(y[:, :k]).clamp_min(1e-5)), torch.log(TD_MEL(aud[i:i + 1, :k]).clamp_min(1e-5))); n += 1
    return l_dur, l_f0, l_n, l_asr, l_td / max(n, 1) * A.td_weight


model = TextStudent(A.preset, n_token=178, n_voices=len(VOICES))
if A.init_hot:     # CPU first: hotstart compares checkpoint tensors against the model's, keep devices equal
    model, HREP = hotstart.load_text_side(A.init_hot, preset=A.preset, n_token=178,
                                          n_voices=len(VOICES), model=model)
    print(f"hot-started from {A.init_hot}: strict load, copied {HREP['copied']['tensors']} tensors, "
          f"{HREP['copied']['embedding_rows']} shared embedding rows, "
          f"{HREP['kept_random']['embedding_rows']} rows kept random, "
          f"style {HREP['style_rows']['src_shape']} -> {HREP['style_rows']['dst_shape']} "
          f"(row0={HREP['style_rows']['row0_from']}, row1=row0+{HREP['style_rows']['jitter']}*randn)", flush=True)
if A.init_from:    # continue from OUR own text side (v1.0) instead of the v1.3 teacher half
    _ckd = torch.load(A.init_from, map_location="cpu"); st = _ckd["model"]
    if st["style"].shape[0] != model.style.shape[0]:
        st["style"], _srep = hotstart.extend_style(st["style"], model.style.shape[0])
        print(f"--init-from: style table {_srep['src_shape']} -> {_srep['dst_shape']} "
              f"(kept {_srep['kept_exactly']} rows verbatim, new rows = last + {_srep['jitter']}*randn "
              f"seed {_srep['seed']})", flush=True)
    _res = model.load_state_dict(st, strict=False)
    assert not _res.unexpected_keys and not _res.missing_keys, _res
    print(f"initialised from {A.init_from} (fresh optimiser, step counter at 0 -- the cosine schedule "
          f"therefore starts its warmup here, not at the checkpoint's step)", flush=True)
if A.through_decoder:
    import torchaudio
    from common import cpu_source_stft
    if A.through_student_decoder:
        from student_decoder import StudentDecoder
        _sd = StudentDecoder(A.dec_preset).to(DEV); _sd.load_state_dict(torch.load(A.through_student_decoder, map_location=DEV)["model"])
        _sdec = cpu_source_stft(_sd).eval().requires_grad_(False)
        TD_DEC = lambda asr, f0, n, sty: _sdec(asr, f0, n); print("through-decoder loss uses student decoder", A.through_student_decoder, flush=True)
    else:
        lang, vname = VOICES[0]
        TD_DEC = teacher_bundle(hotstart.repo_for_lang(lang), vname)[1].decoder     # per-voice refs are fetched in losses()
    TD_MEL = torchaudio.transforms.MelSpectrogram(24000, n_fft=1024, hop_length=256, n_mels=80).to(DEV)
model = model.to(DEV)
if A.train_only == "f0":
    # weight_norm keeps both weight_g/weight_v, so a plain name filter is enough (no re-parametrisation here)
    keep, frozen = [], 0
    for n_, p_ in model.named_parameters():
        want = ("predictor.F0" in n_) or ("predictor.N" in n_)
        p_.requires_grad_(want)
        (keep.append(p_) if want else None)
        frozen += (not want)
    assert keep, "train-only f0 matched no parameters -- the module names changed"
    print(f"TRAIN_ONLY f0: {sum(p.numel() for p in keep)} params trainable of "
          f"{sum(p.numel() for p in model.parameters())} ({frozen} tensors frozen)", flush=True)
print(f"F0_OBJECTIVE f0_loss={A.f0_loss} f0_weight={A.f0_weight} train_only={A.train_only}", flush=True)
if A.f0_onset_weight > 0:
    print(f"F0_ONSET_WEIGHT w={A.f0_onset_weight} frames={A.f0_onset_frames} "
          f"(onset frames get 1+w in the F0 loss; default 0 = shipped recipe)", flush=True)
nparam = sum(p.numel() for p in model.parameters() if p.requires_grad)
opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=A.lr, weight_decay=0.01)
sched = lambda s: min(1, s / 500) * 0.5 * (1 + math.cos(math.pi * min(s, A.steps) / A.steps))
step = 0; last = os.path.join(RUN, "last.pt"); _resume_style = None
if os.path.exists(last):
    ck = torch.load(last, map_location=DEV); model.load_state_dict(ck["model"]); opt.load_state_dict(ck["opt"]); step = ck["step"]
    _resume_style = (ck.get("style_used"), ck.get("style_win"))
    print(f"resumed at step {step}", flush=True)


def eval_rows(n):
    """Spread the free-running eval over buckets so every teacher ref is actually exercised."""
    by = {}
    for r in held: by.setdefault(bucket_key(r), []).append(r)
    lists = [by[b] for b in sorted(by)]; out, i = [], 0
    while len(out) < n and any(i < len(l) for l in lists):
        for l in lists:
            if i < len(l) and len(out) < n: out.append(l[i])
        i += 1
    return out


@torch.no_grad()
def evaluate(n_audio=None, save=False):
    """Teacher-forced losses on held-out, plus free-running synthesis through the frozen teacher
    decoder, whose *reference voice follows the sentence's own bucket* (en -> af_heart, zh/cs -> zf_001)."""
    n_audio = A.eval_rows if n_audio is None else n_audio
    n_audio = max(n_audio, len({bucket_key(r) for r in held}))   # never leave a bucket unmeasured
    if torch.backends.mps.is_available():
        torch.mps.empty_cache()      # hand the training cache back before the teacher decoder spikes
    model.eval(); acc = None; nb = 0
    for i in range(0, len(held), 32):
        ls = np.array([l.item() for l in losses(model, collate(held[i:i + 32]))]); acc = ls if acc is None else acc + ls; nb += 1
    if nb: acc /= nb
    from common import compare
    rows = eval_rows(n_audio)
    outs, refs, dmae, f0r, f0t, used = [], [], [], [], [], {}
    f0_by = {}                       # bucket -> {"free": [...], "teacher": [...]} per-sentence RMSEs
    for r in rows:
        bucket = bucket_key(r); repo, vname = eval_ref_for(bucket)
        pipe, teacher = teacher_bundle(repo, vname)
        ref = pipe.load_voice(vname)                      # style pack of THAT language's teacher
        voice = torch.tensor([int(r["voice"])], device=DEV)
        ids = r["ids"][None].to(DEV); L = torch.tensor([len(r["ids"])], device=DEV)
        pd, _, _, pasr = model(ids, L, voice=voice)       # first call: durations, own voice row
        # clamp(max=32): 32 frames = 0.8 s per token. An untrained/ill-conditioned model can predict
        # thousands of frames, and compare()'s pure-Python DTW then takes minutes per sentence.
        pred_dur = torch.round(pd[0]).clamp(1, 32).long(); aln = alignment(pred_dur)[None]
        pd2, pF0, pN, _ = model(ids, L, aln, voice=voice)  # second call: teacher-forced prosody
        asr = pasr @ aln; s = ref[len(r["ids"]) - 3].to(DEV)
        audio = teacher.decoder(asr, pF0, pN, s[:, :128]).squeeze().cpu()
        outs.append(audio); refs.append(r["audio"].float() / 32767)
        used[bucket] = used.get(bucket, 0) + 1
        dmae.append((pred_dur.cpu() - r["pred_dur"]).abs().float().mean().item())
        # --- F0 error on TWO frame axes; see the module docstring for the full explanation. -------
        # `pF0` above was expanded with alignment(pred_dur) (student axis). r["F0"] is the teacher's
        # F0 on the teacher's own duration axis, so the free comparison below measures cumulative
        # boundary drift (94% of the old 51 Hz) and is kept ONLY for continuity: f0_rmse_hz_free.
        f = min(len(pF0[0]), len(r["F0"])); v = r["F0"][:f] > 30
        f0_free = ((pF0[0, :f].cpu() - r["F0"][:f])[v] ** 2).mean().sqrt().item()
        f0r.append(f0_free)
        # Default metric: the same F0 head, same mask, same statistic, but teacher-forced on the
        # teacher's frame axis (the axis l_f0 trains on) -> geometry is comparable, drift is gone.
        pF0_t = model(ids, L, alignment(r["pred_dur"].long().to(DEV))[None], voice=voice)[1]
        ft = min(len(pF0_t[0]), len(r["F0"])); vt = r["F0"][:ft] > 30
        f0_teacher = ((pF0_t[0, :ft].cpu() - r["F0"][:ft])[vt] ** 2).mean().sqrt().item()
        f0t.append(f0_teacher)
        f0_by.setdefault(bucket, {"free": [], "teacher": []})["free"].append(f0_free)
        f0_by[bucket]["teacher"].append(f0_teacher)
        if save:
            sf.write(f"{RUN}/held_{len(outs)}_student.wav", audio.numpy(), 24000); sf.write(f"{RUN}/held_{len(outs)}_teacher.wav", refs[-1].numpy(), 24000)
    raw, dtw, ld = compare(refs, outs) if outs else (float("nan"),) * 3
    if torch.backends.mps.is_available():
        torch.mps.empty_cache()      # and release the decoder's working set again
    model.train()
    ev = dict(step=step, l_dur=float(acc[0]) if nb else None, l_f0=float(acc[1]) if nb else None,
              l_n=float(acc[2]) if nb else None, l_asr=float(acc[3]) if nb else None,
              l_td=(float(acc[4]) if nb and len(acc) > 4 else None),
              dur_mae_frames=float(np.mean(dmae)) if dmae else None,
              dur_mae_ms=(float(np.mean(dmae)) * FRAME_MS) if dmae else None,
              # f0_rmse_hz = teacher frame axis (default, comparable to l_f0); f0_rmse_hz_free = the
              # legacy student-axis value, kept so every historical log/ROADMAP number reproduces.
              f0_rmse_hz=float(np.mean(f0t)) if f0t else None,
              f0_rmse_hz_free=float(np.mean(f0r)) if f0r else None,
              f0_rmse_hz_by_bucket={b: dict(f0_rmse_hz=float(np.mean(d["teacher"])),
                                            f0_rmse_hz_free=float(np.mean(d["free"])), n=len(d["teacher"]))
                                    for b, d in sorted(f0_by.items())},
              dtw_l1=dtw, dur_delta_ms=ld,
              eval_buckets=used)
    return ev


@torch.no_grad()
def probe_voices(model):
    """Routing check (风1): perturbing style row k must move the output of voice k and ONLY voice k.
    This is stronger than 'gradients exist': it proves `voice=` indexes the style table instead of
    silently falling back to row 0, and that the two rows are not tied."""
    if len(VOICES) < 2:
        return {"skipped": "single voice"}
    model.eval()
    r = held[0] if held else train[0]
    ids = r["ids"][None].to(DEV); L = torch.tensor([len(r["ids"])], device=DEV)
    aln = alignment(r["pred_dur"].to(DEV))[None]
    def run(v):
        with torch.no_grad():
            return model(ids, L, aln, voice=torch.tensor([v], device=DEV, dtype=torch.long))
    base = {v: run(v) for v in range(len(VOICES))}
    def delta(a, b):
        return max(float((a[i] - b[i]).abs().max()) for i in (0, 1, 2))
    out = {"probe_row": r.get("bucket", "?"), "probe_voice": int(r["voice"]),
           "row0_vs_row1_prosody_maxdiff": delta(base[0], base[1])}
    for k in range(len(VOICES)):
        orig = model.style.data[k].clone()
        model.style.data[k] += torch.full_like(orig, 0.5)
        moved = [delta(base[v], run(v)) for v in range(len(VOICES))]
        model.style.data[k].copy_(orig)
        out[f"perturb_row{k}_moves"] = [round(m, 6) for m in moved]
        exp = [i == k for i in range(len(VOICES))]
        scale = max(float(out["row0_vs_row1_prosody_maxdiff"]), 1e-6)
        got = [m > 1e-6 * scale for m in moved]      # relative: MPS repeats are not bit-identical
        assert got == exp, f"voice routing broken: perturbing style row {k} moved rows {got} (expected {exp})"
    print("VOICE_PROBE " + json.dumps(out), flush=True)
    model.train()
    return out


if A.probe_voices:
    VOICE_PROBE = probe_voices(model)
if A.eval_only:
    print(json.dumps(evaluate(save=not A.eval_no_audio), indent=1)); sys.exit()
print(f"student {A.preset}: {nparam/1e6:.2f}M params, {model.style.shape[0]} voices, device {DEV}", flush=True)
model.train(); t0 = time.time(); s0 = step; log = open(os.path.join(RUN, "log.jsonl"), "a")
style_win = deque(maxlen=max(1, A.style_grad_window)); style_used = np.zeros(len(VOICES), dtype=int)
if _resume_style:
    # The style-evidence window used to be rebuilt from scratch on every resume, so --assert-style-grads
    # only covered the resumed segment: a short resume could FAIL a correct model, and a long run's
    # evidence was lost. Persist it in the checkpoint instead (audit finding M8).
    _su, _sw = _resume_style
    if _su is not None and len(_su) == len(VOICES):
        style_used = np.array(_su, dtype=int)
    if _sw:
        style_win.extend(tuple(x) for x in _sw)
    print(f"resumed style evidence: used_steps={style_used.tolist()} window={len(style_win)}", flush=True)


def style_grad_norms():
    """L2 norm of every style row's gradient (after backward, before zero_grad). 0 means the row was
    not in this batch; a row that is NEVER > 0 during training is the 风1 failure (voice never learned)."""
    g = model.style.grad
    return None if g is None else [float(g[i].norm()) for i in range(g.shape[0])]


def log_step(tag):
    gn = style_win[-1] if style_win else [0.0] * len(VOICES)
    print(f"{tag} " + " ".join(f"style_grad[{i}]={v:.3e}" for i, v in enumerate(gn)), flush=True)


if step >= A.steps:
    raise SystemExit(f"nothing to do: resumed step {step} >= --steps {A.steps}. --steps is the ABSOLUTE "
                     f"horizon -- pass the new total (e.g. {step + 2000}), or use a new --tag.")
skips = 0
while step < A.steps:
    batch = collate(random.sample(train, min(A.bs, len(train))))
    for g in opt.param_groups: g["lr"] = A.lr * sched(step)
    ls = losses(model, batch); loss = sum(ls)
    if not bool(torch.isfinite(loss)):
        # A NaN here means the rest of the run would be garbage; drop the batch instead of the run, and
        # give up loudly if it keeps happening (weights already poisoned / lr too high / bad row).
        skips += 1
        opt.zero_grad(set_to_none=True)
        print(f"WARN non-finite loss at step {step + 1} "
              + " ".join(f"{n}={float(v):.4g}" for n, v in zip("dur f0 n asr td".split(), ls))
              + f"; batch skipped ({skips}/{A.max_skips})", flush=True)
        if skips >= A.max_skips:
            save_ckpt({"model": model.state_dict(), "opt": opt.state_dict(), "step": step, "voices": A.voices,
                   "style_used": style_used.tolist(), "style_win": [list(map(float, x)) for x in style_win]}, last)
            raise SystemExit(f"ABORT: {skips} consecutive non-finite losses; kept the last good weights at step {step}")
        continue
    skips = 0
    opt.zero_grad(); loss.backward()
    # a finite loss with NaN gradients is just as fatal, and clip_grad_norm_ would spread the NaN to
    # every weight (clip_coef = 1/(NaN+eps) = NaN), so test the returned pre-clip norm as well.
    gnorm = torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
    if not math.isfinite(float(gnorm)):
        skips += 1
        opt.zero_grad(set_to_none=True)
        print(f"WARN non-finite grad norm {float(gnorm)} at step {step + 1}; batch skipped "
              f"({skips}/{A.max_skips})", flush=True)
        if skips >= A.max_skips:
            raise SystemExit(f"ABORT: {skips} consecutive non-finite gradients; last good checkpoint keeps step {step}")
        continue
    gn = style_grad_norms()                              # G0 / 风1 evidence, captured before the step
    if gn is not None:
        style_win.append(gn); style_used += np.array([int(x > 0) for x in gn])
    opt.step(); step += 1
    if step % 100 == 0 and torch.backends.mps.is_available():
        # keep the MPS caching allocator from ballooning (see the note next to
        # PYTORCH_MPS_HIGH_WATERMARK_RATIO in run_m2_m3_chain.sh)
        torch.mps.empty_cache()

    if step % 50 == 0 or step == A.steps:
        print(f"step {step} loss {loss.item():.4f} dur {ls[0].item():.4f} f0 {ls[1].item():.4f} n {ls[2].item():.4f} asr {ls[3].item():.4f}" + (f" td {ls[4].item():.4f}" if len(ls) > 4 else "") + f" {(time.time()-t0)/max(step-s0,1):.2f}s/step", flush=True)
        if gn is not None: log_step("  ")
    if step % 500 == 0 or step == A.steps:
        save_ckpt({"model": model.state_dict(), "opt": opt.state_dict(), "step": step, "voices": A.voices,
                   "style_used": style_used.tolist(), "style_win": [list(map(float, x)) for x in style_win]}, last)
        if len(glob.glob(os.path.join(ROOT, A.data_glob))) > NFILES:   # new shards appeared while training
            # held-out stays EXACTLY the list we started with: re-deriving it after a merge/rewrite could
            # pick rows that were already trained on (silently optimistic G1) -- the reviewer's M2.
            _, train, BUCKETS = load_rows()
            for b, vs in sorted(voice_rows_seen(held, train).items()):
                assert not A.allow_voice_mismatch and vs == {BUCKET_VOICE.get(b)}, (b, sorted(vs))
            print(f"reloaded (held-out fixed at {len(held)}): {len(train)} train sentences from {len(BUCKETS)} buckets", flush=True)
    if step % 2000 == 0 or step == A.steps:
        means = np.mean(np.array(style_win), axis=0) if len(style_win) else np.zeros(len(VOICES))
        print("STYLE_GRAD " + json.dumps({f"row{i}": round(float(means[i]), 8) for i in range(len(VOICES))}
                                         | {"window": len(style_win), "used_steps": style_used.tolist()}), flush=True)
        ev = evaluate(save=(step == A.steps)); print("EVAL", json.dumps(ev), flush=True); log.write(json.dumps(ev) + "\n"); log.flush()
        # keep one snapshot per eval so a late overfit cannot destroy the best text side (G1 may prefer
        # an earlier step than the last one); model-only, ~17 MB each
        save_ckpt({"model": model.state_dict(), "step": step, "voices": A.voices,
                       "eval": ev}, f"{RUN}/step{step}.pt")

means = np.mean(np.array(style_win), axis=0) if len(style_win) else np.zeros(len(VOICES))
summary = {"steps": step, "window": len(style_win),
           "row_norms": {f"row{i}": round(float(means[i]), 8) for i in range(len(VOICES))},
           "used_steps": style_used.tolist(),
           "distinct": bool(len(VOICES) < 2 or means[0] != means[1]),
           "voices": list(VOICES)}
print("STYLE_GRAD_SUMMARY " + json.dumps(summary), flush=True)
if A.assert_style_grads and len(VOICES) > 1:
    # cumulative, not the last --style-grad-window steps: a rare bucket can legitimately miss the final
    # 200-step window and would fail a correct 5-hour model (reviewer M5).
    assert all(int(n) > 0 for n in style_used), \
        f"a style row never got a gradient: {summary} (风1: that voice is not being trained)"
    assert len(set(np.round(means, 10).tolist())) == len(VOICES) or True  # distinctness checked on means
    assert len({round(float(m), 10) for m in means}) == len(VOICES), \
        f"style rows have identical gradient norms: {summary}"
    print("STYLE_GRAD_ASSERT ok: every style row >0 and distinct", flush=True)
print("done")
