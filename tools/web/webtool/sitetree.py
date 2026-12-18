"""One model of the site for every view: `web list` (tables) and `web` (workspace) draw the same tree.

  topic (t3)                      outline order: sections → items (sub-items nested), ideas in place
    section "Foundations"
      item  12 page / p5 idea / ✗ link to a missing note
    section "not in the outline"  notes of the topic that the outline does not list yet
  group Writing · Teaching · Projects
  group Inbox (private)           grabbed chats (i4)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import check as checks, config, content, fm, ids, outline as ol

LOOSE = "not in the outline"
GROUPS = (("Writing", "blog", "post"), ("Teaching", "teaching", "teaching"), ("Projects", "projects", "project"))

# status → (symbol, colour, words); the same in every view
STATUS = {
    "live": ("●", "green", "live"),
    "ready": ("✔", "green", "ready to publish"),
    "check": ("⚑", "yellow", "{n} CHECK{s} to verify"),
    "problem": ("✗", "red", "{n} problem{s}"),
    "missing": ("✗", "red", "no note with this name"),
    "idea": ("○", "grey50", "idea"),
    "raw": ("○", "yellow", "raw"),
    "polished": ("✔", "green", "polished{to}"),
}


@dataclass
class Node:
    kind: str                       # topic | section | item | group | page | chat
    title: str
    id: str = ""
    status: str = ""                # a key of STATUS ("" for topics, sections, groups)
    n: int = 0                      # CHECK / problem count
    to: str = ""                    # polished chat → page id
    langs: tuple = ()
    mtime: float = 0
    depth: int = 0
    data: dict = field(default_factory=dict)     # what the workspace needs to act on it
    children: list = field(default_factory=list)


def status_words(nd: Node) -> str:
    sym, colour, words = STATUS[nd.status]
    words = words.format(n=nd.n, s="s" if nd.n != 1 else "", to=f" → {nd.to}" if nd.to else "")
    return f"[{colour}]{sym} {words}[/]"


def status_symbol(nd: Node) -> str:
    sym, colour, _ = STATUS[nd.status]
    return f"[{colour}]{sym}[/]"


def build(c: config.Config | None = None, refs: list | None = None) -> list[Node]:
    c = c or config.load()
    refs = refs if refs is not None else ids.assign_all(c)
    by_kind = {k: [r for r in refs if r.kind == k] for k in ids.KINDS}
    page_ref = {r.key: r for r in by_kind["page"]}
    idea_id = {(r.topic, ids._norm(r.title)): r.id for r in by_kind["idea"]}

    slugs = content.slug_index(c.content)
    crefs = content.ref_keys(c.site)
    by_key: dict[str, list] = {}
    for pg in content.pages(c.content):
        by_key.setdefault(pg.key_path, []).append(pg)

    def page_node(key: str, extra: dict | None = None, kind: str = "page") -> Node:
        pgs = by_key.get(key, [])
        r = page_ref.get(key)
        mtime = max((p.path.stat().st_mtime for p in pgs), default=0)
        nd = Node(kind, r.title if r else key.split("/")[-1], r.id if r else "", langs=r.langs if r else (),
                  mtime=mtime, data={"key": key, "slug": key.split("/")[-1], **(extra or {})})
        if not any(p.draft for p in pgs):
            nd.status = "live"
            return nd
        errs = [i.msg for pg in pgs if pg.draft for i in checks.check_page(pg, slugs, crefs, publishing=True)
                if i.level == "error"]
        nd.n = sum("[!CHECK]" in m for m in errs)
        nd.status = "check" if nd.n else ("problem" if errs else "ready")
        if nd.status == "problem":
            nd.n = len(errs)
        return nd

    roots: list[Node] = []
    for tr in by_kind["topic"]:
        tp = tr.key
        path = tr.path
        tnode = Node("topic", tr.title, tr.id, langs=tr.langs, mtime=path.stat().st_mtime,
                     data={"topic": tp, "path": path})
        placed = set()
        try:
            o = ol.Outline(path)
            sections = o.sections
        except (OSError, ol.OutlineError, fm.FrontMatterError):
            sections = []
        for s in sections:
            snode = Node("section", s.title, data={"topic": tp, "section": s.title, "path": path})
            stack = [snode]
            for it in s.items:
                base = {"topic": tp, "section": s.title, "path": path, "line": it.line, "depth": it.depth,
                        "text": it.text, "slug": it.slug}
                if it.written:
                    hits = slugs.get(it.target or "")
                    key = hits[0].key_path if hits else None
                    if key:
                        placed.add(key)
                        nd = page_node(key, base, kind="item")
                        nd.data["key"] = key
                    else:
                        nd = Node("item", it.slug or it.text, status="missing", data={**base, "key": None})
                else:
                    nd = Node("item", it.text, idea_id.get((tp, ids._norm(it.text)), ""), status="idea",
                              data={**base, "key": None, "idea": True})
                nd.depth = it.depth
                stack = stack[:it.depth + 1]
                stack[-1].children.append(nd)
                stack.append(nd)
            tnode.children.append(snode)
        loose = [k for k in by_key if k.startswith(f"notes/{tp}/") and k.count("/") == 2 and k not in placed]
        if loose:
            snode = Node("section", LOOSE, data={"topic": tp, "loose": True})
            for k in sorted(loose, key=lambda k: page_ref[k].title.lower() if k in page_ref else k):
                snode.children.append(page_node(k, {"topic": tp}))
            tnode.children.append(snode)
        tnode.mtime = max([tnode.mtime] + [x.mtime for x in walk(tnode)])
        roots.append(tnode)

    for label, sec, kind in GROUPS:
        keys = sorted((k for k in by_key if k.split("/")[0] == sec),
                      key=lambda k: page_ref[k].title.lower() if k in page_ref else k)
        if keys:
            g = Node("group", label, data={"section": sec})
            g.children = [page_node(k, {"kind": kind}) for k in keys]
            roots.append(g)

    chats = by_kind["inbox"]
    if chats:
        page_of = {str(Path(r.path).relative_to(c.site)): r.id for r in by_kind["page"]}
        g = Node("group", "Inbox", data={"inbox": True})
        for r in chats:
            meta = ids._meta(r.path)
            nd = Node("chat", r.title, r.id, mtime=r.path.stat().st_mtime,
                      data={"path": r.path, "source": str(meta.get("source") or "")})
            if meta.get("polished_to"):
                nd.status = "polished"
                nd.to = page_of.get(str(meta["polished_to"]).replace(".polish-new", ""), "")
            else:
                nd.status = "raw"
            g.children.append(nd)
        roots.append(g)
    return roots


def walk(node: Node):
    for ch in node.children:
        yield ch
        yield from walk(ch)


# ================================================================== the whole site (web site, workspace)

GENERATED = {"cv": "CV page", "publications": "publication list"}     # built from data/cv.json by `cv web`
SITE_STATUS = {
    "live": ("●", "green", "live"),
    "preview": ("○", "yellow", "preview only"),
    "hidden": ("–", "grey50", "hidden"),
    "empty": ("·", "grey50", "empty"),
    "missing": ("✗", "red", "no folder"),
}
STATUS.update({f"site-{k}": v for k, v in SITE_STATUS.items()})


def _toml(path: Path) -> dict:
    try:
        import tomllib
    except ModuleNotFoundError:          # Python < 3.11 (tests on older Pythons)
        import tomli as tomllib          # type: ignore
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def norm_target(path: str) -> str | None:
    """'{/cv,/cv/**}', '/cv', '/cv/**' → 'cv' (the section a cascade block targets)."""
    import re
    parts = [x.strip() for x in str(path).strip("{}").split(",") if x.strip()]
    dirs = {re.sub(r"(/\*\*)?$", "", x).strip("/") for x in parts}
    return dirs.pop() if len(dirs) == 1 else None


def switches(site: Path) -> dict[str, str]:
    """Section folder → "always" | "never", from the [[cascade]] build switches in hugo.toml."""
    out = {}
    for block in _toml(site / "hugo.toml").get("cascade", []) or []:
        tgt = norm_target((block.get("target") or {}).get("path", ""))
        render = (block.get("build") or {}).get("render")
        if tgt and render:
            out[tgt] = str(render)
    return out


def labels(site: Path) -> dict[str, dict[str, str]]:
    """Menu labels by language: theme i18n, overridden by the site's own i18n."""
    cfg = _toml(site / "hugo.toml")
    theme = cfg.get("theme", "acad")
    out: dict[str, dict[str, str]] = {}
    for base in (site / "themes" / str(theme) / "i18n", site / "i18n"):
        for f in sorted(base.glob("*.toml")) if base.is_dir() else []:
            for k, v in _toml(f).items():
                v = v.get("other") if isinstance(v, dict) else v
                if isinstance(v, str):
                    out.setdefault(f.stem, {})[k] = v
    return out


def cv_info(site: Path) -> dict:
    import json
    f = site / "data" / "cv.json"
    info = {"pubs": 0, "pdfs": sorted(p.name for p in (site / "static" / "cv").glob("*.pdf")), "mtime": 0.0,
            "updated": ""}
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        info["mtime"] = f.stat().st_mtime
        en = d.get("en", d) if isinstance(d, dict) else {}
        info["updated"] = str(en.get("updated", ""))
        for sec in en.get("sections", []) or []:
            if sec.get("id") == "publications" or sec.get("kind") == "pubs":
                for g in sec.get("groups", []) or []:
                    info["pubs"] += len(g.get("items", []) or []) if isinstance(g, dict) else 0
    except (OSError, ValueError, AttributeError):
        pass
    return info


def _index(folder: Path, lang: str) -> Path | None:
    files = sorted(folder.glob("_index.*.md")) + sorted(folder.glob("index.*.md"))
    pref = [f for f in files if f.name.split(".")[1] == lang]
    return (pref or files or [None])[0]


def sections(c: config.Config) -> list[dict]:
    """Every site section in menu order: Home, menu items by weight, then folders not in the menu."""
    site = c.site
    cfg = _toml(site / "hugo.toml")
    menu = sorted((cfg.get("menus", cfg.get("menu", {})) or {}).get("main", []) or [],
                  key=lambda m: (m.get("weight", 0), m.get("identifier", "")))
    lab = labels(site)
    sw = switches(site)
    root = c.content

    def entry(dir_: str, name: str, in_menu: bool, weight=None) -> dict:
        folder = root / dir_ if dir_ else root
        idx = _index(folder, c.lang) if folder.is_dir() else None
        meta = fm.read(idx)[0] if idx else {}
        files = sorted(folder.glob("*index.*.md")) if folder.is_dir() else []
        langs = tuple(sorted({f.name.split(".")[1] for f in files}))
        en = lab.get("en", {}).get(name) or str(meta.get("title") or (name or "home").capitalize())
        th = lab.get("th", {}).get(name, "")
        if not dir_:
            en, th = "Home", "หน้าแรก"
        n_pages = sum(1 for p in folder.rglob("index.*.md")) if dir_ and folder.is_dir() and idx and idx.name.startswith("_") else 0
        if dir_ and not folder.is_dir():
            status = "missing"
        elif sw.get(dir_) == "never":
            status = "hidden"
        elif meta.get("draft"):
            status = "preview"
        elif dir_ and idx and idx.name.startswith("_") and n_pages == 0 and dir_ not in GENERATED \
                and not any(d.is_dir() for d in folder.iterdir()):
            status = "empty"
        else:
            status = "live"
        mtimes = [p.stat().st_mtime for p in folder.rglob("*.md")] if folder.is_dir() and dir_ else \
                 [p.stat().st_mtime for p in files]
        return {"dir": dir_, "name": name or "home", "label": en, "label_th": th, "menu": in_menu, "weight": weight,
                "url": "/" + (dir_ + "/" if dir_ else ""), "folder": folder, "index": idx, "status": status,
                "switch": sw.get(dir_), "generated": dir_ in GENERATED, "langs": langs, "pages": n_pages,
                "mtime": max(mtimes, default=0.0)}

    out = [entry("", "home", False)]
    seen = {""}
    for m in menu:
        ref = str(m.get("pageRef") or m.get("url") or "").strip("/")
        name = str(m.get("identifier") or ref)
        if ref in seen:
            continue
        seen.add(ref)
        out.append(entry(ref, name, True, m.get("weight")))
    for d in sorted(root.iterdir()) if root.is_dir() else []:
        if d.is_dir() and d.name not in seen and any(d.glob("*index.*.md")):
            out.append(entry(d.name, d.name, False))
    return out


def contents(sec: dict, tree_by_dir: dict, cvi: dict) -> str:
    """One line on what a section holds."""
    d = sec["dir"]
    if d == "":
        return "home page"
    if d in GENERATED:
        if d == "publications":
            return f"{cvi['pubs']} publications · from cv (mycv)"
        return f"{len(cvi['pdfs'])} PDF{'s' if len(cvi['pdfs']) != 1 else ''} · from cv (mycv)"
    if d == "notes":
        topics = [n for n in tree_by_dir.get("notes", []) if n.kind == "topic"]
        notes = [x for t in topics for x in walk(t) if x.kind in ("item", "page") and x.status not in ("idea", "missing")]
        ideas = sum(1 for t in topics for x in walk(t) if x.status == "idea")
        live = sum(x.status == "live" for x in notes)
        return (f"{len(topics)} topic{'s' if len(topics) != 1 else ''} · {len(notes)} note{'s' if len(notes) != 1 else ''}"
                + (f" ({live} live)" if notes else "") + (f" · {ideas} idea{'s' if ideas != 1 else ''}" if ideas else ""))
    if d == "map":
        return "graph of the notes"
    kids = tree_by_dir.get(d, [])
    if kids:
        word = {"blog": "post"}.get(d, "page")
        live = sum(k.status == "live" for k in kids)
        return f"{len(kids)} {word}{'s' if len(kids) != 1 else ''}" + (f" ({live} live)" if live != len(kids) else "")
    if sec["index"] is not None and not sec["index"].name.startswith("_"):
        return "page"
    return "no pages yet"


def site(c: config.Config | None = None, refs: list | None = None) -> list[Node]:
    """The whole site in menu order. Notes holds the topics; blog/teaching/projects hold their pages;
    then a 'not in menu' group and the private inbox."""
    c = c or config.load()
    refs = refs if refs is not None else ids.assign_all(c)
    sid = {r.key: r.id for r in refs if r.kind == "section"}
    tree = build(c, refs)
    by_dir: dict[str, list] = {"notes": [n for n in tree if n.kind == "topic"]}
    for g in tree:
        if g.kind == "group" and g.data.get("section"):
            by_dir[g.data["section"]] = g.children
    inbox = [g for g in tree if g.kind == "group" and g.data.get("inbox")]
    cvi = cv_info(c.site)
    out, extra = [], []
    for sec in sections(c):
        mt = sec["mtime"]
        if sec["dir"] in GENERATED:
            mt = cvi["mtime"] or mt
        nd = Node("site", sec["label"], sid.get(sec["dir"] or "home", ""), status=f"site-{sec['status']}",
                  langs=sec["langs"], mtime=mt, data={**sec, "contents": contents(sec, by_dir, cvi)})
        nd.children = list(by_dir.get(sec["dir"], []))
        (out if sec["menu"] or sec["dir"] == "" else extra).append(nd)
    if extra:
        g = Node("group", "not in menu", data={"notmenu": True})
        g.children = extra
        out.append(g)
    return out + inbox


def map_data(c: config.Config | None = None, refs: list | None = None, ideas: bool = True) -> dict:
    """Nodes + links for the whole-site map (sitemap.js): Home → sections → topics → notes/pages (→ ideas)."""
    from . import graph
    c = c or config.load()
    refs = refs if refs is not None else ids.assign_all(c)
    tree = site(c, refs)
    nodes: list[dict] = []
    seen: set[str] = set()

    def page_url(key: str, langs) -> str:
        pre = "" if (not langs or c.lang in langs or "en" in langs) else f"/{langs[0]}"
        return f"{pre}/{key}/"

    def status_of(nd) -> str:
        st = nd.status.removeprefix("site-")
        return {"ready": "draft", "check": "draft", "problem": "draft", "polished": "live", "raw": "draft"}.get(st, st)

    def add(nid, label, kind, status, url, ref, parent):
        if nid in seen:
            return
        seen.add(nid)
        nodes.append({"id": nid, "label": label, "kind": kind, "status": status, "url": url, "ref": ref, "parent": parent})

    def items(nd, parent):
        for ch in nd.children:
            if ch.kind == "section":                       # outline section: flatten into the topic
                items(ch, parent)
                continue
            if ch.status == "idea":
                if ideas:
                    add(f"idea:{parent}:{ch.title}", ch.title, "idea", "idea", "", ch.id, parent)
                continue
            if ch.status == "missing":
                add(f"missing:{parent}:{ch.title}", ch.title, "note", "missing", "", "", parent)
                continue
            key = ch.data.get("key")
            if not key:
                continue
            add(key, ch.title, "note" if key.startswith("notes/") else "page", status_of(ch),
                page_url(key, ch.langs), ch.id, parent)
            if ch.children:
                items(ch, key)

    home = "sec:home"
    for nd in tree:
        secs = [nd] if nd.kind == "site" else (nd.children if nd.data.get("notmenu") else [])
        for sec in secs:
            d = sec.data["dir"]
            sid = f"sec:{d or 'home'}"
            add(sid, sec.title, "home" if not d else "section", status_of(sec), sec.data["url"], sec.id,
                None if not d else home)
            for ch in sec.children:
                if ch.kind == "topic":
                    tid = f"topic:{ch.data['topic']}"
                    add(tid, ch.title, "topic", "live", f"/notes/{ch.data['topic']}/", ch.id, sid)
                    items(ch, tid)
                else:
                    items(Node("x", "", children=[ch]), sid)
    g = graph.build(c.content, c.lang)
    links = [{"source": a, "target": b} for a, b in g.links if a in seen and b in seen and a != b]
    return {"nodes": nodes, "links": links}
