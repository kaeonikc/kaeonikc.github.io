"""`web` command line.

write    : new, edit, serve, list
capture  : grab, polish, translate
refs     : cite, attach
release  : check, publish
setup    : doctor
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from . import ai, check as checks, clip, complete, config, content, convert, fm, git, graph, ids, katexcheck, move, obsidian, outline as ol, share

app = typer.Typer(add_completion=True, no_args_is_help=False, rich_markup_mode="rich",
                  help="web: your website from the terminal.  [bold]web help[/] = the manual by task.  "
                       "[bold]web[/] alone opens the workspace (vim keys) · [bold]web 12[/] opens anything by ID · "
                       "[bold]web list[/] what to do · [bold]web site[/] the whole site · [bold]web map[/] graph · "
                       "[bold]web push[/] puts your changes live.  "
                       "Commands marked (uses Claude) spend tokens and ask first; everything else runs locally.")


@app.callback(invoke_without_command=True)
def _main(ctx: typer.Context):
    """Without a command: open the workspace (TUI)."""
    if ctx.invoked_subcommand is None and not ctx.resilient_parsing:
        cfg()
        from .tui import run
        run()


@app.command(short_help="Open the workspace (same as `web` alone)")
def tui():
    """Notion-like tree of topics, sections and notes with vim keys (? for help)."""
    cfg()
    from .tui import run
    run()
con = Console()
err = Console(stderr=True)
LANG_NAME = {"en": "English", "th": "Thai"}


def cfg() -> config.Config:
    c = config.load()
    if not (c.site / "hugo.toml").exists():
        fail(f"no Hugo site at {c.site} (set `site` in {config.config_path()} or $WEB_SITE)")
    return c


def fail(msg: str, code: int = 1):
    err.print(f"[red]{escape(str(msg))}[/red]")
    raise typer.Exit(code)


def rel(c: config.Config, p: Path) -> str:
    try:
        return str(p.relative_to(c.site))
    except ValueError:
        return str(p)


def _choose(refs: list, what: str):
    """One of several matches: fzf if present (on the terminal), else a numbered prompt on stderr."""
    if len(refs) == 1:
        return refs[0]
    rows = [f"{r.id or '—'}\t{r.kind}\t{r.title}\t{r.key}" for r in refs]
    if shutil.which("fzf") and os.path.exists("/dev/tty"):
        try:
            with open("/dev/tty") as tty:
                r = subprocess.run(["fzf", "--delimiter", "\t", "--with-nth", "1,2,3", "--prompt", f"{what}> ",
                                    "--height", "40%", "--reverse"], input="\n".join(rows), stdout=subprocess.PIPE,
                                   stderr=tty, text=True)
        except OSError:
            r = None
        if r is not None:
            if r.returncode != 0 or not r.stdout.strip():
                raise typer.Exit(1)
            return refs[rows.index(r.stdout.rstrip("\n"))]
    if not sys.stdin.isatty():
        fail(f"{len(refs)} matches: " + ", ".join(f"{r.id or r.key} ({r.title[:30]})" for r in refs[:8]) + " — use the ID")
    for i, r in enumerate(refs[:30], 1):
        err.print(f"{i:>3}  {r.id or '—':>4}  {r.kind:<5}  {escape(r.title[:60])}  [dim]{escape(r.key)}[/]")
    n = typer.prompt("number", type=int, err=True)
    if not 1 <= n <= min(30, len(refs)):
        fail("no such number")
    return refs[n - 1]


def _ref(c: config.Config, ref: str, kinds=ids.KINDS, what: str = "open"):
    """An ID (12, t3, i4, p5, v6), slug, path, topic, inbox name or part of a title → one ids.Ref."""
    hits = ids.resolve(c, ref, kinds)
    if not hits:
        fail(f"nothing matches {ref!r} (web list shows the IDs)")
    return _choose(hits, what)


def _topic(c: config.Config, ref: Optional[str]) -> Optional[str]:
    """A topic folder name from a t-ID or a name (unknown names pass through unchanged)."""
    if not ref:
        return ref
    p = ids.parse(ref)
    if p and p[0] == "topic":
        return _ref(c, ref, ("topic",)).key
    return ref.strip("/")


def ask(question: str, default: str = "") -> str:
    return typer.prompt(question, default=default, show_default=bool(default))


def _ensure_topic(c: config.Config, topic: str, lang: str) -> None:
    tdir = c.content / "notes" / topic
    if any(tdir.glob("_index.*.md")):
        return
    title = ask(f"New topic '{topic}': its title in {LANG_NAME.get(lang, lang)}", topic.replace("-", " ").title())
    fm.write(tdir / f"_index.{lang}.md", fm.new_map(title=title, id=ids.new_id("topic", c)), "")
    con.print(f"[green]topic[/]  {rel(c, tdir / f'_index.{lang}.md')}")


def _resolve_page(c: config.Config, ref: str) -> Path:
    """A path to an .md file or bundle folder, a page ID (12), or a slug like 'friedmann' / 'cosmology/friedmann'."""
    pid = ids.parse(ref)
    if pid and pid[0] in ("page", "idea"):
        r = _ref(c, ref, ("page", "idea"))
        if r.kind == "page":
            files = sorted(r.folder.glob("index.*.md"))
            return _pick(c, files) if len(files) > 1 else r.path.resolve()
    p = Path(ref).expanduser()
    for cand in (p, c.site / p, c.content / p):
        if cand.is_file():
            return cand.resolve()
        if cand.is_dir():
            files = sorted(cand.glob("index.*.md"))
            if files:
                return _pick(c, files)
    hits = content.slug_index(c.content).get(ref.strip("/"), [])
    files = sorted({pg.path for pg in hits})
    if not files:
        fail(f"no page matches {ref!r}")
    return _pick(c, files)


def _pick(c: config.Config, files: list[Path]) -> Path:
    if len(files) == 1:
        return files[0]
    for i, f in enumerate(files, 1):
        con.print(f"  {i}. {rel(c, f)}")
    n = typer.prompt("Which one", type=int, default=1)
    if not 1 <= n <= len(files):
        fail("no such number")
    return files[n - 1]


CODE_OPT = typer.Option(False, "--code", help="open in VS Code instead of the default editor (vim)")
YES_OPT = typer.Option(False, "--yes", "-y", help="do not ask before using Claude tokens")


def _open_editor(c: config.Config, path: Path, code: bool = False) -> None:
    import shlex
    cmd = (["code"] if code else shlex.split(c.editor)) + [str(path)]
    if not shutil.which(cmd[0]):
        con.print(f"(editor {cmd[0]!r} not found; open {path} yourself)")
        return
    subprocess.run(cmd)


def _print_issues(c: config.Config, issues) -> tuple[int, int]:
    e = sum(i.level == "error" for i in issues)
    w = len(issues) - e
    for i in issues:
        tag = "[red]error[/]" if i.level == "error" else "[yellow]warn [/]"
        con.print(f"{tag}  {rel(c, i.path)}: {escape(i.msg)}")
    return e, w


# ------------------------------------------------------------------ write

@app.command(short_help="New draft note or blog post")
def new(where: str = typer.Argument(..., help="notes: <topic>/<slug>   blog: blog/<slug>", autocompletion=complete.new_where),
        lang: Optional[str] = typer.Option(None, "--lang", "-l", help="en | th (default from config)", autocompletion=complete.langs),
        title: Optional[str] = typer.Option(None, "--title", "-t", help="title (default: made from the chat or slug)"),
        edit_: bool = typer.Option(True, "--edit/--no-edit", help="open it in your editor"),
        code: bool = CODE_OPT):
    """Create a new draft note (or blog post) with the right front matter."""
    c = cfg()
    lang = lang or c.lang
    parts = [p for p in where.strip("/").split("/") if p]
    if parts and parts[0] == "notes":
        parts = parts[1:]
    if parts and parts[0] == "blog":
        if len(parts) != 2:
            fail("blog posts: web new blog/<slug>")
        slug = parts[1]
        bundle = c.content / "blog" / str(datetime.now().year) / slug
        meta = fm.new_map(title=title or slug.replace("-", " ").capitalize(), id=ids.new_id("page", c), date=content.now_iso(),
                          tags=[], summary="", draft=True)
    else:
        if len(parts) != 2:
            fail("notes: web new <topic>/<slug>   e.g. web new cosmology/friedmann-equations")
        topic, slug = parts
        if not content.SLUG_RE.match(topic):
            fail(f"topic {topic!r} must be ASCII kebab-case")
        _ensure_topic(c, topic, lang)
        bundle = c.content / "notes" / topic / slug
        meta = fm.new_map(title=title or slug.replace("-", " ").capitalize(), id=ids.new_id("page", c), date=content.now_iso(),
                          topic=topic, tags=[], summary="", math=True, draft=True, source="own",
                          ai_assisted=False)
    if not content.SLUG_RE.match(slug):
        fail(f"slug {slug!r} must be ASCII kebab-case: it becomes the URL")
    path = bundle / f"index.{lang}.md"
    if path.exists():
        fail(f"{rel(c, path)} already exists (web edit {slug})")
    fm.write(path, meta, "\n")
    con.print(f"[green]new[/]  {meta['id']}  {rel(c, path)}  (draft)")
    if edit_:
        _open_editor(c, path, code)


@app.command(short_help="Find a page and open it in the editor")
def edit(query: Optional[str] = typer.Argument(None, help="ID, slug, path or part of a title", autocompletion=complete.pages),
         code: bool = CODE_OPT,
         lang: Optional[str] = typer.Option(None, "--lang", "-l", help="language version (en | th); default from config",
                                            autocompletion=complete.langs)):
    """Open a page in your editor: `web edit basic-python` opens your main language, `-l th` the Thai one.
    Several matches: pick one (fzf if installed). Same as `web <ID or name>`, but only pages and topics."""
    c = cfg()
    if query:
        hits = ids.resolve(c, query, ("page", "topic"))
        if hits:
            _open_ref(c, _choose(hits, "edit"), code, lang)
            return
    pages = content.pages(c.content, include_sections=True)
    if query:
        q = query.lower()
        pages = [p for p in pages if q in p.title.lower() or q in str(p.rel).lower()]
    if not pages:
        fail(f"nothing matches {query!r}" if query else "no pages yet (web new <topic>/<slug>)")
    if len(pages) > 1 and shutil.which("fzf"):
        lines = "\n".join(f"{p.rel}\t{p.title}{'  [draft]' if p.draft else ''}" for p in pages)
        r = subprocess.run(["fzf", "--delimiter", "\t", "--with-nth", "2,1", "--prompt", "edit> ", "--height", "40%",
                            "--reverse"], input=lines, stdout=subprocess.PIPE, text=True)   # fzf draws on the terminal
        if r.returncode != 0 or not r.stdout.strip():
            raise typer.Exit(0)
        path = c.content / r.stdout.split("\t")[0]
    else:
        path = _pick(c, [p.path for p in pages])
    _open_editor(c, path, code)


@app.command(short_help="Preview the site with drafts")
def serve(port: int = typer.Option(1313, "--port", "-p", help="local port"),
          open_: bool = typer.Option(True, "--open/--no-open", help="open the browser")):
    """Preview the site with drafts (hugo server -D); Ctrl+C to stop."""
    c = cfg()
    if not shutil.which("hugo"):
        fail("hugo not found: brew install hugo")
    proc = subprocess.Popen(["hugo", "server", "-D", "--navigateToChanged", "-p", str(port)], cwd=c.site)
    if open_:
        time.sleep(2)
        webbrowser.open(f"http://localhost:{port}/")
    try:
        proc.wait()
    except KeyboardInterrupt:
        proc.terminate()


def _ago(ts: float) -> str:
    d = (time.time() - ts) / 86400
    if d < 1:
        return "today"
    if d < 2:
        return "yesterday"
    if d < 14:
        return f"{int(d)}d ago"
    if d < 60:
        return f"{int(d // 7)}w ago"
    if d < 730:
        return f"{int(d // 30)}mo ago"
    return f"{int(d // 365)}y ago"


def _langs(langs) -> str:
    return " ".join(f"[bold]{l}[/]" if i == 0 else l for i, l in enumerate(langs))


@app.command("list", short_help="Everything with its ID: topics, notes, ideas, inbox")
def list_(only: Optional[str] = typer.Argument(None, help="only this topic (t-ID or name)", autocompletion=complete.topics),
          drafts_: bool = typer.Option(False, "--drafts", "-d", help="only pages still in draft (and the inbox)"),
          ideas_: bool = typer.Option(False, "--ideas", help="only unwritten outline ideas"),
          inbox_: bool = typer.Option(False, "--inbox", help="only inbox chats"),
          vault_: bool = typer.Option(False, "--vault", "-V", help="Obsidian vault notes (v-IDs) for web import"),
          plain: bool = typer.Option(False, "--plain", help="tab-separated id, kind, title, path (for scripts)"),
          all_: bool = typer.Option(False, "--all", "-a", hidden=True, help="(everything is listed by default)")):
    """Everything web knows, in the same order as the workspace (`web`): topics with their outline sections,
    notes and ideas, notes not in an outline yet, writing/teaching/projects, and the private inbox.
    Each has a short ID: `web 12` opens page 12, `web t3` a topic outline, `web i4` a chat, `web p5` an idea."""
    from rich import box
    from rich.rule import Rule
    from . import sitetree
    c = cfg()
    topic = _topic(c, only)
    refs = ids.assign_all(c, vault=vault_)
    if plain:
        for r in refs:
            print(f"{r.id}\t{r.kind}\t{r.title}\t{r.path}")
        return
    WIDTH = min(con.width, 110)          # every table the same width; the title column takes the slack

    def table(title: str, *cols) -> Table:
        t = Table(title=title, title_justify="left", title_style="bold", box=box.ROUNDED, header_style="bold dim",
                  border_style="grey50", width=WIDTH, pad_edge=True)
        for name, kw in cols:
            t.add_column(name, **kw)
        return t

    ID = ("ID", dict(justify="right", style="bold cyan", no_wrap=True, min_width=3))
    TITLE = dict(overflow="fold", ratio=1, min_width=16)
    NOWRAP = dict(no_wrap=True)
    WHEN = dict(style="dim", no_wrap=True, justify="right")
    if vault_:
        imported = ids.Registry().data.get("imported", {})
        vs = [r for r in refs if r.kind == "vault"]
        t = table(f"Obsidian vault · {len(vs)} note(s) · only read", ID, ("", NOWRAP), ("note", TITLE),
                  ("updated", WHEN), ("status", NOWRAP))
        for r in vs:
            done = f"[green]✔ imported → {imported[r.id]}[/]" if r.id in imported else f"[dim]web import {r.id} -T …[/]"
            t.add_row(r.id, "[green]★[/]" if r.status.startswith("★") else "", escape(r.key),
                      _ago(r.path.stat().st_mtime), done)
        con.print(t if vs else "[dim]no vault notes found (web doctor shows the vault path)[/]")
        return

    tree = sitetree.build(c, refs)
    pages = [n for root in tree for n in sitetree.walk(root) if n.kind in ("item", "page") and n.status != "idea"
             and n.status != "missing"]
    ideas = [n for root in tree for n in sitetree.walk(root) if n.status == "idea"]
    chats = [n for root in tree if root.kind == "group" and root.data.get("inbox") for n in root.children]
    topics = [n for n in tree if n.kind == "topic"]
    n_live = sum(n.status == "live" for n in pages)
    n_ready = sum(n.status == "ready" for n in pages)
    n_raw = sum(n.status == "raw" for n in chats)
    site_title = "website"
    try:
        m = re.search(r'^\s*title\s*=\s*"([^"]+)"', (c.site / "hugo.toml").read_text(), flags=re.M)
        site_title = m.group(1) if m else site_title
    except OSError:
        pass
    con.print(Rule(f"[bold]{escape(site_title)}[/]", style="grey50", align="left"))
    con.print(f"  [bold]{len(topics)}[/] topic{'s' if len(topics) != 1 else ''} · [bold]{len(pages)}[/] pages "
              f"([green]{n_live} live[/], [yellow]{len(pages) - n_live} draft[/]"
              + (f", [green]{n_ready} ready[/]" if n_ready else "") + ")"
              f" · [bold]{len(ideas)}[/] idea{'s' if len(ideas) != 1 else ''} · [bold]{len(chats)}[/] chat{'s' if len(chats) != 1 else ''}"
              + (f" ([yellow]{n_raw} raw[/])" if n_raw else "")
              + f"   [dim]whole site: web site[/]\n")

    def wanted(nd) -> bool:
        if inbox_:
            return False
        if ideas_:
            return nd.status == "idea"
        if drafts_:
            return nd.status not in ("live", "idea")
        return True

    printed = False
    if not inbox_ and topics:
        t = table("Notes", ID, ("title", TITLE), ("lang", NOWRAP), ("status", NOWRAP), ("updated", WHEN))
        for tn in topics:
            if topic and tn.data["topic"] != topic:
                continue
            body = []
            for sec in tn.children:
                rows = [(nd) for nd in sitetree.walk(sec) if wanted(nd)]
                if not rows:
                    continue
                if sec.data.get("loose"):
                    body.append(("", f"[magenta]▸ {sitetree.LOOSE}[/]", "", f"[dim]web outline sync {tn.id}[/]", ""))
                else:
                    body.append(("", f"[cyan]▸ {escape(sec.title)}[/]", "", "", ""))
                tops = [nd for nd in rows if nd.depth == 0]
                for nd in rows:
                    if nd.depth == 0:
                        branch = "└─" if nd is tops[-1] else "├─"
                    else:
                        branch = "   " * nd.depth + "·"
                    title = escape(_plain(nd.title))
                    if nd.status == "idea":
                        title = f"[italic]{title}[/]"
                    body.append((nd.id, f"  [grey50]{branch}[/] {title}", _langs(nd.langs),
                                 sitetree.status_words(nd), _ago(nd.mtime) if nd.mtime else ""))
            if not body and (drafts_ or ideas_):
                continue
            if t.row_count:
                t.add_section()
            n_notes = [n for n in sitetree.walk(tn) if n.kind in ("item", "page") and n.status not in ("idea", "missing")]
            live = sum(n.status == "live" for n in n_notes)
            n_id = sum(n.status == "idea" for n in sitetree.walk(tn))
            summary = " · ".join(x for x in (f"{live} live" if live else "",
                                             f"{len(n_notes) - live} draft" if len(n_notes) > live else "",
                                             f"{n_id} idea{'s' if n_id != 1 else ''}" if n_id else "") if x)
            t.add_row(tn.id, f"[bold]{escape(tn.title)}[/] [dim]{tn.data['topic']}/[/]", _langs(tn.langs),
                      f"[dim]{summary or 'empty'}[/]", _ago(tn.mtime))
            for row in body:
                t.add_row(*row)
            if not body:
                t.add_row("", f"  [dim]└─ nothing here yet: web add \"idea\" -T {tn.id}[/]", "", "", "")
        if t.row_count:
            con.print(t)
            printed = True

    groups = [g for g in tree if g.kind == "group" and not g.data.get("inbox")]
    if groups and not topic and not inbox_ and not ideas_:
        sid = {r.key: r.id for r in refs if r.kind == "section"}
        t = table("Writing · Teaching · Projects", ID, ("title", TITLE), ("section", dict(style="dim", no_wrap=True)),
                  ("lang", NOWRAP), ("status", NOWRAP), ("updated", WHEN))
        for g in groups:
            for nd in g.children:
                if wanted(nd):
                    t.add_row(nd.id, escape(nd.title), f"{sid.get(g.data['section'], '')} {g.title}".strip(), _langs(nd.langs),
                              sitetree.status_words(nd), _ago(nd.mtime))
        if t.row_count:
            con.print(t)
            printed = True

    if chats and not topic and not ideas_:
        t = table("Inbox · private, never published", ID, ("chat", TITLE), ("source", dict(style="dim", no_wrap=True)),
                  ("status", NOWRAP), ("captured", WHEN))
        for nd in chats:
            t.add_row(nd.id, escape(nd.title), nd.data.get("source", ""), sitetree.status_words(nd), _ago(nd.mtime))
        con.print(t)
        printed = True

    if not printed:
        con.print("[dim]nothing to list[/]")
        return
    shown = [t_ for t_ in topics if not topic or t_.data["topic"] == topic]
    tips = []
    draft = next((n for t_ in shown for n in sitetree.walk(t_) if n.status in ("ready", "check", "problem")), None)
    if draft:
        tips.append(f"[cyan]web {draft.id}[/] open")
    if shown:
        tips.append(f"[cyan]web cd {shown[0].id}[/] folder")
    raw = [n for n in chats if n.status == "raw"]
    if raw and not topic:
        tips.append(f"[cyan]web polish {raw[0].id} -T {shown[0].id if shown else '…'}[/] draft")
    idea = next((n for t_ in shown for n in sitetree.walk(t_) if n.status == "idea"), None)
    if idea:
        tips.append(f"[cyan]web expand {idea.id}[/] → draft")
    more = ([topics[0].id] if topics and not topic else []) + ["--drafts", "--ideas", "--inbox", "--vault"]
    if tips:
        con.print("  [dim]try:[/] " + "[dim] · [/]".join(tips))
    con.print("  [dim]also: web list " + " · ".join(more) + "   ·   web = this tree, interactive[/]")


# ------------------------------------------------------------------ structure: topics, outlines, items

topic_app = typer.Typer(no_args_is_help=True, help="Topics: create and list (each topic has an outline in its _index).")
app.add_typer(topic_app, name="topic", short_help="Create and list topics")


def _plain(text: str) -> str:
    """Item text without Markdown decoration, for titles."""
    t = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", text)
    t = re.sub(r"\[\[([^\]]+)\]\]", r"\1", t)
    return re.sub(r"[*_`]", "", t).strip(" ?.:")


def _outline(c: config.Config, topic: str) -> ol.Outline:
    path = ol.outline_file(c.content, topic, c.lang)
    if path is None:
        fail(f"no topic {topic!r} (web topic new {topic})")
    return ol.Outline(path)


def _save(o: ol.Outline) -> None:
    try:
        o.save()
    except ol.OutlineError as e:
        fail(e)


@topic_app.command("new", short_help="New topic with an empty outline (--ai uses Claude)")
def topic_new(slug: str = typer.Argument(..., help="topic folder name (ASCII kebab-case), e.g. cosmology"),
              title: Optional[str] = typer.Option(None, "--title", "-t", help="topic title (default: from the folder name)"),
              lang: Optional[str] = typer.Option(None, "--lang", "-l", autocompletion=complete.langs, help="en | th (default from config)"),
              ai_: bool = typer.Option(False, "--ai", help="let Claude propose a first rough outline (uses tokens)"),
              notes: str = typer.Option("", "--notes", help="for --ai: what you want the topic to cover"),
              yes: bool = YES_OPT, code: bool = CODE_OPT,
              edit_: bool = typer.Option(False, "--edit/--no-edit", help="open the outline afterwards")):
    """Create a topic: folder + _index with an overview stub and an empty outline (## Unsorted)."""
    c = cfg()
    if not content.SLUG_RE.match(slug):
        fail(f"topic {slug!r} must be ASCII kebab-case")
    lang = lang or c.lang
    title = title or slug.replace("-", " ").capitalize()
    try:
        path = ol.new_topic(c.content, slug, title, lang, id_=ids.new_id("topic", c))
    except ol.OutlineError as e:
        fail(e)
    con.print(f"[green]topic[/]  {ol.Outline(path).meta.get('id')}  {rel(c, path)}")
    if ai_:
        prompt = ai.prompt("outline", lang_name=LANG_NAME.get(lang, lang), topic_title=title,
                           notes=f"What it should cover: {notes}" if notes else "")
        if ai.confirm(prompt, f"topic '{title}'", yes):
            try:
                out = ai.run(c.ai, prompt, cwd=c.site)
            except ai.AIError as e:
                fail(f"{e}\nthe topic was created without an outline")
            o = ol.Outline(path)
            sec = None
            for line in out.splitlines():
                m = ol.SECTION_RE.match(line)
                if m:
                    sec = m.group("title").strip()
                    o.ensure_section(sec)
                    continue
                mi = ol.ITEM_RE.match(line)
                if mi and sec:
                    depth = len(mi.group("indent")) // 2
                    o.add(_plain(mi.group("text")), sec, depth)
            _save(o)
            con.print(f"[green]outline[/]  {sum(1 for _ in o.items)} item(s) in {len(o.sections) - 1} section(s): rearrange freely")
    if edit_:
        _open_editor(c, path, code)


@topic_app.command("list", short_help="Topics with note counts")
def topic_list():
    """Topics with counts: written, unwritten, drafts, published."""
    c = cfg()
    t = Table(title="Topics", title_justify="left")
    for col in ("topic", "title", "sections", "written", "unwritten", "drafts", "published"):
        t.add_column(col)
    pages = content.pages(c.content, ("notes",))
    for tp in ol.topics(c.content):
        o = _outline(c, tp)
        mine = [p for p in pages if p.bundle.parent.name == tp]
        t.add_row(tp, str(o.meta.get("title", tp)), str(len([s for s in o.sections if s.title != ol.UNSORTED])),
                  str(sum(it.written for it in o.items)), str(sum(not it.written for it in o.items)),
                  str(len({p.slug for p in mine if p.draft})), str(len({p.slug for p in mine if not p.draft})))
    con.print(t)


@app.command(short_help="Quick capture: add an idea to an outline")
def add(text: str = typer.Argument(..., help="the idea, e.g. \"Cosmological redshift\""),
        topic: Optional[str] = typer.Option(None, "--topic", "-T", autocompletion=complete.topics,
                                            help="topic (default: the general notes page)"),
        section: str = typer.Option(ol.UNSORTED, "--section", "-s", autocompletion=complete.sections, help="outline section (created if missing)")):
    """Quick capture: add an unwritten item to a topic's outline (default section: Unsorted)."""
    c = cfg()
    topic = _topic(c, topic)
    if topic:
        o = _outline(c, topic)
    else:
        path = c.content / "notes" / f"_index.{c.lang}.md"
        if not path.exists():
            fm.write(path, fm.new_map(title="Notes"), "\n")
        o = ol.Outline(path)
    o.add(text, section)
    _save(o)
    pid = next((r.id for r in ids.assign_all(c) if r.kind == "idea" and r.topic == (topic or "")
                and ids._norm(r.title) == ids._norm(text)), "")
    con.print(f"[green]added[/]  {pid + '  ' if pid else ''}{escape(text)}  → {topic or 'notes'} / {section}")


@app.command("outline", short_help="Edit a topic outline, or: outline sync")
def outline_cmd(args: Optional[List[str]] = typer.Argument(None, help="<topic> to edit, or: sync [topic]", autocompletion=complete.outline_targets),
                code: bool = CODE_OPT):
    """Open a topic's outline in the editor, or `web outline sync TOPIC`: add missing notes to Unsorted."""
    c = cfg()
    args = args or []
    if args and args[0] == "sync":
        topics = [_topic(c, a) for a in args[1:]] or ol.topics(c.content)
        for tp in topics:
            try:
                added, dangling = ol.sync(c.content, tp, c.lang)
            except ol.OutlineError as e:
                fail(e)
            for s in added:
                con.print(f"[green]added[/]  {escape('[[' + s + ']]')} → {tp} / {ol.UNSORTED}")
            for s in dangling:
                err.print(f"[yellow]warn[/]  {tp}: {escape('[[' + s + ']]')} in the outline matches no note")
        con.print("outlines in sync")
        return
    if not args:
        fail("give a topic: web outline <topic>   (or: web outline sync)")
    path = ol.outline_file(c.content, _topic(c, args[0]), c.lang)
    if path is None:
        fail(f"no topic {args[0]!r}")
    _open_editor(c, path, code)


def _find_item(c: config.Config, query: str, topic: Optional[str]) -> tuple[str, ol.Outline, ol.Item]:
    if ids.parse(query) and ids.parse(query)[0] == "idea":
        if ids.idea_target(query):
            fail(f"{query} was already expanded into page {ids.idea_target(query)}")
        r = _ref(c, query, ("idea",))
        o = _outline(c, r.topic)
        it = next((i for i in o.items if not i.written and ids._norm(i.text) == ids._norm(r.title)), None)
        if it is None:
            fail(f"{query}: the idea is no longer in the outline")
        return r.topic, o, it
    hits = []
    for tp in ([topic] if topic else ol.topics(c.content)):
        o = _outline(c, tp)
        hits += [(tp, o, it) for it in o.find(query) if not it.written]
    if not hits:
        fail(f"no unwritten outline item matches {query!r} (web map shows them)")
    if len(hits) > 1:
        for i, (tp, _, it) in enumerate(hits, 1):
            con.print(f"  {i}. {escape(it.text)}  [dim]{tp} / {it.section}[/]")
        n = typer.prompt("Which one", type=int, default=1)
        if not 1 <= n <= len(hits):
            fail("no such number")
        return hits[n - 1]
    return hits[0]


@app.command(short_help="Turn an outline idea into a draft (--ai uses Claude)")
def expand(query: str = typer.Argument(..., help="text of an unwritten outline item (or part of it)", autocompletion=complete.ideas),
           topic: Optional[str] = typer.Option(None, "--topic", "-T", autocompletion=complete.topics, help="look only in this topic"),
           slug: Optional[str] = typer.Option(None, "--slug", help="URL name (default: from the item text)"),
           lang: Optional[str] = typer.Option(None, "--lang", "-l", autocompletion=complete.langs, help="en | th (default from config)"),
           ai_: bool = typer.Option(False, "--ai", help="let Claude write a first draft (uses tokens)"),
           yes: bool = YES_OPT, code: bool = CODE_OPT,
           edit_: bool = typer.Option(True, "--edit/--no-edit", help="open the new draft in the editor")):
    """Turn an unwritten outline item into a draft note; the item becomes [[slug]]."""
    c = cfg()
    topic = _topic(c, topic)
    lang = lang or c.lang
    tp, o, item = _find_item(c, query, topic)
    title = _plain(item.text)
    slug = slug or content.slugify(title)
    if not slug:
        slug = ask(f"ASCII slug for '{title}' (its URL)", f"note-{datetime.now():%Y%m%d-%H%M}")
    if not content.SLUG_RE.match(slug):
        fail(f"slug {slug!r} must be ASCII kebab-case")
    if content.slug_index(c.content).get(slug):
        fail(f"a page called {slug!r} already exists: choose another --slug")
    pid = next((r.id for r in ids.scan(c) if r.kind == "idea" and r.topic == tp
                and ids._norm(r.title) == ids._norm(item.text)), "")
    meta = fm.new_map(title=title, id=ids.new_id("page", c), date=content.now_iso(), topic=tp, tags=[], summary="",
                      math=True, draft=True, source="own", ai_assisted=False)
    body = "\n"
    if ai_:
        sec = o.section(item.section)
        siblings = "\n".join(f"  - {x.text}" for x in o.items if x.line != item.line) or "  (none)"
        prompt = ai.prompt("expand", lang_name=LANG_NAME.get(lang, lang), item=title, section=item.section,
                           topic_title=o.meta.get("title", tp), overview=o.overview or "(none)", siblings=siblings)
        if ai.confirm(prompt, f"item '{title}'", yes):
            try:
                doc = ai.extract_document(ai.run(c.ai, prompt, cwd=c.site))
            except ai.AIError as e:
                fail(f"{e}\nnothing was written")
            base = fm.new_map(**{k: v for k, v in meta.items()})
            base["ai_assisted"], base["source"], base["verified"] = True, "ai", None
            meta, body = _compose(c, doc, base)
            meta["title"] = meta.get("title") or title
            body = "\n" + body.lstrip("\n")
    path = c.content / "notes" / tp / slug / f"index.{lang}.md"
    fm.write(path, meta, body)
    o.set_text(item, f"[[{slug}]]")
    _save(o)
    if pid:
        ids.mark_expanded(pid, meta["id"])
    con.print(f"[green]draft[/]  {meta['id']}  {rel(c, path)}   (outline: {tp} / {item.section})")
    if edit_:
        _open_editor(c, path, code)


# ------------------------------------------------------------------ structure: move, rename, arrange

def _report_move(c: config.Config, rep: move.Report) -> None:
    for a, b in rep.moved:
        con.print(f"[green]moved[/]  {a} → {b}")
    for f in rep.aliases:
        con.print(f"[green]alias[/]  {f}  (old URL redirects)")
    for f in rep.rewritten:
        con.print(f"[green]links[/]  {f}")


def _note_bundle(c: config.Config, ref: str) -> Path:
    """The page bundle (all languages) for a page ID, slug or path, without asking for a language."""
    if ids.parse(ref) and ids.parse(ref)[0] == "page":
        return _ref(c, ref, ("page",)).folder
    hits = content.slug_index(c.content).get(ref.strip("/"), [])
    bundles = sorted({p.bundle for p in hits})
    if len(bundles) == 1:
        return bundles[0]
    return _resolve_page(c, ref).parent


@app.command(short_help="Move a note or a topic (keeps links working)")
def mv(src: str = typer.Argument(..., help="note slug/path, or a topic name", autocompletion=complete.pages),
       dest: str = typer.Argument(..., help="note: <topic> or <topic>/<new-slug>;  topic: <new-topic>",
                                  autocompletion=complete.topics),
       yes: bool = typer.Option(False, "--yes", "-y", help="do not ask for confirmation")):
    """Move a note (all languages) to another topic, or rename a topic; adds redirects and fixes links."""
    c = cfg()
    src = _topic(c, src)
    dest = "/".join([_topic(c, dest.strip("/").split("/")[0])] + dest.strip("/").split("/")[1:])
    is_topic = (c.content / "notes" / src).is_dir() and any((c.content / "notes" / src).glob("_index.*.md")) \
        and not content.slug_index(c.content).get(src, [None])[0]
    try:
        if is_topic:
            if not yes and not typer.confirm(f"Rename topic {src} → {dest} (all its notes get new URLs + redirects)?"):
                raise typer.Exit(1)
            rep = move.move_topic(c.content, src, dest.strip("/"))
        else:
            bundle = _note_bundle(c, src)
            parts = dest.strip("/").split("/")
            topic, slug = parts[0], (parts[1] if len(parts) > 1 else bundle.name)
            rep = move.move_note(c.content, bundle, topic, slug, c.lang)
    except (move.MoveError, ol.OutlineError) as e:
        fail(e)
    _report_move(c, rep)


@app.command(short_help="Rename a note or topic (new URL, old one redirects)")
def rename(src: str = typer.Argument(..., help="note slug/path, or a topic name", autocompletion=complete.pages),
           new_slug: str = typer.Argument(..., help="new ASCII kebab-case name"),
           yes: bool = typer.Option(False, "--yes", "-y", help="do not ask for confirmation")):
    """Rename a note's slug (or a topic) in place: redirect from the old URL, links updated."""
    c = cfg()
    src = _topic(c, src)
    if (c.content / "notes" / src).is_dir() and any((c.content / "notes" / src).glob("_index.*.md")) \
            and not content.slug_index(c.content).get(src, [None])[0]:
        mv(src, new_slug, yes)
        return
    bundle = _note_bundle(c, src)
    try:
        rep = move.move_note(c.content, bundle, bundle.parent.name, new_slug, c.lang)
    except (move.MoveError, ol.OutlineError) as e:
        fail(e)
    _report_move(c, rep)


def _arrange_plan_local(c: config.Config, o: ol.Outline, g: graph.Graph, tp: str) -> list[tuple[str, str]]:
    """[(item text, target section)] for Unsorted items. Local: nearest section, then clusters."""
    uns = o.section(ol.UNSORTED)
    items = [it for it in (uns.items if uns else []) if it.depth == 0]
    if not items:
        return []
    def text(it: ol.Item) -> str:
        n = g.nodes.get(f"notes/{tp}/{it.slug}") if it.slug else None
        return f"{n.title} {n.summary} {n.text}" if n else _plain(it.text)
    docs = {f"i{i}": text(it) for i, it in enumerate(items)}
    secs = [s for s in o.sections if s.title != ol.UNSORTED and s.items]
    for s in secs:
        docs["s:" + s.title] = " ".join(text(it) for it in s.items)
    vecs = graph.tfidf(docs)
    plan, rest = [], {}
    for i, it in enumerate(items):
        best = max(((graph.cosine(vecs[f"i{i}"], vecs["s:" + s.title]), s.title) for s in secs), default=(0, ""))
        if best[0] >= 0.3:                       # only confident fits go into an existing section
            plan.append((it.text, best[1]))
        else:
            rest[f"i{i}"] = vecs[f"i{i}"]
    for n, grp in enumerate(graph.cluster(rest), 1):
        if len(grp) < 2:
            continue
        name = graph.group_name([docs[k] for k in grp], f"Group {n}")
        plan += [(items[int(k[1:])].text, name) for k in grp]
    return plan


def _arrange_plan_ai(c, o: ol.Outline, g: graph.Graph, tp: str, yes: bool) -> list[tuple[str, str]]:
    uns = o.section(ol.UNSORTED)
    details = []
    for it in (uns.items if uns else []):
        n = g.nodes.get(f"notes/{tp}/{it.slug}") if it.slug else None
        details.append(f"- {it.text} — {n.title + ': ' + n.summary if n else '(idea, not written yet)'}")
    outline_text = "\n".join(l for l in o.lines if l.startswith("## ") or ol.ITEM_RE.match(l))
    prompt = ai.prompt("arrange", topic_title=o.meta.get("title", tp), outline=outline_text, details="\n".join(details))
    if not ai.confirm(prompt, f"outline of '{tp}' (titles and summaries only)", yes):
        raise typer.Exit(1)
    try:
        out = ai.run(c.ai, prompt, cwd=c.site)
    except ai.AIError as e:
        fail(f"{e}\nnothing changed")
    wanted = {it.text for it in (uns.items if uns else [])}
    plan, sec = [], None
    for line in out.splitlines():
        m = ol.SECTION_RE.match(line)
        if m:
            sec = m.group("title").strip()
            continue
        mi = ol.ITEM_RE.match(line)
        if mi and sec and mi.group("text") in wanted and sec != ol.UNSORTED:
            plan.append((mi.group("text"), sec))
            wanted.discard(mi.group("text"))
    return plan


@app.command(short_help="Group Unsorted items into sections (--ai uses Claude)")
def arrange(topic: str = typer.Argument(..., help="topic to arrange", autocompletion=complete.topics),
            ai_: bool = typer.Option(False, "--ai", help="ask Claude instead of the local grouping (uses tokens)"),
            yes: bool = typer.Option(False, "--yes", "-y", help="apply without asking (and skip the token question)")):
    """Propose where Unsorted items belong (local text similarity); shows a diff, writes only after y."""
    import difflib
    c = cfg()
    topic = _topic(c, topic)
    o = _outline(c, topic)
    before = o.text()
    g = graph.build(c.content, c.lang)
    plan = _arrange_plan_ai(c, o, g, topic, yes) if ai_ else _arrange_plan_local(c, o, g, topic)
    if not plan:
        con.print("nothing to arrange (Unsorted is empty, or no confident grouping found)")
        return
    for text, sec in plan:
        hit = next((it for it in o.section(ol.UNSORTED).items if it.text == text), None)
        if hit:
            block = o.cut(hit)
            o.paste(block, sec)
    diff = "".join(difflib.unified_diff(before.splitlines(True), o.text().splitlines(True), "before", "after", n=1))
    con.print(escape(diff))
    if not yes and not typer.confirm("Apply this arrangement?", default=False):
        raise typer.Exit(1)
    _save(o)
    con.print(f"[green]arranged[/]  {len(plan)} item(s) in {topic}")


# ------------------------------------------------------------------ map

def _status_mark(n: graph.Node | None, planned: bool = False) -> str:
    if planned:
        return "[dim]○[/]"
    if n is None:
        return "[red]✗[/]"
    return "[green]●[/]" if n.status == "published" else "[yellow]✎[/]"


def _map_tree(c: config.Config, g: graph.Graph, only: Optional[str]):
    from rich.tree import Tree
    root = Tree(f"[bold]{escape(c.site.name)}[/]  [dim]● published  ✎ draft  ○ idea  ✗ broken[/]")
    notes = root.add("[bold]Notes[/]")
    for tp in ol.topics(c.content):
        if only and tp != only:
            continue
        o = _outline(c, tp)
        tn = g.nodes.get(f"topic:{tp}")
        written = sum(it.written for it in o.items)
        branch = notes.add(f"[bold]{escape(tn.title if tn else tp)}[/] [dim]{tp} · {written} written, "
                           f"{len(o.items) - written} ideas[/]")
        placed = set()
        for s in o.sections:
            sb = branch.add(f"[cyan]{escape(s.title)}[/]")
            stack = [sb]
            for it in s.items:
                n = None
                if it.slug:
                    hits = content.slug_index(c.content).get(it.target or it.slug)
                    n = g.nodes.get(hits[0].key_path) if hits else None
                    placed.add(it.slug)
                label = n.title if n else _plain(it.text)
                stack = stack[:it.depth + 1]
                node = stack[-1].add(f"{_status_mark(n, not it.written)} {escape(label)}"
                                     + (f" [dim]{','.join(n.langs)}[/]" if n else ""))
                stack.append(node)
        loose = [n for n in g.nodes.values() if n.kind == "note" and n.topic == tp and n.slug not in placed]
        if loose:
            lb = branch.add("[magenta]not in the outline[/] [dim](web outline sync)[/]")
            for n in loose:
                lb.add(f"{_status_mark(n)} {escape(n.title)}")
    if not only:
        for label, kind in (("Writing", "post"),):
            items = [n for n in g.nodes.values() if n.kind == kind]
            b = root.add(f"[bold]{label}[/] [dim]{len(items)}[/]")
            for n in sorted(items, key=lambda n: n.id)[-10:]:
                b.add(f"{_status_mark(n)} {escape(n.title)}")
        for sec in ("teaching", "projects"):
            items = [n for n in g.nodes.values() if n.id.startswith(sec + "/")]
            root.add(f"[bold]{sec.capitalize()}[/] [dim]{len(items)} page(s)[/]")
    con.print(root)


def _map_links(g: graph.Graph, only: Optional[str]):
    deg = g.degree()
    t = Table(title="Connections", title_justify="left")
    for col in ("note", "in", "out", "tags"):
        t.add_column(col)
    for k, n in sorted(g.nodes.items()):
        if n.kind not in ("note", "post") or (only and n.topic != only):
            continue
        i, o_ = deg[k]
        t.add_row(f"{_status_mark(n)} {escape(n.title)} [dim]{n.slug}[/]", str(i), str(o_), ", ".join(n.tags))
    con.print(t)
    orph = [n.title for k, n in g.nodes.items() if n.kind == "note" and deg[k] == (0, 0) and (not only or n.topic == only)]
    if orph:
        con.print(f"[yellow]orphans[/] (no links in or out): {escape(', '.join(orph))}")
    for src, tgt in g.broken:
        con.print(f"[red]broken[/]  {src} → {escape(tgt)}")


def _apply_suggestion(c: config.Config, g: graph.Graph, s: graph.Suggestion) -> str:
    a, b = g.nodes[s.source], g.nodes.get(s.target)
    hits = [p for p in content.pages(c.content) if p.key_path == s.source]
    if not hits or b is None:
        return "skipped"
    page = sorted(hits, key=lambda p: p.lang != c.lang)[0]
    meta, body = fm.read(page.path)
    if s.kind == "mention":
        rx = re.compile(re.escape(b.title), re.I)
        new, n = rx.subn(lambda m: f"[[{b.slug}|{m.group(0)}]]", body, count=1)
        if not n:
            return "title not found in text"
        body = new
    else:
        if "\n## Related" not in body:
            body = body.rstrip("\n") + "\n\n## Related\n"
        body = body.rstrip("\n") + f"\n- [[{b.slug}]]\n"
    fm.write(page.path, meta, body)
    return f"linked in {rel(c, page.path)}"


def _map_suggest(c: config.Config, g: graph.Graph, only: Optional[str], interactive: bool):
    sugg = [s for s in graph.suggest(g) if not only or g.nodes[s.source].topic == only]
    if not sugg:
        con.print("no suggestions")
        return
    labels = {"mention": "link", "similar": "related", "write": "write", "orphan": "orphan", "thin": "thin topic"}
    for s in sugg:
        a, b = g.nodes[s.source], g.nodes.get(s.target)
        line = f"[bold]{labels[s.kind]:>10}[/]  {escape(a.title)}" + (f" → {escape(b.title)}" if b else "") + f"  [dim]{escape(s.detail)}[/]"
        con.print(line)
        if interactive and s.kind in ("mention", "similar"):
            ans = typer.prompt("            add the link? [y/N/q]", default="n", show_default=False).strip().lower()
            if ans == "q":
                break
            if ans == "y":
                con.print(f"            [green]{_apply_suggestion(c, g, s)}[/]")
        elif s.kind == "write":
            con.print(f"            [dim]→ web expand \"{escape(a.title)}\" -T {a.topic}[/]")


MAP_CSS = """
:root{--bg:#ffffff;--text:#1f2328;--muted:#5b616e;--rule:#e3e5ea;--accent:#2d5bb9;--warn:#a05a00;--danger:#b42318;--surface:#eef2fb}
@media (prefers-color-scheme:dark){:root{--bg:#16181d;--text:#e6e8ec;--muted:#9aa1ad;--rule:#2c3038;--accent:#7ea2ef;--warn:#e0a040;--danger:#f07167;--surface:#1f2633}}
html,body{margin:0;height:100%;font:14px system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--bg);color:var(--text)}
#map{position:fixed;inset:0;touch-action:none;cursor:grab}
.panel{position:fixed;top:12px;left:12px;max-width:22rem;background:color-mix(in srgb,var(--bg) 88%,transparent);
  border:1px solid var(--rule);border-radius:8px;padding:10px 12px;backdrop-filter:blur(6px)}
.panel h1{font-size:15px;margin:0 0 6px}.panel input{font:inherit;width:100%;box-sizing:border-box;padding:4px 8px;
  border:1px solid var(--rule);border-radius:6px;background:var(--bg);color:var(--text)}
.legend{display:grid;grid-template-columns:auto 1fr;gap:3px 8px;margin-top:8px;font-size:12px;color:var(--muted)}
.dot{width:10px;height:10px;border-radius:50%;display:inline-block;margin-top:3px}
.map-tip{position:absolute;pointer-events:none;background:var(--bg);border:1px solid var(--rule);border-radius:6px;
  padding:6px 8px;font-size:12px;color:var(--muted);max-width:22rem;box-shadow:0 2px 8px #0002}
.map-tip strong{display:block;color:var(--text);font-size:13px;margin-bottom:2px}
"""


def _map_open(c: config.Config, ideas: bool = True) -> Path:
    """Write the whole-site map (sitemap.js + data) to a private local file and return its path."""
    import html as _html
    from . import sitetree
    js = (c.site / "themes/acad/assets/js/sitemap.js").read_text(encoding="utf-8")
    data = sitetree.map_data(c, ideas=ideas)
    n_notes = sum(n["kind"] in ("note", "page") and n["status"] != "missing" for n in data["nodes"])
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    out = Path("~/.cache/web/map.html").expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    legend = "".join(f'<span class="dot" style="{st}"></span><span>{w}</span>' for st, w in (
        ("background:var(--text)", "Home and menu sections"),
        ("background:var(--accent);outline:1.5px solid var(--accent);outline-offset:2px", "topic"),
        ("background:var(--accent)", "live page"),
        ("background:var(--warn)", "draft / preview only"),
        ("border:1.5px solid var(--muted)", "idea (not written yet)"),
        ("background:var(--rule)", "hidden or empty section"),
        ("border-top:2px dashed var(--accent);border-radius:0;height:0;margin-top:7px", "link between notes")))
    out.write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<title>Site map · {_html.escape(c.site.parent.name)}</title><meta name="viewport" content="width=device-width,initial-scale=1">
<style>{MAP_CSS}</style>
<div id="map" data-base="http://localhost:1313"></div>
<div class="panel"><h1>Site map</h1>
<input id="map-search" type="search" placeholder="search a title or an ID (12, t1, s8)…">
<div class="legend">{legend}</div>
<div class="legend" style="display:block">{len(data['nodes'])} nodes · {n_notes} pages · {len(data['links'])} links<br>
drag · wheel to zoom · double-click to fit · click opens it in <code>web serve</code></div></div>
<script id="map-data" type="application/json">{payload}</script>
<script>{js}</script></html>""", encoding="utf-8")
    return out


@app.command("map", short_help="Graph of the whole site in the browser (--tree in the terminal)")
def map_cmd(topic: Optional[str] = typer.Argument(None, help="only this topic (with --tree, --links, --suggest)",
                                                  autocompletion=complete.topics),
            tree_: bool = typer.Option(False, "--tree", "-t", help="text tree of topics and notes in the terminal"),
            links: bool = typer.Option(False, "--links", "-l", help="connections: links in/out, orphans, broken"),
            suggest: bool = typer.Option(False, "--suggest", "-s", help="local suggestions: links, related notes, gaps"),
            no_ideas: bool = typer.Option(False, "--no-ideas", help="graph without unwritten ideas"),
            no_browser: bool = typer.Option(False, "--no-browser", help="only write the graph file and print its path"),
            open_: bool = typer.Option(False, "--open", "-o", hidden=True, help="(the graph is the default now)"),
            no_input: bool = typer.Option(False, "--no-input", help="with --suggest: only list, do not ask")):
    """The whole site as a radial graph in your browser: Home in the centre, menu sections, topics, notes and
    ideas around it, dashed curves for links between notes. Private: a local file, drafts and ideas included.
    --tree, --links and --suggest give text views in the terminal. Everything runs locally (no AI)."""
    c = cfg()
    topic = _topic(c, topic)
    if topic and topic not in ol.topics(c.content):
        fail(f"no topic {topic!r}")
    if links or suggest or tree_:
        g = graph.build(c.content, c.lang)
        if links:
            _map_links(g, topic)
        elif suggest:
            _map_suggest(c, g, topic, not no_input)
        else:
            _map_tree(c, g, topic)
        return
    path = _map_open(c, ideas=not no_ideas)
    con.print(f"[green]map[/]  {path}")
    con.print("[dim]click a page to open it in the local preview: run web serve in another terminal[/]")
    if not no_browser:
        webbrowser.open(path.as_uri())


# ------------------------------------------------------------------ capture

def _inbox(c: config.Config) -> Path:
    c.inbox.mkdir(parents=True, exist_ok=True)
    return c.inbox


@app.command(short_help="Save a chat (share link or copied) to the inbox")
def grab(link: Optional[str] = typer.Argument(None, help="share link (AI Mode or Gemini); default: link or chat on the clipboard", autocompletion=complete.share_link),
         source: Optional[str] = typer.Option(None, "--source", "-s", help="gemini | ai-mode | other (default: guessed)", autocompletion=complete.sources),
         headed: bool = typer.Option(False, "--headed", help="show the browser window while reading a link"),
         title: Optional[str] = typer.Option(None, "--title", "-t", help="title (default: made from the chat or slug)"),
         slug: Optional[str] = typer.Option(None, "--slug", help="URL name (default: from the title)"),
         from_: Optional[Path] = typer.Option(None, "--from", "-f", help="read a saved .html/.md/.txt instead of the clipboard"),
         force: bool = typer.Option(False, "--force", help="save even if the same chat was grabbed before")):
    """Save a chat to the private inbox as Markdown with LaTeX: from a share link (opened in a local
    browser, no AI), or from the copied chat (Cmd+C in the browser). Formulas are checked with KaTeX."""
    c = cfg()
    html = None
    if not link and not from_:
        txt = clip.text()
        found = share.find_link(txt)
        if found and len(txt.strip()) <= len(found) + 5:
            link = found
            con.print(f"[dim]link on the clipboard: {found}[/]")
    if link:
        if not share.find_link(link):
            fail("not a share link I know (AI Mode: share.google/…, Gemini: g.co/gemini/share/…)")
        con.print("[dim]opening the link in a browser…[/]")
        try:
            html, final = share.fetch(link, Path.home() / ".cache" / "web" / "grab-failed", headless=not headed)
        except share.ShareError as e:
            fail(str(e))
        source = source or share.source_of(final)
        res = share.html_to_markdown(html)
    elif from_:
        raw = from_.expanduser().read_text(encoding="utf-8")
        html = raw if from_.suffix.lower() in (".html", ".htm") or raw.lstrip().startswith("<") else None
        res = share.html_to_markdown(html) if html else convert.text_to_markdown(raw)
    else:
        html = clip.html()
        if html:
            res = share.html_to_markdown(html)
        else:
            txt = clip.text()
            if not txt.strip():
                fail("clipboard is empty: select the answer in the browser and press Cmd+C")
            err.print("[yellow]warn[/]  no rich text on the clipboard: equations may be flattened symbols")
            res = convert.text_to_markdown(txt)
    if not res.markdown.strip():
        fail("nothing readable was copied")
    digest = hashlib.sha256(res.markdown.encode("utf-8")).hexdigest()[:16]
    inbox = _inbox(c)
    for p in inbox.glob("*.raw.md"):
        try:
            meta, _ = fm.read(p)
        except fm.FrontMatterError:
            continue
        if meta.get("hash") == digest and not force:
            fail(f"already grabbed as {p.name} (use --force to save again)")
    title = title or res.title_hint.strip("# ").strip() or "untitled"
    slug = slug or content.slugify(title)
    if not slug:
        slug = ask("ASCII slug for this chat (used for file names)", f"chat-{datetime.now():%Y%m%d-%H%M}")
    stem = f"{datetime.now():%Y-%m-%d}-{slug}"
    n = 2
    while (inbox / f"{stem}.raw.md").exists():
        stem, n = f"{datetime.now():%Y-%m-%d}-{slug}-{n}", n + 1
    meta = fm.new_map(title=title, source=source or "gemini", captured=content.now_iso(), hash=digest,
                      math=res.math, turns=res.turns)
    meta.insert(1, "id", ids.new_id("inbox", c))
    if link:
        meta["link"] = link
    fm.write(inbox / f"{stem}.raw.md", meta, "\n" + res.markdown)
    if html:
        (inbox / f"{stem}.raw.html").write_text(html, encoding="utf-8")
    con.print(f"[green]saved[/]  {meta['id']}  {inbox / (stem + '.raw.md')}")
    con.print(f"       {res.math} formula(s), {len(res.markdown.split())} words"
              + (f", {res.turns} question(s)" if res.turns else ""))
    if res.suspect_lines:
        err.print("[yellow]warn[/]  these lines contain math symbols outside $...$ (maybe flattened):")
        for l in res.suspect_lines[:5]:
            err.print(f"       {escape(l[:110])}")
    bad = katexcheck.check(share.formulas(res.markdown)) if res.math else []
    if bad is None:
        err.print("[yellow]warn[/]  hugo not found: formulas were not checked with KaTeX")
    elif bad:
        err.print(f"[yellow]warn[/]  {len(bad)} formula(s) KaTeX cannot render (fix them in the note):")
        for tex, msg in bad[:8]:
            err.print(f"       {escape(tex[:70])}  →  {escape(msg[:80])}")
    if link:
        con.print("[yellow]note[/]  the share link is public until you delete it "
                  "(AI Mode/Gemini: Share → Manage shared links → delete)")
    con.print(f"next:  web polish {meta['id']} --topic <topic>   (or write it yourself: web new <topic>/<slug>)")


def _raw_file(c: config.Config, ref: str) -> Path:
    if ids.parse(ref) and ids.parse(ref)[0] == "inbox":
        return _ref(c, ref, ("inbox",)).path
    p = Path(ref).expanduser()
    if p.is_file():
        return p
    for cand in (c.inbox / ref, c.inbox / f"{ref}.raw.md"):
        if cand.is_file():
            return cand
    hits = sorted(c.inbox.glob(f"*{ref}*.raw.md"))
    if len(hits) == 1:
        return hits[0]
    if not hits:
        fail(f"no inbox file matches {ref!r} (web list)")
    return _pick(c, hits)


def _compose(c, doc: str, base: dict) -> tuple[dict, str]:
    """Merge the model's front matter (title, summary, tags) into web's own fields."""
    try:
        got, body = fm.split(doc)
    except fm.FrontMatterError:
        got, body = {}, doc
    meta = fm.new_map(title=str(got.get("title") or base.get("title", "")))
    for k, v in base.items():
        if k != "title":
            meta[k] = v
    if got.get("summary"):
        meta["summary"] = str(got["summary"])
    if got.get("tags"):
        meta["tags"] = [content.slugify(str(t)) or str(t) for t in got["tags"]]
    return meta, body


@app.command(short_help="AI draft of a note from an inbox chat (uses Claude)")
def polish(raw: str = typer.Argument(..., help="inbox file (name, part of it, or path)", autocompletion=complete.inbox),
           topic: str = typer.Option(..., "--topic", "-T", help="topic folder under content/notes/", autocompletion=complete.topics),
           lang: Optional[str] = typer.Option(None, "--lang", "-l", help="en | th (default from config)", autocompletion=complete.langs),
           slug: Optional[str] = typer.Option(None, "--slug", help="URL name (default: from the title)"),
           yes: bool = YES_OPT):
    """AI first draft of a note from an inbox chat (claude -p + acad-writer). Uses Claude tokens."""
    c = cfg()
    topic = _topic(c, topic)
    lang = lang or c.lang
    src = _raw_file(c, raw)
    rmeta, rbody = fm.read(src)
    if not content.SLUG_RE.match(topic):
        fail(f"topic {topic!r} must be ASCII kebab-case")
    existing = "\n".join(f"  - {pg.slug} — {pg.title}" for pg in content.pages(c.content, ("notes",))) or "  (none yet)"
    prompt = ai.prompt("polish", lang_name=LANG_NAME.get(lang, lang), topic=topic, existing=existing, raw=rbody.strip())
    if not ai.confirm(prompt, src.name, yes):
        raise typer.Exit(1)
    con.print(f"asking AI ({c.ai}) … this can take a few minutes")
    try:
        out = ai.run(c.ai, prompt, cwd=c.site)
    except ai.AIError as e:
        fail(f"{e}\nthe inbox file is unchanged; run the same command again to retry")
    doc = ai.extract_document(out)
    (src.parent / src.name.replace(".raw.md", ".polished.md")).write_text(doc, encoding="utf-8")
    base = fm.new_map(title=str(rmeta.get("title", "")), date=content.now_iso(), topic=topic, tags=[],
                      summary="", math=True, draft=True, source=str(rmeta.get("source", "other")),
                      ai_assisted=True, verified=None)
    meta, body = _compose(c, doc, base)
    slug = slug or content.slugify(str(meta.get("title", ""))) or content.slugify(str(rmeta.get("title", "")))
    if not slug:
        slug = ask("ASCII slug for the note (its URL)", "")
    if not content.SLUG_RE.match(slug):
        fail(f"slug {slug!r} must be ASCII kebab-case")
    _ensure_topic(c, topic, lang)
    path = c.content / "notes" / topic / slug / f"index.{lang}.md"
    old = next((ids._meta(f).get("id") for f in sorted(path.parent.glob("index.*.md")) if ids._meta(f).get("id") is not None), None)
    ids.stamp(meta, old if old is not None else ids.new_id("page", c))
    if path.exists():
        path = path.with_name(f"index.{lang}.polish-new.md")
        err.print(f"[yellow]note[/]  the note already exists and may hold your edits: wrote {rel(c, path)} "
                  f"beside it; merge by hand")
    fm.write(path, meta, "\n" + body.lstrip("\n"))
    rmeta["polished_to"] = rel(c, path)
    fm.write(src, rmeta, rbody)
    n_check = len(re.findall(r"^>\s*\[!CHECK\]", body, flags=re.M | re.I))
    con.print(f"[green]draft[/]  {rel(c, path)}   ({n_check} [!CHECK] block(s) to verify)")
    con.print("next:  read and fix it (web edit), remove CHECK blocks once verified, then web publish")


@app.command(short_help="AI translation of a note, en/th (uses Claude)")
def translate(page: str = typer.Argument(..., help="slug or path of the note", autocompletion=complete.pages),
              to: str = typer.Option(..., "--to", help="en | th", autocompletion=complete.langs),
              yes: bool = YES_OPT):
    """AI translation of a note into the other language, as a draft paired by translationKey. Uses Claude tokens."""
    c = cfg()
    src = _resolve_page(c, page)
    meta, body = fm.read(src)
    frm = src.name.split(".")[1]
    if frm == to:
        fail("source and target language are the same")
    dst = src.with_name(f"index.{to}.md")
    if dst.exists():
        fail(f"{rel(c, dst)} already exists")
    prompt = ai.prompt("translate", from_name=LANG_NAME.get(frm, frm), to_name=LANG_NAME.get(to, to),
                       note=fm.join(fm.new_map(title=meta.get("title", ""), summary=meta.get("summary", ""),
                                               tags=list(meta.get("tags") or [])), body))
    if not ai.confirm(prompt, src.name, yes):
        raise typer.Exit(1)
    con.print(f"asking AI ({c.ai}) …")
    try:
        doc = ai.extract_document(ai.run(c.ai, prompt, cwd=c.site))
    except ai.AIError as e:
        fail(e)
    key = str(meta.get("translationKey") or src.parent.name)
    if not meta.get("translationKey"):
        meta["translationKey"] = key
        fm.write(src, meta, body)
    base = fm.new_map(title=meta.get("title", ""))
    for k, v in meta.items():
        if k not in ("title", "summary", "verified", "lastmod"):
            base[k] = v
    base["draft"] = True
    base["translationKey"] = key
    base["ai_assisted"] = True          # a machine translation must be checked like a polished draft
    base["verified"] = None
    tmeta, tbody = _compose(c, doc, base)
    fm.write(dst, tmeta, "\n" + tbody.lstrip("\n"))
    con.print(f"[green]draft[/]  {rel(c, dst)}  (paired with {src.name} by translationKey {key!r})")


# ------------------------------------------------------------------ references, files

def _pick_vault_note(c: config.Config, query: Optional[str]) -> Path:
    if not (c.vault and c.vault.is_dir()) and not (c.ready and c.ready.is_dir()):
        fail(f"Obsidian vault not found ({c.vault}); set vault = \"…\" in ~/.config/web/config.toml")
    if query and ids.parse(query) and ids.parse(query)[0] == "vault":
        return _ref(c, query, ("vault",)).path
    items = obsidian.notes(c.vault, c.ready)
    if query:
        p = Path(query).expanduser()
        if p.is_file():
            return p
        q = query.lower()
        items = [it for it in items if q in it[1].lower()]
        if len(items) == 1:
            return items[0][0]
        if not items:
            fail(f"no vault note matches {query!r}")
    labels = [("★ " if r else "  ") + l for _, l, r in items]
    if shutil.which("fzf") and sys.stdin.isatty():
        r = subprocess.run(["fzf", "--prompt", "vault note> ", "--height", "40%", "--reverse",
                            "--header", "★ = ready to publish   (the vault is only read, never changed)"],
                           input="\n".join(labels), stdout=subprocess.PIPE, text=True)
        if r.returncode != 0 or not r.stdout.strip():
            raise typer.Exit(1)
        return items[labels.index(r.stdout.rstrip("\n"))][0]
    for i, l in enumerate(labels[:30], 1):
        con.print(f"{i:>3}  {escape(l)}")
    n = typer.prompt("number", type=int)
    if not 1 <= n <= min(30, len(items)):
        fail("no such number")
    return items[n - 1][0]


@app.command("import", short_help="Copy a note from your Obsidian vault (vault unchanged)")
def import_(note: Optional[str] = typer.Argument(None, help="vault note (path or part of its name); default: pick one", autocompletion=complete.vault_notes),
            topic: Optional[str] = typer.Option(None, "--topic", "-T", help="topic folder under content/notes/", autocompletion=complete.topics),
            lang: Optional[str] = typer.Option(None, "--lang", "-l", help="en | th (default from config)", autocompletion=complete.langs),
            slug: Optional[str] = typer.Option(None, "--slug", help="URL name (default: from the title)"),
            force: bool = typer.Option(False, "--force", help="replace a page imported before from the same note"),
            edit_: bool = typer.Option(True, "--edit/--no-edit", help="open it in your editor"),
            code: bool = CODE_OPT):
    """Copy an Obsidian note into the site as a draft: links, images, callouts and tags converted
    locally; the vault file is only read. The note is added to the topic's Unsorted outline."""
    c = cfg()
    topic = _topic(c, topic)
    lang = lang or c.lang
    src = _pick_vault_note(c, note)
    res = obsidian.convert_note(src, c.vault, c.content)
    title = str(res.meta["title"])
    if not topic:
        topic = ask("topic (folder under notes/)", "")
    if not topic or not content.SLUG_RE.match(topic):
        fail("topic must be ASCII kebab-case, e.g. --topic cosmology")
    slug = slug or content.slugify(title) or ask("ASCII slug (the URL)", "")
    if not content.SLUG_RE.match(slug or ""):
        fail(f"slug {slug!r} must be ASCII kebab-case")
    _ensure_topic(c, topic, lang)
    bundle = c.content / "notes" / topic / slug
    path = bundle / f"index.{lang}.md"
    origin = next((str(src.relative_to(r.parent if r == c.ready else r)) for r in (c.vault, c.ready)
                   if r and r in src.parents), src.name)
    if path.exists():
        old, _ = fm.read(path)
        if not (force and old.get("source") == "obsidian" and old.get("origin") == origin):
            fail(f"{rel(c, path)} already exists" + ("" if force else " (--force replaces a page imported from the same note)"))
    meta = fm.new_map(title=title, id=ids.new_id("page", c), date=content.now_iso(), topic=topic, tags=res.meta["tags"],
                      summary=res.meta["summary"], math=("$" in res.body), draft=True, source="obsidian",
                      origin=origin, ai_assisted=False)
    obsidian.copy_images(res, bundle)
    fm.write(path, meta, "\n" + res.body)
    o = ol.Outline(ol.outline_file(c.content, topic, lang))
    if not any(i.slug == slug for i in o.items):
        o.add(f"[[{slug}]]", ol.UNSORTED)
        _save(o)
    vid = next((r.id for r in ids.scan(c, vault=True) if r.kind == "vault" and r.path == src), "")
    if vid:
        ids.mark_imported(vid, meta["id"])
    con.print(f"[green]imported[/]  {origin}  →  {meta['id']}  {rel(c, path)}  (draft; vault unchanged)")
    if res.images:
        con.print(f"          {len(res.images)} image(s) copied")
    for label, items in (("links with no site note (left as text)", res.unlinked),
                         ("images not found in the vault", res.missing),
                         ("embedded notes turned into links", res.embeds)):
        if items:
            err.print(f"[yellow]warn[/]  {label}: {escape(', '.join(dict.fromkeys(items)))}")
    if edit_:
        _open_editor(c, path, code)


def _fetch(url: str, accept: str) -> str:
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "web/0.2 (mailto:chakkrit_kae@g.cmru.ac.th)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


@app.command(short_help="Add a reference from a DOI or arXiv id")
def cite(ident: str = typer.Argument(..., help="DOI (10.xxxx/...) or arXiv id (arXiv:2210.05363)"),
         key: Optional[str] = typer.Option(None, "--key", "-k", help="citation key (default: author+year)")):
    """Add a reference to refs.bib from a DOI or arXiv id, and print the shortcode to paste."""
    c = cfg()
    ident = ident.strip()
    arx = re.match(r"(?i)^(?:arxiv:)?(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+/\d{7})$", ident)
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", ident) if ident.lower().startswith(("10.", "http")) else ""
    try:
        if arx:
            bib = _fetch(f"https://arxiv.org/bibtex/{arx.group(1)}", "text/plain")
        elif doi:
            bib = _fetch(f"https://doi.org/{doi}", "application/x-bibtex")
        else:
            fail("give a DOI (10.xxxx/...) or an arXiv id")
    except Exception as e:  # noqa: BLE001
        fail(f"could not fetch BibTeX: {e}")
    bib = bib.strip()
    m = re.match(r"@(\w+)\s*\{\s*([^,]+),", bib)
    if not m:
        fail("the service did not return BibTeX")
    refs = c.site / "refs.bib"
    existing = refs.read_text(encoding="utf-8") if refs.exists() else ""
    ids = [i.lower() for i in (doi, arx.group(1) if arx else "") if i]
    for i in ids:
        if i in existing.lower():
            k = re.findall(r"@\w+\s*\{\s*([^,]+),[^@]*?" + re.escape(i), existing, flags=re.S | re.I)
            fail(f"already in refs.bib{(' as ' + k[-1]) if k else ''}")
    if not key:
        au = re.search(r"author\s*=\s*[{\"]\s*\{?([^,{}\s]+)", bib, flags=re.I)
        yr = re.search(r"year\s*=\s*[{\"]?(\d{4})", bib, flags=re.I)
        key = f"{content.slugify(au.group(1)) if au else 'ref'}{yr.group(1) if yr else ''}".replace("-", "")
        base, n = key, 2
        while re.search(r"@\w+\s*\{\s*" + re.escape(key) + r"\s*,", existing):
            key, n = f"{base}{chr(ord('a') + n - 2)}", n + 1
    bib = bib[:m.start(2)] + key + bib[m.end(2):]
    with refs.open("a", encoding="utf-8") as f:
        f.write(("\n" if existing and not existing.endswith("\n") else "") + "\n" + bib + "\n")
    r = subprocess.run([sys.executable, str(c.site / "tools/refs/bib2json.py")], capture_output=True, text=True)
    if r.returncode != 0:
        fail(f"bib2json failed: {r.stdout}{r.stderr}")
    con.print(f"[green]added[/]  {key}  → refs.bib, data/refs.json")
    con.print(f'paste:  {{{{< cite "{key}" >}}}}   or   {{{{< citet "{key}" >}}}}')


@app.command(short_help="Upload a big file and link it")
def attach(file: Path = typer.Argument(..., exists=True, dir_okay=False, help="file to publish (PDF, slides, notebook …)"),
           note: Optional[str] = typer.Option(None, "--note", "-n", help="add a link to this page", autocompletion=complete.pages),
           tag: str = typer.Option("files", "--release", help="GitHub release that stores the files")):
    """Upload a big file to a GitHub release (not into git) and link it from a page."""
    c = cfg()
    if not shutil.which("gh"):
        fail("needs the GitHub CLI: brew install gh && gh auth login")
    repo = git.remote_repo(c.site)
    if not repo:
        fail("could not find the GitHub repo from `git remote get-url origin`")
    if subprocess.run(["gh", "release", "view", tag, "-R", repo], capture_output=True).returncode != 0:
        r = subprocess.run(["gh", "release", "create", tag, "-R", repo, "--title", "Files",
                            "--notes", "Teaching files linked from the website (uploaded by web attach)."],
                           capture_output=True, text=True)
        if r.returncode != 0:
            fail(f"gh release create: {r.stderr.strip()}")
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", file.name)
    listing = subprocess.run(["gh", "release", "view", tag, "-R", repo, "--json", "assets"], capture_output=True, text=True)
    if f'"name":"{name}"' in listing.stdout.replace(" ", ""):
        if not typer.confirm(f"{name} is already uploaded. Replace it?", default=False):
            raise typer.Exit(1)
    upload = file
    if name != file.name:
        upload = Path(shutil.copy2(file, Path("/tmp") / name))
    r = subprocess.run(["gh", "release", "upload", tag, str(upload), "-R", repo, "--clobber"], capture_output=True, text=True)
    if r.returncode != 0:
        fail(f"gh release upload: {r.stderr.strip()}")
    url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
    con.print(f"[green]uploaded[/]  {url}")
    if note:
        path = _resolve_page(c, note)
        meta, body = fm.read(path)
        body = body.rstrip("\n") + f"\n\n- [{file.stem}]({url}) ({file.suffix.lstrip('.').upper()}, {file.stat().st_size / 1e6:.1f} MB)\n"
        fm.write(path, meta, body)
        con.print(f"[green]linked[/]  in {rel(c, path)}")


# ------------------------------------------------------------------ release

@app.command("check", short_help="Check pages for problems")
def check_cmd(pages: Optional[List[str]] = typer.Argument(None, help="only these pages (slug or path)", autocompletion=complete.pages),
              build: bool = typer.Option(False, "--build", "-b", help="also run a full Hugo build")):
    """Check notes and posts: front matter, links, labels, citations, CHECK blocks, private data."""
    c = cfg()
    only = [_resolve_page(c, p) for p in pages] if pages else None
    e, w = _print_issues(c, checks.check(c.site, only))
    if build:
        ok, log = checks.hugo_build(c.site)
        if not ok:
            e += 1
            err.print(f"[red]hugo build failed[/]\n{escape(log[-2000:])}")
        else:
            con.print("[green]hugo build ok[/]")
    con.print(f"{e} error(s), {w} warning(s)")
    if e:
        raise typer.Exit(1)


def _drafts(c: config.Config) -> list[content.Page]:
    return [p for p in content.pages(c.content) if p.draft]


@app.command(short_help="Check, build, commit and push pages")
def publish(pages: Optional[List[str]] = typer.Argument(None, help="pages to publish (default: choose from drafts)", autocompletion=complete.drafts),
            yes: bool = typer.Option(False, "--yes", "-y", help="no questions (still refuses on errors)"),
            push: Optional[bool] = typer.Option(None, "--push/--no-push", help="push after committing (default from config)"),
            preview: bool = typer.Option(False, "--preview", help="open a local preview before asking")):
    """check → build → show changes → confirm → mark published → commit → push."""
    c = cfg()
    if pages:
        targets = [_resolve_page(c, p) for p in pages]
    else:
        drafts = _drafts(c)
        if not drafts:
            fail("no drafts to publish")
        for i, pg in enumerate(drafts, 1):
            con.print(f"  {i}. {pg.title}  [dim]{pg.rel}[/]")
        picked = ask("Publish which (e.g. 1 3, or 'all')", "1")
        idx = range(1, len(drafts) + 1) if picked.strip() == "all" else [int(x) for x in re.findall(r"\d+", picked)]
        if not idx or any(not 1 <= i <= len(drafts) for i in idx):
            fail("no such number")
        targets = [drafts[i - 1].path for i in idx]
    e, w = _print_issues(c, checks.check(c.site, targets, publishing=True))
    if e:
        fail(f"{e} error(s): fix them, then run web publish again")
    con.print("building …")
    ok, log = checks.hugo_build(c.site)
    if not ok:
        fail(f"hugo build failed:\n{log[-2000:]}")
    for t in targets:
        meta, _ = fm.read(t)
        ai_note = "  [yellow](AI-assisted)[/]" if meta.get("ai_assisted") else ""
        con.print(f"  [bold]{escape(str(meta.get('title', t.parent.name)))}[/]  {rel(c, t)}{ai_note}")
    if preview:
        proc = subprocess.Popen(["hugo", "server", "-D", "-p", "1414"], cwd=c.site,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2)
        lang = targets[0].name.split(".")[1]
        url = "/" + ("" if lang == "en" else "th/") + "/".join(targets[0].parent.relative_to(c.content).parts) + "/"
        webbrowser.open(f"http://localhost:1414{url}")
        typer.prompt("Preview open: press Enter when done", default="", show_default=False)
        proc.terminate()
    need_verify = [t for t in targets if fm.read(t)[0].get("ai_assisted") and not fm.read(t)[0].get("verified")]
    if not yes:
        if need_verify and not typer.confirm("You have checked the AI-drafted content (facts, equations, references)?", default=False):
            fail("not published")
        if not typer.confirm(f"Publish {len(targets)} page(s), commit{' and push' if (c.push if push is None else push) else ''}?", default=False):
            fail("not published")
    now, today = content.now_iso(), content.today()
    for t in targets:
        meta, body = fm.read(t)
        meta["draft"] = False
        meta["lastmod"] = now
        if meta.get("ai_assisted") and not meta.get("verified"):
            meta["verified"] = today
        fm.write(t, meta, body)
    paths = sorted({t.parent for t in targets}) + [p for p in (c.site / "refs.bib", c.site / "data" / "refs.json") if p.exists()]
    titles = [str(fm.read(t)[0].get("title", t.parent.name)) for t in targets]
    msg = f"publish: {titles[0]}" if len(titles) == 1 else f"publish: {len(titles)} pages\n\n" + "\n".join(f"- {x}" for x in titles)
    try:
        sha = git.commit(c.site, paths, msg)
        con.print(f"[green]committed[/]  {sha or '(nothing new)'}  {escape(msg.splitlines()[0])}")
        if (c.push if push is None else push) and sha:
            con.print(f"[green]{git.push(c.site)}[/]")
            repo = git.remote_repo(c.site)
            if repo:
                con.print(f"deploy: https://github.com/{repo}/actions  (live in about a minute)")
    except git.GitError as e:
        fail(e)


def _open_ref(c: config.Config, r, code: bool = False, lang: Optional[str] = None) -> None:
    path, line = r.path, 0
    if r.kind == "page":
        files = {f.name.split(".")[1]: f for f in sorted(r.folder.glob("index.*.md"))}
        if lang and lang not in files:
            fail(f"page {r.id} has no {lang} version ({', '.join(files)}); web translate {r.id} --to {lang}")
        path = files.get(lang or c.lang) or next(iter(files.values()), r.path)
    elif r.kind == "idea":
        line = r.line
    elif r.kind == "section":
        from . import sitetree
        if r.key in sitetree.GENERATED:
            path = c.mycv / "cv.yaml"
            err.print(f"[dim]{r.extra.get('url')} is generated by the cv tool from {path}; "
                      f"after editing run: web cv web[/]")
            if not path.exists():
                fail(f"{path} not found (set mycv = \"…\" in ~/.config/web/config.toml)")
        elif r.path.name == "hugo.toml":
            err.print(f"[dim]{r.title} has no content folder: it is only a menu item in hugo.toml[/]")
    if code:
        if not shutil.which("code"):
            fail("VS Code's `code` command is not on PATH (VS Code: Shell Command: Install 'code' command)")
        if r.kind == "vault":
            err.print("[dim]note: VS Code cannot open it read-only; web never writes the vault, but your edits would[/]")
        subprocess.run(["code", "-g", f"{path}:{line}" if line else str(path)])
        return
    cmd = shlex.split(c.editor)
    name = Path(cmd[0]).name
    if r.kind == "vault" and name in ("vim", "nvim", "vi"):
        cmd.append("-R")
    if line and name in ("vim", "nvim", "vi", "nano", "emacs", "hx", "kak"):
        cmd.append(f"+{line}")
    subprocess.run(cmd + [str(path)])


@app.command("open", short_help="Open a page, topic, idea, chat or vault note by ID or name")
def open_(ref: str = typer.Argument(..., help="ID (12, t3, i4, p5, v6), slug, topic or part of a title",
                                    autocompletion=complete.refs),
          code: bool = CODE_OPT,
          lang: Optional[str] = typer.Option(None, "--lang", "-l", help="language version of a page (en | th)", autocompletion=complete.langs),
          print_: bool = typer.Option(False, "--print", "-p", help="only print the file path")):
    """Open something in your editor. `web 12` is short for `web open 12`. Ideas open at their outline line;
    vault notes open read-only in vim."""
    c = cfg()
    r = _ref(c, ref, ids.KINDS, "open")
    if ids.parse(ref) and ids.parse(ref)[0] == "idea" and r.kind == "page":
        err.print(f"[dim]{ref} was expanded into page {r.id}[/]")
    if print_:
        print(r.path)
        return
    _open_ref(c, r, code, lang)


@app.command("cd", short_help="Go to the folder of a page, topic, chat or vault note")
def cd(ref: str = typer.Argument(..., help="ID (12, t3, i4, p5, v6), slug, topic or part of a title",
                                 autocompletion=complete.refs),
       print_: bool = typer.Option(False, "--print", help="only print the folder (used by web.zsh)")):
    """Change the shell to the folder of something: page → its folder, topic → topic folder, chat → inbox,
    idea → its topic folder, vault note → its vault folder. Needs web.zsh (a program cannot change your shell)."""
    c = cfg()
    r = _ref(c, ref, ids.KINDS, "cd")
    from . import sitetree
    folder = c.mycv if r.kind == "section" and r.key in sitetree.GENERATED else r.folder
    print(folder)
    if not print_:
        err.print("[dim]to jump there, source web.zsh in ~/.zshrc: then `web cd` changes directory[/]")


@app.command("ids", short_help="Give IDs to everything that has none; check them")
def ids_cmd(fix: bool = typer.Option(False, "--fix", help="give copied pages with a duplicate ID a new one")):
    """Assign IDs (written into front matter, add-only) and report duplicates. IDs never change once given."""
    c = cfg()
    before = {}
    for r in ids.scan(c):
        if r.id:
            before[r.kind] = before.get(r.kind, 0) + 1
    refs = ids.assign_all(c)
    for k in ("page", "topic", "inbox", "idea"):
        n = sum(1 for r in refs if r.kind == k and r.id)
        new = n - before.get(k, 0)
        con.print(f"{k:<6} {n:>4} with IDs" + (f"  ([green]+{new} new[/])" if new > 0 else ""))
    if fix:
        for line in ids.fix_duplicates(c):
            con.print(f"[green]fixed[/]  {line}")
    probs = ids.problems(c)
    for path, msg in probs:
        err.print(f"[red]error[/]  {rel(c, path)}: {msg}")
    con.print(f"[dim]registry (ideas, vault notes, counters): {ids.registry_path()}[/]")
    if probs:
        raise typer.Exit(1)


SITE_SWITCH_WARN = {
    "notes": "all notes, topic pages and the map's data disappear from the site",
    "search": "the search box in the header would lead to a missing page",
    "map": "the map is preview-only anyway (draft): switching it changes nothing on the live site",
}


def _site_table(title: str, *cols) -> Table:
    from rich import box
    t = Table(title=title, title_justify="left", title_style="bold", box=box.ROUNDED, header_style="bold dim",
              border_style="grey50", width=min(con.width, 110), pad_edge=True)
    for name, kw in cols:
        t.add_column(name, **kw)
    return t


@app.command("site", short_help="Whole site in menu order; show or hide a section")
def site_cmd(section: Optional[str] = typer.Argument(None, help="a section (s-ID or name, e.g. cv, teaching)",
                                                     autocompletion=complete.site_sections),
             state: Optional[str] = typer.Argument(None, help="on | off: show or hide the section",
                                                   autocompletion=complete.on_off),
             yes: bool = typer.Option(False, "--yes", "-y", help="switch without asking"),
             plain: bool = typer.Option(False, "--plain", help="tab-separated id, section, url, status (for scripts)")):
    """The whole website as visitors see it: Home, every menu item in order, pages not in the menu.
    `web site cv` shows one section; `web site teaching off` hides it (menu item, pages, sitemap, search)
    by editing its switch in hugo.toml; `on` shows it again."""
    from rich.rule import Rule
    from . import sitetree, siteswitch
    c = cfg()
    refs = ids.assign_all(c)
    tree = sitetree.site(c, refs)
    secs = [n for n in tree if n.kind == "site"] + [x for g in tree if g.kind == "group" and g.data.get("notmenu")
                                                     for x in g.children]
    if plain:
        for n in secs:
            print(f"{n.id}\t{n.data['name']}\t{n.data['url']}\t{n.status.removeprefix('site-')}")
        return
    cvi = sitetree.cv_info(c.site)

    def find(ref: str):
        r = _ref(c, ref, ("section",), "section")
        return next(n for n in secs if (n.data["dir"] or "home") == r.key)

    if section and state:
        if state not in ("on", "off"):
            fail("the last word must be on or off, e.g. web site teaching off")
        nd = find(section)
        d = nd.data["dir"]
        on = state == "on"
        if not d:
            fail("the home page cannot be switched off")
        if nd.data["status"] == "missing":
            fail(f"{nd.title} has no content folder: remove or fix its menu item in hugo.toml")
        try:
            res = siteswitch.set_switch(c.site, d, on, write=False)
        except siteswitch.SwitchError as e:
            fail(e)
        if not res.changed:
            con.print(f"{nd.title} is already {'shown' if on else 'hidden'}: nothing to change")
            return
        con.print(f"[bold]{'Show' if on else 'Hide'} {nd.title}[/] ({nd.data['url']}): "
                  + ("pages, menu item, sitemap and search come back" if on else
                     "its pages, menu item, sitemap entries and search results disappear from the live site"))
        if not on and d in SITE_SWITCH_WARN:
            err.print(f"[yellow]note[/]  {SITE_SWITCH_WARN[d]}")
        if not on:
            for f in siteswitch.links_into(c.site, d):
                err.print(f"[yellow]note[/]  {f} links to {nd.data['url']}: that link would lead nowhere")
        if siteswitch.own_build_override(nd.data.get("index")):
            err.print(f"[yellow]note[/]  {rel(c, nd.data['index'])} has its own build settings, which win over the switch")
        con.print(escape(res.diff).rstrip())
        try:
            dirty = bool(git.run(c.site, "status", "--porcelain", "--", "hugo.toml", check=False).strip())
        except Exception:  # noqa: BLE001
            dirty = False
        if dirty:
            err.print("[dim]hugo.toml already has uncommitted changes of yours: they are kept as they are[/]")
        if not yes and not typer.confirm("Change hugo.toml like this?", default=False):
            raise typer.Exit(1)
        try:
            siteswitch.set_switch(c.site, d, on)
        except siteswitch.SwitchError as e:
            fail(e)
        con.print(f"[green]{'shown' if on else 'hidden'}[/]  {nd.title}  (hugo.toml)")
        if shutil.which("hugo"):
            ok, log = checks.hugo_build(c.site)
            con.print("[green]hugo build ok[/]" if ok else f"[red]hugo build failed[/]\n{escape(log[-1500:])}")
        con.print(f"[dim]live after: web publish (or commit and push hugo.toml) · undo: web site {d} {'off' if on else 'on'}[/]")
        return

    if section:
        nd = find(section)
        d = nd.data
        t = _site_table(f"{nd.id}  {nd.title}" + (f"  ·  {d['label_th']}" if d.get("label_th") else ""),
                        ("", dict(style="dim", no_wrap=True)), ("", dict(overflow="fold", ratio=1)))
        t.show_header = False
        t.add_row("url", d["url"])
        t.add_row("status", sitetree.status_words(nd) + ("" if d["menu"] or not d["dir"] else "  [dim](not in the menu)[/]"))
        t.add_row("contents", d["contents"])
        src = f"content/{d['dir']}" if d["dir"] else "content/_index"
        if d["generated"]:
            src = f"data/cv.json + static/cv/  ←  cv (mycv: {c.mycv})"
        t.add_row("source", src)
        sw = {"never": "off (hugo.toml)", "always": "on (hugo.toml)"}.get(d.get("switch") or "", "none (always shown)")
        t.add_row("switch", sw + ("" if not d["dir"] else f"   ·   web site {d['dir']} {'on' if d.get('switch') == 'never' else 'off'}"))
        if d["generated"]:
            t.add_row("cv data", f"updated {cvi['updated'] or '?'} · synced {_ago(cvi['mtime']) if cvi['mtime'] else 'never'}"
                      f" · PDFs: {', '.join(cvi['pdfs']) or 'none'}")
        t.add_row("languages", " ".join(nd.langs) or "—")
        if nd.children:
            names = [f"{k.id} {k.title}" for k in nd.children][:12]
            t.add_row("inside", " · ".join(names) + (" …" if len(nd.children) > 12 else ""))
        links = siteswitch.links_into(c.site, d["dir"]) if d["dir"] else []
        if links:
            t.add_row("linked from", ", ".join(links))
        con.print(t)
        con.print(f"  [dim]open: web {nd.id} · folder: web cd {nd.id}"
                  + (" · data: web cv web" if d["generated"] else "") + "[/]")
        return

    site_title = "website"
    m = re.search(r'^\s*title\s*=\s*"([^"]+)"', (c.site / "hugo.toml").read_text(encoding="utf-8"), flags=re.M)
    site_title = m.group(1) if m else site_title
    menu = [n for n in tree if n.kind == "site" and n.data["menu"]]
    count = lambda st: sum(n.data["status"] == st for n in menu)
    con.print(Rule(f"[bold]{escape(site_title)}[/] [dim]· site[/]", style="grey50", align="left"))
    parts = [f"[green]{count('live')} live[/]"] + [f"{count(k)} {w}" for k, w in
             (("preview", "preview only"), ("hidden", "hidden"), ("empty", "empty"), ("missing", "missing")) if count(k)]
    con.print(f"  [bold]{len(menu)}[/] in the menu (" + ", ".join(parts) + ")"
              + (f" · CV data synced {_ago(cvi['mtime'])}" if cvi["mtime"] else "") + "\n")
    t = _site_table("Sections", ("ID", dict(justify="right", style="bold cyan", no_wrap=True, min_width=3)),
                    ("section", dict(no_wrap=True)), ("url", dict(style="dim", no_wrap=True)),
                    ("status", dict(no_wrap=True)), ("contents", dict(overflow="fold", ratio=1, min_width=14)),
                    ("lang", dict(no_wrap=True)), ("updated", dict(style="dim", no_wrap=True, justify="right")))

    def row(n, indent=""):
        d = n.data
        label = f"{indent}{escape(n.title)}" + (f"\n{indent}[dim]{escape(d['label_th'])}[/]" if d.get("label_th") else "")
        st = sitetree.status_words(n)
        t.add_row(n.id, label, d["url"], st, escape(d["contents"]), _langs(n.langs), _ago(n.mtime) if n.mtime else "—")

    for n in tree:
        if n.kind == "site":
            row(n)
        elif n.kind == "group" and n.data.get("notmenu"):
            t.add_section()
            t.add_row("", "[dim]not in the menu[/]", "", "", "", "", "")
            for x in n.children:
                row(x)
    con.print(t)
    off = next((n for n in menu if n.data["dir"] == "cv"), None) or next(
        (n for n in menu if n.data["dir"] and n.data["status"] == "live" and n.data["dir"] not in ("notes", "about")), None)
    tips = [f"[cyan]web site {off.data['dir'] if off else 'notes'}[/] details"]
    if off:
        tips.append(f"[cyan]web site {off.data['dir']} off[/] hide")
    if menu:
        tips.append(f"[cyan]web {menu[0].id}[/] open")
    if any(n.data["generated"] for n in menu):
        tips.append("[cyan]web cv web[/] CV data")
    con.print("  [dim]try:[/] " + "[dim] · [/]".join(tips))


@app.command("cv", context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
             add_help_option=False, short_help="Run the cv tool (CV and publications) for this site")
def cv_(ctx: typer.Context):
    """Pass everything to the `cv` command of mycv, e.g. `web cv web` (sync CV data and PDFs into this site),
    `web cv add-pub …`. `web site cv` shows the CV section's state."""
    c = cfg()
    exe = shutil.which("cv")
    if not exe:
        fail(f"the cv command is not on PATH: cd {c.mycv} && lns deploy")
    rc = subprocess.run([exe, *ctx.args], env={**os.environ, "WEB_SITE": str(c.site)}).returncode
    if rc == 0 and ctx.args[:1] == ["web"]:
        con.print("[dim]web site cv · web site publications show the result[/]")
    raise typer.Exit(rc)


PUSH_GROUPS = (("content", ("content/",)), ("theme", ("themes/", "layouts/", "assets/", "i18n/")),
               ("web tool", ("tools/web/",)), ("settings", ("hugo.toml", ".github/", "config/")),
               ("CV data", ("data/cv.json", "static/cv/")), ("references", ("data/refs.json", "refs.bib")))


def _push_group(path: str) -> str:
    for name, prefixes in PUSH_GROUPS:
        if any(path == p or path.startswith(p) for p in prefixes):
            return name
    return "other"


MANUAL = [
    ("Every day", [
        ("web list", "what there is and what to do: topics, notes, ideas, inbox — each with an ID"),
        ("web 12 · web t1 · web i4", "open anything by its ID in vim (-c VS Code, -l th the Thai version)"),
        ("web", "the workspace: the whole site as a tree, vim keys (? inside for keys)"),
        ("web serve", "preview at localhost:1313, drafts included"),
        ("web push", "put all your changes on the live site (checks, builds, commits, pushes)"),
    ]),
    ("Write", [
        ("web new cosmology/friedmann", "new draft note (web new blog/my-post for a post)"),
        ("web add \"idea\" -T t1", "capture an idea into a topic's outline"),
        ("web expand p3", "idea → draft note (--ai: Claude writes a first draft)"),
        ("web grab <share link>", "save an AI Mode / Gemini chat to the private inbox (or Cmd+C, then web grab)"),
        ("web polish i1 -T t1", "inbox chat → draft note (uses Claude)"),
        ("web import", "copy a note from your Obsidian vault (the vault is never changed)"),
        ("web translate 3 --to th", "Thai version as a draft (uses Claude)"),
        ("web cite <DOI|arXiv>", "add a reference; cite it with {{< cite \"key\" >}}"),
    ]),
    ("Check and go live", [
        ("web check -b", "problems in pages + a full build"),
        ("web show 3", "make a draft page public (= web publish 3)"),
        ("web hide 1 2", "take pages off the live site, keep them as drafts"),
        ("web push", "send everything else: theme, hugo.toml, CV data, the web tool, …"),
        ("github.com/…/actions", "a green tick = the live site is updated (about 1 minute)"),
    ]),
    ("Organise", [
        ("web topic new optics", "new topic with an empty outline"),
        ("web outline t1 · web outline sync", "edit an outline · add notes missing from outlines"),
        ("web mv 3 t2 · web rename 3 new-slug", "move / rename; old URLs redirect, links are fixed"),
        ("web arrange t1", "group Unsorted ideas into sections"),
        ("web map", "graph of the whole site in the browser (--tree, --links, --suggest in the terminal)"),
    ]),
    ("The whole site", [
        ("web site", "every menu section with status and contents (IDs s1, s2 …)"),
        ("web site cv off · on", "hide / show a section (then web push)"),
        ("web cv web", "update CV + publication data from mycv (then web push)"),
        ("web cd 12", "jump to a folder (needs web.zsh)"),
    ]),
    ("When something is wrong", [
        ("web doctor", "which tools and folders are found"),
        ("web ids --fix", "give copied pages new IDs"),
        ("web <command> --help", "every option of a command; Tab completes everything"),
    ]),
]


@app.command("help", short_help="The manual by task: what to run for what")
def help_cmd():
    """A short manual: the commands you need, grouped by what you want to do."""
    t = _site_table("web · the manual", ("", dict(style="bold cyan", no_wrap=True)), ("", dict(overflow="fold", ratio=1)))
    t.show_header = False
    for i, (title, rows) in enumerate(MANUAL):
        if i:
            t.add_section()
        t.add_row(f"[bold]{title}[/]", "")
        for cmd, what in rows:
            t.add_row("  " + escape(cmd), escape(what))
    con.print(t)
    con.print("  [dim]how to write a page: the blog post \"How to write a page in Markdown\" · full guide: tools/web/README.md[/]")
    con.print("  [dim]commands marked (uses Claude) ask before spending tokens; everything else runs on your Mac[/]")


@app.command("push", short_help="Put all your changes on the live site (check, build, commit, push)")
def push_cmd(message: Optional[str] = typer.Option(None, "--message", "-m", help="commit message (default: made from the changes)"),
             yes: bool = typer.Option(False, "--yes", "-y", help="no question (still refuses on errors)"),
             no_build: bool = typer.Option(False, "--no-build", help="skip the production build check (not recommended)")):
    """Everything you changed — pages, theme, hugo.toml, CV data, the web tool — goes to GitHub, which
    rebuilds the live site. Drafts stay private. Refuses if a page holds private data, if a public page has
    errors, or if the same build GitHub runs would fail. To make a draft public use `web show <ID>`."""
    c = cfg()
    try:
        git.run(c.site, "rev-parse", "--is-inside-work-tree")
    except git.GitError:
        fail(f"{c.site} is not a git repository")
    status = [l for l in git.run(c.site, "status", "--porcelain", "-uall").splitlines() if l.strip()]
    files = [l[3:].split(" -> ")[-1].strip('"') for l in status]
    ahead = git.run(c.site, "rev-list", "--count", "@{u}..HEAD", check=False).strip()
    ahead = int(ahead) if ahead.isdigit() else 0
    if not files and not ahead:
        con.print("nothing to send: the live site already has everything you committed")
        return
    groups: dict[str, list[str]] = {}
    for f in files:
        groups.setdefault(_push_group(f), []).append(f)
    t = _site_table("Changes to send", ("", dict(style="bold", no_wrap=True)), ("files", dict(overflow="fold", ratio=1)))
    t.show_header = False
    for name, _ in PUSH_GROUPS + (("other", ()),):
        fs = groups.get(name, [])
        if fs:
            shown = ", ".join(fs[:6]) + (f" … (+{len(fs) - 6})" if len(fs) > 6 else "")
            t.add_row(f"{name} ({len(fs)})", escape(shown))
    if ahead:
        t.add_row("commits", f"{ahead} committed but not pushed yet")
    con.print(t)
    # 1) private data and errors on public pages
    problems = []
    for i in checks.check(c.site):
        if i.level != "error":
            continue
        private = "phone" in i.msg or "raw chats" in i.msg
        try:
            draft = bool(fm.read(i.path)[0].get("draft"))
        except Exception:  # noqa: BLE001
            draft = False
        if private or not draft:
            problems.append(i)
    if problems:
        for i in problems:
            err.print(f"[red]error[/]  {rel(c, i.path)}: {escape(i.msg)}")
        fail("fix these first (web check shows them); nothing was sent")
    drafts = [pg for pg in content.pages(c.content) if pg.draft and any(f.startswith(pg.bundle.relative_to(c.site).as_posix() + "/") for f in files)]
    if drafts:
        con.print(f"[dim]{len(drafts)} changed draft page(s) go to GitHub but stay off the live site (web show <ID> makes them public)[/]")
    # 2) the build GitHub will run
    if not no_build:
        con.print("[dim]building the site the way GitHub will …[/]")
        ok, log = checks.hugo_build(c.site, production=True)
        if not ok:
            err.print(escape(log[-1500:]))
            fail("the live build would fail with these changes: nothing was sent")
        con.print("[green]build ok[/]")
    if not message:
        parts = [f"{name}" for name, _ in PUSH_GROUPS + (("other", ()),) if groups.get(name)]
        message = "update: " + ", ".join(parts) if parts else "update"
    if not yes and not typer.confirm(f"Send {len(files)} changed file(s){f' and {ahead} commit(s)' if ahead else ''} "
                                     f"to the live site as \"{message}\"?", default=False):
        raise typer.Exit(1)
    try:
        if files:
            git.run(c.site, "add", "-A")
            git.run(c.site, "commit", "-m", message)
            con.print(f"[green]committed[/]  {git.run(c.site, 'rev-parse', '--short', 'HEAD').strip()}  {escape(message)}")
        con.print(f"[green]{git.push(c.site)}[/]")
    except git.GitError as e:
        fail(str(e))
    repo = git.remote_repo(c.site)
    if repo:
        con.print(f"live in about a minute · progress: https://github.com/{repo}/actions")


@app.command("hide", short_help="Make pages private (draft): off the live site")
def hide(pages: List[str] = typer.Argument(..., help="pages to hide: IDs or slugs, e.g. 1 2", autocompletion=complete.pages),
         yes: bool = typer.Option(False, "--yes", "-y", help="no questions"),
         push: Optional[bool] = typer.Option(None, "--push/--no-push", help="push after committing (default from config)")):
    """Take pages off the live site but keep them: sets `draft: true` in every language, so only `web serve`
    shows them. Public pages that link to them show the link text without a link. `web show` brings them back."""
    c = cfg()
    bundles = []
    for ref in pages:
        b = _note_bundle(c, ref)
        if b not in bundles:
            bundles.append(b)
    changed, already = [], []
    for b in bundles:
        files = sorted(b.glob("index.*.md"))
        live = [f for f in files if not fm.read(f)[0].get("draft")]
        title = str(fm.read(files[0])[0].get("title") or b.name) if files else b.name
        (changed if live else already).append((b, title, live))
    for b, title, _ in already:
        con.print(f"[dim]already private[/]  {escape(title)}")
    if not changed:
        return
    slugs = content.slug_index(c.content)
    names = {b.name for b, _, _ in changed}
    linking = sorted({rel(c, pg.path) for pg in content.pages(c.content) if not pg.draft
                      and pg.bundle not in [b for b, _, _ in changed]
                      and any(t.strip("/") in names for t in checks.WIKI_RE.findall(checks.strip_code(pg.body)))
                      | any(t in names for t, _ in checks.MDLINK_RE.findall(checks.strip_code(pg.body)))})
    for b, title, live in changed:
        con.print(f"[bold]hide[/]  {escape(title)}  ({', '.join(f.name for f in live)})")
    for f in linking:
        err.print(f"[yellow]note[/]  {f} links to it: shown as plain text while it is private")
    do_push = c.push if push is None else push
    if not yes and not typer.confirm(f"Make {len(changed)} page(s) private, commit{' and push' if do_push else ''}?", default=False):
        raise typer.Exit(1)
    paths = []
    for b, _, live in changed:
        for f in live:
            meta, body = fm.read(f)
            meta["draft"] = True
            fm.write(f, meta, body)
        paths.append(b)
    msg = "hide: " + ", ".join(t for _, t, _ in changed)
    try:
        sha = git.commit(c.site, paths, msg)
        con.print(f"[green]committed[/]  {sha or '(nothing new)'}  {escape(msg)}")
        if do_push and sha:
            con.print(f"[green]{git.push(c.site)}[/]  live site updates in about a minute")
    except git.GitError as e:
        fail(f"{e}\nthe pages are private in your files; commit and push them yourself")


@app.command("show", short_help="Make pages public: check, build, publish")
def show(pages: List[str] = typer.Argument(..., help="pages to show: IDs or slugs, e.g. 1 2", autocompletion=complete.drafts),
         yes: bool = typer.Option(False, "--yes", "-y", help="no questions (still refuses on errors)"),
         push: Optional[bool] = typer.Option(None, "--push/--no-push", help="push after committing (default from config)")):
    """Put private (draft) pages on the live site: the same as `web publish <IDs>`."""
    publish(pages, yes=yes, push=push, preview=False)


@app.command(short_help="Check that web's tools are installed")
def doctor():
    """Check that every tool web uses is installed and configured."""
    c = config.load()
    t = Table(show_header=True, title="web doctor", title_justify="left")
    t.add_column("item"); t.add_column("status"); t.add_column("note")
    want = (c.site / ".hugo-version").read_text().strip() if (c.site / ".hugo-version").exists() else ""

    def row(name, ok, note=""):
        t.add_row(name, "[green]ok[/]" if ok else "[red]missing[/]", note)

    hv = ""
    if shutil.which("hugo"):
        hv = subprocess.run(["hugo", "version"], capture_output=True, text=True).stdout
    m = re.search(r"v(\d+\.\d+\.\d+)", hv)
    have = m.group(1) if m else ""
    t.add_row("hugo", "[green]ok[/]" if have and have == want else ("[yellow]differs[/]" if have else "[red]missing[/]"),
              f"have {have or '—'}, site pins {want} (brew upgrade hugo)")
    for name, note in (("git", ""), ("uv", "runs web"), ("claude", "web polish / translate"), ("gh", "web attach"),
                       ("npx", "local search index (optional)"), ("fzf", "web edit picker (optional)"),
                       ("osascript", "web grab: rich clipboard (macOS)")):
        row(name, bool(shutil.which(name)), note)
    row("site", (c.site / "hugo.toml").exists(), str(c.site))
    row("inbox", c.inbox.exists(), f"{c.inbox}{'' if c.inbox.exists() else ' (created on first web grab)'}")
    inside = str(c.inbox.resolve()).startswith(str(c.site.resolve()))
    t.add_row("inbox is private", "[red]NO[/]" if inside else "[green]ok[/]", "must be outside the site repo")
    row("config", config.config_path().exists(), f"{config.config_path()} (optional)")
    for mod, note in (("textual", "web (workspace TUI)"), ("playwright", "web grab <share link>")):
        try:
            __import__(mod)
            row(mod, True, note)
        except ImportError:
            row(mod, False, f"{note}: run web through its launcher (uv installs it)")
    pw_dir = Path.home() / ("Library/Caches/ms-playwright" if sys.platform == "darwin" else ".cache/ms-playwright")
    chrome = Path("/Applications/Google Chrome.app").exists() or bool(shutil.which("google-chrome"))
    t.add_row("browser for links", "[green]ok[/]" if chrome or pw_dir.exists() else "[yellow]none[/]",
              "Google Chrome" if chrome else ("Playwright Chromium" if pw_dir.exists() else
              "install Chrome, or: uvx playwright install chromium"))
    row("vault", bool(c.vault and c.vault.is_dir()), f"{c.vault} (web import; only read)")
    row("cv", bool(shutil.which("cv")), f"web cv · CV + publications ({c.mycv})")
    row("ready folder", bool(c.ready and c.ready.is_dir()), f"{c.ready} (offered first by web import)")
    con.print(t)


# ------------------------------------------------------------------ `web <ref>`: open by ID or name

def _route(argv: list) -> list:
    """`web 12` → `web open 12`. Commands and options always win over page names."""
    if os.environ.get("_WEB_COMPLETE") or len(argv) < 2 or argv[1].startswith("-"):
        return argv
    names = set(typer.main.get_command(app).commands)
    if argv[1] in names:
        return argv
    if not ids.parse(argv[1]):
        import difflib
        close = difflib.get_close_matches(argv[1], sorted(names), n=1, cutoff=0.75)
        if close and not ids.resolve(None, argv[1]):
            err.print(f"no page or command {argv[1]!r}: did you mean [bold]web {close[0]}[/]?")
            raise SystemExit(2)
    return [argv[0], "open"] + argv[1:]


def main(argv: Optional[list] = None) -> None:
    sys.argv = _route(list(sys.argv if argv is None else argv))
    app(prog_name="web")
