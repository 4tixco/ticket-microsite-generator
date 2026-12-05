"""Command line entry point:  python -m msgen <command> ..."""
from __future__ import annotations

import argparse
import datetime as dt
import sys

from . import build as build_mod
from . import cloudflare, indexnow, pack, selfcheck
from .config import load_config


def _today(arg: str | None) -> dt.date | None:
    return dt.date.fromisoformat(arg) if arg else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="msgen", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="build the site into --out")
    b.add_argument("config")
    b.add_argument("--out", default="dist")
    b.add_argument("--today", help="override today's date (YYYY-MM-DD), for testing")

    c = sub.add_parser("check", help="run the QA self-check on a built site")
    c.add_argument("config")
    c.add_argument("--out", default="dist")
    c.add_argument("--today")
    c.add_argument("--online", action="store_true", help="also HTTP-check storefront links")

    p = sub.add_parser("pack", help="stage a deploy pack (never deploys)")
    p.add_argument("config")
    p.add_argument("--out", default="dist")
    p.add_argument("--pack-dir", required=True)
    p.add_argument("--label", default=dt.date.today().strftime("%Y%m%d"))

    for name, helptext in (("purge", "purge CDN cache for URLs in a file"), ("indexnow", "submit URLs to IndexNow")):
        q = sub.add_parser(name, help=helptext)
        q.add_argument("--urls", required=True, help="text file, one URL per line")
        q.add_argument("--dry-run", action="store_true")

    a = ap.parse_args(argv)
    try:
        return _run(a)
    except RuntimeError as ex:  # missing credentials, unknown adapter, etc.
        print(f"error: {ex}", file=sys.stderr)
        return 2


def _run(a) -> int:

    if a.cmd == "build":
        info = build_mod.build(load_config(a.config), a.out, _today(a.today))
        print(f"built {info['events']} upcoming events -> {info['out']} (lastmod {info['lastmod']}, changed={info['changed']})")
        if info["added"]:
            print("  added:", ", ".join(info["added"]))
        if info["removed"]:
            print("  removed:", ", ".join(info["removed"]))
        return 0
    if a.cmd == "check":
        bad = selfcheck.run_checks(load_config(a.config), a.out, _today(a.today), a.online)
        print("RESULT", "FAIL " + "; ".join(bad) if bad else "PASS")
        return 1 if bad else 0
    if a.cmd == "pack":
        d = pack.make_pack(load_config(a.config), a.out, a.pack_dir, a.label)
        print("pack staged:", d)
        return 0
    urls = cloudflare.read_urls(a.urls)
    if a.cmd == "purge":
        for r in cloudflare.purge(urls, a.dry_run):
            print(r)
        return 0
    if a.cmd == "indexnow":
        print(indexnow.submit(urls, a.dry_run))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
