#!/bin/bash
# Chain M2 -> merge -> G0b gate -> M3 (text-side training), so the long corpus job and the long
# training job run back to back without a human in between. Each step is a hard stop on failure:
# a silently-failed gate would waste 8,000 training steps on a broken corpus.
#
#   bash scripts/run_m2_m3_chain.sh            # start the watcher in the background
#   tail -f .tmp/logs/chain.log                # watch
#
# Why a watcher and not `&&`: M2 was already running when this was written. The script waits for the
# M2 driver to print its "done" line, so launching it early is safe and idempotent.
set -u
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
L=.tmp/logs
# row order comes from the config so a voice switch never needs a script edit (AGENTS #7)
VOICES=$($PY scripts/voices.py | awk '/^--voices/{print $2}')
mkdir -p "$L" out/reports
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/chain.log"; }

say "chain start; waiting for M2 driver to finish"
for _ in $(seq 1 720); do          # up to 12 h of waiting
  if grep -q "^done " "$L/m2_driver.log" 2>/dev/null; then break; fi
  sleep 60
done
if ! grep -q "^done " "$L/m2_driver.log" 2>/dev/null; then say "ABORT: M2 driver never finished"; exit 1; fi
say "M2 driver finished:"; grep -E "^exit=" "$L/m2_status.txt" 2>/dev/null | tr '\n' ' ' > "$L/chain_status.tmp"
cat "$L/chain_status.tmp" >> "$L/chain.log"; echo >> "$L/chain.log"
if grep -qE "^exit=[1-9]" "$L/m2_status.txt" 2>/dev/null; then
  say "ABORT: at least one M2 synthesis process failed (see .tmp/logs/m2_*.log)"; exit 1
fi

say "step 2/4 merge shards"
if ! $PY scripts/merge_teacher_shards.py --raw data/teacher_raw --out data/teacher > "$L/m2_merge.log" 2>&1; then
  say "ABORT: merge failed (see $L/m2_merge.log)"; exit 1
fi
tail -3 "$L/m2_merge.log" | tee -a "$L/chain.log"

say "step 3/4 G0b corpus gate"
if ! $PY scripts/corpus_gate.py --glob 'data/teacher/*/shard_*.pt' --expect 'zh=12000,en=8000,cs=4000' \
       --expect-tol 0.01 --out out/reports/g0b.json > "$L/m2_gate.log" 2>&1; then
  say "ABORT: G0b gate FAILED -- inspect out/reports/g0b.json and $L/m2_gate.log"; exit 1
fi
grep -E "^zh|^en|^cs|^TOTAL" "$L/m2_gate.log" | tee -a "$L/chain.log"

# MPS memory: keep the DEFAULT high-watermark (1.7 x recommended). Disabling the cap (ratio 0.0) is
# the wrong fix -- it was tried and it makes things worse: with no cap PyTorch's caching allocator grew
# to ~20 GiB (measured: process RSS 1 GB, machine compressed 13.5 GB + swap 60 GB) and the run was
# SIGKILLed by the OS. The "other allocations 38 GiB" in the earlier OOM was a SYMPTOM of system-wide
# memory pressure (a killed 10 GiB trainer had not been reclaimed yet), not a property of our process:
# on a fresh process torch.mps.driver_allocated_memory() is 0 and the full 42.43 GiB is available.
# Real stabiliser: the trainers flush the MPS cache every 100 steps, and nothing else may run alongside.
# 2.0 x recommended_max = 49.9 GiB of total budget. Why not the default 1.7 (=42.43 GiB): the driver
# reports "other allocations" ~37 GiB on this machine, leaving only ~5.4 GiB, and the in-training eval
# (teacher iSTFTNet decoder) needs 5.40 GiB -- it failed twice at exactly that point. Our live usage
# stays around 6 GiB, so the higher guard only adds headroom; it does not change steady-state memory.
export PYTORCH_MPS_HIGH_WATERMARK_RATIO=${PYTORCH_MPS_HIGH_WATERMARK_RATIO:-2.0}
say "step 4/4 M3 text-side training (8000 steps, bs 32, hot start, 2 voices; MPS watermark ratio=$PYTORCH_MPS_HIGH_WATERMARK_RATIO)"
$PY scripts/train_text.py s+mlp --steps 8000 --bs 32 \
    --data-glob 'data/teacher/*/shard_*.pt' --voices "$VOICES" \
    --init-hot hf/paradee13/text_side.pt --probe-voices --assert-style-grads \
    --eval-rows 12 --tag _zh_en > "$L/m3_train.log" 2>&1
RC=$?
say "M3 finished with exit=$RC"
grep -E "^step |^EVAL |STYLE_GRAD" "$L/m3_train.log" | tail -30 | tee -a "$L/chain.log"
if [ "$RC" -ne 0 ]; then say "M3 FAILED -- see $L/m3_train.log"; exit 1; fi

say "M3 done; building listening pack"
$PY scripts/listen_pack.py --pairs checkpoints/text_s+mlp_zh_en --out out/listen/g1 >> "$L/chain.log" 2>&1
say "chain complete"
