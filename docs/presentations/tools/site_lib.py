#!/usr/bin/env python3
"""Shared build helpers for docs/presentations.

The site is generated, not hand-maintained: seven pages, in two languages, share one
HTML shell, and every number that appears in a chart also appears in the JSON that the
chart reads. That is what makes the "no invented numbers" property checkable (see
scripts/check_presentations.py).

Two languages, one structure. A page function is written once. Prose goes through
L(english, chinese), labels through t(key); the structural part - figures, tables,
anchors, chapter numbering - is shared, so the English and the Chinese page cannot
drift apart structurally: they are the same build with a different string table.

Run the builder from anywhere:

    python3 docs/presentations/tools/build_site.py          # write the pages
    python3 docs/presentations/tools/build_site.py --check   # fail if stale
"""
import difflib
import html
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(SITE))

MIB = 1024.0 * 1024.0

# --------------------------------------------------------------------------
# Languages
#
# English is the default (repository policy). Chinese pages live one directory
# down, which is the only structural difference between the two builds: every
# asset and repository link gains a "../" prefix, handled in one place (up()).
# --------------------------------------------------------------------------
LANGS = ("en", "zh")
LANG_DIR = {"en": "", "zh": "zh-CN"}
LANG_TAG = {"en": "en", "zh": "zh-CN"}
LANG_SELF = {"en": "English", "zh": "中文"}

_state = {"lang": "en"}


def set_lang(lang):
    """Select the language for everything built after this call."""
    if lang not in LANG_DIR:
        raise ValueError("unknown language: " + str(lang))
    _state["lang"] = lang


def get_lang():
    return _state["lang"]


def up():
    """Prefix that reaches the site root from the current page's directory."""
    return "../" if _state["lang"] == "zh" else ""


# --------------------------------------------------------------------------
# Outbound destinations. The site itself stays offline: no CDN, no font, no image on
# the network (check_presentations.py still forbids every external *resource*). But a
# reader who wants to HEAR the model should not have to go back to GitHub for the link,
# so exactly these four are allowed as navigation. Keep the list short and declare it:
# the gate fails on any external <a href> that is not in EXTERNAL_LINKS.
# --------------------------------------------------------------------------
SPACE_URL = "https://huggingface.co/spaces/greenerdalii/shuo-tts-demo"
CARD_URL = "https://huggingface.co/greenerdalii/shuo-tts"
MS_SPACE_URL = "https://www.modelscope.cn/studios/greener/shuo-tts-demo"
MS_CARD_URL = "https://www.modelscope.cn/models/greener/shuo-tts"
EXTERNAL_LINKS = (SPACE_URL, CARD_URL, MS_SPACE_URL, MS_CARD_URL)


def L(english, chinese):
    """The one inline translation helper: prose, in both languages, at the call site."""
    return chinese if _state["lang"] == "zh" else english


def Z(english, chinese):
    """Mark a string pair for later resolution (used by data that outlives one page)."""
    return (english, chinese)


def loc(value):
    """Resolve a pair produced by Z(); pass plain values through unchanged."""
    if isinstance(value, tuple) and len(value) == 2:
        return value[1] if _state["lang"] == "zh" else value[0]
    return value


# --------------------------------------------------------------------------
# Navigation. Order is the reading order of the site.
# --------------------------------------------------------------------------
NAV = [
    ("index.html", Z("Overview", "总览"), Z("The model in one page", "一页看懂这个项目")),
    ("background.html", Z("Background", "背景"), Z("The problem, in plain words", "先用大白话讲清楚问题")),
    ("model.html", Z("Model", "模型"), Z("Inside ShuoTTS v3.2 P8M2 & legacy 8M", "拆开 ShuoTTS v3.2 单文件与 8M 模型")),
    ("training.html", Z("Training", "训练"), Z("How the weights were made", "权重是怎么造出来的")),
    ("benchmarks.html", Z("Benchmarks", "评测"), Z("How it compares to other engines", "和其他引擎比怎么样")),
    ("journey.html", Z("Versions", "版本"), Z("Paradee-zh v1/v2 → ShuoTTS v3", "从 Paradee-zh 到 ShuoTTS 的演进")),
    ("limits.html", Z("Limits", "边界"), Z("What it cannot do, and how to read numbers", "它做不到什么，数字该怎么读")),
]

SYSTEMS = [
    # id, display name (proper noun: not translated), short note shown under the name
    ("v32_native", "ShuoTTS v3.2.0 (2-Step P8M2)", Z("flagship - FST + Shortcut-Free NeuralG2P v3.2 + 2-step DiT + Vocos (Fair v2)", "旗舰版 · 泛化 FST + 去捷径前端 + 2 步流匹配 + 原版 Vocos（Fair v2）")),
    ("v31_native", "ShuoTTS v3.1.0 (4-Step P8M2)", Z("prev v3.1 - NeuralG2P v3.1 + S3-v3 4-step Flow-Matching + Vocos", "上代 v3.1 · 纯神经前端 + S3-v3 4 步流匹配 + Vocos")),
    ("v25_native", "ShuoTTS v3.0.0 (4-Step P8M2)", Z("prev v3.0 - single-file Flow-Matching + g2pO + Vocos", "早期 v3.0 · 单文件流匹配 + g2pO + Vocos")),
    ("v2_native", "Paradee-zh v2.0 (Rust 8M)", Z("legacy compact 8M - pure-Rust native runtime", "历史超轻 8M · 纯 Rust 原生运行时")),
    ("ours", "Paradee-zh v1.2.1 (ONNX)", Z("legacy 8M weights - int8 ONNX + Python", "历史 8M 权重 · int8 ONNX + Python")),
    ("kokoro82m", "Kokoro-82M", Z("the v1/v2 teacher, fp32 PyTorch", "v1/v2 教师 · fp32 PyTorch")),
    ("piper", "Piper", Z("VITS, one voice per language", "VITS，每种语言一个音色")),
    ("melotts", "MeloTTS", Z("VITS + BERT prosody", "VITS + BERT 韵律")),
    ("primetts21", "PrimeTTS v2.1", Z("MB-iSTFT-VITS, 16 kHz", "MB-iSTFT-VITS，16 kHz")),
    ("qwen3_17b", "Qwen3-TTS-1.7B", Z("1.92B v3 teacher family (T4 GPU)", "1.92B v3 教师族（T4 GPU）")),
    ("qwen3_06b", "Qwen3-TTS-0.6B", Z("0.91B autoregressive LM (T4 GPU)", "0.91B 自回归语音大模型（T4 GPU）")),
    ("voxcpm15", "VoxCPM1.5", Z("0.89B 44.1 kHz (T4 GPU; 0.19x M1 CPU)", "0.89B 44.1 kHz（T4 GPU；M1 CPU 0.19×）")),
    ("cosyvoice2", "CosyVoice2-0.5B", Z("0.64B LLM+Flow+HiFT (T4 GPU)", "0.64B LLM+Flow+HiFT（T4 GPU）")),
    ("f5tts", "F5-TTS Base", Z("351M 32-step DiT, no ZH TN (T4 GPU)", "351M 32 步 DiT，无中文 TN（T4 GPU）")),
]


# --------------------------------------------------------------------------
# UI string table.
#
# One table for everything that is a *label* rather than prose: chapter chrome,
# figure furniture, chart axes, metric names. Python reads it through t(); the
# same table is serialised into assets/data.js so the client-side figures use the
# identical wording - a chart axis and its caption cannot disagree.
# --------------------------------------------------------------------------
UI = {
    "rail_title": Z("On this page", "本页目录"),
    "rail_foot": Z("Every figure is generated from the same JSON that the caption quotes. Sources are listed at the bottom of each page.",
                   "每张图都由图注引用的同一份 JSON 生成。每页底部都列了出处。"),
    "prev": Z("Previous", "上一章"),
    "next": Z("Next", "下一章"),
    "skip": Z("Skip to content", "跳到正文"),
    "plain": Z("In plain words", "一句话说"),
    "note": Z("Note", "注"),
    "warn": Z("Caveat", "注意"),
    "figure": Z("Figure", "图"),
    "table": Z("Table", "表"),
    "see_numbers": Z("see the numbers", "看数字"),
    "step_n": Z("Step {n}", "第 {n} 步"),
    "step_prev": Z("Back", "上一步"),
    "step_next": Z("Next step", "下一步"),
    "check_title": Z("Check yourself", "自己验一验"),
    "check_hint": Z("Answer", "答案"),
    "lang_switch": Z("Language", "语言"),
    "other_lang": Z("Chinese", "English"),
    "better_lower": Z("lower is better", "越低越好"),
    "better_higher": Z("higher is better", "越高越好"),
    "na": Z("n/a", "无"),
    "no_comparable": Z("no comparable voice", "没有可比的音色"),
    "choose_metric": Z("Choose a metric", "选一个指标"),
    # metric names and their one-line descriptions (charts and tables share these)
    "label.zh_cer": Z("Mandarin CER", "普通话 CER"),
    "label.en_wer": Z("English WER", "英文 WER"),
    "label.cs_cer": Z("Code-switch CER", "混读 CER"),
    "label.cs_recall": Z("English-word recall", "英文词召回"),
    "label.utmos_zh": Z("UTMOS22, Mandarin", "UTMOS22（普通话）"),
    "label.utmos_en": Z("UTMOS22, English", "UTMOS22（英文）"),
    "label.rtf": Z("Speed", "速度"),
    "label.rss_mb": Z("Peak memory", "峰值内存"),
    "label.weights_mib": Z("Weight file", "权重文件"),
    "label.params_m": Z("Parameters", "参数量"),
    "note.zh_cer": Z("200 sentences, held out, scored by Paraformer-zh",
                     "200 句留出集，Paraformer-zh 打分"),
    "note.en_wer": Z("100 sentences, held out, scored by Whisper large-v3",
                     "100 句留出集，Whisper large-v3 打分"),
    "note.cs_cer": Z("100 mixed sentences; Piper has no code-switch voice",
                     "100 句混读；Piper 没有混读音色"),
    "note.cs_recall": Z("share of mixed-in English terms the transcript keeps",
                        "转写里保留下来的英文术语比例"),
    "note.utmos_zh": Z("automated proxy, comparable only within one instrument",
                       "自动指标，只在同一把尺子内可比"),
    "note.utmos_en": Z("automated proxy, comparable only within one instrument",
                       "自动指标，只在同一把尺子内可比"),
    "note.rtf": Z("single-stream RTF: compact arms on M1 Pro CPU (v3.2/v3.1/v2.0 = 1T); 0.35B-1.9B large models on NVIDIA T4 GPU (BS=1)",
                  "单流实时倍率：端侧轻模型在 M1 Pro CPU 实测（v3.2/v3.1/v2.0 为单核）；0.35B–1.9B 大模型在 NVIDIA T4 GPU（BS=1）实测"),
    "note.rss_mb": Z("whole process including the text front end", "整个进程，含文本前端"),
    "note.weights_mib": Z("the model file alone", "只算模型文件"),
    "note.params_m": Z("count, not file size", "数的是个数，不是文件大小"),
    # chart furniture
    "sizes_legend": Z("3-segment linear stack: Model Weights (dark) + Front-End/Dicts (mid) + Engine/Python/PyTorch (light). ShuoTTS v3.2.0 is 94.7% pure model.",
                      "三段线性堆积：模型本体（深色）+ 前端/词典（中灰）+ 引擎/Python/PyTorch（浅灰）。ShuoTTS v3.2.0 高达 94.7% 为纯模型本体。"),
    "sizes_model": Z("Model weights", "模型本体"),
    "sizes_fe": Z("Front-end / dicts / BERT", "前端 / 词典 / BERT"),
    "sizes_rt": Z("Engine / Python / PyTorch", "引擎 / Python / PyTorch"),
    "sizes_aria": Z("Stacked full-stack disk footprint across 14 systems", "14 系统全栈磁盘堆积开销"),
    "tier_shuo": Z("SHUOTTS FAMILY · M1 PRO CPU", "SHUOTTS 家族 · M1 PRO CPU"),
    "tier_edge": Z("COMPACT EDGE BASELINES · M1 PRO CPU", "端侧轻模型基线 · M1 PRO CPU"),
    "tier_large": Z("MODERN 0.35B–1.9B LARGE MODELS · NVIDIA T4 GPU (BS=1)", "现代 0.35B–1.9B 大参数模型 · NVIDIA T4 GPU (BS=1)"),
    "fm_play": Z("▶ Animate 2-step Flow", "▶ 动画演示 2 步流匹配"),
    "fm_straight": Z("2-Step Tapered Flow", "2 步频带渐变流匹配"),
    "fm_mse": Z("Plain MSE (blurry)", "普通 MSE（略糊）"),
    "fm_aria": Z("Interactive 2-step Flow-Matching ODE and Mel spectrogram formation", "交互式 2 步流匹配轨迹与 Mel 频谱成形图"),
    "fm_step0": Z("t = 0.00 (Seeded Gaussian noise x₀): pure deterministic static, zero speech structure yet — exact frame count already locked by Global RoPE Duration.",
                  "t = 0.00（确定性高斯噪声 x₀）：此时还是纯随机雪花，但全局 RoPE 时长预测器已把每个音节的精确帧数锁定。"),
    "fm_step1": Z("t = 0.25 (Mid-pass 1 interpolation): coarse vowel formants and word boundaries are already crystallizing along the straight optimal-transport rail.",
                  "t = 0.25（第 1 步中途插值）：沿着最优传输直线，元音轮廓与词间停顿骨架迅速浮现。"),
    "fm_step2": Z("t = 0.50 (Euler Step 1 of 2): one huge straight jump locks Mandarin tone pitch tracks, English stressed syllables, and core speech structure.",
                  "t = 0.50（第 1/2 步欧拉积分）：一次大跨度直线跳跃就让普通话四声调型、英文重音与核心骨架全部落位。"),
    "fm_step3": Z("t = 0.75 (Mid-pass 2 interpolation): high-frequency sibilants clarify smoothly while CFG tapers 1.7→1.0 above 3 kHz to prevent HF buzz.",
                  "t = 0.75（第 2 步中途插值）：高频齿擦音平滑成型，同时 3 kHz 以上 CFG 从 1.7 渐变收敛到 1.0，彻底杜绝高频电流毛刺。"),
    "fm_step4": Z("t = 1.00 (Euler Step 2 of 2 — Final 100-bin Mel): ready for locked MIT Vocos-24kHz iSTFT! Just 2 single passes deliver 62.1× 1T CPU / 8.73× WASM with zero AR loops.",
                  "t = 1.00（第 2/2 步完成 · 100 维 Mel）：直接送入锁定版 MIT Vocos-24kHz iSTFT 还原 24 kHz 棚录波形！仅 2 次单路前向即可跑出单核 62.1× / 浏览器 8.73× 实时，绝无自回归复读幻觉。"),
    "frontend_core": Z("ordinary sentences (156) - how good the MODEL is",
                       "普通句子（156 句）——考的是模型"),
    "frontend_front": Z("numbers, dates, odd symbols (44) - how good the FRONT END is",
                        "数字、日期、怪符号（44 句）——考的是前端"),
    "frontend_legend": Z("Two different scales: each panel is scaled to its own worst system, so compare shapes here, values in the table below.",
                         "两个面板各自按最差系统缩放，所以这里只看形状，数值看下面的表。"),
    "frontend_aria": Z("Core versus front-end error rates", "模型与前端各自的错误率"),
    "eval_better": Z("this model is better", "本模型更好"),
    "eval_worse": Z("this model is worse", "本模型更差"),
    "eval_legend": Z("bar = relative change from the teacher; the number on the right is this model's own score.",
                     "条长 = 相对教师的变化；右边的数字是本模型自己的得分。"),
    "eval_aria": Z("Relative change from the teacher, by metric", "相对教师的变化，逐指标"),
    "corpus_head": Z("Sentences: {n} - audio: {h} h", "句子 {n} 条 · 音频 {h} 小时"),
    "corpus_hours": Z("hours of teacher audio", "教师音频小时数"),
    "corpus_aria": Z("Training corpus by bucket", "训练语料按桶分"),
    "stages_steps": Z("steps", "步"),
    "stages_aria": Z("Training steps by stage", "各训练阶段的步数"),
    "tone_before": Z("Before (v1.1)", "改之前（v1.1）"),
    "tone_after": Z("After (v1.2)", "改之后（v1.2）"),
    "tone_aria": Z("Third tone read as fourth tone, before and after", "三声读成四声，改前与改后"),
    "silence_y": Z("UTMOS22", "UTMOS22"),
    "silence_x": Z("pause inserted, ms", "插入的停顿，毫秒"),
    "silence_aria": Z("UTMOS score versus pause length", "UTMOS 分数随停顿长度变化"),
}

# Keys that only the client-side figures use; everything else is exported too.
for _k, (_en, _zh) in UI.items():
    pass


def t(key):
    """Localised UI string for the current language."""
    if key not in UI:
        raise KeyError("missing UI string: " + key)
    return loc(UI[key])


def tf(key, **kw):
    """Localised UI string with {placeholders} filled in."""
    out = t(key)
    for k, v in kw.items():
        out = out.replace("{" + k + "}", str(v))
    return out


# --------------------------------------------------------------------------
# Facts that are not in a JSON file: they are quoted from a named document.
# Numbers are plain; any string a reader could see is a Z() pair. Each block
# carries its source in a comment so a reviewer can check it without leaving.
# --------------------------------------------------------------------------
FACTS = {
    "version": "v3.2.0",
    "released": "2026-12-31",
    "bench_date": "2026-12-31",
    "weights_bytes": 8462409,
    "p8m_bytes": 8137216,
    "p8m2_bytes": 31392412,
    "g2p_bin_bytes": 7828252,
    "native_full_stack_mib": 16.7,
    "v25_file_mib": 29.94,
    "v25_full_stack_mib": 31.6,
    "v25_params_m": 28.002,
    "v25_rtf_1t": 62.1,
    "v25_rtf_pure_rust": 13.2,
    "v25_rss_single_mb": 72.3,
    "v25_footprint_single_mb": 40.1,
    "v25_rss_batch_mb": 127,
    "native_rtf_1t": 76.6,
    "native_rtf_pure_rust": 50.4,
    "native_cold_ttfa_ms": 37.7,
    "native_rss_single_mb": 55.6,
    "native_rss_batch_mb": 98,
    "params_m": 7.885,
    "sample_rate": 24000,
    "vocab_slots": 178,
    "vocab_symbols": 171,
    "opset": 17,
    "voices": 2,
    "rtf_1t": 35.3,
    "rtf_2t": 53.2,
    "text_side_m": 4.232,
    "decoder_m": 3.653,
    "first_audio_s": 2.4,
    "rss_zh_mb": 567,
    # held-out 600-sentence comparison, README.md section "Evaluation"
    "eval600": [
        (Z("Mandarin CER", "普通话 CER"), 8.49, 8.84, "%", "lower",
         Z("Paraformer-zh, 200 sentences", "Paraformer-zh，200 句")),
        (Z("English WER", "英文 WER"), 3.31, 3.45, "%", "lower",
         Z("Whisper large-v3, 200 sentences", "Whisper large-v3，200 句")),
        (Z("Code-switch CER", "混读 CER"), 3.79, 5.75, "%", "lower",
         Z("Whisper large-v3, 200 sentences", "Whisper large-v3，200 句")),
        (Z("Code-switch English-word recall", "混读英文词召回"), 0.8467, 0.7983, "", "higher",
         Z("fraction of mixed-in English words kept", "混进来的英文词被保留下来的比例")),
        (Z("UTMOS22 (Mandarin)", "UTMOS22（普通话）"), 3.57, 3.95, "", "higher",
         Z("automated naturalness proxy; relative only", "自动自然度代理指标，只能相对比较")),
        (Z("Speaker similarity to teacher (CAM++)", "与教师的说话人相似度（CAM++）"), 0.9445, None, "", "higher",
         Z("200 sentences, same voice", "200 句，同一音色")),
    ],
    # ShuoTTS v3.0.0 S2 golden bilingual corpus (Qwen3-TTS-1.7B V7c, loopback-gated)
    "corpus": [
        (Z("Mandarin Core (zh_core)", "普通话长中句"), 3699, 8.21, "#0b6e61"),
        (Z("Mandarin Short (zh_short)", "普通话短句"), 1376, 1.54, "#197a4b"),
        (Z("Code-Switch (cs)", "句内中英混读"), 2476, 4.18, "#2d8a61"),
        (Z("English (en)", "纯英文"), 2800, 4.83, "#52606d"),
    ],
    "corpus_sentences": 10351,
    "corpus_hours": 18.76,
    # ShuoTTS v3.0.0 training pipeline stages (steps)
    "stages": [
        (Z("S2 Loopback Corpus", "S2 强教师回环语料"),
         Z("12,000 Qwen3-TTS-1.7B (V7c) draws filtered to 10,551 zero-hallucination utterances",
           "Qwen3-TTS-1.7B (V7c) 合成 12,000 句，经 ASR+CAM++ 自动回环筛选留 10,551 句黄金料"), 0),
        (Z("NeuralG2P v3.2 Reader", "去捷径前端 NeuralG2P v3.2"),
         Z("1.99M clause-scoped RoPE Conformer + IRM + Bayesian prior (CPP 97.6%, B1 92.3%, unseen Erhua 97.3%, 0 blacklists)",
           "1.99M 分句独立 RoPE Conformer + IRM + 贝叶斯先验（CPP 97.6%、B1 92.3%、未见儿化 97.3%，零黑名单）"), 6000),
        (Z("S3-v2 Dual-Stream Flow", "S3-v2 双流流匹配底座"),
         Z("20,000 steps: Hanzi+Phoneme encoder, Global RoPE duration, Optimal-Transport DiT",
           "20,000 步：汉字+音素双流编码、全局 RoPE 时长预测、最优传输流匹配 DiT"), 20000),
        (Z("Harmonic-Sharp + S3-v3 Prosody", "谐波锐化 + S3-v3 韵律儿化"),
         Z("4,000 + 1,500 steps: t² gradient sharpening, Anti-Collapse Rhythm & real erhua 'R' alignment",
           "4,000 + 1,500 步：t² 梯度锐化消除回声 + 抗塌缩连读韵律与真实儿化 'R' 对齐"), 5500),
        (Z("8→4→2 Step Tapered Distill", "8→4→2 步频带渐变蒸馏"),
         Z("2,000 + 600 + 1,000 steps: compress 16 passes into 2 clean passes (tapered CFG >3 kHz + aligned Log-STFT)",
           "2,000 + 600 + 1,000 步：把 16 次前向压至仅 2 次洁净前向（3 kHz 以上渐变收敛 CFG + 精确对齐 Log-STFT）"), 3600),
    ],
    # version history, CHANGELOG.md delivery table
    "versions": [
        {"version": "1.0.0", "date": "2026-11-14",
         "title": Z("First delivery", "首次交付"),
         "what": Z("8.46 MB int8 ONNX, 6/6 acceptance gates. Two voices, code-switching inside a sentence.",
                   "8.46 MB 的 int8 ONNX，6/6 验收门全过。两个音色，句内中英混读。"),
         "delta": Z("The proof that the recipe works end to end.",
                    "证明整条配方从头到尾走得通。"),
         "caveat": Z("", "")},
        {"version": "1.1.0", "date": "2026-11-16",
         "title": Z("Better Mandarin voice", "换一个更好听的普通话音色"),
         "what": Z("The Mandarin voice changed from zf_002 to zf_023 after a listening test; the whole network was retrained with the same recipe.",
                   "听过一轮之后，普通话音色从 zf_002 换成 zf_023，整网用同一套配方重训。"),
         "delta": Z("Speaker similarity to the target voice 0.9493, Mandarin CER improved across the board.",
                    "对目标音色的说话人相似度 0.9493，普通话 CER 全面下降。"),
         "caveat": Z("A different voice, not a better model overall: UTMOS on Mandarin dropped 0.13.",
                     "这是「换了个音色」，不是「模型更好」：普通话 UTMOS 掉了 0.13。")},
        {"version": "1.1.1", "date": "2026-11-16",
         "title": Z("A reading layer, no new weights", "只改读音层，不换权重"),
         "what": Z("The text front end learned the readings it used to get wrong (tone sandhi, polyphones). Same 8,462,409-byte weight file.",
                   "文本前端补上了原来读错的字音（变调、多音字）。权重文件一个字节没变，还是 8,462,409 B。"),
         "delta": Z("Word-reading accuracy 76.89 % to 95.15 % on the 515 attributable readings (94.59 % counting all 518).",
                    "在 515 条可归属的读音上，字音准确率 76.89 % → 95.15 %（把 518 条都算上则是 94.59 %）。"),
         "caveat": Z("Off by default behind an environment variable, because it changes what the model says.",
                     "默认关闭，要开环境变量才生效——因为它会改变模型「说什么」。")},
        {"version": "1.2.0", "date": "2026-11-17",
         "title": Z("The tone fix", "修声调"),
         "what": Z("Only the text side was retrained, with a new objective for the pitch curve.",
                   "只重训了文本端，并把音高曲线的目标函数换了。"),
         "delta": Z("Third tone read as fourth tone: 17.90 % to 5.79 %. Audio-side check 2.28 % to 0.97 %.",
                    "三声读成四声：17.90 % → 5.79 %；音频侧复核 2.28 % → 0.97 %。"),
         "caveat": Z("Not a naturalness release: the pre-registered listening test did not reach its bar.",
                     "这不是「更好听」的版本：预注册的听测没有达到判据。")},
        {"version": "1.2.1", "date": "2026-11-25",
         "title": Z("Smaller runtime, same weights", "运行时更小，权重一样"),
         "what": Z("Three runtime changes: the English front end loads lazily, joins between segments are trimmed, and unreadable input is reported instead of silently dropped.",
                   "三处运行时改动：英文前端改成惰性加载、段与段之间的接缝被裁掉、读不了的输入改成报错而不是静默丢弃。"),
         "delta": Z("Mandarin peak memory 953 MB to 567 MB; pause between segments 810 ms to 150 ms.",
                    "纯中文峰值内存 953 MB → 567 MB；段间停顿 810 ms → 150 ms。"),
         "caveat": Z("Weights are byte-identical to 1.2.0 - do not expect different audio.",
                     "权重与 1.2.0 逐字节相同——别指望声音有任何变化。")},
        {"version": "2.0.0", "date": "2026-12-11",
         "title": Z("Pure-Rust native runtime, zero Python/ORT", "零依赖纯 Rust 原生运行时"),
         "what": Z("Replaced Python, ONNX Runtime, spaCy and espeak-ng with a 5-crate pure-Rust runtime (CLI, C ABI, zero-dep Python ctypes): 7-op engine on .p8m mmap weights (8.14 MB), O(1) Dirichlet-kernel DSP, and block-compressed mmap PG2P front end (7.83 MB) with B1, tolerant mode, timestamps and PCM streaming.",
                   "用 5 个纯 Rust crate（CLI、C ABI、零依赖 Python ctypes）彻底替代 Python、ONNX Runtime、spaCy 与 espeak-ng：7 算子原生引擎读取 8.14 MB .p8m 零拷贝权重、O(1) 狄利克雷核 DSP、7.83 MB 分块 mmap 双语前端 PG2P（内置 B1、tolerant、时间戳与流式 PCM）。"),
         "delta": Z("Full stack 374.7 to 16.7 MiB (22.4x smaller); bilingual RSS 1,570 to 98 MB (55.6 MB single utterance); load 260 to 15.4 ms; 1-thread speed 76.6x (Accelerate) / 50.4x (pure Rust); cold TTFA 37.7 ms; 0 GPL.",
                    "全栈体积 374.7 → 16.7 MiB（缩小 22.4 倍）；双语峰值内存 1,570 → 98 MB（单句 55.6 MB）；冷加载 260 → 15.4 ms；单线程速度 76.6×（Accelerate）/ 50.4×（纯 Rust）；冷启首包 37.7 ms；零 GPL。"),
         "caveat": Z("Same v1.2 7.885M parameters repacked with per-row int8 scales - acoustic ceiling is unchanged; ShuoTTS v3.0.0 breaks that ceiling with a new architecture.",
                     "权重仍是 v1.2 的 7.885M 参数（改为按行 int8 缩放重新打包）——声学上限未变，真正的架构与音质跃迁在 ShuoTTS v3.0.0 完成。")},
        {"version": "3.0.0", "date": "2026-12-27",
         "title": Z("ShuoTTS rebrand & single-file Flow-Matching leap", "独立更名 ShuoTTS · 单文件流匹配换代"),
         "what": Z("With zero Paradee/Kokoro weights, front-end, or vocoder left, the project graduated into ShuoTTS: one 29.94 MiB file (shuotts_v3.0.bin, 28.0M INT8) packing neural polyphone reader g2pO (1.99M, standard Mandarin) + 4-step Harmonic-Sharp Flow-Matching DiT (12.48M, distilled from Qwen3-TTS-1.7B V7c) + MIT Vocos-24kHz (13.53M). No --g2p file needed.",
                   "前端、声学主干与声码器已 0% 复用原 Paradee / Kokoro，项目在 v3.0.0 独立更名为 ShuoTTS：单个 29.94 MiB 文件（shuotts_v3.0.bin，28.0M INT8）装入神经多音字注音 g2pO（1.99M，标准普通话，去 jieba/pypinyin）+ 4 步流匹配 DiT（12.48M，由 Qwen3-TTS-1.7B V7c 蒸馏）+ 原版 MIT Vocos-24kHz（13.53M），无需 --g2p 外置词库。"),
         "delta": Z("Public-400 Mandarin CER 0.99% (0.98% core text, beating Kokoro-82M's 1.13%); English WER 0.78% (unified single voice); code-switch CER 2.71% with 0.921 EN recall; 39.5x RT (1T); 63.8 MB single-utt RSS (31.6 MB footprint); PyTorch-to-Rust +81..+95 dB SI-SDR; 0 GPL.",
                    "Public-400 普通话 CER 首次跌破 1%（总计 0.99% / 核心正文 0.98%，超越 Kokoro-82M 的 1.13%）；英文 WER 0.78%（统一单音色）；混读 CER 2.71%、英文词召回 0.921（新高）；单核 39.5× 实时；单句 63.8 MB RSS（31.6 MB footprint）；PyTorch↔Rust +81..+95 dB SI-SDR；零 GPL。"),
         "caveat": Z("Single fixed studio voice (V7c). Blind listening logged three polish items (pace, word-boundary flow, erhua/English) resolved in v3.1.0.",
                     "单一固定棚录音色（V7c）。盲听记录的语速、连读与儿化/英文打磨项均已在 v3.1.0 解决。")},
        {"version": "3.1.0", "date": "2026-12-30",
         "title": Z("Pure-neural NeuralG2P v3.1, S3-v3 prosody & lossless kernel speedup", "纯神经前端 NeuralG2P v3.1 · 韵律儿化打磨 · 内核全端提速"),
         "what": Z("Upgraded the embedded 1.99M Conformer into joint polyphone + erhua NeuralG2P v3.1 (97.84% CPP-test, 93.33% unseen Erhua, zero hardcoded character blacklists) with lexicon-guarded CamelCase splitting & technical TN; refined S3-v3 prosody & retroflex erhua 'R' acoustics; added zero-alloc small-vector cache, fast-exp SIMD GELU/Softmax, and Scratch reuse (SI-SDR +83.91 dB) in shuotts_v3.1.bin (29.94 MiB).",
                   "将内嵌 1.99M Conformer 升级为多音字+儿化联合纯神经前端 NeuralG2P v3.1（CPP 97.84%、未见儿化 93.33%，彻底清除全部硬编码汉字黑名单），新增词典护栏驼峰切词与技术连字符/倍数 TN；精调 S3-v3 自然语流与真实儿化声学；纯 Rust 内核加入小向量缓存、无分支快速指数 GELU/Softmax 与零堆分配复用（SI-SDR +83.91 dB），产出单文件 shuotts_v3.1.bin（29.94 MiB）。"),
         "delta": Z("Public-400 Mandarin CER 0.79% (0.88% core, 0.45% formatting — #1/12); English WER 0.54% (−31%); CS EN recall 0.926 (#1/12); blind A/B vs v3.0.0: 12 wins, 0 losses, 12 ties (p=0.00024); 42.7x 1T CPU, 13.2x portable Rust (+14.8%), 7.24x WASM SIMD128 (+20.7%).",
                    "Public-400 普通话 CER 降至 0.79%（核心 0.88%、格式 0.45%，12 系统第 1）；英文 WER 降至 0.54%（降幅 31%）；混读英文词召回 0.926（第 1）；24 场景双盲对比 v3.0.0 达成 12 胜 0 负 12 平（p=0.00024）；单核 CPU 42.7×、便携纯 Rust 13.2×（+14.8%）、浏览器 WASM SIMD128 7.24×（+20.7%）。"),
         "caveat": Z("Single fixed studio voice (V7c); paved the way for v3.2.0's 2-step speedup and Fair Benchmark Protocol v2.",
                     "仍为单一固定棚录音色（V7c）；为 v3.2.0 的 2 步提速与 Fair v2 公平评测打下稳固底座。")},
        {"version": "3.2.0", "date": "2026-12-31",
         "title": Z("2-step clean-harmonic Flow Matching, shortcut-free frontend & Fair v2 ruler", "2 步洁净流匹配 · 去捷径泛化前端 · 公平新尺子"),
         "what": Z("Halved DiT generation from 4 steps to 2 straight passes via frequency-tapered CFG (1.7->1.0 above 3 kHz) and aligned frozen-Vocos Log-STFT distillation; added generalizable FST rules for technical filenames/operators (shuotts_wasm.wasm + shuotts_v3.2.bin), clause-scoped Bayesian NeuralG2P v3.2 (B1-gold 92.28%, unseen Erhua 97.33%, 227/227 ZH Py<->Rust parity), and universal acronym vowel-hiatus (CER/WER/API/IEEE) inside the exact same 29.94 MiB file.",
                   "通过 3 kHz 以上频带渐变 CFG（1.7→1.0）与冻结原版 MIT Vocos 对齐多分辨率 Log-STFT 蒸馏，把声学生成从 4 步砍半到 2 步；前端新增泛化 FST 结构符号规则（自然念出文件名与运算符）、分句贝叶斯去捷径 NeuralG2P v3.2（B1 92.28%、未见儿化 97.33%、227/227 中文双端 100% 一致）以及 10 行通用缩略词元音连缀隔离（解决 CER/WER/API 吞音），单文件仍锁定 29.94 MiB 零膨胀。"),
         "delta": Z("62.1x 1T CPU (+45.4%), 8.73x WASM SIMD128 (+20.6%), batch peak RSS 147 -> 127 MB (-13%), 11.9 ms cold load; Fair v2 symmetric audit: 0.88% ZH (0.79% micro, significantly ahead of all five 0.35B-1.9B GPU models), 1.90% CS (beats v3.1 2.12%); 96-pair blind A/B: 3 wins, 2 losses, 19 ties vs 4-step v3.1.0.",
                    "单核 CPU 飙升至 62.1×（+45.4%）、浏览器 WASM 8.73×（+20.6%）、批处理内存从 147 降至 127 MB（-13%）、冷启 11.9 ms；Fair v2 公平同尺：普通话 0.88%（micro 0.79%，统计显著领先全部 5 个 0.35B–1.9B 大模型）、混读 1.90%（优于 v3.1 的 2.12%）；96 对盲听中 2 步版以 3 胜 2 负 19 平小胜 4 步 v3.1.0。"),
         "caveat": Z("Single fixed studio voice (V7c). Small-data single-speaker Vocos fine-tuning failed blind A/B (0-23-1), permanently locking untouched MIT Vocos. Chunked streaming, multi-voice & pause controls move to v3.3+ (Issues #6-#15).",
                     "仍为单一固定音色（V7c）。小数据单人 Vocos 微调盲听 0:23:1 落败，结论为永久锁定原版 MIT Vocos。块级流式、多音色与停顿控制排入 v3.3+（Issues #6–#15）。")},
    ],
    # runtime join tolerance, reference/research/runtime-join-tolerance.md
    "silence_mos": [
        (159, 2.9086), (290, 2.9461), (570, 2.9882), (800, 3.0079),
    ],
    # tone error rates, CHANGELOG 1.2.0
    "tone": {"before": 17.90, "after": 5.79, "before_audio": 2.28, "after_audio": 0.97},
    # Two sentences from release/benchmarks/results/ours.jsonl, used as worked
    # examples. The strings are verbatim; the recorded CER is the file's own
    # value and char_diff() asserts that its own arithmetic reproduces it.
    "worked": [
        {"id": "zh-142", "category": "polyphone", "recorded_cer": 0.0833,
         "ref": "她看着那封信，半天没有说话。",
         "hyp": "他看着那封信半天没有说话"},
        {"id": "cs-058", "category": "cs2", "recorded_cer": 0.0909, "recorded_recall": 0.5,
         "ref": "我先用 docker 起一个 local 环境测一测。",
         "hyp": "我先用Dogger起一个Local环境测一测"},
    ],
}


def esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def pull(headline, sub=""):
    return ('<div class="pull"><p>' + headline + '</p>'
            + ('<div class="pull-sub">' + sub + '</div>' if sub else '')
            + '</div>')


def compare_duo(left_tag, left_title, left_body, right_tag, right_title, right_body):
    return (
        '<div class="compare-duo">'
        '<div class="side"><span class="side-tag">' + left_tag + '</span><h4>' + left_title + '</h4>' + left_body + '</div>'
        '<div class="side win"><span class="side-tag">' + right_tag + '</span><h4>' + right_title + '</h4>' + right_body + '</div>'
        '</div>'
    )


def lab_card(title, tried, broke, verdict):
    return (
        '<div class="lab-card"><h4>' + title + '</h4>'
        '<div class="lab-row"><span class="lk">' + L("Tried", "尝试") + '</span><div>' + tried + '</div></div>'
        '<div class="lab-row"><span class="lk">' + L("Result", "现象") + '</span><div>' + broke + '</div></div>'
        '<div class="lab-row verdict"><span class="lk">' + L("Decision", "拍板") + '</span><div>' + verdict + '</div></div>'
        '</div>'
    )


def fmt_int(n):
    return "{:,}".format(int(round(n)))


def fmt_1(n):
    return "{:.1f}".format(float(n))


def fmt_2(n):
    return "{:.2f}".format(float(n))


# --------------------------------------------------------------------------
# Data assembly
# --------------------------------------------------------------------------
def load_s1_log():
    """Load the committed v2.5 S1 Colab GPU training & evaluation log if present."""
    path = os.path.join(REPO, "reference", "research", "v25-s1-training-log.json")
    if not os.path.exists(path):
        return None
    return json.load(open(path, encoding="utf-8"))


def load_bench():
    table = json.load(open(os.path.join(REPO, "release/benchmarks/table.json"), encoding="utf-8"))
    sizes = json.load(open(os.path.join(REPO, "release/benchmarks/sizes.json"), encoding="utf-8"))
    out = []
    for sid, name, note in SYSTEMS:
        tt = table["systems"][sid]
        sz = sizes["systems"][sid]
        st = tt["stats"]
        cs = tt.get("cs") or {}
        row = {
            "id": sid,
            "name": name,
            "note": list(note),
            "params_m": sz["params_m"],
            "weights_mib": sz["weights_bytes"] / MIB,
            "frontend_mib": sz["frontend_bytes"] / MIB,
            "engine_mib": sz.get("engine_bytes", max(0, sz["install_bytes"] - sz["weights_bytes"] - sz["frontend_bytes"])) / MIB,
            "runtime_mib": sz["runtime_bytes"] / MIB,
            "install_mib": sz["install_bytes"] / MIB,
            "zh_cer": tt["zh_cer"]["cer_mean"] * 100,
            "zh_core_cer": (tt.get("zh_slices", {}).get("core", {}).get("cer_mean", 0.0) * 100),
            "zh_front_cer": (tt.get("zh_slices", {}).get("frontend", {}).get("cer_mean", 0.0) * 100),
            "zh_cer_n": tt["zh_cer"]["n"],
            "en_wer": tt["en_wer"]["corpus_wer"] * 100,
            "en_wer_n": tt["en_wer"]["n"],
            "cs_cer": (cs["cer_mean"] * 100) if cs else None,
            "cs_recall": cs.get("latin_recall_mean") if cs else None,
            "cs_n": cs.get("n"),
            "utmos_zh": tt["utmos"]["zh"]["mos_mean"],
            "utmos_en": tt["utmos"]["en"]["mos_mean"],
            "rtf": st["rtf_batch"],
            "rss_mb": st["peak_rss_mb"],
            "load_s": st.get("load_s"),
            "license": st.get("license"),
            "deterministic": st.get("deterministic"),
            "artifact": st.get("artifact"),
            "zh_by_cat": {k: v["mean"] * 100 for k, v in tt["zh_by_category"].items()},
            "en_by_cat": {k: v["wer_mean"] * 100 for k, v in tt["en_by_category"].items()},
            "cs_by_cat": ({k: v["mean"] * 100 for k, v in tt["cs_by_category"].items()}
                          if tt.get("cs_by_category") else {}),
        }
        out.append(row)
    return out


CATEGORY_LABELS = {
    "dialogue": Z("dialogue", "对话"), "erhua": Z("erhua (r-suffix)", "儿化"),
    "long": Z("long sentence", "长句"), "news": Z("news", "新闻"),
    "number": Z("numbers", "数字"), "polyphone": Z("polyphones", "多音字"),
    "proper": Z("proper nouns", "专名"), "short": Z("short phrase", "短句"),
    "tolerant": Z("odd symbols", "怪符号"), "decl": Z("declarative", "陈述句"),
    "list": Z("list", "列举"), "number_spelled": Z("spelled numbers", "数字读法"),
    "question": Z("question", "疑问句"), "quote": Z("quoted speech", "引语"),
    "cs1": Z("1 English term", "1 个英文术语"), "cs2": Z("2 English terms", "2 个术语"),
    "cs3": Z("3 English terms", "3 个术语"), "cs_term": Z("technical terms", "技术术语"),
}
CATEGORY_N = {
    "zh": {"dialogue": 30, "erhua": 11, "long": 21, "news": 40, "number": 32,
           "polyphone": 21, "proper": 21, "short": 12, "tolerant": 12},
    "en": {"decl": 30, "list": 15, "long": 10, "number_spelled": 10,
           "question": 20, "quote": 15},
    "cs": {"cs1": 40, "cs2": 28, "cs3": 22, "cs_term": 10},
}


def build_data():
    """The single object serialised into assets/data.js and used for every table.

    Prose appears as [english, chinese] pairs; client figures pick the entry that
    matches the document language, so one data.js serves both builds.
    """
    systems = load_bench()
    for s in systems:
        if isinstance(s["note"], tuple):
            s["note"] = list(s["note"])
    data = {
        "meta": {
            "version": FACTS["version"],
            "released": FACTS["released"],
            "benchDate": FACTS["bench_date"],
            "n": {"zh": 200, "en": 100, "cs": 100},
        },
        "model": {k: FACTS[k] for k in (
            "weights_bytes", "params_m", "sample_rate", "vocab_slots", "vocab_symbols",
            "opset", "voices", "rtf_1t", "rtf_2t", "text_side_m", "decoder_m",
            "first_audio_s", "rss_zh_mb")},
        "systems": systems,
        "eval600": [{"name": list(m[0]), "student": m[1], "teacher": m[2], "unit": m[3],
                     "better": m[4], "note": list(m[5])} for m in FACTS["eval600"]],
        "corpus": [{"bucket": list(b), "sentences": n, "hours": h, "color": c}
                   for b, n, h, c in FACTS["corpus"]],
        "corpusTotal": {"sentences": FACTS["corpus_sentences"],
                        "hours": FACTS["corpus_hours"]},
        "stages": [{"name": list(s[0]), "note": list(s[1]), "steps": s[2]} for s in FACTS["stages"]],
        "versions": [{"version": v["version"], "date": v["date"],
                      "title": list(v["title"]), "what": list(v["what"]),
                      "delta": list(v["delta"]), "caveat": list(v["caveat"])}
                     for v in FACTS["versions"]],
        "tone": FACTS["tone"],
        "silence": [{"gap_ms": g, "mos": m} for g, m in FACTS["silence_mos"]],
        "categories": CATEGORY_N,
        "ui": {k: list(v) for k, v in UI.items()},
    }
    return data


# --------------------------------------------------------------------------
# HTML components
# --------------------------------------------------------------------------
def keynum(value, label, note="", unit=""):
    u = (' <small>' + esc(unit) + '</small>') if unit else ''
    n = ('<div class="n">' + esc(note) + '</div>') if note else ''
    return ('<div class="keynum"><div class="v">' + value + u + '</div>'
            '<div class="k">' + esc(label) + '</div>' + n + '</div>')


def keynums(items):
    return '<div class="keynums">' + "".join(keynum(*it) for it in items) + '</div>'


def table(headers, rows, numeric=(), cls="", first_col="name"):
    """rows: list of (cells, row_cls). cells may contain ready HTML."""
    head = "".join(
        '<th class="num">' + esc(h) + '</th>' if i in numeric
        else '<th>' + esc(h) + '</th>'
        for i, h in enumerate(headers))
    body = []
    for cells, rcls in rows:
        tds = []
        for i, c in enumerate(cells):
            klass = "num" if i in numeric else (first_col if i == 0 else "")
            tds.append('<td' + (' class="' + klass + '"' if klass else '') + '>' + c + '</td>')
        body.append('<tr' + (' class="' + rcls + '"' if rcls else '') + '>' + "".join(tds) + '</tr>')
    return ('<div class="table-wrap"><table' + (' class="' + cls + '"' if cls else '') + '>'
            '<thead><tr>' + head + '</tr></thead><tbody>' + "".join(body)
            + '</tbody></table></div>')


def fold(html, label=None):
    return ('<details class="data"><summary>' + esc(label or t("see_numbers")) + '</summary>'
            '<div class="inner">' + html + '</div></details>')


def data_table(a, b, rows):
    """Small 'see the numbers' table folded under a figure."""
    head = '<thead><tr><th>' + esc(a) + '</th><th class="num">' + esc(b) + '</th></tr></thead>'
    body = "".join('<tr><td>' + r[0] + '</td><td class="num">' + r[1] + '</td></tr>' for r in rows)
    return ('<details class="data"><summary>' + esc(t("see_numbers")) + '</summary>'
            '<div class="inner"><table>' + head + '<tbody>' + body + '</tbody></table></div></details>')


_fig_state = {"n": 0}


def fig(title, body, caption, kicker=None, table_html="", extra=""):
    _fig_state["n"] += 1
    n = _fig_state["n"]
    return ('<figure class="fig"><div class="fig-head">'
            '<span class="fig-kicker">' + esc(kicker or t("figure")) + ' ' + str(n) + '</span>'
            '<h3 class="fig-title" style="margin:0;text-transform:none;letter-spacing:-.005em;'
            'font-size:15.5px;color:var(--ink)">' + title + '</h3></div>'
            '<div class="fig-body">' + body + '</div>'
            + extra + table_html +
            '<figcaption class="figcap">' + caption + '</figcaption></figure>')


def reset_figs():
    _fig_state["n"] = 0


def plain(text, label=None):
    return ('<div class="plain"><span class="lbl">' + esc(label or t("plain")) + '</span><p>'
            + text + '</p></div>')


def note(text, label=None):
    return ('<div class="note"><span class="lbl">' + esc(label or t("note")) + '</span><p>'
            + text + '</p></div>')


def warn(text, label=None):
    return ('<div class="warn"><span class="lbl">' + esc(label or t("warn")) + '</span><p>'
            + text + '</p></div>')


# --------------------------------------------------------------------------
# Teaching components
#
# These exist because a reader learns a pipeline by watching it run once, not by
# reading a list of boxes. Everything here degrades to plain readable markup when
# JavaScript is off: the stepper shows all its steps, the checks stay openable.
# --------------------------------------------------------------------------
def steps_intro(n):
    return tf("step_n", n=n)


def stepper(steps, caption=""):
    """A build-up sequence: one step visible at a time, Back / Next to walk it.

    steps: list of (title_html, body_html). A step body is any HTML - a paragraph,
    a small SVG, a list. Without JavaScript every step is shown at once, so the
    content is never hidden from a reader or from a search engine.
    """
    out = ['<div class="steps" data-steps>']
    for i, (title, body) in enumerate(steps):
        out.append('<div class="step"><span class="step-k">' + esc(steps_intro(i + 1))
                   + '</span><h4>' + title + '</h4><div class="step-fig">' + body + '</div></div>')
    out.append('<div class="steps-nav">'
               '<button type="button" data-dir="prev">' + esc(t("step_prev")) + '</button>'
               '<span class="dots">' + '<span class="dot"></span>' * len(steps) + '</span>'
               '<span class="pos">1 / ' + str(len(steps)) + '</span>'
               '<button type="button" data-dir="next">' + esc(t("step_next")) + '</button>'
               '</div>')
    out.append('</div>')
    if caption:
        out.append('<p class="diff-note">' + caption + '</p>')
    return "".join(out)


def check(items, title=None):
    """'Check yourself': a few questions whose answers are one click away.

    items: list of (question_html, answer_html). The point is recall, not
    grading: a reader who can answer these has the chapter.
    """
    lis = []
    for q, a in items:
        lis.append('<li>' + q + '<details><summary>' + esc(t("check_hint")) + '</summary>'
                   '<p>' + a + '</p></details></li>')
    return ('<div class="check"><h4>' + esc(title or t("check_title")) + '</h4><ol>'
            + "".join(lis) + '</ol></div>')


def _norm_for_cer(s):
    """The normalisation the CER numbers use: no spaces, no punctuation, lower case.

    Kept in one place so the worked example on the page and the aggregate numbers
    in the benchmark JSON are talking about the same string.
    """
    out = []
    for ch in s.lower():
        if ch.isalnum():
            out.append(ch)
    return "".join(out)


def char_diff(ref, hyp, ref_label, hyp_label, note="", recorded=None, source="",
              recall_note=""):
    """Show what an error rate actually counts, character by character.

    ref and hyp are the verbatim strings from release/benchmarks/results/ours.jsonl;
    the arithmetic below is computed from them, and asserted against the recorded
    value when one is supplied, so the page cannot quietly disagree with the data.
    """
    nr, nh = _norm_for_cer(ref), _norm_for_cer(hyp)
    sm = difflib.SequenceMatcher(None, nr, nh)
    left, right = [], []
    edits = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            left.append('<span class="ok">' + esc(nr[i1:i2]) + '</span>')
            right.append('<span class="ok">' + esc(nh[j1:j2]) + '</span>')
            continue
        if tag == "replace":
            edits += max(i2 - i1, j2 - j1)
        elif tag == "delete":
            edits += i2 - i1
        elif tag == "insert":
            edits += j2 - j1
        if i2 > i1:
            left.append('<span class="bad">' + esc(nr[i1:i2]) + '</span>')
        if j2 > j1:
            right.append('<span class="bad">' + esc(nh[j1:j2]) + '</span>')
    cer = (edits / len(nr)) if nr else 0.0
    if recorded is not None:
        if round(cer, 4) != round(recorded, 4):
            raise AssertionError("char_diff arithmetic %.4f != recorded %.4f for %s"
                                 % (cer, recorded, source or ref))
    maths = ("CER: " + str(edits) + " / " + str(len(nr)) + " = "
             + ("{:.2f}".format(cer * 100)) + " %")
    if recorded is not None:
        maths += "  -  " + L("recorded", "记录值") + " " + ("{:.2f}".format(recorded * 100)) + " %"
        if source:
            maths += " (" + esc(source) + ")"
    if recall_note:
        maths += "<br>" + recall_note
    return ('<div class="diff-block">'
            '<div class="diff-row"><span class="diff-label">' + esc(ref_label) + '</span>'
            '<span class="diff-text">' + "".join(left) + '</span></div>'
            '<div class="diff-row"><span class="diff-label">' + esc(hyp_label) + '</span>'
            '<span class="diff-text">' + "".join(right) + '</span></div>'
            '<div class="diff-math">' + maths + '</div></div>'
            + ('<p class="diff-note">' + note + '</p>' if note else ''))


def worked_example():
    """The two real sentences quoted in FACTS['worked'], ready for a figure body."""
    zh, cs = FACTS["worked"][0], FACTS["worked"][1]
    return zh, cs


def tone_contour():
    """Schematic pitch contours of the four Mandarin tones.

    Schematic, not measured: the shapes are the textbook ones (Chao tone letters
    drawn as the level sequences 5-5, 3-5, 2-1-4, 5-1) on a five-level pitch grid.
    The page says so in the caption; nothing here claims to be a measurement.
    """
    levels = {1: 174.0, 2: 143.0, 3: 112.0, 4: 81.0, 5: 50.0}
    tones = [
        ("妈", "mā", "55", [(0.0, 5), (1.0, 5)]),
        ("麻", "má", "35", [(0.0, 3), (1.0, 5)]),
        ("马", "mǎ", "214", [(0.0, 2), (0.40, 1), (1.0, 4)]),
        ("骂", "mà", "51", [(0.0, 5), (1.0, 1)]),
    ]

    def curve(pts, x0, x1):
        d = "M%.1f %.1f" % (x0, levels[pts[0][1]])
        for i in range(1, len(pts)):
            xa = x0 + (x1 - x0) * pts[i - 1][0]
            xb = x0 + (x1 - x0) * pts[i][0]
            ya, yb = levels[pts[i - 1][1]], levels[pts[i][1]]
            dx = xb - xa
            d += " C%.1f %.1f %.1f %.1f %.1f %.1f" % (
                xa + dx * 0.45, ya, xb - dx * 0.45, yb, xb, yb)
        return d

    w, h, pad = 470.0, 238.0, 26.0
    colw = (w - 2 * pad) / 4.0
    s = ['<svg class="diagram" viewBox="0 0 ' + str(int(w)) + ' ' + str(int(h)) + '" '
         'width="100%" role="img" aria-label="' + esc(L(
             "Schematic pitch contours of the four Mandarin tones, drawn on five pitch levels",
             "普通话四个声调的示意图，画在五个音高水平上")) + '">']
    for lv in range(1, 6):
        y = levels[lv]
        s.append('<line x1="' + "%.0f" % pad + '" y1="' + "%.1f" % y + '" x2="'
                 + "%.0f" % (w - pad) + '" y2="' + "%.1f" % y + '" stroke="currentColor" '
                 'stroke-opacity="0.13" stroke-width="1"/>')
        s.append('<text x="' + "%.0f" % (pad - 7) + '" y="' + "%.1f" % (y + 4)
                 + '" text-anchor="end" font-size="10" fill="currentColor" '
                 'fill-opacity="0.5">' + str(lv) + '</text>')
    for i, (ch, py, letters, pts) in enumerate(tones):
        x0 = pad + i * colw + 13.0
        x1 = pad + (i + 1) * colw - 15.0
        accent = (' style="stroke:var(--accent-2)"' if i == 2
                  else ' style="stroke:var(--accent)"')
        s.append('<path d="' + curve(pts, x0, x1) + '" pathLength="1" class="draw" '
                 'fill="none" stroke-width="2.6" stroke-linecap="round"' + accent + '/>')
        mid = (pad + i * colw) + colw / 2.0
        s.append('<text x="%.1f" y="206" text-anchor="middle" font-size="19" '
                 'fill="currentColor">' % mid + ch + '</text>')
        s.append('<text x="%.1f" y="224" text-anchor="middle" font-size="11.5" '
                 'fill="currentColor" fill-opacity="0.62">' % mid + py + '  ' + letters + '</text>')
    s.append('<text x="' + "%.0f" % (pad - 7) + '" y="34" text-anchor="end" font-size="10" '
             'fill="currentColor" fill-opacity="0.5">' + esc(L("pitch", "音高")) + '</text>')
    s.append('</svg>')
    return '<div class="reveal">' + "".join(s) + '</div>'


def pub_img(filename, alt):
    """Embed a reusable publication figure synced from release/figures/ into assets/figures/."""
    return ('<div class="pub-img-frame"><img src="' + up() + 'assets/figures/' + filename
            + '" alt="' + esc(alt) + '" loading="lazy"></div>')


def brand_img(filename, alt, cls="brand-plate light-board"):
    """Embed a synced brand identity board from release/brand/ into assets/brand/."""
    return ('<div class="' + cls + '"><img src="' + up() + 'assets/brand/' + filename
            + '" alt="' + esc(alt) + '" loading="lazy"></div>')


def brand_picture(light_file, dark_file, alt, cls=""):
    """Responsive light/dark brand visual synced from release/brand/."""
    u = up() + "assets/brand/"
    k = (' class="' + cls + '"') if cls else ''
    return ('<picture><source media="(prefers-color-scheme: dark)" srcset="' + u + dark_file + '">'
            '<source media="(prefers-color-scheme: light)" srcset="' + u + light_file + '">'
            '<img' + k + ' src="' + u + light_file + '" alt="' + esc(alt) + '"></picture>')


def flow_dots():
    """The 4-dot Flow Matching visual motif from ShuoTTS VI v1.0."""
    return '<span class="flow-dots" aria-hidden="true"><i></i><i></i><i></i><i></i></span>'


def bit_tiles():
    """One weight, drawn as bits: 32 of them for fp32, 8 for int8 — computed for ShuoTTS v3.1.0 (28.00M)."""
    fp32 = FACTS["v25_params_m"] * 4.0
    int8 = FACTS["v25_params_m"] * 1.0

    def row(cls, n):
        return ('<div class="tile-row">' + ''.join(
            '<span class="tile ' + cls + '"></span>' for _ in range(n)) + '</div>')

    return ('<div class="tiles">'
            '<div class="tile-box"><h5>FP32</h5>'
            '<p class="sub">' + esc(L("32 bits per weight (4 bytes)", "每个权重 32 位（4 字节）")) + '</p>'
            + row("fp", 32) +
            '<div class="tile-scale">' + esc(fmt_1(fp32)) + ' MB '
            + esc(L("(raw 28.00M weights)", "（28.00M 原始浮点权重）")) + '</div></div>'
            '<div class="tile-box"><h5>Per-Channel INT8 (P8M2)</h5>'
            '<p class="sub">' + esc(L("8 bits per weight (1 byte) + channel scale", "每个权重 8 位（1 字节）+ 逐通道缩放")) + '</p>'
            + row("i8", 8) +
            '<div class="tile-scale"><b>29.94 MiB</b> '
            + esc(L("(weights + NeuralG2P v3.1 + EN PG2P)", "（含全部权重 + 纯神经前端 + 英文前端）")) + '</div></div>'
            '</div>'
            '<p class="diff-note">' + esc(L(
                "Same 28.00M neural parameters across NeuralG2P v3.1 (1.99M), S3-v3 DiT (12.48M), and MIT Vocos-24kHz (13.53M) "
                "shrink from ~112 MB in FP32 to 29.94 MiB in one P8M2 file — keeping CAM++ 0.9895 vs FP32 and "
                "+83.91 dB SI-SDR parity between PyTorch INT8 and pure Rust.",
                "覆盖 NeuralG2P v3.1（1.99M）、S3-v3 DiT（12.48M）与 MIT Vocos-24kHz（13.53M）的全部 28.00M 参数，"
                "从约 112 MB 浮点压缩至单个 29.94 MiB 的 P8M2 文件——对 FP32 保持 CAM++ 0.9895，PyTorch INT8 "
                "与纯 Rust 波形对齐达 +83.91 dB SI-SDR。")) + '</p>')


# --------------------------------------------------------------------------
# Server-rendered tables that sit next to the charts
# --------------------------------------------------------------------------
BENCH_SPEC = {
    "zh_cer": (2, "%"),
    "en_wer": (2, "%"),
    "cs_cer": (2, "%"),
    "cs_recall": (3, ""),
    "utmos_zh": (2, ""),
    "utmos_en": (2, ""),
    "rtf": (1, "x"),
    "rss_mb": (0, " MB"),
    "weights_mib": (1, " MiB"),
    "params_m": (2, " M"),
}


def bench_table(systems, metric):
    digits, unit = BENCH_SPEC[metric]
    head = t("label." + metric) + ", " + t("better_lower" if metric in (
        "zh_cer", "en_wer", "cs_cer", "rss_mb", "weights_mib", "params_m") else "better_higher")
    rows = []
    for s in systems:
        v = s[metric]
        if v is None:
            rows.append(([esc(s["name"]), esc(t("na"))], ""))
            continue
        if digits == 0:
            txt = fmt_int(v)
        elif digits == 1:
            txt = fmt_1(v)
        elif digits == 2:
            txt = fmt_2(v)
        else:
            txt = "{:.3f}".format(v)
        rows.append(([esc(s["name"]), txt + unit], "ours" if s["id"] in ("v31_native", "v25_native", "v2_native", "ours") else ""))
    return table([L("system", "系统"), head], rows, numeric=(1,))


def meta_notes():
    return (FACTS["bench_date"], FACTS["version"])


# --------------------------------------------------------------------------
# Page shell
# --------------------------------------------------------------------------
TOC_H2 = re.compile(r'<h2 id="([^"]+)"[^>]*>(.*?)</h2>', re.S)


def toc(body):
    items = []
    for anchor, text in TOC_H2.findall(body):
        text = html.unescape(re.sub(r"<[^>]+>", "", text))
        items.append((anchor, text.strip()))
    return items


def rail(body):
    items = toc(body)
    if not items:
        return ""
    lis = "".join('<li><a href="#' + a + '">' + esc(txt) + '</a></li>' for a, txt in items)
    return ('<aside class="rail"><p class="rail-title">' + esc(t("rail_title")) + '</p><ol>' + lis
            + '</ol><p class="rail-foot">' + esc(t("rail_foot")) + '</p></aside>')


def nav_items(current):
    """Chapter links shared by the desktop nav and the narrow-screen menu."""
    out = []
    for href, label, _ in NAV:
        cur = ' aria-current="page"' if href == current else ''
        out.append((href, loc(label), cur))
    return out


def nav_html(current):
    out = []
    for href, label, cur in nav_items(current):
        out.append('<a href="' + href + '"' + cur + '>' + esc(label) + '</a>')
    return '<nav class="nav" aria-label="' + esc(L("Chapters", "章节")) + '">' + "".join(out) + '</nav>'


def pager(current):
    idx = [n[0] for n in NAV].index(current)
    prev = NAV[idx - 1] if idx > 0 else None
    nxt = NAV[idx + 1] if idx + 1 < len(NAV) else None
    left = ('<a href="' + prev[0] + '"><span class="dir">' + esc(t("prev")) + '</span>'
            '<div class="t">' + esc(loc(prev[1])) + '</div></a>') if prev else '<span></span>'
    right = ('<a class="next" href="' + nxt[0] + '"><span class="dir">' + esc(t("next")) + '</span>'
             '<div class="t">' + esc(loc(nxt[1])) + '</div></a>') if nxt else '<span></span>'
    return ('<nav class="pager" aria-label="' + esc(L("Chapter navigation", "章节导航")) + '">'
            + left + right + '</nav>')


def listen_items():
    """The two hosted-demo destinations, shared with the narrow-screen menu."""
    return [(SPACE_URL, L("▶ Listen", "▶ 直接听")),
            (MS_SPACE_URL, L("▶ ModelScope", "▶ 魔搭"))]


def listen_nav():
    """The header call to action: hear the model in the browser, nothing to install.

    Same markup on every page (EN and 中文) so the entry point cannot drift between chapters.
    """
    return ('<nav class="listen" aria-label="' + esc(L("Hosted demo", "在线试听")) + '">'
            + "".join('<a href="' + url + '" rel="noopener">' + esc(label) + '</a>'
                      for url, label in listen_items()) + '</nav>')


def mobile_menu(current):
    """Narrow-screen disclosure menu; uses native <details> so it works without JS."""
    chapters = "".join('<a class="menu-link" href="' + href + '"' + cur + '>' + esc(label) + '</a>'
                       for href, label, cur in nav_items(current))
    demos = "".join('<a class="menu-demo" href="' + url + '" rel="noopener">' + esc(label) + '</a>'
                    for url, label in listen_items())
    return ('<details class="mobile-menu">'
            '<summary class="menu-btn">' + esc(L("Menu", "菜单")) + '</summary>'
            '<nav class="mobile-menu-panel" aria-label="' + esc(L("Site menu", "站点导航")) + '">'
            '<p class="menu-kicker">' + esc(L("Chapters", "章节")) + '</p>'
            '<div class="menu-links">' + chapters + '</div>'
            '<p class="menu-kicker">' + esc(L("Live demo", "在线试听")) + '</p>'
            '<div class="menu-demos">' + demos + '</div>'
            '</nav></details>')


def lang_switch(slug):
    """The EN / 中文 toggle. It points at the same chapter in the other build."""
    other = "zh" if _state["lang"] == "en" else "en"
    href = (LANG_DIR[other] + "/" if LANG_DIR[other] else "") + slug + ".html"
    if other == "en":
        href = "../" + slug + ".html"
    return ('<nav class="lang" aria-label="' + esc(t("lang_switch")) + '">'
            '<a href="' + href + '" hreflang="' + LANG_TAG[other] + '" lang="' + LANG_TAG[other]
            + '">' + esc(LANG_SELF[other]) + '</a></nav>')


def alternate_links(slug):
    """hreflang alternates, so a crawler (and the gate) can pair the two builds."""
    en = slug + ".html"
    zh = "zh-CN/" + slug + ".html"
    if _state["lang"] == "zh":
        en = "../" + en
        zh = slug + ".html"
    return ('<link rel="alternate" hreflang="en" href="' + en + '">\n'
            '<link rel="alternate" hreflang="zh-CN" href="' + zh + '">\n'
            '<link rel="alternate" hreflang="x-default" href="' + en + '">')


def footer():
    u = up()
    return (
        '<footer class="foot"><div class="foot-in">'
        '<div class="foot-brand">'
        '<div class="foot-brand-id">'
        '<img src="' + u + 'assets/brand/logo-mark.svg" alt="ShuoTTS · 说" width="38" height="38">'
        '<div><div class="foot-brand-name">ShuoTTS · 说</div>'
        '<div class="foot-brand-tag">' + esc(L("29.9 MiB Single-File Pure-Rust Bilingual TTS · VI v1.0",
                                               "29.9 MiB 单文件纯 Rust 中英双语语音合成 · VI v1.0")) + '</div></div>'
        '</div>'
        '<div class="foot-brand-tag">' + flow_dots() + ' &nbsp; '
        + esc(L("4-STEP FLOW MATCHING · 0 PYTHON · 0 GPL", "4 步流匹配 · 零 Python · 零 GPL")) + '</div>'
        '</div>'
        '<div class="foot-grid">'
        '<div><h5>' + esc(L("The model", "模型")) + '</h5><ul>'
        '<li><a href="' + u + '../en/quickstart.md">' + esc(L("Quickstart (5 minutes)", "五分钟上手")) + '</a></li>'
        '<li><a href="' + u + '../en/api.md">' + esc(L("API reference", "API 参考")) + '</a></li>'
        '<li><a href="' + u + '../en/deployment.md">' + esc(L("Deployment and runtime", "部署与运行时")) + '</a></li>'
        '<li><a href="' + u + '../en/faq.md">' + esc(L("FAQ", "常见问题")) + '</a></li></ul></div>'
        '<div><h5>' + esc(L("The evidence", "证据")) + '</h5><ul>'
        '<li><a href="' + u + '../../release/benchmarks/BENCHMARKS.md">'
        + esc(L("Benchmark method and full table", "评测方法与完整表格")) + '</a></li>'
        '<li><a href="' + u + '../../release/benchmarks/table.json">'
        + esc(L("Per-sentence scores (JSON)", "逐句得分（JSON）")) + '</a></li>'
        '<li><a href="' + u + '../../release/README.md">' + esc(L("Model card", "模型卡")) + '</a></li>'
        '<li><a href="' + u + '../../release/brand/README.md">' + esc(L("Brand identity assets (VI v1.0)", "品牌视觉规范（VI v1.0）")) + '</a></li>'
        '<li><a href="' + u + '../../baseline/README.md">'
        + esc(L("Frozen number manifests", "冻结的数字清单")) + '</a></li></ul></div>'
        '<div><h5>' + esc(L("The project", "项目")) + '</h5><ul>'
        '<li><a href="' + SPACE_URL + '" rel="noopener">'
        + esc(L("▶ Hear it in a browser (Space)", "▶ 在浏览器里听（Space）")) + '</a></li>'
        '<li><a href="' + CARD_URL + '" rel="noopener">'
        + esc(L("Model card on Hugging Face", "Hugging Face 模型卡")) + '</a></li>'
        '<li><a href="' + MS_SPACE_URL + '" rel="noopener">'
        + esc(L("▶ Hear it in a browser (ModelScope Studio)", "▶ 在浏览器里听（魔搭创空间）")) + '</a></li>'
        '<li><a href="' + MS_CARD_URL + '" rel="noopener">'
        + esc(L("Model card on ModelScope", "ModelScope 模型卡")) + '</a></li>'
        '<li><a href="' + u + '../../README.md">README</a></li>'
        '<li><a href="' + u + '../../ROADMAP.md">' + esc(L("Roadmap and acceptance gates", "路线图与验收门")) + '</a></li>'
        '<li><a href="' + u + '../../CHANGELOG.md">' + esc(L("Change log", "变更记录")) + '</a></li>'
        '<li><a href="' + u + 'README.md">' + esc(L("About this site", "关于本站")) + '</a></li></ul></div>'
        '<div><h5>' + esc(L("How to read this site", "本站怎么读")) + '</h5><ul>'
        '<li>' + L('Plain words first, terms in a <a href="limits.html#glossary">glossary</a>.',
                   '先讲人话，术语都收在<a href="limits.html#glossary">术语表</a>里。') + '</li>'
        '<li>' + L("Every number links back to the file it came from.",
                   "每个数字都能点回它的出处文件。") + '</li>'
        '<li>' + L("No trackers, no CDN, no web fonts: works offline.",
                   "没有统计、没有 CDN、没有网络字体：离线可读。") + '</li></ul></div>'
        '</div><div class="foot-note"><span>ShuoTTS · 说 ' + FACTS["version"] +
        ' (formerly Paradee-zh) - ' + esc(L("Apache-2.0 weights and runtime. Built for first-time readers.",
                      "权重与运行时均为 Apache-2.0（Vocos 为 MIT）。写给第一次读这个项目的人。")) + '</span>'
        '<span>' + esc(L("Numbers as of ", "数字截至 ")) + FACTS["bench_date"] + '. '
        + esc(L("Rebuild: ", "重新生成：")) + 'python3 docs/presentations/tools/build_site.py'
        '</span></div></div></footer>'
    )


SHELL = """<!DOCTYPE html>
<html lang="__HTML_LANG__">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<meta name="description" content="__DESC__">
<meta name="color-scheme" content="light dark">
__ALTERNATES__
<link rel="icon" type="image/svg+xml" href="__UP__assets/brand/favicon.svg">
<link rel="stylesheet" href="__UP__assets/site.css">
<script>document.documentElement.className += " js";</script>
</head>
<body data-page="__SLUG__">
<a class="skip" href="#main">__SKIP__</a>
<div class="progress" aria-hidden="true"><i></i></div>
<header class="topbar"><div class="topbar-in">
<a class="brand" href="index.html" aria-label="ShuoTTS · 说">__BRAND_LOCKUP__<span class="brand-sub">__BRAND_SUB__</span></a>
__NAV__
__LANG_SWITCH__
__LISTEN__
__MOBILE_MENU__
</div></header>
<main id="main">__BODY__</main>
__FOOTER__
<script src="__UP__assets/data.js"></script>
<script src="__UP__assets/site.js"></script>
</body>
</html>
"""


def render(slug, title, desc, body, hero=""):
    page = SHELL
    page = page.replace("__HTML_LANG__", LANG_TAG[_state["lang"]])
    page = page.replace("__TITLE__", esc(loc(title)) + " - ShuoTTS · 说")
    page = page.replace("__DESC__", esc(loc(desc)))
    page = page.replace("__SLUG__", slug)
    page = page.replace("__BRAND_LOCKUP__",
                        brand_picture("logo-lockup-light.svg", "logo-lockup-dark.svg",
                                      "ShuoTTS · 说", cls="brand-lockup"))
    page = page.replace("__BRAND_SUB__", esc(FACTS["version"]))
    page = page.replace("__SKIP__", esc(t("skip")))
    page = page.replace("__ALTERNATES__", alternate_links(slug))
    page = page.replace("__NAV__", nav_html(slug + ".html"))
    page = page.replace("__LANG_SWITCH__", lang_switch(slug))
    page = page.replace("__LISTEN__", listen_nav())
    page = page.replace("__MOBILE_MENU__", mobile_menu(slug + ".html"))
    page = page.replace("__FOOTER__", footer())
    page = page.replace("__UP__", up())
    page = page.replace("__BODY__", hero + body)
    page = page.replace("<!--PAGER-->", pager(slug + ".html"))
    return page


def page_layout(body, head=""):
    """Wrap one page. head is the page title block; it sits inside the content column."""
    content = head + body
    return ('<div class="wrap"><div class="layout"><div class="content">'
            + content + '<!--PAGER--></div>' + rail(content) + '</div></div>')


def write(path, text):
    full = os.path.join(SITE, path) if not os.path.isabs(path) else path
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(text)
    return full
