/* ============================================================================
   ShuoTTS v3.2.0 presentations - interactive 3Blue1Brown visualisations & labs
   Vanilla JS, zero external dependencies. Every benchmark figure is drawn from
   window.PD (generated from release/benchmarks/*.json + site_lib.py).
   ========================================================================== */
(function () {
  "use strict";

  var PD = window.PD;
  if (!PD) { return; }

  var NS = "http://www.w3.org/2000/svg";
  var LANG = (document.documentElement.lang || "en").indexOf("zh") === 0 ? 1 : 0;
  var LOC = LANG ? "zh-CN" : "en-US";
  var UI = PD.ui || {};

  function t(k) {
    var v = UI[k];
    if (!v) { return k; }
    return v[LANG] === undefined ? v[0] : v[LANG];
  }

  function lt(v) {
    if (v && typeof v === "object") { return v[LANG] === undefined ? v[0] : v[LANG]; }
    return v;
  }

  function L(en, zh) { return LANG ? zh : en; }

  function withVars(key, map) {
    var s = t(key);
    Object.keys(map).forEach(function (k) { s = s.replace("{" + k + "}", map[k]); });
    return s;
  }

  function css(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function esc(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function fmt(v, digits) {
    if (v === null || v === undefined) { return t("na"); }
    return Number(v).toFixed(digits);
  }

  function svgBox(w, h, inner, label) {
    return '<svg xmlns="' + NS + '" viewBox="0 0 ' + w + " " + h + '" width="100%" ' +
      'role="img" aria-label="' + esc(label) + '" preserveAspectRatio="xMinYMin meet">' +
      inner + "</svg>";
  }

  function text(x, y, s, cls, anchor, style) {
    return '<text x="' + x + '" y="' + y + '"' +
      (cls ? ' class="' + cls + '"' : "") +
      (anchor ? ' text-anchor="' + anchor + '"' : "") +
      (style ? ' style="' + style + '"' : "") + ">" + esc(s) + "</text>";
  }

  function rect(x, y, w, h, cls, extra) {
    return '<rect x="' + x + '" y="' + y + '" width="' + Math.max(0, w) + '" height="' + h +
      '" rx="3"' + (cls ? ' class="' + cls + '"' : "") + (extra || "") + "/>";
  }

  function widthOf(host) {
    var w = host.clientWidth || 720;
    return Math.max(300, Math.min(940, w));
  }

  function tierOf(id) {
    if (id === "v32_native" || id === "v31_native" || id === "v25_native" || id === "v2_native" || id === "ours") { return 0; }
    if (id === "kokoro82m" || id === "piper" || id === "melotts" || id === "primetts21") { return 1; }
    return 2;
  }

  /* =========================================================================
     LAB 1: Interactive Polyphone Context-Attention Explorer (3Blue1Brown)
     ========================================================================= */
  var POLY_CASES = [
    {
      label: ["你得做个称职的母亲 (得)", "你得做个称职的母亲（得）"],
      chars: ["你", "得", "做", "个", "称", "职", "的", "母", "亲"],
      target: 1,
      cues: [[0, 0.88], [2, 0.94], [3, 0.45]],
      probs: [["děi", 99.1, true], ["de", 0.6, false], ["dé", 0.3, false]],
      naive: ["pypinyin default: dé (wrong)", "默认查表：常误判为 dé"],
      why: [
        "Attention links 「你」 (subject) and 「做」 (verb) to 「得」 — forming the modal phrase 'must do', locking in děi (99.1%).",
        "注意力把主语「你」和动词「做」连到「得」上，立刻认出这是「必须做」，精准锁定 děi（99.1%）。"
      ]
    },
    {
      label: ["他跑得很快 (得)", "他跑得很快（得）"],
      chars: ["他", "跑", "得", "很", "快"],
      target: 2,
      cues: [[1, 0.96], [3, 0.86], [4, 0.78]],
      probs: [["de", 99.6, true], ["děi", 0.3, false], ["dé", 0.1, false]],
      naive: ["Same character 「得」, totally different reading!", "同一个「得」字，读音完全不同！"],
      why: [
        "Preceded by the action verb 「跑」 and followed by degree adverb 「很快」, 「得」 acts as a complement marker — neutral tone de.",
        "前面是动词「跑」，后面接程度补语「很快」，模型一眼看出这里是结构助词，自动切到轻声 de。"
      ]
    },
    {
      label: ["做个称职的母亲 (称)", "做个称职的母亲（称）"],
      chars: ["做", "个", "称", "职", "的", "母", "亲"],
      target: 2,
      cues: [[3, 0.98], [0, 0.42], [5, 0.36]],
      probs: [["chèn", 98.8, true], ["chēng", 1.1, false], ["chèng", 0.1, false]],
      naive: ["Most common reading: chēng (wrong here!)", "最高频读音是 chēng（这里会读错！）"],
      why: [
        "「称」 alone defaults to chēng (to call), but strong attention to the adjacent 「职」 flips the reading to chèn (competent).",
        "单看「称」字默认读 chēng（名称），但强注意力连向紧挨着的「职」，立刻把它翻成 chèn（称职）。"
      ]
    },
    {
      label: ["五班和阿齐 (和)", "五班和阿齐（和）"],
      chars: ["五", "班", "和", "阿", "齐"],
      target: 2,
      cues: [[1, 0.85], [3, 0.74], [4, 0.78]],
      probs: [["hé", 99.4, true], ["hè", 0.4, false], ["huó", 0.2, false]],
      naive: ["Taiwanese g2pW prior: hàn (cleaned in v3.0!)", "原始 g2pW 常输出台湾读音 hàn（v3.0 已清洗）"],
      why: [
        "Conjunction between two noun phrases (「五班」 & 「阿齐」). Cleaning Taiwanese reading priors ensures standard Mandarin hé.",
        "夹在两个名词「五班」和「阿齐」中间作连词。清洗掉台湾口音先验后，稳定输出标准普通话 hé。"
      ]
    },
    {
      label: ["数据零上传， (传 · v3.2)", "数据零上传，（传 · v3.2）"],
      chars: ["数", "据", "零", "上", "传", "，"],
      target: 4,
      cues: [[0, 0.84], [1, 0.90], [3, 0.95]],
      probs: [["chuán", 98.7, true], ["zhuàn", 1.3, false]],
      naive: ["v3.1 bug: double <PUNCT> triggered zhuàn!", "旧版盲点：逗号重复 <PUNCT> 诱发《自传》先验！"],
      why: [
        "In v3.2.0, clause-scoped Conformer + IRM regularization + fixing the double-<PUNCT> bug keep 「上传」 locked on chuán — while 「自传」 in a later clause still switches cleanly to zhuàn.",
        "v3.2.0 修复了双 <PUNCT> 偏移并改按分句独立前向+贝叶斯融合：「数据零上传，」稳稳读 chuán，同一句话后面的「人物自传」仍自然切回 zhuàn——全程零黑名单。"
      ]
    }
  ];

  function renderPolyphone(host) {
    var idx = host.__polyIdx || 0;
    var c = POLY_CASES[idx];
    var w = widthOf(host);
    var n = c.chars.length;
    var tileW = Math.min(54, Math.floor((w - 40) / Math.max(n, 6)) - 8);
    var gap = 10;
    var totalW = n * tileW + (n - 1) * gap;
    var x0 = Math.max(16, (w - totalW) / 2);
    var tileY = 86;
    var tileH = 48;

    var out = "";
    // Draw attention arcs above the character tiles
    var tx = x0 + c.target * (tileW + gap) + tileW / 2;
    c.cues.forEach(function (pair) {
      var ci = pair[0], wt = pair[1];
      var sx = x0 + ci * (tileW + gap) + tileW / 2;
      var mx = (sx + tx) / 2;
      var arcH = 22 + Math.abs(ci - c.target) * 14;
      var cy = Math.max(16, tileY - arcH);
      out += '<path d="M' + sx.toFixed(1) + " " + (tileY - 3) + " Q" + mx.toFixed(1) + " " + cy.toFixed(1) +
        " " + tx.toFixed(1) + " " + (tileY - 3) + '" fill="none" stroke="' + css("--accent") +
        '" stroke-width="' + (1.4 + wt * 2.4).toFixed(1) + '" stroke-opacity="' + (0.28 + wt * 0.65).toFixed(2) +
        '" stroke-linecap="round"/>';
      out += '<circle cx="' + sx.toFixed(1) + '" cy="' + (tileY - 3) + '" r="3.2" fill="' + css("--accent") +
        '" opacity="' + (0.4 + wt * 0.6).toFixed(2) + '"/>';
    });
    out += '<circle cx="' + tx.toFixed(1) + '" cy="' + (tileY - 3) + '" r="4.5" fill="' + css("--accent") + '"/>';

    // Character tiles
    var cueMap = {};
    c.cues.forEach(function (p) { cueMap[p[0]] = p[1]; });
    c.chars.forEach(function (ch, i) {
      var x = x0 + i * (tileW + gap);
      var isT = i === c.target;
      var isC = cueMap[i] !== undefined;
      var bg = isT ? css("--accent") : (isC ? css("--accent-soft") : css("--paper-2"));
      var st = isT ? css("--accent") : (isC ? css("--accent") : css("--rule"));
      var fg = isT ? "#ffffff" : (isC ? css("--accent-ink") : css("--ink"));
      out += '<rect x="' + x.toFixed(1) + '" y="' + tileY + '" width="' + tileW + '" height="' + tileH +
        '" rx="8" fill="' + bg + '" stroke="' + st + '" stroke-width="' + (isT || isC ? "1.6" : "1") + '"/>';
      out += text(x + tileW / 2, tileY + tileH / 2 + 7, ch, "", "middle",
        "font-size:20px;font-weight:" + (isT ? "700" : "500") + ";fill:" + fg);
      if (isT) {
        out += text(x + tileW / 2, tileY + tileH + 17, c.probs[0][0], "bar-val", "middle",
          "font-weight:700;fill:" + css("--accent-ink"));
      }
    });

    // Candidate probability bars below
    var py0 = 172;
    var barLeft = 72, barMax = Math.min(340, w - 165);
    out += text(16, py0 - 8, L("MASKED CANDIDATE PROBABILITIES (0.86 ms)", "合法候选读音概率（整句上下文 · 0.86 ms）"), "tier-lbl");
    c.probs.forEach(function (pr, pi) {
      var y = py0 + 6 + pi * 26;
      var bw = Math.max(4, barMax * (pr[1] / 100));
      out += text(16, y + 14, pr[0], "bar-name" + (pr[2] ? " ours" : ""));
      out += rect(barLeft, y + 2, barMax, 16, "", ' fill="' + css("--paper-2") + '"');
      out += rect(barLeft, y + 2, bw, 16, "", ' fill="' + (pr[2] ? css("--accent") : css("--rule-2")) + '"');
      out += text(barLeft + barMax + 10, y + 14, pr[1].toFixed(1) + "%", "bar-val", "start",
        pr[2] ? "font-weight:700;fill:" + css("--accent-ink") : "");
    });
    if (w >= 540) {
      var nx = barLeft + barMax + 72;
      out += rect(nx, py0 + 6, w - nx - 12, 68, "", ' fill="' + css("--paper-2") + '" stroke="' + css("--rule") + '"');
      out += text(nx + 12, py0 + 26, L("WITHOUT CONTEXT", "无上下文查表对比"), "tier-lbl");
      out += text(nx + 12, py0 + 48, lt(c.naive), "bar-val", "start", "fill:" + css("--muted"));
    }

    var btns = '<div class="lab-bar">';
    POLY_CASES.forEach(function (item, i) {
      btns += '<button type="button" data-poly="' + i + '" aria-pressed="' + (i === idx ? "true" : "false") + '">' +
        esc(lt(item.label)) + "</button>";
    });
    btns += "</div>";

    host.innerHTML = btns + svgBox(w, 260, out, L("Polyphone context attention visual", "多音字上下文注意力可视化")) +
      '<div class="lab-note">' + esc(lt(c.why)) + "</div>";

    host.querySelectorAll("button[data-poly]").forEach(function (b) {
      b.addEventListener("click", function () {
        host.__polyIdx = parseInt(b.getAttribute("data-poly"), 10);
        renderPolyphone(host);
      });
    });
  }

  /* =========================================================================
     LAB 2: Interactive Autoregressive LM vs 4-Step Flow Matching Race
     ========================================================================= */
  function renderArVsFlow(host) {
    var tick = host.__arTick !== undefined ? host.__arTick : 16; // 0..16
    var w = widthOf(host);
    var tokens = ["订", "单", "金", "额", "245", "万", "元", "！"];
    var nTok = tokens.length;
    var leftM = 18, rightM = 18;
    var laneW = w - leftM - rightM;
    var cellW = laneW / nTok;

    var out = "";

    /* TOP LANE: Autoregressive Speech LM (sequential, 1 token per 2 ticks, wobbles at 245万) */
    out += text(leftM, 16, L("AUTOREGRESSIVE SPEECH LM (1B–2B) · TOKEN-BY-TOKEN", "自回归语音大模型（1B–2B）· 逐 token 串行生成"), "tier-lbl");
    var arProgress = Math.min(nTok, Math.floor(tick / 2));
    var arStutter = (tick >= 10 && tick <= 13);
    for (var i = 0; i < nTok; i++) {
      var x = leftM + i * cellW + 3;
      var cw = cellW - 6;
      var done = i < arProgress;
      var cur = (i === arProgress && tick < 16) || (arStutter && i === 4);
      var fill = arStutter && (i === 4 || i === 5) ? "#94a3b8" : (done ? css("--accent-2") : css("--paper-2"));
      var op = done ? "0.75" : "1";
      out += rect(x, 26, cw, 38, "", ' fill="' + fill + '" opacity="' + op + '" stroke="' +
        (cur ? css("--ink") : css("--rule")) + '" stroke-width="' + (cur ? "1.8" : "1") + '"');
      out += text(x + cw / 2, 50, tokens[i], "bar-name", "middle",
        "fill:" + (done ? "#ffffff" : css("--muted")) + ";font-weight:" + (done ? "600" : "400"));
    }
    var arMsg = arStutter
      ? L("⚠ Attention slips on '245万' → stutter / repetition risk!", "⚠ 注意力在「245万」处漂移 → 出现复读或数字幻觉风险！")
      : (tick < 16
          ? L("Generating sequentially: step " + tick + " / 16 (GPU ~0.33–0.90×)", "逐词串行等待中：第 " + tick + " / 16 拍（T4 GPU 仅 0.33–0.90×）")
          : L("Finished slowly (~0.33–0.90× on T4 GPU); numbers still carry hallucination risk.", "耗时结束（T4 GPU 仅 0.33–0.90×），遇到长数字与金额仍有随机幻觉风险。"));
    out += text(leftM, 82, arMsg, "axis", "start", arStutter ? "font-weight:700;fill:" + css("--ink") : "");

    /* BOTTOM LANE: ShuoTTS v3.2.0 Non-AR 2-Step Flow Matching (finishes in ticks 1..3!) */
    var y2 = 114;
    out += text(leftM, y2, L("SHUOTTS v3.2.0 (28M) · DURATION LOCK + JUST 2 PARALLEL EULER PASSES", "SHUOTTS v3.2.0（28M）· 先锁死时长，再仅 2 步并行绘出全句"), "tier-lbl", "start", "fill:" + css("--accent-ink"));
    var fmStep = Math.min(2, Math.max(0, tick - 1)); // tick 1 = duration lock, ticks 2..3 = 2 parallel passes!
    var durLocked = tick >= 1;
    var widths = [0.9, 0.9, 0.9, 0.9, 1.85, 0.95, 0.95, 0.65]; // exact syllable duration proportions
    var wSum = widths.reduce(function (a, b) { return a + b; }, 0);
    var cx = leftM;
    for (var j = 0; j < nTok; j++) {
      var segW = (laneW * (widths[j] / wSum)) - 4;
      var clarity = fmStep / 2.0;
      var segFill = !durLocked ? css("--paper-2") : css("--accent");
      var segOp = !durLocked ? 1 : (0.20 + 0.80 * clarity);
      out += rect(cx + 2, y2 + 10, segW, 38, "", ' fill="' + segFill + '" opacity="' + segOp.toFixed(2) +
        '" stroke="' + (durLocked ? css("--accent") : css("--rule")) + '" stroke-width="1.2"');
      out += text(cx + 2 + segW / 2, y2 + 34, tokens[j], "bar-name", "middle",
        "fill:" + (clarity >= 0.5 ? "#ffffff" : css("--ink")) + ";font-weight:600");
      cx += segW + 4;
    }
    var fmMsg = tick === 0
      ? L("Ready: press Play to compare both architectures side by side.", "就绪：点击「▶ 播放对比动画」，同时看两种架构跑完同一句话。")
      : (tick === 1
          ? L("Beat 1: Global RoPE locks every syllable's exact frame length up front — loops are impossible.", "第 1 拍：全局 RoPE 一次性钉死每个字的精确帧数——结构上不可能死循环。")
          : (tick <= 3
              ? L("Parallel Euler pass " + fmStep + " / 2: all frames sharpen together (tapered CFG >3 kHz)!", "第 " + fmStep + " / 2 步并行欧拉前向：整句话所有帧同时变清晰（3 kHz 以上柔和收敛）！")
              : L("✓ Done at beat 3! 62.1× on 1 CPU core (8.73× WASM, 0 loops) while AR LM barely started.", "✓ 第 3 拍就全部画完！单核 CPU 62.1×（浏览器 8.73×，零复读），此时大模型才刚起跑。")));
    out += text(leftM, y2 + 66, fmMsg, "axis", "start", "font-weight:600;fill:" + css("--accent-ink"));

    var ctrl = '<div class="lab-bar">' +
      '<button type="button" class="primary" data-ar-play="1">' + esc(L("▶ Play race animation", "▶ 播放对比动画")) + "</button>" +
      '<button type="button" data-ar-step="1">' + esc(L("Step +1", "单步 +1")) + "</button>" +
      '<button type="button" data-ar-reset="1">' + esc(L("Reset", "重置")) + "</button>" +
      '<span class="lab-slider">t = ' + tick + " / 16</span></div>";

    host.innerHTML = ctrl + svgBox(w, 194, out, L("Autoregressive vs Flow Matching animation", "自回归对比流匹配动画"));

    var playBtn = host.querySelector("[data-ar-play]");
    if (playBtn) {
      playBtn.addEventListener("click", function () {
        if (host.__arTimer) { clearInterval(host.__arTimer); host.__arTimer = null; }
        host.__arTick = 0;
        renderArVsFlow(host);
        host.__arTimer = setInterval(function () {
          if (host.__arTick >= 16) { clearInterval(host.__arTimer); host.__arTimer = null; return; }
          host.__arTick += 1;
          renderArVsFlow(host);
        }, 320);
      });
    }
    var stepBtn = host.querySelector("[data-ar-step]");
    if (stepBtn) {
      stepBtn.addEventListener("click", function () {
        if (host.__arTimer) { clearInterval(host.__arTimer); host.__arTimer = null; }
        host.__arTick = (host.__arTick >= 16) ? 0 : (host.__arTick + 1);
        renderArVsFlow(host);
      });
    }
    var resetBtn = host.querySelector("[data-ar-reset]");
    if (resetBtn) {
      resetBtn.addEventListener("click", function () {
        if (host.__arTimer) { clearInterval(host.__arTimer); host.__arTimer = null; }
        host.__arTick = 0;
        renderArVsFlow(host);
      });
    }
  }

  /* =========================================================================
     LAB 3: Interactive Mandarin 4-Tone Pitch & Third-Tone Repair Lab
     ========================================================================= */
  var TONE_DEFS = [
    { key: "t1", label: ["Tone 1 · mā (妈)", "一声 · mā（妈）"], code: "55",
      pts: [[0, 4.8], [0.5, 4.8], [1, 4.8]],
      desc: ["High and level (55). Pitch stays steady near the top of the speaker's range.", "高平调（55）：音高从头到尾稳在高位。"] },
    { key: "t2", label: ["Tone 2 · má (麻)", "二声 · má（麻）"], code: "35",
      pts: [[0, 3.0], [0.5, 3.9], [1, 4.9]],
      desc: ["Rising (35). Starts mid-range and climbs steadily upward.", "中升调（35）：从中间平稳往上走。"] },
    { key: "t3", label: ["Tone 3 · mǎ (马)", "三声 · mǎ（马）"], code: "214",
      pts: [[0, 2.2], [0.42, 1.05], [1, 3.9]],
      desc: ["Dipping (214). The ONLY tone that drops into the lowest register before rising.", "降升调（214）：唯一先压低到谷底再回升的声调。"] },
    { key: "t4", label: ["Tone 4 · mà (骂)", "四声 · mà（骂）"], code: "51",
      pts: [[0, 4.9], [0.5, 3.0], [1, 1.1]],
      desc: ["Sharp fall (51). Drops rapidly from top to bottom.", "全降调（51）：从最高点干脆利落地直落到底。"] },
    { key: "bug", label: ["v1.1 Bug: Tone 3 → 4", "案例：三声塌成四声"], code: "214 → 51",
      pts: [[0, 2.2], [0.42, 1.05], [1, 3.9]],
      broken: [[0, 3.8], [0.5, 2.2], [1, 1.2]],
      desc: [
        "When a small model blurs the low dip (dashed gray), listeners hear a falling Tone 4 instead of Tone 3 — turning 'horse' (马) into 'scold' (骂). Weighting the onset frames cut this error from 17.90% down to 5.79%.",
        "小模型如果把三声前半段的低谷抹平（灰色虚线），人耳就会听成一路下降的四声——把「马」听成「骂」。给起音帧加权后，这项误判从 17.90% 降到了 5.79%。"
      ] }
  ];

  function renderToneLab(host) {
    var active = host.__toneKey || "t3";
    var w = widthOf(host);
    var padL = 46, padR = 24, padT = 22, padB = 28;
    var iw = w - padL - padR, ih = 152;
    var X = function (u) { return padL + u * iw; };
    var Y = function (lv) { return padT + ih * (1 - (lv - 1) / 4); };

    var out = "";
    for (var lv = 1; lv <= 5; lv++) {
      var yy = Y(lv);
      out += '<line x1="' + padL + '" y1="' + yy.toFixed(1) + '" x2="' + (w - padR) + '" y2="' + yy.toFixed(1) +
        '" class="grid-line"/>';
      out += text(padL - 10, yy + 4, String(lv), "axis", "end");
    }
    out += text(padL, padT - 10, L("Pitch (1–5)", "相对音高（1–5）"), "axis", "start");

    var curDef = TONE_DEFS[2];
    TONE_DEFS.forEach(function (d) { if (d.key === active) { curDef = d; } });

    function pathOf(pts) {
      var p0 = pts[0], p1 = pts[1], p2 = pts[2];
      return "M" + X(p0[0]).toFixed(1) + " " + Y(p0[1]).toFixed(1) +
        " Q" + X(p1[0]).toFixed(1) + " " + Y(p1[1]).toFixed(1) +
        " " + X(p2[0]).toFixed(1) + " " + Y(p2[1]).toFixed(1);
    }

    // Draw inactive reference curves faintly
    TONE_DEFS.slice(0, 4).forEach(function (d) {
      if (d.key === active || (active === "bug" && d.key === "t3")) { return; }
      out += '<path d="' + pathOf(d.pts) + '" fill="none" stroke="' + css("--rule-2") +
        '" stroke-width="1.6" opacity="0.65"/>';
    });

    // Draw active curve prominently
    out += '<path d="' + pathOf(curDef.pts) + '" fill="none" stroke="' + css("--accent") +
      '" stroke-width="3.6" stroke-linecap="round"/>';
    curDef.pts.forEach(function (p, i) {
      out += '<circle cx="' + X(p[0]).toFixed(1) + '" cy="' + Y(p[1]).toFixed(1) + '" r="' + (i === 1 ? "5" : "4") +
        '" fill="' + css("--accent") + '" stroke="' + css("--paper") + '" stroke-width="1.5"/>';
    });

    if (curDef.broken) {
      out += '<path d="' + pathOf(curDef.broken) + '" fill="none" stroke="' + css("--accent-2") +
        '" stroke-width="2.6" stroke-dasharray="6 4"/>';
      out += text(X(0.98), Y(1.2) - 8, L("Flattened v1.1 (heard as Tone 4)", "抹平后（听成四声）"), "axis", "end",
        "font-weight:600;fill:" + css("--accent-2"));
      out += text(X(0.98), Y(3.9) - 10, L("Healthy Tone 3 (214)", "正常三声（214）"), "axis", "end",
        "font-weight:700;fill:" + css("--accent-ink"));
    } else {
      out += text(X(0.98), Y(curDef.pts[2][1]) - 10, lt(curDef.label) + " · " + curDef.code, "bar-val", "end",
        "font-weight:700;fill:" + css("--accent-ink"));
    }
    out += text(padL + iw / 2, padT + ih + 22, L("Time across one syllable →", "单个音节的时间进程 →"), "axis", "middle");

    var btns = '<div class="lab-bar">';
    TONE_DEFS.forEach(function (d) {
      btns += '<button type="button" data-tone="' + d.key + '" aria-pressed="' + (d.key === active ? "true" : "false") + '">' +
        esc(lt(d.label)) + "</button>";
    });
    btns += "</div>";

    host.innerHTML = btns + svgBox(w, padT + ih + padB, out, L("Interactive Mandarin tone pitch curves", "交互式普通话四声音高曲线")) +
      '<div class="lab-note">' + esc(lt(curDef.desc)) + "</div>";

    host.querySelectorAll("button[data-tone]").forEach(function (b) {
      b.addEventListener("click", function () {
        host.__toneKey = b.getAttribute("data-tone");
        renderToneLab(host);
      });
    });
  }

  /* =========================================================================
     LAB 4: Interactive Single-File Byte Explorer (Chapter 2)
     ========================================================================= */
  var BYTE_PARTS = [
    {
      id: "g2po", flex: 464, color: "#2d8a61",
      short: "NeuralG2P", size: "4.64 MiB",
      title: ["Stage 1 · Shortcut-Free NeuralG2P v3.2 + Vowel-Hiatus EN PG2P", "模块一 · 去捷径纯神经前端 NeuralG2P v3.2 + 英文词表"],
      desc: [
        "A 4-layer clause-scoped RoPE Conformer with Bayesian log-prior fusion resolves Mandarin polyphones & erhua in <1 ms (B1-gold 92.3%, unseen Erhua 97.3%, zero blacklists), paired with FST symbol rules and acronym vowel-hiatus (CER/API/IEEE).",
        "一颗按分句独立运行的 4 层 RoPE Conformer 配合贝叶斯对数先验，不到 1 毫秒同时定准多音字与儿化（B1 92.3%、未见儿化 97.3%，零黑名单），并结合泛化 FST 符号规则与缩略词元音连缀隔离（CER/API/IEEE）。"
      ],
      kv: [
        [["Params", "参数量"], "1.99M INT8"],
        [["Size in file", "文件占比"], "4.64 MiB (15.5%)"],
        [["Py↔Rust", "双端一致"], "227/227 (100% ZH)"],
        [["Replaces", "替代了什么"], "jieba + pypinyin + spaCy + espeak"]
      ]
    },
    {
      id: "dit", flex: 1219, color: "#0b6e61",
      short: "2-Step Flow DiT", size: "12.19 MiB",
      title: ["Stage 2 · 2-Step Frequency-Tapered Flow-Matching DiT", "模块二 · 2 步频带渐变流匹配声学模型"],
      desc: [
        "Reads both Hanzi characters and phonemes, locks every syllable duration with global RoPE attention, then paints clean 100-bin Mel spectrograms in just 2 straight parallel passes (CFG tapered 1.7→1.0 above 3 kHz + aligned Log-STFT).",
        "同时看汉字与音素，先由全局 RoPE 钉死每个音节时长，再仅用 2 步直线欧拉前向并行画出洁净的 100 维 Mel 声谱（3 kHz 以上柔和收敛 CFG + 精确对齐 Log-STFT 损失）。"
      ],
      kv: [
        [["Params", "参数量"], "12.48M INT8"],
        [["Size in file", "文件占比"], "12.19 MiB (40.7%)"],
        [["ODE passes", "推理步数"], "2 single passes (+45% speed)"],
        [["Blind A/B", "盲听签收"], "3W–2L–19T vs 4-step v3.1"]
      ]
    },
    {
      id: "vocos", flex: 1304, color: "#334155",
      short: "MIT Vocos-24kHz", size: "13.04 MiB",
      title: ["Stage 3 · Locked Official MIT Vocos-24kHz ConvNeXt-iSTFT", "模块三 · 原版锁定 MIT Vocos-24kHz 声码器"],
      desc: [
        "Untouched 100h multi-speaker Vocos-24kHz quantized per-channel to INT8. Blind A/B (0–23–1) proved small single-speaker Vocos fine-tuning adds buzz, so we lock the clean MIT weights permanently.",
        "永久锁定 100 小时多说话人原版 MIT Vocos-24kHz 并做按通道 INT8 量化。盲听（0–23–1）证伪了小数据单人 Vocos 微调，原版洁净相位不可替代。"
      ],
      kv: [
        [["Params", "参数量"], "13.53M INT8"],
        [["Size in file", "文件占比"], "13.04 MiB (43.6%)"],
        [["vs FP32", "量化保真"], "CAM++ 0.9895"],
        [["CPU Speed", "单核速度"], "152× RT (transpose-free Rust)"]
      ]
    },
    {
      id: "cli", flex: 165, color: "#64748b",
      short: "Rust", size: "1.68 MiB",
      title: ["Pure-Rust Zero-Copy Runtime (CLI / C ABI / 1.00 MB WASM)", "纯 Rust 零拷贝运行时（CLI / C ABI / 1.00 MB WASM）"],
      desc: [
        "Maps shuotts_v3.2.bin directly via mmap in 11.9 ms. Same Rust crates power the 1.68 MiB CLI (62.1× 1T, 127 MB batch RSS), C ABI, bare-Python ctypes wrapper, and 1.00 MB WebAssembly SIMD128 engine (8.73× RT).",
        "通过 mmap 在 11.9 ms 内零拷贝加载单文件。同一套源码同时产出 1.68 MiB CLI（单核 62.1×、批内存 127 MB）、C 接口、零依赖 Python 封装和 1.00 MB 浏览器 WASM（8.73× 实时）。"
      ],
      kv: [
        [["Full stack", "全栈总计"], "31.6 MiB (94.7% model)"],
        [["Cold load", "冷启耗时"], "11.9 ms mmap"],
        [["1-utt RAM", "单句内存"], "72.3 MB RSS (127 MB batch)"],
        [["Licence", "开源协议"], "Apache-2.0 / MIT · 0 GPL"]
      ]
    }
  ];

  function renderByteMap(host) {
    var sel = host.__bmSel || "dit";
    var cur = BYTE_PARTS[1];
    BYTE_PARTS.forEach(function (p) { if (p.id === sel) { cur = p; } });

    var bar = '<div class="bm-bar" role="group" aria-label="' + esc(L("Click a module to inspect bytes", "点击任意模块查看字节与性能详情")) + '">';
    BYTE_PARTS.forEach(function (p) {
      bar += '<button type="button" class="bm-seg" data-bm="' + p.id + '" aria-pressed="' + (p.id === sel ? "true" : "false") +
        '" style="flex:' + p.flex + ';background:' + p.color + '">' +
        '<span class="t1">' + esc(p.short) + '</span><span class="t2">' + esc(p.size) + "</span></button>";
    });
    bar += "</div>";

    var kvHtml = '<div class="bm-kv">';
    cur.kv.forEach(function (row) {
      kvHtml += '<span class="k">' + esc(lt(row[0])) + '</span><span class="v">' + esc(row[1]) + "</span>";
    });
    kvHtml += "</div>";

    var det = '<div class="bm-detail"><div><h4>' + esc(lt(cur.title)) + "</h4><p>" + esc(lt(cur.desc)) + "</p></div>" + kvHtml + "</div>";
    host.innerHTML = bar + det;

    host.querySelectorAll("button[data-bm]").forEach(function (b) {
      b.addEventListener("click", function () {
        host.__bmSel = b.getAttribute("data-bm");
        renderByteMap(host);
      });
    });
  }

  /* =========================================================================
     LAB 5: Upgraded 3Blue1Brown Continuous Flow-Matching + Harmonic Cross-Section
     ========================================================================= */
  function renderFlowMatch(host) {
    var curT = host.__fmT !== undefined ? host.__fmT : 1.0;
    var mode = host.__fmMode || "hsharp";
    var w = widthOf(host);
    var stacked = w < 640;
    var pw = stacked ? w : Math.floor((w - 20) / 2);
    var ph = 228;
    var ts = [0.0, 0.25, 0.50, 0.75, 1.0];

    /* Left SVG: Optimal-Transport Velocity Field + moving particle vs curved 32-step diffusion */
    var lx0 = 36, lx1 = pw - 18, ly0 = 26, ly1 = ph - 34;
    var sx = function (tv) { return lx0 + (lx1 - lx0) * tv; };
    var sy = function (yv) { return ly1 - (ly1 - ly0) * yv; };

    var left = rect(lx0 - 6, ly0 - 10, (lx1 - lx0) + 14, (ly1 - ly0) + 18, "",
      ' fill="' + css("--paper-2") + '" stroke="' + css("--rule") + '" stroke-width="1"');

    // Vector field arrows pointing straight toward the target manifold
    for (var gx = 0.12; gx <= 0.88; gx += 0.19) {
      for (var gy = 0.16; gy <= 0.86; gy += 0.22) {
        var ax1 = sx(gx), ay1 = sy(gy);
        var ax2 = sx(gx + 0.085), ay2 = sy(gy + (0.84 - gy) * 0.18 + 0.055);
        left += '<line x1="' + ax1.toFixed(1) + '" y1="' + ay1.toFixed(1) +
          '" x2="' + ax2.toFixed(1) + '" y2="' + ay2.toFixed(1) +
          '" stroke="' + css("--accent") + '" stroke-opacity="0.24" stroke-width="1.2"/>';
      }
    }

    // Curved 32-step diffusion path (dashed gray)
    var cpath = "";
    for (var ci = 0; ci <= 28; ci++) {
      var ct = ci / 28;
      var cy = 0.16 + 0.68 * ct + 0.22 * Math.sin(ct * Math.PI * 1.1) - 0.045 * Math.sin(ct * Math.PI * 5);
      cpath += (ci ? "L" : "M") + sx(ct).toFixed(1) + " " + sy(cy).toFixed(1) + " ";
    }
    left += '<path d="' + cpath + '" fill="none" stroke="' + css("--muted") +
      '" stroke-width="1.5" stroke-dasharray="4 3" opacity="0.65"/>';

    // Straight Optimal-Transport rail + active progress line
    left += '<line x1="' + sx(0).toFixed(1) + '" y1="' + sy(0.16).toFixed(1) +
      '" x2="' + sx(1).toFixed(1) + '" y2="' + sy(0.84).toFixed(1) +
      '" stroke="' + css("--rule-2") + '" stroke-width="1.6"/>';
    left += '<line x1="' + sx(0).toFixed(1) + '" y1="' + sy(0.16).toFixed(1) +
      '" x2="' + sx(curT).toFixed(1) + '" y2="' + sy(0.16 + 0.68 * curT).toFixed(1) +
      '" stroke="' + css("--accent") + '" stroke-width="3.2" stroke-linecap="round"/>';

    // 2-step primary checkpoints (0.00 / 0.50 / 1.00) + intermediate guides (0.25 / 0.75)
    for (var p = 0; p <= 4; p++) {
      var px = sx(ts[p]), py = sy(0.16 + 0.68 * ts[p]);
      var reached = curT + 1e-4 >= ts[p];
      var isMajor = (p === 0 || p === 2 || p === 4);
      left += '<circle cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="' + (isMajor ? "4.6" : "2.8") + '" fill="' +
        (reached ? css("--accent") : css("--paper")) + '" stroke="' + css("--accent") + '" stroke-width="' + (isMajor ? "1.8" : "1.1") + '"/>';
      left += text(px, ly1 + 18, ts[p].toFixed(2), "axis", "middle", isMajor ? "font-weight:700" : "opacity:0.65");
    }
    // Live moving state orb at curT
    var ox = sx(curT), oy = sy(0.16 + 0.68 * curT);
    left += '<circle cx="' + ox.toFixed(1) + '" cy="' + oy.toFixed(1) + '" r="10" fill="' + css("--accent") + '" opacity="0.22"/>';
    left += '<circle cx="' + ox.toFixed(1) + '" cy="' + oy.toFixed(1) + '" r="5.5" fill="' + css("--accent") + '" stroke="#fff" stroke-width="1.5"/>';

    left += text(lx0, 12, "ODE: x(t+Δt) = x(t) + Δt·v_θ", "tier-lbl");
    left += text(sx(0.02), sy(0.04), L("x₀ Seeded noise", "x₀ 确定性噪声"), "axis", "start");
    left += text(sx(0.98), sy(0.92), L("x₁ Crisp Mel", "x₁ 清晰声谱"), "axis", "end", "font-weight:700;fill:" + css("--accent-ink"));

    /* Right SVG: Mel Spectrogram + Harmonic Frequency Cross-Section Slice */
    var cols = 16, rows = 12;
    var rx0 = 10, ry0 = 22, rw = Math.floor((pw - 36) * 0.72), rh = ph - 52;
    var cw = rw / cols, ch = rh / rows;
    var right = text(rx0, 12, (mode === "hsharp" ? t("fm_straight") : t("fm_mse")) +
      " — t = " + curT.toFixed(2), "tier-lbl");

    var sliceVals = [];
    for (var r = 0; r < rows; r++) {
      var rowSum = 0;
      for (var c = 0; c < cols; c++) {
        var seed = Math.sin((r * 12.9898 + c * 78.233) * 43758.5453);
        var noise = (seed - Math.floor(seed));
        var isPause = (c === 7 || c === 8);
        var isHarm = (r === 2 || r === 5 || r === 8 || r === 10);
        var isNear = (r === 1 || r === 3 || r === 4 || r === 6 || r === 7 || r === 9);
        var target = isPause ? 0.05 : (isHarm ? 0.95 : (mode === "mse" && isNear ? 0.44 : 0.12));
        if (!isPause && isHarm && mode === "mse") { target = 0.66; }
        var val = (1.0 - curT) * (0.18 + 0.62 * noise) + curT * target;
        if (!isPause) { rowSum += val; }
        var op = Math.max(0.05, Math.min(0.96, val));
        var col = (curT >= 0.45 && isHarm && !isPause) ? css("--accent") :
          (mode === "mse" && curT >= 0.45 ? css("--accent-2") : css("--accent"));
        right += '<rect x="' + (rx0 + c * cw + 1).toFixed(1) + '" y="' + (ry0 + r * ch + 1).toFixed(1) +
          '" width="' + Math.max(1, cw - 2).toFixed(1) + '" height="' + Math.max(1, ch - 2).toFixed(1) +
          '" rx="2" fill="' + col + '" opacity="' + op.toFixed(2) + '"/>';
      }
      sliceVals.push(rowSum / (cols - 2));
    }

    // Harmonic energy cross-section curve on right side (shows razor peaks vs MSE blur!)
    var sx0 = rx0 + rw + 14, sw = pw - sx0 - 8;
    right += text(sx0, 12, L("Harmonics", "谐波剖面"), "tier-lbl");
    right += rect(sx0, ry0, sw, rh, "", ' fill="' + css("--paper-2") + '" stroke="' + css("--rule") + '"');
    var sp = "";
    sliceVals.forEach(function (v, r) {
      var px2 = sx0 + 4 + (sw - 8) * Math.min(1, v);
      var py2 = ry0 + (r + 0.5) * ch;
      sp += (r ? "L" : "M") + px2.toFixed(1) + " " + py2.toFixed(1) + " ";
    });
    right += '<path d="' + sp + '" fill="none" stroke="' + (mode === "hsharp" ? css("--accent") : css("--accent-2")) +
      '" stroke-width="2.2" stroke-linejoin="round"/>';
    right += text(rx0, ry0 + rh + 16, L("Time frames (93.75 Hz) → middle pause locked", "时间帧（93.75 Hz）→ 词间停顿从头锁定"), "axis");

    var nearestStep = Math.round(curT * 4);
    var btns = '<div class="lab-bar">' +
      '<button type="button" class="primary" data-fm-play="1">' + esc(t("fm_play")) + "</button>" +
      '<label class="lab-slider">t=<span style="min-width:30px">' + curT.toFixed(2) + '</span>' +
      '<input type="range" min="0" max="100" value="' + Math.round(curT * 100) + '" data-fm-range="1"></label>';
    for (var b = 0; b <= 4; b++) {
      btns += '<button type="button" data-fm-step="' + b + '" aria-pressed="' +
        (Math.abs(curT - ts[b]) < 0.02 ? "true" : "false") + '">' + ts[b].toFixed(2) + "</button>";
    }
    btns += '<span class="fm-mode">' +
      '<button type="button" data-fm-mode="hsharp" aria-pressed="' + (mode === "hsharp" ? "true" : "false") + '">' + esc(t("fm_straight")) + "</button>" +
      '<button type="button" data-fm-mode="mse" aria-pressed="' + (mode === "mse" ? "true" : "false") + '">' + esc(t("fm_mse")) + "</button>" +
      "</span></div>";

    var grid = '<div style="display:grid;grid-template-columns:' + (stacked ? "1fr" : "1fr 1fr") +
      ';gap:18px;align-items:start">' +
      svgBox(pw, ph, left, t("fm_aria")) +
      svgBox(pw, ph, right, t("fm_aria")) + "</div>";

    host.innerHTML = btns + grid + '<div class="lab-note" aria-live="polite">' + esc(t("fm_step" + nearestStep)) + "</div>";

    function stopAnim() {
      if (host.__fmRaf) { cancelAnimationFrame(host.__fmRaf); host.__fmRaf = null; }
    }
    host.querySelectorAll("button[data-fm-step]").forEach(function (el) {
      el.addEventListener("click", function () {
        stopAnim();
        host.__fmT = ts[parseInt(el.getAttribute("data-fm-step"), 10)];
        renderFlowMatch(host);
      });
    });
    var rangeEl = host.querySelector("input[data-fm-range]");
    if (rangeEl) {
      rangeEl.addEventListener("input", function () {
        stopAnim();
        host.__fmT = parseInt(rangeEl.value, 10) / 100.0;
        renderFlowMatch(host);
      });
    }
    host.querySelectorAll("button[data-fm-mode]").forEach(function (el) {
      el.addEventListener("click", function () {
        host.__fmMode = el.getAttribute("data-fm-mode");
        renderFlowMatch(host);
      });
    });
    var playBtn = host.querySelector("button[data-fm-play]");
    if (playBtn) {
      playBtn.addEventListener("click", function () {
        stopAnim();
        var tStart = performance.now();
        var dur = 2400;
        function frame(now) {
          var p = Math.min(1.0, (now - tStart) / dur);
          host.__fmT = p;
          renderFlowMatch(host);
          if (p < 1.0) { host.__fmRaf = requestAnimationFrame(frame); }
          else { host.__fmRaf = null; }
        }
        host.__fmRaf = requestAnimationFrame(frame);
      });
    }
  }

  /* -------------------------------------------------- tiered 12-sys bars -- */
  var METRICS = {
    zh_cer: { unit: " %", digits: 2, better: "lower" },
    en_wer: { unit: " %", digits: 2, better: "lower" },
    cs_cer: { unit: " %", digits: 2, better: "lower" },
    cs_recall: { unit: "", digits: 3, better: "higher" },
    rtf: { unit: "x", digits: 1, better: "higher" },
    rss_mb: { unit: " MB", digits: 0, better: "lower" },
    weights_mib: { unit: " MiB", digits: 1, better: "lower" },
    utmos_zh: { unit: "", digits: 2, better: "higher" },
    utmos_en: { unit: "", digits: 2, better: "higher" },
    params_m: { unit: " M", digits: 2, better: "lower" }
  };

  var METRIC_ORDER = ["zh_cer", "cs_cer", "cs_recall", "en_wer", "rtf", "rss_mb", "weights_mib", "params_m", "utmos_zh", "utmos_en"];

  function renderMetrics(host) {
    var state = host.__metric || "zh_cer";
    var spec = METRICS[state];
    var w = widthOf(host);
    var labelW = Math.max(110, Math.min(206, w * 0.34));
    var valW = 84;
    var track = w - labelW - valW - 4;
    var barH = 22, gap = 10, tierH = 24;

    var vals = PD.systems.map(function (s) { return s[state]; }).filter(function (v) {
      return typeof v === "number" && isFinite(v);
    });
    var max = Math.max.apply(null, vals) || 1;
    var best = spec.better === "lower" ? Math.min.apply(null, vals) : Math.max.apply(null, vals);

    var tierLabels = [t("tier_shuo"), t("tier_edge"), t("tier_large")];
    var y = 0, out = "", curTier = -1;

    PD.systems.forEach(function (s) {
      var tr = tierOf(s.id);
      if (tr !== curTier) {
        if (curTier !== -1) { y += 6; }
        curTier = tr;
        out += '<line x1="0" y1="' + (y + 3) + '" x2="' + w + '" y2="' + (y + 3) +
          '" stroke="' + css("--rule") + '" stroke-width="1"/>';
        out += text(0, y + 17, tierLabels[tr], "tier-lbl");
        y += tierH;
      }
      var v = s[state];
      var isV3 = s.id === "v31_native";
      var isV30 = s.id === "v25_native";
      var isOurs = tr === 0;
      var isWinner = (v !== null && v !== undefined && Math.abs(v - best) < 1e-9);
      if (isV3) {
        out += rect(0, y - 3, w, barH + 6, "", ' fill="' + css("--accent-soft") + '" opacity="0.72"');
      }
      out += text(6, y + barH / 2 + 4, s.name, "bar-name" + (isOurs ? " ours" : ""));
      out += rect(labelW, y, track, barH, "bar-track", ' fill="' + css("--paper-2") + '"');
      if (v === null || v === undefined) {
        out += '<text x="' + (labelW + 8) + '" y="' + (y + barH / 2 + 4) +
          '" class="na-label">' + esc(t("no_comparable")) + "</text>";
        out += text(w - 4, y + barH / 2 + 4, t("na"), "bar-val", "end");
      } else {
        var len = Math.max(2, track * (v / max));
        var fillCol = isV3 ? css("--accent") : (isV30 ? "#1f8a70" : (s.id === "v2_native" ? css("--good") :
          (s.id === "ours" ? "#63a386" : (tr === 2 ? css("--accent-2") : css("--muted")))));
        out += rect(labelW, y, len, barH, "", ' fill="' + fillCol + '" opacity="' + (isOurs ? "1" : "0.78") + '"');
        if (isWinner && isV3) {
          out += rect(w - valW + 2, y + 3, 24, 16, "rank-badge");
          out += text(w - valW + 14, y + 14, "#1", "rank-txt", "middle");
        }
        out += text(w - 4, y + barH / 2 + 4, fmt(v, spec.digits) + (spec.unit || ""),
          "bar-val", "end", isV3 || isWinner ? "font-weight:700;fill:" + (isV3 ? css("--accent-ink") : css("--ink")) : "");
      }
      y += barH + gap;
    });

    var ctrl = '<div class="seg" role="group" aria-label="' + esc(t("choose_metric")) + '">';
    METRIC_ORDER.forEach(function (k) {
      ctrl += '<button type="button" data-metric="' + k + '" aria-pressed="' +
        (k === state ? "true" : "false") + '">' + esc(t("label." + k)) + "</button>";
    });
    ctrl += "</div>";
    var head = '<div class="chart-status" aria-live="polite">' + esc(t("label." + state)) + " — " +
      esc(t(spec.better === "lower" ? "better_lower" : "better_higher")) + " — " +
      esc(t("note." + state)) + "</div>";
    host.innerHTML = ctrl + head + svgBox(w, y, out, t("label." + state));
    host.querySelectorAll("button[data-metric]").forEach(function (b) {
      b.addEventListener("click", function () {
        host.__metric = b.getAttribute("data-metric");
        renderMetrics(host);
      });
    });
  }

  /* -------------------------------------- 3-segment stacked footprint bars */
  function renderSizes(host) {
    var w = widthOf(host);
    var labelW = Math.max(110, Math.min(200, w * 0.30));
    var valW = 94;
    var track = w - labelW - valW - 4;
    var barH = 24, gap = 11;
    var max = Math.max.apply(null, PD.systems.map(function (x) { return x.install_mib; })) || 1;
    var out = "";
    PD.systems.forEach(function (x, i) {
      var y = i * (barH + gap);
      var isV3 = x.id === "v31_native" || x.id === "v25_native";
      var isV2 = x.id === "v2_native";
      var isOurs = tierOf(x.id) === 0;
      var wm = x.weights_mib || 0;
      var fe = x.frontend_mib || 0;
      var rt = Math.max(0, (x.install_mib || 0) - wm - fe);

      var wLen = track * (wm / max);
      var feLen = track * (fe / max);
      var rtLen = track * (rt / max);
      var modelCol = isV3 ? css("--accent") : (isV2 ? css("--good") :
        (x.id === "ours" ? "#63a386" : css("--accent-2")));

      out += text(0, y + barH / 2 + 4, x.name, "bar-name" + (isOurs ? " ours" : ""));
      out += rect(labelW, y, Math.max(wm > 0 ? 2 : 0, wLen), barH, "", ' fill="' + modelCol + '"');
      if (fe > 0) {
        out += rect(labelW + wLen, y, Math.max(1.5, feLen), barH, "", ' fill="#94a3b8"');
      }
      if (rt > 0) {
        out += rect(labelW + wLen + feLen, y, Math.max(1, rtLen), barH, "",
          ' fill="#dce2e8" stroke="#cbd5e1" stroke-width="0.6"');
      }
      var lbl = x.install_mib >= 1024 ? (fmt(x.install_mib / 1024, 1) + " GiB") : (fmt(x.install_mib, 1) + " MiB");
      out += text(w - 4, y + barH / 2 + 4, lbl, "bar-val", "end",
        isOurs ? "font-weight:700;fill:" + css("--accent-ink") : "");
    });
    host.innerHTML = svgBox(w, PD.systems.length * (barH + gap) - gap + 4, out, t("sizes_aria")) +
      '<div class="legend">' +
      '<span><span class="sw" style="background:' + css("--accent") + '"></span>' + esc(t("sizes_model")) + "</span>" +
      '<span><span class="sw" style="background:#94a3b8"></span>' + esc(t("sizes_fe")) + "</span>" +
      '<span><span class="sw" style="background:#dce2e8;border:1px solid #cbd5e1"></span>' + esc(t("sizes_rt")) + "</span>" +
      "<span>" + esc(t("sizes_legend")) + "</span></div>";
  }

  /* ------------------------------------------- model vs front end (zh) ---- */
  function renderFrontend(host) {
    var w = widthOf(host);
    var data = PD.systems.map(function (s) {
      return { id: s.id, name: s.name, core: s.zh_core_cer, front: s.zh_front_cer };
    });
    var maxCore = Math.max.apply(null, data.map(function (d) { return d.core || 0; })) * 1.12 || 10;
    var maxFront = 22.0;
    var labelW = Math.max(106, Math.min(204, w * 0.32));
    var valW = 68;
    var track = w - labelW - valW - 4;
    var groups = [
      { key: "core", title: t("frontend_core"), color: "--accent", max: maxCore },
      { key: "front", title: t("frontend_front"), color: "--accent-2", max: maxFront }
    ];
    var rowH = 24, headH = 26;
    var h = groups.length * (headH + data.length * rowH) + 8;
    var out = "";
    var y = 0;
    groups.forEach(function (g) {
      out += text(0, y + 14, g.title.toUpperCase(), "tier-lbl");
      y += headH;
      data.forEach(function (d) {
        var raw = d[g.key] || 0;
        var capped = Math.min(raw, g.max);
        var len = Math.max(2, track * (capped / g.max));
        var isV3 = d.id === "v31_native" || d.id === "v25_native";
        var isOurs = tierOf(d.id) === 0;
        var col = isV3 ? css("--accent") : (isOurs ? css("--good") : css(g.color));
        out += text(0, y + 16, d.name, "bar-name" + (isOurs ? " ours" : ""));
        out += rect(labelW, y + 5, len, 14, "", ' fill="' + col + '" opacity="' + (isOurs ? "0.95" : "0.62") + '"');
        out += text(w - 4, y + 17, fmt(raw, 2) + " %", "bar-val", "end",
          isV3 ? "font-weight:700;fill:" + css("--accent-ink") : "");
        y += rowH;
      });
      y += 8;
    });
    host.innerHTML = svgBox(w, h, out, t("frontend_aria")) +
      '<div class="legend"><span>' + esc(t("frontend_legend")) + "</span></div>";
  }

  /* -------------------------------------------------- student vs teacher -- */
  function renderEval600(host) {
    var w = widthOf(host);
    var rows = PD.eval600.filter(function (r) {
      return r.teacher !== null && r.teacher !== undefined;
    }).map(function (r) {
      var rel = (r.better === "lower")
        ? (r.teacher - r.student) / r.teacher
        : (r.student - r.teacher) / r.teacher;
      r.rel = rel * 100;
      return r;
    });
    var labelW = Math.max(140, Math.min(260, w * 0.38));
    var valW = 62;
    var track = w - labelW - valW - 4;
    var center = labelW + track * 0.46;
    var half = Math.min(center - labelW, labelW + track - center) - 4;
    var maxAbs = 0;
    rows.forEach(function (r) { maxAbs = Math.max(maxAbs, Math.abs(r.rel)); });
    var rowH = 40, out = "";
    out += '<line x1="' + center + '" y1="0" x2="' + center + '" y2="' + rows.length * rowH +
      '" stroke="' + css("--rule-2") + '" stroke-width="1"/>';
    rows.forEach(function (r, i) {
      var y = i * rowH;
      var len = half * (r.rel / maxAbs);
      var x0 = r.rel >= 0 ? center : center + len;
      out += text(0, y + 21, lt(r.name), "bar-name");
      out += rect(Math.min(x0, center), y + 8, Math.abs(len), 18, "",
        ' fill="' + (r.rel >= 0 ? css("--accent") : css("--accent-2")) + '" opacity="0.9"');
      var lab = (r.rel >= 0 ? "+" : "") + fmt(r.rel, 1) + " %";
      var inside = Math.abs(len) > half * 0.62;
      var lx = r.rel >= 0 ? center + len + 8 : center + len - 8;
      var anchor2 = r.rel >= 0 ? "start" : "end";
      var style = "";
      if (inside) {
        lx = r.rel >= 0 ? center + len - 8 : center + len + 8;
        anchor2 = r.rel >= 0 ? "end" : "start";
        style = "fill:" + css("--paper");
      }
      out += text(lx, y + 21, lab, "bar-val", anchor2, style);
      var dec = (r.unit === "%" || r.student >= 1) ? 2 : 4;
      out += text(w - 4, y + 21, fmt(r.student, dec) + (r.unit || ""), "bar-val", "end");
    });
    host.innerHTML = svgBox(w, rows.length * rowH, out, t("eval_aria")) +
      '<div class="legend">' +
      '<span><span class="sw" style="background:' + css("--accent") + '"></span>' + esc(t("eval_better")) + "</span>" +
      '<span><span class="sw" style="background:' + css("--accent-2") + '"></span>' + esc(t("eval_worse")) + "</span>" +
      "<span>" + esc(t("eval_legend")) + "</span></div>";
  }

  /* ------------------------------------------------------- corpus stack -- */
  function renderCorpus(host) {
    var w = widthOf(host);
    var total = PD.corpusTotal.sentences;
    var hours = PD.corpusTotal.hours;
    var barH = 34;
    var out = text(0, 14, withVars("corpus_head", {
      n: total.toLocaleString(LOC), h: hours.toFixed(2) }), "bar-name");
    var x = 0;
    PD.corpus.forEach(function (c) {
      var len = w * (c.sentences / total);
      out += rect(x, 28, len, barH, "", ' fill="' + c.color + '"');
      out += text(x + len / 2, 28 + barH / 2 + 5, (c.sentences / 1000).toFixed(1) + "k",
        "bar-val", "middle", "fill:#ffffff;font-weight:600");
      x += len;
    });
    out += text(0, 96, t("corpus_hours"), "bar-name");
    x = 0;
    PD.corpus.forEach(function (c) {
      var len = w * (c.hours / hours);
      out += rect(x, 108, len, barH, "", ' fill="' + c.color + '" opacity="0.88"');
      if (len > 48) {
        out += text(x + len / 2, 108 + barH / 2 + 5, c.hours.toFixed(1) + " h",
          "bar-val", "middle", "fill:#ffffff;font-weight:600");
      }
      x += len;
    });
    var legend = '<div class="legend">';
    PD.corpus.forEach(function (c) {
      legend += '<span><span class="sw" style="background:' + c.color + '"></span>'
        + esc(lt(c.bucket)) + " (" + c.sentences.toLocaleString(LOC) + " / " + c.hours.toFixed(2) + " h)</span>";
    });
    legend += "</div>";
    host.innerHTML = svgBox(w, 152, out, t("corpus_aria")) + legend;
  }

  /* ------------------------------------------------------------ stages ---- */
  function renderStages(host) {
    var w = widthOf(host);
    var rows = PD.stages.filter(function (s) { return s.steps > 0; });
    var labelW = Math.max(130, Math.min(220, w * 0.34));
    var track = w - labelW - 86;
    var max = Math.max.apply(null, rows.map(function (s) { return s.steps; })) || 1;
    var barH = 26, gap = 14;
    var out = "";
    rows.forEach(function (s, i) {
      var y = i * (barH + gap);
      out += text(0, y + barH / 2 + 4, lt(s.name), "bar-name");
      out += rect(labelW, y, Math.max(8, track * (s.steps / max)), barH, "",
        ' fill="' + (i === 1 ? css("--accent") : (i === 2 ? css("--good") : css("--accent-2"))) + '"');
      out += text(labelW + track * (s.steps / max) + 8, y + barH / 2 + 4,
        s.steps.toLocaleString(LOC) + " " + t("stages_steps"), "bar-val");
    });
    host.innerHTML = svgBox(w, rows.length * (barH + gap), out, t("stages_aria"));
  }

  /* -------------------------------------------------------------- tone ---- */
  function renderTone(host) {
    var w = widthOf(host);
    var tt = PD.tone;
    var rows = [
      { name: t("tone_before"), value: tt.before, ours: false },
      { name: t("tone_after"), value: tt.after, ours: true }
    ];
    var labelW = 130, valW = 76, track = w - labelW - valW - 4;
    var max = tt.before * 1.1;
    var barH = 34, gap = 18, out = "";
    rows.forEach(function (r, i) {
      var y = i * (barH + gap);
      out += text(0, y + barH / 2 + 5, r.name, "bar-name" + (r.ours ? " ours" : ""));
      out += rect(labelW, y, track * (r.value / max), barH, "bar" + (r.ours ? " ours" : ""));
      out += text(w - 4, y + barH / 2 + 5, fmt(r.value, 2) + " %", "bar-val", "end");
    });
    host.innerHTML = svgBox(w, rows.length * (barH + gap) - gap, out, t("tone_aria"));
  }

  /* ----------------------------------------------------------- silence ---- */
  function renderSilence(host) {
    var w = widthOf(host);
    var pts = PD.silence;
    var padL = 52, padR = 22, padT = 20, padB = 34;
    var innerW = w - padL - padR, innerH = 160 - padT - padB;
    var xmin = 0, xmax = 880;
    var ymin = 2.9, ymax = 3.02;
    function X(v) { return padL + innerW * (v - xmin) / (xmax - xmin); }
    function Y(v) { return padT + innerH * (1 - (v - ymin) / (ymax - ymin)); }
    var out = "";
    [2.91, 2.94, 2.97, 3.0].forEach(function (tv) {
      out += '<line x1="' + padL + '" y1="' + Y(tv) + '" x2="' + (w - padR) + '" y2="' + Y(tv) +
        '" class="grid-line"/>';
      out += text(padL - 8, Y(tv) + 4, tv.toFixed(2), "axis", "end");
    });
    var path = "";
    pts.forEach(function (p, i) { path += (i ? "L" : "M") + X(p.gap_ms) + " " + Y(p.mos) + " "; });
    out += '<path d="' + path + '" fill="none" stroke="' + css("--accent") + '" stroke-width="2.2"/>';
    pts.forEach(function (p, i) {
      out += '<circle cx="' + X(p.gap_ms) + '" cy="' + Y(p.mos) + '" r="4.5" fill="' + css("--accent") + '"/>';
      var anchor = i === 0 ? "start" : (i === pts.length - 1 ? "end" : "middle");
      var dx = i === 0 ? 6 : (i === pts.length - 1 ? -6 : 0);
      out += text(X(p.gap_ms) + dx, Y(p.mos) - 12, p.mos.toFixed(4), "bar-val", anchor);
      out += text(X(p.gap_ms) + dx, padT + innerH + 20, String(p.gap_ms), "axis", anchor);
    });
    out += text(padL, padT - 6, t("silence_y"), "axis", "start");
    out += text(padL, padT + innerH + 38, t("silence_x"), "axis", "start");
    host.innerHTML = svgBox(w, 176, out, t("silence_aria"));
  }

  /* ------------------------------------------------------------- boot ----- */
  var RENDERERS = {
    polyphone: renderPolyphone,
    arvsflow: renderArVsFlow,
    tonelab: renderToneLab,
    bytemap: renderByteMap,
    flowmatch: renderFlowMatch,
    metrics: renderMetrics,
    sizes: renderSizes,
    frontend: renderFrontend,
    eval600: renderEval600,
    corpus: renderCorpus,
    stages: renderStages,
    tone: renderTone,
    silence: renderSilence
  };

  function boot() {
    initMobileMenu();
    document.querySelectorAll("[data-chart]").forEach(function (host) {
      var name = host.getAttribute("data-chart");
      var fn = RENDERERS[name];
      if (!fn) { return; }
      fn(host);
      host.__rendered = true;
    });
  }

  function rerender(host) {
    var name = host.getAttribute("data-chart");
    if (RENDERERS[name]) { RENDERERS[name](host); }
  }

  /* ---- narrow-screen menu ------------------------------------------------ */
  function initMobileMenu() {
    var menu = document.querySelector(".mobile-menu");
    if (!menu) { return; }
    var summary = menu.querySelector(".menu-btn");
    function close() { if (menu.open) { menu.open = false; } }
    document.addEventListener("click", function (ev) {
      if (!menu.open || menu.contains(ev.target)) { return; }
      close();
    });
    document.addEventListener("keydown", function (ev) {
      if ((ev.key === "Escape" || ev.key === "Esc") && menu.open) {
        close();
        if (summary) { summary.focus(); }
      }
    });
    if (window.matchMedia) {
      var mq = window.matchMedia("(max-width: 820px)");
      var onChange = function () { if (!mq.matches) { close(); } };
      if (mq.addEventListener) { mq.addEventListener("change", onChange); }
      else if (mq.addListener) { mq.addListener(onChange); }
    }
  }

  var resizeTimer = null;
  window.addEventListener("resize", function () {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function () {
      document.querySelectorAll("[data-chart]").forEach(function (host) {
        if (host.__rendered) { rerender(host); }
      });
    }, 140);
  });

  if (window.matchMedia) {
    var mq = window.matchMedia("(prefers-color-scheme: dark)");
    var onScheme = function () {
      document.querySelectorAll("[data-chart]").forEach(function (host) {
        if (host.__rendered) { rerender(host); }
      });
    };
    if (mq.addEventListener) { mq.addEventListener("change", onScheme); }
    else if (mq.addListener) { mq.addListener(onScheme); }
  }

  /* reading progress */
  var bar = document.querySelector(".progress i");
  function onScroll() {
    if (!bar) { return; }
    var doc = document.documentElement;
    var max = doc.scrollHeight - window.innerHeight;
    var p = max > 0 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
    bar.style.width = (p * 100).toFixed(1) + "%";
  }
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  /* on-this-page highlight */
  var railLinks = document.querySelectorAll(".rail a");
  if (railLinks.length && "IntersectionObserver" in window) {
    var map = {};
    railLinks.forEach(function (a) { map[a.getAttribute("href").slice(1)] = a; });
    var obs = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        var a = map[e.target.id];
        if (!a) { return; }
        if (e.isIntersecting) {
          railLinks.forEach(function (x) { x.classList.remove("active"); });
          a.classList.add("active");
        }
      });
    }, { rootMargin: "-84px 0px -70% 0px", threshold: 0 });
    Object.keys(map).forEach(function (id) {
      var sec = document.getElementById(id);
      if (sec) { obs.observe(sec); }
    });
  }

  /* fade the chapter nav when scrolled horizontally */
  var navEl = document.querySelector(".nav");
  if (navEl) {
    var setFade = function () {
      navEl.setAttribute("data-fade", navEl.scrollWidth > navEl.clientWidth + 2 ? "1" : "0");
    };
    setFade();
    window.addEventListener("resize", setFade);
  }

  /* ---- build-up stepper -------------------------------------------------- */
  document.querySelectorAll("[data-steps]").forEach(function (root) {
    var steps = root.querySelectorAll(".step");
    var nav = root.querySelector(".steps-nav");
    if (!nav || steps.length < 2) { return; }
    var dots = nav.querySelectorAll(".dot");
    var pos = nav.querySelector(".pos");
    var prev = nav.querySelector('[data-dir="prev"]');
    var next = nav.querySelector('[data-dir="next"]');
    var i = 0;
    function show(k) {
      i = Math.max(0, Math.min(steps.length - 1, k));
      steps.forEach(function (s, n) { s.classList.toggle("active", n === i); });
      dots.forEach(function (d, n) { d.classList.toggle("on", n === i); });
      if (pos) { pos.textContent = (i + 1) + " / " + steps.length; }
      if (prev) { prev.disabled = i === 0; }
      if (next) { next.disabled = i === steps.length - 1; }
    }
    root.classList.add("on");
    if (prev) { prev.addEventListener("click", function () { show(i - 1); }); }
    if (next) { next.addEventListener("click", function () { show(i + 1); }); }
    show(0);
  });

  /* ---- draw-in when a figure scrolls into view --------------------------- */
  var revealEls = document.querySelectorAll(".reveal");
  if (revealEls.length) {
    if ("IntersectionObserver" in window) {
      var ro = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) {
          if (e.isIntersecting) { e.target.classList.add("in"); ro.unobserve(e.target); }
        });
      }, { rootMargin: "0px 0px -10% 0px", threshold: 0.1 });
      revealEls.forEach(function (el) { ro.observe(el); });
    } else {
      revealEls.forEach(function (el) { el.classList.add("in"); });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
