"""Create a reviewable deploy pack from a built site.

A pack is a folder containing the site files, MD5SUMS, a purge list, and
deploy.sh / rollback.sh. Nothing is deployed by this tool: a human (or a separate,
approved job) runs deploy.sh on the web server.

deploy.sh refuses to run if any file drifted since the pack was staged, backs up
each target file before replacing it, and rollback.sh restores those backups.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import stat

FILES = ["index.html", "sitemap.xml"]

DEPLOY = r"""#!/bin/bash
# Deploy pack @@LABEL@@ for @@DOMAIN@@ (index.html + sitemap.xml only).
# Usage:  DOCROOT_BASE=/var/www bash deploy.sh
# Docroot for each domain in domains.txt is $DOCROOT_BASE/<domain>/public_html (or $DOCROOT_BASE/<domain>).
set -u
: "${DOCROOT_BASE:?set DOCROOT_BASE to the folder that holds your site docroots}"
P="$(cd "$(dirname "$0")" && pwd)"
(cd "$P" && md5sum -c --quiet MD5SUMS) || { echo "DRIFT: pack changed since staging, abort"; exit 1; }
ok=0
while read -r d; do
  [ -n "$d" ] || continue
  R="$DOCROOT_BASE/$d/public_html"; [ -d "$R" ] || R="$DOCROOT_BASE/$d"
  S="$P/sites/$d"
  [ -d "$R" ] || { echo "SKIP $d (no docroot)"; continue; }
  for b in index.html sitemap.xml; do
    f="$S/$b"; T="$R/$b"
    [ -f "$f" ] || { echo "MISSING $f"; exit 1; }
    if [ -e "$T" ]; then
      if cmp -s "$f" "$T"; then echo "SAME $d/$b"; continue; fi
      cp -p "$T" "$T.bak-@@LABEL@@"; echo "BACKUP $d/$b"
    fi
    install -m 644 "$f" "$T"
  done
  echo "OK $d"; ok=$((ok+1))
done < "$P/domains.txt"
echo "done ok=$ok. Next: purge the CDN cache with  python -m msgen purge --urls PURGE-URLS.txt"
"""

ROLLBACK = r"""#!/bin/bash
# Restore index.html + sitemap.xml from the .bak-@@LABEL@@ files made by deploy.sh.
set -u
: "${DOCROOT_BASE:?set DOCROOT_BASE to the folder that holds your site docroots}"
P="$(cd "$(dirname "$0")" && pwd)"
while read -r d; do
  [ -n "$d" ] || continue
  R="$DOCROOT_BASE/$d/public_html"; [ -d "$R" ] || R="$DOCROOT_BASE/$d"
  for b in index.html sitemap.xml; do
    T="$R/$b"; B="$T.bak-@@LABEL@@"
    if [ -f "$B" ]; then install -m 644 "$B" "$T"; echo "RESTORED $d/$b"; else echo "NO_BACKUP $d/$b"; fi
  done
done < "$P/domains.txt"
"""


def md5(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.md5(fh.read()).hexdigest()


def make_pack(cfg: dict, built_dir: str, pack_dir: str, label: str, changelog: str = "") -> str:
    domain = cfg["site"]["domain"]
    site_dir = os.path.join(pack_dir, "sites", domain)
    os.makedirs(site_dir, exist_ok=True)
    for name in FILES:
        shutil.copy2(os.path.join(built_dir, name), os.path.join(site_dir, name))

    with open(os.path.join(pack_dir, "domains.txt"), "w") as fh:
        fh.write(domain + "\n")
    with open(os.path.join(pack_dir, "MD5SUMS"), "w") as fh:
        for name in FILES:
            fh.write(f"{md5(os.path.join(site_dir, name))}  sites/{domain}/{name}\n")
    canon = cfg["site"]["canonical"]
    urls = []
    for host in cfg["purge_hosts"]:
        base = f"https://{host}/"
        urls += [base, base + "index.html", base + "sitemap.xml"]
    with open(os.path.join(pack_dir, "PURGE-URLS.txt"), "w") as fh:
        fh.write("\n".join(urls) + "\n")
    for name, body in (("deploy.sh", DEPLOY), ("rollback.sh", ROLLBACK)):
        path = os.path.join(pack_dir, name)
        with open(path, "w") as fh:
            fh.write(body.replace("@@LABEL@@", label).replace("@@DOMAIN@@", domain))
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    with open(os.path.join(pack_dir, "README.md"), "w") as fh:
        fh.write(f"# Deploy pack {label}\n\nStaged only, not deployed.\n\nSite: {canon}\n\n{changelog}\n"
                 "Steps: `DOCROOT_BASE=... bash deploy.sh`, then purge `PURGE-URLS.txt`. Roll back with `bash rollback.sh`.\n")
    return pack_dir
