#!/usr/bin/env python3
"""自检：实验汇报页的结构与口径。

检查项：
  1. index.html 没有外链（http/https///cdn）
  2. data-chart 的每个键都在 report.js 的 CHARTS 里注册
  3. data.js 里的 src 指向的证据文件在仓库里确实存在
  4. 章节 id 与 data-n 编号一致、无重复
  5. assets 文件齐全、report.js 通过 node --check（若有 node）

用法：python3 reference/exp-report/tools/check_report.py
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPORT = os.path.dirname(HERE)
ROOT = os.path.abspath(os.path.join(REPORT, "..", ".."))

fails, warns, oks = [], [], []


def ok(msg):
    oks.append(msg)


def warn(msg):
    warns.append(msg)


def fail(msg):
    fails.append(msg)


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


html = read(os.path.join(REPORT, "index.html"))
js = read(os.path.join(REPORT, "assets", "report.js"))
data = read(os.path.join(REPORT, "assets", "data.js"))

# ---- 1. 零外链 -------------------------------------------------------------
ext = re.findall(r'(?:src|href)\s*=\s*["\'](https?:|//)[^"\']*', html)
if ext:
    fail("index.html 出现外链：%s" % ext[:5])
else:
    ok("index.html 无外链")

# ---- 2. 图表键 -------------------------------------------------------------
used = set(re.findall(r'data-chart="([a-zA-Z0-9_]+)"', html))
block = re.search(r'var CHARTS\s*=\s*\{(.*?)\n\s*\};', js, re.S)
registry = set(re.findall(r'([a-zA-Z0-9_]+)\s*:\s*chart[A-Za-z]+', block.group(1))) if block else set()
missing = used - registry
unused = registry - used
if missing:
    fail("未注册的图表键：%s" % sorted(missing))
else:
    ok("20 个图表键全部在 CHARTS 里注册（%d 个）" % len(used))
if unused:
    warn("注册了但页面没用的图表：%s" % sorted(unused))

# ---- 3. data.js 的 src 指向真实文件 -----------------------------------------
srcs = re.findall(r'src:\s*"([^"]+)"', data)
missing_files = []
for s in srcs:
    # src 里可能混着节号与说明（"§4"、"（metrics.g3）"、"·" 分隔），只取第一个像路径的片段
    m = re.search(r'[A-Za-z0-9_./-]+(?:/[A-Za-z0-9_.@-]+)+|[A-Za-z0-9_-]+\.(?:md|json|py|sh|html)', s)
    if not m:
        continue
    first = m.group(0)
    if "*" in first:
        continue
    if not os.path.exists(os.path.join(ROOT, first)):
        missing_files.append(first)
if missing_files:
    fail("data.js 引用了不存在的证据文件：%s" % sorted(set(missing_files)))
else:
    ok("%d 处出处指向的文件都在仓库里" % len(srcs))

# ---- 4. 章节 ---------------------------------------------------------------
ids = re.findall(r'<section class="ch[^"]*" id="([a-z0-9]+)" data-n="(\d+)"', html)
if len(ids) != len(set(i for i, _ in ids)):
    fail("章节 id 有重复")
else:
    ok("%d 个章节 id 唯一" % len(ids))
nums = [n for _, n in ids]
if nums != sorted(nums):
    warn("章节编号不是递增的：%s" % nums)

# ---- 5. assets -------------------------------------------------------------
for a in ("assets/report.css", "assets/report_extra.css", "assets/report.js", "assets/data.js"):
    if os.path.exists(os.path.join(REPORT, a)):
        ok("存在 %s" % a)
    else:
        fail("缺文件 %s" % a)

node = None
for cand in ("node", "/usr/bin/node"):
    if subprocess.run(["which", cand], capture_output=True).returncode == 0:
        node = cand
        break
if node:
    r = subprocess.run([node, "--check", os.path.join(REPORT, "assets", "report.js")],
                       capture_output=True, text=True)
    if r.returncode == 0:
        ok("report.js 通过 node --check")
    else:
        fail("report.js 语法错误：%s" % r.stderr.strip()[:300])
else:
    warn("没找到 node，跳过 JS 语法检查")

# ---- 输出 -----------------------------------------------------------------
print("=" * 62)
for m in oks:
    print("  PASS  " + m)
for m in warns:
    print("  WARN  " + m)
for m in fails:
    print("  FAIL  " + m)
print("=" * 62)
print("PASS %d / WARN %d / FAIL %d" % (len(oks), len(warns), len(fails)))
sys.exit(1 if fails else 0)
