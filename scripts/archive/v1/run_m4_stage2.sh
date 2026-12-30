#!/bin/bash
# M4 stage 2: adversarial fine-tune of the vhead, with a budget derived from MEASURED throughput.
#
# Why this is a separate script and not part of run_m4_vhead.sh: the upstream recipe asks for 10,000
# adversarial steps at bs 8, but this machine runs a GAN step at ~3.6 s (measured, and independent of
# batch size -- it is a fixed per-step cost, not a throughput issue), so 10k steps would take ~10 h.
# The budget is therefore a parameter with its own record, instead of silently editing the recipe.
#
#   STEPS=3000 bash scripts/run_m4_stage2.sh          # default
#   STEPS=10000 bash scripts/run_m4_stage2.sh         # the full upstream recipe (~10 h)
#
# Preconditions: stage 1 finished (checkpoints/vh_zh_en/last.pt at step 20000), and NO other heavy
# process running (this is the one that fights for MPS memory).
set -u
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1
export PYTORCH_MPS_HIGH_WATERMARK_RATIO=${PYTORCH_MPS_HIGH_WATERMARK_RATIO:-2.0}
PY=vendor/paradee/training/.venv/bin/python
L=.tmp/logs
STEPS=${STEPS:-3000}
SRC=${SRC:-checkpoints/vh_zh_en/last.pt}
TAG=${TAG:-_zh_en_gan}
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/m4_stage2_driver.log"; }

[ -f "$SRC" ] || { say "ABORT: $SRC missing (stage 1 must finish first)"; exit 1; }
# a stale GAN checkpoint would be RESUMED instead of --init-from (the resume branch wins), which would
# silently continue an earlier, differently-budgeted run; start clean on purpose.
if [ -d "checkpoints/vh$TAG" ] && [ "${KEEP:-0}" != "1" ]; then
  say "removing stale checkpoints/vh$TAG (set KEEP=1 to resume instead)"
  rm -rf "checkpoints/vh$TAG"
fi

VOICES=$($PY scripts/voices.py | awk '/^--voices/{print $2}')
say "stage 2: $STEPS adversarial steps at bs 8 from $SRC (measured 3.6 s/step -> ~$((STEPS*36/600)) min)"
$PY scripts/train_vhead.py --head v2 --dim 160 --blocks 4 --fine-stft \
    --harm-weight 2 --mod-weight 5 --voices "$VOICES" --ignore-unlisted-corpora --gan --mel-weight 3 --bs 8 \
    --init-from "$SRC" --steps "$STEPS" --shards 999 \
    --data-glob 'data/teacher/*/shard_*.pt' --eval-every 1000 --eval-rows 8 \
    --assert-style-grads --device mps --tag "$TAG" > "$L/m4_stage2.log" 2>&1
RC=$?; say "stage 2 exit=$RC"
grep -E "^EVAL |STYLE_GRAD_ASSERT" "$L/m4_stage2.log" | tail -6 | tee -a "$L/m4_stage2_driver.log"
[ "$RC" -ne 0 ] && { say "ABORT: stage 2 failed -- see $L/m4_stage2.log"; exit 1; }
say "stage 2 done: checkpoints/vh$TAG/last.pt"
say "next: bash scripts/run_g2_report.sh"
