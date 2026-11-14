# 教师中文 G2P：jieba 决定什么、pypinyin 决定什么

只读考古，2026-11-14。对象是 venv 里的 misaki 0.9.4（`zh.py`/`zh_frontend.py`/`tone_sandhi.py`）、jieba 0.42.1、pypinyin 0.55.0。数字全部本机实跑，命令在 §7；没跑过的写「未验证」。

## 1. 结论（一句话）

用户怀疑**部分成立，但必须拆成两层**：jieba 的词表上限伤**词边界（韵律）**——`/` 占音素串 **12.00%**、**28.5%** 的词是单字词；
它几乎不伤**读音**——pypinyin 自带 **411,957** 条短语表，并在每个 jieba 词内再做一次最大匹配，忽略 jieba 边界只有 **0.36%** 音节读音改变。
所以「瓶颈在 jieba」对，但指边界通道，不是多音字通道。

## 2. 调用链（带行号）

`Kokoro-82M-v1.1-zh` 走 `version='1.1'`：`kokoro/pipeline.py:121-127` 按 `repo_id` 是否以 `/Kokoro-82M` 结尾选版本，把 `misaki.zh.ZHG2P` 赋给 `self.g2p`；
`KPipeline.g2p(text)` 就是 misaki 本体，无额外分块（`scripts/g2p_consistency.py:13-16`）；`scripts/gen_teacher_multi.py:161-173` 只加 `en_callable`。

| # | 位置 | 做什么 |
|---|---|---|
| 1 | `misaki/zh.py:69,70,40-52` | `cn2an.transform(text,'an2cn')` 数字转中文读法（`25`→`二十五`，`50%`→`百分之五十`）；`map_punctuation()` 全角标点转 ASCII（`。`→`. `，`、`→`, `） |
| 2 | `zh.py:76-83,85` | 按 `[A-Za-z…]` / `[^A-Za-z]+` 切段；中文段进 `frontend(zh)`，英文段交 `en_callable`，`' '.join` 拼回 |
| 3 | `zh_frontend.py:170` | `seg_cut = psg.lcut(text)`：**jieba 词性分词** → `[(word,pos),…]` |
| 4 | `zh_frontend.py:172` → `tone_sandhi.py:361-372` | `pre_merge_for_modify()` 按规则**二次合并**词（§5-4） |
| 5 | `zh_frontend.py:179-191` | 标点原样进 `phonemes`；`pos=='x'` 的空白并入上一 token 的 `whitespace` |
| 6 | `zh_frontend.py:192-193` | 相邻实词间置 `tokens[-1].whitespace='/'` → **词边界通道** |
| 7 | `zh_frontend.py:196` → `:90-116` | `_get_initials_finals(word)`：`lazy_pinyin(word, Style.INITIALS)` + `FINALS_TONE3`（`:96-99`），修 `i/ii/iii`（`:105-114`）、`嗯`→`n2`（`:101-103`） |
| 8 | `zh_frontend.py:198` → `tone_sandhi.py:374-385` | `modified_tone(word,pos,finals)`：`_bu_sandhi`/`_yi_sandhi`/`_neural_sandhi`/`_three_sandhi` 改调号 |
| 9 | `zh_frontend.py:201-203` → `:118-154` | `_merge_erhua(word,pos)`：词尾「儿」并入前一音节，标 `R` |
| 10 | `zh_frontend.py:213-229` | 拼声母+韵母（`'_'.join`、`R`→`_R`、数字前插 `_` 再切）→ `ZH_MAP.get(p, self.unk)`（表见 `:39-42`，`:40` 把 `;:,.!?/—…"()“” 12345R` 原样映射）→ `''.join(phonemes+whitespace)` |

**纠正两处误解**：① `misaki/transcription.py`（pinyin→IPA，`:241`）在 v1.1 路径**不执行**，只服务
`legacy_call`（`zh.py:32,55-64`，v1.0 的 `version=None`）；v1.1 输出是**注音符号**（`ㄏ为4`）。
② `ZHG2P.__call__` 丢掉 token 表（`zh.py:79` 只取 `[0]`，返回 `(str, None)`），所以**词边界只能从 `/` 读到**。

## 3. jieba 决定的两条通道

**A. 词边界 → `/`（`zh_frontend.py:192-193`）**：条件是 `tokens` 非空、上一 token 的 `tag` 不在 `('x','eng')`、
上一 token 的 `whitespace` 为空。实跑 `会议定在下周三下午三点` 得 `会议/定/在/下/周三/下午/三点`（6 个 `/`）。
这是**纯 jieba 产物**：每标点段内 `/` 数 = 实词数 − 1。同一句 `jieba.add_word('定在下')` 后 `/` **6 → 4**，
音素符号一个不变。

**B. 词 + 词性 → 变调/儿化**：`modified_tone`（`zh_frontend.py:198`）里 `_neural_sandhi`
（`tone_sandhi.py:97-139`）用 `pos[0] in {n,v,a}`、`pos in {ul,uz,ug}`、`pos in {r,n}` 判轻声；
`_three_sandhi`（`:180-218`）用 `_split_word(word)` 的**切分点**定三声变调；`_merge_erhua`
（`zh_frontend.py:132-134`）用 `pos in {"a","j","nr"}` 决定放弃儿化。词一换，三条规则全换输入。

**C（提问外但同源）：读音作用域 = 传进 `lazy_pinyin` 的那个词**（`zh_frontend.py:96-99`），见 §4。

## 4. 多音字与 pypinyin 词表的作用域

- 短语表：`zh_frontend.py:85` 的 `large_pinyin.load()` 灌入 **411,957** 条（灌前默认 **47,111** 条，来自
  `pypinyin/phrases_dict.json`）；单字表 `pinyin_dict.json` **41,923** 条。`zh_frontend.py:48-65` 再加 **16** 条
  （10 条全新、6 条覆盖已有），`:88` 加 `load_single_dict({地:'de,di4'})`。
- **`lazy_pinyin` 会对传入串再做一次内部分词**：`core.py:90-102` → `seg()` → `seg/simpleseg.py:11-21` →
  `seg/mmseg.py:18-…` 的**正向最大匹配**（用 `PHRASES_DICT` 做前缀集）。即"吃掉第一个最长词"，不是全域最长匹配。
- 回答问题：**jieba 把 4 字词切成 2+2，pypinyin 的 4 字条目就 100% 不命中**（作用域只剩那两个音节）；
  但 2 字子条目若在表内（`重量`/`重要`/`银行`），读音仍对 → 判定是**部分能**，看子条目覆盖。
- 量化（20,000 条随机 4 字条目）：jieba 保留整词 12,968、切开 7,032；切开后**读音改变 742 条** = 抽样 **3.7%**、
  被切者的 **10.6%**（`香火秀才`→`才` `ai2`→`ai5`；`咳歌打战`→`咳` `ai1`→`e2`）。
- 句子层（500 句 / 1,556 汉字段 / 11,554 音节）：忽略 jieba 边界有 **42 音节**改变 = **0.36%**；按句算 **7.8%**
  的句子至少 1 音节改变（`scripts/g2p_patch.py --n 500` 实跑 `changed=39/500`）。即**局部致命、全局很小**。

## 5. 已知薄弱点（按影响排序）

1. **`/` 过分割（最大影响，纯韵律）**：`data/sents/zh.json` 全 12,000 句实跑，`/` = **127,570 / 1,063,363
   字符 = 12.00%**，每音节 **0.41** 个、每句 10.6 个；500 句里 **2,341 / 8,228 词是单字词（28.5%）**。
   这 12% 是 jieba 词典的画像，不是语言学边界。
2. **读音跨 jieba 边界丢失**：全局只有 **0.36%** 音节，但集中在专名/术语/四字词（§4 的 3.7%）——这才是
   "分词上限伤读音"的真实位置。
3. **三声变调依赖 `cut_for_search`，会静默跳过**：`_split_word`（`tone_sandhi.py:79-90`）取 `cut_for_search`
   的最短子词切两段；若只返回整词（`对不起`/`了不起`/`阿尔法`），`word_list[0]` 长度 3，`_three_sandhi`
   （`:184-193`）的 `==2`/`==1` 分支都不进 → **该词完全不变调**。40,000 条 3 字条目中 231 条全三声，
   **29 条（12.6%）** 落到"不切"分支（`鼓子卯`/`塔塔粉`）。4 字词另见硬编码 **2+2**（`:210-216`），不看词法。
4. **两套分词会打架**：`psg.lcut`（DAG+HMM）与 `cut_for_search`（追加子词）是两套算法；`pre_merge_for_modify`
   还会造出 jieba 词表没有的词串（500 句：8,228 → 8,169 token，合并掉 59，产生 58 个新词如 `定在下`）。
   于是"合并后再切"可能错位：`_split_word('大熊猫')` 得 `大熊|猫`（正解 `大|熊猫`），`'工学院'` 得 `工学|院`。
5. **儿化依赖 POS，样本稀少**：`zh_frontend.py:132-134` 用 `pos in {"a","j","nr"}` 关儿化；`must_erhua` 仅 **8** 条、
   `not_erhua` **46** 条（`:66-75`）。3,000 句里 27 个"多字且以儿结尾"：**21** 走儿化、**5** 被 `not_erhua` 拦、
   **1** 被 POS 拦（`安贝儿`/`nr`，拦得对）。样本太小判不出 POS 可靠性；功能字 POS 稳定（2,000 句：`了`
   148/148 `ul`、`着` 3/3 `uz`、`过` 15/15 `ug`、`得` 6/6 `ud`、`地` 21 `uv` + 2 `n`）。
6. **`❓` 可达路径只在推理期**：`ZH_MAP.get(p, self.unk)`（`zh_frontend.py:226`）。实测触发源：非汉字非拉丁字符
   （`～ · & @ ￥ 𠮷`、片假名、西里尔文、`é`）与少数只有韵母的怪字（`呣`）。`❓` 不在 171 符号词表
   （`data/config_zh.json`），`assert_vocab` 会抛错（`paradee_zh.py:123-127`）——**响亮失败**；12,000 句语料实跑 **0 次 `❓`、0 次异常**（与 G0b 的 OOV=0 一致）。
7. **极少数输入直接崩**：`噷了一声` 抛 `IndexError`，栈顶 `tone_sandhi.py:178`（`x[-1]`，pypinyin 对该字返回空韵母）；
   语料没撞上，但这是"用户随便一贴就 500"的风险面。
8. **HMM 默认开启**：`jieba/__init__.py:289`、`jieba/posseg/__init__.py:248,307` 的 `HMM=True` 生效（`posseg.dt` 复用
   `jieba.dt`，`posseg/__init__.py:258`）。OOV 退化到 **2 字 HMM 块**，不是单字：`阿戈拉斯效应`→`阿戈|拉斯|效应`；
   `星链低轨卫星组网`→`星链|低|轨|卫星|组网`（关 HMM 则为 `星|链|低|轨|…`）。

## 6. 可优化旋钮表

前提：**只有语料侧改动才有意义**。教师语料已按当前 jieba 合成完毕（`data/teacher/*/shard_*.pt["ps"]`），
只改推理端 = 训练/推理分布失配（AGENTS.md #4 同类错误；P3 实测合并 `/` 后 F0 跨边界跳变 +15.2%）。

| 旋钮 | 怎么改（API/位置） | 影响通道 | 与教师一致性风险 | 成本 | 不重训可实测 |
|---|---|---|---|---|---|
| **A. jieba 用户词典**（专名/术语） | `jieba.add_word(w,freq,tag)` / `jieba.load_userdict(p)`，在 `psg.lcut` 前调；`zh_frontend.py:21` 与 `tone_sandhi.py:19,80` 共享同一 `jieba.dt` | `/` 密度（主）、变调/儿化（次） | **高**：语料按旧分词训练 → 必须语料侧重做 | 词典半天；重合成 24k 句 ≈3.9 h + 文本端重训 | 只量 `/` 与读音差异可（秒级） |
| **B. 换分词器** | pkuseg / LAC / thulac **均未安装**（实测 `import` 全失败）；装了也要替换 `psg.lcut` 与 `jieba.cut_for_search` 两处 | 三条全改 | **最高**：等于换 G2P，现语料作废 | 1 天适配；重合成同上 | 否 |
| **C. 绕过 jieba，整段交 pypinyin** | 把 `zh_frontend.py:170` 的 `seg_cut` 换成"按标点切段后每段一词"，`pos` 给固定值 | 读音（+0.36% 音节）、`/` 归零 | **高**：`/` 12%→0，输入分布剧变；变调退化为整段（`_three_sandhi` 对 len>4 什么都不做，`:182-216`） | 半天改 + 语料重做 | 否（可先量读音 0.36% / 调号 3.17%） |
| **D. 扩 pypinyin `load_phrases_dict`** | `load_phrases_dict({词:[[拼音],…]})`（`core.py:36-53`），在 `zh_frontend.py:86` 追加；含 `mmseg.retrain`，实测 **0.17 s/次**、1,000 条 **0.28 s** | 只改读音，`/` 不动 | **中**：读音偏离已合成语料 | 词典几小时；重合成同 A | 是（离线比对读音，秒级） |
| **E. 二级方案：分词管 `/`、读音管整段** | 已实现并入库 `scripts/g2p_patch.py`（`ClauseReadFrontend` 子类；2026-11-14 15:40 起在 `scripts/` 下）：`seg_cut`/POS/`/`/标点原样，只把 `_get_initials_finals(word)` 换成"整段读后按词偏移切片" | **只**读音；断言 `/` 数、长度、标点位置不变 | **中低**：`/` 完全一致，7.8% 句子有音节读音变化 | 已写；要影响学生仍需语料重做 | 是（`--selftest` 1.3 s PASS，`--n 500` 违例 0） |
| **F. 语料侧重做 vs 推理侧** | F1 重跑 `gen_teacher_multi.py` + `train_text.py`；F2 只改 `paradee_zh.py` | F1 三通道全改；F2 只改输入分布 | F1 学生与教师对齐；F2 **训练/推理失配**（P3 已证变差） | F1 3.9 h + 训练；F2 半天 | F2 是；F1 否 |
| **G. `merge_single_syllable_runs`**（已有） | `scripts/zh_seg.py`（纯字符串删 `/`）或推理期开关 | 只改 `/` 密度 | **高**（P3：作用量 −4.9%；富集到 −24.1% 时 F0 跳变 +15.2%、CER +0.62 pp） | 0 | 是 |

改 A/B/E 前必须知道：`zh_frontend.py:21` 的 `psg` 与 `tone_sandhi.py:19,80` 的 `jieba` 是**两个入口、一个底层实例**，
只换一个就会出现"分词一套、变调切词另一套"。

## 7. 待实测（交给证据组）

```bash
export HF_HUB_OFFLINE=1; PY=vendor/paradee/training/.venv/bin/python
# 1) 二级方案自检 + 批量差异清单（契约必须 0 违例）
$PY scripts/g2p_patch.py --selftest
$PY scripts/g2p_patch.py --file data/sents/zh.json --n 500 --out .tmp/bench/seg_patch --name probe500
# 2) 4 字词"切了就丢"的规模（§4 的 742/20000）
$PY .tmp/bench/g2p_scope4b.py
# 3) 用户词典 A/B（§3 的 6→4）
$PY -c "import jieba,jieba.posseg as psg;f=lambda s:[w for w,_ in psg.lcut(s)];print(f('会议定在下周三下午三点'));jieba.add_word('定在下',20000,'v');print(f('会议定在下周三下午三点'))"
```

一次性探针（本文数字来源，均在 `.tmp/bench/`）：`g2p_scope4b.py`（742/20000）、`g2p_scope_sent.py`（0.36%）、
`g2p_bypass_probe2.py`（3.17%）、`g2p_seg_stats.py`（28.5%）、`g2p_sandhi_probe.py`（29/231）、
`g2p_erhua_probe.py`（21/5/1）、`g2p_corpus_scan.py`（12.00%、0 崩、0 `❓`）。

代码读不出、必须人耳或新数据的点：① `/` 降到多少才自然（`zh_seg.py` A/B 只听出 7% 量级）；② 教师实际怎么念
这 12% 的 `/`（`data-eval.md` §G.1：`/` 帧中位能量 29.5%，不是静音）；③ pypinyin 41.2 万条对本语料专名的
**正确率**未知（只有覆盖率，无 gold）；④ jieba 升级/换词典收益未测（同时改边界与读音，需语料侧重做）；
⑤ cs 桶中英混读的 `/` 密度未单独统计（`zh.py:76` 正则把 `check` 整段交 `en_callable`）；
⑥ `噷` 这类崩溃输入在语料外的出现率未测（语料内 12,000 句为 0）。

## 8. 参考（file:line）

- `misaki/zh.py:32,55-64,69,70,76-85`；`misaki/zh_frontend.py:21,39-42,48-75,85-88,90-116,118-154,170-172,
  179-193,196-203,213-229`；`misaki/tone_sandhi.py:19,80,97-139,178,180-218,222-236,342-372,374-385`
- `misaki/transcription.py:241`（v1.1 不走）；`kokoro/pipeline.py:121-127`；`scripts/g2p_consistency.py:13-16`；
  `scripts/gen_teacher_multi.py:161-173,337-339,386-389`；`scripts/paradee_zh.py:74-86,119-127`
- `pypinyin/core.py:36-53,90-102`；`pypinyin/seg/simpleseg.py:11-21`；`pypinyin/seg/mmseg.py:18-59`；
  `pypinyin_dict/phrase_pinyin_data/large_pinyin.py`；`jieba/__init__.py:289`；`jieba/posseg/__init__.py:248,258,307`；
  `jieba/dict.txt`（349,046 行）；`data/config_zh.json`（`/`=id 7，`R` 在表内，`❓` 不在，171 符号）
- 既有结论（本文不推翻）：`reference/research/data-eval.md` §G.1/§G.1b；`AGENTS.md` §8.4 P3（推理期合并已实测否决）；
  `scripts/g2p_patch.py`（已入库的实验件，本文实跑过）。路径相对仓库根；`misaki/*`、`pypinyin/*`、
  `jieba/*` 在 `vendor/paradee/training/.venv/lib/python3.12/site-packages/` 下。
