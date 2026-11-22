/* ============================================================
   Paradee-zh 实验汇报 · 数据层（唯一真源）
   规则：每个数字必须带 src（落盘出处）。没有出处的数字不许进这个文件。
   出处即文件路径；章节指到文件里的表/节。
   ============================================================ */
window.RD = {

  meta: {
    title: "把 82M 的教师压进 8.46 MB",
    subtitle: "Paradee-zh：一次端侧中英双语 TTS 蒸馏的完整实验汇报",
    snapshot: "2026-11-19 20:25",
    repo: "paradee-zh",
    note: "本页所有数字都来自仓库里落盘的证据文件；出处以小字标在每张图下方。"
  },

  /* ---------- 交付物四版（baseline/*_manifest.json 是权威） ---------- */
  versions: [
    {
      id: "v1.0", name: "v1.0", date: "2026-11-14",
      bytes: 8462135, voice: "zf_002", change: "首个端到端交付：热启动两半 + 20k 谱步 + 3k 对抗",
      dtw: 1.0748, cer: {zh: 8.83, en: 14.38, cs: 10.06},
      utmos: {zh: 3.7178, en: 4.3686, cs: 4.0542},
      campp: null, spk: 1.0216, rtf: null, tone: null,
      src: "baseline/v1.0_manifest.json · ROADMAP §4"
    },
    {
      id: "v1.1", name: "v1.1", date: "2026-11-16",
      bytes: 8462409, voice: "zf_023", change: "主音色换 zf_023，全网络重训（10.6 h）",
      dtw: 1.0198, cer: {zh: 8.67, en: 14.17, cs: 7.60},
      utmos: {zh: 3.5860, en: 4.3801, cs: 4.0033},
      campp: 0.9493, spk: 1.0216, rtf: {t1: 34.6, t2: 52.5}, tone: {legacy: 8.34, decisive: 1.19},
      src: "baseline/v1.1_manifest.json · reference/research/v11-g3-result.md"
    },
    {
      id: "v1.11", name: "v1.1.1", date: "2026-11-16",
      bytes: 8462409, voice: "zf_023", change: "权重逐字节不变，只加读音前端 B1（默认关）",
      dtw: 1.0198, cer: {zh: 8.67, en: 14.17, cs: 7.60},
      utmos: {zh: 3.5860, en: 4.3801, cs: 4.0033},
      campp: 0.9493, spk: 1.0216, rtf: {t1: 34.6, t2: 52.5}, tone: {legacy: 8.34, decisive: 1.19},
      extra: "表面读音准确率 76.89% → 95.15%（518 字次可归属口径）",
      src: "baseline/v1.1.1_manifest.json · reference/research/v111-release.md"
    },
    {
      id: "v1.2", name: "v1.2", date: "2026-11-17",
      bytes: 8462409, voice: "zf_023", change: "只换文本端权重：三声语料重规划 + 2000 步 + 起音帧加权",
      dtw: 1.0289, cer: {zh: 8.44, en: 14.58, cs: 7.92},
      utmos: {zh: 3.5709, en: 4.3840, cs: 3.9949},
      campp: 0.9445, spk: 1.0188, rtf: {t1: 35.3, t2: 53.2}, tone: {legacy: 9.33, decisive: 2.04},
      live: true,
      src: "baseline/v1.2_manifest.json · metrics.g3 / metrics.rtf"
    }
  ],

  teacher: {
    name: "教师（Kokoro 系 · 82M）",
    cer: {zh: 8.84, en: 14.60, cs: 9.22},
    utmos: {zh: 3.9522, en: 4.5205, cs: 4.2183},
    csRecall: 0.7983,
    src: "baseline/v1.2_manifest.json · metrics.g3.cer_teacher + metrics.g3.utmos_teacher"
  },

  /* ---------- 体积与参数预算 ---------- */
  budget: {
    params: {text: 4.232, decoder: 3.653, total: 7.885, unit: "M"},
    bytes: {fp32: 34779522, int8: 8462409, target: 9000000, hard: 10000000},
    targetShare: 0.940, hardShare: 0.846,
    headroomTarget: 0.54, headroomHard: 1.54,
    src: "reference/pipeline-deck/results.html#budget · ROADMAP.md §7.1 G-A / §8 实测常数"
  },

  /* ---------- 链路与帧阶梯 ---------- */
  ladder: [
    {stage: "文本", unit: "字符 / 音素", rate: null, note: "中文 178 槽位词表（中英共用 171 符号）"},
    {stage: "时长", unit: "25 ms / 帧", rate: 40, note: "时长单位：每个音素占多少个 25 ms 帧"},
    {stage: "F0 / 能量", unit: "12.5 ms / 帧", rate: 80, note: "声码器帧率：F0 与 N 在这一档采样"},
    {stage: "梅尔谱", unit: "12.5 ms / 帧", rate: 80, note: "80 维 log-mel，进入解码器"},
    {stage: "波形", unit: "1 / 24000 s", rate: 24000, note: "24 kHz 采样；每条音频 600 × F 样本"}
  ],
  ladderSrc: "reference/research/pipeline-anatomy.md · ROADMAP.md §8 实测常数",
  vocab: {slots: 178, symbols: 171, sameId: 105, padRowNorm: 12.4},

  /* ---------- 语料 ---------- */
  corpus: {
    lines: 24022, hours: 45.46, diskGB: 10.4,
    split: {zh: {lines: 12000, hours: 23.27}, en: {lines: 8000, hours: 16.37}, cs: {lines: 4000, hours: 5.82}},
    rate: {
      zh: {p5: 3.87, p50: 4.32, p95: 4.75, lo: 3.60, hi: 5.00},
      cs: {p5: 2.83, p50: 3.32, p95: 3.80, lo: 2.60, hi: 4.20}
    },
    throughput: 11.0, throughputNote: "4 进程 × 2 线程聚合（单进程 4.4×）",
    src: "out/reports/g0b.json · AGENTS.md §6.3 · ROADMAP.md §8"
  },

  /* ---------- 验收门 ---------- */
  gates: [
    {id: "G0", name: "G0 基线闭环", scale: "560 句",
     value: "OOV = 0；热启动 strict load 202/202；perturb_row0_moves [143.3, 0.0]",
     verdict: "pass", note: "pad 行确实学出了东西（不是随机行）",
     src: "ROADMAP §4 · reference/research/m0-baseline.md"},
    {id: "G0b", name: "G0b 语料门", scale: "24,022 行 / 45.46 h",
     value: "10.4 GB · 0 problems · 语速分布落带（zh 3.60–5.00 / cs 2.60–4.20）",
     verdict: "pass", note: "判分布（p5/p95），不判每一行",
     src: "out/reports/g0b.json · AGENTS §6.3"},
    {id: "G1", name: "G1 文本端", scale: "600 句",
     value: "dur_mae 3.74 ms · style 两行分离 · DTW 0.8315",
     verdict: "partial", note: "dur/style 通过；DTW 门 0.60 FAIL → 门待重校准到 0.90",
     src: "ROADMAP.md §4"},
    {id: "G2", name: "G2 完整学生", scale: "600 句",
     value: "UTMOS(en) 4.3686 · DTW 1.0748 · CER zh 8.83 / cs 10.06 / en 14.38%",
     verdict: "partial", note: "utmos_en 通过；DTW 门 0.40 FAIL → 门待重校准",
     src: "ROADMAP §4 · baseline/v1.0_manifest.json"},
    {id: "G3", name: "G3 交付解码器", scale: "600 句",
     value: "zh CER 8.83% vs 教师 8.66%；混读召回 0.8067 vs 0.7667；声调 legacy 8.60% / decisive 1.36%",
     verdict: "partial", note: "3/5 PASS；两条 FAIL 是门/判据问题（门槛低于教师、legacy 声调口径）",
     src: "ROADMAP.md §4"},
    {id: "G4", name: "G4 交付产物", scale: "scripts/verify_artifact.sh",
     value: "8.46 MB · 金句 PASS · G2P 一致性 PASS(n=100) · 金句 CER 4.53% · RTF 1T 35.7× / 2T 53.4×",
     verdict: "pass", note: "6/6 PASS（其它时点读数 33.2/35.1× 不混用）",
     src: "ROADMAP §4 · out/reports/rtf.json"},
    {id: "G111", name: "v1.1.1 前端门", scale: "518 字次 / 340 句 / 34 金句",
     value: "B1 selftest 95.15%（D0 76.89% → D1+B1 95.15%）；结构违例 0、OOV 0",
     verdict: "pass", note: "三门前端 PASS；零字节、默认关",
     src: "reference/research/v111-release.md"},
    {id: "G12", name: "v1.2 声调门", scale: "600 句 × 三档口径",
     value: "曲线侧 zh 17.90 → 5.79%（span −1 34.83→27.77、+1 5.39→0.58，三档同向）；音频侧 zh 2.28 → 0.97%",
     verdict: "pass", note: "仪器三门 PASS；⚠ 可听性判据未达到 ⇒ 只发布「更准」，不发布「更好听」",
     src: "baseline/v1.2_manifest.json · reference/research/v12-release.md"}
  ],

  /* ---------- 五把尺子与地板 ---------- */
  rulers: [
    {name: "中文 CER", how: "Paraformer-zh 逐句转写对字（ref 先过 cn2an）",
     floor: 0, floorLabel: "整段解码 20.5% vs 逐句 3.2%",
     note: "必须逐句；整段会把端点/边界算成错字",
     src: "reference/research/measurement-caveats.md §3 · AGENTS.md §2 #12"},
    {name: "UTMOS", how: "UTMOS22 ONNX 打分（自然度）",
     floor: 0.011, floorLabel: "±0.011 是抽样地板，不是 RNG",
     note: "臂间不可排序：±0.05 是全局平移",
     src: "reference/research/eval-power-protocol.md §1.1 · reference/research/utmos-is-a-global-shift.md"},
    {name: "DTW", how: "对数梅尔谱动态时间规整",
     floor: 0.12, floorLabel: "底噪 0.12（不是 0.3077）",
     note: "clamp 改一个量级 → 读数 3 倍 ⇒ 绝对值只在本栈可比",
     src: "reference/research/measurement-caveats.md §3 · AGENTS.md §8.1"},
    {name: "CAM++", how: "说话人相似度（学生 vs 教师）",
     floor: 0.90, floorLabel: "硬门 ≥ 0.90",
     note: "只训 style 行换音色 = 0.7535（这条捷径已否证）",
     src: "reference/research/v11-zf023-plan.md · reference/research/voice-expansion.md"},
    {name: "声调", how: "F0 轮廓斜率方向一致率",
     floor: 0.0136, floorLabel: "legacy 8.60% / 新窗口 9.09% / decisive 1.36%",
     note: "三套数必须一起报；decisive 分母只有 3615",
     src: "reference/research/measurement-caveats.md §1"}
  ],

  /* ---------- 每把尺子的分辨力（能看见多大的差异） ---------- */
  power: [
    {
      name: "UTMOS（自然度）", unit: "ΔUTMOS", floor: 0.011, floorText: "±0.011",
      marks: [
        {v: 0.0207, label: "候选 C +0.0207"},
        {v: 0.0596, label: "B1 +0.0596"},
        {v: -0.0363, label: "8k 满臂 −0.0363"}
      ],
      src: "reference/research/utmos-is-a-global-shift.md · reference/research/eval-power-protocol.md §1.1"
    },
    {
      name: "DTW（波形距离）", unit: "ΔDTW", floor: 0.12, floorText: "0.12",
      marks: [
        {v: 0.009, label: "v1.1→v1.2 +0.009"},
        {v: -0.2078, label: "R1 对调 −0.2078"}
      ],
      src: "reference/research/measurement-caveats.md §3 · reference/research/optimization-plan.md §4"
    },
    {
      name: "声调（三声判错率）", unit: "pp", floor: 1.2, floorText: "≈1.2 pp",
      marks: [
        {v: -12.11, label: "v1.2 −12.11 pp"},
        {v: 0.04, label: "臂间 +0.04 pp"}
      ],
      src: "reference/research/retrain-variance.md §10 · reference/research/v12-release.md"
    },
    {
      name: "中文 CER", unit: "pp", floor: 0.59, floorText: "±0.59 pp",
      marks: [
        {v: -0.23, label: "v1.2 −0.23 pp（区间含 0）"}
      ],
      src: "reference/research/reading-prize.md（G2 中文 CER 的配对分辨率 ±0.59 pp）"
    }
  ],
  /* ---------- 统计纪律 ---------- */
  stats: {
    sd: [0.131, 0.157], ciHalf: [0.019, 0.022], mde: [0.026, 0.031],
    nFor011: 1600, nForDelta030: 196, nForDelta020: 442, nForDelta011: 1460,
    gainGate: "+0.011 且 CI 下界 > 0", worseGate: "CI 下界 > −0.030",
    aaDelta: 0.0000, retrainD: 0.0003, toneRes: 1.21,
    src: "reference/research/eval-power-protocol.md · AGENTS.md §6.4 · reference/research/retrain-variance.md"
  },

  /* ---------- 2×2 归因 ---------- */
  attribution: {
    cells: [
      {k: "TT", label: "教师文本端 + 教师解码器", v: 0.1195, role: "底噪锚"},
      {k: "TS", label: "教师文本端 + 学生解码器", v: 0.8625, role: ""},
      {k: "ST", label: "学生文本端 + 教师解码器", v: 0.8285, role: ""},
      {k: "SS", label: "学生文本端 + 学生解码器", v: 1.0668, role: "全学生"}
    ],
    swap: {a: 1.0748, b: 0.8670, pct: -19.3},
    shapley: {decoder: 52.2, text: 47.8},
    interaction: -0.32, interactionFloor: -0.48,
    src: "AGENTS.md §8.3（2×2 归因与 Shapley）· reference/research/optimization-plan.md §4"
  },

  /* ---------- UTMOS 全局平移 ---------- */
  shift: {
    arms: [
      {arm: "A 2k（v3 语料）", mean: -0.0142, rho: -0.156, q1: 0.0117, q4: -0.0446, gap: 0.056},
      {arm: "B 起音加权", mean: -0.0150, rho: -0.277, q1: 0.0221, q4: -0.0739, gap: 0.096},
      {arm: "v4（F0+时长）", mean: 0.0226, rho: -0.244, q1: 0.0736, q4: -0.0187, gap: 0.092},
      {arm: "v6（teacher+时长）", mean: 0.0517, rho: -0.292, q1: 0.1034, q4: 0.0026, gap: 0.101},
      {arm: "C = v7（v4+加权）", mean: 0.0207, rho: -0.234, q1: 0.0685, q4: -0.0231, gap: 0.092},
      {arm: "B1（teacher+边界层）", mean: 0.0596, rho: -0.262, q1: 0.0939, q4: -0.0085, gap: 0.102}
    ],
    src: "reference/research/utmos-is-a-global-shift.md（表为唯一落盘处）"
  },

  /* ---------- 森林图（9 臂 × zh/cs 配对 ΔUTMOS） ---------- */
  forest: {
    floor: 0.011,
    arms: [
      {arm: "D v3+边界层", zh: [0.036483, 0.015682, 0.057380], cs: [-0.004066, -0.020097, 0.012110], src: ".tmp/bench/night/V3B1_VERDICT.json"},
      {arm: "B1 边界层", zh: [0.059585, 0.039894, 0.079479], cs: [0.021980, 0.006030, 0.038197], src: ".tmp/bench/night/V7B_VERDICT.json"},
      {arm: "v7 叠加 2k", zh: [0.020704, 0.000629, 0.040618], cs: [0.007413, -0.010027, 0.024809], src: ".tmp/bench/night/V7_VERDICT.json"},
      {arm: "v6 纯时长", zh: [0.051732, 0.033623, 0.069936], cs: [0.022582, 0.007621, 0.037518], src: ".tmp/bench/night/V6_VERDICT.json"},
      {arm: "v4 F0+时长", zh: [0.022650, 0.003710, 0.041927], cs: [-0.001862, -0.018323, 0.014045], src: ".tmp/bench/v2/tonerep_v4_pair.json"},
      {arm: "B 加权 2k（= v1.2）", zh: [-0.015000, -0.033300, 0.003800], cs: [-0.008400, null, null], src: ".tmp/bench/night/ONSETW_VERDICT.json"},
      {arm: "A 普通 2k", zh: [-0.014208, -0.033527, 0.004738], cs: [-0.017086, -0.033535, -0.000422], src: ".tmp/bench/night/paired_2k.json"},
      {arm: "v5 cs 重夹", zh: [-0.013600, -0.034600, 0.006700], cs: [-0.023200, -0.039300, -0.007500], src: ".tmp/bench/night/V5_VERDICT.json"},
      {arm: "8k 满臂", zh: [-0.036329, -0.058000, -0.015000], cs: [-0.036719, -0.056000, -0.019000], src: ".tmp/bench/night/FULL_ARM_VERDICT.json"}
    ],
    note: "B 加权 2k 的 cs 无落盘 CI ⇒ 画成菱形（点估计），不假装有区间。",
    src: ".tmp/bench/night/*_VERDICT.json（与 deck F1 同一入口）"
  },

  /* ---------- v1.2 声调三口径 ---------- */
  tone: {
    buckets: [
      {b: "zh", base: 17.90, now: 5.79, spans: {m1: [34.83, 27.77], m0: [17.90, 5.79], p1: [5.39, 0.58]}, audio: [2.28, 0.97]},
      {b: "cs", base: 15.18, now: 8.31, spans: {m1: [26.14, 25.00], m0: [15.18, 8.31], p1: [7.84, 4.25]}, audio: [2.82, 1.85]}
    ],
    teacher: "教师自己就把三声读成四声 20–26%（v1.0 继承 26.5%）",
    mechanism: [
      {k: "语料侧", v: "把教师实现错的三声 F0 目标离线改成规范半三声：起音落在句级 p10..p90 的 2.20 带内，左边界台阶夹到自然 p90 327 音分，移除前一音节拖拽（replan-v3）"},
      {k: "训练侧", v: "文本端从 v1.1 再训 2000 步，并对每个音节前 25 ms 的 F0 帧加权（权重 ×2）"},
      {k: "不动", v: "解码器与 v1.1 逐字节相同、体积不变、图拓扑逐节点相同 ⇒ 变好只能来自文本端"}
    ],
    knobNotConfirmed: "旋钮自己的预注册主判据（low_rate 每桶 +≥0.08）未过（+0.0376）⇒ 记「更准」，不记「机理被证实」",
    ear: "耳朵三包 24 句 0 句更差，但预注册可听性判据（8 句 ≥6 判更好）实测 2–3/8 未达到",
    src: "baseline/v1.2_manifest.json · reference/research/tone-repair-v3.md · reference/research/v12-release.md"
  },

  /* ---------- 判决泳道（14 条研究线） ---------- */
  lanes: [
    {line: "声调 · 语料侧", did: "三声 F0 目标重规划（v3 语料）+ 2000 步 + 起音帧加权", st: "win", stText: "已发布 = v1.2",
     key: "三声判错 17.90% → 5.79%（音频侧 2.28% → 0.97%）；耳朵 24 句 0 句更差", src: "reference/research/tone-repair-v3.md"},
    {line: "自然度 · v6", did: "语料原样，只把 zh 三声时长目标 ×1.43，2000 步", st: "win", stText: "有收益",
     key: "zh 配对 UTMOS +0.0517 [+0.0336, +0.0699]", src: ".tmp/bench/night/V6_VERDICT.json"},
    {line: "读音 · 前端 B1", did: "多音字 + 连读变调补丁（18 条词表），默认关", st: "win", stText: "已发版 = v1.1.1",
     key: "表面读音准确率 76.89% → 95.15%，权重逐字节不变", src: "reference/research/v111-release.md"},
    {line: "叠加实验 v7", did: "v4 语料 + 起音帧加权，2000 步", st: "dead", stText: "耳朵否决 · 留档",
     key: "仪器四门全过（UTMOS +0.0207）但耳朵 1 好/6 平/1 差；缺陷归因在 v4 语料组合", src: ".tmp/bench/night/V7_CANDIDATE.md"},
    {line: "难例定向 A-θ", did: "只对被判成高位下沉的三声起音帧加权", st: "idle", stText: "未开跑",
     key: "相对增益上限 37×（当前旋钮 1.61×）；34 min 可判死", src: "reference/research/hard-case-targeting.md"},
    {line: "边界时长层 B1", did: "只拉边界音节发声核 ×1.4，死帧等量让出", st: "win", stText: "有收益（机制不成立）",
     key: "UTMOS +0.0596、可懂度 −0.193 pp、语速 −0.95%（门内）；但剂量×收益相关 +0.0515（含 0）⇒ 机制不成立", src: ".tmp/bench/night/V7B_VERDICT.md"},
    {line: "v1.3 候选 D", did: "v3 语料 + 边界层，其余完全同 v1.2", st: "win", stText: "已判 WIN · 不替换",
     key: "WIN（自然度 +0.0365、CER −0.107 pp）但预注册第 2 条失败：两口径声调都更差（7.55% vs 5.79%、1.66% vs 0.97%）", src: ".tmp/bench/night/V3B1_VERDICT.md"},
    {line: "stage-1 目标重渲染 S1b", did: "先补谱步预算（warm restart 20k，1.85 h）", st: "idle", stText: "脚本就绪未跑",
     key: "外部证据 +0.096 里「配方」只值 +0.001，其余是预算", src: "reference/research/stage1-target-rerender-plan.md"},
    {line: "加预算 2k→8k", did: "2000 → 8000 步；峰值 lr 重热 700 步；对抗 3k→6k", st: "dead", stText: "关线",
     key: "8k 配对 UTMOS −0.0363（显著变差）；极端 lr 只值 +0.0218 且 400 步饱和 ⇒ 2000 步是拐点", src: ".tmp/bench/night/FULL_ARM_VERDICT.json"},
    {line: "cs 目标侧", did: "把 cs 的边界台阶夹到它自己的自然值（252.5 音分）", st: "dead", stText: "关线",
     key: "每个 cs 读数都反向（UTMOS −0.0232）⇒ 语料 clamp 不约束渲染", src: ".tmp/bench/night/V5_VERDICT.json"},
    {line: "量化 / 精度", did: "int8 配置扫描 + QAT、int4、fp16 混精", st: "dead", stText: "关线",
     key: "int8 已在地板（−0.0126）；int4 −0.2467 且运行时无 int4 卷积；混精双 FAIL", src: "reference/research/quantization-audit.md"},
    {line: "容量 / 架构", did: "dilation、解码器通道 80→160、加宽 head/trunk、只训 style 行", st: "dead", stText: "关线",
     key: "参数/FLOPs 增或不增都换不到可测增益（D1 zh −0.1306、G80→160 +21.5% FLOP 无收益）", src: "reference/research/int4-capacity-assessment.md"},
    {line: "谐波 / F0 后处理 / 静音整形", did: "谐波权重与加宽；10 种不训练 F0 变换；裁首尾静音", st: "dead", stText: "关线 ×3",
     key: "谐波 ≤1 dB 无可买头寸；F0 后处理 0 通过（clip3 让 corr 0.81→0.52）；静音整形 −8.7% 时长换 UTMOS −0.0398", src: "reference/research/high-band-deficit.md · reference/research/p2-silence-trim.md"},
    {line: "读数旧判据 R8", did: "用 CER 判读音的老通道", st: "dead", stText: "关线（判据有误）",
     key: "CER 看不见声调 ⇒ 已按声调/词级重开，成果是 B1", src: "reference/research/reading-prize.md"},
    {line: "推理期时长拉伸", did: "在已渲染音频上把三声拉长 ×1.43", st: "dead", stText: "关线",
     key: "ΔUTMOS −0.369（安慰剂 −0.986）⇒ 收益属于「模型重新自洽预测」，不能事后改音频", src: "reference/research/next-lever-survey-2.md"}
  ],

  /* ---------- 负结果（22 条，一条都不删） ---------- */
  dead: [
    {d: "int8 量化 / QAT", r: "Δ UTMOS zh −0.0126，地板 ±0.011；17 种配置最好只值 en +0.021", s: "实测"},
    {d: "int4 量化", r: "zh −0.2467（head 占 ~90%）；4.95 MB 但 ORT 无 int4 Conv", s: "实测"},
    {d: "fp16 / 混精", r: "fp16 无损但 17.70 MB；混精 −0.0115 且 9.431 MB > 9 MB 门（双 FAIL）", s: "实测"},
    {d: "D1 感受野（dilation）", r: "zh −0.1306 [−0.152, −0.109]", s: "实测"},
    {d: "C1 F0 目标（cents）", r: "Δcorr zh −0.0016，移动量是需求的 1/20", s: "实测"},
    {d: "读音通道（R8）", r: "上界 0.15–0.18 pp；「为」一字占 98%，67% 的错音结构上够不着", s: "实测（判据有误）"},
    {d: "对抗延长 3k→6k", r: "延长段 lr 1e-4→0 ⇒ 判据不合法；「加预算无收益」曾被误读成饱和", s: "实测（调度审计）"},
    {d: "峰值 lr 重热 P-R0", r: "峰值 lr 上 700 步 zh +0.0218，400 步内饱和 → 上限 ≈0.02", s: "实测"},
    {d: "相位损失", r: "无法证实也无法证伪 → 降级 UNKNOWN", s: "UNKNOWN"},
    {d: "片段加长", r: "早期结论即判封死，本页无独立读数（未复算）", s: "历史结论"},
    {d: "flat 损失（高带平坦度）", r: "0.3109 / 0.3107 / 0.3107 在 GAN 1k/2k/3k 一个数都没动", s: "实测"},
    {d: "接缝统计正则（旧 P3）", r: "未跑；原判系 R1 半调换读数误植（旧数字已删除，不作依据）", s: "未跑"},
    {d: "只训 style 行换音色", r: "CAM++ 0.7535 vs 硬门 0.90（锚 0.9495，n=200）", s: "实测"},
    {d: "解码器适配学生特征（stage3 / R2）", r: "DTW 1.0748→1.0982、UTMOS(en) 4.1975（门 4.20）、cs CER +1.16 pp；两次独立 REJECT", s: "实测"},
    {d: "P2 静音整形", r: "段落时长 −8.7%，配对 UTMOS −0.0398（511/600 变差）", s: "实测"},
    {d: "判别器改动（E2 相对判别 + R1 正则）", r: "G-C FAIL、G-B 护栏 FAIL → CLOSE；不得再叠判别器改动", s: "实测"},
    {d: "解码器通道加宽 80→160", r: "+21.5% decoder FLOP，无可测增益", s: "实测"},
    {d: "谐波轴 / harm-weight", r: "各自音高后 en +0.002 / zh −0.025 / cs −0.028（≤1 dB）⇒ 关轴", s: "实测"},
    {d: "TiTL「片段级」重渲染口径", r: "20 句自检即否证前提；只保留「整句重渲染再裁」的池子", s: "实测"},
    {d: "F0 轮廓 · 推理期后处理", r: "10 种变换 × 3 桶 × 2 套曲线 0 通过；clip3 让 corr 0.81→0.52", s: "实测"},
    {d: "训练侧加宽 head / trunk", r: "FLOP +11–12%，2 线程余量只剩 ≈11%", s: "实测"},
    {d: "推理期时长拉伸", r: "已渲染音频上拉三声 ×1.43 ⇒ ΔUTMOS −0.369（安慰剂 −0.986）", s: "实测"}
  ],

  /* ---------- 运行时与内存 ---------- */
  memory: {
    steps: [
      {k: "起解释器", v: 16, d: 0, note: "CPython 本身"},
      {k: "import paradee_zh", v: 47, d: 31, note: "numpy + ORT"},
      {k: "建 ORT session", v: 106, d: 59, note: "权重 + ORT arena"},
      {k: "建中文 G2P", v: 712, d: 606, note: "中文 270 + 英文 330"},
      {k: "第一次算音素", v: 759, d: 47, note: "音素化中间量"},
      {k: "第一次合成", v: 854, d: 95, note: "mel/波形缓冲 + arena 增长"},
      {k: "再来一句混读", v: 856, d: 2, note: "已热"}
    ],
    slim: [
      {k: "原版（eager）", mem: 953, ms: 5846, torch: "是"},
      {k: "A 惰性英文前端", mem: 567, ms: 1262, torch: "纯中文否 / 混读是"},
      {k: "A + C1 espeak", mem: 591, ms: 1442, torch: "否"},
      {k: "A + C2 裁剪词表", mem: 372, ms: 732, torch: "纯中文否 / 混读是"},
      {k: "A + C1 + C2", mem: 389, ms: 912, torch: "否"}
    ],
    modelShare: 0.01,
    src: "DEPLOY.md §5 · reference/research/runtime-slimming-acceptance.md §5"
  },

  /* ---------- 运行时缺陷（产品面） ---------- */
  runtime: [
    {k: "首次出声约 6 s", v: "5.2 s 花在中文前端白建 spacy/torch", fix: "A 惰性 en_callable（5 行）→ 6.4 s → 2.4 s", done: true},
    {k: "句间 0.76–0.94 s 死气", v: "占音频 19.8%（教师遗产：头 0.30 s + 尾 0.76 s）", fix: "待拍板：静音整形对质量是负收益，只能按产品口径证明", done: false},
    {k: "URL / emoji / 生僻字直接崩", v: "推理期 OOV 抛 OOVError（不静默丢字）", fix: "前端归一化已覆盖货币/千分位/ISO 日期/区间/时刻；符号类待补", done: false},
    {k: "首包 645 ms", v: "句级流式首包延迟", fix: "已修为 121 ms", done: true}
  ],

  /* ---------- 时间线 ---------- */
  timeline: [
    {d: "11-13", t: "M0 基线", k: "560 句闭环 · G0 ✅", st: "pass"},
    {d: "11-14", t: "v1.0 交付", k: "8.46 MB · G4 6/6 ✅", st: "pass"},
    {d: "11-14 夜", t: "第一夜", k: "量化到地板 · P2 负 · R1/R2 证否", st: "dead"},
    {d: "11-15", t: "运行时修缺陷", k: "小数点句 CER 25.47→3.44% · 首包 645→121 ms", st: "pass"},
    {d: "11-16", t: "v1.1 / v1.1.1", k: "换音色 zf_023 · 读音前端 B1", st: "pass"},
    {d: "11-16 夜", t: "口径审计", k: "声调三口径 · DTW 底噪 · 功效协议", st: "pass"},
    {d: "11-17", t: "v1.2 发布", k: "三声 17.90% → 5.79% · 音质线关闭", st: "pass"},
    {d: "11-17 夜", t: "全局平移与重训方差", k: "UTMOS 不可排序 · d=0.0003", st: "pass"},
    {d: "11-19", t: "运行时瘦身", k: "A 默认开 −356 MB / −4.5 s；C2 待拍板", st: "pass"}
  ],

  /* ---------- 下一步待拍板 ---------- */
  pending: [
    {q: "A（惰性英文前端）是否定为 v1.2.1？", a: "零权重变化、音素逐字相同、验收 6/6 PASS、内存 −356 MB、冷启动 −4.5 s", st: "待拍板"},
    {q: "C2（裁剪多音字词表 411,957 → 22,469 条）是否开？", a: "再省 195 MB、语料内读音逐字相同；代价是语料外新词的多音字可能退化；需随包分发 0.63 MB", st: "待拍板"},
    {q: "C1（espeak 替代 spacy）？", a: "不建议开：它改英文读音（cs 4,000 句里 2,649 句音素不同）", st: "建议否"}
  ],

  /* ---------- 术语 ---------- */
  glossary: [
    ["教师 / Teacher", "Kokoro 系 82M 模型，产出训练目标与上限读数"],
    ["学生 / Student", "本项目的 8M 模型（文本端 + 解码器两半）"],
    ["文本端", "把文字变成逐帧特征（时长 / F0 / 能量）的一半，4.232M 参数"],
    ["解码器（vhead）", "把逐帧特征变成 24 kHz 波形的一半，3.653M 参数"],
    ["热启动", "从教师同 id 权重初始化学生的对应行，再继续训练"],
    ["F0", "基频轨迹 —— 声调就在这条线上（80 fps）"],
    ["梅尔谱 / log-mel", "人耳友好的频谱表示，解码器的输入"],
    ["DTW", "动态时间规整：两条曲线对齐后的平均距离（越高越差）"],
    ["CER", "字符错误率：转写对字正确率（中文逐句算）"],
    ["UTMOS", "无参考自然度打分器（本栈只能当诊断读数）"],
    ["CAM++", "说话人相似度模型（学生 vs 教师，硬门 ≥ 0.90）"],
    ["int8 / int4", "权重定点化位数（本项目只量化权重，Snake 参数保 fp32）"],
    ["RTF", "实时因子：合成耗时 ÷ 音频时长，35× 即比实时快 35 倍"],
    ["三声 / 声调", "普通话第三声；本项目最大的单点缺陷"],
    ["起音帧加权", "给每个音节开头 25 ms 的 F0 帧加训练权重"],
    ["全局平移", "UTMOS 臂间差主要是分布整体挪动，不是机制差异"],
    ["地板 / 噪声底", "测量本身的分辨率下限：小于它就分不出来"],
    ["MDE", "最小可检测效应：当前样本量下能稳定检出的最小差异"]
  ]
};
