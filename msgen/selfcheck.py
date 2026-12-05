"""QA gate for a built site. Exit status 1 on any failure.

Checks: single <h1>; JSON-LD parses; visible FAQ == FAQPage JSON-LD; every ItemList URL
is linked on the page; no past-dated rows; outbound hosts limited to an allow-list;
banned marketing words absent; no raw IP addresses; local asset references exist;
sitemap is valid and matches the canonical URL. ``--online`` also checks that
storefront links answer HTTP 200.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

from .config import storefront_host
from .events import today_in


def run_checks(cfg: dict, out_dir: str, today: dt.date | None = None, online: bool = False) -> list[str]:
    today = today or today_in(cfg["site"]["timezone"])
    bad: list[str] = []
    with open(os.path.join(out_dir, "index.html"), encoding="utf-8") as fh:
        page = fh.read()

    # structure
    if len(re.findall(r"<h1[ >]", page)) != 1:
        bad.append("page must have exactly one <h1>")
    canon = cfg["site"]["canonical"]
    if f'<link rel="canonical" href="{canon}">' not in page:
        bad.append("canonical link missing or wrong")

    # JSON-LD
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    try:
        docs = [json.loads(b.replace("<\\/", "</")) for b in blocks]
    except json.JSONDecodeError as ex:
        docs = []
        bad.append(f"JSON-LD does not parse: {ex}")
    faq = next((d for d in docs if d.get("@type") == "FAQPage"), None)
    graph = next((d for d in docs if "@graph" in d), None)
    if not faq:
        bad.append("FAQPage JSON-LD missing")
    else:
        jq = [(q["name"], q["acceptedAnswer"]["text"]) for q in faq["mainEntity"]]
        vq = [(html.unescape(a), html.unescape(b)) for a, b in re.findall(r"<details><summary>(.*?)</summary><p>(.*?)</p></details>", page, re.S)]
        if jq != vq:
            bad.append(f"visible FAQ ({len(vq)}) != JSON-LD FAQ ({len(jq)})")
    if not graph:
        bad.append("@graph JSON-LD missing")
    else:
        lst = next((x for x in graph["@graph"] if x["@type"] == "ItemList"), None)
        if lst:
            for it in lst["itemListElement"]:
                if f'href="{html.escape(it["url"], quote=True)}"' not in page:
                    bad.append(f"ItemList URL not linked on page: {it['url']}")
            if lst["numberOfItems"] != len(lst["itemListElement"]):
                bad.append("ItemList numberOfItems mismatch")

    # dates
    dates = [dt.date.fromisoformat(d) for d in re.findall(r'data-date="([^"]+)"', page)]
    if dates and min(dates) <= today:
        bad.append(f"non-future date on page: {min(dates)}")

    # links
    sf_host = storefront_host(cfg)
    allowed = {sf_host, cfg["site"]["domain"], "www." + cfg["site"]["domain"]} | set(cfg["qa"]["allowed_hosts"])
    hosts = {urlparse(u).netloc for u in re.findall(r'(?:href|action)="(https?://[^"]+)"', page)}
    for h in sorted(hosts - allowed):
        bad.append(f"unexpected outbound host: {h}")
    if re.search(r"<img[^>]+src=\"https?://", page):
        bad.append("hotlinked image")
    for a in re.findall(r'(?:src|href)="(/[^"#?]*)', page):
        if a != "/" and not os.path.exists(os.path.join(out_dir, a.lstrip("/"))):
            bad.append(f"missing local file: {a}")

    # copy rules
    visible = re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S)
    visible = html.unescape(re.sub(r"<[^>]+>", " ", visible))
    for w in cfg["qa"]["banned_words"]:
        if re.search(r"(?<![A-Za-z])" + re.escape(w) + r"(?![A-Za-z])", visible, re.I):
            bad.append(f"banned word in visible copy: {w!r}")
    if re.search(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", page):
        bad.append("IP-address-like string in page")

    # sitemap
    try:
        root = ET.parse(os.path.join(out_dir, "sitemap.xml")).getroot()
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        loc = root.find("s:url/s:loc", ns).text
        if loc != canon:
            bad.append(f"sitemap loc {loc} != canonical {canon}")
        dt.date.fromisoformat(root.find("s:url/s:lastmod", ns).text)
    except Exception as ex:  # noqa: BLE001 - any parse problem is a QA failure
        bad.append(f"sitemap invalid: {ex}")

    if online:
        for u in sorted({u for u in re.findall(r'href="(https?://[^"]+)"', page) if urlparse(u).netloc == sf_host}):
            try:
                req = urllib.request.Request(u, headers={"User-Agent": "msgen-selfcheck/1.0"})
                code = urllib.request.urlopen(req, timeout=30).status
            except Exception as ex:  # noqa: BLE001
                code = str(ex)
            if code != 200:
                bad.append(f"{code} {u}")
    return bad
