Write a first draft of one study note for Chakkrit's academic website. Use the **acad-writer** skill for the content and the **humanizer** skill for the prose, if available. Write in **{{lang_name}}**.

The note is the outline item **"{{item}}"** in the section **"{{section}}"** of the topic **"{{topic_title}}"**.

Topic overview:
{{overview}}

Other items in this topic (link to written ones with [[slug]] where relevant; do not write them):
{{siblings}}

Output a single Markdown document and nothing else:

```
---
title: "<title>"
summary: "<one sentence>"
tags: [<2–5 lowercase ASCII tags>]
---
<body>
```

Body rules: `##`/`###` headings; LaTeX `$...$` / `$$...$$` with `\label{eq:name}` and `$\eqref{eq:name}$` for key equations; blocks `> [!DEFINITION] Name`, `> [!THEOREM]`, `> [!EXAMPLE]`, `> [!NOTE]`, `> [!WARNING]`; footnotes for side remarks. Put `> [!CHECK] <what to verify>` after every claim, number, sign convention or reference you are not certain of. Never invent references. Concise academic style (British English, or formal academic Thai with English terms in parentheses on first use).
