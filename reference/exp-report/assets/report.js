/* ============================================================
   Paradee-zh 实验汇报 · 图表引擎（纯 SVG，零依赖，零外链）
   约定：
     · 一套几何：左轴留白 = 标签宽度，网格线用 hair，数字用等宽体。
     · 一套配色：青=结构/系统  紫=学生/实验臂  琥珀=教师/参照  绿=通过  玫红=负结果  灰=中性。
     · 一套动作：条形从左生长、折线描边、数字滚动，全部由 IntersectionObserver 触发。
   ============================================================ */
(function () {
  "use strict";

  var D = window.RD || {};
  var C = {
    cy: "#4cc9f0", cyDim: "rgba(76,201,240,.16)",
    am: "#ffb703", amDim: "rgba(255,183,3,.16)",
    vi: "#b18cf0", viDim: "rgba(177,140,240,.16)",
    gr: "#3ddc97", grDim: "rgba(61,220,151,.16)",
    ro: "#ef476f", roDim: "rgba(239,71,111,.16)",
    ink: "#e8eefb", ink2: "#aab7cd", ink3: "#71809a", ink4: "#4e5b72",
    hair: "rgba(255,255,255,.085)", hair2: "rgba(255,255,255,.16)",
    slate: "#5c6b85"
  };
  /* 纸模式下图表配色要跟着变 —— 运行时从 CSS 变量取 */
  function cssVar(name, fallback) {
    var v = getComputedStyle(document.documentElement).getPropertyValue(name);
    return (v && v.trim()) || fallback;
  }
  function syncColors() {
    C.cy = cssVar("--cy", C.cy); C.am = cssVar("--am", C.am);
    C.vi = cssVar("--vio", C.vi); C.gr = cssVar("--grn", C.gr);
    C.ro = cssVar("--rose", C.ro);
    C.ink = cssVar("--ink", C.ink); C.ink2 = cssVar("--ink-2", C.ink2);
    C.ink3 = cssVar("--ink-3", C.ink3); C.ink4 = cssVar("--ink-4", C.ink4);
    C.hair = cssVar("--hair", C.hair); C.hair2 = cssVar("--hair-2", C.hair2);
  }

  /* ---------------- SVG helpers ---------------- */
  function E(tag, attrs, inner) {
    var s = "<" + tag;
    for (var k in attrs) {
      if (attrs[k] === null || attrs[k] === undefined) continue;
      s += " " + k + '="' + String(attrs[k]).replace(/"/g, "&quot;") + '"';
    }
    if (inner === undefined || inner === null) return s + "/>";
    return s + ">" + inner + "</" + tag + ">";
  }
  function T(x, y, str, cls, extra) {
    var a = { x: x, y: y };
    if (cls) a["class"] = cls;
    if (extra) for (var k in extra) a[k] = extra[k];
    return E("text", a, str);
  }
  function R(x, y, w, h, fill, extra) {
    var a = { x: x, y: y, width: Math.max(0, w), height: Math.max(0, h), fill: fill };
    if (extra) for (var k in extra) a[k] = extra[k];
    return E("rect", a);
  }
  function L(x1, y1, x2, y2, stroke, extra) {
    var a = { x1: x1, y1: y1, x2: x2, y2: y2, stroke: stroke };
    if (extra) for (var k in extra) a[k] = extra[k];
    return E("line", a);
  }
  function CIR(cx, cy, r, fill, extra) {
    var a = { cx: cx, cy: cy, r: r, fill: fill };
    if (extra) for (var k in extra) a[k] = extra[k];
    return E("circle", a);
  }
  function svgWrap(w, h, inner, label) {
    return E("svg", { viewBox: "0 0 " + w + " " + h, role: "img", "aria-label": label || "" }, inner);
  }
  function fmt(v, d) {
    if (v === null || v === undefined) return "—";
    if (typeof v !== "number") return String(v);
    d = d === undefined ? 3 : d;
    return v.toFixed(d);
  }
  function fmtMB(b) { return (b / 1e6).toFixed(2) + " MB"; }
  function nice(v) {
    if (v === 0) return "0";
    var a = Math.abs(v);
    if (a >= 100) return v.toFixed(0);
    if (a >= 10) return v.toFixed(1);
    if (a >= 1) return v.toFixed(2);
    return v.toFixed(3);
  }

  /* ---------------- 1. 预算：参数构成 + 体积门 ---------------- */
  function chartBudget(el) {
    var b = D.budget, W = 1000, H = 300;
    var o = [];
    o.push(T(0, 22, "① 7.885M 参数怎么分", "lbl-t b"));
    o.push(T(0, 40, "② 8.46 MB 是怎么来的，离门还有多少", "lbl-t b"));
    var px = 0, pw = 430;
    var tot = b.params.total;
    var wText = pw * b.params.text / tot;
    o.push(E("g", { class: "hot", "data-tip": "文本端 4.232M（53.7%）：把文字变成逐帧特征 t_en" },
      R(px, 58, wText, 34, C.cy, { rx: 4 })));
    o.push(T(px + wText / 2, 80, "4.232M", "val-t", { "text-anchor": "middle", fill: "#08131c", "font-weight": "700" }));
    o.push(E("g", { class: "hot", "data-tip": "解码器 3.653M（46.3%）：把特征变成 24 kHz 波形" },
      R(px + wText, 58, pw - wText, 34, C.am, { rx: 4 })));
    o.push(T(px + wText + (pw - wText) / 2, 80, "3.653M", "val-t", { "text-anchor": "middle", fill: "#1c1400", "font-weight": "700" }));
    o.push(T(0, 110, "文本端 53.7%（上面：文字→特征）　解码器 46.3%（下面：特征→波形）", "lbl-t sm"));

    /* —— 右：体积尺（0 → 12 MB 一把尺子）—— */
    var sx = 520, sw = 440, y0 = 118, bh = 30;
    var g1 = sx + sw * b.bytes.target / 12e6;   /* 9 MB 目标档 */
    var g2 = sx + sw * b.bytes.hard / 12e6;     /* 10 MB 硬门 */
    var w8 = sw * b.bytes.int8 / 12e6;
    o.push(T(sx, 58, "fp32 未量化 34.78 MB ＝ 交付件的 4.11 倍（超硬门 3.5 倍）", "lbl-t sm", { fill: C.ink3 }));
    o.push(T(sx, 76, "折线 = 体积门（9 MB 目标档 / 10 MB 硬门），紫条 = 交付件", "lbl-t sm", { fill: C.ink4 }));
    o.push(T(sx + sw, 58, "比例尺 0 → 12 MB", "lbl-t sm", { "text-anchor": "end", fill: C.ink4 }));
    /* 轨道 */
    o.push(R(sx, y0, sw, bh, C.hair, { rx: 4 }));
    o.push(R(sx, y0, w8, bh, C.vi, { rx: 4, class: "grow" }));
    o.push(R(sx + w8, y0, g1 - (sx + w8), bh, C.grDim));
    o.push(R(g1, y0, g2 - g1, bh, C.hair2, { opacity: .8 }));
    o.push(R(g2, y0, sx + sw - g2, bh, C.roDim));
    o.push(T(sx + w8 / 2, y0 + 20, "int8 8.46 MB（交付）", "val-t", { "text-anchor": "middle", fill: "#14091f", "font-weight": "700" }));
    /* 门线与标签 */
    o.push(L(g1, y0 - 16, g1, y0 + bh + 16, C.am, { "stroke-width": 1.4, "stroke-dasharray": "4 3" }));
    o.push(T(g1 - 8, y0 - 22, "9 MB 目标档", "lbl-t sm", { "text-anchor": "end", fill: C.am }));
    o.push(L(g2, y0 - 16, g2, y0 + bh + 16, C.ro, { "stroke-width": 1.4, "stroke-dasharray": "4 3" }));
    o.push(T(g2 - 8, y0 - 22, "10 MB 硬门", "lbl-t sm", { "text-anchor": "end", fill: C.ro }));
    o.push(T(sx, y0 + bh + 26, "余量：离 9 MB 目标档 0.54 MB　·　离 10 MB 硬门 1.54 MB", "lbl-t sm", { fill: C.gr }));
    o.push(T(sx + sw, y0 + bh + 26, "超出即 FAIL", "lbl-t sm", { "text-anchor": "end", fill: C.ro }));
    o.push(T(sx + sw, y0 - 22, "10 MB 硬门", "lbl-t sm", { fill: C.ro }));
    o.push(T(0, 206, "体积单位 MB = 10⁶ B；右图只有一把尺子（0 → 12 MB），门线以上即 FAIL；绿色段 = 离 9 MB 目标档的余量。", "lbl-t sm"));
    o.push(T(0, 232, "这张图说人话：", "lbl-t b"));
    o.push(T(86, 232, "参数量几乎对半分，体积的 3/4 是 int8 压出来的；离 9 MB 目标档只剩 0.54 MB", "lbl-t"));
    o.push(T(0, 254, "⇒ 任何「加宽网络」的提案先撞在体积门上，不是撞在质量门上。", "lbl-t"));
    o.push(T(0, 280, "出处：" + b.src, "lbl-t sm", { fill: C.ink4 }));
    el.innerHTML = svgWrap(W, H, o.join(""), "参数构成与体积门");
  }

  /* ---------------- 2. 帧阶梯 ---------------- */
  function chartLadder(el) {
    var L2 = D.ladder, W = 1000, H = 372;
    var o = [], y = 52, step = 52;
    var clockX = 676, clockW = 196;
    o.push(T(0, 34, "同一段音频，在两把时钟上各数一遍：时长按 25 ms 数，F0 按 12.5 ms 数", "lbl-t b"));
    o.push(T(clockX, 34, "时间基准（刻度越密 = 采样越快）", "lbl-t sm", { fill: C.ink4 }));
    L2.forEach(function (st, i) {
      var fill = i < 2 ? C.cyDim : (i < 4 ? C.viDim : C.amDim);
      var edge = i < 2 ? C.cy : (i < 4 ? C.vi : C.am);
      o.push(R(0, y - 15, 34, 30, fill, { rx: 6 }));
      o.push(T(0, y + 5, st.stage, "lbl-t b", { fill: edge }));
      o.push(T(56, y + 5, st.unit, "val-t", { fill: C.ink2 }));
      o.push(T(210, y + 5, st.note, "lbl-t sm", { fill: C.ink3 }));
      /* 时间基准刻度 */
      var n = st.rate === 40 ? 4 : (st.rate === 80 ? 8 : 0);
      if (n) {
        for (var k = 0; k <= n; k++) {
          var x = clockX + k * (clockW / n);
          var tall = (k % 2 === 0);
          o.push(L(x, y - (tall ? 16 : 9), x, y + (tall ? 16 : 9), edge, { "stroke-width": tall ? 1.6 : 1, opacity: tall ? .95 : .55 }));
        }
        o.push(T(clockX + clockW + 10, y + 4, (st.rate === 40 ? "40 Hz" : "80 Hz"), "lbl-t sm", { fill: C.ink4 }));
      } else {
        o.push(T(clockX, y + 4, "24 kHz 采样", "lbl-t sm", { fill: C.ink4 }));
      }
      o.push(L(0, y + 24, 980, y + 24, C.hair));
      y += step;
    });
    o.push(T(0, H - 76, "两把刻度换算系数固定为 2：把 40 fps 的曲线当 80 fps 用，取到的片段会错位一半 ——", "lbl-t sm"));
    o.push(T(0, H - 54, "本项目实测踩过三次，每次症状都是「模型看起来变差」这种假结论。", "lbl-t sm", { fill: C.ink3 }));
    o.push(T(0, H - 22, "出处：" + D.ladderSrc, "lbl-t sm", { fill: C.ink4 }));
    el.innerHTML = svgWrap(W, H, o.join(""), "帧率阶梯");
  }

  /* ---------------- 3. 语速分位尺 ---------------- */
  function chartRate(el) {
    var r = D.corpus.rate, W = 1000, H = 250;
    var o = [], x0 = 90, x1 = 700, min = 2.0, max = 5.6;
    function X(v) { return x0 + (v - min) / (max - min) * (x1 - x0); }
    var rows = [{ k: "zh", d: r.zh }, { k: "cs", d: r.cs }];
    rows.forEach(function (row, i) {
      var y = 70 + i * 72;
      var d = row.d;
      o.push(T(0, y - 12, row.k === "zh" ? "中文 zh" : "混读 cs", "lbl-t b"));
      /* band */
      o.push(R(X(d.lo), y - 9, X(d.hi) - X(d.lo), 18, C.cyDim, { rx: 4 }));
      o.push(T(X(d.lo) - 6, y + 4, "带下界 " + d.lo.toFixed(2), "lbl-t sm", { "text-anchor": "end", fill: C.ink3 }));
      o.push(T(X(d.hi) + 6, y + 4, "带上界 " + d.hi.toFixed(2), "lbl-t sm", { fill: C.ink3 }));
      /* whiskers p5..p95 */
      o.push(L(X(d.p5), y, X(d.p95), y, C.cy, { "stroke-width": 2.4, "stroke-linecap": "round" }));
      o.push(L(X(d.p5), y - 7, X(d.p5), y + 7, C.cy, { "stroke-width": 1.6 }));
      o.push(L(X(d.p95), y - 7, X(d.p95), y + 7, C.cy, { "stroke-width": 1.6 }));
      o.push(CIR(X(d.p50), y, 5.5, C.am));
      o.push(T(X(d.p50), y - 14, "p50 " + d.p50.toFixed(2), "val-t", { "text-anchor": "middle", fill: C.am }));
      o.push(T(X(d.p5), y + 20, "p5 " + d.p5.toFixed(2), "lbl-t sm", { "text-anchor": "middle" }));
      o.push(T(X(d.p95), y + 20, "p95 " + d.p95.toFixed(2), "lbl-t sm", { "text-anchor": "middle" }));
      o.push(T(x1 + 40, y + 4, row.k === "zh" ? "12,000 句 · 短句少" : "4,000 句 · 术语密度分层，短句多", "lbl-t sm", { fill: C.ink3 }));
    });
    o.push(T(0, 214, "为什么按分布判：cs 是术语密度分层语料，4,000 行里 1,465 行低于旧的 3.2 下界 —— 语料没问题，是口径错。", "lbl-t sm"));
    o.push(T(0, 234, "出处：" + D.corpus.src, "lbl-t sm", { fill: C.ink4 }));
    el.innerHTML = svgWrap(W, H, o.join(""), "语速分位与分桶带");
  }

  /* ---------------- 4. 五把尺子 ---------------- */
  function chartRulers(el) {
    var R2 = D.rulers, W = 1000, H = 320;
    var o = [];
    var y = 46, x0 = 190;
    R2.forEach(function (r) {
      o.push(T(0, y + 16, r.name, "lbl-t b"));
      o.push(T(x0, y + 16, r.how, "lbl-t sm", { fill: C.ink3 }));
      o.push(T(x0, y + 32, "地板：" + r.floorLabel, "lbl-t sm", { fill: C.am }));
      o.push(T(x0, y + 48, r.note, "lbl-t sm", { fill: C.ink2 }));
      o.push(L(0, y + 60, 980, y + 60, C.hair));
      y += 66;
    });
    o.push(T(0, y + 16, "三条统计纪律：① 判决必须三值（PASS / FAIL / 没测）；② 增益门 Δ ≥ +0.011 且 CI 下界 > 0；③ 劣化门 CI 下界 > −0.030（δ 预先写死）。", "lbl-t"));
    o.push(T(0, y + 36, "出处：" + D.stats.src, "lbl-t sm", { fill: C.ink4 }));
    el.innerHTML = svgWrap(W, y + 50, o.join(""), "测量仪器与地板");
  }

  /* ---------------- 4b. 尺子的分辨力 ---------------- */
  function chartPower(el) {
    var P = D.power, W = 1000, rowH = 112, H = 66 + P.length * rowH + 40;
    var o = [];
    var x0 = 250, x1 = 890;
    o.push(T(0, 28, "每把尺子能分辨多大的差异 —— 阴影带里 = 看不见", "lbl-t b"));
    o.push(T(x1, 28, "0 为基线（相对 v1.1 / v1.2）", "lbl-t sm", { "text-anchor": "end", fill: C.ink4 }));
    P.forEach(function (r, i) {
      var y = 62 + i * rowH;
      var axis = y + 44;
      var vals = r.marks.map(function (m) { return Math.abs(m.v); });
      var maxv = Math.max(r.floor * 2.4, Math.max.apply(null, vals)) * 1.12;
      function X(v) { return x0 + (v + maxv) / (2 * maxv) * (x1 - x0); }
      /* 左列 */
      o.push(T(0, y, r.name, "lbl-t b"));
      o.push(T(0, y + 18, "单位 " + r.unit, "lbl-t sm", { fill: C.ink4 }));
      o.push(T(0, y + 36, "地板 " + r.floorText, "lbl-t sm", { fill: C.am }));
      /* 轴 + 地板带 */
      o.push(L(x0, axis, x1, axis, C.hair));
      o.push(R(X(-r.floor), axis - 11, X(r.floor) - X(-r.floor), 22, C.hair, { opacity: .8, rx: 4 }));
      o.push(L(X(0), axis - 16, X(0), axis + 16, C.ink3, { "stroke-width": 1.2 }));
      o.push(T(x1 + 8, y + 4, "±" + maxv.toFixed(3).replace(/0+$/, "").replace(/\.$/, "") + " " + r.unit, "lbl-t sm", { fill: C.ink4 }));
      /* 标记：点在轴上，标签上下交错 */
      r.marks.forEach(function (m, k) {
        var inFloor = Math.abs(m.v) < r.floor;
        var col = inFloor ? C.slate : (m.v > 0 ? C.gr : C.ro);
        var up = (k % 2 === 0);
        var my = axis + (up ? -26 : 30);
        o.push(L(X(m.v), axis, X(m.v), my, col, { "stroke-width": 1.2, opacity: .65 }));
        o.push(CIR(X(m.v), axis, 5.2, col));
        var right = m.v >= 0;
        var anchor = right ? "start" : "end";
        var dx = right ? 9 : -9;
        var tx = X(m.v) + dx;
        o.push(T(tx, my + 4, m.label, "lbl-t sm", { "text-anchor": anchor, fill: inFloor ? C.ink3 : col }));
        o.push(T(tx, my + 20, inFloor ? "看不见（落在地板内）" : "看得见（越过地板）", "lbl-t sm", { "text-anchor": anchor, fill: inFloor ? C.ink4 : col }));
      });
    });
    o.push(T(0, H - 26, "读法：灰点 = 差异落在地板以内，仪器分不出来 ⇒ NOT_WIN 只能读成「没证明」，不能读成「证明没有」。", "lbl-t sm"));
    o.push(T(0, H - 8, "注意 UTMOS 那一行：+0.0207 统计上「看得见」，但人耳只判出 1 好/6 平/1 差 ⇒ 统计可见 ≠ 耳朵可辨。", "lbl-t sm", { fill: C.ink3 }));
    el.innerHTML = svgWrap(W, H, o.join(""), "测量分辨力");
  }

  /* ---------------- 5. 2×2 归因 ---------------- */
  function chartAttribution(el) {
    var A = D.attribution, W = 1000, H = 400;
    var o = [];
    var gx = 150, gy = 84, cw = 200, ch = 92, gapx = 18, gapy = 18;
    var vals = {};
    A.cells.forEach(function (c) { vals[c.k] = c.v; });
    var map = [
      { k: "TT", x: gx, y: gy, fill: C.grDim, edge: C.gr, tag: "底噪锚" },
      { k: "ST", x: gx + cw + gapx, y: gy, fill: C.viDim, edge: C.vi, tag: "只换文本端" },
      { k: "TS", x: gx, y: gy + ch + gapy, fill: C.amDim, edge: C.am, tag: "只换解码器" },
      { k: "SS", x: gx + cw + gapx, y: gy + ch + gapy, fill: C.roDim, edge: C.ro, tag: "全学生" }
    ];
    /* 列头（文本端）*/
    o.push(T(gx + cw / 2, gy - 14, "教师文本端", "lbl-t b", { "text-anchor": "middle" }));
    o.push(T(gx + cw + gapx + cw / 2, gy - 14, "学生文本端", "lbl-t b", { "text-anchor": "middle" }));
    /* 行头（解码器）*/
    o.push(T(gx - 16, gy + ch / 2 + 4, "教师解码器", "lbl-t b", { "text-anchor": "end" }));
    o.push(T(gx - 16, gy + ch + gapy + ch / 2 + 4, "学生解码器", "lbl-t b", { "text-anchor": "end" }));
    map.forEach(function (c) {
      var lab = A.cells.filter(function (x) { return x.k === c.k; })[0];
      o.push(R(c.x, c.y, cw, ch, c.fill, { rx: 10 }));
      o.push(R(c.x, c.y, 3, ch, c.edge, { rx: 2 }));
      o.push(T(c.x + 16, c.y + 26, c.k, "lbl-t b", { fill: c.edge, "font-size": "13" }));
      o.push(T(c.x + cw - 14, c.y + 26, c.tag, "lbl-t sm", { "text-anchor": "end", fill: C.ink3 }));
      o.push(T(c.x + 16, c.y + 56, vals[c.k].toFixed(4), "val-t", { "font-size": "19", fill: C.ink }));
      o.push(T(c.x + 16, c.y + 76, lab.label, "lbl-t sm", { fill: C.ink3 }));
    });
    o.push(T(gx, gy + 2 * ch + gapy + 34, "同一批 150 句；数字越小越好（DTW log-mel L1）", "lbl-t sm", { fill: C.ink3 }));
    o.push(T(gx, gy + 2 * ch + gapy + 54, "← 只换解码器：1.0748 → 0.8670（−19.3%）　只换文本端：1.0748 → 0.8285", "lbl-t sm", { fill: C.am }));

    /* Shapley */
    var px = 620, py = 84, pw = 340, bh = 28;
    o.push(T(px, py - 14, "Shapley 归因（两半各占多少）", "lbl-t b"));
    o.push(R(px, py, pw * A.shapley.decoder / 100, bh, C.am, { rx: 5, class: "grow" }));
    o.push(R(px + pw * A.shapley.decoder / 100, py, pw * A.shapley.text / 100, bh, C.vi, { rx: 5, class: "grow" }));
    o.push(T(px + pw * A.shapley.decoder / 200, py + 19, "解码器 52.2%", "val-t", { "text-anchor": "middle", fill: "#1c1400", "font-weight": "700" }));
    o.push(T(px + pw * (A.shapley.decoder + A.shapley.text) / 200 + 8, py + 19, "文本端 47.8%", "val-t", { "text-anchor": "middle", fill: "#14091f", "font-weight": "700", "font-size": "11" }));
    o.push(T(px, py + 58, "只换解码器 +0.238，只换文本端 +0.204，", "lbl-t sm", { fill: C.ink2 }));
    o.push(T(px, py + 76, "相加 1.076 而实际只有 +0.759", "lbl-t sm", { fill: C.ink2 }));
    o.push(T(px, py + 100, "⇒ 交互项 −0.32（按 0.12 底噪重算约 −0.48）", "lbl-t sm", { fill: C.ro }));
    o.push(T(px, py + 126, "⇒ 两半的缺陷是重叠的，不能当加性分量相加", "lbl-t sm", { fill: C.ink2 }));
    o.push(T(px, py + 158, "结论：想把 DTW 压下去，", "lbl-t"));
    o.push(T(px, py + 178, "改一半只有约一半的收益；", "lbl-t"));
    o.push(T(px, py + 198, "想省事应当去改「接缝特征」，", "lbl-t"));
    o.push(T(px, py + 218, "而不是在任一半里加容量。", "lbl-t"));
    o.push(T(0, H - 26, "出处：" + A.src, "lbl-t sm", { fill: C.ink4 }));
    el.innerHTML = svgWrap(W, H, o.join(""), "2×2 归因与 Shapley 分解");
  }

  /* ---------------- 6. 全局平移 ---------------- */
  function chartShift(el) {
    var S = D.shift, W = 1000, H = 360;
    var o = [];
    var x0 = 250, x1 = 800, min = -0.09, max = 0.12;
    function X(v) { return x0 + (v - min) / (max - min) * (x1 - x0); }
    /* axis */
    [ -0.08, -0.04, 0, 0.04, 0.08 ].forEach(function (t) {
      o.push(L(X(t), 44, X(t), 300, t === 0 ? C.ink3 : C.hair, t === 0 ? { "stroke-width": 1.2 } : null));
      o.push(T(X(t), 316, (t > 0 ? "+" : "") + t.toFixed(2), "axis-t mono", { "text-anchor": "middle" }));
    });
    o.push(T(X(0), 336, "ΔUTMOS（逐句配对，对 v1.1）", "axis-t", { "text-anchor": "middle" }));
    var y = 60;
    S.arms.forEach(function (a) {
      o.push(T(0, y + 4, a.arm, "lbl-t b"));
      /* q4..q1 range */
      var lo = Math.min(a.q1, a.q4), hi = Math.max(a.q1, a.q4);
      o.push(R(X(lo), y - 5, X(hi) - X(lo), 10, C.viDim, { rx: 5 }));
      o.push(L(X(lo), y, X(hi), y, C.vi, { "stroke-width": 1.4, opacity: .8 }));
      /* mean */
      o.push(CIR(X(a.mean), y, 5.6, a.mean >= 0 ? C.gr : C.ro));
      var lx = Math.max(X(a.mean), X(hi)) + 12;
      o.push(T(lx, y + 4, (a.mean > 0 ? "+" : "") + a.mean.toFixed(4), "val-t", { fill: a.mean >= 0 ? C.gr : C.ro }));
      /* rho */
      o.push(T(880, y + 4, "ρ = " + a.rho.toFixed(3), "val-t", { fill: C.ink3 }));
      y += 40;
    });
    o.push(T(880, 34, "秩相关 ρ(Δ, v1.1 逐句)", "axis-t", { fill: C.ink3 }));
    o.push(T(0, 352, "读法：六臂的 ρ 全在 −0.16…−0.29（收益集中在本来就差的句子），四分位差全在 +0.056…+0.102 —— 这是「重训一次」的通用形状，不是任何机制。", "lbl-t sm"));
    o.push(T(0, 370, "⇒ 臂间 ±0.05 的 UTMOS 差是「全局平移」，不能用来给候选排序。出处：" + S.src, "lbl-t sm", { fill: C.ink4 }));
    el.innerHTML = svgWrap(W, 390, o.join(""), "UTMOS 全局平移");
  }

  /* ---------------- 7. 森林图 ---------------- */
  function chartForest(el) {
    var F = D.forest, W = 1000;
    var x0 = 260, x1 = 900, min = -0.075, max = 0.09;
    function X(v) { return x0 + (v - min) / (max - min) * (x1 - x0); }
    var rowH = 26, y = 66, o = [];
    /* floor band ±0.011 */
    o.push(R(X(-0.011), 44, X(0.011) - X(-0.011), F.arms.length * 2 * rowH + 14, C.hair, { opacity: .5 }));
    o.push(T(X(0.011) + 6, 56, "地板 ±0.011", "lbl-t sm", { fill: C.ink4 }));
    [ -0.06, -0.02, 0, 0.04, 0.08 ].forEach(function (t) {
      o.push(L(X(t), 44, X(t), F.arms.length * 2 * rowH + 58, t === 0 ? C.ink3 : C.hair, t === 0 ? { "stroke-width": 1.3 } : null));
      o.push(T(X(t), F.arms.length * 2 * rowH + 72, (t > 0 ? "+" : "") + t.toFixed(2), "axis-t mono", { "text-anchor": "middle" }));
    });
    F.arms.forEach(function (a, i) {
      var yy = y + i * rowH * 2;
      o.push(T(0, yy + 4, a.arm, "lbl-t b"));
      [["zh", a.zh], ["cs", a.cs]].forEach(function (pair, j) {
        var v = pair[1], bucket = pair[0];
        var rowy = yy + j * rowH;
        o.push(T(212, rowy + 4, bucket, "lbl-t sm", { "text-anchor": "end", fill: bucket === "zh" ? C.ink3 : C.ink4 }));
        if (!v) return;
        var d = v[0], lo = v[1], hi = v[2];
        var col = (lo === null || hi === null) ? C.am : (lo > 0 ? C.gr : (hi < 0 ? C.ro : C.cy));
        if (lo !== null && hi !== null) {
          o.push(L(X(lo), rowy, X(hi), rowy, col, { "stroke-width": 2.6, "stroke-linecap": "round", opacity: .55 }));
          o.push(L(X(lo), rowy - 4.5, X(lo), rowy + 4.5, col, { "stroke-width": 1.7 }));
          o.push(L(X(hi), rowy - 4.5, X(hi), rowy + 4.5, col, { "stroke-width": 1.7 }));
          o.push(CIR(X(d), rowy, 4.8, col));
        } else {
          var cx = X(d);
          o.push(E("path", { d: "M" + cx + " " + (rowy - 5.4) + " L" + (cx + 5.4) + " " + rowy + " L" + cx + " " + (rowy + 5.4) + " L" + (cx - 5.4) + " " + rowy + " Z", fill: col }));
        }
        o.push(T(X(d) + 10, rowy + 4, (d > 0 ? "+" : "") + d.toFixed(3) + (lo === null ? " ◆" : ""), "val-t", { fill: col }));
      });
    });
    var H = F.arms.length * 2 * rowH + 112;
    o.push(T(0, H - 24, "颜色 = 区间与零的关系：绿=显著更好，红=显著更差，青=区间跨零（分不出来），琥珀=无落盘区间（只有点估计）", "lbl-t sm"));
    o.push(T(0, H - 6, "出处：" + F.src + "　｜　" + F.note, "lbl-t sm", { fill: C.ink4 }));
    el.innerHTML = svgWrap(W, H, o.join(""), "配对 UTMOS 森林图");
  }

  /* ---------------- 8. 声调三口径 ---------------- */
  function chartTone(el) {
    var T2 = D.tone, W = 1000;
    var x0 = 240, x1 = 660, max = 40;
    function X(v) { return x0 + v / max * (x1 - x0); }
    var rowH = 34, o = [];
    var spans = [{ k: "m1", lab: "span −1 帧" }, { k: "m0", lab: "span 0（主口径）" }, { k: "p1", lab: "span +1 帧" }];
    var y = 40, bucketH = 4 * rowH + 46;
    T2.buckets.forEach(function (b) {
      o.push(T(0, y + 4, b.b === "zh" ? "中文 zh" : "混读 cs", "lbl-t b"));
      o.push(T(x1 + 150, y + 4, "v1.1 → v1.2", "lbl-t sm", { fill: C.ink4 }));
      var yy = y + 30;
      spans.forEach(function (sp) {
        var pair = b.spans[sp.k];
        o.push(T(0, yy + 4, sp.lab, "lbl-t sm", { fill: sp.k === "m0" ? C.ink2 : C.ink3 }));
        o.push(L(x0, yy, x1, yy, C.hair));
        o.push(L(X(pair[0]), yy, X(pair[1]), yy, C.gr, { "stroke-width": 3, "stroke-linecap": "round", opacity: .45 }));
        o.push(CIR(X(pair[0]), yy, 5.4, C.ro));
        o.push(CIR(X(pair[1]), yy, 5.4, C.gr));
        o.push(T(x1 + 34, yy + 4, pair[0].toFixed(2) + "%", "val-t", { fill: C.ro }));
        o.push(T(x1 + 92, yy + 4, "→", "lbl-t sm", { fill: C.ink4 }));
        o.push(T(x1 + 112, yy + 4, pair[1].toFixed(2) + "%", "val-t", { fill: C.gr }));
        yy += rowH;
      });
      var ay = yy;
      o.push(T(0, ay + 4, "音频侧（渲染波形）", "lbl-t sm", { fill: C.ink2 }));
      o.push(L(x0, ay, x1, ay, C.hair));
      o.push(L(X(b.audio[0]), ay, X(b.audio[1]), ay, C.gr, { "stroke-width": 3, "stroke-linecap": "round", opacity: .45 }));
      o.push(CIR(X(b.audio[0]), ay, 5.4, C.ro));
      o.push(CIR(X(b.audio[1]), ay, 5.4, C.gr));
      o.push(T(x1 + 34, ay + 4, b.audio[0].toFixed(2) + "%", "val-t", { fill: C.ro }));
      o.push(T(x1 + 92, ay + 4, "→", "lbl-t sm", { fill: C.ink4 }));
      o.push(T(x1 + 112, ay + 4, b.audio[1].toFixed(2) + "%", "val-t", { fill: C.gr }));
      y += bucketH;
    });
    var H = y + 30;
    o.push(T(0, H - 26, "红 = v1.1（基线）　绿 = v1.2（现役）　｜　口径 = 判定时允许的帧偏移；三档同时改善才算真的改善", "lbl-t sm"));
    o.push(T(0, H - 8, "教师自己就把三声读成四声 20–26%，所以这条线修的是「继承来的缺陷」。", "lbl-t sm", { fill: C.ink3 }));
    o.push(T(0, H + 10, "出处：" + T2.src, "lbl-t sm", { fill: C.ink4 }));
    el.innerHTML = svgWrap(W, H + 22, o.join(""), "三声判错率三口径");
  }

  /* ---------------- 9. 四版对比 ---------------- */
  function chartVersions(el) {
    var V = D.versions, T3 = D.teacher, W = 1000, H = 330;
    var o = [];
    var cols = [{ k: "cer", lab: "中文 CER（逐句，%）", max: 12, fmt: function (v) { return v.toFixed(2) + "%"; } },
                { k: "utmos", lab: "UTMOS zh（自然度）", max: 4.6, fmt: function (v) { return v.toFixed(3); } },
                { k: "dtw", lab: "DTW（越低越好）", max: 1.3, fmt: function (v) { return v.toFixed(4); } }];
    var rows = V.map(function (v) { return { nm: v.name, live: v.live, v: v }; });
    rows.push({ nm: "教师", live: false, teacher: true, v: null });
    var gx = 96, gy = 54, gw = 232, gapx = 44, rowH = 30;
    cols.forEach(function (col, ci) {
      var cx = gx + ci * (gw + gapx);
      o.push(T(cx, gy - 16, col.lab, "lbl-t b"));
      o.push(T(cx + gw, gy - 16, "0 → " + col.max, "lbl-t sm", { "text-anchor": "end", fill: C.ink4 }));
      rows.forEach(function (row, i) {
        var yy = gy + i * rowH;
        var isT = row.teacher;
        var v = isT ? (col.k === "cer" ? T3.cer.zh : (col.k === "utmos" ? T3.utmos.zh : null))
                    : (col.k === "cer" ? row.v.cer.zh : (col.k === "utmos" ? row.v.utmos.zh : row.v.dtw));
        if (i === 0) {
          o.push(T(0, yy + 4, row.nm, "lbl-t b", { fill: isT ? C.am : (row.live ? C.gr : C.ink2) }));
        }
        if (v === null || v === undefined) {
          o.push(T(cx + 6, yy + 4, "—", "lbl-t sm", { fill: C.ink4 }));
          o.push(L(cx, yy, cx + gw, yy, C.hair));
          return;
        }
        var w = gw * v / col.max;
        var c = isT ? C.am : (row.live ? C.gr : C.cy);
        o.push(R(cx, yy - 8, Math.max(3, w), 16, c, { rx: 3, opacity: isT ? .85 : .95 }));
        o.push(T(cx + Math.max(3, w) + 7, yy + 4, col.fmt(v), "val-t", { fill: C.ink2 }));
      });
    });
    o.push(T(0, gy + rows.length * rowH + 14, "读法：CER 一路小降、DTW 一路小降（v1.2 比 v1.1 高 0.009，噪声地板 0.12 ⇒ 在散布内）；UTMOS 不是排序器（见第 7 章）。", "lbl-t sm"));
    o.push(T(0, gy + rows.length * rowH + 34, "教师那一行不是「目标分数」，是上限参照：中文 CER 教师 8.84%、UTMOS zh 3.9522。", "lbl-t sm"));
    o.push(T(0, gy + rows.length * rowH + 54, "v1.1.1 与 v1.1 权重逐字节相同（8,462,409 B），差别只在默认关闭的读音前端 ⇒ 表面读音准确率 76.89% → 95.15%。", "lbl-t sm"));
    o.push(T(0, gy + rows.length * rowH + 80, "出处：baseline/*_manifest.json（metrics.g3）· reference/research/v11-g3-result.md · v111-release.md", "lbl-t sm", { fill: C.ink4 }));
    el.innerHTML = svgWrap(W, H, o.join(""), "四版交付物对比");
  }

  /* ---------------- 10. 门禁矩阵 ---------------- */
  function chartGates(el) {
    var G = D.gates, W = 1000, H = 90 + G.length * 56;
    var o = [];
    var y = 52;
    G.forEach(function (g) {
      var col = g.verdict === "pass" ? C.gr : C.am;
      o.push(R(0, y - 16, 6, 44, col, { rx: 3 }));
      o.push(T(20, y, g.id + "　" + g.name, "lbl-t b"));
      o.push(T(20, y + 17, g.scale, "lbl-t sm", { fill: C.ink3 }));
      o.push(T(250, y, g.value, "lbl-t sm", { fill: C.ink2 }));
      o.push(T(250, y + 17, "⚑ " + g.note, "lbl-t sm", { fill: C.ink3 }));
      o.push(T(980, y, g.verdict === "pass" ? "PASS" : "PARTIAL", "val-t", { "text-anchor": "end", fill: col }));
      o.push(L(0, y + 36, 980, y + 36, C.hair));
      y += 56;
    });
    o.push(T(0, y + 6, "两条 PARTIAL 不是模型退步，是门本身定错了：DTW 门（0.60 / 0.40）低于教师的实际水平；声调门用 legacy 口径。", "lbl-t sm"));
    o.push(T(0, y + 26, "出处：ROADMAP §4（数字的唯一权威处）", "lbl-t sm", { fill: C.ink4 }));
    el.innerHTML = svgWrap(W, y + 40, o.join(""), "验收门矩阵");
  }

  /* ---------------- 11. 内存增量 + 瘦身 ---------------- */
  function chartMemory(el) {
    var M = D.memory, W = 1000, H = 452;
    var o = [];
    /* ——— 左：本步内存增量 ——— */
    var lx = 8, barX = 152, barW = 176, rowH = 38, y0 = 84, maxInc = 606;
    var cumX = 414, noteX = 486;
    o.push(T(lx, 34, "① 建会话的每一步内存增量", "lbl-t b"));
    o.push(T(barX, 58, "本步增量", "lbl-t sm", { fill: C.ink4 }));
    o.push(T(cumX, 58, "累计", "lbl-t sm", { fill: C.ink4 }));
    o.push(T(noteX, 58, "主要是什么", "lbl-t sm", { fill: C.ink4 }));
    M.steps.forEach(function (st, i) {
      var y = y0 + i * rowH;
      o.push(T(lx, y + 14, st.k, "lbl-t sm", { fill: C.ink2 }));
      var w = (st.d === 0 ? st.v : st.d) / maxInc * barW;
      if (i === 0) {
        o.push(R(barX, y + 2, Math.max(4, w), 16, C.cy, { rx: 3 }));
      } else {
        o.push(R(barX, y + 2, Math.max(4, w), 16, C.roDim, { rx: 3, class: "grow" }));
        o.push(L(barX + 2, y + 10, barX + Math.max(4, w), y + 10, C.ro, { "stroke-width": 1, opacity: .55 }));
      }
      o.push(T(barX + Math.max(4, w) + 8, y + 14, (i === 0 ? "" : "+") + (i === 0 ? st.v : st.d) + " MB", "val-t", { fill: i === 0 ? C.cy : C.ro }));
      o.push(T(cumX, y + 14, "→ " + st.v + " MB", "val-t", { fill: C.ink2 }));
      o.push(T(noteX, y + 14, st.note, "lbl-t sm", { fill: C.ink3 }));
    });
    var yEnd = y0 + M.steps.length * rowH;
    o.push(T(lx, yEnd + 22, "最贵的一步是「建中文 G2P」：中文字典 ≈270 MB + 英文栈 ≈330 MB。", "lbl-t sm"));
    o.push(T(lx, yEnd + 42, "模型本身只占进程内存约 1%（8.46 MB / 953 MB）⇒ 瓶颈在运行时，不在模型。", "lbl-t sm", { fill: C.ink3 }));

    /* ——— 右：运行时瘦身后的实测 ——— */
    var sx = 640, sbarX = 736, sbarW = 150;
    o.push(T(sx, 34, "② 运行时瘦身后的实测", "lbl-t b"));
    o.push(T(sx, 58, "峰值 RSS", "lbl-t sm", { fill: C.ink4 }));
    o.push(T(992, 58, "首次算音素", "lbl-t sm", { "text-anchor": "end", fill: C.ink4 }));
    M.slim.forEach(function (sm, i) {
      var y = y0 + i * rowH;
      o.push(T(sx, y + 14, sm.k, "lbl-t sm", { fill: i === 0 ? C.ink3 : C.ink2 }));
      o.push(R(sbarX, y + 2, sbarW * sm.mem / 953, 16, i === 0 ? C.ro : C.gr, { rx: 3, opacity: .92, class: "grow" }));
      o.push(T(sbarX + sbarW * sm.mem / 953 + 8, y + 14, sm.mem + " MB", "val-t", { fill: C.ink2 }));
      o.push(T(992, y + 14, (sm.ms / 1000).toFixed(1) + " s", "val-t", { "text-anchor": "end", fill: C.ink3 }));
    });
    o.push(T(sx, yEnd + 22, "A 省 356 MB / 4.6 s；C2 再省 195 MB。", "lbl-t sm", { fill: C.gr }));
    o.push(T(sx, yEnd + 42, "C1（espeak）改英文读音 ⇒ 不作默认。", "lbl-t sm", { fill: C.ink3 }));

    o.push(T(lx, H - 26, "出处：" + M.src, "lbl-t sm", { fill: C.ink4 }));
    el.innerHTML = svgWrap(W, H, o.join(""), "内存增量与运行时瘦身");
  }

  /* ---------------- 12. RTF 与门 ---------------- */
  function chartRTF(el) {
    var V = D.versions.filter(function (v) { return v.rtf; });
    var W = 1000, H = 230;
    var o = [];
    var x0 = 160, gw = 620, max = 80;
    function X(v) { return x0 + v / max * gw; }
    [[25, "1 线程门 ≥25×", C.ro], [40, "2 线程门 ≥40×", C.ro]].forEach(function (g) {
      o.push(L(X(g[0]), 46, X(g[0]), 150, g[2], { "stroke-width": 1.4, "stroke-dasharray": "4 3" }));
      o.push(T(X(g[0]) - 6, 42, g[1], "lbl-t sm", { "text-anchor": "end", fill: g[2] }));
    });
    V.forEach(function (v, i) {
      var y = 66 + i * 34;
      o.push(T(0, y + 4, v.name, "lbl-t b"));
      o.push(R(x0, y - 8, gw * v.rtf.t1 / max, 16, C.cy, { rx: 3, class: "grow" }));
      o.push(T(x0 + gw * v.rtf.t1 / max + 8, y + 4, v.rtf.t1 + "× (1T)", "val-t", { fill: C.cy }));
      o.push(R(x0, y + 10, gw * v.rtf.t2 / max, 8, C.vi, { rx: 3, class: "grow" }));
      o.push(T(x0 + gw * v.rtf.t2 / max + 8, y + 18, v.rtf.t2 + "× (2T)", "val-t", { fill: C.vi }));
    });
    o.push(T(0, 190, "RTF 必须空载测：同一份产物在不同时点/负载下读到 33.2×/35.1×/35.3×，差在散布内 —— 所以不同来源的 RTF 数字不能混用。", "lbl-t sm"));
    o.push(T(0, 210, "出处：baseline/v1.*_manifest.json · metrics.rtf · out/reports/rtf.json", "lbl-t sm", { fill: C.ink4 }));
    el.innerHTML = svgWrap(W, H, o.join(""), "RTF 与门");
  }

  /* ---------------- 13. 时间线 ---------------- */
  function chartTimeline(el) {
    var T4 = D.timeline, W = 1000, rowH = 52;
    var H = 56 + T4.length * rowH + 24;
    var o = [];
    var x0 = 132, spine = 96;
    o.push(L(spine, 46, spine, H - 40, C.hair2, { "stroke-width": 2 }));
    T4.forEach(function (e, i) {
      var y = 62 + i * rowH;
      var c = e.st === "pass" ? C.gr : (e.st === "dead" ? C.ro : C.am);
      o.push(T(x0, y + 4, e.d, "val-t", { fill: C.ink4 }));
      o.push(CIR(spine, y, 6, c, { stroke: C.bg || "var(--bg)", "stroke-width": 2 }));
      o.push(T(x0 + 82, y + 4, e.t, "lbl-t b"));
      o.push(T(x0 + 82, y + 22, e.k, "lbl-t sm", { fill: C.ink3 }));
    });
    o.push(T(0, H - 12, "绿 = 交付 / 口径修正　玫红 = 当夜关掉的线　琥珀 = 在飞或未跑", "lbl-t sm", { fill: C.ink4 }));
    el.innerHTML = svgWrap(W, H, o.join(""), "项目时间线");
  }

  /* ---------------- HTML 型图：判决泳道 ---------------- */
  function chartLanes(el) {
    var Lanes = D.lanes;
    var stMap = { win: ["ok", "有收益"], dead: ["no", "关线"], idle: ["warn", "未跑 / 未开"], };
    var h = '<div class="lanes">';
    Lanes.forEach(function (l) {
      var m = stMap[l.st] || ["grey", l.stText];
      h += '<div class="lane ' + l.st + '">'
        + '<div class="lane-name">' + l.line + '<span class="tag ' + m[0] + '">' + l.stText + '</span></div>'
        + '<div class="lane-did">' + l.did + '</div>'
        + '<div class="lane-key">' + l.key + '<span class="srcp">' + l.src + '</span></div>'
        + '</div>';
    });
    h += '</div>';
    el.innerHTML = h;
  }

  /* ---------------- HTML 型图：负结果表 ---------------- */
  function chartDead(el) {
    var dead = D.dead;
    var h = '<div class="tblwrap"><table class="tbl"><thead><tr><th style="width:30%">方向</th><th>读数 / 为什么封死</th><th style="width:12%">证据状态</th></tr></thead><tbody>';
    dead.forEach(function (d) {
      var tag = d.s === "实测" ? "ok" : (d.s === "未跑" || d.s === "UNKNOWN" ? "warn" : "grey");
      h += '<tr><td class="rowhead">' + d.d + '</td><td>' + d.r + '</td><td><span class="tag ' + tag + '">' + d.s + '</span></td></tr>';
    });
    h += '</tbody></table></div>';
    el.innerHTML = h;
  }

  /* ---------------- HTML 型图：交付版本表 ---------------- */
  function chartVersionTable(el) {
    var V = D.versions;
    var h = '<div class="tblwrap"><table class="tbl"><thead><tr>'
      + '<th>版本</th><th>日期</th><th>改了什么</th><th>体积</th><th>CER zh / en / cs</th><th>UTMOS zh</th><th>DTW</th><th>RTF 1T/2T</th><th>CAM++</th>'
      + '</tr></thead><tbody>';
    V.forEach(function (v) {
      var live = v.live ? ' class="rowhead"' : '';
      h += '<tr' + live + '><td class="rowhead">' + v.name + (v.live ? ' <span class="tag ok">现役</span>' : '') + '</td>'
        + '<td class="n">' + v.date + '</td>'
        + '<td>' + v.change + '</td>'
        + '<td class="n">' + (v.bytes / 1e6).toFixed(2) + ' MB</td>'
        + '<td class="n">' + v.cer.zh.toFixed(2) + ' / ' + v.cer.en.toFixed(2) + ' / ' + v.cer.cs.toFixed(2) + ' %</td>'
        + '<td class="n">' + v.utmos.zh.toFixed(3) + '</td>'
        + '<td class="n">' + (v.dtw === null ? "—" : v.dtw.toFixed(4)) + '</td>'
        + '<td class="n">' + (v.rtf ? v.rtf.t1 + "× / " + v.rtf.t2 + "×" : "—") + '</td>'
        + '<td class="n">' + (v.campp === null ? "—" : v.campp.toFixed(4)) + '</td></tr>';
    });
    h += '<tr><td class="rowhead">教师</td><td class="n">—</td><td>82M 上限参照</td><td class="n">—</td>'
      + '<td class="n">8.84 / 14.60 / 9.22 %</td><td class="n">3.952</td><td class="n">—</td><td class="n">—</td><td class="n">1.000</td></tr>';
    h += '</tbody></table></div>';
    el.innerHTML = h;
  }

  /* ---------------- HTML 型图：术语表 ---------------- */
  function chartGlossary(el) {
    var h = '<div class="glossary">';
    D.glossary.forEach(function (g) {
      h += '<div class="g-item"><div class="g-term">' + g[0] + '</div><div class="g-def">' + g[1] + '</div></div>';
    });
    h += '</div>';
    el.innerHTML = h;
  }

  /* ---------------- HTML 型图：待拍板 ---------------- */
  function chartPending(el) {
    var h = '<div class="pending">';
    D.pending.forEach(function (p) {
      h += '<div class="p-item"><div class="p-q">' + p.q + '<span class="tag ' + (p.st === "建议否" ? "no" : "warn") + '">' + p.st + '</span></div>'
        + '<div class="p-a">' + p.a + '</div></div>';
    });
    h += '</div>';
    el.innerHTML = h;
  }

  /* ---------------- HTML 型图：运行时缺陷 ---------------- */
  function chartRuntime(el) {
    var h = '<div class="runtime-list">';
    D.runtime.forEach(function (r) {
      h += '<div class="r-item"><div class="r-k">' + r.k + (r.done ? ' <span class="tag ok">已修</span>' : ' <span class="tag warn">待处理</span>') + '</div>'
        + '<div class="r-v">' + r.v + '</div><div class="r-f">' + r.fix + '</div></div>';
    });
    h += '</div>';
    el.innerHTML = h;
  }

  /* ---------------- 英雄区：压缩动画 ---------------- */
  function chartHero(el) {
    var W = 1000, H = 300;
    var o = [];
    var stages = [
      {t: "教师", s: "Kokoro 系 · 82M · fp32"},
      {t: "蒸馏", s: "热启动两半 + 双教师语料"},
      {t: "学生", s: "7.885M 参数"},
      {t: "int8", s: "8,462,409 B"},
      {t: "端侧", s: "35.3× 实时 · 中英混读"}
    ];
    var x = 0, y = 62, bw = 168, gap = 26;
    stages.forEach(function (s, i) {
      var c = i === 0 ? C.am : (i === 1 ? C.vi : (i === 4 ? C.gr : C.cy));
      var fill = i === 0 ? C.amDim : (i === 4 ? C.grDim : C.cyDim);
      o.push(R(x, y, bw, 66, fill, { rx: 10 }));
      o.push(T(x + 16, y + 28, s.t, "lbl-t b", { fill: c, "font-size": "15" }));
      o.push(T(x + 16, y + 48, s.s, "lbl-t sm", { fill: C.ink2 }));
      if (i < stages.length - 1) {
        o.push(L(x + bw, y + 33, x + bw + gap - 8, y + 33, C.hair2, { "stroke-width": 1.6, "stroke-dasharray": "3 4" }));
        o.push(E("path", { d: "M" + (x + bw + gap - 8) + " " + (y + 28) + " L" + (x + bw + gap) + " " + (y + 33) + " L" + (x + bw + gap - 8) + " " + (y + 38) + " Z", fill: C.hair2 }));
      }
      x += bw + gap;
    });
    /* ratio */
    o.push(T(0, 210, "体积压到 1/4.1（fp32 34.78 MB → int8 8.46 MB），参数量压到 1/10.4（82M → 7.885M）", "lbl-t"));
    o.push(T(0, 232, "代价：三声读错率一度高达 26.5%，混读会丢英文词 —— 这些是后文要解决的全部问题。", "lbl-t sm", { fill: C.ink3 }));
    o.push(T(0, 274, "口径：int8 只量化权重，Snake 参数保持 fp32；用 ConvSTFT；保留内部张量 /Clip_output_0（否则时间戳静默失效）。", "lbl-t sm", { fill: C.ink4 }));
    el.innerHTML = svgWrap(W, H, o.join(""), "从教师到端侧模型");
  }

  /* ---------------- 注册表 ---------------- */
  var CHARTS = {
    hero: chartHero, budget: chartBudget, ladder: chartLadder, rate: chartRate,
    rulers: chartRulers, power: chartPower, attribution: chartAttribution, shift: chartShift,
    forest: chartForest, tone: chartTone, versions: chartVersions, gates: chartGates,
    memory: chartMemory, rtf: chartRTF, timeline: chartTimeline, lanes: chartLanes,
    dead: chartDead, versionTable: chartVersionTable, glossary: chartGlossary,
    pending: chartPending, runtime: chartRuntime
  };

  /* ---------------- 渲染 + 观察器 ---------------- */
  function renderHost(host) {
    var fn = CHARTS[host.getAttribute("data-chart")];
    if (!fn) { console.warn("unknown chart:", host.getAttribute("data-chart")); return; }
    try { fn(host); }
    catch (e) { console.error("chart failed:", host.getAttribute("data-chart"), e); }
  }

  function renderAll() {
    syncColors();
    document.querySelectorAll("[data-chart]").forEach(function (host) {
      /* 折叠起来的 <details> 里的图先不画：浏览器仍给它留高度，会在页面上留一块空白 */
      var d = host.closest ? host.closest("details") : null;
      if (d && !d.open) { host.innerHTML = ""; return; }
      renderHost(host);
    });
  }

  /* details 展开时再画里面的图，收起时清空以释放高度 */
  function initDetails() {
    document.querySelectorAll("details").forEach(function (d) {
      d.addEventListener("toggle", function () {
        d.querySelectorAll("[data-chart]").forEach(function (host) {
          if (d.open) { syncColors(); renderHost(host); }
          else { host.innerHTML = ""; }
        });
      });
    });
  }

  function observeReveal() {
    var els = document.querySelectorAll(".rv");
    var hosts = document.querySelectorAll("[data-chart]");
    var vh = window.innerHeight;

    /* 直算：元素进入视口就点亮。不依赖观察器的回调时序，
       极端视口（超高窗口 / 截图工具）下也不会有内容停在 opacity:0。 */
    function pass() {
      var H = window.innerHeight;
      els.forEach(function (e) {
        if (e.classList.contains("in")) return;
        var r = e.getBoundingClientRect();
        if (r.top < H * 0.94 && r.bottom > -H * 0.06) e.classList.add("in");
      });
      hosts.forEach(function (h) {
        if (h.classList.contains("in")) return;
        var r = h.getBoundingClientRect();
        if (r.top < H * 0.98 && r.bottom > -H * 0.06) h.classList.add("in");
      });
    }

    var ticking = false;
    function onScroll() {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(function () { pass(); ticking = false; });
    }
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    window.addEventListener("load", onScroll);

    /* 观察器作为加速路径（同一判定，结果一致） */
    if ("IntersectionObserver" in window) {
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          if (en.isIntersecting) { en.target.classList.add("in"); io.unobserve(en.target); }
        });
      }, { rootMargin: "0px 0px -6% 0px", threshold: 0.01 });
      els.forEach(function (e) { io.observe(e); });
      var io2 = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          if (en.isIntersecting) { en.target.classList.add("in"); io2.unobserve(en.target); }
        });
      }, { rootMargin: "0px 0px -2% 0px", threshold: 0.01 });
      hosts.forEach(function (h) { io2.observe(h); });
    }

    /* 兜底：1.2 s 后把已经进入视口的全部点亮 */
    setTimeout(pass, 1200);
    pass();
  }

  function countUp() {
    var els = document.querySelectorAll("[data-count]");
    if (!("IntersectionObserver" in window)) { els.forEach(function (e) { e.textContent = e.getAttribute("data-count"); }); return; }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        io.unobserve(en.target);
        var el = en.target;
        var target = parseFloat(el.getAttribute("data-count"));
        var suffix = el.getAttribute("data-suffix") || "";
        var dec = parseInt(el.getAttribute("data-dec") || "0", 10);
        var t0 = null, dur = 900;
        function step(ts) {
          if (!t0) t0 = ts;
          var p = Math.min(1, (ts - t0) / dur);
          var e2 = 1 - Math.pow(1 - p, 3);
          el.textContent = (target * e2).toFixed(dec) + suffix;
          if (p < 1) requestAnimationFrame(step);
        }
        requestAnimationFrame(step);
      });
    }, { threshold: 0.4 });
    els.forEach(function (e) { io.observe(e); });
  }

  /* ---------------- 章节导航 ---------------- */
  function buildRail() {
    var secs = Array.prototype.slice.call(document.querySelectorAll("section.ch[id]"));
    var rail = document.getElementById("railList");
    if (!rail) return;
    var html = "";
    secs.forEach(function (s) {
      var n = s.getAttribute("data-n") || "";
      var t = s.getAttribute("data-title") || (s.querySelector("h2") ? s.querySelector("h2").textContent.trim() : s.id);
      html += '<a href="#' + s.id + '" data-target="' + s.id + '"><span class="num">' + n + '</span><span>' + t + '</span></a>';
    });
    rail.innerHTML = html;

    var links = {};
    rail.querySelectorAll("a").forEach(function (a) { links[a.getAttribute("data-target")] = a; });

    function update() {
      var best = null, bestTop = -Infinity;
      secs.forEach(function (s) {
        var top = s.getBoundingClientRect().top;
        if (top < 140 && top > bestTop) { bestTop = top; best = s; }
      });
      var active = best ? best.id : (secs[0] && secs[0].id);
      Object.keys(links).forEach(function (k) {
        links[k].classList.toggle("on", k === active);
      });
      var now = document.getElementById("nowTitle");
      if (now && best) {
        now.textContent = (best.getAttribute("data-n") || "") + "　" + (best.getAttribute("data-title") || "");
      }
      var idx = secs.findIndex(function (s) { return s.id === active; });
      if (idx >= 0) {
        Object.keys(links).forEach(function (k) {
          var i = secs.findIndex(function (s) { return s.id === k; });
          links[k].classList.toggle("done", i >= 0 && i < idx);
        });
      }
      var h = document.documentElement.scrollHeight - window.innerHeight;
      var p = h > 0 ? (window.scrollY / h) * 100 : 0;
      var bar = document.getElementById("pbar");
      if (bar) bar.style.width = Math.min(100, p) + "%";
    }
    var ticking = false;
    window.addEventListener("scroll", function () {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(function () { update(); ticking = false; });
    }, { passive: true });
    window.addEventListener("resize", update);
    update();
  }

  /* ---------------- 主题切换 ---------------- */
  function initTheme() {
    var btn = document.getElementById("themeBtn");
    if (!btn) return;
    var saved = null;
    try { saved = localStorage.getItem("rd-theme"); } catch (e) { }
    if (saved) document.documentElement.setAttribute("data-theme", saved);
    function label() {
      var t = document.documentElement.getAttribute("data-theme");
      btn.textContent = t === "paper" ? "◐ 纸" : "◐ 影";
    }
    label();
    btn.addEventListener("click", function () {
      var cur = document.documentElement.getAttribute("data-theme");
      var next = cur === "paper" ? "" : "paper";
      if (next) document.documentElement.setAttribute("data-theme", next);
      else document.documentElement.removeAttribute("data-theme");
      try { localStorage.setItem("rd-theme", next); } catch (e) { }
      label();
      renderAll();
    });
  }

  /* ---------------- 键盘翻章 ---------------- */
  function initKeys() {
    document.addEventListener("keydown", function (e) {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      var tag = (e.target.tagName || "").toLowerCase();
      if (tag === "input" || tag === "textarea") return;
      var secs = Array.prototype.slice.call(document.querySelectorAll("section.ch[id]"));
      var cur = 0, minTop = Infinity;
      secs.forEach(function (s, i) {
        var t = s.getBoundingClientRect().top;
        if (t < 120 && t > minTop) { minTop = t; cur = i; }
      });
      if (e.key === "j" || e.key === "ArrowDown" && e.shiftKey) {
        if (secs[cur + 1]) { e.preventDefault(); secs[cur + 1].scrollIntoView({ behavior: "smooth" }); }
      } else if (e.key === "k" || (e.key === "ArrowUp" && e.shiftKey)) {
        if (secs[cur - 1]) { e.preventDefault(); secs[cur - 1].scrollIntoView({ behavior: "smooth" }); }
      }
    });
  }

  /* ---------------- 悬停提示 ---------------- */
  function initTip() {
    var tip = document.getElementById("tip");
    if (!tip) return;
    document.addEventListener("mouseover", function (e) {
      var t = e.target.closest ? e.target.closest("[data-tip]") : null;
      if (!t) return;
      tip.innerHTML = t.getAttribute("data-tip");
      tip.classList.add("on");
      move(e);
    });
    document.addEventListener("mousemove", function (e) {
      if (tip.classList.contains("on")) move(e);
    });
    document.addEventListener("mouseout", function (e) {
      var t = e.target.closest ? e.target.closest("[data-tip]") : null;
      if (t) tip.classList.remove("on");
    });
    function move(e) {
      var x = e.clientX + 14, y = e.clientY + 16;
      var w = tip.offsetWidth, h = tip.offsetHeight;
      if (x + w > window.innerWidth - 10) x = e.clientX - w - 14;
      if (y + h > window.innerHeight - 10) y = e.clientY - h - 16;
      tip.style.left = Math.max(8, x) + "px";
      tip.style.top = Math.max(8, y) + "px";
    }
  }

  /* ---------------- 启动 ---------------- */
  function jumpToHash() {
    var h = (location.hash || "").replace("#", "");
    if (!h) return;
    var el = document.getElementById(h);
    if (!el) return;
    var prev = document.documentElement.style.scrollBehavior;
    document.documentElement.style.scrollBehavior = "auto";
    el.scrollIntoView({ behavior: "auto", block: "start" });
    window.scrollBy(0, -70);
    document.documentElement.style.scrollBehavior = prev;
  }

  function boot() {
    if (location.search && location.search.indexOf("paper") >= 0) {
      document.documentElement.setAttribute("data-theme", "paper");
    }
    if (location.search && location.search.indexOf("static") >= 0) {
      document.body.classList.add("static");
      document.querySelectorAll("details").forEach(function (d) { d.open = true; });
    }
    initTheme();
    buildRail();
    renderAll();
    jumpToHash();
    observeReveal();
    countUp();
    initKeys();
    initTip();
    initDetails();
    document.body.classList.add("ready");
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
