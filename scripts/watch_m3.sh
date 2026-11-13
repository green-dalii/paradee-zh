#!/bin/bash
# Supervisor for the long unattended run: if M3 (or the chain around it) dies, restart it from the
# last checkpoint automatically.
#
# Why this exists: on 2026-11-13 the machine put the trainer through two MPS OOMs and one OS SIGKILL
# under memory pressure. Every one of those cost a manual restart plus a human noticing it. With
# checkpoints every 500 steps a restart loses at most ~17 min of training, so an automatic restart is
# strictly better than waiting for someone to look.
#
# What it deliberately does NOT do:
#   * run two chains at once (it checks for a live chain first)
#   * restart a finished or deliberately-lost run (it stops when M3 reaches the horizon / chain completes)
#   * touch M4: once M3 is done, the G1 watcher owns M4, and `--gan`/memory ordering must stay one-at-a-time
#
#   nohup bash scripts/watch_m3.sh > .tmp/logs/watch_m3.log 2>&1 &
set -u
cd "$(dirname "$0")/.."
PY=vendor/paradee/training/.venv/bin/python
L=.tmp/logs
STEPS=${M3_STEPS:-8000}
MAX_RESTARTS=${MAX_RESTARTS:-6}
CURRENT_RUN=checkpoints/text_s+mlp_zh_en
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/watch_m3.log"; }

ckpt_step() {
  [ -f "$CURRENT_RUN/last.pt" ] || { echo -1; return; }
  MPS_DISABLE_FALLBACK=1 $PY -c "
import torch,sys
try: print(int(torch.load('$CURRENT_RUN/last.pt', map_location='cpu').get('step', -1)))
except Exception: print(-1)" 2>/dev/null || echo -1
}

say "supervisor start: horizon=$STEPS steps, max restarts=$MAX_RESTARTS"
restarts=0
while true; do
  # 1) finished?
  if grep -q "chain complete" "$L/chain.log" 2>/dev/null; then
    # hand over to the G1 -> M4 -> G2 watcher, so the rest of the night needs no human either
    if ! pgrep -f "run_g1_then_m4.sh" >/dev/null; then
      say "chain complete -> starting the G1 -> M4 -> G2 watcher"
      nohup bash scripts/run_g1_then_m4.sh >> "$L/g1_then_m4_driver.log" 2>&1 &
    fi
    say "supervisor exiting"
    exit 0
  fi
  STEP=$(ckpt_step)
  if [ "$STEP" = "$STEPS" ]; then say "M3 checkpoint at step $STEP == horizon -- supervisor exiting"; exit 0; fi
  # 2) is anything already working on it?
  if pgrep -f "scripts/train_text.py" >/dev/null || pgrep -f "run_m2_m3_chain.sh" >/dev/null; then
    sleep 60; continue
  fi
  # 3) nothing is running and we are not done -> restart from the last checkpoint
  if [ "$restarts" -ge "$MAX_RESTARTS" ]; then
    say "ABORT: $restarts restarts already used; leaving it to a human (last checkpoint step $STEP)"
    exit 1
  fi
  restarts=$((restarts + 1))
  say "no trainer and no chain, and step $STEP < $STEPS -> restart #$restarts"
  for f in chain.log m3_train.log; do
    [ -f "$L/$f" ] && mv "$L/$f" "$L/${f%.log}.attemptK$(date +%H%M).log"
  done
  nohup bash scripts/run_m2_m3_chain.sh >> "$L/chain_driver.log" 2>&1 &
  sleep 45
done
