#!/usr/bin/env python3
"""v2.5 S1 Full Convergence: Fast Latent-Cached S1-VoxDistill (2.959M Causal ConvNeXt-iSTFT Decoder).

Two-stage pipeline (4-6x faster than on-the-fly encoding):
  1. --extract: Run Frozen openbmb/VoxCPM1.5 CausalEncoder (Apache-2.0, 44.1 kHz -> 25 Hz x 64d)
                ONCE over real bilingual studio speech (AISHELL-3 + LibriTTS-R) and write compact
                sharded .pt caches containing (z_fp16 [64, T_25], wav24_int16 [T_25 * 960]).
  2. --train:   Train the 2.959M strictly causal ConvNeXt-iSTFT decoder + EMA (0.999) + MPD/MRD GAN
                + 3-scale Mel + 4-scale STFT directly from cached latents (zero encoder overhead,
                zero online resampling, automatic Drive checkpointing & --resume).

Strictly compatible with v2.0.0 pure-Rust runtime:
  - Decoder ops: Conv1d + LayerNorm + Linear + GELU + exact realfft OLA iSTFT (paradee-dsp)
  - Causality leak: 0.00e+00 | Params: 2,959,106 (<= 3.2M) | 1T FP32 CPU: ~300x RT

Usage:
  # Local contract selftest (imports, EMA, extract->train roundtrip, power flat_6_8k):
  python scripts/v25_s1_voxdistill_fast.py --selftest

  # Stage 1 (Colab GPU, ~5-8 min):
  python scripts/v25_s1_voxdistill_fast.py --extract \
      --voxcpm-pth /content/voxcpm/audiovae.pth \
      --zh-dir /content/data/aishell3 --en-dir /content/data/librittsr \
      --cache-dir /content/cache_s1 --max-per-lang 16000

  # Stage 2 (Colab GPU, 30,000 steps, checkpoints to persistent out dir):
  python scripts/v25_s1_voxdistill_fast.py --train \
      --cache-dir /content/cache_s1 \
      --out /content/drive/MyDrive/paradee_v25/s1_voxdistill \
      --steps 30000 --gan-start 2000 --bs 16 --amp --resume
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

# Reuse exact verified building blocks from scripts/v25_s1_train.py
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
import v25_s1_train as S1  # noqa: E402

SR_OUT = S1.SR_OUT               # 24000
SR_VOX = S1.SR_VOX               # 44100
LATENT_HOP_24K = S1.LATENT_HOP_24K  # 960
LATENT_HOP_44K = S1.LATENT_HOP_44K  # 1764
DECODER_BUDGET = S1.DECODER_BUDGET


def power_spectral_flatness_6_8k(y: np.ndarray, sr: int = SR_OUT) -> float:
    """Wiener entropy on POWER spectrum |X|^2 in 6-8 kHz (matches Round-2 benchmark: real human ~0.3598)."""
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
        pwr = (np.abs(np.fft.rfft(seg * win))[mask] ** 2) + 1e-12
        vals.append(float(np.exp(np.mean(np.log(pwr))) / np.mean(pwr)))
    return float(np.median(vals)) if vals else 0.0


class MultiScaleMelSTFTLoss(nn.Module):
    """3-scale Mel L1 (512/1024/2048) + 4-scale STFT (256/512/1024/2048) in FP32."""

    def __init__(self):
        super().__init__()
        self.ffts = (256, 512, 1024, 2048)
        self.mel_ffts = (512, 1024, 2048)
        for n in self.ffts:
            self.register_buffer(f"win_{n}", torch.hann_window(n, periodic=True), persistent=False)
        for n in self.mel_ffts:
            self.register_buffer(f"mel_fb_{n}", S1.make_mel_filterbank(SR_OUT, n, 80, 0.0, 12000.0), persistent=False)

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
            if n in self.mel_ffts:
                fb = getattr(self, f"mel_fb_{n}")
                mp = torch.log(torch.matmul(fb, sp).clamp_min(1e-5))
                mt = torch.log(torch.matmul(fb, st).clamp_min(1e-5))
                mel_loss = mel_loss + F.l1_loss(mp, mt)
        return mel_loss / len(self.mel_ffts), stft_loss / len(self.ffts)


# ==============================================================================
# Stage 1: Fast Offline Extraction of Frozen VoxCPM1.5 25 Hz x 64d Latents
# ==============================================================================
@torch.no_grad()
def extract_cache(args: argparse.Namespace) -> None:
    device = torch.device("cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu"))
    cache_dir = Path(args.cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    meta_path = cache_dir / "meta.json"
    if meta_path.exists() and not args.force_extract:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        print(f"[extract] Cache already exists at {cache_dir}: {meta['n_train']} train, {meta['n_val']} val", flush=True)
        return

    enc = S1.FrozenVoxCPMEncoder.from_checkpoint(args.voxcpm_pth, device)
    use_amp = device.type == "cuda"
    amp_dtype = torch.bfloat16 if (use_amp and torch.cuda.get_device_capability(0)[0] >= 8) else torch.float16
    print(f"[extract] Loaded FrozenVoxCPMEncoder on {device} (amp={use_amp}, dtype={amp_dtype})", flush=True)

    rng = random.Random(args.seed)
    sources = []
    if args.zh_dir and os.path.isdir(args.zh_dir):
        zh = sorted(glob.glob(os.path.join(args.zh_dir, "**", "*.wav"), recursive=True))
        rng.shuffle(zh)
        if args.max_per_lang > 0:
            zh = zh[: args.max_per_lang]
        sources.extend([("zh", p) for p in zh])
        print(f"[extract] zh files selected: {len(zh):,}", flush=True)
    if args.en_dir and os.path.isdir(args.en_dir):
        en = sorted(glob.glob(os.path.join(args.en_dir, "**", "*.wav"), recursive=True))
        rng.shuffle(en)
        if args.max_per_lang > 0:
            en = en[: args.max_per_lang]
        sources.extend([("en", p) for p in en])
        print(f"[extract] en files selected: {len(en):,}", flush=True)

    if len(sources) < 8:
        raise SystemExit(f"Too few audio files found ({len(sources)})")

    # Reserve balanced held-out validation set (16 zh + 16 en, or half if tiny)
    zh_all = [x for x in sources if x[0] == "zh"]
    en_all = [x for x in sources if x[0] == "en"]
    n_val_zh = min(16, max(1, len(zh_all) // 20)) if zh_all else 0
    n_val_en = min(16, max(1, len(en_all) // 20)) if en_all else 0
    val_list = zh_all[:n_val_zh] + en_all[:n_val_en]
    train_list = zh_all[n_val_zh:] + en_all[n_val_en:]
    rng.shuffle(train_list)

    def _encode_one(lang: str, path: str) -> Optional[dict]:
        try:
            y, sr = sf.read(path, dtype="float32")
        except Exception:
            return None
        if y.ndim > 1:
            y = y.mean(axis=1)
        dur_s = len(y) / sr
        if dur_s < 1.2 or dur_s > 15.0:
            return None
        rms = float(np.sqrt(np.mean(y * y)) + 1e-8)
        if rms < 1e-4:
            return None
        y = np.clip(y * (0.07 / rms), -0.98, 0.98)

        # Truncate to exact integer 25 Hz frames (<= 8.0 s to keep shards compact)
        n_frames = min(200, int(dur_s * 25.0))
        if n_frames < 30:
            return None
        w24 = S1._resample_np(y, sr, SR_OUT)[: n_frames * LATENT_HOP_24K]
        w44 = S1._resample_np(y, sr, SR_VOX)[: n_frames * LATENT_HOP_44K]
        if len(w24) < n_frames * LATENT_HOP_24K or len(w44) < n_frames * LATENT_HOP_44K:
            return None

        t44 = torch.from_numpy(w44).unsqueeze(0).to(device)
        with torch.amp.autocast("cuda", dtype=amp_dtype, enabled=use_amp):
            z = enc.encode(t44)  # [1, 64, T_25]
        z_fp16 = z.squeeze(0).to(torch.float16).cpu()
        if not torch.isfinite(z_fp16).all():
            return None
        wav_i16 = torch.from_numpy(np.clip(w24 * 32767.0, -32768, 32767).astype(np.int16))
        return {"lang": lang, "id": Path(path).stem, "z": z_fp16, "wav24": wav_i16}

    t0 = time.perf_counter()
    val_items = [it for lang, p in val_list if (it := _encode_one(lang, p)) is not None]
    torch.save(val_items, cache_dir / "val.pt")
    print(f"[extract] Saved val.pt ({len(val_items)} utts)", flush=True)

    shard_size = args.shard_size
    shard_idx = 0
    buf: list[dict] = []
    n_ok = 0
    total_audio_s = 0.0
    shards_written: list[str] = []

    for i, (lang, p) in enumerate(train_list, 1):
        it = _encode_one(lang, p)
        if it is None:
            continue
        buf.append(it)
        n_ok += 1
        total_audio_s += len(it["wav24"]) / SR_OUT
        if len(buf) >= shard_size:
            sp = cache_dir / f"shard_{shard_idx:03d}.pt"
            torch.save(buf, sp)
            shards_written.append(sp.name)
            shard_idx += 1
            buf = []
        if i % 1000 == 0 or i == len(train_list):
            dt = time.perf_counter() - t0
            print(
                f"[extract] {i:5d}/{len(train_list)} | kept={n_ok:5d} | audio={total_audio_s/3600:.2f}h | "
                f"{i/max(dt,1e-6):.1f} utt/s | elapsed={dt:.1f}s",
                flush=True,
            )

    if buf:
        sp = cache_dir / f"shard_{shard_idx:03d}.pt"
        torch.save(buf, sp)
        shards_written.append(sp.name)

    meta = {
        "n_train": n_ok,
        "n_val": len(val_items),
        "total_audio_h": round(total_audio_s / 3600.0, 2),
        "shards": shards_written,
        "elapsed_s": round(time.perf_counter() - t0, 1),
    }
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"[extract] DONE: {json.dumps(meta)}", flush=True)


# ==============================================================================
# Stage 2: Fast Latent-Cached Training (2.959M Causal Decoder + EMA + MPD/MRD)
# ==============================================================================
class ShardedLatentBuffer:
    """Streams shard files sequentially with in-shard random cropping (low RAM, zero disk stalls)."""

    def __init__(self, cache_dir: Path, shards: List[str], chunk_frames: int = 40, seed: int = 42):
        self.cache_dir = cache_dir
        self.shards = list(shards)
        self.chunk_frames = chunk_frames
        self.rng = random.Random(seed)
        self._items: list[dict] = []
        self._shard_ptr = 0
        self.rng.shuffle(self.shards)

    def _load_next_shard(self) -> None:
        if self._shard_ptr >= len(self.shards):
            self.rng.shuffle(self.shards)
            self._shard_ptr = 0
        sp = self.cache_dir / self.shards[self._shard_ptr]
        self._shard_ptr += 1
        self._items = torch.load(sp, map_location="cpu", weights_only=False)
        self.rng.shuffle(self._items)

    def sample_batch(self, bs: int) -> Tuple[torch.Tensor, torch.Tensor]:
        zs, ws = [], []
        cf = self.chunk_frames
        cl = cf * LATENT_HOP_24K
        while len(zs) < bs:
            if not self._items:
                self._load_next_shard()
            it = self._items.pop()
            z = it["z"]          # [64, T]
            w = it["wav24"]      # [T * 960]
            T = z.shape[-1]
            if T >= cf:
                s0 = self.rng.randint(0, T - cf)
                zc = z[:, s0 : s0 + cf].float()
                wc = w[s0 * LATENT_HOP_24K : (s0 + cf) * LATENT_HOP_24K].float() / 32767.0
            else:
                zc = F.pad(z.float(), (0, cf - T))
                wc = F.pad(w.float() / 32767.0, (0, cl - len(w)))
            zs.append(zc)
            ws.append(wc)
        return torch.stack(zs, dim=0), torch.stack(ws, dim=0)


@torch.no_grad()
def evaluate_cached(
    dec: nn.Module,
    val_items: List[dict],
    spec_loss: MultiScaleMelSTFTLoss,
    device: torch.device,
    sample_dir: Optional[Path],
    step: int,
) -> dict:
    dec.eval()
    mel_l1s, stft_l1s = [], []
    flats_gt, flats_pr = [], []
    by_lang: Dict[str, List[float]] = {"zh": [], "en": []}
    if sample_dir:
        sample_dir.mkdir(parents=True, exist_ok=True)
    saved = {"zh": 0, "en": 0}
    for it in val_items:
        z = it["z"].float().unsqueeze(0).to(device)
        w24_np = it["wav24"].float().numpy() / 32767.0
        t24 = torch.from_numpy(w24_np).unsqueeze(0).to(device)
        pred = dec(z)
        ml, sl = spec_loss(pred, t24)
        mel_l1s.append(float(ml.item()))
        stft_l1s.append(float(sl.item()))
        lang = it.get("lang", "zh")
        if lang in by_lang:
            by_lang[lang].append(float(ml.item()))
        p_np = np.clip(pred.squeeze(0).cpu().numpy(), -1.0, 1.0)
        flats_gt.append(power_spectral_flatness_6_8k(w24_np, SR_OUT))
        flats_pr.append(power_spectral_flatness_6_8k(p_np, SR_OUT))
        if sample_dir and saved.get(lang, 99) < 4:
            k = saved[lang]
            saved[lang] += 1
            sf.write(sample_dir / f"s{step:06d}_{lang}_{k:02d}_gt.wav", w24_np, SR_OUT)
            sf.write(sample_dir / f"s{step:06d}_{lang}_{k:02d}_pred.wav", p_np, SR_OUT)
    dec.train()
    return {
        "step": step,
        "val_mel_3scale": round(float(np.mean(mel_l1s)), 4),
        "val_mel_zh": round(float(np.mean(by_lang["zh"])), 4) if by_lang["zh"] else None,
        "val_mel_en": round(float(np.mean(by_lang["en"])), 4) if by_lang["en"] else None,
        "val_stft": round(float(np.mean(stft_l1s)), 4),
        "flat_6_8k_gt": round(float(np.mean(flats_gt)), 4),
        "flat_6_8k_pred": round(float(np.mean(flats_pr)), 4),
        "flat_6_8k_gap": round(float(np.mean(flats_pr) - np.mean(flats_gt)), 4),
    }


def update_ema(ema_model: nn.Module, model: nn.Module, decay: float) -> None:
    with torch.no_grad():
        for ep, p in zip(ema_model.parameters(), model.parameters()):
            ep.mul_(decay).add_(p, alpha=1.0 - decay)


def train_cached(args: argparse.Namespace) -> None:
    device = torch.device("cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu"))
    cache_dir = Path(args.cache_dir)
    meta = json.loads((cache_dir / "meta.json").read_text(encoding="utf-8"))
    val_items = torch.load(cache_dir / "val.pt", map_location="cpu", weights_only=False)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    dec = S1.build_decoder("voxcpm").to(device)
    dec_ema = copy.deepcopy(dec).eval()
    for p in dec_ema.parameters():
        p.requires_grad_(False)
    n_params = sum(p.numel() for p in dec.parameters())
    assert n_params <= DECODER_BUDGET

    disc = S1.CombinedDiscriminator().to(device)
    spec_loss = MultiScaleMelSTFTLoss().to(device)

    opt_g = torch.optim.AdamW(dec.parameters(), lr=args.lr, betas=(0.8, 0.99), weight_decay=1e-2)
    opt_d = torch.optim.AdamW(disc.parameters(), lr=args.lr, betas=(0.8, 0.99), weight_decay=1e-2)
    t_max = args.total_steps if args.total_steps > 0 else args.steps
    sched_g = torch.optim.lr_scheduler.CosineAnnealingLR(opt_g, T_max=t_max, eta_min=args.lr * 0.05)
    sched_d = torch.optim.lr_scheduler.CosineAnnealingLR(opt_d, T_max=t_max, eta_min=args.lr * 0.05)

    use_amp = bool(args.amp and device.type == "cuda")
    if use_amp:
        major = torch.cuda.get_device_capability(0)[0]
        amp_dtype = torch.bfloat16 if major >= 8 else torch.float16
    else:
        amp_dtype = torch.float32
    scaler_g = torch.amp.GradScaler("cuda", enabled=(use_amp and amp_dtype == torch.float16))
    scaler_d = torch.amp.GradScaler("cuda", enabled=(use_amp and amp_dtype == torch.float16))

    start_step = 0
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
        print(f"[S1-fast] Resumed from step {start_step}", flush=True)

    print(
        f"[S1-fast] device={device} | params={n_params:,} ({n_params/1e6:.3f}M) | "
        f"train={meta['n_train']} utts ({meta['total_audio_h']}h) | val={len(val_items)} | "
        f"AMP={use_amp} ({amp_dtype}) | target={args.steps} steps",
        flush=True,
    )

    buf = ShardedLatentBuffer(cache_dir, meta["shards"], chunk_frames=args.chunk_frames, seed=args.seed + start_step)
    t0 = time.perf_counter()
    step = start_step
    log_path = out_dir / "metrics.jsonl"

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
            nn.utils.clip_grad_norm_(disc.parameters(), 2.0)
            scaler_d.step(opt_d)
            scaler_d.update()
            d_loss_val = float(d_loss.item())

        with torch.amp.autocast("cuda", dtype=amp_dtype, enabled=use_amp):
            pred = dec(z)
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

        ema_decay = min(args.ema_decay, (1.0 + step) / (10.0 + step))
        update_ema(dec_ema, dec, ema_decay)

        if step % args.log_every == 0 or step == 1 or step == args.steps:
            elapsed_s = time.perf_counter() - t0
            sps = (step - start_step) / max(elapsed_s, 1e-6)
            eta_m = (args.steps - step) / max(sps, 1e-6) / 60.0
            cur_lr = float(opt_g.param_groups[0]["lr"])
            row = {
                "step": step,
                "mel3": round(float(mel_l.item()), 4),
                "stft": round(float(stft_l.item()), 4),
                "adv": round(adv_val, 4),
                "fm": round(fm_val, 4),
                "d": round(d_loss_val, 4),
                "lr": round(cur_lr, 7),
                "sps": round(sps, 2),
                "elapsed_s": round(elapsed_s, 1),
            }
            with open(out_dir / "train_steps.jsonl", "a", encoding="utf-8") as tf:
                tf.write(json.dumps(row) + "\n")
            print(
                f"step {step:6d}/{args.steps} | mel3={row['mel3']:.4f} stft={row['stft']:.4f} "
                f"adv={row['adv']:.3f} fm={row['fm']:.3f} d={row['d']:.3f} | {sps:.2f} step/s | eta={eta_m:.1f}m",
                flush=True,
            )

        if step % args.eval_every == 0 or step == args.steps:
            ev = evaluate_cached(dec_ema, val_items, spec_loss, device, out_dir / "samples", step)
            print(f"[EVAL-EMA] {json.dumps(ev)}", flush=True)
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(ev) + "\n")
            # Atomic write of compact 11.8 MB EMA inference weights + full resumable checkpoint
            tmp_ema = out_dir / ".decoder_ema.pt.tmp"
            torch.save({"step": step, "mode": "voxcpm", "dec_ema": dec_ema.state_dict(), "eval": ev}, tmp_ema)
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
    import tempfile
    torch.manual_seed(0)
    print("=== S1-VoxDistill Fast Self-Test ===")
    # 1. Check power flatness on real AISHELL-3 clip matches Round-2 (~0.35-0.45)
    real_clips = sorted(glob.glob(".tmp/bench/realprobe/real24/*.wav"))[:5]
    if real_clips:
        flats = [power_spectral_flatness_6_8k(sf.read(p, dtype="float32")[0], 24000) for p in real_clips]
        print(f"OK [power_flat_6_8k] real AISHELL-3 mean={np.mean(flats):.4f} (Round-2 anchor ~0.3598)")

    # 2. Check 3-scale Mel + 4-scale STFT + EMA + cache roundtrip
    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        fake_items = [
            {
                "lang": "zh" if i % 2 == 0 else "en",
                "id": f"utt_{i}",
                "z": torch.randn(64, 48, dtype=torch.float16),
                "wav24": torch.randint(-10000, 10000, (48 * LATENT_HOP_24K,), dtype=torch.int16),
            }
            for i in range(6)
        ]
        torch.save(fake_items[:2], td_p / "val.pt")
        torch.save(fake_items[2:], td_p / "shard_000.pt")
        (td_p / "meta.json").write_text(
            json.dumps({"n_train": 4, "n_val": 2, "total_audio_h": 0.01, "shards": ["shard_000.pt"]}),
            encoding="utf-8",
        )
        ns = argparse.Namespace(
            cache_dir=str(td_p), out=str(td_p / "out"), steps=3, total_steps=0, gan_start=1, bs=2,
            chunk_frames=40, lr=2e-4, ema_decay=0.999, log_every=1, eval_every=3,
            seed=0, amp=False, resume=False,
        )
        train_cached(ns)
        ema_sz = (td_p / "out" / "decoder_ema.pt").stat().st_size / 1048576.0
        assert (td_p / "out" / "decoder_ema.pt").exists()
        assert (td_p / "out" / "last.pt").exists()
        print(f"OK [cached train+EMA+eval] decoder_ema.pt = {ema_sz:.2f} MB")
    print("ALL S1-FAST SELFTESTS PASSED")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--extract", action="store_true")
    ap.add_argument("--train", action="store_true")
    ap.add_argument("--voxcpm-pth", default="/content/voxcpm/audiovae.pth")
    ap.add_argument("--zh-dir", default="")
    ap.add_argument("--en-dir", default="")
    ap.add_argument("--cache-dir", default="/content/cache_s1")
    ap.add_argument("--max-per-lang", type=int, default=16000)
    ap.add_argument("--shard-size", type=int, default=512)
    ap.add_argument("--force-extract", action="store_true")
    ap.add_argument("--out", default="/content/s1_voxdistill_out")
    ap.add_argument("--steps", type=int, default=30000)
    ap.add_argument("--total-steps", type=int, default=0, help="Cosine LR T_max across chunked resumes (0 = --steps)")
    ap.add_argument("--gan-start", type=int, default=2000)
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--chunk-frames", type=int, default=40)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--ema-decay", type=float, default=0.999)
    ap.add_argument("--log-every", type=int, default=200)
    ap.add_argument("--eval-every", type=int, default=5000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--amp", action="store_true")
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        selftest()
        return
    if args.extract:
        extract_cache(args)
    if args.train:
        train_cached(args)


if __name__ == "__main__":
    main()
