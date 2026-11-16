# D1 感受野（head dilation 1,2,4）= **LOSS**，且机理未归属（2026-11-16 15:40）

**一句话**：在 v1.1 解码器上继续 1500 步 GAN、把 `head` 的 depthwise 卷积 dilation 从 1 改成 1,2,4
（**参数与 FLOPs 完全不变**，单卷积感受野 7→7..31 帧、总 0.35 s→0.65 s），
配对 300 句 zh UTMOS **−0.1306 [−0.152,−0.109]（9 好 / 91 差）**、en −0.0314、cs −0.0951 ⇒ **判 LOSS，不交付**。

## 1. 为什么试这一刀
容量不是约束（R1 半调换：同宽度解码器换教师特征 DTW 1.0748→0.8670），而体积/RTF 门禁止加参数。
dilation 循环是唯一"**改感受野但不加一个参数、不加一次乘加**"的旋钮（`train_vhead.py --head-dilation` 只改
dilation/padding，权重按原样重建）。判据在跑之前写死：`WIN iff 配对 Δzh UTMOS ≥ +0.030 且 CI 下界 > 0`。

## 2. 结果（paired bootstrap 10000，同 300 句 held-out）

| 桶 | ΔUTMOS | 95% CI | 好/差 |
|---|---|---|---|
| zh | **−0.1306** | [−0.152, −0.109] | 9 / 91 |
| en | −0.0314 | [−0.044, −0.020] | 21 / 79 |
| cs | −0.0951 | [−0.110, −0.080] | 4 / 96 |

旁读（v1.1 → dil）：CER zh 8.67→**8.89 %**、en 14.17→**14.46 %**、cs 7.60→**6.85 %**（唯一变好的）；
CAM++ zh 0.9493→0.9442、en 0.9339→0.9232、cs 0.9459→0.9388（仍 ≥0.90 门）；
DTW 1.0198→**1.0408**。⇒ 不是"只有一个指标掉"，是**自然度、音色、可懂度一起轻微变差**（cs CER 除外）。

## 3. 这个判决**不能**归因给感受野（重要）

该臂与 v1.1 配方相差**三处**：① dilation 1→1,2,4；② `--harm-weight 2 → 0`（谐波统计损失关掉）；
③ 额外 1500 步 fresh-lr GAN（lr 1e-4）。pre-registration 只声明了 ③，② 是我在跑起来之后才补记的（脚本 AMENDMENT）。
所以正确表述是：**"dilation + harm=0 + fresh-lr 1500 步" 这一组组合 −0.13，机理未归属。**
已知 ③ 的量级：P-R0 与 3k→5k 延长段都在 **+0.01~+0.02**，远小于 −0.13 ⇒ 嫌疑落在 ① 或 ②。

**下一步（未跑，2 h）**：`dilation 1,2,4 + --harm-weight 2`。若回到 Δ≈0 ⇒ dilation 中性、② 是元凶
⇒ 得到一条独立结论「**关掉谐波统计损失会让 zh UTMOS 掉 ~0.13**」，这同时解释了 [harmonic-band-profile](harmonic-band-profile.md)
为什么"调它买不到 UTMOS"——它可能一直在动**正则项**而不是**目标量**。若仍 ≈−0.13 ⇒ 感受野本身有害，永久关闭。

## 4. 工程副作用：链的判决块没跑出来（已修）

`run_dilation.sh` 用 `s1b_pair.py` 比 `out/eval/g3_v11`（200/桶）与 `out/eval/dil`（100/桶），
而 `s1b_pair.py` **要求两侧键集完全相同**（它把"缺测量"当硬错误），于是链在最后一步写
`DILATION_STATUS=failed`、**没有产出 verdict**。已用 `.tmp/bench/v2/pair_subset.py` 复算
（A 限制到 B 的键、同一套 paired bootstrap），verdict 落 `.tmp/bench/v2/dilation_verdict.json`。
教训：**"子集配对"必须在跑之前就确认下游工具支持**，否则 30 min 评测白等。

## 5. 对 v1.2 配方的影响

- **`--harm-weight 2` 保持不变**，在 ② 被单独证否之前不要按 [harmonic-band-profile](harmonic-band-profile.md) 的建议退到 0。
- 感受野这条线**暂时关闭**；FREE 容量类旋钮只剩 `head.out` 语言/音色路由专家（+0.206 M 参数 / +0.221 MB / ΔFLOPs=0，未实现）。
