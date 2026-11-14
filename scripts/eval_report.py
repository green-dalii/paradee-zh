"""Run every G1/G3 metric over an eval set built by scripts/make_eval_set.py and emit one report
with explicit gate verdicts.

Inputs: out/eval/<gate>/manifest.jsonl  (from make_eval_set.py)
Outputs: out/eval/<gate>/report.json  +  report.md  (tables + PASS/FAIL per gate)

Metrics and the interpreter each needs (this is why it shells out instead of importing):
  CER (Paraformer-zh)     conda `ai` env     student AND teacher, so the comparison is relative
  UTMOS22 (ONNX)          training venv      student AND teacher (Chinese is only comparable relative)
  CAM++ speaker sim       conda `ai` env     student vs its own teacher reference + self-sim baseline
  Whisper code-switch     conda `ai` env     cs bucket only: CER + English word recall
  tone (F0 contour)       training venv      student text side vs teacher F0 over the same alignment
  DTW log-mel             training venv      in-process via common.compare (the G1/G2 DTW gate)

Gates (plan sections 3/12; thresholds are the ones written into ROADMAP):
  G1  dur_mae <= 15 ms (train_text prints it), dtw <= 0.60, both style rows learn
  G2  dtw <= 0.40, English UTMOS >= 4.2 (relative to teacher)
  G3  zh CER <= 8%, tone error <= 3%, English WER/CER <= teacher + 2 pp,
      cs: student recall >= teacher recall - 0.05 and CER <= teacher CER + 2 pp

usage:
  python scripts/eval_report.py --set out/eval/g3 --gate G3 [--text-ckpt ...] [--shards GLOB]
  (an omitted --shards derives the teacher-shard glob per bucket from data/config_zh.json)
"""
import argparse, json, os, subprocess, sys, warnings
warnings.filterwarnings("ignore")
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "vendor/paradee/training/scripts"))
import voices as voicecfg   # teacher-shard globs follow data/config_zh.json (AGENTS.md #7)
AI = os.path.expanduser("~/miniconda3/envs/ai/bin/python")
PY = os.path.join(ROOT, "vendor/paradee/training/.venv/bin/python")

# DTW anchors from the Paradee paper (same `common.compare` metric, reference/Paradee-*.pdf.md):
#   teacher text side 0.12 (floor) | their student s+MLP 0.91 | their full student 0.81
# The G1/G2 thresholds below were set in the feasibility doc BEFORE we had data and are stricter than
# what the reference implementation itself achieves, so a DTW-only FAIL here should be read as
# "recalibrate the threshold", not "the model is broken". See reference/research/silent-pass-audit.md
# section 12 for the proposed calibrated values (G1 0.75 / G2 0.65) and the recommended reading order.
GATES = {
    "G1": dict(dtw_max=0.60, dur_mae_ms_max=15.0),
    "G2": dict(dtw_max=0.40, utmos_en_min=4.2),
    "G3": dict(cer_zh_max=0.08, tone_err_max=0.03, wer_slack=0.02, recall_slack=0.05),
    "G4": dict(size_mb_max=9.0, rtf_min=40.0),
}


REUSE = False   # set from --reuse inside main(); maybe_run is module level so it cannot read A


def maybe_run(cmd, out_json, log):
    """--reuse: a report-writer change must not cost another 25 minutes of ASR/UTMOS."""
    if REUSE and os.path.exists(out_json):
        print(f"reuse {os.path.relpath(out_json, ROOT)}")
        return 0
    return run(cmd, log)


def run(cmd, log):
    with open(log, "w") as f:
        p = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=ROOT)
    return p.returncode


def load(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return None


def write_manifest(rows, path):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return path


def dtw_compare(manifest):
    """Teacher-vs-student log-mel DTW, the timing-insensitive quality number used by the paper."""
    from common import compare
    import soundfile as sf
    refs, outs = [], []
    for m in manifest:
        r, _ = sf.read(m["teacher_wav"], dtype="float32")
        o, _ = sf.read(m["student_wav"], dtype="float32")
        import torch
        refs.append(torch.from_numpy(r)); outs.append(torch.from_numpy(o))
    raw, dtw, ld = compare(refs, outs)
    return dict(raw_l1=round(raw, 4), dtw_l1=round(dtw, 4), dur_delta_ms=round(ld, 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True)
    ap.add_argument("--gate", default="G3", choices=list(GATES))
    ap.add_argument("--text-ckpt", default="")
    ap.add_argument("--shards", default="",
                    help="teacher-shard glob for the tone metric (an int COUNT in the trainers: same name, "
                         "different meaning). Empty -> derive per bucket from data/config_zh.json. "
                         "Use {bucket} as a placeholder to pass one template for several buckets.")
    ap.add_argument("--buckets-tone", default="zh")
    ap.add_argument("--tone-new-semantics", action="store_true",
                    help="use tone_check.py's corrected syllable window and gate on tone_error_rate_decisive "
                         "(teacher |slope|>0.02) instead of the legacy tone_error_rate. Off by default so "
                         "historic reports stay comparable; see .tmp/reports/tone_diagnosis.md for why the "
                         "legacy number mixes 'no direction to agree with' into the errors.")
    ap.add_argument("--skip", default="", help="comma list: whisper,tone,spk,utmos,cer,dtw")
    ap.add_argument("--reuse", action="store_true",
                    help="reuse the per-metric JSONs already in --set instead of re-running the scorers "
                         "(use after a report-writer fix: the metrics are unchanged, only the verdict/text is)")
    ap.add_argument("--train-log", default="", help="training stdout log; its last EVAL gives dur_mae_ms and its "
                                                  "STYLE_GRAD_SUMMARY gives the per-voice gradient proof")
    A = ap.parse_args()
    global REUSE
    REUSE = A.reuse
    skip = {x for x in A.skip.split(",") if x}
    out = os.path.join(ROOT, A.set)
    manifest = [json.loads(l) for l in open(os.path.join(out, "manifest.jsonl"), encoding="utf-8")]
    by_bucket = {}
    for m in manifest:
        by_bucket.setdefault(m["bucket"], []).append(m)
    logdir = os.path.join(out, "logs")
    os.makedirs(logdir, exist_ok=True)
    rep = {}

    # ---- CER: student and teacher, per bucket
    if "cer" not in skip:
        for who, key in (("student", "student_wav"), ("teacher", "teacher_wav")):
            man = write_manifest([dict(wav=m[key], ref=m["ref"], ref_norm=m["ref_norm"], group=m["bucket"])
                                  for m in manifest], os.path.join(out, f"cer_{who}.jsonl"))
            maybe_run([AI, "scripts/asr_zh_cer.py", "--manifest", man, "--out",
                      os.path.join(out, f"cer_{who}.json"), "--group-key", "group"],
                 os.path.join(out, f"cer_{who}.json"), os.path.join(logdir, f"cer_{who}.log"))
            rep[f"cer_{who}"] = (load(os.path.join(out, f"cer_{who}.json")) or {}).get("summary")

    # ---- UTMOS: student and teacher
    if "utmos" not in skip:
        for who, key in (("student", "student_wav"), ("teacher", "teacher_wav")):
            man = write_manifest([dict(wav=m[key], group=m["bucket"]) for m in manifest],
                                 os.path.join(out, f"utmos_{who}.jsonl"))
            maybe_run([PY, "scripts/utmos_score.py", "--manifest", man, "--out",
                      os.path.join(out, f"utmos_{who}.json"), "--group-key", "group"],
                 os.path.join(out, f"utmos_{who}.json"), os.path.join(logdir, f"utmos_{who}.log"))
            rep[f"utmos_{who}"] = (load(os.path.join(out, f"utmos_{who}.json")) or {}).get("summary")

    # ---- speaker similarity (student vs its own teacher) + self-similarity baseline
    if "spk" not in skip:
        man = write_manifest([dict(wav=m["student_wav"], ref_wav=m["teacher_wav"], group=m["bucket"])
                              for m in manifest], os.path.join(out, "spk.jsonl"))
        maybe_run([AI, "scripts/spk_sim.py", "--manifest", man, "--out", os.path.join(out, "spk.json")],
                 os.path.join(out, "spk.json"), os.path.join(logdir, "spk.log"))
        rep["spk"] = (load(os.path.join(out, "spk.json")) or {}).get("summary")

    # ---- code-switch: Whisper CER + English word recall (cs bucket only)
    if "whisper" not in skip and by_bucket.get("cs"):
        man = write_manifest([dict(wav=m["student_wav"], ref=m["ref"], ref_norm=m["ref_norm"], group="cs")
                              for m in by_bucket["cs"]], os.path.join(out, "cs_student.jsonl"))
        maybe_run([AI, "scripts/whisper_cs.py", "--manifest", man, "--out", os.path.join(out, "cs_student.json")],
                 os.path.join(out, "cs_student.json"), os.path.join(logdir, "cs_student.log"))
        rep["cs_student"] = (load(os.path.join(out, "cs_student.json")) or {}).get("summary")
        man = write_manifest([dict(wav=m["teacher_wav"], ref=m["ref"], ref_norm=m["ref_norm"], group="cs")
                              for m in by_bucket["cs"]], os.path.join(out, "cs_teacher.jsonl"))
        maybe_run([AI, "scripts/whisper_cs.py", "--manifest", man, "--out", os.path.join(out, "cs_teacher.json")],
                 os.path.join(out, "cs_teacher.json"), os.path.join(logdir, "cs_teacher.log"))
        rep["cs_teacher"] = (load(os.path.join(out, "cs_teacher.json")) or {}).get("summary")

    # ---- tone: F0 contour agreement (needs the text checkpoint + the corpus shards)
    # A failed tone_check used to be invisible: run()'s return code was discarded, the JSON never
    # appeared, the metric became None and the G3 verdict simply omitted it -- a report could print
    # PASS with no tone measurement at all. Now a failure is recorded and fails the gate.
    if "tone" not in skip and A.text_ckpt:
        for b in [x for x in A.buckets_tone.split(",") if x]:
            glob_b = (A.shards.replace("{bucket}", b) if A.shards
                      else voicecfg.bucket_glob(b))
            cmd = [PY, "scripts/tone_check.py", "--bucket", b, "--text-ckpt", A.text_ckpt,
                   "--shards", glob_b, "--out", os.path.join(out, f"tone_{b}.json")]
            if A.tone_new_semantics:
                cmd.insert(-2, "--new-semantics")
            rc = maybe_run(cmd, os.path.join(out, f"tone_{b}.json"), os.path.join(logdir, f"tone_{b}.log"))
            rep[f"tone_{b}"] = (load(os.path.join(out, f"tone_{b}.json")) or {}).get("summary")
            if rc != 0 or not rep[f"tone_{b}"]:
                rep.setdefault("errors", []).append(
                    dict(metric=f"tone_{b}", exit=rc, shards=glob_b,
                         hint=f"see {logdir}/tone_{b}.log"))
                print(f"WARN: tone_{b} FAILED (exit={rc}, shards={glob_b}); see "
                      f"{os.path.relpath(os.path.join(logdir, f'tone_{b}.log'), ROOT)}")

    # ---- DTW
    if "dtw" not in skip:
        rep["dtw"] = dtw_compare(manifest)

    # ---- trainer-side evidence: dur error and the per-voice gradient proof live in the training log
    if A.train_log:
        tl = os.path.join(ROOT, A.train_log)
        if os.path.exists(tl):
            ev = sgs = None
            for line in open(tl, encoding="utf-8", errors="ignore"):
                if line.startswith("EVAL "):
                    try: ev = json.loads(line[5:])
                    except Exception: pass
                elif line.startswith("STYLE_GRAD_SUMMARY "):
                    try: sgs = json.loads(line[18:])
                    except Exception: pass
            if ev:
                rep["trainer_last_eval"] = ev
            if sgs:
                rep["style_grad_summary"] = sgs

    # ---- gate verdicts
    G = GATES[A.gate]
    verdict = {}
    tev = rep.get("trainer_last_eval") or {}
    if A.gate == "G1" and tev:
        dms = tev.get("dur_mae_ms")
        if dms is None and tev.get("dur_mae_frames") is not None:
            dms = tev["dur_mae_frames"] * 25.0        # one frame = 600 samples @24 kHz = 25 ms
        if dms is not None:
            verdict["dur_mae_ms"] = dict(value=round(float(dms), 2), max=G["dur_mae_ms_max"],
                                         ok=float(dms) <= G["dur_mae_ms_max"])
    sgs = rep.get("style_grad_summary") or {}
    if A.gate in ("G1", "G2") and sgs:
        rows = sgs.get("row_norms") or {}
        ok = bool(rows) and all(v > 0 for v in rows.values()) and sgs.get("distinct", False)
        verdict["style_rows_learning"] = dict(value=rows, threshold="every row >0 and distinct", ok=ok)
    if A.gate in ("G1", "G2") and "dtw" in rep:
        verdict["dtw_le"] = dict(value=rep["dtw"]["dtw_l1"], max=G.get("dtw_max"),
                                 ok=rep["dtw"]["dtw_l1"] <= G.get("dtw_max", 9e9))
    if A.gate == "G2":
        # GATES["G2"]["utmos_en_min"] had no consumer: G2 could only fail on G1-style criteria,
        # never on its own naturalness target, so "G2: PASS" was possible with UTMOS far below 4.2.
        u = (rep.get("utmos_student") or {}).get("en")
        verdict["utmos_en"] = dict(value=(u or {}).get("mos_mean"), max=G["utmos_en_min"],
                                   ok=bool(u) and (u.get("mos_mean") or 0) >= G["utmos_en_min"],
                                   note="" if u else "MISSING: no en UTMOS rows in the eval set")
    if A.gate == "G3":
        for b in ("zh",):
            s = (rep.get("cer_student") or {}).get(b); t = (rep.get("cer_teacher") or {}).get(b)
            if s:
                verdict[f"cer_{b}"] = dict(student=s["cer_mean"], teacher=(t or {}).get("cer_mean"),
                                           max=G["cer_zh_max"],
                                           ok=s["cer_mean"] <= G["cer_zh_max"] and
                                              s["cer_mean"] <= (t or {}).get("cer_mean", 0) + G["wer_slack"])
        tone = (rep.get("tone_zh") or {})
        if tone:
            if A.tone_new_semantics and tone.get("tone_error_rate_decisive") is not None:
                verdict["tone_zh"] = dict(value=tone["tone_error_rate_decisive"], max=G["tone_err_max"],
                                          ok=tone["tone_error_rate_decisive"] <= G["tone_err_max"],
                                          note=f"decisive semantics (n={tone.get('n_decisive')}); "
                                               f"all={tone.get('tone_error_rate_all')} "
                                               f"claim={tone.get('tone_error_rate_claim')} "
                                               f"no_claim={tone.get('no_claim')}")
            else:
                verdict["tone_zh"] = dict(value=tone["tone_error_rate"], max=G["tone_err_max"],
                                          ok=tone["tone_error_rate"] <= G["tone_err_max"])
        s = (rep.get("cs_student") or {}).get("cs"); t = (rep.get("cs_teacher") or {}).get("cs")
        if s:
            base = (t or {}).get("latin_recall_mean", 0)
            verdict["cs_recall"] = dict(student=s.get("latin_recall_mean"), teacher=base,
                                        ok=(s.get("latin_recall_mean") or 0) >= base - G["recall_slack"])
            verdict["cs_cer"] = dict(student=s["cer_mean"], teacher=(t or {}).get("cer_mean"),
                                     ok=s["cer_mean"] <= ((t or {}).get("cer_mean", 0) + G["wer_slack"]))
    # a gate that measured nothing must never look like a gate that passed.
    # G1: the trainer log is truncated at the start of every run, and a killed M3 may never print an
    # EVAL line at all -- and even when it does, dur_mae_ms can be absent. Cover both cases here rather
    # than inline, so "field missing" and "log missing" fail the same way.
    if A.gate == "G1" and "dur_mae_ms" not in verdict:
        verdict["dur_mae_ms"] = dict(value=None, max=G["dur_mae_ms_max"], ok=False,
                                     note="MISSING: no dur_mae_ms in --train-log (M3 died or wrote nowhere)")
    if A.gate == "G3":
        for b in [x for x in A.buckets_tone.split(",") if x]:
            if f"tone_{b}" not in verdict:
                verdict[f"tone_{b}"] = dict(value=None, max=G["tone_err_max"], ok=False,
                                            note="MISSING: tone metric was not produced (see errors)")
    # Q3 from the audit: nothing gated the sample size, so a 9-utterance set could print a confident
    # PASS. Metrics over a handful of sentences are not evidence; require a floor for the gated runs.
    MIN_N = 50
    if A.gate in ("G2", "G3"):
        verdict["sample_size"] = dict(value=len(manifest), min=MIN_N, ok=len(manifest) >= MIN_N,
                                      note="" if len(manifest) >= MIN_N else
                                      f"only {len(manifest)} utterances: too few to gate on")
    rep["gate"] = A.gate
    rep["verdict"] = verdict
    ok_all = (all(v["ok"] for v in verdict.values()) if verdict else None)
    if rep.get("errors"):
        ok_all = False
    rep["all_ok"] = ok_all
    json.dump(rep, open(os.path.join(out, "report.json"), "w"), indent=1, ensure_ascii=False)

    # ---- markdown
    lines = [f"# {A.gate} report", "", f"eval set: `{A.set}` — {len(manifest)} utterances "
             f"({', '.join(f'{b}:{len(v)}' for b, v in sorted(by_bucket.items()))})", ""]
    if rep.get("dtw"):
        ours = rep["dtw"]["dtw_l1"]
        # Reference anchors from the Paradee paper (same common.compare metric). Printing them here
        # keeps a DTW-only FAIL from being misread: the G1/G2 thresholds were set before we had data
        # and are stricter than what the reference implementation itself achieves
        # (reference/research/silent-pass-audit.md section 12).
        lines += ["| metric | value | reference (Paradee paper, same metric) |", "|---|---|---|",
                  f"| DTW log-mel L1 | **{ours}** | teacher floor 0.12 · their student s+MLP 0.91 · "
                  f"their full student 0.81 |",
                  f"| raw log-mel L1 | {rep['dtw']['raw_l1']} | — |",
                  f"| duration delta | {rep['dtw']['dur_delta_ms']} ms | — |", ""]
    for name in ("cer_student", "cer_teacher"):
        if rep.get(name):
            lines += [f"**{name}**", "", "| bucket | n | CER mean | median | p90 |", "|---|---|---|---|---|"]
            for b, d in sorted(rep[name].items()):
                lines.append(f"| {b} | {d['n']} | {d['cer_mean']*100:.2f}% | {d['cer_median']*100:.2f}% | "
                             f"{d['cer_p90']*100:.2f}% |")
            lines.append("")
    for name in ("utmos_student", "utmos_teacher"):
        if rep.get(name):
            lines += [f"**{name}**", "", "| bucket | n | MOS mean | min | max |", "|---|---|---|---|---|"]
            for b, d in sorted(rep[name].items()):
                lines.append(f"| {b} | {d['n']} | {d['mos_mean']} | {d['mos_min']} | {d['mos_max']} |")
            lines.append("")
    if rep.get("spk"):
        lines += ["**speaker similarity**", "", "| bucket | n | self_sim (baseline) | vs teacher | ratio |",
                  "|---|---|---|---|---|"]
        for b, d in sorted(rep["spk"].items()):
            lines.append(f"| {b} | {d['n']} | {d.get('self_sim_mean')} | {d.get('vs_ref_mean')} | {d.get('ratio')} |")
        lines.append("")
    if rep.get("cs_student") and rep.get("cs_teacher"):
        lines += ["**code-switch (cs bucket)**", "", "| | CER | English word recall | full-recall rows |",
                  "|---|---|---|---|",
                  f"| student | {rep['cs_student']['cs']['cer_mean']*100:.2f}% | "
                  f"{rep['cs_student']['cs'].get('latin_recall_mean')} | "
                  f"{rep['cs_student']['cs'].get('latin_recall_full')}/{rep['cs_student']['cs'].get('latin_rows')} |",
                  f"| teacher | {rep['cs_teacher']['cs']['cer_mean']*100:.2f}% | "
                  f"{rep['cs_teacher']['cs'].get('latin_recall_mean')} | "
                  f"{rep['cs_teacher']['cs'].get('latin_recall_full')}/{rep['cs_teacher']['cs'].get('latin_rows')} |",
                  ""]
    for b in ("zh", "cs"):
        if rep.get(f"tone_{b}"):
            t = rep[f"tone_{b}"]
            nsyl = t.get("syllables", t.get("n_syl"))
            sagree = t.get("slope_agree")
            extra = ""
            if t.get("tone_error_rate_decisive") is not None:
                extra = (f" · **decisive {t['tone_error_rate_decisive']:.3f}** "
                         f"(n={t.get('n_decisive')}, teacher |slope|>{t.get('decisive_slope')}) · "
                         f"claim {t.get('tone_error_rate_claim')} · no_claim {t.get('no_claim')}")
            lines += [f"**tone ({b})**: syllables {nsyl}, slope agreement "
                      f"{'n/a' if sagree is None else f'{sagree:.3f}'}, "
                      f"tone error {t['tone_error_rate']:.3f}, contour r {t.get('contour_r_mean')}, "
                      f"rms {t.get('rms_st')} st{extra}", ""]
    if rep.get("trainer_last_eval"):
        tev = rep["trainer_last_eval"]
        lines += ["**trainer-side**", "", "| step | dur_mae_ms | dtw_l1 (train eval) | l_dur | l_f0 | l_n | l_asr |",
                  "|---|---|---|---|---|---|---|",
                  f"| {tev.get('step')} | {tev.get('dur_mae_ms')} | {tev.get('dtw_l1')} | {tev.get('l_dur')} | "
                  f"{tev.get('l_f0')} | {tev.get('l_n')} | {tev.get('l_asr')} |", ""]
    if rep.get("style_grad_summary"):
        sg = rep["style_grad_summary"]
        lines += [f"**style gradients** (cumulative used_steps {sg.get('used_steps')}): "
                  + ", ".join(f"{k} {v:.4f}" for k, v in (sg.get("row_norms") or {}).items()), ""]
    lines += ["## gate verdict", "", "| check | value | threshold | result |", "|---|---|---|---|"]
    for k, v in verdict.items():
        thr = {kk: vv for kk, vv in v.items() if kk not in ("value", "student", "teacher", "ok")}
        val = v.get("value", v.get("student"))
        lines.append(f"| {k} | {val} | {thr} | {'PASS' if v['ok'] else 'FAIL'} |")
    lines += ["", f"**{A.gate}: {'PASS' if rep['all_ok'] else 'FAIL'}**"]
    open(os.path.join(out, "report.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nwrote {A.set}/report.json and report.md")


if __name__ == "__main__":
    main()
