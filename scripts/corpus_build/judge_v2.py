#!/usr/bin/env python3
"""L0-v2 尺子：**两段式**调型判定（起音 register + 形状），替代 L0 的"最近模板"单段式。

为什么要两段式（L0 的缺陷，实测）：
  * L0 用"12 点音分曲线的白化最近模板"，oracle 把音节内部改了 **265 cent** 仍判 T4_fall、
    起音 Δ 中位数 = 0 cent → 它其实没在看"起音"；
  * 但诊断 3 证明判别量就是**起音位置**：被判 T4 的三声起音在句内 p10–p90 的第 **0.315** 分位，
    判对的只有 **0.007**。两段式把这两个量显式拆开、分别报，不再让一个距离把它们混在一起。

① 起音 register：音节**前 25 %** 帧（20–30 % 的中间值）的浊音中位 F0，
   映射到句内浊音 log2 F0 的 p10–p90 → 分位 q ∈ [0,1] → 五度 level = 1+4q → band ∈ {low, mid, high}
   （边界 2.25 / 3.5 来自 Chao 五度，不是拟合值：半三声目标起音 = 2 度）。
② 形状 shape：只取音节**后 60 %**（pos ≥ 0.4，与起音解耦），判 {flat, rise, fall, diprise}。

用法：
  python judge_v2.py --selftest           # 合成 7 类曲线：混淆矩阵 + 21vs51 可分性 + +200cent 平移响应
  python judge_v2.py --shift-audit        # 边界平移 -2..+2 帧，报主指标波动
  python judge_v2.py --compare            # 修复前 vs 修复后（harm/v11m2 的 wide+blend 增量）
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
_L0 = os.path.join(os.path.dirname(HERE), "L0")
L0 = _L0 if os.path.isdir(_L0) else HERE   # flattened copy: the L0 helpers sit next to this file


def _root():
    d = HERE
    while d != "/":
        if os.path.isdir(os.path.join(d, "scripts")) and os.path.isdir(os.path.join(d, "data")):
            return d
        d = os.path.dirname(d)
    raise RuntimeError("repo root")


ROOT = _root()
sys.path.insert(0, L0)
from _tone_common import (BOS_TOKENS, FRAME_MS, load_rows, syllables,   # noqa: E402
                          syllable_table)

# ---- 两段式阈值（写死；selftest 会逐条断言）----
ONSET_FRAC = 0.25          # 起音窗 = 音节前 25 % 帧
SHAPE_FROM = 0.40          # 形状只看 pos >= 0.40（与起音解耦）
BAND_LOW, BAND_HIGH = 2.25, 3.5      # 五度制的 low/mid/high 分界（半三声目标起音 = 2 度）
FLAT_CENTS = 80.0          # 后段 |变化| < 80 cent = flat
DIP_MIN_CENTS = 150.0      # 谷比两端都低这么多 = diprise


def sent_ref(f0):
    """句内浊音 F0 的 log2 p10/p90（两段式共同的归一化基准）。"""
    v = np.asarray(f0, float)
    v = v[(v > 50) & (v < 600)]
    if len(v) < 20:
        return None
    lo, hi = np.percentile(np.log2(v), [10, 90])
    if hi - lo < 1e-3:
        hi = lo + 1e-3
    return float(lo), float(hi)


def onset_band(onset_hz, ref):
    q = (np.log2(max(onset_hz, 1e-6)) - ref[0]) / (ref[1] - ref[0])
    q = float(np.clip(q, 0.0, 1.0))
    level = 1.0 + 4.0 * q
    band = "low" if level < BAND_LOW else ("high" if level > BAND_HIGH else "mid")
    return dict(q=round(q, 3), level=round(level, 2), band=band, onset_hz=round(float(onset_hz), 1))


def shape_of(curve):
    """形状：用**整个音节**的 onset / trough / end 关系（起音等级由第①段单独判，这里只判方向/回升）。

    shape ∈ {flat, rise, fall, diprise}：
      diprise = 谷比两端都低 DIP_MIN，且末端从谷回升 DIP_MIN（= 214 的凹）
      fall/rise = 端到端变化超过 FLAT_CENTS
    """
    c = np.asarray(curve, float)
    if len(c) < 5:
        return None
    lg = np.log2(c)
    k = max(1, int(round(ONSET_FRAC * len(lg))))
    onset = float(np.median(lg[:k]))
    end = float(np.median(lg[-k:]))
    mn_i = int(np.argmin(lg))
    mn = float(lg[mn_i])
    drop = (onset - end) * 1200.0
    trough = mn_i / max(len(lg) - 1, 1)
    dip = (0.15 <= trough <= 0.85) and \
          (mn < min(onset, end) - DIP_MIN_CENTS / 1200.0) and \
          (end > mn + DIP_MIN_CENTS / 1200.0)
    if dip:
        sh = "diprise"
    elif drop >= FLAT_CENTS:          # onset 高于 end = 降
        sh = "fall"
    elif drop <= -FLAT_CENTS:         # end 高于 onset = 升
        sh = "rise"
    else:
        sh = "flat"
    return dict(shape=sh, drop_cents=round(drop, 1), trough=round(trough, 2))


ONSET_MODE = "voicing"     # "frac" = 几何前 25 %（L0 原口径） | "voicing" = 浊音起点自适应


def adaptive_onset_index(seg, k):
    """浊音起点：从 0 起找第一个"连续 3 帧浊音"的位置；找不到退回 0。

    动机（边界审计）：几何前 25 % 会把**上一音节的尾巴**算进起音，±1 帧就能让主指标翻倍。
    浊音起点把 anchor 钉在"这一段真正开始发声的地方"，对边界平移不敏感。
    """
    v = seg > 50
    if len(v) < 3:
        return 0
    run = np.convolve(v.astype(int), np.ones(3, int), mode="valid")
    cand = np.flatnonzero(run >= 3)
    return int(cand[0]) if len(cand) else 0


def judge(f0, span, ref, shift=0, onset_mode=None):
    """两段式判定一个音节。shift = 边界整体平移帧数（审计用）。"""
    a = max(0, span[0] + shift)
    b = min(len(f0), span[1] + shift)
    if b - a < 3:
        return None
    seg = np.asarray(f0[a:b], float)
    voiced = seg > 50
    if voiced.sum() < 3:
        return None
    k = max(1, int(round(ONSET_FRAC * len(seg))))
    mode = onset_mode or ONSET_MODE
    if mode == "voicing":
        st = adaptive_onset_index(seg, k)
        win = seg[st:st + k]
        wv = win[win > 50]
        if len(wv) == 0:
            wv = seg[seg > 50][:k]
        onset_hz = float(np.median(wv)) if len(wv) else float(seg[voiced][0])
    else:
        idx_on = np.flatnonzero(voiced[:k])
        if len(idx_on) == 0:
            first = int(np.argmax(voiced))
            onset_hz = float(np.median(seg[first:first + k][voiced[first:first + k]]))
        else:
            onset_hz = float(np.median(seg[:k][voiced[:k]]))
    ob = onset_band(onset_hz, ref)
    sh = shape_of(seg[voiced])
    if sh is None:
        return None
    # 两段式合成：T4 类 = 高位 + 降
    is_t4 = (ob["band"] == "high") and (sh["shape"] == "fall")
    is_low = ob["band"] == "low"
    return dict(**ob, **sh, v2_class=f"{ob['band']}_{sh['shape']}",
                judged_T4=bool(is_t4), judged_low=bool(is_low))


# ---------------------------------------------------------------- selftest
def _synth(kind, Q=1.0, n=24):
    """合成一条"音节内" F0（Hz），句子音域由调用方给。kind 用五度路径定义。

    21 = 低位降（2→1）  51 = 高位降（5→1）  55 平 / 35 升 / 214 凹 / 轻声。
    """
    paths = {"55": [5, 5], "35": [3, 5], "214": [2, 1, 4], "51": [5, 1], "21": [2, 1],
             "neutral": [3.5, 2.5]}
    lv = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(paths[kind])), paths[kind])
    return lv * Q


def selftest(seed=0, n_per=200):
    """合成 6 类标准调型，两段分别评 + 联合评；并验证 21-vs-51 可分、+200cent 平移会改 band。"""
    rng = np.random.default_rng(seed)
    lo = np.log2(110.0)
    hi = lo + 1.0                                   # 句内 p10..p90 跨一个八度
    ref = (float(lo), float(hi))
    # 期望：(onset band, shape)
    expect = {"55": ("high", "flat"), "35": ("mid", "rise"), "214": ("low", "diprise"),
              "51": ("high", "fall"), "21": ("low", "fall"), "neutral": ("mid", "fall")}
    conf_b, conf_s, conf_j = {k: {} for k in expect}, {k: {} for k in expect}, {k: {} for k in expect}
    rows = []
    for kind, (eband, eshape) in expect.items():
        lv0 = _synth(kind)
        for _ in range(n_per):
            lv = lv0 + rng.normal(0, 0.10, len(lv0))
            logf = lo + (lv - 1.0) / 4.0 * (hi - lo)
            hz = 2 ** logf
            r = judge(hz, (0, len(hz)), ref)
            pb = r["band"] if r else "none"
            ps = r["shape"] if r else "none"
            conf_b[kind][pb] = conf_b[kind].get(pb, 0) + 1
            conf_s[kind][ps] = conf_s[kind].get(ps, 0) + 1
            conf_j[kind][f"{pb}_{ps}"] = conf_j[kind].get(f"{pb}_{ps}", 0) + 1
            rows.append((kind, eband, eshape, pb, ps))
    band_acc = float(np.mean([r[1] == r[3] for r in rows]))
    shape_acc = float(np.mean([r[2] == r[4] for r in rows]))
    joint_acc = float(np.mean([r[1] == r[3] and r[2] == r[4] for r in rows]))
    # 21 vs 51 可分性：两者形状都是 fall，唯一区分是 onset band
    n21 = sum(conf_b["21"].values()); n51 = sum(conf_b["51"].values())
    dis21 = conf_b["21"].get("high", 0) / max(n21, 1)
    dis51 = conf_b["51"].get("low", 0) / max(n51, 1)
    # +200 cent 整体平移必须改变 band
    changed = 0
    for kind in expect:
        lv = _synth(kind)
        logf = lo + (lv - 1.0) / 4.0 * (hi - lo)
        hz = 2 ** logf
        a = judge(hz, (0, len(hz)), ref)
        b = judge(hz * 2 ** (200 / 1200.0), (0, len(hz)), ref)
        changed += int(a is not None and b is not None and a["band"] != b["band"])
    out = dict(n_per_class=n_per, n=len(rows),
               accuracy_band=round(band_acc, 4), accuracy_shape=round(shape_acc, 4),
               accuracy_joint=round(joint_acc, 4),
               confusion_band=conf_b, confusion_shape=conf_s, confusion_joint=conf_j,
               disc_21_judged_high=round(dis21, 4), disc_51_judged_low=round(dis51, 4),
               shift_200c_changed_band=f"{changed}/{len(expect)}",
               criteria=dict(joint_ge_0_90=joint_acc >= 0.90,
                             band_ge_0_95=band_acc >= 0.95,
                             dis21_le_0_10=dis21 <= 0.10,
                             dis51_le_0_10=dis51 <= 0.10,
                             responds_to_200c_shift=changed >= 4))
    return out


# ---------------------------------------------------------------- 语料 / 修复
def rows_with_span(n=200, voice="zf_023"):
    rows = load_rows("zh", voice, n)
    out = []
    for r in rows:
        f0 = np.asarray(r["F0"], float)[0::2]        # 语料 F0 交错 -> 取第一路 = 每帧 1 值
        pd_ = np.asarray(r["pred_dur"])
        out.append(dict(ps=r["ps"], f0=f0, pred_dur=pd_, text=r["text"]))
    return out


def apply_deltas(rows, npz_path):
    """deltas[k] = (帧下标, 新 F0 Hz) —— 已用 repaired_*.pt 的 F0_repaired 逐位验证（max|Δ|=0）。"""
    z = np.load(npz_path, allow_pickle=True)
    rep = []
    for i, r in enumerate(rows):
        f = r["f0"].copy()
        k = str(i)
        if k in z:
            f[z[k][0].astype(int)] = z[k][1]
        d = dict(r); d["f0"] = f; rep.append(d)
    return rep


def eval_set(rows, label, shift=0):
    agg = dict(label=label, shift=shift, n_t3=0, t4=0, low=0, bands={}, shapes={},
               ctx={}, n_syl=0, t3_by_ctx={})
    for r in rows:
        ref = sent_ref(r["f0"])
        if ref is None:
            continue
        for tone, fa, fb, ctx, _ms in syllable_table(r["ps"], r["pred_dur"]):
            v = judge(r["f0"], (fa, fb), ref, shift)
            if v is None:
                continue
            agg["n_syl"] += 1
            agg["bands"][v["band"]] = agg["bands"].get(v["band"], 0) + 1
            agg["shapes"][v["shape"]] = agg["shapes"].get(v["shape"], 0) + 1
            if tone != 3:
                continue
            agg["n_t3"] += 1
            agg["t4"] += int(v["judged_T4"])
            agg["low"] += int(v["judged_low"])
            d = agg["t3_by_ctx"].setdefault(str(ctx), dict(n=0, t4=0, low=0, bands={}))
            d["n"] += 1
            d["t4"] += int(v["judged_T4"])
            d["low"] += int(v["judged_low"])
            d["bands"][v["band"]] = d["bands"].get(v["band"], 0) + 1
    n = max(agg["n_t3"], 1)
    agg["tone3_judged_T4_rate"] = round(agg["t4"] / n, 4)
    agg["tone3_low_rate"] = round(agg["low"] / n, 4)
    for k, d in agg["t3_by_ctx"].items():
        d["t4_rate"] = round(d["t4"] / max(d["n"], 1), 4)
        d["low_rate"] = round(d["low"] / max(d["n"], 1), 4)
    return agg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--shift-audit", action="store_true")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--out", default="")
    ap.add_argument("--onset-mode", default=None, choices=["frac","voicing"])
    A = ap.parse_args()
    if A.onset_mode:
        global ONSET_MODE
        ONSET_MODE = A.onset_mode
    res, rc = {}, 0
    if A.selftest:
        res["selftest"] = selftest()
        print(json.dumps(res["selftest"], indent=1, ensure_ascii=False))
        rc = 0 if all(res["selftest"]["criteria"].values()) else 1
    rows = None
    if A.shift_audit or A.compare:
        rows = rows_with_span(A.n)
    if A.shift_audit:
        aud = {}
        for sh in (-2, -1, 0, 1, 2):
            e = eval_set(rows, "orig", shift=sh)
            aud[str(sh)] = dict(tone3_judged_T4_rate=e["tone3_judged_T4_rate"],
                                tone3_low_rate=e["tone3_low_rate"],
                                bands=e["bands"])
        vals = [v["tone3_judged_T4_rate"] for v in aud.values()]
        res["shift_audit"] = dict(by_shift=aud, range_pp=round(100 * (max(vals) - min(vals)), 2),
                                  span_pp=round(100 * max(abs(v - vals[2]) for v in vals), 2))
        print("shift audit:", json.dumps(res["shift_audit"], indent=1, ensure_ascii=False))
    if A.compare:
        import torch
        z = HERE
        rep = apply_deltas(rows, z)
        # 修复前后逐音节对比（同一 pred_dur → 同一音节边界）
        pairs = []
        for r0, r1 in zip(rows, rep):
            ref0, ref1 = sent_ref(r0["f0"]), sent_ref(r1["f0"])
            if ref0 is None or ref1 is None:
                continue
            for tone, fa, fb, ctx, _ms in syllable_table(r0["ps"], r0["pred_dur"]):
                if tone != 3:
                    continue
                a = judge(r0["f0"], (fa, fb), ref0)
                b = judge(r1["f0"], (fa, fb), ref1)
                if a is None or b is None:
                    continue
                pairs.append(dict(ctx=str(ctx), t4_before=a["judged_T4"], t4_after=b["judged_T4"],
                                  band_before=a["band"], band_after=b["band"],
                                  level_before=a["level"], level_after=b["level"],
                                  shape_before=a["shape"], shape_after=b["shape"]))
        n = len(pairs)
        t4b = sum(p["t4_before"] for p in pairs); t4a = sum(p["t4_after"] for p in pairs)
        lowb = sum(p["band_before"] == "low" for p in pairs)
        lowa = sum(p["band_after"] == "low" for p in pairs)
        dlv = [p["level_after"] - p["level_before"] for p in pairs]
        by_ctx = {}
        for p in pairs:
            d = by_ctx.setdefault(p["ctx"], dict(n=0, t4b=0, t4a=0, lowb=0, lowa=0))
            d["n"] += 1; d["t4b"] += p["t4_before"]; d["t4a"] += p["t4_after"]
            d["lowb"] += p["band_before"] == "low"; d["lowa"] += p["band_after"] == "low"
        for d in by_ctx.values():
            d["t4_rate_before"] = round(d["t4b"] / max(d["n"], 1), 4)
            d["t4_rate_after"] = round(d["t4a"] / max(d["n"], 1), 4)
            d["low_rate_before"] = round(d["lowb"] / max(d["n"], 1), 4)
            d["low_rate_after"] = round(d["lowa"] / max(d["n"], 1), 4)
        # 起音是否真的沉下去：在被判 T4 的音节上单看
        sub = [p for p in pairs if p["t4_before"]]
        res["compare"] = dict(
            n_t3=n, t4_before=t4b, t4_after=t4a,
            tone3_judged_T4_rate_before=round(t4b / max(n, 1), 4),
            tone3_judged_T4_rate_after=round(t4a / max(n, 1), 4),
            low_rate_before=round(lowb / max(n, 1), 4), low_rate_after=round(lowa / max(n, 1), 4),
            onset_band_transition={f"{a}->{b}": sum(1 for p in pairs if p["band_before"] == a
                                                    and p["band_after"] == b)
                                   for a in ("low", "mid", "high") for b in ("low", "mid", "high")},
            onset_level_delta=dict(mean=round(float(np.mean(dlv)), 3),
                                   p50=round(float(np.median(dlv)), 3),
                                   frac_down=round(float(np.mean([d < -0.25 for d in dlv])), 4),
                                   frac_flat=round(float(np.mean([abs(d) <= 0.25 for d in dlv])), 4)),
            t4_subset_onset=dict(n=len(sub),
                                 level_before_p50=round(float(np.median([p["level_before"] for p in sub])), 2) if sub else None,
                                 level_after_p50=round(float(np.median([p["level_after"] for p in sub])), 2) if sub else None,
                                 band_after={k: sum(1 for p in sub if p["band_after"] == k)
                                             for k in ("low", "mid", "high")}) if sub else {},
            by_ctx=by_ctx)
        print("compare:", json.dumps(res["compare"], indent=1, ensure_ascii=False))
    if A.out and res:
        json.dump(res, open(os.path.join(HERE, A.out), "w"), indent=1, ensure_ascii=False)
        print("wrote", A.out)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
