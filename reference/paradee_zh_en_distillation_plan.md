# Paradee 中英双语 8M 级 TTS 蒸馏实施方案

> 基于 arXiv:2610.06817（Paradee v1.0 论文）与 sahilmahendrakar/paradee 开源训练管线（v1.0–v1.3）整理，
> 目标：从 Kokoro 系教师模型蒸馏出一个 **中英文双语（含混读）**、int8 单文件约 8.5–12 MB、单核 CPU 实时数十倍的端侧 TTS 模型。

---

## 0. TL;DR

1. **原论文只支持英文**：论文（描述 v1.0）在 Limitations 中明确写道 "Paradee speaks only a single English voice"，
   即单一英文音色 `af_heart`、8.07M 参数、8.5 MB int8。
2. **最新发布的 Paradee-8M-v1.3 支持 4 种语言 / 8 个音色**：英语（美音 af_heart、am_puck + 英音 bf_isabella、bm_fable）、
   印地语（hf_alpha、hm_omega）、法语（ff_siwis）、西班牙语（em_alex）。只有把"美式英语/英式英语"当作两种语言变体
   才会数出"5"；**v1.3 不支持中文**，且限制为"每个句子只用一种语言的发音"（无句内混读）。
3. v1.3 证明了加语言的代价极低：**不加任何新参数**（Kokoro 词表覆盖所有语言，音色表从 4 行扩到 8 行），
   从 v1.2 权重热启动，每个新音色配 12,000 句维基百科语料续训即可，弱语言靠数据过采样（末轮 3×）拉齐。
4. 中文音色走的是 Kokoro 自带的中文前端（misaki[zh]，jieba+拼音），但 v1.0/v1.3 教师的中文数据极少、
   官方评级 D 级。**要做出高质量中文，应以 Kokoro-82M-v1.1-zh（100 名中文说话人、>100 小时专业数据）为教师**，
   按本方案重新蒸馏两半。

---

## 1. 事实核对：论文与各版本语言支持演进

| 版本 | 载体 | 语言/音色 | 教师模型 | 关键变化 |
| --- | --- | --- | --- | --- |
| 论文 = v1.0 | Paradee-8M-v1.0 | **仅英文**，单音色 af_heart | Kokoro-82M | 两半解耦蒸馏 + 相位锁定滤波器 + int8，8.45 MB |
| v1.1 | GitHub/HF | 仅英文，af_heart | Kokoro-82M | 80 帧/秒谐波+噪声生成头替换 iSTFT 生成器与相位滤波器，62× 实时 |
| v1.2 | Paradee-8M-v1.2 | 英文 4 音色（美/英） | Kokoro-82M | 每半增加 `n_voices` 行可学习音色查找表，体积速度不变 |
| v1.3 | Paradee-8M-v1.3 | **英/印地/法/西**，8 音色 | Kokoro-82M | 从 v1.2 热启动续训；每新音色 12k 句 Wikipedia；弱语言末轮 3× 过采样；仍是 8.5 MB、62× 实时 |

对中英双语项目的直接启示：**"加语言"不需要加参数，只需要 (a) 教师能说该语言，(b) G2P 产出统一词表内的音素序列，(c) 足量教师合成语料 + 数据重加权。** 缺的只是"会说中文的强教师"——这正是选择 v1.1-zh 的原因。

---

## 2. 目标与验收标准

| 指标 | 目标值 | 说明 |
| --- | --- | --- |
| 参数量 | 8–10 M | 文本端 4.2–7.1 M + 解码器(含 v1.1 头) ~3.7 M + 2 行音色表 |
| 文件体积 | ≤ 12 MB int8 单 ONNX | 参考：官方 8 音色版本仍为 8.5 MB |
| 采样率 / 接口 | 24 kHz；`input_ids[1,T≤512] + speed + voice → waveform[1,S]` | 与 Paradee ONNX 契约一致 |
| CPU 速度 | ≥ 25× 实时（v1.1 头目标 ~60×） | 单线程，Apple M4 Pro 或同级 |
| 英文质量 | WER ≈ 教师同水平（Whisper large-v3），UTMOS 差距 ≤ 0.15 | 对标 v1.3 表格 |
| 中文质量 | Paraformer-zh/SenseVoice CER ≤ 5–8%；声调错误（倒字）人工抽检 ≤ 1% | UTMOS 对中文仅作相对参考 |
| 说话人相似度 | 对教师同句 ≥ 0.95（Resemblyzer 余弦） | 每个音色分别测 |
| 中英混读 | "帮我 check 一下 latency" 类句子的 CER、切换边界自然度 | 优于 v1.3 的"句级单语言"限制 |

---

## 3. 教师模型选型

| 方案 | 教师 | 音色 | 词表 | 优点 | 缺点 | 建议 |
| --- | --- | --- | --- | --- | --- | --- |
| **A（首选）** | `hexgrad/Kokoro-82M-v1.1-zh` | 中文 `zf_001`（或 zm_010 等）+ 英文 `af_maple`/`af_sol`/`bf_vale` | v1.1-zh 词表（注音符号声母 + 声调数字 1–5 + 完整英文音标，n_token=178） | 中文为 100 名专业说话人数据训练，质量远高于 v1.0 的 D 级中文音色；单教师流程最简 | 英文音色非 af_heart 顶级；英文数据仅约 3 小时合成数据 | ✅ 采用 |
| B | `hexgrad/Kokoro-82M`（v1.0） | `af_heart`(英) + `zf_xiaobei` 等(中) | v1.0 词表（IPA + 声调箭头） | 可直接复用官方 Paradee v1.2 权重热启动英文侧 | 中文音色官方评级 D，蒸馏上限被教师锁死 | ❌ 不推荐 |
| C（进阶） | A+B 双教师 | af_heart + zf_001 | 合并词表（两套 vocab 取并集重映射） | 两边都取最强音色 | 需做词表 union 重映射与两套 style 表，工程量最大 | 可作为 v2 演进 |

> 关键事实（已核对两份 config.json）：v1.0 与 v1.1-zh 的 `n_token` 都是 178，但**词表内容不同**——
> v1.0 用 `↓→↗↘` 表示声调，v1.1-zh 用 `ㄅㄆㄇ…` 声母 + 数字声调 + 少量汉字标记。因此**官方 Paradee 权重
> 不能直接换词表复用**，跨词表热启动只对非 embedding 模块逐层迁移（见 §7.5）。

---

## 4. 环境准备

```bash
# 训练代码与依赖（作者管线以 uv 管理）
git clone https://github.com/sahilmahendrakar/paradee
cd paradee/training && uv sync

# 中英文 G2P 前端
uv pip install "kokoro>=0.9.4" "misaki[zh,en]" soundfile espeakng-loader
# Linux 需系统级 espeak-ng（英文 fallback 与部分语种走 EspeakG2P）
sudo apt-get install -y espeak-ng
```

- 教师：`KPipeline(lang_code='z', repo_id='hexgrad/Kokoro-82M-v1.1-zh')`。
- 训练硬件：论文全程在 1 台 24 GB 笔记本（M4 Pro + MPS）完成；中文语料量加大后建议 1 张 24 GB 显存 GPU（4090/A100），
  1–2 天即可跑完全部阶段。

---

## 5. 词表与 G2P 前端（最核心的改造点）

1. **训练与部署必须用同一套 G2P**：论文实测，音素拼写规则不一致会让 Whisper 词错率从 ~2% 恶化到 ~31%。
   部署端（Web/JS/移动端）要内置与训练一致的 phonemizer（可参考仓库 `web/misaki.js` 的做法）。
2. 中文路径：`misaki[zh]`（第二代分词器，jieba 切词 + PaddleSpeech 变调逻辑 → 注音符号声母 + 声调数字）。
3. 英文路径：`misaki[en]`，美音 `trf=False, british=False`（或装 espeak-ng fallback 处理生词）。
4. 混读路径：构建 zh 管线时传入 `en_callable`（参考官方 `make_zh.py`），英文单词在中文句内自动转 IPA，
   使整句输出统一的 token 序列——这是实现句内 code-switching 的关键。
5. 学生 `TextStudent(n_token=178)` 直接沿用 v1.1-zh 的 `config.json` 词表，一行不用改。

---

## 6. 蒸馏语料库构建（约 20,000–25,000 句 / 40–50 小时）

### 6.1 配比

| 语料类型 | 占比 / 句数 | 来源建议 | 作用 |
| --- | --- | --- | --- |
| 纯中文 | ~45%，10,000 句 | 中文维基百科、新闻、小说对话；覆盖四声+轻声+儿化、长短句 | 声韵调组合覆盖 |
| 纯英文 | ~35%，8,000 句 | 直接复用仓库 `data/wikitext_sents.json` 子集 | 承接 Paradee 英文能力 |
| 中英混读 | ~20%，4,000–5,000 句 | 科技/职场/口语语料，或 LLM 批量生成后人工抽检 | 混读边界韵律 |

前 200 句（每音色）held-out 做评测，绝不混入训练。

### 6.2 生成脚本改造（`gen_teacher.py → gen_teacher_zh.py`）

需要改动的四点（其余照抄原脚本，仍按 500 句/分片保存 phonemes、时长、F0、能量、512 维音素特征、波形）：

```python
# 1) 双语管线：zh 为主，英文回调
en_pipe = KPipeline(lang_code='a', repo_id='hexgrad/Kokoro-82M-v1.1-zh', model=False)
def en_callable(text):
    return next(en_pipe(text)).phonemes
zh_pipe = KPipeline(lang_code='z', repo_id='hexgrad/Kokoro-82M-v1.1-zh', model=model, en_callable=en_callable)

# 2) 长句抢拍(rushing)修正——v1.1-zh 官方补丁，>83 token 开始线性减速
def speed_callable(len_ps):
    speed = 0.8
    if len_ps <= 83:  speed = 1
    elif len_ps < 183: speed = 1 - (len_ps - 83) / 500
    return speed * 1.1
# 3) style 向量按音素数取行：ref = pack[len(ps)-1]（style 随长度变化，学生要从数据中学）
# 4) 语料清洗：len(ps)>400 的句子跳过；混读句保证英文词也走 en_callable
```

- **必须**用 `regen_audio.py` 的思路**在 CPU 上以每句固定随机种子重渲染全部目标波形**：
  Kokoro 的谐波激励源 STFT 相位在 CPU/GPU(MPS) 间存在 ±π 分支差异，解码器要模仿的是 CPU 版本。
- 预期产出约 12–15 GB 分片。

---

## 7. 训练流程（两半解耦，严格照抄论文超参 + 中文适配）

### 7.1 文本端（preset `s+mlp` 或 `m+mlp`）

```bash
uv run python scripts/train_text.py s+mlp --steps 8000     # 论文原始配置
# 中文建议：preset m+mlp（约 7.1M，ALBERT 384 维），步数 15k–20k，并在损失中把 F0 权重上调 1.5–2×
```

- 输入音素 ID，teacher forcing 给定教师时长，L1 拟合：log 时长、F0、能量、512 维音素特征。
- 论文结论：**必须直接拟合教师中间特征**。用音频损失"讨好教师解码器"训练的文本端，换到学生解码器上 UTMOS 从 4.52 掉到 3.78；特征监督版为 4.39。
- 论文结论：192 通道 + 2 层 MLP 投影（Linear→GELU→Linear）比线性投影 UTMOS 高 0.21（4.36 vs 4.15），因为教师 512 维特征 99% 方差需要 ~430 秩，线性层秩不足。
- 中文适配理由：声调语言对 F0 精度极其敏感（倒字即错），F0 加权 + 更大容量 + 更多步数是主要保险。

### 7.2 解码器（preset A，3.85M；损失权重平衡是成败关键）

```bash
# 阶段一：纯频谱损失 50k 步（log-mel L1 + 多分辨率 STFT, FFT=512/1024/2048），bs 16
uv run python scripts/train_decoder.py A
# 阶段二：加 GAN（MPD 周期 2/3/5/7/11 + MRSD，共 3.2M），频谱权重 10 → 3 阶梯下降，各 5k 步，bs 8
uv run python scripts/train_decoder.py A --gan --mel-weight 10 --init-from checkpoints/dec_A/last.pt --steps 5000 --bs 8 --tag _gan10
uv run python scripts/train_decoder.py A --gan --mel-weight 3  --init-from checkpoints/dec_A_gan10/last.pt --steps 5000 --bs 8 --shards 8 --tag _gan3
```

- 论文实测：只加 GAN 但沿用 HiFi-GAN 默认 mel-weight=45，UTMOS 纹丝不动（2.98→3.02）；
  降到 10 → 3 后跳到 4.37。**把解码器做大一倍都没有调整损失权重有用。**
- 中文注意：普通话翘舌/舌面擦音（zh、ch、sh、j、q、x）能量集中在 4–8 kHz，更需要判别器充分介入去除金属感。

### 7.3 换装 v1.1 谐波+噪声生成头（强烈建议，替代相位滤波器）

```bash
X=(--head v2 --fine-stft --harm-weight 2 --mod-weight 5 --shards 999 --utmos)
uv run python scripts/train_vhead.py $X --steps 40000 --eval-every 10000 --tag 2_full
uv run python scripts/train_vhead.py $X --gan --mel-weight 3 --bs 8 --init-from checkpoints/vh2_full/last.pt --steps 15000 --tag 2_fullgan
```

- 该头工作在 80 帧/秒、不做上采样，正弦谐波相位由 F0 直接构造（天生相位锁定），**免掉针对中文女声高基频重调 2–8 kHz 相位滤波器的整块工作**，速度 ~62× 实时。

### 7.4 拼装、数据重加权与"多音色"

- 拼装：学生文本端输出直接接学生解码器，**不做任何联合微调**（论文：两半误差不叠加，4.36/4.37 分半成绩 → 合体 4.39）。
- 双音色：`TextStudent(..., n_voices=2)`，每半一张 2 行 style 查找表（行 0=中文音色，行 1=英文音色），ONNX 增加 `voice: int64[1]` 输入。
- 数据重加权（v1.3 做法）：若某侧明显落后（如英文在 v1.1-zh 教师下偏弱），最后一轮训练把弱语言语料过采样 2–3×。

### 7.5 可选捷径：从官方权重热启动（工程收益大，需处理词表差异）

v1.3 证明"从上一版权重续训 + 每音色 12k 句"是成立的。跨词表可行做法：

- 解码器（声学侧，基本语言无关）：**全部权重**直接从 Paradee v1.2/v1.3 的 `decoder.pt` 加载；
- 文本端：`bert/predictor/text_encoder/asr_proj` 主体权重加载，**音素 embedding 行按"两词表符号交集"重映射**，
  v1.1-zh 特有 token（ㄅㄆㄇ、声调数字等）随机初始化；
- 之后按 §7.1–7.3 用中英语料继续训练。预期把训练量砍掉一半以上（v1.3 仅用 1 张云 GPU）。

---

## 8. 评测

```bash
uv run python scripts/eval_full.py s+mlp A --dec-tag _gan3   # 学生 vs 教师 + 试听 WAV
uv run python scripts/rtf.py s+mlp A --dec-tag _gan3         # 单线程速度
uv run python scripts/utmos.py out/some_dir                  # UTMOS (utmos22_strong)
uv run python scripts/wer.py out/some_dir                    # Whisper WER（对照每句 .txt）
```

- 中文必须补：**Paraformer-zh 或 SenseVoice 算 CER**（UTMOS 主要在英文/日文评分数据上训练，对中文倒字不敏感，只作教师-学生相对比较；v1.3 卡片对此有明确说明）。
- 分音色报告：200 held-out 句 × 每音色；UTMOS/NISQA + WER/CER + Resemblyzer 说话人相似度（对教师同句）。
- 混读专项：50–100 句混读集，人工听测切换边界 + ASR 混合错误率。
- 论文教训：UTMOS 检测不了 2–8 kHz 嗡嗡声（仅差 0.13），**最终裁决靠人耳抽检**。

---

## 9. 量化与 ONNX 导出

```bash
uv run python scripts/export_paradee_v1_1.py checkpoints/vh2_fullgan/last.pt
```

- **仅权重量化**：每个权重矩阵按输出通道 int8 + fp16 scale，其余参数 fp16；**Snake 激活参数保持 fp32**
  （量化会把极小值四舍五入成 0 产生 NaN）。教师实测 int8 几乎无损，但 4-bit 会明显掉点（小模型没有冗余通道吸收舍入）。
- **STFT 算子**：导出必须用 Paradee 自带的精确 `ConvSTFT`，不要用 Kokoro 的 `CustomSTFT`
  （与训练时 `torch.stft` 不匹配，实测损失 ~0.5 UTMOS）。
- 导出后先自检 ONNX 图输出与 PyTorch 逐字节一致，再测 int8 版 UTMOS/CER 与单线程速度。

---

## 10. 部署要点

- 单 ONNX 契约：`input_ids int64[1,T]`（`config.json` 词表 + 两端 0 padding，≤512 token）、`speed float32[1]`、
  `voice int64[1]` → `waveform float32[1,S]`@24 kHz；时长张量可用于 `with_timestamps` 词级时间戳。
- **训练用哪套 misaki/eSpeak 规则，端上就用哪套**（浏览器端参考 `web/misaki.js`；服务端直接用 misaki[zh,en]）。
- 中文长文本按标点切句（≤100 token/句）送入，规避教师 rushing 问题并降低显存/延迟峰值。

---

## 11. 避坑清单（坑 → 症状 → 解法）

| # | 坑 | 症状 | 解法 |
| --- | --- | --- | --- |
| 1 | 教师选 v1.0 的 D 级中文音色 | 学生中文怎么练都"塑料感" | 换 v1.1-zh 教师（上限=教师） |
| 2 | 直接拿官方 Paradee 权重当双语学生 | 音素 ID 全对不上，胡读 | 跨词表只迁移非 embedding 模块，见 §7.5 |
| 3 | GPU 上生成蒸馏语料 | 波形与 CPU 版相位不一致，解码器学歪 | CPU + 每句固定种子重渲染 |
| 4 | 中文长句不减速 | >83 token 句子明显抢拍 | speed_callable 补丁 / 按标点切句 |
| 5 | GAN 阶段 mel-weight 保持默认 45 | UTMOS 卡 3.0，机器人声 | 阶梯降到 10 → 3 |
| 6 | 文本端用音频损失训练 | 换解码器后崩到 3.78 | 只用教师特征 L1 直接监督 |
| 7 | 线性投影 192→512 | UTMOS 卡 4.15 | 换 2 层 MLP 投影 |
| 8 | 量化了 Snake 参数 / 激活 | NaN 或音质骤降 | 仅权重 int8，Snake fp32，激活不量化 |
| 9 | 导出用 Kokoro CustomSTFT | UTMOS 掉 ~0.5 | 用 ConvSTFT |
| 10 | 部署端 phonemizer 与训练不一致 | WER 从 2% → 31% | 前后端锁定同一 G2P 版本与词典 |
| 11 | 只看 UTMOS 验收中文 | 倒字/嗡嗡声漏检 | Paraformer CER + 人耳抽检 |
| 12 | 弱语言语料不加权 | 该语言明显落后教师 | 末轮 2–3× 过采样（v1.3 做法） |

---

## 12. 里程碑与算力估算

| 阶段 | 内容 | 预估 |
| --- | --- | --- |
| M1 | 教师选型 + G2P 打通 + 词表确认 | 1–2 天 |
| M2 | 语料 25k 句合成（含混读）+ CPU 重渲染 | 0.5–1 天（GPU 合成） |
| M3 | 文本端训练（m+mlp，含 F0 加权） | 半天 |
| M4 | 解码器频谱 50k + GAN 10k（可选 +vhead 55k） | 1–2 天（单卡） |
| M5 | 拼装 + 评测迭代（CER/WER/听测） | 1–2 天 |
| M6 | int8 导出 + 部署端联调 | 1 天 |

合计：**单人 + 单张 24 GB GPU，约 1 周内可产出首个可评测版本**（论文作者在笔记本上完成同量级工作；v1.3 续训仅用一张云 GPU）。

---

## 13. 参考资料

- 论文：Paradee: Distilling Kokoro-82M into an 8M-Parameter Single-Voice TTS Model — https://arxiv.org/abs/2610.06817
- 代码/训练脚本：https://github.com/sahilmahendrakar/paradee （training/README.md 含全部命令）
- 模型：https://huggingface.co/sahilmahendrakar/Paradee-8M-v1.3 （v1.3=4 语言 8 音色）
- 中文教师：https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh （100 名中文说话人，>100 小时）
- 英文教师：https://huggingface.co/hexgrad/Kokoro-82M
- G2P：https://github.com/hexgrad/misaki （misaki[zh] = jieba + 拼音；misaki[en]）
- 上游架构：StyleTTS 2 (arXiv:2306.07691)、iSTFTNet (arXiv:2203.02395)、HiFi-GAN (arXiv:2010.05646)
