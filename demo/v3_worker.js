// Web Worker running the pure-Rust ShuoTTS v3.2.0 engine (`shuotts_wasm.wasm`) on `shuotts_v3.2.bin`.
// Zero ONNX Runtime, zero external dictionaries, zero Python, zero server.
// Supports long multi-paragraph documents (up to 10,000 chars) via chunk-by-chunk synthesis,
// live progress events, and clean mid-run cancellation.

let wasm = null;
let ready = false;
let sampleRate = 24000;
let activeJobId = 0;
let cancelledJobId = 0;

// Identity of the static model shipped next to this worker. build_v3_space.py
// asserts that these two constants match the file it assembles, so the cache
// name below is a true model-revision key.
const MODEL_BYTES = 31392412;
const MODEL_SHA256 = 'd82f3ffc6a8a39b54bceae60b941079149a5a412147be9c55cd87f4cbf8e2125';
const MODEL_CACHE_PREFIX = 'shuotts-model-';
const MODEL_CACHE = MODEL_CACHE_PREFIX + MODEL_SHA256.slice(0, 16);

const enc = new TextEncoder();
const dec = new TextDecoder('utf-8');

function readStr(ptr, len) {
  if (!ptr || !len) return '';
  return dec.decode(new Uint8Array(wasm.memory.buffer, ptr, len));
}

function getLastError() {
  const ptr = wasm.shuotts_last_error_ptr();
  const len = wasm.shuotts_last_error_len();
  return readStr(ptr, len) || 'unknown WASM error';
}

async function fetchWithProgress(url, onProgress) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status} fetching ${url}`);
  const total = Number(res.headers.get('content-length') || 0);
  if (!res.body) {
    const buf = new Uint8Array(await res.arrayBuffer());
    onProgress(buf.length, total || buf.length);
    return buf;
  }
  const reader = res.body.getReader();
  const chunks = [];
  let loaded = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    loaded += value.length;
    onProgress(loaded, total || loaded);
  }
  const out = new Uint8Array(loaded);
  let off = 0;
  for (const c of chunks) {
    out.set(c, off);
    off += c.length;
  }
  return out;
}

function modelCacheKey(modelUrl) {
  return new URL(modelUrl, self.location.href).href;
}

async function readCachedModel(modelUrl) {
  if (typeof caches === 'undefined') return null;
  const key = modelCacheKey(modelUrl);
  try {
    const cache = await caches.open(MODEL_CACHE);
    const hit = await cache.match(key);
    if (!hit) return null;
    const bytes = new Uint8Array(await hit.arrayBuffer());
    if (bytes.byteLength !== MODEL_BYTES) {
      await cache.delete(key);
      return null;
    }
    return bytes;
  } catch (_) {
    return null;
  }
}

async function writeCachedModel(modelUrl, modelBytes) {
  if (typeof caches === 'undefined' || modelBytes.byteLength !== MODEL_BYTES) return false;
  try {
    const cache = await caches.open(MODEL_CACHE);
    await cache.put(modelCacheKey(modelUrl), new Response(modelBytes, {
      headers: {
        'Content-Type': 'application/octet-stream',
        'X-Shuotts-Model-Sha256': MODEL_SHA256,
      },
    }));
  } catch (_) {
    return false;
  }
  try {
    // A newer model revision uses a new cache name; keep only the current one.
    const names = await caches.keys();
    await Promise.all(names
      .filter((n) => n.startsWith(MODEL_CACHE_PREFIX) && n !== MODEL_CACHE)
      .map((n) => caches.delete(n)));
  } catch (_) {}
  return true;
}

async function initEngine(wasmUrl, modelUrl) {
  const t0 = performance.now();
  self.postMessage({ type: 'progress', phase: 'wasm', loaded: 0, total: 0 });
  const wasmBytes = await fetchWithProgress(wasmUrl, () => {});
  const { instance } = await WebAssembly.instantiate(wasmBytes, {});
  wasm = instance.exports;
  sampleRate = wasm.shuotts_sample_rate();

  const reportModel = (loaded, total) => {
    self.postMessage({ type: 'progress', phase: 'model', loaded, total });
  };
  let modelBytes = null;
  let loadMode = 'stream';
  let cacheHit = false;
  const cached = await readCachedModel(modelUrl);
  if (cached) {
    modelBytes = cached;
    loadMode = 'cache';
    cacheHit = true;
    self.postMessage({ type: 'progress', phase: 'cache', loaded: modelBytes.length, total: MODEL_BYTES });
  } else {
    modelBytes = await fetchWithProgress(modelUrl, reportModel);
  }
  if (!modelBytes || modelBytes.byteLength !== MODEL_BYTES) {
    throw new Error('unexpected model size: ' + (modelBytes ? modelBytes.byteLength : 0));
  }

  self.postMessage({ type: 'progress', phase: 'init', loaded: modelBytes.length, total: modelBytes.length });
  const tInit = performance.now();
  const mPtr = wasm.wasm_alloc(modelBytes.length);
  new Uint8Array(wasm.memory.buffer, mPtr, modelBytes.length).set(modelBytes);
  const rc = wasm.shuotts_init(mPtr, modelBytes.length);
  wasm.wasm_dealloc(mPtr, modelBytes.length);
  if (rc !== 0) {
    throw new Error(`shuotts_init failed: ${getLastError()}`);
  }
  let cacheSaved = false;
  let cacheWriteMs = 0;
  if (!cacheHit) {
    const tWrite = performance.now();
    cacheSaved = await writeCachedModel(modelUrl, modelBytes);
    cacheWriteMs = Math.round(performance.now() - tWrite);
  }
  ready = true;
  self.postMessage({
    type: 'ready',
    sampleRate,
    modelBytes: modelBytes.length,
    initMs: Math.round(performance.now() - tInit),
    totalLoadMs: Math.round(performance.now() - t0),
    loadMode,
    cacheHit,
    cacheSaved,
    cacheWriteMs,
  });
}

// Split long text into natural sentence chunks with paragraph markers so multi-paragraph
// passages report smooth chunk-by-chunk progress and stay safely within the model's window.
function splitIntoChunks(rawText) {
  const paras = rawText.replace(/\r\n/g, '\n').split(/\n+/).map((p) => p.trim()).filter(Boolean);
  const chunks = [];

  for (let pi = 0; pi < paras.length; pi++) {
    const para = paras[pi];
    const sents = [];
    let buf = '';
    for (let i = 0; i < para.length; i++) {
      const ch = para[i];
      buf += ch;
      const isDotEnd = ch === '.' && (i + 1 >= para.length || !/[A-Za-z0-9]/.test(para[i + 1]));
      const isEnd = isDotEnd || /[。！？；;!?…]/.test(ch);
      if (isEnd) {
        const s = buf.trim();
        if (s) sents.push(s);
        buf = '';
      }
    }
    if (buf.trim()) sents.push(buf.trim());

    for (let si = 0; si < sents.length; si++) {
      const sent = sents[si];
      // Further break unusually long comma-only sentences so each WASM step stays snappy
      const subParts = splitLongRun(sent);
      for (let ki = 0; ki < subParts.length; ki++) {
        const isLastInPara = si === sents.length - 1 && ki === subParts.length - 1;
        const pauseMs = (isLastInPara && pi < paras.length - 1) ? 260 : 130;
        chunks.push({ text: subParts[ki], pauseMs });
      }
    }
  }
  return chunks;
}

function charWeight(ch) {
  return /[\u3400-\u9fff\uf900-\ufaff]/.test(ch) ? 3 : 1;
}

function splitLongRun(sent) {
  const MAX_W = 180; // ~60 CJK chars or ~180 ASCII chars
  let totalW = 0;
  for (const ch of sent) totalW += charWeight(ch);
  if (totalW <= MAX_W + 45) return [sent];

  const chars = Array.from(sent);
  const out = [];
  let start = 0;
  while (start < chars.length) {
    let w = 0;
    let end = start;
    let lastSoft = -1;
    let lastSpace = -1;
    while (end < chars.length && w < MAX_W) {
      const c = chars[end];
      w += charWeight(c);
      if (/[，,、：:—–]/.test(c)) lastSoft = end + 1;
      else if (/\s/.test(c)) lastSpace = end + 1;
      end += 1;
    }
    let cut = end;
    if (end < chars.length) {
      if (lastSoft > start + 8) cut = lastSoft;
      else if (lastSpace > start + 8) cut = lastSpace;
    }
    const piece = chars.slice(start, cut).join('').trim();
    if (piece) out.push(piece);
    start = cut;
    while (start < chars.length && /\s/.test(chars[start])) start += 1;
  }
  return out;
}

function synthOneChunk(text, voice, speed) {
  const tBytes = enc.encode(text);
  const vBytes = enc.encode(voice || 'zh');
  const tPtr = wasm.wasm_alloc(tBytes.length);
  const vPtr = wasm.wasm_alloc(vBytes.length);
  new Uint8Array(wasm.memory.buffer, tPtr, tBytes.length).set(tBytes);
  new Uint8Array(wasm.memory.buffer, vPtr, vBytes.length).set(vBytes);

  const n = wasm.shuotts_synth_pcm(tPtr, tBytes.length, vPtr, vBytes.length, speed);
  wasm.wasm_dealloc(tPtr, tBytes.length);
  wasm.wasm_dealloc(vPtr, vBytes.length);

  if (n < 0) {
    throw new Error(getLastError());
  }
  const pcmPtr = wasm.shuotts_pcm_ptr();
  const pcmLen = wasm.shuotts_pcm_len();
  const pcm = new Float32Array(wasm.memory.buffer, pcmPtr, pcmLen).slice();
  const psPtr = wasm.shuotts_phonemes_ptr();
  const psLen = wasm.shuotts_phonemes_len();
  const phonemes = readStr(psPtr, psLen);
  return { pcm, phonemes };
}

function joinWithPauses(parts, pausesMs, sr) {
  let total = 0;
  for (let i = 0; i < parts.length; i++) {
    total += parts[i].length;
    if (i < parts.length - 1) total += Math.round((pausesMs[i] / 1000) * sr);
  }
  const out = new Float32Array(total);
  let off = 0;
  for (let i = 0; i < parts.length; i++) {
    out.set(parts[i], off);
    off += parts[i].length;
    if (i < parts.length - 1) off += Math.round((pausesMs[i] / 1000) * sr);
  }
  return out;
}

const yieldTick = () => new Promise((r) => setTimeout(r, 0));

async function synthDocument(id, text, voiceMode, speed, streamEnabled = false) {
  if (!ready || !wasm) throw new Error('Engine not initialized yet');
  activeJobId = id;
  const chunks = splitIntoChunks(text);
  if (!chunks.length) throw new Error('Empty text after trimming');

  const t0 = performance.now();
  const pcmParts = [];
  const pauses = [];
  const allPs = [];
  let totalSamples = 0;

  for (let i = 0; i < chunks.length; i++) {
    if (cancelledJobId === id) {
      self.postMessage({ type: 'cancelled', id, done: i, total: chunks.length });
      return;
    }
    const ch = chunks[i];
    const v = voiceMode === 'auto' ? (/[\u3400-\u9fff]/.test(ch.text) ? 'zh' : 'en') : voiceMode;
    const { pcm, phonemes } = synthOneChunk(ch.text, v, speed);
    if (pcm.length > 0) {
      pcmParts.push(pcm);
      pauses.push(ch.pauseMs);
      totalSamples += pcm.length;
    }
    if (phonemes) allPs.push(phonemes);

    if (chunks.length > 1) {
      if (streamEnabled && pcm.length > 0) {
        const streamCopy = pcm.slice();
        self.postMessage(
          {
            type: 'chunk',
            id,
            done: i + 1,
            total: chunks.length,
            pcm: streamCopy,
            pauseMs: i < chunks.length - 1 ? ch.pauseMs : 0,
            sampleRate,
            elapsedMs: performance.now() - t0,
            durS: totalSamples / sampleRate,
          },
          [streamCopy.buffer],
        );
      } else {
        self.postMessage({
          type: 'synth_progress',
          id,
          done: i + 1,
          total: chunks.length,
          elapsedMs: performance.now() - t0,
          durS: totalSamples / sampleRate,
        });
      }
      // Yield to let cancel messages arrive cleanly between sentences
      await yieldTick();
    }
  }

  const synthMs = performance.now() - t0;
  const merged = pcmParts.length === 1 ? pcmParts[0] : joinWithPauses(pcmParts, pauses, sampleRate);
  self.postMessage(
    {
      type: 'result',
      id,
      pcm: merged,
      sampleRate,
      phonemes: allPs.join(' | '),
      synthMs,
      durS: merged.length / sampleRate,
      chunks: chunks.length,
    },
    [merged.buffer],
  );
}

self.onmessage = async (ev) => {
  const msg = ev.data;
  try {
    if (msg.type === 'init') {
      await initEngine(msg.wasmUrl, msg.modelUrl);
    } else if (msg.type === 'cancel') {
      cancelledJobId = activeJobId;
    } else if (msg.type === 'synth') {
      await synthDocument(msg.id, msg.text, msg.voice, msg.speed, Boolean(msg.stream));
    }
  } catch (err) {
    self.postMessage({ type: 'error', id: msg.id, message: String(err && err.message ? err.message : err) });
  }
};
