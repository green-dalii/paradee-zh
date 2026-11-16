"""Build the evaluation set for G1/G3: synthesize the held-out sentences with the trained student
and pair each one with its teacher audio + the text it must be understood as.

Held-out convention (same as train_text.py): each bucket's shard_0000.pt, first --held-rows rows.
Those rows never entered training, so every metric on them is honest.

Two decoder modes:
  --dec teacher     the frozen teacher decoder (G1: judges the TEXT side alone, which is the only way
                    to score dur/F0/asr before the vhead exists -- and the only comparison where the
                    teacher's own timbre is the reference)
  --dec CKPT        our vhead (G2/G3: the real deliverable path)

Noise in the vhead is seeded, so the same sentence always yields the same waveform (comparable runs).

Outputs (under --out):
  wavs/<bucket>_<i>_student.wav / _teacher.wav
  manifest.jsonl   one row per utterance: ref, ref_norm, bucket, voice, student_wav, teacher_wav, ps
  pairs.jsonl      same but also usable by listen_pack --pairs style montages
  set.json         summary (buckets, counts, audio hours)

usage (repo root, training venv):
  python scripts/make_eval_set.py --text-ckpt checkpoints/text_s+mlp_zh_en/last.pt --dec teacher \\
      --n 200 --out out/eval/g1
  python scripts/make_eval_set.py --text-ckpt checkpoints/text_s+mlp_zh_en/last.pt \\
      --dec checkpoints/vh_zh_en_gan/last.pt --n 200 --out out/eval/g3
"""
import argparse, glob, json, os, sys, warnings
warnings.filterwarnings("ignore")
import numpy as np, soundfile as sf, torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "vendor/paradee/training/scripts"))
from student import TextStudent, alignment        # noqa: E402
import hotstart                                    # noqa: E402
import voices as voicecfg                          # noqa: E402  (data/config_zh.json is the source of truth)

SR = 24000


def load_teacher_decoder(device, repo_for_bucket):
    """The frozen Kokoro decoder plus one voice pack per bucket (the same objects train_text uses)."""
    from common import load_teacher, cpu_source_stft
    from kokoro import KPipeline
    packs = {}
    for bucket, (repo, voice) in repo_for_bucket.items():
        p = KPipeline(lang_code="a" if repo.endswith("Kokoro-82M") else "z", device=device, repo_id=repo)
        packs[bucket] = (cpu_source_stft(p.model.decoder).eval().requires_grad_(False), p.load_voice(voice))
    return packs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text-ckpt", required=True)
    ap.add_argument("--dec", default="teacher", help="'teacher' or a vhead checkpoint path")
    ap.add_argument("--preset", default="s+mlp")
    ap.add_argument("--voices", default="")   # empty -> derive from data/config_zh.json row order
    ap.add_argument("--data-glob", default="data/teacher/*/shard_*.pt")
    ap.add_argument("--held-rows", type=int, default=200)
    ap.add_argument("--n", type=int, default=200, help="utterances per bucket")
    ap.add_argument("--buckets", default="zh,en,cs")
    ap.add_argument("--eval-ref-voice", default="")  # empty -> derive from config_zh.json voices
    ap.add_argument("--device", default="mps")
    ap.add_argument("--out", default="out/eval/g3")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--f0-only", action="store_true",
                    help="P-F0-a: write the exact F0 curves (f0/*.npz) and NOTHING else. The F0/N curve is an "
                         "INPUT to both halves, so the F0-contour line is decoder-independent and needs no "
                         "synthesis: ~2 min on CPU instead of waiting for the GPU queue. The resulting set has "
                         "empty student_wav/teacher_wav on purpose (eval_report cannot score it).")
    ap.add_argument("--text-side", default="student", choices=["student", "teacher"],
                    help="whose text-side features drive the decoder. student = the model under test; "
                         "teacher = the corpus rows' t_en/F0/N/pred_dur (the paper's 'teacher text side "
                         "through the student decoder' cell, DTW 0.50), which separates 'the decoder is "
                         "weak' from 'the text side's features are different'")
    A = ap.parse_args()
    DEV = A.device
    BUCKETS = [x.strip() for x in A.buckets.split(",") if x.strip()]
    if not A.voices:      # row order IS the config's voices list (AGENTS #7)
        A.voices = voicecfg.voice_spec()
    if not A.eval_ref_voice:
        # the reference MUST be the voice the corpus was made with, and cs is read by the zh voice
        A.eval_ref_voice = voicecfg.teacher_refs()
    V = hotstart.parse_voices(A.voices)
    bv = hotstart.bucket_voice_map(V)
    ref_voice = {}
    for item in A.eval_ref_voice.split(","):
        b, spec = item.split("=")
        repo, voice = spec.split(":")
        ref_voice[b.strip()] = (repo.strip(), voice.strip())
    out = os.path.join(ROOT, A.out)
    os.makedirs(os.path.join(out, "wavs"), exist_ok=True)

    ts = TextStudent(A.preset, n_token=178, n_voices=len(V)).to(DEV).eval()
    ck = torch.load(os.path.join(ROOT, A.text_ckpt), map_location="cpu")
    ts.load_state_dict(ck["model"] if "model" in ck else ck)
    teacher_packs = None
    vd = None
    if A.f0_only:
        # P-F0-a runs: the F0 curve the decoder is fed does not depend on the decoder at all (both
        # halves take it as an input), so the whole F0-contour line can be measured without ANY
        # synthesis -- no teacher pack, no vhead, no audio. This turns a 30-60 min MPS job into a
        # ~2 min CPU job and removes the GPU queue as a gate on this measurement.
        print("--f0-only: writing exact F0 curves and no audio", flush=True)
    elif A.dec == "teacher":
        # the cs bucket is Mandarin-with-English-words: it must use the ZH style pack. Falling back
        # to ref_voice["en"] silently rendered every cs row in the English teacher's timbre.
        teacher_packs = load_teacher_decoder(
            DEV, {b: ref_voice.get(b) or ref_voice[voicecfg.bucket_lang(b)] for b in BUCKETS})
    else:
        from vhead import VDecoder
        vd = VDecoder(head="v2", dim=160, blocks=4, n_voices=len(V)).to(DEV).eval()
        dck = torch.load(os.path.join(ROOT, A.dec), map_location="cpu")
        vd.load_state_dict(dck["model"] if "model" in dck else dck)

    # held-out rows, one directory per bucket (the merged layout)
    dirs = {}
    for p in sorted(glob.glob(os.path.join(ROOT, A.data_glob))):
        dirs.setdefault(os.path.dirname(p), []).append(p)
    rows = {}
    skipped = []
    for d, shards in dirs.items():
        b = hotstart.bucket_of(d)
        if b not in BUCKETS:
            continue
        # Held-out / evaluation belongs to the CANONICAL voice of each bucket. Directories of extra
        # voices (e.g. a second Mandarin voice, used for training only) must never enter a manifest:
        # the teacher reference is the canonical voice, so mixing them would measure a voice swap.
        _, vname = hotstart.dir_bucket_voice(d)
        if vname not in [n for _, n in V]:
            skipped.append(f"{os.path.basename(d)} (voice not in --voices)")
            continue
        if hotstart.voice_row_for_dir(d, V) != bv.get(b):
            skipped.append(f"{os.path.basename(d)} (row {hotstart.voice_row_for_dir(d, V)} != canonical row {bv.get(b)})")
            continue
        first = torch.load(sorted(shards)[0], map_location="cpu")
        rows.setdefault(b, []).extend(first[:A.held_rows])
    for sk in skipped:
        print(f"  eval set: skipping {sk}", flush=True)
    for b in rows:
        rows[b] = rows[b][:A.n]
    # An empty set used to be written with exit 0: the caller said "eval set ok", eval_report ran on
    # a 0-utterance manifest and every metric became None. That is the same silent-pass shape as the
    # G4/tone bugs, so refuse to produce one.
    if not rows:
        raise SystemExit(f"no corpus rows matched --data-glob {A.data_glob!r} (resolved under {ROOT}); "
                         f"expected one directory per bucket named <bucket>_<voice>. If the corpus is "
                         f"still in data/teacher_raw/, merge it first or pass "
                         f"--data-glob 'data/teacher_raw/*/shard_0000.pt'.")
    missing = [b for b in BUCKETS if b not in rows]
    if missing:
        print(f"WARN: buckets with no rows (metrics will be missing): {missing}")

    manifest, n_written, n_clamped = [], 0, 0
    with torch.no_grad():
        for b, rs in rows.items():
            voice = bv.get(b, 0)
            for i, r in enumerate(rs):
                ids = r["ids"][None].to(DEV)
                L = torch.tensor([len(r["ids"])], device=DEV)
                vo = torch.tensor([voice], device=DEV)
                if A.text_side == "student":
                    pd, _, _, pasr = ts(ids, L, voice=vo)
                    # clamp the upper bound too: train_text.py fits 1..32 frames for exactly this reason.
                    # An unbounded prediction would decode minutes of audio and dtw_l1 (an [n,m,80] float
                    # matrix plus a Python O(n*m) loop) would then OOM or run for hours, with no report.
                    pred_dur = torch.round(pd[0]).clamp(min=1, max=32).long()
                    if int((torch.round(pd[0]) > 32).sum()):
                        n_clamped += int((torch.round(pd[0]) > 32).sum())
                    aln = alignment(pred_dur)[None]
                    _, pF0, pN, _ = ts(ids, L, aln, voice=vo)
                    asr = pasr @ aln
                else:
                    # the TEACHER's own text-side features, already stored in the corpus shard:
                    # t_en [512,T] (half), F0/N [2F], pred_dur [T]. Teacher-forced timing -> the
                    # paper's "teacher text side through the student decoder" cell.
                    # shard tensors are loaded with map_location="cpu" while the decoder lives on
                    # DEV: without the .to(DEV) below MPS raises "input(cpu) and weight(mps) must be
                    # on the same device" (the 600-sentence R1 run died here after the 6-sentence
                    # smoke had passed on cpu).
                    pred_dur = r["pred_dur"].long()
                    aln = alignment(pred_dur)[None].to(DEV)
                    asr = r["t_en"].float().to(DEV)[None] @ aln
                    pF0 = r["F0"][None].float().to(DEV)
                    pN = r["N"][None].float().to(DEV)
                if A.f0_only:
                    audio = None
                elif A.dec == "teacher":
                    dec, pack = teacher_packs[b]
                    T = len(r["ids"])
                    # `asr` is already "text-side features projected onto the frame axis" in BOTH
                    # branches (student: pasr @ aln at line 148, teacher: t_en @ aln at line 159).
                    # Using pasr here made --text-side teacher crash with UnboundLocalError, which
                    # is why the teacher-decoder floor (teacher features -> teacher decoder) could
                    # never be measured before R1.
                    audio = dec(asr, pF0, pN, pack[T - 3][:, :128].to(DEV)).squeeze().cpu().numpy()
                else:
                    torch.manual_seed(A.seed + i)          # deterministic noise -> reproducible metric
                    audio = vd(asr, pF0, pN, voice=vo).squeeze().cpu().numpy()
                # P-F0-a: dump the EXACT F0 curves + frame budget, so F0-contour fidelity can be judged
                # WITHOUT re-estimating F0 from audio. The project's estimator has 10-20% octave errors and
                # 80-91 cent noise, i.e. it cannot resolve the quantity being judged
                # (reference/research/f0-contour-fidelity.md §6). Deliberately defensive: this must never
                # break an eval run, so any failure degrades to a warning and an empty manifest field.
                f0_rel, f0_src = "", ("predicted" if A.text_side == "student" else "corpus")
                try:
                    os.makedirs(os.path.join(out, "f0"), exist_ok=True)
                    f0_rel = os.path.join("f0", f"{b}_{i:03d}.npz")
                    _pd = pred_dur.detach().cpu().numpy() if torch.is_tensor(pred_dur) else pred_dur
                    # Conventions the analyser relies on (verified with .tmp/bench/f0/probe_shapes.py):
                    # text-side frames run at 40 fps (the decoder emits 600 samples per frame) while the
                    # F0/N curve runs at 80 fps, i.e. 2 values per text frame and 300 samples per entry.
                    # Per token k the curve has 2*<token dur> entries, so the token duration vector is
                    # what maps one curve onto the other; hence BOTH durations are stored here.
                    np.savez(os.path.join(out, f0_rel),
                             f0_student=np.asarray(pF0.detach().float().cpu()).reshape(-1),
                             f0_teacher=np.asarray(r["F0"].float()).reshape(-1),
                             pred_dur=np.asarray(_pd).reshape(-1),
                             teacher_dur=np.asarray(r["pred_dur"]).reshape(-1),
                             f0_source=f0_src)
                except Exception as _e:                    # never fatal
                    print(f"WARN: exact-F0 dump failed for {b}_{i:03d}: {type(_e).__name__}: {_e}")
                    f0_rel = ""
                sw = os.path.join(out, "wavs", f"{b}_{i:03d}_student.wav")
                tw = os.path.join(out, "wavs", f"{b}_{i:03d}_teacher.wav")
                if A.f0_only:
                    # no audio at all: length is the predicted one (600 samples per text frame). The
                    # manifest still carries every field the F0 analyser needs, and the empty wav paths
                    # make it impossible to mistake this set for one that eval_report can score.
                    sw = tw = ""
                    dur = round(int(pred_dur.sum()) * 600 / SR, 3)
                else:
                    sf.write(sw, audio, SR)
                    # always rewrite the teacher reference. Skipping it when the file exists meant that
                    # after a corpus/voice change the student wavs were fresh but the reference was the
                    # OLD voice, so DTW/CAM++ silently measured a voice swap (audit finding M6).
                    sf.write(tw, r["audio"].float().numpy() / 32767.0, SR)
                    dur = round(len(audio) / SR, 3)
                manifest.append(dict(bucket=b, idx=i, voice=voice, text=r["text"], ps=r["ps"],
                                     ref=r["text"], ref_norm=r.get("ref_norm") or r["text"],
                                     student_wav=os.path.abspath(sw) if sw else "",
                                     teacher_wav=os.path.abspath(tw) if tw else "",
                                     dur=dur,
                                     ref_dur=round(len(r["audio"]) / SR, 3),
                                     tokens=len(r["ids"]), pred_frames=int(pred_dur.sum()),
                                     f0_npz=f0_rel, f0_source=f0_src))
                n_written += 1
                if n_written % 20 == 0 and torch.backends.mps.is_available():
                    torch.mps.empty_cache()      # the decoder's cache would otherwise creep to the cap
            print(f"{b}: {len(rs)} utterances", flush=True)
    if n_clamped:
        print(f"WARN: clamped {n_clamped} per-token durations to 32 frames (pathological predictions); "
              f"check the text checkpoint before trusting DTW")

    # ref_norm must be the text the G2P actually spoke (AGENTS #12) -- but ONLY for the Mandarin path.
    # The Mandarin frontend reads digits after an2cn ("2024" -> "二零二四"), so the raw digits would
    # count as errors against every system. The ENGLISH frontend does the opposite: it reads "2015" as
    # "twenty fifteen", so converting the reference to hanzi numerals makes the reference unreadable and
    # inflates English CER for the student AND the teacher alike (measured on the exported model:
    # "asofaugust二千零一十五..." vs the ASR's "asofaugusttwentyfifteen..." -> 48.5% "CER" on a correct
    # utterance). Applying cn2an to English rows is therefore a measurement bug, not a safety net.
    import cn2an
    for m in manifest:
        if m.get("bucket") in ("zh", "cs"):
            try:
                m["ref_norm"] = cn2an.transform(m["ref"], "an2cn")
            except Exception:
                m["ref_norm"] = m["ref"]
        else:
            m["ref_norm"] = m["ref"]        # English: the G2P reads the digits itself
    with open(os.path.join(out, "manifest.jsonl"), "w", encoding="utf-8") as f:
        for m in manifest:
            f.write(json.dumps(m, ensure_ascii=False) + "\n")
    if A.f0_only:
        setd_f0 = dict(f0_only=True, note="exact F0 curves only; no audio, eval_report must not be run on this set")
    else:
        setd_f0 = dict(f0_only=False)
    setd = dict(text_ckpt=A.text_ckpt, dec=A.dec, text_side=A.text_side, n_per_bucket=A.n, **setd_f0,
                buckets={b: len(v) for b, v in rows.items()}, utterances=n_written,
                student_audio_h=round(sum(m["dur"] for m in manifest) / 3600, 3),
                teacher_audio_h=round(sum(m["ref_dur"] for m in manifest) / 3600, 3),
                voices=A.voices.split(","), out=A.out)
    json.dump(setd, open(os.path.join(out, "set.json"), "w"), indent=1, ensure_ascii=False)
    print(json.dumps(setd, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
