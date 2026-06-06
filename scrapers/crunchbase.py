"""
Crunchbase investor scraper.

Crunchbase's search UI is heavily JavaScript-rendered, so direct scraping
often returns empty pages. This module:
  1. Tries a basic httpx GET against Crunchbase investor search pages
  2. If content is accessible, extracts investor links
  3. Returns [] gracefully on Cloudflare / JS blocks (expected)

For reliable Crunchbase data, use the Crunchbase Basic API ($49/mo) and
set CRUNCHBASE_API_KEY in .env — this module will use it automatically.
"""
from __future__ import annotations

import logging
import os
import re

import httpx
from bs4 import BeautifulSoup

from config import MAX_PER_SOURCE

logger = logging.getLogger(__name__)

CRUNCHBASE_API_KEY = os.getenv("CRUNCHBASE_API_KEY", "")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# Known Crunchbase org slugs for our target firms — direct org pages are
# more reliably accessible than search pages.
CRUNCHBASE_ORG_SLUGS = [
    "tdk-ventures", "samsung-next", "qualcomm-ventures",
    "dcvc", "lux-capital", "eclipse-ventures", "prelude-ventures",
    "energy-impact-partners", "congruent-ventures", "clean-energy-ventures",
    "real-ventures", "inovia-capital",
    "andreessen-horowitz", "khosla-ventures", "first-round-capital",
]


def _scrape_via_api(seen_urls: set) -> list:
    """Use Crunchbase Basic API if key is configured."""
    if not CRUNCHBASE_API_KEY:
        return []

    investors = []
    try:
        # Search for investors by sector keyword
        url = "https://api.crunchbase.com/api/v4/searches/investors"
        payload = {
            "field_ids": ["first_name", "last_name", "title", "primary_job_title",
                          "primary_organization", "linkedin", "short_description"],
            "predicate_values": [
                {"field_id": "facet_ids", "operator_id": "includes", "values": ["investor"]},
            ],
            "limit": MAX_PER_SOURCE,
        }
        params = {"user_key": CRUNCHBASE_API_KEY}
        resp = httpx.post(url, json=payload, params=params, timeout=15)
        if resp.status_code != 200:
            logger.warning(f"[crunchbase_api] HTTP {resp.status_code}")
            return []

        data = resp.json()
        for entity in data.get("entities", []):
            props = entity.get("properties", {})
            first = props.get("first_name", "")
            last  = props.get("last_name", "")
            name  = f"{first} {last}".strip()
            org   = props.get("primary_organization", {})
            firm  = org.get("value", "Unknown") if isinstance(org, dict) else str(org)
            title = props.get("primary_job_title") or props.get("title") or ""
            li    = props.get("linkedin", "")
            desc  = props.get("short_description", "")

            # Unique URL: LinkedIn if available, else Crunchbase permalink
            permalink = entity.get("identifier", {}).get("permalink", "")
            url = li or (f"https://www.crunchbase.com/person/{permalink}" if permalink else "")
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)

            investors.append({
                "firm_name":         firm,
                "partner_name":      name or None,
                "partner_title":     title or None,
                "url":               url,
                "linkedin_url":      li or None,
                "crunchbase_url":    f"https://www.crunchbase.com/person/{permalink}" if permalink else None,
                "investment_thesis": desc or None,
                "source":            "crunchbase",
            })

        logger.info(f"[crunchbase_api] {len(investors)} investors via API")
    except Exception as e:
        logger.warning(f"[crunchbase_api] Failed: {e}")

    return investors


def _scrape_org_page(client: httpx.Client, slug: str, seen_urls: set) -> list:
    """
    Try to scrape a Crunchbase organization page for basic firm info.
    Returns a single firm-level investor dict if accessible, else [].
    """
    url = f"https://www.crunchbase.com/organization/{slug}"
    cb_url = url
    try:
        resp = client.get(url, timeout=12)
        if resp.status_code != 200:
            return []
        # Check if JS-rendered (very common with Crunchbase)
        if "<app-root>" in resp.text or "window.__INITIAL_STATE__" not in resp.text:
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        # Try to extract title from page
        title_tag = soup.find("title")
        firm_name = slug.replace("-", " ").title()
        if title_tag:
            t = title_tag.get_text(strip=True)
            if " - " in t:
                firm_name = t.split(" - ")[0].strip()

        if cb_url in seen_urls:
            return []
        seen_urls.add(cb_url)

        return [{
            "firm_name":      firm_name,
            "url":            cb_url,
            "crunchbase_url": cb_url,
            "source":         "crunchbase",
        }]
    except Exception as e:
        logger.debug(f"[crunchbase] Org page failed for {slug}: {e}")
        return []


def scrape_crunchbase() -> list:
    """
    Attempt Crunchbase scraping. Returns investor dicts or [] if blocked.
    """
    seen_urls: set = set()

    # Try API first (only works if CRUNCHBASE_API_KEY is set)
    api_results = _scrape_via_api(seen_urls)
    if api_results:
        return api_results

    # Fall back to org page scraping for known slugs
    investors: list = []
    with httpx.Client(headers=HEADERS, timeout=15, follow_redirects=True) as client:
        for slug in CRUNCHBASE_ORG_SLUGS[:MAX_PER_SOURCE]:
            results = _scrape_org_page(client, slug, seen_urls)
            investors.extend(results)

    logger.info(f"[crunchbase] {len(investors)} investors found (Cloudflare may block most)")
    return investors
