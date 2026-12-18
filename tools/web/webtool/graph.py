"""Local knowledge-graph analysis (no AI, no network).

* nodes: one per page bundle (languages collapsed), plus topics and unwritten outline items
* edges: [[wiki-links]], slug links and /notes/... links between notes; topic membership
* similarity: character 3–5-gram TF-IDF + cosine (works for Thai without word splitting)
* suggestions: unlinked title mentions, similar-but-unlinked notes, ideas worth writing, thin topics
* clustering: average-link agglomerative grouping, named by the most shared words
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from . import check, content, outline as ol

STOP = set("""the and for with from into that this what when which where how why are was were has have had not but
its their them they you your our can will may also more most such than then there these those each other
using used use via about between over under within without into onto upon per than very much many some any
note notes study topic introduction overview basic basics part chapter section equation equations""".split())


@dataclass
class Node:
    id: str                 # bundle key 'notes/topic/slug', 'topic:<name>', 'idea:<topic>:<n>'
    kind: str               # note | post | page | topic | idea
    title: str
    topic: str = ""
    slug: str = ""
    status: str = ""        # published | draft | planned
    langs: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    summary: str = ""
    text: str = ""
    url: str = ""


@dataclass
class Graph:
    nodes: dict[str, Node]
    links: set[tuple[str, str]]          # note -> note
    members: list[tuple[str, str]]       # topic -> note/idea
    broken: list[tuple[str, str]]        # (source id, target as written)

    def degree(self) -> dict[str, tuple[int, int]]:
        out, inn = Counter(), Counter()
        for a, b in self.links:
            out[a] += 1
            inn[b] += 1
        return {n: (inn[n], out[n]) for n in self.nodes}


def plain_text(body: str) -> str:
    t = check.strip_code(body)
    t = re.sub(r"\$\$.*?\$\$", " ", t, flags=re.S)
    t = re.sub(r"\$[^$\n]*\$", " ", t)
    t = re.sub(r"\{\{<.*?>\}\}", " ", t)
    t = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", t)
    t = re.sub(r"\[\[([^\]]+)\]\]", r"\1", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"^>\s*\[![A-Z]+\]", "", t, flags=re.M)
    return re.sub(r"[#>*_`|\[\]()-]+", " ", t)



def build(root: Path, lang: str = "en", with_ideas: bool = True, published_only: bool = False) -> Graph:
    pages = content.pages(root, sections=tuple(d.name for d in root.iterdir() if d.is_dir()))
    by_key: dict[str, list[content.Page]] = defaultdict(list)
    for p in pages:
        by_key[p.key_path].append(p)
    nodes: dict[str, Node] = {}
    for key, versions in by_key.items():
        versions.sort(key=lambda p: (p.lang != lang, p.lang))
        main = versions[0]
        draft = all(p.draft for p in versions)
        if published_only and draft:
            continue
        kind = {"notes": "note", "blog": "post"}.get(main.section, "page")
        topic = main.bundle.parent.name if main.section == "notes" and main.bundle.parent.name != "notes" else ""
        nodes[key] = Node(key, kind, main.title, topic, main.slug, "draft" if draft else "published",
                          sorted(p.lang for p in versions), [str(t) for t in (main.meta.get("tags") or [])],
                          str(main.meta.get("summary") or ""), " ".join(plain_text(p.body) for p in versions),
                          ("/" if main.lang == lang else f"/{main.lang}/") + key + "/")
    slugs = content.slug_index(root)
    links, broken = set(), []
    for key, versions in by_key.items():
        if key not in nodes:
            continue
        for p in versions:
            body = check.strip_code(p.body)
            targets = check.WIKI_RE.findall(body) + [m[0] for m in check.MDLINK_RE.findall(body)]
            targets += re.findall(r"\]\(/(?:[a-z]{2}/)?(notes/[a-z0-9/-]+?)/?(?:#[^)]*)?\)", body)
            for t in targets:
                hits = slugs.get(t.strip("/"))
                if hits:
                    tk = hits[0].key_path
                    if tk != key and tk in nodes:
                        links.add((key, tk))
                elif "/" not in t or t.startswith("notes/"):
                    broken.append((key, t))
    members = []
    for tp in ol.topics(root):
        path = ol.outline_file(root, tp, lang)
        o = ol.Outline(path)
        tid = f"topic:{tp}"
        nodes[tid] = Node(tid, "topic", str(o.meta.get("title") or tp), tp, tp, "", url=f"/notes/{tp}/")
        for n in nodes.values():
            if n.kind == "note" and n.topic == tp:
                members.append((tid, n.id))
        if with_ideas:
            for i, it in enumerate(o.items):
                if not it.written:
                    iid = f"idea:{tp}:{i}"
                    nodes[iid] = Node(iid, "idea", re.sub(r"[*_`$]", "", it.text), tp, status="planned",
                                      summary=it.section)
                    members.append((tid, iid))
    return Graph(nodes, links, members, broken)


# ---------------------------------------------------------------- similarity

def _grams(text: str) -> Counter:
    """Features: English words (stopwords out, plural -s folded) + word pairs; Thai: character 3-grams."""
    c = Counter()
    low = text.lower()
    words = [w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w
             for w in re.findall(r"[a-z][a-z0-9-]{2,}", low) if w not in STOP]
    c.update(words)
    c.update(f"{a} {b}" for a, b in zip(words, words[1:]))
    for run in re.findall(r"[\u0E00-\u0E7F]+", low):
        c.update(run[i:i + 3] for i in range(max(1, len(run) - 2)))
    return c


def tfidf(docs: dict[str, str]) -> dict[str, dict[str, float]]:
    grams = {k: _grams(v) for k, v in docs.items()}
    df = Counter(g for c in grams.values() for g in c)
    n = len(docs)
    vecs = {}
    for k, c in grams.items():
        v = {g: (1 + math.log(f)) * (math.log((n + 1) / (df[g] + 1)) + 1) for g, f in c.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        vecs[k] = {g: x / norm for g, x in v.items()}
    return vecs


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(g, 0.0) for g, x in a.items())


def cluster(vecs: dict[str, dict[str, float]], threshold: float = 0.15) -> list[list[str]]:
    groups = [[k] for k in vecs]
    sim = {(a, b): cosine(vecs[a], vecs[b]) for a in vecs for b in vecs if a < b}
    s = lambda a, b: sim.get((a, b)) if a < b else sim.get((b, a), 0.0)   # noqa: E731
    while len(groups) > 1:
        best, pair = threshold, None
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                avg = sum(s(a, b) or 0.0 for a in groups[i] for b in groups[j]) / (len(groups[i]) * len(groups[j]))
                if avg > best:
                    best, pair = avg, (i, j)
        if not pair:
            break
        i, j = pair
        groups[i] += groups.pop(j)
    return groups


def group_name(texts: list[str], fallback: str) -> str:
    docs = [set(w for w in re.findall(r"[a-z][a-z-]{3,}", t.lower()) if w not in STOP) for t in texts]
    c = Counter(w for d in docs for w in d)
    common = [w for w, n in c.most_common(3) if n >= max(2, len(texts) // 2)]
    return " and ".join(w.capitalize() for w in common[:2]) or fallback


# ---------------------------------------------------------------- suggestions

@dataclass
class Suggestion:
    kind: str          # mention | similar | write | thin | orphan
    source: str
    target: str = ""
    score: float = 0.0
    detail: str = ""


def suggest(g: Graph, limit: int = 25) -> list[Suggestion]:
    notes = {k: n for k, n in g.nodes.items() if n.kind in ("note", "post")}
    linked = g.links | {(b, a) for a, b in g.links}
    out: list[Suggestion] = []
    for a, na in notes.items():
        low = na.text.lower()
        for b, nb in notes.items():
            if a == b or (a, b) in g.links:
                continue
            t = nb.title.lower()
            if len(t) >= 6 and t in low:
                out.append(Suggestion("mention", a, b, 1.0, f"mentions “{nb.title}” without linking it"))
    vecs = tfidf({k: f"{n.title} {n.summary} {n.text}" for k, n in notes.items()})
    sims = sorted(((cosine(vecs[a], vecs[b]), a, b) for a in notes for b in notes if a < b and (a, b) not in linked),
                  reverse=True)
    for score, a, b in sims[:limit]:
        if score >= 0.15:
            out.append(Suggestion("similar", a, b, round(score, 2), "similar content, not linked"))
    for k, n in g.nodes.items():
        if n.kind == "idea":
            hits = [x for x, m in notes.items() if len(n.title) >= 4 and n.title.lower() in m.text.lower()]
            if len(hits) >= 2:
                out.append(Suggestion("write", k, "", len(hits), f"idea “{n.title}” is mentioned in {len(hits)} notes"))
    deg = g.degree()
    for k, n in notes.items():
        if n.kind == "note" and deg[k] == (0, 0):
            out.append(Suggestion("orphan", k, "", 0, "no links in or out"))
    for k, n in g.nodes.items():
        if n.kind == "topic":
            written = sum(1 for t, m in g.members if t == k and g.nodes[m].kind == "note")
            if written < 2:
                out.append(Suggestion("thin", k, "", written, f"only {written} written note(s)"))
    return out


def to_json(g: Graph) -> dict:
    return {
        "nodes": [{"id": n.id, "kind": n.kind, "title": n.title, "topic": n.topic, "status": n.status,
                   "url": n.url, "langs": n.langs} for n in g.nodes.values()],
        "links": [{"source": a, "target": b, "kind": "link"} for a, b in sorted(g.links)]
                 + [{"source": a, "target": b, "kind": "member"} for a, b in g.members],
    }
