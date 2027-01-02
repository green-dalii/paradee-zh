//! Zero-dependency native bilingual TTS CLI (`shuotts` / legacy alias `paradee-cli`).
//!
//! Modes:
//!   1. Synthesize text -> 24 kHz WAV (or raw s16le PCM streaming via `--stream-pcm`):
//!      # ShuoTTS v3.0.0 single-file P8M2 bundle (0 external dictionaries):
//!      shuotts --model shuotts_v3.0.bin --text "你得做个称职的母亲，帮我 check 一下 latency！" --out out.wav
//!      # Legacy v2.0.0 8M P8M1 + PG2P:
//!      shuotts --model paradee_v12.p8m --g2p paradee_g2p.bin --voice zh --text "你好 world" --out out.wav
//!      [--speed 1.0] [--reading-rev] [--b1] [--tolerant] [--timestamps ts.json] [--stream-pcm]
//!      [--backend accelerate|matrixmultiply] [--no-prenorm]
//!   2. Batch G2P parity check (JSONL `{"text", "lang"}` -> JSONL `{"ps", "dropped"?}`):
//!      shuotts --g2p paradee_g2p.bin --phonemize-jsonl in.jsonl --out out.jsonl
//!      [--reading-rev] [--b1] [--tolerant] [--model paradee_v12.p8m] [--no-prenorm]
//!   3. Batch single-process WAV synthesis (JSONL `{"id", "text", "voice", "out", "speed"?}`):
//!      shuotts --model shuotts_v3.0.bin --synth-jsonl in.jsonl
//!      [--reading-rev] [--b1] [--tolerant] [--backend accelerate|matrixmultiply] [--no-prenorm]

pub mod serve;

use paradee_dsp::{
    encode_pcm16_le, join_pieces_with_shifts, write_wav_pcm16, PieceJoiner, SR,
};
use paradee_g2p::tolerant::{strip_links, DroppedItem};
use paradee_g2p::zh_tn::{split_phonemes, split_sentences};
use paradee_g2p::{BilingualG2p, G2pOpts};
use paradee_infer::{
    compute_timestamps, is_p8m2_file, BlasBackend, ParadeeEngine, ParadeeV25Engine, StreamConfig,
};
use serde::{Deserialize, Serialize};
use std::fs::{self, File};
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

fn default_speed() -> f32 {
    1.0
}

#[derive(Deserialize)]
struct SynthReq {
    #[serde(default)]
    id: String,
    text: String,
    #[serde(default = "default_lang")]
    voice: String,
    out: String,
    #[serde(default = "default_speed")]
    speed: f32,
}

#[derive(Serialize)]
struct G2pResp {
    ps: String,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    dropped: Vec<DroppedItem>,
}

#[derive(Serialize)]
struct TsEntry {
    text: String,
    start: f64,
    end: f64,
}

#[derive(Serialize)]
struct BatchRow {
    id: String,
    out: String,
    dur_s: f64,
    synth_ms: f64,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    dropped: Vec<DroppedItem>,
}

fn arg_val(args: &[String], flag: &str) -> Option<String> {
    args.iter()
        .position(|a| a == flag)
        .and_then(|i| args.get(i + 1))
        .cloned()
}

fn has_flag(args: &[String], flag: &str) -> bool {
    args.iter().any(|a| a == flag)
}

fn open_engine(model_path: &str, backend_arg: Option<&str>) -> Result<ParadeeEngine, String> {
    match backend_arg {
        Some("matrixmultiply") => {
            ParadeeEngine::open_with_backend(Path::new(model_path), BlasBackend::MatrixMultiply)
        }
        _ => ParadeeEngine::open(Path::new(model_path)),
    }
}

fn synth_text_full(
    engine: &ParadeeEngine,
    g2p: &BilingualG2p,
    text: &str,
    voice: &str,
    speed: f32,
    opts: G2pOpts,
    want_timestamps: bool,
) -> Result<(Vec<f32>, Vec<TsEntry>, Vec<DroppedItem>), String> {
    let is_zh = BilingualG2p::is_zh_voice(voice);
    let mut all_dropped: Vec<DroppedItem> = Vec::new();
    let cleaned = if opts.tolerant {
        strip_links(text, &mut all_dropped)
    } else {
        text.to_string()
    };
    let sents = split_sentences(&cleaned);
    let mut pieces: Vec<(Vec<f32>, bool)> = Vec::new();
    let mut meta: Vec<(String, Vec<i64>)> = Vec::new();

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
            if want_timestamps {
                meta.push((sent.clone(), piece.durations));
            }
        }
    }

    let (wav, shifts) = join_pieces_with_shifts(&pieces);
    let mut timestamps = Vec::new();
    if want_timestamps {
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

#[derive(Deserialize)]
struct ParityReq {
    token_ids: Vec<i64>,
    char_ids: Vec<i64>,
    x0: Vec<f32>,
    steps: usize,
    speed: f32,
    out_json: String,
}

fn open_v25_engine(model_path: &str, backend_arg: Option<&str>) -> Result<ParadeeV25Engine, String> {
    match backend_arg {
        Some("matrixmultiply") => {
            ParadeeV25Engine::open_with_backend(Path::new(model_path), BlasBackend::MatrixMultiply)
        }
        _ => ParadeeV25Engine::open(Path::new(model_path)),
    }
}

fn synth_v25_text_full(
    engine: &ParadeeV25Engine,
    text: &str,
    voice: &str,
    speed: f32,
    steps: Option<usize>,
    temp: Option<f32>,
    seed: Option<u64>,
    tolerant: bool,
    want_timestamps: bool,
) -> Result<(Vec<f32>, Vec<TsEntry>, Vec<DroppedItem>), String> {
    let is_zh = BilingualG2p::is_zh_voice(voice);
    let mut all_dropped: Vec<DroppedItem> = Vec::new();
    let cleaned = if tolerant {
        strip_links(text, &mut all_dropped)
    } else {
        text.to_string()
    };
    let sents = split_sentences(&cleaned);
    let mut pieces: Vec<(Vec<f32>, bool)> = Vec::new();
    let mut meta: Vec<(String, Vec<i64>)> = Vec::new();
    let frame_s = engine.frame_seconds();

    for (si, sent) in sents.iter().enumerate() {
        let s_seed = seed.map(|s| s.wrapping_add(si as u64));
        let (piece, ps) = engine.synth_sentence(sent, voice, speed, steps, temp, s_seed)?;
        if ps.is_empty() || piece.waveform.is_empty() {
            continue;
        }
        pieces.push((piece.waveform, true));
        if want_timestamps {
            meta.push((sent.clone(), piece.durations));
        }
    }

    let (wav, shifts) = join_pieces_with_shifts(&pieces);
    let mut timestamps = Vec::new();
    if want_timestamps {
        // v2.5 durations are in 93.75 Hz frames (hop=256); scale proportionally from sentence pieces
        for ((sent, durs), shift) in meta.into_iter().zip(shifts.into_iter()) {
            let total_f: i64 = durs.iter().sum();
            let total_s = (total_f as f64) * frame_s;
            let tokens: Vec<String> = if is_zh {
                sent.chars().filter(|c| !c.is_whitespace()).map(|c| c.to_string()).collect()
            } else {
                sent.split_whitespace().map(|s| s.to_string()).collect()
            };
            let n = tokens.len().max(1);
            let step = total_s / (n as f64);
            for (i, tok) in tokens.into_iter().enumerate() {
                let st = shift + (i as f64) * step;
                let en = shift + ((i + 1) as f64) * step;
                timestamps.push(TsEntry {
                    text: tok,
                    start: (st * 1000.0).round() / 1000.0,
                    end: (en * 1000.0).round() / 1000.0,
                });
            }
        }
    }
    Ok((wav, timestamps, all_dropped))
}

fn run_v25_cli(args: &[String], model_path: &str, t0: Instant) -> Result<(), String> {
    let backend_arg = arg_val(args, "--backend");
    let tolerant = has_flag(args, "--tolerant");
    let steps: Option<usize> = arg_val(args, "--steps")
        .map(|s| s.parse::<usize>().map_err(|e| format!("bad --steps: {e}")))
        .transpose()?;
    let temp: Option<f32> = arg_val(args, "--temp")
        .map(|s| s.parse::<f32>().map_err(|e| format!("bad --temp: {e}")))
        .transpose()?;
    let seed: Option<u64> = arg_val(args, "--seed")
        .map(|s| s.parse::<u64>().map_err(|e| format!("bad --seed: {e}")))
        .transpose()?;

    let t_m = Instant::now();
    let engine = open_v25_engine(model_path, backend_arg.as_deref())?;
    let model_load_ms = t_m.elapsed().as_secs_f64() * 1000.0;

    let mut stream_cfg = StreamConfig::default();
    if let Some(v) = arg_val(args, "--first-chunk-frames") {
        stream_cfg.first_chunk_frames = v.parse().map_err(|e| format!("bad --first-chunk-frames: {e}"))?;
    }
    if let Some(v) = arg_val(args, "--chunk-frames") {
        stream_cfg.chunk_frames = v.parse().map_err(|e| format!("bad --chunk-frames: {e}"))?;
    }

    // Mode 0: OpenAI-compatible HTTP/1.1 streaming TTS server (`shuotts serve --model ...`)
    if args.get(1).map(|s| s.as_str()) == Some("serve") {
        let host = arg_val(args, "--host").unwrap_or_else(|| "127.0.0.1".to_string());
        let port: u16 = arg_val(args, "--port")
            .as_deref()
            .unwrap_or("8080")
            .parse()
            .map_err(|e| format!("bad --port: {e}"))?;
        return serve::run_server(&engine, &host, port, stream_cfg, model_load_ms);
    }

    // Mode 4: exact PyTorch <-> Rust parity test with injected x0
    if let Some(parity_in) = arg_val(args, "--parity-test") {
        let req: ParityReq = serde_json::from_str(
            &fs::read_to_string(&parity_in).map_err(|e| format!("read {parity_in}: {e}"))?,
        )
        .map_err(|e| format!("parse parity json: {e}"))?;
        let (wav, mel, durs) = engine.synth_ids_full(
            &req.token_ids,
            &req.char_ids,
            req.steps,
            req.speed,
            0.0,
            0,
            Some(&req.x0),
        )?;
        let out_obj = serde_json::json!({
            "durs": durs,
            "mel_len": mel.len(),
            "mel": mel,
            "wav_len": wav.len(),
            "wav": wav,
        });
        fs::write(&req.out_json, serde_json::to_vec(&out_obj).unwrap())
            .map_err(|e| format!("write {}: {e}", req.out_json))?;
        eprintln!("[shuotts v{}] parity dump -> {}", env!("CARGO_PKG_VERSION"), req.out_json);
        return Ok(());
    }

    // Mode 2: batch G2P parity check
    if let Some(in_jsonl) = arg_val(args, "--phonemize-jsonl") {
        let out_jsonl = arg_val(args, "--out").ok_or("missing --out <out.jsonl>")?;
        let reader =
            BufReader::new(File::open(&in_jsonl).map_err(|e| format!("open {in_jsonl}: {e}"))?);
        let mut writer = BufWriter::new(
            File::create(&out_jsonl).map_err(|e| format!("create {out_jsonl}: {e}"))?,
        );
        let t_run = Instant::now();
        let mut count = 0usize;
        for line in reader.lines() {
            let line = line.map_err(|e| format!("read line: {e}"))?;
            if line.trim().is_empty() {
                continue;
            }
            let req: G2pReq =
                serde_json::from_str(&line).map_err(|e| format!("json line {count}: {e}"))?;
            let (ps, _, _) = engine.phonemize(&req.text, &req.lang)?;
            serde_json::to_writer(&mut writer, &G2pResp { ps, dropped: Vec::new() })
                .map_err(|e| e.to_string())?;
            writer.write_all(b"\n").map_err(|e| e.to_string())?;
            count += 1;
        }
        writer.flush().map_err(|e| e.to_string())?;
        let dt_ms = t_run.elapsed().as_secs_f64() * 1000.0;
        eprintln!(
            "[shuotts v{}] load={model_load_ms:.2}ms | phonemized {count} sentences in {dt_ms:.1}ms ({:.3} ms/sent)",
            env!("CARGO_PKG_VERSION"),
            dt_ms / (count.max(1) as f64)
        );
        return Ok(());
    }

    // Mode 3: single-process batch synthesis (supports `--chunk-stream` for streaming parity benchmarks)
    if let Some(in_jsonl) = arg_val(args, "--synth-jsonl") {
        let chunk_stream = has_flag(args, "--chunk-stream");
        let report_out = arg_val(args, "--out");
        let reader =
            BufReader::new(File::open(&in_jsonl).map_err(|e| format!("open {in_jsonl}: {e}"))?);
        let mut rep_writer = match report_out {
            Some(ref p) => Some(BufWriter::new(
                File::create(p).map_err(|e| format!("create {p}: {e}"))?,
            )),
            None => None,
        };
        let t_batch = Instant::now();
        let mut total_audio_s = 0.0f64;
        let mut count = 0usize;
        let mut ttfa_list: Vec<f64> = Vec::new();
        for line in reader.lines() {
            let line = line.map_err(|e| format!("read line: {e}"))?;
            if line.trim().is_empty() {
                continue;
            }
            let req: SynthReq =
                serde_json::from_str(&line).map_err(|e| format!("json line {count}: {e}"))?;
            let t_one = Instant::now();
            let (wav, dropped) = if chunk_stream {
                let mut all_dropped = Vec::new();
                let cleaned = if tolerant {
                    strip_links(&req.text, &mut all_dropped)
                } else {
                    req.text.clone()
                };
                let sents = split_sentences(&cleaned);
                let mut pieces: Vec<(Vec<f32>, bool)> = Vec::new();
                let mut first_ms: Option<f64> = None;
                for (si, sent) in sents.iter().enumerate() {
                    let s_seed = seed.map(|s| s.wrapping_add(count as u64).wrapping_add(si as u64));
                    let mut sent_wav = Vec::new();
                    let (ps, _) = engine.synth_sentence_stream(
                        sent,
                        &req.voice,
                        req.speed,
                        steps,
                        temp,
                        s_seed,
                        stream_cfg,
                        |chunk| {
                            if first_ms.is_none() && !chunk.pcm.is_empty() {
                                first_ms = Some(t_one.elapsed().as_secs_f64() * 1000.0);
                            }
                            sent_wav.extend_from_slice(&chunk.pcm);
                            Ok(())
                        },
                    )?;
                    if !ps.is_empty() && !sent_wav.is_empty() {
                        pieces.push((sent_wav, true));
                    }
                }
                if let Some(ms) = first_ms {
                    ttfa_list.push(ms);
                }
                let (joined, _) = join_pieces_with_shifts(&pieces);
                (joined, all_dropped)
            } else {
                let (w, _, d) = synth_v25_text_full(
                    &engine,
                    &req.text,
                    &req.voice,
                    req.speed,
                    steps,
                    temp,
                    seed.map(|s| s.wrapping_add(count as u64)),
                    tolerant,
                    false,
                )?;
                (w, d)
            };
            let synth_ms = t_one.elapsed().as_secs_f64() * 1000.0;
            let out_p = Path::new(&req.out);
            if let Some(parent) = out_p.parent() {
                if !parent.as_os_str().is_empty() {
                    fs::create_dir_all(parent).map_err(|e| format!("mkdir {parent:?}: {e}"))?;
                }
            }
            let f = File::create(out_p).map_err(|e| format!("create {}: {e}", req.out))?;
            write_wav_pcm16(BufWriter::new(f), &wav).map_err(|e| format!("write wav: {e}"))?;
            let dur_s = wav.len() as f64 / SR as f64;
            total_audio_s += dur_s;
            count += 1;
            if let Some(ref mut w) = rep_writer {
                let row = BatchRow {
                    id: req.id,
                    out: req.out,
                    dur_s,
                    synth_ms,
                    dropped,
                };
                serde_json::to_writer(&mut *w, &row).map_err(|e| e.to_string())?;
                w.write_all(b"\n").map_err(|e| e.to_string())?;
            }
        }
        if let Some(ref mut w) = rep_writer {
            w.flush().map_err(|e| e.to_string())?;
        }
        let wall_s = t_batch.elapsed().as_secs_f64();
        let rtf = if wall_s > 0.0 { total_audio_s / wall_s } else { 0.0 };
        if !ttfa_list.is_empty() {
            ttfa_list.sort_by(|a, b| a.total_cmp(b));
            let p50 = ttfa_list[ttfa_list.len() / 2];
            let p95 = ttfa_list[(ttfa_list.len() * 95 / 100).min(ttfa_list.len() - 1)];
            eprintln!(
                "[shuotts v{}] chunk-stream batch {count} utts | load={model_load_ms:.2}ms | ttfa_p50={p50:.1}ms ttfa_p95={p95:.1}ms | audio={total_audio_s:.2}s wall={wall_s:.3}s ({rtf:.2}x RT)",
                env!("CARGO_PKG_VERSION")
            );
        } else {
            eprintln!(
                "[shuotts v{}] batch {count} utts | load={model_load_ms:.2}ms | audio={total_audio_s:.2}s wall={wall_s:.3}s ({rtf:.2}x RT)",
                env!("CARGO_PKG_VERSION")
            );
        }
        return Ok(());
    }

    // Mode 1: single-text synthesis (WAV or --stream-pcm)
    let text = arg_val(args, "--text").ok_or("missing --text <text>")?;
    let voice = arg_val(args, "--voice").unwrap_or_else(|| "zh".to_string());
    let speed: f32 = arg_val(args, "--speed")
        .as_deref()
        .unwrap_or("1.0")
        .parse()
        .map_err(|e| format!("bad --speed: {e}"))?;
    let stream_pcm = has_flag(args, "--stream-pcm");
    let ts_path = arg_val(args, "--timestamps");

    if stream_pcm {
        let t_syn = Instant::now();
        let mut all_dropped = Vec::new();
        let cleaned = if tolerant {
            strip_links(&text, &mut all_dropped)
        } else {
            text.clone()
        };
        let sents = split_sentences(&cleaned);
        let pause_bytes = vec![0u8; (SR * 120 / 1000) * 2];
        let stdout = std::io::stdout();
        let mut out_lock = stdout.lock();
        let mut first_warm_ms: Option<f64> = None;
        let mut first_cold_ms: Option<f64> = None;
        let mut total_samples = 0usize;
        let mut n_chunks = 0usize;
        let mut emitted_sent = false;
        for (si, sent) in sents.iter().enumerate() {
            if sent.trim().is_empty() {
                continue;
            }
            if emitted_sent {
                out_lock
                    .write_all(&pause_bytes)
                    .map_err(|e| format!("write stdout pause: {e}"))?;
                total_samples += pause_bytes.len() / 2;
            }
            let s_seed = seed.map(|s| s.wrapping_add(si as u64));
            let mut had_audio = false;
            engine.synth_sentence_stream(
                sent,
                &voice,
                speed,
                steps,
                temp,
                s_seed,
                stream_cfg,
                |chunk| {
                    if !chunk.pcm.is_empty() {
                        if first_warm_ms.is_none() {
                            first_warm_ms = Some(t_syn.elapsed().as_secs_f64() * 1000.0);
                            first_cold_ms = Some(t0.elapsed().as_secs_f64() * 1000.0);
                        }
                        out_lock
                            .write_all(&encode_pcm16_le(&chunk.pcm))
                            .map_err(|e| format!("write stdout pcm: {e}"))?;
                        out_lock.flush().map_err(|e| format!("flush stdout: {e}"))?;
                        total_samples += chunk.pcm.len();
                        n_chunks += 1;
                        had_audio = true;
                    }
                    Ok(())
                },
            )?;
            if had_audio {
                emitted_sent = true;
            }
        }
        let synth_ms = t_syn.elapsed().as_secs_f64() * 1000.0;
        let dur_s = total_samples as f64 / SR as f64;
        eprintln!(
            "[shuotts v{}] stream-pcm voice={voice} chunks={n_chunks} dur={dur_s:.2}s | ttfa_warm={:.1}ms ttfa_cold={:.1}ms synth={synth_ms:.1}ms ({:.1}x RT)",
            env!("CARGO_PKG_VERSION"),
            first_warm_ms.unwrap_or(0.0),
            first_cold_ms.unwrap_or(0.0),
            if synth_ms > 0.0 { dur_s * 1000.0 / synth_ms } else { 0.0 }
        );
        return Ok(());
    }

    let out_wav = arg_val(args, "--out").unwrap_or_else(|| "out.wav".to_string());
    let chunk_stream = has_flag(args, "--chunk-stream");
    let t_syn = Instant::now();
    let (wav, timestamps, first_warm_ms) = if chunk_stream {
        let mut all_dropped = Vec::new();
        let cleaned = if tolerant {
            strip_links(&text, &mut all_dropped)
        } else {
            text.clone()
        };
        let sents = split_sentences(&cleaned);
        let mut pieces: Vec<(Vec<f32>, bool)> = Vec::new();
        let mut ttfa: Option<f64> = None;
        for (si, sent) in sents.iter().enumerate() {
            let s_seed = seed.map(|s| s.wrapping_add(si as u64));
            let mut sent_wav = Vec::new();
            let (ps, _) = engine.synth_sentence_stream(
                sent,
                &voice,
                speed,
                steps,
                temp,
                s_seed,
                stream_cfg,
                |chunk| {
                    if ttfa.is_none() && !chunk.pcm.is_empty() {
                        ttfa = Some(t_syn.elapsed().as_secs_f64() * 1000.0);
                    }
                    sent_wav.extend_from_slice(&chunk.pcm);
                    Ok(())
                },
            )?;
            if !ps.is_empty() && !sent_wav.is_empty() {
                pieces.push((sent_wav, true));
            }
        }
        let (joined, _) = join_pieces_with_shifts(&pieces);
        (joined, Vec::new(), ttfa)
    } else {
        let (w, ts, _) = synth_v25_text_full(
            &engine,
            &text,
            &voice,
            speed,
            steps,
            temp,
            seed,
            tolerant,
            ts_path.is_some(),
        )?;
        (w, ts, None)
    };
    let synth_ms = t_syn.elapsed().as_secs_f64() * 1000.0;
    let total_cold_ms = t0.elapsed().as_secs_f64() * 1000.0;
    let f = File::create(&out_wav).map_err(|e| format!("create {out_wav}: {e}"))?;
    write_wav_pcm16(BufWriter::new(f), &wav).map_err(|e| format!("write wav: {e}"))?;
    if let Some(ref tp) = ts_path {
        let tf = File::create(tp).map_err(|e| format!("create {tp}: {e}"))?;
        serde_json::to_writer_pretty(BufWriter::new(tf), &timestamps)
            .map_err(|e| format!("write timestamps: {e}"))?;
    }
    let dur_s = wav.len() as f64 / SR as f64;
    if let Some(ttfa) = first_warm_ms {
        eprintln!(
            "[shuotts v{}] chunk-stream voice={voice} dur={dur_s:.2}s | load={model_load_ms:.2}ms ttfa={ttfa:.1}ms synth={synth_ms:.1}ms ({:.1}x RT) -> {out_wav}",
            env!("CARGO_PKG_VERSION"),
            if synth_ms > 0.0 { dur_s * 1000.0 / synth_ms } else { 0.0 }
        );
    } else {
        eprintln!(
            "[shuotts v{}] voice={voice} dur={dur_s:.2}s | load={model_load_ms:.2}ms synth={synth_ms:.1}ms ({:.1}x RT) cold_total={total_cold_ms:.1}ms -> {out_wav}",
            env!("CARGO_PKG_VERSION"),
            if synth_ms > 0.0 { dur_s * 1000.0 / synth_ms } else { 0.0 }
        );
    }
    Ok(())
}

pub fn run() -> Result<(), String> {
    let args: Vec<String> = std::env::args().collect();
    let t0 = Instant::now();

    // Auto-detect self-contained P8M2 (ShuoTTS v3.0.0) — requires NO external --g2p file!
    if let Some(mp) = arg_val(&args, "--model") {
        if is_p8m2_file(Path::new(&mp))? {
            return run_v25_cli(&args, &mp, t0);
        }
    }

    let g2p_path = arg_val(&args, "--g2p").ok_or("missing --g2p <paradee_g2p.bin>")?;
    let b1 = has_flag(&args, "--b1");
    let reading_rev = has_flag(&args, "--reading-rev") || b1;
    let opts = G2pOpts {
        prenorm: !has_flag(&args, "--no-prenorm"),
        reading_rev,
        b1,
        tolerant: has_flag(&args, "--tolerant"),
    };

    let g2p = BilingualG2p::open(Path::new(&g2p_path))?;
    let g2p_load_ms = t0.elapsed().as_secs_f64() * 1000.0;

    // Mode 2: batch G2P parity check
    if let Some(in_jsonl) = arg_val(&args, "--phonemize-jsonl") {
        let out_jsonl = arg_val(&args, "--out").ok_or("missing --out <out.jsonl>")?;
        let opt_model = if let Some(mp) = arg_val(&args, "--model") {
            Some(ParadeeEngine::open(Path::new(&mp))?)
        } else {
            None
        };
        let reader =
            BufReader::new(File::open(&in_jsonl).map_err(|e| format!("open {in_jsonl}: {e}"))?);
        let mut writer = BufWriter::new(
            File::create(&out_jsonl).map_err(|e| format!("create {out_jsonl}: {e}"))?,
        );
        let t_run = Instant::now();
        let mut count = 0usize;
        for line in reader.lines() {
            let line = line.map_err(|e| format!("read line: {e}"))?;
            if line.trim().is_empty() {
                continue;
            }
            let req: G2pReq =
                serde_json::from_str(&line).map_err(|e| format!("json line {count}: {e}"))?;
            let (ps, dropped) = if let Some(ref eng) = opt_model {
                g2p.phonemize_with_opts(&req.text, &req.lang, opts, Some(|c| eng.p8m.in_vocab(c)))
            } else {
                g2p.phonemize_with_opts::<fn(char) -> bool>(&req.text, &req.lang, opts, None)
            };
            serde_json::to_writer(&mut writer, &G2pResp { ps, dropped })
                .map_err(|e| e.to_string())?;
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

    let model_path = arg_val(&args, "--model").ok_or("missing --model <shuotts_v3.0.bin>")?;
    let backend_arg = arg_val(&args, "--backend");
    let t_m = Instant::now();
    let engine = open_engine(&model_path, backend_arg.as_deref())?;
    let model_load_ms = t_m.elapsed().as_secs_f64() * 1000.0;

    // Mode 3: single-process batch synthesis
    if let Some(in_jsonl) = arg_val(&args, "--synth-jsonl") {
        let report_out = arg_val(&args, "--out");
        let reader =
            BufReader::new(File::open(&in_jsonl).map_err(|e| format!("open {in_jsonl}: {e}"))?);
        let mut rep_writer = match report_out {
            Some(ref p) => Some(BufWriter::new(
                File::create(p).map_err(|e| format!("create {p}: {e}"))?,
            )),
            None => None,
        };
        let t_batch = Instant::now();
        let mut total_audio_s = 0.0f64;
        let mut count = 0usize;
        for line in reader.lines() {
            let line = line.map_err(|e| format!("read line: {e}"))?;
            if line.trim().is_empty() {
                continue;
            }
            let req: SynthReq =
                serde_json::from_str(&line).map_err(|e| format!("json line {count}: {e}"))?;
            let t_one = Instant::now();
            let (wav, _, dropped) =
                synth_text_full(&engine, &g2p, &req.text, &req.voice, req.speed, opts, false)?;
            let synth_ms = t_one.elapsed().as_secs_f64() * 1000.0;
            let out_p = Path::new(&req.out);
            if let Some(parent) = out_p.parent() {
                if !parent.as_os_str().is_empty() {
                    fs::create_dir_all(parent).map_err(|e| format!("mkdir {parent:?}: {e}"))?;
                }
            }
            let f = File::create(out_p).map_err(|e| format!("create {}: {e}", req.out))?;
            write_wav_pcm16(BufWriter::new(f), &wav).map_err(|e| format!("write wav: {e}"))?;
            let dur_s = wav.len() as f64 / SR as f64;
            total_audio_s += dur_s;
            count += 1;
            if let Some(ref mut w) = rep_writer {
                let row = BatchRow {
                    id: req.id,
                    out: req.out,
                    dur_s,
                    synth_ms,
                    dropped,
                };
                serde_json::to_writer(&mut *w, &row).map_err(|e| e.to_string())?;
                w.write_all(b"\n").map_err(|e| e.to_string())?;
            }
        }
        if let Some(ref mut w) = rep_writer {
            w.flush().map_err(|e| e.to_string())?;
        }
        let wall_s = t_batch.elapsed().as_secs_f64();
        let rtf = if wall_s > 0.0 {
            total_audio_s / wall_s
        } else {
            0.0
        };
        eprintln!(
            "[paradee-cli] batch {count} utts | load(g2p={g2p_load_ms:.2}ms, model={model_load_ms:.2}ms) | audio={total_audio_s:.2}s wall={wall_s:.3}s ({rtf:.2}x RT)"
        );
        return Ok(());
    }

    // Mode 1: single-text synthesis (WAV or --stream-pcm)
    let text = arg_val(&args, "--text").ok_or("missing --text <text>")?;
    let voice = arg_val(&args, "--voice").unwrap_or_else(|| "zh".to_string());
    let speed: f32 = arg_val(&args, "--speed")
        .as_deref()
        .unwrap_or("1.0")
        .parse()
        .map_err(|e| format!("bad --speed: {e}"))?;
    let stream_pcm = has_flag(&args, "--stream-pcm");
    let ts_path = arg_val(&args, "--timestamps");

    if stream_pcm {
        let t_syn = Instant::now();
        let mut all_dropped: Vec<DroppedItem> = Vec::new();
        let cleaned = if opts.tolerant {
            strip_links(&text, &mut all_dropped)
        } else {
            text.clone()
        };
        let sents = split_sentences(&cleaned);
        let mut planned: Vec<(String, bool)> = Vec::new();
        for sent in &sents {
            let (ps, dropped) = g2p.phonemize_with_opts(
                sent,
                &voice,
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
                planned.push((ch, ci + 1 == n_ch));
            }
        }
        let n_tot = planned.len();
        let mut joiner = PieceJoiner::new();
        let stdout = std::io::stdout();
        let mut out_lock = stdout.lock();
        let mut first_audio_ms: Option<f64> = None;
        let mut total_samples = 0usize;
        for (idx, (ch, last_of_sent)) in planned.into_iter().enumerate() {
            let piece = engine.synth_phonemes(&ch, &voice, speed)?;
            let (part, _) = joiner.push(&piece.waveform, idx == 0, idx + 1 == n_tot, last_of_sent);
            if first_audio_ms.is_none() {
                first_audio_ms = Some(t0.elapsed().as_secs_f64() * 1000.0);
            }
            let bytes = encode_pcm16_le(&part);
            out_lock
                .write_all(&bytes)
                .map_err(|e| format!("write stdout pcm: {e}"))?;
            out_lock.flush().map_err(|e| format!("flush stdout: {e}"))?;
            total_samples += part.len();
        }
        let synth_ms = t_syn.elapsed().as_secs_f64() * 1000.0;
        let dur_s = total_samples as f64 / SR as f64;
        if !all_dropped.is_empty() {
            eprintln!(
                "[paradee-cli] dropped={}",
                serde_json::to_string(&all_dropped).unwrap_or_default()
            );
        }
        eprintln!(
            "[paradee-cli] stream-pcm voice={voice} dur={dur_s:.2}s | ttfa={:.1}ms synth={synth_ms:.1}ms ({:.1}x RT)",
            first_audio_ms.unwrap_or(0.0),
            if synth_ms > 0.0 {
                dur_s * 1000.0 / synth_ms
            } else {
                0.0
            }
        );
        return Ok(());
    }

    let out_wav = arg_val(&args, "--out").unwrap_or_else(|| "out.wav".to_string());
    let t_syn = Instant::now();
    let (wav, timestamps, all_dropped) =
        synth_text_full(&engine, &g2p, &text, &voice, speed, opts, ts_path.is_some())?;
    let synth_ms = t_syn.elapsed().as_secs_f64() * 1000.0;
    let total_cold_ms = t0.elapsed().as_secs_f64() * 1000.0;

    let f = File::create(&out_wav).map_err(|e| format!("create {out_wav}: {e}"))?;
    write_wav_pcm16(BufWriter::new(f), &wav).map_err(|e| format!("write wav: {e}"))?;

    if let Some(ref tp) = ts_path {
        let tf = File::create(tp).map_err(|e| format!("create {tp}: {e}"))?;
        serde_json::to_writer_pretty(BufWriter::new(tf), &timestamps)
            .map_err(|e| format!("write timestamps: {e}"))?;
    }
    if !all_dropped.is_empty() {
        eprintln!(
            "[paradee-cli] dropped={}",
            serde_json::to_string(&all_dropped).unwrap_or_default()
        );
    }

    let dur_s = wav.len() as f64 / SR as f64;
    eprintln!(
        "[paradee-cli] voice={voice} dur={dur_s:.2}s | load(g2p={g2p_load_ms:.2}ms, model={model_load_ms:.2}ms) synth={synth_ms:.1}ms ({:.1}x RT) cold_total={total_cold_ms:.1}ms -> {out_wav}",
        if synth_ms > 0.0 {
            dur_s * 1000.0 / synth_ms
        } else {
            0.0
        }
    );
    Ok(())
}
