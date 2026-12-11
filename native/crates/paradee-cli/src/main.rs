//! Zero-dependency native bilingual TTS CLI (`paradee-cli`).
//!
//! Modes:
//!   1. Synthesize text -> 24 kHz WAV:
//!      paradee-cli --model paradee_v12.p8m --g2p paradee_g2p.bin --voice zh --text "你好 world" --out out.wav
//!   2. Batch G2P parity check (JSONL input `{"text": "...", "lang": "zh"|"en"}` -> JSONL `{"ps": "..."}`):
//!      paradee-cli --g2p paradee_g2p.bin --phonemize-jsonl in.jsonl --out out.jsonl [--no-prenorm]

use paradee_dsp::{join_pieces, write_wav_pcm16, SR};
use paradee_g2p::zh_tn::{split_phonemes, split_sentences};
use paradee_g2p::BilingualG2p;
use paradee_infer::{BlasBackend, ParadeeEngine};
use serde::{Deserialize, Serialize};
use std::fs::File;
use std::io::{BufRead, BufReader, BufWriter, Write};
use std::path::Path;
use std::time::Instant;

#[derive(Deserialize)]
struct G2pReq {
    text: String,
    #[serde(default = "default_lang")]
    lang: String,
}

fn default_lang() -> String {
    "zh".to_string()
}

#[derive(Serialize)]
struct G2pResp {
    ps: String,
}

fn arg_val(args: &[String], flag: &str) -> Option<String> {
    args.iter()
        .position(|a| a == flag)
        .and_then(|i| args.get(i + 1))
        .cloned()
}

fn main() -> Result<(), String> {
    let args: Vec<String> = std::env::args().collect();
    let g2p_path = arg_val(&args, "--g2p").ok_or("missing --g2p <paradee_g2p.bin>")?;
    let prenorm = !args.iter().any(|a| a == "--no-prenorm");

    let t0 = Instant::now();
    let g2p = BilingualG2p::open(Path::new(&g2p_path))?;
    let g2p_load_ms = t0.elapsed().as_secs_f64() * 1000.0;

    // Mode 2: batch G2P parity check
    if let Some(in_jsonl) = arg_val(&args, "--phonemize-jsonl") {
        let out_jsonl = arg_val(&args, "--out").ok_or("missing --out <out.jsonl>")?;
        let reader = BufReader::new(File::open(&in_jsonl).map_err(|e| format!("open {in_jsonl}: {e}"))?);
        let mut writer = BufWriter::new(File::create(&out_jsonl).map_err(|e| format!("create {out_jsonl}: {e}"))?);
        let t_run = Instant::now();
        let mut count = 0usize;
        for line in reader.lines() {
            let line = line.map_err(|e| format!("read line: {e}"))?;
            if line.trim().is_empty() {
                continue;
            }
            let req: G2pReq = serde_json::from_str(&line).map_err(|e| format!("json line {count}: {e}"))?;
            let ps = g2p.phonemize(&req.text, &req.lang, prenorm);
            serde_json::to_writer(&mut writer, &G2pResp { ps }).map_err(|e| e.to_string())?;
            writer.write_all(b"\n").map_err(|e| e.to_string())?;
            count += 1;
        }
        writer.flush().map_err(|e| e.to_string())?;
        let dt_ms = t_run.elapsed().as_secs_f64() * 1000.0;
        eprintln!(
            "[paradee-cli] g2p load={g2p_load_ms:.2}ms | phonemized {count} sentences in {dt_ms:.1}ms ({:.3} ms/sent)",
            dt_ms / (count.max(1) as f64)
        );
        return Ok(());
    }

    // Mode 1: full text -> WAV synthesis
    let model_path = arg_val(&args, "--model").ok_or("missing --model <paradee_v12.p8m>")?;
    let text = arg_val(&args, "--text").ok_or("missing --text <text>")?;
    let voice = arg_val(&args, "--voice").unwrap_or_else(|| "zh".to_string());
    let speed: f32 = arg_val(&args, "--speed")
        .as_deref()
        .unwrap_or("1.0")
        .parse()
        .map_err(|e| format!("bad --speed: {e}"))?;
    let out_wav = arg_val(&args, "--out").unwrap_or_else(|| "out.wav".to_string());
    let backend_arg = arg_val(&args, "--backend");

    let t_m = Instant::now();
    let engine = match backend_arg.as_deref() {
        Some("matrixmultiply") => ParadeeEngine::open_with_backend(Path::new(&model_path), BlasBackend::MatrixMultiply)?,
        _ => ParadeeEngine::open(Path::new(&model_path))?,
    };
    let model_load_ms = t_m.elapsed().as_secs_f64() * 1000.0;

    let t_syn = Instant::now();
    let sents = split_sentences(&text);
    let mut pieces: Vec<(Vec<f32>, bool)> = Vec::new();
    let mut all_ps = Vec::new();
    for sent in &sents {
        let ps = g2p.phonemize(sent, &voice, prenorm);
        if ps.is_empty() {
            continue;
        }
        let chunks = split_phonemes(&ps);
        let n_ch = chunks.len();
        for (ci, ch) in chunks.into_iter().enumerate() {
            let piece = engine.synth_phonemes(&ch, &voice, speed)?;
            pieces.push((piece.waveform, ci + 1 == n_ch));
            all_ps.push(ch);
        }
    }
    let wav = join_pieces(&pieces);
    let synth_ms = t_syn.elapsed().as_secs_f64() * 1000.0;
    let total_cold_ms = t0.elapsed().as_secs_f64() * 1000.0;

    let f = File::create(&out_wav).map_err(|e| format!("create {out_wav}: {e}"))?;
    write_wav_pcm16(BufWriter::new(f), &wav).map_err(|e| format!("write wav: {e}"))?;

    let dur_s = wav.len() as f64 / SR as f64;
    eprintln!(
        "[paradee-cli] voice={voice} dur={dur_s:.2}s | load(g2p={g2p_load_ms:.2}ms, model={model_load_ms:.2}ms) synth={synth_ms:.1}ms ({:.1}x RT) cold_total={total_cold_ms:.1}ms -> {out_wav}",
        if synth_ms > 0.0 { dur_s * 1000.0 / synth_ms } else { 0.0 }
    );
    Ok(())
}
