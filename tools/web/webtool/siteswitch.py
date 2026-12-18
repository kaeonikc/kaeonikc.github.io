"""Show or hide a whole site section (`web site <section> on|off`) by editing its [[cascade]] build switch
in hugo.toml — the same mechanism as the CV switch. Only the switch lines change (or a new block is
appended); every other byte of hugo.toml stays as it was, which is verified before writing."""
from __future__ import annotations

import difflib
import os
import re
from dataclasses import dataclass
from pathlib import Path

from .sitetree import norm_target

try:
    import tomllib
except ModuleNotFoundError:          # Python < 3.11
    import tomli as tomllib          # type: ignore

HEADER = re.compile(r"^\[")              # any table header at column 0


class SwitchError(RuntimeError):
    pass


@dataclass
class Result:
    changed: bool
    diff: str
    appended: bool = False


def find_blocks(text: str) -> list[tuple[int, int, str | None]]:
    """[(start_line, end_line, target_dir)] for each [[cascade]] block (end exclusive)."""
    lines = text.splitlines(keepends=True)
    starts = [i for i, l in enumerate(lines) if re.match(r"^\[\[cascade\]\]\s*(#.*)?$", l.strip())]
    out = []
    for s in starts:
        e = s + 1
        while e < len(lines):
            st = lines[e].strip()
            if HEADER.match(st) and not st.startswith("[cascade."):
                break
            e += 1
        while e - 1 > s and (lines[e - 1].strip().startswith("#") or not lines[e - 1].strip()):
            e -= 1                              # comments just above the next header belong to it
        try:
            blk = tomllib.loads("".join(lines[s:e]))["cascade"][0]
            tgt = norm_target((blk.get("target") or {}).get("path", ""))
        except (ValueError, KeyError, IndexError, TypeError):
            tgt = None
        out.append((s, e, tgt))
    return out


def plan(text: str, section: str, on: bool) -> tuple[str, bool]:
    """New hugo.toml text and whether a block was appended."""
    want = "always" if on else "never"
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    for s, e, tgt in find_blocks(text):
        if tgt != section:
            continue
        blk = lines[s:e]
        have = {"render": False, "list": False}
        for i, l in enumerate(blk):
            m = re.match(r'^(\s*)(render|list)(\s*=\s*)"(\w+)"(.*)$', l.rstrip("\r\n"))
            if m:
                have[m.group(2)] = True
                end = l[len(l.rstrip("\r\n")):]
                blk[i] = f'{m.group(1)}{m.group(2)}{m.group(3)}"{want}"{m.group(5)}{end}'
        for key in ("render", "list"):
            if not have[key]:
                j = next((i for i, l in enumerate(blk) if l.strip() == "[cascade.build]"), None)
                if j is None:
                    raise SwitchError(f"the [[cascade]] block for /{section} has no [cascade.build]: edit hugo.toml by hand")
                indent = re.match(r"^(\s*)", blk[j]).group(1) + "  "
                blk.insert(j + 1, f'{indent}{key} = "{want}"{nl}')
        return "".join(lines[:s] + blk + lines[e:]), False
    add = (nl if text and not text.endswith(("\n", "\r\n")) else "") + nl + (
        f"# ---- /{section}/ on/off (web site {section} on|off) " + "-" * max(0, 40 - len(section)) + nl
        + f"[[cascade]]{nl}  [cascade.build]{nl}    render = \"{want}\"{nl}    list = \"{want}\"{nl}"
        + f"  [cascade.target]{nl}    path = \"{{/{section},/{section}/**}}\"{nl}")
    return text + add, True


def _check(old: str, new: str, section: str, on: bool) -> None:
    """Refuse unless the only difference is this section's switch."""
    try:
        a, b = tomllib.loads(old), tomllib.loads(new)
    except ValueError as e:
        raise SwitchError(f"hugo.toml is not valid TOML ({e}): nothing was changed") from e
    ca, cb = a.pop("cascade", []) or [], b.pop("cascade", []) or []
    if a != b:
        raise SwitchError("internal check failed (other settings would change): nothing was changed")
    other = lambda cs: [x for x in cs if norm_target((x.get("target") or {}).get("path", "")) != section]
    if other(ca) != other(cb):
        raise SwitchError("internal check failed (other switches would change): nothing was changed")
    mine = [x for x in cb if norm_target((x.get("target") or {}).get("path", "")) == section]
    want = "always" if on else "never"
    if not mine or any((x.get("build") or {}).get("render") != want for x in mine):
        raise SwitchError("internal check failed (the switch was not set): nothing was changed")


def set_switch(site: Path, section: str, on: bool, write: bool = True) -> Result:
    if not section:
        raise SwitchError("the home page cannot be switched off")
    path = site / "hugo.toml"
    raw = path.read_bytes()
    old = raw.decode("utf-8")
    try:
        tomllib.loads(old)
    except ValueError as e:
        raise SwitchError(f"hugo.toml is not valid TOML ({e}): fix it first; nothing was changed") from e
    new, appended = plan(old, section, on)
    if new == old:
        return Result(False, "")
    _check(old, new, section, on)
    diff = "".join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                                        "hugo.toml", "hugo.toml", n=1))
    if write:
        tmp = path.with_suffix(".toml.tmp")
        tmp.write_bytes(new.encode("utf-8"))
        os.chmod(tmp, path.stat().st_mode & 0o777)
        os.replace(tmp, path)
    return Result(True, diff, appended)


def links_into(site: Path, section: str) -> list[str]:
    """Pages and templates that link into /<section>/ (they would point at a missing page)."""
    rx = re.compile(r'(\]\(/{0}[/)#]|ref "/?{0}[/"]|href="/{0}/)'.format(re.escape(section)))
    hits = []
    for base in (site / "content", site / "layouts"):
        for p in base.rglob("*") if base.is_dir() else []:
            if p.is_file() and p.suffix in (".md", ".html"):
                if section in p.relative_to(site).parts[:2]:
                    continue
                try:
                    if rx.search(p.read_text(encoding="utf-8", errors="ignore")):
                        hits.append(str(p.relative_to(site)))
                except OSError:
                    pass
    return sorted(set(hits))


def own_build_override(index: Path | None) -> bool:
    """A section page with its own build/_build front matter ignores the cascade."""
    if index is None:
        return False
    from . import fm
    try:
        meta = fm.read(index)[0]
    except Exception:  # noqa: BLE001
        return False
    return "build" in meta or "_build" in meta
