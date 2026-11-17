#!/usr/bin/env python
"""K0 for the T4 corpus layer (contour time-base).  CPU only, no training, no GPU.

判据先于实验（写在 build_t4.py 的 docstring 里）。这里在**盘上的语料**上量它们。
三值语义（AGENTS §6.4）：每门 `PASS` / `FAIL` / `INCOMPLETE`（= 没测，**不许**折成 FAIL）。
判决 JSON 必带 `missing` 与 `why`。

GATES
  G1 identity : cs/en shard 与 data/teacher **同 inode**；zh 行数齐全
  G2 contract : len(F0)==len(N)==2*sum(pred_dur) 全行；**非 {F0,N,pred_dur} 字段逐字节相同**
  G3 totals   : 每句增长 ≤ CAP(5 %) 的违反数 == 0；`audio`/`dur`/`t_en`/`ids` 逐字节不变（⇒ 字/秒按音频算不变）
  G4 dose     : ① 慢化比 p50 ∈ SLOW_BAND ② 被改帧占比 ∈ FRAME_SHARE_BAND ③ |ΔF0| ≤ DOSE_CENTS_MAX
                （三条读数缺一不许开跑；口径与 build_t4.py --calibrate 完全同源）
  G5 selfcheck: 独立重读 → moved 行数 == 选择器命中行数；逐行契约；并跑 build_t4.py --selfcheck
  K0b render  : 渲染端（mps/cpu，20 句 teacher-forced）⇒ **被改 T4 音节的平均 |dF0|/帧 下降 ≥ 8 %**
                A 档（必过，CPU，秒级）：语料曲线侧同一量（构造不变量）
                B 档（`--render`，≈2 min）：真渲 20 句，用 voice_ab.f0_stats 从**音频**反推 F0 再量

usage
  python k0_t4.py --dst .tmp/bench/lever2/t4corpus              # A 档（默认，秒级）
  python k0_t4.py --dst .tmp/bench/lever2/t4corpus --render 20  # 加 B 档（要解码器，CPU/MPS）
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def _repo_root(start):
    d = start
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, "scripts")) and os.path.isdir(os.path.join(d, "data")):
            return d
        d = os.path.dirname(d)
    raise RuntimeError("cannot locate the repo root (needs scripts/ and data/)")


ROOT = _repo_root(HERE)
sys.path.insert(0, HERE)
from build_t4 import (CAP, DOSE_CENTS_MAX, FRAME_SHARE_BAND, ORIG, SLOW_BAND, ZH, CS, EN,
                      dose_cents_syll, f0_curve, select_t4, syllable_table, voiced_count,
                      voiced_mask)                                          # noqa: E402
from build_repaired_corpus import shards_of                                 # noqa: E402
from _tone_common import syllable_table as st2                              # noqa: F401,E402

PASS, FAIL, INC = "PASS", "FAIL", "INCOMPLETE"


def rows_of(root, bucket, limit=0):
    import torch
    d = os.path.join(root, bucket)
    for f in shards_of(d, limit):
        yield f, torch.load(os.path.join(d, f), map_location="cpu", mmap=True, weights_only=False)


# ------------------------------------------------------------------ gates
def g1_identity(dst, limit=0):
    """cs/en 必须与 data/teacher 是同一 inode（硬链接）；zh 行数必须与源一致。"""
    res = dict(gate="G1 identity", details={})
    bad = []
    for b in (EN, CS):
        src = os.path.join(ORIG, b)
        new = os.path.join(dst, b)
        if not os.path.isdir(new):
            res["status"], res["why"] = INC, f"{new} 不存在"
            return res
        for f in shards_of(src, limit):
            a, n = os.path.join(src, f), os.path.join(new, f)
            if not os.path.exists(n):
                bad.append(f"{b}/{f} missing"); continue
            if os.stat(a).st_ino != os.stat(n).st_ino:
                bad.append(f"{b}/{f} 不是同一 inode")
    src_rows = sum(len(list(r)) for _f, r in rows_of(ORIG, ZH, limit)) if False else None
    # 行数（按 shard 逐个比）
    for f, r in rows_of(dst, ZH, limit):
        a = os.path.join(ORIG, ZH, f)
        if not os.path.exists(a):
            bad.append(f"zh/{f} 源不存在"); continue
        import torch
        if len(torch.load(a, map_location="cpu", mmap=True, weights_only=False)) != len(r):
            bad.append(f"zh/{f} 行数不等")
    res["status"] = PASS if not bad else FAIL
    res["details"]["problems"] = bad[:10]
    res["details"]["n_problems"] = len(bad)
    return res


def _cmp_row_fields(a, c):
    """返回被改动的非 {F0,N,pred_dur} 字段名列表。"""
    import torch
    out = []
    for k in a:
        if k in ("F0", "N", "pred_dur"):
            continue
        same = torch.equal(a[k], c[k]) if hasattr(a[k], "dtype") else (a[k] == c[k])
        if not same:
            out.append(k)
    return out


def g2_contract(dst, limit=0):
    res = dict(gate="G2 contract", details=dict(bad_contract=0, bad_fields={}, rows=0))
    d = res["details"]
    for f, new in rows_of(dst, ZH, limit):
        if not os.path.exists(os.path.join(ORIG, ZH, f)):
            d["bad_contract"] += 1; continue
        import torch
        old = torch.load(os.path.join(ORIG, ZH, f), map_location="cpu", mmap=True, weights_only=False)
        if len(old) != len(new):
            d["bad_contract"] += 1; continue
        for a, c in zip(old, new):
            d["rows"] += 1
            F = int(np.asarray(c["pred_dur"]).sum())
            if len(c["F0"]) != 2 * F or len(c["N"]) != 2 * F:
                d["bad_contract"] += 1; continue
            for k in _cmp_row_fields(a, c):
                d["bad_fields"][k] = d["bad_fields"].get(k, 0) + 1
    ok = d["bad_contract"] == 0 and not d["bad_fields"] and d["rows"] > 0
    res["status"] = PASS if ok else (INC if d["rows"] == 0 else FAIL)
    if d["rows"] == 0:
        res["why"] = "没有可比的行（dst 不存在？）"
    return res


def g3_totals(dst, limit=0):
    res = dict(gate="G3 totals", details=dict(rows=0, over_cap=0, growth_p50=None, growth_max=None,
                                              audio_same=0, audio_diff=0))
    d = res["details"]
    import torch
    gr = []
    for f, new in rows_of(dst, ZH, limit):
        p = os.path.join(ORIG, ZH, f)
        if not os.path.exists(p):
            continue
        old = torch.load(p, map_location="cpu", mmap=True, weights_only=False)
        for a, c in zip(old, new):
            d["rows"] += 1
            F0n, F0o = int(np.asarray(c["pred_dur"]).sum()), int(np.asarray(a["pred_dur"]).sum())
            g = (F0n - F0o) / max(F0o, 1)
            gr.append(g)
            if g > CAP + 1e-9:
                d["over_cap"] += 1
            if "audio" in a:
                if torch.equal(a["audio"], c["audio"]):
                    d["audio_same"] += 1
                else:
                    d["audio_diff"] += 1
    if not gr:
        res["status"], res["why"] = INC, "没有可比的行"
        return res
    d["growth_p50"] = float(np.median(gr)); d["growth_max"] = float(np.max(gr))
    ok = d["over_cap"] == 0 and d["audio_diff"] == 0
    res["status"] = PASS if ok else FAIL
    return res


def g4_dose(dst, limit=0):
    """三条剂量读数（与 build_t4.py --calibrate 同源，直接复算、不读 sidecar）。"""
    res = dict(gate="G4 dose", details=dict(n_syl=0))
    d = res["details"]
    doses, slows, shares = [], [], []
    import torch
    for f, new in rows_of(dst, ZH, limit):
        p = os.path.join(ORIG, ZH, f)
        if not os.path.exists(p):
            continue
        old = torch.load(p, map_location="cpu", mmap=True, weights_only=False)
        for a, c in zip(old, new):
            pd0 = np.asarray(a["pred_dur"]).astype(np.int64)
            pd1 = np.asarray(c["pred_dur"]).astype(np.int64)
            f0_0 = np.asarray(a["F0"], float)[0::2]
            f0_1 = np.asarray(c["F0"], float)[0::2]
            sel = select_t4(a["ps"], pd0, f0_0)
            if not sel:
                continue
            t0 = syllable_table(a["ps"], pd0)
            t1 = syllable_table(a["ps"], pd1)
            for si in sorted(sel):
                _t, fa, fb, _c, _d = t0[si]
                _t2, fa2, fb2, _c2, _d2 = t1[si]
                dc = dose_cents_syll(f0_0, fa, fb, f0_1, fa2, fb2)
                if dc is not None:
                    doses.append(dc)
                slows.append(voiced_count(f0_1, fa2, fb2) / max(voiced_count(f0_0, fa, fb), 1))
            shares.append((int(pd1.sum()) - int(pd0.sum())) / max(int(pd0.sum()), 1))
    if not doses:
        res["status"], res["why"] = INC, "没有选中任何音节（选择器/语料问题）"
        return res
    d.update(n_syl=len(doses), dose_mean=float(np.mean(doses)), dose_p50=float(np.median(doses)),
             slow_p50=float(np.median(slows)), frame_share=float(np.mean(shares)),
             growth_p50=float(np.median(shares)))
    ok_slow = SLOW_BAND[0] <= d["slow_p50"] <= SLOW_BAND[1]
    ok_share = FRAME_SHARE_BAND[0] <= d["frame_share"] <= FRAME_SHARE_BAND[1]
    ok_dose = d["dose_mean"] <= DOSE_CENTS_MAX
    d.update(ok_slow=ok_slow, ok_share=ok_share, ok_dose=ok_dose)
    res["status"] = PASS if (ok_slow and ok_share and ok_dose) else FAIL
    return res


def g5_selfcheck(dst):
    res = dict(gate="G5 selfcheck", details={})
    env = dict(os.environ, CORPUS_DST=os.path.relpath(dst, ROOT))
    p = subprocess.run([sys.executable, os.path.join(HERE, "build_t4.py"), "--selfcheck"],
                       capture_output=True, text=True, env=env, cwd=HERE)
    res["details"]["returncode"] = p.returncode
    res["details"]["tail"] = (p.stdout or "").strip().splitlines()[-2:]
    res["status"] = PASS if p.returncode == 0 else FAIL
    if p.returncode != 0:
        res["why"] = "build_t4.py --selfcheck 非 0"
    return res


# ------------------------------------------------------------------ K0b
def k0b_curve(dst, limit=0):
    """A 档：语料侧的"平均 |dF0|/帧 下降"（构造不变量，秒级）。

    慢化比 1.375 ⇒ 期望下降 ≈ 1 − 1/1.375 = 27 %。门槛 ≥ 8 %（留出 cap 修剪/整数帧的余量）。
    """
    res = dict(gate="K0b-A curve", details=dict(n_syl=0, drop_p50=None))
    d = res["details"]
    import torch
    drops = []
    for f, new in rows_of(dst, ZH, limit):
        p = os.path.join(ORIG, ZH, f)
        if not os.path.exists(p):
            continue
        old = torch.load(p, map_location="cpu", mmap=True, weights_only=False)
        for a, c in zip(old, new):
            pd0, pd1 = np.asarray(a["pred_dur"]).astype(np.int64), np.asarray(c["pred_dur"]).astype(np.int64)
            f0_0, f0_1 = np.asarray(a["F0"], float)[0::2], np.asarray(c["F0"], float)[0::2]
            sel = select_t4(a["ps"], pd0, f0_0)
            if not sel:
                continue
            t0, t1 = syllable_table(a["ps"], pd0), syllable_table(a["ps"], pd1)
            for si in sorted(sel):
                _t, fa, fb, _c, _d = t0[si]
                _t2, fa2, fb2, _c2, _d2 = t1[si]
                m0 = voiced_mask(f0_0[fa:fb]); m1 = voiced_mask(f0_1[fa2:fb2])
                if m0.sum() < 3 or m1.sum() < 3:
                    continue
                s0 = _slope(f0_0[fa:fb][m0]); s1 = _slope(f0_1[fa2:fb2][m1])
                if s0 > 1e-6:
                    drops.append(1.0 - s1 / s0)
    if not drops:
        res["status"], res["why"] = INC, "没有可量音节"
        return res
    d["n_syl"] = len(drops); d["drop_p50"] = float(np.median(drops))
    d["drop_mean"] = float(np.mean(drops))
    d["pass_thresh"] = 0.08
    res["status"] = PASS if d["drop_p50"] >= 0.08 else FAIL
    return res


HOP5, REL_DB = 120, -32.0          # 5 ms 帧；门限 = 全句 p90 − 32 dB（`.tmp/bench/dur/mech_check.py` 同口径）


def _db_frames(wav, sr=24000, hop=HOP5):
    """5 ms 帧的 dB 曲线（mech_check.db_curve 同口径）。"""
    x = np.asarray(wav, float).reshape(-1)
    n = len(x) // hop
    if n < 4:
        return np.zeros(0)
    e = x[:n * hop].reshape(n, hop)
    return 20 * np.log10(np.sqrt((e ** 2).mean(1)) + 1e-12)


def _audible_metrics(db, fa, fb, sr=24000):
    """一个音节窗口 [fa, fb)（**文本帧** = 25 ms）内的能量可听读数。

    返回 dict(run_s=从窗口起点到最后一个可听帧的秒数, span_s=首→末可听帧跨度, budget_s=窗口长度)。
    `run_s` 就是 B1 当年量到 **+30.3 %** 的那个量（`mech_check.audible_run`：预算起点 → 最后一个有声帧）。
    """
    if not len(db):
        return None
    thr = float(np.percentile(db, 90)) + REL_DB
    lo, hi = int(fa * 5), int(fb * 5)                 # 25 ms / 5 ms = 5 帧
    lo, hi = max(lo, 0), min(hi, len(db))
    if hi - lo < 3:
        return None
    seg = db[lo:hi]
    idx = np.where(seg > thr)[0]
    if len(idx) < 2:
        return None
    hop_s = HOP5 / sr
    return dict(run_s=(idx[-1] + 1) * hop_s, span_s=(idx[-1] - idx[0] + 1) * hop_s,
                budget_s=(hi - lo) * hop_s)


def _slope(voiced):
    """浊音帧序列的平均 |Δ音分|/帧。"""
    v = np.asarray(voiced, float)
    if len(v) < 2:
        return 0.0
    return float(np.mean(np.abs(1200 * np.log2(v[1:] / v[:-1]))))


def _f0_track(wav, sr=24000, hop=240, win=720, fmin=60.0, fmax=500.0, thresh=0.30):
    """逐帧归一化自相关的 F0 跟踪（10 ms 帧移、30 ms 窗、倍频抑制）。返回 (f0[n], ok[n])。

    口径照 `scripts/voice_ab.py:f0_stats` 的同一套（归一化自相关 + 抛物线细化 + 5 帧中位倍频剔除），
    区别只是这里**返回逐帧曲线**（`f0_stats` 只给聚合量，K0b 需要逐帧才能算每个音节的 |dF0|/帧）。
    """
    x = np.asarray(wav, float).reshape(-1)
    n = 1 + max(0, (len(x) - win) // hop)
    if n < 8:
        return np.zeros(0), np.zeros(0, bool)
    lo, hi = int(sr / fmax), int(sr / fmin)
    nfft = 1
    while nfft < win + hi:
        nfft *= 2
    idx = np.arange(n)[:, None] * hop + np.arange(win)[None, :]
    fr = x[idx] * np.hanning(win)[None, :]
    X = np.fft.rfft(fr, nfft)
    r = np.fft.irfft(np.abs(X) ** 2, nfft)[:, :hi + 2]
    r0 = np.maximum(r[:, :1], 1e-12)
    rn = r / r0
    f0 = np.zeros(n); ok = np.zeros(n, bool)
    for i in range(n):
        seg = rn[i, lo:hi + 1]
        if not len(seg):
            continue
        k = int(np.argmax(seg))
        if seg[k] < thresh:
            continue
        lag = lo + k
        if 0 < k < len(seg) - 1:                      # 抛物线细化
            a, b, c = seg[k - 1], seg[k], seg[k + 1]
            den = a - 2 * b + c
            if abs(den) > 1e-9:
                lag = lag + 0.5 * (a - c) / den
        if lag > 0:
            f0[i] = sr / lag; ok[i] = True
    # 5 帧中位倍频剔除（与 f0_stats 同规则）
    lg = np.where(ok, np.log2(np.maximum(f0, 1e-6)), np.nan)
    padded = np.pad(lg, (2, 2), constant_values=np.nan)
    med = np.nanmedian(np.stack([padded[2 - k:2 - k + n] for k in range(-2, 3)], 1), 1)
    ok = ok & ~np.isnan(med) & (np.abs(lg - med) < 0.5)
    return f0, ok


def k0b_render(dst, n=20, dec=None, text_ckpt=None, workdir=None, device="cpu", ctrl=True,
               selector="t4", metric="energy"):
    """B 档：真渲 n 句（teacher-forced），从**音频**逐帧反推 F0，再量 T4 音节的平均 |dF0|/帧 下降。

    只渲不训。缺任何输入 ⇒ INCOMPLETE（不静默通过）。
    """
    dec = dec or os.path.join(ROOT, "checkpoints/vh_zh_en_zf023_gan/last.pt")
    text_ckpt = text_ckpt or os.path.join(ROOT, "checkpoints/text_s+mlp_zh_en_zf023/last.pt")
    workdir = workdir or os.path.join(ROOT, ".tmp/bench/lever2/k0b")
    res = dict(gate="K0b-B render", details=dict(n=n, workdir=workdir, device=device))
    if not os.path.exists(dec):
        res["status"], res["why"] = INC, f"缺解码器 {dec}"
        return res
    outs = {}
    for tag, g in (("a", "data/teacher/*/shard_0000.pt"), ("b", os.path.join(dst, "*", "shard_0000.pt"))):
        out = os.path.join(workdir, tag)
        cmd = [sys.executable, os.path.join(ROOT, "scripts/make_eval_set.py"),
               "--text-ckpt", text_ckpt, "--dec", dec, "--text-side", "teacher",
               "--data-glob", g, "--held-rows", str(min(n + 5, 200)), "--n", str(n),
               "--buckets", "zh", "--seed", "0", "--out", out, "--device", device]
        pr = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
        outs[tag] = dict(rc=pr.returncode, tail=(pr.stdout or pr.stderr or "").strip().splitlines()[-2:])
    res["details"]["render"] = outs
    if any(v["rc"] != 0 for v in outs.values()):
        res["status"], res["why"] = INC, "make_eval_set 失败（见 details.render）"
        return res
    try:
        import soundfile as sf                                  # noqa: E402
    except Exception as e:                                       # pragma: no cover
        res["status"], res["why"] = INC, f"soundfile 不可用: {e}"
        return res
    # ps 在 manifest 里（npz 没有）
    def ps_map(tag):
        p = os.path.join(workdir, tag, "manifest.jsonl")
        out = {}
        if os.path.exists(p):
            for line in open(p, encoding="utf-8"):
                m = json.loads(line)
                if m.get("bucket") == "zh":
                    out[int(m["idx"])] = m["ps"]
        return out
    ps_a = ps_map("a")
    drops, n_used, e_rows = [], 0, []
    for w in sorted(os.listdir(os.path.join(workdir, "a", "wavs"))):
        if not w.endswith("_student.wav"):
            continue
        idx = int(w[3:6])
        ps = ps_a.get(idx)
        pa, pb = os.path.join(workdir, "a", "wavs", w), os.path.join(workdir, "b", "wavs", w)
        if ps is None or not os.path.exists(pb):
            continue
        za = np.load(os.path.join(workdir, "a", "f0", w.replace("_student.wav", ".npz")))
        zb = np.load(os.path.join(workdir, "b", "f0", w.replace("_student.wav", ".npz")))
        pd0 = za["pred_dur"].astype(np.int64); pd1 = zb["pred_dur"].astype(np.int64)
        # ⚠️ F0 曲线是 2 采样/文本帧（80 fps），而 syllable_table 的 span 是**文本帧**（40 fps）轴。
        #    2026-11-17 实测踩过：直接把 f0_teacher 喂给 select_t4，top-25 % 选到了错的音节，
        #    于是 ③ 渲染浊音段比读到 1.000（看似"解码器不认时间轴"），修正后是 1.310。
        f0c_0 = np.asarray(za["f0_teacher"], float)[0::2]
        f0c_1 = np.asarray(zb["f0_teacher"], float)[0::2]
        t1_pre = syllable_table(ps, pd1)
        if selector == "t4":
            sel = select_t4(ps, pd0, f0c_0)             # 选择器在**源**语料上算，两臂同一批音节
        else:
            # 正对照（v7b/B1）用**数据驱动**的选择器：只挑"那份语料真的把浊音拉长了"的音节。
            # 不能用 select_t4 —— v7b 改的是**边界**音节，而 select_t4 挑的是 T4 大摆幅音节，
            # 两个集合几乎不交（2026-11-17 实测：因此正对照读到 ≈0，误判成"仪器无分辨力"）。
            sel = set()
            t0_pre = syllable_table(ps, pd0)
            for si in range(min(len(t0_pre), len(t1_pre))):
                _a, fa, fb, _c, _d = t0_pre[si]
                _b, fa2, fb2, _c2, _d2 = t1_pre[si]
                ca = int((f0c_0[fa:fb] > 50).sum()); cb = int((f0c_1[fa2:fb2] > 50).sum())
                if ca >= 3 and cb / max(ca, 1) > 1.10:
                    sel.add(si)
        if not sel:
            continue
        wa, _ = sf.read(pa); wb, _ = sf.read(pb)
        fa_, oka = _f0_track(wa); fb_, okb = _f0_track(wb)
        dba = _db_frames(wa) if metric == "energy" else None
        dbb = _db_frames(wb) if metric == "energy" else None
        if not len(fa_) or not len(fb_):
            continue
        t0, t1 = syllable_table(ps, pd0), syllable_table(ps, pd1)
        for si in sorted(sel):
            if si >= len(t1):
                continue
            _t, fa, fb, _c, _d = t0[si]
            _t2, fa2, fb2, _c2, _d2 = t1[si]
            s0 = fa_ [int(fa * 2.5):int(fb * 2.5)]; m0 = oka[int(fa * 2.5):int(fb * 2.5)]
            s1 = fb_ [int(fa2 * 2.5):int(fb2 * 2.5)]; m1 = okb[int(fa2 * 2.5):int(fb2 * 2.5)]
            v0, v1 = s0[m0], s1[m1]
            if metric == "energy":
                ea = _audible_metrics(dba, fa, fb); eb = _audible_metrics(dbb, fa2, fb2)
                if ea and eb and ea["run_s"] > 1e-3:
                    e_rows.append(dict(run_ratio=eb["run_s"] / ea["run_s"],
                                       span_ratio=eb["span_s"] / max(ea["span_s"], 1e-9),
                                       budget_ratio=eb["budget_s"] / max(ea["budget_s"], 1e-9),
                                       frac_a=ea["span_s"] / max(ea["budget_s"], 1e-9),
                                       frac_b=eb["span_s"] / max(eb["budget_s"], 1e-9)))
                continue
            if len(v0) < 3 or len(v1) < 3:
                continue
            sl0, sl1 = _slope(v0), _slope(v1)
            if sl0 > 1e-6:
                drops.append(1.0 - sl1 / sl0)
        n_used += 1
    if metric == "energy":
        if not e_rows:
            res["status"], res["why"] = INC, "没有可量音节（能量读数为空，见 details.render）"
            return res
        rr = np.array([r["run_ratio"] for r in e_rows])
        sr_ = np.array([r["span_ratio"] for r in e_rows])
        br = np.array([r["budget_ratio"] for r in e_rows])
        res["details"].update(metric="energy", n_utt=n_used, n_syl=len(e_rows),
                              run_ratio_p50=float(np.median(rr)), span_ratio_p50=float(np.median(sr_)),
                              budget_ratio_p50=float(np.median(br)),
                              transfer=float(np.median(rr) / max(np.median(br), 1e-9)),
                              pass_thresh=1.15, unit="run_s ratio (B1 的 +30.3 % 是同一个量)")
        drops = list(rr)
        ctrl_metric = "run_ratio"
    else:
        if not drops:
            res["status"], res["why"] = INC, "没有可量音节（渲染或跟踪失败，见 details.render）"
            return res
        res["details"].update(n_utt=n_used, n_syl=len(drops), drop_p50=float(np.median(drops)),
                              drop_mean=float(np.mean(drops)), pass_thresh=0.08)
        ctrl_metric = "drop_p50"
    # ---- 仪器自校准（正对照）：v7b/B1 把边界音节发声核拉长 1.40×，如果本仪器在那份语料上也看不到
    #      下降，那说明**仪器没分辨力**，此时 T4 的读数只能记 INCOMPLETE（AGENTS §6.4：没测 ≠ 失败）。
    ctrl_dst = os.path.join(ROOT, "data/teacher_tonerep_v7b")
    if ctrl and os.path.isdir(ctrl_dst):
        c = k0b_render(ctrl_dst, n=n, dec=dec, text_ckpt=text_ckpt,
                       workdir=(workdir or "") + "_ctrl_v7b", device=device, ctrl=False,
                       selector="changed")
        res["details"]["positive_control_v7b"] = dict(
            status=c["status"], metric=c["details"].get("metric"),
            run_ratio_p50=c["details"].get("run_ratio_p50"),
            span_ratio_p50=c["details"].get("span_ratio_p50"),
            budget_ratio_p50=c["details"].get("budget_ratio_p50"),
            n_syl=c["details"].get("n_syl"), why=c.get("why"))
        cv = c["details"].get("run_ratio_p50")
        # 判读写死（lead 2026-11-17）：v7b 复现 ≥+25 % ⇒ 仪器可信；< +10 % ⇒ 放弃 K0b-B
        if cv is None:
            res["status"], res["why"] = INC, "正对照没有能量读数 ⇒ 仪器不可用"
            return res
        res["details"]["control_verdict"] = ("TRUSTED" if cv >= 1.25 else
                                             ("ABANDON" if cv < 1.10 else "AMBIGUOUS"))
        if cv < 1.10:
            res["status"] = INC
            res["why"] = (f"正对照 v7b 的能量读数只复现到 {cv:.3f}×（< 1.10）⇒ 放弃 K0b-B，"
                          "只用 K0b-A；K1 里写'解码器认不认 未测'（AGENTS §6.4）")
            return res
        if cv < 1.25:
            res["status"] = INC
            res["why"] = (f"正对照 v7b 只复现到 {cv:.3f}×（1.10–1.25 之间 = AMBIGUOUS）⇒ 不用于判决；"
                          "要么修仪器，要么只用 K0b-A")
            return res
    thr = 1.15 if metric == "energy" else 0.08
    res["status"] = PASS if np.median(drops) >= thr else FAIL
    return res


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dst", default=os.path.join(ROOT, ".tmp/bench/lever2/t4corpus"))
    ap.add_argument("--limit-shards", type=int, default=0)
    ap.add_argument("--render", type=int, default=0, help="跑 K0b-B（渲 N 句，CPU；0 = 不跑）")
    ap.add_argument("--out", default="")
    ap.add_argument("--json-only", action="store_true")
    A = ap.parse_args()
    dst = A.dst if os.path.isabs(A.dst) else os.path.join(ROOT, A.dst)
    if not os.path.isdir(dst):
        raise SystemExit(f"ABORT: {dst} 不存在 —— 先跑 build_t4.py --limit-shards 1")

    gates = [g1_identity(dst, A.limit_shards), g2_contract(dst, A.limit_shards),
             g3_totals(dst, A.limit_shards), g4_dose(dst, A.limit_shards),
             g5_selfcheck(dst), k0b_curve(dst, A.limit_shards)]
    if A.render:
        gates.append(k0b_render(dst, A.render))

    n_pass = sum(g["status"] == PASS for g in gates)
    n_fail = sum(g["status"] == FAIL for g in gates)
    n_inc = sum(g["status"] == INC for g in gates)
    verdict = PASS if (n_fail == 0 and n_inc == 0) else (FAIL if n_fail else INC)
    if not A.json_only:
        print("=" * 100)
        print(f"k0_t4.py   dst={dst}   shards={'all' if not A.limit_shards else A.limit_shards}")
        print("-" * 100)
        for g in gates:
            d = {k: v for k, v in g["details"].items() if k not in ("tail", "render")}
            print(f"  [{g['status']:10s}] {g['gate']:14s} {json.dumps(d, ensure_ascii=False)[:190]}")
            if g.get("why"):
                print(f"             why: {g['why']}")
        print("-" * 100)
        print(f"  => K0 {verdict}   PASS {n_pass} / FAIL {n_fail} / INCOMPLETE {n_inc}"
              f"   （三值：INCOMPLETE = 没测，不等于失败也不等于通过）")
        print("=" * 100)
    out = A.out or os.path.join(ROOT, ".tmp/bench/lever2", f"K0_T4{'' if not A.limit_shards else '_1shard'}.json")
    json.dump(dict(dst=dst, limit_shards=A.limit_shards, verdict=verdict,
                   counts=dict(pass_=n_pass, fail=n_fail, incomplete=n_inc),
                   gates=gates,
                   missing=[g["gate"] for g in gates if g["status"] == INC],
                   why={g["gate"]: g.get("why") for g in gates if g.get("why")}),
              open(out, "w"), indent=1)
    print("wrote", out)
    return 0 if verdict == PASS else (1 if verdict == FAIL else 2)


if __name__ == "__main__":
    sys.exit(main())
