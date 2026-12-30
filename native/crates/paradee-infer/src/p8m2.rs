//! Zero-copy mmap / owned-bytes loader for Paradee v2.5 `P8M2` single-file containers.
//!
//! Supports per-output-channel symmetric `i8` + `f32` scales, IEEE-754 `f16` (pure-Rust decode),
//! `f32` micro-tensors, and 64-byte-aligned auxiliary blobs (`poly_compounds_gz`, `g2p_tables_gz`, `en_pg2p`).

#[cfg(not(target_arch = "wasm32"))]
use memmap2::Mmap;
use serde::Deserialize;
use std::collections::HashMap;
use std::fs::File;
use std::path::Path;

#[derive(Deserialize, Debug, Clone)]
pub struct TensorMetaV2 {
    pub dtype: String,
    pub shape: Vec<usize>,
    pub offset: usize,
    pub nbytes: usize,
    #[serde(default)]
    pub scale_offset: Option<usize>,
    #[serde(default)]
    pub scale_nbytes: Option<usize>,
}

#[derive(Deserialize, Debug, Clone)]
pub struct AuxBlobMeta {
    pub offset: usize,
    pub nbytes: usize,
}

#[derive(Deserialize, Debug, Clone)]
pub struct G2pCfg {
    pub vocab_size: usize,
    pub n_labels: usize,
    pub dim: usize,
    pub layers: usize,
    pub ffn: usize,
}

#[derive(Deserialize, Debug)]
pub struct HeaderV2 {
    pub format: String,
    pub version: String,
    pub voice: String,
    pub sample_rate: usize,
    pub mel_dim: usize,
    pub hop_length: usize,
    pub n_fft: usize,
    pub default_steps: usize,
    pub default_cfg: f32,
    pub default_temp: f32,
    pub sway_coef: f32,
    pub mel_mean: f32,
    pub mel_std: f32,
    pub g2p_cfg: G2pCfg,
    pub vocab: HashMap<String, i64>,
    pub s3_char_vocab: HashMap<String, i64>,
    pub aux_blobs: HashMap<String, AuxBlobMeta>,
    pub tensors: HashMap<String, TensorMetaV2>,
}

enum Backing {
    #[cfg(not(target_arch = "wasm32"))]
    Mmap(Mmap),
    Owned(Vec<u8>),
}

impl Backing {
    #[inline]
    fn as_bytes(&self) -> &[u8] {
        match self {
            #[cfg(not(target_arch = "wasm32"))]
            Backing::Mmap(m) => m,
            Backing::Owned(v) => v,
        }
    }
}

/// Exact IEEE-754 binary16 -> binary32 conversion (zero external crate, works on all targets/WASM).
#[inline(always)]
pub fn f16_to_f32(bits: u16) -> f32 {
    let sign = ((bits as u32) & 0x8000) << 16;
    let exp = ((bits >> 10) & 0x1F) as u32;
    let mant = (bits & 0x03FF) as u32;
    if exp == 0 {
        if mant == 0 {
            f32::from_bits(sign)
        } else {
            // Subnormal: value = (-1)^s * mant * 2^-24
            let val = (mant as f32) * (1.0f32 / 16_777_216.0f32);
            if sign != 0 { -val } else { val }
        }
    } else if exp == 31 {
        let f_bits = sign | 0x7F80_0000 | (mant << 13);
        f32::from_bits(f_bits)
    } else {
        let f_exp = (exp + 112) << 23;
        let f_mant = mant << 13;
        f32::from_bits(sign | f_exp | f_mant)
    }
}

/// Detect whether a `.p8m` file on disk starts with `b"P8M2"`.
pub fn is_p8m2_file(path: &Path) -> Result<bool, String> {
    use std::io::Read;
    let mut f = File::open(path).map_err(|e| format!("open {:?}: {e}", path))?;
    let mut magic = [0u8; 4];
    f.read_exact(&mut magic)
        .map_err(|e| format!("read magic {:?}: {e}", path))?;
    Ok(&magic == b"P8M2")
}

pub struct P8m2File {
    backing: Backing,
    data_offset: usize,
    pub header: HeaderV2,
    pub vocab: HashMap<char, i64>,
    pub s3_char_vocab: HashMap<char, i64>,
    small_cache: HashMap<String, Vec<f32>>,
}

impl P8m2File {
    #[cfg(not(target_arch = "wasm32"))]
    pub fn open(path: &Path) -> Result<Self, String> {
        let file = File::open(path).map_err(|e| format!("open {:?}: {e}", path))?;
        let mmap = unsafe { Mmap::map(&file).map_err(|e| format!("mmap {:?}: {e}", path))? };
        Self::from_backing(Backing::Mmap(mmap))
    }

    #[cfg(target_arch = "wasm32")]
    pub fn open(_path: &Path) -> Result<Self, String> {
        Err("filesystem mmap is unavailable on wasm32; use from_bytes()".to_string())
    }

    pub fn from_bytes(bytes: Vec<u8>) -> Result<Self, String> {
        Self::from_backing(Backing::Owned(bytes))
    }

    fn from_backing(backing: Backing) -> Result<Self, String> {
        let buf = backing.as_bytes();
        if buf.len() < 16 || &buf[0..4] != b"P8M2" {
            return Err("invalid P8M2 header".to_string());
        }
        let ver = u32::from_le_bytes(buf[4..8].try_into().unwrap());
        if ver != 2 {
            return Err(format!("unsupported P8M2 schema version {ver}"));
        }
        let json_len = u32::from_le_bytes(buf[8..12].try_into().unwrap()) as usize;
        let data_offset = u32::from_le_bytes(buf[12..16].try_into().unwrap()) as usize;
        let header: HeaderV2 = serde_json::from_slice(&buf[16..16 + json_len])
            .map_err(|e| format!("bad P8M2 header json: {e}"))?;
        let mut vocab = HashMap::with_capacity(header.vocab.len());
        for (k, &v) in &header.vocab {
            let mut it = k.chars();
            if let (Some(c), None) = (it.next(), it.next()) {
                vocab.insert(c, v);
            }
        }
        let mut s3_char_vocab = HashMap::with_capacity(header.s3_char_vocab.len());
        for (k, &v) in &header.s3_char_vocab {
            let mut it = k.chars();
            if let (Some(c), None) = (it.next(), it.next()) {
                s3_char_vocab.insert(c, v);
            }
        }
        let mut me = Self {
            backing,
            data_offset,
            header,
            vocab,
            s3_char_vocab,
            small_cache: HashMap::new(),
        };
        // Pre-decode all tiny 1D f16/f32 bias/norm/gamma vectors once (< 450 KB total)
        // so hot-loop `vec_f32(name)` is a zero-allocation `&[f32]` borrow!
        let small_names: Vec<String> = me
            .header
            .tensors
            .iter()
            .filter_map(|(k, m)| {
                let numel: usize = m.shape.iter().product();
                if m.dtype != "i8" && numel <= 4096 {
                    Some(k.clone())
                } else {
                    None
                }
            })
            .collect();
        for name in small_names {
            let mut v = Vec::new();
            me.dequant_into(&name, &mut v);
            me.small_cache.insert(name, v);
        }
        Ok(me)
    }

    #[inline]
    pub fn in_vocab(&self, c: char) -> bool {
        self.vocab.contains_key(&c)
    }

    #[inline]
    pub fn aux_slice(&self, name: &str) -> Result<&[u8], String> {
        let m = self
            .header
            .aux_blobs
            .get(name)
            .ok_or_else(|| format!("missing aux blob: {name}"))?;
        let start = self.data_offset + m.offset;
        Ok(&self.backing.as_bytes()[start..start + m.nbytes])
    }

    #[inline]
    pub fn meta(&self, name: &str) -> &TensorMetaV2 {
        self.header
            .tensors
            .get(name)
            .unwrap_or_else(|| panic!("missing P8M2 tensor: {name}"))
    }

    /// Decode any tensor (`i8`, `f16`, or `f32`) into `scratch` as contiguous `f32`.
    /// Returns `(slice, rows=shape[0], cols=prod(shape[1..]))`.
    #[inline]
    pub fn dequant_into<'a>(&self, name: &str, scratch: &'a mut Vec<f32>) -> (&'a [f32], usize, usize) {
        let m = self.meta(name);
        let rows = m.shape[0];
        let cols: usize = m.shape[1..].iter().product::<usize>().max(1);
        let total = rows * cols;
        if scratch.len() < total {
            scratch.resize(total, 0.0);
        }
        let buf = self.backing.as_bytes();
        let start = self.data_offset + m.offset;

        match m.dtype.as_str() {
            "f32" => {
                let bytes = &buf[start..start + total * 4];
                let src = unsafe { std::slice::from_raw_parts(bytes.as_ptr() as *const f32, total) };
                scratch[..total].copy_from_slice(src);
            }
            "f16" => {
                let bytes = &buf[start..start + total * 2];
                let src = unsafe { std::slice::from_raw_parts(bytes.as_ptr() as *const u16, total) };
                for (dst, &v) in scratch[..total].iter_mut().zip(src.iter()) {
                    *dst = f16_to_f32(u16::from_le(v));
                }
            }
            "i8" => {
                let q_bytes = &buf[start..start + total];
                let s_start = self.data_offset + m.scale_offset.expect("missing scale_offset");
                let s_bytes = &buf[s_start..s_start + rows * 4];
                let scales = unsafe { std::slice::from_raw_parts(s_bytes.as_ptr() as *const f32, rows) };
                for (r, &sc) in scales.iter().enumerate() {
                    let q_row = &q_bytes[r * cols..(r + 1) * cols];
                    let dst_row = &mut scratch[r * cols..(r + 1) * cols];
                    let mut qc = q_row.chunks_exact(8);
                    let mut dc = dst_row.chunks_exact_mut(8);
                    for (qb, db) in qc.by_ref().zip(dc.by_ref()) {
                        db[0] = (qb[0] as i8 as f32) * sc;
                        db[1] = (qb[1] as i8 as f32) * sc;
                        db[2] = (qb[2] as i8 as f32) * sc;
                        db[3] = (qb[3] as i8 as f32) * sc;
                        db[4] = (qb[4] as i8 as f32) * sc;
                        db[5] = (qb[5] as i8 as f32) * sc;
                        db[6] = (qb[6] as i8 as f32) * sc;
                        db[7] = (qb[7] as i8 as f32) * sc;
                    }
                    for (d, &q) in dc.into_remainder().iter_mut().zip(qc.remainder().iter()) {
                        *d = (q as i8 as f32) * sc;
                    }
                }
            }
            other => panic!("unsupported P8M2 dtype {other} for {name}"),
        }
        (&scratch[..total], rows, cols)
    }

    /// Zero-copy raw slices `(q_bytes, scales, rows, cols)` for a per-channel `i8` weight tensor.
    #[inline]
    pub fn raw_i8_parts(&self, name: &str) -> Option<(&[u8], &[f32], usize, usize)> {
        let m = self.meta(name);
        if m.dtype != "i8" {
            return None;
        }
        let rows = m.shape[0];
        let cols: usize = m.shape[1..].iter().product::<usize>().max(1);
        let total = rows * cols;
        let buf = self.backing.as_bytes();
        let start = self.data_offset + m.offset;
        let q_bytes = &buf[start..start + total];
        let s_start = self.data_offset + m.scale_offset?;
        let s_bytes = &buf[s_start..s_start + rows * 4];
        let scales = unsafe { std::slice::from_raw_parts(s_bytes.as_ptr() as *const f32, rows) };
        Some((q_bytes, scales, rows, cols))
    }

    /// Borrow a pre-decoded small vector (`f16`/`f32`, <=4096 elems) if cached.
    #[inline]
    pub fn try_vec_f32(&self, name: &str) -> Option<&[f32]> {
        self.small_cache.get(name).map(|v| v.as_slice())
    }

    /// Borrow a pre-decoded small 1D vector (`f16`/`f32`, <=4096 elems) with ZERO allocation.
    #[inline]
    pub fn vec_f32(&self, name: &str) -> &[f32] {
        self.small_cache
            .get(name)
            .map(|v| v.as_slice())
            .unwrap_or_else(|| panic!("tensor {name} not in small_cache"))
    }

    /// Look up one row of an embedding matrix (`[V, D]`) in `i8` / `f16` / `f32` without decoding the whole matrix.
    #[inline]
    pub fn embed_row(&self, name: &str, row: usize, dst: &mut [f32], add: bool) {
        let m = self.meta(name);
        let dim = m.shape[1];
        debug_assert!(row < m.shape[0] && dst.len() == dim);
        let buf = self.backing.as_bytes();
        let base = self.data_offset + m.offset;
        match m.dtype.as_str() {
            "f32" => {
                let off = base + row * dim * 4;
                let src = unsafe { std::slice::from_raw_parts(buf[off..].as_ptr() as *const f32, dim) };
                if add {
                    for i in 0..dim { dst[i] += src[i]; }
                } else {
                    dst.copy_from_slice(src);
                }
            }
            "f16" => {
                let off = base + row * dim * 2;
                let src = unsafe { std::slice::from_raw_parts(buf[off..].as_ptr() as *const u16, dim) };
                if add {
                    for i in 0..dim { dst[i] += f16_to_f32(u16::from_le(src[i])); }
                } else {
                    for i in 0..dim { dst[i] = f16_to_f32(u16::from_le(src[i])); }
                }
            }
            "i8" => {
                let q_off = base + row * dim;
                let q_row = &buf[q_off..q_off + dim];
                let s_off = self.data_offset + m.scale_offset.unwrap() + row * 4;
                let sc = f32::from_le_bytes(buf[s_off..s_off + 4].try_into().unwrap());
                if add {
                    for i in 0..dim { dst[i] += (q_row[i] as i8 as f32) * sc; }
                } else {
                    for i in 0..dim { dst[i] = (q_row[i] as i8 as f32) * sc; }
                }
            }
            other => panic!("unsupported embed dtype {other}"),
        }
    }
}
