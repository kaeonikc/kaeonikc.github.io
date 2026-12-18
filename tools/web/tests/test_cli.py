import subprocess

from typer.testing import CliRunner

from webtool import fm
from webtool.cli import app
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
    r = run(app, ["polish", "hubble", "--topic", "cosmology", "-y"])
    assert r.exit_code == 0, r.output
    note = site / "content/notes/cosmology/hubble-tension-explained/index.en.md"
    meta, body = fm.read(note)
    assert meta["title"] == "Hubble Tension Explained" and meta["draft"] is True
    assert meta["ai_assisted"] is True and meta["source"] == "ai-mode" and meta["tags"] == ["cosmology", "observations"]
    assert body.lstrip().startswith("## Background") and "Sure!" not in body and "[!CHECK]" in body
    raw = next((tmp_path / "inbox").glob("*.raw.md"))
    assert fm.read(raw)[0]["polished_to"].endswith("index.en.md")
    note.write_text(note.read_text() + "\nMy own edit.\n")
    r = run(app, ["polish", "hubble", "--topic", "cosmology", "-y"])
    assert r.exit_code == 0 and "My own edit." in note.read_text()
    assert note.with_name("index.en.polish-new.md").exists()


def test_translate_pairs_pages(site):
    r = run(app, ["translate", "friedmann", "--to", "th", "-y"])
    assert r.exit_code == 0, r.output
    th = site / "content/notes/cosmology/friedmann/index.th.md"
    meta, body = fm.read(th)
    assert meta["title"] == "สมการฟรีดมันน์" and meta["draft"] is True and meta["translationKey"] == "friedmann"
    assert fm.read(th.with_name("index.en.md"))[0]["translationKey"] == "friedmann"


def test_publish_refuses_check_then_publishes_and_pushes(gitsite, monkeypatch):
    from webtool import check as checks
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
    from webtool import cli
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


def test_ai_asks_first_and_no_means_nothing_written(site, tmp_path):
    src = write(tmp_path / "chat.md", "## Q\n\nWhat is the Hubble tension?\n\n## A\n\nA disagreement.\n")
    assert run(app, ["grab", "--from", str(src)]).exit_code == 0
    r = run(app, ["polish", "hubble", "--topic", "cosmology"], input="n\n")
    assert r.exit_code != 0 and "This uses Claude: ~" in r.output and "tokens" in r.output
    assert not list((site / "content/notes/cosmology").glob("*/index.en.md"))[1:]   # only friedmann exists


def test_editor_default_vim_and_code_flag(site, monkeypatch):
    from webtool import cli, config
    calls = []
    monkeypatch.setattr(cli.shutil, "which", lambda n: "/bin/" + n)
    monkeypatch.setattr(cli.subprocess, "run", lambda cmd, **k: calls.append(cmd))
    monkeypatch.delenv("EDITOR", raising=False)
    c = config.load()
    c.editor = config.load().editor
    path = site / "content/notes/cosmology/friedmann/index.en.md"
    cli._open_editor(c, path)
    cli._open_editor(c, path, code=True)
    assert calls[1][0] == "code" and calls[0][-1] == str(path)


def test_config_defaults_vim_and_reads_old_kb_config(tmp_path, monkeypatch):
    from webtool import config
    monkeypatch.delenv("EDITOR", raising=False)
    monkeypatch.setenv("WEB_CONFIG", str(tmp_path / "none.toml"))
    assert config.load().editor == "vim"
    monkeypatch.setenv("EDITOR", "nano")
    assert config.load().editor == "nano"                     # $EDITOR when config sets none
    monkeypatch.delenv("WEB_CONFIG")
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".config/kb").mkdir(parents=True)
    (tmp_path / ".config/kb/config.toml").write_text('editor = "emacs"\n')
    c = config.load()
    assert c.editor == "emacs" and c.source.endswith("kb/config.toml")


def test_hide_and_show(gitsite):
    from webtool import fm
    note = gitsite / "content/notes/cosmology/friedmann/index.en.md"
    write(gitsite / "content/blog/2026/guide/index.en.md",
          "---\ntitle: Guide\ndate: 2026-12-01\ndraft: false\n---\nSee [[friedmann|the equations]].\n")
    import subprocess
    subprocess.run(["git", "add", "-A"], cwd=gitsite, check=True)
    subprocess.run(["git", "commit", "-qm", "guide"], cwd=gitsite, check=True)
    r = run(app, ["hide", "friedmann", "-y"])
    assert r.exit_code == 0, r.output
    assert fm.read(note)[0]["draft"] is True
    assert "links to it" in r.output and "committed" in r.output
    log = subprocess.run(["git", "log", "-1", "--format=%s"], cwd=gitsite, capture_output=True, text=True).stdout
    assert log.startswith("hide: The Friedmann equations")
    r = run(app, ["hide", "friedmann", "-y"])
    assert "already private" in r.output
    # a public page linking to a private one: a warning, not an error
    r = run(app, ["check"])
    assert "private page 'friedmann'" in " ".join(r.output.split()) and r.exit_code == 0, r.output


def test_push_sends_everything_and_refuses_private_data(gitsite, monkeypatch):
    import subprocess
    from webtool import check as checks
    monkeypatch.setattr(checks, "hugo_build", lambda site, drafts=True, production=False: (True, ""))
    assert "nothing to send" in run(app, ["push", "-y"]).output
    write(gitsite / "themes/acad/x.css", "a{}\n")
    write(gitsite / "content/notes/cosmology/draft-one/index.en.md", "---\ntitle: D\ndate: 2026-01-01\ndraft: true\n---\n[[nowhere]]\n")
    r = run(app, ["push", "-y", "-m", "theme tweak"])
    assert r.exit_code == 0, r.output
    assert "theme (1)" in r.output and "stay off the live site" in r.output and "pushed" in r.output
    log = subprocess.run(["git", "log", "-1", "--format=%s"], cwd=gitsite, capture_output=True, text=True).stdout
    assert log.strip() == "theme tweak"
    remote = subprocess.run(["git", "log", "origin/main", "-1", "--format=%s"], cwd=gitsite, capture_output=True, text=True).stdout
    assert remote.strip() == "theme tweak"
    # a phone number in a draft still blocks: the GitHub repo is public
    write(gitsite / "content/notes/cosmology/draft-one/index.en.md", "---\ntitle: D\ndate: 2026-01-01\ndraft: true\n---\ncall 081 234 5678\n")
    r = run(app, ["push", "-y"])
    assert r.exit_code != 0 and "nothing was sent" in r.output
    # a failing live build blocks too
    write(gitsite / "content/notes/cosmology/draft-one/index.en.md", "---\ntitle: D\ndate: 2026-01-01\ndraft: true\n---\nok\n")
    monkeypatch.setattr(checks, "hugo_build", lambda site, drafts=True, production=False: (False, "ERROR boom"))
    r = run(app, ["push", "-y"])
    assert r.exit_code != 0 and "live build would fail" in r.output
