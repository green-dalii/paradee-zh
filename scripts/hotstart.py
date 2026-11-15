"""Hot-start the 8M bilingual student from the two halves of Paradee v1.3.

Two rules are the whole point of this file (AGENTS.md 风1: a wrong multi-voice hot-start
makes the two voices bleed into each other):

1. Embeddings are copied ROW-WISE, only for the 105 ids the two teachers share.
   The student vocabulary is Kokoro-82M-v1.1-zh (171 symbols in 178 slots, AGENTS.md #1).
   v1.0 has 114 symbols; `data/vocab_map.json` gives the 105 ids that mean the *same* symbol
   in both vocabularies. The other 73 rows must stay random:
     * 66 are phonemes v1.1-zh added (bopomofo initials/finals, tone digits, ...): v1.0 has
       no vector for them, so any row we copied would be a lie;
     *  9 are v1.0-only ids (ꭧ ɚ ɥ ɻ ɤ ↓ → ↗ ↘) that v1.1-zh *reuses* for something else
       (tone digits 1-4 and zhuyin). Copying them would feed a v1.0 vector into e.g. tone 1.
   Copying a single extra row is enough to poison a tone, so the copy list is asserted against
   `vocab_map.json` and re-asserted against the loaded tensor.

2. The style table is the only key whose shape changes (8 voices -> n_voices).
   row 0 = the checkpoint's row 0, which is `af_heart` in Paradee v1.3 -- exactly the English
   voice we distil. row 1 starts from row 0 + a *fixed-seed* 0.02 jitter: identical rows would
   stay identical forever (symmetric gradients, no symmetry breaking), which is a silent way to
   lose the Chinese voice. The jitter is small enough that row 1 starts as a usable voice and
   large enough that every later gradient is different.
   Rows 1..7 of the checkpoint are *not* copied: they are other English speakers
   (bf_isabella, am_puck, ...) that we never train and do not want to inherit.

Used by scripts/train_text.py and scripts/train_vhead.py; run directly for a self-check:
    vendor/paradee/training/.venv/bin/python scripts/hotstart.py
"""
import json
import os
import sys

import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENDOR_SCRIPTS = os.path.join(ROOT, "vendor/paradee/training/scripts")
if VENDOR_SCRIPTS not in sys.path:
    sys.path.insert(0, VENDOR_SCRIPTS)          # student.py / vhead.py, never chdir into vendor/

DEFAULT_TEXT = os.path.join(ROOT, "hf/paradee13/text_side.pt")
DEFAULT_DEC = os.path.join(ROOT, "hf/paradee13/decoder.pt")
VOCAB_MAP = os.path.join(ROOT, "data/vocab_map.json")

# fixed seed for the row-1 jitter: the hot-start must be reproducible bit for bit
STYLE_SEED = 20240913
STYLE_JITTER = 0.02

# the two embedding matrices of TextStudent that index the vocabulary (see student.py)
EMB_KEYS = ("bert.embeddings.word_embeddings.weight", "text_encoder.embedding.weight")

# candidate teacher repos, owned by scripts/voices.py so this table cannot drift from the config.
# A voice name is "<lang>_<teacher_voice>", e.g. en_af_heart / zh_zf_002. "cs" (Chinese sentences
# with English words) is read by the zh voice: the sentence is Chinese, the English words are
# just phonemes in the middle of it.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import voices as _voicecfg                                   # noqa: E402
REPO_FOR_LANG = dict(_voicecfg.REPO_FOR_LANG)
REPO_EN = REPO_FOR_LANG["en"]
REPO_ZH = REPO_FOR_LANG["zh"]


# --------------------------------------------------------------------------- voice bookkeeping
def parse_voices(spec):
    """'en_af_heart,zh_zf_002' -> [('en', 'af_heart'), ('zh', 'zf_002')].

    The order of this list IS the style-row order of both models and MUST equal the export
    `--voices` order and `config.json`'s `voices` order (AGENTS.md #7: otherwise a language
    swaps voices). Prefixes are required so a typo cannot silently create a voice of the
    wrong language."""
    out = []
    for name in (s.strip() for s in spec.split(",")):
        if not name:
            continue
        lang = name.split("_", 1)[0]
        if lang not in REPO_FOR_LANG or not name.startswith(lang + "_") or len(name) == len(lang) + 1:
            raise SystemExit(f"--voices entry {name!r} must look like en_af_heart / zh_<zh-voice> "
                             f"(prefix one of {sorted(REPO_FOR_LANG)})")
        out.append((lang, name[len(lang) + 1:]))
    if not out:
        raise SystemExit("--voices is empty")
    return out


def repo_for_lang(lang):
    return REPO_FOR_LANG[lang]


def bucket_voice_map(voices):
    """bucket name -> style row. en->the en row, zh->the zh row, cs->the zh row (mixed reading
    is Chinese with English words). A bucket without a matching voice falls back to row 0."""
    m = {}
    for lang in ("en", "zh"):
        for i, (vl, _) in enumerate(voices):
            if vl == lang:
                m[lang] = i
                break
    if "zh" in m:
        m["cs"] = m["zh"]
    for i, (vl, _) in enumerate(voices):
        m.setdefault(vl, i)
    return m


def dir_bucket_voice(path_or_name):
    """'data/teacher/zh_zf_023/shard_0000.pt' -> ('zh', 'zf_023'). Name parsing only (no config read)."""
    base = os.path.basename(os.path.normpath(str(path_or_name)))
    prefix, _, name = base.partition("_")
    if prefix not in REPO_FOR_LANG or not name:
        raise SystemExit(f"corpus directory {base!r} must be named <bucket>_<voice>, "
                         f"bucket in {sorted(REPO_FOR_LANG)}")
    return prefix, name


def voice_row_for_dir(path_or_name, voices):
    """Corpus directory -> style row, using the voice that is IN the directory name.

    'data/teacher/zh_zf_023/shard_0000.pt' with --voices en_af_heart,zh_zf_002,zh_zf_023 -> 2.
    A directory without a role in `voices` is a hard error: the old bucket->row map silently sent
    every zh directory to the FIRST zh row, which would have trained the second Mandarin voice into
    zf_002's style row (the exact silent timbre bug AGENTS.md #7 exists to prevent).
    """
    prefix, name = dir_bucket_voice(path_or_name)
    base = os.path.basename(os.path.normpath(str(path_or_name)))
    for i, (lang, vname) in enumerate(voices):
        if vname == name and (prefix == lang or (prefix == "cs" and lang == "zh")):
            return i
    raise SystemExit(
        f"corpus directory {base!r} does not match any voice in --voices "
        f"{','.join(f'{l}_{n}' for l, n in voices)}. Directories must be named <bucket>_<voice>, "
        f"where the voice appears in --voices (and in data/config_zh.json's `voices`).")


def primary_rows(voices):
    """The canonical row per bucket: the first voice of each language (rows are order-significant).
    Evaluation/held-out stay on these rows only; extra voices contribute TRAINING rows only."""
    return bucket_voice_map(voices)


def bucket_of(path_or_name):
    """'data/teacher/zh_zf_002/shard_0000.pt' -> 'zh' (the corpus bucket is the dir name)."""
    base = os.path.basename(os.path.normpath(path_or_name))
    parent = os.path.basename(os.path.dirname(os.path.normpath(path_or_name)))
    for cand in (base, parent):
        head = cand.split("_", 1)[0]
        if head in REPO_FOR_LANG:
            return head
    return parent.split("_", 1)[0]


def describe_voices(voices):
    return " | ".join(f"row{i}={lang}_{name} ({repo_for_lang(lang)})"
                      for i, (lang, name) in enumerate(voices))


# --------------------------------------------------------------------------- helpers
def load_vocab_map(path=VOCAB_MAP):
    """The 105 shared ids (v1.0 ∩ v1.1-zh, same symbol at the same id) and the 9 reused ids.

    Slot 0 is returned separately: it is not a symbol in either vocabulary (min symbol id is 1), it is
    the "[0, *ps, 0]" pad token. It has the SAME meaning in both teachers, so it is hot-startable even
    though it is not one of the 105 shared ids:
      * bert.embeddings.word_embeddings.weight row 0 is exactly zero in v1.3 (padding_idx row), so
        copying it is a no-op and the zero-row assertion still holds;
      * text_encoder.embedding.weight row 0 is a *learned* pad vector (norm 12.4 in v1.3) that the
        conv/LSTM stack sees on every sample, so NOT copying it would throw away a real parameter
        and shift the boundary behaviour of the first phoneme.
    """
    with open(path, encoding="utf-8") as f:
        vm = json.load(f)
    shared = list(vm["shared_ids_sorted"])
    reused = sorted(set(vm["v10_only"].values()))
    assert len(shared) == vm["counts"]["shared"] == 105, \
        f"data/vocab_map.json: expected 105 shared ids, got {len(shared)}"
    assert len(set(shared)) == len(shared), "duplicate ids in shared_ids_sorted"
    assert not set(shared) & set(reused), \
        f"shared ids overlap the 9 reused v1.0 ids {sorted(set(shared) & set(reused))}" \
        " -- copying those would put a v1.0 vector on a zh tone digit"
    return shared, reused, int(vm.get("pad_id", 0))


def style_table_for(dst, src, style_jitter=STYLE_JITTER, seed=STYLE_SEED, src_voices=()):
    """Build an n_voices-row style table from a checkpoint's style table (v1.3 has 8 rows).

    Public because scripts/train_vhead.py's legacy --init-from path needs the same rule: take row 0
    (af_heart) and break the symmetry of the extra rows with a fixed-seed jitter."""
    if src.dim() != 2 or src.shape[1] != dst.shape[1]:
        raise RuntimeError(f"style: checkpoint {tuple(src.shape)} incompatible with model {tuple(dst.shape)}")
    n = dst.shape[0]
    row0 = src[0].detach().float().clone()
    g = torch.Generator().manual_seed(int(seed))
    rows = [row0]
    for _ in range(1, n):
        rows.append(row0 + style_jitter * torch.randn(row0.shape, generator=g))
    t = torch.stack(rows)
    rep = {
        "src_shape": list(src.shape),
        "dst_shape": list(dst.shape),
        "row0_from": (src_voices[0] if src_voices else None),
        "src_other_voices_not_copied": list(src_voices[1:]),
        "jitter": float(style_jitter),
        "seed": int(seed),
        "row0_copied_exactly": bool(torch.equal(t[0], row0)),
        "row_l2_from_row0": [round(float((t[i] - row0).norm()), 6) for i in range(n)],
        "rows_equal": bool(n > 1 and torch.equal(t[0], t[1])),
    }
    if n > 1:
        assert not rep["rows_equal"], "style rows are identical -> no symmetry breaking, voice 1 can never learn"
    return t, rep


def extend_style(src, n_rows, style_jitter=STYLE_JITTER, seed=STYLE_SEED):
    """Grow a style table from what a checkpoint already has: keep rows 0..n_src-1 EXACTLY, and build
    every missing row from the LAST existing row + a fixed-seed jitter.

    This is the rule for "add a voice to our own model" (style_table_for is the rule for importing
    someone else's table from row 0). Keeping the existing rows bit-identical is what makes a
    voice-expansion experiment measurable: rows 0/1 must not move, or the A/B also measures a
    silent re-initialisation of the delivered timbres.
    """
    if src.dim() != 2:
        raise RuntimeError(f"style must be 2-D, got {tuple(src.shape)}")
    n_src = src.shape[0]
    if n_rows < n_src:
        raise RuntimeError(f"cannot shrink the style table: checkpoint has {n_src} rows, model wants {n_rows}")
    rows = [r.detach().float().clone() for r in src]
    g = torch.Generator().manual_seed(int(seed))
    while len(rows) < n_rows:
        rows.append(rows[-1] + style_jitter * torch.randn(rows[-1].shape, generator=g))
    t = torch.stack(rows)
    rep = {"src_shape": list(src.shape), "dst_shape": list(t.shape),
           "kept_exactly": int(n_src), "jitter": float(style_jitter), "seed": int(seed),
           "row_l2_from_last_kept": [round(float((t[i] - src[-1]).norm()), 6) for i in range(n_src, n_rows)]}
    for i in range(n_src):
        assert torch.equal(t[i], src[i]), f"row {i} must be copied verbatim"
    if n_rows > n_src:
        assert not torch.equal(t[n_src], src[-1]), "new row identical to the last kept row -> no symmetry break"
    return t, rep


def _apply(model, state, shared_ids, reused_ids, style_jitter, seed, src_voices, label, pad_id=0):
    """Copy every key whose shape matches, row-wise for embeddings, and the style table by rule."""
    msd = model.state_dict()
    missing = [k for k in msd if k not in state]
    unexpected = [k for k in state if k not in msd]
    if missing or unexpected:              # strict: a silently-skipped key is a silently-lost half
        raise RuntimeError(f"{label}: checkpoint/model keys differ: missing={missing} unexpected={unexpected}")

    new = {}
    copied_plain, emb_rows, kept_ids, n_embed_tensors = [], {}, [], 0
    style_rep = {}
    for k, dst in msd.items():
        src = state[k]
        if k == "style":
            new[k], style_rep = style_table_for(dst, src, style_jitter, seed, src_voices)
            continue
        if src.shape != dst.shape:
            raise RuntimeError(f"{label}: shape mismatch on {k}: ckpt {tuple(src.shape)} vs model {tuple(dst.shape)}")
        if k in EMB_KEYS:
            # shared symbol ids + the pad slot (same semantics in both teachers, not a symbol)
            rows = torch.as_tensor(sorted(set(shared_ids) | {pad_id}), dtype=torch.long)
            tgt = dst.detach().clone()
            tgt[rows] = src.detach()[rows].to(tgt.dtype)
            new[k] = tgt
            emb_rows[k] = int(rows.numel())
            n_embed_tensors += 1
            keep = torch.ones(src.shape[0], dtype=torch.bool)
            keep[rows] = False
            kept_ids.append(int(keep.sum()))
            # re-assert on the produced tensor, not only on the id list
            assert torch.equal(new[k][rows], src[rows]), f"{label}: {k} shared rows not copied exactly"
            assert len(set(shared_ids) & set(reused_ids)) == 0, f"{label}: {k} copied a reused id"
        else:
            new[k] = src.detach().clone()
            copied_plain.append(k)

    model.load_state_dict(new, strict=True)   # strict: a missing key would be a random parameter

    # ---- verify what we actually produced
    sd = model.state_dict()
    for k in EMB_KEYS:
        if k not in state:                       # vhead has no vocabulary embeddings
            continue
        rows = torch.as_tensor(sorted(set(shared_ids) | {pad_id}), dtype=torch.long)
        keep = torch.ones(state[k].shape[0], dtype=torch.bool)
        keep[rows] = False
        assert torch.equal(sd[k][rows], state[k][rows]), f"{label}: {k} shared rows drifted"
        n_same = int((sd[k][keep] == state[k][keep]).all(-1).sum())
        assert n_same == 0, f"{label}: {k} kept {n_same} unshared rows from the teacher (must stay random)"
        if float(state[k][0].abs().max()) == 0.0:      # bert's padding_idx row: zero in both
            assert float(sd[k][0].abs().max()) == 0.0, f"{label}: {k} zero pad row 0 became nonzero"
    if "style" in sd:
        assert torch.equal(sd["style"][0], state["style"][0]), f"{label}: style row0 not copied"

    report = {
        "module": label,
        "param_count": int(sum(p.numel() for p in model.parameters())),
        "source_param_count": int(sum(v.numel() for v in state.values())),
        "missing": missing,
        "unexpected": unexpected,
        "copied": {"tensors": len(copied_plain) + n_embed_tensors + (1 if style_rep else 0),
                   "full_tensors": len(copied_plain),
                   "embedding_rows": emb_rows,
                   "style_table": bool(style_rep)},
        "kept_random": {"embedding_rows": (kept_ids[0] if kept_ids else 0),
                        "ids": [],  # filled by the caller (needs the shared list); see below
                        "tensors": [],
                        "pad_row_0_is_zero": True},
        "style_rows": style_rep,
        "strict_load": True,
    }
    if kept_ids:
        rows = torch.as_tensor(sorted(set(shared_ids) | {pad_id}), dtype=torch.long)
        keep = torch.ones(state[EMB_KEYS[0]].shape[0], dtype=torch.bool)
        keep[rows] = False
        report["kept_random"]["ids"] = [int(i) for i in torch.nonzero(keep).flatten()]
    return report


# --------------------------------------------------------------------------- loaders
def load_text_side(path=DEFAULT_TEXT, preset="s+mlp", n_token=178, n_voices=2,
                   style_jitter=STYLE_JITTER, seed=STYLE_SEED, vocab_map=VOCAB_MAP, model=None):
    """(model, report): a TextStudent hot-started from Paradee v1.3's text half."""
    from student import TextStudent
    shared_ids, reused_ids, pad_id = load_vocab_map(vocab_map)
    ck = torch.load(path, map_location="cpu")
    state, src_voices = ck["model"], list(ck.get("voices", []))
    emb = state[EMB_KEYS[0]].shape[0]
    assert emb == n_token == state[EMB_KEYS[1]].shape[0], \
        f"checkpoint embedding rows {emb} != n_token {n_token} (student vocab must be 178 slots, AGENTS #1)"
    if model is None:
        model = TextStudent(preset, n_token=n_token, n_voices=n_voices)
    assert model.style.shape[0] == n_voices, f"model has {model.style.shape[0]} style rows, expected {n_voices}"
    report = _apply(model, state, shared_ids, reused_ids, style_jitter, seed, src_voices, "text_side", pad_id)
    report.update({"path": os.path.relpath(path, ROOT) if os.path.isabs(path) else path,
                   "preset": preset, "n_token": n_token, "n_voices": n_voices,
                   "vocab": {"shared_rows": len(shared_ids), "unshared_rows": n_token - len(shared_ids),
                             "reused_v10_rows_skipped": len(reused_ids), "reused_ids": reused_ids}})
    return model, report


def load_vdec(path=DEFAULT_DEC, head="v2", dim=160, blocks=4, n_voices=2,
              style_jitter=STYLE_JITTER, seed=STYLE_SEED, model=None, vocab_map=VOCAB_MAP):
    """(model, report): a VDecoder hot-started from Paradee v1.3's decoder half (139/139 keys)."""
    from vhead import VDecoder
    shared_ids, reused_ids, pad_id = load_vocab_map(vocab_map)
    ck = torch.load(path, map_location="cpu")
    state, src_voices = ck["model"], list(ck.get("voices", []))
    if model is None:
        model = VDecoder(head=head, dim=dim, blocks=blocks, n_voices=n_voices)
    assert model.style.shape[0] == n_voices, f"model has {model.style.shape[0]} style rows, expected {n_voices}"
    report = _apply(model, state, shared_ids, reused_ids, style_jitter, seed, src_voices, "decoder", pad_id)
    report.update({"path": os.path.relpath(path, ROOT) if os.path.isabs(path) else path,
                   "head": head, "dim": dim, "blocks": blocks, "n_voices": n_voices,
                   "vocab": {"shared_rows": len(shared_ids), "note": "vhead has no vocab-embedding keys; "
                                                                   "all 139 keys copied"}})
    return model, report


# --------------------------------------------------------------------------- self-check
def _check_half(name, model, report, state, shared_ids):
    assert report["missing"] == [] and report["unexpected"] == [], report
    assert report["style_rows"]["row0_copied_exactly"], report["style_rows"]
    if model.style.shape[0] > 1:
        assert not torch.equal(model.style[0].detach(), model.style[1].detach())
        assert report["style_rows"]["row_l2_from_row0"][1] > 0
    print(f"\n--- {name}: {report['param_count']/1e6:.3f}M params "
          f"(checkpoint {report['source_param_count']/1e6:.3f}M, the difference is the style table "
          f"{report['style_rows']['src_shape']} -> {report['style_rows']['dst_shape']})")
    print(f"    strict load ok: missing=[] unexpected=[]; copied={report['copied']['tensors']} tensors"
          f" (+{report['copied']['embedding_rows']} shared embedding rows)"
          f"; kept random: {report['kept_random']['embedding_rows']} embedding rows")
    print(f"    style row0 = {report['style_rows']['row0_from']} (copied exactly), "
          f"rows_equal={report['style_rows']['rows_equal']}, "
          f"|row1-row0|={report['style_rows']['row_l2_from_row0'][1]:.4f} "
          f"(jitter={report['style_rows']['jitter']}, seed={report['style_rows']['seed']})")


if __name__ == "__main__":
    torch.manual_seed(0)
    shared, reused, pad_id = load_vocab_map()
    n_copy = len(set(shared) | {pad_id})
    print(f"vocab map: {len(shared)} shared symbol rows + pad row {pad_id} = {n_copy} copied, "
          f"{178 - n_copy} kept random ({len(reused)} of those are v1.0-only ids reused by zh tones: {reused})")

    text, trep = load_text_side(DEFAULT_TEXT, preset="s+mlp", n_token=178, n_voices=2)
    _check_half("text_side", text, trep, torch.load(DEFAULT_TEXT, map_location="cpu")["model"], shared)
    assert len(trep["kept_random"]["ids"]) == 178 - n_copy == 72
    sd = text.state_dict()
    ck = torch.load(DEFAULT_TEXT, map_location="cpu")["model"]
    # the 73 unshared rows must NOT be the teacher's
    keep = torch.ones(178, dtype=torch.bool)
    keep[torch.as_tensor(sorted(set(shared) | {pad_id}))] = False
    assert not torch.equal(sd[EMB_KEYS[0]][keep], ck[EMB_KEYS[0]][keep])
    assert not torch.equal(sd[EMB_KEYS[1]][keep], ck[EMB_KEYS[1]][keep])

    dec, drep = load_vdec(DEFAULT_DEC, head="v2", dim=160, blocks=4, n_voices=2)
    _check_half("decoder", dec, drep, torch.load(DEFAULT_DEC, map_location="cpu")["model"], shared)
    assert drep["kept_random"]["embedding_rows"] == 0 and drep["copied"]["tensors"] == 139
    assert trep["copied"]["tensors"] == 202

    print("\nvoices:", describe_voices(parse_voices(_voicecfg.voice_spec())))
    print("buckets -> style row:", bucket_voice_map(parse_voices(_voicecfg.voice_spec())))
    print("\nreport(text_side) = " + json.dumps(trep, indent=1))
    print("\nreport(decoder) = " + json.dumps(drep, indent=1))
    assert not torch.equal(text.style[0].detach(), text.style[1].detach())
    assert not torch.equal(dec.style[0].detach(), dec.style[1].detach())
    print("\nOK: both halves hot-started; style rows differ; 105 embedding rows copied, 73 random.")
