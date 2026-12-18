"""`web` with no arguments: a Notion-like tree of the site with vim keys (Textual).

Tree: Topics → outline sections → items (sub-items nested) · Writing · Teaching · Projects.
All changes go through outline.py / move.py, the same code the subcommands use.
dd marks an item to move (nothing is removed until you paste with p/P; Esc cancels).
"""
from __future__ import annotations

import shlex
import subprocess
import time
from pathlib import Path

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Footer, Input, Label, Static, Tree

from . import config, content, fm, graph, ids, move, outline as ol

HELP = """[b]web — keys[/b]

[b]j / k[/b]  down / up        [b]h / l[/b]  collapse / expand      [b]g / G[/b]  top / bottom
[b]o / O[/b]  new idea below / above (in the outline)
[b]dd[/b]     mark item to move     [b]p / P[/b]  put it below / above the cursor     [b]Esc[/b] cancel
[b]r[/b]      rename (idea text, section heading, or note title)
[b]e / E[/b]  edit in vim / in VS Code (note, or the topic outline)
[b]x[/b]      expand idea → draft note        [b]X[/b]  expand with a Claude first draft (uses tokens)
[b]a[/b]      quick capture into this topic's Unsorted
[b]t[/b]      new topic          [b]s[/b]  new section in this topic
[b]:[/b]      go to an ID (12, t3, p5, s2)
[b]v[/b]      show or hide a site section (edits hugo.toml, asks first)
[b]m[/b]      open the map in the browser
[b]/[/b]      search            [b]n[/b]  next match
[b]u[/b]      undo last outline change (note moves are not undone; see web mv)
[b]?[/b]      this help          [b]q[/b]  quit

● published   ✎ draft   ○ idea   ✗ link to a missing note
"""


class Ask(ModalScreen[str | None]):
    DEFAULT_CSS = """
    Ask { align: center middle; }
    Ask > Vertical { width: 70; height: auto; border: round $accent; padding: 1 2; background: $panel; }
    Ask Input { margin-top: 1; }
    """
    BINDINGS = [Binding("escape", "cancel", "cancel")]

    def __init__(self, question: str, value: str = ""):
        super().__init__()
        self.question, self.value = question, value

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label(self.question)
            yield Input(value=self.value, id="ask")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.dismiss(event.value.strip() or None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class Help(ModalScreen[None]):
    DEFAULT_CSS = "Help { align: center middle; } Help > Static { width: 84; border: round $accent; padding: 1 2; background: $panel; }"
    BINDINGS = [Binding("escape,q,question_mark", "dismiss_help", "close")]

    def compose(self) -> ComposeResult:
        yield Static(HELP)

    def action_dismiss_help(self) -> None:
        self.dismiss(None)


class WebApp(App):
    TITLE = "web"
    CSS = """
    #tree { width: 55%; border-right: solid $panel-lighten-2; }
    #preview { width: 45%; padding: 1 2; }
    """
    BINDINGS = [
        Binding("j", "down", "down", show=False), Binding("k", "up", "up", show=False),
        Binding("h", "collapse", "collapse", show=False), Binding("l", "expand_node", "expand", show=False),
        Binding("g", "top", show=False), Binding("G", "bottom", show=False),
        Binding("o", "new_below", "new"), Binding("O", "new_above", show=False),
        Binding("d", "d", "dd move"), Binding("p", "put_below", "put"), Binding("P", "put_above", show=False),
        Binding("escape", "cancel_mark", show=False),
        Binding("r", "rename", "rename"), Binding("e", "edit", "edit"), Binding("E", "edit_code", show=False),
        Binding("x", "expand_idea", "expand"), Binding("X", "expand_ai", show=False),
        Binding("a", "capture", "capture"), Binding("t", "new_topic", "topic"), Binding("s", "new_section", show=False),
        Binding("m", "map", "map"), Binding("slash", "search", "search"), Binding("n", "next_match", show=False),
        Binding("colon", "goto_id", "go to ID"),
        Binding("v", "toggle_site", "show/hide section"),
        Binding("u", "undo", "undo"), Binding("question_mark", "help", "help"), Binding("q", "quit", "quit"),
    ]

    def __init__(self, cfg: config.Config | None = None):
        super().__init__()
        self.cfg = cfg or config.load()
        self.marked: dict | None = None
        self.undo: list[tuple[Path, str]] = []
        self.last_d = 0.0
        self.query_text = ""

    # ------------------------------------------------------------ layout & data
    def compose(self) -> ComposeResult:
        with Horizontal():
            yield Tree("site", id="tree")
            yield Static("", id="preview")
        yield Footer()

    def on_mount(self) -> None:
        self.tw = self.query_one("#tree", Tree)
        self.tw.show_root = False
        self.reload()
        self.tw.focus()

    def reload(self, keep: tuple | None = None) -> None:
        """Draw the whole site (sitetree.site): menu order like `web site`, notes like `web list`."""
        from . import sitetree
        c = self.cfg.content
        keep = keep or self._key(self.tw.cursor_node)
        self.graph = graph.build(c, self.cfg.lang)
        tree = sitetree.site(self.cfg)
        t = self.tw
        t.clear()

        def label(nd) -> str:
            title = _esc(_plain(nd.title))
            if nd.status == "idea":
                title = f"[italic]{title}[/italic]"
            extra = ""
            if nd.status in ("check", "problem", "missing", "polished"):
                extra = "  [dim]" + _esc(Text.from_markup(sitetree.status_words(nd)).plain[2:]) + "[/dim]"
            mark = f"[reverse]{title}[/reverse]" if self.marked and nd.data.get("path") == self.marked.get("path") \
                and nd.data.get("line") == self.marked.get("line") and nd.kind == "item" else title
            return f"[cyan]{nd.id:>4}[/cyan] {sitetree.status_symbol(nd) if nd.status else ' '} {mark}{extra}"

        def add_items(parent, nodes):
            for nd in nodes:
                d = dict(nd.data)
                d["kind"] = "item" if nd.kind == "item" else ("chat" if nd.kind == "chat" else "note")
                child = parent.add(Text.from_markup(label(nd)), data=d, expand=True) if nd.children \
                    else parent.add_leaf(Text.from_markup(label(nd)), data=d)
                if nd.children:
                    add_items(child, nd.children)

        def draw_topic(parent, nd):
            tn = parent.add(Text.from_markup(f"[cyan]{nd.id:>4}[/cyan] [b]{_esc(nd.title)}[/b] [dim]{nd.data['topic']}/[/dim]"),
                            data={"kind": "topic", "topic": nd.data["topic"], "path": nd.data["path"]}, expand=True)
            for sec in nd.children:
                if sec.data.get("loose"):
                    sn = tn.add(Text.from_markup(f"     [magenta]▸ {sitetree.LOOSE}[/magenta]"),
                                data={"kind": "group", "topic": sec.data["topic"]}, expand=True)
                else:
                    sn = tn.add(Text.from_markup(f"     [cyan]▸ {_esc(sec.title)}[/cyan]"),
                                data={"kind": "section", **sec.data}, expand=True)
                add_items(sn, sec.children)

        def draw_site(parent, nd):
            d = nd.data
            extra = "" if nd.status == "site-live" else f" {Text.from_markup(sitetree.status_words(nd)).plain[2:]}"
            lbl = (f"[cyan]{nd.id:>4}[/cyan] {sitetree.status_symbol(nd)} [b]{_esc(nd.title)}[/b] "
                   f"[dim]{d['url']}  {_esc(d['contents'])}{_esc(extra)}[/dim]")
            data = {"kind": "site", "key": d["dir"] or "home", "dir": d["dir"], "path": d["index"], "url": d["url"],
                    "generated": d["generated"], "id": nd.id}
            sn = parent.add(Text.from_markup(lbl), data=data, expand=d["dir"] == "notes") if nd.children \
                else parent.add_leaf(Text.from_markup(lbl), data=data)
            for ch in nd.children:
                draw_topic(sn, ch) if ch.kind == "topic" else add_items(sn, [ch])

        for nd in tree:
            if nd.kind == "site":
                draw_site(t.root, nd)
            elif nd.data.get("notmenu"):
                g = t.root.add(Text.from_markup(f"     [dim]not in the menu ({len(nd.children)})[/dim]"),
                               data={"kind": "group"}, expand=any(ch.data["dir"] == "notes" for ch in nd.children))
                for ch in nd.children:
                    draw_site(g, ch)
            else:
                g = t.root.add(Text.from_markup(f"     [b]{nd.title}[/b] [dim]({len(nd.children)})  private[/dim]"),
                               data={"kind": "group"}, expand=False)
                add_items(g, nd.children)
        if keep:
            self._goto(keep)

    def _key(self, node) -> tuple | None:
        if node is None or not node.data:
            return None
        d = node.data
        return (d.get("kind"), d.get("topic"), d.get("section"), d.get("text") or d.get("key"))

    def _all_nodes(self):
        out, stack = [], list(reversed(self.tw.root.children))
        while stack:
            n = stack.pop()
            out.append(n)
            stack += list(reversed(n.children))
        return out

    def _goto(self, key: tuple) -> bool:
        for n in self._all_nodes():
            if self._key(n) == key:
                p = n.parent
                while p is not None:
                    p.expand()
                    p = p.parent
                self.call_after_refresh(self.tw.move_cursor, n)
                return True
        return False

    @property
    def cur(self) -> dict:
        n = self.tw.cursor_node
        return (n.data or {}) if n else {}

    # ------------------------------------------------------------ preview
    def on_tree_node_highlighted(self, event: Tree.NodeHighlighted) -> None:
        d = event.node.data or {}
        self.query_one("#preview", Static).update(self._preview(d))

    def _preview(self, d: dict) -> str:
        g = self.graph
        kind = d.get("kind")
        if kind == "site":
            from . import sitetree, siteswitch
            sec = next((x for x in sitetree.sections(self.cfg) if (x["dir"] or "home") == d["key"]), None)
            if sec is None:
                return ""
            src = "data/cv.json + static/cv ← cv (mycv)" if sec["generated"] else f"content/{sec['dir']}"
            sw = {"never": "off", "always": "on"}.get(sec.get("switch") or "", "none (always shown)")
            st = sitetree.SITE_STATUS[sec["status"]][2]
            links = siteswitch.links_into(self.cfg.site, sec["dir"]) if sec["dir"] else []
            return (f"[b]{d['id']}  {_esc(sec['label'])}[/b]  {_esc(sec['label_th'])}\n{sec['url']} · {st}\n\n"
                    f"source: {_esc(src)}\nswitch: {sw}\nlanguages: {' '.join(sec['langs']) or '—'}"
                    + (f"\nlinked from: {', '.join(links)}" if links else "")
                    + ("\n\n[dim]e open · v show/hide on the site[/dim]" if sec["dir"] else "\n\n[dim]e open[/dim]")
                    + ("\n[dim]generated: edit in mycv, then web cv web[/dim]" if sec["generated"] else ""))
        if kind == "chat":
            meta = ids._meta(d["path"])
            return (f"[b]{_esc(str(meta.get('title', '')))}[/b]\n{meta.get('id', '')} · {d.get('source', '')} · "
                    f"captured {str(meta.get('captured', ''))[:10]}\n\n"
                    + (f"polished → {_esc(str(meta['polished_to']))}" if meta.get("polished_to") else "raw chat (private inbox)")
                    + f"\n\n[dim]e read it · web polish {meta.get('id', '')} -T <topic> (uses Claude)[/dim]")
        if kind == "topic":
            o = ol.Outline(d["path"])
            w = sum(i.written for i in o.items)
            return f"[b]{_esc(str(o.meta.get('title')))}[/b]\n\n{_esc(o.overview)}\n\n{w} written · {len(o.items) - w} ideas\n\n[dim]a capture · s new section · e edit outline[/dim]"
        if kind == "section":
            return f"[b]{_esc(d['section'])}[/b]\n\n[dim]o new idea · r rename section · p put marked item here[/dim]"
        if kind in ("item", "note") and d.get("key") and d["key"] in g.nodes:
            n = g.nodes[d["key"]]
            ins = [g.nodes[a].title for a, b in g.links if b == n.id]
            outs = [g.nodes[b].title for a, b in g.links if a == n.id]
            return (f"[b]{_esc(n.title)}[/b]\n{n.status} · {', '.join(n.langs)} · {n.id}\n\n{_esc(n.summary)}\n\n"
                    f"tags: {', '.join(n.tags) or '—'}\nlinks out: {_esc(', '.join(outs)) or '—'}\nlinked from: {_esc(', '.join(ins)) or '—'}"
                    "\n\n[dim]e edit · r rename title · dd move[/dim]")
        if kind == "item":
            if d.get("slug"):
                return f"[red]✗ [[{d['slug']}]][/red]\n\nNo note with this slug. Fix the outline (e) or write it."
            return f"[b]○ {_esc(_plain(d['text']))}[/b]\n\nAn idea, not written yet.\n\n[dim]x expand to a draft · X with a Claude draft · r rename · dd move[/dim]"
        return ""

    # ------------------------------------------------------------ helpers
    def _outline(self, d: dict) -> ol.Outline | None:
        return ol.Outline(d["path"]) if d.get("path") else None

    def _item(self, o: ol.Outline, d: dict) -> ol.Item | None:
        return next((i for i in o.items if i.line == d.get("line")), None)

    def _save(self, o: ol.Outline, before: str) -> bool:
        try:
            o.save()
        except ol.OutlineError as e:
            self.notify(str(e), severity="error")
            return False
        self.undo.append((o.path, before))
        return True

    def _ask(self, question: str, callback, value: str = "") -> None:
        self.push_screen(Ask(question, value), callback)

    def _editor(self, path: Path, code: bool = False) -> None:
        cmd = (["code"] if code else shlex.split(self.cfg.editor)) + [str(path)]
        with self.suspend():
            subprocess.run(cmd)
        self.reload()

    # ------------------------------------------------------------ motion
    def action_down(self) -> None:
        self.tw.action_cursor_down()

    def action_up(self) -> None:
        self.tw.action_cursor_up()

    def action_collapse(self) -> None:
        n = self.tw.cursor_node
        if n and n.is_expanded and n.children:
            n.collapse()
        elif n and n.parent and n.parent is not self.tw.root:
            self.tw.move_cursor(n.parent)

    def action_expand_node(self) -> None:
        n = self.tw.cursor_node
        if n and n.children:
            n.expand()

    def action_top(self) -> None:
        self.tw.action_scroll_home()
        self.tw.cursor_line = 0

    def action_bottom(self) -> None:
        self.tw.cursor_line = self.tw.last_line

    # ------------------------------------------------------------ outline edits
    def _new(self, above: bool) -> None:
        d = self.cur
        if d.get("kind") not in ("topic", "section", "item"):
            self.notify("go to a topic, section or item first")
            return

        def done(text: str | None) -> None:
            if not text:
                return
            o = self._outline(d)
            before = o.text()
            if d["kind"] == "item":
                it = self._item(o, d)
                if above:
                    o.lines.insert(it.line, "  " * it.depth + "- " + text)
                    o._parse()
                else:
                    o.paste(["- " + text], it.section, after=it, depth=it.depth)
            else:
                o.add(text, d.get("section") or ol.UNSORTED)
            if self._save(o, before):
                self.reload(("item", d["topic"], d.get("section") or ol.UNSORTED, text))
        self._ask("New idea (plain text; [[slug]] for an existing note)", done)

    def action_new_below(self) -> None:
        self._new(False)

    def action_new_above(self) -> None:
        self._new(True)

    def action_capture(self) -> None:
        d = self.cur
        if not d.get("topic"):
            self.notify("go to a topic first")
            return

        def done(text: str | None) -> None:
            if text:
                o = ol.Outline(ol.outline_file(self.cfg.content, d["topic"], self.cfg.lang))
                before = o.text()
                o.add(text, ol.UNSORTED)
                if self._save(o, before):
                    self.notify(f"captured into {d['topic']} / Unsorted")
                    self.reload()
        self._ask(f"Capture into {d['topic']} / Unsorted", done)

    def action_new_section(self) -> None:
        d = self.cur
        if not d.get("topic"):
            return

        def done(title: str | None) -> None:
            if title:
                o = ol.Outline(ol.outline_file(self.cfg.content, d["topic"], self.cfg.lang))
                before = o.text()
                o.ensure_section(title)
                if self._save(o, before):
                    self.reload(("section", d["topic"], title, None))
        self._ask("New section title", done)

    def action_new_topic(self) -> None:
        def got_slug(slug: str | None) -> None:
            if not slug:
                return
            if not content.SLUG_RE.match(slug):
                self.notify("topic folder must be ASCII kebab-case", severity="error")
                return

            def got_title(title: str | None) -> None:
                try:
                    ol.new_topic(self.cfg.content, slug, title or slug.replace("-", " ").capitalize(), self.cfg.lang)
                except ol.OutlineError as e:
                    self.notify(str(e), severity="error")
                    return
                self.reload(("topic", slug, None, None))
            self._ask("Topic title", got_title, slug.replace("-", " ").capitalize())
        self._ask("New topic folder (ASCII, e.g. cosmology)", got_slug)

    def action_rename(self) -> None:
        d = self.cur
        kind = d.get("kind")
        if kind == "section":
            def done(title):
                if title:
                    o = self._outline(d)
                    before = o.text()
                    sec = o.section(d["section"])
                    o.lines[sec.line] = f"## {title}"
                    o._parse()
                    if self._save(o, before):
                        self.reload(("section", d["topic"], title, None))
            self._ask("Section title", done, d["section"])
        elif kind == "item" and not d.get("slug"):
            def done(text):
                if text:
                    o = self._outline(d)
                    before = o.text()
                    o.set_text(self._item(o, d), text)
                    if self._save(o, before):
                        self.reload(("item", d["topic"], d["section"], text))
            self._ask("Idea text", done, d["text"])
        elif d.get("key"):
            pg = self._page(d["key"])
            if not pg:
                return
            def done(title):
                if title:
                    meta, body = fm.read(pg.path)
                    meta["title"] = title
                    fm.write(pg.path, meta, body)
                    self.reload()
            self._ask("Note title (the URL stays; use `web rename` to change it)", done, pg.title)

    def _page(self, key: str):
        pages = [p for p in content.pages(self.cfg.content, sections=tuple(d.name for d in self.cfg.content.iterdir() if d.is_dir()))
                 if p.key_path == key]
        return sorted(pages, key=lambda p: p.lang != self.cfg.lang)[0] if pages else None

    # ------------------------------------------------------------ move (dd / p / P)
    def action_d(self) -> None:
        now = time.monotonic()
        if now - self.last_d < 0.7:
            d = self.cur
            if d.get("kind") == "item":
                self.marked = dict(d)
                self.notify(f"marked: {_plain(d['text'])}  — move the cursor, then p (below) / P (above); Esc cancels")
                self.reload()
            self.last_d = 0.0
        else:
            self.last_d = now

    def action_cancel_mark(self) -> None:
        if self.marked:
            self.marked = None
            self.reload()

    def _put(self, above: bool) -> None:
        m, d = self.marked, self.cur
        if not m:
            self.notify("nothing marked (dd on an item first)")
            return
        if d.get("kind") not in ("topic", "section", "item"):
            self.notify("put it on a topic, section or item")
            return
        if d.get("kind") == "item" and d["path"] == m["path"] and d["line"] == m["line"]:
            return
        src = ol.Outline(m["path"])
        before_src = src.text()
        it = self._item(src, m)
        if it is None:
            self.notify("the marked item changed; mark it again", severity="error")
            self.marked = None
            return
        block = src.cut(it)
        same = Path(d["path"]) == Path(m["path"])
        dst = src if same else ol.Outline(d["path"])
        before_dst = dst.text()
        target_section = d.get("section") or ol.UNSORTED
        if d["kind"] == "item":
            # find the target item again (line numbers shift after the cut in the same file)
            tgt = next((i for i in dst.items if i.text == d["text"] and i.section == d["section"]), None)
            if tgt and above:
                dst.lines[tgt.line:tgt.line] = ["  " * tgt.depth + l for l in block]
                dst._parse()
            elif tgt:
                dst.paste(block, target_section, after=tgt, depth=tgt.depth)
            else:
                dst.paste(block, target_section)
        else:
            dst.paste(block, target_section)
        moved_note = (not same) and m.get("slug") and (self.cfg.content / "notes" / m["topic"] / m["slug"]).is_dir()
        if same:
            ok = self._save(dst, before_src)
        else:
            ok = self._save(src, before_src) and self._save(dst, before_dst)
        if ok and moved_note:
            try:
                rep = move.move_note(self.cfg.content, self.cfg.content / "notes" / m["topic"] / m["slug"],
                                     d["topic"], m["slug"], self.cfg.lang)
                self.notify(f"note folder moved to {d['topic']} (old URL redirects; {len(rep.rewritten)} file(s) relinked)")
            except (move.MoveError, ol.OutlineError) as e:
                self.notify(f"outline moved, but the note folder was not: {e}", severity="warning")
        self.marked = None
        self.reload(("item", d["topic"], target_section, m["text"]))

    def action_put_below(self) -> None:
        self._put(False)

    def action_put_above(self) -> None:
        self._put(True)

    # ------------------------------------------------------------ edit, expand, map, search, undo
    def _edit_target(self) -> Path | None:
        d = self.cur
        if d.get("kind") == "site":
            if d.get("generated"):
                return self.cfg.mycv / "cv.yaml"
            return d.get("path") or self.cfg.site / "hugo.toml"
        if d.get("key"):
            pg = self._page(d["key"])
            return pg.path if pg else None
        if d.get("path"):
            return Path(d["path"])
        return None

    def action_edit(self) -> None:
        p = self._edit_target()
        if p:
            self._editor(p)

    def action_edit_code(self) -> None:
        p = self._edit_target()
        if p:
            self._editor(p, code=True)

    def _expand(self, use_ai: bool) -> None:
        d = self.cur
        if d.get("kind") != "item" or d.get("slug"):
            self.notify("x works on an idea (○)")
            return
        title = _plain(d["text"])

        def make(slug: str | None) -> None:
            if not slug:
                return
            if not content.SLUG_RE.match(slug) or content.slug_index(self.cfg.content).get(slug):
                self.notify(f"slug {slug!r} is not valid or already used", severity="error")
                return
            argv = ["--no-edit", "-T", d["topic"], "--slug", slug]
            if use_ai:
                argv += ["--ai", "-y"]
            from typer.testing import CliRunner
            from .cli import app as cli_app
            r = CliRunner().invoke(cli_app, ["expand", d["text"], *argv])     # no editor, no questions: runs in place
            if r.exit_code != 0:
                self.notify(r.output.strip().splitlines()[-1] if r.output.strip() else "expand failed", severity="error")
            else:
                self.notify(f"draft created: {d['topic']}/{slug}")
            self.reload(("item", d["topic"], d["section"], f"[[{slug}]]"))

        default = content.slugify(title)
        if use_ai:
            from . import ai
            words, tokens = ai.estimate(title + " " + (ol.Outline(d["path"]).overview or ""))
            self.notify(f"Claude will write a first draft (prompt ~{tokens + 600:,} tokens + the answer)")
        self._ask(f"{'(Claude) ' if use_ai else ''}URL name (slug) for “{title}”", make, default)

    def action_expand_idea(self) -> None:
        self._expand(False)

    def action_expand_ai(self) -> None:
        self._expand(True)

    def action_map(self) -> None:
        from .cli import _map_open
        import webbrowser
        path = _map_open(self.cfg, self.graph)
        webbrowser.open(path.as_uri())
        self.notify(f"map opened in the browser ({path})")

    def action_search(self) -> None:
        def done(q):
            self.query_text = (q or "").lower()
            self.action_next_match()
        self._ask("Search titles", done, self.query_text)

    def action_next_match(self) -> None:
        if not self.query_text:
            return
        nodes = self._all_nodes()
        cur = self.tw.cursor_node
        start = nodes.index(cur) + 1 if cur in nodes else 0
        for n in nodes[start:] + nodes[:start]:
            if self.query_text in str(n.label).lower():
                p = n.parent
                while p is not None:
                    p.expand()
                    p = p.parent
                self.call_after_refresh(self.tw.move_cursor, n)
                return
        self.notify("no match")

    def action_toggle_site(self) -> None:
        from . import sitetree, siteswitch
        d = self.cur
        if d.get("kind") != "site" or not d.get("dir"):
            self.notify("v works on a site section (not Home)")
            return
        sec = next((x for x in sitetree.sections(self.cfg) if x["dir"] == d["dir"]), None)
        on = sec is not None and sec["status"] == "hidden"

        def done(ans):
            if (ans or "").lower() not in ("y", "yes"):
                return
            try:
                siteswitch.set_switch(self.cfg.site, d["dir"], on)
            except siteswitch.SwitchError as e:
                self.notify(str(e), severity="error")
                return
            self.notify(f"{'shown' if on else 'hidden'}: {d['url']} (hugo.toml) · live after web publish")
            self.reload()
        self._ask(f"{'Show' if on else 'Hide'} {d['url']} on the site (edits hugo.toml)? y/n", done)

    def action_goto_id(self) -> None:
        def done(q):
            q = (q or "").strip()
            if not q:
                return
            for n in self._all_nodes():
                if str(n.label).split()[:1] == [q]:
                    p = n.parent
                    while p is not None:
                        p.expand()
                        p = p.parent
                    self.call_after_refresh(self.tw.move_cursor, n)
                    return
            self.notify(f"no {q} in the tree (web list shows all IDs)")
        self._ask("Go to ID (12, t3, p5)", done)

    def action_undo(self) -> None:
        if not self.undo:
            self.notify("nothing to undo")
            return
        path, text = self.undo.pop()
        path.write_text(text, encoding="utf-8")
        self.notify(f"undone: {path.name} restored")
        self.reload()

    def action_help(self) -> None:
        self.push_screen(Help())


def _esc(s: str) -> str:
    return s.replace("[", r"\[")


def _plain(text: str) -> str:
    import re
    t = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", text)
    t = re.sub(r"\[\[([^\]]+)\]\]", r"\1", t)
    return re.sub(r"[*_`]", "", t).strip()


def run() -> None:
    WebApp().run()
