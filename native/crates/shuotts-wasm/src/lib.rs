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
    let sents = split_sentences(&cleaned);

    STATE.with(|st| {
        let mut s = st.borrow_mut();
        let Some(ref engine) = s.engine else {
            s.last_error = b"model not initialized".to_vec();
            return -1;
        };
        let mut pieces: Vec<(Vec<f32>, bool)> = Vec::new();
        let mut all_ps = Vec::new();
        for sent in &sents {
            if sent.trim().is_empty() {
                continue;
            }
            match engine.synth_sentence(sent, voice, spd, None, None, None) {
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
