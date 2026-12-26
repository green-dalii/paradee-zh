//! Streaming-friendly SourceFilterHead2 DSP kernel, deterministic P4 excitation noise,
//! silence seam trimmer (`join_pieces`), and 24 kHz 16-bit PCM WAV writer.
//!
//! Zero neural-network framework dependencies; uses O(1) Dirichlet sine sum (eliminating
//! the 36.25 MB `[1, 64, S]` harmonic allocation of ONNX) and in-place `realfft`.

use realfft::num_complex::Complex32;
use realfft::{ComplexToReal, RealFftPlanner, RealToComplex};
use std::f32::consts::PI as PI32;
use std::f64::consts::PI as PI64;
use std::io::Write;
use std::sync::Arc;

pub const SR: usize = 24_000;
pub const FHOP: usize = 300;
pub const FRAME_HOP: usize = 600;
pub const DEFAULT_NOISE_SEED: u64 = 20261115;

const MAIN_NFFT: usize = 600;
const MAIN_HOP: usize = 150;
const MAIN_NB: usize = MAIN_NFFT / 2 + 1; // 301
const BURST_NFFT: usize = 150;
const BURST_HOP: usize = 75;
const BURST_NB: usize = BURST_NFFT / 2 + 1; // 76
const K_HARM: usize = 64;
const C_BANDS: usize = 8;
const G_MAIN: usize = 80;
const G_BURST: usize = 24;

// Seam-joining constants matching `scripts/paradee_zh.py` (v1.2.1 contract)
const EDGE_HEAD_KEEP_MS: usize = 50;
const EDGE_TAIL_KEEP_MS: usize = 120;
const PAUSE_SEAM_MS: usize = 0;
const PAUSE_SENTENCE_MS: usize = 120;
const SILENCE_DB: f32 = -40.0;
const SILENCE_FRAME: usize = 240; // 10 ms at 24 kHz
const SUSTAIN_FRAMES: usize = 8; // 80 ms sustained speech
const FADE_MS: usize = 5;

#[derive(Clone)]
struct WarpRow {
    i0: usize,
    w0: f32,
    w1: f32,
}

fn build_warp(nb: usize, g: usize) -> Vec<WarpRow> {
    let mel_max = (1.0f64 + (SR as f64 * 0.5) / 700.0).ln();
    let mut rows = Vec::with_capacity(nb);
    for b in 0..nb {
        let f = (SR as f64 * 0.5) * (b as f64) / ((nb - 1) as f64);
        let pos = ((1.0 + f / 700.0).ln() / mel_max) * ((g - 1) as f64);
        let i0 = (pos.floor() as isize).clamp(0, (g - 2) as isize) as usize;
        let w1 = (pos - i0 as f64) as f32;
        rows.push(WarpRow {
            i0,
            w0: 1.0 - w1,
            w1,
        });
    }
    rows
}

fn hann_window(n: usize) -> Vec<f32> {
    (0..n)
        .map(|i| {
            let x = (2.0 * PI64 * i as f64 / n as f64).cos();
            (0.5 * (1.0 - x)) as f32
        })
        .collect()
}

/// Deterministic iid N(0, 1) excitation noise seeded by `(seed, crc32(phonemes), voice_row, speed_ms)`.
/// Pure function of its inputs across platforms (P4 contract).
pub fn excitation_noise(phonemes: &str, voice_row: usize, speed: f32, n_samples: usize, seed: u64) -> Vec<f32> {
    let crc = crc32fast::hash(phonemes.as_bytes()) as u64;
    let spd_ms = (speed * 1000.0).round() as u64;
    let mut state = seed
        .wrapping_mul(0x9E37_79B9_7F4A_7C15)
        ^ crc.wrapping_mul(0xBF58_476D_1CE4_E5B9)
        ^ ((voice_row as u64).wrapping_shl(32) | (spd_ms & 0xFFFF_FFFF));
    if state == 0 {
        state = 0xDEAD_BEEF_CAFE_BABE;
    }

    let next_u64 = |st: &mut u64| -> u64 {
        *st = st.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = *st;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    };

    let mut out = Vec::with_capacity(n_samples);
    let scale = 1.0f64 / ((1u64 << 53) as f64);
    while out.len() < n_samples {
        let u1 = (((next_u64(&mut state) >> 11) as f64) * scale).max(1e-12);
        let u2 = ((next_u64(&mut state) >> 11) as f64) * scale;
        let r = (-2.0 * u1.ln()).sqrt();
        let theta = 2.0 * PI64 * u2;
        out.push((r * theta.cos()) as f32);
        if out.len() < n_samples {
            out.push((r * theta.sin()) as f32);
        }
    }
    out
}

pub struct ParadeeDsp {
    r2c_main: Arc<dyn RealToComplex<f32>>,
    c2r_main: Arc<dyn ComplexToReal<f32>>,
    r2c_burst: Arc<dyn RealToComplex<f32>>,
    c2r_burst: Arc<dyn ComplexToReal<f32>>,
    win_main: Vec<f32>,
    win_main_sq: Vec<f32>,
    win_burst: Vec<f32>,
    win_burst_sq: Vec<f32>,
    warp_main: Vec<WarpRow>,
    warp_burst: Vec<WarpRow>,
    freq_bins: Vec<f32>,
}

impl Default for ParadeeDsp {
    fn default() -> Self {
        Self::new()
    }
}

impl ParadeeDsp {
    pub fn new() -> Self {
        let mut planner = RealFftPlanner::<f32>::new();
        let r2c_main = planner.plan_fft_forward(MAIN_NFFT);
        let c2r_main = planner.plan_fft_inverse(MAIN_NFFT);
        let r2c_burst = planner.plan_fft_forward(BURST_NFFT);
        let c2r_burst = planner.plan_fft_inverse(BURST_NFFT);
        let win_main = hann_window(MAIN_NFFT);
        let win_main_sq = win_main.iter().map(|&w| w * w).collect();
        let win_burst = hann_window(BURST_NFFT);
        let win_burst_sq = win_burst.iter().map(|&w| w * w).collect();
        let warp_main = build_warp(MAIN_NB, G_MAIN);
        let warp_burst = build_warp(BURST_NB, G_BURST);
        let freq_bins = (0..MAIN_NB)
            .map(|b| (SR as f32 * 0.5) * (b as f32) / ((MAIN_NB - 1) as f32))
            .collect();
        Self {
            r2c_main,
            c2r_main,
            r2c_burst,
            c2r_burst,
            win_main,
            win_main_sq,
            win_burst,
            win_burst_sq,
            warp_main,
            warp_burst,
            freq_bins,
        }
    }

    #[inline(always)]
    fn reflect_sample(x: &[f32], pos: isize) -> f32 {
        let len = x.len() as isize;
        let idx = if pos < 0 {
            -pos
        } else if pos >= len {
            2 * len - 2 - pos
        } else {
            pos
        };
        x[idx as usize]
    }

    fn stft(
        r2c: &Arc<dyn RealToComplex<f32>>,
        win: &[f32],
        n_fft: usize,
        hop: usize,
        x: &[f32],
        n_frames: usize,
        in_buf: &mut [f32],
        scratch: &mut [Complex32],
        out: &mut [Complex32],
    ) {
        let nb = n_fft / 2 + 1;
        let pad = (n_fft / 2) as isize;
        let s_len = x.len();
        for t in 0..n_frames {
            let start = (t * hop) as isize - pad;
            if start >= 0 && (start as usize + n_fft) <= s_len {
                let slice = &x[start as usize..start as usize + n_fft];
                for i in 0..n_fft {
                    in_buf[i] = slice[i] * win[i];
                }
            } else {
                for i in 0..n_fft {
                    in_buf[i] = Self::reflect_sample(x, start + i as isize) * win[i];
                }
            }
            let out_slice = &mut out[t * nb..(t + 1) * nb];
            r2c.process_with_scratch(in_buf, out_slice, scratch)
                .expect("r2c fft failed");
        }
    }

    fn istft_add(
        c2r: &Arc<dyn ComplexToReal<f32>>,
        win: &[f32],
        win_sq: &[f32],
        n_fft: usize,
        hop: usize,
        spec: &mut [Complex32],
        n_frames: usize,
        s_len: usize,
        scratch: &mut [Complex32],
        accum: &mut [f32],
    ) {
        let nb = n_fft / 2 + 1;
        let pad = n_fft / 2;
        let full_len = (n_frames - 1) * hop + n_fft;
        let mut y_full = vec![0.0f32; full_len];
        let mut env = vec![0.0f32; full_len];
        let mut time_buf = vec![0.0f32; n_fft];
        let inv_n = 1.0f32 / (n_fft as f32);

        for t in 0..n_frames {
            let frame_spec = &mut spec[t * nb..(t + 1) * nb];
            frame_spec[0].im = 0.0;
            frame_spec[nb - 1].im = 0.0;
            c2r.process_with_scratch(frame_spec, &mut time_buf, scratch)
                .expect("c2r fft failed");
            let base = t * hop;
            for i in 0..n_fft {
                y_full[base + i] += time_buf[i] * inv_n * win[i];
                env[base + i] += win_sq[i];
            }
        }
        for i in 0..s_len {
            let e = env[pad + i].max(1e-8);
            accum[i] += y_full[pad + i] / e;
        }
    }

    /// Synthesize 24 kHz mono float32 waveform from Stage-2 80 Hz neural outputs (`o`, `ob`, `f0`)
    /// and excitation `noise`.
    pub fn synthesize(&self, o: &[f32], ob: &[f32], f0: &[f32], noise: &[f32]) -> Vec<f32> {
        let n = f0.len();
        let s_len = n * FHOP;
        let t_frames = n * 2;
        let t1 = t_frames + 1;
        let tb1 = n * 4 + 1;
        assert_eq!(o.len(), t_frames * (C_BANDS * G_MAIN + 1));
        assert_eq!(ob.len(), (n * 4) * G_BURST);
        assert!(!noise.is_empty());
        let nz_tiled: Vec<f32>;
        let nz: &[f32] = if noise.len() >= s_len {
            &noise[..s_len]
        } else {
            nz_tiled = (0..s_len).map(|i| noise[i % noise.len()]).collect();
            &nz_tiled
        };

        // 1. Frame-rate running phase in f64
        let mut r = vec![0.0f64; n];
        let mut c = vec![0.0f32; n];
        let mut d = vec![0.0f32; n];
        let mut acc = 0.0f64;
        for i in 0..n {
            let ri = (f0[i] as f64) * (FHOP as f64) / (SR as f64);
            r[i] = ri;
            acc += ri;
            c[i] = (acc - acc.floor()) as f32;
        }
        for i in 0..n.saturating_sub(1) {
            d[i] = r[i + 1] as f32;
        }

        // 2. O(1) Dirichlet sine_bank excitation
        let mut e = vec![0.0f32; s_len];
        let mut cyc_buf = vec![0.0f32; s_len];
        let mut uv_mask = vec![0u8; s_len];
        let inv_fhop = 1.0f32 / (FHOP as f32);

        for t in 0..s_len {
            let frame = t / FHOP;
            let f0s = f0[frame];
            if f0s <= 10.0 {
                continue;
            }
            uv_mask[t] = 1;
            let p = (t as f32 + 0.5) * inv_fhop - 0.5;
            let idx = (p.floor() as isize).clamp(0, (n - 1) as isize) as usize;
            let frac = (p - idx as f32).clamp(0.0, 1.0);
            let cyc = c[idx] + frac * d[idx];
            cyc_buf[t] = cyc;

            let k_max = (((11000.0f32 / f0s).ceil() as usize).saturating_sub(1)).min(K_HARM);
            let sum = if k_max == 0 {
                0.0f32
            } else {
                let th = 2.0 * PI64 * (cyc as f64);
                let half = 0.5 * th;
                let sh = half.sin();
                if sh.abs() > 1e-6 {
                    ((half.cos() - ((k_max as f64 + 0.5) * th).cos()) / (2.0 * sh)) as f32
                } else {
                    let mut s = 0.0f64;
                    for k in 1..=k_max {
                        s += (k as f64 * th).sin();
                    }
                    s as f32
                }
            };
            e[t] = sum * 0.1;
        }

        // 3. Main STFT with single reusable tmp buffer for the 4 modulated noise channels
        let mut r2c_scratch = self.r2c_main.make_scratch_vec();
        let mut c2r_scratch = self.c2r_main.make_scratch_vec();
        let mut in_buf = vec![0.0f32; MAIN_NFFT];

        let mut spec_e = vec![Complex32::new(0.0, 0.0); t1 * MAIN_NB];
        let mut spec_nz = vec![Complex32::new(0.0, 0.0); t1 * MAIN_NB];
        let mut spec_tmp = vec![Complex32::new(0.0, 0.0); t1 * MAIN_NB];

        Self::stft(&self.r2c_main, &self.win_main, MAIN_NFFT, MAIN_HOP, &e, t1, &mut in_buf, &mut r2c_scratch, &mut spec_e);
        Self::stft(&self.r2c_main, &self.win_main, MAIN_NFFT, MAIN_HOP, nz, t1, &mut in_buf, &mut r2c_scratch, &mut spec_nz);

        let stride_o = C_BANDS * G_MAIN + 1;
        let two_pi = 2.0f32 * PI32;
        for m in 0..4 {
            let harm = if m < 2 { 1.0f32 } else { 2.0f32 };
            let use_sin = (m % 2) == 1;
            for t in 0..s_len {
                if uv_mask[t] == 0 {
                    e[t] = 0.0;
                } else {
                    let ang = two_pi * harm * cyc_buf[t];
                    e[t] = nz[t] * if use_sin { ang.sin() } else { ang.cos() };
                }
            }
            Self::stft(&self.r2c_main, &self.win_main, MAIN_NFFT, MAIN_HOP, &e, t1, &mut in_buf, &mut r2c_scratch, &mut spec_tmp);
            let ch_off = (4 + m) * G_MAIN;
            for t in 0..t1 {
                let src_t = t.min(t_frames - 1);
                let o_row = &o[src_t * stride_o + ch_off..src_t * stride_o + ch_off + G_MAIN];
                let base = t * MAIN_NB;
                for b in 0..MAIN_NB {
                    let wr = &self.warp_main[b];
                    let gm = o_row[wr.i0] * wr.w0 + o_row[wr.i0 + 1] * wr.w1;
                    let idx = base + b;
                    spec_nz[idx].re += gm * spec_tmp[idx].re;
                    spec_nz[idx].im += gm * spec_tmp[idx].im;
                }
            }
        }
        drop(spec_tmp);
        drop(e);
        drop(cyc_buf);
        drop(uv_mask);

        // 4. Filter synthesis in-place into spec_e
        for t in 0..t1 {
            let src_t = t.min(t_frames - 1);
            let o_row = &o[src_t * stride_o..(src_t + 1) * stride_o];
            let f0_val = if t < t_frames { f0[t / 2] } else { f0[n - 1] }.max(60.0);
            let shift_factor = (2.0 * PI32 / f0_val) * (0.5 * o_row[stride_o - 1].tanh());

            let base = t * MAIN_NB;
            for b in 0..MAIN_NB {
                let wr = &self.warp_main[b];
                let i0 = wr.i0;
                let w0 = wr.w0;
                let w1 = wr.w1;

                let g0 = o_row[i0] * w0 + o_row[i0 + 1] * w1;
                let g1 = o_row[G_MAIN + i0] * w0 + o_row[G_MAIN + i0 + 1] * w1;
                let g2 = o_row[2 * G_MAIN + i0] * w0 + o_row[2 * G_MAIN + i0 + 1] * w1;
                let g3 = o_row[3 * G_MAIN + i0] * w0 + o_row[3 * G_MAIN + i0 + 1] * w1;

                let gh = g0.min(6.0).exp();
                let gn = g3.min(6.0).exp();
                let inv_um = 1.0 / (g1 * g1 + g2 * g2).sqrt().max(1e-4);
                let ur = g1 * inv_um;
                let ui = g2 * inv_um;

                let ang = self.freq_bins[b] * shift_factor;
                let (sa, ca) = ang.sin_cos();
                let hr = gh * (ur * ca - ui * sa);
                let hi = gh * (ur * sa + ui * ca);

                let idx = base + b;
                let er = spec_e[idx].re;
                let ei = spec_e[idx].im;
                let nr = spec_nz[idx].re;
                let ni = spec_nz[idx].im;

                spec_e[idx] = Complex32::new(er * hr - ei * hi + nr * gn, er * hi + ei * hr + ni * gn);
            }
        }
        drop(spec_nz);

        let mut y = vec![0.0f32; s_len];
        Self::istft_add(
            &self.c2r_main,
            &self.win_main,
            &self.win_main_sq,
            MAIN_NFFT,
            MAIN_HOP,
            &mut spec_e,
            t1,
            s_len,
            &mut c2r_scratch,
            &mut y,
        );
        drop(spec_e);

        // 5. Burst path (n_fft=150, hop=75) on flipped noise
        let nz_flip: Vec<f32> = nz.iter().rev().copied().collect();
        let mut r2c_b_scratch = self.r2c_burst.make_scratch_vec();
        let mut c2r_b_scratch = self.c2r_burst.make_scratch_vec();
        let mut in_b = vec![0.0f32; BURST_NFFT];
        let mut spec_b = vec![Complex32::new(0.0, 0.0); tb1 * BURST_NB];

        Self::stft(&self.r2c_burst, &self.win_burst, BURST_NFFT, BURST_HOP, &nz_flip, tb1, &mut in_b, &mut r2c_b_scratch, &mut spec_b);
        let n_ob = n * 4;
        for t in 0..tb1 {
            let src_t = t.min(n_ob - 1);
            let ob_row = &ob[src_t * G_BURST..(src_t + 1) * G_BURST];
            let base = t * BURST_NB;
            for b in 0..BURST_NB {
                let wr = &self.warp_burst[b];
                let val = (ob_row[wr.i0] * wr.w0 + ob_row[wr.i0 + 1] * wr.w1).min(6.0).exp();
                spec_b[base + b] *= val;
            }
        }
        Self::istft_add(
            &self.c2r_burst,
            &self.win_burst,
            &self.win_burst_sq,
            BURST_NFFT,
            BURST_HOP,
            &mut spec_b,
            tb1,
            s_len,
            &mut c2r_b_scratch,
            &mut y,
        );

        y
    }
}

/// Stateful streaming piece joiner matching `scripts/paradee_zh.py::_join_piece` (v1.2.1 contract).
///
/// Trims ONLY inner dead-air edges (first onset and last tail are never touched), carries
/// `peak_seen` across pieces of the same request, and appends the configured seam/sentence pause.
pub struct PieceJoiner {
    peak_seen: f32,
}

impl Default for PieceJoiner {
    fn default() -> Self {
        Self::new()
    }
}

impl PieceJoiner {
    pub fn new() -> Self {
        Self { peak_seen: 0.0 }
    }

    /// Process one piece and return `(joined_samples, head_cut_samples)`.
    pub fn push(
        &mut self,
        wave: &[f32],
        is_first: bool,
        is_last: bool,
        last_of_sentence: bool,
    ) -> (Vec<f32>, usize) {
        let peak = wave.iter().map(|v| v.abs()).fold(0.0f32, f32::max);
        let ref_peak = peak.max(self.peak_seen);
        self.peak_seen = ref_peak;
        if is_first && is_last {
            return (wave.to_vec(), 0);
        }

        let fade_samples = SR * FADE_MS / 1000;
        let head_keep = SR * EDGE_HEAD_KEEP_MS / 1000;
        let tail_keep = SR * EDGE_TAIL_KEEP_MS / 1000;
        let thresh_scale = 10.0f32.powf(SILENCE_DB / 20.0);

        let n_frames = wave.len() / SILENCE_FRAME;
        let mut active = vec![false; n_frames];
        if ref_peak > 0.0 {
            let thr = ref_peak * thresh_scale;
            for f in 0..n_frames {
                let sl = &wave[f * SILENCE_FRAME..(f + 1) * SILENCE_FRAME];
                let rms = (sl.iter().map(|&v| v * v).sum::<f32>() / SILENCE_FRAME as f32).sqrt();
                active[f] = rms >= thr;
            }
        }
        let first_act = find_sustained_first(&active, SUSTAIN_FRAMES);
        let last_act = find_sustained_last(&active, SUSTAIN_FRAMES);

        let start = if is_first {
            0
        } else if let Some(f) = first_act {
            (f * SILENCE_FRAME).saturating_sub(head_keep)
        } else {
            0
        };
        let end = if is_last {
            wave.len()
        } else if let Some(f) = last_act {
            ((f + 1) * SILENCE_FRAME + tail_keep).min(wave.len())
        } else {
            wave.len()
        };

        let (mut slice, head_cut) = if start < end {
            (wave[start..end].to_vec(), start)
        } else {
            (wave.to_vec(), 0)
        };

        // Cosine fades at cut edges to eliminate clicks
        if !is_first && start > 0 && slice.len() > fade_samples {
            for i in 0..fade_samples {
                let g = 0.5 * (1.0 - (PI32 * i as f32 / fade_samples as f32).cos());
                slice[i] *= g;
            }
        }
        if !is_last && end < wave.len() && slice.len() > fade_samples {
            let len = slice.len();
            for i in 0..fade_samples {
                let g = 0.5 * (1.0 - (PI32 * i as f32 / fade_samples as f32).cos());
                slice[len - 1 - i] *= g;
            }
        }

        if !is_last {
            let pause_ms = if last_of_sentence { PAUSE_SENTENCE_MS } else { PAUSE_SEAM_MS };
            if pause_ms > 0 {
                slice.resize(slice.len() + SR * pause_ms / 1000, 0.0);
            }
        }
        (slice, head_cut)
    }
}

/// Join multiple synthesized chunks/sentences while trimming ONLY inner dead-air edges,
/// returning `(joined_waveform, per_piece_time_shifts_sec)` for timestamp alignment.
pub fn join_pieces_with_shifts(pieces: &[(Vec<f32>, bool)]) -> (Vec<f32>, Vec<f64>) {
    if pieces.is_empty() {
        return (Vec::new(), Vec::new());
    }
    let mut joiner = PieceJoiner::new();
    let mut out = Vec::new();
    let mut shifts = Vec::with_capacity(pieces.len());
    let mut offset_sec = 0.0f64;
    let n = pieces.len();
    for (idx, (wave, last_of_sentence)) in pieces.iter().enumerate() {
        let (part, head_cut) = joiner.push(wave, idx == 0, idx + 1 == n, *last_of_sentence);
        shifts.push(offset_sec - (head_cut as f64) / (SR as f64));
        offset_sec += (part.len() as f64) / (SR as f64);
        out.extend_from_slice(&part);
    }
    (out, shifts)
}

/// Join multiple synthesized chunks/sentences while trimming ONLY inner dead-air edges
/// (preserving first onset and last tail, matching `scripts/paradee_zh.py::_join_piece`).
pub fn join_pieces(pieces: &[(Vec<f32>, bool)]) -> Vec<f32> {
    join_pieces_with_shifts(pieces).0
}

/// Convert float32 [-1, 1] samples into little-endian 16-bit signed PCM bytes.
pub fn encode_pcm16_le(samples: &[f32]) -> Vec<u8> {
    let mut buf = Vec::with_capacity(samples.len() * 2);
    for &s in samples {
        let q = (s.clamp(-1.0, 1.0) * 32767.0) as i16;
        buf.extend_from_slice(&q.to_le_bytes());
    }
    buf
}

fn find_sustained_first(active: &[bool], k: usize) -> Option<usize> {
    let mut run = 0usize;
    for (i, &a) in active.iter().enumerate() {
        if a {
            run += 1;
            if run >= k {
                return Some(i + 1 - k);
            }
        } else {
            run = 0;
        }
    }
    active.iter().position(|&a| a)
}

fn find_sustained_last(active: &[bool], k: usize) -> Option<usize> {
    let mut run = 0usize;
    for (i, &a) in active.iter().enumerate().rev() {
        if a {
            run += 1;
            if run >= k {
                return Some(i + k - 1);
            }
        } else {
            run = 0;
        }
    }
    active.iter().rposition(|&a| a)
}

/// Exact `charactr/vocos-mel-24khz` iSTFT head (`n_fft=1024, hop=256, Hann(1024), center=True`)
/// using in-place `realfft`. Input `head_out` is row-major `[T, 1026]` (`mag[0..513], phase[0..513]`).
pub struct VocosIstft {
    c2r: Arc<dyn ComplexToReal<f32>>,
    win: Vec<f32>,
    win_sq: Vec<f32>,
    n_fft: usize,
    hop: usize,
}

impl Default for VocosIstft {
    fn default() -> Self {
        Self::new(1024, 256)
    }
}

impl VocosIstft {
    pub fn new(n_fft: usize, hop: usize) -> Self {
        let mut planner = RealFftPlanner::<f32>::new();
        let c2r = planner.plan_fft_inverse(n_fft);
        let win = hann_window(n_fft);
        let win_sq = win.iter().map(|&w| w * w).collect();
        Self {
            c2r,
            win,
            win_sq,
            n_fft,
            hop,
        }
    }

    /// Reconstruct 24 kHz mono waveform from Vocos `head.out` logits `[T, n_fft + 2]`.
    pub fn istft_from_head(&self, head_out: &[f32], n_frames: usize) -> Vec<f32> {
        let nb = self.n_fft / 2 + 1;
        let stride = nb * 2;
        assert_eq!(head_out.len(), n_frames * stride);
        if n_frames <= 1 {
            return Vec::new();
        }
        let pad = self.n_fft / 2;
        let full_len = (n_frames - 1) * self.hop + self.n_fft;
        let out_len = full_len - 2 * pad;
        let mut y_full = vec![0.0f32; full_len];
        let mut env = vec![0.0f32; full_len];
        let mut spec = vec![Complex32::new(0.0, 0.0); nb];
        let mut time_buf = vec![0.0f32; self.n_fft];
        let mut scratch = self.c2r.make_scratch_vec();
        let inv_n = 1.0f32 / (self.n_fft as f32);

        for t in 0..n_frames {
            let row = &head_out[t * stride..(t + 1) * stride];
            let mags = &row[..nb];
            let phases = &row[nb..];
            for b in 0..nb {
                let mag = mags[b].exp().min(100.0);
                let (s, c) = phases[b].sin_cos();
                spec[b] = Complex32::new(mag * c, mag * s);
            }
            // realfft requires strictly zero imaginary part on DC & Nyquist
            spec[0].im = 0.0;
            spec[nb - 1].im = 0.0;
            self.c2r
                .process_with_scratch(&mut spec, &mut time_buf, &mut scratch)
                .expect("vocos c2r fft failed");
            let base = t * self.hop;
            for i in 0..self.n_fft {
                y_full[base + i] += time_buf[i] * inv_n * self.win[i];
                env[base + i] += self.win_sq[i];
            }
        }
        let mut out = vec![0.0f32; out_len];
        for i in 0..out_len {
            out[i] = y_full[pad + i] / env[pad + i].max(1e-8);
        }
        out
    }
}

/// Write mono 24 kHz 16-bit PCM WAV to any `Write`.
pub fn write_wav_pcm16<W: Write>(mut w: W, samples: &[f32]) -> std::io::Result<()> {
    let data_bytes = (samples.len() * 2) as u32;
    let riff_size = 36 + data_bytes;
    w.write_all(b"RIFF")?;
    w.write_all(&riff_size.to_le_bytes())?;
    w.write_all(b"WAVE")?;
    w.write_all(b"fmt ")?;
    w.write_all(&16u32.to_le_bytes())?; // PCM chunk size
    w.write_all(&1u16.to_le_bytes())?; // PCM format
    w.write_all(&1u16.to_le_bytes())?; // mono
    w.write_all(&(SR as u32).to_le_bytes())?;
    w.write_all(&((SR * 2) as u32).to_le_bytes())?; // byte rate
    w.write_all(&2u16.to_le_bytes())?; // block align
    w.write_all(&16u16.to_le_bytes())?; // bits per sample
    w.write_all(b"data")?;
    w.write_all(&data_bytes.to_le_bytes())?;
    let mut buf = Vec::with_capacity(samples.len() * 2);
    for &s in samples {
        let q = (s.clamp(-1.0, 1.0) * 32767.0) as i16;
        buf.extend_from_slice(&q.to_le_bytes());
    }
    w.write_all(&buf)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_excitation_noise_deterministic() {
        let a = excitation_noise("ni3 hao3", 1, 1.0, 4800, DEFAULT_NOISE_SEED);
        let b = excitation_noise("ni3 hao3", 1, 1.0, 4800, DEFAULT_NOISE_SEED);
        let c = excitation_noise("ni3 hao3", 0, 1.0, 4800, DEFAULT_NOISE_SEED);
        assert_eq!(a, b);
        assert_ne!(a, c);
        let mean: f32 = a.iter().sum::<f32>() / a.len() as f32;
        let var: f32 = a.iter().map(|v| (v - mean).powi(2)).sum::<f32>() / a.len() as f32;
        assert!(mean.abs() < 0.08, "mean={mean}");
        assert!((var - 1.0).abs() < 0.15, "var={var}");
    }
}
