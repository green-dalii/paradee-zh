# 2027-01 轻量化端侧中文 TTS 竞争格局核实与 ShuoTTS `v3.3+` 战略路线

> 归档日期：2027-01-02 ｜ 对应追踪：GitHub Issues `#6`–`#15`, `#18`–`#20`
> 配套代码：`scripts/bench_v3_eval.py`、`tests/test_bench_v3.py`

---

## 1. 竞争格局独立核实（去水分口径）

2026 年底开源端侧中文/双语 TTS 分化为四个物理象限，经逐仓独立核实，各派真实边界如下：

| 象限 | 代表项目 | 真实全栈体积 | 单核 CPU / WASM | 声学与前端能力 | 商用许可 | 战略判断 |
|---|---|---|---|---|---|---|
| **Q1. 亚兆 DDSP / 源滤波** | `lvdou-tts`（89 KB）、`anytts-zh`（351 KB）、`chotu-tts-rs`（0.98 MB） | `<1 MB` | `75–225×` / `40–84×` WASM | 砍掉神经声码器；`anytts-zh` DNSMOS `3.235` 偏薄；无完整中英混读 | ❌ BZNSYP 严禁商用 / `MITNC-1.0` | **不回头去卷**：已有 `16.7 MiB` `v2.0.0` 兜底；亚兆级存在物理音质上限 |
| **Q2. 5–12 MB 纯 Rust FiLM** | **`mili-tts v0.3.x`**（`kevinzhow/mili-tts`） | `~8–12 MiB`（`4.83 MiB` 4.5M 主干 + `126 KiB×3` FiLM + `mili-yomi`） | `~30×` CPU / **`31.5×`** WASM | 3 音色内存瞬切；v0.3 刚加中英混读；`Seed-TTS-Eval test-zh` **`1.49–1.70%`** | ✅ 全栈 Apache-2.0 | **最直接威胁**：与我们正面重合纯 Rust + Apache-2.0 + 神经前端 + WASM 赛道 |
| **Q3. 15–35 MB 24 kHz 神经声码器** | **`ShuoTTS v3.2.0`**（28M：2 步 DiT + MIT Vocos） | `31.6 MiB`（`29.94 MiB` 单文件） | **`62.1×`** 1T CPU / `8.73×` WASM | 原版 MIT `Vocos-24kHz`；`Seed-TTS-Eval test-zh` **`1.11%`**（拼音 PER **`0.46%`**）、DNSMOS **`3.494`**；复杂工程 TN + 混读极强 | ✅ Apache-2.0 + MIT（0 GPL） | **核心护城河区**：需补齐多音色、块级流式、一键分发并瘦身 Vocos |
| **Q4. 50–160 MB 端侧流式克隆** | `NeuTTS Mini 1`（48M）、`RillTTS`（58M）、`MOSS-TTS-Nano`（100M）、`Hojo-TTS-Light V2`（157M） | `81–250+ MiB` | `Hojo V2` CPU **`1.4×`（TTFA 105 ms；11.9 ms 仅限 RTX 4090）**、`RillTTS` CPU **`1.5×`**、`NeuTTS` 安卓 `10.5×`（47 ms） | 支持零样本克隆/多语种 | `NeuTTS` 限年营收 `<$1M`；`Hojo`/`MOSS` Apache-2.0 | **不同算力层级**：CPU 单核比 ShuoTTS 慢 `40×`，难以轻装进 WASM |

> **关键核实更正**：`Hojo-TTS-Light V2` 宣称的 `11.9 ms` TTFA 为 **RTX 4090 GPU** 成绩；在 Intel Xeon CPU 上为 `105.1 ms` / `RTF=0.71`（`1.4×` 实时），`RillTTS` 在 CPU 上为 `RTF=0.669`（`1.5×` 实时）。

---

## 2. 第一性原理竞争力诊断

### 2.1 真实护城河（4 项交集目前无同级替代品）
1. **24 kHz 神经声码器质感 × 单核 62× 速度甜点**：外部 `Seed-TTS-Eval` 首测 `ShuoTTS v3.2.0` 拿到 **`1.11%` Paraformer CER**（优于 `mili-tts` 同基准 `1.49–1.70%`）、**`0.46%` 拼音+声调 PER**、**`DNSMOS OVRL 3.494`**（显著高出亚兆级 DDSP `3.235`）。
2. **全链路商用合规零雷区**：Apache-2.0 + MIT，0 GPL `espeak-ng`，0 BZNSYP 非商用权重，0 营收门槛。
3. **复杂工程文本 + 中英混读前端壁垒**：泛化 FST（`shuotts_wasm.wasm + shuotts_v3.2`、运算符、版本号、金额日期）+ 去捷径 `NeuralG2P v3.2` + 缩略词元音隔离，零硬编码黑名单。
4. **隐藏多音色架构红利**：锁定的原版 MIT `Vocos-24kHz` 基于 100 小时多说话人训练，新增多音色 FiLM 适配器时**完全无需重训 Vocos**。

### 2.2 四个必须正视的短板
1. **单音色卡死产品场景**（对比 `mili-tts` 3 音色、`Kokoro` 103 音色）。
2. **缺少真·块级流式（`TTFA ≤ 80 ms`）与一键接入生态**（`shuotts serve` OpenAI `/v1/audio/speech`、`pip`/`npm`/`brew`）。
3. **WASM 速度（`8.73×`）与体积（`29.9 MiB`）受制于 `Vocos-24kHz`**（独占 `13.04 MiB = 43.6%` 体积与 ~60% 便携/WASM 算力）。
4. **真实英文长尾能力暴露短板**：`Seed-TTS-Eval test_en`（CommonVoice 真实英文）实测 WER 为 **`4.52%`（49/1,085 词）**，戳破了 `Public-400 EN` 简单句的 `0.62%` 触顶假象。

---

## 3. 分阶段演进路线（与 GitHub Issues 一一对应）

### `v3.3.0` — 补齐产品生死短板（多音色 + 真流式 + 一键生态 + 外部基准）
1. **Issue `#20`（Benchmark v3 闭环）**：完成本机 4 臂（`v3.2 / v3.1 / v3.0 / Kokoro-82M`）`Seed-TTS-Eval` + 双 ASR + `DNSMOS P.835` 校准，再在 Colab GPU 补齐 **`mili-tts v0.3.1` + `Qwen3-1.7B/0.6B` + `VoxCPM1.5` + `CosyVoice2`** 同台实测。
2. **Issue `#7`（P0 · FiLM 极简多音色）**：在 2 步 DiT 主干上引入轻量 FiLM / 低秩音色适配器（`+150–300 KiB`/音色），零 Vocos 重训，首批提供 4–6 个高辨识度中英双语音色，总包体稳守 `~31 MiB`，支持内存毫秒级切换。
3. **Issue `#6` + `#14`（P0 · 块级流式 `TTFA ≤ 80 ms` + `shuotts serve` & 一键分发）**：基于已测滑窗 Overlap-Add（`chunk=16fr + ctx=±12fr` + 10 ms 余弦交叉淡化）+ 首块动态切分达成 `TTFA ≤ 80 ms`；交付 OpenAI 兼容 `POST /v1/audio/speech` 流式服务（无缝接入 LiveKit / Pipecat / Cherry Studio）及 `pip`/`npm`/Homebrew 包。

### `v3.4.0` — 夺回体积与 WASM 速度优势 + 攻坚真实英文
4. **Issue `#10` + `#11`（P1 · 100h 多说话人 Vocos-Lite 蒸馏 + 真整型 SIMD / Q4 混合量化）**：用 ≥100h 多说话人语料将 Vocos 从 `13.04 MiB` 蒸馏至 `4–6 MiB`，叠加 DiT 混合 Q4/INT8 与 WASM `relaxed-simd` / 真整型点积内核，目标单文件 **`15–20 MiB`**、WASM **`20×+`**。
5. **Issue `#12`（P1 · 真实英文攻坚）**：针对 `Seed-TTS-Eval test_en` `4.52%` WER 做逐句归因，升级轻量神经 EN-G2P + 补强英文语料，目标将真实英文 WER 压至 **`< 2.0%`**。
6. **Issue `#8`（P1 · 可控停顿与运行时内联纠错）**：零训练支持 `{行长|hang2 zhang3}` 内联拼音纠错与 `[pause:300ms]` 节奏控制。

### `v4.0` — 下一代架构研究储备
7. **Issue `#15`（P2）**：`12.5 Hz` 连续 Audio-VAE + 1 步 MeanFlow + 可选 `~3–5 MiB` 外挂零样本克隆编码器（核心单文件仍保持 `≤20 MiB` 零依赖）。
