use crate::p8m::P8mFile;

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub enum BlasBackend {
    MatrixMultiply,
    #[cfg(target_os = "macos")]
    Accelerate,
}

#[cfg(target_os = "macos")]
#[link(name = "Accelerate", kind = "framework")]
extern "C" {
    fn cblas_sgemm(
        order: i32,
        trans_a: i32,
        trans_b: i32,
        m: i32,
        n: i32,
        k: i32,
        alpha: f32,
        a: *const f32,
        lda: i32,
        b: *const f32,
        ldb: i32,
        beta: f32,
        c: *mut f32,
        ldc: i32,
    );
}

/// General matrix multiply: C[m, n] = alpha * op(A) * op(B) + beta * C (row-major).
/// If `trans_b` is true: A is [m, k], B is [n, k] (so op(B) = B^T).
/// If `trans_b` is false: A is [m, k], B is [k, n].
#[inline]
pub fn sgemm(
    backend: BlasBackend,
    trans_a: bool,
    trans_b: bool,
    m: usize,
    n: usize,
    k: usize,
    alpha: f32,
    a: &[f32],
    lda: usize,
    b: &[f32],
    ldb: usize,
    beta: f32,
    c: &mut [f32],
    ldc: usize,
) {
    match backend {
        #[cfg(target_os = "macos")]
        BlasBackend::Accelerate => {
            const CBLAS_ROW_MAJOR: i32 = 101;
            const CBLAS_NO_TRANS: i32 = 111;
            const CBLAS_TRANS: i32 = 112;
            unsafe {
                cblas_sgemm(
                    CBLAS_ROW_MAJOR,
                    if trans_a { CBLAS_TRANS } else { CBLAS_NO_TRANS },
                    if trans_b { CBLAS_TRANS } else { CBLAS_NO_TRANS },
                    m as i32,
                    n as i32,
                    k as i32,
                    alpha,
                    a.as_ptr(),
                    lda as i32,
                    b.as_ptr(),
                    ldb as i32,
                    beta,
                    c.as_mut_ptr(),
                    ldc as i32,
                );
            }
        }
        BlasBackend::MatrixMultiply => {
            let (rsa, csa) = if trans_a { (1isize, lda as isize) } else { (lda as isize, 1isize) };
            let (rsb, csb) = if trans_b { (1isize, ldb as isize) } else { (ldb as isize, 1isize) };
            unsafe {
                matrixmultiply::sgemm(
                    m,
                    k,
                    n,
                    alpha,
                    a.as_ptr(),
                    rsa,
                    csa,
                    b.as_ptr(),
                    rsb,
                    csb,
                    beta,
                    c.as_mut_ptr(),
                    ldc as isize,
                    1,
                );
            }
        }
    }
}

/// Reusable scratch buffers to keep peak RSS tiny and avoid hot-loop heap churn.
pub struct Scratch {
    pub w: Vec<f32>,
    pub col: Vec<f32>,
    pub b1: Vec<f32>,
    pub b2: Vec<f32>,
    pub b3: Vec<f32>,
    pub backend: BlasBackend,
}

impl Scratch {
    pub fn new(backend: BlasBackend) -> Self {
        Self {
            w: Vec::with_capacity(512 * 1024),
            col: Vec::with_capacity(1024 * 1024),
            b1: Vec::new(),
            b2: Vec::new(),
            b3: Vec::new(),
            backend,
        }
    }
}

/// Linear on row-major `[M, K]` -> `[M, N]` using weight `[N, K]` and optional bias `[N]`.
pub fn linear(
    p8m: &P8mFile,
    sc: &mut Scratch,
    x: &[f32],
    m: usize,
    w_name: &str,
    b_name: Option<&str>,
) -> Vec<f32> {
    let (w, n, k) = p8m.dequant_into(w_name, &mut sc.w);
    debug_assert_eq!(x.len(), m * k);
    let mut out = vec![0.0f32; m * n];
    sgemm(sc.backend, false, true, m, n, k, 1.0, x, k, w, k, 0.0, &mut out, n);
    if let Some(bn) = b_name {
        let b = p8m.f32_slice(bn);
        for row in 0..m {
            let o = &mut out[row * n..(row + 1) * n];
            for j in 0..n {
                o[j] += b[j];
            }
        }
    }
    out
}

/// 1D convolution on channel-first `[C_in, L_in]` -> `[C_out, L_out]`.
/// Supports arbitrary `k_size`, `stride`, `pad`, `groups == 1`.
pub fn conv1d(
    p8m: &P8mFile,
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
        // Direct GEMM: W[C_out, C_in] @ X[C_in, L] -> Out[C_out, L]
        sgemm(sc.backend, false, false, c_out, l_out, c_in, 1.0, w, c_in, x, l_in, 0.0, &mut out, l_out);
    } else {
        // im2col into col[c_in * k_size, l_out], then W[C_out, ck] @ col[ck, l_out] -> Out[C_out, l_out]
        sc.col.resize(ck * l_out, 0.0);
        for c in 0..c_in {
            let x_c = &x[c * l_in..(c + 1) * l_in];
            for ki in 0..k_size {
                let dst = &mut sc.col[(c * k_size + ki) * l_out..(c * k_size + ki + 1) * l_out];
                if stride == 1 {
                    let shift = ki as isize - pad as isize;
                    for t in 0..l_out {
                        let src_t = t as isize + shift;
                        dst[t] = if src_t >= 0 && (src_t as usize) < l_in {
                            x_c[src_t as usize]
                        } else {
                            0.0
                        };
                    }
                } else {
                    for t in 0..l_out {
                        let src_t = (t * stride + ki) as isize - pad as isize;
                        dst[t] = if src_t >= 0 && (src_t as usize) < l_in {
                            x_c[src_t as usize]
                        } else {
                            0.0
                        };
                    }
                }
            }
        }
        sgemm(sc.backend, false, false, c_out, l_out, ck, 1.0, w, ck, &sc.col[..ck * l_out], l_out, 0.0, &mut out, l_out);
    }

    if let Some(bn) = b_name {
        let b = p8m.f32_slice(bn);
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
pub fn conv1d_dw(
    p8m: &P8mFile,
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
    let b = p8m.f32_slice(b_name);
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

/// Depthwise ConvTranspose1d (`k=3, stride=2, pad=1, output_padding=1, groups=C`) on `[C, L]` -> `[C, 2*L]`.
pub fn conv_transpose1d_dw_k3_s2(
    p8m: &P8mFile,
    sc: &mut Scratch,
    x: &[f32],
    c_ch: usize,
    l: usize,
    w_name: &str,
    b_name: &str,
) -> Vec<f32> {
    let (w, rows, cols) = p8m.dequant_into(w_name, &mut sc.w);
    debug_assert_eq!(rows, c_ch);
    debug_assert_eq!(cols, 3);
    let b = p8m.f32_slice(b_name);
    let l_out = l * 2;
    let mut out = vec![0.0f32; c_ch * l_out];
    for c in 0..c_ch {
        let w0 = w[c * 3];
        let w1 = w[c * 3 + 1];
        let w2 = w[c * 3 + 2];
        let bv = b[c];
        let xc = &x[c * l..(c + 1) * l];
        let oc = &mut out[c * l_out..(c + 1) * l_out];
        oc.fill(bv);
        for t in 0..l {
            let v = xc[t];
            let base = (t * 2) as isize - 1;
            if base >= 0 {
                oc[base as usize] += v * w0;
            }
            oc[(base + 1) as usize] += v * w1;
            if ((base + 2) as usize) < l_out {
                oc[(base + 2) as usize] += v * w2;
            }
        }
    }
    out
}

/// Nearest-neighbor 2x upsample on `[C, L]` -> `[C, 2*L]`.
pub fn upsample_nearest_2x(x: &[f32], c_ch: usize, l: usize) -> Vec<f32> {
    let mut out = vec![0.0f32; c_ch * l * 2];
    for c in 0..c_ch {
        let src = &x[c * l..(c + 1) * l];
        let dst = &mut out[c * (2 * l)..(c + 1) * (2 * l)];
        for t in 0..l {
            let v = src[t];
            dst[2 * t] = v;
            dst[2 * t + 1] = v;
        }
    }
    out
}

/// Transpose `[A, B]` -> `[B, A]`.
pub fn transpose_2d(x: &[f32], a: usize, b: usize) -> Vec<f32> {
    let mut out = vec![0.0f32; a * b];
    for i in 0..a {
        for j in 0..b {
            out[j * a + i] = x[i * b + j];
        }
    }
    out
}

/// Bidirectional 1-layer LSTM on `[T, in_dim]` -> `[T, 2 * h_dim]`.
/// Fuses `X @ W_ih^T` across all `T` steps into a single SGEMM per direction!
pub fn bilstm(
    p8m: &P8mFile,
    sc: &mut Scratch,
    x: &[f32],
    t_len: usize,
    in_dim: usize,
    prefix: &str,
) -> Vec<f32> {
    let w_ih_meta = p8m.meta(&format!("{prefix}.weight_ih_l0"));
    let h4 = w_ih_meta.shape[0];
    let h = h4 / 4;
    let mut out = vec![0.0f32; t_len * (2 * h)];

    for rev in [false, true] {
        let suf = if rev { "_l0_reverse" } else { "_l0" };
        // 1. Precompute gates_x[T, 4H] = X[T, in_dim] @ W_ih[4H, in_dim]^T + b_ih + b_hh
        let (w_ih, r1, c1) = p8m.dequant_into(&format!("{prefix}.weight_ih{suf}"), &mut sc.w);
        debug_assert_eq!((r1, c1), (h4, in_dim));
        let mut gx = vec![0.0f32; t_len * h4];
        sgemm(sc.backend, false, true, t_len, h4, in_dim, 1.0, x, in_dim, w_ih, in_dim, 0.0, &mut gx, h4);
        let b_ih = p8m.f32_slice(&format!("{prefix}.bias_ih{suf}"));
        let b_hh = p8m.f32_slice(&format!("{prefix}.bias_hh{suf}"));
        let mut bias = vec![0.0f32; h4];
        for i in 0..h4 {
            bias[i] = b_ih[i] + b_hh[i];
        }
        for t in 0..t_len {
            let row = &mut gx[t * h4..(t + 1) * h4];
            for i in 0..h4 {
                row[i] += bias[i];
            }
        }

        // 2. Unpack W_hh[4H, H] once
        let (w_hh, r2, c2) = p8m.dequant_into(&format!("{prefix}.weight_hh{suf}"), &mut sc.w);
        debug_assert_eq!((r2, c2), (h4, h));

        let mut h_state = vec![0.0f32; h];
        let mut c_state = vec![0.0f32; h];
        let mut gh = vec![0.0f32; h4];

        for step in 0..t_len {
            let t = if rev { t_len - 1 - step } else { step };
            let gx_row = &gx[t * h4..(t + 1) * h4];
            // gh = W_hh @ h_state (tight inner dot product, H=96 -> 384x96 = 36k FMAs)
            for row in 0..h4 {
                let wr = &w_hh[row * h..(row + 1) * h];
                let mut sum = gx_row[row];
                for j in 0..h {
                    sum += wr[j] * h_state[j];
                }
                gh[row] = sum;
            }
            let out_off = t * (2 * h) + if rev { h } else { 0 };
            for j in 0..h {
                let i_g = sigmoid(gh[j]);
                let f_g = sigmoid(gh[h + j]);
                let g_g = gh[2 * h + j].tanh();
                let o_g = sigmoid(gh[3 * h + j]);
                let cn = f_g * c_state[j] + i_g * g_g;
                let hn = o_g * cn.tanh();
                c_state[j] = cn;
                h_state[j] = hn;
                out[out_off + j] = hn;
            }
        }
    }
    out
}

#[inline(always)]
pub fn sigmoid(x: f32) -> f32 {
    1.0 / (1.0 + (-x).exp())
}

/// Exact GELU: 0.5 * x * (1 + erf(x / sqrt(2))).
#[inline(always)]
pub fn gelu_exact(x: f32) -> f32 {
    // Abramowitz & Stegun 7.1.26 erf approximation: max error < 1.5e-7
    let z = x * std::f32::consts::FRAC_1_SQRT_2;
    let sign = if z < 0.0 { -1.0f32 } else { 1.0f32 };
    let az = z.abs();
    let t = 1.0 / (1.0 + 0.3275911 * az);
    let poly = t * (0.254829592 + t * (-0.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429))));
    let erf = sign * (1.0 - poly * (-az * az).exp());
    0.5 * x * (1.0 + erf)
}

/// NewGELUActivation (transformers `gelu_new`): 0.5 * x * (1 + tanh(sqrt(2/pi) * (x + 0.044715 * x^3))).
#[inline(always)]
pub fn gelu_new(x: f32) -> f32 {
    const SQRT_2_OVER_PI: f32 = 0.7978845608028654;
    0.5 * x * (1.0 + (SQRT_2_OVER_PI * (x + 0.044715 * x * x * x)).tanh())
}

#[inline(always)]
pub fn leaky_relu_inplace(x: &mut [f32], slope: f32) {
    for v in x.iter_mut() {
        if *v < 0.0 {
            *v *= slope;
        }
    }
}

/// LayerNorm on last dim of `[M, D]` in-place.
pub fn layer_norm_inplace(x: &mut [f32], m: usize, d: usize, weight: &[f32], bias: &[f32], eps: f32) {
    let inv_d = 1.0 / (d as f32);
    for r in 0..m {
        let row = &mut x[r * d..(r + 1) * d];
        let mut mean = 0.0f32;
        for &v in row.iter() {
            mean += v;
        }
        mean *= inv_d;
        let mut var = 0.0f32;
        for &v in row.iter() {
            let dv = v - mean;
            var += dv * dv;
        }
        let inv_std = 1.0 / (var * inv_d + eps).sqrt();
        for j in 0..d {
            row[j] = (row[j] - mean) * inv_std * weight[j] + bias[j];
        }
    }
}

/// Channel-first LayerNorm across C at each timestep t of `[C, L]` (Kokoro TextEncoder LayerNorm).
pub fn layer_norm_ch_first_inplace(x: &mut [f32], c: usize, l: usize, gamma: &[f32], beta: &[f32], eps: f32) {
    let inv_c = 1.0 / (c as f32);
    for t in 0..l {
        let mut mean = 0.0f32;
        for ch in 0..c {
            mean += x[ch * l + t];
        }
        mean *= inv_c;
        let mut var = 0.0f32;
        for ch in 0..c {
            let dv = x[ch * l + t] - mean;
            var += dv * dv;
        }
        let inv_std = 1.0 / (var * inv_c + eps).sqrt();
        for ch in 0..c {
            let idx = ch * l + t;
            x[idx] = (x[idx] - mean) * inv_std * gamma[ch] + beta[ch];
        }
    }
}

/// AdaLayerNorm on `[T, C]` in-place (style `s` -> `fc` -> `[gamma, beta]` of len `2*C`).
pub fn ada_layer_norm_inplace(
    p8m: &P8mFile,
    sc: &mut Scratch,
    x: &mut [f32],
    t_len: usize,
    c: usize,
    s: &[f32],
    prefix: &str,
) {
    let gb = linear(p8m, sc, s, 1, &format!("{prefix}.fc.weight"), Some(&format!("{prefix}.fc.bias")));
    let (gamma, beta) = gb.split_at(c);
    let inv_c = 1.0 / (c as f32);
    for t in 0..t_len {
        let row = &mut x[t * c..(t + 1) * c];
        let mut mean = 0.0f32;
        for &v in row.iter() {
            mean += v;
        }
        mean *= inv_c;
        let mut var = 0.0f32;
        for &v in row.iter() {
            let dv = v - mean;
            var += dv * dv;
        }
        let inv_std = 1.0 / (var * inv_c + 1e-5).sqrt();
        for j in 0..c {
            row[j] = (1.0 + gamma[j]) * ((row[j] - mean) * inv_std) + beta[j];
        }
    }
}

/// AdaIN1d on channel-first `[C, L]` in-place:
/// `norm = InstanceNorm1d(affine=True)(x)`, then `(1 + gamma) * norm + beta`.
pub fn adain1d_inplace(
    p8m: &P8mFile,
    sc: &mut Scratch,
    x: &mut [f32],
    c: usize,
    l: usize,
    s: &[f32],
    prefix: &str,
) {
    let gb = linear(p8m, sc, s, 1, &format!("{prefix}.fc.weight"), Some(&format!("{prefix}.fc.bias")));
    let (gamma, beta) = gb.split_at(c);
    let nw = p8m.f32_slice(&format!("{prefix}.norm.weight"));
    let nb = p8m.f32_slice(&format!("{prefix}.norm.bias"));
    let inv_l = 1.0 / (l as f32);
    for ch in 0..c {
        let row = &mut x[ch * l..(ch + 1) * l];
        let mut mean = 0.0f32;
        for &v in row.iter() {
            mean += v;
        }
        mean *= inv_l;
        let mut var = 0.0f32;
        for &v in row.iter() {
            let dv = v - mean;
            var += dv * dv;
        }
        let inv_std = 1.0 / (var * inv_l + 1e-5).sqrt();
        let g1 = 1.0 + gamma[ch];
        let scale = g1 * nw[ch] * inv_std;
        let shift = g1 * nb[ch] + beta[ch];
        for v in row.iter_mut() {
            *v = (*v - mean) * scale + shift;
        }
    }
}

/// Kokoro `AdainResBlk1d` on `[dim_in, L]` -> `[dim_out, L_out]`.
pub fn adain_resblk1d(
    p8m: &P8mFile,
    sc: &mut Scratch,
    x: &[f32],
    dim_in: usize,
    dim_out: usize,
    l: usize,
    s: &[f32],
    upsample: bool,
    prefix: &str,
) -> (Vec<f32>, usize) {
    // Residual branch
    let mut r = x.to_vec();
    adain1d_inplace(p8m, sc, &mut r, dim_in, l, s, &format!("{prefix}.norm1"));
    leaky_relu_inplace(&mut r, 0.2);
    let (r, l2) = if upsample {
        (
            conv_transpose1d_dw_k3_s2(
                p8m,
                sc,
                &r,
                dim_in,
                l,
                &format!("{prefix}.pool.weight"),
                &format!("{prefix}.pool.bias"),
            ),
            l * 2,
        )
    } else {
        (r, l)
    };
    let (mut r, l2) = conv1d(
        p8m,
        sc,
        &r,
        dim_in,
        l2,
        &format!("{prefix}.conv1.weight"),
        Some(&format!("{prefix}.conv1.bias")),
        3,
        1,
        1,
    );
    adain1d_inplace(p8m, sc, &mut r, dim_out, l2, s, &format!("{prefix}.norm2"));
    leaky_relu_inplace(&mut r, 0.2);
    let (mut r, l2) = conv1d(
        p8m,
        sc,
        &r,
        dim_out,
        l2,
        &format!("{prefix}.conv2.weight"),
        Some(&format!("{prefix}.conv2.bias")),
        3,
        1,
        1,
    );

    // Shortcut branch
    let sc_x = if upsample {
        upsample_nearest_2x(x, dim_in, l)
    } else {
        x.to_vec()
    };
    let sc_out = if dim_in != dim_out {
        conv1d(p8m, sc, &sc_x, dim_in, l2, &format!("{prefix}.conv1x1.weight"), None, 1, 1, 0).0
    } else {
        sc_x
    };

    let inv_sqrt2 = std::f32::consts::FRAC_1_SQRT_2;
    for i in 0..r.len() {
        r[i] = (r[i] + sc_out[i]) * inv_sqrt2;
    }
    (r, l2)
}

/// Concatenate channel-first slices `[C_i, L]` along channel dim.
pub fn concat_ch_first(parts: &[&[f32]]) -> Vec<f32> {
    let total: usize = parts.iter().map(|p| p.len()).sum();
    let mut out = Vec::with_capacity(total);
    for p in parts {
        out.extend_from_slice(p);
    }
    out
}
