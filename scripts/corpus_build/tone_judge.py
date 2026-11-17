#!/usr/bin/env python3
"""【件 2】逐音节调型判定器。

输入：一段音频（或直接给 F0 帧序列）+ 音节边界 + 期望调位；输出：判定的实现调型、置信度、是否与期望一致。

方法：音节内 F0 → 相对整句浊音中位数的音分 → 时长归一化到 12 点 → 与模板库的 6 个「实测调型」
模板做**按类内方差白化**的欧氏距离，取最小。`置信度 = (d2 - d1) / (d2 + d1)`（0.5 表示平局）。

用两个口径报准确率（都不许事后改）：
  * `--selftest`：用**从模板自身标定**的五度→音分比例尺合成 6 种标准调型曲线（55/35/214/51/轻声/半三 21），
    加噪后用判定器分类 → 混淆矩阵。**测的是形状+调位判别力**，不是绝对音分标定。
  * `--cv`：**语料留出**（前 100 行训练模板、后 100 行当测试），这是真实泛化准确率。

用法：
  python tone_judge.py --selftest
  python tone_judge.py --cv
  python tone_judge.py --audio WAV --row 1        # 用同句语料边界判教师音
"""
import argparse
import json
import os

import numpy as np

from _tone_common import (N_POINTS, REALIZED_CLASSES, ROOT, class_of_context, f0_curve,
                          is_match, load_rows, sentence_ref, syllable_curve, syllable_table)

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = os.path.join(HERE, "templates.json")

# 两侧类别的「标准五度路径」：只描述形状，不含音分标定（标定由 _calibrate 从模板拟合）
CANON_LEVELS = {
    "T1_high_flat": [5.0, 5.0],
    "T2_rise": [3.0, 5.0],
    "T3_dip": [2.0, 1.0, 4.0],
    "T4_fall": [5.0, 1.0],
    "T5_neutral": [3.5, 2.5],
    "T3_low": [2.0, 1.0],
}


def load_templates(path=TPL):
    return json.load(open(path))


def _calibrate(tpl):
    """五度 -> 音分：用 6 个类模板的 mean_level 与标准路径的平均度数做 2 参数最小二乘。"""
    xs, ys = [], []
    for cls, lv in CANON_LEVELS.items():
        if cls not in tpl["realized"]:
            continue
        xs.append(float(np.mean(lv)))
        ys.append(float(tpl["realized"][cls]["mean_level"]))
    if len(xs) < 2:
        return 250.0, 0.0
    a, b = np.polyfit(np.array(xs), np.array(ys), 1)
    return float(a), float(b)


def canon_curve(cls, a, b, n_points=N_POINTS):
    lv = np.asarray(CANON_LEVELS[cls], float)
    x = np.linspace(0, 1, len(lv))
    return a * np.interp(np.linspace(0, 1, n_points), x, lv) + b


class Judge:
    def __init__(self, tpl=None):
        self.tpl = tpl or load_templates()
        R = self.tpl["realized"]
        self.classes = [c for c in REALIZED_CLASSES if c in R]
        self.mu = np.stack([np.asarray(R[c]["mean"], float) for c in self.classes])
        sig = np.stack([np.asarray(R[c].get("std_vec") or [R[c]["std"]] * N_POINTS, float)
                        for c in self.classes])
        floor = max(self.tpl["meta"].get("pooled_std", 300.0) * 0.5, 1.0)
        # 白化：类内方差小的维度权重高，但设地板防止病态放大
        self.w = 1.0 / (sig ** 2 + floor ** 2)
        self.a, self.b = _calibrate(self.tpl)
        self.thresholds = self.calibrate_thresholds()

    def dists(self, curve):
        d = ((self.mu - np.asarray(curve, float)) ** 2 * self.w).mean(1)
        return d

    # ---- 阈值：全部从模板库自身标定（不让手调进判据）----
    def calibrate_thresholds(self):
        R = self.tpl["realized"]

        def med_drop(c):
            m = np.asarray(R[c]["mean"], float)
            return float(m[:3].mean() - m[-3:].mean())

        def med_rise(c):
            m = np.asarray(R[c]["mean"], float)
            return float(m[-3:].mean() - m[:3].mean())

        t1o = np.mean(np.asarray(R["T1_high_flat"]["mean"])[:3]) if "T1_high_flat" in R else 150.0
        t4o = np.mean(np.asarray(R["T4_fall"]["mean"])[:3]) if "T4_fall" in R else 150.0
        self.H_HI = 0.5 * (t1o + t4o)                       # "高起"的分界
        self.D_FALL = 0.55 * med_drop("T4_fall") if "T4_fall" in R else 200.0
        self.R_RISE = 0.55 * max(med_rise("T2_rise"), 1.0) if "T2_rise" in R else 100.0
        self.R_DIP = 0.55 * self.D_FALL                     # 谷必须比两端低这么多
        self.D_FLAT = 0.45 * abs(self.D_FALL)
        return dict(H_HI=round(self.H_HI, 1), D_FALL=round(self.D_FALL, 1),
                    R_RISE=round(self.R_RISE, 1), R_DIP=round(self.R_DIP, 1),
                    D_FLAT=round(self.D_FLAT, 1))

    def judge(self, curve, expected_tone=None):
        """白化欧氏最近模板。`feature` 同时给出可读的五度摘要（onset/谷/降幅），便于人工复核。

        注：曾试过"规则判定"（凹/降/升/平的分支树），在同一 selftest 上只有 33.9% ——
        原因是**降调的类均值音高不随五度单调**（2 声均值比 4 声还低），所以任何全局"五度→音分"
        比例尺都标不准。这条负结果保留在 REPORT 里；判定器用模板最近邻。
        """
        c = np.asarray(curve, float)
        d = self.dists(curve)
        o = np.argsort(d)
        best, second = self.classes[o[0]], self.classes[o[1]]
        conf = float((d[o[1]] - d[o[0]]) / (d[o[1]] + d[o[0]] + 1e-9))
        k = max(2, N_POINTS // 4)
        onset, end = float(c[:k].mean()), float(c[-k:].mean())
        mn, imn = float(c.min()), int(np.argmin(c)) / (len(c) - 1)
        return dict(realized=best, confidence=round(conf, 4),
                    dist_best=round(float(d[o[0]]), 1), dist_second=round(float(d[o[1]]), 1),
                    runner_up=second,
                    feature=dict(onset=round(onset, 1), end=round(end, 1),
                                 min=round(mn, 1), trough_pos=round(imn, 2),
                                 drop=round(onset - end, 1)),
                    match=None if expected_tone is None else is_match(expected_tone, best),
                    sounds_like_4=(best in {"T4_fall"}))

    # ---- 从语料行 / 音频 ----
    def judge_row(self, row, channels="ch0"):
        f0 = f0_curve(row, channels)
        ref = sentence_ref(f0)
        out = []
        for tone, fa, fb, ctx, dur_ms in syllable_table(row["ps"], row["pred_dur"]):
            cur = syllable_curve(f0, (fa, fb), ref)
            if cur is None:
                out.append(dict(tone=tone, ctx=ctx, realized=None, match=None, frame_span=[fa, fb]))
                continue
            v = self.judge(cur, expected_tone=tone)
            v.update(tone=tone, ctx=ctx, dur_ms=round(dur_ms, 1), frame_span=[fa, fb],
                     curve=[round(float(x), 1) for x in cur])
            out.append(v)
        return out

    def judge_f0_series(self, f0, spans, tones, contexts=None):
        ref = sentence_ref(f0)
        out = []
        for (fa, fb), tone, ctx in zip(spans, tones, contexts or [None] * len(tones)):
            cur = syllable_curve(f0, (fa, fb), ref)
            if cur is None:
                out.append(dict(tone=tone, ctx=ctx, realized=None, match=None))
                continue
            v = self.judge(cur, expected_tone=tone)
            v.update(tone=tone, ctx=ctx)
            out.append(v)
        return out


# ------------------------------------------------------------------ selftest
def selftest(seed=0, n_per=200, noise_frac=0.25):
    tpl = load_templates()
    J = Judge(tpl)
    rng = np.random.default_rng(seed)
    pooled = float(tpl["meta"].get("pooled_std", 300.0))
    conf = {c: {} for c in CANON_LEVELS}
    rows = []
    for cls in CANON_LEVELS:
        base = canon_curve(cls, J.a, J.b)
        for _ in range(n_per):
            x = base + rng.normal(0, pooled * noise_frac, N_POINTS)
            p = J.judge(x)
            conf[cls][p["realized"]] = conf[cls].get(p["realized"], 0) + 1
            rows.append((cls, p["realized"]))
    acc = float(np.mean([a == b for a, b in rows]))
    classes = [c for c in CANON_LEVELS if c in J.classes]

    def confu(cls):
        tot = sum(conf[cls].values())
        return conf[cls].get("T4_fall", 0) / max(tot, 1)

    out = dict(
        n_per_class=n_per, n=len(rows), accuracy=round(acc, 4),
        calibration=dict(cents_per_level=round(J.a, 1), cents_at_level3=round(J.b + 3 * J.a, 1)),
        thresholds=J.thresholds,
        noise_cents_std=round(pooled * noise_frac, 1),
        confusion={c: conf[c] for c in classes},
        confusion_matrix=[[conf.get(c, {}).get(p, 0) for p in classes] for c in classes],
        criteria=dict(
            accuracy_ge_0_90=acc >= 0.90,
            t3_low_vs_T4_le_0_10=confu("T3_low") <= 0.10,      # 21 被判成 51
            t3_dip_vs_T4_le_0_10=confu("T3_dip") <= 0.10,      # 214 被判成 51
        ))
    return out


# ------------------------------------------------------------------ cross-validation on the corpus
def cross_validate(voice="zf_023", split=100, n=200):
    import build_templates as bt
    train = bt.build(voice, "zh", split)                 # 前 split 行
    test_rows = load_rows("zh", voice, n)[split:]        # 后 n-split 行
    J = Judge(train)
    pairs, detail = [], {}
    for r in test_rows:
        for it in J.judge_row(r):
            if it.get("realized") is None or it.get("tone") == 5:
                continue
            cls = class_of_context(it["tone"], it["ctx"])
            pairs.append((cls, it["realized"]))
            detail.setdefault(cls, {}).setdefault(it["realized"], 0)
            detail[cls][it["realized"]] += 1
    acc = float(np.mean([a == b for a, b in pairs])) if pairs else 0.0
    # 按「实测调型」合并后的实际准确率（判定器输出的是 realized 类）
    from _tone_common import CLASS_TO_REALIZED
    acc_r = float(np.mean([CLASS_TO_REALIZED[a] == b for a, b in pairs])) if pairs else 0.0
    return dict(train_rows=split, test_rows=len(test_rows), n_syllables=len(pairs),
                accuracy_vs_context_class=round(acc, 4),
                accuracy_realized=round(acc_r, 4),
                by_context_class={k: dict(n=sum(v.values()), pred=v) for k, v in detail.items()})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--cv", action="store_true")
    ap.add_argument("--voice", default="zf_023")
    ap.add_argument("--out", default="")
    A = ap.parse_args()
    res = {}
    rc = 0
    if A.selftest:
        res["selftest"] = selftest()
        print(json.dumps(res["selftest"], indent=1, ensure_ascii=False))
        if not all(res["selftest"]["criteria"].values()):
            rc = 1
    if A.cv:
        res["cv"] = cross_validate(A.voice)
        print(json.dumps(res["cv"], indent=1, ensure_ascii=False))
    if A.out and res:
        json.dump(res, open(os.path.join(HERE, A.out), "w"), indent=1, ensure_ascii=False)
        print("wrote", A.out)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
