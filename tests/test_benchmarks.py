"""The published benchmark set is an artifact: it must not drift.

`release/benchmarks/eval_set.jsonl` is what the horizontal table in `release/benchmarks/` is
computed on, and what outside readers are invited to re-run. So it gets the same treatment as
the weights: a hash gate, a schema gate, and the "the harness can actually load it" gate.

What CANNOT drift silently:
  * the byte count and sha256 recorded in `eval_set.meta.json`;
  * the row counts per language and category (the meta table is the published claim);
  * the reference-normalisation rule (AGENTS.md #12: cn2an for zh/cs, untouched for en);
  * the phoneme-length envelope (the meta claim "max 157, no chunking").

Skipped (not failed) when the front end or an optional dependency is absent, so a minimal CI
still checks the file-level contract.
"""
import hashlib
import json
import os
import re

import pytest

# Locally the text front end is optional (the runtime works with phonemes alone), so these tests
# skip when misaki/cn2an are absent. In the CI `frontend` job PARADEE_ZH_REQUIRE_FRONTEND=1 turns
# that skip into a FAILURE: a skipped drift test must never be read as a green gate.
REQUIRE_FRONTEND = os.environ.get("PARADEE_ZH_REQUIRE_FRONTEND") == "1"


def need(*mods):
    for mod in mods:
        try:
            __import__(mod)
        except Exception as e:                                  # noqa: BLE001
            if REQUIRE_FRONTEND:
                pytest.fail(f"{mod} is missing but PARADEE_ZH_REQUIRE_FRONTEND=1 ({e})")
            pytest.skip(f"{mod} not installed ({e})")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = os.path.join(ROOT, "release", "benchmarks")
SET = os.path.join(BENCH, "eval_set.jsonl")
META = os.path.join(BENCH, "eval_set.meta.json")
PROBE = os.path.join(BENCH, "unreadable_probe.jsonl")


def _rows(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def test_files_present():
    for p in (SET, META, PROBE):
        assert os.path.exists(p), f"missing published benchmark artifact: {p}"


def test_meta_hash_matches_bytes():
    meta = json.load(open(META, encoding="utf-8"))
    got = hashlib.sha256(open(SET, "rb").read()).hexdigest()
    assert got == meta["sha256"], (
        "eval_set.jsonl changed without updating eval_set.meta.json -- regenerate the meta "
        "deliberately (a sentence edit invalidates published numbers)")
    got_probe = hashlib.sha256(open(PROBE, "rb").read()).hexdigest()
    assert got_probe == meta["probe_sha256"]


def test_schema_and_counts_match_meta():
    rows = _rows(SET)
    meta = json.load(open(META, encoding="utf-8"))
    assert len(rows) == meta["n"] == 400
    ids = [r["id"] for r in rows]
    assert len(set(ids)) == len(ids), "duplicate id"
    assert len({(r["lang"], r["text"]) for r in rows}) == len(rows), "duplicate sentence"
    assert {r["lang"] for r in rows} == {"zh", "en", "cs"}
    counts = {}
    for r in rows:
        counts[f"{r['lang']}/{r['category']}"] = counts.get(f"{r['lang']}/{r['category']}", 0) + 1
    assert counts == meta["counts"], "category counts differ from the published table"
    for r in rows:
        assert r["text"] == r["text"].strip() and "\n" not in r["text"]
        assert set(r) == {"id", "lang", "category", "text"}, f"unexpected keys in {r['id']}"
    # English rows must not carry Arabic digits: the reference is the text itself.
    assert not any(any(c.isdigit() for c in r["text"]) for r in rows if r["lang"] == "en")


def test_harness_loads_the_set():
    """The harness validates while it loads; a stale set would fail here, not after 40 minutes."""
    import public_bench
    rows = public_bench.load_set(SET)
    assert len(rows) == 400


def test_reference_normalisation_rule():
    need("cn2an", "misaki")
    import public_bench
    rows = public_bench.add_refs(public_bench.load_set(SET))
    by = {r["id"]: r for r in rows}
    # zh: digits become Han characters; en: text is left alone.
    zh = next(r for r in rows if r["lang"] == "zh" and any(c.isdigit() for c in r["text"]))
    assert zh["ref_norm"] != zh["ref"], f"{zh['id']} kept its digits: cn2an did not run"
    en = next(r for r in rows if r["lang"] == "en")
    assert en["ref_norm"] == en["ref"]
    assert by["zh-001"]["ref"] == by["zh-001"]["text"]


def test_reference_uses_the_runtime_normaliser():
    """Regression for a real bug (2026-12-01).

    `cn2an.transform(text)` alone is the rule for already-normalised corpus text, but this set is
    raw user text: it turned "$12,500" into "十二,五百" and "2026-08-14" into
    "二千零二十六负八负十四", i.e. the reference was wrong for the rows it scores. The harness now
    runs the runtime's own `normalize_text` first. If this test fails, published CER numbers for
    zh/cs are not comparable with the model card.
    """
    need("cn2an", "misaki")
    import public_bench
    by = {r["id"]: r for r in public_bench.add_refs(public_bench.load_set(SET))}
    assert "一万二千五百" in by["zh-075"]["ref_norm"], by["zh-075"]
    assert "十四点五分" in by["zh-080"]["ref_norm"], by["zh-080"]
    assert "二零二六年八月十四日" in by["zh-101"]["ref_norm"], by["zh-101"]
    for r in by.values():
        if r["lang"] in ("zh", "cs"):
            assert not re.search(r"[0-9]", r["ref_norm"]), (r["id"], r["ref"], r["ref_norm"])


def test_phoneme_envelope_if_front_end_available():
    """The meta claims max 157 phonemes and zero rows over 250 (no chunking). Re-measure it."""
    need("misaki")
    import paradee_zh
    import voices
    meta = json.load(open(META, encoding="utf-8"))
    tts = paradee_zh.ParadeeZhEn.phonemize_only(os.path.join(ROOT, "data", "config_zh.json"))
    lens = []
    for r in _rows(SET):
        ps, _ = tts.phonemize(r["text"], voices.voice_for_lang(r["lang"]))
        lens.append(len(ps))
    assert len(lens) == meta["n"]
    assert min(lens) == meta["phoneme_len"]["min"]
    assert max(lens) == meta["phoneme_len"]["max"]
    assert sum(1 for x in lens if x > 250) == meta["phoneme_len"]["over_250"] == 0
    # percentile_method is recorded in the meta because numpy's default (linear) gives 119 while
    # sorted[int(0.95*n)] gives 126 -- an unlabelled p95 is not a checkable number.
    method = meta["phoneme_len"].get("percentile_method")
    assert method, "meta must record which percentile convention it used"
    import numpy as np
    want50 = int(np.percentile(lens, 50, method=method))
    want95 = int(np.percentile(lens, 95, method=method))
    assert (want50, want95) == (meta["phoneme_len"]["p50"], meta["phoneme_len"]["p95"]), (want50, want95)


def test_design_rules_hold():
    """The published category rules are claims; check them instead of trusting the prose."""
    rows = _rows(SET)
    # `long` exists in both languages with different units: characters for zh, words for en.
    zh_long = [r for r in rows if r["category"] == "long" and r["lang"] == "zh"]
    assert len(zh_long) == 21
    for r in zh_long:
        n = len([c for c in r["text"] if not c.isspace()])
        assert 30 <= n <= 48, (r["id"], n, r["text"])
    en_long = [r for r in rows if r["category"] == "long" and r["lang"] == "en"]
    assert len(en_long) == 10
    for r in en_long:
        assert 8 <= len(r["text"].split()) <= 30, (r["id"], len(r["text"].split()))
    # polyphone rows must actually contain a context-dependent character
    poly = [r for r in rows if r["category"] == "polyphone"]
    assert poly and all(any(c in r["text"] for c in "为行长重还差了得地着") for r in poly)
    erhua = [r for r in rows if r["category"] == "erhua"]
    assert erhua and all("儿" in r["text"] for r in erhua)


def test_unreadable_probe_is_refused_in_strict_mode():
    """If strict mode starts accepting these, the published policy statement is wrong."""
    need("misaki")
    import paradee_zh
    import voices
    tts = paradee_zh.ParadeeZhEn.phonemize_only(os.path.join(ROOT, "data", "config_zh.json"))
    accepted = []
    for r in _rows(PROBE):
        try:
            tts.phonemize(r["text"], voices.voice_for_lang(r["lang"]))
            accepted.append(r["id"])
        except paradee_zh.OOVError:
            pass
    assert not accepted, f"strict mode accepted {accepted}; update the probe and the docs"


# --------------------------------------------------------------------- published table contracts
SIZES = os.path.join(BENCH, "sizes.json")
TABLE = os.path.join(BENCH, "table.json")


def test_every_published_system_has_a_size_row():
    """The table has one row per system; the size table must cover the same set.

    A missing size row means the reader compares our weights against someone else's install.
    """
    sizes = json.load(open(SIZES, encoding="utf-8"))["systems"]
    table = json.load(open(TABLE, encoding="utf-8"))["systems"]
    assert set(sizes) == set(table), f"size rows {sorted(sizes)} != table rows {sorted(table)}"


def test_size_columns_are_ordered():
    """weights <= runtime <= install, and params is a positive number.

    A runtime smaller than the weights is a measurement bug (it cannot be), and an install
    smaller than the runtime means the venv was not counted.
    """
    for name, s in json.load(open(SIZES, encoding="utf-8"))["systems"].items():
        assert s["params_m"] and s["params_m"] > 0, name
        assert s["weights_bytes"] > 0, name
        assert s["weights_bytes"] <= s["runtime_bytes"] <= s["install_bytes"], (
            name, s["weights_bytes"], s["runtime_bytes"], s["install_bytes"])
        assert s["weights_bytes"] <= s["install_bytes"], name


def test_table_rows_name_their_checkpoints_and_licence():
    """No anonymous competitor rows.

    The first version of the table called a two-checkpoint composite "Kokoro-82M"; a reader who
    benchmarks the stock v1.0 checkpoint on Chinese gets a different answer. Every row must name
    the checkpoint(s) it ran and its licence.
    """
    systems = json.load(open(TABLE, encoding="utf-8"))["systems"]
    for name, r in systems.items():
        st = r.get("stats") or {}
        assert st.get("checkpoints"), f"{name}: no checkpoint identity"
        assert st.get("license"), f"{name}: no licence"
        assert st.get("artifact"), f"{name}: no artifact string"
    assert "v1.1-zh" in " ".join(systems["kokoro82m"]["stats"]["checkpoints"]), (
        "the Kokoro row must say v1.1-zh; plain 'Kokoro-82M' reads as v1.0, which cannot speak Chinese")
    md = open(os.path.join(BENCH, "BENCHMARKS.md"), encoding="utf-8").read()
    for name in systems:
        assert name in md, f"{name} missing from BENCHMARKS.md"


def test_published_paths_have_no_home_directories():
    """The released table and size file are public artifacts; no absolute home paths."""
    needles = ["/" + "Users/", "/" + "home/"]
    for p in (TABLE, SIZES):
        txt = open(p, encoding="utf-8").read()
        hits = [n for n in needles if n in txt]
        assert not hits, f"{p} leaks a home directory: {hits}"
