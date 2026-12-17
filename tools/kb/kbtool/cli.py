"""`kb` command line.

write    : new, edit, serve, list
capture  : grab, polish, translate
refs     : cite, attach
release  : check, publish
setup    : doctor
"""
from __future__ import annotations

import hashlib
import json
import re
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

from . import ai, check as checks, clip, complete, config, content, convert, fm, git

app = typer.Typer(add_completion=True, no_args_is_help=True, rich_markup_mode="rich",
                  help="kb: AI study chats → checked notes on your website.  "
                       "Flow: [bold]kb grab[/] → [bold]kb polish[/] → edit → [bold]kb publish[/]")
con = Console()
err = Console(stderr=True)
LANG_NAME = {"en": "English", "th": "Thai"}


def cfg() -> config.Config:
    c = config.load()
    if not (c.site / "hugo.toml").exists():
        fail(f"no Hugo site at {c.site} (set `site` in {config.config_path()} or $KB_SITE)")
    return c


def fail(msg: str, code: int = 1):
    err.print(f"[red]{escape(str(msg))}[/red]")
    raise typer.Exit(code)


def rel(c: config.Config, p: Path) -> str:
    try:
        return str(p.relative_to(c.site))
    except ValueError:
        return str(p)


def ask(question: str, default: str = "") -> str:
    return typer.prompt(question, default=default, show_default=bool(default))


def _ensure_topic(c: config.Config, topic: str, lang: str) -> None:
    tdir = c.content / "notes" / topic
    if any(tdir.glob("_index.*.md")):
        return
    title = ask(f"New topic '{topic}': its title in {LANG_NAME.get(lang, lang)}", topic.replace("-", " ").title())
    fm.write(tdir / f"_index.{lang}.md", fm.new_map(title=title), "")
    con.print(f"[green]topic[/]  {rel(c, tdir / f'_index.{lang}.md')}")


def _resolve_page(c: config.Config, ref: str) -> Path:
    """A path to an .md file or bundle folder, or a slug like 'friedmann' / 'cosmology/friedmann'."""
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


def _open_editor(c: config.Config, path: Path) -> None:
    import shlex
    cmd = shlex.split(c.editor) + [str(path)]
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
        edit_: bool = typer.Option(True, "--edit/--no-edit", help="open it in your editor")):
    """Create a new draft note (or blog post) with the right front matter."""
    c = cfg()
    lang = lang or c.lang
    parts = [p for p in where.strip("/").split("/") if p]
    if parts and parts[0] == "notes":
        parts = parts[1:]
    if parts and parts[0] == "blog":
        if len(parts) != 2:
            fail("blog posts: kb new blog/<slug>")
        slug = parts[1]
        bundle = c.content / "blog" / str(datetime.now().year) / slug
        meta = fm.new_map(title=title or slug.replace("-", " ").capitalize(), date=content.now_iso(),
                          tags=[], summary="", draft=True)
    else:
        if len(parts) != 2:
            fail("notes: kb new <topic>/<slug>   e.g. kb new cosmology/friedmann-equations")
        topic, slug = parts
        if not content.SLUG_RE.match(topic):
            fail(f"topic {topic!r} must be ASCII kebab-case")
        _ensure_topic(c, topic, lang)
        bundle = c.content / "notes" / topic / slug
        meta = fm.new_map(title=title or slug.replace("-", " ").capitalize(), date=content.now_iso(),
                          topic=topic, tags=[], summary="", math=True, draft=True, source="own",
                          ai_assisted=False)
    if not content.SLUG_RE.match(slug):
        fail(f"slug {slug!r} must be ASCII kebab-case: it becomes the URL")
    path = bundle / f"index.{lang}.md"
    if path.exists():
        fail(f"{rel(c, path)} already exists (kb edit {slug})")
    fm.write(path, meta, "\n")
    con.print(f"[green]new[/]  {rel(c, path)}  (draft)")
    if edit_:
        _open_editor(c, path)


@app.command(short_help="Find a page and open it in the editor")
def edit(query: Optional[str] = typer.Argument(None, help="part of a title, slug or path", autocompletion=complete.pages)):
    """Find a page and open it in your editor (fzf if installed)."""
    c = cfg()
    pages = content.pages(c.content, include_sections=True)
    if query:
        q = query.lower()
        pages = [p for p in pages if q in p.title.lower() or q in str(p.rel).lower()]
    if not pages:
        fail("nothing matches")
    if len(pages) > 1 and shutil.which("fzf"):
        lines = "\n".join(f"{p.rel}\t{p.title}{'  [draft]' if p.draft else ''}" for p in pages)
        r = subprocess.run(["fzf", "--delimiter", "\t", "--with-nth", "2,1", "--prompt", "edit> "],
                           input=lines, capture_output=True, text=True)
        if r.returncode != 0 or not r.stdout.strip():
            raise typer.Exit(0)
        path = c.content / r.stdout.split("\t")[0]
    else:
        path = _pick(c, [p.path for p in pages])
    _open_editor(c, path)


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


@app.command("list", short_help="Inbox items and drafts, with status")
def list_(all_: bool = typer.Option(False, "--all", "-a", help="also list published pages")):
    """Inbox items and draft pages, with what each still needs."""
    c = cfg()
    t = Table(title="Inbox (private)", show_lines=False, title_justify="left")
    t.add_column("raw file"); t.add_column("captured"); t.add_column("status")
    for p in sorted(c.inbox.glob("*.raw.md")) if c.inbox.exists() else []:
        try:
            meta, _ = fm.read(p)
        except fm.FrontMatterError:
            meta = {}
        status = f"polished → {meta['polished_to']}" if meta.get("polished_to") else "[yellow]raw[/]"
        t.add_row(p.name, str(meta.get("captured", ""))[:16], status)
    con.print(t)
    slugs = content.slug_index(c.content)
    refs = content.ref_keys(c.site)
    t2 = Table(title="Pages" if all_ else "Drafts", title_justify="left")
    t2.add_column("page"); t2.add_column("title"); t2.add_column("status")
    for pg in content.pages(c.content):
        if not pg.draft and not all_:
            continue
        issues = checks.check_page(pg, slugs, refs, publishing=True)
        errs = [i.msg for i in issues if i.level == "error"]
        if not pg.draft:
            status = "[green]published[/]"
        elif any("[!CHECK]" in m for m in errs):
            status = "[yellow]has CHECKs[/]"
        elif errs:
            status = f"[red]{len(errs)} problem(s)[/]"
        else:
            status = "[green]ready[/]"
        t2.add_row(str(pg.rel), pg.title[:50], status)
    con.print(t2)


# ------------------------------------------------------------------ capture

def _inbox(c: config.Config) -> Path:
    c.inbox.mkdir(parents=True, exist_ok=True)
    return c.inbox


@app.command(short_help="Save the copied chat to the inbox")
def grab(source: str = typer.Option("gemini", "--source", "-s", help="gemini | ai-mode | other", autocompletion=complete.sources),
         title: Optional[str] = typer.Option(None, "--title", "-t", help="title (default: made from the chat or slug)"),
         slug: Optional[str] = typer.Option(None, "--slug", help="URL name (default: from the title)"),
         from_: Optional[Path] = typer.Option(None, "--from", "-f", help="read a saved .html/.md/.txt instead of the clipboard"),
         force: bool = typer.Option(False, "--force", help="save even if the same chat was grabbed before")):
    """Save the copied chat (Cmd+C in the browser) to the private inbox as Markdown with LaTeX."""
    c = cfg()
    html = None
    if from_:
        raw = from_.expanduser().read_text(encoding="utf-8")
        html = raw if from_.suffix.lower() in (".html", ".htm") or raw.lstrip().startswith("<") else None
        res = convert.html_to_markdown(html) if html else convert.text_to_markdown(raw)
    else:
        html = clip.html()
        if html:
            res = convert.html_to_markdown(html)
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
    meta = fm.new_map(title=title, source=source, captured=content.now_iso(), hash=digest,
                      math=res.math, turns=res.turns)
    fm.write(inbox / f"{stem}.raw.md", meta, "\n" + res.markdown)
    if html:
        (inbox / f"{stem}.raw.html").write_text(html, encoding="utf-8")
    con.print(f"[green]saved[/]  {inbox / (stem + '.raw.md')}")
    con.print(f"       {res.math} formula(s), {len(res.markdown.split())} words"
              + (f", {res.turns} question(s)" if res.turns else ""))
    if res.suspect_lines:
        err.print("[yellow]warn[/]  these lines contain math symbols outside $...$ (maybe flattened):")
        for l in res.suspect_lines[:5]:
            err.print(f"       {escape(l[:110])}")
    con.print(f"next:  kb polish {stem} --topic <topic>")


def _raw_file(c: config.Config, ref: str) -> Path:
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
        fail(f"no inbox file matches {ref!r} (kb list)")
    return _pick(c, hits)


def _compose(c, doc: str, base: dict) -> tuple[dict, str]:
    """Merge the model's front matter (title, summary, tags) into kb's own fields."""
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


@app.command(short_help="AI draft of a note from an inbox chat")
def polish(raw: str = typer.Argument(..., help="inbox file (name, part of it, or path)", autocompletion=complete.inbox),
           topic: str = typer.Option(..., "--topic", "-T", help="topic folder under content/notes/", autocompletion=complete.topics),
           lang: Optional[str] = typer.Option(None, "--lang", "-l", help="en | th (default from config)", autocompletion=complete.langs),
           slug: Optional[str] = typer.Option(None, "--slug", help="URL name (default: from the title)")):
    """AI first draft of a note from an inbox chat (claude -p + acad-writer). You then check it."""
    c = cfg()
    lang = lang or c.lang
    src = _raw_file(c, raw)
    rmeta, rbody = fm.read(src)
    if not content.SLUG_RE.match(topic):
        fail(f"topic {topic!r} must be ASCII kebab-case")
    existing = "\n".join(f"  - {pg.slug} — {pg.title}" for pg in content.pages(c.content, ("notes",))) or "  (none yet)"
    prompt = ai.prompt("polish", lang_name=LANG_NAME.get(lang, lang), topic=topic, existing=existing, raw=rbody.strip())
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
    if path.exists():
        path = path.with_name(f"index.{lang}.polish-new.md")
        err.print(f"[yellow]note[/]  the note already exists and may hold your edits: wrote {rel(c, path)} "
                  f"beside it; merge by hand")
    fm.write(path, meta, "\n" + body.lstrip("\n"))
    rmeta["polished_to"] = rel(c, path)
    fm.write(src, rmeta, rbody)
    n_check = len(re.findall(r"^>\s*\[!CHECK\]", body, flags=re.M | re.I))
    con.print(f"[green]draft[/]  {rel(c, path)}   ({n_check} [!CHECK] block(s) to verify)")
    con.print("next:  read and fix it (kb edit), remove CHECK blocks once verified, then kb publish")


@app.command(short_help="AI translation of a note (en/th)")
def translate(page: str = typer.Argument(..., help="slug or path of the note", autocompletion=complete.pages),
              to: str = typer.Option(..., "--to", help="en | th", autocompletion=complete.langs)):
    """AI translation of a note into the other language, as a draft paired by translationKey."""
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

def _fetch(url: str, accept: str) -> str:
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "kb/0.1 (mailto:chakkrit_kae@g.cmru.ac.th)"})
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
                            "--notes", "Teaching files linked from the website (uploaded by kb attach)."],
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
        fail(f"{e} error(s): fix them, then run kb publish again")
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


@app.command(short_help="Check that kb's tools are installed")
def doctor():
    """Check that every tool kb uses is installed and configured."""
    c = config.load()
    t = Table(show_header=True, title="kb doctor", title_justify="left")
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
    for name, note in (("git", ""), ("uv", "runs kb"), ("claude", "kb polish / translate"), ("gh", "kb attach"),
                       ("npx", "local search index (optional)"), ("fzf", "kb edit picker (optional)"),
                       ("osascript", "kb grab: rich clipboard (macOS)")):
        row(name, bool(shutil.which(name)), note)
    row("site", (c.site / "hugo.toml").exists(), str(c.site))
    row("inbox", c.inbox.exists(), f"{c.inbox}{'' if c.inbox.exists() else ' (created on first kb grab)'}")
    inside = str(c.inbox.resolve()).startswith(str(c.site.resolve()))
    t.add_row("inbox is private", "[red]NO[/]" if inside else "[green]ok[/]", "must be outside the site repo")
    row("config", config.config_path().exists(), f"{config.config_path()} (optional)")
    con.print(t)
