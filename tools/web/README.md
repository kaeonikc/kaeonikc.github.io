# web — your website from the terminal

```
            ┌─ web            workspace: topics → sections → notes (vim keys)
structure ──┼─ web topic/add/outline/expand/mv/rename/arrange
            └─ web map        graph of the whole site (browser) · --tree · --links · --suggest
content ──── share link / Cmd+C ─▶ web grab ─▶ inbox (private) ─▶ web polish (Claude) or write ─▶ web publish
             Obsidian vault ─────▶ web import (vault only read) ─▶ draft note
```

Local first: everything runs on your Mac with Python, Hugo and a local browser. Only commands marked
**(Claude)** call Claude (they show a token estimate and ask first; `-y` skips the question).

## Install (once)

```bash
cd ~/myUniverse/workflow/30_Content_House/personal-website/site/tools/web
lns deploy                       # puts `web` on your PATH (runs through uv; no venv to manage)
uvx playwright install chromium  # only if Google Chrome is not installed (for `web grab <link>`)
cp config.example.toml ~/.config/web/config.toml   # optional: change editor, vault, inbox …
web doctor                       # shows what is installed
```

Tab completion (zsh): in `~/.zshrc` after `compinit`:
`source "$HOME/myUniverse/workflow/30_Content_House/personal-website/site/tools/web/web.zsh"`.
`web <Tab>` shows the commands in groups (workspace · structure · content · publish) with a hint each; after a command, Tab offers topics, pages, drafts, inbox chats, unwritten ideas (`expand`), sections (`add -T … -s`), vault notes with ★ ready first (`import`) and a share link on the clipboard (`grab`).
An old `~/.config/kb/config.toml` and an existing `kb-inbox` folder keep working.

## Daily workflow

`web help` prints this as a table in the terminal.

| You want to… | Run |
|---|---|
| see what there is and what is left to do | `web list` (every row has an ID) |
| open something | `web 12` · `web t1` (topic outline) · `web i4` (inbox chat) — `-c` VS Code, `-l th` Thai |
| browse the whole site as a tree | `web` (the workspace; `?` for keys) |
| write a new note / post | `web new cosmology/friedmann` · `web new blog/my-post` |
| capture an idea, then write it | `web add "idea" -T t1` → `web expand p3` |
| turn an AI chat into a note | `web grab <share link>` → `web polish i1 -T t1` (uses Claude) |
| see it as it will look | `web serve` (drafts included) |
| check | `web check -b` |
| make a draft public | `web show 3` |
| put every change on the live site | `web push` |

How to write a page (front matter, links, equations, boxes, citations): the blog post
*How to write a page in Markdown* (`content/blog/2026/writing-in-markdown/`).

## Publishing: what goes live, and how

| Command | Sends | Notes |
|---|---|---|
| `web show 3` (= `web publish 3`) | that page: `draft: false`, commit, push | for drafts you want public |
| `web hide 1 2` | those pages as drafts: commit, push | takes them off the live site, keeps the files |
| `web push` | **everything** you changed: pages, theme, `hugo.toml`, CV data, the web tool | lists the changes, blocks private data (raw chats, phone numbers) in any page, refuses if a public page has errors, runs the same build as GitHub, then commits and pushes |
| `web site cv off` / `web cv web` | change files only | follow with `web push` |

GitHub rebuilds the site after every push (about a minute; a green tick under *Actions*). Drafts are sent to
GitHub too but never appear on the live site. A public page that links to a draft shows that link as plain text
there (`web check` warns about it).

## The whole site: `web site`

`web site` shows the website as visitors see it: Home, every menu item in menu order, then pages not in the
menu (search, style guide), each with an ID (`s1`, `s2` …), URL, status, contents, languages and last change.

| Command | Use |
|---|---|
| `web site` | all sections: ● live · ○ preview only (draft) · – hidden · · empty · ✗ menu item without a folder |
| `web site cv` (or `s8`) | one section: source, switch, CV data, what links to it, what is inside |
| `web site teaching off` / `on` | hide / show a section: its menu item, pages, sitemap and search. Edits only its switch in `hugo.toml` (a `[[cascade]]` block, like the CV switch), shows the diff, asks first, checks the build. Live after `web publish` |
| `web s2` · `web cd s2` | open the section page · go to its folder (CV and Publications: the mycv folder / `cv.yaml`) |
| `web cv …` | run the `cv` tool for this site: `web cv web` (sync CV data + PDFs), `web cv add-pub …`; Tab asks `cv` itself |

Publications and CV are built from `data/cv.json` + `static/cv/`, which the `cv` tool (mycv) writes; set its folder
with `mycv = "…"` in the config. In the workspace the tree follows the menu (Notes holds the topics) and `v` shows
or hides the section under the cursor.

## IDs: `web <ID>` opens anything

Everything gets a short ID that never changes (not when a note moves, is renamed or translated):

| ID | What | `web <ID>` opens | `web cd <ID>` goes to |
|---|---|---|---|
| `12` | page (note, post, teaching, project) | its `index.<lang>.md` (`-l th` the Thai one) | the page folder |
| `t3` | topic | its outline (`_index`) | the topic folder |
| `i4` | inbox chat (private) | the `.raw.md` | the inbox |
| `p5` | unwritten outline idea | the outline, at that line | the topic folder |
| `v6` | Obsidian vault note | the note, read-only in vim | its vault folder |

```bash
web list            # topics, drafts, ideas and inbox with IDs   (-a: + published, --vault: vault notes, t3: one topic)
web 12              # open page 12 in vim   (-c: VS Code, -p: just print the path)
web friedmann       # names work too: ID → slug/topic/chat name → part of a title (Thai too) → picker if several
web cd t3           # jump to the folder (needs web.zsh sourced)
web polish i4 -T t3 · web expand p5 · web import v6 · web publish 12 · web mv 12 t2
```

Commands always win over names (`web open map` for a page called "map"); `web pubish` says "did you mean web publish?".
Pages, topics and chats keep their ID in front matter (`id: 12`, added under `title`, only ever added); ideas and
vault notes are listed in a private registry, `~/.local/share/web/ids.json`, so outlines and the vault stay untouched.
An expanded idea's ID leads to the page it became. IDs are never reused; `web ids` gives IDs to everything and checks for
duplicates (a copied page folder; `web ids --fix` renumbers the copy). The first `web list` adds `id:` to every page:
commit those once. In the workspace, `:` jumps to an ID.

## The workspace: `web`

`web` alone opens a tree of the site: **Notes** (topic → outline sections → items) · Writing · Teaching · Projects,
with a preview pane. ● published ✎ draft ○ idea (not written yet) ✗ link to a missing note.

| Keys | Action |
|---|---|
| `j k` · `h l` · `g G` | move · collapse / expand · top / bottom |
| `o O` | new idea below / above |
| `dd` then `p P` | move an item (and its sub-items) below / above the cursor, across topics too; `Esc` cancels |
| `r` | rename the idea, section or note title |
| `e E` | edit in vim / VS Code |
| `x` · `X` | idea → draft note · with a Claude first draft |
| `a` · `t` · `s` | capture into Unsorted · new topic · new section |
| `:` · `m` · `/ n` · `u` · `?` · `q` | go to ID · map in browser · search · undo outline change · help · quit |

## Structure

Each topic's outline is the `_index.<lang>.md` of `content/notes/<topic>/`: headings are sections, list items are
notes (`[[slug]]`) or ideas (plain text). Ideas are hidden on the live site and shown greyed in `web serve`.

| Command | Use |
|---|---|
| `web topic new <slug> [-t title] [--ai]` · `web topic list` | new topic with an empty outline (or a Claude outline) |
| `web add "idea" -T <topic> [-s section]` | quick capture into the outline (default: Unsorted) |
| `web outline <topic>` · `web outline sync [topic]` | edit the outline · add notes missing from it, report dead links |
| `web expand "idea" [--ai] [--slug s]` | turn an idea into a draft note; the outline item becomes `[[slug]]` |
| `web mv <note> <topic>` · `web mv <topic> <new>` | move; old URL becomes an alias; `[[links]]` rewritten |
| `web rename <note> <new-slug>` | new URL, old one redirects |
| `web arrange <topic> [--ai]` | group Unsorted items into sections (local word similarity, or Claude); shows a diff, asks first |
| `web map` | the whole site as a radial graph in your browser: Home → menu sections → topics → notes → ideas, dashed curves for links between notes; hover, search (title or ID), click opens it in `web serve`. `--tree` / `--links` / `--suggest [topic]` for text views; `--no-ideas` |

The `/map/` page is **private**: built only in preview (`web serve`), never on the live site.

## Content

| Command | Use |
|---|---|
| `web grab <share link>` | AI Mode / Gemini share link → opened in a local browser → `## Q`/`## A` Markdown with LaTeX in the inbox; formulas checked with KaTeX. A link on the clipboard works too (`web grab` alone). `--headed` shows the window (needed once if Google asks for a human check) |
| `web grab` | the copied chat (Cmd+C) instead; `-f page.html` re-reads a saved page |
| `web import [note] -T <topic>` | Obsidian note → draft: links, images, callouts, tags converted; comments, block ids, Dataview removed. fzf picker, `03_Ready_to_Publish` first (★). The vault is never changed |
| `web polish <inbox item> -T <topic>` (Claude) | Claude draft from a grabbed chat (never overwrites your note: writes `.polish-new.md`) |
| `web translate <slug> --to th` (Claude) | Claude translation as a draft |
| `web new <topic>/<slug>` · `web edit [text]` · `web serve` · `web list` | write by hand · open a page · preview with drafts · everything with its ID (`--drafts`, `--ideas`, `--inbox`, `--vault`, `t1`) |
| `web cite <DOI\|arXiv:id>` · `web attach <file>` | reference → `refs.bib` · big file → GitHub release link |
| `web check [-b]` · `web publish [ID…]` · `web push` · `web doctor` · `web help` | checks · make drafts public · send all changes · tools and paths · the manual |
| `web hide 1 2` · `web show 1 2` | make pages private (draft, off the live site; commit + push) · public again (= `web publish`). Public pages linking to a private one show plain text there |

Editor: vim (or `editor =` in the config / `$EDITOR`); `--code` opens VS Code for one run.

## Rules it enforces

- Raw chats never enter the repo (the inbox is outside it; `check` fails on inbox paths, `.raw.md`, phone numbers).
- Your edits are never overwritten (`polish` writes `.polish-new.md`; `new`, `expand`, `import`, `translate` refuse to replace a page).
- Outline saves refuse if the file changed on disk since it was read.
- After `web grab <link>`, delete the public share link in AI Mode / Gemini (Share → manage links).

## Development

```bash
cd tools/web && uv run --with pytest --with typer --with rich --with ruamel.yaml --with markdownify \
  --with beautifulsoup4 --with textual pytest -q
```
Tests use a throwaway site, vault and inbox, a fake AI command and a temporary git remote; never the real site.
Agents for changing this tool: `.claude/agents/web-{architect,builder,tester,reviewer}.md`.
