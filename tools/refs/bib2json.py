#!/usr/bin/env python3
"""Convert refs.bib -> data/refs.json for the site's {{< cite >}} shortcodes.

  python3 tools/refs/bib2json.py            # refs.bib -> data/refs.json
No dependencies. Handles @article/@book/@misc/... with {braced} or "quoted"
values, nested braces, `and`-separated authors, and {Corporate Authors}.
Exit 1 if a key is duplicated or an entry cannot be parsed.
"""
import json, re, sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[2]
SRC, DST = SITE / "refs.bib", SITE / "data/refs.json"
KEEP = ["title", "year", "journal", "booktitle", "publisher", "volume", "number",
        "pages", "doi", "eprint", "url", "note", "edition", "school"]

def entries(text):
    i = 0
    while (m := re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", re.S).search(text, i)):
        typ, key, j, depth = m.group(1).lower(), m.group(2), m.end(), 1
        start = j
        while depth and j < len(text):
            depth += {"{": 1, "}": -1}.get(text[j], 0); j += 1
        if typ not in ("comment", "string", "preamble"):
            yield typ, key, text[start:j - 1]
        i = j

def fields(body):
    out, i = {}, 0
    for m in re.finditer(r"(\w+)\s*=\s*", body):
        if m.start() < i:
            continue
        name, j = m.group(1).lower(), m.end()
        if j < len(body) and body[j] == "{":
            depth, k = 1, j + 1
            while depth and k < len(body):
                depth += {"{": 1, "}": -1}.get(body[k], 0); k += 1
            val = body[j + 1:k - 1]
        elif j < len(body) and body[j] == '"':
            k = body.index('"', j + 1) + 1; val = body[j + 1:k - 1]
        else:
            k = j
            while k < len(body) and body[k] not in ",\n": k += 1
            val = body[j:k]
        out[name] = val.strip(); i = k
    return out

def clean(s):
    s = re.sub(r"\\[`'^\"~=.]\{?(\w)\}?", r"\1", s)      # strip simple accents
    s = s.replace("\\&", "&").replace("--", "–")
    s = re.sub(r"\\(textit|emph|textbf|mathrm)\{([^}]*)\}", r"\2", s)
    return re.sub(r"\s+", " ", s.replace("{", "").replace("}", "")).strip()

def people(raw):
    out = []
    for a in re.split(r"\s+and\s+", raw.strip()):
        a = a.strip()
        if a.startswith("{") and a.endswith("}"):
            out.append({"family": clean(a), "given": ""}); continue
        a = clean(a)
        if "," in a:
            fam, giv = a.split(",", 1)
        else:
            parts = a.split(); fam, giv = parts[-1], " ".join(parts[:-1])
        out.append({"family": fam.strip(), "given": giv.strip()})
    return out

def main():
    if not SRC.exists():
        print(f"no {SRC.name}; writing empty {DST.relative_to(SITE)}")
        DST.parent.mkdir(exist_ok=True); DST.write_text("{}\n"); return 0
    refs, bad = {}, 0
    for typ, key, body in entries(SRC.read_text(encoding="utf-8")):
        if key in refs:
            print(f"duplicate key: {key}"); bad += 1; continue
        f = fields(body)
        r = {"type": typ, "authors": people(f.get("author") or f.get("editor") or "")}
        r.update({k: clean(f[k]) for k in KEEP if k in f})
        if "doi" in r: r["doi"] = re.sub(r"^https?://(dx\.)?doi\.org/", "", r["doi"])
        refs[key] = r
    DST.parent.mkdir(exist_ok=True)
    DST.write_text(json.dumps(refs, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(refs)} references -> {DST.relative_to(SITE)}")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
