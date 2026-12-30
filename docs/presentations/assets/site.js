/* ============================================================================
   ShuoTTS v3.0.0 presentations - interactive visualisations & figures
   Vanilla JS, zero external dependencies. Every benchmark figure is drawn from
   window.PD (generated from release/benchmarks/*.json + site_lib.py).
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

  function widthOf(host) {
    var w = host.clientWidth || 720;
    return Math.max(300, Math.min(940, w));
  }

  function tierOf(id) {
    if (id === "v25_native" || id === "v2_native" || id === "ours") { return 0; }
    if (id === "kokoro82m" || id === "piper" || id === "melotts" || id === "primetts21") { return 1; }
    return 2;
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
      var isV3 = s.id === "v25_native";
      var isOurs = tr === 0;
      var isWinner = (v !== null && v !== undefined && Math.abs(v - best) < 1e-9);
      if (isV3) {
        out += rect(0, y - 3, w, barH + 6, "", ' fill="' + css("--accent-soft") + '" opacity="0.72"');
      }
      out += text(6, y + barH / 2 + 4, s.name, "bar-name" + (isOurs ? " ours" : ""));
      out += rect(labelW, y, track, barH, "bar-track", ' fill="' + css("--paper-2") + '"');
      if (v === null || v === undefined) {
        out += '<text x="' + (labelW + 8) + '" y="' + (y + barH / 2 + 4) +
          '" class="na-label">' + esc(t("no_comparable")) + '</text>';
        out += text(w - 4, y + barH / 2 + 4, t("na"), "bar-val", "end");
      } else {
        var len = Math.max(2, track * (v / max));
        var fillCol = isV3 ? css("--accent") : (s.id === "v2_native" ? css("--good") :
          (s.id === "ours" ? "#63a386" : (tr === 2 ? css("--accent-2") : css("--muted"))));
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
      var isV3 = x.id === "v25_native";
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
      '<span><span class="sw" style="background:' + css("--accent") + '"></span>' + esc(t("sizes_model")) + '</span>' +
      '<span><span class="sw" style="background:#94a3b8"></span>' + esc(t("sizes_fe")) + '</span>' +
      '<span><span class="sw" style="background:#dce2e8;border:1px solid #cbd5e1"></span>' + esc(t("sizes_rt")) + '</span>' +
      '<span>' + esc(t("sizes_legend")) + '</span></div>';
  }

  /* ------------------------------ 3Blue1Brown interactive Flow-Matching lab */
  function renderFlowMatch(host) {
    var step = host.__fmStep !== undefined ? host.__fmStep : 4;
    var mode = host.__fmMode || "hsharp"; // "hsharp" or "mse"
    var w = widthOf(host);
    var stacked = w < 620;
    var pw = stacked ? w : Math.floor((w - 22) / 2);
    var ph = 228;

    var ts = [0.0, 0.25, 0.50, 0.75, 1.0];
    var curT = ts[step];

    /* Left SVG: Straight Optimal-Transport trajectory vs Curved Diffusion */
    var lx0 = 36, lx1 = pw - 18, ly0 = 26, ly1 = ph - 34;
    var sx = function (tv) { return lx0 + (lx1 - lx0) * tv; };
    var sy = function (yv) { return ly1 - (ly1 - ly0) * yv; };

    var left = "";
    left += rect(lx0 - 6, ly0 - 10, (lx1 - lx0) + 14, (ly1 - ly0) + 18, "",
      ' fill="' + css("--paper-2") + '" stroke="' + css("--rule") + '" stroke-width="1"');

    // Subtle velocity field vectors
    for (var gx = 0.14; gx <= 0.86; gx += 0.24) {
      for (var gy = 0.18; gy <= 0.84; gy += 0.22) {
        var ax1 = sx(gx), ay1 = sy(gy);
        var ax2 = sx(gx + 0.08), ay2 = sy(gy + (0.62 - gy) * 0.18);
        left += '<line x1="' + ax1.toFixed(1) + '" y1="' + ay1.toFixed(1) +
          '" x2="' + ax2.toFixed(1) + '" y2="' + ay2.toFixed(1) +
          '" stroke="' + css("--accent") + '" stroke-opacity="0.25" stroke-width="1.2"/>';
      }
    }

    // Curved 32-step naive path (dashed slate)
    var cpath = "";
    for (var ci = 0; ci <= 24; ci++) {
      var ct = ci / 24;
      var cy = 0.16 + 0.68 * ct + 0.22 * Math.sin(ct * Math.PI * 1.1) - 0.05 * Math.sin(ct * Math.PI * 5);
      cpath += (ci ? "L" : "M") + sx(ct).toFixed(1) + " " + sy(cy).toFixed(1) + " ";
    }
    left += '<path d="' + cpath + '" fill="none" stroke="' + css("--muted") +
      '" stroke-width="1.5" stroke-dasharray="4 3" opacity="0.65"/>';

    // Straight 4-step path up to current step
    for (var k = 0; k < 4; k++) {
      var x1 = sx(ts[k]), y1 = sy(0.16 + 0.68 * ts[k]);
      var x2 = sx(ts[k + 1]), y2 = sy(0.16 + 0.68 * ts[k + 1]);
      var active = k < step;
      left += '<line x1="' + x1.toFixed(1) + '" y1="' + y1.toFixed(1) +
        '" x2="' + x2.toFixed(1) + '" y2="' + y2.toFixed(1) +
        '" stroke="' + (active ? css("--accent") : css("--rule-2")) +
        '" stroke-width="' + (active ? "2.8" : "1.4") + '" stroke-linecap="round"/>';
    }
    for (var p = 0; p <= 4; p++) {
      var px = sx(ts[p]), py = sy(0.16 + 0.68 * ts[p]);
      var reached = p <= step;
      var isCur = p === step;
      if (isCur) {
        left += '<circle cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) +
          '" r="9" fill="' + css("--accent") + '" opacity="0.20"/>';
      }
      left += '<circle cx="' + px.toFixed(1) + '" cy="' + py.toFixed(1) + '" r="' +
        (isCur ? "5.2" : "3.6") + '" fill="' + (reached ? css("--accent") : css("--paper")) +
        '" stroke="' + css("--accent") + '" stroke-width="1.6"/>';
      left += text(px, ly1 + 18, ts[p].toFixed(2), "axis", "middle",
        isCur ? "font-weight:700;fill:" + css("--accent-ink") : "");
    }
    left += text(lx0, 12, "ODE: x(t+Δt) = x(t) + Δt·v_θ", "tier-lbl");
    left += text(sx(0.02), sy(0.04), "x₀ Noise", "axis", "start");
    left += text(sx(0.98), sy(0.92), "x₁ 100-Mel", "axis", "end", "font-weight:700;fill:" + css("--accent-ink"));

    /* Right SVG: Live Mel Spectrogram emerging from noise (Harmonic-Sharp vs Plain MSE) */
    var cols = 18, rows = 12;
    var rx0 = 12, ry0 = 22, rw = pw - 24, rh = ph - 52;
    var cw = rw / cols, ch = rh / rows;
    var right = text(rx0, 12, (mode === "hsharp" ? t("fm_straight") : t("fm_mse")) +
      " — t = " + curT.toFixed(2), "tier-lbl");

    for (var r = 0; r < rows; r++) {
      for (var c = 0; c < cols; c++) {
        // Deterministic pseudo-random seeded noise per cell
        var seed = Math.sin((r * 12.9898 + c * 78.233) * 43758.5453);
        var noise = (seed - Math.floor(seed));
        // Clean target Mel: crisp harmonic horizontal bands (rows 2, 5, 8, 10) + syllable pause at cols 8-9
        var isPause = (c === 8 || c === 9);
        var isHarm = (r === 2 || r === 5 || r === 8 || r === 10);
        var isNearHarm = (r === 1 || r === 3 || r === 4 || r === 6 || r === 7 || r === 9);
        var target = isPause ? 0.06 : (isHarm ? 0.94 : (mode === "mse" && isNearHarm ? 0.42 : 0.14));
        if (!isPause && isHarm && mode === "mse") { target = 0.68; }
        // Linear interpolation along the Flow-Matching straight path
        var val = (1.0 - curT) * (0.18 + 0.62 * noise) + curT * target;
        var op = Math.max(0.06, Math.min(0.96, val));
        var col = (curT >= 0.5 && isHarm && !isPause) ? css("--accent") :
          (mode === "mse" && curT >= 0.5 ? css("--accent-2") : css("--accent"));
        right += '<rect x="' + (rx0 + c * cw + 1).toFixed(1) + '" y="' + (ry0 + r * ch + 1).toFixed(1) +
          '" width="' + Math.max(1, cw - 2).toFixed(1) + '" height="' + Math.max(1, ch - 2).toFixed(1) +
          '" rx="2" fill="' + col + '" opacity="' + op.toFixed(2) + '"/>';
      }
    }
    right += text(rx0, ry0 + rh + 16, LANG ? "时间帧（93.75 Hz）→  中间为词间停顿" :
      "Time frames (93.75 Hz) →  pause locked in middle", "axis");

    var btns = '<div class="fm-bar">';
    for (var b = 0; b <= 4; b++) {
      btns += '<button type="button" data-fm-step="' + b + '" aria-pressed="' +
        (b === step ? "true" : "false") + '">t=' + ts[b].toFixed(2) + '</button>';
    }
    btns += '<button type="button" data-fm-play="1">' + esc(t("fm_play")) + '</button>';
    btns += '<span class="fm-mode">';
    btns += '<button type="button" data-fm-mode="hsharp" aria-pressed="' +
      (mode === "hsharp" ? "true" : "false") + '">' + esc(t("fm_straight")) + '</button>';
    btns += '<button type="button" data-fm-mode="mse" aria-pressed="' +
      (mode === "mse" ? "true" : "false") + '">' + esc(t("fm_mse")) + '</button>';
    btns += '</span></div>';

    var grid = '<div style="display:grid;grid-template-columns:' + (stacked ? "1fr" : "1fr 1fr") +
      ';gap:18px;align-items:start">' +
      svgBox(pw, ph, left, t("fm_aria")) +
      svgBox(pw, ph, right, t("fm_aria")) + '</div>';

    var noteHtml = '<div class="fm-note" aria-live="polite">' + esc(t("fm_step" + step)) + '</div>';
    host.innerHTML = btns + grid + noteHtml;

    host.querySelectorAll("button[data-fm-step]").forEach(function (el) {
      el.addEventListener("click", function () {
        if (host.__fmTimer) { clearInterval(host.__fmTimer); host.__fmTimer = null; }
        host.__fmStep = parseInt(el.getAttribute("data-fm-step"), 10);
        renderFlowMatch(host);
      });
    });
    host.querySelectorAll("button[data-fm-mode]").forEach(function (el) {
      el.addEventListener("click", function () {
        host.__fmMode = el.getAttribute("data-fm-mode");
        renderFlowMatch(host);
      });
    });
    var playBtn = host.querySelector("button[data-fm-play]");
    if (playBtn) {
      playBtn.addEventListener("click", function () {
        if (host.__fmTimer) { clearInterval(host.__fmTimer); host.__fmTimer = null; }
        host.__fmStep = 0;
        renderFlowMatch(host);
        host.__fmTimer = setInterval(function () {
          if (host.__fmStep >= 4) {
            clearInterval(host.__fmTimer);
            host.__fmTimer = null;
            return;
          }
          host.__fmStep += 1;
          renderFlowMatch(host);
        }, 680);
      });
    }
  }

  /* ------------------------------------------- model vs front end (zh) ---- */
  function renderFrontend(host) {
    var w = widthOf(host);
    var data = PD.systems.map(function (s) {
      return { id: s.id, name: s.name, core: s.zh_core_cer, front: s.zh_front_cer };
    });
    var maxCore = Math.max.apply(null, data.map(function (d) { return d.core || 0; })) * 1.12 || 10;
    var maxFront = 22.0; // visually cap 51.40% outlier so all 12 systems stay readable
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
        var isV3 = d.id === "v25_native";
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
    metrics: renderMetrics,
    sizes: renderSizes,
    flowmatch: renderFlowMatch,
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
