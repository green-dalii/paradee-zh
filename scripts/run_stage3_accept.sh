#!/bin/bash
# Stage-3 acceptance in one command: did training the head on the text side's OWN features actually
# make the complete student better? Accept or reject by a table, not by one number.
#
# Why this exists: the stage-3 hypothesis is narrow and falsifiable --
#   "the G2 free-running DTW (1.0748) is worse than the text-side DTW (0.8315) because the head only
#    ever saw teacher features. Fit it to the features it will actually be given, and the gap closes."
# The test therefore has to hold everything else fixed: same 600 held-out sentences, same text side,
# same G2 metric stack -- only the decoder checkpoint changes. That is exactly `SET=out/eval/g2_sf`.
#
# ACCEPTANCE RULES (written before the numbers arrive; all four must hold)
#   1. DTW improves by at least 3% relative          -- the thing stage 3 targets
#   2. UTMOS(en) does not fall below 4.20            -- the shipping gate that already passes
#   3. no CER bucket regresses by more than 0.5 pp   -- intelligibility is not traded away silently
#   4. tone error does not get worse by more than 0.5 pp
# Anything else (a big UTMOS rise, a cs win) is a bonus, never a reason to accept a DTW regression.
#
# usage:
#   bash scripts/run_stage3_accept.sh                  # RTF -> G2 -> compare -> verdict (+ export on accept)
#   SKIP_RTF=1 bash scripts/run_stage3_accept.sh       # RTF needs an IDLE machine; skip if in a hurry
#   EXPORT=0 bash scripts/run_stage3_accept.sh         # verdict only, no export
set -u
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1
export PYTORCH_MPS_HIGH_WATERMARK_RATIO=${PYTORCH_MPS_HIGH_WATERMARK_RATIO:-2.0}
PY=vendor/paradee/training/.venv/bin/python
L=.tmp/logs
TEXT=checkpoints/text_s+mlp_zh_en/last.pt
DEC=${DEC:-checkpoints/vh_zh_en_sf/last.pt}
BASE=${BASE:-out/eval/g2}          # the stage-1/2 decoder's report (the "before")
SET=${SET:-out/eval/g2_sf}         # the stage-3 decoder's report (the "after")
STEPS=${STEPS:-6000}
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/stage3_accept.log"; }

for f in "$TEXT" "$DEC"; do [ -f "$f" ] || { say "ABORT: missing $f"; exit 1; }; done
# a checkpoint at the wrong step would mean the run was resumed or killed early: check, don't assume
GOT=$($PY -c "import torch;print(int(torch.load('$DEC',map_location='cpu').get('step',-1)))" 2>/dev/null || echo -1)
say "stage-3 checkpoint step=$GOT (expected $STEPS), decoder=$DEC"
[ "$GOT" -ne "$STEPS" ] && say "WARN: step is not $STEPS -- if that is intentional (short run), the numbers still compare, but say so in the report"

if [ "${SKIP_RTF:-0}" != "1" ]; then
  say "step 0/3 RTF on an idle machine (the delivery gate; rtf_bench refuses while a training job runs)"
  $PY scripts/rtf_bench.py --threads 1,2,4 --json out/reports/rtf.json > "$L/stage3_rtf.log" 2>&1
  RC=$?; say "rtf_bench exit=$RC (2 = refused because the machine was not provably idle)"
  grep -E "^  threads=|^  G2P|REFUSING" "$L/stage3_rtf.log" | tee -a "$L/stage3_accept.log"
fi

say "step 1/3 G2 re-evaluation of the stage-3 decoder -> $SET"
SET="$SET" DEC="$DEC" TRAINLOG="$L/m4_stage3.log" N=${N:-200} bash scripts/run_g2_report.sh \
  > "$L/stage3_g2.log" 2>&1
RC=$?; say "G2 exit=$RC"
[ "$RC" -ne 0 ] && [ ! -f "$SET/report.json" ] && { say "ABORT: no report.json -- see $L/stage3_g2.log"; exit 1; }

say "step 2/3 before/after table"
$PY scripts/compare_reports.py --a "$BASE" --b "$SET" \
    --label-a "stage1/2 decoder (teacher features)" --label-b "stage3 decoder (student features)" \
    --json out/reports/stage3_delta.json > "$L/stage3_delta.log" 2>&1
RC=$?; say "compare exit=$RC"
sed -n '1,40p' "$L/stage3_delta.log" | tee -a "$L/stage3_accept.log"

say "step 3/3 acceptance rules"
$PY - "$BASE" "$SET" <<'PYEOF' | tee -a "$L/stage3_accept.log"
import json, sys
base, after = (json.load(open(p + "/report.json")) for p in sys.argv[1:3])
def g(d, *ks):
    for k in ks:
        if not isinstance(d, dict) or k not in d: return None
        d = d[k]
    return d if isinstance(d, (int, float)) else None
dtw_a, dtw_b = g(base, "dtw", "dtw_l1"), g(after, "dtw", "dtw_l1")
u_b = g(after, "utmos_student", "en", "mos_mean")
rules = []
rules.append(("DTW improves >= 3% relative", dtw_a is not None and dtw_b is not None and (dtw_b - dtw_a) / dtw_a <= -0.03,
              f"{dtw_a} -> {dtw_b}" + ("" if dtw_a is None or dtw_b is None else f" ({(dtw_b-dtw_a)/dtw_a:+.1%})")))
rules.append(("UTMOS(en) >= 4.20", u_b is not None and u_b >= 4.20, f"{u_b}"))
worst = None
for b in ("zh", "cs", "en"):
    a0, a1 = g(base, "cer_student", b, "cer_mean"), g(after, "cer_student", b, "cer_mean")
    if a0 is None or a1 is None: continue
    if worst is None or (a1 - a0) > worst[1]: worst = (b, a1 - a0, a0, a1)
if worst: rules.append(("no CER bucket worse by > 0.5 pp", worst[1] <= 0.005,
                        f"worst {worst[0]}: {worst[2]:.4f} -> {worst[3]:.4f} ({worst[1]*100:+.2f} pp)"))
t0, t1 = g(base, "tone_zh", "tone_error_rate"), g(after, "tone_zh", "tone_error_rate")
if t0 is not None and t1 is not None:
    rules.append(("tone error not worse by > 0.5 pp", t1 - t0 <= 0.005, f"{t0:.4f} -> {t1:.4f} ({(t1-t0)*100:+.2f} pp)"))
ok = all(r[1] for r in rules)
for name, passed, detail in rules:
    print(f"  [{'PASS' if passed else 'FAIL'}] {name:38s} {detail}")
print(f"STAGE3_ACCEPT: {'PASS' if ok else 'FAIL'}")
sys.exit(0 if ok else 1)
PYEOF
VRC=${PIPESTATUS[0]}

if [ "$VRC" -ne 0 ]; then
  say "STAGE3 verdict: REJECT -- the existing shipped artifact (stage1/2 decoder) stays the deliverable."
  say "Read .tmp/logs/stage3_delta.log. A DTW win with a UTMOS loss is not an acceptance; see the rules block."
  exit 1
fi
say "STAGE3 verdict: ACCEPT"
if [ "${EXPORT:-1}" = "1" ]; then
  say "exporting the accepted decoder (G4 size / golden / G2P / RTF gates still have to pass)"
  DEC="$DEC" bash scripts/run_m6_export.sh > "$L/stage3_export.log" 2>&1
  RC=$?; say "export exit=$RC"; grep -E "PASS|FAIL|MB" "$L/stage3_export.log" | tail -12 | tee -a "$L/stage3_accept.log"
  [ "$RC" -ne 0 ] && { say "ABORT: export/verification failed -- see $L/stage3_export.log"; exit 1; }
fi
say "stage 3 done: read out/eval/g2_sf/report.md + out/reports/stage3_delta.json"
