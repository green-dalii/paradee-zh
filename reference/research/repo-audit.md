# Paradee 训练管线代码级审计（repo audit）

审计对象：`git clone --depth 1 https://github.com/sahilmahendrakar/paradee` → `/Users/greener/project/paradee-zh/vendor/paradee`
克隆时间 2026-11-13，HEAD = `af5ca1a`（tag `v1.3`，2026-11-06）。
所有行号均指该 checkout（脚本文件未被改动；`git status` 仅显示 `M training/uv.lock`，是并发执行 `uv sync` 造成的 lock 重写）。

---

## 0. 结论先行（给决策用）

1. **管线是真实可跑的，但只有 v1.0/v1.1 的“单音色 + 英文”路径被完整脚本化。** v1.2/v1.3 的**多音色训练脚本没有发布**，只发布了「多音色推理侧代码 + 从已发布权重导 ONNX」的脚本（`training/README.md:99-116`、`scripts/export_paradee_v1_2.py`）。
2. **中文在 tokenizer 层面不是阻塞项。** Kokoro 的 114 符号词表（`n_token=178`，id 1..177 稀疏）里已包含 `↓ → ↗ ↘`，misaki 的 zh G2P 正好把这四个箭头当作四声（`misaki/zh.py:20-28` `retone`）。所以「Kokoro-82M v1.0 + 中文音色（zf_*/zm_*）」这条路线**无需改词表**即可蒸馏中文（含声调）。
3. **更大的岔路口是选哪个中文教师**：Kokoro-82M v1.0（8 个中文音色，114 词表，声调=箭头）vs **Kokoro-82M-v1.1-zh**（103 个音色，171 符号词表，声调=数字 1-5，注音符号ㄅㄆㄇ，且支持 zh/en 混读 `en_callable`）。后者中文质量与混读能力更契合本项目，但**词表 id 映射与 Paradee 已发布权重不兼容**（需从零训 student 的 embedding，见 §10.3）。
4. **`m+mlp` 会直接爆预算**：实测 text side `m+mlp = 7.396M`（`s+mlp = 4.232M`）。m+mlp + decoder A = 11.25M，不是 8M 级。中文若要加容量，应优先改 loss/步数，而不是换 preset（§3）。
5. **Apple Silicon 上 MPS 是能用的**（torch 2.14.0 实测 complex64 stft/istft/polar 均可），真正的坑是：所有 `--device` 默认硬编码 `mps`、`gen_teacher.py` 的 `DEV="mps"` **写死且没有 CLI**、`cpu_source_stft()` 每步强制 CPU 往返、vhead 的 `sine_bank` 用 float64（MPS 不支持 float64 → 每步 `.cpu()` 同步）。下文 §5/§6/§7 分别对应 (c)/(d)/(e)，多音色训练缺口与中文教师选型在 §10。

---

## 1. 仓库结构与规模

```
pyproject.toml                     推理包（paradee 1.3.0，Apache-2.0，deps: onnxruntime/misaki/espeakng-loader）
paradee/{__init__,__main__,tts}.py 推理侧：G2P → token ids → ONNX → 24 kHz
web/misaki.js                      eSpeak→misaki 音素拼写转换表（仅英文，浏览器用）
paper/Paradee-Mahendrakar-2026.pdf 论文（描述 v1.0）
training/README.md                 136 行，v1.0/v1.1 的逐步命令 + v1.2 导出（**必读全文**）
training/pyproject.toml            kokoro>=0.9.4 / torch>=2.14.0 / torchaudio>=2.11.0 / openai-whisper / jiwer ...
training/uv.lock                   torch 2.14.0, torchaudio 2.11.0, kokoro 0.9.4, misaki 0.9.4, espeakng-loader 0.2.4（:3508, :3547, :1311, :1520, :848）
training/data/wikitext_sents.json  12,000 句（list[str]，1.31 MB）
training/data/heldout_200.jsonl    200 行 {id,text,phonemes}（v1.2.1 新增，965 KB）
training/scripts/*.py              17 个脚本，共 2,011 行（wc -l）
```
仓库**没有** CI、requirements*.txt、config/preset JSON、也没有 v1.2/v1.3 的训练入口；`training/` 里唯一的“配置”是字典常量：`student.py:9-15`（PRESETS）、`student_decoder.py:7-18`（DEC_PRESETS）。

文件行数（用于评估读代码成本）：`common.py 86`、`student.py 68`、`student_decoder.py 130`、`discriminators.py 49`、`vhead.py 152`、`train_text.py 137`、`train_decoder.py 176`、`train_vhead.py 145`、`gen_teacher.py 43`、`regen_audio.py 21`、`eval_full.py 41`、`export_paradee.py 194`、`export_paradee_v1_1.py 161`、`export_paradee_v1_2.py 176`、`phase_lock.py 57`、`vh_ab.py 56`、`onnx_eval.py 19`、`rtf.py 25`、`utmos.py 16`、`wer.py 12`、`quantize_student.py 43`。

---

## 2. (a) 每个阶段的精确命令（copy-pasteable）

所有命令在 `training/` 目录下执行；环境用 `uv`（`training/README.md:6-11`）。**我实际用已装好的 `training/.venv` 验证了参数规模（见 §3），但没有跑训练**。

### 2.0 环境
```bash
cd /Users/greener/project/paradee-zh/vendor/paradee/training
uv sync                       # training/README.md:10-11；锁 torch 2.14.0 / torchaudio 2.11.0
# 若要和已发布 1.2 ONNX 字节级一致（README:111-115）：
uv pip install torch==2.14.1 && # 之后所有 uv run 加 --no-sync
```
> macOS arm64 不需要系统 espeak-ng：`espeakng-loader 0.2.4` 有 `macosx_11_0_arm64` wheel（`training/uv.lock:848-850` 内）。Linux/CI 需 `apt install espeak-ng`（misaki 的 EspeakWrapper 也可以只用 loader 的库+data）。

### 2.1 阶段 1：教师语料（Kokoro af_heart，英文）
```bash
uv run python scripts/gen_teacher.py 12000     # training/README.md:23；参数 = 句数（默认 12000）
uv run python scripts/regen_audio.py           # training/README.md:24；无参数
```
来源：`scripts/gen_teacher.py:7-11`（`N=sys.argv[1] or 12000`，`SHARD=500`，`DEV="mps"` 写死，`KPipeline(lang_code="a", device=DEV, repo_id="hexgrad/Kokoro-82M")`，`voice="af_heart"`）；`scripts/regen_audio.py:8`（`load_teacher(device="cpu")`）。
**无 `--device`、无 `--voice`、无 `--lang` 参数** —— 多音色/中文语料必须改代码（§5.2、§10.2）。

### 2.2 阶段 2：text side（默认 20,000 步，README 用 8,000）
```bash
uv run python scripts/train_text.py s+mlp --steps 8000      # training/README.md:36
# 其他可选（脚本真实支持，README 未列）：
uv run python scripts/train_text.py s+mlp --steps 8000 --bs 32 --lr 5e-4 --device mps --shards 999
uv run python scripts/train_text.py s+mlp --eval-only       # 只评测 + 存 wav
```
来源：`scripts/train_text.py:9-18`（preset 位置参数；`--steps 20000/--bs 32/--lr 5e-4/--device mps/--shards 999/--tag ""`）、`:13-17`（`--through-decoder --td-bs 8 --seg 48 --td-weight 1.0 --asr-weight 1.0 --through-student-decoder "" --dec-preset A`）。
**preset 全集**：`xs / s / m / l` × 可选 `+mlp` 后缀（`student.py:9-15,20-21`）。没有名为 `linear` 的 preset：**不加 `+mlp` 时 `asr_proj` 就是单层 Linear**（`student.py:28-29`），即 `s` = `s+linear`。合法 CLI 值：`xs, xs+mlp, s, s+mlp, m, m+mlp, l, l+mlp`。

### 2.3 阶段 3：decoder（stage1 谱损失 → stage2 GAN + mel-weight 阶梯）
```bash
# stage 1：纯频谱损失，50,000 步，bs 16（默认值即 50k/16）
uv run python scripts/train_decoder.py A                                        # training/README.md:45
# stage 2a：GAN + 频谱权重 10x，5,000 步，bs 8
uv run python scripts/train_decoder.py A --gan --mel-weight 10 \
    --init-from checkpoints/dec_A/last.pt --steps 5000 --bs 8 --tag _gan10       # README:47
# stage 2b：GAN + 频谱权重 3x，5,000 步，bs 8，只用 8 个 shard
uv run python scripts/train_decoder.py A --gan --mel-weight 3 \
    --init-from checkpoints/dec_A_gan10/last.pt --steps 5000 --bs 8 --shards 8 --tag _gan3   # README:48
```
来源：`scripts/train_decoder.py:11-26`。关键默认值：`--steps 50000 --bs 16 --lr 2e-4 --seg 64 --gan-weight 1.0 --fm-weight 2.0 --mel-weight 45.0 --d-mult 1 --d-lr-mult 1.0 --shards 999 --device mps`。**注意 `--mel-weight` 默认 45，README 的阶梯是显式覆盖成 10 → 3**（`train_decoder.py:152` 用 `loss = mel_weight*(lm+ls) + gan_weight*adv + fm_weight*fm`）。
其它未被 README 用到但存在的开关：`--matched-source --wave-weight --cstft-weight --head-weight --phase-weight --harmonics 9 --hf-weight --src-bands --full-phase --utmos --profile`（`:17-25`）。
decoder preset 全集（`student_decoder.py:7-18`）：`teacher, A, B, C, D, E, F, W, W2, L`；**没有 `+mlp` 变量**，发布用的是 `A`。

### 2.4 阶段 4：拼装 + 相位滤波 + 导出（v1.0）
```bash
uv run python scripts/export_paradee.py
# 等价显式形式（默认值见脚注）：
uv run python scripts/export_paradee.py --text checkpoints/text_s+mlp/last.pt \
    --dec checkpoints/dec_A_gan3/last.pt --out models/paradee --L 33              # README:60-62
```
来源：`scripts/export_paradee.py:15-17`（`--L 33` = 相位平滑帧数）、`:119-131`（先用 `phase_lock.lock()` 数值对拍）、`:137-139`（`torch.onnx.export(..., opset_version=17, dynamo=False)`，输入 `input_ids/speed`）、`:144-181`（int8 权重量化 + fp16 向量 + DFT 基在线重建）、`:184-194`（onnxruntime 单线程 vs torch 对拍）。
**这个脚本把 `TextStudent("s+mlp")` 写死在 `:114`**，`load_student_decoder("A", A.dec)` 写死在 `:115`。

### 2.5 阶段 5：v1.1 “new head”（vhead / harmonic+noise）
```bash
X=(--head v2 --fine-stft --harm-weight 2 --mod-weight 5 --shards 999 --utmos)    # README:75
# stage 1：谱损失 + 两个统计损失（harm/mod），40,000 步
uv run python scripts/train_vhead.py $X --steps 40000 --eval-every 10000 --tag 2_full      # README:77
# stage 2：GAN，mel 权重 3x，bs 8，15,000 步
uv run python scripts/train_vhead.py $X --gan --mel-weight 3 --bs 8 \
    --init-from checkpoints/vh2_full/last.pt --steps 15000 --tag 2_fullgan                  # README:79
# 导出 fp32 + int8 单图
uv run python scripts/export_paradee_v1_1.py checkpoints/vh2_fullgan/last.pt                # README:81
```
来源：`scripts/train_vhead.py:10-22`。默认：`--steps 5000 --bs 16 --lr 2e-4 --seg 64 --mel-weight 45 --shards 8 --device mps --head v1 --dim 160 --blocks 4 --trunk checkpoints/dec_A_gan3/last.pt --eval-every 2500`。**注意 `--shards` 默认 8**（README 的 `X` 显式改成 999=全部 24 shard）；stage1 从 scratch 起步这条路径作者说**未端到端验证**（README:88-92，发布权重是从 8-shard 的早期 run 迁移过来的）。
head 设计：`vhead.py:33-64`（`SourceFilterHead` = head v1）、`:71-113`（`SourceFilterHead2` = head v2，v2 才有 `--mod-weight`）；`vhead.py:140-142` `HV()` 用 `head.out.weight.shape[0] < 1500` 判 v1/v2。

### 2.6 阶段 6：从已发布权重导出 v1.2 / v1.3（无需教师数据、无需训练）
```bash
# v1.2（四个英文音色）
uv run hf download sahilmahendrakar/Paradee-8M-v1.2 config.json pytorch/text_side.pt \
    pytorch/decoder.pt --revision v1.2 --local-dir hf                               # README:105
uv run python scripts/export_paradee_v1_2.py hf/pytorch/decoder.pt \
    --text hf/pytorch/text_side.pt --config hf/config.json                          # README:106

# v1.3（八音色，README:181 明确“同一个脚本 + 八个 voice”）
uv run hf download sahilmahendrakar/Paradee-8M-v1.3 config.json pytorch/text_side.pt \
    pytorch/decoder.pt --revision v1.3 --local-dir hf
uv run python scripts/export_paradee_v1_2.py hf/pytorch/decoder.pt \
    --text hf/pytorch/text_side.pt --config hf/config.json \
    --voices af_heart,bf_isabella,am_puck,bm_fable,hf_alpha,hm_omega,ff_siwis,em_alex  # README:181
```
来源：`scripts/export_paradee_v1_2.py:15-18`（`--voices` 默认四个英文）、`:102-106`（`TextStudent("s+mlp", n_voices=len(VOICES))`、`VDecoder(head="v2", dim=160, blocks=4, n_voices=len(VOICES))`）、`:107-109`（从 `config.json` 取 `vocab`，用 `data/heldout_200.jsonl` 的 phonemes 造 ids）、`:112-118`（**逐音色**与训练代码路径对拍）、`:122-124`（导出 `input_ids/speed/voice`）、`:126-161`（int8/fp16/DFT 基重写）、`:164-176`（ORT 长度/速度/试听）。
HF 仓库实际文件（已核对）：`config.json`、`pytorch/text_side.pt`(17.0 MB)、`pytorch/decoder.pt`(14.7 MB)、`onnx/paradee.onnx`(34.8 MB)、`onnx/paradee_int8.onnx`(8.46 MB)、`tokenizer.json`、`samples/sentences.txt`。

### 2.7 评测
```bash
uv run python scripts/eval_full.py s+mlp A --dec-tag _gan3     # README:121；四种 pipeline 组合 + DTW
uv run python scripts/rtf.py s+mlp A --dec-tag _gan3           # README:122；单线程 CPU 实时率
uv run python scripts/utmos.py out/full_s+mlp_A_gan3           # README:123；目录/文件皆可
uv run python scripts/wer.py out/full_s+mlp_A_gan3             # README:124；要求 wav 旁边有同名 .txt
uv run python scripts/vh_ab.py checkpoints/vh2_fullgan/last.pt 200 --wer   # README:95；v1.0 vs v1.1 head
uv run python scripts/onnx_eval.py 200 v1.1=models/paradee_v1.1/paradee_int8.onnx  # README:96
uv run python scripts/quantize_student.py s+mlp A --dec-tag _gan3          # 脚本存在，README 未列
uv run python scripts/phase_lock.py checkpoints/dec_A_gan3/last.pt 2 --full # 脚本存在，README 未列
```
来源：`eval_full.py:9-10`（参数 `text dec --device mps --n 8 --text-tag --dec-tag`）、`rtf.py:8-9`、`utmos.py:4`、`wer.py:4-6`、`vh_ab.py:10-11`、`onnx_eval.py:6`、`quantize_student.py:11-12`、`phase_lock.py:34-37`。
**坑 1**：`eval_full.py` 只写 wav（`:37`），不写 `.txt`，所以 `wer.py` 不能直接吃它的输出 → 实际只有 `vh_ab.py --wer` 和 `onnx_eval.py` 能算 WER（它们用内存里的 `r["text"]`，见 `vh_ab.py:54`、`onnx_eval.py:18`）。
**坑 2**：`onnx_eval.py:13` 的 feed 只有 `input_ids/speed` → 对 v1.2/v1.3 的 3 输入 ONNX 会直接 `InvalidArgument`（缺 `voice`）。README 只演示了 v1.1。
**坑 3**：`eval_full.py/rtf.py/quantize_student.py` 都以 `n_voices=1` 构造 `TextStudent`（`eval_full.py:13`、`rtf.py:11`），`vh_ab.py:14` 更是硬写 `TextStudent("s+mlp")` → **多音色/中文评测脚本缺失**。

---

## 3. 参数规模（解析 + 实测双验证）

用仓库自带 `__main__` 打印器（`student.py:64-68`）在已装环境 `training/.venv`（torch 2.14.0）实测：

| 组件 | preset | 参数量 | 备注 |
|---|---:|---:|---|
| text side | xs / xs+mlp | 1.48M / 1.746M | |
| text side | **s / s+mlp** | 3.97M / **4.232M** | **发布用 s+mlp**（README:30） |
| text side | m / m+mlp | 7.13M / **7.396M** | |
| text side | l / l+mlp | 15.20M / 15.464M | |
| decoder | **A** | **3.849M**（generator 1.186M + AdaIN trunk 2.663M） | 发布用 A（README:39 写 3.85M） |
| decoder | B/C/D/E/F | 3.488/2.165/1.153/1.137/0.755M | |
| decoder | W/W2/L | 6.542/4.386/7.862M | `L` 注释自称 7.86M capacity probe（`student_decoder.py:17`） |
| decoder | teacher(1024/512) | 53.314M | 教师 decoder 部分（Kokoro 全模型 81.8M，其余是 text side） |
| vhead | v1 head / **v2 head** | 1.101M / **0.990M** | `--head v2` 发布（README:75） |
| **合计 v1.0** | s+mlp + A | **8.081M** | README:146 写 8.07M |
| **合计 v1.1/v1.2/v1.3** | s+mlp + VDecoder(v2) | **7.885M** | README:130 写 7.88M ✓ |

拆分（s+mlp）：ALBERT 0.85M（**ALBERT 层间共享权重**，6 层只算一层，这是 4.23M 的关键）+ ProsodyPredictor 2.16M + TextEncoder 0.81M + asr_proj(MLP) 0.36M + bert_encoder 0.05M + style 32。
**重要修正**：`m+mlp` 是 **7.396M**（不是“约 7.1M 总量”这种量级描述能覆盖的），加 decoder A 后 **11.25M**，加 v2 head 后 **11.05M** —— 已经超出 8M 级目标 40%。中文想加容量应先动 loss/步数/数据，而不是换 preset。

---

## 4. (b) 语料与数据格式

### 4.1 每条句子存什么（`gen_teacher.py:29-30`）

| 字段 | dtype / shape | 含义 | 谁用 |
|---|---|---|---|
| `ids` | int64 `[T]` | `[0, *vocab[ps], 0]`，T = len(ps)+2，前后补 0 pad | text/decoder 都用；decoder 的 `lean()` 会丢掉（`train_decoder.py:34`） |
| `dur` | float32 `[T]` | 连续时长（sigmoid 求和，未取整） | `train_text.py:55` 的 log-L1 目标 |
| `pred_dur` | int64 `[T]` | `round(dur).clamp(min=1)`，**和 = 帧数 F** | 造 alignment（`student.alignment`） |
| `d` | **fp16** `[hidden_dim, T]` | ProsodyPredictor.text_encoder 输出 | **训练里从未被读取**（`train_text.py:25`、`train_decoder.py:34` 都 pop 掉）→ 纯浪费空间 |
| `t_en` | **fp16** `[512, T]` | 教师 TextEncoder 输出（512 维 “asr/feature” 空间） | text side 的 `asr_proj` 回归目标；decoder 的输入 |
| `F0` | float32 `[2F]` | 80 fps（300 samples/帧）的 pitch | text side 回归 + decoder 条件 |
| `N` | float32 `[2F]` | 80 fps 的 loudness/energy | 同上 |
| `audio` | **int16** `[600·F]` | 24 kHz 教师波形，`clamp(-1,1)*32767` | decoder 目标 |
| `text` / `ps` | str | 原句 / 音素串 | `ps` 长度决定取哪个 style 行 |

- **采样率 24 kHz**；时长/对齐/音频块以 **600 samples = 1 帧（40 fps）** 为单位；F0/N 以 **300 samples = 1 帧（80 fps）**，所以长度是 `2F`（`vhead.py:10` `SR, FHOP = 24000, 300`；`export_paradee.py:18` `N_FFT, HOP, SR = 1024, 256, 24000`；`tts.py:21-23` 明确 “frames of 600 samples”）。
- **shard 格式**：`torch.save(rows, path)`，`rows` 是 `list[dict]`（不是 webdataset/arrow/safetensors），路径 `data/teacher/shard_%04d.pt`，每 shard **500 句**，靠文件是否存在断点续跑（`gen_teacher.py:33-35`），写 `.tmp` 再 `os.replace` 原子替换（`regen_audio.py:19`）。
- **大小**：README:20 说 **6.9 GB / 12,000 句 / 24 个 shard** → ≈ **287 MB/shard ≈ 575 KB/句**（我按字段算过：audio 344 KB + t_en 109 KB + d 109 KB + 其余零星，与 575 KB 吻合；平均句长 7.2 s ≈ 287 帧）。`regen_audio.py` 会把 MPS 波形**保留**在 `audio_mps` 里并新增 `audio_cpu`（`:18`）→ 重新生成后总量涨到 **≈9.3 GB**（多一份 audio）。
- 过滤：空音素或 `len(ps) > 400` 的句子被跳过（`gen_teacher.py:39`），所以实际每 shard 可能 <500 行（脚本会打印实际条数）。
- `data/wikitext_sents.json`：12,000 句英文（WikiText-103，CC BY-SA 3.0，README:206-207），平均 105 字符、最长 247 字符 → **只有英文**。中文语料要自己准备。

### 4.2 held-out 约定
**固定为 `shard_0000.pt` 的前 200 行**，在三个训练脚本里各写一遍：
`train_text.py:22,29-30`（`held = rows0[:200]`，`train = rows0[200:] + 其余 shard`）、`train_decoder.py:40-41`、`train_vhead.py:31`。
`data/heldout_200.jsonl` 是同一批 200 句（v1.2.1 新增，`{id,text,phonemes}`），`export_paradee_v1_2.py:108` 用它取前 4 句做导出对拍。**没有任何地方按 hash/随机划分**，所以「held-out 就是前 200 句」是必须尊重的约定（换语料时要保证你自己的前 200 句也不进训练）。

### 4.3 是否必须 CPU？seed 逻辑在哪？
- `gen_teacher.py` **不是 CPU**：`DEV = "mps"` 硬编码在 `:8`，且**没有 `--device` 参数**（要改只能编辑文件）。它用 MPS 跑 Kokoro 教师前向。
- `regen_audio.py` **强制 CPU**：`load_teacher(device="cpu")`（`:8`），并对每句 `torch.manual_seed(i)`（`:15`，i = 该句在 shard 内的行号）后重算教师 decoder → 覆盖 `audio`，把原 MPS 波形存到 `audio_mps`。原因（README:27-28）：Kokoro 的 CPU/GPU 输出有细微差异，decoder 必须对齐 **CPU 数值**。
- 推论：**真正决定训练目标的是 CPU 版波形**；`gen_teacher` 里的 MPS 波形只是副产品。噪声源（`SourceModuleHnNSF` 的 `randn`）靠 `manual_seed(i)` 固定，因此 `train_decoder.py:63` 的 `--matched-source` 能重建同一激励（`:59-64`）。
- 训练本身**没有全局 seed**（`train_text.py:124-128` 直接 `random.sample`，训练循环里无 `manual_seed`）→ 训练不可复现，只有语料和推理可复现。这对复现论文数字是隐患。

---

## 5. (c) 多音色 / 多语言（v1.2+）实现

### 5.1 结构
- **每一半各有一张 `[n_voices, style_dim]` 的可学习表**：
  - text side：`student.py:30` `self.style = nn.Parameter(torch.randn(n_voices, sd) * 0.1)`，`forward(..., voice=None)` 用 `self.style[voice]`，默认展开第 0 行（`student.py:32,37`）。sd=32（preset s）。
  - decoder：`vhead.py:117-120` `VDecoder(preset, head, n_voices=1)` → `t.style.data.repeat(n_voices, 1)`，`forward(..., voice=None)` 同逻辑（`vhead.py:121-122`）。style_dim=16（`student_decoder.py:83` 默认）。
- 表格行数本身极小（4×32 + 4×16 = 192 参数），**音色差异主要靠「同一份共享骨干 + 不同 style 行」**；这也是 1.3 能做到 8 音色仍 8.46 MB 的原因。
- ONNX：**第三个输入 `voice` int64 `[1]`**（`export_paradee_v1_2.py:122-124`；`paradee/tts.py:186-190,233-235` 按 `VOICES` 列表顺序取 index）。已在真机核对 v1.3 int8 文件（8,462,503 B = 8.46 MB）：含 `input_ids`/`speed`/`voice`/`waveform`/内部张量 `/Clip_output_0`，105 个 `DequantizeLinear`（weight-only int8，无 QLinear/MatMulInteger）。
- `config.json` 里 `voices` 列表 = 顺序即 voice index（v1.2: 4 个；v1.3: 8 个，前四个与 1.2 编号一致；`paradee/tts.py:12-15` 硬编码同样顺序）。
- **加一行新音色怎么做**（代码里已有工具）：
  1. `student.py:51-55` `load_voices(model, state)`：若 checkpoint 行数 < 模型行数，**用第 0 行复制补齐**；
  2. `vhead.py:133-138` `VDecoder.load_ckpt`：同样复制第 0 行；并在缺 `out_mod/out_b` 时把新模块零初始化（保持函数等价）；
  3. 然后必须**继续训练**该行（否则新音色 == af_heart 音色）。1.2/1.3 的做法（README:96-98, 68-72）：从上一版权重出发，用 Kokoro 读 12,000 句/音色，两半一起再训。
  4. 导出时 `--voices` 顺序必须与训练时的 style 行顺序**完全一致**（`export_paradee_v1_2.py:17-18,102-103`）。
- **缺失部分**：没有任何脚本暴露 `n_voices` 给训练（`train_text.py:71` `TextStudent(A.preset)`、`train_vhead.py:55` `VDecoder(head=..., dim=..., blocks=...)` 都不传）→ 多音色训练得自己加 `--voices/--n-voices` 并把 `voice` 张量喂进 loss（`train_text.py:54` 的 `model(ids, L, aln)`、`train_vhead.py:127` 的 `model(asr,F0,N,c0=c0)`）。而且多音色语料脚本也不存在（§10.2）。

### 5.2 student 的 phoneme embedding 跟谁走？
- **不跟教师 config**：`TextStudent.__init__(preset="s", n_token=178, teacher_dim=512, max_dur=50, n_voices=1)`（`student.py:18`）是**字面默认值 178**，`TextEncoder(channels=hd, ..., n_symbols=n_token)`（`:27`）与 `AlbertConfig(vocab_size=n_token, ...)`（`:22`）都用它。
- 三个导出脚本也**不读 config.json 的 `n_token`**：`export_paradee.py:114`、`export_paradee_v1_1.py:97`、`export_paradee_v1_2.py:102` 全是 `TextStudent("s+mlp")`（→178）。config.json 只在 v1.2 导出里被用来取 **vocab**（`:107`）。
- 好在教师 `hexgrad/Kokoro-82M` 的 `n_token` 也是 178、vocab 与 Paradee `config.json` 的 `vocab` **完全逐项相同**（我下载两份 config 对比过：114 个符号，id 1..177 稀疏，0 是 pad）→ 默认值“碰巧正确”。**换中文教师时这是必须显式传参/改代码的地方**（Kokoro-82M-v1.1-zh 的 vocab 有 171 个符号、id 空间仍是 ≤177，见 §10.3）。
- 空闲 id：178 个位置里只用了 114 个（0 是 pad）→ **63 个空位**可用于扩词表，但**教师侧无法产出这些 token**（教师 embedding 未训练，`gen_teacher.py:16` 用教师 vocab 过滤），所以「加音素 token」必须连教师一起换/再训。

---

## 6. (d) 设备 / 硬件 / 精度

### 6.1 设备选择
- **没有自动检测**：`--device` 默认一律写死 `"mps"`（`train_text.py:11`、`train_decoder.py:26`、`train_vhead.py:21`、`eval_full.py:9`）；`gen_teacher.py:8` 直接 `DEV="mps"` 常量；`common.load_teacher(device="cpu")` 默认 CPU（`common.py:17`）。
- **全仓库没有一处 `.cuda()`**（grep 确认，只在 .venv 第三方包里出现）→ 想上 CUDA 必须把 `--device cuda` 显式传遍每个脚本，且 `gen_teacher.py` 得改源码。
- kokoro 0.9.4（锁定版）的 `KPipeline(device=None)` 只会自动选 `cuda`/`cpu`，**永远不会自动选 mps**（`kokoro/pipeline.py:96-97`）；0.9.4 **没有** `PYTORCH_ENABLE_MPS_FALLBACK` 的强制检查（那是 kokoro main 分支新加的），所以锁 0.9.4 时 `device="mps"` 直接可用。
- 训练/推理里到处都是 `torch.stft(..., return_complex=True)` + `torch.istft` + `torch.polar`；**torch 2.14.0 在 M1 Pro 上实测 complex64 stft/istft/polar 全部可跑**（见 §12 证据），所以 v1.1 head 理论上不需要改写成 real/imag（导出脚本改是因为 ONNX 不支持 complex，`export_paradee.py:60-82`）。

### 6.2 精度 / 编译 / 批大小 / 显存
- **没有** `autocast`、`bf16`、`fp16` 训练、`torch.compile`（全仓库 grep 为空）→ 全程 fp32 训练。
- fp16 只出现在两处：**语料落盘**（`gen_teacher.py:29-30` 的 `d.half()`、`t_en.half()`）和 **ONNX 小模型**（`export_*.py` 的 fp16 标量/向量，`export_paradee.py:176-178`）。
- 批大小/段长：text side `bs 32`、无段裁切（整句，T≤512）；decoder `bs 16`、`seg 64` 帧 = 1.6 s 音频（`train_decoder.py:12`）；GAN 阶段 `bs 8`（README:47-48）；vhead 同样 `bs 16 / seg 64`，GAN `bs 8`；text 走 decoder 的辅助 loss 用 `--td-bs 8 --seg 48`。
- 学习率/调度：text `AdamW lr 5e-4 wd 0.01` + warmup 500 步 cosine（`train_text.py:86-87`）；decoder/vhead `AdamW lr 2e-4 betas(0.8,0.99) wd 0.01`，warmup 1000/500（`train_decoder.py:95-96`、`train_vhead.py:56-57`）。梯度裁剪 1.0（text）/5.0（decoder、vhead）。
- 内存估算（M1 Pro 32 GB 够用，但要小心并发）：
  - text side 训练集常驻 ≈ **1.4 GB**（丢掉 audio，只留 t_en+F0/N）；加 `--through-decoder` 则 ≈ **5.5 GB**；
  - decoder / vhead 训练集常驻 ≈ **5.4 GB**（t_en + int16 audio + F0/N，12,000 句）；
  - 两个 trainer 同时跑 ≈ 11 GB + 教师 + 优化器 → README:52 的「24 GB 机器最多两个 trainer」是合理经验值。
- **MPS 上会慢/会炸的具体点**：
  1. `common.cpu_source_stft()`（`common.py:78-86`）把 generator 的谐波源 STFT **每步搬到 CPU 再搬回**（为让 MPS 与 CPU 数值一致，注释说差 ~0.4 DTW）。训练 decoder/vhead 时每步都有一次 device 同步 → 吞吐主要瓶颈。实测（batch1, seg64）加不加这个 hook 都在 ~51 ms/iter，说明小 batch 下开销被 kernel 启动掩盖；**大 batch 训练时它会变成硬瓶颈**。
  2. `vhead.sine_bank` 用 **float64**（`vhead.py:18-19`：`f0.cpu().double()`、`cumsum` 后 `%1`）——MPS **不支持 float64**（实测报 `TypeError: Cannot convert a MPS Tensor to float64`），所以作者刻意放 CPU；每次 forward 都有一次 CPU↔MPS 往返 + `torch.arange(n*FHOP)` 在 24 kHz 上逐 sample 索引 → vhead 训练在 MPS 上明显慢于 decoder（导出脚本 `HeadX` 就是为了避开 float64 才重写的，见 `export_paradee_v1_1.py:37-66`）。
  3. `torch.manual_seed` 引导的噪声在 MPS 上**逐设备不同**（`SourceModuleHnNSF` 的 `randn_like`、`sine_bank` 的 noise）→ 跨设备不可复现；`--matched-source` 模式（`train_decoder.py:59-64`）用 CPU 教师激励 + seed 来绕开，但该模式在 MPS 上仍会有一份 CPU 计算。
  4. `torch.istft`/`conv_transpose1d` 的 MPS 实现在小 batch 下 kernel 启动开销占比高；student 只有 3.8M 参数、batch 8~16 → **MPS 利用率低**，我实测 batch1 前向 MPS 只比 1 个 CPU 线程快 ~1.8-2x（`decA` 51 vs 90 ms，`vdec2` 24 vs 51 ms），这是“小模型 + 小 batch”的典型表现，**别期待 10x**。
  5. `Segmentation fault` 风险：MPS 上 `F.interpolate(mode="linear")`（`vhead.py:60`、`vhead.py:34`）与 `torch.cumsum` 在长序列（>1e5 samples）时曾有多起 torch bug；本仓库最长段 64 帧 = 38,400 samples，风险低。
- **torch 版本**：`training/pyproject.toml:18-19` 要求 `torch>=2.14.0`、`torchaudio>=2.11.0`；`training/uv.lock` 锁 **torch 2.14.0 / torchaudio 2.11.0**（`:3508-3510`、`:3547-3549`）；README:111-115 说明**已发布的 1.2 ONNX 是用 torch 2.14.1 导出的**，用 2.14.0 只有文件头不同、权重和算子相同（要字节级一致就 `uv pip install torch==2.14.1` + `--no-sync`）。推理包（根 `pyproject.toml`）**不依赖 torch**（只有 onnxruntime），只有 misaki 的 transformer 模式才需要。

---

## 7. (e) 教师加载与词表映射

- **教师 = PyPI 包 `kokoro>=0.9.4`（锁 0.9.4）**，用 `KPipeline(lang_code="a", device="mps", repo_id="hexgrad/Kokoro-82M")`（`gen_teacher.py:10`、`common.py:18`）+ `pipe.model`（= `KModel`，PyTorch 权重），权重文件是 HF 上的 **`kokoro-v1_0.pth`（327 MB）**（kokoro 0.9.4 `model.py:27` `_MODEL_FILES`）。不是 ONNX、不是本地 torch 权重目录。
- **misaki 版本 `>=0.9.4`，锁 0.9.4**（`training/uv.lock:1520-1522`；根 `pyproject.toml:14` 同样 `misaki>=0.9.4`，且刻意不装 `spacy-curated-transformers`，否则会拖进 torch）。
- **espeak-ng 是硬依赖（import 级）**：`kokoro/pipeline.py:5` 顶层 `from misaki import en, espeak`；`misaki/espeak.py:1-9` 又 import `phonemizer` + `espeakng_loader` 并立刻 `EspeakWrapper.set_library(...)`。所以**只要 `from kokoro import KPipeline` 就要求 espeak-ng 的库与 data 存在**（macOS arm64 由 `espeakng-loader 0.2.4` 的 wheel 提供，`training/uv.lock:848-850`）。英文路径里 espeak 只作为 OOD 词 fallback（`kokoro/pipeline.py:107-113`，`unk=''` → **没有 espeak 时生僻词会被静默丢弃**）；h/f/e 语言走 `EspeakG2P`（`:134`）→ 完全依赖 espeak。
  - 许可含义：espeak-ng-data 是 **GPL-3.0**，这也是作者后来开 `g2p-without-espeak` 分支的原因（§10）。
- **phoneme → token id 映射**：`ids = [0, *[m.vocab[c] for c in ps if c in m.vocab], 0]`（`gen_teacher.py:16`），`m.vocab` 就是 `config.json` 的 `vocab`（kokoro `model.py:50`）；**词表外符号被静默丢弃**（同一个 `if c in m.vocab`；`KModel.forward` 里是 `self.vocab.get(p)` 过滤，kokoro `model.py:128-131`）。推理侧同逻辑（`paradee/tts.py:231`）。
- **style 向量 = 按音素长度的行**：`ref = pipe.load_voice("af_heart")`，行取 `pack[len(ps)-1]`（kokoro `pipeline.py:232`），`gen_teacher.py:17` 写成 `ref[T-3]`（T=len(ps)+2 → 同一行）。voice pack 形状是 `[510, 256]`，**前 128 给 decoder style、后 128 给 predictor style**（kokoro `model.py:104,118`；`gen_teacher.py:27,29` 用 `r[:, :128]`/`r[:,128:]` 印证）。
- 教师前向被 `gen_teacher.py:15-30` **逐行照抄并拆开**（bert→bert_encoder→predictor.text_encoder→lstm→duration_proj→repeat_interleave 对齐→F0Ntrain→text_encoder→decoder），等价于 kokoro `model.py:87-118` 的 `forward_with_tokens`。**这段是你加中文教师时唯一必须重抄的地方**（换 repo_id/lang_code/voice 即可）。
- `common.load_teacher(device, voice, fuse=True)` 还做 weight_norm 融合（`common.py:22-31`），供 ONNX 导出用；训练时用 `fuse=False` 保留 parametrization。

---

## 8. (f) 评测/指标细节（可复用度）

| 指标 | 实现 | 细节 | 复用建议 |
|---|---|---|---|
| UTMOS | `utmos.py:4` | `torch.hub.load("tarepan/SpeechMOS:v1.2.0", "utmos22_strong", trust_repo=True)`，输入 `(waveform[1,N] tensor, sr)`，输出 1-5 | 直接用；首次运行要联网拉 hub（可缓存到 `~/.cache/torch/hub`）。纯英文训练，中文分数只能相对比较（README:88-92 也这么说） |
| WER | `wer.py:4-12` | **Whisper `base`**，`fp16=False`，重采样 16 kHz，`jiwer.wer`，文本归一化只保留 `[a-z0-9 ]`（`wer.py:5`） | **归一化对中文不可用**（会把汉字全删光）→ 中文必须换成 `jiwer.wer` 前用 `zh` 归一化（或 `jiwer.cer`，README 的表里有 CER 但**仓库里没有 CER 脚本**） |
| CER / NISQA | **不存在** | README:76-85 的 1.3 表列了 CER 和 NISQA，代码里都没有 | 需自写：CER 用 `jiwer.cer`；NISQA 得另装（仓库没依赖） |
| speaker similarity | **不存在**（全仓库无 speaker embedding/余弦相似度代码） | 论文/README 也不报这个指标 | 必须自己加（如 resemblyzer / WavLM 或 wespeaker） |
| DTW log-mel | `common.py:36-61` | `torchaudio MelSpectrogram(24000, n_fft=1024, hop=256, n_mels=80)` → log；**先 RMS 归一化做 gain-invariant**；`dtw_l1` 是手写 O(n·m) 动态规划（Python 双层循环，长句慢）；`compare()` 还返回 `|dur| ms` | 很好复用，但 `dtw_l1` 是纯 Python 循环（`common.py:41-48`），200 句 × 8 s 音频会有点慢；可换 numba/librosa |
| 谐波度（可懂度代理） | `vh_ab.py:18-28` | 3 个频段（1-2/2-4/4-8 kHz）内「谐波 bin 能量 vs 半谐波 bin 能量」的 dB 比，只统计 voiced 帧 | 建议复用：这是作者用来量化 "buzz" 的指标（README:132-134） |
| RTF | `rtf.py:9-25` | `torch.set_num_threads(1)`，教师 vs 学生，只算 decoder+text 的 torch 前向 | 中文对比要保证同一线程数/同一台机 |
| ONNX 评测 | `onnx_eval.py:6-18` | ORT CPU 1 thread，UTMOS + Whisper(base, en) + 实时率；**feed 缺 `voice`** | 多音色版必须补 `voice`，并给 `whisper` 传 `language="zh"` |

---

## 9. (g) 许可与版本史

- **代码许可**：**Apache-2.0**（`LICENSE`；根 `pyproject.toml:6` `license = "Apache-2.0"`；README:204-207）。与 Kokoro 一致。
- **数据许可**：`training/data/*` 来自 WikiText-103，**CC BY-SA 3.0**（README:206-207）。中文语料要自己找 + 自己声明许可。
- **运行时依赖许可风险**：espeak-ng / espeakng-loader 的 **espeak-ng-data 是 GPL-3.0**（作者在 `g2p-without-espeak` 分支的 `pyproject.toml` 注释里明说：`# eSpeak NG (GPL-3.0), only for Paradee(g2p="espeak")`）。训练阶段用 espeak 无所谓（不进产品），但**推理打包分发要注意**。
- **git 标签/分支**（`git ls-remote` + `git log --date=short`；浅克隆下 `git tag` 只显示 v1.3，需 `git fetch --depth 1 origin tag v1.0 ...`）：

| ref | 日期 | 内容 |
|---|---|---|
| `v1.0` | 2026-09-25 | inference 包 + training code + `web/misaki.js`（论文描述这一版） |
| `v1.1` | 2026-10-19 | 新增 `vhead.py`/`train_vhead.py`/`export_paradee_v1_1.py`/`vh_ab.py`/`onnx_eval.py`（`git diff --stat v1.0 v1.1`） |
| `v1.2` | 2026-10-28（commit 2026-10-25） | 多音色推理 + 分数 |
| `v1.2.1` | 2026-11-03 | **`n_voices` 支持 + `export_paradee_v1_2.py` + `data/heldout_200.jsonl`**（`n_voices` 首次出现在 `v1.2.1:student.py`，v1.2 里没有） |
| `v1.3` | 2026-11-06 = **HEAD** | 8 音色/4 语言，README 更新；**训练脚本与 v1.2.1 完全一致**（`git diff --stat v1.2.1 HEAD` 只动了 README/tts/pyproject） |
| 分支 `g2p-without-espeak` | 2026-11-10（未合并） | 版本号 1.3.1；新增 `paradee/g2p.py`(297 行) + `g2p.onnx`(0.92 MB) + `g2p.json.gz`(1.18 MB)，**用自己的 0.76M G2P 模型替代 eSpeak**（Apache-2.0，去 GPL 依赖，`paradee/g2p.py:1-25`），支持 hi/fr/es 与英文 OOD fallback；`espeak` 变为 optional extra |

- **重要**：**v1.3 的多音色训练脚本没有提交**（v1.2.1→HEAD 的 training/ 零改动）。1.3 的“八个音色怎么训出来”只在 README 文字里（`:68-72`，两半都从 1.2 出发，Kokoro 用每个新音色读 12,000 句 Wikipedia 再训练）。复现 1.3 **必须自己写多音色训练循环**。

---

## 10. (b/what's missing) 中文 + 英文蒸馏：阻塞项清单（按严重度）

### 10.1 可直接复用（无需改动）
- 教师前向 + 中间量落盘：`gen_teacher.py:15-30`（把 `lang_code`/`voice` 换成中文即可）。
- 全部损失函数与训练循环：`train_text.py:52-69`、`train_decoder.py:69-78,149-153`、`train_vhead.py:45-53,67-106`。
- v1.1 head 设计（harmonic + noise + pulse-mod）：`vhead.py:71-113`；`--harm-weight/--mod-weight/--fine-stft` 的统计损失 `train_vhead.py:67-95`。
- ONNX 导出/量化全家桶：三个 `export_paradee*.py`（含 int8 + fp16 + DFT 基在线重建，实测发布文件 8.46 MB）。
- 评测：UTMOS/DTW/RTF/HNR（§8）。

### 10.2 必须自己写（仓库缺失）
| # | 缺口 | 影响 | 最小改法 |
|---|---|---|---|
| 1 | **多音色语料生成** | `gen_teacher.py:8-11` 写死 `lang_code="a"` + `af_heart` + `DEV="mps"`，无 `--voice/--lang/--device` | 加参数：`KPipeline(lang_code=voice[0], device=args.device, repo_id=REPO)`，`pipe.load_voice(voice)`；每种语言准备句子文件；输出目录带 voice 名 |
| 2 | **多音色训练循环** | `train_text.py:71`/`train_vhead.py:55` 不传 `n_voices`，loss 里没有 `voice` | 加 `--voices`，`TextStudent(preset, n_voices=len(V))`/`VDecoder(..., n_voices=len(V))`；batch 里带 voice id，`model(ids,L,aln,voice=vo)`；用 `load_voices()`（`student.py:51`）热启动新增行 |
| 3 | **中文 WER/CER + 归一化** | `wer.py:5,11` 只做 `[a-z0-9 ]`、`language="en"` | 换成按语言分支：`language="zh"` + 汉字/数字归一化；或直接 `jiwer.cer` |
| 4 | **speaker similarity** | 完全没有 | 自选 ECAPA/WavLM speaker embedding + 余弦，对每句 teacher vs student |
| 5 | **多音色 ONNX 评测** | `onnx_eval.py:13` 少 `voice` | 补 `"voice": np.array([vi], np.int64)`；Whisper 语言按 voice 前缀映射 |
| 6 | **`eval_full` 的 `.txt` 侧车文件** | `wer.py:11` 要求 `wav[:-4]+".txt"` | 在 `eval_full.py:37` 同时写 `.txt`（内容 `r["text"]`） |
| 7 | **中文语料** | `data/wikitext_sents.json` 全英文 | 自备中文句子（建议同时保留英文句做混读），并按「前 200 句 held-out」约定切分 |

### 10.3 真正的“未知数 / 决策点”
1. **选哪个教师**（最关键的架构决策）：
   - **A. `hexgrad/Kokoro-82M`（v1.0）**：8 个中文音色（`zf_xiaobei/xiaoni/xiaoxiao/xiaoyi`、`zm_yunjian/yunxi/yunxia/yunyang`，已核对 HF `voices/` 目录共 54 个），词表 114 符号、**声调 = 箭头 `↓→↗↘`**（`misaki/zh.py:20-28`，`KPipeline` 对 `repo_id` 结尾是 `/Kokoro-82M` 时走 `version=None` 的 `legacy_call` 路径）→ **Paradee 现有 `n_token=178`/vocab/已发布学生 embedding 完全兼容**，可复用 1.2/1.3 的 style 表机制；缺点：`legacy_call` **完全不做中英混读**（`ZHG2P.legacy_call` 只处理 CJK 段，英文段原样保留 → 拉丁字母不在 vocab → 被 `if c in m.vocab` 静默丢掉），且中文韵律只有 jieba 分词后的 IPA。
   - **B. `hexgrad/Kokoro-82M-v1.1-zh`**：103 个音色（`zf_001...`），`n_token=178` 但 **vocab 171 符号**，含注音符号 `ㄅㄆㄇ…` + **声调数字 1-5** + 若干汉字/标点（我下载 config 核对：`n_token=178`, `vocab size=171`, `max id=177`, `plbert hidden 768/12 层`）；`KPipeline` 对它的 `repo_id` 不满足 `endswith('/Kokoro-82M')` → 走 `version='1.1'` 的 `ZHFrontend`，**支持 `en_callable` 混读英文**（`misaki/zh_frontend.py:39,226`）。缺点：**id→符号映射和 v1.0 词表不同**，Paradee 已发布权重（vocab 114）不能直接热启动；但对「从零训 student」没有影响，只需让 student 的 `n_token=178` 与教师 vocab 对齐即可（171 ≤ 178 ✓）。
   - **我的判断**：中英双语的**首选 B**（混读 + 声调显式 + 音色多），代价是**放弃从 1.2/1.3 权重热启动**、且需要自写 `en_callable`（把英文段交给 misaki `en.G2P`，参考 `paradee/tts.py:207-213` 的构造方式）；若必须复用发布权重/8M→8.5MB 的 int8 量化收益，**选 A 并把中英按脚本分段（中文段走 `KPipeline('z')`、英文段走 `KPipeline('a')`，音素串拼接后一次送教师）**，这是 A 路线下实现混读的唯一干净做法。
2. **中文韵律/声调的信息量是否足够**：student 的 text side 只回归 `dur/F0/N/t_en`，声调信息必须经教师 F0/N 传下来。B 路线把声调显式 token 化（数字 1-5），教师 F0 更可靠 → 建议 B 路线把 F0 loss 权重上调（`train_text.py:56` 现在硬编码 `/100` 归一化，**没有 CLI 开关**，只能改常数或加参数）；A 路线靠箭头 token，同样能过 F0 传到学生，但混读是硬伤。
3. **tokenizer 长度**：`train_text.py:36` 按 batch 内最长 `T` 补零、`max_position_embeddings=512`、`tts.py:20` `MAX_PHONEMES=510`；中文 IPA 串长度短（一句 20 字 ≈ 80-120 符号），比英文更好；`gen_teacher.py:39` 的 `len(ps) > 400` 过滤对中文几乎不触发。
4. **许可证**：训练用 espeak 无碍；但若产品要闭源分发，**espeak-ng-data (GPL-3.0)** 必须移除 → 用 `g2p-without-espeak` 分支的思路自训 G2P，或只在训练期用 espeak、推理期自带中文 G2P（pypinyin + jieba，Apache/MIT）。
5. **算力/时间未知数**：作者在 **M4 Pro 24 GB** 上跑完全部；本机 **M1 Pro 32 GB**。我实测 batch1 前向 MPS ≈ 1.8-2x 单核 CPU，说明**训练加速有限**。按 README 的步数（text 8k + dec 50k + 5k + 5k + vhead 40k + 15k ≈ 123k step）与作者「最多同时两个 trainer」的说法，**单机预估 1-3 周量级**（未实测，属未知项，建议先跑 8-shard 小规模试通）。

### 10.4 建议的中文最小可跑命令序列（需先完成 10.2 的 1/2/7）
```bash
cd training && uv sync
# 0) 自备 data/zh_sents.json（list[str]）并把 gen_teacher.py 参数化（--voice/--lang/--device/--sents/--out）
uv run python scripts/gen_teacher.py 12000 --voice zf_xiaoxiao --lang z --sents data/zh_sents.json   # 需自写
uv run python scripts/regen_audio.py                                                                  # 目标波形仍须 CPU 渲染
# 1) text side（中文优先建议先 s+mlp，不要 m+mlp：会到 7.4M）
uv run python scripts/train_text.py s+mlp --steps 8000
# 2) decoder：谱损失 → GAN 阶梯
uv run python scripts/train_decoder.py A
uv run python scripts/train_decoder.py A --gan --mel-weight 10 --init-from checkpoints/dec_A/last.pt --steps 5000 --bs 8 --tag _gan10
uv run python scripts/train_decoder.py A --gan --mel-weight 3 --init-from checkpoints/dec_A_gan10/last.pt --steps 5000 --bs 8 --shards 8 --tag _gan3
# 3) v1.1 head（推荐；中文起音/擦音多，burst 分支重要）
X=(--head v2 --fine-stft --harm-weight 2 --mod-weight 5 --shards 999 --utmos)
uv run python scripts/train_vhead.py $X --steps 40000 --eval-every 10000 --tag zh_full
uv run python scripts/train_vhead.py $X --gan --mel-weight 3 --bs 8 --init-from checkpoints/vhzh_full/last.pt --steps 15000 --tag zh_fullgan
uv run python scripts/export_paradee_v1_1.py checkpoints/vhzh_fullgan/last.pt
# 4) 评测
uv run python scripts/eval_full.py s+mlp A --dec-tag _gan3     # 只对 A 路径有效；vhead 用 vh_ab.py 同款自写
uv run python scripts/utmos.py out/...
uv run python scripts/vh_ab.py checkpoints/vhzh_fullgan/last.pt 200 --wer   # WER 需改中文归一化
```

---

## 11. 其他已发现的坑 / 不一致（便于避坑）

1. **README 数字不一致**：`training/README.md:39` 说 decoder 3.85M，根 `README.md:167` 说 3.65M；实测 **3.849M**（§3）。
2. **`train_decoder.py` 的 `--mel-weight` 默认 45**，README 的发布流程是显式 10→3；照抄 README 没问题，但漏写 `--mel-weight` 会得到完全不同的损失平衡。
3. **`--shards` 默认值不一致**：`train_decoder.py` 999、`train_vhead.py:21` **8**、`train_text.py:12` 999。vhead 忘传 `--shards 999` 会只训 4,000 句。
4. `regen_audio.py:12` 只检查 `rows[0]` 的 `audio_cpu` 标志 → 部分重算的 shard 会被整片重写。
5. `train_text.py:25` / `train_decoder.py:34` 把 `d` pop 掉，但 `gen_teacher.py:29` 仍落盘 `d`（fp16, 512×T）→ 语料里约 19% 是永久不用的数据（中文语料可省）。
6. `export_paradee.py:15` 的默认路径 `checkpoints/text_s+mlp/last.pt`、`checkpoints/dec_A_gan3/last.pt` 与 README 命令一致，但 `train_text.py:19` 目录名是 `checkpoints/text_{preset}{tag}`（`+` 会进路径，zsh 里建议加引号）。
7. `checkpoints/*/last.pt` 同时存 `model/opt/D/optD`（`train_decoder.py:170-172`），torch≥2.6 的 `torch.load` 默认 `weights_only=True` 对这些含优化器 state 的 dict **可能失败**（脚本里用的是默认值）→ 若换新版 torch 报 `UnpicklingError`，加 `weights_only=False`。
8. `paradee/tts.py:23` 用**内部张量名 `/Clip_output_0`** 从 ONNX 里抠时长（`_with_output` 直接改 protobuf，`:26-72`）。改名/重导出（例如换 torch 版本导致导出图 node 名变化）会让 `with_timestamps` 静默失效（`DURATIONS` 找不到时 ORT 会报错）。**这是导出脚本之外必须回归的隐性契约**。
9. `web/misaki.js` 的 eSpeak→misaki 折叠表只覆盖英文（`:9-22`），中文/印地/法/西不需要；但如果你换中文教师到 A 路线（箭头声调），**浏览器端 G2P 也要产出箭头**才能对齐。
10. 并发风险：`training/uv.lock` 已被 `uv sync` 改写（working tree dirty），多人共用该 clone 时不要把 lock 变更当成 bug。

---

## 12. 本次审计的验证手段（证据）

在 `vendor/paradee/training/.venv`（torch 2.14.0, kokoro 0.9.4, misaki 0.9.4，由并行任务 `uv sync` 装好；我**未安装任何包、未跑训练**）：

1. `python scripts/student.py` → `s+mlp 4.23M (bert 0.85 / predictor 2.16 / text_encoder 0.81 / asr_proj 0.36)`；
2. 直接实例化并数参数：`xs+mlp 1.746M, s+mlp 4.232M, m+mlp 7.396M, l+mlp 15.464M`；`StudentDecoder`: `teacher 53.314M(gen 19.686), A 3.849M(gen 1.186), B 3.488, C 2.165, D 1.153, E 1.137, F 0.755, W 6.542, W2 4.386, L 7.862`；`VDecoder(v2) 3.653M (head 0.990M)`；`s+mlp + VDecoder(v2) = 7.88M`、`s+mlp + A = 8.08M` ——与 README 完全对上。
3. MPS 能力实测（torch 2.14.0 / M1 Pro）：`torch.stft(return_complex=True)`、`torch.polar`、`torch.istft` 均 OK；`float64` 张量在 MPS 上 `TypeError`（印证 `vhead.py:18-19` 必须 `.cpu().double()`）。`StudentDecoder('A')`/`VDecoder('v2')` 前向在 MPS 上均 OK：batch1/seg64 分别 **51 ms** vs CPU **90 ms**、**24 ms** vs CPU **51 ms**；挂上 `cpu_source_stft()` 后 MPS 仍 51 ms/iter（小 batch 下被 kernel 启动掩盖，大 batch 会放大）。
4. 下载并核对发布产物：`Paradee-8M-v1.3/onnx/paradee_int8.onnx` 大小 **8,462,503 B**，含 `input_ids` / `speed` / `voice` / `waveform` / `/Clip_output_0`、105 个 `DequantizeLinear`；v1.2/v1.3 的 `config.json`（`n_token=178`，`voices` 4/8 个，vocab 与 Kokoro-82M 逐项相同）。
5. 下载并核对教师侧：`hexgrad/Kokoro-82M` 的 `config.json`（`n_token=178`，vocab 114 符号、id 1..177 稀疏、0=pad）、`voices/` 共 54 个（含 8 个中文音色）、权重 `kokoro-v1_0.pth` 327 MB；`hexgrad/Kokoro-82M-v1.1-zh` 的 `config.json`（`n_token=178`, **vocab 171 符号，含注音符号与声调数字 1-5**）、103 个音色。
6. 读源码核对依赖链：kokoro 0.9.4 的 `pipeline.py:5` 顶层 import espeak → espeak 硬依赖；`:91-93` `device=None` 不会自动选 mps；`:121-127` zh 路径 `version=None if repo_id.endswith('/Kokoro-82M') else '1.1'`；`misaki/zh.py:20-28` 声调→箭头；`misaki/espeak.py:1-9` espeakng-loader 调用点。

---

## 13. 一句话给下游

**能复用的是「半解耦蒸馏 + vhead + int8 ONNX」这套骨架和全部损失/导出/评测代码；不能直接复用的是「多音色/H 语言语料生成 + 多音色训练循环 + 中文评测」，这三块必须自己写；中文的真正决策点是教师选型（Kokoro-82M v1.0 的箭头声调 vs Kokoro-82M-v1.1-zh 的注音+数字声调+混读），以及 `m+mlp` 会突破 8M 预算。**
