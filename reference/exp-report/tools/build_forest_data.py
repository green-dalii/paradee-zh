#!/usr/bin/env python3
"""Read-only dump of the paired-UTMOS forest arms (deck F1) into a flat JSON.
Handles both verdict shapes: {bucket:{delta,ci_lo,ci_hi}} and {bucket:float, bucket_ci:[lo,hi]}."""
import json, os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
B = os.path.join(ROOT, ".tmp", "bench")

def load(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print("LOAD FAIL", p, e, file=__import__("sys").stderr)
        return {}

def pair(bucket, f):
    """-> [delta, lo, hi] or None"""
    if not f or bucket not in f:
        return None
    v = f[bucket]
    if isinstance(v, dict):
        d = v.get("delta")
        if d is None:
            return None
        if isinstance(v.get("ci"), (list, tuple)) and len(v["ci"]) == 2:
            return [d, v["ci"][0], v["ci"][1]]
        lo, hi = v.get("ci_lo"), v.get("ci_hi")
        return [d, lo, hi] if lo is not None and hi is not None else [d, None, None]
    d = v
    ci = f.get(bucket + "_ci")
    if ci and len(ci) == 2:
        return [d, ci[0], ci[1]]
    return [d, None, None]

v7 = load(B + "/night/V7_VERDICT.json").get("utmos_paired_vs_v11", {})
v7b = load(B + "/night/V7B_VERDICT.json").get("utmos_paired_vs_v11", {})
v3b1 = load(B + "/night/V3B1_VERDICT.json").get("utmos_paired_vs_v11", {})
v6 = load(B + "/night/V6_VERDICT.json")
v6r = v6.get("rulers", {}).get("UTMOS_paired_vs_v11", {}) or v6.get("utmos_pair", {})
v4 = load(B + "/v2/tonerep_v4_pair.json").get("buckets", {})
ons = load(B + "/night/ONSETW_VERDICT.json").get("measured", {}).get("utmos_paired_vs_v11", {})
p2k = load(B + "/night/paired_2k.json").get("buckets", {})
v5 = load(B + "/night/V5_VERDICT.json").get("utmos_paired_vs_v11", {})
fa = load(B + "/night/FULL_ARM_VERDICT.json").get("utmos_delta", {})
E8 = {"zh": (-0.058, -0.015), "cs": (-0.056, -0.019)}

arms = [
    ("D v3+边界层", {"zh": pair("zh", v3b1), "cs": pair("cs", v3b1)}, "night/V3B1_VERDICT.json"),
    ("B1 边界层", {"zh": pair("zh", v7b), "cs": pair("cs", v7b)}, "night/V7B_VERDICT.json"),
    ("v7 叠加 2k", {"zh": pair("zh", v7), "cs": pair("cs", v7)}, "night/V7_VERDICT.json"),
    ("v6 纯时长", {"zh": pair("zh", v6r), "cs": pair("cs", v6r)}, "night/V6_VERDICT.json"),
    ("v4 F0+时长", {"zh": pair("zh", v4), "cs": pair("cs", v4)}, "v2/tonerep_v4_pair.json"),
    ("B 加权 2k (=v1.2)", {"zh": pair("zh", ons), "cs": pair("cs", ons)}, "night/ONSETW_VERDICT.json"),
    ("A 普通 2k", {"zh": pair("zh", p2k), "cs": pair("cs", p2k)}, "night/paired_2k.json"),
    ("v5 cs 重夹", {"zh": pair("zh", v5), "cs": pair("cs", v5)}, "night/V5_VERDICT.json"),
    ("8k 满臂", {"zh": [fa.get("zh"), E8["zh"][0], E8["zh"][1]] if fa.get("zh") is not None else None,
                 "cs": [fa.get("cs"), E8["cs"][0], E8["cs"][1]] if fa.get("cs") is not None else None},
     "night/FULL_ARM_VERDICT.json"),
]
out = []
for lab, d, src in arms:
    out.append({"arm": lab, "zh": d.get("zh"), "cs": d.get("cs"), "src": src})

with open(os.path.join(B, "forest_arms_dump.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
for r in out:
    print(r["arm"], "| zh", r["zh"], "| cs", r["cs"], "|", r["src"])
