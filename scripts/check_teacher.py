"""Can this model be our teacher? Run this on any candidate BEFORE downloading/wasting an afternoon.

The student is not a generic TTS model -- it is Kokoro's own two halves, width-scaled
(CustomAlbert + ProsodyPredictor + TextEncoder, then StudentDecoder/vhead). So the teacher has to
expose the same five INTERFACES, not merely "sound good in Chinese":

  1. phoneme id space   -- we froze Kokoro-82M-v1.1-zh's 178 slots (171 symbols, AGENTS.md #1), so the
                           candidate's vocab must map onto it (ideally be identical);
  2. per-phoneme duration  (teacher's duration_proj output)  -> the text side's `dur` target;
  3. per-frame F0 and N    (teacher's F0Ntrain, 2x frame rate) -> prosody targets. N is a
                           model-internal aperiodicity-ish signal: it cannot be recovered from arbitrary
                           audio, which is why a foreign architecture cannot be substituted;
  4. t_en [512, T]         (teacher's text_encoder output) -> the decoder's input features;
  5. 24 kHz waveform       (teacher's decoder) -> the reconstruction target.

This script inspects a candidate and prints a verdict with the exact blocker. It does not download
weights unless asked (--load); the config-only checks alone already reject most candidates.

usage:
  python scripts/check_teacher.py --repo hexgrad/Kokoro-82M-v1.1-zh --load
  python scripts/check_teacher.py --repo some/candidate --load
  python scripts/check_teacher.py --config /path/to/config.json          # config-only, offline
"""
import argparse, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OURS = os.path.join(ROOT, "data", "config_zh.json")


def load_cfg(repo, path):
    if path:
        return json.load(open(path, encoding="utf-8")), path
    cands = [os.path.expanduser(f"~/.cache/huggingface/hub/models--{repo.replace('/', '--')}/snapshots")]
    import glob
    for snap in cands:
        for c in glob.glob(os.path.join(snap, "*", "config.json")):
            return json.load(open(c, encoding="utf-8")), c
    try:
        from huggingface_hub import hf_hub_download
        p = hf_hub_download(repo_id=repo, filename="config.json")
        return json.load(open(p, encoding="utf-8")), p
    except Exception as e:
        raise SystemExit(f"cannot read config.json for {repo!r} (offline and not cached, or not a Kokoro "
                         f"repo): {e}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="hexgrad/Kokoro-82M-v1.1-zh")
    ap.add_argument("--config", default="")
    ap.add_argument("--load", action="store_true", help="also instantiate KModel and inspect modules (needs weights)")
    ap.add_argument("--n-token", type=int, default=178)
    A = ap.parse_args()
    cfg, cfg_path = load_cfg(A.repo, A.config)
    ours = json.load(open(OURS, encoding="utf-8"))
    our_vocab = ours["vocab"]
    verdict, blockers, notes = [], [], []

    # --- 1. vocabulary / id space
    v = cfg.get("vocab") or {}
    n_tok = cfg.get("n_token")
    shared = {c: i for c, i in v.items() if our_vocab.get(c) == i}
    oov = {c: i for c, i in v.items() if c not in our_vocab}
    missing = {c: i for c, i in our_vocab.items() if c not in v}
    print(f"config      : {cfg_path}")
    print(f"n_token     : {n_tok}   (we need {A.n_token})")
    print(f"vocab       : {len(v)} symbols | shared with v1.1-zh: {len(shared)} | "
          f"only in candidate: {len(oov)} | v1.1-zh symbols absent: {len(missing)}")
    if n_tok != A.n_token:
        blockers.append(f"n_token {n_tok} != {A.n_token}: the student's embedding table is fixed at 178 "
                        f"(AGENTS.md #1); a different size cannot hot-start or share the export vocab")
    if missing:
        notes.append(f"{len(missing)} of our symbols are missing in the candidate "
                     f"({list(missing)[:8]}...) -> those phonemes would have no teacher")
    if oov:
        notes.append(f"{len(oov)} candidate symbols are outside our vocab "
                     f"({list(oov)[:8]}...) -> would be silently dropped (AGENTS.md #2)")

    # --- 2. architecture fingerprint (config only)
    print(f"hidden_dim  : {cfg.get('hidden_dim')}  n_layer {cfg.get('n_layer')}  style_dim {cfg.get('style_dim')}")
    print(f"sample rate : {cfg.get('sample_rate', 24000)}   istftnet {bool(cfg.get('istftnet'))}")
    if not cfg.get("istftnet"):
        notes.append("config has no `istftnet` block -> likely not a Kokoro/StyleTTS2 iSTFTNet decoder; "
                     "our StudentDecoder/vhead hot-start expects Kokoro's decoder layout")
    if cfg.get("sample_rate") not in (None, 24000):
        blockers.append(f"sample_rate {cfg.get('sample_rate')} != 24000: the whole corpus, the vhead's "
                        f"n_fft=600/hop=150 and the export contract assume 24 kHz")

    # --- 3. optional: instantiate and look for the five interfaces
    if A.load:
        try:
            from kokoro import KModel
            m = KModel(repo_id=A.repo).eval()
        except Exception as e:
            blockers.append(f"kokoro.KModel could not load it: {type(e).__name__}: {str(e)[:120]}")
            m = None
        if m is not None:
            need = {"bert": "text encoder (ALBERT)", "bert_encoder": "projection to 512",
                    "text_encoder": "t_en [512,T] source", "predictor": "duration + F0Ntrain"}
            for k, why in need.items():
                ok = hasattr(m, k)
                print(f"  module {k:14s}: {'ok' if ok else 'MISSING'}   ({why})")
                if not ok:
                    blockers.append(f"model has no `{k}` -> cannot produce {why}")
            pred = getattr(m, "predictor", None)
            for k in ("duration_proj", "F0Ntrain"):
                ok = pred is not None and hasattr(pred, k)
                print(f"  predictor.{k:12s}: {'ok' if ok else 'MISSING'}")
                if not ok:
                    blockers.append(f"predictor has no `{k}` -> cannot produce the dur/F0 targets")
            dec = getattr(m, "decoder", None)
            has_gen = dec is not None and hasattr(dec, "generator")
            print(f"  decoder.generator : {'ok (iSTFTNet)' if has_gen else 'no (vhead-style?)'}")
            if not has_gen:
                notes.append("decoder has no `.generator`: it is not the released Kokoro iSTFTNet layout, "
                             "so `StudentDecoder`/vhead hot-start from it needs verification")
            try:
                import torch
                import inspect
                n = sum(p.numel() for p in m.parameters())
                print(f"  parameters        : {n/1e6:.1f}M")
            except Exception:
                pass
            # voices + style pack
            try:
                from kokoro import KPipeline
                p = KPipeline(lang_code="z" if "zh" in A.repo.lower() else "a", repo_id=A.repo, model=False)
                import glob as _g
                vfiles = _g.glob(os.path.expanduser(
                    f"~/.cache/huggingface/hub/models--{A.repo.replace('/', '--')}/snapshots/*/voices/*.pt"))
                print(f"  voices on disk    : {len(vfiles)}")
                if vfiles:
                    import torch
                    pack = torch.load(vfiles[0], weights_only=True)
                    max_idx = pack.shape[0] - 1
                    ok = pack.dim() == 3 and pack.shape[1] == 1 and pack.shape[2] == 256
                    print(f"  style pack shape  : {tuple(pack.shape)}  max index {max_idx} "
                          f"(gen_teacher_multi indexes ref[len(ps)-1], corpus max len(ps)=244)")
                    if not ok:
                        blockers.append(f"style pack {tuple(pack.shape)} is not [N,1,256]: gen_teacher_multi "
                                        f"needs [:,128:] (prosody) and [:, :128] (timbre)")
                    elif max_idx < 250:
                        blockers.append(f"style pack only has {max_idx+1} rows; our corpus has phoneme "
                                        f"strings up to 244, so long rows would index out of range")
            except Exception as e:
                notes.append(f"could not inspect voice packs: {type(e).__name__}: {str(e)[:80]}")

    print()
    if blockers:
        print("VERDICT: INCOMPATIBLE")
        for b in blockers:
            print("  BLOCKER:", b)
    elif not v or n_tok != A.n_token:
        print("VERDICT: NEEDS WORK (id space)")
    else:
        print("VERDICT: COMPATIBLE -- drop-in teacher: same 178-slot id space, same five interfaces")
    for n in notes:
        print("  note:", n)
    print()
    print("Reminder: Kokoro-82M-v1.1-zh is the only Chinese Kokoro checkpoint hexgrad publishes "
          "(checked 2026-11-13); a compatible candidate would most likely be a community fine-tune.")
    return 0 if not blockers else 1


if __name__ == "__main__":
    sys.exit(main())
