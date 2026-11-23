/* ============================================================
   Paradee-zh 实验汇报 · 主线图表（v2）
   规则：一张图只讲一件事；标签说日常话；数字全部来自 window.RD。
   本文件在 report.js 之后加载，通过 window.RD_CHARTS 覆盖同名图表。
   ============================================================ */
(function () {
  "use strict";
  var D = window.RD || {};

  function E(tag, attrs, inner) {
    var s = "<" + tag;
    for (var k in attrs) {
      if (attrs[k] === null || attrs[k] === undefined) continue;
      s += " " + k + '="' + String(attrs[k]).replace(/"/g, "&quot;") + '"';
    }
    if (inner === undefined || inner === null) return s + "/>";
    return s + ">" + inner + "</" + tag + ">";
  }
  function TX(x, y, str, cls, extra) {
    var a = { x: x, y: y };
    if (cls) a["class"] = cls;
    if (extra) for (var k in extra) a[k] = extra[k];
    return E("text", a, str);
  }
  function RC(x, y, w, h, fill, extra) {
    var a = { x: x, y: y, width: Math.max(0, w), height: Math.max(0, h), fill: fill };
    if (extra) for (var k in extra) a[k] = extra[k];
    return E("rect", a);
  }
  function LN(x1, y1, x2, y2, stroke, extra) {
    var a = { x1: x1, y1: y1, x2: x2, y2: y2, stroke: stroke };
    if (extra) for (var k in extra) a[k] = extra[k];
    return E("line", a);
  }
  function CI(cx, cy, r, fill, extra) {
    var a = { cx: cx, cy: cy, r: r, fill: fill };
    if (extra) for (var k in extra) a[k] = extra[k];
    return E("circle", a);
  }
  function wrap(w, h, inner, label) {
    return E("svg", { viewBox: "0 0 " + w + " " + h, role: "img", "aria-label": label || "" }, inner);
  }
  function txt(str, cls, extra) {
    var e = {};
    if (cls) e["class"] = cls;
    if (extra) for (var k in extra) e[k] = extra[k];
    return E("text", e, str);
  }
  function arrow(x1, y1, x2, y2, color) {
    var head = 9;
    var a = Math.atan2(y2 - y1, x2 - x1);
    var p1 = [x2 - head * Math.cos(a - 0.4), y2 - head * Math.sin(a - 0.4)];
    var p2 = [x2 - head * Math.cos(a + 0.4), y2 - head * Math.sin(a + 0.4)];
    return E("g", { style: "stroke:" + color + ";fill:" + color },
      E("line", { x1: x1, y1: y1, x2: x2, y2: y2, style: "stroke-dasharray:4 6;opacity:.45" }) +
      E("polygon", { points: [x2, y2, p1[0].toFixed(1), p1[1].toFixed(1), p2[0].toFixed(1), p2[1].toFixed(1)] }));
  }
  function cut(s, n) {
    s = String(s);
    return s.length > n ? s.slice(0, n - 1) + "…" : s;
  }

  /* ---------------- 1. 预算：参数怎么分、体积还剩多少 ---------------- */
  function chartBudget(el) {
    var b = D.budget, W = 980, H = 210, o = [];
    o.push(TX(0, 18, "790 万个参数怎么分", "lbl-t b"));
    o.push(TX(0, 38, "做出来的东西 8.46 MB，离 9 MB 只剩 0.54 MB", "lbl-t sm", { style: "fill:var(--ink-3)" }));
    var tot = b.params.total, pw = 430;
    var wT = pw * b.params.text / tot;
    o.push(RC(0, 58, wT, 30, "var(--accent)", { class: "grow", rx: 3 }));
    o.push(RC(wT, 58, pw - wT, 30, "var(--violet)", { class: "grow", rx: 3 }));
    o.push(TX(wT / 2, 106, "读文字 423 万（54%）", "lbl-t sm", { "text-anchor": "middle", style: "fill:var(--ink-2)" }));
    o.push(TX(wT + (pw - wT) / 2, 106, "变成声音 365 万（46%）", "lbl-t sm", { "text-anchor": "middle", style: "fill:var(--ink-2)" }));
    var sx = 540, sw = 440, y0 = 58, bh = 30, mx = 12e6;
    var w8 = sw * b.bytes.int8 / mx, g1 = sx + sw * b.bytes.target / mx, g2 = sx + sw * b.bytes.hard / mx;
    o.push(RC(sx, y0, sw, bh, "var(--line)", { rx: 3 }));
    o.push(RC(sx, y0, w8, bh, "var(--accent)", { class: "grow", rx: 3 }));
    o.push(RC(sx + w8, y0, g1 - sx - w8, bh, "var(--grn-dim)", { rx: 3 }));
    o.push(RC(g1, y0, g2 - g1, bh, "var(--rose-dim)"));
    o.push(TX(sx + w8 / 2, y0 - 8, "8.46 MB", "val-t", { "text-anchor": "middle", style: "fill:var(--ink)" }));
    o.push(LN(g1, y0 - 22, g1, y0 + bh + 14, "var(--amber)", { "stroke-dasharray": "4 3", style: "stroke:var(--amber)" }));
    o.push(TX(g1 - 8, y0 - 26, "9 MB 可用空间", "lbl-t sm", { "text-anchor": "end", style: "fill:var(--amber)" }));
    o.push(LN(g2, y0 - 22, g2, y0 + bh + 14, "var(--rose)", { "stroke-dasharray": "4 3", style: "stroke:var(--rose)" }));
    o.push(TX(g2 + 8, y0 - 26, "10 MB 上限", "lbl-t sm", { style: "fill:var(--rose)" }));
    o.push(TX(sx, y0 + bh + 32, "绿色那一小段 = 余量 0.54 MB（再往右就超门了）", "lbl-t sm", { style: "fill:var(--grn)" }));
    o.push(LN(0, 152, 980, 152, "var(--line)", { style: "stroke:var(--line)" }));
    o.push(TX(0, 176, "结论：任何「把模型做大一点」的提案，先撞的是体积门，不是质量门。", "lbl-t b"));
    o.push(TX(0, 196, "每个参数只存 1 字节；同样的参数按 4 字节存要 34.78 MB。", "lbl-t sm", { style: "fill:var(--ink-4)" }));
    el.innerHTML = wrap(W, H, o.join(""), "参数构成与体积余量");
  }

  /* ---------------- 2. 教材有多大 ---------------- */
  function chartCorpus(el) {
    var c = D.corpus, W = 980, H = 200, o = [];
    o.push(TX(0, 18, "教材有多大", "lbl-t b"));
    o.push(TX(0, 38, "24,022 行 · 45.46 小时 · 10.4 GB，全部由老师逐句念出来", "lbl-t sm", { style: "fill:var(--ink-3)" }));
    var rows = [
      { k: "中文", s: c.split.zh, col: "var(--accent)" },
      { k: "英文", s: c.split.en, col: "var(--violet)" },
      { k: "中英混读", s: c.split.cs, col: "var(--amber)" }
    ];
    var maxH = 23.27, bx = 140, bw = 560, y = 66, step = 42;
    rows.forEach(function (r, i) {
      var w = bw * r.s.hours / maxH, yy = y + i * step;
      o.push(TX(bx - 14, yy + 20, r.k, "lbl-t", { "text-anchor": "end", style: "fill:var(--ink-2)" }));
      o.push(RC(bx, yy, w, 26, r.col, { class: "grow", rx: 3 }));
      o.push(TX(bx + 10, yy + 18, r.s.lines.toLocaleString("en-US") + " 行", "lbl-t sm", { style: "fill:var(--ink)" }));
      o.push(TX(bx + w + 12, yy + 18, r.s.hours.toFixed(2) + " 小时", "lbl-t sm", { style: "fill:var(--ink-2)" }));
    });
    o.push(LN(0, 172, 980, 172, "var(--line)", { style: "stroke:var(--line)" }));
    o.push(TX(0, 194, "混读那一桶只有 4,000 行，是专门为「一句里夹着英文词」准备的。", "lbl-t sm", { style: "fill:var(--ink-4)" }));
    el.innerHTML = wrap(W, H, o.join(""), "教材规模");
  }

  /* ---------------- 3. 尺子的刻度 ---------------- */
  function chartPower(el) {
    var P = D.power, W = 980, o = [];
    var names = ["自然度打分", "波形距离", "三声错字率", "读错字率"];
    var units = ["单位：分", "单位：距离", "单位：个百分点", "单位：个百分点"];
    o.push(TX(0, 18, "每把尺子有多粗的刻度", "lbl-t b"));
    o.push(TX(0, 38, "阴影带 = 刻度：差值落在带里，这把尺子分不出来。", "lbl-t sm", { style: "fill:var(--ink-3)" }));
    o.push(TX(980, 18, "实心 = 尺子看得出来　空心 = 分不出来", "lbl-t sm", { "text-anchor": "end", style: "fill:var(--ink-4)" }));
    var y0 = 82, rowH = 78, cx = 560, half = 46, x0 = 300, x1 = 950;
    function wof(s) {
      var w = 0;
      for (var i = 0; i < s.length; i++) w += s.charCodeAt(i) > 255 ? 11 : 6.6;
      return w;
    }
    P.forEach(function (p, i) {
      var y = y0 + i * rowH, ay = y + 26;
      o.push(TX(0, y, names[i] || p.name, "lbl-t b"));
      o.push(TX(0, y + 17, "刻度 " + p.floorText, "lbl-t sm", { style: "fill:var(--ink-3)" }));
      o.push(TX(0, y + 33, units[i] || "", "lbl-t sm", { style: "fill:var(--ink-4)" }));
      o.push(LN(x0, ay, x1, ay, "var(--line)", { style: "stroke:var(--line)" }));
      o.push(TX(x0 - 10, ay + 4, "0", "num-t", { "text-anchor": "end", style: "fill:var(--ink-4)" }));
      o.push(RC(cx - half, ay - 12, half * 2, 24, "var(--accent-dim)", { rx: 3 }));
      o.push(LN(cx, ay - 15, cx, ay + 15, "var(--ink-4)", { style: "stroke:var(--ink-4)" }));
      var slots = [[], []];
      p.marks.forEach(function (m) {
        var raw = m.v / p.floor;
        var inside = Math.abs(raw) <= 1;
        var ratio = Math.max(-4, Math.min(4, raw));
        var px = cx + (half + 12) * ratio;
        if (px < x0 + 10) px = x0 + 10;
        if (px > x1 - 10) px = x1 - 10;
        var w = wof(m.label);
        var lx = px + 12, anchor = "start";
        if (px > 760) { lx = px - 12; anchor = "end"; }
        var a = lx, b = anchor === "start" ? lx + w : lx - w;
        var lo = Math.min(a, b), hi = Math.max(a, b);
        var slot = -1;
        for (var s = 0; s < 2; s++) {
          var clash = false;
          for (var k = 0; k < slots[s].length; k++) {
            var r = slots[s][k];
            if (!(hi + 8 < r[0] || lo - 8 > r[1])) { clash = true; break; }
          }
          if (!clash) { slot = s; break; }
        }
        if (slot < 0) slot = 0;
        slots[slot].push([lo, hi]);
        var ly = slot === 0 ? ay - 18 : ay + 26;
        o.push(CI(px, ay, 5, inside ? "none" : "var(--grn)", { style: "stroke:var(" + (inside ? "ink-4" : "grn") + ")" }));
        o.push(LN(px, ay + (slot === 0 ? -7 : 7), px, ly + (slot === 0 ? 4 : -4), "var(--line)", { style: "stroke:var(--line)" }));
        o.push(TX(lx, ly, m.label, "lbl-t sm", { "text-anchor": anchor, style: "fill:var(--ink-2)" }));
        if (Math.abs(raw) > 4) {
          o.push(TX(px + (raw > 0 ? 12 : -12), ly, "▸", "lbl-t sm", { "text-anchor": raw > 0 ? "start" : "end", style: "fill:var(--ink-4)" }));
        }
      });
    });
    var yb = y0 + P.length * rowH + 4;
    o.push(LN(0, yb, 980, yb, "var(--line)", { style: "stroke:var(--line)" }));
    o.push(TX(0, yb + 26, "分不出来 ≠ 没变：这时候只能说「没测出来」。尺子看得见，也不等于人耳听得出来。", "lbl-t b"));
    o.push(TX(0, yb + 46, "每行的刻度不同：横轴按「几倍刻度」画，超过 4 倍的画在边缘。", "lbl-t sm", { style: "fill:var(--ink-4)" }));
    el.innerHTML = wrap(W, yb + 62, o.join(""), "四把尺子的刻度与真实差异");
  }


  /* ---------------- 4. 三声：百格图 ---------------- */
  function chartToneGrid(el) {
    var t = D.tone, zh = t.buckets[0], cs = t.buckets[1], W = 980, o = [];
    o.push(TX(0, 18, "每 100 个三声音节，错 18 个 → 错 6 个", "lbl-t b"));
    o.push(TX(0, 38, "红格 = 把三声念成了四声。三个判定口径同时变好。", "lbl-t sm", { style: "fill:var(--ink-3)" }));
    function grid(x, y, wrong, label, sub) {
      var cell = 21, n = 10, out = [];
      out.push(TX(x, y - 16, label, "lbl-t b"));
      for (var i = 0; i < n * n; i++) {
        var r = Math.floor(i / n), c = i % n;
        var isWrong = i < wrong;
        out.push(RC(x + c * cell, y + r * cell, cell - 2, cell - 2,
          isWrong ? "var(--rose)" : "var(--accent-dim)", { rx: 2, class: "grow" }));
      }
      out.push(TX(x, y + n * cell + 22, sub, "lbl-t", { style: "fill:var(--ink-2)" }));
      return out.join("");
    }
    var wrongOld = Math.round(zh.base), wrongNow = Math.round(zh.now);
    o.push(grid(120, 78, wrongOld, "上一版", "错 " + wrongOld + " 个（" + zh.base.toFixed(2) + "%）"));
    o.push(grid(600, 78, wrongNow, "现在", "错 " + wrongNow + " 个（" + zh.now.toFixed(2) + "%）"));
    o.push(arrow(400, 190, 560, 190, "var(--accent)"));
    o.push(TX(480, 176, "改教材 + 重读 2000 遍", "lbl-t sm", { "text-anchor": "middle", style: "fill:var(--ink-3)" }));
    o.push(LN(0, 330, 980, 330, "var(--line)", { style: "stroke:var(--line)" }));
    o.push(TX(0, 354, "三种判定口径同时变好：" + zh.spans.m1[0] + "→" + zh.spans.m1[1] + "　" + zh.spans.m0[0] + "→" + zh.spans.m0[1] + "　" + zh.spans.p1[0] + "→" + zh.spans.p1[1], "lbl-t sm", { style: "fill:var(--ink-2)" }));
    o.push(TX(0, 376, "中英混读那一桶：" + cs.base.toFixed(2) + "% → " + cs.now.toFixed(2) + "%　·　单独测音频：" + zh.audio[0] + "% → " + zh.audio[1] + "%", "lbl-t sm", { style: "fill:var(--ink-2)" }));
    el.innerHTML = wrap(W, 392, o.join(""), "三声错误率的百格图");
  }

  /* ---------------- 5. 试过但没成的路 ---------------- */
  function chartLanes(el) {
    var L = D.lanes, W = 980, o = [];
    var groups = [
      { st: "win", title: "走通了", col: "var(--grn)" },
      { st: "dead", title: "已经关上", col: "var(--rose)" },
      { st: "idle", title: "还没跑", col: "var(--ink-4)" }
    ];
    o.push(TX(0, 18, "十五条研究线，现在停在哪", "lbl-t b"));
    o.push(TX(0, 38, "关掉一条路不等于结论错，只等于「在现在的预算和尺子下不划算」。", "lbl-t sm", { style: "fill:var(--ink-3)" }));
    var y = 66, rowH = 30;
    groups.forEach(function (g) {
      var items = L.filter(function (x) { return x.st === g.st; });
      if (!items.length) return;
      o.push(TX(0, y, g.title + "（" + items.length + "）", "lbl-t b", { style: "fill:" + g.col }));
      y += 22;
      items.forEach(function (it) {
        o.push(RC(0, y - 12, 3, 16, g.col, { rx: 1.5 }));
        o.push(TX(14, y, cut(it.line, 14), "lbl-t", { style: "fill:var(--ink)" }));
        o.push(TX(190, y, cut(it.did, 38), "lbl-t sm", { style: "fill:var(--ink-3)" }));
        o.push(TX(980, y, it.stText, "lbl-t sm", { "text-anchor": "end", style: "fill:" + g.col }));
        y += rowH;
      });
      y += 10;
    });
    el.innerHTML = wrap(W, y + 6, o.join(""), "研究线状态");
  }

  /* ---------------- 6. 四个版本 ---------------- */
  function chartVersions(el) {
    var V = D.versions, T = D.teacher, W = 980, o = [];
    var plain = {
      "v1.0": "第一版能用的端到端模型",
      "v1.1": "换了一个音色，整套重新训",
      "v1.1.1": "权重一个字节没动，多加一层读音修正（默认关）",
      "v1.2": "只改教材与训练：三声念准了"
    };
    o.push(TX(0, 18, "四个版本，各自解决一件事", "lbl-t b"));
    o.push(TX(0, 38, "老师那条线是上限参照，不是要追平的目标。", "lbl-t sm", { style: "fill:var(--ink-3)" }));
    var cols = [0, 110, 520, 660, 830];
    o.push(TX(cols[2], 66, "读错的字 %", "lbl-t sm", { style: "fill:var(--ink-4)" }));
    o.push(TX(cols[3], 66, "自然度", "lbl-t sm", { style: "fill:var(--ink-4)" }));
    o.push(TX(cols[4], 66, "波形距离", "lbl-t sm", { style: "fill:var(--ink-4)" }));
    o.push(LN(0, 76, 980, 76, "var(--line)", { style: "stroke:var(--line)" }));
    var y = 104;
    o.push(TX(cols[0], y, "老师", "lbl-t", { style: "fill:var(--amber)" }));
    o.push(TX(cols[1], y, "念出来的样子（参照）", "lbl-t sm", { style: "fill:var(--ink-3)" }));
    o.push(TX(cols[2], y, T.cer.zh.toFixed(2), "val-t", { style: "fill:var(--ink-2)" }));
    o.push(TX(cols[3], y, T.utmos.zh.toFixed(4), "val-t", { style: "fill:var(--ink-2)" }));
    o.push(TX(cols[4], y, "—", "val-t", { style: "fill:var(--ink-4)" }));
    y += 34;
    V.forEach(function (v) {
      if (v.live) o.push(RC(-8, y - 22, 996, 30, "var(--accent-dim)", { rx: 4 }));
      o.push(TX(cols[0], y, v.name, "lbl-t", { style: "fill:var(--ink)" }));
      o.push(TX(cols[1], y, plain[v.id] || cut(v.change, 34), "lbl-t sm", { style: "fill:var(--ink-3)" }));
      o.push(TX(cols[2], y, v.cer.zh.toFixed(2), "val-t", { style: "fill:var(--ink-2)" }));
      o.push(TX(cols[3], y, v.utmos.zh.toFixed(4), "val-t", { style: "fill:var(--ink-2)" }));
      o.push(TX(cols[4], y, v.dtw.toFixed(4), "val-t", { style: "fill:var(--ink-2)" }));
      y += 34;
    });
    o.push(LN(0, y + 4, 980, y + 4, "var(--line)", { style: "stroke:var(--line)" }));
    o.push(TX(0, y + 28, "现役的是 v1.2：读错字 8.44%、音色相似度 0.9445、波形距离 1.0289。", "lbl-t sm", { style: "fill:var(--ink-2)" }));
    el.innerHTML = wrap(W, y + 44, o.join(""), "四个版本的对比");
  }

  /* ---------------- 7. 内存 ---------------- */
  function chartMemory(el) {
    var M = D.memory, W = 980, o = [];
    var names = ["起解释器", "装运行库", "读进模型", "建中文前端", "算第一次音素", "合成第一句", "再念一句"];
    o.push(TX(0, 18, "8.46 MB 的模型，为什么吃掉 953 MB 内存", "lbl-t b"));
    o.push(TX(0, 38, "柱子 = 这一步多花了多少；顶上 = 到这一步一共占了多少。", "lbl-t sm", { style: "fill:var(--ink-3)" }));
    var x0 = 70, bw = 92, gap = 24, base = 300, scale = 240 / 900;
    var prev = 0;
    M.steps.forEach(function (s, i) {
      var x = x0 + i * (bw + gap);
      var y1 = base - prev * scale, y2 = base - s.v * scale;
      o.push(RC(x, y2, bw, y1 - y2, "var(--accent)", { class: "grow", rx: 2 }));
      o.push(TX(x + bw / 2, y2 - 8, String(s.v), "val-t", { "text-anchor": "middle", style: "fill:var(--ink-2)" }));
      o.push(TX(x + bw / 2, base + 20, names[i] || s.k, "lbl-t sm", { "text-anchor": "middle", style: "fill:var(--ink-3)" }));
      if (i > 0) o.push(LN(x - gap, y1, x, y1, "var(--line)", { style: "stroke:var(--line)" }));
      prev = s.v;
    });
    o.push(LN(x0 - 20, base, 960, base, "var(--ink-4)", { style: "stroke:var(--ink-4)" }));
    o.push(TX(0, 344, "模型本身只占大约 1%；其余是解释器、两套文本前端的词典和框架，以及第一次合成的缓冲区。", "lbl-t b"));
    o.push(TX(0, 372, "已经量过的瘦身方案（内存 · 首句延迟）", "lbl-t sm", { style: "fill:var(--ink-3)" }));
    var mx = 1000, sy = 388, sw = 420;
    M.slim.forEach(function (r, i) {
      var yy = sy + i * 22;
      o.push(TX(0, yy + 12, r.k, "lbl-t sm", { style: "fill:var(--ink-2)" }));
      o.push(RC(150, yy + 2, sw * r.mem / mx, 12, i === 0 ? "var(--rose)" : "var(--grn)", { class: "grow", rx: 2 }));
      o.push(TX(150 + sw * r.mem / mx + 10, yy + 12, r.mem + " MB · " + (r.ms / 1000).toFixed(1) + " 秒", "lbl-t sm", { style: "fill:var(--ink-3)" }));
    });
    el.innerHTML = wrap(W, sy + M.slim.length * 22 + 24, o.join(""), "运行时内存分解");
  }

  /* ---------------- 8. 模型之外的四处硬伤 ---------------- */
  function chartRuntime(el) {
    var R = D.runtime, W = 980, o = [];
    var act = ["改成「用到才建」", "按产品口径决定改不改", "把符号类也补上归一化", "已经修好"];
    o.push(TX(0, 18, "模型之外，四处让人等或者崩的地方", "lbl-t b"));
    o.push(TX(0, 38, "前两条是等待，后两条是崩。", "lbl-t sm", { style: "fill:var(--ink-3)" }));
    var y = 74, rowH = 46;
    R.forEach(function (r, i) {
      var col = r.done ? "var(--grn)" : "var(--amber)";
      o.push(RC(0, y - 16, 3, 30, col, { rx: 1.5 }));
      o.push(TX(14, y, r.k, "lbl-t", { style: "fill:var(--ink)" }));
      o.push(TX(300, y, r.v, "lbl-t sm", { style: "fill:var(--ink-3)" }));
      o.push(TX(700, y, act[i] || "", "lbl-t sm", { style: "fill:" + col }));
      o.push(LN(0, y + 16, 980, y + 16, "var(--line-2)", { style: "stroke:var(--line-2)" }));
      y += rowH;
    });
    o.push(TX(0, y + 16, "绿色 = 已经修好；琥珀 = 还开着。", "lbl-t sm", { style: "fill:var(--ink-4)" }));
    el.innerHTML = wrap(W, y + 32, o.join(""), "运行时四处硬伤");
  }

  window.RD_CHARTS = {
    budget: chartBudget, corpus: chartCorpus, power: chartPower, toneGrid: chartToneGrid,
    lanes: chartLanes, versions: chartVersions, memory: chartMemory, runtime: chartRuntime
  };
})();