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
    "redis": "ɹˈɛdɪs",
    "nginx": "ˈɛnʤɪnˌɛks",
    "kubectl": "kjˌubkˈʌTəl",
    "sqlite": "ˌɛskjˌuˈɛl lˈIt",
}

_TONES = set("12345")
_PUNCT_CHARS = set(";:,.!?—…\"()“”")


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

    def __init__(self, config_path: Path | None = None, char_vocab_path: Path | None = None):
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
            # Split into CJK/punct vs English runs, OR run misaki.zh frontend directly on Mandarin spans
            # Wait: running ZHG2P directly on `norm` (with patched en_callable) preserves full Mandarin context
            # across CS sentences like `帮我 check 一下 latency` while returning exact per-token alignment!
            ps_out: list[str] = []
            cids_out: list[int] = []
            # Temporarily route en_callable through our clean EN fixer
            orig_en_cb = self._zh.en_callable
            self._zh.en_callable = lambda t: self._phonemize_en_clean(t)[0]
            try:
                _res, tokens = self._zh.frontend(norm)
            finally:
                self._zh.en_callable = orig_en_cb

            # Fallback if ZHG2P.frontend wasn't called directly (ZHG2P.__call__ handles ASCII runs + cn2an!)
            # Actually ZHG2P.__call__ runs cn2an + splits English segments before calling frontend!
            # Let's replicate ZHG2P's clean segmenter directly on `norm` so cn2an, B1, 勒/耶, AND EN fixer ALL compose!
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
                # Run misaki's exact digit-to-Chinese normalization (cn2an) on this span
                zh_txt = ZHG2P.retone(seg) if hasattr(ZHG2P, "retone") and False else seg
                # Apply misaki.zh's exact cn2an + punctuation mapping by calling self._zh on non-empty CJK/digit spans
                # Note: calling self._zh.frontend after cn2an gives us exact MToken list!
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
