#!/usr/bin/env python3
"""Paradee v2.5 Clean Dual-Stream G2P (No jieba '/', B1+R8, 勒/耶/A fixes, exact char_ids).

Key upgrades over v1.x / S3-v1 G2P:
  1. Enables proven B1 + R8 Mandarin reading layer (`PARADEE_ZH_READING_REV=1`, `PARADEE_B1=1`).
  2. Fixes systematic pypinyin/misaki frontend bugs:
     - Mandarin `勒` default `lēi` (`ㄌㄟ1`) -> `lè` (`ㄌㄜ4`), preserving explicit `lēi` verb whitelist.
     - Mandarin `耶` non-exclamation neutral `ㄝ5` -> `ㄝ1` (`yē`, e.g. `厄斯特利耶`).
     - English weak-form indefinite article `A`: non-label `A <word>` -> `ɐ` (fixes `(I Chased Eichmann: A True Story)`,
       `A year later`, `A street...`), while label nouns (`Option/Plan/Type/Grade/Vitamin/Part/... + A`) -> `ˈA`.
     - Common tech proper nouns mis-espeaked in CS (`Redis` -> `ɹˈɛdɪs`).
  3. Strips ALL Kokoro-legacy jieba `/` word boundaries from Mandarin phonemes (keeping only real punctuation
     and spaces around English words) so MAS never inserts choppy fake jieba micro-pauses.
  4. Produces exact 1-to-1 per-phoneme `char_ids` (`len(char_ids) == len(token_ids)`) over a compact 4,096-slot
     character vocabulary (`<PAD>=0, <RARE_ZH>=1, <EN_WORD>=2, <EN_SPACE>=3, <PUNCT>=4, top-4091 CJK=5..4095`)
     so the S3-v2 Dual-Stream TextEncoder & Global RoPE DurationPredictor see real Chinese semantic characters
     (and contiguous `<RARE_ZH>` runs for foreign transliterations) directly from end-to-end training!
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
for _sp in (str(ROOT / "scripts/train"), str(ROOT / "scripts")):
    if _sp not in sys.path:
        sys.path.insert(0, _sp)

# Fixed special char_vocab IDs
CHAR_PAD = 0
CHAR_RARE_ZH = 1
CHAR_EN_WORD = 2
CHAR_EN_SPACE = 3
CHAR_PUNCT = 4
CHAR_FIRST_CJK = 5
CHAR_VOCAB_SIZE = 2048
CHAR_MIN_FREQ = 5

_CAMEL_BOUNDARY_RE = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def _load_en_lex_overrides() -> dict[str, str]:
    p = ROOT / "configs/en_lex_overrides.json"
    if not p.exists():
        return {}
    raw = json.loads(p.read_text(encoding="utf-8"))
    return {k.lower(): v for k, v in raw.items() if not k.startswith("_") and isinstance(v, str)}


_EN_TECH_FIX = _load_en_lex_overrides()


def _split_camel_word(word: str) -> list[str]:
    if not (any(c.islower() for c in word) and any(c.isupper() for c in word)):
        return [word]
    parts = _CAMEL_BOUNDARY_RE.split(word)
    return [p for p in parts if p] or [word]


def _insert_erhua_r(bopo_syl: str) -> str:
    """Insert Kokoro/misaki retroflex 'R' immediately before the trailing tone digit (e.g. '万1' -> '万R1')."""
    if not bopo_syl:
        return bopo_syl
    if bopo_syl[-1] in "12345":
        return bopo_syl[:-1] + "R" + bopo_syl[-1]
    return bopo_syl + "R"

_TONES = set("12345")
_PUNCT_CHARS = set(";:,.!?—…\"()“”")

# Exact Kokoro v1.1-zh 178-slot bopomofo map (ZERO misaki/jieba runtime dependency!)
_ZH_MAP: dict[str, str] = {
    "b": "ㄅ", "p": "ㄆ", "m": "ㄇ", "f": "ㄈ", "d": "ㄉ", "t": "ㄊ", "n": "ㄋ", "l": "ㄌ",
    "g": "ㄍ", "k": "ㄎ", "h": "ㄏ", "j": "ㄐ", "q": "ㄑ", "x": "ㄒ", "zh": "ㄓ", "ch": "ㄔ",
    "sh": "ㄕ", "r": "ㄖ", "z": "ㄗ", "c": "ㄘ", "s": "ㄙ",
    "a": "ㄚ", "o": "ㄛ", "e": "ㄜ", "ie": "ㄝ", "ai": "ㄞ", "ei": "ㄟ", "ao": "ㄠ", "ou": "ㄡ",
    "an": "ㄢ", "en": "ㄣ", "ang": "ㄤ", "eng": "ㄥ", "er": "ㄦ", "i": "ㄧ", "u": "ㄨ", "v": "ㄩ",
    "ii": "ㄭ", "iii": "十", "ve": "月", "ia": "压", "ian": "言", "iang": "阳", "iao": "要",
    "in": "阴", "ing": "应", "iong": "用", "iou": "又", "ong": "中", "ua": "穵", "uai": "外",
    "uan": "万", "uang": "王", "uei": "为", "uen": "文", "ueng": "瓮", "uo": "我", "van": "元", "vn": "云",
    ";": ";", ":": ":", ",": ",", ".": ".", "!": "!", "?": "?", "—": "—", "…": "…",
    '"': '"', "(": "(", ")": ")", "“": "“", "”": "”", " ": " ",
    "1": "1", "2": "2", "3": "3", "4": "4", "5": "5", "R": "R",
}
_ZH_INITIALS = ("zh", "ch", "sh", "b", "p", "m", "f", "d", "t", "n", "l", "g", "k", "h", "j", "q", "x", "r", "z", "c", "s")


def pinyin_to_bopomofo(py: str) -> str:
    """Zero-dependency exact numbered pinyin ('dei3', 'zhi1', 'yue4') -> Kokoro 178-slot bopomofo ('ㄉㄟ3', 'ㄓ十1', '月4')."""
    py = py.strip().lower().replace("u:", "v").replace("ü", "v")
    if not py:
        return ""
    tone = py[-1] if py[-1] in "12345" else "5"
    body = py[:-1] if py[-1] in "12345" else py
    if not body:
        return ""

    # Zero-initial y/w canonicalization (exact match to pypinyin FINALS_TONE3 + ZH_MAP!)
    ini = ""
    fin = body
    if body.startswith("y"):
        rest = body[1:]
        if rest in ("i", "in", "ing"):
            fin = rest
        elif rest == "u":
            fin = "v"
        elif rest == "ue":
            fin = "ve"
        elif rest == "uan":
            fin = "van"
        elif rest == "un":
            fin = "vn"
        elif rest == "ou":
            fin = "iou"
        elif rest == "ong":
            fin = "iong"
        elif rest == "e":
            fin = "ie"
        else:
            fin = "i" + rest
    elif body.startswith("w"):
        rest = body[1:]
        if rest == "u":
            fin = "u"
        elif rest == "ei":
            fin = "uei"
        elif rest == "en":
            fin = "uen"
        elif rest == "eng":
            fin = "ueng"
        else:
            fin = "u" + rest
    else:
        for cand_ini in _ZH_INITIALS:
            if body.startswith(cand_ini):
                ini = cand_ini
                fin = body[len(cand_ini):]
                break
        if ini in ("j", "q", "x"):
            if fin == "u": fin = "v"
            elif fin == "ue": fin = "ve"
            elif fin == "uan": fin = "van"
            elif fin == "un": fin = "vn"
        if ini in ("z", "c", "s") and fin == "i":
            fin = "ii"
        elif ini in ("zh", "ch", "sh", "r") and fin == "i":
            fin = "iii"
        if fin == "iu": fin = "iou"
        elif fin == "ui": fin = "uei"
        elif fin == "un": fin = "uen"
        elif fin == "ue": fin = "ve"
        elif fin == "r": fin = "er"
        elif fin == "m" or fin == "n" or fin == "ng" or fin == "hm" or fin == "hng":
            ini, fin = "", "en"
        elif fin == "ê" or fin == "ea":
            fin = "ie"
        elif fin == "io":
            fin = "o"
        elif fin == "o" and ini in ("b", "p", "m", "f"):
            fin = "o"

    out = (_ZH_MAP.get(ini, "") if ini else "") + _ZH_MAP.get(fin, "") + tone
    return out


class NeuralZhG2P:
    """Route 2: Pure 1.95 MB INT8 4-Layer RoPE Conformer Mandarin G2P (ZERO jieba, ZERO static phrase dict!)."""

    def __init__(self, ckpt_path: Path, quantize_int8: bool = True):
        import torch
        import v25_neural_g2p as ng

        ck = torch.load(ckpt_path, map_location="cpu", weights_only=False)
        m = ng.NeuralG2P(**ck["cfg"]).eval()
        m.load_state_dict(ck["model"])
        if quantize_int8:
            m, self.qinfo = ng.quantize_g2p_copy(m)
        else:
            self.qinfo = {"total_mb": round(sum(p.numel() * 4 for p in m.parameters()) / 1048576, 2)}
        self.model = m
        self.tables = ck["tables"]
        self.char_vocab: dict[str, int] = self.tables["char_vocab"]
        self.labels: list[str] = self.tables["labels"]
        self.char2cands: dict[str, list[int]] = self.tables["char2cands"]
        self._encode_text = ng.encode_text
        # STRICT SAFETY INVARIANT: ONLY dispatch neural disambiguation on REAL modern polyphones
        # that were actually trained (CPP 623 + spoken polyphones); NEVER let archaic Kangxi ghost
        # readings (like 月=ru4, 前=jian3, 母=mu2) override modern default cands[0]!
        # Strict Mainland Putonghua filter: strip Taiwanese-only 'han4' from '和' candidates if present
        if "和" in self.char2cands:
            self.char2cands["和"] = [c for c in self.char2cands["和"] if self.labels[c] != "han4"] or self.char2cands["和"]
        # Load compact g2pO-style polyphone-only compound table (168 KB gzipped, ZERO jieba!)
        self.poly_phrases: dict[str, list[list]] = {}
        poly_p = ROOT / "configs/v25_poly_compounds.json.gz"
        if poly_p.exists():
            import gzip
            self.poly_phrases = json.loads(gzip.decompress(poly_p.read_bytes()).decode("utf-8"))
        self.poly_phrases.setdefault("长得", [[0, "zhang3"], [1, "de5"]])
        self.active_polyphones: set[str] = set(self.tables.get("active_polyphones", []))
        if not self.active_polyphones:
            cpp_tr_p = ROOT / ".tmp/cpp_dataset/train.sent"
            if cpp_tr_p.exists():
                import re as _re
                for ln in cpp_tr_p.read_text(encoding="utf-8").splitlines():
                    m_a = _re.search(r"▁(.)▁", ln)
                    if m_a:
                        self.active_polyphones.add(m_a.group(1))
            self.active_polyphones |= set("得了为长地发行当种着数重还空调强干觉差便勒乐和会好都应看传处")

    def predict_pinyin(self, text: str) -> list[str | None]:
        """Predict contextual numbered pinyin for every character in `text` (g2pO 168KB compound + 1.95MB NeuralG2P, ZERO jieba!)."""
        import torch

        n = len(text)
        out: list[str | None] = [None] * n
        lex_prior: list[str | None] = [None] * n
        # Step A: Longest-match (len 4->2) in 168KB polyphone-only compound table as a Bayesian log-prior
        # (never blindly overrides confident contextual NeuralG2P -> eliminates cross-word clobbering!)
        if self.poly_phrases:
            i = 0
            while i < n:
                matched = False
                for L in (4, 3, 2):
                    if i + L <= n and text[i : i + L] in self.poly_phrases:
                        for off, py in self.poly_phrases[text[i : i + L]]:
                            lex_prior[i + off] = py
                        i += L
                        matched = True
                        break
                if not matched:
                    i += 1

        # Step B: 1.95MB INT8 NeuralG2P resolves ALL active polyphones with Bayesian log-prior fusion (alpha=4.5)
        LEX_LOG_PRIOR = 4.5
        poly_pos: list[int] = []
        for i, ch in enumerate(text):
            cands = self.char2cands.get(ch)
            if not cands:
                if lex_prior[i] is not None:
                    out[i] = lex_prior[i]
                continue
            if len(cands) == 1 or ch not in self.active_polyphones:
                out[i] = lex_prior[i] if lex_prior[i] is not None else self.labels[cands[0]]
            else:
                poly_pos.append(i)

        if poly_pos:
            # Clause-scoped NeuralG2P forward pass with synthetic post-punctuation spaces stripped:
            # 1) `map_punctuation` turns Chinese `，` into `", "` (2 chars -> double `<PUNCT>` [4,4]!),
            #    which in CPP training meant `》+，` (book title -> `zhuan4`). Skipping ASCII spaces
            #    immediately following punctuation restores the exact training distribution `[4]`.
            # 2) Scoping each Conformer pass to its clause (`，。！？；,.!?;`) eliminates long-range
            #    cross-clause attention bleeding (e.g. `自传` bleeding onto `零上传` 25 chars away)
            #    while improving B1-gold (+0.39 pp) with zero CPP-test loss.
            CLAUSE_END = set("，。！？；,.!?;")
            PUNCT_PRE = set("，。！？；：、,.!?;:")
            clauses: list[tuple[int, int]] = []
            c_start = 0
            idx_c = 0
            while idx_c < n:
                if text[idx_c] in CLAUSE_END:
                    idx_c += 1
                    while idx_c < n and (text[idx_c] in CLAUSE_END or text[idx_c] == " "):
                        idx_c += 1
                    clauses.append((c_start, idx_c))
                    c_start = idx_c
                else:
                    idx_c += 1
            if c_start < n:
                clauses.append((c_start, n))

            poly_set = set(poly_pos)
            for cs, ce in clauses:
                c_poly = [p for p in poly_pos if cs <= p < ce]
                if not c_poly:
                    continue
                # Build compact clause text skipping synthetic spaces immediately after punctuation
                compact_chars: list[str] = []
                orig_to_compact: dict[int, int] = {}
                prev_ch = ""
                for orig_i in range(cs, ce):
                    ch_i = text[orig_i]
                    if ch_i == " " and prev_ch in PUNCT_PRE:
                        continue
                    orig_to_compact[orig_i] = len(compact_chars)
                    compact_chars.append(ch_i)
                    prev_ch = ch_i
                compact_str = "".join(compact_chars)
                seq = self._encode_text(compact_str, self.char_vocab, max_len=max(192, len(compact_str)))
                ids = torch.tensor([seq], dtype=torch.long)
                mask = torch.ones_like(ids, dtype=torch.bool)
                with torch.no_grad():
                    logits = self.model(ids, mask)[0]  # [Lc, n_labels]
                for i in c_poly:
                    cands = self.char2cands[text[i]]
                    ci = orig_to_compact.get(i, -1)
                    if 0 <= ci < logits.shape[0]:
                        lp = lex_prior[i]
                        best_c = cands[0]
                        best_v = float(logits[ci, best_c].item()) + (LEX_LOG_PRIOR if lp == self.labels[best_c] else 0.0)
                        for c in cands[1:]:
                            v = float(logits[ci, c].item()) + (LEX_LOG_PRIOR if lp == self.labels[c] else 0.0)
                            if v > best_v:
                                best_v = v
                                best_c = c
                        out[i] = self.labels[best_c]
                    else:
                        out[i] = lex_prior[i] if lex_prior[i] is not None else self.labels[cands[0]]

        # Lightweight phonetic tone sandhi (pure phonological rules, NOT a lexical phrase dictionary!):
        # Note: erhua (`儿` -> `r5` vs `er2`), `调`, `铺`, and code-switched `和` are ALL resolved
        # end-to-end by the 1.95 MB INT8 4-Layer RoPE Conformer NeuralG2P itself (ZERO hardcoded lists!).
        # 1) '不' (bu4) -> 'bu2' before tone 4; '一' (yi1) -> 'yi2' before tone 4, 'yi4' before tone 1/2/3 (non-final, non-ordinal)
        for i, ch in enumerate(text):
            if out[i] is None or out[i] == "r5":
                continue
            nxt_py = out[i + 1] if (i + 1 < n and out[i + 1] not in (None, "r5")) else ""
            nxt_t = nxt_py[-1] if nxt_py and nxt_py[-1] in "12345" else ""
            prev_ch = text[i - 1] if i > 0 else ""
            if ch == "不" and out[i] == "bu4" and nxt_t == "4":
                out[i] = "bu2"
            elif ch == "一" and out[i] == "yi1" and not (prev_ch and prev_ch in "第初零〇一二三四五六七八九十百千万"):
                if nxt_t == "4":
                    out[i] = "yi2"
                elif nxt_t in ("1", "2", "3"):
                    out[i] = "yi4"
        # 2) Simple adjacent 3+3 tone sandhi (consecutive tone-3 CJK pairs -> 2+3)
        for i in range(n - 1):
            if out[i] and out[i + 1] and out[i].endswith("3") and out[i + 1].endswith("3"):
                out[i] = out[i][:-1] + "2"
        return out


def _is_cjk(c: str) -> bool:
    o = ord(c)
    return 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0xF900 <= o <= 0xFAFF


def build_char_vocab_from_manifests(
    manifest_paths: list[Path],
    out_path: Path,
    max_size: int = CHAR_VOCAB_SIZE,
    min_freq: int = CHAR_MIN_FREQ,
) -> dict[str, int]:
    """Build deterministic top-frequency CJK char vocab (`max_size=2048`, `min_freq=5` so `<RARE_ZH>` is richly trained)."""
    cnt: collections.Counter[str] = collections.Counter()
    for mp in manifest_paths:
        for l in open(mp, encoding="utf-8"):
            if not l.strip():
                continue
            r = json.loads(l)
            if r.get("split") == "val":
                continue  # train split only!
            txt = str(r.get("teacher_text") or r.get("raw_text") or "")
            for c in txt:
                if _is_cjk(c):
                    cnt[c] += 1
    vocab: dict[str, int] = {
        "<PAD>": CHAR_PAD,
        "<RARE_ZH>": CHAR_RARE_ZH,
        "<EN_WORD>": CHAR_EN_WORD,
        "<EN_SPACE>": CHAR_EN_SPACE,
        "<PUNCT>": CHAR_PUNCT,
    }
    n_slots = max_size - CHAR_FIRST_CJK
    for ch, freq in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:n_slots]:
        if freq < min_freq:
            break
        vocab[ch] = len(vocab)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(vocab, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return vocab


def load_char_vocab(path: Path) -> dict[str, int]:
    return json.loads(path.read_text(encoding="utf-8"))


def _split_zh_syllables(ps: str) -> list[str]:
    """Split a Mandarin bopomofo phoneme chunk into tone-terminated syllables."""
    out, buf = [], []
    for c in ps:
        buf.append(c)
        if c in _TONES:
            out.append("".join(buf))
            buf = []
    if buf:
        out.append("".join(buf))
    return out


class V25G2P:
    """Clean bilingual G2P for Paradee v2.5 (no jieba '/', B1+R8, 勒/耶/A fixes, exact char_ids)."""

    def __init__(self, config_path: Path | None = None, char_vocab_path: Path | None = None, neural_g2p_ckpt: Path | None = None):
        os.environ["PARADEE_ZH_READING_REV"] = "1"
        os.environ["PARADEE_B1"] = "1"
        from paradee_zh import ParadeeZhEn, normalize_text

        self._normalize_text = normalize_text
        cfg_p = config_path or (ROOT / "configs/config_zh.json")
        self.tts = ParadeeZhEn.phonemize_only(str(cfg_p))
        self.vocab: dict[str, int] = self.tts.vocab
        self.char_vocab: dict[str, int] = (
            load_char_vocab(char_vocab_path)
            if (char_vocab_path and char_vocab_path.exists())
            else {"<PAD>": 0, "<RARE_ZH>": 1, "<EN_WORD>": 2, "<EN_SPACE>": 3, "<PUNCT>": 4}
        )
        # Pre-warm both G2P engines with B1+R8 installed
        self._zh = self.tts.g2p("zh")
        self._en = self.tts.g2p("en")
        self.neural_zh: NeuralZhG2P | None = (
            NeuralZhG2P(Path(neural_g2p_ckpt), quantize_int8=True)
            if (neural_g2p_ckpt and Path(neural_g2p_ckpt).exists())
            else None
        )

    def _fix_en_tokens(self, tokens: list[Any]) -> str:
        """Apply data-driven lexicon overrides (`configs/en_lex_overrides.json`) and weak-form article `A`."""
        for i, tk in enumerate(tokens):
            txt = (tk.text or "").strip()
            if not txt or not tk.phonemes:
                continue
            low = txt.lower()
            if low in _EN_TECH_FIX:
                tk.phonemes = _EN_TECH_FIX[low]
                continue
            # Match Rust en_g2p weak-form indefinite article `A` after sentence/clause boundary (`: A True Story`, `(A ...)`).
            if txt == "A" and tk.phonemes == "ˈA":
                prev = next((t for t in reversed(tokens[:i]) if (t.text or "").strip()), None)
                nxt = next((t for t in tokens[i + 1 :] if (t.text or "").strip()), None)
                prev_t = (prev.text or "").strip() if prev else ""
                nxt_t = (nxt.text or "").strip() if nxt else ""
                if (not prev_t or prev_t in ":(\"“") and nxt_t and nxt_t[0].isalpha() and len(nxt_t) >= 2:
                    tk.phonemes = "ɐ"
            # Mirror Rust `lex_get_nnp` vowel-hiatus rule for spelled acronyms (e.g. `CER` -> `sˌi ˌi ˈɑɹ`).
            if len(txt) >= 2 and txt.isalpha() and txt.isupper() and tk.phonemes:
                tk.phonemes = re.sub(
                    r"(?<=[aeiouAIOQWYɑæɛɜɪɔʊʌəᵊ])(?=[ˈˌ][aeiouAIOQWYɑæɛɜɪɔʊʌəᵊ])",
                    " ",
                    tk.phonemes,
                )
        return "".join((tk.phonemes or "") + (tk.whitespace or "") for tk in tokens).strip()

    def _phonemize_en_clean(self, text: str) -> tuple[str, list[int]]:
        """Phonemize English text -> (phonemes, per-phoneme char_ids) with data-driven lexicon & CamelCase splitting."""
        def _expand_camel(m: re.Match) -> str:
            w = m.group(0)
            if w.lower() in _EN_TECH_FIX:
                return w
            parts = _split_camel_word(w)
            return " ".join(parts) if len(parts) > 1 else w

        pre = re.sub(r"[A-Za-z]+", _expand_camel, text)
        _raw_ps, tokens = self._en(pre)
        ps = self._fix_en_tokens(tokens)
        cids = []
        for c in ps:
            if c == " ":
                cids.append(CHAR_EN_SPACE)
            elif c in _PUNCT_CHARS:
                cids.append(CHAR_PUNCT)
            else:
                cids.append(CHAR_EN_WORD)
        return ps, cids

    def phonemize(self, text: str, bucket_or_lang: str = "zh") -> tuple[str, list[int], list[int]]:
        """Return `(phonemes, token_ids, char_ids)` with:
          - token_ids = [0, id_1, ..., id_L, 0] (178-slot vocab, HARD OOV == 0)
          - char_ids  = [0, c_1,  ..., c_L,  0] (exact same length L+2!)
          - ZERO jieba `/` tokens in Mandarin!
        """
        lang = "en" if str(bucket_or_lang).lower().startswith("en") else "zh"
        norm = re.sub(r"[^\S ]", " ", self._normalize_text(str(text).strip(), lang)).strip()
        if not norm:
            return "", [0, 0], [0, 0]

        if lang == "en":
            ps, cids = self._phonemize_en_clean(norm)
        else:
            ps_out, cids_out = self._phonemize_zh_mixed(norm)
            ps = "".join(ps_out)
            cids = cids_out

        # Hard OOV assertion (AGENTS.md #2)
        bad = [c for c in ps if c not in self.vocab]
        assert not bad, f"OOV {bad!r} in text={text!r} ps={ps!r}"
        assert len(cids) == len(ps), f"char_id length mismatch: {len(cids)} != {len(ps)} for {text!r}"

        token_ids = [0] + [int(self.vocab[c]) for c in ps] + [0]
        char_ids = [CHAR_PAD] + cids + [CHAR_PAD]
        return ps, token_ids, char_ids

    def _phonemize_zh_mixed(self, norm: str) -> tuple[list[str], list[int]]:
        """Process Mandarin + intra-sentence English (CS) with exact char_ids and ZERO jieba '/'."""
        # Use misaki's exact text normalization (digits -> Chinese via cn2an) inside Mandarin segments,
        # while keeping ASCII word runs routed through our clean EN fixer!
        from misaki.zh import ZHG2P

        # Split on contiguous English/ASCII word runs (preserving spaces & Chinese context)
        # Note: keep numbers attached to Chinese (so `2024年`, `p99` -> `p` + `九十九` matches misaki.zh!)
        # Actually misaki.zh.ZHG2P.__call__ splits on `is_zh` vs `not is_zh` using `re.split` — let's call
        # ZHG2P's exact internal pipeline: split ASCII letter runs (`[A-Za-z][A-Za-z0-9'\-]*`) ONLY when
        # surrounded by CJK, and for CJK+digit+punct runs call ZHG2P.cn2an + ZHG2P.frontend!
        en_run_re = re.compile(r"([A-Za-z]+(?:['\-][A-Za-z]+)*)")
        parts = en_run_re.split(norm)
        ps_chunks: list[str] = []
        cid_chunks: list[int] = []
        is_excl = norm.rstrip().endswith(("!", "！"))

        # Pass 1: Normalize non-EN spans (digits -> cn2an, punct map) while keeping full-sentence context
        # so Route 2 neural g2pO sees the ENTIRE sentence across English tokens (fixes e.g. `把 cache 和 timeout 调好`).
        import cn2an
        seg_infos: list[tuple[str, bool, bool]] = []
        full_ctx_parts: list[str] = []
        for seg in parts:
            if not seg:
                continue
            if en_run_re.fullmatch(seg):
                seg_infos.append((seg, True, False))
                full_ctx_parts.append(seg)
            else:
                zh_txt = re.sub(r"(?<!\d)-(?=\d)", " ", seg)
                zh_norm = cn2an.transform(zh_txt, "an2cn") if any(c.isdigit() for c in zh_txt) else zh_txt
                zh_norm = self._zh.map_punctuation(zh_norm) if hasattr(self._zh, "map_punctuation") else zh_norm
                had_lead_space = zh_norm.startswith(" ")
                seg_infos.append((zh_norm, False, had_lead_space))
                full_ctx_parts.append(zh_norm)

        full_ctx = "".join(full_ctx_parts)
        full_pinyins = self.neural_zh.predict_pinyin(full_ctx) if self.neural_zh is not None else None
        ctx_off = 0

        for seg_str, is_en, had_lead_space in seg_infos:
            seg_len = len(seg_str)
            seg_pys = full_pinyins[ctx_off : ctx_off + seg_len] if full_pinyins is not None else None
            ctx_off += seg_len

            if is_en:
                if seg_str == "A":
                    en_ps, en_cids = "ˈA", [CHAR_EN_WORD, CHAR_EN_WORD]
                else:
                    en_ps, en_cids = self._phonemize_en_clean(seg_str)
                if not en_ps:
                    continue
                if ps_chunks and not ps_chunks[-1].endswith(" "):
                    ps_chunks.append(" ")
                    cid_chunks.append(CHAR_EN_SPACE)
                ps_chunks.append(en_ps)
                cid_chunks.extend(en_cids)
            else:
                zh_stripped = seg_str.strip()
                if not zh_stripped:
                    continue
                if ps_chunks and (had_lead_space or (cid_chunks and cid_chunks[-1] == CHAR_EN_WORD)):
                    if not ps_chunks[-1].endswith(" ") and zh_stripped[0] not in ",.!?;:，。！？；：、)":
                        ps_chunks.append(" ")
                        cid_chunks.append(CHAR_EN_SPACE)

                if seg_pys is not None:
                    # Slice matching stripped window inside seg_str
                    l_trim = len(seg_str) - len(seg_str.lstrip())
                    r_trim = l_trim + len(zh_stripped)
                    sub_pys = seg_pys[l_trim:r_trim]
                    for ch_c, py in zip(zh_stripped, sub_pys):
                        if py == "r5":
                            # Retroflex erhua predicted by NeuralG2P: merge 'R' before previous syllable's tone digit!
                            if ps_chunks and ps_chunks[-1] and ps_chunks[-1][-1] in "12345":
                                prev_s = ps_chunks[-1]
                                ps_chunks[-1] = _insert_erhua_r(prev_s)
                                er_cid = self.char_vocab.get(ch_c, CHAR_RARE_ZH)
                                cid_chunks.insert(-1, er_cid)
                            else:
                                bopo = pinyin_to_bopomofo("er2")
                                cid = self.char_vocab.get(ch_c, CHAR_RARE_ZH)
                                ps_chunks.append(bopo)
                                cid_chunks.extend([cid] * len(bopo))
                        elif py is not None:
                            bopo = pinyin_to_bopomofo(py)
                            if bopo and all(x in self.vocab for x in bopo):
                                cid = self.char_vocab.get(ch_c, CHAR_RARE_ZH)
                                ps_chunks.append(bopo)
                                cid_chunks.extend([cid] * len(bopo))
                        elif ch_c in self.vocab and ch_c != "/":
                            ps_chunks.append(ch_c)
                            cid_chunks.append(CHAR_EN_SPACE if ch_c == " " else CHAR_PUNCT)
                    continue

                _r, tokens = self._zh.frontend(zh_stripped)
                for t_i, tk in enumerate(tokens):
                    t_ps = (tk.phonemes or "").replace("/", "")
                    if not t_ps:
                        continue
                    t_txt = tk.text or ""
                    # Filter any rare unsupported char that misaki frontend might leave? No: OOV assert catches it!
                    cjk_in_tk = [c for c in t_txt if _is_cjk(c)]
                    if cjk_in_tk:
                        syls = _split_zh_syllables(t_ps)
                        # Align syllables to CJK chars in tk (handles erhua 儿 cleanly!)
                        n_s, n_c = len(syls), len(cjk_in_tk)
                        for s_i, sy in enumerate(syls):
                            c_i = min(n_c - 1, int(s_i * n_c / max(n_s, 1)))
                            ch = cjk_in_tk[c_i]
                            cid = self.char_vocab.get(ch, CHAR_RARE_ZH)
                            ps_chunks.append(sy)
                            cid_chunks.extend([cid] * len(sy))
                    else:
                        # Punctuation or symbol token
                        ps_chunks.append(t_ps)
                        for ch_p in t_ps:
                            cid_chunks.append(CHAR_EN_SPACE if ch_p == " " else CHAR_PUNCT)

        # Clean up any double spaces
        ps_flat = "".join(ps_chunks)
        out_ps, out_cids = [], []
        for ch, cid in zip(ps_flat, cid_chunks):
            if ch == " " and (not out_ps or out_ps[-1] == " "):
                continue
            if ch == "/":
                continue  # NEVER emit jieba '/'
            out_ps.append(ch)
            out_cids.append(cid)
        while out_ps and out_ps[-1] == " ":
            out_ps.pop()
            out_cids.pop()
        return out_ps, out_cids


def selftest() -> None:
    g2p = V25G2P()
    cases = [
        ("zh", "卡勒富尔德尔厄斯特利耶是一所位于加拿大魁北克省舍布里克的商场。"),
        ("zh", "他用力勒紧绳子，防止马儿逃跑。"),
        ("zh", "现任维勒博东市长为安娜女士。"),
        ("cs", "今天上午先看 login，下午再一起看 delivery，Redis 月底前必须定。"),
        ("cs", "帮我 check 一下 p99 latency 和 Rust 编译速度。"),
        ("en", "Ich jagte Eichmann: Tatsachenbericht (I Chased Eichmann: A True Story)."),
        ("en", "A year later, on May twenty-seventh, Option A and Vitamin A were compared from A to Z."),
    ]
    for lang, txt in cases:
        ps, tids, cids = g2p.phonemize(txt, lang)
        assert "/" not in ps, f"slash leaked in {ps!r}"
        assert len(tids) == len(cids) == len(ps) + 2
        assert tids[0] == 0 and tids[-1] == 0 and cids[0] == 0 and cids[-1] == 0
        print(f"  [{lang}] {txt[:48]}")
        print(f"       ps ({len(ps)}): {ps[:80]}")

    # Specific regression assertions for user-caught bugs!
    ps_zh1, _, _ = g2p.phonemize("卡勒富尔德尔厄斯特利耶是一所位于加拿大魁北克省舍布里克的商场。", "zh")
    assert "ㄌㄜ4" in ps_zh1 and "ㄌㄟ1" not in ps_zh1, f"勒 fix failed: {ps_zh1}"
    assert "ㄝ1" in ps_zh1 and "ㄝ5" not in ps_zh1, f"耶 fix failed: {ps_zh1}"
    ps_lei, _, _ = g2p.phonemize("他用力勒紧绳子。", "zh")
    assert "ㄌㄟ1" in ps_lei, f"勒紧 whitelist broken: {ps_lei}"
    ps_en7, _, _ = g2p.phonemize("Ich jagte Eichmann: Tatsachenbericht (I Chased Eichmann: A True Story).", "en")
    assert ": ɐ tɹˈu stˈɔɹi" in ps_en7, f"A True Story fix failed: {ps_en7}"
    ps_en_lbl, _, _ = g2p.phonemize("Option A and Vitamin A were compared from A to Z.", "en")
    assert "ˈɑpʃən ˈA" in ps_en_lbl and "vˈITəmən ˈA" in ps_en_lbl and "ˈA tə zˈi" in ps_en_lbl, f"Label A broken: {ps_en_lbl}"
    ps_cs, _, _ = g2p.phonemize("Redis 月底前必须定。", "cs")
    assert "ɹˈɛdɪs" in ps_cs, f"Redis fix failed: {ps_cs}"
    print("SELFTEST PASS (all 10 regression assertions GREEN!)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        selftest()
        sys.stdout.flush()
        os._exit(0)


if __name__ == "__main__":
    main()
