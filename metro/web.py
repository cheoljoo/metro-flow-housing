"""web/: static pages from metro/site/ plus data.js made from data/summary.json (served by ../webserver as /metro_flow/)."""

import json
from pathlib import Path

from . import DATA, WEB

SITE = Path(__file__).parent / "site"


def put(name, text):
    """Replace one file at once, so that the server never sends half of it."""
    building = WEB / f"{name}.tmp"
    building.write_text(text, encoding="utf-8")
    building.replace(WEB / name)


def build():
    summary = json.loads((DATA / "summary.json").read_text(encoding="utf-8"))
    # '<' is escaped so that no name coming from an API can end a script
    payload = json.dumps(summary, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    WEB.mkdir(exist_ok=True)
    put("data.js", f"const D={payload};\n")
    # past forecasts are large and only the region page draws them
    past = (DATA / "history.json").read_text(encoding="utf-8").replace("<", "\\u003c")
    put("history.js", f"const H={past};\n")
    for path in sorted(SITE.iterdir()):
        put(path.name, path.read_text(encoding="utf-8"))
    print(f"{WEB}: " + ", ".join(sorted(p.name for p in SITE.iterdir())))
