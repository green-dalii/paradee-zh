// Browser-side reimplementation of the *exact* Python chain used by scripts/paradee_zh.py for
// Chinese: cn2an.transform(text,'an2cn') -> ZHG2P.map_punctuation -> regex en/zh split ->
// misaki.zh_frontend.ZHFrontend(zh segment) [jieba.posseg + tone_sandhi + pypinyin(large_pinyin)
// + erhua + ZH_MAP].
//
// No npm dependencies, no network. Data files live next to this module in ./data (built by
// build_data.py from the very packages the deployment runtime imports).
//
// Design rule: every function below is a line-by-line port of a named Python function. Where the
// port is *not* exact, the comment says so (only documented known gap: Python `\d` == Unicode
// decimal digits, JS `\d` == ASCII, and Python len/index are code points -- both are handled by
// iterating code points explicitly where Python iterates characters).
//
// CLI:
//   node g2p.mjs --in sentences.json --out out.json [--no-jieba] [--pruned] [--no-sandhi]
//                [--no-cn2an] [--tier han] [--dump-segs] [--timing]
// input : JSON array of strings, or of objects with a "text" field
// output: {"results":[{text, ps, norm_text, segs?}], "load_ms":..., "n":...}

// Data access is the only environment-specific part. Node reads ./data with fs, a browser fetches
// it (createG2PBrowser below). The builtins are imported with top-level await *behind* the Node
// guard, so a browser importing this module never has to resolve a "node:" specifier. No algorithm
// below this block is environment-aware; the JS port is identical in both runtimes.
const NODE = await (async () => {
  const isNode = typeof process !== "undefined" && !!process.versions && !!process.versions.node;
  if (!isNode) return null;
  const fs = (await import("node:fs")).default;
  const path = (await import("node:path")).default;
  const { fileURLToPath } = await import("node:url");
  const here = path.dirname(fileURLToPath(import.meta.url));
  return { fs, path, fileURLToPath, DATA: path.join(here, "data") };
})();

// The six files a full bundle ships (data/sizes.json `total_shipped_full`); the pruned phrase table
// is the alternative and is never shipped alongside the full one.
export const G2P_DATA_FILES = [
  "py_numeric.json", "pinyin_chars.json", "pinyin_phrases.json",
  "jieba_dict.json", "posseg_model.json", "finalseg_model.json",
];
const UNK = "❓";
const MIN_FLOAT = -3.14e100;

// ------------------------------------------------------------------ Python-compatible primitives
// Python str.isspace() / regex \s for str patterns (JS \s differs at \ufeff / \x1c-\x1f).
const PY_SPACE = new Set([
  ..."\t\n\v\f\r \x1c\x1d\x1e\x1f\x85\xa0",
  "\u1680", "\u2028", "\u2029", "\u202f", "\u205f", "\u3000",
  ...Array.from({ length: 11 }, (_, i) => String.fromCharCode(0x2000 + i)),
]);
const isPySpace = (c) => PY_SPACE.has(c);
// python str.isnumeric() for tone_sandhi 一/个 rules: exact code-point range table (JS has no
// Numeric_Type property escape; \p{Nd} alone misses 七/百/两 and friends).
let PY_NUMERIC_RANGES = null;
function setNumericRanges(ranges) { PY_NUMERIC_RANGES = ranges; }
function isPyNumeric(c) {
  if (PY_NUMERIC_RANGES === null) throw new Error("py_numeric.json not loaded");
  const o = c.codePointAt(0);
  let lo = 0, hi = PY_NUMERIC_RANGES.length - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    const [a, b] = PY_NUMERIC_RANGES[mid];
    if (o < a) hi = mid - 1;
    else if (o > b) lo = mid + 1;
    else return true;
  }
  return false;
}
function pyStrip(s) {
  const cp = [...s];
  let a = 0, b = cp.length;
  while (a < b && isPySpace(cp[a])) a++;
  while (b > a && isPySpace(cp[b - 1])) b--;
  return cp.slice(a, b).join("");
}

// Python re.split(pattern_with_one_group, s): [text, group, text, group, ..., text]
function pySplit(re, s) {
  const g = new RegExp(re.source, "g");
  const out = [];
  let last = 0, m;
  while ((m = g.exec(s)) !== null) {
    out.push(s.slice(last, m.index));
    out.push(m[0]);
    last = m.index + m[0].length;
    if (m[0].length === 0) g.lastIndex++;
  }
  out.push(s.slice(last));
  return out;
}

// Python re.sub with a callable: an empty match is replaced *and* the following character is
// copied verbatim (verified against CPython 3.12: re.sub('x?', lambda m:'X', 'ab') == 'XaXbX');
// a null/undefined return keeps the matched text (cn2an relies on this).
function pySub(re, s, fn) {
  const g = new RegExp(re.source, "g");
  let out = "", pos = 0, m;
  while (pos <= s.length) {
    g.lastIndex = pos;
    m = g.exec(s);
    if (m === null) break;
    out += s.slice(pos, m.index);
    const r = fn(m);
    if (m[0].length === 0) {
      if (r !== null && r !== undefined) out += r;
      if (m.index < s.length) out += s[m.index];
      pos = m.index + 1;
    } else {
      out += r === null || r === undefined ? m[0] : r;
      pos = m.index + m[0].length;
    }
  }
  return out + s.slice(pos);
}

// ------------------------------------------------------------------ cn2an.an2cn (port of an2cn.py)
const NUMBER_LOW = { 0: "零", 1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八", 9: "九" };
const NUMBER_UP = { 0: "零", 1: "壹", 2: "贰", 3: "叁", 4: "肆", 5: "伍", 6: "陆", 7: "柒", 8: "捌", 9: "玖" };
const UNIT_LOW_ORDER = ["", "十", "百", "千", "万", "十", "百", "千", "亿", "十", "百", "千", "万", "十", "百", "千"];
const UNIT_UP_ORDER = ["", "拾", "佰", "仟", "万", "拾", "佰", "仟", "亿", "拾", "佰", "仟", "万", "拾", "佰", "仟"];

class An2CnError extends Error {}

function integerConvert(integerData, mode) {
  const numeral = mode === "low" ? NUMBER_LOW : mode === "up" ? NUMBER_UP : null;
  const unit = mode === "low" ? UNIT_LOW_ORDER : mode === "up" ? UNIT_UP_ORDER : null;
  if (!numeral) throw new An2CnError("error mode: " + mode);
  let s = BigInt(integerData).toString();            // python str(int(x)): drops leading zeros
  const n = s.length;
  if (n > unit.length) throw new An2CnError("超出数据范围");
  let out = "";
  for (let i = 0; i < n; i++) {
    const d = +s[i];
    if (d) {
      out += numeral[d] + unit[n - i - 1];
    } else {
      if (!((n - i - 1) % 4)) out += numeral[d] + unit[n - i - 1];
      if (i > 0 && out[out.length - 1] !== "零") out += numeral[d];
    }
  }
  out = out.replaceAll("零零", "零").replaceAll("零万", "万").replaceAll("零亿", "亿").replaceAll("亿万", "亿");
  out = out.replace(/^零+/, "").replace(/零+$/, "");   // python .strip("零")
  out = out.replace(/([万亿])零([一二三四五六七八九壹贰叁肆伍陆柒捌玖][千仟])/g, "$1$2");
  if (out.slice(0, 2) === "一十") out = out.slice(1);
  if (!out) out = "零";
  return out;
}

function decimalConvert(decimalData, oMode) {
  const numeral = oMode === "low" ? NUMBER_LOW : oMode === "up" ? NUMBER_UP : null;
  if (!numeral) throw new An2CnError("error mode: " + oMode);
  if (decimalData.length > 16) decimalData = decimalData.slice(0, 16);
  let out = decimalData.length ? "点" : "";
  for (const d of decimalData) out += numeral[+d];
  return out;
}

function directConvert(inputs) {
  let out = "";
  for (const d of inputs) out += d === "." ? "点" : NUMBER_LOW[+d];
  return out;
}

function an2cn(inputs, mode = "low") {
  if (inputs === null || inputs === undefined || inputs === "") throw new An2CnError("输入数据为空！");
  let s = String(inputs);
  for (const c of s) if (!"0123456789.-".includes(c)) throw new An2CnError("输入的数据不在转化范围内：" + c);
  let sign = "";
  if (s[0] === "-") { sign = "负"; s = s.slice(1); }
  let output;
  if (mode === "direct") {
    output = directConvert(s);
  } else {
    const parts = s.split(".");
    if (parts.length === 1) {
      output = integerConvert(parts[0], mode);
    } else if (parts.length === 2) {
      output = integerConvert(parts[0], mode) + decimalConvert(parts[1], mode);
    } else {
      throw new An2CnError("输入格式错误：" + s);
    }
  }
  return sign + output;
}

// ------------------------------------------------------------------ cn2an.transform(...,'an2cn')
const NUM_CHARS = "零〇一壹幺二贰两三叁四肆五伍六陆七柒八捌九玖";
const UNIT_CHARS = "十拾百佰千仟万亿";
const CN_NUM_UNITS = new Set([...NUM_CHARS, ...UNIT_CHARS]);
const MEASURE_WORDS = "斤|克|千克|公斤|吨|米|厘米|毫米|公里|升|毫升|元|角|分|个|只|条|张|块|瓶|杯|份|本|" +
  "辆|台|匹|头|位|亩|小时|分钟|秒|天|半";

const RE_RANGE = new RegExp("\\d+(\\.\\d+)?-\\d+(\\.\\d+)?(?=(" + MEASURE_WORDS + "))");
const RE_DATE = /(\d{2,4}年)?(\d{1,2}月)?(\d{1,2}日)?/;
const RE_FRACTION = /\d+\/\d+/;
const RE_PERCENT = /-?(\d+\.)?\d+%/;
const RE_CELSIUS = /\d+℃/;
const RE_NUMBER = /-?(\d+\.)?\d+/;

function subUtil(inputs, subMode) {
  if (!inputs) return null;                       // python: falls off the end -> None -> keep original
  try {
    if (subMode === "date") {
      let s = pySub(/\d+(?=年)/, inputs, (m) => an2cn(m[0], "direct"));
      return pySub(/\d+/, s, (m) => an2cn(m[0], "low"));
    } else if (subMode === "fraction") {
      const frac = pySub(/\d+/, inputs, (m) => an2cn(m[0], "low"));
      const [num, den] = [frac.split("/")[0], frac.split("/")[1]];
      return den + "分之" + num;
    } else if (subMode === "celsius") {
      return an2cn(inputs.slice(0, -1), "low") + "摄氏度";
    } else if (subMode === "percent") {
      return "百分之" + an2cn(inputs.slice(0, -1), "low");
    } else if (subMode === "range") {
      const parts = inputs.split("-");
      return an2cn(parts[0], "low") + "到" + an2cn(parts[1], "low");
    } else if (subMode === "number") {
      return an2cn(inputs, "low");
    } else if (subMode === "direct") {
      return an2cn(inputs, "direct");
    }
    throw new Error("error sub_mode: " + subMode);
  } catch (e) {
    return inputs;                                  // python warns and returns the input unchanged
  }
}

function cn2anTransformAn2Cn(inputs) {
  let s = pySub(RE_RANGE, inputs, (m) => subUtil(m[0], "range"));
  s = pySub(RE_DATE, s, (m) => subUtil(m[0], "date"));
  s = pySub(RE_FRACTION, s, (m) => subUtil(m[0], "fraction"));
  s = pySub(RE_PERCENT, s, (m) => subUtil(m[0], "percent"));
  s = pySub(RE_CELSIUS, s, (m) => subUtil(m[0], "celsius"));
  s = pySub(RE_NUMBER, s, (m) => subUtil(m[0], "number"));
  return s;
}

// ------------------------------------------------------------------ misaki pypinyin behaviour
// RE_HANS from pypinyin.constants (the SUPPORT_UCS4 / wide-build branch).
const HANS_RANGES = [
  [0x3007, 0x3007], [0xe815, 0xe864], [0xfa18, 0xfa18], [0x3400, 0x4dbf], [0x4e00, 0x9fff],
  [0xf900, 0xfaff], [0x20000, 0x2a6df], [0x2a703, 0x2b73f], [0x2b740, 0x2b81d],
  [0x2b825, 0x2bf6e], [0x2c029, 0x2ce93], [0x2d016, 0x2d016], [0x2d11b, 0x2ebd9],
  [0x2f80a, 0x2fa1f], [0x30000, 0x3134a], [0x300f7, 0x31288], [0x30edd, 0x30edd],
  [0x30ede, 0x30ede], [0x31350, 0x32389],
];
function isHansChar(c) {
  const o = c.codePointAt(0);
  for (const [lo, hi] of HANS_RANGES) if (o >= lo && o <= hi) return true;
  return false;
}

const ZH_MAP = {
  b: "ㄅ", p: "ㄆ", m: "ㄇ", f: "ㄈ", d: "ㄉ", t: "ㄊ", n: "ㄋ", l: "ㄌ", g: "ㄍ", k: "ㄎ", h: "ㄏ",
  j: "ㄐ", q: "ㄑ", x: "ㄒ", zh: "ㄓ", ch: "ㄔ", sh: "ㄕ", r: "ㄖ", z: "ㄗ", c: "ㄘ", s: "ㄙ",
  a: "ㄚ", o: "ㄛ", e: "ㄜ", ie: "ㄝ", ai: "ㄞ", ei: "ㄟ", ao: "ㄠ", ou: "ㄡ", an: "ㄢ", en: "ㄣ",
  ang: "ㄤ", eng: "ㄥ", er: "ㄦ", i: "ㄧ", u: "ㄨ", v: "ㄩ", ii: "ㄭ", iii: "十", ve: "月", ia: "压",
  ian: "言", iang: "阳", iao: "要", in: "阴", ing: "应", iong: "用", iou: "又", ong: "中", ua: "穵",
  uai: "外", uan: "万", uang: "王", uei: "为", uen: "文", ueng: "瓮", uo: "我", van: "元", vn: "云",
};
for (const p of ';:,.!?/—…"()“” 12345R') ZH_MAP[p] = p;

// ------------------------------------------------------------------ jieba (0.42.1) port
const RE_HAN_INTERNAL = /([\u4E00-\u9FD5a-zA-Z0-9+#&._]+)/;
const PY_SPACE_CLS = "[\\t-\\r \\x1c-\\x1f\\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000]";
const RE_SKIP_INTERNAL = new RegExp("(\\r\\n|" + PY_SPACE_CLS + ")");
const RE_HAN_DETAIL = /([\u4E00-\u9FD5]+)/;
const RE_SKIP_DETAIL = /([.0-9]+|[a-zA-Z0-9]+)/;
const RE_NUM = /^[.0-9]+/;
const RE_ENG = /^[a-zA-Z0-9]+/;
const RE_ENG1 = /^[a-zA-Z0-9]$/;
const RE_HAN_DEFAULT = /([\u4E00-\u9FD5a-zA-Z0-9+#&._%-]+)/;
const RE_SKIP_DEFAULT = RE_SKIP_INTERNAL;
const RE_FIN_HAN = /([\u4E00-\u9FD5]+)/;
const RE_FIN_SKIP = /([a-zA-Z0-9]+(?:\.\d+)?%?)/;

class Jieba {
  constructor(dictObj) {
    this.freq = new Map();          // Tokenizer.FREQ: words with their freq + every prefix with 0
    this.tag = new Map();           // posseg.word_tag_tab
    this.total = 0;
    for (const w in dictObj) {
      const [f, t] = dictObj[w];
      this.freq.set(w, f);
      this.tag.set(w, t);
      this.total += f;
    }
    for (const w in dictObj) {      // gen_pfdict(): add every prefix with freq 0 if absent
      for (let i = 1; i < w.length; i++) {
        const p = w.slice(0, i);
        if (!this.freq.has(p)) this.freq.set(p, 0);
      }
    }
  }

  getDAG(sentence) {
    const N = sentence.length;
    const DAG = new Array(N);
    for (let k = 0; k < N; k++) {
      const tmplist = [];
      let i = k;
      let frag = sentence.slice(k, i + 1);
      while (i < N && this.freq.has(frag)) {
        if (this.freq.get(frag)) tmplist.push(i);
        i++;
        frag = sentence.slice(k, i + 1);
      }
      if (!tmplist.length) tmplist.push(k);
      DAG[k] = tmplist;
    }
    return DAG;
  }

  calc(sentence, DAG) {
    const N = sentence.length;
    const route = new Array(N + 1);
    route[N] = [0, 0];
    const logtotal = Math.log(this.total);
    for (let idx = N - 1; idx >= 0; idx--) {
      let best = null, bestX = -1;
      for (const x of DAG[idx]) {
        const fr = this.freq.get(sentence.slice(idx, x + 1)) || 1;
        const v = Math.log(fr) - logtotal + route[x + 1][0];
        if (best === null || v > best || (v === best && x > bestX)) { best = v; bestX = x; }
      }
      route[idx] = [best, bestX];
    }
    return route;
  }

  // posseg.__cut_DAG
  cutDag(sentence, out) {
    const DAG = this.getDAG(sentence);
    const route = this.calc(sentence, DAG);
    let x = 0, buf = "";
    const N = sentence.length;
    while (x < N) {
      const y = route[x][1] + 1;
      const lw = sentence.slice(x, y);
      if (y - x === 1) {
        buf += lw;
      } else {
        if (buf) {
          if (buf.length === 1) out.push([buf, this.tag.get(buf) || "x"]);
          else if (!this.freq.get(buf)) {
            for (const t of this.cutDetail(buf)) out.push(t);
          } else {
            for (const ch of buf) out.push([ch, this.tag.get(ch) || "x"]);
          }
          buf = "";
        }
        out.push([lw, this.tag.get(lw) || "x"]);
      }
      x = y;
    }
    if (buf) {
      if (buf.length === 1) out.push([buf, this.tag.get(buf) || "x"]);
      else if (!this.freq.get(buf)) {
        for (const t of this.cutDetail(buf)) out.push(t);
      } else {
        for (const ch of buf) out.push([ch, this.tag.get(ch) || "x"]);
      }
    }
    return out;
  }

  // posseg.__cut_detail
  cutDetail(sentence) {
    const out = [];
    const blocks = pySplit(RE_HAN_DETAIL, sentence);
    for (let i = 0; i < blocks.length; i++) {
      const blk = blocks[i];
      if (i % 2 === 1) {
        for (const w of this.cutBlock(blk)) out.push(w);
      } else {
        const tmp = pySplit(RE_SKIP_DETAIL, blk);
        for (let j = 0; j < tmp.length; j++) {
          const x = tmp[j];
          if (!x) continue;
          if (RE_NUM.test(x)) out.push([x, "m"]);
          else if (RE_ENG.test(x)) out.push([x, "eng"]);
          else out.push([x, "x"]);
        }
      }
    }
    return out;
  }

  // posseg.__cut (character HMM)
  cut(sentence, blk) {
    const out = [];
    const posList = possegViterbi(blk, this.pstate);
    let begin = 0, nexti = 0;
    for (let i = 0; i < blk.length; i++) {
      const pos = posList[i][0];
      if (pos === "B") begin = i;
      else if (pos === "E") { out.push([blk.slice(begin, i + 1), posList[i][1]]); nexti = i + 1; }
      else if (pos === "S") { out.push([blk[i], posList[i][1]]); nexti = i + 1; }
    }
    if (nexti < blk.length) out.push([blk.slice(nexti), posList[nexti][1]]);
    return out;
  }

  // posseg.__cut_internal
  lcut(sentence) {
    const out = [];
    const blocks = pySplit(RE_HAN_INTERNAL, sentence);
    for (let i = 0; i < blocks.length; i++) {
      const blk = blocks[i];
      if (i % 2 === 1) {
        this.cutDag(blk, out);
      } else {
        const tmp = pySplit(RE_SKIP_INTERNAL, blk);
        for (let j = 0; j < tmp.length; j++) {
          const x = tmp[j];
          if (RE_SKIP_INTERNAL.test(x)) out.push([x, "x"]);
          else for (const xx of x) {
            if (RE_NUM.test(xx)) out.push([xx, "m"]);
            else if (RE_ENG.test(x)) out.push([xx, "eng"]);   // jieba bug: tests x, not xx
            else out.push([xx, "x"]);
          }
        }
      }
    }
    return out;
  }

  // jieba.Tokenizer.cut (HMM=True) -- used by tone_sandhi._split_word via cut_for_search
  cutDagPlain(sentence) {
    const DAG = this.getDAG(sentence);
    const route = this.calc(sentence, DAG);
    const out = [];
    let x = 0, buf = "";
    const N = sentence.length;
    while (x < N) {
      const y = route[x][1] + 1;
      const lw = sentence.slice(x, y);
      if (y - x === 1) {
        buf += lw;
      } else {
        if (buf) {
          if (buf.length === 1) out.push(buf);
          else if (!this.freq.get(buf)) for (const t of this.finalsegCut(buf)) out.push(t);
          else for (const ch of buf) out.push(ch);
          buf = "";
        }
        out.push(lw);
      }
      x = y;
    }
    if (buf) {
      if (buf.length === 1) out.push(buf);
      else if (!this.freq.get(buf)) for (const t of this.finalsegCut(buf)) out.push(t);
      else for (const ch of buf) out.push(ch);
    }
    return out;
  }

  cutBlock(blk) { return possegCut(this.pstate, blk); }

  cutTop(sentence) {
    const out = [];
    const blocks = pySplit(RE_HAN_DEFAULT, sentence);
    for (let i = 0; i < blocks.length; i++) {
      const blk = blocks[i];
      if (!blk) continue;
      if (i % 2 === 1) {
        for (const w of this.cutDagPlain(blk)) out.push(w);
      } else {
        const tmp = pySplit(RE_SKIP_DEFAULT, blk);
        for (let j = 0; j < tmp.length; j++) {
          const x = tmp[j];
          if (RE_SKIP_DEFAULT.test(x)) out.push(x);
          else for (const xx of x) out.push(xx);
        }
      }
    }
    return out;
  }

  cutForSearch(sentence) {
    const out = [];
    for (const w of this.cutTop(sentence)) {
      if (w.length > 2) {
        for (let i = 0; i < w.length - 1; i++) {
          const g2 = w.slice(i, i + 2);
          if (this.freq.get(g2)) out.push(g2);
        }
      }
      if (w.length > 3) {
        for (let i = 0; i < w.length - 2; i++) {
          const g3 = w.slice(i, i + 3);
          if (this.freq.get(g3)) out.push(g3);
        }
      }
      out.push(w);
    }
    return out;
  }

  finalsegCut(sentence) {
    const out = [];
    const blocks = pySplit(RE_FIN_HAN, sentence);
    for (let i = 0; i < blocks.length; i++) {
      const blk = blocks[i];
      if (i % 2 === 1) {
        for (const w of finsegCut(this.fstate, blk)) out.push(w);
      } else {
        const tmp = pySplit(RE_FIN_SKIP, blk);
        for (const x of tmp) if (x) out.push(x);
      }
    }
    return out;
  }
}

// posseg viterbi (jieba/posseg/viterbi.py) -- states are "B"+pos / "M"+pos / "E"+pos / "S"+pos
function possegViterbi(obs, model) {
  const { cst, start, trans, emit } = model;
  const allStates = model.allStates;
  const first = cst[obs[0]] || allStates;
  let V = new Map(), memPath = new Map();
  for (const y of first) {
    V.set(y, start[y] + (emit[y] ? (emit[y][obs[0]] ?? MIN_FLOAT) : MIN_FLOAT));
    memPath.set(y, "");
  }
  const Vs = [V], mps = [memPath];
  for (let t = 1; t < obs.length; t++) {
    const prevAll = mps[t - 1];
    const prevStates = [];
    for (const x of prevAll.keys()) if (trans[x] && Object.keys(trans[x]).length > 0) prevStates.push(x);
    const expect = new Set();
    for (const x of prevStates) for (const y of Object.keys(trans[x])) expect.add(y);
    const obsStates = [];
    const cand = cst[obs[t]] || allStates;
    for (const y of cand) if (expect.has(y)) obsStates.push(y);
    let states;
    if (!obsStates.length) states = expect.size ? [...expect] : allStates;
    else states = obsStates;
    const Vn = new Map(), mpn = new Map();
    for (const y of states) {
      let bestP = -Infinity, bestS = null;
      for (const y0 of prevStates) {
        const tr = trans[y0] ? (trans[y0][y] ?? -Infinity) : -Infinity;
        const em = emit[y] ? (emit[y][obs[t]] ?? MIN_FLOAT) : MIN_FLOAT;
        const p = Vs[t - 1].get(y0) + tr + em;
        if (bestS === null || p > bestP || (p === bestP && y0 > bestS)) { bestP = p; bestS = y0; }
      }
      Vn.set(y, bestP); mpn.set(y, bestS);
    }
    Vs.push(Vn); mps.push(mpn);
  }
  const last = Vs[Vs.length - 1];
  let bestP = -Infinity, bestS = null;
  for (const y of last.keys()) {
    const p = last.get(y);
    if (bestS === null || p > bestP || (p === bestP && y > bestS)) { bestP = p; bestS = y; }
  }
  const route = new Array(obs.length);
  let state = bestS;
  for (let i = obs.length - 1; i >= 0; i--) {
    route[i] = [state[0], state.slice(1)];
    state = mps[i].get(state);
  }
  return route;
}

// finalseg viterbi (jieba/finalseg/__init__.py): 4 states BMES, emission keyed by char
const PREV_STATUS = { B: "ES", M: "MB", S: "SE", E: "BM" };
function finsegViterbi(obs, model) {
  const { start, trans, emit } = model;
  const states = "BMES";
  let V = {}, path = {};
  for (const y of states) {
    V[y] = start[y] + (emit[y][obs[0]] ?? MIN_FLOAT);
    path[y] = [y];
  }
  for (let t = 1; t < obs.length; t++) {
    const Vn = {}, np = {};
    for (const y of states) {
      const em = emit[y][obs[t]] ?? MIN_FLOAT;
      let bestP = -Infinity, bestS = null;
      for (const y0 of PREV_STATUS[y]) {
        const p = V[y0] + (trans[y0][y] ?? MIN_FLOAT) + em;
        if (bestS === null || p > bestP || (p === bestP && y0 > bestS)) { bestP = p; bestS = y0; }
      }
      Vn[y] = bestP; np[y] = path[bestS].concat([y]);
    }
    V = Vn; path = np;
  }
  let bestP = -Infinity, bestS = null;
  for (const y of "ES") {
    const p = V[y];
    if (bestS === null || p > bestP || (p === bestP && y > bestS)) { bestP = p; bestS = y; }
  }
  return path[bestS];
}
function finsegCut(model, sentence) {
  const out = [];
  for (const sentenceBlock of [sentence]) {
    const posList = finsegViterbi(sentenceBlock, model);
    let begin = 0, nexti = 0;
    for (let i = 0; i < sentenceBlock.length; i++) {
      const pos = posList[i];
      if (pos === "B") begin = i;
      else if (pos === "E") { out.push(sentenceBlock.slice(begin, i + 1)); nexti = i + 1; }
      else if (pos === "S") { out.push(sentenceBlock[i]); nexti = i + 1; }
    }
    if (nexti < sentenceBlock.length) out.push(sentenceBlock.slice(nexti));
  }
  return out;
}
function possegCut(model, blk) {
  if (!blk) return [];
  const posList = possegViterbi(blk, model);
  const out = [];
  let begin = 0, nexti = 0;
  for (let i = 0; i < blk.length; i++) {
    const pos = posList[i][0];
    if (pos === "B") begin = i;
    else if (pos === "E") { out.push([blk.slice(begin, i + 1), posList[i][1]]); nexti = i + 1; }
    else if (pos === "S") { out.push([blk[i], posList[i][1]]); nexti = i + 1; }
  }
  if (nexti < blk.length) out.push([blk.slice(nexti), posList[nexti][1]]);
  return out;
}

// ------------------------------------------------------------------ pypinyin port
class PinyinTable {
  constructor(cfg, codeMap) {
    this.initials = cfg.initials;
    this.finals = cfg.finals;
    this.charCode = codeMap.chars;
    this.decode = (code) => {
      const out = [];
      for (let i = 0; i < code.length; i += 3) {
        const a = B64I[code[i]];
        const b = B64I[code[i + 1]] * 64 + B64I[code[i + 2]];
        out.push([this.initials[a], this.finals[b]]);
      }
      return out;
    };
  }
  buildTrie(phrases) {
    const root = { m: null, code: null };
    for (const k in phrases) {
      let node = root;
      for (const ch of k) {
        if (node.m === null) node.m = new Map();
        let nx = node.m.get(ch);
        if (nx === undefined) { nx = { m: null, code: null }; node.m.set(ch, nx); }
        node = nx;
      }
      node.code = phrases[k];
    }
    this.trie = root;
  }
  // mmseg.Seg.cut with no_non_phrases=True (pypinyin/seg/mmseg.py: `seg = Seg(p_set, True)`):
  // emit the LONGEST phrase key that is a prefix of `remain`, else a single character.
  walk(s, pos) {
    let node = this.trie, i = pos, keyEnd = -1;
    while (i < s.length && node.m !== null) {
      const nx = node.m.get(s[i]);
      if (nx === undefined) break;
      node = nx; i++;
      if (node.code !== null) keyEnd = i;
    }
    if (keyEnd < 0) return [s[pos], false];           // no key: yield one char
    return [s.slice(pos, keyEnd), true];
  }
}

const B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
const B64I = {};
for (let i = 0; i < B64.length; i++) B64I[B64[i]] = i;

// pypinyin.seg.simpleseg._seg: split into maximal han / non-han runs
function simpleSeg(s) {
  const cps = [...s];
  const out = [];
  let cur = "", flag = cps.length ? (isHansChar(cps[0]) ? 0 : 1) : 0;
  for (let n = 0; n < cps.length; n++) {
    const c = cps[n];
    const isHan = isHansChar(c);
    const f = isHan ? 0 : 1;
    if (n === 0) { flag = f; cur = c; continue; }
    if (f === flag) cur += c;
    else { out.push(cur); flag = f; cur = c; }
  }
  if (cur) out.push(cur);
  return out;
}

// lazy_pinyin(hans, style=INITIALS|FINALS_TONE3, neutral_tone_with_five=True) as (initials, finals)
function lazyPinyinPair(pt, word) {
  const initials = [], finals = [];
  for (const run of simpleSeg(word)) {
    const allHans = [...run].every(isHansChar) && run.length > 0;
    if (!allHans) {
      initials.push(run); finals.push(run);          // pypinyin handle_nopinyin: the run verbatim
      continue;
    }
    let pos = 0;
    while (pos < run.length) {
      const [seg, isKey] = pt.walk(run, pos);
      if (isKey) {
        for (const [i, f] of pt.decode(segLookup(pt, seg))) { initials.push(i); finals.push(f); }
      } else {
        for (const ch of seg) {
          const code = pt.charCode[ch];
          if (code === undefined) { initials.push(ch); finals.push(ch); }
          else { const [i, f] = pt.decode(code)[0]; initials.push(i); finals.push(f); }
        }
      }
      pos += seg.length;
    }
  }
  return [initials, finals];
}
function segLookup(pt, seg) { return pt.phraseCode[seg]; }

// ------------------------------------------------------------------ misaki tone_sandhi port
const MUST_NEURAL = new Set((
  "麻烦 麻利 鸳鸯 高粱 骨头 骆驼 马虎 首饰 馒头 馄饨 风筝 难为 队伍 阔气 闺女 门道 锄头 铺盖 铃铛 铁匠 " +
  "钥匙 里脊 里头 部分 那么 道士 造化 迷糊 连累 这么 这个 运气 过去 软和 转悠 踏实 跳蚤 跟头 趔趄 财主 " +
  "豆腐 讲究 记性 记号 认识 规矩 见识 裁缝 补丁 衣裳 衣服 衙门 街坊 行李 行当 蛤蟆 蘑菇 薄荷 葫芦 葡萄 " +
  "萝卜 荸荠 苗条 苗头 苍蝇 芝麻 舒服 舒坦 舌头 自在 膏药 脾气 脑袋 脊梁 能耐 胳膊 胭脂 胡萝 胡琴 胡同 " +
  "聪明 耽误 耽搁 耷拉 耳朵 老爷 老实 老婆 戏弄 将军 翻腾 罗嗦 罐头 编辑 结实 红火 累赘 糨糊 糊涂 精神 " +
  "粮食 簸箕 篱笆 算计 算盘 答应 笤帚 笑语 笑话 窟窿 窝囊 窗户 稳当 稀罕 称呼 秧歌 秀气 秀才 福气 祖宗 " +
  "砚台 码头 石榴 石头 石匠 知识 眼睛 眯缝 眨巴 眉毛 相声 盘算 白净 痢疾 痛快 疟疾 疙瘩 疏忽 畜生 生意 " +
  "甘蔗 琵琶 琢磨 琉璃 玻璃 玫瑰 玄乎 狐狸 状元 特务 牲口 牙碜 牌楼 爽快 爱人 热闹 烧饼 烟筒 烂糊 点心 " +
  "炊帚 灯笼 火候 漂亮 滑溜 溜达 温和 清楚 消息 浪头 活泼 比方 正经 欺负 模糊 槟榔 棺材 棒槌 棉花 核桃 " +
  "栅栏 柴火 架势 枕头 枇杷 机灵 本事 木头 木匠 朋友 月饼 月亮 暖和 明白 时候 新鲜 故事 收拾 收成 提防 " +
  "挖苦 挑剔 指甲 指头 拾掇 拳头 拨弄 招牌 招呼 抬举 护士 折腾 扫帚 打量 打算 打扮 打听 打发 扎实 扁担 " +
  "戒指 懒得 意识 意思 悟性 怪物 思量 怎么 念头 念叨 别人 快活 忙活 志气 心思 得罪 张罗 弟兄 开通 应酬 " +
  "庄稼 干事 帮手 帐篷 希罕 师父 师傅 巴结 巴掌 差事 工夫 岁数 屁股 尾巴 少爷 小气 小伙 将就 对头 对付 " +
  "寡妇 家伙 客气 实在 官司 学问 字号 嫁妆 媳妇 媒人 婆家 娘家 委屈 姑娘 姐夫 妯娌 妥当 妖精 奴才 女婿 " +
  "头发 太阳 大爷 大方 大意 大夫 多少 多么 外甥 壮实 地道 地方 在乎 困难 嘴巴 嘱咐 嘟囔 嘀咕 喜欢 喇嘛 " +
  "喇叭 商量 唾沫 哑巴 哈欠 哆嗦 咳嗽 和尚 告诉 告示 含糊 吓唬 后头 名字 名堂 合同 吆喝 叫唤 口袋 厚道 " +
  "厉害 千斤 包袱 包涵 匀称 勤快 动静 动弹 功夫 力气 前头 刺猬 刺激 别扭 利落 利索 利害 分析 出息 凑合 " +
  "凉快 冷战 冤枉 冒失 养活 关系 先生 兄弟 便宜 使唤 佩服 作坊 体面 位置 似的 伙计 休息 什么 人家 亲戚 " +
  "亲家 交情 云彩 事情 买卖 主意 丫头 丧气 两口 东西 东家 世故 不由 下水 下巴 上头 上司 丈夫 丈人 一辈 " +
  "那个 菩萨 父亲 母亲 咕噜 邋遢 费用 冤家 甜头 介绍 荒唐 大人 泥鳅 幸福 熟悉 计划 扑腾 蜡烛 姥爷 照顾 " +
  "喉咙 吉他 弄堂 蚂蚱 凤凰 拖沓 寒碜 糟蹋 倒腾 报复 逻辑 盘缠 喽啰 牢骚 咖喱 扫把 惦记"
).split(/\s+/));
const MUST_NOT_NEURAL = new Set((
  "男子 女子 分子 原子 量子 莲子 石子 瓜子 电子 人人 虎虎 幺幺 干嘛 学子 哈哈 数数 袅袅 局地 以下 娃哈哈 " +
  "花花草草 留得 耕地 想想 熙熙 攘攘 卵子 死死 冉冉 恳恳 佼佼 吵吵 打打 考考 整整 莘莘 落地 算子 家家户户 青青"
).split(/\s+/));
const SANDHI_PUNC = new Set([..."、：，；。？！“”‘’':,;.?!"]);

class ToneSandhi {
  constructor(jieba, pt) {
    this.jieba = jieba;
    this.pt = pt;
  }
  splitWord(word) {
    let wl = this.jieba.cutForSearch(word);
    wl = wl.slice().sort((a, b) => a.length - b.length);   // python sorted(..., reverse=False) stable
    const first = wl[0];
    const idx = word.indexOf(first);
    let list;
    if (idx === 0) list = [first, word.slice(first.length)];
    else list = [word.slice(0, word.length - first.length), first];
    return list;
  }
  neuralSandhi(word, pos, finals) {
    if (MUST_NOT_NEURAL.has(word)) return finals;
    const cps = [...word];
    for (let j = 0; j < cps.length; j++) {
      if (j - 1 >= 0 && cps[j] === cps[j - 1] && "nva".includes(pos[0])) {
        finals[j] = finals[j].slice(0, -1) + "5";
      }
    }
    const geIdx = word.indexOf("个");
    const last = cps[cps.length - 1];
    if (cps.length >= 1 && "吧呢啊呐噻嘛吖嗨哦哒滴哩哟喽啰耶喔诶".includes(last)) {
      finals[finals.length - 1] = finals[finals.length - 1].slice(0, -1) + "5";
    } else if (cps.length >= 1 && "的地得".includes(last)) {
      finals[finals.length - 1] = finals[finals.length - 1].slice(0, -1) + "5";
    } else if (cps.length === 1 && "了着过".includes(word) && ["ul", "uz", "ug"].includes(pos)) {
      finals[finals.length - 1] = finals[finals.length - 1].slice(0, -1) + "5";
    } else if (cps.length > 1 && "们子".includes(last) && ["r", "n"].includes(pos)) {
      finals[finals.length - 1] = finals[finals.length - 1].slice(0, -1) + "5";
    } else if (cps.length > 1 && "上下".includes(last) && ["s", "l", "f"].includes(pos)) {
      finals[finals.length - 1] = finals[finals.length - 1].slice(0, -1) + "5";
    } else if (cps.length > 1 && "来去".includes(last) && "上下进出回过起开".includes(cps[cps.length - 2])) {
      finals[finals.length - 1] = finals[finals.length - 1].slice(0, -1) + "5";
    } else if ((geIdx >= 1 && (isPyNumeric(cps[geIdx - 1]) || "几有两半多各整每做是".includes(cps[geIdx - 1])))
               || word === "个") {
      finals[geIdx] = finals[geIdx].slice(0, -1) + "5";
    } else {
      if (MUST_NEURAL.has(word) || MUST_NEURAL.has(word.slice(-2))) {
        finals[finals.length - 1] = finals[finals.length - 1].slice(0, -1) + "5";
      }
    }
    const wl = this.splitWord(word);
    const fl = [finals.slice(0, wl[0].length), finals.slice(wl[0].length)];
    for (let i = 0; i < wl.length; i++) {
      const w = wl[i];
      if (MUST_NEURAL.has(w) || MUST_NEURAL.has(w.slice(-2))) {
        fl[i][fl[i].length - 1] = fl[i][fl[i].length - 1].slice(0, -1) + "5";
      }
    }
    return fl[0].concat(fl[1]);
  }
  buSandhi(word, finals) {
    const cps = [...word];
    if (cps.length === 3 && cps[1] === "不") {
      finals[1] = finals[1].slice(0, -1) + "5";
    } else {
      for (let i = 0; i < cps.length; i++) {
        if (cps[i] === "不" && i + 1 < cps.length && finals[i + 1].slice(-1) === "4") {
          finals[i] = finals[i].slice(0, -1) + "2";
        }
      }
    }
    return finals;
  }
  yiSandhi(word, finals) {
    const cps = [...word];
    if (cps.includes("一") && cps.every((c) => c === "一" || isPyNumeric(c))) return finals;
    else if (cps.length === 3 && cps[1] === "一" && cps[0] === cps[2]) {
      finals[1] = finals[1].slice(0, -1) + "5";
    } else if (word.startsWith("第一")) {
      finals[1] = finals[1].slice(0, -1) + "1";
    } else {
      for (let i = 0; i < cps.length; i++) {
        if (cps[i] === "一" && i + 1 < cps.length) {
          if ("45".includes(finals[i + 1].slice(-1))) finals[i] = finals[i].slice(0, -1) + "2";
          else if (!SANDHI_PUNC.has(cps[i + 1])) finals[i] = finals[i].slice(0, -1) + "4";
        }
      }
    }
    return finals;
  }
  allToneThree(finals) { return finals.every((x) => x.slice(-1) === "3"); }
  threeSandhi(word, finals) {
    const n = [...word].length;
    if (n === 2 && this.allToneThree(finals)) {
      finals[0] = finals[0].slice(0, -1) + "2";
    } else if (n === 3) {
      const wl = this.splitWord(word);
      if (this.allToneThree(finals)) {
        if ([...wl[0]].length === 2) {
          finals[0] = finals[0].slice(0, -1) + "2";
          finals[1] = finals[1].slice(0, -1) + "2";
        } else if ([...wl[0]].length === 1) {
          finals[1] = finals[1].slice(0, -1) + "2";
        }
      } else {
        const w0 = [...wl[0]].length;
        const fl = [finals.slice(0, w0), finals.slice(w0)];
        if (fl.length === 2) {
          for (let i = 0; i < 2; i++) {
            if (this.allToneThree(fl[i]) && fl[i].length === 2) fl[i][0] = fl[i][0].slice(0, -1) + "2";
            else if (i === 1 && !this.allToneThree(fl[i]) && fl[i][0].slice(-1) === "3"
                     && fl[0][fl[0].length - 1].slice(-1) === "3") {
              fl[0][fl[0].length - 1] = fl[0][fl[0].length - 1].slice(0, -1) + "2";
            }
          }
          finals = fl[0].concat(fl[1]);
        }
      }
    } else if (n === 4) {
      const fl = [finals.slice(0, 2), finals.slice(2)];
      const out = [];
      for (const sub of fl) {
        if (this.allToneThree(sub)) sub[0] = sub[0].slice(0, -1) + "2";
        for (const x of sub) out.push(x);
      }
      finals = out;
    }
    return finals;
  }
  isReduplication(w) { return w.length === 2 && w[0] === w[1]; }
  mergeBu(seg) {
    const out = [];
    for (let i = 0; i < seg.length; i++) {
      let [word, pos] = seg[i];
      if (!["x", "eng"].includes(pos)) {
        const lastWord = i > 0 ? seg[i - 1][0] : null;
        if (lastWord === "不") word = lastWord + word;
      }
      const nextPos = i + 1 < seg.length ? seg[i + 1][1] : null;
      if (word !== "不" || nextPos === null || ["x", "eng"].includes(nextPos)) out.push([word, pos]);
    }
    return out;
  }
  mergeYi(seg) {
    let nseg = [], skipNext = false;
    for (let i = 0; i < seg.length; i++) {
      const [word, pos] = seg[i];
      if (skipNext) { skipNext = false; continue; }
      if (i - 1 >= 0 && word === "一" && i + 1 < seg.length && seg[i - 1][0] === seg[i + 1][0]
          && seg[i - 1][1] === "v" && !["x", "eng"].includes(seg[i + 1][1])) {
        nseg[nseg.length - 1] = [nseg[nseg.length - 1][0] + "一" + seg[i + 1][0], nseg[nseg.length - 1][1]];
        skipNext = true;
      } else {
        nseg.push([word, pos]);
      }
    }
    seg = nseg; nseg = [];
    for (let i = 0; i < seg.length; i++) {
      const [word, pos] = seg[i];
      if (nseg.length && nseg[nseg.length - 1][0] === "一" && !["x", "eng"].includes(pos)) {
        nseg[nseg.length - 1] = [nseg[nseg.length - 1][0] + word, nseg[nseg.length - 1][1]];
      } else nseg.push([word, pos]);
    }
    return nseg;
  }
  mergeReduplication(seg) {
    const out = [];
    for (let i = 0; i < seg.length; i++) {
      const [word, pos] = seg[i];
      if (out.length && word === out[out.length - 1][0] && !["x", "eng"].includes(pos)) {
        out[out.length - 1] = [out[out.length - 1][0] + seg[i][0], out[out.length - 1][1]];
      } else out.push([word, pos]);
    }
    return out;
  }
  subFinals(word) {
    const f = lazyPinyinPair(this.pt, word)[1];
    const cps = [...word];
    for (let i = 0; i < cps.length; i++) if (cps[i] === "嗯" && i < f.length) f[i] = "n2";
    return f;
  }
  mergeContinuousThreeTones(seg) {
    const sub = seg.map(([word, pos]) => (["x", "eng"].includes(pos) ? ["0"] : this.subFinals(word)));
    const mergeLast = new Array(seg.length).fill(false);
    const out = [];
    for (let i = 0; i < seg.length; i++) {
      const [word, pos] = seg[i];
      if (!["x", "eng"].includes(pos) && i - 1 >= 0 && this.allToneThree(sub[i - 1])
          && this.allToneThree(sub[i]) && !mergeLast[i - 1]) {
        if (!this.isReduplication(seg[i - 1][0]) && [...seg[i - 1][0]].length + [...seg[i][0]].length <= 3) {
          out[out.length - 1][0] = out[out.length - 1][0] + seg[i][0];
          mergeLast[i] = true;
        } else out.push([word, pos]);
      } else out.push([word, pos]);
    }
    return out;
  }
  mergeContinuousThreeTones2(seg) {
    const sub = seg.map(([word, pos]) => (["x", "eng"].includes(pos) ? ["0"] : this.subFinals(word)));
    const mergeLast = new Array(seg.length).fill(false);
    const out = [];
    for (let i = 0; i < seg.length; i++) {
      const [word, pos] = seg[i];
      if (!["x", "eng"].includes(pos) && i - 1 >= 0 && sub[i - 1][sub[i - 1].length - 1].slice(-1) === "3"
          && sub[i][0].slice(-1) === "3" && !mergeLast[i - 1]) {
        if (!this.isReduplication(seg[i - 1][0]) && [...seg[i - 1][0]].length + [...seg[i][0]].length <= 3) {
          out[out.length - 1][0] = out[out.length - 1][0] + seg[i][0];
          mergeLast[i] = true;
        } else out.push([word, pos]);
      } else out.push([word, pos]);
    }
    return out;
  }
  mergeEr(seg) {
    const out = [];
    for (let i = 0; i < seg.length; i++) {
      const [word, pos] = seg[i];
      if (i - 1 >= 0 && word === "儿" && !["x", "eng"].includes(out[out.length - 1][1])) {
        out[out.length - 1] = [out[out.length - 1][0] + seg[i][0], out[out.length - 1][1]];
      } else out.push([word, pos]);
    }
    return out;
  }
  preMergeForModify(seg) {
    seg = this.mergeBu(seg);
    seg = this.mergeYi(seg);
    seg = this.mergeReduplication(seg);
    seg = this.mergeContinuousThreeTones(seg);
    seg = this.mergeContinuousThreeTones2(seg);
    seg = this.mergeEr(seg);
    return seg;
  }
  modifiedTone(word, pos, finals) {
    finals = this.buSandhi(word, finals);
    finals = this.yiSandhi(word, finals);
    finals = this.neuralSandhi(word, pos, finals);
    finals = this.threeSandhi(word, finals);
    return finals;
  }
}

// ------------------------------------------------------------------ misaki zh_frontend port
const FRONTEND_PHRASES = {
  开户行: [["ka1i"], ["hu4"], ["hang2"]],
  发卡行: [["fa4"], ["ka3"], ["hang2"]],
  放款行: [["fa4ng"], ["kua3n"], ["hang2"]],
  茧行: [["jia3n"], ["hang2"]],
  行号: [["hang2"], ["ha4o"]],
  各地: [["ge4"], ["di4"]],
  借还款: [["jie4"], ["hua2n"], ["kua3n"]],
  时间为: [["shi2"], ["jia1n"], ["we2i"]],
  为准: [["we2i"], ["zhu3n"]],
  色差: [["se4"], ["cha1"]],
  嗲: [["dia3"]],
  呗: [["bei5"]],
  不: [["bu4"]],
  咗: [["zuo5"]],
  嘞: [["lei5"]],
  掺和: [["chan1"], ["huo5"]],
};
const MUST_ERHUA = new Set(["小院儿", "胡同儿", "范儿", "老汉儿", "撒欢儿", "寻老礼儿", "妥妥儿", "媳妇儿"]);
const NOT_ERHUA = new Set((
  "虐儿 为儿 护儿 瞒儿 救儿 替儿 有儿 一儿 我儿 俺儿 妻儿 拐儿 聋儿 乞儿 患儿 幼儿 孤儿 婴儿 婴幼儿 " +
  "连体儿 脑瘫儿 流浪儿 体弱儿 混血儿 蜜雪儿 舫儿 祖儿 美儿 应采儿 可儿 侄儿 孙儿 侄孙儿 女儿 男儿 " +
  "红孩儿 花儿 虫儿 马儿 鸟儿 猪儿 猫儿 狗儿 少儿"
).split(/\s+/));

class ZHFrontend {
  constructor(opts) {
    this.unk = UNK;
    this.punc = new Set([...";:,.!?—…\"()“”"]);
    this.sandhi = opts.sandhi;
    this.pt = opts.pt;
    this.jieba = opts.jieba;
    this.useErhua = opts.erhua !== false;
  }
  mergeErhua(initials, finals, word, pos) {
    const cps = [...word];
    for (let i = 0; i < finals.length; i++) {
      if (i === finals.length - 1 && cps[i] === "儿" && finals[i] === "er1") finals[i] = "er2";
    }
    if (!MUST_ERHUA.has(word) && (NOT_ERHUA.has(word) || ["a", "j", "nr"].includes(pos))) {
      return [initials, finals];
    }
    if (finals.length !== cps.length) return [initials, finals];
    const ni = [], nf = [];
    for (let i = 0; i < finals.length; i++) {
      if (i === finals.length - 1 && cps[i] === "儿" && ["er2", "er5"].includes(finals[i])
          && !NOT_ERHUA.has(word.slice(-2)) && nf.length) {
        nf[nf.length - 1] = nf[nf.length - 1].slice(0, -1) + "R" + nf[nf.length - 1].slice(-1);
      } else {
        ni.push(initials[i]); nf.push(finals[i]);
      }
    }
    return [ni, nf];
  }
  call(text, withErhua = true) {
    const tokens = [];
    let segCut = this.jieba.lcut(text);
    if (this.sandhi) segCut = this.sandhi.ts.preMergeForModify(segCut);
    for (let [word, pos] of segCut) {
      const cps = [...word];
      if (pos === "x" && cps.length && cps.reduce((a, b) => (a < b ? a : b)) >= "\u4e00"
          && cps.reduce((a, b) => (a > b ? a : b)) <= "\u9FFF") {
        pos = "X";
      } else if (pos !== "x" && this.punc.has(word)) {
        pos = "x";
      }
      const tk = { text: word, tag: pos, whitespace: "", phonemes: null };
      if (pos === "x" || pos === "eng") {
        if (word.length && ![...word].every(isPySpace)) {
          if (pos === "x" && this.punc.has(word)) tk.phonemes = word;
          tokens.push(tk);
        } else if (tokens.length) {
          tokens[tokens.length - 1].whitespace += word;
        }
        continue;
      } else if (tokens.length && !["x", "eng"].includes(tokens[tokens.length - 1].tag)
                 && !tokens[tokens.length - 1].whitespace) {
        tokens[tokens.length - 1].whitespace = "/";
      }
      let [subI, subF] = this.getInitialsFinals(word);
      if (this.sandhi) subF = this.sandhi.ts.modifiedTone(word, pos, subF);
      if (withErhua && this.useErhua) [subI, subF] = this.mergeErhua(subI, subF, word, pos);
      const phones = [];
      for (let i = 0; i < Math.min(subI.length, subF.length); i++) {
        const c = subI[i], v = subF[i];
        if (c) phones.push(c);
        if (v && (!this.punc.has(v) || v !== c)) phones.push(v);
      }
      let joined = phones.join("_").replaceAll("_eR", "_er").split("R").join("_R");
      joined = joined.replace(/(?=\d)/g, "_");
      tk.phonemes = joined.split("_").map((p) => (ZH_MAP[p] !== undefined ? ZH_MAP[p] : this.unk)).join("");
      tokens.push(tk);
    }
    let result = "";
    for (const tk of tokens) result += (tk.phonemes === null ? this.unk : tk.phonemes) + tk.whitespace;
    return result;
  }
  getInitialsFinals(word) {
    let [initials, finals] = lazyPinyinPair(this.pt, word);
    const cps = [...word];
    for (let i = 0; i < cps.length; i++) if (cps[i] === "嗯" && i < finals.length) finals[i] = "n2";
    const i2 = [], f2 = [];
    for (let k = 0; k < Math.min(initials.length, finals.length); k++) {
      const c = initials[k];
      let v = finals[k];
      if (/^i\d/.test(v)) {
        if (["z", "c", "s"].includes(c)) v = "ii" + v.slice(1);
        else if (["zh", "ch", "sh", "r"].includes(c)) v = "iii" + v.slice(1);
      }
      i2.push(c); f2.push(v);
    }
    return [i2, f2];
  }
}


// ---------------------------------------------------------------- runtime normalize_text port
// scripts/paradee_zh.py normalize_text(text, "zh"): rewrites currency/thousands/ISO-date/symbols/
// phone/ID/range/clock into text the G2P reads correctly. Only the zh branch; non-zh returns input.
const NORM_CURRENCY = { "HK$": "港元", "US$": "美元", "¥": "元", "￥": "元", "$": "美元", "€": "欧元", "£": "英镑" };
const NORM_NUM = String.raw`\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?`;
const NORM_SYMBOLS = { "℃": "摄氏度", "℉": "华氏度", "‰": "千分之", "°": "度", "×": "乘以", "÷": "除以",
  "≈": "约", "≤": "小于等于", "≥": "大于等于", "±": "正负", "→": "到", "～": "到", "~": "到" };
const NORM_CN_DIGIT = "零一二三四五六七八九";
function esc(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }
const _curKeys = Object.keys(NORM_CURRENCY).sort((a, b) => b.length - a.length).map(esc).join("|");
const _symKeys = Object.keys(NORM_SYMBOLS).sort((a, b) => b.length - a.length).map(esc).join("|");
const RE_NORM = {
  iso: /(?<!\d)(\d{4})[-–—/](\d{1,2})[-–—/](\d{1,2})(?!\d)[ \t]*/,
  version: /(?<![A-Za-z0-9])([vV])(\d+\.\d+\.\d+(?:\.\d+)*)(?![\d.])/,
  alnumHyphen: /([A-Za-z][A-Za-z0-9]*)[-–—](?=\d)/,
  modelScaleHyphen: /(?<=\d)[-–—](?=\d+(?:\.\d+)?[BMKT](?![A-Za-z]))/,
  thousands: /(?<=\d),(?=\d{3}(?!\d))/,
  currency: new RegExp("(" + _curKeys + ")\\s*(" + NORM_NUM + ")", "g"),
  multSuffix: /(?<=[\d%])\s*×(?!\s*\d)/,
  symbols: new RegExp(_symKeys, "g"),
  phone: /(?<![\d.])0?\d{2,4}(?:-\d{3,5}){1,3}(?![\d.])/,
  longDigits: /(?<![\d.])\d{10,}(?![\d.])/,
  pctRange: /(?<=%)\s*[-–—]\s*(?=\d+(?:\.\d+)?\s*%)/,
  range: /(?<=\d)\s*[-–—]\s*(?=\d)/,
  negative: /(?<![\d.\w])-(?=\d)/,
  clock: /(?<!\d)(\d{1,2}):(\d{2})(?![\d:])/,
};
const _digitByDigit = (s) => [...s].filter((c) => c >= "0" && c <= "9").map((c) => NORM_CN_DIGIT[+c]).join("");
function normalizeText(text, lang = "zh") {
  const lk = String(lang).toLowerCase();
  if (!(lk.startsWith("zh") || lk === "z" || lk === "cmn")) return text;
  const any = ["¥", "￥", "$", "€", "£"].some((c) => text.includes(c));
  const quick = (re, s) => { re.lastIndex = 0; return re.test(s); };
  if (!any && !text.includes(",") && !quick(RE_NORM.iso, text) && !quick(RE_NORM.version, text)
      && !quick(RE_NORM.alnumHyphen, text) && !quick(RE_NORM.symbols, text)
      && !quick(RE_NORM.phone, text) && !quick(RE_NORM.longDigits, text)
      && !/\d\s*[-–—]\s*\d/.test(text) && !quick(RE_NORM.pctRange, text)
      && !/(?<![\d.\w])-\d/.test(text) && !quick(RE_NORM.clock, text)) {
    return text;
  }
  let s = text;
  s = pySub(RE_NORM.iso, s, (m) => `${m[1]}年${+m[2]}月${+m[3]}日`);
  s = pySub(RE_NORM.version, s, (m) => `${m[1]} ${m[2].split(".").join("点")}`);
  s = pySub(RE_NORM.alnumHyphen, s, (m) => `${m[1]} `);
  s = pySub(RE_NORM.modelScaleHyphen, s, () => " ");
  s = pySub(RE_NORM.currency, s, (m) => m[2].replaceAll(",", "") + NORM_CURRENCY[m[1]]);
  s = pySub(RE_NORM.thousands, s, () => "");
  s = pySub(RE_NORM.multSuffix, s, () => "倍");
  s = pySub(RE_NORM.symbols, s, (m) => NORM_SYMBOLS[m[0]]);
  s = pySub(RE_NORM.phone, s, (m) => _digitByDigit(m[0]));
  s = pySub(RE_NORM.longDigits, s, (m) => _digitByDigit(m[0]));
  s = pySub(RE_NORM.clock, s, (m) => (m[2] === "00" ? `${m[1]}点整` : `${m[1]}点${m[2]}分`));
  s = pySub(RE_NORM.pctRange, s, () => "到");
  s = pySub(RE_NORM.range, s, () => "到");
  return pySub(RE_NORM.negative, s, () => "负");
}

// ------------------------------------------------------------------ ZHG2P (misaki/zh.py) port
const RE_SEG = /([A-Za-z '\-]*[A-Za-z][A-Za-z '\-]*)|([^A-Za-z]+)/g;

function mapPunctuation(text) {
  const pairs = [
    ["、", ", "], ["，", ", "], ["。", ". "], ["．", ". "], ["！", "! "], ["：", ": "], ["；", "; "],
    ["？", "? "], ["«", " “"], ["»", "” "], ["《", " “"], ["》", "” "], ["「", " “"], ["」", "” "],
    ["【", " “"], ["】", "” "], ["（", " ("], ["）", ") "],
  ];
  for (const [a, b] of pairs) text = text.split(a).join(b);
  return pyStrip(text);
}

export function createG2P(opts = {}) {
  const t0 = performance.now();
  const useJieba = opts.jieba !== false;
  const useSandhi = opts.sandhi !== false;
  const useCn2an = opts.cn2an !== false;
  const usePruned = opts.pruned === true;
  const tier = opts.tier || "full";
  const prenorm = opts.prenorm === true;
  const useErhua = opts.erhua !== false;   // runtime layer: scripts/paradee_zh.normalize_text              // "full" | "han" (的汉+标点 tier：无数字/拉丁)

  // `opts.data` (parsed JSON, keyed by file name) is how a browser supplies the tables; Node falls
  // back to reading ./data. The keys are the same files either way, so the engine is identical.
  const data = opts.data || null;
  const loadBreakdown = [];
  const loadJson = (f) => {
    const t = performance.now();
    let obj, bytes;
    if (data) {
      obj = data[f];
      if (!obj) throw new Error(`missing G2P data ${f}: pass it in createG2P({data}) ` +
                                "or fetch it with createG2PBrowser()");
      bytes = opts.dataBytes ? (opts.dataBytes[f] || 0) : 0;
    } else {
      if (!NODE) throw new Error("no data loader: Node builtins unavailable and opts.data not given");
      const txt = NODE.fs.readFileSync(NODE.path.join(NODE.DATA, f), "utf8");
      obj = JSON.parse(txt);
      bytes = txt.length;
    }
    loadBreakdown.push({ file: f, bytes, ms: performance.now() - t });
    return obj;
  };
  setNumericRanges(loadJson("py_numeric.json"));
  const pyCfg = loadJson("pinyin_chars.json");
  const phraseSrc = usePruned ? "pinyin_pruned.json" : "pinyin_phrases.json";
  const phrases = loadJson(phraseSrc);

  const pt = new PinyinTable(pyCfg, pyCfg);
  pt.phraseCode = phrases;
  {
    const t = performance.now();
    pt.buildTrie(phrases);
    loadBreakdown.push({ file: phraseSrc + " (trie build)", bytes: 0, ms: performance.now() - t,
                         entries: Object.keys(phrases).length });
  }

  const segMode = opts.seg || (useJieba ? "jieba" : "pinyin");   // jieba | pinyin | char
  const posConst = opts.posConst || null;                        // replace every POS with this
  let jieba = null;
  if (useJieba) {
    const dict = loadJson("jieba_dict.json");
    const model = loadJson("posseg_model.json");
    model.allStates = Object.keys(model.emit);
    jieba = new Jieba(dict);
    jieba.pstate = model;
    jieba.fstate = loadJson("finalseg_model.json");
    jieba.cutPossegBlock = (blk) => possegCut(model, blk);
  } else {
    // No jieba. Two stand-ins, both with POS unavailable (hardcoded "n"):
    //   pinyin: greedy longest pypinyin-phrase match (the best a pypinyin-only port can do)
    //   char  : every character is its own word (the floor)
    jieba = {
      lcut(sentence) {
        const out = [];
        for (const run of simpleSeg(sentence)) {
          const allHans = [...run].every(isHansChar) && run.length > 0;
          if (!allHans) {
            const tmp = pySplit(RE_SKIP_INTERNAL, run);
            for (let j = 0; j < tmp.length; j++) {
              const x = tmp[j];
              if (RE_SKIP_INTERNAL.test(x)) out.push([x, "x"]);
              else for (const xx of x) out.push([xx, RE_NUM.test(xx) ? "m" : RE_ENG.test(run) ? "eng" : "x"]);
            }
            continue;
          }
          if (segMode === "char") { for (const ch of run) out.push([ch, "n"]); continue; }
          let pos = 0;
          while (pos < run.length) {
            const [seg] = pt.walk(run, pos);
            out.push([seg, "n"]);
            pos += seg.length;
          }
        }
        return out;
      },
      cutForSearch(sentence) { return [...sentence]; },
    };
  }
  if (posConst) {
    const rawLcut = jieba.lcut.bind(jieba);
    jieba.lcut = (sentence) => rawLcut(sentence).map(([w, p]) =>
      [w, ["x", "eng", "m"].includes(p) ? p : posConst]);
  }
  const sandhi = useSandhi ? { ts: new ToneSandhi(jieba, pt) } : null;
  const fe = new ZHFrontend({ sandhi, pt, jieba, erhua: useErhua });

  const loadMs = performance.now() - t0;
  loadBreakdown.push({ file: "TOTAL", bytes: 0, ms: loadMs,
                       rss_mb: (typeof process !== "undefined" && process.memoryUsage) ? process.memoryUsage().rss / 1e6 : null });
  const load_breakdown = loadBreakdown;

  function g2p(text, enCallable = null) {
    if (!pyStrip(text)) return "";
    let norm = text;
    if (prenorm) norm = normalizeText(norm, "zh").replace(/[^\S ]/g, " ");
    if (useCn2an) norm = cn2anTransformAn2Cn(norm);
    norm = mapPunctuation(norm);
    const segments = [];
    let m;
    RE_SEG.lastIndex = 0;
    while ((m = RE_SEG.exec(norm)) !== null) {
      let en = m[1] === undefined ? "" : m[1];
      let zh = m[2] === undefined ? "" : m[2];
      en = pyStrip(en); zh = pyStrip(zh);
      if (zh) segments.push(fe.call(zh));
      else if (enCallable === null) segments.push(UNK);
      else segments.push(enCallable(en));
      if (m[0].length === 0) RE_SEG.lastIndex++;
    }
    return segments.join(" ");
  }

  return { g2p, loadMs, load_breakdown, fe, jieba, pt, opts: { useJieba, useSandhi, useCn2an, useErhua: useErhua, usePruned, prenorm, tier, segMode, posConst } };
}

// ------------------------------------------------------------------ browser entry points
// A browser cannot read ./data with fs, so it fetches the same six files and hands the parsed
// objects to the very same createG2P(). Nothing about the engine changes; only where bytes come
// from. Measured on the demo: 6.43 MB gzip total, ~0.9-1.6 s to fetch+parse on a local server.
export async function fetchG2PData(baseUrl = new URL("./data/", import.meta.url),
                                   files = G2P_DATA_FILES, fetchAsset = null) {
  const data = {}, dataBytes = {};
  for (const f of files) {                       // sequential: keeps the status line honest
    let buf;
    if (fetchAsset) {                            // page-supplied loader: `.gz` when the host does not compress
      buf = await fetchAsset(f);
    } else {
      const url = new URL(f, baseUrl);
      const r = await fetch(url);
      if (!r.ok) throw new Error(`G2P data ${f}: HTTP ${r.status} ${r.statusText}`);
      buf = await r.arrayBuffer();
    }
    dataBytes[f] = buf.byteLength;
    data[f] = JSON.parse(new TextDecoder().decode(buf));
    await new Promise((r2) => setTimeout(r2, 0));  // let the page paint between 1-9 MB parses
  }
  return { data, dataBytes };
}

// The page must run the SAME front end as `scripts/paradee_zh.py`: `tts()` calls
// `normalize_text(text, "zh")` before the G2P, so the browser has to do it too (`prenorm`).
// Without it "12,500 元" is read 十二、五百 and "2026-08-14" is read 二千零二十六负八负十四 -- a
// wrong reading, not a cosmetic difference. Keep the flag here, in one place, so the page and
// `scripts/build_web_demo.py --verify` cannot drift apart again.
export const PAGE_OPTS = { prenorm: true };

// Returns { engine, loadMs, dataBytes, load_breakdown } — loadMs = fetch + parse + trie build.
export async function createG2PBrowser(opts = {}) {
  const t0 = performance.now();
  const { data, dataBytes } = await fetchG2PData(opts.dataUrl, opts.files || G2P_DATA_FILES, opts.fetchAsset);
  const fetchMs = performance.now() - t0;
  const engine = createG2P({ ...PAGE_OPTS, ...opts, data, dataBytes });
  return {
    engine,
    loadMs: performance.now() - t0,
    fetchMs,
    dataBytes: Object.values(dataBytes).reduce((a, b) => a + b, 0),
    load_breakdown: engine.load_breakdown,
  };
}

// ------------------------------------------------------------------ CLI
if (NODE && process.argv[1] && NODE.fileURLToPath(import.meta.url) === NODE.path.resolve(process.argv[1])) {
  const argv = process.argv.slice(2);
  const arg = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
  const flag = (k) => argv.includes(k);
  const inFile = arg("--in");
  const outFile = arg("--out");
  const enStub = flag("--stub-en");
  const dumpSegs = flag("--dump-segs");
  const timing = flag("--timing");
  const engine = createG2P({
    prenorm: flag("--prenorm"),
    erhua: !flag("--no-erhua"),
    jieba: !flag("--no-jieba"),
    pruned: flag("--pruned"),
    sandhi: !flag("--no-sandhi"),
    cn2an: !flag("--no-cn2an"),
    tier: arg("--tier", "full"),
    seg: flag("--seg-chars") ? "char" : (flag("--no-jieba") ? "pinyin" : "jieba"),
    posConst: arg("--pos-const", null),
  });
  const raw = JSON.parse(NODE.fs.readFileSync(inFile === "-" ? 0 : inFile, "utf8"));
  const texts = raw.map((x) => (typeof x === "string" ? x : x.text));
  const results = [];
  const t0 = performance.now();
  for (const text of texts) {
    let ps = null, err = null;
    const ts = performance.now();
    try {
      ps = engine.g2p(text, enStub ? (en) => "<EN:" + en + ">" : null);
    } catch (e) {
      err = String(e && e.message ? e.message : e);
    }
    const r = { text, ps, err, ms: performance.now() - ts };
    if (dumpSegs) {
      try {
        let norm = engine.opts.useCn2an ? cn2anTransformAn2Cn(text) : text;
        norm = mapPunctuation(norm);
        r.norm_text = norm;
        const segSigs = [];
        RE_SEG.lastIndex = 0;
        let mm;
        while ((mm = RE_SEG.exec(norm)) !== null) {
          const zh = pyStrip(mm[2] === undefined ? "" : mm[2]);
          if (zh) segSigs.push(engine.jieba.lcut(zh).map(([w, p]) => w + "/" + p).join("|"));
          if (mm[0].length === 0) RE_SEG.lastIndex++;
        }
        r.segs = segSigs.join(" # ");
      } catch (e) { r.segs_err = String(e); }
    }
    results.push(r);
  }
  const total = performance.now() - t0;
  const out = {
    results,
    n: texts.length,
    load_ms: engine.loadMs,
    load_breakdown: engine.load_breakdown,
    total_ms: total,
    per_sentence_ms: total / Math.max(1, texts.length),
    opts: engine.opts,
    memory: process.memoryUsage ? process.memoryUsage() : null,
  };
  if (outFile) NODE.fs.writeFileSync(outFile, JSON.stringify(out));
  else process.stdout.write(JSON.stringify(out));
  if (timing) process.stderr.write(`load ${engine.loadMs.toFixed(0)} ms, ${out.per_sentence_ms.toFixed(3)} ms/sentence\n`);
}
