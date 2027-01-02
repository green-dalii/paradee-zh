//! Generalizable English OOV Grapheme-to-Phoneme (G2P) fallback outputting Kokoro/Misaki US IPA.
//!
//! Replaces unconditional letter-by-letter spelling (`lex_get_nnp`) for pronounceable unseen English
//! words and proper nouns (e.g. `Darth`, `Larson`, `Rayford`, `Greene`, `Dipolieia`, `Shuo`,
//! `Vocos`, `Anthropic`, `Ollama`, `unquantized`) while preserving acronym spelling for genuine
//! initialisms (`API`, `TTS`, `CER`, `WER`, `IEEE`, `WASM`, `U.S.A.`, vowelless tokens like `src`).
//!
//! Pipeline (zero hardcoded word blacklists, zero external crates, 100% Misaki US IPA vocab-safe):
//!   1. `should_spell_acronym(word)`: keep letter-by-letter spelling for acronyms & vowelless tokens.
//!   2. CamelCase split (for standalone `en_g2p` callers when a group falls back as a merged token).
//!   3. Possessive `'s` / regular plural handling via recursive stem + `morph_s`.
//!   4. Lexicon-backed morphological & compound decomposition:
//!      - Capitalized silent-`-e` orthographic variants (`VVCe` / `CCe`, e.g. `Greene` -> `green`)
//!      - Productive English prefixes (`un-`, `re-`, `micro-`, `multi-`, `sub-`, ...) + lexicon stem
//!      - Balanced two-word lexicon compounds (`left + right`, each >= 3 chars, e.g. `Ray+ford`)
//!   5. Context-sensitive English Letter-to-Sound (LTS) rules (Elovitz/NRL-style grapheme rules +
//!      English phonological stress assignment), strictly emitting only Misaki US IPA symbols.

use crate::en_g2p::{apply_stress, morph_s};
use crate::pg2p::{EnLexEntry, G2pDb};

#[inline]
fn is_en_vowel_byte(b: u8) -> bool {
    matches!(b.to_ascii_lowercase(), b'a' | b'e' | b'i' | b'o' | b'u' | b'y')
}

#[inline]
fn is_en_cons_byte(b: u8) -> bool {
    b.is_ascii_alphabetic() && !is_en_vowel_byte(b)
}

#[inline]
fn is_front_vowel(b: u8) -> bool {
    matches!(b.to_ascii_lowercase(), b'e' | b'i' | b'y')
}

#[inline]
fn is_ipa_vowel(c: char) -> bool {
    "AIOQWYaiuæɑɒɔəɛɜɪʊʌᵻ".contains(c)
}

/// Decide whether an OOV token should be spelled letter-by-letter as an acronym/initialism
/// rather than pronounced as a word.
pub fn should_spell_acronym(word: &str) -> bool {
    if word.contains('.') {
        return true;
    }
    let alpha: Vec<u8> = word.bytes().filter(|b| b.is_ascii_alphabetic()).collect();
    if alpha.len() <= 1 {
        return true;
    }
    // All-uppercase OOV strings (`API`, `TTS`, `CER`, `WER`, `WASM`, `GGUF`, `SIMD`, `IEEE`)
    if alpha.iter().all(|b| b.is_ascii_uppercase()) {
        return true;
    }
    // Vowelless consonant clusters (`src`, `tmp`, `pkg`, `xhr`, `btn`, `grpc`, `zstd`)
    if !alpha.iter().any(|&b| is_en_vowel_byte(b)) {
        return true;
    }
    false
}

fn lookup_lex_default(db: &G2pDb, w: &str) -> Option<String> {
    if let Some(entry) = db.en_lex_get(w) {
        let ps = match entry {
            EnLexEntry::Single(s) => Some(s),
            EnLexEntry::Map(m) => m
                .into_iter()
                .find(|(k, _)| k == "DEFAULT")
                .and_then(|(_, v)| v),
        };
        if let Some(p) = ps {
            if !p.is_empty() {
                return Some(p);
            }
        }
    }
    db.en_oov_get(w)
}

/// Split internal CamelCase boundaries (`ShuoTTS` -> `["Shuo", "TTS"]`, `DeepSeek` -> `["Deep", "Seek"]`).
fn split_camel_parts(word: &str) -> Vec<String> {
    let b = word.as_bytes();
    let has_lower = b.iter().any(|c| c.is_ascii_lowercase());
    let has_upper = b.iter().any(|c| c.is_ascii_uppercase());
    if !(has_lower && has_upper) {
        return vec![word.to_string()];
    }
    let mut parts = Vec::new();
    let mut start = 0usize;
    for i in 1..b.len() {
        let prev = b[i - 1];
        let cur = b[i];
        let next_lower = i + 1 < b.len() && b[i + 1].is_ascii_lowercase();
        let boundary = (prev.is_ascii_lowercase() && cur.is_ascii_uppercase())
            || (prev.is_ascii_uppercase() && cur.is_ascii_uppercase() && next_lower);
        if boundary {
            parts.push(word[start..i].to_string());
            start = i;
        }
    }
    parts.push(word[start..].to_string());
    parts
}

/// Productive English prefixes with their unstressed/secondary Misaki US IPA forms.
const PREFIXES: &[(&str, &str)] = &[
    ("super", "sˌupəɹ"),
    ("hyper", "hˌIpəɹ"),
    ("inter", "ˌɪntəɹ"),
    ("micro", "mˌIkɹO"),
    ("macro", "mˌækɹO"),
    ("multi", "mˌʌlti"),
    ("proto", "pɹˌOtO"),
    ("pseudo", "sˌudO"),
    ("cyber", "sˌIbəɹ"),
    ("ultra", "ˌʌltɹə"),
    ("under", "ˌʌndəɹ"),
    ("over", "ˌOvəɹ"),
    ("anti", "ˌænti"),
    ("auto", "ˌɔtO"),
    ("mega", "mˌɛɡə"),
    ("meta", "mˌɛtə"),
    ("nano", "nˌænO"),
    ("post", "pˌOst"),
    ("semi", "sˌɛmi"),
    ("tele", "tˌɛlə"),
    ("trans", "tɹˌænz"),
    ("non", "nˌɑn"),
    ("pre", "pɹˌi"),
    ("sub", "sˌʌb"),
    ("mis", "mˌɪs"),
    ("dis", "dˌɪs"),
    ("out", "ˌWt"),
    ("bio", "bˌIO"),
    ("geo", "ʤˌiO"),
    ("un", "ˌʌn"),
    ("re", "ɹˌi"),
    ("de", "dˌi"),
    ("co", "kˌO"),
];

fn has_vowel_digraph_before_final_c(stem: &str) -> bool {
    let b = stem.as_bytes();
    if b.len() < 3 {
        return false;
    }
    // Check last 2 chars before the final consonant: e.g. `green` -> `ee` + `n`
    let pair = &stem[b.len() - 3..b.len() - 1];
    matches!(
        pair,
        "ee" | "oo" | "ea" | "oa" | "ai" | "au" | "ow" | "ou" | "ew" | "ay" | "oy" | "ie"
    )
}

fn try_lex_morph_compound(db: &G2pDb, word: &str) -> Option<String> {
    let low = word.to_ascii_lowercase();
    if !low.bytes().all(|b| b.is_ascii_alphabetic()) || low.len() < 4 {
        return None;
    }
    let is_capitalized = word.as_bytes()[0].is_ascii_uppercase()
        && word[1..].bytes().all(|b| b.is_ascii_lowercase());

    // 1. Capitalized proper-noun silent final `-e` variant (`Greene` -> `green`, `Clarke` -> `clark`,
    //    `Browne` -> `brown`, `Cooke` -> `cook`, `Thorne` -> `thorn`).
    //    Only triggers when stem ends in consonant AND has either a consonant cluster (`CCe`)
    //    or a vowel digraph (`VVCe`), so short-vowel `rat` + `e` (`rate`) is never misread.
    if is_capitalized
        && low.len() >= 5
        && low.ends_with('e')
        && !low.ends_with("ee")
        && !low.ends_with("ie")
        && !low.ends_with("ye")
    {
        let stem = &low[..low.len() - 1];
        let sb = stem.as_bytes();
        let ends_c = is_en_cons_byte(*sb.last().unwrap());
        let ends_cc = sb.len() >= 2 && is_en_cons_byte(sb[sb.len() - 2]) && ends_c;
        if ends_c && (ends_cc || has_vowel_digraph_before_final_c(stem)) {
            if let Some(ps) = lookup_lex_default(db, stem) {
                return Some(ps);
            }
        }
    }

    // 2. Productive English prefix + known lexicon root (`unquantized` / `subtoken` / `microsecond`)
    for &(pref, pref_ipa) in PREFIXES {
        if let Some(rest) = low.strip_prefix(pref) {
            if rest.len() >= 4 {
                if let Some(root_ps) = lookup_lex_default(db, rest) {
                    if !root_ps.contains(' ') {
                        return Some(format!("{pref_ipa}{root_ps}"));
                    }
                }
            }
        }
    }

    // 3. Balanced two-word lexicon compound (`left + right`, each >= 3 chars, total >= 7 chars).
    //    Requiring total >= 7 avoids splitting 6-char surnames like `Larson`/`Carson` into `lar+son`
    //    (LTS `-on -> ən` gives natural unstressed `lˈɑɹsən`), while preserving real compounds like
    //    `Rayford` (`ray+ford`), `Pipecat` (`pipe+cat`), `codebase`, `worktree`, `DeepSeek`.
    if low.len() >= 7 {
        let mut best: Option<(usize, usize, String, String)> = None;
        for k in 3..=low.len() - 3 {
            let left = &low[..k];
            let right = &low[k..];
            if let (Some(lps), Some(rps)) = (lookup_lex_default(db, left), lookup_lex_default(db, right)) {
                if lps.contains(' ')
                    || rps.contains(' ')
                    || !lps.chars().any(is_ipa_vowel)
                    || !rps.chars().any(is_ipa_vowel)
                {
                    continue;
                }
                let balance = left.len().min(right.len());
                // Prefer longer left stem on balance ties (`pipe+cat` over `pip+ecat`)
                let score = (balance, left.len());
                if best.as_ref().map_or(true, |b| score > (b.0, b.1)) {
                    best = Some((balance, left.len(), lps, rps));
                }
            }
        }
        if let Some((_, _, lps, rps)) = best {
            let r_demoted = apply_stress(&rps, Some(-1.0));
            return Some(format!("{lps}{r_demoted}"));
        }
    }

    None
}

/// Context-sensitive English Letter-to-Sound (LTS) engine outputting strictly Misaki US IPA.
pub fn lts_word_to_ipa(word_in: &str) -> String {
    let word: String = word_in
        .chars()
        .filter(|c| c.is_ascii_alphabetic())
        .map(|c| c.to_ascii_lowercase())
        .collect();
    let b = word.as_bytes();
    let n = b.len();
    if n == 0 {
        return String::new();
    }

    let mut out = String::with_capacity(n * 3);
    // Byte positions in `out` where each vowel nucleus begins (for phonological stress insertion)
    let mut vowel_starts: Vec<usize> = Vec::new();
    // Optional explicit stress index requested by stress-shifting suffixes (`-tion`, `-ic`, `-ity`, `-ia`)
    let mut forced_stress_syl: Option<usize> = None;

    let push_v = |out: &mut String, vowel_starts: &mut Vec<usize>, s: &str| {
        vowel_starts.push(out.len());
        out.push_str(s);
    };

    let is_magic_e = |pos: usize| -> bool {
        if pos + 2 >= n || !is_en_cons_byte(b[pos + 1]) || b[pos + 2] != b'e' {
            return false;
        }
        pos + 3 == n || (pos + 4 == n && matches!(b[pos + 3], b's' | b'd'))
    };

    let is_open_syl = |pos: usize| -> bool {
        // Single consonant OR single-phoneme consonant digraph (`th`/`sh`/`ch`/`ph`/`wh`) + vowel
        let onset_len = if pos + 3 < n
            && matches!(&word[pos + 1..pos + 3], "th" | "sh" | "ch" | "ph" | "wh")
            && is_en_vowel_byte(b[pos + 3])
        {
            2
        } else if pos + 2 < n && is_en_cons_byte(b[pos + 1]) && is_en_vowel_byte(b[pos + 2]) {
            1
        } else {
            return false;
        };
        // English `-ic`/`-ical`/`-ity` vowel laxing: single vowel before C + `-ic`/`-ical`/`-ity`
        // is lax (`æ, ɛ, ɪ, ɑ`, e.g. `Anthropic`, `harmonic`, `phonetic`, `clarity`), except `u`.
        let tail = &word[pos + 1 + onset_len..];
        if b[pos] != b'u' && matches!(tail, "ic" | "ics" | "ical" | "ity" | "ities") {
            return false;
        }
        true
    };

    let is_r_coda = |pos: usize| -> bool {
        pos + 1 < n && b[pos + 1] == b'r' && (pos + 2 == n || is_en_cons_byte(b[pos + 2]))
    };

    let mut i = 0usize;
    while i < n {
        let rem = &word[i..];

        // ---- 1. Word-final stress-bearing & productive suffixes ----
        if i >= 2 && !vowel_starts.is_empty() {
            if rem == "tion" || rem == "tions" {
                if !vowel_starts.is_empty() {
                    forced_stress_syl = Some(vowel_starts.len() - 1);
                }
                out.push('ʃ');
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('n');
                if rem.ends_with('s') {
                    out.push('z');
                }
                break;
            }
            if rem == "sion" || rem == "sions" {
                if !vowel_starts.is_empty() {
                    forced_stress_syl = Some(vowel_starts.len() - 1);
                }
                let prev_v = is_en_vowel_byte(b[i - 1]);
                out.push(if prev_v { 'ʒ' } else { 'ʃ' });
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('n');
                if rem.ends_with('s') {
                    out.push('z');
                }
                break;
            }
            if rem == "cian" || rem == "cians" {
                if !vowel_starts.is_empty() {
                    forced_stress_syl = Some(vowel_starts.len() - 1);
                }
                out.push('ʃ');
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('n');
                if rem.ends_with('s') {
                    out.push('z');
                }
                break;
            }
            if rem == "tious" || rem == "cious" {
                if !vowel_starts.is_empty() {
                    forced_stress_syl = Some(vowel_starts.len() - 1);
                }
                out.push('ʃ');
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('s');
                break;
            }
            if rem == "ious" || rem == "eous" {
                if !vowel_starts.is_empty() {
                    forced_stress_syl = Some(vowel_starts.len() - 1);
                }
                push_v(&mut out, &mut vowel_starts, "i");
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('s');
                break;
            }
            if rem == "ous" {
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('s');
                break;
            }
            if rem == "ment" || rem == "ments" {
                out.push('m');
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push_str("nt");
                if rem.ends_with('s') {
                    out.push('s');
                }
                break;
            }
            if rem == "ness" {
                out.push('n');
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('s');
                break;
            }
            if rem == "less" {
                out.push('l');
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('s');
                break;
            }
            if rem == "ful" {
                out.push('f');
                push_v(&mut out, &mut vowel_starts, "ʊ");
                out.push('l');
                break;
            }
            if rem == "able" || rem == "ible" {
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('b');
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('l');
                break;
            }
            if rem == "ture" || rem == "tures" {
                out.push('ʧ');
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('ɹ');
                if rem.ends_with('s') {
                    out.push('z');
                }
                break;
            }
            if rem == "sure" || rem == "sures" {
                out.push('ʒ');
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('ɹ');
                if rem.ends_with('s') {
                    out.push('z');
                }
                break;
            }
            if rem == "ical" {
                if !vowel_starts.is_empty() {
                    forced_stress_syl = Some(vowel_starts.len() - 1);
                }
                push_v(&mut out, &mut vowel_starts, "ɪ");
                out.push('k');
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('l');
                break;
            }
            if rem == "ic" || rem == "ics" {
                if !vowel_starts.is_empty() {
                    forced_stress_syl = Some(vowel_starts.len() - 1);
                }
                push_v(&mut out, &mut vowel_starts, "ɪ");
                out.push('k');
                if rem.ends_with('s') {
                    out.push('s');
                }
                break;
            }
            if rem == "ity" || rem == "ities" {
                if !vowel_starts.is_empty() {
                    forced_stress_syl = Some(vowel_starts.len() - 1);
                }
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('t');
                push_v(&mut out, &mut vowel_starts, "i");
                if rem.ends_with('s') {
                    out.push('z');
                }
                break;
            }
            if rem == "ieia" || rem == "eia" {
                // Classical Greek/Latin endings (e.g. `Dipolieia`, `Cassieia`)
                push_v(&mut out, &mut vowel_starts, "i");
                forced_stress_syl = Some(vowel_starts.len() - 1);
                push_v(&mut out, &mut vowel_starts, "ə");
                break;
            }
            if rem == "ia" && is_en_cons_byte(b[i - 1]) {
                if !vowel_starts.is_empty() {
                    forced_stress_syl = Some(vowel_starts.len() - 1);
                }
                push_v(&mut out, &mut vowel_starts, "i");
                push_v(&mut out, &mut vowel_starts, "ə");
                break;
            }
            if rem == "io" && is_en_cons_byte(b[i - 1]) {
                if !vowel_starts.is_empty() {
                    forced_stress_syl = Some(vowel_starts.len() - 1);
                }
                push_v(&mut out, &mut vowel_starts, "i");
                push_v(&mut out, &mut vowel_starts, "O");
                break;
            }
            if rem == "ing" {
                push_v(&mut out, &mut vowel_starts, "ɪ");
                out.push('ŋ');
                break;
            }
            if rem == "le" && is_en_cons_byte(b[i - 1]) {
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('l');
                break;
            }
            if rem == "ed" {
                let prev = out.chars().last().unwrap_or(' ');
                if prev == 't' || prev == 'd' {
                    push_v(&mut out, &mut vowel_starts, "ɪ");
                    out.push('d');
                } else if "pkfθʃsʧ".contains(prev) {
                    out.push('t');
                } else {
                    out.push('d');
                }
                break;
            }
            if rem == "es" && i >= 3 {
                let prev = out.chars().last().unwrap_or(' ');
                if "szʃʒʧʤ".contains(prev) {
                    push_v(&mut out, &mut vowel_starts, "ɪ");
                    out.push('z');
                    break;
                }
            }
            // Unstressed final `-er`, `-or`, `-on`, `-an`, `-en`, `-al`, `-el`
            if matches!(rem, "er" | "or") && is_en_cons_byte(b[i - 1]) {
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('ɹ');
                break;
            }
            if matches!(rem, "on" | "an" | "en") && is_en_cons_byte(b[i - 1]) {
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('n');
                break;
            }
            if matches!(rem, "al" | "el") && is_en_cons_byte(b[i - 1]) {
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('l');
                break;
            }
            if rem == "us" && is_en_cons_byte(b[i - 1]) {
                push_v(&mut out, &mut vowel_starts, "ə");
                out.push('s');
                break;
            }
            if rem == "is" && is_en_cons_byte(b[i - 1]) {
                push_v(&mut out, &mut vowel_starts, "ɪ");
                out.push('s');
                break;
            }
            if rem == "os" && is_en_cons_byte(b[i - 1]) {
                push_v(&mut out, &mut vowel_starts, "O");
                out.push('s');
                break;
            }
        }

        // ---- 2. Multi-letter vowel/consonant clusters ----
        if rem.starts_with("ight") {
            push_v(&mut out, &mut vowel_starts, "I");
            out.push('t');
            i += 4;
            continue;
        }
        if rem.starts_with("ough") {
            if rem.starts_with("ought") {
                push_v(&mut out, &mut vowel_starts, "ɔ");
                out.push('t');
                i += 5;
            } else {
                push_v(&mut out, &mut vowel_starts, "O");
                i += 4;
            }
            continue;
        }
        if rem.starts_with("augh") {
            push_v(&mut out, &mut vowel_starts, "ɔ");
            i += 4;
            continue;
        }
        if rem.starts_with("eigh") {
            push_v(&mut out, &mut vowel_starts, "A");
            i += 4;
            continue;
        }
        if rem.starts_with("eau") {
            push_v(&mut out, &mut vowel_starts, "O");
            i += 3;
            continue;
        }
        if rem.starts_with("tch") {
            out.push('ʧ');
            i += 3;
            continue;
        }
        if rem.starts_with("dge") {
            out.push('ʤ');
            i += 3;
            continue;
        }
        if rem.starts_with("sch") {
            if i + 3 < n && matches!(b[i + 3], b'w' | b'l' | b'm' | b'n' | b'r') {
                out.push('ʃ');
            } else {
                out.push_str("sk");
            }
            i += 3;
            continue;
        }
        if rem.starts_with("chr") {
            out.push_str("kɹ");
            i += 3;
            continue;
        }

        // Consonant digraphs
        if rem.starts_with("ph") {
            out.push('f');
            i += 2;
            continue;
        }
        if rem.starts_with("sh") {
            out.push('ʃ');
            i += 2;
            continue;
        }
        if rem.starts_with("ch") {
            out.push('ʧ');
            i += 2;
            continue;
        }
        if rem.starts_with("th") {
            out.push('θ');
            i += 2;
            continue;
        }
        if rem.starts_with("wh") {
            out.push('w');
            i += 2;
            continue;
        }
        if rem.starts_with("gh") {
            if i == 0 {
                out.push('ɡ');
            }
            // medial/final `gh` is silent in modern English
            i += 2;
            continue;
        }
        if i == 0 && rem.starts_with("kn") {
            out.push('n');
            i += 2;
            continue;
        }
        if i == 0 && rem.starts_with("wr") {
            out.push('ɹ');
            i += 2;
            continue;
        }
        if (i == 0 || i + 2 == n) && rem.starts_with("gn") {
            out.push('n');
            i += 2;
            continue;
        }
        if i == 0 && rem.starts_with("ps") {
            out.push('s');
            i += 2;
            continue;
        }
        if i == 0 && rem.starts_with("pn") {
            out.push('n');
            i += 2;
            continue;
        }
        if rem.starts_with("qu") {
            out.push_str("kw");
            i += 2;
            continue;
        }
        if rem.starts_with("ck") {
            out.push('k');
            i += 2;
            continue;
        }
        if rem.starts_with("ng") {
            if i + 2 < n && is_front_vowel(b[i + 2]) && !rem.starts_with("nger") && !rem.starts_with("nging") {
                out.push_str("nʤ");
            } else {
                out.push('ŋ');
            }
            i += 2;
            continue;
        }
        if rem.starts_with("nk") {
            out.push_str("ŋk");
            i += 2;
            continue;
        }

        // Vowel digraphs
        if rem.starts_with("ee") {
            push_v(&mut out, &mut vowel_starts, "i");
            i += 2;
            continue;
        }
        if rem.starts_with("ea") {
            if i + 2 < n && b[i + 2] == b'r' && (i + 3 == n || is_en_cons_byte(b[i + 3])) {
                push_v(&mut out, &mut vowel_starts, "ɜ");
                out.push('ɹ');
                i += 3;
            } else {
                push_v(&mut out, &mut vowel_starts, "i");
                i += 2;
            }
            continue;
        }
        if rem.starts_with("oo") {
            let v = if i + 2 < n && matches!(b[i + 2], b'k' | b'd') {
                "ʊ"
            } else {
                "u"
            };
            push_v(&mut out, &mut vowel_starts, v);
            i += 2;
            continue;
        }
        if rem.starts_with("ai") || rem.starts_with("ay") {
            push_v(&mut out, &mut vowel_starts, "A");
            i += 2;
            continue;
        }
        if rem.starts_with("au") || rem.starts_with("aw") {
            push_v(&mut out, &mut vowel_starts, "ɔ");
            i += 2;
            continue;
        }
        if rem.starts_with("ei") || rem.starts_with("ey") {
            let v = if i > 0 && matches!(b[i - 1], b'c' | b'l') {
                "i"
            } else {
                "A"
            };
            push_v(&mut out, &mut vowel_starts, v);
            i += 2;
            continue;
        }
        if rem.starts_with("eu") || rem.starts_with("ew") {
            push_v(&mut out, &mut vowel_starts, "u");
            i += 2;
            continue;
        }
        if rem.starts_with("ie") {
            let v = if n <= 4 && i + 2 == n { "I" } else { "i" };
            push_v(&mut out, &mut vowel_starts, v);
            i += 2;
            continue;
        }
        if rem.starts_with("oa") || rem.starts_with("oe") {
            push_v(&mut out, &mut vowel_starts, "O");
            i += 2;
            continue;
        }
        if rem.starts_with("oi") || rem.starts_with("oy") {
            push_v(&mut out, &mut vowel_starts, "Y");
            i += 2;
            continue;
        }
        if rem.starts_with("ou") {
            if i + 2 < n && b[i + 2] == b'r' {
                push_v(&mut out, &mut vowel_starts, "ɔ");
                out.push('ɹ');
                i += 3;
            } else {
                push_v(&mut out, &mut vowel_starts, "W");
                i += 2;
            }
            continue;
        }
        if rem.starts_with("ow") {
            let v = if i + 2 == n || (i + 3 == n && b[i + 2] == b's') {
                "O"
            } else {
                "W"
            };
            push_v(&mut out, &mut vowel_starts, v);
            i += 2;
            continue;
        }
        if rem.starts_with("uo") {
            // Romanized CJK/Latin `uo` (e.g. `Shuo`, `Guo`, `Luo`, `duo`, `quota`)
            push_v(&mut out, &mut vowel_starts, "u");
            push_v(&mut out, &mut vowel_starts, "O");
            i += 2;
            continue;
        }
        if rem.starts_with("ao") {
            push_v(&mut out, &mut vowel_starts, "W");
            i += 2;
            continue;
        }
        if rem.starts_with("ue") || rem.starts_with("ui") {
            push_v(&mut out, &mut vowel_starts, "u");
            i += 2;
            continue;
        }

        // R-controlled single vowels (`ar+C` -> `ɑɹ`, `or+C` -> `ɔɹ`, `er/ir/ur+C` -> `ɜɹ`)
        if is_r_coda(i) {
            match b[i] {
                b'a' => {
                    push_v(&mut out, &mut vowel_starts, "ɑ");
                    out.push('ɹ');
                    i += 2;
                    continue;
                }
                b'o' => {
                    push_v(&mut out, &mut vowel_starts, "ɔ");
                    out.push('ɹ');
                    i += 2;
                    continue;
                }
                b'e' | b'i' | b'u' => {
                    push_v(&mut out, &mut vowel_starts, "ɜ");
                    out.push('ɹ');
                    i += 2;
                    continue;
                }
                _ => {}
            }
        }

        // ---- 3. Single vowels ----
        let ch = b[i];
        match ch {
            b'a' => {
                let v = if is_magic_e(i) {
                    "A"
                } else if i + 1 == n && !vowel_starts.is_empty() {
                    "ə"
                } else if i + 2 < n
                    && b[i + 1] == b'l'
                    && matches!(b[i + 2], b'l' | b'k' | b't' | b'd')
                {
                    "ɔ"
                } else if is_open_syl(i) && vowel_starts.is_empty() {
                    "A"
                } else {
                    "æ"
                };
                push_v(&mut out, &mut vowel_starts, v);
                i += 1;
            }
            b'e' => {
                // Word-final silent `e` after at least one vowel nucleus
                if i + 1 == n && !vowel_starts.is_empty() {
                    i += 1;
                } else if is_magic_e(i) {
                    push_v(&mut out, &mut vowel_starts, "i");
                    i += 1;
                } else if is_open_syl(i) && vowel_starts.is_empty() {
                    push_v(&mut out, &mut vowel_starts, "i");
                    i += 1;
                } else {
                    push_v(&mut out, &mut vowel_starts, "ɛ");
                    i += 1;
                }
            }
            b'i' => {
                let v = if is_magic_e(i) {
                    "I"
                } else if i + 1 == n {
                    "i"
                } else {
                    "ɪ"
                };
                push_v(&mut out, &mut vowel_starts, v);
                i += 1;
            }
            b'o' => {
                let v = if is_magic_e(i)
                    || i + 1 == n
                    || is_open_syl(i)
                    || (i + 2 < n && b[i + 1] == b'l' && matches!(b[i + 2], b'd' | b't' | b'k'))
                {
                    "O"
                } else {
                    "ɑ"
                };
                push_v(&mut out, &mut vowel_starts, v);
                i += 1;
            }
            b'u' => {
                let v = if is_magic_e(i) || is_open_syl(i) || i + 1 == n {
                    "u"
                } else {
                    "ʌ"
                };
                push_v(&mut out, &mut vowel_starts, v);
                i += 1;
            }
            b'y' => {
                if i == 0 || (i + 1 < n && is_en_vowel_byte(b[i + 1])) {
                    out.push('j');
                } else if i + 1 == n {
                    let v = if vowel_starts.is_empty() { "I" } else { "i" };
                    push_v(&mut out, &mut vowel_starts, v);
                } else if is_open_syl(i) && vowel_starts.is_empty() {
                    push_v(&mut out, &mut vowel_starts, "I");
                } else {
                    push_v(&mut out, &mut vowel_starts, "ɪ");
                }
                i += 1;
            }
            // ---- 4. Consonants (deduplicate geminates cleanly) ----
            b'c' => {
                if i + 1 < n && b[i + 1] == b'c' {
                    if i + 2 < n && is_front_vowel(b[i + 2]) {
                        out.push_str("ks");
                    } else {
                        out.push('k');
                    }
                    i += 2;
                } else {
                    if i + 1 < n && is_front_vowel(b[i + 1]) {
                        out.push('s');
                    } else {
                        out.push('k');
                    }
                    i += 1;
                }
            }
            b'g' => {
                if i + 1 < n && b[i + 1] == b'g' {
                    out.push('ɡ');
                    i += 2;
                } else {
                    if i + 1 < n && is_front_vowel(b[i + 1]) && i > 0 {
                        out.push('ʤ');
                    } else {
                        out.push('ɡ');
                    }
                    i += 1;
                }
            }
            b'x' => {
                if i == 0 {
                    out.push('z');
                } else if i > 0 && b[i - 1] == b'e' && i + 1 < n && is_en_vowel_byte(b[i + 1]) {
                    out.push_str("ɡz");
                } else {
                    out.push_str("ks");
                }
                i += 1;
            }
            b's' => {
                if i + 1 < n && b[i + 1] == b's' {
                    out.push('s');
                    i += 2;
                } else if i + 1 == n && !vowel_starts.is_empty() {
                    let prev = out.chars().last().unwrap_or(' ');
                    out.push(if "ptkfθ".contains(prev) { 's' } else { 'z' });
                    i += 1;
                } else {
                    out.push('s');
                    i += 1;
                }
            }
            _ => {
                let ipa = match ch {
                    b'b' => 'b',
                    b'd' => 'd',
                    b'f' => 'f',
                    b'h' => 'h',
                    b'j' => 'ʤ',
                    b'k' => 'k',
                    b'l' => 'l',
                    b'm' => 'm',
                    b'n' => 'n',
                    b'p' => 'p',
                    b'q' => 'k',
                    b'r' => 'ɹ',
                    b't' => 't',
                    b'v' => 'v',
                    b'w' => 'w',
                    b'z' => 'z',
                    _ => {
                        i += 1;
                        continue;
                    }
                };
                out.push(ipa);
                // Collapse doubled consonant (`ll`, `tt`, `nn`, `rr`, ...)
                if i + 1 < n && b[i + 1] == ch {
                    i += 2;
                } else {
                    i += 1;
                }
            }
        }
    }

    // ---- 5. Phonological primary stress placement ----
    if !vowel_starts.is_empty() {
        let stress_idx = if let Some(s) = forced_stress_syl {
            s.min(vowel_starts.len() - 1)
        } else if vowel_starts.len() >= 2
            && ["be", "de", "re", "pre", "pro", "con", "com", "ex", "in", "im", "en", "em", "un", "dis", "mis", "per", "sub"]
                .iter()
                .any(|p| word.starts_with(p) && word.len() >= p.len() + 3)
        {
            1
        } else {
            0
        };
        let pos = vowel_starts[stress_idx];
        out.insert(pos, 'ˈ');
    }
    out
}

/// Pronounce a single OOV English token (non-acronym) using lexicon morphology/compounds + LTS.
/// Returns `None` if the token should instead fall through to acronym spelling (`lex_get_nnp`).
pub fn pronounce_oov(db: &G2pDb, word_raw: &str) -> Option<String> {
    let w = word_raw.replace(['\u{2018}', '\u{2019}'], "'");
    if w.is_empty() {
        return None;
    }

    // Possessive `'s` on OOV stem (e.g. `Darth's`, `Larson's`, `Shuo's`)
    if let Some(stem) = w.strip_suffix("'s").or_else(|| w.strip_suffix("'S")) {
        if !stem.is_empty() {
            if let Some(stem_ps) = pronounce_oov(db, stem) {
                return morph_s(Some(stem_ps));
            }
            return None;
        }
    }

    // CamelCase tokens arriving merged from `Item::Group` fallback (e.g. `ShuoTTS`, `DeepSeek`, `LiveKit`)
    let camel_parts = split_camel_parts(&w);
    if camel_parts.len() > 1 {
        let mut pieces = Vec::with_capacity(camel_parts.len());
        for part in &camel_parts {
            if should_spell_acronym(part) {
                // Spell acronym part letter-by-letter via `en_letters`
                let mut sp = String::new();
                for c in part.chars().filter(|c| c.is_ascii_alphabetic()) {
                    let up = c.to_ascii_uppercase();
                    if let Some(v) = db.en_letters.get(&up) {
                        if let Some(prev) = sp.chars().last() {
                            let next_first = v.chars().find(|&ch| ch != 'ˈ' && ch != 'ˌ');
                            if is_ipa_vowel(prev) && next_first.map_or(false, is_ipa_vowel) {
                                sp.push(' ');
                            }
                        }
                        sp.push_str(v);
                    }
                }
                if !sp.is_empty() {
                    let mut joined = apply_stress(&sp, Some(0.0));
                    if let Some(pos) = joined.rfind('ˌ') {
                        joined.replace_range(pos..pos + 'ˌ'.len_utf8(), "ˈ");
                    }
                    pieces.push(joined);
                }
            } else if let Some(ps) = lookup_lex_default(db, part)
                .or_else(|| lookup_lex_default(db, &part.to_ascii_lowercase()))
            {
                pieces.push(ps);
            } else if let Some(ps) = pronounce_oov(db, part) {
                pieces.push(ps);
            }
        }
        if !pieces.is_empty() {
            return Some(pieces.join(" "));
        }
    }

    if should_spell_acronym(&w) {
        return None;
    }

    // Stage A: Lexicon-backed morphological & compound decomposition
    if let Some(ps) = try_lex_morph_compound(db, &w) {
        return Some(ps);
    }

    // Stage B: Context-sensitive English LTS fallback
    let ipa = lts_word_to_ipa(&w);
    if ipa.is_empty() {
        None
    } else {
        Some(ipa)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const VALID_MISAKI_IPA: &str = "bdfhjklmnpstvwzðŋɡɹɾʃʒʤʧθaAiIuUeEoOæɑɔəɛɜɪʊʌWYQˈˌ ";

    fn assert_vocab_safe(ps: &str) {
        for c in ps.chars() {
            assert!(
                VALID_MISAKI_IPA.contains(c),
                "LTS emitted out-of-vocab symbol {c:?} in {ps:?}"
            );
        }
    }

    #[test]
    fn acronym_predicate_keeps_acronyms_and_releases_words() {
        // True acronyms & vowelless technical tokens -> spell
        for ac in ["API", "TTS", "CER", "WER", "IEEE", "WASM", "GGUF", "SIMD", "U.S.A.", "src", "tmp", "grpc"] {
            assert!(should_spell_acronym(ac), "{ac} should be spelled");
        }
        // Pronounceable words & proper nouns -> do NOT spell
        for w in ["Darth", "Larson", "Rayford", "Greene", "Dipolieia", "Shuo", "Vocos", "Kokoro", "Ollama", "Anthropic", "unquantized"] {
            assert!(!should_spell_acronym(w), "{w} should be pronounced, not spelled");
        }
    }

    #[test]
    fn lts_pronounces_diverse_unseen_words_vocab_safely() {
        let cases = [
            ("Darth", "dˈɑɹθ"),
            ("Larson", "lˈɑɹsən"),
            ("Shuo", "ʃˈuO"),
            ("Vocos", "vˈOkOs"),
            ("Anthropic", "ænθɹˈɑpɪk"),
            ("Sotho", "sˈOθO"),
            ("Byron", "bˈIɹən"),
            ("Tolkien", "tˈOlkin"),
        ];
        for (word, expected) in cases {
            let got = lts_word_to_ipa(word);
            assert_vocab_safe(&got);
            assert_eq!(got, expected, "LTS mismatch for {word}");
        }
        // Additional stress & fuzz coverage: strictly vocab-safe & non-empty
        for w in [
            "Dipolieia", "Rayford", "Greene", "Kokoro", "Ollama", "Kubernetes",
            "LiveKit", "Pipecat", "DeepSeek", "Paradee", "Chomsky", "Pythagoras",
            "unquantized", "phonemization", "subtoken", "microarchitecture", "schnitzel",
        ] {
            let got = lts_word_to_ipa(w);
            assert!(!got.is_empty(), "empty LTS for {w}");
            assert_vocab_safe(&got);
            assert!(got.contains('ˈ'), "missing primary stress for {w}: {got}");
        }
    }
}
