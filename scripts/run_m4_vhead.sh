#!/bin/bash
# M4: vhead training (two stages), then the G2 report. Deliberately independent of M3:
# the decoder half learns from the CORPUS's teacher features (t_en/F0/N/audio), not from the text side,
# so a mediocre G1 does not invalidate an M4 run -- that is the point of the decoupled method.
#
#   stage 1: 20,000 steps, spectrogram + fine-STFT + harmonicity + modulation losses (upstream v1.1 recipe)
#   stage 2: 10,000 steps adversarial (--gan --mel-weight 3 --bs 8, logit normalisation of the spec loss)
#
# WARNING for voice swaps: this script hardcodes --tag _zh_en / --init-from checkpoints/vh_zh_en/last.pt,
# so running it for a NEW teacher voice OVERWRITES the delivered v1.0 decoder checkpoints. Use
# scripts/run_v11_chain.sh (namespaced by TAG) instead, or copy the two commands below and change the tag.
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
VOICES=$($PY scripts/voices.py | awk '/^--voices/{print $2}')
ZH_SHARDS=$($PY scripts/voices.py | awk '/zh glob/{print $3}')   # teacher reference for the G2 report
mkdir -p "$L" out/reports
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/m4.log"; }

# The corpus is loaded resident (~9.1 GiB), so M4 needs room. This used to abort on the FIRST
# reading, which risks throwing away the whole night on a transient (a page cache still draining
# after M3 exits). Wait for up to 10 min, and on failure say WHAT is holding the memory.
NEED_GB=${NEED_GB:-14}          # override for a smoke test of the abort path
MEM_TRIES=${MEM_TRIES:-10}      # 10 x 60 s = 10 min of patience
MEM_WAIT=${MEM_WAIT:-60}
free_gb() {  # free + inactive, in GB
  vm_stat | awk '/Pages free/{f=$3} /Pages inactive/{i=$3} END{gsub("\\.","",f); gsub("\\.","",i); \
                          printf "%.0f", (f+i)*16384/1073741824}'
}
for i in $(seq 1 "$MEM_TRIES"); do
  FREE_GB=$(free_gb)
  say "wait ${i}/${MEM_TRIES}: free memory (free+inactive) = ${FREE_GB} GB (need >=${NEED_GB})"
  [ "${FREE_GB:-0}" -ge "$NEED_GB" ] && break
  [ "$i" -lt "$MEM_TRIES" ] && sleep "$MEM_WAIT"
done
if [ "${FREE_GB:-0}" -lt "$NEED_GB" ]; then
  say "ABORT: still only ${FREE_GB} GB (need ${NEED_GB}) after ${MEM_TRIES} checks. Largest memory consumers:"
  ps -Ao rss=,comm= | sort -rn | head -8 | awk '{printf "  %.1f GB  %s\n", $1/1048576, $2}' | tee -a "$L/m4.log"
  say "  (a synthesis job or another trainer is probably still running; re-run this script by hand)"
  exit 1
fi

# Same MPS guard as M3 (see run_m2_m3_chain.sh): on this machine the driver reports ~37 GiB of
# "other allocations", so the default 1.7x cap leaves ~5.4 GiB -- not enough for any step that renders
# audio. 2.0x = 49.9 GiB of total budget; steady-state usage stays around 6-8 GiB.
export PYTORCH_MPS_HIGH_WATERMARK_RATIO=${PYTORCH_MPS_HIGH_WATERMARK_RATIO:-2.0}
say "M4 stage 1/2: 20k steps, bs 16 (MPS watermark ratio=$PYTORCH_MPS_HIGH_WATERMARK_RATIO)"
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
# These used to run without checking a return code, so a failed G2 still printed "M4 + G2 done" and
# the operator saw the *previous* report.md (or nothing). Audit finding H4.
# NB: capture rc first -- inside `if ! cmd; then`, $? is the negated status (always 0), not cmd's.
$PY scripts/make_eval_set.py --text-ckpt checkpoints/text_s+mlp_zh_en/last.pt \
    --dec checkpoints/vh_zh_en_gan/last.pt --n 200 --held-rows 200 --out out/eval/g2 \
    > "$L/g2_make_eval.log" 2>&1
RC=$?; say "G2 eval set exit=$RC"
if [ "$RC" -ne 0 ]; then say "ABORT: G2 make_eval_set failed -- see $L/g2_make_eval.log"; exit 1; fi

say "running G2 metrics"
$PY scripts/eval_report.py --set out/eval/g2 --gate G2 \
    --text-ckpt checkpoints/text_s+mlp_zh_en/last.pt --shards "$ZH_SHARDS" \
    --train-log "$L/m4_stage2.log" > "$L/g2_report.log" 2>&1
RC=$?; say "G2 metrics exit=$RC"
if [ "$RC" -ne 0 ]; then say "ABORT: G2 eval_report failed -- see $L/g2_report.log"; exit 1; fi
if [ ! -f out/eval/g2/report.md ]; then
  say "ABORT: G2 report.md missing although eval_report exited 0"; exit 1
fi
sed -n '1,80p' out/eval/g2/report.md | tee -a "$L/m4.log"
if grep -qE "^\*\*G2: PASS" out/eval/g2/report.md; then say "M4 + G2 done (G2 PASS)"; else
  say "M4 + G2 done, but G2 FAILED -- see out/eval/g2/report.md"; exit 1; fi
