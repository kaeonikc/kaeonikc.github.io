import pytest
from typer.testing import CliRunner

from webtool import fm, outline as ol
from webtool.cli import app
from conftest import write

run = CliRunner().invoke

TOPIC = """
---
title: Cosmology
summary: The expanding universe
---
Short overview paragraph.

## Foundations
- [[flrw-metric]]
- [[friedmann]]
  - [[fluid-equation]]
- Cosmological redshift

<!-- my comment stays -->

## Dark energy
- Equation of state w(z)

## Unsorted
- Hubble tension numbers?
"""


@pytest.fixture
def topic(site):
    return write(site / "content/notes/cosmology/_index.en.md", TOPIC)


def test_parse(topic):
    o = ol.Outline(topic)
    assert [s.title for s in o.sections] == ["Foundations", "Dark energy", "Unsorted"]
    assert o.overview == "Short overview paragraph."
    f = o.section("foundations").items
    assert [(i.text, i.depth, i.written) for i in f] == [("[[flrw-metric]]", 0, True), ("[[friedmann]]", 0, True),
                                                       ("[[fluid-equation]]", 1, True), ("Cosmological redshift", 0, False)]
    assert o.slugs() == {"flrw-metric", "friedmann", "fluid-equation"}


def test_edit_keeps_everything_else(topic):
    o = ol.Outline(topic)
    block = o.cut(o.find("friedmann")[0])                       # with its sub-item
    assert block == ["- [[friedmann]]", "  - [[fluid-equation]]"]
    o.paste(block, "Dark energy")
    o.add("New idea")
    o.add("Late-time tests", "Observations")                   # new section goes before Unsorted
    o.save()
    text = topic.read_text()
    assert "<!-- my comment stays -->" in text and "Short overview paragraph." in text
    o2 = ol.Outline(topic)
    assert [s.title for s in o2.sections] == ["Foundations", "Dark energy", "Observations", "Unsorted"]
    assert [i.text for i in o2.section("Dark energy").items] == ["Equation of state w(z)", "[[friedmann]]", "[[fluid-equation]]"]
    assert o2.section("Dark energy").items[2].depth == 1
    assert [i.text for i in o2.section("Unsorted").items] == ["Hubble tension numbers?", "New idea"]


def test_refuses_when_file_changed(topic):
    o = ol.Outline(topic)
    o.add("x")
    import os, time
    time.sleep(0.01)
    topic.write_text(topic.read_text() + "\nedited in vim\n")
    os.utime(topic, None)
    with pytest.raises(ol.OutlineError):
        o.save()
    assert "edited in vim" in topic.read_text()


def test_sync_adds_missing_and_reports_dangling(topic, site):
    added, dangling = ol.sync(site / "content", "cosmology", "en")
    assert added == [] and set(dangling) == {"flrw-metric", "fluid-equation"}   # friedmann exists in the fixture
    write(site / "content/notes/cosmology/new-note/index.en.md", "---\ntitle: New\n---\n")
    added, _ = ol.sync(site / "content", "cosmology", "en")
    assert added == ["new-note"] and "[[new-note]]" in [i.text for i in ol.Outline(topic).section("Unsorted").items]


def test_cli_topic_add_expand(site):
    r = run(app, ["topic", "new", "astro", "-t", "Astronomy"])
    assert r.exit_code == 0, r.output
    assert run(app, ["add", "Celestial sphere", "-T", "astro"]).exit_code == 0
    assert run(app, ["add", "Kepler laws", "-T", "astro", "-s", "Orbits"]).exit_code == 0
    r = run(app, ["expand", "celestial", "-T", "astro", "--no-edit"])
    assert r.exit_code == 0, r.output
    meta, _ = fm.read(site / "content/notes/astro/celestial-sphere/index.en.md")
    assert meta["title"] == "Celestial sphere" and meta["draft"] is True
    o = ol.Outline(site / "content/notes/astro/_index.en.md")
    assert [i.text for i in o.section("Unsorted").items] == ["[[celestial-sphere]]"]
    assert [s.title for s in o.sections] == ["Orbits", "Unsorted"]
    r = run(app, ["expand", "celestial", "-T", "astro", "--no-edit"])          # already written
    assert r.exit_code != 0
    r = run(app, ["topic", "list"])
    assert r.exit_code == 0 and "astro" in r.output


def test_ai_outline_and_ai_expand(site):
    r = run(app, ["topic", "new", "cosmo2", "--ai", "-y"])
    assert r.exit_code == 0, r.output
    o = ol.Outline(site / "content/notes/cosmo2/_index.en.md")
    assert [s.title for s in o.sections] == ["Foundations", "Dark energy", "Unsorted"]
    assert o.section("Foundations").items[2].text == "Fluid equation" and o.section("Foundations").items[2].depth == 1
    run(app, ["add", "Cosmological redshift", "-T", "cosmo2"])
    r = run(app, ["expand", "redshift", "-T", "cosmo2", "--ai", "-y", "--no-edit"])
    assert r.exit_code == 0, r.output
    meta, body = fm.read(site / "content/notes/cosmo2/cosmological-redshift/index.en.md")
    assert meta["ai_assisted"] is True and meta["draft"] is True and "[!CHECK]" in body
