---
title: "Style guide"
slug: "styleguide"
date: 2026-12-17
draft: true            # local preview only (hugo server -D); never published
robots: noindex
sitemap: {disable: true}
build: {list: never}
numbered: true
toc: true
math: true
translationKey: "styleguide"
summary: "Every element of the acad theme on one page, for design review."
---
This page shows every element the theme styles. Design agents screenshot it before and after each change. Body text is **IBM Plex Sans Thai**; headings are *Source Serif 4*. Here is [an internal link](/notes/) and [an external one](https://arxiv.org/), with `inline code` and a footnote.[^1]

## Headings and text

A paragraph long enough to wrap over several lines shows the measure, line height and colour of body text against the white page. The Friedmann equations relate the expansion rate $H = \dot a / a$ to the energy density $\rho$ of a homogeneous, isotropic universe.

### Third-level heading in the accent colour

Mixed line: the scale factor (ตัวประกอบสเกล) $a(t)$ grows with cosmic time.

#### Fourth-level heading

- First item in an unordered list
- Second item with **strong text** and *emphasis*
  - A nested item
1. First ordered step
2. Second ordered step

## Mathematics

Inline $E = mc^2$ and a numbered display equation:

$$
H^2 = \left(\frac{\dot a}{a}\right)^2 = \frac{8\pi G}{3}\rho - \frac{k c^2}{a^2} + \frac{\Lambda c^2}{3} \label{eq:friedmann}
$$

An aligned derivation:

$$
\begin{aligned}
\nabla \cdot \mathbf{E} &= \frac{\rho}{\varepsilon_0} \\
\nabla \times \mathbf{B} &= \mu_0 \mathbf{J} + \mu_0 \varepsilon_0 \frac{\partial \mathbf{E}}{\partial t}
\end{aligned}
$$

## Academic blocks

> [!DEFINITION] Hubble parameter
> The Hubble parameter is $H(t) = \dot a(t)/a(t)$; today's value is $H_0$.

> [!THEOREM] Birkhoff
> Any spherically symmetric vacuum solution of Einstein's equations is static and asymptotically flat.

> [!PROOF]
> Sketch only: write the general spherically symmetric metric and solve the vacuum equations.

> [!EXAMPLE]
> For a matter-dominated flat universe, $a(t) \propto t^{2/3}$.

> [!NOTE]
> Units with $c = 1$ are used from here on.

> [!WARNING]
> Do not confuse the scale factor $a$ with acceleration.

> [!CHECK]
> Verify the value of $\Omega_\Lambda$ against Planck 2018 before publishing.

> A plain blockquote, for quotations from other authors.

## Cross-references, citations and links

A labelled equation:

$$
\nabla_\mu T^{\mu\nu} = 0 \label{eq:conservation}
$$

Equation $\eqref{eq:conservation}$ is local energy–momentum conservation; $\ref{eq:conservation}$ without brackets also works. A citation {{< cite "weinberg2008" >}}, two at once {{< cite "riess2022,planck2018" >}}, one in the sentence: {{< citet "weinberg2008" "ch. 1" >}}. A wiki-link [[basic-python]], one with its own text [[basic-python|Python basics]], and a slug link to [a section](basic-python#installation). A second footnote sits in the margin on wide screens.[^2]

## Code and tables

```python
import numpy as np
a = np.linspace(0.01, 1, 100)
H = H0 * np.sqrt(Om / a**3 + OL)
```

| Epoch | Dominant component | $a(t)$ |
| :--- | :--- | :---: |
| Radiation era | photons, neutrinos | $t^{1/2}$ |
| Matter era | dark + baryonic matter | $t^{2/3}$ |
| Dark-energy era | $\Lambda$ | $e^{Ht}$ |

***

{{< figure src="/apple-touch-icon.png" alt="CK monogram" caption="Figure 1. An image with a caption." width="120" >}}

[^1]: Footnotes collect at the end of the page, or in the margin on wide screens.
[^2]: Sidenotes can hold math, $E = mc^2$, and *emphasis*.
