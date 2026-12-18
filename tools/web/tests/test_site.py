import os
import stat
from pathlib import Path

import pytest
from typer.testing import CliRunner

from webtool import cli, ids, sitetree, siteswitch
from webtool.cli import app
from conftest import write

R = CliRunner()

HUGO = """title = 'Site'
theme = "acad"
# my own comment, keep me
[menus]
  [[menus.main]]
    identifier = "notes"
    pageRef = "/notes"
    weight = 10
  [[menus.main]]
    identifier = "teaching"
    pageRef = "/teaching"
    weight = 30
  [[menus.main]]
    identifier = "cv"
    pageRef = "/cv"
    weight = 60
  [[menus.main]]
    identifier = "about"
    pageRef = "/about"
    weight = 70
  [[menus.main]]
    identifier = "talks"
    pageRef = "/talks"
    weight = 80

[params]
  author =   "me"      # odd spacing stays

# ---- CV page on/off
[[cascade]]
  [cascade.build]
    render = "always"
    list = "always"
  [cascade.target]
    path = "{/cv,/cv/**}"
"""


@pytest.fixture
def ws(site):
    (site / "hugo.toml").write_text(HUGO)
    write(site / "content/_index.en.md", "---\ntitle: Home\n---\n")
    write(site / "content/teaching/_index.en.md", "---\ntitle: Teaching\n---\n")
    write(site / "content/cv/_index.en.md", "---\ntitle: CV\n---\n")
    write(site / "content/about/index.en.md", "---\ntitle: About\n---\nhi [cv](/cv/)\n")
    write(site / "content/search/index.en.md", "---\ntitle: Search\n---\n")
    write(site / "themes/acad/i18n/en.toml", 'notes = "Notes"\nteaching = "Teaching"\ncv = "CV"\nabout = "About"\n')
    write(site / "themes/acad/i18n/th.toml", 'notes = "บันทึก"\ncv = "ประวัติ"\n')
    write(site / "data/cv.json", '{"en": {"updated": "Nov 2026", "sections": [{"id": "publications", "kind": "pubs",'
                                 ' "groups": [{"items": [1, 2, 3]}]}]}}')
    write(site / "static/cv/cv-en.pdf", "%PDF")
    return site


def test_sections_order_and_status(ws):
    secs = sitetree.sections(cli.config.load())
    assert [s["dir"] for s in secs] == ["", "notes", "teaching", "cv", "about", "talks", "search"]
    st = {s["dir"]: s["status"] for s in secs}
    assert st == {"": "live", "notes": "live", "teaching": "empty", "cv": "live", "about": "live",
                  "talks": "missing", "search": "live"}
    assert [s["menu"] for s in secs][-1] is False
    assert next(s for s in secs if s["dir"] == "cv")["label_th"] == "ประวัติ"
    assert sitetree.cv_info(ws)["pubs"] == 3


def test_section_ids_stable(ws):
    refs = ids.assign_all()
    sid = {r.key: r.id for r in refs if r.kind == "section"}
    assert sid["home"] == "s1" and sid["notes"] == "s2" and sid["search"] == "s7"
    write(ws / "content/projects/_index.en.md", "---\ntitle: P\n---\n")
    sid2 = {r.key: r.id for r in ids.assign_all() if r.kind == "section"}
    assert {k: v for k, v in sid2.items() if k != "projects"} == sid and sid2["projects"] == "s8"
    assert ids.parse("s3") == ("section", "s3")


def test_switch_append_toggle_and_keep_bytes(ws):
    before = (ws / "hugo.toml").read_text()
    r = siteswitch.set_switch(ws, "teaching", False)
    after = (ws / "hugo.toml").read_text()
    assert r.changed and r.appended and after.startswith(before)
    assert sitetree.switches(ws)["teaching"] == "never"
    siteswitch.set_switch(ws, "teaching", True)
    on = (ws / "hugo.toml").read_text()
    diff = [l for l in zip(after.splitlines(), on.splitlines()) if l[0] != l[1]]
    assert len(diff) == 2                                    # only render/list lines
    assert not siteswitch.set_switch(ws, "teaching", True).changed
    # the existing CV block is edited in place
    siteswitch.set_switch(ws, "cv", False)
    t = (ws / "hugo.toml").read_text()
    assert t.count("[[cascade]]") == 2 and '# my own comment, keep me' in t and 'author =   "me"      # odd spacing stays' in t
    assert next(s for s in sitetree.sections(cli.config.load()) if s["dir"] == "cv")["status"] == "hidden"


def test_switch_refusals(ws):
    with pytest.raises(siteswitch.SwitchError):
        siteswitch.set_switch(ws, "", False)
    (ws / "hugo.toml").write_text("title = 'x\n")             # invalid TOML: untouched
    with pytest.raises(siteswitch.SwitchError):
        siteswitch.set_switch(ws, "teaching", False)
    assert (ws / "hugo.toml").read_text() == "title = 'x\n"


def test_switch_crlf_and_no_trailing_newline(ws):
    (ws / "hugo.toml").write_bytes(HUGO.replace("\n", "\r\n").rstrip("\r\n").encode())
    siteswitch.set_switch(ws, "teaching", False)
    raw = (ws / "hugo.toml").read_bytes()
    assert b"\r\n[[cascade]]\r\n" in raw and b"\n[[cascade]]\n" not in raw.replace(b"\r\n", b"")


def test_site_command(ws):
    r = R.invoke(app, ["site"])
    assert r.exit_code == 0, r.output
    for s in ("Notes", "Teaching", "CV", "/about/", "no folder", "not in the menu", "Search"):
        assert s in r.output
    r = R.invoke(app, ["site", "cv"])
    assert "3 publications" not in r.output and "1 PDF" in r.output and "web site cv off" in r.output
    r = R.invoke(app, ["site", "teaching", "off", "-y"])
    assert r.exit_code == 0, r.output and "hidden" in r.output
    assert sitetree.switches(ws)["teaching"] == "never"
    r = R.invoke(app, ["site", "teaching", "off", "-y"])
    assert "already hidden" in r.output
    r = R.invoke(app, ["site", "cv", "off", "-y"])
    assert "content/about/index.en.md links to /cv/" in r.output.replace("\n", " ") or "links to /cv/" in r.output
    assert R.invoke(app, ["site", "teaching", "maybe"]).exit_code != 0


def test_open_and_cd_sections(ws, tmp_path, monkeypatch):
    ids.assign_all()
    calls = []
    monkeypatch.setattr(cli.subprocess, "run", lambda cmd, *a, **k: calls.append(cmd))
    cfgf = tmp_path / "web.toml"
    cfgf.write_text(cfgf.read_text() + f'mycv = "{tmp_path / "mycv"}"\n')
    write(tmp_path / "mycv/cv.yaml", "name: me\n")
    about = next(r.id for r in ids.scan() if r.kind == "section" and r.key == "about")
    R.invoke(app, ["open", about])
    assert calls[-1][-1].endswith("about/index.en.md")
    cvid = next(r.id for r in ids.scan() if r.kind == "section" and r.key == "cv")
    R.invoke(app, ["open", cvid])
    assert calls[-1][-1].endswith("mycv/cv.yaml")
    assert R.invoke(app, ["cd", "--print", cvid]).output.strip() == str(tmp_path / "mycv")
    assert R.invoke(app, ["cd", "--print", "teaching"]).output.strip() == str(ws / "content/teaching")


def test_cv_passthrough(ws, tmp_path, monkeypatch):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    fake = bin_ / "cv"
    fake.write_text('#!/bin/sh\necho "cv got: $* site=$WEB_SITE"\nexit 3\n')
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_}{os.pathsep}{os.environ['PATH']}")
    seen = []
    real = cli.subprocess.run
    monkeypatch.setattr(cli.subprocess, "run", lambda cmd, *a, **k: seen.append((cmd, k.get("env", {}).get("WEB_SITE"))) or real(cmd, *a, **k))
    r = R.invoke(app, ["cv", "add-pub", "--doi", "10.1/x"])
    assert r.exit_code == 3
    assert seen[-1][0][1:] == ["add-pub", "--doi", "10.1/x"] and seen[-1][1] == str(ws)


def test_cv_missing(ws, monkeypatch):
    monkeypatch.setattr(cli.shutil, "which", lambda name: None)
    r = R.invoke(app, ["cv", "web"])
    assert r.exit_code != 0 and "lns deploy" in r.output
