#!/usr/bin/env python3
"""v2.5 S1-v5: Split-Band Physics Clarity Refinement for 3.016M Mini-VoxCPM CausalSnakeDecoder.

Directly fixes the exact muffled/veiled ("糊、不清晰") root causes measured by band-by-band
forensics against VoxCPM1.5 Official 42.9M Oracle (2026-12-20):
  1. Below 4.0 kHz, VoxCPM1.5's 25 Hz z IS phase-locked (Oracle corr: 0-1k=0.980, 1-2k=0.918,
     2-4k=0.687). S1-v4 locked 0-1k (corr=0.955) but dropped to corr=0.300 / SI-SDR=-10.78 dB /
     level=-2.35 dB in the critical 2-4 kHz presence/clarity band!
     -> Fix: Explicit FFT-Bandpass SI-SDR on 1-2 kHz (0.4x) and 2-4 kHz (0.6x) + 0-4 kHz ONLY
        Complex STFT (Re+Im) with 3x boost on 1-4 kHz bins!
  2. Above 4.0 kHz, even Official 42.9M Oracle is stochastic (corr: 4-6k=0.137, 6-8k=0.040).
     Applying Complex STFT (Re+Im) above 4 kHz in S1-v4 averaged high frequencies toward zero,
     causing -2.98 dB rolloff in 4-6 kHz and muffling consonants & air!
     -> Fix: ZERO Complex STFT above 4.0 kHz! Supervise 2-12 kHz purely with phase-invariant
        High-Band Log-Mag + SC STFT (4.0x) + 6-Scale DAC Mel (10.0x) + active high-LR GAN
        (lr_d = 2x lr_g = 4e-4, adv=2.5, fm=4.0) so the discriminator carves razor-sharp
        3-12 kHz consonants and upper harmonics instead of sleeping at d_loss=1.74!
  3. Full 24h bilingual training cache (~21k utts) + 15,000 steps hot-started from S1-v4 s10000.

Validation explicitly tracks every presence/clarity metric:
  val_sisdr_db, sdr_1_2k, sdr_2_4k, corr_2_4k, lvl_2_4k_db, lvl_4_6k_db,
  band_1_25k_pred, flat_6_8k_pred, val_mel_3scale, gd_coh, if_coh, mod25_ratio.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import soundfile as sf
import torch
import torch.nn as nn
import torch.nn.functional as F

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
import v25_s1_voxdistill_fast as S1F  # noqa: E402
import v25_s1_v2_phase as S1V2  # noqa: E402
import v25_s1_v3_snake as V3  # noqa: E402
import v25_s1_v4_phase_snake as V4  # noqa: E402

SR_OUT = V3.SR_OUT
LATENT_HOP_24K = V3.LATENT_HOP_24K
DECODER_BUDGET = V3.DECODER_BUDGET


# ==============================================================================
# 1. Exact Split-Band Clarity Loss (0-4k Phase-Exact + 2-12k Mag-Only!)
# ==============================================================================
def fft_bandpass(x: torch.Tensor, lo_hz: float, hi_hz: float, sr: int = SR_OUT) -> torch.Tensor:
    """Exact zero-phase FFT bandpass filter in FP32 for sub-band SI-SDR supervision."""
    xf = x.float()
    n = xf.shape[-1]
    spec = torch.fft.rfft(xf, dim=-1)
    freqs = torch.fft.rfftfreq(n, d=1.0 / sr, device=xf.device)
    mask = ((freqs >= lo_hz) & (freqs < hi_hz)).to(spec.dtype)
    return torch.fft.irfft(spec * mask, n=n, dim=-1)


class SplitBandClarityLoss(nn.Module):
    """0-4 kHz phase-exact (bandpass SI-SDR + 3x mid-boosted <=4kHz Complex STFT) +
    2-12 kHz phase-invariant Log-Mag/SC STFT + 6-scale DAC Mel."""

    def __init__(self):
        super().__init__()
        self.dac_loss = V3.DACMultiScaleLoss()
        self.ffts = (256, 512, 1024, 2048)
        for n in self.ffts:
            self.register_buffer(f"win_{n}", torch.hann_window(n, periodic=True), persistent=False)
            freqs = torch.fft.rfftfreq(n, d=1.0 / SR_OUT)
            # Phase weight strictly <= 4.0 kHz (1.0x on 0-1kHz, 3.0x on 1-4kHz, ZERO >4kHz!)
            pw = torch.where(
                freqs <= 4000.0,
                torch.where(freqs >= 1000.0, torch.full_like(freqs, 3.0), torch.ones_like(freqs)),
                torch.zeros_like(freqs),
            )
            self.register_buffer(f"pw_{n}", pw.view(1, -1, 1), persistent=False)
            # High-band magnitude mask (2.0-12.0 kHz: 1.0x on 2-4kHz, 1.5x on 4-12kHz)
            hm = torch.where(
                freqs >= 2000.0,
                torch.where(freqs >= 4000.0, torch.full_like(freqs, 1.5), torch.ones_like(freqs)),
                torch.zeros_like(freqs),
            )
            self.register_buffer(f"hm_{n}", hm.view(1, -1, 1), persistent=False)

    def forward(
        self, pred: torch.Tensor, target: torch.Tensor
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        p, t = pred.float(), target.float()

        # 1. Multi-band SI-SDR (locks full-band + 1-2kHz + critical 2-4kHz presence band!)
        l_sdr_full = V4.sisdr_loss(p, t)
        l_sdr_1_2k = V4.sisdr_loss(fft_bandpass(p, 1000.0, 2000.0), fft_bandpass(t, 1000.0, 2000.0))
        l_sdr_2_4k = V4.sisdr_loss(fft_bandpass(p, 2000.0, 4000.0), fft_bandpass(t, 2000.0, 4000.0))

        # 2. Split-band STFT: <=4kHz Complex (Re+Im, 3x on 1-4kHz) + >=2kHz Phase-Invariant Log-Mag!
        l_cstft_4k = p.new_tensor(0.0)
        l_himag = p.new_tensor(0.0)
        for n in self.ffts:
            win = getattr(self, f"win_{n}")
            pw = getattr(self, f"pw_{n}")
            hm = getattr(self, f"hm_{n}")
            hop = n // 4
            Sp = torch.stft(p, n, hop, n, win, center=True, return_complex=True)
            St = torch.stft(t, n, hop, n, win, center=True, return_complex=True)
            mp, mt = Sp.abs(), St.abs()

            # <= 4 kHz ONLY complex phase loss (ZERO averaging penalty above 4 kHz!)
            sp_c = Sp / (mp.clamp_min(1e-5) ** 0.7)
            st_c = St / (mt.clamp_min(1e-5) ** 0.7)
            diff_c = ((sp_c.real - st_c.real).abs() + (sp_c.imag - st_c.imag).abs()) * pw
            l_cstft_4k = l_cstft_4k + diff_c.sum() / (pw.sum() * p.shape[0] * Sp.shape[-1] + 1e-8)

            # 2-12 kHz phase-invariant log-magnitude + spectral convergence (cures -2.98 dB rolloff!)
            log_diff = (torch.log(mp.clamp_min(1e-5)) - torch.log(mt.clamp_min(1e-5))).abs() * hm
            lm_hi = log_diff.sum() / (hm.sum() * p.shape[0] * Sp.shape[-1] + 1e-8)
            hm_bin = (hm > 0).float()
            sc_hi = torch.norm((mt - mp) * hm_bin, p="fro") / (torch.norm(mt * hm_bin, p="fro") + 1e-6)
            l_himag = l_himag + (lm_hi + sc_hi)

        l_cstft_4k = l_cstft_4k / len(self.ffts)
        l_himag = l_himag / len(self.ffts)
        l_mel6, _ = self.dac_loss(p, t)
        return l_sdr_full, l_sdr_1_2k, l_sdr_2_4k, l_cstft_4k, l_himag, l_mel6


# ==============================================================================
# 2. Band-by-Band Validation (Tracks 1-2k, 2-4k, 4-6k Clarity Directly!)
# ==============================================================================
def band_metrics_np(g: np.ndarray, p: np.ndarray, lo: float, hi: float, sr: int = SR_OUT) -> Tuple[float, float, float]:
    """Return (level_diff_db, band_sisdr_db, corr) on [lo, hi) Hz."""
    n = min(len(g), len(p))
    g, p = g[:n], p[:n]
    Sg, Sp = np.fft.rfft(g), np.fft.rfft(p)
    fr = np.fft.rfftfreq(n, 1.0 / sr)
    m = (fr >= lo) & (fr < hi)
    gb = np.fft.irfft(np.where(m, Sg, 0.0), n=n)
    pb = np.fft.irfft(np.where(m, Sp, 0.0), n=n)
    eg = float(np.mean(gb * gb)) + 1e-12
    ep = float(np.mean(pb * pb)) + 1e-12
    lvl_db = float(10.0 * np.log10(ep / eg))
    gb0, pb0 = gb - gb.mean(), pb - pb.mean()
    alpha = float(np.dot(pb0, gb0) / (np.dot(gb0, gb0) + 1e-12))
    proj = alpha * gb0
    err = pb0 - proj
    sdr_db = float(10.0 * np.log10((np.dot(proj, proj) + 1e-12) / (np.dot(err, err) + 1e-12)))
    corr = float(np.corrcoef(gb, pb)[0, 1]) if np.std(pb) > 1e-8 and np.std(gb) > 1e-8 else 0.0
    return lvl_db, sdr_db, corr


@torch.no_grad()
def evaluate_v5(
    dec: V3.MiniVoxCPMDecoder,
    val_items: List[dict],
    loss_fn: SplitBandClarityLoss,
    device: torch.device,
    sample_dir: Optional[Path],
    step: int,
) -> dict:
    dec.eval()
    mel3s, sdrs, corrs, acs_gt, acs_pr = [], [], [], [], []
    sdr12s, sdr24s, corr24s, lvl24s, lvl46s = [], [], [], [], []
    flats_gt, flats_pr, gds, ifs, mod25s = [], [], [], [], []
    by_lang: Dict[str, List[float]] = {"zh": [], "en": []}
    if sample_dir:
        sample_dir.mkdir(parents=True, exist_ok=True)
    saved = {"zh": 0, "en": 0}

    for it in val_items:
        z = it["z"].float().unsqueeze(0).to(device)
        w24_np = it["wav24"].float().numpy() / 32767.0
        t24 = torch.from_numpy(w24_np).unsqueeze(0).to(device)
        pred = dec(z)
        T_min = min(pred.shape[-1], t24.shape[-1])
        pred_c, t24_c = pred[:, :T_min], t24[:, :T_min]
        m3 = loss_fn.dac_loss.eval_mel_3scale(pred_c, t24_c)
        sdr_db = float(-V4.sisdr_loss(pred_c, t24_c).item())
        mel3s.append(m3)
        sdrs.append(sdr_db)
        lang = it.get("lang", "zh")
        if lang in by_lang:
            by_lang[lang].append(m3)

        p_np = np.clip(pred_c.squeeze(0).cpu().numpy(), -1.0, 1.0)
        g_np = w24_np[:T_min]
        corrs.append(float(np.corrcoef(g_np, p_np)[0, 1]) if np.std(p_np) > 1e-6 else 0.0)
        _, s12, _ = band_metrics_np(g_np, p_np, 1000.0, 2000.0)
        l24, s24, c24 = band_metrics_np(g_np, p_np, 2000.0, 4000.0)
        l46, _, _ = band_metrics_np(g_np, p_np, 4000.0, 6000.0)
        sdr12s.append(s12)
        sdr24s.append(s24)
        corr24s.append(c24)
        lvl24s.append(l24)
        lvl46s.append(l46)
        acs_gt.append(V4.band_1_25k_harmonicity(g_np, SR_OUT))
        acs_pr.append(V4.band_1_25k_harmonicity(p_np, SR_OUT))
        flats_gt.append(S1F.power_spectral_flatness_6_8k(g_np, SR_OUT))
        flats_pr.append(S1F.power_spectral_flatness_6_8k(p_np, SR_OUT))
        gd, ifc, m25 = S1V2.phase_coherence_metrics(g_np, p_np, SR_OUT)
        gds.append(gd)
        ifs.append(ifc)
        mod25s.append(m25)
        if sample_dir and saved.get(lang, 99) < 4:
            k = saved[lang]
            saved[lang] += 1
            sf.write(sample_dir / f"s{step:06d}_{lang}_{k:02d}_gt.wav", g_np, SR_OUT)
            sf.write(sample_dir / f"s{step:06d}_{lang}_{k:02d}_pred.wav", p_np, SR_OUT)

    dec.train()
    return {
        "step": step,
        "val_sisdr_db": round(float(np.mean(sdrs)), 2),
        "val_corr": round(float(np.mean(corrs)), 4),
        "sdr_1_2k": round(float(np.mean(sdr12s)), 2),
        "sdr_2_4k": round(float(np.mean(sdr24s)), 2),
        "corr_2_4k": round(float(np.mean(corr24s)), 4),
        "lvl_2_4k_db": round(float(np.mean(lvl24s)), 2),
        "lvl_4_6k_db": round(float(np.mean(lvl46s)), 2),
        "band_1_25k_gt": round(float(np.mean(acs_gt)), 4),
        "band_1_25k_pred": round(float(np.mean(acs_pr)), 4),
        "val_mel_3scale": round(float(np.mean(mel3s)), 4),
        "val_mel_zh": round(float(np.mean(by_lang["zh"])), 4) if by_lang["zh"] else None,
        "val_mel_en": round(float(np.mean(by_lang["en"])), 4) if by_lang["en"] else None,
        "gd_coh": round(float(np.mean(gds)), 4),
        "if_coh": round(float(np.mean(ifs)), 4),
        "mod25_ratio": round(float(np.median(mod25s)), 3),
        "flat_6_8k_gt": round(float(np.mean(flats_gt)), 4),
        "flat_6_8k_pred": round(float(np.mean(flats_pr)), 4),
    }


def train_v5(args: argparse.Namespace) -> None:
    device = torch.device("cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu"))
    cache_dir = Path(args.cache_dir)
    meta = json.loads((cache_dir / "meta.json").read_text(encoding="utf-8"))
    val_items = torch.load(cache_dir / "val.pt", map_location="cpu", weights_only=False)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    dec = V3.MiniVoxCPMDecoder().to(device)
    dec_ema = copy.deepcopy(dec).eval()
    for p in dec_ema.parameters():
        p.requires_grad_(False)
    n_params = sum(p.numel() for p in dec.parameters())
    assert n_params <= DECODER_BUDGET

    disc = V3.DACDiscriminator().to(device)
    loss_fn = SplitBandClarityLoss().to(device)

    # Give Discriminator 2x LR (4e-4 vs 2e-4) so it actively carves 3-12 kHz crisp harmonics instead of sleeping at d=1.74!
    lr_d = args.lr_d if args.lr_d > 0 else args.lr * 2.0
    opt_g = torch.optim.AdamW(dec.parameters(), lr=args.lr, betas=(0.8, 0.99), weight_decay=1e-2)
    opt_d = torch.optim.AdamW(disc.parameters(), lr=lr_d, betas=(0.8, 0.99), weight_decay=1e-2)
    t_max = args.total_steps if args.total_steps > 0 else args.steps
    sched_g = torch.optim.lr_scheduler.CosineAnnealingLR(opt_g, T_max=t_max, eta_min=args.lr * 0.05)
    sched_d = torch.optim.lr_scheduler.CosineAnnealingLR(opt_d, T_max=t_max, eta_min=lr_d * 0.05)

    use_amp = bool(args.amp and device.type == "cuda")
    amp_dtype = torch.bfloat16 if (use_amp and torch.cuda.get_device_capability(0)[0] >= 8) else torch.float16
    scaler_g = torch.amp.GradScaler("cuda", enabled=(use_amp and amp_dtype == torch.float16))
    scaler_d = torch.amp.GradScaler("cuda", enabled=(use_amp and amp_dtype == torch.float16))

    start_step = 0
    g_gan_start = args.gan_start
    ckpt_last = out_dir / "last.pt"
    if args.resume and ckpt_last.exists():
        ck = torch.load(ckpt_last, map_location=device, weights_only=False)
        dec.load_state_dict(ck["dec"])
        dec_ema.load_state_dict(ck.get("dec_ema", ck["dec"]))
        disc.load_state_dict(ck["disc"])
        opt_g.load_state_dict(ck["opt_g"])
        opt_d.load_state_dict(ck["opt_d"])
        sched_g.load_state_dict(ck["sched_g"])
        sched_d.load_state_dict(ck["sched_d"])
        start_step = int(ck["step"])
        print(f"[S1-v5] Resumed full state from step {start_step}", flush=True)
    elif args.init_ema and Path(args.init_ema).exists():
        ck = torch.load(args.init_ema, map_location=device, weights_only=False)
        sd = ck["dec_ema"] if "dec_ema" in ck else ck
        dec.load_state_dict(sd)
        dec_ema.load_state_dict(sd)
        g_gan_start = max(args.gan_start, 200)
        print(
            f"[S1-v5] Hot-started from {args.init_ema} (prev_step={ck.get('step', '?')}) -> "
            f"split-band clarity step 0/{t_max} (lr_g={args.lr}, lr_d={lr_d}, g_gan_start={g_gan_start})",
            flush=True,
        )

    print(
        f"[S1-v5] Split-Band Clarity Snake | device={device} | params={n_params:,} ({n_params/1e6:.3f}M) | "
        f"train={meta['n_train']} utts ({meta['total_audio_h']}h) | val={len(val_items)} | "
        f"chunk={args.chunk_frames}f ({args.chunk_frames*0.04:.2f}s) | AMP={use_amp} ({amp_dtype}) | "
        f"target={args.steps}/{t_max}",
        flush=True,
    )

    buf = S1F.ShardedLatentBuffer(cache_dir, meta["shards"], chunk_frames=args.chunk_frames, seed=args.seed + start_step)
    t0 = time.perf_counter()
    step = start_step

    while step < args.steps:
        z, w24 = buf.sample_batch(args.bs)
        z = z.to(device, non_blocking=True)
        w24 = w24.to(device, non_blocking=True)
        use_gan = step >= args.gan_start

        d_loss_val = 0.0
        if use_gan:
            with torch.amp.autocast("cuda", dtype=amp_dtype, enabled=use_amp):
                with torch.no_grad():
                    fake_d = dec(z)
                real_outs, _ = disc(w24)
                fake_outs, _ = disc(fake_d.detach())
                d_loss = sum(
                    torch.mean(F.relu(1.0 - r)) + torch.mean(F.relu(1.0 + f))
                    for r, f in zip(real_outs, fake_outs)
                ) / len(real_outs)
            opt_d.zero_grad(set_to_none=True)
            scaler_d.scale(d_loss).backward()
            scaler_d.unscale_(opt_d)
            nn.utils.clip_grad_norm_(disc.parameters(), 5.0)
            scaler_d.step(opt_d)
            scaler_d.update()
            d_loss_val = float(d_loss.item())

        with torch.amp.autocast("cuda", dtype=amp_dtype, enabled=use_amp):
            pred = dec(z)
            l_sdr, l_s12, l_s24, l_c4k, l_himag, l_mel6 = loss_fn(pred, w24)
            # Split-Band Physics Loss:
            #   0-4 kHz phase-exact (full + 1-2k + 2-4k SI-SDR + <=4kHz Complex STFT)
            #   2-12 kHz pure magnitude (4x High-Band Mag + 10x DAC Mel) + Active GAN (2.5x Adv + 4.0x FM)
            g_loss = (
                0.25 * l_sdr
                + 0.40 * l_s12
                + 0.60 * l_s24
                + 4.0 * l_c4k
                + 4.0 * l_himag
                + 10.0 * l_mel6
            )
            adv_val, fm_val = 0.0, 0.0
            if use_gan and step >= g_gan_start:
                _, real_fmaps = disc(w24)
                fake_outs, fake_fmaps = disc(pred)
                adv_l = sum(torch.mean(F.relu(1.0 - f)) for f in fake_outs) / len(fake_outs)
                fm_l = sum(
                    sum(F.l1_loss(ff, rf.detach()) for ff, rf in zip(fms_f, fms_r))
                    for fms_f, fms_r in zip(fake_fmaps, real_fmaps)
                ) / len(fake_fmaps)
                g_loss = g_loss + 2.5 * adv_l + 4.0 * fm_l
                adv_val, fm_val = float(adv_l.item()), float(fm_l.item())

        opt_g.zero_grad(set_to_none=True)
        scaler_g.scale(g_loss).backward()
        scaler_g.unscale_(opt_g)
        nn.utils.clip_grad_norm_(dec.parameters(), 5.0)
        scaler_g.step(opt_g)
        scaler_g.update()
        sched_g.step()
        if use_gan:
            sched_d.step()
        step += 1

        ema_decay = min(args.ema_decay, (1.0 + step) / (10.0 + step))
        S1F.update_ema(dec_ema, dec, ema_decay)

        if step % args.log_every == 0 or step == 1 or step == args.steps:
            elapsed_s = time.perf_counter() - t0
            sps = (step - start_step) / max(elapsed_s, 1e-6)
            eta_m = (args.steps - step) / max(sps, 1e-6) / 60.0
            row = {
                "step": step,
                "sdr": round(float(-l_sdr.item()), 2),
                "s12": round(float(-l_s12.item()), 2),
                "s24": round(float(-l_s24.item()), 2),
                "c4k": round(float(l_c4k.item()), 4),
                "himag": round(float(l_himag.item()), 4),
                "mel6": round(float(l_mel6.item()), 4),
                "adv": round(adv_val, 4),
                "fm": round(fm_val, 4),
                "d": round(d_loss_val, 4),
                "lr": round(float(opt_g.param_groups[0]["lr"]), 7),
                "sps": round(sps, 2),
                "elapsed_s": round(elapsed_s, 1),
            }
            with open(out_dir / "train_steps.jsonl", "a", encoding="utf-8") as tf:
                tf.write(json.dumps(row) + "\n")
            print(
                f"step {step:6d}/{args.steps} | sdr={row['sdr']:+5.2f} s12={row['s12']:+5.2f} s24={row['s24']:+5.2f} | "
                f"c4k={row['c4k']:.3f} himag={row['himag']:.3f} mel6={row['mel6']:.4f} | "
                f"adv={row['adv']:.3f} fm={row['fm']:.3f} d={row['d']:.3f} | {sps:.2f} step/s | eta={eta_m:.1f}m",
                flush=True,
            )

        if step % args.eval_every == 0 or step == args.steps:
            ev = evaluate_v5(dec_ema, val_items, loss_fn, device, out_dir / "samples", step)
            print(f"[EVAL-V5] {json.dumps(ev)}", flush=True)
            with open(out_dir / "metrics.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(ev) + "\n")
            tmp_ema = out_dir / ".decoder_ema.pt.tmp"
            torch.save(
                {"step": step, "mode": "voxcpm_v5_clarity_snake", "dec_ema": dec_ema.state_dict(), "eval": ev},
                tmp_ema,
            )
            os.replace(tmp_ema, out_dir / "decoder_ema.pt")
            tmp_last = out_dir / ".last.pt.tmp"
            torch.save(
                {
                    "step": step,
                    "dec": dec.state_dict(),
                    "dec_ema": dec_ema.state_dict(),
                    "disc": disc.state_dict(),
                    "opt_g": opt_g.state_dict(),
                    "opt_d": opt_d.state_dict(),
                    "sched_g": sched_g.state_dict(),
                    "sched_d": sched_d.state_dict(),
                    "eval": ev,
                },
                tmp_last,
            )
            os.replace(tmp_last, ckpt_last)


def selftest() -> None:
    torch.manual_seed(0)
    print("=== S1-v5 Split-Band Clarity Snake Self-Test ===")
    dec = V3.MiniVoxCPMDecoder()
    ck_p = Path("checkpoints/v25_s1_v4_phase_snake/decoder_ema_s10000.pt")
    if ck_p.exists():
        ck = torch.load(ck_p, map_location="cpu", weights_only=False)
        dec.load_state_dict(ck["dec_ema"])
        print(f"OK loaded hotstart {ck_p} (step={ck.get('step')})")
    dec.train()
    disc = V3.DACDiscriminator()
    loss_fn = SplitBandClarityLoss()
    z = torch.randn(2, 64, 10)
    w = torch.randn(2, 10 * LATENT_HOP_24K).clamp(-1.0, 1.0)
    pred = dec(z)
    l_sdr, l_s12, l_s24, l_c4k, l_himag, l_mel6 = loss_fn(pred, w)
    _, rf = disc(w)
    fo, ff = disc(pred)
    adv = sum(torch.mean(F.relu(1.0 - f)) for f in fo) / len(fo)
    fm = sum(sum(F.l1_loss(a, b.detach()) for a, b in zip(fa, fb)) for fa, fb in zip(ff, rf)) / len(ff)
    total = 0.25 * l_sdr + 0.40 * l_s12 + 0.60 * l_s24 + 4.0 * l_c4k + 4.0 * l_himag + 10.0 * l_mel6 + 2.5 * adv + 4.0 * fm
    assert torch.isfinite(total), f"Non-finite loss: {total}"
    total.backward()
    print(
        f"OK [S1-v5] params={sum(p.numel() for p in dec.parameters())/1e6:.3f}M | "
        f"sdr={-l_sdr.item():+.2f} s12={-l_s12.item():+.2f} s24={-l_s24.item():+.2f} "
        f"c4k={l_c4k.item():.3f} himag={l_himag.item():.3f} mel6={l_mel6.item():.3f}"
    )
    print("ALL S1-V5 SELFTESTS PASSED")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--train", action="store_true")
    ap.add_argument("--cache-dir", default="/content/cache_s1")
    ap.add_argument("--out", default="/content/s1_v5_out")
    ap.add_argument("--steps", type=int, default=15000)
    ap.add_argument("--total-steps", type=int, default=0)
    ap.add_argument("--gan-start", type=int, default=0)
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--chunk-frames", type=int, default=32)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--lr-d", type=float, default=4e-4)
    ap.add_argument("--ema-decay", type=float, default=0.999)
    ap.add_argument("--log-every", type=int, default=100)
    ap.add_argument("--eval-every", type=int, default=2500)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--amp", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--init-ema", default="")
    args = ap.parse_args()
    if args.selftest:
        selftest()
        return
    if args.train:
        train_v5(args)


if __name__ == "__main__":
    main()
