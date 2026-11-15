# S1b 两臂评测协议（2026-11-16 05:55，读代码验证 + 离线复算）

> 目的：在 `data/config_zh.json` 已切 2 音色（`[af_heart, zf_023]`）的前提下，公平比较
> **`vh_zh_en@20000`（spec-only，zf_002 行）** 与 **`vh_zh_en_s1b@20000`（同形状多 20k 谱步）**，只差"步数"一个变量。

## 1. 代码事实（行号可复核）——**必须显式传参，否则静默串语料**

| 位置 | 事实 | 后果 |
|---|---|---|
| `make_eval_set.py:57` `--voices` 缺省 → `voicecfg.voice_spec()`（读**现行** config） | 模型按 2 行加载**不报错** | `:107` 全目录 glob + `:118-124` 按名字过滤 → **zf_002 目录被跳过、zf_023 被采用**；`:211` 的 `teacher_wav` 直接取该行语料音频 → **静默换语料 + 换教师参考**（只打印一行 "skipping"） |
| `make_eval_set.py:62` `--eval-ref-voice` | 仅 `--dec teacher` 分支用 | 传它只为在日志/`set.json` 留**书面证据** |
| `eval_report.py:97-114` | **无 `--config`**；`voices.py` 的 `ZH_CFG` 是绝对路径、无 env 覆盖 | 让默认值跟随 zf_002 的唯一办法是改 config，而那是 v1.1 链正在用的 → **不改，改为显式传参** |
| `eval_report.py:177` `--shards` | **只被 tone_check 使用** | 本协议 `--skip tone`；仍显式传 zf_002 glob 兜底 |
| `make_eval_set.py:185` `manual_seed(A.seed+i)`，`i` = 桶内行号 | 两臂共用同一 `--text-ckpt` ⇒ 预测时长/F0/N/asr 逐位相同、`randn_like` 同长度同 seed | **噪声条件相同**，只差解码器权重 |
| `make_eval_set.py:134` | 空集 `SystemExit` | 缺语料会**大声失败**，不会产出空 manifest |

**结论：不需要临时 config 副本**（脚本不支持传入）；把所有相关参数显式传，绕开默认值。

## 2. 协议（三步）

**第 0 步 · 审计 S1b（1 min，不通过就别评测）**：`torch.load('checkpoints/vh_zh_en_s1b/last.pt')['voices']` 必须是
`en_af_heart,zh_zf_002` 且 `step==20000`；两臂训练日志头 6 行 `diff` 应完全相同（语料计数 23422 train / 600 held-out）。
若用了 `--ignore-unlisted-corpora`，日志应**恰有 4 条 SKIP**（`_voice3_zh_zf_023`/`_voice3_cs_zf_023`/`zh_zf_023`/`cs_zf_023`）。

**第 1 步 · 两臂各 600 句**（同句、同教师参考、同 seed）：

```bash
PY=vendor/paradee/training/.venv/bin/python; TXT=checkpoints/text_s+mlp_zh_en/last.pt
VOICES=en_af_heart,zh_zf_002
REFS="en=hexgrad/Kokoro-82M:af_heart,zh=hexgrad/Kokoro-82M-v1.1-zh:zf_002"
for arm in A:checkpoints/vh_zh_en/last.pt B:checkpoints/vh_zh_en_s1b/last.pt; do
  $PY scripts/make_eval_set.py --text-ckpt $TXT --dec ${arm#*:} --voices $VOICES --eval-ref-voice "$REFS" \
      --data-glob 'data/teacher/*/shard_*.pt' --n 200 --held-rows 200 --seed 0 --buckets zh,en,cs \
      --device mps --out out/eval/s1b_${arm%%:*}; done
```

**自检三条（各 30 s，必须写进证据）**：① 两臂 `*_teacher.wav` **逐字节相同**；② 两臂 manifest 的
`(pred_frames, dur, tokens)` 逐句相同；③ 同臂重渲一次逐字节相同（P4 后应成立；不等就别用配对口径）。

**第 2 步 · 指标**：`eval_report.py --set out/eval/s1b_$name --gate G2 --text-ckpt $TXT --skip whisper,tone,spk
--shards 'data/teacher/{bucket}_zf_002/shard_*.pt'`（≈20 min/臂）。

**第 3 步 · 判决**：`.tmp/bench/method-scout/s1b_pair.py`（配对键 = wav 文件名 `(bucket,i)`；缺行 `SystemExit`；
同目录传两次会拒绝）→ 判据 **zh Δ ≥ +0.020 且 CI 下界 > 0；en/cs ≥ −0.010**，三条全中 = PROCEED。
**离线验证已完成**：用它复算 `e2_ls vs e2_rel` 得 zh **−0.0127** / cs −0.0099 / cs ΔCER **+0.75 pp**，与 E2 公布数字逐位一致。

## 3. 形状纪律（最容易搞错的地方）

- `vh_zh_en@20000` 与 `vh_zh_en_s1b@20000` **都是 spec-only** → 两臂只差步数，**这是唯一合法比较**。
- **v1.0 = `vh_zh_en_gan`（spec + GAN）形状不同**：谱-only 天生低 **0.068(zh)/0.045(cs)**（adversarial-budget），
  直接比会把"少一个 GAN 阶段"记到 S1b 头上。`out/eval/g2` 只能作**描述性第三列**，不进判据。
- 要回答"**S1b+GAN 是否超过 v1.0**"：额外跑 GAN 3k（**2.64 h**）+ 第三臂评测（≈40 min）。且**不能用**
  `scripts/run_m4_stage2.sh`（第 33 行 `VOICES=$(voices.py …)` 读现行 config → zf_023，配第 38 行全目录 glob 会 SystemExit），
  改直接调用 `train_vhead.py` 并显式 `--voices en_af_heart,zh_zf_002 --ignore-unlisted-corpora`。

## 4. 一句话风险

**P4 之后推理是确定的，"CI 下界 > 0" 几乎白送**（同一权重重复评测量差≈0，+0.005 也能拿到 CI `[+0.002,+0.008]`）→
防误读只能靠**效应量门槛 +0.020**，CI 只用来排除"被抽样抬高"；第二陷阱是把 S1b 与带 GAN 的 v1.0 直接比（形状混淆≠步数效应）。
