"""Clipboard HTML from Gemini / Google AI Mode -> Markdown with LaTeX math.

Math is recovered, in this order, from:
  1. elements with data-math / data-latex / data-tex attributes (Gemini),
  2. KaTeX: <annotation encoding="application/x-tex"> inside .katex,
  3. MathJax: <script type="math/tex[; mode=display]">, mjx-container[data-latex],
  4. bare MathML <math> with a TeX annotation.
Each formula becomes $...$ or $$...$$ through a placeholder, so Markdown escaping never
touches the TeX. Buttons, icons, citation chips and other UI text are removed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, NavigableString, Tag
from markdownify import MarkdownConverter

JUNK_TAGS = ("button", "svg", "script", "style", "noscript", "nav", "footer", "form", "input",
             "mat-icon", "source-footnote", "sources-carousel", "tts-control", "message-actions",
             "thumb-up-button", "thumb-down-button", "copy-button", "response-container-footer")
JUNK_TEXT = re.compile(r"^(show drafts|copy|copy code|share|export|edit|more|sources?|regenerate|"
                       r"listen|report|thumbs? (up|down)|good response|bad response|ดูฉบับร่าง|คัดลอก|แชร์)$", re.I)
SUSPECT = re.compile(r"[\u2200-\u22ff\u0391-\u03c9\U0001d400-\U0001d7ff∫∑∏√≤≥≠∞∂∇]")
DISPLAY_HINT = re.compile(r"display|block", re.I)
USER_TAGS = ("user-query", "user-query-content")
MODEL_TAGS = ("model-response", "message-content")


@dataclass
class Result:
    markdown: str
    math: int = 0
    suspect_lines: list[str] = field(default_factory=list)
    turns: int = 0
    title_hint: str = ""


def _is_display(el: Tag, tex: str) -> bool:
    cls = " ".join(el.get("class", []))
    if "katex-display" in cls or "math-block" in cls or el.name in ("div", "p", "math-block"):
        return True
    if el.get("display") == "block" or DISPLAY_HINT.search(str(el.get("mode", ""))):
        return True
    parent = el.parent
    while parent is not None and parent.name not in ("p", "li", "td", "body", "[document]"):
        if "katex-display" in " ".join(parent.get("class", [])):
            return True
        parent = parent.parent
    return False


def _extract_math(soup: BeautifulSoup) -> list[tuple[str, bool]]:
    """Replace every formula with a placeholder text node; return [(tex, display)]."""
    found: list[tuple[str, bool]] = []

    def attached(el) -> bool:          # still in the document (an ancestor may have been replaced)
        return any(p is soup for p in el.parents)

    def put(el: Tag, tex: str, display: bool):
        tex = tex.strip()
        if display and tex.startswith("\\displaystyle"):
            tex = tex[len("\\displaystyle"):].strip()
        found.append((tex, display))
        el.replace_with(NavigableString(f"\u2063KBMATH{len(found) - 1}\u2063"))

    for el in soup.select("[data-math], [data-latex], [data-tex]"):
        if not attached(el):
            continue
        tex = el.get("data-math") or el.get("data-latex") or el.get("data-tex")
        put(el, tex, _is_display(el, tex))
    for el in soup.select(".katex-display, .katex"):
        if not attached(el):
            continue
        ann = el.find("annotation", attrs={"encoding": "application/x-tex"})
        if ann:
            target = el
            display = "katex-display" in el.get("class", [])
            if not display and el.parent and "katex-display" in " ".join(el.parent.get("class", [])):
                target, display = el.parent, True
            put(target, ann.get_text(), display)
    for el in soup.find_all("script", attrs={"type": re.compile(r"^math/tex")}):
        put(el, el.get_text(), "display" in el.get("type", ""))
    for el in soup.find_all("math"):
        if not attached(el):
            continue
        ann = el.find("annotation", attrs={"encoding": "application/x-tex"})
        if ann:
            put(el, ann.get_text(), el.get("display") == "block")
    return found


def _strip_junk(soup: BeautifulSoup) -> None:
    for t in JUNK_TAGS:
        for el in soup.find_all(t):
            el.decompose()
    for el in soup.select('[aria-hidden="true"], .katex-html, .MathJax_Preview, [role="button"]'):
        el.decompose()
    for el in soup.find_all(["sup", "span", "a"]):        # citation chips like [1] or "Source"
        txt = el.get_text(strip=True)
        if re.fullmatch(r"\[?\d{1,2}\]?", txt) and el.name == "sup":
            el.decompose()
    for el in soup.find_all(string=True):
        if isinstance(el, NavigableString) and JUNK_TEXT.match(el.strip() or "x"):
            parent = el.parent
            if parent is not None and parent.name not in ("p", "li", "td", "pre", "code") and len(parent.get_text(strip=True)) < 25:
                parent.decompose()


class _MD(MarkdownConverter):
    def convert_pre(self, el, text, *args, **kwargs):
        code = el.find("code")
        lang = ""
        for c in (code.get("class", []) if code else []) + el.get("class", []):
            m = re.match(r"(?:language|lang)-([\w+#-]+)", c)
            if m:
                lang = m.group(1)
        body = (code or el).get_text()
        return f"\n\n```{lang}\n{body.rstrip()}\n```\n\n"


def _md(html_fragment) -> str:
    return _MD(heading_style="ATX", bullets="-", strong_em_symbol="*", escape_underscores=True,
               escape_asterisks=True).convert_soup(html_fragment) if isinstance(html_fragment, (BeautifulSoup, Tag)) \
        else _MD(heading_style="ATX", bullets="-").convert(str(html_fragment))


def _restore(md: str, maths: list[tuple[str, bool]]) -> str:
    def rep(m):
        tex, display = maths[int(m.group(1))]
        return f"\n\n$$\n{tex}\n$$\n\n" if display else f"${tex}$"
    md = re.sub(r"\u2063KBMATH(\d+)\u2063", rep, md)
    md = re.sub(r"\n{3,}", "\n\n", md)
    md = re.sub(r"[ \t]+\n", "\n", md)
    return md.strip() + "\n"


def html_to_markdown(html: str) -> Result:
    soup = BeautifulSoup(html, "html.parser")
    maths = _extract_math(soup)
    _strip_junk(soup)
    users = [el for t in USER_TAGS for el in soup.find_all(t)]
    models = [el for t in MODEL_TAGS for el in soup.find_all(t)]
    # outermost only (message-content sits inside model-response)
    users = [u for u in users if not any(o is not u and u in o.descendants for o in users)]
    models = [m for m in models if not any(o is not m and m in o.descendants for o in models)]
    title_hint = ""
    if users and models:
        parts, turns = [], 0
        seq = sorted(users + models, key=lambda e: e.sourceline or 0) if all(e.sourceline for e in users + models) \
            else [x for pair in zip(users, models) for x in pair]
        for el in seq:
            is_user = el in users
            text = _md(el).strip()
            if not text:
                continue
            if is_user:
                turns += 1
                title_hint = title_hint or text.splitlines()[0][:120]
                parts.append(f"## Q\n\n{text}")
            else:
                parts.append(f"## A\n\n{text}")
        md = "\n\n".join(parts)
    else:
        md, turns = _md(soup), 0
    md = _restore(md, maths)
    if not title_hint:
        m = re.search(r"^#{1,3}\s+(.+)$", md, flags=re.M)
        title_hint = m.group(1).strip() if m else md.strip().splitlines()[0][:120] if md.strip() else ""
    suspect = [l for l in md.splitlines() if SUSPECT.search(re.sub(r"\$[^$]*\$", "", l))]
    return Result(md, len(maths), suspect[:10], turns, title_hint)


def text_to_markdown(text: str) -> Result:
    """Plain-text clipboard: keep as is, flag lines whose math is probably flattened symbols."""
    md = text.replace("\r\n", "\n").strip() + "\n"
    suspect = [l for l in md.splitlines() if SUSPECT.search(re.sub(r"\$[^$]*\$", "", l))]
    lines = [l.strip() for l in md.splitlines() if l.strip()]
    turns = sum(1 for l in lines if re.fullmatch(r"#{1,3}\s*(Q|Question|คำถาม)", l, flags=re.I))
    content_lines = [l for l in lines if not re.fullmatch(r"#{1,3}\s*\S{1,8}", l)]   # skip "## Q" / "## A"
    first = content_lines[0].lstrip("# ")[:120] if content_lines else ""
    return Result(md, md.count("$") // 2, suspect[:10], turns, first)
