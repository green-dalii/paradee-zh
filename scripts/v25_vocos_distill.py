#!/usr/bin/env python3
"""v2.5 S1-Vocos: Deterministic Distillation of MIT charactr/vocos-mel-24khz (13.53M) -> Mini-Vocos (5.51M).

First-principles paradigm shift after S1-v5 audit + 5-second MIT Vocos-24kHz proof (2026-12-21):
  - S1-v5 (3.016M, 25Hz 960x Snake) capped at CAM++=0.777 with stubborn 4.5-12 kHz grit
    (flat=0.270/0.392 vs GT 0.168/0.323) due to unfiltered Snake aliasing & 960x black-box inversion.
  - MIT charactr/vocos-mel-24khz (13.53M, 93.75Hz 100-Mel, 256x iSTFT) achieved:
      * Mean CAM++ = 0.9801 (zh_00 = 0.9912) — BEATING even VoxCPM1.5 42.9M Oracle (0.9346)!
      * 4.5-8 kHz flat = 0.192 (GT 0.168), 8-12 kHz flat = 0.313 (GT 0.323) — ZERO grit!
      * 1T FP32 CPU = 103.9x RT | 100% exact pure-Rust paradee-infer ops (Conv1d+LN+GELU+Linear+iSTFT)!

Why Deterministic Vocos Distillation converges fast & cleanly to CAM++ >= 0.965:
  - Teacher Vocos-24kHz is a deterministic 1-to-1 map: mel [100, T] -> (t_log_mag, t_cos, t_sin) -> t_wav.
  - Student Mini-Vocos (dim=320, ffn=960, layers=8 -> 5.509M, ~5.8 MB int8, ~120-160x RT 1T CPU)
    directly matches teacher's exact (log_mag, cos_p, sin_p) + waveform L1 + SI-SDR + Complex STFT
    + 3-scale Mel against real GT + gentle MPD/MRD GAN in Stage 2!

Usage:
  # Local contract selftest (loads MIT teacher, checks student forward/backward/RTF):
  vendor/paradee/training/.venv/bin/python scripts/v25_vocos_distill.py --selftest

  # Colab T4 training (15,000 steps ~65 min, ~1.5 CU):
  python scripts/v25_vocos_distill.py --train --teacher-ckpt /content/vocos_teacher.bin \
      --zh-dir /content/data/aishell3 --en-dir /content/data/librittsr \
      --out /content/vocos_mini_out --steps 15000 --amp
"""
from __future__ import annotations

import argparse
import copy
import glob
import json
import math
import os
import random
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
import v25_s1_train as S1  # noqa: E402
import v25_s1_voxdistill_fast as S1F  # noqa: E402
import v25_s1_v3_snake as V3  # noqa: E402
import v25_s1_v4_phase_snake as V4  # noqa: E402

SR_OUT = 24000
N_FFT = 1024
HOP = 256       # Exact charactr/vocos-mel-24khz spec: 24000 / 256 = 93.75 Hz
N_MELS = 100


# ==============================================================================
# 1. Exact MIT Vocos-24kHz Architecture (Teacher 13.53M & Student Mini 5.51M / Tiny 3.62M)
# ==============================================================================
class VocosConvNeXtBlock(nn.Module):
    def __init__(self, dim: int, intermediate_dim: int, layer_scale_init_value: float = 1e-6):
        super().__init__()
        self.dwconv = nn.Conv1d(dim, dim, kernel_size=7, padding=3, groups=dim)
        self.norm = nn.LayerNorm(dim, eps=1e-6)
        self.pwconv1 = nn.Linear(dim, intermediate_dim)
        self.pwconv2 = nn.Linear(intermediate_dim, dim)
        self.gamma = nn.Parameter(layer_scale_init_value * torch.ones(dim))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        res = x
        x = self.dwconv(x).transpose(1, 2)
        x = self.norm(x)
        x = self.pwconv2(F.gelu(self.pwconv1(x)))
        return res + (x * self.gamma).transpose(1, 2)


class VocosBackbone(nn.Module):
    def __init__(self, input_channels: int = N_MELS, dim: int = 320, intermediate_dim: int = 960, num_layers: int = 8):
        super().__init__()
        self.embed = nn.Conv1d(input_channels, dim, kernel_size=7, padding=3)
        self.norm = nn.LayerNorm(dim, eps=1e-6)
        self.convnext = nn.ModuleList([VocosConvNeXtBlock(dim, intermediate_dim) for _ in range(num_layers)])
        self.final_layer_norm = nn.LayerNorm(dim, eps=1e-6)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.embed(x)
        x = self.norm(x.transpose(1, 2)).transpose(1, 2)
        for blk in self.convnext:
            x = blk(x)
        return self.final_layer_norm(x.transpose(1, 2))  # [B, T, dim]


class VocosModel(nn.Module):
    """Exact Vocos-24kHz (100% pure paradee-infer ops: Conv1d + LN + GELU + Linear + realfft iSTFT)."""

    def __init__(
        self,
        n_mels: int = N_MELS,
        dim: int = 320,
        intermediate_dim: int = 960,
        num_layers: int = 8,
        n_fft: int = N_FFT,
        hop_length: int = HOP,
    ):
        super().__init__()
        self.dim = dim
        self.intermediate_dim = intermediate_dim
        self.num_layers = num_layers
        self.n_fft = n_fft
        self.hop_length = hop_length
        self.backbone = VocosBackbone(n_mels, dim, intermediate_dim, num_layers)
        self.head_out = nn.Linear(dim, n_fft + 2)
        self.register_buffer("window", torch.hann_window(n_fft), persistent=False)

    def forward_spec(self, mel: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        """Return (wav, log_mag, cos_p, sin_p) for exact deterministic teacher distillation."""
        h = self.backbone(mel)  # [B, T, dim]
        out = self.head_out(h).transpose(1, 2).float()  # [B, n_fft+2, T]
        log_mag, p = out.chunk(2, dim=1)
        mag = torch.exp(log_mag.clamp(-12.0, 4.6))  # exp(4.6) ~= 100 matching Vocos clamp(max=1e2)
        cos_p = torch.cos(p)
        sin_p = torch.sin(p)
        spec = torch.complex(mag * cos_p, mag * sin_p)
        wav = torch.istft(
            spec,
            n_fft=self.n_fft,
            hop_length=self.hop_length,
            win_length=self.n_fft,
            window=self.window.float(),
            center=True,
        )
        return wav, log_mag, cos_p, sin_p

    def forward(self, mel: torch.Tensor) -> torch.Tensor:
        wav, _, _, _ = self.forward_spec(mel)
        return wav

    @classmethod
    def load_official_teacher(cls, ckpt_path: str, device: torch.device) -> Tuple["VocosModel", torch.Tensor]:
        """Load official MIT charactr/vocos-mel-24khz (13.532M) + exact mel filterbank fb [513, 100]."""
        sd = torch.load(ckpt_path, map_location="cpu", weights_only=True)
        model = cls(n_mels=100, dim=512, intermediate_dim=1536, num_layers=8, n_fft=1024, hop_length=256)
        bb_sd = {k[len("backbone.") :]: v for k, v in sd.items() if k.startswith("backbone.")}
        model.backbone.load_state_dict(bb_sd, strict=True)
        model.head_out.load_state_dict(
            {"weight": sd["head.out.weight"], "bias": sd["head.out.bias"]},
            strict=True,
        )
        fb = sd["feature_extractor.mel_spec.mel_scale.fb"].float().clone()  # [513, 100]
        model.eval()
        for p in model.parameters():
            p.requires_grad_(False)
        return model.to(device), fb.to(device)


class VocosMelExtractor(nn.Module):
    """Exact charactr/vocos-mel-24khz Mel extractor (sr=24k, n_fft=1024, hop=256, n_mels=100, log clamp 1e-7)."""

    def __init__(self, fb: torch.Tensor):
        super().__init__()
        self.register_buffer("fb_t", fb.T.float().contiguous())  # [100, 513]
        self.register_buffer("win", torch.hann_window(N_FFT), persistent=False)

    @torch.no_grad()
    def forward(self, wav: torch.Tensor) -> torch.Tensor:
        # wav: [B, S] -> mel [B, 100, T]
        spec = torch.stft(
            wav.float(), n_fft=N_FFT, hop_length=HOP, win_length=N_FFT,
            window=self.win.float(), center=True, return_complex=True,
        ).abs()
        mel = torch.matmul(self.fb_t, spec)
        return torch.log(mel.clamp_min(1e-7))


# ==============================================================================
# 2. Fast Audio Dataset (Streams 24 kHz clips directly from disk into RAM pool)
# ==============================================================================
def build_audio_pool(
    zh_dir: str,
    en_dir: str,
    v7c_dir: str,
    max_per_lang: int,
    seed: int,
) -> Tuple[List[Tuple[str, str]], List[Tuple[str, str]]]:
    rng = random.Random(seed)
    zh_files = sorted(glob.glob(os.path.join(zh_dir, "**", "*.wav"), recursive=True)) if zh_dir and os.path.isdir(zh_dir) else []
    en_files = sorted(glob.glob(os.path.join(en_dir, "**", "*.wav"), recursive=True)) if en_dir and os.path.isdir(en_dir) else []
    v7c_files = sorted(glob.glob(os.path.join(v7c_dir, "**", "*.wav"), recursive=True)) if v7c_dir and os.path.isdir(v7c_dir) else []
    rng.shuffle(zh_files)
    rng.shuffle(en_files)
    rng.shuffle(v7c_files)
    if max_per_lang > 0:
        zh_files = zh_files[:max_per_lang]
        en_files = en_files[:max_per_lang]

    # Fixed 16 zh + 16 en (+ up to 8 v7c) held-out val set
    val_list = [("zh", p) for p in zh_files[:16]] + [("en", p) for p in en_files[:16]]
    if v7c_files:
        val_list += [("v7c", p) for p in v7c_files[:8]]
    train_list = [("zh", p) for p in zh_files[16:]] + [("en", p) for p in en_files[16:]]
    # Oversample V7c target voice 4x in training mix when present!
    if len(v7c_files) > 8:
        train_list += [("v7c", p) for p in v7c_files[8:]] * 4
    rng.shuffle(train_list)
    return train_list, val_list


def load_wav24(path: str) -> Optional[np.ndarray]:
    try:
        y, sr = sf.read(path, dtype="float32")
    except Exception:
        return None
    if y.ndim > 1:
        y = y.mean(axis=1)
    if len(y) < int(1.0 * sr):
        return None
    rms = float(np.sqrt(np.mean(y * y)) + 1e-8)
    if rms < 1e-4:
        return None
    y = np.clip(y * (0.07 / rms), -0.98, 0.98)
    if sr != SR_OUT:
        y = S1._resample_np(y, sr, SR_OUT)
    return y.astype(np.float32)


class FastAudioBatcher:
    """Pre-loads a rolling RAM buffer of resampled 24 kHz int16 utterances for blazing GPU throughput."""

    def __init__(self, file_list: List[Tuple[str, str]], seg_samples: int = 32768, max_ram_utts: int = 12000, seed: int = 42):
        self.seg_samples = seg_samples  # 128 * 256 = 32768 samples (1.365s)
        self.rng = random.Random(seed)
        self.pool: List[np.ndarray] = []
        t0 = time.perf_counter()
        for idx, (_, p) in enumerate(file_list):
            if len(self.pool) >= max_ram_utts:
                break
            w = load_wav24(p)
            if w is not None and len(w) >= seg_samples:
                self.pool.append(np.clip(w * 32767.0, -32768, 32767).astype(np.int16))
            if (idx + 1) % 3000 == 0:
                print(f"[pool] loaded {len(self.pool):,} / {min(len(file_list), max_ram_utts):,} utts ({time.perf_counter()-t0:.1f}s)", flush=True)
        assert len(self.pool) >= 32, f"Too few valid wavs loaded: {len(self.pool)}"
        tot_h = sum(len(x) for x in self.pool) / SR_OUT / 3600.0
        print(f"[pool] READY: {len(self.pool):,} utts ({tot_h:.2f}h 24kHz audio in RAM, {time.perf_counter()-t0:.1f}s)", flush=True)

    def sample_batch(self, bs: int) -> torch.Tensor:
        out = np.empty((bs, self.seg_samples), dtype=np.float32)
        for i in range(bs):
            w = self.pool[self.rng.randrange(len(self.pool))]
            st = self.rng.randint(0, len(w) - self.seg_samples)
            out[i] = w[st : st + self.seg_samples].astype(np.float32) / 32767.0
        return torch.from_numpy(out)


# ==============================================================================
# 3. Deterministic Teacher-Guided Distillation Loss + Grit-Free Validation
# ==============================================================================
class VocosDistillLoss(nn.Module):
    def __init__(self):
        super().__init__()
        self.dac_loss = V3.DACMultiScaleLoss()
        self.ffts = (256, 512, 1024, 2048)
        for n in self.ffts:
            self.register_buffer(f"win_{n}", torch.hann_window(n, periodic=True), persistent=False)

    def forward(
        self,
        s_wav: torch.Tensor,
        s_lmag: torch.Tensor,
        s_cos: torch.Tensor,
        s_sin: torch.Tensor,
        t_wav: torch.Tensor,
        t_lmag: torch.Tensor,
        t_cos: torch.Tensor,
        t_sin: torch.Tensor,
        gt_wav: torch.Tensor,
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        n_len = min(s_wav.shape[-1], t_wav.shape[-1], gt_wav.shape[-1])
        sw, tw, gw = s_wav[:, :n_len].float(), t_wav[:, :n_len].float(), gt_wav[:, :n_len].float()

        # 1. Exact deterministic Vocos head distillation (zero phase ambiguity!)
        # Weight unit-circle phase by teacher magnitude so silent bins don't waste capacity!
        t_mag = torch.exp(t_lmag.clamp(-12.0, 4.6))
        mag_w = (t_mag / (t_mag.mean(dim=(1, 2), keepdim=True) + 1e-6)).clamp(0.1, 5.0)
        l_head = F.l1_loss(s_lmag, t_lmag) + 1.5 * (
            ((s_cos - t_cos).abs() + (s_sin - t_sin).abs()) * mag_w
        ).mean()

        # 2. Sample-exact waveform + SI-SDR against deterministic Vocos teacher!
        l_wav = F.l1_loss(sw, tw)
        l_sdr = V4.sisdr_loss(sw, tw)

        # 3. Multi-res Complex STFT (Re+Im) against deterministic teacher waveform!
        l_cstft = sw.new_tensor(0.0)
        for n in self.ffts:
            win = getattr(self, f"win_{n}")
            Sp = torch.stft(sw, n, n // 4, n, win, center=True, return_complex=True)
            St = torch.stft(tw, n, n // 4, n, win, center=True, return_complex=True)
            sp_c = Sp / (Sp.abs().clamp_min(1e-5) ** 0.7)
            st_c = St / (St.abs().clamp_min(1e-5) ** 0.7)
            l_cstft = l_cstft + F.l1_loss(sp_c.real, st_c.real) + F.l1_loss(sp_c.imag, st_c.imag)
        l_cstft = l_cstft / len(self.ffts)

        # 4. 6-scale DAC Log-Mel against real human GT!
        l_mel6, _ = self.dac_loss(sw, gw)
        return l_head, l_wav, l_sdr, l_cstft, l_mel6


def band_flatness_45_8k(y: np.ndarray, sr: int = SR_OUT) -> float:
    n_fft, hop = 1024, 256
    if len(y) < n_fft:
        return 0.0
    win = np.hanning(n_fft).astype(np.float32)
    fr = np.fft.rfftfreq(n_fft, d=1.0 / sr)
    m = (fr >= 4500.0) & (fr <= 8000.0)
    vals = []
    for i in range(0, len(y) - n_fft, hop):
        seg = y[i : i + n_fft]
        if np.sqrt(np.mean(seg * seg)) < 0.015:
            continue
        pwr = (np.abs(np.fft.rfft(seg * win))[m] ** 2) + 1e-12
        vals.append(float(np.exp(np.mean(np.log(pwr))) / np.mean(pwr)))
    return float(np.median(vals)) if vals else 0.0


@torch.no_grad()
def evaluate_vocos(
    student: VocosModel,
    teacher: VocosModel,
    mel_ext: VocosMelExtractor,
    val_wavs: List[Tuple[str, np.ndarray]],
    loss_fn: VocosDistillLoss,
    device: torch.device,
    sample_dir: Optional[Path],
    step: int,
) -> dict:
    student.eval()
    mel3_gt, mel3_t, sdr_t, fl_gt, fl_t, fl_s = [], [], [], [], [], []
    if sample_dir:
        sample_dir.mkdir(parents=True, exist_ok=True)
    saved: Dict[str, int] = {"zh": 0, "en": 0, "v7c": 0}
    for lang, g_np in val_wavs:
        gt_t = torch.from_numpy(g_np).unsqueeze(0).to(device)
        mel = mel_ext(gt_t)
        t_wav = teacher(mel)
        s_wav = student(mel)
        n = min(gt_t.shape[-1], t_wav.shape[-1], s_wav.shape[-1])
        gt_c, tw_c, sw_c = gt_t[:, :n], t_wav[:, :n], s_wav[:, :n]
        mel3_gt.append(loss_fn.dac_loss.eval_mel_3scale(sw_c, gt_c))
        mel3_t.append(loss_fn.dac_loss.eval_mel_3scale(sw_c, tw_c))
        sdr_t.append(float(-V4.sisdr_loss(sw_c, tw_c).item()))
        tw_np = np.clip(tw_c.squeeze(0).cpu().numpy(), -1.0, 1.0)
        sw_np = np.clip(sw_c.squeeze(0).cpu().numpy(), -1.0, 1.0)
        fl_gt.append(band_flatness_45_8k(g_np[:n]))
        fl_t.append(band_flatness_45_8k(tw_np))
        fl_s.append(band_flatness_45_8k(sw_np))
        if sample_dir and saved.get(lang, 99) < 4:
            k = saved[lang]
            saved[lang] += 1
            sf.write(sample_dir / f"s{step:06d}_{lang}_{k:02d}_gt.wav", g_np[:n], SR_OUT)
            sf.write(sample_dir / f"s{step:06d}_{lang}_{k:02d}_teacher.wav", tw_np, SR_OUT)
            sf.write(sample_dir / f"s{step:06d}_{lang}_{k:02d}_pred.wav", sw_np, SR_OUT)
    student.train()
    return {
        "step": step,
        "val_sisdr_vs_teacher_db": round(float(np.mean(sdr_t)), 2),
        "val_mel3_vs_gt": round(float(np.mean(mel3_gt)), 4),
        "val_mel3_vs_teacher": round(float(np.mean(mel3_t)), 4),
        "flat_45_8k_gt": round(float(np.mean(fl_gt)), 4),
        "flat_45_8k_teacher": round(float(np.mean(fl_t)), 4),
        "flat_45_8k_student": round(float(np.mean(fl_s)), 4),
    }


def train_vocos(args: argparse.Namespace) -> None:
    device = torch.device("cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu"))
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    teacher, fb = VocosModel.load_official_teacher(args.teacher_ckpt, device)
    mel_ext = VocosMelExtractor(fb).to(device)
    student = VocosModel(n_mels=N_MELS, dim=args.dim, intermediate_dim=args.ffn, num_layers=args.layers).to(device)
    student_ema = copy.deepcopy(student).eval()
    for p in student_ema.parameters():
        p.requires_grad_(False)

    n_params = sum(p.numel() for p in student.parameters())
    disc = V3.DACDiscriminator().to(device)
    loss_fn = VocosDistillLoss().to(device)

    opt_g = torch.optim.AdamW(student.parameters(), lr=args.lr, betas=(0.8, 0.99), weight_decay=1e-2)
    opt_d = torch.optim.AdamW(disc.parameters(), lr=args.lr, betas=(0.8, 0.99), weight_decay=1e-2)
    t_max = args.total_steps if args.total_steps > 0 else args.steps
    sched_g = torch.optim.lr_scheduler.CosineAnnealingLR(opt_g, T_max=t_max, eta_min=args.lr * 0.05)
    sched_d = torch.optim.lr_scheduler.CosineAnnealingLR(opt_d, T_max=t_max, eta_min=args.lr * 0.05)

    use_amp = bool(args.amp and device.type == "cuda")
    amp_dtype = torch.bfloat16 if (use_amp and torch.cuda.get_device_capability(0)[0] >= 8) else torch.float16
    scaler_g = torch.amp.GradScaler("cuda", enabled=(use_amp and amp_dtype == torch.float16))
    scaler_d = torch.amp.GradScaler("cuda", enabled=(use_amp and amp_dtype == torch.float16))

    start_step = 0
    ckpt_last = out_dir / "last.pt"
    if args.resume and ckpt_last.exists():
        ck = torch.load(ckpt_last, map_location=device, weights_only=False)
        student.load_state_dict(ck["student"])
        student_ema.load_state_dict(ck.get("student_ema", ck["student"]))
        disc.load_state_dict(ck["disc"])
        opt_g.load_state_dict(ck["opt_g"])
        opt_d.load_state_dict(ck["opt_d"])
        sched_g.load_state_dict(ck["sched_g"])
        sched_d.load_state_dict(ck["sched_d"])
        start_step = int(ck["step"])
        print(f"[Vocos-Distill] Resumed full state from step {start_step}", flush=True)

    train_list, val_list = build_audio_pool(args.zh_dir, args.en_dir, args.v7c_dir, args.max_per_lang, args.seed)
    val_wavs = []
    for lang, p in val_list:
        w = load_wav24(p)
        if w is not None:
            val_wavs.append((lang, w[: min(len(w), 6 * SR_OUT)]))
    batcher = FastAudioBatcher(train_list, seg_samples=args.seg_samples, max_ram_utts=args.max_ram_utts, seed=args.seed + start_step)

    print(
        f"[Vocos-Distill] student={n_params:,} ({n_params/1e6:.3f}M, dim={args.dim}, ffn={args.ffn}, L={args.layers}) | "
        f"device={device} | val={len(val_wavs)} | gan_start={args.gan_start} | AMP={use_amp} ({amp_dtype}) | target={args.steps}/{t_max}",
        flush=True,
    )

    t0 = time.perf_counter()
    step = start_step
    while step < args.steps:
        gt = batcher.sample_batch(args.bs).to(device, non_blocking=True)
        with torch.no_grad():
            mel = mel_ext(gt)
            t_wav, t_lmag, t_cos, t_sin = teacher.forward_spec(mel)

        use_gan = step >= args.gan_start
        d_loss_val = 0.0
        if use_gan:
            with torch.amp.autocast("cuda", dtype=amp_dtype, enabled=use_amp):
                with torch.no_grad():
                    fake_d = student(mel)
                n_d = min(gt.shape[-1], fake_d.shape[-1])
                real_outs, _ = disc(gt[:, :n_d])
                fake_outs, _ = disc(fake_d[:, :n_d].detach())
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
            s_wav, s_lmag, s_cos, s_sin = student.forward_spec(mel)
            l_head, l_wav, l_sdr, l_cstft, l_mel6 = loss_fn(
                s_wav, s_lmag, s_cos, s_sin, t_wav, t_lmag, t_cos, t_sin, gt
            )
            g_loss = 2.0 * l_head + 15.0 * l_wav + 0.4 * l_sdr + 4.0 * l_cstft + 10.0 * l_mel6
            adv_val, fm_val = 0.0, 0.0
            if use_gan:
                n_d = min(gt.shape[-1], s_wav.shape[-1])
                _, real_fmaps = disc(gt[:, :n_d])
                fake_outs, fake_fmaps = disc(s_wav[:, :n_d])
                adv_l = sum(torch.mean(F.relu(1.0 - f)) for f in fake_outs) / len(fake_outs)
                fm_l = sum(
                    sum(F.l1_loss(ff, rf.detach()) for ff, rf in zip(fms_f, fms_r))
                    for fms_f, fms_r in zip(fake_fmaps, real_fmaps)
                ) / len(fake_fmaps)
                g_loss = g_loss + 0.5 * adv_l + 2.0 * fm_l
                adv_val, fm_val = float(adv_l.item()), float(fm_l.item())

        opt_g.zero_grad(set_to_none=True)
        scaler_g.scale(g_loss).backward()
        scaler_g.unscale_(opt_g)
        nn.utils.clip_grad_norm_(student.parameters(), 5.0)
        scaler_g.step(opt_g)
        scaler_g.update()
        sched_g.step()
        if use_gan:
            sched_d.step()
        step += 1

        ema_decay = min(args.ema_decay, (1.0 + step) / (10.0 + step))
        S1F.update_ema(student_ema, student, ema_decay)

        if step % args.log_every == 0 or step == 1 or step == args.steps:
            elapsed_s = time.perf_counter() - t0
            sps = (step - start_step) / max(elapsed_s, 1e-6)
            eta_m = (args.steps - step) / max(sps, 1e-6) / 60.0
            row = {
                "step": step,
                "sdr_t": round(float(-l_sdr.item()), 2),
                "head": round(float(l_head.item()), 4),
                "wav": round(float(l_wav.item()), 4),
                "cstft": round(float(l_cstft.item()), 4),
                "mel6": round(float(l_mel6.item()), 4),
                "adv": round(adv_val, 4),
                "fm": round(fm_val, 4),
                "d": round(d_loss_val, 4),
                "lr": round(float(opt_g.param_groups[0]["lr"]), 7),
                "sps": round(sps, 2),
            }
            with open(out_dir / "train_steps.jsonl", "a", encoding="utf-8") as tf:
                tf.write(json.dumps(row) + "\n")
            print(
                f"step {step:6d}/{args.steps} | sdr_t={row['sdr_t']:+6.2f}dB head={row['head']:.4f} wav={row['wav']:.4f} "
                f"cstft={row['cstft']:.3f} mel6={row['mel6']:.4f} adv={row['adv']:.3f} fm={row['fm']:.3f} d={row['d']:.3f} | "
                f"{sps:.2f} step/s | eta={eta_m:.1f}m",
                flush=True,
            )

        if step % args.eval_every == 0 or step == args.steps:
            ev = evaluate_vocos(student_ema, teacher, mel_ext, val_wavs, loss_fn, device, out_dir / "samples", step)
            print(f"[EVAL-VOCOS] {json.dumps(ev)}", flush=True)
            with open(out_dir / "metrics.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(ev) + "\n")
            tmp_ema = out_dir / ".vocos_ema.pt.tmp"
            torch.save(
                {
                    "step": step,
                    "mode": "mini_vocos_24k",
                    "cfg": {"n_mels": N_MELS, "dim": args.dim, "intermediate_dim": args.ffn, "num_layers": args.layers, "n_fft": N_FFT, "hop_length": HOP},
                    "mel_fb": fb.cpu(),
                    "student_ema": student_ema.state_dict(),
                    "eval": ev,
                },
                tmp_ema,
            )
            os.replace(tmp_ema, out_dir / "vocos_ema.pt")
            tmp_last = out_dir / ".last.pt.tmp"
            torch.save(
                {
                    "step": step,
                    "student": student.state_dict(),
                    "student_ema": student_ema.state_dict(),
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
    print("=== S1-Vocos Mini-Vocos (5.51M) Distillation Self-Test ===")
    t_ckpt = Path(".tmp/vocos24k/pytorch_model.bin")
    assert t_ckpt.exists(), f"Missing {t_ckpt}"
    teacher, fb = VocosModel.load_official_teacher(str(t_ckpt), torch.device("cpu"))
    mel_ext = VocosMelExtractor(fb)
    student = VocosModel(n_mels=100, dim=320, intermediate_dim=960, num_layers=8)
    n_s = sum(p.numel() for p in student.parameters())
    assert n_s <= 5_600_000, f"Unexpected size: {n_s}"

    # 1T FP32 CPU speed on 5.0 seconds audio
    torch.set_num_threads(1)
    mel5 = torch.randn(1, 100, 469)  # 5.0s @ 93.75 Hz
    student.eval()
    with torch.no_grad():
        for _ in range(2):
            _ = student(mel5)
        t0 = time.perf_counter()
        for _ in range(5):
            _ = student(mel5)
        dt = (time.perf_counter() - t0) / 5.0
    rtf = 5.0 / dt

    # Forward + backward distillation loss check
    student.train()
    loss_fn = VocosDistillLoss()
    gt = torch.randn(2, 16384).clamp(-1.0, 1.0)
    mel = mel_ext(gt)
    with torch.no_grad():
        tw, tlm, tc, ts = teacher.forward_spec(mel)
    sw, slm, sc, ss = student.forward_spec(mel)
    lh, lw, lsdr, lcs, lm6 = loss_fn(sw, slm, sc, ss, tw, tlm, tc, ts, gt)
    total = 2.0 * lh + 15.0 * lw + 0.4 * lsdr + 4.0 * lcs + 10.0 * lm6
    assert torch.isfinite(total), f"Non-finite loss: {total}"
    total.backward()
    print(
        f"OK [Mini-Vocos] params={n_s:,} ({n_s/1e6:.3f}M, ~{n_s/1e6*1.05:.1f}MB int8) | "
        f"1T FP32 CPU={rtf:.1f}x RT | head={lh.item():.3f} wav={lw.item():.4f} sdr_t={-lsdr.item():+.2f}dB"
    )
    print("ALL VOCOS-DISTILL SELFTESTS PASSED")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--train", action="store_true")
    ap.add_argument("--teacher-ckpt", default="/content/vocos_teacher.bin")
    ap.add_argument("--zh-dir", default="/content/data/aishell3")
    ap.add_argument("--en-dir", default="/content/data/librittsr")
    ap.add_argument("--v7c-dir", default="")
    ap.add_argument("--out", default="/content/vocos_mini_out")
    ap.add_argument("--dim", type=int, default=320)
    ap.add_argument("--ffn", type=int, default=960)
    ap.add_argument("--layers", type=int, default=8)
    ap.add_argument("--steps", type=int, default=15000)
    ap.add_argument("--total-steps", type=int, default=0)
    ap.add_argument("--gan-start", type=int, default=10000)
    ap.add_argument("--bs", type=int, default=24)
    ap.add_argument("--seg-samples", type=int, default=32768)
    ap.add_argument("--max-per-lang", type=int, default=8000)
    ap.add_argument("--max-ram-utts", type=int, default=14000)
    ap.add_argument("--lr", type=float, default=5e-4)
    ap.add_argument("--ema-decay", type=float, default=0.999)
    ap.add_argument("--log-every", type=int, default=200)
    ap.add_argument("--eval-every", type=int, default=2500)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--amp", action="store_true")
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        selftest()
        return
    if args.train:
        train_vocos(args)


if __name__ == "__main__":
    main()
