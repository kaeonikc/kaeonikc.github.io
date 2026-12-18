---
title: "How to write a page in Markdown"
id: 3
date: 2026-12-18T21:00:00+07:00
tags: [markdown, writing, guide]
summary: "Everything a page on this site can contain — text, links, equations, academic boxes, code, tables, images and citations — each shown as source and as the result."
math: true
toc: true
draft: false
lastmod: '2026-12-18T23:15:05+07:00'
---
Every page on this site is one Markdown file: a few lines of settings at the top (the *front matter*), then the text. This post shows each thing a page can contain twice — first the source you type, then what it looks like — so it works as a template: copy a block, change the words.

## Where the file goes

Each page is a folder (a *page bundle*) holding one file per language, plus its images.

| What | File | Easiest way to create it |
|---|---|---|
| Note in a topic | `content/notes/<topic>/<slug>/index.en.md` | `web new cosmology/friedmann` |
| Blog post | `content/blog/<year>/<slug>/index.en.md` | `web new blog/my-post` |
| Thai version | the same folder, `index.th.md` | `web translate <ID> --to th` |
| Images | the same folder, e.g. `plot.png` | copy the file in |

The **slug** (folder name) becomes the URL, so keep it short, lower-case, with hyphens: `friedmann-equations`, not `Friedmann Equations`.

## Front matter

The block between the two `---` lines. Copy this for a new post:

```yaml
---
title: "The Friedmann equations"
date: 2026-12-18T09:00:00+07:00
tags: [cosmology, gr]
summary: "One sentence shown in lists and search results."
math: true        # this page has equations
toc: true         # contents box (automatic for long pages)
draft: true       # visible only in `web serve` until you publish
---
```

Notes also have `topic: "cosmology"` (the topic folder). `web new` writes all of this for you, and `web publish` later sets `draft: false` and adds the date you checked it. The line `id: 12` is added by `web list`; leave it as it is.

## Text

````markdown
## A section heading
### A sub-heading

Plain text, **bold**, *italic*, `inline code`.
A footnote goes at the end of a sentence.[^why]

- a bullet
  - a nested bullet
1. a numbered step
2. the next step

[^why]: The footnote text appears at the bottom of the page.
````

Plain text, **bold**, *italic*, `inline code`. A footnote goes at the end of a sentence.[^why]

- a bullet
  - a nested bullet
1. a numbered step
2. the next step

Start sections at `##`: the page title is already the top heading.

[^why]: The footnote text appears at the bottom of the page.

## Links

````markdown
[An external site](https://arxiv.org/)
[Another page of this site](/notes/)
[A note, by its slug](basic-python)
[[your-note-slug]]          → a link titled with the note's own title
[[your-note-slug|my words]] → the same link with your words
````

[An external site](https://arxiv.org/), [another page of this site](/notes/), [a note by its slug](basic-python) and [[basic-python|a note linked with double brackets]].

Double brackets are the quickest way to connect notes: write only the slug, and the link follows the note even if it moves to another topic later. `web check` lists any link whose note does not exist.

## Equations

Inline maths goes between single dollars, display maths between double dollars. To number an equation, give it a `\label` with a name; refer to it with `\eqref` and the same name:

````markdown
The expansion rate is $H = \dot a / a$.

$$
H^2 = \frac{8\pi G}{3}\rho - \frac{k c^2}{a^2} \label{eq:friedmann}
$$

Equation $\eqref{eq:friedmann}$ links back to the numbered line.
````

The expansion rate is $H = \dot a / a$.

$$
H^2 = \frac{8\pi G}{3}\rho - \frac{k c^2}{a^2} \label{eq:friedmann}
$$

Equation $\eqref{eq:friedmann}$ links back to the numbered line.

Several aligned lines use `aligned`:

````markdown
$$
\begin{aligned}
\nabla \cdot \mathbf{E} &= \rho / \varepsilon_0 \\
\nabla \cdot \mathbf{B} &= 0
\end{aligned}
$$
````

$$
\begin{aligned}
\nabla \cdot \mathbf{E} &= \rho / \varepsilon_0 \\
\nabla \cdot \mathbf{B} &= 0
\end{aligned}
$$

The maths is turned into KaTeX when the site is built, so a typo shows up in `web check -b` instead of on the live page.

## Academic boxes

A quote line that starts with `[!TYPE]` becomes a titled box. The title after the type is optional.

````markdown
> [!DEFINITION] Hubble parameter
> $H(t) = \dot a(t)/a(t)$; its value today is $H_0$.

> [!EXAMPLE]
> A galaxy 100 Mpc away recedes at about $7000\ \mathrm{km\,s^{-1}}$.
````

> [!DEFINITION] Hubble parameter
> $H(t) = \dot a(t)/a(t)$; its value today is $H_0$.

> [!EXAMPLE]
> A galaxy 100 Mpc away recedes at about $7000\ \mathrm{km\,s^{-1}}$.

| Type | Use for |
|---|---|
| `DEFINITION` · `THEOREM` · `PROOF` · `EXAMPLE` | the academic structure of a note |
| `NOTE` · `TIP` · `IMPORTANT` | asides and hints |
| `WARNING` · `CAUTION` | common mistakes |
| `CHECK` | something still to verify: `web publish` refuses while one is left |

## Code

Fence code with three backticks and name the language for colours:

````markdown
```python
import numpy as np
x = np.linspace(0, 1, 5)
print(x.mean())
```
````

```python
import numpy as np
x = np.linspace(0, 1, 5)
print(x.mean())
```

## Tables

````markdown
| Quantity | Symbol | Value |
|---|---|---:|
| Hubble constant | $H_0$ | 67.4 km/s/Mpc |
| Matter density | $\Omega_m$ | 0.315 |
````

| Quantity | Symbol | Value |
|---|---|---:|
| Hubble constant | $H_0$ | 67.4 km/s/Mpc |
| Matter density | $\Omega_m$ | 0.315 |

## Images

Put the image file in the page folder and refer to it by name. The text in square brackets describes the picture for readers who cannot see it.

````markdown
![Scale factor against time for three values of Ω](scale-factor.png)
````

Large files (PDF slides, notebooks) do not belong in the repository: `web attach slides.pdf` uploads them and adds the download link for you.

## Citations

Add a reference once with its DOI or arXiv number — `web cite 10.3847/2041-8213/ac5c5b` or `web cite arXiv:2112.04510` — and it prints the key to use. Then cite it in the text:

````markdown
The local value of $H_0$ is in tension with the CMB value {{</* cite "riess2022" */>}}.
{{</* citet "riess2022" */>}} measured it with Cepheids and supernovae.
````

The local value of $H_0$ is in tension with the CMB value {{< cite "riess2022" >}}.
{{< citet "riess2022" >}} measured it with Cepheids and supernovae.

The reference list at the end of the page is made for you from the keys you cite.

## Check and publish

| Step | Command |
|---|---|
| See the page as it will look | `web serve` (drafts included) |
| Find problems: links, labels, citations, CHECK boxes | `web check` · `web check -b` also builds the site |
| Put it online | `web publish <ID>` — sets `draft: false`, commits and pushes |

That is all a page needs. Start from `web new`, copy the blocks above that you want, and replace the words.
