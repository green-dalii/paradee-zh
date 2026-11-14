# 数据来源与评测栈调研（Paradee 中英双语 8M 蒸馏）

> 机器：MacBook Pro，Apple M1 Pro / 32 GB / macOS，无 CUDA；`uv`、`ffmpeg` 7.1 已装；HF 缓存 `~/.cache/huggingface`（37 GB，已含 `hexgrad/Kokoro-82M-v1.1-zh` 全部 voice）。
> 本文所有"实测"数字均在本机跑出；"未验证"的项目明确标注。调研时间 2025-11（数据集 id / 大小 / license 以抓取时 HF API 与官方页面返回为准）。

---

## 0. 先看结论（TL;DR）

1. **语料配方（20,500 句）**：中文 9,000 / 英文 7,000 / 中英混读 4,000 / held-out 500。中文来源用 **zh Wikipedia（CC BY-SA 4.0）+ zh Wikinews（CC BY 4.0）+ 公版文学（Wikisource）+ AISHELL-3 转录（Apache-2.0）** 四个干净池子，**不要用 THUCNews**（无明确 license）。
2. **仓库自带的 `wikitext_sents.json` 就是 WikiText-103 的 12,000 句**（中位 105 字符 / 18 词，29% 含数字，纯 ASCII），英文侧不用再下载任何东西，只需取子集 + 清掉断句残句。
3. **混读没有可直接用的公开"文本"语料**：SEAME 确实是**普通话-英语**（不是"粤语-英语"，题目里的前提需要纠正），但要走 LDC 付费协议；CS-FLEURS 有真实的 `cmn-eng` read 子集（1,321 句 / 4.11 h，100% 含英文词）但 **CC BY-NC 4.0**，且它的 train 子集是 TTS 合成的。**结论：混读必须自己造（模板 + LLM），公开集只用于"评测参照"或分布灵感。**
4. **评测栈推荐**：英文 WER 用 **mlx-whisper + large-v3（fp16）**；中文 CER 用 **sherpa-onnx + Paraformer-zh int8（234 MB）**（实测 5 句纯中文 CER = 0.00%，RTF 0.016），SenseVoice-small（936 MB）作混读/鲁棒性第二意见；UTMOS 因为 **torch.hub 走 GitHub 基本不可用**（实测 raw.githubusercontent.com 1.9 KB/s），改走 **HF 上的 ONNX 版 `utmos22_strong.onnx`（411 MB）** 或独立 venv 装 `nisqa`；说话人相似度用 **3D-Speaker CAM++ ONNX（28 MB）**。
5. **最大的三个坑**：① `HF_ENDPOINT=https://hf-mirror.com` 已写进 `~/.zshrc`，导致 `huggingface_hub>=1.x` 的 `snapshot_download` 直接报错（详见 §B.0）；② 中文评测**不能整段解码**（实测 88.9 s 整段 CER 20.5%，逐句 0%），必须逐句；③ ASR **无法直接测"倒字"**（输出无调），声调只能靠 F0 级比较（用教师 F0 作参考）。

---

## A. 训练语料来源

### A.1 英文：WikiText-103（仓库已带，不用下载）

| 项 | 值 |
| --- | --- |
| HF id | `Salesforce/wikitext`（config `wikitext-103-raw-v1` / `wikitext-103-v1`） |
| 规模（HF datasets-server 实测） | 1,809,468 行（行=段落行，非句），原始文件 313–315 MB（WT103 论文公开数字为 1.03 亿 token / 28,475 篇文章，本次未复核） |
| License | `cc-by-sa-3.0` + `gfdl`（HF card 实测） |
| 仓库内文件 | `vendor/paradee/training/data/wikitext_sents.json` = **12,000 句**，第一句即 `As of August 2015, ...`，前 200 句在 `heldout_200.jsonl` 里做 held-out |
| 实测文本画像 | 字符长度 min 13 / 中位 105 / 均值 104.9 / max 247；词数中位 18；29% 句子含数字；0% 非 ASCII；12,000 句里有 **10 句重复**；存在断句残句（如 `Arnold was buried at St.`、`WWE Divas Championship (3 times)`、`She described it as " an upbeat song.`） |

**要做什么**：直接 `json.load` 取子集即可，不需要下载 WT103。只需补三步清洗：
1. 丢弃 `len(s.split()) < 4` 或 `< 20 char` 的残句（会把 `St.` 这类断句带进训练）；
2. 丢弃引号不闭合的句子（`"` 计数为奇数）；
3. `dedupe`（精确重复就去掉，10 句而已）；数字占比高（29%）不必滤，英文数字读音对英文音色是加分项（Kokoro 的 `misaki[en]` 会把 `169` 读成 `one hundred and sixty-nine`）。

> ⚠️ 仓库 `scripts/wer.py` 的归一化是 `re.sub(r"[^a-z0-9 ]+"," ")`（只留小写 ASCII），**这个函数绝对不能用于中文**——会把所有汉字抹成空串，CER 会变成 0%/NaN。中文必须用另一套（见 §B.2）。

---

### A.2 中文：四个 licensing-clean 句池

> 判定标准：能给出 license 文本、能直接 curl/stream 拿到、体裁适合 TTS（不是对话脏文本、不是古诗文专属）。**10,000 句量级下，下面的池子绰绰有余（合计 1.4 M 篇文章 + 88k 条语料级转录）。**

#### ① 中文维基百科（主力，百科体，长句/术语/数字多）

| 项 | 值 |
| --- | --- |
| HF id | `wikimedia/wikipedia`，config **`20231101.zh`** |
| 规模（HF datasets-server 实测） | **1,384,748 行 / 1.72 GB**（parquet，6 个分片；**一行 = 一篇文章**，不是一句） |
| License | HF card = `cc-by-sa-3.0` + `gfdl`；**站点现行 license 是 CC BY-SA 4.0**（`zh.wikipedia.org/w/api.php?action=query&meta=siteinfo&siprop=rightsinfo` 实测返回 `creativecommons.org/licenses/by-sa/4.0`）。以站点 4.0 为准，两者都可署名传播。 |
| 原始 dump（备选） | `https://dumps.wikimedia.org/zhwiki/latest/zhwiki-latest-pages-articles.xml.bz2` = **3,292 MB**（实测 content-length） |
| 拉取 | `datasets`：`load_dataset("wikimedia/wikipedia", "20231101.zh", split="train", streaming=True)`；或 `hf download wikimedia/wikipedia --repo-type dataset --include "20231101.zh/*.parquet"` |
| 体裁特征（实测 first-rows 抽样 10 篇） | 每行是**整篇文章**：中位 **6,142 字符**，max 22,010 → **必须自己切句**；同一篇里**繁简混排**（抽样第 2、3 篇同时出现「哲學/哲学」「文學/文学」）；含 wiki 残留（`（）` 空括号、`简介 词源` 这种目录小节标题、`（）` 后紧跟外文原词） |

**清洗要点（按顺序）**：
1. 丢掉 `#REDIRECT`、`{{...}}`、`[[...]]`、`<ref>`、表格行（`|` 开头）、`== 标题 ==`；
2. 去空括号 `（）`、`()`、去连续空格；
3. **句子切分**：按 `。！？…；` + 右引号/右括号收尾切；中文引号 `「」『』“”` 内的句号不切（TTS 需要完整语气）；切完再丢弃 > 60 字的（一句超过 60 字 → token 超 200 个 phoneme，教师会 rushing）；
4. **繁→简**：`opencc -c t2s`（`pip install opencc-python-reimplemented`，实测 PyPI 0.1.7 / Apache-2.0）；注意 `发/髮`、`干/乾/幹` 这类一对多在 TTS 里会改读音，切句后整句转比逐词转安全；
5. 去重：精确 dedupe + 3-gram MinHash（wiki 有大量模板化句子）。

#### ② 中文维基新闻（新闻体，短句多，**最好清洗的一个池子**）

| 项 | 值 |
| --- | --- |
| 来源 | `https://dumps.wikimedia.org/zhwikinews/latest/zhwikinews-latest-pages-articles.xml.bz2` = **32 MB**（实测） |
| License | **CC BY 4.0**（`zh.wikinews.org` 的 siteinfo rightsinfo 实测返回 `creativecommons.org/licenses/by/4.0/`；比 zhwiki 更宽松，无 share-alike） |
| 为什么推荐 | 只有 32 MB，一篇 200–800 字，句子短（新闻导语），数字/日期/人名密集——正好补 zhwiki"长句 + 术语"的另一端 |
| 解析 | `mwparserfromhell` 或 `python -c "import xml.etree..."` 抽 `<text>`；也可用 `wikiextractor` |

> 想要"新闻语料"又不想碰 license 风险时，**这就是答案**。THUCNews / CNewSum 在 HF 上的都是镜像转载，**没有任何 license 声明**（HF API 查 `seamew/THUCNews`、`ethanhao2077/cnewsum-processed` 的 cardData 都是空）→ 训练产物要商用/公开时排除。

#### ③ 公共领域小说 / 文学（对话、语气词、儿化、长句）

| 项 | 值 |
| --- | --- |
| 来源 A | `https://dumps.wikimedia.org/zhwikisource/latest/zhwikisource-latest-pages-articles.xml.bz2` = **10,440 MB**（实测；含大量古籍与现代译文；站点 license CC BY-SA 4.0，单篇文本多为 PD） |
| 来源 B | Project Gutenberg 中文书（PD in US）；gutendex API `https://gutendex.com/books?languages=zh` 本次**请求超时未验证**，不建议作为唯一来源 |
| 建议用法 | 只取**民国白话小说 + 现代公版译本**（鲁迅、老舍、萧红等），**不要**取《红楼梦》/《三国》类文言占比高的文本——`misaki[zh]` 对文言文读音和断句都不可靠，且 TTS 用不到 |
| 取材技巧 | Wikisource 用 API 按分类抓页面而不是啃 10 GB dump：`https://zh.wikisource.org/w/api.php?action=query&list=categorymembers&cmtitle=Category:...&format=json` |
| 清洗 | 去 `<div>`/`<poem>` 标记、去行首缩进、**保留** `“”` 引号内的对话（对话句对 TTS 韵律最有价值）、丢弃所有含 `（）` 注释的句子（古籍注疏多） |

#### ④ 真实录音的**转录文本**（口语域，短句、语速自然）

| 数据集 | 规模 | License | 怎么拿 | 转录文本特征 |
| --- | --- | --- | --- | --- |
| **AISHELL-3** | 85 h / **218 说话人** / **88,035 条** | **Apache-2.0**（OpenSLR SLR93 页面实测） | `https://www.openslr.org/resources/93/data_aishell3.tgz`（**19 GB**，语音+转录） | 逐条 `content.txt` 是**单句 10–30 字**的朗读文本，**同时给汉字级和拼音级转录**（官方页面明示）→ 天然适合 TTS，且自带拼音可当发音词典核对 |
| THCHS-30 | 30 h+ | Apache-2.0（SLR18 实测） | `https://www.openslr.org/resources/18/data_thchs30.tgz`（6.4 GB） | 新闻朗读，句长短，音质一般（16 kHz，老录音） |
| Common Voice zh | zh-CN/zh-HK/zh-TW 三个 locale | **CC0-1.0**（HF `legacy-datasets/common_voice` card 的 `license: cc0-1.0` + "Public Domain, CC-0" 实测） | HF `mozilla-foundation/common_voice_17_0`（gated，需 token）或 `legacy-datasets/common_voice`；也可用 `datasets-server` 只取 `sentence` 字段 | 众包**短句**（5–15 字），句尾常不完整、含大量重复句；适合补"极短句/口头语"分布 |

> ⚠️ AISHELL-3 在 HF 上的 `AISHELL/AISHELL-3`（apache-2.0，76k downloads）实测只有 `audio` + `label`（label 恒为 `"0"`）**没有转录文本**——要文本请走 OpenSLR 的 tgz（`content.txt`）。`funasr` 的示例数据同理。

#### 中文配比与采样建议（9,000 句）

| 子池 | 句数 | 目的 |
| --- | --- | --- |
| zhwiki 切句后 | 5,000 | 百科长句、术语、数字/年份读法 |
| zhwikinews | 1,500 | 新闻短句、专名 |
| 公版小说（对话为主） | 1,500 | 语气、疑问/感叹、儿化 |
| AISHELL-3 转录 | 800 | 口语化短句基准 |
| Common Voice zh 短句 | 200 | 极短句（< 10 字）覆盖 |

**长度分布目标（切句后按字数抽样）**：6–15 字 40%、16–30 字 45%、31–45 字 15%。**硬上限 45 字**（约 150–200 phoneme；v1.1-zh 教师在 > 83 token 开始线性减速，> 183 token 明显掉速，见 `samples/make_zh.py` 的 `speed_callable`）。**下限 6 字**（再短就没有韵律信息，且与混读句分布不匹配）。

**数字/日期（中文最容易翻车的一段）**：训练前把阿拉伯数字转成中文读法，`cn2an`（PyPI 0.5.24，MIT，`pip install cn2an`）的 `cn2an.an2cn(s, "low")`；但要**先人工定几条规则**：`2023年` → `二零二三年`（年份逐位），`3点` → `三点`，`120` → `一百二十`，`3.5%` → `百分之三点五`，`1990s` → `二十世纪九十年代`。**不要**依赖 `misaki[zh]`（jieba+pypinyin）自动读数字，它对年以上形式的处理不稳定（未逐项验证，建议抽样 100 条人工听）。

---

### A.3 中英混读（Code-switch）

#### 公开数据集的诚实评估

| 数据集 | 事实（已抓取验证） | 对本题的可用性 |
| --- | --- | --- |
| **SEAME** | ISCA Interspeech 2010 论文摘要实测：*"In Singapore and Malaysia, people often speak a mix of Mandarin and English with a single sentence ... intra-sentential code-switch"* → **是普通话-英语**，不是粤语-英语（题目里的假设需纠正）。访谈+对话两种场景，自发语音，经 **LDC** 分发（需 LDC 会员/付费，license 为 LDC 用户协议，非公开 license） | ❌ 不适合：付费 + 自发口语（有笑声、重叠、方言混入），不适合当 TTS 文本源 |
| **CS-FLEURS** | HF `byan/cs-fleurs`，card `license: cc-by-nc-4.0`。read/test 实测 **5,818 条 / 14 个 X-eng 对**，其中 **`cmn-eng` = 1,321 条 / 4.11 h / 均 11.19 s / max 36.1 s，100% 含英文词**（metadata 里 `language: cmn-eng`，fluency 0/1/2 三档：470/265/586）。但 train 子集（xtts/train 128 h）是 **TTS 合成**的，不是真人 | ⚠️ **只能当评测集/文本分布参照**（NC 禁商用）。其文本来自 FLEURS（维基百科域），风格是"整句中文里插英文短语"，恰好是我们要的形态 |
| **ASCEND** | NTU 的普通话-英语 CS 语料，需申请表分发 | ❌ 拿不到 |
| **TALCS** | 本次在 OpenSLR 索引、HF datasets 搜索、GitHub 仓库搜索中**均未找到**（OpenSLR 索引里 "code-switch" 命中的是 MUCS 2021 印度语系列）→ 标为未验证，不作为方案依赖 | ❌ 不可验证 |

**诚实结论**：**没有任何可直接用于训练的、license 干净的普通话-英语混读句级文本集**。CS-FLEURS 的 `cmn-eng` 是唯一"真实 + 可下载 + 有文本"的，但 NC；而且它是"整句中文 + 英文短语插入"，量级只有 1.3k 句。**混读必须自己生成。**

#### 推荐方案：模板 + LLM 生成（4,000 句）

**生成策略**：`2,400 条模板 + 1,600 条 LLM`。模板保证覆盖度可控、可复现；LLM 保证自然度和句法多样性。**每条句子都要做"英文词必须出现在中文语境里"的结构检查**，防止退化成"英文整句"。

**类别与词表（每类 30–80 个术语）**：

| 类别 | 中文语境 | 英文词示例 |
| --- | --- | --- |
| 开发/工程 | 代码评审、上线、排障 | PR、merge、deploy、rollback、bug、latency、throughput、log、CI、 hotfix |
| AI/算法 | 训练、推理、指标 | checkpoint、fine-tune、embedding、token、GPU、inference、overfit、baseline |
| 办公/会议 | 汇报、沟通 | deadline、sync、follow up、okr、deck、align、owner、blocker |
| 手机/电商 | 体验、购买 | App、update、login、coupon、order、退款（中文）、SKU、shipping |
| 金融/职场 | 报表、投资 | ROI、KPI、budget、invoice、revenue、margin、Q3 |
| 校园/学术 | 论文、课程 | paper、dataset、deadline、citation、semester、GPA、office hour |
| 医疗/健康 | 就诊、体检 | CT、MRI、BMI、checkup、allergy |
| 出行/生活 | 导航、点单 | GPS、check-in、boarding、Wi-Fi、battery、charge |

**10 条示例句（可直接进模板池）**：
1. 这个 PR 我下午再 review 一下，merge 之前记得把 debug 日志删掉。
2. 帮我把这份 deck 的第三页改成最新数据，deadline 是明天中午。
3. 训练的时候 batch size 设成十六，跑完记得存 checkpoint。
4. 我手机只剩百分之五的电了，帮我找一下充电的 cable。
5. 这个月的 budget 已经超了，ROI 还得再算一遍。
6. 明天体检要做 CT，医生说要空腹八小时。
7. 导航说前面堵车，我们换一条 route 吧。
8. 这个 coupon 只能用在 shipping 费上，不能抵商品价格。
9. 我在图书馆的 office hour 等你，把 paper 的 draft 带来。
10. 帮我 check 一下 latency，如果超过两百毫秒就先回滚。

**模板骨架**（保证中文占比 65–95%，英文词 1–4 个）：`[称呼/主语] + [中文动作] + [英文名词] + [中文补充]`，或 `[中文从句]，[英文动词短语] + [中文宾语]`。注意覆盖**英文词出现在句首、句中、句尾**三种位置（韵律边界不同）。

#### 过滤（四条硬 gate）

1. **长度**：中文 6–45 字；**英文占比 5–35%**（按 `len(latin)/len(all)` 算，< 5% 学不到切换，> 35% 就不是混读而是英文句）。
2. **教师合成后时长 sanity**：`dur / 字数`（字/秒）落在 **3.2–6.8**；超出说明教师在这句上抢拍或拖音（v1.1-zh 对生僻英文词会乱拼）。同时检查 wav 没被截断（末尾 50 ms RMS 高于静音阈值）。
3. **ASR round-trip**：用 **Whisper large-v3 + `language="zh"`** 转写，要求：① 整体 CER < 8%；② **每个英文词必须出现在转写结果里**（`latin-token recall = 1.0`，容错大小写/单复数）——这一条专门抓"教师把 `latency` 读成 `拉腾西`"这类错误。同样跑一遍 Paraformer-zh 做中文侧 CER 复核（它对句内英文很差，所以英文词 recall 只看 Whisper）。
4. **去模板化**：同一模板最多生成 3 条，且 LLM 生成的句子要过 3-gram 去重（阈值 0.6），否则学生会学到模板韵律而不是混读韵律。

**额外建议**：抽 **100 句**混读做独立 listening set，人工听"切换边界"（这是 UTMOS/CER 都测不到的）。CS-FLEURS `cmn-eng` 的 1,321 条即使不能用（NC），也可以拿来**比较你的生成文本的英文词位置分布**（句首/句中/句尾比例），避免模板偏差。

---

## B. 评测栈（本机可跑）

### B.0 先修一个会坑死人的环境问题

`~/.zshrc` 与 `~/.bash_profile` 里都有 `export HF_ENDPOINT=https://hf-mirror.com`。后果（实测）：

- `curl` 走 mirror **可以**下（12 s 测到 1.44 MB/s；直连 `huggingface.co` 的 LFS 会 302 到 `us.aws.cdn.hf.co`，实测只有 **58 KB/s**）；
- 但 `huggingface_hub` 1.5.x / 1.11.x 的 `snapshot_download()` 对 mirror **直接报错**：
  `FileMetadataError: Distant resource does not seem to be on huggingface.co` / `LocalEntryNotFoundError`（mirror 的 HEAD 响应缺 `x-linked-etag`，新版本 hub 会拒绝）。
  → `mlx_whisper.transcribe(..., path_or_hf_repo=...)`、`KModel(repo_id=...)`、`funasr` 的 HF 下载都会挂在这一步。

**三个可用解法（按推荐顺序）**：
1. **手动 curl 到本地目录**，然后传本地路径（`mlx_whisper` 的 `load_models.py` 里 `Path(path_or_hf_repo).exists()` 分支会直接读本地目录，实测有效）：
   ```bash
   mkdir -p ~/models/whisper-large-v3-mlx && cd ~/models/whisper-large-v3-mlx
   curl -L -C - -O https://hf-mirror.com/mlx-community/whisper-large-v3-mlx/resolve/main/weights.npz   # 3.08 GB
   curl -L -O https://hf-mirror.com/mlx-community/whisper-large-v3-mlx/resolve/main/config.json
   ```
2. 单次命令里覆盖 endpoint：`HF_ENDPOINT=https://huggingface.co hf download ...`（只适合小文件，大文件慢）；
3. 已经缓存过的模型加 `HF_HUB_OFFLINE=1`，彻底跳过 HEAD 查询（**实测对 Kokoro 有效**：`KModel(repo_id="hexgrad/Kokoro-82M-v1.1-zh")` + `HF_HUB_OFFLINE=1` 能直接用本地 37 GB 缓存跑起来）。

**重要补充（实测）**：mirror 只有在 `huggingface_hub>=1.0` 上才会炸。本机 `~/miniconda3/envs/whisper` 是 **`datasets 2.18.0` + `huggingface_hub 0.23.4`**，用它可以正常走 mirror：
```python
# 在 ~/miniconda3/envs/whisper 里实测成功（首行耗时 102 s，因为要逐个解析 587 MB 的分片）
ds = load_dataset("wikimedia/wikipedia", "20231101.zh", split="train", streaming=True)
next(iter(ds))     # -> {'title': '数学', 'text': '...', 'id': ..., 'url': ...}
```
→ **语料侧用 `whisper` env（hub 0.23），评测侧另建 `uv` venv（hub 1.x + mlx-whisper）**，两边不要混。若一定要用 `ai` env（datasets 3.6 + hub 1.5），就退回解法 1：`curl` 分片 + `load_dataset("parquet", data_files=[...])`。

**中文维基分片（想省流量就只下 1 个分片）**：`wikimedia/wikipedia` 的 `20231101.zh` 共 6 个 parquet（HF API 实测）：`train-00000` **587.1 MB**、`-00001` 263.6 MB、`-00002` **126.8 MB**、`-00003` 262.0 MB、`-00004` 256.7 MB、`-00005` 224.9 MB，合计 **1,721.1 MB**。只要 5,000 句中文时，**下 126.8 MB 那个分片就够**（约 10 万篇文章）：
```bash
curl -L -O https://hf-mirror.com/datasets/wikimedia/wikipedia/resolve/main/20231101.zh/train-00002-of-00006.parquet
```

---

### B.1 英文 WER：Whisper large-v3

**可行性**：**可以**。`mlx-community/whisper-large-v3-mlx` 权重实测 **3,083.5 MB**（fp16 npz；另 `-mlx-4bit` 1,946.7 MB、`whisper-large-v3-turbo` 1,614.0 MB）。3 GB 权重 + KV cache 在 32 GB 上毫无压力；M1 Pro 的 GPU 走 MLX/Metal。

**本机已装的东西**（实测 `~/miniconda3/envs/ai`）：`mlx-whisper 0.1.0`、`openai-whisper 20231117`、`mlx 0.31.0`、`sherpa-onnx 1.10.1`、`funasr 1.2.7`、`torch 2.8.0`、`modelscope 1.30.0`、`soundfile`、`librosa`。**`mlx_whisper` 0.1.0 没有 console script 入口**（`ls bin | grep mlx` 只有 `mlx_audio.*` / `mlx_lm.*`），只能用 Python API；`python -m mlx_whisper` 会报 `No module named mlx_whisper.__main__`（实测）。

**安装（干净环境，不污染 `ai` 环境）**：
```bash
cd ~/project/paradee-zh
uv venv .venvs/eval --python 3.12
uv pip install --python .venvs/eval/bin/python "mlx-whisper>=0.1.0" jiwer soundfile pypinyin opencc-python-reimplemented
# 备选（纯 C++/Metal，无 Python 依赖）：
brew install whisper-cpp        # 实测 brew 有 whisper.cpp 1.9.5 bottled
```

**跑法（Python API，注意 0.1.0 的参数名）**：
```python
import mlx_whisper
r = mlx_whisper.transcribe(
    "clip16k.wav",
    path_or_hf_repo="/Users/greener/models/whisper-large-v3-mlx",  # 本地目录或 HF id
    language="en",            # 中文用 "zh"；**直接作为 kwarg 传**（其余 kwargs 会进 DecodingOptions）
    verbose=None,
)
print(r["text"])
```
> ⚠️ 0.1.0 的坑（源码实读）：① 签名里**没有 `language` / `dtype` 形参**，末尾是 `**decode_options`，所以 `language="zh"` 可以、但 `decode_options={"language":"zh"}` 会报 `unexpected keyword argument 'decode_options'`；② **fp16 已经是默认**（`dtype = mx.float16 if decode_options.get("fp16", True) else mx.float32`），**不要传 `dtype=mx.float16`**（会报 `DecodingOptions.__init__() got an unexpected keyword argument 'dtype'`）；要 fp32 就传 `fp16=False`。网上很多示例写 `dtype=`，那是别的版本。

**whisper.cpp 备选**：
```bash
brew install whisper-cpp
curl -L -o ~/models/ggml-large-v3.bin \
  https://hf-mirror.com/ggerganov/whisper.cpp/resolve/main/ggml-large-v3.bin   # ≈3.1 GB
whisper-cli -m ~/models/ggml-large-v3.bin -l zh -f clip.wav -otxt -nt
```

**不推荐 `openai-whisper`**：PyTorch 版在 macOS 上只能吃 CPU（MPS 上 large-v3 有大量 fallback 算子），且 `wer.py` 用的 `"base"` 完全不够（Paradee v1.3 card 的数字是 large-v3 给的）。

**中文注意**：v1.3 card 原文（已抓取）：*"WER and CER are the share of words and of characters that Whisper large-v3 transcribes wrongly, in the voice's own language."* → 想和 v1.3 表格对数就必须 large-v3（turbo/CER 数值会好看一截，不可比）。另外 large-v3 相对 v2 的官方差异只有两条（card 原文）：输入 **128 mel bins**、新增 **粤语 language token**；中文/粤语是它相对 v2 提升最大的语言之一。

**实测（`mlx-community/whisper-small-mlx`，424 MB，用来先把整条链路跑通）**：
- 英文：94.3 s 的 Kokoro 英文 demo → **WER 4.78%**，wall 2.82 s，**RTF 0.030**；冷启动（含模型加载）4.3 s。
- 中文：6 句 5.2–7.1 s 片段，**RTF 0.062–0.092**。
- **关键发现：raw CER 33.33% → 归一化后 7.05%**（同一批音频、同一批转写！）。原因就是 whisper 中文输出的两个"假错误"：
  1. **输出繁体**：`今天下午3點,我們一起去公司樓下的咖啡店開會。` → `opencc t2s` 后与参考完全一致（CER 0%）；
  2. **数字写成阿拉伯数字**：`26度`、`10、30倍`、`3點` → 参考是「二十六度」「实时三十倍」，必须做数字↔汉字归一（`26→二十六`、`3→三`）。
  归一化后 3/6 句 CER = **0.00%**，剩下的是真错误：`一坐`→`一座`（同音）、`实时三十倍`→`十三十倍`（数字读法）、`feedback`→`费吧`（混读失败）。
  → **不做 opencc t2s + 数字归一，中文 CER 会虚高 4–5 倍**，这是中文评测第一号陷阱。

---

### B.2 中文 CER：三档方案（推荐 A）

| 方案 | 权重 | 依赖 | 实测/估计 | 适用 |
| --- | --- | --- | --- | --- |
| **A. sherpa-onnx + Paraformer-zh int8**（推荐主力） | **234 MB** tar.bz2（`sherpa-onnx-paraformer-zh-2023-09-14`） | 只有 `onnxruntime`，无 torch、无 funasr | **实测**：6 句 Kokoro 合成音频（5.25–7.08 s），**纯中文 5 句 CER = 0.00%**，RTF **0.015–0.018**（≈ 55–65× 实时，4 线程 CPU） | 逐句 CER 主力，快、轻、稳 |
| **B. SenseVoice-small（funasr）** | **936.3 MB** `model.pt`（HF API 实测） | `torch` + `torchaudio` + `funasr`（ai 环境已全有） | 官方 card 的 benchmark 是**图片**，取不到数字；card 声称中文/粤语优于 Whisper。非自回归，官方称 10 s 音频 70 ms | 第二意见 / 混读 / 情感事件；license 不是标准 OSI（`license: other` → `FunASR MODEL_LICENSE`） |
| C. funasr Paraformer-zh（原始） | **880.5 MB** `model.pt`（`funasr/paraformer-zh`，apache-2.0） | torch | 同 A 的模型、torch 版，慢、重 | 只在需要 funasr 生态（时间戳、热词）时用 |
| D. sherpa-onnx SenseVoice int8 | 1,048 MB | onnxruntime | 同 B 的 ONNX 版 | 想同时要 SenseVoice 语义 + 免 torch |

**实测命令（A，`/tmp/dataeval` 里已跑通）**：
```bash
cd ~/project/paradee-zh && mkdir -p models && cd models
curl -L -O https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-paraformer-zh-2023-09-14.tar.bz2
tar xf sherpa-onnx-paraformer-zh-2023-09-14.tar.bz2        # 234 MB → 解出 model.int8.onnx + tokens.txt
```
```python
import sherpa_onnx, soundfile as sf
rec = sherpa_onnx.OfflineRecognizer.from_paraformer(
    paraformer="models/sherpa-onnx-paraformer-zh-2023-09-14/model.int8.onnx",
    tokens="models/sherpa-onnx-paraformer-zh-2023-09-14/tokens.txt",
    num_threads=4, sample_rate=16000, feature_dim=80, decoding_method="greedy_search")
s = rec.create_stream(); s.accept_waveform(16000, sf.read("clip16k.wav")[0].astype("float32"))
rec.decode_stream(s); print(s.result.text)
```
> GitHub Releases **实测可下**（本项目所有 sherpa-onnx 权重都是从这里下的，带宽正常）——和 `raw.githubusercontent.com` 的 1.9 KB/s 形成对比，**优先用 GitHub Release 资产**。

**实测发现的两个必须知道的点**：
1. **逐句 vs 整段差别巨大**：88.9 s 的整段 demo 音频一次解码 → **CER 20.47%**（末尾还被截断），同样内容的 6 句逐句解码 → **CER 3.21%**（其中 5 句纯中文 0.00%、唯一的混读句 15.15%）。**结论：评测必须一句一个 wav，禁止整段解码。**
2. **Paraformer-zh 对句内英文很差**：`这个功能我 check 一下 latency，十分钟后给你 feedback。` → 转成 `...我 check 一下 latency 十分钟后给你 fee 吧`，CER 15.15%。**混读句的 CER 不能只看这个模型**，要配 Whisper large-v3（`language="zh"`）+ 单独的英文词 recall（见 §A.3 的 gate 3）。

**中文 CER 归一化（必须自己写，jiwer 直接用会错）**：
```python
import re, opencc
cc = opencc.OpenCC("t2s")
def norm_zh(s):
    s = cc.convert(s)                                  # 繁→简
    s = s.lower()
    s = re.sub(r"[\s，。、！？；：“”‘’（）《》【】…—·,.!?;:\"'()\[\]-]", "", s)  # 去标点空白
    return s
# CER = 字符级 Levenshtein(norm_zh(ref), norm_zh(hyp)) / len(norm_zh(ref))
```
jiwer 的 `wer` 可以喂 "字符列表"，但它的默认 tokenizer 按空格切 → 中文整句会被当成 1 个 token，**必须先 `list(s)`**。

---

### B.3 UTMOS（utmos22_strong）与 NISQA

**核心问题**：仓库 `scripts/utmos.py` 用的是 `torch.hub.load("tarepan/SpeechMOS:v1.2.0", "utmos22_strong")`，而 `torch.hub` 要从 GitHub 拉代码+权重。**本机实测**：`raw.githubusercontent.com` **1.9 KB/s**、`github.com` 302 到 release 后 **0 B/s**，`torch.hub.load` 跑了 >10 min 没完成（已 kill）。→ **这条路在本网络下不可用。**

**推荐替代（ONNX，无 torch）——已实测跑通**：HF 上有人把 utmos22_strong 导成 ONNX：
```bash
cd ~/project/paradee-zh/models
curl -L -o utmos22_strong.onnx \
  https://hf-mirror.com/TigreGotico/utmos-onnx/resolve/main/utmos22_strong.onnx   # 411.5 MB（HF API 实测）
```
**实测契约**（`onnxruntime 1.17.0`，`CPUExecutionProvider`）：
- 输入 **1 个**：`wave`，`['batch','time']`，`tensor(float)`，**16 kHz 原始波形**（不是 mel/fbank，直接喂 `sf.read(...,'float32')` 的一维数组 `[None, :]`）；
- 输出 **1 个**：`mos`，`['batch']`；
- 不需要 tokenizer、不需要 wav2vec2 代码，**整个 UTMOS 只需 onnxruntime**（这点对 Mac 非常关键）。

```python
import onnxruntime as ort, numpy as np
s = ort.InferenceSession("models/utmos22_strong.onnx", providers=["CPUExecutionProvider"])
mos = float(s.run(None, {"wave": x16k[None, :].astype(np.float32)})[0][0])   # x16k = 16 kHz 单声道
```

**实测运行时间**：5–7 s 的 clip **0.23–0.34 s/条**（单线程 CPU），**200 条 ≈ 110 s（约 2 分钟）**——完全不是瓶颈。24 kHz 的 Kokoro 输出**必须重采样到 16 kHz**（我同时跑了 24 k 和 16 k，分数差 < 0.04，但为了可复现统一走 16 k）。

**实测中文分数（重要）**：Kokoro-82M-v1.1-zh 的 `zf_001` 读 6 句中文，UTMOS = **3.37 / 3.46 / 3.62 / 3.69 / 3.81 / 4.17，均值 3.69**；同一模型英文 demo 94 s 整段 3.73、另一中文音色 `zm_010` 88.6 s 整段只有 **2.63**。→ 两个结论：① **UTMOS 对中文系统性偏低**（v1.3 card 里 Kokoro 英文是 4.38–4.52，中文教师只有 3.4–4.2），所以**绝对分无意义，只能同句同音色对比学生 vs 教师**；② **长音频会把分数拉低**（88 s 整段 2.63–3.73，同一模型 5–7 s 片段 3.4–4.2），**评测必须用 3–10 s 的逐句片段**。

**更省事的备选**（保留 torch）：`uv pip install --python .venvs/nisqa/bin/python nisqa`（PyPI `nisqa 2.0.post2`）——但它的依赖是**硬 pin**：`torch==2.2.1`、`torchvision==0.17.1`、`librosa==0.10.1`、`pillow==10.2.0`，和 `ai` 环境的 `torch 2.8` 冲突 → **必须独立 venv**。NISQA 的默认权重也是从 GitHub 下载的（同样会卡），需要预先放到本地再改 `predict.py` 的路径。若只是想复现 v1.3 表格里的 NISQA 列，可以同样找 ONNX 版本（HF 上有 `TigreGotico/nisqa-onnx`，本次未验证）。

**中文 caveat（这条有官方原话，直接引用）**：Paradee v1.3 的 model card 原文：
> *"UTMOS and NISQA are neural networks that predict how natural and how clean a clip sounds, on a scale of about 1 to 5. Both were trained mostly on English ratings, so for Hindi, French and Spanish their scores only mean something next to Kokoro's."*

→ **中文 UTMOS 只能做"学生 vs 教师"的相对比较**（同句、同音色，差 ≤0.15 作为 v1.3 的基准），**不能当作绝对音质分**。对中文它还特别不敏感于 2–8 kHz 的金属感/嗡嗡声（论文里 UTMOS 只差 0.13 就漏报了），所以**中文最终裁决必须靠人耳抽检 + CER + 声调检查**。

**200 clip 的运行时间（估算，需按实测校准）**：单条 ~5–8 s 音频，UTMOS 是小模型（~30 M 参数级），CPU 推理单条 **~0.1–0.3 s** 量级 → **200 条 < 1 分钟**（不含模型加载，ONNX session 加载 411 MB 约 1–2 s）。这个量级**不构成瓶颈**；真正的时间成本在 Whisper large-v3（见下）。

---

### B.4 说话人相似度（student vs teacher 同句）

| 方案 | 权重 | 安装/依赖 | 实测 | 评价 |
| --- | --- | --- | --- | --- |
| **3D-Speaker CAM++（`3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx`）** | **28 MB** | `sherpa-onnx`（已在 `ai` 环境；pip 装亦轻） | **实测**（本次）：同音色不同文本 cos **0.913（zf_001）/ 0.933（zm_010）**；跨音色（zf_001 vs zm_010）**0.325** | ✅ **首选**：中文+英文联合训练、ONNX、CPU 秒级、28 MB |
| 3D-Speaker ERes2NetV2 | 71 MB | 同上 | 未测 | 更准一档，备选 |
| WeSpeaker zh-cnceleb ResNet34 | 27 MB | 同上 | 未测 | 中文域，备选 |
| Resemblyzer | ~50 MB（torch） | `pip install Resemblyzer`（**依赖 `webrtcvad`，需要编译 C 扩展**）+ torch | 未测 | 跨语言可用，但是 **VoxCeleb 英文**训练的、2021 年的老 GE2E；只作交叉验证 |
| WavLM / ECAPA（speechbrain） | 300 MB+ | speechbrain + torch | 未测 | 太重，且 speechbrain 与新版 torch 偶有兼容问题，**不建议** |

**关键实测提醒（会影响验收阈值）**：CAM++ 上**同一个人说不同句子就已经只有 ~0.92**，所以计划里"对教师同句 ≥ 0.95"是个**很紧**的阈值——它要求的是"同句同音色"（文本相同 → 韵律/时长一致），这个 0.95 是可达的，但**必须报告 baseline**：同时给出"教师自己同句 vs 教师另一句"和"学生 vs 教师同句"两个数，用**相对差值**判断（例如学生/教师 ≥ 0.97 × 教师自相似），否则换模型就换结论。

```python
import sherpa_onnx, soundfile as sf, numpy as np
cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model="models/campplus.onnx", num_threads=2)
ex = sherpa_onnx.SpeakerEmbeddingExtractor(cfg)
def emb(p16):
    st = ex.create_stream(); st.accept_waveform(16000, sf.read(p16)[0].astype("float32")); st.input_finished()
    return np.array(ex.compute(st))
cos = lambda a, b: float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))
```

---

### B.5 中文特有：声调错误 / 倒字检查

**先说不行的做法**：**ASR 文本测不出倒字**。Paraformer/SenseVoice/Whisper 的输出是**汉字、不带声调**；`英特尔/因特尔` 这类同音字错误在文本层面和真错字无法区分。任何"用 CER 看声调"的说法都是错的。

**三层可落地的检查（成本递增）**：

1. **拼音级 CER（pinyin CER，最便宜，能区分"同音错字"vs"真错"）**
   ```python
   from pypinyin import pinyin, Style          # pip install pypinyin (MIT, 0.55.0)
   def py(s): return [x[0] for x in pinyin(s, style=Style.NORMAL, errors="ignore")]  # 无声调音节
   def py_tone(s): return [[x[0], x[1]] for x in pinyin(s, style=Style.TONE3, errors="ignore")]  # ('ni3')
   ```
   - 把 ref 和 hyp 都转**无声调拼音**算**音节级 CER**：这个数字和字符 CER 的差 = "同音字混淆量"。**声调错误不会体现在这里**（这正是它的用途：把"字形差异"和"读音差异"分开）。
   - 把 ref/hyp 都转**带调拼音**再算**声调序列错误率**：因为 hyp 的声调是从**转写出来的汉字反查**出来的，所以它测的是"系统读错导致 ASR 写成另一个字"的间接信号——**不是真声调检测**，但作为"高置信度异常告警"很有用。

2. **教师 F0 作参考的逐音节声调比较（真正能测倒字）** —— 这是本项目最大的优势：训练的 teacher shard 里**已经有每句教师的 F0 与时长**（`gen_teacher.py` 存了 `F0`、`N`、`pred_dur`、`t_en`）。
   - 对学生输出用**能量/VAD 切成音节**（或直接用学生文本端的预测时长 + 教师对齐 `alignment()`），得到每个字的 F0 轮廓；
   - 对每个字取 F0 的**三点/五点斜率特征**（起点/中点/终点，log-F0 z-score 到该句均值），按普通话五调模板分类：阴平（平）、阳平（升）、上声（降升/低）、去声（降）、轻声（短+弱）；
   - 与 ref 句的**教师同字轮廓**比较（同句 → 同字一一对应），统计**声调不一致率**。上声（214）在连续语流中会变调（半上/阳平化），**必须按变调规则或用教师参考做"变调不变"比较**（这也是为什么用教师参考比自己写规则靠谱）。
   - 工具：`praat-parselmouth`（PyPI 0.4.7，**有 macOS arm64 wheel**，实测 PyPI 元数据）、`crepe`/`torchcrepe`（更准但重）、或直接用 `librosa.pyin`（已在环境里，慢但够用）。
3. **人工抽检（最终裁决）**：`1000` 句里抽 `50` 句、3 人盲听，只回答"有没有字读错/声调错"，目标 **≤1%**。这条不能省——论文里 UTMOS 对 2–8 kHz 噪声只差 0.13 也漏了。

**另外可加的两个中文专项**：
- **多音字专项集**：`行/银行 vs 行走`、`重/重要 vs 重复`、`了/le vs liao`、`的(de) vs 目的(di)`、`和(he) vs 暖和(huo)`，各 20 句，人工确认 G2P 正确。这类错误 `misaki[zh]`（jieba+pypinyin）会有，且学生会照抄教师——**必须在语料筛选阶段就剔掉 G2P 出错的句子**（用 G2P 的拼音序列里多音字的读音和词典对照）。
- **儿化/轻声**：`一点儿`、`事儿`、`知道` 的轻声；教师 v1.1-zh 是专业女声，轻声自然，学生容易"字字重读"——用人耳在混读/口语子集上抽检。

---

### B.6 评测预算（8 音色 × 200 held-out 句）

| 步骤 | 单条耗时（实测/估计） | 8 音色 × 200 = 1,600 条 |
| --- | --- | --- |
| 生成 wav（学生，ONNX int8） | 实时 62× → 6 s 音频 ~0.1 s | ~3 min |
| Paraformer-zh CER（RTF 0.016） | ~0.1 s | ~3 min |
| Whisper large-v3 WER/CER | **待实测**（fp16，M1 Pro 估计 RTF 0.15–0.4，6 s 音频 1–2.5 s） | **30–70 min** |
| CAM++ 相似度 | ~0.05 s | < 2 min |
| UTMOS（ONNX/NISQA） | ~0.1–0.3 s | < 5 min |
| **合计（一轮全量）** | | **约 45–90 min**，瓶颈是 Whisper |

> 提速技巧：Whisper 只跑 **2 个音色 × 200 句** 做 WER/CER（v1.3 的做法就是每音色 200 句；你要 8 音色的话，先跑中英各 1 个音色，其余音色只跑 UTMOS+CAM++）。`mlx_whisper.transcribe()` 一次只接受**一个**音频（`str | np.ndarray | mx.array`，没有 list 入参，CLI 才支持多文件），所以并行只能靠 `multiprocessing` 起 2–3 个进程（32 GB 内存够：3 GB 权重 × 3 + KV cache）。

**教师合成语料本身的耗时（实测，决定 M2 阶段预算）**：Kokoro-82M-v1.1-zh 在**本机 CPU** 上 **7.5× 实时**（46.8 s 音频 / 6.21 s wall，平均 0.78 s/句，6 s 句）；**MPS 反而更慢**（4.5×，1.29 s/句）——小模型被 kernel launch 开销吃掉，**合成语料请用 CPU 多进程**（同时这也符合论文要求：波形必须在 CPU 上重渲染）。20,500 句 × 5.5 s ≈ 31 h 音频 → **单进程约 4.2 h，4 并发约 1.2 h**。

---

## C. 风险清单（按严重度）

| # | 风险 | 证据 | 缓解 |
| --- | --- | --- | --- |
| 1 | **中文语料的"数字/多音字/繁简"会直接变成 CER 和听感问题**，而且教师会照抄 | 实测 wikitext 29% 含数字；zhwiki 抽样篇内繁简混排；misaki[zh] 依赖 jieba 分词，多音字会错 | 语料阶段先做 `opencc t2s` + `cn2an` + 多音字白名单；**G2P 拼音序列入库前先自检**；抽 100 句人耳确认 |
| 2 | **混读没有干净语料，纯合成句会让"切换边界"过拟合模板** | CS-FLEURS cmn-eng 仅 1,321 句且 NC；SEAME 走 LDC；TALCS 本次查不到 | 2,400 模板 + 1,600 LLM；英文词位置三种分布；同模板 ≤3 条；100 句独立 listening set；若接受 NC，用 CS-FLEURS 文本做分布对照 |
| 3 | **评测栈里两个默认路径在本网络下不可用**：`torch.hub` 拉 UTMOS（GitHub 1.9 KB/s）、`hf_hub` 拉 Whisper（mirror + hfhub 1.x 不兼容） | 均实测复现 | 权重全部走 `hf-mirror.com` 的 curl 或 GitHub **Releases**（实测正常）落到 `~/models/`，代码里优先传**本地路径**；UTMOS 用 ONNX 版 |
| 4 | **UTMOS/NISQA 对中文只能相对比较** | v1.3 card 官方原话（"trained mostly on English ratings"） | 只报"学生 vs 教师"同句差；中文绝对质量靠 CER + 拼音/声调 + 人耳 |
| 5 | **长句教师 rushing**：v1.1-zh 在 >83 token 开始线性减速，>183 token 明显 | `samples/make_zh.py` 的 `speed_callable` 实测存在 | 语料硬上限 45 字；合成时套同一个 `speed_callable`；> 45 字的句子直接丢弃 |
| 6 | **说话人相似度阈值会被模型换掉** | 实测 CAM++ 同人不同句 = 0.913/0.933，跨人 0.325 | 同时报 baseline（教师自相似），用相对值；固定一个 embedding 模型不再换 |

## D. 未验证 / 需要补做的项

- `mlx-whisper large-v3` 在本机的实测 RTF：权重仍在下载（mirror 带宽 ~0.4–1.4 MB/s，3.08 GB），**完成后补测**；命令与 `dtype=mx.float16` 已就绪。
- UTMOS ONNX 的输入特征契约（`export_utmos.py` 抓取返回空）：需 `onnxruntime` 打印 input shape 后用 1 条已知分数的公开音频（如 VCTK 样例）对拍。
- `gutendex.com`（Gutenberg 中文书目 API）本次请求超时，未验证；建议改用 Wikisource API 按分类抓取。
- SenseVoice-small 在 macOS arm64 + torch CPU 上的实际 RTF（权重 936 MB 未下载）；sherpa-onnx 的 SenseVoice int8 ONNX 版（1,048 MB）是更可控的替代。
- `funasr` 在本机能否顺利下载 modelscope 权重（`~/.cache/modelscope` 目录不存在，未测试）。

## E. 已在本机跑通的脚本（可复用）

- `/tmp/dataeval/gen_tts.py`：用本地缓存的 Kokoro-82M-v1.1-zh（`HF_HUB_OFFLINE=1`）生成测试句 + 同/异音色探针音频；
- `/tmp/dataeval/bench_zh_asr.py`：Paraformer-zh int8 整段 CER/RTF；
- `/tmp/dataeval/bench_cer_spk.py`：逐句 CER + CAM++ 相似度（就是 §B.2/B.4 的实测来源）；
- 以上脚本是一次性验证用，正式评测建议直接改 `vendor/paradee/training/scripts/wer.py`（加 `--lang zh --model large-v3`）+ 新增 `cer_zh.py`，复用其 `norm()` 之外的路径。

---

## F. M0.6 实测：中文音色 A/B（2026-11-13，脚本 `scripts/voice_ab.py` + `scripts/asr_zh_cer.py` + `scripts/utmos_score.py`）

**探针集**：固定 20 句（陈述/疑问/数字日期/成语/儿化/多音字/句内英文/情绪/书面语），全部 <200 音素不触发分块。
**候选**：`zf_001 zf_002 zf_003 zf_017 zf_021 zm_010`，每音色 20 句 = 120 条 wav（`out/voice_ab/<voice>/00..19.wav`）。
**评测**：Paraformer-zh int8 逐句 CER（`ref` 先过 `cn2an(an2cn)`）、UTMOS22-ONNX、自相关基频稳定性。

| 音色 | CER | 满分句 | UTMOS | 正文速率 | F0 均值 | F0 std | jitter | voiced |
|---|---|---|---|---|---|---|---|---|
| `zf_001` | 0.77% | 19/20 | 3.694 | 4.42 字/秒 | 289 Hz | 3.95 st | 0.076 | 0.70 |
| `zf_002` | 1.17% | 18/20 | **4.106** | 3.86 | 250 Hz | 4.60 st | **0.070** | 0.75 |
| `zf_003` | 1.44% | 18/20 | 4.016 | 3.80 | 254 Hz | 5.22 st | 0.084 | 0.71 |
| `zf_017` | 0.38% | 19/20 | 3.046 | 3.99 | 324 Hz | 3.92 st | 0.085 | 0.75 |
| `zf_021` | **0.00%** | **20/20** | 3.357 | **4.51** | 268 Hz | 4.21 st | 0.079 | 0.67 |
| `zm_010` | 1.44% | 18/20 | 3.646 | 4.34 | 216 Hz | 9.44 st | 0.203 | 0.56 |

> **后续（2026-11-13 晚，追加不改写本节）**：本节"6 音色 × 20 句平滑料 → 定 `zf_001`"的结论被
> "16 音色 × 10 句难料 + 6 音色 × 20 句平滑料"复测推翻，D3 最终改为 **`zf_002`**（见 ROADMAP D3、
> AGENTS §8.2、`out/voice_screen*/`）。上表所有数字保持 `zf_001` 时期原样；新文档引用 `+0.49/+0.42`
> 时**不得**指向本节（本节只有 +0.41，且无难料集）。

**结论：D3 定 `zf_001`**（保持计划默认）。三条理由：① 它是模型卡 `samples/HEARME_zf_001.wav` 的官方展示音色（策展先验）；② 两条客观轴上都居中（CER 第三、UTMOS 第三），是稳健解；③ 6 个候选 CER 全 ≤1.5%，**相对 8% 验收线毫无区分度**，差异是"350 字里错 1–2 字"的噪声量级。`zf_002` 记为**自然度备选**（UTMOS 高 0.41），`zf_021` 记为**清晰度备选**（CER 0）。最终裁决权留给人耳：`out/voice_ab/montage_same_sentence.wav`（同句 6 音色顺序 zf_001,zf_002,zf_003,zf_017,zf_021,zm_010）+ 每音色 5 句 montage。

**本次 A/B 顺带确认/推翻了四件事**（都会影响后续阶段）：

1. **教师每条音频带固定 0.30 s 头部 + 0.76 s 尾部近静音**，且 `len(audio) == 600*F` **严格成立**（实测两条英文：60600/60600、45000/45000）→ 这是时长模型给 `.`/EOS 真帧，不是 iSTFT 长度伪影，**不能靠裁剪搬运**。影响：(a) 语料的"字/秒"门必须按**正文**（能量裁剪后）算，实测正文速率 3.80–4.51 字/秒，全部落在 3.2–6.8 内，而按整文件算只有 3.07–3.49，会误判；(b) 24k 句语料的真实音频约 45 h（正文 ~35 h + 静音 ~10 h），磁盘预算按 45 h 算；(c) 端侧产物会继承这 ~1 s 静音，部署时在推理侧裁剪即可。
2. **CER 的参考文本必须先过 `cn2an.transform(text,'an2cn')`**：`ZHG2P.__call__` 第一步就是 `cn2an.transform(text,'an2cn')`，所以 "2024" 读作"二零二四"。用原始数字做参考会让**所有**音色在同一句上凭空多 14.3% CER。修正后 zf_021 从 1.4% 掉到 0.00%。→ 评测脚本必须记录"G2P 实际读的那段文本"，而不是用户输入。
3. **Paraformer-zh 对句中英文确实不可用**：`Colourful` → `color风`（21.1% CER），且 6 个音色里 4 个都错在同一处 → 混读桶的 gate 必须用 Whisper large-v3 + 英文词召回，不能看 Paraformer（与 §B.2 一致，这里给出量化复现）。
4. **中文教师实测吞吐 6.15–7.64× 实时（含 G2P，CPU，逐句）**，比方案 §2.4 记录的 2.74× 高得多（那次含冷启动/jieba 初始化）。→ M2 的 45 h 音频单进程约 **6–7.5 h**，4 进程约 **2 h**，仍在预算内但应按 6× 而非 7.5× 规划。

**§D 中两条"未验证"已解决**：UTMOS ONNX 的输入契约 = `wave float32[batch,time] @16 kHz`（原始波形，无需特征）、输出 `mos float32[batch]`，实测 0.23 s/条（4 线程）；Paraformer-zh int8 与 CAM++ 权重已从 GitHub Releases 落到 `models/eval/`（234 MB + 28 MB）。

---

## G. 人耳抽检反馈的量化归因（2026-11-13，用户听感 + 本机实测）

用户听完 `out/voice_ab/montage_same_sentence.wav` 后指出：① 六个中文音色确实不同、中文可懂，但**分词感不对**（"会议定在下周三下午3点"听起来像"会议 | 定在下 | 周三下午3点"）；② 英文自然，但**中文和混读样本不够自然**；③ `montage_pairs.wav` 的 student/teacher 交替能听出来（符合预期）。

### G.1 分词感：是 jieba 的锅，但**不能靠裁帧修**

`scripts/gen_teacher_multi.py` 用的 `misaki.zh.ZHG2P` 先 `jieba.lcut` 再逐词转注音，词间插 `/`。实测该句的分词是：

```
会议 | 定 | 在 | 下 | 周三 | 下午 | 三点 | ， | 地点 | 是 | 十二楼 | 的 | 会议室 | 。
```

**"定|在|下" 被切成三个单字词**（"定在下"是常用组合，jieba 的通用词典没有覆盖这种上下文）→ 模型在每处 `/` 插入一个弱边界，听感就是"会议｜定在下｜…"。

量化（`zh` 冒烟 300 句、26,665 个 token）：

| 项 | 值 |
|---|---|
| `/` token 占比 | **12.0%**（3,201 个） |
| `/` 占用的音频时长 | **8.8%**（169 s / 1922 s） |
| 单个 `/` 的平均帧数 | 2 帧 = **50 ms** |
| `/` 帧的能量 | 中位 RMS = 语音帧的 **29.5%**（−36 dBFS vs −25.4 dBFS），p90 达 103.9% |
| 标点（`,` `.`）帧的能量 | 语音帧的 **0.1%**（−0.1%），95% 接近纯静音 |

→ **关键结论：`/` 帧不是静音，是承载前后音节尾音/起音的真实声学内容，裁掉会造成断音，不能用来"消掉停顿"**（原本设想的"删 `/` 帧"方案实测否掉）。真正的原因在**切词粒度**：jieba 过分割。

**可行的三条路（按成本排）**：

| 方案 | 做法 | 成本 | 风险 |
|---|---|---|---|
| A 不动（当前） | 忠实蒸馏教师的韵律上限 | 0 | 学生继承同样的切词感 |
| B 推理期合并过分割词 | `paradee_zh.py` 里对 `ps` 做"单音节词并入相邻词"再送模型 | 半天 + 1 次 A/B | 训练/推理分布轻微漂移；只影响韵律不影响可懂度 |
| C 换分词器重造语料 | pkuseg/LTP 或自定义词典 | **重合成 24k 句 ≈3.9 h** | 收益不确定，且端侧也要换分词器才一致 |

**本轮决定：先走 A**（M2 已跑 40%，重造语料代价大且收益未证），把 B 记为 M5 的推理期 A/B 项（那时才有学生可测）。证据：`.tmp/bench/diag_prosody.py`、`.tmp/bench/diag_slash.py`、`.tmp/bench/diag2.py`。

### G.2 "中文不如英文自然"：主因是教师本身，不是管线

同一批 60 句/桶、同一 ASR/UTMOS 设置下的**教师**（即蒸馏天花板）：

| 桶 | UTMOS 均值 | 中位 | 区间 | 教师 CER（Paraformer，`an2cn` 归一化后） |
|---|---|---|---|---|
| en（v1.0 `af_heart`） | **4.524** | 4.527 | 4.441–4.568 | 14.40%（Paraformer 对英文不可用，仅记录） |
| cs（v1.1-zh `zf_001`） | **3.832** | 3.844 | 3.393–4.217 | 10.55%（句内英文被转成汉字，同 §B.2） |
| zh（v1.1-zh `zf_001`） | **3.540** | 3.585 | 2.929–4.093 | **6.33%**（中位 4.45%） |

→ 中文比英文低 **0.98 MOS**，这是 Kokoro-82M-v1.1-zh 自身的水平：模型卡明说它只是"一次短训练加进 100 个中文说话人"（120 A100 小时，而 v1.0 是 500 小时）。**学生的质量上限 = 教师**，所以"中文不够自然"在纯蒸馏路线里基本无法超越，能做的只有逼近教师。

顺带一个**自纠**：我第一次算教师 CER 时忘了 `cn2an`，zh 得到 15.01%；按 AGENTS #12 归一化后是 **6.33%** —— 差的 8.7 pp 全部来自"2012年"这类数字（参考是阿拉伯数字、ASR 转成中文数字）。这条再次印证 #12 不是可选项。

### G.3 对 G3 门限的影响（必须写进验收口径）

- 教师 zh CER 在这些**维基长句**上就有 6.33%（专名、数字、生僻词是主因，不是合成错误）。所以 `CER ≤ 8%` 这条绝对门**只对"学得和教师一样好"有 1.7 pp 余量**，实际验收要**同时看相对值**（学生 − 教师 ≤ 2 pp）。
- 混读桶的 CER 用 Whisper 测（Paraformer 对句内英文无效），英文词召回用相对门（教师基线 0.75，见 [m1-code-evidence](m1-code-evidence.md) §8）。
- 中文自然度只能做"学生 vs 教师同句"的相对比较；绝对 UTMOS 3.54 是教师的天花板，不是我们的失败。

### G.1b 方案 B 的实测：合并过分割单字词，效果"有但不神"

`scripts/zh_seg.py` 的 `merge_single_syllable_runs()` 把连续单音节词按 ≤3 音节合并（`会议/定/在/下/周三` → `会议/定在下/周三`），音素符号一个不改、只删 `/`。用**同一教师**合成 6 句（用户点出的那句 + 从语料里挑单字词占比最高的 5 句）做 A/B（`out/listen/seg_ab/`，`pair_<i>.wav` = 先 A 后 B）：

| 指标 | A（jieba 原样） | B（合并） | 变化 |
|---|---|---|---|
| `/` 分隔符（句均） | 10.5 | 7.7 | **−27%** |
| 单音节词（句均） | 6.8 | 2.0 | −71% |
| 音频时长（句均） | 5.04 s | 5.07 s | **+0.5%（几乎不变）** |
| 能量凹陷数 / 秒 | 1.58 | 1.47 | **−6.8%** |
| UTMOS | 3.7292 | 3.7452 | +0.016（噪声级） |

**判读**：`/` 的 50 ms 并不是"丢掉的静音"，合并后模型把这部分时长**重新分配给了相邻音节**（总时长不变），所以收益是"弱边界更少、能量凹陷更少"，幅度只有 7% 量级——**听感差异需要人耳裁决，指标不足以定论**；UTMOS 对这层韵律变化完全不敏感（这正是方案 §10 反复强调"最终裁决必须靠人耳"的又一例）。

**因此本轮决策不变（走 A：忠实蒸馏）**，但把 `scripts/zh_seg.py` 留在库里：M5 拿到学生之后，用同一个函数在推理期做 A/B（`--merge-seps` 一行开关），届时用人耳 + CER + 相对 UTMOS 三者一起判。若确认有效，再造 M6 的语料（或直接在推理期固定下来）。

## H. 教师自身的**混读上限**复测（2026-11-13 19:25，换 `zf_002` 后，n=40）

用户最初的抱怨里"中文 + 混读质量不高"最需要一条基准线：**教师自己的混读音频在评测栈下能拿多少分**。
学生只做相对比较，所以这个数就是 G3 的分母。

做法：从已完成的 `cs_zf_002__p0` 取前 40 条教师音频 → wav + manifest（`ref` 原文 + `ref_norm` 过
`cn2an`，AGENTS #12）→ `~/miniconda3/envs/ai/bin/python scripts/whisper_cs.py`（Whisper large-v3）。
脚本 `scripts/whisper_cs.py`；数据落 `.tmp/bench/cs_ceiling/teacher.json`。

| 指标 | 教师（`zf_002`，n=40） |
|---|---|
| 中文 CER 均值 | **9.14%**（median 更低，p90 22.4%） |
| 英文词召回均值 | **0.75** |
| 全召回句数 | 26 / 40 |
| 漏掉的英文术语总数 | 17 |

**判读（重要，影响 G3 口径）**：

1. **CER 9.14% 不是标点/大小写造成的假象**——`norm_zh()` 已 `lower()` + 去掉全部标点、只留 CJK 与
   字母数字（`asr_zh_cer.py:33-38`）。所以这是 Whisper 在读混读句时的真实识别差异（中文同音字 +
   英文术语拼写），例如参考"上午先过 LLM"被转成"上午仙果LLM"。
2. **它无法区分"教师发音不好"和"ASR 认不出"**——所以**只能作相对基准**，不能当绝对质量分。这正是
   方案 §10 反复强调"混读最终要人耳"的原因。
3. **召回 0.75 与此前 M0 记录的教师基线一致**（`AGENTS §8` 早前记为 0.75）；漏掉的 17 个词以**句末
   术语**为主，说明"句末英文词被吞"是教师层的行为，不是学生的发明。
4. **对 G3 的含义**：`student CER ≤ teacher + 2 pp` 在 cs 桶上的实际门槛是 **≈11.1%**，比"8% 绝对
   CER"宽松得多；英文召回门槛是 `≥ 0.75 - 0.05 = 0.70`。验收时必须按这个相对口径看，否则会把
   教师自身的混读缺陷算到学生头上。

### G.4 P3 定论：**推理期合并单音节段 = 不启用**（2026-11-14，学生 + 导出的 ONNX）

G.1b 只在**教师**上测过、且那 6 句是"单字词最密"的专门挑法（分隔符 −27%），当时明确写了
"指标不足以定论，最终靠人耳"。现在学生和 ONNX 都有了，用 `scripts/seg_ab.py` 做两套样本：

| 样本 | 合并作用量（删掉多少 `/`） | dip_frac | 平滑度 | F0 连续性 | CER | 判定 |
|---|---|---|---|---|---|---|
| **代表性**（`data/sents/zh.json` 前 60 句） | **−4.9%** | −0.5% | −0.3% | −0.1% | +0.26 pp | **INCONCLUSIVE**（作用量不足） |
| **单字词富集**（单字词占比 top-53，均值 0.777） | **−24.1%** | 0.0% | −3.4% | **+15.2%（更差）** | **+0.62 pp（更差）** | **DISABLE**（−24% 作用量下无一门变好） |

**结论：推理期合并不启用。** 两个独立理由，任一条都足够：

1. **代表文本上作用量太小**：真实中文里合并只删掉 **4.9%** 的分隔符（G.1b 的 −27% 是富集样本上的数），
   收益上限被作用量本身限死，且低于本工具 0.5 pp 的 CER 噪声地板。
2. **作用量足够时反而变差**：在 −24% 的样本上，`energy_dip` 0.0%、平滑度 −3.4%、**F0 连续性 +15.2%**、
   逐对方向一致性 47%（< 60%）、**CER +0.62 pp**。没有任何一门变好。

**为什么与 G.1b 的教师结论相反**（教师侧 dip 数 −6.8%）：第一性原理上是可预期的——
学生的文本端是**在标准 G2P 输出的音素串上训出来的**（jieba 词边界），推理期把 `/` 删掉等于把输入
挪到训练分布之外；教师是自回归地"预测自己的时长/韵律"，对分隔符的依赖方式不同。
**推论：若确实想要更少的弱边界，必须在语料侧就合并（重训文本端），不能只在推理期动字符串。**

**方法论侧的两个修正（都已修进 `seg_ab.py`）**：
- 新增 `merge_has_effect` 前置门（默认要求删掉 ≥10% 的分隔符）。**作用量不足时判 INVALID → INCONCLUSIVE，
  而不是让噪声把结论推成 DISABLE**——否则就是"从空实验里得出自信结论"。
- 修 `seps/sent` 打印：`summarize()` 给的本来就是"句均"，之前又除以 n，把 9 个分隔符/句显示成 0.2，
  让人误以为两臂相同（证据：`out/reports/seg_ab_repr/report.md`、`seg_ab_single/`）。
