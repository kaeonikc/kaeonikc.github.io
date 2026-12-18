"""Settings: ~/.config/web/config.toml (or $WEB_CONFIG), all keys optional.

    site   = "~/myUniverse/workflow/30_Content_House/personal-website/site"
    inbox  = "~/myUniverse/workflow/30_Content_House/web-inbox"   # private: raw chats
    vault  = "~/myUniverse/workflow/30_Content_House/02_Knowledge_Base"   # Obsidian (read only)
    ready  = "~/myUniverse/workflow/30_Content_House/03_Ready_to_Publish" # offered first by `web import`
    editor = "vim"             # --code uses VS Code for one run; $EDITOR is used when this is not set
    lang   = "en"              # default note language; topic outlines live in _index.<lang>.md
    ai     = "claude -p"       # command that reads a prompt on stdin and prints the answer
    push   = true              # web publish pushes after committing

An old ~/.config/kb/config.toml is still read if the new file does not exist yet.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:          # Python 3.10 (tests)
    import tomli as tomllib          # type: ignore

TOOL_DIR = Path(__file__).resolve().parents[1]        # site/tools/web
DEFAULT_SITE = TOOL_DIR.parents[1]                    # site/
HOUSE = Path("~/myUniverse/workflow/30_Content_House").expanduser()


@dataclass
class Config:
    site: Path
    inbox: Path
    vault: Path
    ready: Path
    mycv: Path = HOUSE / "mycv"        # the cv tool's folder (CV + publications data)
    editor: str = "vim"
    lang: str = "en"
    ai: str = "claude -p"
    push: bool = True
    source: str = ""                   # which config file was read ("" = defaults)

    @property
    def content(self) -> Path:
        return self.site / "content"


def config_path() -> Path:
    return Path(os.environ.get("WEB_CONFIG", "~/.config/web/config.toml")).expanduser()


def legacy_path() -> Path:
    return Path("~/.config/kb/config.toml").expanduser()


def _default_inbox() -> Path:
    new, old = HOUSE / "web-inbox", HOUSE / "kb-inbox"
    return old if old.exists() and not new.exists() else new        # keep using an existing kb inbox


def load() -> Config:
    data: dict = {}
    src = ""
    for p in (config_path(),) + (() if "WEB_CONFIG" in os.environ else (legacy_path(),)):
        if p.exists():
            data, src = tomllib.loads(p.read_text(encoding="utf-8")), str(p)
            break
    site = Path(os.environ.get("WEB_SITE") or data.get("site") or DEFAULT_SITE).expanduser()
    inbox = Path(os.environ.get("WEB_INBOX") or data.get("inbox") or _default_inbox()).expanduser()
    editor = data.get("editor") or os.environ.get("EDITOR") or "vim"
    return Config(site=site, inbox=inbox,
                  vault=Path(data.get("vault") or HOUSE / "02_Knowledge_Base").expanduser(),
                  ready=Path(data.get("ready") or HOUSE / "03_Ready_to_Publish").expanduser(),
                  mycv=Path(data.get("mycv") or HOUSE / "mycv").expanduser(),
                  editor=str(editor), lang=str(data.get("lang", "en")), ai=str(data.get("ai", "claude -p")),
                  push=bool(data.get("push", True)), source=src)
