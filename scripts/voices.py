"""Voice names, style-row order and teacher references in ONE place (AGENTS.md #7).

Before this module every script carried its own default: `--voices en_af_heart,zh_zf_001`,
`--eval-ref-voice zh=hexgrad/Kokoro-82M-v1.1-zh:zf_001`, `--shards 'data/teacher/zh_zf_001/...'`,
`--voice zf_001` in the corpus generator, and a golden-sentence fixture that named the voice
literally. Switching the Mandarin voice then silently broke things in ways that DO NOT raise:

  * train_text.py's free-running eval rendered the teacher reference with the OLD voice, so
    DTW/MCD/F0 comparisons measured voice mismatch on top of student error;
  * the G1/G2 reports resolved their teacher shards to a directory that no longer existed;
  * golden_check.py asked the exported package for a voice it does not contain.

So: `data/config_zh.json` is the single source of truth, and every default is derived from it.
A voice switch is then `make_configs.py --zh-voice X` plus re-running M2, with zero script edits.

Torch-free on purpose: importable from the corpus generator, the G2P gate and the ONNX runtime.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DATA_CFG = os.path.join(ROOT, "data", "config_zh.json")
_TRACKED_CFG = os.path.join(ROOT, "configs", "config_zh.json")
# The training pipeline generates data/config_zh.json; a public checkout / CI only has the
# tracked canonical copy (configs/README.md). They are byte-identical by contract.
ZH_CFG = _DATA_CFG if os.path.exists(_DATA_CFG) else _TRACKED_CFG
EN_CFG = os.path.join(ROOT, "data", "config_en.json")

# the two teacher repos. keyed by corpus bucket, because "cs" (Chinese sentences carrying English
# words) is read by the zh voice -- the sentence is Chinese, the English words are just phonemes.
REPO_FOR_LANG = {"en": "hexgrad/Kokoro-82M", "zh": "hexgrad/Kokoro-82M-v1.1-zh",
                 "cs": "hexgrad/Kokoro-82M-v1.1-zh"}


def load(path=ZH_CFG):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def voices(path=ZH_CFG):
    """The style-row order: [en_voice, zh_voice] = config['voices'] (index == style row)."""
    return list(load(path)["voices"])


def languages(path=ZH_CFG):
    return dict(load(path).get("languages") or {})


def voice_for_lang(lang, path=ZH_CFG):
    """'en' -> 'af_heart', 'zh'/'cs' -> the configured Mandarin voice. From config['languages']."""
    want = "zh" if lang == "cs" else lang
    langs = languages(path)
    for v in voices(path):
        tag = str(langs.get(v, "")).lower()
        if tag.startswith(want):
            return v
    raise SystemExit(f"no voice for language {lang!r} in {path} (languages={langs})")


def bucket_lang(bucket):
    """Corpus bucket -> language key: 'cs' (mixed) is read by the Mandarin voice, so it maps to 'zh'.

    Needed wherever a lookup is keyed by language rather than by bucket: e.g. the teacher decoder
    style pack for the cs bucket must be the ZH one, not the English one (a silent timbre bug).
    """
    return "zh" if bucket == "cs" else bucket


def en_voice(path=ZH_CFG):
    return voice_for_lang("en", path)


def zh_voice(path=ZH_CFG):
    return voice_for_lang("zh", path)


def pairs(path=ZH_CFG):
    """[('en', <en_voice>), ('zh', <zh_voice>)] in style-row order."""
    return [("en", en_voice(path)), ("zh", zh_voice(path))]


def all_pairs(path=ZH_CFG):
    """Every style row in order, language derived from config['languages']:
    [('en','af_heart'), ('zh','zf_002'), ('zh','zf_023')] when a second Mandarin voice is configured."""
    langs = languages(path)
    out = []
    for v in voices(path):
        tag = str(langs.get(v, "")).lower()
        if not tag:
            raise SystemExit(f"voice {v!r} has no entry in config['languages'] ({langs})")
        out.append(("en" if tag.startswith("en") else "zh", v))
    return out


def voice_spec(path=ZH_CFG):
    """The `--voices` string used by the trainers AND by the exporter: every row, in order.
    'en_af_heart,zh_zf_002' with one Mandarin voice, 'en_af_heart,zh_zf_002,zh_zf_023' with two."""
    return ",".join(f"{lang}_{v}" for lang, v in all_pairs(path))


def teacher_refs(path=ZH_CFG):
    """The `--eval-ref-voice` string: 'en=hexgrad/Kokoro-82M:af_heart,zh=...:zf_002'.

    The reference MUST be the same voice the corpus was synthesized with: otherwise the
    free-running teacher comparison scores a voice swap as student error.
    """
    return ",".join(f"{lang}={REPO_FOR_LANG[lang]}:{v}" for lang, v in pairs(path))


def bucket_dir(bucket, path=ZH_CFG):
    """bucket -> its corpus directory, e.g. 'zh' -> 'data/teacher/zh_zf_002'."""
    return os.path.join("data", "teacher", f"{bucket}_{voice_for_lang(bucket, path)}")


def bucket_glob(bucket, path=ZH_CFG):
    """bucket -> the shard glob the reports pass as `--shards`."""
    return os.path.join(bucket_dir(bucket, path), "shard_*.pt")


def _selftest():
    """Prove the invariant the hard way: rewrite the config with a DIFFERENT Mandarin voice and
    check that every derived value follows. Run: python scripts/voices.py --selftest"""
    import tempfile
    ok = True

    def check(what, got, want):
        nonlocal ok
        good = got == want
        ok = ok and good
        print(f"  {'PASS' if good else 'FAIL':4s} {what:22s} {got!r}"
              + ("" if good else f"   expected {want!r}"))

    live = voices()
    check("live voices", live, [live[0]] + live[1:])
    check("live --voices rows", voice_spec().split(","),
          [f"{l}_{v}" for l, v in all_pairs()])
    check("live zh = first zh row", zh_voice(), live[1])          # extra voices never move row 1
    check("live zh glob", bucket_glob("zh"), f"data/teacher/zh_{live[1]}/shard_*.pt")
    check("live refs covers primary only", len(teacher_refs().split(",")), 2)
    print(f"  live rows: {voice_spec()}")
    print(f"  live refs: {teacher_refs()}")

    # a second Mandarin voice must appear in --voices (so trainers see its row) while every
    # measurement-facing default (globs, teacher refs) keeps pointing at row 1.
    cfg2 = load()
    cfg2["voices"] = cfg2["voices"] + ["zf_023"]
    cfg2["languages"] = dict(cfg2["languages"] | {"zf_023": "zh"})
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(cfg2, f, ensure_ascii=False)
        tmp2 = f.name
    try:
        check("2-voice rows", voice_spec(tmp2).split(",")[-1], "zh_zf_023")
        check("2-voice zh still row1", zh_voice(tmp2), cfg2["voices"][1])
        check("2-voice zh glob", bucket_glob("zh", tmp2), f"data/teacher/zh_{cfg2['voices'][1]}/shard_*.pt")
        check("2-voice refs unchanged", teacher_refs(tmp2), teacher_refs())
    finally:
        os.unlink(tmp2)

    # a hypothetical future switch must move every derived value with it
    cfg = load()
    cfg["voices"] = ["af_heart", "zf_078"]
    cfg["languages"] = {"af_heart": "en-us", "zf_078": "zh"}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False)
        tmp = f.name
    try:
        check("switched zh voice", zh_voice(tmp), "zf_078")
        check("switched --voices", voice_spec(tmp), "en_af_heart,zh_zf_078")
        check("switched cs -> zh", voice_for_lang("cs", tmp), "zf_078")
        check("switched zh glob", bucket_glob("zh", tmp), "data/teacher/zh_zf_078/shard_*.pt")
        check("switched refs[zh]", teacher_refs(tmp).split(",")[1],
              "zh=hexgrad/Kokoro-82M-v1.1-zh:zf_078")
        check("switched en refs[en]", teacher_refs(tmp).split(",")[0],
              "en=hexgrad/Kokoro-82M:af_heart")
    finally:
        os.unlink(tmp)
    print("SELFTEST:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        raise SystemExit(_selftest())
    for k, v in (("voices", voices()), ("pairs", pairs()), ("--voices", voice_spec()),
                 ("refs", teacher_refs()), ("zh glob", bucket_glob("zh")),
                 ("en glob", bucket_glob("en")), ("cs glob", bucket_glob("cs"))):
        print(f"{k:10s} {v}")
