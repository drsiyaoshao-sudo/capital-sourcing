"""
Dynamic raise profile loader.
Returns the active raise profile from the DB RaiseProfile row.
Falls back to config.py defaults when no DB session is available.
Used by scorer.py so that editing the profile in the UI immediately affects scoring.
"""
from __future__ import annotations

import json

from config import COMPANY_PROFILE, RAISE_PROFILE_DEFAULTS


def get_profile_text(profile=None) -> str:
    """Return the active company description / pitch text."""
    if profile and profile.company_description.strip():
        return profile.company_description.strip()
    return COMPANY_PROFILE.strip()


def get_raise_stage(profile=None) -> str:
    """Return the active raise stage."""
    if profile and profile.raise_stage:
        return profile.raise_stage
    return RAISE_PROFILE_DEFAULTS["raise_stage"]


def get_sectors(profile=None) -> list:
    """Return the active sectors list."""
    if profile:
        try:
            return json.loads(profile.sectors or "[]")
        except (ValueError, TypeError):
            pass
    return RAISE_PROFILE_DEFAULTS["sectors"]
