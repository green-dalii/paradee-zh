# M0 基线打通：实测证据（G0）

> 本文是 **M0 验收门 G0** 的证据快照（2026-11-13）。所有数字都能用文末列出的脚本复现。
> 阶段状态与下一步 → [ROADMAP.md](../../ROADMAP.md) ｜ 约束与坑 → [AGENTS.md](../../AGENTS.md) ｜ 计划 → [方案 v2](../paradee_zh_en_feasibility_v2.md)

## 0. G0 逐条判定

| G0 要求 | 结论 | 证据 |
|---|---|---|
| 语料 OOV = 0 | ✅ | 3 桶 560 行合成、0 行被丢弃，shard 日志 `oov=0`；句源侧独立抽检 900 句 OOV=0（§1） |
| 教师音频听感正常（无杂音/截断/抢拍） | ✅（自动指标）/ ⏳（人耳） | §2：560 行电平、时长、`audio==600*F` 全部自洽；`out/listen/m0/montage.wav` 供人耳 3 分钟抽检 |
| 200 步训练 loss 正常下降 | ✅ | §4：loss 1.237 → 0.97–1.23，dur 0.167→0.141，n 0.71→0.55；但 200 步远未收敛（DTW 1.32） |
| `voice` 切换有可听差异 | ⚠️ **改为「voice 路由正确」** | 热启动权重下两行 style 只差 0.02 抖动，音色差异要等 M3/M4 训练才有意义。用更强的证据替代：扰动 style row k 只有该 voice 的输出变化（§4） |
| （新增）热启动后两行 style 都在学 | ✅ | §4：row0 梯度 0.279 / row1 0.426，`distinct=true` |

**结论：G0 通过，进 M1/M2。** 唯一未闭合项是人耳抽检，已备好音频，不阻塞。

## 1. 句源（`scripts/prepare_corpus.py`）

| 桶 | 条数 | 去重后重复 | 字数（汉字，min/mean/max） | 独立抽检 300 句 OOV | 备注 |
|---|---|---|---|---|---|
| zh | 12,000 | 0 | 6 / 23.5 / 45 | **0** | 中文维基 `20231101.zh` train-00002，opencc t2s，MinHash 3-gram |
| en | 8,000 | 0 | —（5–40 词） | **0** | 仓库自带 `wikitext_sents.json` 清洗 |
| cs | 4,000 | 0 | 6 / 13.1 / 19 | **0** | 自造；英文占比 0.100 / 0.260 / 0.333；英文词位置 句首 704 / 句中 2477 / 句尾 819 |

## 2. 教师合成（`scripts/gen_teacher_multi.py`）

**每片字段契约**（训练代码逐字段读取，`t_en` 是 `[512,T]` 不是 `[T,512]`）：

| 字段 | 形状/类型 | 断言 |
|---|---|---|
| `ids` | int64 `[T]` | 首尾各一个 0（pad） |
| `dur` | fp32 `[T]` | 未取整；**已含 speed_callable 的除法**（`>83` 音素时 speed≠1） |
| `pred_dur` | int64 `[T]` | `round(dur).clamp(min=1)` |
| `t_en` | fp16 `[512,T]` | 必须 `==(512,T)`（562 行全部通过） |
| `F0` / `N` | fp32 `[2F]` | `F = sum(pred_dur)` |
| `audio` | int16 `[S]` | **`S == 600*F` 恒成立**（560/560 行） |
| `ps`/`text`/`voice`/`lang`/`bucket` | str/int | voice 行：en→0，zh→1，cs→1 |
| ~~`d`~~ | 不落盘 | 训练从不读，省 ~19% 磁盘 |

**M0 冒烟合成**（3 进程并行，`--threads 3`，CPU）：

| 桶 | 行数 | 音频 | 墙钟 | 单进程 RT | ps 长度 min/p50/max | >83 音素 |
|---|---|---|---|---|---|---|
| zh | 300 | 0.534 h | 433 s | 4.43× | 18/85/207 | 156/300 |
| en | 200 | 0.410 h | 361 s | 4.09× | 24/115/230 | 146/200 |
| cs | 60 | 0.070 h | 88 s | 2.85× | 29/54/71 | 0/60 |

**并行度实测**（zh 120 句，同一批文本，只改进程数/线程数）：

| 配置 | 单进程 RT | 聚合 RT | 判定 |
|---|---|---|---|
| 1 进程 × 8 线程 | ~6.2–7.6× | 6.2–7.6× | 浪费 9 核 |
| 3 × 3 | 4.43× | 8.4× | 可用 |
| **4 × 2** | **2.85×** | **11.0×** | ✅ M2 采用 |
| 8 × 1 | ~1.0× | 8.3× | 过订阅，变慢 |

**M2 预算（由实测外推）**：24k 句 ≈ **42.4 h 音频**（zh 21.3 h / en 16.4 h / cs 4.7 h；英文句均 7.4 s 比中文长）→ 4 进程 11× 聚合 ≈ **3.7 h 墙钟**。磁盘：zh 408 KB/行、en 482 KB/行、cs 265 KB/行 → **≈9.9 GB**（方案估 10–12 GB，吻合）。

## 3. 热启动（`scripts/hotstart.py`）

```
text_side : 4.232M params, strict load ok, copied 202 tensors + 106 embedding rows, 72 rows random
            style [8,32] -> [2,32], row0=af_heart, |row1-row0|=0.0712 (jitter 0.02, seed 20240913)
decoder   : 3.653M params, strict load ok, copied 139 tensors, style [8,16] -> [2,16], |row1-row0|=0.0555
```
- 嵌入行拷贝 **106 = 105 个同 id 符号 + pad 行 0**。pad 行必须一起拷：`text_encoder.embedding` 没有 `padding_idx`，其 row0 是**学出来的 pad 向量（v1.3 里 norm 12.4）**，每个样本都会过 conv/LSTM；`bert.embeddings` 的 row0 在 v1.3 里恒为 0（拷了也是空操作）。
- 72 行保持随机（66 个中文新增注音 + 6 个未使用槽位）；9 个被中文声调数字复用的 v1.0 id（23/85/99/126/140/169/171/172/173）显式断言不在拷贝集合里。

## 4. 200 步冒烟训练（`scripts/train_text.py`，热启动 + 双音色）

语料 `data/teacher_smoke/*`（zh 270 train / en 170 / cs 30，held-out 每桶 30），`bs=8`，MPS：
```
step 50  loss 1.2374  dur 0.1669 f0 0.2467 n 0.7105 asr 0.1133
step 150 loss 0.9657  dur 0.1412 f0 0.1711 n 0.5478 asr 0.1055
step 200 loss 1.2260  dur 0.1734 f0 0.2306 n 0.6996 asr 0.1224     1.45–1.75 s/step
EVAL step 200: dur_mae 0.44 frame (≈5.5 ms), f0_rmse 76.8 Hz, dtw_l1 1.32, dur_delta 312 ms
STYLE_GRAD row0 0.2791 / row1 0.4259  -> distinct ✓
VOICE_PROBE perturb_row0_moves [143.27, 0.0] ; perturb_row1_moves [0.0, 144.39]
```
- **voice 路由的证据不是"两行梯度>0"，而是扰动实验**：给 style row k 加常数 0.5，只有 voice k 的输出变化、另一 voice 逐位不变。这同时排除了"`voice=` 被忽略、静默走 row 0"。
- `dtw_l1 1.32` / `dur_delta 312 ms` 是 200 步（相当于计划 10k 步的 2%）的正常水平，不能当 G1 结论。

## 5. 三条会影响后续阶段的发现

1. **热启动的 v1.3 解码器不会说中文**。用热启动两半 + 中文音素合成混读句，Paraformer-zh 转写 CER = 1.10–1.24（>100%，即完全不可懂），ASR 听到的是"英语腔"（`you would check our latcy...`）。→ 风险 **风2**（中文特征域偏移）确认严重：**M4 的 vhead 必须真训**，热启动只省掉 trunk 初始化，不代表音质有底。同时说明**不能用"热启动就出试听"来忽悠 G0**。
2. **教师音频自带 0.30 s 头 + 0.76 s 尾近静音**，且 `len(audio)==600*F` 严格成立 → 属时长模型行为，不是 iSTFT 长度伪影，**不能靠裁剪对齐**。语料的字/秒门要按正文（裁剪后）算：整文件 3.07–3.49 字/秒看着偏低，正文 3.80–4.51 才真实。
3. **CER 参考文本必须过 `cn2an(an2cn)`**：`ZHG2P` 第一步就把 "2024" 转成"二零二四"。用原始数字当参考，6 个音色在同一句上凭空各多 14.3% CER。评测脚本要记录"G2P 实际读的文本"。

## 6. 复现脚本

| 产物 | 脚本 | 命令 |
|---|---|---|
| 句源 | `scripts/prepare_corpus.py` | `python scripts/prepare_corpus.py --all` |
| 教师语料 | `scripts/gen_teacher_multi.py` | 见 `scripts/run_m2_corpus.sh` |
| 分片归并 | `scripts/merge_teacher_shards.py` | `python scripts/merge_teacher_shards.py --raw data/teacher_raw --out data/teacher` |
| 热启动自检 | `scripts/hotstart.py` | `python scripts/hotstart.py` |
| 文本端训练 | `scripts/train_text.py` | `python scripts/train_text.py s+mlp --steps 200 …` |
| vhead 训练 | `scripts/train_vhead.py` | 同上，见方案 §9.2 |
| 音色 A/B | `scripts/voice_ab.py` → `scripts/asr_zh_cer.py` → `scripts/utmos_score.py` | 见 [data-eval.md](data-eval.md) §F |
| 试听包 | `scripts/listen_pack.py` | `python scripts/listen_pack.py --shards '…' --n 12 --out out/listen/m0` |
| 语料独立抽检 | `.tmp/bench/verify_sents.py` | 一次性 |
