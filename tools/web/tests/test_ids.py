import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from webtool import cli, fm, ids, outline as ol
from webtool.cli import app
from conftest import write

R = CliRunner()


def run(*args):
    r = R.invoke(app, list(args))
    return r


@pytest.fixture
def full(site, tmp_path):
    write(site / "content/notes/cosmology/_index.en.md",
          "---\ntitle: Cosmology\n---\nIntro\n\n## Foundations\n- [[friedmann]]\n- Cosmic redshift\n\n## Unsorted\n- Inflation\n")
    write(site / "content/notes/cosmology/friedmann/index.th.md", "---\ntitle: สมการฟรีดมันน์\ndraft: true\n---\nx\n")
    write(site / "content/notes/cosmology/older/index.en.md", "---\ntitle: Older note\ndate: 2020-01-01\ndraft: true\n---\nx\n")
    write(site / "content/blog/2026/why-typst/index.en.md", "---\ntitle: Why Typst\ndate: 2026-03-01\ndraft: true\n---\nx\n")
    write(tmp_path / "inbox/2026-12-01-hubble.raw.md", "---\ntitle: Hubble tension\ncaptured: 2026-12-01\n---\nx\n")
    write(tmp_path / "vault/Physics/Scale factor.md", "x\n")
    return site


def by(refs, kind):
    return {r.title: r.id for r in refs if r.kind == kind}


def test_assign_all_and_stable(full, tmp_path):
    refs = ids.assign_all(vault=True)
    pages = by(refs, "page")
    assert pages["Older note"] == "1"                        # oldest first
    assert set(pages.values()) == {"1", "2", "3"}
    assert by(refs, "topic") == {"Cosmology": "t1"}
    assert by(refs, "inbox") == {"Hubble tension": "i1"}
    assert set(by(refs, "idea")) == {"Cosmic redshift", "Inflation"}
    assert by(refs, "vault") == {"Scale factor": "v1"}
    # translations share one id; only an `id:` line was added
    en = fm.read(full / "content/notes/cosmology/friedmann/index.en.md")[0]
    th = fm.read(full / "content/notes/cosmology/friedmann/index.th.md")[0]
    assert en["id"] == th["id"] and list(en)[:2] == ["title", "id"]
    assert "label" not in en
    # second run: nothing changes, no file rewritten
    mt = {p: p.stat().st_mtime_ns for p in (full / "content").rglob("*.md")}
    assert ids.assign_all(vault=True) == refs or by(ids.assign_all(vault=True), "page") == pages
    assert {p: p.stat().st_mtime_ns for p in (full / "content").rglob("*.md")} == mt
    # the vault is never written
    assert (tmp_path / "vault/Physics/Scale factor.md").read_text() == "x\n"


def test_ids_never_reused(full):
    ids.assign_all()
    p = full / "content/notes/cosmology/older/index.en.md"
    meta, body = fm.read(p)
    meta["id"] = 40                                           # hand-set: counter follows
    fm.write(p, meta, body)
    write(full / "content/notes/cosmology/new-a/index.en.md", "---\ntitle: A\n---\nx\n")
    assert by(ids.assign_all(), "page")["A"] == "41"
    import shutil
    shutil.rmtree(full / "content/notes/cosmology/new-a")     # deleted: 41 is not given again
    write(full / "content/notes/cosmology/new-b/index.en.md", "---\ntitle: B\n---\nx\n")
    assert by(ids.assign_all(), "page")["B"] == "42"


def test_resolve(full):
    ids.assign_all()
    refs = ids.scan()
    fr = next(r for r in refs if r.key == "notes/cosmology/friedmann")
    assert [r.key for r in ids.resolve(None, fr.id)] == [fr.key]
    assert [r.kind for r in ids.resolve(None, "t1")] == ["topic"]
    assert [r.key for r in ids.resolve(None, "friedmann")] == ["notes/cosmology/friedmann"]
    assert [r.key for r in ids.resolve(None, "ฟรีดมันน์")] == ["notes/cosmology/friedmann"]   # Thai title
    assert ids.resolve(None, "i1")[0].title == "Hubble tension"
    assert ids.resolve(None, "nothing-like-this") == []


def test_route():
    assert cli._route(["web", "12"]) == ["web", "open", "12"]
    assert cli._route(["web", "list"]) == ["web", "list"]
    assert cli._route(["web", "--help"]) == ["web", "--help"]
    assert cli._route(["web"]) == ["web"]


def test_route_typo(full):
    with pytest.raises(SystemExit):
        cli._route(["web", "pubish"])


def test_list_shows_ids(full):
    r = run("list")
    assert r.exit_code == 0, r.output
    for s in ("t1", "Cosmology", "Inflation", "i1", "Hubble tension", "Why Typst"):
        assert s in r.output
    assert "Older note" in r.output
    r = run("list", "--plain")
    assert any(l.split("\t")[:2] == ["t1", "topic"] for l in r.output.splitlines())
    r = run("list", "--vault")
    assert "v1" in r.output and "Scale factor" in r.output


def test_open_and_cd(full, tmp_path, monkeypatch):
    cfgf = tmp_path / "web.toml"
    cfgf.write_text(cfgf.read_text().replace('editor = "true"', 'editor = "vim"'))
    ids.assign_all(vault=True)
    calls = []
    monkeypatch.setattr(cli.subprocess, "run", lambda cmd, *a, **k: calls.append(cmd))
    fr = ids.resolve(None, "friedmann")[0]
    r = run("open", fr.id)
    assert r.exit_code == 0, r.output
    assert calls[-1][-1].endswith("friedmann/index.en.md")
    run("open", fr.id, "-l", "th")
    assert calls[-1][-1].endswith("friedmann/index.th.md")
    pid = next(r.id for r in ids.scan() if r.kind == "idea" and r.title == "Inflation")
    run("open", pid)
    outline = full / "content/notes/cosmology/_index.en.md"
    line = outline.read_text().split("\n").index("- Inflation") + 1
    assert calls[-1][-2:] == [f"+{line}", str(outline)]
    run("open", "v1")
    assert "-R" in calls[-1]
    assert run("cd", "--print", fr.id).output.strip() == str(fr.folder)
    assert run("cd", "--print", "t1").output.strip() == str(full / "content/notes/cosmology")
    assert run("cd", "--print", "i1").output.strip() == str(tmp_path / "inbox")
    assert Path(run("open", "-p", "why-typst").output.strip()).parent.name == "why-typst"


def test_commands_accept_ids(full, monkeypatch):
    ids.assign_all()
    pid = next(r.id for r in ids.scan() if r.kind == "idea" and r.title == "Inflation")
    r = run("expand", pid, "--slug", "inflation", "--no-edit")
    assert r.exit_code == 0, r.output
    meta = fm.read(full / "content/notes/cosmology/inflation/index.en.md")[0]
    assert meta["id"] and str(meta["id"]) in r.output
    # the expanded idea now leads to its page
    assert ids.resolve(None, pid)[0].key == "notes/cosmology/inflation"
    # topics by t-ID
    r = run("add", "Dark energy", "-T", "t1")
    assert r.exit_code == 0 and "Dark energy" in [i.text for i in ol.Outline(full / "content/notes/cosmology/_index.en.md").items]
    # new pages get the next id
    r = run("new", "cosmology/flrw", "--no-edit")
    assert fm.read(full / "content/notes/cosmology/flrw/index.en.md")[0]["id"] > meta["id"]


def test_check_finds_duplicate(full):
    ids.assign_all()
    import shutil
    shutil.copytree(full / "content/notes/cosmology/older", full / "content/notes/cosmology/older-copy")
    assert any("also used by" in m for _, m in ids.problems())
    r = run("ids", "--fix")
    assert "fixed" in r.output
    assert not ids.problems()


def test_edit_opens_main_language_without_asking(full, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(cli.subprocess, "run", lambda cmd, *a, **k: calls.append(cmd))
    cfgf = tmp_path / "web.toml"
    cfgf.write_text(cfgf.read_text().replace('editor = "true"', 'editor = "vim"'))
    r = run("edit", "friedmann")                    # en + th versions: no question, the main language opens
    assert r.exit_code == 0, r.output
    assert calls[-1][-1].endswith("friedmann/index.en.md")
    run("edit", "friedmann", "-l", "th")
    assert calls[-1][-1].endswith("friedmann/index.th.md")
