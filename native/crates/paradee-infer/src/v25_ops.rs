//! Pure-Rust neural primitives for Paradee v2.5 (`P8M2`):
//! RoPE Multi-Head Attention, ConformerTextBlock, ConvNeXt1d, AdaLN-Zero ConvNeXt/RoPE-DiT,
//! and MIT Vocos-24kHz ConvNeXt blocks. Uses `sgemm` (Accelerate BLAS on macOS, `matrixmultiply` elsewhere).

use crate::nn::{sgemm, Scratch};
use crate::p8m2::P8m2File;

/// Branchless SIMD-vectorizable `exp(-u)` for `u >= 0` (Cody-Waite reduction + degree-4 minimax, max err < 3e-7).
#[inline(always)]
fn fast_exp_neg_f32(u: f32) -> f32 {
    let x = -u.min(20.0f32);
    const LOG2E: f32 = 1.4426950408889634;
    const LN2_HI: f32 = 0.693359375;
    const LN2_LO: f32 = -2.12194440e-4;
    let kf = (x * LOG2E).round_ties_even();
    let k = kf as i32;
    let r = (x - kf * LN2_HI) - kf * LN2_LO;
    let p = 1.0f32
        + r * (1.0f32
            + r * (0.5f32
                + r * (0.16666667f32
                    + r * (0.041666668f32 + r * (0.008333334f32 + r * 0.0013888889f32)))));
    let scale = f32::from_bits(((k + 127) as u32) << 23);
    p * scale
}

/// High-accuracy pure-Rust `erf(x)` (Abramowitz & Stegun 7.1.26, max err < 3e-7, zero `libm` calls -> LLVM SIMD vectorized).
#[inline(always)]
fn erf_f32(x: f32) -> f32 {
    let sign = if x < 0.0 { -1.0f32 } else { 1.0f32 };
    let ax = x.abs();
    let t = 1.0f32 / (1.0f32 + 0.3275911f32 * ax);
    let poly = (((((1.061405429f32 * t - 1.453152027f32) * t) + 1.421413741f32) * t
        - 0.284496736f32)
        * t
        + 0.254829592f32)
        * t;
    sign * (1.0f32 - poly * fast_exp_neg_f32(ax * ax))
}

/// Exact PyTorch `F.gelu(x, approximate='none')` (auto-vectorized on NEON / AVX2 / WASM simd128).
#[inline(always)]
pub fn gelu(x: f32) -> f32 {
    0.5f32 * x * (1.0f32 + erf_f32(x * std::f32::consts::FRAC_1_SQRT_2))
}

#[inline(always)]
pub fn silu(x: f32) -> f32 {
    x / (1.0f32 + (-x).exp())
}

/// Transpose `[L, C]` -> `[C, L]`.
pub fn transpose_lc_to_cl(src: &[f32], l: usize, c: usize) -> Vec<f32> {
    let mut dst = vec![0.0f32; c * l];
    for t in 0..l {
        let row = &src[t * c..(t + 1) * c];
        for ch in 0..c {
            dst[ch * l + t] = row[ch];
        }
    }
    dst
}

/// Transpose `[C, L]` -> `[L, C]`.
pub fn transpose_cl_to_lc(src: &[f32], c: usize, l: usize) -> Vec<f32> {
    let mut dst = vec![0.0f32; l * c];
    for ch in 0..c {
        let row = &src[ch * l..(ch + 1) * l];
        for t in 0..l {
            dst[t * c + ch] = row[t];
        }
    }
    dst
}

/// In-place LayerNorm over each row of `[rows, dim]` (`eps = 1e-6`).
pub fn layernorm_inplace(x: &mut [f32], rows: usize, dim: usize, w: Option<&[f32]>, b: Option<&[f32]>, eps: f32) {
    let inv_d = 1.0f32 / (dim as f32);
    for r in 0..rows {
        let row = &mut x[r * dim..(r + 1) * dim];
        let mut mean = 0.0f32;
        for &v in row.iter() {
            mean += v;
        }
        mean *= inv_d;
        let mut var = 0.0f32;
        for &v in row.iter() {
            let d = v - mean;
            var += d * d;
        }
        let inv_std = 1.0f32 / (var * inv_d + eps).sqrt();
        match (w, b) {
            (Some(ws), Some(bs)) => {
                for j in 0..dim {
                    row[j] = (row[j] - mean) * inv_std * ws[j] + bs[j];
                }
            }
            (Some(ws), None) => {
                for j in 0..dim {
                    row[j] = (row[j] - mean) * inv_std * ws[j];
                }
            }
            (None, None) => {
                for j in 0..dim {
                    row[j] = (row[j] - mean) * inv_std;
                }
            }
            (None, Some(bs)) => {
                for j in 0..dim {
                    row[j] = (row[j] - mean) * inv_std + bs[j];
                }
            }
        }
    }
}

/// Linear on row-major `[M, K]` -> `[M, N]` writing into caller-provided `out` slice (zero alloc!).
#[inline]
pub fn linear2_into(
    p8m: &P8m2File,
    w_buf: &mut Vec<f32>,
    backend: crate::nn::BlasBackend,
    x: &[f32],
    m: usize,
    w_name: &str,
    b_name: Option<&str>,
    out_buf: &mut Vec<f32>,
) -> usize {
    let (w, n, k) = p8m.dequant_into(w_name, w_buf);
    debug_assert_eq!(x.len(), m * k, "linear2_into {w_name}: x.len()={} != {m}*{k}", x.len());
    let need = m * n;
    if out_buf.len() < need {
        out_buf.resize(need, 0.0);
    }
    let out = &mut out_buf[..need];
    sgemm(backend, false, true, m, n, k, 1.0, x, k, w, k, 0.0, out, n);
    if let Some(bn) = b_name {
        let b = p8m.vec_f32(bn);
        for r in 0..m {
            let o = &mut out[r * n..(r + 1) * n];
            for j in 0..n {
                o[j] += b[j];
            }
        }
    }
    n
}

/// Linear on row-major `[M, K]` -> `[M, N]` using `P8m2File` weight `[N, K]` and optional bias `[N]`.
pub fn linear2(
    p8m: &P8m2File,
    sc: &mut Scratch,
    x: &[f32],
    m: usize,
    w_name: &str,
    b_name: Option<&str>,
) -> Vec<f32> {
    let (w, n, k) = p8m.dequant_into(w_name, &mut sc.w);
    debug_assert_eq!(x.len(), m * k, "linear2 {w_name}: x.len()={} != {m}*{k}", x.len());
    let mut out = vec![0.0f32; m * n];
    sgemm(sc.backend, false, true, m, n, k, 1.0, x, k, w, k, 0.0, &mut out, n);
    if let Some(bn) = b_name {
        let b = p8m.vec_f32(bn);
        for r in 0..m {
            let o = &mut out[r * n..(r + 1) * n];
            for j in 0..n {
                o[j] += b[j];
            }
        }
    }
    out
}

/// Raw 1D convolution on channel-first `[C_in, L_in]` -> `[C_out, L_out]` using caller-provided `w [C_out, C_in*K]`.
pub fn conv1d2_raw(
    w: &[f32],
    bias: Option<&[f32]>,
    sc: &mut Scratch,
    x: &[f32],
    c_in: usize,
    l_in: usize,
    c_out: usize,
    k_size: usize,
    stride: usize,
    pad: usize,
) -> (Vec<f32>, usize) {
    let ck = c_in * k_size;
    debug_assert_eq!(w.len(), c_out * ck);
    let l_out = (l_in + 2 * pad - k_size) / stride + 1;
    let mut out = vec![0.0f32; c_out * l_out];

    if k_size == 1 && stride == 1 && pad == 0 {
        sgemm(sc.backend, false, false, c_out, l_out, c_in, 1.0, w, c_in, x, l_in, 0.0, &mut out, l_out);
    } else {
        if sc.col.len() < ck * l_out {
            sc.col.resize(ck * l_out, 0.0);
        }
        for c in 0..c_in {
            let x_c = &x[c * l_in..(c + 1) * l_in];
            for ki in 0..k_size {
                let dst = &mut sc.col[(c * k_size + ki) * l_out..(c * k_size + ki + 1) * l_out];
                if stride == 1 {
                    let shift = ki as isize - pad as isize;
                    for t in 0..l_out {
                        let st = t as isize + shift;
                        dst[t] = if st >= 0 && (st as usize) < l_in { x_c[st as usize] } else { 0.0 };
                    }
                } else {
                    for t in 0..l_out {
                        let st = (t * stride + ki) as isize - pad as isize;
                        dst[t] = if st >= 0 && (st as usize) < l_in { x_c[st as usize] } else { 0.0 };
                    }
                }
            }
        }
        sgemm(sc.backend, false, false, c_out, l_out, ck, 1.0, w, ck, &sc.col[..ck * l_out], l_out, 0.0, &mut out, l_out);
    }

    if let Some(b) = bias {
        for c in 0..c_out {
            let bv = b[c];
            let row = &mut out[c * l_out..(c + 1) * l_out];
            for v in row.iter_mut() {
                *v += bv;
            }
        }
    }
    (out, l_out)
}

/// 1D convolution on channel-first `[C_in, L_in]` -> `[C_out, L_out]`.
pub fn conv1d2(
    p8m: &P8m2File,
    sc: &mut Scratch,
    x: &[f32],
    c_in: usize,
    l_in: usize,
    w_name: &str,
    b_name: Option<&str>,
    k_size: usize,
    stride: usize,
    pad: usize,
) -> (Vec<f32>, usize) {
    let (w, c_out, ck) = p8m.dequant_into(w_name, &mut sc.w);
    debug_assert_eq!(ck, c_in * k_size);
    let l_out = (l_in + 2 * pad - k_size) / stride + 1;
    let mut out = vec![0.0f32; c_out * l_out];

    if k_size == 1 && stride == 1 && pad == 0 {
        sgemm(sc.backend, false, false, c_out, l_out, c_in, 1.0, w, c_in, x, l_in, 0.0, &mut out, l_out);
    } else {
        sc.col.resize(ck * l_out, 0.0);
        for c in 0..c_in {
            let x_c = &x[c * l_in..(c + 1) * l_in];
            for ki in 0..k_size {
                let dst = &mut sc.col[(c * k_size + ki) * l_out..(c * k_size + ki + 1) * l_out];
                if stride == 1 {
                    let shift = ki as isize - pad as isize;
                    for t in 0..l_out {
                        let st = t as isize + shift;
                        dst[t] = if st >= 0 && (st as usize) < l_in { x_c[st as usize] } else { 0.0 };
                    }
                } else {
                    for t in 0..l_out {
                        let st = (t * stride + ki) as isize - pad as isize;
                        dst[t] = if st >= 0 && (st as usize) < l_in { x_c[st as usize] } else { 0.0 };
                    }
                }
            }
        }
        sgemm(sc.backend, false, false, c_out, l_out, ck, 1.0, w, ck, &sc.col[..ck * l_out], l_out, 0.0, &mut out, l_out);
    }

    if let Some(bn) = b_name {
        let b = p8m.vec_f32(bn);
        for c in 0..c_out {
            let bv = b[c];
            let row = &mut out[c * l_out..(c + 1) * l_out];
            for v in row.iter_mut() {
                *v += bv;
            }
        }
    }
    (out, l_out)
}

/// Depthwise Conv1d (`groups == C`, `stride == 1`, `pad == k_size / 2`) on `[C, L]`.
pub fn conv1d_dw2(
    p8m: &P8m2File,
    sc: &mut Scratch,
    x: &[f32],
    c_ch: usize,
    l: usize,
    w_name: &str,
    b_name: &str,
    k_size: usize,
) -> Vec<f32> {
    let (w, rows, cols) = p8m.dequant_into(w_name, &mut sc.w);
    debug_assert_eq!(rows, c_ch);
    debug_assert_eq!(cols, k_size);
    let b = p8m.vec_f32(b_name);
    let pad = k_size / 2;
    let mut out = vec![0.0f32; c_ch * l];
    for c in 0..c_ch {
        let wc = &w[c * k_size..(c + 1) * k_size];
        let xc = &x[c * l..(c + 1) * l];
        let oc = &mut out[c * l..(c + 1) * l];
        let bv = b[c];
        for t in 0..l {
            let mut sum = bv;
            for ki in 0..k_size {
                let pos = t as isize + ki as isize - pad as isize;
                if pos >= 0 && (pos as usize) < l {
                    sum += xc[pos as usize] * wc[ki];
                }
            }
            oc[t] = sum;
        }
    }
    out
}

/// Apply split-half RoPE (`base = 10000.0`) in-place on `[T, Dh]` for one attention head.
fn apply_rope_head(buf: &mut [f32], t_len: usize, dh: usize, cos_tbl: &[f32], sin_tbl: &[f32]) {
    let half = dh / 2;
    for t in 0..t_len {
        let row = &mut buf[t * dh..(t + 1) * dh];
        let c_row = &cos_tbl[t * half..(t + 1) * half];
        let s_row = &sin_tbl[t * half..(t + 1) * half];
        for i in 0..half {
            let x1 = row[i];
            let x2 = row[half + i];
            let c = c_row[i];
            let s = s_row[i];
            row[i] = x1 * c - x2 * s;
            row[half + i] = x1 * s + x2 * c;
        }
    }
}

/// Precomputed split-half RoPE `(cos, sin)` tables reusable across layers and ODE steps.
pub struct RopeTable {
    pub cos: Vec<f32>,
    pub sin: Vec<f32>,
}

pub fn build_rope_table(t_len: usize, dh: usize) -> RopeTable {
    let half = dh / 2;
    let mut freqs = vec![0.0f32; half];
    for i in 0..half {
        freqs[i] = 1.0f32 / 10000.0f32.powf((i as f32) / (half as f32));
    }
    let mut cos = vec![0.0f32; t_len * half];
    let mut sin = vec![0.0f32; t_len * half];
    for t in 0..t_len {
        let tf = t as f32;
        for i in 0..half {
            let (s, c) = (tf * freqs[i]).sin_cos();
            cos[t * half + i] = c;
            sin[t * half + i] = s;
        }
    }
    RopeTable { cos, sin }
}

/// RoPE Multi-Head Self-Attention on `[T, C]` -> `[T, C]` reusing a precomputed `RopeTable`.
pub fn rope_self_attn_cached(
    p8m: &P8m2File,
    sc: &mut Scratch,
    x_tc: &[f32],
    t_len: usize,
    dim: usize,
    heads: usize,
    key_mask: Option<&[bool]>,
    rope: &RopeTable,
    prefix: &str,
) -> Vec<f32> {
    let dh = dim / heads;
    let qkv_w = format!("{prefix}.qkv.weight");
    let qkv_b = format!("{prefix}.qkv.bias");
    let qkv = linear2(p8m, sc, x_tc, t_len, &qkv_w, Some(&qkv_b)); // [T, 3*C]

    let scale = 1.0f32 / (dh as f32).sqrt();
    let mut merged = vec![0.0f32; t_len * dim];
    let mut q_h = vec![0.0f32; t_len * dh];
    let mut k_h = vec![0.0f32; t_len * dh];
    let mut v_h = vec![0.0f32; t_len * dh];
    let mut scores = vec![0.0f32; t_len * t_len];
    let mut out_h = vec![0.0f32; t_len * dh];

    for h in 0..heads {
        let h_off = h * dh;
        for t in 0..t_len {
            let base = t * 3 * dim;
            q_h[t * dh..(t + 1) * dh].copy_from_slice(&qkv[base + h_off..base + h_off + dh]);
            k_h[t * dh..(t + 1) * dh].copy_from_slice(&qkv[base + dim + h_off..base + dim + h_off + dh]);
            v_h[t * dh..(t + 1) * dh].copy_from_slice(&qkv[base + 2 * dim + h_off..base + 2 * dim + h_off + dh]);
        }
        apply_rope_head(&mut q_h, t_len, dh, &rope.cos, &rope.sin);
        apply_rope_head(&mut k_h, t_len, dh, &rope.cos, &rope.sin);

        // scores[T, T] = scale * Q_h @ K_h^T
        sgemm(sc.backend, false, true, t_len, t_len, dh, scale, &q_h, dh, &k_h, dh, 0.0, &mut scores, t_len);

        // Row-wise softmax with optional key mask (branchless SIMD-vectorizable `fast_exp_neg_f32`)
        let valid_len = key_mask
            .map(|km| km.iter().rposition(|&ok| ok).map_or(0, |p| p + 1))
            .unwrap_or(t_len);
        for i in 0..t_len {
            let row = &mut scores[i * t_len..(i + 1) * t_len];
            let mut max_v = f32::NEG_INFINITY;
            if let Some(km) = key_mask {
                for j in 0..valid_len {
                    if !km[j] {
                        row[j] = f32::NEG_INFINITY;
                    } else if row[j] > max_v {
                        max_v = row[j];
                    }
                }
            } else {
                for &v in &row[..valid_len] {
                    if v > max_v {
                        max_v = v;
                    }
                }
            }
            let mut sum = 0.0f32;
            if let Some(km) = key_mask {
                for j in 0..valid_len {
                    if km[j] {
                        let e = fast_exp_neg_f32(max_v - row[j]);
                        row[j] = e;
                        sum += e;
                    } else {
                        row[j] = 0.0;
                    }
                }
                row[valid_len..].fill(0.0);
            } else {
                for v in &mut row[..valid_len] {
                    let e = fast_exp_neg_f32(max_v - *v);
                    *v = e;
                    sum += e;
                }
            }
            let inv = if sum > 0.0 { 1.0f32 / sum } else { 0.0 };
            for v in &mut row[..valid_len] {
                *v *= inv;
            }
        }

        // out_h[T, Dh] = scores[T, T] @ V_h[T, Dh]
        sgemm(sc.backend, false, false, t_len, dh, t_len, 1.0, &scores, t_len, &v_h, dh, 0.0, &mut out_h, dh);
        for t in 0..t_len {
            merged[t * dim + h_off..t * dim + h_off + dh].copy_from_slice(&out_h[t * dh..(t + 1) * dh]);
        }
    }

    let proj_w = format!("{prefix}.proj.weight");
    let proj_b = format!("{prefix}.proj.bias");
    linear2(p8m, sc, &merged, t_len, &proj_w, Some(&proj_b))
}

/// RoPE Multi-Head Self-Attention on `[T, C]` -> `[T, C]`.
/// `key_mask` (`None` = all valid) masks out padded keys (`false` -> `-inf` before softmax).
pub fn rope_self_attn(
    p8m: &P8m2File,
    sc: &mut Scratch,
    x_tc: &[f32],
    t_len: usize,
    dim: usize,
    heads: usize,
    key_mask: Option<&[bool]>,
    prefix: &str,
) -> Vec<f32> {
    let rope = build_rope_table(t_len, dim / heads);
    rope_self_attn_cached(p8m, sc, x_tc, t_len, dim, heads, key_mask, &rope, prefix)
}

/// `ConformerTextBlock` on `[L, C]` reusing a precomputed `RopeTable` and SIMD `[L, C]` depthwise conv.
pub fn conformer_text_block_cached(
    p8m: &P8m2File,
    sc: &mut Scratch,
    x_lc: &mut [f32],
    l: usize,
    dim: usize,
    heads: usize,
    rope: &RopeTable,
    prefix: &str,
) {
    // 1. Pre-LN RoPE Self-Attention
    let mut h1 = x_lc.to_vec();
    let n1w = p8m.vec_f32(&format!("{prefix}.norm1.weight"));
    let n1b = p8m.vec_f32(&format!("{prefix}.norm1.bias"));
    layernorm_inplace(&mut h1, l, dim, Some(&n1w), Some(&n1b), 1e-6);
    let a = rope_self_attn_cached(p8m, sc, &h1, l, dim, heads, None, rope, &format!("{prefix}.attn"));
    for i in 0..x_lc.len() {
        x_lc[i] += a[i];
    }

    // 2. Depthwise Conv (in-place [L, C], zero transposes) + GELU + Pointwise
    let mut hc = x_lc.to_vec();
    let ncw = p8m.vec_f32(&format!("{prefix}.norm_c.weight"));
    let ncb = p8m.vec_f32(&format!("{prefix}.norm_c.bias"));
    layernorm_inplace(&mut hc, l, dim, Some(&ncw), Some(&ncb), 1e-6);
    let mut dw_lc = conv1d_dw2_tc(
        p8m,
        sc,
        &hc,
        l,
        dim,
        &format!("{prefix}.dwconv.weight"),
        &format!("{prefix}.dwconv.bias"),
        5,
    );
    for v in dw_lc.iter_mut() {
        *v = gelu(*v);
    }
    let pw = linear2(
        p8m,
        sc,
        &dw_lc,
        l,
        &format!("{prefix}.pwconv.weight"),
        Some(&format!("{prefix}.pwconv.bias")),
    );
    for i in 0..x_lc.len() {
        x_lc[i] += pw[i];
    }

    // 3. FFN
    let mut h2 = x_lc.to_vec();
    let n2w = p8m.vec_f32(&format!("{prefix}.norm2.weight"));
    let n2b = p8m.vec_f32(&format!("{prefix}.norm2.bias"));
    layernorm_inplace(&mut h2, l, dim, Some(&n2w), Some(&n2b), 1e-6);
    let mut ff = linear2(
        p8m,
        sc,
        &h2,
        l,
        &format!("{prefix}.ff1.weight"),
        Some(&format!("{prefix}.ff1.bias")),
    );
    for v in ff.iter_mut() {
        *v = gelu(*v);
    }
    let ff2 = linear2(
        p8m,
        sc,
        &ff,
        l,
        &format!("{prefix}.ff2.weight"),
        Some(&format!("{prefix}.ff2.bias")),
    );
    for i in 0..x_lc.len() {
        x_lc[i] += ff2[i];
    }
}

/// `ConformerTextBlock` on `[L, C]` (all tokens valid for single-utterance inference).
pub fn conformer_text_block(
    p8m: &P8m2File,
    sc: &mut Scratch,
    x_lc: &mut [f32],
    l: usize,
    dim: usize,
    heads: usize,
    prefix: &str,
) {
    let rope = build_rope_table(l, dim / heads);
    conformer_text_block_cached(p8m, sc, x_lc, l, dim, heads, &rope, prefix);
}

/// `ConvNeXtBlock1d` on `[C, L]` (used in `s3.dur_pred.blocks.*`).
pub fn convnext_block_1d(
    p8m: &P8m2File,
    sc: &mut Scratch,
    x_cl: &mut [f32],
    c: usize,
    l: usize,
    k: usize,
    prefix: &str,
) {
    let dw = conv1d_dw2(
        p8m,
        sc,
        x_cl,
        c,
        l,
        &format!("{prefix}.dwconv.weight"),
        &format!("{prefix}.dwconv.bias"),
        k,
    );
    let mut h = transpose_cl_to_lc(&dw, c, l);
    let nw = p8m.vec_f32(&format!("{prefix}.norm.weight"));
    let nb = p8m.vec_f32(&format!("{prefix}.norm.bias"));
    layernorm_inplace(&mut h, l, c, Some(&nw), Some(&nb), 1e-6);
    let mut p1 = linear2(p8m, sc, &h, l, &format!("{prefix}.pw1.weight"), Some(&format!("{prefix}.pw1.bias")));
    for v in p1.iter_mut() {
        *v = gelu(*v);
    }
    let p2 = linear2(p8m, sc, &p1, l, &format!("{prefix}.pw2.weight"), Some(&format!("{prefix}.pw2.bias")));
    let p2_cl = transpose_lc_to_cl(&p2, l, c);
    for i in 0..x_cl.len() {
        x_cl[i] += p2_cl[i];
    }
}

#[inline]
pub fn apply_mask_cl(x_cl: &mut [f32], c: usize, t_len: usize, mask: &[f32]) {
    for ch in 0..c {
        let row = &mut x_cl[ch * t_len..(ch + 1) * t_len];
        for t in 0..t_len {
            row[t] *= mask[t];
        }
    }
}

#[inline]
pub fn apply_mask_tc(x_tc: &mut [f32], t_len: usize, c: usize, mask: &[f32]) {
    for t in 0..t_len {
        let m = mask[t];
        if m == 1.0 {
            continue;
        }
        let row = &mut x_tc[t * c..(t + 1) * c];
        if m == 0.0 {
            row.fill(0.0);
        } else {
            for v in row.iter_mut() {
                *v *= m;
            }
        }
    }
}

/// Zero-transpose `AdaLNConvNeXtBlock` directly in `[T, C]` layout (SIMD-friendly `conv1d_dw2_tc`).
pub fn adaln_convnext_block_tc(
    p8m: &P8m2File,
    sc: &mut Scratch,
    x_tc: &mut [f32],
    c: usize,
    t_len: usize,
    te_silu: &[f32],
    mask: &[f32],
    prefix: &str,
) {
    let ada = linear2(p8m, sc, te_silu, 1, &format!("{prefix}.ada.weight"), Some(&format!("{prefix}.ada.bias")));
    let shift = &ada[0..c];
    let scale = &ada[c..2 * c];
    let gate = &ada[2 * c..3 * c];

    // x_tc is already masked on entry, and masked on exit.
    let backend = sc.backend;
    conv1d_dw2_tc_into(
        p8m,
        &mut sc.w,
        x_tc,
        t_len,
        c,
        &format!("{prefix}.dwconv.weight"),
        &format!("{prefix}.dwconv.bias"),
        7,
        &mut sc.b1,
    );
    let h = &mut sc.b1[..t_len * c];
    layernorm_inplace(h, t_len, c, None, None, 1e-6);
    for t in 0..t_len {
        let row = &mut h[t * c..(t + 1) * c];
        for ch in 0..c {
            row[ch] = row[ch] * (1.0 + scale[ch]) + shift[ch];
        }
    }
    let n1 = linear2_into(
        p8m,
        &mut sc.w,
        backend,
        &sc.b1[..t_len * c],
        t_len,
        &format!("{prefix}.pw1.weight"),
        Some(&format!("{prefix}.pw1.bias")),
        &mut sc.b2,
    );
    for v in &mut sc.b2[..t_len * n1] {
        *v = gelu(*v);
    }
    let _n2 = linear2_into(
        p8m,
        &mut sc.w,
        backend,
        &sc.b2[..t_len * n1],
        t_len,
        &format!("{prefix}.pw2.weight"),
        Some(&format!("{prefix}.pw2.bias")),
        &mut sc.b3,
    );
    let p2 = &sc.b3[..t_len * c];
    for t in 0..t_len {
        let m = mask[t];
        let xrow = &mut x_tc[t * c..(t + 1) * c];
        let prow = &p2[t * c..(t + 1) * c];
        if m == 0.0 {
            xrow.fill(0.0);
        } else {
            for ch in 0..c {
                xrow[ch] = (xrow[ch] + prow[ch] * gate[ch]) * m;
            }
        }
    }
}

/// Zero-transpose `AdaLNRoPEAttnBlock` directly in `[T, C]` layout reusing precomputed `RopeTable` & `key_mask`.
pub fn adaln_rope_attn_block_tc(
    p8m: &P8m2File,
    sc: &mut Scratch,
    x_tc: &mut [f32],
    c: usize,
    t_len: usize,
    heads: usize,
    has_conv: bool,
    te_silu: &[f32],
    mask: &[f32],
    key_mask: &[bool],
    rope: &RopeTable,
    prefix: &str,
) {
    let ada = linear2(p8m, sc, te_silu, 1, &format!("{prefix}.ada.weight"), Some(&format!("{prefix}.ada.bias")));
    let s1 = &ada[0..c];
    let sc1 = &ada[c..2 * c];
    let g1 = &ada[2 * c..3 * c];
    let s2 = &ada[3 * c..4 * c];
    let sc2 = &ada[4 * c..5 * c];
    let g2 = &ada[5 * c..6 * c];

    // 1. AdaLN + RoPE Attention (cached cos/sin)
    let mut h1 = x_tc.to_vec();
    layernorm_inplace(&mut h1, t_len, c, None, None, 1e-6);
    for t in 0..t_len {
        let row = &mut h1[t * c..(t + 1) * c];
        for ch in 0..c {
            row[ch] = row[ch] * (1.0 + sc1[ch]) + s1[ch];
        }
    }
    let a = rope_self_attn_cached(p8m, sc, &h1, t_len, c, heads, Some(key_mask), rope, &format!("{prefix}.attn"));
    for t in 0..t_len {
        let m = mask[t];
        let xrow = &mut x_tc[t * c..(t + 1) * c];
        let arow = &a[t * c..(t + 1) * c];
        if m == 0.0 {
            xrow.fill(0.0);
        } else {
            for ch in 0..c {
                xrow[ch] = (xrow[ch] + arow[ch] * g1[ch]) * m;
            }
        }
    }

    // 2. Optional bottleneck depthwise conv directly in [T, C] (zero transposes, zero alloc!)
    let backend = sc.backend;
    if has_conv {
        conv1d_dw2_tc_into(
            p8m,
            &mut sc.w,
            x_tc,
            t_len,
            c,
            &format!("{prefix}.dwconv.weight"),
            &format!("{prefix}.dwconv.bias"),
            7,
            &mut sc.b1,
        );
        let c_lc = &mut sc.b1[..t_len * c];
        let cnw = p8m.vec_f32(&format!("{prefix}.conv_norm.weight"));
        let cnb = p8m.vec_f32(&format!("{prefix}.conv_norm.bias"));
        layernorm_inplace(c_lc, t_len, c, Some(cnw), Some(cnb), 1e-6);
        for t in 0..t_len {
            let m = mask[t];
            let xrow = &mut x_tc[t * c..(t + 1) * c];
            let crow = &c_lc[t * c..(t + 1) * c];
            if m == 0.0 {
                xrow.fill(0.0);
            } else {
                for ch in 0..c {
                    xrow[ch] = (xrow[ch] + gelu(crow[ch]) * 0.25) * m;
                }
            }
        }
    }

    // 3. AdaLN + FFN (zero alloc!)
    let need = t_len * c;
    if sc.b1.len() < need {
        sc.b1.resize(need, 0.0);
    }
    sc.b1[..need].copy_from_slice(x_tc);
    layernorm_inplace(&mut sc.b1[..need], t_len, c, None, None, 1e-6);
    for t in 0..t_len {
        let row = &mut sc.b1[t * c..(t + 1) * c];
        for ch in 0..c {
            row[ch] = row[ch] * (1.0 + sc2[ch]) + s2[ch];
        }
    }
    let n1 = linear2_into(
        p8m,
        &mut sc.w,
        backend,
        &sc.b1[..need],
        t_len,
        &format!("{prefix}.ff1.weight"),
        Some(&format!("{prefix}.ff1.bias")),
        &mut sc.b2,
    );
    for v in &mut sc.b2[..t_len * n1] {
        *v = gelu(*v);
    }
    let _n2 = linear2_into(
        p8m,
        &mut sc.w,
        backend,
        &sc.b2[..t_len * n1],
        t_len,
        &format!("{prefix}.ff2.weight"),
        Some(&format!("{prefix}.ff2.bias")),
        &mut sc.b3,
    );
    let ff2 = &sc.b3[..need];
    for t in 0..t_len {
        let m = mask[t];
        let xrow = &mut x_tc[t * c..(t + 1) * c];
        let frow = &ff2[t * c..(t + 1) * c];
        if m == 0.0 {
            xrow.fill(0.0);
        } else {
            for ch in 0..c {
                xrow[ch] = (xrow[ch] + frow[ch] * g2[ch]) * m;
            }
        }
    }
}

/// `AdaLNConvNeXtBlock` on `[C, T]`.
pub fn adaln_convnext_block(
    p8m: &P8m2File,
    sc: &mut Scratch,
    x_cl: &mut [f32],
    c: usize,
    t_len: usize,
    te_silu: &[f32],
    mask: &[f32],
    prefix: &str,
) {
    let ada = linear2(p8m, sc, te_silu, 1, &format!("{prefix}.ada.weight"), Some(&format!("{prefix}.ada.bias")));
    let shift = &ada[0..c];
    let scale = &ada[c..2 * c];
    let gate = &ada[2 * c..3 * c];

    let mut xm = x_cl.to_vec();
    apply_mask_cl(&mut xm, c, t_len, mask);
    let dw = conv1d_dw2(
        p8m,
        sc,
        &xm,
        c,
        t_len,
        &format!("{prefix}.dwconv.weight"),
        &format!("{prefix}.dwconv.bias"),
        7,
    );
    let mut h = transpose_cl_to_lc(&dw, c, t_len);
    layernorm_inplace(&mut h, t_len, c, None, None, 1e-6);
    for t in 0..t_len {
        let row = &mut h[t * c..(t + 1) * c];
        for ch in 0..c {
            row[ch] = row[ch] * (1.0 + scale[ch]) + shift[ch];
        }
    }
    let mut p1 = linear2(p8m, sc, &h, t_len, &format!("{prefix}.pw1.weight"), Some(&format!("{prefix}.pw1.bias")));
    for v in p1.iter_mut() {
        *v = gelu(*v);
    }
    let p2 = linear2(p8m, sc, &p1, t_len, &format!("{prefix}.pw2.weight"), Some(&format!("{prefix}.pw2.bias")));
    for ch in 0..c {
        let g = gate[ch];
        let xrow = &mut x_cl[ch * t_len..(ch + 1) * t_len];
        for t in 0..t_len {
            xrow[t] = (xrow[t] + p2[t * c + ch] * g) * mask[t];
        }
    }
}

/// `AdaLNRoPEAttnBlock` on `[C, T]`.
pub fn adaln_rope_attn_block(
    p8m: &P8m2File,
    sc: &mut Scratch,
    x_cl: &mut [f32],
    c: usize,
    t_len: usize,
    heads: usize,
    has_conv: bool,
    te_silu: &[f32],
    mask: &[f32],
    prefix: &str,
) {
    let ada = linear2(p8m, sc, te_silu, 1, &format!("{prefix}.ada.weight"), Some(&format!("{prefix}.ada.bias")));
    let s1 = &ada[0..c];
    let sc1 = &ada[c..2 * c];
    let g1 = &ada[2 * c..3 * c];
    let s2 = &ada[3 * c..4 * c];
    let sc2 = &ada[4 * c..5 * c];
    let g2 = &ada[5 * c..6 * c];

    let key_mask: Vec<bool> = mask.iter().map(|&m| m > 0.5).collect();
    let mut xt = transpose_cl_to_lc(x_cl, c, t_len); // [T, C]

    // 1. AdaLN + RoPE Attention
    let mut h1 = xt.clone();
    layernorm_inplace(&mut h1, t_len, c, None, None, 1e-6);
    for t in 0..t_len {
        let row = &mut h1[t * c..(t + 1) * c];
        for ch in 0..c {
            row[ch] = row[ch] * (1.0 + sc1[ch]) + s1[ch];
        }
    }
    let a = rope_self_attn(p8m, sc, &h1, t_len, c, heads, Some(&key_mask), &format!("{prefix}.attn"));
    for t in 0..t_len {
        let m = mask[t];
        let xrow = &mut xt[t * c..(t + 1) * c];
        let arow = &a[t * c..(t + 1) * c];
        for ch in 0..c {
            xrow[ch] = (xrow[ch] + arow[ch] * g1[ch]) * m;
        }
    }

    // 2. Optional bottleneck depthwise conv
    if has_conv {
        let mut xcl_tmp = transpose_lc_to_cl(&xt, t_len, c);
        apply_mask_cl(&mut xcl_tmp, c, t_len, mask);
        let dw = conv1d_dw2(
            p8m,
            sc,
            &xcl_tmp,
            c,
            t_len,
            &format!("{prefix}.dwconv.weight"),
            &format!("{prefix}.dwconv.bias"),
            7,
        );
        let mut c_lc = transpose_cl_to_lc(&dw, c, t_len);
        let cnw = p8m.vec_f32(&format!("{prefix}.conv_norm.weight"));
        let cnb = p8m.vec_f32(&format!("{prefix}.conv_norm.bias"));
        layernorm_inplace(&mut c_lc, t_len, c, Some(&cnw), Some(&cnb), 1e-6);
        for t in 0..t_len {
            let m = mask[t];
            let xrow = &mut xt[t * c..(t + 1) * c];
            let crow = &c_lc[t * c..(t + 1) * c];
            for ch in 0..c {
                xrow[ch] = (xrow[ch] + gelu(crow[ch]) * 0.25) * m;
            }
        }
    }

    // 3. AdaLN + FFN
    let mut h2 = xt.clone();
    layernorm_inplace(&mut h2, t_len, c, None, None, 1e-6);
    for t in 0..t_len {
        let row = &mut h2[t * c..(t + 1) * c];
        for ch in 0..c {
            row[ch] = row[ch] * (1.0 + sc2[ch]) + s2[ch];
        }
    }
    let mut ff1 = linear2(p8m, sc, &h2, t_len, &format!("{prefix}.ff1.weight"), Some(&format!("{prefix}.ff1.bias")));
    for v in ff1.iter_mut() {
        *v = gelu(*v);
    }
    let ff2 = linear2(p8m, sc, &ff1, t_len, &format!("{prefix}.ff2.weight"), Some(&format!("{prefix}.ff2.bias")));
    for ch in 0..c {
        let g = g2[ch];
        let dst = &mut x_cl[ch * t_len..(ch + 1) * t_len];
        for t in 0..t_len {
            dst[t] = (xt[t * c + ch] + ff2[t * c + ch] * g) * mask[t];
        }
    }
}

/// Fast SIMD-friendly depthwise Conv1d (`groups == C, stride == 1, pad == k_size / 2`) directly on `[T, C]`
/// writing into caller-provided `out_buf` (zero heap allocation!).
pub fn conv1d_dw2_tc_into(
    p8m: &P8m2File,
    w_buf: &mut Vec<f32>,
    x_tc: &[f32],
    t_len: usize,
    c_ch: usize,
    w_name: &str,
    b_name: &str,
    k_size: usize,
    out_buf: &mut Vec<f32>,
) {
    let w: &[f32] = if let Some(cached) = p8m.try_vec_f32(w_name) {
        cached
    } else {
        let (ws, rows, cols) = p8m.dequant_into(w_name, w_buf);
        debug_assert_eq!(rows, c_ch);
        debug_assert_eq!(cols, k_size);
        ws
    };
    let b = p8m.vec_f32(b_name);
    let mut w_kc = [0.0f32; 7 * 512];
    let use_stack = k_size * c_ch <= w_kc.len();
    let mut w_kc_heap = Vec::new();
    let w_kc_slice: &mut [f32] = if use_stack {
        &mut w_kc[..k_size * c_ch]
    } else {
        w_kc_heap.resize(k_size * c_ch, 0.0);
        &mut w_kc_heap
    };
    for c in 0..c_ch {
        for ki in 0..k_size {
            w_kc_slice[ki * c_ch + c] = w[c * k_size + ki];
        }
    }
    let pad = k_size / 2;
    let need = t_len * c_ch;
    if out_buf.len() < need {
        out_buf.resize(need, 0.0);
    }
    let out = &mut out_buf[..need];
    for t in 0..t_len {
        let dst = &mut out[t * c_ch..(t + 1) * c_ch];
        dst.copy_from_slice(b);
        let k_start = if t < pad { pad - t } else { 0 };
        let k_end = if t + pad >= t_len { k_size - (t + pad + 1 - t_len) } else { k_size };
        for ki in k_start..k_end {
            let src_t = t + ki - pad;
            let src = &x_tc[src_t * c_ch..(src_t + 1) * c_ch];
            let wk = &w_kc_slice[ki * c_ch..(ki + 1) * c_ch];
            for c in 0..c_ch {
                dst[c] += src[c] * wk[c];
            }
        }
    }
}

/// Fast SIMD-friendly depthwise Conv1d (`groups == C, stride == 1, pad == k_size / 2`) directly on `[T, C]`!
/// Eliminates all `[C, T] <-> [T, C]` transposes and makes the inner loop contiguous over `C` (auto-vectorized NEON/AVX2).
pub fn conv1d_dw2_tc(
    p8m: &P8m2File,
    sc: &mut Scratch,
    x_tc: &[f32],
    t_len: usize,
    c_ch: usize,
    w_name: &str,
    b_name: &str,
    k_size: usize,
) -> Vec<f32> {
    let mut out = Vec::new();
    conv1d_dw2_tc_into(p8m, &mut sc.w, x_tc, t_len, c_ch, w_name, b_name, k_size, &mut out);
    out
}

/// MIT Vocos-24kHz `ConvNeXtBlock` directly in `[T, C=512]` layout (ZERO transposes, ZERO heap allocs!).
pub fn vocos_convnext_block_tc(
    p8m: &P8m2File,
    sc: &mut Scratch,
    x_tc: &mut [f32],
    c: usize,
    t_len: usize,
    prefix: &str,
) {
    let backend = sc.backend;
    conv1d_dw2_tc_into(
        p8m,
        &mut sc.w,
        x_tc,
        t_len,
        c,
        &format!("{prefix}.dwconv.weight"),
        &format!("{prefix}.dwconv.bias"),
        7,
        &mut sc.b1,
    );
    let h = &mut sc.b1[..t_len * c];
    let nw = p8m.vec_f32(&format!("{prefix}.norm.weight"));
    let nb = p8m.vec_f32(&format!("{prefix}.norm.bias"));
    layernorm_inplace(h, t_len, c, Some(nw), Some(nb), 1e-6);
    let n1 = linear2_into(
        p8m,
        &mut sc.w,
        backend,
        &sc.b1[..t_len * c],
        t_len,
        &format!("{prefix}.pwconv1.weight"),
        Some(&format!("{prefix}.pwconv1.bias")),
        &mut sc.b2,
    );
    for v in &mut sc.b2[..t_len * n1] {
        *v = gelu(*v);
    }
    let _n2 = linear2_into(
        p8m,
        &mut sc.w,
        backend,
        &sc.b2[..t_len * n1],
        t_len,
        &format!("{prefix}.pwconv2.weight"),
        Some(&format!("{prefix}.pwconv2.bias")),
        &mut sc.b3,
    );
    let p2 = &sc.b3[..t_len * c];
    let gamma = p8m.vec_f32(&format!("{prefix}.gamma"));
    for t in 0..t_len {
        let dst = &mut x_tc[t * c..(t + 1) * c];
        let src = &p2[t * c..(t + 1) * c];
        for ch in 0..c {
            dst[ch] += src[ch] * gamma[ch];
        }
    }
}

/// MIT Vocos-24kHz `ConvNeXtBlock` on `[C=512, T]`.
pub fn vocos_convnext_block(
    p8m: &P8m2File,
    sc: &mut Scratch,
    x_cl: &mut [f32],
    c: usize,
    t_len: usize,
    prefix: &str,
) {
    let dw = conv1d_dw2(
        p8m,
        sc,
        x_cl,
        c,
        t_len,
        &format!("{prefix}.dwconv.weight"),
        &format!("{prefix}.dwconv.bias"),
        7,
    );
    let mut h = transpose_cl_to_lc(&dw, c, t_len);
    let nw = p8m.vec_f32(&format!("{prefix}.norm.weight"));
    let nb = p8m.vec_f32(&format!("{prefix}.norm.bias"));
    layernorm_inplace(&mut h, t_len, c, Some(&nw), Some(&nb), 1e-6);
    let mut p1 = linear2(
        p8m,
        sc,
        &h,
        t_len,
        &format!("{prefix}.pwconv1.weight"),
        Some(&format!("{prefix}.pwconv1.bias")),
    );
    for v in p1.iter_mut() {
        *v = gelu(*v);
    }
    let p2 = linear2(
        p8m,
        sc,
        &p1,
        t_len,
        &format!("{prefix}.pwconv2.weight"),
        Some(&format!("{prefix}.pwconv2.bias")),
    );
    let gamma = p8m.vec_f32(&format!("{prefix}.gamma"));
    for ch in 0..c {
        let g = gamma[ch];
        let dst = &mut x_cl[ch * t_len..(ch + 1) * t_len];
        for t in 0..t_len {
            dst[t] += p2[t * c + ch] * g;
        }
    }
}

/// Nearest-neighbor 2× upsampling on channel-first `[C, T]` -> `[C, 2*T]`.
pub fn upsample_nearest_2x(x_cl: &[f32], c: usize, t_len: usize) -> Vec<f32> {
    let out_t = t_len * 2;
    let mut out = vec![0.0f32; c * out_t];
    for ch in 0..c {
        let src = &x_cl[ch * t_len..(ch + 1) * t_len];
        let dst = &mut out[ch * out_t..(ch + 1) * out_t];
        for t in 0..t_len {
            let v = src[t];
            dst[2 * t] = v;
            dst[2 * t + 1] = v;
        }
    }
    out
}

/// Concatenate `[C1, T]` and `[C2, T]` along channel axis -> `[C1 + C2, T]`.
pub fn concat_ch(a: &[f32], b: &[f32]) -> Vec<f32> {
    let mut out = Vec::with_capacity(a.len() + b.len());
    out.extend_from_slice(a);
    out.extend_from_slice(b);
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fast_exp_and_gelu_match_libm_to_1e6() {
        for i in -1000..=1000 {
            let x = (i as f32) * 0.01;
            let ax = x.abs();
            let u = ax * ax;
            let ref_exp = (-u).exp();
            let got_exp = fast_exp_neg_f32(u);
            assert!(
                (ref_exp - got_exp).abs() < 1e-6,
                "fast_exp_neg_f32({u}): ref={ref_exp} got={got_exp}"
            );
            // Reference GELU using libm exp
            let sign = if x < 0.0 { -1.0f32 } else { 1.0f32 };
            let axg = (x * std::f32::consts::FRAC_1_SQRT_2).abs();
            let t = 1.0f32 / (1.0f32 + 0.3275911f32 * axg);
            let poly = (((((1.061405429f32 * t - 1.453152027f32) * t) + 1.421413741f32) * t
                - 0.284496736f32)
                * t
                + 0.254829592f32)
                * t;
            let ref_gelu = 0.5f32 * x * (1.0f32 + sign * (1.0f32 - poly * (-axg * axg).exp()));
            let got_gelu = gelu(x);
            assert!(
                (ref_gelu - got_gelu).abs() < 1e-6,
                "gelu({x}): ref={ref_gelu} got={got_gelu}"
            );
        }
    }
}
