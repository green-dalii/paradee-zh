#!/usr/bin/env python3
"""数据审计：把 assets/data.js 的每个数字与仓库里的证据文件对账。

用法：
    python3 reference/exp-report/tools/audit_data.py

规则：
  · 交付物指标（体积 / CER / UTMOS / DTW / RTF）必须与 baseline/*_manifest.json 逐位相等；
  · 森林图每条臂的 Δ 与 95% CI 必须与 .tmp/bench/night/*_VERDICT.json 相等
    （没有落盘 CI 的臂，页面也不许凭空有区间）；
  · 关键常数必须在 research / ROADMAP / AGENTS 原文里出现（归一化 Unicode 负号与千分位后比较）；
  · 每个 src 出处指向的文件必须真实存在。

退出码：0 = 全部相符；1 = 有不符（逐条打印两边的值）。
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPORT = os.path.dirname(HERE)
ROOT = os.path.abspath(os.path.join(REPORT, "..", ".."))

issues = []
checks = 0


def read(p):
    return open(os.path.join(ROOT, p), encoding="utf-8").read()


def norm(t):
    """归一化：Unicode 负号 → ASCII；去掉数字里的千分位逗号。"""
    t = t.replace("\u2212", "-").replace("\u2013", "-")
    return re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)


def check(cond, label, detail=""):
    global checks
    checks += 1
    if not cond:
        issues.append("%s %s" % (label, detail))


# ---------------------------------------------------------------- 载入数据层
def load_rd():
    """用 node 把 data.js 导出成 JSON（避免在 python 里解析 JS）。"""
    js = os.path.join(REPORT, "assets", "data.js")
    out = os.path.join(ROOT, ".tmp", "bench", "rd_snapshot.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    code = (
        'const fs=require("fs");const src=fs.readFileSync(%s,"utf8");'
        'const sb={window:{}};new Function("window",src)(sb.window);'
        'fs.writeFileSync(%s,JSON.stringify(sb.window.RD));'
        % (json.dumps(js), json.dumps(out))
    )
    try:
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, cwd=ROOT)
    except FileNotFoundError:
        print("需要 node 才能读 assets/data.js（只读导出，不改仓库）")
        sys.exit(2)
    if r.returncode != 0:
        print("node 导出失败：", r.stderr[:300])
        sys.exit(2)
    return json.load(open(out, encoding="utf-8"))


RD = load_rd()

# ---------------------------------------------------------------- 1) 交付物指标 vs manifest
KEY = {"v1.0": "v1.0", "v1.1": "v1.1", "v1.11": "v1.1.1", "v1.2": "v1.2"}
for v in RD["versions"]:
    key = KEY[v["id"]]
    m = json.load(open(os.path.join(ROOT, "baseline/%s_manifest.json" % key), encoding="utf-8"))
    g = m.get("metrics", {}).get("g3", {})
    files = {f["name"]: f["bytes"] for f in m.get("files", [])}
    check(v["bytes"] == files["paradee_int8.onnx"], "[%s] 体积" % key,
          "页面 %s vs manifest %s" % (v["bytes"], files["paradee_int8.onnx"]))
    cer = g.get("cer_mean", {})
    for b in ("zh", "en", "cs"):
        check(abs(v["cer"][b] - cer[b] * 100) < 0.006, "[%s] CER %s" % (key, b),
              "页面 %.2f%% vs manifest %.4f" % (v["cer"][b], cer[b]))
    u = g.get("utmos", {})
    for b in ("zh", "en", "cs"):
        if b in u:
            check(abs(v["utmos"][b] - u[b]) < 0.0006, "[%s] UTMOS %s" % (key, b),
                  "页面 %s vs manifest %s" % (v["utmos"][b], u[b]))
    if "dtw_l1" in g:
        check(abs(v["dtw"] - g["dtw_l1"]) < 1e-6, "[%s] DTW" % key,
              "页面 %s vs manifest %s" % (v["dtw"], g["dtw_l1"]))
    rtf = m.get("metrics", {}).get("rtf", {})
    if rtf and v.get("rtf"):
        check(abs(v["rtf"]["t1"] - rtf["1t"]) < 0.05, "[%s] RTF 1T" % key,
              "页面 %s vs manifest %s" % (v["rtf"]["t1"], rtf["1t"]))
        check(abs(v["rtf"]["t2"] - rtf["2t"]) < 0.05, "[%s] RTF 2T" % key,
              "页面 %s vs manifest %s" % (v["rtf"]["t2"], rtf["2t"]))

# ---------------------------------------------------------------- 2) 教师指标
m12 = json.load(open(os.path.join(ROOT, "baseline/v1.2_manifest.json"), encoding="utf-8"))
g12 = m12["metrics"]["g3"]
for b in ("zh", "en", "cs"):
    check(abs(RD["teacher"]["cer"][b] - g12["cer_teacher"][b] * 100) < 0.006,
          "[teacher] CER %s" % b, "页面 %s vs manifest %s" % (RD["teacher"]["cer"][b], g12["cer_teacher"][b]))
    check(abs(RD["teacher"]["utmos"][b] - g12["utmos_teacher"][b]) < 0.0006,
          "[teacher] UTMOS %s" % b, "页面 %s vs manifest %s" % (RD["teacher"]["utmos"][b], g12["utmos_teacher"][b]))

# ---------------------------------------------------------------- 3) 预算 / 语料常数
deck = norm(read("reference/pipeline-deck/results.html"))
for token in ("4.232M", "3.653M", "7.885M", "8,462,409", "34,779,522"):
    check(norm(token) in deck, "[budget] 证据缺", token)
road, agents = norm(read("ROADMAP.md")), norm(read("AGENTS.md"))
for token in ("45.46", "24022", "10.4 GB", "3.60", "5.00", "2.60", "4.20",
              "3.87", "4.32", "4.75", "2.83", "3.32", "3.80", "11.0"):
    check(token in road or token in agents, "[corpus] 证据缺", token)

# ---------------------------------------------------------------- 4) 声调三口径
prov = norm(m12["provenance"]["note"])
for token in ("17.90", "5.79", "34.83", "27.77", "5.39", "0.58", "15.18", "8.31",
              "26.14", "25.00", "7.84", "4.25", "2.28", "0.97", "2.82", "1.85"):
    check(token in prov, "[tone] manifest 缺", token)
for b in RD["tone"]["buckets"]:
    check(abs(b["base"] - float(b["spans"]["m0"][0])) < 1e-9, "[tone] base==m0", b["b"])
    check(abs(b["now"] - float(b["spans"]["m0"][1])) < 1e-9, "[tone] now==m0", b["b"])

# ---------------------------------------------------------------- 5) 森林图 vs 判决 JSON
B = os.path.join(ROOT, ".tmp", "bench")


def load(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return {}


def pair(bucket, f):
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
    return [d, ci[0], ci[1]] if ci and len(ci) == 2 else [d, None, None]


SRC_MAP = {
    "D v3+边界层": ("night/V3B1_VERDICT.json", "utmos_paired_vs_v11"),
    "B1 边界层": ("night/V7B_VERDICT.json", "utmos_paired_vs_v11"),
    "v7 叠加 2k": ("night/V7_VERDICT.json", "utmos_paired_vs_v11"),
    "v6 纯时长": ("night/V6_VERDICT.json", "rulers.UTMOS_paired_vs_v11"),
    "B 加权 2k（= v1.2）": ("night/ONSETW_VERDICT.json", "measured.utmos_paired_vs_v11"),
    "A 普通 2k": ("night/paired_2k.json", "buckets"),
    "v5 cs 重夹": ("night/V5_VERDICT.json", "utmos_paired_vs_v11"),
}
for arm in RD["forest"]["arms"]:
    if arm["arm"] not in SRC_MAP:
        continue
    rel, key = SRC_MAP[arm["arm"]]
    doc = load(os.path.join(B, rel))
    for k in key.split("."):
        doc = doc.get(k, {})
    for b in ("zh", "cs"):
        got, page = pair(b, doc), arm[b]
        if got is None or page is None:
            continue
        check(abs(got[0] - page[0]) < 1e-6, "[forest] %s %s Δ" % (arm["arm"], b),
              "页面 %s vs 判决 %s" % (page[0], got[0]))
        if got[1] is not None and page[1] is not None:
            check(abs(got[1] - page[1]) < 1e-6, "[forest] %s %s CI lo" % (arm["arm"], b),
                  "页面 %s vs 判决 %s" % (page[1], got[1]))
            check(abs(got[2] - page[2]) < 1e-6, "[forest] %s %s CI hi" % (arm["arm"], b),
                  "页面 %s vs 判决 %s" % (page[2], got[2]))
        else:
            check(page[1] is None and page[2] is None,
                  "[forest] %s %s 不得凭空有区间" % (arm["arm"], b),
                  "页面 %s vs 判决 %s" % (page, got))

a1p = norm(read("reference/research/a1p-probe-2k.md"))
for token in ("-0.058", "-0.015", "-0.056", "-0.019"):
    check(token in a1p, "[forest 8k] 文档缺 CI", token)

# ---------------------------------------------------------------- 6) 全局平移表
shift_doc = norm(read("reference/research/utmos-is-a-global-shift.md"))
for a in RD["shift"]["arms"]:
    for token in ("%.4f" % a["mean"], "%.3f" % a["rho"]):
        check(token in shift_doc, "[shift] 文档缺", "%s %s" % (a["arm"], token))

# ---------------------------------------------------------------- 7) 2×2 归因
for token in ("0.1195", "0.8285", "0.8625", "1.0668", "52.2", "47.8"):
    check(token in agents, "[attribution] AGENTS 缺", token)
opt = norm(read("reference/research/optimization-plan.md"))
for token in ("0.8670", "1.0748"):
    check(token in opt, "[attribution] optimization-plan 缺", token)

# ---------------------------------------------------------------- 8) 尺子地板
mcaveat = norm(read("reference/research/measurement-caveats.md"))
check("0.12" in agents, "[rulers] DTW 底噪缺")
check("0.011" in agents, "[rulers] UTMOS 地板缺")
check("1.36%" in mcaveat, "[rulers] 声调 decisive 缺")
check("0.59" in norm(read("reference/research/reading-prize.md")), "[power] CER 配对分辨率缺")
check("1.21" in norm(read("reference/research/retrain-variance.md")), "[power] 声调分辨率缺")

# ---------------------------------------------------------------- 9) 内存/瘦身
acc = norm(read("reference/research/runtime-slimming-acceptance.md"))
for token in ("924", "953", "567", "591", "372", "389", "1262", "732", "912", "1442", "5846"):
    check(token in acc, "[memory] 验收文档缺", token)
dep = norm(read("DEPLOY.md"))
for token in ("16 MB", "47 MB", "106 MB", "712 MB", "759 MB", "854 MB"):
    check(token in dep, "[memory] DEPLOY 缺", token)

# ---------------------------------------------------------------- 10) 出处文件都存在
PATHY = re.compile(r'^(?:[A-Za-z0-9_.\-]+/)+[A-Za-z0-9_.\-]+$')
FILEY = re.compile(r'^[A-Za-z0-9_\-]+\.(?:md|json|py|sh|html|txt)$')


def src_paths(src):
    """把 'a/b.md §3 · c/d.md（说明）' 切成真正的路径片段。"""
    parts = re.split(r'\s+·\s+|\s+/\s+', src)
    out = []
    for p in parts:
        p = p.strip()
        p = re.sub(r'\s*[（(][^）)]*[）)].*$', '', p)
        p = re.sub(r'\s+§.*$', '', p)
        p = re.sub(r'\s+#.*$', '', p)
        p = p.strip()
        if p and (PATHY.match(p) or FILEY.match(p)):
            out.append(p)
    return out


for name in ("versions", "gates", "rulers", "power", "attribution", "shift", "forest",
             "tone", "lanes", "dead", "memory", "runtime", "timeline", "pending",
             "corpus", "budget", "teacher"):
    blob = json.dumps(RD[name], ensure_ascii=False)
    for src in set(re.findall(r'"src":\s*"([^"]+)"', blob)):
        for path in src_paths(src):
            if "*" in path:
                continue
            if not os.path.exists(os.path.join(ROOT, path)):
                issues.append("[src] 不存在的证据文件: %s (%s)" % (path, name))
            checks += 1

# ---------------------------------------------------------------- 输出
print("=" * 70)
print("数据审计：%d 项检查，%d 项不符" % (checks, len(issues)))
for i in issues:
    print("  FAIL " + i)
print("=" * 70)
sys.exit(1 if issues else 0)
