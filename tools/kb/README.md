# kb — AI study chats → checked notes on the website

```
Gemini / AI Mode ──Cmd+C──▶ kb grab ──▶ inbox (private) ──kb polish──▶ draft note ──you check──▶ kb publish ──▶ live site
```

## Install (once)

```bash
cd ~/myUniverse/workflow/30_Content_House/personal-website/site/tools/kb
lns deploy                       # puts `kb` on your PATH (the script runs through uv; no venv to manage)
cp config.example.toml ~/.config/kb/config.toml   # optional: only if you want to change a default
kb doctor                        # shows what is installed
```

**Tab completion (zsh):** add this line to `~/.zshrc` after `compinit`, then open a new terminal:

```bash
source "$HOME/myUniverse/workflow/30_Content_House/personal-website/site/tools/kb/kb.zsh"
```

`kb <Tab>` lists the commands with a hint each; `kb polish <Tab>` the inbox, `--topic <Tab>` your topics, `kb publish <Tab>` the drafts, `kb edit <Tab>` the pages, `kb <command> -<Tab>` the options. The choices come from `kbtool/complete.py`.

Needs: `uv`, `hugo`, `git`; `claude` (Claude Code) for polish/translate; `gh` for attach; `fzf` optional.

## Daily use

| Step | Command | What happens |
|---|---|---|
| 1. Capture | select the answer (or the whole chat) in the browser, **Cmd+C**, then `kb grab` | Reads the rich clipboard, recovers LaTeX from the rendered math, drops buttons/citation chips, keeps `## Q` / `## A` turns. Saves `inbox/<date>-<slug>.raw.md` (+ `.raw.html`). Warns about lines whose math looks flattened |
| 2. Draft | `kb polish <name> --topic cosmology [--lang th]` | Claude (acad-writer + humanizer) writes a structured note with `\label`/`\eqref`, academic blocks and `> [!CHECK]` boxes for anything to verify. Saved as a **draft** in `content/notes/<topic>/<slug>/` |
| 3. Check | `kb edit <slug>`, `kb serve` | Fix the text; delete each `[!CHECK]` once verified; preview at localhost:1313 |
| 4. Publish | `kb publish` (choose from drafts) or `kb publish <slug>` | check → Hugo build → asks "you checked the AI content?" → sets `draft: false`, `verified`, `lastmod` → commit → push → live in ~1 min |

## All commands

| Command | Use |
|---|---|
| `kb new <topic>/<slug> [-l th]` · `kb new blog/<slug>` | Empty draft with the right front matter (asks for a topic title if the topic is new) |
| `kb edit [text]` | Pick a page (fzf if installed) and open it in your editor |
| `kb serve` | `hugo server -D` + open the browser |
| `kb list [-a]` | Inbox items (raw / polished) and drafts with their status (ready, has CHECKs, problems) |
| `kb grab [-s gemini\|ai-mode] [-t title] [--slug s] [-f file]` | Capture (see above). `-f chat.html` re-converts a saved page or `.raw.html` |
| `kb polish <inbox item> -T <topic> [-l en\|th] [--slug s]` | AI draft. If the note already exists (your edits!), writes `index.<lang>.polish-new.md` beside it instead |
| `kb translate <slug> --to th` | AI translation as a draft, paired by `translationKey` |
| `kb cite <DOI \| arXiv:id> [-k key]` | Fetch BibTeX → `refs.bib` → `data/refs.json`; prints `{{< cite "key" >}}` |
| `kb attach <file> [-n slug]` | Upload a big file to the GitHub release `files` and add a download link to the page |
| `kb check [slug…] [-b]` | Front matter, slugs, `[[links]]`, `\eqref` labels, citation keys, `[!CHECK]`, private data, image sizes; `-b` also runs a full Hugo build |
| `kb publish [slug…] [-y] [--no-push] [--preview]` | See above. Refuses while any error (e.g. a `[!CHECK]`) remains |
| `kb doctor` | Tools and paths |

## Rules it enforces

- Raw chats never enter the repo: the inbox lives outside it, and `check` fails on `kb-inbox`, `.raw.md` or phone numbers in a page.
- Notes you edited are never overwritten (`polish` writes `.polish-new.md`; `new` and `translate` refuse to replace a file).
- AI-assisted notes show the disclosure line; `verified:` records the date you checked them.

## Development

```bash
cd tools/kb && uv run --with pytest --with typer --with rich --with ruamel.yaml --with markdownify --with beautifulsoup4 pytest -q
```
Tests use a throwaway site, a fake AI command and a temporary git remote.
