# v1.1 运行状态交接（2026-11-16 09:20，compact 前记录）

> 目的：让下一位接手者（或压缩后的我）**不用重新推理**就知道：跑到哪、下一步敲什么、哪些坑已踩过。

## 1. 一句话状态

v1.1（主音色 zf_002 → **zf_023**）的 **文本端已完成（step 8000）、解码器 stage1 已完成（step 20000）**，
**GAN stage2 正在跑（09:14 step 450/3000，≈11:30 完成）**；**主链已死**（GAN 阶段 ABORT 后不会再自动继续），
后续 G3、S1b、E-V3 都要**手工接管**。

## 2. 产物与位置（都在 `checkpoints/`，非入库）

| 产物 | 路径 | 状态 |
|---|---|---|
| 文本端 | `checkpoints/text_s+mlp_zh_en_zf023/last.pt` | step 8000，voices `en_af_heart,zh_zf_023` |
| 解码器 stage1 | `checkpoints/vh_zh_en_zf023/last.pt` | step 20000，voices 同上（已核） |
| 解码器 GAN | `checkpoints/vh_zh_en_zf023_gan/last.pt` | 跑中（3000 步） |
| 语料 | `data/teacher/{zh_zf_023(24 片/12000),cs_zf_023(8/4000),en_af_heart}` | G0b 三门已过 |
| 旧 3 音色证据语料 | `data/evidence_voice3/_voice3_{zh,cs}_zf_023` | **已移出训练 glob**（见坑 3） |
| 配置 | `data/config_zh.json` = `["af_heart","zf_023"]`；3 音色副本在 `.tmp/cfg3_keep.json` | ✅ |

## 3. 下一步命令（按序）

```bash
# 1) GAN 结束后（≈11:30）：G3 评测（链已死，手工跑）
bash .tmp/bench/v2/run_g3_v11.sh            # 200/桶 + eval_report G3 + out/f0/*.npz 计数校验（应 600）

# 2) G3 通过后：S1b（谱损失 warm restart 20k，1.85 h，判"买步数"是否值）
bash .tmp/bench/s1b/run_s1b.sh              # 形状：--init-from vh_zh_en/last.pt + --steps 20000 --lr 1e-4

# 3) S1b 结束：两臂评测（同形状 spec-only vs spec-only）+ 配对判决
bash .tmp/bench/s1b/run_s1b_eval.sh         # 含 teacher-wav 逐字节自检 + 配对 bootstrap
```

判据（预注册）：**S1b 两臂 zh ΔUTMOS ≥ +0.020 且 CI 下界 > 0，en/cs ≥ −0.010**（详见 [s1b-protocol](s1b-protocol.md)）。

## 4. 队列与已关闭

- **已关闭**：训练侧目标/判别器族（E2 **CLOSE**：zh −0.0127 / cs −0.0100，cs CER +0.75 pp）、谐波轴（**≤1 dB，仪器误差 100×**）、
  静音整形（**NO-GO**，−0.040）、int8/QAT、读音通道、片段加长、flat 损失、TiTL 片段级重渲染。
- **排队**：S1b（预算）→ E-V3（style_dim 16→64 零填充，0.5 h，需重建 3 行 stub + `cp .tmp/cfg3_keep.json`）→
  SWA（0.9 h）→ epoch/配比 A/B（1.5 h）→ trunk 中间层蒸馏（1.5 h）→ **P-F0-a 精确曲线判决**（G3 产出 npz 后即可算）。
- **不投**：加宽 head/trunk（+11~12 % FLOP，2T 只剩 +11 %）、G 网格加密（+21.5 % FLOP）、任何判别器改动（E2 规则）。

## 5. 今夜踩过的坑（都已修，别再踩）

1. **`merge_teacher_shards` 是 move 不是 copy**，且归并是**追加式**（`shard_{have+k}`）→ 重建语料前必须把旧目录改名移开；
   旧 `voice=2` 分片混入 `voice=1` 目录由 **G0b voice 归属**抓到（01:46）。
2. **`make_eval_set` 的 `--voices` 缺省读现行 config** → 不显式传参会**静默换语料与教师参考**（protocol 里已写死必须传）。
3. **"移开但保留"的目录不能留在训练 glob 的父目录下**（`data/teacher/_voice3_*` 让 GAN 阶段 ABORT，08:48）；改放 `data/evidence_*/`。
4. **`pgrep -f` / `ps|grep` 会被检查命令自身的文本污染**（今夜两次假警报）→ 用 `ps -Ao pid,command | awk '$2 ~ /python/ && /train_x/'`。
5. `.tmp/bench/<子目录>/x.sh` 的 `cd "$(dirname "$0")/../.."` 少一层（三级目录要 `../../..`）。
6. `run_m4_stage2.sh` 默认 `TAG=_zh_en_gan` 且 `rm -rf checkpoints/vh$TAG` → **必须显式传 TAG**，否则删 v1.0 交付解码器。

## 6. 观测口径

- `STYLE_GRAD` 是文本端的真门（两行须非零）：v1.0 0.047/0.113，v1.1 **0.0378/0.0536**（同号同构）。
- 训练内 8 句 EVAL **只作"没崩"检查**（曾三次与 600 句结论反向）；判决只看 G3 的 600 句。
- `harm_metric` 旧绝对值**全部作废**（错位仪器）；如需谐波读数用 `.tmp/bench/harm/harm_metric2.py`（带 `--selftest`）。
