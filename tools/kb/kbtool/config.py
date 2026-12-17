"""Settings: ~/.config/kb/config.toml (or $KB_CONFIG), all keys optional.

    site   = "~/myUniverse/workflow/30_Content_House/personal-website/site"
    inbox  = "~/myUniverse/workflow/30_Content_House/kb-inbox"   # private: raw chats
    editor = "code"
    lang   = "en"              # default note language
    ai     = "claude -p"       # command that reads a prompt on stdin, prints the answer
    push   = true              # kb publish pushes after committing
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:          # Python 3.10 (tests)
    import tomli as tomllib          # type: ignore

TOOL_DIR = Path(__file__).resolve().parents[1]        # site/tools/kb
DEFAULT_SITE = TOOL_DIR.parents[1]                    # site/


@dataclass
class Config:
    site: Path
    inbox: Path
    editor: str = "code"
    lang: str = "en"
    ai: str = "claude -p"
    push: bool = True

    @property
    def content(self) -> Path:
        return self.site / "content"


def config_path() -> Path:
    return Path(os.environ.get("KB_CONFIG", "~/.config/kb/config.toml")).expanduser()


def load() -> Config:
    data: dict = {}
    p = config_path()
    if p.exists():
        data = tomllib.loads(p.read_text(encoding="utf-8"))
    site = Path(os.environ.get("KB_SITE") or data.get("site") or DEFAULT_SITE).expanduser()
    inbox = Path(os.environ.get("KB_INBOX") or data.get("inbox")
                 or "~/myUniverse/workflow/30_Content_House/kb-inbox").expanduser()
    return Config(site=site, inbox=inbox, editor=str(data.get("editor", "code")),
                  lang=str(data.get("lang", "en")), ai=str(data.get("ai", "claude -p")),
                  push=bool(data.get("push", True)))
