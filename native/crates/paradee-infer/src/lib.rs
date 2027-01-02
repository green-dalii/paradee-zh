//! Zero-framework pure-Rust inference engine for Paradee-8M (`P8M1` v2.0 & `P8M2` v2.5 zero-copy mmap).

pub mod model;
pub mod nn;
pub mod p8m;
pub mod p8m2;
pub mod v25;
pub mod v25_ops;

pub use model::{compute_timestamps, ParadeeEngine, SynthPiece, WordTimestamp};
pub use nn::BlasBackend;
pub use p8m::P8mFile;
pub use p8m2::{is_p8m2_file, P8m2File};
pub use v25::{ParadeeV25Engine, StreamChunk, StreamConfig};
