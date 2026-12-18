import shutil
from pathlib import Path

import pytest

from webtool import katexcheck, share
from typer.testing import CliRunner
from webtool.cli import app
from webtool import fm

AIMODE = """<html><body>
<header>Google Search</header>
<h1>Shared</h1>
<h2>You said What is the Friedmann equation?</h2>
<h3>AI Mode response is ready</h3>
<div><p>The first Friedmann equation is</p>
<div data-xpm-copy-root="" data-xpm-math-type="block"><img data-xpm-latex="H^{2}=\\frac{8\\pi G}{3}\\rho" alt="">
<math><annotation encoding="application/x-tex">ignored</annotation></math></div>
<p>where <span data-xpm-copy-root="" data-xpm-math-type="inline"><img data-xpm-latex="H=\\.{a}/a"></span> is the Hubble rate
and <span data-xpm-copy-root="" data-xpm-math-type="inline"><img data-xpm-latex="\\mathbfit{v}"></span> a velocity.</p>
<ul><li>Uses <b>GR</b></li></ul></div>
<h2>คุณพูดว่า</h2><p>แล้วสมการที่สองล่ะ</p>
<h3>การตอบกลับของโหมด AI</h3>
<p>สมการความเร่ง <span data-xpm-copy-root data-xpm-math-type="inline"><img data-xpm-latex="\\&quot;{a}"></span></p>
<p>AI responses may include mistakes. Learn more</p>
<footer>Privacy Terms</footer>
</body></html>"""


def test_find_link_and_source():
    assert share.find_link("see https://share.google/aimode/sg17bIK5RE862cJ7G.") == "https://share.google/aimode/sg17bIK5RE862cJ7G"
    assert share.find_link("x https://g.co/gemini/share/abc123 y") == "https://g.co/gemini/share/abc123"
    assert share.find_link("https://example.com/") is None
    assert share.source_of("https://www.google.com/search?q=x&udm=50") == "ai-mode"
    assert share.source_of("https://gemini.google.com/share/abc") == "gemini"


def test_normalise_tex():
    assert share.normalise_tex(r"\.{x} + \"{x}") == r"\dot{x} + \ddot{x}"
    assert share.normalise_tex(r"\mathbfit{F}") == r"\boldsymbol{F}"


def test_aimode_page_to_markdown():
    res = share.html_to_markdown(AIMODE)
    md = res.markdown
    assert res.turns == 2 and res.math == 4
    assert md.startswith("## Q\n\nWhat is the Friedmann equation?")
    assert "$$\nH^{2}=\\frac{8\\pi G}{3}\\rho\n$$" in md
    assert "$H=\\dot{a}/a$" in md and "$\\boldsymbol{v}$" in md and "$\\ddot{a}$" in md
    assert "## Q\n\nแล้วสมการที่สองล่ะ" in md and md.count("## A") == 2
    for junk in ("Shared", "Google Search", "AI responses may include", "Privacy", "ignored", "AI Mode response"):
        assert junk not in md
    assert res.title_hint == "What is the Friedmann equation?"
    assert share.formulas(md) == [("H^{2}=\\frac{8\\pi G}{3}\\rho", True), ("H=\\dot{a}/a", False),
                                  ("\\boldsymbol{v}", False), ("\\ddot{a}", False)]


def test_grab_from_saved_share_page(site, tmp_path):
    page = tmp_path / "share.html"
    page.write_text(AIMODE, encoding="utf-8")
    r = CliRunner().invoke(app, ["grab", "--from", str(page), "--slug", "friedmann-chat"])
    assert r.exit_code == 0, r.output
    raw = next((tmp_path / "inbox").glob("*friedmann-chat.raw.md"))
    meta, body = fm.read(raw)
    assert meta["turns"] == 2 and meta["math"] == 4 and "## Q" in body


def test_grab_rejects_unknown_link(site):
    r = CliRunner().invoke(app, ["grab", "https://example.com/chat"])
    assert r.exit_code != 0 and "not a share link" in r.output


@pytest.mark.skipif(shutil.which("hugo") is None, reason="hugo not installed")
def test_katex_check():
    bad = katexcheck.check([(r"\frac{a}{b}", True), (r"\notacommand{x}", False), (r"x^2", False)])
    assert [t for t, _ in bad] == [r"\notacommand{x}"]
