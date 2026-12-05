"""Load and validate a site config (JSON)."""
from __future__ import annotations

import json
import os
from urllib.parse import urlparse

DEFAULT_BANNED_WORDS = [
    "official", "officially", "guaranteed", "cheap", "cheapest", "lowest", "best",
    "#1", "no fees", "no fee", "partner", "partners", "authorized", "number one",
    "top-rated", "trusted", "discount",
]

REQUIRED = {
    "site": ["brand", "domain", "title", "description", "headline", "lede", "timezone"],
    "operator": ["name", "address", "support_phone"],
    "storefront": ["base_url"],
    "source": ["adapter"],
}


class ConfigError(ValueError):
    pass


def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        cfg = json.load(fh)
    cfg["_base_dir"] = os.path.dirname(os.path.abspath(path))
    validate(cfg)
    return apply_defaults(cfg)


def validate(cfg: dict) -> None:
    for section, keys in REQUIRED.items():
        if section not in cfg or not isinstance(cfg[section], dict):
            raise ConfigError(f"missing section: {section}")
        for key in keys:
            if not cfg[section].get(key):
                raise ConfigError(f"missing {section}.{key}")
    if not cfg.get("venues"):
        raise ConfigError("at least one venue is required")
    slugs = [v.get("slug") for v in cfg["venues"]]
    if None in slugs or len(set(slugs)) != len(slugs):
        raise ConfigError("every venue needs a unique slug")
    if not cfg.get("faq"):
        raise ConfigError("faq must have at least one entry")


def apply_defaults(cfg: dict) -> dict:
    site = cfg["site"]
    site.setdefault("theme_color", "#10131c")
    site.setdefault("canonical", f"https://{site['domain']}/")
    if not site["canonical"].endswith("/"):
        site["canonical"] += "/"
    cfg["storefront"]["base_url"] = cfg["storefront"]["base_url"].rstrip("/")
    cfg["storefront"].setdefault("search_path", "/listings/?q={q}")
    cfg["storefront"].setdefault("guarantee_path", "/guarantee/")
    cfg.setdefault("preview_per_venue", 5)
    cfg.setdefault("featured_limit", 6)
    cfg.setdefault("legal", {})
    cfg["legal"].setdefault(
        "banner",
        f"{site['brand']} is an independent ticket resale site. Prices are set by sellers "
        "and may be above or below face value.",
    )
    cfg["legal"].setdefault("notice", cfg["legal"]["banner"])
    cfg.setdefault("qa", {})
    cfg["qa"].setdefault("banned_words", DEFAULT_BANNED_WORDS)
    cfg["qa"].setdefault("allowed_hosts", [])
    cfg.setdefault("purge_hosts", [site["domain"], "www." + site["domain"]])
    return cfg


def storefront_host(cfg: dict) -> str:
    return urlparse(cfg["storefront"]["base_url"]).netloc
