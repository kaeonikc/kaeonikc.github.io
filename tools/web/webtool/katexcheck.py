"""Check formulas with the same KaTeX the site uses (Hugo's transform.ToMath), locally, in a
throw-away Hugo site. Returns the formulas KaTeX rejects, so they can be fixed before publishing."""
from __future__ import annotations

import html as htmlmod
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

TEMPLATE = """{{- range $i, $f := hugo.Data.f -}}
{{- with try (transform.ToMath $f.tex (dict "displayMode" $f.d "throwOnError" true)) -}}
{{- with .Err }}ERR|{{ $i }}|{{ . }}
{{ end -}}{{- end -}}{{- end -}}OK
"""


def check(items: list[tuple[str, bool]], hugo: str = "hugo") -> list[tuple[str, str]] | None:
    """[(tex, display)] → [(tex, error)]; None when Hugo is not installed."""
    exe = shutil.which(hugo)
    if exe is None:
        return None
    if not items:
        return []
    with tempfile.TemporaryDirectory(prefix="web-katex-") as d:
        d = Path(d)
        (d / "hugo.toml").write_text('baseURL = "/"\ndisableKinds = ["page","section","taxonomy","term","rss","sitemap","404","robotsTXT"]\n')
        (d / "data").mkdir()
        (d / "data" / "f.json").write_text(json.dumps([{"tex": t, "d": disp} for t, disp in items]), encoding="utf-8")
        (d / "layouts").mkdir()
        (d / "layouts" / "home.html").write_text(TEMPLATE)
        r = subprocess.run([exe, "--quiet", "-s", str(d), "-d", str(d / "public")], capture_output=True, text=True)
        out = d / "public" / "index.html"
        if r.returncode != 0 or not out.exists():
            return [("(KaTeX check)", (r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else "hugo failed")]
        bad = []
        for line in htmlmod.unescape(out.read_text(encoding="utf-8")).splitlines():
            if line.startswith("ERR|"):
                _, i, msg = line.split("|", 2)
                msg = msg.split("ParseError:")[-1].strip() if "ParseError:" in msg else msg.strip()
                bad.append((items[int(i)][0], msg))
        return bad
