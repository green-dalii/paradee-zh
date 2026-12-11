use crate::nn::*;
use crate::p8m::P8mFile;
use paradee_dsp::{excitation_noise, ParadeeDsp, DEFAULT_NOISE_SEED, FRAME_HOP};
use std::path::Path;

pub struct SynthPiece {
    pub waveform: Vec<f32>,
    pub durations: Vec<i64>,
}

#[derive(Debug, Clone)]
pub struct WordTimestamp {
    pub text: String,
    pub start: f64,
    pub end: f64,
}

/// Compute approximate per-character (Mandarin) or per-word (English) timestamps from model
/// `durations` (40 Hz frames, 1 frame = 0.025 s), aligned by `shift_sec` from `join_pieces_with_shifts`.
pub fn compute_timestamps(
    sentence: &str,
    durations: &[i64],
    shift_sec: f64,
    is_zh: bool,
) -> Vec<WordTimestamp> {
    if durations.is_empty() {
        return Vec::new();
    }
    let core = if durations.len() > 2 {
        &durations[1..durations.len() - 1]
    } else {
        durations
    };
    let total_frames = (core.iter().sum::<i64>() as f64).max(1.0);
    let step = (FRAME_HOP as f64) / (paradee_dsp::SR as f64); // 0.025 s/frame
    let lead_pad = if durations.len() > 2 {
        (durations[0] as f64) * step
    } else {
        0.0
    };
    let units: Vec<String> = if is_zh {
        sentence
            .chars()
            .filter(|c| !c.is_whitespace())
            .map(|c| c.to_string())
            .collect()
    } else {
        sentence
            .split_whitespace()
            .map(|w| w.to_string())
            .collect()
    };
    if units.is_empty() {
        return Vec::new();
    }
    let per = total_frames / (units.len() as f64);
    let base = if is_zh { shift_sec } else { shift_sec + lead_pad };
    units
        .into_iter()
        .enumerate()
        .map(|(k, text)| WordTimestamp {
            text,
            start: (base + (k as f64) * per * step).max(0.0),
            end: (base + ((k + 1) as f64) * per * step).max(0.0),
        })
        .collect()
}

pub struct ParadeeEngine {
    pub p8m: P8mFile,
    pub backend: BlasBackend,
    pub dsp: ParadeeDsp,
    pub noise_seed: u64,
}

impl ParadeeEngine {
    pub fn open(path: &Path) -> Result<Self, String> {
        #[cfg(target_os = "macos")]
        let backend = BlasBackend::Accelerate;
        #[cfg(not(target_os = "macos"))]
        let backend = BlasBackend::MatrixMultiply;
        Self::open_with_backend(path, backend)
    }

    pub fn open_with_backend(path: &Path, backend: BlasBackend) -> Result<Self, String> {
        let p8m = P8mFile::open(path)?;
        Ok(Self {
            p8m,
            backend,
            dsp: ParadeeDsp::new(),
            noise_seed: DEFAULT_NOISE_SEED,
        })
    }

    pub fn from_bytes(bytes: Vec<u8>) -> Result<Self, String> {
        #[cfg(target_os = "macos")]
        let backend = BlasBackend::Accelerate;
        #[cfg(not(target_os = "macos"))]
        let backend = BlasBackend::MatrixMultiply;
        Self::from_bytes_with_backend(bytes, backend)
    }

    pub fn from_bytes_with_backend(bytes: Vec<u8>, backend: BlasBackend) -> Result<Self, String> {
        let p8m = P8mFile::from_bytes(bytes)?;
        Ok(Self {
            p8m,
            backend,
            dsp: ParadeeDsp::new(),
            noise_seed: DEFAULT_NOISE_SEED,
        })
    }

    fn run_albert(&self, sc: &mut Scratch, ids: &[i64]) -> Vec<f32> {
        let t = ids.len();
        let emb_dim = 128;
        let hid = 256;
        let heads = 4;
        let head_dim = hid / heads;
        let inv_sqrt_hd = 1.0 / (head_dim as f32).sqrt();

        let tt0 = &self.p8m.f32_slice("ts.bert.embeddings.token_type_embeddings.weight")[0..emb_dim];
        let mut emb = vec![0.0f32; t * emb_dim];
        for pos in 0..t {
            let row = &mut emb[pos * emb_dim..(pos + 1) * emb_dim];
            self.p8m.embed_row("ts.bert.embeddings.word_embeddings.weight", ids[pos] as usize, row, false);
            self.p8m.embed_row("ts.bert.embeddings.position_embeddings.weight", pos, row, true);
            for j in 0..emb_dim {
                row[j] += tt0[j];
            }
        }
        layer_norm_inplace(
            &mut emb,
            t,
            emb_dim,
            self.p8m.f32_slice("ts.bert.embeddings.LayerNorm.weight"),
            self.p8m.f32_slice("ts.bert.embeddings.LayerNorm.bias"),
            1e-12,
        );

        let mut x = linear(
            &self.p8m,
            sc,
            &emb,
            t,
            "ts.bert.encoder.embedding_hidden_mapping_in.weight",
            Some("ts.bert.encoder.embedding_hidden_mapping_in.bias"),
        );

        let lp = "ts.bert.encoder.albert_layer_groups.0.albert_layers.0";
        let att_ln_w = self.p8m.f32_slice(&format!("{lp}.attention.LayerNorm.weight"));
        let att_ln_b = self.p8m.f32_slice(&format!("{lp}.attention.LayerNorm.bias"));
        let full_ln_w = self.p8m.f32_slice(&format!("{lp}.full_layer_layer_norm.weight"));
        let full_ln_b = self.p8m.f32_slice(&format!("{lp}.full_layer_layer_norm.bias"));

        let mut attn_out = vec![0.0f32; t * hid];
        let mut scores = vec![0.0f32; t * t];

        for _ in 0..6 {
            let q = linear(&self.p8m, sc, &x, t, &format!("{lp}.attention.query.weight"), Some(&format!("{lp}.attention.query.bias")));
            let k = linear(&self.p8m, sc, &x, t, &format!("{lp}.attention.key.weight"), Some(&format!("{lp}.attention.key.bias")));
            let v = linear(&self.p8m, sc, &x, t, &format!("{lp}.attention.value.weight"), Some(&format!("{lp}.attention.value.bias")));

            attn_out.fill(0.0);
            for h in 0..heads {
                let h_off = h * head_dim;
                for i in 0..t {
                    let qi = &q[i * hid + h_off..i * hid + h_off + head_dim];
                    let mut max_s = f32::NEG_INFINITY;
                    let s_row = &mut scores[i * t..(i + 1) * t];
                    for j in 0..t {
                        let kj = &k[j * hid + h_off..j * hid + h_off + head_dim];
                        let mut dot = 0.0f32;
                        for d in 0..head_dim {
                            dot += qi[d] * kj[d];
                        }
                        let val = dot * inv_sqrt_hd;
                        s_row[j] = val;
                        if val > max_s {
                            max_s = val;
                        }
                    }
                    let mut sum_exp = 0.0f32;
                    for j in 0..t {
                        let e = (s_row[j] - max_s).exp();
                        s_row[j] = e;
                        sum_exp += e;
                    }
                    let inv_sum = 1.0 / sum_exp;
                    let oi = &mut attn_out[i * hid + h_off..i * hid + h_off + head_dim];
                    for j in 0..t {
                        let w = s_row[j] * inv_sum;
                        let vj = &v[j * hid + h_off..j * hid + h_off + head_dim];
                        for d in 0..head_dim {
                            oi[d] += w * vj[d];
                        }
                    }
                }
            }

            let dense = linear(&self.p8m, sc, &attn_out, t, &format!("{lp}.attention.dense.weight"), Some(&format!("{lp}.attention.dense.bias")));
            for i in 0..x.len() {
                x[i] += dense[i];
            }
            layer_norm_inplace(&mut x, t, hid, att_ln_w, att_ln_b, 1e-12);

            let mut ffn = linear(&self.p8m, sc, &x, t, &format!("{lp}.ffn.weight"), Some(&format!("{lp}.ffn.bias")));
            for v in ffn.iter_mut() {
                *v = gelu_new(*v);
            }
            let ffn_out = linear(&self.p8m, sc, &ffn, t, &format!("{lp}.ffn_output.weight"), Some(&format!("{lp}.ffn_output.bias")));
            for i in 0..x.len() {
                x[i] += ffn_out[i];
            }
            layer_norm_inplace(&mut x, t, hid, full_ln_w, full_ln_b, 1e-12);
        }
        x
    }

    pub fn run_text_dur(&self, ids: &[i64], speed: f32, voice_row: usize) -> (Vec<f32>, Vec<f32>, Vec<i64>) {
        let mut sc = Scratch::new(self.backend);
        let t = ids.len();
        let s_t = &self.p8m.f32_slice("ts.style")[voice_row * 32..(voice_row + 1) * 32];

        let bert = self.run_albert(&mut sc, ids);
        let d_en = linear(&self.p8m, &mut sc, &bert, t, "ts.bert_encoder.weight", Some("ts.bert_encoder.bias"));

        let append_style = |feat: &[f32]| -> Vec<f32> {
            let mut y = vec![0.0f32; t * 224];
            for pos in 0..t {
                y[pos * 224..pos * 224 + 192].copy_from_slice(&feat[pos * 192..(pos + 1) * 192]);
                y[pos * 224 + 192..(pos + 1) * 224].copy_from_slice(s_t);
            }
            y
        };
        let mut d_t = append_style(&d_en);
        for layer in 0..3 {
            let lstm_idx = layer * 2;
            let norm_idx = layer * 2 + 1;
            let mut h = bilstm(
                &self.p8m,
                &mut sc,
                &d_t,
                t,
                224,
                &format!("ts.predictor.text_encoder.lstms.{lstm_idx}"),
            );
            ada_layer_norm_inplace(
                &self.p8m,
                &mut sc,
                &mut h,
                t,
                192,
                s_t,
                &format!("ts.predictor.text_encoder.lstms.{norm_idx}"),
            );
            d_t = append_style(&h);
        }

        let dur_h = bilstm(&self.p8m, &mut sc, &d_t, t, 224, "ts.predictor.lstm");
        let dur_logits = linear(
            &self.p8m,
            &mut sc,
            &dur_h,
            t,
            "ts.predictor.duration_proj.linear_layer.weight",
            Some("ts.predictor.duration_proj.linear_layer.bias"),
        );
        let mut durations = Vec::with_capacity(t);
        for pos in 0..t {
            let mut s = 0.0f32;
            for j in 0..50 {
                s += sigmoid(dur_logits[pos * 50 + j]);
            }
            let n = (s / speed).round_ties_even().max(1.0) as i64;
            durations.push(n);
        }

        let mut te = vec![0.0f32; t * 192];
        for pos in 0..t {
            self.p8m.embed_row(
                "ts.text_encoder.embedding.weight",
                ids[pos] as usize,
                &mut te[pos * 192..(pos + 1) * 192],
                false,
            );
        }
        let mut h = transpose_2d(&te, t, 192);
        for layer in 0..3 {
            let (mut c_out, _) = conv1d(
                &self.p8m,
                &mut sc,
                &h,
                192,
                t,
                &format!("ts.text_encoder.cnn.{layer}.0.weight"),
                Some(&format!("ts.text_encoder.cnn.{layer}.0.bias")),
                5,
                1,
                2,
            );
            layer_norm_ch_first_inplace(
                &mut c_out,
                192,
                t,
                self.p8m.f32_slice(&format!("ts.text_encoder.cnn.{layer}.1.gamma")),
                self.p8m.f32_slice(&format!("ts.text_encoder.cnn.{layer}.1.beta")),
                1e-5,
            );
            leaky_relu_inplace(&mut c_out, 0.2);
            h = c_out;
        }
        let h_t = transpose_2d(&h, 192, t);
        let lstm_out = bilstm(&self.p8m, &mut sc, &h_t, t, 192, "ts.text_encoder.lstm");
        let mut p1 = linear(&self.p8m, &mut sc, &lstm_out, t, "ts.asr_proj.0.weight", Some("ts.asr_proj.0.bias"));
        for v in p1.iter_mut() {
            *v = gelu_exact(*v);
        }
        let p2 = linear(&self.p8m, &mut sc, &p1, t, "ts.asr_proj.2.weight", Some("ts.asr_proj.2.bias"));

        (transpose_2d(&d_t, t, 224), transpose_2d(&p2, t, 512), durations)
    }

    pub fn run_acoustic_dec(
        &self,
        d_aln: &[f32],
        asr_aln: &[f32],
        f_len: usize,
        voice_row: usize,
    ) -> (Vec<f32>, Vec<f32>, Vec<f32>) {
        let mut sc = Scratch::new(self.backend);
        let s_t = &self.p8m.f32_slice("ts.style")[voice_row * 32..(voice_row + 1) * 32];
        let s_v = &self.p8m.f32_slice("vd.style")[voice_row * 16..(voice_row + 1) * 16];

        let d_t = transpose_2d(d_aln, 224, f_len);
        let shared = bilstm(&self.p8m, &mut sc, &d_t, f_len, 224, "ts.predictor.shared");
        let shared_ch = transpose_2d(&shared, f_len, 192);

        let (f0_h, l0) = adain_resblk1d(&self.p8m, &mut sc, &shared_ch, 192, 192, f_len, s_t, false, "ts.predictor.F0.0");
        let (f0_h, l1) = adain_resblk1d(&self.p8m, &mut sc, &f0_h, 192, 96, l0, s_t, true, "ts.predictor.F0.1");
        let (f0_h, l2) = adain_resblk1d(&self.p8m, &mut sc, &f0_h, 96, 96, l1, s_t, false, "ts.predictor.F0.2");
        let (f0, n_f0) = conv1d(&self.p8m, &mut sc, &f0_h, 96, l2, "ts.predictor.F0_proj.weight", Some("ts.predictor.F0_proj.bias"), 1, 1, 0);

        let (n_h, l0) = adain_resblk1d(&self.p8m, &mut sc, &shared_ch, 192, 192, f_len, s_t, false, "ts.predictor.N.0");
        let (n_h, l1) = adain_resblk1d(&self.p8m, &mut sc, &n_h, 192, 96, l0, s_t, true, "ts.predictor.N.1");
        let (n_h, l2) = adain_resblk1d(&self.p8m, &mut sc, &n_h, 96, 96, l1, s_t, false, "ts.predictor.N.2");
        let (n_curve, _) = conv1d(&self.p8m, &mut sc, &n_h, 96, l2, "ts.predictor.N_proj.weight", Some("ts.predictor.N_proj.bias"), 1, 1, 0);

        let (f0_c, _) = conv1d(&self.p8m, &mut sc, &f0, 1, n_f0, "vd.F0_conv.weight", Some("vd.F0_conv.bias"), 3, 2, 1);
        let (nn_c, _) = conv1d(&self.p8m, &mut sc, &n_curve, 1, n_f0, "vd.N_conv.weight", Some("vd.N_conv.bias"), 3, 2, 1);
        let enc_in = concat_ch_first(&[asr_aln, &f0_c, &nn_c]);
        let (mut x, mut cur_l) = adain_resblk1d(&self.p8m, &mut sc, &enc_in, 514, 256, f_len, s_v, false, "vd.encode");
        let (asr_res, _) = conv1d(&self.p8m, &mut sc, asr_aln, 512, f_len, "vd.asr_res.0.weight", Some("vd.asr_res.0.bias"), 1, 1, 0);

        for i in 0..4 {
            let upsample = i == 3;
            let dim_out = if upsample { 128 } else { 256 };
            let dec_in = concat_ch_first(&[&x, &asr_res, &f0_c, &nn_c]);
            let (nx, nl) = adain_resblk1d(
                &self.p8m,
                &mut sc,
                &dec_in,
                322,
                dim_out,
                cur_l,
                s_v,
                upsample,
                &format!("vd.decode.{i}"),
            );
            x = nx;
            cur_l = nl;
        }

        let (mut z, _) = conv1d(&self.p8m, &mut sc, &x, 128, cur_l, "vd.head.inp.weight", Some("vd.head.inp.bias"), 7, 1, 3);
        layer_norm_ch_first_inplace(
            &mut z,
            160,
            cur_l,
            self.p8m.f32_slice("vd.head.norm0.weight"),
            self.p8m.f32_slice("vd.head.norm0.bias"),
            1e-5,
        );

        for b in 0..4 {
            let bp = format!("vd.head.blocks.{b}");
            let dw = conv1d_dw(&self.p8m, &mut sc, &z, 160, cur_l, &format!("{bp}.dw.weight"), &format!("{bp}.dw.bias"), 7);
            let mut h = transpose_2d(&dw, 160, cur_l);
            layer_norm_inplace(
                &mut h,
                cur_l,
                160,
                self.p8m.f32_slice(&format!("{bp}.norm.weight")),
                self.p8m.f32_slice(&format!("{bp}.norm.bias")),
                1e-5,
            );
            let mut h = linear(&self.p8m, &mut sc, &h, cur_l, &format!("{bp}.pw1.weight"), Some(&format!("{bp}.pw1.bias")));
            for v in h.iter_mut() {
                *v = gelu_exact(*v);
            }
            let h = linear(&self.p8m, &mut sc, &h, cur_l, &format!("{bp}.pw2.weight"), Some(&format!("{bp}.pw2.bias")));
            let gamma = self.p8m.f32_slice(&format!("{bp}.gamma"));
            for c in 0..160 {
                let g = gamma[c];
                let zc = &mut z[c * cur_l..(c + 1) * cur_l];
                for t in 0..cur_l {
                    zc[t] += g * h[t * 160 + c];
                }
            }
        }

        let mut hn = transpose_2d(&z, 160, cur_l);
        layer_norm_inplace(
            &mut hn,
            cur_l,
            160,
            self.p8m.f32_slice("vd.head.norm1.weight"),
            self.p8m.f32_slice("vd.head.norm1.bias"),
            1e-5,
        );
        let o = linear(&self.p8m, &mut sc, &hn, cur_l, "vd.head.out.weight", Some("vd.head.out.bias"));
        let ob = linear(&self.p8m, &mut sc, &hn, cur_l, "vd.head.out_b.weight", Some("vd.head.out_b.bias"));
        (o, ob, f0)
    }

    /// Synthesize a single phoneme chunk (`len <= 510`, strict OOV assertion).
    pub fn synth_phonemes(&self, phonemes: &str, voice: &str, speed: f32) -> Result<SynthPiece, String> {
        let (voice_row, _) = self.p8m.resolve_voice(voice)?;
        let ids = self.p8m.encode_phonemes(phonemes)?;
        let t_len = ids.len();
        let (d_ch, asr_ch, durations) = self.run_text_dur(&ids, speed, voice_row);
        let (d_aln, f_tot) = repeat_interleave_ch_first(&d_ch, 224, t_len, &durations);
        let (asr_aln, _) = repeat_interleave_ch_first(&asr_ch, 512, t_len, &durations);
        drop(d_ch);
        drop(asr_ch);
        let (o, ob, f0) = self.run_acoustic_dec(&d_aln, &asr_aln, f_tot, voice_row);
        drop(d_aln);
        drop(asr_aln);
        let n_samples = f_tot * FRAME_HOP;
        let noise = excitation_noise(phonemes, voice_row, speed, n_samples, self.noise_seed);
        let waveform = self.dsp.synthesize(&o, &ob, &f0, &noise);
        debug_assert_eq!(waveform.len(), n_samples);
        Ok(SynthPiece { waveform, durations })
    }
}

fn repeat_interleave_ch_first(data: &[f32], channels: usize, t_len: usize, durs: &[i64]) -> (Vec<f32>, usize) {
    let f_total: usize = durs.iter().map(|&d| d as usize).sum();
    let mut out = vec![0.0f32; channels * f_total];
    for c in 0..channels {
        let src = &data[c * t_len..(c + 1) * t_len];
        let dst = &mut out[c * f_total..(c + 1) * f_total];
        let mut pos = 0usize;
        for (t, &rep) in durs.iter().enumerate() {
            let v = src[t];
            let r = rep as usize;
            dst[pos..pos + r].fill(v);
            pos += r;
        }
    }
    (out, f_total)
}
