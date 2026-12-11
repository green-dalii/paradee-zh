"""Where does the realtime factor actually go? Thread sweep + per-operator profile, in one run.

Why this exists: the delivery gate asks for >= 40x single-thread and we measure 36x. Before either
changing the gate or rewriting the head, three questions have to be answered with numbers:

  1. how much of the wall time is G2P and how much is the graph?
  2. does more than one thread help (an on-device target usually gets 2 cores, not 1)?
  3. which operators dominate -- is there a 2x sitting in the graph, or is it irreducible?

The first two are cheap to measure; the third needs onnxruntime's own profiler, which is why this is
a script and not a shell one-liner.

CONDITION: RTF is only meaningful when nothing else is running (see silent-pass-audit: the same code
read 36x idle and 25-29x with a training job alongside). The script refuses to start while another
python is training, and `--force` exists only for deliberate A/B of that effect.

usage (repo root):
  vendor/paradee/training/.venv/bin/python scripts/rtf_bench.py
  ... scripts/rtf_bench.py --threads 1,2,4 --reps 5 --json out/reports/rtf.json
  ... scripts/rtf_bench.py --profile          # also write the operator table
"""
import argparse, json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

SR = 24000
CASES = [("zh", "会议定在下周三下午三点，地点是十二楼的会议室。", "zh"),
         ("en", "The weather was terrible, so we stayed inside and finished the report.", "en"),
         ("cs", "这个 PR 我下午再 review 一下，merge 之前记得把 debug 日志删掉。", "zh")]


BUSY_PATTERNS = ("train_vhead.py", "train_text.py", "gen_teacher", "run_m2_corpus")


def busy_processes():
    """(hits, error): other heavy runs make every RTF number here meaningless.

    `ps` output is NOT guaranteed to be valid UTF-8 (one process arg with a stray byte killed the first
    version of this check via UnicodeDecodeError -- caught by a bare `except`, so the guard silently
    returned "machine is idle" and the run proceeded). Decode with errors="replace", and on any failure
    return an error so the caller can fail closed instead of pretending it looked.
    """
    try:
        out = subprocess.run(["ps", "-Ao", "pid=,comm=,args="], capture_output=True,
                             encoding="utf-8", errors="replace", timeout=15).stdout
    except Exception as e:                       # noqa: BLE001 - reported, never swallowed
        return [], f"could not run ps: {e!r}"
    mine, hits = os.getpid(), []
    for line in out.splitlines():
        if any(p in line for p in BUSY_PATTERNS):
            pid = line.split(None, 1)[0]
            if pid.isdigit() and int(pid) != mine and "rtf_bench.py" not in line:
                hits.append(line.strip()[:120])
    return hits, None


def timeit(tts, text, voice, reps):
    tts(text, voice=voice)                      # warm up (lazy G2P import, ORT allocation)
    walls = []
    for _ in range(reps):
        a = time.perf_counter()
        wav = tts(text, voice=voice)
        walls.append(time.perf_counter() - a)
    walls.sort()
    return len(wav) / SR, walls[len(walls) // 2], min(walls)


def g2p_split(tts, reps):
    """Phonemisation alone, so the graph's share is not guessed."""
    texts = [t for _, t, _ in CASES]
    tts.g2p(tts.voices[1])                      # warm up misaki/jieba
    walls = []
    for _ in range(reps):
        a = time.perf_counter()
        for t in texts:
            tts.phonemize(t, voice=tts.voices[1])
        walls.append((time.perf_counter() - a) / len(texts))
    walls.sort()
    return walls[len(walls) // 2]


def profile_ops(onnx, config, threads, top=18):
    """Exclusive-time per operator from onnxruntime's profiling JSON."""
    import numpy as np
    import onnxruntime as ort
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    from paradee_zh import ParadeeZhEn, excitation_noise
    dump = os.path.join(ROOT, ".tmp", "ort_profile")
    os.makedirs(dump, exist_ok=True)
    for f in os.listdir(dump):
        os.remove(os.path.join(dump, f))
    tts = ParadeeZhEn(onnx, config, threads=threads)      # used for G2P + vocab only
    cfg = json.load(open(config, encoding="utf-8"))
    so2 = ort.SessionOptions()
    so2.intra_op_num_threads = threads
    so2.inter_op_num_threads = 1
    so2.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    so2.enable_profiling = True
    so2.profile_file_prefix = os.path.join(dump, "p")
    sess = ort.InferenceSession(onnx, so2, providers=["CPUExecutionProvider"])
    in_names = {i.name for i in sess.get_inputs()}
    names = [o.name for o in sess.get_outputs()]
    voices = cfg.get("voices", [])
    for name, text, voice in CASES:
        tts(text, voice=voice)                  # warm the G2P path through the original instance
        ps = tts.phonemize(text, voice)[0]        # (ps, tokens); identical G2P as the tuned session
        ids = [0] + [cfg["vocab"][c] for c in ps] + [0]
        vname = tts.resolve_voice(voice)
        vrow = voices.index(vname) if vname in voices else 0
        feed = {"input_ids": np.array([ids], np.int64),
                "speed": np.array([1.0], np.float32)}
        if "voice" in in_names:
            feed["voice"] = np.array([vrow], np.int64)
        if "noise" in in_names:
            feed["noise"] = excitation_noise(ps, vrow, 1.0, len(ids))
        sess.run(names, feed)
    path = sess.end_profiling()
    events = json.load(open(path))
    by_op = {}
    for ev in events:
        if ev.get("cat") != "Node" and "op_name" not in ev:
            continue
        op = ev.get("args", {}).get("op_name") or ev.get("name", "").split("_")[0]
        by_op[op] = by_op.get(op, 0.0) + float(ev.get("dur", 0))
    total = sum(by_op.values()) or 1.0
    rows = sorted(by_op.items(), key=lambda kv: -kv[1])[:top]
    return [dict(op=k, ms=round(v / 1000.0, 3), share=round(v / total, 4)) for k, v in rows], total / 1000.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--onnx", default="models/paradee_zh_en_v1.2.1/paradee_int8.onnx")
    ap.add_argument("--config", default="data/config_zh.json")
    ap.add_argument("--threads", default="1,2,4")
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--json", default="out/reports/rtf.json")
    ap.add_argument("--profile", action="store_true", help="also write the per-operator table")
    ap.add_argument("--force", action="store_true", help="measure even with a training job running (A/B only)")
    A = ap.parse_args()
    busy, err = busy_processes()
    if (busy or err) and not A.force:
        print("REFUSING: cannot certify an idle machine, so the numbers below would not be the gate's:")
        for b in busy:
            print("   running:", b)
        if err:
            print("   check failed:", err)
        print("wait for it to finish, or pass --force on purpose (see silent-pass-audit on idle-machine RTF)")
        return 2
    if err and A.force:
        print(f"WARN: idle check failed ({err}); proceeding because --force was given")
    from paradee_zh import ParadeeZhEn
    res = dict(onnx=A.onnx, busy=busy, busy_check_error=err, threads={}, g2p_ms=None, profile=None)
    print(f"# RTF: {A.onnx}   reps={A.reps}   (median of reps, includes G2P)")
    for th in [int(x) for x in A.threads.split(",") if x.strip()]:
        tts = ParadeeZhEn(A.onnx, A.config, threads=th)
        rows = []
        for name, text, voice in CASES:
            dur, mid, best = timeit(tts, text, voice, A.reps)
            rows.append(dict(case=name, audio_s=round(dur, 2), ms=round(mid * 1000, 1), rtf=round(dur / mid, 1),
                             best_rtf=round(dur / best, 1)))
        worst = min(r["rtf"] for r in rows)
        res["threads"][th] = dict(rows=rows, worst_rtf=worst)
        print(f"  threads={th}: " + "  ".join(f"{r['case']}={r['rtf']:.1f}x" for r in rows)
              + f"   worst={worst:.1f}x")
        if th == 1:
            res["g2p_ms"] = round(g2p_split(tts, A.reps) * 1000, 1)
            print(f"  G2P alone (per sentence, no graph): {res['g2p_ms']} ms")
    if A.profile:
        ops, tot = profile_ops(A.onnx, A.config, 1)
        res["profile"] = dict(total_ms=round(tot, 1), ops=ops)
        print(f"\n# operator profile (single thread, {tot:.1f} ms of node time across {len(CASES)} runs)")
        for o in ops:
            print(f"  {o['ms']:8.3f} ms  {o['share']:6.1%}  {o['op']}")
    os.makedirs(os.path.dirname(A.json) or ".", exist_ok=True)
    json.dump(res, open(A.json, "w"), indent=1, ensure_ascii=False)
    print("\nwrote", A.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
