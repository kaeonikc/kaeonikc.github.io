import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

KB = Path(__file__).resolve().parents[1]
REAL_SITE = KB.parents[1]
sys.path.insert(0, str(KB))


def write(p: Path, text: str) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
    return p


@pytest.fixture
def site(tmp_path, monkeypatch):
    """A small throwaway site + private inbox + config; never the real site."""
    s = tmp_path / "site"
    write(s / "hugo.toml", "title = 't'\n")
    write(s / ".hugo-version", "0.172.3\n")
    write(s / "content/notes/_index.en.md", "---\ntitle: Notes\n---\n")
    write(s / "content/notes/cosmology/_index.en.md", "---\ntitle: Cosmology\n---\n")
    write(s / "content/notes/cosmology/friedmann/index.en.md", """
        ---
        title: The Friedmann equations
        date: 2026-11-02
        draft: false
        ---
        $$ H^2 = \\frac{8\\pi G}{3}\\rho \\label{eq:f1} $$
        See $\\eqref{eq:f1}$.
        """)
    write(s / "data/refs.json", '{"riess2022": {"type": "article"}}\n')
    shutil.copy2(REAL_SITE / "tools/refs/bib2json.py", (s / "tools/refs").mkdir(parents=True) or s / "tools/refs/bib2json.py")
    inbox = tmp_path / "inbox"
    fake = write(tmp_path / "fake_ai.py", """
        import sys
        prompt = sys.stdin.read()
        if "Propose a first, rough outline" in prompt:
            print("## Foundations\\n- FLRW metric\\n- Friedmann equations\\n  - Fluid equation\\n\\n## Dark energy\\n- Cosmological constant")
        elif "Write a first draft of one study note" in prompt:
            print("---\\ntitle: \\"Cosmological redshift\\"\\nsummary: \\"How expansion stretches light.\\"\\ntags: [cosmology]\\n---\\n## Idea\\n$1+z = a_0/a$\\n\\n> [!CHECK] sign convention")
        elif "Translate this study note" in prompt:
            print("---\\ntitle: \\"สมการฟรีดมันน์\\"\\nsummary: \\"สรุป\\"\\ntags: [cosmology]\\n---\\n## หัวข้อ\\nข้อความ $H$.")
        else:
            print("Sure! Here is the note:\\n```markdown\\n---\\ntitle: \\"Hubble Tension Explained\\"\\n"
                  "summary: \\"Why H0 values disagree.\\"\\ntags: [Cosmology, Observations]\\n---\\n"
                  "## Background\\nThe expansion rate [[friedmann]].\\n\\n> [!CHECK] verify the 5 sigma figure\\n```\\nDone.")
        """)
    cfg = write(tmp_path / "web.toml", f'site = "{s}"\ninbox = "{inbox}"\neditor = "true"\nai = "{sys.executable} {fake}"\npush = false\n'
                f'vault = "{tmp_path / "vault"}"\nready = "{tmp_path / "ready"}"\n')
    monkeypatch.setenv("WEB_CONFIG", str(cfg))
    monkeypatch.setenv("WEB_STATE", str(tmp_path / "state"))   # ID registry: never the real one
    monkeypatch.delenv("WEB_SITE", raising=False)
    monkeypatch.delenv("WEB_INBOX", raising=False)
    return s


@pytest.fixture
def gitsite(site, tmp_path):
    """The throwaway site as a git repo with a bare 'origin' to push to."""
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
    for args in (["init", "-q", "-b", "main"], ["config", "user.email", "t@t"], ["config", "user.name", "t"],
                 ["add", "-A"], ["commit", "-q", "-m", "init"], ["remote", "add", "origin", str(remote)],
                 ["push", "-q", "-u", "origin", "main"]):
        subprocess.run(["git", *args], cwd=site, check=True, capture_output=True)
    return site
