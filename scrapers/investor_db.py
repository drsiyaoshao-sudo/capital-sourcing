"""
VC firm team-page scraper.

For each firm in TARGET_FIRM_URLS:
  1. Fetch the team/people page
  2. Extract partner names, titles, and profile links
  3. Return one Investor dict per identified relevant partner
     (or one firm-level record if partners can't be identified)

URL dedup key: partner LinkedIn/Crunchbase URL if found,
otherwise {firm_url}#partner-{slug} as a synthetic key.
"""
from __future__ import annotations

import logging
import re
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from config import MAX_PER_SOURCE, TARGET_FIRM_URLS

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# Partner title keywords that indicate a relevant investment professional
PARTNER_TITLE_KEYWORDS = {
    "partner", "principal", "associate", "analyst", "investor",
    "managing director", "vice president", "vp", "director",
    "investment", "venture", "portfolio", "general partner", "managing partner",
    "operating partner", "venture partner", "eir", "entrepreneur in residence",
    "deal", "sourcing", "thesis",
}

# Titles to skip — operations, legal, admin, PR
SKIP_TITLE_KEYWORDS = {
    "executive assistant", "office manager", "accountant", "legal",
    "counsel", "marketing", "communications", "pr", "recruiter",
    "human resources", "hr ", "finance controller", "cfo", "coo",
    "chief of staff", "operations manager",
}


def _is_relevant_title(title_text: str) -> bool:
    tl = title_text.lower()
    if any(kw in tl for kw in SKIP_TITLE_KEYWORDS):
        return False
    return any(kw in tl for kw in PARTNER_TITLE_KEYWORDS)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _extract_linkedin_url(tag) -> "str | None":
    """Find a LinkedIn URL in an element's links."""
    for a in tag.find_all("a", href=True):
        href = a["href"]
        if "linkedin.com/in/" in href:
            # Normalise to canonical form
            m = re.search(r"linkedin\.com/in/([^/?#]+)", href)
            if m:
                return f"https://www.linkedin.com/in/{m.group(1)}"
    return None


def _extract_crunchbase_url(tag) -> "str | None":
    for a in tag.find_all("a", href=True):
        href = a["href"]
        if "crunchbase.com/person/" in href:
            m = re.search(r"crunchbase\.com/person/([^/?#]+)", href)
            if m:
                return f"https://www.crunchbase.com/person/{m.group(1)}"
    return None


def _fetch_thesis(client: httpx.Client, base_url: str) -> "str | None":
    """Try to extract investment thesis from About/Thesis page."""
    for path in ["/about/", "/thesis/", "/approach/", "/strategy/", "/"]:
        try:
            url = urljoin(base_url, path)
            resp = client.get(url, timeout=10)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for tag in soup(["script", "style", "nav", "header", "footer"]):
                tag.decompose()
            main = soup.find("main") or soup.find("article") or soup.find("body")
            if main:
                text = main.get_text(separator=" ", strip=True)
                # Look for thesis-like sentences
                for kw in ["invest in", "focus on", "thesis", "we back", "portfolio"]:
                    idx = text.lower().find(kw)
                    if idx != -1:
                        snippet = text[max(0, idx-50):idx+300].strip()
                        return snippet[:500]
        except Exception:
            pass
    return None


def _scrape_firm_team(
    client: httpx.Client,
    firm: str,
    team_url: str,
    seen_urls: set,
) -> list:
    """
    Scrape a VC firm's team page and return investor dicts.
    Attempts to identify individual partners; falls back to a single firm record.
    """
    investors = []
    try:
        resp = client.get(team_url, timeout=15)
        if resp.status_code != 200:
            logger.warning(f"[{firm}] HTTP {resp.status_code} for {team_url}")
            return investors
    except Exception as e:
        logger.warning(f"[{firm}] Failed to fetch {team_url}: {e}")
        return investors

    soup = BeautifulSoup(resp.text, "html.parser")
    base_domain = f"{urlparse(team_url).scheme}://{urlparse(team_url).netloc}"

    # Thesis / about text
    thesis = _fetch_thesis(client, base_domain)

    # ── Strategy: find person cards ───────────────────────────────────────────
    # Most team pages use cards/divs per person with name + title + optional bio.
    # Heuristic: find short text nodes that look like person names followed by titles.

    partners_found: list = []  # list of {name, title, linkedin, crunchbase, bio}

    # Try common card selectors
    card_selectors = [
        "[class*='team-member']", "[class*='person']", "[class*='member']",
        "[class*='partner']", "[class*='people']", "[class*='card']",
        "article", ".bio", ".team-card",
    ]
    cards = []
    for sel in card_selectors:
        cards = soup.select(sel)
        if len(cards) >= 2:
            break

    if not cards:
        # Fallback: treat the whole page as a blob
        cards = [soup]

    for card in cards[:MAX_PER_SOURCE]:
        # Extract name — usually the largest / most prominent text in the card
        name = ""
        title = ""
        bio = ""

        # Look for name in h2/h3/h4 or strong tags
        for tag in card.find_all(["h2", "h3", "h4", "strong", "b"]):
            text = tag.get_text(strip=True)
            # Name heuristic: 2-4 words, each capitalised, short
            if 2 <= len(text.split()) <= 5 and len(text) < 60 and text[0].isupper():
                name = text
                break

        if not name:
            continue

        # Look for title in next sibling text or <p>/<span> tags
        for tag in card.find_all(["p", "span", "div"]):
            text = tag.get_text(strip=True)
            if text and 1 <= len(text.split()) <= 12 and len(text) < 80 and text != name:
                title = text
                break

        if not _is_relevant_title(title) and title:
            continue  # Skip non-investor roles

        linkedin = _extract_linkedin_url(card)
        crunchbase = _extract_crunchbase_url(card)

        # Bio: any longer paragraph in the card
        for p in card.find_all("p"):
            t = p.get_text(strip=True)
            if len(t) > 80:
                bio = t[:400]
                break

        partners_found.append({
            "name": name,
            "title": title,
            "linkedin": linkedin,
            "crunchbase": crunchbase,
            "bio": bio,
        })

    # ── Build investor dicts ──────────────────────────────────────────────────

    if partners_found:
        for p in partners_found[:MAX_PER_SOURCE]:
            # Unique URL: prefer LinkedIn, then Crunchbase, then synthetic key
            url = (
                p["linkedin"]
                or p["crunchbase"]
                or f"{team_url}#partner-{_slug(p['name'])}"
            )
            if url in seen_urls:
                continue
            seen_urls.add(url)

            investors.append({
                "firm_name":         firm,
                "partner_name":      p["name"],
                "partner_title":     p["title"] or None,
                "url":               url,
                "linkedin_url":      p["linkedin"],
                "crunchbase_url":    p["crunchbase"],
                "website":           base_domain,
                "investment_thesis": (p["bio"] or thesis or None),
                "source":            "vc_website",
            })
    else:
        # No individual partners found — create a single firm-level record
        url = team_url
        if url not in seen_urls:
            seen_urls.add(url)
            investors.append({
                "firm_name":         firm,
                "partner_name":      None,
                "partner_title":     None,
                "url":               url,
                "linkedin_url":      None,
                "crunchbase_url":    None,
                "website":           base_domain,
                "investment_thesis": thesis or None,
                "source":            "vc_website",
            })

    return investors


def scrape_investor_db() -> list:
    """
    Scrape all VC firm team pages in TARGET_FIRM_URLS.
    Returns list of investor dicts.
    """
    all_investors: list = []
    seen_urls: set = set()

    with httpx.Client(headers=HEADERS, timeout=20, follow_redirects=True) as client:
        for firm_cfg in TARGET_FIRM_URLS:
            firm = firm_cfg.get("firm", "Unknown Firm")
            url  = firm_cfg.get("url", "")
            if not url:
                continue
            investors = _scrape_firm_team(client, firm, url, seen_urls)
            all_investors.extend(investors)
            if investors:
                logger.info(f"[investor_db/{firm}] {len(investors)} investors found")

    logger.info(f"[investor_db] Total: {len(all_investors)} investors scraped")
    return all_investors
