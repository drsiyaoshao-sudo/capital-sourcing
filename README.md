# Investor Sourcing Agent

A self-hosted fundraising CRM that finds seed investors, scores how well each one fits your
raise with Claude, and pushes the strong matches to you by WhatsApp and email.

Built for [Crucible](https://cruciblestudio.ca)'s $2M hardware/deep-tech seed. The raise
profile itself is data — edit it in the `/settings` UI — but the scoring rubric and firm list
are tuned for that specific raise; see
[Retargeting to your own company and ask](#retargeting-to-your-own-company-and-ask).

```
scrape → dedup → Claude fit score (0–100) → alert → outreach pipeline
```

## What it does

- **Scrapes** VC and accelerator team pages for partners (36 firms configured in `config.py`),
  plus optional Crunchbase enrichment.
- **Scores** every new investor 0–100 against your raise profile using Claude Sonnet with
  structured outputs — stage fit, sector fit, check size, geography, recent activity,
  portfolio fit — and returns a headline, pros, cons, and outreach talking points.
- **Alerts** you immediately: WhatsApp for scores ≥ 90, email for ≥ 75, plus a Monday digest
  and a daily health check.
- **Tracks** outreach through a 9-stage pipeline (`new → researched → contacted →
  intro-requested → meeting → pitched → term-sheet → passed / invested`) with notes,
  follow-up dates, contact email, and the intro path.

## Quick start

```bash
pip install -r requirements.txt

cp .env.example .env      # then fill in ANTHROPIC_API_KEY at minimum
mkdir -p static           # gitignored, but the app mounts it at startup

python3 seed_investors.py # 23 curated accelerators / angel funds / seed VCs
uvicorn main:app --reload
```

Open http://localhost:8000, go to **Settings**, and replace the raise profile with your own
company description, stage, target amount, and sectors. Then hit **Scrape** on the dashboard.

Everything lives in a single SQLite file (`investors.db` by default; override with
`INVESTOR_AGENT_DB`).

## Retargeting to your own company and ask

The raise profile is data, but the *scoring rubric and firm list are not* — they were tuned for
a $2M hardware/deep-tech seed. Retargeting to a different company, stage, or ask takes five
steps, in this order.

### 1. Raise profile → `/settings` (no code)

Company name, description (the pitch text sent to Claude), target amount, stage, sectors (one
per line), geography, deck URL. Saving takes effect on the very next score — `raise_profile.py`
reads the live DB row, not `config.py`.

The description is the single highest-leverage field: Claude sees it verbatim as the "STARTUP
RAISE PROFILE" block, and the fallback scorer runs TF-IDF against it. Keep the structure of the
default (what you do, problem, solution, market, traction, team, **LOOKING FOR**) — the
`LOOKING FOR` section is what drives check-size and stage judgments.

> `RAISE_PROFILE_DEFAULTS` in `config.py` only seeds the profile row on a **first run against an
> empty DB**. If `investors.db` already exists, editing `config.py` changes nothing — use
> `/settings`, or delete the DB and reseed.

### 2. Scoring rubric → `scorer.py`

`_build_system_prompt()` hardcodes assumptions that won't transfer:

| Line | Assumption | Change it if |
| --- | --- | --- |
| Sector fit (30 pts) | Lists "hardware, deep-tech, edge AI, MEMS, IoT, industrial, climate" as strong overlap, and "fintech, consumer, SaaS only" as no overlap | Your sectors differ — this list, not the profile text, is what Claude anchors on |
| Accelerator bonus | **+10**, named programs, "highest-signal discovery path for **Crucible** at seed stage" | You're past pre-seed, or not accelerator-shaped |
| Angel/pre-seed bonus | **+5** | Same |
| CVC penalty | **−20**, "not right for a $2M seed raise" | You're raising Series A+, where CVCs are the right call |
| Mega-fund penalty | **−25** (stated twice — once as a rule, once in the TOTAL BANDS block; edit both) | You're raising growth |

### 3. Fallback rubric → `scorer_fallback.py`

Easy to miss, because it only runs when the Claude call fails — so a mistuned fallback shows up
as a handful of quietly wrong scores tagged `[fallback]`, not as an obvious break.

- `SECTOR_GROUPS` — seven keyword groups with point weights (devtools 14, AI-native 13,
  hardware 12, industrial 8, accelerator 10, angel 8, geography 4). Rewrite the keyword lists
  for your sectors and keep the total near 35.
- `STAGE_SCORE` — maps a fund's stage to 0–25 points, currently peaking at pre-seed/seed.
  Shift the peak to your stage.
- `MEGA_FUNDS` — names that take a ×0.55 multiplier.
- Geography penalty — a hardcoded ×0.75 for anything outside North America / Canada / Global.
  Edit the allowlist in `score_investor_fallback()` if you're raising elsewhere.

### 4. Sourcing targets → `config.py`

- `TARGET_FIRM_URLS` — 36 firms, all seed-stage accelerators and deep-tech/devtools VCs.
  Replace wholesale; each entry is just `{"firm": ..., "url": <team page>}`.
- `ANGELLIST_QUERIES` — search terms. Currently inert (the AngelList scraper is stubbed), but
  keep them current if you re-enable it.
- `SEED_INVESTORS` in `seed_investors.py` — 23 curated records for firms whose pages can't be
  scraped. These are hand-written for a hardware seed raise; delete or replace them, since
  irrelevant seeds cost you a Claude call each against the daily cap.

### 5. Alert thresholds → `notifier.py`

`SCORE_WHATSAPP = 90` and `SCORE_EMAIL = 75`. If a retuned rubric shifts your score
distribution, these move with it — check `GET /api/stats` (`score_dist`) after the first scored
batch and adjust so WhatsApp stays rare. `SCORE_EXCELLENT` / `SCORE_GOOD` / `SCORE_MODERATE` in
`config.py` are separate, and only affect dashboard colors.

### Then re-score

Existing investors keep their old scores — nothing re-scores automatically. Either re-score
one at a time from an investor's detail page, or clear the scores and let the pipeline redo
them under the cap:

```bash
sqlite3 investors.db "UPDATE investor SET fit_score = NULL, scored_at = NULL;"
curl -sX POST http://localhost:8000/api/score   # 50/day cap — repeat across days for a large DB
```

Re-scoring re-fires notifications for anything crossing 75/90, so expect a burst of alerts, or
unset the Gmail/CallMeBot vars for the run.

## Configuration

`.env` — see [.env.example](.env.example):

| Variable | Required | Purpose |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | yes | Claude fit scoring. Without it every score falls back to the local TF-IDF scorer. |
| `GMAIL_USER` / `GMAIL_APP_PASS` | no | Outbound alerts via Gmail SMTP. Outbound only — no inbox scraping. |
| `NOTIFY_EMAIL` | no | Where alerts go. Defaults to `GMAIL_USER`. |
| `CALLMEBOT_PHONE` / `CALLMEBOT_APIKEY` | no | WhatsApp alerts for scores ≥ 90 via CallMeBot. |
| `CRUNCHBASE_API_KEY` | no | Enriched investor data via the Crunchbase Basic API. |
| `INVESTOR_AGENT_DB` | no | SQLite path. Defaults to `investors.db`. |

`config.py` — the sourcing targets and scoring knobs:

- `RAISE_PROFILE_DEFAULTS` — seeds the raise profile on first run. The `/settings` UI takes
  over from there; `config.py` is only the fallback.
- `TARGET_FIRM_URLS` — the firms whose team pages get scraped, grouped accelerators →
  angel/pre-seed → seed VCs → Canada.
- `MAX_PER_SOURCE` — hard cap of 30 investors extracted per firm per run.
- `SCORE_EXCELLENT` / `SCORE_GOOD` / `SCORE_MODERATE` — the 85 / 65 / 45 band boundaries used
  for dashboard color coding.

## Scoring

`scorer.py` sends each investor's profile to Claude with a rubric worth 100 points across six
dimensions, then applies adjustments: **+10** for accelerators and foundry programs, **+5**
for angel and pre-seed funds, **−20** for CVCs, **−25** for mega-funds. All four exist because
the target raise is a $2M seed — retune them in `_build_system_prompt` if yours isn't
([how](#2-scoring-rubric--scorerpy)).

Two guardrails:

- **Daily cap.** `DAILY_CLAUDE_CAP = 50` Claude-scored investors per UTC day. Past that,
  scoring defers to the next run rather than burning API budget.
- **Fallback scorer.** If the Claude call fails, [scorer_fallback.py](scorer_fallback.py)
  scores locally — stage match, sector keyword match, and TF-IDF cosine similarity against the
  raise profile. Fallback-scored investors are tagged `[fallback]` in their headline, which is
  also how the daily cap counts real Claude calls.

Re-score any investor from its detail page after editing the raise profile.

## Scrapers

| Module | Status |
| --- | --- |
| [scrapers/investor_db.py](scrapers/investor_db.py) | **Active.** Fetches each firm's team page, extracts partners by title keyword (skipping ops/legal/HR roles), and falls back to a firm-level record when partners can't be parsed. |
| [scrapers/crunchbase.py](scrapers/crunchbase.py) | **Partial.** Uses the Crunchbase Basic API when `CRUNCHBASE_API_KEY` is set; otherwise tries direct org pages and returns `[]` on Cloudflare blocks. |
| [scrapers/angellist.py](scrapers/angellist.py) | **Disabled.** Cloudflare bot protection. Stubbed out, kept for future re-enablement. |
| [scrapers/email_signals.py](scrapers/email_signals.py) | **Disabled.** Too noisy — newsletter and digest spam. |

Because two of four sources are stubs, `seed_investors.py` carries the curated records for
firms whose pages are JS-rendered and can't be scraped. It's idempotent — safe to re-run.

Dedup is by `Investor.url`, which is the partner's LinkedIn/Crunchbase URL when one is found,
a synthetic `{firm_url}#partner-{slug}` when it isn't, and `manual://{firm}/{partner}` for
hand-added entries.

## Routes

**Pages** — `/` dashboard (filter by status, source, stage, min score; sort by score, date, or
firm) · `/investor/{id}` detail · `/pipeline` active outreach with overdue follow-ups
highlighted · `/settings` raise profile editor.

**API** — `POST /api/scrape` and `POST /api/score` (background tasks, guarded by a single
in-process `running` flag) · `GET /api/scrape-status` · `GET /api/stats` ·
`POST /api/investors/add` (scores synchronously and alerts on the spot) ·
`POST /api/investors/{id}/update` · `POST /api/investors/{id}/rescore` ·
`DELETE /api/investors/{id}` · `POST /api/weekly-report` · `POST /api/health-check`.

`POST /api/flush` prunes untouched leads: `new` investors scored below 45, plus `new`
investors scraped more than 30 days ago. It never touches an investor you've moved out of
`new`. The lifetime count (`RaiseProfile.total_investors_ever`) survives flushes.

## Scheduling

The app does no scheduling of its own — drive it from system cron against the HTTP API:

```cron
0  6 * * *  curl -sX POST http://localhost:8000/api/scrape
0  8 * * *  curl -sX POST http://localhost:8000/api/health-check
0  9 * * 1  curl -sX POST http://localhost:8000/api/weekly-report
```

## Layout

```
main.py              FastAPI app — routes, background tasks, template helpers
database.py          SQLModel schema (Investor, RaiseProfile), upsert + migrations
config.py            Raise profile defaults, target firm list, score thresholds
raise_profile.py     Reads the live profile from the DB, falls back to config.py
scorer.py            Claude scoring + daily cap
scorer_fallback.py   Local TF-IDF scorer, no API needed
notifier.py          WhatsApp, Gmail SMTP, weekly digest, health check
seed_investors.py    23 curated investor records — run once
scrapers/            Team-page, Crunchbase, AngelList, email-signal sources
templates/           Jinja2 — dashboard, detail, tracker, settings
```

## Notes

- `.env` and `*.db` are gitignored. Don't commit either — the DB holds your pipeline notes.
- `static/` is gitignored but mounted at startup, so create it after cloning or the app won't
  boot.
- Scraping third-party team pages is rate-limit-sensitive and page structures change; expect
  the team-page scraper to need occasional selector maintenance.
