// en_g2p.mjs — misaki's English G2P (misaki/en.py 0.9.4) ported to plain JavaScript.
//
// Why this file exists: the browser demo has no backend and no Python, but the delivery model is
// bilingual. The Chinese port (g2p.mjs) stubs Latin runs as `<EN:...>`; this module replaces that
// stub with real English phonemes so the page can read Chinese, English and code-switched text.
//
// What is ported EXACTLY (character for character vs the Python runtime):
//   * Lexicon: lookup / special cases / -s -ed -ing stems / acronym spelling / numbers / currency
//   * apply_stress, token merging, the `resolve_tokens` stress pass, the `ɾ→T`, `ʔ→t` cleanup
//   * num2words cardinal / ordinal / year / float (the subset `Lexicon.get_number` uses)
// What CANNOT be ported, and is a measured approximation:
//   * spaCy's tokenizer and POS tagger are neural components with no JS equivalent. This file uses
//     a rule tokenizer + a rule tagger. `check_en_parity.py` measures the gap on our own corpus.
//   * spaCy's markdown-link "features" (stress/phoneme annotations) are accepted but ignored.
//
// Data: ./data/en_g2p.json, built by ./build_en_data.py from misaki's own dictionaries plus the
// espeak fallback (so fallback words carry the exact Python phonemes, not an approximation).
//
// Loaded lazily by the page, exactly like the Chinese bundle: 0 bytes on first paint.

const NODE = (typeof process !== 'undefined' && process.versions && process.versions.node)
  ? { fs: await import('node:fs'), path: await import('node:path'), url: await import('node:url') }
  : null;

export const EN_DATA_FILE = 'en_g2p.json';

// ------------------------------------------------------------------ constants (misaki/en.py)
const DIPHTHONGS = new Set([...'AIOQWYʤʧ']);
const SUBTOKEN_JUNKS = new Set([..."',-._‘’/"]);
const PUNCTS = new Set([...';:,.!?—…"“”']);
const NON_QUOTE_PUNCTS = new Set([...PUNCTS].filter((p) => !'"“”'.includes(p)));
const PUNCT_TAGS = new Set(['.', ',', '-LRB-', '-RRB-', '``', '""', "''", ':', '$', '#', 'NFP']);
const PUNCT_TAG_PHONEMES = { '-LRB-': '(', '-RRB-': ')', '``': '\u201C', '""': '\u201D', "''": '\u201D' };
const LEXICON_ORDS = new Set([39, 45, ...[...Array(26)].map((_, i) => 65 + i), ...[...Array(26)].map((_, i) => 97 + i)]);
const CONSONANTS = new Set([...'bdfhjklmnpstvwzðŋɡɹɾʃʒʤʧθ']);
const US_TAUS = new Set([...'AIOWYiuæɑəɛɪɹʊʌ']);
const CURRENCIES = { $: ['dollar', 'cent'], '£': ['pound', 'pence'], '€': ['euro', 'cent'] };
const ORDINALS = new Set(['st', 'nd', 'rd', 'th']);
const ADD_SYMBOLS = { '.': 'dot', '/': 'slash' };
const SYMBOLS = { '%': 'percent', '&': 'and', '+': 'plus', '@': 'at' };
const STRESSES = 'ˌˈ';
const PRIMARY_STRESS = 'ˈ';
const SECONDARY_STRESS = 'ˌ';
const VOWELS = new Set([...'AIOQWYaiuæɑɒɔəɛɜɪʊʌᵻ']);
const CAP_STRESSES = [0.5, 2];
const CAP_CAP = 0.5;

const isDigit = (c) => c >= '0' && c <= '9';
const isAlphaAscii = (s) => /^[A-Za-z]+$/.test(s);
const isSpace = (c) => /\s/.test(c);

// ------------------------------------------------------------------ stress
function stressWeight(ps) {
  let n = 0;
  for (const c of ps || '') n += DIPHTHONGS.has(c) ? 2 : 1;
  return ps ? n : 0;
}

function restress(ps) {
  const ips = [...ps].map((ch, i) => [i, ch]);
  const moves = [];
  for (let i = 0; i < ips.length; i++) {
    const ch = ips[i][1];
    if (!STRESSES.includes(ch)) continue;
    let j = -1;
    for (let k = i; k < ips.length; k++) if (VOWELS.has(ips[k][1])) { j = k; break; }
    if (j < 0) j = i;              // misaki would raise StopIteration; keep the mark in place
    moves.push([i, j - 0.5]);
  }
  for (const [i, key] of moves) ips[i][0] = key;
  ips.sort((a, b) => (a[0] - b[0]) || (a[1] < b[1] ? -1 : a[1] > b[1] ? 1 : 0));
  return ips.map((x) => x[1]).join('');
}

export function applyStress(ps, stress) {
  if (stress === null || stress === undefined) return ps;
  if (stress < -1) return ps.split(PRIMARY_STRESS).join('').split(SECONDARY_STRESS).join('');
  if (stress === -1 || ((stress === 0 || stress === -0.5) && ps.includes(PRIMARY_STRESS)))
    return ps.split(SECONDARY_STRESS).join('').split(PRIMARY_STRESS).join(SECONDARY_STRESS);
  if ((stress === 0 || stress === 0.5 || stress === 1) && ![...STRESSES].some((s) => ps.includes(s))) {
    if (![...VOWELS].some((v) => ps.includes(v))) return ps;
    return restress(SECONDARY_STRESS + ps);
  }
  if (stress >= 1 && !ps.includes(PRIMARY_STRESS) && ps.includes(SECONDARY_STRESS))
    return ps.split(SECONDARY_STRESS).join(PRIMARY_STRESS);
  if (stress > 1 && ![...STRESSES].some((s) => ps.includes(s))) {
    if (![...VOWELS].some((v) => ps.includes(v))) return ps;
    return restress(PRIMARY_STRESS + ps);
  }
  return ps;
}

// ------------------------------------------------------------------ num2words (en, the used subset)
const ONES = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten',
  'eleven', 'twelve', 'thirteen', 'fourteen', 'fifteen', 'sixteen', 'seventeen', 'eighteen', 'nineteen'];
const TENS = ['', '', 'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety'];
const SCALES = ['', 'thousand', 'million', 'billion', 'trillion', 'quadrillion', 'quintillion',
  'sextillion', 'septillion', 'octillion', 'nonillion', 'decillion'];
const ORD_MAP = { one: 'first', two: 'second', three: 'third', four: 'fourth', five: 'fifth', six: 'sixth',
  seven: 'seventh', eight: 'eighth', nine: 'ninth', ten: 'tenth', eleven: 'eleventh', twelve: 'twelfth' };

function below1000(n) {
  const parts = [];
  const h = Math.floor(n / 100), r = n % 100;
  if (h) parts.push(ONES[h] + ' hundred');
  if (r) {
    let tail;
    if (r < 20) tail = ONES[r];
    else tail = TENS[Math.floor(r / 10)] + (r % 10 ? '-' + ONES[r % 10] : '');
    if (h) parts.push('and ' + tail); else parts.push(tail);
  }
  return parts.join(' ');
}

export function num2wordsCardinal(n) {
  n = Math.trunc(n);
  if (n === 0) return 'zero';
  if (n < 0) throw new Error('num2words: negative cardinal is handled by get_number');
  const groups = [];
  let v = n;
  while (v > 0) { groups.push(v % 1000); v = Math.floor(v / 1000); }
  if (groups.length > SCALES.length) throw new Error(`num2words: ${n} is too large`);
  let out = '';
  for (let i = groups.length - 1; i >= 0; i--) {
    const g = groups[i];
    if (!g) continue;
    const word = below1000(g) + (SCALES[i] ? ' ' + SCALES[i] : '');
    if (!out) out = word;
    else out += (g < 100 ? ' and ' : ', ') + word;
  }
  return out;
}

export function num2wordsOrdinal(n) {
  const words = num2wordsCardinal(n).split(' ');
  const last = words[words.length - 1].split('-');
  let w = last[last.length - 1];
  if (ORD_MAP[w]) w = ORD_MAP[w];
  else if (w.endsWith('y')) w = w.slice(0, -1) + 'ieth';
  else w = w + 'th';
  last[last.length - 1] = w;
  words[words.length - 1] = last.join('-');
  return words.join(' ');
}

export function num2wordsYear(n) {
  const val = Math.abs(n);
  const high = Math.floor(val / 100), low = val % 100;
  let out;
  if (high === 0 || (high % 10 === 0 && low < 10) || high >= 100) {
    out = num2wordsCardinal(val);
  } else {
    const hightext = num2wordsCardinal(high);
    let lowtext;
    if (low === 0) lowtext = 'hundred';
    else if (low < 10) lowtext = 'oh-' + num2wordsCardinal(low);
    else lowtext = num2wordsCardinal(low);
    out = hightext + ' ' + lowtext;
  }
  return n < 0 ? out + ' BC' : out;
}

export function num2wordsFloat(x) {
  const s = String(x);                       // Python: str(float)
  const [ip, fp] = s.split('.');
  const head = num2wordsCardinal(Math.trunc(Math.abs(Number(ip || '0'))));
  const digits = (fp || '').replace(/0+$/, '');   // Python never prints trailing zeros
  const tail = [...(fp || '')].map((d) => ONES[Number(d)]).join(' ');
  return tail ? `${head} point ${tail}` : head;
}

// ------------------------------------------------------------------ tokens (misaki/token.py)
export function MToken(text, tag, whitespace, phonemes = null, underscore = null) {
  return {
    text, tag, whitespace, phonemes,
    _: Object.assign({ is_head: true, alias: null, stress: null, currency: null, num_flags: '', prespace: false, rating: null },
                     underscore || {}),
  };
}

const cloneToken = (tk, underscore) => MToken(tk.text, tk.tag, tk.whitespace, tk.phonemes,
  underscore || tk._);

function mergeTokens(tokens, unk = null) {
  const stresses = new Set();
  const currencies = new Set();
  const ratings = [];
  for (const tk of tokens) {
    if (tk._.stress !== null && tk._.stress !== undefined) stresses.add(tk._.stress);
    if (tk._.currency !== null && tk._.currency !== undefined) currencies.add(tk._.currency);
    ratings.push(tk._.rating === undefined ? null : tk._.rating);
  }
  let phonemes = null;
  if (unk !== null) {
    phonemes = '';
    for (const tk of tokens) {
      if (tk._.prespace && phonemes && !isSpace(phonemes[phonemes.length - 1]) && tk.phonemes) phonemes += ' ';
      phonemes += (tk.phonemes === null || tk.phonemes === undefined) ? unk : tk.phonemes;
    }
  }
  const text = tokens.slice(0, -1).map((tk) => tk.text + tk.whitespace).join('') + tokens[tokens.length - 1].text;
  let bestTag = tokens[0].tag, bestScore = -1;
  for (const tk of tokens) {
    let score = 0;
    for (const c of tk.text) score += (c === c.toLowerCase()) ? 1 : 2;
    if (score > bestScore) { bestScore = score; bestTag = tk.tag; }
  }
  const numFlags = [...new Set(tokens.flatMap((tk) => [...(tk._.num_flags || '')]))].sort().join('');
  return MToken(text, bestTag, tokens[tokens.length - 1].whitespace, phonemes, {
    is_head: tokens[0]._.is_head,
    alias: null,
    stress: stresses.size === 1 ? [...stresses][0] : null,
    currency: currencies.size ? Math.max(...currencies) : null,
    num_flags: numFlags,
    prespace: tokens[0]._.prespace,
    rating: ratings.includes(null) ? null : Math.min(...ratings),
  });
}

// ------------------------------------------------------------------ Lexicon (misaki/en.py)
export class Lexicon {
  constructor(data) {
    this.lex = data.lex;                    // word -> phonemes, or {DEFAULT,tag:...}
    this.oov = data.oov || {};              // word -> phonemes (espeak fallback, precomputed)
    this.letters = data.letters || {};
  }

  static getParentTag(tag) {
    if (tag === null || tag === undefined) return tag;
    if (tag.startsWith('VB')) return 'VERB';
    if (tag.startsWith('NN')) return 'NOUN';
    if (tag.startsWith('ADV') || tag.startsWith('RB')) return 'ADV';
    if (tag.startsWith('ADJ') || tag.startsWith('JJ')) return 'ADJ';
    return tag;
  }

  getNNP(word) {
    let ps = [];
    for (const c of word) {
      if (!/^\p{L}$/u.test(c)) continue;
      const v = this.letters[c.toUpperCase()];
      if (v === undefined) return [null, null];
      ps.push(v);
    }
    let joined = applyStress(ps.join(''), 0);
    const parts = joined.split(SECONDARY_STRESS);
    if (parts.length > 1) {
      const last = parts.pop();
      joined = parts.join(SECONDARY_STRESS) + PRIMARY_STRESS + last;
    }
    return [joined, 3];
  }

  getSpecialCase(word, tag, stress, ctx) {
    const fv = ctx ? ctx.future_vowel : null;
    if (tag === 'ADD' && word in ADD_SYMBOLS) return this.lookup(ADD_SYMBOLS[word], null, -0.5, ctx);
    if (word in SYMBOLS) return this.lookup(SYMBOLS[word], null, null, ctx);
    if (word.replace(/\./g, '').includes('.') && /^[A-Za-z.]+$/.test(word)
        && Math.max(...word.split('.').map((s) => s.length)) < 3) return this.getNNP(word);
    if (word === 'a' || word === 'A') return tag === 'DT' ? ['ɐ', 4] : ['ˈA', 4];
    if (word === 'am' || word === 'Am' || word === 'AM') {
      if (tag && tag.startsWith('NN')) return this.getNNP(word);
      if (fv === null || word !== 'am' || (stress && stress > 0)) return [this.lex['am'], 4];
      return ['ɐm', 4];
    }
    if (word === 'an' || word === 'An' || word === 'AN') {
      if (word === 'AN' && tag && tag.startsWith('NN')) return this.getNNP(word);
      return ['ɐn', 4];
    }
    if (word === 'I' && tag === 'PRP') return [SECONDARY_STRESS + 'I', 4];
    if ((word === 'by' || word === 'By' || word === 'BY') && Lexicon.getParentTag(tag) === 'ADV') return ['bˈI', 4];
    if (word === 'to' || word === 'To' || (word === 'TO' && (tag === 'TO' || tag === 'IN'))) {
      const key = fv === null ? 'None' : String(fv);
      const table = { None: this.lex['to'], false: 'tə', true: 'tʊ' };
      return [table[key], 4];
    }
    if (word === 'in' || word === 'In' || (word === 'IN' && tag !== 'NNP')) {
      const s = (fv === null || tag !== 'IN') ? PRIMARY_STRESS : '';
      return [s + 'ɪn', 4];
    }
    if (word === 'the' || word === 'The' || (word === 'THE' && tag === 'DT')) {
      return [fv === true ? 'ði' : 'ðə', 4];
    }
    if (tag === 'IN' && /^vs\.?$/i.test(word)) return this.lookup('versus', null, null, ctx);
    if (word === 'used' || word === 'Used' || word === 'USED') {
      const e = this.lex['used'];
      if ((tag === 'VBD' || tag === 'JJ') && ctx && ctx.future_to && e && typeof e === 'object') return [e['VBD'], 4];
      if (e && typeof e === 'object') return [e['DEFAULT'], 4];
      return [e, 4];
    }
    return [null, null];
  }

  isKnown(word, tag) {
    if (word in this.lex || word in SYMBOLS) return true;
    if (!isAlphaAscii(word) || ![...word].every((c) => LEXICON_ORDS.has(c.codePointAt(0)))) return false;
    if ([...word].length === 1) return true;
    if (word === word.toUpperCase() && word.toLowerCase() in this.lex) return true;
    return word.slice(1) === word.slice(1).toUpperCase();
  }

  lookup(word, tag, stress, ctx) {
    let isNNP = null;
    if (word === word.toUpperCase() && !(word in this.lex)) {
      word = word.toLowerCase();
      isNNP = tag === 'NNP';
    }
    let ps = (word in this.lex) ? this.lex[word] : null;
    let rating = ps === null ? 3 : 4;
    if (ps !== null && typeof ps === 'object') {
      if (ctx && ctx.future_vowel === null && 'None' in ps) tag = 'None';
      else if (!(tag in ps)) tag = Lexicon.getParentTag(tag);
      ps = (tag in ps) ? ps[tag] : ps['DEFAULT'];
    }
    if (ps === null || ps === undefined || (isNNP && !ps.includes(PRIMARY_STRESS))) {
      const [nnp, r] = this.getNNP(word);
      if (nnp !== null) return [nnp, r];
    }
    return [applyStress(ps, stress), rating];
  }

  _s(stem) {
    if (!stem) return null;
    const last = stem[stem.length - 1];
    if ('ptkfθ'.includes(last)) return stem + 's';
    if ('szʃʒʧʤ'.includes(last)) return stem + 'ɪ' + 'z';
    return stem + 'z';
  }

  stemS(word, tag, stress, ctx) {
    if (word.length < 3 || !word.endsWith('s')) return [null, null];
    let stem;
    if (!word.endsWith('ss') && this.isKnown(word.slice(0, -1), tag)) stem = word.slice(0, -1);
    else if ((word.endsWith("'s") || (word.length > 4 && word.endsWith('es') && !word.endsWith('ies')))
             && this.isKnown(word.slice(0, -2), tag)) stem = word.slice(0, -2);
    else if (word.length > 4 && word.endsWith('ies') && this.isKnown(word.slice(0, -3) + 'y', tag)) {
      stem = word.slice(0, -3) + 'y';
    } else return [null, null];
    const [ps, rating] = this.lookup(stem, tag, stress, ctx);
    return [this._s(ps), rating];
  }

  _ed(stem) {
    if (!stem) return null;
    const last = stem[stem.length - 1];
    if ('pkfθʃsʧ'.includes(last)) return stem + 't';
    if (last === 'd') return stem + 'ᵻ' + 'd';
    if (last !== 't') return stem + 'd';
    if (stem.length < 2) return stem + 'ɪd';
    if (US_TAUS.has(stem[stem.length - 2])) return stem.slice(0, -1) + 'ɾᵻd';
    return stem + 'ᵻd';
  }

  stemEd(word, tag, stress, ctx) {
    if (word.length < 4 || !word.endsWith('d')) return [null, null];
    let stem;
    if (!word.endsWith('dd') && this.isKnown(word.slice(0, -1), tag)) stem = word.slice(0, -1);
    else if (word.length > 4 && word.endsWith('ed') && !word.endsWith('eed') && this.isKnown(word.slice(0, -2), tag)) {
      stem = word.slice(0, -2);
    } else return [null, null];
    const [ps, rating] = this.lookup(stem, tag, stress, ctx);
    return [this._ed(ps), rating];
  }

  _ing(stem) {
    if (!stem) return null;
    if (stem.length > 1 && stem[stem.length - 1] === 't' && US_TAUS.has(stem[stem.length - 2])) {
      return stem.slice(0, -1) + 'ɾɪŋ';
    }
    return stem + 'ɪŋ';
  }

  stemIng(word, tag, stress, ctx) {
    if (word.length < 5 || !word.endsWith('ing')) return [null, null];
    let stem;
    if (word.length > 5 && this.isKnown(word.slice(0, -3), tag)) stem = word.slice(0, -3);
    else if (this.isKnown(word.slice(0, -3) + 'e', tag)) stem = word.slice(0, -3) + 'e';
    else if (word.length > 5 && /([bcdgklmnprstvxz])\1ing$|cking$/.test(word) && this.isKnown(word.slice(0, -4), tag)) {
      stem = word.slice(0, -4);
    } else return [null, null];
    const [ps, rating] = this.lookup(stem, tag, stress, ctx);
    return [this._ing(ps), rating];
  }

  getWord(word, tag, stress, ctx) {
    let [ps, rating] = this.getSpecialCase(word, tag, stress, ctx);
    if (ps !== null) return [ps, rating];
    const wl = word.toLowerCase();
    if (word.length > 1 && isAlphaAscii(word.replace(/'/g, '')) && word !== word.toLowerCase()
        && (tag !== 'NNP' || word.length > 7) && !(word in this.lex)
        && (word === word.toUpperCase() || word.slice(1) === word.slice(1).toLowerCase())
        && (wl in this.lex || this.stemS(wl, tag, stress, ctx)[0] || this.stemEd(wl, tag, stress, ctx)[0]
            || this.stemIng(wl, tag, stress, ctx)[0])) {
      word = wl;
    }
    if (this.isKnown(word, tag)) return this.lookup(word, tag, stress, ctx);
    if (word.endsWith("s'") && this.isKnown(word.slice(0, -2) + "'s", tag)) return this.lookup(word.slice(0, -2) + "'s", tag, stress, ctx);
    if (word.endsWith("'") && this.isKnown(word.slice(0, -1), tag)) return this.lookup(word.slice(0, -1), tag, stress, ctx);
    let r = this.stemS(word, tag, stress, ctx); if (r[0] !== null) return r;
    r = this.stemEd(word, tag, stress, ctx); if (r[0] !== null) return r;
    r = this.stemIng(word, tag, stress === null ? 0.5 : stress, ctx); if (r[0] !== null) return r;
    return [null, null];
  }

  static isCurrency(word) {
    if (!word.includes('.')) return true;
    if (word.split('.').length > 2) return false;
    const cents = word.split('.')[1];
    return cents.length < 3 || [...cents].every((c) => c === '0');
  }

  getNumber(word, currency, isHead, numFlags) {
    const m = word.match(/[a-z']+$/);
    const suffix = m ? m[0] : null;
    if (suffix) word = word.slice(0, -suffix.length);
    const result = [];
    if (word.startsWith('-')) { result.push(this.lookup('minus', null, null, null)); word = word.slice(1); }
    const extendNum = (str, first = true, escape = false) => {
      const splits = (escape ? str : num2wordsCardinal(Number(str))).split(/[^a-z]+/);
      for (let i = 0; i < splits.length; i++) {
        const w = splits[i];
        if (w !== 'and' || numFlags.includes('&')) {
          if (first && i === 0 && splits.length > 1 && w === 'one' && numFlags.includes('a')) result.push(['ə', 4]);
          else result.push(this.lookup(w, null, w === 'point' ? -2 : null, null));
        } else if (w === 'and' && numFlags.includes('n') && result.length) {
          result[result.length - 1] = [result[result.length - 1][0] + 'ən', result[result.length - 1][1]];
        }
      }
    };
    const digits = /^[0-9]+$/.test(word);
    if (digits && ORDINALS.has(suffix)) extendNum(num2wordsOrdinal(Number(word)), true, true);
    else if (!result.length && word.length === 4 && !(currency in CURRENCIES) && digits) extendNum(num2wordsYear(Number(word)), true, true);
    else if (!isHead && !word.includes('.')) {
      const num = word.replace(/,/g, '');
      if (num[0] === '0' || num.length > 3) { for (const n of num) extendNum(n, false); }
      else if (num.length === 3 && !num.endsWith('00')) {
        extendNum(num[0]);
        if (num[1] === '0') { result.push(this.lookup('O', null, -2, null)); extendNum(num[2], false); }
        else extendNum(num.slice(1), false);
      } else extendNum(num);
    } else if (word.split('.').length > 2 || !isHead) {
      let first = true;
      for (const numPart of word.replace(/,/g, '').split('.')) {
        if (!numPart) { /* pass */ } else if (numPart[0] === '0' || (numPart.length !== 2 && [...numPart.slice(1)].some((n) => n !== '0'))) {
          for (const n of numPart) extendNum(n, false);
        } else extendNum(numPart, first);
        first = false;
      }
    } else if (currency in CURRENCIES && Lexicon.isCurrency(word)) {
      let pairs = word.replace(/,/g, '').split('.').map((num, i) => [num ? Math.trunc(Number(num)) : 0, CURRENCIES[currency][i]]);
      if (pairs.length > 1) {
        if (pairs[1][0] === 0) pairs = pairs.slice(0, 1);
        else if (pairs[0][0] === 0) pairs = pairs.slice(1);
      }
      pairs.forEach(([num, unit], i) => {
        if (i > 0) result.push(this.lookup('and', null, null, null));
        extendNum(String(num), i === 0);
        result.push((Math.abs(num) !== 1 && unit !== 'pence')
          ? this.stemS(unit + 's', null, null, null) : this.lookup(unit, null, null, null));
      });
    } else {
      if (digits) word = num2wordsCardinal(Number(word));
      else if (!word.includes('.')) word = num2wordsCardinal(Number(word.replace(/,/g, '')));
      else {
        word = word.replace(/,/g, '');
        if (word[0] === '.') word = 'point ' + [...word.slice(1)].map((n) => num2wordsCardinal(Number(n))).join(' ');
        else word = num2wordsFloat(Number(word));
      }
      extendNum(word, true, true);
    }
    if (!result.length) return [null, null];
    let ps = result.map((p) => p[0]).join(' ');
    const rating = Math.min(...result.map((p) => p[1]));
    if (suffix === 's' || suffix === "'s") return [this._s(ps), rating];
    if (suffix === 'ed' || suffix === "'d") return [this._ed(ps), rating];
    if (suffix === 'ing') return [this._ing(ps), rating];
    return [ps, rating];
  }

  appendCurrency(ps, currency) {
    if (!currency) return ps;
    const c = CURRENCIES[currency];
    if (!c) return ps;
    const word = this.stemS(c[0] + 's', null, null, null)[0];
    return word ? `${ps} ${word}` : ps;
  }

  static numericIfNeeded(c) {
    if (!isDigit(c)) return c;
    return c;                                  // str.isdigit ASCII fast path
  }

  static isNumber(word, isHead) {
    if (![...word].some(isDigit)) return false;
    const suffixes = ['ing', "'d", 'ed', "'s", 'st', 'nd', 'rd', 'th', 's'];
    for (const s of suffixes) if (word.endsWith(s)) { word = word.slice(0, -s.length); break; }
    return [...word].every((c, i) => isDigit(c) || c === ',' || c === '.' || (isHead && i === 0 && c === '-'));
  }

  // Returns [phonemes, rating]; null phonemes = "this lexicon cannot read it".
  call(tk, ctx) {
    let word = (tk._.alias === null ? tk.text : tk._.alias).replace(/\u2018/g, "'").replace(/\u2019/g, "'");
    word = [...word].map(Lexicon.numericIfNeeded).join('');
    const stress = word === word.toLowerCase() ? null : CAP_STRESSES[word === word.toUpperCase() ? 1 : 0];
    let [ps, rating] = this.getWord(word, tk.tag, stress, ctx);
    if (ps !== null && ps !== undefined) return [applyStress(this.appendCurrency(ps, tk._.currency), tk._.stress), rating];
    if (Lexicon.isNumber(word, tk._.is_head)) {
      [ps, rating] = this.getNumber(word, tk._.currency, tk._.is_head, tk._.num_flags);
      return [applyStress(ps, tk._.stress), rating];
    }
    if (![...word].every((c) => LEXICON_ORDS.has(c.codePointAt(0)))) return [null, null];
    return [null, null];
  }
}

// ------------------------------------------------------------------ rule tokenizer (spaCy stand-in)
// spaCy's tokenizer is a rule engine over ~3400 exceptions + infix/prefix/suffix regexes. This is
// a distilled rule set measured against `en_core_web_sm` on our own corpus (see
// check_en_parity.py --tokens); the cases it gets wrong are listed in the research note.
const CONTRACTION_RE = /^(.*?)(n['’]t|['’]s|['’]re|['’]ve|['’]ll|['’]d|['’]m)$/i;

export function tokenizeRaw(text) {
  const out = [];
  const push = (t) => out.push({ text: t, ws: '' });
  let i = 0;
  while (i < text.length) {
    const c = text[i];
    if (isSpace(c)) {
      const j = i;
      while (i < text.length && isSpace(text[i])) i++;
      if (out.length) out[out.length - 1].ws += text.slice(j, i);
      continue;
    }
    const rest = text.slice(i);
    // "..." / ".." (spaCy keeps a dots run together)
    if (c === '.') {
      let j = i;
      while (j < text.length && text[j] === '.') j++;
      push(text.slice(i, j));
      i = j;
      continue;
    }
    // initials: U.S. / W.E. / e.g.
    let m = /^(?:[A-Za-z]\.){2,}/.exec(rest);
    if (m) { push(m[0]); i += m[0].length; continue; }
    // letters '.' digits: spaCy keeps "hit.311" as one token
    m = /^[A-Za-z]+\.\d+/.exec(rest);
    if (m) { push(m[0]); i += m[0].length; continue; }
    // ordinals (17th) and number + possessive (1996's)
    m = /^\d+(?:st|nd|rd|th)(?:['’]s)?/i.exec(rest);
    if (m) {
      const w = m[0];
      if (/['’]s$/i.test(w)) { push(w.slice(0, -2)); push(w.slice(-2)); } else push(w);
      i += w.length;
      continue;
    }
    m = /^\d+(?:[.,]\d+)*/.exec(rest);
    if (m) {
      push(m[0]);
      i += m[0].length;
      const suf = /^['’]s(?![\p{L}\p{N}])/u.exec(text.slice(i));
      if (suf) { push(suf[0]); i += suf[0].length; }
      continue;
    }
    m = /^[A-Za-z]+(?:['’][A-Za-z]+)*/.exec(rest);
    if (m) {
      const w = m[0];
      const sm = CONTRACTION_RE.exec(w);
      if (sm && sm[1]) { push(sm[1]); push(sm[2]); } else push(w);
      i += w.length;
      continue;
    }
    if (c === '-') {
      let j = i;
      while (j < text.length && text[j] === '-') j++;
      push(text.slice(i, j));
      i = j;
      continue;
    }
    push(c);
    i += 1;
  }
  return out;
}

// ------------------------------------------------------------------ rule tagger (POS stand-in)
const DET = new Set('a an the this that these those some any each every no another either neither'.split(' '));
const PRP = new Set('i you he she it we they me him her us them myself yourself himself herself itself ourselves themselves'.split(' '));
const PRP_D = new Set('my your his her its our their'.split(' '));
const PREP = new Set(('in on at of for with from by about above across after against along among around before '
  + 'behind below beneath beside between beyond during except inside into near off onto outside over past since '
  + 'through throughout till toward towards under until upon within without').split(' '));
const CONJ = new Set('and or but nor so yet'.split(' '));
const MOD = new Set('will would can could shall should may might must'.split(' '));
const WH = new Set('who whom whose which what when where why how'.split(' '));
const RB = new Set(('not never very too also just only even still already always often sometimes usually really '
  + 'quite rather almost soon then now here there again once twice however thus therefore').split(' '));
const AUX_BE = new Set('be been is are was were being am'.split(' '));
// Number words spaCy tags CD when they extend a number ("31 million"): the currency word is attached
// to the LAST CD token of the run, so this decides where "dollars" lands.
const NUM_SCALE = new Set('hundred thousand million billion trillion quadrillion half dozen'.split(' '));
const AUX_HAVE = new Set('have has had having'.split(' '));
const PUNCT_TAG_BY_CHAR = { '.': '.', ',': ',', ':': ':', ';': ':', '!': '.', '?': '.', '(': '-LRB-', ')': '-RRB-' };

export function punctTag(text) {
  if (PUNCT_TAG_BY_CHAR[text] !== undefined) return PUNCT_TAG_BY_CHAR[text];
  if (text === '$') return '$';
  if (text === '#') return '#';
  if (text === '\u201C') return '``';
  if (text === '\u201D' || text === '"') return "''";
  if (text === '-') return 'HYPH';
  return 'NFP';
}

export function tagRaw(tokens) {
  const tags = [];
  let prev = null, prevTag = null, quoteOpen = true;
  for (let i = 0; i < tokens.length; i++) {
    const w = tokens[i].text;
    const lw = w.toLowerCase();
    let t = null;
    if (/^\d/.test(w)) t = 'CD';
    else if (!/[A-Za-z0-9]/.test(w)) t = (/^["\u201C]$/.test(w) && quoteOpen ? '``' : punctTag(w));
    else if (/^['\u2018\u2019]/.test(w)) {
      const suf = w.toLowerCase().replace(/[\u2018\u2019]/g, "'");
      t = suf === "n't" ? 'RB' : (suf === "'s" ? 'POS' : (suf === "'ll" || suf === "'d" ? 'MD' : 'VBP'));
    }
    else if (w.length > 1 && w === w.toUpperCase()) t = 'NNP';
    else if (DET.has(lw)) {
      if (lw === 'a' && w === 'A' && prevTag !== null && /^(DT|NN|NNP|CD)$/.test(prevTag)) { t = 'NNP'; }
      else if (lw === 'that' || lw === 'this') {
        const next = tokens[i + 1] ? tagRaw([tokens[i + 1]])[0] : null;
        const verb = prev !== null && /^(VB|MD)/.test(prevTag);
        t = (!verb && (next === 'DT' || next === 'JJ' || next === 'NN' || next === 'NNS' || next === 'NNP' || next === 'CD')) ? 'DT' : 'IN';
      } else t = 'DT';
    }
    else if (PRP.has(lw)) t = 'PRP';
    else if (PRP_D.has(lw)) t = 'PRP$';
    else if (PREP.has(lw)) t = 'IN';
    else if (lw === 'to') t = 'TO';
    else if (CONJ.has(lw)) t = 'CC';
    else if (MOD.has(lw)) t = 'MD';
    else if (WH.has(lw)) t = (lw === 'which' || lw === 'what') ? 'WDT' : ((lw === 'who' || lw === 'whom' || lw === 'whose') ? 'WP' : 'WRB');
    else if (NUM_SCALE.has(lw) && prevTag === 'CD') t = 'CD';
    else if (RB.has(lw)) t = 'RB';
    else if (lw.endsWith('ly') && lw.length > 4) t = 'RB';
    else if (AUX_BE.has(lw) || AUX_HAVE.has(lw)) t = 'VBP';
    if (t === null) {
      if (lw.endsWith('ing') && lw.length > 4) t = 'VBG';
      else if (lw.endsWith('ed') && lw.length > 3) t = (AUX_HAVE.has(prev) || AUX_BE.has(prev)) ? 'VBN' : 'VBD';
      else if (lw.endsWith('s') && lw.length > 2 && !/(ss|us|is|ous|ics)$/.test(lw)) {
        const subj = prevTag === 'NN' || /^(PRP)$/.test(prevTag || '');
        t = (prev === 'he' || prev === 'she' || prev === 'it' || subj) ? 'VBZ' : 'NNS';
      }
      else if (prev === 'to' || MOD.has(prev) || AUX_HAVE.has(prev)) t = 'VB';
      else if (prev !== null && (DET.has(prev) || PRP_D.has(prev))) t = 'NN';
      else if (w[0] === w[0].toUpperCase() && i > 0) t = 'NNP';
      else t = 'NN';
    }
    tags.push(t);
    if (/^["\u201C\u201D]$/.test(w)) quoteOpen = !quoteOpen;
    prev = lw;
    prevTag = t;
  }
  return tags;
}

// spaCy's `subtokenize` regex from misaki/en.py (Kept verbatim, only the `regex` module's \p classes
// mapped onto JS's /u properties).
const SUBTOKEN_RE = new RegExp([
  "^['\u2018\u2019]+",
  "\\p{Lu}(?=\\p{Lu}\\p{Ll})",
  "(?:^-)?(?:\\d?[,.\\uFF0C]?\\d)+",
  "[-_]+",
  "['\u2018\u2019]{2,}",
  "\\p{L}*?(?:['\u2018\u2019]\\p{L})*?\\p{Ll}(?=\\p{Lu})",
  "\\p{L}+(?:['\u2018\u2019]\\p{L})*",
  "[^-_\\p{L}'\u2018\u2019\\d]",
  "['\u2018\u2019]+$",
].join('|'), 'gu');

const subtokenize = (word) => word.match(SUBTOKEN_RE) || [];

// ------------------------------------------------------------------ G2P pipeline (misaki/en.py)
const LINK_REGEX = /\[([^\]]+)\]\(([^\)]*)\)/g;

export class TokenContext {
  constructor(futureVowel = null, futureTo = false) {
    this.future_vowel = futureVowel;
    this.future_to = futureTo;
  }
}

export class EnG2P {
  constructor(data, opts = {}) {
    this.lexicon = new Lexicon(data);
    this.unk = opts.unk === undefined ? '' : opts.unk;
    this.stats = { fallback: 0, approx: 0, miss: [], tokens: 0 };
  }

  // The espeak fallback, precomputed: exact Python phonemes for every word the lexicon misses.
  fallback(tk) {
    const w = tk.text;
    let ps = this.lexicon.oov[w];
    if (ps === undefined) ps = this.lexicon.oov[w.toLowerCase()];
    if (ps !== undefined) { this.stats.fallback += 1; return [ps, 2]; }
    // Not in the espeak table: espeak is case-insensitive, so a capitalised form of a word the
    // lexicon knows reads the same. Use it instead of spelling the letters out (misaki would call
    // espeak here; this is the closest available reading and is counted separately).
    const lower = w.toLowerCase();
    if (lower in this.lexicon.lex) {
      this.stats.approx += 1;
      const v = this.lexicon.lex[lower];
      return [typeof v === 'object' ? v['DEFAULT'] : v, 3];
    }
    const [nnp, rating] = this.lexicon.getNNP(w);
    if (nnp !== null) { this.stats.fallback += 1; return [nnp, rating]; }
    if (this.stats.miss.length < 50) this.stats.miss.push(w);
    return [null, null];
  }

  static preprocess(text) {
    let result = '';
    const tokens = [];
    const features = {};
    let lastEnd = 0;
    text = text.replace(/^\s+/, '');
    LINK_REGEX.lastIndex = 0;
    let m;
    while ((m = LINK_REGEX.exec(text)) !== null) {
      result += text.slice(lastEnd, m.index);
      tokens.push(...text.slice(lastEnd, m.index).split(/\s+/).filter(Boolean));
      // Numeric payloads annotate stress/phonemes in misaki; not ported (accepted and ignored).
      result += m[1];
      tokens.push(m[1]);
      lastEnd = m.index + m[0].length;
    }
    if (lastEnd < text.length) {
      result += text.slice(lastEnd);
      tokens.push(...text.slice(lastEnd).split(/\s+/).filter(Boolean));
    }
    return [result, tokens, features];
  }

  tokenize(text, _tokens, _features) {
    const raw = tokenizeRaw(text);
    const tags = tagRaw(raw);
    return raw.map((r, i) => MToken(r.text, tags[i], r.ws));
  }

  static foldLeft(tokens) {
    const out = [];
    for (const tk of tokens) {
      if (out.length && !tk._.is_head) out.push(mergeTokens([out.pop(), tk], this.unk));
      else out.push(tk);
    }
    return out;
  }

  static retokenize(tokens) {
    const words = [];
    let currency = null;
    for (let i = 0; i < tokens.length; i++) {
      const token = tokens[i];
      let tks;
      if (token._.alias === null && token.phonemes === null) {
        tks = subtokenize(token.text).map((t) => MToken(t, token.tag, '', null,
          { is_head: true, num_flags: token._.num_flags, stress: token._.stress, prespace: false }));
      } else tks = [cloneToken(token)];
      if (!tks.length) tks = [cloneToken(token)];
      tks[tks.length - 1].whitespace = token.whitespace;
      for (let j = 0; j < tks.length; j++) {
        const tk = tks[j];
        if (tk._.alias !== null || tk.phonemes !== null) { /* already set */ }
        else if (tk.tag === '$' && tk.text in CURRENCIES) { currency = tk.text; tk.phonemes = ''; tk._.rating = 4; }
        else if (tk.tag === ':' && (tk.text === '-' || tk.text === '\u2013')) { tk.phonemes = '\u2014'; tk._.rating = 3; }
        else if (PUNCT_TAGS.has(tk.tag) && ![...tk.text].every((c) => /[a-z]/.test(c.toLowerCase()))) {
          tk.phonemes = (tk.tag in PUNCT_TAG_PHONEMES) ? PUNCT_TAG_PHONEMES[tk.tag]
            : [...tk.text].filter((c) => PUNCTS.has(c)).join('');
          tk._.rating = 4;
        }
        else if (currency !== null) {
          if (tk.tag !== 'CD') currency = null;
          else if (j + 1 === tks.length && (i + 1 === tokens.length || tokens[i + 1].tag !== 'CD')) tk._.currency = currency;
        }
        else if (j > 0 && j < tks.length - 1 && tk.text === '2'
                 && /[A-Za-z]/.test((tks[j - 1].text.slice(-1) + tks[j + 1].text[0]))) tk._.alias = 'to';
        if (tk._.alias !== null || tk.phonemes !== null) words.push(tk);
        else if (words.length && Array.isArray(words[words.length - 1])
                 && !words[words.length - 1][words[words.length - 1].length - 1].whitespace) {
          tk._.is_head = false;
          words[words.length - 1].push(tk);
        } else words.push(tk.whitespace ? tk : [tk]);
      }
    }
    return words.map((w) => (Array.isArray(w) && w.length === 1 ? w[0] : w));
  }

  static tokenContext(ctx, ps, token) {
    let vowel = ctx.future_vowel;
    if (ps) for (const c of ps) {
      if (VOWELS.has(c) || CONSONANTS.has(c) || NON_QUOTE_PUNCTS.has(c)) {
        vowel = NON_QUOTE_PUNCTS.has(c) ? null : VOWELS.has(c);
        break;
      }
    }
    const futureTo = token.text === 'to' || token.text === 'To' || (token.text === 'TO' && (token.tag === 'TO' || token.tag === 'IN'));
    return new TokenContext(vowel, futureTo);
  }

  static resolveTokens(tokens) {
    const text = tokens.slice(0, -1).map((tk) => tk.text + tk.whitespace).join('') + tokens[tokens.length - 1].text;
    const kinds = new Set();
    for (const c of text) {
      if (!SUBTOKEN_JUNKS.has(c)) kinds.add(isAlphaAscii(c) ? 0 : (isDigit(c) ? 1 : 2));
    }
    const prespace = text.includes(' ') || text.includes('/') || kinds.size > 1;
    for (let i = 0; i < tokens.length; i++) {
      const tk = tokens[i];
      if (tk.phonemes === null) {
        if (i === tokens.length - 1 && NON_QUOTE_PUNCTS.has(tk.text)) { tk.phonemes = tk.text; tk._.rating = 3; }
        else if ([...tk.text].every((c) => SUBTOKEN_JUNKS.has(c))) { tk.phonemes = ''; tk._.rating = 3; }
      } else if (i > 0) tk._.prespace = prespace;
    }
    if (prespace) return;
    const indices = [];
    tokens.forEach((tk, i) => { if (tk.phonemes) indices.push([tk.phonemes.includes(PRIMARY_STRESS), stressWeight(tk.phonemes), i]); });
    if (indices.length === 2 && tokens[indices[0][2]].text.length === 1) {
      const i = indices[1][2];
      tokens[i].phonemes = applyStress(tokens[i].phonemes, -0.5);
      return;
    }
    if (indices.length < 2 || indices.reduce((a, b) => a + (b[0] ? 1 : 0), 0) <= Math.floor((indices.length + 1) / 2)) return;
    const sorted = indices.slice().sort((a, b) => (a[0] - b[0]) || (a[1] - b[1]) || (a[2] - b[2]));
    for (const [, , i] of sorted.slice(0, Math.floor(sorted.length / 2))) {
      tokens[i].phonemes = applyStress(tokens[i].phonemes, -0.5);
    }
  }

  g2p(text) {
    let tokens, features;
    [text, tokens, features] = EnG2P.preprocess(text);
    tokens = this.tokenize(text, tokens, features);
    tokens = EnG2P.foldLeft(tokens);
    tokens = EnG2P.retokenize(tokens);
    let ctx = new TokenContext();
    for (let i = tokens.length - 1; i >= 0; i--) {
      const w = tokens[i];
      if (!Array.isArray(w)) {
        if (w.phonemes === null) [w.phonemes, w._.rating] = this.lexicon.call(cloneToken(w), ctx);
        if (w.phonemes === null) [w.phonemes, w._.rating] = this.fallback(cloneToken(w));
        ctx = EnG2P.tokenContext(ctx, w.phonemes, w);
        this.stats.tokens += 1;
        continue;
      }
      let left = 0, right = w.length, shouldFallback = false;
      while (left < right) {
        let tk = null;
        const anySet = w.slice(left, right).some((x) => x._.alias !== null || x.phonemes !== null);
        if (!anySet) tk = mergeTokens(w.slice(left, right));
        let ps = null, rating = null;
        if (tk !== null) [ps, rating] = this.lexicon.call(tk, ctx);
        if (ps !== null) {
          w[left].phonemes = ps;
          w[left]._.rating = rating;
          for (let x = left + 1; x < right; x++) { w[x].phonemes = ''; w[x]._.rating = rating; }
          ctx = EnG2P.tokenContext(ctx, ps, tk);
          right = left;
          left = 0;
        } else if (left + 1 < right) left += 1;
        else {
          right -= 1;
          tk = w[right];
          if (tk.phonemes === null) {
            if ([...tk.text].every((c) => SUBTOKEN_JUNKS.has(c))) { tk.phonemes = ''; tk._.rating = 3; }
            else { shouldFallback = true; break; }
          }
          left = 0;
        }
      }
      if (shouldFallback) {
        const tk = mergeTokens(w);
        [w[0].phonemes, w[0]._.rating] = this.fallback(tk);
        for (let j = 1; j < w.length; j++) { w[j].phonemes = ''; w[j]._.rating = w[0]._.rating; }
      } else {
        EnG2P.resolveTokens(w);
      }
    }
    const merged = tokens.map((tk) => (Array.isArray(tk) ? mergeTokens(tk, this.unk) : tk));
    for (const tk of merged) {
      if (tk.phonemes) tk.phonemes = tk.phonemes.split('\u027E').join('T').split('\u0294').join('t');
    }
    return merged.map((tk) => (tk.phonemes === null ? this.unk : tk.phonemes) + tk.whitespace).join('');
  }
}

// ------------------------------------------------------------------ entry points
function loadDataFromDisk() {
  if (!NODE) throw new Error('createEnG2P(): no data passed and not running under Node');
  const here = NODE.path.dirname(NODE.url.fileURLToPath(import.meta.url));
  return JSON.parse(NODE.fs.readFileSync(NODE.path.join(here, 'data', EN_DATA_FILE), 'utf8'));
}

export function createEnG2P(opts = {}) {
  const t0 = performance.now();
  const data = opts.data || loadDataFromDisk();
  const engine = new EnG2P(data, opts);
  engine.loadMs = performance.now() - t0;
  engine.dataBytes = JSON.stringify(data).length;
  return engine;
}

// Browser: fetch the single JSON file, then build. Lazy like the Chinese bundle.
export async function fetchEnG2PData(baseUrl = new URL('./data/', import.meta.url), fetchAsset = null) {
  let buf;
  if (fetchAsset) {                              // page-supplied loader (`.gz` on hosts that do not compress)
    buf = await fetchAsset(EN_DATA_FILE);
  } else {
    const url = new URL(EN_DATA_FILE, baseUrl);
    const r = await fetch(url);
    if (!r.ok) throw new Error(`EN G2P data ${EN_DATA_FILE}: HTTP ${r.status} ${r.statusText}`);
    buf = await r.arrayBuffer();
  }
  return { data: JSON.parse(new TextDecoder().decode(buf)), bytes: buf.byteLength };
}

export async function createEnG2PBrowser(opts = {}) {
  const t0 = performance.now();
  if (opts.data) {
    const engine = new EnG2P(opts.data, opts);
    engine.loadMs = performance.now() - t0;
    engine.dataBytes = opts.dataBytes || 0;
    return { engine, loadMs: engine.loadMs, dataBytes: engine.dataBytes };
  }
  const { data, bytes } = await fetchEnG2PData(opts.dataUrl, opts.fetchAsset);
  const engine = new EnG2P(data, opts);
  engine.loadMs = performance.now() - t0;
  engine.dataBytes = bytes;
  return { engine, loadMs: engine.loadMs, fetchMs: engine.loadMs, dataBytes: bytes };
}

// ------------------------------------------------------------------ CLI (parity gate + debugging)
if (NODE && process.argv[1] && NODE.url.fileURLToPath(import.meta.url) === NODE.path.resolve(process.argv[1])) {
  const argv = process.argv.slice(2);
  const arg = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
  const inFile = arg('--in');
  const outFile = arg('--out');
  const showTokens = argv.includes('--tokens');
  const en = createEnG2P({});
  const zh = (await import('./g2p.mjs')).createG2P({ prenorm: true });
  const raw = JSON.parse(NODE.fs.readFileSync(inFile, 'utf8'));
  const results = raw.map((row) => {
    const text = typeof row === 'string' ? row : row.text;
    const kind = typeof row === 'string' ? 'en' : (row.kind || 'en');
    const t0 = performance.now();
    const ps = kind === 'en' ? en.g2p(text) : zh.g2p(text, (run) => en.g2p(run));
    const out = { text, kind, ps, ms: performance.now() - t0 };
    if (showTokens) out.tokens = en.tokenize(text, null, null).map((t) => [t.text, t.tag]);
    return out;
  });
  const payload = { results, stats: en.stats };
  if (outFile) NODE.fs.writeFileSync(outFile, JSON.stringify(payload));
  else process.stdout.write(JSON.stringify(payload));
}
