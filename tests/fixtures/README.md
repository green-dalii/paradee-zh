# tests/fixtures

Data-only fixtures for the tests and for the shipped verification scripts. Keeping them here (and
not in `scripts/`) makes the difference explicit: `scripts/` is code and shipped runtime data,
`tests/fixtures/` is golden input for checks.

| file | used by | what it is |
|---|---|---|
| `g2p_b1_gold.jsonl` | `scripts/g2p_b1.py --selftest/--report` | B1 reading-layer gold: 518 rows / 340 sentences; the two accuracy figures in `g2p_b1.py` are measured on it |
| `g2p_b1_phrases.json` | `scripts/g2p_b1.py` (installed layer) | 18 phrase patches + the `adjudication` field recording the four manual decisions |

Not here on purpose:

- `scripts/golden_zh_en.json` — the 34-sentence G4 regression set. It is **frozen-baseline input**
  (recorded with its sha256 in `baseline/v1.2.1_manifest.json`) and is shipped next to the
  verification scripts, so it stays in `scripts/`.
- `configs/config_zh.json` — the canonical model config, consumed by runtime and tests.
