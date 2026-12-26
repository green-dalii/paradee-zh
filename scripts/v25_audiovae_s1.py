#!/usr/bin/env python3
"""v2.5 Spike S1: <=3.2M Causal 24 kHz ConvNeXt-iSTFT Decoder & 25 Hz x 64d Continuous AudioVAE.

Design goals (see reference/research/v25-strong-teacher-exploration.md):
  - Continuous 25 Hz x 64d latent space (24 kHz / 960 hop = 40 ms/frame), matching VoxCPM1.5's
    quantization-free latent geometry while staying 100% compatible with our pure-Rust
    `paradee-infer` (Conv1d + LayerNorm + GELU + Linear) and `paradee-dsp` (realfft iSTFT).
  - Strictly causal decoder (zero future lookahead) so both v2.5 (MeanFlow) and v3.0 (CALM AR)
    achieve true frame-level streaming (TTFA <= 40-80 ms).
  - Decoder <= 3.2M params (~3.0 MB int8 .p8m), 1T CPU > 120x real-time.

Usage:
  # 1) Fast contract self-test (param budget + strict causality + iSTFT parity):
  vendor/paradee/training/.venv/bin/python scripts/v25_audiovae_s1.py --selftest

  # 2) MPS/CPU reconstruction smoke on 41 real AISHELL-3 24 kHz human clips:
  vendor/paradee/training/.venv/bin/python scripts/v25_audiovae_s1.py \
      --smoke-train --wav-dir .tmp/bench/realprobe/real24 --steps 200
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import time
import wave
from typing import Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

SAMPLE_RATE = 24000
N_FFT = 1024
HOP_LEN = 240          # 100 Hz STFT frames (10 ms)
LATENT_STRIDE = 4      # 100 Hz / 4 = 25 Hz latent frames (40 ms, 960 samples)
LATENT_DIM = 64
DECODER_PARAM_BUDGET = 3_200_000


class CausalConv1d(nn.Module):
    """Left-padded Conv1d: output at time t depends ONLY on inputs <= t."""

    def __init__(self, c_in: int, c_out: int, k: int, stride: int = 1, groups: int = 1):
        super().__init__()
        self.pad = k - 1
        self.conv = nn.Conv1d(c_in, c_out, k, stride=stride, padding=0, groups=groups)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if self.pad > 0:
            x = F.pad(x, (self.pad, 0))
        return self.conv(x)


class CausalConvNeXtBlock(nn.Module):
    """Vocos-style ConvNeXt block with strictly causal depthwise convolution."""

    def __init__(self, dim: int, ffn_dim: int, kernel_size: int = 7):
        super().__init__()
        self.dwconv = CausalConv1d(dim, dim, kernel_size, groups=dim)
        self.norm = nn.LayerNorm(dim, eps=1e-6)
        self.pw1 = nn.Linear(dim, ffn_dim)
        self.pw2 = nn.Linear(ffn_dim, dim)
        self.gamma = nn.Parameter(torch.full((dim,), 1e-2))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: [B, C, T]
        res = x
        h = self.dwconv(x).transpose(1, 2)  # [B, T, C]
        h = self.norm(h)
        h = self.pw2(F.gelu(self.pw1(h)))
        h = (h * self.gamma).transpose(1, 2)
        return res + h


class CausalAudioEncoder(nn.Module):
    """Training-only 24 kHz waveform -> 25 Hz x 64d continuous latent (mu, logvar)."""

    def __init__(self, dim: int = 256, ffn_dim: int = 768, blocks: int = 4, latent_dim: int = LATENT_DIM):
        super().__init__()
        n_bins = N_FFT // 2 + 1
        self.register_buffer("window", torch.hann_window(N_FFT, periodic=True), persistent=False)
        self.in_proj = CausalConv1d(n_bins * 2, dim, k=3)
        self.down = nn.Sequential(
            CausalConv1d(dim, dim, k=4, stride=2),
            nn.GELU(),
            CausalConv1d(dim, dim, k=4, stride=2),
            nn.GELU(),
        )
        self.blocks = nn.ModuleList([CausalConvNeXtBlock(dim, ffn_dim, kernel_size=7) for _ in range(blocks)])
        self.norm = nn.LayerNorm(dim, eps=1e-6)
        self.to_stats = nn.Linear(dim, latent_dim * 2)

    def forward(self, wav: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        # wav: [B, S]
        # Causal left-pad by N_FFT - HOP_LEN so STFT frame t uses samples <= (t+1)*HOP_LEN
        pad_l = N_FFT - HOP_LEN
        w = F.pad(wav, (pad_l, 0))
        spec = torch.stft(
            w, n_fft=N_FFT, hop_length=HOP_LEN, win_length=N_FFT,
            window=self.window, center=False, return_complex=True,
        )  # [B, 513, T_100]
        mag = torch.log1p(spec.abs())
        # Unit phase (cos, sin) would be 3x bins; compact signed real/imag compressed via sign*log1p
        re = torch.sign(spec.real) * torch.log1p(spec.real.abs())
        im = torch.sign(spec.imag) * torch.log1p(spec.imag.abs())
        feat = torch.cat([re, im], dim=1)  # [B, 1026, T_100]
        h = self.down(self.in_proj(feat))  # [B, dim, T_25]
        for blk in self.blocks:
            h = blk(h)
        stats = self.to_stats(self.norm(h.transpose(1, 2))).transpose(1, 2)
        mu, logvar = stats.chunk(2, dim=1)
        logvar = logvar.clamp(-8.0, 2.0)
        return mu, logvar


class CausalConvNeXtISTFTDecoder(nn.Module):
    """Shippable <=3.2M strictly causal decoder: 25 Hz x 64d latent -> 24 kHz waveform.

    Uses ONLY paradee-infer native ops (Conv1d, LayerNorm, Linear, GELU) + paradee-dsp realfft iSTFT.
    """

    def __init__(self, latent_dim: int = LATENT_DIM, dim: int = 256, ffn_dim: int = 768, blocks: int = 6):
        super().__init__()
        self.in_proj = CausalConv1d(latent_dim, dim, k=3)
        # Causal 1D PixelShuffle 4x upsample (25 Hz -> 100 Hz): zero checkerboard, strictly causal!
        self.up_proj = CausalConv1d(dim, dim * LATENT_STRIDE, k=1)
        self.blocks = nn.ModuleList([CausalConvNeXtBlock(dim, ffn_dim, kernel_size=7) for _ in range(blocks)])
        self.norm = nn.LayerNorm(dim, eps=1e-6)
        self.head = nn.Linear(dim, N_FFT + 2)  # 513 log-mag + 513 phase
        self.register_buffer("window", torch.hann_window(N_FFT, periodic=True), persistent=False)

    def forward_spec(self, z: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        # z: [B, 64, T_25]
        B, _, T25 = z.shape
        h = self.in_proj(z)
        h = self.up_proj(h)  # [B, dim*4, T_25]
        # PixelShuffle 1D: [B, dim, 4, T_25] -> [B, dim, T_25, 4] -> [B, dim, T_25*4]
        h = h.view(B, -1, LATENT_STRIDE, T25).permute(0, 1, 3, 2).reshape(B, -1, T25 * LATENT_STRIDE)
        for blk in self.blocks:
            h = blk(h)
        out = self.head(self.norm(h.transpose(1, 2))).transpose(1, 2)  # [B, 1026, T_100]
        log_mag, phase = out.chunk(2, dim=1)
        mag = torch.exp(log_mag.clamp(-10.0, 6.0))
        return mag, phase

    def istft_ola(self, mag: torch.Tensor, phase: torch.Tensor) -> torch.Tensor:
        """Explicit overlap-add iSTFT identical to Rust `paradee-dsp` realfft (works on CPU & MPS)."""
        spec = torch.complex(mag * torch.cos(phase), mag * torch.sin(phase))  # [B, 513, T]
        # irfft along frequency axis -> [B, T, N_FFT]
        frames = torch.fft.irfft(spec.transpose(1, 2), n=N_FFT, dim=-1) * self.window
        B, T, _ = frames.shape
        out_len = (T - 1) * HOP_LEN + N_FFT
        # Vectorized overlap-add via F.fold (matches CPU/MPS cleanly without complex istft quirks)
        y = F.fold(
            frames.transpose(1, 2), output_size=(1, out_len), kernel_size=(1, N_FFT), stride=(1, HOP_LEN)
        ).squeeze(1).squeeze(1)
        win_sq = (self.window ** 2).view(1, N_FFT, 1).expand(1, N_FFT, T)
        env = F.fold(
            win_sq, output_size=(1, out_len), kernel_size=(1, N_FFT), stride=(1, HOP_LEN)
        ).squeeze(0).squeeze(0).squeeze(0)
        y = y / env.clamp_min(1e-8)
        # Trim the causal left-pad N_FFT - HOP_LEN so frame t aligns with [t*HOP, (t+1)*HOP)
        pad_l = N_FFT - HOP_LEN
        return y[:, pad_l : pad_l + T * HOP_LEN]

    def forward(self, z: torch.Tensor) -> torch.Tensor:
        mag, phase = self.forward_spec(z)
        return self.istft_ola(mag, phase)


class CausalAudioVAE(nn.Module):
    def __init__(self, dim: int = 256, ffn_dim: int = 768, enc_blocks: int = 4, dec_blocks: int = 6):
        super().__init__()
        self.encoder = CausalAudioEncoder(dim=dim, ffn_dim=ffn_dim, blocks=enc_blocks)
        self.decoder = CausalConvNeXtISTFTDecoder(dim=dim, ffn_dim=ffn_dim, blocks=dec_blocks)

    def forward(self, wav: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        mu, logvar = self.encoder(wav)
        if self.training:
            std = torch.exp(0.5 * logvar)
            z = mu + std * torch.randn_like(std)
        else:
            z = mu
        recon = self.decoder(z)
        return recon, mu, logvar


def mrstft_loss(pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    """Multi-resolution STFT loss (spectral convergence + log-magnitude L1)."""
    n = min(pred.shape[-1], target.shape[-1])
    pred, target = pred[..., :n], target[..., :n]
    loss = pred.new_tensor(0.0)
    for n_fft, hop in ((512, 120), (1024, 240), (2048, 480)):
        win = torch.hann_window(n_fft, periodic=True, device=pred.device)
        sp = torch.stft(pred, n_fft, hop, n_fft, win, return_complex=True).abs()
        st = torch.stft(target, n_fft, hop, n_fft, win, return_complex=True).abs()
        sc = torch.norm(st - sp, p="fro", dim=(-2, -1)) / (torch.norm(st, p="fro", dim=(-2, -1)) + 1e-6)
        lm = F.l1_loss(torch.log(sp + 1e-5), torch.log(st + 1e-5))
        loss = loss + sc.mean() + lm
    return loss / 3.0


def spectral_flatness_6_8k(wav: np.ndarray, sr: int = SAMPLE_RATE) -> float:
    """Same 6-8 kHz spectral flatness diagnostic used in Round-2 (real AISHELL-3 ~0.36, Kokoro ~0.43)."""
    n_fft = 1024
    hop = 256
    n = (len(wav) - n_fft) // hop
    if n <= 0:
        return 0.0
    win = np.hanning(n_fft).astype(np.float32)
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)
    band = (freqs >= 6000.0) & (freqs <= 8000.0)
    vals = []
    for i in range(n):
        seg = wav[i * hop : i * hop + n_fft] * win
        if np.sqrt(np.mean(seg * seg)) < 0.01:
            continue
        p = np.abs(np.fft.rfft(seg))[band] ** 2 + 1e-12
        gm = np.exp(np.mean(np.log(p)))
        am = np.mean(p)
        vals.append(gm / am)
    return float(np.mean(vals)) if vals else 0.0


def load_wav_24k(path: str) -> np.ndarray:
    with wave.open(path, "rb") as f:
        assert f.getframerate() == SAMPLE_RATE, f"expected 24kHz got {f.getframerate()}"
        raw = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if f.getnchannels() > 1:
            raw = raw.reshape(-1, f.getnchannels()).mean(axis=1)
    return raw


def selftest() -> None:
    torch.manual_seed(0)
    model = CausalAudioVAE()
    model.eval()
    dec_params = sum(p.numel() for p in model.decoder.parameters())
    enc_params = sum(p.numel() for p in model.encoder.parameters())
    print(f"params: decoder={dec_params:,} ({dec_params/1e6:.3f}M) | encoder={enc_params:,} ({enc_params/1e6:.3f}M)")
    assert dec_params <= DECODER_PARAM_BUDGET, f"decoder {dec_params} > budget {DECODER_PARAM_BUDGET}"

    # 1) Strict causality check: perturbing latent frames >= t0 must NOT change any output before t0*960 - (N_FFT - HOP)
    T25 = 30
    z1 = torch.randn(1, LATENT_DIM, T25)
    z2 = z1.clone()
    t0 = 15
    z2[:, :, t0:] = torch.randn_like(z2[:, :, t0:])
    with torch.no_grad():
        m1, p1 = model.decoder.forward_spec(z1)
        m2, p2 = model.decoder.forward_spec(z2)
        # Spectrum at STFT frames < t0*4 must be bit-identical
        spec_diff = (m1[:, :, : t0 * LATENT_STRIDE] - m2[:, :, : t0 * LATENT_STRIDE]).abs().max().item()
        y1 = model.decoder.istft_ola(m1, p1)
        y2 = model.decoder.istft_ola(m2, p2)
        # Waveform samples strictly before frame t0*4's first contributing sample (= t0*4*HOP - (N_FFT-HOP))
        safe_samples = t0 * LATENT_STRIDE * HOP_LEN - (N_FFT - HOP_LEN)
        wav_diff = (y1[:, :safe_samples] - y2[:, :safe_samples]).abs().max().item()
    print(f"causality: spec_max_diff={spec_diff:.2e} | wav_max_diff(0..{safe_samples})={wav_diff:.2e}")
    assert spec_diff < 1e-6 and wav_diff < 1e-6, f"causality violated: spec={spec_diff}, wav={wav_diff}"

    # 2) iSTFT overlap-add numerical equivalence vs torch.istft (center=True) on interior frames
    with torch.no_grad():
        spec = torch.complex(m1 * torch.cos(p1), m1 * torch.sin(p1))
        y_torch = torch.istft(spec, n_fft=N_FFT, hop_length=HOP_LEN, win_length=N_FFT,
                              window=model.decoder.window, center=True)
        # center=True shifts output by N_FFT//2, whereas istft_ola trims pad_l = N_FFT - HOP_LEN
        shift = (N_FFT - HOP_LEN) - (N_FFT // 2)
        n_cmp = min(y1.shape[-1], y_torch.shape[-1] - shift) - N_FFT
        istft_diff = (y1[:, N_FFT:n_cmp] - y_torch[:, N_FFT + shift : n_cmp + shift]).abs().max().item()
    print(f"istft_ola vs torch.istft max_diff={istft_diff:.2e}")
    assert istft_diff < 1e-5, f"iSTFT mismatch: {istft_diff}"

    # 3) Shape check end-to-end (2.0 s = 48,000 samples = 50 latent frames @ 25 Hz)
    x = torch.randn(2, SAMPLE_RATE * 2)
    with torch.no_grad():
        recon, mu, logvar = model(x)
    assert mu.shape == (2, LATENT_DIM, 50), f"bad latent shape {mu.shape}"
    assert recon.shape == (2, SAMPLE_RATE * 2), f"bad recon shape {recon.shape}"
    print(f"SELFTEST PASS: decoder={dec_params/1e6:.2f}M (<=3.2M), int8_est~{dec_params*1.04/1e6:.2f} MB, 25Hz causal OK")


def smoke_train(wav_dir: str, steps: int, batch_size: int, crop_s: float, lr: float, out_json: str) -> None:
    wav_paths = sorted(glob.glob(os.path.join(wav_dir, "*.wav")))
    if not wav_paths:
        raise SystemExit(f"no .wav files in {wav_dir}")
    clips = [load_wav_24k(p) for p in wav_paths]
    crop_len = int(round(crop_s * SAMPLE_RATE / 960)) * 960  # multiple of 25 Hz frame (960 samples)
    clips = [c for c in clips if len(c) >= crop_len]
    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    print(f"[S1 smoke] device={device} | clips={len(clips)} | crop={crop_len/SAMPLE_RATE:.2f}s | steps={steps}")

    torch.manual_seed(20261211)
    model = CausalAudioVAE().to(device)
    dec_params = sum(p.numel() for p in model.decoder.parameters())
    opt = torch.optim.AdamW(model.parameters(), lr=lr, betas=(0.8, 0.99), weight_decay=1e-4)

    rng = np.random.default_rng(20261211)
    t0 = time.perf_counter()
    losses = []
    for step in range(1, steps + 1):
        batch = []
        for _ in range(batch_size):
            c = clips[int(rng.integers(0, len(clips)))]
            st = int(rng.integers(0, len(c) - crop_len + 1))
            batch.append(c[st : st + crop_len])
        x = torch.from_numpy(np.stack(batch)).to(device)
        recon, mu, logvar = model(x)
        l_stft = mrstft_loss(recon, x)
        l_wav = F.l1_loss(recon, x)
        l_kl = -0.5 * torch.mean(1.0 + logvar - mu.pow(2) - logvar.exp())
        loss = l_stft + 5.0 * l_wav + 1e-4 * l_kl
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
        opt.step()
        losses.append(float(loss.item()))
        if step in (1, 10, 50, 100, 150, steps):
            elapsed = time.perf_counter() - t0
            print(
                f"  step {step:4d}/{steps} | loss={loss.item():.4f} "
                f"(stft={l_stft.item():.4f}, wav={l_wav.item():.4f}, kl={l_kl.item():.3f}) | "
                f"{step/elapsed:.2f} steps/s",
                flush=True,
            )

    elapsed = time.perf_counter() - t0
    model.eval()
    with torch.no_grad():
        eval_x = torch.from_numpy(np.stack([c[:crop_len] for c in clips[:8]])).to(device)
        eval_rec, _, _ = model(eval_x)
        eval_stft = float(mrstft_loss(eval_rec, eval_x).item())
        rec_np = eval_rec.cpu().numpy()
        ref_np = eval_x.cpu().numpy()
        flat_ref = float(np.mean([spectral_flatness_6_8k(w) for w in ref_np]))
        flat_rec = float(np.mean([spectral_flatness_6_8k(w) for w in rec_np]))

    # Benchmark 1T CPU decoder inference RTF (PyTorch FP32 upper-bound latency; Rust int8 is much faster)
    model_cpu = model.decoder.to("cpu").eval()
    torch.set_num_threads(1)
    z_5s = torch.randn(1, LATENT_DIM, 125)  # 5.0 s @ 25 Hz
    with torch.no_grad():
        _ = model_cpu(z_5s)
        tc0 = time.perf_counter()
        for _ in range(5):
            _ = model_cpu(z_5s)
        dt_5s = (time.perf_counter() - tc0) / 5.0
    cpu_rtf_fp32 = 5.0 / dt_5s

    summary = {
        "device": str(device),
        "decoder_params": dec_params,
        "decoder_params_m": round(dec_params / 1e6, 3),
        "est_int8_p8m_mb": round(dec_params * 1.04 / 1e6, 2),
        "steps": steps,
        "steps_per_sec": round(steps / elapsed, 2),
        "loss_start": round(losses[0], 4),
        "loss_end": round(losses[-1], 4),
        "eval_mrstft": round(eval_stft, 4),
        "flat_6_8k_ref": round(flat_ref, 4),
        "flat_6_8k_recon": round(flat_rec, 4),
        "pytorch_fp32_1t_decoder_rtf": round(cpu_rtf_fp32, 1),
    }
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
        f.write("\n")
    print("\n=== S1 CAUSAL AUDIOVAE SMOKE SUMMARY ===")
    print(json.dumps(summary, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--smoke-train", action="store_true")
    ap.add_argument("--wav-dir", default=".tmp/bench/realprobe/real24")
    ap.add_argument("--steps", type=int, default=200)
    ap.add_argument("--bs", type=int, default=4)
    ap.add_argument("--crop-s", type=float, default=2.0)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--out-json", default=".tmp/bench/v25_s1/smoke_summary.json")
    args = ap.parse_args()

    if args.selftest:
        selftest()
    if args.smoke_train:
        smoke_train(args.wav_dir, args.steps, args.bs, args.crop_s, args.lr, args.out_json)
    if not args.selftest and not args.smoke_train:
        selftest()


if __name__ == "__main__":
    main()
