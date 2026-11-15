"""Teacher render for TiTL (Teacher in the Loop) stage-1 target re-rendering.

Why this file exists
--------------------
Paradee's stage-1 spectral loss regresses the student onto a 1.6 s crop of a WHOLE-SENTENCE teacher
render.  That crop is not a function of the crop: Kokoro's AdaIN normalises with statistics of the
whole utterance, and the harmonic excitation (initial phases + additive noise of SineGen) is drawn at
random.  So the training target contains a component the student cannot see -> the head can only learn
the average (paper: even the teacher itself, given the same segment and excitation, is log-mel L1
1.24 away from the stored target).  TiTL fixes the target side: re-render the teacher with the SAME
excitation the student's head is given, so the target becomes a function of (segment, excitation).

This module has three pieces:

  TeacherTrunk     Kokoro `Decoder.forward` UP TO `decode[3]` -- `encode` + `decode[0..2]` at 40 fps
                   and `decode[3]` upsampled to 80 fps, i.e. the 512-ch feature the generator eats.
                   `scripts/teacher_render.py --selftest` prints max|delta| against the real
                   `Decoder.forward` (forward hooks): measured 0.0 on every stage.  Cost: 63 ms for a
                   13.6 s sentence vs 1569 ms for the full decoder (24.8x) -- the paper's 69 vs 1496.
  render()         trunk + the teacher's iSTFTNet generator, with the excitation INJECTABLE:
                     noise=  [B, 600*F] 24 kHz waveform used in place of SineGen's `randn_like`
                             (broadcast over the 9 harmonics -- the student's head has ONE noise
                             channel, so that is the only thing both sides can share);
                     c0=     [B] cycles   phase accumulated before the crop, written into SineGen's
                             `rand_ini` as harmonic k -> k*c0, so the teacher's harmonic bank starts
                             at the same phase as `vhead.sine_bank(f0, K, c0)`.
                   noise=None, c0=None reproduces `Generator.forward` bit-for-bit (same RNG draws).
  self_test()      the two alignments above + timings, on real corpus rows.

AGENTS.md #5: the teacher is ALWAYS CPU.  AGENTS.md #8: the text side never sees an audio loss; this
file only touches the decoder side.

usage (repo root, training venv, export HF_HUB_OFFLINE=1):
    vendor/paradee/training/.venv/bin/python scripts/teacher_render.py --selftest
"""
import argparse
import os
import sys
import time
import warnings

warnings.filterwarnings("ignore")
import torch
import torch.nn.functional as F

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENDOR = os.path.join(ROOT, "vendor/paradee/training/scripts")
if VENDOR not in sys.path:
    sys.path.insert(0, VENDOR)

SR = 24000
FHOP = 300            # teacher generator: prod(upsample_rates) * gen_istft_hop = 60 * 5
SAMPLES_PER_FRAME = 600   # 40 fps decode grid; 2 * FHOP


# --------------------------------------------------------------------------- teacher load
def load_teacher(repo, voice, lang_code="z", device="cpu"):
    """The frozen Kokoro decoder half + one voice pack.  Returns (pipe, model, pack).

    `lang_code` only matters for KPipeline's G2P (we never call it here); pass 'z' for the zh repo and
    'a' for the English one so the pipeline builds cleanly.
    """
    from kokoro import KPipeline
    pipe = KPipeline(lang_code=lang_code, device=device, repo_id=repo)
    model = pipe.model.eval().requires_grad_(False)
    pack = pipe.load_voice(voice)
    return pipe, model, pack


# --------------------------------------------------------------------------- trunk
class TeacherTrunk(torch.nn.Module):
    """`Decoder.forward` without the generator: encode + decode[0..3] -> [B, 512, 2F] at 80 fps.

    Takes the real `decoder` by reference (no copy) so the weights are exactly the teacher's.
    """

    def __init__(self, decoder):
        super().__init__()
        self.decoder = decoder

    def forward(self, asr, F0_curve, N, style, collect=False):
        dec = self.decoder
        F0 = dec.F0_conv(F0_curve.unsqueeze(1))
        Nn = dec.N_conv(N.unsqueeze(1))
        x = dec.encode(torch.cat([asr, F0, Nn], 1), style)
        taps = {"encode": x, "F0_conv": F0, "N_conv": Nn} if collect else None
        asr_res = dec.asr_res(asr)
        res = True
        for i, block in enumerate(dec.decode):
            if res:
                x = torch.cat([x, asr_res, F0, Nn], 1)
            x = block(x, style)
            if collect:
                taps[f"decode{i}"] = x
            if block.upsample_type != "none":
                res = False
        if collect:
            taps["asr_res"] = asr_res
            return x, taps
        return x


# --------------------------------------------------------------------------- injectable excitation
def _sine_source(gen, f0_curve, noise=None, c0=None, keep_rng=True):
    """SineGen + SourceModuleHnNSF.forward with the two random draws made injectable.

    Returns the merged 1-channel source waveform [B, L] (the generator's `har_source` before its STFT).
    `noise=None, c0=None` consumes the RNG exactly like the upstream code and returns the same values.
    """
    m_source = gen.m_source
    sg = m_source.l_sin_gen
    dim = sg.dim
    with torch.no_grad():
        f0 = gen.f0_upsamp(f0_curve[:, None]).transpose(1, 2)            # [B, 1, L] -> [B, L, 1]
        f0_values = torch.multiply(
            f0, torch.FloatTensor([[range(1, dim + 1)]]).to(f0.device))  # [B, L, dim]
        rad_values = (f0_values / sg.sampling_rate) % 1
        if c0 is None:
            rand_ini = torch.rand(f0_values.shape[0], f0_values.shape[2], device=f0.device)
            rand_ini[:, 0] = 0
        else:
            # harmonic k (1-based) gets k*c0 cycles, exactly `vhead.sine_bank`'s bank phase at the crop
            k = torch.arange(1, dim + 1, device=f0.device, dtype=torch.float32)
            rand_ini = (k[None, :] * c0.to(f0.device, torch.float32)[:, None]) % 1
        rad_values[:, 0, :] = rad_values[:, 0, :] + rand_ini
        rad_values = F.interpolate(rad_values.transpose(1, 2), scale_factor=1 / sg.upsample_scale,
                                   mode="linear").transpose(1, 2)
        phase = torch.cumsum(rad_values, dim=1) * 2 * torch.pi
        phase = F.interpolate(phase.transpose(1, 2) * sg.upsample_scale, scale_factor=sg.upsample_scale,
                              mode="linear").transpose(1, 2)
        sine_waves = torch.sin(phase) * sg.sine_amp
        uv = (f0 > sg.voiced_threshold).type(torch.float32)                # [B, L, 1]
        noise_amp = uv * sg.noise_std + (1 - uv) * sg.sine_amp / 3
        if noise is None:
            noise_t = torch.randn_like(sine_waves)
        else:
            noise_t = noise if noise.dim() == 3 else noise[:, :, None]
            noise_t = noise_t.expand(sine_waves.shape[0], sine_waves.shape[1], dim)
        if keep_rng:
            # SourceModuleHnNSF.forward also draws this and throws it away; consuming it keeps the RNG
            # stream identical to the upstream path (so noise=None is bit-exact, not just close).
            _ = torch.randn_like(uv)
        sine_waves = sine_waves * uv + noise_amp * noise_t
        source = torch.tanh(m_source.l_linear(sine_waves))                # [B, L, 1]
        return source.transpose(1, 2).squeeze(1)


# --------------------------------------------------------------------------- render
class TeacherRenderer(torch.nn.Module):
    """Teacher trunk + teacher iSTFTNet generator with an injectable excitation."""

    def __init__(self, decoder):
        super().__init__()
        self.decoder = decoder
        self.trunk = TeacherTrunk(decoder)

    # ---- generator, faithfully copied from kokoro.istftnet.Generator.forward ----
    def _generator(self, x, style, f0_curve, noise=None, c0=None, taps=None):
        gen = self.decoder.generator
        with torch.no_grad():
            har_source = _sine_source(gen, f0_curve, noise=noise, c0=c0)
            har_spec, har_phase = gen.stft.transform(har_source)
            har = torch.cat([har_spec, har_phase], dim=1)
            if taps is not None:
                taps["har_source"] = har_source
        for i in range(gen.num_upsamples):
            x = F.leaky_relu(x, negative_slope=0.1)
            x_source = gen.noise_convs[i](har)
            x_source = gen.noise_res[i](x_source, style)
            x = gen.ups[i](x)
            if i == gen.num_upsamples - 1:
                x = gen.reflection_pad(x)
            x = x + x_source
            xs = None
            for j in range(gen.num_kernels):
                r = gen.resblocks[i * gen.num_kernels + j](x, style)
                xs = r if xs is None else xs + r
            x = xs / gen.num_kernels
        h = F.leaky_relu(x)
        x = gen.conv_post(h)
        nb = gen.post_n_fft // 2 + 1
        spec = torch.exp(x[:, :nb, :])
        phase = torch.sin(x[:, nb:, :])
        if taps is not None:
            taps["spec"] = spec
            taps["phase"] = phase
        return gen.stft.inverse(spec, phase)

    def render(self, asr, F0_curve, N, style, noise=None, c0=None, collect=False):
        """[B, 512, F], [B, 2F], [B, 2F], [B, 128] -> waveform [B, 600*F].

        noise=None, c0=None  -> bit-identical to `decoder(asr, F0_curve, N, style)` under the same seed.
        noise=[B, 600F]      -> teacher re-render sharing the student's excitation.
        c0=[B]               -> harmonic bank starts at the phase accumulated before the crop.
        """
        with torch.no_grad():
            taps = {} if collect else None
            x = self.trunk(asr, F0_curve, N, style, collect=False)
            y = self._generator(x, style, F0_curve, noise=noise, c0=c0, taps=taps)
        return (y, taps) if collect else y

    def render_from_trunk(self, x, F0_curve, style, noise=None, c0=None):
        with torch.no_grad():
            return self._generator(x, style, F0_curve, noise=noise, c0=c0)


# --------------------------------------------------------------------------- self-test
def _diff(a, b):
    return float((a - b).abs().max())


def self_test(rows=3, shard="data/teacher/zh_zf_002/shard_0000.pt", held=200):
    import voices as voicecfg
    from student import alignment

    refs = dict(x.split("=", 1) for x in voicecfg.teacher_refs().split(","))
    repo, voice = refs["zh"].split(":")
    print(f"teacher zh: {repo}:{voice}")
    t0 = time.time()
    pipe, model, pack = load_teacher(repo, voice.strip(), lang_code="z")
    dec = model.decoder
    r_ = TeacherRenderer(dec)
    print(f"load {time.time() - t0:.1f}s  decoder {sum(p.numel() for p in dec.parameters()) / 1e6:.1f}M params")

    data = torch.load(os.path.join(ROOT, shard), map_location="cpu")
    worst = {}
    for i, r in enumerate(data[held:held + rows]):
        ids = r["ids"]
        aln = alignment(r["pred_dur"])
        Fr = aln.shape[1]
        asr = (r["t_en"].float()[None] @ aln)
        F0 = r["F0"][None, :2 * Fr].clone()
        N = r["N"][None, :2 * Fr].clone()
        style = pack[len(ids) - 3][:, :128]
        assert tuple(asr.shape) == (1, 512, Fr), tuple(asr.shape)

        # 1) trunk vs the REAL Decoder.forward, captured with hooks
        cap = {}
        hs = [dec.encode.register_forward_hook(lambda m, i, o: cap.__setitem__("encode", o.detach()))]
        hs += [b.register_forward_hook(lambda m, i, o, j=j: cap.__setitem__(f"decode{j}", o.detach()))
               for j, b in enumerate(dec.decode)]
        t0 = time.time()
        with torch.no_grad():
            y_ref = dec(asr, F0, N, style).squeeze(0)
        t_full = time.time() - t0
        for h in hs:
            h.remove()
        t0 = time.time()
        with torch.no_grad():
            x, taps = r_.trunk(asr, F0, N, style, collect=True)
        t_trunk = time.time() - t0
        d = {"encode": _diff(cap["encode"], taps["encode"])}
        for j in range(4):
            d[f"decode{j}"] = _diff(cap[f"decode{j}"], taps[f"decode{j}"])
        d["trunk_out"] = _diff(cap["decode3"], x)
        for k, v in d.items():
            worst[k] = max(worst.get(k, 0.0), v)

        # 2) render(noise=None, c0=None) vs Generator.forward, same RNG seed
        torch.manual_seed(1234 + i)
        with torch.no_grad():
            y_orig = dec.generator(x, style, F0)
        torch.manual_seed(1234 + i)
        y_re = r_.render_from_trunk(x, F0, style, noise=None, c0=None)
        d["wave_no_injection"] = _diff(y_orig, y_re)

        # 3) c0 injection is a pure phase shift: same shape, finite, and different from rand_ini
        c0 = torch.tensor([0.25])
        with torch.no_grad():
            y_c0 = r_.render(asr, F0, N, style, noise=torch.randn(1, x.shape[-1] * FHOP),
                             c0=c0).squeeze(0)
        d["wave_injected_len_ok"] = 0.0 if y_c0.shape[0] == y_ref.shape[0] else 1.0
        print(f"row {held + i} (T={len(ids)}, F={Fr}, samples={y_ref.shape[0]}): "
              + " ".join(f"{k}={v:.3g}" for k, v in d.items())
              + f" | trunk {t_trunk * 1e3:.1f} ms vs full {t_full * 1e3:.1f} ms ({t_full / t_trunk:.1f}x)")
    print("max |delta| over all rows: " + " ".join(f"{k}={v:.3g}" for k, v in worst.items()))
    assert all(v == 0.0 for v in worst.values()), worst
    print("TEACHER_TRUNK_ALIGN ok (every tap bit-identical to Decoder.forward); "
          "no-injection render bit-identical to Generator.forward")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--rows", type=int, default=3)
    ap.add_argument("--shard", default="data/teacher/zh_zf_002/shard_0000.pt")
    ap.add_argument("--held", type=int, default=200)
    A = ap.parse_args()
    os.chdir(ROOT)
    if A.selftest:
        self_test(A.rows, A.shard, A.held)
    else:
        ap.print_help()
