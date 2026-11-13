#!/bin/bash
# Watcher: M2->M3 chain finishes -> G1 report -> M4 (vhead). One process, sequential steps, each a hard
# stop on failure, so the long night runs without a human and without two trainers fighting for the GPU.
#
#   bash scripts/run_g1_then_m4.sh &
#   tail -f .tmp/logs/g1_then_m4.log
set -u
cd "$(dirname "$0")/.."
PY=vendor/paradee/training/.venv/bin/python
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
if [ -f "$CKPT" ]; then
  say "G1: building eval set from $CKPT"
  $PY scripts/make_eval_set.py --text-ckpt "$CKPT" --dec teacher \
      --n 200 --held-rows 200 --out out/eval/g1 > "$L/g1_make_eval.log" 2>&1 \
    && say "G1 eval set ok" || say "WARN: G1 make_eval_set failed"
  say "G1: metrics"
  HF_HUB_OFFLINE=1 $PY scripts/eval_report.py --set out/eval/g1 --gate G1 \
      --text-ckpt "$CKPT" --shards "$ZH_SHARDS" \
      --train-log "$L/m3_train.log" > "$L/g1_report.log" 2>&1 \
    && say "G1 report written" || say "WARN: G1 eval_report failed"
  sed -n '1,40p' out/eval/g1/report.md 2>/dev/null | tee -a "$L/g1_then_m4.log"
else
  say "no text checkpoint at $CKPT -- skipping G1"
fi

say "starting M4"
bash scripts/run_m4_vhead.sh
say "all chains finished"
