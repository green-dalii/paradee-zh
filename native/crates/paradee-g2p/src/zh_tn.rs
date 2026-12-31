//! Chinese text normalization (`normalize_text`), `cn2an` (`an2cn`), punctuation mapping,
//! sentence splitting, and phoneme-boundary chunking (`<= 510`).
//!
//! Exact zero-regex port of `scripts/paradee_zh.py` and `scripts/browser_g2p/g2p.mjs`.

pub const MAX_PHONEMES: usize = 510;

/// Python `str.isspace()` exact match.
#[inline]
pub fn is_py_space(c: char) -> bool {
    matches!(
        c,
        '\t' | '\n'
            | '\x0b'
            | '\x0c'
            | '\r'
            | ' '
            | '\x1c'..='\x1f'
            | '\u{0085}'
            | '\u{00a0}'
            | '\u{1680}'
            | '\u{2000}'..='\u{200a}'
            | '\u{2028}'
            | '\u{2029}'
            | '\u{202f}'
            | '\u{205f}'
            | '\u{3000}'
    )
}

pub fn py_strip(s: &str) -> &str {
    s.trim_matches(is_py_space)
}

const NUMBER_LOW: [&str; 10] = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九"];
const UNIT_LOW_ORDER: [&str; 16] = [
    "", "十", "百", "千", "万", "十", "百", "千", "亿", "十", "百", "千", "万", "十", "百", "千",
];

fn integer_convert(integer_data: &str) -> Option<String> {
    if integer_data.is_empty() || !integer_data.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    // Python str(int(x)): strip leading zeros
    let trimmed = integer_data.trim_start_matches('0');
    let s = if trimmed.is_empty() { "0" } else { trimmed };
    let n = s.len();
    if n > UNIT_LOW_ORDER.len() {
        return None;
    }
    let bytes = s.as_bytes();
    let mut out = String::new();
    for i in 0..n {
        let d = (bytes[i] - b'0') as usize;
        if d != 0 {
            out.push_str(NUMBER_LOW[d]);
            out.push_str(UNIT_LOW_ORDER[n - i - 1]);
        } else {
            if (n - i - 1) % 4 == 0 {
                out.push_str(NUMBER_LOW[0]);
                out.push_str(UNIT_LOW_ORDER[n - i - 1]);
            }
            if i > 0 && !out.ends_with('零') {
                out.push_str(NUMBER_LOW[0]);
            }
        }
    }
    let mut out = out
        .replace("零零", "零")
        .replace("零万", "万")
        .replace("零亿", "亿")
        .replace("亿万", "亿");
    out = out.trim_matches('零').to_string();
    // /([万亿])零([一二三四五六七八九][千])/ -> "$1$2"
    let chars: Vec<char> = out.chars().collect();
    let mut cleaned = String::with_capacity(out.len());
    let mut i = 0;
    while i < chars.len() {
        if i + 3 < chars.len()
            && (chars[i] == '万' || chars[i] == '亿')
            && chars[i + 1] == '零'
            && "一二三四五六七八九".contains(chars[i + 2])
            && chars[i + 3] == '千'
        {
            cleaned.push(chars[i]);
            cleaned.push(chars[i + 2]);
            cleaned.push(chars[i + 3]);
            i += 4;
        } else {
            cleaned.push(chars[i]);
            i += 1;
        }
    }
    if cleaned.starts_with("一十") {
        cleaned = cleaned["一".len()..].to_string();
    }
    if cleaned.is_empty() {
        cleaned.push('零');
    }
    Some(cleaned)
}

fn decimal_convert(decimal_data: &str) -> String {
    let take = decimal_data.len().min(16);
    if take == 0 {
        return String::new();
    }
    let mut out = String::from("点");
    for &b in &decimal_data.as_bytes()[..take] {
        out.push_str(NUMBER_LOW[(b - b'0') as usize]);
    }
    out
}

fn direct_convert(inputs: &str) -> String {
    let mut out = String::new();
    for b in inputs.bytes() {
        if b == b'.' {
            out.push('点');
        } else if b.is_ascii_digit() {
            out.push_str(NUMBER_LOW[(b - b'0') as usize]);
        }
    }
    out
}

pub fn an2cn(inputs: &str, direct: bool) -> Option<String> {
    if inputs.is_empty() {
        return None;
    }
    if !inputs.bytes().all(|b| b.is_ascii_digit() || b == b'.' || b == b'-') {
        return None;
    }
    let (sign, rest) = if let Some(r) = inputs.strip_prefix('-') {
        ("负", r)
    } else {
        ("", inputs)
    };
    let body = if direct {
        direct_convert(rest)
    } else {
        let mut parts = rest.split('.');
        let p0 = parts.next()?;
        match (parts.next(), parts.next()) {
            (None, None) => integer_convert(p0)?,
            (Some(p1), None) => format!("{}{}", integer_convert(p0)?, decimal_convert(p1)),
            _ => return None,
        }
    };
    Some(format!("{sign}{body}"))
}

const MEASURE_WORDS: [&str; 35] = [
    "千克", "公斤", "厘米", "毫米", "公里", "毫升", "小时", "分钟", "斤", "克", "吨", "米", "升",
    "元", "角", "分", "个", "只", "条", "张", "块", "瓶", "杯", "份", "本", "辆", "台", "匹",
    "头", "位", "亩", "秒", "天", "半", "",
];

fn starts_with_measure(s: &str) -> bool {
    for &mw in &MEASURE_WORDS[..34] {
        if s.starts_with(mw) {
            return true;
        }
    }
    false
}

/// Exact port of `cn2an.transform(text, 'an2cn')` (matching `g2p.mjs:227-235`).
pub fn cn2an_transform(inputs: &str) -> String {
    // 1. RE_RANGE: \d+(\.\d+)?-\d+(\.\d+)?(?=(MEASURE_WORDS))
    let s = replace_ranges(inputs);
    // 2. RE_DATE: (\d{2,4}年)?(\d{1,2}月)?(\d{1,2}日)?
    let s = replace_dates(&s);
    // 3. RE_FRACTION: \d+/\d+
    let s = replace_fractions(&s);
    // 4. RE_PERCENT: -?(\d+\.)?\d+%
    let s = replace_percents(&s);
    // 5. RE_CELSIUS: \d+℃
    let s = replace_celsius(&s);
    // 6. RE_NUMBER: -?(\d+\.)?\d+
    replace_numbers(&s)
}

fn scan_num_opt_dec(b: &[u8], i: usize) -> Option<usize> {
    let mut j = i;
    while j < b.len() && b[j].is_ascii_digit() {
        j += 1;
    }
    if j == i {
        return None;
    }
    if j + 1 < b.len() && b[j] == b'.' && b[j + 1].is_ascii_digit() {
        j += 1;
        while j < b.len() && b[j].is_ascii_digit() {
            j += 1;
        }
    }
    Some(j)
}

fn replace_ranges(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        if b[i].is_ascii_digit() {
            if let Some(j1) = scan_num_opt_dec(b, i) {
                if j1 < b.len() && b[j1] == b'-' {
                    if let Some(j2) = scan_num_opt_dec(b, j1 + 1) {
                        if starts_with_measure(&s[j2..]) {
                            if let (Some(a), Some(c)) = (an2cn(&s[i..j1], false), an2cn(&s[j1 + 1..j2], false)) {
                                out.push_str(&a);
                                out.push('到');
                                out.push_str(&c);
                                i = j2;
                                continue;
                            }
                        }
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

fn match_digits_suffix<'a>(s: &'a str, min_d: usize, max_d: usize, suf: &str) -> Option<(usize, &'a str)> {
    let b = s.as_bytes();
    let mut k = 0;
    while k < b.len() && k < max_d && b[k].is_ascii_digit() {
        k += 1;
    }
    if k >= min_d && s[k..].starts_with(suf) {
        return Some((k + suf.len(), &s[..k]));
    }
    None
}

fn replace_dates(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < s.len() {
        let mut cur = i;
        let mut matched = false;
        let mut year_part: Option<&str> = None;
        let mut month_part: Option<&str> = None;
        let mut day_part: Option<&str> = None;

        if let Some((adv, d)) = match_digits_suffix(&s[cur..], 2, 4, "年") {
            year_part = Some(d);
            cur += adv;
            matched = true;
        }
        if let Some((adv, d)) = match_digits_suffix(&s[cur..], 1, 2, "月") {
            month_part = Some(d);
            cur += adv;
            matched = true;
        }
        if let Some((adv, d)) = match_digits_suffix(&s[cur..], 1, 2, "日") {
            day_part = Some(d);
            cur += adv;
            matched = true;
        }
        if matched {
            let mut rep = String::new();
            let mut ok = true;
            if let Some(y) = year_part {
                if let Some(v) = an2cn(y, true) {
                    rep.push_str(&v);
                    rep.push('年');
                } else {
                    ok = false;
                }
            }
            if let Some(m) = month_part {
                if let Some(v) = an2cn(m, false) {
                    rep.push_str(&v);
                    rep.push('月');
                } else {
                    ok = false;
                }
            }
            if let Some(d) = day_part {
                if let Some(v) = an2cn(d, false) {
                    rep.push_str(&v);
                    rep.push('日');
                } else {
                    ok = false;
                }
            }
            if ok {
                out.push_str(&rep);
            } else {
                out.push_str(&s[i..cur]);
            }
            i = cur;
            continue;
        }
        let ch = s[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

fn replace_fractions(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        if b[i].is_ascii_digit() {
            let mut j1 = i;
            while j1 < b.len() && b[j1].is_ascii_digit() {
                j1 += 1;
            }
            if j1 + 1 < b.len() && b[j1] == b'/' && b[j1 + 1].is_ascii_digit() {
                let mut j2 = j1 + 1;
                while j2 < b.len() && b[j2].is_ascii_digit() {
                    j2 += 1;
                }
                if let (Some(num), Some(den)) = (an2cn(&s[i..j1], false), an2cn(&s[j1 + 1..j2], false)) {
                    out.push_str(&den);
                    out.push_str("分之");
                    out.push_str(&num);
                    i = j2;
                    continue;
                }
            }
        }
        let ch = s[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

fn replace_percents(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        let mut j = i;
        if b[j] == b'-' {
            j += 1;
        }
        if let Some(j2) = scan_num_opt_dec(b, j) {
            if j2 < b.len() && b[j2] == b'%' {
                if let Some(v) = an2cn(&s[i..j2], false) {
                    out.push_str("百分之");
                    out.push_str(&v);
                    i = j2 + 1;
                    continue;
                }
            }
        }
        let ch = s[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

fn replace_celsius(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        if b[i].is_ascii_digit() {
            let mut j = i;
            while j < b.len() && b[j].is_ascii_digit() {
                j += 1;
            }
            if s[j..].starts_with("℃") {
                if let Some(v) = an2cn(&s[i..j], false) {
                    out.push_str(&v);
                    out.push_str("摄氏度");
                    i = j + "℃".len();
                    continue;
                }
            }
        }
        let ch = s[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

fn replace_numbers(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        let mut j = i;
        if b[j] == b'-' {
            j += 1;
        }
        if let Some(j2) = scan_num_opt_dec(b, j) {
            if let Some(v) = an2cn(&s[i..j2], false) {
                out.push_str(&v);
            } else {
                out.push_str(&s[i..j2]);
            }
            i = j2;
            continue;
        }
        let ch = s[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

/// Exact port of `scripts/paradee_zh.py::normalize_text(text, lang)` (strictly gated on `zh`).
pub fn normalize_text(text: &str, lang: &str) -> String {
    let lk = lang.to_ascii_lowercase();
    if !(lk.starts_with("zh") || lk == "z" || lk == "cmn") {
        return text.to_string();
    }
    let mut s = normalize_iso_dates(text);
    s = normalize_versions(&s);
    s = normalize_structural_tokens(&s);
    s = normalize_alnum_hyphens(&s);
    s = normalize_currency(&s);
    s = normalize_thousands(&s);
    s = normalize_symbols(&s);
    s = normalize_phones(&s);
    s = normalize_long_digits(&s);
    s = normalize_clock(&s);
    s = normalize_pct_range(&s);
    s = normalize_digit_range(&s);
    s = normalize_negative(&s);
    s
}

/// Context-sensitive lexical FST for technical/mathematical symbols (Issue #9A).
/// Exact mirror of `scripts/paradee_zh.py::_normalize_structural_tokens`.
fn normalize_structural_tokens(s: &str) -> String {
    // 1. Compound identifier/filename/domain dot: [A-Za-z0-9_].[A-Za-z]
    //    (guards dotted single-letter abbreviations like e.g. / i.e. / U.S.)
    let step1 = if s.contains('.') {
        let b = s.as_bytes();
        let n = b.len();
        let mut out = String::with_capacity(s.len() + 8);
        let mut i = 0;
        while i < n {
            if b[i] == b'.'
                && i > 0
                && i + 1 < n
                && (b[i - 1].is_ascii_alphanumeric() || b[i - 1] == b'_')
                && b[i + 1].is_ascii_alphabetic()
            {
                let mut l_run = 0usize;
                let mut j = i;
                while j > 0 && b[j - 1].is_ascii_alphabetic() {
                    l_run += 1;
                    j -= 1;
                }
                let l_bounded = j == 0 || !(b[j - 1].is_ascii_alphanumeric() || b[j - 1] == b'_');
                let mut r_run = 0usize;
                let mut k = i + 1;
                while k < n && b[k].is_ascii_alphabetic() {
                    r_run += 1;
                    k += 1;
                }
                let r_followed_by_dot = k < n && b[k] == b'.';
                if !(l_bounded && l_run == 1 && r_run == 1 && r_followed_by_dot) {
                    out.push_str(" 点 ");
                    i += 1;
                    continue;
                }
            }
            let ch = s[i..].chars().next().unwrap();
            out.push(ch);
            i += ch.len_utf8();
        }
        out
    } else {
        s.to_string()
    };

    // 2. Multi-char relational operators (!=, >=, <=)
    let step2 = if step1.contains("!=") || step1.contains(">=") || step1.contains("<=") {
        step1
            .replace("!=", "不等于")
            .replace(">=", "大于等于")
            .replace("<=", "小于等于")
    } else {
        step1
    };

    // 3. Single '=' equality (not '==' or '===') + '<' / '>' numeric/expression comparisons + '+'
    let chars: Vec<char> = step2.chars().collect();
    let n = chars.len();
    let mut out = String::with_capacity(step2.len() + 8);
    let mut i = 0;
    while i < n {
        let ch = chars[i];
        if ch == '=' {
            let prev_op = i > 0 && matches!(chars[i - 1], '=' | '!' | '<' | '>');
            let next_eq = i + 1 < n && chars[i + 1] == '=';
            if !prev_op && !next_eq {
                out.push_str("等于");
                i += 1;
                continue;
            }
        } else if ch == '<' || ch == '>' {
            let mut q = i + 1;
            while q < n && is_py_space(chars[q]) {
                q += 1;
            }
            let next_is_num = q < n
                && (chars[q].is_ascii_digit()
                    || (chars[q] == '-' && q + 1 < n && chars[q + 1].is_ascii_digit()));
            let prev_space = i > 0 && is_py_space(chars[i - 1]);
            let next_space_expr = q > i + 1
                && q < n
                && (chars[q].is_ascii_alphanumeric()
                    || ('\u{4e00}'..='\u{9fff}').contains(&chars[q]));
            if next_is_num || (prev_space && next_space_expr) {
                out.push_str(if ch == '<' { "小于" } else { "大于" });
                i += 1;
                continue;
            }
        } else if ch == '+' {
            out.push('加');
            i += 1;
            continue;
        }
        out.push(ch);
        i += 1;
    }
    out
}

/// Rewrite 3+ part version tokens like `v3.0.0` / `V1.2.1` / `v3.1.0.bin` -> `v 3点0点0`.
fn normalize_versions(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        let prev_alnum = i > 0 && b[i - 1].is_ascii_alphanumeric();
        if !prev_alnum && (b[i] == b'v' || b[i] == b'V') && i + 1 < b.len() && b[i + 1].is_ascii_digit() {
            let mut cur = i + 1;
            let mut parts: Vec<&str> = Vec::new();
            let mut ok = true;
            loop {
                let st = cur;
                while cur < b.len() && b[cur].is_ascii_digit() {
                    cur += 1;
                }
                if cur == st {
                    ok = false;
                    break;
                }
                parts.push(&s[st..cur]);
                if cur < b.len() && b[cur] == b'.' && cur + 1 < b.len() && b[cur + 1].is_ascii_digit() {
                    cur += 1;
                } else {
                    break;
                }
            }
            let next_bad = cur < b.len()
                && (b[cur].is_ascii_digit()
                    || (b[cur] == b'.' && cur + 1 < b.len() && b[cur + 1].is_ascii_digit()));
            if ok && parts.len() >= 3 && !next_bad {
                out.push(b[i] as char);
                out.push(' ');
                out.push_str(&parts.join("点"));
                i = cur;
                continue;
            }
        }
        let ch = s[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

/// Rewrite alphanumeric identifier hyphens like `Public-400` -> `Public 400`, `Kokoro-82M` -> `Kokoro 82M`,
/// `Qwen3-0.6B` -> `Qwen3 0.6B` so downstream `split_en_runs` + `cn2an` never reads `-400` as `负四百`.
fn normalize_alnum_hyphens(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        let ch = s[i..].chars().next().unwrap();
        if is_dash(ch) {
            let next_i = i + ch.len_utf8();
            let next_is_digit = next_i < b.len() && b[next_i].is_ascii_digit();
            if next_is_digit && i > 0 && b[i - 1].is_ascii_alphanumeric() {
                // Walk back over contiguous ASCII alphanumeric token and check it starts with a letter.
                let mut start = i;
                while start > 0 && b[start - 1].is_ascii_alphanumeric() {
                    start -= 1;
                }
                if b[start].is_ascii_alphabetic() {
                    out.push(' ');
                    i = next_i;
                    continue;
                }
            }
        }
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

fn is_dash(c: char) -> bool {
    matches!(c, '-' | '–' | '—')
}

fn normalize_iso_dates(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        let prev_is_digit = i > 0 && b[i - 1].is_ascii_digit();
        if !prev_is_digit && i + 4 < b.len() && b[i..i + 4].iter().all(|c| c.is_ascii_digit()) {
            let mut cur = i + 4;
            if let Some(sep1) = s[cur..].chars().next() {
                if is_dash(sep1) || sep1 == '/' {
                    cur += sep1.len_utf8();
                    let m_start = cur;
                    while cur < b.len() && cur - m_start < 2 && b[cur].is_ascii_digit() {
                        cur += 1;
                    }
                    if cur > m_start {
                        let m_end = cur;
                        if let Some(sep2) = s[cur..].chars().next() {
                            if is_dash(sep2) || sep2 == '/' {
                                cur += sep2.len_utf8();
                                let d_start = cur;
                                while cur < b.len() && cur - d_start < 2 && b[cur].is_ascii_digit() {
                                    cur += 1;
                                }
                                let next_is_digit = cur < b.len() && b[cur].is_ascii_digit();
                                if cur > d_start && !next_is_digit {
                                    let d_end = cur;
                                    while cur < b.len() && (b[cur] == b' ' || b[cur] == b'\t') {
                                        cur += 1;
                                    }
                                    let yr = &s[i..i + 4];
                                    let mo: u32 = s[m_start..m_end].parse().unwrap();
                                    let dy: u32 = s[d_start..d_end].parse().unwrap();
                                    out.push_str(&format!("{yr}年{mo}月{dy}日"));
                                    i = cur;
                                    continue;
                                }
                            }
                        }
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

fn scan_formatted_num(b: &[u8], i: usize) -> Option<usize> {
    // \d{1,3}(?:,\d{3})+(?:\.\d+)? | \d+(?:\.\d+)?
    let mut j = i;
    while j < b.len() && b[j].is_ascii_digit() {
        j += 1;
    }
    if j == i {
        return None;
    }
    if j - i <= 3 && j + 4 <= b.len() && b[j] == b',' {
        let mut k = j;
        while k + 4 <= b.len() && b[k] == b',' && b[k + 1..k + 4].iter().all(|c| c.is_ascii_digit()) {
            k += 4;
        }
        if k > j {
            j = k;
        }
    }
    if j + 1 < b.len() && b[j] == b'.' && b[j + 1].is_ascii_digit() {
        j += 1;
        while j < b.len() && b[j].is_ascii_digit() {
            j += 1;
        }
    }
    Some(j)
}

fn normalize_currency(s: &str) -> String {
    const CURS: [(&str, &str); 7] = [
        ("HK$", "港元"),
        ("US$", "美元"),
        ("¥", "元"),
        ("￥", "元"),
        ("$", "美元"),
        ("€", "欧元"),
        ("£", "英镑"),
    ];
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < s.len() {
        let mut hit = false;
        for &(sym, unit) in &CURS {
            if s[i..].starts_with(sym) {
                let mut cur = i + sym.len();
                while cur < s.len() {
                    let ch = s[cur..].chars().next().unwrap();
                    if is_py_space(ch) {
                        cur += ch.len_utf8();
                    } else {
                        break;
                    }
                }
                if let Some(end) = scan_formatted_num(s.as_bytes(), cur) {
                    out.push_str(&s[cur..end].replace(',', ""));
                    out.push_str(unit);
                    i = end;
                    hit = true;
                    break;
                }
            }
        }
        if !hit {
            let ch = s[i..].chars().next().unwrap();
            out.push(ch);
            i += ch.len_utf8();
        }
    }
    out
}

fn normalize_thousands(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        if b[i] == b','
            && i > 0
            && b[i - 1].is_ascii_digit()
            && i + 3 < b.len()
            && b[i + 1..i + 4].iter().all(|c| c.is_ascii_digit())
            && !(i + 4 < b.len() && b[i + 4].is_ascii_digit())
        {
            i += 1;
            continue;
        }
        let ch = s[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

fn normalize_symbols(s: &str) -> String {
    let chars: Vec<char> = s.chars().collect();
    let n = chars.len();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < n {
        let ch = chars[i];
        if ch == '×' {
            // Multiplier suffix: `39.5× 实时` / `4×` -> `倍`; binary multiplication `2.4×1.2` -> `乘以`.
            let mut p = i;
            let mut had_space_before = false;
            while p > 0 && is_py_space(chars[p - 1]) {
                p -= 1;
                had_space_before = true;
            }
            let prev_is_num_or_pct = p > 0 && (chars[p - 1].is_ascii_digit() || chars[p - 1] == '%');
            let mut q = i + 1;
            while q < n && is_py_space(chars[q]) {
                q += 1;
            }
            let next_is_digit = q < n && chars[q].is_ascii_digit();
            if prev_is_num_or_pct && !next_is_digit {
                if had_space_before {
                    while out.ends_with(|c: char| is_py_space(c)) {
                        out.pop();
                    }
                }
                out.push('倍');
                i += 1;
                continue;
            }
            out.push_str("乘以");
            i += 1;
            continue;
        }
        match ch {
            '℃' => out.push_str("摄氏度"),
            '℉' => out.push_str("华氏度"),
            '‰' => out.push_str("千分之"),
            '°' => out.push('度'),
            '÷' => out.push_str("除以"),
            '≈' => out.push('约'),
            '≤' => out.push_str("小于等于"),
            '≥' => out.push_str("大于等于"),
            '≠' => out.push_str("不等于"),
            '±' => out.push_str("正负"),
            '→' | '～' | '~' => out.push('到'),
            _ => out.push(ch),
        }
        i += 1;
    }
    out
}

fn digit_by_digit(s: &str) -> String {
    let mut out = String::new();
    for b in s.bytes() {
        if b.is_ascii_digit() {
            out.push_str(NUMBER_LOW[(b - b'0') as usize]);
        }
    }
    out
}

fn normalize_phones(s: &str) -> String {
    // (?<![\d.])0?\d{2,4}(?:-\d{3,5}){1,3}(?![\d.])
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        let prev_bad = i > 0 && (b[i - 1].is_ascii_digit() || b[i - 1] == b'.');
        if !prev_bad && b[i].is_ascii_digit() {
            let mut cur = i;
            if b[cur] == b'0' && cur + 1 < b.len() && b[cur + 1].is_ascii_digit() {
                // optional leading 0, up to 5 digits total (0 + 4)
                let mut g0 = cur;
                while g0 < b.len() && b[g0].is_ascii_digit() {
                    g0 += 1;
                }
                let len0 = g0 - i;
                if (2..=5).contains(&len0) {
                    cur = g0;
                }
            } else {
                let mut g0 = cur;
                while g0 < b.len() && b[g0].is_ascii_digit() {
                    g0 += 1;
                }
                if (2..=4).contains(&(g0 - i)) {
                    cur = g0;
                }
            }
            if cur > i {
                let mut groups = 0usize;
                let mut end = cur;
                while groups < 3 && end < b.len() && b[end] == b'-' {
                    let g_start = end + 1;
                    let mut g_end = g_start;
                    while g_end < b.len() && b[g_end].is_ascii_digit() {
                        g_end += 1;
                    }
                    if (3..=5).contains(&(g_end - g_start)) {
                        end = g_end;
                        groups += 1;
                    } else {
                        break;
                    }
                }
                let next_bad = end < b.len() && (b[end].is_ascii_digit() || b[end] == b'.');
                if groups >= 1 && !next_bad {
                    out.push_str(&digit_by_digit(&s[i..end]));
                    i = end;
                    continue;
                }
            }
        }
        let ch = s[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

fn normalize_long_digits(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        let prev_bad = i > 0 && (b[i - 1].is_ascii_digit() || b[i - 1] == b'.');
        if !prev_bad && b[i].is_ascii_digit() {
            let mut j = i;
            while j < b.len() && b[j].is_ascii_digit() {
                j += 1;
            }
            let next_bad = j < b.len() && b[j] == b'.';
            if j - i >= 10 && !next_bad {
                out.push_str(&digit_by_digit(&s[i..j]));
                i = j;
                continue;
            }
        }
        let ch = s[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

fn normalize_clock(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        let prev_digit = i > 0 && b[i - 1].is_ascii_digit();
        if !prev_digit && b[i].is_ascii_digit() {
            let mut h_end = i;
            while h_end < b.len() && h_end - i < 2 && b[h_end].is_ascii_digit() {
                h_end += 1;
            }
            if h_end + 3 <= b.len()
                && b[h_end] == b':'
                && b[h_end + 1].is_ascii_digit()
                && b[h_end + 2].is_ascii_digit()
                && !(h_end + 3 < b.len() && (b[h_end + 3].is_ascii_digit() || b[h_end + 3] == b':'))
            {
                let h = &s[i..h_end];
                let m = &s[h_end + 1..h_end + 3];
                if m == "00" {
                    out.push_str(&format!("{h}点整"));
                } else {
                    out.push_str(&format!("{h}点{m}分"));
                }
                i = h_end + 3;
                continue;
            }
        }
        let ch = s[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

fn normalize_pct_range(s: &str) -> String {
    // (?<=%)\s*[-–—]\s*(?=\d+(?:\.\d+)?\s*%)
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        if i > 0 && b[i - 1] == b'%' {
            let mut cur = i;
            while cur < s.len() && is_py_space(s[cur..].chars().next().unwrap()) {
                cur += s[cur..].chars().next().unwrap().len_utf8();
            }
            if let Some(dch) = s[cur..].chars().next() {
                if is_dash(dch) {
                    cur += dch.len_utf8();
                    while cur < s.len() && is_py_space(s[cur..].chars().next().unwrap()) {
                        cur += s[cur..].chars().next().unwrap().len_utf8();
                    }
                    if let Some(ne) = scan_num_opt_dec(b, cur) {
                        let mut pe = ne;
                        while pe < s.len() && is_py_space(s[pe..].chars().next().unwrap()) {
                            pe += s[pe..].chars().next().unwrap().len_utf8();
                        }
                        if pe < b.len() && b[pe] == b'%' {
                            out.push('到');
                            i = cur;
                            continue;
                        }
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

fn normalize_digit_range(s: &str) -> String {
    // (?<=\d)\s*[-–—]\s*(?=\d)
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        if i > 0 && b[i - 1].is_ascii_digit() {
            let mut cur = i;
            while cur < s.len() && is_py_space(s[cur..].chars().next().unwrap()) {
                cur += s[cur..].chars().next().unwrap().len_utf8();
            }
            if let Some(dch) = s[cur..].chars().next() {
                if is_dash(dch) {
                    cur += dch.len_utf8();
                    while cur < s.len() && is_py_space(s[cur..].chars().next().unwrap()) {
                        cur += s[cur..].chars().next().unwrap().len_utf8();
                    }
                    if cur < b.len() && b[cur].is_ascii_digit() {
                        // Model-scale separator like `Llama-3.1-8B` / `Qwen-2.5-7B`: space, not `到`
                        let mut ne = cur;
                        while ne < b.len() && (b[ne].is_ascii_digit() || b[ne] == b'.') {
                            ne += 1;
                        }
                        let is_model_scale = ne < b.len()
                            && matches!(b[ne], b'B' | b'M' | b'K' | b'T')
                            && !(ne + 1 < b.len() && b[ne + 1].is_ascii_alphabetic());
                        out.push(if is_model_scale { ' ' } else { '到' });
                        i = cur;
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

fn normalize_negative(s: &str) -> String {
    // (?<![\d.\w])-(?=\d)
    let mut out = String::with_capacity(s.len());
    let chars: Vec<char> = s.chars().collect();
    for i in 0..chars.len() {
        if chars[i] == '-' && i + 1 < chars.len() && chars[i + 1].is_ascii_digit() {
            let prev_bad = if i > 0 {
                let p = chars[i - 1];
                p.is_ascii_digit() || p == '.' || p == '_' || p.is_alphanumeric()
            } else {
                false
            };
            if !prev_bad {
                out.push('负');
                continue;
            }
        }
        out.push(chars[i]);
    }
    out
}

pub fn map_punctuation(text: &str) -> String {
    let mut out = String::with_capacity(text.len() + 16);
    for ch in text.chars() {
        match ch {
            '、' | '，' => out.push_str(", "),
            '。' | '．' => out.push_str(". "),
            '！' => out.push_str("! "),
            '：' => out.push_str(": "),
            '；' => out.push_str("; "),
            '？' => out.push_str("? "),
            '«' | '《' | '「' | '【' => out.push_str(" “"),
            '»' | '》' | '」' | '】' => out.push_str("” "),
            '（' => out.push_str(" ("),
            '）' => out.push_str(") "),
            _ => out.push(ch),
        }
    }
    py_strip(&out).to_string()
}

/// Exact port of `scripts/paradee_zh.py::split_sentences`.
pub fn split_sentences(text: &str) -> Vec<String> {
    let chars: Vec<char> = text.chars().collect();
    let n = chars.len();
    let mut out = Vec::new();
    let mut buf = String::new();
    for i in 0..n {
        let c = chars[i];
        let cut = if c == '.' {
            i + 1 >= n || !chars[i + 1].is_alphanumeric()
        } else {
            matches!(c, '。' | '！' | '？' | '；' | ';' | '!' | '?' | '…' | '\n')
        };
        buf.push(c);
        if cut {
            let seg = buf.trim();
            if !seg.is_empty() {
                out.push(seg.to_string());
            }
            buf.clear();
        }
    }
    let seg = buf.trim();
    if !seg.is_empty() {
        out.push(seg.to_string());
    }
    out
}

/// Cut a phoneme string into `<= MAX_PHONEMES` pieces on word/syllable boundaries (AGENTS.md #3).
pub fn split_phonemes(ps: &str) -> Vec<String> {
    let mut cur: Vec<char> = ps.chars().collect();
    let mut out = Vec::new();
    while cur.len() > MAX_PHONEMES {
        let mut cut = cur[..MAX_PHONEMES].iter().rposition(|&c| c == ' ').unwrap_or(0);
        if cut < MAX_PHONEMES / 3 {
            cut = cur[..MAX_PHONEMES].iter().rposition(|&c| c == '/').unwrap_or(0);
        }
        if cut < MAX_PHONEMES / 3 {
            cut = MAX_PHONEMES;
        }
        out.push(cur[..cut].iter().collect());
        let mut start = cut;
        while start < cur.len() && (cur[start] == ' ' || cur[start] == '/') {
            start += 1;
        }
        cur = cur[start..].to_vec();
    }
    if !cur.is_empty() {
        out.push(cur.into_iter().collect());
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn normalize_alnum_hyphens_and_negatives() {
        assert_eq!(normalize_text("Public-400 实测", "zh"), "Public 400 实测");
        assert_eq!(normalize_text("超越 Kokoro-82M", "zh"), "超越 Kokoro 82M");
        assert_eq!(normalize_text("Qwen3-0.6B 与 GPT-4", "zh"), "Qwen3 0.6B 与 GPT 4");
        assert_eq!(normalize_text("对比 Llama-3.1-8B 与 Qwen-2.5-7B", "zh"), "对比 Llama 3.1 8B 与 Qwen 2.5 7B");
        // True negatives, ISO dates, and ranges must stay intact
        assert_eq!(normalize_text("气温从 -5℃ 回升到 12℃", "zh"), "气温从 负5摄氏度 回升到 12摄氏度");
        assert_eq!(normalize_text("2026-08-14 发布", "zh"), "2026年8月14日发布");
        assert_eq!(normalize_text("需要 3-5 天", "zh"), "需要 3到5 天");
        assert_eq!(normalize_text("Public-400 -5", "en"), "Public-400 -5");
    }

    #[test]
    fn normalize_multiplier_vs_multiply_and_versions() {
        assert_eq!(normalize_text("单核 39.5× 实时", "zh"), "单核 39.5倍 实时");
        assert_eq!(normalize_text("提速 4×，更快", "zh"), "提速 4倍，更快");
        assert_eq!(normalize_text("尺寸 2.4×1.2×0.9 米", "zh"), "尺寸 2.4乘以1.2乘以0.9 米");
        assert_eq!(normalize_text("ShuoTTS v3.0.0 发布", "zh"), "ShuoTTS v 3点0点0 发布");
    }

    #[test]
    fn normalize_v32_structural_fst() {
        assert_eq!(
            normalize_text("shuotts_wasm.wasm 998 KB + shuotts_v3.1", "zh"),
            "shuotts_wasm 点 wasm 998 KB 加 shuotts_v3.1"
        );
        assert_eq!(
            normalize_text("shuotts_v3.1.bin 29.94 MiB", "zh"),
            "shuotts_v3.1 点 bin 29.94 MiB"
        );
        assert_eq!(normalize_text("v3.1.0.bin 已发布", "zh"), "v 3点1点0 点 bin 已发布");
        assert_eq!(
            normalize_text("访问 api.github.com 与 demo/index.html", "zh"),
            "访问 api 点 github 点 com 与 demo/index 点 html"
        );
        assert_eq!(
            normalize_text("a + b = c，3 + 5 = 8", "zh"),
            "a 加 b 等于 c，3 加 5 等于 8"
        );
        assert_eq!(
            normalize_text("v3.2+ 提速，延迟 < 1 ms，准确率 >= 99%", "zh"),
            "v3.2加 提速，延迟 小于 1 ms，准确率 大于等于 99%"
        );
        assert_eq!(normalize_text("C++ 与 CAM++", "zh"), "C加加 与 CAM加加");
        // Guards
        assert_eq!(normalize_text("例如 e.g. 和 U.S. 保持原样", "zh"), "例如 e.g. 和 U.S. 保持原样");
        assert_eq!(normalize_text("停顿标签 <pause:300ms> 不被破坏", "zh"), "停顿标签 <pause:300ms> 不被破坏");
        assert_eq!(normalize_text("分割线 === 不读等于", "zh"), "分割线 === 不读等于");
        assert_eq!(normalize_text("shuotts_wasm.wasm + v3.1", "en"), "shuotts_wasm.wasm + v3.1");
    }
}
