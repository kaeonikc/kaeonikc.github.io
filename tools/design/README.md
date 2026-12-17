# Design tools

| Tool | Use |
|---|---|
| `contrast.py` | `python3 tools/design/contrast.py` → WCAG check of every colour pair in `tokens.css`, light + dark. Exit 1 on failure |
| `shoot.py` | `python3 tools/design/shoot.py --label before` … `--label after --compare before` → screenshots in `.design/shots/`, side-by-side page `.design/compare-before-after.html` |
| `pages.yaml` | Pages to capture |

One-time setup on the Mac:

```bash
pip install playwright
python3 -m playwright install chromium
```

`.design/` is git-ignored. The style guide (`/styleguide/`) is a draft: visible in `hugo server -D` and in `shoot.py`, never in the published site.
