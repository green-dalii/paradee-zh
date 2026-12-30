#!/usr/bin/env python3
"""4-Step CFG Self-Distillation for Paradee v2.5 S3-v2 Flow-Matching TTS.

First-principles trajectory-matching distillation (Salimans & Ho 2022 / Shortcut Flow 2025):
  - Teacher: frozen S3-v2 EMA (`s3_ema_s20000.pt`) running 2 fine CFG=1.5 sub-steps inside each
    coarse Sway interval `[t_k, t_{k+1}]` (k in 0..3) -> exact 8-step CFG=1.5 teacher trajectory!
  - Student: initialized from S3-v2 EMA (`text_enc`, `dur_pred`, `pos_proj` FROZEN so durations &
    prosody stay 100% bit-identical to user-approved S3-v2; only `decoder` adapts!).
  - Target: single-pass (`cfg=1.0`) student velocity v_theta(x_{t_k}, t_k | c) matches the 2-substep
    CFG=1.5 teacher displacement `(x_teacher - x_{t_k}) / (t_{k+1} - t_k)` (MSE + 0.5*Huber).
  - Result: 4 single-pass steps (4 forward passes) match 8 CFG=1.5 steps (16 forward passes) ->
    4x speedup (~32-40x RT 1T CPU for S3-v2; ~25-30x RT end-to-end with Vocos!).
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


def sway_grid(steps: int, sway_coef: float = -0.5, device: torch.device | str = "cpu") -> torch.Tensor:
    u = torch.linspace(0.0, 1.0, steps + 1, device=device)
    if sway_coef != 0.0:
        t = u + sway_coef * (torch.cos(0.5 * math.pi * u) - 1.0 + u)
        t[0] = 0.0
        t[-1] = 1.0
        return t
    return u


def teacher_cfg_v(
    teacher: s3.ParadeeV25FlowTTS,
    x: torch.Tensor,
    t_b: torch.Tensor,
    cond: torch.Tensor,
    uncond: torch.Tensor,
    mask_c: torch.Tensor,
    cfg_scale: float = 1.5,
) -> torch.Tensor:
    v_both = teacher.decoder(
        torch.cat([x, x], dim=0),
        torch.cat([t_b, t_b], dim=0),
        torch.cat([cond, uncond], dim=0),
        torch.cat([mask_c, mask_c], dim=0),
    )
    vc, vu = v_both.chunk(2, dim=0)
    return vu + cfg_scale * (vc - vu)


def rollout_teacher_trajectory(
    teacher: s3.ParadeeV25FlowTTS,
    ids: torch.Tensor,
    cids: torch.Tensor | None,
    l_lens: torch.Tensor,
    mels: torch.Tensor,
    t_lens: torch.Tensor,
    n_student_steps: int = 4,
    teacher_substeps: int = 2,
    cfg_scale: float = 1.5,
    sway_coef: float = -0.5,
    temp: float = 0.667,
) -> tuple[torch.Tensor, torch.Tensor, list[torch.Tensor], torch.Tensor, torch.Tensor]:
    """Frozen teacher rolls its EXACT 8-step CFG=1.5 Sway ODE trajectory from x_0 ~ N(0, tau^2 I)."""
    B, L = ids.shape
    T = mels.shape[2]
    dev = ids.device

    l_mask = torch.arange(L, device=dev).unsqueeze(0) < l_lens.unsqueeze(1)
    t_mask = torch.arange(T, device=dev).unsqueeze(0) < t_lens.unsqueeze(1)
    t_mask_c = t_mask.unsqueeze(1).float()
    n_valid = t_mask_c.sum().clamp_min(1.0)

    with torch.no_grad():
        y = teacher.normalize_mel(mels) * t_mask_c
        h_text, mu_text = teacher.text_enc(ids, l_mask, char_ids=cids, char_drop_prob=0.0)
        mu_f, y_f = mu_text.float(), y.float()
        s_mu = (mu_f * mu_f).sum(dim=1, keepdim=True).transpose(1, 2)
        s_y = (y_f * y_f).sum(dim=1, keepdim=True)
        cross = torch.bmm(mu_f.transpose(1, 2), y_f)
        neg_cent = -0.5 * (s_mu + s_y - 2.0 * cross) - 0.5 * teacher.mel_dim * math.log(2.0 * math.pi)
        attn = s3.monotonic_alignment_search(neg_cent, l_lens, t_lens)

        mu_aligned = torch.bmm(mu_text, attn) * t_mask_c
        h_aligned = torch.bmm(h_text, attn) * t_mask_c
        pos_feat = teacher.pos_proj(s3.build_sub_phoneme_features(attn, t_mask_c)) * t_mask_c
        cond = torch.cat([mu_aligned, h_aligned, pos_feat], dim=1)
        uncond = torch.zeros_like(cond)

        n_fine = n_student_steps * teacher_substeps
        t_fine = sway_grid(n_fine, sway_coef=sway_coef, device=dev)

        tau = torch.where(
            torch.rand(B, device=dev) < 0.75,
            torch.full((B,), temp, device=dev),
            torch.empty(B, device=dev).uniform_(min(temp, 0.2), max(temp, 0.7)),
        )
        x_cur = torch.randn_like(y) * tau.view(B, 1, 1) * t_mask_c

        xs_coarse = [x_cur]
        for s_i in range(n_fine):
            t_cur = t_fine[s_i].expand(B)
            dt_sub = t_fine[s_i + 1] - t_fine[s_i]
            v_t = teacher_cfg_v(teacher, x_cur, t_cur, cond, uncond, t_mask_c, cfg_scale=cfg_scale)
            x_cur = (x_cur + dt_sub * v_t) * t_mask_c
            if (s_i + 1) % teacher_substeps == 0:
                xs_coarse.append(x_cur)

    return cond, t_fine, xs_coarse, t_mask_c, n_valid


def compute_interval_loss(
    student: s3.ParadeeV25FlowTTS,
    cond: torch.Tensor,
    t_fine: torch.Tensor,
    xs_coarse: list[torch.Tensor],
    t_mask_c: torch.Tensor,
    n_valid: torch.Tensor,
    k: int,
    teacher_substeps: int = 2,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Loss for a single coarse interval k (called sequentially with .backward() for 4x lower VRAM!)."""
    B = cond.shape[0]
    t0_k = t_fine[k * teacher_substeps]
    t1_k = t_fine[(k + 1) * teacher_substeps]
    dt_k = (t1_k - t0_k).clamp_min(1e-4)
    x_start = xs_coarse[k]
    target_v = (xs_coarse[k + 1] - x_start) / dt_k
    pred_v = student.decoder(x_start, t0_k.expand(B), cond, t_mask_c)
    err = (pred_v - target_v) * t_mask_c
    loss_mse = (err * err).sum() / (n_valid * student.mel_dim)
    loss_huber = (F.smooth_l1_loss(pred_v, target_v, reduction="none") * t_mask_c).sum() / (n_valid * student.mel_dim)
    loss = loss_mse + 0.5 * loss_huber
    return loss, loss_mse.detach(), loss_huber.detach()


def selftest() -> None:
    torch.manual_seed(0)
    t_mod = s3.ParadeeV25FlowTTS(arch="v2").eval()
    # Perturb zero-init AdaLN & final_proj so teacher produces non-zero CFG trajectory in random selftest
    with torch.no_grad():
        for n, p in t_mod.decoder.named_parameters():
            if "ada" in n or "final_proj" in n:
                p.normal_(0.0, 0.05)
    s_mod = copy.deepcopy(t_mod).train()
    for n, p in s_mod.named_parameters():
        p.requires_grad_(n.startswith("decoder."))
    ids = torch.randint(1, 170, (2, 20))
    ids[:, 0] = 0
    cids = torch.randint(1, 1800, (2, 20))
    cids[:, 0] = 0
    ll = torch.tensor([16, 20])
    mels = torch.randn(2, 100, 100) * 1.88 - 1.65
    tl = torch.tensor([80, 100])
    cond, t_fine, xs_coarse, t_mask_c, n_valid = rollout_teacher_trajectory(t_mod, ids, cids, ll, mels, tl)
    tot_l, tot_m = 0.0, 0.0
    for k in range(4):
        lk, mk, _ = compute_interval_loss(s_mod, cond, t_fine, xs_coarse, t_mask_c, n_valid, k)
        (lk / 4.0).backward()
        tot_l += float(lk.item()) / 4.0
        tot_m += float(mk.item()) / 4.0
    gn = sum(p.grad.norm().item() ** 2 for p in s_mod.parameters() if p.grad is not None) ** 0.5
    assert math.isfinite(tot_l) and gn > 0, f"loss={tot_l} gn={gn}"
    assert all(p.grad is None for p in s_mod.text_enc.parameters())
    assert all(p.grad is None for p in s_mod.dur_pred.parameters())
    assert torch.allclose(sway_grid(8)[::2], sway_grid(4), atol=1e-6)
    print(f"SELFTEST PASS: loss={tot_l:.4f} (mse={tot_m:.4f}) gnorm={gn:.2f}, 1-graph VRAM + enc/dur frozen + Sway grid exact OK!")


def train(args: argparse.Namespace) -> None:
    import soundfile as sf

    dev = torch.device("cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu"))
    use_amp = dev.type == "cuda"
    print(f"[CFG-Distill] dev={dev} amp={use_amp} init={args.init_ckpt} student_steps={args.student_steps} cfg={args.cfg_scale}", flush=True)

    data_dir = Path(args.data_dir)
    train_ds = s3.S3MelDataset(data_dir / "train_s3.pt")
    val_ds = s3.S3MelDataset(data_dir / "val_s3.pt")
    batch_sampler = s3.LengthBucketBatchSampler(train_ds.items, batch_size=args.bs)
    train_loader = torch.utils.data.DataLoader(
        train_ds, batch_sampler=batch_sampler, num_workers=args.workers,
        collate_fn=s3.collate_s3, pin_memory=(dev.type == "cuda"),
    )

    ck = torch.load(args.init_ckpt, map_location=dev, weights_only=False)
    arch = ck.get("arch", "v2")
    mel_mean = float(ck.get("mel_mean", train_ds.mel_mean))
    mel_std = float(ck.get("mel_std", train_ds.mel_std))
    sd_f32 = {k: (v.float() if v.is_floating_point() else v) for k, v in ck["ema"].items()}

    teacher = s3.ParadeeV25FlowTTS(mel_mean=mel_mean, mel_std=mel_std, arch=arch).to(dev).eval()
    teacher.load_state_dict(sd_f32)
    for p in teacher.parameters():
        p.requires_grad_(False)

    student = copy.deepcopy(teacher).train()
    if getattr(args, "student_decoder_init", "") and Path(args.student_decoder_init).exists():
        ck_s = torch.load(args.student_decoder_init, map_location=dev, weights_only=False)
        sd_s = ck_s.get("ema") or ck_s.get("model")
        dec_sd = {k[len("decoder."):]: (v.float() if v.is_floating_point() else v) for k, v in sd_s.items() if k.startswith("decoder.")}
        student.decoder.load_state_dict(dec_sd, strict=True)
        print(f"[CFG-Distill] warm-started student.decoder from {args.student_decoder_init} ({len(dec_sd)} tensors)", flush=True)
    for n, p in student.named_parameters():
        p.requires_grad_(n.startswith("decoder."))
    ema = copy.deepcopy(student).eval()
    for p in ema.parameters():
        p.requires_grad_(False)

    opt = torch.optim.AdamW([p for p in student.parameters() if p.requires_grad], lr=args.lr, betas=(0.9, 0.98), weight_decay=0.01)
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    wav_dir = out_dir / "val_wavs"
    wav_dir.mkdir(parents=True, exist_ok=True)

    vocos = None
    if args.vocos_ckpt and Path(args.vocos_ckpt).exists():
        from v25_vocos_quant_audit import load_vocos24k
        vocos, _ = load_vocos24k(Path(args.vocos_ckpt))
        vocos = vocos.to(dev).eval()

    def lr_at(step: int) -> float:
        warm = args.warmup
        if step < warm:
            return args.lr * (step + 1) / max(warm, 1)
        prog = min(max((step - warm) / max(args.steps - warm, 1), 0.0), 1.0)
        return args.min_lr + 0.5 * (args.lr - args.min_lr) * (1.0 + math.cos(math.pi * prog))

    def run_eval(cur_step: int) -> dict:
        ema.eval()
        by_b: dict[str, list[dict]] = {}
        for it in val_ds.items:
            by_b.setdefault(it["bucket"], []).append(it)
        picked = []
        for b in ("zh_core", "zh_short", "cs", "en"):
            picked.extend(by_b.get(b, [])[:2])

        l1_vs_t_4, l1_vs_t_6 = [], []
        with torch.no_grad():
            for idx_p, it in enumerate(picked):
                ids1 = it["ids"].long().unsqueeze(0).to(dev)
                cids1 = it["char_ids"].long().unsqueeze(0).to(dev) if "char_ids" in it else None
                mel_t, _ = teacher.synthesize(ids1, steps=8, cfg_scale=args.cfg_scale, temp=args.temp, seed=20261224 + idx_p, char_ids=cids1)
                mel_4, _ = ema.synthesize(ids1, steps=4, cfg_scale=1.0, temp=args.temp, seed=20261224 + idx_p, char_ids=cids1)
                mel_6, _ = ema.synthesize(ids1, steps=6, cfg_scale=1.0, temp=args.temp, seed=20261224 + idx_p, char_ids=cids1)
                l1_vs_t_4.append(float((mel_4 - mel_t).abs().mean().item()))
                l1_vs_t_6.append(float((mel_6 - mel_t).abs().mean().item()))
                if vocos is not None:
                    tag = f"s{cur_step:06d}_{it['bucket']}_{idx_p:02d}"
                    w4 = np.clip(vocos(mel_4).squeeze(0).detach().float().cpu().numpy(), -1.0, 1.0)
                    sf.write(wav_dir / f"{tag}_4step.wav", w4, 24000)
                    w6 = np.clip(vocos(mel_6).squeeze(0).detach().float().cpu().numpy(), -1.0, 1.0)
                    sf.write(wav_dir / f"{tag}_6step.wav", w6, 24000)
                    tp = wav_dir / f"{it['bucket']}_{idx_p:02d}_teacher8cfg.wav"
                    if not tp.exists():
                        wt = np.clip(vocos(mel_t).squeeze(0).detach().float().cpu().numpy(), -1.0, 1.0)
                        sf.write(tp, wt, 24000)
        rec = {
            "step": cur_step,
            "mel_l1_4step_vs_teacher8cfg": round(float(np.mean(l1_vs_t_4)), 4),
            "mel_l1_6step_vs_teacher8cfg": round(float(np.mean(l1_vs_t_6)), 4),
        }
        with open(out_dir / "metrics.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        print(f"[eval step={cur_step}] {rec}", flush=True)
        return rec

    it_loader = iter(train_loader)
    t0 = time.perf_counter()
    # Log step-0 baseline (4-step cfg=1.0 BEFORE distillation vs 8-step cfg=1.5 teacher)
    run_eval(0)
    student.train()
    for step in range(1, args.steps + 1):
        lr = lr_at(step)
        for pg in opt.param_groups:
            pg["lr"] = lr
        opt.zero_grad(set_to_none=True)
        acc_loss, acc_mse = 0.0, 0.0
        for _ in range(args.grad_accum):
            try:
                batch = next(it_loader)
            except StopIteration:
                it_loader = iter(train_loader)
                batch = next(it_loader)
            ids = batch["ids"].to(dev, non_blocking=True)
            cids = batch["char_ids"].to(dev, non_blocking=True) if batch["char_ids"] is not None else None
            ll = batch["l_lens"].to(dev, non_blocking=True)
            mels = batch["mels"].to(dev, non_blocking=True)
            tl = batch["t_lens"].to(dev, non_blocking=True)
            with torch.amp.autocast("cuda", enabled=use_amp):
                cond, t_fine, xs_coarse, t_mask_c, n_valid = rollout_teacher_trajectory(
                    teacher, ids, cids, ll, mels, tl,
                    n_student_steps=args.student_steps, teacher_substeps=2, cfg_scale=args.cfg_scale, temp=args.temp,
                )
            denom = float(args.grad_accum * args.student_steps)
            for k in range(args.student_steps):
                with torch.amp.autocast("cuda", enabled=use_amp):
                    lk, mk, _ = compute_interval_loss(student, cond, t_fine, xs_coarse, t_mask_c, n_valid, k, teacher_substeps=2)
                    loss_scaled = lk / denom
                scaler.scale(loss_scaled).backward()
                acc_loss += float(lk.item()) / denom
                acc_mse += float(mk.item()) / denom

        scaler.unscale_(opt)
        gnorm = float(torch.nn.utils.clip_grad_norm_(student.parameters(), 1.0))
        scaler.step(opt)
        scaler.update()

        decay = min(0.995, 1.0 - 1.0 / (step + 10.0))
        with torch.no_grad():
            for pe, pm in zip(ema.parameters(), student.parameters()):
                pe.data.mul_(decay).add_(pm.data, alpha=1.0 - decay)

        if dev.type == "mps" and step % 20 == 0:
            torch.mps.empty_cache()

        if step % args.log_every == 0 or step == args.steps:
            sps = step / max(time.perf_counter() - t0, 1e-6)
            eta = (args.steps - step) / max(sps, 1e-6) / 60.0
            print(f"step {step:5d}/{args.steps} | lr={lr:.2e} | loss={acc_loss:.4f} mse={acc_mse:.4f} | g={gnorm:.2f} | {sps:.2f} step/s | eta={eta:.1f}m", flush=True)
            with open(out_dir / "train_steps.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"step": step, "lr": round(lr, 8), "loss": round(acc_loss, 5), "mse": round(acc_mse, 5), "gnorm": round(gnorm, 3)}) + "\n")

        if step % args.eval_every == 0 or step == args.steps:
            run_eval(step)
            torch.save(
                {"step": step, "arch": arch, "cfg_distilled": True, "student_steps": args.student_steps,
                 "ema": {k: v.half() if v.is_floating_point() and v.numel() >= 4096 else v for k, v in ema.state_dict().items()},
                 "mel_mean": mel_mean, "mel_std": mel_std},
                out_dir / f"s3_cfg4_ema_s{step}.pt",
            )
            student.train()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--train", action="store_true")
    ap.add_argument("--init-ckpt", default=str(ROOT / "checkpoints/v25_s3v2_flow/s3_ema_s20000.pt"))
    ap.add_argument("--student-decoder-init", default="", help="Optional 4-step checkpoint to warm-start student.decoder")
    ap.add_argument("--data-dir", default=str(ROOT / "data/v25_s3v2_features"))
    ap.add_argument("--out-dir", default=str(ROOT / "checkpoints/v25_s3v2_cfg4"))
    ap.add_argument("--vocos-ckpt", default=str(ROOT / ".tmp/vocos24k/pytorch_model.bin"))
    ap.add_argument("--student-steps", type=int, default=4)
    ap.add_argument("--cfg-scale", type=float, default=1.5)
    ap.add_argument("--temp", type=float, default=0.667)
    ap.add_argument("--steps", type=int, default=5000)
    ap.add_argument("--warmup", type=int, default=300)
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--grad-accum", type=int, default=2)
    ap.add_argument("--lr", type=float, default=1.5e-4)
    ap.add_argument("--min-lr", type=float, default=5e-6)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--log-every", type=int, default=100)
    ap.add_argument("--eval-every", type=int, default=2500)
    args = ap.parse_args()

    if args.selftest:
        selftest()
    elif args.train:
        train(args)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
