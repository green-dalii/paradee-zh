# 静默通过（silent PASS）缺陷审计 — 换音色暴露的一类 bug

> 触发点：2026-11-13 把中文教师音色从 `zf_001` 换成 `zf_002`。换音色本身只改一个 CLI 参数，
> 但它像一次"契约压力测试"——把所有**硬编码音色/行号**的地方照出来了，其中 4 处会让门禁
> **在没有任何报错的情况下通过**。本文件记录审计方法、发现的缺陷、修法与验证命令（可复现）。

## 1. 为什么换音色能测出 silent PASS

项目硬约束 #7：`音色行顺序 == 导出 --voices 顺序 == config.json voices 顺序`。
一旦某个脚本自己写死 `zf_001`，而语料已按 `zf_002` 合成，比较的两边就不是同一个东西。
危险的不是"报错"，而是**不报错**：`zf_001` 与 `zf_002` 都在 `hexgrad/Kokoro-82M-v1.1-zh` 里，
`load_voice()` 会成功，于是错音色被当成学生误差算进 DTW/CER，或者某个指标干脆消失。

审计方式：让一个 subagent 只读全仓（禁写、禁重活），按 `zf_|af_heart|voice-row|voices|row=`
穷举，逐条分类 A 运行期默认值 / B 换音色后不存在的路径 / C 测试夹具 / D 注释 / E 历史证据，
并标注 HIGH（静默改变数字）/ MED（响亮失败）/ LOW（纯文案）。对每条再读代码确认**失败模式**
（静默 0 / NaN / 崩 / 指标消失），而不是只看字面。

## 2. 四个 HIGH：修正前都是"看起来 PASS"

| # | 位置 | 缺陷 | 失败模式 | 修法 |
|---|---|---|---|---|
| 1 | `make_eval_set.py` `load_teacher_decoder(..., {b: ref_voice.get(b, ref_voice["en"])})` | `ref_voice` 只有 `en`/`zh` 两个键，**`cs` 桶回落到英文教师**（`af_heart`）的 style pack | G1 里每条混读句都用错音色渲染，**静默**（DTW/音色只是"偏了"） | 按桶取语言键：`ref_voice.get(b) or ref_voice[voices.bucket_lang(b)]`（`cs`→`zh`） |
| 2 | `eval_report.py` tone 分支 | `run()` 返回码被丢弃；`tone_check` 崩了 → JSON 不存在 → `.get("summary")` = None → G3 verdict 里**根本没有 tone 项** | 报告可以**完全不测声调还打印 PASS**（`all_ok` 对空 verdict 是 `None`） | 检查返回码并记录 `rep["errors"]`；G3 缺 tone 时显式写 `ok=False, note=MISSING`；有 errors 时 `all_ok=False` |
| 3 | `g2p_consistency.py` shard 交叉校验 | 磁盘上没有 shard 时打印 `-> skipped`，`all_pass` **不变** | G4 门禁在缺少唯一"落盘音素 == 训练期 A == 部署期 B"证据时仍 exit 0 | `--shard-rows>0` 时 `present=False` 判 FAIL 并说明原因 |
| 4 | `export_paradee_zh_en.py` `--voices` | 默认值还是 v1.3 的 4 音色 `af_heart,bf_isabella,am_puck,bm_fable`；docstring 声称"asserted against the config"，实际**零个 assert** | 4≠2 行会 `size mismatch` 响亮失败；但**换成同样 2 个错序**（`zf_002,af_heart`）能加载、能导出，**静默交换语种**，且 ONNX 图里没有名字，部署期无法发现 | 默认改为 `voices.voices()`；在**加载任何模型之前**断言 `--voices == config['voices']`，并按 `--config` 再校验一次 |

预检阶段又抓到**第 5 处同类**（不是 subagent 发现的，而是"真跑一遍"发现的）：

| # | 位置 | 缺陷 | 失败模式 | 修法 |
|---|---|---|---|---|
| 5 | `make_eval_set.py` `--data-glob` 匹配不到文件 | 写出一份 `utterances=0` 的空评测集并 **exit 0**，G1 日志照样说 "eval set ok" | `eval_report` 在空 manifest 上把每个指标算成 `None`，报告可以"没有分母地通过" | 无行即 `SystemExit` + 可操作提示；单桶缺行只 WARN |

这也是"门禁可以什么都没测"的变体：**空的输入**同样能骗过下游。所以验收工具除了"指标缺失要判失败"，
还要"**输入为空要判失败**"。

另 3 个 MED 也一并修了：`corpus_gate.py` 只校验行号不校验**音色名**（现在按 config 推导并断言名↔行一致）；
`tone_check.py` 未映射的桶**静默回落 row 0**（英文音色去对中文 F0）；`make_eval_set.py` 用 `v=="af_heart"`
当"语言判别器"（改用 `config['languages']`）。

## 3. 单一口径：`scripts/voices.py`

修法的根子是**消灭各自为政的默认值**，而不是把 16 个文件的 `zf_001` 改成 `zf_002`（下次换音色再犯一遍）。
新增 torch-free 的 `scripts/voices.py`，`data/config_zh.json` 是唯一真源：

```
$ python scripts/voices.py
voices     ['af_heart', 'zf_002']
--voices   en_af_heart,zh_zf_002
refs       en=hexgrad/Kokoro-82M:af_heart,zh=hexgrad/Kokoro-82M-v1.1-zh:zf_002
zh glob    data/teacher/zh_zf_002/shard_*.pt
```

被改造的调用点：`train_text`（`--voices`/`--eval-ref-voice`）、`train_vhead`、`gen_teacher_multi`（BUCKETS
的 voice 与 row）、`g2p_consistency`、`listen_pack`、`save_hotstart_pair`、`tone_check`、`make_eval_set`、
`eval_report`、`corpus_gate`、`export_paradee_zh_en`、`hotstart`（`REPO_FOR_LANG`）、四个 `run_*.sh`
（`VOICES`/`ZH_SHARDS`/`ZV`/`ZR`）、`make_configs`（`note` 字段）。

其中 **`--eval-ref-voice`** 是最隐蔽的一处：它决定训练期自由跑评测用哪个教师音色渲染参考。
默认还写死 `zf_001` 时，`load_voice()` 成功、不报错，但学生音频被渲染成错音色后与真 `zf_002`
语料音频比 DTW —— **音色差被算成学生误差**，G1 的 `dtw_le` 直接判错。

部署运行时 `paradee_zh.py` 不再需要音色名：新增 `resolve_voice()` 接受逻辑标签
（`zh`/`cs`/`en`，从包内 `config.json` 的 `languages` 解析），未知名字仍抛 `ValueError`
（**不回落 row 0**）；`golden_zh_en.json` 的 `voice` 字段也改成逻辑标签，换音色不再作废 G4 夹具。

## 4. 验证（可复现）

```bash
PY=vendor/paradee/training/.venv/bin/python
$PY scripts/voices.py --selftest          # 用"假想换音色 zf_078"重写临时 config，验证 6 项派生值全部跟随
$PY -m py_compile scripts/*.py            # 全脚本编译
for f in scripts/*.sh; do bash -n $f; done
$PY scripts/export_paradee_zh_en.py /nope.pt --text /nope.pt --voices zf_002,af_heart
#   -> 1 秒内 SystemExit：export --voices [...] != ...['voices'] [...]（AGENTS.md #7），
#      证明"错序导出"在加载模型之前就被拦住
$PY scripts/eval_report.py --set <set> --gate G3 --skip whisper,tone,spk,utmos,cer,dtw
#   -> | tone_zh | None | {... 'MISSING: tone metric was not produced'} | FAIL |   （修法 #2 的行为证据）
```

`voices.py --selftest` 的输出（本次实测）：live 3 项 PASS + 假想换音色 6 项 PASS → `SELFTEST: PASS`。

预检阶段（真跑真实分片）另外验证了今晚链路会走到的四段：

```bash
# G0b 对三个桶的真实分片都跑过：zh 正文 4.31 字/秒、OOV=0、voice 行正确；cs 3.32 字/秒、OOV=0；en 0 problems
$PY scripts/corpus_gate.py --glob 'data/teacher_raw/zh_zf_002__p0/shard_0000.pt' --expect '' --out /tmp/g0b.json
#   故意传错行号 --bucket-voice 'en=1,zh=1,cs=1' -> AssertionError 点名 'en': (1, 'af_heart')（秒失败）
# M3 训练通路 12 步冒烟（新音色 + 新参考音色）：row1=zh_zf_002、eval teachers zh=zf_002、
#   VOICE_PROBE 证明 row0 扰动只动 row0、两行 style 梯度都在动且不同、2.42 s/step
# G1 评测集通路（含 cs 教师包修法）：cs/en/zh 各 3 句；再跑 eval_report --gate G1 出 DTW/tone/verdict
$PY scripts/eval_report.py --set <set> --gate G1 --text-ckpt checkpoints/hotstart_pair/text_side.pt \
    --shards 'data/teacher_raw/zh_zf_002__p0/shard_0000.pt' --skip whisper,spk,utmos,cer
```


## 5. 教训（写进流程，不只写在纸上）

1. **门禁必须能区分"通过"和"没测"**。`all_ok = all(...) if verdict else None` 这种写法在"指标消失"时
   等于放行；缺指标要显式 `ok=False`。
2. **`run()` 的返回码是证据的一部分**，丢弃它等于允许子进程崩了还出报告。
3. **默认值就是契约**。同一个概念（教师音色/风格行）在 N 个脚本里各有一份默认值，就必然漂移；
   要么集中到一处，要么从 config 推导。
4. **断言要放在能最早失败的位置**（导出顺序的断言放在 `torch.load` 之前：1 秒失败 vs 加载完才失败）。
5. 换音色、换桶、换语种这类"看起来只改一个参数"的操作，**是**一次契约压力测试，值得专门跑一遍审计。

## 6. 夜间链路预检清单（2026-11-13 18:45–19:00，全部在真实数据上跑过）

无人值守的长夜链是 `M2 收尾 → 归并 → G0b → M3 → G1 → M4 → G2`。**每一步现在都至少真跑过一次**，
而不是"写完就当它能用"：

| 步骤 | 预检方式 | 结果 |
|---|---|---|
| 归并 | `--dry-run` 看全局重编号计划；再用 2 个真实分片（symlink）走一遍**写入**路径 | 计划正确（zh p0→0000-0003、p1→0004-0007）；输出 `shard_0000/0001` + meta 重写（`shard/start/end`）+ `source_shard`/`source_part` provenance 齐全，`torch.load` 可读 |
| G0b | 三桶真实分片各跑一次 | zh 正文 4.31 字/秒、cs 3.32、en 0 problems；OOV=0；voice 行正确；故意传错行号 → 断言秒失败 |
| M3 训练 | 12 步冒烟（新音色 + 新参考音色） | `row1=zh_zf_002`、eval teacher `zh=zf_002`、`VOICE_PROBE` 路由证明、两行 style 梯度在动且不同、2.42 s/step |
| G1 评测集 | `make_eval_set --dec teacher` 真跑 | cs/en/zh 各 3 句；cs 桶解析到 zh 教师包（修法 #1 的通路） |
| G1 报告 | `eval_report --gate G1` 真跑 | DTW / tone / verdict 全部产出；`report.md` 正常 |
| tone 门 | 用 `checkpoints/hotstart_pair` + 真实 zh 分片 | summary 5 个键与 `eval_report` markdown 索引完全对齐（缺键会 KeyError） |
| M4 | 12 个命令行开关逐一在 `train_vhead.py` 验存在；内存门 abort 路径实测 | 全 OK；内存门已改为 10×60 s 重试 + 点名占用者 |
| **M3 内存画像** | 读 `load_rows()`：`lean()` 在非 `--through-decoder` 时会 **drop `audio`** | 24k 行约 **2.8 GB**（不是 M4 的 9.1 GiB），21:30 起跑内存无风险 |
| G2/G3 依赖 | conda `ai` 环境逐模块 import + 三份权重文件 | `sherpa_onnx`/`whisper`/`onnxruntime`/`opencc` 全 OK；Paraformer/CAM++/UTMOS 权重在位 |

另外产出了新音色的教师试听包 `out/listen/zf_002_corpus/`（10 条 + `montage.wav`），换音色的人耳验收有了文件。

## 7. 第二轮审查：训练与门禁代码（2026-11-13 19:00–19:20）

第二轮把审查对象从"音色默认值"换成"**今晚真的会执行的训练与门禁代码**"，又拿到 5 个 HIGH。
共同形状仍是"不报错但结论错"，但更隐蔽：它们都发生在**恢复路径**或**汇总结论**上。

| # | 位置 | 缺陷 | 操作员会看到 | 修法 |
|---|---|---|---|---|
| H1 | `run_g1_then_m4.sh` | 只测 `[ -f last.pt ]`。M3 只在 500 步边界存盘，所以 step 7999 被杀 → `last.pt` 是 7500；G1 会为**半训练模型**出正式报告，`dur_mae` 还取自更早的 EVAL 行 | 一份外观正常的 G1 报告 | 读 `ck["step"]`，必须 == `M3_STEPS`（默认 8000）；否则 `G1: NOT MEASURED` 且不发布结论（M4 照跑） |
| H2 | `eval_report.py` | `GATES["G2"]["utmos_en_min"]=4.2` **定义了从未被引用**，G2 无法被自己的自然度指标判失败，只能被 G1 那套判据判 | `G2: PASS` 而英文 UTMOS 远低于 4.2 | 新增 `utmos_en` 判据，缺失即 FAIL |
| H3 | `eval_report.py` | 训练日志缺失/无 `dur_mae` 时 G1 静默通过（与已修的 tone 同源） | `G1: PASS` 而根本没测时长误差 | 统一的 fail-closed 补缺检查，覆盖"日志不存在"与"日志在但字段缺" |
| H4 | `run_m4_vhead.sh` | G2 的三条命令全不取返回码，失败仍打印 `M4 + G2 done`，还可能显示上一轮的 `report.md` | 昨晚的 G2 报告冒充今晚的 | 取码 + ABORT + `report.md` 存在性 + `G2: PASS` 才收工 |
| H5 | `run_g1_then_m4.sh` | 文件头写"每步失败即停"，代码把 G1 失败降为 WARN、M4 不取码、末尾无条件 `all chains finished`，**脚本恒 exit 0** | 早上只看日志尾行的人被误导 | 只有 G1 与 M4 都成功才 `exit 0` |

MED 同批修掉：`corpus_gate` 的语速门只打印不判失败、整桶缺失不与 `--expect` 比对；
`make_eval_set` 的 `pred_dur` 缺上限（会让 `dtw_l1` 的 `[n,m,80]` 矩阵 OOM）、教师 wav 复用旧文件
（换音色后参照变旧）；`merge_teacher_shards` 用 `move` 却在重跑时从 0 重编号（会覆盖已归并分片，
现改为从已有分片数续编号）；`plot_training` 的损失分量面板永远画 dict 里前两个 run（M4 期间图是错的）、
`s/step` 解析在 `continue` 之后是死代码（`summary.json` 里恒为 null）。

**一个自己踩到的同型坑**：`if ! cmd; then … exit=$?` 里的 `$?` 是**取反后**的状态（恒 0），
日志会把错误码报成 0。必须先 `cmd; RC=$?` 再判断。

**未修但记录在案**（都不影响今晚正确性，属恢复路径或外观）：vhead 在 NaN 中止时写的 ckpt 缺
判别器状态（导致"重跑同一命令"报 resume/gan mismatch）、chain 无 flock（**只能有一个实例**，
重挂前先 `ps` 确认）、`style_used` 不进 ckpt（续跑时 style 梯度证据窗变短）、看板吞异常
（解析坏了表现为"看板冻结"而非报错）、`corpus_gate` 的 `total_audio` 变量未累加。

## 8. 实战事故：链在 20:17 全线停摆（2026-11-13 20:14–20:26）

M2 合成在 20:14:11 收官（zh 24 片 / cs 8 片 / en 17 片，全部 exit=0，45.46 h 音频，10.41 GB）。
随后**两个问题接连触发**，把整条链打停。记下来，因为两个都属于"预检没覆盖到的那一类"。

### 8.1 `done` 行契约被破坏 → 链白等 12 h

`run_m2_voice.sh` 收尾时：

```bash
grep -E "^exit=" m2_status.txt | tr '\n' ' ' >> m2_driver.log    # 没有行尾换行！
echo "done $(date)" >> m2_driver.log                            # 于是接在同一行
```

结果文件变成 `exit=0 cs exit=0 zh_p1 exit=0 zh_p0 done 2026-11-13 20:14:11` **一行**，
而 `run_m2_m3_chain.sh` 判的是 `grep -q "^done "`（行首锚定）→ 永不匹配 → 等到 720 分钟后
`ABORT: M2 driver never finished`。**整晚会白扔。**

处置：把数据文件补一个换行（链在 1 分钟内接上：merge 幂等 → G0b），并修脚本
（`echo >> file` 后再写 done），同时在脚本头写明契约"m2_driver.log 必须有一行以 `done ` 开头"。

**教训**：`tr '\n' ' '` 这类"把多行压一行"的写法后面**必须**补换行；跨脚本的日志契约要写成注释契约，
而不是靠两边各自记忆。这个 bug 用 `--dry-run`/单测很难发现，因为两边各自都"正确"。

### 8.2 语速门按行走 → 误杀合法语料（我自己刚引入的）

G0b 报 `cs body rate outside 3.2-6.8 hanzi/s: 1465/4000`。查分布：zh p5/p50/p95 = 3.87/4.32/4.75，
cs = 2.83/3.32/3.80 —— cs 的**中位数就在 3.32**，而 3.2 的下界是我当天从"混读句 3.2–6.8"沿用来的。
再按术语数分组抽样（1500 行）：1 个英文词 → 2.80 字/秒，2 个 → 2.67，3 个 → 2.55 —— 术语越多，
汉字/秒 天然越低（英文词占时间但不贡献汉字），而语料正是**按 1/2/3 术语分层**的。

**所以问题不是语料，是我的门**：一个合法语料必然有分布，门应该判**分布**而不是每一行。
改为分位数门（p5/p95 落在分桶带内，带 = 实测值 ±7%）：zh [3.60, 5.00]、cs [2.60, 4.20]，
行级越界只作 note 打印。这样"整段速度错了"（speed_callable 失灵、采样率错）仍会被抓住，
而短混读句的天然慢速不再误杀。

### 8.3 连带效应：G1 watcher 看到 ABORT 就去跑 M4

`run_g1_then_m4.sh` 的等待循环把 `ABORT` 也算终结条件，于是 20:17:32 它跳过 G1 直接
`bash scripts/run_m4_vhead.sh`（M4 真的起来了）。设计上 M4 与文本端解耦、单独跑不算错，
但那一刻 M3 根本没跑过，等于把整晚的算力从"文本端"挪到"解码器端"。
处置：杀掉 M4 与 watcher，轮转 `chain.log`/`g1_then_m4.log` 到 `*.attempt1.log`（保留证据），
修好 G0b 后重挂两者（新 chain.log 从零开始，避免 watcher 再次看到旧的 ABORT 行）。

**教训**：看门狗的"提前跳出条件"要收窄到"它真正要等的事件"。`ABORT` 是个通用词，
用它当跳出条件等于把"上游任何失败"都翻译成"现在该跑下游"。

## 9. M3 连续两次 MPS OOM（2026-11-13 20:24 → 20:57，第三次才跑住）

M3 首次起跑（20:24）在 **step ~130** 崩，第二次（20:39）在同一位置再崩。两次都发生在
内存看起来充足的时候（第二次崩时 `free+inactive` 还有 18.3 GB）。原文：

```
RuntimeError: MPS backend out of memory
  (MPS allocated: 4.19 GiB, other allocations: 38.24 GiB, max allowed: 42.43 GiB)
  Tried to allocate 4.00 MiB on shared pool.
```

**判读**：这不是"机器没内存"，而是 PyTorch MPS 分配器的预算口径问题——

```
可用预算 = max allowed (42.43 GiB) − other allocations (38.24 GiB) ≈ 4.19 GiB
```

而 `other allocations` 在 macOS 上统计的是**系统级统一内存占用**（含被杀的 M4 进程尚未回收的
页、21.9 GB 的 swap 遗留、以及 4 进程合成留下的页缓存），跟本进程真实需求无关。于是无论机器还有
多少空闲，我们能用的都只有 ~4.2 GiB，而 M3 在 bs 32 下的峰值恰好顶在这条线上。

**修法**：`run_m2_m3_chain.sh` 在 M3 前 `export PYTORCH_MPS_HIGH_WATERMARK_RATIO=0.0`
（错误信息自己给的建议：解除上限）。这只影响 PyTorch 自己的软上限，M3 真实需要 ~5 GB、
机器有 18 GB 空闲，不会引发 swap 雪崩。第三次起跑（20:51）**顺利越过 step 250**（此前两次都死在 130）。

**教训**（两条，都属于"上一次事故的连带伤害"）：
1. **看门狗把上游失败翻译成"跑下游"是有代价的**。20:17 G1 watcher 看到 ABORT 就起了 M4（真的跑了
   1050 步、占了 ~10 GiB），我 20:20 杀掉它，但它留下的 MPS/页缓存没立刻回收 —— 8 分钟后 M3 就撞墙。
   M4 与文本端虽然解耦，但**它们共享同一台机器的显存**，所以"失败后自动跑另一半"不是免费的。
2. **杀掉一个吃 10 GiB 显存的训练进程后，要等内存真的回来再起下一个**，并且要检查它留下的
   checkpoint（`checkpoints/vh_zh_en` 留在 step 500/1000，会让真 M4 走 resume 而不是热启动——已删）。

## 10. MPS 内存：`watermark=0.0` 是错的方向（2026-11-13 21:20–22:00）

§9 里为了绕过 OOM 把 `PYTORCH_MPS_HIGH_WATERMARK_RATIO` 设成 0.0（解除上限）。**这是错的方向**，
跑起来之后立刻显形：M3 进程 RSS 只有 1 GB，但系统被压缩了 13.5 GB、swap 涨到 60 GB、free 掉到 0.1 GB，
最后被系统 SIGKILL。

**关键实测**（新进程里查 PyTorch 自己的账）：

```
torch.mps.recommended_max_memory() = 24.96 GiB
torch.mps.driver_allocated_memory() = 0.00 GiB      # 干净进程里"other"就是 0
默认 1.7x 上限 = 42.43 GiB -> 可用 42.43 GiB
```

所以之前那条 `other allocations: 38.24 GiB` **是系统级内存压力的症状，不是我们进程的属性** ——
当时有一个被误杀未回收的 10 GiB trainer + 4 进程合成的页缓存。解除上限并不能解决它，只会让
PyTorch 的缓存分配器**无约束增长**，把系统推进压缩/换页，再被 OS 杀掉。

**最终配置**（三件一起才稳）：
1. `PYTORCH_MPS_HIGH_WATERMARK_RATIO=1.7`（**默认值，显式写出来当文档**）；
2. 训练循环里每 100 步 `torch.mps.empty_cache()`（`train_text.py` / `train_vhead.py`）——
   这是压制缓存放大的关键；
3. **同一时间只跑一个吃显存的进程**（不要与 synth / 另一个 trainer 并行）。

实测效果：step 2.06 s/步、swap 从 85 GB 回落到 ~10 GB 且增长明显变缓。

**教训**：报错信息自己给的建议（"use PYTORCH_MPS_HIGH_WATERMARK_RATIO=0.0"）是**应急手段不是修复**。
先用 `torch.mps.*` 三个查询函数把"谁在占、还剩多少"量出来，再决定是限流还是减少需求。

## 11. 训练中的评测是内存尖峰（2026-11-13 23:20，第三次死亡）

M3 跑到 step 2050（首次评测之后）又崩一次。原文这次指向了**评测**，不是训练步：

```
File ".../kokoro/istftnet.py", line 369, in _residual
RuntimeError: MPS backend out of memory
  (MPS allocated: 5.40 GiB, other allocations: 37.08 GiB, max allowed: 42.43 GiB)
```

**为什么是评测**：训练步张量很小（4.2M 模型、bs 32、短序列），但 `evaluate()` 要用**冻结的教师解码器**
（Kokoro 的 iSTFTNet）渲染整句；它把 80 维特征上采样到 24 kHz，是全流程里最大的单次分配，峰值 ≈5.4 GiB。
而 1.7× 上限（42.43 GiB）在 `other allocations` ≈37 GiB 时只剩 ~5.4 GiB —— **正好卡在边界上**，
所以两次都死在第一次评测（step 2000）。

**修法（两件一起）**：
1. `evaluate()` 前后各 `torch.mps.empty_cache()`：把训练缓存先还给系统，再给解码器；
2. 水位上限 1.7 → **2.0**（49.9 GiB 总额）。我们的常驻用量只有 ~6 GiB，抬高的是**护栏**不是用量。

**副产物**：这次死亡证明了 `watch_m3.sh` 的价值 —— 它 60 秒内自动从 step 2000 续跑，
并正确恢复了 `style_used=[2000, 2000]`（M8 的 ckpt 持久化在生产里验证通过）。
"被杀 → 自动续跑"现在是一个**已验证的路径**，不再是纸面设计。

## 12. 一类"反向静默失败"：**门槛定得比参考实现还严**（2026-11-14 00:55）

前 11 节讲的都是"该失败却通过"。这里相反：**该通过却必定失败** —— 我们的 G1/G2 DTW 门槛是
在没有数据时拍出来的，比 Paradee 论文自己达到的水平还严。

论文实测（`reference/Paradee-...pdf.md` 第 126/150 行，同一 `common.compare` 口径）：

| 参考点 | DTW log-mel |
|---|---|
| 教师 text side（地板） | **0.12** |
| 论文学生 s+MLP（text side，经教师解码器） | **0.91** |
| 论文完整学生（text side + decoder） | **0.81** |

我们的门槛（`reference/paradee_zh_en_feasibility_v2.md:497-498`，写方案时拍的）：
- **G1 ≤ 0.60**（经教师解码器）
- **G2 ≤ 0.40**

也就是说：**论文自己的成品学生（0.91 / 0.81）放到我们的 G1/G2 门槛下会判 FAIL**。这不代表我们训练坏了，
只代表门槛不是从数据来的。

实测对照（今晚 M3 的真实轨迹，中文 3 桶、24k 语料）：
step 200 1.32 → step 2000 **0.743** → step 4000 **0.709**。已经优于论文 s+MLP 的 0.91。

**处置（不改门槛，先给锚点）**：
1. `eval_report.py` 的 `GATES` 注释里写上论文的三个锚点，报告里同时打印"本模型 vs 论文 vs 教师地板"；
2. 建议的**校准门槛**（待用户拍板，不自行放宽）：G1 ≤ **0.75**、G2 ≤ **0.65** —— 都要求"比论文更好"，
   同时仍能抓住真正退化的模型；
3. 判读顺序永远是：**先看 UTMOS / CER / 召回这些绝对指标**，DTW 只作为"韵律是否跟得上"的辅助；
   论文自己也说 DTW 对自由跑的学生会饱和（3% 语速差就能得 0.36）。

**教训**：写方案时拍的门槛要标注"目标值 / 待校准"，并附上参考实现的实测数字。否则长夜跑完，
拿到的是一份"FAIL"和一句"其实比论文好"，这比没有门槛更糟。

### 11.1 把同一护栏铺到整条链（2026-11-14 02:15）

M3 的评测尖峰（§11）不是孤例：**任何"渲染整句音频"的步骤**都有同样的分配模式。所以护栏现在覆盖
全链，一处不落：

| 步骤 | 护栏 |
|---|---|
| M3 训练 + 训练中评测 | `run_m2_m3_chain.sh` export 水位 2.0；`train_text.evaluate()` 前后 `empty_cache()` |
| **G1**（`make_eval_set` 渲染 600 条 + `eval_report`） | `run_g1_then_m4.sh` export 水位 2.0；`make_eval_set` 每 20 条 `empty_cache()` |
| **M4** 训练 + 评测 | `run_m4_vhead.sh` export 水位 2.0；`train_vhead.evaluate()` 前后 `empty_cache()` |

注意 `run_g1_then_m4.sh` 是被**看门狗另起的进程**，不继承 chain 的 `export`，所以它必须自己设 ——
这类"环境变量只在某个子树里生效"的坑，正是不写全就会在凌晨三点炸的那种。

## 13. GAN 阶段的吞吐是"每步固定成本"，上游的 10k 步配方在今晚跑不完（2026-11-14 06:10）

stage2 一开跑就是 **3.6 s/步**（stage1 是 0.33 s/步，慢 11 倍）。实测两次确认：

- 19:57 的 2 步冒烟（bs 4）：**3.03 s/步**
- 06:10 正式 stage2（bs 8，200→250 步）：**3.60 s/步**

**关键判读：把 bs 从 4 提到 8，每步时间几乎不变** → 这是**每步固定开销**，不是吞吐问题
（判别器的前向/反向 + adv/fm 损失引入了一次与 batch 无关的成本，很可能有算子走 CPU/同步）。
所以"调小 batch 加速"这条路是错的。

**后果**：上游配方 10k 步 × 3.6 s = **10 小时**，今晚（06:10 才开始）不可能跑完。

**处置（记录在案，不静默改配方）**：
- 新增 `scripts/run_m4_stage2.sh`，把 GAN 步数变成**显式参数**（`STEPS=3000` 默认），
  注释里写清"上游 10k，本机实测 3.6 s/步 → 10 h，故按今晚预算砍到 3000（≈3 h）"；
- 同时把 G2 报告从 `run_m4_vhead.sh` 里抽成 `scripts/run_g2_report.sh`，这样重定预算的 stage2
  仍然产出**同一套 gated 报告**（不会因为换了入口就少一列指标）；
- 3000 步够不够，由 **G2 的 UTMOS** 说话：论文说纯谱损失的解码器听感是"机器人 + 第二个人声"
  （UTMOS 2.98），GAN 就是修这个的。若 G2 的 UTMOS 明显低于教师，下一步应把 GAN 步数补回来，
  而不是接受现状。

**教训**：配方里的步数是"参考实现机器上的时间"，换机器后**先测吞吐再定预算**；
把预算做成参数并写下理由，比悄悄改 magico 数字强。

## 14. M6 预演抓到两个 bug（2026-11-14 06:20–06:35）

在 stage2 还在跑的时候，用 **stage1 的解码器**（结构相同、只是弱一点）把整条 M6 交付链预演了一遍：
导出 → int8 → G4 金句 → G4 G2P 一致性 → 单线程 RTF。抓到两个问题：

### 14.1 导出成功却 exit 139（"假失败"）

`export_paradee_zh_en.py` 打完全部产物后**在收尾时 SIGSEGV**：

```
af_heart: export vs training code, max abs diff 2.62e-04 (...)
exported models/smoke_m6/paradee.onnx: 34.8 MB
int8 weights for 105 tensors, ... -> models/smoke_m6/paradee_int8.onnx: 8.46 MB
paradee_int8.onnx: 57.0s audio in 1.57s -> 36.4x realtime
Segmentation fault: 11        # exit 139, AFTER all work was done
```

这是仓库里已知的 macOS 静态析构崩溃（`g2p_consistency.py` 早就用 `os._exit()` 绕过并写在注释里）。
但 `run_m6_export.sh` 把它当失败 → **一次完美的导出被判失败**。
修法：导出脚本末尾 `sys.stdout.flush(); sys.stderr.flush(); os._exit(0)`（与 G2P 门同款）。

**教训**：同一个平台坑，一处修了不代表别处没有；**"成功但退出码非零"** 是流水线最阴的一种失败。

### 14.2 英文参考也被 `cn2an` 转换 → 英文 CER 虚高

`make_eval_set.py` 对所有行无条件 `cn2an.transform(ref,'an2cn')`（AGENTS #12 的要求）。
但 #12 的理由是**中文前端的数字读法**（"2024"→"二零二四"）；**英文前端相反**——它把 "2015" 读作
"twenty fifteen"。于是参考被写成 `asofaugust二千零一十五...`，而 ASR 转写是
`asofaugusttwentyfifteen...`，**一句完全正确的话被算成 48.5% CER**。

实测证据（导出模型的 held wav）：
```
ref_norm (错的): asofaugust二千零一十五therewere一百六十九proposedtargets...
hyp           : asofaugusttwentyfifteentherewereonehundredsixtynineproposedtargets...
-> "CER" 0.485   （句子其实读对了）
```
修法：`cn2an` 只对 `zh`/`cs` 桶应用，英文桶保持原文。

**顺带确认一个口径限制**：英文 CER 用 **Paraformer-zh** 测（`asr_zh_cer.py`）本身就不准（它认不出英文），
所以英文 CER 只能做**学生 vs 教师**的相对比较；要绝对 WER 得用 Whisper。

### 14.3 预演的正面结论（重要）

用这份 **stage1 解码器**（还没上 GAN）导出的 int8 模型：

| 检查 | 结果 |
|---|---|
| int8 体积 | **8.46 MB**（门 ≤9） |
| fp32 导出 vs 训练代码 | max abs diff 2.6e-04 / 1.7e-04（两音色） |
| durations 自洽 | `sum(durations)*600 == len(wave)` ✅ |
| **G4 金句回归** | **PASS**（20 句 × 2 音色，G2P 全一致） |
| **G4 端侧 G2P 一致性** | **PASS**（zh 113/113、en 110/110、cs 109/109，OOV=0） |
| **中文可懂度**（金句 5 句，导出后的 int8） | **CER 0.00%** |
| UTMOS（导出时 8 条 held wav） | **4.20–4.49** |
| 单线程 RTF | 35.9–36.5×（**非空闲机器**上测；门 40×，需空闲复测） |

也就是说：**交付链路已经能用**，GAN 阶段只是把自然度再往上推。

### 14.4 新写的验收脚本自己踩了同一个坑（2026-11-14 07:20）

为把交付验收固化成一条命令，新写了 `scripts/verify_artifact.sh`（体积门 → G4 金句 → G4 G2P →
**中文 CER** → UTMOS → RTF）。写的时候自己犯了两个刚清理过的错，**都被实测抓出来**：

1. **`cmd | tee` 让 `$?` 变成 tee 的状态** → RTF 门永远 PASS（36.5× 也报 PASS）。
   这是本项目反复出现的第一类静默失败。改法：`cmd > log; RC=$?; tee -a log < log; chk "$RC"`。
   顺带说明 `${PIPESTATUS[0]}` 也不能用——它指的是**上一条**管线，而那条被我改成了单命令。
2. RTF 基准循环里把 `_` 同时当循环变量和累加器，静默算错（`for _ in range(n): _ += ...`）。

**当前结论（诚实版）**：在 stage2 训练占着 MPS 的情况下，int8 产物单线程 **36.4–38.0× RTF**，
低于 40× 门。这个数**不能**当结论——历史上同一份代码在 4 进程合成时读到 25–29×、空载时更高。
所以 G4 的 RTF 必须在**训练全部结束、机器空闲**时重测一次才算数。

## 15. **两个 DTW 数字不是一回事**（2026-11-14 09:30，M4/G2 收尾时的关键判读）

今晚出现过三个 DTW，它们容易混：

| 数字 | 出处 | 测的是什么 | 能否与论文 0.81/0.91 比 |
|---|---|---|---|
| **0.5347** | `train_vhead.evaluate()`（stage2 收尾） | **教师强制**：把语料行的 `asr/F0/N` 直接喂给解码器，只考解码器保真度 | ❌ 不可比（比论文容易得多） |
| **0.8315** | G1（文本端经**教师**解码器） | 文本端自己预测特征 → 教师解码器 | ✅ 对应论文的 0.91 |
| **1.0748** | G2（完整学生：文本端 + **自己的** vhead） | 文本端自己预测特征 → 学生解码器 | ✅ 对应论文的 0.81 |

**关键发现**：论文里"学生解码器比教师解码器更宽容"（0.81 < 0.91），**我们相反**（1.07 > 0.83）。
说明我们的 vhead 在自由跑时**放大**文本端的特征误差，而不是吸收它。

**诊断**：vhead 是**在教师特征上训的**（语料里的 `asr/F0/N` 都是教师的），推理时却要吃**学生预测的特征**——
训练/推理分布不一致。3000 步的 GAN 只修了"听感"，没修这个分布错配。

**下一步选项（按性价比排序，写进交接）**：
1. **用文本端预测的特征微调 vhead**（free-running features）——直接对准错配；需要先跑一遍文本端把特征缓存下来，
   再训 vhead（或在线生成）。这是最对症的一步。
2. 把 GAN 步数补回 10k（本机 3.6 s/步 → 10 h），只修听感、不一定改善 DTW。
3. 接受现状：CER 已与教师持平（zh +0.17 pp、cs −2.65 pp、en −0.22 pp）、UTMOS en 4.37（门 4.2 已过）、
   说话人相似度比值 ≈1.02；DTW 只反映韵律谱距离，不是可懂度。

**教训**：同一个指标名在不同代码路径下可以是两件事。报告里必须写清"教师强制 / 自由跑"，
否则会拿 0.53 去对论文的 0.81，得出"我们赢了 0.28"的错误结论。

## 16. 用文本端预测特征训 vhead：三个自己踩的坑（2026-11-14 上午，stage 3 开工）

stage 3 的目标见 [why-cs-beats-teacher §6](why-cs-beats-teacher.md)：把"解码器放大上游误差 1.29×"
改成"解码器吸收上游误差"。实现（`train_vhead.py --feat-ckpt`）在第一个小时里踩了三个坑，
**每一个都不报错、只是让数字变难看**，所以记在这里。

### 16.1 全零 padding 让文本端看起来慢 1.8×

`student.duration_proj` 的输出**没有 mask**：一个 padding 位照样预测 ~3 帧。
批处理（bs 8）里短句补到 batch 最长，`pred_dur.sum()` 把 padding 也算了进去 →
FEATSTAT 报 `frames_s_per_t = 1.825`，即"文本端比教师慢 82%"。
但单行推理的比值是 0.97–1.03，G1 的 `dur_mae 3.74 ms` 也对得上——所以是**批处理路径独有的假象**。
修：`pdur[i, L:] = 0`（在变成帧之前清零）。
**判据**：任何"批处理"的评测路径都必须和单行路径对过一次账，否则 batch 里的 padding 会悄悄改变结果。

### 16.2 「裁到 min(Fr_s, Fr_t)」会教模型压缩语音（最严重）

第一版实现把学生特征裁到 `min(学生帧数, 教师帧数)`，然后用教师音频当目标。听起来无害，
实测逐行帧差：**中位 4 帧、p90 12、最大 32 帧（0.8 s）**，11.7% 的行差 >10 帧。
于是训练样本变成"用 253 帧的特征序列去对齐 241 帧的教师音频"——**模型被教着把语音压快**。

症状（都不是报错）：
- mel 损失停在 **1.89**（教师强制训练时同阶段是 ~0.95）；
- 自由跑 DTW 从 0.79 涨到 **1.43**（step 1000）；
- raw_l1（不对齐时的谱距离）**2.74**，而有对齐时是 0.98。

修：`_warp_index()` —— 用**两边的逐音素时长**把学生特征沿"相对音素位置"重采样到教师的帧轴上。
教师音频**不动**（保持精确目标），只让特征的*取值*来自学生、*时间轴*与教师一致。
修后 mel 0.95–1.03、raw_l1 0.98（见 §16.1 的同一个 eq）。

**教训**：蒸馏里"把学生特征给教师音频当输入"必须**逐音素对齐**再做，否则你训的是变速不变调。

### 16.3 `checkpoints/vh_$TAG` 是 `vh__zh_en_sf`（双下划线）——"清理旧 run" 一直是空操作

`train_vhead.py` 里是 `f"checkpoints/vh{A.tag}"`，而 `A.tag` 自己就以 `_` 开头（`_zh_en_sf`），
所以真实路径是 `checkpoints/vh_zh_en_sf`；两个 driver 脚本却写成 `checkpoints/vh_$TAG` →
`vh__zh_en_sf`（不存在）。后果：
- "removing stale checkpoints/..." 这句**永远只删除空气**；
- 于是新阶段**静默 resume 了上一个阶段的 checkpoint**（10:44 那次在 step 1050 接着跑，
  而不是从 0 开始）；
- 脚本结尾打印的 "next: DEC=checkpoints/vh$TAG/last.pt" 也指向不存在的路径。

已在 `run_m4_stage2.sh` / `run_m4_student_feat.sh` 修成 `vh$TAG`。
**判据**：脚本打印的路径，下一次运行前必须 `ls` 得到；否则那条语句就是装饰品。

## 17. 混读为什么比教师好：不是指标 bug（2026-11-14）

完整证据与对照实验见 [why-cs-beats-teacher.md](why-cs-beats-teacher.md)。一句话：
**文本端不动、只换解码器**——学生特征 + 教师解码器 → cs CER 14.57%；学生特征 + 我们的 vhead → 9.91%；
教师本身 12.64%。所以**混读优势 100% 来自解码器**：我们的 vhead 是跨音色共享的，
英文咬字学自真英文教师 `af_heart`，渲染中文音色下的英文时保留咬字、只换音色。
教师自己不可能做到（它的中文解码器只会自己的"中文腔英文"）。
**不要再把"学生 CER 更低"当数据泄漏去查**；已用两套 ASR、逐行对齐、跨桶对照、文本端固定对照查完。

## 18. RTF 的"机器是否空闲"守卫第一次就是失效的（2026-11-14 11:20）

`scripts/rtf_bench.py` 的第一版用 `subprocess.run(["ps","-Ao",...], text=True)` 判断有没有训练在跑，
外面套了 `except Exception: return []`。实际发生的是：

- `ps` 的输出里**有一个进程的参数不是合法 UTF-8** → `UnicodeDecodeError`；
- 异常被 `except` 吞掉 → 函数返回"没有别的进程" → **守卫静默通过**，脚本在训练正在跑的情况下照测。

也就是说：**这条守卫的失效方式，恰好是它要防的那件事**（在不空闲的机器上报告一个"空闲机器"的数字）。
如果当时门禁结果因此变好，就又是一次 silent pass。

修法两条，缺一不可：
1. `ps` 解码用 `encoding="utf-8", errors="replace"`（进程表不是我们的数据，不该让它决定脚本生死）；
2. **失败即拒测**：拿不到进程表就返回 `(hits, error)`，调用方在 `error` 时默认拒测（`--force` 才继续并打 WARN）。
   "没测" 必须和 "测了没问题" 区分开——这正是本文件反复出现的同一条原则。

**顺带一个真实数据点**：训练在跑（6 个核里的一个在喂数据，GPU 在 MPS 上）时，int8 单线程 RTF
读到 **36.7×**，与 09:34 "看起来空载" 的 **36.0×** 几乎一样；2 线程 55.3×、4 线程 74.3×。
所以 §14 提到的 "25–29×" 更可能是**4 进程 CPU 合成**（CPU 打满）造成的，不是"只要有人在跑就会掉"。
结论仍然不变：**RTF 必须在确认空闲后测**，但现在我们知道它对单个训练任务并不敏感。
