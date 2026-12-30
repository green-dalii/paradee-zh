#!/bin/bash
# M2 for a chosen Mandarin voice: re-synthesize the zh and cs buckets, then wait for the English bucket
# (which is voice-independent and may already be running) and announce completion.
#
#   bash scripts/run_m2_voice.sh zf_002
#
# Writes the same .tmp/logs/m2_driver.log "done" line and m2_status.txt exit lines that
# scripts/run_m2_m3_chain.sh polls, so the downstream merge -> G0b -> M3 chain works unchanged.
# CONTRACT: m2_driver.log must contain a line that STARTS with "done " (the chain greps "^done ").
set -u
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
V=${1:?usage: run_m2_voice.sh <zh-voice>}
L=.tmp/logs
mkdir -p "$L" data/teacher_raw
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/m2_voice.log"; }

# the config's row 1 must be this voice, or gen_teacher_multi refuses to start (AGENTS #7)
ROW1=$($PY -c "import json;print(json.load(open('data/config_zh.json'))['voices'][1])")
if [ "$ROW1" != "$V" ]; then
  say "ABORT: data/config_zh.json voices[1] is $ROW1, not $V. Run: $PY scripts/make_configs.py --zh-voice $V"
  exit 1
fi
say "voice=$V ; starting zh p0/p1 (6000 each) + cs (4000)"
: > "$L/m2_status.txt"; echo "start $(date '+%F %T') voice=$V" > "$L/m2_driver.log"

( $PY scripts/gen_teacher_multi.py --bucket zh --sents data/sents/zh.json --out "data/teacher_raw/zh_${V}__p0" \
      --voice "$V" --voice-row 1 --offset 0 --limit 6000 --shard 500 --threads 2 > "$L/m2_zh_p0.log" 2>&1
  echo "exit=$? zh_p0" >> "$L/m2_status.txt" ) &

( $PY scripts/gen_teacher_multi.py --bucket zh --sents data/sents/zh.json --out "data/teacher_raw/zh_${V}__p1" \
      --voice "$V" --voice-row 1 --offset 6000 --limit 6000 --shard 500 --threads 2 > "$L/m2_zh_p1.log" 2>&1
  echo "exit=$? zh_p1" >> "$L/m2_status.txt" ) &

( $PY scripts/gen_teacher_multi.py --bucket cs --sents data/sents/cs.json --out "data/teacher_raw/cs_${V}__p0" \
      --voice "$V" --voice-row 1 --shard 500 --threads 2 > "$L/m2_cs.log" 2>&1
  echo "exit=$? cs" >> "$L/m2_status.txt" ) &

# the en bucket is voice-independent: if a separate run is still writing it (p0 has 11 shards), wait for it.
say "waiting for the English bucket to reach 11+6 shards (it may already be done)"
for _ in $(seq 1 240); do
  n0=$(ls data/teacher_raw/en_af_heart__p0/*.pt 2>/dev/null | wc -l | tr -d ' ')
  n1=$(ls data/teacher_raw/en_af_heart__p1/*.pt 2>/dev/null | wc -l | tr -d ' ')
  if [ "$n0" -ge 11 ] && [ "$n1" -ge 6 ]; then say "english bucket complete ($n0+$n1 shards)"; break; fi
  sleep 60
done
wait
say "zh+cs synth finished"
# NB: the exit summary must end with a newline. It used to be appended with `tr '\n' ' '` and no
# terminator, so `echo "done ..."` landed on the SAME line ("exit=0 cs ... done 2026-...") and the
# chain's `grep -q "^done "` never matched -- the whole night would have waited 12 h and then aborted.
grep -E "^exit=" "$L/m2_status.txt" | tr '\n' ' ' >> "$L/m2_driver.log"
echo >> "$L/m2_driver.log"                 # <- keeps "done" at the start of its own line
echo "done $(date '+%F %T')" >> "$L/m2_driver.log"
cat "$L/m2_driver.log"
