"""Move / rename notes and topics without breaking links.

For every page that moves: the folder moves with all its language files, the old URL is added
to `aliases:` (Hugo then serves a redirect; the same absolute alias works for /th/ too), and
every [[link]], Markdown link and outline entry that pointed to the old place is rewritten.
Pages that were never published (draft in every language) get no alias.
"""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import content, fm, outline as ol


class MoveError(RuntimeError):
    pass


@dataclass
class Report:
    moved: list[tuple[str, str]] = field(default_factory=list)     # (old key, new key)
    aliases: list[str] = field(default_factory=list)              # files that got an alias
    rewritten: list[str] = field(default_factory=list)            # files whose links changed


def _published(bundle: Path) -> bool:
    for f in bundle.glob("*index.*.md"):
        try:
            meta, _ = fm.read(f)
        except fm.FrontMatterError:
            return True
        if not meta.get("draft", False):
            return True
    return False


def _add_alias(path: Path, url: str) -> bool:
    meta, body = fm.read(path)
    al = list(meta.get("aliases") or [])
    if url in al:
        return False
    meta["aliases"] = al + [url]
    fm.write(path, meta, body)
    return True


def _rewrite_links(root: Path, mapping: dict[str, str], slug_changes: dict[str, str]) -> list[str]:
    """mapping: old key path ('notes/a/b') -> new key path; slug_changes: old bare slug -> new slug."""
    changed = []
    pats = []
    for old, new in mapping.items():
        o_rel, n_rel = old.split("/", 1)[1], new.split("/", 1)[1]           # 'a/b' (without 'notes/')
        for o, n in ((old, new), (o_rel, n_rel)):
            pats.append((re.compile(r"\[\[/?" + re.escape(o) + r"(?=[\]|#/])"), "[[" + n))
            pats.append((re.compile(r"\]\(/?" + re.escape(o) + r"(?=[/)#])"), "](/" + new))
    for o, n in slug_changes.items():
        pats.append((re.compile(r"\[\[" + re.escape(o) + r"(?=[\]|#])"), "[[" + n))
        pats.append((re.compile(r"\]\(" + re.escape(o) + r"(?=[)#])"), "](" + n))
    for f in root.rglob("*.md"):
        text = f.read_text(encoding="utf-8")
        new_text = text
        for rx, rep in pats:
            new_text = rx.sub(rep, new_text)
        if new_text != text:
            f.write_text(new_text, encoding="utf-8")
            changed.append(str(f.relative_to(root)))
    return changed


def move_note(root: Path, bundle: Path, topic: str, slug: str, lang: str) -> Report:
    bundle = bundle.resolve()
    old_key = "/".join(bundle.relative_to(root.resolve()).parts)
    old_topic, old_slug = bundle.parent.name, bundle.name
    if not content.SLUG_RE.match(slug) or not content.SLUG_RE.match(topic):
        raise MoveError("topic and slug must be ASCII kebab-case")
    dest = root / "notes" / topic / slug
    if dest.exists():
        raise MoveError(f"{dest.relative_to(root)} already exists")
    if slug != old_slug and content.slug_index(root).get(slug):
        raise MoveError(f"another page is already called {slug!r}: choose another slug")
    if not (root / "notes" / topic).is_dir() or not any((root / "notes" / topic).glob("_index.*.md")):
        raise MoveError(f"topic {topic!r} does not exist (web topic new {topic})")
    rep = Report()
    published = _published(bundle)
    # outline: take the entry (with its sub-items) out of the old topic, put it into the new one
    if topic != old_topic:
        src_ol = ol.outline_file(root, old_topic, lang)
        block: list[str] = []
        if src_ol:
            o = ol.Outline(src_ol)
            hit = next((it for it in o.items if it.slug == old_slug), None)
            if hit:
                block = o.cut(hit)
                o.save()
        dst = ol.Outline(ol.outline_file(root, topic, lang))
        dst.paste(block or [f"- [[{old_slug}]]"], ol.UNSORTED)
        dst.save()
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(bundle), str(dest))
    new_key = f"notes/{topic}/{slug}"
    rep.moved.append((old_key, new_key))
    if published:
        for f in sorted(dest.glob("index.*.md")):
            if _add_alias(f, f"/{old_key}/"):
                rep.aliases.append(str(f.relative_to(root)))
    rep.rewritten = _rewrite_links(root, {old_key: new_key}, {old_slug: slug} if slug != old_slug else {})
    return rep


def move_topic(root: Path, topic: str, new_topic: str) -> Report:
    src, dst = root / "notes" / topic, root / "notes" / new_topic
    if not src.is_dir():
        raise MoveError(f"no topic {topic!r}")
    if not content.SLUG_RE.match(new_topic):
        raise MoveError("topic must be ASCII kebab-case")
    if dst.exists():
        raise MoveError(f"topic {new_topic!r} already exists")
    rep = Report()
    pub = {b: _published(b) for b in [src] + [d for d in src.iterdir() if d.is_dir()]}
    shutil.move(str(src), str(dst))
    for old_b, was_pub in pub.items():
        rel = old_b.relative_to(src)
        new_b = dst / rel
        old_key = "/".join(Path("notes", topic, rel).parts)
        new_key = "/".join(Path("notes", new_topic, rel).parts)
        rep.moved.append((old_key, new_key))
        if was_pub:
            for f in sorted(list(new_b.glob("index.*.md")) + list(new_b.glob("_index.*.md"))):
                if _add_alias(f, f"/{old_key}/"):
                    rep.aliases.append(str(f.relative_to(root)))
    rep.rewritten = _rewrite_links(root, {f"notes/{topic}": f"notes/{new_topic}"}, {})
    return rep
