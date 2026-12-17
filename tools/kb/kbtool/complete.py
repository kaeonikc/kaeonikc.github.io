"""Tab-completion choices: (value, hint) pairs. Typer keeps those that start with what was typed."""
from __future__ import annotations

from collections import Counter

from rich.markup import escape          # Typer renders hints as markup: a "[...]" in a title would vanish

from . import config, content, fm


def langs():
    return [("en", "English"), ("th", "Thai")]


def sources():
    return [("gemini", "Gemini chat (default)"), ("ai-mode", "Google AI Mode"), ("other", "any other chat")]


def topics():
    c = config.load()
    out = []
    base = c.content / "notes"
    for d in sorted(base.iterdir()) if base.is_dir() else []:
        if d.is_dir():
            index = sorted(d.glob("_index.*.md"))
            title = content.load_page(index[0], c.content).title if index else d.name
            out.append((d.name, escape(title)))
    return out


def new_where():
    """For `kb new`: the part before the slug; kb.zsh adds no space after a trailing '/'."""
    return [(f"{t}/", f"note in: {title}") for t, title in topics()] + [("blog/", "blog post")]


def _pages(drafts_only: bool = False):
    by_page: dict[str, list[content.Page]] = {}
    for pg in content.pages(config.load().content):
        by_page.setdefault(pg.key_path, []).append(pg)
    slugs = Counter(k.rsplit("/", 1)[-1] for k in by_page)
    out = []
    for key, versions in by_page.items():
        if drafts_only and not any(p.draft for p in versions):
            continue
        slug = versions[0].slug
        marks = ", ".join(p.lang + (" draft" if p.draft else "") for p in versions)
        out.append((slug if slugs[slug] == 1 else key, escape(f"{versions[0].title} ({marks})")))
    return out


def pages():
    return _pages()


def drafts():
    return _pages(drafts_only=True)


def inbox():
    out = []
    for p in sorted(config.load().inbox.glob("*.raw.md"), reverse=True):
        try:
            meta, _ = fm.read(p)
        except fm.FrontMatterError:
            meta = {}
        state = "polished" if meta.get("polished_to") else "raw"
        out.append((p.name.removesuffix(".raw.md"), escape(f"{meta.get('title', '')} ({state})")))
    return out
