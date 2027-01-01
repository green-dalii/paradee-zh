# ModelScope 双平台发布与 Static 创空间（2027-01-01）

**结论**：ShuoTTS `v3.2.0` 当前交付已同时发布到 Hugging Face 与 ModelScope；ModelScope 模型库只含 v3.2.0，ModelScope 创空间以 **Static SDK** 托管同一套浏览器 WASM Demo；GitHub / HF / MS 三端入口互链，原有 GitHub / HF 链接未删除。

## 线上入口

| 平台 | 页面 |
|---|---|
| ModelScope 模型库 | <https://www.modelscope.cn/models/greener/shuo-tts> |
| ModelScope 创空间 | <https://www.modelscope.cn/studios/greener/shuo-tts-demo> |
| Hugging Face 模型卡 | <https://huggingface.co/greenerdalii/shuo-tts> |
| Hugging Face Space | <https://huggingface.co/spaces/greenerdalii/shuo-tts-demo> |
| GitHub | <https://github.com/green-dalii/shuo-tts> |
| GitHub Pages 图解站 | <https://green-dalii.github.io/shuo-tts/> |

## ModelScope 模型库

- 只含当前 `v3.2.0` 交付：`shuotts_v3.2.bin`、7 条 v3.2 样本、`benchmarks/`、`figures/`、`brand/`、许可证、`scripts/shuotts.py` / `paradee_native.py`、`SHA256SUMS`、`VERSION.txt` 与 ModelScope 模型卡。**不含** v3.0 / v3.1 / v2.0 / v1.2.1 权重、ONNX 或旧样本。
- 发布包 **61 个文件 / 42.32 MB**；模型 SHA-256 `d82f3ffc6a8a39b54bceae60b941079149a5a412147be9c55cd87f4cbf8e2125`。
- 远端 61 个文件的 SHA-256 与本地逐项一致；`modelscope download --model greener/shuo-tts shuotts_v3.2.bin` 实测下载哈希一致。
- 模型卡为 `release/modelscope/README.md`（ModelScope 的 `license` / `tasks` / `frameworks` / `domain` YAML 字段；图片使用相对路径；不包含 HF 的 `library_name` / `base_model` / `model-index`）。

## ModelScope 创空间

- 初始创建时 SDK 是 **Gradio**（空仓库）；用平台更新接口 `PUT /api/v1/studio/greener/shuo-tts-demo` 把 `SdkType` 改成 `static`（只改 `SdkType` 与 `LastUpdatedTime`；请求需登录 cookie + `X-CSRF-TOKEN`，并带 `Visibility` / `DeployedByUser` 等必填字段）。
- 静态包与 HF Space 同源（23 文件 / 35.46 MB），卡片换成 `release/modelscope/studio/README.md`（`domain` / `tags` / `models: greener/shuo-tts` / `license: Apache License 2.0`）。
- 用 git-lfs 推送到 `https://www.modelscope.cn/studios/greener/shuo-tts-demo.git` 的 `master`；随后 `PUT /api/v1/studio/greener/shuo-tts-demo/rebuild` 触发构建，状态 `Empty → CreatingBuildingImage → Creating → Running`。
- **独立地址** `https://greener-shuo-tts-demo.ms.show/` 直接 HTTP 返回原始应用，但**浏览器顶层导航**会 302 到 `/studios/greener/shuo-tts-demo?mode=full`（平台包装页）；平台页用 iframe 加载原始应用。无头浏览器里平台 SPA 未渲染，但把独立地址放进 iframe 的验证通过：就绪、合成 73,472 样本、页脚 6 个入口都在。上线后 `ReadmeMeta` 正确解析为 `models: [greener/shuo-tts]` / `domain: [audio]` / tags / license。
- ⚠️ 触发 rebuild 后 `Status=Running`，但数据里的 `IsPublished` 仍为 `false`；平台页 HTTP 200 且原始应用可访问。若要让创空间进入公开列表/获得完整“已发布”状态，可能仍需在平台上手动点一次「上线/立即发布」，或由平台审核。

## 双平台互链

- GitHub `README.md` / `README.zh-CN.md`：新增 ModelScope 模型/创空间徽章；顶部导航、下载命令、Demo 段落、文档表补充 MS 入口。
- HF 模型卡 `release/README.md` 与 HF Space 卡 `release/space/README.md`：新增 ModelScope 徽章与链接，保留全部 HF/GitHub 原链接。
- ModelScope 模型卡 `release/modelscope/README.md` 与创空间卡 `release/modelscope/studio/README.md`：新增 MS 创空间、HF 模型卡/Space、GitHub 入口。
- 两份平台共用的演示页页脚（`demo/index.html` + `demo/v3_app.js` i18n）：6 个入口，中文/英文标签均在；在 HF 与 MS 两份载荷上验证无横向溢出。
- GitHub Pages 图解站（`docs/presentations/tools/site_lib.py`）：头部 Listen 按钮旁新增 `▶ ModelScope`，页脚新增 MS Studio / MS 模型卡链接；`EXTERNAL_LINKS` 门禁同步。

## 发布入口与验证

```bash
python3 scripts/build_v3_space.py --upload            # HF Space
python3 scripts/build_modelscope_release.py --upload  # MS model (v3.2-only)
python3 scripts/build_modelscope_studio.py --upload   # MS Studio (Static)
```

- ModelScope 模型卡：`release/modelscope/README.md`；创空间卡：`release/modelscope/studio/README.md`。
- 门禁：`check_doc_links`（28 文件 0 问题）、`check_docs_i18n`（20 文档 0 问题）、`check_release_hygiene`、`check_repo_structure` 0 问题；`check_presentations`、`make_figures --check`（仅有 README 输入哈希更新，图形字节未变）、`pytest` 全部通过。
- 无头 Chrome：本地 HF/MS 载荷就绪；HF 载荷合成 73,472 样本与源一致；线上 MS iframe 应用合成 73,472 样本；页脚中文/英文 6 入口齐全。
- 发布前 HF 线上 `README.md` / Space `index.html` / `v3_app.js` / `v3_worker.js` 与本地一致；仅做增量替换并核对哈希。

## 注意

- ModelScope 发布需要用 `~/miniconda3/envs/ai/bin/python`（带 `modelscope` SDK）或设置 `MODELSCOPE_API_TOKEN`；git-lfs 必须安装（`.bin` / `.wasm` 走 LFS）。
- HF 上传前需把 `HF_ENDPOINT` 设为 `https://huggingface.co`（或取消本机的 `hf-mirror` 环境变量），并置 `HF_HUB_DISABLE_XET=1`；本机 `hf` 登录在 public endpoint 下有效。
- 更新 MS 模型卡片后，直接重跑 `scripts/build_modelscope_release.py --upload` 即可；该脚本会重新校验卡片里 `SHA256=` 与模型文件一致。
