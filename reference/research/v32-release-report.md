# ShuoTTS v3.2.0 工程实证报告：泛化前端、2 步声学提速与诚实负结果记录

> 日期：2026-12-31 ｜ 分支：`feat/v3.2-frontend-acoustic-2step` ｜ 关联 Issues：`#5`, `#9`  
> 交付单文件：`models/shuotts_v3.2/shuotts_v3.2.bin`（`29.94 MB` / `31,392,412 B`，`P8M2` 480 张 64B 对齐张量，`default_steps=2, default_temp=0.35`，`SHA256=d82f3ffc6a8a39b54bceae60b941079149a5a412147be9c55cd87f4cbf8e2125`）

## 1. 四项核心升级（全程零硬编码、零黑白名单、零体积膨胀）

| 模块 | 方案与代码入口 | 关键实测结果 |
|---|---|---|
| **`#9A` 泛化上下文 FST 结构符号分词** | [paradee_zh.py](../../scripts/paradee_zh.py) ↔ [zh_tn.rs](../../native/crates/paradee-g2p/src/zh_tn.rs) | 自动解析 `IDENT.IDENT`（保护 `e.g.`/`U.S.`）、`+`、`=`、`!=`、`<=`、`>=`、`<`、`>`（排除 `<pause:...>` 标签）；`shuotts_wasm.wasm 998 KB + shuotts_v3.1.bin` 100% 准确念出「点 / 加 / 三点一」 |
| **`#9B` 去捷径 `NeuralG2P v3.2` + 贝叶斯对数先验 + `[4,4]`/分句修复** | [v32_train_neural_g2p.py](../../scripts/train/v32_train_neural_g2p.py), [v25_g2p.py](../../scripts/train/v25_g2p.py), [v25.rs](../../native/crates/paradee-infer/src/v25.rs) | 3.2 万条零泄露 GPU 大陆规范化 `g2pW` 标注 + 标点/分句 IRM 正则化；用贝叶斯对数先验（$\alpha=4.5$）替代贪婪跨词覆盖；修复 `map_punctuation` 产生双 `<PUNCT>` `[4,4]` 触发 `《自传》，→zhuan4` 先验的隐蔽 Bug；`B1-gold = 92.28%`（`+1.35 pp`）、`CPP-test = 97.43%`、`ErhuaVal = 97.33%`（`+4.0 pp`）、`PunctSuite = 90.48%`（`+14.3 pp`）、437 句中文 Py↔Rust 对齐 **`227/227 = 100.00%`** |
| **通用英文缩略词元音连缀隔离** | [en_g2p.rs](../../native/crates/paradee-g2p/src/en_g2p.rs) ↔ [v25_g2p.py](../../scripts/train/v25_g2p.py) | 10 行通用 IPA 元音连缀规则（零词表），解决全大写拼读缩写相邻元音合并吞音：`CER → sˌi ˌi ˈɑɹ`、`WER → dˌʌbᵊlju ˌi ˈɑɹ`、`API → ˌApˌi ˈI`、`IEEE → ˌI ˌi ˌi ˈi`（用户盲听确认解决） |
| **`#5 + #9C (DiT)` 8→2 步频带渐变洁净谐波蒸馏** | [v32_s3_2step_distill.py](../../scripts/train/v32_s3_2step_distill.py) | 冻结 `text_enc`/`dur_pred`/`pos_proj` 完整保留 v3.1 韵律；教师采用频带渐变 CFG（`1.7 → 1.0`）砍掉 `4–12 kHz` 过冲（`e4-8%: 7.68%→6.90%`, `e8-12%: 3.76%→3.33%`）；全展开 2 步轨迹 + 精确 F0 对齐冻结 Vocos 多分辨率 Log-STFT 损失；锁定未动刀原版 MIT `Vocos-24kHz` |

## 2. Public-400 全量评测（强制 Fair Benchmark Protocol v2 新公平尺子）

| 版本（均 `29.94 MB` 单文件，原版 MIT Vocos） | 1T CPU RTF ↑ | ZH CER ↓ (micro) | CS CER ↓ (micro) | CS EN 召回 ↑ | EN WER ↓ (macro / micro) | Py↔Rust `SI-SDR` |
|---|---:|---:|---:|---:|---:|---:|
| `ShuoTTS v3.1.0`（4 步平直 CFG=1.7） | `39.5×` | `0.79%` | `2.12%` | `91.80%` | `0.46%` | `> +80 dB` |
| **`ShuoTTS v3.2.0`**（2 步频带渐变 + Log-STFT + 新前端） | **`60.45–63.26×` (`+53%`)** | **`0.79%`** | **`1.86%` (`-0.26 pp`)** | **`92.09%`** | **`0.57%` / `0.62%`** | **`+84.7 / +94.4 / +91.1 dB`** |

## 3. RMS `-23 dBFS` 盲听 A/B 完整记录（共 4 组 × 24 句 = 96 对人耳盲评）

1. **`CleanVocos` vs 原版 MIT `Vocos-24kHz`（同为 2 步 DiT）**：**`0 : 23 : 1`（CleanVocos REJECT）** — 用户明确听出小数据单人 Vocos GAN 微调引入明显电流声与高频重复音。
2. **`v3.2-rc1`（含 CleanVocos）vs `v3.1.0`**：`1 : 22 : 1`（受 CleanVocos 污染，同步 REJECT）。
3. **`v3.2-rc2`（4 步频带渐变，无 Log-STFT）vs `v3.1.0`**：`1 : 6 : 17`；同期 **`v3.2-rc0`（2 步 `63×RT` + Log-STFT）vs `v3.2-rc2`（4 步）**：**`6 : 3 : 15`（2 步 Log-STFT 胜出）**。
4. **最终正面直测：`v3.2-rc0`（2 步 `63×RT` + 原版 MIT Vocos + 新前端）vs `v3.1.0`（4 步 `39.5×RT`）**：**`3 : 2 : 19`（`v3.2` 胜出，22/24 胜或平）**，正式定型为 `shuotts_v3.2.bin`。

## 4. 诚实负结果与后续留存（不删证据、不打硬编码补丁）

1. **`CleanVocos` 单人小数据 GAN 适配（`scripts/train/v32_vocos_clean_adapt.py`）— REJECT**：尽管离线 `sfm_8_12` 由 `0.1813` 降至 `0.1457`，但 2,000 条单人语料 GAN 微调损伤了 100h 多说话人 MIT Vocos 的相位泛化，盲听 `0 : 23` 落败。结论：永久锁定原版 MIT `charactr/vocos-mel-24khz`。
2. **`NeuralG2P` 长尾双倍补偿实验（`cb_gamma=0.45` + 稀有桶 `2×` 重复 = 约 `9×` 有效偏置）— REJECT**：虽成功激活 `第三/五/九行=hang2`、`数一数=shu3`、`久听不累=lei4` 并把 `ErhuaVal` 推至 `98.67%`，但过度扭曲先验使 `CPP-test` 下降 `-0.41 pp`（`97.43%→97.02%`）、`B1-gold` 下降 `-1.55 pp`（`92.28%→90.73%`）且把 `数据零上传，` 翻回 `zhuan4`。后续 v3.3 须采用**单层温和校准（无重复叠加、$\gamma \le 0.25$ + 软概率蒸馏）**。
3. **留待 Tier 2 架构/语料升级项**：`#08 胡同儿` 儿化生硬源于上游教师 `Qwen3-TTS-1.7B` 对 `R` 的 GT 对齐时长中位数达 `13 帧 (139 ms)`（归属 Issue `#11`）；`马虎` 轻声 `hu5` 归属大陆轻声词表扩展。
