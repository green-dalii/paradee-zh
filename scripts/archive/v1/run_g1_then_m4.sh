#!/bin/bash
# Watcher: M2->M3 chain finishes -> G1 report -> M4 (vhead). One process, sequential steps.
# G1 refuses to judge a checkpoint whose step is not M3_STEPS (a killed M3 leaves step 7500/8000);
# M4 runs regardless (its half learns from corpus features, not from the text side), and the exit
# code is non-zero unless both halves proved themselves, so a green log is never ambiguous.
#
#   bash scripts/run_g1_then_m4.sh &
#   tail -f .tmp/logs/g1_then_m4.log
set -u
cd "$(dirname "$0")/.."
PY=vendor/paradee/training/.venv/bin/python
# Same guard as M3/M4: on this machine the driver reports ~37 GiB of "other allocations", so the
# default 1.7x cap leaves only ~5.4 GiB -- not enough for a step that renders audio (G1 renders 600).
export PYTORCH_MPS_HIGH_WATERMARK_RATIO=${PYTORCH_MPS_HIGH_WATERMARK_RATIO:-2.0}
# the teacher reference bucket follows the config, not a hardcoded voice name (AGENTS.md #7)
ZH_SHARDS=$($PY scripts/voices.py | awk '/zh glob/{print $3}')
L=.tmp/logs
mkdir -p "$L"
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/g1_then_m4.log"; }

say "waiting for the M2->M3 chain"
for _ in $(seq 1 900); do
  grep -q "chain complete\|M3 FAILED\|ABORT" "$L/chain.log" 2>/dev/null && break
  sleep 60
done
if ! grep -q "chain complete" "$L/chain.log" 2>/dev/null; then
  say "chain did not complete cleanly:"; grep -E "M3 FAILED|ABORT" "$L/chain.log" | tail -3 | tee -a "$L/g1_then_m4.log"
  say "continuing to M4 anyway (the decoder half trains on corpus features, not on the text side)"
fi

CKPT=checkpoints/text_s+mlp_zh_en/last.pt
M3_STEPS=${M3_STEPS:-8000}
G1=failed; M4=failed          # until proven otherwise: this script must not exit 0 by default
if [ -f "$CKPT" ]; then
  # A killed M3 leaves last.pt at the last 500-step boundary (e.g. 7500 of 8000). The old check only
  # tested that the FILE exists, so G1 published a gate verdict for a half-trained model, with dur_mae
  # taken from an even older EVAL line. Verify the step instead (audit finding H1).
  STEP=$($PY -c "import torch;d=torch.load('$CKPT',map_location='cpu');print(int(d.get('step',-1)))" 2>/dev/null || echo -1)
  if [ "$STEP" != "$M3_STEPS" ]; then
    say "G1: NOT MEASURED -- $CKPT is step $STEP of $M3_STEPS (M3 died or was resumed wrong)."
    say "    Refusing to publish a gate verdict for a half-trained model. M4 still runs (decoupled)."
    G1=not_measured
  else
    say "G1: checkpoint step $STEP == $M3_STEPS, building eval set"
    if $PY scripts/make_eval_set.py --text-ckpt "$CKPT" --dec teacher \
         --n 200 --held-rows 200 --out out/eval/g1 > "$L/g1_make_eval.log" 2>&1; then
      say "G1 eval set ok"
      say "G1: metrics"
      if HF_HUB_OFFLINE=1 $PY scripts/eval_report.py --set out/eval/g1 --gate G1 \
           --text-ckpt "$CKPT" --shards "$ZH_SHARDS" \
           --train-log "$L/m3_train.log" > "$L/g1_report.log" 2>&1; then
        sed -n '1,40p' out/eval/g1/report.md 2>/dev/null | tee -a "$L/g1_then_m4.log"
        if grep -qE "^\*\*G1: PASS" out/eval/g1/report.md 2>/dev/null; then G1=ok
        else say "G1: report says FAIL -- see out/eval/g1/report.md"; fi
      else
        say "G1: eval_report FAILED (exit=$?) -- see $L/g1_report.log"
      fi
    else
      say "G1: make_eval_set FAILED (exit=$?) -- see $L/g1_make_eval.log"
    fi
  fi
else
  say "no text checkpoint at $CKPT -- G1: NOT MEASURED"
  G1=not_measured
fi

say "starting M4"
if bash scripts/run_m4_vhead.sh; then M4=ok; else say "ABORT: M4 failed (see $L/m4.log)"; fi
say "SUMMARY: G1=$G1 M4=$M4"
if [ "$G1" = ok ] && [ "$M4" = ok ]; then say "all chains finished"; exit 0; fi
say "chain finished with failures (G1=$G1 M4=$M4)"
exit 1
