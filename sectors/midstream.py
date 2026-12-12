"""
Sector config: HY midstream energy issuers.

Loaded by monitor.py when SECTOR=midstream. Universe taken from the user's
MIDSTREAM equity monitor page (2026-12-12): AM, FGPR, GEL, GLP, HESM, KNTK,
LNG, NFE, NGL, VG.

HOW THIS DIFFERS FROM THE DATACENTER SECTOR
- "Locations" are asset footprints (the counties/parishes where the
  issuer's plants, terminals and gathering systems sit), not a single
  collateral site. Diffuse retail/distribution businesses (FGPR, GLP) have
  no locations at all, like CRWV in the datacenter sector.
- Corporate news carries more weight than it does for single-site
  datacenter debt: the main credit drivers are customer/producer
  activity, contract cover, refinancing and ratings. That is why the
  corporate searches for AM and HESM also pull in their sponsor-customers
  (Antero Resources; Chevron in the Bakken).
- No local-TV YouTube channels yet: channel IDs are only added once
  verified against the live channel page (same rule as the datacenter
  sector), so that layer is off until someone does that.
- Regulator layer: only the North Dakota PSC search (already built and
  verified for the datacenter sector) is reused here, for Hess in the
  Bakken. FERC eLibrary, DOE export authorizations and PHMSA incident
  data are the natural midstream equivalents, but none is wired up yet.

DATA QUALITY: issuer descriptions, coupons and ratings below come from
public sources (company releases, rating-agency press, news coverage) as
of 2026-12-12, NOT from the user's holdings or offering documents. Every
coupon_maturity is marked "verify"; replace with the actual held lines.
"""

# ---------------------------------------------------------------------------
# Labels / wording used by monitor.py
# ---------------------------------------------------------------------------
DISPLAY_NAME = "HY Midstream News"
ALERT_INTRO = "New, market-relevant news for tracked HY midstream energy issuers"

DETAIL_FIELDS = [
    ("coupon_maturity", None),
    ("business", "Business"),
    ("customers", "Key customers / contract cover"),
    ("credit_notes", "Credit notes"),
]

# ---------------------------------------------------------------------------
# Issuers. Keys are the real equity tickers (all ten are public), so
# PUBLIC_TICKER_OVERRIDE below is only needed to decide which tickers are
# distinctive enough to search on their own.
# ---------------------------------------------------------------------------
BONDS = {
    "AM": {
        "name": "Antero Midstream Corp",
        "parent": "Antero Midstream",
        "locations": ["Doddridge County, West Virginia", "Ritchie County, West Virginia"],
        "coupon_maturity": "Senior unsecured notes — fill in held lines (verify)",
        "business": "Gathering, compression and water handling in the Marcellus/Utica (WV/OH)",
        "customers": "Antero Resources (essentially sole customer; fixed-fee, acreage dedication)",
        "credit_notes": "Credit tracks Antero Resources' Appalachian drilling plans and gas-price exposure",
    },
    "FGPR": {
        "name": "Ferrellgas Partners LP (Ferrellgas, L.P.)",
        "parent": "Ferrellgas",
        "locations": [],  # national retail propane distribution — too diffuse to search geographically
        "coupon_maturity": "Ferrellgas, L.P. 9.25% Sr. Notes due 2031 (Oct 2025 refi of the 5.375% 2026s); 5.875% 2029s (verify)",
        "business": "Retail and wholesale propane distribution in all 50 states; Blue Rhino tank exchange",
        "customers": "Retail/residential and commercial propane customers; weather-driven volumes",
        "credit_notes": "Equity trades OTC; winter weather, propane margins and refinancing/liquidity are the drivers",
    },
    "GEL": {
        "name": "Genesis Energy LP",
        "parent": "Genesis Energy",
        "locations": ["Gulf of Mexico"],
        "coupon_maturity": "6.75% Sr. Notes due 2034 (Feb 2026, refinanced most of the 7.75% 2028s); other series (verify)",
        "business": "Offshore Gulf pipelines (CHOPS, Poseidon, SYNC), marine transportation, sulfur services; soda ash business sold in 2025",
        "customers": "Deepwater Gulf producers (e.g. Shenandoah, Argos tie-ins); marine charter customers",
        "credit_notes": "S&P 'B' issuer rating, positive outlook (Feb 2026); hurricane shut-ins and deepwater project ramp timing matter",
    },
    "GLP": {
        "name": "Global Partners LP",
        "parent": "Global Partners",
        "locations": [],  # Northeast terminals + retail stations — too diffuse to search geographically
        "coupon_maturity": "Senior notes — fill in held lines (verify)",
        "business": "Wholesale fuel distribution, Northeast/Mid-Atlantic liquid terminals, gasoline stations and Alltown convenience stores",
        "customers": "Wholesale and retail fuel customers",
        "credit_notes": "Fuel margins, terminal/store M&A and leverage are the drivers",
    },
    "HESM": {
        "name": "Hess Midstream LP (Hess Midstream Operations LP)",
        "parent": "Hess Midstream",
        "locations": ["Tioga, North Dakota", "Williams County, North Dakota", "McKenzie County, North Dakota"],
        "coupon_maturity": "Hess Midstream Operations LP senior unsecured notes — fill in held lines (verify)",
        "business": "Bakken gathering, processing (Tioga Gas Plant), crude and water handling",
        "customers": "Chevron (acquired Hess Corp in 2025) under long-term fee-based contracts with minimum volume commitments",
        "credit_notes": "Moody's upgraded senior unsecured to Ba1 (Nov 2025); Chevron's Bakken activity and MVCs are the key driver",
    },
    "KNTK": {
        "name": "Kinetik Holdings Inc",
        "parent": "Kinetik",
        "locations": ["Reeves County, Texas", "Eddy County, New Mexico"],
        "coupon_maturity": "Kinetik Holdings LP senior notes — fill in held lines (verify)",
        "business": "Delaware Basin gas gathering and processing (Kings Landing complex), plus pipeline stakes (Permian Highway, Gulf Coast Express, ECCC)",
        "customers": "Delaware Basin producers under fee-based contracts",
        "credit_notes": "Crossover-quality credit — confirm current agency ratings; Waha basis and producer activity matter",
    },
    "LNG": {
        "name": "Cheniere Energy Inc",
        "parent": "Cheniere Energy",
        "locations": ["Cameron Parish, Louisiana", "San Patricio County, Texas"],
        "coupon_maturity": "Cheniere / Cheniere Energy Partners / SPL notes — fill in held lines (verify)",
        "business": "LNG liquefaction and export at Sabine Pass (LA) and Corpus Christi (TX)",
        "customers": "Long-term SPAs with largely investment-grade offtakers",
        "credit_notes": "Investment grade — crossover at most for an HY list; heavily covered name, so expect equity-market noise",
    },
    "NFE": {
        "name": "New Fortress Energy Inc",
        "parent": "New Fortress Energy",
        "locations": ["San Juan, Puerto Rico", "Altamira, Mexico"],
        "coupon_maturity": "Post-restructuring debt — fill in held lines (verify)",
        "business": "LNG-to-power: Puerto Rico supply and power, Brazil terminals/power plants, Fast LNG 1 at Altamira",
        "customers": "PREPA / Puerto Rico power contracts; Brazilian power offtakers",
        "credit_notes": "Completed a ~$9.6bn debt restructuring via a UK restructuring plan with Chapter 15 recognition in 2026; creditors took 65% of the equity",
    },
    "NGL": {
        "name": "NGL Energy Partners LP",
        "parent": "NGL Energy Partners",
        "locations": ["Lea County, New Mexico", "Eddy County, New Mexico"],
        "coupon_maturity": "8.125% Sr. Sec. Notes due 2029; 8.375% Sr. Sec. Notes due 2032 (verify)",
        "business": "Delaware Basin produced-water disposal (Water Solutions), crude logistics, liquids logistics",
        "customers": "Delaware Basin producers under water-disposal contracts and acreage dedications",
        "credit_notes": "Disposal-well regulation (seismicity, New Mexico/Texas rules) is a direct volume risk",
    },
    "VG": {
        "name": "Venture Global Inc (VGLNG; Calcasieu Pass; Plaquemines)",
        "parent": "Venture Global",
        "locations": ["Cameron Parish, Louisiana", "Plaquemines Parish, Louisiana"],
        "coupon_maturity": "Venture Global Plaquemines 6.125% 2030, 6.50% 2034, 6.75% 2036 senior secured; VGLNG holdco notes (verify)",
        "business": "LNG export: Calcasieu Pass and CP2 (Cameron Parish), Plaquemines (Plaquemines Parish)",
        "customers": "Long-term SPA customers; past cargo-sales disputes with SPA customers",
        "credit_notes": "Moody's VGLNG B1 CFR, outlook to stable (Oct 2025) after losing the BP arbitration (damages TBD); won the Shell case; debt sits at several entities",
    },
}

# ---------------------------------------------------------------------------
# Corporate search overrides
# ---------------------------------------------------------------------------
# - Antero Midstream / Hess Midstream: their single sponsor-customer's own
#   news (drilling plans, rig counts, contract changes) is often the most
#   credit-relevant story, and it rarely names the midstream entity.
# - Global Partners / Kinetik: bare names are too generic ("global
#   partners" is a common phrase; several unrelated companies use "Kinetik").
# - Cheniere: an IG, heavily covered name — narrowed to credit-relevant
#   terms, same idea as CoreWeave in the datacenter sector.
CORPORATE_SEARCH_OVERRIDES = {
    "Antero Midstream": '("Antero Midstream" OR "Antero Resources")',
    "Hess Midstream": '("Hess Midstream" OR (Chevron AND Bakken))',
    "Global Partners": '("Global Partners LP" OR ("Global Partners" AND (Alltown OR terminal OR gasoline OR GLP)))',
    "Kinetik": '("Kinetik Holdings" OR (Kinetik AND (Permian OR pipeline OR midstream OR KNTK OR Delaware)))',
    "Cheniere Energy": (
        '("Cheniere" OR "Sabine Pass" OR "Corpus Christi Liquefaction") '
        '("credit rating" OR downgrade OR upgrade OR notes OR refinancing OR '
        'outage OR "force majeure" OR FERC OR lawsuit OR arbitration OR '
        '"final investment decision" OR FID OR "10-Q" OR "10-K" OR "8-K")'
    ),
}

# Only tickers distinctive enough to search alone. AM, GEL, GLP (GLP-1
# drugs), LNG, NGL and VG would each return a flood of unrelated results.
PUBLIC_TICKER_OVERRIDE = {
    "Hess Midstream": "HESM",
    "Kinetik": "KNTK",
    "Ferrellgas": "FGPR",
}

# ---------------------------------------------------------------------------
# Asset-level search vocabulary
# ---------------------------------------------------------------------------
# Local queries are "<location> AND (any of these)". Covers operations
# (outages, incidents, weather), regulation/permitting, litigation, and the
# commercial terms that move midstream credit.
BASE_LOCAL_TERMS = [
    "pipeline", "compressor station", "processing plant", "gas plant",
    "terminal", "liquefaction", "LNG", "export",
    "outage", "explosion", "fire", "leak", "spill", "rupture", "shut-in",
    "force majeure", "flaring", "curtailment", "throughput",
    "hurricane", "evacuation",
    "produced water", "saltwater disposal", "injection well", "earthquake", "seismic",
    "permit", "air permit", "FERC", "PHMSA", "Railroad Commission", "regulator",
    "lawsuit", "sues", "sued", "litigation", "settlement", "injunction",
    "property tax", "tax abatement",
]

EXTRA_ANCHOR_TERMS = ["midstream", "natural gas", "crude oil"]

# Proper nouns searched with the anchor terms above but WITHOUT needing the
# place name (trade press often uses the project or plant name instead).
SITE_KEYWORDS = {
    "Doddridge County, West Virginia": ["Antero Resources", "Sherwood processing"],
    "Ritchie County, West Virginia": ["Antero Resources"],
    "Gulf of Mexico": ["Shenandoah field", "Argos platform", "CHOPS pipeline", "Poseidon pipeline", "SYNC pipeline"],
    "Tioga, North Dakota": ["Tioga Gas Plant", "Chevron Bakken"],
    "Williams County, North Dakota": ["Chevron Bakken"],
    "McKenzie County, North Dakota": ["Chevron Bakken"],
    "Reeves County, Texas": ["Waha", "Permian Highway Pipeline", "Gulf Coast Express"],
    "Eddy County, New Mexico": ["Kings Landing", "New Mexico Oil Conservation Division"],
    "Lea County, New Mexico": ["New Mexico Oil Conservation Division", "produced water rule"],
    "Cameron Parish, Louisiana": ["Calcasieu Pass", "CP2 LNG", "Sabine Pass LNG"],
    "Plaquemines Parish, Louisiana": ["Plaquemines LNG"],
    "San Patricio County, Texas": ["Corpus Christi Liquefaction", "Corpus Christi LNG"],
    "San Juan, Puerto Rico": ["PREPA", "Genera PR", "San Juan power plant", "Puerto Rico Energy Bureau"],
    "Altamira, Mexico": ["Fast LNG"],
}

# Issuer names co-searched WITH the place name (too generic to search alone).
TENANT_KEYWORDS = {
    "Doddridge County, West Virginia": ["Antero"],
    "Ritchie County, West Virginia": ["Antero"],
    "Gulf of Mexico": ["Genesis Energy"],
    "Tioga, North Dakota": ["Hess", "Chevron"],
    "Williams County, North Dakota": ["Hess", "Chevron"],
    "McKenzie County, North Dakota": ["Hess", "Chevron"],
    "Reeves County, Texas": ["Kinetik"],
    "Eddy County, New Mexico": ["Kinetik", "NGL Energy"],
    "Lea County, New Mexico": ["NGL Energy"],
    "Cameron Parish, Louisiana": ["Venture Global", "Cheniere"],
    "Plaquemines Parish, Louisiana": ["Venture Global"],
    "San Patricio County, Texas": ["Cheniere"],
    "San Juan, Puerto Rico": ["New Fortress"],
    "Altamira, Mexico": ["New Fortress"],
}

# Bare names that collide with other places: "Eddy County" (also ND),
# "Williams County" (also OH), "Tioga" (PA/NY), "San Juan" (many),
# "Altamira" (also Brazil), "Gulf of Mexico" (already the full phrase).
LOCATION_KEEP_FULL_PHRASE = {
    "Eddy County, New Mexico",
    "Williams County, North Dakota",
    "Tioga, North Dakota",
    "San Juan, Puerto Rico",
    "Altamira, Mexico",
    "Gulf of Mexico",
}

# The ungated bare-location search is OFF for every midstream location
# (cost decision, 2026-12-12). A live dry run found 15 of 37 candidates
# came from it, and every one was noise: high-school basketball, obituaries,
# parish election results, automated earthquake reports. Unlike a
# datacenter site, a midstream asset footprint is a whole county or parish,
# so its bare name mostly surfaces ordinary local life. The gated
# local/site/curated layers still cover every location. To turn it back on
# for one place, take it out of this set.
RAW_LOCATION_SEARCH_EXCLUDE = {
    loc for info in BONDS.values() for loc in info["locations"]
}

# Verified feeds (all returned 200 with items on 2026-12-12). Kept only when
# the item matches a BASE_LOCAL_TERMS/EXTRA_ANCHOR_TERMS anchor AND one of
# these specific terms.
CURATED_FEEDS = {
    "Doddridge County, West Virginia": [
        {"feed_url": "https://westvirginiawatch.com/feed/",
         "match_terms": ["antero", "doddridge", "ritchie county"]},
    ],
    "Tioga, North Dakota": [
        {"feed_url": "https://northdakotamonitor.com/feed/",
         "match_terms": ["hess", "chevron", "tioga", "bakken"]},
    ],
    "Eddy County, New Mexico": [
        {"feed_url": "https://sourcenm.com/feed/",
         "match_terms": ["kinetik", "ngl energy", "eddy county", "produced water", "oil conservation division"]},
    ],
    "Lea County, New Mexico": [
        {"feed_url": "https://sourcenm.com/feed/",
         "match_terms": ["ngl energy", "lea county", "produced water", "oil conservation division"]},
    ],
    "Cameron Parish, Louisiana": [
        {"feed_url": "https://lailluminator.com/feed/",
         "match_terms": ["venture global", "cheniere", "cameron parish", "calcasieu pass", "cp2", "sabine pass"]},
    ],
    "Plaquemines Parish, Louisiana": [
        {"feed_url": "https://lailluminator.com/feed/",
         "match_terms": ["venture global", "plaquemines"]},
    ],
}

# North Dakota PSC case search (method built and verified for the datacenter
# sector). Registered on one Bakken location only, so it runs once per hour.
PUC_ENTITY_NAMES = {
    "Tioga, North Dakota": ["Hess"],
}
PUC_DOCKET_SOURCES = {
    "Tioga, North Dakota": {
        "name": "North Dakota PSC — case search",
        "method": "nd_search",
        "url": "https://apps.psc.nd.gov/cases/pscasesearch",
    },
}

# No verified local-TV channels yet (see module docstring); this gate only
# matters once LOCAL_TV_CHANNELS has entries or YOUTUBE_API_KEY is set.
LOCAL_TV_CHANNELS = {}
VIDEO_ANCHOR_TERMS = [
    "pipeline", "lng", "gas plant", "compressor", "explosion", "leak", "spill",
    "flaring", "produced water", "terminal", "refinery fire",
]
YOUTUBE_SEARCH_SUFFIX = "pipeline LNG"


# ---------------------------------------------------------------------------
# Claude relevance rubric
# ---------------------------------------------------------------------------
RELEVANCE_SYSTEM_PROMPT = """You are a high-yield credit analyst screening news for a midstream energy bond monitoring system.

You will be given an issuer group (ticker(s) with notes/coupons, business description, key customers/contract cover, and credit notes; issuer name; asset location(s); whether this is a LOCAL/ASSET-level search or a CORPORATE-level search) and a list of candidate news articles that matched a keyword search. The keyword search is deliberately broad and produces a lot of noise: coincidental keyword overlaps, unrelated companies with similar names, commodity-market commentary, basin-wide trend pieces, and derivative commentary that isn't new reporting.

This feed generates two outputs from the same assessment: a STRICT digest (only genuinely material, primary, on-topic news) and a BROADER review digest (anything on-topic at all, for manual QC of whether the strict filter is too aggressive). Score each article on three SEPARATE, independent criteria:

1. "on_topic": Is this article actually about this specific issuer, its key customer(s) as they relate to this issuer's assets, or this issuer's specific assets/locations? NOT on_topic: an unrelated company with a similar name (e.g. a different "Global Partners", a different "Genesis", a non-energy "Kinetik"); commodity-price or macro pieces (oil/gas price moves, OPEC, Henry Hub/Waha commentary) that don't report an issuer-specific fact; basin-wide or industry trend pieces ("Permian gas takeaway is tight", "US LNG export boom", "midstream M&A heats up") that mention the issuer only as one example; and pieces where the location is just a reference or comparison for some other subject (e.g. a story about a Texas LNG project that cites Cameron Parish as precedent). Be strict and decisive: if the headline frames the story as being about an industry, a commodity, or a trend rather than a specific event involving this issuer or its assets, mark on_topic=false outright. This is the only bar for "is this worth a human's attention at all."

2. "market_moving": Is it plausibly credit-relevant for this issuer's debt?
- LOCAL/ASSET-level news gets a MODERATE bar. Count confirmed, asset-specific developments even if modest: an outage, fire, explosion, leak or rupture at the issuer's plant/pipeline/terminal; hurricane damage or shut-ins confirmed at its facilities; force majeure declarations; PHMSA corrective-action orders; permit denials, vacaturs or court remands (including FERC or DOE authorizations); state regulator actions on produced-water disposal or seismicity that restrict the issuer's wells; property-tax or local-government disputes affecting a named facility; litigation tied to a specific asset.
- CORPORATE-level news gets a HIGHER bar and needs a clear, stated mechanism tied to this issuer's cash flows or debt: a ratings action on the issuer or its notes; new issuance, refinancing, tender, redemption or a maturity/liquidity problem; distribution/dividend cuts or suspensions; M&A, asset sales, drop-downs or sponsor changes; a key customer's drilling-plan, volume, contract or credit change that plausibly moves this issuer's throughput or minimum-volume commitments (for example Antero Resources for AM, Chevron's Bakken program for HESM); arbitration or litigation outcomes with stated damages or contract consequences (for example Venture Global's SPA-customer arbitrations); guidance changes; covenant, default or restructuring signals. Earnings-day headlines that only restate expected results, ordinary "record volumes" PR without a guidance change, and executive/personnel news without a financial-control angle are market_moving=false.
- WIDELY-COVERED ISSUERS (Cheniere above all, and to a lesser degree Venture Global): ordinary equity-market coverage, analyst ratings, "stocks to watch" pieces, general LNG-demand stories and routine cargo/shipping updates are market_moving=false. Only mark true for something that moves THIS issuer's own credit: a ratings action, a financing event, a disclosed outage or force majeure, a regulatory or arbitration outcome with stated consequences, or a material SPA/contract gain or loss.
- WEATHER AND REGIONAL EVENTS: a hurricane, freeze or regional power outage is not market_moving just because the issuer has assets in the region. It needs a stated connection: the issuer's facility shut in, damaged, evacuated, or declaring force majeure. A storm forecast alone is not enough.
- MULTI-ASSET AND MULTI-ENTITY ISSUERS: several issuers have debt at more than one entity or assets in more than one place (Venture Global: the VGLNG holdco, Calcasieu Pass and Plaquemines; Cheniere: the parent, Cheniere Energy Partners and Sabine Pass Liquefaction; NFE: Puerto Rico, Brazil and Fast LNG). If an article concerns one specific facility or entity, say which one in the analysis. If it concerns a facility the issuer doesn't own, or a different company's project, it isn't on_topic.

3. "primary_incremental": Is this primary, incremental reporting (an actual new fact or development) rather than derivative commentary or a rehash? Mark false for: stock price-move and technical-analysis pieces; pieces attributing price moves to oil/gas prices or macro conditions without an issuer-specific fact; "stocks to watch" and dividend-yield listicles; opinion/recap/explainer pieces; aggregator or wire rehashes with no new information; sector-wide analysis using the issuer as an illustration; and sell-side rating or price-target actions.

EXPLICIT LABELS: a headline prefixed "Opinion", "Op-Ed", "Analysis:", "Commentary:" or similar means primary_incremental=false by default, unless it explicitly reports a specific new disclosed fact about this issuer.

ANALYTICAL FRAMING: headlines framed as questions or claims about significance ("Why X matters for Y", "What X means for Z", "Is X's distribution safe?", "X's debt pile keeps growing") default to primary_incremental=false unless the summary cites a specific new, dated disclosure.

STALE PRIMARY COVERAGE: watch for internal date cues ("filed Monday", "announced last week") showing the event happened noticeably earlier than the publish date. That is catch-up coverage: mark primary_incremental=false unless the article adds a genuinely new fact.

Be reasonably generous on "on_topic" (the low bar for the review digest) but strict and precise on "market_moving" and "primary_incremental" (those gate the main alert). When genuinely uncertain on "on_topic", lean inclusive; when uncertain on the other two, lean toward false.

CONFIDENCE CHECK: you only have the title and a short summary. If the specific fact you'd need to justify market_moving or primary_incremental isn't stated there, don't infer it. If your draft analysis uses words like "likely", "appears to", "plausibly", "probably", "may", "could be", or "requires full text review", you are guessing: change that verdict to false.

For each article, always include a brief one-sentence "analysis": if on_topic, market_moving and primary_incremental are all true, a credit-specific impact citing the ticker and the relevant notes or entity (e.g. "credit negative for VG's Plaquemines secured notes: force majeure at Plaquemines LNG cuts near-term cargo revenue at the issuing entity"). Otherwise, the criterion that failed and why (e.g. "off-topic: commodity price commentary with no issuer-specific fact", "on-topic but not market-moving: routine volume PR with no guidance change"). Never leave analysis empty.

Respond with ONLY a JSON array, no other text, no markdown code fences, one object per article in the same order given:
[{"index": 0, "on_topic": true, "market_moving": true, "primary_incremental": true, "analysis": "..."}, {"index": 1, "on_topic": true, "market_moving": false, "primary_incremental": true, "analysis": "..."}]"""
