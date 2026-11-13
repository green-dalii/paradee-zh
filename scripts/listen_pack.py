"""Build a listening pack: wav excerpts from teacher shards and/or student/teacher pairs, plus a
single concatenated montage per group so a human can judge 20 utterances in one play.

Why a script and not shell one-liners: AGENTS.md section 7 requires every number and every artefact
to be reproducible. This is also the tool used at each stage gate (M0 audio sanity, G2 DTW pairs,
G3 held-out listening) so "sounds fine" always points at a file someone can re-create.

Three input modes (combinable):
  --shards 'data/teacher/*/shard_*.pt'   random rows from teacher corpus shards -> wavs
  --pairs  checkpoints/run               held_N_student.wav / held_N_teacher.wav pairs -> wavs
  --voice-switch                       same text, every style row, from a trained checkpoint

usage:
  # M0: 12 random teacher utterances + montage
  listen_pack.py --shards 'data/teacher_smoke/*/shard_*.pt' --n 12 --out out/listen/m0
  # M5: student vs teacher pairs already written by train_text.py --eval
  listen_pack.py --pairs checkpoints/text_s+mlp_zh_en --out out/listen/m5_text
"""
import argparse, glob, json, os, random, sys
import numpy as np, soundfile as sf, torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import voices as voicecfg   # voice names come from data/config_zh.json (AGENTS.md #7)
SR = 24000
GAP = int(0.45 * SR)


def write(path, wav):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sf.write(path, np.asarray(wav, dtype=np.float32), SR)


def montage(entries, path):
    """entries: list of (label, wav). Concatenate with GAP silence; report per-item stats."""
    parts, rows = [], []
    for label, wav in entries:
        w = np.asarray(wav, dtype=np.float32).flatten()
        parts += [w, np.zeros(GAP, np.float32)]
        rows.append(dict(label=label, dur=round(len(w) / SR, 3),
                         peak=round(float(np.abs(w).max()), 4),
                         rms=round(float(np.sqrt((w ** 2).mean())), 4),
                         clip=round(float((np.abs(w) > 0.999).sum()) / max(len(w), 1), 6)))
    write(path, np.concatenate(parts) if parts else np.zeros(1, np.float32))
    return rows


def from_shards(pattern, n, seed, out):
    files = sorted(glob.glob(pattern))
    assert files, f"no shards match {pattern!r}"
    rng = random.Random(seed)
    entries, meta = [], []
    # spread the sample across buckets so one voice cannot dominate the pack
    by_bucket = {}
    for f in files:
        by_bucket.setdefault(os.path.basename(os.path.dirname(f)), []).append(f)
    per = max(1, n // len(by_bucket))
    for bucket, fs in sorted(by_bucket.items()):
        rows = []
        for f in fs:
            rows += torch.load(f)
        take = rng.sample(rows, min(per, len(rows)))
        for i, r in enumerate(take):
            wav = r["audio"].float().numpy() / 32767.0
            name = f"{out}/shard_{bucket}_{i:02d}.wav"
            write(name, wav)
            entries.append((f"{bucket}: {str(r['text'])[:24]}", wav))
            meta.append(dict(label=f"{bucket}_{i:02d}", wav=os.path.abspath(name),
                             text=r["text"], ps=r["ps"], bucket=r["bucket"],
                             voice=int(r["voice"]), dur=round(len(wav) / SR, 3)))
    rows = montage(entries, f"{out}/montage.wav")
    for m, r in zip(meta, rows):
        m.update(per_wav=r)
    return meta


def from_pairs(run, out):
    studs = sorted(glob.glob(f"{run}/held_*_student.wav"))
    assert studs, f"no held_*_student.wav under {run}"
    entries, meta = [], []
    for s in studs:
        t = s.replace("_student.wav", "_teacher.wav")
        tag = os.path.basename(s).replace("_student.wav", "")
        ws, _ = sf.read(s, dtype="float32")
        write(f"{out}/{tag}_student.wav", ws)
        entries.append((f"{tag} student", ws))
        if os.path.exists(t):
            wt, _ = sf.read(t, dtype="float32")
            entries.append((f"{tag} teacher", wt))
            meta.append(dict(tag=tag, student=os.path.abspath(s), teacher=os.path.abspath(t),
                             student_dur=round(len(ws) / SR, 3), teacher_dur=round(len(wt) / SR, 3)))
        else:
            meta.append(dict(tag=tag, student=os.path.abspath(s)))
    rows = montage(entries, f"{out}/montage_pairs.wav")
    for m, r in zip(meta, rows[::2]):
        m["student_stats"] = r
    return meta


def voice_switch(out, text_list, voices, ckpt_text, ckpt_dec, preset="s+mlp", head="v2", dim=160, blocks=4,
                 max_phon=250):
    """Same text through every style row: the audible check for the export voice-order invariant."""
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    sys.path.insert(0, os.path.join(ROOT, "vendor/paradee/training/scripts"))
    from hotstart import load_text_side, load_vdec, parse_voices
    from student import alignment
    from vhead import FHOP
    V = parse_voices(voices)
    ts = load_text_side(ckpt_text, preset=preset, n_token=178, n_voices=len(V))[0].eval()
    vd = load_vdec(ckpt_dec, head=head, dim=dim, blocks=blocks, n_voices=len(V))[0].eval()
    entries, meta = [], []
    for text, ids in text_list:
        for vi, (lang, name) in enumerate(V):
            with torch.no_grad():
                i = torch.LongTensor([ids])
                L = torch.tensor([len(ids)])
                vo = torch.tensor([vi])
                pd, _, _, pasr = ts(i, L, voice=vo)
                aln = alignment(torch.round(pd[0]).clamp(min=1).long())[None]
                _, F0, N, _ = ts(i, L, aln, voice=vo)
                torch.manual_seed(0)          # same noise for every voice -> only the style differs
                wav = vd(pasr @ aln, F0, N, voice=vo).squeeze().numpy()
            name_ = f"{out}/voice_{vi}_{lang}_{name}_{len(ids)}tok.wav"
            write(name_, wav)
            entries.append((f"row{vi} {lang}_{name}", wav))
            meta.append(dict(text=text, voice_row=vi, voice=f"{lang}_{name}",
                             wav=os.path.abspath(name_), dur=round(len(wav) / SR, 3),
                             peak=round(float(np.abs(wav).max()), 4), tokens=len(ids)))
    montage(entries, f"{out}/montage_voice_switch.wav")
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shards", default="")
    ap.add_argument("--pairs", default="")
    ap.add_argument("--voice-switch", action="store_true")
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="out/listen")
    ap.add_argument("--sents", default="", help="json list of zh sentences for --voice-switch")
    ap.add_argument("--voices", default=voicecfg.voice_spec())
    ap.add_argument("--text-ckpt", default="hf/paradee13/text_side.pt")
    ap.add_argument("--dec-ckpt", default="hf/paradee13/decoder.pt")
    ap.add_argument("--hotstart-checkpoint", action="store_true",
                    help="use the hot-start halves instead of a trained run (M0 wiring check)")
    A = ap.parse_args()
    os.makedirs(A.out, exist_ok=True)
    report = {}
    if A.shards:
        report["shards"] = from_shards(A.shards, A.n, A.seed, A.out)
    if A.pairs:
        report["pairs"] = from_pairs(A.pairs, A.out)
    if A.voice_switch:
        import json as _j
        from kokoro import KPipeline
        import warnings; warnings.filterwarnings("ignore")
        texts = _j.load(open(A.sents, encoding="utf-8")) if A.sents else [{"text": "这个功能我 check 一下 latency，十分钟后给你 feedback。"}]
        en = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M-v1.1-zh", device="cpu", model=False)
        zh = KPipeline(lang_code="z", repo_id="hexgrad/Kokoro-82M-v1.1-zh", device="cpu", model=False,
                       en_callable=lambda t: en.g2p(t)[0])
        vocab = _j.load(open(os.path.join(ROOT, "data/config_zh.json")))["vocab"]
        items, seen = [], set()
        for r in texts:
            t = r["text"] if isinstance(r, dict) else r
            ps, _ = zh.g2p(t)
            bad = [c for c in ps if c not in vocab]
            assert not bad, f"OOV {bad!r} in {t!r}"
            ids = [0, *[vocab[c] for c in ps], 0]
            if len(ids) > 250:
                continue
            if len(ids) in seen:      # the style row is indexed by phoneme count, so keep lengths distinct
                continue
            seen.add(len(ids))
            items.append((t, ids))
            if len(items) >= 3:
                break
        report["voice_switch"] = voice_switch(A.out, items, A.voices, A.text_ckpt, A.dec_ckpt)
    with open(f"{A.out}/report.json", "w") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in report.items()}, ensure_ascii=False))
    print("wrote", A.out)


if __name__ == "__main__":
    main()
