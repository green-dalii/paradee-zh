#!/usr/bin/env python3
"""重新生成训练看板的数据：reference/pipeline-deck/assets/data.js

用法（从仓库根或任意目录都可）：
    python3 reference/pipeline-deck/tools/build_data.py

做三件事：
  1. 解析 RUNS 里每个 run 的日志（只读），取 `step ...` 行与 `EVAL {...}` 行；
  2. 每个 run 下采样到 ≤1200 点（等步长抽稀 + 保留末点）；
  3. 只重写 assets/data.js（`window.DECK_DATA = {...};`），不动任何 HTML。

契约（与 assets/site.js 绑定，改这里要同步改那里）：
  * run.id 必须保留 `m3` / `stage1` / `stage2` / `pr0` —— 页面底部四张小图按 id 取数；
  * status ∈ done | running | nodata；`running` 会显示成「训练中」标签；
  * series 的键必须是 site.js 的 METRICS 白名单里的名字。
日志缺失或为空 → 该 run 标 nodata，不补造数据。
"""
import json
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DECK = os.path.dirname(HERE)                      # reference/pipeline-deck
REPO = os.path.dirname(os.path.dirname(DECK))     # 仓库根
OUT = os.path.join(DECK, "assets", "data.js")

KEYS = ("loss", "mel", "stft", "adv", "fm", "d", "harm", "mod", "flat",
        "dur", "f0", "n", "asr")

# (id, label, short, [日志路径...], 状态)   —— 按时间顺序，最后一条是当前在飞的
RUNS = [
    ("m3", "文本端 M3（v1.0，8,000 步）", "v1.0 文本端",
     [".tmp/logs/m3_train.log"], "done"),
    ("stage1", "解码器 stage1（v1.0，20,000 步）", "v1.0 stage1",
     [".tmp/logs/m4_stage1.log"], "done"),
    ("stage2", "解码器 stage2 GAN（v1.1，3,000 步）", "v1.1 GAN",
     [".tmp/logs/m4_stage2.log"], "done"),
    ("g1", "G1 对抗延长（3k→6k）", "G1 延长",
     [".tmp/logs/g1_gan3.log", ".tmp/logs/g1_gan3b.log"], "done"),
    ("flat", "高带 flat 探针（--flat-weight 8）", "flat 探针",
     [".tmp/logs/g1_flatb.log"], "done"),
    ("pr0", "P-R0 峰值 lr 重加热（6k→6.8k）", "P-R0",
     [".tmp/bench/pr/pr0_train.log"], "done"),
    ("v11t", "v1.1 文本端（zf_023，8,000 步）", "v1.1 文本端",
     [".tmp/logs/v11_m3_train.log"], "done"),
    ("v11s1", "v1.1 解码器 stage1（20,000 步）", "v1.1 stage1",
     [".tmp/logs/v11_m4_stage1.log"], "done"),
    ("full8k", "满臂 8,000 步（v3 语料，NOT_WIN）", "满臂 8k",
     [".tmp/logs/night_full_train.log"], "done"),
    ("p2k", "A′ 2,000 步探针（v3 语料）", "A′ 2k",
     [".tmp/logs/tonerep_train.log"], "done"),
    ("onsetw", "2,000 步 + onset 帧加权（候选 B）", "加权 2k",
     [".tmp/logs/onset_w_train.log"], "done"),
    ("v4", "v4 时长层（NOT_WIN）", "v4 时长",
     [".tmp/logs/v4_train.log"], "done"),
    ("v5", "v5 cs 重夹（NOT_WIN）", "v5 cs 重夹",
     [".tmp/logs/v5_train.log"], "done"),
    ("v6", "v6 纯时长（WIN）", "v6 纯时长",
     [".tmp/logs/v6_train.log"], "done"),
    ("v7", "v7 叠加：v4 语料 + onset 加权（WIN）", "v7 叠加",
     [".tmp/logs/v7_train.log"], "done"),
    ("v7b", "边界层 B1（WIN，但机制归因不成立）", "B1 边界层",
     [".tmp/logs/v7b_train.log"], "done"),
    ("v3b1", "v1.3 候选 D：v3 语料 + 边界层（已判 WIN，不替换）", "候选 D",
     [".tmp/logs/v3b1_train.log"], "done"),
    ("null1", "空臂 rep1：data/teacher 原样再训 2000 步（测重训方差）", "空臂 rep1",
     [".tmp/logs/null2000_rep1_train.log"], "running"),
    ("null2", "空臂 rep2：同配方再训一次（排在 rep1 之后）", "空臂 rep2",
     [".tmp/logs/null2000_rep2_train.log"], "queued"),
    ("t4q", "T4 三声时长层（排在空臂链之后，未开跑）", "T4 排队",
     [], "queued"),
]


def fnum(t):
    try:
        return float(t)
    except ValueError:
        return None


def parse(paths):
    rows, evals = [], []
    for p in paths:
        path = os.path.join(REPO, p)
        if not (os.path.exists(path) and os.path.getsize(path)):
            continue
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith("step "):
                    d, parts, i = {}, line.split(), 0
                    while i < len(parts):
                        t = parts[i]
                        if t == "step" and i + 1 < len(parts):
                            try:
                                d["step"] = int(parts[i + 1])
                            except ValueError:
                                pass
                            i += 2
                        elif t == "lr" and i + 1 < len(parts):
                            v = fnum(parts[i + 1])
                            i += 2
                            if v is not None:
                                d["lr"] = v
                        elif t in KEYS and i + 1 < len(parts):
                            v = fnum(parts[i + 1])
                            i += 2
                            if v is not None:
                                d[t] = v
                        else:
                            i += 1
                    if "step" in d:
                        rows.append(d)
                elif line.startswith("EVAL "):
                    try:
                        e = json.loads(line[5:])
                    except ValueError:
                        continue
                    if "step" in e and "dtw_l1" in e:
                        evals.append({"s": e["step"], "d": e["dtw_l1"]})
    seen = {d["step"]: d for d in rows}
    rows = sorted(seen.values(), key=lambda d: d["step"])
    if len(rows) > 1200:
        k = max(1, len(rows) // 1200)
        keep = rows[::k] + [rows[-1]]
        rows = sorted({d["step"]: d for d in keep}.values(), key=lambda d: d["step"])
    steps = [d["step"] for d in rows]
    series = {}
    for key in sorted({k for d in rows for k in d if k != "step"}):
        series[key] = [
            None if d.get(key) is None
            else float(f"{d[key]:.4g}" if key == "lr" else f"{d[key]:.5g}")
            for d in rows
        ]
    ev = {}
    for e in evals:
        ev.setdefault(e["s"], e)
    return steps, series, [ev[k] for k in sorted(ev)]


def main():
    out, total = [], 0
    for rid, label, short, paths, status in RUNS:
        steps, series, ev = parse(paths)
        mtimes = [os.path.getmtime(os.path.join(REPO, p))
                  for p in paths if os.path.exists(os.path.join(REPO, p))]
        total += len(steps)
        out.append({
            "id": rid, "label": label, "short": short,
            "log": " + ".join(paths),
            "status": status if (steps or status in ("running", "queued")) else "nodata",
            "steps": steps, "series": series, "eval": ev,
            "has_lr": "lr" in series,
            "updated": time.strftime("%m-%d %H:%M",
                                     time.localtime(max(mtimes) if mtimes else time.time())),
            "last_step": steps[-1] if steps else 0,
        })
    payload = json.dumps({"meta": {"built": time.strftime("%Y-%m-%d %H:%M"),
                                   "points": total}, "runs": out},
                         ensure_ascii=False, separators=(",", ":"))
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("window.DECK_DATA = " + payload + ";\n")
    nod = [r["id"] for r in out if r["status"] == "nodata"]
    print("runs=%d points=%d bytes=%d" % (len(out), total, len(payload.encode())))
    print("nodata:", nod or "none")


if __name__ == "__main__":
    main()
