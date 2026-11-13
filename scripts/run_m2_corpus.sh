#!/bin/bash
# M2: synthesize the 24k-sentence distillation corpus (zh 12k / en 8k / cs 4k).
#
# 4 processes x 2 torch threads was measured best on this 10-core M1 Pro:
#   1 proc = 4.4x realtime, 3 procs = 8.4x aggregate, 4 procs = 11.0x, 8 procs = 8.3x.
# Processes are balanced by *audio duration*, not sentence count, because the English sentences in
# this corpus are much longer (mean 115 phonemes vs 85 for zh):
#   P1 zh[0:6000] (10.7 h audio)   P2 zh[6000:12000] (10.7 h)
#   P3 en[0:5300] (10.9 h)         P4 en[5300:8000] (5.5 h) then cs[0:4000] (4.7 h)
# Expected wall time ~3.7 h: 42.4 h of audio at 11x aggregate.
#
# Each process writes to its own data/teacher_raw/<bucket>_<voice>__<part>/ because shard indices
# are local to a run; scripts/merge_teacher_shards.py then assembles data/teacher/<bucket>_<voice>/
# with contiguous indices. Resumable: a shard that already exists (with a matching fingerprint +
# range in its .meta.json) is skipped, so re-running this script continues where it stopped.
#
# usage:
#   scripts/run_m2_corpus.sh              # synthesize
#   scripts/run_m2_corpus.sh --dry-run    # G2P + split + OOV + length stats only
# monitor: tail -f .tmp/logs/m2_*.log ; cat .tmp/logs/m2_status.txt
set -u
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
G=scripts/gen_teacher_multi.py
RAW=data/teacher_raw
# the Mandarin voice and its style row come from data/config_zh.json, so this runner can never build a
# corpus whose dir name disagrees with the trainers' --voices order (AGENTS.md #7)
ZV=$($PY -c "import sys;sys.path.insert(0,'scripts');import voices;print(voices.voice_for_lang('zh'))")
ZR=$($PY -c "import sys;sys.path.insert(0,'scripts');import voices;print(voices.voices().index(voices.voice_for_lang('zh')))")
EXTRA=""; [ "${1:-}" = "--dry-run" ] && EXTRA="--dry-run"

mkdir -p "$RAW" .tmp/logs
: > .tmp/logs/m2_status.txt
echo "start $(date '+%F %T')"

( $PY $G --bucket zh --sents data/sents/zh.json --out "$RAW/zh_${ZV}__p0" --voice "$ZV" --voice-row "$ZR" \
      --offset 0 --limit 6000 --shard 500 --threads 2 $EXTRA > .tmp/logs/m2_zh_p0.log 2>&1
  echo "exit=$? zh_p0" >> .tmp/logs/m2_status.txt ) &

( $PY $G --bucket zh --sents data/sents/zh.json --out "$RAW/zh_${ZV}__p1" --voice "$ZV" --voice-row "$ZR" \
      --offset 6000 --limit 6000 --shard 500 --threads 2 $EXTRA > .tmp/logs/m2_zh_p1.log 2>&1
  echo "exit=$? zh_p1" >> .tmp/logs/m2_status.txt ) &

( $PY $G --bucket en --sents data/sents/en.json --out "$RAW/en_af_heart__p0" \
      --offset 0 --limit 5300 --shard 500 --threads 2 $EXTRA > .tmp/logs/m2_en_p0.log 2>&1
  echo "exit=$? en_p0" >> .tmp/logs/m2_status.txt ) &

( $PY $G --bucket en --sents data/sents/en.json --out "$RAW/en_af_heart__p1" \
      --offset 5300 --limit 2700 --shard 500 --threads 2 $EXTRA > .tmp/logs/m2_en_p1.log 2>&1
  echo "exit=$? en_p1" >> .tmp/logs/m2_status.txt
  $PY $G --bucket cs --sents data/sents/cs.json --out "$RAW/cs_${ZV}__p0" --voice "$ZV" --voice-row "$ZR" \
      --shard 500 --threads 2 $EXTRA > .tmp/logs/m2_cs.log 2>&1
  echo "exit=$? cs" >> .tmp/logs/m2_status.txt ) &

wait
echo "done $(date '+%F %T')"
cat .tmp/logs/m2_status.txt
