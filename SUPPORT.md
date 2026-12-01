# Support

## Where to ask

- **Usage questions / "does it run on X?"** — open a
  [GitHub issue](https://github.com/green-dalii/paradee-zh/issues) with the `question` label.
  Include your OS, CPU, Python and onnxruntime versions and the output of `python self_check.py`.
- **Bugs** — use the bug report template; include the smallest input that reproduces it and the
  exact model version from `VERSION.txt`.
- **Security issues** — do **not** open a public issue; follow [SECURITY.md](SECURITY.md).
- **Contributions** — read [CONTRIBUTING.md](CONTRIBUTING.md) first.

## What is not supported

- **Voice cloning / adding voices on demand.** The model ships two fixed voices; adding a voice means
  rebuilding the corpus and retraining (see [ROADMAP.md](ROADMAP.md)).
- **Guaranteed pronunciation for arbitrary text.** The pronunciation layer is deliberately
  conservative; unreachable cases are documented in [docs/en/faq.md](docs/en/faq.md).
- **Commercial/distribution legal clearance.** The GPL-family front-end dependency is documented in
  [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md); we cannot give legal advice.

## Before asking

1. Run `python self_check.py --dir .` on the release directory.
2. Search [docs/en/faq.md](docs/en/faq.md) and the existing issues.
3. If the audio reads something wrong, attach the exact input text (or a minimal version) — the
   pronunciation path is text-dependent and "it sounds wrong" is not actionable.
