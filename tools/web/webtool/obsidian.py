"""Obsidian vault note → site note (web import). The vault is the workshop, the site is the shelf:
the vault is only ever read, never written.

Converted locally:
  [[Note]] [[Note|alias]] [[Note#Heading]]  → [[site-slug|text]] if the site has that note, else plain text
  ![[image.png|300]]  ![](rel/img.png)       → image copied into the page bundle, ![](image.png)
  ![[Other note]]                            → a link (embeds are not copied), reported
  > [!info]- Title                           → > [!NOTE] Title (types mapped to the site's blocks)
  #tags in text and tags: in front matter    → front matter tags (slugified); inline #tags removed
  %%comments%%, ^block-ids, dataview blocks and key:: value fields → removed
"""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import content, fm

IMG_EXT = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif", ".pdf"}
CALLOUT_MAP = {"note": "NOTE", "info": "NOTE", "abstract": "NOTE", "summary": "NOTE", "tldr": "NOTE", "todo": "NOTE",
               "question": "NOTE", "help": "NOTE", "faq": "NOTE", "quote": "NOTE", "cite": "NOTE",
               "tip": "TIP", "hint": "TIP", "success": "TIP", "check": "TIP", "done": "TIP",
               "important": "IMPORTANT", "warning": "WARNING", "attention": "WARNING",
               "caution": "CAUTION", "failure": "CAUTION", "fail": "CAUTION", "missing": "CAUTION",
               "danger": "CAUTION", "error": "CAUTION", "bug": "CAUTION",
               "example": "EXAMPLE", "definition": "DEFINITION", "theorem": "THEOREM", "proof": "PROOF"}
FENCE_RE = re.compile(r"^(```|~~~)")


@dataclass
class Imported:
    meta: dict
    body: str
    images: list[tuple[Path, str]] = field(default_factory=list)   # (vault file, name in bundle)
    unlinked: list[str] = field(default_factory=list)              # [[links]] with no site note
    missing: list[str] = field(default_factory=list)               # images not found in the vault
    embeds: list[str] = field(default_factory=list)                # ![[note]] turned into links


def _md_files(root: Path) -> list[Path]:
    if not root or not root.is_dir():
        return []
    files = [p for p in root.rglob("*.md") if not any(x.startswith(".") for x in p.relative_to(root).parts)]
    return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)


def notes(vault: Path, ready: Path | None) -> list[tuple[Path, str, bool]]:
    """[(file, label, is_ready)]: the ready-to-publish folder first, then the vault, newest first."""
    out, seen = [], set()
    for root, is_ready in ((ready, True), (vault, False)):
        for f in _md_files(root):
            if f in seen:
                continue
            seen.add(f)
            out.append((f, str(f.relative_to(root.parent if is_ready else root)), is_ready))
    return out


def _find_file(vault: Path, name: str, near: Path) -> Path | None:
    name = name.strip()
    for cand in (near.parent / name, vault / name):
        if cand.is_file():
            return cand
    base = Path(name).name
    hits = [p for p in vault.rglob(base) if p.is_file() and not any(x.startswith(".") for x in p.relative_to(vault).parts)]
    return hits[0] if hits else None


def _site_slug(target: str, idx: dict, by_title: dict) -> str | None:
    t = target.strip()
    for key in (t, content.slugify(t), t.lower()):
        if key and key in idx and len(idx[key]) == 1:
            return idx[key][0].key_path.split("/")[-1]
    hit = by_title.get(t.lower())
    return hit


def _strip_code(text: str, fn) -> str:
    """Apply fn to text outside fenced code blocks and inline code."""
    out, buf, in_fence = [], [], False
    for line in text.split("\n"):
        if FENCE_RE.match(line.strip()):
            if not in_fence:
                out.append(fn("\n".join(buf))); buf = []
            in_fence = not in_fence
            out.append(line)
            continue
        (out if in_fence else buf).append(line)
    out.append(fn("\n".join(buf)))
    return "\n".join(x for x in out)


def _outside_inline_code(s: str, fn) -> str:
    parts = re.split(r"(`[^`\n]+`)", s)
    return "".join(p if p.startswith("`") and p.endswith("`") and len(p) > 1 else fn(p) for p in parts)


def convert_note(path: Path, vault: Path, site_content: Path) -> Imported:
    raw = path.read_text(encoding="utf-8")
    try:
        meta, body = fm.split(raw)
    except fm.FrontMatterError:
        meta, body = {}, raw
    idx = content.slug_index(site_content)
    by_title = {}
    for pages in idx.values():
        for pg in pages:
            by_title.setdefault(str(pg.title).lower(), pg.key_path.split("/")[-1])
    res = Imported({}, "")
    tags: list[str] = []
    for t in (meta.get("tags") or []) if isinstance(meta.get("tags"), list) else str(meta.get("tags") or "").split(","):
        if str(t).strip():
            tags.append(str(t).strip().lstrip("#"))

    # dataview blocks and %%comments%% (may span lines)
    body = re.sub(r"^```(?:dataview|dataviewjs|tasks)\b.*?^```[ \t]*$\n?", "", body, flags=re.S | re.M)
    body = re.sub(r"%%.*?%%", "", body, flags=re.S)

    def text_part(s: str) -> str:
        s = re.sub(r"^[A-Za-z][\w -]*::[ \t].*\n?", "", s, flags=re.M)               # dataview key:: value
        s = re.sub(r"[ \t]+\^[A-Za-z0-9-]+[ \t]*$", "", s, flags=re.M)              # ^block-id at line end
        s = re.sub(r"^\^[A-Za-z0-9-]+[ \t]*\n?", "", s, flags=re.M)

        def callout(m):
            kind = m.group(2).lower()
            mapped = CALLOUT_MAP.get(kind, "NOTE")
            title = m.group(4).strip()
            return f"{m.group(1)}[!{mapped}]" + (f" {title}" if title else "")
        s = re.sub(r"^(>\s*)\[!([A-Za-z-]+)\]([+-]?)[ \t]*(.*)$", callout, s, flags=re.M)

        def line_fn(seg: str) -> str:
            def embed(m):
                target, opt = m.group(1), m.group(2)
                name = target.split("#")[0].strip()
                if Path(name).suffix.lower() in IMG_EXT:
                    f = _find_file(vault, name, path)
                    if f is None:
                        res.missing.append(name)
                        return f"![{Path(name).stem}]({content.slugify(Path(name).stem) or 'image'}{Path(name).suffix.lower()})"
                    dest = _bundle_name(f, res)
                    alt = opt if opt and not opt.isdigit() and not re.fullmatch(r"\d+x\d+", opt) else Path(name).stem
                    return f"![{alt}]({dest})"
                res.embeds.append(name)
                n = len(res.unlinked)
                out = link(name, None, target)
                del res.unlinked[n:]                       # reported as an embed, not twice
                return out

            def link(name, alias, full=None):
                slug = _site_slug(name, idx, by_title)
                text = alias or (full or name).replace("#", " › ")
                if slug:
                    return f"[[{slug}|{text}]]"
                res.unlinked.append(name)
                return text

            seg = re.sub(r"!\[\[([^\]|]+)(?:\|([^\]]*))?\]\]", embed, seg)
            seg = re.sub(r"\[\[([^\]|#]+)(#[^\]|]*)?(?:\|([^\]]*))?\]\]",
                         lambda m: link(m.group(1), m.group(3), (m.group(1) + (m.group(2) or "")) if m.group(2) else None), seg)

            def md_img(m):
                alt, src = m.group(1), m.group(2).strip()
                if re.match(r"^[a-z]+://", src) or src.startswith("/"):
                    return m.group(0)
                from urllib.parse import unquote
                f = _find_file(vault, unquote(src), path)
                if f is None:
                    res.missing.append(src)
                    return m.group(0)
                return f"![{alt}]({_bundle_name(f, res)})"
            seg = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", md_img, seg)

            def tag(m):
                tags.append(m.group(2))
                return m.group(1)
            seg = re.sub(r"(^|[\s(])#([A-Za-z\u0E00-\u0E7F][\w\u0E00-\u0E7F/-]*)", tag, seg)
            return seg

        lines = []
        for l in s.split("\n"):
            if re.match(r"^#{1,6}\s", l):                    # headings: keep, but convert links
                lines.append("#" * len(l.split(" ")[0]) + " " + _outside_inline_code(l.split(" ", 1)[1], lambda x: re.sub(
                    r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]", lambda m: m.group(2) or m.group(1), x)))
            else:
                lines.append(_outside_inline_code(l, line_fn))
        s = "\n".join(lines)
        s = re.sub(r"^[ \t]+$", "", s, flags=re.M)
        return s

    body = _strip_code(body, text_part)
    body = re.sub(r"\n{3,}", "\n\n", body).strip() + "\n"

    title = str(meta.get("title") or path.stem)
    clean_tags, seen = [], set()
    for t in tags:
        s = content.slugify(t.replace("/", "-")) or t.lower()
        if s and s not in seen:
            seen.add(s); clean_tags.append(s)
    res.meta = {"title": title, "summary": str(meta.get("summary") or meta.get("description") or ""),
                "tags": clean_tags}
    res.body = body
    return res


def _bundle_name(f: Path, res: Imported) -> str:
    stem = content.slugify(f.stem) or "image"
    name = f"{stem}{f.suffix.lower()}"
    used = {n for _, n in res.images}
    for src, n in res.images:
        if src == f:
            return n
    k = 2
    while name in used:
        name, k = f"{stem}-{k}{f.suffix.lower()}", k + 1
    res.images.append((f, name))
    return name


def copy_images(res: Imported, bundle: Path) -> None:
    bundle.mkdir(parents=True, exist_ok=True)
    for src, name in res.images:
        shutil.copy2(src, bundle / name)                    # copy: the vault file stays as it is
