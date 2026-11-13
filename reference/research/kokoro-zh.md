# Kokoro-82M-v1.1-zh 教师模型审计（Distillation 前置调研）

- 审计对象：`hexgrad/Kokoro-82M-v1.1-zh`（Apache-2.0，2025-02-26 发布，SHA256 `b1d8410f…`）
- 本地快照：`~/.cache/huggingface/hub/models--hexgrad--Kokoro-82M-v1.1-zh/snapshots/01e7505bd6a7a2ac4975463114c3a7650a9f7218/`
- 环境：macOS / Apple Silicon / 32GB，`uv` 建 `.venvs/g2p`（Python 3.12.9），无系统 espeak-ng
- 对照对象：`hexgrad/Kokoro-82M` (v1.0) 的 `config.json` / `README.md` / `VOICES.md`

## 0. TL;DR（给 distillation 工程师）

1. **n_token = 178，但 vocab 只有 171 项**；id `0` 是 pad/BOS/EOS（不在 vocab dict 里，由 `KModel.forward` 硬编码 `[0, *ids, 0]`），另有 `8, 26, 27, 28, 29, 174` 六个空洞 id 完全未使用。
2. **v1.1-zh 不是 v1.0 的超集**：两者共享 105 个符号且 **id 完全相同**，v1.1 删除了 9 个仅英文/legacy 符号，并把它们的 9 个 id **重新分配给中文 token**（同 id 不同符号！）。所以「v1.0 的 embedding 直接搬过来」在 105 行上成立，在 9 行上会语义错位，另外 57 个 id 是全新行。
3. 中文 G2P 走 **zhuyin（注音）+ tone digit**，不是 pinyin，也不是 IPA。一个音节 = `声母 + 韵母 + 声调数字` 的纯字符串（例：帮 `ㄅㄤ1`），词与词之间用 `/`（id 7）分隔，标点后跟空格（id 16）。
4. **21 个「汉字」token 不是汉字**，是 misaki 用汉字当**单码位复合韵母占位符**：`ian→言`、`iao→要`、`in→阴`、`ing→应`、`iong→用`、`iou→又`、`ong→中`、`ua→穵`、`uai→外`、`uan→万`、`uang→王`、`uei→为`、`uen→文`、`ueng→瓮`、`uo→我`、`üe→月`、`üan→元`、`ün→云`、`ia→压`、`iang→阳`、`舌尖后 i→十`。实现映射时必须按「韵母」而不是「汉字字义」处理。
5. 中英混读必须显式传 `en_callable`；不传则英文整段变成 `❓`（U+2753），而 `❓` **不在 vocab 里**，会被 `KModel.forward` **静默丢弃**（`filter(lambda i: i is not None, ...)`），既不报错也不告警。
6. 语音长度陷阱：`KPipeline(lang_code='z')` 按 **400 个字符**切块，但 style tensor 只有 **510 行**，超长会被**静默截断到 510 个 phoneme**。中文 ≈ **3.27 phoneme/char**，所以 300 个汉字 → 980 phoneme → 只剩 510（实测丢 48%）。必须自己按 phoneme 长度切（建议 ≤ 83–250）。
7. `espeakng-loader` 是**硬依赖**：`import kokoro` 会 `from misaki import en, espeak`，而 `misaki/espeak.py` 在 import 期就 `import espeakng_loader`。缺它 → 连 `lang_code='z'` 都起不来。但**不需要系统 espeak-ng 二进制**：wheel 自带 `libespeak-ng.dylib` + `espeak-ng-data`，本机实测可用。
8. 长句「rushing」：官方在 `samples/make_zh.py` 里给了 `speed_callable` HACK（83/183 断点）。实测 326 phoneme 的句子 speed=1 → 19.50s；用官方 `speed_callable`（有效 speed 0.88）→ 21.10s。

---

## 1. `config.json` 全量

```json
{
  "istftnet": {
    "upsample_kernel_sizes": [
      20,
      12
    ],
    "upsample_rates": [
      10,
      6
    ],
    "gen_istft_hop_size": 5,
    "gen_istft_n_fft": 20,
    "resblock_dilation_sizes": [
      [
        1,
        3,
        5
      ],
      [
        1,
        3,
        5
      ],
      [
        1,
        3,
        5
      ]
    ],
    "resblock_kernel_sizes": [
      3,
      7,
      11
    ],
    "upsample_initial_channel": 512
  },
  "dim_in": 64,
  "dropout": 0.2,
  "hidden_dim": 512,
  "max_conv_dim": 512,
  "max_dur": 50,
  "multispeaker": true,
  "n_layer": 3,
  "n_mels": 80,
  "n_token": 178,
  "style_dim": 128,
  "text_encoder_kernel_size": 5,
  "plbert": {
    "hidden_size": 768,
    "num_attention_heads": 12,
    "intermediate_size": 2048,
    "max_position_embeddings": 512,
    "num_hidden_layers": 12,
    "dropout": 0.1
  },
  "vocab": {
    ";": 1,
    ":": 2,
    ",": 3,
    ".": 4,
    "!": 5,
    "?": 6,
    "/": 7,
    "—": 9,
    "…": 10,
    "\"": 11,
    "(": 12,
    ")": 13,
    "“": 14,
    "”": 15,
    " ": 16,
    "̃": 17,
    "ʣ": 18,
    "ʥ": 19,
    "ʦ": 20,
    "ʨ": 21,
    "ᵝ": 22,
    "ㄓ": 23,
    "A": 24,
    "I": 25,
    "ㄅ": 30,
    "O": 31,
    "ㄆ": 32,
    "Q": 33,
    "R": 34,
    "S": 35,
    "T": 36,
    "ㄇ": 37,
    "ㄈ": 38,
    "W": 39,
    "ㄉ": 40,
    "Y": 41,
    "ᵊ": 42,
    "a": 43,
    "b": 44,
    "c": 45,
    "d": 46,
    "e": 47,
    "f": 48,
    "ㄊ": 49,
    "h": 50,
    "i": 51,
    "j": 52,
    "k": 53,
    "l": 54,
    "m": 55,
    "n": 56,
    "o": 57,
    "p": 58,
    "q": 59,
    "r": 60,
    "s": 61,
    "t": 62,
    "u": 63,
    "v": 64,
    "w": 65,
    "x": 66,
    "y": 67,
    "z": 68,
    "ɑ": 69,
    "ɐ": 70,
    "ɒ": 71,
    "æ": 72,
    "ㄋ": 73,
    "ㄌ": 74,
    "β": 75,
    "ɔ": 76,
    "ɕ": 77,
    "ç": 78,
    "ㄍ": 79,
    "ɖ": 80,
    "ð": 81,
    "ʤ": 82,
    "ə": 83,
    "ㄎ": 84,
    "ㄦ": 85,
    "ɛ": 86,
    "ɜ": 87,
    "ㄏ": 88,
    "ㄐ": 89,
    "ɟ": 90,
    "ㄑ": 91,
    "ɡ": 92,
    "ㄒ": 93,
    "ㄔ": 94,
    "ㄕ": 95,
    "ㄗ": 96,
    "ㄘ": 97,
    "ㄙ": 98,
    "月": 99,
    "ㄚ": 100,
    "ɨ": 101,
    "ɪ": 102,
    "ʝ": 103,
    "ㄛ": 104,
    "ㄝ": 105,
    "ㄞ": 106,
    "ㄟ": 107,
    "ㄠ": 108,
    "ㄡ": 109,
    "ɯ": 110,
    "ɰ": 111,
    "ŋ": 112,
    "ɳ": 113,
    "ɲ": 114,
    "ɴ": 115,
    "ø": 116,
    "ㄢ": 117,
    "ɸ": 118,
    "θ": 119,
    "œ": 120,
    "ㄣ": 121,
    "ㄤ": 122,
    "ɹ": 123,
    "ㄥ": 124,
    "ɾ": 125,
    "ㄖ": 126,
    "ㄧ": 127,
    "ʁ": 128,
    "ɽ": 129,
    "ʂ": 130,
    "ʃ": 131,
    "ʈ": 132,
    "ʧ": 133,
    "ㄨ": 134,
    "ʊ": 135,
    "ʋ": 136,
    "ㄩ": 137,
    "ʌ": 138,
    "ɣ": 139,
    "ㄜ": 140,
    "ㄭ": 141,
    "χ": 142,
    "ʎ": 143,
    "十": 144,
    "压": 145,
    "言": 146,
    "ʒ": 147,
    "ʔ": 148,
    "阳": 149,
    "要": 150,
    "阴": 151,
    "应": 152,
    "用": 153,
    "又": 154,
    "中": 155,
    "ˈ": 156,
    "ˌ": 157,
    "ː": 158,
    "穵": 159,
    "外": 160,
    "万": 161,
    "ʰ": 162,
    "王": 163,
    "ʲ": 164,
    "为": 165,
    "文": 166,
    "瓮": 167,
    "我": 168,
    "3": 169,
    "5": 170,
    "1": 171,
    "2": 172,
    "4": 173,
    "元": 175,
    "云": 176,
    "ᵻ": 177
  }
}
```

### 1.1 关键字段解读

| 字段 | 值 | 说明 |
| --- | --- | --- |
| `n_token` | 178 | BERT `vocab_size` / embedding 行数；`KModel` 实测 `bert.embeddings.word_embeddings.weight.shape = [178, 128]` |
| `len(vocab)` | 171 | 实际符号数 |
| id 空洞 | `0, 8, 26, 27, 28, 29, 174` | `0`=pad/BOS/EOS；其余 6 个完全未使用 |
| `style_dim` | 128 | 每行 style = 128 mean + 128 std = **256** 宽；voice 文件是 `(510, 1, 256)` |
| `max_dur` | 50 | **训练期** duration 上限（帧），推理不参与；不要误用为推理长度上限 |
| `n_layer` / `hidden_dim` / `max_conv_dim` / `dim_in` | 3 / 512 / 512 / 64 | TextEncoder（CNN）与 duration predictor |
| `dropout` | 0.2 | 训练期 |
| `n_mels` | 80 | mel bins（仅 decoder 内部） |
| `multispeaker` | true | 走 style vector 条件，非 speaker embedding |
| `istftnet.upsample_rates` | `[10, 6]` | 总上采样 60× |
| `istftnet.upsample_kernel_sizes` | `[20, 12]` | 对应 kernel |
| `istftnet.gen_istft_hop_size` / `gen_istft_n_fft` | 5 / 20 | → 每帧 `5×60=300` samples = **12.5 ms** |
| `istftnet.resblock_kernel_sizes` / `dilation` | `[3,7,11]` / `[[1,3,5]]×3` | HiFi-GAN 风格 MRF |
| `istftnet.upsample_initial_channel` | 512 | |
| `plbert` | hidden 768 / heads 12 / inter 2048 / layers 12 / max_pos 512 / dropout 0.1 | 冻结的 ALBERT（`CustomAlbert`），vocab_size 用 `n_token` |
| `sample_rate` | **不存在** | config 里没有；24000 Hz 硬编码在 kokoro 包（`sf.write(..., 24000)`）与 ISTFTNet 里 |

参数总量实测 **81,810,022**（≈82M），与 v1.0 一致。

> `max_position_embeddings=512` 与 `KModel.context_length=512`、voice 的 510 行三方对齐：`assert len(input_ids)+2 <= 512`，即**最多 510 个有效 phoneme**（BOS+EOS 各占 1）。

## 2. 完整 vocab（171 项，按 id 排序）

| id | char | UTF-8 / 码位 | 分组 | 含义 |
| ---: | :---: | --- | --- | --- |
| 1 | `;` | U+003B SEMICOLON | punct | 分号 |
| 2 | `:` | U+003A COLON | punct | 冒号 |
| 3 | `,` | U+002C COMMA | punct | 逗号 |
| 4 | `.` | U+002E FULL STOP | punct | 句号 |
| 5 | `!` | U+0021 EXCLAMATION MARK | punct | 感叹号 |
| 6 | `?` | U+003F QUESTION MARK | punct | 问号 |
| 7 | `/` | U+002F SOLIDUS | punct | 词边界（jieba 词间分隔） |
| 9 | `—` | U+2014 EM DASH | punct | 破折号 |
| 10 | `…` | U+2026 HORIZONTAL ELLIPSIS | punct | 省略号 |
| 11 | `"` | U+0022 QUOTATION MARK | punct | 直引号 |
| 12 | `(` | U+0028 LEFT PARENTHESIS | punct | 左括号 |
| 13 | `)` | U+0029 RIGHT PARENTHESIS | punct | 右括号 |
| 14 | `“` | U+201C LEFT DOUBLE QUOTATION MARK | punct | 左中文引号 |
| 15 | `”` | U+201D RIGHT DOUBLE QUOTATION MARK | punct | 右中文引号 |
| 16 | ` ` | U+0020 SPACE | punct | 空格（标点后/英文词间） |
| 17 | `̃` | U+0303 COMBINING TILDE | diacritic |  |
| 18 | `ʣ` | U+02A3 LATIN SMALL LETTER DZ DIGRAPH | en-ipa |  |
| 19 | `ʥ` | U+02A5 LATIN SMALL LETTER DZ DIGRAPH WITH CURL | en-ipa |  |
| 20 | `ʦ` | U+02A6 LATIN SMALL LETTER TS DIGRAPH | en-ipa |  |
| 21 | `ʨ` | U+02A8 LATIN SMALL LETTER TC DIGRAPH WITH CURL | en-ipa |  |
| 22 | `ᵝ` | U+1D5D MODIFIER LETTER SMALL BETA | en-ipa |  |
| 23 | `ㄓ` | U+3113 BOPOMOFO LETTER ZH | zh-initial | ㄓ zh |
| 24 | `A` | U+0041 LATIN CAPITAL LETTER A | en-ipa |  |
| 25 | `I` | U+0049 LATIN CAPITAL LETTER I | en-ipa |  |
| 30 | `ㄅ` | U+3105 BOPOMOFO LETTER B | zh-initial | ㄅ b |
| 31 | `O` | U+004F LATIN CAPITAL LETTER O | en-ipa |  |
| 32 | `ㄆ` | U+3106 BOPOMOFO LETTER P | zh-initial | ㄆ p |
| 33 | `Q` | U+0051 LATIN CAPITAL LETTER Q | en-ipa |  |
| 34 | `R` | U+0052 LATIN CAPITAL LETTER R | zh-erhua | 儿化标记 R（插在 final 与 tone 之间） |
| 35 | `S` | U+0053 LATIN CAPITAL LETTER S | en-ipa |  |
| 36 | `T` | U+0054 LATIN CAPITAL LETTER T | en-ipa |  |
| 37 | `ㄇ` | U+3107 BOPOMOFO LETTER M | zh-initial | ㄇ m |
| 38 | `ㄈ` | U+3108 BOPOMOFO LETTER F | zh-initial | ㄈ f |
| 39 | `W` | U+0057 LATIN CAPITAL LETTER W | en-ipa |  |
| 40 | `ㄉ` | U+3109 BOPOMOFO LETTER D | zh-initial | ㄉ d |
| 41 | `Y` | U+0059 LATIN CAPITAL LETTER Y | en-ipa |  |
| 42 | `ᵊ` | U+1D4A MODIFIER LETTER SMALL SCHWA | en-ipa |  |
| 43 | `a` | U+0061 LATIN SMALL LETTER A | en-ipa |  |
| 44 | `b` | U+0062 LATIN SMALL LETTER B | en-ipa |  |
| 45 | `c` | U+0063 LATIN SMALL LETTER C | en-ipa |  |
| 46 | `d` | U+0064 LATIN SMALL LETTER D | en-ipa |  |
| 47 | `e` | U+0065 LATIN SMALL LETTER E | en-ipa |  |
| 48 | `f` | U+0066 LATIN SMALL LETTER F | en-ipa |  |
| 49 | `ㄊ` | U+310A BOPOMOFO LETTER T | zh-initial | ㄊ t |
| 50 | `h` | U+0068 LATIN SMALL LETTER H | en-ipa |  |
| 51 | `i` | U+0069 LATIN SMALL LETTER I | en-ipa |  |
| 52 | `j` | U+006A LATIN SMALL LETTER J | en-ipa |  |
| 53 | `k` | U+006B LATIN SMALL LETTER K | en-ipa |  |
| 54 | `l` | U+006C LATIN SMALL LETTER L | en-ipa |  |
| 55 | `m` | U+006D LATIN SMALL LETTER M | en-ipa |  |
| 56 | `n` | U+006E LATIN SMALL LETTER N | en-ipa |  |
| 57 | `o` | U+006F LATIN SMALL LETTER O | en-ipa |  |
| 58 | `p` | U+0070 LATIN SMALL LETTER P | en-ipa |  |
| 59 | `q` | U+0071 LATIN SMALL LETTER Q | en-ipa |  |
| 60 | `r` | U+0072 LATIN SMALL LETTER R | en-ipa |  |
| 61 | `s` | U+0073 LATIN SMALL LETTER S | en-ipa |  |
| 62 | `t` | U+0074 LATIN SMALL LETTER T | en-ipa |  |
| 63 | `u` | U+0075 LATIN SMALL LETTER U | en-ipa |  |
| 64 | `v` | U+0076 LATIN SMALL LETTER V | en-ipa |  |
| 65 | `w` | U+0077 LATIN SMALL LETTER W | en-ipa |  |
| 66 | `x` | U+0078 LATIN SMALL LETTER X | en-ipa |  |
| 67 | `y` | U+0079 LATIN SMALL LETTER Y | en-ipa |  |
| 68 | `z` | U+007A LATIN SMALL LETTER Z | en-ipa |  |
| 69 | `ɑ` | U+0251 LATIN SMALL LETTER ALPHA | en-ipa |  |
| 70 | `ɐ` | U+0250 LATIN SMALL LETTER TURNED A | en-ipa |  |
| 71 | `ɒ` | U+0252 LATIN SMALL LETTER TURNED ALPHA | en-ipa |  |
| 72 | `æ` | U+00E6 LATIN SMALL LETTER AE | en-ipa |  |
| 73 | `ㄋ` | U+310B BOPOMOFO LETTER N | zh-initial | ㄋ n |
| 74 | `ㄌ` | U+310C BOPOMOFO LETTER L | zh-initial | ㄌ l |
| 75 | `β` | U+03B2 GREEK SMALL LETTER BETA | en-ipa |  |
| 76 | `ɔ` | U+0254 LATIN SMALL LETTER OPEN O | en-ipa |  |
| 77 | `ɕ` | U+0255 LATIN SMALL LETTER C WITH CURL | en-ipa |  |
| 78 | `ç` | U+00E7 LATIN SMALL LETTER C WITH CEDILLA | en-ipa |  |
| 79 | `ㄍ` | U+310D BOPOMOFO LETTER G | zh-initial | ㄍ g |
| 80 | `ɖ` | U+0256 LATIN SMALL LETTER D WITH TAIL | en-ipa |  |
| 81 | `ð` | U+00F0 LATIN SMALL LETTER ETH | en-ipa |  |
| 82 | `ʤ` | U+02A4 LATIN SMALL LETTER DEZH DIGRAPH | en-ipa |  |
| 83 | `ə` | U+0259 LATIN SMALL LETTER SCHWA | en-ipa |  |
| 84 | `ㄎ` | U+310E BOPOMOFO LETTER K | zh-initial | ㄎ k |
| 85 | `ㄦ` | U+3126 BOPOMOFO LETTER ER | zh-final-bopomofo | ㄦ er (儿化/叹词) |
| 86 | `ɛ` | U+025B LATIN SMALL LETTER OPEN E | en-ipa |  |
| 87 | `ɜ` | U+025C LATIN SMALL LETTER REVERSED OPEN E | en-ipa |  |
| 88 | `ㄏ` | U+310F BOPOMOFO LETTER H | zh-initial | ㄏ h |
| 89 | `ㄐ` | U+3110 BOPOMOFO LETTER J | zh-initial | ㄐ j |
| 90 | `ɟ` | U+025F LATIN SMALL LETTER DOTLESS J WITH STROKE | en-ipa |  |
| 91 | `ㄑ` | U+3111 BOPOMOFO LETTER Q | zh-initial | ㄑ q |
| 92 | `ɡ` | U+0261 LATIN SMALL LETTER SCRIPT G | en-ipa |  |
| 93 | `ㄒ` | U+3112 BOPOMOFO LETTER X | zh-initial | ㄒ x |
| 94 | `ㄔ` | U+3114 BOPOMOFO LETTER CH | zh-initial | ㄔ ch |
| 95 | `ㄕ` | U+3115 BOPOMOFO LETTER SH | zh-initial | ㄕ sh |
| 96 | `ㄗ` | U+3117 BOPOMOFO LETTER Z | zh-initial | ㄗ z |
| 97 | `ㄘ` | U+3118 BOPOMOFO LETTER C | zh-initial | ㄘ c |
| 98 | `ㄙ` | U+3119 BOPOMOFO LETTER S | zh-initial | ㄙ s |
| 99 | `月` | U+6708 CJK UNIFIED IDEOGRAPH-6708 | zh-final-composite | 月 üe |
| 100 | `ㄚ` | U+311A BOPOMOFO LETTER A | zh-final-bopomofo | ㄚ a |
| 101 | `ɨ` | U+0268 LATIN SMALL LETTER I WITH STROKE | en-ipa |  |
| 102 | `ɪ` | U+026A LATIN LETTER SMALL CAPITAL I | en-ipa |  |
| 103 | `ʝ` | U+029D LATIN SMALL LETTER J WITH CROSSED-TAIL | en-ipa |  |
| 104 | `ㄛ` | U+311B BOPOMOFO LETTER O | zh-final-bopomofo | ㄛ o |
| 105 | `ㄝ` | U+311D BOPOMOFO LETTER EH | zh-final-bopomofo | ㄝ ie |
| 106 | `ㄞ` | U+311E BOPOMOFO LETTER AI | zh-final-bopomofo | ㄞ ai |
| 107 | `ㄟ` | U+311F BOPOMOFO LETTER EI | zh-final-bopomofo | ㄟ ei |
| 108 | `ㄠ` | U+3120 BOPOMOFO LETTER AU | zh-final-bopomofo | ㄠ ao |
| 109 | `ㄡ` | U+3121 BOPOMOFO LETTER OU | zh-final-bopomofo | ㄡ ou |
| 110 | `ɯ` | U+026F LATIN SMALL LETTER TURNED M | en-ipa |  |
| 111 | `ɰ` | U+0270 LATIN SMALL LETTER TURNED M WITH LONG LEG | en-ipa |  |
| 112 | `ŋ` | U+014B LATIN SMALL LETTER ENG | en-ipa |  |
| 113 | `ɳ` | U+0273 LATIN SMALL LETTER N WITH RETROFLEX HOOK | en-ipa |  |
| 114 | `ɲ` | U+0272 LATIN SMALL LETTER N WITH LEFT HOOK | en-ipa |  |
| 115 | `ɴ` | U+0274 LATIN LETTER SMALL CAPITAL N | en-ipa |  |
| 116 | `ø` | U+00F8 LATIN SMALL LETTER O WITH STROKE | en-ipa |  |
| 117 | `ㄢ` | U+3122 BOPOMOFO LETTER AN | zh-final-bopomofo | ㄢ an |
| 118 | `ɸ` | U+0278 LATIN SMALL LETTER PHI | en-ipa |  |
| 119 | `θ` | U+03B8 GREEK SMALL LETTER THETA | en-ipa |  |
| 120 | `œ` | U+0153 LATIN SMALL LIGATURE OE | en-ipa |  |
| 121 | `ㄣ` | U+3123 BOPOMOFO LETTER EN | zh-final-bopomofo | ㄣ en |
| 122 | `ㄤ` | U+3124 BOPOMOFO LETTER ANG | zh-final-bopomofo | ㄤ ang |
| 123 | `ɹ` | U+0279 LATIN SMALL LETTER TURNED R | en-ipa |  |
| 124 | `ㄥ` | U+3125 BOPOMOFO LETTER ENG | zh-final-bopomofo | ㄥ eng |
| 125 | `ɾ` | U+027E LATIN SMALL LETTER R WITH FISHHOOK | en-ipa |  |
| 126 | `ㄖ` | U+3116 BOPOMOFO LETTER R | zh-initial | ㄖ r |
| 127 | `ㄧ` | U+3127 BOPOMOFO LETTER I | zh-final-bopomofo | ㄧ i |
| 128 | `ʁ` | U+0281 LATIN LETTER SMALL CAPITAL INVERTED R | en-ipa |  |
| 129 | `ɽ` | U+027D LATIN SMALL LETTER R WITH TAIL | en-ipa |  |
| 130 | `ʂ` | U+0282 LATIN SMALL LETTER S WITH HOOK | en-ipa |  |
| 131 | `ʃ` | U+0283 LATIN SMALL LETTER ESH | en-ipa |  |
| 132 | `ʈ` | U+0288 LATIN SMALL LETTER T WITH RETROFLEX HOOK | en-ipa |  |
| 133 | `ʧ` | U+02A7 LATIN SMALL LETTER TESH DIGRAPH | en-ipa |  |
| 134 | `ㄨ` | U+3128 BOPOMOFO LETTER U | zh-final-bopomofo | ㄨ u |
| 135 | `ʊ` | U+028A LATIN SMALL LETTER UPSILON | en-ipa |  |
| 136 | `ʋ` | U+028B LATIN SMALL LETTER V WITH HOOK | en-ipa |  |
| 137 | `ㄩ` | U+3129 BOPOMOFO LETTER IU | zh-final-bopomofo | ㄩ ü |
| 138 | `ʌ` | U+028C LATIN SMALL LETTER TURNED V | en-ipa |  |
| 139 | `ɣ` | U+0263 LATIN SMALL LETTER GAMMA | en-ipa |  |
| 140 | `ㄜ` | U+311C BOPOMOFO LETTER E | zh-final-bopomofo | ㄜ e |
| 141 | `ㄭ` | U+312D BOPOMOFO LETTER IH | zh-final-bopomofo | ㄭ 舌尖前 i (zi/ci/si) |
| 142 | `χ` | U+03C7 GREEK SMALL LETTER CHI | en-ipa |  |
| 143 | `ʎ` | U+028E LATIN SMALL LETTER TURNED Y | en-ipa |  |
| 144 | `十` | U+5341 CJK UNIFIED IDEOGRAPH-5341 | zh-final-composite | 十 舌尖后 i (zhi/chi/shi/ri) |
| 145 | `压` | U+538B CJK UNIFIED IDEOGRAPH-538B | zh-final-composite | 压 ia |
| 146 | `言` | U+8A00 CJK UNIFIED IDEOGRAPH-8A00 | zh-final-composite | 言 ian |
| 147 | `ʒ` | U+0292 LATIN SMALL LETTER EZH | en-ipa |  |
| 148 | `ʔ` | U+0294 LATIN LETTER GLOTTAL STOP | en-ipa |  |
| 149 | `阳` | U+9633 CJK UNIFIED IDEOGRAPH-9633 | zh-final-composite | 阳 iang |
| 150 | `要` | U+8981 CJK UNIFIED IDEOGRAPH-8981 | zh-final-composite | 要 iao |
| 151 | `阴` | U+9634 CJK UNIFIED IDEOGRAPH-9634 | zh-final-composite | 阴 in |
| 152 | `应` | U+5E94 CJK UNIFIED IDEOGRAPH-5E94 | zh-final-composite | 应 ing |
| 153 | `用` | U+7528 CJK UNIFIED IDEOGRAPH-7528 | zh-final-composite | 用 iong |
| 154 | `又` | U+53C8 CJK UNIFIED IDEOGRAPH-53C8 | zh-final-composite | 又 iou/you |
| 155 | `中` | U+4E2D CJK UNIFIED IDEOGRAPH-4E2D | zh-final-composite | 中 ong |
| 156 | `ˈ` | U+02C8 MODIFIER LETTER VERTICAL LINE | en-ipa |  |
| 157 | `ˌ` | U+02CC MODIFIER LETTER LOW VERTICAL LINE | en-ipa |  |
| 158 | `ː` | U+02D0 MODIFIER LETTER TRIANGULAR COLON | en-ipa |  |
| 159 | `穵` | U+7A75 CJK UNIFIED IDEOGRAPH-7A75 | zh-final-composite | 穵 ua |
| 160 | `外` | U+5916 CJK UNIFIED IDEOGRAPH-5916 | zh-final-composite | 外 uai |
| 161 | `万` | U+4E07 CJK UNIFIED IDEOGRAPH-4E07 | zh-final-composite | 万 uan |
| 162 | `ʰ` | U+02B0 MODIFIER LETTER SMALL H | en-ipa |  |
| 163 | `王` | U+738B CJK UNIFIED IDEOGRAPH-738B | zh-final-composite | 王 uang |
| 164 | `ʲ` | U+02B2 MODIFIER LETTER SMALL J | en-ipa |  |
| 165 | `为` | U+4E3A CJK UNIFIED IDEOGRAPH-4E3A | zh-final-composite | 为 uei/wei |
| 166 | `文` | U+6587 CJK UNIFIED IDEOGRAPH-6587 | zh-final-composite | 文 uen/wen |
| 167 | `瓮` | U+74EE CJK UNIFIED IDEOGRAPH-74EE | zh-final-composite | 瓮 ueng/weng |
| 168 | `我` | U+6211 CJK UNIFIED IDEOGRAPH-6211 | zh-final-composite | 我 uo |
| 169 | `3` | U+0033 DIGIT THREE | tone | 三声 |
| 170 | `5` | U+0035 DIGIT FIVE | tone | 轻声（neutral tone） |
| 171 | `1` | U+0031 DIGIT ONE | tone | 一声 |
| 172 | `2` | U+0032 DIGIT TWO | tone | 二声 |
| 173 | `4` | U+0034 DIGIT FOUR | tone | 四声 |
| 175 | `元` | U+5143 CJK UNIFIED IDEOGRAPH-5143 | zh-final-composite | 元 üan |
| 176 | `云` | U+4E91 CJK UNIFIED IDEOGRAPH-4E91 | zh-final-composite | 云 ün |
| 177 | `ᵻ` | U+1D7B LATIN SMALL CAPITAL LETTER I WITH STROKE | en-ipa |  |

分组统计：punct 15、tone 5、zh-initial 21、zh-final-bopomofo 17、zh-final-composite(汉字) 21、zh-erhua 1、en-ipa+diacritic 91（其中空格 `' '` id 16 计入 punct）。
## 3. 如何实现「文本 → phoneme → token id」映射

来源：`misaki/zh_frontend.py::ZHFrontend` + `misaki/zh.py::ZHG2P`（已装 misaki 0.9.4 与上游 main 一致）。

### 3.1 处理流水线

```text
文本
 └─ cn2an.transform(text, 'an2cn')        # 阿拉伯数字/百分数/小数 → 中文读法
 └─ map_punctuation()                      # ，。！：；？、«»《》「」【】（）→ ASCII 标点 + 空格
 └─ 按正则拆分中/英段: ([A-Za-z '-]*[A-Za-z][A-Za-z '-]*)|([^A-Za-z]+)
      ├─ 中文段 → ZHFrontend:
      │    jieba.lcut + 词性 → pypinyin(INITIALS / FINALS_TONE3, neutral_tone_with_five=True)
      │    → 变调(ToneSandhi) → 儿化(_merge_erhua) → 逐音节 [声母][韵母][调号]
      │    → 每音节用 ZH_MAP 映射成「注音/汉字占位符 + 数字」拼接
      │    → 词与词之间插入 '/'（id 7），标点后插入空格（id 16）
      └─ 英文段 → en_callable(text)  # 必须自己传，见 §6
 └─ KModel.forward: [0] + [vocab.get(p) for p in ps if p in vocab] + [0]
```

### 3.2 zhuyin 映射表（misaki `ZH_MAP`，80 条，全部在 vocab 中）

**声母（21）**

| pinyin | token | id |
| --- | :-: | ---: |
| b | `ㄅ` | 30 |
| p | `ㄆ` | 32 |
| m | `ㄇ` | 37 |
| f | `ㄈ` | 38 |
| d | `ㄉ` | 40 |
| t | `ㄊ` | 49 |
| n | `ㄋ` | 73 |
| l | `ㄌ` | 74 |
| g | `ㄍ` | 79 |
| k | `ㄎ` | 84 |
| h | `ㄏ` | 88 |
| j | `ㄐ` | 89 |
| q | `ㄑ` | 91 |
| x | `ㄒ` | 93 |
| zh | `ㄓ` | 23 |
| ch | `ㄔ` | 94 |
| sh | `ㄕ` | 95 |
| r | `ㄖ` | 126 |
| z | `ㄗ` | 96 |
| c | `ㄘ` | 97 |
| s | `ㄙ` | 98 |

**单码位韵母（17，Bopomofo）**

| pinyin | token | id |
| --- | :-: | ---: |
| a | `ㄚ` | 100 |
| o | `ㄛ` | 104 |
| e | `ㄜ` | 140 |
| ie | `ㄝ` | 105 |
| ai | `ㄞ` | 106 |
| ei | `ㄟ` | 107 |
| ao | `ㄠ` | 108 |
| ou | `ㄡ` | 109 |
| an | `ㄢ` | 117 |
| en | `ㄣ` | 121 |
| ang | `ㄤ` | 122 |
| eng | `ㄥ` | 124 |
| er | `ㄦ` | 85 |
| i | `ㄧ` | 127 |
| u | `ㄨ` | 134 |
| v(ü) | `ㄩ` | 137 |
| ii (zi/ci/si) | `ㄭ` | 141 |

**复合韵母（20，用汉字当单码位占位符）+ 舌尖后 i**

| pinyin | token | id | 备注 |
| --- | :-: | ---: | --- |
| ii/iii (zhi/chi/shi/ri) | `十` | 144 | 舌尖后 apical i |
| ve (üe) | `月` | 99 |  |
| ia | `压` | 145 |  |
| ian | `言` | 146 |  |
| iang | `阳` | 149 |  |
| iao | `要` | 150 |  |
| in | `阴` | 151 |  |
| ing | `应` | 152 |  |
| iong | `用` | 153 |  |
| iou/you | `又` | 154 |  |
| ong | `中` | 155 |  |
| ua | `穵` | 159 | 生僻字，仅作码位 |
| uai | `外` | 160 |  |
| uan | `万` | 161 |  |
| uang | `王` | 163 |  |
| uei/wei | `为` | 165 |  |
| uen/wen | `文` | 166 |  |
| ueng/weng | `瓮` | 167 |  |
| uo | `我` | 168 |  |
| van (üan) | `元` | 175 |  |
| vn (ün) | `云` | 176 |  |

**其他**：`R`(id 34) 儿化标记；`/`(id 7) 词边界；` `(id 16) 空格；tone `1`(171) `2`(172) `3`(169) `4`(173) `5`(170)，**顺序是乱的，实现时务必查表**；`0` 声调**不在 vocab**，会变成 unk。

### 3.3 音节编码规则（可直接落地）

- 一个音节 = `ZH_MAP[声母] + ZH_MAP[韵母] + 调号`，**三者直接相连，无分隔符**。
  - `帮 bang1` → `ㄅ` + `ㄤ` + `1` = `ㄅㄤ1`
  - `天 tian1` → `ㄊ` + `言` + `1` = `ㄊ言1`（不是 `ㄊㄧㄢ1`）
  - `我 wo3` → 零声母 + `我` + `3` = `我3`
  - `十 shi2` → `ㄕ` + `十` + `2` = `ㄕ十2`
  - `字 zi4` → `ㄗ` + `ㄭ` + `4` = `ㄗㄭ4`
- 儿化：把 `R` 插到韵母与调号之间，`那儿 na4r` → `ㄋㄚR4`；`小院儿` → `ㄒ要3元R4`。
- 词边界：jieba 词之间插入 `/`（id 7）；`_` 连接的 phone 序列最终被 `''.join` 掉。
- 标点：`map_punctuation` 会在标点后加空格，所以 `，` → `, `（id 3 + id 16），`？` → `? `。
- 数字：由 `cn2an` 转中文再走 G2P（`2025年` → `二零二五年` → `ㄦ4ㄌ应2ㄦ4/ㄨ3ㄋ言2`）。

> 注意：`z/c/s` 后的 `i` 用 `ㄭ`(ii)，`zh/ch/sh/r` 后的 `i` 用 `十`(iii)。这是移植时最容易漏的一条。

## 4. voice `.pt` 实测

| 项 | 值 |
| --- | --- |
| 文件数 | 103（与 README「2 langs & 103 voices」一致） |
| 张量形状 | **全部** `(510, 1, 256)`，`float32`，stride `(256,256,1)`，每文件 130,560 个 float ≈ 523 KB |
| 语义 | StyleTTS2 style vector：`[:, :128]` = style mean（送 decoder），`[:, 128:]` = style std（送 duration/F0 predictor） |
| 索引方式 | `KPipeline.infer` 里 `pack[len(ps)-1]`——**按 phoneme 字符串长度取行**，所以 510 行 = 支持 1..510 个 phoneme |
| 前缀 | `zf_` 55、`zm_` 45（合计 100 个中文：zf 女、zm 男，id **1–100 无缺口**）、`af_` 2（maple, sol）、`bf_` 1（vale） |

> **风格随长度变化**：不是「一个 voice 一个向量」，而是「一个 voice 一张 510×256 的表」——长度 L 决定取哪一行。这也是长句表现与短句不同的直接原因（训练时长度分布没覆盖的行会被外推）。

## 5. v1.0 与 v1.1-zh 的 config / vocab 对照

| 字段 | v1.0 | v1.1-zh |
| --- | --- | --- |
| `n_token` | **178** | **178**（一致） |
| `len(vocab)` | 114 | 171 |
| `style_dim` | 128 | 128 |
| `max_dur` | 50 | 50 |
| `istftnet` 全部参数 | 完全相同 | 完全相同 |
| `plbert` | 完全相同 | 完全相同 |
| `hidden_dim` / `n_layer` / `dim_in` / `n_layer` | 相同 | 相同 |
| 权重 SHA256 | `496dba11…` | `b1d8410f…`（不同） |
| voice 数 | 54 | 103 |

**集合运算（python 实测）**：共同符号 **105**，仅 v1.0 有 **9**，仅 v1.1 有 **66**。两者**不是完全相同**，但**共同部分 id 全部一致**（105/105 同 id 同符号）。

### 5.1 仅 v1.0 有（v1.1 已删除）的 9 个符号

| char | v1.0 id | 说明 |
| :-: | ---: | --- |
| `ꭧ` | 23 | LATIN SMALL LETTER TS DIGRAPH WITH RETROFLEX HOOK |
| `ɚ` | 85 | r-colored schwa |
| `ɥ` | 99 | turned h |
| `ɻ` | 126 | retroflex approximant |
| `ɤ` | 140 | 半闭后不圆唇元音 |
| `↓` | 169 | 三声（legacy zh IPA 调符） |
| `→` | 171 | 一声（legacy zh IPA 调符） |
| `↗` | 172 | 二声（legacy zh IPA 调符） |
| `↘` | 173 | 四声（legacy zh IPA 调符） |

### 5.2 ⚠️ 同 id 不同符号（embedding 迁移的雷区，共 9 行）

| id | v1.0 符号 | v1.1-zh 符号 |
| ---: | :-: | :-: |
| 23 | `ꭧ` | `ㄓ` |
| 85 | `ɚ` | `ㄦ` |
| 99 | `ɥ` | `月` |
| 126 | `ɻ` | `ㄖ` |
| 140 | `ɤ` | `ㄜ` |
| 169 | `↓` | `3` |
| 171 | `→` | `1` |
| 172 | `↗` | `2` |
| 173 | `↘` | `4` |

### 5.3 仅 v1.1 有（新增）的 66 个符号

57 个新 id：`7, 30, 32, 34, 37, 38, 40, 49, 73, 74, 79, 84, 88, 89, 91, 93, 94, 95, 96, 97, 98, 100, 104, 105, 106, 107, 108, 109, 117, 121, 122, 124, 127, 134, 137, 141, 144, 145, 146, 149, 150, 151, 152, 153, 154, 155, 159, 160, 161, 163, 165, 166, 167, 168, 170, 175, 176`；加上 9 个被重分配的 id，共 66 个符号（**65 个中文 token**：21 声母 + 17 单码位韵母 + 21 汉字韵母 + `R` + 5 个调号；外加 `/` 1 个结构符）。

**结论**：
- **英文侧兼容**：v1.1 保留了 v1.0 全部 105 个 IPA/diacritic/punct 符号（14 个标点/空格 + 91 个 IPA 与变音符）且 id 不变——v1.0 的英文 embedding 行可原样复用。
- **中文侧不兼容**：v1.0 的中文是用 IPA+箭头调符（`misaki.zh.ZHG2P(version=None)` legacy 路径），v1.1 换成注音+数字调号。把 legacy G2P 的输出喂给 v1.1 会**大面积丢符号**（见 §6.5）。

## 6. G2P 实测（venv: `.venvs/g2p`）

```text
python 3.12.9 / kokoro 0.9.4 / misaki 0.9.4 / torch 2.15.0 / espeakng-loader 0.2.4
soundfile 0.14.0 / pypinyin 0.55.0 / jieba 0.42.1 / cn2an 0.5.24 / transformers 5.22.2 / spacy 3.8.18
```

### 6.1 中文 phoneme 串（`lang_code='z'`, `repo_id='hexgrad/Kokoro-82M-v1.1-zh'`, 不带 en_callable）

| # | 文本 | phoneme 串 | len(ps) |
| --- | --- | --- | ---: |
| 1 | 你好，今天天气怎么样？ | `ㄋㄧ2ㄏㄠ3, ㄐ阴1ㄊ言1ㄊ言1ㄑㄧ4/ㄗㄣ3ㄇㄜ5阳4?` | 30 |
| 2 | 我爱北京天安门。 | `我3/ㄞ4/ㄅㄟ3ㄐ应1/ㄊ言1ㄢ1ㄇㄣ2.` | 22 |
| 3 | 真的吗？太好了！我们走吧。 | `ㄓㄣ1ㄉㄜ5/ㄇㄚ5? ㄊㄞ4ㄏㄠ3ㄌㄜ5! 我3ㄇㄣ5/ㄗㄡ3/ㄅㄚ5.` | 37 |
| 4 | 2025年2月26日，价格为1234.5元，增长了30%。 | `ㄦ4ㄌ应2ㄦ4/ㄨ3ㄋ言2/ㄦ4月4/ㄦ4ㄕ十2ㄌ又4ㄖ十4, ㄐ压4ㄍㄜ2/为4/ㄧ1ㄑ言1ㄦ4ㄅㄞ3/ㄙㄢ1ㄕ十2ㄙㄭ4ㄉ言3/ㄨ3元2, ㄗㄥ1ㄓㄤ3/ㄌㄜ5/ㄅㄞ3ㄈㄣ1ㄓ十1ㄙㄢ1ㄕ十2.` | 99 |
| 5 | 人工智能技术在过去十年中…部署困难等一系列现实问题。（100 汉字，见 §8） | `ㄖㄣ2ㄍ中1ㄓ十4ㄋㄥ2/ㄐㄧ4ㄕㄨ4/ㄗㄞ4/ㄍ我4ㄑㄩ5/ㄕ十2ㄋ言2/ㄓ中1/ㄑㄩ3ㄉㄜ5/ㄌㄜ5/ㄌ应4ㄖㄣ2ㄓㄨ3ㄇㄨ4/ㄉㄜ5/ㄐ阴4ㄓㄢ3, 又2ㄑㄧ2/ㄕ十4/ㄗㄞ4/ㄗㄭ4ㄖㄢ2ㄩ3言2/ㄔㄨ2ㄌㄧ3/ㄌ应3ㄩ4, ㄉㄚ4ㄍ为1ㄇㄛ2/ㄩ4/ㄒ云4ㄌ言4/ㄇㄛ2ㄒ应2/ㄉㄜ5/ㄔㄨ1ㄒ言4/ㄔㄜ4ㄉㄧ3ㄍㄞ3ㄅ言4/ㄌㄜ5/我3ㄇㄣ5/ㄩ3/ㄐㄧ4ㄙ万4ㄐㄧ1/ㄐ要1ㄏㄨ4/ㄉㄜ5/ㄈㄤ1ㄕ十4, ㄉㄢ4ㄕ十4/ㄓㄜ4ㄒㄝ1/ㄇㄛ2ㄒ应2/ㄝ3/ㄉㄞ4ㄌㄞ2/ㄌㄜ5/ㄐㄧ4ㄙ万4ㄔㄥ2ㄅㄣ3/ㄍㄠ1, ㄊ为1ㄌㄧ3/言2ㄔ十2/ㄉㄚ4/ㄧ3ㄐㄧ2/ㄅㄨ4ㄕㄨ3/ㄎ文4ㄋㄢ5/ㄉㄥ3/ㄧ2ㄒㄧ4ㄌㄝ4/ㄒ言4ㄕ十2/文4ㄊㄧ2.` | 326 |

要点：
- 标点后跟一个**空格** token（id 16）：`ㄏㄠ3, ㄐ…`。
- 词间有 `/`（id 7）：`ㄐㄧ4ㄕㄨ4/ㄗㄞ4/ㄍ我4ㄑㄩ5`。
- 数字走 `cn2an` 全中文读法（`2025`→`二零二五`→`ㄦ4ㄌ应2ㄦ4/ㄨ3`，`1234.5`→`一千二百三十四点五`，`30%`→`百分之三十`）。
- 中英混读（未传 en_callable）：`帮我 check 一下 latency 和 QPS` →

  `ㄅㄤ1/我3 ❓ ㄧ2ㄒ压4 ❓ ㄏㄜ2 ❓`（len 22，3 个 `❓`=U+2753，**不在 vocab**）

### 6.2 `en_callable` 生效后（hexgrad `make_zh.py` 的写法）

```python
en_pipeline = KPipeline(lang_code='a', repo_id='hexgrad/Kokoro-82M-v1.1-zh', model=False)
en_callable = lambda text: next(en_pipeline(text)).phonemes
zh_pipeline = KPipeline(lang_code='z', repo_id='hexgrad/Kokoro-82M-v1.1-zh', en_callable=en_callable)
```

| 文本 | phoneme 串 | unk |
| --- | --- | --- |
| `帮我 check 一下 latency 和 QPS` | `ㄅㄤ1/我3 ʧˈɛk ㄧ2ㄒ压4 lˈAtᵊnsi ㄏㄜ2 kjˌupˌiˈɛs` | 无 |

token id 序列（`config.vocab`）：

```text
ㄅ 30 / 我 168 3 169 · ʧ 133 ˈ 156 ɛ 86 k 53 · ㄧ 127 2 172 ㄒ 93 压 145 4 173 · l 54 ˈ 156 A 24 t 62 ᵊ 42 n 56 s 61 i 51 · ㄏ 88 ㄜ 140 2 172 · k 53 j 52 ˌ 157 u 63 p 58 ˌ 157 i 51 ˈ 156 ɛ 86 s 61
完整 ids = [30,122,171,7,168,169,16,133,156,86,53,16,127,172,93,145,173,16,54,156,24,62,42,56,61,51,16,88,140,172,16,53,52,157,63,58,157,51,156,86,61]
```

即：**中文段落用注音、英文词用 IPA，两者在同一个 phoneme 串里用空格拼接**——code-switch 不需要额外 token 或语言标记。

### 6.3 单个英文词的 `en_callable` 输出

| 词 | IPA | 备注 |
| --- | --- | --- |
| check | `ʧˈɛk` | |
| latency | `lˈAtᵊnsi` | TRAP→`A`(id 24)、schwa→`ᵊ`(id 42) |
| QPS | `kjˌupˌiˈɛs` | 字母名逐字读 |
| water | `wˈɔTəɹ` | flap→`T`(id 36) |
| bird | `bˈɜɹd` | 不用 `ɚ` |

**misaki 0.9.4 的 en 输出在实测范围内对 v1.1 vocab 完全覆盖**（40+ 词/句，0 个 missing）。它把美式英语的 `ɾ→T`、`e^ɪ→A`、`a^ʊ→W`、`ɔ^ɪ→Y`、`o^ʊ→O` 等压成大写替代符——这也是 vocab 里 `A I O Q T W Y` 这些大写字母的来源，**它们不是字母，是元音替代码**。

### 6.4 `KPipeline` 是否接受 `en_callable` —— 是

kokoro 0.9.4 `KPipeline.__init__` 签名含 `en_callable: Optional[Callable[[str], str]] = None`，只在 `lang_code=='z'` 时透传给 `misaki.zh.ZHG2P`。**不传时**：构造期打印 `Warning: en_callable is None, so English may be removed`，运行时英文段被替换为 `unk='❓'`，而 `KModel.forward` 用 `filter(lambda i: i is not None, ...)` **静默丢弃**——不报错、不告警、日志里也没有，只是听起来「英文词消失了」（中文不受影响）。

### 6.5 用错 G2P 路径会怎样（严重陷阱）

`KPipeline.__init__` 里有这行：

```python
version=None if repo_id.endswith('/Kokoro-82M') else '1.1'
```

即：**`repo_id` 字符串决定 G2P 分支**。若你沿用默认 `repo_id='hexgrad/Kokoro-82M'` 却加载 v1.1-zh 权重：

```text
legacy PS: ni↓xau↓, ʨi→ntʰjɛ→ntʰjɛ→nʨʰi↘ ʦə↓nmɤja↘ŋ?
不在 v1.1 vocab 的符号: ↓ ↓ → → → ↘ ↓ ɤ ↘   （9/30 个字符被静默丢弃）
v1.1   PS: ㄋㄧ2ㄏㄠ3, ㄐ阴1ㄊ言1ㄊ言1ㄑㄧ4/ㄗㄣ3ㄇㄜ5阳4?
```

## 7. espeak-ng / `espeakng-loader` 依赖实测

**本机状态**：`which espeak-ng` / `which espeak` 均为空，`brew list` 无 espeak——**系统没装 espeak-ng**。

| 检查项 | 结果 |
| --- | --- |
| `espeakng_loader` wheel 内容 | `libespeak-ng.dylib`、`libespeak-ng.1.dylib`、`libespeak-ng.1.52.0.dylib` + 完整 `espeak-ng-data/`（含各语言 `*_dict`） |
| `EspeakG2P(language='es')('hola mundo')` | ✅ `ˈola mˈundo`（无系统 espeak 也能跑） |
| `EspeakFallback(british=False)` | ✅ 构造成功（注意 `__call__` 收的是 MToken 而不是 str） |
| 英文 OOD 词（无 fallback 时） | `Bnxyzq`/`Kokoro`/`Nguyen` → **空串**（整词消失） |
| 英文 OOD 词（有 fallback 时） | `bˌiˈɛnzˈIzk` / `kəkˈɔɹO` / `nˈujɛn` |

**结论**：
- **不需要系统 espeak-ng**（macOS arm64 上 wheel 自带 `libespeak-ng.dylib` + `espeak-ng-data`，已实测通过；该 wheel 另有 manylinux/musllinux 版本，Linux 上同理，但本审计只在 macOS 验证）。
- 但 **`espeakng-loader` 不能少**。`kokoro/pipeline.py` 顶部 `from misaki import en, espeak`，而 `misaki/espeak.py` 第 1–10 行就在 import 期执行 `import espeakng_loader` + `EspeakWrapper.set_library(...)`。
- 屏蔽 `espeakng_loader`/`phonemizer` 实测结果：

```text
--- import kokoro ---                    FAIL: ImportError (phonemizer)
--- from misaki import zh ---            OK      ← 纯中文 G2P 不依赖 espeak
--- from misaki import en ---            OK
--- KPipeline(lang_code='z') ---         FAIL: ImportError (phonemizer)
```

也就是说：**连纯中文推理都起不来**，因为 `kokoro` 包把 `misaki[en]` 声明为硬依赖（`Requires-Dist: misaki[en]>=0.9.4`）。若做纯中文 distillation 且想摆脱 espeak，可绕开 `KPipeline`，直接用 `misaki.zh.ZHG2P(version='1.1')` + 自己的 vocab 查表（`misaki.zh` 只依赖 pypinyin/jieba/cn2an）。
- 另一个坑：`misaki.en` 首次运行若缺 `en_core_web_sm`，会用 `spacy.cli.download()` **自动 pip 安装**；本机在 `CONDA_PREFIX` 存在时它把包装进了 miniconda3 而不是 venv（`Using Python 3.12.1 environment at: /Users/greener/miniconda3`）。建议预先显式安装到 venv：

```bash
uv pip install --python .venvs/g2p/bin/python \
  "https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
```

## 8. 长句「rushing」与官方 `speed_callable`

**官方原文（`samples/make_zh.py`，逐字）**：

```python
# HACK: Mitigate rushing caused by lack of training data beyond ~100 tokens
# Simple piecewise linear fn that decreases speed as len_ps increases
def speed_callable(len_ps):
    speed = 0.8
    if len_ps <= 83:
        speed = 1
    elif len_ps < 183:
        speed = 1 - (len_ps - 83) / 500
    return speed * 1.1
```

- 来源 1（一手，官方 sample）：<https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh/blob/main/samples/make_zh.py>
- 来源 2（v1.0 声音说明，含 goldilocks 区间与 rushing 描述）：<https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md>
  > "Most voices perform best on a **goldilocks range** of 100-200 tokens out of ~500 possible… **Rushing** on long utterances, especially over 400 tokens. You can chunk down to shorter utterances or adjust the `speed` parameter to mitigate this."
- 来源 3（issue 中流传的同一片段）：<https://github.com/hexgrad/kokoro/issues/151>

**机制**：`KPipeline.infer` 里 `if callable(speed): speed = speed(len(ps))`，然后 `pack[len(ps)-1]` 取 style 行。所以 `speed_callable` 是「按 phoneme 长度动态降速」，长度越长有效 speed 越小（83 以内 = 1.1×，183 以上 = 0.88×）。

**本机实测**（`zf_001`，CPU，torch 2.15.0）：

| 文本 | len(ps) | speed | 有效 speed | 音频时长 | 生成耗时 |
| --- | ---: | --- | ---: | ---: | ---: |
| 你好，今天天气怎么样？ | 30 | 1 | 1.000 | 2.98 s | 0.52 s |
| 你好，今天天气怎么样？ | 30 | speed_callable | 1.100 | 2.70 s | 0.41 s |
| 长句（100 汉字） | 326 | 1 | 1.000 | 19.50 s | 2.81 s |
| 长句（100 汉字） | 326 | speed_callable | 0.880 | 21.10 s | 2.53 s |

**另一个必须知道的截断**（比 rushing 更致命）：

```text
chars= 100  phonemes= 326  ratio=3.26
chars= 200  phonemes= 653  ratio=3.27
chars= 300  phonemes= 980  ratio=3.27
KPipeline('z') 传 300 汉字 → 单 chunk（阈值 400 字符）→ ps_len=510  ← 被静默截断，丢 48% 文本
```

`KPipeline` 对 `z` 的切块是 **400 个字符**，而模型上限是 **510 个 phoneme**；中文 ≈3.27 phoneme/char，所以字符阈值比 phoneme 阈值宽 2.6 倍。**必须自己按 phoneme 长度切**（≤ 83 最稳，≤ 250 可接受，硬上限 510）。

## 9. Model card 事实

| 项 | 内容 |
| --- | --- |
| License | **Apache-2.0**（`cardData.license` 确认） |
| 基座 | `hexgrad/Kokoro-82M`（v1.0） |
| 发布时间 | 2025-02-26 |
| 训练数据 | **>100 hours**；其中中文 **100 位说话人**来自 LongMaoData（龙猫数据，专业数据集公司，免费许可授予） |
| 语言 & voice | **2 langs & 103 voices**：100 中文（zf 55 / zm 45）+ 3 英文（af_maple, af_sol, bf_vale） |
| 英文数据 | 仅 3 小时众包合成数据：Maple（美音女，1h）、Sol（美音女，1h）、Vale（英音女，1h） |
| 训练成本 | 120 A100-80GB hours ≈ $110（累计 1120 小时 ≈ $1110） |
| SHA256 | `b1d8410fa44dfb5c15471fd6c4225ea6b4e9ac7fa03c98e8bea47a9928476e2b` |
| 下载/点赞 | 76,178 downloads / 247 likes |

**关于英文质量的官方表述**（README 原文要点）：
- "This model is **not a strict upgrade** over its predecessor since it **drops many voices**, but it is released early to gather **feedback on new voices and tokenization**."
- "Aside from the Chinese dataset and the 3 hours of English, the rest of the data was left behind for this training run."
- 含义：英文只剩 3 个 voice、3 小时合成数据；**英文能力显著弱于 v1.0**（v1.0 是 8 langs & 54 voices、few hundred hrs）。

**关于 language grade**：v1.1-zh 仓库**没有** `VOICES.md` / `EVAL.md` / `SAMPLES.md`（HF API 文件列表已确认：只有 README、config.json、pth、samples/、voices/），**103 个 voice 没有任何官方 grade**。grade 体系只存在于 v1.0 的 `VOICES.md`（Target Quality / Training Duration / Overall Grade A–F），其中 v1.0 的 8 个中文 voice（zf_xiaobei 等）grade 均为 **D**，说明当时中文训练数据只有 MM minutes 级。v1.1-zh 用 100 人 >100h 数据替换，但官方未重新评级。

**intended use**：README 未写专门章节；沿用 v1.0 的定位（open-weight TTS，Apache-2.0，可商用部署，API 市场价 <$1/M chars），并明确 `pipeline_tag: text-to-speech`。v1.1-zh README 的 Usage 只有 Colab 片段 + "TODO: Improve usage"。

## 10. 对 distillation 的直接结论与风险清单

| # | 结论 / 风险 | 建议 |
| --- | --- | --- |
| 1 | 词表 178 槽位 / 171 符号，**中文只用 65 个 zh token（含 `R`）+ `/`** | student 词表可裁到 ~80（中文 66 + 英文 IPA 子集），但要保留 id 0 pad |
| 2 | 105 个共享符号（14 标点/空格 + 91 IPA）id 与 v1.0 **完全一致** | 若 student 只需中文，可丢掉 91 个 IPA 行 + 部分标点，裁剪后必须重映射 id |
| 3 | **9 个 id 语义被换掉**（23/85/99/126/140/169/171/172/173） | 绝对不要「按 id 对齐 v1.0 权重」而不查符号表 |
| 4 | `❓`/`0` 声调/被删 IPA 符号会被**静默丢弃**，无 warning | 训练数据生成时加断言：`set(ps) ⊆ vocab`，否则统计丢弃率 |
| 5 | 英文段**必须** `en_callable`，否则英文词消失 | 数据管线固定注入 `en_callable`；或直接用带 `[word](/ipa/)` 标记的文本 |
| 6 | `repo_id` 决定 G2P 分支（`endswith('/Kokoro-82M')`） | 显式传 `hexgrad/Kokoro-82M-v1.1-zh`，否则拿到 legacy IPA（9/30 丢符号） |
| 7 | 按 **phoneme** 而非字符切块；>510 静默截断 | 目标 83–250 phoneme/条；数据生成时记录 `len(ps)` 分布 |
| 8 | style 表 `(510,1,256)` 按 `len(ps)-1` 取行；>83 开始 rushing | distillation 时把 `len(ps)` 作为条件输入/分桶，避免学生模型继承长度外推问题 |
| 9 | `espeakng-loader` 是 `import kokoro` 的硬依赖 | 训练/推理镜像里固定该 wheel 版本；纯中文可绕开 KPipeline |
| 10 | style_dim 128（mean+std 各 128） | student 若改 style 维度，loss 需在 style 空间对齐或改用 speaker id |

---

*审计脚本与原始输出：`.tmp/exp2.py`~`.tmp/exp7.py`（临时目录，可删）；venv 位于 `.venvs/g2p`。*

## 11. 复现命令

```bash
cd /Users/greener/project/paradee-zh
uv venv .venvs/g2p --python 3.12
uv pip install --python .venvs/g2p/bin/python kokoro soundfile "misaki[zh,en]" espeakng-loader
# 需要英文 G2P（en_callable / lang_code='a'）时额外装 spacy 模型：
uv pip install --python .venvs/g2p/bin/python \
  "https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"

# 纯 phoneme（不需要下载权重，但 import kokoro 仍需 espeakng-loader）：
env -u CONDA_PREFIX -u VIRTUAL_ENV .venvs/g2p/bin/python - <<'PY'
from kokoro import KPipeline
en = KPipeline(lang_code='a', repo_id='hexgrad/Kokoro-82M-v1.1-zh', model=False)
zh = KPipeline(lang_code='z', repo_id='hexgrad/Kokoro-82M-v1.1-zh', model=False,
               en_callable=lambda t: next(en(t)).phonemes)
for s in ["你好，今天天气怎么样？", "帮我 check 一下 latency 和 QPS"]:
    print(s, '->', zh.g2p(s)[0])
PY
```

产物路径：本文件 `reference/research/kokoro-zh.md`；临时脚本 `.tmp/exp2.py`…`.tmp/exp7.py`、`.tmp/gen_md*.py`。
