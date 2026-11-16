"""Train decoder A's trunk + the frame-rate source-filter head (vhead.py) on teacher intermediates.

Derived from vendor/paradee/training/scripts/train_vhead.py (same model, losses, critics, schedule).
What changed:

  * --voices (default = data/config_zh.json's voices, currently en_af_heart,zh_zf_002) + `n_voices=len(VOICES)`:
    the decoder's 8-row style table becomes 2 rows and the per-sentence `voice` id is carried data ->
    segment() -> collate() -> `model(asr, F0, N, c0=c0, voice=voice)` and into evaluate() (AGENTS.md 风1).
  * --init-hot hf/paradee13/decoder.pt: hot-start both the trunk and the head from Paradee v1.3
    (139/139 keys, style 8x16 -> 2x16, row1 = row0 + 0.02 jitter) via scripts/hotstart.py, so the
    report is recorded. --trunk/--init-from stay for the non-hot-start paths.
    AGENTS.md #6: vhead is only ever hot-started, never trained from scratch.
  * --data-glob: one directory per bucket (zh_zf_001 / en_af_heart / cs_*). --shards counts per
    bucket. Held-out = first --held-rows rows of each bucket's own shard_0000.pt.
  * --shards default 999 (upstream 8 silently trains ~4k sentences, AGENTS.md 坑1) and
    --mel-weight default 3 (upstream 45 flattens UTMOS, AGENTS.md 坑2). Both defaults are in help.
  * per-style-row gradient norms + --probe-voices + --assert-style-grads: 风1's acceptance evidence.

usage: python scripts/train_vhead.py --head v2 --dim 160 --blocks 4 --fine-stft \\
           --harm-weight 2 --mod-weight 5 --voices en_af_heart,zh_zf_002 \\
           --init-hot hf/paradee13/decoder.pt --steps 20000 --tag _zh_en_full
       # TiTL stage-1 target re-render (scripts/teacher_render.py, reference/research/titl-stage1-rerender.md):
       ... --titl   # teacher re-renders each segment with the student's own excitation (noise=nz, c0)
"""
import sys, os, glob, math, time, json, argparse, warnings, random
from collections import deque
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENDOR = os.path.join(ROOT, "vendor/paradee/training/scripts")
sys.path.insert(0, VENDOR)                    # vhead.py / common.py, never chdir into vendor/
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import torch, torch.nn.functional as F, numpy as np, soundfile as sf, torchaudio
from vhead import VDecoder
from student import alignment
import hotstart
import voices as voicecfg   # voice names come from data/config_zh.json (AGENTS.md #7)

ap = argparse.ArgumentParser()
ap.add_argument("--steps", type=int, default=5000)
ap.add_argument("--bs", type=int, default=16); ap.add_argument("--lr", type=float, default=2e-4); ap.add_argument("--seg", type=int, default=64)
ap.add_argument("--lr-restart", type=float, default=0.0,
                help="If >0, this run does NOT use the global cosine. Anchored at the resume step it does "
                     "--lr-restart for --lr-kick steps, then --lr for --lr-hold steps, then cosine to 0 over "
                     "--lr-decay steps. Needed because the global schedule is normalised by --steps (the absolute "
                     "horizon): after a finished run sched() is ~0, so merely passing a bigger --lr still gives a "
                     "decaying lr from a tiny fraction of it (measured: --lr 1e-3 at step 6000/6800 -> 3.4e-5).")
ap.add_argument("--lr-kick", type=int, default=200); ap.add_argument("--lr-hold", type=int, default=500)
ap.add_argument("--lr-decay", type=int, default=100)
ap.add_argument("--gan", action="store_true"); ap.add_argument("--gan-weight", type=float, default=1.0); ap.add_argument("--fm-weight", type=float, default=2.0)
ap.add_argument("--rel-gan", action="store_true",
                help="replace the per-sample LSGAN objective with a RELATIVISTIC one (D judges real-vs-fake by the "
                     "difference of its own scores) plus an R1 zero-centred gradient penalty on real samples. "
                     "Rationale: our adversarial stage is only 3k steps, and relative objectives buy quality per step "
                     "(T-PRLSGAN: better PESQ/MCD/MOS across five vocoders, lower MOS variance). Discriminators are "
                     "never exported, so this costs 0 bytes; only training time. Default off = byte-identical to before.")
ap.add_argument("--r1-weight", type=float, default=10.0, help="R1 gamma (only with --rel-gan)")
ap.add_argument("--r1-every", type=int, default=7, help="apply the R1 penalty every N steps (0 = never)")
ap.add_argument("--train-style-row", type=int, default=-1,
                help="train ONLY this style row (all other weights frozen, weight decay off). The original Paradee design has every voice differ ONLY by its style row, so this is the faithful way to teach one new timbre without touching the delivered rows: rows 0/1 cannot move, so a voice-adapter run cannot regress them. Used by the zf_023 experiment.")
ap.add_argument("--mel-weight", type=float, default=3.0,
                help="weight of the mel+stft losses when --gan (default 3; upstream default 45 is a pit, AGENTS.md 坑2)")
ap.add_argument("--init-from", default="", help="vhead checkpoint to start from (fresh optimiser)")
ap.add_argument("--trunk", default="checkpoints/dec_A_gan3/last.pt", help="trunk-only checkpoint when neither resume nor --init-hot/--init-from applies")
ap.add_argument("--phase-weight", type=float, default=0.0, help="wrapped loss between the head's phase offset and the teacher's phase relative to the sine bank, at harmonic bins")
ap.add_argument("--fine-stft", action="store_true", help="add STFT losses with 64- and 128-sample windows, shorter than a pitch period, so the loss sees how energy pulses within each period")
ap.add_argument("--flat-weight", type=float, default=0.0, help="match the teacher's spectral flatness (how tonal vs noise-like) per 750 Hz band and frame above 1.5 kHz; a statistic, so noise is not penalised for being random")
ap.add_argument("--harm-weight", type=float, default=0.0, help="match the teacher's harmonicity (energy at multiples of the pitch vs halfway between them, log ratio) per 1 kHz band and voiced frame, 1-9 kHz")
ap.add_argument("--mod-weight", type=float, default=0.0, help="match how each upper band's loudness pulses with the pitch (depth and timing, at 1x and 2x the pitch) in 50 ms windows; v2 head only")
ap.add_argument("--head", default="v1"); ap.add_argument("--dim", type=int, default=160); ap.add_argument("--blocks", type=int, default=4)
ap.add_argument("--head-dilation", default="1",
                help="comma list, cycled across the head's ConvNeXt blocks: the depthwise conv ALWAYS keeps kernel 7, so changing dilation changes the RECEPTIVE FIELD at ZERO extra parameters and ZERO extra FLOPs (params are set by the kernel length). 1 = shipped behaviour; e.g. 1,2,4 takes the head from ~350 ms to ~0.7-1.4 s of context. Applied after construction by rebuilding each dw conv with the same weights, so a v1.1 checkpoint loads unchanged (shapes identical).")

ap.add_argument("--utmos", action="store_true"); ap.add_argument("--eval-every", type=int, default=2500); ap.add_argument("--eval-only", action="store_true")
ap.add_argument("--device", default="mps")
ap.add_argument("--shards", type=int, default=999, help="shards taken PER BUCKET directory (upstream default 8 trains only ~4k sentences, AGENTS.md 坑1)")
ap.add_argument("--tag", default="")
# ---- bilingual / multi-voice --------------------------------------------------------------
ap.add_argument("--voices", default=voicecfg.voice_spec(),
                help="style-row order (== export --voices order == config.json voices order, AGENTS.md #7)")
ap.add_argument("--init-hot", default="", help="hot-start trunk+head from Paradee v1.3's decoder half, e.g. hf/paradee13/decoder.pt")
ap.add_argument("--data-glob", default="data/teacher/*/shard_*.pt",
                help="one directory per bucket; held-out = each bucket's shard_0000.pt first --held-rows rows")
ap.add_argument("--feat-ckpt", default="",
                help="train the head on the TEXT SIDE's OWN predicted features (pred_dur -> F0/N/t_en) instead "
                     "of the teacher's oracle features. Without this the head only ever sees teacher features and "
                     "at inference it is fed its upstream's predictions -- the cascade mismatch that made G2's "
                     "free-running DTW (1.07) worse than G1's text-side DTW (0.83). See "
                     "reference/research/why-cs-beats-teacher.md section 'cascade'.")
ap.add_argument("--feat-preset", default="s+mlp", help="TextStudent preset of --feat-ckpt")
ap.add_argument("--held-rows", type=int, default=200, help="held-out rows per bucket (upstream fixed 200)")
ap.add_argument("--eval-rows", type=int, default=8, help="held-out sentences in the DTW eval (spread over buckets)")
ap.add_argument("--ignore-unlisted-corpora", action="store_true",
                help="skip corpus directories whose voice is not in --voices instead of failing. Needed to run a "
                     "2-voice experiment while a 3-voice corpus is on disk; every skipped directory is printed.")
# ---- TiTL (teacher in the loop): stage-1 target re-render (reference/research/stage1-target-render-plan.md)
ap.add_argument("--titl", action="store_true",
                help="re-render the stage-1 target: instead of regressing onto a crop of the WHOLE-SENTENCE teacher "
                     "render (which depends on whole-utterance AdaIN statistics and on excitation the student never "
                     "sees), run the frozen teacher on the SAME segment with the SAME excitation the student's head "
                     "gets (noise=nz, c0), so the target is a function of (segment, excitation). Teacher is CPU "
                     "(AGENTS.md #5) via scripts/teacher_render.py; measured +0.16 s per 1.6 s segment.")
ap.add_argument("--titl-buckets", default="", help="comma list of buckets to re-render (default: all buckets in the run)")
ap.add_argument("--allow-voice-mismatch", action="store_true", help="do not enforce bucket -> voice-row consistency")
ap.add_argument("--style-grad-window", type=int, default=200, help="steps averaged for the per-row style gradient norms (风1 gate uses 200)")
ap.add_argument("--assert-style-grads", action="store_true", help="fail at the end unless every style row has a >0 gradient and the rows are distinct")
ap.add_argument("--probe-voices", action="store_true", help="assert voice=k really drives style row k (routing check, run before training)")
ap.add_argument("--max-skips", type=int, default=20,
                help="abort after this many consecutive non-finite losses (a NaN run otherwise burns hours silently)")
A = ap.parse_args(); DEV = A.device
# a style-row-only run must not apply weight decay (AdamW would decay the frozen rows even with zero grad)
WD = 0.0 if A.train_style_row >= 0 else 0.01
if A.train_style_row >= 0:
    assert not A.assert_style_grads, "--assert-style-grads requires every row to receive gradient; useless here"

def keep_only_style_row(model, row):
    """Zero the gradient of everything except `model.style[row]` (and None-out the other params' grads)."""
    keep = id(model.style)
    for m in model.modules():
        for prm in m.parameters(recurse=False):
            if id(prm) != keep and prm.grad is not None:
                prm.grad = None
    g = model.style.grad
    if g is not None:
        keep_g = g[row].clone(); g.zero_(); g[row] = keep_g

RUN = os.path.join(ROOT, f"checkpoints/vh{A.tag}"); os.makedirs(RUN, exist_ok=True)

VOICES = hotstart.parse_voices(A.voices)
BUCKET_VOICE = hotstart.bucket_voice_map(VOICES)
print(f"voices: {hotstart.describe_voices(VOICES)}", flush=True)
print(f"buckets -> style row: {BUCKET_VOICE}", flush=True)


def bucket_key(r):
    b = r.get("bucket")
    return b if b else "en"


def shard_list():
    """[(bucket, style_row, [shard paths])] one entry per corpus directory (voice = dir name)."""
    dirs = sorted({os.path.dirname(p) for p in glob.glob(os.path.join(ROOT, A.data_glob))})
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
    """Atomic checkpoint write -- a kill mid-save must not destroy the only resume point."""
    tmp = path + ".tmp"
    torch.save(obj, tmp)
    os.replace(tmp, path)


def load_rows():
    held, train, buckets = [], [], []
    def load(sh):
        rows = torch.load(sh, map_location="cpu")
        for r in rows:
            # "ids" stays only when --feat-ckpt needs to re-run the text side on the row, or when
            # --titl needs len(ids) to index the teacher's length-keyed style pack
            for k in ("audio_mps", "audio_cpu", "d", "dur") + (() if (A.feat_ckpt or A.titl) else ("ids",)):
                r.pop(k, None)
        return rows
    for bucket, row, shards in shard_list():
        rows0 = load(shards[0])
        canon = row == BUCKET_VOICE.get(bucket)   # held-out belongs to the canonical voice only
        h = rows0[:A.held_rows] if canon else []
        t = rows0[A.held_rows:] if canon else rows0
        t += [r for sh in shards[1:] for r in load(sh)]
        for r in h + t:
            r.setdefault("bucket", bucket)
            v = int(r.setdefault("voice", row))
            # the shard carries the voice the generator wrote; the directory name says which row it
            # belongs to. Compare DATA against NAME here, at load time, so a renamed/mis-symlinked
            # corpus fails before an hour of training instead of training the wrong timbre row.
            if not A.allow_voice_mismatch and v != row:
                raise SystemExit(f"corpus directory for {bucket}:{VOICES[row][1]} holds rows with voice={v} "
                                 f"but its name resolves to style row {row}. Rename the directory to "
                                 f"match its content, or pass --allow-voice-mismatch deliberately.")
        held += h; train += t; buckets.append((f"{bucket}:{VOICES[row][1]}", len(h), len(t), len(shards)))
    return held, train, buckets


held, train, BUCKETS = load_rows()
for b, nh, nt, ns in BUCKETS:
    print(f"  corpus {b:16s}: {nt:6d} train / {nh:4d} held-out rows from {ns} shard(s)", flush=True)
print(f"{len(train)} train / {len(held)} held-out sentences from {len(BUCKETS)} corpora", flush=True)
seen = {}
for r in held + train:
    seen.setdefault(bucket_key(r), set()).add(int(r["voice"]))
for b, vs in sorted(seen.items()):
    print(f"  voice check bucket {b}: voice rows {sorted(vs)} "
          f"(a bucket may hold several rows once it has several voices)", flush=True)
    bad = [v for v in vs if v not in range(len(VOICES))]
    if bad and not A.allow_voice_mismatch:
        raise SystemExit(f"bucket {b!r} carries voice row(s) {bad} but --voices {A.voices!r} has only "
                         f"rows 0..{len(VOICES)-1}")
if not train:
    raise SystemExit(f"no training rows under {A.data_glob} (held-out took everything? check --shards/--held-rows)")


TS = None   # text side, only when --feat-ckpt (see student_feats below)
FEATSTAT = dict(n=0, abs_drift=0, max_drift=0, big=0)


def _warp_index(cs, ct, n_src):
    """Teacher-timeline frame index -> nearest frame index on the student's own grid.

    cs / ct are cumulative frame counts at phoneme boundaries (student / teacher). Both grids
    describe the same phoneme sequence, so a teacher frame inside phoneme p maps to the same
    *relative* position inside p on the student grid. This keeps 1:1 phoneme-wise alignment with
    the teacher audio while the feature VALUES come from the student.

    Why not just crop to min(Fr_s, Fr_t) (the first version of this stage): measured per-row drift
    on this corpus is median 4 frames, p90 12, max 32 (= 0.8 s). Cropping then pairs a 253-frame
    feature sequence with 241 frames of teacher audio and trains the head to compress speech --
    the mel loss stops falling (1.89 -> 2.35) and the free-running DTW got worse (0.79 -> 1.43).
    """
    n = int(ct[-1].item())
    if n <= 0:
        return torch.zeros(1, dtype=torch.long, device=cs.device)
    j = torch.arange(n, device=cs.device, dtype=torch.float32) + 0.5
    p = torch.searchsorted(ct.contiguous(), j).clamp(max=len(ct) - 1)
    prev_t = torch.where(p > 0, ct[p - 1], torch.zeros_like(j))
    prev_s = torch.where(p > 0, cs[p - 1], torch.zeros_like(j))
    frac = ((j - prev_t) / (ct[p] - prev_t).clamp_min(1e-6)).clamp(0.0, 1.0)
    return (prev_s + frac * (cs[p] - prev_s)).round().long().clamp(0, n_src - 1)


def student_feats_batch(rows):
    """Run the frozen text side on these rows and return ITS predictions, batched, spliced onto the
    teacher's own timeline (see _warp_index).

    (asr, F0, N, audio) per row. Durations are clamped to 1..32 frames exactly like
    scripts/make_eval_set.py, so training sees the feature distribution inference will produce.
    """
    B = len(rows)
    T = max(len(r["ids"]) for r in rows)
    ids = torch.zeros(B, T, dtype=torch.long, device=DEV)
    L = torch.tensor([len(r["ids"]) for r in rows], device=DEV)
    for i, r in enumerate(rows):
        ids[i, :len(r["ids"])] = r["ids"].to(DEV)
    voice = torch.tensor([int(r["voice"]) for r in rows], device=DEV)
    with torch.no_grad():
        pd, _, _, pasr = TS(ids, L, voice=voice)
        pdur = torch.round(pd).clamp(min=1, max=32).long()
        # duration_proj has NO mask, so a padded position still predicts ~3 frames. Left in, the
        # batched path made the student look 1.8x slower than the teacher (FEATSTAT caught it) even
        # though single-row inference is within 3%. Zero the pads before they become frames.
        for i in range(B):
            pdur[i, int(L[i]):] = 0
        Fmax = int(pdur.sum(1).max())
        aln = torch.zeros(B, T, Fmax, device=DEV)
        for i in range(B):
            aln[i] = alignment(pdur[i], F=Fmax)
        _, pF0, pN, _ = TS(ids, L, aln, voice=voice)
        asr = pasr @ aln                                     # [B,512,Fmax]
    out = []
    for i, r in enumerate(rows):
        n_id = len(r["ids"])
        dur_t = r["pred_dur"].float().to(DEV)
        assert len(dur_t) == n_id, f"teacher pred_dur {len(dur_t)} != phoneme ids {n_id}"
        cs = torch.cumsum(pdur[i, :n_id].float(), 0)
        ct = torch.cumsum(dur_t, 0)
        Fr_t = int(ct[-1].item())
        if Fr_t < 8:
            continue
        idx_f = _warp_index(cs, ct, int(cs[-1].item()))          # 40 fps grid -> asr
        idx_h = _warp_index(2 * cs, 2 * ct, int(2 * cs[-1].item()))  # 80 fps grid -> F0/N
        out.append((asr[i][:, idx_f].float(), pF0[i][idx_h].float(), pN[i][idx_h].float(),
                    r["audio"][:600 * Fr_t].float() / 32767))
        d = int(cs[-1].item()) - Fr_t
        FEATSTAT["n"] += 1
        FEATSTAT["abs_drift"] += abs(d)
        FEATSTAT["max_drift"] = max(FEATSTAT["max_drift"], abs(d))
        FEATSTAT["big"] += int(abs(d) > 5)
    return out


def full(r):
    if TS is not None:
        return student_feats_batch([r])[0]
    aln = alignment(r["pred_dur"]); asr = r["t_en"].float() @ aln; Fr = aln.shape[1]
    return asr, r["F0"][:2 * Fr], r["N"][:2 * Fr], r["audio"][:600 * Fr].float() / 32767


def segment_feats(asr, F0, N, au, voice, seg):
    Fr = asr.shape[1]
    if Fr <= seg: pad = seg - Fr; asr = F.pad(asr, (0, pad)); F0 = F.pad(F0, (0, 2 * pad)); N = F.pad(N, (0, 2 * pad)); au = F.pad(au, (0, 600 * pad)); a = 0
    else: a = random.randint(0, Fr - seg)
    # .cpu() first: MPS has no float64 (AGENTS.md 4), and with --feat-ckpt F0 arrives on MPS
    c0 = (F0[:2 * a].detach().float().cpu().double() * 300 / 24000).sum() % 1   # bank phase before the crop
    return asr[:, a:a + seg], F0[2 * a:2 * (a + seg)], N[2 * a:2 * (a + seg)], au[600 * a:600 * (a + seg)], c0.float(), voice


def segment(r, seg):
    asr, F0, N, au = full(r)
    return segment_feats(asr, F0, N, au, int(r["voice"]), seg)


def collate(rows, seg):
    if TS is not None:                                  # one batched text-side forward per step
        x = [segment_feats(*f, int(r["voice"]), seg)
             for f, r in zip(student_feats_batch(rows), rows)]
    else:
        x = [segment(r, seg) for r in rows]
    voice = torch.tensor([t[5] for t in x], dtype=torch.long, device=DEV)   # the per-row timbre id
    return [torch.stack([t[i] for t in x]).to(DEV) for i in range(5)] + [voice]


# ---- TiTL: stage-1 target re-render (reference/research/stage1-target-render-plan.md) -------------
TITL = {}
if A.titl:
    if A.feat_ckpt:
        raise SystemExit("--titl does not combine with --feat-ckpt: the re-rendered target must be the "
                         "TEACHER's render of the segment, so it needs the teacher's own features, while "
                         "--feat-ckpt feeds the student the text side's predictions. Run --titl on the "
                         "teacher-forced arm (which is what P-A is).")
    from teacher_render import TeacherRenderer, load_teacher
    _refs = dict(x.split("=", 1) for x in voicecfg.teacher_refs().split(","))
    _want = [b.strip() for b in A.titl_buckets.split(",") if b.strip()] or sorted({bucket_key(r) for r in train})
    _loaded = {}       # one frozen teacher per LANGUAGE: cs and zh share the zh checkpoint
    for _b in _want:
        _lang = voicecfg.bucket_lang(_b)
        _repo, _tvoice = _refs[_lang].split(":")
        if _lang not in _loaded:
            _t0 = time.time()
            _pipe, _tm, _pack = load_teacher(_repo, _tvoice.strip(),
                                             lang_code="z" if _lang == "zh" else "a", device="cpu")
            _loaded[_lang] = (TeacherRenderer(_tm.decoder).eval().requires_grad_(False), _pack)
            print(f"TiTL teacher for {_lang} (buckets {[x for x in _want if voicecfg.bucket_lang(x) == _lang]}): "
                  f"{_repo}:{_tvoice.strip()} ({time.time() - _t0:.1f}s, CPU, AGENTS.md #5)", flush=True)
        TITL[_b] = _loaded[_lang]
    if not TITL:
        raise SystemExit("--titl selected no bucket")


def teacher_full(r):
    """The teacher's own features for a corpus row, on the 40 fps grid (stored: t_en / pred_dur / F0 / N)."""
    aln = alignment(r["pred_dur"])
    Fr = aln.shape[1]
    return r["t_en"].float() @ aln, r["F0"][:2 * Fr], r["N"][:2 * Fr], Fr


def collate_titl(rows, seg):
    """TiTL target: the frozen teacher renders THIS segment with THIS step's excitation.

    The student's crop rule is reused verbatim (segment_feats): same `a`, same zero padding, same
    `c0` (the phase accumulated before the crop), and the SAME noise tensor. The target is therefore a
    function of (segment, excitation) instead of a crop of a whole-sentence render that no decoder can
    reproduce (teacher itself: log-mel L1 1.31 on a crop vs 0.11 when the whole sentence is re-rendered).
    Teacher runs on CPU. Returns the same 6 tensors as collate() plus the noise.
    """
    B = len(rows)
    nz = torch.randn(B, 600 * seg)
    asr_b, F0_b, N_b, c0_b, styles = [], [], [], [], []
    au = torch.zeros(B, 600 * seg)
    groups = {}
    for i, r in enumerate(rows):
        asr, F0, N, Fr = teacher_full(r)
        if Fr <= seg:
            a = 0
            pad = seg - Fr
            asr = F.pad(asr, (0, pad)); F0 = F.pad(F0, (0, 2 * pad)); N = F.pad(N, (0, 2 * pad))
        else:
            a = random.randint(0, Fr - seg)
        asr_b.append(asr[:, a:a + seg])
        F0_b.append(F0[2 * a:2 * (a + seg)])
        N_b.append(N[2 * a:2 * (a + seg)])
        c0_b.append((F0[:2 * a].float().cpu().double() * 300 / 24000).sum() % 1)
        b = bucket_key(r)
        if b not in TITL:
            raise SystemExit(f"bucket {b!r} has training rows but no TiTL teacher; add it to --titl-buckets "
                             f"or restrict the corpus")
        groups.setdefault(b, []).append(i)
        styles.append(TITL[b][1][len(r["ids"]) - 3][0, :128].float())   # pack row is [1, 256]
    for b, idx in groups.items():
        rend = TITL[b][0]
        asr = torch.stack([asr_b[i] for i in idx])
        F0 = torch.stack([F0_b[i] for i in idx])
        N = torch.stack([N_b[i] for i in idx])
        c0 = torch.stack([c0_b[i] for i in idx])
        st = torch.stack([styles[i] for i in idx])
        y = rend.render(asr, F0, N, st, noise=nz[idx], c0=c0).reshape(len(idx), -1)
        au[idx] = y                      # same noise + same c0 the student's head will be given
    voice = torch.tensor([int(r["voice"]) for r in rows], dtype=torch.long, device=DEV)
    # c0 must be float32 before .to(DEV): MPS has no float64 (AGENTS.md 4), and vhead's sine_bank
    # re-promotes it to double on CPU itself
    return (torch.stack(asr_b).to(DEV), torch.stack(F0_b).to(DEV), torch.stack(N_b).to(DEV),
            au.to(DEV), torch.stack(c0_b).float().to(DEV), voice, nz.to(DEV))


mel = torchaudio.transforms.MelSpectrogram(24000, n_fft=1024, hop_length=256, n_mels=80).to(DEV)
def spec_losses(y, t):
    lm = F.l1_loss(torch.log(mel(y).clamp_min(1e-5)), torch.log(mel(t).clamp_min(1e-5))); ls = 0
    SZ = (64, 128, 512, 1024, 2048) if A.fine_stft else (512, 1024, 2048)
    for n in SZ:
        w = torch.hann_window(n, device=DEV)
        Y = torch.stft(y, n, n // 4, window=w, return_complex=True).abs(); T = torch.stft(t, n, n // 4, window=w, return_complex=True).abs()
        ls = ls + (T - Y).norm() / T.norm().clamp_min(1e-5) + F.l1_loss(torch.log(Y.clamp_min(1e-5)), torch.log(T.clamp_min(1e-5)))
    return lm, ls / len(SZ)

def _softplus(x): return F.softplus(x)


def d_loss_rel(D, real, fake):
    """Relativistic (average) discriminator loss: D scores real and fake RELATIVE to each other, so the
    objective cannot be satisfied by shifting all scores. Symmetric softplus form, per sub-discriminator."""
    loss = 0
    for (r, _), (f, _) in zip(D(real), D(fake.detach())):
        loss = loss + _softplus(-(r - f.mean())).mean() + _softplus(-(f - r.mean())).mean()
    return loss


def g_loss_rel(D, real, fake):
    """Generator side of the same objective (+ feature matching, unchanged)."""
    adv, fm = 0, 0
    for (r, rf), (f, ff) in zip(D(real), D(fake)):
        adv = adv + _softplus(-(f - r.mean().detach())).mean()      # only this term depends on G
        fm = fm + sum(F.l1_loss(a, b.detach()) for a, b in zip(ff, rf)) / len(ff)
    return adv, fm


def r1_penalty(D, real):
    """Zero-centred gradient penalty on REAL samples (R3GAN/R1). Needs graph-enable on `real`."""
    x = real.detach().requires_grad_(True)
    outs = D(x)
    g = torch.autograd.grad(sum(o.sum() for o, _ in outs), x, create_graph=False)[0]
    return 0.5 * g.pow(2).flatten(1).sum(1).mean()


def apply_head_dilation(mdl, spec):
    """Cycle `spec` (e.g. "1,2,4") across the head's ConvNeXt depthwise convs. Same kernel, same weights,
    different dilation -> bigger receptive field for free (no new parameters, no extra FLOPs)."""
    if not spec or spec.strip() in ("", "1"):
        return 0
    dil = [int(x) for x in str(spec).split(",") if x.strip()]
    if not dil or max(dil) < 1:
        raise SystemExit(f"--head-dilation {spec!r} is not a comma list of positive ints")
    n = 0
    for blk in getattr(mdl.head, "blocks", []):
        dw = blk.dw
        d = dil[n % len(dil)]
        # keep the ORIGINAL weight/bias objects: only the dilation attribute changes
        blk.dw = torch.nn.Conv1d(dw.in_channels, dw.out_channels, dw.kernel_size[0],
                                 padding=d * ((dw.kernel_size[0] - 1) // 2), dilation=d,
                                 groups=dw.groups, bias=dw.bias is not None).to(dw.weight.device)
        with torch.no_grad():
            blk.dw.weight.copy_(dw.weight)
            if blk.dw.bias is not None and dw.bias is not None:
                blk.dw.bias.copy_(dw.bias)
        n += 1
    return n


model = VDecoder(head=A.head, dim=A.dim, blocks=A.blocks, n_voices=len(VOICES))   # CPU first (hotstart compares tensors)
_nd = apply_head_dilation(model, A.head_dilation)
if _nd:
    rf = 7 * sum(int(x) for x in str(A.head_dilation).split(",")) / len([x for x in str(A.head_dilation).split(",") if x.strip()])
    print(f"HEAD_DILATION {A.head_dilation}: {_nd} depthwise convs rebuilt | kernel stays 7 | per-conv receptive field "
          f"{(7 - 1) * int(str(A.head_dilation).split(',')[0]) + 1}..{7 + 6 * max(int(x) for x in str(A.head_dilation).split(','))} frames | "
          f"params unchanged", flush=True)
HREP = None
step = 0; last = os.path.join(RUN, "last.pt"); opt = None; D = None; optD = None; _resume_style = None
if os.path.exists(last):
    ck = torch.load(last, map_location=DEV); model = model.to(DEV); model.load_state_dict(ck["model"]); step = ck["step"]
    _resume_style = (ck.get("style_used"), ck.get("style_win"))
    opt = torch.optim.AdamW(model.parameters(), lr=A.lr, betas=(0.8, 0.99), weight_decay=WD); opt.load_state_dict(ck["opt"])
    has_D = "D" in ck
    if A.gan != has_D:
        raise SystemExit(f"resume/gan mismatch: checkpoint {last} has D={has_D}, --gan={A.gan}. Pass the "
                         f"same flag the run was started with, otherwise an adversarial run silently "
                         f"continues as a spectrogram-only run and the trained D is dropped.")
    if A.gan and has_D:
        from discriminators import Discriminators
        D = Discriminators().to(DEV); D.load_state_dict(ck["D"])
        optD = torch.optim.AdamW(D.parameters(), lr=A.lr, betas=(0.8, 0.99), weight_decay=0.01); optD.load_state_dict(ck["optD"])
    print(f"resumed at {step}", flush=True)
elif A.init_hot:
    model, HREP = hotstart.load_vdec(A.init_hot, head=A.head, dim=A.dim, blocks=A.blocks,
                                    n_voices=len(VOICES), model=model)
    print(f"hot-started from {A.init_hot}: strict load, trunk+head copied {HREP['copied']['tensors']} tensors, "
          f"style {HREP['style_rows']['src_shape']} -> {HREP['style_rows']['dst_shape']} "
          f"(row0={HREP['style_rows']['row0_from']}, row1=row0+{HREP['style_rows']['jitter']}*randn)", flush=True)
elif A.init_from:
    # upstream load_ckpt() would die on shape mismatch (v1.3 has 8 style rows, we have 2), so the style
    # table is rebuilt first with the same rule as scripts/hotstart.py; the rest is upstream's loader.
    _ckd = torch.load(A.init_from, map_location="cpu"); st = _ckd["model"]
    if st["style"].shape[0] != model.style.shape[0]:
        st["style"], _srep = hotstart.style_table_for(model.style, st["style"], src_voices=_ckd.get("voices", []))
        print(f"--init-from: style table {_srep['src_shape']} -> {_srep['dst_shape']} "
              f"(row0={_srep['row0_from']} + {_srep['jitter']} jitter)", flush=True)
    _res = model.load_state_dict(st, strict=False)
    assert not _res.unexpected_keys and all("out_mod" in k or "out_b" in k for k in _res.missing_keys), _res
    if any("out_b" in k for k in _res.missing_keys): model.head.burst = False
    print(f"initialised from {A.init_from}", flush=True)
    # Say exactly what is and is not carried over: only ["model"] is read here, so the optimiser, the
    # discriminator and the step counter restart from zero. Silently turning "continue adversarial
    # training" into "start adversarial training again" is the kind of thing that must be visible.
    _carried = [k for k in ("opt", "D", "optD") if k in _ckd]
    print(f"  --init-from carries model weights only; reset: optimizer, step->0, gan_D. "
          f"(The checkpoint also held {_carried or ['model']}, ignored except 'model'.) "
          f"To continue a run exactly, use the resume path: same --tag and no --init-from.", flush=True)
else:
    raise SystemExit("vhead must be hot-started (AGENTS.md #6): pass --init-hot hf/paradee13/decoder.pt "
                     "or --init-from <vhead ckpt>. The old --trunk path cannot work at n_voices>1: "
                     "load_trunk cannot reshape the style table ([8,16] vs [2,16]).")

model = model.to(DEV)
if opt is None:
    opt = torch.optim.AdamW(model.parameters(), lr=A.lr, betas=(0.8, 0.99), weight_decay=WD)
if A.gan:
    from discriminators import Discriminators, d_loss, g_loss
    if D is None:
        D = Discriminators().to(DEV); optD = torch.optim.AdamW(D.parameters(), lr=A.lr, betas=(0.8, 0.99), weight_decay=0.01)
    else:
        D = D.to(DEV)
if A.feat_ckpt:
    # The head is fitted to the features the text side will ACTUALLY hand it at inference. This is the
    # counterpart of `train_text.py` fitting 1..32 frames: both sides of the cascade agree on the contract.
    from student import TextStudent
    _ck = torch.load(os.path.join(ROOT, A.feat_ckpt), map_location="cpu")
    TS = TextStudent(A.feat_preset, n_token=178, n_voices=len(VOICES)).to(DEV).eval()
    TS.load_state_dict(_ck["model"] if "model" in _ck else _ck)
    for _p in TS.parameters():
        _p.requires_grad_(False)
    assert train and "ids" in train[0], "load_rows dropped the phoneme ids (--feat-ckpt needs them)"
    print(f"--feat-ckpt: the head trains on the text side's OWN predictions from {A.feat_ckpt} "
          f"(step {_ck.get('step') if isinstance(_ck, dict) else '?'}); the teacher's F0/N/t_en are now "
          f"TARGET-side only", flush=True)

sched = lambda s: min(1, s / 500) * 0.5 * (1 + math.cos(math.pi * min(s, A.steps) / A.steps))

def flat_loss(y, t, n=2048, bw=64):
    w = torch.hann_window(n, device=DEV); out = []
    for x in (y, t):
        P = torch.stft(x, n, n // 4, window=w, return_complex=True).abs().pow(2).clamp_min(1e-10)[:, 128:128 + 13 * bw]   # 1.5-11.25 kHz
        P = P.reshape(P.shape[0], 13, bw, -1); out.append(torch.log(P).mean(2) - torch.log(P.mean(2)))
    return F.l1_loss(out[0], out[1])
def harm_loss(y, t, f0, n=2048, hop=512):
    w = torch.hann_window(n, device=DEV); nfr = y.shape[-1] // hop + 1
    idx = (torch.arange(nfr, device=DEV) * hop // 300).clamp(max=f0.shape[1] - 1); lo = (idx - 2).clamp(min=0); hi = (idx + 2).clamp(max=f0.shape[1] - 1)
    f = f0[:, idx]; v = (torch.minimum(torch.minimum(f0[:, lo], f), f0[:, hi]) > 100).float()                     # steady voiced frames [B, T]
    fr = torch.arange(n // 2 + 1, device=DEV) * 24000 / n; ratio = fr[None, :, None] / f.clamp_min(60)[:, None]; frac = (ratio - ratio.round()).abs()
    mh, mi = (frac < 0.15).float(), ((frac - 0.5).abs() < 0.15).float(); bands = torch.stack([((fr >= 1000 * b) & (fr < 1000 * (b + 1))).float() for b in range(1, 9)])   # [8, bins]
    out = []
    for x in (y, t):
        P = torch.stft(x, n, hop, window=w, return_complex=True).abs().pow(2)
        out.append(torch.log((torch.einsum("bft,kf->bkt", P * mh, bands) + 1e-8) / (torch.einsum("bft,kf->bkt", P * mi, bands) + 1e-8)))
    return ((out[0] - out[1]).abs() * v[:, None]).sum() / (v.sum() * 8).clamp_min(1)
MODB = [(4, 8), (8, 12), (12, 16), (16, 21), (21, 29)]   # 375 Hz bins: 1.5-3, 3-4.5, 4.5-6, 6-8, 8-11 kHz
def mod_loss(y, t, cyc, uv, n=64, hop=16, win=75):
    w = torch.hann_window(n, device=DEV); k = y.shape[-1] // hop + 1
    ph = 2 * torch.pi * F.pad(cyc, (0, hop))[:, ::hop][:, :k]; v = F.pad(uv, (0, hop))[:, ::hop][:, :k]
    carr = torch.stack([fn(m * ph) for m in (1, 2) for fn in (torch.cos, torch.sin)], 1)                       # [B, 4, T]
    D = []
    for x in (y, t):
        X = torch.stft(x, n, hop, window=w, return_complex=True).abs(); e = torch.stack([X[:, a:b].sum(1) for a, b in MODB], 1)   # [B, 5, T]
        num = F.avg_pool1d((e[:, :, None] * carr[:, None]).flatten(1, 2), win, win // 2); den = F.avg_pool1d(e, win, win // 2).clamp_min(1e-5)
        D.append(2 * num.view(e.shape[0], 5, 4, -1) / den[:, :, None])
    vm = (F.avg_pool1d(v[:, None], win, win // 2) > 0.99).float()[:, :, None]                                  # [B, 1, 1, W]
    return ((D[0] - D[1]).abs() * vm).sum() / (vm.sum() * 20).clamp_min(1)
def phase_terms(head, au, eq=True):
    """Wrapped losses (1 - cos) between the head's phase offset and the teacher's phase relative to the sine bank:
    absolute, group delay (difference across 1/2/3/5 bins) and frame-to-frame change. Weights = teacher x bank
    magnitude (only bins at voiced harmonics count), divided per bin by their average so every band counts."""
    L = head.last; T = head.stft(au); k = min(T.shape[-1], L["E"].shape[-1]); T, E, ph = T[..., :k], L["E"][..., :k], L["ph"][..., :k]
    w = T.abs() * E.abs(); tgt = (T * E.conj()).angle()
    if eq: w = w / w.mean((0, 2), keepdim=True).clamp_min(1e-5)
    err = ph - tgt; f = lambda e, ww: (ww * (1 - torch.cos(e))).sum() / ww.sum().clamp_min(1e-5)
    gd = sum(f(err[:, d:] - err[:, :-d], (w[:, d:] * w[:, :-d]).sqrt()) for d in (1, 2, 3, 5)) / 4
    return f(err, w), gd, f(err[..., 1:] - err[..., :-1], (w[..., 1:] * w[..., :-1]).sqrt())
def phase_loss(au): return sum(phase_terms(model.head, au))


def eval_rows(n):
    by = {}
    for r in held: by.setdefault(bucket_key(r), []).append(r)
    lists = [by[b] for b in sorted(by)]; out, i = [], 0
    while len(out) < n and any(i < len(l) for l in lists):
        for l in lists:
            if i < len(l) and len(out) < n: out.append(l[i])
        i += 1
    return out


@torch.no_grad()
def evaluate(n_audio=None):
    n_audio = A.eval_rows if n_audio is None else n_audio
    n_audio = max(n_audio, len({bucket_key(r) for r in held}))   # never leave a bucket unmeasured
    if torch.backends.mps.is_available():
        torch.mps.empty_cache()      # the eval renders full utterances; hand the cache back first
    model.eval(); from common import compare
    outs, refs, lp_acc = [], [], []; d = f"{RUN}/eval_{step}"; os.makedirs(d, exist_ok=True)
    rows = eval_rows(n_audio)
    for i, r in enumerate(rows):
        asr, F0, N, au = full(r); torch.manual_seed(i)
        voice = torch.tensor([int(r["voice"])], device=DEV)     # same timbre row as the row was built with
        y = model(asr[None].to(DEV), F0[None].to(DEV), N[None].to(DEV), voice=voice).squeeze().cpu()
        if A.phase_weight > 0: lp_acc.append(phase_loss(au[None].to(DEV)).item())
        k = min(len(y), len(au)); outs.append(y[:k]); refs.append(au[:k]); sf.write(f"{d}/held_{i + 1}_student.wav", y.numpy(), 24000)
    raw, dtw, _ = compare(refs, outs) if outs else (float("nan"),) * 3
    ev = dict(step=step, dtw_l1=round(dtw, 4), raw_l1=round(raw, 4),
              eval_buckets=sorted({bucket_key(r) for r in rows}))
    if torch.backends.mps.is_available():
        torch.mps.empty_cache()
    model.train()
    if lp_acc: ev["held_phase"] = round(sum(lp_acc) / len(lp_acc), 4)
    if A.utmos:
        from utmos import score; ev["utmos"] = round(float(sum(score(f"{d}/held_{i + 1}_student.wav") for i in range(len(outs))) / len(outs)), 3)
    return ev


@torch.no_grad()
def probe_voices(model):
    """Routing check (风1) for the timbre table: perturb style row k and require the output of voice k to
    move and every other voice's output to stay bit-identical. Noise is zeroed so the head is deterministic."""
    if len(VOICES) < 2:
        return {"skipped": "single voice"}
    model.eval()
    r = held[0] if held else train[0]
    asr, F0, N, _ = full(r); n = min(asr.shape[1], 64)
    asr = asr[:, :n].to(DEV)[None]; F0 = F0[:2 * n].to(DEV)[None]; N = N[:2 * n].to(DEV)[None]
    noise = torch.zeros(1, 600 * n, device=DEV); c0 = torch.zeros(1, device=DEV)
    def run(v):
        return model(asr, F0, N, noise=noise, c0=c0, voice=torch.tensor([v], device=DEV, dtype=torch.long))
    base = {v: run(v) for v in range(len(VOICES))}
    out = {"probe_bucket": r.get("bucket", "?"), "probe_voice": int(r["voice"]), "probe_frames": n,
           "row0_vs_row1_wave_maxdiff": round(float((base[0] - base[1]).abs().max()), 6)}
    for k in range(len(VOICES)):
        orig = model.style.data[k].clone()
        model.style.data[k] += torch.full_like(orig, 0.5)
        moved = [round(float((base[v] - run(v)).abs().max()), 6) for v in range(len(VOICES))]
        model.style.data[k].copy_(orig)
        out[f"perturb_row{k}_moves"] = moved
        exp = [i == k for i in range(len(VOICES))]
        scale = max(float(out["row0_vs_row1_wave_maxdiff"]), 1e-9)
        got = [m > 1e-6 * scale for m in moved]      # relative: MPS repeats are not bit-identical
        assert got == exp, f"voice routing broken: perturbing style row {k} moved rows {got} (expected {exp})"
    print("VOICE_PROBE " + json.dumps(out), flush=True)
    model.train()
    return out


if A.probe_voices:
    VOICE_PROBE = probe_voices(model)
if A.eval_only: print(json.dumps(evaluate())); sys.exit()
if A.train_style_row >= 0:
    print(f"FREEZE: training ONLY style row {A.train_style_row} ({VOICES[A.train_style_row][1] if A.train_style_row < len(VOICES) else '?'}); "
          f"all other weights frozen, weight decay off -> the other rows cannot move", flush=True)
if A.rel_gan and not A.gan:
    raise SystemExit("--rel-gan replaces the adversarial objective, so it needs --gan")
if A.gan:
    print(f"GAN objective: {'RELATIVISTIC (softplus pair) + R1 gamma ' + str(A.r1_weight) + ' every ' + str(A.r1_every) + ' steps' if A.rel_gan else 'LSGAN (per-sample, upstream)'}", flush=True)
print(f"{sum(p.numel() for p in model.parameters()) / 1e6:.2f}M params (head {sum(p.numel() for p in model.head.parameters()) / 1e6:.2f}M), "
      f"{model.style.shape[0]} voices, device {DEV}", flush=True)
model.train(); t0 = time.time(); s0 = step; log = open(os.path.join(RUN, "log.jsonl"), "a")
style_win = deque(maxlen=max(1, A.style_grad_window)); style_used = np.zeros(len(VOICES), dtype=int)
if _resume_style:
    _su, _sw = _resume_style
    if _su is not None and len(_su) == len(VOICES):
        style_used = np.array(_su, dtype=int)
    if _sw:
        style_win.extend(tuple(x) for x in _sw)
    print(f"resumed style evidence: used_steps={style_used.tolist()} window={len(style_win)}", flush=True)


def style_grad_norms():
    g = model.style.grad
    return None if g is None else [float(g[i].norm()) for i in range(g.shape[0])]


if step >= A.steps:
    raise SystemExit(f"nothing to do: resumed step {step} >= --steps {A.steps}. --steps is the ABSOLUTE "
                     f"horizon -- pass the new total (e.g. {step + 10000}), or use a new --tag.")

# The learning rate actually used each step. Default = the upstream global cosine, which is normalised by the
# ABSOLUTE horizon -- so at the end of a run (step == --steps) it is exactly 0, and a run that resumes a
# finished checkpoint spends its whole budget in the cosine tail (measured: the G1 extension 3000->6000 ran at
# 1.0e-4 -> 0, its last 1000 steps at <=1.3e-5). That is why "train longer" produced nothing: it never trained
# at the peak lr. --lr-restart replaces the schedule with an explicit kick -> hold -> decay anchored at s0.
if A.lr_restart > 0:
    _span = A.lr_kick + A.lr_hold + A.lr_decay
    if s0 + _span > A.steps:
        raise SystemExit(f"--lr-restart needs {_span} steps after the resume point {s0}, i.e. --steps >= "
                         f"{s0 + _span}; got --steps {A.steps}. (--steps is the ABSOLUTE horizon.) Shortening the "
                         f"window silently would turn the probe into a different experiment.")
    def lr_at(s, _s0=s0):
        u = s - _s0
        if u < A.lr_kick: return A.lr_restart
        if u < A.lr_kick + A.lr_hold: return A.lr
        return A.lr * 0.5 * (1 + math.cos(math.pi * min(u - A.lr_kick - A.lr_hold, A.lr_decay) / A.lr_decay))
    print(f"LR_RESTART anchor {s0}: {A.lr_restart:.2e} x{A.lr_kick} steps -> {A.lr:.2e} x{A.lr_hold} steps -> "
          f"cosine to 0 over {A.lr_decay} steps, end {A.steps}. The global cosine is NOT used this run.", flush=True)
    print("LR_RESTART_SCHEDULE " + json.dumps(
        {f"step{s0 + u}": round(lr_at(s0 + u), 10)
         for u in sorted({0, 1, A.lr_kick, A.lr_kick + A.lr_hold, _span - 1, _span})}), flush=True)
else:
    lr_at = lambda s: A.lr * sched(s)
skips = 0
while step < A.steps:
    rows_step = random.sample(train, min(A.bs, len(train)))
    if A.titl:
        asr, F0, N, au, c0, voice, nz = collate_titl(rows_step, A.seg)
    else:
        asr, F0, N, au, c0, voice = collate(rows_step, A.seg)
        nz = None
    for g in opt.param_groups: g["lr"] = lr_at(step)
    y = model(asr, F0, N, noise=nz, c0=c0, voice=voice)   # <-- per-row timbre; same nz as the TiTL target
    lm, ls = spec_losses(y, au)
    if A.gan:
        if A.rel_gan:
            ld = d_loss_rel(D, au, y)
            if A.r1_every and step % A.r1_every == 0:
                ld = ld + A.r1_weight * r1_penalty(D, au)
            optD.zero_grad(); ld.backward(); optD.step()
            adv, fm = g_loss_rel(D, au, y)
        else:
            ld = d_loss(D, au, y); optD.zero_grad(); ld.backward(); optD.step()
            adv, fm = g_loss(D, au, y)
        loss = A.mel_weight * (lm + ls) + A.gan_weight * adv + A.fm_weight * fm
    else: loss = lm + ls
    if A.phase_weight > 0: lp = phase_loss(au); loss = loss + A.phase_weight * lp
    if A.flat_weight > 0: lf = flat_loss(y, au); loss = loss + A.flat_weight * lf
    if A.harm_weight > 0: lh = harm_loss(y, au, F0); loss = loss + A.harm_weight * lh
    if A.mod_weight > 0: lmod = mod_loss(y, au, model.head.last["cyc"], model.head.last["uv"]); loss = loss + A.mod_weight * lmod
    if not bool(torch.isfinite(loss)):
        skips += 1
        opt.zero_grad(set_to_none=True)
        if A.gan: optD.zero_grad(set_to_none=True)
        print(f"WARN non-finite loss at step {step + 1} loss={float(loss):.4g}; batch skipped "
              f"({skips}/{A.max_skips})", flush=True)
        if skips >= A.max_skips:
            _ck = {"model": model.state_dict(), "opt": opt.state_dict(), "step": step, "voices": A.voices}
            if A.gan:                      # same keys as the periodic save, or a --gan run cannot resume
                _ck["D"] = D.state_dict(); _ck["optD"] = optD.state_dict()
            save_ckpt(_ck, last)
            raise SystemExit(f"ABORT: {skips} consecutive non-finite losses; kept the last good weights at step {step}")
        continue
    skips = 0
    opt.zero_grad(); loss.backward()
    if A.train_style_row >= 0:
        keep_only_style_row(model, A.train_style_row)
    gnorm = torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
    if not math.isfinite(float(gnorm)):
        skips += 1
        opt.zero_grad(set_to_none=True)
        print(f"WARN non-finite grad norm {float(gnorm)} at step {step + 1}; batch skipped "
              f"({skips}/{A.max_skips})", flush=True)
        if skips >= A.max_skips:
            raise SystemExit(f"ABORT: {skips} consecutive non-finite gradients; last good checkpoint keeps step {step}")
        continue
    gn = style_grad_norms()                            # G0 / 风1 evidence, captured before the step
    if gn is not None:
        style_win.append(gn); style_used += np.array([int(x > 0) for x in gn])
    opt.step(); step += 1
    if step % 100 == 0 and torch.backends.mps.is_available():
        # keep the MPS caching allocator from ballooning (see the note next to
        # PYTORCH_MPS_HIGH_WATERMARK_RATIO in run_m2_m3_chain.sh)
        torch.mps.empty_cache()

    if step % 50 == 0 or step == A.steps:
        print(f"step {step} loss {loss.item():.4f} mel {lm.item():.4f} stft {ls.item():.4f}" + (f" adv {adv.item():.3f} fm {fm.item():.3f} d {ld.item():.3f}" if A.gan else "") + (f" phase {lp.item():.4f}" if A.phase_weight > 0 else "") + (f" flat {lf.item():.4f}" if A.flat_weight > 0 else "") + (f" harm {lh.item():.4f}" if A.harm_weight > 0 else "") + (f" mod {lmod.item():.4f}" if A.mod_weight > 0 else "") + f" lr {opt.param_groups[0]['lr']:.2e}" + f" {(time.time() - t0) / max(step - s0, 1):.2f}s/step", flush=True)
        if gn is not None: print("  " + " ".join(f"style_grad[{i}]={v:.3e}" for i, v in enumerate(gn)), flush=True)
    if step % 500 == 0 or step == A.steps:
        ck = {"model": model.state_dict(), "opt": opt.state_dict(), "step": step, "voices": A.voices,
              "style_used": style_used.tolist(), "style_win": [list(map(float, x)) for x in style_win]}
        if A.gan: ck["D"] = D.state_dict(); ck["optD"] = optD.state_dict()
        save_ckpt(ck, last)
    if step % A.eval_every == 0 or step == A.steps:
        means = np.mean(np.array(style_win), axis=0) if len(style_win) else np.zeros(len(VOICES))
        print("STYLE_GRAD " + json.dumps({f"row{i}": round(float(means[i]), 8) for i in range(len(VOICES))}
                                         | {"window": len(style_win), "used_steps": style_used.tolist()}), flush=True)
        ev = evaluate(); print("EVAL", json.dumps(ev), flush=True); log.write(json.dumps(ev) + "\n"); log.flush()
        save_ckpt({"model": model.state_dict(), "opt": opt.state_dict(), "step": step, "voices": A.voices},
                   f"{RUN}/step{step}.pt")

means = np.mean(np.array(style_win), axis=0) if len(style_win) else np.zeros(len(VOICES))
summary = {"steps": step, "window": len(style_win),
           "row_norms": {f"row{i}": round(float(means[i]), 8) for i in range(len(VOICES))},
           "used_steps": style_used.tolist(),
           "distinct": bool(len(VOICES) < 2 or means[0] != means[1]), "voices": list(VOICES)}
print("STYLE_GRAD_SUMMARY " + json.dumps(summary), flush=True)
if A.feat_ckpt:
    _f = dict(FEATSTAT)
    if _f["n"]:
        _f["mean_abs_drift_frames"] = round(_f["abs_drift"] / _f["n"], 2)
        _f["big_drift_frac"] = round(_f["big"] / _f["n"], 4)
        print("FEATSTAT " + json.dumps(_f), flush=True)
        print(f"FEATSTAT reading: the text side's own frame count differs from the teacher's by "
              f"{_f['mean_abs_drift_frames']} frames on average (max {_f['max_drift']}); those rows are "
              f"time-warped onto the teacher timeline, not cropped", flush=True)
if A.assert_style_grads and len(VOICES) > 1:
    # cumulative used_steps, not the last --style-grad-window: a rare bucket can miss the final window
    # and would fail an otherwise correct multi-hour model (reviewer M5).
    assert all(int(n) > 0 for n in style_used), \
        f"a style row never got a gradient: {summary} (风1: that voice is not being trained)"
    assert len({round(float(m), 10) for m in means}) == len(VOICES), \
        f"style rows have identical gradient norms: {summary}"
    print("STYLE_GRAD_ASSERT ok: every style row >0 and distinct", flush=True)
print("done")
