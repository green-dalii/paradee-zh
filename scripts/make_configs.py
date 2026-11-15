"""Generate the student's configs and the teacher-vocab mapping table.

Sources (read-only, from the two teacher repos already cached in hf/):
  hf/koko10_config.json    -> Kokoro-82M-v1.0      vocab, 114 symbols, n_token 178
  hf/koko11zh_config.json  -> Kokoro-82M-v1.1-zh   vocab, 171 symbols, n_token 178
  hf/paradee13/config.json -> Paradee v1.3 layout (field names / ordering to imitate)

Outputs (data/ is gitignored; regenerate with `python scripts/make_configs.py`):
  data/config_zh.json   student export config: v1.1-zh vocab, 178 slots, 2 voices
  data/config_en.json   v1.0 vocab in the same shape (kept for reference / R1 control)
  data/vocab_map.json   shared symbol ids (hot-start copies only these embedding rows)

Invariants checked here (AGENTS.md #1): n_token == 178 for all three, student vocab has
exactly 171 symbols, no symbol maps to two different ids between v1.0 and v1.1-zh.
"""
import argparse, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HF = os.path.join(ROOT, "hf")
OUT = os.path.join(ROOT, "data")

def load(name):
    with open(os.path.join(HF, name), encoding="utf-8") as f:
        return json.load(f)

v10 = load("koko10_config.json")["vocab"]
v11 = load("koko11zh_config.json")["vocab"]
v13 = load("paradee13/config.json")

# --- invariants -------------------------------------------------------------
assert len(v11) == 171, f"v1.1-zh vocab must have 171 symbols, got {len(v11)}"
assert len(v10) == 114, f"v1.0 vocab must have 114 symbols, got {len(v10)}"
for cfg in (load("koko10_config.json"), load("koko11zh_config.json")):
    assert cfg["n_token"] == 178, f"n_token must be 178, got {cfg['n_token']}"
assert v13["n_token"] == 178

# --- shared / new / reassigned symbol ids ----------------------------------
shared = {ch: i for ch, i in v10.items() if v11.get(ch) == i}          # same char, same id
reassigned = {ch: (i, v11[ch]) for ch, i in v10.items()          # same char, different id
              if ch in v11 and v11[ch] != i}
only11 = {ch: i for ch, i in v11.items() if ch not in v10}        # v1.1-zh only
only10 = {ch: i for ch, i in v10.items() if ch not in v11}        # v1.0 only
assert not reassigned, f"symbol/id collisions between teachers: {reassigned}"
assert len(shared) == 105, f"expected 105 shared ids, got {len(shared)}"
assert len(only10) == 9, f"expected 9 v1.0-only ids, got {len(only10)}"
assert len(only11) == 66, f"expected 66 v1.1-zh-only symbols, got {len(only11)}"
# the 9 v1.0-only ids are re-used by v1.1-zh symbols (tone digits 1-4 + zhuyin): their embedding
# rows must NOT be copied from the teacher, or the tone would inherit a random legacy vector.
assert set(only10.values()) <= set(v11.values()), \
    f"v1.0-only ids {sorted(set(only10.values()) - set(v11.values()))} are unused in v1.1-zh"

# --- student configs -------------------------------------------------------
def cfg(version, teacher, vocab, voices, languages, note):
    return {
        "model_type": "paradee",
        "version": version,
        "sample_rate": 24000,
        "n_token": 178,
        "voices": voices,
        "vocab": vocab,
        "teacher": teacher,
        "languages": languages,
        "note": note,
    }

# voice row order == training style row order == export --voices order (AGENTS.md #7).
# The zh voice is a CLI choice: the 2026-11-13 screen picked zf_002 (see reference/research/data-eval.md
# section H) -- row 1 is whatever --zh-voice says, and it must match every corpus dir / --voices spec.
_ap = argparse.ArgumentParser()
_ap.add_argument("--zh-voice", default="zf_002", help="row-1 Mandarin voice (must exist in the v1.1-zh repo)")
_ap.add_argument("--extra-zh-voices", default="",
                 help="comma-separated EXTRA Mandarin voices appended as rows 2,3,... (rows 0/1 never move). "
                      "Every consumer of config['voices'] then sees more rows: trainers get more style rows, "
                      "the exporter emits them, and each extra voice needs its own <bucket>_<voice> corpus dir. "
                      "Default is empty == the delivered 2-row layout.")
_A, _ = _ap.parse_known_args()
_EXTRA = [v.strip() for v in _A.extra_zh_voices.split(",") if v.strip()]
if len(set(_EXTRA)) != len(_EXTRA) or _A.zh_voice in _EXTRA:
    raise SystemExit(f"--extra-zh-voices {_EXTRA} must not repeat or contain the row-1 voice {_A.zh_voice!r}")
VOICES = ["af_heart", _A.zh_voice] + _EXTRA
LANGS = {"af_heart": "en-us", **{v: "zh" for v in VOICES[1:]}}

zh = cfg("1.3-zh-en", "hexgrad/Kokoro-82M-v1.1-zh", v11, VOICES, LANGS,
         f"student vocab = Kokoro-82M-v1.1-zh (171 symbols / 178 slots); "
         f"row0 en v1.0 af_heart, row1 zh {_A.zh_voice}"
         + (f", extra zh rows {_EXTRA}" if _EXTRA else ""))
en = cfg("1.0-ref", "hexgrad/Kokoro-82M", v10, VOICES, LANGS,
         "Kokoro-82M v1.0 vocab, reference only")

os.makedirs(OUT, exist_ok=True)
for name, obj in (("config_zh.json", zh), ("config_en.json", en),
                  ("vocab_map.json", {
                      "pad_id": 0,   # slot 0 is not a symbol in either vocab: it is the [0, ps..., 0] pad
                      "shared": shared,
                      "shared_ids_sorted": sorted(shared.values()),
                      "v11_new": only11,
                      "v10_only": only10,
                      "counts": {"shared": len(shared), "v11_new": len(only11), "v10_only": len(only10)},
                  })):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    print(f"wrote data/{name}")

print(f"vocab: v1.0={len(v10)} v1.1-zh={len(v11)} shared={len(shared)} "
      f"v1.1-zh-only={len(only11)} v1.0-only={len(only10)} collisions={len(reassigned)}")
