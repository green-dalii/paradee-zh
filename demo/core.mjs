// Pure helpers shared by the browser demo and the Node verifier.
// NO DOM, NO ort import here — so `node --input-type=module` can import it.
//
// Everything below mirrors scripts/paradee_zh.py. Python is the source of truth. The pre-phonemised
// preset buttons and the arbitrary-text path (scripts/browser_g2p/g2p.mjs, loaded on demand) both
// end in the same synth steps below; only where the phoneme string comes from differs.

export const SAMPLE_RATE = 24000;
export const FRAME_HOP = 600;          // samples per duration frame (2 * vhead.FHOP)
export const MAX_PHONEMES = 510;       // scripts/paradee_zh.py MAX_PHONEMES
export const NOISE_SEED = 20261115;    // PARADEE_ZH_NOISE_SEED default
export const NOISE_FRAMES_PER_TOKEN = 4.0;
export const NOISE_MIN_FRAMES = 32;
// join (v1.2.1): same constants as the Python runtime
export const EDGE_HEAD_KEEP_MS = 50;
export const EDGE_TAIL_KEEP_MS = 120;
export const PAUSE_SEAM_MS = 0;
export const PAUSE_SENTENCE_MS = 120;
export const SILENCE_DB = -40.0;
export const SILENCE_FRAME = 240;      // 10 ms at 24 kHz
export const FADE_MS = 5;

// ---------------------------------------------------------------- arbitrary-text gate
// The browser G2P (scripts/browser_g2p/g2p.mjs) is the Mandarin chain only: Latin runs come back as
// `<EN:…>` stubs. A stub is a REFUSAL, never something to synthesise — reading it would either throw
// in idsFromPhonemes or, worse, silently say nothing. Both the page and the Node verifier call
// `checkPhonemes()`, so the refusal is one implementation, not a page-only guard.
export const MAX_INPUT_CHARS = 1000;      // early guard, before the 6.43 MB dictionary is fetched
export const MAX_INPUT_PHONEMES = 1200;   // ~80 s of audio; longer input is refused, not truncated
const EN_STUB_RE = /<EN:[^>]*>/;

// Text-side checks (no dictionary needed): empty input and absurdly long input.
export function checkInputText(text) {
  const t = String(text == null ? "" : text).trim();
  if (!t) return { ok: false, kind: "empty", message: "请输入要合成的内容（不能为空）。" };
  const n = [...t].length;
  if (n > MAX_INPUT_CHARS)
    return { ok: false, kind: "too_long",
             message: `输入过长（${n} 字 > ${MAX_INPUT_CHARS} 字），请缩短后再试。` };
  return { ok: true, text: t };
}

// Phoneme-side checks: English stub, empty reading, over-long reading.
export function checkPhonemes(ps) {
  const s = String(ps == null ? "" : ps);
  const stub = s.match(EN_STUB_RE);
  if (stub) {
    // Safety net only: since 2026-12-01 the page loads en_g2p.mjs and no path produces a stub.
    return { ok: false, kind: "english", stub: stub[0],
             message: `G2P 返回了英文桩（${stub[0]}），这是内部错误（页面应加载 en_g2p.mjs）。` +
                      "请刷新页面；若仍出现，请改用 Python 运行时（scripts/paradee_zh.py）。" };
  }
  if (!s.trim()) return { ok: false, kind: "empty", message: "这段文字没有可读的中文音节。" };
  const n = [...s].length;
  if (n > MAX_INPUT_PHONEMES)
    return { ok: false, kind: "too_long",
             message: `音素过长（${n} > ${MAX_INPUT_PHONEMES}），请缩短输入。` };
  return { ok: true, phonemes: s, length: n };
}

// ---------------------------------------------------------------- phoneme contract
// The model's alphabet IS the delivery vocab (`config.json`): any other character is a hole in the
// audio at best and a hard failure at worst — the page used to throw `phonemes ❓ are not in the
// vocabulary` for text like "Web / WebAssembly". The front ends can emit `❓` for any input symbol
// they cannot read (slash, backtick, braces, ©, ★, ...); that set is open-ended, so the contract is
// enforced at ONE boundary instead of enumerating symbols:
//
//   * strict   (Python default, `paradee_zh.py`): raise -- a silent hole is a bug.
//   * tolerant (Python `PARADEE_ZH_TOLERANT=1`, and this page): drop the input characters behind
//     the out-of-vocabulary phonemes, re-run the G2P, record every drop, warn once.
//
// `repairPhonemes` is the tolerant policy, ported so the page and the verifier share one
// implementation. It is total: an input full of symbols returns a vocab-clean string (possibly
// empty) instead of throwing. What it dropped is always reported, never silent.
export const REPAIR_ROUNDS = 3;          // same bound as scripts/paradee_zh.py::_repair_oov
export const REPAIR_MAX_PROBE = 256;     // unique characters we are willing to probe per round

export function repairPhonemes(text, g2p, vocab, opts = {}) {
  const rounds = opts.rounds ?? REPAIR_ROUNDS;
  const maxProbe = opts.maxProbe ?? REPAIR_MAX_PROBE;
  let t = String(text ?? "");
  const dropped = [];
  let ps = g2p(t);
  // A character is an offender only if removing it IN CONTEXT removes out-of-vocabulary phonemes.
  // Probing it alone would over-drop: "￥" alone is unreadable (the currency rule needs the digits
  // that follow), yet in "价格 ￥99" it is already rewritten to "99元" and must be kept.
  const badCount = (s) => {
    let n = 0;
    for (const c of g2p(s)) if (!(c in vocab)) n += 1;
    return n;
  };
  for (let round = 0; round < rounds; round++) {
    const bad = [...new Set([...ps].filter((c) => !(c in vocab)))];
    if (!bad.length) break;
    const worst = badCount(t);
    const offenders = [];
    let probes = 0;
    const chars = [...new Set([...t])];
    // Probe the characters that can plausibly be unreadable first (symbols); the rest -- Han,
    // ASCII letters/digits, whitespace -- only when that finds nothing, so a normal text with one
    // stray slash costs a handful of G2P calls instead of one per unique character.
    const odd = chars.filter((c) => /[^\u3400-\u9fffA-Za-z0-9\s]/.test(c));
    const probe = (list) => {
      for (const c of list) {
        if (probes >= maxProbe) return;
        probes += 1;
        const trial = t.split(c).join("");
        if (trial !== t && badCount(trial) < worst) offenders.push(c);
      }
    };
    probe(odd);
    if (!offenders.length) probe(chars.filter((c) => !odd.includes(c) && c.trim() !== ""));
    if (!offenders.length) break;
    for (const c of offenders) t = t.split(c).join("");
    dropped.push(...offenders);
    ps = g2p(t);
  }
  // Last resort (e.g. the offender scan hit its probe budget): drop what is still unreadable.
  const kept = [...ps].filter((c) => c in vocab).join("");
  return { text: t, phonemes: kept, dropped, hadBadPhonemes: kept !== ps };
}

// ---------------------------------------------------------------- tokenisation
export function idsFromPhonemes(ps, vocab) {
  const bad = [...new Set([...ps].filter((c) => !(c in vocab)))];
  if (bad.length) throw new Error(`phonemes ${bad.join('')} are not in the vocabulary`);
  return [0, ...[...ps].map((c) => vocab[c]), 0];
}

// ---------------------------------------------------------------- excitation
// Deterministic per (phonemes, voiceRow, speed): same request -> same audio, like the Python side.
// The STREAM differs from numpy's PCG64 (so the waveform is not byte-identical to Python), but the
// distribution is the one the model was trained with (iid standard normal).
function crc32(str) {
  let c, crc = 0xffffffff;
  for (let i = 0; i < str.length; i++) {
    c = (crc ^ str.charCodeAt(i)) & 0xff;
    for (let k = 0; k < 8; k++) c = c & 1 ? (c >>> 1) ^ 0xedb88320 : c >>> 1;
    crc = (crc >>> 8) ^ c;
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function excitationNoise(phonemes, voiceRow, speed, nTokens, seed = NOISE_SEED) {
  const frames =
    Math.ceil((NOISE_FRAMES_PER_TOKEN * Math.max(nTokens, 1)) / Math.max(speed, 0.25)) + NOISE_MIN_FRAMES;
  const n = frames * FRAME_HOP;
  const mix = (crc32(phonemes) ^ (seed >>> 0) ^ (voiceRow * 2654435761) ^ Math.round(speed * 1000)) >>> 0;
  const rnd = mulberry32(mix);
  const out = new Float32Array(n);
  for (let i = 0; i < n; i += 2) {                 // Box-Muller, two at a time
    const u1 = Math.max(rnd(), 1e-12), u2 = rnd();
    const r = Math.sqrt(-2 * Math.log(u1));
    const th = 2 * Math.PI * u2;
    out[i] = r * Math.cos(th);
    if (i + 1 < n) out[i + 1] = r * Math.sin(th);
  }
  return out;
}

// ---------------------------------------------------------------- chunking
// Same rule as ParadeeZhEn._split: cut at a space, else at a Mandarin "/", else hard cut.
export function splitPhonemes(ps, max = MAX_PHONEMES) {
  const out = [];
  let s = ps;
  while (s.length > max) {
    let cut = s.lastIndexOf(' ', max - 1);
    if (cut < Math.floor(max / 3)) cut = s.lastIndexOf('/', max - 1);
    if (cut < Math.floor(max / 3)) cut = max;
    out.push(s.slice(0, cut));
    s = s.slice(cut).replace(/^[ /]+/, '');
  }
  if (s) out.push(s);
  return out;
}

// ---------------------------------------------------------------- join (v1.2.1)
function frameRms(x, from, to) {                   // x[from:to], 10 ms frames
  const frame = SILENCE_FRAME;
  const n = Math.floor((to - from) / frame);
  const e = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    let acc = 0;
    const base = from + i * frame;
    for (let k = 0; k < frame; k++) { const v = x[base + k]; acc += v * v; }
    e[i] = Math.sqrt(acc / frame);
  }
  return e;
}

function audibleBounds(x, refPeak) {
  const e = frameRms(x, 0, x.length);
  if (!e.length) return [0, x.length, 0];
  let peak = 0;
  for (let i = 0; i < e.length; i++) if (e[i] > peak) peak = e[i];
  const ref = Math.max(peak, refPeak || 0);
  if (ref <= 0) return [0, 0, peak];
  const thr = ref * Math.pow(10, SILENCE_DB / 20);
  let first = -1, last = -1;
  for (let i = 0; i < e.length; i++) {
    if (e[i] > thr) { if (first < 0) first = i; last = i; }
  }
  if (first < 0) return [0, 0, peak];
  return [first * SILENCE_FRAME, (last + 1) * SILENCE_FRAME, peak];
}

// Trim one piece's inner edges. keepHead/keepTail = samples to keep beyond the last audible frame,
// or null to leave that side untouched (first / last piece of a request).
export function trimPiece(x, keepHead, keepTail, refPeak) {
  const [a, b, peak] = audibleBounds(x, refPeak);
  if (b <= a) return [new Float32Array(0), x.length, peak];
  const n = x.length;
  let headCut = keepHead == null ? 0 : Math.max(0, a - Math.round(keepHead));
  let tailCut = keepTail == null ? 0 : Math.max(0, n - b - Math.round(keepTail));
  const kept = x.slice(headCut, tailCut ? n - tailCut : n);
  const fade = Math.max(1, Math.round((FADE_MS * SAMPLE_RATE) / 1000));
  if (headCut && kept.length > fade)
    for (let i = 0; i < fade; i++) kept[i] *= i / (fade - 1);
  if (tailCut && kept.length > fade)
    for (let i = 0; i < fade; i++) kept[kept.length - fade + i] *= 1 - i / (fade - 1);
  return [kept, headCut, peak];
}

// Collect pieces into one buffer, applying the same junction policy as ParadeeZhEn._join_piece.
// `pieces` = array of Float32Array; `lastOfSentence` = bool per piece (true when the piece ends a sentence).
export function joinPieces(pieces, lastOfSentence, enabled = true) {
  if (!enabled) {
    const total = pieces.reduce((s, p) => s + p.length, 0);
    const out = new Float32Array(total);
    let o = 0;
    for (const p of pieces) { out.set(p, o); o += p.length; }
    return out;
  }
  const chunks = [];
  let peakSeen = 0;
  for (let i = 0; i < pieces.length; i++) {
    const isFirst = i === 0, isLast = i === pieces.length - 1;
    let piece = pieces[i];
    if (isFirst && isLast) { chunks.push(piece); continue; }
    const keepHead = isFirst ? null : (EDGE_HEAD_KEEP_MS * SAMPLE_RATE) / 1000;
    const keepTail = isLast ? null : (EDGE_TAIL_KEEP_MS * SAMPLE_RATE) / 1000;
    const [kept, , peak] = trimPiece(piece, keepHead, keepTail, peakSeen);
    peakSeen = Math.max(peakSeen, peak);
    if (isLast) { chunks.push(kept); continue; }
    const ms = lastOfSentence[i] ? PAUSE_SENTENCE_MS : PAUSE_SEAM_MS;
    const pad = Math.round((ms * SAMPLE_RATE) / 1000);
    const withPad = new Float32Array(kept.length + pad);
    withPad.set(kept, 0);
    chunks.push(withPad);
  }
  const total = chunks.reduce((s, p) => s + p.length, 0);
  const out = new Float32Array(total);
  let o = 0;
  for (const p of chunks) { out.set(p, o); o += p.length; }
  return out;
}

// ---------------------------------------------------------------- misc
export function synthTimeMs(t0, t1) { return t1 - t0; }

// FNV-1a over the waveform bytes: lets the browser check prove that the same request twice in one
// session is byte-identical (the excitation noise is seeded), without shipping a wav to disk.
export function waveFnv1a(x) {
  const u = new Uint8Array(x.buffer, x.byteOffset, x.byteLength);
  let h = 0x811c9dc5 >>> 0;
  for (let i = 0; i < u.length; i++) { h ^= u[i]; h = Math.imul(h, 0x01000193) >>> 0; }
  return h >>> 0;
}

export function rtf(audioSamples, ms) {
  const audioS = audioSamples / SAMPLE_RATE;
  return audioS / (ms / 1000);
}

// ---------------------------------------------------------------- compressed assets (.gz mode)
// Some hosts do not compress on the fly: Hugging Face static Spaces serve files byte-for-byte with
// no `content-encoding` (measured 2026-12-03), so the demo's 10.87 MB gzip first screen would have
// to be downloaded as 43.6 MB. `scripts/build_web_demo.py --gzip` ships the same bytes twice — the
// raw file (for local use) and `gz/<path>.gz` — plus `gz/manifest.json`. The page decompresses in
// flight with the platform's DecompressionStream and checks size + sha256 against the manifest.
// WITHOUT the manifest nothing changes: createAssetLoader() never looks for a .gz file.
export const GZ_MANIFEST_URL = './gz/manifest.json';

export function hasDecompression() {
  return typeof DecompressionStream !== 'undefined';
}

export async function sha256Hex(bytes) {
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('');
}

// `entry` is the manifest row {bytes, gz, sha256}. Checking both costs ~30 ms next to a graph load
// and turns a truncated download or a stale .gz into a named error instead of a wrong waveform.
export async function gunzip(bytes, entry = null) {
  if (!hasDecompression()) throw new Error('这个浏览器不支持 DecompressionStream，打不开 .gz 版本');
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
  const out = new Uint8Array(await new Response(stream).arrayBuffer());
  if (entry) {
    if (out.byteLength !== entry.bytes) {
      throw new Error(`解压后大小不符：${out.byteLength} B，manifest 写 ${entry.bytes} B`);
    }
    if (entry.sha256 && (await sha256Hex(out)) !== entry.sha256) {
      throw new Error('解压后 sha256 与 manifest 不符：下载损坏，或 .gz 与页面不是同一版');
    }
  }
  return out;
}

// Absent manifest = raw mode. That is the default and must stay silent: no error, no retry, no .gz
// request, so a plain checkout behaves exactly as before this feature existed.
export async function loadGzManifest(url = GZ_MANIFEST_URL) {
  try {
    const r = await fetch(url, { cache: 'no-cache' });
    if (!r.ok) return null;
    const m = await r.json();
    if (!m || m.mode !== 'gzip' || !m.files || typeof m.files !== 'object') return null;
    return m;
  } catch (e) {
    return null;
  }
}

export function createAssetLoader(manifest) {
  const files = (manifest && manifest.files) || {};
  async function fetchAsset(path) {
    const entry = files[path];
    if (!entry) {                        // files too small to matter stay raw on every host
      const r = await fetch('./' + path);
      if (!r.ok) throw new Error(`${path}: HTTP ${r.status} ${r.statusText}`);
      return new Uint8Array(await r.arrayBuffer());
    }
    const r = await fetch('./gz/' + path + '.gz');
    if (!r.ok) throw new Error(`${path}.gz: HTTP ${r.status} ${r.statusText}（压缩模式下必须存在）`);
    return gunzip(new Uint8Array(await r.arrayBuffer()), entry);
  }
  return { gzip: Object.keys(files).length > 0, files, fetchAsset };
}
