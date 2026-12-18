"""Small git helpers for web publish."""
from __future__ import annotations

import subprocess
from pathlib import Path


class GitError(RuntimeError):
    pass


def run(site: Path, *args: str, check: bool = True) -> str:
    r = subprocess.run(["git", *args], cwd=site, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {(r.stderr or r.stdout).strip()}")
    return r.stdout


def changed(site: Path, paths: list[Path]) -> list[str]:
    out = run(site, "status", "--porcelain", "--", *[str(p) for p in paths])
    return [l[3:] for l in out.splitlines() if l.strip()]


def commit(site: Path, paths: list[Path], message: str) -> str:
    run(site, "add", "--", *[str(p) for p in paths])
    staged = run(site, "diff", "--cached", "--name-only").split()
    if not staged:
        return ""
    run(site, "commit", "-m", message)
    return run(site, "rev-parse", "--short", "HEAD").strip()


def push(site: Path) -> str:
    r = subprocess.run(["git", "push"], cwd=site, capture_output=True, text=True)
    if r.returncode == 0:
        return "pushed"
    if "rejected" in r.stderr or "fetch first" in r.stderr or "non-fast-forward" in r.stderr:
        run(site, "pull", "--rebase")
        run(site, "push")
        return "pulled (rebase) and pushed"
    raise GitError(f"git push: {r.stderr.strip()}")


def remote_repo(site: Path) -> str:
    """'owner/name' from the origin URL (https or ssh)."""
    url = run(site, "remote", "get-url", "origin", check=False).strip()
    import re
    m = re.search(r"github\.com[:/]([^/]+/[^/.]+?)(?:\.git)?$", url)
    return m.group(1) if m else ""
