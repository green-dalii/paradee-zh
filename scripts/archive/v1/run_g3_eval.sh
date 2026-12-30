#!/bin/bash
# G3: the full evaluation of the finished bilingual model (`M5` iteration happens by reading this).
#
# One command, in the order the metrics need, with every step's exit code checked -- a missing metric
# must never read as a passing one (that defect class is documented in
# reference/research/silent-pass-audit.md).
#
#   bash scripts/run_g3_eval.sh                 # 200 utterances/bucket
#   N=100 bash scripts/run_g3_eval.sh           # smaller/faster
#   SET=out/eval/g3b bash scripts/run_g3_eval.sh
#
# What it produces (all under $SET unless noted):
#   wavs/ + manifest.jsonl   the student/teacher pairs
#   report.md / report.json  DTW, CER, UTMOS, CAM++ speaker similarity, code-switch CER + English
#                            word recall, tone (F0 contour), sample size, and the G3 verdict
#   ../../out/listen/g3/     a listening pack (the user cannot always listen, so it is always built)
set -u
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
L=.tmp/logs
TEXT=checkpoints/text_s+mlp_zh_en/last.pt
DEC=${DEC:-checkpoints/vh_zh_en_gan/last.pt}
SET=${SET:-out/eval/g3}
N=${N:-200}
TONE=${TONE:-legacy}   # legacy = tone_error_rate (historic 8.6% scale); decisive = teacher-clear syllables only
mkdir -p "$L" out/reports
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/g3_eval.log"; }

for f in "$TEXT" "$DEC"; do
  [ -f "$f" ] || { say "ABORT: missing $f"; exit 1; }
done
# G3 is meaningless on a half-trained text side: the tone metric and the duration error both come from
# it, and a resumable checkpoint sits at a 500-step boundary, not necessarily at the horizon.
TSTEP=$($PY -c "import torch;print(int(torch.load('$TEXT',map_location='cpu').get('step',-1)))" 2>/dev/null || echo -1)
say "text checkpoint step=$TSTEP, decoder=$DEC, n=$N per bucket -> $SET"
[ "$TSTEP" -lt 100 ] && say "WARN: text checkpoint is at step $TSTEP -- G3 numbers will not mean much"

say "step 1/3 building the evaluation set"
$PY scripts/make_eval_set.py --text-ckpt "$TEXT" --dec "$DEC" --n "$N" --held-rows 200 --out "$SET" \
  > "$L/g3_make_eval.log" 2>&1
RC=$?; say "make_eval_set exit=$RC"
[ "$RC" -ne 0 ] && { say "ABORT: could not build the eval set -- see $L/g3_make_eval.log"; exit 1; }

say "step 2/3 running all metrics (DTW / CER / UTMOS / CAM++ / code-switch / tone)"
# --shards is omitted on purpose: eval_report derives the per-bucket teacher globs from
# data/config_zh.json (AGENTS.md #7), and a missing tone measurement now fails the gate instead of
# silently disappearing.
TONEARG=""
[ "$TONE" = "decisive" ] && TONEARG="--tone-new-semantics"
# shellcheck disable=SC2086
$PY scripts/eval_report.py --set "$SET" --gate G3 $TONEARG \
  --text-ckpt "$TEXT" --train-log .tmp/logs/m4_stage2.log > "$L/g3_report.log" 2>&1
RC=$?; say "eval_report exit=$RC"
# A FAILING GATE IS A RESULT, NOT A CRASH: keep the report and the listening pack, exit non-zero at the
# end. Before 2026-11-14 this aborted here, so a FAILED G3 produced report.json but no report.md and no
# pack -- i.e. the run that most needs a report produced the least (the report writer also KeyError'd on
# a renamed tone field; both fixed).
GATE_FAIL=0
if [ ! -f "$SET/report.json" ]; then say "ABORT: eval_report produced no report.json -- see $L/g3_report.log"; exit 1; fi
[ "$RC" -ne 0 ] && { GATE_FAIL=1; say "G3 gate verdict is FAIL (report still written; see below)"; }
[ -f "$SET/report.md" ] || { say "ABORT: report.md missing although report.json exists -- report writer broke"; exit 1; }
sed -n '1,60p' "$SET/report.md" | tee -a "$L/g3_eval.log"

say "step 3/3 building the listening pack"
$PY scripts/listen_pack.py --manifest "$SET/manifest.jsonl" --per-bucket 5 --out out/listen/g3 > "$L/g3_listen.log" 2>&1
RC=$?; say "listen_pack exit=$RC ($(ls out/listen/g3/*.wav 2>/dev/null | wc -l | tr -d ' ') wavs; the gate verdict does not depend on it)"
[ "$RC" -ne 0 ] && say "WARN: listening pack failed -- see $L/g3_listen.log"

# The verdict line is the one thing to read; the table above it is evidence.
if [ "$GATE_FAIL" = "0" ] && grep -qE "^\*\*G3: PASS" "$SET/report.md"; then
  say "G3 PASS -- see $SET/report.md and out/listen/g3/"
  exit 0
fi
say "G3 FAILED -- see $SET/report.md; next step is the ROADMAP M5 playbook (symptom -> knob table)"
exit 1
