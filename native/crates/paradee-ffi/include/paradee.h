/*
 * paradee.h -- Stable C ABI for ShuoTTS v3.0.0 (and legacy Paradee v2.0) pure-Rust bilingual TTS.
 *
 * Zero Python, zero ONNX Runtime, zero spaCy, zero espeak, zero GPL.
 * Auto-detects single-file P8M2 (ShuoTTS v3.0.0: g2p_path may be NULL) and P8M1 (v2.0.0: requires g2p_path).
 * Output sample rate is fixed at 24,000 Hz mono float32 (or 16-bit PCM WAV).
 */

#ifndef PARADEE_H
#define PARADEE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct ParadeeHandle ParadeeHandle;

/* Option bitflags for `flags` argument. Default = 0 (prenorm ON, strict OOV, R8/B1 OFF). */
#define PARADEE_FLAG_NO_PRENORM  (1u << 0)
#define PARADEE_FLAG_READING_REV (1u << 1)
#define PARADEE_FLAG_B1          (1u << 2)
#define PARADEE_FLAG_TOLERANT    (1u << 3)

/* Return the fixed output sample rate (24000 Hz). */
int32_t paradee_sample_rate(void);

/* Open a bilingual TTS handle from model path + optional `paradee_g2p.bin` path (UTF-8).
 * For ShuoTTS v3.0.0 single-file P8M2 bundles (`shuotts_v3.0.bin`), pass `g2p_path = NULL` (G2P is embedded).
 * For legacy v2.0.0 P8M1 bundles (`paradee_v12.p8m`), pass the path to `paradee_g2p.bin`.
 * Returns NULL on error; inspect `paradee_last_error()`. */
ParadeeHandle *paradee_open(const char *model_path, const char *g2p_path);

/* Close and free a handle opened by `paradee_open`. NULL is a safe no-op. */
void paradee_close(ParadeeHandle *handle);

/* Return a newly allocated JSON string listing voice names in model order (e.g. `["af_heart","zf_023"]`).
 * Free with `paradee_free_str`. */
char *paradee_voices_json(const ParadeeHandle *handle);

/* Phonemize UTF-8 `text` for `voice` (`"zh"`, `"en"`, `"zf_023"`, `"af_heart"`).
 * If `out_dropped_json != NULL`, receives a JSON array of dropped items (free with `paradee_free_str`).
 * Returns NULL on error; free returned string with `paradee_free_str`. */
char *paradee_phonemize(
    const ParadeeHandle *handle,
    const char *text,
    const char *voice,
    uint32_t flags,
    char **out_dropped_json
);

/* Synthesize UTF-8 `text` into 24 kHz mono float32 PCM (`*out_pcm`, `*out_len` samples).
 * Optional `out_timestamps_json` and `out_dropped_json` may be NULL.
 * Returns 0 on success, non-zero on error (check `paradee_last_error()`).
 * Free `*out_pcm` with `paradee_free_f32(*out_pcm, *out_len)`. */
int32_t paradee_synth_pcm(
    const ParadeeHandle *handle,
    const char *text,
    const char *voice,
    float speed,
    uint32_t flags,
    float **out_pcm,
    size_t *out_len,
    char **out_timestamps_json,
    char **out_dropped_json
);

/* Synthesize UTF-8 `text` into an in-memory 24 kHz 16-bit PCM WAV byte buffer.
 * Returns 0 on success, non-zero on error.
 * Free `*out_wav` with `paradee_free_u8(*out_wav, *out_len)`. */
int32_t paradee_synth_wav(
    const ParadeeHandle *handle,
    const char *text,
    const char *voice,
    float speed,
    uint32_t flags,
    uint8_t **out_wav,
    size_t *out_len,
    char **out_dropped_json
);

/* Synthesize already-phonemized UTF-8 `phonemes` directly into 24 kHz mono float32 PCM.
 * Enforces strict OOV check (AGENTS.md #2). Free `*out_pcm` with `paradee_free_f32`. */
int32_t paradee_synth_phonemes(
    const ParadeeHandle *handle,
    const char *phonemes,
    const char *voice,
    float speed,
    float **out_pcm,
    size_t *out_len
);

void paradee_free_f32(float *ptr, size_t len);
void paradee_free_u8(uint8_t *ptr, size_t len);
void paradee_free_str(char *ptr);

/* Thread-local last error string (NUL-terminated UTF-8, valid until next FFI call on this thread). */
const char *paradee_last_error(void);

#ifdef __cplusplus
}
#endif

#endif /* PARADEE_H */
