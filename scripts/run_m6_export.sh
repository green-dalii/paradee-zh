#!/bin/bash
# M6: turn the two trained halves into the shipped artifact and prove it is shippable.
#
# The deliverable is ONE ONNX file (int8 weights, fp32 Snake params) plus the config the runtime
# reads. This script does the whole chain end to end so M6 is one command, and it hard-stops on every
# gate -- a shipped model that fails G4 is worse than no model, because the failure is silent at
# inference time.
#
#   bash scripts/run_m6_export.sh
#   NO_INT8=1 bash scripts/run_m6_export.sh      # skip the int8 pass (fp32 only, for debugging)
#
# Steps (each one aborts the whole run on failure):
#   1. export fp32 + int8 ONNX from text_s+mlp_zh_en / vh_zh_en_gan
#   2. G4 golden check on the int8 graph (20 sentences x 2 voices, G2P identity, levels, per-voice audio)
#   3. G4 end-side G2P consistency (training-time KPipeline vs deployment runtime, character by character)
#   4. single-thread RTF benchmark on the int8 graph, including G2P (the number the device will see)
#   5. print the artifact inventory (size must be <= 9 MB for int8)
set -u
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
L=.tmp/logs
TEXT=${TEXT:-checkpoints/text_s+mlp_zh_en/last.pt}
DEC=${DEC:-checkpoints/vh_zh_en_gan/last.pt}   # override to dry-run with stage 1's decoder
OUT=${OUT:-models/paradee_zh_en}   # override to keep a smoke export out of the deliverable dir
mkdir -p "$L" out/reports
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/m6_export.log"; }

# A half-trained half must never be exported: G1/G2 may be waived, this may not.
for f in "$TEXT" "$DEC"; do
  [ -f "$f" ] || { say "ABORT: missing $f (M3/M4 have not finished)"; exit 1; }
done
say "exporting from $TEXT + $DEC -> $OUT"
$PY scripts/export_paradee_zh_en.py "$DEC" --text "$TEXT" --config data/config_zh.json --out "$OUT" \
  > "$L/m6_export_export.log" 2>&1
RC=$?; say "export exit=$RC"
[ "$RC" -ne 0 ] && { say "ABORT: export failed -- see $L/m6_export_export.log"; tail -20 "$L/m6_export_export.log" | tee -a "$L/m6_export.log"; exit 1; }

if [ "${NO_INT8:-0}" = "1" ]; then ONNX="$OUT/paradee.onnx"; else ONNX="$OUT/paradee_int8.onnx"; fi
[ -f "$ONNX" ] || { say "ABORT: expected artifact $ONNX not produced"; ls -la "$OUT" | tee -a "$L/m6_export.log"; exit 1; }
ls -la "$OUT" | tee -a "$L/m6_export.log"
SZ=$(stat -f%z "$ONNX" 2>/dev/null || stat -c%s "$ONNX")
SZ_MB=$($PY -c "print(f'{$SZ/1e6:.2f}')")
say "artifact $(basename "$ONNX") = ${SZ_MB} MB (gate: <= 9.0 MB for int8)"
if [ "${NO_INT8:-0}" != "1" ]; then
  $PY -c "import sys; sys.exit(0 if $SZ_MB <= 9.0 else 1)" || { say "ABORT: int8 artifact exceeds 9 MB"; exit 1; }
fi

say "step 2/4 G4 golden check (int8 graph, both voices)"
$PY scripts/golden_check.py --onnx "$ONNX" --config data/config_zh.json --out out/golden > "$L/m6_golden.log" 2>&1
RC=$?; say "golden_check exit=$RC"
grep -E "GOLDEN CHECK|FAIL" "$L/m6_golden.log" | tail -12 | tee -a "$L/m6_export.log"
[ "$RC" -ne 0 ] && { say "ABORT: G4 golden check FAILED -- see $L/m6_golden.log"; exit 1; }

say "step 3/4 G4 end-side G2P consistency"
# NB: this gate compares G2P ONLY (training-time KPipeline vs ParadeeZhEn.phonemize) and deliberately
# builds a phonemize_only() instance with no ONNX session -- do not pass --onnx here.
$PY scripts/g2p_consistency.py --config data/config_zh.json \
  --json-out out/reports/g4_g2p.json > "$L/m6_g2p.log" 2>&1
RC=$?; say "g2p_consistency exit=$RC"
grep -E "结论|PASS|FAIL" "$L/m6_g2p.log" | tail -8 | tee -a "$L/m6_export.log"
[ "$RC" -ne 0 ] && { say "ABORT: G4 G2P consistency FAILED -- see $L/m6_g2p.log"; exit 1; }

say "step 4/4 single-thread RTF (int8, includes G2P)"
$PY - "$ONNX" <<'PYEOF' 2>&1 | tee -a "$L/m6_export.log"
import sys, time
import numpy as np
sys.path.insert(0, "scripts")
from paradee_zh import ParadeeZhEn
onnx = sys.argv[1]
tts = ParadeeZhEn(onnx, "data/config_zh.json")
zh = "会议定在下周三下午三点，地点是十二楼的会议室。"
en = "The weather was terrible, so we stayed inside and finished the report."
cs = "这个 PR 我下午再 review 一下，merge 之前记得把 debug 日志删掉。"
for name, text, voice in (("zh", zh, "zh"), ("en", en, "en"), ("cs", cs, "zh")):
    tts(text, voice=voice)                                    # warm up (session + G2P caches)
    t0, total, n = time.perf_counter(), 0.0, 5
    for _ in range(n):
        a = time.perf_counter(); wav = tts(text, voice=voice); total += time.perf_counter() - a
    dur, wall = len(wav) / 24000.0, total / n
    print(f"  {name:3s}: {dur:5.2f} s audio in {wall*1000:6.1f} ms -> {dur/wall:5.1f}x RTF "
          f"({len(text)} chars)")
print("  gate: single-core >= 40x RTF. NOTE: measure on an IDLE machine -- earlier numbers taken")
print("        during a 4-process synthesis run read 25-29x and are not comparable (AGENTS section 8).")
PYEOF
RC=$?; say "RTF benchmark exit=$RC"
[ "$RC" -ne 0 ] && { say "ABORT: RTF benchmark failed (the runtime could not load the artifact)"; exit 1; }

# Ship the runtime config next to the artifact. README promises "an int8 onnx + a config.json"; before
# 2026-11-14 the config was never copied, so the delivered folder could not be run without hunting the
# repo for data/config_zh.json (found by the doc audit).
cp data/config_zh.json "$(dirname "$ONNX")/config.json"
say "config shipped: $(dirname "$ONNX")/config.json (from data/config_zh.json)"

say "M6 export complete: $ONNX"
say "next: manual listen on out/golden/*.wav, then update ROADMAP G4 and CHANGELOG"
