#!/bin/bash
# Watcher: when the M2->M3 chain finishes, build the G1 eval set and the G1 report automatically,
# so the gate is decided on numbers instead of on "the training finished".
#
#   bash scripts/run_m3_eval_chain.sh &
#   tail -f .tmp/logs/g1_eval.log
#
# G1 (ROADMAP): dur_mae <= 15 ms, dtw <= 0.60 through the FROZEN TEACHER decoder, both style rows learn.
# We evaluate through the teacher decoder on purpose: at G1 the vhead does not exist yet, and the text
# side's job is to predict the teacher's duration/F0/asr, not to sound good on its own.
set -u
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
L=.tmp/logs
mkdir -p "$L" out/reports
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/g1_eval.log"; }

say "waiting for M2->M3 chain to finish"
for _ in $(seq 1 900); do
  grep -q "chain complete\|M3 FAILED\|ABORT" "$L/chain.log" 2>/dev/null && break
  sleep 60
done
if grep -q "M3 FAILED\|ABORT" "$L/chain.log" 2>/dev/null; then
  say "ABORT: upstream chain reported a failure:"; grep -E "FAILED|ABORT" "$L/chain.log" | tail -3 | tee -a "$L/g1_eval.log"; exit 1
fi
if ! grep -q "chain complete" "$L/chain.log" 2>/dev/null; then
  say "ABORT: chain never completed"; exit 1
fi

CKPT=checkpoints/text_s+mlp_zh_en/last.pt
say "chain complete; building G1 eval set from $CKPT"
$PY scripts/make_eval_set.py --text-ckpt "$CKPT" --dec teacher --n 200 --held-rows 200 \
    --out out/eval/g1 > "$L/g1_make_eval.log" 2>&1 || { say "ABORT: make_eval_set failed (see $L/g1_make_eval.log)"; exit 1; }
tail -12 "$L/g1_make_eval.log" | tee -a "$L/g1_eval.log"

say "running G1 metrics (DTW / CER / UTMOS / CAM++ / tone)"
$PY scripts/eval_report.py --set out/eval/g1 --gate G1 \
    --text-ckpt "$CKPT" --shards 'data/teacher/zh_zf_001/shard_*.pt' > "$L/g1_report.log" 2>&1 \
  || say "WARN: eval_report returned non-zero (inspect $L/g1_report.log)"
sed -n '1,60p' out/eval/g1/report.md 2>/dev/null | tee -a "$L/g1_eval.log"

# pick the best text checkpoint: DTW of the last few snapshots (the tail can overfit)
say "comparing step snapshots (DTW through the teacher decoder, 20 utterances each)"
for f in checkpoints/text_s+mlp_zh_en/step*.pt; do
  [ -e "$f" ] || continue
  s=$(basename "$f" .pt)
  $PY scripts/make_eval_set.py --text-ckpt "$f" --dec teacher --n 20 --held-rows 200 \
      --out "out/eval/snap_$s" > "$L/snap_$s.log" 2>&1
done
say "G1 evaluation done -- inspect out/eval/g1/report.md"
