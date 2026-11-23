#!/usr/bin/env python3
"""reference/exp-report 的结构门：结构、来源、图表键、插画、脚本语法。

用法: python3 tools/check_report.py
退出码 0 = 通过。
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
HTML = ROOT / "index.html"

results = []


def ok(name, detail=""):
    results.append(("PASS", name, detail))


def warn(name, detail=""):
    results.append(("WARN", name, detail))


def fail(name, detail=""):
    results.append(("FAIL", name, detail))


html = HTML.read_text(encoding="utf-8")

# 1. 零外链
ext = re.findall(r'(?:href|src)="(https?://[^"]+)"', html)
if ext:
    fail("index.html 无外链", str(ext[:5]))
else:
    ok("index.html 无外链")

# 2. 章节 id 唯一
ids = re.findall(r'<section[^>]*id="([^"]+)"', html)
if len(ids) == len(set(ids)):
    ok("章节 id 唯一", f"{len(ids)} 章")
else:
    fail("章节 id 唯一", str(ids))

# 3. 资产齐全
for rel in ["assets/report.css", "assets/report.js", "assets/charts_main.js", "assets/data.js", "NARRATIVE.md"]:
    if (ROOT / rel).exists():
        ok(f"存在 {rel}")
    else:
        fail(f"存在 {rel}")

# 4. JS 语法
for rel in ["assets/report.js", "assets/charts_main.js"]:
    r = subprocess.run(["node", "--check", str(ROOT / rel)], capture_output=True, text=True)
    if r.returncode == 0:
        ok(f"{rel} 通过 node --check")
    else:
        fail(f"{rel} 通过 node --check", r.stderr.strip()[:200])

# 5. 图表键：页面用的 ⊆ 引擎注册的
used = set(re.findall(r'data-chart="([^"]+)"', html))
reg = set(re.findall(r'(\w+):\s*chart\w+', (ROOT / "assets" / "report.js").read_text(encoding="utf-8")))
main = (ROOT / "assets" / "charts_main.js").read_text(encoding="utf-8")
reg_main = set(re.findall(r'(\w+):\s*chart\w+', main.split("window.RD_CHARTS")[-1]))
reg |= reg_main
missing = sorted(used - reg)
unused = sorted(reg - used)
if missing:
    fail("未注册的图表键", str(missing))
else:
    ok("页面用到的图表键都已注册", f"{len(used)} 个")
if unused:
    warn("注册了但页面没用", str(unused))
else:
    ok("没有闲置的图表注册")

# 6. 出处指向的文件都在仓库里
srcs = re.findall(r'<span class="src">([^<]+)</span>', html)
paths = []
for s in srcs:
    for part in re.split(r"[\s·]+", s):
        part = part.strip("，。;；、（）()")
        if re.match(r"^[\w\-./]+\.(md|json|py|sh|js|html|ts|txt|yaml|yml)$", part):
            paths.append(part)
missing_files = sorted({p for p in paths if not (REPO / p).exists() and not (REPO / "reference" / p).exists()})
if missing_files:
    fail("出处文件都存在", str(missing_files))
else:
    ok("出处文件都存在", f"{len(set(paths))} 个路径")

# 7. Plotter 插画：源文件 ↔ 内联进 index.html
figs = sorted((ROOT / "assets" / "fig").glob("*.svg"))
bad = []
for f in figs:
    svg = f.read_text(encoding="utf-8")
    if 'viewBox="0 0 560 440"' not in svg:
        bad.append(f"{f.name}: 画布不是 560×440")
    if "currentColor" not in svg:
        bad.append(f"{f.name}: 没有用 currentColor")
    m = re.search(r'aria-label="([^"]*)"', svg)
    if not m or m.group(1) not in html:
        bad.append(f"{f.name}: 没有内联进 index.html")
inline_n = html.count('class="plotfig"')
if inline_n != len(figs):
    bad.append(f"内联数量 {inline_n} ≠ 源文件 {len(figs)}")
if re.search(r"<!--FIG:[a-z0-9\-]+-->", html):
    bad.append("还有没内联的 <!--FIG:--> 标记（跑 tools/build_figs.py）")
if bad:
    fail("插画：源文件/内联一致", "; ".join(bad))
else:
    ok("插画：源文件/内联一致", f"{len(figs)} 张")

# 8. 零 web font / 零 CDN
if re.search(r'@import|<link[^>]+fonts\.', html):
    fail("零网络字体")
else:
    ok("零网络字体")

# 9. 结构门
counts = {"PASS": 0, "WARN": 0, "FAIL": 0}
print("=" * 62)
for kind, name, detail in results:
    counts[kind] += 1
    line = f"  {kind}  {name}"
    if detail:
        line += f" — {detail}"
    print(line)
print("=" * 62)
print(f"PASS {counts['PASS']} / WARN {counts['WARN']} / FAIL {counts['FAIL']}")
sys.exit(1 if counts["FAIL"] else 0)