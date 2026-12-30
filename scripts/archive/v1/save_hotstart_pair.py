"""Save a 2-voice hot-start checkpoint pair so the export/quantise path can be exercised before
any training has happened.

Why: M1.4 (export + int8 + ONNX<->PyTorch equivalence + single-thread RTF) is the highest-risk item
of the whole project (AGENTS.md #9: weight-only int8, Snake stays fp32, ConvSTFT, the implicit
`/Clip_output_0` contract). Testing it only at M6 means discovering a broken graph after 10 hours of
training. The v1.3 released halves are already a valid 2-half model, we only need the style table
reshaped to n_voices=2, which is exactly what hotstart.load_* does.

Output: checkpoints/hotstart_pair/{text_side.pt,decoder.pt}, same {"model", "voices"} shape as the
released files, so it is a drop-in argument for scripts/export_paradee_v1_2.py.

usage:
  python scripts/save_hotstart_pair.py --out checkpoints/hotstart_pair   # --voices from data/config_zh.json
"""
import argparse, json, os, sys
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from hotstart import load_text_side, load_vdec, parse_voices, describe_voices   # noqa: E402
import voices as voicecfg   # voice names come from data/config_zh.json (AGENTS.md #7)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="checkpoints/hotstart_pair")
    ap.add_argument("--voices", default=voicecfg.voice_spec())
    ap.add_argument("--text", default="hf/paradee13/text_side.pt")
    ap.add_argument("--dec", default="hf/paradee13/decoder.pt")
    ap.add_argument("--preset", default="s+mlp")
    ap.add_argument("--head", default="v2")
    ap.add_argument("--dim", type=int, default=160)
    ap.add_argument("--blocks", type=int, default=4)
    A = ap.parse_args()
    V = parse_voices(A.voices)
    out = os.path.join(ROOT, A.out)
    os.makedirs(out, exist_ok=True)
    ts, trep = load_text_side(os.path.join(ROOT, A.text), preset=A.preset, n_token=178, n_voices=len(V))
    vd, drep = load_vdec(os.path.join(ROOT, A.dec), head=A.head, dim=A.dim, blocks=A.blocks, n_voices=len(V))
    voices = [f"{lang}_{name}" for lang, name in V]
    for name, m, rep in (("text_side.pt", ts, trep), ("decoder.pt", vd, drep)):
        p = os.path.join(out, name)
        torch.save({"model": m.state_dict(), "voices": voices, "step": 0,
                    "note": "hot-start pair for export-path smoke test (not trained)"}, p)
        print(f"wrote {os.path.relpath(p, ROOT)}  {rep['param_count']/1e6:.3f}M params  "
              f"copied {rep['copied']['tensors']} tensors")
    json.dump({"voices": voices, "description": describe_voices(V),
               "text_report": trep, "dec_report": drep},
              open(os.path.join(out, "hotstart_report.json"), "w"), indent=1)
    print("voices (style row order == export --voices order):", voices)


if __name__ == "__main__":
    main()
