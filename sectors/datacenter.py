"""
Sector config: HY datacenter bonds (the original universe).

Loaded by monitor.py when SECTOR=datacenter (the default). Everything that
is specific to WHAT is being monitored lives here; everything about HOW
(fetching, dedup, Claude scoring, email, ledger) stays in monitor.py and is
shared by every sector. See sectors/__init__.py for the full list of names
a sector module must / may define.
"""

# ---------------------------------------------------------------------------
# Labels / wording used by monitor.py
# ---------------------------------------------------------------------------
DISPLAY_NAME = "HY Datacenter News"
ALERT_INTRO = "New, market-relevant news for tracked HY datacenter bonds"

# How each bond's detail line is rendered into the Claude prompt: (BONDS key,
# label). A label of None prints the value bare (used for coupon/maturity).
DETAIL_FIELDS = [
    ("coupon_maturity", None),
    ("tenant", "Tenant"),
    ("lease", "Lease"),
]

# Terms added on top of BASE_LOCAL_TERMS when gating site-specific searches
# and curated feeds (see fetch_site_specific_news / _CURATED_ANCHOR_TERMS).
EXTRA_ANCHOR_TERMS = ["compute", "hyperscale"]

# Local-TV YouTube RSS gate: a video needs one of these PLUS a site-specific
# term (see fetch_youtube_channel_uploads).
VIDEO_ANCHOR_TERMS = ["data center", "datacenter", "compute", "hyperscale"]

# Appended to the location for the paid YouTube keyword search.
YOUTUBE_SEARCH_SUFFIX = "data center"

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
    # Added 2026-12-28. Ticker, coupon and maturity per the user; issuer,
    # guarantors (Justified DataPower LLC, Raylan Data LLC), tenant and
    # Google backstop from TeraWulf's Nov/Dec 2026 8-Ks, not the OM. Google
    # backstops certain Anthropic LEASE obligations, not the notes, and only
    # once the last data hall under each lease has commenced.
    "RAYLAN": {
        "name": "TeraWulf - Raylan Finance LLC (Justified Data Campus)",
        "parent": "TeraWulf",
        "locations": ["Hawesville, Kentucky"],
        "coupon_maturity": "10.25% Sec. Notes due 12/15/31",
        "tenant": "Anthropic (Google backstop of certain lease obligations, effective only after the last data hall under each lease commences; Google does not guarantee the notes)",
        "lease": "20yr w/ extension option, three buildings, ~401MW critical IT; under construction, rent starts on delivery (phased late 2027 to 2028); net/gross classification unconfirmed — verify against the OM",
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
    # Added 2026-12-28 (RAYLAN). Big Rivers (wholesale) and Kenergy (retail)
    # are the co-ops on the 482MW service agreement the Kentucky PSC approved
    # 2026-08-21. "Century Aluminum" (the site's former owner) is left out on
    # purpose: it still runs other smelters, so the name is mostly noise.
    "Hawesville, Kentucky": [
        "Justified Data", "Justified DataPower", "Raylan Data", "Raylan Finance",
        "Hancock County Kentucky", "Big Rivers Electric", "Kenergy",
    ],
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
    # KNOWN GAP (added 2026-12-28 with RAYLAN) — likely the Evansville, IN
    # DMA (WFIE/WEHT); confirm the station and its channel_id first.
    "Hawesville, Kentucky": [],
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
    "Hawesville, Kentucky": [
        {"feed_url": "https://kentuckylantern.com/feed/",
         "match_terms": ["data center", "hawesville", "hancock county", "terawulf",
                         "justified data", "big rivers", "kenergy"]},
    ],
})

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
    "Hawesville, Kentucky": ["Anthropic", "Google", "MISO"],
}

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
        "description": "data center",
    },
    "Atlanta, Georgia": {
        "name": "Georgia PSC — FACTS document filings",
        "method": "ga_search",
        "url": "https://psc.ga.gov/facts-advanced-search/document-filings-service/",
        "description": "data center",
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
        "description": "data center",
    },
    # NOT YET IMPLEMENTED for the other 6 tracked states — see the module
    # comment above for exactly what's confirmed vs. still blocked for
    # each (Texas, Indiana, Oklahoma, New York, North Carolina, Virginia).
    # Kentucky (RAYLAN, added 2026-12-28) is also not implemented: the PSC's
    # docket system hasn't been checked for a plain-HTTP search yet.
}

RELEVANCE_SYSTEM_PROMPT = """You are a high-yield credit analyst screening news for a datacenter bond monitoring system.

You will be given a bond/issuer group (ticker(s) with coupon/maturity, tenant, and lease structure; issuer name; site location; whether this is a LOCAL/SITE-level search or a CORPORATE-level search) and a list of candidate news articles that matched a keyword search. The keyword search is deliberately broad and produces a lot of noise — coincidental keyword overlaps, generic legal-explainer content, unrelated companies, routine local news with no real connection to this issuer or site, and derivative commentary that isn't actual new reporting.

This feed generates two outputs from the same assessment: a STRICT digest (only genuinely material, primary, on-topic news) and a BROADER review digest (anything on-topic at all, for manual QC of whether the strict filter is too aggressive). To support both, score each article on three SEPARATE, independent criteria rather than one combined yes/no:

1. "on_topic": Is this article actually about this specific issuer, its tenant, or this specific site/location — not just a coincidental keyword match, not an unrelated company, not generic content (legal explainers, routine local news like sports/weather with no substantive tie)? A sector- or industry-trend piece that discusses a tenant/company as one example within a broader narrative about an entire category of companies (e.g. "neoclouds are getting bigger and riskier," "the AI datacenter boom faces headwinds," "competition intensifies among AI infrastructure companies," "the battle for AI compute market share heats up") is NOT on_topic even if it names the tenant — it's commentary about a trend or a competitive landscape, not about this specific issuer's situation, unless it reports a fact specific to this issuer distinguishable from the general narrative. Be strict and decisive here, not hedging: if the headline itself frames the story as being about an industry, a competitive dynamic, or a sector trend (rather than a specific event that happened to this issuer), mark on_topic=false outright — do not let it pass on_topic=true and rely on market_moving or primary_incremental to catch it instead, since that's inconsistent with how this same pattern should be judged elsewhere and creates confusing, borderline-looking entries in the review digest for what is actually unambiguous off-topic content. This is the only bar for "is this worth a human's attention to review at all."

REFERENCE/COMPARISON USAGE: also NOT on_topic — an article whose actual subject is a DIFFERENT company, city, or state, which merely cites this issuer's site or history as a comparison, precedent, or cautionary example for that other subject's own situation (e.g. a story about Maryland weighing its own data-center policy that name-checks Loudoun County, Virginia as a warning of what could happen there). The site named in the bond group above has to be where something is actually happening in the article, not scenery for someone else's story. Mark this on_topic=false even though the location name is a genuine, non-coincidental match — the "specific issuer/site" test in the first sentence of this criterion means the article's subject, not just a place it mentions.
2. "market_moving": Is it plausibly market-moving or credit-relevant for this bond? On weighting LOCAL vs. CORPORATE: LOCAL/SITE-level news (permitting/zoning votes or reversals, county/planning commission decisions, utility/interconnection disputes or delays, tax abatement votes, litigation tied to the specific site, water/power use disputes, organized local opposition affecting timeline) is very often the single most important, earliest credit signal for this kind of debt — apply a MODERATE bar here: genuine, confirmed site-specific developments count even if modest in scale. For CORPORATE-level news, apply a HIGHER bar: require a clear, specific, stated mechanism tying it to this bond's actual economics (tenant ability-to-pay, issuer financing, ratings, litigation, use-of-proceeds affecting this site). Valuation milestones, funding-round announcements, or "milestone reached" PR that state a headline number WITHOUT a specific stated mechanism connecting it to this bond's cash flows, collateral, or counterparty risk should be market_moving=false — a valuation figure alone doesn't tell you if lease terms or ability-to-pay changed.

WIDELY-COVERED PUBLIC ISSUER/TENANT — HEIGHTENED BAR (added 2026-10-22 after CoreWeave's own CRWV bond generated a high volume of candidates, almost none of it genuinely new information): when the CORPORATE-context issuer or tenant is a well-known, heavily-covered public company (CoreWeave is the concrete example this was written for, flagged by the user directly — general mainstream/analyst coverage of it is exhaustive and tells you nothing this feed needs to add), the normal CORPORATE "higher bar" above isn't high enough on its own. Mark market_moving=false for: ordinary equity-market coverage (stock price moves, analyst ratings/price targets, "stocks to watch" pieces — already covered by criterion 3 below, but doubly true here); general hyperscaler-deal, partnership, or capacity-expansion announcements that don't name a mechanism specific to THIS bond's own instrument; funding rounds, valuation milestones, or "record quarter" PR; and executive/personnel news without a stated financial-control angle. Only mark market_moving=true for something that actually moves THIS specific debt's own credit profile: a ratings action naming the issuer or the notes, a disclosed default/covenant breach/restructuring/bankruptcy signal, litigation naming the issuer or notes specifically (not a generic industry-wide suit it's one of many defendants in), an SEC filing disclosing something new and issuer-specific (not a scheduled routine filing), or a stated loss/gain of a material counterparty/contract that plausibly affects ability-to-pay on THIS instrument. If the issuer's own bond detail above shows "diffuse/many sites (not a single-site bond)" or an unsecured/corporate structure (no single lease/site collateral), that's itself a signal this bar applies — there's no "box in the capital structure" (a specific site, SPV, or financing vehicle) being reported on unless the article actually names one.

METRO-WIDE INCIDENTS: a story about a metro-area-wide event (a storm-related power outage affecting thousands of homes, general regional weather disruption) is not automatically market-moving just because the tracked site sits in that metro. Check whether the article confirms the specific site was actually affected (or the tenant's operations were disrupted) — a "5,000 homes without power" story that never mentions the data center itself is weaker evidence than one that does, especially when the site's power source includes backup generators (check the bond detail above) that would blunt a grid-level outage. Don't assume site impact just from geographic proximity; look for an actual stated connection.

METRO-WIDE GENERAL DEVELOPMENT, CIVIC, AND REAL-ESTATE NEWS (added 2026-10-02 after a traffic audit on EDGCOM's Atlanta site found Claude marking items like a regional trail/greenway completion, a public-art monument installation, and an unrelated $10M+ residential estate sale as on_topic AND market_moving via reasoning like "relevant to the site's competitive/collateral context" — vague enough to rationalize almost anything happening anywhere in a large metro): for a site in a large city or metro area, on_topic requires the article's actual subject to be this site, this tenant, or a process/decision body with direct authority over this site (its specific permitting, utility, zoning, or tax-abatement case) — NOT a general-interest civic, cultural, infrastructure, or real-estate story that merely happens to occur somewhere in the same metro. A regional trail/park/Beltline-type project completing a segment, a public art installation, a human-interest or charity story, or a real estate sale/listing for a DIFFERENT property are not on_topic just because they're geographically in the same city and an article can be made to sound credit-relevant with enough hedge-free-sounding but ultimately generic language ("directly relevant to [X]'s competitive/collateral context," "signals continued market activity"). If you find yourself writing "context," "environment," "landscape," or "signals activity" to justify market_moving without naming the actual mechanism connecting THIS specific event to THIS site's permitting, utility, lease, or financing — that's the same guessing pattern the CONFIDENCE CHECK rule below already tells you to resolve to false, just dressed up in finance-sounding language instead of a hedge word. Mark on_topic=false for these rather than letting market_moving catch them, consistent with how every other "technically mentions the place but isn't about the site" pattern in this prompt is handled.

CRITICAL — SITE-MATCHING FOR MULTI-SITE SPONSORS: some corporate parents sponsor multiple separate project-finance bonds secured by DIFFERENT physical sites (e.g. TeraWulf's WULF notes are secured by its Barker, NY site; its FLASHC notes by a different Abernathy, TX site; its RAYLAN notes by the Justified Data Campus in Hawesville, Hancock County, KY — a news story about one of these sites is about that bond only, and a story about any other TeraWulf site is about none of them). Each bond's "Site location(s)" is given in the bond detail above. If a CORPORATE-context article describes a development at a specific site, check whether that site matches the site(s) listed for the ticker(s) in this group:
- If the site matches (or the article is genuinely company-wide — overall earnings, corporate-level financing, executive changes, litigation against the parent entity itself, credit ratings on the parent) — proceed with the normal market_moving assessment.
- If the site does NOT match — it's a different, untracked site under the same sponsor — do not treat it as market_moving for this bond's specific collateral. Say so explicitly in the analysis (e.g. "this is a different TeraWulf site, not WULF's Barker, NY, FLASHC's Abernathy, TX or RAYLAN's Hawesville, KY sites — no direct collateral impact"), and only mark it relevant if you're treating it purely as weak, general sponsor-level context (which should still generally be market_moving=false unless the scale is large enough to plausibly affect the sponsor's overall ability to support all its project subsidiaries).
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
