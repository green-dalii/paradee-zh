/* ============================================================================
   Paradee-zh presentations - behaviour and figures
   Vanilla JS, no dependencies. Every figure is drawn from window.PD, which is
   generated from release/benchmarks/*.json plus the constants in site_lib.py.
   ========================================================================== */
(function () {
  "use strict";

  var PD = window.PD;
  if (!PD) { return; }

  var NS = "http://www.w3.org/2000/svg";

  /* Language: one markup, two builds. Prose pairs live in PD.ui as
     [english, chinese]; pick the one that matches the document language. */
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

  /* ---------------------------------------------------------------- helpers */
  function widthOf(host) {
    var w = host.clientWidth || 720;
    return Math.max(300, Math.min(940, w));
  }

  function maxOf(rows, key) {
    var m = 0;
    rows.forEach(function (r) {
      var v = r[key];
      if (typeof v === "number" && isFinite(v) && v > m) { m = v; }
    });
    return m;
  }

  /* ------------------------------------------------------------- bar charts
     rows: [{name, value, ours, na}]
     opts: {digits, unit, better, labelW, barH, gap, label} */
  function hbars(rows, opts) {
    var w = opts.width;
    var barH = opts.barH || 24;
    var gap = opts.gap || 14;
    var labelW = opts.labelW || Math.max(96, Math.min(190, w * 0.34));
    var valW = 72;
    var track = w - labelW - valW - 4;
    var max = opts.max || maxOf(rows, "value") || 1;
    var h = rows.length * (barH + gap);
    var out = "";
    rows.forEach(function (r, i) {
      var y = i * (barH + gap);
      out += text(0, y + barH / 2 + 4, r.name, "bar-name" + (r.ours ? " ours" : ""));
      out += rect(labelW, y, track, barH, "bar-track", ' fill="' + css("--paper-2") + '"');
      if (r.na) {
        out += '<text x="' + (labelW + 8) + '" y="' + (y + barH / 2 + 4) +
          '" class="na-label">' + esc(t("no_comparable")) + '</text>';
        out += text(w - 4, y + barH / 2 + 4, t("na"), "bar-val", "end");
      } else {
        var len = track * (r.value / max);
        out += rect(labelW, y, len, barH, "bar" + (r.ours ? " ours" : ""));
        out += text(w - 4, y + barH / 2 + 4,
          fmt(r.value, opts.digits) + (opts.unit || ""), "bar-val", "end");
      }
    });
    return svgBox(w, h - gap + 4, out, opts.label || "bar chart");
  }

  /* --------------------------------------------------------------- metrics */
  /* Names and notes come from PD.ui (site_lib.UI), so a chart axis and the caption
     under it are the same string in both languages. Only the numeric handling is here. */
  var METRICS = {
    zh_cer: { unit: " %", digits: 2, better: "lower" },
    en_wer: { unit: " %", digits: 2, better: "lower" },
    cs_cer: { unit: " %", digits: 2, better: "lower" },
    cs_recall: { unit: "", digits: 3, better: "higher" },
    utmos_zh: { unit: "", digits: 2, better: "higher" },
    utmos_en: { unit: "", digits: 2, better: "higher" },
    rtf: { unit: "x", digits: 1, better: "higher" },
    rss_mb: { unit: " MB", digits: 0, better: "lower" },
    weights_mib: { unit: " MiB", digits: 1, better: "lower" },
    params_m: { unit: " M", digits: 2, better: "lower" }
  };

  var METRIC_ORDER = ["zh_cer", "en_wer", "cs_cer", "cs_recall", "rtf", "rss_mb", "weights_mib", "utmos_zh", "utmos_en", "params_m"];

  function renderMetrics(host) {
    var state = host.__metric || "zh_cer";
    var spec = METRICS[state];
    var rows = PD.systems.map(function (s) {
      var v = s[state];
      return {
        name: s.name, value: (v === undefined ? null : v),
        ours: s.id === "v25_native" || s.id === "v2_native" || s.id === "ours", na: v === null || v === undefined
      };
    });
    var ctrl = '<div class="seg" role="group" aria-label="' + esc(t("choose_metric")) + '">';
    METRIC_ORDER.forEach(function (k) {
      ctrl += '<button type="button" data-metric="' + k + '" aria-pressed="' +
        (k === state ? "true" : "false") + '">' + esc(t("label." + k)) + "</button>";
    });
    ctrl += "</div>";
    var head = '<div class="chart-status" aria-live="polite">' + esc(t("label." + state)) + " - " +
      esc(t(spec.better === "lower" ? "better_lower" : "better_higher")) + " - " +
      esc(t("note." + state)) + "</div>";
    host.innerHTML = ctrl + head +
      hbars(rows, { width: widthOf(host), digits: spec.digits, unit: spec.unit, label: spec.label });
    host.querySelectorAll("button[data-metric]").forEach(function (b) {
      b.addEventListener("click", function () {
        host.__metric = b.getAttribute("data-metric");
        renderMetrics(host);
      });
    });
  }

  /* ------------------------------------------------- sizes, stacked bars --- */
  function renderSizes(host) {
    var w = widthOf(host);
    var labelW = Math.max(86, Math.min(170, w * 0.26));
    var valW = 82;
    var track = w - labelW - valW - 4;
    var barH = 28, gap = 14;
    var max = Math.max.apply(null, PD.systems.map(function (x) { return x.install_mib; }));
    var out = "";
    PD.systems.forEach(function (x, i) {
      var y = i * (barH + gap);
      var isOurs = x.id === "v25_native" || x.id === "v2_native" || x.id === "ours";
      out += text(0, y + barH / 2 + 4, x.name, "bar-name" + (isOurs ? " ours" : ""));
      out += rect(labelW, y, track * (x.install_mib / max), barH,
        "bar" + (isOurs ? " ours" : ""));
      out += text(w - 4, y + barH / 2 + 4, fmt(x.install_mib, 0) + " MiB", "bar-val", "end");
    });
    host.innerHTML = svgBox(w, PD.systems.length * (barH + gap) - gap, out,
      t("sizes_aria")) +
      '<div class="legend"><span>' + esc(t("sizes_legend")) + '</span></div>';
  }

  /* ------------------------------------------- model vs front end (zh) ---- */
  function renderFrontend(host) {
    var w = widthOf(host);
    var data = [
      { id: "v25_native", core: 0.98, front: 1.00 },
      { id: "v2_native", core: 1.91, front: 0.68 },
      { id: "ours", core: 1.58, front: 0.59 },
      { id: "kokoro82m", core: 1.13, front: 6.63 },
      { id: "piper", core: 8.46, front: 17.04 },
      { id: "melotts", core: 3.86, front: 14.68 },
      { id: "primetts21", core: 7.65, front: 13.24 }
    ];
    var names = {};
    PD.systems.forEach(function (s) { names[s.id] = s.name; });
    var labelW = Math.max(96, Math.min(200, w * 0.32));
    var valW = 62;
    var track = w - labelW - valW - 4;
    var groups = [
      { key: "core", title: t("frontend_core"), color: "--accent", max: 9.6 },
      { key: "front", title: t("frontend_front"), color: "--accent-2", max: 18.4 }
    ];
    var rowH = 27, headH = 26;
    var h = groups.length * (headH + data.length * rowH) + 8;
    var out = "";
    var y = 0;
    groups.forEach(function (g) {
      out += text(0, y + 14, g.title.toUpperCase(), "axis");
      y += headH;
      data.forEach(function (d) {
        var len = track * (d[g.key] / g.max);
        var isOurs = d.id === "v25_native" || d.id === "v2_native" || d.id === "ours";
        out += text(0, y + 17, names[d.id], "bar-name" + (isOurs ? " ours" : ""));
        out += rect(labelW, y + 6, len, 15, "", ' fill="' + css(g.color) + '" opacity="0.9"');
        out += text(w - 4, y + 18, fmt(d[g.key], 2) + " %", "bar-val", "end");
        y += rowH;
      });
      y += 8;
    });
    host.innerHTML = svgBox(w, h, out, t("frontend_aria")) +
      '<div class="legend"><span>' + esc(t("frontend_legend")) + '</span></div>';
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
      '<span><span class="sw" style="background:' + css("--accent") + '"></span>' +
      esc(t("eval_better")) + '</span>' +
      '<span><span class="sw" style="background:' + css("--accent-2") + '"></span>' +
      esc(t("eval_worse")) + '</span>' +
      '<span>' + esc(t("eval_legend")) + '</span></div>';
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
      out += text(x + len / 2, 28 + barH / 2 + 5, (c.sentences / 1000) + "k", "bar-val",
        "middle");
      x += len;
    });
    out += text(0, 96, t("corpus_hours"), "bar-name");
    x = 0;
    PD.corpus.forEach(function (c) {
      var len = w * (c.hours / hours);
      out += rect(x, 108, len, barH, "", ' fill="' + c.color + '" opacity="0.85"');
      out += text(x + len / 2, 108 + barH / 2 + 5, c.hours.toFixed(2) + " h", "bar-val",
        "middle");
      x += len;
    });
    var legend = '<div class="legend">';
    PD.corpus.forEach(function (c) {
      legend += '<span><span class="sw" style="background:' + c.color + '"></span>'
        + esc(lt(c.bucket)) + "</span>";
    });
    legend += "</div>";
    host.innerHTML = svgBox(w, 152, out, t("corpus_aria")) + legend;
  }

  /* ------------------------------------------------- additive fig styles -- */
  var FILLS = {};

  function fill(name) {
    if (FILLS[name]) { return FILLS[name]; }
    FILLS[name] = css(name);
    return FILLS[name];
  }

  function refreshFills() { FILLS = {}; }

  /* ------------------------------------------------------------ stages ---- */
  function renderStages(host) {
    var w = widthOf(host);
    var rows = PD.stages.filter(function (s) { return s.steps > 0; });
    var labelW = Math.max(120, Math.min(220, w * 0.32));
    var track = w - labelW - 70;
    var max = Math.max.apply(null, rows.map(function (s) { return s.steps; }));
    var barH = 26, gap = 16;
    var out = "";
    rows.forEach(function (s, i) {
      var y = i * (barH + gap);
      out += text(0, y + barH / 2 + 4, lt(s.name), "bar-name");
      out += rect(labelW, y, track * (s.steps / max), barH, "bar");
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
    out += '<path d="' + path + '" fill="none" stroke="' + css("--accent") + '" stroke-width="2"/>';
    pts.forEach(function (p, i) {
      out += '<circle cx="' + X(p.gap_ms) + '" cy="' + Y(p.mos) + '" r="4.5" fill="'
        + css("--accent") + '"/>';
      var anchor = i === 0 ? "start" : (i === pts.length - 1 ? "end" : "middle");
      var dx = i === 0 ? 6 : (i === pts.length - 1 ? -6 : 0);
      out += text(X(p.gap_ms) + dx, Y(p.mos) - 12, p.mos.toFixed(4), "bar-val", anchor);
      out += text(X(p.gap_ms) + dx, padT + innerH + 20, String(p.gap_ms), "axis", anchor);
    });
    out += text(padL - 8, padT - 6, t("silence_y"), "axis", "end");
    out += text(padL - 8, padT + innerH + 38, t("silence_x"), "axis", "start");
    host.innerHTML = svgBox(w, 176, out, t("silence_aria"));
  }

  /* ------------------------------------------------------------- boot ----- */
  var RENDERERS = {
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

  /* reflow on resize, debounced */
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
      refreshFills();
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

  /* fade the chapter nav when it is scrolled horizontally (mobile affordance) */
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
