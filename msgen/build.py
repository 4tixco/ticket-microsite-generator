"""Build a site into an output directory.

State file ``.msgen-state.json`` (kept next to the output, never deployed) stores the
fingerprint of the future event set. The sitemap <lastmod> and the page's "last
updated" date only move when that set really changes, and events that are new since
the last build are pinned onto the page beyond the normal per-venue preview.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil

from . import events as ev_mod
from .render import render_site

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = ".msgen-state.json"


def build(cfg: dict, out_dir: str, today: dt.date | None = None) -> dict:
    today = today or ev_mod.today_in(cfg["site"]["timezone"])
    events = ev_mod.future_only(ev_mod.load_events(cfg, today), today)
    known = {v["slug"] for v in cfg["venues"]}
    events = [x for x in events if x["venue"] in known]

    os.makedirs(out_dir, exist_ok=True)
    state_path = os.path.join(out_dir, STATE)
    prev = {}
    if os.path.exists(state_path):
        with open(state_path, encoding="utf-8") as fh:
            prev = json.load(fh)
    fp = ev_mod.fingerprint(events)
    changed = fp != prev.get("fingerprint")
    lastmod = today.isoformat() if changed else prev.get("lastmod", today.isoformat())
    pins = {x["id"] for x in events if x["id"] not in set(prev.get("ids", []))} if prev else set()

    with open(os.path.join(ROOT, "templates", "site.html"), encoding="utf-8") as fh:
        template = fh.read()
    files = render_site(cfg, events, today, today.strftime("%Y%m%d"), pins, lastmod, template)
    for name, body in files.items():
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as fh:
            fh.write(body)
    shutil.copy2(os.path.join(ROOT, "templates", "styles.css"), os.path.join(out_dir, "styles.css"))

    with open(state_path, "w", encoding="utf-8") as fh:
        json.dump({"fingerprint": fp, "ids": [x["id"] for x in events], "lastmod": lastmod}, fh, indent=1)

    added = sorted(set(x["id"] for x in events) - set(prev.get("ids", [])))
    removed = sorted(set(prev.get("ids", [])) - set(x["id"] for x in events))
    return {"events": len(events), "changed": changed, "lastmod": lastmod, "added": added, "removed": removed, "out": out_dir}
