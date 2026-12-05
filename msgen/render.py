"""Turn config + events into index.html, sitemap.xml and robots.txt.

The FAQ is rendered twice from ONE source: visible <details> markup and the
FAQPage JSON-LD. The self-check later proves the two are identical.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re

from .events import date_label, snapshot_label

e = html.escape
PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")


def _fill_text(text: str, cfg: dict, today: dt.date) -> str:
    """Replace {brand} {operator} {snapshot} {address} {phone} tokens inside config copy."""
    return (
        text.replace("{brand}", cfg["site"]["brand"])
        .replace("{operator}", cfg["operator"]["name"])
        .replace("{address}", cfg["operator"]["address"])
        .replace("{phone}", cfg["operator"]["support_phone"])
        .replace("{snapshot}", snapshot_label(today))
    )


def faq_pairs(cfg: dict, today: dt.date) -> list[tuple[str, str]]:
    return [(_fill_text(x["q"], cfg, today), _fill_text(x["a"], cfg, today)) for x in cfg["faq"]]


def event_url(cfg: dict, ev: dict) -> str:
    return cfg["storefront"]["base_url"] + ev["url_path"]


def event_meta(ev: dict, today: dt.date, venue_name: str | None) -> str:
    if ev["dates"]:
        bits = [f"Next: {date_label(ev, today)}", f"{ev['dates']} dates listed"]
    else:
        bits = [date_label(ev, today)]
        if ev["time"]:
            bits.append(ev["time"])
    if venue_name:
        bits.append(venue_name)
    return " · ".join(bits)


def event_li(cfg: dict, ev: dict, today: dt.date, venue_name: str | None) -> str:
    d = ev["date"]
    year = f"<small>{d.year}</small>" if d.year != today.year else ""
    meta = event_meta(ev, today, venue_name)
    return (
        f'<li class="ev" data-date="{d.isoformat()}">'
        f'<div class="ev-date" aria-hidden="true"><span>{d.strftime("%b")}</span><b>{d.day}</b>{year}</div>'
        f'<div class="ev-main"><h3>{e(ev["title"])}</h3><p class="ev-meta">{e(meta)}</p></div>'
        f'<a class="buy" href="{e(event_url(cfg, ev))}" '
        f'aria-label="Buy tickets: {e(ev["title"])}, {e(date_label(ev, today))}">Buy tickets</a></li>'
    )


def featured(events: list[dict], limit: int) -> list[dict]:
    """Soonest event per act, so the featured strip is not one act repeated."""
    seen, out = set(), []
    for ev in events:
        key = re.split(r" vs\.? ", ev["title"])[0]
        if key in seen:
            continue
        seen.add(key)
        out.append(ev)
        if len(out) == limit:
            break
    return out


def venue_shown(events: list[dict], venue_slug: str, preview_n: int, pins: set[str]) -> list[dict]:
    """Next N dates, plus newly added events pinned beyond the preview."""
    mine = [x for x in events if x["venue"] == venue_slug]
    shown = [x for i, x in enumerate(mine) if i < preview_n or x["id"] in pins]
    return sorted(shown, key=lambda x: (x["date"], x["time"], x["id"]))


def build_jsonld(cfg: dict, items: list[dict], venue_names: dict, faq: list[tuple[str, str]]) -> tuple[str, str]:
    site, op, sf = cfg["site"], cfg["operator"], cfg["storefront"]
    canon = site["canonical"]
    org = {
        "@type": "Organization", "@id": canon + "#org", "name": site["brand"],
        "legalName": op["name"], "url": canon, "telephone": op["support_phone"],
        "description": f"{site['brand']} is an independent ticket resale site operated by {op['name']}.",
    }
    web = {
        "@type": "WebSite", "@id": canon + "#website", "name": site["brand"], "url": canon,
        "publisher": {"@id": canon + "#org"},
        "potentialAction": {
            "@type": "SearchAction",
            "target": sf["base_url"] + sf["search_path"].replace("{q}", "{search_term_string}"),
            "query-input": "required name=search_term_string",
        },
    }
    elements = [
        {
            "@type": "ListItem", "position": i + 1,
            "name": f"{x['title']} — {venue_names[x['venue']]}",
            "url": event_url(cfg, x),
        }
        for i, x in enumerate(items)
    ]
    item_list = {
        "@type": "ItemList", "name": f"Tickets for events listed on {site['brand']}",
        "numberOfItems": len(elements), "itemListElement": elements,
    }
    faq_ld = {
        "@context": "https://schema.org", "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in faq
        ],
    }
    graph = {"@context": "https://schema.org", "@graph": [org, web, item_list]}
    return json.dumps(graph, indent=1, ensure_ascii=False), json.dumps(faq_ld, indent=1, ensure_ascii=False)


def analytics_snippet() -> str:
    """Optional analytics tag. The measurement ID is read from the environment only."""
    mid = os.environ.get("ANALYTICS_ID", "").strip()
    if not mid:
        return ""
    mid = e(mid, quote=True)
    return (
        f'<script async src="https://www.googletagmanager.com/gtag/js?id={mid}"></script>'
        "<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}"
        f"gtag('js',new Date());gtag('config','{mid}');</script>"
    )


def render_site(cfg: dict, events: list[dict], today: dt.date, version: str, pins: set[str], lastmod: str, template: str) -> dict:
    site, op, sf = cfg["site"], cfg["operator"], cfg["storefront"]
    venue_names = {v["slug"]: v["name"] for v in cfg["venues"]}
    featured_items = featured(events, cfg["featured_limit"])

    sections, listed = [], []
    for v in cfg["venues"]:
        shown = venue_shown(events, v["slug"], cfg["preview_per_venue"], pins)
        listed.extend(shown)
        rows = "".join(event_li(cfg, x, today, None) for x in shown) or '<li class="empty">No upcoming dates are listed right now.</li>'
        sections.append(
            f'<section class="block" id="venue-{e(v["slug"])}"><h2>{e(v["name"])}</h2>'
            f'<p class="lede">{e(v.get("place", ""))}' + (" · " if v.get("place") and v.get("blurb") else "") + f'{e(v.get("blurb", ""))}</p>'
            f'<ul class="events">{rows}</ul>'
            f'<p><a class="more" href="{e(sf["base_url"])}/venues/{e(v["slug"])}/">See every {e(v["name"])} date</a></p></section>'
        )

    featured_html = "".join(event_li(cfg, x, today, venue_names[x["venue"]]) for x in featured_items) or '<li class="empty">No upcoming dates are listed right now.</li>'

    # JSON-LD ItemList covers everything the page links to, deduplicated, in page order.
    seen, items = set(), []
    for x in featured_items + listed:
        if x["id"] in seen:
            continue
        seen.add(x["id"])
        items.append(x)

    faq = faq_pairs(cfg, today)
    faq_html = "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in faq)
    graph_ld, faq_ld = build_jsonld(cfg, items, venue_names, faq)

    nav = "".join(f'<a href="#venue-{e(v["slug"])}">{e(v["name"])}</a>' for v in cfg["venues"])
    values = {
        "lang": "en",
        "title": e(_fill_text(site["title"], cfg, today)),
        "description": e(_fill_text(site["description"], cfg, today), quote=True),
        "canonical": e(site["canonical"], quote=True),
        "theme_color": e(site["theme_color"], quote=True),
        "version": e(version, quote=True),
        "analytics": analytics_snippet(),
        "graph_jsonld": graph_ld.replace("</", "<\\/"),
        "faq_jsonld": faq_ld.replace("</", "<\\/"),
        "brand": e(site["brand"]),
        "legal_banner": e(_fill_text(cfg["legal"]["banner"], cfg, today)),
        "nav": nav,
        "headline": e(site["headline"]),
        "lede": e(_fill_text(site["lede"], cfg, today)),
        "search_action": e(sf["base_url"] + "/listings/", quote=True),
        "guarantee_url": e(sf["base_url"] + sf["guarantee_path"], quote=True),
        "storefront_url": e(sf["base_url"] + "/", quote=True),
        "featured": featured_html,
        "venue_sections": "".join(sections),
        "faq": faq_html,
        "notice": e(_fill_text(cfg["legal"]["notice"], cfg, today)),
        "operator": e(op["name"]),
        "address": e(op["address"]),
        "phone": e(op["support_phone"]),
        "phone_href": re.sub(r"[^0-9+]", "", op["support_phone"]),
        "snapshot": e(snapshot_label(today)),
        "timezone": e(site["timezone"], quote=True),
    }
    page = PLACEHOLDER.sub(lambda m: values[m.group(1)], template)
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url>\n    <loc>{e(site['canonical'])}</loc>\n    <lastmod>{lastmod}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n    <priority>1.0</priority>\n  </url>\n</urlset>\n"
    )
    robots = f"User-agent: *\nAllow: /\n\nSitemap: {site['canonical']}sitemap.xml\n"
    return {"index.html": page, "sitemap.xml": sitemap, "robots.txt": robots}
