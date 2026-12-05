# ticket-microsite-generator

A small, dependency-free Python tool that builds **dated event microsites**: fast static pages that list a venue's upcoming events, carry correct schema.org JSON-LD and a sitemap, and are re-built every day so no stale date ever stays on the page.

It is a generalized version of the pipeline that keeps these live sites current for [BuyTickets.com](https://www.buytickets.com):

- <https://rr.tickets>
- <https://sphere.tickets>
- <https://milehighstadium.co>
- <https://deathmello.com>

## What it does

- Reads a JSON **site config** (brand, venues, FAQ, legal copy) and an **events feed**.
- Drops past events (in the site's own time zone) and renders a static `index.html`, `sitemap.xml`, `robots.txt` and `styles.css`.
- Renders the FAQ **once** and emits it twice, as visible `<details>` markup and as `FAQPage` JSON-LD, so the two can never drift apart.
- Emits `Organization`, `WebSite` (with `SearchAction`) and an `ItemList` of every event shown.
- Moves the sitemap `<lastmod>` and the "last updated" date **only when the event set really changes**, and pins newly added events onto the page beyond the normal per-venue preview.
- Hides rows client-side once their date passes, so a page cached for a few hours stays correct.
- Ships a **self-check** QA gate (see below) and optional **deploy helpers**: a drift-checked, backup-first deploy pack with a one-command rollback, a Cloudflare cache purge, and an IndexNow submitter.

## Built with Grok

This project is the output of an AI agent team, run on Grok, that operates a portfolio of ticket microsites around the clock:

1. **A generator agent** refreshes the event data each morning and rebuilds every site with this tool.
2. **A QA agent** runs the self-check, then opens the live pages and verifies dates, showtimes, links and images against the source of truth. Only the QA agent can close a defect, and only after seeing the fix on the public site.
3. **An ops agent** stages the deploy pack, applies it after a human approves the change, purges the CDN cache and asks QA to re-check the live page.
4. Humans set the rules (copy standards, legal wording, what may ship) and approve production changes. Standing rules, such as "no superlatives" or "real photos only", are encoded as checks like the banned-word list in `msgen/selfcheck.py`.

The result is a daily page refresh for every site, with a written change log, a QA verdict and a rollback path for each one. The code here is the deterministic core those agents call.

## Architecture

```mermaid
flowchart LR
    F[Events feed<br/>file or JSON URL] --> A[Adapter<br/>normalize + future-only]
    C[Site config<br/>site.json] --> R
    A --> R[Renderer<br/>HTML + JSON-LD + sitemap]
    R --> D[(dist/)]
    S[(.msgen-state.json<br/>last event set)] <--> R
    D --> Q{Self-check<br/>QA gate}
    Q -- fail --> X[Fix feed or config]
    Q -- pass --> P[Deploy pack<br/>MD5SUMS, deploy.sh, rollback.sh]
    P --> H[Human approval]
    H --> W[Web server docroot]
    W --> U[CDN purge]
    U --> I[IndexNow]
    U --> L[Live QA re-check]
```

## Quickstart

Requires Python 3.10+ and nothing else.

```bash
git clone https://github.com/4tixco/ticket-microsite-generator
cd ticket-microsite-generator

make build        # builds the SAMPLE site into dist/
make check        # runs the QA self-check, prints PASS or the failures
make test         # unit tests
python3 -m http.server -d dist 8000   # open http://localhost:8000
```

Or without `make`:

```bash
python3 -m msgen build examples/sample-site/site.json --out dist
python3 -m msgen check examples/sample-site/site.json --out dist
```

Expected output:

```
built 9 upcoming events -> dist (lastmod 2026-12-05, changed=True)
RESULT PASS
```

All names, dates and URLs in `examples/` are invented **SAMPLE** data. The sample feed uses `days_from_today` so the demo is always in the future; real feeds use an ISO `date`.

### Commands

| Command | Purpose |
| --- | --- |
| `python -m msgen build CONFIG --out DIR [--today YYYY-MM-DD]` | Build the site. |
| `python -m msgen check CONFIG --out DIR [--online]` | QA gate. Exit code 1 on any failure. `--online` also checks storefront links return HTTP 200. |
| `python -m msgen pack CONFIG --out DIR --pack-dir DIR --label YYYYMMDD` | Stage a deploy pack. Never deploys. |
| `python -m msgen purge --urls FILE [--dry-run]` | Purge CDN cache for the URLs in a file. |
| `python -m msgen indexnow --urls FILE [--dry-run]` | Submit URLs to IndexNow. |

## Config format

`site.json` (see `examples/sample-site/site.json`):

```jsonc
{
  "site": {
    "brand": "Sample Venue Tickets",
    "domain": "sample-venue-tickets.test",
    "title": "...", "description": "...",          // {snapshot} expands to today's date
    "headline": "...", "lede": "...",
    "timezone": "America/Denver",                   // used to decide what "past" means
    "theme_color": "#0e1118"                        // optional
  },
  "operator": { "name": "...", "address": "...", "support_phone": "..." },
  "storefront": { "base_url": "https://shop.example.test", "search_path": "/listings/?q={q}", "guarantee_path": "/guarantee/" },
  "source": { "adapter": "file", "path": "events.sample.json" },   // or { "adapter": "json_url", "url_env": "EVENTS_FEED_URL" }
  "preview_per_venue": 5,        // next N dates shown per venue
  "featured_limit": 6,           // soonest event per act in the top strip
  "venues": [ { "slug": "...", "name": "...", "place": "...", "blurb": "..." } ],
  "faq":    [ { "q": "...", "a": "..." } ],        // tokens: {brand} {operator} {address} {phone} {snapshot}
  "legal":  { "banner": "...", "notice": "..." },
  "qa":     { "banned_words": ["cheapest", "..."], "allowed_hosts": [] }
}
```

Events feed (`events.sample.json`, or the JSON your `json_url` returns):

```jsonc
{ "events": [
  { "id": "1001", "venue": "sample-arena", "title": "The Sample Band",
    "date": "2027-03-14", "time": "7:30 PM", "url_path": "/tickets/1001/the-sample-band/" },
  { "id": "2003", "venue": "sample-amphitheater", "title": "Example Jazz Nights",
    "date": "2027-06-01", "dates": 4, "url_path": "/tickets/2003/example-jazz-nights/" }   // "dates" marks a multi-date roll-up
] }
```

`url_path` is appended to `storefront.base_url` to form the checkout link.

## The self-check

`msgen check` fails the build if any of these are true:

- the page does not have exactly one `<h1>`, or the canonical link is wrong;
- any JSON-LD block fails to parse;
- the visible FAQ differs from the `FAQPage` JSON-LD;
- an `ItemList` URL is not linked on the page;
- a row is dated today or earlier;
- a link points outside the storefront / own domain / allow-list, an image is hot-linked, or a local file is missing;
- visible copy contains a banned word (superlatives, guarantees and similar claims you have decided not to make);
- the page contains a raw IP address;
- the sitemap is malformed or does not match the canonical URL.

## Deploying (optional helpers)

Nothing here deploys on its own.

```bash
python3 -m msgen pack examples/sample-site/site.json --out dist --pack-dir packs/20261205 --label 20261205
# review packs/20261205, then on the web server:
DOCROOT_BASE=/var/www bash packs/20261205/deploy.sh
```

`deploy.sh` aborts if any staged file no longer matches `MD5SUMS`, copies the old file to `*.bak-<label>` before replacing it, and skips files that are already identical. `rollback.sh` restores the backups. Afterwards purge the cache and submit the URLs:

```bash
cp .env.example .env   # fill in the values, then:
set -a; source .env; set +a
python3 -m msgen purge    --urls packs/20261205/PURGE-URLS.txt
python3 -m msgen indexnow --urls packs/20261205/PURGE-URLS.txt
```

Credentials are read from environment variables only (`CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ZONE_ID`, `INDEXNOW_KEY`, `INDEXNOW_HOST`). Both helpers support `--dry-run`.

## Repository layout

```
msgen/        generator package (config, events, render, build, selfcheck, pack, cloudflare, indexnow, cli)
templates/    site.html and styles.css (replace freely)
examples/     config-driven SAMPLE site and fake events
tests/        unit tests (python3 -m unittest discover -s tests)
```

## License

MIT, see [LICENSE](LICENSE).
