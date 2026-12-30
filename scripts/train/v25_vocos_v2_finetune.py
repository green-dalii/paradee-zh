#!/usr/bin/env python3
"""Paradee v2.5 Vocos-v2 Fine-Tuner: Zero Phase-L1 Conflict + Full MPD/Log-MRD + S3-Mel Co-Adaptation.

Root-cause fixes over v1 (`v25_vocos_prune.py`):
  1. REMOVES ALL `cos(p)/sin(p)` phase-L1 conflict (which fought MPD/MRD GAN and caused
     split pitch pulses / comb-filter metallic ringing "金属电音叠声泛音").
  2. Upgrades MPD to FULL official Vocos 5-layer `[32, 128, 512, 1024, 1024]` (`periods=[2,3,5,7,11]`)
     and MRD to 2-channel `[mag, log1p(10*mag)]` so faint -45 dB inter-harmonic metallic buzz is
     10x more visible to the discriminator.
  3. Adds `disc_warmup` (train disc with gen frozen first when unpruned; or magnitude-only warmup
     when pruned) so random discriminator weights NEVER shock pretrained MIT Vocos!
  4. Adds S3-v2 Predicted-Mel Co-Adaptation (`40%` exact MAS-aligned `S3-v2 CFG-4` predicted Mel ->
     studio V7c WAV, `30%` V7c GT Mel -> V7c WAV, `30%` LibriTTS-R GT Mel -> EN WAV) so Vocos
     explicitly de-blurs Flow-Matching Mel valleys back to crisp studio harmonics!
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
import soundfile as sf
import torch
import torch.nn as nn
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parent.parent.parent
for p in (str(Path(__file__).resolve().parent), str(ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from v25_vocos_quant_audit import (
    Vocos24k,
    band_flatness,
    extract_vocos_mel,
    load_vocos24k,
    quantize_vocos_copy,
)
from v25_vocos_prune import prune_vocos24k


# --- Full-Strength Official Vocos MPD (5 convs up to 1024ch) + Log-Sensitive MRD ---
class FullPeriodDisc(nn.Module):
    def __init__(self, p: int):
        super().__init__()
        self.p = p
        wn = nn.utils.parametrizations.weight_norm
        self.convs = nn.ModuleList([
            wn(nn.Conv2d(1, 32, (5, 1), (3, 1), (2, 0))),
            wn(nn.Conv2d(32, 128, (5, 1), (3, 1), (2, 0))),
            wn(nn.Conv2d(128, 512, (5, 1), (3, 1), (2, 0))),
            wn(nn.Conv2d(512, 1024, (5, 1), (3, 1), (2, 0))),
            wn(nn.Conv2d(1024, 1024, (5, 1), (1, 1), (2, 0))),
        ])
        self.post = wn(nn.Conv2d(1024, 1, (3, 1), 1, (1, 0)))

    def forward(self, x: torch.Tensor):
        B, C, T = x.shape
        pad = (self.p - (T % self.p)) % self.p
        if pad:
            x = F.pad(x, (0, pad), mode="reflect")
        x = x.view(B, C, -1, self.p)
        feats = []
        for conv in self.convs:
            x = F.leaky_relu(conv(x), 0.1)
            feats.append(x)
        x = self.post(x)
        feats.append(x)
        return x.flatten(1), feats


class LogSensitiveSpecDisc(nn.Module):
    """2-channel [linear_mag, log1p(10*mag)] MRD: exposes faint -45dB inter-harmonic metallic buzz!"""
    def __init__(self, n_fft: int):
        super().__init__()
        self.n_fft = n_fft
        self.hop = n_fft // 4
        self.register_buffer("win", torch.hann_window(n_fft), persistent=False)
        wn = nn.utils.parametrizations.weight_norm
        self.convs = nn.ModuleList([
            wn(nn.Conv2d(2, 32, (3, 9), (1, 1), (1, 4))),
            wn(nn.Conv2d(32, 32, (3, 9), (1, 2), (1, 4))),
            wn(nn.Conv2d(32, 32, (3, 9), (1, 2), (1, 4))),
            wn(nn.Conv2d(32, 32, (3, 9), (1, 2), (1, 4))),
            wn(nn.Conv2d(32, 32, (3, 3), (1, 1), (1, 1))),
        ])
        self.post = wn(nn.Conv2d(32, 1, (3, 3), 1, (1, 1)))

    def forward(self, x: torch.Tensor):
        with torch.amp.autocast("cuda", enabled=False):
            xf = x.squeeze(1).float()
            mag = torch.stft(
                xf, n_fft=self.n_fft, hop_length=self.hop, win_length=self.n_fft,
                window=self.win.float(), center=True, return_complex=True,
            ).abs()
            feat2 = torch.stack([mag, torch.log1p(mag * 10.0)], dim=1).to(x.dtype)
        feats = []
        h = feat2
        for c in self.convs:
            h = F.leaky_relu(c(h), 0.1)
            feats.append(h)
        h = self.post(h)
        feats.append(h)
        return h.flatten(1), feats


class FullVocosDisc(nn.Module):
    def __init__(self):
        super().__init__()
        self.discs = nn.ModuleList([
            FullPeriodDisc(2), FullPeriodDisc(3), FullPeriodDisc(5), FullPeriodDisc(7), FullPeriodDisc(11),
            LogSensitiveSpecDisc(512), LogSensitiveSpecDisc(1024), LogSensitiveSpecDisc(2048),
        ])

    def forward(self, x: torch.Tensor):
        outs, fmaps = [], []
        for d in self.discs:
            o, f = d(x)
            outs.append(o)
            fmaps.append(f)
        return outs, fmaps


def forward_fp32_istft(model: Vocos24k, mel: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    """AMP-safe Vocos forward returning (wav, log_mag). ZERO phase target returned!"""
    h = model.backbone(mel)
    with torch.amp.autocast("cuda", enabled=False):
        head_out = model.head.out(h.float()).transpose(1, 2)  # [B, 1026, T]
        log_mag, p = head_out.chunk(2, dim=1)
        mag = torch.exp(log_mag.clamp(-12.0, 6.0)).clamp(max=1e2)
        S = mag * (torch.cos(p) + 1j * torch.sin(p))
        wav = torch.istft(
            S, n_fft=model.head.n_fft, hop_length=model.head.hop_length,
            win_length=model.head.n_fft, window=model.head.window.float(), center=True,
        )
    return wav, log_mag


def vocos_mel_loss(y_real: torch.Tensor, y_fake: torch.Tensor, fb: torch.Tensor) -> torch.Tensor:
    """Pure phase-invariant 100-Mel L1 + multi-res log-mag L1 in FP32."""
    with torch.amp.autocast("cuda", enabled=False):
        yr, yf = y_real.float(), y_fake.float()
        mr = extract_vocos_mel(yr, fb)
        mf = extract_vocos_mel(yf, fb)
        loss = F.l1_loss(mf, mr)
        for n_fft in (512, 1024, 2048):
            win = torch.hann_window(n_fft, device=yr.device, dtype=torch.float32)
            sr = torch.stft(yr, n_fft=n_fft, hop_length=n_fft // 4, win_length=n_fft, window=win, center=True, return_complex=True).abs()
            sf_ = torch.stft(yf, n_fft=n_fft, hop_length=n_fft // 4, win_length=n_fft, window=win, center=True, return_complex=True).abs()
            loss = loss + 0.2 * F.l1_loss(torch.log(sf_.clamp_min(1e-5)), torch.log(sr.clamp_min(1e-5)))
    return loss


def compute_cpp(w: np.ndarray, sr: int = 24000) -> float:
    win = np.hanning(2048).astype(np.float32)
    hop = 256
    n_f = max(1, (len(w) - 2048) // hop)
    frames = np.stack([w[i * hop : i * hop + 2048] * win for i in range(n_f)])
    mag = np.abs(np.fft.rfft(frames, axis=1)) + 1e-8
    en = (frames ** 2).mean(axis=1)
    vm = en > np.percentile(en, 50)
    cep = np.fft.irfft(np.log(mag[vm]), axis=1)
    q_lo, q_hi = int(sr / 400), int(sr / 60)
    vals = []
    for c in cep:
        seg = c[q_lo:q_hi]
        pk = int(np.argmax(seg))
        sl, ic = np.polyfit(np.arange(len(seg)), seg, 1)
        vals.append(float(seg[pk] - (sl * pk + ic)))
    return float(np.mean(vals)) if vals else 0.0


def selftest(ckpt_path: Path, keep_ffn: int = 1024) -> None:
    teacher, fb = load_vocos24k(ckpt_path)
    gen = (copy.deepcopy(teacher) if keep_ffn >= 1536 else prune_vocos24k(teacher, keep_ffn=keep_ffn)).train()
    disc = FullVocosDisc().train()
    y_real = torch.randn(2, 16384) * 0.1
    mel = extract_vocos_mel(y_real, fb)
    y_fake, _ = forward_fp32_istft(gen, mel)
    y_fake = y_fake[:, : y_real.shape[1]]
    l_mel = vocos_mel_loss(y_real, y_fake, fb)
    dr_outs, dr_fmaps = disc(y_real.unsqueeze(1))
    df_outs, df_fmaps = disc(y_fake.unsqueeze(1))
    l_adv = sum(F.relu(1.0 - f).mean() for f in df_outs) / len(df_outs)
    l_fm = sum(F.l1_loss(ff, rf) for rl, fl in zip(dr_fmaps, df_fmaps) for rf, ff in zip(rl, fl)) / sum(len(x) for x in dr_fmaps)
    g_loss = 45.0 * l_mel + 1.0 * l_adv + 2.0 * l_fm
    g_loss.backward()
    gn = sum(p.grad.norm().item() ** 2 for p in gen.parameters() if p.grad is not None) ** 0.5
    assert math.isfinite(g_loss.item()) and gn > 0
    n_p = sum(p.numel() for p in gen.parameters())
    n_d = sum(p.numel() for p in disc.parameters())
    print(f"VOCOS-V2 SELFTEST PASS: ffn={keep_ffn} gen={n_p/1e6:.2f}M disc={n_d/1e6:.2f}M mel={l_mel.item():.4f} adv={l_adv.item():.3f} gnorm={gn:.2f} (ZERO phase-L1!)")


def train(args: argparse.Namespace) -> None:
    dev = torch.device("cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu"))
    use_amp = dev.type == "cuda"
    teacher, fb = load_vocos24k(Path(args.teacher_ckpt))
    teacher = teacher.to(dev).eval()
    fb = fb.to(dev)
    for p in teacher.parameters():
        p.requires_grad_(False)

    if args.keep_ffn >= 1536:
        gen = copy.deepcopy(teacher).train()
        for p in gen.parameters():
            p.requires_grad_(True)
    else:
        gen = prune_vocos24k(teacher.cpu(), keep_ffn=args.keep_ffn).to(dev).train()
        teacher = teacher.to(dev)

    ema = copy.deepcopy(gen).eval()
    for p in ema.parameters():
        p.requires_grad_(False)
    disc = FullVocosDisc().to(dev)

    opt_g = torch.optim.AdamW(gen.parameters(), lr=args.lr, betas=(0.8, 0.99), weight_decay=0.01)
    opt_d = torch.optim.AdamW(disc.parameters(), lr=args.lr_d, betas=(0.8, 0.99), weight_decay=0.01)
    scaler_g = torch.amp.GradScaler("cuda", enabled=use_amp)
    scaler_d = torch.amp.GradScaler("cuda", enabled=use_amp)

    # Load V7c (wav, optional s3_mel) pairs!
    v7c_pairs: list[tuple[np.ndarray, np.ndarray | None]] = []
    if args.v7c_dir:
        vdir = Path(args.v7c_dir)
        for fp in sorted(list(vdir.glob("*.flac")) + list(vdir.glob("*.wav"))):
            w, sr = sf.read(fp, dtype="float32")
            if w.ndim > 1:
                w = w.mean(axis=1)
            if sr != 24000 or len(w) < args.seg_samples:
                continue
            mp = fp.with_suffix(".npy")
            s3m = np.load(mp).astype(np.float32) if mp.exists() else None
            v7c_pairs.append((w, s3m))
    # Load multi-speaker LibriTTS-R 24kHz wavs
    en_wavs: list[np.ndarray] = []
    if args.en_dir:
        for wp in sorted(Path(args.en_dir).glob("*.wav"))[: args.max_en]:
            try:
                w, sr = sf.read(wp, dtype="float32")
                if w.ndim > 1:
                    w = w.mean(axis=1)
                if sr == 24000 and len(w) >= args.seg_samples:
                    en_wavs.append(w)
            except Exception:
                continue

    n_with_s3 = sum(1 for _, m in v7c_pairs if m is not None)
    print(f"[Vocos-v2] dev={dev} ffn={args.keep_ffn} params={sum(p.numel() for p in gen.parameters())/1e6:.2f}M v7c={len(v7c_pairs)} (s3_mel={n_with_s3}) en={len(en_wavs)}", flush=True)
    assert len(v7c_pairs) >= 16, "Need >=16 V7c clips!"

    val_v7c = v7c_pairs[:8]
    train_v7c = v7c_pairs[8:]
    train_s3 = [(w, m) for w, m in train_v7c if m is not None]
    seg_frames = args.seg_samples // 256  # exact hop=256 alignment (128 frames for 32768 samples)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(20261226)

    def sample_batch() -> tuple[torch.Tensor, torch.Tensor]:
        """Returns (y_real [B, S], mel_in [B, 100, T_mel]):
           40% V7c S3-predicted Mel -> V7c WAV (co-adaptation!)
           30% V7c GT Mel -> V7c WAV
           30% LibriTTS-R GT Mel -> EN WAV (generalization!)
        """
        wavs_b = []
        mels_b = []
        for i in range(args.bs):
            r = i / float(args.bs)
            if train_s3 and r < args.s3_ratio:
                w, m_s3 = train_s3[int(rng.integers(0, len(train_s3)))]
                # Align random frame offset f0 -> sample offset f0 * 256!
                max_f = min(m_s3.shape[1] - (seg_frames + 1), (len(w) - args.seg_samples) // 256)
                if max_f > 0:
                    f0 = int(rng.integers(0, max_f + 1))
                    s0 = f0 * 256
                    wavs_b.append(w[s0 : s0 + args.seg_samples])
                    mels_b.append(m_s3[:, f0 : f0 + seg_frames + 1])
                    continue
            if en_wavs and r >= (1.0 - args.en_ratio):
                w = en_wavs[int(rng.integers(0, len(en_wavs)))]
            else:
                w, _ = train_v7c[int(rng.integers(0, len(train_v7c)))]
            s0 = int(rng.integers(0, len(w) - args.seg_samples + 1))
            seg = w[s0 : s0 + args.seg_samples]
            wavs_b.append(seg)
            mels_b.append(None)

        y_real = torch.from_numpy(np.stack(wavs_b)).to(dev)
        with torch.no_grad():
            gt_mels = extract_vocos_mel(y_real, fb)  # [B, 100, seg_frames + 1]
            mel_in = gt_mels.clone()
            for idx_b, ms3 in enumerate(mels_b):
                if ms3 is not None and ms3.shape[1] == gt_mels.shape[2]:
                    mel_in[idx_b] = torch.from_numpy(ms3).to(dev)
        return y_real, mel_in

    def lr_at(step: int) -> float:
        prog = min(max(step / max(args.steps, 1), 0.0), 1.0)
        return args.min_lr + 0.5 * (args.lr - args.min_lr) * (1.0 + math.cos(math.pi * prog))

    def run_eval(cur_step: int) -> dict:
        ema.eval()
        m_gt, m_s3, cpp_gt_m, cpp_s3_m, cpp_real, f45_s3 = [], [], [], [], [], []
        with torch.no_grad():
            for w, s3m in val_v7c:
                gt_t = torch.from_numpy(w).unsqueeze(0).to(dev)
                mel_gt = extract_vocos_mel(gt_t, fb)
                y_gt_m, _ = forward_fp32_istft(ema, mel_gt)
                y_gt_np = y_gt_m.squeeze(0).cpu().numpy()[: len(w)]
                m_gt.append(float((extract_vocos_mel(torch.from_numpy(y_gt_np).unsqueeze(0).to(dev), fb) - mel_gt).abs().mean()))
                cpp_gt_m.append(compute_cpp(y_gt_np, 24000))
                cpp_real.append(compute_cpp(w, 24000))
                if s3m is not None:
                    mel_s3 = torch.from_numpy(s3m).unsqueeze(0).to(dev)
                    y_s3_m, _ = forward_fp32_istft(ema, mel_s3)
                    y_s3_np = y_s3_m.squeeze(0).cpu().numpy()[: len(w)]
                    L_m = min(mel_gt.shape[2], extract_vocos_mel(torch.from_numpy(y_s3_np).unsqueeze(0).to(dev), fb).shape[2])
                    m_s3.append(float((extract_vocos_mel(torch.from_numpy(y_s3_np).unsqueeze(0).to(dev), fb)[:, :, :L_m] - mel_gt[:, :, :L_m]).abs().mean()))
                    cpp_s3_m.append(compute_cpp(y_s3_np, 24000))
                    f45_s3.append(band_flatness(y_s3_np, 24000)["4.5-8.0k"])
        rec = {
            "step": cur_step,
            "val_mel_gt": round(float(np.mean(m_gt)), 4),
            "val_mel_s3": round(float(np.mean(m_s3)), 4) if m_s3 else 0.0,
            "cpp_real": round(float(np.mean(cpp_real)), 4),
            "cpp_on_gt_mel": round(float(np.mean(cpp_gt_m)), 4),
            "cpp_on_s3_mel": round(float(np.mean(cpp_s3_m)), 4) if cpp_s3_m else 0.0,
            "flat_45_8k_s3": round(float(np.mean(f45_s3)), 4) if f45_s3 else 0.0,
        }
        with open(out_dir / "metrics.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        print(f"[eval step={cur_step}] {rec}", flush=True)
        return rec

    start_step = 0
    if args.resume and Path(args.resume).exists():
        ck = torch.load(args.resume, map_location=dev, weights_only=False)
        gen.load_state_dict(ck["gen"])
        ema.load_state_dict(ck["ema_f32"])
        disc.load_state_dict(ck["disc"])
        opt_g.load_state_dict(ck["opt_g"])
        opt_d.load_state_dict(ck["opt_d"])
        start_step = int(ck["step"])
        print(f"[Vocos-v2] Resumed from {args.resume} at step={start_step}", flush=True)
    else:
        run_eval(0)

    end_step = args.target_step if args.target_step > 0 else args.steps
    t0 = time.perf_counter()
    gen.train()
    disc.train()

    for step in range(start_step + 1, end_step + 1):
        lr = lr_at(step)
        for pg in opt_g.param_groups:
            pg["lr"] = lr
        for pg in opt_d.param_groups:
            pg["lr"] = lr * (args.lr_d / max(args.lr, 1e-8))

        y_real, mel_in = sample_batch()

        # 1) Discriminator step (ALWAYS active so disc is warm before gen gets GAN grads!)
        opt_d.zero_grad(set_to_none=True)
        with torch.amp.autocast("cuda", enabled=use_amp):
            with torch.no_grad():
                y_fake_d, _ = forward_fp32_istft(gen, mel_in)
                y_fake_d = y_fake_d[:, : y_real.shape[1]]
            dr_outs, _ = disc(y_real.unsqueeze(1))
            df_outs, _ = disc(y_fake_d.detach().unsqueeze(1))
            d_loss = sum(F.relu(1.0 - r).mean() + F.relu(1.0 + f).mean() for r, f in zip(dr_outs, df_outs)) / len(dr_outs)
        scaler_d.scale(d_loss).backward()
        scaler_d.unscale_(opt_d)
        torch.nn.utils.clip_grad_norm_(disc.parameters(), 10.0)
        scaler_d.step(opt_d)
        scaler_d.update()
        d_loss_v = float(d_loss.item())

        # 2) Generator step
        # - For unpruned Option A+ (keep_ffn=1536): freeze gen during disc_warmup so fresh disc doesn't shock it!
        # - For pruned Option B-v2 (keep_ffn<1536): magnitude-only warmup (ZERO phase-L1!) during gan_start, then PURE GAN!
        l_mel_v, l_adv_v, l_fm_v = 0.0, 0.0, 0.0
        train_gen = (args.keep_ffn < 1536) or (step > args.disc_warmup)
        if train_gen:
            opt_g.zero_grad(set_to_none=True)
            with torch.amp.autocast("cuda", enabled=use_amp):
                y_fake, s_lm = forward_fp32_istft(gen, mel_in)
                y_fake = y_fake[:, : y_real.shape[1]]
                l_mel = vocos_mel_loss(y_real, y_fake, fb)
                g_loss = 45.0 * l_mel
                l_mel_v = float(l_mel.item())

                if step <= args.gan_start:
                    # Pruned magnitude-only warm-up: NO cos/sin phase loss EVER!
                    with torch.no_grad():
                        _, t_lm = forward_fp32_istft(teacher, mel_in)
                    g_loss = g_loss + 2.0 * F.l1_loss(s_lm, t_lm)
                else:
                    # 100% PURE Vocos-native Full MPD + Log-MRD Hinge GAN + 2x FM (ZERO phase-L1 conflict!)
                    with torch.no_grad():
                        _, dr_fmaps = disc(y_real.unsqueeze(1))
                    df_outs, df_fmaps = disc(y_fake.unsqueeze(1))
                    l_adv = sum(F.relu(1.0 - f).mean() for f in df_outs) / len(df_outs)
                    l_fm = sum(
                        F.l1_loss(ff, rf) for rl, fl in zip(dr_fmaps, df_fmaps) for rf, ff in zip(rl, fl)
                    ) / sum(len(x) for x in dr_fmaps)
                    g_loss = g_loss + 1.0 * l_adv + 2.0 * l_fm
                    l_adv_v, l_fm_v = float(l_adv.item()), float(l_fm.item())

            scaler_g.scale(g_loss).backward()
            scaler_g.unscale_(opt_g)
            torch.nn.utils.clip_grad_norm_(gen.parameters(), 10.0)
            scaler_g.step(opt_g)
            scaler_g.update()

            decay = min(0.995, 1.0 - 1.0 / (max(step - args.disc_warmup, 1) + 10.0))
            with torch.no_grad():
                for pe, pm in zip(ema.parameters(), gen.parameters()):
                    pe.data.mul_(decay).add_(pm.data, alpha=1.0 - decay)

        if step % args.log_every == 0 or step == end_step:
            sps = (step - start_step) / max(time.perf_counter() - t0, 1e-6)
            eta = (end_step - step) / max(sps, 1e-6) / 60.0
            print(f"step {step:5d}/{args.steps} | lr={lr:.2e} | mel={l_mel_v:.4f} adv={l_adv_v:.3f} fm={l_fm_v:.3f} d={d_loss_v:.3f} | {sps:.2f} step/s | eta={eta:.1f}m", flush=True)
            with open(out_dir / "train_steps.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"step": step, "lr": round(lr, 8), "mel": round(l_mel_v, 5), "adv": round(l_adv_v, 4), "fm": round(l_fm_v, 4), "d": round(d_loss_v, 4)}) + "\n")

        if step % args.eval_every == 0 or step == end_step:
            run_eval(step)
            torch.save(
                {"step": step, "keep_ffn": args.keep_ffn,
                 "ema": {k: v.half() if v.is_floating_point() and v.numel() >= 4096 else v for k, v in ema.state_dict().items()}},
                out_dir / f"vocos_v2_f{args.keep_ffn}_ema_s{step}.pt",
            )
            torch.save(
                {"step": step, "keep_ffn": args.keep_ffn,
                 "gen": gen.state_dict(), "ema_f32": ema.state_dict(), "disc": disc.state_dict(),
                 "opt_g": opt_g.state_dict(), "opt_d": opt_d.state_dict()},
                out_dir / "vp_latest.pt",
            )
            gen.train()
            disc.train()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--train", action="store_true")
    ap.add_argument("--teacher-ckpt", default=str(ROOT / ".tmp/vocos24k/pytorch_model.bin"))
    ap.add_argument("--keep-ffn", type=int, default=1536)
    ap.add_argument("--v7c-dir", default="")
    ap.add_argument("--en-dir", default="")
    ap.add_argument("--out-dir", default=str(ROOT / "checkpoints/v25_vocos_v2"))
    ap.add_argument("--steps", type=int, default=6000)
    ap.add_argument("--target-step", type=int, default=0)
    ap.add_argument("--resume", default="")
    ap.add_argument("--disc-warmup", type=int, default=400)
    ap.add_argument("--gan-start", type=int, default=400)
    ap.add_argument("--s3-ratio", type=float, default=0.40)
    ap.add_argument("--en-ratio", type=float, default=0.30)
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--seg-samples", type=int, default=32768)
    ap.add_argument("--max-en", type=int, default=2000)
    ap.add_argument("--lr", type=float, default=1.0e-4)
    ap.add_argument("--lr-d", type=float, default=2.0e-4)
    ap.add_argument("--min-lr", type=float, default=5e-6)
    ap.add_argument("--log-every", type=int, default=200)
    ap.add_argument("--eval-every", type=int, default=2000)
    args = ap.parse_args()

    if args.selftest:
        selftest(Path(args.teacher_ckpt), keep_ffn=args.keep_ffn)
    elif args.train:
        train(args)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
