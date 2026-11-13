#!/bin/bash
# M4: vhead training (two stages), then the G2 report. Deliberately independent of M3:
# the decoder half learns from the CORPUS's teacher features (t_en/F0/N/audio), not from the text side,
# so a mediocre G1 does not invalidate an M4 run -- that is the point of the decoupled method.
#
#   stage 1: 20,000 steps, spectrogram + fine-STFT + harmonicity + modulation losses (upstream v1.1 recipe)
#   stage 2: 10,000 steps adversarial (--gan --mel-weight 3 --bs 8, logit normalisation of the spec loss)
#
# Memory: `load_rows` keeps audio (76%) + t_en for all 24k rows = ~9.1 GiB resident. That is fine alone on
# this 32 GB machine and fatal next to anything else, so refuse to start when free memory is low.
#
# No --utmos: vendor's utmos.py does torch.hub.load(), which times out on this network; scripts/utmos_score.py
# (ONNX) is used by the G2 report instead.
set -u
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
L=.tmp/logs
# row order comes from the config so a voice switch never needs a script edit (AGENTS #7)
VOICES=$(vendor/paradee/training/.venv/bin/python -c "import json;v=json.load(open('data/config_zh.json'))['voices'];print(\"en_%s,zh_%s\" % (v[0], v[1]))")
mkdir -p "$L" out/reports
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/m4.log"; }

FREE_GB=$(vm_stat | awk '/Pages free/{f=$3} /Pages inactive/{i=$3} END{gsub("\\.","",f); gsub("\\.","",i); printf "%.0f", (f+i)*16384/1073741824}')
say "free memory (free+inactive) = ${FREE_GB} GB"
if [ "${FREE_GB:-0}" -lt 14 ]; then
  say "ABORT: need >=14 GB free for the ~9.1 GiB corpus (synthesis or another trainer still running?)"
  exit 1
fi

say "M4 stage 1/2: 20k steps, bs 16"
$PY scripts/train_vhead.py --head v2 --dim 160 --blocks 4 --fine-stft \
    --harm-weight 2 --mod-weight 5 --voices "$VOICES" \
    --init-hot hf/paradee13/decoder.pt --steps 20000 --bs 16 --shards 999 \
    --data-glob 'data/teacher/*/shard_*.pt' --eval-every 2500 --eval-rows 8 \
    --assert-style-grads --device mps --tag _zh_en > "$L/m4_stage1.log" 2>&1
RC=$?; say "stage 1 exit=$RC"
grep -E "^EVAL |STYLE_GRAD " "$L/m4_stage1.log" | tail -6 | tee -a "$L/m4.log"
[ "$RC" -ne 0 ] && { say "ABORT: stage 1 failed (see $L/m4_stage1.log)"; exit 1; }

say "M4 stage 2/2: 10k adversarial steps, bs 8"
$PY scripts/train_vhead.py --head v2 --dim 160 --blocks 4 --fine-stft \
    --harm-weight 2 --mod-weight 5 --voices "$VOICES" --gan --mel-weight 3 --bs 8 \
    --init-from checkpoints/vh_zh_en/last.pt --steps 10000 --shards 999 \
    --data-glob 'data/teacher/*/shard_*.pt' --eval-every 2000 --eval-rows 8 \
    --assert-style-grads --device mps --tag _zh_en_gan > "$L/m4_stage2.log" 2>&1
RC=$?; say "stage 2 exit=$RC"
grep -E "^EVAL |STYLE_GRAD " "$L/m4_stage2.log" | tail -6 | tee -a "$L/m4.log"
[ "$RC" -ne 0 ] && { say "ABORT: stage 2 failed (see $L/m4_stage2.log)"; exit 1; }

say "building G2 eval set (vhead path, 200 utterances/bucket)"
$PY scripts/make_eval_set.py --text-ckpt checkpoints/text_s+mlp_zh_en/last.pt \
    --dec checkpoints/vh_zh_en_gan/last.pt --n 200 --held-rows 200 --out out/eval/g2 > "$L/g2_make_eval.log" 2>&1
say "running G2 metrics"
$PY scripts/eval_report.py --set out/eval/g2 --gate G2 \
    --text-ckpt checkpoints/text_s+mlp_zh_en/last.pt --shards 'data/teacher/zh_zf_001/shard_*.pt' \
    --train-log "$L/m4_stage2.log" > "$L/g2_report.log" 2>&1
sed -n '1,80p' out/eval/g2/report.md 2>/dev/null | tee -a "$L/m4.log"
say "M4 + G2 done"
