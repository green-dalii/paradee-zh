// ShuoTTS v3.2.0 Pure-Rust WebAssembly Browser Demo controller.
// Supports up to 10,000 characters with chunked streaming progress, Stop control,
// interactive waveform scrub, and ZH/EN UI toggle.

const MAX_CHARS = 10000;
const $ = (id) => document.getElementById(id);
const statusEl = $('status');
const progWrap = $('prog-wrap');
const progBar = $('prog-bar');

let uiLang = 'zh';

const I18N = {
  zh: {
    toggle: 'English',
    pill: '<span class="flow-dots" aria-hidden="true"><i></i><i></i></span>v3.2.0 · 2 步纯 Rust WASM · 29.94 MiB 单文件',
    lead: '真正的 <b>ShuoTTS v3.2.0</b> 直接在你的浏览器里离线运行（<code>shuotts_wasm.wasm</code> 1.00 MB + <code>shuotts_v3.2.bin</code> 29.94 MiB，内嵌泛化 FST + 去捷径 <code>NeuralG2P v3.2</code> + <b>2 步</b>流匹配 DiT + 原版 MIT <code>Vocos-24kHz</code>）。<b>零服务器、零上传、支持最长 10,000 字离线合成（8.73× 实时，可选边算边播）。</b>',
    kpi1: '单文件全包（零外挂词典）',
    kpi2: '纯 Rust WASM 单核（2 步提速）',
    kpi3: '单次支持字数（原生无损播放）',
    kpi4: 'Fair v2 普通话 CER（62.1× CPU）',
    synth_title: '浏览器实时合成（普通话 / 英文 / 中英混读 / 长文）',
    btn_go: '▶ 立即合成',
    btn_stop: '■ 停止',
    lbl_voice: '语言',
    opt_auto: '自动检测（中 / 混读 / 英）',
    opt_zh: '普通话 / 中英混读 (zh)',
    opt_en: '纯英文 (en)',
    lbl_speed: '语速',
    lbl_stream: '边算边播',
    stream_tip: '关闭（默认）：全部合成后以原生无损 WAV 播放，手机端音质最稳；开启：每句合成完即以原生音频接力播放',
    btn_clear: '清空',
    shortcut: 'Ctrl/Cmd + Enter',
    btn_dl: '⬇ 下载 24 kHz WAV',
    st_time: '合成耗时',
    st_dur: '音频时长',
    st_rtf: '浏览器单核速度',
    st_chunks: '分句数',
    ps_toggle: '查看 NeuralG2P v3.2 神经注音输出音素',
    preset_hdr: '快捷试句（点击即用 ShuoTTS v3.2.0 在浏览器实时合成，含长段落与符号/缩写演示）：',
    ab_title: '免等待直接试听：ShuoTTS v3.2.0 对比历史 v1.2.1',
    ab_hint: '模型首次下载期间可直接点击试听。所有样本由本地原生 <code>shuotts</code> CLI 确定性合成（Fair v2 普通话 CER <b>0.88%</b>、混读 CER <b>1.90%</b>、M1 Pro 单核 <b>62.1×</b> 实时）。',
    th_cat: '场景', th_txt: '文本', th_old: '历史 v1.2.1 (8.46 MB)',
    c1: '多音字 + 混读', c1_note: 'v3.2 去捷径 NeuralG2P 专项修复',
    c2: '日常普通话', c3: '会议时间', c4: '数字金额', c5: '研发混读', c6: '指标混读', c7: '纯英文',
    cli_note: '本地原生单核 CLI（62.1× 实时，无字数上限）：',
    links_lbl: '相关入口', lk_guide: '中英七章交互式图解导览', lk_card: 'Hugging Face 模型卡', lk_card_ms: 'ModelScope 模型卡', lk_space: 'Hugging Face 在线试听', lk_space_ms: 'ModelScope 在线试听', lk_repo: 'GitHub 源码与文档',
    foot_note: '引擎：纯 Rust <code>shuotts-wasm</code> v3.2.0（SIMD128，零依赖）· 模型：<code>shuotts_v3.2.bin</code>（29.94 MiB，28.0M INT8，2 步流匹配，Apache-2.0 + MIT Vocos，零 GPL）。',
  },
  en: {
    toggle: '中文',
    pill: '<span class="flow-dots" aria-hidden="true"><i></i><i></i></span>v3.2.0 · 2-Step Pure-Rust WASM · 29.94 MiB Single File',
    lead: 'Real <b>ShuoTTS v3.2.0</b> running 100% locally in your browser (<code>shuotts_wasm.wasm</code> 1.00 MB + <code>shuotts_v3.2.bin</code> 29.94 MiB, with FST TN + shortcut-free <code>NeuralG2P v3.2</code> + <b>2-step</b> Flow-Matching DiT + MIT <code>Vocos-24kHz</code>). <b>No server, no uploads, up to 10,000 chars offline (8.73× RT, optional streaming).</b>',
    kpi1: 'Single file (0 external dicts)',
    kpi2: 'Pure-Rust WASM 1T (2-step)',
    kpi3: 'Max chars (lossless native WAV)',
    kpi4: 'Fair v2 ZH CER (62.1× CPU)',
    synth_title: 'Live Browser Synthesis (Mandarin / English / Code-Switch / Long Text)',
    btn_go: '▶ Synthesize',
    btn_stop: '■ Stop',
    lbl_voice: 'Voice',
    opt_auto: 'Auto-detect (ZH / CS / EN)',
    opt_zh: 'Mandarin / Code-Switch (zh)',
    opt_en: 'Pure English (en)',
    lbl_speed: 'Speed',
    lbl_stream: 'Stream play',
    stream_tip: 'Off (default): renders full lossless 24 kHz WAV for the native <audio> player (best on mobile). On: relays each sentence via native <audio> WAV chunks.',
    btn_clear: 'Clear',
    shortcut: 'Ctrl/Cmd + Enter',
    btn_dl: '⬇ Download 24 kHz WAV',
    st_time: 'Synth time',
    st_dur: 'Audio length',
    st_rtf: 'Browser 1T speed',
    st_chunks: 'Chunks',
    ps_toggle: 'Inspect NeuralG2P v3.2 phonemes',
    preset_hdr: 'Quick presets (click to synthesize live in Chrome — includes symbols, acronyms & 400+ char passage):',
    ab_title: 'Zero-Wait Studio A/B: ShuoTTS v3.2.0 vs Legacy v1.2.1',
    ab_hint: 'Listen immediately while the model downloads. Rendered deterministically by the native <code>shuotts</code> CLI (Fair v2 Mandarin CER <b>0.88%</b>, CS CER <b>1.90%</b>, <b>62.1×</b> RT on 1 M1 Pro core).',
    th_cat: 'Scenario', th_txt: 'Input Text', th_old: 'Legacy v1.2.1 (8.46 MB)',
    c1: 'Polyphone + CS', c1_note: 'Fixed by v3.2 shortcut-free NeuralG2P',
    c2: 'Daily Mandarin', c3: 'Meeting / Time', c4: 'Numbers / Currency', c5: 'Dev Code-Switch', c6: 'Metrics CS', c7: 'Pure English',
    cli_note: 'Native single-core CLI (62.1× RT, unlimited length): ',
    links_lbl: 'Links', lk_guide: '7-Chapter Illustrated Guide', lk_card: 'HF Model Card', lk_card_ms: 'ModelScope Model Card', lk_space: 'HF Space', lk_space_ms: 'ModelScope Studio', lk_repo: 'GitHub Repo & Docs',
    foot_note: 'Engine: pure-Rust <code>shuotts-wasm</code> v3.2.0 (SIMD128, zero deps) · Model: <code>shuotts_v3.2.bin</code> (29.94 MiB, 28.0M INT8, 2-step DiT, Apache-2.0 + MIT Vocos, 0 GPL).',
  },
};

const PRESETS = [
  {
    label: { zh: 'v3.2 符号 + 缩写 + 零上传', en: 'v3.2 Symbols + Acronyms' },
    lang: 'auto',
    text: '网页端只加载 shuotts_wasm.wasm 1.0 MB + shuotts_v3.2.bin，数据零上传，Fair v2 普通话 CER 0.88%，英文 WER 0.62%！',
  },
  {
    label: { zh: '多音字 + 中英混读', en: 'Polyphone + Code-Switch' },
    lang: 'auto',
    text: '你得做个称职的母亲，帮我 check 一下 latency！',
  },
  {
    label: { zh: '分句多音字对比', en: 'Clause Polyphone Contrast' },
    lang: 'zh',
    text: '数据零上传，网络断了还能断点续传，但他更爱读人物自传。',
  },
  {
    label: { zh: '长段落播报（400+ 字）', en: 'Long Passage (400+ chars)' },
    lang: 'auto',
    text: '大家好，欢迎体验 ShuoTTS v3.2.0。这是一段超过四百字的长文测试，用来演示纯 Rust WebAssembly 在浏览器本地分段合成的效果。\n\n过去的端侧语音合成常常让人陷入两难：轻模型背后藏着几百兆的 Python、词典和 BERT，而十亿参数以上的语音大模型又必须依赖昂贵的显卡，遇到复杂数字和金额还可能复读。\n\nShuoTTS v3.2.0 把去捷径纯神经前端 NeuralG2P v3.2、仅需两步的频带渐变流匹配声学模型以及原版 MIT Vocos 声码器全部装进一个 29.9 MiB 文件里。你现在听到的每一句声音，都没有经过任何云端 API，而是直接在当前浏览器标签页里实时算出来的，单核速度高达 8.73 倍实时，即便把几千字的文章粘进来也能边算边播顺畅读完。',
  },
  {
    label: { zh: '数字金额与日期', en: 'Currency & Dates' },
    lang: 'auto',
    text: '订单金额是 12,500 元，优惠后 999.5 元，请在 2026-08-14 前付清。',
  },
  {
    label: { zh: 'Pure English', en: 'Pure English' },
    lang: 'en',
    text: 'ShuoTTS runs in thirty megabytes of pure Rust right inside your browser, with zero Python dependencies and zero cloud calls.',
  },
];

const state = {
  ready: false,
  busy: false,
  reqId: 0,
  lastBlobUrl: null,
  lastPcm: null,
  streamedJobId: 0,
  firstChunkMs: null,
  diag: { ready: false, last: null, error: null },
};
window.__v3demo = state.diag;

// Lossless native <audio> WAV relay queue for optional sentence-level streaming (Issue #18).
// Avoids Web Audio AudioBufferSourceNode 24 kHz -> 48 kHz linear-interpolation aliasing on iOS/mobile
// by routing every chunk through the OS native media pipeline (identical quality to the main player).
const streamAudio = {
  el: null,
  queue: [],
  activeUrl: null,
  playing: false,
  gen: 0,
  silentUrl: null,
  _ensureEl() {
    if (!this.el) {
      this.el = new Audio();
      this.el.preload = 'auto';
    }
    return this.el;
  },
  unlock() {
    const el = this._ensureEl();
    if (!this.silentUrl) {
      this.silentUrl = URL.createObjectURL(encodeWavPcm16(new Float32Array(240), 24000));
    }
    const gen = this.gen;
    el.src = this.silentUrl;
    el.play().then(() => {
      if (this.gen === gen && !this.playing) el.pause();
    }).catch(() => {});
  },
  reset() {
    this.gen += 1;
    this.playing = false;
    if (this.el) {
      this.el.onended = null;
      this.el.onerror = null;
      try { this.el.pause(); } catch (_) {}
      this.el.removeAttribute('src');
      try { this.el.load(); } catch (_) {}
    }
    if (this.activeUrl) {
      URL.revokeObjectURL(this.activeUrl);
      this.activeUrl = null;
    }
    for (const url of this.queue) URL.revokeObjectURL(url);
    this.queue = [];
  },
  enqueue(pcm, sr, pauseMs) {
    if (!pcm || !pcm.length) return;
    const padSamples = pauseMs > 0 ? Math.round((pauseMs / 1000) * sr) : 0;
    let out = pcm;
    if (padSamples > 0) {
      out = new Float32Array(pcm.length + padSamples);
      out.set(pcm, 0);
    }
    const url = URL.createObjectURL(encodeWavPcm16(out, sr));
    this.queue.push(url);
    if (!this.playing) this._playNext();
  },
  _playNext() {
    if (!this.queue.length) {
      this.playing = false;
      return;
    }
    const gen = this.gen;
    const el = this._ensureEl();
    if (this.activeUrl) {
      URL.revokeObjectURL(this.activeUrl);
      this.activeUrl = null;
    }
    const url = this.queue.shift();
    this.activeUrl = url;
    this.playing = true;
    const finish = () => {
      if (this.gen !== gen) return;
      if (this.activeUrl === url) {
        URL.revokeObjectURL(url);
        this.activeUrl = null;
      }
      this._playNext();
    };
    el.onended = finish;
    el.onerror = finish;
    el.src = url;
    el.play().catch(finish);
  },
};

function setStatus(msg, cls = '') {
  statusEl.textContent = msg;
  statusEl.className = cls;
}

function updateCharCounter() {
  const len = $('text').value.length;
  const el = $('char-count');
  el.textContent = `${len.toLocaleString()} / ${MAX_CHARS.toLocaleString()}` + (uiLang === 'zh' ? ' 字' : ' chars');
  el.classList.toggle('warn', len > MAX_CHARS * 0.95);
}

function applyLang(lang) {
  uiLang = lang;
  const d = I18N[lang];
  $('lang-toggle').textContent = d.toggle;
  document.querySelectorAll('[data-i18n]').forEach((el) => {
    const k = el.getAttribute('data-i18n');
    if (d[k] !== undefined) {
      if (el.tagName === 'OPTION' || el.tagName === 'BUTTON' || el.tagName === 'A' || el.tagName === 'SUMMARY') {
        el.textContent = d[k];
      } else {
        el.innerHTML = d[k];
      }
    }
  });
  renderPresets();
  updateCharCounter();
  const sw = $('stream-wrap');
  if (sw && d.stream_tip) sw.title = d.stream_tip;
}

function encodeWavPcm16(samples, sr) {
  const n = samples.length;
  const buf = new ArrayBuffer(44 + n * 2);
  const view = new DataView(buf);
  const writeStr = (off, s) => { for (let i = 0; i < s.length; i++) view.setUint8(off + i, s.charCodeAt(i)); };
  writeStr(0, 'RIFF');
  view.setUint32(4, 36 + n * 2, true);
  writeStr(8, 'WAVE');
  writeStr(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sr, true);
  view.setUint32(28, sr * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, 'data');
  view.setUint32(40, n * 2, true);
  let off = 44;
  for (let i = 0; i < n; i++) {
    const v = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(off, v < 0 ? Math.round(v * 32768) : Math.round(v * 32767), true);
    off += 2;
  }
  return new Blob([buf], { type: 'audio/wav' });
}

function drawWave(x, progressRatio = -1) {
  const cv = $('wave');
  const ctx = cv.getContext('2d');
  const { width: W, height: H } = cv;
  ctx.clearRect(0, 0, W, H);
  ctx.strokeStyle = '#e5eeec';
  ctx.beginPath(); ctx.moveTo(0, H / 2); ctx.lineTo(W, H / 2); ctx.stroke();
  if (!x || !x.length) return;

  const step = Math.max(1, Math.floor(x.length / W));
  let peak = 0;
  for (let i = 0; i < x.length; i++) peak = Math.max(peak, Math.abs(x[i]));
  const scale = (H / 2 - 5) / Math.max(peak, 1e-6);
  const splitPx = progressRatio >= 0 ? Math.floor(progressRatio * W) : -1;

  for (let px = 0; px < W; px++) {
    let lo = 0, hi = 0;
    const base = px * step;
    for (let k = 0; k < step && base + k < x.length; k++) {
      const v = x[base + k];
      if (v < lo) lo = v;
      if (v > hi) hi = v;
    }
    ctx.fillStyle = (splitPx >= 0 && px <= splitPx) ? '#0b6e61' : '#76b5a9';
    ctx.fillRect(px, H / 2 - hi * scale, 1, Math.max(1.5, (hi - lo) * scale));
  }
  if (splitPx >= 0) {
    ctx.fillStyle = '#121c24';
    ctx.fillRect(splitPx, 0, 2, H);
  }
}

function setBusy(isBusy) {
  state.busy = isBusy;
  $('go').disabled = !state.ready || isBusy;
  $('stop').hidden = !isBusy;
  document.querySelectorAll('#preset-list button').forEach((b) => { b.disabled = !state.ready || isBusy; });
}

const worker = new Worker('./v3_worker.js');

worker.onmessage = (ev) => {
  const m = ev.data;
  if (m.type === 'progress') {
    progWrap.hidden = false;
    if (m.phase === 'wasm') {
      progBar.style.width = '8%';
      setStatus(uiLang === 'zh'
        ? '正在加载纯 Rust WebAssembly 引擎（~986 KB）…'
        : 'Loading pure-Rust WebAssembly engine (~986 KB)…');
    } else if (m.phase === 'model') {
      const mb = (m.loaded / 1048576).toFixed(1);
      const totMb = m.total ? (m.total / 1048576).toFixed(1) : '29.9';
      const pct = m.total ? Math.min(96, Math.round((m.loaded / m.total) * 90) + 6) : 50;
      progBar.style.width = `${pct}%`;
      setStatus(uiLang === 'zh'
        ? `正在下载单文件模型 shuotts_v3.2.bin（${mb} / ${totMb} MiB；完成后缓存到本机，下次直接读取）…`
        : `Downloading single-file shuotts_v3.2.bin (${mb} / ${totMb} MiB; saved locally for instant reuse)…`);
    } else if (m.phase === 'cache') {
      progBar.style.width = '95%';
      setStatus(uiLang === 'zh'
        ? '正在从本机持久缓存读取模型（无需重新下载）…'
        : 'Loading the model from the persistent local cache (no re-download)…');
    } else if (m.phase === 'init') {
      progBar.style.width = '98%';
      setStatus(uiLang === 'zh'
        ? '正在初始化 ShuoTTS v3.2.0（NeuralG2P v3.2 + 2 步 DiT + Vocos）…'
        : 'Initializing ShuoTTS v3.2.0 (NeuralG2P v3.2 + 2-step DiT + Vocos)…');
    }
  } else if (m.type === 'ready') {
    state.ready = true;
    state.diag.ready = true;
    state.diag.initMs = m.initMs;
    state.diag.totalLoadMs = m.totalLoadMs;
    state.diag.loadMode = m.loadMode || 'unknown';
    state.diag.cacheHit = !!m.cacheHit;
    state.diag.cacheSaved = !!m.cacheSaved;
    state.diag.cacheWriteMs = m.cacheWriteMs || 0;
    progBar.style.width = '100%';
    setTimeout(() => { progWrap.hidden = true; }, 400);
    setBusy(false);
    const cacheNote = m.cacheHit
      ? (uiLang === 'zh' ? '模型来自本机缓存 · ' : 'model from local cache · ')
      : (m.cacheSaved ? (uiLang === 'zh' ? '模型已缓存到本机 · ' : 'model saved to local cache · ') : '');
    setStatus(uiLang === 'zh'
      ? `ShuoTTS v3.2.0 已就绪（${cacheNote}初始化 ${m.initMs} ms · 本地纯浏览器 2 步 WASM SIMD128）。输入任意中英文或长段落即可合成！`
      : `ShuoTTS v3.2.0 ready (${cacheNote}init ${m.initMs} ms · local 2-step WASM SIMD128). Type or paste up to 10,000 chars!`, 'ok');
  } else if (m.type === 'chunk' || m.type === 'synth_progress') {
    if (m.id !== state.reqId) return;
    progWrap.hidden = false;
    const pct = Math.max(6, Math.round((m.done / m.total) * 100));
    progBar.style.width = `${pct}%`;
    const isStreamChunk = m.type === 'chunk' && m.pcm && m.pcm.length > 0;
    if (isStreamChunk) {
      if (state.firstChunkMs === null) state.firstChunkMs = Math.round(m.elapsedMs);
      state.streamedJobId = m.id;
      streamAudio.enqueue(m.pcm, m.sampleRate || 24000, m.pauseMs || 0);
    }
    const ttfaNote = state.firstChunkMs !== null
      ? (uiLang === 'zh' ? `，首句 ${state.firstChunkMs} ms 已开播` : `, streaming live · TTFA ${state.firstChunkMs} ms`)
      : '';
    if (isStreamChunk || state.streamedJobId === m.id) {
      setStatus(uiLang === 'zh'
        ? `正在边算边播：第 ${m.done} / ${m.total} 句（已生成 ${m.durS.toFixed(1)} s 音频${ttfaNote}）…`
        : `Streaming chunk ${m.done} / ${m.total} (${m.durS.toFixed(1)} s audio${ttfaNote})…`);
    } else {
      setStatus(uiLang === 'zh'
        ? `正在合成：第 ${m.done} / ${m.total} 句（已生成 ${m.durS.toFixed(1)} s 音频）…`
        : `Synthesizing chunk ${m.done} / ${m.total} (${m.durS.toFixed(1)} s audio)…`);
    }
  } else if (m.type === 'cancelled') {
    progWrap.hidden = true;
    streamAudio.reset();
    setBusy(false);
    setStatus(uiLang === 'zh'
      ? `已停止（已完成 ${m.done} / ${m.total} 句）。`
      : `Stopped (${m.done} / ${m.total} chunks completed).`);
  } else if (m.type === 'result') {
    if (m.id !== state.reqId) return;
    progBar.style.width = '100%';
    setTimeout(() => { progWrap.hidden = true; }, 280);
    setBusy(false);

    const { pcm, sampleRate, phonemes, synthMs, durS, chunks } = m;
    const rtf = synthMs > 0 ? (durS * 1000) / synthMs : 0;
    const blob = encodeWavPcm16(pcm, sampleRate);
    if (state.lastBlobUrl) URL.revokeObjectURL(state.lastBlobUrl);
    state.lastBlobUrl = URL.createObjectURL(blob);
    state.lastPcm = pcm;

    $('out-box').hidden = false;
    const player = $('player');
    player.src = state.lastBlobUrl;
    // Only auto-play the <audio> element when not already playing via live Web Audio stream
    if (state.streamedJobId !== m.id) {
      player.play().catch(() => {});
    }
    $('dl-wav').href = state.lastBlobUrl;

    $('s-ms').textContent = synthMs >= 1000 ? `${(synthMs / 1000).toFixed(2)} s` : `${Math.round(synthMs)} ms`;
    $('s-dur').textContent = `${durS.toFixed(2)} s`;
    $('s-rtf').textContent = `${rtf.toFixed(2)}× RT`;
    $('s-chunks').textContent = `${chunks}`;
    $('s-ps').textContent = phonemes || '—';
    drawWave(pcm, 0);

    let peak = 0;
    for (let i = 0; i < pcm.length; i++) peak = Math.max(peak, Math.abs(pcm[i]));
    state.diag.last = {
      samples: pcm.length,
      durS,
      synthMs: Math.round(synthMs),
      ttfaMs: state.firstChunkMs,
      rtf,
      peak,
      phonemes,
      chunks,
    };
    const ttfaStr = state.firstChunkMs !== null
      ? (uiLang === 'zh' ? `，首包 ${state.firstChunkMs} ms` : `, TTFA ${state.firstChunkMs} ms`)
      : '';
    setStatus(uiLang === 'zh'
      ? `合成完成：${durS.toFixed(2)} s 音频（${chunks} 句${ttfaStr}），总耗时 ${Math.round(synthMs)} ms（${rtf.toFixed(2)}× 实时）。`
      : `Done: ${durS.toFixed(2)} s audio (${chunks} chunks${ttfaStr}) in ${Math.round(synthMs)} ms (${rtf.toFixed(2)}× RT).`, 'ok');
  } else if (m.type === 'error') {
    progWrap.hidden = true;
    state.diag.error = m.message;
    setBusy(false);
    setStatus((uiLang === 'zh' ? '错误：' : 'Error: ') + m.message, 'err');
  }
};

function runSynth(textOverride = null, voiceOverride = null) {
  if (!state.ready || state.busy) return;
  const text = (textOverride !== null ? textOverride : $('text').value).trim();
  if (!text) {
    setStatus(uiLang === 'zh' ? '请输入要合成的中文或英文文本。' : 'Please enter text to synthesize.', 'err');
    return;
  }
  if (text.length > MAX_CHARS) {
    setStatus(uiLang === 'zh'
      ? `单次浏览器合成上限为 ${MAX_CHARS.toLocaleString()} 字（当前 ${text.length.toLocaleString()} 字）。如需更长文本可使用本地原生 CLI。`
      : `Browser limit is ${MAX_CHARS.toLocaleString()} chars (currently ${text.length.toLocaleString()}). Use the native CLI for unlimited length.`, 'err');
    return;
  }
  const voice = voiceOverride || $('voice').value || 'auto';
  const speed = parseFloat($('speed').value) || 1.0;
  const streamEnabled = Boolean($('stream-toggle') && $('stream-toggle').checked);
  streamAudio.reset();
  if (streamEnabled) {
    streamAudio.unlock(); // Unlock native <audio> relay inside user click gesture
  }
  const player = $('player');
  if (player && !player.paused) player.pause();
  state.streamedJobId = 0;
  state.firstChunkMs = null;
  setBusy(true);
  state.reqId += 1;
  progWrap.hidden = false;
  progBar.style.width = '12%';
  setStatus(uiLang === 'zh'
    ? `正在用 ShuoTTS v3.2.0 合成（${text.length} 字，语速 ${speed.toFixed(2)}×）…`
    : `Synthesizing with ShuoTTS v3.2.0 (${text.length} chars, ${speed.toFixed(2)}× speed)…`);
  worker.postMessage({ type: 'synth', id: state.reqId, text, voice, speed, stream: streamEnabled });
}
window.__runV3Synth = runSynth;

function renderPresets() {
  const plist = $('preset-list');
  plist.innerHTML = '';
  for (const p of PRESETS) {
    const b = document.createElement('button');
    b.type = 'button';
    b.disabled = !state.ready || state.busy;
    const preview = p.text.replace(/\s+/g, ' ');
    b.innerHTML = `<span class="pt">${p.label[uiLang]}</span><span class="tag">${preview.slice(0, 34)}${preview.length > 34 ? '…' : ''}</span>`;
    b.onclick = () => {
      $('text').value = p.text;
      updateCharCounter();
      runSynth(p.text, p.lang);
    };
    plist.appendChild(b);
  }
}

function setSpeed(val) {
  const v = Math.max(0.8, Math.min(1.35, Number(val)));
  $('speed').value = v.toFixed(2);
  $('speed-val').textContent = `${v.toFixed(2)}×`;
  document.querySelectorAll('.speed-chip').forEach((c) => {
    c.classList.toggle('on', Math.abs(parseFloat(c.dataset.speed) - v) < 0.005);
  });
}

$('speed').addEventListener('input', () => setSpeed($('speed').value));
document.querySelectorAll('.speed-chip').forEach((c) => {
  c.addEventListener('click', () => setSpeed(c.dataset.speed));
});
$('go').addEventListener('click', () => runSynth());
$('stop').addEventListener('click', () => {
  streamAudio.reset();
  if (state.busy) worker.postMessage({ type: 'cancel' });
});
// If user manually hits play on <audio>, stop any ongoing Web Audio stream to avoid overlap
$('player').addEventListener('play', () => {
  streamAudio.reset();
});
$('clear-btn').addEventListener('click', () => {
  $('text').value = '';
  updateCharCounter();
  $('text').focus();
});
$('lang-toggle').addEventListener('click', () => applyLang(uiLang === 'zh' ? 'en' : 'zh'));
$('text').addEventListener('input', updateCharCounter);
$('text').addEventListener('keydown', (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
    e.preventDefault();
    runSynth();
  }
});

// Interactive waveform playhead + click-to-seek
const playerEl = $('player');
playerEl.addEventListener('timeupdate', () => {
  if (state.lastPcm && playerEl.duration > 0) {
    drawWave(state.lastPcm, playerEl.currentTime / playerEl.duration);
  }
});
playerEl.addEventListener('ended', () => {
  if (state.lastPcm) drawWave(state.lastPcm, 1);
});
$('wave').addEventListener('click', (e) => {
  if (!playerEl.duration || !isFinite(playerEl.duration)) return;
  const r = e.currentTarget.getBoundingClientRect();
  const frac = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
  playerEl.currentTime = frac * playerEl.duration;
  if (state.lastPcm) drawWave(state.lastPcm, frac);
});

renderPresets();
updateCharCounter();

// Boot WASM + single-file P8M2
worker.postMessage({
  type: 'init',
  wasmUrl: new URL('./shuotts_wasm.wasm', document.baseURI).href,
  modelUrl: new URL('./shuotts_v3.2.bin', document.baseURI).href,
});
