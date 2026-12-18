"""Topic outlines: the body of content/notes/<topic>/_index.<lang>.md.

    Overview paragraph (anything before the first ## heading).

    ## Section
    - [[slug]]                 written note
    - Plain text idea          unwritten item
      - [[child-slug]]         sub-item (2 spaces per level)

    ## Unsorted                quick captures land here

Editing is line-based: every line that is not touched stays exactly as written.
Writes re-check the file's modification time and refuse if it changed meanwhile.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from . import fm

UNSORTED = "Unsorted"
ITEM_RE = re.compile(r"^(?P<indent>[ \t]*)[-*+]\s+(?P<text>.*?)\s*$")
SECTION_RE = re.compile(r"^##\s+(?P<title>.+?)\s*#*\s*$")
LINK_ONLY_RE = re.compile(r"^\[\[(?P<slug>[A-Za-z0-9][A-Za-z0-9/_-]*)(?:\|(?P<label>[^\]]+))?\]\]$")


class OutlineError(RuntimeError):
    pass


@dataclass
class Item:
    line: int             # index in Outline.lines
    depth: int
    text: str
    section: str

    @property
    def slug(self) -> str | None:
        m = LINK_ONLY_RE.match(self.text)
        return m.group("slug").strip("/").split("/")[-1] if m else None

    @property
    def target(self) -> str | None:
        """Full link target as written ('slug' or 'topic/slug')."""
        m = LINK_ONLY_RE.match(self.text)
        return m.group("slug").strip("/") if m else None

    @property
    def written(self) -> bool:
        return self.slug is not None


@dataclass
class Section:
    title: str
    line: int             # line of the ## heading
    items: list[Item] = field(default_factory=list)


class Outline:
    def __init__(self, path: Path):
        self.path = path
        self.meta, body = fm.read(path)
        self.lines = body.split("\n")
        self.mtime = path.stat().st_mtime_ns
        self._parse()

    # ------------------------------------------------------------ reading
    def _parse(self) -> None:
        self.sections: list[Section] = []
        cur: Section | None = None
        in_code = False
        for i, raw in enumerate(self.lines):
            if raw.lstrip().startswith(("```", "~~~")):
                in_code = not in_code
            if in_code:
                continue
            m = SECTION_RE.match(raw)
            if m:
                cur = Section(m.group("title").strip(), i)
                self.sections.append(cur)
                continue
            m = ITEM_RE.match(raw)
            if m and cur is not None:
                indent = m.group("indent").replace("\t", "  ")
                cur.items.append(Item(i, len(indent) // 2, m.group("text"), cur.title))

    @property
    def items(self) -> list[Item]:
        return [it for s in self.sections for it in s.items]

    @property
    def overview(self) -> str:
        end = self.sections[0].line if self.sections else len(self.lines)
        return "\n".join(self.lines[:end]).strip()

    def section(self, title: str) -> Section | None:
        t = title.strip().lower()
        return next((s for s in self.sections if s.title.lower() == t), None)

    def slugs(self) -> set[str]:
        return {it.slug for it in self.items if it.slug}

    def find(self, query: str) -> list[Item]:
        q = query.strip().lower()
        exact = [it for it in self.items if it.text.lower() == q or (it.slug or "") == q]
        return exact or [it for it in self.items if q in it.text.lower()]

    def block(self, item: Item) -> tuple[int, int]:
        """Line range [start, end) of an item and its sub-items."""
        end = item.line + 1
        while end < len(self.lines):
            nxt = self.lines[end]
            if not nxt.strip():
                break
            m = ITEM_RE.match(nxt)
            if not m or len(m.group("indent").replace("\t", "  ")) // 2 <= item.depth:
                break
            end += 1
        return item.line, end

    # ------------------------------------------------------------ editing
    def _section_end(self, sec: Section) -> int:
        """Line index after the last list line of a section (before trailing blank lines)."""
        nxt = [s.line for s in self.sections if s.line > sec.line]
        end = min(nxt) if nxt else len(self.lines)
        while end - 1 > sec.line and not self.lines[end - 1].strip():
            end -= 1
        return end

    def ensure_section(self, title: str, before_unsorted: bool = True) -> Section:
        sec = self.section(title)
        if sec:
            return sec
        uns = self.section(UNSORTED)
        if before_unsorted and uns and title.lower() != UNSORTED.lower():
            at = uns.line
            self.lines[at:at] = [f"## {title}", ""]
        else:
            while self.lines and not self.lines[-1].strip():
                self.lines.pop()
            self.lines += ["", f"## {title}", ""]
        self._parse()
        return self.section(title)

    def add(self, text: str, section: str = UNSORTED, depth: int = 0) -> Item:
        sec = self.ensure_section(section)
        at = self._section_end(sec)
        if at == sec.line + 1:                       # empty section: keep one blank line after heading
            self.lines[at:at] = [""]
            at += 1
        self.lines[at:at] = ["  " * depth + "- " + text.strip()]
        self._parse()
        return next(it for it in self.items if it.line == at)

    def set_text(self, item: Item, text: str) -> None:
        m = ITEM_RE.match(self.lines[item.line])
        self.lines[item.line] = f"{m.group('indent')}- {text.strip()}"
        self._parse()

    def cut(self, item: Item) -> list[str]:
        a, b = self.block(item)
        out = self.lines[a:b]
        del self.lines[a:b]
        self._parse()
        base = item.depth
        return [l[2 * base:] if l.startswith("  " * base) else l.lstrip() for l in out]

    def paste(self, block: list[str], section: str, after: Item | None = None, depth: int = 0) -> None:
        lines = ["  " * depth + l for l in block]
        if after is not None:
            _, at = self.block(after)
        else:
            sec = self.ensure_section(section)
            at = self._section_end(sec)
            if at == sec.line + 1:
                self.lines[at:at] = [""]
                at += 1
        self.lines[at:at] = lines
        self._parse()

    def remove_links_to(self, slug: str) -> int:
        """Remove items that are exactly [[slug]] (with their sub-items). Returns count."""
        n = 0
        while True:
            hit = next((it for it in self.items if it.slug == slug), None)
            if not hit:
                return n
            self.cut(hit)
            n += 1

    def text(self) -> str:
        return fm.join(self.meta, "\n".join(self.lines))

    def save(self) -> None:
        if self.path.stat().st_mtime_ns != self.mtime:
            raise OutlineError(f"{self.path} changed since it was read (open in an editor?): not written")
        self.path.write_text(self.text(), encoding="utf-8")
        self.mtime = self.path.stat().st_mtime_ns


# ---------------------------------------------------------------- topics

def topic_dir(content_root: Path, topic: str) -> Path:
    return content_root / "notes" / topic


def outline_file(content_root: Path, topic: str, lang: str) -> Path | None:
    d = topic_dir(content_root, topic)
    for cand in [d / f"_index.{lang}.md"] + sorted(d.glob("_index.*.md")):
        if cand.exists():
            return cand
    return None


def topics(content_root: Path) -> list[str]:
    base = content_root / "notes"
    return sorted(d.name for d in base.iterdir() if d.is_dir() and any(d.glob("_index.*.md"))) if base.is_dir() else []


def topic_notes(content_root: Path, topic: str) -> list[str]:
    """Slugs of note bundles directly inside the topic folder."""
    d = topic_dir(content_root, topic)
    return sorted(b.name for b in d.iterdir() if b.is_dir() and any(b.glob("index.*.md"))) if d.is_dir() else []


def new_topic(content_root: Path, topic: str, title: str, lang: str, overview: str = "", id_=None) -> Path:
    path = topic_dir(content_root, topic) / f"_index.{lang}.md"
    if path.exists():
        raise OutlineError(f"topic {topic!r} already exists")
    body = "\n" + (overview.strip() or f"Overview of {title}: what this topic covers and how the notes fit together.") \
        + "\n\n## " + UNSORTED + "\n"
    meta = fm.new_map(title=title, summary="") if id_ is None else fm.new_map(title=title, id=id_, summary="")
    fm.write(path, meta, body)
    return path


def sync(content_root: Path, topic: str, lang: str) -> tuple[list[str], list[str]]:
    """Append notes missing from the outline to Unsorted. Returns (added, dangling links)."""
    path = outline_file(content_root, topic, lang)
    if path is None:
        raise OutlineError(f"topic {topic!r} has no _index file")
    ol = Outline(path)
    have = ol.slugs()
    added = [s for s in topic_notes(content_root, topic) if s not in have]
    for s in added:
        ol.add(f"[[{s}]]", UNSORTED)
    known = {p.name for p in (content_root).rglob("*") if p.is_dir() and any(p.glob("index.*.md"))}
    dangling = sorted({it.slug for it in ol.items if it.slug and it.slug not in known})
    if added:
        ol.save()
    return added, dangling
