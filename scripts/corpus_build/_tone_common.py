#!/usr/bin/env python3
"""L0 共用件：语料/音节/音分曲线/上下文分类。

口径（写死，别处只调用这里）：
  * 语料行 `ids = [BOS] + ps + [EOS]`，`len(ids) == len(ps)+2`；`pieces()` 每个 id 一个片段，
    所以字符下标 c 的音素在 token c+1 → 音节 token 区间 `[a+1, b+1)`。
  * `F0` 是**每个文本帧 2 个值**（交错）；文本帧 40 fps（600 采样 @24 kHz = 25 ms）。
    取 `F0[0::2]`（第一路）——第二路是同一曲线的另一次估计（corr 0.95、平均差 7.2 Hz），
    `--channels` 可切成 `both`（两路平均）做稳健性对照。
  * 音分 = `1200*log2(f / ref)`，`ref` = **整句浊音 F0 的中位数**（保留"起始高低"这一信息，
    这是把 21 与 51 分开的关键；只做音节内归一化会把它抹掉）。
  * 曲线做**时长归一化**：按帧位置线性插值到 `N_POINTS` 个点。
"""
import os

import numpy as np

TONED = set("12345")
BOS_TOKENS = 1
HOP = 600                 # 采样/帧
SR = 24000
FRAME_MS = HOP / SR * 1000.0
N_POINTS = 12             # 时长归一化后的曲线点数
MIN_VOICED = 4            # 音节内至少这么多浊音帧才建/判模板


def repo_root():
    d = os.path.dirname(os.path.abspath(__file__))
    while d != "/":
        if os.path.isdir(os.path.join(d, "scripts")) and os.path.isdir(os.path.join(d, "data")):
            return d
        d = os.path.dirname(d)
    raise RuntimeError("repo root not found")


ROOT = repo_root()


# ---------------------------------------------------------------- 音节
def syllables(ps):
    """[(n_ph, tone, char_a, char_b)]；与 scripts/tone_check.py 同规则（标点计入下一个音节）。"""
    out, n, start = [], 0, 0
    for i, c in enumerate(ps):
        n += 1
        if c in TONED:
            out.append((n, int(c), start, i + 1))
            n, start = 0, i + 1
    if n:
        out.append((n, 0, start, len(ps)))
    return out


def token_spans(ps):
    """只保留带调音节，token 区间 [a+BOS, b+BOS)。"""
    return [(a + BOS_TOKENS, b + BOS_TOKENS) for _, t, a, b in syllables(ps) if t != 0]


def syllable_table(ps, pred_dur):
    """[(tone, frame_a, frame_b, ctx, dur_ms)]

    ⚠️ token 下标 ≠ 帧下标：token t 占帧 [cum[t], cum[t+1])，cum = cumsum(pred_dur)。
    这里必须换算成**帧区间**，否则窗口只有 2–5 帧（曾因此丢掉 2/3 的音节并算出假模板）。

    ctx ∈ {next_non3, next_3, final}（只对 tone==3 有意义；其它调 ctx=None）
    """
    pd = np.asarray(pred_dur, dtype=np.int64)
    cum = np.concatenate([[0], np.cumsum(pd)])
    toned = [s for s in syllables(ps) if s[1] != 0]
    out = []
    for i, (n_ph, tone, a, b) in enumerate(toned):
        nxt = toned[i + 1] if i + 1 < len(toned) else None
        if nxt is None:
            final = True
        else:
            between = ps[b:nxt[2]]
            final = any(c in ",.!?;:，。！？；：、》”" for c in between)
        if tone != 3:
            ctx = None
        elif final:
            ctx = "final"
        elif nxt[1] == 3:
            ctx = "next_3"
        else:
            ctx = "next_non3"
        fa, fb = int(cum[a + BOS_TOKENS]), int(cum[b + BOS_TOKENS])
        out.append((tone, fa, fb, ctx, (fb - fa) * FRAME_MS))
    return out


def class_of_context(tone, ctx):
    """（标注调, 上下文）-> 模板档名。三声按位置拆三档（这是「半三声」那一类错误的判据基础）。"""
    if tone == 1:
        return "t1"
    if tone == 2:
        return "t2"
    if tone == 3:
        return {"final": "t3_final", "next_3": "t3_before3", "next_non3": "t3_half"}[ctx]
    if tone == 4:
        return "t4"
    return "t5"


# 模板档 -> 实测调型类（判定器输出的就是这些）
CLASS_TO_REALIZED = {
    "t1": "T1_high_flat",
    "t2": "T2_rise",
    "t3_half": "T3_low",        # 21 半三声
    "t3_before3": "T3_low",     # 3+3 第一个也应是低位
    "t3_final": "T3_dip",       # 214 全三声
    "t4": "T4_fall",
    "t5": "T5_neutral",
}
REALIZED_CLASSES = ["T1_high_flat", "T2_rise", "T3_low", "T3_dip", "T4_fall", "T5_neutral"]
# 期望调 -> 可接受的实测调型（判"实现是否与标注一致"）
EXPECTED_OK = {
    1: {"T1_high_flat"},
    2: {"T2_rise"},
    3: {"T3_low", "T3_dip"},
    4: {"T4_fall"},
}
SOUNDS_LIKE_4 = {"T4_fall"}


# ---------------------------------------------------------------- F0 / 曲线
def f0_curve(row, channels="ch0"):
    """语料行 -> 文本帧级 F0（Hz），长度 = sum(pred_dur)。"""
    F0 = np.asarray(row["F0"], float)
    if channels == "both":
        return 0.5 * (F0[0::2] + F0[1::2])
    return F0[0::2]


def sentence_ref(f0):
    v = np.asarray(f0, float)
    v = v[v > 50]
    return float(np.median(v)) if len(v) >= 20 else None


def syllable_curve(f0, span, ref, n_points=N_POINTS):
    """音节 -> 时长归一化音分曲线（12 点）。返回 None 表示浊音帧不足。"""
    a, b = span
    seg = np.asarray(f0, float)[a:b]
    if len(seg) < MIN_VOICED:
        return None
    ok = seg > 50
    if ok.sum() < MIN_VOICED:
        return None
    pos = np.flatnonzero(ok) / max(len(seg) - 1, 1)
    c = 1200.0 * np.log2(seg[ok] / ref)
    return np.interp(np.linspace(0.0, 1.0, n_points), pos, c)


# 期望调 -> 可接受的实测调型；t5（轻声）不入判（形状由前字决定）
def is_match(expected_tone, realized):
    ok = EXPECTED_OK.get(int(expected_tone))
    return None if ok is None else (realized in ok)


def load_rows(bucket="zh", voice="zf_023", n=200):
    """data/teacher/<bucket>_<voice>/shard_0000.pt 的前 n 行（= held-out）。"""
    import torch
    p = os.path.join(ROOT, f"data/teacher/{bucket}_{voice}/shard_0000.pt")
    d = torch.load(p, map_location="cpu", mmap=True, weights_only=False)
    return [r for r in d if r.get("bucket") == bucket][:n]
