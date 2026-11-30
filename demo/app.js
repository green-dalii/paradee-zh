// Browser demo glue: load the int8 graph with ORT Web (wasm), synthesise the pre-phonemised
// sentences from sentences.json, play them. All graph-facing logic lives in core.mjs so the same
// code can be verified head-less in Node (scripts/build_web_demo.py --verify).
import {
  idsFromPhonemes, excitationNoise, splitPhonemes, joinPieces, rtf, SAMPLE_RATE, FRAME_HOP,
} from './core.mjs';

const $ = (id) => document.getElementById(id);
const status = $('status');

const setStatus = (msg, cls = '') => { status.textContent = msg; status.className = cls; };

let session = null, vocab = null, voices = null, sentences = null, audioCtx = null;

async function boot() {
  try {
    const [cfg, sents] = await Promise.all([
      fetch('./config.json').then((r) => r.json()),
      fetch('./sentences.json').then((r) => r.json()),
    ]);
    vocab = cfg.vocab; voices = cfg.voices; sentences = sents.sentences;
    $('ver').textContent = `${sents.version} · ${voices.length} 个音色 · ${sents.ort}`;

    // ORT resolves the wasm glue relative to whichever script loaded it. Setting './ort/' made it
    // request ./ort/ort/ort-wasm-simd-threaded.mjs (measured in Chrome 2026-11-30); use an
    // absolute URL so the base is unambiguous.
    ort.env.wasm.wasmPaths = new URL('./ort/', document.baseURI).href;
    ort.env.wasm.numThreads = Math.max(1, Math.min(4, Math.floor((navigator.hardwareConcurrency || 2) / 2)));
    ort.env.logLevel = 'error';

    const t0 = performance.now();
    session = await ort.InferenceSession.create('./paradee_int8.onnx', {
      executionProviders: ['wasm'],
      graphOptimizationLevel: 'all',
    });
    const loadMs = Math.round(performance.now() - t0);
    setStatus(`模型已加载（${loadMs} ms，${ort.env.wasm.numThreads} 线程）。挑一句话。`, 'ok');

    const list = $('list');
    for (const s of sentences) {
      const b = document.createElement('button');
      const tag = [s.lang, s.note].filter(Boolean).join(' · ');
      b.innerHTML = `${s.label}<span class="tag">${tag}</span>`;
      b.onclick = () => run(s, b);
      list.appendChild(b);
    }
    $('stats').hidden = false;
  } catch (e) {
    setStatus(`加载失败：${e.message}。这个页面要通过 HTTP 打开（wasm 不能用 file://）。`, 'err');
    console.error(e);
  }
}

async function synth(s) {
  const voiceRow = Math.max(0, voices.indexOf(s.voice));
  const chunks = splitPhonemes(s.ps);
  const pieces = [];
  const lastOfSentence = [];
  let tokens = 0;
  for (const cp of chunks) {
    const ids = idsFromPhonemes(cp, vocab);
    tokens += ids.length;
    const noise = excitationNoise(cp, voiceRow, 1.0, ids.length);
    const feed = {
      input_ids: new ort.Tensor('int64', BigInt64Array.from(ids.map(BigInt)), [1, ids.length]),
      speed: new ort.Tensor('float32', Float32Array.from([s.speed || 1.0]), [1]),
      noise: new ort.Tensor('float32', noise, [1, noise.length]),
    };
    if (voices.length > 1) {
      feed.voice = new ort.Tensor('int64', BigInt64Array.from([BigInt(voiceRow)]), [1]);
    }
    const out = await session.run(feed);
    const wave = out[session.outputNames[0]].data;          // Float32Array
    pieces.push(wave instanceof Float32Array ? wave : new Float32Array(wave));
    lastOfSentence.push(true);                             // one sentence per request here
  }
  const join = !$('nojoin').checked;
  const merged = joinPieces(pieces, lastOfSentence, join);
  return { merged, tokens, chunks: chunks.length };
}

async function run(s, btn) {
  btn.disabled = true;
  try {
    setStatus('合成中…');
    const t0 = performance.now();
    const { merged, tokens, chunks } = await synth(s);
    const ms = performance.now() - t0;

    const dur = merged.length / SAMPLE_RATE;
    $('s-tok').textContent = `${tokens} 帧输入`;
    $('s-ms').textContent = `${Math.round(ms)} ms`;
    $('s-dur').textContent = `${dur.toFixed(2)} s（${merged.length} 样本 @ ${SAMPLE_RATE} Hz）`;
    $('s-rtf').textContent = `${rtf(merged.length, ms).toFixed(1)}×`;
    $('s-chunks').textContent = String(chunks);

    drawWave(merged);
    play(merged);
    setStatus(`已播放：${s.label.replace(/<[^>]+>/g, '')}`, 'ok');
  } catch (e) {
    setStatus(`合成失败：${e.message}`, 'err');
    console.error(e);
  } finally {
    btn.disabled = false;
  }
}

function play(x) {
  audioCtx = audioCtx || new AudioContext();
  const buf = audioCtx.createBuffer(1, x.length, SAMPLE_RATE);
  buf.copyToChannel(x, 0);
  const src = audioCtx.createBufferSource();
  src.buffer = buf;
  src.connect(audioCtx.destination);
  src.start();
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
