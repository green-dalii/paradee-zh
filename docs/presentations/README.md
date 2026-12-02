# Presentations: the model, explained for a first-time reader

Seven static pages that answer one question each, in reading order:

| Page | Answers |
|---|---|
| [index.html](index.html) | what this is, in one page |
| [background.html](background.html) | why a small bilingual voice is hard |
| [model.html](model.html) | what is inside the 8.46 MB file |
| [training.html](training.html) | how the weights were made |
| [benchmarks.html](benchmarks.html) | how it compares to other engines |
| [journey.html](journey.html) | what each version changed, and what it did not |
| [limits.html](limits.html) | what it cannot do, and how to read the numbers |

Open `index.html` in a browser (or serve the folder with `python3 -m http.server -d docs/presentations`).
There is no build step for the reader: the pages are committed.

## Who this is for

Someone who has never seen this project and wants to understand it without reading the roadmap,
the change log or the research notes. Technical terms are explained where they first appear and
collected once in [the glossary](limits.html#glossary). Numbers are never asserted without a
source file.

## How it is built

```bash
python3 docs/presentations/tools/build_site.py           # regenerate the seven pages + assets/data.js
python3 docs/presentations/tools/build_site.py --check    # exit 1 if the committed pages are stale
python3 scripts/check_presentations.py                    # the gate CI runs
```

The site is generated rather than hand-maintained, for one reason: seven pages share a head, a
navigation, a footer and a figure component, and a page that says something different from its own
caption is the failure mode this whole rewrite exists to remove. The sources are:

| Source | Provides |
|---|---|
| `release/benchmarks/table.json` | every benchmark number, per system and per category |
| `release/benchmarks/sizes.json` | parameters, weights, runtime and install size |
| `tools/site_lib.py` | the few facts that are not in a JSON file, each labelled with its document |
| `tools/pages_story.py`, `tools/pages_evidence.py` | the prose of the seven pages |

`assets/data.js` is generated from those inputs; the charts read it at runtime. The gate re-runs
the builder `--check` and fails if the committed HTML differs, so a number cannot be edited into
the page without changing its source.

## Design rules

- **Offline first.** No CDN, no web font, no tracker, no image file. The gate rejects any
  `http(s)` reference (the SVG namespace is the only exception) and any `url()` asset.
- **One idea per chapter, one main number per section.** Figures state what to notice in the
  caption; the same numbers are available as a table under each figure.
- **Plain words, then the term.** Jargon is explained at first use, in a callout labelled
  "In plain words", and defined again in the glossary.
- **Caveats are part of the page.** Where a measurement cannot decide something - UTMOS versus
  silence, small samples, one machine for speed - the page says so next to the number.
- **Accessible by default.** Semantic headings, skip link, visible focus rings, `prefers-reduced-motion`,
  dark mode by `prefers-color-scheme`, print stylesheet, and tables for every chart.
- **No invented assets.** The only imagery is inline SVG drawn from the same data.

## What this replaced

`reference/pipeline-deck/` (an eight-page engineering map) and `reference/exp-report/` (a
single-page narrative) were internal documents that had accumulated duplicated numbers, mixed
audiences and overlapping charts. Their still-valid material - the reader-first chapter order,
the "one main number" rule, the glossary, the no-external-asset rule - is folded into this site;
the working notes live on in `CHANGELOG.md` and `reference/research/`.
