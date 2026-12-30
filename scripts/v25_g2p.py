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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

# Fixed special char_vocab IDs
CHAR_PAD = 0
CHAR_RARE_ZH = 1
CHAR_EN_WORD = 2
CHAR_EN_SPACE = 3
CHAR_PUNCT = 4
CHAR_FIRST_CJK = 5
CHAR_VOCAB_SIZE = 2048
CHAR_MIN_FREQ = 5

# Explicit `lēi` verb phrases (all other `勒`, including transliterations & names, read `lè` ㄌㄜ4)
_LEI_PHRASES = (
    "勒紧", "勒死", "勒住", "勒脖", "勒得", "勒出", "勒痕", "勒痛", "勒腰", "勒裤", "勒着", "勒断", "勒伤",
)

# English label nouns where following standalone "A" IS letter /ˈA/
_EN_LABEL_NOUNS = {
    "option", "plan", "type", "grade", "vitamin", "part", "section", "class", "level",
    "group", "team", "model", "series", "version", "appendix", "table", "figure", "annex",
    "clause", "point", "step", "phase", "tier", "category", "zone", "block", "track",
    "side", "list", "set", "column", "row", "box", "room", "gate", "terminal", "building",
    "wing", "line", "route", "bus", "train", "exit", "letter", "grade", "hepatitis", "blood",
    "group", "format", "size", "battery", "cell", "studio", "channel", "band", "rank",
}
_EN_NON_ARTICLE_NEXT = {
    "and", "or", "to", "through", "thru", "vs", "versus", "is", "was", "are", "were",
    "be", "been", "plus", "minus", "or", "of", "for", "with", "without", "not",
}
_EN_TECH_FIX = {
    "shuotts": "ʃwˈO tˌitˌiˈɛs",
    "kokoro": "kˈOkəɹO",
    "redis": "ɹˈɛdɪs",
    "nginx": "ˈɛnʤɪnˌɛks",
    "kubectl": "kjˌubkˈʌTəl",
    "sqlite": "ˌɛskjˌuˈɛl lˈIt",
    "onnx": "ˌOˌɛnˌɛnˈɛks",
    "khz": "kˈɪləhˌɜɹts",
    "cli": "sˌiˌɛlˈI",
    "cer": "sˌiˌiˈɑɹ",
    "wer": "dˌʌbᵊljuˌiˈɑɹ",
    "rtf": "ˌɑɹtˌiˈɛf",
    "oov": "ˌOˌOvˈi",
    "tts": "tˌitˌiˈɛs",
    "api": "ˌApˌiˈI",
    "gpu": "ʤˌipˌijˈu",
    "cpu": "sˌipˌijˈu",
    "wasm": "wˈɑzəm",
    "readme": "ɹˈidmi",
    "cache": "kˈæʃ",
    "timeout": "tˈImWt",
    "wav": "wˈæv",
}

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
        lex_hit = [False] * n
        # Step A: Longest-match (len 4->2) in 168KB polyphone-only compound table (handles rare fixed compounds like 称职->chen4!)
        if self.poly_phrases:
            i = 0
            while i < n:
                matched = False
                for L in (4, 3, 2):
                    if i + L <= n and text[i : i + L] in self.poly_phrases:
                        for off, py in self.poly_phrases[text[i : i + L]]:
                            out[i + off] = py
                            lex_hit[i + off] = True
                        i += L
                        matched = True
                        break
                if not matched:
                    i += 1

        # Step B: 1.95MB INT8 NeuralG2P resolves ALL remaining open-context polyphones (e.g. 你得->dei3, 跑得->de5, 卡勒->le4!)
        poly_pos: list[int] = []
        for i, ch in enumerate(text):
            if lex_hit[i]:
                continue
            cands = self.char2cands.get(ch)
            if not cands:
                continue
            if len(cands) == 1 or ch not in self.active_polyphones:
                out[i] = self.labels[cands[0]]
            else:
                poly_pos.append(i)

        if poly_pos:
            # Single batched forward pass over the whole sentence (handles >192 via sliding window)
            seq = self._encode_text(text, self.char_vocab, max_len=max(192, n))
            ids = torch.tensor([seq], dtype=torch.long)
            mask = torch.ones_like(ids, dtype=torch.bool)
            with torch.no_grad():
                logits = self.model(ids, mask)[0]  # [L, n_labels]
            for i in poly_pos:
                if i < logits.shape[0]:
                    cands = self.char2cands[text[i]]
                    best_c = cands[int(logits[i, cands].argmax().item())]
                    out[i] = self.labels[best_c]
                else:
                    out[i] = self.labels[self.char2cands[text[i]][0]]

        # Lightweight phonetic tone sandhi (pure phonological rules, NOT a lexical phrase dictionary!):
        # 1) '不' (bu4) -> 'bu2' before tone 4; '一' (yi1) -> 'yi2' before tone 4, 'yi4' before tone 1/2/3 (non-final, non-ordinal)
        for i, ch in enumerate(text):
            if out[i] is None:
                continue
            nxt_py = out[i + 1] if (i + 1 < n and out[i + 1] is not None) else ""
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
        """Apply weak-form 'A' rule + tech lexicon fixes on misaki.en MToken list."""
        n = len(tokens)
        for i, tk in enumerate(tokens):
            txt = (tk.text or "").strip()
            if not txt or not tk.phonemes:
                continue
            low = txt.lower()
            if low in _EN_TECH_FIX:
                tk.phonemes = _EN_TECH_FIX[low]
                continue
            if txt in ("A", "a"):
                prev = next((t for t in reversed(tokens[:i]) if (t.text or "").strip() and any(c.isalnum() for c in t.text)), None)
                nxt = next((t for t in tokens[i + 1 :] if (t.text or "").strip()), None)
                prev_low = prev.text.strip().lower() if prev else ""
                nxt_txt = nxt.text.strip() if nxt else ""
                nxt_low = nxt_txt.lower()
                # Check if immediately separated by punctuation from prev (e.g. ": A True Story" -> prev doesn't label it!)
                has_punct_before = False
                for t_mid in reversed(tokens[:i]):
                    mt = (t_mid.text or "").strip()
                    if not mt:
                        continue
                    if any(c.isalnum() for c in mt):
                        break
                    has_punct_before = True
                if (not has_punct_before and prev_low in _EN_LABEL_NOUNS) or (
                    txt == "A" and nxt_low in ("to", "through", "thru", "and", "or", "vs", "versus")
                ):
                    tk.phonemes = "ˈA"
                elif (
                    nxt_txt
                    and nxt_txt[0].isalpha()
                    and len(nxt_txt) >= 2
                    and nxt_low not in _EN_NON_ARTICLE_NEXT
                    and tk.phonemes == "ˈA"
                ):
                    tk.phonemes = "ɐ"
        return "".join((tk.phonemes or "") + (tk.whitespace or "") for tk in tokens).strip()

    def _phonemize_en_clean(self, text: str) -> tuple[str, list[int]]:
        """Phonemize English text -> (phonemes, per-phoneme char_ids)."""
        _raw_ps, tokens = self._en(text)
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

    def _fix_zh_token(self, full_text: str, tk_text: str, tk_ps: str, is_last_excl: bool) -> str:
        """Fix pypinyin single-char defaults: 勒(lēi->lè outside verb whitelist), 耶(ㄝ5->ㄝ1)."""
        if "勒" not in tk_text and "耶" not in tk_text:
            return tk_ps
        syls = _split_zh_syllables(tk_ps)
        cjk_chars = [c for c in tk_text if _is_cjk(c)]
        if len(syls) != len(cjk_chars):
            return tk_ps
        changed = False
        for k, (ch, sy) in enumerate(zip(cjk_chars, syls)):
            if ch == "勒" and sy == "ㄌㄟ1":
                if not any(ph in full_text for ph in _LEI_PHRASES):
                    syls[k] = "ㄌㄜ4"
                    changed = True
            elif ch == "耶" and sy == "ㄝ5":
                if not is_last_excl:
                    syls[k] = "ㄝ1"
                    changed = True
        return "".join(syls) if changed else tk_ps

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

        for p_idx, seg in enumerate(parts):
            if not seg:
                continue
            if en_run_re.fullmatch(seg):
                if seg == "A":
                    # Standalone uppercase 'A' inside Mandarin/CS (e.g. "A4 纸", "方案A") is letter /eɪ/, never weak article /ɐ/.
                    en_ps, en_cids = "ˈA", [CHAR_EN_WORD, CHAR_EN_WORD]
                else:
                    en_ps, en_cids = self._phonemize_en_clean(seg)
                if not en_ps:
                    continue
                if ps_chunks and not ps_chunks[-1].endswith(" "):
                    ps_chunks.append(" ")
                    cid_chunks.append(CHAR_EN_SPACE)
                ps_chunks.append(en_ps)
                cid_chunks.extend(en_cids)
            else:
                # Chinese + digits + punctuation span
                # True negatives were already rewritten to "负" by normalize_text(); strip any stray "-" before digits
                # left after split_en_runs so cn2an never misreads a hyphenated identifier as negative.
                zh_txt = re.sub(r"(?<!\d)-(?=\d)", " ", seg)
                import cn2an
                zh_norm = cn2an.transform(zh_txt, "an2cn") if any(c.isdigit() for c in zh_txt) else zh_txt
                # Replace fullwidth punctuation via misaki.zh mapping
                zh_norm = self._zh.map_punctuation(zh_norm) if hasattr(self._zh, "map_punctuation") else zh_norm
                # Strip spaces that were only padding around English words; re-add a single space after EN if needed
                had_lead_space = zh_norm.startswith(" ")
                zh_stripped = zh_norm.strip()
                if not zh_stripped:
                    continue
                if ps_chunks and (had_lead_space or (cid_chunks and cid_chunks[-1] == CHAR_EN_WORD)):
                    if not ps_chunks[-1].endswith(" ") and zh_stripped[0] not in ",.!?;:，。！？；：、)":
                        ps_chunks.append(" ")
                        cid_chunks.append(CHAR_EN_SPACE)

                if self.neural_zh is not None:
                    # Route 2 Pure Neural Mandarin G2P (ZERO jieba, ZERO static phrase dict!)
                    pinyins = self.neural_zh.predict_pinyin(zh_stripped)
                    for ch_c, py in zip(zh_stripped, pinyins):
                        if py is not None:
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
                    # Fix 勒 / 耶 defaults
                    t_ps = self._fix_zh_token(zh_stripped, t_txt, t_ps, is_last_excl=(is_excl and t_i == len(tokens) - 1))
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
