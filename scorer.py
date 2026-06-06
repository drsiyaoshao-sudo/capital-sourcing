"""
Claude-powered investor fit scoring module.
Uses claude-opus-4-6 with structured outputs to evaluate how well each
investor matches the startup's raise profile (stage, sector, check size, geography).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime

import anthropic
from pydantic import BaseModel
from sqlmodel import Session, select

from database import Investor
from notifier import notify_investor
from scorer_fallback import score_investor_fallback

logger = logging.getLogger(__name__)


def _build_system_prompt(profile_text: str) -> str:
    return f"""You are a fundraising advisor helping a startup founder evaluate potential investors.
Score how well each investor fits the startup's raise profile.

STARTUP RAISE PROFILE:
{profile_text}

SCORING RUBRIC (0-100) — score across 5 dimensions:

Stage fit (25 pts): Does the VC invest at the startup's stated raise stage?
  - Perfect stage match (e.g., seed VC for a seed raise) → 25 pts
  - Adjacent stage (pre-seed for seed, or multi-stage) → 15 pts
  - Wrong stage (Series B+ only, or growth only) → 0 pts

Sector fit (30 pts): How well do the VC's sector focus areas overlap with the startup?
  - Strong overlap (hardware, deep-tech, edge AI, MEMS, IoT, industrial, climate) → 25-30 pts
  - Partial overlap (one sector aligns, others adjacent) → 10-20 pts
  - No overlap (fintech, consumer, SaaS only) → 0-5 pts

Check size fit (15 pts): Does the typical check size match the target raise?
  - Check falls within target raise range → 15 pts
  - Check is 50-200% of target → 8 pts
  - Check is too small or much too large → 0-5 pts

Geographic fit (10 pts): Does the VC invest in the startup's geography?
  - Active in North America / Global → 10 pts
  - Occasional North America presence → 5 pts
  - Europe/Asia only → 0 pts

Recent activity / conviction (10 pts): Is the fund recently active and deploying capital?
  - Fund raised in last 3 years; active recent investments in deep-tech/devtools → 10 pts
  - Moderately active → 5 pts
  - Dormant or unclear → 0 pts

Portfolio fit (10 pts): No direct competitors; relevant co-investors or portfolio synergies?
  - Excellent portfolio alignment (relevant co-investors, adjacent portfolio) → 10 pts
  - Neutral → 5 pts
  - Direct competitor in portfolio → 0 pts

BONUS — ACCELERATORS & FOUNDRY PROGRAMS: Add 10 points for accelerators (YC, Alchemist,
Techstars, CDL, SOSV/HAX, Entrepreneur First, Antler, FounderFuel, Centech, Next AI).
These are the highest-signal discovery path for Crucible at seed stage.

BONUS — ANGEL NETWORKS & PRE-SEED FUNDS: Add 5 points for angel-stage or pre-seed funds
(Precursor, Hustle Fund, K9, Compound, First Check). Fast decisions, founder-friendly.

PENALTY — CVCs (Corporate Venture Capital): Subtract 20 points from CVC scores. CVCs
(Siemens, Bosch, Samsung, Qualcomm, TDK, etc.) invest strategically at Series A+. Not right
for a $2M seed raise from an early-access platform. Warm intros possible but don't prioritize.

PENALTY — MEGA-FUNDS: Subtract 25 points. Wrong stage and too slow for seed.

TOTAL BANDS:
- 85-100: Strong match — stage + sector + check size all align; prioritize outreach
- 65-84: Good match — 2 of 3 primary criteria align; worth reaching out
- 45-64: Moderate — sector overlap but stage or check size mismatch
- 20-44: Weak — adjacent sector or clearly wrong stage
- 0-19: Not relevant — unrelated thesis or wrong geography entirely

PENALTY: Mega-funds (SoftBank, Tiger, Coatue, Goldman, Tiger) score 20-30 points lower —
wrong stage for early hardware/deep-tech raise.

Return ONLY valid JSON — no markdown, no extra text.
"""


class InvestorFitResult(BaseModel):
    score: int
    headline: str          # <= 15 words: "Strong seed hardware VC — MEMS/IoT thesis, $500K checks"
    pros: list[str]        # 2-4 bullets: why this investor fits
    cons: list[str]        # 1-3 bullets: gaps or concerns
    fit_reasons: list[str] # 2-3 outreach tips or key talking points


def score_investor(investor: "Investor") -> "InvestorFitResult | None":
    """Score a single investor against the raise profile. Returns None on failure."""
    parts = [f"Firm: {investor.firm_name}"]
    if investor.partner_name:
        parts.append(f"Partner: {investor.partner_name} ({investor.partner_title or 'N/A'})")
    if investor.fund_stage:
        parts.append(f"Stage focus: {investor.fund_stage}")
    if investor.check_size_min or investor.check_size_max:
        lo = f"${investor.check_size_min:,}" if investor.check_size_min else "?"
        hi = f"${investor.check_size_max:,}" if investor.check_size_max else "?"
        parts.append(f"Typical check: {lo}–{hi}")
    if investor.sectors:
        try:
            secs = json.loads(investor.sectors)
            parts.append(f"Sectors: {', '.join(secs)}")
        except Exception:
            parts.append(f"Sectors: {investor.sectors}")
    if investor.geography:
        parts.append(f"Geography: {investor.geography}")
    if investor.recent_investments:
        try:
            invs = json.loads(investor.recent_investments)
            parts.append(f"Recent portfolio: {', '.join(invs[:5])}")
        except Exception:
            pass
    if investor.investment_thesis:
        parts.append(f"Thesis: {investor.investment_thesis[:1000]}")

    content = "\n".join(parts)

    from database import engine, get_raise_profile
    from sqlmodel import Session as _S
    with _S(engine) as _sess:
        _profile = get_raise_profile(_sess)
    from raise_profile import get_profile_text
    profile_text = get_profile_text(_profile)
    system = _build_system_prompt(profile_text)

    try:
        client = anthropic.Anthropic()
        response = client.messages.parse(
            model="claude-sonnet-4-6",
            max_tokens=2048,
            system=system,
            messages=[{"role": "user", "content": content}],
            output_format=InvestorFitResult,
        )
        result: InvestorFitResult = response.parsed_output
        return result
    except Exception as e:
        logger.warning(f"[scorer] Claude failed for investor {investor.id} ({investor.firm_name}): {e} — using fallback")
        fb = score_investor_fallback(
            firm_name=investor.firm_name,
            partner_name=investor.partner_name,
            fund_stage=investor.fund_stage,
            sectors=investor.sectors,
            geography=investor.geography,
            investment_thesis=investor.investment_thesis,
            profile_text=profile_text,
        )
        return InvestorFitResult(
            score=fb["score"],
            headline=fb["headline"] + " [fallback]",
            pros=fb["pros"],
            cons=fb["cons"],
            fit_reasons=fb["fit_reasons"],
        )


DAILY_CLAUDE_CAP = 50


def _claude_scored_today(session: Session) -> int:
    """Count investors scored by Claude (not fallback) since UTC midnight."""
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    investors = session.exec(select(Investor).where(Investor.scored_at >= today)).all()
    return sum(1 for i in investors if "[fallback]" not in (i.fit_headline or ""))


def score_unscored_investors(session: Session) -> int:
    """
    Find all investors without a fit_score and score them with Claude.
    Stops when the daily Claude cap is reached.
    Returns the number scored this run.
    """
    investors = session.exec(select(Investor).where(Investor.fit_score == None)).all()  # noqa: E711
    if not investors:
        return 0

    claude_used = _claude_scored_today(session)
    remaining_cap = DAILY_CLAUDE_CAP - claude_used
    if remaining_cap <= 0:
        logger.info(f"[scorer] Daily Claude cap ({DAILY_CLAUDE_CAP}) reached — deferring {len(investors)} investors")
        return 0

    count = 0
    for investor in investors:
        if count >= remaining_cap:
            logger.info(f"[scorer] Daily cap reached — {len(investors) - count} investors deferred")
            break

        result = score_investor(investor)
        if result:
            investor.fit_score = result.score
            investor.fit_headline = result.headline
            investor.fit_pros = json.dumps(result.pros)
            investor.fit_cons = json.dumps(result.cons)
            investor.fit_reasons = json.dumps(result.fit_reasons)
            investor.scored_at = datetime.utcnow()
            session.add(investor)
            session.commit()
            session.refresh(investor)
            count += 1
            logger.info(f"[scorer] Scored '{investor.firm_name}' ({investor.partner_name or 'firm'}): {result.score}/100")

            try:
                notify_investor(investor)
            except Exception as notify_err:
                logger.warning(f"[scorer] Notification failed for investor {investor.id}: {notify_err}")

    return count


def rescore_investor(session: Session, investor_id: int) -> "Investor | None":
    """Force re-score a specific investor."""
    investor = session.get(Investor, investor_id)
    if not investor:
        return None
    result = score_investor(investor)
    if result:
        investor.fit_score = result.score
        investor.fit_headline = result.headline
        investor.fit_pros = json.dumps(result.pros)
        investor.fit_cons = json.dumps(result.cons)
        investor.fit_reasons = json.dumps(result.fit_reasons)
        investor.scored_at = datetime.utcnow()
        session.add(investor)
        session.commit()
        session.refresh(investor)
    return investor
