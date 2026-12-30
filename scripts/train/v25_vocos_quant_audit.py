#!/usr/bin/env python3
"""Audit MIT charactr/vocos-mel-24khz weight-only INT8 quantization quality, size, and ORT RTF.

Compares FP32 vs:
  - int8_all:            all matrices >= 4096 params (embed, pwconv1/2, head.out) per-channel symmetric int8;
                         dwconv, LayerNorm, gamma, biases kept FP16/FP32.
  - int8_head_fp16:      same as int8_all except head.out (525k params) kept FP16.

Measures on 8 bilingual held-out clips + 12 V7c golden clips:
  - Exact serialized weight size (MB)
  - SI-SDR (dB) vs FP32 Vocos & multi-res Mel L1
  - High-frequency spectral flatness (4.5-8k, 8-12k) to guarantee zero quantization grit
  - Exports FP32 & INT8 ONNX to --export-dir (optional) and measures 1T / 2T onnxruntime RTF.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import os
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
import torch.nn as nn
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parent.parent.parent


class ConvNeXtBlock(nn.Module):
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
    def __init__(self, input_channels: int = 100, dim: int = 512, intermediate_dim: int = 1536, num_layers: int = 8):
        super().__init__()
        self.embed = nn.Conv1d(input_channels, dim, kernel_size=7, padding=3)
        self.norm = nn.LayerNorm(dim, eps=1e-6)
        self.convnext = nn.ModuleList([ConvNeXtBlock(dim, intermediate_dim) for _ in range(num_layers)])
        self.final_layer_norm = nn.LayerNorm(dim, eps=1e-6)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.embed(x)
        x = self.norm(x.transpose(1, 2)).transpose(1, 2)
        for blk in self.convnext:
            x = blk(x)
        return self.final_layer_norm(x.transpose(1, 2))


class ISTFTHead(nn.Module):
    def __init__(self, dim: int = 512, n_fft: int = 1024, hop_length: int = 256):
        super().__init__()
        self.out = nn.Linear(dim, n_fft + 2)
        self.n_fft = n_fft
        self.hop_length = hop_length
        self.register_buffer("window", torch.hann_window(n_fft), persistent=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.out(x).transpose(1, 2)  # [B, n_fft+2, T]
        mag, p = x.chunk(2, dim=1)
        mag = torch.exp(mag).clamp(max=1e2)
        S = mag * (torch.cos(p) + 1j * torch.sin(p))
        return torch.istft(
            S, n_fft=self.n_fft, hop_length=self.hop_length,
            win_length=self.n_fft, window=self.window, center=True,
        )


class Vocos24k(nn.Module):
    """Pure torch MIT charactr/vocos-mel-24khz (backbone + iSTFT head)."""
    def __init__(self, input_channels: int = 100, dim: int = 512, intermediate_dim: int = 1536, num_layers: int = 8):
        super().__init__()
        self.backbone = VocosBackbone(input_channels, dim, intermediate_dim, num_layers)
        self.head = ISTFTHead(dim, n_fft=1024, hop_length=256)

    def forward(self, mel: torch.Tensor) -> torch.Tensor:
        return self.head(self.backbone(mel))


class Vocos24kSpecExport(nn.Module):
    """ONNX-friendly export module: outputs (mag, cos_p, sin_p) or ConvTranspose iSTFT waveform."""
    def __init__(self, model: Vocos24k):
        super().__init__()
        self.backbone = model.backbone
        self.out = model.head.out
        n_fft = model.head.n_fft
        hop = model.head.hop_length
        # Precompute exact DFT inverse basis for ConvTranspose1d iSTFT (same trick as Paradee ConvSTFT)
        win = torch.hann_window(n_fft, dtype=torch.float64)
        k = torch.arange(n_fft // 2 + 1, dtype=torch.float64)[:, None]  # [513, 1]
        n = torch.arange(n_fft, dtype=torch.float64)[None, :]            # [1, 1024]
        ang = 2.0 * math.pi * k * n / n_fft
        scale = torch.full((n_fft // 2 + 1, 1), 2.0 / n_fft, dtype=torch.float64)
        scale[0, 0] = 1.0 / n_fft
        scale[-1, 0] = 1.0 / n_fft
        # real part weight: cos(2*pi*k*n/N) * scale * win; imag part weight: -sin(2*pi*k*n/N) * scale * win
        w_real = (torch.cos(ang) * scale * win[None, :]).float().unsqueeze(1)   # [513, 1, 1024]
        w_imag = (-torch.sin(ang) * scale * win[None, :]).float().unsqueeze(1)  # [513, 1, 1024]
        self.register_buffer("inv_basis", torch.cat([w_real, w_imag], dim=0))   # [1026, 1, 1024]
        self.register_buffer("win_sq", (win * win).float().view(1, 1, n_fft))
        self.n_fft = n_fft
        self.hop = hop

    def forward(self, mel: torch.Tensor) -> torch.Tensor:
        h = self.backbone(mel)
        x = self.out(h).transpose(1, 2)  # [B, 1026, T]
        mag, p = x.chunk(2, dim=1)
        mag = torch.exp(mag).clamp(max=1e2)
        real = mag * torch.cos(p)
        imag = mag * torch.sin(p)
        ri = torch.cat([real, imag], dim=1)  # [B, 1026, T]
        y = F.conv_transpose1d(ri, self.inv_basis, stride=self.hop, padding=0)
        # Window envelope normalization (exact match to torch.istft center=True)
        ones = torch.ones((1, 1, ri.shape[2]), dtype=mel.dtype, device=mel.device)
        env = F.conv_transpose1d(ones, self.win_sq, stride=self.hop, padding=0).clamp_min(1e-8)
        y = y / env
        pad = self.n_fft // 2
        return y[:, 0, pad:-pad]


def load_vocos24k(ckpt_path: Path) -> tuple[Vocos24k, torch.Tensor]:
    sd = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    m = Vocos24k()
    filtered = {k: v for k, v in sd.items() if (k.startswith("backbone.") or k.startswith("head.")) and not k.endswith("window")}
    m.load_state_dict(filtered, strict=True)
    m.eval()
    fb = sd["feature_extractor.mel_spec.mel_scale.fb"].float().clone()
    return m, fb


def extract_vocos_mel(wav: torch.Tensor, fb: torch.Tensor) -> torch.Tensor:
    """Exact charactr/vocos-mel-24khz 93.75Hz 100-Mel extractor (wav: [B, T], 24kHz)."""
    win = torch.hann_window(1024, device=wav.device, dtype=wav.dtype)
    spec = torch.stft(wav, n_fft=1024, hop_length=256, win_length=1024, window=win, center=True, return_complex=True).abs()
    mel = torch.matmul(fb.to(wav.device).T, spec)
    return torch.log(mel.clamp_min(1e-7))


def fake_quantize_per_channel_int8(w: torch.Tensor) -> tuple[torch.Tensor, int]:
    """Per-output-channel symmetric int8 weight-only quantization (exact Paradee .p8m scheme)."""
    # Reshape to [C_out, -1]
    c_out = w.shape[0]
    flat = w.detach().float().reshape(c_out, -1)
    amax = flat.abs().amax(dim=1, keepdim=True).clamp_min(1e-8)
    scale = amax / 127.0
    q = torch.clamp(torch.round(flat / scale), -127, 127)
    dq = (q * scale).reshape_as(w).to(w.dtype)
    # Serialized size: int8 weights + fp32 scale per out-channel
    n_bytes = w.numel() * 1 + c_out * 4
    return dq, n_bytes


def quantize_vocos_copy(model: Vocos24k, keep_head_fp16: bool = False) -> tuple[Vocos24k, dict[str, int]]:
    qm = copy.deepcopy(model)
    stats = {"int8_tensors": 0, "fp16_tensors": 0, "fp32_tensors": 0, "total_bytes": 0, "int8_params": 0, "fp16_params": 0}
    with torch.no_grad():
        for name, p in qm.named_parameters():
            is_big_mat = p.ndim >= 2 and p.numel() >= 4096 and ("dwconv" not in name)
            if is_big_mat and not (keep_head_fp16 and name.startswith("head.out.")):
                dq, nb = fake_quantize_per_channel_int8(p.data)
                p.data.copy_(dq)
                stats["int8_tensors"] += 1
                stats["int8_params"] += p.numel()
                stats["total_bytes"] += nb
            elif p.numel() >= 64:
                p.data.copy_(p.data.half().float())
                stats["fp16_tensors"] += 1
                stats["fp16_params"] += p.numel()
                stats["total_bytes"] += p.numel() * 2
            else:
                stats["fp32_tensors"] += 1
                stats["total_bytes"] += p.numel() * 4
    return qm, stats


def sisdr_db(ref: np.ndarray, est: np.ndarray) -> float:
    n = min(len(ref), len(est))
    r = ref[:n].astype(np.float64) - np.mean(ref[:n])
    e = est[:n].astype(np.float64) - np.mean(est[:n])
    alpha = np.dot(e, r) / (np.dot(r, r) + 1e-12)
    proj = alpha * r
    noise = e - proj
    return float(10.0 * np.log10((np.dot(proj, proj) + 1e-12) / (np.dot(noise, noise) + 1e-12)))


def band_flatness(wav: np.ndarray, sr: int = 24000) -> dict[str, float]:
    a = min(int(0.3 * sr), max(0, len(wav) // 6))
    b = min(len(wav), a + int(1.6 * sr))
    s = wav[a:b]
    if len(s) < 1024:
        s = wav
    w_np = np.hanning(1024)
    fr = np.fft.rfftfreq(1024, 1.0 / sr)
    out = {}
    for lo, hi in [(4500, 8000), (8000, 12000)]:
        m = (fr >= lo) & (fr < hi)
        vals = []
        for i in range(0, max(1, len(s) - 1024), 256):
            p = np.abs(np.fft.rfft(s[i : i + 1024] * w_np))[m] ** 2 + 1e-12
            vals.append(float(np.exp(np.mean(np.log(p))) / np.mean(p)))
        out[f"{lo/1000:.1f}-{hi/1000:.1f}k"] = round(float(np.median(vals)), 4) if vals else 0.0
    return out


def selftest() -> None:
    torch.manual_seed(0)
    m = Vocos24k(dim=64, intermediate_dim=128, num_layers=2).eval()
    exp = Vocos24kSpecExport(m).eval()
    mel = torch.randn(1, 100, 32)
    with torch.no_grad():
        y1 = m(mel)
        y2 = exp(mel)
    diff = (y1 - y2).abs().max().item()
    assert diff < 1e-4, f"ConvTranspose iSTFT mismatch: {diff}"
    print(f"SELFTEST PASS: ConvTranspose iSTFT max_abs_diff = {diff:.2e}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--ckpt", default=str(ROOT / ".tmp/vocos24k/pytorch_model.bin"))
    ap.add_argument("--out-dir", default=str(ROOT / "out/listen/v25_vocos_quant_audit"))
    ap.add_argument("--export-onnx", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        selftest()
        return

    ckpt = Path(args.ckpt)
    m_fp32, fb = load_vocos24k(ckpt)
    m_int8_all, st_all = quantize_vocos_copy(m_fp32, keep_head_fp16=False)
    m_int8_h16, st_h16 = quantize_vocos_copy(m_fp32, keep_head_fp16=True)

    # Verify ConvTranspose iSTFT exact match on real Vocos-24kHz weights
    exp_fp32 = Vocos24kSpecExport(m_fp32).eval()
    with torch.no_grad():
        tm = torch.randn(1, 100, 48)
        istft_diff = (m_fp32(tm) - exp_fp32(tm)).abs().max().item()
    print(f"ConvTranspose iSTFT vs torch.istft max_abs_diff = {istft_diff:.2e}")

    # Collect 8 held-out bilingual clips + 12 V7c golden clips
    clips: list[tuple[str, Path]] = []
    d5 = ROOT / "out/listen/v25_s1_v5_clarity_snake"
    for p in sorted(d5.glob("s015000_*_gt.wav")):
        clips.append((p.name.replace("s015000_", "").replace("_gt.wav", ""), p))

    g1k = ROOT / "data/v25_corpus_v7c_1k/golden_manifest.jsonl"
    if g1k.exists():
        by_b: dict[str, list[dict]] = {}
        for l in open(g1k, encoding="utf-8"):
            r = json.loads(l)
            by_b.setdefault(r["bucket"], []).append(r)
        for b in ("zh_core", "zh_short", "cs", "en"):
            for i, r in enumerate(by_b.get(b, [])[:3]):
                clips.append((f"v7c_{b}_{i}", Path(r["wav"])))

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    variants = [
        ("fp32", m_fp32, {"total_bytes": sum(p.numel() * 4 for p in m_fp32.parameters())}),
        ("int8_all", m_int8_all, st_all),
        ("int8_head_fp16", m_int8_h16, st_h16),
    ]

    summary = {"n_clips": len(clips), "istft_convtranspose_diff": float(istft_diff), "variants": {}}
    fp32_wavs: dict[str, np.ndarray] = {}
    fp32_mels: dict[str, torch.Tensor] = {}

    for vname, vm, vstats in variants:
        sdrs_vs_fp32, mel_l1_vs_fp32, mel_l1_vs_gt = [], [], []
        f45_list, f80_list = [], []
        torch.set_num_threads(1)
        t_wall, t_audio = 0.0, 0.0
        for cname, cpath in clips:
            g, sr = sf.read(cpath, dtype="float32")
            if g.ndim > 1:
                g = g.mean(axis=1)
            assert sr == 24000
            mel = extract_vocos_mel(torch.from_numpy(g).unsqueeze(0), fb)
            with torch.no_grad():
                t0 = time.perf_counter()
                y = vm(mel).squeeze(0).numpy()
                t_wall += time.perf_counter() - t0
            y = np.clip(y[: len(g)], -1.0, 1.0)
            t_audio += len(g) / sr
            if vname == "fp32":
                fp32_wavs[cname] = y
                fp32_mels[cname] = extract_vocos_mel(torch.from_numpy(y).unsqueeze(0), fb)
                sf.write(out_dir / f"{cname}_gt.wav", g, sr)
            sf.write(out_dir / f"{cname}_{vname}.wav", y, sr)
            y_mel = extract_vocos_mel(torch.from_numpy(y).unsqueeze(0), fb)
            mel_l1_vs_gt.append(float((y_mel - mel).abs().mean().item()))
            if vname != "fp32":
                sdrs_vs_fp32.append(sisdr_db(fp32_wavs[cname], y))
                mel_l1_vs_fp32.append(float((y_mel - fp32_mels[cname]).abs().mean().item()))
            fl = band_flatness(y, sr)
            f45_list.append(fl["4.5-8.0k"])
            f80_list.append(fl["8.0-12.0k"])

        rec = {
            "size_mb": round(vstats["total_bytes"] / (1024 * 1024), 2),
            "rtf_1t_torch": round(t_audio / max(t_wall, 1e-6), 1),
            "mel_l1_vs_gt": round(float(np.mean(mel_l1_vs_gt)), 5),
            "mel_l1_vs_fp32": round(float(np.mean(mel_l1_vs_fp32)), 5) if mel_l1_vs_fp32 else 0.0,
            "sisdr_vs_fp32_db": round(float(np.mean(sdrs_vs_fp32)), 2) if sdrs_vs_fp32 else None,
            "sisdr_vs_fp32_min_db": round(float(np.min(sdrs_vs_fp32)), 2) if sdrs_vs_fp32 else None,
            "flat_45_8k": round(float(np.mean(f45_list)), 4),
            "flat_8_12k": round(float(np.mean(f80_list)), 4),
        }
        summary["variants"][vname] = rec
        print(f"[{vname:15s}] size={rec['size_mb']:5.2f} MB | mel_vs_gt={rec['mel_l1_vs_gt']:.5f} | "
              f"mel_vs_fp32={rec['mel_l1_vs_fp32']:.5f} | sisdr_vs_fp32={rec['sisdr_vs_fp32_db']} dB "
              f"(min={rec['sisdr_vs_fp32_min_db']}) | flat4.5-8k={rec['flat_45_8k']} | flat8-12k={rec['flat_8_12k']} | "
              f"1T={rec['rtf_1t_torch']}x RT")

    if args.export_onnx:
        import onnxruntime as ort
        from onnxruntime.quantization import QuantType, quantize_dynamic

        onnx_dir = ROOT / ".tmp/vocos24k"
        fp32_onnx = onnx_dir / "vocos24k_fp32.onnx"
        int8_onnx = onnx_dir / "vocos24k_int8.onnx"
        dummy = torch.randn(1, 100, 128)
        torch.onnx.export(
            exp_fp32,
            (dummy,),
            str(fp32_onnx),
            input_names=["mel"],
            output_names=["wav"],
            dynamic_axes={"mel": {2: "frames"}, "wav": {1: "samples"}},
            opset_version=17,
            dynamo=False,
        )
        quantize_dynamic(
            str(fp32_onnx),
            str(int8_onnx),
            weight_type=QuantType.QInt8,
            op_types_to_quantize=["MatMul", "Gemm"],
        )
        # Benchmark ORT 1T & 2T
        mel_test = extract_vocos_mel(torch.from_numpy(sf.read(clips[0][1], dtype="float32")[0]).unsqueeze(0), fb).numpy()
        dur_test = mel_test.shape[2] * 256 / 24000.0
        ort_res = {}
        for label, path in [("onnx_fp32", fp32_onnx), ("onnx_int8", int8_onnx)]:
            mb = path.stat().st_size / (1024 * 1024)
            rtfs = {}
            for nt in (1, 2):
                so = ort.SessionOptions()
                so.intra_op_num_threads = nt
                so.inter_op_num_threads = 1
                sess = ort.InferenceSession(str(path), sess_options=so, providers=["CPUExecutionProvider"])
                # warmup
                for _ in range(3):
                    y_ort = sess.run(None, {"mel": mel_test})[0]
                t0 = time.perf_counter()
                n_runs = 20
                for _ in range(n_runs):
                    y_ort = sess.run(None, {"mel": mel_test})[0]
                dt = (time.perf_counter() - t0) / n_runs
                rtfs[f"{nt}T"] = round(dur_test / dt, 1)
            sdr = sisdr_db(fp32_wavs[clips[0][0]], y_ort[0])
            ort_res[label] = {"size_mb": round(mb, 2), "rtf": rtfs, "sisdr_vs_torch_fp32_db": round(sdr, 2)}
            print(f"[ORT {label:10s}] size={mb:5.2f} MB | 1T={rtfs['1T']}x RT | 2T={rtfs['2T']}x RT | sisdr_vs_fp32={sdr:.2f} dB")
        summary["onnx_ort"] = ort_res

    with open(out_dir / "quant_audit.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"Saved audit -> {out_dir / 'quant_audit.json'}")


if __name__ == "__main__":
    main()
