# `native/` — Paradee `v2.5.0` & `v2.0.0` Zero-Dependency Native Runtime (Rust)

Single-binary, zero-Python, zero-ONNX-Runtime, zero-GPL bilingual (Mandarin + English + intra-sentence code-switching) TTS runtime in pure Rust. Auto-detects both **`v2.5.0` single-file `P8M2`** (`paradee_v25.p8m`, `29.94 MiB`, no `--g2p` needed!) and **`v2.0.0` ultra-compact `P8M1`** (`paradee_v12.p8m` + `paradee_g2p.bin`, `16.7 MiB` full stack).

## Workspace layout

| Crate | Role |
|---|---|
| `crates/paradee-dsp` | O(1) Dirichlet `sine_bank` + in-place `realfft` (`SourceFilterHead2` DSP, ~300x RT on 1T), P4 deterministic noise, streaming inner-edge silence joiner (`PieceJoiner`), 24 kHz PCM16 WAV/PCM encoder |
| `crates/paradee-infer` | Zero-copy 64-byte-aligned `.p8m` mmap / `from_bytes()` loader + bespoke 7-op pure-Rust engine (`Accelerate` BLAS on macOS, pure-Rust `matrixmultiply` on Linux/Windows/WASM) + word/char timestamp calculator |
| `crates/paradee-g2p` | Bilingual G2P backed by mmap / `from_bytes()` block-compressed `paradee_g2p.bin` (PG2P v1): Mandarin jieba + HMM + pypinyin + tone sandhi + erhua + TN (`100.00%` parity on 16,200 Mandarin sentences), opt-in R8 + B1 reading layer (`340/340 = 100.00%` parity on B1 gold), tolerant sanitizer (`DroppedItem`), English lexicon + precomputed OOV (zero spaCy / zero espeak / 0 GPL) |
| `crates/paradee-cli` | Standalone CLI (`~1.4 MB` stripped): WAV synthesis, `--stream-pcm` sentence streaming, `--timestamps`, `--b1` / `--reading-rev`, `--tolerant`, `--phonemize-jsonl`, `--synth-jsonl` |
| `crates/paradee-ffi` | Stable C ABI (`libparadee_ffi.{dylib,so,dll,a}`, `~1.3 MB` stripped) + `include/paradee.h`; powers zero-dependency Python `scripts/paradee_native.py` (`ctypes` stdlib only) and C/C++/Swift/Kotlin/Go callers |

## Quickstart (from repository root)

```bash
# 1. Build model weights (.p8m, 8.14 MB) and bilingual G2P database (paradee_g2p.bin, 7.83 MB)
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
$PY scripts/native_g2p/pack_p8m.py --out .tmp/native/paradee_v12.p8m
$PY scripts/native_g2p/build_g2p_bin.py --out .tmp/native/paradee_g2p.bin --selftest

# 2. Build the native CLI (~1.4 MB) and C ABI shared library (~1.3 MB)
cd native && cargo build --release && cd ..

# 3. Synthesize bilingual / code-switching speech (zero Python, zero ORT, zero GPL)
./native/target/release/paradee-cli \
  --model .tmp/native/paradee_v12.p8m \
  --g2p .tmp/native/paradee_g2p.bin \
  --voice zh \
  --text "这个 PR 我下午再 review 一下，latency 看起来已经降到 20 ms 以内了。" \
  --out .tmp/native/demo_cs.wav \
  --timestamps .tmp/native/demo_cs_ts.json

# 4. Stream raw 24 kHz s16le PCM sentence-by-sentence (cold TTFA ~38 ms)
./native/target/release/paradee-cli \
  --model .tmp/native/paradee_v12.p8m \
  --g2p .tmp/native/paradee_g2p.bin \
  --voice zh --b1 --tolerant --stream-pcm \
  --text "今天天气真好。我们去公园散步吧！" > .tmp/native/demo.pcm

# 5. Zero-dependency Python usage (system python3, zero pip packages required)
python3 -c '
import sys; sys.path.insert(0, "scripts")
from paradee_native import ParadeeNative
with ParadeeNative(".tmp/native/paradee_v12.p8m", ".tmp/native/paradee_g2p.bin") as tts:
    tts.to_wav("帮我 check 一下 latency。", ".tmp/native/py_demo.wav", voice="zh")
'
```

## Public-400 measured results (M1 Pro, `release/benchmarks/eval_set.jsonl`, official `public_bench.py` harness)

| Metric | Python+ORT `v1.2.1` (2T) | Native Rust `v2.0.0` (`P8M1`, 1T Accelerate) | **Native Rust `v2.5.0` (`P8M2`, 1T Accelerate, Single File)** |
|---|---:|---:|---:|
| Full-stack disk | `374.7 MiB` (`138.8 MiB` runtime) | `16.7 MiB` (`17.4 MB`, 2 files) | **`31.6 MiB` (`29.94 MiB` single `.p8m` + `1.65 MiB` CLI, 0 `jieba`/dict!)** |
| Model load | `260 ms` | `15.4 ms` (warm `5.8 ms`) | **`11.6–24.2 ms`** |
| Peak RSS (400-utt batch / single utt) | `1,570 MB` | `97.8 MB` / `30.5–55.6 MB` | **`146.6 MB` (`107.4 MB` footprint) / `63.8 MB` (`31.6 MB` footprint)** |
| Throughput (1T CPU) | `47.0×` (2T) | `76.6×` (1T) · `50.4×` pure Rust | **`39.5×` (1T, 2,353.6 s audio in 59.5 s) · `12.4×` pure Rust** |
| `zh` CER (200, Paraformer-zh, utt-mean / core-156) | `1.36%` / `1.58%` | `1.64%` / `1.91%` | **`0.99%` / `0.98%` (beats Kokoro-82M `1.13%`! corpus CER `0.81%`)** |
| `cs` CER (100, utt-mean) / `cs` EN recall | `3.70%` / `87.7%` | `3.36%` / `89.9%` | **`2.71%` (corpus `2.23%`) / `92.1%` (all-time high)** |
| `en` WER (100, Whisper-large-v3) | `0.16%` (separate `af_heart`) | `0.16%` (separate `af_heart`) | **`0.78%` (ONE unified bilingual studio voice `V7c`)** |

![Paradee-zh v2.5.0 & v2.0.0 Pure-Rust Native vs v1.2.1 Python + ONNX](../release/figures/fig_v2_overview.png)

![Full-stack size vs Mandarin accuracy & v1.0.0 -> v2.5.0 evolution](../release/figures/fig_horizontal.png)

![Full-stack disk & peak RSS footprint](../release/figures/fig_footprint.png)

### Quickstart for Paradee v2.5.0 (`P8M2` — Single-File Self-Contained Bilingual TTS)

```bash
# Export single-file P8M2 bundle (29.94 MiB: Mainland g2pO + EN PG2P + S3-v2 Harmonic-Sharp 4-step + MIT Vocos-13.5M)
export HF_HUB_OFFLINE=1
vendor/paradee/training/.venv/bin/python scripts/v25_export_p8m.py --verify

# Synthesize directly with ONE model file (no --g2p needed! auto-detects P8M2 vs P8M1)
./native/target/release/paradee-cli \
  --model models/paradee_v25/paradee_v25.p8m \
  --voice zh \
  --text "你得做个称职的母亲，帮我 check 一下 latency！" \
  --out demo_v25.wav

# Zero-dependency Python (bare /usr/bin/python3, no g2p_path needed for P8M2):
python3 -c '
import sys; sys.path.insert(0, "scripts")
from paradee_native import ParadeeNative
with ParadeeNative("models/paradee_v25/paradee_v25.p8m") as tts:
    tts.to_wav("帮我 check 一下 latency。", "py_v25.wav", voice="zh")
'
```

See [reference/research/v25-strong-teacher-exploration.md](../reference/research/v25-strong-teacher-exploration.md) and [reference/research/v20-native-runtime-plan.md](../reference/research/v20-native-runtime-plan.md) for full architecture, parity tests (`+81..+95 dB` SI-SDR), and gates.
