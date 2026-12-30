#!/usr/bin/env python
"""M1.1 corpus builder: data/sents/{zh,en,cs}.json  (12k / 8k / 4k sentences).

Every file is a JSON list of {"text": str, "src": str}.  Only the sentence text is stored;
phonemisation happens later in scripts/gen_teacher_multi.py (teacher generation).

Sources
  zh  230,791 wiki articles  .tmp/test_zh.parquet  (wikimedia/wikipedia 20231101.zh, train-00002)
      -> strip wiki markup, OpenCC t2s, split on 。！？…； (no split inside Chinese quotes),
         6-45 hanzi, drop latin/table leftovers, exact + 3-gram MinHash dedupe (Jaccard 0.6),
         force-include coverage samples for polyphones / numbers / erhua, G2P OOV gate.
  en  vendor/paradee/training/data/wikitext_sents.json (12,000 teacher sentences)
      -> drop fragments, 5-40 words, dedupe, G2P OOV gate against the *student* vocab.
  cs  4,000 self-made intra-sentence code-switch sentences (no public corpus exists):
      2,400 from 800 hand-written templates (each used exactly 3x) +
      1,600 programmatic compositions from per-domain pools.
      hard gates: 6-45 hanzi | latin char ratio 5%-35% | english word at sent-start /
      mid / -end all covered | 3-gram dedupe | G2P OOV == 0.

Why the OOV gate here: the student vocab is Kokoro-82M-v1.1-zh (171 symbols, AGENTS.md #1/#2).
Any symbol outside it is silently dropped by gen_teacher_multi (a word disappears from the
audio with no warning), so the corpus itself is screened against data/config_zh.json["vocab"].

Run (from the repo root, always the training venv):
  export HF_HUB_OFFLINE=1
  vendor/paradee/training/.venv/bin/python scripts/prepare_corpus.py --all
  ... --zh / --en / --cs to rebuild a single bucket, --max-rowgroups N for a fast smoke test.
"""
import argparse
import collections
import json
import os
import random
import re
import sys
import time
import zlib

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZH_PARQUET = os.path.join(ROOT, ".tmp", "test_zh.parquet")
EN_SRC = os.path.join(ROOT, "vendor", "paradee", "training", "data", "wikitext_sents.json")
CONFIG_ZH = os.path.join(ROOT, "data", "config_zh.json")
OUT_DIR = os.path.join(ROOT, "data", "sents")

SEED = 20231101


# --------------------------------------------------------------------------------------
# 3-gram MinHash dedupe (Jaccard threshold, LSH banding, exact-Jaccard confirmation)
# --------------------------------------------------------------------------------------
_PRIME = (1 << 31) - 1
_K = 32          # minhash permutations
_ROWS = 4        # rows per band
_BANDS = _K // _ROWS


class MinHashDeduper:
    def __init__(self, thresh=0.6, n=3, seed=1234):
        self.thresh, self.n = thresh, n
        rs = np.random.RandomState(seed)
        self.A = rs.randint(1, 1 << 20, size=_K, dtype=np.int64)
        self.B = rs.randint(0, 1 << 20, size=_K, dtype=np.int64)
        self.buckets = [dict() for _ in range(_BANDS)]
        self.kept = []                      # list[frozenset[gram]]
        self.compared = 0
        self.dup = 0

    @staticmethod
    def norm(text):
        """Case/space-insensitive shingle base (kanji, latin and punctuation all kept)."""
        return re.sub(r"\s+", "", text.lower())

    def grams(self, text):
        t = self.norm(text)
        n = self.n
        if len(t) < n:
            return frozenset((t,))
        return frozenset(t[i:i + n] for i in range(len(t) - n + 1))

    def _signature(self, gs):
        h = np.fromiter((zlib.crc32(g.encode("utf8")) for g in gs),
                        dtype=np.int64, count=len(gs))
        sig = ((h[None, :] * self.A[:, None] + self.B[:, None]) % _PRIME).min(axis=1)
        return sig

    def add(self, text):
        """True = keep (novel), False = near-duplicate of an already kept line."""
        gs = self.grams(text)
        if not gs:
            return False
        sig = self._signature(gs)
        cands = set()
        for b in range(_BANDS):
            key = (b, sig[b * _ROWS:(b + 1) * _ROWS].tobytes())
            cands.update(self.buckets[b].get(key, ()))
        self.compared += len(cands)
        for j in cands:
            other = self.kept[j]
            inter = len(gs & other)
            if inter and inter / (len(gs) + len(other) - inter) >= self.thresh:
                self.dup += 1
                return False
        idx = len(self.kept)
        self.kept.append(gs)
        for b in range(_BANDS):
            key = (b, sig[b * _ROWS:(b + 1) * _ROWS].tobytes())
            self.buckets[b].setdefault(key, []).append(idx)
        return True


def dedupe_exact(items, key=lambda x: x):
    seen, out = set(), []
    for it in items:
        k = key(it)
        if k in seen:
            continue
        seen.add(k)
        out.append(it)
    return out


def _grams3(text):
    t = re.sub(r"\s+", "", text.lower())
    if len(t) < 3:
        return frozenset((t,))
    return frozenset(t[i:i + 3] for i in range(len(t) - 2))


def exact_near_dup_filter(rows, thresh=0.6, key=lambda r: r["text"], df_cap=200, probes=8):
    """Exact-Jaccard confirmation pass: MinHash/LSH can miss ~2% of pairs at J=0.6, this
    inverted-index pass (rarest grams as probes) removes what the LSH banding missed."""
    gs = [_grams3(key(r)) for r in rows]
    df = collections.Counter()
    for g in gs:
        df.update(g)
    index = collections.defaultdict(list)
    for i, g in enumerate(gs):
        hits = sorted((x for x in g if df[x] <= df_cap), key=lambda x: df[x])[:probes]
        for x in hits:
            index[x].append(i)
    dropped = set()
    kept = []
    for i, g in enumerate(gs):
        hits = sorted((x for x in g if df[x] <= df_cap), key=lambda x: df[x])[:probes]
        cands = set()
        for x in hits:
            cands.update(index[x])
        dup = False
        for j in cands:
            if j >= i or j in dropped:
                continue
            other = gs[j]
            inter = len(g & other)
            if inter and inter / (len(g) + len(other) - inter) >= thresh:
                dup = True
                break
        if dup:
            dropped.add(i)
        else:
            kept.append(i)
    return [rows[i] for i in kept], len(dropped)


def fill_after_exact(rows, extras, thresh, n, rounds=8, key=lambda r: r["text"]):
    """Remove residuals and refill from the spare pool until no residual pair remains."""
    dropped_total = 0
    for _ in range(rounds):
        kept, dropped = exact_near_dup_filter(rows, thresh, key=key)
        if dropped == 0:
            return rows, extras, dropped_total
        dropped_total += dropped
        take = extras[:dropped]
        extras = extras[dropped:]
        if len(take) < dropped:
            raise SystemExit(f"not enough spare rows for exact dedupe refill ({len(take)}/{dropped})")
        rows = kept + take
    return rows, extras, dropped_total


def dedupe_minhash(items, thresh=0.6, key=lambda x: x):
    d = MinHashDeduper(thresh=thresh)
    out = []
    for it in items:
        if d.add(key(it)):
            out.append(it)
    return out, d


def pct(values, q):
    if not values:
        return 0
    v = sorted(values)
    return v[min(len(v) - 1, int(len(v) * q))]


def quantiles_line(values, fmt="{}"):
    vals = sorted(values)
    if not vals:
        return "(empty)"
    return " ".join(f"p{q}={vals[min(len(vals)-1, int(len(vals)*q))]}" for q in
                    (0, .05, .25, .5, .75, .95, .99)) + f" max={vals[-1]}"


# --------------------------------------------------------------------------------------
# Chinese (zh)
# --------------------------------------------------------------------------------------
OPEN_Q = "“「『（(《‘"
CLOSE_Q = "”」』）)》’"
END_P = "。！？…；!?;"
HANZI_RE = re.compile(r"[\u4e00-\u9fff\uf900-\ufaff]")
# leftover latin / markup / url: a zh bucket sentence must be pure Chinese+digits+punct
BAD_ASCII_RE = re.compile(r"[A-Za-z|{}\[\]<>*#_@\\^~`$%&=]")
# bot-generated wiki stubs (French communes, species lists, ...) - thousands of near-identical
# frames with a swapped proper noun; they teach the model nothing but noise
BAD_WIKI_RE = re.compile(
    r"(人口数量|人口密度|邮政编码|电话区号|行政区划代码|车牌号|下辖|所辖|接壤的市镇|省级选区"
    r"|（法语：|（英語：|（英语：|学名：|拉丁学名|参考文献|外部链接|参见：|主条目"
    r"|市镇|位于该省|隶属|（，|，）|葡萄牙语|西班牙语|意大利语|俄语：|日语：|韩语：|德语：)")
EMPTY_BR = [(r"\(\s*\)", ""), (r"（\s*）", ""), (r"\[\s*\]", ""), (r"【\s*】", ""),
            (r"“\s*”", ""), (r"「\s*」", ""), (r"《\s*》", ""), (r"〈\s*〉", ""),
            (r"〔\s*〕", ""), (r"『\s*』", ""), (r"＜\s*＞", "")]
# characters outside CJK+digits+this punctuation set phonemise to ❓ in the zh frontend
KEEP_CHARS_RE = re.compile(r"[^\u4e00-\u9fff\uf900-\ufaff0-9。，、；：？！“”‘’（）《》〈〉【】…—·.,!?;:/%％]")
# clause that lost its content ("…包括：。" / "…，。")
EMPTY_CLAUSE_RE = re.compile(r"[：:,，、；;][。！？]")

_CC = None


def t2s(text):
    """OpenCC traditional -> simplified (whole sentence, as the task requires)."""
    global _CC
    if _CC is None:
        from opencc import OpenCC
        _CC = OpenCC("t2s")
    return _CC.convert(text)


def clean_wiki(text):
    t = text.replace("\ufeff", "").replace("\u200b", "")
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = re.sub(r"<ref[^>]*/>", "", t)
    t = re.sub(r"<ref[^>]*>.*?</ref>", "", t, flags=re.S)
    # -{zh-cn:X;zh-hk:Y}-  -> X  (wikivariant selector, keep one variant)
    t = re.sub(r"-\{(.*?)\}-", lambda m: m.group(1).split(";")[0].split(":")[-1], t, flags=re.S)
    for _ in range(4):                                   # nested {{templates}} / {|tables|}
        t = re.sub(r"\{\{[^{}]*\}\}", "", t)
        t = re.sub(r"\{\|.*?\|\}", "", t, flags=re.S)
    t = re.sub(r"\[\[(?:[^\[\]|]*\|)?([^\[\]]*)\]\]", r"\1", t)   # [[a|b]] -> b
    t = re.sub(r"\[(?:https?|ftp)[^\]]*\]", "", t)                # [http://.. label]
    t = re.sub(r"<[^>]{0,200}>", "", t)
    t = t.replace("'''", "").replace("''", "")
    t = re.sub(r"__[A-Z]+__", "", t)
    t = re.sub(r"&[a-z]+;", "", t)
    lines = []
    for ln in t.split("\n"):
        s = ln.strip()
        if not s:
            continue
        if s.startswith(("#", "|", "!", "{", "}", "=", "*", ";", ":")):
            continue
        if re.fullmatch(r"=+[^=]*=+", s):
            continue
        lines.append(s)
    return "\n".join(lines)


def split_sents(par):
    """Cut on 。！？…； at quote-depth 0; keep closing quotes with their sentence."""
    out, buf, depth, i = [], [], 0, 0
    while i < len(par):
        ch = par[i]
        buf.append(ch)
        if ch in OPEN_Q:
            depth += 1
        elif ch in CLOSE_Q:
            depth = max(0, depth - 1)
        elif ch in END_P and depth == 0:
            while i + 1 < len(par) and par[i + 1] in CLOSE_Q + "…”":
                i += 1
                buf.append(par[i])
            out.append("".join(buf))
            buf = []
        i += 1
    tail = "".join(buf).strip()
    if tail:
        out.append(tail)
    return out


def finalize_zh(s):
    s = t2s(s)
    s = re.sub(r"\s+", "", s)          # Chinese needs no whitespace at all
    # ASCII/fullwidth hyphens are ❓ in the zh frontend -> 、 ("A-B" names read as a list)
    s = re.sub(r"[\-－‐‑]+", "、", s)
    # symbols the zh frontend cannot phonemise: drop them (they carry no speech)
    s = re.sub(r"[&+≤≥<>×÷※☆★•·]", "", s)
    s = re.sub(r"[（(][，、,]*[）)]", "", s)
    s = (s.replace("『", "“").replace("』", "”")
           .replace("‘", "“").replace("’", "”")
           .replace("〈", "“").replace("〉", "”"))
    s = re.sub(r"\.{2,}", "", s)          # "10元..类推" -> the frontend emits ❓ for ".."
    s = s.replace("％", "%")             # cn2an understands "%", not "％"
    for pat, rep in EMPTY_BR:
        s = re.sub(pat, rep, s)
    return s.strip()


def keep_zh(s):
    if BAD_ASCII_RE.search(s) or BAD_WIKI_RE.search(s):
        return False
    if KEEP_CHARS_RE.search(s):
        return False
    # ASCII "/" reaches the zh frontend as ❓ unless cn2an turns it into a fraction, which is
    # unreliable for "2010/11年度"-style tokens -> drop any sentence that kept one
    if "/" in s:
        return False
    if EMPTY_CLAUSE_RE.search(s):
        return False
    if not re.search(r"[。！？…；!?;][”」』）)】》]?$", s):
        return False
    n = len(HANZI_RE.findall(s))
    if not (6 <= n <= 45):
        return False
    if n / max(1, len(s)) < 0.55:      # "2012年11月7日－" style symbol soup
        return False
    if re.search(r"[的了个和与及或为将于在把被]。[。！？]$", s):
        return False
    return True


ZH_COVER = {
    "poly_行": r"行",
    "poly_重": r"重",
    "poly_了": r"了",
    "poly_的": r"的",
    "poly_和": r"和",
    "num_date": r"(\d|百分之|第[一二三四五六七八九十]+|年|月|日)",
    "erhua": r"(会儿|玩儿|点儿|哪儿|这儿|那儿|事儿|味儿|劲儿|空儿|一块儿|有点儿|差点儿|门儿|头儿|份儿|伴儿|压根儿|心儿|个儿)",
}


def scan_zh_articles(max_rowgroups=None):
    """Yield (article_id, [clean sentence, ...]) for every wiki article."""
    import pyarrow.parquet as pq
    pf = pq.ParquetFile(ZH_PARQUET)
    n_rg = pf.num_row_groups if max_rowgroups is None else min(max_rowgroups, pf.num_row_groups)
    for rg in range(n_rg):
        d = pf.read_row_group(rg, columns=["id", "text"]).to_pydict()
        for aid, txt in zip(d["id"], d["text"]):
            sents = []
            for par in clean_wiki(txt).split("\n"):
                for raw in split_sents(par):
                    s = finalize_zh(raw)
                    if keep_zh(s):
                        sents.append(s)
            yield aid, sents


def build_zh(n=12000, seed=SEED, max_rowgroups=None, log=print):
    rng = random.Random(seed)
    t0 = time.time()
    stats = collections.Counter()
    articles = []               # [list[sentence]]
    for aid, sents in scan_zh_articles(max_rowgroups):
        stats["articles"] += 1
        if sents:
            articles.append(sents)
            stats["kept_raw"] += len(sents)
    log(f"[zh] scanned {stats['articles']} articles, {stats['kept_raw']} sentences pass filters "
        f"({time.time()-t0:.0f}s)")

    # 1) exact dedupe, but keep a per-article cap so one long article cannot dominate
    seen = set()
    capped = []
    rng.shuffle(articles)
    for sents in articles:
        rng.shuffle(sents)
        picked = 0
        for s in sents:
            if s in seen:
                continue
            seen.add(s)
            capped.append((s, len(capped)))
            picked += 1
            if picked >= 4:
                break
    stats["exact_unique"] = len(capped)
    log(f"[zh] exact dedupe: {stats['kept_raw']} -> {len(capped)} unique (cap 4/article)")

    pool = [s for s, _ in capped]
    # 2) coverage slices (must survive to the final file)
    curated, curated_labels = [], collections.defaultdict(int)
    for label, pat in ZH_COVER.items():
        rx = re.compile(pat)
        cands = [s for s in pool if rx.search(s)]
        rng.shuffle(cands)
        take = cands[:80]
        curated.extend(take)
        curated_labels[label] = len(take)
        log(f"[zh] coverage {label}: {len(cands)} available -> {len(take)} forced in")
    curated_set = set(curated)
    curated = list(dict.fromkeys(curated))
    rest = [s for s in pool if s not in curated_set]
    rng.shuffle(rest)
    stats["curated"] = len(curated)

    # 3) candidate pool, then 3-gram MinHash dedupe (threshold 0.6) over it
    target_pool = min(len(rest), 34000)
    cand_pool = curated + rest[:target_pool]
    log(f"[zh] dedupe pool = {len(curated)} curated + {target_pool} sampled = {len(cand_pool)}")
    ded, d = dedupe_minhash(cand_pool, thresh=0.6)
    stats["after_minhash"] = len(ded)
    stats["minhash_compared"] = d.compared
    log(f"[zh] 3-gram minhash(J=0.6): {len(cand_pool)} -> {len(ded)} "
        f"(removed {len(cand_pool)-len(ded)}, pair-checks {d.compared})")

    # 3b) exact-Jaccard confirmation pass over the selection (MinHash recall is ~98%),
    # refilling from the remaining pool when a residual pair is removed
    if len(ded) < n:
        raise SystemExit(f"[zh] only {len(ded)} sentences, need {n}")
    final, extras, dropped_exact = fill_after_exact(ded[:n], ded[n:], 0.6, n, key=lambda x: x)
    stats["exact_pass_dropped"] = dropped_exact
    log(f"[zh] exact 3-gram confirmation (J>=0.6): dropped {dropped_exact} residual rows, refilled")

    # 4) take n; curated first, then the rest in order
    final = final[:n]
    rng.shuffle(final)
    lens = [len(HANZI_RE.findall(s)) for s in final]
    log(f"[zh] hanzi length: {quantiles_line(lens)}")
    cov_final = {lab: sum(1 for s in final if re.search(pat, s)) for lab, pat in ZH_COVER.items()}
    log(f"[zh] coverage in final: {cov_final}")
    rows = [{"text": s, "src": "wiki20231101.zh/train-00002"} for s in final]
    spares = [{"text": s, "src": "wiki20231101.zh/train-00002"} for s in extras[:2000]]
    stats["spares"] = len(spares)
    return rows, stats, cov_final, spares


# --------------------------------------------------------------------------------------
# English (en)
# --------------------------------------------------------------------------------------
def build_en(n=8000, seed=SEED, log=print):
    rng = random.Random(seed)
    sents = json.load(open(EN_SRC, encoding="utf-8"))
    stats = collections.Counter()
    stats["loaded"] = len(sents)
    keep = []
    for s in sents:
        s = s.strip()
        if not s:
            continue
        if not re.search(r"[.!?]['\")\]]?$", s):           # fragment without final punctuation
            continue
        w = len(s.split())
        if not (5 <= w <= 40):
            continue
        if not re.search(r"[A-Za-z]", s):
            continue
        if re.search(r"[^\x00-\x7f“”‘’—–…·]", s):          # mixed scripts / mojibake
            continue
        if re.search(r"[{}<>\|\^~`_=<>\[\]]|https?://|www\.|@\w|&\w+;", s):
            continue
        if re.search(r"\b[A-Za-z]\b", s) and len(s.split()) < 5:
            continue
        keep.append(s)
    stats["after_filter"] = len(keep)
    exact = list(dict.fromkeys(keep))
    stats["exact_unique"] = len(exact)
    log(f"[en] {stats['loaded']} loaded -> {len(keep)} pass filters -> {len(exact)} exact unique")
    rng.shuffle(exact)
    ded, d = dedupe_minhash(exact, thresh=0.6)
    stats["after_minhash"] = len(ded)
    log(f"[en] 3-gram minhash(J=0.6): {len(exact)} -> {len(ded)} (pair-checks {d.compared})")
    if len(ded) < n:
        raise SystemExit(f"[en] only {len(ded)} unique sentences, need {n}")
    final, extras, dropped_exact = fill_after_exact(ded[:n], ded[n:], 0.6, n, key=lambda x: x)
    log(f"[en] exact 3-gram confirmation (J>=0.6): dropped {dropped_exact} residual rows, refilled")
    rng.shuffle(final)
    lens = [len(s.split()) for s in final]
    log(f"[en] word length: {quantiles_line(lens)}")
    rows = [{"text": s, "src": "wikitext_sents.json"} for s in final]
    spares = [{"text": s, "src": "wikitext_sents.json"} for s in extras[:400]]
    return rows, stats, spares


# --------------------------------------------------------------------------------------
# Code-switch (cs): intra-sentence Chinese/English, self-made (no public corpus exists)
#
# Each domain = 30-80 english terms (nouns + verbs), 100 hand-written templates rendered
# exactly 3x each (2400 rows) and a pool set used by the programmatic composer (1600 rows).
# A template may be used at most 3 times -> 800 templates x 3 = 2400.
# Gates enforced later in build_cs(): 6-45 hanzi, latin char ratio 5%-35%, english word at
# sentence start / middle / end all covered, no duplicate/near-duplicate 3-grams, G2P OOV 0.
# --------------------------------------------------------------------------------------
GENERIC_POOLS = {
    "ctx": ["今天上午", "今天下午", "昨天", "这周", "上线之前", "下个迭代",
            "凌晨的时候", "测试环境里", "开会的时候", "月底之前"],
    "subj": ["我", "我们", "大家", "他", "这边", "团队", "组里", "我同事"],
    "tail": ["，别急着上线", "，等结果出来再说", "，先别告诉产品", "，明天再说",
             "，我再看一眼", "", "，回头一起讨论"],
}

CS_DOMAINS = {}

CS_DOMAINS["dev"] = {
    "label": "开发/工程",
    "nouns": ["PR", "bug", "log", "branch", "commit", "repo", "issue", "ticket", "code",
              "diff", "patch", "build", "release", "CI", "pipeline", "API", "SDK", "Docker",
              "Kubernetes", "Redis", "Kafka", "MySQL", "Nginx", "JSON", "YAML", "timeout",
              "latency", "cache", "queue", "thread", "deadlock", "warning", "crash",
              "rollback", "hotfix", "staging", "production", "dashboard", "metrics", "alert",
              "trace", "config", "dependency", "server", "cluster", "microservice",
              "frontend", "backend", "database", "script"],
    "verbs": ["deploy", "merge", "review", "debug", "revert", "refactor", "test", "release",
              "monitor", "upgrade", "benchmark", "push", "pull", "clone", "commit",
              "rollback", "build", "profile", "cache", "patch"],
    "templates": [
        "这个 {N} 我今天下午再仔细看一遍。",
        "帮忙把这个 {N} 重新跑一遍，看看还报不报错。",
        "{N} 这块我还没动，等你有空我们一起看。",
        "刚才那个 {N} 已经合进去了，别重复改。",
        "我先 {V}，有问题再叫你。",
        "上线之前一定要再 {V} 一遍，别偷懒。",
        "这个 {N} 是谁写的，逻辑有点绕。",
        "把日志清干净再 {V}，别把调试信息带上去。",
        "{N} 的问题我定位到了，是缓存没失效。",
        "你那边 {N} 什么时候能给我，排期都等着呢。",
        "别急着 {V}，先把测试用例补齐。",
        "我已经把 {N} 推到测试环境了，你顺手验一下。",
        "这个 {N} 的错误信息太模糊，根本查不出来。",
        "下午三点前能 {V} 吗，产品那边一直在催。",
        "{N} 我先不动了，明天开会再定。",
        "记得在 {V} 之前把开关关掉，不然线上会炸。",
        "他昨天把 {N} 改坏了，回滚才恢复。",
        "把 {N} 加到监控里，出问题能早点发现。",
        "这个 {N} 的依赖太老了，找个时间统一升级。",
        "周末别 {V}，出事没人帮你兜。",
        "{N} 这个方向我们组一直没碰过，先调研两天。",
        "如果 {N} 超过两百毫秒就报警。",
        "我建议先 {V} 一次，看看有没有回归。",
        "{N} 的告警太多了，先安静两天再处理。",
        "这个 {N} 我讲两句，大家记一下。",
        "你先 {V}，我这边同时看日志。",
        "把 {N} 的开关打开，灰度百分之五。",
        "这周先把 {N} 收尾，下周再开新功能。",
        "{N} 要是再挂一次，我们就整体回滚。",
        "我今天主要就是在查这个 {N}。",
        "上线后第一时间 {V}，别等用户来报。",
        "{N} 里面还有好多硬编码，慢慢清理吧。",
        "你刚才 {V} 的时候是不是忘了同步分支。",
        "这个 {N} 只在测试环境复现，线上没问题。",
        "给我十分钟，我把 {N} 再看一遍。",
        "明天上午一起 {V}，语音会议就行。",
        "{N} 的日志打得太少了，先调仔细一点。",
        "我把 {N} 拆成两个小任务，分两次做。",
        "这个 {N} 影响面不大，但风险不好说。",
        "等 {N} 稳定了再考虑优化性能。",
        "{N} 先合并，冲突我晚上来处理。",
        "别在周五下午 {V}，出了事周末全毁。",
        "这个 {N} 的注释写得太少了，看不懂。",
        "帮忙确认一下 {N} 有没有影响别的模块。",
        "{N} 我早上已经跑过了，结果是好的。",
        "现在 {V} 的成本太高了，一次要四十分钟。",
        "这个 {N} 跟产品确认过吗，别自己改需求。",
        "先把 {N} 的开关加上，出问题能关掉。",
        "{N} 那个报错我搜了半天，是版本不匹配。",
        "我下午要 {V}，有意见现在提。",
        "这个 {N} 的测试覆盖率太低了，补几个用例。",
        "你们谁有空把 {N} 看一眼，我不太放心。",
        "{N} 改了记得通知一声，别默默推送。",
        "我先本地 {V}，通过了再推远程。",
        "这个 {N} 挺简单的，半小时能搞定。",
        "昨天 {V} 之后接口就变慢了，得查一下。",
        "{N} 那边我不熟，你直接找负责人。",
        "等会儿我 {V} 完再回你消息。",
        "这个 {N} 的配置在环境变量里，别写死。",
        "先把 {N} 跑通，性能的事以后再说。",
        "{N} 的最小复现我整理好了，发你邮箱。",
        "今晚必须 {V} 完，明天要演示。",
        "这个 {N} 能不能先跳过，不影响主流程。",
        "记得把 {N} 的临时改动删掉再提交。",
        "我这边 {V} 没问题，你那边呢。",
        "{N} 合并之后记得通知测试同学。",
        "这个 {N} 是历史遗留问题，一时半会修不完。",
        "先把 {N} 的监控加上，出了事好定位。",
        "{N} 的性能问题我看了，主要是锁太粗。",
        "你先别改，等我把 {N} 的结论跑出来。",
        "这个 {N} 在低端机上表现很差。",
        "待会儿一起 {V}，我开屏幕共享。",
        "{N} 的问题已经记到待办里了，别忘记。",
        "这个 {N} 我昨天刚改过，应该没问题。",
        "上午先 {V}，下午再写文档。",
        "{N} 这次改动挺多的，检查要仔细点。",
        "这是最后一次 {V}，再出问题就延期。",
        "我觉得这个 {N} 可以先不做，价值不大。",
        "{N} 的测试环境密码换了，记得更新。",
        "别自己写脚本，直接用现成的 {N} 就行。",
        "这个 {N} 我帮你看了，问题在第三行。",
        "{N} 的日志我打包发群里了，你自己看。",
        "明天把 {N} 的老代码删掉，太乱了。",
        "你先 {V} 一版，我拿去做对比实验。",
        "这个 {N} 的接口文档还没更新，别照着写。",
        "{N} 那块我先挂着，等资源到位再动。",
        "今天不顺，{N} 改了三次还没过。",
        "记得 {V} 之前先拉最新代码。",
        "这个 {N} 的报警阈值调高一点，别太敏感。",
        "我看 {N} 下周能出第一版，别催太紧。",
        "{N} 已经上线了，有问题先回滚再查。",
        "帮忙看下这个 {N}，我总觉得哪里不对。",
        "这个 {N} 的改动我拆成了三次提交。",
        "明天早上先 {V}，跑完再吃早饭。",
        "{N} 的文档我写了一半，后面你来补。",
        "这个 {N} 只在低峰期做，白天别动。",
        "你把 {N} 的地址发我，我上去看看。",
        "这版 {N} 做完就先冻结，别再改需求。",
        "我一般不在晚上 {V}，风险太高。",
        "这个 {N} 留着当备用方案吧，先不删。",
    ],
    "pools": {
        "ctx": ["今天上午", "今天下午", "昨天", "这周", "上线之前", "下个迭代", "凌晨的时候", "测试环境里"],
        "tail": ["，别急着上线", "，等结果出来再说", "，先别告诉产品", "，明天再说", "，我再看一眼", "", "，回头一起讨论"],
        "vobj": ["重新跑了一遍", "先看了一遍", "又测了一次", "改到一半了", "加了个注释",
                 "合进去了", "推到测试环境了", "加了个开关", "补了个测试", "先记下了"],
        "vobj2": ["还没人看", "今天必须搞定", "有点麻烦", "先放一放", "等你有空再说",
                  "已经改完了", "不太稳定", "要重新评估"],
        "vact": ["得", "要", "还得", "准备"],
        "vactt": ["下午要", "明天得", "上线前必须"],
        "pred": ["有点问题", "还在跑", "已经改完了", "比较慢", "不太稳定", "还没通过",
                 "今天能搞定", "要先回滚"],
        "vpast": ["改了一下", "看了一遍", "测了一下", "跑了半天", "动了动",
                  "优化了一下", "梳理了一遍", "从头看了一遍"],
        "vpre": ["备份一下", "看一眼文档", "问一下同事", "确认一下影响面", "把分支拉下来",
                 "跟产品对一下"],
        "attrib": ["测试环境", "生产环境", "线上", "这个版本", "新项目", "我们组"],
    },
}

CS_DOMAINS["ai"] = {
    "label": "AI/算法",
    "nouns": ["model", "dataset", "token", "embedding", "attention", "transformer", "loss",
              "gradient", "batch", "epoch", "checkpoint", "inference", "annotation", "label",
              "feature", "prompt", "agent", "plugin", "API", "GPU", "CUDA", "tensor", "vector",
              "cluster", "benchmark", "accuracy", "precision", "recall", "LLM", "RAG", "corpus",
              "vocab", "tokenizer", "decoder", "encoder", "layer", "parameter", "quantization",
              "distillation", "alignment", "hallucination", "latency", "throughput", "baseline",
              "metric", "sample", "eval", "score", "ranking", "reward", "rollout", "prompt"],
    "verbs": ["train", "evaluate", "infer", "deploy", "quantize", "distill", "align", "sample",
              "annotate", "benchmark", "tune", "scrape", "index", "retrieve", "rerank", "label",
              "upload", "download", "validate", "serve"],
    "templates": [
        "这个 {N} 我今天调了一天，效果还是不行。",
        "帮我看看这个 {N} 的曲线，是不是过拟合了。",
        "{N} 这块我们先按原方案走，暂时不换。",
        "刚才那个 {N} 已经重新跑了一遍，结果差不多。",
        "我先 {V} 一版看看，不行再换思路。",
        "训练之前记得把 {N} 备份好，别覆盖了。",
        "这个 {N} 的指标比上次高了两个点。",
        "把 {N} 删掉之后显存就够用了。",
        "{N} 的问题我怀疑是脏样本太多。",
        "你那边 {N} 什么时候能给我，评测还等着。",
        "别急着 {V}，先把验证集建好。",
        "我已经把 {N} 上传了，链接发你。",
        "这个 {N} 的分布偏得太厉害，得重新采样。",
        "今天晚上能 {V} 完吗，明天要汇报。",
        "{N} 我先不加了，等基线稳了再说。",
        "记得在 {V} 之前把随机种子固定住。",
        "他昨天把 {N} 调过头了，现在比基线还差。",
        "把 {N} 加到训练日志里，方便回溯。",
        "这个 {N} 太大了，端侧根本跑不动。",
        "周末别 {V}，机器要留给别人用。",
        "{N} 这个方向我看了几篇论文，先试试。",
        "如果 {N} 掉得太快就降低学习率。",
        "我建议先 {V} 小模型，再放量。",
        "{N} 的推理时间太长了，得做量化。",
        "这个 {N} 我先讲两句，大家记一下要点。",
        "你先 {V}，我这边同时看监控。",
        "把 {N} 的比例调低一点，效果会好。",
        "这周先把 {N} 跑完，下周再分析。",
        "{N} 要是再崩一次，我们就换框架。",
        "我今天主要就在对 {N} 的问题。",
        "上线后第一时间 {V} 一次，看看延迟。",
        "{N} 里面还有好多噪声，慢慢洗吧。",
        "你刚才 {V} 的时候是不是换了模型。",
        "这个 {N} 只在长文本上出问题。",
        "给我半小时，我把 {N} 的结论跑出来。",
        "明天上午一起 {V}，线上会议就行。",
        "{N} 的阈值调成零点五吧，先看看。",
        "我把 {N} 拆成两个实验，分开验证。",
        "这个 {N} 影响不大，但稳定性不好说。",
        "等 {N} 收敛了再看要不要加数据。",
        "{N} 先按小批量跑，显存不够。",
        "别在周末 {V}，出了问题没人管。",
        "这个 {N} 的标注质量太差了。",
        "帮忙确认一下 {N} 有没有数据泄漏。",
        "{N} 我早上已经跑过了，结果还行。",
        "现在 {V} 一次要八张卡，成本太高。",
        "这个 {N} 跟业务确认过吗，别自己定。",
        "先把 {N} 的开关加上，出问题能关。",
        "{N} 那个报错我查了，是精度不匹配。",
        "我下午得 {V}，有意见现在提。",
        "这个 {N} 的评测集太小了，容易过拟合。",
        "你们谁有空把 {N} 看一眼，我有点不放心。",
        "{N} 改了记得通知一声，别默默上线。",
        "我先本地 {V}，通过了再上集群。",
        "这个 {N} 挺简单的，一小时能搞定。",
        "昨天 {V} 之后分数掉了，得查一下。",
        "{N} 那边我不熟，你直接找算法同学。",
        "等会儿我 {V} 完再去回你消息。",
        "这个 {N} 的参数在配置文件里，别写死。",
        "先把 {N} 跑通，精度的事以后再说。",
        "{N} 的最小复现我整理好了，发你文档。",
        "今晚必须 {V} 完，明天要看结果。",
        "这个 {N} 能不能先跳过，不影响主线实验。",
        "记得把 {N} 的临时改动删掉再跑一遍。",
        "我这边 {V} 没问题，你那边怎么样。",
        "{N} 上线之后记得通知产品同学。",
        "这个 {N} 是历史遗留问题，一时半会跑不顺。",
        "先把 {N} 的监控加上，出了事好排查。",
        "{N} 的显存占用我看了，主要是激活值太大。",
        "你先别动，等我把 {N} 的结论跑出来。",
        "这个 {N} 在低端设备上表现很差。",
        "待会儿一起 {V}，我共享屏幕。",
        "{N} 的问题已经记到任务里了，别忘记。",
        "这个 {N} 我昨天刚调过，应该没问题。",
        "上午先 {V}，下午再写报告。",
        "{N} 这次改动挺多的，检查仔细点。",
        "这是最后一次 {V}，再出问题就推迟。",
        "我觉得这个 {N} 可以先不做，收益不大。",
        "{N} 的评测脚本换了，记得更新。",
        "别自己造轮子，直接用现成的 {N} 就行。",
        "这个 {N} 我帮你看过了，问题在预处理。",
        "{N} 的输出我打包发群里了，你自己看。",
        "明天把 {N} 的老版本删掉，太占空间。",
        "你先 {V} 一版，我拿去做消融实验。",
        "这个 {N} 的文档还没更新，别照着写。",
        "{N} 那块我先挂着，等显卡空出来再动。",
        "今天不顺，{N} 跑了三次都失败的。",
        "记得 {V} 之前先拉最新的代码。",
        "这个 {N} 的阈值调高一点，别太敏感。",
        "我看 {N} 下个月能出第一版，别催太紧。",
        "{N} 已经上线了，有问题先回退再查。",
        "帮忙看下这个 {N}，我总觉得不对劲。",
        "这个 {N} 的改动我拆成了三次实验。",
        "明天早上先 {V}，跑完再吃早饭吧。",
        "{N} 的文档我先起了个头，后面你来补。",
        "这个 {N} 只在低峰期跑，白天别占卡。",
        "你把 {N} 的路径发我，我上去看看。",
        "这版 {N} 跑完就先冻结，别再改参数。",
        "我一般不在晚上 {V}，出了问题难排查。",
        "这个 {N} 留着当备选方案吧，先不删。",
    ],
    "pools": {
        "ctx": ["今天上午", "今天下午", "昨天", "这周", "上线之前", "下个迭代", "月底之前", "明天"],
        "tail": ["，别急着上线", "，等结果出来再说", "，先别告诉产品", "，明天再说", "，我再看一眼", "", "，回头一起讨论"],
        "vobj": ["重新跑了一遍", "先看了一遍", "又测了一次", "跑到一半停了", "加了个开关",
                 "合进去了", "推到集群了", "加了个开关", "补了个实验", "先记下了"],
        "vobj2": ["还没人看", "今天必须搞定", "有点麻烦", "先放一放", "等你有空再说",
                  "已经跑完了", "不太稳定", "要重新评估"],
        "vact": ["得", "要", "还得", "准备"],
        "vactt": ["下午要", "明天得", "上线前必须"],
        "pred": ["有点问题", "还在跑", "已经跑完了", "比较慢", "不太稳定", "还没收敛",
                 "今天能搞定", "要先回滚"],
        "vpast": ["调了一下", "看了一遍", "测了一下", "跑了半天", "动了动",
                  "优化了一下", "复盘了一遍", "从头看了一遍"],
        "vpre": ["备份一下", "看一眼论文", "问一下同事", "确认一下显存", "把数据拉下来",
                 "跟业务对一下"],
        "attrib": ["测试环境", "生产环境", "线上", "这个版本", "新模型", "我们组"],
    },
}

CS_DOMAINS["office"] = {
    "label": "办公/会议",
    "nouns": ["meeting", "agenda", "minute", "deadline", "report", "budget", "slide", "deck",
              "weekly", "review", "schedule", "calendar", "email", "attachment", "template",
              "dashboard", "OKR", "KPI", "onboarding", "headcount", "reimbursement", "approval",
              "workflow", "ticket", "reminder", "brief", "sync", "kickoff", "retro", "standup",
              "memo", "contract", "invoice", "purchase", "vendor", "candidate", "interview",
              "offer", "salary", "promotion", "transfer", "leave", "overtime", "feedback",
              "roadmap", "milestone", "deliverable", "stakeholder", "workshop", "handout"],
    "verbs": ["schedule", "reschedule", "confirm", "cancel", "postpone", "submit", "approve",
              "review", "present", "summarize", "assign", "escalate", "align", "prepare",
              "circulate", "forward", "print", "sign", "book", "draft"],
    "templates": [
        "这个 {N} 我下午发你，你帮我过一遍。",
        "明天的 {N} 提前半小时开始，别迟到。",
        "{N} 这块我先跟一下，有进展再同步。",
        "刚才那个 {N} 已经发群里了，大家看一下。",
        "我先 {V} 一下，确认了再拉大家开会。",
        "开会之前记得把 {N} 打印出来，人手一份。",
        "这个 {N} 的格式统一一下，别一人一个样。",
        "把 {N} 放到共享盘里，别老发微信。",
        "{N} 的问题我先记下来，会后单独聊。",
        "你那边 {N} 什么时候能给我，周五就要用。",
        "别急着 {V}，先问问领导的意见。",
        "我已经把 {N} 抄送给老板了，你注意措辞。",
        "这个 {N} 的结论跟上次会议对不上。",
        "今天下午能 {V} 完吗，我等着发出去。",
        "{N} 我先不改了，等会上讨论。",
        "记得在 {V} 之前把数据核对一遍。",
        "他昨天把 {N} 发错人了，赶紧撤回。",
        "把 {N} 加到周会纪要里，下周跟进。",
        "这个 {N} 的模板太老了，换一版吧。",
        "周末别 {V}，大家都休息。",
        "{N} 这个事我提过两次了，一直没人认领。",
        "如果 {N} 没批下来，预算就得重排。",
        "我建议先 {V} 一遍流程，再正式提交。",
        "{N} 的截止时间提前到周三了。",
        "这个 {N} 我说两句，大家补充。",
        "你先 {V}，我这边同时联系供应商。",
        "把 {N} 的优先级调高一点，老板在问。",
        "这周先把 {N} 定稿，下周开始执行。",
        "{N} 要是再拖下去，客户就要投诉了。",
        "我今天主要就是在改这个 {N}。",
        "会后第一时间 {V}，别等别人催。",
        "{N} 里面还有几个数字没更新，注意一下。",
        "你刚才 {V} 的时候是不是漏了附件。",
        "这个 {N} 只在内部传，别外发。",
        "给我十分钟，我把 {N} 重新过一遍。",
        "明天上午一起 {V}，线上开会就行。",
        "{N} 的字体调大一点，投影看不清。",
        "我把 {N} 拆成两页，方便讲。",
        "这个 {N} 影响不大，但态度要端正。",
        "等 {N} 批下来再谈下一步。",
        "{N} 先发草稿，定稿我晚上来改。",
        "别在周五下午 {V}，大家都等着下班。",
        "这个 {N} 的备注写得太少了，看不懂。",
        "帮忙确认一下 {N} 有没有抄送财务。",
        "{N} 我早上已经发过了，你查收一下。",
        "现在 {V} 一次要走三个流程，太慢了。",
        "这个 {N} 跟法务确认过吗，别自己签。",
        "先把 {N} 的审批链确认清楚，别卡在中途。",
        "{N} 那个附件打不开，你重新传一下。",
        "下午我要 {V}，有意见现在提。",
        "这个 {N} 的排版乱掉了，重新排一下。",
        "你们谁有空把 {N} 审一下，我不太放心。",
        "{N} 改了记得通知一声，别默默替换。",
        "我先 {V} 个草稿，通过了再走正式流程。",
        "这个 {N} 挺简单的，十分钟能搞定。",
        "昨天 {V} 之后流程就卡住了，得查一下。",
        "{N} 那边我不熟，你直接找行政。",
        "等会儿我 {V} 完再回你邮件。",
        "这个 {N} 的收件人列表在系统里，别手填。",
        "先把 {N} 的框架搭好，细节以后再说。",
        "{N} 的会议纪要整理好了，发你邮箱。",
        "今晚必须 {V} 完，明天一早要用。",
        "这个 {N} 能不能先跳过，不影响进度。",
        "记得把 {N} 里的敏感信息删掉再发。",
        "我这边 {V} 没问题，你那边还顺利吗。",
        "{N} 定稿之后记得同步给所有部门。",
        "这个 {N} 是历史遗留问题，一时半会理不清。",
        "先把 {N} 的流程图画出来，出了事好追溯。",
        "{N} 的成本我看了，比去年涨了不少。",
        "你先别改，等我把 {N} 的结论整理完。",
        "这个 {N} 在老板那边评价不高。",
        "待会儿一起 {V} 吧，我开屏幕共享。",
        "{N} 的问题已经记到日程里了，别忘记。",
        "这个 {N} 我昨天刚发过，应该没问题。",
        "上午先 {V}，下午再处理别的。",
        "{N} 这次改动挺多的，审批仔细点。",
        "这是最后一次 {V}，再出问题就往后排。",
        "我觉得这个 {N} 可以先放着，价值不大。",
        "{N} 的模板换了，记得更新。",
        "别自己写文档，直接用现成的 {N} 就行。",
        "这个 {N} 我帮你看过了，问题在第三页。",
        "{N} 的原始文件我打包发了，你自己看。",
        "明天把 {N} 的旧版本归档，太占地方。",
        "你先 {V} 一版，我拿去找领导汇报。",
        "这个 {N} 的格式要求还没更新，别照着写。",
        "{N} 那块我先挂着，等预算下来再动。",
        "今天不顺，{N} 改了三版还没过。",
        "记得 {V} 之前先跟对接人打个招呼。",
        "这个 {N} 的提醒设置好，别错过时间。",
        "我看 {N} 下周三能出结果，别催太紧。",
        "{N} 已经发出去了，有问题先撤回再改。",
        "帮忙看下这个 {N}，我总觉得有问题。",
        "这个 {N} 的改动我拆成了三次审批。",
        "明天早上先 {V}，弄完再吃早饭。",
        "{N} 的附件我写了一半，后面你来补。",
        "这个 {N} 只在内部会上讲，别外传。",
        "你把 {N} 的链接发我，我上去看看。",
        "这版 {N} 定稿就先冻结，别再改需求。",
        "我一般不在晚上 {V}，影响别人休息。",
        "这个 {N} 留着当参考吧，先不发。",
    ],
    "pools": {
        "ctx": ["今天上午", "今天下午", "昨天", "这周", "周会之前", "月底之前", "下班之前", "明天"],
        "tail": ["，别急着发出去", "，等领导回复再说", "，先别告诉客户", "，明天再说", "，我再看一眼", "", "，回头一起讨论"],
        "vobj": ["重新改了一遍", "先看了一遍", "又确认了一次", "又发了一版", "加了个备注",
                 "合进去了", "抄送老板了", "加了个备注", "补了个附件", "先记下了"],
        "vobj2": ["还没人认领", "今天必须定", "有点麻烦", "先放一放", "等你有空再说",
                  "已经发出去了", "不太满意", "要重新评估"],
        "vact": ["得", "要", "还得", "准备"],
        "vactt": ["下午要", "明天得", "周会前必须"],
        "pred": ["有点问题", "还在改", "已经发出去了", "比较慢", "不太满意", "还没批",
                 "今天能搞定", "要先撤回"],
        "vpast": ["改了一下", "看了一遍", "确认了一下", "弄了半天", "动了动",
                  "优化了一下", "梳理了一遍", "从头看了一遍"],
        "vpre": ["备份一下", "看一眼模板", "问一下行政", "确认一下流程", "把材料收齐",
                 "跟财务对一下"],
        "attrib": ["内部", "对外", "这个季度", "新版", "老板那边", "我们组"],
    },
}

CS_DOMAINS["mobile"] = {
    "label": "手机/电商",
    "nouns": ["App", "iPhone", "Android", "WiFi", "Bluetooth", "battery", "charger", "screen",
              "camera", "update", "download", "install", "permission", "notification", "push",
              "coupon", "discount", "order", "cart", "checkout", "payment", "refund",
              "shipping", "express", "warehouse", "inventory", "SKU", "listing", "review",
              "rating", "seller", "buyer", "livestream", "GMV", "conversion", "traffic",
              "click", "banner", "popup", "membership", "points", "wallet", "scan", "login",
              "account", "subscription", "renewal", "delivery", "aftersale", "coupon"],
    "verbs": ["install", "uninstall", "update", "download", "upload", "scan", "pay", "refund",
              "ship", "deliver", "list", "review", "rate", "follow", "share", "subscribe",
              "renew", "cancel", "purchase", "restock"],
    "templates": [
        "这个 {N} 我今天试了一天，体验还是不行。",
        "帮我看看这个 {N} 的页面，加载慢得像卡死。",
        "{N} 这块我们先按原方案走，暂时不改。",
        "刚才那个 {N} 已经重新上架了，你看一下。",
        "我先 {V} 一版看看，不行再改回来。",
        "上线之前记得把 {N} 的入口检查一遍。",
        "这个 {N} 的价格比竞品低了两块钱。",
        "把 {N} 的缓存清掉之后就正常了。",
        "{N} 的问题我怀疑是低端机兼容性太差。",
        "你那边 {N} 什么时候能上，活动就等着这个。",
        "别急着 {V}，先把灰度用户拉进来。",
        "我已经把 {N} 的链接发你了，记得用手机看。",
        "这个 {N} 的转化率掉得厉害，得查原因。",
        "今晚能 {V} 完吗，明天就要推活动了。",
        "{N} 我先不上了，等版本稳定再说。",
        "记得在 {V} 之前把埋点加上。",
        "他昨天把 {N} 的价格改错了，损失不少。",
        "把 {N} 加到首页推荐里，先试试水。",
        "这个 {N} 的图片太大了，加载半天不出来。",
        "周末别 {V}，客服那边没人值班。",
        "{N} 这个品类我们一直没做起来，先观察。",
        "如果 {N} 的退款率超过百分之五就停掉。",
        "我建议先 {V} 小范围，再全量。",
        "{N} 的库存不够了，赶紧补货。",
        "这个 {N} 我说两句，大家记一下。",
        "你先 {V}，我这边同时看数据。",
        "把 {N} 的推送时间改到晚上八点。",
        "这周先把 {N} 上完，下周再做复盘。",
        "{N} 要是再崩一次，我们就整体回滚。",
        "我今天主要就是在测这个 {N}。",
        "上线后第一时间 {V} 一次，看看转化。",
        "{N} 里面还有好多空页面，慢慢补吧。",
        "你刚才 {V} 的时候是不是没清缓存。",
        "这个 {N} 只在安卓上有问题，苹果没事。",
        "给我十分钟，我把 {N} 再走一遍。",
        "明天上午一起 {V}，线上会就行。",
        "{N} 的字体调大一点，老年用户看不清。",
        "我把 {N} 拆成两个活动，分两次上。",
        "这个 {N} 影响不大，但口碑影响不好说。",
        "等 {N} 稳定了再考虑加投放。",
        "{N} 先只上一个城市，看看效果。",
        "别在节假日 {V}，出了问题没人兜。",
        "这个 {N} 的文案太生硬了，得重写。",
        "帮忙确认一下 {N} 有没有覆盖老用户。",
        "{N} 我早上已经测过了，流程是通的。",
        "现在 {V} 一次的佣金太高，不划算。",
        "这个 {N} 跟供应商确认过吗，别自己定价。",
        "先把 {N} 的降级开关加上，出问题能关掉。",
        "{N} 那个按钮点不动，是层级问题。",
        "我今天下午要 {V}，有意见现在提。",
        "这个 {N} 的差评有点多，得看下原因。",
        "你们谁有空帮我看看 {N}，我不太放心。",
        "{N} 改了记得通知客服一声，别让人白等。",
        "我先本地 {V}，没问题再提审。",
        "这个 {N} 不算难，半小时能搞定。",
        "昨天 {V} 之后订单就少了，得查一下。",
        "{N} 那边我不熟，你直接找运营。",
        "等我 {V} 完就回你消息。",
        "这个 {N} 的价格在后台配置，别写死。",
        "先把 {N} 跑通，体验的事以后再说。",
        "{N} 的录屏我整理好了，发你文档。",
        "今晚必须 {V} 完，明天要投放。",
        "这个 {N} 能不能先跳过，不影响主链路。",
        "记得把 {N} 的测试数据删掉再上线。",
        "我这边 {V} 没问题，你那边测了吗。",
        "{N} 上线之后记得通知私域用户。",
        "这个 {N} 是历史遗留问题，一时半会改不完。",
        "先把 {N} 的埋点加上，出了事好定位。",
        "{N} 的加载时间我看了，主要是图片太大。",
        "你先别改，等我把 {N} 的数据拉出来。",
        "这个 {N} 在便宜手机上表现很差。",
        "待会儿一起 {V}，我开个屏幕共享。",
        "{N} 的问题已经记到清单里了，别忘记。",
        "这个 {N} 我昨天刚动过，应该没问题。",
        "上午先 {V}，下午再写方案。",
        "{N} 这次改得挺多的，检查仔细点。",
        "这是最后一次 {V}，再出问题就下线。",
        "我觉得这个 {N} 可以往后放，价值不大。",
        "{N} 的提现规则换了，记得更新。",
        "别自己写页面，直接用现成的 {N} 就行。",
        "这个 {N} 我帮你看过了，问题在第六页。",
        "{N} 的数据我导出发群里了，你自己看。",
        "明天把 {N} 的老活动下线，太占位置。",
        "你先 {V} 一版，我拿去做对比测试。",
        "这个 {N} 的审核规则还没更新，别照着写。",
        "{N} 那块我先挂着，等排期空了再动。",
        "今天不顺，{N} 改了三次还没过审。",
        "记得 {V} 之前先跟运营报备。",
        "这个 {N} 的推送频率调低一点，别太扰民。",
        "我看 {N} 下周能上第一版，别催太紧。",
        "{N} 已经上线了，有问题先下线再查。",
        "帮忙看下这个 {N}，我总觉得怪怪的。",
        "这个 {N} 的改动我拆成了三次发布。",
        "明天早上先 {V}，测完再吃早饭。",
        "{N} 的说明文案我写了一半，后面你来补。",
        "这个 {N} 只在晚上做，白天别动。",
        "你把 {N} 的链接发我，我点开看看。",
        "这版 {N} 上线就先冻结，别再改需求。",
        "我一般不在晚上 {V}，跌了没时间处理。",
        "这个 {N} 留着当备用渠道吧，先不推。",
    ],
    "pools": {
        "ctx": ["今天上午", "今天下午", "昨天", "这周", "大促之前", "上线之前", "月底之前", "明天"],
        "tail": ["，别急着上线", "，等结果出来再说", "，先别告诉运营", "，明天再说", "，我再看一眼", "", "，回头一起讨论"],
        "vobj": ["重新上了一遍", "先看了一遍", "又测了一次", "改到一半了", "加了个入口",
                 "合进去了", "推到测试环境了", "加了个开关", "补了个埋点", "先记下了"],
        "vobj2": ["还没人看", "今天必须上线", "有点麻烦", "先放一放", "等你有空再说",
                  "已经改完了", "不太稳定", "要重新评估"],
        "vact": ["得", "要", "还得", "准备"],
        "vactt": ["下午要", "明天得", "上线前必须"],
        "pred": ["有点问题", "还在测", "已经改完了", "比较慢", "不太稳定", "还没通过",
                 "今天能上线", "要先下线"],
        "vpast": ["改了一下", "看了一遍", "测了一下", "弄了半天", "动了动",
                  "优化了一下", "梳理了一遍", "从头看了一遍"],
        "vpre": ["备份一下", "看一眼原型", "问一下运营", "确认一下机型", "把素材收齐",
                 "跟设计对一下"],
        "attrib": ["安卓端", "苹果端", "线上", "这个版本", "新功能", "我们组"],
    },
}

CS_DOMAINS["finance"] = {
    "label": "金融/职场",
    "nouns": ["revenue", "profit", "margin", "budget", "forecast", "quarter", "valuation",
              "funding", "investment", "portfolio", "risk", "compliance", "audit", "tax",
              "invoice", "payroll", "bonus", "equity", "option", "IPO", "roadshow", "pitch",
              "runway", "SLA", "KPI", "OKR", "ROI", "EBITDA", "ledger", "reconciliation",
              "settlement", "credit", "loan", "interest", "mortgage", "insurance", "premium",
              "claim", "headcount", "appraisal", "promotion", "transfer", "turnover",
              "resignation", "contract", "expense", "cashflow", "salary", "benefit", "bonus"],
    "verbs": ["audit", "reconcile", "settle", "approve", "reimburse", "forecast", "budget",
              "invest", "raise", "repay", "hedge", "onboard", "resign", "transfer", "appraise",
              "promote", "allocate", "review", "report", "sign"],
    "templates": [
        "这个 {N} 我下午对一下，明早给你结论。",
        "帮我看看这个 {N} 的明细，对不上。",
        "{N} 这块我们先按去年的口径做。",
        "刚才那个 {N} 已经重新提交了，你确认下。",
        "我先 {V} 一遍，有问题再上报。",
        "月初之前记得把 {N} 结掉，别拖到下个月。",
        "这个 {N} 的金额比预算高了不少。",
        "把 {N} 的凭证补齐之后才能报销。",
        "{N} 的问题我怀疑是科目挂错了。",
        "你那边 {N} 什么时候能出，月底要报表。",
        "别急着 {V}，先把合同条款看清楚。",
        "我已经把 {N} 发财务了，你抄送一下领导。",
        "这个 {N} 的口径跟去年不一致，得统一。",
        "今天能 {V} 完吗，明天要上会。",
        "{N} 我先不签，等法务看一遍。",
        "记得在 {V} 之前把发票开出来。",
        "他昨天把 {N} 算错了，差了好几千。",
        "把 {N} 加到月度复盘里，定期看。",
        "这个 {N} 的账期太长了，现金流吃紧。",
        "年底之前别 {V}，审计要进场了。",
        "{N} 这块我一直没碰，你找财务经理。",
        "如果 {N} 超过预算就重新走审批。",
        "我建议先 {V} 小额度，看看流程。",
        "{N} 的审批昨天卡住了，你催一下。",
        "关于这个 {N} 我讲两句，大家记一下。",
        "你先 {V}，我这边同步跟银行沟通。",
        "把 {N} 的税率调成新的，别用旧模板。",
        "这周先把 {N} 核完，下周出报告。",
        "{N} 要是再对不上，就得全量重做。",
        "我今天主要就在对 {N} 的账。",
        "报完之后第一时间 {V} 一次，确认到账。",
        "{N} 里面还有几笔没认领，慢慢查吧。",
        "你刚才 {V} 的时候是不是漏了手续费。",
        "这个 {N} 只在分公司有，总部没有。",
        "给我二十分钟，我把 {N} 再核一遍。",
        "明天上午一起 {V}，线上会议即可。",
        "{N} 的表格加一列备注，方便追溯。",
        "我把 {N} 拆成两个季度分摊。",
        "这个 {N} 影响不大，但合规上要谨慎。",
        "等 {N} 批下来再付款。",
        "{N} 先付一半，验收后再付尾款。",
        "别在季度末 {V}，财务那边最忙。",
        "这个 {N} 的说明写得太含糊了，看不懂。",
        "帮忙确认一下 {N} 有没有算重复。",
        "{N} 我早上已经核过了，数字是对的。",
        "现在 {V} 一次要盖三个章，太慢了。",
        "这个 {N} 跟审计沟通过吗，别自己处理。",
        "先把 {N} 的审批流确认清楚，别卡住。",
        "{N} 那个附件是旧版，重新发一份。",
        "我下午准备 {V}，有意见现在提。",
        "这个 {N} 的占比掉得厉害，得分析原因。",
        "你们谁有空把 {N} 复核一下，我不太放心。",
        "{N} 改了记得通知一声，别默默改数。",
        "我先 {V} 个草稿，通过了再走流程。",
        "这个 {N} 挺简单的，半小时能算完。",
        "昨天 {V} 之后余额对不上，得查一下。",
        "{N} 那边我不熟，你直接找财务对接人。",
        "等我 {V} 完再回你邮件，别催。",
        "这个 {N} 的科目在系统里配，别手填。",
        "先把 {N} 对上，差异以后再说。",
        "{N} 的差异说明我整理好了，发你邮箱。",
        "今晚必须 {V} 完，明天要交报表。",
        "这个 {N} 能不能先挂账，不影响本期。",
        "记得把 {N} 的临时凭证删掉再结账。",
        "我这边 {V} 没问题，你那边对完了吗。",
        "{N} 出结果之后记得通知业务部门。",
        "这个 {N} 是历史遗留问题，一时半会对不清楚。",
        "先把 {N} 的台账建起来，出了事好追溯。",
        "{N} 的成本我看了，比去年涨了两成。",
        "你先别改，等我把 {N} 的差异查清楚。",
        "这个 {N} 在老板那边不太好看。",
        "待会儿一起 {V}，我把屏幕共享出来。",
        "{N} 的问题已经记到台账里了，别忘记。",
        "这个 {N} 我昨天刚核过，应该没问题。",
        "上午先 {V}，下午再弄别的。",
        "{N} 这次改动挺多的，复核仔细点。",
        "这是最后一次 {V}，再出问题就走特批。",
        "我觉得这个 {N} 可以先缓一缓，价值不大。",
        "{N} 的格式换了，记得更新。",
        "别自己建表，直接用现成的 {N} 就行。",
        "这个 {N} 我帮你看过了，问题在第三行。",
        "{N} 的原始数据我导出发你了，你自己看。",
        "明天把 {N} 的旧账归档，太占地方。",
        "你先 {V} 一版，我拿去找领导签字。",
        "这个 {N} 的报销标准还没更新，别照着报。",
        "{N} 那块我先挂着，等资金下来再动。",
        "今天不顺，{N} 改了三版还没批。",
        "记得 {V} 之前先跟对方财务确认。",
        "这个 {N} 的提醒设置好，别错过截止时间。",
        "我看 {N} 下周五能出结果，别催太紧。",
        "{N} 已经付了，有问题先冻结再查。",
        "帮忙看下这个 {N}，我总觉得数不对。",
        "这个 {N} 的改动我拆成了三次付款。",
        "明天一早先 {V}，弄完再吃早饭。",
        "{N} 的说明我写了一半，后面你来补。",
        "这个 {N} 只在内部审，别外发。",
        "你把 {N} 的链接发我，我下载看看。",
        "这版 {N} 定稿就先冻结，别再改口径。",
        "我一般不在晚上 {V}，银行那边下班了。",
        "这个 {N} 留着当备查吧，先不销。",
    ],
    "pools": {
        "ctx": ["今天上午", "今天下午", "昨天", "这周", "月结之前", "季末之前", "月底之前", "明天"],
        "tail": ["，别急着付款", "，等审批下来再说", "，先别告诉业务", "，明天再说", "，我再看一眼", "", "，回头一起讨论"],
        "vobj": ["重新核了一遍", "先看了一遍", "又对了一次", "又核了一遍", "补了个说明",
                 "合进去了", "提交财务了", "加了个备注", "补了张发票", "先记下了"],
        "vobj2": ["还没人认领", "今天必须结", "有点麻烦", "先放一放", "等你有空再说",
                  "已经核完了", "不太满意", "要重新评估"],
        "vact": ["得", "要", "还得", "准备"],
        "vactt": ["下午要", "明天得", "月结前必须"],
        "pred": ["有点问题", "还在核", "已经核完了", "比较慢", "不太满意", "还没批",
                 "今天能搞定", "要先冻结"],
        "vpast": ["核了一下", "看了一遍", "对了一下", "弄了半天", "动了动",
                  "优化了一下", "梳理了一遍", "从头看了一遍"],
        "vpre": ["备份一下", "看一眼合同", "问一下财务", "确认一下税率", "把凭证收齐",
                 "跟审计对一下"],
        "attrib": ["月度", "季度", "分公司", "这个项目", "新的", "我们组"],
    },
}

CS_DOMAINS["campus"] = {
    "label": "校园/学术",
    "nouns": ["paper", "thesis", "abstract", "reference", "citation", "journal", "conference",
              "review", "deadline", "proposal", "grant", "scholarship", "seminar", "lecture",
              "course", "credit", "GPA", "transcript", "advisor", "supervisor", "defense",
              "experiment", "hypothesis", "dataset", "baseline", "ablation", "benchmark",
              "preprint", "poster", "workshop", "tutorial", "syllabus", "assignment", "quiz",
              "midterm", "final", "lab", "tutor", "enrollment", "submission", "revision",
              "appendix", "figure", "footnote", "bibliography", "plagiarism", "proposal",
              "lecture", "seminar", "thesis"],
    "verbs": ["submit", "revise", "cite", "publish", "review", "present", "enroll",
              "graduate", "supervise", "defend", "experiment", "annotate", "collect",
              "analyze", "draft", "register", "withdraw", "apply", "attend", "rehearse"],
    "templates": [
        "这个 {N} 我今晚再改一遍，明天要交。",
        "帮我看下这篇 {N} 的结构，逻辑有点散。",
        "{N} 这块我们组之前做过，可以复用。",
        "刚才那个 {N} 已经提交了，你查收一下。",
        "我先 {V} 一版看看，导师说还要改。",
        "组会之前记得把 {N} 打印出来，人手一份。",
        "这个 {N} 的截止时间提前了一周。",
        "把 {N} 的格式按模板调一遍。",
        "{N} 的问题我怀疑是数据标注有误。",
        "你那边 {N} 什么时候能给我，组会要汇报。",
        "别急着 {V}，先把相关工作看完。",
        "我已经把 {N} 上传到系统了，等审核。",
        "这个 {N} 的结论跟上次实验对不上。",
        "这周能 {V} 完吗，答辩就在下个月。",
        "{N} 我先不投了，等结果再补实验。",
        "记得在 {V} 之前把引用格式统一。",
        "他昨天把 {N} 的图放错了，赶紧换掉。",
        "把 {N} 加到组会日程里，每周讲一次。",
        "这个 {N} 的页数超了，得删两页。",
        "周末别 {V}，图书馆闭馆。",
        "{N} 这个方向我看了几篇，先复现一下。",
        "如果 {N} 的基线不升，就得换方法。",
        "我建议先 {V} 小规模实验，再全量跑。",
        "{N} 的评审意见回来了，一共六条。",
        "这个 {N} 我讲两句，大家补充。",
        "你先 {V}，我这边同时看代码。",
        "把 {N} 的图注改成中文，评委看得懂。",
        "这周先把 {N} 的初稿投出去，下周再修。",
        "{N} 要是被拒了，就换期刊再投。",
        "我今天主要就在改 {N} 的引言。",
        "组会之后第一时间 {V}，别拖着。",
        "{N} 里面还有好多引用没核对，慢慢来。",
        "你刚才 {V} 的时候是不是漏了附录。",
        "这个 {N} 只用了一组数据，审稿人会问。",
        "给我半小时，我把 {N} 的结论整理出来。",
        "明天上午一起 {V}，线上开就行。",
        "{N} 的字体按会议要求调成十磅。",
        "我把 {N} 拆成两篇写，投不同的会。",
        "这个 {N} 影响不大，但格式要规范。",
        "等 {N} 录用了再写感谢页。",
        "{N} 先投个普通会议，后面再扩期刊。",
        "别在截止前一天 {V}，系统会崩。",
        "这个 {N} 的摘要写得太长了，压缩一下。",
        "帮忙确认一下 {N} 有没有匿名化。",
        "{N} 我早上已经投过了，回执收到没。",
        "现在 {V} 一次要跑两天，时间不够。",
        "这个 {N} 跟老师确认过吗，别自己定。",
        "先把 {N} 的补充材料备好，别被追着要。",
        "{N} 那个表格编号乱了，重新排一下。",
        "我下午想 {V}，有意见现在提。",
        "这个 {N} 的行距不对，按模板来。",
        "你们谁有空把 {N} 读一遍，给点意见。",
        "{N} 改了记得通知合作者，别默默替换。",
        "我先 {V} 个提纲，通过了再写正文。",
        "这个 {N} 挺简单的，一晚上能写完。",
        "昨天 {V} 之后实验跑偏了，得重来。",
        "{N} 那边我不熟，你直接找师兄。",
        "等会儿我 {V} 完再回你消息，别急。",
        "这个 {N} 的模板在学校系统里下载。",
        "先把 {N} 跑通，创新点以后再说。",
        "{N} 的复现笔记整理好了，发你邮箱。",
        "今晚必须 {V} 完，明天要见导师。",
        "这个 {N} 能不能先跳过，不影响主线。",
        "记得把 {N} 里的批注删掉再提交。",
        "我这边 {V} 没问题，你那边写得怎么样。",
        "{N} 交完之后记得在群里说一声。",
        "这个 {N} 是历史遗留问题，一时半会改不动。",
        "先把 {N} 的实验日志保存好，方便追溯。",
        "{N} 的开销我看了，一张卡跑不动。",
        "你先别改，等我把 {N} 的结论想清楚。",
        "这个 {N} 在答辩上不太好讲。",
        "待会儿一起 {V}，我开着屏幕共享。",
        "{N} 的问题已经记到组会记录里了，别忘记。",
        "这个 {N} 我昨天刚改过，问题不大。",
        "上午先 {V}，下午再写综述。",
        "{N} 这次改动挺多的，校对仔细点。",
        "这是最后一次 {V}，再出问题就延期毕业。",
        "我觉得这个 {N} 可以不做，意义不大。",
        "{N} 的模板更新了，记得下载。",
        "别自己画图，直接用现成的 {N} 就行。",
        "这个 {N} 我帮你看过了，问题在第三段。",
        "{N} 的原始数据我发你了，你自己跑。",
        "明天把 {N} 的旧版本删掉，太占空间。",
        "你先 {V} 一版，我拿去找老师改。",
        "这个 {N} 的格式要求还没公告，别照着写。",
        "{N} 那块我先挂着，等算力空出来再动。",
        "今天不顺，{N} 改了三遍还没通过。",
        "记得 {V} 之前先备份原始数据。",
        "这个 {N} 的提醒设好，别错过提交时间。",
        "我看 {N} 下个月能出结果，别催太紧。",
        "{N} 已经提交了，有问题先撤稿再改。",
        "帮忙看下这个 {N}，我总觉得逻辑不通。",
        "这个 {N} 的改动我拆成了三次修改。",
        "明天早上先 {V}，搞定再吃早饭。",
        "{N} 的讨论部分我写了一半，后面你来补。",
        "这个 {N} 只在组内讲，别外传。",
        "你把 {N} 的链接发我，我瞅一眼。",
        "这版 {N} 定稿就先冻结，别再改结构。",
        "我一般不在晚上 {V}，脑子不清醒。",
        "这个 {N} 留着当备份吧，先不删。",
    ],
    "pools": {
        "ctx": ["今天上午", "今天下午", "昨天", "这周", "组会之前", "交稿之前", "月底之前", "下周"],
        "tail": ["，别急着提交", "，等老师回复再说", "，先别告诉同门", "，明天再说", "，我再看一眼", "", "，回头一起讨论"],
        "vobj": ["重新写了一遍", "先看了一遍", "又测了一次", "改到一半了", "补了段说明",
                 "合进去了", "传上去了", "加了个脚注", "补了个实验", "先记下了"],
        "vobj2": ["还没人看", "今天必须交", "有点麻烦", "先放一放", "等你有空再说",
                  "已经改完了", "不太满意", "要重新评估"],
        "vact": ["得", "要", "还得", "准备"],
        "vactt": ["下午要", "明天得", "交稿前必须"],
        "pred": ["有点问题", "还在改", "已经改完了", "比较慢", "不太满意", "还没通过",
                 "今天能搞定", "要先撤稿"],
        "vpast": ["改了一下", "看了一遍", "测了一下", "弄了半天", "动了动",
                  "优化了一下", "梳理了一遍", "从头看了一遍"],
        "vpre": ["备份一下", "看一眼模板", "问一下师兄", "确认一下格式", "把数据备份好",
                 "跟老师对一下"],
        "attrib": ["这个课题", "我们组", "实验室", "新版", "上一篇", "会议"],
    },
}

CS_DOMAINS["health"] = {
    "label": "医疗/健康",
    "nouns": ["MRI", "CT", "ultrasound", "biopsy", "diagnosis", "symptom", "prescription",
              "dosage", "vaccine", "allergy", "surgery", "recovery", "appointment", "clinic",
              "hospital", "insurance", "record", "BMI", "cholesterol", "diabetes",
              "inflammation", "infection", "therapy", "rehab", "screening", "checkup", "ECG",
              "patient", "physician", "pharmacy", "referral", "ward", "nurse", "injection",
              "fever", "cough", "fracture", "tumor", "exercise", "report", "chart", "pill",
              "examination", "consultation", "emergency", "ambulance", "cost", "fever",
              "allergy", "dosage"],
    "verbs": ["prescribe", "diagnose", "treat", "recover", "vaccinate", "examine", "admit",
              "discharge", "refer", "test", "scan", "inject", "observe", "rest", "schedule",
              "monitor", "check", "rehab", "operate", "consult"],
    "templates": [
        "这个 {N} 我下午去医院再看一下。",
        "帮我看看这份 {N} 的数据，有几项偏高。",
        "{N} 这块医生说要观察两周。",
        "刚才那个 {N} 已经预约上了，下周二。",
        "我先 {V} 一下，结果出来告诉你。",
        "复诊之前记得把 {N} 的单子带上。",
        "这个 {N} 的指标比上次好了一点。",
        "把 {N} 的结果拍照发我一份。",
        "{N} 的问题不大，注意休息就行。",
        "你那边 {N} 什么时候能出来，医生等着看。",
        "别急着 {V}，先听听医生的意见。",
        "我已经把 {N} 的预约改到上午了。",
        "这个 {N} 的结论跟上次不太一样。",
        "今天能 {V} 完吗，明天要出差。",
        "{N} 我先不做了，等复查再说。",
        "记得在 {V} 之前空腹，别吃东西。",
        "他昨天把 {N} 的片子拿错了，白跑一趟。",
        "把 {N} 加到健康档案里，以后好对比。",
        "这个 {N} 的费用医保能报一部分。",
        "周末别 {V}，门诊不上班。",
        "{N} 这个方向我查了不少资料，先保守治疗。",
        "如果 {N} 一直不降，就得换药。",
        "我建议先 {V} 一个小项目，看看情况。",
        "{N} 的结果昨天出来了，基本正常。",
        "这个 {N} 我说两句，大家注意身体。",
        "你先 {V}，我这边同时挂号。",
        "把 {N} 的数值记下来，每次复诊对比。",
        "这周先把 {N} 查完，下周再看专家。",
        "{N} 要是再不舒服，就直接去急诊。",
        "我今天主要就是在等 {N} 的报告。",
        "检查完第一时间 {V} 一下，别拖着。",
        "{N} 里面还有几项没查，慢慢排队吧。",
        "你刚才 {V} 的时候是不是没空腹。",
        "这个 {N} 只在夜间门诊能做。",
        "给我十分钟，我把 {N} 的单子找出来。",
        "明天上午一起 {V}，我陪你去。",
        "{N} 的说明书写得太复杂了，看不懂。",
        "我把 {N} 分两次做，一次做不完。",
        "这个 {N} 影响不大，但最好定期复查。",
        "等 {N} 结果出来再决定要不要住院。",
        "{N} 先做基础项，特殊项以后再说。",
        "别在节假日 {V}，排队要排一整天。",
        "这个 {N} 的参考范围在报告第二页。",
        "帮忙确认一下 {N} 需不需要预约。",
        "{N} 我早上已经做过了，结果下周出。",
        "现在 {V} 一次要排半天队，太耗时。",
        "这个 {N} 跟医生确认过吗，别自己加量。",
        "先把 {N} 的医保信息登记好，别白跑。",
        "{N} 那个报告单没盖章，得重新打。",
        "我下午还要 {V}，有意见现在提。",
        "这个 {N} 的数值偏高，得复查一次。",
        "你们谁有空陪我把 {N} 看一下，我不太放心。",
        "{N} 改了记得跟医生说一声，别自己停。",
        "我先 {V} 个基础项目，通过了再深入查。",
        "这个 {N} 挺简单的，十分钟能做完。",
        "昨天 {V} 之后有点头晕，得问下医生。",
        "{N} 那边我不熟，你直接问护士站。",
        "等我 {V} 完再给你回消息。",
        "这个 {N} 的预约在手机上就能改。",
        "先把 {N} 查清楚，治疗方案以后再说。",
        "{N} 的检查单我整理好了，放你包里。",
        "今晚必须 {V} 完，明天要见专家。",
        "这个 {N} 能不能先不做，观察一段时间。",
        "记得把 {N} 的旧报告带上，医生要对比。",
        "我这边 {V} 没问题，你那边检查了吗。",
        "{N} 出结果之后记得告诉家里一声。",
        "这个 {N} 是慢性问题，一时半会好不了。",
        "先把 {N} 的用药记录记下来，方便复诊。",
        "{N} 的费用我看了，比去年涨了不少。",
        "你先别改，等我把 {N} 的结论问清楚。",
        "这个 {N} 在社区医院也能做。",
        "待会儿一起 {V}，我开车接你。",
        "{N} 的问题已经记到日历里了，别忘记。",
        "这个 {N} 我上个月刚做过，应该没问题。",
        "上午先 {V}，下午再拿药。",
        "{N} 这次指标波动挺大的，复查仔细点。",
        "这是最后一次 {V}，再不行就换医院。",
        "我觉得这个 {N} 可以先不做，意义不大。",
        "{N} 的预约方式换了，记得更新。",
        "别自己上网查，直接问 {N} 的医生就行。",
        "这个 {N} 我帮你看过了，问题不大。",
        "{N} 的原始报告我拍照发你了，你自己看。",
        "明天把 {N} 的旧单据整理一下，别乱放。",
        "你先 {V} 一版检查，我拿给医生看。",
        "这个 {N} 的收费标准还没公布，别照着算。",
        "{N} 那块我先挂着，等医保下来再动。",
        "今天不顺，{N} 约了三次都没约上。",
        "记得 {V} 之前先喝点水，别空腹太久。",
        "这个 {N} 的提醒设好，别错过复诊时间。",
        "我看 {N} 下周三能出结果，别太着急。",
        "{N} 已经做完了，有问题再挂号问医生。",
        "帮忙看下这个 {N}，我总觉得数值不对。",
        "这个 {N} 的流程我拆成了三次检查。",
        "明天早上先 {V}，查完再吃早饭。",
        "{N} 的说明我写了一半，剩下的你来补。",
        "这个 {N} 只在专科门诊做，别跑错地方。",
        "你把 {N} 的地址发我，我导航过去。",
        "这版 {N} 做完就先停，别再乱加药。",
        "我一般不在晚上 {V}，急诊太折腾。",
        "这个 {N} 留着当参考吧，先不扔。",
    ],
    "pools": {
        "ctx": ["今天上午", "今天下午", "昨天", "这周", "复诊之前", "挂号之后", "月底之前", "早上空腹"],
        "tail": ["，别急着吃药", "，等结果出来再说", "，先别告诉家里", "，明天再说", "，我再看一眼", "", "，回头一起讨论"],
        "vobj": ["重新查了一遍", "先看了一遍", "又测了一次", "又看了一遍", "补了一项",
                 "约上了", "提交医保了", "加了个备注", "补了份报告", "先记下了"],
        "vobj2": ["还没人看", "今天必须查", "有点麻烦", "先放一放", "等你有空再说",
                  "已经查完了", "不太理想", "要重新评估"],
        "vact": ["得", "要", "还得", "准备"],
        "vactt": ["下午要", "明天得", "复诊前必须"],
        "pred": ["有点问题", "还在查", "已经查完了", "比较慢", "不太理想", "还没出结果",
                 "今天能拿到", "要先停药"],
        "vpast": ["查了一下", "看了一遍", "问了一下", "折腾了半天", "动了动",
                  "调整了一下", "梳理了一遍", "从头看了一遍"],
        "vpre": ["备份一下", "看一眼报告", "问一下护士", "确认一下科室", "把医保卡带上",
                 "跟医生对一下"],
        "attrib": ["社区医院", "三甲医院", "上次", "这个月", "新的", "我们家"],
    },
}

CS_DOMAINS["life"] = {
    "label": "出行/生活",
    "nouns": ["GPS", "map", "route", "traffic", "flight", "boarding", "check-in", "hotel",
              "Airbnb", "taxi", "subway", "ticket", "passport", "visa", "luggage", "delay",
              "transfer", "booking", "cancellation", "refund", "parking", "ETC", "toll",
              "rental", "charger", "navigation", "weather", "forecast", "delivery", "takeout",
              "grocery", "supermarket", "membership", "points", "wallet", "queue",
              "reservation", "coupon", "discount", "mileage", "loyalty", "shuttle", "bike",
              "ferry", "entrance", "exit", "station", "airport", "booking", "visa"],
    "verbs": ["book", "cancel", "board", "transfer", "navigate", "recharge", "reserve",
              "park", "charge", "return", "refund", "renew", "scan", "rent", "drive", "order",
              "deliver", "retrieve", "explore", "depart"],
    "templates": [
        "这个 {N} 我下午再确认一下，别到时候出岔子。",
        "帮我看看这个 {N} 的路线，是不是绕远了。",
        "{N} 这块我们先按原计划走，暂时不改。",
        "刚才那个 {N} 已经订好了，你看下短信。",
        "我先 {V} 一下，确认了再出发。",
        "出门之前记得把 {N} 检查一遍，别落下东西。",
        "这个 {N} 的价格比上周贵了不少。",
        "把 {N} 的截图发我，我存一下。",
        "{N} 的问题我怀疑是信号太差。",
        "你那边 {N} 什么时候能到，我在门口等。",
        "别急着 {V}，先看看天气和路况。",
        "我已经把 {N} 改签了，多花了二十块。",
        "这个 {N} 的时间跟行程冲突了。",
        "今晚能 {V} 完吗，明天一早要走。",
        "{N} 我先不弄了，等周末再说。",
        "记得在 {V} 之前把充电宝带上。",
        "他昨天把 {N} 弄丢了，折腾一下午。",
        "把 {N} 加到出行清单里，别再忘。",
        "这个 {N} 的座位不太好，靠过道。",
        "节假日别 {V}，排队能排两小时。",
        "{N} 这个方向我走过几次，路况还行。",
        "如果 {N} 延误超过两小时就改签。",
        "我建议先 {V} 一小段试试，别一下全订。",
        "{N} 的通知昨天发过来了，你看下。",
        "这个 {N} 我说两句，大家注意时间。",
        "你先 {V}，我这边同时收拾行李。",
        "把 {N} 的提醒设好，别误了时间。",
        "这周先把 {N} 处理好，下周再出门。",
        "{N} 要是再堵下去，我们就换条路。",
        "我今天主要就是在弄这个 {N}。",
        "到站后第一时间 {V} 一下，报个平安。",
        "{N} 里面还有几个细节没确认，慢慢来。",
        "你刚才 {V} 的时候是不是走错出口了。",
        "这个 {N} 只在周末开放，平时关了。",
        "给我十分钟，我把 {N} 再核对一遍。",
        "明天上午一起 {V}，我在楼下等你。",
        "{N} 的字太小了，老年人看不清。",
        "我把 {N} 拆成两段，中间休息一下。",
        "这个 {N} 影响不大，但体验一般。",
        "等 {N} 确认了再付款。",
        "{N} 先订一晚，到了再看情况。",
        "别在高峰期 {V}，堵在路上动不了。",
        "这个 {N} 的说明太含糊了，看不懂。",
        "帮忙确认一下 {N} 有没有包含早餐。",
        "{N} 我早上已经订过了，你查一下。",
        "现在 {V} 一次要排很久，太麻烦。",
        "这个 {N} 跟客服确认过吗，别自己改。",
        "先把 {N} 的取消政策看清楚，别退不了。",
        "{N} 那个二维码刷不出来，换一个通道。",
        "我下午就 {V}，有意见现在提。",
        "这个 {N} 的评价褒贬不一，得再看看。",
        "你们谁有空把 {N} 确认一眼，我不太放心。",
        "{N} 改了记得通知同伴一声，别自己走。",
        "我先 {V} 个草稿行程，通过了再付款。",
        "这个 {N} 挺方便的，扫码就能用。",
        "昨天 {V} 之后路线变了，得重新规划。",
        "{N} 那边我不熟，你直接问前台。",
        "等会儿我 {V} 完再给你发消息。",
        "这个 {N} 的信息在软件里能改。",
        "先把 {N} 定下来，细节以后再说。",
        "{N} 的订单我截图了，发你微信。",
        "今晚必须 {V} 完，明天一早出发。",
        "这个 {N} 能不能先不订，到现场再说。",
        "记得把 {N} 的老订单退掉，别重复扣款。",
        "我这边 {V} 没问题，你那边订好了吗。",
        "{N} 安排好之后记得在群里说一声。",
        "这个 {N} 是旺季，价格一时半会降不下来。",
        "先把 {N} 的备用方案想好，免得临时抓瞎。",
        "{N} 的花费我看了，比预算高了两百。",
        "你先别改，等我把 {N} 的情况问清楚。",
        "这个 {N} 在高峰期根本用不了。",
        "待会儿一起 {V}，我开车过去接你。",
        "{N} 的问题已经记到备忘录里了，别忘记。",
        "这个 {N} 我上个月刚弄过，应该没问题。",
        "上午先 {V}，下午再逛景点。",
        "{N} 这次改动挺大的，确认仔细点。",
        "这是最后一次 {V}，再出问题就取消行程。",
        "我觉得这个 {N} 可以先不弄，意义不大。",
        "{N} 的规则换了，记得更新。",
        "别自己找路，直接用现成的 {N} 就行。",
        "这个 {N} 我帮你看过了，应该没事。",
        "{N} 的订单我截图发你了，你自己看。",
        "明天把 {N} 的旧记录删掉，太占空间。",
        "你先 {V} 一版行程，我拿给大家确认。",
        "这个 {N} 的收费标准还没更新，别照着算。",
        "{N} 那块我先挂着，等确定了再动。",
        "今天不顺，{N} 弄了三次还没弄好。",
        "记得 {V} 之前先跟同伴说一声。",
        "这个 {N} 的提醒设好，别错过时间。",
        "我看 {N} 下周能便宜一点，别急着订。",
        "{N} 已经订好了，有问题先取消再改。",
        "帮忙看下这个 {N}，我总觉得不太对。",
        "这个 {N} 的行程我拆成了两段。",
        "明天出发前先 {V}，弄完再吃早饭。",
        "{N} 的说明我写了一半，后面麻烦你补。",
        "这个 {N} 只在本地能用，出省就不行。",
        "你把 {N} 的位置发我，我导航过去。",
        "这版 {N} 定好就先冻结，别再改时间。",
        "我一般不在晚上 {V}，路上不安全。",
        "这个 {N} 留着当备用吧，先不用。",
    ],
    "pools": {
        "ctx": ["今天上午", "今天下午", "昨天", "这周末", "出发之前", "放假的时候", "月底之前", "早上出门前"],
        "tail": ["，别急着出发", "，等确认了再说", "，先别告诉同伴", "，明天再说", "，我再看一眼", "", "，回头一起讨论"],
        "vobj": ["重新查了一遍", "先看了一遍", "又确认了一次", "又订了一遍", "加了个备注",
                 "订好了", "付款了", "加了个备注", "补了份材料", "先记下了"],
        "vobj2": ["还没人确认", "今天必须定", "有点麻烦", "先放一放", "等你有空再说",
                  "已经订好了", "不太满意", "要重新评估"],
        "vact": ["得", "要", "还得", "准备"],
        "vactt": ["下午要", "明天得", "出发前必须"],
        "pred": ["有点问题", "还在等", "已经订好了", "比较慢", "不太满意", "还没确认",
                 "今天能弄好", "要先取消"],
        "vpast": ["查了一下", "看了一遍", "问了一下", "折腾了半天", "改了改",
                  "调整了一下", "梳理了一遍", "从头看了一遍"],
        "vpre": ["查一下天气", "看一眼订单", "问一下前台", "确认一下时间", "把证件带上",
                 "跟同伴对一下"],
        "attrib": ["出发前", "周末", "这次", "新版本", "那家", "我们"],
    },
}


# --------------------------------------------------------------------------------------
# cs gates + programmatic composer
# --------------------------------------------------------------------------------------
EN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'-]*")
CS_ALLOWED_RE = re.compile(r"^[\u4e00-\u9fff\uf900-\ufaff0-9A-Za-z '\-，。！？：；、（）“”《》…·]+$")
CS_BAD_RE = re.compile(r"[，。！？：；]{2,}")
TERM_OK_RE = re.compile(r"^[A-Za-z][A-Za-z '-]*$")

GENERIC_POOLS["vstate"] = ["还没人看", "今天必须搞定", "有点麻烦", "先放一放",
                           "已经改完了", "不太稳定", "要重新评估"]

# (frame, slot kind).  {ctx}/{subj}/{tail}/{...} are plain Chinese slots from the pools.
CS_FRAMES = [
    # (frame, slot kind, sampling weight).  Short end-position frames fail the 5%-35% latin
    # ratio gate (too little Chinese), so the end frames carry an explicit Chinese clause.
    ("{ctx}，{subj}把 {N} {vobj}。", "N", 1),              # english in the middle
    ("{subj}昨天{vpast} {N}{tail}。", "N", 1),              # english in the middle
    ("{attrib}的 {N} {pred}。", "N", 1),                    # english in the middle
    ("{N} 这块{vstate}。", "N", 1),                         # english at sentence start
    ("{subj}先{vpre}，{N} 待会儿再说。", "N", 2),            # english in the middle
    ("{ctx}{subj}{vact} {V}{tail}。", "V", 1),              # english in the middle
    ("{subj}{vactt} {V}{tail}。", "V", 1),                  # english in the middle
    ("{V} 之前{subj}先{vpre}{tail}。", "V", 1),              # english at sentence start
    ("{ctx}，{subj}{vact}把剩下的都弄完再 {V}。", "V", 2),    # english at sentence end
    ("{subj}先{vpre}，其他的事等明天再 {V}。", "V", 2),      # english at sentence end
    ("{ctx}，{subj}打算晚点再处理 {N}。", "N", 2),           # english at sentence end
]


def hanzi_count(s):
    return len(HANZI_RE.findall(s))


def latin_ratio(s):
    nospace = re.sub(r"\s+", "", s)
    latin = sum(1 for c in nospace if c.isascii() and c.isalpha())
    return latin / max(1, len(nospace))


def english_position(s):
    ms = list(EN_WORD_RE.finditer(s))
    if not ms:
        return "none"
    head, tail = s[:ms[0].start()], s[ms[-1].end():]
    head_zh = hanzi_count(head) > 0
    tail_zh = hanzi_count(tail) > 0
    if not head_zh and tail_zh:
        return "start"
    if head_zh and not tail_zh:
        return "end"
    if not head_zh and not tail_zh:
        return "whole"
    return "mid"


def cs_gate(text, term):
    """Hard gates for one code-switch sentence (returns reason or None)."""
    if not text.endswith(("。", "！", "？")):
        return "punct"
    if not CS_ALLOWED_RE.match(text):
        return "charset"
    if CS_BAD_RE.search(text):
        return "dup-punct"
    if text.count(term) != 1:
        return "term"
    stripped = text.replace(term, " ")
    if re.search(r"[A-Za-z]", stripped):          # unwanted extra english
        return "extra-en"
    h = hanzi_count(text)
    if not (6 <= h <= 45):
        return "hanzi"
    r = latin_ratio(text)
    if not (0.05 <= r <= 0.35):
        return "ratio"
    if "  " in text:
        return "spaces"
    return None


def _fill_frame(rng, frame, pools):
    text = frame
    for slot in re.findall(r"\{([A-Za-z]+)\}", frame):
        text = text.replace("{" + slot + "}", rng.choice(pools[slot]))
    return text


# --------------------------------------------------------------------------------------
# cs, density-layered: 1400 single-term + 1400 dual-term + 1200 triple-term = 4000
#
# Why the rebuild: the first cs version carried ~1 english term per sentence, but the
# project's acceptance golden sentence ("帮我 check 一下 latency，如果超过两百毫秒就先回滚。")
# has two, and G3 measures english-word recall on multi-term sentences.  A model that only
# ever saw one term per sentence cannot pass that, so the bucket now has a term-density ladder.
#
# Gates (the old "latin character ratio 5%-35%" gate is replaced - it is incompatible with
# 2-3 terms per sentence, and it was never the physically meaningful number):
#   (a) 6-45 hanzi
#   (b) exactly 1/2/3 distinct english terms, each >=2 letters, no repeat inside a sentence
#   (c) multi-term sentences: every chinese run *between* terms >=4 hanzi, and a non-empty
#       head/tail chinese run >=4 hanzi (no "中文词 英 中文词 英" machine gun).  A term may
#       sit at the very start/end of the sentence - required by the position gate (e).
#   (d) phoneme-level english share <=40%:  sum(len(g2p(term))) / len(g2p(sentence)),
#       both measured through the *same* zh.ZHG2P(en_callable=...) the teacher will use
#   (e) english at sentence start / middle / end, each >=15% of the 4000 rows
#   (f) 3-gram minhash dedupe J=0.9 (template renders differ only by terms, see
#       --cs-dedup-thresh; residual pairs are re-checked with exact Jaccard)
#   (g) full-bucket G2P OOV == 0 with en_callable on
# --------------------------------------------------------------------------------------
CS_MULTI_FRAMES = {
    2: [
        "今天上午先看 {N1}，下午再一起看 {N2}。",
        "{N1} 我今天上午看过了，{N2} 下午再一起看。",
        "下午先把 {N1} 先放一放，{N2} 明天再说。",
        "这件小事 {N1} 就先放着，{N2} 明天再一起看。",
        "今天上午把 {N1} 都弄完了，{N2} 还得再看看。",
        "{N1} 的事已经弄完了，{N2} 明天再一起看。",
        "我上午先看 {N1} 一遍，下午再研究 {N2}。",
        "今天下午把 {N1} 弄完就行，{N2} 明天再补上。",
        "{N1} 今天先不看了，{N2} 明天再一起看。",
        "今天早上先把 {N1} 过了一遍，{N2} 还没来得及看。",
        "刚才说到 {N1}，那我们顺便也看一下 {N2}。",
        "今天要是 {N1} 有问题的话，{N2} 明天就得重新弄。",
        "上午先看 {N1} 的风险，下午再一起看 {N2} 的影响有多大。",
        "我们今天把 {N1} 的事先定下来，{N2} 下午再一起过。",
        "开会之前把 {N1} 仔细看完，{N2} 会后再一起过。",
        "{N1} 今天先放一放，{N2} 我们下午再一起看。",
        "我上午先把 {N1} 看完了，下午再一起看 {N2}。",
        "今天先把 {N1} 就先放一放，明天再一起看 {N2}。",
        "下午先看 {N1}，明天再一起看 {N2}。",
        "{N1} 我已经看过了，明天再仔细看 {N2}。",
    ],
    3: [
        "{N1} 上午先过一遍，{N2} 下午再看看，{N3} 明天再说。",
        "今天上午先看 {N1}，下午再把 {N2} 重新过一遍，{N3} 明天再说。",
        "我上午把 {N1} 弄完了，下午再把 {N2} 重新弄一遍，{N3} 明天一起弄。",
        "上午先看 {N1}，下午再把 {N2} 弄完再说，{N3} 等有空再说。",
        "{N1} 已经看过了，{N2} 下午一起看，{N3} 明天再说。",
        "今天先把 {N1} 就先放一放，{N2} 也先别动，{N3} 明天再说。",
        "{N1} 今天先放着，{N2} 明天再一起看，{N3} 后天再说。",
        "今天上午看 {N1} 的时候，顺便也把 {N2} 看了，然后 {N3} 下午再一起过。",
        "这周先把 {N1} 弄完再说，{N2} 下周再看，{N3} 月底之前再定。",
        "{N1} 我已经看过了，{N2} 你下午看一下，{N3} 明天再说。",
        "今天下午把 {N1} 先弄完再说，{N2} 明天上午再对一遍，{N3} 月底之前必须定。",
        "今天上午把 {N1} 看完了以后，{N2} 还没开始动，{N3} 明天再说。",
        "上午先过 {N1}，下午再看 {N2}，明天再一起看 {N3}。",
        "今天先看 {N1}，下午再看 {N2}，明天再一起过 {N3}。",
        "{N1} 今天先放着，{N2} 明天再看，后天再一起看 {N3}。",
        "我们先看 {N1}，再看一下 {N2}，明天再仔细看 {N3}。",
    ],
}
# 1400 / 1400 / 1200.  sinlge-term rows can only be start/mid (the hand-written templates
# almost never end on the term), so dual/triple carry the end coverage.
CS_LAYERS = ((1, 1400), (2, 1400), (3, 1200))
CS_POS_QUOTA = {
    1: {"start": 320, "mid": 1080, "end": 0},
    2: {"start": 300, "mid": 600, "end": 500},
    3: {"start": 260, "mid": 480, "end": 460},
}


class _Phoner:
    """Everything that needs the real G2P frontend: cached sentence phonemes, per-term
    english phoneme length, and the phoneme-level english share."""

    def __init__(self):
        self.en = make_en_callable()
        self.zh = make_zh_g2p(self.en)      # zh frontend + en_callable: the cs teacher path
        self._term_len = {}
        self._ps = {}

    def term_len(self, term):
        if term not in self._term_len:
            try:
                self._term_len[term] = len(self.en(term).replace(" ", ""))
            except Exception:
                self._term_len[term] = None
        return self._term_len[term]

    def ps(self, text):
        if text not in self._ps:
            try:
                self._ps[text] = self.zh(text)
            except Exception:
                self._ps[text] = None
        return self._ps[text]

    def en_ratio(self, text, terms):
        ps = self.ps(text)
        if not ps:
            return None
        total = len(ps.replace(" ", ""))
        en = sum((self.term_len(t) or 0) for t, _, _ in terms)
        if total <= 0:
            return None
        return en / total


def find_cs_terms(text, pool):
    """Longest-match, non-overlapping english term spans inside `text`."""
    ordered = sorted(pool, key=len, reverse=True)
    spans, i, n = [], 0, len(text)
    while i < n:
        if not (text[i].isascii() and text[i].isalpha()):
            i += 1
            continue
        hit = None
        for t in ordered:
            if text.startswith(t, i):
                before = text[i - 1] if i > 0 else " "
                after = text[i + len(t)] if i + len(t) < n else " "
                if not before.isalpha() and not after.isalpha():
                    hit = t
                    break
        if hit:
            spans.append((hit, i, i + len(hit)))
            i += len(hit)
        else:
            i += 1
    return spans


def english_position_terms(text, terms):
    if not terms:
        return "none"
    head, tail = text[:terms[0][1]], text[terms[-1][2]:]
    hh, tt = hanzi_count(head) > 0, hanzi_count(tail) > 0
    if not hh:
        return "start"
    if not tt:
        return "end"
    return "mid"


def _frame_position(frame):
    dummy = frame.replace("{N1}", "AAA").replace("{N2}", "AAA").replace("{N3}", "AAA")
    spans = [(m.group(), m.start(), m.end()) for m in re.finditer("AAA", dummy)]
    return english_position_terms(dummy, spans)


def cs_common_gate(text, terms, layer):
    """Hard gates (a)(b)(c); returns a reason string or None. (d) needs G2P, done separately."""
    if not text.endswith(("。", "！", "？")):
        return "punct"
    if not CS_ALLOWED_RE.match(text):
        return "charset"
    if CS_BAD_RE.search(text):
        return "dup-punct"
    if "  " in text:
        return "spaces"
    if len(terms) != layer:
        return "term-count"
    if any(len(re.findall(r"[A-Za-z]", t)) < 2 for t, _, _ in terms):
        return "short-term"
    if len({t.lower() for t, _, _ in terms}) != layer:
        return "dup-term"
    masked = list(text)
    for _, a, b in terms:
        for k in range(a, b):
            masked[k] = " "
    if re.search(r"[A-Za-z]", "".join(masked)):
        return "extra-en"
    h = hanzi_count(text)
    if not (6 <= h <= 45):
        return "hanzi"
    if layer >= 2:
        segs, pos = [], 0
        for _, a, b in sorted(terms, key=lambda x: x[1]):
            segs.append(text[pos:a])
            pos = b
        segs.append(text[pos:])
        hz = [hanzi_count(x) for x in segs]
        if any(x < 4 for x in hz[1:-1]):
            return "seg-mid"
        if hz[0] and hz[0] < 4:
            return "seg-head"
        if hz[-1] and hz[-1] < 4:
            return "seg-tail"
    return None


def _single_pool(ph, log):
    """Layer 1: reuse the hand-written templates, at most 3 renders per template."""
    rows = []
    for dom in CS_DOMAINS:
        d = CS_DOMAINS[dom]
        pool = d["nouns"] + d["verbs"]
        r = random.Random(SEED + zlib.crc32(dom.encode()))
        for tpl in d["templates"]:
            kind = "N" if "{N}" in tpl else "V"
            cand = list(d["nouns"] if kind == "N" else d["verbs"])
            r.shuffle(cand)
            got = 0
            for term in cand:
                if got >= 3:
                    break
                text = tpl.replace("{" + kind + "}", term)
                terms = find_cs_terms(text, pool)
                if cs_common_gate(text, terms, 1):
                    continue
                ratio = ph.en_ratio(text, terms)
                if ratio is None or ratio > 0.40:
                    continue
                rows.append({"text": text, "src": f"tpl:{dom}", "kind": "tpl", "dom": dom,
                             "terms": terms, "ratio": ratio,
                             "pos": english_position_terms(text, terms)})
                got += 1
    return rows


def _multi_pool(ph, layer, quotas, frames_by_pos, seed, log):
    """Layers 2/3: programmatic compositions from the multi-term grammar frames."""
    rng = random.Random(seed)
    domains = list(CS_DOMAINS)
    need = {p: int(q * 1.7) + 30 for p, q in quotas.items()}
    rows, have = [], collections.Counter()
    attempts = 0
    t0 = time.time()
    while any(have[p] < need[p] for p in need) and attempts < 300000:
        attempts += 1
        dom = domains[attempts % len(domains)]
        d = CS_DOMAINS[dom]
        pos = rng.choice([p for p in need if have[p] < need[p]])
        frame = rng.choice(frames_by_pos[pos])
        picks = rng.sample(d["nouns"], layer)
        text = frame
        for i, t in enumerate(picks, 1):
            text = text.replace("{N%d}" % i, t)
        if "{" in text:
            continue
        terms = find_cs_terms(text, d["nouns"] + d["verbs"])
        if cs_common_gate(text, terms, layer):
            continue
        ratio = ph.en_ratio(text, terms)
        if ratio is None or ratio > 0.40:
            continue
        p = english_position_terms(text, terms)
        rows.append({"text": text, "src": f"prog:{dom}", "kind": "prog", "dom": dom,
                     "terms": terms, "ratio": ratio, "pos": p})
        have[p] += 1
    log(f"[cs] layer{layer} raw candidates: {len(rows)} in {attempts} attempts "
        f"({time.time()-t0:.0f}s, pos={dict(have)})")
    return rows


def _pick_layer(rows, layer, quotas, rng):
    """Draw the per-position quota; if one stratum is short, fill from the others."""
    out = []
    pools = {p: [r for r in rows if r["pos"] == p] for p in ("start", "mid", "end")}
    for p in pools:
        rng.shuffle(pools[p])
    for p, q in quotas.items():
        out.extend(pools[p][:q])
        pools[p] = pools[p][q:]
    want = sum(quotas.values())
    short = want - len(out)
    if short > 0:
        rest = [r for p in pools for r in pools[p]]
        rng.shuffle(rest)
        out.extend(rest[:short])
    if len(out) != want:
        raise SystemExit(f"[cs] layer {layer}: {len(out)} candidates, need {want}")
    return out


def build_cs(n=4000, seed=SEED, dedup_thresh=0.9, log=print):
    rng = random.Random(seed + 17)
    ph = _Phoner()
    log("[cs] G2P ready (en_callable on)")
    log("[cs] density ladder: " + ", ".join(f"{cnt} x {layer}-term" for layer, cnt in CS_LAYERS))
    frames_by_pos = {k: collections.defaultdict(list) for k in (2, 3)}
    for layer, frames in CS_MULTI_FRAMES.items():
        for f in frames:
            frames_by_pos[layer][_frame_position(f)].append(f)
    for layer in (2, 3):
        log(f"[cs] layer{layer} frames by position: "
            f"{ {p: len(v) for p, v in frames_by_pos[layer].items()} }")

    pools, spares = {}, []
    for layer, total in CS_LAYERS:
        if layer == 1:
            rows = _single_pool(ph, log)
        else:
            rows = _multi_pool(ph, layer, CS_POS_QUOTA[layer], frames_by_pos[layer],
                               seed + layer, log)
        rows, d = dedupe_minhash(rows, thresh=dedup_thresh, key=lambda r: r["text"])
        log(f"[cs] layer{layer} after 3-gram minhash(J={dedup_thresh}): {len(rows)} "
            f"(removed {d.dup})")
        pools[layer] = rows

    rows = []
    for layer, total in CS_LAYERS:
        picked = _pick_layer(pools[layer], layer, CS_POS_QUOTA[layer], rng)
        rows.extend(picked)
        used = {r["text"] for r in picked}
        spares.extend([r for r in pools[layer] if r["text"] not in used])
    if len(rows) != n:
        raise SystemExit(f"[cs] built {len(rows)} rows, need {n}")
    rng.shuffle(rows)

    # ---- invariants ----
    kinds = collections.Counter(len(r["terms"]) for r in rows)
    for layer, cnt in CS_LAYERS:
        if kinds[layer] != cnt:
            raise SystemExit(f"[cs] layer {layer}: {kinds[layer]} rows, need {cnt}")
    pos = collections.Counter(r["pos"] for r in rows)
    for p in ("start", "mid", "end"):
        if pos[p] < int(0.15 * n):
            raise SystemExit(f"[cs] position {p} only {pos[p]} rows (<15%)")
    if len({r["text"] for r in rows}) != n:
        raise SystemExit("[cs] exact duplicate rows")
    # single-term layer: 100 templates/domain x exactly <=3 renders each
    tpl_per_dom = collections.Counter(r["src"] for r in rows if r["kind"] == "tpl")
    for src, c in tpl_per_dom.items():
        if c > 300:
            raise SystemExit(f"[cs] {src} has {c} template rows (>300 = 100 x 3)")
    skel = collections.Counter()
    for r in rows:
        if r["kind"] != "tpl":
            continue
        t = r["text"]
        for term, _, _ in sorted(r["terms"], key=lambda x: -x[1]):
            t = t.replace(term, "{EN}", 1)
        skel[t] += 1
    if skel and max(skel.values()) > 3:
        raise SystemExit(f"[cs] template reused >3x: {skel.most_common(1)[0]}")
    ratios = [r["ratio"] for r in rows]
    lens = [hanzi_count(r["text"]) for r in rows]
    log(f"[cs] layer distribution: {dict(sorted(kinds.items()))}  (total {len(rows)})")
    log(f"[cs] hanzi length: {quantiles_line(lens)}")
    log(f"[cs] phoneme-level english share: min={min(ratios)*100:.1f}% "
        f"p50={sorted(ratios)[len(ratios)//2]*100:.1f}% "
        f"p95={sorted(ratios)[int(len(ratios)*.95)]*100:.1f}% "
        f"max={max(ratios)*100:.1f}%  (gate <=40%)")
    log(f"[cs] english position: {dict(pos)} "
        f"({ {p: round(100*v/n, 1) for p, v in pos.items()} } %)")
    log(f"[cs] term-count distribution: 1-term={kinds[1]} 2-term={kinds[2]} 3-term={kinds[3]}")
    log(f"[cs] single-layer template rows/domain: "
        f"{ {k.split(':')[1]: v for k, v in sorted(tpl_per_dom.items())} }, "
        f"max skeleton reuse={max(skel.values()) if skel else 0} (<=3), "
        f"distinct skeletons={len(skel)}")
    log(f"[cs] spares for OOV repair: {len(spares)}")
    return rows, ph, spares


# --------------------------------------------------------------------------------------
# G2P OOV gate (student vocab = Kokoro-82M-v1.1-zh, 171 symbols)
# --------------------------------------------------------------------------------------
def load_vocab():
    with open(CONFIG_ZH, encoding="utf-8") as f:
        vocab = json.load(f)["vocab"]
    assert len(vocab) == 171, f"student vocab must have 171 symbols, got {len(vocab)}"
    return vocab


def make_zh_g2p(en_callable=None):
    from misaki import zh
    g = zh.ZHG2P(version="1.1", unk="❓", en_callable=en_callable)
    return lambda text: g(text)[0]


def make_en_callable():
    """en_callable for the zh frontend: same misaki.en G2P the teacher uses, ❓ on OOD words
    so a silently dropped word becomes a visible OOV instead of disappearing."""
    from misaki import en, espeak
    fb = espeak.EspeakFallback(british=False)
    g = en.G2P(trf=False, british=False, fallback=fb, unk="❓")
    return lambda text: g(text)[0]


def make_en_g2p():
    from misaki import en, espeak
    fb = espeak.EspeakFallback(british=False)
    g = en.G2P(trf=False, british=False, fallback=fb, unk="❓")
    return lambda text: g(text)[0]


def g2p_ok(text, g2p, vocab):
    """Phonemise; None when the frontend raises (misaki tone_sandhi crashes on a few rare
    strings), returns nothing, or emits a symbol outside the student vocab."""
    try:
        ps = g2p(text)
    except Exception:
        return None
    if not ps:
        return None
    if any(c not in vocab for c in ps):
        return None
    return ps


def oov_scan(texts, g2p, vocab):
    bad = []
    for t in texts:
        if g2p_ok(t, g2p, vocab) is None:
            try:
                ps = g2p(t)
                oov = [c for c in ps if c not in vocab]
            except Exception as e:
                oov = [f"EXC:{type(e).__name__}"]
            bad.append((t, oov))
    return bad


def repair_and_assert(rows, spares, g2p, vocab, label, log, sample=200, rng=None):
    bad = oov_scan([r["text"] for r in rows], g2p, vocab)
    if bad:
        log(f"[{label}] OOV found in {len(bad)} sentences, first 3: "
            + " | ".join(f"{t!r}{o}" for t, o in bad[:3]))
        bset = set(t for t, _ in bad)
        clean = [r for r in rows if r["text"] not in bset]
        it = iter(spares)
        for r in it:
            if len(clean) >= len(rows):
                break
            if g2p_ok(r["text"], g2p, vocab) is not None:
                clean.append(r)
        if len(clean) < len(rows):
            raise SystemExit(f"[{label}] not enough clean spares to repair OOV rows")
        rows = clean
        bad2 = oov_scan([r["text"] for r in rows], g2p, vocab)
        if bad2:
            raise SystemExit(f"[{label}] OOV still present after repair: {bad2[:3]}")
    # explicit sample assertion (task requires 200-sentence G2P self-check)
    r = rng or random.Random(0)
    pick = r.sample(rows, min(sample, len(rows)))
    bad_s = oov_scan([x["text"] for x in pick], g2p, vocab)
    if bad_s:
        raise SystemExit(f"[{label}] sampled {len(pick)} OOV != 0: {bad_s[:3]}")
    return rows, len(bad)


# --------------------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------------------
def write_json(rows, path):
    """Contract: JSON list of {"text","src"} only (build_* rows carry extra bookkeeping)."""
    rows = [{"text": r["text"], "src": r["src"]} for r in rows]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=0)
    return len(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description="build data/sents/{zh,en,cs}.json for M1.1")
    ap.add_argument("--all", action="store_true", help="build all three buckets")
    ap.add_argument("--zh", action="store_true")
    ap.add_argument("--en", action="store_true")
    ap.add_argument("--cs", action="store_true")
    ap.add_argument("--out", default=OUT_DIR)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--zh-n", type=int, default=12000)
    ap.add_argument("--en-n", type=int, default=8000)
    ap.add_argument("--cs-n", type=int, default=4000)
    ap.add_argument("--cs-dedup-thresh", type=float, default=0.9,
                    help="3-gram Jaccard threshold for cs; template renders differ only by the "
                         "english term, so 0.6 (the zh/en value) would delete the intended 3x reuse")
    ap.add_argument("--max-rowgroups", type=int, default=None,
                    help="zh only: scan the first N parquet row groups (smoke test)")
    ap.add_argument("--samples", type=int, default=10, help="how many cs samples to print")
    args = ap.parse_args(argv)
    if not (args.all or args.zh or args.en or args.cs):
        ap.error("pass --all or at least one of --zh/--en/--cs")
    do = {k: args.all or getattr(args, k) for k in ("zh", "en", "cs")}
    t_run = time.time()
    vocab = load_vocab()
    print(f"student vocab: {len(vocab)} symbols (kokoro-82M-v1.1-zh)")
    rng = random.Random(args.seed)

    if do["zh"]:
        log = lambda *a: print(*a, flush=True)
        rows_z, st_z, cov_z, spare_z = build_zh(args.zh_n, args.seed, args.max_rowgroups, log)
        if len(rows_z) != args.zh_n:
            raise SystemExit(f"[zh] {len(rows_z)} != {args.zh_n}")
        g = make_zh_g2p(None)
        rows_z, bad = repair_and_assert(rows_z, spare_z, g, vocab, "zh", log,
                                        rng=random.Random(args.seed + 1))
        print(f"[zh] full G2P scan: {args.zh_n} sentences, OOV rows {bad}, sampled 200 OOV 0")
        write_json(rows_z, os.path.join(args.out, "zh.json"))
        print(f"[zh] wrote {os.path.join(args.out, 'zh.json')} ({len(rows_z)} rows)")

    if do["en"]:
        log = lambda *a: print(*a, flush=True)
        rows_e, st_e, spare_e = build_en(args.en_n, args.seed, log)
        if len(rows_e) != args.en_n:
            raise SystemExit(f"[en] {len(rows_e)} != {args.en_n}")
        g = make_en_g2p()
        rows_e, bad = repair_and_assert(rows_e, spare_e, g, vocab, "en", log,
                                        rng=random.Random(args.seed + 2))
        print(f"[en] full G2P scan: {args.en_n} sentences, OOV rows {bad}, sampled 200 OOV 0")
        write_json(rows_e, os.path.join(args.out, "en.json"))
        print(f"[en] wrote {os.path.join(args.out, 'en.json')} ({len(rows_e)} rows)")

    if do["cs"]:
        log = lambda *a: print(*a, flush=True)
        rows_c, ph, spare_c = build_cs(args.cs_n, args.seed, args.cs_dedup_thresh, log)
        if len(rows_c) != args.cs_n:
            raise SystemExit(f"[cs] {len(rows_c)} != {args.cs_n}")
        # zh frontend + en_callable == exactly the cs teacher path (AGENTS.md #4/#2)
        rows_c, bad = repair_and_assert(rows_c, spare_c, ph.zh, vocab, "cs", log,
                                        rng=random.Random(args.seed + 3))
        if len(rows_c) != args.cs_n:
            raise SystemExit(f"[cs] after OOV repair {len(rows_c)} != {args.cs_n}")
        kinds = collections.Counter(len(r["terms"]) for r in rows_c)
        pos = collections.Counter(r["pos"] for r in rows_c)
        ratios = [ph.en_ratio(r["text"], r["terms"]) for r in rows_c]
        print(f"[cs] full G2P scan (en_callable on): {args.cs_n} sentences, OOV rows {bad}, "
              f"sampled 200 OOV 0")
        print(f"[cs] term-count distribution: 1-term={kinds[1]} 2-term={kinds[2]} "
              f"3-term={kinds[3]}")
        print(f"[cs] phoneme-level english share: min={min(ratios)*100:.1f}% "
              f"p50={sorted(ratios)[len(ratios)//2]*100:.1f}% "
              f"p95={sorted(ratios)[int(len(ratios)*.95)]*100:.1f}% "
              f"max={max(ratios)*100:.1f}% (gate <=40%)")
        print(f"[cs] english position: {dict(pos)} "
              f"({ {p: round(100*v/len(rows_c), 1) for p, v in pos.items()} } %)")
        out_final = os.path.join(args.out, "cs.json")
        tmp = out_final + ".new"
        write_json(rows_c, tmp)
        os.replace(tmp, out_final)     # atomic swap: old cs.json stays valid until here
        print(f"[cs] wrote {out_final} ({len(rows_c)} rows, atomic replace)")
        r = random.Random(args.seed + 4)
        print(f"[cs] {args.samples} samples (5 per layer):")
        for layer in (1, 2, 3):
            pool = [x for x in rows_c if len(x["terms"]) == layer]
            for x in r.sample(pool, min(5, len(pool))):
                print(f"    [{len(x['terms'])}-term {x['src']}] {x['text']}")

    print(f"done in {time.time()-t_run:.0f}s")


if __name__ == "__main__":
    main()
