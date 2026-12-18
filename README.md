# kaeonikc.github.io — source

Hugo site with the in-repo `acad` theme. Built and deployed by GitHub Actions (`.github/workflows/deploy.yml`). See `../SPEC.md`.

| Task | Command |
|---|---|
| Preview with drafts | `hugo server -D` |
| Production build (as CI) | `hugo --gc --minify --panicOnWarning && npx -y pagefind@1.6.0 --site public` |
| New note | `web new <topic>/<slug>` (or `web` → workspace) |

Hugo version is pinned in `.hugo-version` (CI reads it). Locally: `brew install hugo` and check `hugo version` ≥ that number.

## Writing conventions

- Math: `$...$` inline, `$$...$$` display (rendered at build time, no JS).
- Blocks: `> [!DEFINITION] Optional title` — also THEOREM, EXAMPLE, PROOF, NOTE, WARNING, CHECK.
  A `[!CHECK]` block marks something still to verify (publishing will refuse it later).
- One language per note is fine: `index.en.md` (default) or `index.th.md`. Add the other file with the same `translationKey` to pair them.

## Sections (P1.2)

| Section | Folder | Notes |
|---|---|---|
| Notes | `content/notes/<topic>/<slug>/index.{en,th}.md` | Topic = folder; give each topic an `_index.en.md`/`_index.th.md` with `title` (+ optional `summary`). Index page groups notes by topic, with a tag cloud |
| Writing | `content/blog/<year>/<slug>/index.{en,th}.md` | Listed by year |
| Teaching | `content/teaching/<course>/_index.{en,th}.md` + material pages inside | Course front matter: `code: "SC 2202"`, `term: "2/2569"`, `summary`. Materials sorted by `weight` |
| Projects | `content/projects/<slug>/index.{en,th}.md` | Front matter: `status: active|complete|planned|paused`, `summary`, `links: [{label: Source, url: "…"}]` |

Lists show every language: a page without a translation in the visitor's language still appears, with a small `TH`/`EN` badge. Paired pages (`translationKey`) appear once. Tag counts include both languages.

## Academic features (P1.3)

| Feature | Write | Result |
|---|---|---|
| Numbered equation | `$$ … \label{eq:friedmann} $$` | Numbered (1), (2)… in page order; anchor `#eq-friedmann` |
| Equation reference | `$\eqref{eq:friedmann}$` / `$\ref{eq:friedmann}$` | "(1)" / "1" linking to the equation; works before or after it. Unknown label → build warning |
| Sidenote | Markdown footnote `text[^1]` … `[^1]: note` | Right margin on wide screens (≥ 1280px), numbered list at the end otherwise and in print |
| Citation | `{{< cite "riess2022" >}}`, `{{< cite "riess2022,planck2018" "p. 5" >}}`, `{{< citet "weinberg2008" >}}` | (Riess et al. 2022) / Weinberg (2008); reference list added at the end of the page |
| Bibliography | Add BibTeX entries to `refs.bib`, then run `python3 tools/refs/bib2json.py` | Writes `data/refs.json` (commit both). Unknown key → build warning |
| Wiki-link | `[[friedmann-equations]]`, `[[friedmann-equations|my text]]`, `[[cosmology/friedmann-equations]]` | Link to that note (any language, with a TH/EN badge if it's only in the other language) |
| Slug link | `[text](friedmann-equations)` or `[text](friedmann-equations#setup)` | Same, as a normal Markdown link. Unknown slug → build warning |
| Backlinks | — | "Linked from" list under every note and post |

`refs.bib` starts with three real cosmology references used by the style guide; keep or replace them (the style guide cites `weinberg2008`, `riess2022`, `planck2018`).

## Search, comments, statistics (P1.4)

| Feature | Status | How |
|---|---|---|
| Search | On | `/search/` (header icon, or press `/`). Pagefind index of article text in both languages, built in CI. Excluded from the index: math, breadcrumbs, AI note (see `pagefind.yml`). Local test: `hugo -d public && npx -y pagefind@1.6.0 && python3 -m http.server -d public` |
| Comments (giscus) | Off until `categoryId` is set | Notes and posts only; `comments: false` in front matter hides them. One thread per note shared by its EN and TH versions; loads only when scrolled near; follows light/dark |
| Visitor stats (GoatCounter) | Off until `goatcounter` is set | Cookie-free; loaded only in production builds; GoatCounter ignores localhost |

### Turn on comments (once)
1. GitHub → repo **Settings → General → Features → Discussions** ✔.
2. Install the giscus app on this repo: <https://github.com/apps/giscus> → *Only select repositories* → `kaeonikc.github.io`.
3. Repo → **Discussions** → create a category **Comments**, format *Announcement* (only you and giscus can start threads).
4. Open <https://giscus.app>, enter `kaeonikc/kaeonikc.github.io`, choose category *Comments*, and copy the `data-category-id` value into `hugo.toml` → `[params.giscus] categoryId = "…"`. (`repoId` is already filled in.)

### Turn on statistics (once)
1. Create a free account at <https://www.goatcounter.com/signup> with code `kaeonikc` (or any code).
2. Put the code in `hugo.toml` → `goatcounter = "kaeonikc"`. Stats appear at `https://kaeonikc.goatcounter.com`.

## About, CV, publications (P1.5)

| Page | Source | Update |
|---|---|---|
| About | `content/about/index.{en,th}.md` (bio) + profile panel from `data/cv.json` | Edit the Markdown. The bio is a first draft written from the CV data: check it |
| CV `/cv/` | `data/cv.json` + `static/cv/*.pdf`, rendered by `themes/acad/layouts/cv/section.html` | `cv web` (any folder; the site path is set in `mycv/layout.yaml` → `web.site`). `cv web --check` shows what would change |
| Publications `/publications/` | The publications section of the same `data/cv.json` (★ = `highlight` in mycv) | `cv sync` / `cv add-pub`, then `cv web` |

**Show / hide the CV:** at the end of `hugo.toml`, set `render = "always"` (shown) or `render = "never"` (hidden: no `/cv/` page, no menu item, no link on About), then commit and push. The PDFs in `static/cv/` are not linked anywhere while hidden; delete them too if they must not be reachable at all.

`cv web` copies only files that really changed and does not install cvtool's `layouts/cv/list.html` (`web.install_layout: false`); even if that file appears, the theme's `cv/section.html` takes priority. Only the website PDFs (no references, no private data) are copied; the full CV stays hidden until a visitor clicks "Show full CV".

## Writing workflow: `web`

`tools/web/` is the command-line tool for the site: `web` opens a workspace (topics → outlines → notes, vim keys); `web grab <share link>` / `web import` (Obsidian) → draft → `web publish`; `web map` shows structure and links. Only commands marked "(uses Claude)" call Claude. Install with `lns deploy` in `tools/web`; see `tools/web/README.md`.
