import pytest
from typer.testing import CliRunner

from webtool import fm, graph, outline as ol
from webtool.cli import app
from conftest import write

run = CliRunner().invoke


@pytest.fixture
def two_topics(site):
    c = site / "content/notes"
    write(c / "cosmology/_index.en.md", """
        ---
        title: Cosmology
        ---
        Overview.

        ## Foundations
        - [[friedmann]]
          - [[fluid]]

        ## Unsorted
        - [[redshift]]
        - [[hubble-law]]
        - Dark energy equation of state
        """)
    write(c / "cosmology/fluid/index.en.md", "---\ntitle: Fluid equation\ndate: 2026-12-01\n---\nEnergy conservation for the cosmic fluid.\n")
    write(c / "cosmology/redshift/index.en.md", "---\ntitle: Cosmological redshift\ndate: 2026-12-01\n---\n"
          "Light from distant galaxies is redshifted by the expansion; redshift of light and the scale factor.\n")
    write(c / "cosmology/hubble-law/index.en.md", "---\ntitle: Hubble law\ndate: 2026-12-01\n---\n"
          "Galaxies recede: redshift of light grows with distance. See the Fluid equation too.\n")
    write(c / "cosmology/redshift/index.th.md", "---\ntitle: การเลื่อนทางแดง\ndate: 2026-12-01\ndraft: true\n---\nข้อความ\n")
    write(c / "physics/_index.en.md", "---\ntitle: Physics\n---\nGeneral.\n\n## Unsorted\n")
    write(c / "physics/other/index.en.md", "---\ntitle: Other\ndate: 2026-12-01\n---\nLinks: [[redshift]], [[cosmology/redshift]], "
          "[x](/notes/cosmology/redshift/), [y](redshift#a).\n")
    return site


def test_mv_note_to_other_topic(two_topics):
    s = two_topics
    r = run(app, ["mv", "redshift", "physics"])
    assert r.exit_code == 0, r.output
    new = s / "content/notes/physics/redshift"
    assert (new / "index.en.md").exists() and (new / "index.th.md").exists()
    assert not (s / "content/notes/cosmology/redshift").exists()
    assert fm.read(new / "index.en.md")[0]["aliases"] == ["/notes/cosmology/redshift/"]
    assert fm.read(new / "index.th.md")[0]["aliases"] == ["/notes/cosmology/redshift/"]   # same alias serves /th/
    other = (s / "content/notes/physics/other/index.en.md").read_text()
    assert "[[redshift]]" in other and "[[physics/redshift]]" in other and "](/notes/physics/redshift/)" in other
    assert "[[redshift]]" not in [i.text for i in ol.Outline(s / "content/notes/cosmology/_index.en.md").items]
    assert "[[redshift]]" in [i.text for i in ol.Outline(s / "content/notes/physics/_index.en.md").section("Unsorted").items]


def test_rename_slug_rewrites_links_and_refuses_clash(two_topics):
    s = two_topics
    r = run(app, ["rename", "redshift", "cosmological-redshift"])
    assert r.exit_code == 0, r.output
    other = (s / "content/notes/physics/other/index.en.md").read_text()
    assert "[[cosmological-redshift]]" in other and "(cosmological-redshift#a)" in other
    assert "[[cosmological-redshift]]" in (s / "content/notes/cosmology/_index.en.md").read_text()
    assert run(app, ["rename", "fluid", "friedmann"]).exit_code != 0          # slug already used


def test_draft_only_note_gets_no_alias(two_topics):
    s = two_topics
    write(s / "content/notes/cosmology/wip/index.en.md", "---\ntitle: WIP\ndraft: true\n---\nx\n")
    assert run(app, ["mv", "wip", "physics"]).exit_code == 0
    assert "aliases" not in fm.read(s / "content/notes/physics/wip/index.en.md")[0]


def test_mv_topic(two_topics):
    s = two_topics
    r = run(app, ["mv", "cosmology", "cosmo", "-y"])
    assert r.exit_code == 0, r.output
    assert fm.read(s / "content/notes/cosmo/fluid/index.en.md")[0]["aliases"] == ["/notes/cosmology/fluid/"]
    assert "/notes/cosmology/" in fm.read(s / "content/notes/cosmo/_index.en.md")[0]["aliases"]
    other = (s / "content/notes/physics/other/index.en.md").read_text()
    assert "[[cosmo/redshift]]" in other and "](/notes/cosmo/redshift/)" in other


def test_arrange_local_groups_similar_items(two_topics):
    s = two_topics
    r = run(app, ["arrange", "cosmology"], input="y\n")
    assert r.exit_code == 0, r.output
    o = ol.Outline(s / "content/notes/cosmology/_index.en.md")
    names = [x.title for x in o.sections]
    moved = [i.text for sec in o.sections if sec.title not in ("Foundations", "Unsorted") for i in sec.items]
    assert {"[[redshift]]", "[[hubble-law]]"} <= set(moved), (names, moved)
    assert "Dark energy equation of state" in [i.text for i in o.section("Unsorted").items]


def test_arrange_no_means_unchanged(two_topics):
    p = two_topics / "content/notes/cosmology/_index.en.md"
    before = p.read_text()
    assert run(app, ["arrange", "cosmology"], input="n\n").exit_code != 0
    assert p.read_text() == before


def test_graph_and_suggestions(two_topics):
    g = graph.build(two_topics / "content")
    assert ("notes/physics/other", "notes/cosmology/redshift") in g.links
    kinds = {(sg.kind, g.nodes[sg.source].title, g.nodes[sg.target].title if sg.target else "") for sg in graph.suggest(g)}
    assert ("mention", "Hubble law", "Fluid equation") in kinds
    assert any(k == "similar" and {a, b} == {"Hubble law", "Cosmological redshift"} for k, a, b in kinds)
    assert any(n.kind == "idea" and n.title == "Dark energy equation of state" for n in g.nodes.values())
    v = graph.tfidf({"a": "การเลื่อนทางแดงของแสง", "b": "การเลื่อนทางแดง", "c": "กลศาสตร์ควอนตัม"})
    assert graph.cosine(v["a"], v["b"]) > graph.cosine(v["a"], v["c"])          # Thai works without word splitting


def test_map_views(two_topics, tmp_path, monkeypatch):
    r = run(app, ["map", "--tree"])
    assert r.exit_code == 0 and "Cosmology" in r.output and "Dark energy equation of state" in r.output
    r = run(app, ["map", "--links"])
    assert r.exit_code == 0 and "Connections" in r.output
    r = run(app, ["map", "--suggest", "--no-input"])
    assert r.exit_code == 0 and "Hubble law" in r.output
    r = run(app, ["map", "--suggest"], input="y\n" + "n\n" * 20)
    assert r.exit_code == 0, r.output
    assert "[[fluid|Fluid equation]]" in (two_topics / "content/notes/cosmology/hubble-law/index.en.md").read_text()
    import webbrowser
    monkeypatch.setattr(webbrowser, "open", lambda u: True)
    monkeypatch.setenv("HOME", str(tmp_path))
    real = two_topics.parent
    (two_topics / "themes/acad/assets/js").mkdir(parents=True)
    (two_topics / "themes/acad/assets/js/sitemap.js").write_text("// sitemap")
    opened = []
    monkeypatch.setattr(webbrowser, "open", lambda u: opened.append(u) or True)
    r = run(app, ["map"])                                    # the graph is the default now
    assert r.exit_code == 0, r.output and opened
    html = (tmp_path / ".cache/web/map.html").read_text()
    assert '"kind": "idea"' in html and "Hubble law" in html and "// sitemap" in html
    assert opened and opened[0].endswith("map.html")
    run(app, ["map", "--no-ideas", "--no-browser"])
    assert '"kind": "idea"' not in (tmp_path / ".cache/web/map.html").read_text()


def test_map_data_tree_and_links(two_topics):
    from webtool import sitetree
    d = sitetree.map_data()
    by = {n["id"]: n for n in d["nodes"]}
    assert by["sec:home"]["parent"] is None
    assert by["topic:cosmology"]["parent"].startswith("sec:")
    note = next(n for n in d["nodes"] if n["kind"] == "note")
    assert by[note["parent"]]["kind"] == "topic" and note["url"].startswith("/notes/")
    assert all(l["source"] in by and l["target"] in by for l in d["links"])
    assert any(n["kind"] == "idea" and n["ref"].startswith("p") for n in d["nodes"])
