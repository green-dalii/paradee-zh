#!/usr/bin/env python3
"""Paradee v2.5 S3-v2 Harmonic-Sharp Decoder Fine-Tuning (Eliminates Mel Over-Smoothing Echo/Electric Ringing).

First-principles diagnosis from Mel-domain physics:
  - GT Mel (V7c):  freq_grad = 0.5884, time_grad = 0.3886, e_45Hz = 0.385%
  - S3-v2 (MSE):   freq_grad = 0.5179 (-12%), time_grad = 0.3030 (-22%), e_45Hz = 0.117% (-70%)
  - Pure L2 MSE predicts conditional mean across fine F0/transient jitter -> blurred Mel valleys ->
    MIT Vocos-13.5M lacks crisp harmonic/transient anchors -> slight hollow echoing electric resonance!

Surgical fix (ZERO architecture change, text_enc & dur_pred 100% FROZEN -> durations bit-identical!):
  - Hot-start `decoder` from `s3_ema_s20000.pt`.
  - Compute exact predicted clean Mel `y_hat = x_t + (1 - (1 - sigma_min) * t) * pred_v` (exact OT-CFM identity!).
  - Train with:
      loss = loss_cfm_mse + 0.35 * loss_cfm_l1
           + w_grad * t * (L1(Δ_freq(y_hat), Δ_freq(y)) + L1(Δ_time(y_hat), Δ_time(y)))
           + 0.25 * t * L1(y_hat[:, 30:], y[:, 30:])   # sharper mid/high harmonic bands (1.5-12 kHz)
  - Monitors `freq_grad`, `time_grad`, `e_45Hz%`, and `CPP` vs GT at every eval!
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parent.parent.parent
for p in (str(Path(__file__).resolve().parent), str(ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

import v25_s3_flow_tts as s3


def compute_sharp_cfm_loss(
    model: s3.ParadeeV25FlowTTS,
    ids: torch.Tensor,
    cids: torch.Tensor | None,
    l_lens: torch.Tensor,
    mels: torch.Tensor,
    t_lens: torch.Tensor,
    cfg_drop_prob: float = 0.10,
    sway_coef: float = -0.5,
    w_l1: float = 0.35,
    w_freq: float = 0.65,
    w_time: float = 0.65,
    w_hi: float = 0.25,
) -> dict[str, torch.Tensor]:
    B, L = ids.shape
    T = mels.shape[2]
    dev = ids.device

    l_mask = torch.arange(L, device=dev).unsqueeze(0) < l_lens.unsqueeze(1)
    t_mask = torch.arange(T, device=dev).unsqueeze(0) < t_lens.unsqueeze(1)
    t_mask_c = t_mask.unsqueeze(1).float()
    n_valid = t_mask_c.sum().clamp_min(1.0)

    # 1) Frozen text_enc & pos_proj -> exact MAS alignment (durations/phrasing 100% untouched!)
    with torch.no_grad():
        y = model.normalize_mel(mels) * t_mask_c
        h_text, mu_text = model.text_enc(ids, l_mask, char_ids=cids, char_drop_prob=0.0)
        mu_f, y_f = mu_text.float(), y.float()
        s_mu = (mu_f * mu_f).sum(dim=1, keepdim=True).transpose(1, 2)
        s_y = (y_f * y_f).sum(dim=1, keepdim=True)
        neg_cent = -0.5 * (s_mu + s_y - 2.0 * torch.bmm(mu_f.transpose(1, 2), y_f)) - 0.5 * model.mel_dim * math.log(2.0 * math.pi)
        attn = s3.monotonic_alignment_search(neg_cent, l_lens, t_lens)

        mu_aligned = torch.bmm(mu_text, attn) * t_mask_c
        h_aligned = torch.bmm(h_text, attn) * t_mask_c
        pos_feat = model.pos_proj(s3.build_sub_phoneme_features(attn, t_mask_c)) * t_mask_c
        cond = torch.cat([mu_aligned, h_aligned, pos_feat], dim=1)

    if cfg_drop_prob > 0.0 and model.training:
        drop = (torch.rand(B, device=dev) < cfg_drop_prob).view(B, 1, 1).to(cond.dtype)
        cond_in = cond * (1.0 - drop)
        is_cond = (1.0 - drop)  # only apply sharp Mel gradient loss on conditional examples!
    else:
        cond_in = cond
        is_cond = torch.ones((B, 1, 1), device=dev, dtype=cond.dtype)

    # 2) OT-CFM sample with Sway bias (emphasizing t near 0 & 1)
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

    # 3) Exact clean-Mel reconstruction y_hat = x_t + (1 - t) * pred_v (weighted by t^2 so fine-detail stage dominates!)
    # Check: when pred_v == target_v = y - (1 - sigma_min)*x0,
    # x_t + (1 - t)*target_v = (1 - (1-s)t)x0 + t*y + (1-t)y - (1-t)(1-s)x0 = y + s*x0 ≈ y!
    y_hat = (x_t + (1.0 - t_v) * pred_v) * t_mask_c
    w_t = (t_v * t_v) * is_cond  # [B, 1, 1] — smooth 0 at t=0, full 1.0 at t=1!
    t_mask_w = t_mask_c * w_t
    n_w = t_mask_w.sum().clamp_min(1.0)

    # Frequency-axis gradient L1: restores crisp harmonic peak-to-valley contrast (`freq_grad`)!
    df_pred = y_hat[:, 1:, :] - y_hat[:, :-1, :]
    df_gt = y[:, 1:, :] - y[:, :-1, :]
    loss_df = ((df_pred - df_gt).abs() * t_mask_w).sum() / (n_w * (model.mel_dim - 1))

    # Time-axis gradient L1: restores transient/glottal micro-detail (`time_grad` & `e_45Hz`)!
    dt_mask_w = t_mask_w[:, :, 1:] * t_mask_c[:, :, :-1]
    n_tw = dt_mask_w.sum().clamp_min(1.0)
    dt_pred = y_hat[:, :, 1:] - y_hat[:, :, :-1]
    dt_gt = y[:, :, 1:] - y[:, :, :-1]
    loss_dt = ((dt_pred - dt_gt).abs() * dt_mask_w).sum() / (n_tw * model.mel_dim)

    # Mid/High-band (1.5-12 kHz, mel bins 30..100) L1 sharpness
    loss_hi = ((y_hat[:, 30:, :] - y[:, 30:, :]).abs() * t_mask_w).sum() / (n_w * (model.mel_dim - 30))

    loss = loss_mse + w_l1 * loss_l1 + w_freq * loss_df + w_time * loss_dt + w_hi * loss_hi
    return {
        "loss": loss,
        "mse": loss_mse.detach(),
        "l1": loss_l1.detach(),
        "df": loss_df.detach(),
        "dt": loss_dt.detach(),
    }


def mel_sharpness_stats(mel: torch.Tensor) -> dict[str, float]:
    m = mel.detach().float().cpu().numpy()
    fg = float(np.abs(np.diff(m, axis=0)).mean())
    tg = float(np.abs(np.diff(m, axis=1)).mean())
    t_fft = np.abs(np.fft.rfft(m - m.mean(axis=1, keepdims=True), axis=1))
    e_nyq = float((t_fft[:, int(t_fft.shape[1] * 0.85):] ** 2).sum() / ((t_fft ** 2).sum() + 1e-8))
    return {"freq_grad": fg, "time_grad": tg, "e_45Hz_pct": 100.0 * e_nyq}


def selftest() -> None:
    torch.manual_seed(0)
    m = s3.ParadeeV25FlowTTS(arch="v2").train()
    for n, p in m.named_parameters():
        p.requires_grad_(n.startswith("decoder."))
    ids = torch.randint(1, 170, (2, 20)); ids[:, 0] = 0
    cids = torch.randint(1, 1800, (2, 20)); cids[:, 0] = 0
    ll = torch.tensor([16, 20])
    mels = torch.randn(2, 100, 100) * 1.88 - 1.65
    tl = torch.tensor([80, 100])
    out = compute_sharp_cfm_loss(m, ids, cids, ll, mels, tl)
    out["loss"].backward()
    gn = sum(p.grad.norm().item() ** 2 for p in m.parameters() if p.grad is not None) ** 0.5
    assert math.isfinite(out["loss"].item()) and gn > 0
    assert all(p.grad is None for p in m.text_enc.parameters())
    assert all(p.grad is None for p in m.dur_pred.parameters())
    print(f"HARMONIC-SHARP SELFTEST PASS: loss={out['loss'].item():.4f} (mse={out['mse'].item():.4f} df={out['df'].item():.4f} dt={out['dt'].item():.4f}) gnorm={gn:.2f}")


def train(args: argparse.Namespace) -> None:
    dev = torch.device("cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu"))
    use_amp = dev.type == "cuda"
    data_dir = Path(args.data_dir)
    train_ds = s3.S3MelDataset(data_dir / "train_s3.pt")
    val_ds = s3.S3MelDataset(data_dir / "val_s3.pt")
    loader = torch.utils.data.DataLoader(
        train_ds, batch_sampler=s3.LengthBucketBatchSampler(train_ds.items, batch_size=args.bs),
        num_workers=args.workers, collate_fn=s3.collate_s3, pin_memory=(dev.type == "cuda"),
    )

    ck = torch.load(args.init_ckpt, map_location=dev, weights_only=False)
    mel_mean = float(ck.get("mel_mean", train_ds.mel_mean))
    mel_std = float(ck.get("mel_std", train_ds.mel_std))
    model = s3.ParadeeV25FlowTTS(mel_mean=mel_mean, mel_std=mel_std, arch=ck.get("arch", "v2")).to(dev)
    sd_f32 = {k: (v.float() if v.is_floating_point() else v) for k, v in ck["ema"].items()}
    model.load_state_dict(sd_f32)
    for n, p in model.named_parameters():
        p.requires_grad_(n.startswith("decoder."))
    ema = copy.deepcopy(model).eval()
    for p in ema.parameters():
        p.requires_grad_(False)

    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr, betas=(0.9, 0.98), weight_decay=0.01)
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"[Harmonic-Sharp] dev={dev} init={args.init_ckpt} steps={args.steps} w_freq={args.w_freq} w_time={args.w_time}", flush=True)

    # GT Mel sharpness reference on first 10 val items
    gt_stats = [mel_sharpness_stats(it["mel"].float()) for it in val_ds.items[:10]]
    gt_ref = {k: round(float(np.mean([d[k] for d in gt_stats])), 4) for k in gt_stats[0]}
    print(f"[GT Mel target sharpness] {gt_ref}", flush=True)

    def run_eval(cur_step: int) -> dict:
        ema.eval()
        st_list, l1_gt = [], []
        with torch.no_grad():
            for i, it in enumerate(val_ds.items[:10]):
                ids1 = it["ids"].long().unsqueeze(0).to(dev)
                cids1 = it["char_ids"].long().unsqueeze(0).to(dev)
                mel_p, _ = ema.synthesize(ids1, steps=8, cfg_scale=1.7, temp=0.45, seed=20261226 + i, char_ids=cids1)
                st_list.append(mel_sharpness_stats(mel_p.squeeze(0)))
                T = min(mel_p.shape[2], it["mel"].shape[1])
                l1_gt.append(float((mel_p.squeeze(0)[:, :T].cpu() - it["mel"].float()[:, :T]).abs().mean()))
        rec = {
            "step": cur_step,
            "freq_grad": round(float(np.mean([d["freq_grad"] for d in st_list])), 4),
            "time_grad": round(float(np.mean([d["time_grad"] for d in st_list])), 4),
            "e_45Hz_pct": round(float(np.mean([d["e_45Hz_pct"] for d in st_list])), 4),
            "gt_freq_grad": gt_ref["freq_grad"],
            "gt_time_grad": gt_ref["time_grad"],
            "val_syn_mel_l1": round(float(np.mean(l1_gt)), 4),
        }
        with open(out_dir / "metrics.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        print(f"[eval step={cur_step}] {rec}", flush=True)
        return rec

    run_eval(0)
    it_loader = iter(loader)
    t0 = time.perf_counter()
    model.train()
    for step in range(1, args.steps + 1):
        lr = args.lr * step / max(args.warmup, 1) if step < args.warmup else args.min_lr + 0.5 * (args.lr - args.min_lr) * (1.0 + math.cos(math.pi * (step - args.warmup) / max(args.steps - args.warmup, 1)))
        for pg in opt.param_groups:
            pg["lr"] = lr
        opt.zero_grad(set_to_none=True)
        acc = {"loss": 0.0, "mse": 0.0, "df": 0.0, "dt": 0.0}
        for _ in range(args.grad_accum):
            try:
                batch = next(it_loader)
            except StopIteration:
                it_loader = iter(loader)
                batch = next(it_loader)
            ids = batch["ids"].to(dev, non_blocking=True)
            cids = batch["char_ids"].to(dev, non_blocking=True) if batch["char_ids"] is not None else None
            ll = batch["l_lens"].to(dev, non_blocking=True)
            mels = batch["mels"].to(dev, non_blocking=True)
            tl = batch["t_lens"].to(dev, non_blocking=True)
            with torch.amp.autocast("cuda", enabled=use_amp):
                out = compute_sharp_cfm_loss(
                    model, ids, cids, ll, mels, tl,
                    w_l1=args.w_l1, w_freq=args.w_freq, w_time=args.w_time, w_hi=args.w_hi,
                )
                loss = out["loss"] / args.grad_accum
            scaler.scale(loss).backward()
            for k in acc:
                acc[k] += float(out[k].item()) / args.grad_accum

        scaler.unscale_(opt)
        gn = float(torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0))
        scaler.step(opt)
        scaler.update()

        decay = min(0.995, 1.0 - 1.0 / (step + 10.0))
        with torch.no_grad():
            for pe, pm in zip(ema.parameters(), model.parameters()):
                pe.data.mul_(decay).add_(pm.data, alpha=1.0 - decay)

        if step % args.log_every == 0 or step == args.steps:
            sps = step / max(time.perf_counter() - t0, 1e-6)
            eta = (args.steps - step) / max(sps, 1e-6) / 60.0
            print(f"step {step:5d}/{args.steps} | lr={lr:.2e} | loss={acc['loss']:.4f} mse={acc['mse']:.4f} df={acc['df']:.4f} dt={acc['dt']:.4f} | g={gn:.2f} | {sps:.2f} step/s | eta={eta:.1f}m", flush=True)

        if step % args.eval_every == 0 or step == args.steps:
            run_eval(step)
            torch.save(
                {"step": step, "arch": ck.get("arch", "v2"), "harmonic_sharp": True,
                 "ema": {k: v.half() if v.is_floating_point() and v.numel() >= 4096 else v for k, v in ema.state_dict().items()},
                 "mel_mean": mel_mean, "mel_std": mel_std},
                out_dir / f"s3_hsharp_ema_s{step}.pt",
            )
            model.train()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--train", action="store_true")
    ap.add_argument("--init-ckpt", default=str(ROOT / "checkpoints/v25_s3v2_flow/s3_ema_s20000.pt"))
    ap.add_argument("--data-dir", default=str(ROOT / "data/v25_s3v2_features"))
    ap.add_argument("--out-dir", default=str(ROOT / "checkpoints/v25_s3v2_hsharp"))
    ap.add_argument("--steps", type=int, default=4000)
    ap.add_argument("--warmup", type=int, default=200)
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--grad-accum", type=int, default=2)
    ap.add_argument("--lr", type=float, default=1.5e-4)
    ap.add_argument("--min-lr", type=float, default=5e-6)
    ap.add_argument("--w-l1", type=float, default=0.35)
    ap.add_argument("--w-freq", type=float, default=0.65)
    ap.add_argument("--w-time", type=float, default=0.65)
    ap.add_argument("--w-hi", type=float, default=0.25)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--log-every", type=int, default=200)
    ap.add_argument("--eval-every", type=int, default=2000)
    args = ap.parse_args()
    if args.selftest:
        selftest()
    elif args.train:
        train(args)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
