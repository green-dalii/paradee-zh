#!/usr/bin/env python3
"""Freeze / verify a read-only baseline snapshot (`baseline/<version>_manifest.json`).

Why: `baseline/README.md` says "只读、禁止原地覆盖、新候选必须新建版本号", and v1.0 was frozen
by hand (manifest, hashes, provenance typed by copy-paste). Hand-freezing is how a baseline drifts:
one `cp` that silently re-encodes, one report.json taken from the wrong run, one file overwritten in
place and every later comparison is against a different thing than the manifest claims. This tool
makes freezing a single auditable command and makes "the bytes on disk still match the manifest" a
check that can FAIL.

The口径 is the one already used for v1.0 (see `baseline/v1.0_manifest.json`):
  manifest keys  baseline / frozen_at / git_commit / policy / provenance / files / metrics
  files[]        name / role / path (repo-relative) / bytes / sha256
  onnx gate      bytes/1e6 <= 9.0  -- same convention as `run_m6_export.sh` / `verify_artifact.sh`

Additions in v1.1 manifests (v1.0 is still verified, they are optional when reading):
  reports[]      every report snapshot under `checkpoints/baseline_<v>/reports/` is hashed too
  metrics[g]     one snapshot per `*.report.json` (dtw / cer / utmos / spk_ratio / tone / cs_recall)
  tool           which script + schema version wrote the manifest
  supersedes     the baseline version this one replaces (null for the first)

Additions for v1.2.2 (schema 3; older manifests stay readable and verifiable):
  weights_identical_to  assert BEFORE writing anything that the weights we freeze are byte-identical
                        to an earlier baseline (`--weights-identical-to v1.2`). Used for releases that
                        only change the runtime: the new version number records "the bytes on disk
                        today" instead of re-pinning a frozen v1.x manifest in place (forbidden).
  runtime[]      extra non-weight files whose bytes ARE the release (`--include scripts/paradee_zh.py`).
                        Hashed and verified like files[]/reports[], but they carry no metric snapshot.
                        A baseline that ships a runtime change without hashing it cannot detect the
                        next drift -- v1.2.1 hit exactly that and needed a hand-made manifest.

usage:
  # after R2 ACCEPT: freeze the new candidate as v1.1 (refuses if v1.1 already exists)
  python3 scripts/freeze_baseline.py --freeze --version v1.1 \\
      --text-ckpt  checkpoints/text_s+mlp_zh_en/last.pt \\
      --decoder    checkpoints/vh_r2/last.pt \\
      --onnx       models/paradee_zh_en/paradee_int8.onnx \\
      --config     models/paradee_zh_en/config.json \\
      --reports-dir out/eval/g3 \\
      --rtf        out/reports/rtf.json \\
      --note "R2: 1500 步 GAN + 学生特征，G3 重测 ACCEPT"

  # integrity + delivery size gate (recomputes sha256 from disk; any mismatch -> exit 1)
  python3 scripts/freeze_baseline.py --verify v1.0

  # runtime-only release: same weights as v1.2, current runtime bytes (v1.2.2 recipe)
  python3 scripts/freeze_baseline.py --freeze --version v1.2.2 \\
      --weights-identical-to v1.2 \\
      --include scripts/paradee_zh.py --include scripts/input_battery.py \\
      --text-ckpt checkpoints/baseline_v1.2/text_side.pt \\
      --decoder   checkpoints/baseline_v1.2/decoder.pt \\
      --onnx      models/paradee_zh_en_v1.2.1/paradee_int8.onnx \\
      --config    models/paradee_zh_en_v1.2.1/config.json \\
      --reports-dir out/eval/g3_v12 --rtf out/reports/rtf.json

  # end-to-end self test in a throw-away dir (freeze -> verify -> tamper -> red -> oversize -> red)
  python3 scripts/freeze_baseline.py --selftest

Notes:
  * `--weights-identical-to` runs BEFORE any copy: if the onnx or the config hash differs from that
    baseline's manifest the run ABORTs with both hashes. This is how a "no new weights" release gets
    a real baseline without touching (re-pinning) the frozen one it supersedes.
  * `--include` takes repo-relative paths; they land in `checkpoints/baseline_<v>/runtime/` and are
    hashed into `runtime[]`. Use it for delivery week runtime scripts, not for candidate weights.

Notes:
  * copies use APFS clones (`cp -c`); if the filesystem cannot clone we SAY SO and fall back to a
    normal copy. Freezing is a snapshot, not a move: sources are never modified.
  * `--reports-dir` needs at least one `*.report.json`; `*.report.md` / `*.set.json` / `rtf.json`
    are picked up when present (that is exactly what v1.0 froze).
  * a candidate whose int8 onnx exceeds the 9 MB gate is frozen WITH A WARNING and fails `--verify`.
    The gate is a delivery gate: freezing first, failing later, is the point -- you get the evidence.
"""
import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime

SCHEMA = 3
TOOL = "scripts/freeze_baseline.py"
ONNX_NAME = "paradee_int8.onnx"
ONNX_MAX_BYTES = 9_000_000  # bytes/1e6 <= 9.0, same convention as run_m6_export.sh
BUCKETS = ("zh", "cs", "en")
REPORT_GLOBS = ("*.report.json", "*.report.md", "*.set.json")
# Files that must match byte-for-byte for a release to be called "weights unchanged". The onnx is
# the delivery artifact; the config pins the voice order and the vocabulary. Both are what a
# "runtime-only" version is allowed to NOT change.
WEIGHT_FILE_NAMES = (ONNX_NAME, "config.json")
# 2026-11-16: allow a patch component (v1.1.1) for releases that keep the weights but ship a
# front-end/docs change; v1.1 style stays valid. Directory names are derived from the version.
VERSION_RE = re.compile(r"^v\d+\.\d+(\.\d+)?$")
_KEEP_SANDBOX = False

POLICY = (
    "只读基准。任何新候选（解码器/文本端/量化）都必须与同一版本在同一评测集上对比；"
    "禁止原地覆盖这些文件。要改基准就新建版本号并在 baseline/README.md 记一条。"
)


# ---------------------------------------------------------------- small helpers
def repo_root_default():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def local_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def git_head(root):
    """git rev-parse HEAD, or None when this is not a git checkout (self test sandbox)."""
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root,
                           capture_output=True, text=True)
    except OSError:
        return None
    return r.stdout.strip() or None if r.returncode == 0 else None


def clone_copy(src, dst):
    """APFS clone (cp -c) so a 133 MB snapshot costs no disk; fall back loudly to a plain copy."""
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    try:
        r = subprocess.run(["cp", "-c", src, dst], capture_output=True, text=True)
        why = (r.stderr or r.stdout or "").strip()
        ok = r.returncode == 0
    except OSError as e:  # pragma: no cover - cp always exists on macOS
        ok, why = False, str(e)
    if ok and os.path.exists(dst):
        return "clone"
    print(f"  WARN: APFS clone (cp -c) failed for {src}: {why or 'no reason given'}")
    print("        -> fell back to a NORMAL copy (more disk, same bytes)")
    shutil.copy2(src, dst)
    return "copy"


def human_mb(n):
    return f"{n / 1e6:.2f}"


def print_table(rows, headers):
    widths = [len(h) for h in headers]
    for r in rows:
        for i, c in enumerate(r):
            widths[i] = max(widths[i], len(str(c)))
    line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    print(line)
    print("  ".join("-" * widths[i] for i in range(len(headers))))
    for r in rows:
        print("  ".join(str(c).ljust(widths[i]) for i, c in enumerate(r)))


def rel(root, p):
    return os.path.relpath(os.path.abspath(p), root).replace(os.sep, "/")


def rel_if_inside(root, p):
    """Return a repo-relative path whenever p sits inside root (never leak local absolute paths)."""
    if not p:
        return p
    r = rel(root, p)
    return r if not r.startswith("..") else p


# ---------------------------------------------------------------- weights-identical preflight
def load_manifest(root, version):
    p = os.path.join(root, "baseline", f"{version}_manifest.json")
    if not os.path.isfile(p):
        raise SystemExit(f"ABORT: --weights-identical-to {version}: no manifest at {rel(root, p)}")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def assert_weights_identical(root, other_version, srcs):
    """Prove the candidate's weights are the bytes another baseline already froze.

    Runs before any copy, so a negative result costs nothing and (more importantly) cannot leave a
    half-frozen snapshot behind. `srcs` is the `(name, path, role)` list from freeze().
    Returns the `weights_identical_to` block to record, or raises SystemExit on mismatch.
    """
    man = load_manifest(root, other_version)
    if man.get("baseline") and man["baseline"] != other_version:
        raise SystemExit(f"ABORT: {rel(root, os.path.join('baseline', f'{other_version}_manifest.json'))} "
                         f"says baseline={man['baseline']!r}")
    recorded = {e["name"]: e for e in (man.get("files") or [])}
    ours = {name: path for name, path, _ in srcs}

    print(f"weights-identical preflight against {other_version} "
          f"(frozen {man.get('frozen_at')}, git {(man.get('git_commit') or 'unknown')[:12]})")
    rows, bad = [], []
    for name in WEIGHT_FILE_NAMES:
        if name not in ours:
            raise SystemExit(f"ABORT: --weights-identical-to needs {name} among the frozen sources")
        want = recorded.get(name)
        if want is None:
            raise SystemExit(f"ABORT: {other_version} manifest has no {name} entry -- cannot compare")
        got_hash = sha256_file(ours[name])
        got_bytes = os.path.getsize(ours[name])
        ok = (got_hash == want.get("sha256")) and (got_bytes == want.get("bytes"))
        rows.append((name, f"{got_bytes:,}", got_hash[:12], (want.get("sha256") or "-")[:12],
                     "OK" if ok else "MISMATCH"))
        if not ok:
            bad.append(f"{name}: candidate {got_bytes} B / {got_hash} != "
                       f"{other_version} {want.get('bytes')} B / {want.get('sha256')}")
    print_table(rows, ("权重文件", "字节数", "sha256[:12]", f"{other_version}", "结果"))
    if bad:
        print()
        for b in bad:
            print(f"  - {b}")
        raise SystemExit(f"ABORT: weights are NOT identical to {other_version} -- this version number "
                         f"would claim a no-new-weights release that is not true. Pick a fresh version "
                         f"number (a real candidate) instead of --weights-identical-to.")

    return {"baseline": other_version,
            "onnx_sha256": recorded[ONNX_NAME]["sha256"],
            "config_sha256": recorded["config.json"]["sha256"]}


# ---------------------------------------------------------------- metrics snapshot
def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _bucket(node, key):
    out = {}
    for b in BUCKETS:
        v = (node or {}).get(b) or {}
        if _num(v.get(key)):
            out[b] = v[key]
    return out


def metric_snapshot(rep):
    """Pull the numbers a baseline is judged by out of one `eval_report.py` report.json.

    Keys are recorded as they are in the report; a key that the report does not carry is left out
    and listed in `missing` -- "not measured" must never look like "measured and fine".
    """
    snap = {"gate": rep.get("gate"), "all_ok": rep.get("all_ok")}
    dtw = rep.get("dtw") or {}
    for k in ("dtw_l1", "raw_l1", "dur_delta_ms"):
        if _num(dtw.get(k)):
            snap[k] = dtw[k]

    snap["cer_mean"] = _bucket(rep.get("cer_student"), "cer_mean")
    snap["cer_teacher"] = _bucket(rep.get("cer_teacher"), "cer_mean")
    snap["utmos"] = _bucket(rep.get("utmos_student"), "mos_mean")
    snap["utmos_teacher"] = _bucket(rep.get("utmos_teacher"), "mos_mean")
    snap["spk_ratio"] = _bucket(rep.get("spk"), "ratio")

    cs = (rep.get("cs_student") or {}).get("cs") or {}
    cst = (rep.get("cs_teacher") or {}).get("cs") or {}
    recall = {}
    if _num(cs.get("latin_recall_mean")):
        recall["student"] = cs["latin_recall_mean"]
    if _num(cst.get("latin_recall_mean")):
        recall["teacher"] = cst["latin_recall_mean"]
    if recall:
        snap["cs_recall"] = recall

    t = rep.get("tone_zh") or {}
    tone = {}
    # g1/g2 carry the legacy all-syllable rate as `tone_error_rate`; g3 also carries claim/decisive.
    all_syl = t.get("tone_error_rate_all", t.get("tone_error_rate"))
    if _num(all_syl):
        tone["all_syllables"] = all_syl
    if _num(t.get("tone_error_rate_claim")):
        tone["claim"] = t["tone_error_rate_claim"]
    if _num(t.get("tone_error_rate_decisive")):
        tone["decisive"] = t["tone_error_rate_decisive"]
    if tone:
        for k_src, k_dst in (("mode", "mode"), ("window_offset", "window_offset")):
            if t.get(k_src) is not None:
                tone[k_dst] = t[k_src]
        n = t.get("n_syl", t.get("syllables"))
        if _num(n):
            tone["n_syl"] = n
        snap["tone"] = tone

    # dur_mae_ms lives under verdict["dur_mae_ms"]["value"] (G1) or a flat
    # trainer_last_eval["dur_mae_ms"]; record whichever the report carries.
    for holder in (rep.get("verdict") or {}, rep.get("trainer_last_eval") or {}):
        v = holder.get("dur_mae_ms")
        if isinstance(v, dict):
            v = v.get("value")
        if _num(v):
            snap["dur_mae_ms"] = v
            break

    expected = ("dtw_l1", "cer_mean", "cer_teacher", "utmos", "spk_ratio", "cs_recall", "tone")
    missing = [k for k in expected if not snap.get(k)]
    if missing:
        snap["missing"] = missing
    return snap


# ---------------------------------------------------------------- freeze
def freeze(A, root):
    version = A.version
    if not VERSION_RE.match(version or ""):
        raise SystemExit(f"ABORT: --version must look like v1.1 (got {version!r})")

    dst_dir = os.path.join(root, "checkpoints", f"baseline_{version}")
    manifest_path = os.path.join(root, "baseline", f"{version}_manifest.json")

    # 1) never overwrite a frozen baseline -- this is the whole contract
    clashes = []
    if os.path.exists(dst_dir):
        clashes.append(dst_dir)
    if os.path.exists(manifest_path):
        clashes.append(manifest_path)
    if clashes:
        print(f"ABORT: baseline {version} already exists -- refusing to overwrite (规则 4：禁止原地覆盖)")
        for c in clashes:
            print(f"  exists: {c}")
        print("  pick a new version number (v1.1, v1.2 ...) or delete the snapshot by hand first.")
        raise SystemExit(1)

    # 2) sources
    srcs = [
        ("text_side.pt", A.text_ckpt, "文本端 checkpoint"),
        ("decoder.pt", A.decoder, "解码器 checkpoint"),
        (ONNX_NAME, A.onnx, "交付产物 int8"),
        ("config.json", A.config, "交付配置（voices 顺序 + 词表）"),
    ]
    missing = [s for _, s, _ in srcs if not s or not os.path.isfile(s)]
    if missing:
        raise SystemExit("ABORT: missing source file(s): " + ", ".join(str(m) for m in missing))
    if not A.reports_dir or not os.path.isdir(A.reports_dir):
        raise SystemExit(f"ABORT: --reports-dir not a directory: {A.reports_dir!r}")

    # reports to snapshot: report.json required, .md / .set.json optional
    rep_files = []
    for pat in REPORT_GLOBS:
        rep_files += sorted(glob.glob(os.path.join(A.reports_dir, pat)))
    rep_files = [p for p in rep_files if os.path.isfile(p)]
    if not any(p.endswith(".report.json") for p in rep_files):
        raise SystemExit(f"ABORT: {A.reports_dir} has no *.report.json -- nothing to snapshot metrics from")

    rtf_src = A.rtf
    if not rtf_src:
        cand = os.path.join(A.reports_dir, "rtf.json")
        rtf_src = cand if os.path.isfile(cand) else None
    if rtf_src and not os.path.isfile(rtf_src):
        raise SystemExit(f"ABORT: --rtf not a file: {rtf_src!r}")

    git = git_head(root)
    if not git and not A.allow_no_git:
        raise SystemExit("ABORT: not a git checkout (git rev-parse HEAD failed). "
                         "A baseline must name its commit; pass --allow-no-git to override.")

    # 2b) runtime-only release: prove the weights are already-frozen bytes BEFORE copying anything
    weights_block = None
    if A.weights_identical_to:
        weights_block = assert_weights_identical(root, A.weights_identical_to, srcs)

    # 2c) extra runtime files whose bytes ARE the release (hashed like files, but no metrics)
    extra = []
    for p in (A.include or []):
        ap = os.path.abspath(p)
        if not os.path.isfile(ap):
            raise SystemExit(f"ABORT: --include not a file: {p!r}")
        r = rel(root, ap)
        if r.startswith(".."):
            raise SystemExit(f"ABORT: --include must be inside the repo root: {p!r}")
        extra.append((os.path.basename(ap), ap))

    print(f"freeze {version}  (root: {root})")
    print(f"  git {git or 'unknown'}   frozen_at {local_iso()}")

    # 3) copy into a staging dir, so a half-written snapshot never looks like a baseline
    staging = os.path.join(root, "checkpoints", f".staging_baseline_{version}")
    if os.path.exists(staging):
        print(f"  removing stale staging dir {rel(root, staging)}")
        shutil.rmtree(staging)
    os.makedirs(staging)
    os.makedirs(os.path.join(root, "baseline"), exist_ok=True)

    entries, report_entries, runtime_entries = [], [], []
    try:
        for name, src, role in srcs:
            dst = os.path.join(staging, name)
            mode = clone_copy(src, dst)
            print(f"  {mode:5s} {name}  <-  {src}")
            entries.append({"name": name, "role": role, "from": src, "mode": mode, "dst": dst})

        rep_dst_dir = os.path.join(staging, "reports")
        os.makedirs(rep_dst_dir, exist_ok=True)
        for src in rep_files:
            dst = os.path.join(rep_dst_dir, os.path.basename(src))
            mode = clone_copy(src, dst)
            print(f"  {mode:5s} reports/{os.path.basename(src)}  <-  {src}")
            report_entries.append({"name": os.path.basename(src), "role": "report snapshot",
                                   "from": src, "mode": mode, "dst": dst})
        if rtf_src:
            dst = os.path.join(rep_dst_dir, "rtf.json")
            mode = clone_copy(rtf_src, dst)
            print(f"  {mode:5s} reports/rtf.json  <-  {rtf_src}")
            report_entries.append({"name": "rtf.json", "role": "RTF 测量快照",
                                   "from": rtf_src, "mode": mode, "dst": dst})

        if extra:
            rt_dst_dir = os.path.join(staging, "runtime")
            os.makedirs(rt_dst_dir, exist_ok=True)
            for name, src in extra:
                dst = os.path.join(rt_dst_dir, name)
                mode = clone_copy(src, dst)
                print(f"  {mode:5s} runtime/{name}  <-  {rel(root, src)}")
                role = "交付运行时（代码）" if rel(root, src).startswith("scripts/") \
                    else "运行时证据（测量快照）"
                runtime_entries.append({"name": name, "role": role, "from": src,
                                        "mode": mode, "dst": dst})

        # 4) hash what actually landed on disk, and prove it equals the source
        print("  sha256 (recomputed from the frozen copy):")
        for coll, final_dir in ((entries, dst_dir), (report_entries, os.path.join(dst_dir, "reports")),
                                (runtime_entries, os.path.join(dst_dir, "runtime"))):
            for e in coll:
                h_src = sha256_file(e["from"])
                h_dst = sha256_file(e["dst"])
                if h_src != h_dst:
                    raise SystemExit(f"ABORT: copy corrupted {e['name']} "
                                     f"({h_src[:12]} != {h_dst[:12]})")
                e["sha256"] = h_dst
                e["bytes"] = os.path.getsize(e["dst"])
                e["path"] = rel(root, os.path.join(final_dir, e["name"]))
                del e["dst"]
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        print("  cleaned up staging dir after failure")
        raise

    # 5) metrics snapshot from the *.report.json we just froze (not from the live eval dir)
    metrics, missing_keys = {}, {}
    for e in report_entries:
        if not e["name"].endswith(".report.json"):
            continue
        gate = e["name"][: -len(".report.json")]
        with open(os.path.join(staging, "reports", e["name"]), "r", encoding="utf-8") as f:
            rep = json.load(f)
        snap = metric_snapshot(rep)
        missing_keys[gate] = snap.pop("missing", [])
        metrics[gate] = snap
    gate_keys = list(metrics)
    src_map = {g: "reports/%s.report.json" % g for g in gate_keys}
    # RTF comes from the frozen rtf.json, never from prose: a manifest must not be able to quote a
    # speed that its own snapshot disagrees with (v1.0 does exactly that -- see --verify notes).
    if rtf_src:
        try:
            with open(os.path.join(staging, "reports", "rtf.json"), "r", encoding="utf-8") as f:
                rtf = json.load(f)
            th = rtf.get("threads") or {}
            r = {}
            for t in ("1", "2", "4"):
                w = (th.get(t) or {}).get("worst_rtf")
                if _num(w):
                    r[f"{t}t"] = w
            if r:
                metrics["rtf"] = r
                src_map["rtf"] = "reports/rtf.json"
        except (OSError, ValueError) as e:
            print(f"  WARN: could not read rtf snapshot ({e}); metrics.rtf will be absent")
    if metrics:
        metrics["_sources"] = src_map

    onnx_bytes = next((e["bytes"] for e in entries if e["name"] == ONNX_NAME), None)
    if onnx_bytes is not None and onnx_bytes > ONNX_MAX_BYTES:
        print(f"  WARN: {ONNX_NAME} = {onnx_bytes} B ({human_mb(onnx_bytes)} MB) "
              f"exceeds the 9 MB delivery gate -> --verify will FAIL")

    manifest = {
        "baseline": version,
        "frozen_at": local_iso(),
        "git_commit": git,
        "policy": POLICY,
        "supersedes": A.supersedes,
        "provenance": {
            "note": A.note or "",
            "sources": {e["name"]: {"from": rel_if_inside(root, e["from"]), "role": e["role"],
                                    "copy": e["mode"]}
                        for e in entries},
            "reports_dir": rel_if_inside(root, A.reports_dir),
            "reports_sources": {e["name"]: rel_if_inside(root, e["from"]) for e in report_entries},
            "runtime_sources": {e["name"]: rel_if_inside(root, e["from"]) for e in runtime_entries},
        },
        "files": [{k: e[k] for k in ("name", "role", "path", "bytes", "sha256")} for e in entries],
        "reports": [{k: e[k] for k in ("name", "role", "path", "bytes", "sha256")}
                    for e in report_entries],
        "metrics": metrics,
        "tool": {"script": TOOL, "schema": SCHEMA},
    }
    if runtime_entries:
        manifest["runtime"] = [{k: e[k] for k in ("name", "role", "path", "bytes", "sha256")}
                               for e in runtime_entries]
    if weights_block:
        manifest["weights_identical_to"] = weights_block

    tmp_manifest = manifest_path + ".tmp"
    with open(tmp_manifest, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
        f.write("\n")

    # 6) publish: rename staging -> final, then the manifest (same filesystem, so atomic)
    if os.path.exists(dst_dir):
        shutil.rmtree(staging, ignore_errors=True)
        raise SystemExit(f"ABORT: {dst_dir} appeared while freezing -- refusing to overwrite")
    os.rename(staging, dst_dir)
    os.replace(tmp_manifest, manifest_path)

    print()
    rows = [(e["name"], f"{e['bytes']:,}", e["sha256"][:12]) for e in entries]
    rows += [(f"reports/{e['name']}", f"{e['bytes']:,}", e["sha256"][:12]) for e in report_entries]
    rows += [(f"runtime/{e['name']}", f"{e['bytes']:,}", e["sha256"][:12]) for e in runtime_entries]
    print_table(rows, ("文件", "字节数", "sha256[:12]"))
    print()
    if onnx_bytes is not None:
        verdict = "PASS" if onnx_bytes <= ONNX_MAX_BYTES else "FAIL"
        print(f"onnx 体积门: {onnx_bytes:,} B = {human_mb(onnx_bytes)} MB "
              f"(gate {human_mb(ONNX_MAX_BYTES)} MB) -> {verdict}")
    for g, miss in missing_keys.items():
        if miss:
            print(f"  metrics[{g}] missing: {', '.join(miss)}")
    print(f"manifest -> {rel(root, manifest_path)}")
    print(f"snapshot -> {rel(root, dst_dir)}  (只读；禁止原地覆盖)")
    print(f"\nnext: python3 {TOOL} --verify {version}")
    return 0


# ---------------------------------------------------------------- verify
def verify(version, root):
    manifest_path = os.path.join(root, "baseline", f"{version}_manifest.json")
    if not os.path.isfile(manifest_path):
        print(f"ABORT: no manifest at {rel(root, manifest_path)}")
        raise SystemExit(2)
    with open(manifest_path, "r", encoding="utf-8") as f:
        man = json.load(f)
    if man.get("baseline") and man["baseline"] != version:
        print(f"ABORT: manifest says baseline={man['baseline']!r} but file is {version}")
        raise SystemExit(2)

    print(f"verify {version}")
    print(f"  manifest {rel(root, manifest_path)}")
    print(f"  frozen_at {man.get('frozen_at')}   git {(man.get('git_commit') or 'unknown')[:12]}")

    failures, rows = [], []
    checks = [("files", man.get("files") or []), ("reports", man.get("reports") or []),
              ("runtime", man.get("runtime") or [])]
    n_checked = 0
    for kind, coll in checks:
        for e in coll:
            name, path_rel = e.get("name"), e.get("path")
            if not path_rel:
                failures.append(f"{name}: no path in manifest")
                continue
            path = os.path.normpath(os.path.join(root, path_rel))
            if not (path == root or path.startswith(root + os.sep)):
                failures.append(f"{name}: path escapes root ({path_rel})")
                continue
            n_checked += 1
            if not os.path.isfile(path):
                failures.append(f"{name}: MISSING on disk ({path_rel})")
                rows.append((name, "MISSING", "-", "-", "FAIL"))
                continue
            got_bytes = os.path.getsize(path)
            got_hash = sha256_file(path)
            want_hash = e.get("sha256") or ""
            want_bytes = e.get("bytes")
            size_ok = (want_bytes is None) or (got_bytes == want_bytes)
            hash_ok = bool(want_hash) and got_hash == want_hash
            ok = size_ok and hash_ok
            if not ok:
                if not size_ok:
                    failures.append(f"{name}: size {got_bytes} != manifest {want_bytes}")
                if not hash_ok:
                    failures.append(f"{name}: sha256 {got_hash} != manifest {want_hash or '(absent)'}")
            rows.append((name, f"{got_bytes:,}", got_hash[:12],
                         (want_hash or "-")[:12], "OK" if ok else "MISMATCH"))
    print_table(rows, ("文件", "字节数", "sha256[:12]", "manifest", "结果"))

    # a "runtime-only" release must not be able to claim weights it does not hash
    wit = man.get("weights_identical_to")
    if isinstance(wit, dict) and wit.get("baseline"):
        by_name = {e.get("name"): e for e in (man.get("files") or [])}
        for fname, key in ((ONNX_NAME, "onnx_sha256"), ("config.json", "config_sha256")):
            claim = wit.get(key)
            have = (by_name.get(fname) or {}).get("sha256")
            if not claim:
                failures.append(f"weights_identical_to.{key}: missing from manifest")
            elif claim != have:
                failures.append(f"weights_identical_to.{key} {str(claim)[:12]} != files[{fname}] "
                                f"{str(have)[:12]} -- manifest contradicts itself")
        if not failures:
            print(f"weights_identical_to: {wit['baseline']} "
                  f"(onnx {str(wit.get('onnx_sha256'))[:12]}, config {str(wit.get('config_sha256'))[:12]}) "
                  f"-> consistent with files[]")

    # delivery size gate: the onnx must fit the 9 MB on-device budget
    onnx_bytes = None
    for e in (man.get("files") or []):
        if e.get("name") == ONNX_NAME and e.get("path"):
            p = os.path.normpath(os.path.join(root, e["path"]))
            if os.path.isfile(p):
                onnx_bytes = os.path.getsize(p)
                break
    if onnx_bytes is None:
        failures.append(f"{ONNX_NAME}: not found -- cannot assert the 9 MB delivery gate")
        print(f"onnx 体积门: MISSING -> FAIL")
    else:
        ok = onnx_bytes <= ONNX_MAX_BYTES
        print(f"onnx 体积门: {onnx_bytes:,} B = {human_mb(onnx_bytes)} MB "
              f"(gate <= {human_mb(ONNX_MAX_BYTES)} MB) -> {'PASS' if ok else 'FAIL'}")
        if not ok:
            failures.append(f"{ONNX_NAME} {onnx_bytes} B > {ONNX_MAX_BYTES} B (9 MB gate)")

    print()
    if failures:
        print(f"VERDICT: FAIL  ({len(failures)} problem(s), {n_checked} file(s) checked)")
        for f_ in failures:
            print(f"  - {f_}")
        return 1
    print(f"VERDICT: PASS  ({n_checked} file(s) verified, hashes match, onnx within 9 MB)")
    return 0


# ---------------------------------------------------------------- self test
def _run_tool(argv, cwd):
    """Run this script as a subprocess so exit codes are the real CLI exit codes."""
    cmd = [sys.executable, os.path.abspath(__file__)] + argv
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def selftest(A, root):
    print(f"selftest (scratch root: {root})")
    sandbox = tempfile.mkdtemp(dir=root, prefix="sandbox_")
    print(f"  sandbox {sandbox}")
    results = []

    def case(name, expect_zero, argv, note=""):
        rc, out = _run_tool(argv + ["--root", sandbox], root)
        ok = (rc == 0) == expect_zero
        results.append((name, rc, "OK" if expect_zero else "MUST FAIL", "PASS" if ok else "FAIL"))
        print(f"  [{name}] exit {rc} (expected {'0' if expect_zero else '!=0'}) -> {'PASS' if ok else 'FAIL'}{note}")
        if not ok:
            print("    ---- tool output ----")
            for line in out.strip().splitlines():
                print("    " + line)
        return ok, out

    # ---- 1. 3 small files + one fake report.json (the task's minimum fixture)
    src = os.path.join(sandbox, "src")
    rep_dir = os.path.join(sandbox, "out", "eval", "gX")
    os.makedirs(rep_dir)
    files = {
        "text_side.pt": b"TEXT" * 900,
        "decoder.pt": b"DECO" * 900,
        "paradee_int8.onnx": b"ONNX" * 900,
    }
    os.makedirs(src)
    for n, b in files.items():
        with open(os.path.join(src, n), "wb") as f:
            f.write(b)
    with open(os.path.join(src, "config.json"), "w", encoding="utf-8") as f:
        json.dump({"voices": ["af_heart", "zf_002"], "vocab": ["a", "b"]}, f)
    fake_report = {
        "gate": "GX",
        "cer_student": {b: {"cer_mean": 0.1} for b in BUCKETS},
        "cer_teacher": {b: {"cer_mean": 0.09} for b in BUCKETS},
        "utmos_student": {b: {"mos_mean": 4.0} for b in BUCKETS},
        "utmos_teacher": {b: {"mos_mean": 4.2} for b in BUCKETS},
        "spk": {b: {"ratio": 1.01} for b in BUCKETS},
        "cs_student": {"cs": {"latin_recall_mean": 0.8}},
        "tone_zh": {"tone_error_rate": 0.086, "tone_error_rate_decisive": 0.0136, "n_syl": 5247},
        "dtw": {"dtw_l1": 1.0748, "raw_l1": 2.5676, "dur_delta_ms": 101.8},
        "verdict": {"dur_mae_ms": {"value": 3.74}}, "all_ok": False,
    }
    with open(os.path.join(rep_dir, "gX.report.json"), "w", encoding="utf-8") as f:
        json.dump(fake_report, f, indent=1)
    with open(os.path.join(rep_dir, "gX.report.md"), "w", encoding="utf-8") as f:
        f.write("# fake GX\n")
    with open(os.path.join(rep_dir, "rtf.json"), "w", encoding="utf-8") as f:
        json.dump({"threads": {"1": {"worst_rtf": 35.7}, "2": {"worst_rtf": 53.4}}}, f)
    print("  fixture: 3 files in src/ + config.json + gX.report.json/.md + rtf.json")

    base = ["--text-ckpt", os.path.join(src, "text_side.pt"),
            "--decoder", os.path.join(src, "decoder.pt"),
            "--onnx", os.path.join(src, "paradee_int8.onnx"),
            "--config", os.path.join(src, "config.json"),
            "--reports-dir", rep_dir, "--allow-no-git", "--note", "selftest fixture"]

    ok1, out1 = case("S1 freeze v9.9", True, ["--freeze", "--version", "v9.9"] + base)
    ok2, out2 = case("S2 verify v9.9 (clean)", True, ["--verify", "v9.9"])
    if ok1:
        print("    ---- S1 freeze table ----")
        show = False
        for line in out1.splitlines():
            if line.startswith("  WARN") or "clone " in line or "copy " in line:
                print("    " + line)
            if "sha256[:12]" in line:
                show = True
            if show:
                print("    " + line)
    # ---- 3. the manifest itself: field structure + metric extraction (not just hashes)
    man_path = os.path.join(sandbox, "baseline", "v9.9_manifest.json")
    man = json.load(open(man_path, encoding="utf-8"))
    gx = (man.get("metrics") or {}).get("gX") or {}
    checks = [
        ("baseline == v9.9", man.get("baseline") == "v9.9"),
        ("4 files hashed", len(man.get("files") or []) == 4),
        ("3 report files hashed", len(man.get("reports") or []) == 3),
        ("sha256 is 64 hex", all(len(e.get("sha256") or "") == 64 for e in man["files"])),
        ("frozen_at carries tz", bool(re.search(r"[+-]\d\d:\d\d$", man.get("frozen_at") or ""))),
        ("metrics[gX].dtw_l1 == 1.0748", gx.get("dtw_l1") == 1.0748),
        ("metrics[gX].cer_mean has 3 buckets", sorted(gx.get("cer_mean") or {}) == ["cs", "en", "zh"]),
        ("metrics[gX].utmos[en] == 4.0", (gx.get("utmos") or {}).get("en") == 4.0),
        ("metrics[gX].spk_ratio[zh] == 1.01", (gx.get("spk_ratio") or {}).get("zh") == 1.01),
        ("metrics[gX].cs_recall.student == 0.8", (gx.get("cs_recall") or {}).get("student") == 0.8),
        ("metrics[gX].tone.decisive == 0.0136", (gx.get("tone") or {}).get("decisive") == 0.0136),
        ("metrics[gX].tone.all_syllables == 0.086", (gx.get("tone") or {}).get("all_syllables") == 0.086),
        ("provenance keeps original path", (man["provenance"]["sources"]["text_side.pt"]["from"]
                                           .endswith("src/text_side.pt"))),
        ("metrics.rtf[1t] == 35.7", (man["metrics"].get("rtf") or {}).get("1t") == 35.7),
        ("_sources points at frozen files", man["metrics"]["_sources"].get("rtf") == "reports/rtf.json"),
        ("tool.schema == 2", (man.get("tool") or {}).get("schema") == SCHEMA),
    ]
    man_ok = all(ok for _, ok in checks)
    print("  [S3 manifest structure + metrics snapshot]"
          f" {sum(ok for _, ok in checks)}/{len(checks)} assertions -> {'PASS' if man_ok else 'FAIL'}")
    for label, ok in checks:
        if not ok:
            print(f"    FAILED: {label}")
    results.append(("S3 manifest fields + metrics", 0 if man_ok else 1, "0", "PASS" if man_ok else "FAIL"))

    case("S4 re-freeze v9.9 (must refuse)", False, ["--freeze", "--version", "v9.9"] + base)

    # ---- 4. tamper exactly ONE byte of the frozen copy, expect verify to go red
    victim = os.path.join(sandbox, "checkpoints", "baseline_v9.9", "config.json")
    raw = bytearray(open(victim, "rb").read())
    off = len(raw) // 2
    before, raw[off] = raw[off], raw[off] ^ 0x01
    open(victim, "wb").write(bytes(raw))
    print(f"  tampered 1 byte of checkpoints/baseline_v9.9/config.json "
          f"(offset {off}: 0x{before:02x} -> 0x{raw[off]:02x}, size unchanged)")
    ok4, out4 = case("S5 verify after 1-byte tamper", False, ["--verify", "v9.9"])
    if ok4:
        for line in out4.splitlines():
            if line.startswith("  config") or line.startswith("VERDICT") or "!= manifest" in line:
                print("    " + line)

    # ---- 5. oversize onnx: freeze warns, verify must fail the 9 MB gate
    big = os.path.join(sandbox, "src_big")
    os.makedirs(big)
    for n in ("text_side.pt", "decoder.pt", "config.json"):
        shutil.copy2(os.path.join(src, n), os.path.join(big, n))
    with open(os.path.join(big, "paradee_int8.onnx"), "wb") as f:
        f.write(b"\0" * (ONNX_MAX_BYTES + 500_000))
    base_big = list(base)
    base_big[base_big.index("--onnx") + 1] = os.path.join(big, "paradee_int8.onnx")
    ok5, out5 = case("S6 freeze oversize onnx (warns, freezes)", True,
                    ["--freeze", "--version", "v9.10"] + base_big)
    if ok5:
        for line in out5.splitlines():
            if "WARN" in line:
                print("    " + line)
    ok6, out6 = case("S7 verify oversize onnx (9 MB gate)", False, ["--verify", "v9.10"])
    if ok6:
        for line in out6.splitlines():
            if "体积门" in line or line.startswith("VERDICT") or "9 MB gate" in line:
                print("    " + line)

    # ---- 6. runtime-only release: --weights-identical-to + --include (the v1.2.2 recipe)
    rt_src = os.path.join(sandbox, "scripts")
    os.makedirs(rt_src, exist_ok=True)
    rt_file = os.path.join(rt_src, "paradee_zh.py")
    with open(rt_file, "w", encoding="utf-8") as f:
        f.write("# fake runtime\nEDGE_HEAD_KEEP_MS = 50\n")
    rt_extra = ["--include", rt_file, "--weights-identical-to", "v9.9"]
    ok9, out9 = case("S9 freeze v9.11 (weights-identical-to v9.9 + --include)", True,
                     ["--freeze", "--version", "v9.11"] + base + rt_extra)
    if ok9:
        for line in out9.splitlines():
            if "weights-identical preflight" in line or "runtime/" in line:
                print("    " + line)
    man11 = json.load(open(os.path.join(sandbox, "baseline", "v9.11_manifest.json"), encoding="utf-8"))
    wit = man11.get("weights_identical_to") or {}
    rt_frozen = os.path.join(sandbox, "checkpoints", "baseline_v9.11", "runtime", "paradee_zh.py")
    onnx_entry = next((e for e in man11["files"] if e["name"] == ONNX_NAME), {})
    cfg_entry = next((e for e in man11["files"] if e["name"] == "config.json"), {})
    checks9 = [
        ("weights_identical_to.baseline == v9.9", wit.get("baseline") == "v9.9"),
        ("weights_identical_to.onnx == files[onnx]",
         wit.get("onnx_sha256") == onnx_entry.get("sha256")),
        ("weights_identical_to.config == files[config]",
         wit.get("config_sha256") == cfg_entry.get("sha256")),
        ("runtime[] has exactly 1 entry", len(man11.get("runtime") or []) == 1),
        ("runtime copy on disk matches runtime[]",
         os.path.isfile(rt_frozen) and sha256_file(rt_frozen) == (man11.get("runtime") or [{}])[0].get("sha256")),
        ("runtime path points into the snapshot",
         (man11.get("runtime") or [{}])[0].get("path", "").endswith("baseline_v9.11/runtime/paradee_zh.py")),
        ("provenance runtime_sources are repo-relative (not absolute)",
         all(not os.path.isabs(p) for p in (man11.get("provenance", {}).get("runtime_sources") or {}).values())),
        ("provenance sources/reports are repo-relative (not absolute)",
         not os.path.isabs(man11.get("provenance", {}).get("reports_dir") or "")
         and all(not os.path.isabs(v.get("from", ""))
                 for v in (man11.get("provenance", {}).get("sources") or {}).values())
         and all(not os.path.isabs(p)
                 for p in (man11.get("provenance", {}).get("reports_sources") or {}).values())),
        ("supersedes recorded", man11.get("supersedes") is None),
    ]
    rt_ok = all(ok for _, ok in checks9)
    print(f"  [S9b weights_identical_to + runtime[] fields] {sum(ok for _, ok in checks9)}/{len(checks9)}"
          f" -> {'PASS' if rt_ok else 'FAIL'}")
    for label, ok in checks9:
        if not ok:
            print(f"    FAILED: {label}")
    results.append(("S9b weights_identical_to + runtime[]", 0 if rt_ok else 1, "0",
                    "PASS" if rt_ok else "FAIL"))

    case("S10 verify v9.11 (runtime hashed)", True, ["--verify", "v9.11"])
    raw_rt = bytearray(open(rt_frozen, "rb").read())
    raw_rt[len(raw_rt) // 2] ^= 0x01
    open(rt_frozen, "wb").write(bytes(raw_rt))
    print("  tampered 1 byte of checkpoints/baseline_v9.11/runtime/paradee_zh.py")
    case("S11 verify v9.11 after runtime tamper (must go red)", False, ["--verify", "v9.11"])

    # a foreign onnx must ABORT *before* anything is written: claiming "no new weights" is a check
    ok12, _ = case("S12 freeze v9.12 (weights differ -> must refuse)",
                   False, ["--freeze", "--version", "v9.12"] + base_big + ["--weights-identical-to", "v9.9"])
    no_leftovers = not os.path.exists(os.path.join(sandbox, "baseline", "v9.12_manifest.json")) and \
        not os.path.exists(os.path.join(sandbox, "checkpoints", "baseline_v9.12")) and \
        not os.path.exists(os.path.join(sandbox, "checkpoints", ".staging_baseline_v9.12"))
    print(f"  [S12b nothing written by the refused freeze] -> {'PASS' if no_leftovers else 'FAIL'}")
    results.append(("S12b no leftovers after ABORT", 0 if no_leftovers else 1, "0",
                    "PASS" if no_leftovers else "FAIL"))

    # ---- 7. the real v1.0 baseline must still verify (tool口径 == frozen v1.0)
    print()
    rc0, out0 = _run_tool(["--verify", "v1.0"], os.path.dirname(os.path.abspath(__file__)) + "/..")
    real_ok = rc0 == 0
    print(f"  [S8 verify real v1.0] exit {rc0} -> {'PASS' if real_ok else 'FAIL'}")
    if not real_ok:
        for line in out0.strip().splitlines():
            print("    " + line)
    results.append(("S8 verify v1.0 (real repo)", rc0, "0", "PASS" if real_ok else "FAIL"))

    print()
    print_table(results, ("case", "exit", "expected", "结果"))
    all_ok = all(r[3] == "PASS" for r in results)
    global _KEEP_SANDBOX
    _KEEP_SANDBOX = not all_ok
    if all_ok:
        shutil.rmtree(sandbox, ignore_errors=True)
        print(f"\nSELFTEST PASS (sandbox removed: {sandbox})")
        return 0
    print(f"\nSELFTEST FAIL -- sandbox kept for inspection: {sandbox}")
    return 1


# ---------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Freeze / verify a read-only baseline snapshot (baseline/<version>_manifest.json).",
        epilog="examples:\n"
               "  %(prog)s --freeze --version v1.1 --text-ckpt X --decoder Y --onnx Z --config C "
               "--reports-dir out/eval/g3 --rtf out/reports/rtf.json\n"
               "  %(prog)s --verify v1.0\n"
               "  %(prog)s --selftest\n",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", action="store_true", help="create checkpoints/baseline_<v>/ + manifest")
    mode.add_argument("--verify", metavar="VERSION", help="recompute sha256 of a frozen baseline; exit!=0 on any mismatch")
    mode.add_argument("--selftest", action="store_true", help="freeze+verify+tamper in a throw-away dir")

    ap.add_argument("--version", help="baseline version for --freeze, e.g. v1.1")
    ap.add_argument("--text-ckpt", help="文本端 checkpoint source")
    ap.add_argument("--decoder", help="解码器 checkpoint source")
    ap.add_argument("--onnx", help="交付 int8 onnx source (must be <= 9 MB to pass --verify)")
    ap.add_argument("--config", help="delivery config.json source")
    ap.add_argument("--reports-dir", help="dir holding *.report.json (e.g. out/eval/g3)")
    ap.add_argument("--rtf", help="rtf.json source (default: <reports-dir>/rtf.json if present)")
    ap.add_argument("--note", default="", help="free-text provenance note stored in the manifest")
    ap.add_argument("--supersedes", default=None, help="version this one replaces (e.g. v1.0)")
    ap.add_argument("--weights-identical-to", default=None, metavar="VERSION",
                    help="assert the onnx+config hashes equal baseline/<VERSION> before freezing "
                         "(runtime-only release; ABORTs on any difference)")
    ap.add_argument("--include", action="append", default=[], metavar="PATH",
                    help="extra repo-relative file whose bytes ARE the release (repeatable); "
                         "copied to <snapshot>/runtime/ and hashed into runtime[]")
    ap.add_argument("--allow-no-git", action="store_true",
                    help="allow --freeze outside a git checkout (recorded as git_commit=null)")
    ap.add_argument("--root", default=None,
                    help="repo root override (default: parent of scripts/); used by --selftest")
    A = ap.parse_args(argv)

    root = os.path.abspath(A.root) if A.root else repo_root_default()

    if A.freeze:
        for k in ("version", "text_ckpt", "decoder", "onnx", "config", "reports_dir"):
            if not getattr(A, k):
                ap.error(f"--freeze needs --{k.replace('_', '-')}")
        return freeze(A, root)
    if A.selftest:
        # never touch the caller's --root: build the sandbox next to this repo's .tmp/bench
        scratch = os.path.join(repo_root_default(), ".tmp", "bench")
        os.makedirs(scratch, exist_ok=True)
        tmp_root = tempfile.mkdtemp(dir=scratch, prefix="freeze_")
        try:
            return selftest(A, tmp_root)
        finally:
            if not _KEEP_SANDBOX:
                shutil.rmtree(tmp_root, ignore_errors=True)
    return verify(A.verify, root)


if __name__ == "__main__":
    sys.exit(main())
