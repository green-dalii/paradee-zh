//! Tolerant front-end sanitization (exact port of `scripts/paradee_zh.py` tolerant mode).
//!
//! Strict mode (default) fails loudly on OOV (AGENTS.md #2). Tolerant mode strips URLs, emails,
//! emoji/unsupported scripts, and iteratively repairs OOV characters, recording EVERY drop in
//! `DroppedItem` so nothing is ever silently dropped.

use serde::Serialize;

#[derive(Debug, Clone, Serialize)]
pub struct DroppedItem {
    pub kind: String,
    pub text: String,
    pub why: String,
}

#[inline]
fn is_cjk(c: char) -> bool {
    let cp = c as u32;
    matches!(
        cp,
        0x3400..=0x4DBF | 0x4E00..=0x9FFF | 0xF900..=0xFAFF | 0x20000..=0x2FA1F
    )
}

#[inline]
fn is_cjk_punct(c: char) -> bool {
    "，。！？；：、（）《》【】「」『』…—–～·〈〉〔〕".contains(c)
}

#[inline]
fn is_readable_char(c: char) -> bool {
    if c.is_ascii() {
        return !c.is_control() || matches!(c, ' ' | '\t' | '\n' | '\r');
    }
    if is_cjk(c) || is_cjk_punct(c) {
        return true;
    }
    // Common Latin/currency/math symbols handled by normalize_text
    matches!(
        c,
        '￥' | '¥' | '€' | '£' | '℃' | '℉' | '‰' | '°' | '×' | '÷' | '≈' | '≤' | '≥'
            | '±' | '→' | '“' | '”' | '‘' | '’' | '«' | '»' | '．' | '\u{3000}'
    )
}

/// Strip URLs (`http(s)://...`, `ftp://...`, `www....`) and emails, recording each drop.
pub fn strip_links(text: &str, dropped: &mut Vec<DroppedItem>) -> String {
    let mut out = String::with_capacity(text.len());
    let mut i = 0;
    while i < text.len() {
        let rest = &text[i..];
        let lower = rest.get(..8).unwrap_or(rest).to_ascii_lowercase();
        if lower.starts_with("http://") || lower.starts_with("https://") || lower.starts_with("ftp://") || lower.starts_with("www.") {
            let mut j = i;
            while j < text.len() {
                let c = text[j..].chars().next().unwrap();
                if c.is_whitespace() || is_cjk(c) || is_cjk_punct(c) {
                    break;
                }
                j += c.len_utf8();
            }
            dropped.push(DroppedItem {
                kind: "url".to_string(),
                text: text[i..j].to_string(),
                why: "URL stripped in tolerant mode".to_string(),
            });
            i = j;
            continue;
        }
        // Email heuristic: local@domain.tld
        let c = rest.chars().next().unwrap();
        if c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '+' | '-') {
            let mut j = i;
            let mut at_pos = None;
            let mut dot_after_at = false;
            while j < text.len() {
                let ch = text[j..].chars().next().unwrap();
                if ch == '@' && at_pos.is_none() && j > i {
                    at_pos = Some(j);
                    j += 1;
                } else if ch.is_ascii_alphanumeric() || matches!(ch, '_' | '.' | '+' | '-') {
                    if let Some(at) = at_pos {
                        if ch == '.' && j > at + 1 {
                            dot_after_at = true;
                        }
                    }
                    j += 1;
                } else {
                    break;
                }
            }
            if at_pos.is_some() && dot_after_at {
                dropped.push(DroppedItem {
                    kind: "email".to_string(),
                    text: text[i..j].to_string(),
                    why: "email stripped in tolerant mode".to_string(),
                });
                i = j;
                continue;
            }
        }
        out.push(c);
        i += c.len_utf8();
    }
    out
}

/// Strip emoji, unsupported scripts, and control characters, recording them in `dropped`.
pub fn strip_unreadable(text: &str, dropped: &mut Vec<DroppedItem>) -> String {
    let mut out = String::with_capacity(text.len());
    let mut bad_buf = String::new();
    for c in text.chars() {
        if is_readable_char(c) {
            if !bad_buf.is_empty() {
                dropped.push(DroppedItem {
                    kind: "unreadable".to_string(),
                    text: std::mem::take(&mut bad_buf),
                    why: "unsupported script/emoji stripped in tolerant mode".to_string(),
                });
            }
            out.push(c);
        } else {
            bad_buf.push(c);
        }
    }
    if !bad_buf.is_empty() {
        dropped.push(DroppedItem {
            kind: "unreadable".to_string(),
            text: bad_buf,
            why: "unsupported script/emoji stripped in tolerant mode".to_string(),
        });
    }
    out
}
