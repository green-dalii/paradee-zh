#!/usr/bin/env python
"""Build a SHORT-sentence zh sentence file from AISHELL-3 transcripts (复现用).

Why this exists
---------------
Our zh corpus is 85 % sentences of >=16 characters (median 28), because
`prepare_corpus.py` splits for TTS-naturalness, not for coverage of the short
utterances a product actually receives ("open settings", "cancel"). Measured with
the content-matched instrument (reference/research/spear-instrument-2026-12.md §22):
the whole student-vs-teacher gap sits on sentences of <=15 characters
(Delta +0.0005..+0.0007, significant) and vanishes at >=16 characters (Delta -0.0001).

AISHELL-3 (Apache-2.0) ships 63,262 Chinese transcripts whose own length
distribution is 78 % at 4-15 characters, i.e. it is a free supply of exactly the
missing bucket. This script turns that file into `data/sents/zh_short.json`,
consumed by the normal `gen_teacher_multi.py --sents ...` path.

Input (NOT in the repo; download once)
--------------------------------------
    curl -L -o .tmp/bench/realprobe/content_full.txt \\
      https://huggingface.co/datasets/AISHELL/AISHELL-3/resolve/main/train/content.txt

The file is tab-separated: `<id>.wav<TAB>汉 han4 字 zi4 ...` (character/pinyin pairs).
Only the EVEN-index tokens (the characters) are used; the pinyin is ignored.

Usage
-----
    $PY scripts/corpus_build/build_short_sents.py \\
        --content .tmp/bench/realprobe/content_full.txt \\
        --out data/sents/zh_short.json --n 4000

    # then the ordinary synthesis path
    $PY scripts/gen_teacher_multi.py --bucket zh --sents data/sents/zh_short.json \\
        --out data/teacher/zh_short_zf_002 --dry-run    # OOV must be 0
    $PY scripts/gen_teacher_multi.py --bucket zh --sents data/sents/zh_short.json \\
        --out data/teacher/zh_short_zf_002

Determinism: `--seed` fixes the sample, so the same command rebuilds the same file.
"""
import argparse, collections, json, random, re, sys

CJK = re.compile(r'[^\u4e00-\u9fff]')

def parse(content):
    """(text) per line; character tokens are every other token."""
    out = []
    with open(content, encoding='utf-8') as f:
        for line in f:
            parts = line.rstrip('\n').split('\t')
            if len(parts) != 2:
                continue
            toks = parts[1].split()
            text = ''.join(t for t in toks[0::2])
            if text:
                out.append(text)
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--content', required=True, help='AISHELL-3 train/content.txt')
    ap.add_argument('--out', required=True, help='e.g. data/sents/zh_short.json')
    ap.add_argument('--n', type=int, default=4000)
    ap.add_argument('--lo', type=int, default=4, help='min characters (inclusive)')
    ap.add_argument('--hi', type=int, default=15, help='max characters (inclusive)')
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--dry-run', action='store_true', help='report only, write nothing')
    A = ap.parse_args()

    texts = parse(A.content)
    print(f'transcripts parsed: {len(texts)}')
    if not texts:
        raise SystemExit(f'no rows parsed from {A.content}: is it the tab-separated content.txt?')

    keep = [t for t in texts
            if A.lo <= len(t) <= A.hi and not CJK.search(t)]
    dropped_latin = sum(1 for t in texts
                        if A.lo <= len(t) <= A.hi and CJK.search(t))
    keep = list(dict.fromkeys(keep))          # dedupe, keep order
    print(f'{A.lo}-{A.hi} chars pure-Chinese, deduped: {len(keep)} '
          f'(dropped {dropped_latin} with Latin/digits)')
    if not keep:
        raise SystemExit('nothing survived the filters')

    # spread across 4-character length bins so the mix is not dominated by one bin
    bins = collections.defaultdict(list)
    span = A.hi - A.lo + 1
    nb = max(1, min(4, span))
    for t in keep:
        bins[min(nb - 1, (len(t) - A.lo) * nb // span)].append(t)
    rng = random.Random(A.seed)
    per = max(1, A.n // nb)
    picked = []
    for k in range(nb):
        pool = bins.get(k, [])[:]
        rng.shuffle(pool)
        picked += pool[:per]
    picked = picked[:A.n]
    # AISHELL transcripts are bare: add a sentence-final mark so the G2P/切句 path sees a sentence
    picked = [t if t[-1] in '。！？' else t + '。' for t in picked]

    dist = dict(sorted(collections.Counter(len(t) for t in picked).items()))
    print(f'selected: {len(picked)}  length dist: {dist}')
    if A.dry_run:
        print('[dry-run] nothing written')
        return
    rows = [{'text': t, 'src': 'aishell3-transcript'} for t in picked]
    with open(A.out, 'w', encoding='utf-8') as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    print(f'wrote {A.out} ({len(rows)} rows)')

if __name__ == '__main__':
    main()
