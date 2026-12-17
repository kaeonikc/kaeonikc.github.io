"""The site's content: pages, slugs, languages, sections."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import fm

SECTIONS = ("notes", "blog", "teaching", "projects")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_PAGE_RE = re.compile(r"^(_?index)\.([a-z]{2})\.md$")


@dataclass
class Page:
    path: Path              # .../content/notes/cosmology/friedmann/index.en.md
    content_root: Path
    meta: dict
    body: str
    error: str = ""

    @property
    def rel(self) -> Path:
        return self.path.relative_to(self.content_root)

    @property
    def lang(self) -> str:
        m = _PAGE_RE.match(self.path.name)
        return m.group(2) if m else ""

    @property
    def is_section(self) -> bool:
        return self.path.name.startswith("_index")

    @property
    def section(self) -> str:
        return self.rel.parts[0] if len(self.rel.parts) > 1 else ""

    @property
    def bundle(self) -> Path:
        return self.path.parent

    @property
    def slug(self) -> str:
        return self.bundle.name

    @property
    def key_path(self) -> str:
        """Path as Hugo sees it: notes/cosmology/friedmann (no language)."""
        return "/".join(self.bundle.relative_to(self.content_root).parts)

    @property
    def title(self) -> str:
        return str(self.meta.get("title") or self.slug)

    @property
    def draft(self) -> bool:
        return bool(self.meta.get("draft", False))


def load_page(path: Path, content_root: Path) -> Page:
    try:
        meta, body = fm.read(path)
        return Page(path, content_root, meta, body)
    except fm.FrontMatterError as e:
        return Page(path, content_root, {}, path.read_text(encoding="utf-8"), str(e))


def pages(content_root: Path, sections=SECTIONS, include_sections: bool = False) -> list[Page]:
    out = []
    for sec in sections:
        base = content_root / sec
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.md")):
            m = _PAGE_RE.match(p.name)
            if not m or p.name.endswith(".polish-new.md"):
                continue
            if m.group(1) == "_index" and not include_sections:
                continue
            out.append(load_page(p, content_root))
    return out


def slug_index(content_root: Path) -> dict[str, list[Page]]:
    """Every way a page can be addressed by [[...]]: 'friedmann', 'cosmology/friedmann', 'notes/cosmology/friedmann'."""
    idx: dict[str, list[Page]] = {}
    for pg in pages(content_root, sections=tuple(d.name for d in content_root.iterdir() if d.is_dir())):
        parts = pg.key_path.split("/")
        for i in range(len(parts)):
            idx.setdefault("/".join(parts[i:]), []).append(pg)
    return idx


def ref_keys(site: Path) -> set[str]:
    p = site / "data" / "refs.json"
    if not p.exists():
        return set()
    try:
        return set(json.loads(p.read_text(encoding="utf-8")))
    except ValueError:
        return set()


def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def slugify(text: str) -> str:
    """ASCII kebab-case; '' when nothing ASCII remains (e.g. a Thai-only title)."""
    import unicodedata
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()
    return re.sub(r"-{2,}", "-", t)[:60].strip("-")
