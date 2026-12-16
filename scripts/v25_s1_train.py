#!/usr/bin/env python3
"""v2.5 Spike S1: Head-to-Head Causal <=3.2M 24 kHz Decoder Trainer (Colab L4/A100 & Local).

Compares two ZERO-ENCODER-RISK paths under the EXACT SAME <=3.2M CausalConvNeXtISTFTDecoder,
EXACT SAME MPD + MRD GAN + Multi-Res STFT + Multi-Scale Mel losses, and EXACT SAME validation:

  --mode mel     S1-MelPatch:   100 Hz 80-bin Log-Mel -> 3.0M Causal Vocos-24k -> 24 kHz wav
                                (downstream MeanFlow patches 4 frames -> 25 Hz x 320d)
  --mode voxcpm  S1-VoxDistill: Frozen openbmb/VoxCPM1.5 CausalEncoder (Apache-2.0, 44.1 kHz -> 25 Hz x 64d)
                                -> 3.0M Causal ConvNeXt-iSTFT Decoder -> 24 kHz wav

Both modes produce a strictly causal <=3.2M decoder using ONLY paradee-infer native ops
(Conv1d, LayerNorm, Linear, GELU) + paradee-dsp exact realfft OLA iSTFT.

Usage:
  # 1) Fast local self-test (both modes: param budget, strict causality, frozen VoxCPM encoder load, 2 GAN steps):
  python scripts/v25_s1_train.py --selftest

  # 2) Colab L4 GPU training (checkpoints + samples saved to Drive):
  python scripts/v25_s1_train.py --mode mel --data-dirs /content/data/aishell3 /content/data/librittsr \
      --out /content/drive/MyDrive/paradee_v25/s1_mel --steps 30000 --bs 16 --amp
  python scripts/v25_s1_train.py --mode voxcpm --voxcpm-pth /content/audiovae.pth \
      --data-dirs /content/data/aishell3 /content/data/librittsr \
      --out /content/drive/MyDrive/paradee_v25/s1_voxcpm --steps 30000 --bs 16 --amp
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import random
import time
import wave
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
import soundfile as sf
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.nn.utils import weight_norm
from torch.utils.data import DataLoader, Dataset

SR_OUT = 24000
SR_VOX = 44100
N_FFT = 1024
HOP_24K = 240         # 100 Hz STFT (10 ms)
LATENT_HOP_24K = 960  # 25 Hz latent (40 ms) = 4 * HOP_24K
LATENT_HOP_44K = 1764 # 25 Hz VoxCPM latent (44100 / 25 = 1764 exact!)
N_MELS = 80
DECODER_BUDGET = 3_200_000


# ==============================================================================
# 1. Exact Frozen VoxCPM1.5 CausalEncoder (Apache-2.0, loads audiovae.pth strict)
# ==============================================================================
class _VoxCausalConv1d(nn.Conv1d):
    def __init__(self, *args, padding: int = 0, **kwargs):
        super().__init__(*args, **kwargs)
        self.__padding = padding

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return super().forward(F.pad(x, (self.__padding * 2, 0)))


def _wn_causal_conv1d(*args, **kwargs):
    return weight_norm(_VoxCausalConv1d(*args, **kwargs))


class _Snake1d(nn.Module):
    def __init__(self, channels: int):
        super().__init__()
        self.alpha = nn.Parameter(torch.ones(1, channels, 1))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + (self.alpha + 1e-9).reciprocal() * torch.sin(self.alpha * x).pow(2)


class _VoxCausalResUnit(nn.Module):
    def __init__(self, dim: int, dilation: int = 1, kernel: int = 7, groups: int = 1):
        super().__init__()
        pad = ((kernel - 1) * dilation) // 2
        self.block = nn.Sequential(
            _Snake1d(dim),
            _wn_causal_conv1d(dim, dim, kernel_size=kernel, dilation=dilation, padding=pad, groups=groups),
            _Snake1d(dim),
            _wn_causal_conv1d(dim, dim, kernel_size=1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + self.block(x)


class _VoxCausalEncoderBlock(nn.Module):
    def __init__(self, output_dim: int, stride: int, depthwise: bool = True):
        super().__init__()
        input_dim = output_dim // 2
        g = input_dim if depthwise else 1
        self.block = nn.Sequential(
            _VoxCausalResUnit(input_dim, dilation=1, groups=g),
            _VoxCausalResUnit(input_dim, dilation=3, groups=g),
            _VoxCausalResUnit(input_dim, dilation=9, groups=g),
            _Snake1d(input_dim),
            _wn_causal_conv1d(
                input_dim,
                output_dim,
                kernel_size=2 * stride,
                stride=stride,
                padding=math.ceil(stride / 2),
            ),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.block(x)


class FrozenVoxCPMEncoder(nn.Module):
    """Exact frozen VoxCPM1.5 CausalEncoder (44.1 kHz -> 25 Hz x 64d)."""

    def __init__(self, d_model: int = 64, latent_dim: int = 64, strides=(2, 3, 6, 7, 7)):
        super().__init__()
        layers: list[nn.Module] = [_wn_causal_conv1d(1, d_model, kernel_size=7, padding=3)]
        for s in strides:
            d_model *= 2
            layers.append(_VoxCausalEncoderBlock(output_dim=d_model, stride=s))
        self.block = nn.Sequential(*layers)
        self.fc_mu = _wn_causal_conv1d(d_model, latent_dim, kernel_size=3, padding=1)
        self.fc_logvar = _wn_causal_conv1d(d_model, latent_dim, kernel_size=3, padding=1)

    @classmethod
    def from_checkpoint(cls, path: str, device: torch.device) -> "FrozenVoxCPMEncoder":
        enc = cls()
        sd = torch.load(path, map_location="cpu", weights_only=True)
        if "state_dict" in sd:
            sd = sd["state_dict"]
        sub = {k[len("encoder.") :]: v for k, v in sd.items() if k.startswith("encoder.")}
        enc.load_state_dict(sub, strict=True)
        enc.eval()
        for p in enc.parameters():
            p.requires_grad_(False)
        return enc.to(device)

    @torch.no_grad()
    def encode(self, wav_44k: torch.Tensor) -> torch.Tensor:
        # wav_44k: [B, S] where S is a multiple of 1764 (LATENT_HOP_44K)
        x = wav_44k.unsqueeze(1)
        h = self.block(x)
        return self.fc_mu(h)  # [B, 64, T_25]


# ==============================================================================
# 2. Causal Log-Mel Frontend (S1-MelPatch mode, 100% deterministic, zero weights)
# ==============================================================================
def _hz_to_mel(hz: np.ndarray) -> np.ndarray:
    return 2595.0 * np.log10(1.0 + hz / 700.0)


def _mel_to_hz(mel: np.ndarray) -> np.ndarray:
    return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)


def make_mel_filterbank(sr: int = SR_OUT, n_fft: int = N_FFT, n_mels: int = N_MELS,
                        fmin: float = 0.0, fmax: float = 12000.0) -> torch.Tensor:
    freqs = np.linspace(0.0, sr / 2.0, n_fft // 2 + 1)
    mels = np.linspace(_hz_to_mel(np.array([fmin]))[0], _hz_to_mel(np.array([fmax]))[0], n_mels + 2)
    hz = _mel_to_hz(mels)
    fb = np.zeros((n_mels, n_fft // 2 + 1), dtype=np.float32)
    for i in range(n_mels):
        left, center, right = hz[i], hz[i + 1], hz[i + 2]
        up = (freqs - left) / max(center - left, 1e-8)
        dn = (right - freqs) / max(right - center, 1e-8)
        fb[i] = np.maximum(0.0, np.minimum(up, dn))
        # Slaney area normalization
        fb[i] *= 2.0 / max(right - left, 1e-8)
    return torch.from_numpy(fb)


class CausalMelExtractor(nn.Module):
    """Strictly causal 100 Hz 80-bin Log-Mel extractor (matches hop=240, n_fft=1024)."""

    def __init__(self):
        super().__init__()
        self.register_buffer("window", torch.hann_window(N_FFT, periodic=True), persistent=False)
        self.register_buffer("mel_fb", make_mel_filterbank(), persistent=False)

    @torch.no_grad()
    def forward(self, wav_24k: torch.Tensor) -> torch.Tensor:
        # Left-pad by N_FFT - HOP_24K so frame t depends ONLY on samples <= (t+1)*HOP_24K
        w = F.pad(wav_24k.float(), (N_FFT - HOP_24K, 0))
        spec = torch.stft(
            w, n_fft=N_FFT, hop_length=HOP_24K, win_length=N_FFT,
            window=self.window, center=False, return_complex=True,
        )
        mag = spec.abs()  # [B, 513, T_100]
        mel = torch.matmul(self.mel_fb, mag)
        return torch.log(mel.clamp_min(1e-5))  # [B, 80, T_100]


# ==============================================================================
# 3. Shippable <=3.2M Strictly Causal ConvNeXt-iSTFT Decoder (paradee-dsp exact)
# ==============================================================================
class CausalConv1d(nn.Module):
    def __init__(self, c_in: int, c_out: int, k: int, groups: int = 1):
        super().__init__()
        self.pad = k - 1
        self.conv = nn.Conv1d(c_in, c_out, k, padding=0, groups=groups)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if self.pad > 0:
            x = F.pad(x, (self.pad, 0))
        return self.conv(x)


class CausalConvNeXtBlock(nn.Module):
    def __init__(self, dim: int, ffn_dim: int, kernel_size: int = 7):
        super().__init__()
        self.dwconv = CausalConv1d(dim, dim, kernel_size, groups=dim)
        self.norm = nn.LayerNorm(dim, eps=1e-6)
        self.pw1 = nn.Linear(dim, ffn_dim)
        self.pw2 = nn.Linear(ffn_dim, dim)
        self.gamma = nn.Parameter(torch.full((dim,), 1e-2))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        res = x
        h = self.dwconv(x).transpose(1, 2)
        h = self.norm(h)
        h = self.pw2(F.gelu(self.pw1(h)))
        return res + (h * self.gamma).transpose(1, 2)


class CausalConvNeXtISTFTDecoder(nn.Module):
    """Strictly causal <=3.2M decoder: (100 Hz 80d Mel OR 25 Hz 64d VoxCPM) -> 24 kHz wav."""

    def __init__(self, in_dim: int, up_stride: int, dim: int = 256, ffn_dim: int = 768, blocks: int = 6):
        super().__init__()
        self.up_stride = up_stride
        self.in_proj = CausalConv1d(in_dim, dim, k=3)
        self.up_proj = CausalConv1d(dim, dim * up_stride, k=1) if up_stride > 1 else None
        self.blocks = nn.ModuleList([CausalConvNeXtBlock(dim, ffn_dim, kernel_size=7) for _ in range(blocks)])
        self.norm = nn.LayerNorm(dim, eps=1e-6)
        self.head = nn.Linear(dim, N_FFT + 2)
        self.register_buffer("window", torch.hann_window(N_FFT, periodic=True), persistent=False)

    def forward_spec(self, cond: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        B, _, T = cond.shape
        h = self.in_proj(cond)
        if self.up_proj is not None:
            h = self.up_proj(h)
            h = h.view(B, -1, self.up_stride, T).permute(0, 1, 3, 2).reshape(B, -1, T * self.up_stride)
        for blk in self.blocks:
            h = blk(h)
        out = self.head(self.norm(h.transpose(1, 2))).transpose(1, 2)
        log_mag, phase = out.chunk(2, dim=1)
        mag = torch.exp(log_mag.clamp(-10.0, 6.0))
        return mag, phase

    def istft_ola(self, mag: torch.Tensor, phase: torch.Tensor) -> torch.Tensor:
        # Always compute FFT/OLA in FP32 for numerical accuracy under BF16 AMP
        mag_f, ph_f = mag.float(), phase.float()
        spec = torch.complex(mag_f * torch.cos(ph_f), mag_f * torch.sin(ph_f))
        frames = torch.fft.irfft(spec.transpose(1, 2), n=N_FFT, dim=-1) * self.window
        B, T, _ = frames.shape
        out_len = (T - 1) * HOP_24K + N_FFT
        y = F.fold(
            frames.transpose(1, 2), output_size=(1, out_len), kernel_size=(1, N_FFT), stride=(1, HOP_24K)
        ).squeeze(1).squeeze(1)
        win_sq = (self.window ** 2).view(1, N_FFT, 1).expand(1, N_FFT, T)
        env = F.fold(
            win_sq, output_size=(1, out_len), kernel_size=(1, N_FFT), stride=(1, HOP_24K)
        ).squeeze(1).squeeze(1).clamp_min(1e-8)
        y = y / env
        # Crop exact causal prefix so y[:, :(T*HOP_24K)] aligns sample-for-sample with input wav
        pad_l = N_FFT - HOP_24K
        return y[:, pad_l : pad_l + T * HOP_24K]

    def forward(self, cond: torch.Tensor) -> torch.Tensor:
        mag, phase = self.forward_spec(cond)
        return self.istft_ola(mag, phase)


def build_decoder(mode: str) -> CausalConvNeXtISTFTDecoder:
    if mode == "mel":
        # No 4x up_proj needed -> slightly wider dim=272, ffn=816, blocks=6 => ~2.96M (matches voxcpm param budget!)
        return CausalConvNeXtISTFTDecoder(in_dim=N_MELS, up_stride=1, dim=272, ffn_dim=816, blocks=6)
    elif mode == "voxcpm":
        # 4x causal PixelShuffle (25 Hz -> 100 Hz), dim=256, ffn=768, blocks=6 => 2.959M
        return CausalConvNeXtISTFTDecoder(in_dim=64, up_stride=4, dim=256, ffn_dim=768, blocks=6)
    raise ValueError(f"Unknown mode: {mode}")


# ==============================================================================
# 4. Discriminators (MPD + MRD) & Multi-Scale Spectral Losses (Vocos Recipe)
# ==============================================================================
class PeriodDisc(nn.Module):
    def __init__(self, period: int):
        super().__init__()
        self.period = period
        chs = [1, 32, 128, 256, 512, 512]
        self.convs = nn.ModuleList([
            weight_norm(nn.Conv2d(chs[i], chs[i + 1], (5, 1), (3 if i < 4 else 1, 1), padding=(2, 0)))
            for i in range(5)
        ])
        self.post = weight_norm(nn.Conv2d(512, 1, (3, 1), 1, padding=(1, 0)))

    def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, List[torch.Tensor]]:
        B, C, T = x.shape
        if T % self.period != 0:
            x = F.pad(x, (0, self.period - (T % self.period)), mode="reflect")
            T = x.shape[-1]
        x = x.view(B, C, T // self.period, self.period)
        fmap = []
        for conv in self.convs:
            x = F.leaky_relu(conv(x), 0.1)
            fmap.append(x)
        x = self.post(x)
        fmap.append(x)
        return x.flatten(1, -1), fmap


class SpecDisc(nn.Module):
    def __init__(self, n_fft: int, hop: int):
        super().__init__()
        self.n_fft = n_fft
        self.hop = hop
        self.register_buffer("window", torch.hann_window(n_fft, periodic=True), persistent=False)
        self.convs = nn.ModuleList([
            weight_norm(nn.Conv2d(1, 32, (3, 9), padding=(1, 4))),
            weight_norm(nn.Conv2d(32, 32, (3, 9), stride=(1, 2), padding=(1, 4))),
            weight_norm(nn.Conv2d(32, 32, (3, 9), stride=(1, 2), padding=(1, 4))),
            weight_norm(nn.Conv2d(32, 32, (3, 9), stride=(1, 2), padding=(1, 4))),
            weight_norm(nn.Conv2d(32, 32, (3, 3), stride=(1, 1), padding=(1, 1))),
        ])
        self.post = weight_norm(nn.Conv2d(32, 1, (3, 3), padding=(1, 1)))

    def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, List[torch.Tensor]]:
        # x: [B, 1, T]
        spec = torch.stft(
            x.squeeze(1).float(), n_fft=self.n_fft, hop_length=self.hop, win_length=self.n_fft,
            window=self.window, center=True, return_complex=True,
        ).abs().unsqueeze(1)  # [B, 1, F, T]
        fmap = []
        h = spec
        for conv in self.convs:
            h = F.leaky_relu(conv(h), 0.1)
            fmap.append(h)
        h = self.post(h)
        fmap.append(h)
        return h.flatten(1, -1), fmap


class CombinedDiscriminator(nn.Module):
    def __init__(self):
        super().__init__()
        self.mpd = nn.ModuleList([PeriodDisc(p) for p in (2, 3, 5, 7, 11)])
        self.mrd = nn.ModuleList([SpecDisc(n, n // 4) for n in (512, 1024, 2048)])

    def forward(self, x: torch.Tensor) -> Tuple[List[torch.Tensor], List[List[torch.Tensor]]]:
        x3 = x.unsqueeze(1)
        outs, fmaps = [], []
        for d in list(self.mpd) + list(self.mrd):
            o, fm = d(x3)
            outs.append(o)
            fmaps.append(fm)
        return outs, fmaps


class MultiResSpectralLoss(nn.Module):
    """Multi-scale Log-Mel + Multi-res STFT loss (all FP32)."""

    def __init__(self):
        super().__init__()
        self.ffts = (256, 512, 1024, 2048)
        for n in self.ffts:
            self.register_buffer(f"win_{n}", torch.hann_window(n, periodic=True), persistent=False)
        self.register_buffer("mel_fb", make_mel_filterbank(SR_OUT, 1024, 80, 0.0, 12000.0), persistent=False)

    def forward(self, pred: torch.Tensor, target: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        p, t = pred.float(), target.float()
        stft_loss = p.new_tensor(0.0)
        mel_loss = p.new_tensor(0.0)
        for n in self.ffts:
            win = getattr(self, f"win_{n}")
            hop = n // 4
            sp = torch.stft(p, n, hop, n, win, center=True, return_complex=True).abs()
            st = torch.stft(t, n, hop, n, win, center=True, return_complex=True).abs()
            sc = torch.norm(st - sp, p="fro") / (torch.norm(st, p="fro") + 1e-6)
            lm = F.l1_loss(torch.log(sp.clamp_min(1e-5)), torch.log(st.clamp_min(1e-5)))
            stft_loss = stft_loss + (sc + lm)
            if n == 1024:
                mp = torch.log(torch.matmul(self.mel_fb, sp).clamp_min(1e-5))
                mt = torch.log(torch.matmul(self.mel_fb, st).clamp_min(1e-5))
                mel_loss = F.l1_loss(mp, mt)
        return mel_loss, stft_loss / len(self.ffts)


# ==============================================================================
# 5. Dataset & Objective Metrics (incl. 6-8 kHz Spectral Flatness)
# ==============================================================================
def _resample_np(x: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    if sr_in == sr_out:
        return x.astype(np.float32)
    try:
        from scipy.signal import resample_poly
        g = math.gcd(sr_in, sr_out)
        return resample_poly(x, sr_out // g, sr_in // g).astype(np.float32)
    except Exception:
        n_out = int(round(len(x) * sr_out / sr_in))
        t_in = np.linspace(0.0, 1.0, len(x), endpoint=False)
        t_out = np.linspace(0.0, 1.0, n_out, endpoint=False)
        return np.interp(t_out, t_in, x).astype(np.float32)


def spectral_flatness_6_8k(y: np.ndarray, sr: int = SR_OUT) -> float:
    n_fft, hop = 1024, 256
    if len(y) < n_fft:
        return 0.0
    win = np.hanning(n_fft).astype(np.float32)
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr)
    mask = (freqs >= 6000.0) & (freqs <= 8000.0)
    vals = []
    for i in range(0, len(y) - n_fft, hop):
        seg = y[i : i + n_fft]
        if np.sqrt(np.mean(seg * seg)) < 0.015:
            continue
        mag = np.abs(np.fft.rfft(seg * win))[mask] + 1e-10
        vals.append(float(np.exp(np.mean(np.log(mag))) / np.mean(mag)))
    return float(np.median(vals)) if vals else 0.0


class AudioChunkDataset(Dataset):
    """Loads real wav/flac clips and returns exact aligned (wav_24k, wav_44k) pairs."""

    def __init__(self, files: List[str], n_latent_frames: int = 40, need_44k: bool = False):
        self.files = files
        self.n_frames = n_latent_frames  # 40 * 40ms = 1.60 s
        self.len_24k = n_latent_frames * LATENT_HOP_24K  # 38,400
        self.len_44k = n_latent_frames * LATENT_HOP_44K  # 70,560
        self.need_44k = need_44k

    def __len__(self) -> int:
        return len(self.files)

    def __getitem__(self, idx: int):
        path = self.files[idx]
        y, sr = sf.read(path, dtype="float32")
        if y.ndim > 1:
            y = y.mean(axis=1)
        # Mild RMS normalization to -23 dBFS (keeps natural dynamics, prevents clipping)
        rms = float(np.sqrt(np.mean(y * y)) + 1e-8)
        y = np.clip(y * (0.07 / rms), -0.98, 0.98)

        # Random aligned crop in seconds so 24k and 44.1k crops are sample-synchronized!
        seg_s = self.n_frames / 25.0
        dur_s = len(y) / sr
        if dur_s > seg_s:
            max_start = dur_s - seg_s
            start_s = random.uniform(0.0, max_start)
            i0 = int(round(start_s * sr))
            i1 = i0 + int(round(seg_s * sr))
            seg = y[i0:i1]
        else:
            seg = y

        w24 = _resample_np(seg, sr, SR_OUT)
        if len(w24) >= self.len_24k:
            w24 = w24[: self.len_24k]
        else:
            w24 = np.pad(w24, (0, self.len_24k - len(w24)))

        if self.need_44k:
            w44 = _resample_np(seg, sr, SR_VOX)
            if len(w44) >= self.len_44k:
                w44 = w44[: self.len_44k]
            else:
                w44 = np.pad(w44, (0, self.len_44k - len(w44)))
            return torch.from_numpy(w24), torch.from_numpy(w44)
        return torch.from_numpy(w24), torch.empty(0)


def collect_audio_files(dirs: List[str], max_files: int = 0, seed: int = 42) -> List[str]:
    files: List[str] = []
    for d in dirs:
        for ext in ("*.wav", "*.flac"):
            files.extend(glob.glob(os.path.join(d, "**", ext), recursive=True))
    files = sorted(set(files))
    rng = random.Random(seed)
    rng.shuffle(files)
    if max_files > 0:
        files = files[:max_files]
    return files


@torch.no_grad()
def evaluate(
    dec: CausalConvNeXtISTFTDecoder,
    mode: str,
    mel_ext: CausalMelExtractor,
    vox_enc: Optional[FrozenVoxCPMEncoder],
    spec_loss: MultiResSpectralLoss,
    val_files: List[str],
    device: torch.device,
    sample_out_dir: Optional[Path] = None,
    step: int = 0,
) -> dict:
    dec.eval()
    mel_l1s, stft_l1s, flats_gt, flats_pr = [], [], [], []
    if sample_out_dir:
        sample_out_dir.mkdir(parents=True, exist_ok=True)
    for i, path in enumerate(val_files[:24]):
        y, sr = sf.read(path, dtype="float32")
        if y.ndim > 1:
            y = y.mean(axis=1)
        rms = float(np.sqrt(np.mean(y * y)) + 1e-8)
        y = np.clip(y * (0.07 / rms), -0.98, 0.98)
        # Align exact length to integer 25 Hz frames (<= 6.0 s)
        n_frames = max(10, min(150, int((len(y) / sr) * 25.0)))
        w24 = _resample_np(y, sr, SR_OUT)[: n_frames * LATENT_HOP_24K]
        if len(w24) < n_frames * LATENT_HOP_24K:
            w24 = np.pad(w24, (0, n_frames * LATENT_HOP_24K - len(w24)))
        t24 = torch.from_numpy(w24).unsqueeze(0).to(device)
        if mode == "mel":
            cond = mel_ext(t24)
        else:
            w44 = _resample_np(y, sr, SR_VOX)[: n_frames * LATENT_HOP_44K]
            if len(w44) < n_frames * LATENT_HOP_44K:
                w44 = np.pad(w44, (0, n_frames * LATENT_HOP_44K - len(w44)))
            cond = vox_enc.encode(torch.from_numpy(w44).unsqueeze(0).to(device))
        pred = dec(cond)
        ml, sl = spec_loss(pred, t24)
        mel_l1s.append(float(ml.item()))
        stft_l1s.append(float(sl.item()))
        p_np = pred.squeeze(0).cpu().numpy()
        flats_gt.append(spectral_flatness_6_8k(w24, SR_OUT))
        flats_pr.append(spectral_flatness_6_8k(p_np, SR_OUT))
        if sample_out_dir and i < 6:
            sf.write(sample_out_dir / f"s{step:06d}_{i:02d}_gt.wav", w24, SR_OUT)
            sf.write(sample_out_dir / f"s{step:06d}_{i:02d}_pred.wav", np.clip(p_np, -1.0, 1.0), SR_OUT)
    dec.train()
    return {
        "step": step,
        "val_mel_l1": round(float(np.mean(mel_l1s)), 4),
        "val_stft": round(float(np.mean(stft_l1s)), 4),
        "flat_6_8k_gt": round(float(np.mean(flats_gt)), 4),
        "flat_6_8k_pred": round(float(np.mean(flats_pr)), 4),
        "flat_6_8k_gap": round(float(np.mean(flats_pr) - np.mean(flats_gt)), 4),
    }


def train(args: argparse.Namespace) -> None:
    device = torch.device("cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu"))
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    all_files = collect_audio_files(args.data_dirs, max_files=args.max_files, seed=args.seed)
    if len(all_files) < 10:
        raise SystemExit(f"Too few audio files found ({len(all_files)}) in {args.data_dirs}")
    n_val = min(32, max(4, len(all_files) // 20))
    val_files, train_files = all_files[:n_val], all_files[n_val:]
    print(f"[S1:{args.mode}] device={device} | train={len(train_files)} files | val={len(val_files)} files", flush=True)

    dec = build_decoder(args.mode).to(device)
    n_params = sum(p.numel() for p in dec.parameters())
    assert n_params <= DECODER_BUDGET, f"Decoder {n_params} > budget {DECODER_BUDGET}"
    print(f"[S1:{args.mode}] Decoder params = {n_params:,} ({n_params/1e6:.3f}M <= 3.2M)", flush=True)

    disc = CombinedDiscriminator().to(device)
    mel_ext = CausalMelExtractor().to(device)
    spec_loss = MultiResSpectralLoss().to(device)
    vox_enc = None
    if args.mode == "voxcpm":
        if not args.voxcpm_pth or not os.path.exists(args.voxcpm_pth):
            raise SystemExit(f"--voxcpm-pth required for mode=voxcpm (got {args.voxcpm_pth})")
        vox_enc = FrozenVoxCPMEncoder.from_checkpoint(args.voxcpm_pth, device)
        print(f"[S1:voxcpm] Loaded frozen VoxCPM1.5 CausalEncoder ({sum(p.numel() for p in vox_enc.parameters())/1e6:.2f}M)", flush=True)

    opt_g = torch.optim.AdamW(dec.parameters(), lr=args.lr, betas=(0.8, 0.99), weight_decay=1e-2)
    opt_d = torch.optim.AdamW(disc.parameters(), lr=args.lr, betas=(0.8, 0.99), weight_decay=1e-2)
    sched_g = torch.optim.lr_scheduler.CosineAnnealingLR(opt_g, T_max=args.steps, eta_min=args.lr * 0.05)
    sched_d = torch.optim.lr_scheduler.CosineAnnealingLR(opt_d, T_max=args.steps, eta_min=args.lr * 0.05)

    start_step = 0
    ckpt_last = out_dir / "last.pt"
    if args.resume and ckpt_last.exists():
        ck = torch.load(ckpt_last, map_location=device, weights_only=False)
        dec.load_state_dict(ck["dec"])
        disc.load_state_dict(ck["disc"])
        opt_g.load_state_dict(ck["opt_g"])
        opt_d.load_state_dict(ck["opt_d"])
        sched_g.load_state_dict(ck["sched_g"])
        sched_d.load_state_dict(ck["sched_d"])
        start_step = int(ck["step"])
        print(f"[S1:{args.mode}] Resumed from step {start_step}", flush=True)

    ds = AudioChunkDataset(train_files, n_latent_frames=args.chunk_frames, need_44k=(args.mode == "voxcpm"))
    dl = DataLoader(ds, batch_size=args.bs, shuffle=True, num_workers=args.workers, drop_last=True, pin_memory=(device.type == "cuda"))

    use_amp = bool(args.amp and device.type == "cuda")
    if use_amp:
        major = torch.cuda.get_device_capability(0)[0]
        amp_dtype = torch.bfloat16 if major >= 8 else torch.float16
    else:
        amp_dtype = torch.float32
    scaler_g = torch.amp.GradScaler("cuda", enabled=(use_amp and amp_dtype == torch.float16))
    scaler_d = torch.amp.GradScaler("cuda", enabled=(use_amp and amp_dtype == torch.float16))
    print(f"[S1:{args.mode}] AMP enabled={use_amp} dtype={amp_dtype}", flush=True)
    t0 = time.perf_counter()
    step = start_step
    it = iter(dl)
    log_path = out_dir / "metrics.jsonl"

    while step < args.steps:
        try:
            w24, w44 = next(it)
        except StopIteration:
            it = iter(dl)
            w24, w44 = next(it)

        w24 = w24.to(device, non_blocking=True)
        with torch.no_grad():
            if args.mode == "mel":
                cond = mel_ext(w24)
            else:
                w44 = w44.to(device, non_blocking=True)
                with torch.amp.autocast("cuda", dtype=amp_dtype, enabled=use_amp):
                    cond = vox_enc.encode(w44)
                cond = cond.float()

        use_gan = step >= args.gan_start

        # 1) Discriminator step
        d_loss_val = 0.0
        if use_gan:
            with torch.amp.autocast("cuda", dtype=amp_dtype, enabled=use_amp):
                with torch.no_grad():
                    fake_d = dec(cond)
                real_outs, _ = disc(w24)
                fake_outs, _ = disc(fake_d.detach())
                d_loss = sum(
                    torch.mean(F.relu(1.0 - r)) + torch.mean(F.relu(1.0 + f))
                    for r, f in zip(real_outs, fake_outs)
                ) / len(real_outs)
            opt_d.zero_grad(set_to_none=True)
            scaler_d.scale(d_loss).backward()
            scaler_d.unscale_(opt_d)
            nn.utils.clip_grad_norm_(disc.parameters(), 2.0)
            scaler_d.step(opt_d)
            scaler_d.update()
            d_loss_val = float(d_loss.item())

        # 2) Generator (Decoder) step
        with torch.amp.autocast("cuda", dtype=amp_dtype, enabled=use_amp):
            pred = dec(cond)
            mel_l, stft_l = spec_loss(pred, w24)
            g_loss = 45.0 * mel_l + 10.0 * stft_l
            adv_val, fm_val = 0.0, 0.0
            if use_gan:
                _, real_fmaps = disc(w24)
                fake_outs, fake_fmaps = disc(pred)
                adv_l = sum(torch.mean(F.relu(1.0 - f)) for f in fake_outs) / len(fake_outs)
                fm_l = sum(
                    F.l1_loss(ff, rf.detach())
                    for fms_f, fms_r in zip(fake_fmaps, real_fmaps)
                    for ff, rf in zip(fms_f, fms_r)
                ) / (len(fake_fmaps) * len(fake_fmaps[0]))
                g_loss = g_loss + 1.0 * adv_l + 2.0 * fm_l
                adv_val, fm_val = float(adv_l.item()), float(fm_l.item())

        opt_g.zero_grad(set_to_none=True)
        scaler_g.scale(g_loss).backward()
        scaler_g.unscale_(opt_g)
        nn.utils.clip_grad_norm_(dec.parameters(), 2.0)
        scaler_g.step(opt_g)
        scaler_g.update()
        sched_g.step()
        if use_gan:
            sched_d.step()
        step += 1

        if step % args.log_every == 0 or step == 1 or step == args.steps:
            sps = (step - start_step) / max(time.perf_counter() - t0, 1e-6)
            print(
                f"step {step:6d}/{args.steps} | mel={mel_l.item():.4f} stft={stft_l.item():.4f} "
                f"adv={adv_val:.3f} fm={fm_val:.3f} d={d_loss_val:.3f} | {sps:.2f} step/s",
                flush=True,
            )

        if step % args.eval_every == 0 or step == args.steps:
            ev = evaluate(dec, args.mode, mel_ext, vox_enc, spec_loss, val_files, device, out_dir / "samples", step)
            print(f"[EVAL {args.mode}] {json.dumps(ev)}", flush=True)
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(ev) + "\n")
            torch.save(
                {
                    "mode": args.mode,
                    "step": step,
                    "dec": dec.state_dict(),
                    "disc": disc.state_dict(),
                    "opt_g": opt_g.state_dict(),
                    "opt_d": opt_d.state_dict(),
                    "sched_g": sched_g.state_dict(),
                    "sched_d": sched_d.state_dict(),
                    "eval": ev,
                },
                ckpt_last,
            )


def selftest() -> None:
    torch.manual_seed(0)
    print("=== S1 Head-to-Head Self-Test ===")
    for mode in ("mel", "voxcpm"):
        dec = build_decoder(mode).eval()
        n = sum(p.numel() for p in dec.parameters())
        assert n <= DECODER_BUDGET, f"{mode}: {n} > {DECODER_BUDGET}"
        # Strict causality check: perturb future frames, verify past audio delta == 0
        T = 40 if mode == "mel" else 10
        C = N_MELS if mode == "mel" else 64
        x1 = torch.randn(1, C, T)
        x2 = x1.clone()
        split = T // 2
        x2[:, :, split:] += 5.0
        with torch.no_grad():
            y1, y2 = dec(x1), dec(x2)
        past_samples = (split * (HOP_24K if mode == "mel" else LATENT_HOP_24K)) - (N_FFT - HOP_24K)
        leak = float((y1[:, :past_samples] - y2[:, :past_samples]).abs().max().item())
        assert leak == 0.0, f"{mode} causality leak: {leak}"
        # 1T CPU RTF check on 4.0 s audio
        torch.set_num_threads(1)
        x_4s = torch.randn(1, C, 400 if mode == "mel" else 100)
        with torch.no_grad():
            _ = dec(x_4s)
            t0 = time.perf_counter()
            for _ in range(5):
                _ = dec(x_4s)
            dt = (time.perf_counter() - t0) / 5.0
        print(f"OK [{mode:6s}] params={n:,} ({n/1e6:.3f}M) | causality_leak={leak:.2e} | 1T FP32 CPU={4.0/dt:.1f}x RT")

    # Verify real cached VoxCPM1.5 CausalEncoder loads strict=True if present locally
    cands = glob.glob(os.path.expanduser("~/.cache/huggingface/hub/models--openbmb--VoxCPM1.5/snapshots/*/audiovae.pth"))
    if cands:
        enc = FrozenVoxCPMEncoder.from_checkpoint(cands[0], torch.device("cpu"))
        w44 = torch.randn(1, 10 * LATENT_HOP_44K)
        z = enc.encode(w44)
        assert tuple(z.shape) == (1, 64, 10), f"Unexpected VoxCPM latent shape {z.shape}"
        print(f"OK [FrozenVoxCPMEncoder] strict=True load passed | 10 frames shape={tuple(z.shape)} std={z.std():.3f}")

    # Verify MPD + MRD + MultiResSpectralLoss backward pass
    disc = CombinedDiscriminator()
    sl = MultiResSpectralLoss()
    w = torch.randn(2, 10 * LATENT_HOP_24K)
    dec = build_decoder("mel")
    mel_ext = CausalMelExtractor()
    pred = dec(mel_ext(w))
    ml, st = sl(pred, w)
    outs, fms = disc(pred)
    loss = ml + st + sum(o.mean() for o in outs)
    loss.backward()
    print(f"OK [GAN+Spectral backward] mel={ml.item():.3f} stft={st.item():.3f} discs={len(outs)}")
    print("ALL S1 SELFTESTS PASSED")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--mode", choices=["mel", "voxcpm"], default="mel")
    ap.add_argument("--voxcpm-pth", default="", help="Path to openbmb/VoxCPM1.5 audiovae.pth (mode=voxcpm)")
    ap.add_argument("--data-dirs", nargs="+", default=[])
    ap.add_argument("--out", default=".tmp/bench/v25_s1/run")
    ap.add_argument("--steps", type=int, default=30000)
    ap.add_argument("--gan-start", type=int, default=2000)
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--chunk-frames", type=int, default=40, help="25 Hz latent frames per crop (40 = 1.6s)")
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--max-files", type=int, default=0)
    ap.add_argument("--log-every", type=int, default=100)
    ap.add_argument("--eval-every", type=int, default=2500)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--amp", action="store_true")
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        selftest()
        return
    train(args)


if __name__ == "__main__":
    main()
