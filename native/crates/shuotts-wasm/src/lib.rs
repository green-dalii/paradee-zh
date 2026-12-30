//! Zero-dependency WebAssembly (`wasm32-unknown-unknown`) entry point for ShuoTTS v3.0.0 (`P8M2`).
//!
//! Exports a minimal C-ABI surface callable directly from vanilla browser JS via
//! `WebAssembly.instantiate()` (no `wasm-bindgen`, no bundler, no npm required):
//!   - `wasm_alloc(len)` / `wasm_dealloc(ptr, len)`
//!   - `shuotts_init(model_ptr, model_len) -> i32` (0 = ok, -1 = error)
//!   - `shuotts_synth_pcm(text_ptr, text_len, voice_ptr, voice_len, speed) -> i32` (samples or -1)
//!   - `shuotts_pcm_ptr()` / `shuotts_pcm_len()`
//!   - `shuotts_phonemes_ptr()` / `shuotts_phonemes_len()`
//!   - `shuotts_last_error_ptr()` / `shuotts_last_error_len()`
//!   - `shuotts_sample_rate() -> i32`

use paradee_dsp::{join_pieces_with_shifts, SR};
use paradee_g2p::tolerant::strip_links;
use paradee_g2p::zh_tn::split_sentences;
use paradee_infer::ParadeeV25Engine;
use std::cell::RefCell;

struct WasmState {
    engine: Option<ParadeeV25Engine>,
    pcm: Vec<f32>,
    phonemes: Vec<u8>,
    last_error: Vec<u8>,
}

impl WasmState {
    const fn new() -> Self {
        Self {
            engine: None,
            pcm: Vec::new(),
            phonemes: Vec::new(),
            last_error: Vec::new(),
        }
    }
}

thread_local! {
    static STATE: RefCell<WasmState> = const { RefCell::new(WasmState::new()) };
}

fn set_error(msg: impl Into<String>) {
    let s: String = msg.into();
    STATE.with(|st| {
        st.borrow_mut().last_error = s.into_bytes();
    });
}

/// Split an unusually long single sentence (e.g., long comma-only or unpunctuated paragraph)
/// into clause-sized pieces so every call stays safely inside the model's training length window.
fn split_long_clause(sent: &str) -> Vec<String> {
    const MAX_WEIGHT: usize = 180; // ~60 CJK chars (weight 3) or ~180 ASCII chars (weight 1)
    let chars: Vec<char> = sent.chars().collect();
    let weight = |c: char| -> usize {
        if ('\u{3400}'..='\u{9FFF}').contains(&c) || ('\u{F900}'..='\u{FAFF}').contains(&c) {
            3
        } else {
            1
        }
    };
    let total_w: usize = chars.iter().map(|&c| weight(c)).sum();
    if total_w <= MAX_WEIGHT + 45 {
        return vec![sent.to_string()];
    }

    let mut out = Vec::new();
    let mut start = 0usize;
    let n = chars.len();
    while start < n {
        let mut w = 0usize;
        let mut end = start;
        let mut last_soft: Option<usize> = None;
        let mut last_space: Option<usize> = None;
        while end < n && w < MAX_WEIGHT {
            let c = chars[end];
            w += weight(c);
            if matches!(c, '，' | ',' | '、' | '：' | ':' | '—' | '–') {
                last_soft = Some(end + 1);
            } else if c.is_whitespace() {
                last_space = Some(end + 1);
            }
            end += 1;
        }
        let cut = if end >= n {
            n
        } else if let Some(p) = last_soft.filter(|&p| p > start + 8) {
            p
        } else if let Some(p) = last_space.filter(|&p| p > start + 8) {
            p
        } else {
            end
        };
        let piece: String = chars[start..cut].iter().collect();
        let trimmed = piece.trim();
        if !trimmed.is_empty() {
            out.push(trimmed.to_string());
        }
        start = cut;
        while start < n && chars[start].is_whitespace() {
            start += 1;
        }
    }
    out
}

#[no_mangle]
pub extern "C" fn shuotts_sample_rate() -> i32 {
    SR as i32
}

#[no_mangle]
pub extern "C" fn wasm_alloc(len: usize) -> *mut u8 {
    let mut buf = Vec::<u8>::with_capacity(len);
    let ptr = buf.as_mut_ptr();
    std::mem::forget(buf);
    ptr
}

#[no_mangle]
pub unsafe extern "C" fn wasm_dealloc(ptr: *mut u8, len: usize) {
    if !ptr.is_null() && len > 0 {
        let _ = Vec::from_raw_parts(ptr, 0, len);
    }
}

#[no_mangle]
pub unsafe extern "C" fn shuotts_init(model_ptr: *const u8, model_len: usize) -> i32 {
    if model_ptr.is_null() || model_len == 0 {
        set_error("empty model buffer");
        return -1;
    }
    let bytes = std::slice::from_raw_parts(model_ptr, model_len).to_vec();
    match ParadeeV25Engine::from_bytes(bytes) {
        Ok(engine) => {
            STATE.with(|st| {
                let mut s = st.borrow_mut();
                s.engine = Some(engine);
                s.last_error.clear();
            });
            0
        }
        Err(e) => {
            set_error(e);
            -1
        }
    }
}

#[no_mangle]
pub unsafe extern "C" fn shuotts_synth_pcm(
    text_ptr: *const u8,
    text_len: usize,
    voice_ptr: *const u8,
    voice_len: usize,
    speed: f32,
) -> i32 {
    if text_ptr.is_null() || text_len == 0 {
        set_error("empty text");
        return -1;
    }
    let text = match std::str::from_utf8(std::slice::from_raw_parts(text_ptr, text_len)) {
        Ok(s) => s,
        Err(e) => {
            set_error(format!("invalid UTF-8 text: {e}"));
            return -1;
        }
    };
    let voice = if voice_ptr.is_null() || voice_len == 0 {
        "zh"
    } else {
        match std::str::from_utf8(std::slice::from_raw_parts(voice_ptr, voice_len)) {
            Ok(s) => s,
            Err(_) => "zh",
        }
    };
    let spd = if speed.is_finite() && speed > 0.25 && speed < 3.0 {
        speed
    } else {
        1.0
    };

    let mut dropped = Vec::new();
    let cleaned = strip_links(text, &mut dropped);
    let mut clauses = Vec::new();
    for sent in split_sentences(&cleaned) {
        if !sent.trim().is_empty() {
            clauses.extend(split_long_clause(&sent));
        }
    }

    STATE.with(|st| {
        let mut s = st.borrow_mut();
        let Some(ref engine) = s.engine else {
            s.last_error = b"model not initialized".to_vec();
            return -1;
        };
        let mut pieces: Vec<(Vec<f32>, bool)> = Vec::new();
        let mut all_ps = Vec::new();
        for clause in &clauses {
            if clause.trim().is_empty() {
                continue;
            }
            match engine.synth_sentence(clause, voice, spd, None, None, None) {
                Ok((piece, ps)) => {
                    if !ps.is_empty() && !piece.waveform.is_empty() {
                        all_ps.push(ps);
                        pieces.push((piece.waveform, true));
                    }
                }
                Err(e) => {
                    s.last_error = e.into_bytes();
                    return -1;
                }
            }
        }
        let (wav, _) = join_pieces_with_shifts(&pieces);
        let n = wav.len();
        s.pcm = wav;
        s.phonemes = all_ps.join(" ").into_bytes();
        s.last_error.clear();
        n as i32
    })
}

#[no_mangle]
pub extern "C" fn shuotts_pcm_ptr() -> *const f32 {
    STATE.with(|st| st.borrow().pcm.as_ptr())
}

#[no_mangle]
pub extern "C" fn shuotts_pcm_len() -> usize {
    STATE.with(|st| st.borrow().pcm.len())
}

#[no_mangle]
pub extern "C" fn shuotts_phonemes_ptr() -> *const u8 {
    STATE.with(|st| st.borrow().phonemes.as_ptr())
}

#[no_mangle]
pub extern "C" fn shuotts_phonemes_len() -> usize {
    STATE.with(|st| st.borrow().phonemes.len())
}

#[no_mangle]
pub extern "C" fn shuotts_last_error_ptr() -> *const u8 {
    STATE.with(|st| st.borrow().last_error.as_ptr())
}

#[no_mangle]
pub extern "C" fn shuotts_last_error_len() -> usize {
    STATE.with(|st| st.borrow().last_error.len())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn split_long_clause_keeps_normal_sentences_and_cuts_runons() {
        let short = "你得做个称职的母亲，帮我 check 一下 latency！";
        assert_eq!(split_long_clause(short), vec![short.to_string()]);

        let long_zh = "这是一段非常长的中文文本，用来测试没有句号只有逗号的超长段落，看看我们的分句逻辑能不能在逗号处平滑切开，既不截断也不超过模型单次处理的舒适长度，同时保持自然停顿和完整发音，确保长文合成稳如磐石，不会因为单句过长导致内存暴涨或失真";
        let parts = split_long_clause(long_zh);
        assert!(parts.len() >= 2, "expected long clause split, got {:?}", parts);
        let rejoined: String = parts.concat();
        assert_eq!(rejoined, long_zh);
    }
}
