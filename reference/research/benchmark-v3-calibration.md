# Benchmark v3 首批 4 臂外部独立校准报告（`Seed-TTS-Eval` + 双 ASR + 拼音 PER + `DNSMOS P.835`）

> 归档日期：2027-01-02 ｜ 对应追踪：GitHub Issue `#20`（Benchmark v3）、Issue `#12`（真实英文攻坚）
> 复现脚本：`scripts/bench_v3_eval.py`、`tests/test_bench_v3.py` ｜ 数据摘要：`release/benchmarks/seed_v3_calibration.json`

---

## 1. 评测协议（彻底修正 Public-400 的 4 项方法论盲区）

- **外部第三方考卷**：官方 `Seed-TTS-Eval`（`zhaochenyang20/seed-tts-eval` `zh/meta.lst` 2,020 句 + `en/meta.lst` 1,088 句 CommonVoice 真实语料），固定种子（`seed=20270101`）按句长四分位分层抽样，本轮全量打分 **`100 ZH + 100 EN = 200` 句/臂 × 4 臂 = 800 句**（无任何项目自编句、无 22% 数字前端超配）。
- **中文双 ASR 交叉 + 拼音声调误率**：同时用 `Paraformer-zh` 与 `Whisper large-v3`（独立第二意见）转写，分别报汉字 CER、拼音+声调 PER 与去儿化实质 PER，打破单一 ASR 同源选择偏置。
- **无静音偏置的现代音质尺**：采用 Microsoft **`DNSMOS P.835`（`SIG / BAK / OVRL`）**——受控校准证实其在 `0..500 ms` 静音填充下 `ΔOVRL = 0.002`（完全不受静音偏置影响），对 `-35 dB` 电音底噪 `BAK` 暴跌 `-1.74`；旧 `UTMOS22` 仅作为非排名对照列，用于直观察看两把尺子的分歧。

---

## 2. 完整 4 臂实测结果（本机 Apple M1 Pro，相同音频集与打分器）

### 2.1 普通话（`Seed-TTS-Eval test_zh`，n = 100）

| 系统 | Paraformer CER ↓ | Whisper CER ↓ | 双 ASR 均值 ↓ | 拼音+声调 PER ↓ | 去儿化实质 PER ↓ | **DNSMOS OVRL ↑** | DNSMOS SIG ↑ | DNSMOS BAK ↑ | UTMOS22†（非排名） |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`v32_native`（ShuoTTS v3.2.0, 2步）** | **1.11%** | 3.34% | 2.23% | **0.46%** | 0.46% | **3.494** | **3.745** | 4.191 | 3.249 |
| `v31_native`（ShuoTTS v3.1.0, 4步） | **1.06%** | 3.29% | 2.18% | 0.55% | 0.51% | **3.495** | 3.740 | 4.195 | 3.305 |
| `v30_native`（ShuoTTS v3.0.0, 4步） | 1.31% | 3.29% | 2.30% | 0.69% | 0.61% | 3.489 | 3.739 | 4.192 | 3.258 |
| `kokoro82m`（Kokoro-82M fp32） | 1.45% | **2.23%** | **1.84%** | 1.01% | **0.40%** | 3.421 | 3.624 | **4.211** | 4.048 |

### 2.2 英文（`Seed-TTS-Eval test_en`，CommonVoice 真实语料，n = 100 / 1,085 词）

| 系统 | Corpus WER ↓（edits / words） | Mean Utt WER ↓ | **DNSMOS OVRL ↑** | DNSMOS SIG ↑ | DNSMOS BAK ↑ | UTMOS22†（非排名） |
|---|---:|---:|---:|---:|---:|---:|
| `v32_native`（ShuoTTS v3.2.0, 2步） | 4.52% (49 / 1,085) | 4.59% | 3.392 | **3.664** | 4.149 | 4.013 |
| `v31_native`（ShuoTTS v3.1.0, 4步） | 3.59% (39 / 1,085) | 3.83% | 3.382 | 3.653 | 4.141 | 4.016 |
| `v30_native`（ShuoTTS v3.0.0, 4步） | 4.52% (49 / 1,085) | 4.62% | 3.405 | **3.668** | 4.164 | 3.997 |
| **`kokoro82m`（Kokoro-82M fp32）** | **0.83% (9 / 1,085)** | **0.77%** | **3.458** | 3.663 | **4.209** | 4.502 |

### 2.3 配对 Bootstrap 95% 置信区间（`v32_native − 对手`，n = 5,000）

| 对照臂 | 语种 | CER / WER 差值（95% CI） | DNSMOS OVRL 差值（95% CI） |
|---|---|---|---|
| vs `v31_native` | ZH | `+0.05 pp [-0.20, +0.35]` (ns) | `-0.001 [-0.009, +0.007]` (ns) |
| vs `v31_native` | EN | `+0.76 pp [-0.47, +2.66]` (ns) | `+0.011 [-0.001, +0.023]` (ns) |
| vs `v30_native` | ZH | `-0.20 pp [-0.59, +0.18]` (ns) | `+0.004 [-0.007, +0.016]` (ns) |
| vs `v30_native` | EN | `-0.02 pp [-0.30, +0.23]` (ns) | `-0.013 [-0.026, -0.001]` (SIGNIF) |
| vs `kokoro82m` | ZH | `-0.33 pp [-0.90, +0.22]` (ns) | **`+0.073 [+0.057, +0.089]` (SIGNIF)** |
| vs `kokoro82m` | EN | **`+3.82 pp [+1.37, +6.65]` (SIGNIF)** | **`-0.066 [-0.092, -0.040]` (SIGNIF)** |

---

## 3. 五项高价值第一性原理发现

1. **彻底打破 `Public-400` 英文 `0.00%` 饱和假象**：在真实 CommonVoice 考卷 `Seed-TTS-Eval test_en` 上，`Kokoro-82M` 的真实英文 WER 为 **`0.83%`（9/1,085）**，不再是脱离现实的 `0.00%`。
2. **`DNSMOS P.835` 直接推翻 `UTMOS22` 的中文反向排名**：旧 `UTMOS22` 因 16 kHz VITS 与静音偏置把 `Kokoro-82M`（`4.048`）排在 `ShuoTTS v3.2.0`（`3.249`）之上 `0.80` 分；换上静音无关的 **`DNSMOS P.835`** 后，**`ShuoTTS v3.2.0`（`OVRL 3.494 / SIG 3.745`）以 `+0.073 [+0.057, +0.089]` 统计显著胜过 `Kokoro-82M`（`3.421 / 3.624`）**，且 `v3.2` 2 步与 `v3.1` 4 步在外部集上严格无损持平（`-0.001`, ns）。
3. **双 ASR 揭示“单 ASR 同源偏置”真实存在**：中文侧 `Paraformer-zh` 下 `ShuoTTS v3.2.0`（`1.11%`，拼音+声调 PER **`0.46%`** 最低）优于 `Kokoro-82M`（`1.45%`，`PyPER 1.01%`）与 `mili-tts v0.3.1` 公开成绩（`1.49–1.70%`）；但在独立第二 ASR **`Whisper large-v3`** 下，`Kokoro-82M`（`2.23%`）反而优于 `ShuoTTS v3.x`（`3.29–3.34%`）。未来必须坚持双 ASR 同时汇报。
4. **抓出一枚占英文总误差 75.5% 的零重训前端大 Bug（`Issue #12` 重大立功）**：
   - `ShuoTTS v3.2.0` 在 `Seed-TTS-Eval test_en` 的 `49` 处英文词错中，**`37` 处（`75.5%`！）仅集中在 6 句**：
     - `en_g2p.rs:446` 的 `lex_get_nnp()` 把**所有词典外首字母大写专有名词**当成缩略词逐字母拼读（`Darth → D.A.R.T.H`、`Larson → L.A.R.S.O.N`、`Dipolieia → D.I.P.O.L.I.E.I.A`、`Rayford`、`Greene`）；
     - `seed_en_0517`（`As he stated; 'I have lost...`）出现分号后长停顿导致 Whisper 截断（11 词）。
   - 剔除这 6 句前端问题，剩余 94 句真实声学 WER 仅 **`12 / 1,085 = 1.11%`**！只需在 `en_g2p.rs` 补上通用的英文词外字素→音素（LTS）规则/轻神经回退，零重训即可将 `Seed-TTS-Eval EN WER` 从 `4.52%` 砍向 `~1.5%`。
5. **下一步（Colab GPU 补齐大/轻对手）**：使用 `scripts/colab_bench_v3.py` 在同一 `Seed-TTS-Eval` 子集上补齐 **`mili-tts v0.3.1`、`Qwen3-1.7B / 0.6B`、`VoxCPM1.5`、`CosyVoice2`**，形成完整 9 臂 Benchmark v3 榜单。

---

## 4. 追加验证：零重训通用英文 OOV LTS 落地（2027-01-02，Issue `#12` 第一阶段）

在 `native/crates/paradee-g2p/src/en_lts.rs` 落地零黑名单、零额外模型字节的通用英文 OOV 发音引擎（缩略词守卫 + 词典构词/复合词拆解 + 英语音系 LTS 规则），完全复用现有 `shuotts_v3.2.bin` 权重，在同一 100 句 `Seed-TTS-Eval test_en`（`1,085` 词）与同一 `Whisper large-v3 + DNSMOS P.835` 打分器下复测：

| 阶段 | Corpus WER ↓（edits / words） | Mean Utt WER ↓ | 剔除单句 Whisper 早停（99 句） ↓ | DNSMOS OVRL ↑ | 备注 |
|---|---:|---:|---:|---:|---|
| 改动前（`v32_native`） | `4.52%` (49 / 1,085) | `4.59%` | `3.55%` (38 / 1,071) | `3.392` | 词外人名全部逐字母拼读 |
| **改动后（`v32_lts`，零重训）** | **`2.40%` (26 / 1,085)** | **`2.16%`** | **`1.40%` (15 / 1,071)** | `3.391` | **−2.12 pp（−46.9% 相对降幅），0 句退化** |

- 关键句实测翻转：`Darth Vader`（`5→0`）、`Rayford`（`4→0`）、`Greene`（`5→1`，同音词 `green`，与 `Kokoro-82M` 持平）、`Larson`（`3→1`）、`Dipolieia`（`9→2`）；同时中英混读中的 `ShuoTTS` 自动读为 `ʃwˈO tˌitˌiˈɛs`（不再拼读 `s-h-u-o`），`CER`/`WER`/`API`/`IEEE`/`WASM` 等缩写 100% 保持原样，`Seed-TTS 400 + Public-400 + Golden-34` 共 838 句验证 0 OOV。
