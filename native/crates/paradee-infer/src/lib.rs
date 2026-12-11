//! Zero-framework pure-Rust inference engine for Paradee-8M (`.p8m` zero-copy mmap format).

pub mod model;
pub mod nn;
pub mod p8m;

pub use model::{ParadeeEngine, SynthPiece};
pub use nn::BlasBackend;
pub use p8m::P8mFile;
