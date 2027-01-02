//! Complete Pure-Rust `Paradee v2.5` Engine (`P8M2`):
//!   1. Route 2 Mainland `g2pO` Neural Mandarin G2P (1.95 MB INT8 RoPE Conformer + 168 KB polyphone compounds)
//!      + Embedded English-only `PG2P` lexicon (zero `jieba`, zero `pypinyin`, zero spaCy/espeak, 0 GPL)
//!   2. `S3-v2 Harmonic-Sharp` 4-Step Flow-Matching Acoustic Model (12.19 MB INT8, dual-stream char+phoneme,
//!      Global RoPE Duration Predictor, U-Net Conv-DiT)
//!   3. MIT `charactr/vocos-mel-24khz` Vocoder (13.04 MB INT8 + `realfft` iSTFT)

use crate::model::SynthPiece;
use crate::nn::{BlasBackend, Scratch};
use crate::p8m2::P8m2File;
use crate::v25_ops::{
    adaln_convnext_block_tc, adaln_rope_attn_block_tc, apply_mask_cl, apply_mask_tc, build_rope_table,
    concat_ch, conformer_text_block_cached, conv1d2, conv1d2_raw, convnext_block_1d,
    layernorm_inplace, linear2, silu, transpose_cl_to_lc, transpose_lc_to_cl, upsample_nearest_2x,
    vocos_convnext_block_tc, RopeTable,
};
use flate2::read::GzDecoder;
use paradee_dsp::{VocosIstft, SR};
use paradee_g2p::en_g2p;
use paradee_g2p::pg2p::G2pDb;
use paradee_g2p::zh_tn::{cn2an_transform, map_punctuation, normalize_text};
use serde::Deserialize;
use std::cell::RefCell;
use std::collections::{HashMap, HashSet};
use std::io::Read;
use std::path::Path;

const CHAR_PAD: i64 = 0;
const CHAR_RARE_ZH: i64 = 1;
const CHAR_EN_WORD: i64 = 2;
const CHAR_EN_SPACE: i64 = 3;
const CHAR_PUNCT: i64 = 4;

const G2P_TOK_UNK: usize = 1;
const G2P_TOK_ASCII: usize = 2;
const G2P_TOK_DIGIT: usize = 3;
const G2P_TOK_PUNCT: usize = 4;

#[derive(Deserialize)]
struct RawG2pTables {
    char_vocab: HashMap<String, usize>,
    labels: Vec<String>,
    char2cands: HashMap<String, Vec<usize>>,
    active_polyphones: Vec<String>,
}

struct V25G2pAssets {
    poly_compounds: HashMap<String, Vec<(usize, String)>>,
    g2p_char_vocab: HashMap<char, usize>,
    labels: Vec<String>,
    char2cands: HashMap<char, Vec<usize>>,
    active_polyphones: HashSet<char>,
    en_db: G2pDb,
}

impl V25G2pAssets {
    fn from_p8m2(p8m: &P8m2File) -> Result<Self, String> {
        // 1. Decompress poly_compounds_gz
        let poly_gz = p8m.aux_slice("poly_compounds_gz")?;
        let mut poly_str = String::new();
        GzDecoder::new(poly_gz)
            .read_to_string(&mut poly_str)
            .map_err(|e| format!("decompress poly_compounds_gz: {e}"))?;
        let mut poly_compounds: HashMap<String, Vec<(usize, String)>> =
            serde_json::from_str(&poly_str).map_err(|e| format!("parse poly_compounds: {e}"))?;
        // Runtime hotfix for high-frequency spoken polyphone compound missed in v3.0.0 table (Public-400 zh-129).
        poly_compounds
            .entry("长得".to_string())
            .or_insert_with(|| vec![(0, "zhang3".to_string()), (1, "de5".to_string())]);

        // 2. Decompress g2p_tables_gz
        let tbl_gz = p8m.aux_slice("g2p_tables_gz")?;
        let mut tbl_str = String::new();
        GzDecoder::new(tbl_gz)
            .read_to_string(&mut tbl_str)
            .map_err(|e| format!("decompress g2p_tables_gz: {e}"))?;
        let raw_tbl: RawG2pTables =
            serde_json::from_str(&tbl_str).map_err(|e| format!("parse g2p_tables: {e}"))?;

        let mut g2p_char_vocab = HashMap::with_capacity(raw_tbl.char_vocab.len());
        for (k, v) in raw_tbl.char_vocab {
            let mut it = k.chars();
            if let (Some(c), None) = (it.next(), it.next()) {
                g2p_char_vocab.insert(c, v);
            }
        }
        let mut char2cands = HashMap::with_capacity(raw_tbl.char2cands.len());
        for (k, v) in raw_tbl.char2cands {
            let mut it = k.chars();
            if let (Some(c), None) = (it.next(), it.next()) {
                char2cands.insert(c, v);
            }
        }
        let mut active_polyphones = HashSet::with_capacity(raw_tbl.active_polyphones.len());
        for s in raw_tbl.active_polyphones {
            if let Some(c) = s.chars().next() {
                active_polyphones.insert(c);
            }
        }

        // 3. Load embedded English-only PG2P database
        let en_slice = p8m.aux_slice("en_pg2p")?;
        let en_db = G2pDb::from_bytes(en_slice.to_vec())?;

        Ok(Self {
            poly_compounds,
            g2p_char_vocab,
            labels: raw_tbl.labels,
            char2cands,
            active_polyphones,
            en_db,
        })
    }
}

#[inline]
fn is_cjk(c: char) -> bool {
    let o = c as u32;
    (0x4E00..=0x9FFF).contains(&o)
        || (0x3400..=0x4DBF).contains(&o)
        || (0xF900..=0xFAFF).contains(&o)
}

#[inline]
fn is_punct_char(c: char) -> bool {
    ";:,.!?—…\"()“”".contains(c)
}

fn zh_map_sym(k: &str) -> &'static str {
    match k {
        "b" => "ㄅ", "p" => "ㄆ", "m" => "ㄇ", "f" => "ㄈ", "d" => "ㄉ", "t" => "ㄊ",
        "n" => "ㄋ", "l" => "ㄌ", "g" => "ㄍ", "k" => "ㄎ", "h" => "ㄏ", "j" => "ㄐ",
        "q" => "ㄑ", "x" => "ㄒ", "zh" => "ㄓ", "ch" => "ㄔ", "sh" => "ㄕ", "r" => "ㄖ",
        "z" => "ㄗ", "c" => "ㄘ", "s" => "ㄙ",
        "a" => "ㄚ", "o" => "ㄛ", "e" => "ㄜ", "ie" => "ㄝ", "ai" => "ㄞ", "ei" => "ㄟ",
        "ao" => "ㄠ", "ou" => "ㄡ", "an" => "ㄢ", "en" => "ㄣ", "ang" => "ㄤ", "eng" => "ㄥ",
        "er" => "ㄦ", "i" => "ㄧ", "u" => "ㄨ", "v" => "ㄩ", "ii" => "ㄭ", "iii" => "十",
        "ve" => "月", "ia" => "压", "ian" => "言", "iang" => "阳", "iao" => "要", "in" => "阴",
        "ing" => "应", "iong" => "用", "iou" => "又", "ong" => "中", "ua" => "穵", "uai" => "外",
        "uan" => "万", "uang" => "王", "uei" => "为", "uen" => "文", "ueng" => "瓮", "uo" => "我",
        "van" => "元", "vn" => "云",
        _ => "",
    }
}

/// Exact port of `scripts/v25_g2p.py::pinyin_to_bopomofo`.
pub fn pinyin_to_bopomofo(py_raw: &str) -> String {
    let py = py_raw
        .trim()
        .to_ascii_lowercase()
        .replace("u:", "v")
        .replace('ü', "v");
    if py.is_empty() {
        return String::new();
    }
    let last = py.as_bytes()[py.len() - 1];
    let (body, tone) = if (b'1'..=b'5').contains(&last) {
        (&py[..py.len() - 1], last as char)
    } else {
        (py.as_str(), '5')
    };
    if body.is_empty() {
        return String::new();
    }

    let mut ini = "";
    let fin_owned: String;
    let fin: &str;

    if let Some(rest) = body.strip_prefix('y') {
        match rest {
            "i" | "in" | "ing" => fin = rest,
            "u" => fin = "v",
            "ue" => fin = "ve",
            "uan" => fin = "van",
            "un" => fin = "vn",
            "ou" => fin = "iou",
            "ong" => fin = "iong",
            "e" => fin = "ie",
            _ => {
                fin_owned = format!("i{rest}");
                fin = &fin_owned;
            }
        }
    } else if let Some(rest) = body.strip_prefix('w') {
        match rest {
            "u" => fin = "u",
            "ei" => fin = "uei",
            "en" => fin = "uen",
            "eng" => fin = "ueng",
            _ => {
                fin_owned = format!("u{rest}");
                fin = &fin_owned;
            }
        }
    } else {
        const INITIALS: &[&str] = &[
            "zh", "ch", "sh", "b", "p", "m", "f", "d", "t", "n", "l", "g", "k", "h", "j", "q",
            "x", "r", "z", "c", "s",
        ];
        let mut f_tmp = body;
        for &cand in INITIALS {
            if let Some(rem) = body.strip_prefix(cand) {
                ini = cand;
                f_tmp = rem;
                break;
            }
        }
        if matches!(ini, "j" | "q" | "x") {
            f_tmp = match f_tmp {
                "u" => "v",
                "ue" => "ve",
                "uan" => "van",
                "un" => "vn",
                o => o,
            };
        }
        if matches!(ini, "z" | "c" | "s") && f_tmp == "i" {
            f_tmp = "ii";
        } else if matches!(ini, "zh" | "ch" | "sh" | "r") && f_tmp == "i" {
            f_tmp = "iii";
        }
        match f_tmp {
            "iu" => f_tmp = "iou",
            "ui" => f_tmp = "uei",
            "un" => f_tmp = "uen",
            "ue" => f_tmp = "ve",
            "r" => f_tmp = "er",
            "m" | "n" | "ng" | "hm" | "hng" => {
                ini = "";
                f_tmp = "en";
            }
            "ê" | "ea" => f_tmp = "ie",
            "io" => f_tmp = "o",
            _ => {}
        }
        fin = f_tmp;
    }

    let mut out = String::with_capacity(8);
    if !ini.is_empty() {
        out.push_str(zh_map_sym(ini));
    }
    out.push_str(zh_map_sym(fin));
    out.push(tone);
    out
}

/// Deterministic Box-Muller N(0, 1) noise matching `paradee-dsp` SplitMix64 style (cross-platform exact).
pub fn v25_seeded_normal(seed: u64, n: usize, scale: f32) -> Vec<f32> {
    let mut state = if seed == 0 { 0xDEAD_BEEF_CAFE_BABE } else { seed };
    let next_u64 = |st: &mut u64| -> u64 {
        *st = st.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = *st;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    };
    let mut out = Vec::with_capacity(n);
    let inv = 1.0f64 / ((1u64 << 53) as f64);
    while out.len() < n {
        let u1 = (((next_u64(&mut state) >> 11) as f64) * inv).max(1e-12);
        let u2 = ((next_u64(&mut state) >> 11) as f64) * inv;
        let r = (-2.0 * u1.ln()).sqrt();
        let theta = 2.0 * std::f64::consts::PI * u2;
        out.push((r * theta.cos()) as f32 * scale);
        if out.len() < n {
            out.push((r * theta.sin()) as f32 * scale);
        }
    }
    out
}

/// Split string into alternating non-EN and EN-word runs (`[A-Za-z]+(?:['-][A-Za-z]+)*`).
fn split_en_runs(s: &str) -> Vec<(&str, bool)> {
    let bytes = s.as_bytes();
    let n = bytes.len();
    let mut out = Vec::new();
    let mut pos = 0usize;
    let mut i = 0usize;
    while i < n {
        if bytes[i].is_ascii_alphabetic() {
            let start = i;
            i += 1;
            while i < n {
                if bytes[i].is_ascii_alphabetic() {
                    i += 1;
                } else if (bytes[i] == b'\'' || bytes[i] == b'-')
                    && i + 1 < n
                    && bytes[i + 1].is_ascii_alphabetic()
                {
                    i += 2;
                } else {
                    break;
                }
            }
            if start > pos {
                out.push((&s[pos..start], false));
            }
            out.push((&s[start..i], true));
            pos = i;
        } else {
            i += 1;
        }
    }
    if pos < n {
        out.push((&s[pos..n], false));
    }
    out
}

/// Remove stray `-` directly before digits (when not preceded by a digit) inside non-EN spans:
/// true negatives were already converted to `负` by `normalize_text`, so any remaining `-`
/// before digits is a separator, never a minus sign.
fn strip_stray_minus_before_digit(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'-' && i + 1 < b.len() && b[i + 1].is_ascii_digit() {
            let prev_digit = i > 0 && b[i - 1].is_ascii_digit();
            if !prev_digit {
                out.push(' ');
                i += 1;
                continue;
            }
        }
        let ch = s[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

/// Split CamelCase identifiers (e.g. `FastAPI` -> `Fast API`, `VoxCPM` -> `Vox CPM`, `HTTPServer` -> `HTTP Server`).
fn split_camel_word(word: &str) -> String {
    let b = word.as_bytes();
    let has_lower = b.iter().any(|c| c.is_ascii_lowercase());
    let has_upper = b.iter().any(|c| c.is_ascii_uppercase());
    if !(has_lower && has_upper) {
        return word.to_string();
    }
    let mut out = String::with_capacity(word.len() + 4);
    for i in 0..b.len() {
        if i > 0 {
            let prev = b[i - 1];
            let cur = b[i];
            let next_lower = i + 1 < b.len() && b[i + 1].is_ascii_lowercase();
            let boundary = (prev.is_ascii_lowercase() && cur.is_ascii_uppercase())
                || (prev.is_ascii_uppercase() && cur.is_ascii_uppercase() && next_lower);
            if boundary {
                out.push(' ');
            }
        }
        out.push(b[i] as char);
    }
    out
}

/// Clean English phonemization using embedded `en_db` (which already contains data-driven lexicon entries)
/// + lexicon-guarded CamelCase splitting for unseen identifiers + weak-form `A` fix.
fn phonemize_en_clean(en_db: &G2pDb, text: &str) -> (String, Vec<i64>) {
    let trimmed = text.trim();
    let mut pre = String::with_capacity(trimmed.len() + 16);
    for (seg, is_word) in split_en_runs(trimmed) {
        if is_word && !en_db.en_lex_contains(seg) && !en_db.en_lex_contains(&seg.to_ascii_lowercase()) {
            pre.push_str(&split_camel_word(seg));
        } else {
            pre.push_str(seg);
        }
    }
    let mut ps = en_g2p::phonemize_en(en_db, &pre);
    if pre.contains(" A ") || pre.starts_with("A ") {
        ps = ps.replace(": ˈA ", ": ɐ ").replace("(ˈA ", "(ɐ ");
    }
    let mut cids = Vec::with_capacity(ps.chars().count());
    for c in ps.chars() {
        if c == ' ' {
            cids.push(CHAR_EN_SPACE);
        } else if is_punct_char(c) {
            cids.push(CHAR_PUNCT);
        } else {
            cids.push(CHAR_EN_WORD);
        }
    }
    (ps, cids)
}

/// Configuration for frame-level windowed streaming (`TTFA <= 80 ms`, zero model retraining).
///
/// Full-clause `NeuralG2P + TextEncoder + DurationPredictor` runs once (`2-4 ms`) to preserve
/// complete sentence-level prosody and Mandarin tone sandhi, then 2-step DiT + MIT Vocos decode
/// overlapping Mel windows (`left_ctx + chunk + right_ctx`) with raised-cosine OLA crossfading.
#[derive(Clone, Copy, Debug)]
pub struct StreamConfig {
    /// Core Mel frames in the first chunk (default 48 = 0.51s; emits 40 frames = 0.43s immediately).
    pub first_chunk_frames: usize,
    /// Core Mel frames in each subsequent chunk (default 64 = 0.68s).
    pub chunk_frames: usize,
    /// Left acoustic context frames for DiT + Vocos continuity (default 20 = 213ms).
    pub left_ctx_frames: usize,
    /// Right lookahead context frames for DiT + Vocos continuity (default 20 = 213ms).
    pub right_ctx_frames: usize,
    /// Raised-cosine crossfade overlap frames across adjacent chunk seams (default 8 = 85.3ms).
    pub xfade_frames: usize,
    /// Absorb a final tail shorter than this many frames into the previous chunk (default 24).
    pub min_tail_frames: usize,
}

impl Default for StreamConfig {
    fn default() -> Self {
        Self {
            first_chunk_frames: 48,
            chunk_frames: 64,
            left_ctx_frames: 20,
            right_ctx_frames: 20,
            xfade_frames: 8,
            min_tail_frames: 24,
        }
    }
}

/// One streamed 24 kHz mono f32 PCM chunk emitted by `ParadeeV25Engine::synth_sentence_stream`.
#[derive(Clone, Debug)]
pub struct StreamChunk {
    pub pcm: Vec<f32>,
    pub chunk_idx: usize,
    pub is_last_in_sent: bool,
    pub frame_start: usize,
    pub frame_end: usize,
}

/// Plan contiguous logical Mel frame chunks `[c_start, c_end)` covering `0..t_total`.
pub(crate) fn plan_stream_chunks(t_total: usize, cfg: StreamConfig) -> Vec<(usize, usize)> {
    if t_total == 0 {
        return Vec::new();
    }
    let first = cfg.first_chunk_frames.max(16);
    let step = cfg.chunk_frames.max(16);
    if t_total <= first + cfg.min_tail_frames {
        return vec![(0, t_total)];
    }
    let mut spans = Vec::new();
    let mut cur = 0usize;
    let mut idx = 0usize;
    while cur < t_total {
        let sz = if idx == 0 { first } else { step };
        let mut end = (cur + sz).min(t_total);
        if t_total > end && (t_total - end) < cfg.min_tail_frames {
            end = t_total;
        }
        spans.push((cur, end));
        cur = end;
        idx += 1;
    }
    spans
}

pub struct ParadeeV25Engine {
    pub p8m: P8m2File,
    assets: V25G2pAssets,
    istft: VocosIstft,
    backend: BlasBackend,
    scratch: RefCell<Scratch>,
}

impl ParadeeV25Engine {
    pub fn open(path: &Path) -> Result<Self, String> {
        #[cfg(target_os = "macos")]
        let default_backend = BlasBackend::Accelerate;
        #[cfg(not(target_os = "macos"))]
        let default_backend = BlasBackend::MatrixMultiply;
        Self::open_with_backend(path, default_backend)
    }

    pub fn open_with_backend(path: &Path, backend: BlasBackend) -> Result<Self, String> {
        let p8m = P8m2File::open(path)?;
        let assets = V25G2pAssets::from_p8m2(&p8m)?;
        let istft = VocosIstft::new(p8m.header.n_fft, p8m.header.hop_length);
        Ok(Self {
            p8m,
            assets,
            istft,
            backend,
            scratch: RefCell::new(Scratch::new(backend)),
        })
    }

    pub fn from_bytes(bytes: Vec<u8>) -> Result<Self, String> {
        #[cfg(target_os = "macos")]
        let default_backend = BlasBackend::Accelerate;
        #[cfg(not(target_os = "macos"))]
        let default_backend = BlasBackend::MatrixMultiply;
        let p8m = P8m2File::from_bytes(bytes)?;
        let assets = V25G2pAssets::from_p8m2(&p8m)?;
        let istft = VocosIstft::new(p8m.header.n_fft, p8m.header.hop_length);
        Ok(Self {
            p8m,
            assets,
            istft,
            backend: default_backend,
            scratch: RefCell::new(Scratch::new(default_backend)),
        })
    }

    pub fn backend(&self) -> BlasBackend {
        self.backend
    }

    /// Run Route 2 Mainland `g2pO` (168 KB compound table + 1.95 MB INT8 RoPE Conformer + phonetic sandhi).
    fn predict_pinyin(&self, text: &str, sc: &mut Scratch) -> Vec<Option<String>> {
        let chars: Vec<char> = text.chars().collect();
        let n = chars.len();
        let mut out: Vec<Option<String>> = vec![None; n];
        let mut lex_prior: Vec<Option<String>> = vec![None; n];

        // Step A: Longest-match (len 4..=2) in 168 KB polyphone-only compound table as a Bayesian log-prior
        // (never blindly overrides confident contextual NeuralG2P -> eliminates cross-word clobbering!)
        let mut i = 0usize;
        while i < n {
            let mut matched = false;
            for l in [4usize, 3, 2] {
                if i + l <= n {
                    let sub: String = chars[i..i + l].iter().collect();
                    if let Some(entries) = self.assets.poly_compounds.get(&sub) {
                        for (off, py) in entries {
                            if i + *off < n {
                                lex_prior[i + *off] = Some(py.clone());
                            }
                        }
                        i += l;
                        matched = true;
                        break;
                    }
                }
            }
            if !matched {
                i += 1;
            }
        }

        // Step B: Monophones & inactive polyphones take lex_prior or cands[0]; active polyphones run
        // 4-layer RoPE Conformer with Bayesian log-prior fusion (alpha = 4.5).
        const LEX_LOG_PRIOR: f32 = 4.5;
        let mut poly_pos = Vec::new();
        for (idx, &ch) in chars.iter().enumerate() {
            if let Some(cands) = self.assets.char2cands.get(&ch) {
                if cands.is_empty() {
                    if let Some(ref lp) = lex_prior[idx] {
                        out[idx] = Some(lp.clone());
                    }
                    continue;
                }
                if cands.len() == 1 || !self.assets.active_polyphones.contains(&ch) {
                    out[idx] = lex_prior[idx]
                        .clone()
                        .or_else(|| Some(self.assets.labels[cands[0]].clone()));
                } else {
                    poly_pos.push(idx);
                }
            } else if let Some(ref lp) = lex_prior[idx] {
                out[idx] = Some(lp.clone());
            }
        }

        if !poly_pos.is_empty() {
            // Clause-scoped NeuralG2P with synthetic post-punctuation space stripping (mirrors Python v25_g2p.py):
            // 1) `map_punctuation` maps `，` -> `", "` (double `<PUNCT>` [4,4]), skewing CPP book-title priors;
            //    skipping ASCII spaces right after punctuation restores exact single-token `[4]`.
            // 2) Scoping each Conformer pass to its clause eliminates cross-clause attention bleeding.
            let is_clause_end = |c: char| matches!(c, '，' | '。' | '！' | '？' | '；' | ',' | '.' | '!' | '?' | ';');
            let is_punct_pre = |c: char| matches!(c, '，' | '。' | '！' | '？' | '；' | '：' | '、' | ',' | '.' | '!' | '?' | ';' | ':');

            let mut clauses: Vec<(usize, usize)> = Vec::new();
            let mut c_start = 0usize;
            let mut idx_c = 0usize;
            while idx_c < n {
                if is_clause_end(chars[idx_c]) {
                    idx_c += 1;
                    while idx_c < n && (is_clause_end(chars[idx_c]) || chars[idx_c] == ' ') {
                        idx_c += 1;
                    }
                    clauses.push((c_start, idx_c));
                    c_start = idx_c;
                } else {
                    idx_c += 1;
                }
            }
            if c_start < n {
                clauses.push((c_start, n));
            }

            let dim = self.p8m.header.g2p_cfg.dim;
            let n_layers = self.p8m.header.g2p_cfg.layers;
            let nw = self.p8m.vec_f32("g2p.norm.weight");
            let nb = self.p8m.vec_f32("g2p.norm.bias");
            let n_labels = self.p8m.header.g2p_cfg.n_labels;

            for (cs, ce) in clauses {
                let c_poly: Vec<usize> = poly_pos.iter().copied().filter(|&p| p >= cs && p < ce).collect();
                if c_poly.is_empty() {
                    continue;
                }
                let mut compact_chars: Vec<char> = Vec::with_capacity(ce - cs);
                let mut orig_to_compact: Vec<usize> = vec![usize::MAX; ce - cs];
                let mut prev_ch = '\0';
                for orig_i in cs..ce {
                    let ch_i = chars[orig_i];
                    if ch_i == ' ' && is_punct_pre(prev_ch) {
                        continue;
                    }
                    orig_to_compact[orig_i - cs] = compact_chars.len();
                    compact_chars.push(ch_i);
                    prev_ch = ch_i;
                }
                let nc = compact_chars.len();
                let mut x = vec![0.0f32; nc * dim];
                for (idx, &ch) in compact_chars.iter().enumerate() {
                    let tid = if let Some(&id) = self.assets.g2p_char_vocab.get(&ch) {
                        id
                    } else if is_cjk(ch) {
                        G2P_TOK_UNK
                    } else if ch.is_ascii_digit() {
                        G2P_TOK_DIGIT
                    } else if ch.is_ascii_alphabetic() {
                        G2P_TOK_ASCII
                    } else {
                        G2P_TOK_PUNCT
                    };
                    self.p8m.embed_row("g2p.emb.weight", tid, &mut x[idx * dim..(idx + 1) * dim], false);
                }
                let rope_g2p = build_rope_table(nc, dim / 4);
                for li in 0..n_layers {
                    conformer_text_block_cached(&self.p8m, sc, &mut x, nc, dim, 4, &rope_g2p, &format!("g2p.blocks.{li}"));
                }
                layernorm_inplace(&mut x, nc, dim, Some(&nw), Some(&nb), 1e-6);

                let k = c_poly.len();
                let mut q_h = vec![0.0f32; k * dim];
                for (qi, &pos) in c_poly.iter().enumerate() {
                    let ci = orig_to_compact[pos - cs];
                    if ci < nc {
                        q_h[qi * dim..(qi + 1) * dim].copy_from_slice(&x[ci * dim..(ci + 1) * dim]);
                    }
                }
                let logits = linear2(&self.p8m, sc, &q_h, k, "g2p.head.weight", Some("g2p.head.bias"));
                for (qi, &pos) in c_poly.iter().enumerate() {
                    let cands = &self.assets.char2cands[&chars[pos]];
                    let row = &logits[qi * n_labels..(qi + 1) * n_labels];
                    let lp = lex_prior[pos].as_deref();
                    let mut best_c = cands[0];
                    let mut best_v = row[best_c]
                        + if lp == Some(self.assets.labels[best_c].as_str()) { LEX_LOG_PRIOR } else { 0.0 };
                    for &c in &cands[1..] {
                        let v = row[c]
                            + if lp == Some(self.assets.labels[c].as_str()) { LEX_LOG_PRIOR } else { 0.0 };
                        if v > best_v {
                            best_v = v;
                            best_c = c;
                        }
                    }
                    out[pos] = Some(self.assets.labels[best_c].clone());
                }
            }
        }

        // Step C: Lightweight phonetic tone sandhi (`不`, `一`, `3+3`)
        // Note: erhua (`儿` -> `r5` vs `er2`), `调`, `铺`, and code-switched `和` are ALL resolved
        // end-to-end by the 4-layer RoPE Conformer NeuralG2P above (ZERO hardcoded lists!).
        const ORD_PREV: &str = "第初零〇一二三四五六七八九十百千万";
        for idx in 0..n {
            let Some(ref cur) = out[idx] else { continue };
            if cur == "r5" {
                continue;
            }
            let nxt_t = if idx + 1 < n {
                out[idx + 1]
                    .as_deref()
                    .filter(|&s| s != "r5")
                    .and_then(|s| s.bytes().last())
                    .filter(|b| (b'1'..=b'5').contains(b))
                    .map(|b| b as char)
            } else {
                None
            };
            let prev_is_ord = idx > 0 && ORD_PREV.contains(chars[idx - 1]);
            if chars[idx] == '不' && cur == "bu4" && nxt_t == Some('4') {
                out[idx] = Some("bu2".to_string());
            } else if chars[idx] == '一' && cur == "yi1" && !prev_is_ord {
                if nxt_t == Some('4') {
                    out[idx] = Some("yi2".to_string());
                } else if matches!(nxt_t, Some('1' | '2' | '3')) {
                    out[idx] = Some("yi4".to_string());
                }
            }
        }
        for idx in 0..n.saturating_sub(1) {
            let both_t3 = out[idx].as_deref().map_or(false, |s| s.ends_with('3'))
                && out[idx + 1].as_deref().map_or(false, |s| s.ends_with('3'));
            if both_t3 {
                if let Some(ref mut s) = out[idx] {
                    s.pop();
                    s.push('2');
                }
            }
        }
        out
    }

    /// Clean bilingual phonemization returning `(ps, token_ids, char_ids)` with strict `OOV == 0` check.
    pub fn phonemize(&self, text: &str, lang_or_voice: &str) -> Result<(String, Vec<i64>, Vec<i64>), String> {
        let low = lang_or_voice.to_ascii_lowercase();
        let is_en = low.starts_with("en") || low.starts_with("af_") || low.starts_with("am_") || low == "a";
        let lang_str = if is_en { "en" } else { "zh" };
        let norm_raw = normalize_text(text.trim(), lang_str);
        // Normalize any non-space whitespace to ASCII space
        let norm: String = norm_raw
            .chars()
            .map(|c| if c.is_whitespace() { ' ' } else { c })
            .collect();
        let norm = norm.trim();
        if norm.is_empty() {
            return Ok((String::new(), vec![0, 0], vec![0, 0]));
        }

        let mut sc = self.scratch.borrow_mut();
        let (ps_final, cids_final) = if is_en {
            phonemize_en_clean(&self.assets.en_db, norm)
        } else {
            let mut ps_out: Vec<char> = Vec::new();
            let mut cid_out: Vec<i64> = Vec::new();

            // Pass 1: Normalize non-EN spans and concatenate full sentence so g2pO Conformer sees
            // complete cross-English context (fixes e.g. `把 cache 和 timeout 调好`).
            let mut seg_infos: Vec<(String, bool, bool)> = Vec::new();
            let mut full_ctx = String::with_capacity(norm.len() + 32);
            for (seg, is_en_run) in split_en_runs(norm) {
                if seg.is_empty() {
                    continue;
                }
                if is_en_run {
                    full_ctx.push_str(seg);
                    seg_infos.push((seg.to_string(), true, false));
                } else {
                    let seg_safe = strip_stray_minus_before_digit(seg);
                    let zh_dig = if seg_safe.chars().any(|c| c.is_ascii_digit()) {
                        cn2an_transform(&seg_safe)
                    } else {
                        seg_safe
                    };
                    let zh_norm = map_punctuation(&zh_dig);
                    let had_lead_space = zh_norm.starts_with(' ');
                    full_ctx.push_str(&zh_norm);
                    seg_infos.push((zh_norm, false, had_lead_space));
                }
            }

            let full_pinyins = self.predict_pinyin(&full_ctx, &mut sc);
            let mut ctx_char_off = 0usize;

            for (seg_str, is_en_run, had_lead_space) in seg_infos {
                let seg_chars: Vec<char> = seg_str.chars().collect();
                let seg_clen = seg_chars.len();
                let seg_pys = &full_pinyins[ctx_char_off..ctx_char_off + seg_clen];
                ctx_char_off += seg_clen;

                if is_en_run {
                    // Standalone uppercase `A` inside Mandarin/CS (e.g. "A4 纸", "方案A") is letter /eɪ/, never weak /ɐ/.
                    let (en_ps, en_cids) = if seg_str == "A" {
                        ("ˈA".to_string(), vec![CHAR_EN_WORD, CHAR_EN_WORD])
                    } else {
                        phonemize_en_clean(&self.assets.en_db, &seg_str)
                    };
                    if en_ps.is_empty() {
                        continue;
                    }
                    if !ps_out.is_empty() && *ps_out.last().unwrap() != ' ' {
                        ps_out.push(' ');
                        cid_out.push(CHAR_EN_SPACE);
                    }
                    ps_out.extend(en_ps.chars());
                    cid_out.extend(en_cids);
                } else {
                    let zh_stripped = seg_str.trim();
                    if zh_stripped.is_empty() {
                        continue;
                    }
                    let first_ch = zh_stripped.chars().next().unwrap();
                    let need_space = !ps_out.is_empty()
                        && (had_lead_space || cid_out.last().copied() == Some(CHAR_EN_WORD))
                        && *ps_out.last().unwrap() != ' '
                        && !",.!?;:，。！？；：、)".contains(first_ch);
                    if need_space {
                        ps_out.push(' ');
                        cid_out.push(CHAR_EN_SPACE);
                    }

                    // Align stripped window inside seg_chars / seg_pys
                    let mut l_trim = 0usize;
                    while l_trim < seg_clen && seg_chars[l_trim].is_whitespace() {
                        l_trim += 1;
                    }
                    let mut r_trim = seg_clen;
                    while r_trim > l_trim && seg_chars[r_trim - 1].is_whitespace() {
                        r_trim -= 1;
                    }
                    for k in l_trim..r_trim {
                        let ch_c = seg_chars[k];
                        match seg_pys[k].as_deref() {
                            Some("r5") => {
                                // Retroflex erhua predicted by NeuralG2P: insert 'R' right before the previous syllable's tone digit!
                                if let Some(&last_ch) = ps_out.last() {
                                    if matches!(last_ch, '1'..='5') {
                                        let tone_ch = ps_out.pop().unwrap();
                                        let tone_cid = cid_out.pop().unwrap();
                                        let er_cid = self.p8m.s3_char_vocab.get(&ch_c).copied().unwrap_or(CHAR_RARE_ZH);
                                        ps_out.push('R');
                                        cid_out.push(er_cid);
                                        ps_out.push(tone_ch);
                                        cid_out.push(tone_cid);
                                        continue;
                                    }
                                }
                                let bopo = pinyin_to_bopomofo("er2");
                                let cid = self.p8m.s3_char_vocab.get(&ch_c).copied().unwrap_or(CHAR_RARE_ZH);
                                for bc in bopo.chars() {
                                    ps_out.push(bc);
                                    cid_out.push(cid);
                                }
                            }
                            Some(py) => {
                                let bopo = pinyin_to_bopomofo(py);
                                if !bopo.is_empty() && bopo.chars().all(|x| self.p8m.in_vocab(x)) {
                                    let cid = self.p8m.s3_char_vocab.get(&ch_c).copied().unwrap_or(CHAR_RARE_ZH);
                                    for bc in bopo.chars() {
                                        ps_out.push(bc);
                                        cid_out.push(cid);
                                    }
                                }
                            }
                            None => {
                                if self.p8m.in_vocab(ch_c) && ch_c != '/' {
                                    ps_out.push(ch_c);
                                    cid_out.push(if ch_c == ' ' { CHAR_EN_SPACE } else { CHAR_PUNCT });
                                }
                            }
                        }
                    }
                }
            }

            // Collapse repeated spaces & strip any trailing/leading spaces or `/`
            let mut clean_ps = String::with_capacity(ps_out.len() * 2);
            let mut clean_cids = Vec::with_capacity(cid_out.len());
            for (ch, cid) in ps_out.into_iter().zip(cid_out.into_iter()) {
                if ch == '/' {
                    continue;
                }
                if ch == ' ' && (clean_ps.is_empty() || clean_ps.ends_with(' ')) {
                    continue;
                }
                clean_ps.push(ch);
                clean_cids.push(cid);
            }
            while clean_ps.ends_with(' ') {
                clean_ps.pop();
                clean_cids.pop();
            }
            (clean_ps, clean_cids)
        };

        // Hard OOV assertion (AGENTS.md #2)
        let mut tids = Vec::with_capacity(ps_final.chars().count() + 2);
        tids.push(0);
        let mut bad = Vec::new();
        for c in ps_final.chars() {
            if let Some(&id) = self.p8m.vocab.get(&c) {
                tids.push(id);
            } else if !bad.contains(&c) {
                bad.push(c);
            }
        }
        if !bad.is_empty() {
            return Err(format!("OOV phonemes {bad:?} in text={text:?} ps={ps_final:?}"));
        }
        tids.push(0);

        let mut cids = Vec::with_capacity(cids_final.len() + 2);
        cids.push(CHAR_PAD);
        cids.extend(cids_final);
        cids.push(CHAR_PAD);
        debug_assert_eq!(tids.len(), cids.len());
        Ok((ps_final, tids, cids))
    }

    /// Run `S3-v2` U-Net Conv-DiT velocity decoder once: `(x_t [100, T], t) -> v [100, T]`,
    /// reusing pre-projected `stem_cond [192, t0]`, `w_stem_x [192, 100*3]`, masks, and RoPE tables
    /// across all ODE steps, and running all AdaLN blocks directly in `[T, C]` (zero inner transposes).
    #[allow(clippy::too_many_arguments)]
    fn run_unet_decoder(
        &self,
        sc: &mut Scratch,
        x_t: &[f32],
        t_val: f32,
        t_orig: usize,
        t0: usize,
        w_stem_x: &[f32],
        stem_cond: &[f32],
        mask0: &[f32],
        mask1: &[f32],
        mask2: &[f32],
        key_mask1: &[bool],
        key_mask2: &[bool],
        rope_t1: &RopeTable,
        rope_t2: &RopeTable,
    ) -> Vec<f32> {
        let mel_dim = 100usize;
        let t1 = t0 / 2;
        let t2 = t0 / 4;

        // Pad only x_t [100, t_orig] -> [100, t0]; cond [324, t0] was pre-projected once before the ODE loop!
        let mut x_pad = vec![0.0f32; mel_dim * t0];
        for c in 0..mel_dim {
            x_pad[c * t0..c * t0 + t_orig].copy_from_slice(&x_t[c * t_orig..(c + 1) * t_orig]);
        }

        // SinusoidalTimeEmb (freq_dim=96, dim=128)
        let half = 48usize;
        let mut sin_emb = vec![0.0f32; 96];
        let ln10k = 10000.0f32.ln();
        for i in 0..half {
            let freq = (-ln10k * (i as f32) / (half as f32)).exp();
            let (s, c) = (t_val * freq * 1000.0).sin_cos();
            sin_emb[i] = s;
            sin_emb[half + i] = c;
        }
        let mut te0 = linear2(
            &self.p8m,
            sc,
            &sin_emb,
            1,
            "s3.decoder.time_emb.mlp.0.weight",
            Some("s3.decoder.time_emb.mlp.0.bias"),
        );
        for v in te0.iter_mut() {
            *v = silu(*v);
        }
        let te = linear2(
            &self.p8m,
            sc,
            &te0,
            1,
            "s3.decoder.time_emb.mlp.2.weight",
            Some("s3.decoder.time_emb.mlp.2.bias"),
        );
        let te_silu: Vec<f32> = te.iter().map(|&v| silu(v)).collect();

        // Stem (100-ch conv on x_t + precomputed 324-ch cond conv + bias) + Level 0 (192, t0) in [T, C]
        let (mut h0_cl, _) = conv1d2_raw(w_stem_x, None, sc, &x_pad, mel_dim, t0, 192, 3, 1, 1);
        for i in 0..h0_cl.len() {
            h0_cl[i] += stem_cond[i];
        }
        apply_mask_cl(&mut h0_cl, 192, t0, mask0);
        let mut h0_tc = transpose_cl_to_lc(&h0_cl, 192, t0);
        for li in 0..2 {
            adaln_convnext_block_tc(&self.p8m, sc, &mut h0_tc, 192, t0, &te_silu, mask0, &format!("s3.decoder.d0.{li}"));
        }
        let h0 = transpose_lc_to_cl(&h0_tc, t0, 192);

        // Down 1 + Level 1 (240, t1) in [T, C]
        let (mut h1_cl, _) = conv1d2(
            &self.p8m,
            sc,
            &h0,
            192,
            t0,
            "s3.decoder.down1.weight",
            Some("s3.decoder.down1.bias"),
            4,
            2,
            1,
        );
        apply_mask_cl(&mut h1_cl, 240, t1, mask1);
        let mut h1_tc = transpose_cl_to_lc(&h1_cl, 240, t1);
        for li in 0..2 {
            adaln_convnext_block_tc(&self.p8m, sc, &mut h1_tc, 240, t1, &te_silu, mask1, &format!("s3.decoder.d1_conv.{li}"));
        }
        adaln_rope_attn_block_tc(
            &self.p8m,
            sc,
            &mut h1_tc,
            240,
            t1,
            4,
            false,
            &te_silu,
            mask1,
            key_mask1,
            rope_t1,
            "s3.decoder.d1_attn",
        );
        let h1 = transpose_lc_to_cl(&h1_tc, t1, 240);

        // Down 2 + Bottleneck (288, t2) in [T, C]
        let (mut h2_cl, _) = conv1d2(
            &self.p8m,
            sc,
            &h1,
            240,
            t1,
            "s3.decoder.down2.weight",
            Some("s3.decoder.down2.bias"),
            4,
            2,
            1,
        );
        apply_mask_cl(&mut h2_cl, 288, t2, mask2);
        let mut h2_tc = transpose_cl_to_lc(&h2_cl, 288, t2);
        for li in 0..4 {
            adaln_rope_attn_block_tc(
                &self.p8m,
                sc,
                &mut h2_tc,
                288,
                t2,
                6,
                true,
                &te_silu,
                mask2,
                key_mask2,
                rope_t2,
                &format!("s3.decoder.mid.{li}"),
            );
        }
        let h2 = transpose_lc_to_cl(&h2_tc, t2, 288);

        // Up 1 (288 + 240 -> 240, t1) in [T, C]
        let u1_up = upsample_nearest_2x(&h2, 288, t2);
        let u1_cat = concat_ch(&u1_up, &h1);
        let (mut u1_cl, _) = conv1d2(
            &self.p8m,
            sc,
            &u1_cat,
            288 + 240,
            t1,
            "s3.decoder.up2_fuse.weight",
            Some("s3.decoder.up2_fuse.bias"),
            3,
            1,
            1,
        );
        apply_mask_cl(&mut u1_cl, 240, t1, mask1);
        let mut u1_tc = transpose_cl_to_lc(&u1_cl, 240, t1);
        for li in 0..2 {
            adaln_convnext_block_tc(&self.p8m, sc, &mut u1_tc, 240, t1, &te_silu, mask1, &format!("s3.decoder.u1_conv.{li}"));
        }
        adaln_rope_attn_block_tc(
            &self.p8m,
            sc,
            &mut u1_tc,
            240,
            t1,
            4,
            false,
            &te_silu,
            mask1,
            key_mask1,
            rope_t1,
            "s3.decoder.u1_attn",
        );
        let u1 = transpose_lc_to_cl(&u1_tc, t1, 240);

        // Up 0 (240 + 192 -> 192, t0) in [T, C] -> directly feeds Final AdaLN (zero extra transpose!)
        let u0_up = upsample_nearest_2x(&u1, 240, t1);
        let u0_cat = concat_ch(&u0_up, &h0);
        let (u0_cl, _) = conv1d2(
            &self.p8m,
            sc,
            &u0_cat,
            240 + 192,
            t0,
            "s3.decoder.up1_fuse.weight",
            Some("s3.decoder.up1_fuse.bias"),
            3,
            1,
            1,
        );
        let mut out_lc = transpose_cl_to_lc(&u0_cl, 192, t0);
        apply_mask_tc(&mut out_lc, t0, 192, mask0);
        for li in 0..2 {
            adaln_convnext_block_tc(&self.p8m, sc, &mut out_lc, 192, t0, &te_silu, mask0, &format!("s3.decoder.u0.{li}"));
        }

        // Final AdaLN + Projection (192 -> 100) directly on `out_lc`
        let f_ada = linear2(
            &self.p8m,
            sc,
            &te_silu,
            1,
            "s3.decoder.final_ada.weight",
            Some("s3.decoder.final_ada.bias"),
        );
        let sh = &f_ada[0..192];
        let sc_v = &f_ada[192..384];
        layernorm_inplace(&mut out_lc, t0, 192, None, None, 1e-6);
        for t in 0..t0 {
            let row = &mut out_lc[t * 192..(t + 1) * 192];
            for c in 0..192 {
                row[c] = row[c] * (1.0 + sc_v[c]) + sh[c];
            }
        }
        let v_lc = linear2(
            &self.p8m,
            sc,
            &out_lc,
            t0,
            "s3.decoder.final_proj.weight",
            Some("s3.decoder.final_proj.bias"),
        );
        let mut v_cl = vec![0.0f32; mel_dim * t_orig];
        for c in 0..mel_dim {
            let dst = &mut v_cl[c * t_orig..(c + 1) * t_orig];
            for t in 0..t_orig {
                dst[t] = v_lc[t * mel_dim + c];
            }
        }
        v_cl
    }

    /// Run MIT Vocos-24kHz backbone + realfft iSTFT on `[100, T]` log-Mel -> 24 kHz waveform.
    pub fn vocos_decode(&self, mel_cl: &[f32], t_len: usize) -> Vec<f32> {
        let mut sc = self.scratch.borrow_mut();
        self.vocos_decode_with_scratch(&mut sc, mel_cl, t_len)
    }

    fn vocos_decode_with_scratch(&self, sc: &mut Scratch, mel_cl: &[f32], t_len: usize) -> Vec<f32> {
        let (x_emb, _) = conv1d2(
            &self.p8m,
            sc,
            mel_cl,
            100,
            t_len,
            "vocos.backbone.embed.weight",
            Some("vocos.backbone.embed.bias"),
            7,
            1,
            3,
        );
        let mut x_tc = transpose_cl_to_lc(&x_emb, 512, t_len);
        let nw = self.p8m.vec_f32("vocos.backbone.norm.weight");
        let nb = self.p8m.vec_f32("vocos.backbone.norm.bias");
        layernorm_inplace(&mut x_tc, t_len, 512, Some(&nw), Some(&nb), 1e-6);
        for li in 0..8 {
            vocos_convnext_block_tc(&self.p8m, sc, &mut x_tc, 512, t_len, &format!("vocos.backbone.convnext.{li}"));
        }
        let fnw = self.p8m.vec_f32("vocos.backbone.final_layer_norm.weight");
        let fnb = self.p8m.vec_f32("vocos.backbone.final_layer_norm.bias");
        layernorm_inplace(&mut x_tc, t_len, 512, Some(&fnw), Some(&fnb), 1e-6);
        let head_out = linear2(
            &self.p8m,
            sc,
            &x_tc,
            t_len,
            "vocos.head.out.weight",
            Some("vocos.head.out.bias"),
        );
        self.istft.istft_from_head(&head_out, t_len)
    }

    /// Run Stage 1 (Dual-Stream TextEncoder + Global RoPE DurationPredictor + frame alignment)
    /// once per sentence (`2-4 ms`) -> returns `(cond [324 * t_total], durs, t_total)`.
    fn plan_ids_cond(
        &self,
        sc: &mut Scratch,
        token_ids: &[i64],
        char_ids: &[i64],
        speed: f32,
    ) -> Result<(Vec<f32>, Vec<i64>, usize), String> {
        let l = token_ids.len();
        if l == 0 || char_ids.len() != l {
            return Err("invalid token_ids / char_ids lengths".to_string());
        }
        let text_dim = 192usize;
        let char_dim = 64usize;

        // 1. Dual-Stream TextEncoder (phoneme emb + char_emb @ char_proj)
        let mut x = vec![0.0f32; l * text_dim];
        let mut c_emb = vec![0.0f32; l * char_dim];
        for i in 0..l {
            self.p8m.embed_row("s3.text_enc.emb.weight", token_ids[i] as usize, &mut x[i * text_dim..(i + 1) * text_dim], false);
            self.p8m.embed_row("s3.text_enc.char_emb.weight", char_ids[i] as usize, &mut c_emb[i * char_dim..(i + 1) * char_dim], false);
        }
        let ce = linear2(&self.p8m, sc, &c_emb, l, "s3.text_enc.char_proj.weight", None);
        for i in 0..x.len() {
            x[i] += ce[i];
        }
        let rope_l = build_rope_table(l, text_dim / 4);
        for li in 0..6 {
            conformer_text_block_cached(&self.p8m, sc, &mut x, l, text_dim, 4, &rope_l, &format!("s3.text_enc.blocks.{li}"));
        }
        let now = self.p8m.vec_f32("s3.text_enc.norm_out.weight");
        let nob = self.p8m.vec_f32("s3.text_enc.norm_out.bias");
        layernorm_inplace(&mut x, l, text_dim, Some(&now), Some(&nob), 1e-6);
        let mu_lc = linear2(
            &self.p8m,
            sc,
            &x,
            l,
            "s3.text_enc.prior_proj.weight",
            Some("s3.text_enc.prior_proj.bias"),
        );

        // 2. Global RoPE DurationPredictor (2x ConformerTextBlock + 1x ConvNeXtBlock1d)
        let mut dx = x.clone();
        for li in 0..2 {
            conformer_text_block_cached(&self.p8m, sc, &mut dx, l, text_dim, 4, &rope_l, &format!("s3.dur_pred.global_blocks.{li}"));
        }
        let mut dx_cl = transpose_lc_to_cl(&dx, l, text_dim);
        convnext_block_1d(&self.p8m, sc, &mut dx_cl, text_dim, l, 5, "s3.dur_pred.blocks.0");
        let mut dx_lc = transpose_cl_to_lc(&dx_cl, text_dim, l);
        let dnw = self.p8m.vec_f32("s3.dur_pred.norm.weight");
        let dnb = self.p8m.vec_f32("s3.dur_pred.norm.bias");
        layernorm_inplace(&mut dx_lc, l, text_dim, Some(&dnw), Some(&dnb), 1e-6);
        let log_dur = linear2(
            &self.p8m,
            sc,
            &dx_lc,
            l,
            "s3.dur_pred.out.weight",
            Some("s3.dur_pred.out.bias"),
        );

        let spd = speed.max(0.25);
        let mut durs = Vec::with_capacity(l);
        let mut t_total = 0usize;
        for &ld in &log_dur {
            let df = (ld.clamp(-2.0, 6.0).exp_m1().max(1.0)) / spd;
            let d = (df.round() as i64).max(1);
            durs.push(d);
            t_total += d as usize;
        }

        // 3. Build frame-aligned `mu [100, T]`, `h [192, T]`, and 3-ch sub-phoneme position features
        let mut mu_al = vec![0.0f32; 100 * t_total];
        let mut h_al = vec![0.0f32; text_dim * t_total];
        let mut pos3 = vec![0.0f32; 3 * t_total];
        let mut cur_t = 0usize;
        for (i, &d_i64) in durs.iter().enumerate() {
            let d = d_i64 as usize;
            let df = d as f32;
            let logd = (df + 1.0).ln() * 0.25;
            let mu_row = &mu_lc[i * 100..(i + 1) * 100];
            let h_row = &x[i * text_dim..(i + 1) * text_dim];
            for k in 0..d {
                let t = cur_t + k;
                let kf = k as f32;
                pos3[t] = (kf / df).clamp(0.0, 1.0);
                pos3[t_total + t] = ((df - 1.0 - kf) / df).clamp(0.0, 1.0);
                pos3[2 * t_total + t] = logd;
                for c in 0..100 {
                    mu_al[c * t_total + t] = mu_row[c];
                }
                for c in 0..text_dim {
                    h_al[c * t_total + t] = h_row[c];
                }
            }
            cur_t += d;
        }
        let (pos_feat, _) = conv1d2(
            &self.p8m,
            sc,
            &pos3,
            3,
            t_total,
            "s3.pos_proj.weight",
            Some("s3.pos_proj.bias"),
            1,
            1,
            0,
        );
        let mut cond = Vec::with_capacity(324 * t_total);
        cond.extend_from_slice(&mu_al);
        cond.extend_from_slice(&h_al);
        cond.extend_from_slice(&pos_feat);
        Ok((cond, durs, t_total))
    }

    fn split_stem_weights(&self, sc: &mut Scratch) -> (Vec<f32>, Vec<f32>, Vec<f32>) {
        let mel_dim = 100usize;
        let cond_dim = 324usize;
        let (w_full, c_out, ck) = self.p8m.dequant_into("s3.decoder.stem.weight", &mut sc.w);
        debug_assert_eq!(c_out, 192);
        debug_assert_eq!(ck, (mel_dim + cond_dim) * 3);
        let kx = mel_dim * 3;
        let kc = cond_dim * 3;
        let mut wx = vec![0.0f32; c_out * kx];
        let mut wc = vec![0.0f32; c_out * kc];
        for r in 0..c_out {
            let row = &w_full[r * ck..(r + 1) * ck];
            wx[r * kx..(r + 1) * kx].copy_from_slice(&row[..kx]);
            wc[r * kc..(r + 1) * kc].copy_from_slice(&row[kx..]);
        }
        let bias = self.p8m.vec_f32("s3.decoder.stem.bias").to_vec();
        (wx, wc, bias)
    }

    fn build_sway_grid(&self, steps: usize) -> Vec<f32> {
        let sway_coef = self.p8m.header.sway_coef;
        let mut t_grid = vec![0.0f32; steps + 1];
        for i in 0..=steps {
            let u = (i as f32) / (steps as f32);
            t_grid[i] = if sway_coef != 0.0 {
                u + sway_coef * ((0.5 * std::f32::consts::PI * u).cos() - 1.0 + u)
            } else {
                u
            };
        }
        t_grid[0] = 0.0;
        t_grid[steps] = 1.0;
        t_grid
    }

    /// Run ODE + MIT Vocos on a single Mel window `[w_len]` given `cond_win [324, w_len]` and `x0_win [100, w_len]`.
    #[allow(clippy::too_many_arguments)]
    fn decode_window_mel_wav(
        &self,
        sc: &mut Scratch,
        cond_win: &[f32],
        mut mel: Vec<f32>,
        w_len: usize,
        w_stem_x: &[f32],
        w_stem_c: &[f32],
        stem_bias: &[f32],
        t_grid: &[f32],
    ) -> (Vec<f32>, Vec<f32>) {
        let cond_dim = 324usize;
        let pad_r = (4 - (w_len % 4)) % 4;
        let t0 = w_len + pad_r;
        let t1 = t0 / 2;
        let t2 = t0 / 4;

        let mut mask0 = vec![0.0f32; t0];
        for i in 0..w_len {
            mask0[i] = 1.0;
        }
        let mut mask1 = vec![0.0f32; t1];
        for i in 0..t1 {
            mask1[i] = mask0[2 * i].max(mask0[2 * i + 1]);
        }
        let mut mask2 = vec![0.0f32; t2];
        for i in 0..t2 {
            mask2[i] = mask1[2 * i].max(mask1[2 * i + 1]);
        }
        let key_mask1: Vec<bool> = mask1.iter().map(|&m| m > 0.5).collect();
        let key_mask2: Vec<bool> = mask2.iter().map(|&m| m > 0.5).collect();
        let rope_t1 = build_rope_table(t1, 240 / 4);
        let rope_t2 = build_rope_table(t2, 288 / 6);

        let mut cond_pad = vec![0.0f32; cond_dim * t0];
        for c in 0..cond_dim {
            cond_pad[c * t0..c * t0 + w_len].copy_from_slice(&cond_win[c * w_len..(c + 1) * w_len]);
        }
        let (stem_cond, _) = conv1d2_raw(w_stem_c, Some(stem_bias), sc, &cond_pad, cond_dim, t0, 192, 3, 1, 1);

        let steps = t_grid.len() - 1;
        for i in 0..steps {
            let t_cur = t_grid[i];
            let dt = t_grid[i + 1] - t_cur;
            let v = self.run_unet_decoder(
                sc,
                &mel,
                t_cur,
                w_len,
                t0,
                w_stem_x,
                &stem_cond,
                &mask0,
                &mask1,
                &mask2,
                &key_mask1,
                &key_mask2,
                &rope_t1,
                &rope_t2,
            );
            for j in 0..mel.len() {
                mel[j] += dt * v[j];
            }
        }

        let mean = self.p8m.header.mel_mean;
        let std = self.p8m.header.mel_std;
        for v in mel.iter_mut() {
            *v = *v * std + mean;
        }
        let wav = self.vocos_decode_with_scratch(sc, &mel, w_len);
        (wav, mel)
    }

    /// Synthesize Mel + durations + waveform from exact `(token_ids, char_ids)` (supports injected `x0` for parity tests).
    pub fn synth_ids_full(
        &self,
        token_ids: &[i64],
        char_ids: &[i64],
        steps: usize,
        speed: f32,
        temp: f32,
        seed: u64,
        x0_override: Option<&[f32]>,
    ) -> Result<(Vec<f32>, Vec<f32>, Vec<i64>), String> {
        let mut sc = self.scratch.borrow_mut();
        let (cond, durs, t_total) = self.plan_ids_cond(&mut sc, token_ids, char_ids, speed)?;
        let (w_stem_x, w_stem_c, stem_bias) = self.split_stem_weights(&mut sc);
        let t_grid = self.build_sway_grid(steps);
        let x0 = if let Some(x) = x0_override {
            assert_eq!(x.len(), 100 * t_total);
            x.to_vec()
        } else {
            v25_seeded_normal(seed, 100 * t_total, temp)
        };
        let (wav, mel) = self.decode_window_mel_wav(
            &mut sc, &cond, x0, t_total, &w_stem_x, &w_stem_c, &stem_bias, &t_grid,
        );
        Ok((wav, mel, durs))
    }

    /// True chunk-level acoustic streaming (`TTFA <= 80 ms`, zero model retraining):
    /// plans full-sentence prosody once (`2-4 ms`), then streams overlapping Mel windows through
    /// 2-step DiT + MIT Vocos with phase-locked `x0` and raised-cosine OLA crossfading.
    #[allow(clippy::too_many_arguments)]
    pub fn synth_sentence_stream<F>(
        &self,
        text: &str,
        lang_or_voice: &str,
        speed: f32,
        steps: Option<usize>,
        temp: Option<f32>,
        seed: Option<u64>,
        cfg: StreamConfig,
        mut on_chunk: F,
    ) -> Result<(String, Vec<i64>), String>
    where
        F: FnMut(StreamChunk) -> Result<(), String>,
    {
        let (ps, tids, cids) = self.phonemize(text, lang_or_voice)?;
        if ps.is_empty() {
            return Ok((ps, vec![0, 0]));
        }
        let st = steps.unwrap_or(self.p8m.header.default_steps);
        let tp = temp.unwrap_or(self.p8m.header.default_temp);
        let sd = seed.unwrap_or_else(|| {
            let mut h = 20261226u64;
            for b in ps.as_bytes() {
                h = h.wrapping_mul(131).wrapping_add(*b as u64);
            }
            h
        });

        let mut sc = self.scratch.borrow_mut();
        let (cond, durs, t_total) = self.plan_ids_cond(&mut sc, &tids, &cids, speed)?;
        if t_total <= 1 {
            return Ok((ps, durs));
        }
        let (w_stem_x, w_stem_c, stem_bias) = self.split_stem_weights(&mut sc);
        let t_grid = self.build_sway_grid(st);
        let x0_full = v25_seeded_normal(sd, 100 * t_total, tp);

        let spans = plan_stream_chunks(t_total, cfg);
        let hop = self.p8m.header.hop_length;
        let xfade_frames = cfg
            .xfade_frames
            .min(cfg.left_ctx_frames)
            .min(cfg.first_chunk_frames / 2);
        let xfade_samples = xfade_frames * hop;

        let mut prev_tail: Vec<f32> = Vec::new();
        let n_chunks = spans.len();

        for (ci, &(c_start, c_end)) in spans.iter().enumerate() {
            let is_last = ci + 1 == n_chunks;
            let w_start = c_start.saturating_sub(cfg.left_ctx_frames);
            let w_end = (c_end + cfg.right_ctx_frames).min(t_total);
            let w_len = w_end - w_start;

            // Slice exact frame-indexed cond [324, w_len] and phase-locked x0 [100, w_len]
            let mut cond_win = vec![0.0f32; 324 * w_len];
            for c in 0..324 {
                cond_win[c * w_len..(c + 1) * w_len]
                    .copy_from_slice(&cond[c * t_total + w_start..c * t_total + w_end]);
            }
            let mut x0_win = vec![0.0f32; 100 * w_len];
            for c in 0..100 {
                x0_win[c * w_len..(c + 1) * w_len]
                    .copy_from_slice(&x0_full[c * t_total + w_start..c * t_total + w_end]);
            }

            let (wav_win, _mel) = self.decode_window_mel_wav(
                &mut sc, &cond_win, x0_win, w_len, &w_stem_x, &w_stem_c, &stem_bias, &t_grid,
            );

            let base_samp = w_start * hop;
            let g_from = c_start * hop;
            let g_to = if is_last {
                (t_total - 1) * hop
            } else {
                c_end * hop
            };

            let mut out_pcm = Vec::with_capacity((g_to - g_from) + prev_tail.len());
            // 1. Raised-cosine OLA crossfade over [g_from - xfade_samples .. g_from)
            if !prev_tail.is_empty() {
                let n_xf = prev_tail.len();
                let loc_xf = g_from - n_xf - base_samp;
                let cur_head = &wav_win[loc_xf..loc_xf + n_xf];
                let inv = std::f32::consts::PI / (n_xf as f32);
                for i in 0..n_xf {
                    let alpha = 0.5 * (1.0 - ((i as f32) * inv).cos());
                    out_pcm.push(prev_tail[i] * (1.0 - alpha) + cur_head[i] * alpha);
                }
                prev_tail.clear();
            }

            // 2. Core body + hold back tail for next chunk's crossfade
            let loc_from = g_from - base_samp;
            let loc_to = g_to - base_samp;
            if is_last || xfade_samples == 0 || loc_to <= loc_from + xfade_samples {
                out_pcm.extend_from_slice(&wav_win[loc_from..loc_to]);
            } else {
                let split = loc_to - xfade_samples;
                out_pcm.extend_from_slice(&wav_win[loc_from..split]);
                prev_tail.extend_from_slice(&wav_win[split..loc_to]);
            }

            on_chunk(StreamChunk {
                pcm: out_pcm,
                chunk_idx: ci,
                is_last_in_sent: is_last,
                frame_start: c_start,
                frame_end: c_end,
            })?;
        }
        Ok((ps, durs))
    }

    /// High-level single-sentence synthesis returning `SynthPiece` (24 kHz waveform + phoneme durations).
    pub fn synth_sentence(
        &self,
        text: &str,
        lang_or_voice: &str,
        speed: f32,
        steps: Option<usize>,
        temp: Option<f32>,
        seed: Option<u64>,
    ) -> Result<(SynthPiece, String), String> {
        let (ps, tids, cids) = self.phonemize(text, lang_or_voice)?;
        if ps.is_empty() {
            return Ok((
                SynthPiece {
                    waveform: Vec::new(),
                    durations: vec![0, 0],
                },
                ps,
            ));
        }
        let st = steps.unwrap_or(self.p8m.header.default_steps);
        let tp = temp.unwrap_or(self.p8m.header.default_temp);
        let sd = seed.unwrap_or_else(|| {
            // Deterministic per-sentence seed from CRC32 of phonemes
            let mut h = 20261226u64;
            for b in ps.as_bytes() {
                h = h.wrapping_mul(131).wrapping_add(*b as u64);
            }
            h
        });
        let (wav, _mel, durs) = self.synth_ids_full(&tids, &cids, st, speed, tp, sd, None)?;
        Ok((
            SynthPiece {
                waveform: wav,
                durations: durs,
            },
            ps,
        ))
    }

    /// Convert v2.5 frame durations (93.75 Hz, hop=256) into seconds timestamps per char/word.
    pub fn frame_seconds(&self) -> f64 {
        (self.p8m.header.hop_length as f64) / (SR as f64)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn camel_case_splitter_generalizes_unseen_identifiers() {
        assert_eq!(split_camel_word("FastAPI"), "Fast API");
        assert_eq!(split_camel_word("VoxCPM"), "Vox CPM");
        assert_eq!(split_camel_word("HTTPServer"), "HTTP Server");
        assert_eq!(split_camel_word("ShuoTTS"), "Shuo TTS");
        assert_eq!(split_camel_word("PyTorch"), "Py Torch");
        assert_eq!(split_camel_word("baseline"), "baseline");
        assert_eq!(split_camel_word("QPS"), "QPS");
    }

    #[test]
    fn stream_chunk_plan_covers_exact_frame_range_without_stubs() {
        let cfg = StreamConfig::default();
        for t in [1usize, 10, 48, 60, 72, 73, 120, 150, 250, 500] {
            let spans = plan_stream_chunks(t, cfg);
            assert!(!spans.is_empty());
            assert_eq!(spans.first().unwrap().0, 0);
            assert_eq!(spans.last().unwrap().1, t);
            for w in spans.windows(2) {
                assert_eq!(w[0].1, w[1].0, "gap/overlap for t={t}: {spans:?}");
            }
            if spans.len() > 1 {
                let last_len = spans.last().unwrap().1 - spans.last().unwrap().0;
                assert!(last_len >= cfg.min_tail_frames, "stub tail {last_len} for t={t}");
            }
        }
    }
}
