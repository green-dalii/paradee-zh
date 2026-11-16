# 数据安全审计（2026-11-16 01:20，route-audit）

## 1. 结论：**没有数据事故**

`checkpoints/vh_zh_en_v3stub/last.pt` **从未被删除**（inode=123724542，birth=mtime=ctime=2026-11-15 11:32:25/26，14,644,790 B，内部 step=3000、3 行 style）。

E-V2 在 00:29:43 报 "missing" 的真因是**路径 bug**（今晚第三次同型）：
`.tmp/bench/v2/ev2_run.sh:19` 写 `cd "$(dirname "$0")/../.."`，脚本在 `.tmp/bench/v2/` 上退两级只到 `.tmp`；
于是 `[ -f checkpoints/... ]` 检查的是 `.tmp/checkpoints/...`。铁证：`.tmp/.tmp/` 的 birth = 00:29:43，
其 `logs/ev2.log` 全文只有那一行 ABORT。已修（改 `../../..`）。

## 2. 能删/覆盖 `checkpoints/` 的调用链（全仓 grep，无 glob、无 find -delete）

| 脚本 | 行为 | 默认目标 | 风险 |
|---|---|---|---|
| `run_m4_stage2.sh:29-31` | `rm -rf checkpoints/vh$TAG` | `_zh_en_gan` = **v1.0 交付解码器** | 手跑默认参数 = 高危；chain 调用时传 `${TAG}_gan` 安全 |
| `run_m4_student_feat.sh:38-41` / `run_r2_gan_feat.sh:50-53` | 同上 | `_zh_en_sf` / `_zh_en_r2`（两次 REJECT 的证据） | 重跑即删 |
| `run_m6_export.sh:40,113-120` | `rm -rf staging`；成功后把 `models/paradee_zh_en` 移成 `.bak` 再上位 | **交付目录** | 默认 `DEC=vh_zh_en_gan`（row1=zf_002）而 config 已是 zf_023，只断言顺序字符串、不断言 ckpt 自带 voices → **会把 zf_002 贴 zf_023 标签并覆盖交付** |
| `run_m4_vhead.sh:59-71` | 不 rm 但硬编码 `--tag _zh_en` | `vh_zh_en`,`vh_zh_en_gan` | `train_vhead.py:123` resume 优先于 `--init-from` → **改写** v1.0 产物 |

## 3. 不可再生清单（夜链期间禁碰）

- **A 级唯一证据**：`checkpoints/baseline_v1.0/*`（sha256 冻结）、`models/paradee_zh_en/*`、各实验 ckpt
  （`vh_zh_en_gan3`/`vh_zh_en_pr`/`vh_ph_*`/`vh_seg128`/`vh_zh_en_flat`/`vh_zh_en_sf`/`vh_zh_en_r2`/`vh_rel_*`/`vh_style_zf023`/`vh_zh_en_v3stub`）、
  `out/eval|reports|listen|analyze/**`、`data/teacher/**`、`.tmp/bench/**` 的 verdict/json。
- **B 级 <5 min 可重建**：`vh_zh_en_v3stub`（`build_decoder3.py` 固定 seed，位级可复现）、`hotstart_pair`、`data/config_zh.json`（3 行副本 `.tmp/cfg3_keep.json`）。
- **C 级 cp 恢复**：`text_s+mlp_zh_en` ← baseline `text_side.pt`；`vh_zh_en_gan` ← baseline `decoder.pt`（sha256 实测相同）。
- **D 级需重训**：`vh_zh_en`(1.8 h)、文本端(5.3 h)、各 GAN(0.5–3 h)。

## 4. 对"并行"的操作结论

1. 只读/静态分析随便跑；2. 不启 MPS trainer/eval（chain 随后自己起）；3. **不跑** `run_m4_vhead.sh` / `run_m4_stage2.sh` /
   `run_m4_student_feat.sh` / `run_r2_gan_feat.sh` / `run_m6_export.sh` 的**默认参数**（会删/覆盖 v1.0）；
4. E-V2 可补（`cp .tmp/cfg3_keep.json data/config_zh.json` → `build_decoder3.py` → 修好的 `ev2_run.sh`），但必须在 chain 起 trainer 前。

## 5. 今夜新增的三条操作教训（2026-11-16 01:55）

1. **`merge_teacher_shards` 是 move，不是 copy**：合并后 `data/teacher_raw/<bucket>_<voice>__p*` **被移走**。
   所以链条第一次 merge 之后再想“重新归并”必须先把分片从 `data/teacher` 拿回来，或直接用 `SKIP_CORPUS=1`。
   表现：第二次启动报 `SKIP_SYNTH=1 but data/teacher_raw/... has no shards`（守卫正确，但信息指向的是“合成没产出”，真因是“已被移走”）。
2. **归并是追加式（`shard_{have+k}`）**：目标目录里若残留旧语料（例如 3 音色实验的 `voice=2` 分片），新旧会混在一个目录，
   行数看着更多但音色行错。`G0b` 的 voice 归属检查是唯一能抓到的门（本次抓到：30 片里 6 片 row=2）。
   **规矩：换音色/换配置重建语料前，先把旧目录改名移开（`_voice3_*`），不要指望覆盖。**
3. **`pgrep -f <pattern>` / `ps | grep` 会被“检查命令自身的文本”污染**：本次两次假警报（报 0 个合成进程、报有 trainer）。
   规矩：检查进程一律用 `ps -Ao pid,command | awk '$2 ~ /python/ && /train_x.py/ {print $1}'`，或 `pgrep -f` 后 `grep -v` 自身 pid。

## 6. 第三次守卫：训练 glob 扫到"证据语料"（2026-11-16 08:48）

v1.1 链在 GAN 阶段 ABORT：
`corpus directory '_voice3_cs_zf_023' must be named <bucket>_<voice>, bucket in ['cs','en','zh']`。

- **原因**：为保住 3 音色实验语料的证据，把它们移到了 `data/teacher/_voice3_*`；但 `run_m4_stage2.sh` 的
  `--data-glob 'data/teacher/*/shard_*.pt'` 会扫到它们，而该脚本**没有** `--ignore-unlisted-corpora`
  （`run_m4_vhead.sh` 与各实验脚本都有）。
- **修复**：① 证据语料移到 **`data/evidence_voice3/`**（在 data 下、但不在训练 glob 内）；② 给 `run_m4_stage2.sh` 补
  `--ignore-unlisted-corpora`，与其它脚本一致。
- **代价**：链在 08:48 于 stage1 完成后中止，GAN 需手工重启（`SRC=checkpoints/vh_zh_en_zf023/last.pt STEPS=3000
  TAG=_zh_en_zf023_gan bash scripts/run_m4_stage2.sh`，08:52 起跑），G3 也需手工接管
  （`.tmp/bench/v2/run_g3_v11.sh`，因为链已退出不会自动继续）。
- **规矩**：**任何"移开但保留"的目录都不能留在训练 glob 的父目录下**；放 `data/evidence_*/` 或 `data/teacher_bak/`。
