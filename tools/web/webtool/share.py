"""Share links → Markdown with LaTeX (web grab <link>).

Google AI Mode share pages are built by JavaScript, so a plain download gets nothing: the page is
opened in a real browser (Playwright: your Chrome if installed, else Playwright's Chromium) on this
machine, and the finished HTML is read here. No AI is involved.

AI Mode page structure (checked Dec 2026):
  formula   <div data-xpm-copy-root data-xpm-math-type="block|inline"> … <img data-xpm-latex="TeX"> …
  question  H2 "You said …" / "คุณพูดว่า …"
  answer    H3 "AI Mode response …" / "การตอบกลับของโหมด AI …"
  UI        H1 "Shared" / "แชร์แล้ว", footer lines
Gemini share pages (g.co/gemini/share, gemini.google.com/share) use <user-query>/<model-response>,
which convert.html_to_markdown already understands.
"""
from __future__ import annotations

import re
import time
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup

from . import convert

LINK_RE = re.compile(r"https?://(?:share\.google/\S+|g\.co/gemini/share/\S+|gemini\.google\.com/share/\S+|"
                     r"(?:www\.)?google\.[a-z.]+/search\?\S*udm=50\S*)")
Q_RE = re.compile(r"^#{1,4}\s*(?:You said|คุณพูดว่า)\s*[:：]?\s*(.*)$", re.I)
A_RE = re.compile(r"^#{1,4}\s*(?:AI Mode response|การตอบกลับของโหมด\s*AI|โหมด AI ตอบกลับ)\b.*$", re.I)
UI_HEAD_RE = re.compile(r"^#{1,4}\s*(?:Shared|แชร์แล้ว)\s*$", re.I)
TRAIL_RE = re.compile(r"^(?:AI responses may include mistakes|คำตอบจาก AI อาจมีข้อผิดพลาด|AI can make mistakes|"
                      r"Learn more|ดูข้อมูลเพิ่มเติม|Feedback|ความคิดเห็น|Ask anything|ถามอะไรก็ได้|Start a new search|"
                      r"Try AI Mode|ลองใช้โหมด AI|Delete link|ลบลิงก์).*", re.I)
TEX_FIX = [(re.compile(r"\\\.\{"), r"\\dot{"), (re.compile(r'\\"\{'), r"\\ddot{"),
           (re.compile(r"\\mathbfit\b"), r"\\boldsymbol"), (re.compile(r"\\mathbfup\b"), r"\\mathbf"),
           (re.compile(r"\\mathup\b"), r"\\mathrm"), (re.compile(r"\\mathitbf\b"), r"\\boldsymbol")]


class ShareError(Exception):
    pass


def find_link(text: str | None) -> str | None:
    m = LINK_RE.search(text or "")
    return m.group(0).rstrip(").,>]'\"") if m else None


def source_of(url: str) -> str:
    return "gemini" if "gemini" in url else "ai-mode"


def normalise_tex(tex: str) -> str:
    tex = tex.strip()
    for rx, rep in TEX_FIX:
        tex = rx.sub(rep, tex)
    return tex


def _is_check(url: str, html: str) -> bool:
    return "/sorry/" in url or "unusual traffic" in html


def fetch(url: str, fail_dir: Path, timeout: float = 45, headless: bool = True,
          profile: Path | None = None) -> tuple[str, str]:
    """Open the link in a browser; return (html, final_url). On failure save HTML + screenshot.

    The browser keeps its own profile (default ~/.cache/web/browser), never your everyday one.
    If Google shows a human check, headless runs stop with advice; with headless=False the window
    stays open for up to 3 minutes so you can complete the check yourself, then reading continues.
    """
    try:
        from playwright.sync_api import Error as PWError, sync_playwright
    except ImportError as e:
        raise ShareError("Playwright is not installed (web doctor shows how)") from e
    profile = profile or Path.home() / ".cache" / "web" / "browser"
    profile.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        ctx, last = None, None
        for kw in ({"channel": "chrome"}, {"channel": "msedge"}, {}):
            try:
                ctx = pw.chromium.launch_persistent_context(str(profile), headless=headless,
                                                            viewport={"width": 1280, "height": 1600}, **kw)
                break
            except PWError as e:
                last = e
        if ctx is None:
            raise ShareError(f"no browser for Playwright: run `playwright install chromium` ({str(last).splitlines()[0]})")
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
            page.wait_for_timeout(1500)
            if _is_check(page.url, page.content()):
                if headless:
                    raise ShareError("Google asked for a human check. Run again with --headed and complete "
                                     "the check in the window (needed once; the browser remembers it), or open "
                                     "the link yourself, select the chat, Cmd+C and run `web grab`")
                print("Complete the check in the browser window; waiting up to 3 minutes…")
                page.wait_for_url(lambda u: "/sorry/" not in u, timeout=180_000)
            deadline = time.monotonic() + timeout
            page.wait_for_selector("[data-xpm-latex], h2, user-query, model-response", timeout=timeout * 1000)
            last_h = -1
            while time.monotonic() < deadline:          # scroll until the page stops growing
                h = page.evaluate("document.body.scrollHeight")
                if h == last_h:
                    break
                last_h = h
                page.mouse.wheel(0, h)
                page.wait_for_timeout(700)
            try:
                page.wait_for_load_state("networkidle", timeout=5000)
            except PWError:
                pass
            return page.content(), page.url
        except (PWError, ShareError) as e:
            fail_dir.mkdir(parents=True, exist_ok=True)
            stem = fail_dir / f"grab-{datetime.now():%Y%m%d-%H%M%S}"
            try:
                stem.with_suffix(".html").write_text(page.content(), encoding="utf-8")
                page.screenshot(path=str(stem.with_suffix(".png")), full_page=True)
                saved = f" (page saved: {stem}.html/.png)"
            except PWError:
                saved = ""
            if isinstance(e, ShareError):
                raise ShareError(str(e) + saved) from e
            raise ShareError(f"could not read the page: {str(e).splitlines()[0]}{saved}") from e
        finally:
            ctx.close()


def _tag_aimode_math(soup: BeautifulSoup) -> int:
    """Turn AI Mode formula widgets into elements convert.py already reads (data-latex)."""
    n = 0
    for root in soup.select("[data-xpm-copy-root]"):
        img = root if root.get("data-xpm-latex") else root.find(attrs={"data-xpm-latex": True})
        if img is None:
            continue
        block = (root.get("data-xpm-math-type") or "").lower() == "block"
        new = soup.new_tag("div" if block else "span")
        new["data-latex"] = normalise_tex(img["data-xpm-latex"])
        root.replace_with(new)
        n += 1
    for img in soup.find_all(attrs={"data-xpm-latex": True}):     # stray formulas without a root
        new = soup.new_tag("span")
        new["data-latex"] = normalise_tex(img["data-xpm-latex"])
        img.replace_with(new)
        n += 1
    return n


def _turns(md: str) -> tuple[str, int, str]:
    """Rewrite AI Mode headings as ## Q / ## A, drop the page UI around the chat."""
    lines = md.splitlines()
    if not any(Q_RE.match(l) for l in lines):
        return md, 0, ""
    out, started, turns, first_q, last_a = [], False, 0, "", -1
    for l in lines:
        q, a = Q_RE.match(l), A_RE.match(l)
        if q:
            started, turns = True, turns + 1
            out += ["## Q", ""]
            if q.group(1).strip():
                out += [q.group(1).strip(), ""]
                first_q = first_q or q.group(1).strip()
        elif a and started:
            out += ["## A", ""]
            last_a = len(out)
        elif started and not UI_HEAD_RE.match(l):
            if not first_q and l.strip() and out and out[-2:] in (["## Q", ""],):
                first_q = l.strip()
            out.append(l)
    if last_a >= 0:                                       # cut the footer after the last answer
        for i in range(last_a, len(out)):
            if TRAIL_RE.match(out[i].strip().lstrip("#*- ").strip()):
                out = out[:i]
                break
    md = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"
    return md, turns, first_q


def html_to_markdown(html: str) -> convert.Result:
    soup = BeautifulSoup(html, "html.parser")
    for t in soup.find_all(["header", "aside"]):
        t.decompose()
    _tag_aimode_math(soup)
    res = convert.html_to_markdown(str(soup))
    if res.turns:                                         # Gemini share page: already split
        return res
    md, turns, first_q = _turns(res.markdown)
    if turns:
        res.markdown, res.turns = md, turns
        res.title_hint = first_q[:120] or res.title_hint
        res.suspect_lines = [l for l in md.splitlines() if convert.SUSPECT.search(re.sub(r"\$[^$]*\$", "", l))][:10]
    return res


def formulas(md: str) -> list[tuple[str, bool]]:
    out = [(m.group(1).strip(), True) for m in re.finditer(r"\$\$(.+?)\$\$", md, flags=re.S)]
    rest = re.sub(r"\$\$.+?\$\$", "", md, flags=re.S)
    out += [(m.group(1), False) for m in re.finditer(r"(?<![\\$])\$([^$\n]+?)\$(?!\$)", rest)]
    return out
