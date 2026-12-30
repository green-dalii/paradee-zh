#!/bin/bash
# G2: the first evaluation of the COMPLETE student (text side + vhead), i.e. the number that says
# whether the thing can ship. Also the half of `run_m4_vhead.sh` after stage 2, extracted so a
# re-budgeted stage 2 (see run_m4_stage2.sh) still produces the same gated report.
#
#   bash scripts/run_g2_report.sh                  # 200 utterances/bucket
#   N=100 bash scripts/run_g2_report.sh
set -u
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1
export PYTORCH_MPS_HIGH_WATERMARK_RATIO=${PYTORCH_MPS_HIGH_WATERMARK_RATIO:-2.0}
PY=vendor/paradee/training/.venv/bin/python
L=.tmp/logs
TEXT=checkpoints/text_s+mlp_zh_en/last.pt
DEC=${DEC:-checkpoints/vh_zh_en_gan/last.pt}
SET=${SET:-out/eval/g2}
TRAINLOG=${TRAINLOG:-.tmp/logs/m4_stage2.log}   # which run's loss table the report quotes
LISTEN=${LISTEN:-out/listen/$(basename "$SET")}
N=${N:-200}
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/g2_driver.log"; }

for f in "$TEXT" "$DEC"; do [ -f "$f" ] || { say "ABORT: missing $f"; exit 1; }; done
say "G2 eval set: $N per bucket, decoder=$DEC -> $SET"
$PY scripts/make_eval_set.py --text-ckpt "$TEXT" --dec "$DEC" --n "$N" --held-rows 200 --out "$SET" \
  > "$L/g2_make_eval.log" 2>&1
RC=$?; say "make_eval_set exit=$RC"
[ "$RC" -ne 0 ] && { say "ABORT: eval set build failed -- see $L/g2_make_eval.log"; exit 1; }

say "G2 metrics (DTW / CER / UTMOS / CAM++ / code-switch / tone)"
# Remove the previous verdict BEFORE running: a crashed eval_report that leaves an old report.json
# would otherwise be read as this run's result (same stale-report bug fixed in run_stage3_accept.sh).
rm -f "$SET/report.json" "$SET/report.md"
$PY scripts/eval_report.py --set "$SET" --gate G2 \
  --text-ckpt "$TEXT" --train-log "$TRAINLOG" > "$L/g2_report.log" 2>&1
RC=$?; say "eval_report exit=$RC"
# A failing gate still owes us the report + pack (see the same fix in run_g3_eval.sh).
GATE_FAIL=0
if [ ! -f "$SET/report.json" ]; then say "ABORT: eval_report produced no report.json -- see $L/g2_report.log"; exit 1; fi
[ "$RC" -ne 0 ] && { GATE_FAIL=1; say "G2 gate verdict is FAIL (report still written)"; }
[ -f "$SET/report.md" ] || { say "ABORT: report.md missing although report.json exists -- report writer broke"; exit 1; }
sed -n '1,70p' "$SET/report.md" | tee -a "$L/g2_driver.log"

# The pack must be the pairs the numbers were measured on -> build it from the manifest, and treat an
# empty pack as a failure: on 2026-11-14 this step "passed" while writing 0 files (AGENTS.md 8.6 class).
$PY scripts/listen_pack.py --manifest "$SET/manifest.jsonl" --per-bucket 5 --out "$LISTEN" > "$L/g2_listen.log" 2>&1
RC=$?; say "listening pack exit=$RC ($(ls "$LISTEN"/*.wav 2>/dev/null | wc -l | tr -d ' ') wavs -> $LISTEN)"
[ "$RC" -ne 0 ] && say "WARN: listening pack failed -- see $L/g2_listen.log"
if grep -qE "^\*\*G2: PASS" "$SET/report.md"; then say "G2 PASS"; exit 0; fi
say "G2 FAILED (read the DTW row's reference column before concluding the model is bad -- see"
say "silent-pass-audit section 12: the 0.40 gate is stricter than the paper's own 0.81)"
exit 1
