# 浏览器 Demo 载入优化：持久缓存与 4 路 Range 评估（2027-01-01）

**结论**：Hugging Face（HF）与 ModelScope（MS）都支持浏览器字节范围请求（Range），但 4 路并行的收益只有 5–17% 且被网络波动掩盖，不能作为稳定的加速手段。最终 `v3.2.1` 默认实现为**缓存优先 + 单流下载 + Cache Storage 持久缓存**；4 路 Range 曾被实现并实测，因无稳定收益已从默认实现移除。模型权重、字节与基准数字与 `v3.2.0` 相同。

## 1. 现状：耗时几乎全在网络下载

- 模型仍是单文件 `shuotts_v3.2.bin`（`31,392,412 B` = 29.94 MiB，`SHA256=d82f3ffc6a8a39b54bceae60b941079149a5a412147be9c55cd87f4cbf8e2125`）。WASM 引擎 `shuotts_wasm.wasm` 约 1 MB，Worker 初始化（`wasm_alloc` + copy + `shuotts_init`）只约 **50 ms**。
- 无头 Chrome 实测真实 Demo（首次 / 同上下文再次打开）：HF 就绪 17.51 / 17.86 s，MS 55.23 / 48.94 s；Worker `totalLoadMs` 14.83 / 16.50 s 与 54.06 / 47.94 s；`initMs` 49 / 50 ms 与 51 / 50 ms。耗时几乎全在网络。
- 再次打开没有变快，说明不能依赖浏览器 HTTP cache：HF 的模型 URL 每次 302 到 Xet 签名 CDN（重定向带 `cache-control: no-store`，签名查询串每次变化），MS 也没有显式 `cache-control`。UI 原先「浏览器缓存后秒开」并不可靠。

### 是不是 HF Space 默认带宽小、没有并行空间？

我们没有测到「HF 给每个 Space 单独限死一个很小带宽」的证据。静态 Space 的模型文件由 CDN/Xet 提供，不是 Space 容器进程；同样的并行收益不足也在 MS 上出现。更直接的解释是：**单连接已经用满了终端到 CDN 的可达带宽**，4 条流只能分同一根管道；HTTP/2 还会复用连接，多开 streams 不会变出更多总带宽。网络本身的波动远大于并行带来的差异。因此准确说法是「当前路径下并行没有可确认的额外带宽空间」，而不是某个已证实的 HF Space 固定配额。

## 2. 为什么 4 路并行收益有限

1. **总字节数不变**。四个 Range 分片只是把同一个 30 MB 下载拆成四份；它们共享终端到 CDN 的同一根下行管道。单连接已经能占满可用带宽时，四条流不会让总时间按比例下降。
2. **HTTP/2 已在复用连接**。浏览器本来就可以在一个 HTTP/2 连接上并行多个流；额外并发并不突破 CDN 对客户端/区域的总带宽，反而多出四次请求的响应头与调度开销。
3. **HF 每个分片多一次 302**。Range 请求首先到达 `static.hf.space`，再 302 到 Xet CDN；4 路并行就是 4 次重定向，8 路就是 8 次。实测 8 路没有比 4 路更快。
4. **网络波动大于并行差异**。同一台机器上，单连接与 4 路的中位数只差 5.5%（HF）与 17.0%（MS），但采样区间互相重叠，MS 4 路最慢一次（58.95 s）甚至慢于单连接最慢一次（51.42 s）。
5. **还有固定成本**。WASM 下载/实例化、Worker 启动、页面加载与缓存写入都在网络之外；只优化传输时，这些成本不会消失。

并行并不是「完全无效」：如果 CDN/网络路径对单连接限速、存在明显丢包或高 RTT，4 路可以掩盖部分 TCP 慢启动；但这不是当前两个线上的稳定特性。可复现的结论是：**并行收益有限且方差大，缓存才是可确认的收益。**

### 全文件下载实测（无头 Chrome，`cache: 'no-store'`，模型 31,392,412 B）

| 方式 | HF 中位（样本数） | MS 中位（样本数） |
|---|---:|---:|
| 单连接 | 18.18 s（3） | 46.02 s（3） |
| 2 路 | 22.57 s（2） | 41.22 s（2） |
| 4 路 | 17.18 s（3） | 38.19 s（3） |
| 8 路 | 15.34 s（1） | 38.89 s（1） |

范围：HF 单流 15.10–24.90 s、4 路 13.13–19.49 s；MS 单流 35.83–51.42 s、4 路 33.97–58.95 s。分片重组只花 3–10 ms；分片重组后的 SHA-256 与源文件一致。`gzip -9` 只能把模型从 31,392,412 B 压到 28,626,699 B（约 −8.8%），压缩也不是主要杠杆。

## 3. 最终实现（`v3.2.1` 运行时/Demo PATCH，默认单流）

`demo/v3_worker.js`：

- 模型身份由 `MODEL_BYTES` / `MODEL_SHA256` 两个常量固定；`scripts/build_v3_space.py` 与 `scripts/build_modelscope_studio.py` 在构建时校验它们与随包模型一致。
- **显式持久缓存**：用 Cache Storage 保存完整的 31,392,412 B 模型；cache 名由模型 SHA 前 16 位派生，换模型自动换 cache，成功后清理旧模型 cache。只有 `shuotts_init` 成功且长度正确的字节才会写入。
- **缓存优先**：命中后校验长度，直接 `arrayBuffer()`，不发起模型网络请求；UI 收到 `phase: 'cache'`。
- **缓存未命中**：沿用原单流 `fetchWithProgress`，流式读取并显示进度，执行总长度校验；随后 `shuotts_init` 成功后写缓存。
- `loadMode` 只有 `cache` / `stream` 两个取值；4 路 Range 与 fallback 代码已从默认实现移除。

`demo/v3_app.js`：缓存读取状态、下载后缓存提示、二次载入的「模型来自本机缓存」提示，并暴露 `cacheHit` / `cacheSaved` / `cacheWriteMs` 诊断。`tests/test_demo_loading.py` 校验模型身份、缓存命名与「缓存优先 + 单流」契约。

## 4. 验证

- **本地最终载荷**（无头 Chrome，默认单流 + 缓存）：首次 1 个模型请求且**不带 Range 头**，`loadMode=stream`、`cacheSaved=true`；缓存回读 SHA-256 与源文件一致；页面 ready 284 ms（Worker `totalLoadMs=147 ms`、缓存写入 52 ms）。二次 ready 82 ms（Worker `totalLoadMs=48 ms`），`loadMode=cache`、**0 个模型网络请求**；随后合成得到 **309,248 样本**，无 JS 错误。
- **4 路 Range 评估**（已从默认实现移除）：服务器忽略 Range、单分片 HTTP 500 时均回退单流；分片缓存回读 SHA-256 一致；真实 HF CDN 夹具验证 HF 302 到 Xet 后 Range 仍返回 206；MS 同源 Range 返回 206。最终线上同源复测在发布后补。
- `make_figures --check`、`check_doc_links.py`（28 文件）、`check_docs_i18n.py`（20 文档）、`check_release_hygiene.py`、`check_repo_structure.py`、`check_presentations.py`、`build_site.py --check`、`pytest` 均通过（见 PR）。

## 5. 限制

- 缓存是主要收益；Range 不减少总字节，并行收益依赖 CDN 与网络，默认不启用。
- Cache Storage 仅安全上下文可用，隐私模式/配额不足/浏览器清理时会退回网络；缓存按 origin 隔离，HF 与 MS 各需首次下载一次。
- 缓存名绑定模型 SHA；更改模型必须同时更新 Worker 常量，否则构建门禁会失败。
- 没有改动模型权重、推理内核、基准数字或 `shuotts_v3.2.bin` 的文件名；这是 `v3.2.1` 运行时/Demo PATCH。

## 6. 复现入口

- 代码：`demo/v3_worker.js`、`demo/v3_app.js`、`scripts/build_v3_space.py`、`tests/test_demo_loading.py`。
- 本地浏览器夹具（不随仓库提交）：`.tmp/pw/test_cache_only_loading.cjs`（最终单流 + 缓存）；4 路评估夹具 `.tmp/pw/bench_parallel_pilot.cjs`、`.tmp/pw/bench_parallel_repeat.cjs`、`.tmp/pw/test_parallel_cache.cjs`、`.tmp/pw/test_range_failure_fallback.cjs`、`.tmp/pw/test_remote_parallel_cache.cjs`。
