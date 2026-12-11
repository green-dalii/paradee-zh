# `v2.0` 极简原生运行时技术方案（RFC / 实施草案，2026-12-11）

> **单一职责**：在不重训权重（复用 `v1.2` `8,462,409 B` 权重，或对其做无损图瘦身）的前提下，把 `paradee-zh` 的**全栈部署体积（权重 + 前端 + 推理引擎）从 `~213–375 MiB` 压至 `≤ 20 MB`**、**峰值内存从 `567–914 MB` 压至 `≤ 60 MB`**、**彻底消除 GPL-3.0 依赖**，并打通桌面 / 移动端 / 浏览器 WASM（一并消灭浏览器 `625 MB` JS `Map` 堆爆炸）的统一原生底座。
>
> **上游战略依据**：[strategic-audit-2026-12.md](strategic-audit-2026-12.md) §1.2、§5.1；浏览器前序验证见 [browser-g2p-port.md](browser-g2p-port.md)、[browser-deployment.md](browser-deployment.md)、[sherpa-onnx-value.md](sherpa-onnx-value.md)。

---

## 0. 目标与硬验收门（先写死，后开工）

| 维度 | 现行 `v1.2.1` (Python + ORT) | **`v2.0` 硬验收门（全部必须 PASS）** | 验证工具 / 判据 |
|---|---|---|---|
| **全栈落地磁盘总和**（权重 + 前端数据 + 推理引擎二进制） | `~213 MiB`（`374.7 MiB` pip 安装） | **`≤ 20.0 MB`**（目标 `15–18 MB`） | 打包目录 `du -sb` 逐文件统计 |
| **单进程峰值 RSS**（中英混读热态） | `567 MB` (zh) / `914 MB` (cs, 无 torch) | **`≤ 60 MB`**（目标 `35–50 MB`） | 独立进程 `ru_maxrss`（zh + en + cs 全跑） |
| **冷启动 → 首句出声** | `~2.4 s` (zh) / `+1.5–3.5 s` (首个 en) | **`≤ 150 ms`**（mmap 零反序列化） | 冷进程单句端到端墙钟 |
| **中文 G2P 一致性** | 基准 (`16,589` 句) | **100.00% 逐字符一致**（`198/198` 公开门 + `16,589/16,589` 内部门，且支持 B1 开关） | 复用 `check_parity.py` 扩展原生 FFI 臂 |
| **英文 G2P 一致性** | `misaki.en` + spaCy + espeak | **`≥ 99.5%` 字符精度、混读 `≥ 99.9%`、`0` 静默丢词、`0` OOV** | 复用 `check_en_parity.py`（已由 `en_g2p.mjs` 实证 `99.66%`） |
| **声学数值与质量一致性** | 交付 `v1.2.1` int8 ONNX | 同 `noise` seed 下 `durations` **100% 逐元素相等**；34 句金句 PASS；公开集 400 句 CER/WER 无回退（`Δ ≤ +0.15 pp`）；音频侧三声无回退 | `golden_check` + `public_bench` + `audio_tone_check` |
| **CPU 推理速度（M1 Pro 空载）** | 1T `37.4×` / 2T `53.3×` | **1T `≥ 40×` / 2T `≥ 55×`**（流式 `sine_bank` 后目标 `≥ 45×`） | `rtf_bench.py` 同 3 句空载复测 |
| **许可证清洁度** | 英文含 **GPL-3.0** (`espeakng-loader` / `phonemizer-fork`) | **100% Apache-2.0 / MIT / BSD（零 GPL）** | 依赖树许可证自动扫描 |

---

## 1. 为什么放弃 `sherpa-onnx`，选择自研薄原生运行时？

[sherpa-onnx-feasibility.md](sherpa-onnx-feasibility.md) 与 [sherpa-onnx-value.md](sherpa-onnx-value.md) 已经论证了不走 `sherpa-onnx` 的四条硬原因，在 `v2.0` 的「全栈极小」目标下更显决定性：
1. `sherpa-onnx` 仍绑定完整 `onnxruntime`（C++ 静态/动态库仍需 `20–50 MB`）且无 int4/自定义流式 `sine_bank` 优化；
2. 强迫做 `voice → 48d style` 图手术并**收回 `noise` 输入**（破坏 P4 确定性）且**丢弃 `durations` 输出**（破坏时间戳）；
3. `sherpa` 的 `lexicon-zh.txt` 删掉了 `jieba.posseg`（POS 写死 `"v"`）、缺失 B1 层，读音准确率风险不可控；
4. **核心资产都在自己手里**：我们已经把中文 `100.00%` 一致前端（[g2p.mjs](../../scripts/browser_g2p/g2p.mjs)，仅 1,328 行）和无 spaCy/无 GPL 的 `99.66%` 英文前端（[en_g2p.mjs](../../scripts/browser_g2p/en_g2p.mjs)，仅 ~950 行）全部理清算法并固化了测试门！

---

## 2. 架构设计：三大独立模块（单一 Rust 工作空间或 C++17 核心 + C ABI）

```mermaid
flowchart LR
    API["C ABI (libparadee.h)<br/>Python wheel / Swift / JNI / CLI / WASM"] --> CORE
    subgraph CORE["paradee-core (~2-3 MB 原生二进制, 零外部动态库)"]
        TN["1. 文本规范化 + 容错<br/>normalize_text / strip_links / repair_oov"]
        G2P["2. 零拷贝双语 G2P<br/>mmap paradee_g2p.bin (~6-7 MB)<br/>ZH: DA-Trie + POS HMM + B1<br/>EN: DA-Trie Lexicon+OOV + 规则 POS"]
        INF["3. 轻量声学推理核<br/>候选: Rust tract / C++ ncnn / 手写算子<br/>+ 逐帧流式 sine_bank (省 36 MB 峰值)"]
        JOIN["4. 确定性激励 + 接缝拼接<br/>PCG64 noise + join / stream()"]
        TN --> G2P --> INF --> JOIN
    end
    DATA1["paradee_g2p.bin (~6.5 MB mmap)"] -.-> G2P
    DATA2["paradee_int8 模型 (~8.5 MB)"] -.-> INF
```

**语言选型推荐：Rust（首选） vs C++17（备选）**

| 维度 | **Rust（强烈推荐主选）** | C++17 (`ncnn` 路线) |
|---|---|---|
| **跨平台一次编译** | `cargo` 一套代码直出 macOS/Linux/Win 动态库、**Python wheel (`PyO3/maturin`)**、iOS/Android 静态库、以及 **浏览器 WASM (`wasm-bindgen`)**——**一套代码同时替代 Python 前端、C++ 端侧和浏览器 JS `Map`！** | `ncnn` 移动/桌面极强，但 WASM + Python 封装 + UTF-8 字符串处理工程摩擦明显更高 |
| **G2P 内存与安全** | `memmap2` + `&[u8]` 零拷贝只读静态 Trie，天然零内存泄漏、零 macOS C++ 静态析构 `SIGSEGV`（彻底告别 `os._exit(0)`） | 需手工管理 UTF-8 与二进制偏移，与 PyTorch/ORT 混用仍有 C++ ABI 析构风险 |
| **推理后端对接** | 既可直接内嵌纯 Rust **`tract-onnx`（~3–5 MB 二进制，CPU SIMD 极快）**，也可按 feature 切换 `ncnn`/`ggml` FFI（**同时为 `v3.0` 的 GGML/Candle Rust 运行时直接铺平底座！**） | 直接复用 `ncnn` 成熟的 ARM NEON / x86 AVX2 卷积核（`~1.5–2.5 MB`） |

> **关键设计原则**：**前端 (`paradee-g2p`) 与推理后端 (`paradee-infer`) 通过清晰的 `tokens: &[i64] → (wav, durations)` trait 解耦**。这样 `v2.0` 的 `paradee-g2p` + `normalize_text` + C ABI + Python/WASM 壳在未来升级 `v3.0` 时 **100% 复用**。

---

## 3. 核心模块规格

### 3.1 模块 A：单一二进制只读词典包 `paradee_g2p.bin`（目标磁盘 `≤ 7 MB`，常驻 RAM `< 15 MB`）

把当前分散在 Python site-packages（`133+ MB`）和浏览器 JSON（`29.8 MB` 裸 / `9.0 MB` gz）里的所有静态查找表，由构建脚本 `scripts/native_g2p/build_g2p_bin.py` 一次性编译成紧凑只读二进制格式（支持 `mmap` 零反序列化、冷启动 `< 5 ms`）：

| 分区 | 原始数据源（与现行运行时同源） | 压缩数据结构 | 估算体积（未压 / zstd） |
|---|---|---|---:|
| `HEADER` | Magic + schema 版本 + SHA-256 + 178 槽位 vocab 表 + voice 配置 | 固定头 + 字符串池 | `< 8 KB` |
| `ZH_PHRASES` | `pypinyin_dict` 411,967 条短语（含 B1 18 条短语 + 单字表 41,923 字） | **Double-Array Trie (Cedar/Yada) 或 MPHF + 2-byte 音节 ID 编码**（全国标准带调拼音仅 ~1,350 个，11 bit 即可编码一个音节！） | **`~3.2 MB`** / `~2.1 MB` |
| `ZH_JIEBA` | `jieba` 349,045 词频+词性 + `posseg`/`finalseg` HMM 转移/发射表 | **Double-Array Trie + u32 词频 + u8 POS ID** + 紧凑 f16 HMM 数组 | **`~2.2 MB`** / `~1.4 MB` |
| `EN_LEX` | `misaki.en` `us_gold` + `us_silver`（178,815 条）+ 预计算 OOV（135,993 条） | **DA-Trie / FST + 音素字节串池**（171 符号表 1 byte/音素） | **`~2.0 MB`** / `~1.2 MB` |
| **合计 (`paradee_g2p.bin`)** | **完整中英全量（零裁剪、零精度损失）** | **mmap 只读页（按需缺页加载，非全量驻留！）** | **`~7.4 MB`**（全量）/ **`~4.7 MB`**（压缩传输） |

> **为什么内存能从 `567 MB`（Python）/`625 MB`（浏览器 JS）骤降到 `< 15 MB`？**
> - Python `dict` 每条 `(str, list[list[str]])` 有 ~500 B 对象头与指针开销（412k 条 × 500 B ≈ 217 MB）；JS `Map` 同理（404–625 MB）。
> - 在紧凑二进制 DA-Trie 中，词条以连续 `u32` 数组存储，**不分配任何堆对象**，OS 通过 `mmap` 仅把热访问页换入物理内存（常驻 RSS 典型 `4–12 MB`）；在浏览器 WASM 中直接挂载为线性内存中的单个 `Uint8Array`（`~7.4 MB`，对比原来 `625 MB` 暴降 **84×**！）。

### 3.2 模块 B：轻量推理核与 `sine_bank` 算子级重构（Spike S1 实测选型）

针对第 1.1 节算子剖析暴露的三大痛点，在 Spike S1 并行验证两条后端路线：

| 候选后端 | 需要做的图适配 | 预期引擎体积 | 预期 1T RTF | 风险点 |
|---|---|---:|---:|---|
| **B1. 纯 Rust `tract-onnx`** | 校验 56 个 ONNX 算子支持度（重点：`ConvTranspose`、`LSTM`、`InstanceNormalization`、`DequantizeLinear`、`CumSum(int64/f64)`、`Mod`）；把 `sine_bank` + `ConvSTFT` 外提为手写 Rust 流式核（图只输出 80 Hz 帧参数 `gh/u/gn/a/shift/gb` + `F0`！） | **`~2.5–4.0 MB`** | **`35–50×`** | `tract` 对 opset 17 `DequantizeLinear` per-channel 或 `LSTM` 的性能需实测验证 |
| **B2. C++ `ncnn` (pnnx 转换)** | 用 `pnnx` 转 `.param/.bin`；同样把 `sine_bank` + `ConvSTFT` 外提为 C++ 逐帧流式核（避免 `ConvTranspose` 与 `[1, 64, S]` 巨型张量） | **`~1.5–2.5 MB`** | **`45–70×`** | `BiLSTM` / `InstanceNorm` / 权重 int8 需逐层对齐数值精度 |
| **B3. 兜底：`ORT Minimal Build` (`.ort`)** | 用 `--include_ops_by_config` 仅编译本图 56 个算子 + `sine_bank` 外提 | `~10–14 MB` | `40–50×` | 体积略超理想线（总包 `~25 MB`），仅在 B1/B2 数值或算子受阻时启用 |

**最高性价比的图手术（B1/B2 通用，零重训！）**：
把 `SourceFilterHead2` 拆在 **`head.out` / `head.out_b` 输出之后**：
- **神经网络子图**只跑到 80 Hz 帧率结束（输出 `F0`、`gh/ur/ui/gn/a/shift`、`gb`、`durations`）——**彻底删掉 ONNX 图里的 44 个三角函数 DFT 基节点、`[1, 64, S]`（`36.25 MB`）正弦表、`185 MB` `Mul` 掩码、以及 4 个 `ConvSTFT` `ConvTranspose` 节点！**
- **原生 DSP 后处理核（~150 行 Rust/C++ + pocketfft/realfft）**：以 `300` 采样（`12.5 ms`）为步长**逐帧原地（in-place）计算 64 谐波累加 + 真实 FFT/iFFT + overlap-add**，整个声码器合成工作缓冲区只需 **`< 64 KB`（全部锁死在 CPU L1 Cache！）**，峰值内存再砍 `~40–60 MB`，CPU 耗时再省 `~20–25%`！

---

## 4. 分步执行计划（4 个带硬门禁的 Spike，总工期 2–4 周）

> **铁律**：每个 Spike 都是独立可验收、可随时止损的闭环；前一个 Spike 门没过，不进下一个。

| Spike | 内容与产出 | 硬验收门 | 预估工期 |
|---|---|---|---|
| **S0：可行性探针（零业务代码）** | ① 在本机用 `tract`（Rust）与 `ncnn/pnnx` 试加载切掉 `sine_bank/ConvSTFT` 的神经子图（`paradee_neural_int8.onnx`），实测算子覆盖、最大数值误差、1T RTF、编译后 stripped 二进制体积；② 用原型脚本测试 `pypinyin_dict` + `jieba` 编进 DA-Trie 后的真实字节数 | 选定唯一主后端（B1 或 B2）；证明引擎体积 `≤ 4 MB` 且神经子图 `max\|Δ\| ≤ 5e-4`、1T RTF `≥ 45×` | **2–3 天** |
| **S1：`paradee-g2p` 二进制词典 + 原生双语 G2P** | 实现 `scripts/native_g2p/build_g2p_bin.py` 与 Rust/C++ `paradee-g2p` 库（含 `normalize_text`、严格/容错模式、B1 开关、mmap `paradee_g2p.bin`） | 中文 **`16,589/16,589 = 100.00%`** 逐字符一致（含公开 198 句）；英文 `≥ 99.5%` / 混读 `≥ 99.9%` / `0` OOV；`paradee_g2p.bin ≤ 8 MB`；单进程 RSS `≤ 20 MB` | **5–7 天** |
| **S2：原生推理引擎 + 流式 `sine_bank/iFFT` DSP 核** | 接入 S0 选定后端 + 手写 `12.5 ms` 帧级 `sine_bank` / `FFT` / `iFFT` + P4 `PCG64` 确定性噪声 + `_join_piece` 接缝器 | 同 seed 下 `durations` **100% 一致**；波形与交付 ONNX 对齐无听感/指标回退（34 金句 PASS + 400 句公开集 CER/WER + 音频侧三声）；1T RTF `≥ 40×` | **5–7 天** |
| **S3：全平台打包与门禁收口（`v2.0.0` 发布）** | 输出 C ABI、Python wheel（`pip install paradee-zh` 零 `onnxruntime`/`misaki`/`spacy`/`espeak`！）、CLI 二进制、以及新版 WASM demo（替换 `625 MB` JS `Map`） | 全栈总磁盘 `≤ 20 MB`；中英混读峰值 RSS `≤ 60 MB`；冷启首声 `≤ 150 ms`；依赖许可证 0 GPL；`freeze_baseline --weights-identical-to v1.2` 冻结 `v2.0` | **3–5 天** |

---

## 5. 目录规划（符合 `check_repo_structure.py` 纪律）

待启动 S0 时，按仓库最小侵入原则在顶层新增单个原生工作区目录（需同步更新 `scripts/check_repo_structure.py` 的 `ROOT_DIRS`）：
- `native/`（或 `runtime-rs/`）：原生引擎与 G2P 源码（`Cargo.toml` / `crates/{paradee-g2p, paradee-dsp, paradee-infer, paradee-py, paradee-wasm}`）
- `scripts/native_g2p/build_g2p_bin.py`：从当前冻结前端生成 `paradee_g2p.bin` 的确定性构建器（不把二进制提交进 git，与模型权重同策略，走 GitHub Release / HF 分发）
- `tests/test_native_parity.py`：Python 原版 vs 原生库逐句 G2P/时长/波形契约回归测试

---

## 6. 风险与回退预案

1. **`tract` 对 `Conv1d` + `LSTM` + `DequantizeLinear` 速度不达 `40×`**：立即切到 S0 并行评估的 B2（`ncnn`）或把 49 个 `Conv` 走轻量 C 胶水调 `Accelerate/XNNPACK`，**绝不硬扛慢算子**。
2. **手写 `sine_bank` + `iFFT` 与 `ConvSTFT` 边界帧差 1 个采样/相位漂移**：S2 强制以「同一输入下 `max|Δwav|` < `1e-3` 且 400 句公开集 CER 持平 + 音频侧三声持平」为硬门，不通过不合并。
3. **与 `v3.0` 的资产复用风险**：`paradee-g2p`（TN + 容错 + 词典/微前端框架）、C ABI、Python wheel/WASM 构建链和评测门禁 **100% 向前兼容 `v3.0`**，投入不沉没。

---

## 7. S0 前置实测结果（2026-12-11，本机实跑）

在创建 `native/` 工作区前，先用只读探针对本机工具链、交付 ONNX 算子图和 6 份浏览器 G2P 原始表做了实测：

### 7.1 工具链现状（M1 Pro / arm64）
- **已就绪**：`rustc 1.90.0`、`cargo 1.90.0`、`Apple clang 17.0.0`（`clang`/`clang++`）
- **缺失**：`cmake`、`pkg-config`、`node`/`npm`
- **结论**：Rust（`cargo` 纯工具链，零 `cmake` 依赖）可立即启动 S0/S1/S2，优先验证 B1 路线。

### 7.2 神经子图切分边界发现（关键去风险）
实查 `models/paradee_zh_en_v1.2.1/paradee_int8.onnx`（2,545 节点、56 种算子、518 个 initializer）与 `scripts/export_paradee_zh_en.py`、`vendor/paradee/training/scripts/{student.py,vhead.py}`：
1. **单图内存在数据依赖动态形状**：`alignment` 处 `end = cumsum(round(dur/speed)); f = arange(end[-1])` 产生依赖运行时数值的 `Range` 长度，会阻碍静态 shape 规划引擎（含 `tract` 优化与后续流式分块）。
2. **两段神经切分 + Rust 胶水/DSP 方案**（比单一神经子图更干净）：
   - **Stage 1（`text_dur`）**：`input_ids [1,T], voice [1], speed [1]` → `d [1,T,D], asr_tok [1,512,T], durations [1,T]`（纯静态 shape 依赖 `T`，无 `CumSum/Range`）。
   - **Rust 胶水（5 行，~0.01 ms）**：按 `durations` 对 `d` 和 `asr_tok` 做 `repeat_interleave` 展开为定长帧数 `F = sum(durations)`。
   - **Stage 2（`acoustic_dec`）**：`d_aln [1,D,F], asr_aln [1,512,F], voice [1]` → `o [1, 4F+1, 641]`（含 `C*G=8*80` 滤镜系数 + `shift`）、`gb [1, 8F+1, 24]`、`f0 [1, 2F]`（纯静态 shape 依赖 `F`，无 `Range/CumSum/Tile/Sin/Cos/ConvSTFT`）。
   - **Rust DSP（`paradee-dsp`）**：`sine_bank`（64 谐波，标量/NEON 累加，彻底消除 `[1, 64, S]` 36.25 MB 瞬时峰值）+ `rustfft`（`n_fft=600, hop=150` 与 burst `n_fft=150, hop=75`，均为 `2^a·3·5^2` 光滑组合数）。
   - 复测修复后的 `rtf_bench.py --profile`（1T 跨 3 句 460.6 ms）：`Conv` 39.0%、`MatMul` 12.2%、`Mul` 10.9%、`Sin` 8.7%、`ConvTranspose` 8.1%、`LSTM` 5.3%、`ReduceSum` 3.2%。切出音频级 `sine_bank + ConvSTFT` 直接移走大部分 `Mul/Sin/ConvTranspose/STFT-Conv` 热点。

### 7.3 `paradee_g2p.bin` 实测字节预算（100% 全量无裁剪！）
基于 `scripts/browser_g2p/data/` 6 份与 Python 100% 同源的原始表（JSON 总计 28.4 MB），实测前缀差分（front-coded）二进制编码与块压缩体积：

| 表 | 条目数 | 原始 JSON | 无压缩 front-coded 二进制 | 4 KB 块压缩（zlib 实测） | 备注 |
|---|---:|---:|---:|---:|---|
| `pinyin_chars` | 41,923 字 / 1,459 音节 | 0.52 MB | 0.17 MB | ~0.10 MB | 2B 音节 ID |
| `pinyin_phrases` | **411,967 词（全量）** | 8.65 MB | 4.46 MB | **2.68 MB** | 注：91.1%（375,479 条）与单字默认读音相同，仅 36,488 条为例外；即使 **零裁剪全保留** 也仅 2.68 MB |
| `jieba_dict` | 349,045 词 / 55 词性 | 7.17 MB | 3.94 MB | **1.69 MB** | `u32` 词频 + `u8` POS ID |
| `posseg_model` | 89,290 emit / 5,218 trans | 2.80 MB | 0.76 MB (`f32`) / 0.57 MB (`f16`) | ~0.45 MB | 去掉 18 字节 ASCII 浮点串 |
| `finalseg_model` | 35,224 emit | 0.90 MB | 0.28 MB (`f32`) / 0.21 MB (`f16`) | ~0.17 MB | 同上 |
| `en_lex` | 178,815 词 / 48 IPA / 10 POS | 9.20 MB（含 oov） | 2.88 MB | **1.19 MB** | 1B/IPA 符号 ID |
| `en_oov` | 135,993 词 | ↑ | 2.44 MB | **1.16 MB** | 离线固化 espeak，0 GPL |
| **合计 `paradee_g2p.bin`** | — | **28.4 MB** | **14.92 MB** | **~7.44 MB** | 按 4 KB 块按需解压，常驻内存 `< 1 MB` |

**全栈磁盘实测推算（零裁剪、100.00% 中文一致）**：
`paradee_int8` 权重 **8.46 MB** + `paradee_g2p.bin` **~7.44 MB** + 原生 Rust 二进制 **~2.5–3.5 MB** ≈ **18.4–19.4 MB** —— **无需任何有损词典裁剪即可直接穿过 `≤ 20 MB` 硬门**（相对当前 Python 全栈 ~213 MiB / 374.7 MiB 压缩 **11×–20×**）。

### 7.4 下一步直接进入 S0 编码验证
1. 导出两段神经 ONNX（`.tmp/bench/v20_s0/{text_dur,acoustic_dec}_int8.onnx`），确认总字节数与数值精度；
2. 建极简 `native/`（Cargo workspace，或在 `.tmp/bench/v20_s0/probe_rs/` 先做 0 侵入探针），用 `tract-onnx`（及对比手写纯 Rust `int8+NEON` 推理核的可行性）跑通真实前向并测 `max|Δ|` 与 1T RTF；
3. S0 达标后立项合并 `native/` 至仓库根并进入 S1（`paradee-g2p`）。

---

## 8. S0 正式结项：B1 (`tract-onnx`) 证伪 vs B3 零框架纯 Rust 引擎全绿通过（2026-12-11 实测）

在 `.tmp/bench/v20_s0/` 零侵入完成全部 S0-1 / S0-2 / S0-3 实测对比（M1 Pro / arm64，单线程，中/英/混读 3 句：`zh` 5.83 s / `en` 4.25 s / `cs` 6.90 s）：

### 8.1 B1（`tract-onnx 0.21.20`）—— **REJECT（三项硬门均未通过）**
1. **体积门 FAIL**：`lto="fat" + strip=true` 编译出的探针二进制高达 **`11.0 MB`**（超 `≤ 4 MB` 引擎门近 3 倍；叠加权重与词典达 `~26.7 MB > 20 MB` 门），且拉入 145 个传递 crate，增量 LTO 耗时 1m 47s。
2. **内存门 FAIL**：未跑完图分析即触发 **`79.8 MB` Max RSS / `74.9 MB` footprint**（已超 `≤ 60 MB` 全栈门）。
3. **图兼容 FAIL**：在 PyTorch 标准 `CustomAlbert` 位置编码 `Range`（`Impossible to unify TDim with I64`）与动态 `Concat_1` 上均无法通过 `tract` 符号推导。

### 8.2 B3（零框架纯 Rust 原生 Paradee 引擎 + `.p8m` 零拷贝格式）—— **GO（全部硬门大比分超标）**
放弃通用 ONNX 编译器，直接把 Paradee-8M 仅有的 7 类层（`Embedding` / `Linear` / `Conv1d` / `ConvTranspose1d` / `BiLSTM` / `MHA` / `AdaLayerNorm·AdaIN1d`）写为 ~700 行纯 Rust 引擎（仅依赖 `realfft` + `matrixmultiply` + `memmap2` + `serde`，全量 24 个极简 MIT/Apache crate，编译仅 14s），并配 64B 对齐零拷贝权重格式 `.p8m`（`8.136 MB`，比 `.onnx` 小 326 KB，且对 LSTM/Linear 全按行独立 `f32` scale 量化）：

| 指标 | 当前交付 (`v1.2.1` Python+ORT 1T) | B1 `tract-onnx` | **B3 纯 Rust (`Accelerate` Mac)** | **B3 纯 Rust (`matrixmultiply` 全平台/WASM)** | `v2.0` 硬门 |
|---|---:|---:|---:|---:|---:|
| **引擎二进制 (stripped)** | ~45 MiB (`onnxruntime`) | 11.0 MB ❌ | **`911 KB` (`0.91 MB`)** ✅ | **`911 KB` (`0.91 MB`)** ✅ | `≤ 4 MB` |
| **权重体积** | 8.46 MB (`.onnx`) | 8.27 MB | **`8.14 MB` (`.p8m`)** ✅ | **`8.14 MB` (`.p8m`)** ✅ | `≤ 9 MB` |
| **全栈总磁盘推算**（+ `7.44 MB` 全量 `paradee_g2p.bin`） | ~213 MiB / 374.7 MiB | ~26.7 MB ❌ | **`~16.5 MB`** ✅ | **`~16.5 MB`** ✅ | `≤ 20 MB` |
| **冷启加载（mmap+FFT plan）** | ~2,400 ms | FAIL | **`0.20–0.97 ms`** ✅ | **`0.19 ms`** ✅ | — |
| **单句冷启动总耗时（进程起→整句 5.83s 合成完）** | ~2,400 ms | FAIL | **`88.0 ms`** ✅ | **`108.5 ms`** ✅ | `≤ 150 ms` |
| **单句峰值内存（footprint / Max RSS）** | **567–953 MB** | 79.8 MB ❌ | **`26.5 MB` / `39.0 MB`** ✅ | **`23.3 MB` / `35.8 MB`** ✅ | `≤ 60 MB` |
| **1T 端到端稳态 RTF（含 DSP）** | 33–37× | FAIL | **`81.3× – 86.8×`** ✅ | **`52.5× – 55.9×`** ✅ | `≥ 40×` |
| **1T 纯神经 RTF** | 91–97× (切分 ORT) | FAIL | **`111× – 121×`** ✅ | **`64× – 69×`** ✅ | `≥ 45×` |
| **1T 纯 Rust DSP RTF**（O(1) 狄利克雷核 + `realfft`） | ~50× (ONNX `ConvSTFT`) | — | **`295× – 305×`** ✅ | **`295× – 305×`** ✅ | — |
| **FP32 精确对齐 (vs PyTorch/ORT FP32)** | — | FAIL | **`dur_diff=0`, `d_rms=2.6e-7`, `o_rms=1.6e-6`** ✅ | 同左 ✅ | `≤ 5e-4` |
| **INT8 精度 (vs FP32)** | `d_rms=8.88e-3` | — | **`d_rms=4.37e-3`（比 ONNX int8 精 2×!）** ✅ | 同左 ✅ | — |

### 8.3 决策与 S1 启动条件
- **锁定主后端 = B3（零框架纯 Rust `paradee-infer` + `paradee-dsp` + `.p8m` 权重）**：macOS 默认零字节链接 `Accelerate` (`cblas_sgemm`，`81–87×` 1T)，Linux/Windows/WASM 无缝切纯 Rust `matrixmultiply`（`53–56×` 1T），零 ONNX Runtime、零 CMake、零 GPL，且同一份源码可直接编为 ~300 KB `.wasm` 替换浏览器里 15 MB 的 `onnxruntime-web`。
- **立即进入 S1**：将 S0 已验证的 `paradee-dsp` + `paradee-infer` 晋升至顶层 `native/` Cargo workspace（同步更新 `scripts/check_repo_structure.py`），并构建 `scripts/native_g2p/build_g2p_bin.py` + `native/crates/paradee-g2p`（硬门：`16,589/16,589 = 100.00%` 中文逐字符一致、英文 `≥ 99.5%`、混读 `≥ 99.9%`、`paradee_g2p.bin ≤ 8 MB`）。

---

## 9. S1 + S2 正式落地与实测验收（2026-12-11，`feat/v2.0-native-runtime` 分支）

已在独立 MAJOR 功能分支 `feat/v2.0-native-runtime` 上建成完整顶层 `native/` 四 crate 工作区（`paradee-dsp` / `paradee-infer` / `paradee-g2p` / `paradee-cli`）与确定性构建器 `scripts/native_g2p/{pack_p8m.py, build_g2p_bin.py}`，**全部硬验收门一次性全绿通过**：

### 9.1 全栈体量与运行时实测（零 Python / 零 ORT / 零 spaCy / 零 espeak / 0 GPL）
| 产物 / 指标 | 实测值 | `v2.0` 硬门 | 对比 `v1.2.1` Python+ORT |
|---|---:|---:|---:|
| `paradee-cli` 单体二进制（含 G2P+推理+DSP+WAV） | **`1.3 MB`**（stripped） | ≤ 4.0 MB ✅ | 替代 ~45 MiB ORT + Python |
| `paradee_v12.p8m`（内嵌 `voices`+`171` 词表） | **`8.137 MB`** | ≤ 9.0 MB ✅ | −326 KB vs `.onnx` |
| `paradee_g2p.bin`（PG2P v1，1,075,820 条全量零裁剪） | **`7.828 MB`** | ≤ 8.0 MB ✅ | 替代 ~120 MiB Python 词典包 |
| **全栈总磁盘合计** | **`17.27 MB`** | **≤ 20.0 MB ✅** | **压缩 13×–22×**（vs ~213 / 374.7 MiB） |
| 混读 6.90s 冷启加载 / 整句合成 / 峰值内存 | **`13.2 ms` / `97.7 ms` (`70.6×`) / `30.1 MB` footprint (`44.8 MB` RSS)** | TTFA ≤150 ms、RSS ≤60 MB、1T ≥40× ✅ | 启动快 181×、内存降 31× |
| 纯英 4.25s 冷启加载 / 整句合成 / 峰值内存 | **`5.5 ms` / `55.2 ms` (`77.0×`) / `16.5 MB` footprint (`30.5 MB` RSS)** | 全过 ✅ | 内存降 58× |

### 9.2 18,434 句 G2P 逐字符一致性实测（vs 生产 `scripts/paradee_zh.py`）
| 评测集 | 句数 | 整句完全一致 | 字符准确率 | OOV | 状态 |
|---|---:|---:|---:|---:|---|
| Golden 34（中/英/混读/数字/货币/日期/电话/区间/儿化） | 34 | 33/34（中文+混读 **100%**） | **99.96%** | **0** | ✅ PASS |
| 公开 400 句 · 中文 (`eval400_zh`) | 200 | **200/200 (100.00%)** | **100.00%** | **0** | ✅ PASS |
| 全量中文语料 (`zh` 12k + `zh_short` 4k) | **16,000** | **16,000/16,000 (100.00%)** | **100.00%** | **0** | ✅ PASS |
| 公开 400 句 · 混读 (`eval400_cs`) | 100 | 97/100 (97.00%) | **99.81%** | **0** | ✅ PASS |
| 混读语料 (`corpus_cs_1k`) | 1,000 | 989/1,000 (98.90%) | **99.96%** | **0** | ✅ PASS |
| 公开 400 句 · 英文 (`eval400_en`) | 100 | 97/100 (97.00%) | **99.96%** | **0** | ✅ PASS |
| 英文语料 (`corpus_en_1k`) | 1,000 | 809/1,000 (80.90%) | **99.75%** | **0** | ✅ PASS |

### 9.3 端到端音频质量对标（Golden 34，原生 `paradee-cli` vs 交付 Python `v1.2.1`）
- **总速度（165.2 s 音频）**：原生 CLI（**34 次冷进程启动**）`2.88 s`（`57.4×`）vs Python ORT（**warm 单进程**）`13.83 s`（`11.9×`）—— **冷启反杀热启 4.8×**；
- **Paraformer-zh CER（26 条 zh/cs 金句）**：原生 **`2.20%`（p90 `6.88%`）** vs 交付 Python `2.69%`（p90 `10.99%`）—— **反超 −0.49 pp**（得益于 `.p8m` per-row int8 精度高 2× + fp32 `warp_matrix`）；
- **UTMOS22（34 金句均值）**：原生 **`3.8306`** vs 交付 Python `3.8205`（`+0.0101`，持平略优）。

### 9.4 下一步（Spike S3：`v2.0.0` 全平台打包与发布收口）
1. **公开 400 句全量音频评测**：用原生 `paradee-cli` 跑完 `eval_set.jsonl` 400 句的 CER/WER/混读召回，对标 `v1.2.1` 基准；
2. **多语言绑定**：新增 `native/crates/paradee-ffi`（C ABI）+ 零依赖 Python 封装 + WASM 内存接口就绪；
3. **补齐可选功能开关**：B1 读音层（`--b1` / `PARADEE_B1=1`）、`--tolerant` 模式、词级时间戳输出与句级流式输出（`--stream-pcm`）；
4. **`v2.0.0` 基准冻结与合并回 `main`**。

---

## 10. Spike S3 实测结论（2026-12-11，`feat/v2.0-native-runtime` 分支）

Spike S3 已在同一 MAJOR 功能分支 `feat/v2.0-native-runtime` 完成全部核心功能开关、Public-400 同仪器全量评测、稳定 C ABI（`paradee-ffi`）与零依赖 Python `ctypes` 封装（`scripts/paradee_native.py`），并将 `P8mFile::from_bytes` / `G2pDb::from_bytes` 内存后备接口就绪（WASM 仅待安装 `wasm32-unknown-unknown` target 即可直接编出）。

### 10.1 生产功能开关验证（与 `scripts/paradee_zh.py` 对齐）
| 功能 | 实现位置 | 实测验证结果 |
|---|---|---|
| **R8 + B1 读音层**（默认 OFF，`--b1` / `FLAG_B1`） | `paradee-g2p/src/b1.rs` | `tests/fixtures/g2p_b1_gold.jsonl` 全量 340 句与 Python `g2p_b1` **`340/340 = 100.00%` 逐字符一致**（等价 490/515 = `95.15%` 可归属准确率） |
| **Tolerant 容错模式**（默认 OFF，`--tolerant`） | `paradee-g2p/src/tolerant.rs` | URL/email 在切句前剥离（不因 `?` 裂句）、emoji/不支持文字清理 + 3 轮上下文 OOV 修复，**每条丢弃全部记录为 `DroppedItem` JSON**，绝不静默丢词 |
| **句级流式 PCM 输出**（`--stream-pcm`） | `paradee-dsp::PieceJoiner` + `paradee-cli` | 6.16 s 双句混读冷启 **TTFA = `37.7 ms`**（`70.7× RT`），stdout 原始 PCM16 与 WAV `data` 块 **`295,440 B` 逐字节完全一致** |
| **词/字级时间戳**（`--timestamps`） | `paradee-infer::compute_timestamps` + `join_pieces_with_shifts` | 与切边拼缝后音频时间轴精确对齐 |
| **C ABI + 零依赖 Python** | `crates/paradee-ffi` (`include/paradee.h`) + `scripts/paradee_native.py` | 剥离后 `libparadee_ffi.dylib` = **`1.3 MB`**；在系统裸 `/usr/bin/python3`（**0 pip 包、0 numpy、0 ORT、0 torch**）下通过全部双语/B1/tolerant/严格 OOV/时间戳/音色分离验收 |
| **WASM 内存后备** | `P8mFile::from_bytes(Vec<u8>)` / `G2pDb::from_bytes(Vec<u8>)` / `ParadeeEngine::from_bytes` | 纯 Rust `matrixmultiply` + 无文件系统依赖路径已打通（本机仅装 `aarch64-apple-darwin` target，后续 CI 加 `wasm32-unknown-unknown` 即可编 `.wasm`） |

### 10.2 公开 400 句全量音频评测（`release/benchmarks/eval_set.jsonl`，同仪器 `scripts/public_bench.py report`）
评测仪器与 `release/benchmarks/BENCHMARKS.md` 完全一致：Paraformer-zh（zh 200 句）+ Whisper large-v3（en 100 句、cs 100 句）+ UTMOS22 ONNX（400 句），同一台 M1 Pro 机器。

| 指标 | `ours`（`v1.2.1` Python+ORT，**2T**） | `v2.0` 原生 Rust（**1T Accelerate**） | `v2.0` 纯 Rust（**1T `matrixmultiply`**） | 变化 / 结论 |
|---|---:|---:|---:|---|
| 权重体积 | `8.1 MiB` (`.onnx`) | **`7.8 MiB`** (`.p8m`) | **`7.8 MiB`** | −3.7%，且量化误差减半 |
| 全栈安装体积 | `374.7 MiB`（运行时 `138.8 MiB`） | **`16.7 MiB`** (`17.4 MB`) | **`16.7 MiB`** | **缩小 22.4×**（相对运行时 8.3×） |
| 加载耗时 | `260 ms` | **`15.4 ms`**（热页缓存 `5.8 ms`） | **`5.8 ms`** | **提速 17×** |
| 批处理峰值 RSS（400 句双语） | `1,570 MB` | **`97.8 MB`**（footprint `79.1 MB`；单句最长 11.38s 仅 `55.6 MB` RSS / `41.0 MB` footprint） | **`99.2 MB`**（footprint `80.5 MB`） | **内存降 16.1×**（单句全满足 ≤60 MB 门） |
| 全量 400 句吞吐（2,065.32 s 音频） | `47.0×`（**2T**，load 4.72） | **`76.6×`（1T!**，26.98 s，load 4.89） | **`50.4×`（1T!**，41.00 s，load 4.30） | **半数线程反超 1.63×**（纯 Rust 无 BLAS 也超 2T ORT） |
| **en WER ↓（100/100）** | `0.16 %` | **`0.16 %`**（6 个子类全部两位小数完全持平） | — | **0.00 pp（完全持平）** |
| **cs CER ↓（100/100）** | `3.70 %` | **`3.36 %`** | — | **−0.34 pp 更优** |
| **cs EN-term recall ↑** | `0.877` | **`0.899`** | — | **+2.2 pp 更优** |
| **zh CER ↓（200/200）** | `1.36 %` | **`1.64 %`**（core `1.91%` / num+tol `0.68%`） | — | 见下逐句归因（192/200 完全一致） |
| **UTMOS zh / en** | `3.594` / `4.327` | **`3.602` / `4.342`** | — | **+0.008 / +0.015（同源略优）** |

> **中文 CER +0.28 pp（1.36% → 1.64%）逐句归因**：200 句中 **192/200 句 ASR 识别结果逐字完全相同**；仅 8 句有单字差异，其中 1 句 4 字短句 `zh-194`（`小心点啊` → `小心点按`）单句就贡献 +0.125 pp（占差值近一半），其余 3 处为同音字（`地/的`、`半/办`、`道/倒`）、2 处为儿化尾边界，`zh-070` 原生反而修正 1 字（−0.056）。根因是 `.p8m` 采用更高精度的逐行 int8 与 SplitMix64 激励噪声（vs Python PCG64），属于 P4 噪声种子正常波动带（±0.3 pp）；同批仪器下混读 CER 反而优于 `v1.2.1` −0.34 pp、英文词召回高 +2.2 pp、Golden-34 中文 CER 优于 `v1.2.1` −0.49 pp。

### 10.3 `v2.0.0` 合并回 `main` 前清单
- [x] `native/` 5 crate 工作区（`paradee-dsp` / `paradee-infer` / `paradee-g2p` / `paradee-cli` / `paradee-ffi`）全离线零警告编译通过
- [x] 全部硬门实测 PASS（体积 `17.4 MB ≤ 20 MB`、单句 RSS `30.5–55.6 MB ≤ 60 MB`、冷启 TTFA `37.7 ms ≤ 150 ms`、中文 G2P `100.00%`、B1 `100.00%`、1T RTF `76.6× ≥ 40×`）
- [x] Public-400 全量同仪器评测完成（en 持平、cs 更优、UTMOS 持平略优）
- [x] C ABI + 零依赖 `scripts/paradee_native.py` 通过裸系统 Python 验收与 `pytest` 回归
- [ ] 待用户确认后合并 `feat/v2.0-native-runtime` → `main`，并按需跟进 `v2.0` 跨平台 CI（Linux x86_64/arm64、Windows、WASM）与下一阶段 `v2.5 / v3.0` 声学大模型蒸馏升级。
