# Presentations: the model, explained for a first-time reader

Seven static chapters that answer one question each, in reading order - in English and in Chinese:

| Chapter | Answers | 中文 |
|---|---|---|
| [index.html](index.html) | what this is, in one page | [总览](zh-CN/index.html) |
| [background.html](background.html) | why a small bilingual voice is hard | [背景](zh-CN/background.html) |
| [model.html](model.html) | what is inside the 8.46 MB file | [模型](zh-CN/model.html) |
| [training.html](training.html) | how the weights were made | [训练](zh-CN/training.html) |
| [benchmarks.html](benchmarks.html) | how it compares to other engines | [评测](zh-CN/benchmarks.html) |
| [journey.html](journey.html) | what each version changed, and what it did not | [版本](zh-CN/journey.html) |
| [limits.html](limits.html) | what it cannot do, and how to read the numbers | [边界](zh-CN/limits.html) |

Open `index.html` in a browser (or serve the folder with
`python3 -m http.server -d docs/presentations`). There is no build step for the reader: the pages
are committed. Every page has an EN / 中文 toggle in the header, and the pair points at the same
chapter in the other build.

## Who this is for

Someone who has never seen this project and wants to understand it without reading the roadmap,
the change log or the research notes. Technical terms are explained where they first appear and
collected once in [the glossary](limits.html#glossary). Numbers are never asserted without a
source file.

## How it is built

```bash
python3 docs/presentations/tools/build_site.py           # regenerate both language builds + assets/data.js
python3 docs/presentations/tools/build_site.py --check    # exit 1 if the committed pages are stale
python3 scripts/check_presentations.py                    # the gate CI runs
```

The site is generated rather than hand-maintained, for one reason: the chapters share a head, a
navigation, a footer and a figure component, and a page that says something different from its own
caption is the failure mode this whole rewrite exists to remove. The sources are:

| Source | Provides |
|---|---|
| `release/benchmarks/table.json` | every benchmark number, per system and per category |
| `release/benchmarks/sizes.json` | parameters, weights, runtime and install size |
| `release/benchmarks/results/ours.jsonl` | the two worked-example sentences quoted verbatim on the benchmarks chapter |
| `tools/site_lib.py` | the shell, the components, and the label table both languages read from |
| `tools/pages_story.py`, `tools/pages_evidence.py` | the prose, written once with `L(english, chinese)` |

`assets/data.js` is generated from those inputs and carries the same label table, so a chart axis
and the caption under it cannot disagree, in either language. The gate re-runs the builder
`--check` and fails if the committed HTML differs, so a number cannot be edited into the page
without changing its source.

## Two languages, one structure

A chapter is written once. Prose goes through `L(english, chinese)`, labels through `t(key)`;
figures, tables, anchors and figure numbers are shared. The builder renders each page twice -
`index.html` and `zh-CN/index.html` - and `scripts/check_presentations.py` fails if the two
builds differ in their section ids, figure count, chart list or table count. That check is the
reason the Chinese site cannot silently fall behind the English one.

## How a chapter teaches

The chapters are written to be read once, in order, and understood - not skimmed:

- **Build-up steps.** `stepper()` shows one step at a time (Back / Next), so a pipeline is watched
  running instead of being described as a list of boxes. Without JavaScript every step is visible,
  so nothing is lost to a reader or a crawler.
- **Worked example.** `char_diff()` takes a real reference sentence and its real transcript from
  `release/benchmarks/results/ours.jsonl`, marks the characters that differ, computes the error
  rate from them and asserts its own arithmetic against the recorded value - including the
  homophone case where the metric and the ear disagree.
- **Check yourself.** Every chapter ends with a few questions whose answers are one click away.
  If you can answer them, you have the chapter.
- **Plain words first.** Jargon is explained at first use, in a callout labelled "In plain words",
  and defined again in the glossary.

## Design rules

- **Offline first.** No CDN, no web font, no tracker, no image file. The gate rejects any
  `http(s)` reference (the SVG namespace is the only exception) and any `url()` asset.
- **One idea per chapter, one main number per section.** Figures state what to notice in the
  caption; the same numbers are available as a table under each figure.
- **Caveats are part of the page.** Where a measurement cannot decide something - UTMOS versus
  silence, small samples, one machine for speed - the page says so next to the number.
- **Accessible by default.** Semantic headings, skip link, visible focus rings, `prefers-reduced-motion`,
  dark mode by `prefers-color-scheme`, print stylesheet, and tables for every chart. CJK typography
  gets its own line height and tracking instead of negative Latin tracking.
- **No invented assets.** The only imagery is inline SVG drawn from the same data.

## What this replaced

`reference/pipeline-deck/` (an eight-page engineering map) and `reference/exp-report/` (a
single-page narrative) were internal documents that had accumulated duplicated numbers, mixed
audiences and overlapping charts. Their still-valid material - the reader-first chapter order,
the "one main number" rule, the glossary, the no-external-asset rule - is folded into this site;
the working notes live on in `CHANGELOG.md` and `reference/research/`.
