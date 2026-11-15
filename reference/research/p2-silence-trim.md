# P2 静音整形（推理期裁头尾）：**NO-GO**（2026-11-16 00:30）

> 候选来源：method-scout「零 GPU 候选」+ 我们的运行时审计（死气占 25.7 %）。假设：教师遗产的 0.30 s 头 + 0.76 s 尾
> 是产品短板，裁掉应当是"零成本用户可感"的改进。**实测：裁了之后 UTMOS 下降 0.040，全部三桶同向。**

## 1. 做法（可复现）

```bash
vendor/paradee/training/.venv/bin/python .tmp/bench/p2/trim_ab.py --set out/eval/g2 --out out/eval/p2_trim
# 头部保留 ≤80 ms、尾部保留 ≤250 ms 的非语音（10 ms 帧能量 > 峰值−35 dB，同 scripts/voice_ab.body_trim）
vendor/paradee/training/.venv/bin/python scripts/utmos_score.py --manifest out/eval/p2_trim/manifest_orig.jsonl --out out/eval/p2_trim/utmos_orig.json
vendor/paradee/training/.venv/bin/python scripts/utmos_score.py --manifest out/eval/p2_trim/manifest_trim.jsonl --out out/eval/p2_trim/utmos_trim.json
```

- 数据：`out/eval/g2` 的 600 句（200/桶）学生 wav，同一模型（fp32→ONNX 渲染），配对同一句。
- 几何：600 句 **3902.5 s → 3563.3 s（−8.7 %）**；头均值 80 ms；尾均值 **365 ms**（最大 565 ms）。

## 2. 结果（配对，10000 次 bootstrap，seed 0）

| 桶 | n | 原 UTMOS | 裁剪后 | Δ | 95 % CI | 变差的句数 |
|---|---|---|---|---|---|---|
| zh | 200 | 3.7178 | 3.6572 | **−0.0606** | [−0.0694, −0.0521] | 176/200 |
| en | 200 | 4.3686 | 4.3580 | **−0.0107** | [−0.0157, −0.0056] | 151/200 |
| cs | 200 | 4.0542 | 4.0061 | **−0.0481** | [−0.0532, −0.0433] | 184/200 |
| 全体 | 600 | 4.0469 | 4.0071 | **−0.0398** | [−0.0440, −0.0356] | **511/600** |

测量地板：UTMOS 均值 **±0.011** → 本效应是地板的 **3.6×**，且 85 % 的句子同向，**不是抽样噪声**。

## 3. 判决：**NO-GO**

预注册判据（method-scout 提案 + 我们的口径）：`body 字/秒 p50 变 ≤0.1`、`zh CER 不致劣 0.1 pp`、
**`配对 ΔUTMOS ≥ −0.02`**、`20 句抽听无截断`。
→ **ΔUTMOS 三桶全部低于 −0.02（zh −0.061 / cs −0.048 / en −0.011）→ 判 NO-GO，不进入交付。**

## 4. 怎么读这个结果（不要误读成"停顿越多越好"）

1. **UTMOS 可能给"自然的尾音/呼吸"加分**：裁到 250 ms 让句尾突变，反而掉分。这与"听感上死气太多"不矛盾——
   两个问题维度不同（自然度 vs 等待时间）。
2. **产品侧仍有价值**（首包/拼接等待），但要用**产品口径**证明，而不是 UTMOS：例如"句间静音 −8.7 % → 连续播报的总等待时间下降"。
   若要重新提案，须换判据（ABX 或等待时间 SLO），**不得**再用 UTMOS 门来包装。
3. **更温和的裁剪（保留 300/600 ms）未测**：本次按预注册规则只测一个点，不做"调到通过"。
   若以后要试，预算 40 min/臂（1200 wav 的 UTMOS 评测）。
