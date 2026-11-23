#!/usr/bin/env python3
"""把 assets/fig/*.svg 内联进 index.html（单页自包含、离线可读）。

用法: python3 tools/build_figs.py [--check]
  --check 只校验：源文件与 index.html 里内联的版本一致。
幂等：既支持 <!--FIG:name--> 标记，也支持直接替换已内联的同名 SVG。
"""
from __future__ import annotations
import re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIGDIR = ROOT / "assets" / "fig"
INDEX = ROOT / "index.html"

ROLE = {
    "primary": (1, 1, None), "secondary": (1, 0.32, None), "dimension": (1, 0.32, None),
    "leader": (1, 0.32, None), "guide": (1, 0.14, None), "grid": (1, 0.06, None),
    "hatch": (1, 0.18, None), "section": (1, 1, None), "centerline": (1, 0.14, "8 3 1 3"),
    "hidden": (1, 0.32, "3 5"), "absent": (1, 0.32, "3 5"), "proposed": (1, 0.32, "3 5"),
    "transfer": (1, 0.32, "4 6"),
}


def resolve_roles(svg: str) -> str:
    def fix(m):
        head, attrs, role, tail = m.group(1), m.group(2), m.group(3), m.group(4)
        spec = ROLE.get(role)
        if not spec:
            return m.group(0)
        width, opacity, dash = spec
        add = ""
        if "stroke-width" not in attrs:
            add += ' stroke-width="%s"' % width
        if "opacity" not in attrs:
            add += ' opacity="%s"' % opacity
        if dash and "stroke-dasharray" not in attrs:
            add += ' stroke-dasharray="%s"' % dash
        return m.group(0) if not add else "<%s%s%s%s>" % (head, attrs, add, tail)

    svg = re.sub(r'<(\w+)([^>]*?)data-plotter-role="(\w+)"([^>]*?)>', fix, svg)
    svg = re.sub(r"<style[^>]*>[\s\S]*?data-plotter[\s\S]*?</style>", "", svg)
    return svg


def load_fig(path: Path) -> str:
    svg = path.read_text(encoding="utf-8")
    svg = re.sub(r"^\s*<\?xml[^>]*\?>\s*", "", svg)
    svg = re.sub(r"<!DOCTYPE[^>]*>\s*", "", svg, flags=re.I)
    svg = resolve_roles(svg)
    svg = re.sub(r"<svg\b", '<svg class="plotfig"', svg, count=1)
    svg = re.sub(r'\s(width|height)="[^"]*"', "", svg, count=2)
    return svg.strip()


def label_of(svg: str) -> str:
    m = re.search(r'aria-label="([^"]*)"', svg)
    return m.group(1) if m else ""


def main() -> int:
    check = "--check" in sys.argv
    html = INDEX.read_text(encoding="utf-8")
    figs = sorted(FIGDIR.glob("*.svg"))
    if not figs:
        print("FAIL assets/fig/ 下没有插画源文件")
        return 1
    ok = True
    for f in figs:
        svg = load_fig(f)
        lab = label_of(svg)
        marker = "<!--FIG:%s-->" % f.stem
        if marker in html:
            html = html.replace(marker, svg)
            print("OK   内联（标记）%s" % f.name)
            continue
        # 已内联的版本：按 aria-label 找到并整体替换
        pat = re.compile(r'<svg class="plotfig"[^>]*aria-label="%s"[\s\S]*?</svg>' % re.escape(lab))
        if pat.search(html):
            new_html = pat.sub(lambda m: svg, html, count=1)
            if check:
                if new_html != html:
                    print("WARN %s 与源文件不一致（跑一次不带 --check 的写入）" % f.name)
                    ok = False
                else:
                    print("OK   一致 %s" % f.name)
            else:
                html = new_html
                print("OK   内联（替换）%s" % f.name)
        else:
            print("FAIL %s 没有内联进 index.html（且没有 <!--FIG:%s--> 标记）" % (f.name, f.stem))
            ok = False
    if not check:
        INDEX.write_text(html, encoding="utf-8")
        print("写入 %s" % INDEX)
    print("PASS" if ok else "CHECK-DONE")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

