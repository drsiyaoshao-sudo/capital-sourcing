"""
Notification module.

  fit_score > 90  →  WhatsApp (CallMeBot) — immediate
  fit_score > 75  →  Email (Gmail SMTP) — immediate
  weekly Monday   →  Digest: top new investors + pipeline status
  daily 8 AM      →  Health-check email
"""
from __future__ import annotations

import logging
import os
import smtplib
import urllib.parse
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import httpx
from sqlmodel import Session, select

from config import SCORE_EXCELLENT, SCORE_GOOD
from database import Investor, InvestorStatus, engine

logger = logging.getLogger(__name__)

CALLMEBOT_PHONE  = os.getenv("CALLMEBOT_PHONE", "")
CALLMEBOT_APIKEY = os.getenv("CALLMEBOT_APIKEY", "")
GMAIL_USER       = os.getenv("GMAIL_USER", "")
GMAIL_APP_PASS   = os.getenv("GMAIL_APP_PASS", "")
NOTIFY_EMAIL     = os.getenv("NOTIFY_EMAIL", GMAIL_USER)

SCORE_WHATSAPP = 90
SCORE_EMAIL    = 75


def send_whatsapp(message: str) -> bool:
    if not CALLMEBOT_PHONE or not CALLMEBOT_APIKEY:
        logger.warning("[whatsapp] Credentials not set — skipping")
        return False
    encoded = urllib.parse.quote(message)
    url = f"https://api.callmebot.com/whatsapp.php?phone={CALLMEBOT_PHONE}&text={encoded}&apikey={CALLMEBOT_APIKEY}"
    try:
        resp = httpx.get(url, timeout=15)
        if resp.status_code == 200:
            logger.info("[whatsapp] Sent")
            return True
        logger.warning(f"[whatsapp] HTTP {resp.status_code}")
        return False
    except Exception as e:
        logger.error(f"[whatsapp] Failed: {e}")
        return False


def send_email(subject: str, html_body: str, plain_body: str = "") -> bool:
    if not GMAIL_USER or not GMAIL_APP_PASS:
        logger.warning("[email] Gmail credentials not set — skipping")
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = f"Investor Agent <{GMAIL_USER}>"
    msg["To"]      = NOTIFY_EMAIL

    if plain_body:
        msg.attach(MIMEText(plain_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    try:
        with smtplib.SMTP("smtp.gmail.com", 587) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.login(GMAIL_USER, GMAIL_APP_PASS)
            smtp.sendmail(GMAIL_USER, NOTIFY_EMAIL, msg.as_string())
        logger.info(f"[email] Sent: {subject}")
        return True
    except Exception as e:
        logger.error(f"[email] Failed '{subject}': {e}")
        return False


def notify_investor(investor: Investor) -> None:
    score = investor.fit_score
    if score is None:
        return
    if score > SCORE_WHATSAPP:
        _send_whatsapp_alert(investor)
    if score > SCORE_EMAIL:
        _send_email_alert(investor)


def _send_whatsapp_alert(investor: Investor) -> None:
    score  = investor.fit_score
    stars  = "🌟" * (3 if score >= 95 else 2 if score >= 90 else 1)
    name   = f" — {investor.partner_name}" if investor.partner_name else ""
    msg = (
        f"{stars} STRONG INVESTOR MATCH — {score}/100\n\n"
        f"*{investor.firm_name}*{name}\n"
        f"📊 Stage: {investor.fund_stage or 'Unknown'}\n"
        f"💡 {investor.fit_headline or ''}\n\n"
        f"🔗 {investor.url}"
    )
    send_whatsapp(msg)


def _send_email_alert(investor: Investor) -> None:
    import json
    pros    = json.loads(investor.fit_pros)    if investor.fit_pros    else []
    cons    = json.loads(investor.fit_cons)    if investor.fit_cons    else []
    reasons = json.loads(investor.fit_reasons) if investor.fit_reasons else []

    score       = investor.fit_score
    score_color = "#16a34a" if score >= 85 else "#ca8a04" if score >= 65 else "#ea580c"
    partner_str = f" · {investor.partner_name}" if investor.partner_name else ""
    stage_str   = investor.fund_stage or "Unknown stage"
    check_str   = ""
    if investor.check_size_min or investor.check_size_max:
        lo = f"${investor.check_size_min:,}" if investor.check_size_min else "?"
        hi = f"${investor.check_size_max:,}" if investor.check_size_max else "?"
        check_str = f" · Check: {lo}–{hi}"

    pros_html    = "".join(f"<li>✅ {p}</li>" for p in pros)
    cons_html    = "".join(f"<li>⚠️ {c}</li>" for c in cons)
    reasons_html = "".join(f"<li>→ {r}</li>" for r in reasons)

    html = f"""
    <div style="font-family:sans-serif;max-width:620px;margin:0 auto;background:#111;color:#e5e7eb;padding:24px;border-radius:12px;">
      <div style="border-bottom:1px solid #374151;padding-bottom:16px;margin-bottom:20px;">
        <h2 style="margin:0;color:#a78bfa;">Investor Match Alert</h2>
        <p style="margin:4px 0 0;color:#9ca3af;font-size:13px;">New investor above {SCORE_EMAIL}/100 threshold</p>
      </div>

      <div style="display:flex;align-items:center;gap:16px;margin-bottom:20px;">
        <div style="width:60px;height:60px;border-radius:50%;background:{score_color};display:flex;align-items:center;
          justify-content:center;font-size:20px;font-weight:bold;color:#fff;flex-shrink:0;">{score}</div>
        <div>
          <h3 style="margin:0;color:#f9fafb;">{investor.firm_name}</h3>
          <p style="margin:2px 0 0;color:#9ca3af;font-size:14px;">{stage_str}{check_str}{partner_str}</p>
          <p style="margin:4px 0 0;color:#d1d5db;font-size:13px;font-style:italic;">{investor.fit_headline or ''}</p>
        </div>
      </div>

      {"<div style='margin-bottom:16px;'><h4 style='color:#34d399;margin:0 0 6px;font-size:13px;'>WHY IT FITS</h4><ul style='margin:0;padding-left:20px;color:#d1d5db;font-size:14px;'>" + pros_html + "</ul></div>" if pros else ""}
      {"<div style='margin-bottom:16px;'><h4 style='color:#f87171;margin:0 0 6px;font-size:13px;'>CONCERNS</h4><ul style='margin:0;padding-left:20px;color:#d1d5db;font-size:14px;'>" + cons_html + "</ul></div>" if cons else ""}
      {"<div style='margin-bottom:20px;'><h4 style='color:#fbbf24;margin:0 0 6px;font-size:13px;'>OUTREACH TIPS</h4><ul style='margin:0;padding-left:20px;color:#d1d5db;font-size:14px;'>" + reasons_html + "</ul></div>" if reasons else ""}

      <a href="{investor.url}" style="display:inline-block;background:#7c3aed;color:#fff;padding:10px 20px;
        border-radius:8px;text-decoration:none;font-size:14px;font-weight:500;">View Investor Profile →</a>

      <p style="margin-top:20px;color:#4b5563;font-size:12px;">
        Source: {investor.source} · Scored {datetime.utcnow().strftime('%b %d, %Y')}
      </p>
    </div>
    """

    plain = (
        f"Investor Alert — {score}/100\n\n"
        f"{investor.firm_name}{partner_str}\n"
        f"Stage: {stage_str}{check_str}\n\n"
        f"{investor.fit_headline or ''}\n\n"
        f"Link: {investor.url}\n"
    )

    send_email(
        subject=f"[Investor {score}/100] {investor.firm_name}{partner_str}",
        html_body=html,
        plain_body=plain,
    )


def send_weekly_report() -> bool:
    with Session(engine) as session:
        cutoff = datetime.utcnow() - timedelta(days=7)

        new_investors = session.exec(
            select(Investor)
            .where(Investor.scraped_at >= cutoff)
            .order_by(Investor.fit_score.desc())  # type: ignore
        ).all()

        active_investors = session.exec(
            select(Investor).where(
                Investor.status.in_([  # type: ignore
                    InvestorStatus.RESEARCHED, InvestorStatus.CONTACTED,
                    InvestorStatus.INTRO_REQUESTED, InvestorStatus.MEETING,
                    InvestorStatus.PITCHED, InvestorStatus.TERM_SHEET,
                ])
            )
        ).all()

    if not new_investors and not active_investors:
        logger.info("[weekly] Nothing to report — skipping")
        return False

    week_end   = datetime.utcnow().strftime("%b %d, %Y")
    week_start = (datetime.utcnow() - timedelta(days=7)).strftime("%b %d")
    subject    = f"Weekly Investor Digest — {week_start}–{week_end}"

    html  = _build_weekly_html(new_investors, active_investors, week_start, week_end)
    plain = _build_weekly_plain(new_investors, active_investors)

    return send_email(subject=subject, html_body=html, plain_body=plain)


def _score_badge(score):
    if score is None:
        return "<span style='background:#374151;color:#9ca3af;padding:2px 8px;border-radius:12px;font-size:12px;font-weight:bold;'>–</span>"
    color = "#16a34a" if score >= 85 else "#ca8a04" if score >= 65 else "#ea580c" if score >= 45 else "#dc2626"
    return f"<span style='background:{color};color:#fff;padding:2px 8px;border-radius:12px;font-size:12px;font-weight:bold;'>{score}</span>"


def _investor_row(inv: Investor) -> str:
    badge   = _score_badge(inv.fit_score)
    partner = f"<br><span style='color:#9ca3af;font-size:11px;'>{inv.partner_name}</span>" if inv.partner_name else ""
    hl      = f"<br><span style='color:#9ca3af;font-size:12px;font-style:italic;'>{inv.fit_headline}</span>" if inv.fit_headline else ""
    return f"""
    <tr style='border-bottom:1px solid #1f2937;'>
      <td style='padding:10px 8px;'>
        <a href='{inv.url}' style='color:#a78bfa;text-decoration:none;font-weight:500;'>{inv.firm_name}</a>
        {partner}{hl}
      </td>
      <td style='padding:10px 8px;color:#d1d5db;font-size:13px;'>{inv.fund_stage or '—'}</td>
      <td style='padding:10px 8px;'>{badge}</td>
      <td style='padding:10px 8px;'>
        <span style='background:#1f2937;color:#9ca3af;padding:2px 8px;border-radius:12px;font-size:11px;'>{inv.source}</span>
      </td>
    </tr>"""


def _pipeline_row(inv: Investor) -> str:
    colors = {
        "researched": "#1d4ed8", "contacted": "#065f46",
        "intro-requested": "#7e22ce", "meeting": "#92400e",
        "pitched": "#9a3412", "term-sheet": "#14532d",
    }
    color = colors.get(inv.status, "#374151")
    followup = f" · follow-up {inv.follow_up_date}" if inv.follow_up_date else ""
    partner  = f" — {inv.partner_name}" if inv.partner_name else ""
    return f"""
    <tr style='border-bottom:1px solid #1f2937;'>
      <td style='padding:10px 8px;'>
        <a href='{inv.url}' style='color:#a78bfa;text-decoration:none;font-weight:500;'>{inv.firm_name}{partner}</a>
      </td>
      <td style='padding:10px 8px;color:#d1d5db;font-size:13px;'>{inv.fund_stage or '—'}</td>
      <td style='padding:10px 8px;'>
        <span style='background:{color};color:#e5e7eb;padding:2px 8px;border-radius:12px;font-size:11px;'>{inv.status}</span>
      </td>
      <td style='padding:10px 8px;color:#6b7280;font-size:12px;'>{followup}</td>
    </tr>"""


def _build_weekly_html(new_investors, active_investors, week_start, week_end) -> str:
    top    = [i for i in new_investors if (i.fit_score or 0) >= 65][:15]
    other  = [i for i in new_investors if (i.fit_score or 0) < 65][:10]

    top_rows      = "".join(_investor_row(i) for i in top)    or "<tr><td colspan='4' style='padding:12px;color:#6b7280;text-align:center;'>No strong matches this week</td></tr>"
    other_rows    = "".join(_investor_row(i) for i in other)  or "<tr><td colspan='4' style='padding:12px;color:#6b7280;text-align:center;'>None</td></tr>"
    pipeline_rows = "".join(_pipeline_row(i) for i in active_investors) or "<tr><td colspan='4' style='padding:12px;color:#6b7280;text-align:center;'>No active outreach</td></tr>"

    ts = "width:100%;border-collapse:collapse;font-size:14px;"
    th = "text-align:left;padding:8px;color:#6b7280;font-size:11px;text-transform:uppercase;letter-spacing:.05em;border-bottom:1px solid #374151;"

    return f"""
    <div style="font-family:sans-serif;max-width:700px;margin:0 auto;background:#111;color:#e5e7eb;padding:28px;border-radius:12px;">
      <div style="border-bottom:1px solid #374151;padding-bottom:20px;margin-bottom:24px;">
        <h2 style="margin:0;color:#a78bfa;">Weekly Investor Digest</h2>
        <p style="margin:4px 0 0;color:#9ca3af;font-size:13px;">{week_start} – {week_end} · {len(new_investors)} new investors found</p>
      </div>
      <div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:24px;">
        <div style="background:#7c3aed33;border:1px solid #7c3aed55;padding:10px 16px;border-radius:10px;text-align:center;">
          <div style="font-size:22px;font-weight:bold;color:#a78bfa;">{len(new_investors)}</div>
          <div style="font-size:11px;color:#9ca3af;">New</div>
        </div>
        <div style="background:#16a34a33;border:1px solid #16a34a55;padding:10px 16px;border-radius:10px;text-align:center;">
          <div style="font-size:22px;font-weight:bold;color:#4ade80;">{sum(1 for i in new_investors if (i.fit_score or 0) >= 85)}</div>
          <div style="font-size:11px;color:#9ca3af;">Score 85+</div>
        </div>
        <div style="background:#92400e33;border:1px solid #92400e55;padding:10px 16px;border-radius:10px;text-align:center;">
          <div style="font-size:22px;font-weight:bold;color:#fbbf24;">{len(active_investors)}</div>
          <div style="font-size:11px;color:#9ca3af;">In Pipeline</div>
        </div>
      </div>
      <h3 style="color:#f9fafb;font-size:14px;margin:0 0 10px;">🎯 Top Matches (score ≥ 65)</h3>
      <table style="{ts}">
        <thead><tr>
          <th style="{th}">Investor</th><th style="{th}">Stage</th>
          <th style="{th}">Score</th><th style="{th}">Source</th>
        </tr></thead>
        <tbody>{top_rows}</tbody>
      </table>
      <h3 style="color:#f9fafb;font-size:14px;margin:24px 0 10px;">📋 Other New Investors</h3>
      <table style="{ts}">
        <thead><tr>
          <th style="{th}">Investor</th><th style="{th}">Stage</th>
          <th style="{th}">Score</th><th style="{th}">Source</th>
        </tr></thead>
        <tbody>{other_rows}</tbody>
      </table>
      <h3 style="color:#f9fafb;font-size:14px;margin:24px 0 10px;">📊 Active Outreach Pipeline</h3>
      <table style="{ts}">
        <thead><tr>
          <th style="{th}">Investor</th><th style="{th}">Stage</th>
          <th style="{th}">Status</th><th style="{th}">Follow-up</th>
        </tr></thead>
        <tbody>{pipeline_rows}</tbody>
      </table>
      <div style="margin-top:24px;padding-top:20px;border-top:1px solid #374151;text-align:center;">
        <p style="color:#4b5563;font-size:12px;margin:0;">
          Investor Sourcing Agent · Powered by Claude Sonnet · {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}
        </p>
      </div>
    </div>
    """


def _build_weekly_plain(new_investors, active_investors) -> str:
    lines = [
        f"WEEKLY INVESTOR DIGEST — {len(new_investors)} new investors\n",
        "=" * 50,
        "\nTOP MATCHES (score ≥ 65):",
    ]
    for i in [x for x in new_investors if (x.fit_score or 0) >= 65][:15]:
        partner = f" — {i.partner_name}" if i.partner_name else ""
        lines.append(f"  [{i.fit_score}/100] {i.firm_name}{partner}  →  {i.url}")

    lines += ["\nACTIVE PIPELINE:"]
    for i in active_investors:
        partner = f" — {i.partner_name}" if i.partner_name else ""
        lines.append(f"  [{i.status.upper()}] {i.firm_name}{partner}")

    return "\n".join(lines)


def send_health_check() -> bool:
    now = datetime.utcnow()
    cutoff_24h = now - timedelta(hours=24)

    with Session(engine) as session:
        all_inv    = session.exec(select(Investor)).all()
        new_today  = [i for i in all_inv if i.scraped_at and i.scraped_at >= cutoff_24h]
        top_today  = sorted([i for i in new_today if (i.fit_score or 0) >= 65],
                             key=lambda i: i.fit_score or 0, reverse=True)[:5]
        pipeline   = [i for i in all_inv if i.status in (
                          InvestorStatus.RESEARCHED, InvestorStatus.CONTACTED,
                          InvestorStatus.INTRO_REQUESTED, InvestorStatus.MEETING,
                          InvestorStatus.PITCHED, InvestorStatus.TERM_SHEET)]
        unscored   = sum(1 for i in all_inv if i.fit_score is None)
        excellent  = sum(1 for i in all_inv if (i.fit_score or 0) >= 85)

    date_str = now.strftime("%A, %b %d %Y")
    time_str = now.strftime("%H:%M UTC")

    rows = ""
    for i in top_today:
        color = "#16a34a" if (i.fit_score or 0) >= 85 else "#ca8a04"
        partner = f" — {i.partner_name}" if i.partner_name else ""
        rows += f"""
        <tr style='border-bottom:1px solid #1f2937;'>
          <td style='padding:8px;'>
            <a href='http://localhost:8001/investor/{i.id}'
               style='color:#a78bfa;text-decoration:none;font-size:13px;'>{i.firm_name}{partner}</a>
            <div style='color:#6b7280;font-size:11px;'>{i.fund_stage or 'N/A'}</div>
          </td>
          <td style='padding:8px;text-align:center;'>
            <span style='background:{color};color:#fff;padding:2px 8px;border-radius:10px;
              font-size:12px;font-weight:bold;'>{i.fit_score}</span>
          </td>
          <td style='padding:8px;color:#6b7280;font-size:12px;'>{i.source}</td>
        </tr>"""

    if not rows:
        rows = "<tr><td colspan='3' style='padding:10px;color:#6b7280;text-align:center;font-size:13px;'>No high-score investors in last 24h</td></tr>"

    pl_rows = ""
    for i in pipeline:
        sc = {"researched":"#1d4ed8","contacted":"#065f46","intro-requested":"#7e22ce",
              "meeting":"#92400e","pitched":"#9a3412","term-sheet":"#14532d"}.get(i.status,"#374151")
        partner = f" — {i.partner_name}" if i.partner_name else ""
        pl_rows += f"""
        <tr style='border-bottom:1px solid #1f2937;'>
          <td style='padding:8px;color:#d1d5db;font-size:13px;'>{i.firm_name}{partner}</td>
          <td style='padding:8px;color:#9ca3af;font-size:12px;'>{i.fund_stage or '—'}</td>
          <td style='padding:8px;'>
            <span style='background:{sc};color:#e5e7eb;padding:2px 8px;border-radius:10px;font-size:11px;'>{i.status}</span>
          </td>
        </tr>"""

    if not pl_rows:
        pl_rows = "<tr><td colspan='3' style='padding:10px;color:#6b7280;text-align:center;font-size:13px;'>No active outreach</td></tr>"

    th = "text-align:left;padding:6px 8px;color:#6b7280;font-size:11px;text-transform:uppercase;letter-spacing:.05em;border-bottom:1px solid #374151;"

    html = f"""
    <div style="font-family:sans-serif;max-width:600px;margin:0 auto;background:#111;color:#e5e7eb;padding:24px;border-radius:12px;">
      <div style="display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #374151;padding-bottom:16px;margin-bottom:20px;">
        <div>
          <h2 style="margin:0;color:#a78bfa;font-size:18px;">Investor Agent — Daily Check-in</h2>
          <p style="margin:4px 0 0;color:#6b7280;font-size:12px;">{date_str} · {time_str}</p>
        </div>
        <div style="background:#16a34a;color:#fff;padding:6px 14px;border-radius:20px;font-size:13px;font-weight:600;">✓ Running</div>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:20px;">
        <div style="flex:1;min-width:100px;background:#1f2937;border-radius:10px;padding:12px;text-align:center;">
          <div style="font-size:22px;font-weight:bold;color:#a78bfa;">{len(new_today)}</div>
          <div style="font-size:11px;color:#9ca3af;">New (24h)</div>
        </div>
        <div style="flex:1;min-width:100px;background:#1f2937;border-radius:10px;padding:12px;text-align:center;">
          <div style="font-size:22px;font-weight:bold;color:#4ade80;">{excellent}</div>
          <div style="font-size:11px;color:#9ca3af;">Score 85+</div>
        </div>
        <div style="flex:1;min-width:100px;background:#1f2937;border-radius:10px;padding:12px;text-align:center;">
          <div style="font-size:22px;font-weight:bold;color:#fbbf24;">{len(pipeline)}</div>
          <div style="font-size:11px;color:#9ca3af;">In Pipeline</div>
        </div>
        <div style="flex:1;min-width:100px;background:#1f2937;border-radius:10px;padding:12px;text-align:center;">
          <div style="font-size:22px;font-weight:bold;color:#d1d5db;">{len(all_inv)}</div>
          <div style="font-size:11px;color:#9ca3af;">Total</div>
        </div>
      </div>
      <h3 style="color:#f9fafb;font-size:13px;margin:0 0 8px;">🎯 Top New Matches (last 24h)</h3>
      <table style="width:100%;border-collapse:collapse;margin-bottom:20px;">
        <thead><tr>
          <th style="{th}">Investor</th><th style="{th}">Score</th><th style="{th}">Source</th>
        </tr></thead>
        <tbody>{rows}</tbody>
      </table>
      <h3 style="color:#f9fafb;font-size:13px;margin:0 0 8px;">📋 Active Pipeline</h3>
      <table style="width:100%;border-collapse:collapse;margin-bottom:20px;">
        <thead><tr>
          <th style="{th}">Investor</th><th style="{th}">Stage</th><th style="{th}">Status</th>
        </tr></thead>
        <tbody>{pl_rows}</tbody>
      </table>
      <div style="text-align:center;padding-top:16px;border-top:1px solid #374151;">
        <a href="http://localhost:8001"
           style="display:inline-block;background:#7c3aed;color:#fff;padding:8px 20px;
             border-radius:8px;text-decoration:none;font-size:13px;font-weight:500;">
          Open Dashboard →
        </a>
        {"<p style='color:#ef4444;font-size:12px;margin-top:10px;'>⚠ " + str(unscored) + " investors still unscored</p>" if unscored > 10 else ""}
      </div>
    </div>
    """

    plain = (
        f"Investor Agent — Daily Check-in ({date_str})\n"
        f"Status: RUNNING ✓\n\n"
        f"New (24h): {len(new_today)}\n"
        f"Score 85+: {excellent}\n"
        f"In pipeline: {len(pipeline)}\n"
        f"Total: {len(all_inv)}\n\n"
        f"Dashboard: http://localhost:8001\n"
    )

    return send_email(
        subject=f"✓ Investor Agent running — {len(new_today)} new today ({date_str})",
        html_body=html,
        plain_body=plain,
    )
