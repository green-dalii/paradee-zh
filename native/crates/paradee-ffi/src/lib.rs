//! Stable C ABI (`libparadee_ffi.{dylib,so,dll,a}`) for Paradee-8M v2.0 bilingual TTS.

use paradee_dsp::{join_pieces_with_shifts, write_wav_pcm16, SR};
use paradee_g2p::tolerant::{strip_links, DroppedItem};
use paradee_g2p::zh_tn::{split_phonemes, split_sentences};
use paradee_g2p::{BilingualG2p, G2pOpts};
use paradee_infer::{compute_timestamps, is_p8m2_file, ParadeeEngine, ParadeeV25Engine};
use serde::Serialize;
use std::cell::RefCell;
use std::ffi::{c_char, CStr, CString};
use std::path::Path;
use std::ptr;

const FLAG_NO_PRENORM: u32 = 1 << 0;
const FLAG_READING_REV: u32 = 1 << 1;
const FLAG_B1: u32 = 1 << 2;
const FLAG_TOLERANT: u32 = 1 << 3;

thread_local! {
    static LAST_ERROR: RefCell<CString> = RefCell::new(CString::new("").unwrap());
}

fn set_last_error(msg: impl Into<String>) {
    let s = msg.into().replace('\0', " ");
    LAST_ERROR.with(|slot| {
        *slot.borrow_mut() = CString::new(s).unwrap_or_else(|_| CString::new("error").unwrap());
    });
}

fn clear_last_error() {
    LAST_ERROR.with(|slot| {
        *slot.borrow_mut() = CString::new("").unwrap();
    });
}

unsafe fn cstr_to_str<'a>(p: *const c_char, name: &str) -> Result<&'a str, String> {
    if p.is_null() {
        return Err(format!("null pointer for {name}"));
    }
    CStr::from_ptr(p)
        .to_str()
        .map_err(|e| format!("invalid UTF-8 for {name}: {e}"))
}

fn to_c_string_ptr(s: &str) -> *mut c_char {
    CString::new(s.replace('\0', " "))
        .unwrap_or_else(|_| CString::new("").unwrap())
        .into_raw()
}

fn flags_to_opts(flags: u32) -> G2pOpts {
    let b1 = (flags & FLAG_B1) != 0;
    G2pOpts {
        prenorm: (flags & FLAG_NO_PRENORM) == 0,
        reading_rev: b1 || (flags & FLAG_READING_REV) != 0,
        b1,
        tolerant: (flags & FLAG_TOLERANT) != 0,
    }
}

#[derive(Serialize)]
struct TsEntry {
    text: String,
    start: f64,
    end: f64,
}

enum EngineKind {
    V1 {
        engine: ParadeeEngine,
        g2p: BilingualG2p,
    },
    V25(ParadeeV25Engine),
}

pub struct ParadeeHandle {
    kind: EngineKind,
}

impl ParadeeHandle {
    fn synth_internal(
        &self,
        text: &str,
        voice: &str,
        speed: f32,
        opts: G2pOpts,
        want_ts: bool,
    ) -> Result<(Vec<f32>, Vec<TsEntry>, Vec<DroppedItem>), String> {
        let is_zh = BilingualG2p::is_zh_voice(voice);
        let mut all_dropped = Vec::new();
        let cleaned = if opts.tolerant {
            strip_links(text, &mut all_dropped)
        } else {
            text.to_string()
        };
        let sents = split_sentences(&cleaned);
        let mut pieces: Vec<(Vec<f32>, bool)> = Vec::new();
        let mut meta: Vec<(String, Vec<i64>)> = Vec::new();

        match &self.kind {
            EngineKind::V1 { engine, g2p } => {
                for sent in &sents {
                    let (ps, dropped) = g2p.phonemize_with_opts(
                        sent,
                        voice,
                        opts,
                        Some(|c: char| engine.p8m.in_vocab(c)),
                    );
                    all_dropped.extend(dropped);
                    if ps.is_empty() {
                        continue;
                    }
                    let chunks = split_phonemes(&ps);
                    let n_ch = chunks.len();
                    for (ci, ch) in chunks.into_iter().enumerate() {
                        let piece = engine.synth_phonemes(&ch, voice, speed)?;
                        pieces.push((piece.waveform, ci + 1 == n_ch));
                        if want_ts {
                            meta.push((sent.clone(), piece.durations));
                        }
                    }
                }
                let (wav, shifts) = join_pieces_with_shifts(&pieces);
                let mut timestamps = Vec::new();
                if want_ts {
                    for ((sent, durs), shift) in meta.into_iter().zip(shifts.into_iter()) {
                        for wt in compute_timestamps(&sent, &durs, shift, is_zh) {
                            timestamps.push(TsEntry {
                                text: wt.text,
                                start: (wt.start * 1000.0).round() / 1000.0,
                                end: (wt.end * 1000.0).round() / 1000.0,
                            });
                        }
                    }
                }
                Ok((wav, timestamps, all_dropped))
            }
            EngineKind::V25(v25) => {
                let frame_s = v25.frame_seconds();
                for sent in &sents {
                    let (piece, ps) = v25.synth_sentence(sent, voice, speed, None, None, None)?;
                    if ps.is_empty() || piece.waveform.is_empty() {
                        continue;
                    }
                    pieces.push((piece.waveform, true));
                    if want_ts {
                        meta.push((sent.clone(), piece.durations));
                    }
                }
                let (wav, shifts) = join_pieces_with_shifts(&pieces);
                let mut timestamps = Vec::new();
                if want_ts {
                    for ((sent, durs), shift) in meta.into_iter().zip(shifts.into_iter()) {
                        let total_s = (durs.iter().sum::<i64>() as f64) * frame_s;
                        let tokens: Vec<String> = if is_zh {
                            sent.chars().filter(|c| !c.is_whitespace()).map(|c| c.to_string()).collect()
                        } else {
                            sent.split_whitespace().map(|s| s.to_string()).collect()
                        };
                        let n = tokens.len().max(1);
                        let step = total_s / (n as f64);
                        for (i, tok) in tokens.into_iter().enumerate() {
                            timestamps.push(TsEntry {
                                text: tok,
                                start: ((shift + (i as f64) * step) * 1000.0).round() / 1000.0,
                                end: ((shift + ((i + 1) as f64) * step) * 1000.0).round() / 1000.0,
                            });
                        }
                    }
                }
                Ok((wav, timestamps, all_dropped))
            }
        }
    }
}

#[no_mangle]
pub extern "C" fn paradee_sample_rate() -> i32 {
    SR as i32
}

#[no_mangle]
pub unsafe extern "C" fn paradee_open(
    model_path: *const c_char,
    g2p_path: *const c_char,
) -> *mut ParadeeHandle {
    clear_last_error();
    let res = (|| -> Result<ParadeeHandle, String> {
        let mp = cstr_to_str(model_path, "model_path")?;
        if is_p8m2_file(Path::new(mp))? {
            let v25 = ParadeeV25Engine::open(Path::new(mp))?;
            return Ok(ParadeeHandle { kind: EngineKind::V25(v25) });
        }
        let gp = cstr_to_str(g2p_path, "g2p_path")?;
        let engine = ParadeeEngine::open(Path::new(mp))?;
        let g2p = BilingualG2p::open(Path::new(gp))?;
        Ok(ParadeeHandle { kind: EngineKind::V1 { engine, g2p } })
    })();
    match res {
        Ok(h) => Box::into_raw(Box::new(h)),
        Err(e) => {
            set_last_error(e);
            ptr::null_mut()
        }
    }
}

#[no_mangle]
pub unsafe extern "C" fn paradee_close(handle: *mut ParadeeHandle) {
    if !handle.is_null() {
        drop(Box::from_raw(handle));
    }
}

#[no_mangle]
pub unsafe extern "C" fn paradee_voices_json(handle: *const ParadeeHandle) -> *mut c_char {
    clear_last_error();
    if handle.is_null() {
        set_last_error("null handle");
        return ptr::null_mut();
    }
    let h = &*handle;
    let res = match &h.kind {
        EngineKind::V1 { engine, .. } => serde_json::to_string(&engine.p8m.voices),
        EngineKind::V25(v25) => serde_json::to_string(&vec![v25.p8m.header.voice.as_str()]),
    };
    match res {
        Ok(s) => to_c_string_ptr(&s),
        Err(e) => {
            set_last_error(e.to_string());
            ptr::null_mut()
        }
    }
}

#[no_mangle]
pub unsafe extern "C" fn paradee_phonemize(
    handle: *const ParadeeHandle,
    text: *const c_char,
    voice: *const c_char,
    flags: u32,
    out_dropped_json: *mut *mut c_char,
) -> *mut c_char {
    clear_last_error();
    if handle.is_null() {
        set_last_error("null handle");
        return ptr::null_mut();
    }
    let h = &*handle;
    let res = (|| -> Result<(String, Vec<DroppedItem>), String> {
        let txt = cstr_to_str(text, "text")?;
        let v = if voice.is_null() {
            "zh"
        } else {
            cstr_to_str(voice, "voice")?
        };
        let opts = flags_to_opts(flags);
        match &h.kind {
            EngineKind::V1 { engine, g2p } => {
                let (ps, dropped) = g2p.phonemize_with_opts(
                    txt,
                    v,
                    opts,
                    Some(|c: char| engine.p8m.in_vocab(c)),
                );
                if !opts.tolerant {
                    engine.p8m.encode_phonemes(&ps)?;
                }
                Ok((ps, dropped))
            }
            EngineKind::V25(v25) => {
                let (ps, _, _) = v25.phonemize(txt, v)?;
                Ok((ps, Vec::new()))
            }
        }
    })();
    match res {
        Ok((ps, dropped)) => {
            if !out_dropped_json.is_null() {
                let js = serde_json::to_string(&dropped).unwrap_or_else(|_| "[]".to_string());
                *out_dropped_json = to_c_string_ptr(&js);
            }
            to_c_string_ptr(&ps)
        }
        Err(e) => {
            set_last_error(e);
            ptr::null_mut()
        }
    }
}

#[no_mangle]
pub unsafe extern "C" fn paradee_synth_pcm(
    handle: *const ParadeeHandle,
    text: *const c_char,
    voice: *const c_char,
    speed: f32,
    flags: u32,
    out_pcm: *mut *mut f32,
    out_len: *mut usize,
    out_timestamps_json: *mut *mut c_char,
    out_dropped_json: *mut *mut c_char,
) -> i32 {
    clear_last_error();
    if handle.is_null() || out_pcm.is_null() || out_len.is_null() {
        set_last_error("null handle or output pointer");
        return -1;
    }
    let h = &*handle;
    let res = (|| -> Result<(Vec<f32>, Vec<TsEntry>, Vec<DroppedItem>), String> {
        let txt = cstr_to_str(text, "text")?;
        let v = if voice.is_null() {
            "zh"
        } else {
            cstr_to_str(voice, "voice")?
        };
        let spd = if speed > 0.0 { speed } else { 1.0 };
        let opts = flags_to_opts(flags);
        h.synth_internal(txt, v, spd, opts, !out_timestamps_json.is_null())
    })();
    match res {
        Ok((wav, ts, dropped)) => {
            let boxed: Box<[f32]> = wav.into_boxed_slice();
            let len = boxed.len();
            let raw = Box::into_raw(boxed) as *mut f32;
            *out_pcm = raw;
            *out_len = len;
            if !out_timestamps_json.is_null() {
                let js = serde_json::to_string(&ts).unwrap_or_else(|_| "[]".to_string());
                *out_timestamps_json = to_c_string_ptr(&js);
            }
            if !out_dropped_json.is_null() {
                let js = serde_json::to_string(&dropped).unwrap_or_else(|_| "[]".to_string());
                *out_dropped_json = to_c_string_ptr(&js);
            }
            0
        }
        Err(e) => {
            set_last_error(e);
            *out_pcm = ptr::null_mut();
            *out_len = 0;
            -1
        }
    }
}

#[no_mangle]
pub unsafe extern "C" fn paradee_synth_wav(
    handle: *const ParadeeHandle,
    text: *const c_char,
    voice: *const c_char,
    speed: f32,
    flags: u32,
    out_wav: *mut *mut u8,
    out_len: *mut usize,
    out_dropped_json: *mut *mut c_char,
) -> i32 {
    clear_last_error();
    if handle.is_null() || out_wav.is_null() || out_len.is_null() {
        set_last_error("null handle or output pointer");
        return -1;
    }
    let h = &*handle;
    let res = (|| -> Result<(Vec<u8>, Vec<DroppedItem>), String> {
        let txt = cstr_to_str(text, "text")?;
        let v = if voice.is_null() {
            "zh"
        } else {
            cstr_to_str(voice, "voice")?
        };
        let spd = if speed > 0.0 { speed } else { 1.0 };
        let opts = flags_to_opts(flags);
        let (pcm, _, dropped) = h.synth_internal(txt, v, spd, opts, false)?;
        let mut buf = Vec::with_capacity(44 + pcm.len() * 2);
        write_wav_pcm16(&mut buf, &pcm).map_err(|e| format!("encode wav: {e}"))?;
        Ok((buf, dropped))
    })();
    match res {
        Ok((bytes, dropped)) => {
            let boxed: Box<[u8]> = bytes.into_boxed_slice();
            let len = boxed.len();
            let raw = Box::into_raw(boxed) as *mut u8;
            *out_wav = raw;
            *out_len = len;
            if !out_dropped_json.is_null() {
                let js = serde_json::to_string(&dropped).unwrap_or_else(|_| "[]".to_string());
                *out_dropped_json = to_c_string_ptr(&js);
            }
            0
        }
        Err(e) => {
            set_last_error(e);
            *out_wav = ptr::null_mut();
            *out_len = 0;
            -1
        }
    }
}

#[no_mangle]
pub unsafe extern "C" fn paradee_synth_phonemes(
    handle: *const ParadeeHandle,
    phonemes: *const c_char,
    voice: *const c_char,
    speed: f32,
    out_pcm: *mut *mut f32,
    out_len: *mut usize,
) -> i32 {
    clear_last_error();
    if handle.is_null() || out_pcm.is_null() || out_len.is_null() {
        set_last_error("null handle or output pointer");
        return -1;
    }
    let h = &*handle;
    let res = (|| -> Result<Vec<f32>, String> {
        let ps = cstr_to_str(phonemes, "phonemes")?;
        let v = if voice.is_null() {
            "zh"
        } else {
            cstr_to_str(voice, "voice")?
        };
        let spd = if speed > 0.0 { speed } else { 1.0 };
        let chunks = split_phonemes(ps);
        let n_ch = chunks.len();
        let mut pieces = Vec::with_capacity(n_ch);
        for (ci, ch) in chunks.into_iter().enumerate() {
            let wav = match &h.kind {
                EngineKind::V1 { engine, .. } => engine.synth_phonemes(&ch, v, spd)?.waveform,
                EngineKind::V25(v25) => {
                    let mut tids = Vec::with_capacity(ch.chars().count() + 2);
                    tids.push(0);
                    for c in ch.chars() {
                        let id = v25
                            .p8m
                            .vocab
                            .get(&c)
                            .copied()
                            .ok_or_else(|| format!("OOV phoneme {c:?}"))?;
                        tids.push(id);
                    }
                    tids.push(0);
                    let mut cids = vec![1i64; tids.len()];
                    cids[0] = 0;
                    *cids.last_mut().unwrap() = 0;
                    let (w, _, _) = v25.synth_ids_full(
                        &tids,
                        &cids,
                        v25.p8m.header.default_steps,
                        spd,
                        v25.p8m.header.default_temp,
                        20261226,
                        None,
                    )?;
                    w
                }
            };
            pieces.push((wav, ci + 1 == n_ch));
        }
        Ok(join_pieces_with_shifts(&pieces).0)
    })();
    match res {
        Ok(wav) => {
            let boxed: Box<[f32]> = wav.into_boxed_slice();
            let len = boxed.len();
            *out_pcm = Box::into_raw(boxed) as *mut f32;
            *out_len = len;
            0
        }
        Err(e) => {
            set_last_error(e);
            *out_pcm = ptr::null_mut();
            *out_len = 0;
            -1
        }
    }
}

#[no_mangle]
pub unsafe extern "C" fn paradee_free_f32(ptr: *mut f32, len: usize) {
    if !ptr.is_null() {
        drop(Box::from_raw(ptr::slice_from_raw_parts_mut(ptr, len)));
    }
}

#[no_mangle]
pub unsafe extern "C" fn paradee_free_u8(ptr: *mut u8, len: usize) {
    if !ptr.is_null() {
        drop(Box::from_raw(ptr::slice_from_raw_parts_mut(ptr, len)));
    }
}

#[no_mangle]
pub unsafe extern "C" fn paradee_free_str(ptr: *mut c_char) {
    if !ptr.is_null() {
        drop(CString::from_raw(ptr));
    }
}

#[no_mangle]
pub extern "C" fn paradee_last_error() -> *const c_char {
    LAST_ERROR.with(|slot| slot.borrow().as_ptr())
}
