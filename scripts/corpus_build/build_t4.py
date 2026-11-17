#!/usr/bin/env python
"""Build data/teacher_t4/ = data/teacher UNTOUCHED + **T4 CONTOUR TIME-BASE** layer (zh only, ONE factor).

==================================================================================================
STATUS: **SKELETON**（2026-11-17）。`--selfcheck` 可跑通并通过；**语料写入路径未实现**
（`--calibrate / --measure / --gate-check / 默认构建` 一律打印「未实现」并 exit 2）。
目的是让"决定要跑"到"真的跑"之间没有摩擦：算子与合约已经实现并自测，只剩选择器落盘与 K0。
==================================================================================================

WHY（reference/research/next-lever-survey-2.md Top-1；duration-survey.md §2 的 B2 行）
  v6 的 zh 配对 UTMOS **+0.0517** 已被证明**不是时长**带来的：`pred_dur` 只差 0.030 帧、T3 发声 7.0→7.0 帧、
  渲染音频时长不变，变的是 **T3 的 F0 曲线时间基**（T3 平均 |ΔF0| **61 音分**，同语料跨跑噪声 30–40 音分）。
  ⇒ 假设：把同一个"慢化"机制用到**每帧摆幅最大的调**（T4 = 84.2 音分/帧；T3 74.2 / T2 47.9 / T1 34.3）上，
     应当复现甚至超过 v6 的效应量。

WHAT CHANGES（one factor；必须与 v3/v4/v6/v7b 全部正交）
  * 语料基准 = `data/teacher` **原样**（不叠 F0 replan、不叠任何时长层、不叠边界层）；
  * 只动 **zh_zf_023**；cs/en shard **逐字节复制**（同 inode 或同 sha256）；
  * 被选音节：`tone == 4` **且** 该音节摆幅/帧 ∈ 该句 T4 的 top `--select-top`（默认 25 %）；
  * 改动 = **发声核内的曲线时间基重采样** τ(t)=t^γ（端点保持、**帧数不变**）；
  * **不动**：ids / pred_dur / dur / t_en / audio / **总帧数** / 字·秒分布 —— 逐字节不变。

WHY NOT `build_v4.stretch_durations`（重要，别改回去）
  它内部会改 `pd_new`（逐 token 重排时长 + 5 % 预算回收，build_v4.py:62-88）。v6 借它是因为 v6 的目标本来就是
  **改时长**。本卡的约束是"帧数一个都不动"，所以只能借 **`build_v4.stretch_seg`**（端点保持的定长重采样），
  并在其技术上加一个自定义采样网格（见 `warp_tau`）。`--selfcheck` 里有一条断言把两者钉在一起：
  **γ=1 时 `warp_tau` 必须逐位等于 `stretch_seg(seg, len(seg))`**。

PRE-REGISTERED GATES（判据先于实验；由 `k0_t4.py` 实现，本文件只列出）
  G1 identity : cs/en shard 与 data/teacher 同 inode；zh 12000 行齐全
  G2 contract : len(F0)==len(N)==2*sum(pred_dur) 全行；非 F0/N 字段逐个逐字节相同
  G3 totals   : 总帧增长**恰好 0**；字/秒 p5/p50/p95 与源**逐位相同**
  G4 dose     : 平均 |ΔF0| ∈ [53, 69] 音分（锚 = v6 的 61 ± 8）；被改音节慢化比中位 ≥ 1.15；
                被改帧占比 ∈ [5 %, 20 %]（v6 ≈ 12 %）
  G5 selfcheck: 独立重读 12000 行；moved 行数 == 选择器命中行数；逐行端点保持（首末帧 |Δ| < 1 音分）
  K0b render  : 新 F0/N 喂 v1.1 解码器 teacher-forced 渲 20 句 ⇒ T4 音节平均 |dF0|/帧 下降 ≥ 8 %，总时长不变
  K1 train    : zh 配对 UTMOS ≥ +0.011 且 CI_lo > 0；护栏：音频侧 T4 不劣 >2 pp、zh CER ≤ +0.30 pp、
                en/cs ≥ −0.020、字/秒 |Δ| ≤ 1 %、CAM++ ≥ 0.90。不过 ⇒ **F0 时间基家族收口**。

usage
  python build_t4.py --selfcheck          # 现在就跑（numpy only，<1 s）
  python build_t4.py --calibrate          # 未实现（剂量标定：二分 γ 使平均|ΔF0| 落在 61±8 音分）
  CORPUS_DST=/tmp/t4 python build_t4.py --limit-shards 1   # 未实现（正式构建）
"""
import argparse
import os
import sys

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
from build_v4 import stretch_seg                      # noqa: E402  (端点保持的定长重采样；本卡唯一复用的算子)
from _tone_common import syllable_table              # noqa: E402
from judge_v2 import sent_ref, judge as judge2        # noqa: E402

# ------------------------------------------------------------------ 常量（改动 = 改实验，先改预注册）
ZH = "zh_zf_023"
DST = os.environ.get("CORPUS_DST") or os.path.join(ROOT, "data/teacher_t4")
TARGET_CENTS = 61.0          # 剂量锚：v6 实测 T3 平均 |ΔF0|（duration-survey 结论 2）
TARGET_CENTS_TOL = 8.0       # G4 的接受带 ⇒ [53, 69]
SELECT_TOP = 0.25            # 选择器：该句 T4 里摆幅/帧 top-25 %
GAMMA_RANGE = (1.0, 3.0)     # τ(t)=t^γ 的搜索区间
VOICED_MIN_HZ = 30.0         # 浊音帧判据（与 judge_v2 的 r["F0"]>30 同口径）
ALGO = dict(name="t4-contour-timebase", variant="data/teacher untouched + zh T4 top-swing contour "
                                                  "time-base warp (gamma, frames unchanged)",
            bucket=ZH, target_cents=TARGET_CENTS, tol_cents=TARGET_CENTS_TOL,
            select_top=SELECT_TOP, gamma_range=GAMMA_RANGE)


# ------------------------------------------------------------------ 核心算子（已实现 + 自测）
def warp_tau(seg, gamma):
    """把一维（或 2-D 第二轴）曲线按 τ(t)=t^γ **定长**重采样：长度不变、端点保持、单调。

    γ>1 ⇒ 前段变慢（同样的数值变化发生在更多帧里 / 变化被推迟）。
    与 `stretch_seg(seg, len(seg))` 共用同一个 np.interp 技术；γ=1 时必须逐位相等（自检里断言）。
    """
    a = np.asarray(seg)
    n = a.shape[-1]
    if n < 2:
        return a.copy()
    t = np.linspace(0.0, 1.0, n)
    src = (t ** float(gamma)) * (n - 1)          # 目标时间 → 源时间（分数索引）
    return np.interp(src, np.arange(n), a.astype(np.float64)).astype(a.dtype)


def mean_abs_f0_cents(seg):
    """一串 F0 采样（Hz）的平均 |相邻帧差|（音分）。只统计两端都浊音的相邻对。"""
    v = np.asarray(seg, np.float64)
    if v.ndim > 1:
        v = v.reshape(-1)
    ok = (v[:-1] > VOICED_MIN_HZ) & (v[1:] > VOICED_MIN_HZ)
    if not ok.any():
        return 0.0
    c = 1200.0 * np.log2(v[1:][ok] / v[:-1][ok])
    return float(np.mean(np.abs(c)))


def dose_cents(seg, gamma):
    """同一条曲线在 τ 前后**逐帧对齐**的平均 |ΔF0|（音分）——G4 的三条剂量读数之一。"""
    a = np.asarray(seg, np.float64).reshape(-1)
    b = warp_tau(a, gamma)
    ok = (a > VOICED_MIN_HZ) & (b > VOICED_MIN_HZ)
    if not ok.any():
        return 0.0
    return float(np.mean(np.abs(1200.0 * np.log2(b[ok] / a[ok]))))


def swing_per_frame(f0_80, fa, fb):
    """一个音节（80 fps 帧区间 [fa, fb)）的摆幅/帧（音分/帧，用平均 |ΔF0| 近似摆幅）。"""
    seg = np.asarray(f0_80[fa:fb], np.float64)
    n = max(len(seg) - 1, 1)
    return mean_abs_f0_cents(seg) / n * max(len(seg) - 1, 1) if len(seg) > 1 else 0.0


def select_top_t4(spans, f0_80, top_frac=SELECT_TOP):
    """选择器（纯函数，已自测）：spans = [(tone, fa, fb), ...]，返回被选中的下标集合。

    规则：tone==4 且 摆幅/帧 ∈ 该句 T4 的 top `top_frac`（并列时全选）。
    """
    t4 = [(i, swing_per_frame(f0_80, s[1], s[2])) for i, s in enumerate(spans) if s[0] == 4]
    if not t4:
        return set()
    vals = np.array([v for _, v in t4], np.float64)
    k = max(int(np.ceil(len(t4) * float(top_frac))), 1)
    thr = np.sort(vals)[::-1][k - 1]                 # 第 k 大的值
    return {i for i, v in t4 if v >= thr}


# ------------------------------------------------------------------ 未实现的部分（明确占位）
class NotImplementedPath(NotImplementedError):
    pass


def repair_row(row, gamma):
    """把一个 shard 行改成 T4 时间基版。**未实现**（写入路径）。"""
    raise NotImplementedPath(
        "repair_row 未实现：需要 (a) 用 syllable_table 把 ps 映射到 (tone, fa, fb) 的 80 fps 区间、\n"
        "  (b) select_top_t4 选音节、(c) 对每个被选音节的 F0/N 段做 warp_tau、(d) 断言\n"
        "  len(F0)==len(N)==2*sum(pred_dur) 且非 F0/N 字段逐字节不变。算子与选择器已实现并自测。")


def build_bucket(bucket, limit_shards=0):
    raise NotImplementedPath("build_bucket 未实现（正式语料写入 + REPAIR_T4_OK 标记）")


def calibrate():
    raise NotImplementedPath("calibrate 未实现（二分 γ 使 dose_cents 落在 61±8 音分，并报告三条剂量读数）")


def k0_gates():
    """K0 五门 + K0b 的占位：判据已写死，实现待做（要读真实 shard）。"""
    g = [
        ("G1 identity", "cs/en shard 与 data/teacher 同 inode；zh 12000 行齐全"),
        ("G2 contract", "len(F0)==len(N)==2*sum(pred_dur) 全行；非 F0/N 字段逐个逐字节相同"),
        ("G3 totals", "总帧增长恰好 0；字/秒 p5/p50/p95 与源逐位相同"),
        ("G4 dose", "平均|ΔF0| ∈ [53,69] 音分；慢化比中位 ≥1.15；被改帧占比 ∈ [5%,20%]"),
        ("G5 selfcheck", "独立重读 12000 行；moved 行数 == 命中行数；逐行端点 |Δ| < 1 音分"),
        ("K0b render", "teacher-forced 20 句：T4 音节平均 |dF0|/帧 下降 ≥8%，总时长不变"),
    ]
    return [dict(gate=n, criterion=c, status="NOT_IMPLEMENTED") for n, c in g]


# ------------------------------------------------------------------ 自检（现在就能跑）
def selfcheck():
    fails, notes = [], []

    def ck(name, cond, msg=""):
        (notes if cond else fails).append(f"{'PASS' if cond else 'FAIL'} {name}{(' — ' + msg) if msg else ''}")
        if not cond:
            fails.append(msg)

    rng = np.random.default_rng(0)
    # 一条"类 T4"的下降曲线：20 帧，300 Hz → 150 Hz，中间一点抖动
    m = 20
    t = np.linspace(0, 1, m)
    seg = 300.0 * (150.0 / 300.0) ** t + rng.normal(0, 0.5, m)
    seg = np.clip(seg, 150, 300)

    # 1) stretch_seg 的合约（这是 B1 第一轮栽过的地方：亚帧端点）
    s_id = stretch_seg(seg.astype(np.float64), m)
    ck("stretch_seg identity(γ 参考长度不变)", np.allclose(s_id, seg, atol=1e-9))
    s_up = stretch_seg(seg.astype(np.float64), m + 7)
    ck("stretch_seg length", len(s_up) == m + 7)
    ck("stretch_seg 端点保持", abs(s_up[0] - seg[0]) < 1e-9 and abs(s_up[-1] - seg[-1]) < 1e-9)

    # 2) warp_tau 的合约
    w1 = warp_tau(seg, 1.0)
    ck("warp_tau(γ=1) 逐位 == stretch_seg(seg, len)", np.allclose(w1, s_id, atol=1e-9))
    for g in (1.3, 1.7, 2.2):
        w = warp_tau(seg, g)
        ck(f"warp_tau(γ={g}) 长度不变", len(w) == m)
        ck(f"warp_tau(γ={g}) 端点保持", abs(w[0] - seg[0]) < 1e-9 and abs(w[-1] - seg[-1]) < 1e-9)
    # 3) 剂量单调：γ 越大，逐帧对齐的 |ΔF0| 越大
    ds = [dose_cents(seg, g) for g in (1.0, 1.3, 1.7, 2.2, 2.6)]
    ck("剂量单调（γ↑ ⇒ |ΔF0|↑）", all(ds[i] < ds[i + 1] + 1e-9 for i in range(len(ds) - 1)),
       "dose=" + ", ".join(f"{d:.1f}¢" for d in ds))
    ck("γ=1 剂量为 0", abs(ds[0]) < 1e-9)

    # 4) 音分换算与浊音门
    ck("八度 = 1200 音分", abs(mean_abs_f0_cents(np.array([100.0, 200.0])) - 1200.0) < 1e-6)
    ck("全清音 ⇒ 0", mean_abs_f0_cents(np.array([0.0, 0.0, 0.0])) == 0.0)

    # 5) 选择器：只选 T4、只选摆幅大的那一档
    spans = [(1, 0, 10), (4, 10, 30), (4, 30, 50), (4, 50, 70), (4, 70, 90)]
    f0 = np.full(90, np.nan)
    # 三个 T4 音节：摆幅小(平)、中(缓降)、大(陡降)
    f0[10:30] = 200.0
    f0[30:50] = np.linspace(200, 190, 20)
    f0[50:70] = np.linspace(200, 160, 20)
    f0[70:90] = np.linspace(300, 150, 20)
    sel = select_top_t4(spans, f0, top_frac=0.25)   # 4 个 T4 ⇒ top 1 ⇒ 最陡那个
    ck("选择器只选 T4", all(spans[i][0] == 4 for i in sel), f"sel={sorted(sel)}")
    ck("选择器选中摆幅最大的一档", sel == {4}, f"sel={sorted(sel)}")
    ck("选择器 top 比例可调", select_top_t4(spans, f0, 1.0) == {1, 2, 3, 4})

    # 6) 常量与目录
    ck("剂量锚 = v6 的 61 音分", TARGET_CENTS == 61.0)
    ck("接受带 = [53,69]", (TARGET_CENTS - TARGET_CENTS_TOL, TARGET_CENTS + TARGET_CENTS_TOL) == (53.0, 69.0))
    ck("目标目录 ≠ 源目录", os.path.abspath(DST) != os.path.abspath(os.path.join(ROOT, "data/teacher")),
       DST)

    print("=" * 96)
    print(f"build_t4.py --selfcheck   ROOT={ROOT}")
    print(f"  DST={DST}   （CORPUS_DST 可覆盖；默认写在 data/teacher_t4）")
    print("-" * 96)
    for n in notes:
        print("  " + n)
    if fails:
        for f in fails:
            print("  FAIL " + f)
    print("-" * 96)
    print("  K0 五门 + K0b（判据已写死，实现待做）：")
    for g in k0_gates():
        print(f"    [{g['gate']:12s}] {g['status']:15s} {g['criterion']}")
    print("-" * 96)
    print("  已实现并自测：warp_tau / mean_abs_f0_cents / dose_cents / swing_per_frame / select_top_t4"
          " + stretch_seg 合约")
    print("  未实现      ：repair_row（写入路径）/ build_bucket / calibrate / k0_gates 的实现 / k0b")
    print(f"  => {'SELFCHECK PASS' if not fails else 'SELFCHECK FAIL'} "
          f"（{len(notes)} 项通过 / {len(fails)} 项失败）   STATUS=T4_SKELETON_READY 未实现: write path, K0, K0b")
    print("=" * 96)
    return 0 if not fails else 1


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description="T4 contour time-base corpus layer (SKELETON)")
    ap.add_argument("--selfcheck", action="store_true", help="算子/合约/选择器自测（numpy only，<1 s）")
    ap.add_argument("--calibrate", action="store_true", help="剂量标定（未实现）")
    ap.add_argument("--measure", action="store_true", help="只测量不改写（未实现）")
    ap.add_argument("--gate-check", type=int, default=0, help="K0 抽样门（未实现）")
    ap.add_argument("--limit-shards", type=int, default=0, help="只处理前 N 个 shard（试跑用）")
    ap.add_argument("--gamma", type=float, default=1.4, help="τ(t)=t^γ 的 γ（--calibrate 会覆盖）")
    A = ap.parse_args()

    if A.selfcheck:
        return selfcheck()
    try:
        if A.calibrate:
            calibrate()
        elif A.measure:
            raise NotImplementedPath("measure 未实现（逐行统计被选音节/剂量，不落盘）")
        elif A.gate_check:
            raise NotImplementedPath("--gate-check 未实现（K0 五门）")
        else:
            build_bucket(ZH, A.limit_shards)
    except NotImplementedPath as e:
        print(f"[NOT_IMPLEMENTED] {e}")
        print("实现顺序建议：repair_row → build_bucket（--limit-shards 1 试跑）→ calibrate → k0_t4.py → k0b")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
