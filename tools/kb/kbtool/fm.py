"""Front matter (YAML between --- lines), round-trip: comments and key order kept."""
from __future__ import annotations

import io
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap

_yaml = YAML()
_yaml.preserve_quotes = True
_yaml.width = 4096


class FrontMatterError(ValueError):
    pass


def split(text: str) -> tuple[CommentedMap, str]:
    """Return (meta, body). Text without front matter gives an empty map."""
    if not text.startswith("---"):
        return CommentedMap(), text
    lines = text.split("\n")
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            head = "\n".join(lines[1:i])
            body = "\n".join(lines[i + 1:])
            try:
                meta = _yaml.load(head) if head.strip() else CommentedMap()
            except Exception as e:  # noqa: BLE001
                raise FrontMatterError(f"front matter is not valid YAML: {e}") from e
            if not isinstance(meta, dict):
                raise FrontMatterError("front matter must be a mapping")
            return meta, body
    raise FrontMatterError("front matter starts with --- but has no closing ---")


def dumps(meta: dict) -> str:
    buf = io.StringIO()
    _yaml.dump(meta, buf)
    return buf.getvalue()


def join(meta: dict, body: str) -> str:
    body = body if body.startswith("\n") else "\n" + body
    return "---\n" + dumps(meta) + "---" + body


def read(path: Path) -> tuple[CommentedMap, str]:
    return split(path.read_text(encoding="utf-8"))


def write(path: Path, meta: dict, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(join(meta, body), encoding="utf-8")


def new_map(**kv) -> CommentedMap:
    m = CommentedMap()
    for k, v in kv.items():
        m[k] = v
    return m
