// Web Worker running the pure-Rust ShuoTTS v3.0.0 engine (`shuotts_wasm.wasm`) on `shuotts_v3.0.bin`.
// Zero ONNX Runtime, zero external dictionaries, zero Python, zero server.

let wasm = null;
let ready = false;
let sampleRate = 24000;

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

async function initEngine(wasmUrl, modelUrl) {
  const t0 = performance.now();
  self.postMessage({ type: 'progress', phase: 'wasm', loaded: 0, total: 0 });
  const wasmBytes = await fetchWithProgress(wasmUrl, () => {});
  const { instance } = await WebAssembly.instantiate(wasmBytes, {});
  wasm = instance.exports;
  sampleRate = wasm.shuotts_sample_rate();

  const modelBytes = await fetchWithProgress(modelUrl, (loaded, total) => {
    self.postMessage({ type: 'progress', phase: 'model', loaded, total });
  });

  self.postMessage({ type: 'progress', phase: 'init', loaded: modelBytes.length, total: modelBytes.length });
  const tInit = performance.now();
  const mPtr = wasm.wasm_alloc(modelBytes.length);
  new Uint8Array(wasm.memory.buffer, mPtr, modelBytes.length).set(modelBytes);
  const rc = wasm.shuotts_init(mPtr, modelBytes.length);
  wasm.wasm_dealloc(mPtr, modelBytes.length);
  if (rc !== 0) {
    throw new Error(`shuotts_init failed: ${getLastError()}`);
  }
  ready = true;
  self.postMessage({
    type: 'ready',
    sampleRate,
    modelBytes: modelBytes.length,
    initMs: Math.round(performance.now() - tInit),
    totalLoadMs: Math.round(performance.now() - t0),
  });
}

function synth(id, text, voice, speed) {
  if (!ready || !wasm) throw new Error('Engine not initialized yet');
  const tBytes = enc.encode(text);
  const vBytes = enc.encode(voice || 'zh');
  const tPtr = wasm.wasm_alloc(tBytes.length);
  const vPtr = wasm.wasm_alloc(vBytes.length);
  new Uint8Array(wasm.memory.buffer, tPtr, tBytes.length).set(tBytes);
  new Uint8Array(wasm.memory.buffer, vPtr, vBytes.length).set(vBytes);

  const t0 = performance.now();
  const n = wasm.shuotts_synth_pcm(tPtr, tBytes.length, vPtr, vBytes.length, speed);
  const synthMs = performance.now() - t0;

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

  self.postMessage(
    {
      type: 'result',
      id,
      pcm,
      sampleRate,
      phonemes,
      synthMs,
      durS: pcm.length / sampleRate,
    },
    [pcm.buffer],
  );
}

self.onmessage = async (ev) => {
  const msg = ev.data;
  try {
    if (msg.type === 'init') {
      await initEngine(msg.wasmUrl, msg.modelUrl);
    } else if (msg.type === 'synth') {
      synth(msg.id, msg.text, msg.voice, msg.speed);
    }
  } catch (err) {
    self.postMessage({ type: 'error', id: msg.id, message: String(err && err.message ? err.message : err) });
  }
};
