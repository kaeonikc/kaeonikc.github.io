#!/usr/bin/env python3
"""Check WCAG contrast of the acad design tokens (light + dark).

Reads themes/acad/assets/css/tokens.css, resolves the colour tokens for
:root (light) and [data-theme="dark"], and checks each pair below.
Exit 0 = all pass, 1 = at least one fails, 2 = tokens file problem.
"""
import re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOKENS = ROOT / "themes/acad/assets/css/tokens.css"

# (foreground, background, minimum ratio). 4.5 = normal text, 3.0 = large text / UI.
PAIRS = [
    ("text", "bg", 4.5), ("heading", "bg", 4.5), ("accent", "bg", 4.5),
    ("muted", "bg", 4.5), ("text", "surface", 4.5), ("accent", "surface", 4.5),
    ("text", "code-bg", 4.5), ("muted", "code-bg", 4.5),
    ("warn", "warn-bg", 4.5), ("danger", "danger-bg", 4.5),
    ("heading", "surface", 4.5), ("muted", "surface", 4.5),
]

def block(css, selector):
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    if not m:
        return None
    return dict(re.findall(r"--([\w-]+)\s*:\s*(#[0-9a-fA-F]{3,8})", m.group(1)))

def lum(hexc):
    h = hexc.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)

def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)

def main():
    if not TOKENS.exists():
        print(f"missing {TOKENS}"); return 2
    css = re.sub(r"/\*.*?\*/", "", TOKENS.read_text(), flags=re.S)
    css_noprint = re.sub(r"@media\s+print\s*\{.*\}\s*\}", "", css, flags=re.S)
    light = block(css_noprint, ":root")
    dark = block(css_noprint, '[data-theme="dark"]')
    if not light or not dark:
        print("could not read :root or [data-theme=\"dark\"] colour tokens"); return 2
    dark = {**light, **dark}
    failed = 0
    print(f"{'mode':5}  {'pair':24} {'ratio':>6}  need  result")
    for mode, t in (("light", light), ("dark", dark)):
        for fg, bg, need in PAIRS:
            if fg not in t or bg not in t:
                print(f"{mode:5}  {fg+' / '+bg:24}  token missing"); failed += 1; continue
            r = ratio(t[fg], t[bg])
            ok = r >= need
            failed += not ok
            print(f"{mode:5}  {fg+' / '+bg:24} {r:6.2f}  {need:>4}  {'ok' if ok else 'FAIL'}")
    print("all pass" if not failed else f"{failed} failing pair(s)")
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
