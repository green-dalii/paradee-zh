# `v3.3.0` 真·块级流式（`TTFA ≤ 80 ms`）与 OpenAI 兼容 `shuotts serve` 实测报告

> 归档日期：2027-01-02 ｜ 对应追踪：GitHub Issue `#6`（真·块级流式）、Issue `#14`（OpenAI 兼容服务与分发）
> 核心实现：`native/crates/paradee-infer/src/v25.rs`（`StreamConfig` / `synth_sentence_stream`）、`native/crates/paradee-cli/src/serve.rs`、`tests/test_streaming_serve.py`

---

## 1. 架构设计（零重训、零额外依赖、100% 保留全句韵律）

- **避免硬切短句破坏韵律**：完整分句一次性通过 `NeuralG2P → Dual-Stream TextEncoder → Global RoPE DurationPredictor`（耗时仅 `2–4 ms`），保留 100% 句级语调、多音字上下文与中文三声连读变调。
- **声学帧级重叠滑窗 + 相位锁定 OLA**：
  - 将 Mel 帧轴 `[0, T)` 切分为首块 `48` 帧（`0.51 s`）+ 后续 `64` 帧（`0.68 s`），吸收 `<24` 帧尾块避免碎尾；
  - 每块带 `left_ctx = 20` 帧 + `right_ctx = 20` 帧上下文（`~426 ms`，完整覆盖 MIT `Vocos-24kHz` 有效感受野与 U-Net 4× 下采样），并切片同一份全局帧索引确定性初始噪声 `x0[:, w_start..w_end]`；
  - 相邻块在 `8` 帧（`2,048` 样本 = `85.3 ms`）重叠区做等功率余弦窗（Hann）交叉淡化，输出总采样点与非流式严格逐样本相等（`len == (T - 1) * 256`）。
- **零外部 Crate 依赖 HTTP/1.1 服务（`shuotts serve`）**：基于 `std::net::TcpListener` 原生实现 `GET /health`、`GET /v1/models` 与 OpenAI 兼容 `POST /v1/audio/speech`（支持 `Transfer-Encoding: chunked` 实时 PCM16/WAV 流、CORS 预检与 `alloy`/`nova`/`zh`/`en` 语种自动路由）。

---

## 2. 定量验收结果（Apple M1 Pro 单核，复用 `shuotts_v3.2.bin`，0 权重重训）

| 指标 | 非流式基线（`v32_native`） | **块级流式（`v32_stream`）** | 验收结论 |
|---|---:|---:|---|
| **本地推理首包延迟 TTFA（`n=100` `Seed-TTS-Eval`）** | ~82 ms（整句完） | **p50 = `27.6 ms` · p95 = `29.3 ms`** | **PASS**（远优于 `≤ 80 ms` 门禁） |
| **HTTP `POST /v1/audio/speech` 端到端首包 TTFA（`n=10`）** | — | **p50 = `34.2 ms` · p95 = `38.1 ms`** | **PASS**（含 TCP + JSON + chunked 首包） |
| **持续流式吞吐（1T CPU，`510.6 s` 音频）** | `62.1× RT` | **`25.75× RT`**（19.83 s / 510.6 s） | **PASS**（远超实时播放需求） |
| **中文 `DNSMOS P.835 OVRL`（`n=50`）** | `3.4878` | **`3.4789`**（`Δ = -0.0089`） | **PASS**（听感无损） |
| **英文 `DNSMOS P.835 OVRL`（`n=50`）** | `3.3861` | **`3.3850`**（`Δ = -0.0011`） | **PASS**（听感无损） |
| **中文 `Paraformer-zh CER`（`n=50`, 1,018 字）** | `0.69%` (7/1,018) | **`0.98%` (10/1,018)** | **PASS**（仅 2 句同音/ASR 歧义，0 漏字断字） |
| **接缝连续性（`max \|Δy\|` 流式/整句比值，`n=100`）** | `1.000` | **中位 `1.037` · p95 `1.201` · max `1.332`** | **PASS**（0 咔哒声 / 0 爆音） |

---

## 3. 复现与启动命令

```bash
# 启动 OpenAI 兼容流式 HTTP 服务
shuotts serve --model models/shuotts_v3.2/shuotts_v3.2.bin --host 127.0.0.1 --port 8080

# 验证实时流式 PCM（34 ms 首包）
curl -N http://127.0.0.1:8080/v1/audio/speech \
  -H "Content-Type: application/json" \
  -d '{"model":"shuotts-v3","input":"欢迎使用 ShuoTTS 实时流式语音合成。","voice":"alloy","response_format":"pcm","stream":true}' \
  > out.pcm

# 运行自动化集成测试
pytest tests/test_streaming_serve.py -v
```
