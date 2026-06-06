"""
SQLite database setup using SQLModel — investor sourcing edition.
"""
from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Optional

from sqlmodel import Field, Session, SQLModel, create_engine, select, text

import os
_db_file = os.getenv("INVESTOR_AGENT_DB", "investors.db")
DATABASE_URL = f"sqlite:///./{_db_file}"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})


class InvestorStatus(str, Enum):
    NEW = "new"
    RESEARCHED = "researched"
    CONTACTED = "contacted"
    INTRO_REQUESTED = "intro-requested"
    MEETING = "meeting"
    PITCHED = "pitched"
    TERM_SHEET = "term-sheet"
    PASSED = "passed"
    INVESTED = "invested"


class Investor(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)

    # Firm / partner identity
    firm_name: str
    partner_name: Optional[str] = None
    partner_title: Optional[str] = None

    # URLs — url is the unique dedup key (firm website, Crunchbase URL, or synthetic key)
    url: str = Field(unique=True, index=True)
    crunchbase_url: Optional[str] = None
    linkedin_url: Optional[str] = None
    website: Optional[str] = None

    # Investment profile
    fund_stage: Optional[str] = None           # "pre-seed", "seed", "series-a", "multi-stage"
    check_size_min: Optional[int] = None       # USD
    check_size_max: Optional[int] = None       # USD
    sectors: Optional[str] = None             # JSON list[str]
    geography: Optional[str] = None
    recent_investments: Optional[str] = None  # JSON list[str]
    investment_thesis: Optional[str] = None

    # Scrape metadata
    source: str = "manual"                    # crunchbase / vc_website / angellist / manual / email
    scraped_at: datetime = Field(default_factory=datetime.utcnow)

    # Claude scoring
    fit_score: Optional[int] = None           # 0-100
    fit_headline: Optional[str] = None
    fit_pros: Optional[str] = None            # JSON list[str]
    fit_cons: Optional[str] = None            # JSON list[str]
    fit_reasons: Optional[str] = None         # JSON list[str]
    scored_at: Optional[datetime] = None

    # Outreach pipeline
    status: str = Field(default=InvestorStatus.NEW)
    notes: Optional[str] = None
    follow_up_date: Optional[date] = None
    contact_email: Optional[str] = None
    intro_path: Optional[str] = None          # how to secure the warm intro


class RaiseProfile(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    company_name: str = Field(default="My Startup")
    company_description: str = Field(default="")  # pitch text sent to Claude
    raise_amount: Optional[int] = None            # USD target raise
    raise_stage: str = Field(default="seed")      # pre-seed / seed / series-a / series-b
    sectors: str = Field(default="[]")            # JSON list[str]
    geography_preference: str = Field(default="North America")
    deck_url: Optional[str] = None
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    total_investors_ever: int = Field(default=0)  # lifetime count; preserved across flushes


def alter_db():
    """Add new columns to existing tables without dropping data."""
    with engine.connect() as conn:
        try:
            existing = [r[1] for r in conn.execute(text("PRAGMA table_info(raiseprofile)"))]
            if "total_investors_ever" not in existing:
                conn.execute(text("ALTER TABLE raiseprofile ADD COLUMN total_investors_ever INTEGER DEFAULT 0"))
                count = conn.execute(text("SELECT COUNT(*) FROM investor")).scalar() or 0
                conn.execute(text(f"UPDATE raiseprofile SET total_investors_ever = {count}"))
        except Exception:
            pass
        conn.commit()


def create_db():
    SQLModel.metadata.create_all(engine)
    alter_db()


def get_session():
    with Session(engine) as session:
        yield session


def get_raise_profile(session: Session) -> "RaiseProfile":
    """Return the single raise-profile row, creating it with defaults if missing."""
    from config import RAISE_PROFILE_DEFAULTS
    profile = session.exec(select(RaiseProfile)).first()
    if not profile:
        import json
        d = RAISE_PROFILE_DEFAULTS
        profile = RaiseProfile(
            company_name=d["company_name"],
            company_description=d["company_description"].strip(),
            raise_amount=d["raise_amount"],
            raise_stage=d["raise_stage"],
            sectors=json.dumps(d["sectors"]),
            geography_preference=d["geography_preference"],
        )
        session.add(profile)
        session.commit()
        session.refresh(profile)
    return profile


def upsert_investor(session: Session, investor_data: dict) -> "tuple[Investor, bool]":
    """
    Insert a new investor or skip if URL already exists.
    Returns (investor, created) where created=True if newly inserted.
    Increments RaiseProfile.total_investors_ever on each new insertion.
    """
    existing = session.exec(select(Investor).where(Investor.url == investor_data["url"])).first()
    if existing:
        return existing, False

    investor = Investor(**investor_data)
    session.add(investor)

    rp = session.exec(select(RaiseProfile)).first()
    if rp:
        rp.total_investors_ever += 1
        session.add(rp)

    session.commit()
    session.refresh(investor)
    return investor, True
