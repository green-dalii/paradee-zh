"""Training dashboard: parse the trainers' stdout logs into loss/eval curves and a self-contained HTML page.

What it reads (no extra instrumentation needed -- the trainers already print all of it):
  `.tmp/logs/m3_train.log`      text-side: "step N loss X dur Y f0 Z n W asr V ... s/step"
  `.tmp/logs/m4_stage1.log`     vhead:     "step N loss X mel Y stft Z [harm] [mod] ..."
  `.tmp/logs/m4_stage2.log`     vhead GAN: same + adv/fm/d
  `EVAL {json}` lines           dtw_l1, dur_mae_ms, utmos, ... (one per eval)
  `STYLE_GRAD {json}` lines     per-voice style gradient norms (风1 evidence)
  `checkpoints/*/log.jsonl`     the same EVAL dicts (kept by the trainers themselves)

Output (out/reports/dashboard/):
  losses.png     per-batch loss (50-step moving average) per run, log y
  components.png loss components (dur / f0 / n / asr, or mel / stft / adv / harm / mod)
  evals.png      DTW + dur_mae_ms (+ UTMOS if present) per run
  style.png      per-voice style gradient norms
  index.html     one page, images inlined as base64 so it opens from anywhere
  summary.json   parsed series + the last value of every metric

usage:
  python scripts/plot_training.py                       # all runs found in .tmp/logs
  python scripts/plot_training.py --watch 300           # regenerate every 5 min (live dashboard)
  python scripts/plot_training.py --log foo=path/to.log
"""
import argparse, base64, glob, io, json, os, re, sys, time
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "out/reports/dashboard")

DEFAULT_RUNS = {
    # placeholder so the page is never empty: the M0 200-step smoke run, labelled as a format reference
    "M0 smoke 200 steps (format reference)": ".tmp/bench/m07_train.log",
    "text_side (M3)": ".tmp/logs/m3_train.log",
    "vhead (M4 stage1)": ".tmp/logs/m4_stage1.log",
    "vhead GAN (M4 stage2)": ".tmp/logs/m4_stage2.log",
}
STEP_RE = re.compile(r"^step (\d+) loss ([-\d.eE+naN]+)(.*)$")
KV = re.compile(r"(\w[\w-]*) ([-\d.eE+naN]+)")
EVAL_RE = re.compile(r"^EVAL (\{.*\})")
SG_RE = re.compile(r"^STYLE_GRAD (\{.*\})")


def fnum(x):
    try:
        v = float(x)
        return v if np.isfinite(v) else np.nan
    except Exception:
        return np.nan


def parse(path):
    """-> dict(steps, loss, comps{name: [(step, v)]}, evals[(step, dict)], style[(step, {row: v})])"""
    d = dict(steps=[], loss=[], comps={}, evals=[], style=[], s_per_step=[])
    if not os.path.exists(path):
        return d
    for line in open(path, encoding="utf-8", errors="ignore"):
        line = line.strip()
        m = EVAL_RE.match(line)
        if m:
            try:
                ev = json.loads(m.group(1))
                d["evals"].append((ev.get("step"), ev))
            except Exception:
                pass
            continue
        m = SG_RE.match(line)
        if m:
            try:
                sg = json.loads(m.group(1)); step = max(d["steps"]) if d["steps"] else 0
                d["style"].append((step, {k: v for k, v in sg.items() if k.startswith("row")}))
            except Exception:
                pass
            continue
        m = STEP_RE.match(line)
        if m:
            step, loss, rest = int(m.group(1)), fnum(m.group(2)), m.group(3)
            d["steps"].append(step); d["loss"].append(loss)
            for k, v in KV.findall(rest):
                if k in ("step",):
                    continue
                d["comps"].setdefault(k, []).append((step, fnum(v)))
            # s/step lives on the SAME line as the loss ("step 50 loss 1.2 ... 2.4s/step"), and this
            # branch used to `continue` past the old standalone regex, so s_per_step was always empty
            # and the dashboard could never show throughput / ETA.
            m2 = re.search(r"([\d.]+)\s*s/step", rest)
            if m2:
                d["s_per_step"].append((step, fnum(m2.group(1))))
            continue
    return d


def smooth(y, k=5):
    y = np.asarray(y, float)
    if len(y) < k:
        return y
    pad = np.convolve(y, np.ones(k) / k, mode="same")
    pad[:k] = y[:k]
    return pad


def to_png(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", nargs="*", default=[], help="name=path overrides")
    ap.add_argument("--watch", type=int, default=0, help="regenerate every N seconds")
    ap.add_argument("--out", default=OUT)
    A = ap.parse_args()

    def once():
        runs = dict(DEFAULT_RUNS)
        for spec in A.log:
            if "=" in spec:
                k, v = spec.split("=", 1); runs[k] = v
        os.makedirs(A.out, exist_ok=True)
        parsed = {k: parse(os.path.join(ROOT, v)) for k, v in runs.items()}
        parsed = {k: v for k, v in parsed.items() if v["steps"]}
        imgs, summary = {}, {"generated": time.strftime("%F %T"), "runs": {}}
        if not parsed:
            html = "<h1>Paradee-zh 训练看板</h1><p>还没有训练日志（等 M3 开始）。</p>"
            open(os.path.join(A.out, "index.html"), "w", encoding="utf-8").write(html)
            print(f"[{time.strftime('%H:%M:%S')}] no training logs yet -> {A.out}/index.html")
            return

        # 1) total loss
        fig, ax = plt.subplots(figsize=(9, 4.2))
        for name, d in parsed.items():
            ax.plot(d["steps"], smooth(d["loss"]), lw=1.4, label=f"{name} (n={len(d['steps'])})")
        ax.set_xlabel("step"); ax.set_ylabel("loss (50-step MA)"); ax.set_yscale("log")
        ax.set_title("training loss"); ax.grid(alpha=.3); ax.legend()
        imgs["losses"] = to_png(fig)

        # 2) loss components -- take the two runs with the most data, not the first two in dict order
        # (that was always the M0 format reference, so during M4 the panel showed the wrong run at all).
        comp_runs = sorted(parsed.items(), key=lambda kv: -len(kv[1]["steps"]))[:2]
        comp_runs.sort(key=lambda kv: kv[0])          # stable left-to-right order for the reader
        fig, axes = plt.subplots(1, 2, figsize=(12, 4))
        for ax, (name, d) in zip(axes, comp_runs):
            for comp, pts in d["comps"].items():
                if comp in ("s/step",) or len(pts) < 2:
                    continue
                ax.plot([p[0] for p in pts], smooth([p[1] for p in pts]), lw=1.2, label=comp)
            ax.set_title(f"loss components — {name}"); ax.set_xlabel("step"); ax.set_yscale("log")
            ax.grid(alpha=.3); ax.legend(fontsize=8)
        imgs["components"] = to_png(fig)

        # 3) eval curves
        keys = ["dtw_l1", "dur_mae_ms", "utmos", "raw_l1", "held_phase"]
        fig, axes = plt.subplots(1, len(keys), figsize=(3.1 * len(keys), 3.4))
        for ax, k in zip(axes, keys):
            any_ = False
            for name, d in parsed.items():
                xs = [(s, ev[k]) for s, ev in d["evals"] if s is not None and k in ev and ev[k] is not None]
                if xs:
                    ax.plot([x[0] for x in xs], [x[1] for x in xs], "o-", ms=3, lw=1.2, label=name); any_ = True
            ax.set_title(k); ax.set_xlabel("step"); ax.grid(alpha=.3)
            if any_: ax.legend(fontsize=6)
            else: ax.text(.5, .5, "n/a", ha="center", transform=ax.transAxes, color="gray")
        imgs["evals"] = to_png(fig)

        # 4) style gradients
        fig, ax = plt.subplots(figsize=(9, 3.4))
        for name, d in parsed.items():
            if not d["style"]:
                continue
            rows = sorted({r for _, s in d["style"] for r in s})
            for r in rows:
                xs = [(st, s[r]) for st, s in d["style"] if r in s]
                ax.plot([x[0] for x in xs], [x[1] for x in xs], "o-", ms=3, lw=1.1, label=f"{name} {r}")
        ax.set_yscale("log"); ax.set_xlabel("step"); ax.set_ylabel("style row grad norm")
        ax.set_title("per-voice style gradient (both rows must stay >0 and distinct)")
        ax.grid(alpha=.3)
        if ax.get_legend_handles_labels()[0]:
            ax.legend(fontsize=8)
        imgs["style"] = to_png(fig)

        # save pngs + summary
        for k, b in imgs.items():
            open(os.path.join(A.out, f"{k}.png"), "wb").write(b)
        for name, d in parsed.items():
            ev = d["evals"][-1][1] if d["evals"] else {}
            summary["runs"][name] = dict(steps=len(d["steps"]), last_step=d["steps"][-1],
                                         last_loss=float(smooth(d["loss"])[-1]),
                                         s_per_step=(d["s_per_step"][-1][1] if d["s_per_step"] else None),
                                         last_eval=ev)
        json.dump(summary, open(os.path.join(A.out, "summary.json"), "w"), indent=1, ensure_ascii=False)

        # 5) html
        def img64(b):
            return base64.b64encode(b).decode()
        rows_html = ""
        for name, s in summary["runs"].items():
            ev = s.get("last_eval") or {}
            rows_html += (f"<tr><td>{name}</td><td>{s['last_step']}</td><td>{s['last_loss']:.4f}</td>"
                          f"<td>{s['s_per_step'] or '-'}</td><td>{ev.get('dtw_l1','-')}</td>"
                          f"<td>{ev.get('dur_mae_ms','-')}</td><td>{ev.get('utmos','-')}</td></tr>")
        html = f"""<!doctype html><meta charset="utf-8"><title>Paradee-zh 训练看板</title>
<style>body{{font-family:-apple-system,Helvetica,Arial,sans-serif;margin:24px;max-width:1200px;color:#222}}
h1{{font-size:20px}} h2{{font-size:15px;margin-top:28px}}
table{{border-collapse:collapse;font-size:13px}} td,th{{border:1px solid #ddd;padding:4px 10px}}
img{{max-width:100%;border:1px solid #eee;margin-top:6px}}
.small{{color:#666;font-size:12px}}</style>
<h1>Paradee-zh 训练看板</h1>
<p class="small">生成于 {summary['generated']} · 数据源：训练器 stdout（每 50 步一行）+ EVAL JSON。
门限参考：G1 <code>dur_mae_ms ≤ 15</code> 且 <code>dtw ≤ 0.60</code>；G2 <code>dtw ≤ 0.40</code>、英文 UTMOS ≥ 4.2。</p>
<table><tr><th>run</th><th>step</th><th>loss(MA)</th><th>s/step</th><th>dtw_l1</th><th>dur_mae_ms</th><th>utmos</th></tr>
{rows_html}</table>
<h2>总损失</h2><img src="data:image/png;base64,{img64(imgs['losses'])}">
<h2>损失分量</h2><img src="data:image/png;base64,{img64(imgs['components'])}">
<h2>评测曲线</h2><img src="data:image/png;base64,{img64(imgs['evals'])}">
<h2>音色 style 梯度</h2><img src="data:image/png;base64,{img64(imgs['style'])}">
"""
        open(os.path.join(A.out, "index.html"), "w", encoding="utf-8").write(html)
        print(f"[{time.strftime('%H:%M:%S')}] dashboard -> {A.out}/index.html "
              "(" + ", ".join(f"{k}: {v['last_step']} steps" for k, v in summary["runs"].items()) + ")")

    if A.watch:
        while True:
            try:
                once()
            except Exception as e:
                # a frozen page used to be indistinguishable from a stalled run: write the failure INTO
                # the page (and a marker file) so "no update" always has a visible cause.
                import traceback
                tb = traceback.format_exc()
                print("dashboard error:", e, flush=True)
                try:
                    err = (f"<h1 style='color:#c00'>DASHBOARD ERROR at {time.strftime('%F %T')}</h1>"
                           f"<p>{type(e).__name__}: {e}</p><pre>{tb}</pre>")
                    open(os.path.join(A.out, "index.html"), "w", encoding="utf-8").write(err)
                    open(os.path.join(A.out, "DASHBOARD_ERROR"), "w", encoding="utf-8").write(tb)
                except Exception:
                    pass
            time.sleep(A.watch)
    else:
        once()


if __name__ == "__main__":
    main()
