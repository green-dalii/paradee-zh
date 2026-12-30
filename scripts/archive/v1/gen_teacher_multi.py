#!/usr/bin/env python
"""Multi-teacher / multi-voice / code-switch distillation-corpus synthesizer (M1.2).

Replaces `vendor/paradee/training/scripts/gen_teacher.py`, which hard-codes mps / lang='a' /
af_heart / `data/wikitext_sents.json` and filters out every sentence with >400 phonemes.
The teacher is always CPU, one pass (AGENTS.md #5).

Per-row contract (exactly what `train_text.py` / `train_vhead.py` `collate()` reads):

    ids      LongTensor[T]          [0, *ids(ps), 0]      -- T = len(ps) + 2
    dur      FloatTensor[T]         per-token duration in frames (unrounded, see "speed" below)
    pred_dur LongTensor[T]          round(dur).clamp(min=1) == the teacher's own alignment frames
    t_en     FloatTensor[512, T]    m.text_encoder(ids, L, mask).squeeze(0) -- NOT [T, 512]:
                                    collate() does `ten[i, :, :t] = r["t_en"].float()`, ten is [B,512,T]
    F0 / N   FloatTensor[2F]        F = sum(pred_dur); decoder emits exactly 600 samples per frame
    audio    Int16Tensor[S]         float waveform clamp(-1,1)*32767, S == 600 * F
    ps, text, voice (style row), lang, bucket

`d` ([1,512,T] fp16) is deliberately NOT stored: training pops it (`lean()` in train_text.py) and it
is ~19% of the shard size.

Speed (official zh `speed_callable`, applied when len(ps) > 83):
    speed = 0.8 if len_ps > 183 else (1 - (len_ps - 83) / 500 if len_ps > 83 else 1); speed *= 1.1
Kokoro's forward divides the duration by `speed` (`duration = sigmoid(...).sum(-1) / speed`), so with
speed != 1 the *actual* audio timing is duration/speed. We store that actual value as `dur`:
otherwise sum(pred_dur) != F(0) frames, the F0/N/audio tail drifts by up to 36% (250 phonemes ->
speed 0.733) and collate()'s teacher-forcing matrix would be silently misaligned. With speed == 1
this is byte-identical to the raw `sigmoid(duration_proj).sum(-1)`.

Usage (from the repo root; `export HF_HUB_OFFLINE=1`):
    python scripts/gen_teacher_multi.py --bucket zh --sents data/sents/zh.json --out data/teacher/zh_zf_002
    python scripts/gen_teacher_multi.py --bucket en --sents data/sents/en.json --out data/teacher/en_af_heart
    python scripts/gen_teacher_multi.py --bucket cs --sents data/sents/cs.json --out data/teacher/cs_zf_002
    # the voice itself comes from data/config_zh.json (never hard-code it); the directory name must
    # match voices.bucket_dir()/bucket_glob() or the next stage finds no shards and silently no-ops
    # validate without synthesizing (G2P + OOV + split + length distribution only):
    python scripts/gen_teacher_multi.py --bucket zh --sents data/sents/zh.json --out .tmp/bench/dry --dry-run
"""
import argparse
import contextlib
import hashlib
import io
import json
import math
import os
import sys
import time
import warnings

warnings.filterwarnings("ignore")
import torch  # noqa: E402
from kokoro import KPipeline  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import voices as voicecfg  # noqa: E402

# bucket -> teacher defaults (spec §M1.2). The voice AND its style row come from
# data/config_zh.json, so switching the Mandarin voice never requires editing this file and the
# generator can never disagree with `--voices` about the row order (AGENTS.md #7).
_ROW_OF = {v: i for i, v in enumerate(voicecfg.voices())}


def _bucket(lang_code, bucket):
    v = voicecfg.voice_for_lang(bucket)
    if v not in _ROW_OF:
        raise SystemExit(f"voice {v!r} for bucket {bucket!r} is not in {voicecfg.ZH_CFG}['voices']")
    return dict(repo=voicecfg.REPO_FOR_LANG[bucket], lang=lang_code, voice=v, row=_ROW_OF[v])


BUCKETS = {
    "zh": _bucket("z", "zh"),
    "en": _bucket("a", "en"),
    "cs": _bucket("z", "cs"),
}
SENT_END = "。！？!?…\n"      # sentence-level split points
CLAUSE_END = "，,、；;：:—"    # clause-level split points
HARD_MAX_PHON = 510          # Kokoro context_length 512 == len(ps) + 2 pad
SAMPLES_PER_FRAME = 600      # 24 kHz / 40 fps (istftnet), checked below
MIN_FRAGMENT_PHON = 6        # drop tiny fragments produced by splitting (e.g. "Dr.")


# --------------------------------------------------------------------------- CLI
def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bucket", required=True, choices=list(BUCKETS))
    ap.add_argument("--sents", required=True, help='json list of {"text","src"} or list of str')
    ap.add_argument("--out", required=True, help="shard dir; a bare name is resolved under data/")
    ap.add_argument("--voice", default=None, help="voice name (default: bucket default)")
    ap.add_argument("--voice-row", type=int, default=None, help="style row (default: bucket default)")
    ap.add_argument("--repo", default=None, help="HF repo of the teacher (default: bucket default)")
    ap.add_argument("--lang", default=None, choices=["z", "a"], help="KPipeline lang_code (default: bucket)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--en-g2p", dest="en_g2p", action="store_true",
                   help="force en_callable for mixed zh/en (default: on for lang=z, i.e. zh and cs)")
    g.add_argument("--no-en-g2p", dest="en_g2p", action="store_false",
                   help="disable en_callable (English words become ❓ -> OOV assertion fires)")
    ap.set_defaults(en_g2p=None)
    ap.add_argument("--no-speed", dest="speed", action="store_false", help="do not apply speed_callable")
    ap.add_argument("--device", default="cpu", help="must stay cpu (AGENTS.md #5)")
    ap.add_argument("--shard", type=int, default=500)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--max-phon", type=int, default=250)
    ap.add_argument("--flush-every", type=int, default=100, help="partial-shard save interval in sentences (0=off)")
    ap.add_argument("--threads", type=int, default=None, help="torch intra-op threads (default: leave as is)")
    ap.add_argument("--store-config", default="data/config_zh.json",
                    help="vocab used for the STORED ids (student vocab, 178 slots)")
    ap.add_argument("--dry-run", action="store_true", help="G2P/split/OOV/length stats only, no synthesis")
    A = ap.parse_args(argv)

    b = BUCKETS[A.bucket]
    A.repo = A.repo or b["repo"]
    A.lang = A.lang or b["lang"]
    A.voice = A.voice or b["voice"]
    A.voice_row = b["row"] if A.voice_row is None else A.voice_row
    A.en_g2p = (A.lang == "z") if A.en_g2p is None else A.en_g2p
    assert A.device == "cpu", f"--device must be cpu (got {A.device}): AGENTS.md #5 forbids mps synthesis"
    assert 3 <= A.max_phon <= HARD_MAX_PHON, A.max_phon
    assert A.shard > 0 and A.offset >= 0 and (A.limit is None or A.limit > 0)
    A.out = A.out if (os.sep in A.out or A.out.startswith(".")) else os.path.join("data", A.out)
    A.out = A.out if os.path.isabs(A.out) else os.path.join(ROOT, A.out)
    return A


# ------------------------------------------------------------------------ inputs
def load_sents(path):
    """json list of {"text", "src"} / list of str (also tolerates .jsonl)."""
    with open(path, encoding="utf-8") as f:
        txt = f.read()
    try:
        obj = json.loads(txt)
    except json.JSONDecodeError:  # jsonl fallback
        obj = [json.loads(line) for line in txt.splitlines() if line.strip()]
    assert isinstance(obj, list), type(obj)
    out = []
    for it in obj:
        t = it["text"] if isinstance(it, dict) else it
        out.append(str(t).strip())
    return out


def load_store_vocab(path):
    cfg = json.load(open(path, encoding="utf-8"))
    assert cfg["n_token"] == 178, cfg["n_token"]          # AGENTS.md #1
    assert len(cfg["vocab"]) == 171, len(cfg["vocab"])
    return cfg


def abs_sents(A):
    return A.sents if os.path.isabs(A.sents) else os.path.join(ROOT, A.sents)


def fingerprint(A):
    key = dict(bucket=A.bucket, sents=os.path.abspath(abs_sents(A)), repo=A.repo, lang=A.lang, voice=A.voice,
               row=A.voice_row, max_phon=A.max_phon, speed=A.speed, en_g2p=A.en_g2p, store=A.store_config)
    return hashlib.md5(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16]


# ------------------------------------------------------------------- teacher G2P
def make_g2p(A):
    """Return (g2p(text)->phoneme str, model, style pack). English side stays quiet (no model)."""
    en_call = None
    if A.lang == "z" and A.en_g2p:
        quiet = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M-v1.1-zh", model=False)

        def en_call(t):  # misaki en G2P: KPipeline.g2p returns (phonemes, tokens)
            return quiet.g2p(t)[0]
    with contextlib.redirect_stderr(io.StringIO()):
        pipe = KPipeline(lang_code=A.lang, repo_id=A.repo, device="cpu", en_callable=en_call)
    # The SAME reading layer the deployment runtime uses (PARADEE_ZH_READING_REV + PARADEE_B1), and it
    # must be the same flag: g2p_consistency compares the two paths character by character, so a
    # one-sided install fails that gate by construction. zh only -- the layer rewrites Mandarin
    # readings, and the en bucket has no 为/地/得 (same lesson as normalize_text).
    if A.lang == "z":
        import g2p_reading, g2p_b1
        if os.environ.get("PARADEE_ZH_READING_REV") == "1":
            g2p_reading.enable(pipe.g2p)
        if g2p_b1.enabled():
            g2p_b1.install(pipe.g2p)
    model = pipe.model.eval()
    ref = pipe.load_voice(A.voice)
    # Same text normalisation the DEPLOYMENT runtime applies (paradee_zh.normalize_text): currency
    # symbols, thousands separators and ISO dates. Without this a corpus rebuild would read "268,000"
    # while the shipped runtime reads "268000", i.e. train/deploy divergence on exactly the patterns the
    # normaliser fixed. NOTE: the shipped 24,022-row corpus predates this line, so ~0.5% of rows carry
    # the old reading until the affected sentences are re-synthesised.
    # `lang=A.lang` is load-bearing: those rewrites emit Mandarin characters (元/到/负), so the English
    # bucket must NOT be normalised ("$ 31 million" -> "31美元 million", "2013 - 2015" -> "2013到2015").
    import paradee_zh
    return (lambda text: pipe.g2p(paradee_zh.normalize_text(text, A.lang))[0]), model, ref


def speed_for(len_ps):
    """Official zh speed_callable (Kokoro-82M-v1.1-zh): <=83 -> 1.0, 83..183 -> linear to 0.8, then *1.1."""
    speed = 0.8 if len_ps > 183 else (1 - (len_ps - 83) / 500 if len_ps > 83 else 1)
    return speed * 1.1


# ----------------------------------------------------------------- segment split
def _split_at(text, puncts):
    parts, buf = [], ""
    for ch in text:
        buf += ch
        if ch in puncts:
            if buf.strip():
                parts.append(buf.strip())
            buf = ""
    if buf.strip():
        parts.append(buf.strip())
    return parts


def _split_mid(text):
    n, mid = len(text), len(text) // 2
    for d in range(mid):                      # prefer a whitespace (word) boundary near the middle
        for i in (mid - d, mid + d):
            if 0 < i < n and text[i] in " \t":
                a, b = text[:i].strip(), text[i:].strip()
                if a and b:
                    return [a, b]
    if n >= 2:
        return [text[:mid].strip(), text[mid:].strip()]
    return [text.strip()]


def segments(text, ps, g2p, max_phon, st, depth=0):
    """Yield (text, ps) pieces with len(ps) <= max_phon, splitting on punctuation then by halving."""
    if not ps:
        return
    if len(ps) <= max_phon:
        yield text, ps
        return
    parts = _split_at(text, SENT_END)
    if len(parts) <= 1:
        parts = _split_at(text, CLAUSE_END)
    if len(parts) <= 1:
        parts = _split_mid(text)
    if len(parts) <= 1 or depth > 12:
        st["overlong"] += 1                    # pathological, no split point at all
        yield text, ps
        return
    for p in parts:
        pps = g2p(p)
        if not pps:
            continue
        if len(pps) < MIN_FRAGMENT_PHON:      # junk fragment from splitting (e.g. "Dr.")
            st["tiny_fragments"] += 1
            continue
        yield from segments(p, pps, g2p, max_phon, st, depth + 1)


# --------------------------------------------------------------------- synthesis
@torch.no_grad()
def synth(model, ref, ps, t_ids, speed):
    """Replicates KModel.forward_with_tokens (with `speed`) but keeps every intermediate."""
    T = len(ps) + 2
    assert 3 <= T <= 512, (T, len(ps))
    assert len(ps) <= HARD_MAX_PHON, len(ps)
    assert all(0 <= i < 178 for i in t_ids), "ids outside the 178 slots (AGENTS.md #1)"
    ids = torch.LongTensor([[0, *t_ids, 0]])
    r = ref[T - 3].reshape(1, -1)            # [1,256] style row indexed by phoneme count (== len(ps)-1)
    L = torch.full((1,), T)
    mask = torch.zeros(1, T, dtype=torch.bool)
    bert_dur = model.bert(ids, attention_mask=(~mask).int())
    d_en = model.bert_encoder(bert_dur).transpose(-1, -2)           # [1,512,T]
    s = r[:, 128:]                                                  # [1,128]
    d = model.predictor.text_encoder(d_en, s, L, mask)              # [1,T,640]
    x, _ = model.predictor.lstm(d)                                  # [1,T,512]
    dur = torch.sigmoid(model.predictor.duration_proj(x)).sum(-1) / speed   # [1,T], actual frames
    pred_dur = torch.round(dur).clamp(min=1).long().squeeze(0)               # [T]
    F = int(pred_dur.sum())
    idx = torch.repeat_interleave(torch.arange(T), pred_dur)
    aln = torch.zeros(T, idx.shape[0])
    aln[idx, torch.arange(idx.shape[0])] = 1
    aln = aln[None]
    en = d.transpose(-1, -2) @ aln                                  # [1,512,F]
    F0, N = model.predictor.F0Ntrain(en, s)                         # [1,2F], [1,2F]
    t_en = model.text_encoder(ids, L, mask)                         # [1,512,T]
    asr = t_en @ aln
    audio = model.decoder(asr, F0, N, r[:, :128]).reshape(-1)       # [S]
    assert tuple(t_en.shape) == (1, 512, T), tuple(t_en.shape)
    assert tuple(F0.shape) == (1, 2 * F) and tuple(N.shape) == (1, 2 * F), (F0.shape, N.shape, F)
    assert audio.shape[0] == SAMPLES_PER_FRAME * F, (audio.shape[0], F)
    return dict(ids=ids.squeeze(0), dur=dur.squeeze(0), pred_dur=pred_dur,
                t_en=t_en.squeeze(0).half(), F0=F0.squeeze(0), N=N.squeeze(0),
                audio=(audio.clamp(-1, 1) * 32767).to(torch.int16))


# ------------------------------------------------------------------------- utils
def pct(lens):
    s = sorted(lens)
    return f"{s[0]}/{s[len(s) // 2]}/{s[-1]}" if s else "-/-/-"


def save_partial(path, rows, meta, next_idx):
    meta = dict(meta, next_idx=next_idx, n_rows=len(rows))
    tmp = path + ".tmp"
    torch.save({"meta": meta, "rows": rows}, tmp)
    os.replace(tmp, path)


def load_partial(path, fp, s0, s1):
    if not os.path.exists(path):
        return [], s0
    obj = torch.load(path, map_location="cpu", weights_only=False)
    meta = obj["meta"]
    if meta.get("fingerprint") != fp or (meta.get("start"), meta.get("end")) != (s0, s1):
        sys.exit(f"ERROR: {path} belongs to a different run/config ({meta}); delete it or use a fresh --out")
    if not (s0 <= meta["next_idx"] <= s1) or meta["n_rows"] != len(obj["rows"]):
        sys.exit(f"ERROR: corrupt partial {path} (meta={meta}, rows={len(obj['rows'])})")
    print(f"  resuming partial {os.path.basename(path)}: {len(obj['rows'])} rows, next sentence {meta['next_idx']}",
          flush=True)
    return obj["rows"], meta["next_idx"]


# -------------------------------------------------------------------------- main
def main(argv=None):
    A = parse_args(argv)
    if A.threads:
        torch.set_num_threads(A.threads)
    cfg = load_store_vocab(os.path.join(ROOT, A.store_config))
    STORE_VOCAB = cfg["vocab"]
    assert cfg["voices"][A.voice_row] == A.voice, \
        f"AGENTS.md #7: voice-row {A.voice_row} is {cfg['voices'][A.voice_row]!r} in {A.store_config}, not {A.voice!r}"
    fp = fingerprint(A)
    sents = load_sents(abs_sents(A))
    lo = min(A.offset, len(sents))
    hi = len(sents) if A.limit is None else min(lo + A.limit, len(sents))
    n_shards = math.ceil((hi - lo) / A.shard) if hi > lo else 0
    os.makedirs(A.out, exist_ok=True)

    en_tag = "en_callable" if A.en_g2p else "no-en_callable"
    print(f"bucket={A.bucket} repo={A.repo} lang={A.lang} voice={A.voice}(row {A.voice_row}) {en_tag} "
          f"speed={'on' if A.speed else 'off'} device=cpu torch_threads={torch.get_num_threads()}", flush=True)
    print(f"sents={len(sents)} [{lo}:{hi}] shard={A.shard} -> {n_shards} shards, out={A.out}\n"
          f"max_phon={A.max_phon} hard_max={HARD_MAX_PHON} store_vocab={len(STORE_VOCAB)}/178 fp={fp}", flush=True)

    g2p, model, ref = make_g2p(A)
    t_vocab = model.vocab
    assert len(t_vocab) == (114 if A.bucket == "en" else 171), (A.bucket, len(t_vocab))

    st = dict(oov=0, skipped_empty=0, tiny_fragments=0, overlong=0, rows=0, segs=0, phons=[],
              first_row=False)
    tot_audio = tot_wall = 0.0
    t_run = time.time()
    done_shards = skipped_shards = 0

    if A.dry_run:  # stats only: G2P + split + OOV + phoneme-length distribution
        for text in sents[lo:hi]:
            if not text:
                st["skipped_empty"] += 1
                continue
            for seg_text, ps in segments(text, g2p(text), g2p, A.max_phon, st):
                bad = [c for c in ps if c not in STORE_VOCAB or c not in t_vocab]
                st["oov"] += len(bad)
                assert not bad, f"OOV {bad!r} text={seg_text!r} ps={ps!r}"
                assert len(ps) <= HARD_MAX_PHON, (len(ps), seg_text)
                st["segs"] += 1
                st["phons"].append(len(ps))
        print(f"\n[dry-run] segments={st['segs']} rows(if synth)={st['segs']} | oov={st['oov']} | "
              f"skipped_sents={st['skipped_empty']} tiny_frag={st['tiny_fragments']} overlong={st['overlong']} | "
              f"ps len min/p50/max={pct(st['phons'])} | >83={sum(x > 83 for x in st['phons'])} "
              f"| >max_phon={sum(x > A.max_phon for x in st['phons'])}", flush=True)
        return 0

    for k in range(n_shards):
        s0, s1 = lo + k * A.shard, min(lo + (k + 1) * A.shard, hi)
        path = os.path.join(A.out, f"shard_{k:04d}.pt")
        mpath, ppath = path + ".meta.json", path + ".partial"   # neither ends in ".pt": the downstream
        # glob `data/teacher/*/shard_*.pt` must never pick up a half-written shard
        if os.path.exists(path):
            if not os.path.exists(mpath):
                sys.exit(f"ERROR: {path} exists without {os.path.basename(mpath)}; refusing to skip an "
                         f"unverified shard. Delete it (or the whole --out dir) to regenerate.")
            meta = json.load(open(mpath, encoding="utf-8"))
            if meta.get("fingerprint") != fp or (meta.get("start"), meta.get("end")) != (s0, s1):
                sys.exit(f"ERROR: {path} was produced by a different run/config ({meta}); "
                         f"delete it or use a fresh --out")
            skipped_shards += 1
            if os.path.exists(ppath):
                os.remove(ppath)
            print(f"[shard {k:04d}] exists ({meta['n_rows']} rows, {meta['audio_s'] / 3600:.2f} h) -> skip", flush=True)
            continue

        rows, next_idx = load_partial(ppath, fp, s0, s1)
        meta = dict(fingerprint=fp, shard=k, bucket=A.bucket, repo=A.repo, lang=A.lang, voice=A.voice,
                    voice_row=A.voice_row, start=s0, end=s1, max_phon=A.max_phon, speed=A.speed,
                    en_g2p=A.en_g2p, store_config=A.store_config)
        sh_audio = 0.0
        sh_phons = []
        t0 = time.time()
        idx = next_idx
        try:
            for idx in range(next_idx, s1):
                seg_rows, seg_audio, seg_phons = [], 0.0, []   # commit only complete sentences
                text = sents[idx]
                ps_all = g2p(text) if text else ""
                if not ps_all:
                    st["skipped_empty"] += 1
                    continue
                for seg_text, ps in segments(text, ps_all, g2p, A.max_phon, st):
                    bad_store = [c for c in ps if c not in STORE_VOCAB]           # AGENTS.md #2
                    bad_teach = [c for c in ps if c not in t_vocab]
                    st["oov"] += len(bad_store) + len(bad_teach)
                    assert not bad_store, f"OOV (student vocab) {bad_store!r} text={seg_text!r} ps={ps!r}"
                    assert not bad_teach, f"OOV (teacher vocab) {bad_teach!r} text={seg_text!r} ps={ps!r}"
                    t_ids = [t_vocab[c] for c in ps]
                    s_ids = [STORE_VOCAB[c] for c in ps]
                    assert t_ids == s_ids, (
                        f"teacher ids != student ids for {seg_text!r}: only the 105 shared vocab rows may be "
                        f"used (a v1.0-only symbol leaked in). ps={ps!r}")
                    assert len(ps) <= HARD_MAX_PHON, (len(ps), seg_text)
                    speed = speed_for(len(ps)) if A.speed else 1.0
                    row = synth(model, ref, ps, t_ids, speed)
                    assert tuple(row["t_en"].shape) == (512, len(ps) + 2), tuple(row["t_en"].shape)
                    row.update(ps=ps, text=seg_text, voice=A.voice_row, lang=A.lang, bucket=A.bucket)
                    seg_rows.append(row)
                    seg_audio += row["audio"].shape[0] / 24000.0
                    seg_phons.append(len(ps))
                    if not st["first_row"]:   # one-off shape report for the first row
                        print(f"  first row: ids{tuple(row['ids'].shape)} dur{tuple(row['dur'].shape)} "
                              f"pred_dur{tuple(row['pred_dur'].shape)} t_en{tuple(row['t_en'].shape)}"
                              f"{row['t_en'].dtype} F0{tuple(row['F0'].shape)} N{tuple(row['N'].shape)} "
                              f"audio{tuple(row['audio'].shape)}{row['audio'].dtype} F={int(row['pred_dur'].sum())}",
                              flush=True)
                        st["first_row"] = True
                rows.extend(seg_rows)
                sh_audio += seg_audio
                sh_phons.extend(seg_phons)
                st["rows"] += len(seg_rows)
                st["segs"] += len(seg_rows)
                st["phons"].extend(seg_phons)
                if A.flush_every and (idx - next_idx + 1) % A.flush_every == 0 and idx + 1 < s1:
                    save_partial(ppath, rows, meta, idx + 1)
        except KeyboardInterrupt:
            if rows:
                save_partial(ppath, rows, meta, idx)
            print(f"\ninterrupted; {len(rows)} rows kept in {os.path.basename(ppath)} (rerun resumes)", flush=True)
            return 130

        meta.update(n_rows=len(rows), n_sents=s1 - s0, audio_s=sh_audio,
                    ps_min=(min(sh_phons) if sh_phons else 0), ps_max=(max(sh_phons) if sh_phons else 0),
                    n_over_83=sum(x > 83 for x in sh_phons))
        if not rows:
            print(f"WARNING: shard {k:04d} has 0 rows (every sentence skipped); writing it anyway so the "
                  f"range is marked done", flush=True)
        tmp = path + ".tmp"
        # meta first, shard second: an existing shard always has its meta, and a shard renamed in
        # without meta can never be mistaken for a complete one
        json.dump(meta, open(mpath + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.replace(mpath + ".tmp", mpath)
        torch.save(rows, tmp)
        os.replace(tmp, path)
        if os.path.exists(ppath):
            os.remove(ppath)
        wall = time.time() - t0
        tot_audio += sh_audio
        tot_wall += wall
        done_shards += 1
        rate = sh_audio / max(wall, 1e-6)
        left = (hi - s1) / 24000.0
        eta = (left / rate / 3600) if rate > 0 else float("nan")
        print(f"[shard {k:04d}] {len(rows)} rows | oov={st['oov']} skipped={st['skipped_empty']} "
              f"tiny_frag={st['tiny_fragments']} overlong={st['overlong']} | ps len {pct(sh_phons)} "
              f"(>83: {sum(x > 83 for x in sh_phons)}/{len(sh_phons)}) | audio {sh_audio / 3600:.3f} h | "
              f"{wall:.0f}s = {rate:.2f}x RT | cum {tot_audio / 3600:.2f} h @ {tot_audio / tot_wall:.2f}x RT | "
              f"ETA {eta:.1f} h | saved {path}", flush=True)

    print(f"\nDONE {done_shards} shard(s) written, {skipped_shards} skipped | {st['rows']} rows | "
          f"oov={st['oov']} | skipped_sents={st['skipped_empty']} tiny_frag={st['tiny_fragments']} "
          f"overlong={st['overlong']} | ps len {pct(st['phons'])} | audio {tot_audio / 3600:.2f} h | "
          f"wall {time.time() - t_run:.0f}s | {tot_audio / max(tot_wall, 1e-6):.2f}x RT", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
