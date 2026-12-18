"""Stable short IDs for everything `web` works with (all local).

  12   page   (notes, blog, teaching, projects)  stored as `id: 12` in every index.<lang>.md of the bundle
  t3   topic  stored as `id: t3` in content/notes/<topic>/_index.<lang>.md
  i4   inbox  stored as `id: i4` in the private <inbox>/*.raw.md
  p5   idea   (unwritten outline item)           private registry only (outline text stays clean)
  v6   vault  (Obsidian note)                    private registry only (the vault is never written)
  s2   site section (menu item, Home, search …)  private registry only (keyed by content folder)

IDs are never reused: the registry keeps a high-water mark per kind. Front matter is the source of
truth for pages/topics/inbox; the registry (~/.local/share/web/ids.json, or $WEB_STATE) holds the
counters, ideas and vault notes. Hugo has no `id` front-matter key, so the site ignores it.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from . import config, content, fm

KINDS = ("page", "topic", "inbox", "idea", "vault", "section")
PREFIX = {"page": "", "topic": "t", "inbox": "i", "idea": "p", "vault": "v", "section": "s"}
ID_RE = re.compile(r"^(?:\d+|[tipvs]\d+)$")


@dataclass
class Ref:
    kind: str
    id: str
    title: str
    path: Path                  # file to open
    folder: Path                # folder for `web cd`
    key: str                    # slug / key_path / topic / inbox stem / vault label
    status: str = ""
    topic: str = ""
    line: int = 0               # ideas: 1-based line in the outline file
    langs: tuple = ()
    section: str = ""
    extra: dict = field(default_factory=dict)


def parse(ref: str) -> tuple[str, str] | None:
    ref = ref.strip()
    if not ID_RE.match(ref):
        return None
    kind = {"t": "topic", "i": "inbox", "p": "idea", "v": "vault", "s": "section"}.get(ref[0], "page")
    return kind, ref


def _norm(s: str) -> str:
    return unicodedata.normalize("NFC", str(s)).strip().casefold()


def _num(v) -> int:
    m = re.match(r"^[tipvs]?(\d+)$", str(v).strip())
    return int(m.group(1)) if m else 0


# ------------------------------------------------------------------ registry

def registry_path() -> Path:
    if os.environ.get("WEB_STATE"):
        return Path(os.environ["WEB_STATE"]).expanduser() / "ids.json"
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "web" / "ids.json"


class Registry:
    def __init__(self):
        self.path = registry_path()
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}
        self.data.setdefault("version", 1)
        self.data.setdefault("high", {})
        self.data.setdefault("ideas", {})
        self.data.setdefault("vault", {})
        self.data.setdefault("sections", {})
        self.dirty = False

    def bump(self, kind: str, n: int) -> None:
        if n > self.data["high"].get(kind, 0):
            self.data["high"][kind] = n
            self.dirty = True

    def next(self, kind: str, seen: int = 0) -> str:
        n = max(self.data["high"].get(kind, 0), seen) + 1
        self.bump(kind, n)
        return f"{PREFIX[kind]}{n}"

    def save(self) -> None:
        if not self.dirty:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)
        self.dirty = False


# ------------------------------------------------------------------ writing an id into front matter

def stamp(meta, value) -> bool:
    """Add `id` (after title) if absent. Never changes an existing id."""
    if "id" in meta:
        return False
    pos = list(meta.keys()).index("title") + 1 if "title" in meta else 0
    try:
        meta.insert(pos, "id", value)
    except AttributeError:
        meta["id"] = value
    return True


def _write_id(path: Path, value) -> bool:
    """Add the id to one file, unless vim has it open or it has no readable front matter."""
    if (path.parent / f".{path.name}.swp").exists():
        return False
    try:
        before = path.stat().st_mtime_ns
        meta, body = fm.read(path)
    except (OSError, fm.FrontMatterError):
        return False
    if not stamp(meta, value):
        return False
    if path.stat().st_mtime_ns != before:
        return False
    fm.write(path, meta, body)
    return True


def new_id(kind: str, c: config.Config | None = None) -> int | str:
    """A fresh id for something being created now (counts what is already on disk)."""
    c = c or config.load()
    reg = Registry()
    seen = _max_on_disk(c, kind)
    v = reg.next(kind, seen)
    reg.save()
    return int(v) if kind == "page" else v


# ------------------------------------------------------------------ scanning

def _bundles(c) -> dict[str, list[content.Page]]:
    by: dict[str, list[content.Page]] = {}
    for pg in content.pages(c.content):
        by.setdefault(pg.key_path, []).append(pg)
    return by


def _topic_files(c) -> dict[str, list[Path]]:
    base = c.content / "notes"
    out = {}
    for d in sorted(base.iterdir()) if base.is_dir() else []:
        files = sorted(d.glob("_index.*.md")) if d.is_dir() else []
        if files:
            out[d.name] = files
    return out


def _inbox_files(c) -> list[Path]:
    return sorted(c.inbox.glob("*.raw.md")) if c.inbox and c.inbox.is_dir() else []


def _meta(path: Path) -> dict:
    try:
        return fm.read(path)[0]
    except (OSError, fm.FrontMatterError):
        return {}


def _max_on_disk(c, kind: str) -> int:
    vals = []
    if kind == "page":
        vals = [pg.meta.get("id") for pgs in _bundles(c).values() for pg in pgs]
    elif kind == "topic":
        vals = [_meta(f).get("id") for fs in _topic_files(c).values() for f in fs]
    elif kind == "inbox":
        vals = [_meta(f).get("id") for f in _inbox_files(c)]
    return max([_num(v) for v in vals if v is not None] or [0])


def _body_start(path: Path) -> int:
    """1-based file line of the first body line (after the closing ---)."""
    lines = path.read_text(encoding="utf-8").split("\n")
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                return i + 2
    return 1


def scan(c: config.Config | None = None, write: bool = False, vault: bool = False) -> list[Ref]:
    """Everything with its ID. write=True gives IDs to what has none (front matter, add-only)."""
    from . import outline as ol, obsidian
    c = c or config.load()
    reg = Registry()
    refs: list[Ref] = []

    # pages: oldest first, so the first backfill numbers them by date
    bundles = _bundles(c)
    for kind in ("page",):
        reg.bump(kind, _max_on_disk(c, kind))

    def page_order(item):
        pgs = item[1]
        return (str(pgs[0].meta.get("date") or "9999"), item[0])
    for key, pgs in sorted(bundles.items(), key=page_order):
        pgs = sorted(pgs, key=lambda p: p.lang != c.lang)
        have = next((pg.meta.get("id") for pg in pgs if pg.meta.get("id") is not None), None)
        if have is None and write:
            have = int(reg.next("page"))
        if write and have is not None:
            for pg in pgs:
                if pg.meta.get("id") is None and _write_id(pg.path, have):
                    pg.meta["id"] = have
        main = pgs[0]
        status = "draft" if any(p.draft for p in pgs) else "published"
        refs.append(Ref("page", str(have) if have is not None else "", main.title, main.path, main.bundle, key,
                        status, topic=key.split("/")[1] if key.startswith("notes/") and key.count("/") >= 2 else "",
                        langs=tuple(sorted(p.lang for p in pgs)),
                        extra={"section": main.section, "titles": [p.title for p in pgs]}))

    # topics
    reg.bump("topic", _max_on_disk(c, "topic"))
    for tp, files in _topic_files(c).items():
        metas = [(f, _meta(f)) for f in files]
        have = next((m.get("id") for _, m in metas if m.get("id") is not None), None)
        if have is None and write:
            have = reg.next("topic")
        if write and have is not None:
            for f, m in metas:
                if m.get("id") is None:
                    _write_id(f, have)
        main = next((f for f, _ in metas if f.name == f"_index.{c.lang}.md"), files[0])
        title = str(dict(metas)[main].get("title") or tp)
        refs.append(Ref("topic", str(have) if have is not None else "", title, main, main.parent, tp, topic=tp,
                        langs=tuple(f.name.split(".")[1] for f in files)))

    # inbox (private)
    reg.bump("inbox", _max_on_disk(c, "inbox"))
    for f in sorted(_inbox_files(c), key=lambda p: (str(_meta(p).get("captured") or ""), p.name)):
        m = _meta(f)
        have = m.get("id")
        if have is None and write:
            have = reg.next("inbox")
            if not _write_id(f, have):
                have = None
        status = f"polished → {m['polished_to']}" if m.get("polished_to") else "raw"
        refs.append(Ref("inbox", str(have or ""), str(m.get("title") or f.stem), f, f.parent,
                        f.name.removesuffix(".raw.md"), status, extra={"captured": str(m.get("captured", ""))[:10]}))

    # site sections (menu order): registry keyed by content folder ("" = Home)
    from . import sitetree
    smap = reg.data["sections"]
    for sec in sitetree.sections(c):
        skey = sec["dir"] or "home"
        sid = smap.get(skey)
        if sid is None and write:
            sid = reg.next("section")
            smap[skey] = sid
        refs.append(Ref("section", sid or "", sec["label"], sec["index"] or c.site / "hugo.toml",
                        sec["folder"], sec["dir"] or "home", sec["status"],
                        extra={"name": sec["name"], "url": sec["url"]}))

    # ideas: registry keyed by topic + normalised text
    ideas = reg.data["ideas"]
    by_key = {(v["topic"], v["text"]): k for k, v in ideas.items() if v.get("state") == "open"}
    alive = set()
    for tp in ol.topics(c.content):
        path = ol.outline_file(c.content, tp, c.lang)
        o = ol.Outline(path)
        start = _body_start(path)
        for it in o.items:
            if it.written:
                continue
            k = (tp, _norm(it.text))
            pid = by_key.get(k)
            if pid is None and write:
                pid = reg.next("idea")
                ideas[pid] = {"topic": tp, "text": k[1], "state": "open"}
                by_key[k] = pid
                reg.dirty = True
            if pid:
                alive.add(pid)
            refs.append(Ref("idea", pid or "", it.text, path, path.parent, it.text, "idea", topic=tp,
                            line=start + it.line, section=it.section))
    if write:
        for pid, v in ideas.items():
            if v.get("state") == "open" and pid not in alive:
                v["state"] = "gone"
                reg.dirty = True

    # vault (only read): registry keyed by root + relative path
    if vault:
        vmap = reg.data["vault"]
        for f, label, ready in obsidian.notes(c.vault, c.ready):
            k = ("ready:" if ready else "vault:") + label
            vid = vmap.get(k)
            if vid is None and write:
                vid = reg.next("vault")
                vmap[k] = vid
                reg.dirty = True
            refs.append(Ref("vault", vid or "", f.stem, f, f.parent, label, "★ ready" if ready else "vault"))

    if write:
        reg.save()
    return refs


def assign_all(c: config.Config | None = None, vault: bool = False) -> list[Ref]:
    return scan(c, write=True, vault=vault)


def mark_expanded(pid: str, page_id) -> None:
    reg = Registry()
    if pid in reg.data["ideas"]:
        reg.data["ideas"][pid].update(state="expanded", page=str(page_id))
        reg.dirty = True
        reg.save()


def mark_imported(vid: str, page_id) -> None:
    reg = Registry()
    reg.data.setdefault("imported", {})[vid] = str(page_id)
    reg.dirty = True
    reg.save()


def idea_target(pid: str) -> str | None:
    """An expanded idea's page id (so `web p5` opens what it became)."""
    v = Registry().data["ideas"].get(pid)
    return v.get("page") if v and v.get("state") == "expanded" else None


# ------------------------------------------------------------------ resolving a reference

def resolve(c: config.Config | None, ref: str, kinds=KINDS, refs: list[Ref] | None = None) -> list[Ref]:
    """0, 1 or several matches for an ID, slug, path, topic, inbox stem or part of a title."""
    c = c or config.load()
    refs = refs if refs is not None else scan(c, write=True, vault="vault" in kinds)
    refs = [r for r in refs if r.kind in kinds]
    ref = ref.strip().strip("/")
    p = parse(ref)
    if p:
        kind, rid = p
        if kind == "idea" and (tgt := idea_target(rid)):
            return [r for r in refs if r.kind == "page" and r.id == tgt]
        hit = [r for r in refs if r.kind == kind and r.id == rid]
        if hit:
            return hit
    exact = [r for r in refs if ref in (r.key, r.key.split("/")[-1], r.id, r.extra.get("name")) or
             (r.kind == "page" and r.key.endswith("/" + ref))]
    if exact:
        return exact
    q = _norm(ref)
    if not q:
        return []
    return [r for r in refs if q in _norm(r.key) or any(q in _norm(t) for t in [r.title] + r.extra.get("titles", []))]


def problems(c: config.Config | None = None) -> list[tuple[Path, str]]:
    """Duplicate ids (e.g. a copied bundle), translations with different ids, malformed ids."""
    c = c or config.load()
    out, seen = [], {}
    for key, pgs in _bundles(c).items():
        vals = {str(pg.meta.get("id")) for pg in pgs if pg.meta.get("id") is not None}
        for pg in pgs:
            v = pg.meta.get("id")
            if v is not None and not re.fullmatch(r"\d+", str(v)):
                out.append((pg.path, f"id {v!r} should be a number"))
        if len(vals) > 1:
            out.append((pgs[0].path, f"translations have different ids: {', '.join(sorted(vals))}"))
        for v in vals:
            if v in seen and seen[v] != key:
                out.append((pgs[0].path, f"id {v} is also used by {seen[v]} (copied page? run: web ids --fix)"))
            seen.setdefault(v, key)
    tseen = {}
    for tp, files in _topic_files(c).items():
        for f in files:
            v = _meta(f).get("id")
            if v is not None and not re.fullmatch(r"t\d+", str(v)):
                out.append((f, f"topic id {v!r} should look like t3"))
            elif v is not None and tseen.setdefault(str(v), tp) != tp:
                out.append((f, f"topic id {v} is also used by {tseen[str(v)]}"))
    return out


def fix_duplicates(c: config.Config | None = None) -> list[str]:
    """Give the newer copy of a duplicated page id a fresh id. Returns what changed."""
    c = c or config.load()
    reg = Registry()
    reg.bump("page", _max_on_disk(c, "page"))
    first: dict[str, str] = {}
    changed = []
    bundles = sorted(_bundles(c).items(), key=lambda kv: min(p.path.stat().st_mtime for p in kv[1]))
    for key, pgs in bundles:
        v = next((str(p.meta.get("id")) for p in pgs if p.meta.get("id") is not None), None)
        if v is None:
            continue
        if v in first and first[v] != key:
            new = int(reg.next("page"))
            for pg in pgs:
                meta, body = fm.read(pg.path)
                meta["id"] = new
                fm.write(pg.path, meta, body)
            changed.append(f"{key}: {v} → {new}")
        else:
            first[v] = key
    reg.save()
    return changed


def problems_for(content_root: Path) -> list[tuple[Path, str]]:
    from types import SimpleNamespace
    return problems(SimpleNamespace(content=content_root, lang="en"))
