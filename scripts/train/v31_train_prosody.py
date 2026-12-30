#!/usr/bin/env python3
"""ShuoTTS v3.1.0 (`S3-v3`) Prosody, Rhythm, Pace & Bilingual Accent Polish Training Script.

Hot-starts from converged `S3-v2 Harmonic-Sharp` (`checkpoints/v25_s3v2_hsharp/s3_hsharp_ema_s4000.pt`)
while keeping 100% architecture & `P8M2` single-file binary compatibility (`29.94 MiB`, `38-40x RT` 1T CPU):

First-principles upgrades targeting the exact forensic deficits measured in `v3.0.0`:
  1. **Anti-Collapse Rhythm Loss** (eliminates word-by-word "beginner" choppiness & flat EN accent):
     - v3.0.0 SmoothL1 duration loss collapsed nPVI from GT 71.5 -> 58.9 (ZH) and 79.7 -> 62.8 (EN).
     - Adds first-order log-duration difference loss (`Δ log_dur`), utterance std fidelity loss,
       and differentiable nPVI contrast loss alongside token SmoothL1 + total utterance duration.
  2. **Natural Pace Recalibration (`~1.07x` speech / `~1.14x` punctuation pause trim)**:
     - Recalibrates `DurPred` targets gently (`1.07x` syllables, `1.14x` punct pauses) AND applies
       mild random time-axis Mel resampling (`0.90-1.04x`, centered ~`1.06x` faster) on 35% of batches
       so the Flow Decoder natively masters brisk coarticulated speech (zero mechanical speedup artifacts).
  3. **Bilingual EN/CS Reinforcement + Harmonic-Sharp Preservation**:
     - Balanced bucket sampling (`zh_core 30% / zh_short 12% / cs 26% / en 32%`) with `4x` weight on the
       new v3.1 targeted corpus (erhua/conversational Mandarin, English `number_spelled` & stress rhythm,
       and high-frequency technical CS).
     - Preserves full `Harmonic-Sharp` frequency/time Mel gradient sharpening throughout training.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parent.parent.parent
for _sp in (str(ROOT / "scripts/train"), str(ROOT / "scripts")):
    if _sp not in sys.path:
        sys.path.insert(0, _sp)

import v25_s3_flow_tts as s3


CHAR_PUNCT = 4


def diff_npvi(dur: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    """Differentiable Normalized Pairwise Variability Index per utterance `[B]`, ignoring BOS/EOS & padding."""
    # Strip BOS (idx 0) and EOS (last valid token) by shifting mask
    B, L = dur.shape
    pair_ok = mask[:, 1:-1] & mask[:, 2:]  # internal pairs (skip BOS=0, skip padded tail)
    # Also zero out the pair touching EOS (where next token is last valid)
    d1 = dur[:, 1:-1].clamp_min(0.5)
    d2 = dur[:, 2:].clamp_min(0.5)
    # Exclude pairs where d2 belongs to EOS (pos == l_len - 1)
    l_lens = mask.long().sum(dim=1)  # [B]
    pos2 = torch.arange(2, L, device=dur.device).unsqueeze(0)  # [1, L-2]
    pair_ok = pair_ok & (pos2 < (l_lens.unsqueeze(1) - 1))
    pf = pair_ok.float()
    ratio = (d1 - d2).abs() / (0.5 * (d1 + d2) + 1e-4)
    return 100.0 * (ratio * pf).sum(dim=1) / pf.sum(dim=1).clamp_min(1.0)


def compute_v31_loss(
    model: s3.ParadeeV25FlowTTS,
    ids: torch.Tensor,
    cids: torch.Tensor,
    l_lens: torch.Tensor,
    mels: torch.Tensor,
    t_lens: torch.Tensor,
    pace_speech: float = 1.07,
    pace_punct: float = 1.14,
    cfg_drop_prob: float = 0.10,
    sway_coef: float = -0.5,
    mel_speed_prob: float = 0.35,
) -> dict[str, torch.Tensor]:
    B, L = ids.shape
    dev = ids.device

    # Optional mild time-axis Mel resampling so decoder natively learns brisk coarticulation
    if model.training and mel_speed_prob > 0.0 and random.random() < mel_speed_prob:
        # Random speedup factor in [0.90, 1.04] (mean ~0.95 -> ~1.05x faster)
        sf = random.uniform(0.90, 1.04)
        new_mels = []
        new_ts = []
        for b in range(B):
            tb = int(t_lens[b].item())
            lb = int(l_lens[b].item())
            nt = max(lb + 2, int(round(tb * sf)))
            mb = mels[b : b + 1, :, :tb]
            if nt != tb:
                mb = F.interpolate(mb, size=nt, mode="linear", align_corners=False)
            new_mels.append(mb[0])
            new_ts.append(nt)
        T_max = max(new_ts)
        mels_rs = torch.zeros((B, model.mel_dim, T_max), device=dev, dtype=mels.dtype)
        for b in range(B):
            mels_rs[b, :, : new_ts[b]] = new_mels[b]
        mels = mels_rs
        t_lens = torch.tensor(new_ts, device=dev, dtype=torch.long)

    T = mels.shape[2]
    l_mask = torch.arange(L, device=dev).unsqueeze(0) < l_lens.unsqueeze(1)
    t_mask = torch.arange(T, device=dev).unsqueeze(0) < t_lens.unsqueeze(1)
    l_mask_c = l_mask.unsqueeze(1).float()
    t_mask_c = t_mask.unsqueeze(1).float()
    n_valid = t_mask_c.sum().clamp_min(1.0)
    n_tok = l_mask_c.sum().clamp_min(1.0)

    y = model.normalize_mel(mels) * t_mask_c
    h_text, mu_text = model.text_enc(ids, l_mask, char_ids=cids, char_drop_prob=0.08 if model.training else 0.0)

    # 1) Exact MAS alignment
    with torch.no_grad():
        mu_f, y_f = mu_text.float(), y.float()
        s_mu = (mu_f * mu_f).sum(dim=1, keepdim=True).transpose(1, 2)
        s_y = (y_f * y_f).sum(dim=1, keepdim=True)
        neg_cent = -0.5 * (s_mu + s_y - 2.0 * torch.bmm(mu_f.transpose(1, 2), y_f)) - 0.5 * model.mel_dim * math.log(2.0 * math.pi)
        attn = s3.monotonic_alignment_search(neg_cent, l_lens, t_lens)

    # 2) Prior loss (keeps alignment rock-solid)
    mu_aligned = torch.bmm(mu_text, attn) * t_mask_c
    diff_prior = (y - mu_aligned) * t_mask_c
    loss_prior = (
        0.5 * (diff_prior * diff_prior).sum() / (n_valid * model.mel_dim)
        + 0.5 * diff_prior.abs().sum() / (n_valid * model.mel_dim)
    )

    # 3) Anti-Collapse Rhythm & Pace Duration Loss
    gt_dur = attn.sum(dim=2)  # [B, L]
    # Gentle target pace calibration: speech ÷ pace_speech, punct pauses ÷ pace_punct, BOS/EOS untouched
    is_punct = (cids == CHAR_PUNCT)
    pos_idx = torch.arange(L, device=dev).unsqueeze(0)
    is_edge = (pos_idx == 0) | (pos_idx == (l_lens.unsqueeze(1) - 1))
    scale = torch.where(is_edge, torch.ones_like(gt_dur), torch.where(is_punct, torch.full_like(gt_dur, pace_punct), torch.full_like(gt_dur, pace_speech)))
    tgt_dur = (gt_dur / scale).clamp_min(1.0) * l_mask.float()
    tgt_log_dur = torch.log1p(tgt_dur)

    h_for_dur = 0.35 * h_text + 0.65 * h_text.detach()
    pred_log_dur = model.dur_pred(h_for_dur, l_mask_c)
    pred_dur = torch.expm1(pred_log_dur.clamp(-2.0, 6.0)).clamp_min(0.5) * l_mask.float()

    loss_dur_tok = (F.smooth_l1_loss(pred_log_dur, tgt_log_dur, reduction="none") * l_mask.float()).sum() / n_tok
    loss_dur_tot = (pred_dur.sum(dim=1) - tgt_dur.sum(dim=1)).abs().div(l_lens.float().clamp_min(1.0)).mean()

    # First-order adjacent duration contrast (preserves fast/slow alternation!)
    adj_mask = (l_mask[:, :-1] & l_mask[:, 1:]).float()
    d_pred_diff = pred_log_dur[:, 1:] - pred_log_dur[:, :-1]
    d_tgt_diff = tgt_log_dur[:, 1:] - tgt_log_dur[:, :-1]
    loss_dur_diff = (F.smooth_l1_loss(d_pred_diff, d_tgt_diff, reduction="none") * adj_mask).sum() / adj_mask.sum().clamp_min(1.0)

    # Utterance-level duration std fidelity (eliminates regression-to-the-mean flattening!)
    inner_mask = l_mask & (~is_edge)
    imf = inner_mask.float()
    cnt_in = imf.sum(dim=1).clamp_min(2.0)
    mu_p = (pred_log_dur * imf).sum(dim=1, keepdim=True) / cnt_in.unsqueeze(1)
    mu_t = (tgt_log_dur * imf).sum(dim=1, keepdim=True) / cnt_in.unsqueeze(1)
    std_p = (((pred_log_dur - mu_p) ** 2 * imf).sum(dim=1) / cnt_in + 1e-5).sqrt()
    std_t = (((tgt_log_dur - mu_t) ** 2 * imf).sum(dim=1) / cnt_in + 1e-5).sqrt()
    loss_dur_std = F.smooth_l1_loss(std_p, std_t)

    # Differentiable nPVI contrast fidelity
    npvi_p = diff_npvi(pred_dur, l_mask)
    npvi_t = diff_npvi(tgt_dur, l_mask)
    loss_dur_npvi = F.smooth_l1_loss(npvi_p / 100.0, npvi_t / 100.0)

    loss_dur = loss_dur_tok + 0.25 * loss_dur_tot + 0.80 * loss_dur_diff + 0.45 * loss_dur_std + 0.40 * loss_dur_npvi

    # 4) Harmonic-Sharp Flow-Matching Decoder Loss
    h_aligned = torch.bmm(h_text, attn) * t_mask_c
    pos_feat = model.pos_proj(s3.build_sub_phoneme_features(attn, t_mask_c)) * t_mask_c
    cond = torch.cat([mu_aligned, h_aligned, pos_feat], dim=1)

    if cfg_drop_prob > 0.0 and model.training:
        drop = (torch.rand(B, device=dev) < cfg_drop_prob).view(B, 1, 1).to(cond.dtype)
        cond_in = cond * (1.0 - drop)
        is_cond = 1.0 - drop
    else:
        cond_in = cond
        is_cond = torch.ones((B, 1, 1), device=dev, dtype=cond.dtype)

    u = torch.rand(B, device=dev)
    t = (u + sway_coef * (torch.cos(0.5 * math.pi * u) - 1.0 + u)).clamp(1e-4, 1.0 - 1e-4)
    x0 = torch.randn_like(y) * t_mask_c
    t_v = t.view(B, 1, 1)
    x_t = (1.0 - (1.0 - model.sigma_min) * t_v) * x0 + t_v * y
    target_v = y - (1.0 - model.sigma_min) * x0

    pred_v = model.decoder(x_t, t, cond_in, t_mask_c)
    v_err = (pred_v - target_v) * t_mask_c
    loss_mse = (v_err * v_err).sum() / (n_valid * model.mel_dim)
    loss_l1 = v_err.abs().sum() / (n_valid * model.mel_dim)

    y_hat = (x_t + (1.0 - t_v) * pred_v) * t_mask_c
    w_t = (t_v * t_v) * is_cond
    t_mask_w = t_mask_c * w_t
    n_w = t_mask_w.sum().clamp_min(1.0)

    loss_df = (((y_hat[:, 1:, :] - y_hat[:, :-1, :]) - (y[:, 1:, :] - y[:, :-1, :])).abs() * t_mask_w).sum() / (n_w * (model.mel_dim - 1))
    dt_mask_w = t_mask_w[:, :, 1:] * t_mask_c[:, :, :-1]
    loss_dt = (((y_hat[:, :, 1:] - y_hat[:, :, :-1]) - (y[:, :, 1:] - y[:, :, :-1])).abs() * dt_mask_w).sum() / (dt_mask_w.sum().clamp_min(1.0) * model.mel_dim)
    loss_hi = ((y_hat[:, 30:, :] - y[:, 30:, :]).abs() * t_mask_w).sum() / (n_w * (model.mel_dim - 30))

    loss_cfm = loss_mse + 0.35 * loss_l1 + 0.65 * (loss_df + loss_dt) + 0.25 * loss_hi
    loss = loss_cfm + 0.45 * loss_prior + 1.35 * loss_dur

    return {
        "loss": loss,
        "loss_cfm": loss_cfm.detach(),
        "loss_prior": loss_prior.detach(),
        "loss_dur": loss_dur.detach(),
        "npvi_p": npvi_p.detach().mean(),
        "npvi_t": npvi_t.detach().mean(),
        "dur_ratio": pred_dur.detach().sum() / gt_dur.sum().clamp_min(1.0),
    }


def collate_items(items: list[dict], device: torch.device):
    B = len(items)
    Lmax = max(int(it["ids"].shape[0]) for it in items)
    Tmax = max(int(it["mel"].shape[1]) for it in items)
    ids = torch.zeros((B, Lmax), dtype=torch.long)
    cids = torch.zeros((B, Lmax), dtype=torch.long)
    mels = torch.zeros((B, 100, Tmax), dtype=torch.float32)
    l_lens = torch.zeros((B,), dtype=torch.long)
    t_lens = torch.zeros((B,), dtype=torch.long)
    for i, it in enumerate(items):
        L, T = int(it["ids"].shape[0]), int(it["mel"].shape[1])
        ids[i, :L] = it["ids"].long()
        cids[i, :L] = it["char_ids"].long()
        mels[i, :, :T] = it["mel"].float()
        l_lens[i] = L
        t_lens[i] = T
    return ids.to(device), cids.to(device), l_lens.to(device), mels.to(device), t_lens.to(device)


@torch.no_grad()
def evaluate_val(model: s3.ParadeeV25FlowTTS, val_items: list[dict], device: torch.device) -> dict:
    model.eval()
    by_b: dict[str, list[dict]] = {}
    tot_cfm = 0.0
    n_cfm = 0
    for i in range(0, len(val_items), 16):
        batch = val_items[i : i + 16]
        ids, cids, l_lens, mels, t_lens = collate_items(batch, device)
        res = compute_v31_loss(model, ids, cids, l_lens, mels, t_lens, cfg_drop_prob=0.0, mel_speed_prob=0.0)
        tot_cfm += float(res["loss_cfm"].item()) * len(batch)
        n_cfm += len(batch)

        # Per-utterance prosody stats on CPU
        for it in batch:
            b = it["bucket"]
            id1 = it["ids"].long().unsqueeze(0).to(device)
            cd1 = it["char_ids"].long().unsqueeze(0).to(device)
            m1 = it["mel"].float().unsqueeze(0).to(device)
            L, T = id1.shape[1], m1.shape[2]
            lm = torch.ones((1, L), device=device, dtype=torch.bool)
            lmc = lm.unsqueeze(1).float()
            tmc = torch.ones((1, 1, T), device=device, dtype=torch.float32)
            y = model.normalize_mel(m1) * tmc
            h_t, mu_t = model.text_enc(id1, lm, char_ids=cd1)
            s_mu = (mu_t * mu_t).sum(dim=1, keepdim=True).transpose(1, 2)
            s_y = (y * y).sum(dim=1, keepdim=True)
            nc = -0.5 * (s_mu + s_y - 2.0 * torch.bmm(mu_t.transpose(1, 2), y)) - 0.5 * 100 * math.log(2 * math.pi)
            attn = s3.monotonic_alignment_search(nc, torch.tensor([L], device=device), torch.tensor([T], device=device))
            gt_d = attn.sum(dim=2)[0].cpu().numpy()[1:-1]
            pr_d = torch.round(torch.expm1(model.dur_pred(h_t, lmc).clamp(-2.0, 6.0)).clamp_min(1.0)).long()[0].cpu().numpy()[1:-1]

            def _npvi(arr):
                d = [float(x) for x in arr if x > 0]
                if len(d) < 3:
                    return 0.0
                return 100.0 * sum(abs(d[k] - d[k + 1]) / (0.5 * (d[k] + d[k + 1])) for k in range(len(d) - 1)) / (len(d) - 1)

            by_b.setdefault(b, []).append({
                "ratio": float(pr_d.sum()) / max(float(gt_d.sum()), 1.0),
                "gt_npvi": _npvi(gt_d),
                "pr_npvi": _npvi(pr_d),
                "gt_std": float(np.std(gt_d)),
                "pr_std": float(np.std(pr_d)),
            })

    summary = {"val_cfm": round(tot_cfm / max(n_cfm, 1), 4), "buckets": {}}
    for b, rs in sorted(by_b.items()):
        summary["buckets"][b] = {
            "dur_ratio": round(float(np.mean([r["ratio"] for r in rs])), 4),
            "gt_npvi": round(float(np.mean([r["gt_npvi"] for r in rs])), 2),
            "pr_npvi": round(float(np.mean([r["pr_npvi"] for r in rs])), 2),
            "gt_std": round(float(np.mean([r["gt_std"] for r in rs])), 2),
            "pr_std": round(float(np.mean([r["pr_std"] for r in rs])), 2),
        }
    return summary


def build_weighted_sampler_pool(
    items: list[dict],
    erhua_boost: float = 1.0,
) -> tuple[list[dict], list[float]]:
    """Bucket-balanced weights (zh_core 30%, zh_short 12%, cs 26%, en 32%) with 4x boost for v3.1 targeted rows
    and optional extra boost on authentic `R` erhua rows so the `R` embedding & decoder converge cleanly."""
    target_share = {"zh_core": 0.30, "zh_short": 0.12, "cs": 0.26, "en": 0.32}

    def _mult(it: dict) -> float:
        m = 4.0 if it.get("targeted") else 1.0
        if erhua_boost > 1.0 and it.get("has_erhua"):
            # Authentic targeted erhua rows get full boost; base_11k R rows get half boost
            m *= erhua_boost if it.get("targeted") else max(1.0, 0.5 * erhua_boost)
        return m

    cnt_b: dict[str, float] = {}
    for it in items:
        b = it["bucket"]
        cnt_b[b] = cnt_b.get(b, 0.0) + _mult(it)
    weights = []
    for it in items:
        b = it["bucket"]
        w = target_share.get(b, 0.25) * _mult(it) / max(cnt_b.get(b, 1.0), 1.0)
        weights.append(w)
    s = sum(weights)
    weights = [w / s for w in weights]
    return items, weights


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(ROOT / "data/v31_s3_features"))
    ap.add_argument("--init-ckpt", default=str(ROOT / "checkpoints/v25_s3v2_hsharp/s3_hsharp_ema_s4000.pt"))
    ap.add_argument("--out-dir", default=str(ROOT / "checkpoints/v31_s3v3_prosody"))
    ap.add_argument("--steps", type=int, default=3000)
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--eval-every", type=int, default=500)
    ap.add_argument("--save-every", type=int, default=1000)
    ap.add_argument("--pace-speech", type=float, default=1.07)
    ap.add_argument("--pace-punct", type=float, default=1.14)
    ap.add_argument("--erhua-boost", type=float, default=1.0)
    ap.add_argument("--text-lr", type=float, default=5.0e-5)
    ap.add_argument("--dec-lr", type=float, default=4.5e-5)
    ap.add_argument("--dur-lr", type=float, default=2.0e-4)
    ap.add_argument("--warmup", type=int, default=150)
    ap.add_argument("--seed", type=int, default=20261230)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)

    if args.selftest:
        dev = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
        m = s3.ParadeeV25FlowTTS(n_token=178, mel_dim=100, text_dim=192, mel_mean=-1.65, mel_std=1.88, arch="v2", char_vocab_size=2048).to(dev)
        ids = torch.randint(1, 170, (4, 32), device=dev)
        ids[:, 0] = 0; ids[:, -1] = 0
        cids = torch.randint(1, 200, (4, 32), device=dev)
        cids[:, 0] = 0; cids[:, -1] = 0; cids[:, 15] = CHAR_PUNCT
        mels = torch.randn((4, 100, 180), device=dev)
        out = compute_v31_loss(m, ids, cids, torch.full((4,), 32, device=dev), mels, torch.full((4,), 180, device=dev))
        out["loss"].backward()
        print("SELFTEST PASS:", {k: round(float(v.item()), 4) for k, v in out.items()})
        return

    dev = torch.device("cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu"))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    tr = torch.load(Path(args.data_dir) / "train_s3.pt", map_location="cpu", weights_only=False)
    va = torch.load(Path(args.data_dir) / "val_s3.pt", map_location="cpu", weights_only=False)
    ck = torch.load(args.init_ckpt, map_location="cpu", weights_only=False)
    sd = ck.get("ema") or ck.get("model")

    model = s3.ParadeeV25FlowTTS(
        n_token=178, mel_dim=100, text_dim=192,
        mel_mean=float(ck.get("mel_mean", tr["mel_mean"])),
        mel_std=float(ck.get("mel_std", tr["mel_std"])),
        arch="v2", char_vocab_size=2048,
    ).to(dev)
    model.load_state_dict(sd, strict=True)
    ema = copy.deepcopy(model).eval()

    # Differential learning rates: fast rhythm adaptation in dur_pred, gentle refinement in text_enc & decoder
    base_lrs = [args.dur_lr, 8.0e-5, args.text_lr, args.dec_lr]
    param_groups = [
        {"params": list(model.dur_pred.parameters()), "lr": base_lrs[0], "weight_decay": 1e-4},
        {"params": list(model.pos_proj.parameters()), "lr": base_lrs[1], "weight_decay": 1e-4},
        {"params": list(model.text_enc.parameters()), "lr": base_lrs[2], "weight_decay": 1e-4},
        {"params": list(model.decoder.parameters()), "lr": base_lrs[3], "weight_decay": 1e-4},
    ]
    opt = torch.optim.AdamW(param_groups, betas=(0.9, 0.98), eps=1e-8)

    items, weights = build_weighted_sampler_pool(tr["items"], erhua_boost=args.erhua_boost)
    cdf = np.cumsum(weights)
    cdf[-1] = 1.0
    n_targeted = sum(1 for it in items if it.get("targeted"))
    n_erhua = sum(1 for it in items if it.get("has_erhua"))
    print(f"[v3.1] dev={dev} train={len(items)} (targeted={n_targeted}, erhua={n_erhua}, boost={args.erhua_boost}) val={len(va['items'])} steps={args.steps} bs={args.bs}", flush=True)

    # Step 0 baseline eval
    ev0 = evaluate_val(ema, va["items"], dev)
    print(f"[eval step=0] {json.dumps(ev0)}", flush=True)
    metrics_p = out_dir / "metrics.jsonl"
    with metrics_p.open("a", encoding="utf-8") as mf:
        mf.write(json.dumps({"step": 0, **ev0}) + "\n")

    t_start = time.perf_counter()
    log_acc: dict[str, float] = {}
    log_n = 0

    for step in range(1, args.steps + 1):
        model.train()
        # Warmup -> cosine decay to 10%
        if step <= args.warmup:
            lr_mult = step / max(args.warmup, 1)
        else:
            prog = (step - args.warmup) / max(args.steps - args.warmup, 1)
            lr_mult = 0.10 + 0.90 * 0.5 * (1.0 + math.cos(math.pi * prog))
        for pg, blr in zip(opt.param_groups, base_lrs):
            pg["lr"] = blr * lr_mult

        # Length-clustered weighted batch (sample 4*bs candidates, sort by mel length, take contiguous slice)
        u_idx = np.searchsorted(cdf, np.random.random(args.bs * 4))
        cands = [items[int(min(k, len(items) - 1))] for k in u_idx]
        cands.sort(key=lambda x: int(x["mel"].shape[1]))
        off = random.randint(0, len(cands) - args.bs)
        batch = cands[off : off + args.bs]

        ids, cids, l_lens, mels, t_lens = collate_items(batch, dev)
        opt.zero_grad(set_to_none=True)
        out = compute_v31_loss(
            model, ids, cids, l_lens, mels, t_lens,
            pace_speech=args.pace_speech, pace_punct=args.pace_punct,
        )
        out["loss"].backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()

        # EMA update
        decay = min(0.995, (1.0 + step) / (10.0 + step))
        with torch.no_grad():
            for ep, mp in zip(ema.parameters(), model.parameters()):
                ep.mul_(decay).add_(mp, alpha=1.0 - decay)

        for k in ("loss", "loss_cfm", "loss_dur", "npvi_p", "npvi_t", "dur_ratio"):
            log_acc[k] = log_acc.get(k, 0.0) + float(out[k].item())
        log_n += 1

        if step % 100 == 0 or step == 1:
            el = time.perf_counter() - t_start
            avg = {k: round(v / log_n, 4) for k, v in log_acc.items()}
            print(f"[step {step:4d}/{args.steps}] {el/60:5.1f}m ({el/step:.2f}s/st) {avg}", flush=True)
            log_acc.clear()
            log_n = 0

        if step % args.eval_every == 0 or step == args.steps:
            ev = evaluate_val(ema, va["items"], dev)
            print(f"[eval step={step}] {json.dumps(ev)}", flush=True)
            with metrics_p.open("a", encoding="utf-8") as mf:
                mf.write(json.dumps({"step": step, **ev}) + "\n")

        if step % args.save_every == 0 or step == args.steps:
            save_p = out_dir / f"s3_v31_ema_s{step}.pt"
            torch.save({
                "step": step,
                "arch": "v2",
                "v31_prosody": True,
                "pace_speech": args.pace_speech,
                "pace_punct": args.pace_punct,
                "ema": {k: v.cpu() for k, v in ema.state_dict().items()},
                "mel_mean": float(model.mel_mean.item()),
                "mel_std": float(model.mel_std.item()),
            }, save_p)
            print(f"[saved] {save_p}", flush=True)


if __name__ == "__main__":
    main()
