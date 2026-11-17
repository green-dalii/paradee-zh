#!/usr/bin/env python3
"""时长侧普查探针（只读，不训练）。

口径（写死）：
  * 行 = out/eval/<arm>/manifest.jsonl 的 bucket 200 句（held-out，实心 heldout_200）。
  * npz: pred_dur = 学生预测帧（含 BOS/EOS，len = len(ps)+2）；teacher_dur = 教师自然帧（同长度）。
    token c(ps 字符) → npz 下标 c+1。帧 = 25 ms。
  * 音节 = 连续 ps 字符直到声调数字 1-5（含）；标点/空格为"间隔 token"，单独统计。
  * 拉丁词 = 连续非汉字（bopomofo/声调数字）非标点字符段。
  * 句子总帧 = sum(pred_dur)，音频时长 == 总帧*25 ms（已核）。
"""
import json
import os
import sys
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
def _repo_root(start):
    """Marker-based root discovery: survives this file being moved into scripts/ (the .tmp copy
    relied on being exactly four levels deep). Same rule as judge_v2._root() / _tone_common.repo_root()."""
    d = start
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, "scripts")) and os.path.isdir(os.path.join(d, "data")):
            return d
        d = os.path.dirname(d)
    raise RuntimeError("cannot locate the repo root (needs scripts/ and data/)")


ROOT = _repo_root(HERE)
FPS = 40.0            # 帧/秒
SEP = set("/, .!?;:、，。！？；：》”。%)(")
TONED = set("12345")
BOS = 1


def is_bopo(c):
    return "\u3100" <= c <= "\u312f" or "\u31a0" <= c <= "\u31bf"


def is_cjk(c):
    return "\u4e00" <= c <= "\u9fff"


def rows(arm, bucket):
    d = os.path.join(ROOT, "out", "eval", arm)
    out = []
    for ln in open(os.path.join(d, "manifest.jsonl"), encoding="utf-8"):
        r = json.loads(ln)
        if r["bucket"] != bucket:
            continue
        z = np.load(os.path.join(d, r["f0_npz"]))
        r["ps"] = r["ps"]
        r["pred_dur"] = z["pred_dur"].astype(np.int64)
        r["teacher_dur"] = z["teacher_dur"].astype(np.int64)
        out.append(r)
    return out


def parse(ps):
    """→ syllables [(tone, a, b)] (ps char 下标，含调数字), gaps [(a,b)] 标点/间隔, words [(a,b) 拉丁]"""
    syll, gaps, words = [], [], []
    n, start = 0, 0
    tone = None
    for i, c in enumerate(ps):
        if c in TONED:
            syll.append((int(c), start, i + 1))
            n, start = 0, i + 1
            tone = None
        elif is_bopo(c):
            n += 1
        elif c in SEP or c == " ":
            if n:
                syll.append((0, start, i))     # 无调残余（罕见）
            n, start = 0, i + 1
        else:
            n += 1                              # 拉丁/其它音素
    if n:
        syll.append((0, start, len(ps)))
    # 标点/空格的连续段 → gap
    i = 0
    while i < len(ps):
        if ps[i] in SEP or ps[i] == " ":
            j = i
            while j < len(ps) and (ps[j] in SEP or ps[j] == " "):
                j += 1
            gaps.append((i, j))
            i = j
        else:
            i += 1
    # 拉丁词：连续 ASCII 字母/IPA 段（不含 bopomofo / 汉字 / 标点 / 空格）
    i = 0
    while i < len(ps):
        c = ps[i]
        if not is_bopo(c) and not (c in TONED) and not (c in SEP) and c != " " and not is_cjk(c):
            j = i
            while j < len(ps) and (not is_bopo(ps[j]) and ps[j] not in TONED
                                   and ps[j] not in SEP and ps[j] != " " and not is_cjk(ps[j])):
                j += 1
            words.append((i, j))
            i = j
        else:
            i += 1
    return syll, gaps, words


def frames(pd, a, b):
    """ps 字符区间 [a,b) → 帧数（BOS 偏移）"""
    return int(pd[BOS + a: BOS + b].sum())


def per_row(arm, bucket):
    out = []
    for r in rows(arm, bucket):
        pd, td = r["pred_dur"], r["teacher_dur"]
        syll, gaps, words = parse(r["ps"])
        S, T = int(pd.sum()), int(td.sum())
        out.append(dict(idx=r["idx"], ps=r["ps"], text=r.get("text", ""), f0_npz=r.get("f0_npz", ""),
                        syll=syll, gaps=gaps, words=words, pd=pd, td=td, S=S, T=T,
                        fn=r.get("f0_source", "")))
    return out


def med(x):
    return float(np.median(x)) if len(x) else float("nan")


def summ(name, arr, unit="frames"):
    if not len(arr):
        return dict(name=name, n=0)
    a = np.asarray(arr, float)
    return dict(name=name, n=len(a), mean=float(a.mean()), p50=float(np.median(a)),
                p10=float(np.percentile(a, 10)), p90=float(np.percentile(a, 90)))
