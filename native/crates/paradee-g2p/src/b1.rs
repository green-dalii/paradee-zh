//! Opt-in R8 + B1 Mandarin reading revision layer (exact port of `scripts/g2p_reading.py`
//! and `scripts/g2p_b1.py`, default OFF).
//!
//! Contract: every rewrite preserves token count, `/` boundaries, punctuation positions, and
//! syllable phone length.

use crate::zh_g2p::{zh_map, ZhToken};

/// R8 single-character default override: `为` -> `wei2` (instead of pypinyin's `wei4`).
pub fn r8_single_char_override(c: char) -> Option<(&'static str, &'static str)> {
    if c == '为' {
        Some(("", "uei2"))
    } else {
        None
    }
}

/// R8 (9 entries) + B1 (18 entries) phrase overrides applied on top of `pinyin_phrases`
/// when `reading_rev` / `b1` is enabled.
/// Values are `(initial, final_tone3)` pairs matching pypinyin `Style.INITIALS` + `Style.FINALS_TONE3`.
pub fn phrase_override(word: &str, reading_rev: bool, b1: bool) -> Option<&'static [(&'static str, &'static str)]> {
    if b1 {
        let hit: Option<&'static [(&'static str, &'static str)]> = match word {
            "睡不着" => Some(&[("sh", "uei4"), ("b", "u4"), ("zh", "ao2")]),
            "火着" => Some(&[("h", "uo3"), ("zh", "ao2")]),
            "抽空" => Some(&[("ch", "ou1"), ("k", "ong4")]),
            "来调" => Some(&[("l", "ai2"), ("t", "iao2")]),
            "一行" => Some(&[("", "i1"), ("h", "ang2")]),
            "数一数" => Some(&[("sh", "u3"), ("", "i1"), ("sh", "u3")]),
            "重来" => Some(&[("ch", "ong2"), ("l", "ai2")]),
            "空空儿" => Some(&[("k", "ong1"), ("k", "ong1"), ("", "er2")]),
            "流血" => Some(&[("l", "iou2"), ("x", "ve4")]),
            "相片" => Some(&[("x", "iang4"), ("p", "ian4")]),
            "恶心" => Some(&[("", "e3"), ("x", "in5")]),
            "倔强" => Some(&[("j", "ve4"), ("j", "iang4")]),
            "大夫" => Some(&[("d", "ai4"), ("f", "u5")]),
            "薄荷" => Some(&[("b", "o4"), ("h", "e5")]),
            "结实" => Some(&[("j", "ie1"), ("sh", "i5")]),
            "商量" => Some(&[("sh", "ang1"), ("l", "iang5")]),
            "为避" => Some(&[("", "uei4"), ("b", "i4")]),
            "赢得" => Some(&[("", "ing2"), ("d", "e2")]),
            _ => None,
        };
        if hit.is_some() {
            return hit;
        }
    }
    if reading_rev {
        return match word {
            "为人民" => Some(&[("", "uei4"), ("r", "en2"), ("m", "in2")]),
            "为着" => Some(&[("", "uei4"), ("zh", "e5")]),
            "为他" => Some(&[("", "uei4"), ("t", "a1")]),
            "为她" => Some(&[("", "uei4"), ("t", "a1")]),
            "为我" => Some(&[("", "uei4"), ("", "uo3")]),
            "为你" => Some(&[("", "uei4"), ("n", "i3")]),
            "为它" => Some(&[("", "uei4"), ("t", "a1")]),
            "为谁" => Some(&[("", "uei4"), ("sh", "ei2")]),
            "更为" => Some(&[("g", "eng4"), ("", "uei2")]),
            _ => None,
        };
    }
    None
}

/// Check if `frag` is a strict prefix of any override phrase (needed for forward max-match!).
pub fn has_override_prefix(frag: &str, reading_rev: bool, b1: bool) -> bool {
    const B1_KEYS: &[&str] = &[
        "睡不着", "火着", "抽空", "来调", "一行", "数一数", "重来", "空空儿", "流血",
        "相片", "恶心", "倔强", "大夫", "薄荷", "结实", "商量", "为避", "赢得",
    ];
    const R8_KEYS: &[&str] = &["为人民", "为着", "为他", "为她", "为我", "为你", "为它", "为谁", "更为"];
    if b1 && B1_KEYS.iter().any(|k| k.len() > frag.len() && k.starts_with(frag)) {
        return true;
    }
    if reading_rev && R8_KEYS.iter().any(|k| k.len() > frag.len() && k.starts_with(frag)) {
        return true;
    }
    false
}

// ------------------------------------------------------------------ Post-token R8 + B1 passes

fn zh2init(c: char) -> Option<&'static str> {
    Some(match c {
        'ㄅ' => "b", 'ㄆ' => "p", 'ㄇ' => "m", 'ㄈ' => "f", 'ㄉ' => "d", 'ㄊ' => "t",
        'ㄋ' => "n", 'ㄌ' => "l", 'ㄍ' => "g", 'ㄎ' => "k", 'ㄏ' => "h", 'ㄐ' => "j",
        'ㄑ' => "q", 'ㄒ' => "x", 'ㄓ' => "zh", 'ㄔ' => "ch", 'ㄕ' => "sh", 'ㄖ' => "r",
        'ㄗ' => "z", 'ㄘ' => "c", 'ㄙ' => "s",
        _ => return None,
    })
}

fn zh2fin(c: char) -> Option<&'static str> {
    Some(match c {
        'ㄚ' => "a", 'ㄛ' => "o", 'ㄜ' => "e", 'ㄝ' => "ie", 'ㄞ' => "ai", 'ㄟ' => "ei",
        'ㄠ' => "ao", 'ㄡ' => "ou", 'ㄢ' => "an", 'ㄣ' => "en", 'ㄤ' => "ang", 'ㄥ' => "eng",
        'ㄦ' => "er", 'ㄧ' => "i", 'ㄨ' => "u", 'ㄩ' => "v", 'ㄭ' => "ii", '十' => "iii",
        '月' => "ve", '压' => "ia", '言' => "ian", '阳' => "iang", '要' => "iao", '阴' => "in",
        '应' => "ing", '用' => "iong", '又' => "iou", '中' => "ong", '穵' => "ua", '外' => "uai",
        '万' => "uan", '王' => "uang", '为' => "uei", '文' => "uen", '瓮' => "ueng", '我' => "uo",
        '元' => "van", '云' => "vn",
        _ => return None,
    })
}

/// Decode a zhuyin token into `[(char_start, char_end, init, final_with_tone)]`.
fn decode_zhuyin(phones: &str) -> Option<Vec<(usize, usize, &'static str, String)>> {
    let chars: Vec<char> = phones.chars().collect();
    let n = chars.len();
    let mut i = 0;
    let mut out = Vec::new();
    while i < n {
        let start = i;
        let mut init = "";
        if let Some(ini) = zh2init(chars[i]) {
            init = ini;
            i += 1;
            if i >= n {
                return None;
            }
        }
        let fin_base = zh2fin(chars[i])?;
        i += 1;
        let mut fin = String::from(fin_base);
        if i < n && chars[i] == 'R' {
            fin.push('R');
            i += 1;
        }
        if i >= n || !matches!(chars[i], '1'..='5') {
            return None;
        }
        fin.push(chars[i]);
        i += 1;
        out.push((start, i, init, fin));
    }
    Some(out)
}

fn prev_content(tokens: &[ZhToken], i: usize) -> Option<&str> {
    tokens[..i]
        .iter()
        .rev()
        .find(|t| t.tag != "x" && t.tag != "eng" && !t.text.is_empty())
        .map(|t| t.text.as_str())
}

fn next_content(tokens: &[ZhToken], i: usize) -> Option<&str> {
    tokens[i + 1..]
        .iter()
        .find(|t| t.tag != "x" && t.tag != "eng" && !t.text.is_empty())
        .map(|t| t.text.as_str())
}

/// R8 pronoun-context guard (`g2p_reading.py:107-113`): single-char `为` + pronoun/person -> `为4`.
pub(crate) fn apply_r8_post(tokens: &mut [ZhToken]) {
    const PRONOUN_HEADS: &str = "我你他她它您咱谁民人此何";
    for i in 0..tokens.len() {
        if tokens[i].text != "为" || tokens[i].phonemes.as_deref() != Some("为2") {
            continue;
        }
        if let Some(nxt) = next_content(tokens, i) {
            if let Some(c0) = nxt.chars().next() {
                if PRONOUN_HEADS.contains(c0) {
                    tokens[i].phonemes = Some("为4".to_string());
                }
            }
        }
    }
}

fn restore_tone(word_chars: &[char], word: &str, idx: usize, pre_fin: &[String], surface_tone: char, nxt_text: &str) -> bool {
    const NEVER_RESTORE: &str = "的了着过们子么个吧呢啊嘛呀呗";
    const PARTICLE_DE_WORDS: &[&str] = &["忽地", "蓦地", "猛地", "腾地", "霍地", "兀地", "倏地", "悄地"];
    const DE_NEXT: &str = "中到了分奖名手力利救知益罪意宠逞";
    const DE_WORDS: &[&str] = &[
        "获得", "赢得", "取得", "得到", "得以", "得知", "得分", "得失", "得罪", "得体",
        "得力", "难得", "非得", "为得", "求得", "夺得", "乐得", "自得", "博得", "觅得", "得了",
    ];
    let ch = word_chars[idx];
    if NEVER_RESTORE.contains(ch) || surface_tone != '5' {
        return false;
    }
    let pre = pre_fin.get(idx).map(|s| s.as_str()).unwrap_or("");
    let Some(pre_tone) = pre.chars().last() else {
        return false;
    };
    if pre_tone == '5' {
        return false;
    }
    if ch == '地' {
        if PARTICLE_DE_WORDS.contains(&word) {
            return false;
        }
        return idx + 1 == word_chars.len() || pre_tone == '4';
    }
    if ch == '得' {
        if word == "得" {
            return nxt_text.chars().next().map(|c| DE_NEXT.contains(c)).unwrap_or(false);
        }
        return DE_WORDS.contains(&word);
    }
    if ch == '发' {
        return word == "头发" && pre_tone == '4';
    }
    if idx + 1 != word_chars.len() {
        return true;
    }
    false
}

/// B1 post-token pass (`g2p_b1.py:181-271`): `_fix_wei`, `_fix_read`, `_fix_sandhi`.
pub(crate) fn apply_b1_post(tokens: &mut [ZhToken]) {
    const WEI_ADVERBS: &[&str] = &["共", "只", "仅", "就", "才"];
    const DEGREE_CHARS: &str = "很太较更最挺真极";
    const DEGREE_WORDS: &[&str] = &["很", "太", "较", "更", "最", "挺", "真", "非常", "极", "十分", "相当", "不"];
    const CHONG_NEXT: &str = "来新复做写读建申";

    for i in 0..tokens.len() {
        if tokens[i].tag == "x" || tokens[i].tag == "eng" || tokens[i].text.is_empty() || tokens[i].phonemes.is_none() {
            continue;
        }
        let prev_text = prev_content(tokens, i).unwrap_or("").to_string();
        let nxt_text = next_content(tokens, i).unwrap_or("").to_string();
        let word = tokens[i].text.clone();
        let word_chars: Vec<char> = word.chars().collect();

        // 1. _fix_wei
        if word == "为" {
            if let Some(ref ps) = tokens[i].phonemes {
                if ps.starts_with("为2") && WEI_ADVERBS.contains(&prev_text.as_str()) {
                    tokens[i].phonemes = Some(format!("为4{}", &ps["为2".len()..]));
                }
            }
        }

        // 2. _fix_read
        if let Some(ref ps) = tokens[i].phonemes {
            if let Some(syl) = decode_zhuyin(ps) {
                if syl.len() == word_chars.len() {
                    let (start, end, ini, ref fin) = *syl.last().unwrap();
                    let fin_tone = fin.chars().last().unwrap_or('5');
                    let fin_stem = &fin[..fin.len() - 1];
                    let last_ch = *word_chars.last().unwrap();
                    let mut new_pair: Option<(&str, &str, char)> = None;
                    if last_ch == '长' {
                        let deg = prev_text.chars().last().map(|c| DEGREE_CHARS.contains(c)).unwrap_or(false)
                            || (word_chars.len() > 1 && DEGREE_CHARS.contains(word_chars[word_chars.len() - 2]));
                        if deg && (ini != "ch" || fin_stem != "ang" || fin_tone != '2') {
                            new_pair = Some(("ch", "ang", '2'));
                        }
                    } else if word == "重" && nxt_text.chars().next().map(|c| CHONG_NEXT.contains(c)).unwrap_or(false) {
                        if ini == "zh" && fin == "ong4" {
                            new_pair = Some(("zh", "ong", '2'));
                        }
                    } else if word == "干" && DEGREE_WORDS.contains(&prev_text.as_str()) {
                        if ini == "g" && fin == "an4" {
                            new_pair = Some(("g", "an", '1'));
                        }
                    } else if word == "地" && matches!(prev_text.chars().last(), Some('等' | '各')) {
                        if ini == "d" && fin == "e5" {
                            new_pair = Some(("d", "i", '4'));
                        }
                    }
                    if let Some((ni, nf, nt)) = new_pair {
                        if let (Some(zi), Some(zf)) = (zh_map(ni), zh_map(nf)) {
                            let chunk = format!("{zi}{zf}{nt}");
                            let pchars: Vec<char> = ps.chars().collect();
                            if end - start == chunk.chars().count() {
                                let mut rebuilt = String::new();
                                for &c in &pchars[..start] { rebuilt.push(c); }
                                rebuilt.push_str(&chunk);
                                for &c in &pchars[end..] { rebuilt.push(c); }
                                tokens[i].phonemes = Some(rebuilt);
                            }
                        }
                    }
                }
            }
        }

        // 3. _fix_sandhi
        if let Some(ref ps) = tokens[i].phonemes {
            if let Some(syl) = decode_zhuyin(ps) {
                if syl.len() == word_chars.len() && tokens[i].pre_finals.len() == word_chars.len() {
                    let mut out: Vec<char> = ps.chars().collect();
                    let mut changed = false;
                    for (k, &(_start, end, _ini, ref fin)) in syl.iter().enumerate() {
                        let surf_tone = fin.chars().last().unwrap_or('5');
                        if !restore_tone(&word_chars, &word, k, &tokens[i].pre_finals, surf_tone, &nxt_text) {
                            continue;
                        }
                        if let Some(pre_tone) = tokens[i].pre_finals[k].chars().last() {
                            if pre_tone != surf_tone {
                                out[end - 1] = pre_tone;
                                changed = true;
                            }
                        }
                    }
                    if changed {
                        tokens[i].phonemes = Some(out.into_iter().collect());
                    }
                }
            }
        }
    }
}
