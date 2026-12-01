# Security policy

This repository ships a model and a Python runtime; it has no server component.

- **Report a vulnerability** (e.g. a crash reachable from untrusted text, or a path that
  leaks data) by opening a private security advisory on GitHub.
- **Out of scope**: the model producing wrong or offensive speech for a given input, and
  content-policy questions. Those are model limitations, documented in
  [release/README.md](release/README.md#bias-risks-and-limitations).
- **Do not** attach model files or corpus audio to reports.

The runtime parses untrusted text: it must not execute code, read files, or reach the
network for any input. The tolerant front end is the only path that intentionally changes
user text, and it records every change in `tts.last_dropped`.
