"""IndexNow submission. Credentials come from the environment only.

    INDEXNOW_KEY    your IndexNow key (8-128 chars; also host it at /<key>.txt)
    INDEXNOW_HOST   the site host, e.g. example-tickets.test
"""
from __future__ import annotations

import json
import os
import urllib.request

ENDPOINT = "https://api.indexnow.org/indexnow"


def submit(urls: list[str], dry_run: bool = False) -> dict:
    key = os.environ.get("INDEXNOW_KEY", "")
    host = os.environ.get("INDEXNOW_HOST", "")
    if not key or not host:
        raise RuntimeError("set INDEXNOW_KEY and INDEXNOW_HOST (see .env.example)")
    payload = {"host": host, "key": key, "keyLocation": f"https://{host}/{key}.txt", "urlList": urls}
    if dry_run:
        return {"dry_run": True, "host": host, "count": len(urls)}
    req = urllib.request.Request(
        ENDPOINT, data=json.dumps(payload).encode(), method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return {"status": resp.status}
