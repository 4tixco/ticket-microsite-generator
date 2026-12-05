"""Cloudflare cache purge. Credentials come from the environment only.

    CLOUDFLARE_API_TOKEN   API token with the "Cache Purge" permission
    CLOUDFLARE_ZONE_ID     zone to purge
"""
from __future__ import annotations

import json
import os
import urllib.request

API = "https://api.cloudflare.com/client/v4"
CHUNK = 30  # the purge endpoint accepts at most 30 URLs per call on most plans


def read_urls(path: str) -> list[str]:
    with open(path, encoding="utf-8") as fh:
        return [ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")]


def purge(urls: list[str], dry_run: bool = False) -> list[dict]:
    if dry_run:
        return [{"dry_run": True, "files": urls[i:i + CHUNK]} for i in range(0, len(urls), CHUNK)]
    token = os.environ.get("CLOUDFLARE_API_TOKEN", "")
    zone = os.environ.get("CLOUDFLARE_ZONE_ID", "")
    if not token or not zone:
        raise RuntimeError("set CLOUDFLARE_API_TOKEN and CLOUDFLARE_ZONE_ID (see .env.example)")
    results = []
    for i in range(0, len(urls), CHUNK):
        body = json.dumps({"files": urls[i:i + CHUNK]}).encode()
        req = urllib.request.Request(
            f"{API}/zones/{zone}/purge_cache", data=body, method="POST",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            results.append(json.loads(resp.read().decode()))
    return results
