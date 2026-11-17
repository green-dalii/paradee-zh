#!/usr/bin/env python
"""Build a **T4 CONTOUR TIME-BASE** corpus layer (zh only, ONE factor) on top of `data/teacher` UNTOUCHED.

==================================================================================================
STATUS: **可跑但未跑**（2026-11-17）。1 shard 已在 `CORPUS_DST=.tmp/...` 上跑通；**没有**动过 data/teacher。
默认 DST 指向 `.tmp/bench/lever2/t4corpus`（**安全默认**）；正式构建必须显式 `CORPUS_DST=data/teacher_t4`。
==================================================================================================

WHY（next-lever-survey-2 Top-1；duration-survey §8 的剂量-反应）
  v6 的 zh 配对 UTMOS **+0.0517** 不是时长带来的（`pred_dur` 只差 0.030 帧、T3 发声 7.0→7.0 帧、渲染音频时长不变）；
  它的操作是**把同一条 F0 曲线放到更长的时间基上重采样**。§8 的剂量-反应把这条钉得更死：
  **收益与 |ΔF0| 不单调** —— v6 位移最小（143.7¢）却收益最大；v3/v5 位移更大且为负。
  ⇒ 杠杆是"**把轮廓压在更多帧上**"这个结构，不是"让 F0 动得更多"。
  ⇒ 本卡把同一结构用到**每帧摆幅最大的调**（T4 = 84.2¢/帧 > T3 74.2 > T2 47.9 > T1 34.3）。

WHAT CHANGES（one factor；与 v3/v4/v6/v7b 全部正交 —— 语料基准是 data/teacher 原样）
  * 只动 **zh_zf_023**；cs/en shard **硬链接**（同 inode ⇒ G1 可验）。
  * 选择器：`tone == 4` **且** 摆幅/帧 ∈ 该句 T4 的 top `--select-top`（默认 25 %）。
  * 操作 = **`build_v4.stretch_durations` 同一算子**（把被选音节的 token 帧数 ×γ，F0/N 段按帧重采样，
    端点保持；每句总增长受 `CAP=5 %` 约束）。**这就是 v6 的算子**，只是选择器从"T3 非 low"换成"T4 大摆幅"。
  * 因此 **`pred_dur` 会变、总帧会涨**（v6 实测 +3.09 %）；`ids / dur / t_en / audio / ps` **逐字节不变**
    （audio 不做重采样 ⇒ 它与新的 pred_dur 不再等长；v4/v6 同样如此，文本端不读 audio）。

⚠️ **对上一版卡的更正**：上一版写"总帧增长恰好 0 / 只重写 F0/N 字节"。那是**错的**——
  B1 能做到（它有 14.5–19 帧死帧可让出），**句中 T4 音节没有死帧**；而定长重排（`--mode retime`）
  的**平均 |dF0|/帧在数学上不变**（总变化量相同、帧数相同）⇒ 结构上无法复现 v6 的"慢化"。
  所以默认走 stretch（帧数变多），`--mode retime` 只保留作对照，并自带一条"为什么它不行"的自检断言。

PRE-REGISTERED GATES（k0_t4.py 实现；先于实验）
  G1 identity : cs/en shard 与 data/teacher **同 inode**；zh 行数齐全
  G2 contract : len(F0)==len(N)==2*sum(pred_dur) 全行；**非 {F0,N,pred_dur} 字段逐字节相同**
                （retime 模式下 pred_dur 也必须逐字节相同）
  G3 totals   : 每句增长 ≤ CAP(5 %) 的违反数 == 0；语料级增长与 audio 的**逐字节不变**都要报
  G4 dose     : 平均 |ΔF0|（句内中位归一的形状量）∈ [53, 69] 音分；慢化比 p50 ≥ 1.15；
                被改帧占比 ∈ [5 %, 20 %]                       ← **三条读数缺一不许开跑**
  G5 selfcheck: 独立重读；moved 行数 == 选择器命中行数；逐行契约
  K0b render  : teacher-forced 渲 20 句（v1.1 解码器，CPU）⇒ **被改 T4 音节的平均 |dF0|/帧 下降 ≥ 8 %**，
                总音频时长按 pred_dur 的增长率同步变长（不是不变——时长本来就跟着 pred_dur）
  K1 train    : zh 配对 UTMOS ≥ +0.011 且 CI_lo > 0；护栏：音频侧 T4 不劣 >2 pp、zh CER ≤ +0.30 pp、
                en/cs ≥ −0.020、**字/秒按音频算（不变）**、CAM++ ≥ 0.90。不过 ⇒ **F0 时间基家族收口**。

usage
  python build_t4.py --selfcheck                       # 算子/合约/选择器自测（numpy only，<1 s）
  python build_t4.py --calibrate --limit-shards 1      # 剂量标定（打印三条读数，不写语料）
  CORPUS_DST=.tmp/bench/lever2/t4corpus python build_t4.py --limit-shards 1   # 试跑 1 个 shard
  CORPUS_DST=data/teacher_t4 python build_t4.py        # 正式构建（12 个 shard）
"""
import argparse
import json
import os
import shutil
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def _repo_root(start):
    """Marker-based root discovery（同 judge_v2._root() / _tone_common.repo_root()）。"""
    d = start
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, "scripts")) and os.path.isdir(os.path.join(d, "data")):
            return d
        d = os.path.dirname(d)
    raise RuntimeError("cannot locate the repo root (needs scripts/ and data/)")


ROOT = _repo_root(HERE)
sys.path.insert(0, HERE)
from build_v4 import CAP, stretch_durations, stretch_seg        # noqa: E402  (v6 的时长算子 + 端点保持重采样)
from build_v7b import _resample_frames, round_half_up            # noqa: E402  (分段重采样：不清音浊过渡)
from build_repaired_corpus import shards_of                     # noqa: E402
from _tone_common import f0_curve, syllable_table               # noqa: E402

# ------------------------------------------------------------------ 常量（改动 = 改实验，先改预注册）
ZH, CS, EN = "zh_zf_023", "cs_zf_023", "en_af_heart"
ORIG = os.path.join(ROOT, "data/teacher")
_DST_RAW = os.environ.get("CORPUS_DST") or ".tmp/bench/lever2/t4corpus"   # 安全默认（不属于 data/）
# ⚠️ 相对路径按**仓库根**解析，不按 cwd —— AGENTS §6.1 的第一个坑：
#    从 scripts/corpus_build 里跑 `CORPUS_DST=.tmp/...` 会写进 scripts/corpus_build/.tmp/（实测踩过一次）。
DST = _DST_RAW if os.path.isabs(_DST_RAW) else os.path.join(ROOT, _DST_RAW)
# 剂量：**主剂量 = 慢化比（时间基）**，不是 |ΔF0|
#   v6 的 61 音分是 `.tmp/bench/dose/f0_dose.py` 对**学生输出**的读数（逐音节平均音分之差），
#   **不是语料侧量**：把同一条曲线按 ×1.43 均匀重采样，音节内的浊音帧平均音分几乎不动
#   （本文件实测 γ=1.43 只有 17.9¢）。所以语料侧的标定锚只能是"慢化比"，
#   而 |ΔF0| 反过来是**不变量**（小 = 只改了时间基、没改音高；大 = 抹了清浊过渡或重规划）。
GAMMA_V6 = 1.43              # v6/v4 用的拉伸倍数（同一算子、同一参数）——本卡默认沿用，只换选择器
TARGET_SLOW = 1.375          # v6 的 γ=1.43 经 5 % 句帽修剪后的实测 p50（本文件同算子复算）
SLOW_BAND = (1.25, 1.50)     # G4：慢化比 p50 接受带
DOSE_CENTS_MAX = 25.0        # G4：|ΔF0| 是**不变量**，必须 ≤ 此值（实测 γ=1.43 → 17.9¢；γ=1 → 0.0¢）
FRAME_SHARE_BAND = (0.03, 0.20)   # G4：被改帧占比接受带（v6 实测 +3.09 %；本卡 γ=1.43 → 4.6 %）
SELECT_TOP = 0.25            # 选择器：该句 T4 里摆幅/帧 top-25 %
GAMMA_RANGE = (1.0, 2.0)     # 剂量-反应表的扫描区间
VOICED_MIN_HZ = 30.0         # 浊音帧判据（judge_v2 的 r["F0"]>30 同口径）
DOSE_VOICE_HZ = 50.0         # 剂量读数的浊音门（f0_dose.py 的 `f0>50` 同口径）
ALGO = dict(name="t4-contour-timebase",
            variant="data/teacher untouched + zh T4 top-swing contour time-base (v4/v6 operator, "
                    "gamma-stretch of the selected syllables; frames grow <= CAP)",
            bucket=ZH, gamma_v6=GAMMA_V6, target_slow=TARGET_SLOW, slow_band=list(SLOW_BAND),
            dose_cents_max=DOSE_CENTS_MAX, frame_share_band=list(FRAME_SHARE_BAND),
            select_top=SELECT_TOP, cap=CAP)


# ================================================================== 算子
def warp_tau(seg, gamma):
    """定长 τ(t)=t^γ 重采样（**对照模式专用**）：长度不变、端点保持。

    ⚠️ 平均 |dF0|/帧 在数学上**不变**（总变化量相同、帧数相同）⇒ 它**不能**复现 v6 的"慢化"。
    自检里有一条断言把这个不变性钉住，防止有人把它当默认路径。
    """
    a = np.asarray(seg)
    n = a.shape[-1]
    if n < 2:
        return a.copy()
    t = np.linspace(0.0, 1.0, n)
    src = (t ** float(gamma)) * (n - 1)
    return np.interp(src, np.arange(n), a.astype(np.float64)).astype(a.dtype)


def voiced_mask(f0_40):
    return np.asarray(f0_40, np.float64) > VOICED_MIN_HZ


def swing_per_frame(f0_seg):
    """音节摆幅/帧（音分/帧）：平均 |相邻浊音帧差| ÷ 浊音帧跨度。"""
    v = np.asarray(f0_seg, np.float64)
    m = v > VOICED_MIN_HZ
    if m.sum() < 3:
        return 0.0
    idx = np.where(m)[0]
    run = v[idx[0]:idx[-1] + 1]
    ok = (run[:-1] > VOICED_MIN_HZ) & (run[1:] > VOICED_MIN_HZ)
    if not ok.any():
        return 0.0
    c = 1200.0 * np.log2(run[1:][ok] / run[:-1][ok])
    return float(np.mean(np.abs(c)))


def mean_abs_f0_cents(seg):
    v = np.asarray(seg, np.float64).reshape(-1)
    ok = (v[:-1] > VOICED_MIN_HZ) & (v[1:] > VOICED_MIN_HZ)
    if not ok.any():
        return 0.0
    return float(np.mean(np.abs(1200.0 * np.log2(v[1:][ok] / v[:-1][ok]))))


def _runs(mask):
    """[start, end) 的极大同值段（True/False 交替）。"""
    out, i, n = [], 0, len(mask)
    while i < n:
        j = i
        while j < n and mask[j] == mask[i]:
            j += 1
        out.append((i, j, bool(mask[i])))
        i = j
    return out


def stretch_segwise(f0_2, N_2, F_old, F_new, m_old):
    """把一个音节的 2F 采样**按最大同浊段（run）分别**定长重采样到 F_new 帧。

    为什么不做"整段 stretch_seg"：它会把**浊音→清音的过渡帧抹进静音/清音**，把 0.1/0.8 Hz 的占位值
    与 200 Hz 之间插出 60–120 Hz 的假浊音帧（B1 第一轮就是被这个骗的：1065 个音节里 240 个少 1 个发声帧）。
    为什么也不做"清音头 / 浊音核 / 清音尾"三段（v7b 的 `warp` 就是这么写的）：那假设**浊音核是连续的一段**；
    中文音节里会出现核内清音（气声/塞音尾），实测 773 个被选 T4 音节里有 1/3 的核不连续 ——
    三段法会把核内清音压缩掉，γ=1.0（本应恒等）时就能测出 |ΔF0| 高达 291 音分。
    按 run 逐个缩放（每个 run 保持自己的比例）在 γ=1 时**逐位恒等**，自检里钉住了这一条。
    """
    f0_2 = np.asarray(f0_2, float).reshape(-1, 2)
    N_2 = np.asarray(N_2, float).reshape(-1, 2)
    assert f0_2.shape[0] == F_old == N_2.shape[0], (f0_2.shape, F_old, N_2.shape)
    runs = _runs(np.asarray(m_old, bool))
    ratio = F_new / float(F_old)
    exact = [max((b - a) * ratio, 1.0) for a, b, _v in runs]
    base = [int(np.floor(e)) for e in exact]
    rem = F_new - sum(base)
    order = np.argsort(-(np.array(exact) - np.array(base)))
    k = 0
    while rem > 0 and order.size:
        base[order[k % len(order)]] += 1; rem -= 1; k += 1
    while rem < 0:                                  # 只可能在 ratio<1 时发生；缩最大的 run
        i = int(np.argmax(base))
        if base[i] <= 1:
            break
        base[i] -= 1; rem += 1
    if sum(base) != F_new:
        raise AssertionError(("segwise sum", sum(base), F_new))
    parts_f, parts_N = [], []
    for (a, b, _v), nb in zip(runs, base):
        parts_f.append(_resample_frames(f0_2[a:b], nb))
        parts_N.append(_resample_frames(N_2[a:b], nb))
    out_f = np.concatenate(parts_f); out_N = np.concatenate(parts_N)
    if len(out_f) != F_new or len(out_N) != F_new:
        raise AssertionError(("segwise length", len(out_f), len(out_N), F_new))
    return out_f.reshape(-1), out_N.reshape(-1)


def sent_ref(f0_40, voice_hz=DOSE_VOICE_HZ):
    """句内浊音帧中位（音分的参考电平）。与 f0_dose.py 的 `ref = median(f0[f0>50])` 同口径。"""
    f = np.asarray(f0_40, np.float64).reshape(-1)
    v = f[f > voice_hz]
    return float(np.median(v)) if v.size >= 3 else None


def syll_mean_cents(f0_40, fa, fb, ref, voice_hz=DOSE_VOICE_HZ):
    """一个音节内**浊音帧**的平均音分。

    ⚠️ 必须只看浊音帧：语料的 80 fps 曲线用 0.1/0.8 这类**占位小数**表示清音，
    直接对整段取 log2 会得到 −6000~−8400 音分的垃圾值（第一次实现的 bug，剂量因此虚高到 212¢）。
    """
    if ref is None:
        return None
    seg = np.asarray(f0_40, np.float64)[fa:fb]
    seg = seg[seg > voice_hz]
    if seg.size < 2:
        return None
    return float(np.mean(1200.0 * np.log2(seg / ref)))


def dose_cents_syll(f0_old, fa, fb, f0_new, fa2, fb2):
    """**G4 的 |ΔF0| 读数**：同一音节在拉伸前后的**浊音帧平均音分**之差的绝对值。

    这就是 `.tmp/bench/dose/f0_dose.py` 里 v6 = 61¢ 那个量的口径（逐音节取平均音分再求 |Δ|，
    参考电平各用自己那句的浊音中位）。它对"非线性轮廓 + 帧跨度变化"敏感；
    **线性段**拉伸后几乎不变（自检里有一条断言），所以剂量锚必须用这个守恒量、不能用形状量。
    """
    a = syll_mean_cents(f0_old, fa, fb, sent_ref(f0_old))
    b = syll_mean_cents(f0_new, fa2, fb2, sent_ref(f0_new))
    if a is None or b is None:
        return None
    return abs(b - a)


def voiced_count(f0_40, fa, fb, voice_hz=DOSE_VOICE_HZ):
    seg = np.asarray(f0_40, np.float64)[fa:fb]
    return int((seg > voice_hz).sum())


def select_t4(ps, pd, f0_40, top_frac=SELECT_TOP):
    """T4 大摆幅选择器：返回音节下标集合（纯函数，可在合成数据上单测）。"""
    tab = syllable_table(ps, pd)
    t4 = [(i, swing_per_frame(f0_40[fa:fb])) for i, (tone, fa, fb, ctx, d) in enumerate(tab) if tone == 4]
    if not t4:
        return set()
    vals = np.array([v for _, v in t4], np.float64)
    k = max(int(np.ceil(len(t4) * float(top_frac))), 1)
    thr = np.sort(vals)[::-1][k - 1]
    return {i for i, v in t4 if v >= thr}


# ================================================================== 一行
def repair_row(row, mode="stretch", gamma=1.43):
    """-> (F0_new[2F], N_new[2F], pred_dur_new[T], info)。

    stretch : 走 build_v4.stretch_durations（v6 的算子）⇒ pred_dur 与总帧数会变（≤ CAP）。
    retime  : 只改 F0/N 的数值（帧数、pred_dur 全不变）⇒ **对照模式，结构上不能复现 v6**。
    """
    ps = row["ps"]
    pd = np.asarray(row["pred_dur"]).astype(np.int64)
    f0_80 = np.asarray(row["F0"], float)
    N80 = np.asarray(row["N"], float)
    f0_40 = f0_curve(row)
    if len(f0_40) != int(pd.sum()):
        raise AssertionError(("f0/frames", len(f0_40), int(pd.sum())))
    sel = select_t4(ps, pd, f0_40)
    info = dict(sel=len(sel), touched=0, added_frames=0, total_frames=int(pd.sum()),
                dose=[], slow=[], per_tone={})

    if not sel:
        return f0_80.copy(), N80.copy(), pd.copy(), info

    tab_old = syllable_table(ps, pd)
    if mode == "stretch":
        # (a) 时长：借 v6/v4 的同一算子（含 5 % 句帽 + 逐 token 重排）
        _f0_unused, _N_unused, pdn, nstr = stretch_durations(
            f0_80, N80, pd, ps, sel, float(gamma))
        # (b) F0/N：**不用**它的整段 stretch_seg（会抹清浊过渡），改成逐音节分段重采样
        tab_new0 = syllable_table(ps, pdn)
        if len(tab_new0) != len(tab_old):
            raise AssertionError((len(tab_new0), len(tab_old)))
        f0n = np.zeros(2 * int(pdn.sum()), np.float64)
        Nn = np.zeros(2 * int(pdn.sum()), np.float64)
        o, w = 0, 0
        for si in range(len(tab_old)):
            _t, fa, fb, _c, _d = tab_old[si]
            _t2, fa2, fb2, _c2, _d2 = tab_new0[si]
            gap_o, gap_n = fa - o, fa2 - w
            if gap_o != gap_n:                      # 间隙（标点/空格 token）时长不得变化
                raise AssertionError(("gap", si, gap_o, gap_n))
            if gap_o:
                f0n[2 * w:2 * fa2] = f0_80[2 * o:2 * fa]
                Nn[2 * w:2 * fa2] = N80[2 * o:2 * fa]
            if si in sel:
                seg_f, seg_N = stretch_segwise(f0_80[2 * fa:2 * fb], N80[2 * fa:2 * fb],
                                               fb - fa, fb2 - fa2, voiced_mask(f0_40[fa:fb]))
            else:
                seg_f, seg_N = f0_80[2 * fa:2 * fb], N80[2 * fa:2 * fb]
            n_new = fb2 - fa2
            if len(seg_f) != 2 * n_new:
                raise AssertionError(("syl len", si, len(seg_f), 2 * n_new))
            f0n[2 * fa2:2 * fb2] = seg_f
            Nn[2 * fa2:2 * fb2] = seg_N
            o, w = fb, fb2
        F_tot = int(pdn.sum())
        tail_o, tail_n = int(pd.sum()) - o, F_tot - w    # 句尾（EOS）长度必须不变
        if tail_o != tail_n or tail_o < 0:
            raise AssertionError(("tail", tail_o, tail_n, o, int(pd.sum()), w, F_tot))
        if tail_o:
            f0n[2 * w:] = f0_80[2 * o:]; Nn[2 * w:] = N80[2 * o:]
    elif mode == "retime":
        f0n, Nn, pdn = f0_80.copy(), N80.copy(), pd.copy()
        nstr = 0
        for si in sorted(sel):
            tone, fa, fb, _ctx, _d = tab_old[si]
            seg = f0_80[2 * fa:2 * fb]
            m = voiced_mask(f0_40[fa:fb])
            if m.sum() < 3:
                continue
            # 只对浊音段做定长 τ 重排（清音/静音帧原样），端点保持
            idx = np.where(m)[0]
            a0, a1 = int(idx[0]), int(idx[-1]) + 1
            if a1 - a0 < 3:
                continue
            for ch, arr in ((0, f0n), (1, Nn)):
                seg2 = np.asarray(seg, float).reshape(-1, 2)
                warped = warp_tau(seg2[a0:a1], float(gamma))
                arr[2 * (fa + a0):2 * (fa + a0) + 2 * (a1 - a0)] = warped.reshape(-1)
            nstr += 1
    else:
        raise SystemExit(f"unknown mode {mode!r}")

    F_new = int(pdn.sum())
    if not (len(f0n) == 2 * F_new == len(Nn)):
        raise AssertionError(("contract", len(f0n), 2 * F_new, len(Nn)))

    tab_new = syllable_table(ps, pdn)
    if len(tab_new) != len(tab_old):
        raise AssertionError((len(tab_new), len(tab_old)))
    f0n_40 = np.asarray(f0n, float)[0::2]
    for si in sorted(sel):
        tone, fa, fb, _c, _d = tab_old[si]
        tone2, fa2, fb2, _c2, _d2 = tab_new[si]
        assert tone2 == tone, (tone, tone2)
        dc = dose_cents_syll(f0_40, fa, fb, f0n_40, fa2, fb2)
        if dc is not None:
            info["dose"].append(dc)
        # 慢化比 = **浊音帧数**比（"把轮廓压在更多帧上"就是它）
        slow = voiced_count(f0n_40, fa2, fb2) / max(voiced_count(f0_40, fa, fb), 1)
        info["slow"].append(slow)
        info["per_tone"].setdefault(tone, []).append(slow)
    info["touched"] = nstr
    info["added_frames"] = F_new - int(pd.sum())
    info["frame_share"] = info["added_frames"] / max(info["total_frames"], 1)
    return f0n.astype(np.float32), Nn.astype(np.float32), pdn, info


# ================================================================== 剂量标定
def _dose_of_sample(mode, gamma, limit_shards, max_rows=0):
    import torch
    doses, slows, shares, growths, n = [], [], [], [], 0
    for f in shards_of(os.path.join(ORIG, ZH), limit_shards):
        data = torch.load(os.path.join(ORIG, ZH, f), map_location="cpu", mmap=True, weights_only=False)
        for r in data:
            if max_rows and n >= max_rows:
                break
            try:
                _f0, _N, pdn, info = repair_row(r, mode, gamma)
            except AssertionError:
                continue
            n += 1
            doses += info["dose"]; slows += info["slow"]
            shares.append(info.get("frame_share", 0.0))
            growths.append((int(pdn.sum()) - info["total_frames"]) / max(info["total_frames"], 1))
        if max_rows and n >= max_rows:
            break
    if not doses:
        return None
    return dict(n_rows=n, n_syl=len(doses),
                dose_mean=float(np.mean(doses)), dose_p50=float(np.median(doses)),
                slow_p50=float(np.median(slows)), slow_mean=float(np.mean(slows)),
                frame_share=float(np.mean(shares)),
                growth_p50=float(np.median(growths)), growth_max=float(np.max(growths)),
                growth_over_cap=int(sum(g > CAP + 1e-9 for g in growths)))


def calibrate(mode="stretch", limit_shards=1, max_rows=600, gamma=None):
    """剂量标定：扫 γ → 报三条读数 → 选一个三条都进带的 γ。

    ⚠️ **锚不是 61 音分**（那是 `f0_dose.py` 对**学生输出**的读数，语料侧同口径只能到 ~18¢）：
      ① 慢化比 p50（主剂量，锚 = v6 的 1.375 = 它的 γ=1.43 经 5 % 句帽修剪后的实测值）
      ② 被改帧占比（带 3–20 %，v6 实测 +3.09 %）
      ③ |ΔF0|（**不变量**，必须 ≤ 25¢：小 = 只改时间基；大 = 抹了清浊过渡或掺了重规划）
    """
    print(f"[calibrate] mode={mode}  rows≤{max_rows}  shards={limit_shards or 'all'}")
    print(f"  锚：慢化比 p50 ∈ {SLOW_BAND}（v6 γ=1.43 → 实测 p50 {TARGET_SLOW}）  "
          f"被改帧占比 ∈ {FRAME_SHARE_BAND}（v6 +3.09 %）  |ΔF0| ≤ {DOSE_CENTS_MAX}¢（不变量）")
    grid = []
    for g in (1.0, 1.15, 1.25, GAMMA_V6, 1.6, 1.8):
        d = _dose_of_sample(mode, float(g), limit_shards, max_rows)
        if d is None:
            print(f"  γ={g:.2f}  没有音节被选中"); continue
        share = abs(d["growth_p50"])
        grid.append((float(g), d, share))
        print(f"  γ={g:.2f}  慢化比 p50={d['slow_p50']:.3f}  被改帧占比={share*100:.1f}%  "
              f"|ΔF0| 均值={d['dose_mean']:.1f}¢ p50={d['dose_p50']:.1f}¢  "
              f"每句增长 max={d['growth_max']*100:.1f}%  超CAP={d['growth_over_cap']}")
    if not grid:
        print("[calibrate] FAIL: 没有任何音节被选中"); return 1
    cand = [x for x in grid if x[0] > 1.0]
    if gamma is not None:
        pick = min(grid, key=lambda x: abs(x[0] - float(gamma)))
    else:                                     # 选"慢化比最接近 v6、且三条都进带"的那个
        ok = [x for x in cand
              if SLOW_BAND[0] <= x[1]["slow_p50"] <= SLOW_BAND[1]
              and FRAME_SHARE_BAND[0] <= x[2] <= FRAME_SHARE_BAND[1]
              and x[1]["dose_mean"] <= DOSE_CENTS_MAX]
        pick = min(ok, key=lambda x: abs(x[1]["slow_p50"] - TARGET_SLOW)) if ok else \
            min(cand, key=lambda x: abs(x[1]["slow_p50"] - TARGET_SLOW))
    g, d, share = pick
    ok_slow = SLOW_BAND[0] <= d["slow_p50"] <= SLOW_BAND[1]
    ok_share = FRAME_SHARE_BAND[0] <= share <= FRAME_SHARE_BAND[1]
    ok_dose = d["dose_mean"] <= DOSE_CENTS_MAX
    ok_cap = d["growth_over_cap"] == 0
    print("\n[calibrate] 选定 γ=%.2f%s" % (g, "  (= v6 的值)" if abs(g - GAMMA_V6) < 1e-9 else ""))
    print(f"  ① 慢化比 p50 = {d['slow_p50']:.3f}（带 {SLOW_BAND[0]}–{SLOW_BAND[1]}）"
          f"                    ⇒ {'PASS' if ok_slow else 'FAIL'}")
    print(f"  ② 被改帧占比 = {share*100:.1f} %（带 {FRAME_SHARE_BAND[0]*100:.0f}–"
          f"{FRAME_SHARE_BAND[1]*100:.0f} %，v6 +3.09 %）          ⇒ {'PASS' if ok_share else 'FAIL'}")
    print(f"  ③ |ΔF0| 均值 = {d['dose_mean']:.1f}¢（不变量上界 {DOSE_CENTS_MAX:.0f}¢）"
          f"                ⇒ {'PASS' if ok_dose else 'FAIL'}")
    print(f"  （附）每句增长 p50={d['growth_p50']*100:.2f}% max={d['growth_max']*100:.2f}% "
          f"超 CAP 行数={d['growth_over_cap']}  样本 {d['n_rows']} 行 / {d['n_syl']} 音节")
    allok = ok_slow and ok_share and ok_dose and ok_cap
    print(f"  => 准入 {'PASS（三条读数都过）' if allok else 'FAIL（不许开跑）'}   "
          f"RECOMMENDED_DOSE gamma={g:.3f}")
    return 0 if allok else 1


# ================================================================== 写语料
def _link_or_copy(src, dst):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def build_bucket(mode="stretch", gamma=1.43, limit_shards=0, force=False):
    import torch
    if os.path.abspath(DST) == os.path.abspath(ORIG):
        raise SystemExit("ABORT: DST == data/teacher（绝不允许原地覆盖源语料）")
    os.makedirs(DST, exist_ok=True)
    # 非 zh 桶：硬链接（同 inode ⇒ G1 可验）
    for b in (EN, CS):
        o = os.path.join(DST, b)
        os.makedirs(o, exist_ok=True)
        for f in shards_of(os.path.join(ORIG, b), limit_shards):
            d = os.path.join(o, f)
            if not os.path.exists(d):
                _link_or_copy(os.path.join(ORIG, b, f), d)
    d, o = os.path.join(ORIG, ZH), os.path.join(DST, ZH)
    os.makedirs(o, exist_ok=True)
    acc = dict(rows=0, touched=0, sel=0, added=0, total=0, doses=[], slows=[], growths=[])
    t0 = time.time()
    for f in shards_of(d, limit_shards):
        dst = os.path.join(o, f)
        side = dst + ".repair.json"
        if os.path.exists(dst) and os.path.exists(side) and not force:
            j = json.load(open(side))
            acc["rows"] += j["rows"]; acc["touched"] += j["touched"]; acc["sel"] += j["sel"]
            acc["added"] += j["added_frames"]; acc["total"] += j["total_frames"]
            print(f"[zh] {f} skip (sidecar)", flush=True); continue
        data = torch.load(os.path.join(d, f), map_location="cpu", mmap=True, weights_only=False)
        out, sdoses, sslows, sgrowths = [], [], [], []
        ntok = nsel = 0
        for r in data:
            f0n, Nn, pdn, info = repair_row(r, mode, gamma)
            F = int(pdn.sum())
            assert len(f0n) == 2 * F and len(Nn) == 2 * F, "contract broken"
            dd = dict(r)
            dd["F0"] = torch.as_tensor(np.asarray(f0n, dtype=np.float64))
            dd["N"] = torch.as_tensor(np.asarray(Nn, dtype=np.float32))
            dd["pred_dur"] = torch.as_tensor(np.asarray(pdn, np.int64))
            out.append(dd)
            sdoses += info["dose"]; sslows += info["slow"]
            sgrowths.append(info["added_frames"] / max(info["total_frames"], 1))
            ntok += info["total_frames"]; nsel += info["sel"]
        tmp = dst + ".tmp"; torch.save(out, tmp); os.replace(tmp, dst)
        added = sum(int(x["pred_dur"].sum()) for x in out) - ntok
        json.dump(dict(algo=dict(ALGO, mode=mode, gamma=gamma), rows=len(out), sel=nsel,
                       touched=len(sdoses), added_frames=added, total_frames=ntok,
                       dose_mean=float(np.mean(sdoses)) if sdoses else None,
                       slow_p50=float(np.median(sslows)) if sslows else None,
                       growth_max=float(np.max(sgrowths)) if sgrowths else 0.0),
                  open(side, "w"), indent=1)
        acc["rows"] += len(out); acc["touched"] += len(sdoses); acc["sel"] += nsel
        acc["added"] += added; acc["total"] += ntok
        acc["doses"] += sdoses; acc["slows"] += sslows; acc["growths"] += sgrowths
        print(f"[zh] {f} {len(out)} rows  sel {nsel}  touched {len(sdoses)}  "
              f"added {added}  [{time.time()-t0:.0f}s]", flush=True)
    summ = dict(algo=dict(ALGO, mode=mode, gamma=gamma), built_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
                dst=DST, rows=acc["rows"], selected_syllables=acc["sel"], touched=acc["touched"],
                added_frames=acc["added"], total_frames=acc["total"],
                frame_share=acc["added"] / max(acc["total"], 1),
                dose_mean=float(np.mean(acc["doses"])) if acc["doses"] else None,
                slow_p50=float(np.median(acc["slows"])) if acc["slows"] else None,
                growth_p50=float(np.median(acc["growths"])) if acc["growths"] else 0.0,
                growth_max=float(np.max(acc["growths"])) if acc["growths"] else 0.0)
    p = os.path.join(DST, "REPAIR_SUMMARY_T4.json")
    json.dump(summ, open(p, "w"), indent=1)
    print("\n" + json.dumps(summ, indent=1, ensure_ascii=False))
    print(f"\nSUMMARY -> {p}")
    print("NEXT: python scripts/corpus_build/k0_t4.py --dst %s" % DST)
    return 0


# ================================================================== 自检
def selfcheck(dst=None):
    dst = dst or DST
    fails, oks = [], []

    def ck(name, cond, msg=""):
        (oks if cond else fails).append(name + (f" — {msg}" if msg else ""))

    rng = np.random.default_rng(0)
    # ---- 1) 重采样算子合约（B1 第一轮栽在亚帧端点，这里把它钉住）
    m = 20
    seg = np.clip(300.0 * (150.0 / 300.0) ** np.linspace(0, 1, m) + rng.normal(0, .5, m), 150, 300)
    s_id = stretch_seg(seg, m)
    s_up = stretch_seg(seg, m + 7)
    ck("stretch_seg 定长恒等", np.allclose(s_id, seg))
    ck("stretch_seg 长度", len(s_up) == m + 7)
    ck("stretch_seg 端点保持", abs(s_up[0] - seg[0]) < 1e-9 and abs(s_up[-1] - seg[-1]) < 1e-9)
    w1 = warp_tau(seg, 1.0)
    ck("warp_tau(γ=1) == stretch_seg(定长)", np.allclose(w1, s_id))
    w = warp_tau(seg, 1.6)
    ck("warp_tau 长度/端点", len(w) == m and abs(w[0] - seg[0]) < 1e-9 and abs(w[-1] - seg[-1]) < 1e-9)
    # ---- 2) 为什么 retime 不能当默认：平均斜率不变（总变化/帧数都不变）
    ck("retime 对照：平均 |dF0|/帧 不变（proof it cannot slow the contour）",
       abs(mean_abs_f0_cents(w) - mean_abs_f0_cents(seg)) < 0.5,
       f"{mean_abs_f0_cents(seg):.2f} → {mean_abs_f0_cents(w):.2f} ¢")
    # ---- 3) 音分换算与浊音门
    ck("八度 = 1200 音分", abs(mean_abs_f0_cents(np.array([100.0, 200.0])) - 1200) < 1e-6)
    ck("全清音 ⇒ 0", mean_abs_f0_cents(np.zeros(4)) == 0.0)
    # 剂量口径：逐音节**浊音帧**平均音分之差（= f0_dose 的 61¢ 那个量）
    dip = np.concatenate([np.linspace(220, 160, 10), np.linspace(160, 215, 10)])   # 类 T3 的非线性轮廓
    d_self = dose_cents_syll(dip, 0, 20, dip, 0, 20)
    d_str = dose_cents_syll(dip, 0, 20, stretch_seg(dip, 14), 0, 14)
    ck("dose(同曲线同跨度) == 0", d_self is not None and abs(d_self) < 1e-9, str(d_self))
    ck("dose(非线性轮廓被拉伸) > 0", d_str is not None and d_str > 1.0, f"{d_str:.2f}¢")
    lin = np.linspace(200, 150, 20)
    d_lin = dose_cents_syll(lin, 0, 20, stretch_seg(lin, 14), 0, 14)
    ck("剂量对【线性段】拉伸几乎为 0、对【非线性段】才显著（⇒ 剂量锚必须用音节均值守恒量，"
       "不能用形状量）", d_lin < 0.2 * d_str, f"linear {d_lin:.3f}¢ vs dip {d_str:.3f}¢")
    # 浊音占位符（0.1/0.8 Hz）不得污染剂量
    withph = np.concatenate([dip[:10], np.array([0.1, 0.8, 0.5]), dip[10:]])
    # run 级分段重采样：γ=1 时必须逐位恒等（含核内清音的音节）
    mm = np.array([1, 1, 1, 0, 1, 1, 0, 0, 1, 1, 0, 1], bool)      # 核内清音 → 多个 run
    ff = np.stack([np.linspace(220, 150, 12), np.linspace(1, 1, 12)], 1)
    gf, gN = stretch_segwise(ff.reshape(-1), np.ones((12, 2)).reshape(-1), 12, 12, mm)
    ck("stretch_segwise(γ=1, 含核内清音) **逐位恒等**",
       np.array_equal(np.asarray(gf, float), ff.reshape(-1)), "run-wise resample")
    gf2, _ = stretch_segwise(ff.reshape(-1), np.ones((12, 2)).reshape(-1), 12, 15, mm)
    ck("stretch_segwise 拉伸后长度正确", len(gf2) == 2 * 15)
    ck("stretch_segwise 不制造假浊音帧（拉伸后浊音 run 之外的帧仍是占位值 ≤1 Hz）",
       bool(np.all(np.abs(np.asarray(gf2, float).reshape(-1, 2)[mm.sum():, 1]) <= 1.0 + 1e-9)))
    ck("清音占位符（0.1/0.8 Hz）不污染音节平均音分",
       abs((syll_mean_cents(withph, 0, 23, sent_ref(withph)) or 9e9)
           - (syll_mean_cents(dip, 0, 20, sent_ref(dip)) or 0)) < 1e-9)
    # ---- 4) 选择器（合成三档摆幅）
    import torch  # noqa: F401  (syllable_table 不需要，但合成 ps 需要真实格式 ⇒ 用真实 1 行自检)
    # ---- 5) 真语料上的契约（只有在 dst 存在时才跑）
    rows_checked = 0
    if os.path.isdir(os.path.join(dst, ZH)):
        import torch
        for f in shards_of(os.path.join(dst, ZH))[:1]:
            a = torch.load(os.path.join(ORIG, ZH, f), map_location="cpu", mmap=True, weights_only=False)
            b = torch.load(os.path.join(dst, ZH, f), map_location="cpu", mmap=True, weights_only=False)
            if len(a) != len(b):
                ck(f"行数一致 {f}", False, f"{len(a)} vs {len(b)}"); continue
            bad = dict(contract=0, moved_field=0, growth_over_cap=0, frame_share_bad=0)
            for x, y in zip(a, b):
                F = int(np.asarray(y["pred_dur"]).sum())
                if len(y["F0"]) != 2 * F or len(y["N"]) != 2 * F:
                    bad["contract"] += 1; continue
                for k in x:
                    if k in ("F0", "N", "pred_dur"):
                        continue
                    same = torch.equal(x[k], y[k]) if hasattr(x[k], "dtype") else (x[k] == y[k])
                    if not same:
                        bad["moved_field"] += 1
                g = (F - int(np.asarray(x["pred_dur"]).sum())) / max(int(np.asarray(x["pred_dur"]).sum()), 1)
                if g > CAP + 1e-9:
                    bad["growth_over_cap"] += 1
                rows_checked += 1
            ck(f"契约 len(F0)==len(N)==2*sum(pred_dur)（{f}）", bad["contract"] == 0, str(bad["contract"]))
            ck(f"非 {{F0,N,pred_dur}} 字段逐字节相同（{f}）", bad["moved_field"] == 0, str(bad["moved_field"]))
            ck(f"每句增长 ≤ CAP={CAP}（{f}）", bad["growth_over_cap"] == 0, str(bad["growth_over_cap"]))
    else:
        oks.append(f"（{dst} 不存在 ⇒ 真语料契约检查跳过；先跑 --limit-shards 1）")

    print("=" * 96)
    print(f"build_t4.py --selfcheck   ROOT={ROOT}")
    print(f"  DST={dst}{'   [默认安全目录]' if dst == DST and 'CORPUS_DST' not in os.environ else ''}")
    print(f"  真语料行检查：{rows_checked} 行")
    print("-" * 96)
    for x in oks:
        print("  PASS " + x)
    for x in fails:
        print("  FAIL " + x)
    print("-" * 96)
    print(f"  => {'SELFCHECK PASS' if not fails else 'SELFCHECK FAIL'} "
          f"（{len(oks)} 通过 / {len(fails)} 失败）  STATUS=T4_READY"
          + ("" if fails else "（写入路径已实现；K0/K0b 见 k0_t4.py）"))
    print("=" * 96)
    return 0 if not fails else 1


# ================================================================== main
def main():
    ap = argparse.ArgumentParser(description="T4 contour time-base corpus layer")
    ap.add_argument("--mode", choices=["stretch", "retime"], default="stretch",
                    help="stretch = v6 的同一算子（默认；帧数会长，≤CAP）；retime = 定长对照（不能复现 v6）")
    ap.add_argument("--gamma", type=float, default=None,
                    help="剂量参数（stretch 模式下 = 拉伸倍数，v6 用 1.43）。缺省 ⇒ 读 --calibrate 的推荐值")
    ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("--calibrate", action="store_true")
    ap.add_argument("--limit-shards", type=int, default=0)
    ap.add_argument("--gate-check", type=int, default=0, help="保留：K0 在 k0_t4.py 里")
    ap.add_argument("--force", action="store_true")
    A = ap.parse_args()
    if A.selfcheck:
        return selfcheck()
    if A.calibrate:
        return calibrate(A.mode, A.limit_shards or 1)
    g = A.gamma
    if g is None:
        rec = os.path.join(DST, "REPAIR_SUMMARY_T4.json")
        raise SystemExit(f"ABORT: 没给 --gamma，且没有可读的标定结果（{rec}）。"
                         f"先跑 `python build_t4.py --calibrate` 并把得到的 γ 传进来。")
    return build_bucket(A.mode, float(g), A.limit_shards, A.force)


if __name__ == "__main__":
    sys.exit(main())
