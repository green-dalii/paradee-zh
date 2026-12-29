//! Zero-copy mmap reader for `paradee_g2p.bin` (PG2P v1) with a small per-table LRU block cache.
//! Keeps resident RAM < 2 MB while serving all 1,075,820 dictionary entries with O(log B) lookup
//! and native prefix queries (for jieba DAG & pypinyin forward max-match) without building huge
//! in-memory HashMaps or tries!

use flate2::read::ZlibDecoder;
#[cfg(not(target_arch = "wasm32"))]
use memmap2::Mmap;
use serde::Deserialize;
use std::cell::RefCell;
use std::collections::HashMap;
#[cfg(not(target_arch = "wasm32"))]
use std::fs::File;
use std::io::Read;
use std::path::Path;

#[derive(Deserialize, Debug)]
struct SectionMeta {
    offset: usize,
    nbytes: usize,
}

#[derive(Deserialize, Debug)]
struct Toc {
    initials: Vec<String>,
    finals: Vec<String>,
    syllables: Vec<[u16; 2]>,
    jieba_pos: Vec<String>,
    jieba_total_freq: f64,
    en_ipa_syms: Vec<String>,
    en_pos_tags: Vec<String>,
    en_letters: HashMap<String, String>,
    posseg_states: Vec<String>,
    #[allow(dead_code)]
    finalseg_states: Vec<String>,
    sections: HashMap<String, SectionMeta>,
}

/// Compact in-RAM LRU cache for decompressed 24 KB blocks (e.g., 16 blocks = 384 KB max).
struct BlockCache {
    cap: usize,
    /// `(block_idx, raw_bytes)` with most-recently-used at the back.
    slots: Vec<(usize, Vec<u8>)>,
}

impl BlockCache {
    fn new(cap: usize) -> Self {
        Self {
            cap,
            slots: Vec::with_capacity(cap),
        }
    }

    fn get_or_load<F>(&mut self, block_idx: usize, load: F) -> &[u8]
    where
        F: FnOnce() -> Vec<u8>,
    {
        if let Some(pos) = self.slots.iter().position(|(idx, _)| *idx == block_idx) {
            let last = self.slots.len() - 1;
            if pos != last {
                let item = self.slots.remove(pos);
                self.slots.push(item);
            }
            return &self.slots.last().unwrap().1;
        }
        let data = load();
        if self.slots.len() >= self.cap {
            self.slots.remove(0);
        }
        self.slots.push((block_idx, data));
        &self.slots.last().unwrap().1
    }
}

/// Result of a combined exact+prefix query on a sorted block-KV store.
#[derive(Debug, Clone)]
pub enum KvQuery {
    /// Neither an exact match nor a prefix of any key in the dictionary.
    None,
    /// Strict prefix of at least one longer key, but not itself a key.
    PrefixOnly,
    /// Exact match (with value bytes) AND `has_longer` indicates if any longer key starts with this key.
    Exact { val: Vec<u8>, has_longer: bool },
}

pub struct BlockKvTable {
    sec_off: usize,
    n_blocks: usize,
    fixed_vlen: usize,
    fk_base: usize,
    comp_base: usize,
    cache: RefCell<BlockCache>,
}

impl BlockKvTable {
    fn empty() -> Self {
        Self {
            sec_off: 0,
            n_blocks: 0,
            fixed_vlen: 0,
            fk_base: 0,
            comp_base: 0,
            cache: RefCell::new(BlockCache::new(0)),
        }
    }

    fn from_section(mmap: &[u8], sec_off: usize, cache_blocks: usize) -> Self {
        let s = &mmap[sec_off..];
        let n_blocks = u32::from_le_bytes(s[0..4].try_into().unwrap()) as usize;
        let fk_len = u32::from_le_bytes(s[4..8].try_into().unwrap()) as usize;
        let fixed_vlen = u32::from_le_bytes(s[8..12].try_into().unwrap()) as usize;
        let fk_base = 12 + n_blocks * 16;
        let comp_base = fk_base + fk_len;
        Self {
            sec_off,
            n_blocks,
            fixed_vlen,
            fk_base,
            comp_base,
            cache: RefCell::new(BlockCache::new(cache_blocks)),
        }
    }

    #[inline]
    fn block_meta(&self, mmap: &[u8], bi: usize) -> (usize, usize, usize, usize, usize) {
        let base = self.sec_off + 12 + bi * 16;
        let fk_off = u32::from_le_bytes(mmap[base..base + 4].try_into().unwrap()) as usize;
        let fk_len = u16::from_le_bytes(mmap[base + 4..base + 6].try_into().unwrap()) as usize;
        let raw_len = u16::from_le_bytes(mmap[base + 6..base + 8].try_into().unwrap()) as usize;
        let comp_off = u32::from_le_bytes(mmap[base + 8..base + 12].try_into().unwrap()) as usize;
        let comp_len = u32::from_le_bytes(mmap[base + 12..base + 16].try_into().unwrap()) as usize;
        (fk_off, fk_len, raw_len, comp_off, comp_len)
    }

    #[inline]
    fn first_key<'a>(&self, mmap: &'a [u8], bi: usize) -> &'a [u8] {
        let (fk_off, fk_len, _, _, _) = self.block_meta(mmap, bi);
        let start = self.sec_off + self.fk_base + fk_off;
        &mmap[start..start + fk_len]
    }

    fn decompress_block(&self, mmap: &[u8], bi: usize) -> Vec<u8> {
        let (_, _, raw_len, comp_off, comp_len) = self.block_meta(mmap, bi);
        let start = self.sec_off + self.comp_base + comp_off;
        let comp = &mmap[start..start + comp_len];
        let mut dec = ZlibDecoder::new(comp);
        let mut raw = Vec::with_capacity(raw_len);
        dec.read_to_end(&mut raw).expect("zlib block corrupt");
        debug_assert_eq!(raw.len(), raw_len);
        raw
    }

    /// Exact lookup of `key`.
    pub fn get(&self, mmap: &[u8], key: &[u8]) -> Option<Vec<u8>> {
        if self.n_blocks == 0 {
            return None;
        }
        let mut lo = 0isize;
        let mut hi = (self.n_blocks as isize) - 1;
        let mut cand = -1isize;
        while lo <= hi {
            let mid = (lo + hi) >> 1;
            if self.first_key(mmap, mid as usize) <= key {
                cand = mid;
                lo = mid + 1;
            } else {
                hi = mid - 1;
            }
        }
        if cand < 0 {
            return None;
        }
        let bi = cand as usize;
        let mut cache = self.cache.borrow_mut();
        let raw = cache.get_or_load(bi, || self.decompress_block(mmap, bi));
        let mut pos = 0usize;
        let mut prev = Vec::with_capacity(64);
        while pos < raw.len() {
            let lcp = raw[pos] as usize;
            let suf_len = raw[pos + 1] as usize;
            pos += 2;
            prev.truncate(lcp);
            prev.extend_from_slice(&raw[pos..pos + suf_len]);
            pos += suf_len;
            let vlen = if self.fixed_vlen != 0 {
                self.fixed_vlen
            } else {
                let vl = raw[pos] as usize;
                pos += 1;
                vl
            };
            let val = &raw[pos..pos + vlen];
            pos += vlen;
            match prev.as_slice().cmp(key) {
                std::cmp::Ordering::Equal => return Some(val.to_vec()),
                std::cmp::Ordering::Greater => return None,
                std::cmp::Ordering::Less => {}
            }
        }
        None
    }

    /// Combined exact + prefix query: checks if `key` exists AND whether any strictly longer key
    /// in the sorted dictionary starts with `key` (works cleanly across block boundaries!).
    pub fn query_prefix(&self, mmap: &[u8], key: &[u8]) -> KvQuery {
        if self.n_blocks == 0 {
            return KvQuery::None;
        }
        // Find last block whose first_key <= key (or block 0 if key < block[0].first_key)
        let mut lo = 0isize;
        let mut hi = (self.n_blocks as isize) - 1;
        let mut cand = -1isize;
        while lo <= hi {
            let mid = (lo + hi) >> 1;
            if self.first_key(mmap, mid as usize) <= key {
                cand = mid;
                lo = mid + 1;
            } else {
                hi = mid - 1;
            }
        }
        if cand < 0 {
            // key < block 0's first_key: could still be a strict prefix of block 0's first_key!
            return if self.first_key(mmap, 0).starts_with(key) {
                KvQuery::PrefixOnly
            } else {
                KvQuery::None
            };
        }
        let bi = cand as usize;
        let next_fk_starts = if bi + 1 < self.n_blocks {
            self.first_key(mmap, bi + 1).starts_with(key)
        } else {
            false
        };

        let mut cache = self.cache.borrow_mut();
        let raw = cache.get_or_load(bi, || self.decompress_block(mmap, bi));
        let mut pos = 0usize;
        let mut prev = Vec::with_capacity(64);
        let mut exact_val: Option<Vec<u8>> = None;

        while pos < raw.len() {
            let lcp = raw[pos] as usize;
            let suf_len = raw[pos + 1] as usize;
            pos += 2;
            prev.truncate(lcp);
            prev.extend_from_slice(&raw[pos..pos + suf_len]);
            pos += suf_len;
            let vlen = if self.fixed_vlen != 0 {
                self.fixed_vlen
            } else {
                let vl = raw[pos] as usize;
                pos += 1;
                vl
            };
            let val = &raw[pos..pos + vlen];
            pos += vlen;

            if exact_val.is_some() {
                // This is the very next key after the exact match
                let has_longer = prev.starts_with(key);
                return KvQuery::Exact {
                    val: exact_val.unwrap(),
                    has_longer,
                };
            }
            match prev.as_slice().cmp(key) {
                std::cmp::Ordering::Equal => {
                    exact_val = Some(val.to_vec());
                }
                std::cmp::Ordering::Greater => {
                    return if prev.starts_with(key) {
                        KvQuery::PrefixOnly
                    } else {
                        KvQuery::None
                    };
                }
                std::cmp::Ordering::Less => {}
            }
        }
        if let Some(val) = exact_val {
            KvQuery::Exact {
                val,
                has_longer: next_fk_starts,
            }
        } else if next_fk_starts {
            KvQuery::PrefixOnly
        } else {
            KvQuery::None
        }
    }
}

pub struct PossegHmm {
    pub states: Vec<String>,
    pub start: Vec<f64>,
    pub trans_offs: Vec<u32>,
    pub trans_entries: Vec<(u16, f32)>,
    pub cst_keys: Vec<u32>,
    pub cst_spans: Vec<(u32, u16)>,
    pub cst_flat: Vec<u16>,
    pub emit_offs: Vec<u32>,
    pub emit_entries: Vec<(u32, f32)>,
}

impl PossegHmm {
    fn empty() -> Self {
        Self {
            states: Vec::new(),
            start: Vec::new(),
            trans_offs: vec![0],
            trans_entries: Vec::new(),
            cst_keys: Vec::new(),
            cst_spans: Vec::new(),
            cst_flat: Vec::new(),
            emit_offs: vec![0],
            emit_entries: Vec::new(),
        }
    }

    fn decode(comp_sec: &[u8], states: Vec<String>) -> Self {
        let raw_len = u32::from_le_bytes(comp_sec[0..4].try_into().unwrap()) as usize;
        let mut dec = ZlibDecoder::new(&comp_sec[4..]);
        let mut buf = Vec::with_capacity(raw_len);
        dec.read_to_end(&mut buf).expect("posseg_hmm corrupt");
        let mut p = 0usize;
        let n_st = u32::from_le_bytes(buf[p..p + 4].try_into().unwrap()) as usize;
        p += 4;
        let mut start = Vec::with_capacity(n_st);
        for _ in 0..n_st {
            start.push(f64::from_le_bytes(buf[p..p + 8].try_into().unwrap()));
            p += 8;
        }
        let n_to = u32::from_le_bytes(buf[p..p + 4].try_into().unwrap()) as usize;
        p += 4;
        let mut trans_offs = Vec::with_capacity(n_to + 1);
        for _ in 0..=n_to {
            trans_offs.push(u32::from_le_bytes(buf[p..p + 4].try_into().unwrap()));
            p += 4;
        }
        let n_te = *trans_offs.last().unwrap() as usize;
        let mut trans_entries = Vec::with_capacity(n_te);
        for _ in 0..n_te {
            let to = u16::from_le_bytes(buf[p..p + 2].try_into().unwrap());
            let pr = f32::from_le_bytes(buf[p + 2..p + 6].try_into().unwrap());
            trans_entries.push((to, pr));
            p += 6;
        }
        let n_cst_keys = u32::from_le_bytes(buf[p..p + 4].try_into().unwrap()) as usize;
        let n_cst_flat = u32::from_le_bytes(buf[p + 4..p + 8].try_into().unwrap()) as usize;
        p += 8;
        let mut cst_keys = Vec::with_capacity(n_cst_keys);
        let mut cst_spans = Vec::with_capacity(n_cst_keys);
        for _ in 0..n_cst_keys {
            let cp = u32::from_le_bytes(buf[p..p + 4].try_into().unwrap());
            let off = u32::from_le_bytes(buf[p + 4..p + 8].try_into().unwrap());
            let ln = u16::from_le_bytes(buf[p + 8..p + 10].try_into().unwrap());
            cst_keys.push(cp);
            cst_spans.push((off, ln));
            p += 10;
        }
        let mut cst_flat = Vec::with_capacity(n_cst_flat);
        for _ in 0..n_cst_flat {
            cst_flat.push(u16::from_le_bytes(buf[p..p + 2].try_into().unwrap()));
            p += 2;
        }
        let mut emit_offs = Vec::with_capacity(n_st + 1);
        for _ in 0..=n_st {
            emit_offs.push(u32::from_le_bytes(buf[p..p + 4].try_into().unwrap()));
            p += 4;
        }
        let n_em = *emit_offs.last().unwrap() as usize;
        let mut emit_entries = Vec::with_capacity(n_em);
        for _ in 0..n_em {
            let cp = u32::from_le_bytes(buf[p..p + 4].try_into().unwrap());
            let pr = f32::from_le_bytes(buf[p + 4..p + 8].try_into().unwrap());
            emit_entries.push((cp, pr));
            p += 8;
        }
        Self {
            states,
            start,
            trans_offs,
            trans_entries,
            cst_keys,
            cst_spans,
            cst_flat,
            emit_offs,
            emit_entries,
        }
    }

    #[inline]
    pub fn cst_for(&self, ch: char) -> Option<&[u16]> {
        let cp = ch as u32;
        let idx = self.cst_keys.binary_search(&cp).ok()?;
        let (off, ln) = self.cst_spans[idx];
        Some(&self.cst_flat[off as usize..(off as usize + ln as usize)])
    }

    #[inline]
    pub fn trans_for(&self, st: usize) -> &[(u16, f32)] {
        let a = self.trans_offs[st] as usize;
        let b = self.trans_offs[st + 1] as usize;
        &self.trans_entries[a..b]
    }

    #[inline]
    pub fn trans_prob(&self, from: usize, to: u16) -> Option<f64> {
        let sl = self.trans_for(from);
        sl.binary_search_by_key(&to, |&(t, _)| t)
            .ok()
            .map(|i| sl[i].1 as f64)
    }

    #[inline]
    pub fn emit_prob(&self, st: usize, ch: char) -> Option<f64> {
        let a = self.emit_offs[st] as usize;
        let b = self.emit_offs[st + 1] as usize;
        let sl = &self.emit_entries[a..b];
        sl.binary_search_by_key(&(ch as u32), |&(cp, _)| cp)
            .ok()
            .map(|i| sl[i].1 as f64)
    }
}

pub struct FinalsegHmm {
    pub start: [f64; 4],
    pub trans: [[Option<f64>; 4]; 4],
    pub emit_offs: [usize; 5],
    pub emit_entries: Vec<(u32, f32)>,
}

impl FinalsegHmm {
    fn empty() -> Self {
        Self {
            start: [0.0; 4],
            trans: [[None; 4]; 4],
            emit_offs: [0; 5],
            emit_entries: Vec::new(),
        }
    }

    fn decode(comp_sec: &[u8]) -> Self {
        let raw_len = u32::from_le_bytes(comp_sec[0..4].try_into().unwrap()) as usize;
        let mut dec = ZlibDecoder::new(&comp_sec[4..]);
        let mut buf = Vec::with_capacity(raw_len);
        dec.read_to_end(&mut buf).expect("finalseg_hmm corrupt");
        let mut p = 0usize;
        let mut start = [0.0f64; 4];
        for s in &mut start {
            *s = f64::from_le_bytes(buf[p..p + 8].try_into().unwrap());
            p += 8;
        }
        let mut trans = [[None; 4]; 4];
        for from in 0..4 {
            let cnt = buf[p] as usize;
            p += 1;
            for _ in 0..cnt {
                let to = buf[p] as usize;
                let pr = f32::from_le_bytes(buf[p + 1..p + 5].try_into().unwrap()) as f64;
                trans[from][to] = Some(pr);
                p += 5;
            }
        }
        let mut emit_offs = [0usize; 5];
        for o in &mut emit_offs {
            *o = u32::from_le_bytes(buf[p..p + 4].try_into().unwrap()) as usize;
            p += 4;
        }
        let n_em = emit_offs[4];
        let mut emit_entries = Vec::with_capacity(n_em);
        for _ in 0..n_em {
            let cp = u32::from_le_bytes(buf[p..p + 4].try_into().unwrap());
            let pr = f32::from_le_bytes(buf[p + 4..p + 8].try_into().unwrap());
            emit_entries.push((cp, pr));
            p += 8;
        }
        Self {
            start,
            trans,
            emit_offs,
            emit_entries,
        }
    }

    #[inline]
    pub fn emit_prob(&self, st: usize, ch: char) -> Option<f64> {
        let sl = &self.emit_entries[self.emit_offs[st]..self.emit_offs[st + 1]];
        sl.binary_search_by_key(&(ch as u32), |&(cp, _)| cp)
            .ok()
            .map(|i| sl[i].1 as f64)
    }
}

/// Decoded English lexicon entry: either a single phoneme string or a POS-tag map.
#[derive(Debug, Clone)]
pub enum EnLexEntry {
    Single(String),
    Map(Vec<(String, Option<String>)>),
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

pub struct G2pDb {
    backing: Backing,
    pub initials: Vec<String>,
    pub finals: Vec<String>,
    pub syllables: Vec<[u16; 2]>,
    pub jieba_pos: Vec<String>,
    pub jieba_total_freq: f64,
    pub en_ipa_syms: Vec<char>,
    pub en_pos_tags: Vec<String>,
    pub en_letters: HashMap<char, String>,
    pub py_numeric: Vec<(u32, u32)>,
    pub pinyin_chars: Vec<(u32, u16)>,
    pinyin_phrases: BlockKvTable,
    jieba_dict: BlockKvTable,
    en_lex: BlockKvTable,
    en_oov: BlockKvTable,
    pub posseg_hmm: PossegHmm,
    pub finalseg_hmm: FinalsegHmm,
}

impl G2pDb {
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
        if mmap.len() < 16 || &mmap[0..4] != b"PG2P" {
            return Err("invalid PG2P header".to_string());
        }
        let ver = u32::from_le_bytes(mmap[4..8].try_into().unwrap());
        if ver != 1 {
            return Err(format!("unsupported PG2P version {ver}"));
        }
        let json_len = u32::from_le_bytes(mmap[8..12].try_into().unwrap()) as usize;
        let data_off = u32::from_le_bytes(mmap[12..16].try_into().unwrap()) as usize;
        let toc: Toc = serde_json::from_slice(&mmap[16..16 + json_len])
            .map_err(|e| format!("bad PG2P toc json: {e}"))?;

        let sec_slice_opt = |name: &str| -> Option<&[u8]> {
            let m = toc.sections.get(name)?;
            Some(&mmap[data_off + m.offset..data_off + m.offset + m.nbytes])
        };

        // 1. py_numeric (optional)
        let mut py_numeric = Vec::new();
        if let Some(pn_raw) = sec_slice_opt("py_numeric") {
            py_numeric.reserve(pn_raw.len() / 8);
            for chunk in pn_raw.chunks_exact(8) {
                py_numeric.push((
                    u32::from_le_bytes(chunk[0..4].try_into().unwrap()),
                    u32::from_le_bytes(chunk[4..8].try_into().unwrap()),
                ));
            }
        }

        // 2. pinyin_chars (optional — omitted in v2.5 English-only PG2P!)
        let mut pinyin_chars = Vec::new();
        if let Some(pc_sec) = sec_slice_opt("pinyin_chars") {
            let pc_raw_len = u32::from_le_bytes(pc_sec[0..4].try_into().unwrap()) as usize;
            let mut dec = ZlibDecoder::new(&pc_sec[4..]);
            let mut pc_raw = Vec::with_capacity(pc_raw_len);
            dec.read_to_end(&mut pc_raw).map_err(|e| format!("pinyin_chars zlib: {e}"))?;
            pinyin_chars.reserve(pc_raw.len() / 6);
            for chunk in pc_raw.chunks_exact(6) {
                pinyin_chars.push((
                    u32::from_le_bytes(chunk[0..4].try_into().unwrap()),
                    u16::from_le_bytes(chunk[4..6].try_into().unwrap()),
                ));
            }
        }

        // 3. Block-KV tables (Chinese tables optional for v2.5 English-only PG2P)
        let pinyin_phrases = toc
            .sections
            .get("pinyin_phrases")
            .map(|m| BlockKvTable::from_section(mmap, data_off + m.offset, 32))
            .unwrap_or_else(BlockKvTable::empty);
        let jieba_dict = toc
            .sections
            .get("jieba_dict")
            .map(|m| BlockKvTable::from_section(mmap, data_off + m.offset, 32))
            .unwrap_or_else(BlockKvTable::empty);
        let en_lex = toc
            .sections
            .get("en_lex")
            .map(|m| BlockKvTable::from_section(mmap, data_off + m.offset, 16))
            .unwrap_or_else(BlockKvTable::empty);
        let en_oov = toc
            .sections
            .get("en_oov")
            .map(|m| BlockKvTable::from_section(mmap, data_off + m.offset, 8))
            .unwrap_or_else(BlockKvTable::empty);

        // 4. HMMs (optional)
        let posseg_hmm = sec_slice_opt("posseg_hmm")
            .map(|s| PossegHmm::decode(s, toc.posseg_states))
            .unwrap_or_else(PossegHmm::empty);
        let finalseg_hmm = sec_slice_opt("finalseg_hmm")
            .map(FinalsegHmm::decode)
            .unwrap_or_else(FinalsegHmm::empty);

        let en_ipa_syms: Vec<char> = toc
            .en_ipa_syms
            .iter()
            .map(|s| s.chars().next().unwrap())
            .collect();
        let mut en_letters = HashMap::new();
        for (k, v) in toc.en_letters {
            if let Some(c) = k.chars().next() {
                en_letters.insert(c, v);
            }
        }

        Ok(Self {
            backing,
            initials: toc.initials,
            finals: toc.finals,
            syllables: toc.syllables,
            jieba_pos: toc.jieba_pos,
            jieba_total_freq: toc.jieba_total_freq,
            en_ipa_syms,
            en_pos_tags: toc.en_pos_tags,
            en_letters,
            py_numeric,
            pinyin_chars,
            pinyin_phrases,
            jieba_dict,
            en_lex,
            en_oov,
            posseg_hmm,
            finalseg_hmm,
        })
    }

    #[inline]
    pub fn is_py_numeric(&self, c: char) -> bool {
        let cp = c as u32;
        let mut lo = 0isize;
        let mut hi = (self.py_numeric.len() as isize) - 1;
        while lo <= hi {
            let mid = (lo + hi) >> 1;
            let (a, b) = self.py_numeric[mid as usize];
            if cp < a {
                hi = mid - 1;
            } else if cp > b {
                lo = mid + 1;
            } else {
                return true;
            }
        }
        false
    }

    #[inline]
    pub fn pinyin_char(&self, c: char) -> Option<(&str, &str)> {
        let idx = self.pinyin_chars.binary_search_by_key(&(c as u32), |&(cp, _)| cp).ok()?;
        let [ii, fi] = self.syllables[self.pinyin_chars[idx].1 as usize];
        Some((&self.initials[ii as usize], &self.finals[fi as usize]))
    }

    pub fn pinyin_phrase_query(&self, s: &str) -> KvQuery {
        self.pinyin_phrases.query_prefix(self.backing.as_bytes(), s.as_bytes())
    }

    pub fn decode_phrase_syllables<'a>(&'a self, val: &[u8]) -> Vec<(&'a str, &'a str)> {
        val.chunks_exact(2)
            .map(|c| {
                let sid = u16::from_le_bytes([c[0], c[1]]) as usize;
                let [ii, fi] = self.syllables[sid];
                (self.initials[ii as usize].as_str(), self.finals[fi as usize].as_str())
            })
            .collect()
    }

    pub fn jieba_get(&self, word: &str) -> Option<(u32, &str)> {
        let v = self.jieba_dict.get(self.backing.as_bytes(), word.as_bytes())?;
        let freq = u32::from_le_bytes(v[0..4].try_into().unwrap());
        let pid = v[4] as usize;
        Some((freq, self.jieba_pos[pid].as_str()))
    }

    pub fn jieba_query_prefix(&self, frag: &str) -> (Option<(u32, &str)>, bool) {
        match self.jieba_dict.query_prefix(self.backing.as_bytes(), frag.as_bytes()) {
            KvQuery::None => (None, false),
            KvQuery::PrefixOnly => (None, true),
            KvQuery::Exact { val, has_longer } => {
                let freq = u32::from_le_bytes(val[0..4].try_into().unwrap());
                let pid = val[4] as usize;
                (Some((freq, self.jieba_pos[pid].as_str())), has_longer)
            }
        }
    }

    fn decode_ipa(&self, bytes: &[u8]) -> String {
        let mut s = String::with_capacity(bytes.len() * 2);
        for &b in bytes {
            s.push(self.en_ipa_syms[(b - 1) as usize]);
        }
        s
    }

    /// Lookup English lexicon (reproducing `Lexicon.grow_dictionary()` title-case fallback on the fly).
    pub fn en_lex_get(&self, word: &str) -> Option<EnLexEntry> {
        let raw = if let Some(v) = self.en_lex.get(self.backing.as_bytes(), word.as_bytes()) {
            v
        } else {
            // Un-grown title-case fallback: if len >= 2 and word == TitleCase(word)
            let mut chars = word.chars();
            let first = chars.next()?;
            let rest: String = chars.collect();
            if !rest.is_empty()
                && first.is_ascii_uppercase()
                && rest.chars().all(|c| !c.is_ascii_uppercase())
            {
                let lower = word.to_ascii_lowercase();
                self.en_lex.get(self.backing.as_bytes(), lower.as_bytes())?
            } else {
                return None;
            }
        };

        let tag_cnt = raw[0] as usize;
        if tag_cnt == 0 {
            let ln = raw[1] as usize;
            Some(EnLexEntry::Single(self.decode_ipa(&raw[2..2 + ln])))
        } else {
            let mut pos = 1usize;
            let mut map = Vec::with_capacity(tag_cnt);
            for _ in 0..tag_cnt {
                let tid = raw[pos] as usize;
                pos += 1;
                let ln = raw[pos];
                pos += 1;
                let val = if ln == 0xFF {
                    None
                } else {
                    let s = self.decode_ipa(&raw[pos..pos + ln as usize]);
                    pos += ln as usize;
                    Some(s)
                };
                map.push((self.en_pos_tags[tid].clone(), val));
            }
            Some(EnLexEntry::Map(map))
        }
    }

    pub fn en_lex_contains(&self, word: &str) -> bool {
        if self.en_lex.get(self.backing.as_bytes(), word.as_bytes()).is_some() {
            return true;
        }
        let mut chars = word.chars();
        if let Some(first) = chars.next() {
            let rest: String = chars.collect();
            if !rest.is_empty()
                && first.is_ascii_uppercase()
                && rest.chars().all(|c| !c.is_ascii_uppercase())
            {
                return self.en_lex.get(self.backing.as_bytes(), word.to_ascii_lowercase().as_bytes()).is_some();
            }
        }
        false
    }

    pub fn en_oov_get(&self, word: &str) -> Option<String> {
        let v = self.en_oov.get(self.backing.as_bytes(), word.as_bytes())?;
        Some(self.decode_ipa(&v))
    }
}
