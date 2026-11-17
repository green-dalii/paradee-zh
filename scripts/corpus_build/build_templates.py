#!/usr/bin/env python3
"""【件 1】调型模板库：从语料自校准，零外部依赖（只用 numpy + 语料行自带的 F0/ps/pred_dur）。

对每个带调音节：
  1. 用 `ps` 的调号 + 相邻调号定上下文（三声拆 final / next_3 / next_non3）；
  2. 取该音节 token 区间 [a+1,b+1) 的帧级 F0，换算成**相对整句浊音中位数**的音分；
  3. 按帧位置线性插值到 N_POINTS=12 点（时长归一化）；
  4. 按档累加，输出**均值模板 + p10/p90 带 + 样本量 + 覆盖范围**。

用法：
  python .tmp/bench/tone-diag/v11/L0/build_templates.py            # 主模板：zh_zf_023 语料 200 行
  python .tmp/bench/tone-diag/v11/L0/build_templates.py --channels both
  python .tmp/bench/tone-diag/v11/L0/build_templates.py --voice zf_002 --out .../templates_zf002.json
"""
import argparse
import json
import os

import numpy as np

from _tone_common import (FRAME_MS, N_POINTS, ROOT, CLASS_TO_REALIZED, REALIZED_CLASSES,
                          class_of_context, f0_curve, load_rows, sentence_ref, syllable_curve,
                          syllable_table)

OUT_DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates.json")


def build(voice="zf_023", bucket="zh", n=200, channels="ch0"):
    rows = load_rows(bucket, voice, n)
    acc = {}          # class -> list of curves
    stats = {}        # class -> list of (dur_ms, f0_hz_onset, tone)
    for r in rows:
        f0 = f0_curve(r, channels)
        ref = sentence_ref(f0)
        if ref is None:
            continue
        for tone, fa, fb, ctx, dur_ms in syllable_table(r["ps"], r["pred_dur"]):
            cls = class_of_context(tone, ctx)
            cur = syllable_curve(f0, (fa, fb), ref)
            if cur is None:
                continue
            acc.setdefault(cls, []).append(cur)
            seg = np.asarray(f0, float)[fa:fb]
            seg = seg[seg > 50]
            stats.setdefault(cls, []).append((dur_ms,
                                              float(np.median(seg)) if len(seg) else np.nan))

    classes = {}
    for cls, curves in sorted(acc.items()):
        A = np.stack(curves)
        d = stats[cls]
        dur_ms = np.array([x[0] for x in d])
        f0_hz = np.array([x[1] for x in d if not np.isnan(x[1])])
        classes[cls] = dict(
            n=len(curves),
            realized=CLASS_TO_REALIZED.get(cls),
            mean=[round(float(x), 1) for x in A.mean(0)],
            p10=[round(float(x), 1) for x in np.percentile(A, 10, axis=0)],
            p90=[round(float(x), 1) for x in np.percentile(A, 90, axis=0)],
            onset_cent=round(float(A[:, 0].mean()), 1),
            mid_cent=round(float(A[:, N_POINTS // 2].mean()), 1),
            end_cent=round(float(A[:, -1].mean()), 1),
            drop_cent=round(float((A[:, 0] - A[:, -1]).mean()), 1),
            # 覆盖范围：这个模板能代表什么
            coverage=dict(dur_ms_p10=round(float(np.percentile(dur_ms, 10)), 0),
                          dur_ms_p50=round(float(np.percentile(dur_ms, 50)), 0),
                          dur_ms_p90=round(float(np.percentile(dur_ms, 90)), 0),
                          f0_hz_p10=round(float(np.percentile(f0_hz, 10)), 0),
                          f0_hz_p90=round(float(np.percentile(f0_hz, 90)), 0)))

    # 实测调型类模板（把上下文档合并成判定器用的 6 类）
    realized = {}
    for rc in REALIZED_CLASSES:
        curves = [c for cls, cs in acc.items() if CLASS_TO_REALIZED.get(cls) == rc for c in cs]
        if not curves:
            continue
        A = np.stack(curves)
        realized[rc] = dict(n=len(curves),
                            mean=[round(float(x), 1) for x in A.mean(0)],
                            std=round(float(A.std(0).mean()), 1),
                            std_vec=[round(float(x), 1) for x in A.std(0)],
                            mean_level=round(float(A.mean()), 1))
    # 五度 -> 音分的比例尺（判定器 selftest 合成标准调型时用；从模板自身标定，不引外部常数）
    # 锚：t1 平 = 五度 5；t4 末 = 1；t3_half 起 = 2；t3_final 谷 = 1
    anchors = []
    if "t1" in classes:
        anchors.append((5.0, classes["t1"]["mean"][0]))
    if "t4" in classes:
        anchors.append((5.0, classes["t4"]["mean"][0]))
        anchors.append((1.0, classes["t4"]["mean"][-1]))
    if "t3_half" in classes:
        anchors.append((2.0, classes["t3_half"]["mean"][0]))
        anchors.append((1.0, classes["t3_half"]["mean"][-1]))
    if len(anchors) >= 2:
        lv = np.array([x[0] for x in anchors])
        ce = np.array([x[1] for x in anchors])
        A_ = np.polyfit(lv, ce, 1)
        level_scale = dict(cents_per_level=round(float(A_[0]), 1),
                           cents_at_level3=round(float(A_[1] + A_[0] * 3), 1),
                           anchors=[[float(a), round(float(b), 1)] for a, b in anchors])
    else:
        level_scale = dict(cents_per_level=450.0, cents_at_level3=0.0, anchors=[])

    pooled = float(np.mean([v["std"] for v in realized.values()])) if realized else 1.0
    meta = dict(pooled_std=round(pooled, 1),
                corpus=f"data/teacher/{bucket}_{voice}/shard_0000.pt[:{n}]",
                voice=voice, bucket=bucket, channels=channels,
                frame_ms=FRAME_MS, n_points=N_POINTS,
                ref="整句浊音 F0 中位数", unit="cent",
                min_voiced=4,
                classes_note="三声按位置拆 final(214) / before3(3+3) / half(非三声前,21)")
    return dict(meta=meta, level_scale=level_scale, classes=classes, realized=realized)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", default="zf_023")
    ap.add_argument("--bucket", default="zh")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--channels", default="ch0", choices=["ch0", "both"])
    ap.add_argument("--out", default=OUT_DEFAULT)
    A = ap.parse_args()
    t = build(A.voice, A.bucket, A.n, A.channels)
    json.dump(t, open(A.out, "w"), indent=1, ensure_ascii=False)
    print(f"wrote {A.out}")
    print(f"  level_scale: {json.dumps(t['level_scale'], ensure_ascii=False)}")
    print(f"  {'class':12s} {'n':>6s} {'onset':>8s} {'mid':>8s} {'end':>8s} {'drop':>8s}  realized")
    for cls, d in t["classes"].items():
        print(f"  {cls:12s} {d['n']:6d} {d['onset_cent']:8.1f} {d['mid_cent']:8.1f} "
              f"{d['end_cent']:8.1f} {d['drop_cent']:8.1f}  {d['realized']}")
    print(f"  realized classes: {[(k, v['n']) for k, v in t['realized'].items()]}")


if __name__ == "__main__":
    main()
