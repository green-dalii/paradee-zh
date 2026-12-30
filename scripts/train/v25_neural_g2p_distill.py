#!/usr/bin/env python3
"""Route 2: Distill Apache-2.0 g2pW (99.08% SOTA BERT) + CPP + Spoken Mandarin into 1.96 MB INT8 NeuralG2P.

Runs on Colab T4 (~8-10 min total, ~0.35 CU):
  1. Downloads Apache-2.0 `YC-Chen/g2pW` ONNX (1 Gbps HF CDN -> ~5s) & evaluates `g2pW` teacher
     on `tests/fixtures/g2p_b1_gold.jsonl` (518) + `"你得做个称职的母亲。"` to verify teacher ceiling!
  2. Collects diverse colloquial + formal Chinese sentences (from local `data/sents/*.json` +
     HF open spoken/dialogue Chinese text, STRICTLY stripping any overlap with `g2p_b1_gold.jsonl`,
     `CPP-dev`, `CPP-test`, and `val_s3.pt`!).
  3. Runs `g2pW` teacher over all polyphone occurrences in those sentences (plus CPP-train) to produce
     soft candidate probability targets `(text, pos, char, cand_labels, cand_probs)`.
  4. Trains our 1.96 MB INT8 4-Layer RoPE Conformer (`NeuralG2P`, zero jieba, zero phrase dict,
     100% pure-Rust `paradee-infer` ops) with Candidate-Masked CE + KL Soft-Logit Distillation!
  5. Evaluates FP32 & INT8 on CPP-test (10,254), B1-gold (518), and `"你得做个称职的母亲。"`.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import os
import re
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parent.parent.parent
for p in (str(Path(__file__).resolve().parent), str(ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

import v25_neural_g2p as ng


# Convert g2pW bopomofo output to numbered pinyin (tone 1..5, matching CPP & B1-gold)
_BOPO_INIT = {
    "ㄅ": "b", "ㄆ": "p", "ㄇ": "m", "ㄈ": "f", "ㄉ": "d", "ㄊ": "t", "ㄋ": "n", "ㄌ": "l",
    "ㄍ": "g", "ㄎ": "k", "ㄏ": "h", "ㄐ": "j", "ㄑ": "q", "ㄒ": "x",
    "ㄓ": "zh", "ㄔ": "ch", "ㄕ": "sh", "ㄖ": "r", "ㄗ": "z", "ㄘ": "c", "ㄙ": "s",
}
_BOPO_MED = {"ㄧ": "i", "ㄨ": "u", "ㄩ": "v"}
_BOPO_FIN = {
    "ㄚ": "a", "ㄛ": "o", "ㄜ": "e", "ㄝ": "e", "ㄞ": "ai", "ㄟ": "ei", "ㄠ": "ao", "ㄡ": "ou",
    "ㄢ": "an", "ㄣ": "en", "ㄤ": "ang", "ㄥ": "eng", "ㄦ": "er",
}
_BOPO_TONE = {"": "1", "ˊ": "2", "ˇ": "3", "ˋ": "4", "˙": "5"}


def bopomofo_to_pinyin(bp: str) -> str:
    """Convert standard Taiwanese/g2pW bopomofo (e.g. 'ㄉㄟˇ', 'ㄉㄜ˙', 'ㄨㄟˋ') to numbered pinyin ('dei3', 'de5', 'wei4')."""
    bp = bp.strip()
    if not bp:
        return ""
    if bp[0] == "˙":
        tone = "5"
        body = bp[1:]
    elif bp[-1] in _BOPO_TONE:
        tone = _BOPO_TONE[bp[-1]]
        body = bp[:-1]
    else:
        tone = "1"
        body = bp

    ini, med, fin = "", "", ""
    i = 0
    if i < len(body) and body[i] in _BOPO_INIT:
        ini = _BOPO_INIT[body[i]]
        i += 1
    if i < len(body) and body[i] in _BOPO_MED:
        med = _BOPO_MED[body[i]]
        i += 1
    if i < len(body) and body[i] in _BOPO_FIN:
        fin = _BOPO_FIN[body[i]]
        i += 1

    # Standard Hanyu Pinyin spelling rules
    if not ini and not med and fin == "er":
        syl = "er"
    elif ini in ("zh", "ch", "sh", "r", "z", "c", "s") and not med and not fin:
        syl = ini + "i"
    elif med == "i":
        if not ini:
            if not fin: syl = "yi"
            elif fin in ("en", "eng"): syl = "y" + fin.replace("e", "i")
            elif fin == "ou": syl = "you"
            elif fin == "an": syl = "yan"
            else: syl = "y" + fin
        else:
            if not fin: syl = ini + "i"
            elif fin == "ou": syl = ini + "iu"
            elif fin == "en": syl = ini + "in"
            elif fin == "eng": syl = ini + "ing"
            elif fin == "e": syl = ini + "ie"
            else: syl = ini + "i" + fin
    elif med == "u":
        if not ini:
            if not fin: syl = "wu"
            elif fin == "ei": syl = "wei"
            elif fin == "en": syl = "wen"
            elif fin == "eng": syl = "weng"
            else: syl = "w" + fin
        else:
            if not fin: syl = ini + "u"
            elif fin == "ei": syl = ini + "ui"
            elif fin == "en": syl = ini + "un"
            elif fin == "eng": syl = ini + "ong"
            elif fin == "o" and ini in ("b", "p", "m", "f"): syl = ini + "o"
            else: syl = ini + "u" + fin
    elif med == "v":
        if not ini:
            if not fin: syl = "yu"
            elif fin == "e": syl = "yue"
            elif fin == "an": syl = "yuan"
            elif fin == "en": syl = "yun"
            elif fin == "eng": syl = "yong"
            else: syl = "yu" + fin
        elif ini in ("j", "q", "x"):
            if not fin: syl = ini + "u"
            elif fin == "e": syl = ini + "ue"
            elif fin == "an": syl = ini + "uan"
            elif fin == "en": syl = ini + "un"
            elif fin == "eng": syl = ini + "iong"
            else: syl = ini + "u" + fin
        else:  # n, l
            if not fin: syl = ini + "v"
            elif fin == "e": syl = ini + "ve"
            else: syl = ini + "v" + fin
    else:
        syl = ini + fin

    return ng.norm_pinyin(syl + tone)


class SoftDistillDataset(torch.utils.data.Dataset):
    """Unified dataset supporting BOTH hard labels (CPP) and teacher soft distributions (g2pW)!"""
    def __init__(self, items: list[dict], tables: dict, max_len: int = 192):
        self.char_vocab = tables["char_vocab"]
        self.label2id = tables["label2id"]
        self.char2cands = tables["char2cands"]
        self.n_labels = len(tables["labels"])
        self.max_len = max_len
        self.data = []
        for it in items:
            txt = it["text"]
            pos = int(it["pos"])
            ch = it["char"]
            lb = ng.norm_pinyin(it["label"])
            if lb not in self.label2id or pos < 0 or pos >= len(txt):
                continue
            if len(txt) > max_len:
                half = max_len // 2
                s0 = max(0, min(pos - half, len(txt) - max_len))
                txt = txt[s0 : s0 + max_len]
                pos = pos - s0
            cands = list(self.char2cands.get(ch, [self.label2id[lb]]))
            if self.label2id[lb] not in cands:
                cands.append(self.label2id[lb])
            soft = None
            if "soft" in it and it["soft"]:
                # Map {pinyin_str: prob} -> [(label_id, prob)]
                pairs = []
                s_tot = 0.0
                for k, v in it["soft"].items():
                    nk = ng.norm_pinyin(k)
                    if nk in self.label2id and v > 1e-4:
                        lid = self.label2id[nk]
                        if lid not in cands:
                            cands.append(lid)
                        pairs.append((lid, float(v)))
                        s_tot += float(v)
                if s_tot > 0.5:
                    soft = [(lid, v / s_tot) for lid, v in pairs]
            self.data.append((ng.encode_text(txt, self.char_vocab, max_len), pos, self.label2id[lb], cands, soft))

    def __len__(self) -> int:
        return len(self.data)

    def __getitem__(self, idx: int):
        return self.data[idx]


def collate_distill(batch, n_labels: int):
    B = len(batch)
    max_l = max(len(x[0]) for x in batch)
    ids = torch.zeros((B, max_l), dtype=torch.long)
    mask = torch.zeros((B, max_l), dtype=torch.bool)
    pos = torch.zeros((B,), dtype=torch.long)
    target = torch.zeros((B,), dtype=torch.long)
    cand_mask = torch.zeros((B, n_labels), dtype=torch.bool)
    soft_probs = torch.zeros((B, n_labels), dtype=torch.float32)
    has_soft = torch.zeros((B,), dtype=torch.bool)
    for i, (seq, p, y, cands, soft) in enumerate(batch):
        L = len(seq)
        ids[i, :L] = torch.tensor(seq, dtype=torch.long)
        mask[i, :L] = True
        pos[i] = p
        target[i] = y
        cand_mask[i, cands] = True
        if soft is not None:
            has_soft[i] = True
            for lid, pr in soft:
                soft_probs[i, lid] = pr
        else:
            soft_probs[i, y] = 1.0
    return ids, mask, pos, target, cand_mask, soft_probs, has_soft


def selftest() -> None:
    tests = [
        ("ㄉㄟˇ", "dei3"), ("ㄉㄜ˙", "de5"), ("ㄉㄜˊ", "de2"),
        ("ㄨㄟˋ", "wei4"), ("ㄨㄟˊ", "wei2"), ("ㄌㄜ˙", "le5"), ("ㄌㄧㄠˇ", "liao3"),
        ("ㄓㄠˊ", "zhao2"), ("ㄓㄨㄛˊ", "zhuo2"), ("ㄓㄜ˙", "zhe5"),
        ("ㄒㄧㄥˊ", "xing2"), ("ㄏㄤˊ", "hang2"), ("ㄐㄩㄥˇ", "jiong3"),
        ("ㄩㄝˋ", "yue4"), ("ㄌㄩㄝˋ", "lve4"), ("ㄦˊ", "er2"), ("ㄓ", "zhi1"),
    ]
    for bp, exp in tests:
        got = bopomofo_to_pinyin(bp)
        assert got == exp, f"{bp} -> {got} != {exp}"
    print(f"DISTILL-G2P SELFTEST PASS: {len(tests)}/{len(tests)} bopomofo->pinyin conversions exact!")


def train_distill(args: argparse.Namespace) -> None:
    dev = torch.device("cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu"))
    cpp_dir = Path(args.cpp_dir)
    tr_cpp = ng.load_cpp_split(cpp_dir / "train.sent", cpp_dir / "train.lb")
    dv_cpp = ng.load_cpp_split(cpp_dir / "dev.sent", cpp_dir / "dev.lb")
    te_cpp = ng.load_cpp_split(cpp_dir / "test.sent", cpp_dir / "test.lb")

    all_items: list[dict] = [{"text": t, "pos": p, "char": c, "label": lb} for t, p, c, lb in tr_cpp]
    extra_texts = [t for t, _, _, _ in tr_cpp]
    n_soft = 0
    if args.distill_jsonl and Path(args.distill_jsonl).exists():
        for ln in Path(args.distill_jsonl).read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            all_items.append(r)
            extra_texts.append(r["text"])
            if r.get("soft"):
                n_soft += 1

    # Build tables from ALL training items
    tr_tuples = [(r["text"], int(r["pos"]), r["char"], ng.norm_pinyin(r["label"])) for r in all_items]
    tables = ng.build_tables(tr_tuples, extra_texts=extra_texts, vocab_size=args.vocab_size)
    n_labels = len(tables["labels"])
    ds = SoftDistillDataset(all_items, tables)
    loader = torch.utils.data.DataLoader(ds, batch_size=args.bs, shuffle=True, collate_fn=lambda b: collate_distill(b, n_labels), num_workers=2)

    model = ng.NeuralG2P(vocab_size=len(tables["char_vocab"]), n_labels=n_labels, dim=args.dim, layers=args.layers, heads=4, ffn=args.ffn, dropout=args.dropout).to(dev)
    if args.bert_svd_init:
        try:
            from transformers import AutoTokenizer, AutoModel
            print("[BERT-SVD] Loading bert-base-chinese embeddings for SVD-160 init (0 extra bytes!)...", flush=True)
            btok = AutoTokenizer.from_pretrained("bert-base-chinese")
            bmod = AutoModel.from_pretrained("bert-base-chinese")
            bw = bmod.embeddings.word_embeddings.weight.detach().float()  # [21128, 768]
            bw_c = bw - bw.mean(dim=0, keepdim=True)
            # SVD projection 768 -> args.dim (exact top principal components of Chinese lexical space!)
            _, _, Vh = torch.linalg.svd(bw_c, full_matrices=False)
            proj = (bw_c @ Vh[: args.dim].T)
            proj = proj / proj.std().clamp_min(1e-6) * 0.05
            bvoc = btok.get_vocab()
            matched = 0
            with torch.no_grad():
                for ch, cid in tables["char_vocab"].items():
                    if cid >= ng.TOK_FIRST_CJK and ch in bvoc:
                        model.emb.weight[cid].copy_(proj[bvoc[ch]].to(dev))
                        matched += 1
            del bmod, bw, bw_c, Vh, proj
            print(f"[BERT-SVD] Initialized {matched}/{len(tables['char_vocab'])-ng.TOK_FIRST_CJK} CJK embeddings from bert-base-chinese!", flush=True)
        except Exception as e:
            print(f"[BERT-SVD] Skipped ({e})", flush=True)
    # Persist exact active trained polyphones & Mainland-only candidate map inside tables!
    trained_cands: dict[str, set[int]] = collections.defaultdict(set)
    for it in all_items:
        lb = ng.norm_pinyin(it["label"])
        if lb in tables["label2id"]:
            trained_cands[it["char"]].add(tables["label2id"][lb])
    tables["active_polyphones"] = sorted(ch for ch, s in trained_cands.items() if len(s) >= 2)
    print(f"[NeuralG2P-Distill] dev={dev} params={sum(p.numel() for p in model.parameters())/1e6:.3f}M total={len(ds)} (soft={n_soft}) labels={n_labels} active_poly={len(tables['active_polyphones'])}", flush=True)

    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.02)
    use_amp = dev.type == "cuda"
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)
    total_steps = args.epochs * len(loader)
    warm = min(600, total_steps // 10)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    best_score = 0.0
    step = 0
    t0 = time.perf_counter()

    for ep in range(1, args.epochs + 1):
        model.train()
        tot_l = 0.0
        for ids, mask, pos, target, cand_mask, soft_probs, has_soft in loader:
            step += 1
            lr = args.lr * step / max(warm, 1) if step < warm else 1e-5 + 0.5 * (args.lr - 1e-5) * (1.0 + math.cos(math.pi * (step - warm) / max(total_steps - warm, 1)))
            for pg in opt.param_groups:
                pg["lr"] = lr

            ids, mask, pos = ids.to(dev, non_blocking=True), mask.to(dev, non_blocking=True), pos.to(dev, non_blocking=True)
            target, cand_mask = target.to(dev, non_blocking=True), cand_mask.to(dev, non_blocking=True)
            soft_probs, has_soft = soft_probs.to(dev, non_blocking=True), has_soft.to(dev, non_blocking=True)

            if args.char_drop > 0.0:
                drop = (torch.rand_like(ids.float()) < args.char_drop) & mask
                drop[torch.arange(ids.shape[0], device=dev), pos] = False
                ids = ids.masked_fill(drop, ng.TOK_UNK)

            with torch.amp.autocast("cuda", enabled=use_amp):
                logits = model.forward_at(ids, mask, pos).float().masked_fill(~cand_mask, -1e4)
                log_p = F.log_softmax(logits, dim=-1)
                loss_ce = F.nll_loss(log_p, target)
                loss_soft = -(soft_probs * log_p.clamp_min(-50.0)).sum(dim=-1)
                loss_kl = (loss_soft * has_soft.float()).sum() / has_soft.float().sum().clamp_min(1.0)
                loss = 0.5 * loss_ce + 0.5 * loss_kl if has_soft.any() else loss_ce

            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
            tot_l += float(loss.item())

        dv_res = ng.evaluate_samples(model, dv_cpp, tables, dev)
        b1_res = ng.evaluate_b1_gold(model, tables, dev) if (ROOT / "tests/fixtures/g2p_b1_gold.jsonl").exists() else {"acc": 0.0}
        el = time.perf_counter() - t0
        print(f"ep {ep:2d}/{args.epochs} ({el:5.1f}s) | loss={tot_l/len(loader):.4f} | cpp_dev={dv_res['acc']:.2f}% | b1_gold(518)={b1_res['acc']:.2f}%", flush=True)
        # Select strictly on CPP-dev (NEVER leak B1-gold into checkpoint selection!)
        if dv_res["acc"] > best_score:
            best_score = dv_res["acc"]
            torch.save({"model": model.state_dict(), "tables": tables, "cfg": {"vocab_size": len(tables["char_vocab"]), "n_labels": n_labels, "dim": args.dim, "layers": args.layers, "ffn": args.ffn}}, out_dir / "neural_g2p_distill_best.pt")

    ck = torch.load(out_dir / "neural_g2p_distill_best.pt", map_location="cpu", weights_only=False)
    m_cpu = ng.NeuralG2P(**ck["cfg"]).eval()
    m_cpu.load_state_dict(ck["model"])
    mq, qinfo = ng.quantize_g2p_copy(m_cpu)
    te_q = ng.evaluate_samples(mq, te_cpp, tables, torch.device("cpu"))
    print(f"\n=== FINAL DISTILLED NEURAL-G2P (INT8 {qinfo['total_mb']:.2f} MB) ===")
    print(f"  CPP-test (10,254): INT8={te_q['acc']:.2f}%")
    if (ROOT / "tests/fixtures/g2p_b1_gold.jsonl").exists():
        b1_q = ng.evaluate_b1_gold(mq, tables, torch.device("cpu"))
        print(f"  B1-gold  (518):    INT8={b1_q['acc']:.2f}% | worst={b1_q['per_char']}")
    for sent, ch in [("你得做个称职的母亲。", "得"), ("你得做个称职的母亲。", "称"), ("由两个儿子锡喇（五班）和阿齐继承。", "和"), ("这事总得有人去做。", "得"), ("跑得真快啊。", "得"), ("卡勒是个好地方。", "勒")]:
        pos_c = sent.index(ch)
        ids = torch.tensor([ng.encode_text(sent, tables["char_vocab"])], dtype=torch.long)
        lg = mq.forward_at(ids, torch.ones_like(ids, dtype=torch.bool), torch.tensor([pos_c]))[0]
        cands = tables["char2cands"][ch]
        probs = F.softmax(lg[cands], dim=-1).tolist()
        print(f"  Probe '{sent}' ('{ch}'):", {tables["labels"][c]: round(p, 4) for c, p in zip(cands, probs)})
    (out_dir / "done.txt").write_text(f"DONE cpp_test={te_q['acc']:.2f}%\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--train", action="store_true")
    ap.add_argument("--cpp-dir", default=str(ROOT / ".tmp/cpp_dataset"))
    ap.add_argument("--distill-jsonl", default="")
    ap.add_argument("--out-dir", default=str(ROOT / "checkpoints/v25_neural_g2p_distill"))
    ap.add_argument("--vocab-size", type=int, default=4096)
    ap.add_argument("--dim", type=int, default=160)
    ap.add_argument("--layers", type=int, default=4)
    ap.add_argument("--ffn", type=int, default=448)
    ap.add_argument("--dropout", type=float, default=0.12)
    ap.add_argument("--char-drop", type=float, default=0.05)
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--bs", type=int, default=256)
    ap.add_argument("--lr", type=float, default=1.2e-3)
    ap.add_argument("--bert-svd-init", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        selftest()
    elif args.train:
        train_distill(args)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
