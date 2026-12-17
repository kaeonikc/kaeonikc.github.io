import subprocess

from typer.testing import CliRunner

from kbtool import fm
from kbtool.cli import app
from conftest import write

run = CliRunner().invoke


def test_new_note_and_topic(site):
    r = run(app, ["new", "quantum/schrodinger", "--no-edit"], input="Quantum mechanics\n")
    assert r.exit_code == 0, r.output
    meta, _ = fm.read(site / "content/notes/quantum/schrodinger/index.en.md")
    assert meta["draft"] is True and meta["topic"] == "quantum" and meta["ai_assisted"] is False
    tmeta, _ = fm.read(site / "content/notes/quantum/_index.en.md")
    assert tmeta["title"] == "Quantum mechanics"
    assert run(app, ["new", "quantum/schrodinger", "--no-edit"]).exit_code != 0     # never overwrite
    assert run(app, ["new", "quantum/Bad Slug", "--no-edit"]).exit_code != 0


def test_grab_from_file_and_dedupe(site, tmp_path):
    src = write(tmp_path / "chat.html", '<user-query><p>Explain the Hubble tension</p></user-query>'
                '<model-response><p>Local <span data-math="H_0">H0</span> measurements.</p></model-response>')
    r = run(app, ["grab", "--from", str(src)])
    assert r.exit_code == 0, r.output
    inbox = tmp_path / "inbox"
    raws = list(inbox.glob("*.raw.md"))
    assert len(raws) == 1 and raws[0].name.endswith("explain-the-hubble-tension.raw.md")
    assert raws[0].with_name(raws[0].name.replace(".raw.md", ".raw.html")).exists()
    meta, body = fm.read(raws[0])
    assert meta["math"] == 1 and "$H_0$" in body and meta["source"] == "gemini"
    r = run(app, ["grab", "--from", str(src)])
    assert r.exit_code != 0 and "already grabbed" in r.output


def test_polish_writes_draft_and_never_overwrites(site, tmp_path):
    src = write(tmp_path / "chat.md", "## Q\n\nWhat is the Hubble tension?\n\n## A\n\nIt is a disagreement.\n")
    assert run(app, ["grab", "--from", str(src), "--source", "ai-mode"]).exit_code == 0
    r = run(app, ["polish", "hubble", "--topic", "cosmology"])
    assert r.exit_code == 0, r.output
    note = site / "content/notes/cosmology/hubble-tension-explained/index.en.md"
    meta, body = fm.read(note)
    assert meta["title"] == "Hubble Tension Explained" and meta["draft"] is True
    assert meta["ai_assisted"] is True and meta["source"] == "ai-mode" and meta["tags"] == ["cosmology", "observations"]
    assert body.lstrip().startswith("## Background") and "Sure!" not in body and "[!CHECK]" in body
    raw = next((tmp_path / "inbox").glob("*.raw.md"))
    assert fm.read(raw)[0]["polished_to"].endswith("index.en.md")
    note.write_text(note.read_text() + "\nMy own edit.\n")
    r = run(app, ["polish", "hubble", "--topic", "cosmology"])
    assert r.exit_code == 0 and "My own edit." in note.read_text()
    assert note.with_name("index.en.polish-new.md").exists()


def test_translate_pairs_pages(site):
    r = run(app, ["translate", "friedmann", "--to", "th"])
    assert r.exit_code == 0, r.output
    th = site / "content/notes/cosmology/friedmann/index.th.md"
    meta, body = fm.read(th)
    assert meta["title"] == "สมการฟรีดมันน์" and meta["draft"] is True and meta["translationKey"] == "friedmann"
    assert fm.read(th.with_name("index.en.md"))[0]["translationKey"] == "friedmann"


def test_publish_refuses_check_then_publishes_and_pushes(gitsite, monkeypatch):
    from kbtool import check as checks
    monkeypatch.setattr(checks, "hugo_build", lambda site, drafts=True: (True, ""))
    p = write(gitsite / "content/notes/cosmology/tension/index.en.md", """
        ---
        title: Tension
        date: 2026-12-01
        draft: true
        ai_assisted: true
        ---
        Text [[friedmann]].

        > [!CHECK] verify
        """)
    r = run(app, ["publish", "tension", "--yes"])
    assert r.exit_code != 0 and "[!CHECK]" in r.output
    p.write_text(p.read_text().replace("> [!CHECK] verify\n", ""))
    r = run(app, ["publish", "tension", "--yes", "--push"])
    assert r.exit_code == 0, r.output
    meta, _ = fm.read(p)
    assert meta["draft"] is False and meta["verified"] and meta["lastmod"]
    log = subprocess.run(["git", "log", "--oneline", "-1", "origin/main"], cwd=gitsite, capture_output=True, text=True).stdout
    assert "publish: Tension" in log


def test_cite_appends_and_rebuilds_json(site, monkeypatch):
    from kbtool import cli
    monkeypatch.setattr(cli, "_fetch", lambda url, accept: "@article{Riess_2022, author = {Riess, Adam G. and Yuan, W.},"
                        " title = {A Comprehensive Measurement}, year = {2022}, doi = {10.3847/2041-8213/ac5c5b}}")
    r = run(app, ["cite", "10.3847/2041-8213/ac5c5b"])
    assert r.exit_code == 0, r.output
    assert "riess2022" in r.output and "@article{riess2022," in (site / "refs.bib").read_text()
    assert '"riess2022"' in (site / "data/refs.json").read_text()
    r = run(app, ["cite", "10.3847/2041-8213/ac5c5b"])
    assert r.exit_code != 0 and "already in refs.bib" in r.output


def test_list_and_doctor(site):
    assert run(app, ["list"]).exit_code == 0
    r = run(app, ["doctor"])
    assert r.exit_code == 0 and "inbox is private" in r.output
