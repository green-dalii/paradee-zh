#!/bin/bash
# Release acceptance for an exported artifact: everything a shipped model must prove, in one command.
#
# This is deliberately separate from run_m6_export.sh (which produces the artifact) because these
# checks are also what you want to run after ANY change: a new decoder, a new quantisation, a config
# tweak. Each check prints PASS/FAIL and the script exits non-zero if any of them fails.
#
#   bash scripts/verify_artifact.sh                                   # default int8 artifact
#   ONNX=models/smoke_m6/paradee_int8.onnx bash scripts/verify_artifact.sh
#
# Checks (and why each one exists):
#   1. size            <= 9 MB            the on-device budget
#   2. G4 golden       golden_check.py    20 sentences x 2 voices: G2P identity, levels, per-voice audio
#   3. G4 G2P parity   g2p_consistency.py training-time KPipeline vs deployment runtime, char by char
#   4. Chinese CER     asr_zh_cer.py      does the artifact actually SAY the words (golden zh sentences)
#   5. UTMOS           utmos_score.py     naturalness on the same sentences (relative to the teacher only)
#   6. RTF             inline             1 thread >= 25x (paper Table 2 anchor: their model is 25.0x)
#                                       and 2 threads >= 40x (the device target; 1 thread cannot hold 40x
#                                       on this machine and does not hold it for the paper's model either)
#
# NOTE on measurement conditions: the RTF number is only meaningful on an IDLE machine. Earlier
# measurements taken while a trainer was running read 25-39x and are not comparable (AGENTS section 8).
set -u
cd "$(dirname "$0")/.."
export HF_HUB_OFFLINE=1
PY=vendor/paradee/training/.venv/bin/python
AI=~/miniconda3/envs/ai/bin/python
# Default MUST point at the current deliverable. This line used to default to models/paradee_zh_en/
# (v1.0), so running release acceptance with no arguments silently verified the OLD model and printed
# 6/6 PASS -- the "defaults are contracts" defect of AGENTS 6.2, found 2026-11-17 by the product-lever
# scout. Bump this line in the same commit that freezes a new baseline; never leave it on an old version.
ONNX=${ONNX:-models/paradee_zh_en_v1.2.1/paradee_int8.onnx}
CFG=${CFG:-data/config_zh.json}
L=.tmp/logs
OUT=${OUT:-out/accept}
mkdir -p "$L" "$OUT"
FAILS=0
say() { echo "[$(date '+%F %T')] $*" | tee -a "$L/verify_artifact.log"; }
chk() { if [ "$1" -eq 0 ]; then say "  PASS  $2"; else say "  FAIL  $2"; FAILS=$((FAILS + 1)); fi; }

[ -f "$ONNX" ] || { say "ABORT: no artifact at $ONNX (default points at the current deliverable; pass ONNX= for anything else)"; exit 1; }
say "verifying $ONNX"
say "  sha256 $(shasum -a 256 "$ONNX" | cut -c1-16) ... ($(stat -f%z "$ONNX" 2>/dev/null || stat -c%s "$ONNX") B) -- compare with baseline/*_manifest.json"

# 1) size gate --------------------------------------------------------------------------------------
SZ=$($PY -c "import os;print(f'{os.path.getsize(\"$ONNX\")/1e6:.2f}')")
say "  1/6 size = ${SZ} MB (gate 9.0)"
$PY -c "import sys; sys.exit(0 if $SZ <= 9.0 else 1)"; chk $? "size ${SZ} MB <= 9 MB"

# 2) G4 golden -------------------------------------------------------------------------------------
$PY scripts/golden_check.py --onnx "$ONNX" --config "$CFG" --out "$OUT/golden" > "$L/verify_golden.log" 2>&1
chk $? "G4 golden ($(grep -c 'phon' "$L/verify_golden.log" 2>/dev/null || echo 0) lines)"
grep -E "GOLDEN CHECK" "$L/verify_golden.log" | tail -1 | sed 's/^/         /'

# 3) G4 end-side G2P consistency -------------------------------------------------------------------
$PY scripts/g2p_consistency.py --config "$CFG" --json-out out/reports/g4_g2p.json \
  > "$L/verify_g2p.log" 2>&1
chk $? "G4 end-side G2P consistency"
grep -E "^  (zh|en|cs): identical" "$L/verify_g2p.log" | sed 's/^/         /'

# 4) Chinese intelligibility: synthesize the golden zh sentences THROUGH THE ARTIFACT, then ASR them.
#    This is the check that a nice UTMOS cannot fake -- it asks "are the right words being said".
$PY - "$ONNX" "$CFG" "$OUT" <<'PYEOF' > "$L/verify_synth.log" 2>&1
import json, os, sys
sys.path.insert(0, "scripts")
import soundfile as sf, cn2an
from paradee_zh import ParadeeZhEn
onnx, cfg, out = sys.argv[1], sys.argv[2], sys.argv[3]
tts = ParadeeZhEn(onnx, cfg)
# 6 zh + 2 cs, NOT "the first 8 of zh+cs": the golden file lists all zh sentences before the cs ones,
# so a plain [:8] silently took 8 zh sentences and the gate's claim "8 sentences including code-switch"
# was false (found by the 2026-11-14 doc audit; the number 0.96% was zh-only).
_all = [s for s in json.load(open("scripts/golden_zh_en.json", encoding="utf-8"))["sentences"]
        if s["id"].startswith(("zh_", "cs_"))]
_zh = [s for s in _all if s["id"].startswith("zh_")][:6]
_cs = [s for s in _all if s["id"].startswith("cs_")][:2]
gold = _zh + _cs
assert len(gold) == 8, f"golden pick got {len(gold)}: {[g['id'] for g in gold]}"
d = os.path.join(out, "wavs"); os.makedirs(d, exist_ok=True)
rows = []
for s in gold:
    voice = tts.resolve_voice(s["voice"])
    wav = tts(s["text"], voice=voice)
    p = os.path.abspath(os.path.join(d, s["id"] + ".wav"))
    sf.write(p, wav, 24000)
    # invariant #12: cn2an for the Mandarin path only (the English G2P reads digits itself)
    lang_ok = tts.voice_lang(voice).startswith("zh")
    rows.append(dict(wav=p, ref=s["text"],
                     ref_norm=cn2an.transform(s["text"], "an2cn") if lang_ok else s["text"], group="zh"))
with open(os.path.join(out, "manifest.jsonl"), "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"synthesized {len(rows)} sentences through the artifact")
PYEOF
chk $? "synthesized golden sentences through the artifact"
$AI scripts/asr_zh_cer.py --manifest "$OUT/manifest.jsonl" --out "$OUT/cer.json" --group-key group \
  > "$L/verify_cer.log" 2>&1
RC=$?
CER=$($PY -c "import json;print(f'{json.load(open(\"$OUT/cer.json\"))[\"summary\"][\"zh\"][\"cer_mean\"]*100:.2f}')" 2>/dev/null || echo NaN)
say "  Chinese CER on golden sentences = ${CER}% (gate: report it, compare against the teacher)"
[ "$RC" -eq 0 ]; chk $? "Chinese CER measurable (${CER}%)"

# 5) UTMOS -----------------------------------------------------------------------------------------
$PY scripts/utmos_score.py --manifest "$OUT/manifest.jsonl" --out "$OUT/utmos.json" \
  > "$L/verify_utmos.log" 2>&1
chk $? "UTMOS scored"
grep -E "mos " "$L/verify_utmos.log" | head -8 | sed 's/^/         /'

# 6) RTF --------------------------------------------------------------------------------------------
# NB: not a pipe into tee -- `cmd | tee` makes $? report tee's status, which would turn this gate into
# an always-PASS (exactly the silent-pass class this project keeps finding). Capture the status instead.
RTF_MIN_1T=${RTF_MIN_1T:-25}; RTF_MIN_T2=${RTF_MIN_T2:-40}
$PY - "$ONNX" "$CFG" "$RTF_MIN_1T" "$RTF_MIN_T2" > "$L/verify_rtf.log" 2>&1 <<'PYEOF'
import sys, time
sys.path.insert(0, "scripts")
from paradee_zh import ParadeeZhEn
cases = [("zh", "会议定在下周三下午三点，地点是十二楼的会议室。", "zh"),
         ("en", "The weather was terrible, so we stayed inside and finished the report.", "en"),
         ("cs", "这个 PR 我下午再 review 一下，merge 之前记得把 debug 日志删掉。", "zh")]


def bench(threads):
    tts = ParadeeZhEn(sys.argv[1], sys.argv[2], threads=threads)
    worst = 99.0
    for name, text, voice in cases:
        tts(text, voice=voice)
        n, total = 5, 0.0
        for _ in range(n):
            a = time.perf_counter(); wav = tts(text, voice=voice); total += time.perf_counter() - a
        dur, wall = len(wav) / 24000.0, total / n
        rtf = dur / wall; worst = min(worst, rtf)
        print(f"  threads={threads} {name:3s}: {dur:5.2f} s audio in {wall*1000:6.1f} ms -> {rtf:5.1f}x RTF")
    return worst


min1, min2 = float(sys.argv[3]), float(sys.argv[4])
w1, w2 = bench(1), bench(2)
ok1, ok2 = w1 >= min1, w2 >= min2
print(f"  worst 1 thread = {w1:.1f}x (gate >= {min1:.0f}x, paper anchor) {'PASS' if ok1 else 'FAIL'}")
print(f"  worst 2 threads = {w2:.1f}x (gate >= {min2:.0f}x, device target) {'PASS' if ok2 else 'FAIL'}")
print("  IDLE machine only: a loaded machine reads low and the number is a lower bound.")
sys.exit(0 if (ok1 and ok2) else 1)
PYEOF
RTF_RC=$?
tee -a "$L/verify_artifact.log" < "$L/verify_rtf.log"
chk "$RTF_RC" "RTF 1 thread >= ${RTF_MIN_1T}x and 2 threads >= ${RTF_MIN_T2}x (idle machine only)"

say "=============================================="
if [ "$FAILS" -eq 0 ]; then say "ACCEPTANCE: PASS ($ONNX)"; exit 0; fi
say "ACCEPTANCE: $FAILS check(s) FAILED ($ONNX)"
exit 1
