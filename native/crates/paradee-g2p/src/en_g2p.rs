//! Exact zero-regex port of `scripts/browser_g2p/en_g2p.mjs` (misaki/en.py 0.9.4 + precomputed
//! espeak OOV table in `paradee_g2p.bin` -> zero spaCy, zero espeak, zero GPL).

use crate::pg2p::{EnLexEntry, G2pDb};

const PRIMARY_STRESS: char = 'ˈ';
const SECONDARY_STRESS: char = 'ˌ';

#[inline]
fn is_diphthong(c: char) -> bool {
    "AIOQWYʤʧ".contains(c)
}

#[inline]
fn is_subtoken_junk(c: char) -> bool {
    "',-._‘’/".contains(c)
}

#[inline]
fn is_punct(c: char) -> bool {
    ";:,.!?—…\"“”".contains(c)
}

#[inline]
fn is_non_quote_punct(c: char) -> bool {
    is_punct(c) && !matches!(c, '"' | '“' | '”')
}

#[inline]
fn is_punct_tag(tag: &str) -> bool {
    matches!(
        tag,
        "." | "," | "-LRB-" | "-RRB-" | "``" | "\"\"" | "''" | ":" | "$" | "#" | "NFP"
    )
}

#[inline]
fn is_lexicon_ord(c: char) -> bool {
    c == '\'' || c == '-' || c.is_ascii_alphabetic()
}

#[inline]
fn is_consonant(c: char) -> bool {
    "bdfhjklmnpstvwzðŋɡɹɾʃʒʤʧθ".contains(c)
}

#[inline]
fn is_us_tau(c: char) -> bool {
    "AIOWYiuæɑəɛɪɹʊʌ".contains(c)
}

#[inline]
fn is_vowel(c: char) -> bool {
    "AIOQWYaiuæɑɒɔəɛɜɪʊʌᵻ".contains(c)
}

#[inline]
fn is_stress(c: char) -> bool {
    c == PRIMARY_STRESS || c == SECONDARY_STRESS
}

fn currency_words(sym: &str) -> Option<(&'static str, &'static str)> {
    Some(match sym {
        "$" => ("dollar", "cent"),
        "£" => ("pound", "pence"),
        "€" => ("euro", "cent"),
        _ => return None,
    })
}

fn add_symbol(w: &str) -> Option<&'static str> {
    Some(match w {
        "." => "dot",
        "/" => "slash",
        _ => return None,
    })
}

fn plain_symbol(w: &str) -> Option<&'static str> {
    Some(match w {
        "%" => "percent",
        "&" => "and",
        "+" => "plus",
        "@" => "at",
        _ => return None,
    })
}

fn stress_weight(ps: &str) -> usize {
    ps.chars().map(|c| if is_diphthong(c) { 2 } else { 1 }).sum()
}

fn restress(ps: &str) -> String {
    let mut ips: Vec<(f64, char)> = ps.chars().enumerate().map(|(i, ch)| (i as f64, ch)).collect();
    let mut moves = Vec::new();
    for i in 0..ips.len() {
        if !is_stress(ips[i].1) {
            continue;
        }
        let j = (i..ips.len()).find(|&k| is_vowel(ips[k].1)).unwrap_or(i);
        moves.push((i, j as f64 - 0.5));
    }
    for (i, key) in moves {
        ips[i].0 = key;
    }
    ips.sort_by(|a, b| a.0.total_cmp(&b.0).then_with(|| a.1.cmp(&b.1)));
    ips.into_iter().map(|(_, c)| c).collect()
}

pub fn apply_stress(ps: &str, stress: Option<f32>) -> String {
    let Some(st) = stress else {
        return ps.to_string();
    };
    if st < -1.0 {
        return ps.chars().filter(|&c| !is_stress(c)).collect();
    }
    if st == -1.0 || ((st == 0.0 || st == -0.5) && ps.contains(PRIMARY_STRESS)) {
        return ps
            .replace(SECONDARY_STRESS, "")
            .replace(PRIMARY_STRESS, &SECONDARY_STRESS.to_string());
    }
    if (st == 0.0 || st == 0.5 || st == 1.0) && !ps.chars().any(is_stress) {
        if !ps.chars().any(is_vowel) {
            return ps.to_string();
        }
        return restress(&format!("{SECONDARY_STRESS}{ps}"));
    }
    if st >= 1.0 && !ps.contains(PRIMARY_STRESS) && ps.contains(SECONDARY_STRESS) {
        return ps.replace(SECONDARY_STRESS, &PRIMARY_STRESS.to_string());
    }
    if st > 1.0 && !ps.chars().any(is_stress) {
        if !ps.chars().any(is_vowel) {
            return ps.to_string();
        }
        return restress(&format!("{PRIMARY_STRESS}{ps}"));
    }
    ps.to_string()
}

// ------------------------------------------------------------------ num2words

const ONES: [&str; 20] = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
    "nineteen",
];
const TENS: [&str; 10] = [
    "", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety",
];
const SCALES: [&str; 12] = [
    "", "thousand", "million", "billion", "trillion", "quadrillion", "quintillion", "sextillion",
    "septillion", "octillion", "nonillion", "decillion",
];

fn below1000(n: u128) -> String {
    let mut parts = Vec::new();
    let h = (n / 100) as usize;
    let r = (n % 100) as usize;
    if h > 0 {
        parts.push(format!("{} hundred", ONES[h]));
    }
    if r > 0 {
        let tail = if r < 20 {
            ONES[r].to_string()
        } else if r % 10 != 0 {
            format!("{}-{}", TENS[r / 10], ONES[r % 10])
        } else {
            TENS[r / 10].to_string()
        };
        if h > 0 {
            parts.push(format!("and {tail}"));
        } else {
            parts.push(tail);
        }
    }
    parts.join(" ")
}

fn num2words_cardinal(n: u128) -> Option<String> {
    if n == 0 {
        return Some("zero".to_string());
    }
    let mut groups = Vec::new();
    let mut v = n;
    while v > 0 {
        groups.push(v % 1000);
        v /= 1000;
    }
    if groups.len() > SCALES.len() {
        return None;
    }
    let mut out = String::new();
    for i in (0..groups.len()).rev() {
        let g = groups[i];
        if g == 0 {
            continue;
        }
        let mut word = below1000(g);
        if !SCALES[i].is_empty() {
            word.push(' ');
            word.push_str(SCALES[i]);
        }
        if out.is_empty() {
            out = word;
        } else {
            out.push_str(if g < 100 { " and " } else { ", " });
            out.push_str(&word);
        }
    }
    Some(out)
}

fn num2words_ordinal(n: u128) -> Option<String> {
    let mut words: Vec<String> = num2words_cardinal(n)?.split(' ').map(String::from).collect();
    let last_word = words.last_mut()?;
    let mut parts: Vec<String> = last_word.split('-').map(String::from).collect();
    let w = parts.last_mut()?;
    let mapped = match w.as_str() {
        "one" => "first".to_string(),
        "two" => "second".to_string(),
        "three" => "third".to_string(),
        "four" => "fourth".to_string(),
        "five" => "fifth".to_string(),
        "six" => "sixth".to_string(),
        "seven" => "seventh".to_string(),
        "eight" => "eighth".to_string(),
        "nine" => "ninth".to_string(),
        "ten" => "tenth".to_string(),
        "eleven" => "eleventh".to_string(),
        "twelve" => "twelfth".to_string(),
        s if s.ends_with('y') => format!("{}ieth", &s[..s.len() - 1]),
        s => format!("{s}th"),
    };
    *w = mapped;
    *last_word = parts.join("-");
    Some(words.join(" "))
}

fn num2words_year(n: i128) -> Option<String> {
    let val = n.unsigned_abs();
    let high = val / 100;
    let low = val % 100;
    let out = if high == 0 || (high % 10 == 0 && low < 10) || high >= 100 {
        num2words_cardinal(val)?
    } else {
        let hightext = num2words_cardinal(high)?;
        let lowtext = if low == 0 {
            "hundred".to_string()
        } else if low < 10 {
            format!("oh-{}", num2words_cardinal(low)?)
        } else {
            num2words_cardinal(low)?
        };
        format!("{hightext} {lowtext}")
    };
    Some(if n < 0 { format!("{out} BC") } else { out })
}

fn num2words_float(s: &str) -> Option<String> {
    let f: f64 = s.parse().ok()?;
    let fs = format!("{f}");
    let mut it = fs.split('.');
    let ip = it.next().unwrap_or("0");
    let fp = it.next().unwrap_or("");
    let ip_u: u128 = ip.trim_start_matches('-').parse().unwrap_or(0);
    let head = num2words_cardinal(ip_u)?;
    if fp.is_empty() {
        return Some(head);
    }
    let tail: Vec<&str> = fp
        .bytes()
        .filter(|b| b.is_ascii_digit())
        .map(|b| ONES[(b - b'0') as usize])
        .collect();
    if tail.is_empty() {
        Some(head)
    } else {
        Some(format!("{head} point {}", tail.join(" ")))
    }
}

// ------------------------------------------------------------------ MToken

#[derive(Clone, Debug)]
struct MToken {
    text: String,
    tag: String,
    whitespace: String,
    phonemes: Option<String>,
    is_head: bool,
    alias: Option<String>,
    stress: Option<f32>,
    currency: Option<String>,
    num_flags: String,
    prespace: bool,
    rating: Option<i32>,
}

impl MToken {
    fn new(text: String, tag: String, whitespace: String) -> Self {
        Self {
            text,
            tag,
            whitespace,
            phonemes: None,
            is_head: true,
            alias: None,
            stress: None,
            currency: None,
            num_flags: String::new(),
            prespace: false,
            rating: None,
        }
    }
}

fn merge_tokens(tokens: &[MToken], unk: Option<&str>) -> MToken {
    let mut stress_set = Vec::new();
    let mut currencies: Vec<String> = Vec::new();
    let mut ratings = Vec::new();
    for tk in tokens {
        if let Some(st) = tk.stress {
            if !stress_set.contains(&st) {
                stress_set.push(st);
            }
        }
        if let Some(ref cur) = tk.currency {
            currencies.push(cur.clone());
        }
        ratings.push(tk.rating);
    }
    let phonemes = unk.map(|u| {
        let mut s = String::new();
        for tk in tokens {
            if tk.prespace
                && !s.is_empty()
                && !s.chars().last().unwrap().is_whitespace()
                && tk.phonemes.as_deref().map(|p| !p.is_empty()).unwrap_or(false)
            {
                s.push(' ');
            }
            s.push_str(tk.phonemes.as_deref().unwrap_or(u));
        }
        s
    });
    let mut text = String::new();
    for (i, tk) in tokens.iter().enumerate() {
        text.push_str(&tk.text);
        if i + 1 < tokens.len() {
            text.push_str(&tk.whitespace);
        }
    }
    let mut best_tag = tokens[0].tag.clone();
    let mut best_score = -1i32;
    for tk in tokens {
        let score: i32 = tk
            .text
            .chars()
            .map(|c| if c.to_lowercase().to_string() == c.to_string() { 1 } else { 2 })
            .sum();
        if score > best_score {
            best_score = score;
            best_tag = tk.tag.clone();
        }
    }
    let mut flags: Vec<char> = tokens.iter().flat_map(|tk| tk.num_flags.chars()).collect();
    flags.sort_unstable();
    flags.dedup();
    let rating = if ratings.iter().any(|r| r.is_none()) {
        None
    } else {
        ratings.into_iter().flatten().min()
    };
    MToken {
        text,
        tag: best_tag,
        whitespace: tokens.last().unwrap().whitespace.clone(),
        phonemes,
        is_head: tokens[0].is_head,
        alias: None,
        stress: if stress_set.len() == 1 { Some(stress_set[0]) } else { None },
        currency: currencies.into_iter().max(),
        num_flags: flags.into_iter().collect(),
        prespace: tokens[0].prespace,
        rating,
    }
}

#[derive(Clone, Copy, Debug)]
struct TokenContext {
    future_vowel: Option<bool>,
    future_to: bool,
}

impl Default for TokenContext {
    fn default() -> Self {
        Self {
            future_vowel: None,
            future_to: false,
        }
    }
}

// ------------------------------------------------------------------ Lexicon

fn get_parent_tag(tag: Option<&str>) -> Option<&str> {
    let t = tag?;
    if t.starts_with("VB") {
        Some("VERB")
    } else if t.starts_with("NN") {
        Some("NOUN")
    } else if t.starts_with("ADV") || t.starts_with("RB") {
        Some("ADV")
    } else if t.starts_with("ADJ") || t.starts_with("JJ") {
        Some("ADJ")
    } else {
        Some(t)
    }
}

fn is_ipa_vowel(c: char) -> bool {
    matches!(
        c,
        'a' | 'e' | 'i' | 'o' | 'u' | 'A' | 'I' | 'O' | 'Q' | 'W' | 'Y'
            | 'ɑ' | 'æ' | 'ɛ' | 'ɜ' | 'ɪ' | 'ɔ' | 'ʊ' | 'ʌ' | 'ə' | 'ᵊ'
    )
}

fn separate_acronym_vowel_hiatus(ps: &str) -> String {
    let chars: Vec<char> = ps.chars().collect();
    let mut out = String::with_capacity(ps.len() + 4);
    for (idx, &ch) in chars.iter().enumerate() {
        if (ch == PRIMARY_STRESS || ch == SECONDARY_STRESS)
            && idx > 0
            && is_ipa_vowel(chars[idx - 1])
            && idx + 1 < chars.len()
            && is_ipa_vowel(chars[idx + 1])
        {
            out.push(' ');
        }
        out.push(ch);
    }
    out
}

fn lex_get_nnp(db: &G2pDb, word: &str) -> (Option<String>, Option<i32>) {
    let mut ps = String::new();
    for c in word.chars() {
        if !c.is_alphabetic() {
            continue;
        }
        let up = c.to_ascii_uppercase();
        if let Some(v) = db.en_letters.get(&up) {
            // Prevent vowel-hiatus merger across spelled acronym letters (e.g. `C`=`sˈi` + `E`=`ˈi` -> `sˌi ˌiˈɑɹ`,
            // avoiding `sˌiˌiˈɑɹ` where adjacent identical vowels swallow `E` in `CER`/`WER`/`IEEE`).
            if let Some(prev_ch) = ps.chars().last() {
                let next_first = v.chars().find(|&ch| ch != PRIMARY_STRESS && ch != SECONDARY_STRESS);
                if is_ipa_vowel(prev_ch) && next_first.map_or(false, is_ipa_vowel) {
                    ps.push(' ');
                }
            }
            ps.push_str(v);
        } else {
            return (None, None);
        }
    }
    let mut joined = apply_stress(&ps, Some(0.0));
    if let Some(pos) = joined.rfind(SECONDARY_STRESS) {
        let mut s = String::with_capacity(joined.len());
        s.push_str(&joined[..pos]);
        s.push(PRIMARY_STRESS);
        s.push_str(&joined[pos + SECONDARY_STRESS.len_utf8()..]);
        joined = s;
    }
    (Some(joined), Some(3))
}

fn lex_is_known(db: &G2pDb, word: &str) -> bool {
    if db.en_lex_contains(word) || plain_symbol(word).is_some() {
        return true;
    }
    if word.is_empty() || !word.chars().all(|c| c.is_ascii_alphabetic()) {
        return false;
    }
    if word.len() == 1 {
        return true;
    }
    if word == word.to_ascii_uppercase() && db.en_lex_contains(&word.to_ascii_lowercase()) {
        return true;
    }
    word[1..] == word[1..].to_ascii_uppercase()
}

fn lex_lookup(
    db: &G2pDb,
    word_in: &str,
    tag_in: Option<&str>,
    stress: Option<f32>,
    ctx: Option<TokenContext>,
) -> (Option<String>, Option<i32>) {
    let mut word = word_in.to_string();
    let mut is_nnp = false;
    if word == word.to_ascii_uppercase() && !db.en_lex_contains(&word) {
        word = word.to_ascii_lowercase();
        is_nnp = tag_in == Some("NNP");
    }
    let entry = db.en_lex_get(&word);
    let rating = if entry.is_none() { 3 } else { 4 };
    let ps: Option<String> = match entry {
        None => None,
        Some(EnLexEntry::Single(s)) => Some(s),
        Some(EnLexEntry::Map(map)) => {
            let find_key = |k: &str| -> Option<Option<&str>> {
                map.iter().find(|(tk, _)| tk == k).map(|(_, v)| v.as_deref())
            };
            let resolved_tag = if ctx.map(|c| c.future_vowel.is_none()).unwrap_or(false)
                && find_key("None").is_some()
            {
                Some("None")
            } else if let Some(t) = tag_in {
                if find_key(t).is_some() {
                    Some(t)
                } else {
                    get_parent_tag(Some(t))
                }
            } else {
                None
            };
            let picked = resolved_tag
                .and_then(find_key)
                .or_else(|| find_key("DEFAULT"))
                .flatten();
            picked.map(String::from)
        }
    };

    if ps.is_none() || (is_nnp && !ps.as_deref().unwrap_or("").contains(PRIMARY_STRESS)) {
        let (nnp, r) = lex_get_nnp(db, &word);
        if nnp.is_some() {
            return (nnp, r);
        }
    }
    let is_all_caps = word_in.len() >= 2 && word_in.chars().all(|c| c.is_ascii_uppercase());
    (
        ps.map(|p| {
            let s = apply_stress(&p, stress);
            if is_all_caps {
                separate_acronym_vowel_hiatus(&s)
            } else {
                s
            }
        }),
        Some(rating),
    )
}

fn lex_get_special_case(
    db: &G2pDb,
    word: &str,
    tag: Option<&str>,
    stress: Option<f32>,
    ctx: Option<TokenContext>,
) -> (Option<String>, Option<i32>) {
    let fv = ctx.and_then(|c| c.future_vowel);
    if tag == Some("ADD") {
        if let Some(sym) = add_symbol(word) {
            return lex_lookup(db, sym, None, Some(-0.5), ctx);
        }
    }
    if let Some(sym) = plain_symbol(word) {
        return lex_lookup(db, sym, None, None, ctx);
    }
    // Note: matches en_g2p.mjs line 258
    if word.contains('.') && word.bytes().all(|b| b.is_ascii_alphabetic() || b == b'.')
        && word.split('.').map(|s| s.len()).max().unwrap_or(0) < 3
        && word.matches('.').count() >= 2
    {
        return lex_get_nnp(db, word);
    }
    if word == "a" || word == "A" {
        return (Some(if tag == Some("DT") { "ɐ" } else { "ˈA" }.to_string()), Some(4));
    }
    if matches!(word, "am" | "Am" | "AM") {
        if tag.map(|t| t.starts_with("NN")).unwrap_or(false) {
            return lex_get_nnp(db, word);
        }
        if fv.is_none() || word != "am" || stress.map(|s| s > 0.0).unwrap_or(false) {
            if let Some(EnLexEntry::Single(s)) = db.en_lex_get("am") {
                return (Some(s), Some(4));
            }
        }
        return (Some("ɐm".to_string()), Some(4));
    }
    if matches!(word, "an" | "An" | "AN") {
        if word == "AN" && tag.map(|t| t.starts_with("NN")).unwrap_or(false) {
            return lex_get_nnp(db, word);
        }
        return (Some("ɐn".to_string()), Some(4));
    }
    if word == "I" && tag == Some("PRP") {
        return (Some(format!("{SECONDARY_STRESS}I")), Some(4));
    }
    if matches!(word, "by" | "By" | "BY") && get_parent_tag(tag) == Some("ADV") {
        return (Some("bˈI".to_string()), Some(4));
    }
    if word == "to" || word == "To" || (word == "TO" && matches!(tag, Some("TO" | "IN"))) {
        let s = match fv {
            None => match db.en_lex_get("to") {
                Some(EnLexEntry::Single(v)) => v,
                _ => "tˈu".to_string(),
            },
            Some(false) => "tə".to_string(),
            Some(true) => "tʊ".to_string(),
        };
        return (Some(s), Some(4));
    }
    if word == "in" || word == "In" || (word == "IN" && tag != Some("NNP")) {
        let pref = if fv.is_none() || tag != Some("IN") {
            "ˈ"
        } else {
            ""
        };
        return (Some(format!("{pref}ɪn")), Some(4));
    }
    if word == "the" || word == "The" || (word == "THE" && tag == Some("DT")) {
        return (Some(if fv == Some(true) { "ði" } else { "ðə" }.to_string()), Some(4));
    }
    if tag == Some("IN") && (word.eq_ignore_ascii_case("vs") || word.eq_ignore_ascii_case("vs.")) {
        return lex_lookup(db, "versus", None, None, ctx);
    }
    if matches!(word, "used" | "Used" | "USED") {
        if let Some(e) = db.en_lex_get("used") {
            return match e {
                EnLexEntry::Map(m) => {
                    let key = if matches!(tag, Some("VBD" | "JJ")) && ctx.map(|c| c.future_to).unwrap_or(false) {
                        "VBD"
                    } else {
                        "DEFAULT"
                    };
                    let val = m.iter().find(|(k, _)| k == key).and_then(|(_, v)| v.clone());
                    (val, Some(4))
                }
                EnLexEntry::Single(s) => (Some(s), Some(4)),
            };
        }
    }
    (None, None)
}

pub(crate) fn morph_s(stem: Option<String>) -> Option<String> {
    let s = stem?;
    if s.is_empty() {
        return None;
    }
    let last = s.chars().last().unwrap();
    if "ptkfθ".contains(last) {
        Some(format!("{s}s"))
    } else if "szʃʒʧʤ".contains(last) {
        Some(format!("{s}ɪz"))
    } else {
        Some(format!("{s}z"))
    }
}

fn stem_s(db: &G2pDb, word: &str, tag: Option<&str>, stress: Option<f32>, ctx: Option<TokenContext>) -> (Option<String>, Option<i32>) {
    if word.len() < 3 || !word.ends_with('s') {
        return (None, None);
    }
    let stem = if !word.ends_with("ss") && lex_is_known(db, &word[..word.len() - 1]) {
        word[..word.len() - 1].to_string()
    } else if (word.ends_with("'s") || (word.len() > 4 && word.ends_with("es") && !word.ends_with("ies")))
        && lex_is_known(db, &word[..word.len() - 2])
    {
        word[..word.len() - 2].to_string()
    } else if word.len() > 4 && word.ends_with("ies") && lex_is_known(db, &format!("{}y", &word[..word.len() - 3])) {
        format!("{}y", &word[..word.len() - 3])
    } else {
        return (None, None);
    };
    let (ps, rating) = lex_lookup(db, &stem, tag, stress, ctx);
    (morph_s(ps), rating)
}

fn morph_ed(stem: Option<String>) -> Option<String> {
    let s = stem?;
    if s.is_empty() {
        return None;
    }
    let chars: Vec<char> = s.chars().collect();
    let last = *chars.last().unwrap();
    if "pkfθʃsʧ".contains(last) {
        Some(format!("{s}t"))
    } else if last == 'd' {
        Some(format!("{s}ᵻd"))
    } else if last != 't' {
        Some(format!("{s}d"))
    } else if chars.len() < 2 {
        Some(format!("{s}ɪd"))
    } else if is_us_tau(chars[chars.len() - 2]) {
        let pref: String = chars[..chars.len() - 1].iter().collect();
        Some(format!("{pref}ɾᵻd"))
    } else {
        Some(format!("{s}ᵻd"))
    }
}

fn stem_ed(db: &G2pDb, word: &str, tag: Option<&str>, stress: Option<f32>, ctx: Option<TokenContext>) -> (Option<String>, Option<i32>) {
    if word.len() < 4 || !word.ends_with('d') {
        return (None, None);
    }
    let stem = if !word.ends_with("dd") && lex_is_known(db, &word[..word.len() - 1]) {
        &word[..word.len() - 1]
    } else if word.len() > 4 && word.ends_with("ed") && !word.ends_with("eed") && lex_is_known(db, &word[..word.len() - 2]) {
        &word[..word.len() - 2]
    } else {
        return (None, None);
    };
    let (ps, rating) = lex_lookup(db, stem, tag, stress, ctx);
    (morph_ed(ps), rating)
}

fn morph_ing(stem: Option<String>) -> Option<String> {
    let s = stem?;
    if s.is_empty() {
        return None;
    }
    let chars: Vec<char> = s.chars().collect();
    if chars.len() > 1 && *chars.last().unwrap() == 't' && is_us_tau(chars[chars.len() - 2]) {
        let pref: String = chars[..chars.len() - 1].iter().collect();
        Some(format!("{pref}ɾɪŋ"))
    } else {
        Some(format!("{s}ɪŋ"))
    }
}

fn stem_ing(db: &G2pDb, word: &str, tag: Option<&str>, stress: Option<f32>, ctx: Option<TokenContext>) -> (Option<String>, Option<i32>) {
    if word.len() < 5 || !word.ends_with("ing") {
        return (None, None);
    }
    let stem = if word.len() > 5 && lex_is_known(db, &word[..word.len() - 3]) {
        word[..word.len() - 3].to_string()
    } else if lex_is_known(db, &format!("{}e", &word[..word.len() - 3])) {
        format!("{}e", &word[..word.len() - 3])
    } else {
        let b = word.as_bytes();
        let doubled = word.len() > 5
            && (word.ends_with("cking")
                || (b[word.len() - 4] == b[word.len() - 5]
                    && b"bcdgklmnprstvxz".contains(&b[word.len() - 4])));
        if doubled && lex_is_known(db, &word[..word.len() - 4]) {
            word[..word.len() - 4].to_string()
        } else {
            return (None, None);
        }
    };
    let (ps, rating) = lex_lookup(db, &stem, tag, stress, ctx);
    (morph_ing(ps), rating)
}

fn lex_get_word(db: &G2pDb, word_in: &str, tag: Option<&str>, stress: Option<f32>, ctx: Option<TokenContext>) -> (Option<String>, Option<i32>) {
    let (ps, r) = lex_get_special_case(db, word_in, tag, stress, ctx);
    if ps.is_some() {
        return (ps, r);
    }
    let mut word = word_in.to_string();
    let wl = word.to_ascii_lowercase();
    let no_apo: String = word.chars().filter(|&c| c != '\'').collect();
    if word.len() > 1
        && !no_apo.is_empty()
        && no_apo.bytes().all(|b| b.is_ascii_alphabetic())
        && word != wl
        && (tag != Some("NNP") || word.len() > 7)
        && !db.en_lex_contains(&word)
        && (word == word.to_ascii_uppercase() || word[1..] == word[1..].to_ascii_lowercase())
        && (db.en_lex_contains(&wl)
            || stem_s(db, &wl, tag, stress, ctx).0.is_some()
            || stem_ed(db, &wl, tag, stress, ctx).0.is_some()
            || stem_ing(db, &wl, tag, stress, ctx).0.is_some())
    {
        word = wl;
    }
    if lex_is_known(db, &word) {
        return lex_lookup(db, &word, tag, stress, ctx);
    }
    if word.ends_with("s'") {
        let cand = format!("{}'s", &word[..word.len() - 2]);
        if lex_is_known(db, &cand) {
            return lex_lookup(db, &cand, tag, stress, ctx);
        }
    }
    if word.ends_with('\'') && lex_is_known(db, &word[..word.len() - 1]) {
        return lex_lookup(db, &word[..word.len() - 1], tag, stress, ctx);
    }
    let r = stem_s(db, &word, tag, stress, ctx);
    if r.0.is_some() { return r; }
    let r = stem_ed(db, &word, tag, stress, ctx);
    if r.0.is_some() { return r; }
    let r = stem_ing(db, &word, tag, Some(stress.unwrap_or(0.5)), ctx);
    if r.0.is_some() { return r; }
    (None, None)
}

fn is_number(word_in: &str, is_head: bool) -> bool {
    if !word_in.bytes().any(|b| b.is_ascii_digit()) {
        return false;
    }
    let mut word = word_in;
    for s in ["ing", "'d", "ed", "'s", "st", "nd", "rd", "th", "s"] {
        if let Some(stripped) = word.strip_suffix(s) {
            word = stripped;
            break;
        }
    }
    word.bytes().enumerate().all(|(i, b)| {
        b.is_ascii_digit() || b == b',' || b == b'.' || (is_head && i == 0 && b == b'-')
    })
}

fn is_currency_num(word: &str) -> bool {
    if !word.contains('.') {
        return true;
    }
    let parts: Vec<&str> = word.split('.').collect();
    if parts.len() > 2 {
        return false;
    }
    parts[1].len() < 3 || parts[1].bytes().all(|b| b == b'0')
}

fn lex_get_number(
    db: &G2pDb,
    word_in: &str,
    currency: Option<&str>,
    is_head: bool,
    num_flags: &str,
) -> (Option<String>, Option<i32>) {
    // Trailing [a-z']+ suffix
    let mut suf_start = word_in.len();
    for (bi, ch) in word_in.char_indices().rev() {
        if ch.is_ascii_lowercase() || ch == '\'' {
            suf_start = bi;
        } else {
            break;
        }
    }
    let suffix = if suf_start < word_in.len() { Some(&word_in[suf_start..]) } else { None };
    let mut word = &word_in[..suf_start];
    let mut result: Vec<(String, i32)> = Vec::new();
    if let Some(rest) = word.strip_prefix('-') {
        if let (Some(p), Some(r)) = lex_lookup(db, "minus", None, None, None) {
            result.push((p, r));
        }
        word = rest;
    }

    let extend_num = |result: &mut Vec<(String, i32)>, s: &str, first: bool, escape: bool| {
        let text = if escape {
            s.to_string()
        } else if let Ok(v) = s.parse::<u128>() {
            match num2words_cardinal(v) {
                Some(w) => w,
                None => return,
            }
        } else {
            return;
        };
        let splits: Vec<&str> = text
            .split(|c: char| !c.is_ascii_lowercase())
            .filter(|x| !x.is_empty())
            .collect();
        for (i, &w) in splits.iter().enumerate() {
            if w != "and" || num_flags.contains('&') {
                if first && i == 0 && splits.len() > 1 && w == "one" && num_flags.contains('a') {
                    result.push(("ə".to_string(), 4));
                } else {
                    let st = if w == "point" { Some(-2.0) } else { None };
                    if let (Some(p), Some(r)) = lex_lookup(db, w, None, st, None) {
                        result.push((p, r));
                    }
                }
            } else if w == "and" && num_flags.contains('n') {
                if let Some(last) = result.last_mut() {
                    last.0.push_str("ən");
                }
            }
        }
    };

    let digits = !word.is_empty() && word.bytes().all(|b| b.is_ascii_digit());
    if digits && matches!(suffix, Some("st" | "nd" | "rd" | "th")) {
        if let Some(ord) = word.parse::<u128>().ok().and_then(num2words_ordinal) {
            extend_num(&mut result, &ord, true, true);
        }
    } else if result.is_empty() && word.len() == 4 && currency.and_then(currency_words).is_none() && digits {
        if let Some(yr) = word.parse::<i128>().ok().and_then(num2words_year) {
            extend_num(&mut result, &yr, true, true);
        }
    } else if !is_head && !word.contains('.') {
        let num = word.replace(',', "");
        if num.starts_with('0') || num.len() > 3 {
            for ch in num.chars() {
                extend_num(&mut result, &ch.to_string(), false, false);
            }
        } else if num.len() == 3 && !num.ends_with("00") {
            extend_num(&mut result, &num[..1], true, false);
            if num.as_bytes()[1] == b'0' {
                if let (Some(p), Some(r)) = lex_lookup(db, "O", None, Some(-2.0), None) {
                    result.push((p, r));
                }
                extend_num(&mut result, &num[2..], false, false);
            } else {
                extend_num(&mut result, &num[1..], false, false);
            }
        } else {
            extend_num(&mut result, &num, true, false);
        }
    } else if word.matches('.').count() > 1 || !is_head {
        let mut first = true;
        let clean = word.replace(',', "");
        for num_part in clean.split('.') {
            if num_part.is_empty() {
                // pass
            } else if num_part.starts_with('0')
                || (num_part.len() != 2 && num_part[1..].bytes().any(|b| b != b'0'))
            {
                for ch in num_part.chars() {
                    extend_num(&mut result, &ch.to_string(), false, false);
                }
            } else {
                extend_num(&mut result, num_part, first, false);
            }
            first = false;
        }
    } else if let Some((u0, u1)) = currency.and_then(currency_words).filter(|_| is_currency_num(word)) {
        let clean = word.replace(',', "");
        let parts: Vec<&str> = clean.split('.').collect();
        let mut pairs: Vec<(u128, &str)> = Vec::new();
        pairs.push((parts[0].parse().unwrap_or(0), u0));
        if parts.len() > 1 {
            pairs.push((parts[1].parse().unwrap_or(0), u1));
            if pairs[1].0 == 0 {
                pairs.truncate(1);
            } else if pairs[0].0 == 0 {
                pairs.remove(0);
            }
        }
        for (i, (num, unit)) in pairs.into_iter().enumerate() {
            if i > 0 {
                if let (Some(p), Some(r)) = lex_lookup(db, "and", None, None, None) {
                    result.push((p, r));
                }
            }
            extend_num(&mut result, &num.to_string(), i == 0, false);
            let u_res = if num != 1 && unit != "pence" {
                stem_s(db, &format!("{unit}s"), None, None, None)
            } else {
                lex_lookup(db, unit, None, None, None)
            };
            if let (Some(p), Some(r)) = u_res {
                result.push((p, r));
            }
        }
    } else {
        let clean = word.replace(',', "");
        let txt = if !clean.contains('.') {
            clean.parse::<u128>().ok().and_then(num2words_cardinal)
        } else if let Some(rest) = clean.strip_prefix('.') {
            let mut parts = vec!["point".to_string()];
            for ch in rest.chars() {
                if let Some(d) = ch.to_digit(10) {
                    parts.push(ONES[d as usize].to_string());
                }
            }
            Some(parts.join(" "))
        } else {
            num2words_float(&clean)
        };
        if let Some(t) = txt {
            extend_num(&mut result, &t, true, true);
        }
    }

    if result.is_empty() {
        return (None, None);
    }
    let ps = result.iter().map(|(p, _)| p.as_str()).collect::<Vec<_>>().join(" ");
    let rating = result.iter().map(|(_, r)| *r).min();
    match suffix {
        Some("s" | "'s") => (morph_s(Some(ps)), rating),
        Some("ed" | "'d") => (morph_ed(Some(ps)), rating),
        Some("ing") => (morph_ing(Some(ps)), rating),
        _ => (Some(ps), rating),
    }
}

fn append_currency(db: &G2pDb, ps: String, currency: Option<&str>) -> String {
    let Some((u0, _)) = currency.and_then(currency_words) else {
        return ps;
    };
    if let (Some(w), _) = stem_s(db, &format!("{u0}s"), None, None, None) {
        format!("{ps} {w}")
    } else {
        ps
    }
}

fn lex_call(db: &G2pDb, tk: &MToken, ctx: TokenContext) -> (Option<String>, Option<i32>) {
    let word = tk
        .alias
        .as_deref()
        .unwrap_or(&tk.text)
        .replace(['\u{2018}', '\u{2019}'], "'");
    let stress = if word == word.to_ascii_lowercase() {
        None
    } else if word == word.to_ascii_uppercase() {
        Some(2.0)
    } else {
        Some(0.5)
    };
    let (ps, rating) = lex_get_word(db, &word, Some(&tk.tag), stress, Some(ctx));
    if let Some(p) = ps {
        let p2 = append_currency(db, p, tk.currency.as_deref());
        return (Some(apply_stress(&p2, tk.stress)), rating);
    }
    if is_number(&word, tk.is_head) {
        let (ps, rating) = lex_get_number(db, &word, tk.currency.as_deref(), tk.is_head, &tk.num_flags);
        return (ps.map(|p| apply_stress(&p, tk.stress)), rating);
    }
    if !word.chars().all(is_lexicon_ord) {
        return (None, None);
    }
    (None, None)
}

// ------------------------------------------------------------------ rule tokenizer & tagger

struct RawTok {
    text: String,
    ws: String,
}

fn split_contraction(w: &str) -> Option<(&str, &str)> {
    let low = w.to_ascii_lowercase().replace('\u{2019}', "'");
    for suf in ["n't", "'re", "'ve", "'ll", "'s", "'d", "'m"] {
        if low.ends_with(suf) {
            let cut = w.len() - suf.len();
            if cut > 0 && w.is_char_boundary(cut) {
                return Some((&w[..cut], &w[cut..]));
            }
            // handle 3-byte \u{2019}
            let n_chars = suf.len();
            let mut idx = w.len();
            let mut cnt = 0;
            for (bi, _) in w.char_indices().rev() {
                idx = bi;
                cnt += 1;
                if cnt == n_chars {
                    break;
                }
            }
            if idx > 0 {
                return Some((&w[..idx], &w[idx..]));
            }
        }
    }
    None
}

fn tokenize_raw(text: &str) -> Vec<RawTok> {
    let mut out: Vec<RawTok> = Vec::new();
    let push = |out: &mut Vec<RawTok>, s: &str| out.push(RawTok { text: s.to_string(), ws: String::new() });
    let b = text.as_bytes();
    let mut i = 0;
    while i < text.len() {
        let ch = text[i..].chars().next().unwrap();
        if ch.is_whitespace() {
            let j = i;
            while i < text.len() {
                let c2 = text[i..].chars().next().unwrap();
                if c2.is_whitespace() {
                    i += c2.len_utf8();
                } else {
                    break;
                }
            }
            if let Some(last) = out.last_mut() {
                last.ws.push_str(&text[j..i]);
            }
            continue;
        }
        if ch == '.' {
            let mut j = i;
            while j < b.len() && b[j] == b'.' {
                j += 1;
            }
            push(&mut out, &text[i..j]);
            i = j;
            continue;
        }
        // initials: (?:[A-Za-z]\.){2,}
        if b[i].is_ascii_alphabetic() {
            let mut j = i;
            let mut pairs = 0;
            while j + 1 < b.len() && b[j].is_ascii_alphabetic() && b[j + 1] == b'.' {
                j += 2;
                pairs += 1;
            }
            if pairs >= 2 {
                push(&mut out, &text[i..j]);
                i = j;
                continue;
            }
            // letters '.' digits: "hit.311"
            let mut k = i;
            while k < b.len() && b[k].is_ascii_alphabetic() {
                k += 1;
            }
            if k + 1 < b.len() && b[k] == b'.' && b[k + 1].is_ascii_digit() {
                k += 1;
                while k < b.len() && b[k].is_ascii_digit() {
                    k += 1;
                }
                push(&mut out, &text[i..k]);
                i = k;
                continue;
            }
            // [A-Za-z]+(?:['’][A-Za-z]+)*
            let mut k = i;
            while k < text.len() {
                if b[k].is_ascii_alphabetic() {
                    k += 1;
                } else if (b[k] == b'\'' || text[k..].starts_with('\u{2019}'))
                    && {
                        let sep_len = if b[k] == b'\'' { 1 } else { 3 };
                        k + sep_len < b.len() && b[k + sep_len].is_ascii_alphabetic()
                    }
                {
                    k += if b[k] == b'\'' { 1 } else { 3 };
                } else {
                    break;
                }
            }
            let w = &text[i..k];
            if let Some((a, s)) = split_contraction(w) {
                push(&mut out, a);
                push(&mut out, s);
            } else {
                push(&mut out, w);
            }
            i = k;
            continue;
        }
        if b[i].is_ascii_digit() {
            let mut j = i;
            while j < b.len() && b[j].is_ascii_digit() {
                j += 1;
            }
            // Check ordinal: \d+(?:st|nd|rd|th)(?:['’]s)?
            let rest_low = text[j..].to_ascii_lowercase();
            if ["st", "nd", "rd", "th"].iter().any(|o| rest_low.starts_with(o)) {
                let ord_end = j + 2;
                let after = &text[ord_end..];
                if after.starts_with("'s") || after.starts_with("'S") {
                    push(&mut out, &text[i..ord_end]);
                    push(&mut out, &text[ord_end..ord_end + 2]);
                    i = ord_end + 2;
                    continue;
                } else if after.starts_with("\u{2019}s") || after.starts_with("\u{2019}S") {
                    push(&mut out, &text[i..ord_end]);
                    push(&mut out, &text[ord_end..ord_end + 4]);
                    i = ord_end + 4;
                    continue;
                } else {
                    push(&mut out, &text[i..ord_end]);
                    i = ord_end;
                    continue;
                }
            }
            // \d+(?:[.,]\d+)*
            let mut k = j;
            while k + 1 < b.len() && (b[k] == b'.' || b[k] == b',') && b[k + 1].is_ascii_digit() {
                k += 1;
                while k < b.len() && b[k].is_ascii_digit() {
                    k += 1;
                }
            }
            push(&mut out, &text[i..k]);
            i = k;
            let after = &text[i..];
            let poss_len = if after.starts_with("'s") || after.starts_with("'S") {
                2
            } else if after.starts_with("\u{2019}s") || after.starts_with("\u{2019}S") {
                4
            } else {
                0
            };
            if poss_len > 0 {
                let next_ok = text[i + poss_len..]
                    .chars()
                    .next()
                    .map(|c| !c.is_alphanumeric())
                    .unwrap_or(true);
                if next_ok {
                    push(&mut out, &text[i..i + poss_len]);
                    i += poss_len;
                }
            }
            continue;
        }
        if ch == '-' {
            let mut j = i;
            while j < b.len() && b[j] == b'-' {
                j += 1;
            }
            push(&mut out, &text[i..j]);
            i = j;
            continue;
        }
        let len = ch.len_utf8();
        push(&mut out, &text[i..i + len]);
        i += len;
    }
    out
}

fn in_list(w: &str, list: &[&str]) -> bool {
    list.contains(&w)
}

const DET: &[&str] = &["a", "an", "the", "this", "that", "these", "those", "some", "any", "each", "every", "no", "another", "either", "neither"];
const PRP: &[&str] = &["i", "you", "he", "she", "it", "we", "they", "me", "him", "her", "us", "them", "myself", "yourself", "himself", "herself", "itself", "ourselves", "themselves"];
const PRP_D: &[&str] = &["my", "your", "his", "her", "its", "our", "their"];
const PREP: &[&str] = &["in", "on", "at", "of", "for", "with", "from", "by", "about", "above", "across", "after", "against", "along", "among", "around", "before", "behind", "below", "beneath", "beside", "between", "beyond", "during", "except", "inside", "into", "near", "off", "onto", "outside", "over", "past", "since", "through", "throughout", "till", "toward", "towards", "under", "until", "upon", "within", "without"];
const CONJ: &[&str] = &["and", "or", "but", "nor", "so", "yet"];
const MOD: &[&str] = &["will", "would", "can", "could", "shall", "should", "may", "might", "must"];
const WH: &[&str] = &["who", "whom", "whose", "which", "what", "when", "where", "why", "how"];
const RB: &[&str] = &["not", "never", "very", "too", "also", "just", "only", "even", "still", "already", "always", "often", "sometimes", "usually", "really", "quite", "rather", "almost", "soon", "then", "now", "here", "there", "again", "once", "twice", "however", "thus", "therefore"];
const AUX_BE: &[&str] = &["be", "been", "is", "are", "was", "were", "being", "am"];
const NUM_SCALE: &[&str] = &["hundred", "thousand", "million", "billion", "trillion", "quadrillion", "half", "dozen"];
const AUX_HAVE: &[&str] = &["have", "has", "had", "having"];

fn punct_tag(text: &str) -> &'static str {
    match text {
        "." | "!" | "?" => ".",
        "," => ",",
        ":" | ";" => ":",
        "(" => "-LRB-",
        ")" => "-RRB-",
        "$" => "$",
        "#" => "#",
        "\u{201C}" => "``",
        "\u{201D}" | "\"" => "''",
        "-" => "HYPH",
        _ => "NFP",
    }
}

fn tag_raw(tokens: &[RawTok]) -> Vec<&'static str> {
    let mut tags = Vec::with_capacity(tokens.len());
    let mut prev: Option<String> = None;
    let mut prev_tag: Option<&'static str> = None;
    let mut quote_open = true;

    for i in 0..tokens.len() {
        let w = tokens[i].text.as_str();
        let lw = w.to_ascii_lowercase();
        let mut t: Option<&'static str> = None;

        if w.as_bytes().first().map(|b| b.is_ascii_digit()).unwrap_or(false) {
            t = Some("CD");
        } else if !w.bytes().any(|b| b.is_ascii_alphanumeric()) {
            t = Some(if (w == "\"" || w == "\u{201C}") && quote_open { "``" } else { punct_tag(w) });
        } else if w.starts_with('\'') || w.starts_with('\u{2018}') || w.starts_with('\u{2019}') {
            let suf = lw.replace(['\u{2018}', '\u{2019}'], "'");
            t = Some(match suf.as_str() {
                "n't" => "RB",
                "'s" => "POS",
                "'ll" | "'d" => "MD",
                _ => "VBP",
            });
        } else if w.len() > 1 && w == w.to_ascii_uppercase() {
            t = Some("NNP");
        } else if in_list(&lw, DET) {
            if lw == "a" && w == "A" && matches!(prev_tag, Some("DT" | "NN" | "NNP" | "CD")) {
                t = Some("NNP");
            } else if lw == "that" || lw == "this" {
                let next = tokens.get(i + 1).map(|nt| tag_raw(std::slice::from_ref(nt))[0]);
                let verb = prev_tag.map(|pt| pt.starts_with("VB") || pt.starts_with("MD")).unwrap_or(false);
                t = Some(if !verb && matches!(next, Some("DT" | "JJ" | "NN" | "NNS" | "NNP" | "CD")) { "DT" } else { "IN" });
            } else {
                t = Some("DT");
            }
        } else if in_list(&lw, PRP) {
            t = Some("PRP");
        } else if in_list(&lw, PRP_D) {
            t = Some("PRP$");
        } else if in_list(&lw, PREP) {
            t = Some("IN");
        } else if lw == "to" {
            t = Some("TO");
        } else if in_list(&lw, CONJ) {
            t = Some("CC");
        } else if in_list(&lw, MOD) {
            t = Some("MD");
        } else if in_list(&lw, WH) {
            t = Some(match lw.as_str() {
                "which" | "what" => "WDT",
                "who" | "whom" | "whose" => "WP",
                _ => "WRB",
            });
        } else if in_list(&lw, NUM_SCALE) && prev_tag == Some("CD") {
            t = Some("CD");
        } else if in_list(&lw, RB) || (lw.ends_with("ly") && lw.len() > 4) {
            t = Some("RB");
        } else if in_list(&lw, AUX_BE) || in_list(&lw, AUX_HAVE) {
            t = Some("VBP");
        }

        let tag = t.unwrap_or_else(|| {
            let p_str = prev.as_deref().unwrap_or("");
            if lw.ends_with("ing") && lw.len() > 4 {
                "VBG"
            } else if lw.ends_with("ed") && lw.len() > 3 {
                if in_list(p_str, AUX_HAVE) || in_list(p_str, AUX_BE) { "VBN" } else { "VBD" }
            } else if lw.ends_with('s')
                && lw.len() > 2
                && !["ss", "us", "is", "ous", "ics"].iter().any(|suf| lw.ends_with(suf))
            {
                let subj = prev_tag == Some("NN") || prev_tag == Some("PRP");
                if matches!(p_str, "he" | "she" | "it") || subj { "VBZ" } else { "NNS" }
            } else if p_str == "to" || in_list(p_str, MOD) || in_list(p_str, AUX_HAVE) {
                "VB"
            } else if !p_str.is_empty() && (in_list(p_str, DET) || in_list(p_str, PRP_D)) {
                "NN"
            } else if i > 0 && w.chars().next().map(|c| c.is_ascii_uppercase()).unwrap_or(false) {
                "NNP"
            } else {
                "NN"
            }
        });
        tags.push(tag);
        if matches!(w, "\"" | "\u{201C}" | "\u{201D}") {
            quote_open = !quote_open;
        }
        prev = Some(lw);
        prev_tag = Some(tag);
    }
    tags
}

/// Port of misaki's `SUBTOKEN_RE` (zero-regex exact match).
fn subtokenize(word: &str) -> Vec<String> {
    let chars: Vec<char> = word.chars().collect();
    let n = chars.len();
    let mut out = Vec::new();
    let is_apo = |c: char| matches!(c, '\'' | '\u{2018}' | '\u{2019}');
    let mut i = 0usize;

    while i < n {
        // 1. ^['‘’]+
        if i == 0 && is_apo(chars[i]) {
            let mut j = i;
            while j < n && is_apo(chars[j]) {
                j += 1;
            }
            out.push(chars[i..j].iter().collect());
            i = j;
            continue;
        }
        // 2. \p{Lu}(?=\p{Lu}\p{Ll})
        if chars[i].is_uppercase()
            && i + 2 < n
            && chars[i + 1].is_uppercase()
            && chars[i + 2].is_lowercase()
        {
            out.push(chars[i].to_string());
            i += 1;
            continue;
        }
        // 3. (?:^-)?(?:\d?[,.，]?\d)+
        let mut num_start = i;
        if i == 0 && chars[i] == '-' {
            num_start = 1;
        }
        if num_start < n {
            let mut k = num_start;
            let mut matched_num = false;
            loop {
                let save = k;
                if k < n && chars[k].is_ascii_digit() {
                    let k1 = k + 1;
                    if k1 < n && matches!(chars[k1], ',' | '.' | '\u{FF0C}') && k1 + 1 < n && chars[k1 + 1].is_ascii_digit() {
                        k = k1 + 2;
                        matched_num = true;
                        continue;
                    }
                    k = k1;
                    matched_num = true;
                    continue;
                }
                if k < n && matches!(chars[k], ',' | '.' | '\u{FF0C}') && k + 1 < n && chars[k + 1].is_ascii_digit() {
                    k += 2;
                    matched_num = true;
                    continue;
                }
                k = save;
                break;
            }
            if matched_num && (num_start == i || k > 1) {
                out.push(chars[i..k].iter().collect());
                i = k;
                continue;
            }
        }
        // 4. [-_]+
        if chars[i] == '-' || chars[i] == '_' {
            let mut j = i;
            while j < n && (chars[j] == '-' || chars[j] == '_') {
                j += 1;
            }
            out.push(chars[i..j].iter().collect());
            i = j;
            continue;
        }
        // 5. ['‘’]{2,}
        if is_apo(chars[i]) && i + 1 < n && is_apo(chars[i + 1]) {
            let mut j = i;
            while j < n && is_apo(chars[j]) {
                j += 1;
            }
            out.push(chars[i..j].iter().collect());
            i = j;
            continue;
        }
        // 6 & 7. camelCase split \p{L}*?(?:['‘’]\p{L})*?\p{Ll}(?=\p{Lu}) OR \p{L}+(?:['‘’]\p{L})*
        if chars[i].is_alphabetic() {
            let mut j = i;
            let mut camel_cut = None;
            while j < n {
                if chars[j].is_alphabetic() {
                    if chars[j].is_lowercase() && j + 1 < n && chars[j + 1].is_uppercase() {
                        camel_cut = Some(j + 1);
                        break;
                    }
                    j += 1;
                } else if is_apo(chars[j]) && j + 1 < n && chars[j + 1].is_alphabetic() {
                    j += 1;
                } else {
                    break;
                }
            }
            let end = camel_cut.unwrap_or(j);
            out.push(chars[i..end].iter().collect());
            i = end;
            continue;
        }
        // 8 & 9. trailing apostrophes or single non-letter/non-digit char
        if is_apo(chars[i]) {
            let mut j = i;
            while j < n && is_apo(chars[j]) {
                j += 1;
            }
            out.push(chars[i..j].iter().collect());
            i = j;
            continue;
        }
        out.push(chars[i].to_string());
        i += 1;
    }
    out
}

enum Item {
    One(MToken),
    Group(Vec<MToken>),
}

fn token_context(ctx: TokenContext, ps: Option<&str>, token: &MToken) -> TokenContext {
    let mut vowel = ctx.future_vowel;
    if let Some(p) = ps {
        for c in p.chars() {
            if is_vowel(c) || is_consonant(c) || is_non_quote_punct(c) {
                vowel = if is_non_quote_punct(c) { None } else { Some(is_vowel(c)) };
                break;
            }
        }
    }
    let future_to = token.text == "to"
        || token.text == "To"
        || (token.text == "TO" && matches!(token.tag.as_str(), "TO" | "IN"));
    TokenContext {
        future_vowel: vowel,
        future_to,
    }
}

fn resolve_tokens(tokens: &mut [MToken]) {
    let mut text = String::new();
    for (i, tk) in tokens.iter().enumerate() {
        text.push_str(&tk.text);
        if i + 1 < tokens.len() {
            text.push_str(&tk.whitespace);
        }
    }
    let mut kinds = 0u8;
    for c in text.chars() {
        if !is_subtoken_junk(c) {
            kinds |= if c.is_ascii_alphabetic() {
                1
            } else if c.is_ascii_digit() {
                2
            } else {
                4
            };
        }
    }
    let prespace = text.contains(' ') || text.contains('/') || kinds.count_ones() > 1;
    let len = tokens.len();
    for (i, tk) in tokens.iter_mut().enumerate() {
        if tk.phonemes.is_none() {
            if i + 1 == len && tk.text.chars().count() == 1 && is_non_quote_punct(tk.text.chars().next().unwrap()) {
                tk.phonemes = Some(tk.text.clone());
                tk.rating = Some(3);
            } else if tk.text.chars().all(is_subtoken_junk) {
                tk.phonemes = Some(String::new());
                tk.rating = Some(3);
            }
        } else if i > 0 {
            tk.prespace = prespace;
        }
    }
    if prespace {
        return;
    }
    let mut indices: Vec<(bool, usize, usize)> = Vec::new();
    for (i, tk) in tokens.iter().enumerate() {
        if let Some(ref p) = tk.phonemes {
            if !p.is_empty() {
                indices.push((p.contains(PRIMARY_STRESS), stress_weight(p), i));
            }
        }
    }
    if indices.len() == 2 && tokens[indices[0].2].text.len() == 1 {
        let i = indices[1].2;
        if let Some(ref p) = tokens[i].phonemes {
            tokens[i].phonemes = Some(apply_stress(p, Some(-0.5)));
        }
        return;
    }
    let n_primary = indices.iter().filter(|x| x.0).count();
    if indices.len() < 2 || n_primary <= (indices.len() + 1) / 2 {
        return;
    }
    indices.sort_by_key(|&(has_p, w, idx)| (has_p as u8, w, idx));
    for &(_, _, i) in &indices[..indices.len() / 2] {
        if let Some(ref p) = tokens[i].phonemes {
            tokens[i].phonemes = Some(apply_stress(p, Some(-0.5)));
        }
    }
}

fn fallback(db: &G2pDb, tk: &MToken) -> (Option<String>, Option<i32>) {
    let w = &tk.text;
    if let Some(ps) = db.en_oov_get(w).or_else(|| db.en_oov_get(&w.to_ascii_lowercase())) {
        return (Some(ps), Some(2));
    }
    let lower = w.to_ascii_lowercase();
    if let Some(entry) = db.en_lex_get(&lower) {
        let ps = match entry {
            EnLexEntry::Single(s) => Some(s),
            EnLexEntry::Map(m) => m.into_iter().find(|(k, _)| k == "DEFAULT").and_then(|(_, v)| v),
        };
        if ps.is_some() {
            return (ps, Some(3));
        }
    }
    if let Some(oov_ps) = crate::en_lts::pronounce_oov(db, w) {
        return (Some(oov_ps), Some(2));
    }
    lex_get_nnp(db, w)
}

/// Strip `[text](meta)` markdown links and leading whitespace, matching `EnG2P.preprocess`.
fn preprocess_en(text: &str) -> String {
    let s = text.trim_start();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < s.len() {
        if s.as_bytes()[i] == b'[' {
            if let Some(close_br) = s[i + 1..].find(']') {
                let mid = i + 1 + close_br;
                if mid + 1 < s.len() && s.as_bytes()[mid + 1] == b'(' {
                    if let Some(close_pa) = s[mid + 2..].find(')') {
                        out.push_str(&s[i + 1..mid]);
                        i = mid + 2 + close_pa + 1;
                        continue;
                    }
                }
            }
        }
        let ch = s[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

/// Full English G2P pipeline matching `scripts/browser_g2p/en_g2p.mjs`.
pub fn phonemize_en(db: &G2pDb, text: &str) -> String {
    let clean = preprocess_en(text);
    let raw = tokenize_raw(&clean);
    let tags = tag_raw(&raw);
    let mut tokens: Vec<MToken> = raw
        .into_iter()
        .zip(tags)
        .map(|(r, t)| MToken::new(r.text, t.to_string(), r.ws))
        .collect();

    // foldLeft
    let mut folded: Vec<MToken> = Vec::with_capacity(tokens.len());
    for tk in tokens.drain(..) {
        if !folded.is_empty() && !tk.is_head {
            let prev = folded.pop().unwrap();
            folded.push(merge_tokens(&[prev, tk], Some("")));
        } else {
            folded.push(tk);
        }
    }

    // retokenize
    let mut words: Vec<Item> = Vec::new();
    let mut currency: Option<String> = None;
    for i in 0..folded.len() {
        let token = &folded[i];
        let mut tks: Vec<MToken> = if token.alias.is_none() && token.phonemes.is_none() {
            let subs = subtokenize(&token.text);
            if subs.is_empty() {
                vec![token.clone()]
            } else {
                subs.into_iter()
                    .map(|t| {
                        let mut m = MToken::new(t, token.tag.clone(), String::new());
                        m.num_flags = token.num_flags.clone();
                        m.stress = token.stress;
                        m
                    })
                    .collect()
            }
        } else {
            vec![token.clone()]
        };
        tks.last_mut().unwrap().whitespace = token.whitespace.clone();

        let tlen = tks.len();
        for j in 0..tlen {
            let prev_last = if j > 0 { tks[j - 1].text.chars().last() } else { None };
            let next_first = if j + 1 < tlen { tks[j + 1].text.chars().next() } else { None };
            let tk = &mut tks[j];
            if tk.alias.is_none() && tk.phonemes.is_none() {
                if tk.tag == "$" && currency_words(&tk.text).is_some() {
                    currency = Some(tk.text.clone());
                    tk.phonemes = Some(String::new());
                    tk.rating = Some(4);
                } else if tk.tag == ":" && (tk.text == "-" || tk.text == "\u{2013}") {
                    tk.phonemes = Some("\u{2014}".to_string());
                    tk.rating = Some(3);
                } else if is_punct_tag(&tk.tag)
                    && !tk.text.chars().all(|c| c.is_ascii_alphabetic())
                {
                    let ph = match tk.tag.as_str() {
                        "-LRB-" => "(".to_string(),
                        "-RRB-" => ")".to_string(),
                        "``" => "\u{201C}".to_string(),
                        "\"\"" | "''" => "\u{201D}".to_string(),
                        _ => tk.text.chars().filter(|&c| is_punct(c)).collect(),
                    };
                    tk.phonemes = Some(ph);
                    tk.rating = Some(4);
                } else if currency.is_some() {
                    if tk.tag != "CD" {
                        currency = None;
                    } else if j + 1 == tlen
                        && (i + 1 == folded.len() || folded[i + 1].tag != "CD")
                    {
                        tk.currency = currency.clone();
                    }
                } else if j > 0
                    && j + 1 < tlen
                    && tk.text == "2"
                    && (prev_last.map(|c| c.is_ascii_alphabetic()).unwrap_or(false)
                        || next_first.map(|c| c.is_ascii_alphabetic()).unwrap_or(false))
                {
                    tk.alias = Some("to".to_string());
                }
            }
            let tk_owned = tk.clone();
            if tk_owned.alias.is_some() || tk_owned.phonemes.is_some() {
                words.push(Item::One(tk_owned));
            } else {
                let push_to_prev = matches!(
                    words.last(),
                    Some(Item::Group(g)) if g.last().map(|x| x.whitespace.is_empty()).unwrap_or(false)
                );
                if push_to_prev {
                    if let Some(Item::Group(g)) = words.last_mut() {
                        let mut m = tk_owned;
                        m.is_head = false;
                        g.push(m);
                    }
                } else if !tk_owned.whitespace.is_empty() {
                    words.push(Item::One(tk_owned));
                } else {
                    words.push(Item::Group(vec![tk_owned]));
                }
            }
        }
    }

    // Simplify 1-element groups
    for item in &mut words {
        if let Item::Group(g) = item {
            if g.len() == 1 {
                *item = Item::One(g.remove(0));
            }
        }
    }

    // Reverse context pass
    let mut ctx = TokenContext::default();
    for i in (0..words.len()).rev() {
        match &mut words[i] {
            Item::One(w) => {
                if w.phonemes.is_none() {
                    let (p, r) = lex_call(db, w, ctx);
                    w.phonemes = p;
                    w.rating = r;
                }
                if w.phonemes.is_none() {
                    let (p, r) = fallback(db, w);
                    w.phonemes = p;
                    w.rating = r;
                }
                ctx = token_context(ctx, w.phonemes.as_deref(), w);
            }
            Item::Group(w) => {
                let mut left = 0usize;
                let mut right = w.len();
                let mut should_fallback = false;
                while left < right {
                    let any_set = w[left..right]
                        .iter()
                        .any(|x| x.alias.is_some() || x.phonemes.is_some());
                    let tk_opt = if !any_set {
                        Some(merge_tokens(&w[left..right], None))
                    } else {
                        None
                    };
                    let (ps, rating) = if let Some(ref tk) = tk_opt {
                        lex_call(db, tk, ctx)
                    } else {
                        (None, None)
                    };
                    if let Some(p) = ps {
                        w[left].phonemes = Some(p.clone());
                        w[left].rating = rating;
                        for x in &mut w[left + 1..right] {
                            x.phonemes = Some(String::new());
                            x.rating = rating;
                        }
                        ctx = token_context(ctx, Some(&p), tk_opt.as_ref().unwrap());
                        right = left;
                        left = 0;
                    } else if left + 1 < right {
                        left += 1;
                    } else {
                        right -= 1;
                        if w[right].phonemes.is_none() {
                            if w[right].text.chars().all(is_subtoken_junk) {
                                w[right].phonemes = Some(String::new());
                                w[right].rating = Some(3);
                            } else {
                                should_fallback = true;
                                break;
                            }
                        }
                        left = 0;
                    }
                }
                if should_fallback {
                    let tk = merge_tokens(w, None);
                    let (p, r) = fallback(db, &tk);
                    w[0].phonemes = p;
                    w[0].rating = r;
                    for j in 1..w.len() {
                        w[j].phonemes = Some(String::new());
                        w[j].rating = r;
                    }
                } else {
                    resolve_tokens(w);
                }
            }
        }
    }

    let mut out = String::new();
    for item in words {
        let tk = match item {
            Item::One(t) => t,
            Item::Group(g) => merge_tokens(&g, Some("")),
        };
        if let Some(p) = tk.phonemes {
            out.push_str(&p.replace('\u{027E}', "T").replace('\u{0294}', "t"));
        }
        out.push_str(&tk.whitespace);
    }
    out
}
