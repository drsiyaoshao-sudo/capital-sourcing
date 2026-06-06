"""
Investor Sourcing Agent configuration — raise profile, VC firm list, scoring thresholds.
"""
from __future__ import annotations

# ── Startup raise profile (defaults — editable via /settings UI) ──────────────
RAISE_PROFILE_DEFAULTS: dict = {
    "company_name": "Crucible",
    "raise_stage": "seed",
    "raise_amount": 2_000_000,
    "sectors": [
        "devtools", "hardware-AI", "engineering-governance", "deep-tech",
        "B2B-SaaS", "AI-native", "physics-simulation", "IoT",
    ],
    "geography_preference": "North America",
    "company_description": """
Company: Crucible (cruciblestudio.ca) — Montréal, QC, Canada
Stage: Early Access · Live May 2026 · Raising $2M Seed
Founders: Siyao Shao (PhD Mech. Eng.) · Roxanne Turcotte (PhD Physics)
Contact: sshao@cruciblestudio.ca · rturcotte@cruciblestudio.ca

WHAT WE DO
Crucible is an AI-native engineering governance platform for hardware teams.
Tagline: Spec → Silicon. Not a build tool. Not generic AI. The layer that governs
the full design process — from requirements through compliance — with physics grounding
and a human always in the loop.

THE PROBLEM
Hardware failure is brutally expensive: 67% of hardware startups fail during production
scaling (vs 30-40% for software). Traditional tools fail differently:
- EDA (Ansys, Comsol, Cadence): $320K license, siloed, zero CI/CD
- PLM/Dev (Jira, Confluence, Slack): no physics grounding, double the work
- Generic AI (Claude, ChatGPT, Copilot): severe hallucination, leaks IP, no auditability

THE SOLUTION — CRUCIBLE PLATFORM
Built on 3 pillars:
01 AI-GOVERNED CODESIGN — Forge at the center: LLM-native knowledge layer,
   every engineering artifact AI-readable, compressed and encrypted on-device
02 PHYSICS FIRST — PINN simulation, EDA integration; AI cannot hallucinate past physics
03 HUMAN IN THE LOOP — Adversarial agent method: Agent A argues FOR, Agent B argues AGAINST,
   engineer decides. Paper trail follows. Assist, not replace.

MODULES (all fed by Crucible-Forge knowledge layer):
✓ LIVE: Specs (wants → specs), Hardware (parts/firmware/PCB), Management (tracking)
  BUILDING: Neuron (PINN sim + EDA API), Hybrid (local-cloud intelligence)
  PLANNED: Compliance (reg verification), IP (novelty scout + filing), Silicon (ASIC + MEMS)

WHY NOW
- 60-70 sensors per humanoid robot, constant firmware updates — hardware complexity explodes
- LLMs crossed engineering reasoning threshold 18 months ago
- $1.2T high-stakes market today (Space 2.0 + MedTech); Space 2.0 → $1T by 2034

MARKET
- TAM: $3.0B (250K teams, ~5M users, $120–300K/program)
- SAM: $730M (61K teams, 720K engineers, NA + EU)
- Beachhead: $185M (IoT startups — wearables, HVAC, RF, smart home)

BUSINESS MODEL — Per program, not per seat
- Pilot: $20K / 90 days (one project, validation)
- Program License: $120–300K / program / year (unlimited seats)
- Platform License: $600K+ / year (self-hosted, SSO, audit trail)
Growth path: $20K (Y1) → $200K (Y2) → $450K (Y3) → $800K+ (Y4)

TRACTION
- Product: Forge + Specs + Hardware modules live
- Customers: $20K pilot closed, 2 active engagements
- Ecosystem: MILA · 3 VCs · 7 angels
- Proof point — GaitSense device: 21 days (1 engineer) vs 15 weeks (team of 6) legacy

TEAM
Siyao Shao — Co-founder, Tech Lead. PhD Mechanical Engineering. Serial deep-tech
entrepreneur. Physics-native computing, AI systems. Prior: RECHO AI (MEMS, raised $1.4M),
TandemLaunch EIR.
Roxanne Turcotte — Co-founder, Science Lead. PhD Physics (astroparticle). Multi-physics
simulation, precision detectors.

LOOKING FOR
Seed VCs investing in: devtools, AI-native B2B SaaS, hardware engineering tools,
deep-tech infrastructure, engineering productivity. Ideal check: $250K–$750K.
Strong fit: investors with hardware + software portfolio, or devtools-to-enterprise thesis.
Canada/North America base preferred but open to global.
""",
}

# ── Flat company profile text (used by scorer as fallback) ────────────────────
COMPANY_PROFILE = RAISE_PROFILE_DEFAULTS["company_description"]

# ── AngelList investor search terms ──────────────────────────────────────────
ANGELLIST_QUERIES = [
    "devtools seed investor",
    "hardware AI SaaS",
    "engineering platform B2B",
    "deep tech infrastructure",
    "AI native B2B seed",
    "hardware software codesign",
    "physics simulation startup",
    "engineering productivity tools",
]

# ── Direct VC/CVC firm team pages to scrape ───────────────────────────────────
# Priority order: accelerators/foundries first → angel-stage → pre-seed/seed VCs
# CVCs removed — they invest Series A+ and require strategic fit, not right for seed.
TARGET_FIRM_URLS: list[dict] = [

    # ── Accelerators & Foundry Programs (highest signal — active at seed/pre-seed) ──
    {"firm": "Y Combinator",          "url": "https://www.ycombinator.com/people"},
    {"firm": "Alchemist Accelerator", "url": "https://alchemistaccelerator.com/team/"},
    {"firm": "Techstars",             "url": "https://www.techstars.com/team"},
    {"firm": "Creative Destruction Lab (CDL)", "url": "https://creativedestructionlab.com/team/"},
    {"firm": "SOSV / HAX",            "url": "https://sosv.com/team/"},
    {"firm": "Entrepreneur First",    "url": "https://www.joinef.com/team/"},
    {"firm": "Antler",                "url": "https://www.antler.co/team"},
    {"firm": "Plug and Play Tech",    "url": "https://www.plugandplaytechcenter.com/team/"},

    # ── Canada Accelerators & Foundry Programs ────────────────────────────────
    {"firm": "FounderFuel",           "url": "https://founderfuel.com/team/"},
    {"firm": "District 3 (Concordia)","url": "https://d3center.ca/team/"},
    {"firm": "Centech (ÉTS)",         "url": "https://centech.co/en/team/"},
    {"firm": "Next AI",               "url": "https://www.nextcanada.com/next-ai/"},
    {"firm": "Cycle Capital",         "url": "https://cyclecapital.com/en/team/"},
    {"firm": "MILA Innovation Fund",  "url": "https://mila.quebec/en/"},

    # ── Angel-Stage & Pre-Seed Funds ──────────────────────────────────────────
    {"firm": "Precursor Ventures",    "url": "https://precursorvc.com/team/"},
    {"firm": "Hustle Fund",           "url": "https://www.hustlefund.vc/team"},
    {"firm": "Indie.vc",              "url": "https://indie.vc/"},
    {"firm": "K9 Ventures",           "url": "https://k9ventures.com/"},
    {"firm": "Compound",              "url": "https://compound.vc/team"},
    {"firm": "First Check Ventures",  "url": "https://firstcheck.vc/team"},
    {"firm": "Waveform Ventures",     "url": "https://waveform.vc/"},

    # ── Seed VCs — DevTools / B2B SaaS ───────────────────────────────────────
    {"firm": "Heavybit",              "url": "https://www.heavybit.com/team"},
    {"firm": "Boldstart Ventures",    "url": "https://boldstart.vc/team/"},
    {"firm": "Unusual Ventures",      "url": "https://www.unusual.vc/team"},
    {"firm": "SignalFire",            "url": "https://signalfire.com/team/"},
    {"firm": "Craft Ventures",        "url": "https://www.craftventures.com/team"},

    # ── Seed VCs — AI-Native / Deep-Tech ──────────────────────────────────────
    {"firm": "Radical Ventures",      "url": "https://radical.ventures/team/"},
    {"firm": "First Round Capital",   "url": "https://firstround.com/team/"},
    {"firm": "Root Ventures",         "url": "https://root.vc/team/"},
    {"firm": "Eclipse Ventures",      "url": "https://eclipse.capital/team/"},
    {"firm": "DCVC",                  "url": "https://www.dcvc.com/team/"},

    # ── Canada Seed VCs ───────────────────────────────────────────────────────
    {"firm": "Real Ventures",         "url": "https://realventures.com/team/"},
    {"firm": "Inovia Capital",        "url": "https://www.inovia.vc/team/"},
    {"firm": "BDC Capital",           "url": "https://www.bdc.ca/en/bdc-capital"},
    {"firm": "Stellation Ventures",   "url": "https://stellation.ventures/"},
    {"firm": "Rhino Ventures",        "url": "https://rhinoventures.ca/"},
    {"firm": "Garage Capital",        "url": "https://garagecapital.ca/team/"},
]

# ── Hard cap: investors extracted per firm/source per run ─────────────────────
MAX_PER_SOURCE = 30

# ── Scoring thresholds ────────────────────────────────────────────────────────
SCORE_EXCELLENT = 85   # Stage + sector + check size all align  → WhatsApp alert
SCORE_GOOD = 65        # 2 of 3 primary dimensions align        → email alert
SCORE_MODERATE = 45    # Single strong overlap (sector only, etc.)
