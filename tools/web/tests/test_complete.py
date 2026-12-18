import pytest
from typer.testing import CliRunner

from webtool.cli import app
from conftest import write


def tab(line):
    """What Tab offers after `line`, as {value: hint} (the call web.zsh makes)."""
    r = CliRunner().invoke(app, [], prog_name="web", env={
        "_WEB_COMPLETE": "complete_fish", "_TYPER_COMPLETE_FISH_ACTION": "get-args", "_TYPER_COMPLETE_ARGS": line})
    return dict((l.split("\t") + [""])[:2] for l in r.output.splitlines() if l)


def test_commands_have_whole_hints(site):
    got = tab("web ")
    assert {"new", "grab", "polish", "publish", "doctor"} <= set(got)
    assert all(h and not h.endswith("...") for h in got.values())
    assert set(tab("web pu")) == {"publish", "push"}


@pytest.mark.parametrize("cmd", ["new", "edit", "serve", "list", "grab", "polish", "translate", "cite", "add", "expand",
                                 "attach", "check", "publish", "hide", "show", "push", "help", "outline", "mv", "rename", "arrange", "map", "import", "open", "cd", "ids", "site"])
def test_every_option_has_a_hint(site, cmd):
    got = tab(f"web {cmd} -")
    assert got and all(got.values()), got


def test_values_come_from_the_site(site, tmp_path):
    write(site / "content/notes/cosmology/dark-energy/index.th.md", "---\ntitle: Dark [energy]\ndraft: true\n---\n")
    write(tmp_path / "inbox/2026-12-01-hubble.raw.md", "---\ntitle: Hubble tension\n---\nx\n")
    assert tab("web edit ") == {"friedmann": "The Friedmann equations (en)", "dark-energy": "Dark [energy] (th draft)"}
    assert set(tab("web publish ")) == {"dark-energy"}
    assert tab("web polish ") == {"2026-12-01-hubble": "Hubble tension (raw)"}
    assert tab("web polish x --topic ") == {"cosmology": "Cosmology"}
    assert set(tab("web new ")) == {"cosmology/", "blog/"}
    assert set(tab("web translate friedmann --to ")) == {"en", "th"}
    assert set(tab("web grab --source a")) == {"ai-mode"}


def test_same_slug_in_two_topics_uses_the_path(site):
    write(site / "content/notes/optics/friedmann/index.en.md", "---\ntitle: Other\n---\n")
    assert set(tab("web check ")) == {"notes/cosmology/friedmann", "notes/optics/friedmann"}


def test_new_completions(site, tmp_path):
    write(site / "content/notes/cosmology/_index.en.md",
          "---\ntitle: Cosmology\n---\nIntro\n\n## Foundations\n- [[friedmann]]\n- Cosmic redshift\n\n## Unsorted\n- Inflation\n")
    assert tab("web expand ") == {"Cosmic redshift": "idea · cosmology / Foundations", "Inflation": "idea · cosmology / Unsorted"}
    assert set(tab("web expand Inf")) == {"Inflation"}
    assert set(tab("web add x -T cosmology -s ")) == {"Foundations", "Unsorted"}
    assert set(tab("web outline ")) == {"sync", "cosmology"}
    write(tmp_path / "vault/Physics/Scale factor.md", "x\n")
    write(tmp_path / "ready/Hubble.md", "x\n")
    got = tab("web import ")
    assert list(got) == ["Hubble", "Scale factor"] and got["Hubble"].startswith("★ ready")


def test_ids_in_completion(site):
    from webtool import ids
    ids.assign_all()
    fid = next(r.id for r in ids.scan() if r.key == "notes/cosmology/friedmann")
    got = tab(f"web open {fid}")
    assert got[fid].startswith("page · The Friedmann")
    assert tab("web open t") == {} or all(k.startswith("t") for k in tab("web open t1"))
    assert "t1" in tab("web open t1")
    assert tab("web edit ")["friedmann"].startswith(f"{fid} · ")       # names still complete, ID in the hint
    assert fid in tab(f"web publish {fid}") or tab(f"web publish {fid}") == {}  # published page: not a draft
