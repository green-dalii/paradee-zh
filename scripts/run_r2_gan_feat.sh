#!/bin/bash
# R2 — short GAN fine-tune of the decoder on the features the text side actually produces.
#
# Why R2 exists (R1 result, 2026-11-14 15:48): feeding the TEACHER's own features to our decoder
# drops DTW from 1.0748 to 0.8670 (-19.3%; raw log-mel L1 2.5676 -> 0.8696, -66%). Pre-registered
# band 0.80-0.95 therefore says "decoder is mid" -> train, do not just measure. See
# reference/research/optimization-plan.md §4 R1/R2.
#
# How R2 differs from the rejected stage 3 (2026-11-14 12:50, DTW 1.0748 -> 1.1284):
#   stage 3 = 6000 steps of PURE SPECTRAL loss from the GAN checkpoint. That trains the GAN texture
#   back out (UTMOS(en) 4.369 -> 3.513). R2 keeps the adversarial loss ON, runs 1500 steps only, and
#   starts from the frozen v1.0 decoder. So it tests "adapt to student features" without unlearning
#   the GAN texture.
#
# PRE-REGISTERED ACCEPTANCE RULES (written before the run; all four must pass)
#   1. DTW improves by >= 3% vs v1.0 baseline (1.0748 -> <= 1.0426)
#   2. UTMOS(en) >= 4.20
#   3. no CER bucket worse than baseline by more than 0.5 pp
#   4. speaker-similarity ratio >= 1.00 in every bucket
#   Anything else -> REJECT, v1.0 stays the deliverable (baseline/README.md rule).
#
# usage:
#   bash scripts/run_r2_gan_feat.sh                 # 1500 steps + G2 report + verdict (~2 h)
#   STEPS=300 bash scripts/run_r2_gan_feat.sh       # budget probe
#   SKIP_TRAIN=1 bash scripts/run_r2_gan_feat.sh    # re-run only the eval + verdict
#   KEEP=1 ...                                      # resume an interrupted run instead of restarting
set -u
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1
export PYTORCH_MPS_HIGH_WATERMARK_RATIO=${PYTORCH_MPS_HIGH_WATERMARK_RATIO:-2.0}
PY=vendor/paradee/training/.venv/bin/python
L=.tmp/logs
STEPS=${STEPS:-1500}
BS=${BS:-8}
LR=${LR:-1.5e-4}
SRC=${SRC:-checkpoints/baseline_v1.0/decoder.pt}
FEAT=${FEAT:-checkpoints/text_s+mlp_zh_en/last.pt}
TAG=${TAG:-_zh_en_r2}
CKPT="checkpoints/vh$TAG/last.pt"
SET=${SET:-out/eval/g2_r2}
BASE=${BASE:-out/eval/g3}
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/r2_driver.log"; }

[ -f "$SRC" ] || { say "ABORT: $SRC missing"; exit 1; }
[ -f "$FEAT" ] || { say "ABORT: $FEAT missing (the text side must be trained)"; exit 1; }

if [ "${SKIP_TRAIN:-0}" != "1" ]; then
  # a stale run dir would be RESUMED (resume wins over --init-from) and silently continue an older
  # budget -- the same double-underscore bug that made stage 3 resume at step 1050 (AGENTS §8.6-6).
  if [ -d "checkpoints/vh$TAG" ] && [ "${KEEP:-0}" != "1" ]; then
    say "removing stale checkpoints/vh$TAG (KEEP=1 to resume instead)"
    rm -rf "checkpoints/vh$TAG"
  fi
  # no other heavy process may run: a second MPS job triggers OOM/SIGKILL (AGENTS §8.3)
  BUSY=$(ps aux | grep -E "train_(vhead|text)|make_eval_set|eval_report" | grep -v grep | wc -l | tr -d ' ')
  [ "$BUSY" != "0" ] && { say "ABORT: $BUSY heavy process(es) already running (check ps)"; exit 1; }

  VOICES=$($PY scripts/voices.py | awk '/^--voices/{print $2}')
  say "R2: $STEPS GAN steps at bs $BS lr $LR, head <- $SRC, features <- $FEAT, tag vh$TAG"
  say "measured 3.16 s/step for GAN on this M1 Pro -> ~$((STEPS * 316 / 100 / 60)) min"
  $PY scripts/train_vhead.py --head v2 --dim 160 --blocks 4 --fine-stft \
      --harm-weight 2 --mod-weight 5 --voices "$VOICES" --gan --gan-weight 1 --fm-weight 2 \
      --mel-weight 3 --bs "$BS" --lr "$LR" \
      --init-from "$SRC" --steps "$STEPS" --shards 999 \
      --feat-ckpt "$FEAT" \
      --data-glob 'data/teacher/*/shard_*.pt' --eval-every 500 --eval-rows 8 \
      --assert-style-grads --device mps --tag "$TAG" > "$L/r2_gan.log" 2>&1
  RC=$?
  say "train exit=$RC"
  grep -E "^EVAL |^FEATSTAT|STYLE_GRAD_ASSERT" "$L/r2_gan.log" | tail -10 | tee -a "$L/r2_driver.log"
  [ "$RC" -ne 0 ] && { say "ABORT: R2 training failed -- see $L/r2_gan.log"; exit 1; }
fi
[ -f "$CKPT" ] || { say "ABORT: $CKPT missing"; exit 1; }

say "G2 evaluation of the R2 decoder -> $SET"
DEC="$CKPT" SET="$SET" TRAINLOG=.tmp/logs/r2_gan.log bash scripts/run_g2_report.sh
[ -f "$SET/report.json" ] || { say "ABORT: no report.json in $SET"; exit 1; }

say "PRE-REGISTERED RULES vs $BASE"
# NOTE: `$PY - ... | tee` masks python's exit status (a pipe returns the LAST command's status), so the
# 2026-11-14 17:32 run crashed inside this block and still printed "verdict exit=0". Tee to the log and
# keep the python status.
$PY - "$BASE" "$SET" > "$L/r2_verdict.txt" 2>&1 <<'PY'
RC_VERDICT=$?
cat "$L/r2_verdict.txt" | tee -a "$L/r2_driver.log"
import json, sys
base = json.load(open(f"{sys.argv[1]}/report.json"))
new = json.load(open(f"{sys.argv[2]}/report.json"))
b_dtw, n_dtw = base["dtw"]["dtw_l1"], new["dtw"]["dtw_l1"]
rules = []
# rule 0 (fail-closed): the run must have actually measured 600 utterances and reported no errors
rules.append(("rule0 all_ok is False is allowed, but sample size must be 600 and no errors",
              new.get("verdict", {}).get("sample_size", {}).get("value") == 600
              and not new.get("errors")))
rules.append((f"rule1 DTW improves >=3% ({b_dtw:.4f} -> {n_dtw:.4f})", n_dtw <= b_dtw * 0.97))
en = new["utmos_student"]["en"]["mos_mean"]
rules.append((f"rule2 UTMOS(en) >= 4.20 (now {en:.3f})", en >= 4.20))
cer = {}
for b in ("zh", "en", "cs"):
    bb = base["cer_student"][b]["cer_mean"]
    nn = new["cer_student"][b]["cer_mean"]
    cer[b] = (bb, nn)
    rules.append((f"rule3 CER[{b}] worse <=0.5pp ({bb:.4f} -> {nn:.4f})", nn <= bb + 0.005))
ratio = {b: new["spk"][b]["ratio"] for b in ("zh", "en", "cs")}
rules.append((f"rule4 speaker ratio >=1.00 in every bucket "
              f"({', '.join(f'{k}={v:.3f}' for k, v in ratio.items())})",
              all(v >= 1.00 for v in ratio.values())))
print()
print(f"{'rule':72s} result")
for name, ok in rules:
    print(f"{name:72s} {'PASS' if ok else 'FAIL'}")
ok_all = all(ok for _, ok in rules)
print()
print("VERDICT: " + ("ACCEPT -- export with run_m6_export.sh" if ok_all else
                     "REJECT -- v1.0 stays the deliverable (baseline/README.md)"))
json.dump({"base": b_dtw, "new": n_dtw, "rules": [{"rule": n, "ok": o} for n, o in rules],
           "accept": ok_all}, open("out/reports/r2_verdict.json", "w"), indent=1)
sys.exit(0 if ok_all else 1)
PY
RC=$?
say "verdict exit=$RC (0=ACCEPT, 1=REJECT)"
say "delta table: $PY scripts/compare_reports.py --a $BASE --b $SET"
say "listening pack: out/listen/$(basename "$SET")"
exit "$RC"
