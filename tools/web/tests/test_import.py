from pathlib import Path

from typer.testing import CliRunner

from webtool import fm, obsidian, outline as ol
from webtool.cli import app
from conftest import write

NOTE = """
---
tags: [physics/cosmology, Hubble]
aliases: [H0]
---
# Hubble tension

Intro with [[The Friedmann equations]] and [[friedmann|FE]] and [[Unknown note#Part]]. #observations
Inline `#notatag [[x]]` stays.

> [!info]- Background
> The rate disagrees. ^abc123

%% private comment
over lines %%
status:: draft

![[plot data.png|400]]
![](attachments/fig%201.png)
![[Other note]]

```dataview
TABLE file.name
```

```python
# a comment, [[not a link]]
```
"""


def make_vault(tmp: Path):
    v = tmp / "vault"
    n = write(v / "Cosmo/Hubble tension.md", NOTE)
    (v / "attachments").mkdir(parents=True)
    (v / "attachments/plot data.png").write_bytes(b"PNG1")
    (v / "attachments/fig 1.png").write_bytes(b"PNG2")
    write(tmp / "ready/Ready one.md", "Ready text\n")
    return v, n


def test_convert_note(site, tmp_path):
    v, n = make_vault(tmp_path)
    res = obsidian.convert_note(n, v, site / "content")
    b = res.body
    assert "[[friedmann|The Friedmann equations]]" in b and "[[friedmann|FE]]" in b
    assert "Unknown note › Part" in b and res.unlinked == ["Unknown note"]
    assert "`#notatag [[x]]`" in b
    assert "> [!NOTE] Background" in b and "^abc123" not in b
    assert "private comment" not in b and "status::" not in b and "dataview" not in b
    assert "![400](plot-data.png)" not in b and "![plot data](plot-data.png)" in b
    assert "![](fig-1.png)" in b
    assert "Other note" in b and res.embeds == ["Other note"]
    assert "# a comment, [[not a link]]" in b
    assert "#observations" not in b
    assert res.meta["tags"] == ["physics-cosmology", "hubble", "observations"]
    assert res.meta["title"] == "Hubble tension"


def test_import_command_leaves_vault_untouched(site, tmp_path):
    v, n = make_vault(tmp_path)
    before = {p: p.read_bytes() for p in v.rglob("*") if p.is_file()}
    r = CliRunner().invoke(app, ["import", "Hubble", "-T", "cosmology", "--no-edit"])
    assert r.exit_code == 0, r.output
    page = site / "content/notes/cosmology/hubble-tension/index.en.md"
    meta, body = fm.read(page)
    assert meta["source"] == "obsidian" and meta["draft"] is True and meta["origin"] == "Cosmo/Hubble tension.md"
    assert (page.parent / "plot-data.png").read_bytes() == b"PNG1"
    assert "[[hubble-tension]]" in [i.text for i in ol.Outline(site / "content/notes/cosmology/_index.en.md").section("Unsorted").items]
    assert {p: p.read_bytes() for p in v.rglob("*") if p.is_file()} == before
    # a second import needs --force, which only replaces the same note's page
    r = CliRunner().invoke(app, ["import", "Hubble", "-T", "cosmology", "--no-edit"])
    assert r.exit_code != 0
    r = CliRunner().invoke(app, ["import", "Hubble", "-T", "cosmology", "--no-edit", "--force"])
    assert r.exit_code == 0, r.output


def test_ready_folder_listed_first(site, tmp_path):
    v, _ = make_vault(tmp_path)
    items = obsidian.notes(v, tmp_path / "ready")
    assert items[0][1] == "ready/Ready one.md" and items[0][2] is True
