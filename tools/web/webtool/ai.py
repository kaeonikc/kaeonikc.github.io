"""Run the AI command (default `claude -p`): prompt on stdin, answer on stdout."""
from __future__ import annotations

import re
import shlex
import shutil
import subprocess
from pathlib import Path

from . import config

PROMPTS = config.TOOL_DIR / "prompts"


class AIError(RuntimeError):
    pass


def estimate(text: str) -> tuple[int, int]:
    """(words, ≈ tokens). Thai has no spaces, so Thai characters are counted at ~2.5 per token."""
    thai = len(re.findall(r"[\u0E00-\u0E7F]", text))
    words = len(text.split())
    return words, int(len(re.sub(r"[\u0E00-\u0E7F]", "", text).split()) * 1.35 + thai / 2.5)


def confirm(text: str, what: str, yes: bool = False) -> bool:
    """Ask before spending tokens; `yes` (the -y flag) skips the question."""
    import typer
    words, tokens = estimate(text)
    msg = f"This uses Claude: ~{words:,} words (~{tokens:,} tokens) from {what}. Continue?"
    if yes:
        typer.echo(msg + " [yes: -y]")
        return True
    return typer.confirm(msg, default=False)


def prompt(name: str, **values) -> str:
    text = (PROMPTS / f"{name}.md").read_text(encoding="utf-8")
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", str(v))
    return text


def run(cmd: str, text: str, cwd: Path, timeout: int = 900) -> str:
    argv = shlex.split(cmd)
    if not argv or not shutil.which(argv[0]):
        raise AIError(f"AI command {argv[0] if argv else cmd!r} not found. Install Claude Code, "
                      f"or set `ai = \"...\"` in {config.config_path()}")
    try:
        r = subprocess.run(argv, input=text, capture_output=True, text=True, cwd=cwd, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise AIError(f"AI command took longer than {timeout // 60} min") from e
    if r.returncode != 0:
        raise AIError(f"AI command failed ({r.returncode}): {(r.stderr or r.stdout).strip()[:800]}")
    out = r.stdout.strip()
    if not out:
        raise AIError("AI command returned nothing (signed in? try `claude` once interactively)")
    return out


def extract_document(out: str) -> str:
    """The model may wrap the note in ```markdown fences or add chatter; keep the document."""
    m = re.search(r"```(?:markdown|md)?\n(---\n.*?)\n```", out, flags=re.S)
    if m:
        return m.group(1).strip() + "\n"
    i = out.find("---\n")
    return (out[i:] if i >= 0 else out).strip() + "\n"



