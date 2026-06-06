"""
Investor Sourcing Agent — FastAPI application.
Run with: uvicorn main:app --reload
"""
from dotenv import load_dotenv
load_dotenv()

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Optional

from fastapi import BackgroundTasks, Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select

from database import (
    Investor, InvestorStatus, RaiseProfile,
    create_db, get_session, get_raise_profile, upsert_investor,
)
from notifier import send_health_check, send_weekly_report
from scrapers import scrape_angellist, scrape_crunchbase, scrape_investor_db
from scorer import rescore_investor, score_unscored_investors

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db()
    logger.info("Investor Sourcing Agent started — scheduling via system cron")
    yield


app = FastAPI(title="Investor Sourcing Agent", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

executor = ThreadPoolExecutor(max_workers=4)
scrape_status = {"running": False, "last_run": None, "last_count": 0, "last_scored": 0}


# ── Template helpers ──────────────────────────────────────────────────────────

def investor_to_dict(inv: Investor) -> dict:
    return {
        "id":                inv.id,
        "firm_name":         inv.firm_name,
        "partner_name":      inv.partner_name,
        "partner_title":     inv.partner_title,
        "url":               inv.url,
        "crunchbase_url":    inv.crunchbase_url,
        "linkedin_url":      inv.linkedin_url,
        "website":           inv.website,
        "fund_stage":        inv.fund_stage,
        "check_size_min":    inv.check_size_min,
        "check_size_max":    inv.check_size_max,
        "sectors":           json.loads(inv.sectors) if inv.sectors else [],
        "geography":         inv.geography,
        "recent_investments": json.loads(inv.recent_investments) if inv.recent_investments else [],
        "investment_thesis": inv.investment_thesis,
        "source":            inv.source,
        "scraped_at":        inv.scraped_at.isoformat() if inv.scraped_at else None,
        "fit_score":         inv.fit_score,
        "fit_headline":      inv.fit_headline,
        "fit_pros":          json.loads(inv.fit_pros) if inv.fit_pros else [],
        "fit_cons":          json.loads(inv.fit_cons) if inv.fit_cons else [],
        "fit_reasons":       json.loads(inv.fit_reasons) if inv.fit_reasons else [],
        "scored_at":         inv.scored_at.isoformat() if inv.scored_at else None,
        "status":            inv.status,
        "notes":             inv.notes,
        "follow_up_date":    inv.follow_up_date.isoformat() if inv.follow_up_date else None,
        "contact_email":     inv.contact_email,
        "intro_path":        inv.intro_path,
    }


def score_color(score: Optional[int]) -> str:
    if score is None:
        return "gray"
    if score >= 85:
        return "green"
    if score >= 65:
        return "yellow"
    if score >= 45:
        return "orange"
    return "red"


templates.env.globals["score_color"] = score_color
templates.env.globals["InvestorStatus"] = InvestorStatus


# ── Background scrape task ────────────────────────────────────────────────────

def _run_scrape(session_factory):
    scrape_status["running"] = True
    total_new = 0
    try:
        all_investors: list = []
        all_investors.extend(scrape_investor_db())
        all_investors.extend(scrape_crunchbase())
        all_investors.extend(scrape_angellist())

        with session_factory() as session:
            for investor_data in all_investors:
                _, created = upsert_investor(session, investor_data)
                if created:
                    total_new += 1
            scored = score_unscored_investors(session)

        scrape_status["last_count"] = total_new
        scrape_status["last_scored"] = scored
        logger.info(f"Scrape complete: {total_new} new investors, {scored} scored")
    except Exception as e:
        logger.error(f"Scrape pipeline failed: {e}")
    finally:
        scrape_status["running"] = False
        scrape_status["last_run"] = datetime.utcnow().isoformat()


# ── Routes: Pages ─────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
def dashboard(
    request: Request,
    status: Optional[str] = None,
    source: Optional[str] = None,
    stage: Optional[str] = None,
    min_score: int = 0,
    sort: str = "score",
    session: Session = Depends(get_session),
):
    query = select(Investor)

    if status:
        query = query.where(Investor.status == status)
    if source:
        query = query.where(Investor.source == source)
    if stage:
        query = query.where(Investor.fund_stage == stage)
    if min_score > 0:
        query = query.where(Investor.fit_score >= min_score)

    investors = session.exec(query).all()

    if sort == "score":
        investors = sorted(investors, key=lambda i: (i.fit_score or -1), reverse=True)
    elif sort == "date":
        investors = sorted(investors, key=lambda i: (i.scraped_at or datetime.min), reverse=True)
    elif sort == "firm":
        investors = sorted(investors, key=lambda i: i.firm_name.lower())

    all_investors = session.exec(select(Investor)).all()
    _profile = get_raise_profile(session)
    stats = {
        "total":       len(all_investors),
        "total_ever":  _profile.total_investors_ever,
        "new":         sum(1 for i in all_investors if i.status == InvestorStatus.NEW),
        "pipeline":    sum(1 for i in all_investors if i.status in (
                           InvestorStatus.RESEARCHED, InvestorStatus.CONTACTED,
                           InvestorStatus.INTRO_REQUESTED, InvestorStatus.MEETING,
                           InvestorStatus.PITCHED, InvestorStatus.TERM_SHEET)),
        "excellent":   sum(1 for i in all_investors if (i.fit_score or 0) >= 85),
        "good":        sum(1 for i in all_investors if 65 <= (i.fit_score or 0) < 85),
        "unscored":    sum(1 for i in all_investors if i.fit_score is None),
    }

    sources = sorted(set(i.source for i in all_investors))
    stages  = sorted(set(i.fund_stage for i in all_investors if i.fund_stage))

    return templates.TemplateResponse("dashboard.html", {
        "request":       request,
        "investors":     [investor_to_dict(i) for i in investors],
        "stats":         stats,
        "sources":       sources,
        "stages":        stages,
        "filters":       {"status": status, "source": source, "stage": stage,
                          "min_score": min_score, "sort": sort},
        "scrape_status": scrape_status,
        "statuses":      [s.value for s in InvestorStatus],
    })


@app.get("/investor/{investor_id}", response_class=HTMLResponse)
def investor_detail(
    request: Request,
    investor_id: int,
    session: Session = Depends(get_session),
):
    inv = session.get(Investor, investor_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Investor not found")

    return templates.TemplateResponse("investor_detail.html", {
        "request":       request,
        "investor":      investor_to_dict(inv),
        "statuses":      [s.value for s in InvestorStatus],
        "scrape_status": scrape_status,
    })


@app.get("/pipeline", response_class=HTMLResponse)
def pipeline(
    request: Request,
    session: Session = Depends(get_session),
):
    active_statuses = [
        InvestorStatus.RESEARCHED, InvestorStatus.CONTACTED,
        InvestorStatus.INTRO_REQUESTED, InvestorStatus.MEETING,
        InvestorStatus.PITCHED, InvestorStatus.TERM_SHEET,
    ]
    investors = session.exec(
        select(Investor).where(Investor.status.in_([s.value for s in active_statuses]))
    ).all()
    investors = sorted(investors, key=lambda i: i.scraped_at or datetime.min, reverse=True)

    today = date.today()
    overdue = [i for i in investors if i.follow_up_date and i.follow_up_date <= today]

    return templates.TemplateResponse("tracker.html", {
        "request":       request,
        "investors":     [investor_to_dict(i) for i in investors],
        "overdue_ids":   {i.id for i in overdue},
        "statuses":      [s.value for s in InvestorStatus],
        "scrape_status": scrape_status,
    })


@app.get("/settings", response_class=HTMLResponse)
def settings_page(
    request: Request,
    session: Session = Depends(get_session),
):
    import json
    p = get_raise_profile(session)
    sectors_raw = "\n".join(json.loads(p.sectors or "[]"))
    return templates.TemplateResponse("settings.html", {
        "request":       request,
        "scrape_status": scrape_status,
        "profile":       p,
        "sectors_raw":   sectors_raw,
    })


@app.post("/api/settings")
def save_settings(
    company_name: str = Form(""),
    company_description: str = Form(""),
    raise_amount: str = Form(""),
    raise_stage: str = Form("seed"),
    sectors_raw: str = Form(""),
    geography_preference: str = Form("North America"),
    deck_url: str = Form(""),
    session: Session = Depends(get_session),
):
    import json
    p = get_raise_profile(session)
    if company_name.strip():
        p.company_name = company_name.strip()
    p.company_description = company_description.strip()
    p.raise_stage = raise_stage.strip()
    p.geography_preference = geography_preference.strip()
    if deck_url.strip():
        p.deck_url = deck_url.strip()
    try:
        p.raise_amount = int(raise_amount.replace(",", "").replace("$", "")) if raise_amount.strip() else None
    except ValueError:
        pass
    sectors = [s.strip() for s in sectors_raw.splitlines() if s.strip()]
    p.sectors = json.dumps(sectors)
    p.updated_at = datetime.utcnow()
    session.add(p)
    session.commit()
    return RedirectResponse(url="/settings?saved=1", status_code=303)


# ── Route: Manual add investor ────────────────────────────────────────────────

@app.post("/api/investors/add")
def add_investor_manual(
    firm_name: str = Form(...),
    partner_name: str = Form(""),
    partner_title: str = Form(""),
    website: str = Form(""),
    linkedin_url: str = Form(""),
    crunchbase_url: str = Form(""),
    fund_stage: str = Form(""),
    check_size_min: str = Form(""),
    check_size_max: str = Form(""),
    sectors_raw: str = Form(""),
    geography: str = Form(""),
    investment_thesis: str = Form(""),
    session: Session = Depends(get_session),
):
    def _parse_usd(val: str):
        try:
            return int(val.replace("$", "").replace(",", "").replace("K", "000").strip())
        except (ValueError, AttributeError):
            return None

    sectors = [s.strip() for s in sectors_raw.replace(",", "\n").splitlines() if s.strip()]

    # Build a synthetic unique URL if no external URL provided
    base = linkedin_url.strip() or crunchbase_url.strip() or website.strip()
    if not base:
        import hashlib, re
        slug = re.sub(r"[^a-z0-9]+", "-", firm_name.lower()).strip("-")
        partner_slug = re.sub(r"[^a-z0-9]+", "-", (partner_name or "").lower()).strip("-")
        uid = hashlib.md5(f"{firm_name}|{partner_name}".encode()).hexdigest()[:8]
        base = f"manual://{slug}/{partner_slug or uid}"

    investor_data = {
        "firm_name":         firm_name.strip(),
        "partner_name":      partner_name.strip() or None,
        "partner_title":     partner_title.strip() or None,
        "url":               base,
        "website":           website.strip() or None,
        "linkedin_url":      linkedin_url.strip() or None,
        "crunchbase_url":    crunchbase_url.strip() or None,
        "fund_stage":        fund_stage.strip() or None,
        "check_size_min":    _parse_usd(check_size_min),
        "check_size_max":    _parse_usd(check_size_max),
        "sectors":           json.dumps(sectors) if sectors else None,
        "geography":         geography.strip() or None,
        "investment_thesis": investment_thesis.strip() or None,
        "source":            "manual",
    }

    investor, created = upsert_investor(session, investor_data)

    # Score immediately with Claude (synchronous — fast on Sonnet)
    if created:
        from scorer import score_investor
        result = score_investor(investor)
        if result:
            investor.fit_score    = result.score
            investor.fit_headline = result.headline
            investor.fit_pros     = json.dumps(result.pros)
            investor.fit_cons     = json.dumps(result.cons)
            investor.fit_reasons  = json.dumps(result.fit_reasons)
            investor.scored_at    = datetime.utcnow()
            session.add(investor)
            session.commit()
            session.refresh(investor)
            try:
                from notifier import notify_investor
                notify_investor(investor)
            except Exception:
                pass

    return RedirectResponse(url=f"/investor/{investor.id}", status_code=303)


# ── Routes: API ───────────────────────────────────────────────────────────────

@app.post("/api/scrape")
def trigger_scrape(background_tasks: BackgroundTasks):
    if scrape_status["running"]:
        return JSONResponse({"status": "already_running"})

    from database import engine
    from sqlmodel import Session as S

    def session_factory():
        return S(engine)

    background_tasks.add_task(_run_scrape, session_factory)
    return JSONResponse({"status": "started"})


@app.get("/api/scrape-status")
def get_scrape_status():
    return JSONResponse(scrape_status)


@app.post("/api/score")
def trigger_score(background_tasks: BackgroundTasks):
    if scrape_status["running"]:
        return JSONResponse({"status": "already_running"})

    def _run_score():
        from database import engine
        from sqlmodel import Session as S
        scrape_status["running"] = True
        try:
            with S(engine) as session:
                scored = score_unscored_investors(session)
            scrape_status["last_scored"] = scored
            logger.info(f"Manual score run: {scored} investors scored")
        except Exception as e:
            logger.error(f"Score pipeline failed: {e}")
        finally:
            scrape_status["running"] = False

    background_tasks.add_task(_run_score)
    return JSONResponse({"status": "started"})


@app.post("/api/weekly-report")
def trigger_weekly_report(background_tasks: BackgroundTasks):
    background_tasks.add_task(send_weekly_report)
    return JSONResponse({"status": "sending"})


@app.post("/api/health-check")
def trigger_health_check(background_tasks: BackgroundTasks):
    background_tasks.add_task(send_health_check)
    return JSONResponse({"status": "sending"})



@app.post("/api/investors/{investor_id}/update")
def update_investor(
    investor_id: int,
    status: Optional[str] = Form(None),
    notes: Optional[str] = Form(None),
    follow_up_date: Optional[str] = Form(None),
    contact_email: Optional[str] = Form(None),
    intro_path: Optional[str] = Form(None),
    session: Session = Depends(get_session),
):
    inv = session.get(Investor, investor_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Investor not found")

    if status is not None:
        inv.status = status
    if notes is not None:
        inv.notes = notes
    if follow_up_date:
        inv.follow_up_date = date.fromisoformat(follow_up_date)
    if contact_email is not None:
        inv.contact_email = contact_email
    if intro_path is not None:
        inv.intro_path = intro_path

    session.add(inv)
    session.commit()
    return RedirectResponse(url=f"/investor/{investor_id}", status_code=303)


@app.post("/api/investors/{investor_id}/rescore")
def trigger_rescore(
    investor_id: int,
    session: Session = Depends(get_session),
):
    inv = rescore_investor(session, investor_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Investor not found")
    return RedirectResponse(url=f"/investor/{investor_id}", status_code=303)


@app.delete("/api/investors/{investor_id}")
def delete_investor(
    investor_id: int,
    session: Session = Depends(get_session),
):
    inv = session.get(Investor, investor_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Investor not found")
    session.delete(inv)
    session.commit()
    return JSONResponse({"status": "deleted"})


@app.post("/api/flush")
def flush_investors(session: Session = Depends(get_session)):
    """
    Delete 'new' (untouched) investors in two passes:
      1. Scored below 45 — not worth reviewing
      2. Scraped more than 30 days ago with no action taken
    Never deletes investors with status other than 'new'.
    """
    from datetime import timedelta
    cutoff = datetime.utcnow() - timedelta(days=30)

    low_score = session.exec(
        select(Investor).where(
            Investor.status == InvestorStatus.NEW,
            Investor.fit_score != None,  # noqa: E711
            Investor.fit_score < 45,
        )
    ).all()

    stale = session.exec(
        select(Investor).where(
            Investor.status == InvestorStatus.NEW,
            Investor.scraped_at < cutoff,
        )
    ).all()

    to_delete = {i.id: i for i in low_score}
    to_delete.update({i.id: i for i in stale})

    for inv in to_delete.values():
        session.delete(inv)
    session.commit()

    return JSONResponse({
        "deleted":   len(to_delete),
        "low_score": len(low_score),
        "stale":     len(stale),
    })


@app.get("/api/stats")
def get_stats(session: Session = Depends(get_session)):
    investors = session.exec(select(Investor)).all()
    return {
        "total":    len(investors),
        "by_status": {s.value: sum(1 for i in investors if i.status == s.value) for s in InvestorStatus},
        "score_dist": {
            "excellent": sum(1 for i in investors if (i.fit_score or 0) >= 85),
            "good":      sum(1 for i in investors if 65 <= (i.fit_score or 0) < 85),
            "moderate":  sum(1 for i in investors if 45 <= (i.fit_score or 0) < 65),
            "weak":      sum(1 for i in investors if 0 < (i.fit_score or 0) < 45),
            "unscored":  sum(1 for i in investors if i.fit_score is None),
        },
        "scrape_status": scrape_status,
    }
