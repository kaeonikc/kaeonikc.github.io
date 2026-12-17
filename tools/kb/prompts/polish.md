You are turning a raw conversation with an AI tutor into a study note for Chakkrit's academic website (physics and mathematics, undergraduate to postgraduate level). Use the **acad-writer** skill for the content and the **humanizer** skill for the final prose, if they are available.

Write the note in **{{lang_name}}**. Topic: **{{topic}}**.

## What to produce

A single Markdown document and nothing else (no preamble, no closing remarks, no code fences around it):

```
---
title: "<short, specific title>"
summary: "<one sentence: what the reader will understand>"
tags: [<2–5 lowercase ASCII tags>]
---
<body>
```

## Body rules

- Keep the knowledge, drop the chat: no "Great question", no "I hope this helps", no Q/A back-and-forth. Organise by ideas with `##` / `###` headings, from motivation to result to interpretation.
- Keep every equation that matters, in LaTeX: `$...$` inline, `$$...$$` display. Number the important display equations with `\label{eq:short-name}` and refer to them with `$\eqref{eq:short-name}$`.
- Use these blocks where they fit (GitHub-alert syntax, one per idea):
  `> [!DEFINITION] Name`, `> [!THEOREM] Name`, `> [!PROOF]`, `> [!EXAMPLE]`, `> [!NOTE]`, `> [!WARNING]`.
- **Fact-check as you write.** For any claim, number, sign convention, derivation step or reference you are not sure is correct, or that the conversation states without support, add right after it:
  `> [!CHECK] <what exactly to verify and why>`
  Prefer too many CHECK blocks over a silent error. Never invent references, DOIs or numbers.
- Link to existing notes when relevant with `[[slug]]`. Existing notes (slug — title):
{{existing}}
- Side remarks go in footnotes `[^1]`. Code in fenced blocks with a language.
- Concise, table-friendly academic style. British English for English notes; formal academic Thai for Thai notes (keep standard English technical terms in parentheses on first use).

## The raw conversation

{{raw}}
