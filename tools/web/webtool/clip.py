"""macOS clipboard: rich HTML if present (what Chrome/Safari put there on Cmd+C), else plain text."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys


def html() -> str | None:
    if sys.platform != "darwin" or not shutil.which("osascript"):
        return None
    r = subprocess.run(["osascript", "-e", "the clipboard as «class HTML»"], capture_output=True, text=True)
    m = re.search(r"«data HTML([0-9A-Fa-f]*)»", r.stdout)
    if r.returncode != 0 or not m or not m.group(1):
        return None
    return bytes.fromhex(m.group(1)).decode("utf-8", errors="replace")


def text() -> str:
    if sys.platform == "darwin" and shutil.which("pbpaste"):
        return subprocess.run(["pbpaste"], capture_output=True, text=True).stdout
    for cmd in (["wl-paste"], ["xclip", "-o", "-selection", "clipboard"]):
        if shutil.which(cmd[0]):
            return subprocess.run(cmd, capture_output=True, text=True).stdout
    return ""
