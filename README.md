# kaeonikc.github.io — source

Hugo site with the in-repo `acad` theme. Built and deployed by GitHub Actions (`.github/workflows/deploy.yml`). See `../SPEC.md`.

| Task | Command |
|---|---|
| Preview with drafts | `hugo server -D` |
| Production build (as CI) | `hugo --gc --minify --panicOnWarning && npx -y pagefind@1.6.0 --site public` |
| New note | `hugo new content notes/<topic>/<slug>/index.en.md` (later: `kb new`) |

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
