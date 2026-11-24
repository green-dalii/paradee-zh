#!/usr/bin/env python3
"""reference/exp-report 的「黑话与叙事」门。

这一页写给外行：正文不许出现行话缩写；每章必须是问句、必须有一句「记住这句」；
每张主图必须先说「这张图要你看的一件事」。规则见 NARRATIVE.md。

用法: python3 tools/lint_prose.py
退出码 0 = 通过。
"""
from __future__ import annotations
import re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "index.html"

BAN = [
    "实时因子", "CER", "UTMOS", "DTW", "热启动", "int8", "OOV", "F0", "Shapley",
    "置信区间", "门禁", "判据", "口径", "蒸馏", "基线", "劣化门", "增益门",
    "交付物", "负结果", "梅尔谱", "声码器", "对调", "归因", "方差", "样本量",
    "配对", "臂", "冻结", "梯度", "学习率", "损失函数", "G2P", "ONNX", "shard",
    "checkpoint", "张量", "embedding", "log-mel", "VAD", "latency",
    "教师", "学生", "解码器", "quirks", "一等公民", "读音通道", "字次",
    "混合精度", "静音整形", "唤醒词", "推理期", "空臂", "预算档",
]
BAN_PHRASE = ["人耳已通过", "完美", "革命性", "一键", "吊打", "碾压", "史上最"]

errors: list[str] = []
html = HTML.read_text(encoding="utf-8")


def strip_tags(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))


def sentences(text: str):
    return [p.strip() for p in re.split(r"[。；！？\n]", text) if p.strip()]


# ---------- 1. 正文黑话 ----------
body = html
body = re.sub(r"<details\b[\s\S]*?</details>", " ", body)     # 深一层
body = re.sub(r"<footer\b[\s\S]*?</footer>", " ", body)         # 页脚
body = re.sub(r'<section[^>]*id="appx"[\s\S]*?</section>', " ", body)  # 附录
body = re.sub(r'<div class="g">[\s\S]*?</div>', " ", body)        # 术语表
body = re.sub(r"<code\b[\s\S]*?</code>", " ", body)             # 代码
body = re.sub(r'<span class="src">[\s\S]*?</span>', " ", body)    # 出处
body = re.sub(r'<p class="tiny">[\s\S]*?</p>', " ", body)        # 出处小字
text = strip_tags(body)

hits = []
for word in BAN:
    for sent in sentences(text):
        if word in sent:
            hits.append((word, sent[:70]))
            break
if hits:
    for w, ctx in hits:
        errors.append("正文出现黑话「%s」：%s" % (w, ctx))
else:
    print("  PASS  正文无黑话（%d 个禁用词）" % len(BAN))

ph = [p for p in BAN_PHRASE if p in text]
if ph:
    errors.append("正文出现禁用套话：%s" % ph)
else:
    print("  PASS  正文无禁用套话")

# ---------- 2. 每章是问句 + 有一句「记住这句」 ----------
sections = re.findall(r'<section class="ch([^"]*)" id="([^"]+)"[^>]*>([\s\S]*?)</section>', html)
q_ok = 0
for cls, sid, body_s in sections:
    if sid in ("top", "appx"):
        continue
    h2 = re.search(r"<h2>([\s\S]*?)</h2>", body_s)
    if not h2:
        errors.append("%s: 没有 h2 标题" % sid)
        continue
    title = strip_tags(h2.group(1)).strip()
    if not title.endswith("？"):
        errors.append("%s: 标题不是问句 → %s" % (sid, title))
    else:
        q_ok += 1
    if 'class="oneline' not in body_s:
        errors.append("%s: 没有「记住这句」" % sid)
if not any(e.startswith(tuple(sid for _, sid, _ in sections)) for e in errors):
    print("  PASS  每章都是问句且有「记住这句」（%d 章）" % q_ok)

# ---------- 3. 每张主图先说「这张图要你看的一件事」 ----------
bad_fig = 0
n_fig = 0
for cls, sid, body_s in sections:
    if sid == "appx":
        continue
    chunks = re.split(r'<div class="fig(?=[ "])', body_s)
    for ch in chunks[1:]:
        if "data-chart" not in ch:
            continue
        n_fig += 1
        m = re.search(r'<p class="sub">([\s\S]*?)</p>', ch)
        if not m or "这张图要你看的一件事" not in strip_tags(m.group(1)):
            bad_fig += 1
if bad_fig:
    errors.append("%d 张主图缺少「这张图要你看的一件事」" % bad_fig)
else:
    print("  PASS  每张主图都先说「这张图要你看的一件事」（%d 张）" % n_fig)

# ---------- 4. v1.2 的口径是「更准」 ----------
if "人耳已通过" in html:
    errors.append("出现了「人耳已通过」——v1.2 的口径是「更准」")
else:
    print("  PASS  没有把 v1.2 写成「更好听」")

print("=" * 62)
for e in errors:
    print("  FAIL " + e)
print("FAIL %d 项" % len(errors))
sys.exit(1 if errors else 0)

