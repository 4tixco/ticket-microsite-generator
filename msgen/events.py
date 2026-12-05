"""Event sources and filtering.

Adapters
--------
file      A local JSON list (used by the sample site and for offline builds).
json_url  An HTTP JSON feed. The URL comes from an environment variable named in
          the config (``source.url_env``), never from the config itself.

Both return the same normalized records, so the renderer never cares where the
data came from.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import urllib.request

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def today_in(tz_name: str) -> dt.date:
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo(tz_name)).date()
    except Exception:  # tz data missing: fall back to the machine's local date
        return dt.date.today()


def normalize(raw: dict, today: dt.date) -> dict | None:
    """Return a clean event dict or None when the record is unusable."""
    if "date" in raw:
        date = dt.date.fromisoformat(raw["date"])
    elif "days_from_today" in raw:
        date = today + dt.timedelta(days=int(raw["days_from_today"]))
    else:
        return None
    if not raw.get("title") or not raw.get("venue") or not raw.get("url_path"):
        return None
    title = re.sub(r"\s+", " ", str(raw["title"])).strip()
    return {
        "id": str(raw.get("id") or raw["url_path"]),
        "venue": raw["venue"],
        "title": title,
        "date": date,
        "time": (raw.get("time") or "").strip(),
        "url_path": raw["url_path"],
        "dates": int(raw.get("dates") or 0),  # >0 marks a multi-date roll-up
    }


def load_raw(cfg: dict) -> list[dict]:
    src = cfg["source"]
    adapter = src["adapter"]
    if adapter == "file":
        path = os.path.join(cfg["_base_dir"], src["path"])
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)["events"]
    if adapter == "json_url":
        url = os.environ.get(src.get("url_env", "EVENTS_FEED_URL"), "")
        if not url:
            raise RuntimeError(f"set ${src.get('url_env', 'EVENTS_FEED_URL')} to your events feed URL")
        req = urllib.request.Request(url, headers={"User-Agent": "msgen/1.0"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            return json.loads(resp.read().decode("utf-8"))["events"]
    raise RuntimeError(f"unknown adapter: {adapter}")


def load_events(cfg: dict, today: dt.date) -> list[dict]:
    events = []
    for raw in load_raw(cfg):
        ev = normalize(raw, today)
        if ev:
            events.append(ev)
    return events


def future_only(events: list[dict], today: dt.date) -> list[dict]:
    """Keep strictly future dates (today is dropped so a stale date never shows)."""
    out = [e for e in events if e["date"] > today]
    out.sort(key=lambda e: (e["date"], e["time"], e["id"]))
    return out


def fingerprint(events: list[dict]) -> list[str]:
    return sorted(f"{e['id']}|{e['title']}|{e['date'].isoformat()}|{e['time']}" for e in events)


def date_label(ev: dict, today: dt.date) -> str:
    d = ev["date"]
    label = f"{DAYS[d.weekday()]}, {MONTHS[d.month - 1]} {d.day}"
    return label + (f", {d.year}" if d.year != today.year else "")


def snapshot_label(d: dt.date) -> str:
    return f"{dt.date(d.year, d.month, 1).strftime('%B')} {d.day}, {d.year}"
