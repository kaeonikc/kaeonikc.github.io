import pytest
from typer.testing import CliRunner

from kbtool.cli import app
from conftest import write


def tab(line):
    """What Tab offers after `line`, as {value: hint} (the call kb.zsh makes)."""
    r = CliRunner().invoke(app, [], prog_name="kb", env={
        "_KB_COMPLETE": "complete_fish", "_TYPER_COMPLETE_FISH_ACTION": "get-args", "_TYPER_COMPLETE_ARGS": line})
    return dict((l.split("\t") + [""])[:2] for l in r.output.splitlines() if l)


def test_commands_have_whole_hints(site):
    got = tab("kb ")
    assert {"new", "grab", "polish", "publish", "doctor"} <= set(got)
    assert all(h and not h.endswith("...") for h in got.values())
    assert set(tab("kb pu")) == {"publish"}


@pytest.mark.parametrize("cmd", ["new", "edit", "serve", "list", "grab", "polish", "translate", "cite",
                                 "attach", "check", "publish"])
def test_every_option_has_a_hint(site, cmd):
    got = tab(f"kb {cmd} -")
    assert got and all(got.values()), got


def test_values_come_from_the_site(site, tmp_path):
    write(site / "content/notes/cosmology/dark-energy/index.th.md", "---\ntitle: Dark [energy]\ndraft: true\n---\n")
    write(tmp_path / "inbox/2026-12-01-hubble.raw.md", "---\ntitle: Hubble tension\n---\nx\n")
    assert tab("kb edit ") == {"friedmann": "The Friedmann equations (en)", "dark-energy": "Dark [energy] (th draft)"}
    assert set(tab("kb publish ")) == {"dark-energy"}
    assert tab("kb polish ") == {"2026-12-01-hubble": "Hubble tension (raw)"}
    assert tab("kb polish x --topic ") == {"cosmology": "Cosmology"}
    assert set(tab("kb new ")) == {"cosmology/", "blog/"}
    assert set(tab("kb translate friedmann --to ")) == {"en", "th"}
    assert set(tab("kb grab --source a")) == {"ai-mode"}


def test_same_slug_in_two_topics_uses_the_path(site):
    write(site / "content/notes/optics/friedmann/index.en.md", "---\ntitle: Other\n---\n")
    assert set(tab("kb check ")) == {"notes/cosmology/friedmann", "notes/optics/friedmann"}
