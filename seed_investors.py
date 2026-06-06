"""
Seed the investor database with curated records for accelerators, foundry programs,
angel funds, and pre-seed VCs that are hard to scrape (JS-rendered pages).

Run once:  python3 seed_investors.py
Idempotent — skips records whose URL already exists.
"""
from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv
load_dotenv()

from database import create_db, engine, upsert_investor
from sqlmodel import Session

# ── Curated investor seed data ────────────────────────────────────────────────
# Fields: firm_name, partner_name, partner_title, url, fund_stage, check_size_min,
#         check_size_max, sectors (JSON string), geography, investment_thesis, source

SEED_INVESTORS = [

    # ═══════════════════════════════════════════════════════════════
    # ACCELERATORS & FOUNDRY PROGRAMS
    # ═══════════════════════════════════════════════════════════════

    {
        "firm_name":         "Y Combinator",
        "partner_name":      "Garry Tan",
        "partner_title":     "CEO / Partner",
        "url":               "https://www.ycombinator.com/apply",
        "website":           "https://www.ycombinator.com",
        "fund_stage":        "pre-seed",
        "check_size_min":    500_000,
        "check_size_max":    500_000,
        "sectors":           '["devtools", "B2B-SaaS", "hardware", "AI", "deep-tech"]',
        "geography":         "Global",
        "investment_thesis": "YC funds early-stage startups across all sectors with $500K for 7% equity. "
                             "Strong portfolio in devtools (GitHub, Stripe, Dropbox) and hardware. "
                             "2 batches/year (W and S). Apply at ycombinator.com/apply.",
        "source":            "manual",
    },
    {
        "firm_name":         "Alchemist Accelerator",
        "partner_name":      "Ravi Belani",
        "partner_title":     "Managing Director",
        "url":               "https://alchemistaccelerator.com/apply/",
        "website":           "https://alchemistaccelerator.com",
        "fund_stage":        "pre-seed",
        "check_size_min":    25_000,
        "check_size_max":    25_000,
        "sectors":           '["enterprise", "B2B-SaaS", "devtools", "AI", "deep-tech"]',
        "geography":         "North America",
        "investment_thesis": "Enterprise-focused accelerator for B2B startups with technical founders. "
                             "$25K + 5% equity. Specialises in developer tools, AI, and deep-tech going to enterprise. "
                             "Strong network in Fortune 500 enterprise sales.",
        "source":            "manual",
    },
    {
        "firm_name":         "Creative Destruction Lab (CDL)",
        "partner_name":      "Ajay Agrawal",
        "partner_title":     "Founder",
        "url":               "https://creativedestructionlab.com/apply/",
        "website":           "https://creativedestructionlab.com",
        "fund_stage":        "pre-seed",
        "check_size_min":    None,
        "check_size_max":    None,
        "sectors":           '["AI", "deep-tech", "quantum", "hardware", "physics-simulation"]',
        "geography":         "Canada",
        "investment_thesis": "CDL is a non-equity accelerator for massively scalable science-based companies. "
                             "CDL-Montreal is MILA-affiliated — strong AI + deep-tech cohort. "
                             "Mentors are serial entrepreneurs and investors. No equity taken.",
        "source":            "manual",
    },
    {
        "firm_name":         "SOSV / HAX",
        "partner_name":      "Sean O'Sullivan",
        "partner_title":     "Managing General Partner",
        "url":               "https://hax.co/apply/",
        "website":           "https://hax.co",
        "fund_stage":        "pre-seed",
        "check_size_min":    250_000,
        "check_size_max":    250_000,
        "sectors":           '["hardware", "deep-tech", "IoT", "AI", "engineering-tools"]',
        "geography":         "Global",
        "investment_thesis": "HAX by SOSV is the world's leading hardware accelerator. $250K for 9% equity. "
                             "Strong fit for Crucible as an AI platform for hardware teams. "
                             "Portfolio includes Covariant, Desktop Metal, Enevo.",
        "source":            "manual",
    },
    {
        "firm_name":         "Techstars",
        "partner_name":      "Maëlle Gavet",
        "partner_title":     "CEO",
        "url":               "https://www.techstars.com/accelerators",
        "website":           "https://www.techstars.com",
        "fund_stage":        "pre-seed",
        "check_size_min":    120_000,
        "check_size_max":    120_000,
        "sectors":           '["B2B-SaaS", "devtools", "AI", "hardware", "deep-tech"]',
        "geography":         "Global",
        "investment_thesis": "Techstars accelerates early-stage startups globally. $120K for 6% equity. "
                             "Multiple programs including AI, IoT, and enterprise. "
                             "50+ programs worldwide including Montreal.",
        "source":            "manual",
    },
    {
        "firm_name":         "Entrepreneur First",
        "partner_name":      "Alice Bentinck",
        "partner_title":     "Co-founder",
        "url":               "https://www.joinef.com/apply/",
        "website":           "https://www.joinef.com",
        "fund_stage":        "pre-seed",
        "check_size_min":    80_000,
        "check_size_max":    80_000,
        "sectors":           '["deep-tech", "AI", "hardware", "B2B-SaaS", "engineering-tools"]',
        "geography":         "Global",
        "investment_thesis": "EF is a talent investor — backs exceptional individuals before they have a co-founder. "
                             "Strong in deep-tech and AI. London, Paris, Berlin, Singapore, Bangalore. "
                             "~£80K per founder pair. Very aligned with PhD-founder profiles like Crucible.",
        "source":            "manual",
    },
    {
        "firm_name":         "Antler",
        "partner_name":      "Magnus Grimeland",
        "partner_title":     "CEO / Founder",
        "url":               "https://www.antler.co/apply",
        "website":           "https://www.antler.co",
        "fund_stage":        "pre-seed",
        "check_size_min":    100_000,
        "check_size_max":    200_000,
        "sectors":           '["B2B-SaaS", "AI", "devtools", "deep-tech", "hardware"]',
        "geography":         "Global",
        "investment_thesis": "Antler is a global day-zero VC and startup generator. "
                             "$100–200K for 8–12% equity. Active in 30+ cities. "
                             "Runs cohort programs for founders at inception stage.",
        "source":            "manual",
    },
    {
        "firm_name":         "Plug and Play Tech Center",
        "partner_name":      "Saeed Amidi",
        "partner_title":     "Founder / CEO",
        "url":               "https://www.plugandplaytechcenter.com/join/",
        "website":           "https://www.plugandplaytechcenter.com",
        "fund_stage":        "pre-seed",
        "check_size_min":    50_000,
        "check_size_max":    250_000,
        "sectors":           '["IoT", "hardware", "AI", "B2B-SaaS", "deep-tech", "industrial"]',
        "geography":         "Global",
        "investment_thesis": "Plug and Play accelerates startups and connects them to Fortune 500 partners. "
                             "Strong in IoT, hardware, and enterprise AI. Programs in Silicon Valley, Germany, France. "
                             "Portfolio: Dropbox, PayPal, Lending Club.",
        "source":            "manual",
    },

    # ── Canada Accelerators ───────────────────────────────────────────────────

    {
        "firm_name":         "FounderFuel",
        "partner_name":      "Real Ventures Team",
        "partner_title":     "Program Leads",
        "url":               "https://founderfuel.com/apply/",
        "website":           "https://founderfuel.com",
        "fund_stage":        "pre-seed",
        "check_size_min":    75_000,
        "check_size_max":    75_000,
        "sectors":           '["B2B-SaaS", "AI", "devtools", "deep-tech"]',
        "geography":         "Canada",
        "investment_thesis": "FounderFuel is Montreal's flagship accelerator backed by Real Ventures. "
                             "$75K for 6% equity. Strong Montreal tech network, Y Combinator-style program. "
                             "Very aligned with Crucible's Montreal roots.",
        "source":            "manual",
    },
    {
        "firm_name":         "Centech (ÉTS Montréal)",
        "partner_name":      "Sylvain Carle",
        "partner_title":     "Director",
        "url":               "https://centech.co/en/apply/",
        "website":           "https://centech.co",
        "fund_stage":        "pre-seed",
        "check_size_min":    None,
        "check_size_max":    None,
        "sectors":           '["hardware", "deep-tech", "engineering-tools", "AI", "IoT"]',
        "geography":         "Canada",
        "investment_thesis": "Centech is the incubator of École de technologie supérieure (ÉTS) in Montreal. "
                             "Focus on hardware-heavy deep-tech startups. Very aligned with Crucible's "
                             "hardware engineering platform thesis. Access to labs and hardware prototyping.",
        "source":            "manual",
    },
    {
        "firm_name":         "Next AI",
        "partner_name":      "Next Canada Team",
        "partner_title":     "Program Leads",
        "url":               "https://www.nextcanada.com/next-ai/",
        "website":           "https://www.nextcanada.com",
        "fund_stage":        "pre-seed",
        "check_size_min":    None,
        "check_size_max":    None,
        "sectors":           '["AI", "AI-native", "deep-tech", "B2B-SaaS"]',
        "geography":         "Canada",
        "investment_thesis": "Next AI is Canada's premier AI accelerator. "
                             "Strong MILA / Vector Institute network. "
                             "Non-dilutive funding + mentorship. Perfect for AI-native startups in Canada.",
        "source":            "manual",
    },
    {
        "firm_name":         "District 3 (Concordia)",
        "partner_name":      "Concordia University",
        "partner_title":     "Innovation Hub",
        "url":               "https://d3center.ca/programs/",
        "website":           "https://d3center.ca",
        "fund_stage":        "pre-seed",
        "check_size_min":    None,
        "check_size_max":    None,
        "sectors":           '["deep-tech", "hardware", "AI", "engineering-tools"]',
        "geography":         "Canada",
        "investment_thesis": "Concordia University's startup hub. Strong engineering and deep-tech programs. "
                             "Good for warm intros into Montreal tech ecosystem and academic partnerships.",
        "source":            "manual",
    },

    # ═══════════════════════════════════════════════════════════════
    # ANGEL-STAGE & PRE-SEED FUNDS
    # ═══════════════════════════════════════════════════════════════

    {
        "firm_name":         "Precursor Ventures",
        "partner_name":      "Charles Hudson",
        "partner_title":     "Managing Partner",
        "url":               "https://precursorvc.com/",
        "website":           "https://precursorvc.com",
        "fund_stage":        "pre-seed",
        "check_size_min":    100_000,
        "check_size_max":    500_000,
        "sectors":           '["B2B-SaaS", "devtools", "AI", "infrastructure", "deep-tech"]',
        "geography":         "North America",
        "investment_thesis": "Precursor writes the first check into pre-seed B2B and developer-tool startups. "
                             "$100K–$500K checks. Very founder-friendly, fast decisions. "
                             "Strong in B2B SaaS and developer infrastructure.",
        "source":            "manual",
    },
    {
        "firm_name":         "Hustle Fund",
        "partner_name":      "Elizabeth Yin",
        "partner_title":     "General Partner",
        "url":               "https://www.hustlefund.vc/",
        "website":           "https://www.hustlefund.vc",
        "fund_stage":        "pre-seed",
        "check_size_min":    25_000,
        "check_size_max":    75_000,
        "sectors":           '["B2B-SaaS", "devtools", "AI", "founder-friendly"]',
        "geography":         "Global",
        "investment_thesis": "Hustle Fund backs pre-seed founders fast — $25K–75K checks, 2-week decisions. "
                             "Strong community and follow-on network. Good entry point for a first institutional check.",
        "source":            "manual",
    },
    {
        "firm_name":         "K9 Ventures",
        "partner_name":      "Manu Kumar",
        "partner_title":     "Founder / GP",
        "url":               "https://k9ventures.com/",
        "website":           "https://k9ventures.com",
        "fund_stage":        "pre-seed",
        "check_size_min":    100_000,
        "check_size_max":    300_000,
        "sectors":           '["devtools", "B2B-SaaS", "AI", "infrastructure", "hardware"]',
        "geography":         "North America",
        "investment_thesis": "K9 Ventures is a pre-seed fund focused on technical founders building hard things. "
                             "Strong in dev tools, AI infrastructure, and deep-tech. "
                             "One of the first checks into Lyft, Twitch, and Lyft.",
        "source":            "manual",
    },
    {
        "firm_name":         "Compound",
        "partner_name":      "Eric Paley",
        "partner_title":     "Managing Partner",
        "url":               "https://compound.vc/",
        "website":           "https://compound.vc",
        "fund_stage":        "seed",
        "check_size_min":    250_000,
        "check_size_max":    1_000_000,
        "sectors":           '["devtools", "B2B-SaaS", "AI-native", "infrastructure"]',
        "geography":         "North America",
        "investment_thesis": "Compound backs founders building complex technical products. "
                             "Strong in developer tools and AI-native B2B. $250K–$1M checks. "
                             "Portfolio: Lob, Shipbob, Sisu Data.",
        "source":            "manual",
    },

    # ═══════════════════════════════════════════════════════════════
    # SEED VCs — DEVTOOLS / B2B
    # ═══════════════════════════════════════════════════════════════

    {
        "firm_name":         "Heavybit",
        "partner_name":      "James Lindenbaum",
        "partner_title":     "Managing Director",
        "url":               "https://www.heavybit.com/apply",
        "website":           "https://www.heavybit.com",
        "fund_stage":        "seed",
        "check_size_min":    500_000,
        "check_size_max":    2_000_000,
        "sectors":           '["devtools", "developer-infrastructure", "B2B-SaaS", "AI"]',
        "geography":         "North America",
        "investment_thesis": "Heavybit is the premier fund for developer-focused companies. "
                             "$500K–$2M seed checks. Portfolio: CircleCI, Cypress, Snyk, LaunchDarkly. "
                             "Strong thesis match for Crucible as an AI-native engineering platform.",
        "source":            "manual",
    },
    {
        "firm_name":         "Boldstart Ventures",
        "partner_name":      "Ed Sim",
        "partner_title":     "Founder / Managing Partner",
        "url":               "https://boldstart.vc/",
        "website":           "https://boldstart.vc",
        "fund_stage":        "seed",
        "check_size_min":    500_000,
        "check_size_max":    3_000_000,
        "sectors":           '["devtools", "enterprise", "B2B-SaaS", "AI-native", "infrastructure"]',
        "geography":         "North America",
        "investment_thesis": "Boldstart leads seed rounds for enterprise software and developer infrastructure. "
                             "$500K–$3M checks. Portfolio: Snyk, BigID, Kustomer, Cyera. "
                             "Very strong in developer-first enterprise tools.",
        "source":            "manual",
    },
    {
        "firm_name":         "Unusual Ventures",
        "partner_name":      "John Vrionis",
        "partner_title":     "Founder / GP",
        "url":               "https://www.unusual.vc/apply",
        "website":           "https://www.unusual.vc",
        "fund_stage":        "seed",
        "check_size_min":    500_000,
        "check_size_max":    3_000_000,
        "sectors":           '["devtools", "AI", "B2B-SaaS", "infrastructure"]',
        "geography":         "North America",
        "investment_thesis": "Unusual Ventures backs technical founders building mission-critical infrastructure. "
                             "Hands-on seed support ($500K–$3M). Portfolio: Harness, Orca Security, Lacework. "
                             "Strong in developer tools and AI-native enterprise.",
        "source":            "manual",
    },

    # ═══════════════════════════════════════════════════════════════
    # SEED VCs — AI-NATIVE / DEEP-TECH
    # ═══════════════════════════════════════════════════════════════

    {
        "firm_name":         "Radical Ventures",
        "partner_name":      "Jordan Jacobs",
        "partner_title":     "Co-founder / Managing Partner",
        "url":               "https://radical.ventures/",
        "website":           "https://radical.ventures",
        "fund_stage":        "seed",
        "check_size_min":    500_000,
        "check_size_max":    5_000_000,
        "sectors":           '["AI", "AI-native", "deep-tech", "B2B-SaaS"]',
        "geography":         "Canada",
        "investment_thesis": "Radical Ventures backs AI-first companies at seed and Series A. "
                             "Canada's leading AI fund, deeply connected to MILA and Vector Institute. "
                             "$500K–$5M checks. Very high thesis alignment for Crucible's AI-native platform.",
        "source":            "manual",
    },
    {
        "firm_name":         "Root Ventures",
        "partner_name":      "Avidan Ross",
        "partner_title":     "Founding Partner",
        "url":               "https://root.vc/",
        "website":           "https://root.vc",
        "fund_stage":        "seed",
        "check_size_min":    500_000,
        "check_size_max":    2_000_000,
        "sectors":           '["hardware", "deep-tech", "engineering-tools", "devtools", "AI"]',
        "geography":         "North America",
        "investment_thesis": "Root Ventures backs technical founders building at the intersection of "
                             "hardware and software. Thesis: tools for makers and engineers. "
                             "$500K–$2M seed. Portfolio: Lilt, Bright Machines, Dyndrite.",
        "source":            "manual",
    },
    {
        "firm_name":         "Real Ventures",
        "partner_name":      "Janet Bannister",
        "partner_title":     "Managing Partner",
        "url":               "https://realventures.com/",
        "website":           "https://realventures.com",
        "fund_stage":        "seed",
        "check_size_min":    250_000,
        "check_size_max":    2_000_000,
        "sectors":           '["AI", "B2B-SaaS", "deep-tech", "devtools"]',
        "geography":         "Canada",
        "investment_thesis": "Real Ventures is Montreal's flagship seed fund. "
                             "Backed FounderFuel, strong MILA and McGill connections. "
                             "$250K–$2M checks. Very strong fit for Crucible as a Montreal-based deep-tech startup.",
        "source":            "manual",
    },
    {
        "firm_name":         "Inovia Capital",
        "partner_name":      "Patrick Pichette",
        "partner_title":     "General Partner",
        "url":               "https://www.inovia.vc/",
        "website":           "https://www.inovia.vc",
        "fund_stage":        "seed",
        "check_size_min":    500_000,
        "check_size_max":    5_000_000,
        "sectors":           '["B2B-SaaS", "AI", "deep-tech", "devtools"]',
        "geography":         "Canada",
        "investment_thesis": "Inovia is Canada's leading growth-stage fund with a seed program. "
                             "Portfolio: Breather, Snapcommerce, Clearco. "
                             "Former Google CFO Patrick Pichette as GP — strong enterprise credibility.",
        "source":            "manual",
    },
]


def seed():
    create_db()
    added = 0
    skipped = 0
    with Session(engine) as session:
        for data in SEED_INVESTORS:
            _, created = upsert_investor(session, data)
            if created:
                added += 1
                print(f"  + {data['firm_name']} ({data.get('partner_name', '—')})")
            else:
                skipped += 1

    print(f"\nDone: {added} added, {skipped} already existed")


if __name__ == "__main__":
    print(f"Seeding {len(SEED_INVESTORS)} investors...\n")
    seed()
