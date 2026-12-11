# `native/` — Paradee-8M v2.0 Zero-Dependency Native Runtime (Rust)

Single-binary, zero-Python, zero-ONNX-Runtime, zero-GPL bilingual (Mandarin + English + intra-sentence code-switching) TTS runtime for Paradee-8M.

## Workspace layout

| Crate | Role |
|---|---|
| `crates/paradee-dsp` | O(1) Dirichlet `sine_bank` + in-place `realfft` (`SourceFilterHead2` DSP, ~300x RT on 1T), P4 deterministic noise, inner-edge silence joiner, 24 kHz PCM16 WAV writer |
| `crates/paradee-infer` | Zero-copy 64-byte-aligned `.p8m` mmap loader + bespoke 7-op pure-Rust engine (`Accelerate` BLAS on macOS, pure-Rust `matrixmultiply` on Linux/Windows/WASM) |
| `crates/paradee-g2p` | Bilingual G2P backed by mmap block-compressed `paradee_g2p.bin` (PG2P v1): Mandarin jieba + HMM + pypinyin + tone sandhi + erhua + TN (100.00% char-for-char parity on 16,200 Mandarin sentences), English lexicon + precomputed OOV (zero spaCy / zero espeak / 0 GPL) |
| `crates/paradee-cli` | Standalone CLI (`~1.3 MB` stripped): text-to-WAV synthesis & batch JSONL G2P parity check |

## Quickstart (from repository root)

```bash
# 1. Build model weights (.p8m, 8.14 MB) and bilingual G2P database (paradee_g2p.bin, 7.83 MB)
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
$PY scripts/native_g2p/pack_p8m.py --out .tmp/native/paradee_v12.p8m
$PY scripts/native_g2p/build_g2p_bin.py --out .tmp/native/paradee_g2p.bin --selftest

# 2. Build the standalone native CLI (~1.3 MB stripped)
cd native && cargo build --release && cd ..

# 3. Synthesize bilingual / code-switching speech (zero Python, zero ORT, zero GPL)
./native/target/release/paradee-cli \
  --model .tmp/native/paradee_v12.p8m \
  --g2p .tmp/native/paradee_g2p.bin \
  --voice zh \
  --text "这个 PR 我下午再 review 一下，latency 看起来已经降到 20 ms 以内了。" \
  --out .tmp/native/demo_cs.wav
```

See [reference/research/v20-native-runtime-plan.md](../reference/research/v20-native-runtime-plan.md) for full architecture, gates, and measured benchmarks.
