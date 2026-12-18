from webtool import check, content
from conftest import write


def issues(site, rel, publishing=False):
    p = site / "content" / rel
    return [(i.level, i.msg) for i in check.check(site, [p], publishing)]


def test_clean_page_passes(site):
    assert issues(site, "notes/cosmology/friedmann/index.en.md") == []


def test_links_labels_citations_and_code(site):
    write(site / "content/notes/cosmology/bad/index.en.md", r"""
        ---
        title: Bad
        date: 2026-12-01
        draft: true
        ---
        [[friedmann]] ok, [[cosmology/friedmann]] ok, [[nope]] broken, [x](missing-note) broken.
        `y[[idx]]` and
        ```python
        a = b[[i]]
        ```
        $\eqref{eq:none}$ {{< cite "riess2022,ghost2020" >}}
        """)
    got = issues(site, "notes/cosmology/bad/index.en.md")
    msgs = " | ".join(m for _, m in got)
    assert "[[nope]]" in msgs and "(missing-note)" in msgs
    assert "idx" not in msgs and "[[i]]" not in msgs
    assert "eq:none" in msgs and "'ghost2020'" in msgs and "riess2022" not in msgs


def test_check_blocks_warn_in_draft_error_when_publishing(site):
    write(site / "content/notes/cosmology/c/index.en.md", """
        ---
        title: C
        date: 2026-12-01
        draft: true
        ai_assisted: true
        ---
        > [!CHECK] verify this
        """)
    levels = {m: l for l, m in issues(site, "notes/cosmology/c/index.en.md")}
    assert all(l == "warn" for l in levels.values()) and len(levels) == 2
    levels = {m: l for l, m in issues(site, "notes/cosmology/c/index.en.md", publishing=True)}
    assert [l for m, l in levels.items() if "CHECK" in m] == ["error"]
    assert [l for m, l in levels.items() if "verified" in m] == ["warn"]    # web publish fills it in


def test_privacy_and_slug(site):
    write(site / "content/notes/cosmology/Bad_Slug/index.en.md", """
        ---
        title: P
        date: 2026-12-01
        ---
        Call 081-234-5678. Copied from ~/kb-inbox/x.raw.md
        """)
    msgs = " | ".join(m for _, m in issues(site, "notes/cosmology/Bad_Slug/index.en.md"))
    assert "kebab-case" in msgs and "phone" in msgs and "kb-inbox" in msgs


def test_slugify():
    assert content.slugify("The Hubble Tension: H₀ ≈ 73!") == "the-hubble-tension-h0-73"
    assert content.slugify("สมการฟรีดมันน์") == ""
