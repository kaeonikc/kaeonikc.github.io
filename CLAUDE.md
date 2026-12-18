# Site repo: rules for every Claude session

Hugo site for kaeonikc.github.io with the in-repo theme `themes/acad`. Specs: `../SPEC.md` (site), `../SPEC-web.md` (`web` tool), `../SPEC-design.md` (theme + design agents).

## Commands
- Preview with drafts (includes `/styleguide/`): `hugo server -D`
- Production build check: `hugo --gc --minify --panicOnWarning -d /tmp/site-check`
- Colour check: `python3 tools/design/contrast.py`
- Screenshots: `python3 tools/design/shoot.py --label <name> [--compare <other>]`
- Design changes: `/design <request>` (see `.claude/commands/design.md`)

## Design rules
- Every colour, font, size and spacing value lives in `themes/acad/assets/css/tokens.css`. `main.css` uses `var(--…)` only: no hex colours outside `tokens.css`.
- Palette 6 "Charcoal and royal blue" on pure white; dark mode mirrors it. Text/background pairs must pass WCAG AA (4.5:1).
- Headings serif (Source Serif 4 + Noto Serif Thai, 600). Body and UI IBM Plex Sans Thai (400/600). Fonts are self-hosted in `themes/acad/static/fonts/`; no external font or script hosts except giscus/GoatCounter.
- Classic touches: small-caps labels (Latin only), hairline rules, numbered sections in notes, `⁂` divider, CK monogram.
- Thai: line height ≥ 1.85 for body, never `overflow:hidden` on text, check that vowels and tone marks are not clipped.
- Hugo ≥ 0.158 names: `.Language.Locale`, `.Language.Label`, `hugo.Sites`; templates live in `layouts/` root, `_partials/`, `_markup/`, `_shortcodes/`.
- Equations: `\label{key}` in display math is numbered by `_markup/render-passthrough.html`; `$\eqref{key}$` inline becomes a link. Citations: `refs.bib` → `python3 tools/refs/bib2json.py` → `data/refs.json`.
- Search: Pagefind indexes only `<article data-pagefind-body>` (single pages); exclusions in `pagefind.yml`; UI in `layouts/search/page.html` + `assets/js/search.js`. Comments: `_partials/comments.html` (giscus, off until `params.giscus.categoryId`). Stats: GoatCounter in `head.html` (production only, off until `params.goatcounter`).
- KaTeX: math is rendered by Hugo (`transform.ToMath`) with `katex-` prefixed classes; `static/katex/katex.min.css` has been patched to match. If KaTeX CSS is updated, re-apply the `.accent/.base/.sizing/.strut/.tag → .katex-*` renaming.

## web tool (tools/web)
- Python package `webtool/` run by the uv script `tools/web/web` (deployed with `lns deploy`). Tests: `tools/web/tests` (throwaway site/vault/inbox, fake AI, temp git remote); never point tests at the real site.
- Outlines live in `content/notes/<topic>/_index.<lang>.md`; all structure changes go through `outline.py` / `move.py` (TUI and subcommands share them).
- Local first: only commands marked "(uses Claude)" (`polish`, `translate`, `expand --ai`, `topic new --ai`, `arrange --ai`) call `claude -p`, after a token estimate and confirmation.
- Raw chats live in the private inbox outside the repo; the Obsidian vault is only read. The `/map/` page is draft-only (private).
- IDs (`webtool/ids.py`): pages `12`, topics `t3`, inbox `i4` in front matter (`id:`, add-only); ideas `p5` and vault notes `v6` in the private registry `~/.local/share/web/ids.json` (tests set `WEB_STATE`). `web <ID>` = `web open <ID>` via `cli._route`; every command taking a page/topic/chat/idea/vault note accepts IDs through `_ref` / `_topic`.
- Site structure: `sitetree.sections()/site()` (menu order from hugo.toml, i18n labels, cascade switches, cv.json) feed `web site`, the TUI and `web list`; section IDs `s2` live in the registry. `siteswitch.py` edits only a section's `[[cascade]]` build switch in hugo.toml (verified: rest byte-identical). `web cv` passes through to mycv's `cv`.
- Agents: `.claude/agents/web-architect|web-builder|web-tester|web-reviewer.md`.

## Scope and safety
- Design work may change only `themes/acad/`, `content/styleguide/`, `tools/design/`. Never change other content, front matter, or `hugo.toml` unless Chakkrit asks.
- **Never overwrite Chakkrit's hand edits.** Before editing, run `git status` / `git diff`; uncommitted changes in a file are kept and you edit on top of them.
- Commit only after Chakkrit says yes. Never push; never force anything.
