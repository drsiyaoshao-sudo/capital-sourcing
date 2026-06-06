"""
Fallback investor scorer — no Claude API required.

Three-layer scoring:
  1. Stage match   (0-25 pts) — fund stage vs. raise stage
  2. Sector match  (0-35 pts) — sector keywords in thesis/description
  3. TF-IDF cosine (0-20 pts) — overall text similarity to raise profile

Penalties applied for mega-funds and geography mismatches.
Used automatically when Claude is unavailable or the API call fails.
"""
from __future__ import annotations

import hashlib as _hashlib
import math
import re
from typing import Optional

_profile_cache: dict = {}


def _get_profile_vectors(profile_text: str) -> "tuple[list, dict]":
    h = _hashlib.md5(profile_text.encode()).hexdigest()
    if h not in _profile_cache:
        tokens = _tokenize(profile_text)
        freq: dict = {}
        for t in tokens:
            freq[t] = freq.get(t, 0) + 1
        idf = {w: 1.0 / (1.0 + math.log(1 + cnt)) for w, cnt in freq.items()}
        _profile_cache[h] = (tokens, idf)
    return _profile_cache[h]


# ── Stage matching (0-25 pts) ─────────────────────────────────────────────────

STAGE_SCORE: dict[str, int] = {
    "pre-seed": 25,
    "seed": 25,
    "series-a": 15,
    "multi-stage": 18,
    "early-stage": 22,
    "series-b": 8,
    "growth": 3,
    "late-stage": 2,
}

# ── Sector keyword groups (0-35 pts, capped) ──────────────────────────────────

SECTOR_GROUPS: list[tuple[list[str], int, str]] = [
    # DevTools / developer infrastructure — primary match for Crucible
    (["devtools", "developer tools", "developer infrastructure", "developer platform",
      "engineering tools", "software development", "ide", "ci/cd", "platform engineering",
      "tooling", "workflow", "productivity", "b2b saas", "enterprise software"],
     14, "devtools/B2B-SaaS sector"),

    # AI-native / AI applications / LLM tooling
    (["ai-native", "llm", "large language model", "generative ai", "ai agent",
      "ai platform", "machine learning", "deep learning", "artificial intelligence",
      "foundation model", "agentic", "copilot", "ai tooling"],
     13, "AI-native/LLM sector"),

    # Hardware + software co-design / engineering governance
    (["hardware", "embedded", "firmware", "eda", "electronic design", "pcb",
      "codesign", "co-design", "hardware software", "physical design",
      "simulation", "physics", "pinn", "digital twin", "iot", "sensors",
      "deep tech", "deep-tech", "semiconductor", "mems"],
     12, "hardware/engineering-tools sector"),

    # Industrial / manufacturing / space / medtech (target markets)
    (["industrial", "manufacturing", "space tech", "medtech", "medical device",
      "humanoid", "robotics", "autonomous systems", "defense", "aerospace",
      "hvac", "smart home", "wearable"],
     8,  "industrial/frontier market"),

    # Accelerator / foundry / foundry program — highest stage signal for Crucible
    (["accelerator", "foundry", "incubator", "cohort", "program", "batch",
      "y combinator", "ycombinator", "yc", "alchemist", "techstars", "sosv",
      "hax", "entrepreneur first", "antler", "cdl", "creative destruction",
      "plug and play", "founderfuel", "next ai", "district 3", "centech"],
     10, "accelerator/foundry program"),

    # Angel / pre-seed stage signals
    (["angel", "pre-seed", "preseed", "early stage", "seed stage", "first check",
      "scout", "syndicate", "rolling fund", "operator angel"],
     8,  "angel/pre-seed stage"),

    # Canada / North America geography bonus
    (["canada", "montreal", "toronto", "mila", "north america", "global"],
     4,  "North America / Canada / MILA focus"),
]

# ── Mega-fund penalty set ─────────────────────────────────────────────────────

MEGA_FUNDS = {
    "softbank", "tiger global", "coatue", "goldman sachs",
    "new enterprise associates", "nea", "warburg pincus",
    "general atlantic", "apollo", "blackstone",
}

# ── TF-IDF helpers ────────────────────────────────────────────────────────────

def _tokenize(text: str) -> list:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return [w for w in text.split() if len(w) > 2]


def _tfidf_vec(tokens: list, idf: dict) -> dict:
    tf: dict = {}
    for t in tokens:
        tf[t] = tf.get(t, 0) + 1
    n = len(tokens) or 1
    return {w: (c / n) * idf.get(w, 1.0) for w, c in tf.items()}


def _cosine(a: dict, b: dict) -> float:
    dot   = sum(a.get(w, 0.0) * v for w, v in b.items())
    mag_a = math.sqrt(sum(v * v for v in a.values())) or 1e-9
    mag_b = math.sqrt(sum(v * v for v in b.values())) or 1e-9
    return dot / (mag_a * mag_b)


# ── Main scoring function ─────────────────────────────────────────────────────

def score_investor_fallback(
    firm_name: str,
    partner_name: Optional[str] = None,
    fund_stage: Optional[str] = None,
    sectors: Optional[str] = None,
    geography: Optional[str] = None,
    investment_thesis: Optional[str] = None,
    profile_text: Optional[str] = None,
) -> dict:
    """
    Score an investor using keyword + TF-IDF similarity against the raise profile.
    Returns: {score, headline, pros, cons, fit_reasons, method='fallback'}
    """
    if profile_text is None:
        from config import COMPANY_PROFILE
        profile_text = COMPANY_PROFILE
    profile_tokens, idf = _get_profile_vectors(profile_text)

    firm_l    = firm_name.lower()
    # Build a combined text blob from all available investor fields
    import json as _json
    sectors_str = ""
    if sectors:
        try:
            sectors_str = " ".join(_json.loads(sectors))
        except Exception:
            sectors_str = sectors or ""

    full_text = f"{firm_name} {partner_name or ''} {fund_stage or ''} {sectors_str} {geography or ''} {investment_thesis or ''}".lower()

    pros: list = []
    cons: list = []

    # ── Layer 1: stage match (0-25) ───────────────────────────────────────────
    stage_pts = 0
    if fund_stage:
        stage_key = fund_stage.lower().strip()
        stage_pts = STAGE_SCORE.get(stage_key, 5)
        if stage_pts >= 20:
            pros.append(f"Stage aligns: {fund_stage}")
        elif stage_pts >= 10:
            pros.append(f"Adjacent stage: {fund_stage}")
        else:
            cons.append(f"Stage mismatch: {fund_stage} vs. target seed raise")
    else:
        stage_pts = 10  # unknown stage — neutral
        cons.append("Stage focus not specified")

    # ── Layer 2: sector keywords (0-35, capped) ───────────────────────────────
    sector_pts = 0
    for keywords, pts, label in SECTOR_GROUPS:
        hits = [kw for kw in keywords if kw in full_text]
        if hits:
            sector_pts += pts
            pros.append(f"{label}: {', '.join(hits[:3])}")
    sector_pts = min(sector_pts, 35)

    # ── Layer 3: TF-IDF cosine (0-20) ────────────────────────────────────────
    inv_tokens  = _tokenize(full_text)
    inv_vec     = _tfidf_vec(inv_tokens, idf)
    profile_vec = _tfidf_vec(profile_tokens, idf)
    cosine_pts  = min(_cosine(inv_vec, profile_vec) * 200, 20)

    raw = stage_pts + sector_pts + cosine_pts

    # ── Penalties ─────────────────────────────────────────────────────────────
    if any(mf in firm_l for mf in MEGA_FUNDS):
        raw *= 0.55
        cons.append("Large fund — likely wrong stage/check size for early hardware raise")

    geo_l = (geography or "").lower()
    if geo_l and not any(g in geo_l for g in ["north america", "canada", "global", "united states", "us", "usa"]):
        raw *= 0.75
        cons.append(f"Geographic focus ({geography}) may not cover North America")

    if not pros:
        cons.append("No strong keyword overlap with target raise profile")

    score = max(0, min(100, round(raw)))

    # ── Headline ──────────────────────────────────────────────────────────────
    if score >= 85:
        headline = f"Strong match — {firm_name} aligns on stage, sector, and geography"
    elif score >= 65:
        headline = f"Good fit — {firm_name} overlaps on key dimensions"
    elif score >= 45:
        headline = f"Moderate overlap — {firm_name} has relevant sector focus"
    else:
        headline = f"Weak fit — {firm_name} unlikely to match raise profile"

    fit_reasons = [
        "Research portfolio companies to find warm intro paths",
        "Confirm current fund is actively deploying capital",
        "Tailor pitch to their specific thesis and recent investments",
    ]

    return {
        "score":       score,
        "headline":    headline,
        "pros":        pros[:4],
        "cons":        cons[:3],
        "fit_reasons": fit_reasons,
        "method":      "fallback",
    }
