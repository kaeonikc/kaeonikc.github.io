import asyncio

from webtool import config, fm, outline as ol
from webtool.tui import WebApp
from conftest import write

TOPIC = """
---
title: Cosmology
---
Overview.

## Foundations
- [[friedmann]]
- Cosmological redshift

## Unsorted
- Hubble tension numbers?
"""


def _go(app, kind, text):
    for n in app._all_nodes():
        d = n.data or {}
        if d.get("kind") == kind and (text in str(n.label)):
            app.tw.move_cursor(n)
            return n
    raise AssertionError(f"{kind} {text!r} not in tree")


def test_tui_capture_new_move_expand_undo(site):
    write(site / "content/notes/cosmology/_index.en.md", TOPIC)
    path = site / "content/notes/cosmology/_index.en.md"

    async def go():
        app = WebApp(config.load())
        async with app.run_test(size=(140, 40)) as pilot:
            labels = [str(n.label) for n in app._all_nodes()]
            assert any("Cosmology" in l for l in labels) and any("Cosmological redshift" in l for l in labels)
            # a: quick capture
            _go(app, "topic", "Cosmology"); await pilot.pause()
            await pilot.press("a"); await pilot.pause()
            await pilot.press(*"Scale factor"); await pilot.press("enter"); await pilot.pause()
            assert "Scale factor" in [i.text for i in ol.Outline(path).section("Unsorted").items]
            # o on a section: new idea there
            _go(app, "section", "Foundations"); await pilot.pause()
            await pilot.press("o"); await pilot.press(*"FLRW metric"); await pilot.press("enter"); await pilot.pause()
            assert "FLRW metric" in [i.text for i in ol.Outline(path).section("Foundations").items]
            # dd + p: move "Hubble tension numbers?" under Foundations
            _go(app, "item", "Hubble tension"); await pilot.pause()
            await pilot.press("d", "d"); await pilot.pause()
            assert app.marked and app.marked["text"] == "Hubble tension numbers?"
            _go(app, "section", "Foundations"); await pilot.pause()
            await pilot.press("p"); await pilot.pause()
            o = ol.Outline(path)
            assert "Hubble tension numbers?" in [i.text for i in o.section("Foundations").items]
            assert "Hubble tension numbers?" not in [i.text for i in o.section("Unsorted").items]
            # u: undo the move
            await pilot.press("u"); await pilot.pause()
            assert "Hubble tension numbers?" in [i.text for i in ol.Outline(path).section("Unsorted").items]
            # x: expand an idea into a draft note
            _go(app, "item", "Cosmological redshift"); await pilot.pause()
            await pilot.press("x"); await pilot.pause()
            await pilot.press("enter"); await pilot.pause(0.3)
            assert (site / "content/notes/cosmology/cosmological-redshift/index.en.md").exists()
            assert "[[cosmological-redshift]]" in [i.text for i in ol.Outline(path).section("Foundations").items]
            # ?: help opens and closes
            await pilot.press("question_mark"); await pilot.pause()
            await pilot.press("escape"); await pilot.pause()
            await pilot.press("q")
    asyncio.run(go())
