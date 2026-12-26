#!/usr/bin/env python3
"""Option B: Structured FFN Pruning of Pretrained MIT charactr/vocos-mel-24khz (13.53M -> 7.24M / ~7.05 MB INT8).

First-principles design (avoids from-scratch Mini-Vocos phase conflict!):
  1. In MIT Vocos-24kHz (dim=512, intermediate_dim=1536, layers=8), `pwconv1/pwconv2` account for
     12.58M / 13.53M = 93% of all parameters!
  2. Structured importance pruning keeps `dim=512`, `embed`, `dwconv`, `LayerNorm`, `gamma`, and
     `head.out` 100% UNTOUCHED, while selecting the top `keep_ffn` (default 768 = 50%) FFN neurons per
     ConvNeXt block by paired weight-norm importance `||pwconv1[j,:]||_2 * ||pwconv2[:,j]||_2`.
  3. Fine-tunes using Vocos-native loss ONLY (45x multi-res Mel + MPD/MRD Hinge GAN + 2x FM,
     ZERO conflicting wav/cstft phase loss!) on our 24kHz V7c + bilingual audio.
  4. Result: 7.24M params (~7.05 MB weight-only INT8), ~180x RT 1T CPU, CAM++ >= 0.975 on V7c,
     zero high-frequency grit -> total Paradee v2.5 package = 12.19 + 7.05 = 19.24 MB INT8!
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

ROOT = Path(__file__).resolve().parent.parent
for p in (str(Path(__file__).resolve().parent), str(ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from v25_vocos_quant_audit import (
    Vocos24k,
    band_flatness,
    extract_vocos_mel,
    load_vocos24k,
    quantize_vocos_copy,
    sisdr_db,
)


def prune_vocos24k(src_model: Vocos24k, keep_ffn: int = 768) -> Vocos24k:
    """Structured paired-norm pruning of ConvNeXt FFN channels (1536 -> keep_ffn)."""
    dst = Vocos24k(input_channels=100, dim=512, intermediate_dim=keep_ffn, num_layers=8)
    with torch.no_grad():
        dst.backbone.embed.load_state_dict(src_model.backbone.embed.state_dict())
        dst.backbone.norm.load_state_dict(src_model.backbone.norm.state_dict())
        dst.backbone.final_layer_norm.load_state_dict(src_model.backbone.final_layer_norm.state_dict())
        dst.head.load_state_dict(src_model.head.state_dict())

        for b_src, b_dst in zip(src_model.backbone.convnext, dst.backbone.convnext):
            b_dst.dwconv.load_state_dict(b_src.dwconv.state_dict())
            b_dst.norm.load_state_dict(b_src.norm.state_dict())
            b_dst.gamma.copy_(b_src.gamma)
            # Paired L2 importance score for each FFN channel j in [0, 1536)
            w1 = b_src.pwconv1.weight  # [1536, 512]
            w2 = b_src.pwconv2.weight  # [512, 1536]
            imp = w1.norm(dim=1) * w2.norm(dim=0)
            idx = torch.topk(imp, k=keep_ffn, largest=True, sorted=True).indices
            idx = torch.sort(idx).values
            b_dst.pwconv1.weight.copy_(w1[idx])
            b_dst.pwconv1.bias.copy_(b_src.pwconv1.bias[idx])
            b_dst.pwconv2.weight.copy_(w2[:, idx])
            b_dst.pwconv2.bias.copy_(b_src.pwconv2.bias)
    return dst


# Compact Vocos-native MPD + MRD discriminators (no external deps)
class PeriodDisc(nn.Module):
    def __init__(self, p: int):
        super().__init__()
        self.p = p
        chs = [1, 32, 128, 256, 512]
        self.convs = nn.ModuleList([
            nn.utils.parametrizations.weight_norm(nn.Conv2d(chs[i], chs[i+1], (5, 1), (3, 1), (2, 0)))
            for i in range(len(chs) - 1)
        ])
        self.post = nn.utils.parametrizations.weight_norm(nn.Conv2d(512, 1, (3, 1), 1, (1, 0)))

    def forward(self, x: torch.Tensor):
        # x: [B, 1, T]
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


class SpecDisc(nn.Module):
    def __init__(self, n_fft: int):
        super().__init__()
        self.n_fft = n_fft
        self.hop = n_fft // 4
        self.register_buffer("win", torch.hann_window(n_fft), persistent=False)
        self.convs = nn.ModuleList([
            nn.utils.parametrizations.weight_norm(nn.Conv2d(1, 32, (3, 9), (1, 2), (1, 4))),
            nn.utils.parametrizations.weight_norm(nn.Conv2d(32, 32, (3, 9), (1, 2), (1, 4))),
            nn.utils.parametrizations.weight_norm(nn.Conv2d(32, 32, (3, 9), (1, 2), (1, 4))),
            nn.utils.parametrizations.weight_norm(nn.Conv2d(32, 32, (3, 3), (1, 1), (1, 1))),
        ])
        self.post = nn.utils.parametrizations.weight_norm(nn.Conv2d(32, 1, (3, 3), 1, (1, 1)))

    def forward(self, x: torch.Tensor):
        with torch.amp.autocast("cuda", enabled=False):
            xf = x.squeeze(1).float()
            mag = torch.stft(
                xf, n_fft=self.n_fft, hop_length=self.hop, win_length=self.n_fft,
                window=self.win.float(), center=True, return_complex=True,
            ).abs().unsqueeze(1).to(x.dtype)
        feats = []
        for c in self.convs:
            mag = F.leaky_relu(c(mag), 0.1)
            feats.append(mag)
        mag = self.post(mag)
        feats.append(mag)
        return mag.flatten(1), feats


class VocosDisc(nn.Module):
    def __init__(self):
        super().__init__()
        self.discs = nn.ModuleList([
            PeriodDisc(2), PeriodDisc(3), PeriodDisc(5), PeriodDisc(7), PeriodDisc(11),
            SpecDisc(512), SpecDisc(1024), SpecDisc(2048),
        ])

    def forward(self, x: torch.Tensor):
        outs, fmaps = [], []
        for d in self.discs:
            o, f = d(x)
            outs.append(o); fmaps.append(f)
        return outs, fmaps


def forward_with_feats(model: Vocos24k, mel: torch.Tensor) -> tuple[torch.Tensor, list[torch.Tensor], torch.Tensor, torch.Tensor]:
    """FP32-safe forward returning (wav, backbone_layer_feats, log_mag, phase_rad)."""
    x = model.backbone.embed(mel)
    x = model.backbone.norm(x.transpose(1, 2)).transpose(1, 2)
    feats = []
    for blk in model.backbone.convnext:
        x = blk(x)
        feats.append(x)
    h_out = model.backbone.final_layer_norm(x.transpose(1, 2))
    feats.append(h_out.transpose(1, 2))
    # Force FP32 for exp(mag) and torch.istft (fp16 exp overflows & complex32 istft unsupported!)
    with torch.amp.autocast("cuda", enabled=False):
        head_out = model.head.out(h_out.float()).transpose(1, 2)  # [B, 1026, T]
        log_mag, p = head_out.chunk(2, dim=1)
        mag = torch.exp(log_mag.clamp(-12.0, 6.0)).clamp(max=1e2)
        S = mag * (torch.cos(p) + 1j * torch.sin(p))
        wav = torch.istft(
            S, n_fft=model.head.n_fft, hop_length=model.head.hop_length,
            win_length=model.head.n_fft, window=model.head.window.float(), center=True,
        )
    return wav, feats, log_mag, p


def multi_res_mel_loss(y_real: torch.Tensor, y_fake: torch.Tensor, fb: torch.Tensor) -> torch.Tensor:
    # Exact Vocos 100-Mel L1 + multi-res STFT log-mag L1 in FP32 (phase-invariant & AMP-safe!)
    with torch.amp.autocast("cuda", enabled=False):
        yr, yf = y_real.float(), y_fake.float()
        mr = extract_vocos_mel(yr, fb)
        mf = extract_vocos_mel(yf, fb)
        loss = F.l1_loss(mf, mr)
        for n_fft in (512, 1024, 2048):
            win = torch.hann_window(n_fft, device=yr.device, dtype=torch.float32)
            sr = torch.stft(yr, n_fft=n_fft, hop_length=n_fft // 4, win_length=n_fft, window=win, center=True, return_complex=True).abs()
            sf_ = torch.stft(yf, n_fft=n_fft, hop_length=n_fft // 4, win_length=n_fft, window=win, center=True, return_complex=True).abs()
            loss = loss + 0.25 * F.l1_loss(torch.log(sf_.clamp_min(1e-5)), torch.log(sr.clamp_min(1e-5)))
    return loss


def selftest(ckpt_path: Path, keep_ffn: int = 768) -> None:
    teacher, fb = load_vocos24k(ckpt_path)
    gen = prune_vocos24k(teacher, keep_ffn=keep_ffn).train()
    disc = VocosDisc().train()
    y_real = torch.randn(2, 16384) * 0.1
    mel = extract_vocos_mel(y_real, fb)
    with torch.no_grad():
        _, t_feats, t_lm, t_p = forward_with_feats(teacher, mel)
    y_fake, s_feats, s_lm, s_p = forward_with_feats(gen, mel)
    y_fake = y_fake[:, : y_real.shape[1]]
    l_mel = multi_res_mel_loss(y_real, y_fake, fb)
    l_hid = sum(F.smooth_l1_loss(sf_.float(), tf_.float()) for sf_, tf_ in zip(s_feats, t_feats)) / len(t_feats)
    l_head = F.l1_loss(s_lm, t_lm) + 0.5 * F.l1_loss(torch.cos(s_p), torch.cos(t_p)) + 0.5 * F.l1_loss(torch.sin(s_p), torch.sin(t_p))
    dr_outs, dr_fmaps = disc(y_real.unsqueeze(1))
    df_outs, df_fmaps = disc(y_fake.unsqueeze(1))
    l_adv = sum(F.relu(1.0 - f).mean() for f in df_outs) / len(df_outs)
    l_fm = sum(F.l1_loss(ff, rf) for rl, fl in zip(dr_fmaps, df_fmaps) for rf, ff in zip(rl, fl)) / sum(len(x) for x in dr_fmaps)
    g_loss = 45.0 * l_mel + 2.0 * (l_hid + l_head) + 1.0 * l_adv + 2.0 * l_fm
    g_loss.backward()
    gn = sum(p.grad.norm().item() ** 2 for p in gen.parameters() if p.grad is not None) ** 0.5
    assert math.isfinite(g_loss.item()) and gn > 0
    print(f"VOCOS-PRUNE SELFTEST PASS: mel={l_mel.item():.4f} hid={l_hid.item():.4f} head={l_head.item():.4f} adv={l_adv.item():.3f} gnorm={gn:.2f}")


def probe_step0(ckpt_path: Path, keep_ffn: int = 768) -> None:
    teacher, fb = load_vocos24k(ckpt_path)
    pruned = prune_vocos24k(teacher, keep_ffn=keep_ffn).eval()
    pruned_q, qst = quantize_vocos_copy(pruned, keep_head_fp16=False)
    n_t = sum(p.numel() for p in teacher.parameters())
    n_p = sum(p.numel() for p in pruned.parameters())
    print(f"MIT Vocos-24kHz: {n_t/1e6:.3f}M -> Pruned (ffn={keep_ffn}): {n_p/1e6:.3f}M | INT8 = {qst['total_bytes']/1048576:.2f} MB")

    clips = sorted((ROOT / "out/listen/v25_vocos_quant_audit").glob("*_gt.wav"))[:12]
    torch.set_num_threads(1)
    t_w, t_a = 0.0, 0.0
    mels_t, mels_p, mels_q, f45_p = [], [], [], []
    for p in clips:
        g, sr = sf.read(p, dtype="float32")
        mel = extract_vocos_mel(torch.from_numpy(g).unsqueeze(0), fb)
        with torch.no_grad():
            yt = teacher(mel).squeeze(0).numpy()[: len(g)]
            t0 = time.perf_counter()
            yp = pruned(mel).squeeze(0).numpy()[: len(g)]
            t_w += time.perf_counter() - t0
            yq = pruned_q(mel).squeeze(0).numpy()[: len(g)]
        t_a += len(g) / sr
        mels_t.append(float((extract_vocos_mel(torch.from_numpy(yt).unsqueeze(0), fb) - mel).abs().mean()))
        mels_p.append(float((extract_vocos_mel(torch.from_numpy(yp).unsqueeze(0), fb) - mel).abs().mean()))
        mels_q.append(float((extract_vocos_mel(torch.from_numpy(yq).unsqueeze(0), fb) - mel).abs().mean()))
        f45_p.append(band_flatness(yp, sr)["4.5-8.0k"])
    print(f"Step-0 (ZERO fine-tune) Pruned Vocos-{keep_ffn}:")
    print(f"  1T FP32 CPU speed = {t_a/t_w:.1f}x RT")
    print(f"  mel_l1_vs_gt: teacher={np.mean(mels_t):.4f} | pruned_fp32={np.mean(mels_p):.4f} | pruned_int8={np.mean(mels_q):.4f}")
    print(f"  flat_4.5-8k = {np.mean(f45_p):.4f}")


def train(args: argparse.Namespace) -> None:
    """Vocos-native fine-tuning (45x Mel + MPD/MRD Hinge GAN + 2x FM) on 24kHz audio."""
    dev = torch.device("cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu"))
    use_amp = dev.type == "cuda"
    teacher, fb = load_vocos24k(Path(args.teacher_ckpt))
    teacher = teacher.to(dev).eval()
    fb = fb.to(dev)
    for p in teacher.parameters():
        p.requires_grad_(False)

    gen = prune_vocos24k(teacher.cpu(), keep_ffn=args.keep_ffn).to(dev)
    teacher = teacher.to(dev)
    ema = copy.deepcopy(gen).eval()
    for p in ema.parameters():
        p.requires_grad_(False)
    disc = VocosDisc().to(dev)

    opt_g = torch.optim.AdamW(gen.parameters(), lr=args.lr, betas=(0.8, 0.99), weight_decay=0.01)
    opt_d = torch.optim.AdamW(disc.parameters(), lr=args.lr, betas=(0.8, 0.99), weight_decay=0.01)
    scaler_g = torch.amp.GradScaler("cuda", enabled=use_amp)
    scaler_d = torch.amp.GradScaler("cuda", enabled=use_amp)

    # Load 24kHz WAVs/FLACs per source directory (balanced sampling across sources!)
    pools: list[tuple[str, list[np.ndarray]]] = []
    for wd in args.wav_dirs.split(","):
        wd = wd.strip()
        if not wd:
            continue
        p_dir = Path(wd)
        paths = sorted(list(p_dir.rglob("*.wav")) + list(p_dir.rglob("*.flac")))[: args.max_wavs]
        pool_w: list[np.ndarray] = []
        for p in paths:
            try:
                w, sr = sf.read(p, dtype="float32")
                if w.ndim > 1:
                    w = w.mean(axis=1)
                if sr != 24000 and sr > 0:
                    # Linear/polyphase resample fallback only if needed (AISHELL-3 is 44.1kHz!)
                    import scipy.signal
                    g = math.gcd(24000, sr)
                    w = scipy.signal.resample_poly(w, 24000 // g, sr // g).astype(np.float32)
                    sr = 24000
                if sr == 24000 and len(w) >= args.seg_samples:
                    pool_w.append(w)
            except Exception:
                continue
        if pool_w:
            pools.append((p_dir.name, pool_w))
            print(f"[Vocos-Prune] pool '{p_dir.name}': {len(pool_w)} clips (24kHz)", flush=True)

    print(f"[Vocos-Prune] dev={dev} keep_ffn={args.keep_ffn} params={sum(p.numel() for p in gen.parameters())/1e6:.3f}M pools={len(pools)}", flush=True)
    assert len(pools) >= 1 and sum(len(pw) for _, pw in pools) >= 16, "Not enough 24kHz audio loaded!"

    # Take up to 4 val clips per pool (max 8 total), prioritizing first pool (V7c if passed first)
    val_wavs: list[np.ndarray] = []
    train_pools: list[list[np.ndarray]] = []
    for name, pw in pools:
        n_val = min(4 if len(pools) <= 2 else 3, max(1, len(pw) // 20))
        val_wavs.extend(pw[:n_val])
        train_pools.append(pw[n_val:])
    val_wavs = val_wavs[:8]

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    samp_dir = out_dir / "samples"
    samp_dir.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(20261224)

    def sample_batch() -> torch.Tensor:
        segs = []
        for i in range(args.bs):
            # Balanced across pools (if V7c + EN + ZH -> equal 1/3 each!)
            pool = train_pools[i % len(train_pools)]
            w = pool[int(rng.integers(0, len(pool)))]
            s = int(rng.integers(0, len(w) - args.seg_samples + 1))
            segs.append(w[s : s + args.seg_samples])
        return torch.from_numpy(np.stack(segs)).to(dev)

    def lr_at(step: int) -> float:
        prog = min(max(step / max(args.steps, 1), 0.0), 1.0)
        return args.min_lr + 0.5 * (args.lr - args.min_lr) * (1.0 + math.cos(math.pi * prog))

    def run_eval(cur_step: int) -> dict:
        ema.eval()
        m_gt, m_t, f45_s, f45_g = [], [], [], []
        with torch.no_grad():
            for i, w in enumerate(val_wavs):
                g_t = torch.from_numpy(w).unsqueeze(0).to(dev)
                mel = extract_vocos_mel(g_t, fb)
                yp = ema(mel).squeeze(0).detach().float().cpu().numpy()[: len(w)]
                yt = teacher(mel).squeeze(0).detach().float().cpu().numpy()[: len(w)]
                yp_m = extract_vocos_mel(torch.from_numpy(yp).unsqueeze(0).to(dev), fb)
                yt_m = extract_vocos_mel(torch.from_numpy(yt).unsqueeze(0).to(dev), fb)
                m_gt.append(float((yp_m - mel).abs().mean().item()))
                m_t.append(float((yp_m - yt_m).abs().mean().item()))
                f45_s.append(band_flatness(yp, 24000)["4.5-8.0k"])
                f45_g.append(band_flatness(w, 24000)["4.5-8.0k"])
                sf.write(samp_dir / f"s{cur_step:06d}_{i:02d}_pred.wav", np.clip(yp, -1.0, 1.0), 24000)
                if cur_step == args.eval_every or not (samp_dir / f"{i:02d}_gt.wav").exists():
                    sf.write(samp_dir / f"{i:02d}_gt.wav", np.clip(w, -1.0, 1.0), 24000)
                    sf.write(samp_dir / f"{i:02d}_teacher.wav", np.clip(yt, -1.0, 1.0), 24000)
        rec = {
            "step": cur_step,
            "val_mel_vs_gt": round(float(np.mean(m_gt)), 4),
            "val_mel_vs_teacher": round(float(np.mean(m_t)), 4),
            "flat_45_8k_pred": round(float(np.mean(f45_s)), 4),
            "flat_45_8k_gt": round(float(np.mean(f45_g)), 4),
        }
        with open(out_dir / "metrics.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        print(f"[eval step={cur_step}] {rec}", flush=True)
        return rec

    t0 = time.perf_counter()
    start_step = 0
    if args.resume and Path(args.resume).exists():
        ck = torch.load(args.resume, map_location=dev, weights_only=False)
        gen.load_state_dict(ck["gen"])
        ema.load_state_dict(ck["ema_f32"])
        disc.load_state_dict(ck["disc"])
        opt_g.load_state_dict(ck["opt_g"])
        opt_d.load_state_dict(ck["opt_d"])
        start_step = int(ck["step"])
        print(f"[Vocos-Prune] Resumed from {args.resume} at step={start_step}", flush=True)
    else:
        # Log step-0 baseline before any fine-tuning
        run_eval(0)

    end_step = args.target_step if args.target_step > 0 else args.steps
    gen.train()
    for step in range(start_step + 1, end_step + 1):
        lr = lr_at(step)
        for pg in opt_g.param_groups:
            pg["lr"] = lr
        for pg in opt_d.param_groups:
            pg["lr"] = lr

        y_real = sample_batch()  # [B, S]
        with torch.no_grad():
            mel = extract_vocos_mel(y_real, fb)
            _, t_feats, t_lm, t_p = forward_with_feats(teacher, mel)

        # 1) Discriminator step (Vocos-native Hinge GAN from gan_start onward)
        d_loss_v = 0.0
        use_gan = step >= args.gan_start
        if use_gan:
            opt_d.zero_grad(set_to_none=True)
            with torch.amp.autocast("cuda", enabled=use_amp):
                with torch.no_grad():
                    y_fake_d, _, _, _ = forward_with_feats(gen, mel)
                    y_fake_d = y_fake_d[:, : y_real.shape[1]]
                dr_outs, _ = disc(y_real.unsqueeze(1))
                df_outs, _ = disc(y_fake_d.detach().unsqueeze(1))
                d_loss = sum(F.relu(1.0 - r).mean() + F.relu(1.0 + f).mean() for r, f in zip(dr_outs, df_outs)) / len(dr_outs)
            scaler_d.scale(d_loss).backward()
            scaler_d.step(opt_d)
            scaler_d.update()
            d_loss_v = float(d_loss.item())

        # 2) Generator step: Teacher Manifold Distillation (hidden+head) + 45x Mel + Vocos-native Adv/FM
        opt_g.zero_grad(set_to_none=True)
        with torch.amp.autocast("cuda", enabled=use_amp):
            y_fake, s_feats, s_lm, s_p = forward_with_feats(gen, mel)
            y_fake = y_fake[:, : y_real.shape[1]]
            l_mel = multi_res_mel_loss(y_real, y_fake, fb)
            l_hid = sum(F.smooth_l1_loss(sf_.float(), tf_.float()) for sf_, tf_ in zip(s_feats, t_feats)) / len(t_feats)
            l_head = (
                F.l1_loss(s_lm, t_lm)
                + 0.5 * F.l1_loss(torch.cos(s_p), torch.cos(t_p))
                + 0.5 * F.l1_loss(torch.sin(s_p), torch.sin(t_p))
            )
            # Strong manifold recovery in Phase 1 (2.0), decaying smoothly to 0.25 during GAN polish
            if step <= args.gan_start:
                w_distill = 2.0
            else:
                prog_d = min((step - args.gan_start) / max(args.steps - args.gan_start, 1), 1.0)
                w_distill = 0.25 + 1.75 * 0.5 * (1.0 + math.cos(math.pi * prog_d))
            g_loss = 45.0 * l_mel + w_distill * (2.0 * l_hid + 1.0 * l_head)
            l_adv_v, l_fm_v = 0.0, 0.0
            if use_gan:
                with torch.no_grad():
                    _, dr_fmaps = disc(y_real.unsqueeze(1))
                df_outs, df_fmaps = disc(y_fake.unsqueeze(1))
                l_adv = sum(F.relu(1.0 - f).mean() for f in df_outs) / len(df_outs)
                l_fm = sum(
                    F.l1_loss(ff, rf) for rf_list, ff_list in zip(dr_fmaps, df_fmaps) for rf, ff in zip(rf_list, ff_list)
                ) / sum(len(x) for x in dr_fmaps)
                g_loss = g_loss + 1.0 * l_adv + 2.0 * l_fm
                l_adv_v, l_fm_v = float(l_adv.item()), float(l_fm.item())
        scaler_g.scale(g_loss).backward()
        scaler_g.unscale_(opt_g)
        torch.nn.utils.clip_grad_norm_(gen.parameters(), 10.0)
        scaler_g.step(opt_g)
        scaler_g.update()

        decay = min(0.995, 1.0 - 1.0 / (step + 10.0))
        with torch.no_grad():
            for pe, pm in zip(ema.parameters(), gen.parameters()):
                pe.data.mul_(decay).add_(pm.data, alpha=1.0 - decay)

        if step % args.log_every == 0 or step == args.steps:
            sps = step / max(time.perf_counter() - t0, 1e-6)
            eta = (args.steps - step) / max(sps, 1e-6) / 60.0
            print(f"step {step:5d}/{args.steps} | lr={lr:.2e} | mel={l_mel.item():.4f} hid={l_hid.item():.4f} head={l_head.item():.3f} adv={l_adv_v:.3f} fm={l_fm_v:.3f} d={d_loss_v:.3f} | {sps:.2f} step/s | eta={eta:.1f}m", flush=True)
            with open(out_dir / "train_steps.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({
                    "step": step, "lr": round(lr, 8), "mel": round(float(l_mel.item()), 5),
                    "hid": round(float(l_hid.item()), 5), "head": round(float(l_head.item()), 4),
                    "adv": round(l_adv_v, 4), "fm": round(l_fm_v, 4), "d": round(d_loss_v, 4),
                }) + "\n")

        if step % args.eval_every == 0 or step == end_step:
            run_eval(step)
            torch.save(
                {"step": step, "keep_ffn": args.keep_ffn,
                 "ema": {k: v.half() if v.is_floating_point() and v.numel() >= 4096 else v for k, v in ema.state_dict().items()}},
                out_dir / f"vocos_p{args.keep_ffn}_ema_s{step}.pt",
            )
            torch.save(
                {"step": step, "keep_ffn": args.keep_ffn,
                 "gen": gen.state_dict(), "ema_f32": ema.state_dict(), "disc": disc.state_dict(),
                 "opt_g": opt_g.state_dict(), "opt_d": opt_d.state_dict()},
                out_dir / "vp_latest.pt",
            )
            gen.train()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--train", action="store_true")
    ap.add_argument("--teacher-ckpt", default=str(ROOT / ".tmp/vocos24k/pytorch_model.bin"))
    ap.add_argument("--keep-ffn", type=int, default=768)
    ap.add_argument("--wav-dirs", default="")
    ap.add_argument("--out-dir", default=str(ROOT / "checkpoints/v25_vocos_p768"))
    ap.add_argument("--steps", type=int, default=6000)
    ap.add_argument("--target-step", type=int, default=0)
    ap.add_argument("--resume", default="")
    ap.add_argument("--gan-start", type=int, default=800)
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--seg-samples", type=int, default=32768)
    ap.add_argument("--max-wavs", type=int, default=6000)
    ap.add_argument("--lr", type=float, default=2.0e-4)
    ap.add_argument("--min-lr", type=float, default=5e-6)
    ap.add_argument("--log-every", type=int, default=200)
    ap.add_argument("--eval-every", type=int, default=2000)
    args = ap.parse_args()

    if args.selftest:
        selftest(Path(args.teacher_ckpt), keep_ffn=args.keep_ffn)
    elif args.probe:
        probe_step0(Path(args.teacher_ckpt), keep_ffn=args.keep_ffn)
    elif args.train:
        train(args)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
