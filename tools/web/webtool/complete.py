"""Tab-completion choices: (value, hint) pairs. Typer keeps those that start with what was typed."""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from rich.markup import escape          # Typer renders hints as markup: a "[...]" in a title would vanish

import typer

from . import config, content, fm


def langs():
    return [("en", "English"), ("th", "Thai")]


def sources():
    return [("gemini", "Gemini chat (default)"), ("ai-mode", "Google AI Mode"), ("other", "any other chat")]


_IDLIKE = re.compile(r"^(?:\d|[tipv]\d)")


def _idpre(v) -> str:
    return f"{v} · " if v not in (None, "") else ""


def topics(incomplete: str = ""):
    c = config.load()
    out = []
    base = c.content / "notes"
    for d in sorted(base.iterdir()) if base.is_dir() else []:
        if d.is_dir():
            index = sorted(d.glob("_index.*.md"))
            pg = content.load_page(index[0], c.content) if index else None
            title = pg.title if pg else d.name
            tid = pg.meta.get("id") if pg else None
            if _IDLIKE.match(incomplete or "") and tid:
                out.append((str(tid), escape(f"topic · {title}")))
            else:
                out.append((d.name, escape(_idpre(tid) + title)))
    return out


def new_where():
    """For `web new`: the part before the slug; web.zsh adds no space after a trailing '/'."""
    return [(f"{t}/", f"note in: {title}") for t, title in topics()] + [("blog/", "blog post")]


def _pages(drafts_only: bool = False, incomplete: str = ""):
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
        pid = next((p.meta.get("id") for p in versions if p.meta.get("id") is not None), None)
        if _IDLIKE.match(incomplete or "") and pid is not None:
            out.append((str(pid), escape(f"{versions[0].title} ({marks})")))
        else:
            out.append((slug if slugs[slug] == 1 else key, escape(_idpre(pid) + f"{versions[0].title} ({marks})")))
    return out


def pages(incomplete: str = ""):
    return _pages(incomplete=incomplete)


def drafts(incomplete: str = ""):
    return _pages(drafts_only=True, incomplete=incomplete)


def inbox(incomplete: str = ""):
    out = []
    for p in sorted(config.load().inbox.glob("*.raw.md"), reverse=True):
        try:
            meta, _ = fm.read(p)
        except fm.FrontMatterError:
            meta = {}
        state = "polished" if meta.get("polished_to") else "raw"
        if _IDLIKE.match(incomplete or "") and meta.get("id"):
            out.append((str(meta["id"]), escape(f"{meta.get('title', '')} ({state})")))
        else:
            out.append((p.name.removesuffix(".raw.md"), escape(_idpre(meta.get("id")) + f"{meta.get('title', '')} ({state})")))
    return out


def _ctx_topic(ctx) -> str | None:
    try:
        return ctx.params.get("topic") if ctx is not None else None
    except AttributeError:
        return None


def ideas(ctx: typer.Context, incomplete: str = ""):
    """Unwritten outline items (for `web expand`): the text, or the p-ID when one is typed."""
    from . import ids
    c = config.load()
    only = _ctx_topic(ctx)
    out = []
    for r in ids.scan(c, write=False):
        if r.kind != "idea" or (only and r.topic != only and r.topic != _topic_of(only)):
            continue
        if _IDLIKE.match(incomplete or "") and r.id:
            out.append((r.id, escape(f"{r.title} · {r.topic} / {r.section}")))
        else:
            out.append((r.title, escape(_idpre(r.id) + f"idea · {r.topic} / {r.section}")))
    return out


def _topic_of(ref: str) -> str:
    """t-ID → topic folder (for completion; no writing)."""
    from . import ids
    if ids.parse(ref or "") and ref.startswith("t"):
        for r in ids.scan(config.load(), write=False):
            if r.kind == "topic" and r.id == ref:
                return r.key
    return ref


def sections(ctx: typer.Context):
    """Sections of the topic given with -T (for `web add -s`)."""
    from . import outline as ol
    c = config.load()
    tp = _topic_of(_ctx_topic(ctx) or "")
    if not tp:
        return [(ol.UNSORTED, "default section")]
    o = ol.Outline(ol.outline_file(c.content, tp, c.lang))
    names = [s.title for s in o.sections] or [ol.UNSORTED]
    return [(n, escape(f"section of {tp} · {sum(1 for i in o.items if i.section == n)} item(s)")) for n in names]


def vault_notes():
    """Obsidian notes for `web import`: ready-to-publish first (★)."""
    from . import obsidian
    c = config.load()
    try:
        items = obsidian.notes(c.vault, c.ready)
    except OSError:
        return []
    return [(Path(label).stem, escape(("★ ready · " if ready else "vault · ") + label)) for _, label, ready in items[:200]]


def share_link():
    """`web grab`: offer the share link on the clipboard, if there is one."""
    from . import clip, share
    try:
        link = share.find_link(clip.text())
    except Exception:                       # no clipboard tool: no suggestion
        link = None
    return [(link, "share link on the clipboard")] if link else []


def outline_targets():
    return [("sync", "add notes missing from the outlines, report dead links")] + topics()


def refs(incomplete: str = ""):
    """`web open` / `web cd` / `web <Tab>` after a digit: everything with an ID (read-only: nothing is written)."""
    from . import ids
    c = config.load()
    try:
        rs = ids.scan(c, write=False, vault=(incomplete or "").startswith("v"))
    except Exception:          # completion must never fail loudly
        return []
    if _IDLIKE.match(incomplete or ""):
        return [(r.id, escape(f"{r.kind} · {r.title[:60]}")) for r in rs if r.id]
    out = []
    for r in rs:
        if r.kind in ("idea", "vault"):
            continue
        name = r.key.split("/")[-1] if r.kind == "page" else r.key
        out.append((name, escape(_idpre(r.id) + f"{r.kind} · {r.title[:60]}")))
    return out


def site_sections(incomplete: str = ""):
    """`web site <Tab>`: sections by name (or s-ID when one is typed), hint: label · url · status."""
    from . import ids, sitetree
    c = config.load()
    try:
        sid = {r.key: r.id for r in ids.scan(c, write=False) if r.kind == "section"}
        secs = sitetree.sections(c)
    except Exception:          # completion must never fail loudly
        return []
    out = []
    for sct in secs:
        key = sct["dir"] or "home"
        hint = f"{sct['label']} · {sct['url']} · {sitetree.SITE_STATUS[sct['status']][2]}"
        if _IDLIKE.match(incomplete or "") and sid.get(key):
            out.append((sid[key], escape(hint)))
        elif sct["dir"]:
            out.append((sct["dir"], escape(_idpre(sid.get(key)) + hint)))
    return out


def on_off():
    return [("on", "show this section on the site"), ("off", "hide it: menu item, pages, sitemap, search")]
