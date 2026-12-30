#!/usr/bin/env python3
"""Paradee v2.5 S3 Acoustic Model: ~9.8M Bilingual Flow-Matching TTS (Phoneme -> 93.75Hz 100-Mel).

First-principles architecture tailored for pure-Rust `paradee-infer` edge deployment:
  - Input:  exact 178-slot `configs/config_zh.json` phoneme IDs `[0, p_1, ..., p_L, 0]` (zero OOV,
            Mandarin + English + intra-sentence Code-Switching unified in one phoneme space).
  - Target: exact `charactr/vocos-mel-24khz` 93.75Hz 100-Mel (hop=256, n_fft=1024, 24kHz),
            normalized to zero mean / unit variance.
  - Alignment: Joint Monotonic Alignment Search (MAS, C-accelerated) with annealed diagonal prior
               for first 1,500 steps -> exact durations for every Mandarin/English phoneme.
  - Conditioning: TextEncoder (6x RoPE-Conformer, dim=256) + DurationPredictor (3x ConvNeXt)
                  + 3-channel sub-phoneme relative position encoding (`[k/d, (d-1-k)/d, log(d+1)/4]`).
  - Decoder: U-Net Conv-DiT Optimal-Transport Flow Matching (93.75Hz -> 46.875Hz -> 23.44Hz -> 46.875Hz -> 93.75Hz)
             with AdaLN-Zero, RoPE Multi-Head Attention, Sway time sampling, and 10% CFG dropout.
  - Inference: Deterministic seeded x0, Matcha temperature scaling (tau=0.667), Sway-Euler / Midpoint ODE.

100% pure-Rust compatible ops: Embedding, Conv1d, dwconv1d, Linear, LayerNorm, GELU, SiLU, RoPE Attention.
Zero GPL, zero external forced aligner, single unified bilingual voice (`V7c`).
"""
from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parent.parent.parent


# ---------------------------------------------------------------------------
# 1. C-Accelerated Exact Monotonic Alignment Search (MAS)
# ---------------------------------------------------------------------------
_MAS_C_SRC = r"""
#include <math.h>
#include <stddef.h>
void maximum_path_batch(
    int B, int L_max, int T_max,
    const float* values,
    const int* l_lens,
    const int* t_lens,
    int* paths,
    float* q_buf
) {
    const float NEG_INF = -1e9f;
    for (int b = 0; b < B; ++b) {
        int L = l_lens[b];
        int T = t_lens[b];
        const float* val = values + (size_t)b * L_max * T_max;
        int* path = paths + (size_t)b * L_max * T_max;
        float* Q = q_buf;

        for (int i = 0; i < L; ++i) {
            for (int j = 0; j < T; ++j) {
                Q[i * T + j] = NEG_INF;
            }
        }
        Q[0] = val[0];
        for (int j = 1; j < T; ++j) {
            int max_i = j < L ? j : L - 1;
            int min_i = L - (T - j);
            if (min_i < 0) min_i = 0;
            for (int i = min_i; i <= max_i; ++i) {
                float v_cur = Q[i * T + (j - 1)];
                float v_prev = (i > 0) ? Q[(i - 1) * T + (j - 1)] : NEG_INF;
                float best = v_prev > v_cur ? v_prev : v_cur;
                Q[i * T + j] = best + val[i * T_max + j];
            }
        }
        int idx = L - 1;
        for (int j = T - 1; j >= 0; --j) {
            path[idx * T_max + j] = 1;
            if (j > 0 && idx > 0) {
                if (idx == j || Q[(idx - 1) * T + (j - 1)] >= Q[idx * T + (j - 1)]) {
                    idx -= 1;
                }
            }
        }
    }
}
"""

_MAS_LIB = None


def _get_mas_lib():
    global _MAS_LIB
    if _MAS_LIB is not None:
        return _MAS_LIB
    for base in (ROOT / ".tmp", Path(tempfile.gettempdir())):
        try:
            cache_dir = base / "paradee_v25_mas"
            cache_dir.mkdir(parents=True, exist_ok=True)
            so_path = cache_dir / "libmas.so"
            if not so_path.exists():
                c_path = cache_dir / "mas.c"
                c_path.write_text(_MAS_C_SRC)
                cmd = ["cc", "-O3", "-shared", "-fPIC", str(c_path), "-o", str(so_path)]
                subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            lib = ctypes.CDLL(str(so_path))
            lib.maximum_path_batch.argtypes = [
                ctypes.c_int, ctypes.c_int, ctypes.c_int,
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                ctypes.c_void_p, ctypes.c_void_p,
            ]
            _MAS_LIB = lib
            return _MAS_LIB
        except Exception:
            continue
    _MAS_LIB = False
    return _MAS_LIB


def maximum_path_python(neg_cent: np.ndarray, l_lens: np.ndarray, t_lens: np.ndarray) -> np.ndarray:
    """Reference exact MAS DP (slow pure Python, used for selftest verification & fallback)."""
    B, L_max, T_max = neg_cent.shape
    paths = np.zeros((B, L_max, T_max), dtype=np.int32)
    NEG_INF = -1e9
    for b in range(B):
        L, T = int(l_lens[b]), int(t_lens[b])
        val = neg_cent[b]
        Q = np.full((L, T), NEG_INF, dtype=np.float32)
        Q[0, 0] = val[0, 0]
        for j in range(1, T):
            max_i = min(j, L - 1)
            min_i = max(0, L - (T - j))
            for i in range(min_i, max_i + 1):
                v_cur = Q[i, j - 1]
                v_prev = Q[i - 1, j - 1] if i > 0 else NEG_INF
                Q[i, j] = (v_prev if v_prev > v_cur else v_cur) + val[i, j]
        idx = L - 1
        for j in range(T - 1, -1, -1):
            paths[b, idx, j] = 1
            if j > 0 and idx > 0:
                if idx == j or Q[idx - 1, j - 1] >= Q[idx, j - 1]:
                    idx -= 1
    return paths


@torch.no_grad()
def monotonic_alignment_search(
    neg_cent: torch.Tensor, l_lens: torch.Tensor, t_lens: torch.Tensor
) -> torch.Tensor:
    """Exact MAS: returns binary alignment `[B, L, T]` on neg_cent's device (float32)."""
    dev = neg_cent.device
    B, L_max, T_max = neg_cent.shape
    val_np = np.ascontiguousarray(neg_cent.detach().float().cpu().numpy(), dtype=np.float32)
    l_np = np.ascontiguousarray(l_lens.detach().cpu().numpy(), dtype=np.int32)
    t_np = np.ascontiguousarray(t_lens.detach().cpu().numpy(), dtype=np.int32)

    lib = _get_mas_lib()
    if lib:
        paths = np.zeros((B, L_max, T_max), dtype=np.int32)
        q_buf = np.empty(L_max * T_max, dtype=np.float32)
        lib.maximum_path_batch(
            B, L_max, T_max,
            val_np.ctypes.data, l_np.ctypes.data, t_np.ctypes.data,
            paths.ctypes.data, q_buf.ctypes.data,
        )
    else:
        paths = maximum_path_python(val_np, l_np, t_np)
    return torch.from_numpy(paths).to(device=dev, dtype=torch.float32)


# ---------------------------------------------------------------------------
# 2. Core Building Blocks (100% pure-Rust `paradee-infer` friendly ops)
# ---------------------------------------------------------------------------
def apply_rope(q: torch.Tensor, k: torch.Tensor, base: float = 10000.0) -> tuple[torch.Tensor, torch.Tensor]:
    """Rotary Positional Embedding on q, k of shape `[B, H, T, D_h]`."""
    T, dh = q.shape[2], q.shape[3]
    half = dh // 2
    freqs = 1.0 / (base ** (torch.arange(0, half, device=q.device, dtype=torch.float32) / half))
    pos = torch.arange(T, device=q.device, dtype=torch.float32)
    ang = torch.outer(pos, freqs)  # [T, half]
    cos = ang.cos()[None, None, :, :].to(q.dtype)
    sin = ang.sin()[None, None, :, :].to(q.dtype)

    def rot(x):
        x1, x2 = x[..., :half], x[..., half:]
        return torch.cat([x1 * cos - x2 * sin, x1 * sin + x2 * cos], dim=-1)

    return rot(q), rot(k)


class RoPESelfAttention(nn.Module):
    def __init__(self, dim: int, heads: int, dropout: float = 0.0):
        super().__init__()
        assert dim % heads == 0
        self.heads = heads
        self.dh = dim // heads
        self.qkv = nn.Linear(dim, dim * 3)
        self.proj = nn.Linear(dim, dim)
        self.dropout = dropout

    def forward(self, x: torch.Tensor, pad_mask: Optional[torch.Tensor] = None) -> torch.Tensor:
        # x: [B, T, C]; pad_mask: [B, T] bool (True = valid, False = pad)
        B, T, C = x.shape
        qkv = self.qkv(x).view(B, T, 3, self.heads, self.dh).permute(2, 0, 3, 1, 4)
        q, k, v = qkv[0], qkv[1], qkv[2]
        q, k = apply_rope(q, k)
        attn_mask = None
        if pad_mask is not None:
            # SDPA bool mask: True = attend, False = mask out
            # Ensure padded queries still have at least 1 unmasked key to avoid NaN softmax
            key_ok = pad_mask[:, None, None, :]  # [B, 1, 1, T]
            attn_mask = key_ok.expand(B, 1, T, T)
        out = F.scaled_dot_product_attention(
            q, k, v, attn_mask=attn_mask, dropout_p=self.dropout if self.training else 0.0
        )
        out = out.transpose(1, 2).contiguous().view(B, T, C)
        return self.proj(out)


class ConformerTextBlock(nn.Module):
    """RoPE Self-Attention + Depthwise Conv + SwiGLU/GELU FFN for phoneme encoder."""
    def __init__(self, dim: int, heads: int = 4, ffn: int = 768, conv_k: int = 5, dropout: float = 0.1):
        super().__init__()
        self.norm1 = nn.LayerNorm(dim, eps=1e-6)
        self.attn = RoPESelfAttention(dim, heads, dropout=dropout)
        self.norm_c = nn.LayerNorm(dim, eps=1e-6)
        self.dwconv = nn.Conv1d(dim, dim, kernel_size=conv_k, padding=conv_k // 2, groups=dim)
        self.pwconv = nn.Linear(dim, dim)
        self.norm2 = nn.LayerNorm(dim, eps=1e-6)
        self.ff1 = nn.Linear(dim, ffn)
        self.ff2 = nn.Linear(ffn, dim)
        self.drop = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        # x: [B, T, C], mask: [B, T] bool
        mf = mask.unsqueeze(-1).to(x.dtype)
        x = x + self.drop(self.attn(self.norm1(x), pad_mask=mask))
        x = x * mf
        c = self.norm_c(x).transpose(1, 2)
        c = self.dwconv(c * mf.transpose(1, 2)).transpose(1, 2)
        x = x + self.drop(self.pwconv(F.gelu(c)))
        x = x * mf
        x = x + self.drop(self.ff2(self.drop(F.gelu(self.ff1(self.norm2(x))))))
        return x * mf


class TextEncoder(nn.Module):
    def __init__(
        self,
        n_token: int = 178,
        dim: int = 256,
        layers: int = 6,
        heads: int = 4,
        ffn: int = 768,
        mel_dim: int = 100,
        char_vocab_size: int = 0,
        char_dim: int = 64,
    ):
        super().__init__()
        self.emb = nn.Embedding(n_token, dim)
        self.has_char = char_vocab_size > 0
        if self.has_char:
            self.char_emb = nn.Embedding(char_vocab_size, char_dim)
            self.char_proj = nn.Linear(char_dim, dim, bias=False)
            nn.init.normal_(self.char_emb.weight, mean=0.0, std=0.02)
            nn.init.normal_(self.char_proj.weight, mean=0.0, std=0.02)
        self.blocks = nn.ModuleList([ConformerTextBlock(dim, heads=heads, ffn=ffn, conv_k=5) for _ in range(layers)])
        self.norm_out = nn.LayerNorm(dim, eps=1e-6)
        self.prior_proj = nn.Linear(dim, mel_dim)

    def forward(
        self,
        token_ids: torch.Tensor,
        mask: torch.Tensor,
        char_ids: Optional[torch.Tensor] = None,
        char_drop_prob: float = 0.0,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        # token_ids: [B, L], mask: [B, L] bool -> h: [B, C, L], mu: [B, 100, L]
        mf = mask.unsqueeze(-1).to(self.emb.weight.dtype)
        x = self.emb(token_ids)
        if self.has_char and char_ids is not None:
            ce = self.char_proj(self.char_emb(char_ids))
            if self.training and char_drop_prob > 0.0:
                keep = (torch.rand(token_ids.shape[0], 1, 1, device=token_ids.device) >= char_drop_prob).to(ce.dtype)
                ce = ce * keep
            x = x + ce
        x = x * mf
        for blk in self.blocks:
            x = blk(x, mask)
        x = self.norm_out(x) * mf
        mu = self.prior_proj(x).transpose(1, 2) * mask.unsqueeze(1).to(x.dtype)
        return x.transpose(1, 2), mu


class ConvNeXtBlock1d(nn.Module):
    def __init__(self, dim: int, ffn: int, k: int = 5, dropout: float = 0.1):
        super().__init__()
        self.dwconv = nn.Conv1d(dim, dim, kernel_size=k, padding=k // 2, groups=dim)
        self.norm = nn.LayerNorm(dim, eps=1e-6)
        self.pw1 = nn.Linear(dim, ffn)
        self.pw2 = nn.Linear(ffn, dim)
        self.drop = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor, mask_c: torch.Tensor) -> torch.Tensor:
        # x: [B, C, L], mask_c: [B, 1, L]
        h = self.dwconv(x * mask_c).transpose(1, 2)
        h = self.pw2(self.drop(F.gelu(self.pw1(self.norm(h))))).transpose(1, 2)
        return (x + h) * mask_c


class DurationPredictor(nn.Module):
    def __init__(self, dim: int = 256, ffn: int = 512, layers: int = 3, global_attn_layers: int = 0, heads: int = 4):
        super().__init__()
        self.global_blocks = nn.ModuleList(
            [ConformerTextBlock(dim, heads=heads, ffn=ffn, conv_k=5, dropout=0.1) for _ in range(global_attn_layers)]
        )
        conv_layers = max(1, layers - global_attn_layers) if global_attn_layers > 0 else layers
        self.blocks = nn.ModuleList([ConvNeXtBlock1d(dim, ffn=ffn, k=5, dropout=0.1) for _ in range(conv_layers)])
        self.norm = nn.LayerNorm(dim, eps=1e-6)
        self.out = nn.Linear(dim, 1)

    def forward(self, h: torch.Tensor, mask_c: torch.Tensor) -> torch.Tensor:
        # h: [B, C, L], mask_c: [B, 1, L] -> log_dur: [B, L]
        x = h * mask_c
        if len(self.global_blocks) > 0:
            mask_b = mask_c.squeeze(1) > 0.5
            xt = x.transpose(1, 2)
            for gblk in self.global_blocks:
                xt = gblk(xt, mask_b)
            x = xt.transpose(1, 2) * mask_c
        for blk in self.blocks:
            x = blk(x, mask_c)
        x = self.norm(x.transpose(1, 2))
        return self.out(x).squeeze(-1) * mask_c.squeeze(1)


class SinusoidalTimeEmb(nn.Module):
    def __init__(self, dim: int = 256, freq_dim: int = 128):
        super().__init__()
        self.freq_dim = freq_dim
        self.mlp = nn.Sequential(
            nn.Linear(freq_dim, dim),
            nn.SiLU(),
            nn.Linear(dim, dim),
        )

    def forward(self, t: torch.Tensor) -> torch.Tensor:
        # t: [B] in [0, 1]
        half = self.freq_dim // 2
        freqs = torch.exp(-math.log(10000.0) * torch.arange(half, device=t.device, dtype=torch.float32) / half)
        ang = t.float().unsqueeze(1) * freqs.unsqueeze(0) * 1000.0
        emb = torch.cat([ang.sin(), ang.cos()], dim=-1).to(self.mlp[0].weight.dtype)
        return self.mlp(emb)


class AdaLNConvNeXtBlock(nn.Module):
    """Time-conditioned ConvNeXt block with AdaLN-Zero (fast full/half-res acoustic synthesis)."""
    def __init__(self, dim: int, ffn: int, t_dim: int = 256, k: int = 7, dropout: float = 0.05):
        super().__init__()
        self.dwconv = nn.Conv1d(dim, dim, kernel_size=k, padding=k // 2, groups=dim)
        self.norm = nn.LayerNorm(dim, eps=1e-6, elementwise_affine=False)
        self.ada = nn.Linear(t_dim, dim * 3)
        nn.init.zeros_(self.ada.weight)
        nn.init.zeros_(self.ada.bias)
        self.pw1 = nn.Linear(dim, ffn)
        self.pw2 = nn.Linear(ffn, dim)
        self.drop = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor, t_emb: torch.Tensor, mask_c: torch.Tensor) -> torch.Tensor:
        # x: [B, C, T], t_emb: [B, t_dim], mask_c: [B, 1, T]
        shift, scale, gate = self.ada(F.silu(t_emb)).chunk(3, dim=-1)  # [B, C]
        h = self.dwconv(x * mask_c).transpose(1, 2)  # [B, T, C]
        h = self.norm(h) * (1.0 + scale.unsqueeze(1)) + shift.unsqueeze(1)
        h = self.pw2(self.drop(F.gelu(self.pw1(h))))
        h = (h * gate.unsqueeze(1)).transpose(1, 2)
        return (x + h) * mask_c


class AdaLNRoPEAttnBlock(nn.Module):
    """Time-conditioned RoPE Self-Attention + FFN (half/quarter-res prosody & global context)."""
    def __init__(self, dim: int, heads: int, ffn: int, t_dim: int = 256, conv_k: int = 0, dropout: float = 0.05):
        super().__init__()
        self.norm1 = nn.LayerNorm(dim, eps=1e-6, elementwise_affine=False)
        self.attn = RoPESelfAttention(dim, heads, dropout=dropout)
        self.has_conv = conv_k > 0
        if self.has_conv:
            self.dwconv = nn.Conv1d(dim, dim, kernel_size=conv_k, padding=conv_k // 2, groups=dim)
            self.conv_norm = nn.LayerNorm(dim, eps=1e-6)
        self.norm2 = nn.LayerNorm(dim, eps=1e-6, elementwise_affine=False)
        self.ff1 = nn.Linear(dim, ffn)
        self.ff2 = nn.Linear(ffn, dim)
        self.ada = nn.Linear(t_dim, dim * 6)
        nn.init.zeros_(self.ada.weight)
        nn.init.zeros_(self.ada.bias)
        self.drop = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor, t_emb: torch.Tensor, mask_c: torch.Tensor) -> torch.Tensor:
        # x: [B, C, T], mask_c: [B, 1, T]
        s1, sc1, g1, s2, sc2, g2 = self.ada(F.silu(t_emb)).chunk(6, dim=-1)
        mask_b = mask_c.squeeze(1) > 0.5
        xt = x.transpose(1, 2)  # [B, T, C]
        h = self.norm1(xt) * (1.0 + sc1.unsqueeze(1)) + s1.unsqueeze(1)
        xt = xt + self.drop(self.attn(h, pad_mask=mask_b)) * g1.unsqueeze(1)
        xt = xt * mask_c.transpose(1, 2)
        if self.has_conv:
            c = self.dwconv(xt.transpose(1, 2) * mask_c).transpose(1, 2)
            xt = xt + F.gelu(self.conv_norm(c)) * 0.25
            xt = xt * mask_c.transpose(1, 2)
        h2 = self.norm2(xt) * (1.0 + sc2.unsqueeze(1)) + s2.unsqueeze(1)
        xt = xt + self.drop(self.ff2(self.drop(F.gelu(self.ff1(h2))))) * g2.unsqueeze(1)
        return xt.transpose(1, 2) * mask_c


class UNetFlowDecoder(nn.Module):
    """Multi-scale U-Net Conv-DiT velocity predictor v_theta(x_t, t | mu, h, pos).
    Right-sized (~7.2M) for >=35x RT 1T CPU and <=10 MB int8 total S3 budget."""
    def __init__(self, mel_dim: int = 100, text_dim: int = 192, pos_dim: int = 32, t_dim: int = 128):
        super().__init__()
        self.time_emb = SinusoidalTimeEmb(dim=t_dim, freq_dim=96)
        in_ch = mel_dim + mel_dim + text_dim + pos_dim  # x_t + mu + h + pos = 424
        self.stem = nn.Conv1d(in_ch, 192, kernel_size=3, padding=1)

        # Level 0 (full 93.75Hz, dim=192)
        self.d0 = nn.ModuleList([AdaLNConvNeXtBlock(192, 448, t_dim, k=7) for _ in range(2)])
        self.down1 = nn.Conv1d(192, 240, kernel_size=4, stride=2, padding=1)

        # Level 1 (46.875Hz, dim=240)
        self.d1_conv = nn.ModuleList([AdaLNConvNeXtBlock(240, 560, t_dim, k=7) for _ in range(2)])
        self.d1_attn = AdaLNRoPEAttnBlock(240, heads=4, ffn=560, t_dim=t_dim)
        self.down2 = nn.Conv1d(240, 288, kernel_size=4, stride=2, padding=1)

        # Bottleneck (23.44Hz, dim=288)
        self.mid = nn.ModuleList([AdaLNRoPEAttnBlock(288, heads=6, ffn=720, t_dim=t_dim, conv_k=7) for _ in range(4)])

        # Up 1 (46.875Hz, dim=240)
        self.up2_fuse = nn.Conv1d(288 + 240, 240, kernel_size=3, padding=1)
        self.u1_conv = nn.ModuleList([AdaLNConvNeXtBlock(240, 560, t_dim, k=7) for _ in range(2)])
        self.u1_attn = AdaLNRoPEAttnBlock(240, heads=4, ffn=560, t_dim=t_dim)

        # Up 0 (93.75Hz, dim=192)
        self.up1_fuse = nn.Conv1d(240 + 192, 192, kernel_size=3, padding=1)
        self.u0 = nn.ModuleList([AdaLNConvNeXtBlock(192, 448, t_dim, k=7) for _ in range(2)])

        self.final_norm = nn.LayerNorm(192, eps=1e-6, elementwise_affine=False)
        self.final_ada = nn.Linear(t_dim, 192 * 2)
        nn.init.zeros_(self.final_ada.weight)
        nn.init.zeros_(self.final_ada.bias)
        self.final_proj = nn.Linear(192, mel_dim)
        nn.init.zeros_(self.final_proj.weight)
        nn.init.zeros_(self.final_proj.bias)

    @staticmethod
    def _downsample_mask(mask_c: torch.Tensor) -> torch.Tensor:
        # [B, 1, T] -> [B, 1, T//2], 1 if either half-frame is valid
        return F.max_pool1d(mask_c, kernel_size=2, stride=2)

    def forward(
        self,
        x_t: torch.Tensor,
        t: torch.Tensor,
        cond: torch.Tensor,
        mask_c: torch.Tensor,
    ) -> torch.Tensor:
        # x_t: [B, 100, T], cond: [B, 388, T], mask_c: [B, 1, T]
        T_orig = x_t.shape[2]
        pad_r = (4 - (T_orig % 4)) % 4
        if pad_r > 0:
            x_t = F.pad(x_t, (0, pad_r))
            cond = F.pad(cond, (0, pad_r))
            mask_c = F.pad(mask_c, (0, pad_r))

        te = self.time_emb(t)
        h0 = self.stem(torch.cat([x_t, cond], dim=1)) * mask_c
        for blk in self.d0:
            h0 = blk(h0, te, mask_c)

        m1 = self._downsample_mask(mask_c)
        h1 = self.down1(h0 * mask_c) * m1
        for blk in self.d1_conv:
            h1 = blk(h1, te, m1)
        h1 = self.d1_attn(h1, te, m1)

        m2 = self._downsample_mask(m1)
        h2 = self.down2(h1 * m1) * m2
        for blk in self.mid:
            h2 = blk(h2, te, m2)

        u1 = F.interpolate(h2, scale_factor=2.0, mode="nearest")
        u1 = self.up2_fuse(torch.cat([u1, h1], dim=1)) * m1
        for blk in self.u1_conv:
            u1 = blk(u1, te, m1)
        u1 = self.u1_attn(u1, te, m1)

        u0 = F.interpolate(u1, scale_factor=2.0, mode="nearest")
        u0 = self.up1_fuse(torch.cat([u0, h0], dim=1)) * mask_c
        for blk in self.u0:
            u0 = blk(u0, te, mask_c)

        sh, sc = self.final_ada(F.silu(te)).chunk(2, dim=-1)
        out = self.final_norm(u0.transpose(1, 2)) * (1.0 + sc.unsqueeze(1)) + sh.unsqueeze(1)
        v = self.final_proj(out).transpose(1, 2) * mask_c
        if pad_r > 0:
            v = v[:, :, :T_orig]
        return v


# ---------------------------------------------------------------------------
# 3. Full S3 Acoustic Model (TextEncoder + MAS + DurPred + Sub-Phoneme Pos + FlowDecoder)
# ---------------------------------------------------------------------------
def build_sub_phoneme_features(attn: torch.Tensor, mask_c: torch.Tensor) -> torch.Tensor:
    """Given binary alignment `attn: [B, L, T]`, build `[B, 3, T]` relative position inside each phoneme:
       ch0: k / d   (progress 0..1)
       ch1: (d-1-k) / d (remaining 1..0)
       ch2: log(d + 1) / 4.0 (phoneme duration cue)
    """
    B, L, T = attn.shape
    durs = attn.sum(dim=2).clamp_min(1.0)  # [B, L]
    # Frame index within each phoneme: cumsum along T inside active phoneme
    # Since each column t has at most one active phoneme i, compute via token index!
    tok_idx = attn.argmax(dim=1)  # [B, T]
    dur_per_frame = torch.gather(durs, 1, tok_idx)  # [B, T]
    # Start frame of each token i: exclusive cumsum of durs
    starts = torch.cumsum(durs, dim=1) - durs  # [B, L]
    start_per_frame = torch.gather(starts, 1, tok_idx)  # [B, T]
    t_grid = torch.arange(T, device=attn.device, dtype=attn.dtype).unsqueeze(0).expand(B, T)
    k = (t_grid - start_per_frame).clamp_min(0.0)
    prog = (k / dur_per_frame).clamp(0.0, 1.0)
    rem = ((dur_per_frame - 1.0 - k) / dur_per_frame).clamp(0.0, 1.0)
    logd = torch.log1p(dur_per_frame) / 4.0
    feats = torch.stack([prog, rem, logd], dim=1) * mask_c
    return feats


def durations_to_alignment(durs: torch.Tensor, max_t: Optional[int] = None) -> torch.Tensor:
    """Convert integer durations `[B, L]` (>=0) into binary alignment matrix `[B, L, T]`."""
    B, L = durs.shape
    totals = durs.sum(dim=1)
    T = int(max_t) if max_t is not None else int(totals.max().item())
    T = max(T, 1)
    ends = torch.cumsum(durs, dim=1)  # [B, L]
    starts = ends - durs
    t_grid = torch.arange(T, device=durs.device).view(1, 1, T)
    attn = ((t_grid >= starts.unsqueeze(2)) & (t_grid < ends.unsqueeze(2))).float()
    return attn


class ParadeeV25FlowTTS(nn.Module):
    def __init__(
        self,
        n_token: int = 178,
        mel_dim: int = 100,
        text_dim: int = 192,
        mel_mean: float = -5.5,
        mel_std: float = 2.5,
        sigma_min: float = 1e-4,
        arch: str = "v1",
        char_vocab_size: int = 2048,
    ):
        super().__init__()
        self.n_token = n_token
        self.mel_dim = mel_dim
        self.text_dim = text_dim
        self.sigma_min = sigma_min
        self.arch = arch
        self.char_vocab_size = char_vocab_size if arch == "v2" else 0
        self.register_buffer("mel_mean", torch.tensor(float(mel_mean)))
        self.register_buffer("mel_std", torch.tensor(float(mel_std)))

        if arch == "v2":
            self.text_enc = TextEncoder(
                n_token=n_token, dim=text_dim, layers=6, heads=4, ffn=512,
                mel_dim=mel_dim, char_vocab_size=char_vocab_size, char_dim=64,
            )
            self.dur_pred = DurationPredictor(dim=text_dim, ffn=384, layers=3, global_attn_layers=2, heads=4)
            self.dur_grad_leak = 0.35
        else:
            self.text_enc = TextEncoder(n_token=n_token, dim=text_dim, layers=5, heads=4, ffn=512, mel_dim=mel_dim)
            self.dur_pred = DurationPredictor(dim=text_dim, ffn=384, layers=3, global_attn_layers=0)
            self.dur_grad_leak = 0.15
        self.pos_proj = nn.Conv1d(3, 32, kernel_size=1)
        self.decoder = UNetFlowDecoder(mel_dim=mel_dim, text_dim=text_dim, pos_dim=32, t_dim=128)

    def normalize_mel(self, mel: torch.Tensor) -> torch.Tensor:
        return (mel - self.mel_mean) / self.mel_std

    def denormalize_mel(self, mel_n: torch.Tensor) -> torch.Tensor:
        return mel_n * self.mel_std + self.mel_mean

    def compute_loss(
        self,
        token_ids: torch.Tensor,
        l_lens: torch.Tensor,
        mel_raw: torch.Tensor,
        t_lens: torch.Tensor,
        step: int = 0,
        cfg_drop_prob: float = 0.10,
        sway_coef: float = -0.5,
        char_ids: Optional[torch.Tensor] = None,
    ) -> dict[str, torch.Tensor]:
        B, L = token_ids.shape
        T = mel_raw.shape[2]
        dev = token_ids.device

        l_mask = torch.arange(L, device=dev).unsqueeze(0) < l_lens.unsqueeze(1)  # [B, L] bool
        t_mask = torch.arange(T, device=dev).unsqueeze(0) < t_lens.unsqueeze(1)  # [B, T] bool
        l_mask_c = l_mask.unsqueeze(1).float()
        t_mask_c = t_mask.unsqueeze(1).float()

        y = self.normalize_mel(mel_raw) * t_mask_c  # [B, 100, T]
        h_text, mu_text = self.text_enc(token_ids, l_mask, char_ids=char_ids, char_drop_prob=0.10)

        # 1) Joint Monotonic Alignment Search (exact Gaussian log-likelihood)
        with torch.no_grad():
            # neg_cent[b, i, j] = -0.5 * ||y[b, :, j] - mu[b, :, i]||^2
            # Expand: -0.5 * (||y||^2 + ||mu||^2 - 2 mu^T y)
            mu_f = mu_text.float()
            y_f = y.float()
            s_mu = (mu_f * mu_f).sum(dim=1, keepdim=True).transpose(1, 2)  # [B, L, 1]
            s_y = (y_f * y_f).sum(dim=1, keepdim=True)                      # [B, 1, T]
            cross = torch.bmm(mu_f.transpose(1, 2), y_f)                    # [B, L, T]
            neg_cent = -0.5 * (s_mu + s_y - 2.0 * cross) - 0.5 * self.mel_dim * math.log(2.0 * math.pi)
            # Annealed gentle diagonal band prior for first 1,500 steps to guarantee clean MAS lock-in
            if step < 1500:
                diag_w = 5.0 * (1.0 - step / 1500.0)
                li = torch.arange(L, device=dev, dtype=torch.float32).view(1, L, 1) / l_lens.float().clamp_min(1).view(B, 1, 1)
                tj = torch.arange(T, device=dev, dtype=torch.float32).view(1, 1, T) / t_lens.float().clamp_min(1).view(B, 1, 1)
                neg_cent = neg_cent - diag_w * ((li - tj) ** 2)
            attn = monotonic_alignment_search(neg_cent, l_lens, t_lens)  # [B, L, T]

        # 2) Prior loss (Gaussian NLL + L1 on aligned mu)
        mu_aligned = torch.bmm(mu_text, attn) * t_mask_c  # [B, 100, T]
        n_valid_frames = t_mask_c.sum().clamp_min(1.0)
        diff_prior = (y - mu_aligned) * t_mask_c
        loss_prior_mse = 0.5 * (diff_prior * diff_prior).sum() / (n_valid_frames * self.mel_dim)
        loss_prior_l1 = diff_prior.abs().sum() / (n_valid_frames * self.mel_dim)
        loss_prior = loss_prior_mse + 0.5 * loss_prior_l1

        # 3) Duration predictor loss (stronger grad flow in v2 so TextEncoder learns phrasing)
        gt_dur = attn.sum(dim=2)  # [B, L]
        h_for_dur = self.dur_grad_leak * h_text + (1.0 - self.dur_grad_leak) * h_text.detach()
        pred_log_dur = self.dur_pred(h_for_dur, l_mask_c)  # [B, L]
        gt_log_dur = torch.log1p(gt_dur)
        n_valid_toks = l_mask_c.sum().clamp_min(1.0)
        loss_dur_tok = (F.smooth_l1_loss(pred_log_dur, gt_log_dur, reduction="none") * l_mask.float()).sum() / n_valid_toks
        # Total utterance duration consistency
        pred_dur = (torch.expm1(pred_log_dur.clamp(-2.0, 6.0))).clamp_min(0.0) * l_mask.float()
        loss_dur_tot = (pred_dur.sum(dim=1) - gt_dur.sum(dim=1)).abs().div(l_lens.float().clamp_min(1.0)).mean()
        loss_dur = loss_dur_tok + 0.2 * loss_dur_tot

        # 4) Frame-level conditioning + sub-phoneme position + CFG dropout
        h_aligned = torch.bmm(h_text, attn) * t_mask_c  # [B, 256, T]
        pos_feat = self.pos_proj(build_sub_phoneme_features(attn, t_mask_c)) * t_mask_c  # [B, 32, T]
        cond = torch.cat([mu_aligned, h_aligned, pos_feat], dim=1)  # [B, 388, T]

        if cfg_drop_prob > 0.0 and self.training:
            drop = (torch.rand(B, device=dev) < cfg_drop_prob).view(B, 1, 1).to(cond.dtype)
            cond = cond * (1.0 - drop)

        # 5) Optimal-Transport Conditional Flow Matching with Sway time sampling
        u = torch.rand(B, device=dev)
        if sway_coef != 0.0:
            t = (u + sway_coef * (torch.cos(0.5 * math.pi * u) - 1.0 + u)).clamp(1e-4, 1.0 - 1e-4)
        else:
            t = u.clamp(1e-4, 1.0 - 1e-4)

        x0 = torch.randn_like(y) * t_mask_c
        t_view = t.view(B, 1, 1)
        x_t = (1.0 - (1.0 - self.sigma_min) * t_view) * x0 + t_view * y
        target_v = y - (1.0 - self.sigma_min) * x0
        pred_v = self.decoder(x_t, t, cond, t_mask_c)

        v_err = (pred_v - target_v) * t_mask_c
        loss_cfm = (v_err * v_err).sum() / (n_valid_frames * self.mel_dim)

        loss = loss_cfm + 0.5 * loss_prior + 1.0 * loss_dur
        return {
            "loss": loss,
            "loss_cfm": loss_cfm.detach(),
            "loss_prior": loss_prior.detach(),
            "loss_dur": loss_dur.detach(),
            "dur_mae": (pred_dur.detach() - gt_dur).abs().mul(l_mask.float()).sum() / n_valid_toks,
            "dur_ratio": pred_dur.detach().sum() / gt_dur.sum().clamp_min(1.0),
        }

    @torch.no_grad()
    def synthesize(
        self,
        token_ids: torch.Tensor,
        steps: int = 8,
        cfg_scale: float = 1.5,
        speed: float = 1.0,
        temp: float = 0.667,
        sway_coef: float = -0.5,
        seed: int = 20261221,
        gt_durs: Optional[torch.Tensor] = None,
        char_ids: Optional[torch.Tensor] = None,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """Synthesize raw Vocos log-Mel `[1, 100, T]` and integer durations `[1, L]`."""
        dev = token_ids.device
        B, L = token_ids.shape
        l_mask = torch.ones((B, L), device=dev, dtype=torch.bool)
        l_mask_c = l_mask.unsqueeze(1).float()

        h_text, mu_text = self.text_enc(token_ids, l_mask, char_ids=char_ids)
        if gt_durs is not None:
            durs = gt_durs.long().clamp_min(1)
        else:
            log_dur = self.dur_pred(h_text, l_mask_c)
            dur_f = torch.expm1(log_dur.clamp(-2.0, 6.0)).clamp_min(1.0) / max(float(speed), 0.25)
            durs = torch.round(dur_f).long().clamp_min(1)

        attn = durations_to_alignment(durs)  # [B, L, T]
        T = attn.shape[2]
        t_mask_c = torch.ones((B, 1, T), device=dev, dtype=torch.float32)

        mu_aligned = torch.bmm(mu_text, attn)
        h_aligned = torch.bmm(h_text, attn)
        pos_feat = self.pos_proj(build_sub_phoneme_features(attn, t_mask_c))
        cond = torch.cat([mu_aligned, h_aligned, pos_feat], dim=1)
        uncond = torch.zeros_like(cond)

        # Sway ODE time grid from 0 -> 1
        u_grid = torch.linspace(0.0, 1.0, steps + 1, device=dev)
        if sway_coef != 0.0:
            t_grid = u_grid + sway_coef * (torch.cos(0.5 * math.pi * u_grid) - 1.0 + u_grid)
            t_grid[0] = 0.0
            t_grid[-1] = 1.0
        else:
            t_grid = u_grid

        gen = torch.Generator(device="cpu").manual_seed(int(seed))
        x = torch.randn((B, self.mel_dim, T), generator=gen, dtype=torch.float32).to(dev) * float(temp)

        for i in range(steps):
            t0 = t_grid[i]
            dt = t_grid[i + 1] - t0
            t_b = torch.full((B,), float(t0), device=dev)
            if cfg_scale > 1.0:
                # Batch cond & uncond in one call
                v_both = self.decoder(
                    torch.cat([x, x], dim=0),
                    torch.cat([t_b, t_b], dim=0),
                    torch.cat([cond, uncond], dim=0),
                    torch.cat([t_mask_c, t_mask_c], dim=0),
                )
                vc, vu = v_both.chunk(2, dim=0)
                v = vu + cfg_scale * (vc - vu)
            else:
                v = self.decoder(x, t_b, cond, t_mask_c)
            x = x + dt * v

        mel_raw = self.denormalize_mel(x)
        return mel_raw, durs


# ---------------------------------------------------------------------------
# 4. Dataset & Training Loop (Colab T4 FP16 AMP & Local CPU/MPS)
# ---------------------------------------------------------------------------
class S3MelDataset(torch.utils.data.Dataset):
    def __init__(self, split_pt: Path):
        data = torch.load(split_pt, map_location="cpu", weights_only=False)
        self.items = data["items"]
        self.mel_mean = float(data["mel_mean"])
        self.mel_std = float(data["mel_std"])

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, idx: int) -> dict:
        it = self.items[idx]
        d = {
            "id": it["id"],
            "bucket": it["bucket"],
            "ids": it["ids"].long(),
            "mel": it["mel"].float(),  # [100, T]
        }
        if "char_ids" in it:
            d["char_ids"] = it["char_ids"].long()
        return d


class LengthBucketBatchSampler(torch.utils.data.Sampler):
    """Groups similar-length utterances with per-epoch jitter (<6% padding -> ~2x T4 throughput)."""
    def __init__(self, items: list[dict], batch_size: int, jitter: int = 32, seed: int = 20261221):
        self.lengths = [int(it["mel"].shape[1]) for it in items]
        self.bs = batch_size
        self.jitter = jitter
        self.seed = seed
        self.epoch = 0

    def __iter__(self):
        rng = np.random.default_rng(self.seed + self.epoch)
        self.epoch += 1
        noisy = [l + int(rng.integers(-self.jitter, self.jitter + 1)) for l in self.lengths]
        order = np.argsort(noisy)
        batches = [order[i : i + self.bs].tolist() for i in range(0, len(order) - self.bs + 1, self.bs)]
        rng.shuffle(batches)
        for b in batches:
            yield b

    def __len__(self) -> int:
        return len(self.lengths) // self.bs


def collate_s3(batch: list[dict]) -> dict:
    B = len(batch)
    l_lens = torch.tensor([len(b["ids"]) for b in batch], dtype=torch.long)
    t_lens = torch.tensor([b["mel"].shape[1] for b in batch], dtype=torch.long)
    L_max = int(l_lens.max().item())
    T_max = int(t_lens.max().item())
    token_ids = torch.zeros((B, L_max), dtype=torch.long)
    has_char = "char_ids" in batch[0]
    char_ids = torch.zeros((B, L_max), dtype=torch.long) if has_char else None
    mels = torch.zeros((B, 100, T_max), dtype=torch.float32)
    for i, b in enumerate(batch):
        token_ids[i, : len(b["ids"])] = b["ids"]
        if has_char:
            char_ids[i, : len(b["char_ids"])] = b["char_ids"]
        mels[i, :, : b["mel"].shape[1]] = b["mel"]
    return {
        "ids": token_ids,
        "char_ids": char_ids,
        "l_lens": l_lens,
        "mels": mels,
        "t_lens": t_lens,
        "meta": [(b["id"], b["bucket"]) for b in batch],
    }


def param_breakdown(model: ParadeeV25FlowTTS) -> dict[str, float]:
    def cnt(m):
        return sum(p.numel() for p in m.parameters())
    te = cnt(model.text_enc)
    dp = cnt(model.dur_pred) + cnt(model.pos_proj)
    dc = cnt(model.decoder)
    tot = cnt(model)
    # Estimate per-channel weight-only int8 size (matrices >= 4096 int8, norms/dwconv fp16)
    nbytes = 0
    for name, p in model.named_parameters():
        if p.ndim >= 2 and p.numel() >= 4096 and "dwconv" not in name:
            nbytes += p.numel() + p.shape[0] * 4
        elif p.numel() >= 64:
            nbytes += p.numel() * 2
        else:
            nbytes += p.numel() * 4
    return {
        "text_enc_M": round(te / 1e6, 3),
        "dur_pos_M": round(dp / 1e6, 3),
        "decoder_M": round(dc / 1e6, 3),
        "total_M": round(tot / 1e6, 3),
        "est_int8_MB": round(nbytes / (1024 * 1024), 2),
    }


def selftest(arch: str = "v1") -> None:
    torch.manual_seed(42)
    # 1) Verify C MAS vs pure Python MAS bit-exact equality
    rng = np.random.default_rng(7)
    neg = rng.standard_normal((3, 18, 65)).astype(np.float32)
    ll = np.array([12, 18, 9], dtype=np.int32)
    tl = np.array([40, 65, 31], dtype=np.int32)
    p_py = maximum_path_python(neg, ll, tl)
    p_c = monotonic_alignment_search(torch.from_numpy(neg), torch.from_numpy(ll), torch.from_numpy(tl)).numpy().astype(np.int32)
    assert np.array_equal(p_py, p_c), "C MAS vs Python MAS mismatch!"
    for b in range(3):
        assert p_c[b, :ll[b], :tl[b]].sum() == tl[b]
        assert (p_c[b, :ll[b], :tl[b]].sum(axis=1) >= 1).all()
    print(f"  [1/4] MAS C-accelerated ({bool(_get_mas_lib())}) exact match vs Python DP: PASS")

    # 2) Param breakdown + forward/backward non-NaN
    m = ParadeeV25FlowTTS(arch=arch)
    bd = param_breakdown(m)
    print(f"  [2/4] Param breakdown (arch={arch}): {bd}")
    ids = torch.randint(1, 170, (2, 24))
    ids[:, 0] = 0
    ids[0, 17:] = 0
    cids = torch.randint(1, 2047, (2, 24)) if arch == "v2" else None
    if cids is not None:
        cids[:, 0] = 0
        cids[0, 17:] = 0
    l_lens = torch.tensor([18, 24])
    mels = torch.randn(2, 100, 120) * 2.5 - 5.5
    t_lens = torch.tensor([85, 120])
    out = m.compute_loss(ids, l_lens, mels, t_lens, step=0, char_ids=cids)
    out["loss"].backward()
    gnorm = sum(p.grad.norm().item() ** 2 for p in m.parameters() if p.grad is not None) ** 0.5
    assert math.isfinite(out["loss"].item()) and math.isfinite(gnorm) and gnorm > 0
    print(f"  [3/4] Forward+Backward loss={out['loss'].item():.4f} (cfm={out['loss_cfm'].item():.3f}, "
          f"prior={out['loss_prior'].item():.3f}, dur={out['loss_dur'].item():.3f}) gnorm={gnorm:.2f}: PASS")

    # 3) Inference + deterministic seed + 1T CPU RTF benchmark on a 5.0s sentence (T=469)
    m.eval()
    torch.set_num_threads(1)
    test_ids = torch.randint(1, 170, (1, 60))
    test_ids[0, 0] = 0
    test_ids[0, -1] = 0
    test_cids = torch.randint(1, 2047, (1, 60)) if arch == "v2" else None
    gt_d = torch.full((1, 60), 8, dtype=torch.long)  # 480 frames = 5.12s
    mel_a, _ = m.synthesize(test_ids, steps=4, cfg_scale=1.0, gt_durs=gt_d, seed=123, char_ids=test_cids)
    mel_b, _ = m.synthesize(test_ids, steps=4, cfg_scale=1.0, gt_durs=gt_d, seed=123, char_ids=test_cids)
    assert torch.allclose(mel_a, mel_b, atol=1e-6), "Deterministic synthesis failed!"
    dur_s = 480 * 256 / 24000.0
    for steps, cfg in [(4, 1.0), (6, 1.0), (8, 1.0), (6, 1.5)]:
        m.synthesize(test_ids, steps=steps, cfg_scale=cfg, gt_durs=gt_d, char_ids=test_cids)
        t0 = time.perf_counter()
        n_rep = 3
        for _ in range(n_rep):
            m.synthesize(test_ids, steps=steps, cfg_scale=cfg, gt_durs=gt_d, char_ids=test_cids)
        dt = (time.perf_counter() - t0) / n_rep
        print(f"  [4/4] 1T FP32 CPU (5.12s) steps={steps} cfg={cfg:.1f}: {dt*1000:6.1f} ms -> {dur_s/dt:5.1f}x RT")
    print("SELFTEST PASS")


def train(args: argparse.Namespace) -> None:
    import copy
    import soundfile as sf

    dev = torch.device("cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu"))
    use_amp = dev.type == "cuda"
    print(f"[S3] device={dev} amp={use_amp} bs={args.bs} grad_accum={args.grad_accum} steps={args.steps}", flush=True)

    data_dir = Path(args.data_dir)
    train_ds = S3MelDataset(data_dir / "train_s3.pt")
    val_ds = S3MelDataset(data_dir / "val_s3.pt")
    print(f"[S3] train={len(train_ds)} val={len(val_ds)} mel_mean={train_ds.mel_mean:.4f} mel_std={train_ds.mel_std:.4f}", flush=True)

    batch_sampler = LengthBucketBatchSampler(train_ds.items, batch_size=args.bs)
    train_loader = torch.utils.data.DataLoader(
        train_ds, batch_sampler=batch_sampler, num_workers=args.workers,
        collate_fn=collate_s3, pin_memory=(dev.type == "cuda"),
    )
    val_loader = torch.utils.data.DataLoader(
        val_ds, batch_size=min(args.bs, 16), shuffle=False, num_workers=0,
        collate_fn=collate_s3,
    )

    model = ParadeeV25FlowTTS(mel_mean=train_ds.mel_mean, mel_std=train_ds.mel_std, arch=args.arch).to(dev)
    ema = copy.deepcopy(model).eval()
    for p in ema.parameters():
        p.requires_grad_(False)
    print(f"[S3] arch={args.arch} model params: {param_breakdown(model)}", flush=True)

    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, betas=(0.9, 0.98), weight_decay=0.01)
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    wav_dir = Path(args.wav_dir) if args.wav_dir else (out_dir / "val_wavs")
    wav_dir.mkdir(parents=True, exist_ok=True)

    # Optional MIT Vocos-24kHz for audition WAV rendering at eval intervals
    vocos = None
    if args.vocos_ckpt and Path(args.vocos_ckpt).exists():
        import sys
        for p in (str(Path(__file__).resolve().parent), str(ROOT / "scripts")):
            if p not in sys.path:
                sys.path.insert(0, p)
        from v25_vocos_quant_audit import load_vocos24k
        vocos, _ = load_vocos24k(Path(args.vocos_ckpt))
        vocos = vocos.to(dev).eval()
        print(f"[S3] loaded Vocos-24kHz from {args.vocos_ckpt} for val WAV rendering", flush=True)

    start_step = 0
    if args.resume and Path(args.resume).exists():
        ck = torch.load(args.resume, map_location=dev, weights_only=False)
        if "model" in ck:
            model.load_state_dict(ck["model"])
            ema.load_state_dict(ck["ema"])
        else:
            # Support resuming from compact FP16 EMA-only checkpoint (s3_ema_s*.pt)
            sd_f32 = {k: (v.float() if v.is_floating_point() else v) for k, v in ck["ema"].items()}
            model.load_state_dict(sd_f32)
            ema.load_state_dict(sd_f32)
        if "opt" in ck and not args.reset_opt:
            opt.load_state_dict(ck["opt"])
        start_step = int(ck.get("step", 0))
        print(f"[S3] resumed from {args.resume} at step {start_step}", flush=True)

    def lr_at(step: int) -> float:
        warm = args.warmup
        if step < warm:
            return args.lr * (step + 1) / max(warm, 1)
        prog = (step - warm) / max(args.total_steps - warm, 1)
        prog = min(max(prog, 0.0), 1.0)
        return args.min_lr + 0.5 * (args.lr - args.min_lr) * (1.0 + math.cos(math.pi * prog))

    def run_eval(cur_step: int) -> dict:
        ema.eval()
        tot_cfm, tot_prior, tot_dur, tot_mae, tot_ratio, nb = 0.0, 0.0, 0.0, 0.0, 0.0, 0
        with torch.no_grad():
            for batch in val_loader:
                ids = batch["ids"].to(dev)
                cids = batch["char_ids"].to(dev) if batch["char_ids"] is not None else None
                ll = batch["l_lens"].to(dev)
                mels = batch["mels"].to(dev)
                tl = batch["t_lens"].to(dev)
                with torch.amp.autocast("cuda", enabled=use_amp):
                    r = ema.compute_loss(ids, ll, mels, tl, step=max(cur_step, 2000), cfg_drop_prob=0.0, char_ids=cids)
                tot_cfm += float(r["loss_cfm"].item())
                tot_prior += float(r["loss_prior"].item())
                tot_dur += float(r["loss_dur"].item())
                tot_mae += float(r["dur_mae"].item())
                tot_ratio += float(r["dur_ratio"].item())
                nb += 1

        # Render 8 stratified val WAVs (2 per bucket) if Vocos loaded
        syn_mel_l1 = []
        if vocos is not None:
            by_b: dict[str, list[dict]] = {}
            for it in val_ds.items:
                by_b.setdefault(it["bucket"], []).append(it)
            picked = []
            for b in ("zh_core", "zh_short", "cs", "en"):
                picked.extend(by_b.get(b, [])[:2])
            with torch.no_grad():
                for idx_p, it in enumerate(picked):
                    ids1 = it["ids"].long().unsqueeze(0).to(dev)
                    cids1 = it["char_ids"].long().unsqueeze(0).to(dev) if "char_ids" in it else None
                    gt_mel = it["mel"].float().unsqueeze(0).to(dev)
                    mel_pred, durs = ema.synthesize(ids1, steps=8, cfg_scale=1.5, temp=0.667, seed=20261221 + idx_p, char_ids=cids1)
                    wav_pred = vocos(mel_pred).squeeze(0).detach().float().cpu().numpy()
                    wav_pred = np.clip(wav_pred, -1.0, 1.0)
                    tag = f"s{cur_step:06d}_{it['bucket']}_{idx_p:02d}"
                    sf.write(wav_dir / f"{tag}_pred.wav", wav_pred, 24000)
                    if cur_step == args.eval_every or not (wav_dir / f"{it['bucket']}_{idx_p:02d}_gtvocos.wav").exists():
                        wav_gt = np.clip(vocos(gt_mel).squeeze(0).detach().float().cpu().numpy(), -1.0, 1.0)
                        sf.write(wav_dir / f"{it['bucket']}_{idx_p:02d}_gtvocos.wav", wav_gt, 24000)
                    ml = min(mel_pred.shape[2], gt_mel.shape[2])
                    syn_mel_l1.append(float((mel_pred[:, :, :ml] - gt_mel[:, :, :ml]).abs().mean().item()))

        rec = {
            "step": cur_step,
            "val_cfm": round(tot_cfm / max(nb, 1), 4),
            "val_prior": round(tot_prior / max(nb, 1), 4),
            "val_dur": round(tot_dur / max(nb, 1), 4),
            "val_dur_mae_fr": round(tot_mae / max(nb, 1), 3),
            "val_dur_ratio": round(tot_ratio / max(nb, 1), 4),
            "val_syn_mel_l1": round(float(np.mean(syn_mel_l1)), 4) if syn_mel_l1 else None,
        }
        with open(out_dir / "metrics.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        print(f"[eval step={cur_step}] {rec}", flush=True)
        return rec

    it_loader = iter(train_loader)
    t0 = time.perf_counter()
    target_step = min(args.total_steps, args.target_step if args.target_step > 0 else (start_step + args.steps))
    if start_step >= target_step:
        print(f"[S3] already at step {start_step} >= target_step {target_step}; done.", flush=True)
        return
    model.train()

    for step in range(start_step + 1, target_step + 1):
        lr = lr_at(step)
        for pg in opt.param_groups:
            pg["lr"] = lr
        opt.zero_grad(set_to_none=True)

        acc_cfm, acc_prior, acc_dur, acc_mae = 0.0, 0.0, 0.0, 0.0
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
                out = model.compute_loss(ids, ll, mels, tl, step=step, cfg_drop_prob=0.10, sway_coef=-0.5, char_ids=cids)
                loss = out["loss"] / args.grad_accum
            scaler.scale(loss).backward()
            acc_cfm += float(out["loss_cfm"].item()) / args.grad_accum
            acc_prior += float(out["loss_prior"].item()) / args.grad_accum
            acc_dur += float(out["loss_dur"].item()) / args.grad_accum
            acc_mae += float(out["dur_mae"].item()) / args.grad_accum

        scaler.unscale_(opt)
        gnorm = float(torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0))
        scaler.step(opt)
        scaler.update()

        # EMA update
        decay = 0.0 if step < 500 else min(0.999, 1.0 - 1.0 / (step - 499 + 10.0))
        with torch.no_grad():
            for pe, pm in zip(ema.parameters(), model.parameters()):
                pe.data.mul_(decay).add_(pm.data, alpha=1.0 - decay)

        if step % args.log_every == 0 or step == target_step:
            dt = time.perf_counter() - t0
            sps = (step - start_step) / max(dt, 1e-6)
            eta_m = (target_step - step) / max(sps, 1e-6) / 60.0
            with open(out_dir / "train_steps.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({
                    "step": step, "lr": round(lr, 7), "cfm": round(acc_cfm, 4),
                    "prior": round(acc_prior, 4), "dur": round(acc_dur, 4),
                    "mae": round(acc_mae, 3), "gnorm": round(gnorm, 3),
                }) + "\n")
            print(
                f"step {step:6d}/{target_step} | lr={lr:.2e} | cfm={acc_cfm:.4f} prior={acc_prior:.4f} "
                f"dur={acc_dur:.4f} mae={acc_mae:.2f}fr | g={gnorm:.2f} | {sps:.2f} step/s | eta={eta_m:.1f}m",
                flush=True,
            )

        if step % args.eval_every == 0 or step == target_step:
            run_eval(step)
            torch.save(
                {"step": step, "arch": args.arch, "model": model.state_dict(), "ema": ema.state_dict(), "opt": opt.state_dict(),
                 "mel_mean": train_ds.mel_mean, "mel_std": train_ds.mel_std},
                out_dir / "s3_latest.pt",
            )
            # Also save compact EMA-only checkpoint for fast Colab sync
            torch.save(
                {"step": step, "arch": args.arch, "ema": {k: v.half() if v.is_floating_point() and v.numel() >= 4096 else v for k, v in ema.state_dict().items()},
                 "mel_mean": train_ds.mel_mean, "mel_std": train_ds.mel_std},
                out_dir / f"s3_ema_s{step}.pt",
            )
            model.train()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--train", action="store_true")
    ap.add_argument("--data-dir", default=str(ROOT / "data/v25_s3_features"))
    ap.add_argument("--out-dir", default=str(ROOT / "checkpoints/v25_s3_flow"))
    ap.add_argument("--wav-dir", default="")
    ap.add_argument("--vocos-ckpt", default=str(ROOT / ".tmp/vocos24k/pytorch_model.bin"))
    ap.add_argument("--resume", default="")
    ap.add_argument("--reset-opt", action="store_true")
    ap.add_argument("--steps", type=int, default=10000, help="steps to run in this invocation")
    ap.add_argument("--target-step", type=int, default=0, help="absolute target step (overrides --steps if > 0)")
    ap.add_argument("--total-steps", type=int, default=40000, help="total cosine schedule horizon")
    ap.add_argument("--warmup", type=int, default=1000)
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--grad-accum", type=int, default=2)
    ap.add_argument("--lr", type=float, default=5e-4)
    ap.add_argument("--min-lr", type=float, default=1e-5)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--arch", default="v1", choices=["v1", "v2"], help="v1=single-stream local dur, v2=dual-stream char+phoneme + global RoPE dur")
    ap.add_argument("--log-every", type=int, default=100)
    ap.add_argument("--eval-every", type=int, default=2500)
    args = ap.parse_args()

    if args.selftest:
        selftest(arch=args.arch)
    elif args.train:
        train(args)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
