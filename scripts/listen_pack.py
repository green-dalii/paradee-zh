"""Build a listening pack: wav excerpts from teacher shards and/or student/teacher pairs, plus a
single concatenated montage per group so a human can judge 20 utterances in one play.

Why a script and not shell one-liners: AGENTS.md section 7 requires every number and every artefact
to be reproducible. This is also the tool used at each stage gate (M0 audio sanity, G2 DTW pairs,
G3 held-out listening) so "sounds fine" always points at a file someone can re-create.

Three input modes (combinable):
  --shards 'data/teacher/*/shard_*.pt'   random rows from teacher corpus shards -> wavs
  --pairs  checkpoints/run               held_N_student.wav / held_N_teacher.wav pairs -> wavs
  --manifest out/eval/g2/manifest.jsonl  the eval set itself: student+teacher pairs per bucket,
                                          labelled with the per-row CER from cer_*.json
  --voice-switch                       same text, every style row, from a trained checkpoint

usage:
  # M0: 12 random teacher utterances + montage
  listen_pack.py --shards 'data/teacher_smoke/*/shard_*.pt' --n 12 --out out/listen/m0
  # G2/G3: the pairs behind the report numbers (this is what a human should judge)
  listen_pack.py --manifest out/eval/g2/manifest.jsonl --per-bucket 4 --out out/listen/g2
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


def write_html(out, meta, title):
    """A page a human can actually judge from: one row per clip, audio element + text + CER.

    The pack's whole purpose is human adjudication, and reading a directory of 30 wavs makes that
    needlessly painful. Every clip is a plain relative path, so the page works offline.
    """
    import html as _h
    rows = []
    for m in meta:
        f = os.path.basename(m["wav"])
        cer = "" if m.get("cer") is None else f"{m['cer']:.3f}"
        rows.append(
            f'<tr class="{"s" if m["arm"]=="student" else "t"}">'
            f'<td>{_h.escape(m["bucket"])}#{m["idx"]:03d}</td><td>{m["arm"]}</td>'
            f'<td class="cer">{cer}</td><td>{m["dur"]:.2f}s</td>'
            f'<td><audio controls preload="none" src="{_h.escape(f)}"></audio></td>'
            f'<td class="txt">{_h.escape(m.get("text") or "")}</td></tr>')
    mont = ""
    for f in ("montage_all.wav",) + tuple(sorted({f"montage_{b}.wav" for b in {m["bucket"] for m in meta}})):
        if os.path.exists(os.path.join(out, f)):
            mont += f'<li><code>{_h.escape(f)}</code><audio controls preload="none" src="{_h.escape(f)}"></audio></li>'
    doc = f"""<!doctype html><meta charset="utf-8"><title>{_h.escape(title)}</title>
<style>
 body{{font:14px/1.5 -apple-system,system-ui,sans-serif;margin:24px;max-width:1100px}}
 h1{{font-size:18px}} table{{border-collapse:collapse;width:100%}}
 td,th{{border-bottom:1px solid #e5e5e5;padding:6px 8px;vertical-align:middle}}
 tr.s td:first-child{{border-left:3px solid #2f7}} tr.t td:first-child{{border-left:3px solid #999}}
 .cer{{font-variant-numeric:tabular-nums}} .txt{{color:#333}}
 audio{{height:30px;width:260px}} code{{background:#f4f4f4;padding:1px 4px;border-radius:3px}}
</style>
<h1>{_h.escape(title)}</h1>
<p>每行一个音频；<b>student</b> 是学生（8M int8 产物），<b>teacher</b> 是 Kokoro 教师。
CER 来自 Paraformer（越低越好，俩人念同一句）。建议先听 <code>montage_all.wav</code> 全段联播。</p>
<ul>{mont}</ul>
<table><thead><tr><th>句子</th><th>谁</th><th>CER</th><th>时长</th><th>播放</th><th>文本</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
"""
    path = os.path.join(out, "index.html")
    open(path, "w", encoding="utf-8").write(doc)
    return path


def from_manifest(manifest, out, per_bucket=4, seed=0):
    """Listening pack straight from an eval-set manifest (what G2/G3 actually produced).

    This is the *only* mode whose pairs are the ones the report numbers were measured on: the
    manifest records bucket / text / ref / student_wav / teacher_wav together. The `--pairs` mode
    reads a training run's `eval_<step>/held_*` dumps, which is a different (trainer-side) set --
    and on 2026-11-14 `out/listen/g2` came out EMPTY because those dumps sit one directory deeper
    than the glob looked, so G2 shipped a listening pack of 0 files. Hence: take the pairs from
    the manifest, and hard-fail when a pack would be empty.
    """
    rows = [json.loads(l) for l in open(manifest, encoding="utf-8") if l.strip()]
    assert rows, f"empty manifest {manifest!r}"
    # per-row scores make the pack self-documenting ("these 4 are the student at its best/worst")
    scores = {}
    for tag in ("student", "teacher"):
        p = os.path.join(os.path.dirname(os.path.abspath(manifest)), f"cer_{tag}.json")
        if os.path.exists(p):
            try:
                for r in json.load(open(p))["rows"]:
                    scores.setdefault(os.path.basename(r["wav"]), {})[tag] = r["cer"]
            except Exception as e:      # a missing/broken score file must not lose the pack
                print(f"WARN: could not read {p}: {e}")
    by_bucket = {}
    for r in rows:
        by_bucket.setdefault(r.get("bucket", "?"), []).append(r)
    rng = random.Random(seed)
    entries, meta = [], []
    for bucket in sorted(by_bucket):
        rs = sorted(by_bucket[bucket], key=lambda r: r.get("idx", 0))
        take = rng.sample(rs, min(per_bucket, len(rs)))
        bentries = []
        for r in take:
            idx = r.get("idx", 0)
            for arm in ("student", "teacher"):
                src = r.get(f"{arm}_wav")
                assert src and os.path.exists(src), f"manifest row {bucket}#{idx} missing {arm}_wav {src!r}"
                wav, _ = sf.read(src, dtype="float32")
                assert len(wav) > 0, f"empty wav {src!r}"
                dst = f"{out}/{bucket}_{idx:03d}_{arm}.wav"
                write(dst, wav)
                sc = scores.get(os.path.basename(src), {}).get(arm)
                label = f"{bucket}#{idx} {arm.upper()}" + (f" cer={sc:.3f}" if sc is not None else "")
                entries.append((label, wav)); bentries.append((label, wav))
                meta.append(dict(bucket=bucket, idx=idx, arm=arm, text=r.get("text", ""),
                                 ref_norm=r.get("ref_norm", ""), wav=os.path.abspath(dst),
                                 cer=None if sc is None else round(sc, 4),
                                 dur=round(len(wav) / SR, 3),
                                 peak=round(float(np.abs(wav).max()), 4)))
        montage(bentries, f"{out}/montage_{bucket}.wav")
    if not entries:
        raise SystemExit(f"ABORT: manifest {manifest!r} produced an empty listening pack")
    montage(entries, f"{out}/montage_all.wav")
    # human-readable play order, so "学生 vs 教师" is judgeable without reading JSON
    with open(f"{out}/listen_pack.md", "w", encoding="utf-8") as f:
        f.write("# 试听包\n\n播放顺序（每个音频内：先 STUDENT 后 TEACHER，交错排列）：\n\n")
        for m in meta:
            f.write(f"- `{os.path.basename(m['wav'])}` [{m['bucket']}#{m['idx']:03d} {m['arm']}] "
                    f"CER={m['cer']} {m['dur']}s\n  - 文本：{m['text']}\n")
        f.write("\n整段联播：`montage_all.wav`（每桶另有 `montage_<bucket>.wav`）\n")
    write_html(out, meta, f"试听包 · {os.path.basename(os.path.dirname(manifest))}")
    return meta


def from_pairs(run, out):
    # train_vhead.py writes held_*_student.wav inside eval_<step>/ (nested), so a flat glob missed
    # them and G2's pack came out empty; prefer the highest-step dump when there are several.
    flat = sorted(glob.glob(f"{run}/held_*_student.wav"))
    if flat:
        studs = flat
    else:
        nested = sorted(glob.glob(f"{run}/eval_*/held_*_student.wav"),
                        key=lambda p: os.path.basename(os.path.dirname(p)))
        studs = [p for p in nested
                 if os.path.dirname(p) == os.path.dirname(nested[-1])] if nested else []
    assert studs, f"no held_*_student.wav under {run} (flat or nested in eval_*/)"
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
    ap.add_argument("--manifest", default="", help="eval-set manifest.jsonl (G2/G3): student/teacher "
                                                   "pairs the report numbers were actually measured on")
    ap.add_argument("--per-bucket", type=int, default=4, help="utterances per bucket for --manifest")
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
    if A.manifest:
        report["manifest"] = from_manifest(A.manifest, A.out, A.per_bucket, A.seed)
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
