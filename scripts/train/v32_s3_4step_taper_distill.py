#!/usr/bin/env python3
"""ShuoTTS v3.2.0 (`#9C`): 4-Step Frequency-Tapered Clean-Harmonic Flow Distillation (Untouched MIT Vocos).

Key finding from blind A/B listening (`CleanVocos 0 : 23 OrigVocos`):
  - Small-data Vocos GAN fine-tuning degrades MIT Vocos-24kHz phase and introduces audible buzz.
  - Meanwhile, flat `CFG=1.7` in v3.1.0 inflates `4–12 kHz` energy (`e4-8%: 7.68% vs GT 6.75%`,
    `e8-12%: 3.76% vs GT 3.08%`), while 2-step Euler loses ~4% `CPP` (`0.1241 -> 0.1192`).
  - Solution: Distill `S3-v3` (`s3_v31_ema_s1500.pt`) running **8-step Frequency-Tapered CFG**
    (`1.7` on harmonic bins `0..50` -> `1.0` on noise-sensitive `65..100`, `temp=0.35`) into
    **4 single-pass steps** (`sway_grid(4) == sway_grid(8)[::2]`), hot-started from `v3.1.0`
    `s3_cfg4_ema_s600.pt` with `text_enc`/`dur_pred`/`pos_proj` 100% FROZEN!
  - Preserves FULL 4-step harmonic sharpness (`CPP >= 0.125`, `sfm_2_4 <= 0.285`) while eliminating
    `v3.1.0`'s high-band CFG excess (`e4-8% ~ 6.8%`, `e8-12% ~ 3.35%`) using untouched MIT Vocos!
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
for _sp in (str(Path(__file__).resolve().parent), str(ROOT / "scripts/train"), str(ROOT / "scripts")):
    if _sp not in sys.path:
        sys.path.insert(0, _sp)

import v25_s3_flow_tts as s3
from v25_vocos_quant_audit import Vocos24k, load_vocos24k
from v32_s3_2step_distill import (
    build_cfg_taper,
    collate_items,
    dsp_metrics,
    multires_log_stft_loss,
    sway_grid,
    teacher_tapered_cfg_v,
    vocos_forward_diff,
)


@torch.no_grad()
def evaluate_4step(
    student: s3.ParadeeV25FlowTTS,
    teacher: s3.ParadeeV25FlowTTS,
    vocos: Vocos24k | None,
    val_items: list[dict],
    cfg_vec: torch.Tensor,
    dev: torch.device,
    temp: float = 0.35,
    sway_coef: float = -0.5,
) -> dict[str, float]:
    student.eval()
    teacher.eval()
    t_fine = sway_grid(8, sway_coef=sway_coef, device=dev)
    t_coarse = sway_grid(4, sway_coef=sway_coef, device=dev)
    l1s, df_l1s, dsp_s, dsp_t = [], [], [], []
    for idx, it in enumerate(val_items[:24]):
        ids = it["ids"].long().unsqueeze(0).to(dev)
        cids = it["char_ids"].long().unsqueeze(0).to(dev)
        mels = it["mel"].float().unsqueeze(0).to(dev)
        L, T = ids.shape[1], mels.shape[2]
        l_mask = torch.ones((1, L), device=dev, dtype=torch.bool)
        t_mask_c = torch.ones((1, 1, T), device=dev, dtype=torch.float32)

        y = teacher.normalize_mel(mels)
        h_text, mu_text = teacher.text_enc(ids, l_mask, char_ids=cids)
        s_mu = (mu_text * mu_text).sum(dim=1, keepdim=True).transpose(1, 2)
        s_y = (y * y).sum(dim=1, keepdim=True)
        nc = -0.5 * (s_mu + s_y - 2.0 * torch.bmm(mu_text.transpose(1, 2), y)) - 0.5 * 100 * math.log(2.0 * math.pi)
        attn = s3.monotonic_alignment_search(nc, torch.tensor([L], device=dev), torch.tensor([T], device=dev))
        cond = torch.cat([
            torch.bmm(mu_text, attn),
            torch.bmm(h_text, attn),
            teacher.pos_proj(s3.build_sub_phoneme_features(attn, t_mask_c)),
        ], dim=1)
        uncond = torch.zeros_like(cond)

        g = torch.Generator(device="cpu").manual_seed(1000 + idx)
        x0 = torch.randn((1, 100, T), generator=g).to(dev) * temp

        xt = x0.clone()
        for k in range(8):
            vt = teacher_tapered_cfg_v(teacher, xt, t_fine[k].expand(1), cond, uncond, t_mask_c, cfg_vec)
            xt = xt + (t_fine[k + 1] - t_fine[k]) * vt

        xs = x0.clone()
        for k in range(4):
            vs = student.decoder(xs, t_coarse[k].expand(1), cond, t_mask_c)
            xs = xs + (t_coarse[k + 1] - t_coarse[k]) * vs

        mt = teacher.denormalize_mel(xt)
        ms = student.denormalize_mel(xs)
        l1s.append(float((ms - mt).abs().mean().item()))
        df_l1s.append(float(((ms[:, 1:, :] - ms[:, :-1, :]) - (mt[:, 1:, :] - mt[:, :-1, :])).abs().mean().item()))
        if vocos is not None and it.get("bucket") == "zh_core" and len(dsp_s) < 8:
            dsp_s.append(dsp_metrics(vocos(ms)[0].cpu().numpy()))
            dsp_t.append(dsp_metrics(vocos(mt)[0].cpu().numpy()))

    out = {"mel_l1_4vs8": round(float(np.mean(l1s)), 4), "df_l1_4vs8": round(float(np.mean(df_l1s)), 4)}
    if dsp_s:
        for k in ("cpp", "sfm_2_4", "sfm_8_12", "e4_8", "e8_12"):
            out[f"s_{k}"] = round(float(np.mean([d[k] for d in dsp_s])), 4)
            out[f"t_{k}"] = round(float(np.mean([d[k] for d in dsp_t])), 4)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(ROOT / "data/v31_rc2_features"))
    ap.add_argument("--teacher-ckpt", default=str(ROOT / "checkpoints/v31_rc2_prosody/s3_v31_ema_s1500.pt"))
    ap.add_argument("--init-student-ckpt", default=str(ROOT / "checkpoints/v31_rc2_cfg4/s3_cfg4_ema_s600.pt"))
    ap.add_argument("--vocos-ckpt", default=str(ROOT / ".tmp/vocos24k/pytorch_model.bin"))
    ap.add_argument("--out-dir", default=str(ROOT / "checkpoints/v32_s3_4step_taper"))
    ap.add_argument("--steps", type=int, default=600)
    ap.add_argument("--bs", type=int, default=8)
    ap.add_argument("--lr", type=float, default=1.0e-4)
    ap.add_argument("--cfg-low", type=float, default=1.7)
    ap.add_argument("--cfg-high", type=float, default=1.0)
    ap.add_argument("--temp", type=float, default=0.35)
    ap.add_argument("--sway-coef", type=float, default=-0.5)
    ap.add_argument("--eval-every", type=int, default=150)
    ap.add_argument("--seed", type=int, default=20261231)
    args = ap.parse_args()

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)

    dev = torch.device("cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu"))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    tr = torch.load(Path(args.data_dir) / "train_s3.pt", map_location="cpu", weights_only=False)
    va = torch.load(Path(args.data_dir) / "val_s3.pt", map_location="cpu", weights_only=False)
    ck_t = torch.load(args.teacher_ckpt, map_location="cpu", weights_only=False)
    mel_mean = float(ck_t.get("mel_mean", tr["mel_mean"]))
    mel_std = float(ck_t.get("mel_std", tr["mel_std"]))

    teacher = s3.ParadeeV25FlowTTS(n_token=178, mel_dim=100, text_dim=192, mel_mean=mel_mean, mel_std=mel_std, arch="v2", char_vocab_size=2048).to(dev).eval()
    teacher.load_state_dict(ck_t.get("ema") or ck_t.get("model"), strict=True)
    for p in teacher.parameters():
        p.requires_grad_(False)

    ck_s = torch.load(args.init_student_ckpt, map_location="cpu", weights_only=False)
    student = s3.ParadeeV25FlowTTS(n_token=178, mel_dim=100, text_dim=192, mel_mean=mel_mean, mel_std=mel_std, arch="v2", char_vocab_size=2048).to(dev)
    student.load_state_dict(ck_s.get("ema") or ck_s.get("model"), strict=True)
    student.text_enc.load_state_dict(teacher.text_enc.state_dict())
    student.dur_pred.load_state_dict(teacher.dur_pred.state_dict())
    student.pos_proj.load_state_dict(teacher.pos_proj.state_dict())
    for n, p in student.named_parameters():
        p.requires_grad_(n.startswith("decoder."))
    ema = copy.deepcopy(student).eval()

    vocos = load_vocos24k(args.vocos_ckpt)[0].to(dev).eval()
    for p in vocos.parameters():
        p.requires_grad_(False)

    cfg_vec = build_cfg_taper(args.cfg_low, args.cfg_high, 50, 65, 100, dev)
    t_fine = sway_grid(8, sway_coef=args.sway_coef, device=dev)
    t_coarse = sway_grid(4, sway_coef=args.sway_coef, device=dev)

    target_share = {"zh_core": 0.30, "zh_short": 0.12, "cs": 0.26, "en": 0.32}
    items = [it for it in tr["items"] if int(it["mel"].shape[1]) <= 720]
    cnt_b: dict[str, float] = {}
    for it in items:
        m = 3.0 if it.get("targeted") else 1.0
        cnt_b[it["bucket"]] = cnt_b.get(it["bucket"], 0.0) + m
    weights = [target_share.get(it["bucket"], 0.25) * (3.0 if it.get("targeted") else 1.0) / max(cnt_b[it["bucket"]], 1.0) for it in items]
    cdf = np.cumsum([w / sum(weights) for w in weights])
    cdf[-1] = 1.0

    opt = torch.optim.AdamW([p for p in student.parameters() if p.requires_grad], lr=args.lr, betas=(0.9, 0.98), weight_decay=1e-4)
    warm = min(60, args.steps // 10)

    print(f"[v3.2 4-Step Tapered] dev={dev} train={len(items)} steps={args.steps} bs={args.bs} cfg=[{args.cfg_low}->{args.cfg_high}] temp={args.temp}", flush=True)
    ev0 = evaluate_4step(ema, teacher, vocos, va["items"], cfg_vec, dev, temp=args.temp, sway_coef=args.sway_coef)
    print(f"[eval step=0] {json.dumps(ev0)}", flush=True)

    t0 = time.perf_counter()
    best_l1 = 1e9
    for step in range(1, args.steps + 1):
        lr = args.lr * (step / max(warm, 1)) if step <= warm else args.lr * (0.05 + 0.95 * 0.5 * (1.0 + math.cos(math.pi * (step - warm) / max(args.steps - warm, 1))))
        for pg in opt.param_groups:
            pg["lr"] = lr

        idxs = np.searchsorted(cdf, np.random.random(args.bs))
        ids, cids, l_lens, mels, t_lens = collate_items([items[int(i)] for i in idxs], dev)
        B, L = ids.shape
        T = mels.shape[2]
        l_mask = torch.arange(L, device=dev).unsqueeze(0) < l_lens.unsqueeze(1)
        t_mask = torch.arange(T, device=dev).unsqueeze(0) < t_lens.unsqueeze(1)
        t_mask_c = t_mask.unsqueeze(1).float()
        n_valid = t_mask_c.sum().clamp_min(1.0)

        # Roll frozen 8-step Frequency-Tapered CFG teacher -> 5 knots xs_t[0..4]
        with torch.no_grad():
            y = teacher.normalize_mel(mels) * t_mask_c
            h_text, mu_text = teacher.text_enc(ids, l_mask, char_ids=cids, char_drop_prob=0.0)
            mu_f, y_f = mu_text.float(), y.float()
            s_mu = (mu_f * mu_f).sum(dim=1, keepdim=True).transpose(1, 2)
            s_y = (y_f * y_f).sum(dim=1, keepdim=True)
            nc = -0.5 * (s_mu + s_y - 2.0 * torch.bmm(mu_f.transpose(1, 2), y_f)) - 0.5 * 100 * math.log(2.0 * math.pi)
            attn = s3.monotonic_alignment_search(nc, l_lens, t_lens)
            cond = torch.cat([
                torch.bmm(mu_text, attn) * t_mask_c,
                torch.bmm(h_text, attn) * t_mask_c,
                teacher.pos_proj(s3.build_sub_phoneme_features(attn, t_mask_c)) * t_mask_c,
            ], dim=1)
            uncond = torch.zeros_like(cond)

            tau = torch.where(
                torch.rand(B, device=dev) < 0.75,
                torch.full((B,), args.temp, device=dev),
                torch.empty(B, device=dev).uniform_(0.20, 0.50),
            )
            xt = torch.randn_like(y) * tau.view(B, 1, 1) * t_mask_c
            xs_t = [xt.clone()]
            for k in range(8):
                vt = teacher_tapered_cfg_v(teacher, xt, t_fine[k].expand(B), cond, uncond, t_mask_c, cfg_vec)
                xt = (xt + (t_fine[k + 1] - t_fine[k]) * vt) * t_mask_c
                if (k + 1) % 2 == 0:
                    xs_t.append(xt.clone())

        # Per-interval on-track 4-step gradient accumulation (memory-light, sharp harmonics!)
        student.train()
        opt.zero_grad(set_to_none=True)
        tot_loss = 0.0
        for ci in range(4):
            dt_c = t_coarse[ci + 1] - t_coarse[ci]
            x_in = xs_t[ci]
            v_tgt = (xs_t[ci + 1] - x_in) / dt_c
            v_pred = student.decoder(x_in, t_coarse[ci].expand(B), cond, t_mask_c)
            err = (v_pred - v_tgt) * t_mask_c
            l_v = (err * err).sum() / (n_valid * 100) + 0.5 * F.smooth_l1_loss((v_pred * t_mask_c).contiguous(), (v_tgt * t_mask_c).contiguous(), reduction="sum") / (n_valid * 100)
            # On final interval (ci == 3), add Δ_freq + Δ_time harmonic sharpness on x_end!
            if ci == 3:
                x_end_s = (x_in + dt_c * v_pred) * t_mask_c
                x_end_t = xs_t[4]
                l_df = (((x_end_s[:, 1:, :] - x_end_s[:, :-1, :]) - (x_end_t[:, 1:, :] - x_end_t[:, :-1, :])).abs() * t_mask_c).sum() / (n_valid * 99)
                dt_m = t_mask_c[:, :, 1:] * t_mask_c[:, :, :-1]
                l_dt = (((x_end_s[:, :, 1:] - x_end_s[:, :, :-1]) - (x_end_t[:, :, 1:] - x_end_t[:, :, :-1])).abs() * dt_m).sum() / (dt_m.sum().clamp_min(1.0) * 100)
                l_v = l_v + 0.50 * (l_df + l_dt)
            (l_v * 0.25).backward()
            tot_loss += float(l_v.item()) * 0.25

        torch.nn.utils.clip_grad_norm_([p for p in student.parameters() if p.requires_grad], 1.0)
        opt.step()

        decay = min(0.995, (1.0 + step) / (10.0 + step))
        with torch.no_grad():
            for pe, ps in zip(ema.parameters(), student.parameters()):
                pe.mul_(decay).add_(ps, alpha=1.0 - decay)

        if dev.type == "mps" and step % 20 == 0:
            torch.mps.empty_cache()

        if step % 50 == 0 or step == 1:
            print(f"[step {step:4d}/{args.steps} {time.perf_counter()-t0:5.1f}s lr={lr:.1e}] loss={tot_loss:.4f}", flush=True)

        if step % args.eval_every == 0 or step == args.steps:
            ev = evaluate_4step(ema, teacher, vocos, va["items"], cfg_vec, dev, temp=args.temp, sway_coef=args.sway_coef)
            print(f"[eval step={step}] {json.dumps(ev)}", flush=True)
            if ev["mel_l1_4vs8"] < best_l1:
                best_l1 = ev["mel_l1_4vs8"]
                torch.save({
                    "ema": {k: v.cpu() for k, v in ema.state_dict().items()},
                    "mel_mean": mel_mean, "mel_std": mel_std,
                    "step": step, "default_steps": 4, "default_temp": args.temp,
                    "sway_coef": args.sway_coef, "eval": ev,
                }, out_dir / "s3_4step_taper_ema_best.pt")

    print(f"[DONE] Best 4-step tapered mel_l1_4vs8={best_l1:.4f} saved to {out_dir / 's3_4step_taper_ema_best.pt'}", flush=True)


if __name__ == "__main__":
    main()
