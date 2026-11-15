#!/bin/bash
# v1.1 chain: rebuild the Mandarin corpus for ONE new voice and retrain both halves with the EXACT v1.0
# recipe. One command, unattended, every stage fail-fast with its own log and exit line.
#
#   ALLOW_CONFIG_SWITCH=1 bash scripts/run_v11_chain.sh                # default V=zf_023, TAG=_zh_en_zf023
#   SKIP_CORPUS=1 bash scripts/run_v11_chain.sh                        # corpus already merged and gated
#   SKIP_SYNTH=1  bash scripts/run_v11_chain.sh                        # shards already synthesized
#   WAIT_FOR_SYNTH=1 SKIP_SYNTH=1 bash scripts/run_v11_chain.sh         # ...and still being written:
#                                                                     wait for the generators first
#                                                                     (e.g. ahead of time, overlapping
#                                                                      another training run: .tmp/bench/v2/synth_zf023.sh)
#
# Why not reuse run_m4_vhead.sh: that script hardcodes --tag _zh_en and --init-from
# checkpoints/vh_zh_en/last.pt, i.e. it would OVERWRITE the delivered v1.0 decoder checkpoints. Everything
# here is namespaced by TAG, so checkpoints/vh_zh_en{,_gan} and text_s+mlp_zh_en stay byte-identical.
#
# The recipe (unchanged from v1.0, see run_m2_m3_chain.sh:59 and run_m4_vhead.sh:53):
#   M2  zh 12000 + cs 4000 re-synthesised (en bucket is voice-independent and NOT redone)   ~1.8 h CPU
#   M3  text half, 8000 steps, bs 32, hot-start v1.3, probe+style-grad asserts              ~5.3 h MPS
#   M4a decoder stage 1, 20000 steps, bs 16, spectral only                                  ~1.8 h MPS
#   M4b decoder stage 2,  3000 steps, bs 8, --gan --mel-weight 3                            ~2.6 h MPS
#   G3  eval set + report, 200 utterances/bucket                                            ~1 h
#
# Guards (each one exists because the failure it catches already happened once):
#   * refuses to start while another trainer is alive (two MPS trainers = OOM, and a 3-voice experiment
#     config would otherwise be trained against a 2-row config)
#   * refuses unless voices[1] == $V (AGENTS #7: the row must match the voice, silently not)
#   * config switch needs ALLOW_CONFIG_SWITCH=1 (data/config_zh.json is shared state)
#   * every stage checks BOTH the exit code and the checkpoint's step ("exited 0" once meant "nothing to do")
set -u
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1
export PYTORCH_MPS_HIGH_WATERMARK_RATIO=${PYTORCH_MPS_HIGH_WATERMARK_RATIO:-2.0}
PY=vendor/paradee/training/.venv/bin/python
L=.tmp/logs
V=${V:-zf_023}
TAG=${TAG:-_zh_en_zf023}
STEPS_TEXT=${STEPS_TEXT:-8000}
STEPS_S1=${STEPS_S1:-20000}
STEPS_S2=${STEPS_S2:-3000}
SKIP_CORPUS=${SKIP_CORPUS:-0}
FORCE=${FORCE:-0}
mkdir -p "$L" out/reports
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/v11_chain.log"; }
die() { say "ABORT: $*"; echo "exit=1 $(date '+%F %T') stage=$STAGE msg=$*" > "$L/v11_status.txt"; exit 1; }
STAGE=init
echo "start $(date '+%F %T') voice=$V tag=$TAG" > "$L/v11_status.txt"
say "v1.1 chain: V=$V TAG=$TAG SKIP_CORPUS=$SKIP_CORPUS"

# keep the machine awake for the whole night (no-op if caffeinate is unavailable)
if command -v caffeinate >/dev/null 2>&1; then caffeinate -dimsu -w $$ & CAFFE_PID=$!; fi

# ---- guard: nobody else is training -------------------------------------------------------------
if [ "$FORCE" != "1" ]; then
  BUSY=$(pgrep -fl "train_vhead.py|train_text.py" | grep -v " pgrep" || true)
  if [ -n "$BUSY" ]; then
    say "trainers currently alive:"; echo "$BUSY" | sed 's/^/  /' | tee -a "$L/v11_chain.log"
    die "another trainer is running (wait for it, or FORCE=1 if you really mean to run two)"
  fi
fi

# ---- stage 0: config ---------------------------------------------------------------------------
STAGE=config
if [ "$SKIP_CORPUS" = "1" ]; then
  ROW1=$($PY -c "import json;print(json.load(open('data/config_zh.json'))['voices'][1])")
  [ "$ROW1" = "$V" ] || die "SKIP_CORPUS=1 but data/config_zh.json voices[1]=$ROW1, not $V"
  say "config already switched: voices[1]=$V"
else
  [ "${ALLOW_CONFIG_SWITCH:-0}" = "1" ] || die "refusing to overwrite data/config_zh.json; re-run with ALLOW_CONFIG_SWITCH=1"
  $PY scripts/make_configs.py --zh-voice "$V" >> "$L/v11_chain.log" 2>&1 || die "make_configs failed"
  ROW1=$($PY -c "import json;print(json.load(open('data/config_zh.json'))['voices'][1])")
  [ "$ROW1" = "$V" ] || die "make_configs left voices[1]=$ROW1 (want $V)"
  say "config: $($PY scripts/voices.py | awk '/^--voices/{print $2}')"
  # The shards embed the config they were synthesized with; training resolves rows from this file, so a
  # byte difference (even just the note) would be a "different run/config" at load time.
  if [ -f data/config_v11.json ]; then
    cmp -s data/config_zh.json data/config_v11.json \
      && say "config is byte-identical to data/config_v11.json (the store-config the shards carry)" \
      || die "data/config_zh.json differs from data/config_v11.json -- shards would embed another config"
  fi
  $PY scripts/check_teacher.py >> "$L/v11_chain.log" 2>&1 || die "check_teacher failed (teacher repo/voice/lang vs config)"
  $PY scripts/voices.py --selftest >> "$L/v11_chain.log" 2>&1 || die "voices.py --selftest failed"
fi

# ---- stage 1: corpus (zh + cs re-synthesised; en reused) ---------------------------------------
STAGE=corpus
if [ "$SKIP_CORPUS" = "1" ]; then
  say "corpus: SKIPPED (SKIP_CORPUS=1)"
else
  if [ "${SKIP_SYNTH:-0}" = "1" ]; then
    say "synthesis: SKIPPED (SKIP_SYNTH=1) -- using the shards already in data/teacher_raw"
    # WAIT_FOR_SYNTH=1: the synthesis may still be running (started ahead of time to overlap another
    # training run). Merging a half-written corpus would silently train on fewer rows, so wait for the
    # generators to exit -- and let G0b (which checks 12000/4000 rows) be the judge of completeness.
    if [ "${WAIT_FOR_SYNTH:-0}" = "1" ]; then
      WAITED=0
      while pgrep -f "gen_teacher_multi.py" >/dev/null 2>&1; do
        [ "$WAITED" -ge 300 ] && die "synthesis still running after 5 h -- refusing to merge"
        [ $((WAITED % 10)) -eq 0 ] && say "waiting for synthesis ($WAITED min): $(pgrep -fc 'gen_teacher_multi.py') generator(s) alive"
        sleep 60; WAITED=$((WAITED + 1))
      done
      say "synthesis finished (waited $WAITED min); shard counts:"
      for d in data/teacher_raw/zh_${V}__* data/teacher_raw/cs_${V}__*; do
        [ -d "$d" ] && say "  $(basename "$d"): $(ls "$d"/shard_*.pt 2>/dev/null | wc -l | tr -d ' ') shards"
      done
    fi
    ls data/teacher_raw/*_${V}__*/shard_*.pt >/dev/null 2>&1 \
      || die "SKIP_SYNTH=1 but data/teacher_raw/{zh,cs}_${V}__*/ has no shards"
  else
    bash scripts/run_m2_voice.sh "$V" || die "run_m2_voice.sh failed (see $L/m2_*.log)"
    grep -q "^done " "$L/m2_driver.log" || die "m2_driver.log has no 'done ' line (contract)"
  fi
  $PY scripts/merge_teacher_shards.py --raw data/teacher_raw --out data/teacher >> "$L/v11_chain.log" 2>&1 \
    || die "merge_teacher_shards failed"
  # Gate the three buckets SEPARATELY: data/teacher now also holds the old zf_002 corpora, and a single
  # glob would either double-count zh rows or drown the row check in "extra voice" warnings.
  $PY scripts/corpus_gate.py --glob "data/teacher/zh_$V/shard_*.pt" --expect "zh=12000" \
      --out out/reports/g0b_v11_zh.json >> "$L/v11_chain.log" 2>&1 || die "G0b(zh) failed"
  $PY scripts/corpus_gate.py --glob "data/teacher/cs_$V/shard_*.pt" --expect "cs=4000" \
      --out out/reports/g0b_v11_cs.json >> "$L/v11_chain.log" 2>&1 || die "G0b(cs) failed"
  $PY scripts/corpus_gate.py --glob "data/teacher/en_af_heart/shard_*.pt" --expect "en=8000" \
      --out out/reports/g0b_v11_en.json >> "$L/v11_chain.log" 2>&1 || die "G0b(en) failed"
  say "corpus: G0b PASS (zh $V 12000 / cs $V 4000 / en af_heart 8000)"
fi

# ---- stage 2: text half ------------------------------------------------------------------------
STAGE=text
VOICES="$($PY scripts/voices.py | awk '/^--voices/{print $2}')"
say "text half: $STEPS_TEXT steps, bs 32, tag $TAG"
$PY scripts/train_text.py s+mlp --steps "$STEPS_TEXT" --bs 32 \
    --data-glob 'data/teacher/*/shard_*.pt' --ignore-unlisted-corpora --voices "$VOICES" \
    --init-hot hf/paradee13/text_side.pt --probe-voices --assert-style-grads \
    --eval-rows 12 --tag "$TAG" > "$L/v11_m3_train.log" 2>&1 || die "train_text failed (see $L/v11_m3_train.log)"
STEP=$($PY -c "import torch;print(torch.load('checkpoints/text_s+mlp$TAG/last.pt',map_location='cpu',weights_only=False)['step'])")
[ "$STEP" = "$STEPS_TEXT" ] || die "text checkpoint step=$STEP, expected $STEPS_TEXT (resume no-op?)"
grep -E "^STYLE_GRAD " "$L/v11_m3_train.log" | tail -2 | tee -a "$L/v11_chain.log"
say "text half: done at step $STEP"

# ---- stage 3: decoder stage 1 (spectral) -------------------------------------------------------
STAGE=stage1
need_gb() { vm_stat | awk '/Pages free/{f=$3} /Pages inactive/{i=$3} END{gsub("\\.","",f); gsub("\\.","",i); printf "%.0f", (f+i)*16384/1073741824}'; }
FREE=$(need_gb); say "decoder stage 1: free memory ${FREE} GB (need >=14)"
[ "${FREE:-0}" -ge 14 ] || die "only ${FREE} GB free before stage 1 (corpus holds ~9 GB resident)"
say "decoder stage 1: $STEPS_S1 steps, bs 16, tag $TAG"
$PY scripts/train_vhead.py --head v2 --dim 160 --blocks 4 --fine-stft \
    --harm-weight 2 --mod-weight 5 --voices "$VOICES" --ignore-unlisted-corpora \
    --init-hot hf/paradee13/decoder.pt --steps "$STEPS_S1" --bs 16 --shards 999 \
    --data-glob 'data/teacher/*/shard_*.pt' --eval-every 2500 --eval-rows 8 \
    --assert-style-grads --device mps --tag "$TAG" > "$L/v11_m4_stage1.log" 2>&1 \
    || die "train_vhead stage 1 failed (see $L/v11_m4_stage1.log)"
STEP=$($PY -c "import torch;print(torch.load('checkpoints/vh$TAG/last.pt',map_location='cpu',weights_only=False)['step'])")
[ "$STEP" = "$STEPS_S1" ] || die "stage-1 checkpoint step=$STEP, expected $STEPS_S1"
say "decoder stage 1: done at step $STEP"

# ---- stage 4: decoder stage 2 (GAN) ------------------------------------------------------------
STAGE=stage2
SRC="checkpoints/vh$TAG/last.pt" TAG="${TAG}_gan" STEPS="$STEPS_S2" bash scripts/run_m4_stage2.sh \
    || die "run_m4_stage2.sh failed (see $L/m4_stage2.log)"
STEP=$($PY -c "import torch;print(torch.load('checkpoints/vh${TAG}/last.pt',map_location='cpu',weights_only=False)['step'])")
[ "$STEP" = "$STEPS_S2" ] || die "stage-2 checkpoint step=$STEP, expected $STEPS_S2"
say "decoder stage 2: done at step $STEP (checkpoints/vh$TAG/last.pt)"

# ---- stage 5: G3 eval set + report -------------------------------------------------------------
STAGE=eval
ZH_SHARDS=$($PY scripts/voices.py | awk '/zh glob/{print $3}')
say "G3: building the 200/bucket eval set and report"
$PY scripts/make_eval_set.py --text-ckpt "checkpoints/text_s+mlp$TAG/last.pt" \
    --dec "checkpoints/vh$TAG/last.pt" --n 200 --held-rows 200 --out out/eval/g3_v11 \
    > "$L/v11_g3_make.log" 2>&1 || die "make_eval_set failed (see $L/v11_g3_make.log)"
$PY scripts/eval_report.py --set out/eval/g3_v11 --gate G3 \
    --text-ckpt "checkpoints/text_s+mlp$TAG/last.pt" --shards "$ZH_SHARDS" \
    --train-log "$L/v11_m4_stage2.log" > "$L/v11_g3_report.log" 2>&1 \
    || die "eval_report failed (see $L/v11_g3_report.log)"
[ -f out/eval/g3_v11/report.md ] || die "report.md missing although eval_report exited 0"
say "G3 report: out/eval/g3_v11/report.md"
sed -n '1,40p' out/eval/g3_v11/report.md | tee -a "$L/v11_chain.log"

echo "done $(date '+%F %T') voice=$V tag=$TAG dec=checkpoints/vh${TAG}/last.pt" > "$L/v11_status.txt"
say "chain done. next (awake): export to models/cand_v11, A/B vs v1.0, gates, human listen"
[ -n "${CAFFE_PID:-}" ] && kill "$CAFFE_PID" 2>/dev/null
exit 0
