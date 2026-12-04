// Browser demo glue:
//   * preset buttons  -> phonemes already in sentences.json (Python-computed), synthesised here;
//   * arbitrary text  -> Chinese and/or English G2P (./g2p/g2p.mjs + ./g2p/en_g2p.mjs) imported and
//                        fetched LAZILY on the first click, then both paths go through the SAME
//                        synth code. Chinese text loads the 6.4 MB Mandarin tables; Latin text
//                        loads the 2.6 MB English table; mixed text loads both.
// All graph-facing logic lives in core.mjs so the same code can be verified head-less in Node
// (scripts/build_web_demo.py --verify); the input gates live there too, so the page and the
// verifier refuse English with one implementation.
import {
  idsFromPhonemes, excitationNoise, splitPhonemes, joinPieces, rtf, SAMPLE_RATE, FRAME_HOP,
  checkInputText, checkPhonemes, waveFnv1a, repairPhonemes,
  createAssetLoader, loadGzManifest,
} from './core.mjs';

const $ = (id) => document.getElementById(id);
const status = $('status');

const setStatus = (msg, cls = '', kind = '') => {
  status.textContent = msg;
  status.className = cls;
  status.dataset.kind = kind;
};

// Diagnostics for the browser acceptance check (and devtools): last synthesis facts.
const demo = { loaded: false, g2pReady: false, enReady: false, last: null, errors: 0 };
window.__demo = demo;

let assets = createAssetLoader(null);   // .gz loader; raw mode until boot() finds gz/manifest.json
let session = null, vocab = null, voices = null, sentences = null, audioCtx = null;
let g2pEngine = null, g2pPromise = null, g2pLoadMs = 0;
let enEngine = null, enPromise = null, enLoadMs = 0, enBytes = 0;

// One naming convention for the dictionaries: the page asks for a bare file name ('pinyin_phrases.json'),
// the loader wants the path the build wrote into gz/manifest.json ('g2p/data/pinyin_phrases.json').
const g2pAsset = (name) => assets.fetchAsset('g2p/data/' + name);

// ------------------------------------------------------------------ lazy browser G2P
// Nothing below this line runs on first paint: no import, no fetch. The Mandarin dictionary
// (6.43 MB gzip) and the English table (2.6 MB gzip) only exist on the wire after the user asks
// for arbitrary text -- and only the one the text needs.
async function ensureZhG2P() {
  if (g2pEngine) return g2pEngine;
  if (!g2pPromise) {
    g2pPromise = (async () => {
      const t0 = performance.now();
      const mod = await import('./g2p/g2p.mjs');
      const { engine } = await mod.createG2PBrowser({ fetchAsset: g2pAsset });   // fetch + parse + trie build (prenorm on)
      g2pLoadMs = Math.round(performance.now() - t0);
      g2pEngine = engine;
      demo.g2pReady = true;
      return engine;
    })().catch((e) => { g2pPromise = null; throw e; });
  }
  return g2pPromise;
}

async function ensureEnG2P() {
  if (enEngine) return enEngine;
  if (!enPromise) {
    enPromise = (async () => {
      const t0 = performance.now();
      const mod = await import('./g2p/en_g2p.mjs');
      const built = await mod.createEnG2PBrowser({ fetchAsset: g2pAsset });
      enLoadMs = Math.round(performance.now() - t0);
      enBytes = built.dataBytes;
      enEngine = built.engine;
      demo.enReady = true;
      return enEngine;
    })().catch((e) => { enPromise = null; throw e; });
  }
  return enPromise;
}

const hasHan = (t) => /[\u3400-\u9fff]/.test(t);
const hasLatin = (t) => /[A-Za-z]/.test(t);

function zhVoice() {
  return voices.find((v) => v.startsWith('zf_')) || voices[0];
}

function enVoice() {
  return voices.find((v) => v.startsWith('af_')) || voices[0];
}

// ------------------------------------------------------------------ boot
async function boot() {
  try {
    assets = createAssetLoader(await loadGzManifest());   // no manifest -> raw mode, unchanged
    const [cfg, sents] = await Promise.all([
      fetch('./config.json').then((r) => r.json()),
      fetch('./sentences.json').then((r) => r.json()),
    ]);
    vocab = cfg.vocab; voices = cfg.voices; sentences = sents.sentences;
    $('ver').textContent = `${sents.version} · ${voices.length} 个音色 · ${sents.ort}` + (assets.gzip ? ' · .gz 预压缩' : '');
    const wire = $('wire');
    if (wire) {
      wire.textContent = assets.gzip
        ? '首屏约 10.88 MB（.gz 随页发布，页面自己解压）'
        : '首屏约 10.87 MB（依赖服务端 gzip；裸字节 23.44 MB）';
    }
    setPlayButton('idle');
    $('play').addEventListener('click', togglePlay);

    // ORT resolves the wasm glue relative to whichever script loaded it. Setting './ort/' made it
    // request ./ort/ort/ort-wasm-simd-threaded.mjs (measured in Chrome 2026-11-30); use an
    // absolute URL so the base is unambiguous.
    ort.env.wasm.wasmPaths = new URL('./ort/', document.baseURI).href;
    // Multi-threaded wasm needs SharedArrayBuffer, which needs cross-origin isolation (COOP+COEP on
    // THIS document and on every embedding page). A host that cannot provide it -- plain static
    // hosting, a CDN that strips headers, or an embedder that does not delegate the policy -- must
    // still load: fall back to one thread and report it instead of throwing on session creation.
    const isolated = window.crossOriginIsolated === true;
    const wantThreads = Math.max(1, Math.min(4, Math.floor((navigator.hardwareConcurrency || 2) / 2)));
    ort.env.wasm.numThreads = isolated ? wantThreads : 1;
    demo.isolated = isolated;
    demo.threads = ort.env.wasm.numThreads;
    ort.env.logLevel = 'error';
    if (assets.gzip && assets.files['ort/ort-wasm-simd-threaded.wasm']) {
      // A host that does not compress (HF static Space) would send the 14.85 MB wasm raw. ORT accepts
      // the bytes directly, so decompress here and skip its own fetch entirely.
      ort.env.wasm.wasmBinary = await assets.fetchAsset('ort/ort-wasm-simd-threaded.wasm');
    }

    const t0 = performance.now();
    const graph = assets.gzip ? await assets.fetchAsset('paradee_int8.onnx') : './paradee_int8.onnx';
    session = await ort.InferenceSession.create(graph, {
      executionProviders: ['wasm'],
      graphOptimizationLevel: 'all',
    });
    const loadMs = Math.round(performance.now() - t0);
    demo.loaded = true;
    demo.modelLoadMs = loadMs;
    demo.gzip = assets.gzip;
    const gzNote = assets.gzip ? '，.gz 预压缩' : '';
    const threadNote = isolated
      ? `${ort.env.wasm.numThreads} 线程`
      : '单线程（本页未取得跨源隔离，浏览器不给 SharedArrayBuffer）';
    setStatus(`模型已加载（${loadMs} ms，${threadNote}${gzNote}）。挑一句话，或输入任意中文。`, 'ok');

    const list = $('list');
    for (const s of sentences) {
      const b = document.createElement('button');
      const tag = [s.lang, s.note].filter(Boolean).join(' · ');
      b.innerHTML = `${s.label}<span class="tag">${tag}</span>`;
      b.onclick = () => runPreset(s, b);
      list.appendChild(b);
    }
    $('stats').hidden = false;
    $('go').onclick = () => runText($('go'));
    $('text').addEventListener('keydown', (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') { e.preventDefault(); runText($('go')); }
    });
  } catch (e) {
    setStatus(`加载失败：${e.message}。这个页面要通过 HTTP 打开（wasm 不能用 file://）。`, 'err', 'load');
    console.error(e);
  }
}

// ------------------------------------------------------------------ shared synthesis path
// Both entry points end here: phonemes in, waveform out. Preset and typed text differ only in
// where `ps` came from, so the seam handling / playback / determinism are literally the same code.
async function synthesise(ps, voice, speed) {
  const voiceRow = Math.max(0, voices.indexOf(voice));
  const chunks = splitPhonemes(ps);
  const pieces = [];
  let tokens = 0;
  for (const cp of chunks) {
    const ids = idsFromPhonemes(cp, vocab);
    tokens += ids.length;
    const noise = excitationNoise(cp, voiceRow, speed, ids.length);
    const feed = {
      input_ids: new ort.Tensor('int64', BigInt64Array.from(ids.map(BigInt)), [1, ids.length]),
      speed: new ort.Tensor('float32', Float32Array.from([speed]), [1]),
      noise: new ort.Tensor('float32', noise, [1, noise.length]),
    };
    if (voices.length > 1) {
      feed.voice = new ort.Tensor('int64', BigInt64Array.from([BigInt(voiceRow)]), [1]);
    }
    const out = await session.run(feed);
    const wave = out[session.outputNames[0]].data;          // Float32Array
    pieces.push(wave instanceof Float32Array ? wave : new Float32Array(wave));
  }
  const join = !$('nojoin').checked;
  const merged = joinPieces(pieces, pieces.map(() => true), join);
  return { merged, tokens, chunks: chunks.length };
}

const MODE_LABEL = { zh: '中文', en: '英文', mix: '中英混读' };

function present(merged, tokens, chunks, synthMs, label, phases) {
  const dur = merged.length / SAMPLE_RATE;
  if (phases.mode) {
    $('s-mode').textContent = `${MODE_LABEL[phases.mode] || phases.mode} · ${phases.voice || '—'}`;
  }
  $('s-dict').textContent = phases.dict;
  $('s-g2p').textContent = phases.g2p;
  $('s-ms').textContent = `${Math.round(synthMs)} ms`;
  $('s-tok').textContent = `${tokens} 帧输入`;
  $('s-dur').textContent = `${dur.toFixed(2)} s（${merged.length} 样本 @ ${SAMPLE_RATE} Hz）`;
  $('s-rtf').textContent = `${rtf(merged.length, synthMs).toFixed(1)}×`;
  $('s-chunks').textContent = String(chunks);
  const dropped = phases.dropped || [];
  $('s-dropped').textContent = dropped.length
    ? `${dropped.length} 个（${dropped.join(' ')}）—— 已跳过，其余照常朗读`
    : '无';
  drawWave(merged);
  play(merged);
  const bits = [];
  if (phases.dictLabel) bits.push(`词表 ${phases.dictLabel}`);   // typed text only
  if (phases.g2pMs > 0) bits.push(`G2P ${Math.round(phases.g2pMs)} ms`);
  bits.push(`合成 ${Math.round(synthMs)} ms`);
  if (phases.dropped && phases.dropped.length)
    bits.push(`已跳过 ${phases.dropped.length} 个无法读出的符号（${phases.dropped.join(' ')}）`);
  setStatus(`已播放：${label} · ${bits.join(' · ')}`, 'ok');
  demo.last = {
    label, kind: 'ok', tokens, chunks, samples: merged.length,
    durationS: dur, synthMs: Math.round(synthMs),
    dictMs: Math.round(phases.dictMs || 0), g2pMs: Math.round(phases.g2pMs || 0),
    waveHash: waveFnv1a(merged), audioState: audioCtx ? audioCtx.state : 'none',
    mode: phases.mode || null, voice: phases.voice || null,
    dropped: (phases.dropped || []).slice(),
  };
  return demo.last;
}

function showError(err) {
  demo.errors += 1;
  demo.last = { kind: err.kind || 'error', error: err.message, dictMs: g2pLoadMs || 0 };
  setStatus(err.message, 'err', err.kind || 'error');
}

// ------------------------------------------------------------------ preset sentence
async function runPreset(s, btn) {
  btn.disabled = true;
  try {
    setStatus('合成中…');
    const t0 = performance.now();
    const { merged, tokens, chunks } = await synthesise(s.ps, s.voice, s.speed || 1.0);
    const ms = performance.now() - t0;
    present(merged, tokens, chunks, ms, s.label.replace(/<[^>]+>/g, ''),
            { dict: '—（预置音素）', g2p: '—（预置音素）', dictMs: 0, g2pMs: 0,
              mode: s.lang === 'en' ? 'en' : (s.lang === 'cs' ? 'mix' : 'zh'),
              voice: s.voice, dropped: [] });
  } catch (e) {
    showError({ kind: 'synth', message: `合成失败：${e.message}` });
    console.error(e);
  } finally {
    btn.disabled = false;
  }
}

// ------------------------------------------------------------------ arbitrary Chinese text
async function runText(btn) {
  const gate = checkInputText($('text').value);
  if (!gate.ok) { showError(gate); return; }

  // Which front ends does this text need? Mirrors the runtime: a Mandarin voice for anything with
  // Han characters (English inside is read by the English front end), an English voice otherwise.
  const latin = hasLatin(gate.text), han = hasHan(gate.text);
  const mode = (!han && latin) ? 'en' : 'zh';
  const needEn = latin;                       // zh+en uses the English front end for its Latin runs
  const needZh = mode === 'zh';

  btn.disabled = true;
  try {
    // 1) dictionaries (lazy, once per language)
    let zh = null, en = null;
    const wait = [];
    if (needZh && !demo.g2pReady) wait.push('中文 6.43 MB');
    if (needEn && !demo.enReady) wait.push('英文 2.6 MB');
    setStatus(wait.length ? `正在下载 G2P 词表（首次：${wait.join(' + ')} gzip）…` : '合成中…');
    try {
      const jobs = [];
      if (needZh) jobs.push(ensureZhG2P().then((e) => { zh = e; }));
      if (needEn) jobs.push(ensureEnG2P().then((e) => { en = e; }));
      await Promise.all(jobs);
    } catch (e) {
      console.error(e);
      showError({ kind: 'dict',
        message: `词表加载失败：${e.message}。请确认 out/demo/g2p/ 已由 scripts/build_web_demo.py ` +
                 '完整生成，并且本页是通过 HTTP 打开的。' });
      return;
    }
    // Only the tables that were missing before this click count as load time.
    const loadMs = (needZh && zh && g2pLoadMs && !demo.zhWarm ? g2pLoadMs : 0)
                 + (needEn && en && enLoadMs && !demo.enWarm ? enLoadMs : 0);
    demo.zhWarm = demo.zhWarm || needZh;
    demo.enWarm = demo.enWarm || needEn;

    // 2) text -> phonemes, with the runtime's normalize layer already on (see g2p.mjs PAGE_OPTS)
    //    and the model's alphabet enforced at this one boundary: symbols the front end cannot read
    //    (slash, braces, ©, ★, ...) are dropped and reported, never passed to the ONNX graph.
    let g2pMs = 0;
    let repaired;
    try {
      const g2pFn = mode === 'en' ? (x) => en.g2p(x)
                                  : (x) => zh.g2p(x, (run) => en.g2p(run));
      const tG = performance.now();
      repaired = repairPhonemes(gate.text, g2pFn, vocab);
      g2pMs = performance.now() - tG;
    } catch (e) {
      console.error(e);
      showError({ kind: 'g2p', message: `G2P 失败：${e.message}` });
      return;
    }
    const okPs = checkPhonemes(repaired.phonemes);
    if (!okPs.ok) { showError(okPs); return; }
    if (en && en.stats.miss.length) {
      console.warn('English G2P: no phonemes for', en.stats.miss);
    }

    // 3) phonemes -> waveform (same function the preset buttons use)
    setStatus('合成中…');
    const voice = mode === 'en' ? enVoice() : zhVoice();
    const tS = performance.now();
    const { merged, tokens, chunks } = await synthesise(okPs.phonemes, voice, 1.0);
    const synthMs = performance.now() - tS;
    const label = gate.text.length > 24 ? gate.text.slice(0, 24) + '…' : gate.text;
    const dictNote = loadMs > 0
      ? `${Math.round(loadMs)} ms（${[needZh ? '中文 6.43 MB' : '', needEn ? '英文 2.6 MB' : '']
          .filter(Boolean).join(' + ')}，仅首次）`
      : '0 ms（已缓存）';
    present(merged, tokens, chunks, synthMs, label, {
      dict: dictNote,
      dictLabel: dictNote,
      g2p: `${g2pMs.toFixed(1)} ms`,
      dictMs: loadMs, g2pMs,
      mode, voice,
      dropped: repaired.dropped,
      repairedText: repaired.text !== gate.text ? repaired.text : '',
    });
    demo.last.psLength = okPs.length;
    demo.last.text = gate.text;
    demo.last.mode = mode;
    demo.last.voice = voice;
    demo.last.dropped = repaired.dropped.slice();
    demo.last.enFallback = en ? en.stats.fallback : 0;
    demo.last.enApprox = en ? en.stats.approx : 0;
    demo.last.enMiss = en ? en.stats.miss.slice() : [];
  } catch (e) {
    showError({ kind: 'synth', message: `合成失败：${e.message}` });
    console.error(e);
  } finally {
    btn.disabled = false;
  }
}

// ------------------------------------------------------------------ playback / drawing
let lastWave = null, playing = null;

function setPlayButton(state) {
  const btn = $('play');
  if (!btn) return;
  btn.disabled = !lastWave && state !== 'playing';
  btn.textContent = state === 'playing' ? '■ 停止' : '▶ 播放';
  btn.dataset.state = state || (lastWave ? 'ready' : 'idle');
}

function stopPlayback() {
  if (playing) { try { playing.stop(); } catch (e) { /* already stopped */ } playing = null; }
  setPlayButton(lastWave ? 'ready' : 'idle');
}

function play(x) {
  stopPlayback();
  lastWave = x;
  audioCtx = audioCtx || new AudioContext();
  if (audioCtx.state === 'suspended') audioCtx.resume();
  const buf = audioCtx.createBuffer(1, x.length, SAMPLE_RATE);
  buf.copyToChannel(x, 0);
  const src = audioCtx.createBufferSource();
  src.buffer = buf;
  src.connect(audioCtx.destination);
  src.onended = () => { if (playing === src) { playing = null; setPlayButton(lastWave ? 'ready' : 'idle'); } };
  playing = src;
  src.start();
  setPlayButton('playing');
  return true;
}

function togglePlay() {
  if (playing) { stopPlayback(); return; }
  if (lastWave) play(lastWave);
}

function drawWave(x) {
  const cv = $('wave'), ctx = cv.getContext('2d');
  const { width: W, height: H } = cv;
  ctx.clearRect(0, 0, W, H);
  ctx.strokeStyle = '#eef1f5';
  ctx.beginPath(); ctx.moveTo(0, H / 2); ctx.lineTo(W, H / 2); ctx.stroke();
  ctx.fillStyle = '#2f6f8f';
  const step = Math.max(1, Math.floor(x.length / W));
  let peak = 0;
  for (let i = 0; i < x.length; i++) peak = Math.max(peak, Math.abs(x[i]));
  const scale = (H / 2 - 4) / Math.max(peak, 1e-6);
  for (let px = 0; px < W; px++) {
    let lo = 0, hi = 0;
    const base = px * step;
    for (let k = 0; k < step && base + k < x.length; k++) {
      const v = x[base + k];
      if (v < lo) lo = v; if (v > hi) hi = v;
    }
    ctx.fillRect(px, H / 2 - hi * scale, 1, Math.max(1, (hi - lo) * scale));
  }
}

boot();
