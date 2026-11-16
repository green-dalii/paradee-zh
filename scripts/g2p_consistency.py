#!/usr/bin/env python
"""G4 gate: "端侧 G2P 金句集逐句比对" -- deploy-time G2P vs corpus-time G2P, character for character.

Why this gate exists (plan risk "风9"): if the G2P that phonemizes text at deployment is not the G2P
that produced the distillation corpus, the student is fed inputs from a different distribution and
WER goes from ~2% to ~31%. It is not a "close enough" thing, so the gate demands 100% identity of the
phoneme strings -- not similarity, not equal length.

The two paths, and why they are believed to be the same:

  A (authoritative = what `scripts/gen_teacher_multi.py` `make_g2p()` builds; whatever lands in
    `data/teacher/*/shard_*.pt["ps"]` is exactly this):
      zh/cs -> KPipeline(lang_code='z', repo_id='hexgrad/Kokoro-82M-v1.1-zh', device='cpu',
                         en_callable=<quiet v1.1-zh pipeline's en G2P>).g2p
               (.g2p IS the misaki object: kpipeline sets self.g2p = misaki.zh.ZHG2P(version='1.1',
                en_callable=...); KPipeline.g2p(text) is therefore a bare misaki call, no chunking)
      en    -> KPipeline(lang_code='a', repo_id='hexgrad/Kokoro-82M', device='cpu').g2p
               (= misaki.en.G2P(trf=False, british=False, EspeakFallback(british=False), unk=''))
    `KPipeline(..., model=False)` is used instead of `model=True`: the KModel only synthesizes, the
    G2P object is constructed from lang_code/repo_id alone (see kokoro/pipeline.py __init__), and four
    teacher jobs already own the CPU (AGENTS.md §8: no concurrent heavy work).

  B (deploy) = `scripts/paradee_zh.ParadeeZhEn.phonemize(text, voice)` on a `phonemize_only()` instance
    (no ONNX session): zh/cs voice zf_001 -> misaki.zh.ZHG2P(version='1.1', en_callable=misaki en G2P);
    en voice af_heart -> misaki.en.G2P(trf=False, british=False, EspeakFallback, unk='').

Only the "整句一次 G2P" form is compared (no sentence splitting): splitting is gen_teacher_multi's own
`segments()` logic and a separate concern. For a sentence that gen_teacher had to split, the stored
`ps` belongs to the *segment*, so the shard cross-check compares against the stored row's `text`,
which for unsplit rows is the whole sentence.

usage (from the repo root; `export HF_HUB_OFFLINE=1`):
    python scripts/g2p_consistency.py                       # 100 sents/bucket, zh+en+cs + shard check
    python scripts/g2p_consistency.py --n 30 --buckets zh   # quick
    python scripts/g2p_consistency.py --shard-rows 0        # skip the torch shard cross-check
    python scripts/g2p_consistency.py --json-out .tmp/bench/g2p.json
Exit code: 0 = G4 G2P row PASSES, 1 = it does not (mismatch / OOV / shard disagrees).
"""
import argparse
import collections
import contextlib
import glob
import io
import json
import os
import random
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

# Must mirror scripts/gen_teacher_multi.py BUCKETS -- both derive the voice from data/config_zh.json
# through scripts/voices.py, so a voice switch cannot desynchronize this gate from the corpus.
try:
    import voices as voicecfg
except ImportError:  # pragma: no cover - when SYSPATH was edited before ROOT was known
    import sys as _sys
    _sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import voices as voicecfg
BUCKETS = {
    b: dict(repo=voicecfg.REPO_FOR_LANG[b], lang=lg, voice=voicecfg.voice_for_lang(b),
            sents=f"data/sents/{b}.json")
    for b, lg in (("zh", "z"), ("en", "a"), ("cs", "z"))
}
# gen_teacher_multi.make_g2p(): the en_callable for the zh path is the en G2P of a "quiet" pipeline
# built with THIS repo_id. (For lang_code='a' repo_id only affects the voice download, never the G2P,
# but keep it identical so the construction is provably the same.)
EN_CALL_REPO = "hexgrad/Kokoro-82M-v1.1-zh"
EN_CALL_LANG = "a"

# Golden sentences from AGENTS.md #4 / ROADMAP G4: in-sentence English is what breaks first.
GOLDEN = [
    "帮我 check 一下 latency，如果超过两百毫秒就先回滚。",
    "这个 PR 我下午再 review 一下，merge 之前记得把 debug 日志删掉。",
    "训练的时候 batch size 设成十六，跑完记得存 checkpoint。",
]
MAX_PHONEMES = 510          # deployment chunk limit (scripts/paradee_zh.py MAX_PHONEMES)
CORPUS_MAX = 250            # gen_teacher_multi --max-phon, the corpus-side segment cap


# ------------------------------------------------------------------------------- helpers
def pct(vals, q):
    s = sorted(vals)
    if not s:
        return 0
    return s[min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))]


def first_diff(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return min(len(a), len(b))


def window(s, i, w=24):
    lo, hi = max(0, i - w), min(len(s), i + w)
    return ("…" if lo else "") + s[lo:hi] + ("…" if hi < len(s) else "")


def load_sents(path):
    """Same tolerances as gen_teacher_multi.load_sents: [{'text':..}] / [str] / jsonl."""
    with open(path, encoding="utf-8") as f:
        txt = f.read()
    try:
        obj = json.loads(txt)
    except json.JSONDecodeError:
        obj = [json.loads(line) for line in txt.splitlines() if line.strip()]
    assert isinstance(obj, list), type(obj)
    return [str(it["text"] if isinstance(it, dict) else it).strip() for it in obj]


# --------------------------------------------------------------------------- path A (corpus)
class PathA:
    """Exactly gen_teacher_multi.make_g2p()'s G2P object, minus the KModel (G2P does not need it)."""

    def __init__(self):
        from kokoro import KPipeline            # imported here so --help stays fast

        self._KPipeline = KPipeline
        self._pipes = {}
        self._quiet_en = None

    def _en_call(self):
        # gen_teacher_multi.make_g2p: quiet = KPipeline(lang_code='a', repo_id=v1.1-zh, model=False);
        # en_call(t) = quiet.g2p(t)[0].  Kept as a closure over the pipeline, exactly like upstream.
        if self._quiet_en is None:
            self._quiet_en = self._KPipeline(lang_code=EN_CALL_LANG, repo_id=EN_CALL_REPO, model=False)
        quiet = self._quiet_en
        return lambda t: quiet.g2p(t)[0]

    def g2p(self, bucket):
        b = BUCKETS[bucket]
        key = (b["repo"], b["lang"])
        if key not in self._pipes:
            en_call = self._en_call() if b["lang"] == "z" else None
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                pipe = self._KPipeline(lang_code=b["lang"], repo_id=b["repo"], device="cpu",
                                       model=False, en_callable=en_call)
            self._pipes[key] = pipe
        import paradee_zh
        # Same reading layers as the deployment runtime, on the SAME flags, otherwise this gate
        # compares a patched path with an unpatched one and fails by construction.
        if b["lang"] == "z":
            import g2p_reading, g2p_b1
            if os.environ.get("PARADEE_ZH_READING_REV") == "1":
                g2p_reading.enable(self._pipes[key].g2p)
            if g2p_b1.enabled():
                g2p_b1.install(self._pipes[key].g2p)
        raw = self._pipes[key].g2p          # KPipeline.g2p == the misaki G2P callable itself
        # the deploy path runs normalize_text() before the G2P, so the training-time side must too,
        # otherwise this gate would compare raw-vs-normalised text on the currency/ISO fixtures.
        # Pass the bucket language: the rewrites emit Mandarin characters, so the en bucket must be
        # left alone (otherwise "$ 31 million" -> "31美元 million" on both sides and the gate passes
        # while the runtime audio is wrong).
        return lambda t: raw(paradee_zh.normalize_text(t, b["lang"]))


# -------------------------------------------------------------------------- path B (deploy)
def build_path_b(config):
    import paradee_zh                       # pure onnxruntime + misaki; we build it WITHOUT a session
    return paradee_zh.ParadeeZhEn.phonemize_only(config)


def inner_en_g2p(ec):
    """The English G2P hidden in a zh `en_callable` lambda (KPipeline.g2p, or a bare misaki G2P)."""
    for cell in getattr(ec, "__closure__", None) or ():
        obj = getattr(cell, "cell_contents", None)
        obj = getattr(obj, "g2p", obj)          # KPipeline itself, or a plain misaki G2P
        if type(obj).__name__.endswith("G2P"):
            return obj
    return None


def describe_g2p(g, depth=0):
    """Introspect a misaki G2P object so the report can show A and B are configured identically."""
    info = {"class": f"{type(g).__module__}.{type(g).__name__}"}
    for k in ("version", "unk", "trf", "british"):
        if hasattr(g, k):
            info[k] = getattr(g, k)
    fb = getattr(g, "fallback", None)
    info["fallback"] = None if fb is None else type(fb).__name__
    if hasattr(g, "en_callable"):            # zh path: the in-sentence English G2P (risk area)
        ec = g.en_callable
        if ec is None:
            info["en_callable"] = None
        else:
            inner = inner_en_g2p(ec)
            info["en_callable"] = describe_g2p(inner) if (inner is not None and depth == 0) else "callable"
    return info


# ------------------------------------------------------------------------------ compare
RULES = [   # candidate explanations for a systematic difference; reported only when A != B
    ("strip stress ˈˌ", lambda s: s.replace("ˈ", "").replace("ˌ", "")),
    ("strip stress + whitespace", lambda s: s.replace("ˈ", "").replace("ˌ", "").replace(" ", "")),
    ("'/' -> ' '", lambda s: s.replace("/", " ")),
    ("'/' -> ' ' then strip spaces", lambda s: s.replace("/", " ").replace(" ", "")),
    ("ɾ -> T", lambda s: s.replace("ɾ", "T")),
    ("collapse whitespace", lambda s: re.sub(r"\s+", " ", s).strip()),
    ("lower()", lambda s: s.lower()),
]


# Probes for --reading-rev: the first two are single-character 为 copulas (must CHANGE to wei2), the
# last is a wèi phrase (因为/为了 must NOT change).  Five lines of evidence that the layer is on.
READING_PROBES_FIX = ["面积约为1.54平方公里。", "这个方案为最佳选择。"]
READING_PROBES_KEEP = ["因为这个原因，他为了家庭而留下。"]


def compare_bucket(bucket, texts, g2p_a, rt, vocab, max_print, dump_lengths):
    b = BUCKETS[bucket]
    voice = b["voice"]
    res = dict(bucket=bucket, voice=voice, lang=b["lang"], repo=b["repo"], n=len(texts),
               identical=0, mismatches=[], oov_a=collections.Counter(), oov_b=collections.Counter(),
               oov_sents_a=0, oov_sents_b=0, empty=0, lens_a=[], lens_b=[], raises=[], same_class=None,
               diffs_chars_a=collections.Counter(),
               diffs_chars_b=collections.Counter(), sep_space=0, sep_slash=0, rule_hits=collections.Counter())
    for text in texts:
        if not text.strip():
            res["empty"] += 1
            continue
        # ---- A: corpus-time, whole sentence, one G2P call (no segment()/chunking involved)
        ps_a = g2p_a(text)[0]
        # ---- B: deploy-time; phonemize() also runs the OOV assertion, so catch it instead of dying
        try:
            ps_b, _ = rt.phonemize(text, voice)   # raises OOVError if path B produces an OOV symbol
        except AssertionError as e:               # paradee_zh.OOVError (an AssertionError)
            res["raises"].append((text, str(e)[:300]))
            ps_b = ""
        res["lens_a"].append(len(ps_a))
        res["lens_b"].append(len(ps_b))
        bad_a = [c for c in ps_a if c not in vocab]
        bad_b = [c for c in ps_b if c not in vocab]
        if bad_a:
            res["oov_a"].update(bad_a)
            res["oov_sents_a"] += 1
        if bad_b:
            res["oov_b"].update(bad_b)
            res["oov_sents_b"] += 1
        if not ps_a or not ps_b:
            res["empty"] += 1
        if ps_a == ps_b:
            res["identical"] += 1
            continue
        i = first_diff(ps_a, ps_b)
        ca, cb = collections.Counter(ps_a), collections.Counter(ps_b)
        ca.subtract(cb)
        cb.subtract(collections.Counter(ps_a))
        res["diffs_chars_a"].update({k: v for k, v in ca.items() if v > 0})
        res["diffs_chars_b"].update({k: v for k, v in cb.items() if v > 0})
        if ps_a.count(" ") != ps_b.count(" "):
            res["sep_space"] += 1
        if ps_a.count("/") != ps_b.count("/"):
            res["sep_slash"] += 1
        for name, fn in RULES:
            if fn(ps_a) == fn(ps_b):
                res["rule_hits"][name] += 1
        res["mismatches"].append(dict(text=text, ps_a=ps_a, ps_b=ps_b, pos=i, len_a=len(ps_a),
                                      len_b=len(ps_b)))
    # -------------------------------------------------------------------- report
    n = res["n"]
    ok = res["identical"] == n and not res["oov_a"] and not res["oov_b"] and not res["raises"]
    print(f"\n=== bucket {bucket}  voice={voice}  lang={b['lang']}  repo={b['repo']} ===")
    print(f"  A: {json.dumps(describe_g2p(g2p_a), ensure_ascii=False)}")
    print(f"  B: {json.dumps(describe_g2p(rt.g2p(voice)), ensure_ascii=False)}")
    res["same_class"] = type(g2p_a) is type(rt.g2p(voice))
    print(f"  same G2P class: {res['same_class']} "
          f"({type(g2p_a).__name__} vs {type(rt.g2p(voice)).__name__})")
    print(f"  identical : {res['identical']}/{n} ({100.0 * res['identical'] / max(n, 1):.2f}%)"
          f"   {'PASS' if res['identical'] == n else 'FAIL'}")
    print(f"  OOV       : A={sum(res['oov_a'].values())} symbol(s) in {res['oov_sents_a']} sent"
          f"   B={sum(res['oov_b'].values())} symbol(s) in {res['oov_sents_b']} sent"
          f"   (vocab={len(vocab)})   {'PASS' if not res['oov_a'] and not res['oov_b'] else 'FAIL'}")
    if res["raises"]:
        print(f"  B raised  : {len(res['raises'])} sentence(s) -> {res['raises'][:3]}")
    if res["oov_a"]:
        print(f"    OOV(A) {dict(res['oov_a'])}")
    if res["oov_b"]:
        print(f"    OOV(B) {dict(res['oov_b'])}")
    if res["empty"]:
        print(f"  empty ps  : {res['empty']} sentence(s) with an empty phoneme string")
    la = res["lens_a"]
    if la:
        print(f"  len(ps)   : min={min(la)} p50={pct(la, .50)} p90={pct(la, .90)} p99={pct(la, .99)}"
              f" max={max(la)} mean={sum(la) / len(la):.1f}")
        print(f"              >83={sum(x > 83 for x in la)}  >{CORPUS_MAX}(corpus seg cap)="
              f"{sum(x > CORPUS_MAX for x in la)}  >{MAX_PHONEMES}(deploy chunk)={sum(x > MAX_PHONEMES for x in la)}"
              f"  |  len(B) identical to len(A): {res['lens_a'] == res['lens_b']}")
        bins = [(0, 50), (50, 100), (100, 150), (150, 200), (200, 250), (250, 400), (400, MAX_PHONEMES),
                (MAX_PHONEMES, 10 ** 9)]
        hist = " ".join(f"[{lo}-{'inf' if hi >= 10 ** 9 else hi}):{sum(lo <= x < hi for x in la)}"
                        for lo, hi in bins)
        print(f"              histogram {hist}")
        for k in sorted(range(min(len(la), len(texts))), key=lambda k: -la[k])[:3]:
            print(f"              longest: len={la[k]} text={texts[k][:60]!r}")
        if dump_lengths:
            print(f"              lengths: {la}")
    if res["mismatches"]:
        print(f"  MISMATCH  : {len(res['mismatches'])} sentence(s); first {min(max_print, len(res['mismatches']))}:")
        for m in res["mismatches"][:max_print]:
            print(f"    text    : {m['text']}")
            print(f"    ps A    : {m['ps_a']}")
            print(f"    ps B    : {m['ps_b']}")
            print(f"    first diff at {m['pos']} (len A={m['len_a']} B={m['len_b']})")
            print(f"    A around: {window(m['ps_a'], m['pos'])}")
            print(f"    B around: {window(m['ps_b'], m['pos'])}")
            print(f"    extra in A: {dict(collections.Counter(m['ps_a']) - collections.Counter(m['ps_b']))}")
            print(f"    extra in B: {dict(collections.Counter(m['ps_b']) - collections.Counter(m['ps_a']))}")
        print(f"  diff chars: only in A {dict(res['diffs_chars_a'].most_common(15))}")
        print(f"              only in B {dict(res['diffs_chars_b'].most_common(15))}")
        print(f"  separators: space count differs in {res['sep_space']} sents, "
              f"'/' count differs in {res['sep_slash']} sents")
        if res["rule_hits"]:
            print(f"  normalization rules that make A==B: {dict(res['rule_hits'])}")
        else:
            print("  no single normalization rule explains the differences -> not a trivial formatting gap")
    else:
        print("  diff      : none -- A and B agree on every character (no accent/space/'/' pattern to explain)")
    res["pass"] = bool(ok)
    res["lens_a"] = la
    return res


# ------------------------------------------------------------------- shard cross-check (evidence)
def shard_candidates(bucket):
    voice = BUCKETS[bucket]["voice"]
    pats = [os.path.join(ROOT, "data/teacher_raw", f"{bucket}_{voice}__p*", "shard_*.pt"),
            os.path.join(ROOT, "data/teacher", f"{bucket}_{voice}", "shard_*.pt")]
    out = []
    for p in pats:
        out.extend(sorted(glob.glob(p)))
    return out


def load_rows(path):
    import torch
    try:                                      # mmap keeps RSS ~200 MB instead of ~1 GB for these shards
        return torch.load(path, map_location="cpu", weights_only=False, mmap=True), True
    except (TypeError, RuntimeError):
        return torch.load(path, map_location="cpu", weights_only=False), False


def shard_check(bucket, g2p_a, rt, vocab, n_rows, max_print):
    """Which form actually landed on disk: stored ps vs A(row text) vs B(row text)."""
    cands = shard_candidates(bucket)
    b = BUCKETS[bucket]
    if not cands:
        print(f"\n  shard cross-check [{bucket}]: no shard on disk (looked in data/teacher_raw/ and "
              f"data/teacher/) -> skipped")
        return dict(present=False)
    path = cands[0]
    t0 = time.time()
    rows, mmapped = load_rows(path)
    n = min(n_rows, len(rows))
    st = dict(present=True, path=os.path.relpath(path, ROOT), n=n, a_hit=0, b_hit=0, bad=[],
              symbols=collections.Counter())
    print(f"\n  shard cross-check [{bucket}]: {st['path']} ({len(rows)} rows, "
          f"{'mmap' if mmapped else 'loaded'}, {time.time() - t0:.1f}s), first {n} rows")
    for r in rows[:n]:
        text, ps_store = r["text"], r["ps"]
        ps_a = g2p_a(text)[0]
        ps_b = rt.phonemize(text, b["voice"])[0]
        if ps_store == ps_a:
            st["a_hit"] += 1
        if ps_store == ps_b:
            st["b_hit"] += 1
        for sym in ("ˈ", "ˌ", "ɾ", "/", " "):      # the symbols the deploy/corpus form could disagree on
            if sym in ps_store:
                st["symbols"][sym] += 1
        if ps_store != ps_a or ps_store != ps_b:
            st["bad"].append(dict(text=text, store=ps_store, a=ps_a, b=ps_b))
        oov = [c for c in ps_store if c not in vocab]
        if oov:
            st.setdefault("oov", []).append((text, oov))
    print(f"    stored ps == A(row text): {st['a_hit']}/{n}   stored ps == B(row text): {st['b_hit']}/{n}"
          f"   -> the on-disk form is {'A' if st['a_hit'] == n else ('B' if st['b_hit'] == n else 'neither, see below')}")
    if n:
        syms = st["symbols"]
        print("    stored form symbols: " + "  ".join(f"{s!r} in {syms.get(s, 0)}/{n}" for s in ("ˈ", "ˌ", "ɾ", "/", " "))
              + f"   (e.g. {rows[0]['ps'][:110]!r})")
    for bad in st["bad"][:max_print]:
        print(f"    MISMATCH text={bad['text'][:70]!r}")
        print(f"      store: {bad['store']}")
        print(f"      A    : {bad['a']}")
        print(f"      B    : {bad['b']}")
    if st["bad"]:
        print(f"    {len(st['bad'])} row(s) disagree")
    if st.get("oov"):
        print(f"    OOV in stored ps: {st['oov'][:5]} ({len(st['oov'])} rows)")
    del rows
    return st


# ------------------------------------------------------------------------------------ main
def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=100, help="sentences per bucket (default 100)")
    ap.add_argument("--buckets", default="zh,en,cs", help="comma list (default zh,en,cs)")
    ap.add_argument("--config", default="data/config_zh.json", help="vocab source (deploy config)")
    ap.add_argument("--seed", type=int, default=20240513, help="sampling seed (deterministic)")
    ap.add_argument("--max-print", type=int, default=10, help="max mismatches printed per bucket")
    ap.add_argument("--shard-rows", type=int, default=20, help="rows for the on-disk cross-check (0=off)")
    ap.add_argument("--extreme", type=int, default=10,
                    help="also compare the N longest sentences per bucket by char count (0=off); this is "
                         "the tail that reaches the 250-phoneme corpus split and the 510-phoneme deploy chunk")
    ap.add_argument("--no-golden", action="store_true", help="do not force the 3 golden sentences in")
    ap.add_argument("--dump-lengths", action="store_true", help="print every len(ps) of bucket zh")
    ap.add_argument("--json-out", default=None, help="write the machine-readable report here")
    ap.add_argument("--reading-rev", action="store_true",
                    help="apply the opt-in reading revision (scripts/g2p_reading.py) to BOTH paths before "
                         "comparing. The corpus was synthesized WITHOUT it, so this gate then proves "
                         "'deploy == train, both revised' instead of 'deploy == corpus'; the deliberate "
                         "divergence is printed and counted (see reference/research/reading-rev-ab.md)")
    return ap.parse_args(argv)


def main(argv=None):
    A = parse_args(argv)
    t_start = time.time()
    assert A.n > 0
    buckets = [x.strip() for x in A.buckets.split(",") if x.strip()]
    for x in buckets:
        assert x in BUCKETS, f"unknown bucket {x!r}; choose from {list(BUCKETS)}"
    cfg_path = A.config if os.path.isabs(A.config) else os.path.join(ROOT, A.config)
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    vocab = cfg["vocab"]
    assert cfg["n_token"] == 178 and len(vocab) == 171, (cfg["n_token"], len(vocab))   # AGENTS.md #1
    print(f"config={os.path.relpath(cfg_path, ROOT)} n_token={cfg['n_token']} vocab={len(vocab)}")

    path_a = PathA()
    rt = build_path_b(cfg_path)

    report = dict(buckets={}, golden=None, shard={})
    if A.reading_rev:
        import g2p_reading
        before = {t: rt.phonemize(t, "zh")[0] for t in READING_PROBES_FIX + READING_PROBES_KEEP}
        g2p_reading.apply(True, force=True)
        after = {t: rt.phonemize(t, "zh")[0] for t in READING_PROBES_FIX + READING_PROBES_KEEP}
        fixed = [t for t in READING_PROBES_FIX if before[t] != after[t] and "为2" in after[t]]
        kept = [t for t in READING_PROBES_KEEP if before[t] == after[t]]
        print("[reading-rev] ON: 为 single-character default -> wei2; 因为/为了 keep wei4")
        for t in READING_PROBES_FIX + READING_PROBES_KEEP:
            flag = "CHANGED" if before[t] != after[t] else "same"
            print(f"[reading-rev]   {flag:7s} {t}")
        assert len(fixed) == len(READING_PROBES_FIX), f"revision did not fix the copula probes: {fixed}"
        assert len(kept) == len(READING_PROBES_KEEP), "revision broke a wei4 phrase"
        print("[reading-rev] WARNING: the distillation corpus was synthesized WITHOUT this revision; "
              "this gate now proves deploy == train *both revised*. The divergence is justified only by "
              "reference/research/reading-rev-ab.md.")
        report["reading_rev"] = dict(fixed=len(fixed), kept=len(kept),
                                     probes={t: dict(before=before[t], after=after[t])
                                             for t in before})
    all_pass = True

    # ---- golden sentences first: they are the G4 金句集 proper, and they must pass even if sampling misses them.
    if not A.no_golden:
        print(f"\n=== 金句回归 (forced, zh construction: lang=z voice={voicecfg.voice_for_lang('zh')}; "
              f"cs uses the same object) ===")
        g2p_a = path_a.g2p("zh")
        gold = []
        for text in GOLDEN:
            ps_a = g2p_a(text)[0]
            try:
                # logical tag: the package resolves it to its own Mandarin voice, so this gate keeps
                # working after a teacher-voice swap instead of asking for a voice it no longer has
                ps_b = rt.phonemize(text, "zh")[0]
            except (AssertionError, ValueError) as e:   # OOVError / unknown voice -> a real G4 failure
                ps_b = f"<error: {e}>"
            ok = ps_a == ps_b
            oov = [c for c in ps_a if c not in vocab] + [c for c in ps_b if c not in vocab]
            gold.append(dict(text=text, a=ps_a, b=ps_b, identical=ok, len=len(ps_a), oov=oov))
            print(f"\n  text  : {text}")
            print(f"  A     : {ps_a}")
            print(f"  B     : {ps_b}")
            print(f"  len   : A={len(ps_a)} B={len(ps_b)}   identical={ok}   OOV={oov or 'none'}")
        report["golden"] = gold
        all_pass &= all(g["identical"] and not g["oov"] for g in gold)

    # ---- per-bucket sampling
    for bucket in buckets:
        b = BUCKETS[bucket]
        sents_path = os.path.join(ROOT, b["sents"])
        sents = [s for s in load_sents(sents_path) if s.strip()]
        rng = random.Random(A.seed)
        n = min(A.n, len(sents))
        idx = sorted(rng.sample(range(len(sents)), n))
        texts = [sents[i] for i in idx]
        if A.extreme:                                # tail: the longest sentences in the bucket
            longest = sorted(range(len(sents)), key=lambda i: -len(sents[i]))[:A.extreme]
            texts += [sents[i] for i in longest if sents[i] not in set(texts)]
        if bucket == "zh" and not A.no_golden:       # the 金句 must be inside the compared set too
            texts = [t for t in texts if t not in GOLDEN] + list(GOLDEN)
        print(f"\n[bucket {bucket}] {b['sents']}: {len(sents)} sents, sampled {len(texts)} "
              f"(seed={A.seed}, idx={idx[:3]}…{idx[-1] if idx else '-'})")
        res = compare_bucket(bucket, texts, path_a.g2p(bucket), rt, vocab, A.max_print,
                             dump_lengths=A.dump_lengths and bucket == "zh")
        report["buckets"][bucket] = res
        all_pass &= res["pass"]

    # ---- what actually landed on disk (answers "which side is the corpus form?")
    if A.shard_rows > 0:
        for bucket in buckets:
            st = shard_check(bucket, path_a.g2p(bucket), rt, vocab, A.shard_rows, A.max_print)
            report["shard"][bucket] = st
            if st.get("present"):
                all_pass &= (st["a_hit"] == st["n"] and not st.get("bad") and not st.get("oov"))
            else:
                # a missing corpus directory used to leave all_pass untouched (a silent PASS). The
                # cross-check is the only on-disk evidence that the stored phonemes are the corpus
                # form, so its absence must fail the gate rather than vanish.
                print(f"  shard cross-check [{bucket}]: FAIL -- no shard on disk (--shard-rows "
                      f"{A.shard_rows} was requested); cannot prove stored ps == A == B")
                all_pass = False
    else:
        print("\n  shard cross-check: disabled (--shard-rows 0)")

    # ---- verdict
    print("\n" + "=" * 100)
    print("G4 · 端侧 G2P 金句集逐句比对")
    for bucket, r in report["buckets"].items():
        print(f"  {bucket}: identical {r['identical']}/{r['n']}  OOV(A)={sum(r['oov_a'].values())} "
              f"OOV(B)={sum(r['oov_b'].values())}  len(ps) max={max(r['lens_a']) if r['lens_a'] else 0}  "
              f"-> {'PASS' if r['pass'] else 'FAIL'}")
    if report["golden"]:
        print(f"  金句: {sum(g['identical'] for g in report['golden'])}/{len(report['golden'])} identical")
    for bucket, st in report["shard"].items():
        if st.get("present"):
            print(f"  shard({bucket}): stored ps == A {st['a_hit']}/{st['n']}  == B {st['b_hit']}/{st['n']}")
    print(f"  结论: {'PASS' if all_pass else 'FAIL'}   ({time.time() - t_start:.1f}s)")
    print("=" * 100, flush=True)

    if A.json_out:
        out = A.json_out if os.path.isabs(A.json_out) else os.path.join(ROOT, A.json_out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        slim = dict(pass_=all_pass, n=A.n, seed=A.seed, golden=report["golden"], shard=report["shard"],
                    buckets={k: {kk: vv for kk, vv in v.items()
                                 if kk not in ("lens_a", "lens_b", "mismatches", "diffs_chars_a",
                                               "diffs_chars_b", "rule_hits")}
                             for k, v in report["buckets"].items()},
                    mismatches={k: v["mismatches"] for k, v in report["buckets"].items() if v["mismatches"]})
        json.dump(slim, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"report -> {os.path.relpath(out, ROOT)}")
    return 0 if all_pass else 1


if __name__ == "__main__":
    # Hard exit on purpose: with onnxruntime AND espeak-ng loaded in one process, this macOS/torch
    # stack has been seen to abort in static destructors AFTER all work and all output are done
    # ("libc++abi: terminating ... recursive_mutex lock failed: Invalid argument", exit 134). A gate
    # whose exit code can turn 0 into 134 is useless, so flush explicitly and skip the teardown.
    _code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(_code)
