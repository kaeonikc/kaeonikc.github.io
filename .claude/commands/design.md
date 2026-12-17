---
description: Run a design change through the design team (director → specialists → screenshots → review → your approval)
argument-hint: <what to change, e.g. "make H2 a little larger">
---
You are running a design change for the acad theme. Request: **$ARGUMENTS**

Follow these steps in order. Keep messages short; the person mainly wants the plan, the comparison and the review table.

1. **Guard.** Run `git status --short` and `git diff --stat`. List any uncommitted changes in `themes/acad/`, `content/styleguide/` or `tools/design/`: these are Chakkrit's hand edits. They must be kept; all edits happen on top of them. Remember the list of files that were clean.
2. **Baseline.** Use the `visual-qa` agent to run `python3 tools/design/shoot.py --label before`. If it exits 2 (setup missing), show the install line from `tools/design/README.md` and stop.
3. **Plan.** Use the `design-director` agent to write a plan of at most 10 lines: the goal, tokens and files to change, which specialist does what, risks (Thai, dark mode, mobile, math). If the request is open-ended, the director offers 2–3 options. Show the plan; if it offers options, ask which one and wait.
4. **Change.** Delegate the edits: type questions (fonts, sizes, line height, Thai/Latin, math/code text) to `typographer`; colours, tokens, layout, components to `design-director`. Edits stay inside the scope in `CLAUDE.md`.
5. **Check.** In parallel: `visual-qa` runs `python3 tools/design/shoot.py --label after --compare before` and reports regressions; `a11y-perf-reviewer` returns its pass/fail table.
6. **Fix loop.** If anything fails, send the exact findings back to the agent that made the change. At most 2 rounds; after that, report what still fails.
7. **Approve.** Show: the plan (1–3 lines), the path to `.design/compare-before-after.html`, the reviewer table, and the list of changed files. Ask: "Commit this design change?" and wait.
8. **Finish.**
   - Yes → `git add` only the changed files in scope and commit `design: <short request>`. Do not push.
   - No → `git restore` only files that were clean at step 1 and were changed in this run; for files that had hand edits, undo only this run's edits by hand. Confirm Chakkrit's hand edits are still there.
