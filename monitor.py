"""
HY Datacenter News Monitor
---------------------------
Runs on a schedule (hourly via Railway cron). For each tracked bond /
issuing entity, pulls:

  1. Corporate-level news  (parent company name)
  2. Local/site-level news (the specific city/county where the data
     center collateral sits) — this is where permitting, zoning,
     tax abatement, substation/power, and water-use stories tend to
     break first, well before they hit national coverage.

Both are pulled from Google News RSS (free, no API key), deduped against
a persisted state file, and emailed as a single digest via Gmail SMTP.
"""

import calendar
import hashlib
import json
import os
import re
import socket
import time
import urllib.parse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher

import feedparser
import requests

# Prevent a single slow/unresponsive host from hanging the entire run —
# feedparser doesn't set a network timeout by default.
socket.setdefaulttimeout(15)

# ---------------------------------------------------------------------------
# Bond / issuing-entity map.
#   name      = full issuing entity name (from the offering)
#   parent    = sponsor / parent company (used for corporate-news search)
#   locations = site location(s) tied to the collateral (used for
#               local/county news search). Leave empty list if the
#               collateral is too diffuse to search geographically
#               (e.g. CoreWeave's 41 sites).
# ---------------------------------------------------------------------------
BONDS = {
    "APLD": {
        "name": "Applied Digital - APLD ComputeCo LLC",
        "parent": "Applied Digital",
        "locations": ["Ellendale, North Dakota"],
        "coupon_maturity": "9.25% Sec. Notes due 12/15/30",
        "tenant": "CoreWeave (META guarantee)",
        "lease": "Modified Gross, 15yr",
    },
    "PFORGE": {
        "name": "Applied Digital - APLD ComputeCo 2 LLC",
        "parent": "Applied Digital",
        "locations": ["Harwood, North Dakota"],
        "coupon_maturity": "6.75% Sec. Notes due 03/15/31",
        "tenant": "Oracle",
        "lease": "Double Net, 15yr/25yr w/ options",
    },
    "ELNFOR": {
        "name": "Applied Digital - APLD ComputeCo 3 LLC",
        "parent": "Applied Digital",
        "locations": ["Ellendale, North Dakota"],
        "coupon_maturity": "7.00% Sec. Notes due 06/15/31",
        "tenant": "CoreWeave (META guarantee)",
        "lease": "Double Net, 15yr/30yr w/ options",
    },
    "CIFR": {
        "name": "Cipher Digital - Cipher Compute LLC",
        "parent": "Cipher Mining",
        "locations": ["Colorado City, Texas"],
        "coupon_maturity": "7.125% Sec. Notes due 11/15/30",
        "tenant": "Fluidstack (Google guarantee)",
        "lease": "Double Net, 10yr",
    },
    "BLKPRL": {
        "name": "Cipher Digital - Black Pearl ComputeCo LLC",
        "parent": "Cipher Mining",
        "locations": ["Wink, Texas"],
        "coupon_maturity": "6.125% Sec. Notes due 02/15/31",
        "tenant": "AWS/Amazon",
        "lease": "Triple Net, 15yr/30yr w/ options",
    },
    "STNGRY": {
        "name": "Cipher Digital - Stingray ComputCo LLC",
        "parent": "Cipher Mining",
        "locations": ["Andrews, Texas"],
        "coupon_maturity": "6.00% Sec. Notes due 06/15/31",
        "tenant": "AWS/Amazon",
        "lease": "Triple Net, 15yr/30yr w/ options; no backup generators at AWS's request",
    },
    "CORZ": {
        "name": "Core Scientific Inc (Core Scientific Finance LLC)",
        "parent": "Core Scientific",
        "locations": [
            "Denton, Texas",
            "Dalton, Georgia",
            "Muskogee, Oklahoma",
            "Marble, North Carolina",
            "Austin, Texas",
        ],
        "coupon_maturity": "7.75% Sec. Notes due 05/15/31",
        "tenant": "CoreWeave",
        "lease": "Modified Gross, 12yr w/ two 5yr options",
    },
    "CRWV": {
        "name": "CoreWeave Inc",
        "parent": "CoreWeave",
        "locations": [],  # 41 datacenters — too diffuse to search geographically
        "coupon_maturity": "9.00% Sen. Unsec. Notes due 02/01/31",
        "tenant": "MSFT, OpenAI, META, GOOGL",
        "lease": "N/A (corporate unsecured, not a single-site lease structure)",
    },
    "EDGCOM": {
        "name": "Edged Compute LLC",
        "parent": "Edged Compute",
        "locations": ["Atlanta, Georgia", "Chicago, Illinois"],
        "coupon_maturity": "7.50% Sec. Notes due 04/30/31",
        "tenant": "Alibaba (Atlanta site), CoreWeave (Chicago site)",
        "lease": "Atlanta: Modified Gross 15yr; Chicago: Triple Net 16yr",
    },
    "GALAXY": {
        "name": "Galaxy Helios Data Centers II LLC",
        "parent": "Galaxy Digital",
        "locations": ["Dickens County, Texas"],
        "coupon_maturity": "9.875% Sec. Notes due 08/01/31",
        "tenant": "CoreWeave",
        "lease": "Double Net, 15yr w/ two 5yr options",
    },
    "MERIDI": {
        "name": "Next Frontier/Fluidstack JV - Meridian Arc Holdco LLC",
        "parent": "Next Frontier / Fluidstack JV",
        "locations": ["New Lebanon, Sullivan County, Indiana"],
        "coupon_maturity": "6.25% Sec. Notes due 04/30/31",
        "tenant": "Fluidstack (Google guarantee)",
        "lease": "Triple Net, 15yr/30yr w/ options",
    },
    "ELKGVP": {
        "name": "Prime Data Centers, LLC - Elk Grove Village Property LLC",
        "parent": "Prime Data Centers",
        "locations": ["Elk Grove Village, Illinois"],
        "coupon_maturity": "7.50% Sec. Notes due 06/15/31",
        "tenant": "CoreWeave",
        "lease": "Triple Net, 15yr/29yr w/ options",
    },
    "SECMOS": {
        "name": "SB Energy - SE Cosmos, LLC",
        "parent": "SB Energy",
        "locations": ["Austin, Texas"],
        "coupon_maturity": "8.875% Sec. Notes due 05/01/31",
        "tenant": "SoftBank (OpenAI ultimately)",
        "lease": "Triple Net, 15yr/25yr w/ options",
    },
    "TRACTC": {
        "name": "Tract Capital/Fleet Data Centers - SV RNO Property Owner 1, LLC",
        "parent": "Tract / Fleet Data Centers",
        "locations": ["Storey County, Nevada"],
        "coupon_maturity": "5.875% Sec. Notes due 03/01/31",
        "tenant": "Nvidia",
        "lease": "Triple Net, 16yr/36yr w/ options",
    },
    "TRACTD": {
        "name": "Tract Capital/Fleet Data Centers - PR RNO Property Owner 1, LLC",
        "parent": "Tract / Fleet Data Centers",
        "locations": ["Storey County, Nevada"],
        "coupon_maturity": "6.50% Sec. Notes due 05/01/31",
        "tenant": "Nvidia",
        "lease": "Triple Net, 16yr/36yr w/ options",
    },
    "WULF": {
        "name": "TeraWulf - WULF Compute LLC",
        "parent": "TeraWulf",
        "locations": ["Barker, New York"],
        "coupon_maturity": "7.75% Sec. Notes due 10/15/30",
        "tenant": "La Lupa campus: Core42/G42 (Abu Dhabi guarantee); Akela campus: Fluidstack (Google guarantee)",
        "lease": "Modified Gross, 10yr (both campuses)",
    },
    "FLASHC": {
        "name": "TeraWulf/Fluidstack JV - Flash Compute LLC",
        "parent": "TeraWulf",
        "locations": ["Abernathy, Texas"],
        "coupon_maturity": "7.25% Sec. Notes due 12/31/30",
        "tenant": "Fluidstack (Google guarantee)",
        "lease": "Modified Gross, 15yr/25yr w/ options",
    },
    "YNDRDC": {
        "name": "Yondr Group - Yondr JK 1, LLC",
        "parent": "Yondr Group",
        "locations": ["Loudoun County, Virginia"],
        "coupon_maturity": "6.875% Sec. Notes due 06/30/31",
        "tenant": "Oracle",
        "lease": "Modified Gross, 15yr/25yr w/ options",
    },
    # No bond ticker known yet — "ZENARC" is a placeholder key I made up
    # so this fits the existing dict structure. Swap it for the real
    # ticker once it's assigned; nothing else needs to change.
    #
    # Tenant/parent-facing name updated 2026-09-08 from public sources
    # (the project's own site at okmulgeefluidstack.io, and the Okmulgee
    # city government's data-center documentation page) after a real
    # local-news miss traced back to stale SITE_KEYWORDS here — see the
    # note on that dict below. These are public-facing project sources,
    # not the bond offering memo, so treat as a starting point to verify
    # against the actual OM rather than as confirmed bond documentation.
    "ZENARC": {
        "name": "Zenith Arc LLC",
        "parent": "Zenith Arc",
        "locations": ["Okmulgee, Oklahoma"],
        "coupon_maturity": "unknown — no offering details yet",
        "tenant": "Fluidstack (developer); Jane Street reported as first/anchor tenant — unconfirmed against the OM",
        "lease": "unknown",
    },
    # Added 2026-10-02, ticker corrected 2026-10-02 (CLSPRK, per the user —
    # not the "CLSK" originally guessed from the tracking sheet; that's
    # CleanSpark's real public EQUITY ticker instead, kept separately
    # below in PUBLIC_TICKER_OVERRIDE). Tenant/lease detail researched
    # from public sources (news coverage of the notes offering), not the
    # OM — verify before trusting for anything beyond keyword-search
    # tuning. Coupon and maturity taken from the user-provided tracking
    # sheet.
    "CLSPRK": {
        "name": "Cleanspark - CSDC Finance I LLC",
        "parent": "CleanSpark",
        "locations": ["Sandersville, Georgia"],
        "coupon_maturity": "7.875% Sec. Notes due 10/01/31",
        "tenant": "Meta Platforms (via subsidiary Anviran LLC; Meta guarantees rent/opex)",
        "lease": "20yr, 3% annual rent escalators; specific net/gross classification unconfirmed — verify against the OM",
    },
    # Added 2026-10-02, ticker corrected 2026-10-02 (DDRIVE, per the user —
    # "DDC01" was a made-up placeholder since no ticker was given at the
    # time; this is now the real one). Location: the user's tracking sheet
    # listed "Chesterfield, VA (Loudon Cty, VA)", and public sources
    # (Chirisa's own project listing, RichmondBizSense coverage) matched
    # only Chesterfield County, VA (1600 Digital Drive, Meadowville
    # Technology Park, outside Richmond) with no Loudoun County connection
    # found anywhere. User confirmed 2026-10-02: Chesterfield is correct.
    "DDRIVE": {
        "name": "DDC 01 Propco LLC (Digital Drive)",
        "parent": "Chirisa Technology Parks",
        "locations": ["Chesterfield, Virginia"],
        "coupon_maturity": "TBD% Sec. Notes due 10/01/31",
        "tenant": "CoreWeave",
        "lease": "unconfirmed — verify against the OM",
    },
}

# Some parent labels above are my own descriptive shorthand, not names that
# actually appear in news articles (e.g. nobody writes "Tract / Fleet Data
# Centers" verbatim). For those, override the corporate search query with
# terms that actually match real coverage.
#
# "CoreWeave" added 2026-10-22 for a different reason — not a name
# mismatch, but volume. CoreWeave (the CRWV bond's own issuer, locations:
# [] — see BONDS; "41 datacenters, too diffuse to search geographically")
# is one of the most heavily-covered public names in the sector: a bare
# `"CoreWeave"` search (what this would otherwise default to, same as
# every other parent) returns a flood of equity-analyst notes, stock-move
# commentary, and general hyperscaler-deal coverage, almost none of it
# genuinely new information about THIS bond's own economics — unlike a
# private-issuer parent, there's no shortage of public coverage on
# CoreWeave to begin with, so this search doesn't need to be a broad
# recall net the way it does for, say, Chirisa Technology Parks. Narrowed
# to only fire on terms that plausibly tie to the UNSECURED NOTES'
# specific credit profile (ratings, debt/covenant/default/restructuring
# events, SEC filings, litigation against the entity, financing-vehicle/
# SPV-level disclosures) rather than the company in general. This is a
# precision/recall trade made deliberately for this one name — see the
# README's "CoreWeave noise" section for the reasoning and what it gives
# up.
CORPORATE_SEARCH_OVERRIDES = {
    "Tract / Fleet Data Centers": '("Tract Capital" OR (Tract AND (data center OR Nevada OR Storey)))',
    "Next Frontier / Fluidstack JV": '("Next Frontier Data Centers" OR Fluidstack)',
    "CoreWeave": (
        '"CoreWeave" ("credit rating" OR downgrade OR upgrade OR default OR '
        "covenant OR bankruptcy OR restructuring OR refinance OR refinancing OR "
        '"special purpose vehicle" OR SPV OR "financing vehicle" OR '
        '"unsecured notes" OR "9.00%" OR "10-Q" OR "10-K" OR "8-K" OR '
        "lawsuit OR sues OR sued OR litigation OR \"going concern\" OR "
        '"credit facility")'
    ),
}

# Mirrors RAW_LOCATION_SEARCH_EXCLUDE below, but for fetch_raw_ticker_news
# (the ungated bare-ticker-symbol backstop search) — same reasoning as the
# CORPORATE_SEARCH_OVERRIDES["CoreWeave"] comment just above: a name this
# heavily covered doesn't need an ungated recall backstop on top of an
# already-ungated bare-name search, it needs LESS volume, not a second
# unfiltered source of it. "CRWV" alone pulls in the same equity/analyst
# noise as the bare "CoreWeave" search did before the override above, just
# via the ticker symbol instead of the name.
RAW_TICKER_SEARCH_EXCLUDE = {
    "CoreWeave",
}

# Site-specific proper nouns (utility companies, project/campus nicknames,
# county names) researched per site — these are searched directly since a
# lot of trade-press and local coverage uses the utility or project name
# rather than the town name (e.g. TeraWulf's Barker, NY site is publicly
# known as "Lake Mariner", in the Town of Somerset).
SITE_KEYWORDS = {
    "Ellendale, North Dakota": ["Montana-Dakota Utilities", "MDU", "Dickey County", "Polaris Forge"],
    "Harwood, North Dakota": ["Cass County Electric Cooperative", "Polaris Forge 2", "Minnkota Power"],
    "Colorado City, Texas": ["Barber Lake", "Mitchell County"],
    "Wink, Texas": ["Black Pearl", "Winkler County", "Kermit Texas"],
    "Andrews, Texas": ["Stingray", "Andrews County", "Lyntegar Electric"],
    "Denton, Texas": ["Denton Municipal Electric"],
    "Dalton, Georgia": ["Dalton Utilities", "Whitfield County"],
    "Muskogee, Oklahoma": ["Port of Muskogee", "Muskogee City-County Port Authority", "OG&E"],
    "Marble, North Carolina": ["Cherokee County North Carolina", "Duke Energy", "Blue Ridge Mountain EMC"],
    "Austin, Texas": ["Austin Energy"],
    "Atlanta, Georgia": ["Georgia Power"],
    "Chicago, Illinois": ["ComEd", "Commonwealth Edison"],
    "Dickens County, Texas": [],
    "New Lebanon, Sullivan County, Indiana": ["Hoosier Energy", "Duke Energy Indiana", "Frontier Development Holdings"],
    "Elk Grove Village, Illinois": ["ComEd", "Commonwealth Edison", "Cook County"],
    "Storey County, Nevada": ["Tahoe Reno Industrial Center", "TRIC", "NV Energy"],
    "Barker, New York": ["Lake Mariner", "Somerset New York", "Niagara County", "National Grid"],
    "Abernathy, Texas": ["Hale County Texas", "Lubbock County"],
    "Loudoun County, Virginia": ["Dominion Energy", "Data Center Alley"],
    # 2026-09-08: the original four terms below were researched guesses
    # made before any public reporting confirmed the actual project — none
    # of them are the real developer, tenant, or utility name, and a real
    # article (Okmulgee Times, "Commissioners hear details behind denial
    # of data center floodplain permit," 2026-09-02) was missed entirely
    # as a result: it never mentions any of them, only "FluidStack" (the
    # confirmed developer per okmulgeefluidstack.io and the city's own
    # data-center documentation page) and "Jane Street" (reported anchor
    # tenant). Added as quoted two-word phrases scoped to this site
    # specifically, rather than bare "Fluidstack"/"Jane Street" alone —
    # Fluidstack develops several OTHER tracked sites (CIFR, MERIDI,
    # FLASHC) and Jane Street is a large, unrelated trading firm, so
    # either name alone would be a recall/noise trade in the wrong
    # direction. Left the original four in place rather than deleting
    # them outright, in case they're real but just not what this
    # particular article happened to use.
    "Okmulgee, Oklahoma": [
        "Redd Ridge Consulting", "Three Rivers Manufacturing", "Hodges Warehouse",
        "Okmulgee Area Development Corporation", "East Central Oklahoma Electric",
        "Fluidstack Okmulgee", "Jane Street Okmulgee",
    ],
    # Added 2026-10-02 (CLSPRK, DDRIVE). "Washington EMC" is the electric
    # membership corporation covering Washington County, GA — not
    # confirmed as the actual interconnection utility for CleanSpark's
    # 175MW site specifically (a project this size may interconnect
    # directly with Georgia Power/transmission instead), so treat as a
    # recall term rather than a confirmed fact. "Meadowville Technology
    # Park" and "Chirisa" are both confirmed from public site-development
    # coverage of the Chesterfield, VA project.
    "Sandersville, Georgia": ["Washington County Georgia", "Washington EMC"],
    "Chesterfield, Virginia": ["Meadowville Technology Park", "Chirisa"],
}

# ---------------------------------------------------------------------------
# Local TV news — YouTube layer (added 2026-09-09)
#
# Most of these sites are small towns/counties with no TV station of their
# own; coverage actually comes from whichever media market (DMA) the county
# sits in. Channel IDs below are each station's real YouTube "UC..." ID
# (required for the free RSS feed — the @handle alone doesn't work), looked
# up per-market and spot-checked against the live channel page before being
# added here. Two markets needed real research rather than an obvious
# guess: Dalton, GA and Marble, NC both sit in the Chattanooga, TN market
# (not Atlanta or Asheville); Storey County, NV (the Tahoe-Reno Industrial
# Center) is in the Reno, NV market, not a Bay Area or Vegas one.
#
# KNOWN GAP: New Lebanon, Sullivan County, IN is in the Terre Haute, IN
# market (WTHI/WTWO) — neither station had a YouTube channel I could
# confirm a real channel ID for (sparse/stale uploads, no verifiable
# current channel page). Left empty rather than guessing; revisit if
# either station's channel situation changes.
LOCAL_TV_CHANNELS = {
    "Ellendale, North Dakota": [
        {"name": "WDAY-TV (Fargo)", "channel_id": "UCxxm1t7i-FihNV3DhqIaKvg"},
        {"name": "KVLY / Valley News Live (Fargo)", "channel_id": "UCqDsOEMBTH8Ypk84vaKsKrA"},
    ],
    "Harwood, North Dakota": [
        {"name": "WDAY-TV (Fargo)", "channel_id": "UCxxm1t7i-FihNV3DhqIaKvg"},
        {"name": "KVLY / Valley News Live (Fargo)", "channel_id": "UCqDsOEMBTH8Ypk84vaKsKrA"},
    ],
    "Colorado City, Texas": [
        {"name": "KTXS News (Abilene)", "channel_id": "UCpKFMw-X4vC3bR400lrgwSQ"},
    ],
    "Wink, Texas": [
        {"name": "KWES / NewsWest 9 (Midland-Odessa)", "channel_id": "UC7sL-CtxlyCPeZ0Oj95kvDQ"},
    ],
    "Andrews, Texas": [
        {"name": "KWES / NewsWest 9 (Midland-Odessa)", "channel_id": "UC7sL-CtxlyCPeZ0Oj95kvDQ"},
    ],
    "Denton, Texas": [
        {"name": "WFAA (Dallas-Fort Worth)", "channel_id": "UCBu0KdNokE4MqdkacvH37_A"},
    ],
    "Dalton, Georgia": [
        {"name": "WRCB / Local 3 News (Chattanooga)", "channel_id": "UCZvWI9aiyzMp-osh-XbU7xA"},
    ],
    "Muskogee, Oklahoma": [
        {"name": "KJRH / 2 News Oklahoma (Tulsa)", "channel_id": "UChrpaYlmaVsVyEF0bTqmuHw"},
    ],
    "Marble, North Carolina": [
        {"name": "WRCB / Local 3 News (Chattanooga)", "channel_id": "UCZvWI9aiyzMp-osh-XbU7xA"},
    ],
    "Austin, Texas": [
        {"name": "KXAN (Austin)", "channel_id": "UCgBVz3EzHYKpPS0BITvLRsg"},
    ],
    "Atlanta, Georgia": [
        {"name": "WSB-TV (Atlanta)", "channel_id": "UCPsSnSR7ymSE8on3wafNbqg"},
        {"name": "11Alive / WXIA (Atlanta)", "channel_id": "UCzF4Ryn8TKn64md77gS5Q5Q"},
    ],
    "Chicago, Illinois": [
        {"name": "ABC7 Chicago / WLS", "channel_id": "UC_vFLohxs5PkAxlk7Y6jEtw"},
    ],
    "Dickens County, Texas": [
        {"name": "KCBD NewsChannel 11 (Lubbock)", "channel_id": "UC17gluxscT-K2IJG2oxz4uA"},
    ],
    # See KNOWN GAP note above — no confirmed channel for this market.
    "New Lebanon, Sullivan County, Indiana": [],
    "Elk Grove Village, Illinois": [
        {"name": "ABC7 Chicago / WLS", "channel_id": "UC_vFLohxs5PkAxlk7Y6jEtw"},
    ],
    "Storey County, Nevada": [
        {"name": "KOLO 8 News Now (Reno)", "channel_id": "UC7F_N64LZ5NgUP3Xf1u1qfA"},
    ],
    "Barker, New York": [
        {"name": "WGRZ (Buffalo)", "channel_id": "UCarpqAWmTDGkYyJj5syhAxA"},
    ],
    "Abernathy, Texas": [
        {"name": "KCBD NewsChannel 11 (Lubbock)", "channel_id": "UC17gluxscT-K2IJG2oxz4uA"},
    ],
    "Loudoun County, Virginia": [
        {"name": "WUSA9 (Washington, DC)", "channel_id": "UCcT6w3xUyVshyR2_2vrMp1w"},
    ],
    "Okmulgee, Oklahoma": [
        {"name": "KJRH / 2 News Oklahoma (Tulsa)", "channel_id": "UChrpaYlmaVsVyEF0bTqmuHw"},
    ],
    # KNOWN GAP (added 2026-10-02 with CLSPRK/DDRIVE) — no confirmed YouTube
    # channel_id for either market yet, same treatment as New Lebanon,
    # Indiana above: left empty rather than guessing a channel ID, which
    # would look authoritative but could easily point at the wrong
    # station or a channel that doesn't exist. Sandersville, GA likely
    # falls in the Macon or Augusta DMA; Chesterfield, VA is part of the
    # Richmond DMA (WTVR/WWBT/WRIC) — confirm the actual covering station
    # and its real channel_id before filling these in.
    "Sandersville, Georgia": [],
    "Chesterfield, Virginia": [],
}

# Additional curated feeds beyond Nevada Independent, mostly nonprofit
# statehouse/regional outlets (States Newsroom network + similar) that
# cover energy/utility and data-center-development stories closely.
# NOTE: these feed URLs are researched but not all individually verified —
# if one 404s, drop it or find the correct feed path for that outlet.
# Curated direct RSS feeds for outlets known to cover a specific site closely
# — a higher-reliability supplement to Google News search, since smaller
# regional/state outlets can be slow to surface or rank low in search results.
# match_terms: entries are kept only if title/summary contain at least one
# (case-insensitive substring match) — feeds are site-wide, not topic-filtered.
CURATED_FEEDS = {
    "Storey County, Nevada": [
        {
            "feed_url": "https://thenevadaindependent.com/feed/",
            "match_terms": [
                "data center", "datacenter", "tract", "storey county",
                "tric", "nv energy", "tahoe reno",
            ],
        },
    ],
}

CURATED_FEEDS.update({
    "Ellendale, North Dakota": [
        {"feed_url": "https://northdakotamonitor.com/feed/",
         "match_terms": ["data center", "applied digital", "ellendale", "mdu", "montana-dakota"]},
    ],
    "Harwood, North Dakota": [
        {"feed_url": "https://northdakotamonitor.com/feed/",
         "match_terms": ["data center", "applied digital", "harwood", "cass county electric", "polaris forge"]},
    ],
    "Dalton, Georgia": [
        {"feed_url": "https://georgiarecorder.com/feed/",
         "match_terms": ["data center", "dalton", "core scientific", "dalton utilities", "whitfield county"]},
    ],
    "Atlanta, Georgia": [
        {"feed_url": "https://georgiarecorder.com/feed/",
         "match_terms": ["data center", "georgia power", "edged compute"]},
    ],
    "Muskogee, Oklahoma": [
        {"feed_url": "https://oklahomavoice.com/feed/",
         "match_terms": ["data center", "muskogee", "core scientific", "port of muskogee"]},
    ],
    "Okmulgee, Oklahoma": [
        {"feed_url": "https://oklahomavoice.com/feed/",
         "match_terms": ["data center", "okmulgee", "zenith arc", "redd ridge"]},
    ],
    "Marble, North Carolina": [
        {"feed_url": "https://ncnewsline.com/feed/",
         "match_terms": ["data center", "marble", "cherokee county", "core scientific"]},
    ],
    "New Lebanon, Sullivan County, Indiana": [
        {"feed_url": "https://indianacapitalchronicle.com/feed/",
         "match_terms": ["data center", "sullivan county", "fluidstack", "next frontier"]},
    ],
    "Loudoun County, Virginia": [
        {"feed_url": "https://virginiamercury.com/feed/",
         "match_terms": ["data center", "loudoun", "yondr", "dominion energy"]},
    ],
    "Elk Grove Village, Illinois": [
        {"feed_url": "https://capitolnewsillinois.com/feed/",
         "match_terms": ["data center", "elk grove village", "prime data centers", "comed"]},
    ],
    "Chicago, Illinois": [
        {"feed_url": "https://capitolnewsillinois.com/feed/",
         "match_terms": ["data center", "chicago", "edged compute", "comed"]},
    ],
})

SEEN_FILE = os.environ.get("SEEN_FILE_PATH", "seen_articles.json")

# Local-news queries are narrowed with these keywords so a location like
# "Austin, Texas" doesn't pull in unrelated city news. Covers permitting/
# zoning, tax/fiscal, utility & power infrastructure, and litigation/
# regulatory disputes — the categories that tend to move HY credit views
# on site-specific project finance debt.
BASE_LOCAL_TERMS = [
    "data center", "datacenter", "rezoning", "zoning", "tax abatement",
    "substation", "power purchase", "moratorium", "county commissioners",
    "planning commission", "water use", "permit", "lawsuit", "sues",
    "sued", "litigation", "dispute", "utility", "electricity",
    "power plant", "grid", "interconnection", "public utilities commission",
    "regulator", "regulators",
    # Added 2026-09-08 after a real floodplain-development-permit denial
    # (Okmulgee County, ZENARC's site) was missed — "water use" already
    # covers consumption/discharge disputes but not FEMA-adjacent
    # floodplain permitting, a distinct and recurring category for
    # large-footprint industrial/datacenter siting generally, not just
    # this one county.
    "floodplain",
]

# Tenant/hyperscaler + grid interconnect (ISO/RTO) terms per location,
# pulled from the lease/tenant detail table. These co-occur with the
# location name in the query (unlike SITE_KEYWORDS below, which are
# distinctive enough to search standalone). Tenant names alone (e.g.
# "Oracle", "Google") are too generic to search without a location anchor.
TENANT_KEYWORDS = {
    "Ellendale, North Dakota": ["CoreWeave", "SPP interconnect"],
    "Harwood, North Dakota": ["Oracle", "SPP interconnect"],
    "Colorado City, Texas": ["Fluidstack", "ERCOT"],
    "Wink, Texas": ["AWS", "Amazon Web Services", "ERCOT"],
    "Andrews, Texas": ["AWS", "Amazon Web Services", "ERCOT"],
    "Denton, Texas": ["CoreWeave"],
    "Dalton, Georgia": ["CoreWeave"],
    "Muskogee, Oklahoma": ["CoreWeave"],
    "Marble, North Carolina": ["CoreWeave"],
    "Austin, Texas": ["CoreWeave", "SoftBank", "OpenAI", "ERCOT"],
    "Atlanta, Georgia": ["Alibaba"],
    "Chicago, Illinois": ["CoreWeave", "PJM"],
    "Dickens County, Texas": ["CoreWeave", "ERCOT"],
    "New Lebanon, Sullivan County, Indiana": ["Fluidstack", "Google", "MISO interconnect"],
    "Elk Grove Village, Illinois": ["CoreWeave", "PJM interconnect"],
    "Storey County, Nevada": ["Nvidia"],
    "Barker, New York": ["Core42", "G42", "Fluidstack", "NYISO"],
    "Abernathy, Texas": ["Fluidstack", "Google", "ERCOT"],
    "Loudoun County, Virginia": ["Oracle", "PJM Dominion"],
    "Okmulgee, Oklahoma": ["Fluidstack", "Public Service Company of Oklahoma", "SPP"],
    "Sandersville, Georgia": ["Meta", "Anviran"],
    "Chesterfield, Virginia": ["CoreWeave", "PJM Dominion"],
}


def _keyword_clause(terms):
    return "(" + " OR ".join(f'"{t}"' if " " in t else t for t in terms) + ")"

LOOKBACK_WINDOW = "1d"          # Google News RSS "when:" operator
MAX_SEEN_AGE_DAYS = 14
REQUEST_DELAY_SECONDS = 1.5

RESEND_API_KEY = "".join(os.environ["RESEND_API_KEY"].split())
EMAIL_FROM = "".join(os.environ["EMAIL_FROM"].split())
ANTHROPIC_API_KEY = "".join(os.environ["ANTHROPIC_API_KEY"].split())
# Switched from claude-haiku-4-5-20251001 to claude-haiku-5-5 on 2026-10-21
# (cost-reduction pass, user-approved — see the README's "API cost"
# section for the full numbers). Per Anthropic's own pricing page as of
# 2026-10-21: Haiku 5.5 is $0.10/$0.50 per M tokens (in/out) vs. Haiku
# 4.5's $1.00/$5.00 — a 10x lower base rate, offset by Haiku 5.5 using
# roughly 30% more tokens to express the same text, for a net ~7-8x
# reduction. It also has a 512-token minimum-cacheable-prompt-length floor
# vs. Haiku 4.5's 4,096 — comfortably clearing it with this script's
# ~3.7-4.3k token system prompt, where Haiku 4.5 was right on the edge and
# may not have been caching at all. See _call_claude for the
# thinking/effort settings this model needs that 4.5 didn't.
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5").strip()

# Optional — enables the cross-model disagreement report (see
# cross_model_disagreement_report below). If either is unset, that
# provider is simply skipped; the core pipeline is unaffected either way.
XAI_API_KEY = "".join(os.environ.get("XAI_API_KEY", "").split())
XAI_MODEL = os.environ.get("XAI_MODEL", "grok-4-1-fast").strip()
OPENAI_API_KEY = "".join(os.environ.get("OPENAI_API_KEY", "").split())
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-5-mini").strip()

# Disabled by default as of 2026-10-21 (cost-reduction pass, user
# decision): with both XAI_API_KEY and OPENAI_API_KEY configured, every
# single candidate batch was being sent to Claude AND Grok AND GPT —
# tripling LLM call volume for a QC feature, on top of being the
# feature most responsible for the monthly API bill once the Claude-side
# caching/model changes landed (see cross_model_disagreement_report and
# the README's "API cost" section). The XAI_API_KEY/OPENAI_API_KEY
# credentials and all the Grok/GPT call code are left fully in place —
# re-enabling the veto later is just flipping this one flag back to true
# in Railway's variables, no code change or redeploy needed.
CROSS_MODEL_CHECK_ENABLED = os.environ.get("CROSS_MODEL_CHECK_ENABLED", "false").strip().lower() in (
    "1", "true", "yes", "on",
)

# Optional — enables the YouTube keyword-search layer (see
# fetch_youtube_search). The per-channel RSS layer (fetch_youtube_channel_
# uploads) needs no key at all and always runs regardless of this. If unset,
# search.list is simply skipped — RSS-only is a fully functional mode, not
# a degraded one, just narrower (curated channels only, no open recall).
YOUTUBE_API_KEY = "".join(os.environ.get("YOUTUBE_API_KEY", "").split())
# Self-imposed ceiling, deliberately below YouTube's real 10,000 unit/day
# free quota (search.list costs 100 units/call — Google's published rate as
# of Sep 2026) to leave headroom rather than run right up to the edge of a
# shared project-wide quota. Exceeding the REAL quota just gets you a 403
# quotaExceeded response (no surprise billing — this API has no pay-per-
# overage tier), but that failure mode would silently affect every OTHER
# YouTube API use on the same project too, not just this script.
YOUTUBE_DAILY_QUOTA_BUDGET = int(os.environ.get("YOUTUBE_DAILY_QUOTA_BUDGET", "9000"))
YOUTUBE_SEARCH_LIST_COST = 100


def _check_ascii(name, value):
    try:
        value.encode("ascii")
    except UnicodeEncodeError:
        raise SystemExit(
            f"\n[config error] {name} contains a non-ASCII character (often caused by "
            f"curly/smart quotes sneaking in when an export command is pasted from Notes, "
            f"Word, etc. instead of typed directly). Re-export it using plain straight "
            f'quotes, e.g.:\n  export {name}="your_value_here"\n'
        )


_check_ascii("RESEND_API_KEY", RESEND_API_KEY)
_check_ascii("EMAIL_FROM", EMAIL_FROM)
_check_ascii("ANTHROPIC_API_KEY", ANTHROPIC_API_KEY)
if XAI_API_KEY:
    _check_ascii("XAI_API_KEY", XAI_API_KEY)
if OPENAI_API_KEY:
    _check_ascii("OPENAI_API_KEY", OPENAI_API_KEY)
if YOUTUBE_API_KEY:
    _check_ascii("YOUTUBE_API_KEY", YOUTUBE_API_KEY)

# Comma-separated list of recipients, e.g. "a@example.com,b@example.com"
ALERT_EMAIL_TO = [
    addr.strip()
    for addr in os.environ.get("ALERT_EMAIL_TO", EMAIL_FROM).split(",")
    if addr.strip()
]


# Recipients for the broader QC/review digest (on-topic items excluded from
# the strict alert, for tuning filter accuracy). Defaults to just the first
# ALERT_EMAIL_TO address rather than the full distribution — this is a
# tuning tool, not something colleagues need cluttering their inbox with.
# Set explicitly to override, e.g. to send it to nobody functionally by
# pointing it at an address you don't check, or to broaden it later.
REVIEW_EMAIL_TO = [
    addr.strip()
    for addr in os.environ.get("REVIEW_EMAIL_TO", ALERT_EMAIL_TO[0]).split(",")
    if addr.strip()
]

# Recipients for the cross-model disagreement report (see
# cross_model_disagreement_report). Defaults to REVIEW_EMAIL_TO. Only sent
# when at least one of XAI_API_KEY / OPENAI_API_KEY is configured AND at
# least one actual disagreement occurred — not sent every run.
CROSS_MODEL_REPORT_EMAIL_TO = [
    addr.strip()
    for addr in os.environ.get("CROSS_MODEL_REPORT_EMAIL_TO", ",".join(REVIEW_EMAIL_TO)).split(",")
    if addr.strip()
]


# ---------------------------------------------------------------------------
# Derived lookup tables: unique parents / locations -> tickers referencing them
# ---------------------------------------------------------------------------
def build_query_groups():
    parents = defaultdict(list)   # parent name -> [tickers]
    locations = defaultdict(list)  # location string -> [tickers]
    for ticker, info in BONDS.items():
        parents[info["parent"]].append(ticker)
        for loc in info["locations"]:
            locations[loc].append(ticker)
    return parents, locations


PARENT_GROUPS, LOCATION_GROUPS = build_query_groups()

# Real public equity tickers, for the subset of parents that actually trade
# publicly. NOTE: most of the "tickers" in BONDS are internal bond/SPV
# shorthand (STNGRY, PFORGE, GALAXY, etc.), not tradable stock symbols —
# searching those literally would find nothing. This map is only for
# genuinely public parents, used as an extra raw-recall search term.
# Galaxy Digital's real ticker is GLXY, not "GALAXY" (our internal bond
# code for that entry).
PUBLIC_TICKER_OVERRIDE = {
    "Applied Digital": "APLD",
    "Cipher Mining": "CIFR",
    "Core Scientific": "CORZ",
    "CoreWeave": "CRWV",
    "Galaxy Digital": "GLXY",
    "TeraWulf": "WULF",
    "CleanSpark": "CLSK",
}


# ---------------------------------------------------------------------------
# State handling
# ---------------------------------------------------------------------------
def load_seen():
    if os.path.exists(SEEN_FILE):
        try:
            with open(SEEN_FILE, "r") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def save_seen(seen):
    parent_dir = os.path.dirname(SEEN_FILE)
    if parent_dir and not os.path.isdir(parent_dir):
        try:
            os.makedirs(parent_dir, exist_ok=True)
        except OSError as e:
            print(f"[warn] could not create directory for SEEN_FILE_PATH ({parent_dir}): {e}")
    with open(SEEN_FILE, "w") as f:
        json.dump(seen, f)


def trim_seen(seen):
    cutoff = time.time() - MAX_SEEN_AGE_DAYS * 86400
    return {k: v for k, v in seen.items() if v.get("first_seen", 0) > cutoff}


# How far back to look when telling Claude what's already been alerted on
# for a given bond group, for semantic-duplicate detection (catching the
# same underlying story reworded by a different outlet — e.g. "SB Energy
# files for IPO" vs "American data center operator SB Energy is planning
# an IPO" — which fuzzy title-matching alone won't catch since the wording
# differs too much). NOTE: this is actually LONGER than MAX_SEEN_AGE_DAYS
# (14 days) despite an earlier version of this comment claiming the
# opposite — it was widened from an original 10 days (itself shorter than
# MAX_SEEN_AGE_DAYS at the time) because HY credit story arcs (an IPO
# process, a financing round) often play out over multiple weeks with each
# new mention reworded, and a too-short window let genuine re-reports slip
# through as "new." The comment was never updated when the number crossed
# over MAX_SEEN_AGE_DAYS; corrected 2026-10-02 during a dedup audit.
RECENTLY_ALERTED_LOOKBACK_DAYS = 21

# Caps the NUMBER of titles _recent_alerted_context/_ledger_recorded_
# context can return, independent of the time window above. Added
# 2026-10-22 (cost-reduction pass #3): both functions were bounded only by
# AGE, not count — for a genuinely newsy bond group, the ledger's 365-day
# window (LEDGER_CONTEXT_LOOKBACK_DAYS) in particular could accumulate
# dozens to hundreds of entries over the life of the project, and unlike
# the system prompt, this context block is NOT cacheable (it's part of
# the per-call user_prompt, which varies every call) — so it's full-
# base-rate input tokens, paid again on literally every single relevance
# check for that group, forever, growing without bound. Most recent N
# kept (sorted newest-first before truncating) rather than oldest, since
# a recent near-duplicate is far more likely to be what a new candidate
# is actually re-reporting than something from 300 days ago.
CONTEXT_TITLES_MAX = 25


def _recent_alerted_context(seen, tag, max_age_days=RECENTLY_ALERTED_LOOKBACK_DAYS):
    """Returns "TITLE — analysis" strings (not just bare titles) for
    everything alerted on this bond group recently. Passing the actual
    reported substance, not just the headline, catches cases where a new
    article's wording gives no obvious hint of overlap with a prior
    headline but reports the same underlying fact — matching purely on
    title text alone can miss this. Capped to the CONTEXT_TITLES_MAX most
    recent entries — see that constant's comment."""
    cutoff = time.time() - max_age_days * 86400
    candidates = [
        v for v in seen.values()
        if v.get("tag") == tag and v.get("strict_relevant") and v.get("title") and v.get("first_seen", 0) > cutoff
    ]
    candidates.sort(key=lambda v: v.get("first_seen", 0), reverse=True)
    out = []
    for v in candidates[:CONTEXT_TITLES_MAX]:
        analysis = v.get("analysis", "")
        out.append(f"{v['title']} — {analysis}" if analysis else v["title"])
    return out


# Separate, much longer lookback for the credit LEDGER (never-trimmed —
# see the module comment above it) rather than `seen` (pruned after
# MAX_SEEN_AGE_DAYS=14). Added 2026-10-02 after real-traffic evidence of
# old articles resurfacing with a fresh-looking feed timestamp (Google
# News occasionally re-crawls/re-dates a page well after its real
# publication date) long after the original coverage aged out of both
# `seen`'s 14-day dedup memory and the 21-day main-alert window above —
# with nothing short enough to catch it, it reads as brand-new. The
# ledger has no such horizon: anything on_topic+primary_incremental ever
# recorded for this bond group is still there. This context is weaker
# than "sent to the main alert" (it doesn't require strict_relevant, so
# it includes things that were on-topic but didn't clear the market-moving
# bar) and is labeled separately in the prompt rather than merged into the
# main-alert block, but gives Claude's existing stale/re-report judgment
# something to check a suspiciously-timed resurfacing against beyond 21
# days back. Capped at a year rather than left fully unbounded mostly to
# keep prompt size sane over the life of the project, not because older
# history stops being useful.
LEDGER_CONTEXT_LOOKBACK_DAYS = 365


def _ledger_recorded_context(ledger, context_type, group_label, max_age_days=LEDGER_CONTEXT_LOOKBACK_DAYS):
    """Returns "TITLE — analysis" strings for everything ever recorded in
    the ledger for this bond group (on_topic AND primary_incremental,
    regardless of whether it reached the main alert), within max_age_days.
    See LEDGER_CONTEXT_LOOKBACK_DAYS above for why this exists alongside
    _recent_alerted_context rather than replacing it. Capped to the
    CONTEXT_TITLES_MAX most recent entries — see that constant's comment;
    this is the function it was written for, since the ledger's 365-day
    window is the one most likely to accumulate an unbounded count over
    the life of the project."""
    bucket_key = "by_location" if context_type == "local" else "by_parent"
    events = ledger.get(bucket_key, {}).get(group_label, [])
    cutoff = time.time() - max_age_days * 86400
    candidates = []
    for e in events:
        recorded_at = e.get("recorded_at", "")
        try:
            ts = datetime.fromisoformat(recorded_at).timestamp() if recorded_at else 0
        except ValueError:
            ts = 0
        if ts <= cutoff or not e.get("title"):
            continue
        candidates.append((ts, e))
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    out = []
    for _, e in candidates[:CONTEXT_TITLES_MAX]:
        analysis = e.get("analysis", "")
        out.append(f"{e['title']} — {analysis}" if analysis else e["title"])
    return out


# ---------------------------------------------------------------------------
# Credit / site ledger — a durable, NEVER-trimmed record of confirmed news,
# separate from `seen` (which exists purely for dedup and is deliberately
# pruned after MAX_SEEN_AGE_DAYS, by design — it answers "have we already
# alerted on this?", a question that only needs a short memory). The ledger
# answers a different question: "what's actually happened at this site, or
# to this credit, for as long as this monitor has been running?" — one the
# dedup file structurally can't answer once an entry ages out.
#
# An event qualifies for the ledger if on_topic AND primary_incremental are
# both true — a confirmed, new, on-topic fact — regardless of whether
# market_moving also passed. market_moving is a MAIN-ALERT bar (deliberately
# conservative, especially for corporate news, which requires a stated
# mechanism tying it to bond economics); the ledger is meant to be audited
# periodically by a human, not to gate an inbox, so it's fine — better,
# even — to include real confirmed developments that weren't judged
# material enough to interrupt anyone's day but that build into a fuller
# site/credit history over time. Organized primarily by location (the
# local/site layer is the more decision-relevant one per this project's own
# thesis — see README), with corporate-context events filed by parent
# company instead, since a corporate story usually isn't about one site.
LEDGER_FILE = os.environ.get(
    "LEDGER_FILE_PATH",
    os.path.join(os.path.dirname(SEEN_FILE), "credit_ledger.json") if os.path.dirname(SEEN_FILE) else "credit_ledger.json",
)


def load_ledger():
    data = {}
    if os.path.exists(LEDGER_FILE):
        try:
            with open(LEDGER_FILE, "r") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            data = {}
    data.setdefault("by_location", {})  # location string -> [event, ...] (chronological)
    data.setdefault("by_parent", {})    # parent company name -> [event, ...] (chronological)
    return data


def save_ledger(ledger):
    parent_dir = os.path.dirname(LEDGER_FILE)
    if parent_dir and not os.path.isdir(parent_dir):
        try:
            os.makedirs(parent_dir, exist_ok=True)
        except OSError as e:
            print(f"[warn] could not create directory for LEDGER_FILE_PATH ({parent_dir}): {e}")
    with open(LEDGER_FILE, "w") as f:
        json.dump(ledger, f, indent=2)


def record_ledger_event(ledger, context_type, group_label, tickers, verdict, article_hash, medium="article"):
    """Appends a confirmed (on_topic AND primary_incremental) event to the
    ledger — see the module-level comment above for why that's the bar,
    not strict_relevant. Idempotent: keyed on the same article hash used
    for seen-dedup, so re-processing the same seen entry (shouldn't happen
    in normal operation, but cheap to guard against) never double-records.

    medium distinguishes what kind of source reported this — "article"
    (the original, still-default case) or "video" (local TV/YouTube) — so
    the ledger reads as one merged site/credit history regardless of
    source type, while still letting a human filter by medium later if
    that turns out to matter. Video and articles are otherwise treated
    identically from here on (same main-alert eligibility) — medium is
    purely a provenance tag now, not a routing signal."""
    if not (verdict.get("on_topic") and verdict.get("primary_incremental")):
        return
    entry = verdict["entry"]
    bucket_key = "by_location" if context_type == "local" else "by_parent"
    bucket = ledger[bucket_key].setdefault(group_label, [])
    if any(e.get("hash") == article_hash for e in bucket):
        return
    bucket.append({
        "hash": article_hash,
        "date": entry.get("published", ""),
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "title": entry.get("title", "Untitled"),
        "link": entry.get("link", ""),
        "source": _entry_source_name(entry),
        "tickers": tickers,
        "context_type": context_type,
        "medium": medium,
        "market_moving": bool(verdict.get("market_moving")),
        "reached_main_alert": bool(verdict.get("strict_relevant")),
        "analysis": verdict.get("analysis", ""),
    })



def article_key(entry):
    basis = entry.get("link") or entry.get("title", "")
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


# Hard cutoff: nothing older than this ever makes it into an alert, no
# matter the source. Google News's "when:1d" is a best-effort filter, not
# a guarantee (a Denton, TX article with an actual Aug 21 byline once
# surfaced in a Sept 3 run, 13 days later — within the old 14-day cutoff
# but obviously stale for an hourly-cadence feed), and curated/site-specific
# RSS feeds have no date filtering of their own at all — so this is the
# actual enforcement point. Kept short since this runs hourly; there's no
# reason a genuinely new story should be more than a couple days old by
# the time some layer surfaces it.
MAX_ARTICLE_AGE_DAYS = 3


def _is_recent_enough(entry, max_age_days=MAX_ARTICLE_AGE_DAYS):
    struct = entry.get("published_parsed") or entry.get("updated_parsed")
    if not struct:
        return True  # no date info available — don't drop, can't confirm either way
    published_ts = calendar.timegm(struct)
    age_days = (time.time() - published_ts) / 86400
    return age_days <= max_age_days


# Outlets that are structurally secondary/derivative — contributor-driven
# stock commentary, technical analysis, and content-mill sites rather than
# primary reporting. Blocked outright regardless of what an individual
# article says, since relying on the LLM to catch every instance of "this
# entire publication is opinion/analysis, not news" isn't reliable. Matched
# against the article's source name, NOT its link domain — Google News RSS
# wraps links through news.google.com, so the true publisher domain often
# isn't recoverable from the link itself; the source name (or the
# " - Source Name" suffix Google appends to titles) is the reliable signal.
BLOCKED_SOURCES = {
    "seeking alpha",
    "motley fool", "the motley fool",
    "zacks", "zacks investment research",
    "benzinga",
    "investorplace",
    "marketbeat",
    "simply wall st", "simplywall.st",
    "gurufocus",
    "insider monkey",
    "tipranks",
    "barchart",
    "24/7 wall st", "247wallst",
    # Added 2026-09-16 after repeated real-traffic evidence: "Yahoo Finance"
    # (the Google News source name for finance.yahoo.com) is less a
    # newsroom of its own than a syndication host — much of what runs
    # under it is the exact same Zacks/Motley Fool/Barchart/Insider Monkey
    # wire copy already blocked above by its original byline, just
    # re-attributed to Yahoo once it's rehosted there. Kept reaching the
    # main alert as a "new" item despite being a derivative rehash, same
    # failure mode this whole list exists to catch.
    "yahoo finance",
}


def _entry_source_name(entry):
    source = entry.get("source")
    if isinstance(source, dict) and source.get("title"):
        return source["title"].strip()
    title = entry.get("title", "")
    if " - " in title:
        return title.rsplit(" - ", 1)[-1].strip()
    return ""


def _is_blocked_source(entry):
    name = _entry_source_name(entry).lower()
    return any(blocked in name for blocked in BLOCKED_SOURCES)


# Deterministic headline-pattern pre-filter, independent of the LLM call.
# Added after real-traffic evidence (2026-09-07) that Claude (and, on other
# articles, Grok/GPT too) intermittently ignores its own system-prompt
# instructions for these exact patterns — e.g. an article literally titled
# "Opinion | AI titans' 'circular deals' are starting to look like 'daisy
# chains'" was scored primary_incremental=true and reached the main alert,
# despite the EXPLICIT LABELS rule below existing at the time. Rather than
# trust prompt-following alone for patterns that are mechanically detectable
# from the headline text, these are caught here before any API call is made.
#
# Deliberately NOT treated like BLOCKED_SOURCES (which drops silently): a
# headline regex is a blunter signal than a full outlet block, so matches
# still land in the broader review digest (broad_relevant=True) for a human
# sanity-check on whether the pattern is too aggressive, and never cost an
# LLM call either way.
_JUNK_HEADLINE_PATTERNS = [
    (re.compile(r'^\s*(opinion|op-ed)\b', re.IGNORECASE), "headline labeled Opinion/Op-Ed"),
    (re.compile(r'^\s*(analysis|commentary)\s*[:|]', re.IGNORECASE), "headline labeled Analysis/Commentary"),
    (re.compile(r'\btechnical\s+analysis\s+on\b', re.IGNORECASE), "stock technical-analysis listicle"),
    (re.compile(
        r'\b(maintains?|reiterates?|initiates?|downgrades?|upgrades?)\b(?:.{0,40}?)'
        r'\b(buy|sell|hold|overweight|underweight|neutral|outperform)\b(?:.{0,20}?)\brating\b',
        re.IGNORECASE,
    ), "sell-side rating action"),
    (re.compile(r'\bprice\s+target\s+(raised|cut|lowered|increased|hiked)\b', re.IGNORECASE),
     "sell-side price-target action"),
    # Added 2026-10-22 (cost-reduction pass #2, prompted by the CoreWeave
    # noise complaint): the existing price-target pattern above only
    # catches "price target raised/cut/..." word order. Real headlines
    # just as often put the verb first — "Analyst Raises CoreWeave Price
    # Target to $150" — which that pattern never matched.
    (re.compile(r'\b(raises?|cuts?|lowers?|hikes?|boosts?|trims?|sets?)\b.{0,30}?\bprice\s+target\b',
                re.IGNORECASE),
     "sell-side price-target action (verb-first word order)"),
    (re.compile(r'^\s*why\s+(did|is|are|could|would|should)\b.{0,80}?\b(stock|shares?)\b', re.IGNORECASE),
     '"why did/is ... stock" price-action framing'),
    (re.compile(r'\bbuy,?\s+hold\b', re.IGNORECASE), '"buy, hold, or sell/bail" valuation listicle'),
    # Added 2026-10-22: plain declarative stock-price-move headlines
    # ("CoreWeave stock jumps 5% after...", "Shares of CleanSpark surge
    # following...") — same underlying pattern the "why ... stock" rule
    # above already catches for the question-framed version, but a flat
    # statement never matched it. This is the single most common shape
    # of noise for the project's public-ticker parents (CRWV, CLSK, WULF,
    # CORZ, APLD, CIFR, GLXY — see PUBLIC_TICKER_OVERRIDE) generated by
    # their own fetch_corporate_news/fetch_raw_ticker_news searches, which
    # have no anchor-term requirement to filter on before this.
    (re.compile(
        r'\b(stock|shares?)\b(?:\s+\S+){0,4}?\s+'
        r'(jumps?|jumped|soars?|soared|surges?|surged|plunges?|plunged|falls?|fell|'
        r'drops?|dropped|sinks?|sank|sunk|rallies|rallied|rises?|rose|climbs?|climbed|'
        r'slides?|slid|slumps?|slumped|tumbles?|tumbled|gains?|gained)\b',
        re.IGNORECASE,
    ), "stock price-move headline"),
    (re.compile(r'\bstocks?\s+to\s+watch\b', re.IGNORECASE), '"stocks to watch" listicle'),
]


def _junk_headline_reason(title):
    """Returns a short human-readable reason string if the title matches a
    known non-primary headline pattern, else None."""
    for pattern, reason in _JUNK_HEADLINE_PATTERNS:
        if pattern.search(title or ""):
            return reason
    return None


# ---------------------------------------------------------------------------
# News fetching
# ---------------------------------------------------------------------------
def fetch_news(query):
    encoded = urllib.parse.quote(f"{query} when:{LOOKBACK_WINDOW}")
    url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
    feed = feedparser.parse(url)
    return feed.entries


def fetch_corporate_news(parent_name):
    query = CORPORATE_SEARCH_OVERRIDES.get(parent_name, f'"{parent_name}"')
    return fetch_news(query)


def fetch_site_specific_news(location):
    """Search researched proper nouns (utility names, project nicknames,
    county names). These co-occur with a data-center/energy anchor term
    (not the town name itself) rather than being searched fully standalone
    — several of these terms (utility companies, county names) are common
    enough on their own to pull in unrelated local news (e.g. "Whitfield
    County" alone matches routine high-school sports coverage)."""
    terms = SITE_KEYWORDS.get(location, [])
    if not terms:
        return []
    anchor = _keyword_clause(BASE_LOCAL_TERMS + ["compute", "hyperscale"])
    query = f"{_keyword_clause(terms)} {anchor}"
    return fetch_news(query)


# Terms that alone just mean "this article is about the general topic
# area" — curated feed matches require one of these PLUS at least one
# more specific identifying term, so a bare county/city name isn't
# sufficient on its own (avoids false positives like local sports
# coverage that happens to mention the county name).
#
# Changed 2026-10-22 from a hardcoded 4-word list (["data center",
# "datacenter", "compute", "hyperscale"]) to just reusing BASE_LOCAL_TERMS
# (+ compute/hyperscale) — a real miss made this an easy call: a Nevada
# Independent article on NV Energy's Greenlink West transmission line
# being paused after a Paiute tribal burial-site dispute near Yerington
# (https://thenevadaindependent.com/article/paiutes-protest-nv-energy-
# project-for-cutting-through-burial-sites-triggering-pause, 2026-10-20)
# never once says "data center" — it's framed purely as a grid/utility
# story — but it does say "grid," and it matched the curated feed's own
# "nv energy" specific-term just fine. The feed's has_anchor check (the
# narrow 4-word list) is what silently dropped it anyway, even though
# fetch_local_news/fetch_site_specific_news's own anchor (BASE_LOCAL_TERMS)
# already covers exactly this case ("grid", "interconnection", "utility").
# Having two separately-maintained anchor lists for what's conceptually
# the same gate — "is this about site-relevant infrastructure/permitting/
# utility matters" — was the bug: they'd silently drifted out of sync.
# This is now the single list both layers share, so a future addition to
# BASE_LOCAL_TERMS (e.g. the 2026-09-08 "floodplain" fix for a ZENARC
# floodplain-permit miss) automatically widens the curated-feed gate too,
# instead of needing a second, easily-forgotten edit here.
_CURATED_ANCHOR_TERMS = BASE_LOCAL_TERMS + ["compute", "hyperscale"]


def fetch_curated_entries(location):
    """Poll any curated direct RSS feeds registered for this location and
    return only entries matching an anchor term plus a specific identifier."""
    results = []
    for source in CURATED_FEEDS.get(location, []):
        try:
            feed = feedparser.parse(source["feed_url"])
        except Exception as e:
            print(f"[warn] curated feed fetch failed for {source['feed_url']}: {e}")
            continue
        specific_terms = [
            t.lower() for t in source["match_terms"] if t.lower() not in _CURATED_ANCHOR_TERMS
        ]
        for entry in feed.entries:
            haystack = (entry.get("title", "") + " " + entry.get("summary", "")).lower()
            has_anchor = any(a in haystack for a in _CURATED_ANCHOR_TERMS)
            has_specific = any(t in haystack for t in specific_terms) if specific_terms else True
            if has_anchor and has_specific:
                results.append(entry)
    return results


# Locations are stored as "City[, County], State" (BONDS's own internal
# bookkeeping convention) and every location-based query used to require
# that exact phrase verbatim. Real local/hyperlocal coverage routinely
# doesn't write it that way — a real article ("Commissioners hear details
# behind denial of data center floodplain permit," Okmulgee Times,
# 2026-09-02, about ZENARC's own site) said "Okmulgee County" throughout
# and never once wrote "Okmulgee, Oklahoma," so the query silently never
# matched it. Added 2026-09-08: also search the location with its
# trailing ", State" segment stripped, which is much closer to how a
# local outlet covering its own town actually refers to it.
#
# Deliberately NOT stripped down to just the first comma segment for
# locations with a "Town, County, State" shape (e.g. "New Lebanon,
# Sullivan County, Indiana") — collapsing to the bare town name risks
# landing on an unrelated same-named town elsewhere in the country.
# Stripping only the trailing state name keeps what's left specific.
#
# A location whose state-stripped form is itself a generic word or a
# common surname (rather than a distinctive place name) skips this
# widening — see LOCATION_KEEP_FULL_PHRASE below.
LOCATION_KEEP_FULL_PHRASE = {
    "Marble, North Carolina",  # "Marble" alone is a common noun (countertops, quarries, decor)
    "Andrews, Texas",          # "Andrews" alone is a common surname/place name nationwide
    # "Chesterfield" alone collides with Chesterfield, SC; Chesterfield,
    # MO; Chesterfield, England; the cigarette brand; and the sofa style —
    # added 2026-10-02 alongside the DDRIVE bond rather than waiting for a
    # real-traffic miss the way Marble/Andrews were caught.
    "Chesterfield, Virginia",
}


def _location_query_terms(location, widen=True):
    terms = [location]
    if widen and location not in LOCATION_KEEP_FULL_PHRASE and "," in location:
        stripped = location.rsplit(",", 1)[0].strip()
        if stripped and stripped != location:
            terms.append(stripped)
    return terms


def _location_query_clause(location, widen=True):
    return _keyword_clause(_location_query_terms(location, widen=widen))


def fetch_local_news(location):
    terms = BASE_LOCAL_TERMS + TENANT_KEYWORDS.get(location, [])
    query = f'{_location_query_clause(location)} {_keyword_clause(terms)}'
    return fetch_news(query)


def fetch_raw_ticker_news(parent_name):
    """Raw, ungated search on the actual public equity ticker (not our
    internal bond code) for parents that trade publicly. No anchor-term
    requirement — this exists specifically to catch real coverage gaps
    where an article doesn't happen to use any of our keyword-search
    vocabulary. Feeds the same downstream dedup + Claude assessment as
    every other layer, so a genuine miss here can still land in the main
    alert, not just the QC review digest.

    Skipped entirely for RAW_TICKER_SEARCH_EXCLUDE (added 2026-10-22,
    currently just CoreWeave) — see that set's comment. For those names,
    CORPORATE_SEARCH_OVERRIDES already carries a narrower, credit-specific
    query instead of the normal bare-name default, and adding a second,
    fully ungated layer on top via the ticker symbol would just reopen
    the same volume problem that override exists to close."""
    if parent_name in RAW_TICKER_SEARCH_EXCLUDE:
        return []
    ticker = PUBLIC_TICKER_OVERRIDE.get(parent_name)
    if not ticker:
        return []
    return fetch_news(f'"{ticker}"')


# Locations too large/generic for a bare-name search to be useful — these
# are real cities with enormous daily news volume unrelated to the site
# (Austin: Tesla/SXSW/state politics/every local human-interest story;
# Chicago: similarly enormous). A raw search here doesn't meaningfully
# improve recall (the gated fetch_local_news + fetch_site_specific_news
# layers already cover these) and risks generating a candidate batch large
# enough to overwhelm a single Claude call. This is exactly the flood
# fetch_local_news's anchor-term gating exists to prevent — skip the raw
# layer for these specifically rather than reopening that hole.
#
# Added "Atlanta, Georgia" (EDGCOM) on 2026-10-02 after a traffic audit:
# every other location's hourly "assessing local" batch ran 1-4 candidates;
# Atlanta alone ran 13-58 (one run had to split into multiple Claude calls
# just to fit under MAX_CANDIDATES_PER_CLAUDE_CALL), almost entirely Zoo
# Atlanta pandas, Falcons tailgate menus, metro crime blotter items, NWSL
# branding news, and individual real-estate listings — a 6-25x outlier
# versus every other tracked site, for exactly the reason this set exists:
# a bare "Atlanta" search can't tell a 6-million-person metro's daily news
# volume from site-specific signal. The gated fetch_local_news (anchor
# terms + EDGCOM's tenants Alibaba/CoreWeave) and fetch_site_specific_news
# still cover this location; only the ungated recall-backstop layer is
# skipped.
RAW_LOCATION_SEARCH_EXCLUDE = {
    "Austin, Texas",
    "Chicago, Illinois",
    "Atlanta, Georgia",
}


def fetch_raw_location_news(location):
    """Raw, ungated search on just the bare location name — no anchor-term
    or keyword requirement. Broader and noisier than fetch_local_news, by
    design: this is the recall backstop for the case where a genuinely
    relevant site-level article doesn't use any of our anchor vocabulary
    (zoning, utility, lawsuit, etc.). The extra noise this produces is
    handled downstream by the Claude on_topic/market_moving check, same
    as every other layer — except for RAW_LOCATION_SEARCH_EXCLUDE, where
    the location name alone is too generic/high-volume for this to be
    safe at any batch size."""
    if location in RAW_LOCATION_SEARCH_EXCLUDE:
        return []
    return fetch_news(_location_query_clause(location))


# ---------------------------------------------------------------------------
# YouTube — local TV channel RSS + keyword search (added 2026-09-09)
#
# Two independent layers, same split as the news side: a free, keyless,
# quota-free per-channel RSS poll (LOCAL_TV_CHANNELS — the primary layer,
# always on) and a paid-quota keyword search across all of YouTube
# (fetch_youtube_search — the recall backstop for channels we haven't
# curated, gated behind YOUTUBE_API_KEY and a self-imposed daily budget).
#
# Deliberately LOCAL-ONLY, not corporate: this project's own thesis is that
# site-level news is the more decision-relevant signal (see README), and
# the search layer's quota is scarce enough (10,000 free units/day,
# 100/call) that spending it on all 19 site locations already means it
# can't run every single hourly cycle — adding 12 more corporate queries
# would roughly double the quota burn for a category this repo already
# treats as the lower-priority, higher-bar one everywhere else.
#
# Both layers feed the exact same pipeline as articles: every video
# candidate goes through the identical Claude relevance scoring
# (assess_relevance) as a news article, and a strict_relevant video is
# just as eligible for the main alert as a strict_relevant article (see
# the local-video loop in main(), which reuses _log_split_and_record).
# Earlier versions routed video to a separate, lower-trust digest that
# never reached the main alert regardless of score; that digest was
# retired 2026-09-16 in favor of treating video as a first-class source
# on equal footing with wire/outlet news, same scoring bar and all.
def _normalize_youtube_entry(entry, source_name):
    """Feedparser's Atom+media-namespace parsing puts a video's description
    under `media_description`, not the `summary` field every other function
    in this pipeline (assess_relevance, email rendering) reads — copy it
    over so a video entry is a drop-in match for the same dict-like shape a
    Google News RSS entry already has. Also stamps a synthetic 'source'
    dict, since YouTube entries have no Google News style ' - Source Name'
    suffix for _entry_source_name to parse out of the title."""
    if not entry.get("summary"):
        entry["summary"] = entry.get("media_description", "") or ""
    entry["source"] = {"title": source_name}
    return entry


def fetch_youtube_channel_uploads(location):
    """Poll each local TV station's free, keyless YouTube RSS feed
    (LOCAL_TV_CHANNELS) for this site. A general-market news station
    uploads dozens of unrelated segments a day (weather, sports, crime), so
    — mirroring fetch_curated_entries' anchor+specific gating, not the
    looser BASE_LOCAL_TERMS-alone match fetch_local_news uses against a
    targeted Google search query — this requires BOTH a data-center anchor
    term AND a specific identifier (the site's own name/widened location
    phrase, or one of its SITE_KEYWORDS/TENANT_KEYWORDS) before a video is
    even considered a candidate. A bare BASE_LOCAL_TERMS word like
    "permit" or "electricity" alone is far too weak a filter against an
    entire market's daily upload firehose, unlike in a targeted search
    query where it's combined with the location at the query level."""
    channels = LOCAL_TV_CHANNELS.get(location, [])
    if not channels:
        return []
    anchor_terms = ["data center", "datacenter", "compute", "hyperscale"]
    specific_terms = [
        t.lower() for t in (
            _location_query_terms(location) + SITE_KEYWORDS.get(location, [])
            + TENANT_KEYWORDS.get(location, [])
        )
    ]
    results = []
    for ch in channels:
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={ch['channel_id']}"
        try:
            feed = feedparser.parse(url)
        except Exception as e:
            print(f"[warn] YouTube RSS fetch failed for {ch['name']} ({location}): {e}")
            continue
        for entry in feed.entries:
            _normalize_youtube_entry(entry, f"{ch['name']} (YouTube)")
            haystack = (entry.get("title", "") + " " + entry.get("summary", "")).lower()
            has_anchor = any(a in haystack for a in anchor_terms)
            has_specific = any(s in haystack for s in specific_terms)
            if has_anchor and has_specific:
                results.append(entry)
    return results


YOUTUBE_SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
YOUTUBE_QUOTA_STATE_FILE = os.environ.get(
    "YOUTUBE_QUOTA_STATE_FILE_PATH",
    os.path.join(os.path.dirname(SEEN_FILE), "youtube_quota.json") if os.path.dirname(SEEN_FILE) else "youtube_quota.json",
)


def _load_youtube_quota():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    data = {}
    if os.path.exists(YOUTUBE_QUOTA_STATE_FILE):
        try:
            with open(YOUTUBE_QUOTA_STATE_FILE, "r") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            data = {}
    if data.get("date") != today:
        data = {"date": today, "used": 0}
    return data


def _save_youtube_quota(data):
    parent_dir = os.path.dirname(YOUTUBE_QUOTA_STATE_FILE)
    if parent_dir and not os.path.isdir(parent_dir):
        try:
            os.makedirs(parent_dir, exist_ok=True)
        except OSError as e:
            print(f"[warn] could not create directory for YOUTUBE_QUOTA_STATE_FILE_PATH ({parent_dir}): {e}")
    with open(YOUTUBE_QUOTA_STATE_FILE, "w") as f:
        json.dump(data, f)


def fetch_youtube_search(query_text):
    """Keyword search across ALL of YouTube via the paid-quota search.list
    endpoint — the recall backstop for videos from channels we haven't
    curated (independent finance/tech YouTubers, a company's own channel,
    smaller outlets outside LOCAL_TV_CHANNELS). No-op if YOUTUBE_API_KEY
    isn't set.

    Costs YOUTUBE_SEARCH_LIST_COST (100) quota units per call against a
    10,000-unit/day free allowance — exceeding it just gets a 403
    quotaExceeded response (no billing kicks in), so a bug here fails
    safe, not expensive. Still self-limits against a persisted daily
    budget (YOUTUBE_DAILY_QUOTA_BUDGET, default 9000) rather than the real
    quota, since hitting the actual ceiling would also break any other
    unrelated use of the same API key/project that day."""
    if not YOUTUBE_API_KEY:
        return []
    quota = _load_youtube_quota()
    if quota["used"] + YOUTUBE_SEARCH_LIST_COST > YOUTUBE_DAILY_QUOTA_BUDGET:
        print(f'    [youtube search] skipped "{query_text}" — daily quota budget '
              f"({YOUTUBE_DAILY_QUOTA_BUDGET} units) would be exceeded "
              f"({quota['used']} used so far today)")
        return []
    published_after = (datetime.now(timezone.utc) - timedelta(days=MAX_ARTICLE_AGE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        resp = requests.get(
            YOUTUBE_SEARCH_URL,
            params={
                "part": "snippet",
                "q": query_text,
                "type": "video",
                "order": "date",
                "maxResults": 10,
                "publishedAfter": published_after,
                "key": YOUTUBE_API_KEY,
            },
            timeout=30,
        )
        quota["used"] += YOUTUBE_SEARCH_LIST_COST
        _save_youtube_quota(quota)
        resp.raise_for_status()
        items = resp.json().get("items", [])
    except Exception as e:
        print(f'[warn] YouTube search.list failed for "{query_text}": {e}')
        return []

    results = []
    for item in items:
        video_id = item.get("id", {}).get("videoId")
        if not video_id:
            continue
        snippet = item.get("snippet", {})
        published_at = snippet.get("publishedAt", "")
        try:
            published_struct = time.strptime(published_at, "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            published_struct = None
        entry = {
            "title": snippet.get("title", "Untitled"),
            "summary": snippet.get("description", ""),
            "link": f"https://www.youtube.com/watch?v={video_id}",
            "published": published_at,
            "published_parsed": published_struct,
        }
        _normalize_youtube_entry(entry, f"{snippet.get('channelTitle', 'YouTube')} (YouTube search)")
        results.append(entry)
    return results


# ---------------------------------------------------------------------------
# State PUC / PSC docket filings (added 2026-09-13)
#
# A real interconnection/service-agreement filing at a state utility
# regulator often uses a DIFFERENT entity name than the bond's own
# issuing-entity name in BONDS — e.g. TRACTC's actual Nevada PUC filer is
# "Reno Power NR 1 LLC", not "Tract Capital/Fleet Data Centers - SV RNO
# Property Owner 1, LLC" (its bond-issuer name in BONDS) or anything
# already in SITE_KEYWORDS. A real filing under this name was missed
# entirely around 2026-09-05 — none of the existing layers search a state
# PUC's own docket system at all, and this project-specific filer name
# doesn't surface in ordinary news coverage either.
#
# Most state docket-search systems are legacy ASP.NET WebForms apps that
# require simulating a postback (__doPostBack / __VIEWSTATE) to actually
# RUN a search — not reachable with a plain HTTP GET/POST. Three states are
# now confirmed real, plain-HTTP-reachable exceptions, each verified live
# (not guessed) via hands-on browser automation on 2026-09-13:
#
#   - Nevada PUCN (pucweb1.state.nv.us) — "nv_browse". Its default
#     docket-LIST page (no search needed) renders the full current "Active
#     Electric Dockets" table server-side on a plain GET — only its
#     per-row "View" detail action needs a postback, which this doesn't
#     use. So rather than simulate a search, this treats the whole
#     default-view page as one big recall net (in the same spirit as
#     fetch_raw_location_news) and text-matches tracked entity names
#     against it directly.
#   - North Dakota PSC (apps.psc.nd.gov) — "nd_search". Confirmed to be a
#     PLAIN HTML FORM POST — not an ASP.NET postback, no VIEWSTATE/CSRF
#     token needed — to https://apps.psc.nd.gov/cases/pscasesearch with
#     field names jurisdictionId, casePrefix, caseYear, caseSequence,
#     caseStatusCode, caseTypeCode, caseCategoryCode, entityName,
#     description, filedFromDate, filedToDate, closedFromDate,
#     closedToDate, search. Verified with a real, current result posting
#     entityName="Applied Digital" (the parent name already in BONDS — no
#     obscure subsidiary needed here, unlike Nevada): case "PU-26-155
#     Applied Digital Backup Generation," filed 2026.04.24. Case numbers
#     look like "PU-26-155"; dates are formatted YYYY.MM.DD.
#   - Georgia PSC (psc.ga.gov) — "ga_search". Confirmed real underlying
#     JSON API (no auth) at
#     https://psc.ga.gov/facts-advanced-search/document-filings-service/,
#     found by inspecting the live page's own network requests. GOTCHA
#     found by trial and error: every unused query param must be an EMPTY
#     STRING, not the literal text "false" — sending "false" silently
#     returns {"resultsCount": null, "resultsItems": null} for ANY query,
#     including ones that obviously have real matches, which looks
#     identical to "no results" if you don't catch it. Verified with a
#     real, current result querying description="data center" (company
#     empty): a 2026-08-12 NRDC/SACE/Sierra Club joint letter on data
#     center load growth, filed under docket 44280 — Georgia Power's
#     "Large Load" tariff/contract docket. Georgia Power itself files
#     thousands of unrelated dockets a year, so this queries by
#     description rather than by company to stay targeted, and (unlike
#     Nevada/North Dakota) isn't filtered further by per-site keywords
#     below: a state-level "Large Load" policy docket like 44280 matters
#     to every Georgia site tracked here whether or not it happens to
#     name a specific site or tenant, so over-filtering it by e.g.
#     "CoreWeave" or "Alibaba" would silently drop exactly the kind of
#     utility-wide filing this layer exists to catch.
#
# STILL NOT IMPLEMENTED for the remaining 6 tracked states — checked
# directly (not guessed) as of 2026-09-13, each still genuinely blocked:
#   - Texas (PUCT Interchange) — confirmed real GET-parameterized docket
#     lookups by known control number, plus a separate "Daily Filing
#     Search" page that MAY list new filings without already knowing a
#     control number — WebFetch attempts on it were blocked
#     (ROBOTS_DISALLOWED / a provenance gate), not yet retried via live
#     browser automation. Covers Colorado City, Wink, Andrews, Denton,
#     Austin, Abernathy. (ERCOT's own site — checked directly at the
#     user's suggestion, not guessed — turned out to be a landing-page
#     hub with no feed/API/queue data at either /news or
#     /services/rq/large-load-integration, so it's a dead end, not a
#     pending item.)
#   - Indiana (IURC) — confirmed real weekly-filings PDFs at predictable
#     URLs (e.g. in.gov/iurc/files/Weekly-Filings-List-6.1.26-6.5.26.pdf),
#     real row format "Date | Case Number | Entity Name | Filing
#     Description" — but IURC dockets are filed under the utility (Duke
#     Energy Indiana / Hoosier Energy), not the data center project
#     itself, and no confirmed project/tenant entity name has turned up
#     in one yet to search for. Covers New Lebanon/Sullivan County.
#   - Oklahoma (OCC) and New York (DPS/DMM) — confirmed to need a
#     postback or an already-known case number for discovery search
#     (Oracle APEX session-based app for OK; classic ASP.NET
#     __doPostBack for NY) — would need a headless browser, not a plain
#     scraper like this one. Covers Muskogee/Okmulgee (OK) and Barker
#     (NY).
#   - North Carolina Utilities Commission and Virginia SCC — WebFetch
#     attempts were blocked (ROBOTS_DISALLOWED / a provenance gate) on
#     every URL tried so far; not yet retried via live browser
#     automation. Covers Marble (NC) and Loudoun County (VA).
PUC_ENTITY_NAMES = {
    "Storey County, Nevada": ["Reno Power NR 1 LLC"],
    # TRACTD (the sibling Storey County bond, same site) almost certainly
    # files under its own distinct entity name too — plausibly a "Reno
    # Power NR <n> LLC" sibling to TRACTC's — but I couldn't confirm the
    # actual name well enough to add it here without guessing. Worth
    # checking the TRACTD OM's interconnection agreement, or the NV PUC
    # active-dockets list directly for other "Reno Power" filers.
    "Ellendale, North Dakota": ["Applied Digital"],
    "Harwood, North Dakota": ["Applied Digital"],
    # Georgia's ga_search doesn't key off an entity name (see comment
    # above) — no entry needed here for Dalton/Atlanta.
}

PUC_DOCKET_SOURCES = {
    "Storey County, Nevada": {
        "name": "Nevada PUC (PUCN) — active electric dockets",
        "method": "nv_browse",
        "url": "https://pucweb1.state.nv.us/puc2/DktInfo.aspx?Util=Electric&AspxAutoDetectCookieSupport=1",
    },
    "Ellendale, North Dakota": {
        "name": "North Dakota PSC — case search",
        "method": "nd_search",
        "url": "https://apps.psc.nd.gov/cases/pscasesearch",
    },
    "Harwood, North Dakota": {
        "name": "North Dakota PSC — case search",
        "method": "nd_search",
        "url": "https://apps.psc.nd.gov/cases/pscasesearch",
    },
    "Dalton, Georgia": {
        "name": "Georgia PSC — FACTS document filings",
        "method": "ga_search",
        "url": "https://psc.ga.gov/facts-advanced-search/document-filings-service/",
    },
    "Atlanta, Georgia": {
        "name": "Georgia PSC — FACTS document filings",
        "method": "ga_search",
        "url": "https://psc.ga.gov/facts-advanced-search/document-filings-service/",
    },
    # Added 2026-10-02 for CLSPRK. Same state-wide "description contains
    # 'data center'" query as Dalton/Atlanta above (ga_search isn't
    # location-specific — see its docstring), just registered under a
    # third GA location so fetch_puc_dockets actually runs it for
    # Sandersville too.
    "Sandersville, Georgia": {
        "name": "Georgia PSC — FACTS document filings",
        "method": "ga_search",
        "url": "https://psc.ga.gov/facts-advanced-search/document-filings-service/",
    },
    # NOT YET IMPLEMENTED for the other 6 tracked states — see the module
    # comment above for exactly what's confirmed vs. still blocked for
    # each (Texas, Indiana, Oklahoma, New York, North Carolina, Virginia).
}


def _puc_docket_nv_browse(location, source, entity_names):
    """Nevada: treats the whole plain-GET default docket-list page as one
    big recall net and text-matches tracked entity names against it
    directly — see the module comment above for why this state doesn't
    need to simulate a search."""
    try:
        resp = requests.get(source["url"], timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        html = resp.text
    except Exception as e:
        print(f"[warn] PUC docket fetch failed for {location} ({source['name']}): {e}")
        return []

    # Coarse row-boundary preservation: turn common row/cell/line-break
    # HTML boundaries into whitespace BEFORE stripping the remaining tags,
    # so a table row's cells (docket #, date, description) mostly stay
    # together on one flattened line instead of all running into a single
    # undifferentiated blob of page text.
    text = re.sub(r'(?i)</tr>|<br\s*/?>', '\n', html)
    text = re.sub(r'(?i)</td>|</th>', '\t', text)
    text = re.sub(r'<[^>]+>', '', text)
    text = text.replace('&nbsp;', ' ').replace('&amp;', '&')
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    results = []
    for line in lines:
        matched = [name for name in entity_names if name.lower() in line.lower()]
        if not matched:
            continue
        row_hash = hashlib.sha1(line.encode("utf-8")).hexdigest()[:12]
        # Best-effort date extraction (M/D/YYYY) — if this doesn't find a
        # date, published_parsed is left unset, which _is_recent_enough
        # already treats as "no date info available — don't drop, can't
        # confirm either way" rather than wrongly filtering it out.
        date_match = re.search(r'\b(\d{1,2}/\d{1,2}/\d{4})\b', line)
        published_struct, published_str = None, ""
        if date_match:
            try:
                published_struct = time.strptime(date_match.group(1), "%m/%d/%Y")
                published_str = date_match.group(1)
            except ValueError:
                pass
        results.append({
            "title": f"{source['name']}: docket mentioning {matched[0]}",
            "summary": line[:500],
            "link": f"{source['url']}#row-{row_hash}",
            "published": published_str,
            "published_parsed": published_struct,
            "source": {"title": source["name"]},
        })
    return results


_ND_CASE_NUMBER_RE = re.compile(r'\b([A-Z]{2}-\d{2}-\d{3,6})\b')


def _puc_docket_nd_search(location, source, entity_names):
    """North Dakota: POSTs the confirmed plain HTML search form once per
    tracked entity name, then splits the flattened response text on
    case-number boundaries (e.g. "PU-26-155") to isolate each case's own
    chunk of text — the real results table's raw HTML structure wasn't
    directly captured during verification, so this is a best-effort
    recall net in the same spirit as the Nevada branch, rather than a
    precise per-cell parse."""
    results = []
    for term in entity_names:
        try:
            resp = requests.post(
                source["url"],
                data={
                    "jurisdictionId": "",
                    "casePrefix": "",
                    "caseYear": "",
                    "caseSequence": "",
                    "caseStatusCode": "",
                    "caseTypeCode": "",
                    "caseCategoryCode": "",
                    "entityName": term,
                    "description": "",
                    "filedFromDate": "",
                    "filedToDate": "",
                    "closedFromDate": "",
                    "closedToDate": "",
                    "search": "Search",
                },
                timeout=30,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            resp.raise_for_status()
            html = resp.text
        except Exception as e:
            print(f"[warn] PUC docket fetch failed for {location} ({source['name']}, term={term!r}): {e}")
            continue

        text = re.sub(r'(?i)</tr>|<br\s*/?>', '\n', html)
        text = re.sub(r'(?i)</td>|</th>', '\t', text)
        text = re.sub(r'<[^>]+>', ' ', text)
        text = text.replace('&nbsp;', ' ').replace('&amp;', '&')
        text = re.sub(r'[ \t]+', ' ', text)

        matches = list(_ND_CASE_NUMBER_RE.finditer(text))
        for i, m in enumerate(matches):
            case_no = m.group(1)
            start = m.start()
            end = matches[i + 1].start() if i + 1 < len(matches) else min(len(text), start + 500)
            chunk = text[start:end].strip()
            if term.lower() not in chunk.lower():
                continue
            row_hash = hashlib.sha1(chunk.encode("utf-8")).hexdigest()[:12]
            date_match = re.search(r'\b(\d{4}\.\d{2}\.\d{2})\b', chunk)
            published_struct, published_str = None, ""
            if date_match:
                try:
                    published_struct = time.strptime(date_match.group(1), "%Y.%m.%d")
                    published_str = date_match.group(1)
                except ValueError:
                    pass
            results.append({
                "title": f"{source['name']}: case {case_no} mentioning {term}",
                "summary": chunk[:500],
                "link": f"{source['url']}#case-{case_no}-{row_hash}",
                "published": published_str,
                "published_parsed": published_struct,
                "source": {"title": source["name"]},
            })
    return results


def _puc_docket_ga_search(location, source):
    """Georgia: queries the confirmed real JSON filings API for dockets
    whose description mentions "data center" — see the module comment
    above for the empty-string-not-"false" gotcha and for why this
    doesn't additionally filter by per-site keywords (a state-level
    "Large Load" policy docket matters to every Georgia site regardless
    of whether it happens to name one by name)."""
    try:
        resp = requests.get(
            source["url"],
            params={
                "docketId": "",
                "documentId": "",
                "statusId": "",
                "industryId": "",
                "description": "data center",
                "company": "",
                "filedDateFrom": "",
                "filedDateTo": "",
                "receivedDateFrom": "",
                "receivedDateTo": "",
                "pageSize": 50,
                "pageNumber": 1,
            },
            timeout=30,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        print(f"[warn] PUC docket fetch failed for {location} ({source['name']}): {e}")
        return []

    results = []
    for item in (data.get("resultsItems") or []):
        docket_id = item.get("docketId")
        description = (item.get("description") or "").strip()
        company = (item.get("companyName") or "").strip()
        filed = item.get("filedDate") or ""
        published_struct, published_str = None, ""
        if filed:
            try:
                published_struct = time.strptime(filed[:10], "%Y-%m-%d")
                published_str = filed[:10]
            except ValueError:
                pass
        row_hash = hashlib.sha1(f"{docket_id}:{item.get('documentId')}".encode("utf-8")).hexdigest()[:12]
        results.append({
            "title": f"{source['name']}: docket {docket_id} — {description[:120]}",
            "summary": f"{description} (filed by {company})"[:500] if company else description[:500],
            "link": f"https://psc.ga.gov/facts-advanced-search/?docketId={docket_id}#{row_hash}",
            "published": published_str,
            "published_parsed": published_struct,
            "source": {"title": source["name"]},
        })
    return results


def fetch_puc_dockets(location):
    """Dispatches to a per-state docket-filing scraper based on
    PUC_DOCKET_SOURCES[location]["method"] — "nv_browse" (Nevada),
    "nd_search" (North Dakota), or "ga_search" (Georgia); see the module
    comment above for exactly what each does and how it was verified.
    No-op (returns []) for any location without a registered source, or
    (for the two entity-name-based methods) without at least one tracked
    entity name to search for.

    Returns entries shaped like every other fetch_* function (title,
    summary, link, published, published_parsed, source) so they flow
    through the exact same dedup/relevance/ledger pipeline as a news
    article — a real regulatory filing is, if anything, a MORE primary
    and credible source than ordinary press coverage, so this is wired
    into the same main-alert-eligible local pipeline as fetch_local_news
    etc."""
    source = PUC_DOCKET_SOURCES.get(location)
    if not source:
        return []
    method = source.get("method")
    entity_names = PUC_ENTITY_NAMES.get(location, [])

    if method == "nv_browse":
        if not entity_names:
            return []
        return _puc_docket_nv_browse(location, source, entity_names)
    elif method == "nd_search":
        if not entity_names:
            return []
        return _puc_docket_nd_search(location, source, entity_names)
    elif method == "ga_search":
        return _puc_docket_ga_search(location, source)
    else:
        print(f"[warn] PUC docket source for {location} has unknown method {method!r}")
        return []


def _rotate(seq, offset):
    """Rotates a list by offset so a budget-limited loop doesn't always
    starve the same tail-end items when it runs out partway through — used
    to spread YouTube search quota roughly evenly across locations over a
    day of hourly runs rather than always favoring whichever location
    happens to iterate first."""
    if not seq:
        return seq
    offset %= len(seq)
    return seq[offset:] + seq[:offset]


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------
def _render_items_html(items):
    lis = []
    for item, analysis in items:
        title = item.get("title", "Untitled")
        link = item.get("link", "")
        published = item.get("published", "")
        source = item.get("source", {}).get("title", "") if hasattr(item, "get") else ""
        analysis_html = f'<br><em>Impact: {analysis}</em>' if analysis else ""
        lis.append(
            f'<li><a href="{link}">{title}</a><br><small>{source} — {published}</small>'
            f'{analysis_html}</li>'
        )
    return "<ul>" + "".join(lis) + "</ul>"


def _render_items_text(items):
    lines = []
    for item, analysis in items:
        lines.append(f"  - {item.get('title', 'Untitled')} ({item.get('link', '')})")
        if analysis:
            lines.append(f"    Impact: {analysis}")
    return "\n".join(lines)


def build_email(new_corporate, new_local, subject_prefix="HY Datacenter News Alert",
                 intro="New, market-relevant news for tracked HY datacenter bonds"):
    total = sum(len(v) for v in new_corporate.values()) + sum(len(v) for v in new_local.values())
    subject = f"{subject_prefix} — {total} new item{'s' if total != 1 else ''}"

    html_parts = [f"<p>{intro} (last {LOOKBACK_WINDOW}):</p>"]
    text_parts = [f"{intro}:"]

    if new_corporate:
        html_parts.append("<h2>Corporate News</h2>")
        text_parts.append("\n=== CORPORATE NEWS ===")
        for parent, items in new_corporate.items():
            tickers = ", ".join(PARENT_GROUPS[parent])
            html_parts.append(f"<h3>{parent} ({tickers})</h3>")
            html_parts.append(_render_items_html(items))
            text_parts.append(f"\n{parent} ({tickers})")
            text_parts.append(_render_items_text(items))

    if new_local:
        html_parts.append("<h2>Local / Site News</h2>")
        text_parts.append("\n=== LOCAL / SITE NEWS ===")
        for location, items in new_local.items():
            tickers = ", ".join(LOCATION_GROUPS[location])
            html_parts.append(f"<h3>{location} ({tickers})</h3>")
            html_parts.append(_render_items_html(items))
            text_parts.append(f"\n{location} ({tickers})")
            text_parts.append(_render_items_text(items))

    html = f"<html><body>{''.join(html_parts)}</body></html>"
    text = "\n".join(text_parts)

    return {"subject": subject, "html": html, "text": text}


def build_disagreement_email(records):
    """Builds the cross-model disagreement report — a flat list of
    articles where Grok and/or GPT's strict_relevant call differed from
    Claude's, each showing every model's verdict and reasoning side by
    side, plus whether the item was actually vetoed out of the main
    alert (both other models disagreeing with a Claude "relevant" call
    downgrades it to the review digest — see cross_model_disagreement_report).
    Never sent unless there's at least one actual disagreement."""
    subject = f"HY Datacenter News — Cross-Model Disagreement Report — {len(records)} item{'s' if len(records) != 1 else ''}"

    html_parts = [
        "<p>Articles where Grok and/or GPT's relevance call differed from Claude's. "
        "When BOTH other models disagree with a Claude \"relevant\" call, that item is "
        "automatically downgraded out of the main alert into the review digest instead "
        "(marked VETOED below) — a single dissenting model never overrides Claude on its own.</p>"
    ]
    text_parts = ["Articles where another model's relevance call differed from Claude's:"]

    for r in records:
        title = r["entry"].get("title", "Untitled")
        link = r["entry"].get("link", "")
        group = r["group_label"]
        claude_v = r["claude"]
        vetoed = r.get("vetoed", False)
        veto_tag = " [VETOED — downgraded to review digest]" if vetoed else ""

        html_parts.append(f'<h3><a href="{link}">{title}</a>{veto_tag}</h3>')
        html_parts.append(f"<p><em>{group}</em></p><ul>")
        html_parts.append(
            f"<li><b>Claude</b> — relevant: {claude_v['strict_relevant']} — {claude_v['analysis']}</li>"
        )
        text_parts.append(f"\n{title}{veto_tag} ({group})\n  {link}")
        text_parts.append(f"  Claude — relevant: {claude_v['strict_relevant']} — {claude_v['analysis']}")

        for model_name, v in r["others"].items():
            html_parts.append(
                f"<li><b>{model_name}</b> — relevant: {v['strict_relevant']} — {v['analysis']}</li>"
            )
            text_parts.append(f"  {model_name} — relevant: {v['strict_relevant']} — {v['analysis']}")
        html_parts.append("</ul>")

    html = f"<html><body>{''.join(html_parts)}</body></html>"
    text = "\n".join(text_parts)

    return {"subject": subject, "html": html, "text": text}


def send_email(msg, recipients=None):
    resp = requests.post(
        "https://api.resend.com/emails",
        headers={
            "Authorization": f"Bearer {RESEND_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "from": EMAIL_FROM,
            "to": recipients if recipients is not None else ALERT_EMAIL_TO,
            "subject": msg["subject"],
            "html": msg["html"],
            "text": msg["text"],
        },
        timeout=30,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Resend API error {resp.status_code}: {resp.text}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
TITLE_SIMILARITY_THRESHOLD = 0.85  # 0-1; higher = stricter match required


def _normalize_title(title):
    t = title.strip()
    # Google News (and some outlets) append " - Source Name" to titles;
    # strip that so the same story from two sources compares cleanly.
    if " - " in t:
        t = t.rsplit(" - ", 1)[0]
    t = re.sub(r"\W+", " ", t.lower()).strip()
    return t


def _is_similar_to_any(norm_title, seen_titles, threshold=TITLE_SIMILARITY_THRESHOLD):
    if not norm_title:
        return False
    for existing in seen_titles:
        if SequenceMatcher(None, norm_title, existing).ratio() >= threshold:
            return True
    return False


def _dedupe_fresh(entries, seen, seen_titles, tag):
    fresh = []
    for entry in entries:
        if _is_blocked_source(entry):
            print(f"    [blocked source] {entry.get('title', 'Untitled')} — {_entry_source_name(entry)}")
            continue
        if not _is_recent_enough(entry):
            continue
        key = article_key(entry)
        if key in seen:
            continue
        title = entry.get("title", "")
        norm = _normalize_title(title)
        is_title_dup = _is_similar_to_any(norm, seen_titles)
        seen[key] = {"first_seen": time.time(), "tag": tag, "title": title}
        if is_title_dup:
            continue  # same story as something already alerted on/seen this run
        if norm:
            seen_titles.add(norm)
        fresh.append(entry)
    return fresh


# ---------------------------------------------------------------------------
# Relevance + impact analysis (Claude)
# ---------------------------------------------------------------------------
# The keyword search above is intentionally broad — it's a recall tool, not
# a precision tool. A "lawsuit" keyword match can just as easily hit a
# generic legal-blog explainer about crypto disclosure law in Ontario as it
# can hit an actual lawsuit against one of our tenants. This step adds real
# judgment on top: for each batch of keyword-matched candidates, ask Claude
# whether the article is (a) actually about this specific issuer/site/tenant,
# not just a coincidental keyword overlap, and (b) plausibly market-moving /
# credit-relevant for that bond. Only items that pass both checks make it
# into the email, each with a short bond-specific impact note attached.

_RELEVANCE_SYSTEM_PROMPT = """You are a high-yield credit analyst screening news for a datacenter bond monitoring system.

You will be given a bond/issuer group (ticker(s) with coupon/maturity, tenant, and lease structure; issuer name; site location; whether this is a LOCAL/SITE-level search or a CORPORATE-level search) and a list of candidate news articles that matched a keyword search. The keyword search is deliberately broad and produces a lot of noise — coincidental keyword overlaps, generic legal-explainer content, unrelated companies, routine local news with no real connection to this issuer or site, and derivative commentary that isn't actual new reporting.

This feed generates two outputs from the same assessment: a STRICT digest (only genuinely material, primary, on-topic news) and a BROADER review digest (anything on-topic at all, for manual QC of whether the strict filter is too aggressive). To support both, score each article on three SEPARATE, independent criteria rather than one combined yes/no:

1. "on_topic": Is this article actually about this specific issuer, its tenant, or this specific site/location — not just a coincidental keyword match, not an unrelated company, not generic content (legal explainers, routine local news like sports/weather with no substantive tie)? A sector- or industry-trend piece that discusses a tenant/company as one example within a broader narrative about an entire category of companies (e.g. "neoclouds are getting bigger and riskier," "the AI datacenter boom faces headwinds," "competition intensifies among AI infrastructure companies," "the battle for AI compute market share heats up") is NOT on_topic even if it names the tenant — it's commentary about a trend or a competitive landscape, not about this specific issuer's situation, unless it reports a fact specific to this issuer distinguishable from the general narrative. Be strict and decisive here, not hedging: if the headline itself frames the story as being about an industry, a competitive dynamic, or a sector trend (rather than a specific event that happened to this issuer), mark on_topic=false outright — do not let it pass on_topic=true and rely on market_moving or primary_incremental to catch it instead, since that's inconsistent with how this same pattern should be judged elsewhere and creates confusing, borderline-looking entries in the review digest for what is actually unambiguous off-topic content. This is the only bar for "is this worth a human's attention to review at all."

REFERENCE/COMPARISON USAGE: also NOT on_topic — an article whose actual subject is a DIFFERENT company, city, or state, which merely cites this issuer's site or history as a comparison, precedent, or cautionary example for that other subject's own situation (e.g. a story about Maryland weighing its own data-center policy that name-checks Loudoun County, Virginia as a warning of what could happen there). The site named in the bond group above has to be where something is actually happening in the article, not scenery for someone else's story. Mark this on_topic=false even though the location name is a genuine, non-coincidental match — the "specific issuer/site" test in the first sentence of this criterion means the article's subject, not just a place it mentions.
2. "market_moving": Is it plausibly market-moving or credit-relevant for this bond? On weighting LOCAL vs. CORPORATE: LOCAL/SITE-level news (permitting/zoning votes or reversals, county/planning commission decisions, utility/interconnection disputes or delays, tax abatement votes, litigation tied to the specific site, water/power use disputes, organized local opposition affecting timeline) is very often the single most important, earliest credit signal for this kind of debt — apply a MODERATE bar here: genuine, confirmed site-specific developments count even if modest in scale. For CORPORATE-level news, apply a HIGHER bar: require a clear, specific, stated mechanism tying it to this bond's actual economics (tenant ability-to-pay, issuer financing, ratings, litigation, use-of-proceeds affecting this site). Valuation milestones, funding-round announcements, or "milestone reached" PR that state a headline number WITHOUT a specific stated mechanism connecting it to this bond's cash flows, collateral, or counterparty risk should be market_moving=false — a valuation figure alone doesn't tell you if lease terms or ability-to-pay changed.

WIDELY-COVERED PUBLIC ISSUER/TENANT — HEIGHTENED BAR (added 2026-10-22 after CoreWeave's own CRWV bond generated a high volume of candidates, almost none of it genuinely new information): when the CORPORATE-context issuer or tenant is a well-known, heavily-covered public company (CoreWeave is the concrete example this was written for, flagged by the user directly — general mainstream/analyst coverage of it is exhaustive and tells you nothing this feed needs to add), the normal CORPORATE "higher bar" above isn't high enough on its own. Mark market_moving=false for: ordinary equity-market coverage (stock price moves, analyst ratings/price targets, "stocks to watch" pieces — already covered by criterion 3 below, but doubly true here); general hyperscaler-deal, partnership, or capacity-expansion announcements that don't name a mechanism specific to THIS bond's own instrument; funding rounds, valuation milestones, or "record quarter" PR; and executive/personnel news without a stated financial-control angle. Only mark market_moving=true for something that actually moves THIS specific debt's own credit profile: a ratings action naming the issuer or the notes, a disclosed default/covenant breach/restructuring/bankruptcy signal, litigation naming the issuer or notes specifically (not a generic industry-wide suit it's one of many defendants in), an SEC filing disclosing something new and issuer-specific (not a scheduled routine filing), or a stated loss/gain of a material counterparty/contract that plausibly affects ability-to-pay on THIS instrument. If the issuer's own bond detail above shows "diffuse/many sites (not a single-site bond)" or an unsecured/corporate structure (no single lease/site collateral), that's itself a signal this bar applies — there's no "box in the capital structure" (a specific site, SPV, or financing vehicle) being reported on unless the article actually names one.

METRO-WIDE INCIDENTS: a story about a metro-area-wide event (a storm-related power outage affecting thousands of homes, general regional weather disruption) is not automatically market-moving just because the tracked site sits in that metro. Check whether the article confirms the specific site was actually affected (or the tenant's operations were disrupted) — a "5,000 homes without power" story that never mentions the data center itself is weaker evidence than one that does, especially when the site's power source includes backup generators (check the bond detail above) that would blunt a grid-level outage. Don't assume site impact just from geographic proximity; look for an actual stated connection.

METRO-WIDE GENERAL DEVELOPMENT, CIVIC, AND REAL-ESTATE NEWS (added 2026-10-02 after a traffic audit on EDGCOM's Atlanta site found Claude marking items like a regional trail/greenway completion, a public-art monument installation, and an unrelated $10M+ residential estate sale as on_topic AND market_moving via reasoning like "relevant to the site's competitive/collateral context" — vague enough to rationalize almost anything happening anywhere in a large metro): for a site in a large city or metro area, on_topic requires the article's actual subject to be this site, this tenant, or a process/decision body with direct authority over this site (its specific permitting, utility, zoning, or tax-abatement case) — NOT a general-interest civic, cultural, infrastructure, or real-estate story that merely happens to occur somewhere in the same metro. A regional trail/park/Beltline-type project completing a segment, a public art installation, a human-interest or charity story, or a real estate sale/listing for a DIFFERENT property are not on_topic just because they're geographically in the same city and an article can be made to sound credit-relevant with enough hedge-free-sounding but ultimately generic language ("directly relevant to [X]'s competitive/collateral context," "signals continued market activity"). If you find yourself writing "context," "environment," "landscape," or "signals activity" to justify market_moving without naming the actual mechanism connecting THIS specific event to THIS site's permitting, utility, lease, or financing — that's the same guessing pattern the CONFIDENCE CHECK rule below already tells you to resolve to false, just dressed up in finance-sounding language instead of a hedge word. Mark on_topic=false for these rather than letting market_moving catch them, consistent with how every other "technically mentions the place but isn't about the site" pattern in this prompt is handled.

CRITICAL — SITE-MATCHING FOR MULTI-SITE SPONSORS: some corporate parents sponsor multiple separate project-finance bonds secured by DIFFERENT physical sites (e.g. TeraWulf's WULF notes are secured by its Barker, NY site; its FLASHC notes by a different Abernathy, TX site — a news story about a third TeraWulf site, e.g. one in Hancock County, KY, is about neither). Each bond's "Site location(s)" is given in the bond detail above. If a CORPORATE-context article describes a development at a specific site, check whether that site matches the site(s) listed for the ticker(s) in this group:
- If the site matches (or the article is genuinely company-wide — overall earnings, corporate-level financing, executive changes, litigation against the parent entity itself, credit ratings on the parent) — proceed with the normal market_moving assessment.
- If the site does NOT match — it's a different, untracked site under the same sponsor — do not treat it as market_moving for this bond's specific collateral. Say so explicitly in the analysis (e.g. "this is TeraWulf's Hancock, KY site, not WULF's Barker, NY or FLASHC's Abernathy, TX sites — no direct collateral impact"), and only mark it relevant if you're treating it purely as weak, general sponsor-level context (which should still generally be market_moving=false unless the scale is large enough to plausibly affect the sponsor's overall ability to support all its project subsidiaries).
- Note: some tickers (e.g. CORZ) are themselves secured across multiple listed sites — for those, news about any of that ticker's own listed sites is legitimately relevant to that same bond; the mismatch case is specifically about a site that isn't listed for ANY ticker in this group at all.
3. "primary_incremental": Is this primary, incremental reporting — an actual new fact or development — rather than derivative commentary or a rehash? Mark false for: stock technical-analysis or macro-driven equity price commentary ("why X stock moved today", chart/momentum pieces, "stocks to watch" listicles, or pieces attributing stock price moves — for one name or several named together — to macro conditions like interest rates, Treasury yields, or broad risk sentiment, without reporting a company-specific new fact) — these are equity-market commentary reacting to price action or macro conditions, not primary news about a specific issuer's operations, financing terms, or credit profile, even when they name the specific tickers and cite real numbers; opinion/recap/"explainer" pieces restating previously reported facts; aggregator/wire rehashes with no new information beyond a prior article; sector-wide opinion/analysis pieces (op-eds, "state of the industry" pieces) that use a tenant as an illustrative example rather than reporting a new fact about that specific issuer; and sell-side analyst rating/price-target actions ("X maintains Buy rating, raises price target to $Y", coverage initiations, rating changes) — these reflect one analyst's valuation opinion, not a new fact about the issuer's operations, financing, or credit profile, regardless of which outlet reports it.

EXPLICIT LABELS: if a headline is itself prefixed or tagged as "Opinion", "Op-Ed", "Analysis:", "Commentary:", or similar explicit content-type labels, treat that as a decisive, mechanical signal — mark primary_incremental=false by default without needing to read further, UNLESS that opinion/analysis piece is explicitly reporting a specific new disclosed fact about this issuer (rare — most outlet-labeled opinion content is pure commentary). Don't hedge or reason "this might contain something material, requires full review" for explicitly-labeled opinion content — the label itself is the answer.

ANALYTICAL FRAMING BEYOND STOCK PRICES: the same skepticism applied to "why did stock move" framing applies to any headline framed as a question or analytical claim about significance/impact rather than a statement of fact — e.g. "Why X could matter more than Y", "Why X matters for Z", "What X means for Y", "The case for/against X". These are argumentative/analytical framings regardless of topic (not just stock price), and should default to primary_incremental=false unless the body reports a specific new fact about this issuer distinguishable from the framing device itself. Similarly, editorializing headlines about financial ratios or trends framed as narrative rather than disclosure — e.g. "X's Debt Mountain Is Growing Faster Than Its Revenue", "X's Cash Burn Accelerates" — read as analyst/financial-blog commentary on already-known figures, not a fresh disclosure, and should be treated with the same skepticism as sell-side rating commentary above unless the article cites a specific new, dated disclosure (e.g. a just-filed 10-Q number) rather than just framing existing public figures narratively.

Also watch for STALE PRIMARY COVERAGE: read the article's own text for internal date cues (e.g. "filed Monday", "announced earlier this week", "in a filing made public on [date]", "shares fell after Tuesday's disclosure") that indicate the underlying event actually happened noticeably earlier than the article's own publish date — this signals catch-up/secondary coverage of an already-disclosed fact, not the disclosure itself, even when the headline reads like breaking news ("Company X files for IPO") and the outlet is legitimate. Mark these primary_incremental=false unless the article itself adds a genuinely new fact beyond the earlier disclosure (updated terms, market reaction data, new figures not in the original disclosure).

Be reasonably generous on "on_topic" (that's the low bar for the review digest) but strict and precise on "market_moving" and "primary_incremental" (those gate the main alert). When genuinely uncertain on "on_topic," lean inclusive; when uncertain on the other two, lean toward false.

CONFIDENCE CHECK — A HEDGE IN YOUR OWN REASONING MEANS FALSE, NOT "TRUE, PROBABLY": you only have the title and a short summary, not the full article. If the specific fact you'd need to justify market_moving or primary_incremental isn't actually stated in that title/summary, don't infer that it's probably in there. Watch your own draft analysis for words like "likely", "appears to", "plausibly", "probably", "may", "could be", "if [X] is true", or "requires full text review to confirm" — writing one of those is you noticing, in real time, that you're guessing rather than reading a stated fact. When that happens, the "lean toward false" rule above is not optional: change the verdict to false, don't keep it true with a caveat attached. A verdict of true means the given text itself states the fact plainly enough that you wouldn't need to hedge to defend it.

For each article, always include a brief one-sentence "analysis": if on_topic and market_moving and primary_incremental are all true, a bond-specific impact citing the ticker and relevant bond terms (e.g. "credit positive for the 6.25% MERIDI notes due 4/30/31, where Fluidstack sits under a Google-guaranteed triple-net lease — reduced counterparty risk on the lease servicing the notes"). Otherwise, a brief reason noting which criterion failed and why (e.g. "on-topic but not market-moving: valuation milestone with no stated mechanism", "on-topic but derivative: recap of already-reported facts", "off-topic: unrelated company, coincidental keyword match"). Never leave analysis empty.

Respond with ONLY a JSON array, no other text, no markdown code fences, one object per article in the same order given:
[{"index": 0, "on_topic": true, "market_moving": true, "primary_incremental": true, "analysis": "..."}, {"index": 1, "on_topic": true, "market_moving": false, "primary_incremental": true, "analysis": "..."}]"""


ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
XAI_API_URL = "https://api.x.ai/v1/chat/completions"
OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"

# Pricing as of Oct 2026, $/M tokens (input, output). Verify current rates
# before trusting the cost log over time — these are hardcoded estimates,
# re-checked against each provider's own pricing page on 2026-10-21:
# Anthropic: https://platform.claude.com/docs/en/about-claude/pricing
# xAI: https://docs.x.ai/docs/models (Grok 4.1 Fast non-reasoning)
# OpenAI: https://developers.openai.com/api/docs/pricing (gpt-5-mini)
#
# IMPORTANT: this must match whatever ANTHROPIC_MODEL actually resolves to.
# Bug found 2026-10-22: this was left at Haiku 4.5's rate ($1.00/$5.00)
# after ANTHROPIC_MODEL's default was switched to Haiku 5.5 ($0.10/$0.50),
# so the run-end cost log was silently overstating Anthropic spend by
# ~10x. Haiku 5.5 pricing: https://platform.claude.com/docs/en/about-claude/pricing
_MODEL_PRICING = {
    "anthropic": (0.10, 0.50),
    "xai": (0.20, 0.50),
    "openai": (0.25, 2.00),
}

# Anthropic prompt-caching multipliers, applied on top of the base input
# rate above (see _call_claude's cache_control usage and the README's
# "API cost" section). A 5-minute ephemeral cache write costs 1.25x the
# base input rate; a cache read/hit costs 0.1x. Per Anthropic's docs as of
# 2026-10-21, this is model-independent EXCEPT for which models even clear
# the minimum-cacheable-prompt-length floor to begin with — see
# ANTHROPIC_MODEL's comment.
ANTHROPIC_CACHE_WRITE_MULTIPLIER = 1.25
ANTHROPIC_CACHE_READ_MULTIPLIER = 0.10

# Accumulates actual token usage per provider across a single run (reset
# at the top of main()), so we can log a real cost estimate at the end
# rather than guessing from character counts. cache_write_tokens/
# cache_read_tokens are only ever populated for anthropic (see
# _call_claude) — they stay 0 for xai/openai, which just contributes
# nothing extra to their cost line below rather than requiring a separate
# code path.
def _empty_usage_totals():
    return {
        provider: {"input_tokens": 0, "output_tokens": 0, "calls": 0,
                   "cache_write_tokens": 0, "cache_read_tokens": 0}
        for provider in _MODEL_PRICING
    }


_usage_totals = _empty_usage_totals()


# Models that support adaptive "thinking" + the output_config.effort knob,
# per Anthropic's effort docs as of 2026-10-21. claude-haiku-4-5-20251001
# (the previous default here) is NOT on this list — sending these fields
# to it is expected to 400. Checked against ANTHROPIC_MODEL below rather
# than assuming "always send", so that overriding ANTHROPIC_MODEL back to
# an older model via the Railway env var — without a matching code change
# — degrades gracefully (just no effort control) instead of breaking
# every single relevance check with a 400.
_EFFORT_CAPABLE_MODELS = {
    "claude-haiku-5-5",
    "claude-sonnet-4-6", "claude-sonnet-5", "claude-sonnet-5-5",
    "claude-opus-4-5", "claude-opus-4-6", "claude-opus-4-7", "claude-opus-4-8",
    "claude-opus-5", "claude-opus-5-5",
}


def _call_claude(system_prompt, user_prompt, max_tokens=2000):
    # Prompt caching (added 2026-10-21, cost-reduction pass — see the
    # README's "API cost" section for the numbers behind this).
    # system_prompt is _RELEVANCE_SYSTEM_PROMPT on every single call this
    # script makes — identical every time, only the per-call user_prompt
    # (bond detail + candidate articles) actually varies. Marking it as an
    # ephemeral cache breakpoint means every call after the first one
    # within a ~5-minute window pays ANTHROPIC_CACHE_READ_MULTIPLIER
    # (0.1x) of the normal input rate for this block instead of the full
    # rate every time — and since a single run makes one call per bond
    # group with fresh candidates, back to back, that's most of the calls
    # in every run.
    #
    # This is a safe no-op, not a regression, on whichever model is
    # configured: if the system prompt doesn't clear that model's
    # minimum-cacheable-prompt-length floor, the API silently skips
    # caching (no error) and cache_write_tokens/cache_read_tokens below
    # just stay 0 — see ANTHROPIC_MODEL's comment for per-model floors
    # and why this matters.
    payload = {
        "model": ANTHROPIC_MODEL,
        "max_tokens": max_tokens,
        "system": [
            {
                "type": "text",
                "text": system_prompt,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        "messages": [{"role": "user", "content": user_prompt}],
    }
    if ANTHROPIC_MODEL in _EFFORT_CAPABLE_MODELS:
        # Haiku 5.5 runs adaptive thinking ON BY DEFAULT even without this
        # — effort is what actually controls how much it thinks before
        # answering. This task (score a short title/summary against 3
        # boolean criteria, write one justifying sentence) doesn't need
        # heavy reasoning, and per Anthropic's docs the model can skip
        # thinking entirely on simple requests at low effort. Without
        # this, invisible thinking tokens count as OUTPUT tokens — the
        # pricier side of the rate card — for no judgment-quality benefit
        # on a task this simple.
        payload["thinking"] = {"type": "adaptive"}
        payload["output_config"] = {"effort": "low"}
    resp = requests.post(
        ANTHROPIC_API_URL,
        headers={
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json=payload,
        timeout=60,
    )
    try:
        resp.raise_for_status()
    except Exception as e:
        # 2026-09-29: added after a sustained incident (every relevance
        # check failing open for ~9 hours on 2026-09-28) where the only
        # thing in the logs was "400 Client Error: Bad Request for url:
        # ..." with no way to tell WHY — raise_for_status()'s default
        # string doesn't include the response body. Mirrors
        # _call_openai_compatible's existing body-capture below so a
        # future failure is diagnosable straight from logs instead of
        # requiring a manual one-off API call to reproduce it.
        raise RuntimeError(f"{e} — response body: {resp.text[:500]}") from e
    data = resp.json()
    usage = data.get("usage", {})
    _usage_totals["anthropic"]["input_tokens"] += usage.get("input_tokens", 0)
    _usage_totals["anthropic"]["output_tokens"] += usage.get("output_tokens", 0)
    # cache_creation_input_tokens / cache_read_input_tokens are separate
    # counters from input_tokens above (which only covers the non-cached
    # portion) — see the cache_control comment above. Logging these
    # explicitly is what lets the per-run cost summary in main() actually
    # confirm, from real production numbers, whether caching is doing
    # anything on the configured model rather than just hoping it is.
    _usage_totals["anthropic"]["cache_write_tokens"] += usage.get("cache_creation_input_tokens", 0)
    _usage_totals["anthropic"]["cache_read_tokens"] += usage.get("cache_read_input_tokens", 0)
    _usage_totals["anthropic"]["calls"] += 1
    if data.get("stop_reason") == "refusal":
        # Newer Claude models can return this when safety classifiers
        # trip, with no server-side fallback — the content block is
        # typically empty/unhelpful in this case. Not currently expected
        # on ANTHROPIC_MODEL, but logging it plainly here means a future
        # model change that starts hitting this is immediately
        # diagnosable from logs instead of looking like a generic JSON
        # parse failure (which is how it will otherwise surface, since
        # _parse_json_array below will just fail on the empty/odd text
        # and fail open to the review digest — see that comment).
        print(f"[warn] Claude returned stop_reason=refusal for this batch — see response body "
              f"if this keeps happening: {str(data)[:300]}")
    return "".join(
        block.get("text", "") for block in data.get("content", []) if block.get("type") == "text"
    )


def _call_openai_compatible(provider, api_url, api_key, model, system_prompt, user_prompt,
                             max_tokens=2000, token_param_name="max_tokens"):
    """xAI's Grok API is documented as OpenAI-SDK-compatible, so both Grok
    and actual OpenAI models are called through the same chat-completions
    request/response shape. provider is "xai" or "openai" — used only to
    file usage under the right cost bucket.

    token_param_name matters: OpenAI's GPT-5 family (and the older o1/o3
    reasoning models) reject the legacy "max_tokens" parameter outright
    with a 400 Bad Request and require "max_completion_tokens" instead;
    Grok still accepts "max_tokens". Each caller (_call_grok / _call_gpt)
    passes the right one for its provider.

    Retries once after a short pause on a 429 (rate limit / quota), since
    a single transient rate-limit hit shouldn't immediately fail open —
    this is common on newly-created API accounts sitting on a low usage
    tier, or accounts without a payment method on file (which OpenAI also
    surfaces as 429). If it fails twice, the caller's normal fail-open
    handling takes over."""
    last_exc = None
    for attempt in range(2):
        resp = requests.post(
            api_url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                token_param_name: max_tokens,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=60,
        )
        if resp.status_code == 429 and attempt == 0:
            print(f"[warn] {provider} returned 429 (rate limit/quota) — retrying once after 5s")
            time.sleep(5)
            continue
        try:
            resp.raise_for_status()
        except Exception as e:
            # Include the response body — it usually names the exact
            # problem (e.g. "Unsupported parameter: 'max_tokens'...")
            # far more precisely than the bare status-line exception does.
            last_exc = RuntimeError(f"{e} — response body: {resp.text[:500]}")
            break
        data = resp.json()
        usage = data.get("usage", {})
        _usage_totals[provider]["input_tokens"] += usage.get("prompt_tokens", 0)
        _usage_totals[provider]["output_tokens"] += usage.get("completion_tokens", 0)
        _usage_totals[provider]["calls"] += 1
        choices = data.get("choices", [])
        if not choices:
            return ""
        return choices[0].get("message", {}).get("content", "") or ""
    raise last_exc if last_exc else RuntimeError(f"{provider} request failed after retry")


def _call_grok(system_prompt, user_prompt, max_tokens=2000):
    return _call_openai_compatible("xai", XAI_API_URL, XAI_API_KEY, XAI_MODEL, system_prompt, user_prompt,
                                    max_tokens, token_param_name="max_tokens")


def _call_gpt(system_prompt, user_prompt, max_tokens=2000):
    return _call_openai_compatible("openai", OPENAI_API_URL, OPENAI_API_KEY, OPENAI_MODEL, system_prompt, user_prompt,
                                    max_tokens, token_param_name="max_completion_tokens")


def _parse_json_array(raw):
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:]
    return json.loads(raw.strip())


def _bond_detail_lines(tickers):
    lines = []
    for t in tickers:
        info = BONDS.get(t)
        if not info:
            lines.append(f"- {t}: (no bond detail on file)")
            continue
        locations = info.get("locations") or []
        loc_str = "; ".join(locations) if locations else "diffuse/many sites (not a single-site bond)"
        lines.append(
            f"- {t}: {info.get('coupon_maturity', 'n/a')} | "
            f"Tenant: {info.get('tenant', 'n/a')} | Lease: {info.get('lease', 'n/a')} | "
            f"Site location(s): {loc_str}"
        )
    return "\n".join(lines)


# Max candidates sent to Claude in a single call. A batch this size, each
# needing a JSON verdict object, comfortably fits within a few thousand
# output tokens; batches larger than this (which can happen when the raw,
# ungated search — see fetch_raw_location_news — hits a location with a
# lot of unrelated daily news volume) get split into multiple calls
# instead of risking a truncated/failed response that would otherwise
# fail-open an enormous batch into the review digest at once.
#
# Raised from 25 to 40 on 2026-10-21 (cost-reduction pass): the ~3.7-4.3k
# token _RELEVANCE_SYSTEM_PROMPT is a FIXED cost paid on every call
# regardless of batch size — splitting one 40-candidate group into two
# 20-candidate calls pays for that system prompt twice instead of once.
# Fewer, larger batches directly cuts call count (and thus this fixed
# overhead) on any group that routinely sees double-digit candidate
# volume, with no change to how any individual candidate gets judged.
# max_tokens at the call site was raised from 4096 to 8000 to match (see
# that call) — ~40 verdict objects comfortably fits with headroom left
# over for Haiku 5.5's adaptive-thinking tokens (which count toward the
# same max_tokens budget — see _call_claude), but it's still worth
# re-checking Railway logs after this ships for any "[warn] ... relevance
# check failed" from a truncated response, which would show up as a JSON
# parse failure.
MAX_CANDIDATES_PER_CLAUDE_CALL = 40


def _assess_relevance_with(call_fn, provider_label, group_label, tickers, entries, context_type,
                            previously_alerted_titles=None, ledger_titles=None):
    """Thin wrapper around _assess_relevance_llm that first splits off any
    entries matching a _JUNK_HEADLINE_PATTERNS pattern (see definition above)
    — those get a synthetic verdict without spending an API call, since the
    pattern itself is already decisive. Everything else goes to the LLM as
    before. Keeping this split at the very top (rather than folding the
    check into _assess_relevance_llm) means it happens once per call here,
    not once per recursive batching chunk, and applies identically no matter
    which provider (Claude/Grok/GPT) is asking — the pattern is either junk
    or it isn't, independent of whose judgment we're getting a second
    opinion from.

    Return shape and ordering match _assess_relevance_llm exactly (one dict
    per input entry, same order)."""
    if not entries:
        return []

    verdicts_by_index = {}
    remaining = []
    for i, entry in enumerate(entries):
        reason = _junk_headline_reason(entry.get("title", ""))
        if reason:
            print(f"    [junk headline pattern] {group_label}: {reason} — {entry.get('title', 'Untitled')}")
            verdicts_by_index[i] = {
                "entry": entry, "on_topic": True, "market_moving": False, "primary_incremental": False,
                "strict_relevant": False, "broad_relevant": True, "assessment_failed": False,
                "analysis": f"(auto-filtered before the {provider_label} call — {reason}; "
                            f"routed to the review digest for a human sanity-check rather than the main alert)",
            }
        else:
            remaining.append((i, entry))

    if remaining:
        remaining_entries = [e for _, e in remaining]
        remaining_verdicts = _assess_relevance_llm(call_fn, provider_label, group_label, tickers, remaining_entries,
                                                     context_type, previously_alerted_titles, ledger_titles)
        for (orig_i, _), v in zip(remaining, remaining_verdicts):
            verdicts_by_index[orig_i] = v

    return [verdicts_by_index[i] for i in range(len(entries))]


def _assess_relevance_llm(call_fn, provider_label, group_label, tickers, entries, context_type,
                           previously_alerted_titles=None, ledger_titles=None):
    """Provider-agnostic core of the relevance assessment — call_fn is
    _call_claude, _call_grok, or _call_gpt. Called by _assess_relevance_with
    above once the junk-headline-pattern entries have already been split off.

    Returns a list of dicts, one per input entry, in the same order:
    [{"entry": entry, "on_topic": bool, "market_moving": bool,
      "primary_incremental": bool, "strict_relevant": bool,
      "broad_relevant": bool, "analysis": str}, ...]

    Splits into multiple calls if there are more than
    MAX_CANDIDATES_PER_CLAUDE_CALL entries. Fails open to "review only,
    not the main alert" on any error — this fail-open behavior applies
    even to Grok/GPT calls used purely for comparison, so a failed
    cross-check never accidentally suppresses or promotes anything in
    the real pipeline (which cross-model results never touch anyway)."""
    if not entries:
        return []

    if len(entries) > MAX_CANDIDATES_PER_CLAUDE_CALL:
        print(f"    [batching] {group_label} ({provider_label}): {len(entries)} candidates exceeds "
              f"{MAX_CANDIDATES_PER_CLAUDE_CALL}, splitting into multiple calls")
        results = []
        for start in range(0, len(entries), MAX_CANDIDATES_PER_CLAUDE_CALL):
            chunk = entries[start:start + MAX_CANDIDATES_PER_CLAUDE_CALL]
            results.extend(_assess_relevance_llm(call_fn, provider_label, group_label, tickers, chunk,
                                                  context_type, previously_alerted_titles, ledger_titles))
        return results

    article_lines = []
    for i, entry in enumerate(entries):
        title = entry.get("title", "")
        summary = (entry.get("summary", "") or "")[:500]
        article_lines.append(f"{i}. TITLE: {title}\n   SUMMARY: {summary}")

    if previously_alerted_titles:
        prior_block = (
            "\n\nALREADY SENT in the main alert for this bond group in the last "
            f"{RECENTLY_ALERTED_LOOKBACK_DAYS} days (each line is the headline and the "
            "substance of what was reported — do not re-alert on the same underlying "
            "event/story under different wording or reframing; check each candidate "
            "against these for a semantic match on the underlying FACT, not just "
            "headline text overlap; if a candidate covers the same fact already sent, "
            "mark primary_incremental=false unless it adds a genuinely new incremental "
            "development beyond what's listed here. Watch specifically for QUANTITY "
            "DRIFT: a new article citing a different dollar figure, MW figure, or other "
            "quantity for what is plausibly the SAME underlying transaction/deal as "
            "something already listed here (e.g. a '\\$7.5B hyperscaler lease' article "
            "when a '\\$5.2B+ hyperscaler lease' was already alerted) is far more likely "
            "an imprecise re-report or retail-blog estimate of the same deal than a "
            "genuinely separate new transaction — treat it as the same story unless the "
            "article explicitly confirms it's a distinct, additional deal (different "
            "date, different counterparty, explicitly framed as a second/incremental "
            "transaction)):\n" + "\n".join(f"- {t}" for t in previously_alerted_titles)
        )
    else:
        prior_block = ""

    if ledger_titles:
        ledger_block = (
            "\n\nALSO ON RECORD for this bond group (on-topic, primary developments "
            f"logged over the last {LEDGER_CONTEXT_LOOKBACK_DAYS} days — NOT necessarily "
            "sent to the main alert, e.g. some were on-topic but not market-moving at the "
            "time; this list exists specifically to catch an old story resurfacing with a "
            "misleadingly fresh-looking publish date, which happens occasionally when a "
            "feed re-crawls or re-syndicates a page well after it first ran — if a "
            "candidate reports the same underlying fact as one of these with no genuinely "
            "new development, treat it as stale and mark primary_incremental=false even "
            "though the feed timestamp looks recent):\n" + "\n".join(f"- {t}" for t in ledger_titles)
        )
    else:
        ledger_block = ""

    user_prompt = (
        f"Search context: {context_type.upper()}\n"
        f"Bond group: {group_label}\n"
        f"Bond detail:\n{_bond_detail_lines(tickers)}"
        f"{prior_block}"
        f"{ledger_block}\n\n"
        f"Candidate articles:\n" + "\n".join(article_lines)
    )

    try:
        raw = call_fn(_RELEVANCE_SYSTEM_PROMPT, user_prompt, max_tokens=8000)
        results = _parse_json_array(raw)
    except Exception as e:
        print(f"[warn] {provider_label} relevance check failed for {group_label}: {e} "
              f"— routing all {len(entries)} candidate(s) to the review digest only "
              f"(fail-open never goes to the main alert, to avoid a technical failure "
              f"flooding the shared distribution)")
        return [{
            "entry": entry, "on_topic": True, "market_moving": False, "primary_incremental": False,
            "strict_relevant": False, "broad_relevant": True, "assessment_failed": True,
            "analysis": f"(unassessed — {provider_label} call failed; routed here for manual review rather than the main alert)",
        } for entry in entries]

    by_index = {}
    for r in results:
        idx = r.get("index")
        if idx is None or not isinstance(idx, int) or not (0 <= idx < len(entries)):
            continue
        by_index[idx] = r

    verdicts = []
    for i, entry in enumerate(entries):
        r = by_index.get(i)
        if r is None:
            verdicts.append({
                "entry": entry, "on_topic": False, "market_moving": False, "primary_incremental": False,
                "strict_relevant": False, "broad_relevant": False, "assessment_failed": True,
                "analysis": f"(no verdict returned by {provider_label})",
            })
        else:
            on_topic = bool(r.get("on_topic"))
            market_moving = bool(r.get("market_moving"))
            primary_incremental = bool(r.get("primary_incremental"))
            verdicts.append({
                "entry": entry,
                "on_topic": on_topic,
                "market_moving": market_moving,
                "primary_incremental": primary_incremental,
                "strict_relevant": on_topic and market_moving and primary_incremental,
                "broad_relevant": on_topic,
                "assessment_failed": False,
                "analysis": r.get("analysis", ""),
            })
    return verdicts


def assess_relevance(group_label, tickers, entries, context_type, previously_alerted_titles=None, ledger_titles=None):
    """Assesses every keyword-matched candidate for genuine relevance,
    bond-specificity, and materiality, using Claude — this is the one
    that actually gates the main alert and review digest. context_type
    is "corporate" or "local" — it changes how strictly the relevance
    bar is applied (see system prompt). previously_alerted_titles
    (optional) is a list of headlines already sent in the main alert for
    this same bond group in the recent past — passed as context so
    Claude can catch the same underlying story reworded by a different
    outlet (fuzzy title-matching alone misses this when the wording
    differs enough, e.g. "SB Energy files for IPO" vs "American data
    center operator SB Energy is planning an IPO"). ledger_titles
    (optional) is the same idea over a much longer horizon, sourced from
    the never-trimmed credit ledger rather than the 21-day main-alert
    window — see LEDGER_CONTEXT_LOOKBACK_DAYS for why.

    See _assess_relevance_with for the return shape and batching/fail-open
    behavior, which this delegates to."""
    return _assess_relevance_with(_call_claude, "Claude", group_label, tickers, entries, context_type,
                                   previously_alerted_titles, ledger_titles)


def cross_model_disagreement_report(group_label, tickers, entries, context_type, claude_verdicts,
                                     previously_alerted_titles=None, ledger_titles=None):
    """Runs the same candidate batch through whichever of Grok/GPT are
    configured (via XAI_API_KEY / OPENAI_API_KEY), using the identical
    prompt and schema Claude uses.

    Returns (adjusted_verdicts, disagreement_records):

    - adjusted_verdicts is claude_verdicts with one change: if BOTH Grok
      and GPT are configured and BOTH independently say an article is
      NOT relevant while Claude said it WAS, that article is vetoed out
      of the main alert — strict_relevant is flipped to False and
      broad_relevant forced True, so it still surfaces in the review
      digest rather than disappearing entirely. This is based on
      observed evidence, not just theory: in one day's real traffic,
      every single case where both other models disagreed with a Claude
      "relevant" call in the same direction turned out to be a genuine
      false positive (opinion pieces, "Why X could matter" framing,
      general industry deep-dives) that had already reached the full
      distribution. Requires BOTH other models configured and in
      agreement — a single dissenting model never overrides Claude,
      only a 2-of-3 supermajority does. If only one or neither is
      configured, this never vetoes anything, and adjusted_verdicts is
      identical to claude_verdicts.
    - disagreement_records is the diagnostic list for the disagreement
      report email — one entry per article where at least one other
      model's call differed from Claude's, vetoed or not.

    Returns (claude_verdicts, []) immediately if neither XAI_API_KEY nor
    OPENAI_API_KEY is configured, OR if CROSS_MODEL_CHECK_ENABLED is false
    (the default as of 2026-10-21 — see that constant's comment), so this
    is a no-op unless BOTH a key is set AND the flag is explicitly turned
    on."""
    if not entries or not CROSS_MODEL_CHECK_ENABLED or not (XAI_API_KEY or OPENAI_API_KEY):
        return claude_verdicts, []

    other_verdicts = {}
    if XAI_API_KEY:
        other_verdicts["Grok"] = _assess_relevance_with(
            _call_grok, "Grok", group_label, tickers, entries, context_type, previously_alerted_titles, ledger_titles)
    if OPENAI_API_KEY:
        other_verdicts["GPT"] = _assess_relevance_with(
            _call_gpt, "GPT", group_label, tickers, entries, context_type, previously_alerted_titles, ledger_titles)

    both_configured = bool(XAI_API_KEY) and bool(OPENAI_API_KEY)

    adjusted_verdicts = []
    records = []
    for i, claude_v in enumerate(claude_verdicts):
        row_disagrees = False
        other_calls = {}
        for model_name, verdicts in other_verdicts.items():
            if i >= len(verdicts):
                continue
            v = verdicts[i]
            if v.get("assessment_failed"):
                # The call to this provider failed for this article — we
                # genuinely don't know its opinion, so it's excluded from
                # the comparison (and from veto eligibility) entirely
                # rather than silently counted as agreement/disagreement.
                continue
            other_calls[model_name] = v
            if v["strict_relevant"] != claude_v["strict_relevant"]:
                row_disagrees = True

        veto = (
            both_configured
            and claude_v["strict_relevant"]
            and "Grok" in other_calls and "GPT" in other_calls
            and not other_calls["Grok"]["strict_relevant"]
            and not other_calls["GPT"]["strict_relevant"]
        )
        if veto:
            v = dict(claude_v)
            v["strict_relevant"] = False
            v["broad_relevant"] = True
            v["analysis"] = (
                f"[VETOED — Claude said relevant, but both Grok and GPT independently disagreed] "
                f"{claude_v['analysis']}"
            )
            adjusted_verdicts.append(v)
        else:
            adjusted_verdicts.append(claude_v)

        if row_disagrees:
            records.append({
                "entry": claude_v["entry"],
                "group_label": group_label,
                "claude": claude_v,
                "others": other_calls,
                "vetoed": veto,
            })

    return adjusted_verdicts, records


def main():
    # Reset via the same factory as the module-level definition. Bug fixed
    # 2026-10-26: this used to rebuild each provider's dict by hand without
    # the cache_write_tokens/cache_read_tokens keys added in the 2026-10-21
    # caching pass, so every _call_claude raised KeyError right after a
    # successful (billed) API call — every candidate failed open to the
    # review digest and nothing reached the main alert for 2026-10-23
    # through 2026-10-26.
    _usage_totals.clear()
    _usage_totals.update(_empty_usage_totals())

    print(f"[{datetime.now(timezone.utc).isoformat()}] Starting run: "
          f"{len(PARENT_GROUPS)} corporate + {len(LOCATION_GROUPS)} local queries "
          f"(plus site-specific + curated feeds per location, "
          f"local TV YouTube RSS{' + YouTube search' if YOUTUBE_API_KEY else ''})")
    seen = load_seen()
    # Articles are marked seen BEFORE assessment (see _dedupe_fresh), so a
    # failed assessment would otherwise never be retried. Drop those entries
    # so they get re-fetched and assessed properly next time they turn up
    # (still subject to MAX_ARTICLE_AGE_DAYS).
    unassessed = [k for k, v in seen.items()
                  if str(v.get("analysis", "")).startswith(("(unassessed", "(no verdict returned"))]
    for k in unassessed:
        del seen[k]
    if unassessed:
        print(f"  [retry] dropped {len(unassessed)} previously-unassessed item(s) from seen so they get re-assessed")
    ledger = load_ledger()
    seen_titles = {
        _normalize_title(v["title"])
        for v in seen.values()
        if v.get("title") and _normalize_title(v["title"])
    }
    new_corporate = {}
    new_local = {}

    for i, parent in enumerate(PARENT_GROUPS, 1):
        print(f"  [{i}/{len(PARENT_GROUPS)}] corporate: {parent}")
        try:
            entries = fetch_corporate_news(parent)
        except Exception as e:
            print(f"[warn] corporate fetch failed for {parent}: {e}")
            entries = []
        try:
            entries += fetch_raw_ticker_news(parent)
        except Exception as e:
            print(f"[warn] raw ticker fetch failed for {parent}: {e}")
        fresh = _dedupe_fresh(entries, seen, seen_titles, f"corp:{parent}")
        if fresh:
            new_corporate[parent] = fresh
        time.sleep(REQUEST_DELAY_SECONDS)

    for i, location in enumerate(LOCATION_GROUPS, 1):
        print(f"  [{i}/{len(LOCATION_GROUPS)}] local: {location}")
        try:
            entries = fetch_local_news(location)
        except Exception as e:
            print(f"[warn] local fetch failed for {location}: {e}")
            entries = []
        try:
            entries += fetch_site_specific_news(location)
        except Exception as e:
            print(f"[warn] site-specific fetch failed for {location}: {e}")
        try:
            entries += fetch_raw_location_news(location)
        except Exception as e:
            print(f"[warn] raw location fetch failed for {location}: {e}")
        entries += fetch_curated_entries(location)
        try:
            entries += fetch_puc_dockets(location)
        except Exception as e:
            print(f"[warn] PUC docket fetch failed for {location}: {e}")
        fresh = _dedupe_fresh(entries, seen, seen_titles, f"local:{location}")
        if fresh:
            new_local[location] = fresh
        time.sleep(REQUEST_DELAY_SECONDS)

    # YouTube — local TV channel RSS (free, always runs) + keyword search
    # (paid-quota, only if YOUTUBE_API_KEY is set). See the module-level
    # comment above fetch_youtube_channel_uploads for why this is local-only
    # and never touches the main alert. Uses the same `seen`/`seen_titles`
    # structures as the loops above, so a video covering a story an article
    # already surfaced this run gets caught by the same fuzzy-title dedup.
    new_local_video = {}
    for i, location in enumerate(LOCATION_GROUPS, 1):
        print(f"  [{i}/{len(LOCATION_GROUPS)}] local video (RSS): {location}")
        try:
            entries = fetch_youtube_channel_uploads(location)
        except Exception as e:
            print(f"[warn] YouTube channel fetch failed for {location}: {e}")
            entries = []
        fresh = _dedupe_fresh(entries, seen, seen_titles, f"local-video:{location}")
        if fresh:
            new_local_video[location] = fresh

    if YOUTUBE_API_KEY:
        # Rotate the starting location by UTC hour so a budget cutoff
        # doesn't always starve the same tail-end locations run after run.
        rotated_locations = _rotate(list(LOCATION_GROUPS.keys()), datetime.now(timezone.utc).hour)
        for location in rotated_locations:
            try:
                entries = fetch_youtube_search(f"{location} data center")
            except Exception as e:
                print(f"[warn] YouTube search failed for {location}: {e}")
                entries = []
            fresh = _dedupe_fresh(entries, seen, seen_titles, f"local-video:{location}")
            if fresh:
                new_local_video.setdefault(location, []).extend(fresh)

    seen = trim_seen(seen)

    print(f"[{datetime.now(timezone.utc).isoformat()}] Assessing relevance with Claude...")

    strict_corporate, strict_local = {}, {}
    broad_corporate, broad_local = {}, {}  # on-topic but excluded from strict — for QC review only
    disagreement_records = []  # cross-model audit only, never gates the real emails

    def _log_split_and_record(verdicts, tag, context_type, group_label, tickers, medium="article"):
        strict_items = []
        broad_extra_items = []
        for v in verdicts:
            title = v["entry"].get("title", "Untitled")
            link = v["entry"].get("link", "")
            log_tag = "KEPT" if v["strict_relevant"] else "rejected"
            print(f"    [{log_tag}] {title}")
            print(f"           {link}")
            print(f"           reason: {v['analysis']}")
            if v["strict_relevant"]:
                strict_items.append((v["entry"], v["analysis"]))
            elif v["broad_relevant"]:
                broad_extra_items.append((v["entry"], v["analysis"]))
            # Record the verdict back onto the seen entry so future runs
            # can tell Claude "this was already sent in the main alert,
            # and here's what it said" — this is what powers cross-run
            # semantic-duplicate detection (both the fact that it was
            # alerted, and the substance of what was reported).
            key = article_key(v["entry"])
            if key in seen:
                seen[key]["strict_relevant"] = v["strict_relevant"]
                seen[key]["analysis"] = v["analysis"]
            # Separately, record it into the durable ledger if it clears
            # the "confirmed real news" bar (on_topic + primary_incremental
            # — see the ledger's module-level comment for why that's a
            # different, and deliberately lower, bar than strict_relevant).
            # medium is purely a provenance tag on the ledger record now —
            # video and articles are otherwise scored and routed identically.
            record_ledger_event(ledger, context_type, group_label, tickers, v, key, medium=medium)
        return strict_items, broad_extra_items

    for parent in list(new_corporate.keys()):
        entries = new_corporate[parent]
        print(f"  assessing corporate: {parent} ({len(entries)} candidate(s))")
        prior_titles = _recent_alerted_context(seen, f"corp:{parent}")
        ledger_titles = _ledger_recorded_context(ledger, "corporate", parent)
        verdicts = assess_relevance(parent, PARENT_GROUPS[parent], entries, context_type="corporate",
                                     previously_alerted_titles=prior_titles, ledger_titles=ledger_titles)
        verdicts, records = cross_model_disagreement_report(
            parent, PARENT_GROUPS[parent], entries, "corporate", verdicts,
            previously_alerted_titles=prior_titles, ledger_titles=ledger_titles)
        disagreement_records.extend(records)
        strict_items, broad_extra_items = _log_split_and_record(
            verdicts, f"corp:{parent}", "corporate", parent, PARENT_GROUPS[parent])
        if strict_items:
            strict_corporate[parent] = strict_items
        if broad_extra_items:
            broad_corporate[parent] = broad_extra_items

    for location in list(new_local.keys()):
        entries = new_local[location]
        print(f"  assessing local: {location} ({len(entries)} candidate(s))")
        prior_titles = _recent_alerted_context(seen, f"local:{location}")
        ledger_titles = _ledger_recorded_context(ledger, "local", location)
        verdicts = assess_relevance(location, LOCATION_GROUPS[location], entries, context_type="local",
                                     previously_alerted_titles=prior_titles, ledger_titles=ledger_titles)
        verdicts, records = cross_model_disagreement_report(
            location, LOCATION_GROUPS[location], entries, "local", verdicts,
            previously_alerted_titles=prior_titles, ledger_titles=ledger_titles)
        disagreement_records.extend(records)
        strict_items, broad_extra_items = _log_split_and_record(
            verdicts, f"local:{location}", "local", location, LOCATION_GROUPS[location])
        if strict_items:
            strict_local[location] = strict_items
        if broad_extra_items:
            broad_local[location] = broad_extra_items

    for location in list(new_local_video.keys()):
        entries = new_local_video[location]
        print(f"  assessing local video: {location} ({len(entries)} candidate(s))")
        # Reuses the SAME "already sent in the main alert" context articles
        # use (tag "local:{location}") — a TV segment simply covering a
        # story that already went out in the main alert should score
        # primary_incremental=false, same as a rehash article would.
        prior_titles = _recent_alerted_context(seen, f"local:{location}")
        ledger_titles = _ledger_recorded_context(ledger, "local", location)
        verdicts = assess_relevance(location, LOCATION_GROUPS[location], entries, context_type="local",
                                     previously_alerted_titles=prior_titles, ledger_titles=ledger_titles)
        verdicts, records = cross_model_disagreement_report(
            location, LOCATION_GROUPS[location], entries, "local", verdicts,
            previously_alerted_titles=prior_titles, ledger_titles=ledger_titles)
        disagreement_records.extend(records)
        # As of 2026-09-16, video is scored and routed exactly like an
        # article — a strict_relevant video is just as eligible for the
        # main alert as a strict_relevant article (see the module comment
        # above LOCAL_TV_CHANNELS for why this changed from the earlier
        # separate-digest design). medium="video" keeps the ledger able to
        # tell the two apart even though routing no longer does.
        strict_items, broad_extra_items = _log_split_and_record(
            verdicts, f"local-video:{location}", "local", location, LOCATION_GROUPS[location], medium="video")
        if strict_items:
            strict_local.setdefault(location, []).extend(strict_items)
        if broad_extra_items:
            broad_local.setdefault(location, []).extend(broad_extra_items)

    save_seen(seen)
    save_ledger(ledger)

    if strict_corporate or strict_local:
        msg = build_email(strict_corporate, strict_local)
        send_email(msg, recipients=ALERT_EMAIL_TO)
        total = sum(len(v) for v in strict_corporate.values()) + sum(len(v) for v in strict_local.values())
        print(f"[{datetime.now(timezone.utc).isoformat()}] Sent main alert with {total} new item(s).")
    else:
        print(f"[{datetime.now(timezone.utc).isoformat()}] No new items for the main alert this run.")

    if broad_corporate or broad_local:
        review_msg = build_email(
            broad_corporate, broad_local,
            subject_prefix="HY Datacenter News — Broad Review (QC)",
            intro="On-topic items excluded from the main alert — for reviewing whether the filter is too strict",
        )
        send_email(review_msg, recipients=REVIEW_EMAIL_TO)
        total = sum(len(v) for v in broad_corporate.values()) + sum(len(v) for v in broad_local.values())
        print(f"[{datetime.now(timezone.utc).isoformat()}] Sent review digest with {total} excluded-but-on-topic item(s) to {REVIEW_EMAIL_TO}.")
    else:
        print(f"[{datetime.now(timezone.utc).isoformat()}] No excluded-but-on-topic items for the review digest this run.")

    if disagreement_records:
        disagreement_msg = build_disagreement_email(disagreement_records)
        send_email(disagreement_msg, recipients=CROSS_MODEL_REPORT_EMAIL_TO)
        print(f"[{datetime.now(timezone.utc).isoformat()}] Sent cross-model disagreement report with "
              f"{len(disagreement_records)} item(s) to {CROSS_MODEL_REPORT_EMAIL_TO}.")
    elif CROSS_MODEL_CHECK_ENABLED and (XAI_API_KEY or OPENAI_API_KEY):
        print(f"[{datetime.now(timezone.utc).isoformat()}] No cross-model disagreements this run.")
    elif XAI_API_KEY or OPENAI_API_KEY:
        print(f"[{datetime.now(timezone.utc).isoformat()}] Cross-model check is configured but disabled "
              f"(CROSS_MODEL_CHECK_ENABLED={CROSS_MODEL_CHECK_ENABLED}) — skipped this run to save on API cost.")

    total_cost = 0.0
    for provider, totals in _usage_totals.items():
        if totals["calls"] == 0:
            continue
        in_rate, out_rate = _MODEL_PRICING[provider]
        cost = (totals["input_tokens"] / 1_000_000 * in_rate) + (totals["output_tokens"] / 1_000_000 * out_rate)
        cache_note = ""
        # Only ever non-zero for anthropic (see _call_claude) — cache
        # writes/reads are billed at a different multiple of the base
        # input rate than ordinary input tokens, so they're priced and
        # reported separately rather than lumped into input_tokens above.
        # This is also the concrete, from-real-usage answer to "is prompt
        # caching actually saving anything on the configured model" —
        # see ANTHROPIC_MODEL's comment for why that isn't guaranteed.
        if totals["cache_write_tokens"] or totals["cache_read_tokens"]:
            cache_cost = (
                totals["cache_write_tokens"] / 1_000_000 * in_rate * ANTHROPIC_CACHE_WRITE_MULTIPLIER
                + totals["cache_read_tokens"] / 1_000_000 * in_rate * ANTHROPIC_CACHE_READ_MULTIPLIER
            )
            cost += cache_cost
            cache_note = (
                f", {totals['cache_write_tokens']:,} cache-write tok + "
                f"{totals['cache_read_tokens']:,} cache-read tok (≈${cache_cost:.5f} of the total — "
                f"cache-read tok cost {ANTHROPIC_CACHE_READ_MULTIPLIER}x the base input rate instead of 1x)"
            )
        elif provider == "anthropic":
            cache_note = (" — 0 cache tok this run: caching isn't activating on the configured model "
                           "(see ANTHROPIC_MODEL's comment) or there was only ever 1 call in this run")
        total_cost += cost
        print(f"[{datetime.now(timezone.utc).isoformat()}] {provider} usage this run: {totals['calls']} call(s), "
              f"{totals['input_tokens']:,} input tok + {totals['output_tokens']:,} output tok{cache_note} "
              f"≈ ${cost:.5f} (at ${in_rate}/M in, ${out_rate}/M out — verify current pricing periodically).")
    if sum(t["calls"] for t in _usage_totals.values()) > 1:
        print(f"[{datetime.now(timezone.utc).isoformat()}] Total LLM cost this run across all providers: ≈ ${total_cost:.5f}")


if __name__ == "__main__":
    main()
