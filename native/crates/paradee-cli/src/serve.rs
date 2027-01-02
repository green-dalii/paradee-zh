//! Zero-dependency OpenAI-compatible HTTP/1.1 streaming TTS server (`shuotts serve`).
//!
//! Endpoints:
//!   - `GET  /health`            -> `{"status":"ok","engine":"shuotts","sample_rate":24000,"streaming":true}`
//!   - `GET  /v1/models`         -> OpenAI-compatible model list (`shuotts-v3`, `tts-1`)
//!   - `POST /v1/audio/speech`   -> OpenAI Audio Speech API with true chunk-level streaming (`TTFA <= 80 ms`)
//!                                  supporting `response_format: "pcm" | "wav"`, `stream: true | false`,
//!                                  and `voice: "zh" | "en" | "auto" | "alloy" | "nova" | ...`

use paradee_dsp::{encode_pcm16_le, write_wav_pcm16, SR};
use paradee_g2p::tolerant::strip_links;
use paradee_g2p::zh_tn::split_sentences;
use paradee_infer::{ParadeeV25Engine, StreamConfig};
use serde::Deserialize;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{TcpListener, TcpStream};
use std::time::Instant;

#[derive(Deserialize)]
struct SpeechReq {
    #[serde(default)]
    #[allow(dead_code)]
    model: Option<String>,
    input: String,
    #[serde(default)]
    voice: Option<String>,
    #[serde(default)]
    response_format: Option<String>,
    #[serde(default)]
    speed: Option<f32>,
    #[serde(default)]
    stream: Option<bool>,
}

fn contains_cjk(s: &str) -> bool {
    s.chars().any(|c| {
        let o = c as u32;
        (0x4E00..=0x9FFF).contains(&o) || (0x3400..=0x4DBF).contains(&o)
    })
}

/// Resolve requested voice (`zh`, `en`, `auto`, or OpenAI aliases `alloy`/`nova`/...) to engine voice.
pub fn resolve_voice(voice_opt: Option<&str>, text: &str) -> String {
    match voice_opt.map(|s| s.trim().to_ascii_lowercase()).as_deref() {
        Some("zh" | "zh-cn" | "cmn" | "zf_002" | "zf_023") => "zh".to_string(),
        Some("en" | "en-us" | "af_heart") => "en".to_string(),
        _ => {
            if contains_cjk(text) {
                "zh".to_string()
            } else {
                "en".to_string()
            }
        }
    }
}

/// Build a 44-byte streaming RIFF WAV header (24 kHz, mono, 16-bit PCM, unknown length `0xFFFFFFFF`).
pub fn streaming_wav_header() -> [u8; 44] {
    let mut h = [0u8; 44];
    let unknown: u32 = 0xFFFF_FFFF;
    h[0..4].copy_from_slice(b"RIFF");
    h[4..8].copy_from_slice(&unknown.to_le_bytes());
    h[8..12].copy_from_slice(b"WAVE");
    h[12..16].copy_from_slice(b"fmt ");
    h[16..20].copy_from_slice(&16u32.to_le_bytes());
    h[20..22].copy_from_slice(&1u16.to_le_bytes()); // PCM
    h[22..24].copy_from_slice(&1u16.to_le_bytes()); // mono
    h[24..28].copy_from_slice(&(SR as u32).to_le_bytes());
    h[28..32].copy_from_slice(&((SR * 2) as u32).to_le_bytes());
    h[32..34].copy_from_slice(&2u16.to_le_bytes());
    h[34..36].copy_from_slice(&16u16.to_le_bytes());
    h[36..40].copy_from_slice(b"data");
    h[40..44].copy_from_slice(&unknown.to_le_bytes());
    h
}

struct HttpRequest {
    method: String,
    path: String,
    body: Vec<u8>,
}

fn read_http_request(stream: &TcpStream) -> Result<Option<HttpRequest>, String> {
    let mut reader = BufReader::new(stream);
    let mut req_line = String::new();
    let n = reader
        .read_line(&mut req_line)
        .map_err(|e| format!("read request line: {e}"))?;
    if n == 0 {
        return Ok(None);
    }
    let parts: Vec<&str> = req_line.split_whitespace().collect();
    if parts.len() < 2 {
        return Err("malformed HTTP request line".to_string());
    }
    let method = parts[0].to_string();
    let path = parts[1].split('?').next().unwrap_or(parts[1]).to_string();

    let mut content_len = 0usize;
    loop {
        let mut line = String::new();
        let bytes = reader
            .read_line(&mut line)
            .map_err(|e| format!("read header: {e}"))?;
        if bytes == 0 || line == "\r\n" || line == "\n" {
            break;
        }
        if let Some((k, v)) = line.split_once(':') {
            if k.trim().eq_ignore_ascii_case("content-length") {
                content_len = v.trim().parse().unwrap_or(0);
            }
        }
    }
    // Cap request body at 1 MiB to avoid runaway memory use
    if content_len > 1_048_576 {
        return Err("request body too large (> 1 MiB)".to_string());
    }
    let mut body = vec![0u8; content_len];
    if content_len > 0 {
        reader
            .read_exact(&mut body)
            .map_err(|e| format!("read body: {e}"))?;
    }
    Ok(Some(HttpRequest { method, path, body }))
}

fn write_json(stream: &mut TcpStream, status: &str, body: &str) -> Result<(), String> {
    let resp = format!(
        "HTTP/1.1 {status}\r\n\
         Content-Type: application/json; charset=utf-8\r\n\
         Access-Control-Allow-Origin: *\r\n\
         Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n\
         Access-Control-Allow-Headers: Content-Type, Authorization\r\n\
         Content-Length: {}\r\n\
         Connection: close\r\n\r\n{body}",
        body.len()
    );
    stream
        .write_all(resp.as_bytes())
        .and_then(|_| stream.flush())
        .map_err(|e| format!("write response: {e}"))
}

fn write_chunk(stream: &mut TcpStream, data: &[u8]) -> Result<(), String> {
    if data.is_empty() {
        return Ok(());
    }
    let head = format!("{:x}\r\n", data.len());
    stream
        .write_all(head.as_bytes())
        .and_then(|_| stream.write_all(data))
        .and_then(|_| stream.write_all(b"\r\n"))
        .and_then(|_| stream.flush())
        .map_err(|e| format!("write http chunk: {e}"))
}

fn handle_speech(
    engine: &ParadeeV25Engine,
    stream: &mut TcpStream,
    body: &[u8],
    cfg: StreamConfig,
) -> Result<(), String> {
    let req: SpeechReq = match serde_json::from_slice(body) {
        Ok(r) => r,
        Err(e) => {
            return write_json(
                stream,
                "400 Bad Request",
                &serde_json::json!({"error": {"message": format!("invalid JSON: {e}")}}).to_string(),
            );
        }
    };
    let text_trim = req.input.trim();
    if text_trim.is_empty() {
        return write_json(
            stream,
            "400 Bad Request",
            r#"{"error":{"message":"input text must not be empty"}}"#,
        );
    }
    let voice = resolve_voice(req.voice.as_deref(), text_trim);
    let fmt = req
        .response_format
        .as_deref()
        .unwrap_or("pcm")
        .trim()
        .to_ascii_lowercase();
    let speed = req.speed.unwrap_or(1.0).clamp(0.5, 2.0);
    let want_stream = req.stream.unwrap_or(fmt == "pcm");

    let t_req = Instant::now();
    let mut dropped = Vec::new();
    let cleaned = strip_links(text_trim, &mut dropped);
    let sents = split_sentences(&cleaned);
    let inter_sent_pause = vec![0u8; (SR * 120 / 1000) * 2]; // 120 ms s16le silence between sentences

    if want_stream {
        let content_type = if fmt == "wav" {
            "audio/wav"
        } else {
            "audio/pcm; rate=24000; channels=1; format=s16le"
        };
        let header = format!(
            "HTTP/1.1 200 OK\r\n\
             Content-Type: {content_type}\r\n\
             Transfer-Encoding: chunked\r\n\
             Access-Control-Allow-Origin: *\r\n\
             X-ShuoTTS-Sample-Rate: {SR}\r\n\
             X-ShuoTTS-Voice: {voice}\r\n\
             Connection: close\r\n\r\n"
        );
        stream
            .write_all(header.as_bytes())
            .map_err(|e| format!("write headers: {e}"))?;
        if fmt == "wav" {
            write_chunk(stream, &streaming_wav_header())?;
        }

        let mut ttfa_ms: Option<f64> = None;
        let mut total_samples = 0usize;
        let mut n_chunks = 0usize;
        let mut emitted_any_sent = false;

        for sent in &sents {
            if sent.trim().is_empty() {
                continue;
            }
            if emitted_any_sent {
                write_chunk(stream, &inter_sent_pause)?;
                total_samples += inter_sent_pause.len() / 2;
            }
            let mut sent_had_audio = false;
            engine.synth_sentence_stream(
                sent,
                &voice,
                speed,
                None,
                None,
                None,
                cfg,
                |chunk| {
                    if !chunk.pcm.is_empty() {
                        if ttfa_ms.is_none() {
                            ttfa_ms = Some(t_req.elapsed().as_secs_f64() * 1000.0);
                        }
                        let pcm_bytes = encode_pcm16_le(&chunk.pcm);
                        write_chunk(stream, &pcm_bytes)?;
                        total_samples += chunk.pcm.len();
                        n_chunks += 1;
                        sent_had_audio = true;
                    }
                    Ok(())
                },
            )?;
            if sent_had_audio {
                emitted_any_sent = true;
            }
        }
        // Final zero-length HTTP chunk terminator
        stream
            .write_all(b"0\r\n\r\n")
            .and_then(|_| stream.flush())
            .map_err(|e| format!("finish chunked stream: {e}"))?;

        let total_ms = t_req.elapsed().as_secs_f64() * 1000.0;
        let dur_s = total_samples as f64 / SR as f64;
        eprintln!(
            "[shuotts serve] POST /v1/audio/speech stream=true fmt={fmt} voice={voice} chunks={n_chunks} dur={dur_s:.2}s ttfa={:.1}ms total={total_ms:.1}ms ({:.1}x RT)",
            ttfa_ms.unwrap_or(0.0),
            if total_ms > 0.0 { dur_s * 1000.0 / total_ms } else { 0.0 }
        );
        return Ok(());
    }

    // Non-streaming buffered mode (`Content-Length` exact WAV or PCM)
    let mut full_pcm = Vec::new();
    let pause_f32 = vec![0.0f32; SR * 120 / 1000];
    let mut emitted_any = false;
    for sent in &sents {
        if sent.trim().is_empty() {
            continue;
        }
        let (piece, ps) = engine.synth_sentence(sent, &voice, speed, None, None, None)?;
        if ps.is_empty() || piece.waveform.is_empty() {
            continue;
        }
        if emitted_any {
            full_pcm.extend_from_slice(&pause_f32);
        }
        full_pcm.extend_from_slice(&piece.waveform);
        emitted_any = true;
    }

    let (content_type, payload) = if fmt == "pcm" {
        (
            "audio/pcm; rate=24000; channels=1; format=s16le",
            encode_pcm16_le(&full_pcm),
        )
    } else {
        let mut wav_buf = Vec::with_capacity(44 + full_pcm.len() * 2);
        write_wav_pcm16(&mut wav_buf, &full_pcm).map_err(|e| format!("encode wav: {e}"))?;
        ("audio/wav", wav_buf)
    };
    let total_ms = t_req.elapsed().as_secs_f64() * 1000.0;
    let dur_s = full_pcm.len() as f64 / SR as f64;
    let header = format!(
        "HTTP/1.1 200 OK\r\n\
         Content-Type: {content_type}\r\n\
         Content-Length: {}\r\n\
         Access-Control-Allow-Origin: *\r\n\
         X-ShuoTTS-Sample-Rate: {SR}\r\n\
         X-ShuoTTS-Voice: {voice}\r\n\
         Connection: close\r\n\r\n",
        payload.len()
    );
    stream
        .write_all(header.as_bytes())
        .and_then(|_| stream.write_all(&payload))
        .and_then(|_| stream.flush())
        .map_err(|e| format!("write buffered audio: {e}"))?;
    eprintln!(
        "[shuotts serve] POST /v1/audio/speech stream=false fmt={fmt} voice={voice} dur={dur_s:.2}s total={total_ms:.1}ms ({:.1}x RT)",
        if total_ms > 0.0 { dur_s * 1000.0 / total_ms } else { 0.0 }
    );
    Ok(())
}

/// Start the blocking single-process HTTP/1.1 server on `host:port`.
pub fn run_server(
    engine: &ParadeeV25Engine,
    host: &str,
    port: u16,
    cfg: StreamConfig,
    model_load_ms: f64,
) -> Result<(), String> {
    let addr = format!("{host}:{port}");
    let listener = TcpListener::bind(&addr).map_err(|e| format!("bind {addr}: {e}"))?;
    eprintln!(
        "[shuotts v{}] OpenAI-compatible streaming server listening on http://{addr} (model loaded in {model_load_ms:.1}ms, SR={SR}Hz, first_chunk={}f, chunk={}f)",
        env!("CARGO_PKG_VERSION"),
        cfg.first_chunk_frames,
        cfg.chunk_frames
    );
    eprintln!("  GET  http://{addr}/health");
    eprintln!("  GET  http://{addr}/v1/models");
    eprintln!("  POST http://{addr}/v1/audio/speech");

    for incoming in listener.incoming() {
        let mut stream = match incoming {
            Ok(s) => s,
            Err(e) => {
                eprintln!("[shuotts serve] accept error: {e}");
                continue;
            }
        };
        let req = match read_http_request(&stream) {
            Ok(Some(r)) => r,
            Ok(None) => continue,
            Err(e) => {
                let _ = write_json(
                    &mut stream,
                    "400 Bad Request",
                    &serde_json::json!({"error": {"message": e}}).to_string(),
                );
                continue;
            }
        };
        let res = match (req.method.as_str(), req.path.as_str()) {
            ("OPTIONS", _) => stream
                .write_all(
                    b"HTTP/1.1 204 No Content\r\n\
                      Access-Control-Allow-Origin: *\r\n\
                      Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n\
                      Access-Control-Allow-Headers: Content-Type, Authorization\r\n\
                      Connection: close\r\n\r\n",
                )
                .map_err(|e| e.to_string()),
            ("GET", "/health") => write_json(
                &mut stream,
                "200 OK",
                &serde_json::json!({
                    "status": "ok",
                    "engine": "shuotts",
                    "version": env!("CARGO_PKG_VERSION"),
                    "sample_rate": SR,
                    "streaming": true
                })
                .to_string(),
            ),
            ("GET", "/v1/models") => write_json(
                &mut stream,
                "200 OK",
                &serde_json::json!({
                    "object": "list",
                    "data": [
                        {"id": "shuotts-v3", "object": "model", "owned_by": "shuotts"},
                        {"id": "tts-1", "object": "model", "owned_by": "shuotts"}
                    ]
                })
                .to_string(),
            ),
            ("POST", "/v1/audio/speech") => handle_speech(engine, &mut stream, &req.body, cfg),
            _ => write_json(
                &mut stream,
                "404 Not Found",
                r#"{"error":{"message":"not found; use POST /v1/audio/speech or GET /health"}}"#,
            ),
        };
        if let Err(e) = res {
            eprintln!("[shuotts serve] request {} {} error: {e}", req.method, req.path);
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn voice_router_handles_explicit_and_openai_aliases() {
        assert_eq!(resolve_voice(Some("zh"), "hello"), "zh");
        assert_eq!(resolve_voice(Some("en"), "你好"), "en");
        assert_eq!(resolve_voice(Some("alloy"), "你好 world"), "zh");
        assert_eq!(resolve_voice(Some("nova"), "Hello world!"), "en");
        assert_eq!(resolve_voice(None, "测试流式延迟"), "zh");
        assert_eq!(resolve_voice(None, "Streaming latency check"), "en");
    }

    #[test]
    fn streaming_wav_header_is_valid_24k_mono_pcm16() {
        let h = streaming_wav_header();
        assert_eq!(&h[0..4], b"RIFF");
        assert_eq!(&h[8..12], b"WAVE");
        assert_eq!(&h[36..40], b"data");
        let sr = u32::from_le_bytes(h[24..28].try_into().unwrap());
        assert_eq!(sr, 24_000);
        let ch = u16::from_le_bytes(h[22..24].try_into().unwrap());
        assert_eq!(ch, 1);
    }
}
