#!/bin/bash
# M4 stage 3: fine-tune the vhead on the features the TEXT SIDE will actually hand it.
#
# Why this stage exists (the one structural defect G2 exposed):
#   stage 1/2 trained the head on the teacher's oracle features (teacher pred_dur -> F0/N/t_en),
#   but at inference the head is fed the *student's own* predictions. So the head is only ever
#   precise about inputs it will never see. Measured 2026-11-14 on 600 utterances:
#       teacher-forced decoder             DTW 0.5347   (what stage 1/2 optimise)
#       text-side features + teacher dec   DTW 0.8315   (= G1)
#       full student, its own features     DTW 1.0748   (= G2)
#   i.e. the head AMPLIFIES its upstream's feature error by 1.29x, while Paradee's own reported
#   student shrinks it (their 0.81 free-running < 0.91 text-side). This stage removes that mismatch
#   by training on exactly the free-running features. Evidence: reference/research/why-cs-beats-teacher.md
#
# Budget: 0.89 s/step at bs 8 with --feat-ckpt on this M1 Pro (MPS), so 6000 steps is ~1.5 h.
#   STEPS=6000 bash scripts/run_m4_student_feat.sh
#   STEPS=12000 bash scripts/run_m4_student_feat.sh        # ~3 h
#   KEEP=1 ...                                             # resume an interrupted run instead of restarting
#
# Preconditions: M4 stage 1/2 done (default SRC = vh_zh_en_gan/last.pt) and the text side trained
# (FEAT = checkpoints/text_s+mlp_zh_en/last.pt). No other heavy process may run.
set -u
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1
export PYTORCH_MPS_HIGH_WATERMARK_RATIO=${PYTORCH_MPS_HIGH_WATERMARK_RATIO:-2.0}
PY=vendor/paradee/training/.venv/bin/python
L=.tmp/logs
STEPS=${STEPS:-6000}
BS=${BS:-8}
SRC=${SRC:-checkpoints/vh_zh_en_gan/last.pt}
FEAT=${FEAT:-checkpoints/text_s+mlp_zh_en/last.pt}
TAG=${TAG:-_zh_en_sf}
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/m4_stage3_driver.log"; }

[ -f "$SRC" ] || { say "ABORT: $SRC missing (M4 stage 1/2 must finish first)"; exit 1; }
[ -f "$FEAT" ] || { say "ABORT: $FEAT missing (the text side must be trained)"; exit 1; }
# a stale run dir would be RESUMED (resume wins over --init-from), silently continuing an older budget
if [ -d "checkpoints/vh$TAG" ] && [ "${KEEP:-0}" != "1" ]; then
  say "removing stale checkpoints/vh$TAG (KEEP=1 to resume instead)"
  rm -rf "checkpoints/vh$TAG"
fi

VOICES=$($PY scripts/voices.py | awk '/^--voices/{print $2}')
say "stage 3: $STEPS steps at bs $BS, head <- $SRC, features <- the text side $FEAT"
say "measured 0.89 s/step -> ~$((STEPS * 89 / 6000)) min"
$PY scripts/train_vhead.py --head v2 --dim 160 --blocks 4 --fine-stft \
    --harm-weight 2 --mod-weight 5 --voices "$VOICES" --mel-weight 3 --bs "$BS" \
    --init-from "$SRC" --steps "$STEPS" --shards 999 --lr 1.5e-4 \
    --feat-ckpt "$FEAT" \
    --data-glob 'data/teacher/*/shard_*.pt' --eval-every 1000 --eval-rows 8 \
    --assert-style-grads --device mps --tag "$TAG" > "$L/m4_stage3.log" 2>&1
RC=$?
say "stage 3 exit=$RC"
grep -E "^EVAL |^FEATSTAT|STYLE_GRAD_ASSERT" "$L/m4_stage3.log" | tail -12 | tee -a "$L/m4_stage3_driver.log"
[ "$RC" -ne 0 ] && { say "ABORT: stage 3 failed -- see $L/m4_stage3.log"; exit 1; }
say "stage 3 done: checkpoints/vh$TAG/last.pt"
say "next: DEC=checkpoints/vh$TAG/last.pt bash scripts/run_g2_report.sh"
