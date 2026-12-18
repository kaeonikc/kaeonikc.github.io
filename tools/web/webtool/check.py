"""Checks run by `web check` and before `web publish`.

Errors block publishing; warnings are shown only. A page that is still a draft gets
warnings instead of errors for things that only matter once published ([!CHECK], verified).
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import content

IMAGE_LIMIT = 500 * 1024
WIKI_RE = re.compile(r"\[\[([A-Za-z0-9][A-Za-z0-9/_-]*)(?:\|[^\]\n]+)?\]\]")
MDLINK_RE = re.compile(r"\]\(([a-z0-9][a-z0-9/-]*)(#[^)]*)?\)")
LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
REF_RE = re.compile(r"\\(?:eq)?ref\{([^}]+)\}")
CITE_RE = re.compile(r"\{\{<\s*cite[tp]?\s+\"([^\"]+)\"")
PHONE_RE = re.compile(r"(?<!\d)(?:\+66[ -]?|0)[689]\d[ -]?\d{3}[ -]?\d{4}(?!\d)")
PRIVATE_MARKERS = ("web-inbox", "kb-inbox", ".raw.md", ".raw.html")


@dataclass
class Issue:
    path: Path
    level: str      # "error" | "warn"
    msg: str


def strip_code(text: str) -> str:
    """Remove fenced code blocks and inline code so [[...]] inside code is not a link."""
    text = re.sub(r"^(```|~~~).*?^\1[^\n]*$", "", text, flags=re.S | re.M)
    return re.sub(r"`[^`\n]*`", "", text)


def check_page(pg: content.Page, slugs: dict, refs: set[str], publishing: bool = False) -> list[Issue]:
    out: list[Issue] = []
    add = lambda level, msg: out.append(Issue(pg.path, level, msg))      # noqa: E731
    gate = "error" if (publishing or not pg.draft) else "warn"
    if pg.error:
        add("error", pg.error)
        return out
    m = pg.meta
    if not m.get("title"):
        add("error", "missing title")
    if not m.get("date"):
        add("warn", "missing date")
    if pg.section in ("notes", "blog", "projects") and not content.SLUG_RE.match(pg.slug):
        add("error", f"folder name {pg.slug!r} must be ASCII kebab-case (it is the URL)")
    if pg.section == "notes":
        topic = pg.bundle.parent
        if topic.name != "notes" and not any(topic.glob("_index.*.md")):
            add("warn", f"topic folder {topic.name!r} has no _index.<lang>.md (its title falls back to the folder name)")
    body = strip_code(pg.body)
    if re.search(r"^>\s*\[!CHECK\]", pg.body, flags=re.M | re.I):
        add(gate, "still has [!CHECK] blocks: verify and remove them")
    if m.get("ai_assisted") and not m.get("verified"):
        add("warn", "AI-assisted and not yet verified (web publish asks you and fills in `verified:`)")
    for s in sorted(set(WIKI_RE.findall(body))):
        if s.strip("/") not in slugs:
            add("error", f"wiki-link [[{s}]] matches no page")
    for s, _ in sorted(set(MDLINK_RE.findall(body))):
        if "/" not in s and "." not in s and s not in slugs:
            add("error", f"link ({s}) matches no page")
    if publishing or not pg.draft:                         # a public page linking to a private one
        targets = {x.strip("/") for x in WIKI_RE.findall(body)} | {x for x, _ in MDLINK_RE.findall(body)
                                                                  if "/" not in x and "." not in x}
        for t in sorted(targets):
            hits = slugs.get(t) or []
            if hits and all(h.draft for h in hits) and hits[0].key_path != pg.key_path:
                tid = hits[0].meta.get("id", "")
                add("warn", f"links to the private page {t!r}{f' ({tid})' if tid else ''}: plain text on the live site"
                            f" until it is public (web show {tid or t})")
    labels = set(LABEL_RE.findall(body))
    for r in sorted(set(REF_RE.findall(body)) - labels):
        add("error", f"\\eqref{{{r}}} has no \\label{{{r}}} on this page")
    for keys in CITE_RE.findall(body):
        for k in (k.strip() for k in keys.split(",")):
            if k not in refs:
                add("error", f"citation key {k!r} not in data/refs.json (web cite <doi|arXiv>)")
    raw = pg.path.read_text(encoding="utf-8")
    if PHONE_RE.search(raw):
        add("error", "looks like a phone number: remove personal data")
    for mk in PRIVATE_MARKERS:
        if mk in raw:
            add("error", f"mentions {mk!r}: raw chats must stay private")
    for f in pg.bundle.iterdir():
        if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg") and f.stat().st_size > IMAGE_LIMIT:
            add("warn", f"{f.name} is {f.stat().st_size // 1024} KB (> 500 KB): resize it")
    return out


def check(site: Path, only: list[Path] | None = None, publishing: bool = False) -> list[Issue]:
    root = site / "content"
    slugs = content.slug_index(root)
    refs = content.ref_keys(site)
    pages = content.pages(root)
    if only:
        wanted = {p.resolve() for p in only}
        pages = [p for p in pages if p.path.resolve() in wanted]
    issues = []
    for pg in pages:
        issues += check_page(pg, slugs, refs, publishing)
    if not only:
        from . import ids
        issues += [Issue(path, "error", msg) for path, msg in ids.problems_for(root)]
    return issues


def hugo_build(site: Path, drafts: bool = True, production: bool = False) -> tuple[bool, str]:
    """Build into a temp dir with warnings as errors (math, labels, citations, links).
    production=True is exactly the GitHub deploy build: no drafts, minified, HUGO_ENVIRONMENT=production."""
    import os
    if not shutil.which("hugo"):
        return False, "hugo not found (brew install hugo)"
    with tempfile.TemporaryDirectory() as d:
        cmd = ["hugo", "--gc", "--panicOnWarning", "--quiet", "-d", d]
        env = dict(os.environ)
        if production:
            cmd.append("--minify")
            env["HUGO_ENVIRONMENT"] = "production"
        elif drafts:
            cmd.append("-D")
        r = subprocess.run(cmd, cwd=site, capture_output=True, text=True, env=env)
    return r.returncode == 0, (r.stdout + r.stderr).strip()
