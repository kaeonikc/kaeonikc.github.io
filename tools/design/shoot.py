#!/usr/bin/env python3
"""Screenshot the site for design review.

  python tools/design/shoot.py --label before
  python tools/design/shoot.py --label after --compare before

Builds the site with drafts into .design/build-<label>, serves it locally,
captures every page in pages.yaml at 1280px and 390px, light and dark, into
.design/shots/<label>/, and (with --compare) writes .design/compare-<a>-<b>.html.
Exit codes: 0 ok, 2 setup problem (hugo or playwright missing), 3 build failed.
"""
import argparse, functools, http.server, re, shutil, socketserver, subprocess, sys, threading
from pathlib import Path

SITE = Path(__file__).resolve().parents[2]
DESIGN = SITE / ".design"
WIDTHS = [(1280, "desktop"), (390, "mobile")]
MODES = ["light", "dark"]

def pages():
    out = []
    for line in (SITE / "tools/design/pages.yaml").read_text().splitlines():
        m = re.match(r"\s*-\s*([\w-]+):\s*(\S+)", line)
        if m:
            out.append((m.group(1), m.group(2)))
    return out

def build(label, port):
    if not shutil.which("hugo"):
        print("hugo not found: brew install hugo"); sys.exit(2)
    dest = DESIGN / f"build-{label}"
    r = subprocess.run(["hugo", "--gc", "-D", "--panicOnWarning", "--cleanDestinationDir",
                        "-d", str(dest), "--baseURL", f"http://localhost:{port}/"],
                       cwd=SITE, capture_output=True, text=True)
    if r.returncode:
        print(r.stdout[-2000:], r.stderr[-2000:]); sys.exit(3)
    return dest

def serve(root, port):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    h = functools.partial(Quiet, directory=str(root))
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", port), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv

def shoot(label, port):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright missing: pip install playwright && python -m playwright install chromium"); sys.exit(2)
    root = build(label, port)
    srv = serve(root, port)
    out = DESIGN / "shots" / label
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for w, wname in WIDTHS:
            for mode in MODES:
                ctx = browser.new_context(viewport={"width": w, "height": 900}, device_scale_factor=1,
                                          color_scheme=mode)
                ctx.add_init_script(f"try{{localStorage.setItem('theme','{mode}')}}catch(e){{}}")
                page = ctx.new_page()
                for name, path in pages():
                    resp = page.goto(f"http://localhost:{port}{path}", wait_until="networkidle")
                    if not resp or resp.status >= 400:
                        print(f"  ! {path}: HTTP {resp.status if resp else '??'}"); continue
                    page.evaluate("document.fonts.ready")
                    page.screenshot(path=str(out / f"{name}-{wname}-{mode}.png"), full_page=True)
                    n += 1
                ctx.close()
        browser.close()
    srv.shutdown()
    print(f"{n} screenshots in {out.relative_to(SITE)}")

def compare(a, b):
    da, db = DESIGN / "shots" / a, DESIGN / "shots" / b
    rows = []
    for f in sorted(db.glob("*.png")):
        left = da / f.name
        rows.append(f"<h2>{f.stem}</h2><div class=row><figure><img src='shots/{a}/{f.name}' "
                    f"{'' if left.exists() else 'alt=missing'}><figcaption>{a}</figcaption></figure>"
                    f"<figure><img src='shots/{b}/{f.name}'><figcaption>{b}</figcaption></figure></div>")
    html = ("<!doctype html><meta charset=utf-8><title>compare</title><style>body{font:14px system-ui;margin:1rem}"
            ".row{display:grid;grid-template-columns:1fr 1fr;gap:1rem}img{width:100%;border:1px solid #ddd}"
            "h2{font-size:14px;margin:2rem 0 .5rem}</style>" + "".join(rows))
    dest = DESIGN / f"compare-{a}-{b}.html"
    dest.write_text(html)
    print(f"compare page: {dest.relative_to(SITE)}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True, help="name of this screenshot set, e.g. before / after")
    ap.add_argument("--compare", metavar="OTHER", help="also write a side-by-side page OTHER vs LABEL")
    ap.add_argument("--port", type=int, default=1414)
    a = ap.parse_args()
    shoot(a.label, a.port)
    if a.compare:
        compare(a.compare, a.label)

if __name__ == "__main__":
    main()
