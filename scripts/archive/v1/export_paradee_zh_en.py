"""Export the bilingual (en+zh) 2-voice student as ONE ONNX graph -- our fork of
vendor/paradee/training/scripts/export_paradee_v1_2.py.

Differences from upstream (both are deliberate):
 1. `durations` is a REAL second graph output. Upstream's runtime (paradee/tts.py) hunts for an
    internal node called "/Clip_output_0" to recover per-token frame counts for with_timestamps.
    That name only exists in the graphs the upstream author exported; our torch 2.14 names the node
    differently (checked: the file we export has no "/Clip_output_0"). Depending on an internal
    node name is an implicit contract that breaks whenever the exporter changes, so we expose the
    tensor instead: {waveform [1,S] float32, durations [1,T] int64}. scripts/paradee_zh.py reads it.
 2. `--voices` order is the style-row order (AGENTS.md #7) and is asserted against the config.
 3. P4 (deterministic inference): the excitation noise `torch.randn_like(e)` inside the head is the
    ONLY source of run-to-run variation (measured: the same phonemes twice differ by max|dw| 0.13-0.24
    on the shipped int8 graph). With `--noise-input` (the default) `noise` becomes a real 4th graph
    input, so the runtime can feed a fixed draw and the graph becomes a pure function:
        noise [1, noise_len] float32 -> Slice/Tile to exactly S = 600 * sum(durations) samples.
    The fit is 3 extra nodes (Slice) or 10 with Tile; we keep Tile so ANY buffer length >= 1 works
    (measured cost: +455 B on the fp32 graph, i.e. inside the 1024 B size gate).
    The generator maths is untouched -- only the SOURCE of the noise changes; on the same noise draw
    the new graph and the old graph agree to int8 round-off (checked by .tmp/bench/p4/verify_p4.py).
    `--no-random-noise` reproduces the v1.0 artifact (graph draws its own RandomNormalLike).

Usage (repo root):
  python scripts/export_paradee_zh_en.py checkpoints/vh_zh_en/last.pt \
      --text checkpoints/text_s+mlp_zh_en/last.pt --config data/config_zh.json \
      --voices "$(python scripts/voices.py | awk '/^voices/{print $2}' | tr -d "[]'\" ")" \
      --out models/paradee_zh_en

Original header follows.
--- Export Paradee 1.2 (four voices) as ONE ONNX graph: input_ids [1,T] int64, speed [1] float, voice [1] int64 (row of
the style tables, VOICES order) -> waveform [1,S] float at 24 kHz. Same graph as export_paradee_v1_1.py, with the voice
picking the text side's and the decoder's style vectors. The head is rewritten without complex numbers (conv1d DFT bases), checked against the torch head on the
same noise, then written as fp32 and as the small copy (int8 weights, fp16 vectors, DFT bases generated at load time).
usage: export_paradee_v1_2.py DEC_CKPT --text TEXT_CKPT [--config config.json] [--out models/paradee_v1.2]
With the released weights from https://huggingface.co/sahilmahendrakar/Paradee-8M-v1.2 (see training/README.md, step 6):
  export_paradee_v1_2.py hf/pytorch/decoder.pt --text hf/pytorch/text_side.pt --config hf/config.json"""
import sys, glob, os, time, argparse, warnings, torch, numpy as np, torch.nn as nn, torch.nn.functional as F
warnings.filterwarnings("ignore")
# run from the repo root: upstream modules live in vendor/, our data/checkpoints paths are repo-relative
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vendor/paradee/training/scripts"))
from student import TextStudent, alignment
import json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import voices as voices_cfg   # export order must equal data/config_zh.json voices order (AGENTS.md #7)
from vhead import VDecoder, SR, FHOP
from torch.nn.utils import remove_weight_norm
from torch.nn.utils.parametrize import is_parametrized, remove_parametrizations
ap = argparse.ArgumentParser(); ap.add_argument("dec"); ap.add_argument("--text", required=True); ap.add_argument("--out", default="models/paradee_v1.2")
ap.add_argument("--config", help="config.json with the phoneme vocab (default: the one next to the folder that holds --text)")
ap.add_argument("--voices", default="", help="style-table order used in training (default: derived from "
                                              "data/config_zh.json; asserted against that config below)")
# P4: deterministic inference. The excitation noise becomes a graph input (see the module docstring).
ap.add_argument("--noise-input", dest="noise_input", action="store_true", default=True,
                help="expose the head's excitation noise as a 4th graph input `noise` [1,N] (default; "
                     "makes the graph a pure function of its inputs)")
ap.add_argument("--no-random-noise", dest="noise_input", action="store_false",
                help="v1.0 behaviour: leave RandomNormalLike in the graph (each call draws its own "
                     "noise -> same input twice gives different audio)")
ap.add_argument("--noise-seed", type=int, default=20261115,
                help="seed of the noise draw used by the export-time self-checks (reproducible logs)")
A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
_cfg_path = A.config or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(A.text))), "config.json")
_cfg = json.load(open(_cfg_path))
# AGENTS #7: a permuted --voices exports a silently swapped style table and NOTHING downstream can
# detect it (the ONNX graph carries no names), so the order is asserted here -- the only place that
# sees both the export order and the config the runtime will be given -- and before any model loads.
# The invariant that matters is "--voices == the order in the config that ships next to the artifact",
# i.e. exactly the file passed as --config; `data/config_zh.json` is only the fallback default. (The
# old code always compared against data/config_zh.json, which makes it impossible to export the
# 2-voice package while that file is mid voice-experiment with 3 voices.)
_declared = list(_cfg["voices"]) if _cfg.get("voices") else None
if not A.voices:
    A.voices = ",".join(_declared or voices_cfg.voices())
VOICES = A.voices.split(",")
if _declared is not None and VOICES != _declared:
    raise SystemExit(f"export --voices {VOICES} != {os.path.basename(_cfg_path)}['voices'] {_declared} "
                     f"(AGENTS.md #7: the deployed config.json must list the same voices in the same "
                     f"order, or the runtime swaps languages)")
if _declared is None and VOICES != voices_cfg.voices():
    raise SystemExit(f"export --voices {VOICES} != {voices_cfg.ZH_CFG}['voices'] {voices_cfg.voices()} "
                     f"(AGENTS.md #7: the deployed config.json must list the same voices in the same "
                     f"order, or the runtime swaps languages)")
if os.path.abspath(_cfg_path) != os.path.abspath(voices_cfg.ZH_CFG) and VOICES != voices_cfg.voices():
    print(f"NOTE: exporting the {len(VOICES)} voices of {_cfg_path} ({VOICES}); "
          f"{os.path.relpath(voices_cfg.ZH_CFG)} currently lists {voices_cfg.voices()} -- "
          f"the artifact's own config.json is what the runtime reads (AGENTS.md #7)")

def strip(m):
    for x in m.modules():
        try: remove_weight_norm(x)
        except Exception: pass
        if is_parametrized(x, "weight"):
            try: remove_parametrizations(x, "weight", leave_parametrized=True)
            except Exception: pass

class ConvSTFT(nn.Module):
    """torch.stft / torch.istft (hann, centre, reflect) as conv1d / conv_transpose1d with real and imaginary parts kept apart."""
    def __init__(self, n, hop):
        super().__init__(); self.n, self.hop, self.K = n, hop, n // 2 + 1; w = torch.hann_window(n, dtype=torch.float64); k = torch.arange(self.K, dtype=torch.float64)[:, None]
        ang = 2 * torch.pi * ((k * torch.arange(n, dtype=torch.float64)) % n) / n; c = torch.full((self.K, 1), 2.0, dtype=torch.float64); c[0] = c[-1] = 1
        self.register_buffer("fwd", (torch.cat([torch.cos(ang), -torch.sin(ang)]) * w).float()[:, None])
        self.register_buffer("inv", (torch.cat([torch.cos(ang) * c, -torch.sin(ang) * c]) / n * w).float()[:, None]); self.register_buffer("w2", (w ** 2).float()[None, None])
    def transform(self, x):   # [B,S] -> re, im [B,K,frames]
        y = F.conv1d(F.pad(x[:, None], (self.n // 2, self.n // 2), mode="reflect"), self.fwd, stride=self.hop); return y[:, :self.K], y[:, self.K:]
    def inverse(self, re, im):
        y = F.conv_transpose1d(torch.cat([re, im], 1), self.inv, stride=self.hop)[:, 0]
        env = F.conv_transpose1d(torch.ones_like(re[:1, :1]), self.w2, stride=self.hop)[:, 0]
        return (y / env.clamp_min(1e-8))[:, self.n // 2: -(self.n // 2)]

class HeadX(nn.Module):
    """SourceFilterHead2.forward without complex ops, float64 on-device tricks or repeat_interleave."""
    def __init__(self, h):
        super().__init__(); self.h = h; self.st = ConvSTFT(h.n_fft, h.hop); self.sb = ConvSTFT(150, 75)
        self.register_buffer("k", torch.arange(1, h.K + 1).float()[None, :, None]); self.register_buffer("fr", torch.linspace(0, SR / 2, h.nb)[None, :, None])
    def forward(self, x, f0, noise=None):
        h = self.h; n = x.shape[2]; T = n * h.up; S = n * FHOP
        z = h.norm0(h.inp(x).transpose(1, 2)).transpose(1, 2)
        for b in h.blocks: z = b(z)
        hn = h.norm1(z.transpose(1, 2)); o = h.out(hn).view(1, T, h.C * h.G + 1); o = torch.cat([o, o[:, -1:]], 1)
        g = (o[..., :-1].reshape(1, T + 1, h.C, h.G) @ h.M.T).permute(0, 2, 3, 1)
        gh, gn = torch.exp(g[:, 0].clamp(max=6)), torch.exp(g[:, 3].clamp(max=6)); um = torch.sqrt(g[:, 1] ** 2 + g[:, 2] ** 2).clamp_min(1e-4); ur, ui = g[:, 1] / um, g[:, 2] / um
        # sine bank (vhead.sine_bank): running phase in float64 at frame rate, wrapped, then interpolated between frame centres
        r = f0.double() * FHOP / SR; c = torch.cumsum(r, 1); c = (c - torch.floor(c)).float(); d = torch.cat([r[:, 1:], torch.zeros_like(r[:, :1])], 1).float()
        t = torch.arange(S, device=x.device); p = (t.float() + 0.5) / FHOP - 0.5; i = torch.clamp(torch.floor(p), min=0).long(); i = torch.minimum(i, (n - 1) * torch.ones_like(i)); frac = torch.clamp(p - i.float(), 0, 1)
        cyc = c[:, i] + frac * d[:, i]; f0s = f0[:, t // FHOP]; uv = (f0s > 10).float()
        amp = ((f0s[:, None] * self.k < 11000).float() * uv[:, None])
        e = (torch.sin(2 * torch.pi * self.k * cyc[:, None]) * amp).sum(1) * 0.1
        nz = torch.randn_like(e) if noise is None else noise
        Er, Ei = self.st.transform(e); Nr, Ni = self.st.transform(nz); j = 0
        for m in range(1, h.mod + 1):
            for fn in (torch.cos, torch.sin):
                a = g[:, 4 + j]; mr, mi = self.st.transform(nz * uv * fn(2 * torch.pi * m * cyc)); Nr = Nr + a * mr; Ni = Ni + a * mi; j += 1
        f0f = torch.cat([f0[:, torch.arange(T, device=x.device) // h.up], f0[:, -1:]], 1).clamp_min(60); ang = 2 * torch.pi * (self.fr / f0f[:, None]) * (0.5 * torch.tanh(o[..., -1])[:, None])
        Hr = gh * (ur * torch.cos(ang) - ui * torch.sin(ang)); Hi = gh * (ur * torch.sin(ang) + ui * torch.cos(ang))
        y = self.st.inverse(Er * Hr - Ei * Hi + Nr * gn, Er * Hi + Ei * Hr + Ni * gn)
        if h.burst:
            gb = torch.exp((h.out_b(hn).view(1, n * 4, h.Gb) @ h.Mb.T).clamp(max=6)).transpose(1, 2); gb = torch.cat([gb, gb[..., -1:]], -1)
            br, bi = self.sb.transform(nz.flip(-1)); y = y + self.sb.inverse(br * gb, bi * gb)
        return y

class Paradee2(nn.Module):
    def __init__(self, ts, vd): super().__init__(); self.ts, self.vd, self.head = ts, vd, HeadX(vd.head)
    def text(self, ids, s):
        t = self.ts; p = t.predictor
        d_en = t.bert_encoder(t.bert(ids, attention_mask=torch.ones_like(ids))).transpose(-1, -2)
        x = d_en; T = ids.shape[1]; sx = s[:, :, None].expand(-1, -1, T); x = torch.cat([x, sx], 1)
        for b in p.text_encoder.lstms:
            if isinstance(b, nn.LSTM): x = b(x.transpose(-1, -2))[0].transpose(-1, -2)
            else: x = torch.cat([b(x.transpose(-1, -2), s).transpose(-1, -2), sx], 1)
        d = x.transpose(-1, -2); dur = torch.sigmoid(p.duration_proj(p.lstm(d)[0])).sum(-1)[0]
        e = t.text_encoder; h = e.embedding(ids).transpose(1, 2)
        for c in e.cnn: h = c(h)
        return d, dur, t.asr_proj(e.lstm(h.transpose(1, 2))[0]).transpose(-1, -2)
    def trunk(self, asr, F0_curve, N, s):
        v = self.vd; F0 = v.F0_conv(F0_curve.unsqueeze(1)); Nn = v.N_conv(N.unsqueeze(1))
        x = v.encode(torch.cat([asr, F0, Nn], 1), s); asr_res = v.asr_res(asr); res = True
        for block in v.decode:
            if res: x = torch.cat([x, asr_res, F0, Nn], 1)
            x = block(x, s)
            if block.upsample_type != "none": res = False
        return x
    def forward(self, input_ids, speed, voice, noise=None):
        d, dur, asr_tok = self.text(input_ids, self.ts.style[voice])
        n = torch.clamp(torch.round(dur / speed), min=1).long()
        end = torch.cumsum(n, 0); start = end - n; f = torch.arange(end[-1])[None]
        aln = ((f >= start[:, None]) & (f < end[:, None])).float()[None]
        F0, N = self.ts.predictor.F0Ntrain(d.transpose(-1, -2) @ aln, self.ts.style[voice])
        wave = self.head(self.trunk(asr_tok @ aln, F0, N, self.vd.style[voice]), F0, noise)
        # `durations` is the per-token frame count the waveform length was built from (sum == S/600).
        # Exposed as a graph output so the runtime never depends on an internal node name.
        return wave, n[None]

ts = TextStudent("s+mlp", n_voices=len(VOICES)).eval(); ts.load_state_dict(torch.load(A.text, map_location="cpu")["model"])
vd = VDecoder(head="v2", dim=160, blocks=4, n_voices=len(VOICES)).eval(); vd.load_state_dict(torch.load(A.dec, map_location="cpu")["model"])
ts0 = TextStudent("s+mlp", n_voices=len(VOICES)).eval(); ts0.load_state_dict(ts.state_dict())   # unstripped copies for the check
vd0 = VDecoder(head="v2", dim=160, blocks=4, n_voices=len(VOICES)).eval(); vd0.load_state_dict(vd.state_dict())
strip(ts); strip(vd); m = Paradee2(ts, vd).eval()
vocab = _cfg["vocab"]
held = [json.loads(l) for l in open("data/heldout_200.jsonl")][:4]   # the first held-out sentences, already in phonemes
for r in held: r["ids"] = torch.LongTensor([0, *[vocab[c] for c in r["phonemes"] if c in vocab], 0])

# 1. the export graph matches the training code path (v12_compare.paradee) for every voice on the same noise
noise_gen = torch.Generator().manual_seed(A.noise_seed)     # reproducible self-check noise
with torch.no_grad():
    for vi, v in enumerate(VOICES):
        ids = held[0]["ids"][None]; L = torch.tensor([ids.shape[1]]); vo = torch.tensor([vi])
        pd, _, _, pasr = ts0(ids, L, voice=vo); aln = alignment(torch.round(pd[0]).clamp(min=1).long())[None]
        _, pF0, pN, _ = ts0(ids, L, aln, vo); nz = torch.randn(1, pF0.shape[1] * FHOP, generator=noise_gen)
        ref = vd0(pasr @ aln, pF0, pN, noise=nz, voice=vo)[0]
        mine, dur_mine = m(ids, torch.ones(1), vo, noise=nz)
        dur_ref = torch.clamp(torch.round(pd.reshape(-1)), min=1).long()[None]
        print(f"{v}: export vs training code, max abs diff {(mine[0] - ref).abs().max():.2e} "
              f"(signal peak {ref.abs().max():.2f}, lengths {mine.shape[1]} {ref.shape[0]}, "
              f"durations equal {torch.equal(dur_mine, dur_ref)} sum {int(dur_mine.sum())}={int(ref.shape[0])//600})")

# 2. export. With --noise-input the head's excitation noise is a 4th graph input, so the traced graph
# must be given a noise whose length equals its own S = 600 * sum(durations); any other length would
# be broadcast by torch and bake the wrong shapes. Ask the (noise-independent) text side for it.
path = f"{A.out}/paradee.onnx"; ids = held[1]["ids"][None]
with torch.no_grad():
    _, dur_x, _ = m.text(ids, m.ts.style[torch.zeros(1, dtype=torch.long)])
    n_ex = int(torch.clamp(torch.round(dur_x / torch.ones(1)), min=1).long().sum())
# the head's sample count is 600 * sum(durations); it is data-dependent, so the example must match or
# the trace would broadcast a wrong-length noise into the head
nz0 = torch.randn(1, n_ex * 600, generator=noise_gen)
if A.noise_input:
    torch.onnx.export(m, (ids, torch.ones(1), torch.zeros(1, dtype=torch.long), nz0), path,
                      input_names=["input_ids", "speed", "voice", "noise"],
                      output_names=["waveform", "durations"],
                      dynamic_axes={"input_ids": {1: "tokens"}, "waveform": {1: "samples"},
                                    "durations": {1: "tokens"}, "noise": {1: "noise_len"}},
                      opset_version=17, dynamo=False)
else:
    torch.onnx.export(m, (ids, torch.ones(1), torch.zeros(1, dtype=torch.long)), path,
                      input_names=["input_ids", "speed", "voice"], output_names=["waveform", "durations"],
                      dynamic_axes={"input_ids": {1: "tokens"}, "waveform": {1: "samples"},
                                    "durations": {1: "tokens"}}, opset_version=17, dynamo=False)
print(f"exported {path}: {os.path.getsize(path)/1e6:.1f} MB (noise input: {A.noise_input})")

import onnx
from onnx import numpy_helper, helper, TensorProto
if A.noise_input:
    # 2b. make the noise input length-agnostic: fit it to S = 600 * sum(durations) inside the graph.
    # Why in the graph: the runtime cannot know S before the call (S is predicted by the text side),
    # and asking ORT for `durations` alone is NOT cheaper -- measured on the shipped int8 graph, a
    # durations-only request costs 179 ms vs 192 ms for the whole run (ORT prunes at session build,
    # not per request), so a two-pass runtime would nearly double TTFC. Feeding a buffer and letting
    # the graph slice is 0 extra forward passes.
    #   reps = ceil(S / N); nz = Slice(Tile(noise, [1, reps]), 0, S)   -- works for any N >= 1
    # Tile is what keeps a too-short buffer from turning into a shape error deep in the head; with the
    # runtime's buffer (>= 4 frames/token, measured max 2.82) reps is 1 in practice.
    def _toposort(g):
        """Kahn over value names: the exporter does not guarantee that the node producing `durations`
        comes before the head, and the nodes added below consume it."""
        producers = {o: i for i, n in enumerate(g.graph.node) for o in n.output}
        indeg = [0] * len(g.graph.node); deps = [[] for _ in g.graph.node]
        for i, n in enumerate(g.graph.node):
            for x in n.input:
                j = producers.get(x) if x else None
                if j is not None and j != i:
                    indeg[i] += 1; deps[j].append(i)
        ready = [i for i in range(len(g.graph.node)) if indeg[i] == 0]; order = []
        while ready:
            i = ready.pop(0); order.append(i)
            for j in deps[i]:
                indeg[j] -= 1
                if indeg[j] == 0: ready.append(j)
        if len(order) != len(g.graph.node):
            raise SystemExit("graph is not a DAG after the noise surgery")
        nodes = [g.graph.node[i] for i in order]; del g.graph.node[:]; g.graph.node.extend(nodes)

    pre = os.path.getsize(path)
    g = onnx.load(path); p = "p4_"; nodes = [
        helper.make_node("ReduceSum", [g.graph.output[1].name, p + "ax1"], [p + "s"], keepdims=0),
        helper.make_node("Mul", [p + "s", p + "k600"], [p + "S"]),
        helper.make_node("Shape", ["noise"], [p + "sh"]),
        helper.make_node("Gather", [p + "sh", p + "ax1"], [p + "n"]),
        helper.make_node("Add", [p + "S", p + "n"], [p + "S1"]),
        helper.make_node("Sub", [p + "S1", p + "one"], [p + "S2"]),
        helper.make_node("Div", [p + "S2", p + "n"], [p + "reps"]),
        helper.make_node("Concat", [p + "ax1", p + "reps"], [p + "rp"], axis=0),
        helper.make_node("Tile", ["noise", p + "rp"], [p + "t"]),
        helper.make_node("Slice", [p + "t", p + "st", p + "S", p + "ax1"], [p + "nz"])]
    if not any(i.name == "noise" for i in g.graph.input):     # torch.onnx.export already declared it
        g.graph.input.append(helper.make_tensor_value_info("noise", TensorProto.FLOAT, [1, "noise_len"]))
    g.graph.initializer.extend([
        numpy_helper.from_array(np.array(600, np.int64), p + "k600"),
        numpy_helper.from_array(np.array(1, np.int64), p + "one"),
        numpy_helper.from_array(np.array([0], np.int64), p + "st"),
        numpy_helper.from_array(np.array([1], np.int64), p + "ax1")])
    for n in g.graph.node:               # everything that used the raw input now uses the fitted tensor
        for k, x in enumerate(n.input):
            if x == "noise": n.input[k] = p + "nz"
    g.graph.node.extend(nodes); _toposort(g)
    onnx.checker.check_model(g); onnx.save(g, path)
    print(f"noise surgery: {len(nodes)} nodes, {pre} -> {os.path.getsize(path)} B "
          f"(+{os.path.getsize(path) - pre} B), inputs {[i.name for i in g.graph.input]}")

# 3. small copy: weight matrices int8 per output channel, other float vectors fp16, DFT bases generated from a few ops
g = onnx.load(path); nq = nh = nb = 0; new_nodes = []
def basis(n, inverse):
    w = torch.hann_window(n, dtype=torch.float64); k = torch.arange(n // 2 + 1, dtype=torch.float64)[:, None]; ang = 2 * torch.pi * ((k * torch.arange(n, dtype=torch.float64)) % n) / n
    c = torch.full((n // 2 + 1, 1), 2.0, dtype=torch.float64); c[0] = c[-1] = 1
    return ((torch.cat([torch.cos(ang) * c, -torch.sin(ang) * c]) / n * w) if inverse else (torch.cat([torch.cos(ang), -torch.sin(ang)]) * w)).float()[:, None].numpy()
def basis_nodes(name, n, inverse):
    """[2K,1,n] = cat(cos, -sin)(2 pi k t / n) * per-row scale * hann(t), with k*t reduced mod n in int64 so fp32 cos stays exact"""
    p = name + "_gen_"; K = n // 2 + 1; row = np.ones((2 * K, 1), np.float32)
    if inverse: row[:] = 2 / n; row[[0, K - 1, K, 2 * K - 1]] = 1 / n
    g.graph.initializer.extend([numpy_helper.from_array(np.arange(K, dtype=np.int64)[:, None], p + "k"), numpy_helper.from_array(np.arange(n, dtype=np.int64)[None], p + "n"),
        numpy_helper.from_array(np.array(n, np.int64), p + "N"), numpy_helper.from_array(np.array(2 * np.pi / n, np.float32), p + "c"),
        numpy_helper.from_array(torch.hann_window(n).numpy()[None], p + "w"), numpy_helper.from_array(row, p + "row"), numpy_helper.from_array(np.array([1], np.int64), p + "ax")])
    return [helper.make_node("Mul", [p + "k", p + "n"], [p + "kn"]), helper.make_node("Mod", [p + "kn", p + "N"], [p + "m"]),
            helper.make_node("Cast", [p + "m"], [p + "mf"], to=TensorProto.FLOAT), helper.make_node("Mul", [p + "mf", p + "c"], [p + "a"]),
            helper.make_node("Cos", [p + "a"], [p + "cos"]), helper.make_node("Sin", [p + "a"], [p + "sin"]), helper.make_node("Neg", [p + "sin"], [p + "nsin"]),
            helper.make_node("Concat", [p + "cos", p + "nsin"], [p + "cs"], axis=0), helper.make_node("Mul", [p + "cs", p + "w"], [p + "b0"]), helper.make_node("Mul", [p + "b0", p + "row"], [p + "b"]),
            helper.make_node("Unsqueeze", [p + "b", p + "ax"], [name])]
for init in list(g.graph.initializer):
    w = numpy_helper.to_array(init); name = init.name
    if w.dtype != np.float32: continue
    hit = [(n, inv) for n in (600, 150) for inv in (False, True) if w.shape == (n + 2, 1, n) and np.abs(w - basis(n, inv)).max() < 1e-4 * np.abs(w).max()]
    if hit: g.graph.initializer.remove(init); new_nodes += basis_nodes(name, *hit[0]); nb += 1
    elif w.ndim >= 2 and w.size >= 1024:
        sc = np.abs(w).reshape(w.shape[0], -1).max(1) / 127; sc[sc == 0] = 1
        q = np.clip(np.round(w / sc.reshape((-1,) + (1,) * (w.ndim - 1))), -127, 127).astype(np.int8); g.graph.initializer.remove(init)
        g.graph.initializer.extend([numpy_helper.from_array(q, name + "_q"), numpy_helper.from_array(sc.astype(np.float16), name + "_s16"), numpy_helper.from_array(np.zeros(len(sc), np.int8), name + "_z")])
        new_nodes += [helper.make_node("Cast", [name + "_s16"], [name + "_s"], to=TensorProto.FLOAT), helper.make_node("DequantizeLinear", [name + "_q", name + "_s", name + "_z"], [name], axis=0)]; nq += 1
    elif w.size >= 64 and np.abs(w).max() < 6e4:
        g.graph.initializer.remove(init); g.graph.initializer.append(numpy_helper.from_array(w.astype(np.float16), name + "_16"))
        new_nodes.append(helper.make_node("Cast", [name + "_16"], [name], to=TensorProto.FLOAT)); nh += 1
for n_ in reversed(new_nodes): g.graph.node.insert(0, n_)
qpath = f"{A.out}/paradee_int8.onnx"; onnx.checker.check_model(g); onnx.save(g, qpath)
print(f"int8 weights for {nq} tensors, fp16 for {nh}, {nb} DFT bases generated -> {qpath}: {os.path.getsize(qpath)/1e6:.2f} MB")

# 4. ORT: same feed twice must give the same BYTES (P4's whole point), the graph must still match torch
# on the same noise, `durations` must stay the real second output, speed on one thread, listening files.
import onnxruntime as ort, soundfile as sf
so = ort.SessionOptions(); so.intra_op_num_threads = 1; so.inter_op_num_threads = 1
CAP = 4.0        # noise frames per token the runtime feeds (measured p95 2.74, max 2.82 over 400 pairs)
def noise_for(ids, vi, extra=32):
    """The runtime's buffer: iid N(0,1), length from the token count only (S is not known up front)."""
    n = int(np.ceil(CAP * ids.shape[0])) + extra                      # frames, 1 frame = 600 samples
    r = np.random.default_rng([A.noise_seed, int(ids.sum()), vi])     # any stable seed will do here
    return r.standard_normal((1, n * 600), dtype=np.float32)
def feed_of(ids, vi, noise, speed=1.0):
    f = {"input_ids": ids[None], "speed": np.array([speed], np.float32), "voice": np.array([vi], np.int64)}
    if noise is not None: f["noise"] = noise
    return f
bad = 0
for p in (path, qpath):
    sess = ort.InferenceSession(p, so, providers=["CPUExecutionProvider"]); tot = secs = 0
    has_noise = any(i.name == "noise" for i in sess.get_inputs())
    for vi, v in enumerate(VOICES):
        ids = held[0]["ids"].numpy(); nz = noise_for(ids, vi) if has_noise else None
        f = feed_of(ids, vi, nz)
        y1 = sess.run(None, f); y2 = sess.run(None, f)
        same = y1[0].tobytes() == y2[0].tobytes()
        S = int(y1[1].sum()) * 600
        # int8 can round a duration by one frame, so only the fp32 graph is compared 1:1 against torch
        d = float("nan"); n_t = -1
        if has_noise and p == path:
            with torch.no_grad():
                yt = m(torch.from_numpy(ids[None]), torch.ones(1), torch.tensor([vi]),
                       noise=torch.from_numpy(nz[:, :S]))[0][0]
            d = float(np.abs(y1[0][0] - yt.numpy()).max()); n_t = yt.shape[0]
        print(f"{os.path.basename(p)} {v}: repeat bytes equal {same} max|dw| {np.abs(y1[0] - y2[0]).max():.1e}"
              f" | vs torch on the same noise max|d| {d:.1e} | length {y1[0].shape[1]} vs torch {n_t}"
              f" | durations sum {int(y1[1].sum())} == length/600: {S == y1[0].shape[1]}")
        if has_noise and not same: bad += 1
        if has_noise and p == path and d > 1e-2: bad += 1   # fp32 vs torch; tolerance ~3e-4
        feeds = [(i, feed_of(r["ids"].numpy(), vi,
                             noise_for(r["ids"].numpy(), vi) if has_noise else None)) for i, r in enumerate(held)]
        for rep in range(2):
            for i, ff in feeds:
                t = time.perf_counter(); y = sess.run(None, ff)[0]; dt = time.perf_counter() - t
                if rep: tot += dt; secs += y.shape[1] / SR; sf.write(f"{A.out}/held_{i + 1}_{v}_{os.path.basename(p)[:-5]}.wav", y[0], SR)
    print(f"{os.path.basename(p)}: {secs:.1f}s audio in {tot:.2f}s -> {secs / tot:.1f}x realtime on 1 thread")
if A.noise_input and bad:
    raise SystemExit(f"P4 SELF-CHECK FAILED: {bad} (voice, graph) pairs are not a pure function of the inputs")

# Hard exit on success, exactly like scripts/g2p_consistency.py: with onnxruntime AND espeak-ng loaded in
# one process this macOS/torch stack has been seen to abort in static destructors AFTER all work and all
# artifacts are on disk (measured here: SIGSEGV exit 139 on an otherwise complete export). A pipeline
# that treats a non-zero exit code as failure would then throw away a perfect export -- that is exactly
# what happened on the first M6 dry run on 2026-11-14 06:20. Flush explicitly and skip the teardown.
sys.stdout.flush(); sys.stderr.flush()
os._exit(0)
