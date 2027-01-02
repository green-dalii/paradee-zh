//! Pure-Rust bilingual (Mandarin + English + intra-sentence code-switching) G2P backed by
//! mmap or owned-bytes `paradee_g2p.bin` (PG2P v1). Zero Python, zero spaCy, zero espeak, zero GPL.

pub mod b1;
pub mod en_g2p;
pub mod en_lts;
pub mod pg2p;
pub mod tolerant;
pub mod zh_g2p;
pub mod zh_tn;

use pg2p::G2pDb;
use std::collections::HashSet;
use std::path::Path;
use tolerant::{strip_links, strip_unreadable, DroppedItem};
use zh_tn::{is_py_space, normalize_text};

#[derive(Clone, Copy, Debug)]
pub struct G2pOpts {
    pub prenorm: bool,
    pub reading_rev: bool,
    pub b1: bool,
    pub tolerant: bool,
}

impl Default for G2pOpts {
    fn default() -> Self {
        Self {
            prenorm: true,
            reading_rev: false,
            b1: false,
            tolerant: false,
        }
    }
}

pub struct BilingualG2p {
    pub db: G2pDb,
}

impl BilingualG2p {
    pub fn open(path: &Path) -> Result<Self, String> {
        Ok(Self {
            db: G2pDb::open(path)?,
        })
    }

    pub fn from_bytes(bytes: Vec<u8>) -> Result<Self, String> {
        Ok(Self {
            db: G2pDb::from_bytes(bytes)?,
        })
    }

    #[inline]
    pub fn is_zh_voice(voice_or_lang: &str) -> bool {
        let low = voice_or_lang.to_ascii_lowercase();
        low.starts_with("zh")
            || low.starts_with("zf_")
            || low.starts_with("zm_")
            || low == "z"
            || low == "cmn"
    }

    /// Phonemize Mandarin (with in-sentence English automatically routed to `en_g2p`, AGENTS.md #4).
    pub fn phonemize_zh(&self, text: &str, prenorm: bool) -> String {
        zh_g2p::phonemize_zh(&self.db, text, prenorm, |en_seg| {
            en_g2p::phonemize_en(&self.db, en_seg)
        })
    }

    /// Phonemize English (non-zh text is NOT passed through Chinese `normalize_text`).
    pub fn phonemize_en(&self, text: &str) -> String {
        en_g2p::phonemize_en(&self.db, text)
    }

    /// Phonemize according to voice/lang (`"zh"`/`"zf_*"` vs `"en"`/`"af_*"`), default opts.
    pub fn phonemize(&self, text: &str, voice_or_lang: &str, prenorm: bool) -> String {
        if Self::is_zh_voice(voice_or_lang) {
            self.phonemize_zh(text, prenorm)
        } else {
            self.phonemize_en(text)
        }
    }

    /// Phonemize with full production options (prenorm, R8, B1, tolerant mode with `DroppedItem` recording).
    ///
    /// When `opts.tolerant` is true and `in_vocab` is provided, strips URLs/emails/emoji/unsupported
    /// scripts and runs iterative OOV character repair matching `scripts/paradee_zh.py::_repair_oov`.
    pub fn phonemize_with_opts<F>(
        &self,
        text: &str,
        voice_or_lang: &str,
        opts: G2pOpts,
        in_vocab: Option<F>,
    ) -> (String, Vec<DroppedItem>)
    where
        F: Fn(char) -> bool,
    {
        let is_zh = Self::is_zh_voice(voice_or_lang);
        let reading_rev = opts.reading_rev || opts.b1;
        let b1_on = opts.b1;
        let mut dropped = Vec::new();

        let cur = if opts.tolerant {
            strip_links(text, &mut dropped)
        } else {
            text.to_string()
        };

        // Language-gated normalization (AGENTS.md: non-zh text must NOT run Chinese normalizer)
        let mut norm = if is_zh && opts.prenorm {
            normalize_text(&cur, "zh")
        } else {
            cur
        };
        if opts.prenorm || opts.tolerant {
            norm = norm
                .chars()
                .map(|c| if is_py_space(c) && c != ' ' { ' ' } else { c })
                .collect();
        }
        if opts.tolerant {
            norm = strip_unreadable(&norm, &mut dropped);
        }

        let run_g2p = |s: &str| -> String {
            if is_zh {
                zh_g2p::phonemize_zh_opts(&self.db, s, false, reading_rev, b1_on, |en_seg| {
                    en_g2p::phonemize_en(&self.db, en_seg)
                })
            } else {
                en_g2p::phonemize_en(&self.db, s)
            }
        };

        let mut ps = run_g2p(&norm);
        if !opts.tolerant {
            return (ps, dropped);
        }
        let Some(check) = in_vocab else {
            return (ps, dropped);
        };

        // Iterative OOV repair matching `scripts/paradee_zh.py::_repair_oov`
        let collect_bad = |p: &str| -> Vec<char> {
            let mut b: Vec<char> = p.chars().filter(|&c| !check(c)).collect();
            b.sort_unstable();
            b.dedup();
            b
        };
        let bad_count = |s: &str| -> usize { run_g2p(s).chars().filter(|&c| !check(c)).count() };

        let mut bad = collect_bad(&ps);
        for _ in 0..3 {
            if bad.is_empty() {
                return (ps, dropped);
            }
            let worst = bad_count(&norm);
            let mut seen = HashSet::new();
            let mut chars = Vec::new();
            for c in norm.chars() {
                if seen.insert(c) {
                    chars.push(c);
                }
            }
            let is_odd = |c: char| -> bool {
                !c.is_whitespace()
                    && !(c.is_ascii() && c.is_ascii_alphanumeric())
                    && !('\u{4e00}'..='\u{9fff}').contains(&c)
            };
            let odd: Vec<char> = chars.iter().copied().filter(|&c| is_odd(c)).collect();
            let mut offenders = Vec::new();
            for &c in &odd {
                let trial: String = norm.chars().filter(|&x| x != c).collect();
                if trial != norm && bad_count(&trial) < worst {
                    offenders.push(c);
                }
            }
            if offenders.is_empty() {
                for &c in &chars {
                    if !is_odd(c) && !c.is_whitespace() {
                        let trial: String = norm.chars().filter(|&x| x != c).collect();
                        if trial != norm && bad_count(&trial) < worst {
                            offenders.push(c);
                        }
                    }
                }
            }
            if offenders.is_empty() {
                break;
            }
            let off_set: HashSet<char> = offenders.iter().copied().collect();
            norm = norm.chars().filter(|c| !off_set.contains(c)).collect();
            let off_str: String = offenders.iter().collect();
            dropped.push(DroppedItem {
                kind: "oov_phoneme".to_string(),
                text: off_str,
                why: format!("phonemes {bad:?} are not in the vocabulary; dropped"),
            });
            ps = run_g2p(&norm);
            bad = collect_bad(&ps);
        }

        if bad.is_empty() {
            return (ps, dropped);
        }
        let snippet: String = norm.trim().chars().take(80).collect();
        dropped.push(DroppedItem {
            kind: "sentence".to_string(),
            text: snippet,
            why: format!("still OOV ({bad:?}) after repair; whole sentence dropped"),
        });
        (String::new(), dropped)
    }
}
