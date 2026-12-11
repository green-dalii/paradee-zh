//! Pure-Rust bilingual (Mandarin + English + intra-sentence code-switching) G2P backed by
//! mmap `paradee_g2p.bin` (PG2P v1). Zero Python, zero spaCy, zero espeak, zero GPL.

pub mod en_g2p;
pub mod pg2p;
pub mod zh_g2p;
pub mod zh_tn;

use pg2p::G2pDb;
use std::path::Path;

pub struct BilingualG2p {
    pub db: G2pDb,
}

impl BilingualG2p {
    pub fn open(path: &Path) -> Result<Self, String> {
        Ok(Self {
            db: G2pDb::open(path)?,
        })
    }

    /// Phonemize Mandarin (with in-sentence English automatically routed to `en_g2p`, AGENTS.md #4).
    pub fn phonemize_zh(&self, text: &str, prenorm: bool) -> String {
        zh_g2p::phonemize_zh(&self.db, text, prenorm, |en_seg| en_g2p::phonemize_en(&self.db, en_seg))
    }

    /// Phonemize English (non-zh text is NOT passed through Chinese `normalize_text`).
    pub fn phonemize_en(&self, text: &str) -> String {
        en_g2p::phonemize_en(&self.db, text)
    }

    /// Phonemize according to voice/lang (`"zh"`/`"zf_*"` vs `"en"`/`"af_*"`).
    pub fn phonemize(&self, text: &str, voice_or_lang: &str, prenorm: bool) -> String {
        let low = voice_or_lang.to_ascii_lowercase();
        if low.starts_with("zh") || low.starts_with("zf_") || low.starts_with("zm_") || low == "z" || low == "cmn" {
            self.phonemize_zh(text, prenorm)
        } else {
            self.phonemize_en(text)
        }
    }
}
