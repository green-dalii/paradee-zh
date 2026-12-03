"""The browser demo's arbitrary-text G2P is a gate, not a screenshot.

`scripts/build_web_demo.py --verify` (Node, deterministic) is what proves:

  * the shipped JS G2P reproduces the Python phoneme strings character for character on the
    Han-only presets and on a fixed number/currency/date sentence (PARITY);
  * English and code-switched input is READ (no `<EN:…>` stub) with >= 0.99 character accuracy
    against the Python phonemes (EN-READ, PARITY);
  * the shipped dictionaries equal the size claims -- `data/sizes.json total_shipped_full` for the
    Mandarin bundle and `data/sizes_en.json` for the English one -- with one phrase table (BUDGET);
  * the pre-existing 9 chunk assertions still hold (CHUNK);
  * symbols the front ends cannot read never reach the graph: they are dropped and reported
    (CONTRACT, the 2026-12-02 "Web / WebAssembly" regression).

This test is the cheap wrapper around that command: it fails when a PASS line is missing or the
command itself fails. Skipped (not failed) when Node, onnxruntime-web, the model, the G2P data
tables or the Python front end are absent — `PARADEE_ZH_REQUIRE_FRONTEND=1` turns those skips into
failures, the same contract tests/test_benchmarks.py uses.
"""
import importlib.util
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQUIRE_FRONTEND = os.environ.get("PARADEE_ZH_REQUIRE_FRONTEND") == "1"
# Generated artifacts (weights, built G2P tables, node_modules) are gitignored, so they are absent on
# a fresh clone / in CI by design. "Not measured because the artifact is not here" must not be
# reported as a failure by the front-end job -- that is what this separate switch is for.
REQUIRE_ARTIFACTS = os.environ.get("PARADEE_ZH_REQUIRE_ARTIFACTS") == "1"
BUILD = os.path.join(ROOT, "scripts", "build_web_demo.py")
MODEL = os.path.join(ROOT, "models", "paradee_zh_en_v1.2.1", "paradee_int8.onnx")
G2P_DATA = os.path.join(ROOT, "scripts", "browser_g2p", "data")
ORT = os.path.join(ROOT, ".tmp", "bench", "browser", "node_modules", "onnxruntime-web")
NODE = os.environ.get("NODE") or shutil.which("node")


def _need(ok, why):
    if ok:
        return
    if REQUIRE_FRONTEND:
        pytest.fail(why)
    pytest.skip(why)


def _need_artifact(ok, why):
    """Same as _need, but for gitignored build products: absent means "not measured"."""
    if ok:
        return
    if REQUIRE_ARTIFACTS:
        pytest.fail(why)
    pytest.skip(why)


def _has_module(name):
    return importlib.util.find_spec(name) is not None


def test_demo_verify_passes():
    _need(NODE, "node not found (install Node or set NODE=/path/to/node)")
    _need(_has_module("numpy") and _has_module("onnxruntime"),
          "numpy/onnxruntime missing in this interpreter")
    _need(_has_module("misaki") and _has_module("cn2an"),
          "misaki/cn2an missing: the Python reference of the G2P parity check cannot be built")
    _need_artifact(os.path.exists(MODEL), f"shipped ONNX model missing ({MODEL})")
    _need_artifact(os.path.isdir(G2P_DATA),
                   f"G2P data missing ({G2P_DATA}); run scripts/browser_g2p/build_data.py")
    _need_artifact(os.path.exists(os.path.join(G2P_DATA, "en_g2p.json"))
                   and os.path.exists(os.path.join(G2P_DATA, "sizes_en.json")),
                   f"English G2P data missing ({G2P_DATA}); run scripts/browser_g2p/build_en_data.py")
    _need_artifact(os.path.isdir(ORT),
                   f"onnxruntime-web missing ({ORT}); the Node verifier needs it")

    proc = subprocess.run([sys.executable, BUILD, "--verify"],
                          cwd=ROOT, capture_output=True, text=True, timeout=900)
    out = proc.stdout + proc.stderr
    # One known macOS fork flake: libc++abi "recursive_mutex lock failed" when the child is
    # started right after another process initialised ORT's thread pool (observed once, 2026-12-01;
    # two clean re-runs passed). Retry exactly once, and only for that signature -- a real
    # verification failure still fails twice.
    if proc.returncode != 0 and "recursive_mutex lock failed" in out:
        proc = subprocess.run([sys.executable, BUILD, "--verify"],
                              cwd=ROOT, capture_output=True, text=True, timeout=900)
        out = proc.stdout + proc.stderr
        out += "\n[note] reran --verify once after a macOS recursive_mutex fork flake\n"
    assert proc.returncode == 0, f"build_web_demo.py --verify failed:\n{out[-4000:]}"
    # The lines the gate exists for; a missing PASS line is a failed check, not a skipped one.
    for needle in ("PASS p1 PARITY", "PASS p2 EN-READ", "PASS p3 PARITY",
                   "PASS p4 BUDGET", "PASS p5 CHUNK", "PASS p6 CONTRACT", "VERIFY PASS"):
        assert needle in out, f"missing '{needle}' in --verify output:\n{out[-4000:]}"
    assert "FAIL " not in out, f"--verify printed a FAIL line:\n{out[-4000:]}"
    # The one size claim, straight from the artifacts rather than from the printed line.
    import json
    manifest = json.load(open(os.path.join(ROOT, "out", "demo", "g2p", "manifest.json"),
                              encoding="utf-8"))
    sizes = json.load(open(os.path.join(G2P_DATA, "sizes.json"), encoding="utf-8"))
    total = sum(v["gzip"] for v in manifest["files"].values())
    assert abs(total - sizes["total_shipped_full"]["gzip"]) <= 1024
    assert manifest["bundle"] == "full" and "pinyin_pruned.json" not in manifest["files"]
    sizes_en = json.load(open(os.path.join(G2P_DATA, "sizes_en.json"), encoding="utf-8"))
    en = manifest["en"]["files"]["en_g2p.json"]
    assert en["gzip"] == sizes_en["en_g2p.json"]["gzip"]
    assert en["bytes"] == sizes_en["en_g2p.json"]["bytes"]
    assert manifest["en"]["totals"]["gzip"] == sizes_en["en_g2p.json"]["gzip"]
