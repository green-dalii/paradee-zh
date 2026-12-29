#[cfg(not(target_arch = "wasm32"))]
use memmap2::Mmap;
use serde::Deserialize;
use std::collections::HashMap;
#[cfg(not(target_arch = "wasm32"))]
use std::fs::File;
use std::path::Path;

#[derive(Deserialize, Debug, Clone)]
pub struct TensorMeta {
    pub dtype: String,
    pub shape: Vec<usize>,
    pub offset: usize,
    pub nbytes: usize,
    pub scale_offset: Option<usize>,
}

#[derive(Deserialize)]
struct HeaderFile {
    voices: Vec<String>,
    vocab: HashMap<String, i64>,
    tensors: HashMap<String, TensorMeta>,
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

pub struct P8mFile {
    backing: Backing,
    data_offset: usize,
    pub voices: Vec<String>,
    pub vocab: HashMap<char, i64>,
    pub tensors: HashMap<String, TensorMeta>,
}

impl P8mFile {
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

    /// Construct from in-memory bytes (for WebAssembly / embedded assets without filesystem access).
    pub fn from_bytes(bytes: Vec<u8>) -> Result<Self, String> {
        Self::from_backing(Backing::Owned(bytes))
    }

    fn from_backing(backing: Backing) -> Result<Self, String> {
        let mmap = backing.as_bytes();
        if mmap.len() < 16 || &mmap[0..4] != b"P8M1" {
            return Err("invalid P8M1 header".to_string());
        }
        let n_voices = u32::from_le_bytes(mmap[4..8].try_into().unwrap()) as usize;
        let json_len = u32::from_le_bytes(mmap[8..12].try_into().unwrap()) as usize;
        let data_offset = u32::from_le_bytes(mmap[12..16].try_into().unwrap()) as usize;
        let hdr: HeaderFile = serde_json::from_slice(&mmap[16..16 + json_len])
            .map_err(|e| format!("bad P8M1 header json: {e}"))?;
        if hdr.voices.len() != n_voices {
            return Err(format!("voice count mismatch: header {} vs voices {:?}", n_voices, hdr.voices));
        }
        let mut vocab = HashMap::with_capacity(hdr.vocab.len());
        for (k, v) in hdr.vocab {
            let mut it = k.chars();
            if let (Some(c), None) = (it.next(), it.next()) {
                vocab.insert(c, v);
            }
        }
        Ok(Self {
            backing,
            data_offset,
            voices: hdr.voices,
            vocab,
            tensors: hdr.tensors,
        })
    }

    pub fn resolve_voice(&self, voice: &str) -> Result<(usize, &str), String> {
        if let Some(pos) = self.voices.iter().position(|v| v == voice) {
            return Ok((pos, self.voices[pos].as_str()));
        }
        let low = voice.to_ascii_lowercase();
        let pred = |v: &str| match low.as_str() {
            "zh" | "z" | "cmn" | "cn" => v.starts_with("zf_") || v.starts_with("zm_"),
            "en" | "a" | "us" => v.starts_with("af_") || v.starts_with("am_"),
            _ => false,
        };
        if let Some(pos) = self.voices.iter().position(|v| pred(v)) {
            return Ok((pos, self.voices[pos].as_str()));
        }
        Err(format!("unknown voice {voice:?}; available: {:?}", self.voices))
    }

    #[inline]
    pub fn in_vocab(&self, c: char) -> bool {
        self.vocab.contains_key(&c)
    }

    /// Strict OOV assertion (AGENTS.md #2): returns `[0, id_1, ..., id_k, 0]` or an error naming bad chars.
    pub fn encode_phonemes(&self, phonemes: &str) -> Result<Vec<i64>, String> {
        let mut ids = Vec::with_capacity(phonemes.chars().count() + 2);
        ids.push(0);
        let mut bad = Vec::new();
        for c in phonemes.chars() {
            if let Some(&id) = self.vocab.get(&c) {
                ids.push(id);
            } else if !bad.contains(&c) {
                bad.push(c);
            }
        }
        if !bad.is_empty() {
            return Err(format!("OOV phonemes {bad:?} not in vocab (ps={phonemes:?})"));
        }
        ids.push(0);
        Ok(ids)
    }

    #[inline]
    pub fn meta(&self, name: &str) -> &TensorMeta {
        self.tensors
            .get(name)
            .unwrap_or_else(|| panic!("missing tensor: {}", name))
    }

    #[inline]
    pub fn f32_slice(&self, name: &str) -> &[f32] {
        let m = self.meta(name);
        debug_assert_eq!(m.dtype, "f32");
        let start = self.data_offset + m.offset;
        let bytes = &self.backing.as_bytes()[start..start + m.nbytes];
        unsafe { std::slice::from_raw_parts(bytes.as_ptr() as *const f32, m.nbytes / 4) }
    }

    #[inline]
    pub fn dequant_into<'a>(&self, name: &str, scratch: &'a mut Vec<f32>) -> (&'a [f32], usize, usize) {
        let m = self.meta(name);
        let rows = m.shape[0];
        let cols: usize = m.shape[1..].iter().product::<usize>().max(1);
        let total = rows * cols;
        scratch.resize(total, 0.0);

        if m.dtype == "f32" {
            let src = self.f32_slice(name);
            scratch[..total].copy_from_slice(src);
        } else {
            let buf = self.backing.as_bytes();
            let q_start = self.data_offset + m.offset;
            let q_bytes = &buf[q_start..q_start + total];
            let s_start = self.data_offset + m.scale_offset.expect("missing scale_offset");
            let s_bytes = &buf[s_start..s_start + rows * 4];
            let scales = unsafe { std::slice::from_raw_parts(s_bytes.as_ptr() as *const f32, rows) };

            for r in 0..rows {
                let sc = scales[r];
                let q_row = &q_bytes[r * cols..(r + 1) * cols];
                let dst_row = &mut scratch[r * cols..(r + 1) * cols];
                for c in 0..cols {
                    dst_row[c] = (q_row[c] as i8 as f32) * sc;
                }
            }
        }
        (&scratch[..total], rows, cols)
    }

    #[inline]
    pub fn embed_row(&self, name: &str, row: usize, dst: &mut [f32], add: bool) {
        let m = self.meta(name);
        let dim = m.shape[1];
        if m.dtype == "f32" {
            let src = &self.f32_slice(name)[row * dim..(row + 1) * dim];
            if add {
                for i in 0..dim {
                    dst[i] += src[i];
                }
            } else {
                dst.copy_from_slice(src);
            }
        } else {
            let buf = self.backing.as_bytes();
            let q_start = self.data_offset + m.offset + row * dim;
            let q_row = &buf[q_start..q_start + dim];
            let s_start = self.data_offset + m.scale_offset.unwrap() + row * 4;
            let sc = f32::from_le_bytes(buf[s_start..s_start + 4].try_into().unwrap());
            if add {
                for i in 0..dim {
                    dst[i] += (q_row[i] as i8 as f32) * sc;
                }
            } else {
                for i in 0..dim {
                    dst[i] = (q_row[i] as i8 as f32) * sc;
                }
            }
        }
    }
}
