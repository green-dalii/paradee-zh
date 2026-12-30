#!/usr/bin/env python3
"""Rebuild ShuoTTS v3.1-rc2 S3 feature pack with generalized rc2 G2P (`R` erhua, full-sentence CS context, `调/铺/和`, CamelCase).

Preserves exact 93.75 Hz 100-Mel tensors and `mel_mean`/`mel_std` from `data/v31_s3_features/`
(zero redundant Mel re-extraction on the 10,466 existing rows), updates `ids` & `char_ids`
for every utterance affected by rc2 frontend rules, and rescues 11 verified 0%-pronunciation-error
Beijing erhua teacher WAVs from `data/v31_targeted_corpus/rejected.jsonl` that had been rejected
only by ASR homophone/erhua-deletion false positives.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import soundfile as sf
import torch

ROOT = Path(__file__).resolve().parent.parent.parent
for _sp in (str(ROOT / "scripts/train"), str(ROOT / "scripts")):
    if _sp not in sys.path:
        sys.path.insert(0, _sp)

from v25_g2p import V25G2P
from v25_prepare_s3_dataset import trim_outer_silence
from v25_vocos_quant_audit import extract_vocos_mel, load_vocos24k

R_TOKEN_ID = 34  # vocab['R'] == 34

# Verified 0%-pronunciation-error Beijing erhua WAVs rejected only for homophone (得/的, 她/他, 顿/炖, 清/青, 托/拖, 心/新)
# or Paraformer-zh dropping authentic retroflex `儿` (转一圈儿->转一圈, 小孩儿->小孩, 绕弯儿->绕弯, 有点儿->有点).
RESCUED_ERHUA_IDS = {
    "v31_zh_core_0000",
    "v31_zh_core_0001",
    "v31_zh_core_0006",
    "v31_zh_core_0008",
    "v31_zh_core_0010",
    "v31_zh_core_0011",
    "v31_zh_core_0013",
    "v31_zh_core_0015",
    "v31_zh_core_0018",
    "v31_zh_core_0038",
    "v31_zh_core_0055",
}

_AFFECTED_RE = re.compile(r"[儿调铺和A-Za-z]")


def load_text_lookup() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for p, key_field in [
        (ROOT / "data/v25_s3v2_features/golden_manifest.jsonl", "uid"),
        (ROOT / "data/v31_targeted_corpus/golden_manifest.jsonl", "id"),
    ]:
        for ln in p.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            k = r.get(key_field) or r.get("id")
            if k:
                out[k] = r
    return out


def rephonemize_split(
    split_dict: dict,
    texts: dict[str, dict],
    g2p: V25G2P,
    split_name: str,
) -> tuple[list[dict], dict]:
    items_out: list[dict] = []
    n_updated = 0
    n_changed = 0
    n_r_rows = 0
    n_r_toks = 0
    n_missing = 0

    for it in split_dict["items"]:
        d = dict(it)
        uid = d["id"]
        meta = texts.get(uid)
        if meta is None:
            n_missing += 1
        else:
            txt = str(meta.get("teacher_text") or meta.get("raw_text") or "").strip()
            if txt and _AFFECTED_RE.search(txt):
                lang = "en" if d["bucket"] == "en" else "zh"
                ps, tids, cids = g2p.phonemize(txt, lang)
                if len(tids) <= 252 and int(d["mel"].shape[1]) >= len(tids) + 2:
                    old_ids = d["ids"]
                    new_ids = torch.tensor(tids, dtype=torch.int16)
                    new_cids = torch.tensor(cids, dtype=torch.int16)
                    if old_ids.shape != new_ids.shape or not torch.equal(old_ids, new_ids):
                        n_changed += 1
                    d["ids"] = new_ids
                    d["char_ids"] = new_cids
                    n_updated += 1

        r_cnt = int((d["ids"] == R_TOKEN_ID).sum().item())
        d["has_erhua"] = r_cnt > 0
        if r_cnt > 0:
            n_r_rows += 1
            n_r_toks += r_cnt
        items_out.append(d)

    stats = {
        "split": split_name,
        "total": len(items_out),
        "missing_text": n_missing,
        "checked_affected": n_updated,
        "ids_changed": n_changed,
        "rows_with_R": n_r_rows,
        "total_R_tokens": n_r_toks,
    }
    return items_out, stats


def extract_rescued_erhua(g2p: V25G2P) -> list[dict]:
    rej_p = ROOT / "data/v31_targeted_corpus/rejected.jsonl"
    if not rej_p.exists():
        return []
    _vocos, fb = load_vocos24k(ROOT / ".tmp/vocos24k/pytorch_model.bin")
    rescued: list[dict] = []
    for ln in rej_p.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        r = json.loads(ln)
        if r.get("id") not in RESCUED_ERHUA_IDS:
            continue
        wav_p = Path(r["wav"])
        if not wav_p.exists():
            continue
        wav, sr = sf.read(str(wav_p), dtype="float32")
        if wav.ndim > 1:
            wav = wav.mean(axis=1)
        assert sr == 24000, f"Unexpected sr={sr}"
        wav = trim_outer_silence(wav, sr=24000)
        txt = str(r.get("teacher_text") or r["raw_text"]).strip()
        ps, tids, cids = g2p.phonemize(txt, "zh")
        with torch.no_grad():
            mel = extract_vocos_mel(torch.from_numpy(wav).unsqueeze(0), fb)[0]
        if mel.shape[1] < len(tids) + 2 or len(tids) > 252:
            continue
        t_ids = torch.tensor(tids, dtype=torch.int16)
        assert int((t_ids == R_TOKEN_ID).sum().item()) > 0, f"Expected R in rescued {r['id']}: {ps}"
        rescued.append({
            "id": r["id"],
            "bucket": r["bucket"],
            "ids": t_ids,
            "char_ids": torch.tensor(cids, dtype=torch.int16),
            "mel": mel.to(torch.float16),
            "targeted": True,
            "has_erhua": True,
        })
    return rescued


def main() -> None:
    t0 = time.perf_counter()
    in_dir = ROOT / "data/v31_s3_features"
    out_dir = ROOT / "data/v31_rc2_features"
    out_dir.mkdir(parents=True, exist_ok=True)

    g2p = V25G2P(
        char_vocab_path=ROOT / "configs/v25_char_vocab.json",
        neural_g2p_ckpt=ROOT / "checkpoints/v31_neural_g2p/neural_g2p_v31_best.pt",
    )
    texts = load_text_lookup()

    tr = torch.load(in_dir / "train_s3.pt", map_location="cpu", weights_only=False)
    va = torch.load(in_dir / "val_s3.pt", map_location="cpu", weights_only=False)

    tr_items, tr_stats = rephonemize_split(tr, texts, g2p, "train")
    va_items, va_stats = rephonemize_split(va, texts, g2p, "val")

    existing_ids = {it["id"] for it in tr_items}
    rescued = [it for it in extract_rescued_erhua(g2p) if it["id"] not in existing_ids]
    tr_items.extend(rescued)

    rescued_r = sum(int((it["ids"] == R_TOKEN_ID).sum().item()) for it in rescued)
    tr_stats["rescued_erhua_rows"] = len(rescued)
    tr_stats["rescued_R_tokens"] = rescued_r
    tr_stats["final_total"] = len(tr_items)
    tr_stats["final_rows_with_R"] = tr_stats["rows_with_R"] + len(rescued)
    tr_stats["final_total_R_tokens"] = tr_stats["total_R_tokens"] + rescued_r
    tr_stats["targeted_erhua_rows"] = sum(1 for it in tr_items if it.get("targeted") and it.get("has_erhua"))

    torch.save(
        {"items": tr_items, "mel_mean": float(tr["mel_mean"]), "mel_std": float(tr["mel_std"])},
        out_dir / "train_s3.pt",
    )
    torch.save(
        {"items": va_items, "mel_mean": float(va["mel_mean"]), "mel_std": float(va["mel_std"])},
        out_dir / "val_s3.pt",
    )
    dt = time.perf_counter() - t0
    print(f"[rc2 rephonemize done in {dt:.1f}s]")
    print("  train:", json.dumps(tr_stats, ensure_ascii=False))
    print("  val  :", json.dumps(va_stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
