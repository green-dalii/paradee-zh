# sherpa-onnx 对本项目的利用价值判决 + ONNX 上游核实

日期 2026-11-25。任务边界：只调研不改代码。只新建本文件；不改 `sherpa-onnx-feasibility.md`；不 `git add`，不 commit。

## 结论表

| 问题 | 结论 | 证据 |
|---|---|---|
| "ONNX 源码被微软下架" | **半对**。ONNX 标准本体（`onnx/onnx`）正常；被下架的是 **ONNX Runtime 的 GitHub 源码仓库**（`microsoft/onnxruntime`），2026-11-17/18 起 404，无重定向。PyPI 包正常发版。 | [issue #8842](https://github.com/onnx/onnx/issues/8842)（2026-11-17）、[HN 50539610](https://news.ycombinator.com/item?id=50539610)（2026-11-17）、[GitHub API](https://api.github.com/repos/onnx/onnx)（取于 2026-11-25） |
| 对我们有无实际影响 | **当前无实际影响**。我们只用本地 wheel 做 CPU 推理 + 导出，不拉 GitHub 源码，不依赖 GitHub release 资产。只有"要从源码编译 ORT"才会被阻断。 | 本机 `import onnxruntime 1.30.0` / `onnx 1.22.0` 正常；[PyPI onnxruntime](https://pypi.org/pypi/onnxruntime/json) |
| sherpa 值不值得 | **不用**。A 合并后基线变成 567 MB，sherpa 的体积收益被已实现、默认关的 C2（372 MB、音素逐字相同）大部分吃掉；效果方向持平或变差。 | [runtime-slimming-acceptance §5](runtime-slimming-acceptance.md)；[可行性报告](sherpa-onnx-feasibility.md) |
| 什么条件下重评 | C2 开后仍不满足内存目标，**且**平台禁止 Python/ORT，**且**接受 6–9 人天 + 读音/声调全部重过门 + 丢 `durations`。 | 见 §2.4 |

---

## 一、ONNX 上游核实

### 1.1 `onnx/onnx`（ONNX 标准本体）：正常

- 状态（GitHub API，2026-11-25 取）：`archived: false`、`disabled: false`、`fork: false`、`pushed_at: 2026-11-25T02:08:50Z`、21,756 stars、Apache-2.0。URL：<https://api.github.com/repos/onnx/onnx> ；页面 <https://github.com/onnx/onnx>。
- 最新 release：`v1.23.2`，发布 2026-10-06。URL：<https://api.github.com/repos/onnx/onnx/releases>。
- PyPI `onnx` 最新 **1.23.2**，上传 2026-10-06。URL：<https://pypi.org/pypi/onnx/json>。
- 治理：`README.md` 写明 ONNX 是社区项目、开放治理、Linux Foundation 商标与 Slack、每年 roadmap 流程。URL：<https://raw.githubusercontent.com/onnx/onnx/main/README.md>（取于 2026-11-25）。
- **未核到** 2025–2026 有"ONNX 标准停止维护 / 移交 / 弃用"的权威公告。

### 1.2 `microsoft/onnxruntime`（ONNX Runtime 实现）：确实下线

- 2026-11-25 实测，三条独立路径都 404，**无 301 重定向**：
  - 页面 <https://github.com/microsoft/onnxruntime> → 404；
  - API <https://api.github.com/repos/microsoft/onnxruntime> → 404；
  - 源码 <https://raw.githubusercontent.com/microsoft/onnxruntime/main/README.md> → 404。
  - 对照：<https://github.com/onnx/onnx> 同日 HTTP 200。
- 原始社区证据 [onnx/onnx issue #8842](https://github.com/onnx/onnx/issues/8842)：2026-11-17 由 `devioustree` 开帖 "Onnxruntime has disappeared?"，列 `microsoft/onnxruntime` 与 `microsoft/onnxruntime-swift-package-manager` 消失，破坏 CI/CD。
  - 2026-11-18 维护者 `cbourjau`：`onnxruntime` 是 ONNX 规范的一个实现，`onnx/onnx` 与它相互独立；"我们（ONNX 维护者）知道的也不比公众多，希望微软尽快说明"。
  - 2026-11-23 同一维护者：事件起因是供应链安全；提醒不要用可疑 fork 和不可信渠道的二进制；**原版 onnxruntime 包仍可在 PyPI 等平台找到**。
- [HN 50539610](https://news.ycombinator.com/item?id=50539610)：2026-11-17T23:18:49Z 发帖，2026-11-25 471 分；报告人当天早上因 eval 管线失败才发现。
- 二手报道 [Paktechstan 2026-11-19](https://paktechstan.com/article/microsoft-s-onnx-runtime-vanishes-from-github-and-at-least-seven-more-repos-went-dark-with-it) 引述微软发言人对 The Register 的一句话："We have made some repositories private while we investigate malicious content."；同时指出与同日晚 `agent-framework` 1.26.1/1.26.2 恶意包事件是否相关**未被确认**。**该微软原话未独立核实**，只作二手线索。
- 判定：不是 archived，不是改名迁移，不是换维护方；是**仓库从公开变为不可访问**。原因官方结论**未核实**。

### 1.3 PyPI 包：仍在正常发版

| 包 | 最新版本 | 上传日期 | 本机版本 | 结论 |
|---|---|---|---|---|
| `onnxruntime` | **1.32.0** | 2026-11-13 | 1.30.0 | 本机落后 1.31.0 / 1.31.1 / 1.32.0；不是最新 |
| `onnx` | **1.23.2** | 2026-10-06 | 1.22.0 | 本机落后 |
| `onnxruntime-genai` | 0.20.0 | 2026-11-14 | 未装 | 仍在发版 |

URL：<https://pypi.org/pypi/onnxruntime/json> 、<https://pypi.org/pypi/onnx/json> 、<https://pypi.org/pypi/onnxruntime-genai/json>。`onnxruntime` 近期版本日期：1.28.0 2026-07-25、1.29.0 2026-08-17、1.30.0 2026-09-10、1.31.0 2026-10-09、1.31.1 2026-10-26、1.32.0 2026-11-13。仓库消失发生在 11-17，之后尚无新版本；月节奏未到，**不能据此判"停止发版"**。

### 1.4 三类对象必须分开

| 对象 | 状态（2026-11-25） |
|---|---|
| ONNX 标准本体 `onnx/onnx` | 正常，活跃 |
| ONNX Runtime 实现 `microsoft/onnxruntime` | GitHub 源码不可访问；PyPI/NuGet/npm 二进制仍可用 |
| 某厂商某仓库（微软 org 下多个仓库） | 多家报道称同时有多个仓库私有化；原因未经官方定论 |

### 1.5 对我们的影响

- 我们只用 `onnxruntime` 的 CPU 推理与本地导出的 int8 图。wheel 已装在训练 venv，`import` 与推理正常。**无实际影响**。
- 风险只在"未来要自建 ORT"：GitHub release 资产与源码不可达，需要从 PyPI 包或其他可信渠道取。此为**条件风险**，非现状。
- 本轮为只读调研，**不改本机版本**；是否升级 1.30.0 → 1.32.0 属另外的决策。

---

## 二、sherpa 价值判决

### 2.1 判决表

| 维度 | 现状（实测） | 用 sherpa 后 | 差值 | 置信度 | 值不值得 |
|---|---|---|---|---|---|
| 体积：模型本体 | int8 文件 **8.46 MB**；ORT session 累计 ≈**105 MB**（`mem_breakdown.json`） | 同一模型、同一 ORT；sherpa 替不掉模型 | 0 | 高 | 不适用 |
| 体积：前端 | 纯中文峰值 **567 MB**；中文 G2P 字典 ≈**320 MB**（425.2−105.3 MB）；混读 **914 MB** | 预期峰值 **100–250 MB**（**未实测**，上一轮量级估计）；只替前端 + 运行时包装 | −320～−470 MB（**未实测**） | 低 | **不值得**：C2 已实现 567→**372 MB**、−195 MB、音素逐字相同，零接口改动 |
| 性能：冷启动 / 首音素 | 首次算音素 **1,262 ms**；首次合成 118 ms；冷启动 **2.4 s** | C++ lexicon 查表，预期音素阶段降到几十 ms 量级（**未实测**） | 量级估计，未测 | 低 | **不值得**：C2 已把 1,262 → **732 ms**；增量收益小 |
| 性能：RTF | 1T **36.8×** / 2T **54.5×**（A 验收）；门径基线 1T 35.3× / 2T 53.2× / 4T **71.8×**；全过门 | 同一图、同一 ORT；预期无显著变化（**未实测**） | ≈0（未测） | 中 | **不值得**：RTF 不是瓶颈 |
| 效果：读音与声调 | B1 读音 **95.15%**（490/515）；v1.2 三声误判 zh **17.90→5.79%**；金句 CER **6.32%**、34/34 PASS | lexicon 由 pypinyin + misaki 生成，POS 写死 `"v"`，人工补丁仅 3 条，无 B1；必须全部重过门 | 方向 **持平或变差**（未实测） | 中 | **否决**：用内存换读音风险 |
| 效果：能力 | `durations` 是第二输出，支撑时间戳与句级流式首包 **121 ms** | sherpa 只取 `out[0]`，忽略 `durations` | 丢时间戳/流式 | 高 | **否决** |

数字出处：[runtime-slimming-acceptance.md](runtime-slimming-acceptance.md) L19–28、L70–81；`.tmp/bench/lever2/mem_breakdown.json`；[v12-release.md](v12-release.md) L67；[sherpa-onnx-feasibility.md](sherpa-onnx-feasibility.md)。

### 2.2 三个轴的具体回答

**体积轴**：sherpa 替掉的是**前端 + 运行时包装**，不是模型。模型只有 8.46 MB；剩下 567 MB 的大头是中文 G2P 字典（≈320 MB）与 ORT/解释器开销（≈105 MB）。A 已拿掉英文栈；C2 已把中文字典 411,957 → 22,469 条、567 → 372 MB，且在 16,000 句 + 34 金句上音素逐字相同。sherpa 相对 C2 的**增量**收益只有 120–270 MB（量级估计、未实测），代价是 6–9 人天与三道读音门。

**性能轴**：当前瓶颈不是 RTF（1T/2T/4T 全过门，且余量分别约 +47% / +36% / +79%）。A 后剩余冷启动成本集中在中文 G2P（1.262 s），而 C2 已把它降到 0.732 s。sherpa 的 C++ lexicon 能再降，但量级收益未实测，且不改善图推理本身。

**效果轴**：期望方向为**持平或变差**。依据三条：① 我们词表与 sherpa 完全一致，但 style 接口不兼容，需外部 48 维 style + 图手术，静默串音色风险高；② sherpa 只取 `out[0]`，丢 `durations`；③ 前端换成 pypinyin + misaki 词典，没有 B1 的 31 处 sandhi 修正与 18 条短语，POS 写死 `"v"`，读音可能回退。任何"持平"结论都必须先过 515 行金标、34 金句、三声、CER 全套门。

### 2.3 一句话总判决

**不用 sherpa 承接本模型；优先开 C2（默认关、已实测 372 MB、音素等价）。只有 C2 仍不满足内存目标、平台禁止 Python/ORT、且愿意付 6–9 人天并重跑全部读音/声调门并能接受丢 `durations` 时，才重新评估。**

### 2.4 什么条件下会被推翻

1. 离线实验实测：用我们改造图跑 sherpa，纯中文峰值 **<300 MB** 且首音素 **<200 ms**，同时 515 行金标读音 ≥95.15%、三声 ≤5.79%、zh CER ≤8.44%、34 句金句 34/34 PASS。
2. C2 的代价（语料外新词的多音字退回单字默认）不可接受，而 sherpa lexicon 在语料外新词上明显更准（需实测）。
3. 平台限制不允许 Python 或 `onnxruntime` 进程，只能用 C/C++ 运行时。
4. sherpa 官方支持我们的图签名（`voice` 索引 + `durations` 第二输出），无需图手术。
5. ONNX Runtime 上游长期不可恢复，且我们需要源码自建 ORT；此时问题性质从"优化"变为"供应链韧性"，判决需重做。

---

## 未核实清单

1. sherpa 用我们图跑起来的**真实峰值 RSS、首音素时延、RTF**——未实测；100–250 MB 只是量级估计。
2. sherpa lexicon 在我们 518 行读音金标上的准确率——未实测。
3. sherpa 相对 C2 的**增量**内存收益——未实测。
4. `number-zh.fst` 与我们 `normalize_text(text, lang)` 的货币/千分位/ISO 日期/区间/时刻规则是否等价——未比对。
5. style 双表 32/16 拼 48 维、按 token 长度复制后，音色是否与旧图逐字节一致——未测，必须设门。
6. `speed` 与 sherpa `length_scale` 的方向是否一致；ORT 输出名 `Addwaveform_dim_0` 按位置取 `out[0]` 是否无碍——未实测。
7. ONNX Runtime 仓库下线的**官方原因与恢复时间**——未核实；微软一句话回应仅见二手报道。
8. 微软仓库事件与 `agent-framework` PyPI 恶意包是否同一事件——未核实，报道明确说只是推测。
9. 2025–2026 是否有 ONNX 标准治理层面的正式移交公告——本轮未核到权威来源；只确认 `onnx/onnx` README 的 LF 开放治理仍在。

---

## 交接

**结论**：sherpa 当前不值得；A 后基线 567 MB，C2（372 MB、默认关、音素等价）先拿走大部分收益。ONNX 上游：标准本体正常；ORT 源码仓库 2026-11-17/18 起 404；PyPI 包正常。

**关键数字**：567 MB（A 纯中文峰值）；372 MB（A+C2）；1,262 → 732 ms（首音素，C2）；914 MB（A 混读）；8.46 MB（模型文件）；≈105 MB（ORT session）；≈320 MB（中文字典）；RTF 36.8×/54.5×（A 验收）、71.8×（4T 门径）；8.46 MB / 95.15% / 5.79% / 6.32% 为既有交付门锚点。

**文件**：本报告 `reference/research/sherpa-onnx-value.md`；前序证据 `reference/research/sherpa-onnx-feasibility.md`（未改）；本地数字 `reference/research/runtime-slimming-acceptance.md`、`.tmp/bench/lever2/mem_breakdown.json`。

**复现命令**：

```bash
# 上游状态（2026-11-25 取）
curl -sI https://github.com/onnx/onnx                                   # 200
curl -sI https://github.com/microsoft/onnxruntime                       # 404
curl -s https://api.github.com/repos/onnx/onnx | grep -E 'archived|pushed_at'
curl -s https://api.github.com/repos/onnx/onnx/releases | head -c 400
curl -s https://pypi.org/pypi/onnxruntime/json | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["info"]["version"])'
curl -s https://r.jina.ai/https://github.com/onnx/onnx/issues/8842 | head -c 3000

# 本机版本与本地基线（只读）
vendor/paradee/training/.venv/bin/python -c "import onnxruntime as ort, onnx; print(ort.__version__, onnx.__version__)"
cat .tmp/bench/lever2/mem_breakdown.json
```

**风险**：① 换前端的读音/声调回归是静默错，只有金标/CER/耳朵看得见；② style 拼接错位会静默串音色；③ 丢 `durations` 会丢时间戳与流式；④ 上游仓库不可恢复时，源码构建路径需另找可信渠道；⑤ 本报告所有 sherpa 收益数字均为量级估计，不是实测，不得当结论引用。
