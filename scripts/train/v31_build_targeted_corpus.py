#!/usr/bin/env python3
"""Build ShuoTTS v3.1 targeted incremental golden corpus & merge into `data/v31_s3_features/`.

Targets the exact 3 weaknesses diagnosed in `reference/research/v31-audit-and-plan.md`:
  1. `zh_erhua_conv` (60 utts): lively conversational Mandarin with erhua, neutral tones,
     tight multi-syllable phrasing, and high-frequency spoken polyphones (zero overlap with Public-400).
  2. `en_rhythm_num` (70 utts): native-cadence English with strong stress/schwa rhythm contrast,
     contractions, and spelled-out numbers/years/currencies/ordinals (fixes `number_spelled` 6.0% WER).
  3. `cs_tech_flow` (50 utts): natural Mandarin-English technical & daily code-switching covering
     terms like readme/cache/timeout/wav/inference/metrics/API/GPU/CLI/WASM/ONNX.

Usage:
  # Step A (training venv): generate leakage-checked plan.jsonl
  HF_HUB_OFFLINE=1 vendor/paradee/training/.venv/bin/python scripts/v31_build_targeted_corpus.py --prepare-plan

  # Step B (conda ai env): synthesize with Qwen3-TTS-1.7B V7c + ASR/CAM++ loopback gate
  HF_HUB_OFFLINE=1 PATH="/opt/homebrew/bin:$PATH" ~/miniconda3/envs/ai/bin/python \
      scripts/v25_gen_corpus.py --run-all --voice-config configs/v25_voice_locked.json \
      --out data/v31_targeted_corpus --rerolls 1

  # Step C (training venv): extract 93.75Hz 100-Mel + v3.0.1 G2P features & merge with v25_s3v2_features
  HF_HUB_OFFLINE=1 vendor/paradee/training/.venv/bin/python scripts/v31_build_targeted_corpus.py --merge-features
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

ROOT = Path(__file__).resolve().parent.parent.parent
for _sp in (str(ROOT / "scripts/train"), str(ROOT / "scripts")):
    if _sp not in sys.path:
        sys.path.insert(0, _sp)


ZH_ERHUA_CONV = [
    "今儿天气真不错，咱们吃完午饭去公园里转一圈儿吧。",
    "你先别急着走，我这儿还有点儿事儿想跟你商量一下。",
    "那家老字号早点铺儿就在巷子口儿，豆浆油条特别香。",
    "他小时候长得瘦瘦小小的，没想到现在个头儿窜得这么高。",
    "这活儿看着简单，真上手干起来其实挺费劲儿的。",
    "咱们找个安静的地儿坐下来，顺便喝杯热茶聊会儿天儿。",
    "刚下过一场小雨，胡同儿里的石板路湿漉漉的，走路当心滑。",
    "门儿没锁，你直接推开进来就行，鞋柜就在左手边儿。",
    "她画的这幅水彩画儿特别有灵气，颜色搭得也舒服。",
    "这事儿我心里有数儿，等下周方案敲定了我第一时间告诉你。",
    "外面风刮得紧，出门记得把围巾系上，多穿点儿别冻着。",
    "小孩儿放学一回家就嚷嚷着饿了，非要吃奶奶包的小馄饨。",
    "你往前面直走两百米，过了红绿灯再往右拐个弯儿就到了。",
    "这个周末大伙儿难得凑一块儿，要不晚上一起涮顿火锅？",
    "桌子上那摞书我刚理顺了，你顺手把边儿上那张便签递给我。",
    "老张开车稳当着呢，山路再绕弯儿他也能开得平平稳稳的。",
    "我觉得这件浅灰色的外套挺衬肤色，版型也合身，穿起来精神。",
    "别光顾着低头看手机啦，抬头歇会儿眼睛，看看窗外头儿的绿树。",
    "刚才那段曲子拉得真带劲儿，台下观众掌声半天都没停。",
    "这袋栗子刚出锅还烫手呢，趁热剥开吃最甜，凉了就不好剥皮儿了。",
    "他平时话不多，但关键时候特别靠谱，交给他办的事儿准成。",
    "书架最顶上那排够不着，你搬个小板凳儿垫脚拿，千万注意安全。",
    "咱们把窗户推开透透气儿，屋里闷了一上午都觉得有点儿犯困。",
    "这两天降温降得真快，早上出门哈气都能看见白雾儿了。",
    "你别把所有的担子都往自己肩上扛，有什么难处尽管开口说。",
    "巷子深处藏着一家旧书店，里头儿连几十年前的连环画都有。",
    "锅里的排骨汤再小火炖一会儿，等萝卜炖透了味道就全出来了。",
    "这把剪刀用久了有点儿钝，得找块磨刀石好好磨一磨才能剪布。",
    "他唱歌跑调儿跑得厉害，可每次聚会还是抢着第一个拿话筒。",
    "你把钥匙挂在玄关钩子上，省得明儿早上出门又满屋子找不着。",
    "今年秋天来得晚，都十月中旬了，银杏叶儿才刚刚开始泛黄。",
    "刚搬来那会儿谁也不认识，多亏了热心的邻居帮忙照应着。",
    "这事儿说来话长，咱们先把眼下最紧要的几步处理完再细聊。",
    "小猫蜷在沙发角落里打呼噜，阳光照在毛儿上暖洋洋的。",
    "我记得冰箱里还剩半个西瓜，切几块儿冰镇一下吃着真解暑。",
    "你写的这段开头特别抓人眼球，后面的节奏要是再紧凑点儿就更棒了。",
    "他们俩从小一块儿长大，性格却截然相反，一个急躁一个沉稳。",
    "地铁早高峰人挤人，稍微晚出门五分钟就得在站台多等两趟车。",
    "这盘清炒豆芽火候掌握得刚刚好，吃起来脆生生的，一点儿都不腻。",
    "听完你的解释我总算松了口气，原本还担心项目进度赶不上呢。",
    "小院儿墙根儿底下种了几株月季，一到五月开得满墙都是花儿。",
    "这双跑鞋鞋底软乎乎的，每天晨跑五公里膝盖一点儿也不累。",
    "你要是路过菜市场，顺道帮我捎两斤新鲜毛豆和一把小葱回来。",
    "大清早公园里全是遛弯儿的大爷大妈，打太极的跳广场舞的热闹极了。",
    "那个老式闹钟滴答滴答响了一宿，害得我翻来覆去半天没睡着。",
    "咱们把流程精简一下，少走点儿弯路，效率至少能提上去一半。",
    "这杯手冲咖啡香气挺足的，入口微酸，回甘带着点儿坚果味儿。",
    "他一紧张说话就结巴，其实肚子里墨水多着呢，写文章特别厉害。",
    "刚修完的滨江绿道特别宽敞，傍晚吹着晚风骑车遛达别提多惬意了。",
    "这盒子糕点包装得真精致，拿去送长辈既体面又合他们的口味。",
    "你先把电脑重启一下试试，有时候后台进程卡住了重启就顺溜了。",
    "楼下那家面馆的炸酱面给料特别实在，黄瓜丝儿豆芽菜堆得冒尖儿。",
    "他长得跟年轻时候的爷爷一模一样，连笑起来眼角的褶子都像。",
    "这趟高铁全程不到三个钟头，早上出发中午就能赶上吃顿地道午餐。",
    "别老熬夜刷视频了，早点儿洗漱躺下，明早精神头儿才足。",
    "会议室投影仪接头有点儿松，你稍微往上托一下画面就出来了。",
    "她说话总是轻声细语的，不管遇到多大阵仗都不慌不忙、有条有理。",
    "这块老怀表走得还挺准，上满发条能安安静静走上一整天。",
    "咱们俩配合了这么久早就有了默契，一个眼神儿就知道下一步该干嘛。",
    "雨停了以后天边挂出一道彩虹，大伙儿纷纷掏出手机对着窗口拍照。",
]

EN_RHYTHM_NUM = [
    "I'm heading out in fifteen minutes, so let's wrap up the final checklist before two thirty.",
    "The package weighs twelve point four pounds and should arrive on Thursday, March twenty-first.",
    "We've cut cold-start latency from four hundred milliseconds down to just eleven point six.",
    "Could you double-check invoice number four oh seven nine before sending it to accounting?",
    "It's been three years since we moved here, and I still haven't tried every cafe on Fifth Street.",
    "The train leaves Platform Nine at seven forty-five sharp, so don't forget your ticket.",
    "Our total revenue reached two million four hundred fifty thousand dollars in the fourth quarter.",
    "She's lived in Boston, Seattle, and Austin, though she says autumn in Vermont beats them all.",
    "Temperature dropped to minus six degrees Celsius overnight, leaving frost across the entire windshield.",
    "Between nineteen ninety-eight and twenty twenty-four, storage density improved by more than a thousandfold.",
    "You'll need roughly three quarters of a cup of warm milk and two tablespoons of unsalted butter.",
    "They didn't expect ninety-four percent of respondents to pick the simpler, faster desktop layout.",
    "If you're free around half past six, we can grab dinner near the corner of Second and Pine.",
    "Flight eight ninety-two to San Francisco has been delayed by thirty-five minutes due to fog.",
    "The battery still holds eighty-seven percent of its original capacity after six hundred charge cycles.",
    "I wouldn't worry too much about a zero point three percent dip on a single noisy weekday.",
    "Her apartment is on the twenty-third floor, overlooking the harbor and the old suspension bridge.",
    "We ordered sixteen boxes of paper, forty-eight black pens, and two dozen spiral notebooks.",
    "He's always been the kind of engineer who'd rather measure twice than guess once.",
    "The museum opens at ten in the morning and closes at five thirty every day except Monday.",
    "During the marathon, she kept an even pace of four minutes and fifty seconds per kilometer.",
    "Please dial extension three one zero four if you need help resetting your hardware token.",
    "A single core processes thirty-nine point five seconds of speech in just one wall-clock second.",
    "That vintage camera cost only a hundred and twenty-five dollars at the weekend flea market.",
    "We're aiming for a twenty-eight million parameter footprint that fits comfortably inside thirty megabytes.",
    "When the storm hit at eleven fifteen, nearly twelve thousand households lost power for an hour.",
    "It wasn't until the third revision that everyone agreed the rhythm finally sounded effortless.",
    "The recipe calls for three hundred fifty grams of flour, half a teaspoon of salt, and cold water.",
    "You'd be surprised how much smoother a sentence flows once you stop pausing between every word.",
    "By the end of twenty twenty-six, over sixty-two percent of inference will run directly on device.",
    "Let's split the bill four ways—that comes out to twenty-seven dollars and eighty cents each.",
    "He read chapters one through seven on the flight and finished the epilogue right before landing.",
    "The tunnel stretches four point eight kilometers beneath the river and handles fifty thousand cars daily.",
    "There's no need to install Python or download gigabytes of runtimes just to speak a sentence.",
    "My confirmation code is seven three eight two, and the reservation is under David Miller.",
    "At twenty-four kilohertz, every frame covers ten point six seven milliseconds of crisp audio.",
    "I'd love to catch up next Tuesday afternoon if your schedule opens up after lunch.",
    "The stock climbed six point two five percent following the release of their quarterly earnings report.",
    "She's teaching a seminar on acoustic phonetics for thirty-two graduate students this semester.",
    "Don't leave the coffee brewing for more than four minutes, or it'll turn noticeably bitter.",
    "The highway exit is two miles ahead on the right, just past the big green overpass.",
    "We tested twelve different systems across four hundred bilingual utterances on identical hardware.",
    "That's the fifth time this week the elevator stopped on floor twelve for no apparent reason.",
    "Their studio sits in a converted warehouse built back in nineteen twenty-nine near the docks.",
    "Even at one point zero eight speed, every consonant stays sharp and easy to follow.",
    "Can you bring two bottles of sparkling water and a loaf of sourdough from the bakery?",
    "Our small team shipped three major releases in under nine months without burning anyone out.",
    "The average commute dropped from fifty-two minutes to thirty-four once the new express line opened.",
    "I've heard great things about that documentary, especially the opening twenty minutes in Iceland.",
    "Make sure the thermostat stays around twenty-one degrees so the plants don't dry out overnight.",
    "Room four zero two is down the hallway past the stairs, right next to the glass lounge.",
    "Ninety-nine point one percent accuracy means fewer than one character wrong per hundred spoken.",
    "They're planning a two-week road trip through Oregon and Washington starting July twelfth.",
    "Honestly, I'd rather have a slightly brisker cadence than a slow voice that drags every syllable.",
    "The audiobook runs eleven hours and forty-two minutes, narrated in a warm conversational style.",
    "Serial number nine eight zero five passed every stress test at forty-five degrees ambient heat.",
    "We couldn't tell the four-step distilled model apart from the eight-step teacher in blind listening.",
    "Just drop the file into your browser window and hit play—it'll start talking in under a second.",
    "The bridge was repainted in nineteen eighty-six using more than eight thousand gallons of primer.",
    "If the latency spikes above one hundred fifty milliseconds, switch the worker back to streaming mode.",
    "She picked up three fresh peaches, half a kilo of cherries, and a bunch of mint leaves.",
    "You won't notice any robotic breaks when vowels connect smoothly across everyday phrases.",
    "Order number six four one nine is packed and waiting at pickup counter number three.",
    "Between eight and nine thirty, the park fills with joggers, cyclists, and people walking dogs.",
    "That compact binary weighs only one point six five megabytes and launches in eleven milliseconds.",
    "We've got two hundred fifty seats in the main auditorium and another forty in the balcony.",
    "Take the third turning after the roundabout, then drive straight for roughly half a kilometer.",
    "After twelve rounds of tuning, the harmonic detail finally matched the studio reference recording.",
    "It's a quarter to nine already—if we don't leave right now, we'll miss the opening trailer.",
    "Zero external dependencies means the exact same code runs on macOS, Linux, Windows, and Chrome.",
]

CS_TECH_FLOW = [
    "我刚把最新的 README 和 benchmark 图表推上去了，你顺便看一眼格式对不对。",
    "这个接口的 timeout 设成五秒太紧了，高峰期偶发抖动就会直接触发重试。",
    "本地跑了一轮 inference 压测，单核稳定在三十九倍实时，内存峰值也只有六十多兆。",
    "记得把旧的 cache 清一下，不然浏览器还会一直加载上周缓存的那版 WASM 文件。",
    "导出后的 wav 样本我都放进盲测页面了，响度已经对齐到负二十三 dB。",
    "这组 metrics 看起来很稳，普通话 CER 压进百分之一以内，混读召回也涨上来了。",
    "我们把整套 Rust CLI 编译成单文件后，不装 Python 也能在终端里秒开合成。",
    "刚才那个 PR 的 CI 五个 job 全绿了，现在可以直接 merge 到主分支。",
    "如果你只测首包延迟，建议开流式 streaming 模式，第一句算完两百毫秒就能出声。",
    "别忘了检查一下 ONNX 和纯 Rust 的数值对齐，SI-SDR 至少得保持在八十分贝以上。",
    "这台机器没有独立 GPU，全靠 M1 Pro 的 CPU 单核跑 Accelerate 依然非常流畅。",
    "我在 worker 里加了分句队列，哪怕用户粘贴一万字的长文也不会把主线程卡死。",
    "上次那个 OOV 报错是因为混读里夹了冷门符号，开启 tolerant 模式后就能安全跳过。",
    "前端的 API 设计尽量保持极简，传一个模型路径和一段文本就能直接拿到音频。",
    "这份 JSON 配置文件里的音色顺序千万别动，否则中英文路由会静默串位。",
    "昨晚把 Docker 镜像瘦身了一轮，删掉多余依赖后构建时间从八分钟缩到了九十秒。",
    "我们在 Vocos 声码器上做了逐通道 INT8 量化，体积直接缩了四倍，耳朵几乎听不出差别。",
    "跑完 Public-400 评测后，脚本会自动生成对比 report 和逐句误差清单。",
    "这个分支改了 RoPE 缓存和算子内存布局，纯 Rust 后端提速了将近百分之九。",
    "客户那边需要支持离线语音播报，ShuoTTS 这种三十兆以内的端侧方案正好严丝合缝。",
    "排查日志发现不是模型慢，而是每次调用都在重复初始化 tokenizer 拖慢了响应。",
    "把配置文件放进 Git 仓库里做单测覆盖，以后谁改了参数都能在 CI 里立刻拦住。",
    "这一版我们去掉了庞大的外部词典，改用不到两兆的神经模型实时消歧多音字。",
    "你可以用 curl 测一下接口返回，看看 header 里的缓存策略有没有正确生效。",
    "我们在 Hugging Face Space 上部署了纯静态 demo，完全零后端算力成本。",
    "语音合成里最怕的就是 latency 忽高忽低，复用了 scratch 缓冲区以后抖动明显小多了。",
    "这段代码里的正则会把型号连字符误拆成负号，加一条前置规则就能彻底根治。",
    "如果你要对比两个 checkpoint 的效果，一定要用同一批留出句做盲听 AB 测试。",
    "新加的单元测试把所有边界场景都盖住了，包括版本号、货币金额和倍率符号。",
    "模型加载走 mmap 零拷贝映射，冷启动只需要十几毫秒，特别适合命令行工具。",
    "把长句按自然标点切块送进流式播放器，用户在网页里点下按钮几乎零等待。",
    "这一轮微调重点补了儿化音和英文数字拼读，目标是把自然度和连贯性再提一档。",
    "我们顺手检查了所有 Markdown 链接，确保中英文文档结构完全同步、没有死链。",
    "压测脚本跑完以后会自动把 CPU 占用和峰值 RSS 写进汇总表，方便横向比较。",
    "刚才复现了你在 demo 里遇到的读音问题，原来是英文切分和数字转换先后顺序打架了。",
    "用 Whisper 跑完混读评测后，英文专业术语的召回率从百分之八十九提到了九十二。",
    "这个算法在四步流匹配下已经非常清晰，如果将来蒸馏到两步速度还能再翻一倍。",
    "建议先把高 ROI 的前端和算子优化发布上线，再紧接着推进模型级的韵律微调。",
    "每次更新权重前都要跑一遍回归脚本，确认三十四条金句零回归、零静音坏帧。",
    "纯前端 Web Audio 队列播放的好处是兼容性极好，Chrome 和 Safari 上都很顺滑。",
    "我们把训练数据里的低质量幻觉样本全都过滤掉了，只留最干净的百分之八十八。",
    "这组对比图统一用了翠绿和冷灰配色，信息层次比原来干巴巴的表格直观太多了。",
    "如果遇到超长无标点文本，前端会自动按权重在安全边界切段，保证绝对不崩溃。",
    "这套纯 Rust 引擎不依赖任何 GPL 组件，商业项目也可以放心直接集成。",
    "我们在 macOS 上走 Accelerate，在 Linux 和浏览器里走 SIMD 优化，跨平台体验一致。",
    "调完默认语速和节奏对比度后，中文听起来不再一字一顿，英文也更接近母语语流。",
    "把这次的法医分析全部记进研究文档和 GitHub Issues，方便后续版本继续追踪。",
    "前端音素查看器现在可以折叠展开，开发者一眼就能核对每个多音字标得对不对。",
    "等新权重导出成单文件后，直接替换模型文件就能在原版 CLI 和网页里跑起来。",
    "所有实验结论都以实测数据和人耳盲听为准，不靠主观猜测也不夸大指标。",
]


def norm_key(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", str(text).lower())


def load_all_forbidden_keys() -> set[str]:
    keys: set[str] = set()
    for p in (
        ROOT / "release/benchmarks/eval_set.jsonl",
        ROOT / "out/eval/g3_v12/manifest.jsonl",
        ROOT / "data/v25_s3v2_features/golden_manifest.jsonl",
    ):
        if p.exists():
            for ln in p.read_text(encoding="utf-8").splitlines():
                if not ln.strip():
                    continue
                r = json.loads(ln)
                for k in ("text", "raw_text", "ref", "ref_norm"):
                    if r.get(k):
                        keys.add(norm_key(r[k]))
    gp = ROOT / "scripts/golden_zh_en.json"
    if gp.exists():
        g = json.loads(gp.read_text(encoding="utf-8"))
        items = g if isinstance(g, list) else g.get("cases", g.get("sentences", []))
        for it in items:
            t = it.get("text") if isinstance(it, dict) else str(it)
            if t:
                keys.add(norm_key(t))
    return keys


def prepare_plan(out_dir: Path) -> None:
    import v25_gen_corpus as gc
    from v25_g2p import V25G2P

    out_dir.mkdir(parents=True, exist_ok=True)
    forbidden = load_all_forbidden_keys()
    g2p = V25G2P(
        char_vocab_path=ROOT / "configs/v25_char_vocab.json",
        neural_g2p_ckpt=ROOT / "checkpoints/v25_neural_g2p_distill/neural_g2p_distill_best.pt",
    )

    specs = [
        ("zh_core", "zh", "v31_erhua_conv", ZH_ERHUA_CONV),
        ("en", "en", "v31_en_rhythm_num", EN_RHYTHM_NUM),
        ("cs", "zh", "v31_cs_tech_flow", CS_TECH_FLOW),
    ]
    rows = []
    seen = set()
    idx_by_b: dict[str, int] = {}

    for bucket, lang, src, sents in specs:
        for raw in sents:
            raw = raw.strip()
            nk = norm_key(raw)
            assert nk not in forbidden, f"Leakage/dup detected: {raw}"
            assert nk not in seen, f"Internal dup: {raw}"
            seen.add(nk)

            t_txt, ref_norm = gc.make_teacher_text_and_ref(raw, bucket)
            en_terms = gc.extract_en_terms(raw) if bucket == "cs" else []

            # Verify strict 0 OOV and <= 220 phonemes under v3.0.1 G2P!
            ps, tids, cids = g2p.phonemize(t_txt, "en" if bucket == "en" else "zh")
            assert ps and len(ps) <= 220, f"Bad phoneme length {len(ps)} for {raw}"
            assert len(tids) == len(cids)

            k = idx_by_b.get(bucket, 0)
            idx_by_b[bucket] = k + 1
            rows.append({
                "id": f"v31_{bucket}_{k:04d}",
                "bucket": bucket,
                "lang": lang,
                "src": src,
                "raw_text": raw,
                "teacher_text": t_txt,
                "ref_norm": ref_norm,
                "en_terms": en_terms,
            })

    plan_p = out_dir / "plan.jsonl"
    with plan_p.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} leakage-free, 0-OOV targeted rows -> {plan_p}")
    for b, cnt in idx_by_b.items():
        print(f"  {b:10s}: {cnt}")


def merge_features(targeted_dir: Path, base_dir: Path, out_dir: Path) -> None:
    from v25_g2p import V25G2P
    from v25_prepare_s3_dataset import trim_outer_silence
    from v25_vocos_quant_audit import extract_vocos_mel, load_vocos24k

    out_dir.mkdir(parents=True, exist_ok=True)
    gm = targeted_dir / "golden_manifest.jsonl"
    if not gm.exists():
        raise SystemExit(f"Missing {gm}; run v25_gen_corpus.py --run-all first")

    base_train = torch.load(base_dir / "train_s3.pt", map_location="cpu", weights_only=False)
    base_val = torch.load(base_dir / "val_s3.pt", map_location="cpu", weights_only=False)
    mel_mean = float(base_train["mel_mean"])
    mel_std = float(base_train["mel_std"])

    g2p = V25G2P(
        char_vocab_path=ROOT / "configs/v25_char_vocab.json",
        neural_g2p_ckpt=ROOT / "checkpoints/v25_neural_g2p_distill/neural_g2p_distill_best.pt",
    )
    _vocos, fb = load_vocos24k(ROOT / ".tmp/vocos24k/pytorch_model.bin")

    new_items = []
    skipped = 0
    for ln in gm.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        r = json.loads(ln)
        if not r.get("gate_pass", True):
            skipped += 1
            continue
        wav_p = Path(r["wav"])
        if not wav_p.exists():
            skipped += 1
            continue
        wav, sr = sf.read(str(wav_p), dtype="float32")
        if wav.ndim > 1:
            wav = wav.mean(axis=1)
        assert sr == 24000, f"Unexpected sr={sr}"
        wav = trim_outer_silence(wav, sr=24000)
        voice = "en" if r["bucket"] == "en" else "zh"
        txt = str(r.get("teacher_text") or r["raw_text"]).strip()
        ps, tids, cids = g2p.phonemize(txt, voice)
        with torch.no_grad():
            mel = extract_vocos_mel(torch.from_numpy(wav).unsqueeze(0), fb)[0]  # [100, T]
        if mel.shape[1] < len(tids) + 2 or len(tids) > 252:
            skipped += 1
            continue
        new_items.append({
            "id": r["id"],
            "bucket": r["bucket"],
            "ids": torch.tensor(tids, dtype=torch.int16),
            "char_ids": torch.tensor(cids, dtype=torch.int16),
            "mel": mel.to(torch.float16),
            "targeted": True,
        })

    # Re-tag base items with targeted=False and keep val_s3.pt 100% identical for apples-to-apples comparison
    merged_train = []
    for it in base_train["items"]:
        d = dict(it)
        d["targeted"] = False
        merged_train.append(d)
    merged_train.extend(new_items)

    torch.save({"items": merged_train, "mel_mean": mel_mean, "mel_std": mel_std}, out_dir / "train_s3.pt")
    torch.save(base_val, out_dir / "val_s3.pt")
    print(f"Merged v3.1 train set: base={len(base_train['items'])} + targeted={len(new_items)} (skipped={skipped}) = {len(merged_train)}")
    print(f"Val set preserved identically: {len(base_val['items'])} items -> {out_dir / 'val_s3.pt'}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prepare-plan", action="store_true")
    ap.add_argument("--merge-features", action="store_true")
    ap.add_argument("--targeted-dir", default=str(ROOT / "data/v31_targeted_corpus"))
    ap.add_argument("--base-dir", default=str(ROOT / "data/v25_s3v2_features"))
    ap.add_argument("--out-dir", default=str(ROOT / "data/v31_s3_features"))
    args = ap.parse_args()
    if args.prepare_plan:
        prepare_plan(Path(args.targeted_dir))
    if args.merge_features:
        merge_features(Path(args.targeted_dir), Path(args.base_dir), Path(args.out_dir))


if __name__ == "__main__":
    main()
