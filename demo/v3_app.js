// ShuoTTS v3.0.0 Pure-Rust WebAssembly Browser Demo controller.

const $ = (id) => document.getElementById(id);
const statusEl = $('status');
const progWrap = $('prog-wrap');
const progBar = $('prog-bar');

const PRESETS = [
  { label: '多音字 + 中英混读', lang: 'zh', text: '你得做个称职的母亲，帮我 check 一下 latency！' },
  { label: '研发日常混读', lang: 'zh', text: '这个 PR 我下午再 review 一下，CI 通过就 merge。' },
  { label: '数字金额与日期', lang: 'zh', text: '订单金额是 12,500 元，2026-08-14 前付清。' },
  { label: '日常普通话', lang: 'zh', text: '今天天气很好，我们一起去公园散步吧。' },
  { label: 'Pure English', lang: 'en', text: 'ShuoTTS runs in thirty megabytes of pure Rust right inside your browser.' },
];

const state = {
  ready: false,
  busy: false,
  reqId: 0,
  lastBlobUrl: null,
  diag: { ready: false, last: null, error: null },
};
window.__v3demo = state.diag;

function setStatus(msg, cls = '') {
  statusEl.textContent = msg;
  statusEl.className = cls;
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

function drawWave(x) {
  const cv = $('wave');
  const ctx = cv.getContext('2d');
  const { width: W, height: H } = cv;
  ctx.clearRect(0, 0, W, H);
  ctx.strokeStyle = '#e4ecea';
  ctx.beginPath(); ctx.moveTo(0, H / 2); ctx.lineTo(W, H / 2); ctx.stroke();
  ctx.fillStyle = '#0b6e61';
  const step = Math.max(1, Math.floor(x.length / W));
  let peak = 0;
  for (let i = 0; i < x.length; i++) peak = Math.max(peak, Math.abs(x[i]));
  const scale = (H / 2 - 4) / Math.max(peak, 1e-6);
  for (let px = 0; px < W; px++) {
    let lo = 0, hi = 0;
    const base = px * step;
    for (let k = 0; k < step && base + k < x.length; k++) {
      const v = x[base + k];
      if (v < lo) lo = v;
      if (v > hi) hi = v;
    }
    ctx.fillRect(px, H / 2 - hi * scale, 1, Math.max(1, (hi - lo) * scale));
  }
}

function detectVoice(text, choice) {
  if (choice && choice !== 'auto') return choice;
  return /[\u3400-\u9fff]/.test(text) ? 'zh' : 'en';
}

const worker = new Worker('./v3_worker.js');

worker.onmessage = (ev) => {
  const m = ev.data;
  if (m.type === 'progress') {
    progWrap.hidden = false;
    if (m.phase === 'wasm') {
      progBar.style.width = '8%';
      setStatus('正在加载纯 Rust WebAssembly 引擎（~986 KB）…');
    } else if (m.phase === 'model') {
      const mb = (m.loaded / 1048576).toFixed(1);
      const totMb = m.total ? (m.total / 1048576).toFixed(1) : '29.9';
      const pct = m.total ? Math.min(96, Math.round((m.loaded / m.total) * 90) + 6) : 50;
      progBar.style.width = `${pct}%`;
      setStatus(`正在下载单文件模型 shuotts_v3.0.bin（${mb} / ${totMb} MiB，浏览器缓存后秒开）…`);
    } else if (m.phase === 'init') {
      progBar.style.width = '98%';
      setStatus('正在初始化 ShuoTTS v3.0.0（g2pO + 4 步 DiT + Vocos）…');
    }
  } else if (m.type === 'ready') {
    state.ready = true;
    state.diag.ready = true;
    state.diag.initMs = m.initMs;
    state.diag.totalLoadMs = m.totalLoadMs;
    progBar.style.width = '100%';
    setTimeout(() => { progWrap.hidden = true; }, 450);
    $('go').disabled = false;
    document.querySelectorAll('#preset-list button').forEach((b) => { b.disabled = false; });
    setStatus(
      `ShuoTTS v3.0.0 已就绪（初始化 ${m.initMs} ms · 零服务器纯浏览器 WASM SIMD128）。输入任意中英文点击合成！`,
      'ok',
    );
  } else if (m.type === 'result') {
    state.busy = false;
    $('go').disabled = false;
    document.querySelectorAll('#preset-list button').forEach((b) => { b.disabled = false; });

    const { pcm, sampleRate, phonemes, synthMs, durS } = m;
    const rtf = synthMs > 0 ? (durS * 1000) / synthMs : 0;
    const blob = encodeWavPcm16(pcm, sampleRate);
    if (state.lastBlobUrl) URL.revokeObjectURL(state.lastBlobUrl);
    state.lastBlobUrl = URL.createObjectURL(blob);

    const player = $('player');
    player.src = state.lastBlobUrl;
    player.hidden = false;
    player.play().catch(() => {});

    const dl = $('dl-wav');
    dl.href = state.lastBlobUrl;
    dl.hidden = false;

    $('stats').hidden = false;
    $('s-ms').textContent = `${Math.round(synthMs)} ms`;
    $('s-dur').textContent = `${durS.toFixed(2)} s（${pcm.length.toLocaleString()} 样本 @ ${sampleRate} Hz）`;
    $('s-rtf').textContent = `${rtf.toFixed(2)}× 实时（浏览器单线程 WASM）`;
    $('s-ps').textContent = phonemes || '—';
    drawWave(pcm);

    let peak = 0;
    for (let i = 0; i < pcm.length; i++) peak = Math.max(peak, Math.abs(pcm[i]));
    state.diag.last = { samples: pcm.length, durS, synthMs: Math.round(synthMs), rtf, peak, phonemes };
    setStatus(`合成完成：${durS.toFixed(2)} s 音频，用时 ${Math.round(synthMs)} ms（${rtf.toFixed(2)}× 实时）。`, 'ok');
  } else if (m.type === 'error') {
    state.busy = false;
    state.diag.error = m.message;
    if (state.ready) {
      $('go').disabled = false;
      document.querySelectorAll('#preset-list button').forEach((b) => { b.disabled = false; });
    }
    setStatus(`错误：${m.message}`, 'err');
  }
};

function runSynth(textOverride = null, voiceOverride = null) {
  if (!state.ready || state.busy) return;
  const text = (textOverride !== null ? textOverride : $('text').value).trim();
  if (!text) {
    setStatus('请输入要合成的中文或英文文本。', 'err');
    return;
  }
  if (text.length > 320) {
    setStatus('单次浏览器演示建议不超过 320 字（本地 CLI 无长度限制）。', 'err');
    return;
  }
  const voice = detectVoice(text, voiceOverride || $('voice').value);
  const speed = parseFloat($('speed').value) || 1.0;
  state.busy = true;
  state.reqId += 1;
  $('go').disabled = true;
  document.querySelectorAll('#preset-list button').forEach((b) => { b.disabled = true; });
  setStatus(`ShuoTTS v3.0.0 正在浏览器中合成（voice=${voice}, speed=${speed.toFixed(2)}×）…`);
  worker.postMessage({ type: 'synth', id: state.reqId, text, voice, speed });
}
window.__runV3Synth = runSynth;

// Build preset chips
const plist = $('preset-list');
for (const p of PRESETS) {
  const b = document.createElement('button');
  b.disabled = true;
  b.innerHTML = `${p.label}<span class="tag">${p.text.slice(0, 26)}${p.text.length > 26 ? '…' : ''}</span>`;
  b.onclick = () => {
    $('text').value = p.text;
    runSynth(p.text, p.lang);
  };
  plist.appendChild(b);
}

$('speed').addEventListener('input', () => {
  $('speed-val').textContent = `${parseFloat($('speed').value).toFixed(2)}×`;
});
$('go').addEventListener('click', () => runSynth());
$('text').addEventListener('keydown', (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
    e.preventDefault();
    runSynth();
  }
});

// Boot WASM + single-file P8M2
worker.postMessage({
  type: 'init',
  wasmUrl: new URL('./shuotts_wasm.wasm', document.baseURI).href,
  modelUrl: new URL('./shuotts_v3.0.bin', document.baseURI).href,
});
