#!/bin/bash
# R1 — decompose the DTW gap: the TEACHER's text-side features through OUR decoder.
#
# Why: v1.0 has G1 0.8315 (student text side + teacher decoder) and G2/G3 1.0748 (student + student).
# The paper's third cell -- teacher text side + student decoder -- is 0.50, and its full student is 0.81.
# Without our own version of that cell we cannot say whether the 1.07 is "a weak decoder" or "a harder
# task" (2 voices x 3 buckets vs the paper's 1 voice). This script produces that cell: it feeds the
# corpus rows' own t_en / F0 / N / pred_dur (stored in the shards) into checkpoints/baseline_v1.0's
# decoder, then runs the same metric stack. No training.
#
# PRE-REGISTERED BANDS (written before the 600-sentence run; see reference/research/optimization-plan.md §4 R1)
#   DTW <= 0.80        decoder is fine  -> the gap lives in the text side's feature shape -> R5 (no training)
#   DTW 0.80 .. 0.95   decoder is mid   -> run R2 (1500-step GAN on student features), target full <= 0.95
#   DTW >  0.95        decoder is the cause -> R2, and consider R4 (single-voice diagnostic)
#
# usage:  bash scripts/run_halfswap_eval.sh            # 200/bucket, ~25 min
#         N=50 bash scripts/run_halfswap_eval.sh       # quick pass
set -u
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1
export PYTORCH_MPS_HIGH_WATERMARK_RATIO=${PYTORCH_MPS_HIGH_WATERMARK_RATIO:-2.0}
PY=vendor/paradee/training/.venv/bin/python
L=.tmp/logs
TEXT=${TEXT:-checkpoints/baseline_v1.0/text_side.pt}
DEC=${DEC:-checkpoints/baseline_v1.0/decoder.pt}
SET=${SET:-out/eval/g2_tt}
BASE=${BASE:-out/eval/g3}          # the v1.0 baseline (student text side + our decoder)
N=${N:-200}
# optional: pin the style-row order when data/config_zh.json holds more voices than the checkpoint
# under test (e.g. the 3-voice config while a 2-voice decoder is being evaluated). Empty = config order.
VOICES=${VOICES:-}
VOPT=(); [ -n "$VOICES" ] && VOPT=(--voices "$VOICES")
mkdir -p "$L" out/reports
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/halfswap.log"; }

for f in "$TEXT" "$DEC"; do [ -f "$f" ] || { say "ABORT: missing $f"; exit 1; }; done
say "R1 half-swap: TEACHER text-side features -> OUR decoder ($DEC), n=$N/bucket -> $SET"

say "step 1/3 building the eval set with --text-side teacher"
$PY scripts/make_eval_set.py --text-ckpt "$TEXT" --dec "$DEC" --text-side teacher \
  --n "$N" --held-rows 200 --out "$SET" "${VOPT[@]}" > "$L/halfswap_make_eval.log" 2>&1
RC=$?; say "make_eval_set exit=$RC"
[ "$RC" -ne 0 ] && { say "ABORT: eval set build failed -- see $L/halfswap_make_eval.log"; exit 1; }
[ -f "$SET/manifest.jsonl" ] || { say "ABORT: no manifest"; exit 1; }

say "step 2/3 metrics (tone is skipped: tone_check reads the text side only, so it is identical in both arms)"
$PY scripts/eval_report.py --set "$SET" --gate G2 \
  --text-ckpt "$TEXT" --skip tone --train-log .tmp/logs/m4_stage2.log > "$L/halfswap_report.log" 2>&1
RC=$?; say "eval_report exit=$RC"
[ -f "$SET/report.json" ] || { say "ABORT: eval_report produced no report.json -- see $L/halfswap_report.log"; exit 1; }
[ -f "$SET/report.md" ] || { say "ABORT: report.md missing -- report writer broke"; exit 1; }
sed -n '1,45p' "$SET/report.md" | tee -a "$L/halfswap.log"

say "step 3/3 before/after table vs the v1.0 baseline"
$PY scripts/compare_reports.py --a "$BASE" --b "$SET" \
  --label-a "student text side + our decoder (v1.0 baseline)" \
  --label-b "TEACHER text side + our decoder (R1)" \
  --json out/reports/halfswap_delta.json > "$L/halfswap_delta.log" 2>&1
RC=$?; say "compare exit=$RC"; sed -n '1,40p' "$L/halfswap_delta.log" | tee -a "$L/halfswap.log"

$PY scripts/listen_pack.py --manifest "$SET/manifest.jsonl" --per-bucket 5 --out out/listen/g2_tt \
  > "$L/halfswap_listen.log" 2>&1
say "listening pack exit=$? ($(ls out/listen/g2_tt/*.wav 2>/dev/null | wc -l | tr -d ' ') wavs -> out/listen/g2_tt)"

say "R1 PRE-REGISTERED BANDS:"
say "  DTW <= 0.80      -> decoder fine; gap is the text side's feature shape; do R5, do NOT train"
say "  DTW 0.80-0.95    -> decoder mid; run R2 (1500-step GAN on student features), target full <= 0.95"
say "  DTW >  0.95      -> decoder is the main cause; run R2, consider R4"
say "done: read $SET/report.md + out/reports/halfswap_delta.json"
