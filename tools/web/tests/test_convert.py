from webtool import convert

KATEX = '''<p>The first Friedmann equation is
<span class="katex-display"><span class="katex"><span class="katex-mathml"><math display="block"><semantics><mrow><msup><mi>H</mi><mn>2</mn></msup></mrow>
<annotation encoding="application/x-tex">H^2 = \\frac{8\\pi G}{3}\\rho_m</annotation></semantics></math></span>
<span class="katex-html" aria-hidden="true">H2=8πG3ρ</span></span></span>
where <span class="katex"><span class="katex-mathml"><math><semantics><mi>ρ</mi>
<annotation encoding="application/x-tex">\\rho_m</annotation></semantics></math></span><span class="katex-html" aria-hidden="true">ρ</span></span> is the density.</p>'''

GEMINI = '''<user-query><p>What is the Hubble tension?</p></user-query>
<model-response><message-content><h2>Short answer</h2>
<p>Local <span class="math-inline" data-math="H_0 \\approx 73">H0≈73</span> versus CMB.<sup>1</sup></p>
<div class="math-block" data-math="\\Delta H_0 = 5\\,\\sigma"></div>
<pre><code class="language-python">h0_local = 73.0
print(h0_local)</code></pre>
<button>Copy code</button><mat-icon>content_copy</mat-icon>
<p>Use snake_case names like h_0.</p></message-content>
<div><span>Show drafts</span></div></model-response>'''

MATHJAX = '<p>Energy <script type="math/tex">E=mc^2</script> and <script type="math/tex; mode=display">\\int_0^1 x\\,dx</script></p>'


def test_katex_inline_and_display():
    r = convert.html_to_markdown(KATEX)
    assert "$$\nH^2 = \\frac{8\\pi G}{3}\\rho_m\n$$" in r.markdown
    assert "where $\\rho_m$ is the density" in r.markdown
    assert "H2=8πG3ρ" not in r.markdown and r.math == 2
    assert r.suspect_lines == []


def test_gemini_turns_data_math_code_and_junk():
    r = convert.html_to_markdown(GEMINI)
    md = r.markdown
    assert md.startswith("## Q\n\nWhat is the Hubble tension?")
    assert "## A" in md and r.turns == 1 and r.title_hint == "What is the Hubble tension?"
    assert "$H_0 \\approx 73$" in md and "$$\n\\Delta H_0 = 5\\,\\sigma\n$$" in md
    assert "```python\nh0_local = 73.0\nprint(h0_local)\n```" in md
    for junk in ("Copy code", "content_copy", "Show drafts", "H0≈73", "CMB.1"):
        assert junk not in md
    assert "snake\\_case" in md            # Markdown escaping outside math is normal


def test_mathjax_scripts():
    r = convert.html_to_markdown(MATHJAX)
    assert "$E=mc^2$" in r.markdown and "$$\n\\int_0^1 x\\,dx\n$$" in r.markdown


def test_plain_text_flags_flattened_math():
    r = convert.text_to_markdown("The integral ∫ f dx = 1 holds.\nNormal line.")
    assert r.suspect_lines == ["The integral ∫ f dx = 1 holds."]
