"""
AngelList / Wellfound investor scraper.

NOTE: AngelList's investor search is Cloudflare-protected.
This module returns [] gracefully. Kept in the pipeline for future re-enablement.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def scrape_angellist() -> list:
    """Returns empty list — AngelList investor search is Cloudflare-protected."""
    logger.info("[angellist] Skipped — Cloudflare bot protection active")
    return []
