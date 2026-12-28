# HY Datacenter News Monitor

Hourly news check across your tracked HY datacenter bonds — both
**corporate-level** news and **local/site-level** news (the specific
city/county where each deal's collateral sits). Runs as a Railway Cron Job.

## Sectors (added 2026-12-12)

One codebase, one sector per run. `SECTOR` picks which universe a run
monitors; everything about *what* is tracked lives in `sectors/<name>.py`,
and everything about *how* (fetching, dedup, Claude scoring, email, ledger)
is shared in `monitor.py`, so a fix lands in every sector at once.

| `SECTOR` | Config | Universe |
|---|---|---|
| `datacenter` (default) | `sectors/datacenter.py` | The HY datacenter bonds below |
| `midstream` | `sectors/midstream.py` | AM, FGPR, GEL, GLP, HESM, KNTK, LNG, NFE, NGL, VG |

**Running a second sector on Railway:** add a second cron service from the
same repo, set `SECTOR=midstream` plus its own `ALERT_EMAIL_TO` /
`REVIEW_EMAIL_TO`, and give it its own volume (or a distinct
`SEEN_FILE_PATH`). Non-default sectors get suffixed state files
(`seen_articles_midstream.json`, `credit_ledger_midstream.json`), so two
sectors can never mix dedup or ledger state even on a shared volume. The
datacenter sector keeps its original file names, so the existing service
needs no change.

**Adding a sector:** copy `sectors/midstream.py`, edit it, and set
`SECTOR=<name>`. `sectors/__init__.py` lists which names are required and
which are optional (with defaults), and fails loudly at startup if a
required one is missing.

**Midstream specifics:**
- "Locations" are asset footprints (counties/parishes for plants,
  terminals, gathering systems), not single collateral sites. FGPR and GLP
  are diffuse distribution businesses with no locations.
- Corporate searches for AM and HESM also pull in their sponsor-customers
  (Antero Resources; Chevron in the Bakken), since customer drilling news is
  often the real credit signal.
- Coupons and ratings in `BONDS` come from public sources as of 2026-12-12
  and are marked "verify". Replace them with the actual held lines.
- Not wired up yet: local-TV YouTube channels (none verified), and the
  FERC / DOE / PHMSA filing equivalents of the state PUC docket layer. The
  North Dakota PSC search is reused for Hess.

**Cost (midstream):** the scoring rubric is ~1.9k tokens against the
datacenter sector's ~4.2k, and it gets the same prompt caching and
batching. The ungated bare-location search is off for every midstream
location: a live dry run found it produced 15 of 37 candidates, all noise
(school sports, obituaries, election results, automated earthquake
reports). With it off, a cold-start run sent 15 candidates in 8 Claude
calls; steady-state hourly runs only score what's new. The same pass added
quote-page / 13F-holdings / earthquake-feed sources and headline patterns to
the shared free pre-filters, which also trims datacenter spend slightly.
Each sector's run log prints its own cost line, tagged with `sector=`.
Watch Resend's free tier (3,000 emails/month) if both services share one
Resend account.

## Why the local-news layer matters

Permitting, rezoning, tax abatement votes, substation/interconnection
delays, water-use disputes, and community opposition often show up in
local paper / county-commissioner-meeting coverage well before it hits
national outlets — and for site-specific project finance debt, that's
frequently the more decision-relevant signal.

## Tracked bonds

| Ticker | Issuing Entity | Parent | Site Location |
|---|---|---|---|
| APLD | Applied Digital - APLD ComputeCo LLC | Applied Digital | Ellendale, ND |
| PFORGE | Applied Digital - APLD ComputeCo 2 LLC | Applied Digital | Harwood, ND |
| ELNFOR | Applied Digital - APLD ComputeCo 3 LLC | Applied Digital | Ellendale, ND |
| CIFR | Cipher Digital - Cipher Compute LLC | Cipher Mining | Colorado City, TX |
| BLKPRL | Cipher Digital - Black Pearl ComputeCo LLC | Cipher Mining | Wink, TX |
| STNGRY | Cipher Digital - Stingray ComputCo LLC | Cipher Mining | Andrews, TX |
| CORZ | Core Scientific Inc (Core Scientific Finance LLC) | Core Scientific | Denton TX; Dalton GA; Muskogee OK; Marble NC; Austin TX |
| CRWV | CoreWeave Inc | CoreWeave | Various (41 datacenters — not geo-searched) |
| EDGCOM | Edged Compute LLC | Edged Compute | Atlanta, GA; Chicago, IL |
| GALAXY | Galaxy Helios Data Centers II LLC | Galaxy Digital | Dickens County, TX |
| MERIDI | Next Frontier/Fluidstack JV - Meridian Arc Holdco LLC | Next Frontier / Fluidstack JV | New Lebanon, Sullivan Cty, IN |
| ELKGVP | Prime Data Centers, LLC - Elk Grove Village Property LLC | Prime Data Centers | Elk Grove Village, IL |
| SECMOS | SB Energy - SE Cosmos, LLC | SB Energy | Austin, TX |
| TRACTC | Tract Capital/Fleet Data Centers - SV RNO Property Owner 1, LLC | Tract / Fleet Data Centers | Storey County, NV |
| TRACTD | Tract Capital/Fleet Data Centers - PR RNO Property Owner 1, LLC | Tract / Fleet Data Centers | Storey County, NV |
| WULF | TeraWulf - WULF Compute LLC | TeraWulf | Barker, NY |
| FLASHC | TeraWulf/Fluidstack JV - Flash Compute LLC | TeraWulf | Abernathy, TX |
| YNDRDC | Yondr Group - Yondr JK 1, LLC | Yondr Group | Loudoun County, VA |
| ZENARC | Zenith Arc LLC | Zenith Arc | Okmulgee, OK |
| CLSPRK | Cleanspark - CSDC Finance I LLC | CleanSpark | Sandersville, GA |
| DDRIVE | DDC 01 Propco LLC (Digital Drive) | Chirisa Technology Parks | Chesterfield, VA |
| RAYLAN | TeraWulf - Raylan Finance LLC (Justified Data Campus) | TeraWulf | Hawesville, KY |

To add/remove bonds or fix a location, edit the `BONDS` dict at the top of
`monitor.py`. `ZENARC` is a placeholder ticker (no real bond ticker is
known yet) and its tenant field is a best guess from public sources
(project website, city government page) rather than the offering memo —
see the comment on the `BONDS` entry before treating it as confirmed.

**CLSPRK/DDRIVE still have one open gap**: both were added 2026-10-02 from
a tracking-sheet screenshot plus public-source research (their tenant and
lease fields are not from the OM). DDRIVE's site was listed on the sheet
as "Chesterfield, VA (Loudoun Cty, VA)"; public sources (Chirisa's own
project listing, RichmondBizSense) only turned up Chesterfield County,
with no Loudoun County connection at all, and the user confirmed
2026-10-02 that Chesterfield is correct — that part is settled. Still
open: neither bond has a confirmed YouTube channel for its local-TV layer
yet (see `LOCAL_TV_CHANNELS` in `monitor.py`) — Sandersville's DMA (Macon
vs. Augusta) wasn't pinned down, so that layer is simply off for both
until someone confirms the right channel.

## How it works

Three layers of search, all feeding into a "Local / Site News" section:

1. **Corporate query** per unique parent company (12 unique). Tickers under
   the same parent (like Applied Digital's 3 bonds) share one query. A few
   parent labels are my own shorthand rather than real searchable names
   (e.g. "Tract / Fleet Data Centers"), so those use hand-tuned overrides
   (`CORPORATE_SEARCH_OVERRIDES`) pointed at the actual company name used
   in press coverage.
2. **Local query** per unique site location (19 unique), narrowed with
   keywords covering permitting/zoning, tax/fiscal, utility & power
   infrastructure, and litigation/regulatory disputes — the categories
   that tend to move HY credit views on site-specific project finance debt.
   Also folds in **tenant/hyperscaler and grid-interconnect terms**
   (`TENANT_KEYWORDS`) researched from the lease detail table — e.g.
   Wink/Andrews, TX (AWS tenant, ERCOT), Barker, NY (Core42/G42 + Fluidstack
   tenants, NYISO), Loudoun County, VA (Oracle tenant, PJM Dominion) — since
   tenant-specific and interconnection-queue coverage is often the most
   material site-level news but wouldn't otherwise surface from generic
   zoning/tax keywords alone.

   **Location phrase widening** (`_location_query_terms`,
   `LOCATION_KEEP_FULL_PHRASE`) — both this layer and the raw recall layer
   (#5 below) originally searched only the exact `"City, State"` string
   from `BONDS`/`SITE_KEYWORDS`, e.g. `"Okmulgee, Oklahoma"`. Real local
   coverage doesn't reliably write it that way: a real article
   ("Commissioners hear details behind denial of data center floodplain
   permit," Okmulgee Times, 2026-09-02, about ZENARC's own site) was
   missed entirely because it says "Okmulgee County" throughout and never
   once writes "Okmulgee, Oklahoma," so the exact-phrase query silently
   never matched it. Both layers now also search the bare place name on
   its own (`Okmulgee` in addition to `"Okmulgee, Oklahoma"`), which is a
   real precision/recall tradeoff — a bare town name can pick up more
   noise than the qualified phrase — so it's deliberately **not** applied
   to locations whose bare name collides with an unrelated well-known
   place (`LOCATION_KEEP_FULL_PHRASE`: currently Marble, NC and Andrews,
   TX, both real other things, so those two keep searching the full
   qualified phrase only).
3. **Site-specific terms** (`SITE_KEYWORDS`) — researched utility company
   names, project/campus nicknames, and county names per site (e.g.
   TeraWulf's Barker, NY site is publicly known as "Lake Mariner"; Dalton,
   GA is served by the city's own "Dalton Utilities"). Searched directly,
   without requiring the town name to co-occur, since a lot of trade-press
   coverage uses the project or utility name instead of the town.
4. **Curated feeds** (`CURATED_FEEDS`) — direct RSS polls of specific
   outlets known to cover a site closely (mostly state-level nonprofit
   newsrooms: North Dakota Monitor, Georgia Recorder, Oklahoma Voice, NC
   Newsline, Indiana Capital Chronicle, Virginia Mercury, Capitol News
   Illinois, Nevada Independent), filtered by keyword match. This is a
   higher-reliability supplement to Google News search, since smaller
   regional outlets can be slow to surface or rank low in search results —
   this is what originally caught an earlier NV Energy/Tract lawsuit
   story.

   **The anchor-term gate here used to be its own, narrower list** —
   `_CURATED_ANCHOR_TERMS` was hardcoded to just `["data center",
   "datacenter", "compute", "hyperscale"]`, separate from
   `BASE_LOCAL_TERMS`'s much broader set (zoning, permit, utility, grid,
   interconnection, dispute, floodplain, etc.) that `fetch_local_news`/
   `fetch_site_specific_news` already use. This silently dropped a real
   article: a Nevada Independent piece on NV Energy's Greenlink West
   transmission line being paused after a Yerington Paiute tribal
   burial-site dispute
   ([thenevadaindependent.com, 2026-10-20](https://thenevadaindependent.com/article/paiutes-protest-nv-energy-project-for-cutting-through-burial-sites-triggering-pause))
   — relevant background for TRACTC/TRACTD (Storey County's power-grid
   capacity), caught by the feed's own `"nv energy"` specific-term match,
   but still silently rejected because the article never says "data
   center" and the old anchor list required one of those 4 exact words
   regardless. Fixed 2026-10-22 by just having `_CURATED_ANCHOR_TERMS`
   reuse `BASE_LOCAL_TERMS` (+ compute/hyperscale) instead of maintaining
   a second, narrower list that could silently drift out of sync — this
   also closes the same gap for every OTHER curated feed (Okmulgee/
   ZENARC's included), not just Nevada's. No evidence of a specific
   missed Zenith Arc article was found when checked, but the same bug
   would have affected it identically if one exists.
5. **Raw, ungated recall search** — every other layer above requires
   co-occurrence with some anchor vocabulary (zoning, utility, lawsuit,
   etc.), which is good for precision but means a genuinely relevant
   article that just doesn't happen to use any of that vocabulary would
   never be found at all — a search-layer coverage gap that no amount of
   downstream filtering can fix. This layer searches only the bare
   location name (`fetch_raw_location_news`) or, for parents that
   actually trade publicly, the real equity ticker
   (`fetch_raw_ticker_news`, via `PUBLIC_TICKER_OVERRIDE` — note most of
   the "tickers" in `BONDS` are internal bond/SPV shorthand, not real
   stock symbols, so this only applies to APLD, CIFR, CORZ, CRWV, WULF,
   and Galaxy Digital's real ticker GLXY). This is deliberately noisier
   than the other layers; the extra noise is handled downstream by the
   same Claude assessment as everything else, so a genuine hit here can
   land in the main alert, not just the review digest — this layer isn't
   just diagnostic, it actively closes real coverage gaps.

   **Exception**: `RAW_LOCATION_SEARCH_EXCLUDE` skips this layer entirely
   for large/generic metro locations (currently Austin, TX; Chicago, IL;
   and, added 2026-10-02, Atlanta, GA) where a bare-name search returns
   enormous unrelated daily news volume (Tesla launch events, obituaries,
   local sports, everything) — exactly the flood the anchor-term gating
   on `fetch_local_news` exists to prevent. A batch large enough can
   overwhelm a single Claude call and previously triggered a fail-open
   that dumped dozens of irrelevant articles straight into the main
   alert; see the batching and fail-open fixes below for the
   general-purpose backstops, and this exclusion for removing the risk
   at the source for known-bad locations. Atlanta was added after a
   traffic audit found EDGCOM's Atlanta site running 13-58 "assessing
   local" candidates per hourly run (one run needed to split into
   multiple Claude calls just to fit) versus 1-4 for every other tracked
   location — Zoo Atlanta pandas, Falcons tailgate menus, metro crime
   blotter items, NWSL branding news, individual real-estate listings,
   none of it related to the site. The gated `fetch_local_news` (anchor
   terms + EDGCOM's tenants Alibaba/CoreWeave) and `fetch_site_specific_
   news` still cover Atlanta; only the ungated recall-backstop layer is
   skipped. If another tracked site ever moves into a similarly large
   metro, check its "assessing local" candidate count against the rest
   of the fleet the same way before assuming it needs the same fix —
   this list is for confirmed outliers, not a default for every city.

6. **State PUC/PSC docket filings** (`fetch_puc_dockets`, added
   2026-09-13) — a real interconnection/service-agreement filing at a
   state utility regulator often uses a DIFFERENT entity name than the
   bond's own issuing-entity name in `BONDS`: TRACTC's actual Nevada PUC
   filer is "Reno Power NR 1 LLC", not "...SV RNO Property Owner 1, LLC"
   (its bond-issuer name) or anything already in `SITE_KEYWORDS` — and a
   real filing under that name was missed entirely around 2026-09-05,
   since none of the layers above search a state PUC's own docket system
   at all.

   Most state docket-search systems are legacy ASP.NET WebForms apps that
   require simulating a form postback (`__doPostBack`/`__VIEWSTATE`) to
   actually run a search — not reachable with a plain HTTP request. Three
   states are now confirmed real, plain-HTTP-reachable exceptions, each
   verified hands-on (live browser automation, not guessed) rather than
   assumed from a static page read:

   - **Nevada PUCN** — its default docket-list page (no search needed)
     renders the full current "Active Electric Dockets" table
     server-side on a plain GET, so rather than simulate a search, this
     treats that whole page as one more recall net (same spirit as layer
     5 above) and text-matches tracked entity names (`PUC_ENTITY_NAMES`)
     against it directly — an entity name like "Reno Power NR 1 LLC" is
     specific enough to stand alone as a match, unlike
     `BASE_LOCAL_TERMS`'s generic words, so no separate anchor-term gate
     is needed. A match's "link" points at the docket page itself with a
     `#row-<hash>` fragment for stable-but-distinct dedup hashing, since
     a real per-docket detail page isn't directly linkable without
     simulating the site's own postback-based "View" action.
   - **North Dakota PSC** — confirmed to be a *plain HTML form POST*, not
     an ASP.NET postback (no VIEWSTATE/CSRF token needed), to
     `apps.psc.nd.gov/cases/pscasesearch` with an `entityName` field.
     Posting `entityName="Applied Digital"` — the parent name already in
     `BONDS`, no obscure subsidiary needed for this state — returned a
     real, current case: "PU-26-155 Applied Digital Backup Generation,"
     filed 2026.04.24. Case numbers look like `PU-26-155`; dates are
     `YYYY.MM.DD`. Since the real results table's raw HTML wasn't
     captured during verification, the response is flattened to text and
     split on case-number boundaries as a best-effort per-case chunk,
     same spirit as Nevada's row-matching.
   - **Georgia PSC** — found, by inspecting the live "FACTS Advanced
     Search" page's own network requests, a real underlying JSON API at
     `psc.ga.gov/facts-advanced-search/document-filings-service/` (no
     auth). Trial and error surfaced a sharp gotcha: every unused query
     parameter must be an **empty string**, not the literal text
     `"false"` — sending `"false"` silently returns
     `{"resultsCount": null, "resultsItems": null}` for *any* query,
     including ones with obvious real matches, which looks identical to
     "nothing found" unless you catch it. Querying `description="data
     center"` (company left empty, since Georgia Power alone files
     thousands of unrelated dockets a year) returned a real, current hit:
     a 2026-08-12 NRDC/SACE/Sierra Club joint letter on data center load
     growth, filed under docket **44280** — Georgia Power's "Large Load"
     tariff/contract docket. Unlike Nevada and North Dakota, Georgia's
     results are *not* further filtered by per-site keywords
     (`SITE_KEYWORDS`/`TENANT_KEYWORDS`): a state-level "Large Load"
     policy docket like 44280 is material to every tracked Georgia site
     whether or not it happens to name one specifically, so filtering
     harder here would silently drop exactly the filings this layer
     exists to catch.

   **The other 6 tracked states are still not implemented** — checked
   directly (not guessed) as of 2026-09-13, each still genuinely blocked
   rather than just unexamined: Texas (PUCT Interchange) has confirmed
   GET-parameterized lookups by known docket/control number plus a
   separate "Daily Filing Search" page that may or may not work like
   Nevada's discovery list, but WebFetch attempts on it were blocked and
   it hasn't yet been retried via live browser automation; ERCOT's own
   site (checked directly, not just guessed — its `/news` page and
   `/services/rq/large-load-integration` page) turned out to be a
   landing-page hub with no feed, no downloadable queue data, and no
   per-project large-load interconnection list — a dead end for now, not
   a build target. Indiana (IURC) has confirmed real weekly-filings PDFs
   at predictable URLs with a real, parseable row format, but IURC
   dockets are filed under the utility (Duke Energy Indiana / Hoosier
   Energy), not the data center project itself, and no confirmed
   project/tenant entity name has turned up yet to search for. Oklahoma
   (OCC) and New York (DPS/DMM) confirmed need a postback or an
   already-known case number (would need a headless browser). North
   Carolina Utilities Commission and Virginia SCC were blocked on every
   WebFetch attempt so far and haven't yet been retried via live browser
   automation. A wrong guess here is worse than no coverage at all — a
   scraper quietly returning zero results every run because the
   URL/structure is wrong is indistinguishable from "nothing new," a
   false sense of coverage rather than an honest gap.

   Also unconfirmed: **TRACTD's own PUC entity name.** It's the sibling
   Storey County bond at the same site as TRACTC, and almost certainly
   files under its own distinct name too (plausibly a "Reno Power NR
   \<n\>" sibling to TRACTC's) — but I couldn't confirm the actual name
   well enough to add it to `PUC_ENTITY_NAMES` without guessing. Worth
   checking the TRACTD OM's interconnection agreement, or the NV PUC
   active-dockets list directly for other "Reno Power" filers.

   A confirmed docket match is routed into the exact same main-alert-eligible
   pipeline as an article — a real regulatory filing is, if anything, a
   MORE primary and credible source than ordinary press coverage.

7. **Relevance + impact analysis (Claude)** — the six layers above are a
   recall tool, not a precision tool: keyword matches produce real noise
   (a "lawsuit" keyword can just as easily hit a generic legal-blog
   explainer about crypto disclosure law as an actual lawsuit against a
   tenant). Every batch of keyword-matched candidates for a bond/location
   group is sent to Claude, which scores each article on three
   *independent* criteria rather than one combined yes/no:
   - `on_topic` — is this actually about this specific issuer/site, not a
     coincidental keyword overlap or unrelated company? This also excludes
     an article whose real subject is a *different* company/city/state
     that merely name-checks this issuer's site as a comparison or
     cautionary example for that other subject's situation — e.g. a
     Baltimore Sun piece on Maryland's own data-center policy debate that
     cites Loudoun County, VA as "a warning" was marked on-topic and
     market-moving for YNDRDC on 2026-09-06 even though nothing was
     actually reported about the Loudoun site itself. The location has to
     be where something is happening, not backdrop for someone else's
     story.
   - `market_moving` — is it plausibly credit-relevant for this bond?
     Local/site-level news (permitting, zoning, utility disputes,
     litigation tied to the site) is held to a moderate bar, since it's
     often the earliest and most important signal for this kind of debt.
     Corporate-level news (financing, valuation milestones, general PR)
     is held to a higher bar — it needs a stated mechanism tying it to
     this bond's actual economics, not just a headline number. **This
     check also verifies the article is actually about the right
     physical site**: some sponsors (TeraWulf, Applied Digital, Cipher
     Mining) run multiple separate project-finance bonds secured by
     different sites, and a corporate-level news search can surface a
     story about an untracked sibling site under the same parent — e.g.
     a "TeraWulf" search once returned a story about a Hancock County,
     KY project, which was neither WULF's Barker, NY site nor FLASHC's
     Abernathy, TX site (that site has since been added as RAYLAN). Each ticker's actual site location (from
     `BONDS`) is included in the prompt precisely so Claude can catch
     this and mark it not market-moving for that specific bond's
     collateral, rather than assuming any news about the parent company
     applies to every bond it sponsors.
   - `primary_incremental` — is this original reporting of a new fact,
     not derivative commentary (stock technical-analysis, "why X stock
     moved today" pieces) or a rehash/recap of already-reported facts?

   **Metro-wide general development/civic/real-estate news** (added
   2026-10-02) — for a site in a large metro, being in the same city isn't
   enough for `on_topic`. A traffic audit of EDGCOM's Atlanta site found
   Claude marking a Beltline trail segment completion, a public-art
   monument installation, and an unrelated $10M+ residential estate sale
   as both on-topic and market-moving, reasoned through language like
   "relevant to the site's competitive/collateral context" — vague enough
   to justify almost any story set somewhere in the same large city. All
   three were correctly caught by the cross-model veto below before
   reaching the main alert, but that's a second line of defense catching
   a first-line miss, not something to rely on alone. The prompt now
   calls this out explicitly: for a large-metro site, `on_topic` requires
   the article's actual subject to be the site, the tenant, or a body
   with direct authority over the site's own permitting/utility/zoning
   case — not a general-interest story that merely happens to occur in
   the same metro, however finance-sounding the connecting language
   reads ("context," "environment," "landscape," "signals activity"
   without naming an actual mechanism is treated the same as a hedge word
   under the existing confidence-check rule).

   **Confidence check on all three criteria** — Claude only sees a title
   and a short summary, not the full article, and real traffic showed it
   would sometimes construct a plausible-sounding story from a bare
   headline and mark it relevant "with a caveat" rather than admitting it
   didn't actually know: e.g. "CoreWeave's Debt Mountain Is Growing Faster
   Than Its Revenue" (an editorializing financial-blog headline) and "Why
   data centre opposition could matter more to Anthropic's IPO than
   copyright lawsuits" (an analytical-framing headline) both reached the
   main alert with analysis text that hedged ("likely", "plausible
   indirect signal") rather than citing a stated fact. The prompt now
   treats hedge words in Claude's *own* draft reasoning as the signal that
   it's guessing rather than reading a stated fact, and instructs it to
   flip to `false` in that case instead of keeping a caveated `true`.

   **Two emails come out of this**: the main alert requires all three
   criteria (`strict_relevant`), and a second **review digest** requires
   only `on_topic` — so anything that was at least genuinely about a
   tracked issuer/site, but got excluded from the main alert for not
   being material or not being primary reporting, shows up there instead
   with a note on which criterion it failed. This is a QC tool for
   tuning the filter itself: if something in the review digest looks
   like it should have been in the main alert, that's a signal to adjust
   the prompt. The main alert goes to `ALERT_EMAIL_TO`; the review digest
   goes to `REVIEW_EMAIL_TO` (defaults to just the first `ALERT_EMAIL_TO`
   address, not the whole distribution).

   For every candidate — kept, reviewed, or fully rejected — the full
   verdict and reason gets printed to the Railway deploy logs, so a
   quiet run (no email at all) can be audited directly: did the keyword
   search find nothing, or did Claude reject something that shouldn't
   have been rejected?

   If the Claude call fails for any reason, that group's candidates are
   routed to the review digest only — never the main alert — logged as a
   warning rather than silently dropping the whole run's alerts (see the
   fail-open note further down for why the main alert specifically is
   protected from this).

8. **Cross-model disagreement report and veto (optional)** — disabled by
   default as of 2026-10-21 (see the "API cost" section below for why).
   When enabled, if `XAI_API_KEY` and/or `OPENAI_API_KEY` are set, every
   candidate batch that Claude assesses is also sent to Grok and/or GPT
   using the identical prompt and schema
   (`cross_model_disagreement_report`).

   **This is no longer purely diagnostic.** When BOTH Grok and GPT are
   configured and BOTH independently disagree with a Claude "relevant"
   call (both say not relevant while Claude says relevant), that article
   is automatically downgraded out of the main alert into the review
   digest instead — a single dissenting model never overrides Claude,
   only a genuine 2-of-3 supermajority does. This is evidence-based, not
   theoretical: in one day's real traffic, every single case where both
   other models disagreed with Claude in the same direction turned out
   to be a real false positive that had already reached the full
   distribution (opinion-labeled pieces, "Why X could matter" framing,
   general industry deep-dives, sector-trend pieces) — see the commit
   history around Sep 2026 for the specific examples. If only one or
   neither of `XAI_API_KEY`/`OPENAI_API_KEY` is set, nothing is ever
   vetoed — the report stays purely diagnostic in that case, same as
   before.

   Every article where at least one other model's call differed from
   Claude's — vetoed or not — shows up in a third email, recipients set
   via `CROSS_MODEL_REPORT_EMAIL_TO` (defaults to `REVIEW_EMAIL_TO`),
   only sent when there's at least one actual disagreement, with vetoed
   items clearly tagged. Leave both keys unset, OR leave
   `CROSS_MODEL_CHECK_ENABLED` at its default `false`, to skip this
   feature entirely — nothing else about the pipeline changes.

   **Why a separate enable flag instead of just the two API keys**: as of
   2026-10-21, `XAI_API_KEY`/`OPENAI_API_KEY` stay configured in
   production (so the credentials and code are ready to go), but
   `CROSS_MODEL_CHECK_ENABLED` defaults to `false` — meaning the keys
   being set no longer by itself triggers the extra Grok+GPT calls. See
   "API cost" below for why this was turned off and how to turn it back
   on.

   Grok/GPT calls retry once after a 5s pause on a `429` (rate limit or
   quota) before giving up — new API accounts on OpenAI in particular
   often sit on a very low default rate-limit tier, or return 429 simply
   because no payment method is on file yet (check
   platform.openai.com/settings/organization/limits and billing if this
   keeps happening). If a call still fails after the retry, that
   provider's opinion is excluded from the comparison (and from veto
   eligibility) for that article entirely — it's never treated as an
   implicit "not relevant" verdict, which would otherwise risk
   manufacturing a false disagreement, false agreement, or false veto
   against Claude's real assessment.

   OpenAI's GPT-5 family (and the older o1/o3 reasoning models) reject
   the legacy `max_tokens` parameter outright with a `400 Bad Request`
   and require `max_completion_tokens` instead; Grok still accepts
   `max_tokens`. `_call_grok`/`_call_gpt` each pass the correct one for
   their provider. If `OPENAI_MODEL` is ever changed to a different
   model family, double-check which parameter it expects. Error messages
   from either provider now include the actual response body (not just
   the bare HTTP status), since that's usually where the real cause is
   named explicitly — this specific bug was only diagnosable by reading
   OpenAI's error text ("Unsupported parameter: 'max_tokens'...").

   `_call_claude` (the primary provider, not just the cross-model
   comparison) got the same body-capture treatment on 2026-09-29, after
   an incident where every relevance check failed open for about 9
   hours (2026-09-28, roughly 12:00-21:00 UTC) with logs showing only
   `400 Client Error: Bad Request for url: ...` and no way to tell why —
   `resp.raise_for_status()`'s default exception text doesn't include
   the response body, so the actual reason Anthropic rejected the
   request was never visible. The root cause of that specific incident
   was never conclusively identified (a live test call made ~4 hours
   after the failures stopped succeeded normally against the same key
   and model, so whatever it was had already resolved by the time it
   could be reproduced — credit balance and model/API-version
   deprecation were checked and ruled out). If `(unassessed — Claude
   call failed...)` shows up in the review digest again, check the
   Railway deploy logs for that run: the `[warn] Claude relevance check
   failed for ...` line will now include `— response body: ...` with
   Anthropic's actual error message.

## API cost (cost-reduction pass, 2026-10-21)

The bond count has grown over time and the monthly bill got noticed as too
high. Four changes went in together; the first two are free/safe and
always on, the other two were explicit trade-offs the user chose.

**1. Prompt caching (`_call_claude`'s `cache_control`, no behavior
change).** `_RELEVANCE_SYSTEM_PROMPT` (~3.7-4.3k tokens by rough estimate)
is identical on every single call this script makes — only the per-call
user prompt (bond detail + candidate articles) actually varies. It's now
marked as an Anthropic ephemeral cache breakpoint, so every call after the
first one in a ~5-minute window pays 10% of the normal input rate for
that block instead of the full rate — and since one run makes one call
per bond group with fresh candidates, back to back, that covers most
calls in a typical run. This only actually activates once the system
prompt clears the *configured model's own* minimum-cacheable-prompt-
length floor (see point 3) — if it doesn't, this is a safe no-op, not a
regression: no error, `cache_write_tokens`/`cache_read_tokens` in the
per-run cost log (below) just stay 0.

**2. Bigger batches (`MAX_CANDIDATES_PER_CLAUDE_CALL`, 25 → 40, no
behavior change).** The system prompt above is a fixed cost paid on
*every* call regardless of batch size — splitting one 40-candidate group
into two 20-candidate calls pays for it twice. Larger batches mean fewer
calls on any group that sees double-digit candidate volume, with no
change to how any individual candidate gets judged. `max_tokens` at the
relevance-check call site went from 4096 → 8000 to match, with extra
headroom for point 3's thinking tokens.

**3. Switched `ANTHROPIC_MODEL` default from `claude-haiku-4-5-20251001`
to `claude-haiku-5-5` (user-approved — this is a different model making
the actual relevant/not-relevant calls on real credit news).** Per
Anthropic's own pricing page as of 2026-10-21: Haiku 5.5 is $0.10/$0.50
per M tokens (in/out) vs. Haiku 4.5's $1.00/$5.00 — a 10x lower base
rate, offset by Haiku 5.5 needing roughly 30% more tokens to express the
same text, for a net ~7-8x reduction. It also has a 512-token minimum-
cacheable-prompt-length floor vs. Haiku 4.5's 4,096 — comfortably
clearing it with this script's system prompt, where Haiku 4.5 was right
on the edge and may not have been caching at all.

Haiku 5.5 runs adaptive "thinking" on by default even when the request
doesn't ask for it, and thinking tokens count as billed *output* tokens
(the pricier side of the rate card) even though the response's visible
`thinking` block is empty by default (summary-only). `_call_claude` now
sends `"thinking": {"type": "adaptive"}` and `"output_config": {"effort":
"low"}` for any model in `_EFFORT_CAPABLE_MODELS` — this task (score a
title/summary against 3 booleans, write one justifying sentence) doesn't
need heavy reasoning, and at low effort the model can skip thinking
entirely on simple requests. These two fields are **only** sent when
`ANTHROPIC_MODEL` is in `_EFFORT_CAPABLE_MODELS` (Haiku 4.5 isn't on that
list and is expected to 400 if sent them) — so overriding `ANTHROPIC_MODEL`
back to an older model via the Railway env var, without a matching code
change, degrades gracefully instead of breaking every relevance check.

Haiku 5.5 also has a few other breaking changes versus 4.5 (no legacy
`thinking.budget_tokens`, no `temperature`/`top_p`/`top_k`, no assistant
message prefill, a `stop_reason: "refusal"` with no server-side fallback)
— none of them affect this script, since it never used any of those
(single-shot call, no multi-turn prefill, no sampling params). The
`refusal` case is now logged explicitly in `_call_claude` if it ever
happens, rather than just looking like a generic JSON-parse failure in
the logs.

**4. Disabled the cross-model veto by default
(`CROSS_MODEL_CHECK_ENABLED`, user-chosen trade-off).** With both
`XAI_API_KEY` and `OPENAI_API_KEY` configured, every single candidate
batch was being sent to Claude AND Grok AND GPT — tripling LLM call
volume for the QC feature described in point 8 above, on top of being
whatever's left as the biggest cost driver once points 1-3 land (Grok and
GPT's own per-token rates aren't touched by any of this — $0.20/$0.50 for
Grok 4.1 Fast, $0.25/$2.00 for GPT-5-mini, both verified against their
own pricing pages as of 2026-10-21). The credentials and all the Grok/GPT
call code are left fully in place; `CROSS_MODEL_CHECK_ENABLED=true` in
Railway's variables re-enables the veto with no code change or redeploy.

**Checking the real numbers**: every run already logs per-provider token
counts and an estimated cost at the end (`_usage_totals`/`_MODEL_PRICING`
in `monitor.py`) — this now also breaks out `cache_write_tokens`/
`cache_read_tokens` specifically for Anthropic, so a Railway log line
like `anthropic usage this run: 14 call(s), 1,200 input tok + 900 output
tok, 3,900 cache-write tok + 46,800 cache-read tok (≈$0.00705 of the
total) ≈ $0.01250` is the actual, verifiable answer to "is caching doing
anything" — not a guess. All per-token prices above were checked against
each provider's own pricing documentation on 2026-10-21; re-verify them
periodically, same as the existing code comments already ask.

## CoreWeave noise (2026-10-22)

The CRWV bond (CoreWeave Inc's own 9.00% unsecured notes — `locations: []`,
"41 datacenters, too diffuse to search geographically," per its `BONDS`
entry) was generating a high volume of candidates — "way too many links,"
per the user — almost none of it genuinely new information. The reason:
CoreWeave is one of the most heavily-covered public names in the sector
right now, so both of its corporate-level search layers were running
completely ungated: `fetch_corporate_news` defaulted to a bare `"CoreWeave"`
search (same treatment every other parent gets) and `fetch_raw_ticker_news`
additionally ran a bare `"CRWV"` search on top of that — two unfiltered
nets over a name that generates equity-analyst notes, stock-move
commentary, and hyperscaler-deal chatter by the dozens, daily.

This is a deliberate precision/recall trade, not a bug fix — unlike a
private-issuer parent (where the broad default is the right call, since
there's genuinely no other source of signal), CoreWeave's ordinary
coverage is already exhaustive, so a broad net here mostly just costs API
calls (see "API cost" above) without adding recall that matters. Two
changes:

- **`CORPORATE_SEARCH_OVERRIDES["CoreWeave"]`** now requires a
  credit-specific term alongside "CoreWeave" — ratings actions, default/
  covenant/restructuring/bankruptcy language, SEC filing references
  (10-Q/10-K/8-K), litigation naming the entity, or financing-
  vehicle/SPV language — instead of the bare-name default every other
  parent gets.
- **`RAW_TICKER_SEARCH_EXCLUDE`** (new, mirrors `RAW_LOCATION_SEARCH_EXCLUDE`)
  skips `fetch_raw_ticker_news` entirely for CoreWeave — the override
  above already covers the "is this actually new/credit-specific"
  question; a second, fully ungated backstop on the ticker symbol would
  just reopen the same hole from a different angle.

A new system-prompt paragraph ("WIDELY-COVERED PUBLIC ISSUER/TENANT —
HEIGHTENED BAR") backs this up on the judgment side too, for whatever
still gets through: ordinary equity coverage, hyperscaler-deal
announcements without a stated mechanism tied to this specific
instrument, funding-round PR, and personnel news are all `market_moving
=false` now for a heavily-covered public name, even under the CORPORATE
"higher bar" that already existed — only a ratings action, default/
covenant/restructuring signal, entity-specific litigation, a genuinely
new SEC disclosure, or a stated change to a material counterparty
relationship clears the bar. This is written to generalize beyond
CoreWeave specifically (any future heavily-covered public issuer/tenant
gets the same treatment), though CoreWeave is the concrete, named example
it was written from.

**What this gives up**: a CoreWeave-specific development that's
genuinely credit-relevant but described without any of the override's
listed terms (e.g. a brand-new kind of disclosure nobody's thought to
word that way yet) could now be missed where the old bare-name search
would have caught it. Given how exhaustively covered this name already
is elsewhere, and that this was an explicit, informed trade-off rather
than an oversight, that's an accepted cost — revisit
`CORPORATE_SEARCH_OVERRIDES["CoreWeave"]`'s term list if a real miss like
that turns up.

## Cost-reduction pass #2: the junk-headline pre-filter (2026-10-22)

`_JUNK_HEADLINE_PATTERNS`/`_junk_headline_reason` (see item 7 above)
already caught mechanically-detectable non-primary headline shapes
(opinion labels, sell-side rating actions) BEFORE spending an LLM call —
same safety profile as everything else here: a pattern match routes to
the review digest (`broad_relevant=True`), never the main alert, and
never silently drops anything, so a wrong match is a human-visible
"huh, that shouldn't have been filtered" in the review digest rather than
a disappearing article.

Two gaps in that list were the most common shape of noise CoreWeave (and
the other 6 public-ticker parents — `CRWV`, `CLSK`, `WULF`, `CORZ`,
`APLD`, `CIFR`, `GLXY`, see `PUBLIC_TICKER_OVERRIDE`) generates via their
own unanchored corporate/ticker searches:

- **Plain declarative stock-price-move headlines** ("CoreWeave stock
  jumps 5% after earnings," "Shares of CleanSpark surge following...").
  The existing pattern only caught the question-framed version ("Why is
  CoreWeave stock down today?") — a flat statement never matched it,
  even though it's the exact same non-primary, price-reaction content
  the question-framed rule already exists to catch.
- **Verb-first sell-side price-target language** ("Analyst Raises
  CoreWeave Price Target to $150"). The existing pattern only matched
  "price target raised/cut/..." word order; real headlines just as often
  put the verb first.
- **"Stocks to watch" listicles** — named explicitly in the system
  prompt's own criterion 3 as a non-primary pattern, but never added to
  the mechanical pre-filter list.

This is free (a regex check costs nothing, unlike an LLM call) and
applies project-wide to every public-ticker parent at once, not just
CoreWeave — a second, complementary lever to the CoreWeave-specific
search tightening above, catching the same kind of noise for whichever
of the other 6 tickers generates it too.

**Worth considering next, not yet done**: the same `CORPORATE_SEARCH_
OVERRIDES` treatment CoreWeave got (requiring a credit-specific term
instead of a bare company-name default) could apply to some of the other
6 public tickers — but how heavily-covered each one actually is varies a
lot (CoreWeave's media volume isn't comparable to, say, Cipher Mining's),
so this is a per-name precision/recall call rather than a blanket one,
worth doing only for whichever of them turn out to generate real noise
once there's log evidence to look at, not pre-emptively. Also worth
knowing: Anthropic's Batch API gives a 50% discount on both input and
output tokens, but doesn't guarantee fast turnaround (no SLA beyond
"within 24h") — not a fit for an hourly, timeliness-driven alert system,
so this wasn't pursued here.

## Cost-reduction pass #3: capping the context blocks (2026-10-22)

Prompted by a follow-up question about reducing API *calls* specifically.
Worth being precise about the actual billing mechanics first: Anthropic
(and Grok/GPT) bill purely by token count — there's no flat per-request
fee — so "fewer calls" only saves money to the extent it removes
duplicate/redundant TOKENS, not just by shrinking a request count on an
invoice. That reframing is what led to this fix, which is a real,
unbounded, growing token source that call-count alone wouldn't have
caught:

`_recent_alerted_context` (21-day "already sent" titles) and
`_ledger_recorded_context` (365-day "on record" titles — see
`LEDGER_CONTEXT_LOOKBACK_DAYS`) were both bounded only by AGE, not COUNT.
For a genuinely newsy bond group, the ledger's year-long window in
particular could accumulate dozens to hundreds of entries over the life
of the project — and unlike the system prompt, this context block lives
in the per-call `user_prompt`, which is NOT cacheable (it's different on
every call), so every single one of those titles is full-base-rate input
tokens, paid again on literally every relevance check for that group,
forever, growing without bound as the project ages. Capped both to the
`CONTEXT_TITLES_MAX` (25) most recent entries — sorted newest-first
before truncating, since a recent near-duplicate is far more likely to
be what a new candidate is re-reporting than something from 300 days
ago. This is still a new-ish problem (the ledger only started
accumulating history on 2026-10-02), but it would have become a real,
silently-growing cost center within a few months if left uncapped.

**On "bunching calls together"**: given there's no per-call fee, merging
the separate per-parent/per-location relevance-check calls into fewer,
larger ones mainly saves the (now-cheap, cached) system-prompt re-read
per extra call and a little fixed JSON-response overhead — real, but
small compared to the model switch, caching, and cross-model changes
already shipped. It's a legitimate idea and implementable (the prompt's
`_bond_detail_lines` already supports multiple tickers in one call), but
the context-cap fix above was the actual concrete, uncapped-growth
problem hiding behind the "calls" framing — worth confirming the
already-shipped model/caching/cross-model changes have actually shown up
in a bill yet before taking on a bigger restructure for what's likely a
smaller marginal win.

9. **YouTube — local TV + video search (added 2026-09-09, promoted to the
   main alert 2026-09-16)** — two more candidate sources, local-site-level
   only (not corporate; see below for why), feeding the exact same Claude
   relevance scoring as everything above — and, as of 2026-09-16, the exact
   same destination too. A `strict_relevant` video is just as eligible for
   the main alert as a `strict_relevant` article; see "Video in the main
   alert" further down for what changed and why.

   - **Local TV station RSS** (`LOCAL_TV_CHANNELS`, `fetch_youtube_
     channel_uploads`) — free, keyless, no quota: every location maps to
     the actual media market (DMA) that covers it (most of these are
     small towns with no TV station of their own — e.g. Wink and Andrews,
     TX are both covered by Midland-Odessa's KWES, not a station of their
     own), and each station's `https://www.youtube.com/feeds/videos.xml?
     channel_id=...` feed is polled directly. Because a station uploads
     dozens of unrelated segments a day (weather, sports, crime), this
     requires BOTH a data-center anchor term AND a specific identifier
     (the site's own name/widened phrase, or one of its `SITE_KEYWORDS`/
     `TENANT_KEYWORDS`) before a video is even considered a candidate —
     the same anchor+specific gating `fetch_curated_entries` already uses
     for curated RSS feeds, deliberately stricter than `fetch_local_news`'s
     looser term-matching against a targeted search query.
   - **YouTube keyword search** (`fetch_youtube_search`, gated behind
     `YOUTUBE_API_KEY`) — the recall backstop for videos from channels
     that aren't curated (independent finance/tech YouTubers, a company's
     own channel). Uses the paid-quota `search.list` endpoint: 100 quota
     units/call against a 10,000-unit/day free allowance. Exceeding the
     real quota just returns `403 quotaExceeded` (no billing kicks in —
     this API has no pay-per-overage tier), but that would also break any
     other use of the same API key that day, so this self-limits against
     a lower, persisted daily budget instead (`YOUTUBE_DAILY_QUOTA_BUDGET`,
     default 9000, tracked in `youtube_quota.json`). At 19 tracked
     locations × 100 units, one full pass already costs 1,900 units, so
     this can't run every single hourly cycle at full coverage — each run
     rotates its starting location by UTC hour (`_rotate`) so a budget
     cutoff doesn't always starve the same locations run after run.

   Deliberately **local-only, not corporate**: this project's own thesis
   (see the top of this file) is that site-level news is the more
   decision-relevant signal, and quota is scarce enough that spending it
   on 12 more corporate queries would roughly double the burn for a
   category this repo already treats as the lower-priority one everywhere
   else in the pipeline.

   **Known gap**: New Lebanon, Sullivan County, IN sits in the Terre
   Haute, IN market (WTHI/WTWO) — neither station had a YouTube channel I
   could confirm a real channel ID for at the time this was built. Left
   empty in `LOCAL_TV_CHANNELS` rather than guessing.

   **X/Twitter was deliberately not added.** As of Sep 2026, X no longer
   has a free tier that supports keyword search, and Nitter (the
   open-source scraping workaround) was shut down by a legal
   cease-and-desist in Aug 2026 — there's currently no free or reliably
   legal way to monitor arbitrary accounts by keyword. The cheapest real
   path is X's pay-per-use API access, which has no flat monthly floor
   but scales with read volume (realistically $50–$500+/month for
   meaningful continuous monitoring). Revisit if that's worth the ongoing
   cost.

## Video in the main alert

Video candidates (both YouTube layers above) go through the identical
three-criteria Claude relevance check every article gets — same prompt,
same bar, same cross-model disagreement/veto check if configured — and,
as of 2026-09-16, the identical destination too: a `strict_relevant`
video lands in the main alert's "Local / Site News" section for that
location, right alongside any article hits, formatted exactly the same
way (title, source, date, Claude's impact analysis).

This is a reversal of the original design, which routed every video
candidate to a separate, lower-trust digest that never reached the main
alert regardless of score. That digest (`build_social_email`,
`SOCIAL_EMAIL_TO`, the `_log_and_route_social` routing function) has been
removed — video is now treated as a first-class source on equal footing
with wire/outlet news, same scoring bar and all. An `on_topic` video that
doesn't clear the full `strict_relevant` bar still lands in the ordinary
`REVIEW_EMAIL_TO` QC digest, same as an on-topic-but-not-material article
would.

A video that clears the ledger's own bar (`on_topic AND
primary_incremental`) is recorded there tagged `"medium": "video"`
alongside the article-sourced `"medium": "article"` entries — a real
confirmed development belongs in the site/credit history regardless of
which medium reported it first; `medium` is now purely a provenance tag; the
main-alert bar itself is medium-agnostic. A video's own relevance check is
still told about anything already sent in the main alert for that same
location, so a TV segment simply covering an already-alerted story
correctly scores `primary_incremental: false` as a rehash, same as a
rehash article would — and now that video's `strict_relevant` value is
recorded for real (no longer forced to `false`), that dedup context stays
accurate whether the earlier alert came from an article or a video.

All layers above (news, video, and the Nevada PUC docket scrape alike) are
free and keyless (Google News RSS, direct outlet RSS, YouTube channel RSS,
a plain HTTP GET for the PUC docket page) and only YouTube's search layer
touches a paid-quota API at all.
Every article/video's link is hashed and checked against a persisted
`seen_articles.json` state file, so re-runs only alert on genuinely new
stories. Old entries are trimmed after 14 days. Emails a single digest per
type per run, split into "Corporate News" and "Local / Site News" sections
within the main and review emails, via the Resend API — only sent if
there's something new for that email type.

## Credit / site ledger (`credit_ledger.json`)

`seen_articles.json` is a dedup cache, not a history — it only has to
remember enough to answer "have we already alerted on this?", so entries
are pruned after `MAX_SEEN_AGE_DAYS` (14 days) on purpose. That leaves no
persistent answer to "what's actually happened at Barker, NY?" or "what's
this quarter looked like for CIFR?" — the ledger exists to answer exactly
that, and is never trimmed.

Every run, any candidate that clears **on_topic AND primary_incremental**
— a confirmed, new, on-topic fact, regardless of whether `market_moving`
also passed — gets appended to `credit_ledger.json` (same directory as
`SEEN_FILE_PATH`; override with `LEDGER_FILE_PATH` if you want it
elsewhere). That's deliberately a lower bar than the main alert
(`strict_relevant`, which also requires `market_moving`): the ledger is
meant to be audited periodically by a human, not to gate an inbox, so it's
better to over-include real, confirmed developments — even ones judged
not material enough to interrupt anyone's day — than to end up with the
same 14-day amnesia as the dedup file.

Two top-level buckets, matching the local/corporate split used everywhere
else in this pipeline:
- `by_location` — keyed by the exact location strings in `BONDS`/
  `LOCATION_GROUPS`. This is the primary axis: local/site news is where
  the earliest, most decision-relevant signal for this kind of debt tends
  to show up (see "Why the local-news layer matters" above), so this is
  the one to read first when auditing a specific site/municipality.
- `by_parent` — keyed by parent company name (`PARENT_GROUPS`), for
  corporate-context events, which usually aren't about one physical site.

Each event records: `hash` (same article hash as `seen_articles.json`, for
idempotency across re-runs), `date`, `recorded_at`, `title`, `link`,
`source`, `tickers`, `context_type`, `market_moving`,
`reached_main_alert` (whether it also cleared `strict_relevant`), and
`analysis`. A [Site & Credit Ledger dashboard](https://claude.ai/code/artifact/29be2b7c-fa13-4f9b-8b87-cc9cbd2157f1)
renders this as a browsable timeline by site and by credit — it's a
snapshot seeded from alert history, not a live feed off the Railway
volume yet (see "Next steps" below), so ask for a refresh with the
current `credit_ledger.json` when you want it brought up to date.

**Quality controls:**
- **Anchor-term requirement** — site-specific and curated-feed matches
  require a data-center/energy anchor term (`data center`, `datacenter`,
  `compute`, `hyperscale`, plus the local keyword list) to co-occur with
  the specific identifying term. Several utility/county names are common
  enough to appear in unrelated local news on their own — e.g. a bare
  "Whitfield County" match once pulled in a high-school volleyball
  recap — so those terms alone are no longer sufficient.
- **`floodplain` anchor term** — added 2026-09-08 to `BASE_LOCAL_TERMS`
  after the ZENARC/Okmulgee miss above; `water use` already covered
  consumption/discharge disputes but not FEMA-adjacent floodplain
  development permitting, a distinct and recurring category for
  site-specific project finance debt. Same incident also added two
  precise compound-phrase entries to `SITE_KEYWORDS["Okmulgee, Oklahoma"]`
  (`"Fluidstack Okmulgee"`, `"Jane Street Okmulgee"`) once public sources
  turned up Fluidstack as the site's developer and Jane Street as its
  reported anchor tenant — see the `BONDS["ZENARC"]["tenant"]` caveat
  above before treating either as confirmed.
- **Fuzzy headline dedup** — the same story from two outlets (e.g. a wire
  story picked up by both a local paper and a national one) often has
  different URLs and slightly reworded headlines, which URL-hash dedup
  alone doesn't catch. Every new article's title is normalized (Google
  News's " - Source Name" suffix stripped, lowercased, punctuation
  collapsed) and compared against previously-seen titles using
  `difflib.SequenceMatcher`; anything ≥85% similar is treated as the same
  story and suppressed, even though the link differs. This persists
  across runs via `seen_articles.json`, same as the URL-based dedup.
- **Cross-run semantic-duplicate memory** — fuzzy title matching only
  catches near-identical wording. It won't catch "SB Energy files for
  IPO" and "American data center operator SB Energy is planning an IPO"
  as the same story, even though they clearly are — the wording differs
  too much. To catch this, every bond group's *already-alerted* items
  (from `strict_relevant` verdicts, recorded back into `seen_articles.json`
  after each run) are passed to Claude as context for the next
  `RECENTLY_ALERTED_LOOKBACK_DAYS` (21) days, with instructions to check
  new candidates for a semantic — not just textual — match, and mark a
  re-reported version of an already-covered fact as non-incremental. This
  is what actually stops the same underlying story from re-appearing in
  the main alert every time a different outlet picks it up.

  Two refinements on top of the original version: (1) the context passed
  to Claude includes not just the prior headline but the actual reported
  substance (`_recent_alerted_context`, stored as the analysis text
  alongside `strict_relevant` in `seen_articles.json`) — a bare headline
  alone can fail to hint at the overlap even when the underlying fact is
  identical; (2) explicit **quantity drift** detection — a new article
  citing a different dollar or MW figure for what's plausibly the same
  deal (e.g. a "\$7.5B hyperscaler lease" story when a "\$5.2B+" version of
  the same deal was already alerted) is treated as an imprecise
  re-report of the same transaction, not a new one, unless the article
  explicitly confirms it's a distinct, additional deal. The lookback
  window was also widened from an original 10 days to 21, since HY
  credit story arcs (an IPO process, a financing round) often play out
  over multiple weeks with each new mention reworded.
- **Ledger-backed long-horizon dedup** (`_ledger_recorded_context`, added
  2026-10-02) — the 21-day window above only covers things that actually
  reached the main alert, and both it and the URL/title dedup are backed
  by `seen_articles.json`, which is pruned after `MAX_SEEN_AGE_DAYS` (14
  days). That leaves a real gap: Google News occasionally re-crawls or
  re-syndicates a page well after its true publish date, handing it a
  fresh-looking feed timestamp — if the original coverage is more than
  14-21 days old, nothing short enough remembers it, and it reads as
  brand-new. Since the credit ledger (above) is never trimmed, every
  on-topic/primary-incremental item ever recorded for a bond group
  (`LEDGER_CONTEXT_LOOKBACK_DAYS`, 365 days) is now also passed to Claude
  as a second, separately-labeled context block ("ALSO ON RECORD... not
  necessarily sent to the main alert") alongside the main-alert one, with
  instructions to mark a resurfacing of the same underlying fact as
  stale even when the timestamp looks fresh. This is deliberately done as
  LLM context rather than a hard pre-filter: silently dropping anything
  that fuzzy-matches 365 days of ledger titles risked suppressing a
  genuinely new, later development that happens to reuse similar wording
  (a recurring permitting hearing, a multi-stage financing) — exactly the
  failure mode the rest of this pipeline avoids by letting Claude judge
  borderline cases instead of a blunt heuristic. There's a hard limit to
  this fix, worth being honest about: an article that's old but has never
  been seen by this monitor before (first appearance in the feed, despite
  an old true publish date) won't match anything in the ledger either —
  the only backstop for that case is the system prompt's existing STALE
  PRIMARY COVERAGE rule, which depends on the article's own text giving a
  date cue, and won't catch stale coverage that reads as generic/evergreen.
- **3-day hard age cutoff** (`MAX_ARTICLE_AGE_DAYS`) — tightened from an
  earlier 14-day version after a Denton, TX article with an actual byline
  of Aug 21 surfaced in a Sept 3 run (13 days old — technically inside a
  14-day window, but obviously stale for a feed that runs hourly).
  Google's `when:1d` filter is best-effort, not exact, so this is the
  real enforcement point; there's little reason a genuinely new story
  should be more than a couple days old by the time some layer surfaces
  it, given the hourly cadence.
- **Hard source blocklist** (`BLOCKED_SOURCES`) — some outlets are
  structurally secondary/opinion by nature (contributor-driven stock
  commentary, technical analysis, content-mill sites), not primary
  reporting, regardless of what any individual article says. Rather than
  relying on the LLM to catch every instance, these are blocked outright
  before an article is even considered a candidate: currently Seeking
  Alpha, Motley Fool, Zacks, Benzinga, InvestorPlace, MarketBeat, Simply
  Wall St, GuruFocus, Insider Monkey, TipRanks, Barchart, 24/7 Wall St, and
  (added 2026-09-16) Yahoo Finance — less a newsroom of its own than a
  syndication host, so much of what runs under "Yahoo Finance" as the
  Google News source name is the exact same wire copy from the outlets
  already blocked above, just re-attributed once it's rehosted on
  finance.yahoo.com. Added after repeated real-traffic evidence of
  derivative, non-incremental Yahoo Finance pickups reaching the main
  alert. Matched against the article's source name (or the " - Source
  Name" suffix Google News appends to titles), not the link domain —
  Google News RSS wraps links through news.google.com, so the true
  publisher domain usually isn't recoverable from the link itself. Add
  more names to the `BLOCKED_SOURCES` set in `monitor.py` as needed;
  blocked items are logged as `[blocked source]` in the Railway deploy
  logs.
- **Deterministic junk-headline pre-filter** (`_JUNK_HEADLINE_PATTERNS`) —
  a handful of headline shapes are structurally non-primary regardless of
  content: an explicit "Opinion |" / "Op-Ed" / "Analysis:" label, a
  multi-ticker "Stock Technical Analysis On ..." listicle, a sell-side
  rating/price-target action, "Why did/is X stock ..." price-action
  framing, and "Time to Buy, Hold, or Sell?" listicles. The system prompt
  already tells Claude to treat all of these as decisive signals, but real
  traffic on 2026-09-07 showed that instruction isn't reliably followed —
  an article literally titled "Opinion | AI titans' 'circular deals' are
  starting to look like 'daisy chains'" was scored `primary_incremental:
  true` and reached the main alert anyway. Rather than depend on prompt-
  following alone for patterns that are mechanically detectable from the
  title text, these are now caught before any API call is made (Claude,
  Grok, and GPT alike) — logged as `[junk headline pattern]` in the
  Railway deploy logs. Unlike `BLOCKED_SOURCES`, matches aren't dropped
  silently: since a headline regex is a blunter signal than a full-outlet
  block, they still land in the review digest (never the main alert) so
  the pattern list itself stays auditable.
- **Batch-size protection** (`MAX_CANDIDATES_PER_CLAUDE_CALL`) — an
  unusually large candidate batch (63 articles once got pulled for
  Austin, TX in one run, driven by an unrelated Tesla launch event that
  happened to dominate that day's local news) risks overflowing a single
  Claude call's response and causing it to fail. Batches larger than 25
  are automatically split into multiple calls rather than risking that.
- **Fail-open never reaches the main alert.** If a Claude call fails
  (bad key, API outage, oversized/truncated response) after retries,
  that batch's candidates are routed to the QC review digest only —
  unfiltered, tagged `(unassessed — Claude call failed)` — never to the
  main alert that goes to the full distribution. A previous version of
  this logic defaulted to "keep everything, send it," which once dumped
  dozens of completely unrelated articles (Tesla news, obituaries, local
  sports) into the main alert when a batch failed. A noisy review digest
  that only reaches you is a recoverable failure mode; flooding
  colleagues' inboxes with unfiltered junk is not.

## Cron schedule / quiet hours

Railway cron always evaluates in **UTC**, with no timezone override
available. The live schedule (Settings → Cron Schedule) is currently:

```
0 10-22 * * 1-5
```

Hourly, 6am–6pm Eastern, **Monday–Friday only** (added 2026-09-21 — it
used to run all 7 days). Cron's 5th field is day-of-week (0/7 = Sunday,
1 = Monday, ... 6 = Saturday), so `1-5` is what restricts this to
weekdays; drop it back to `*` to resume running every day.

(6am ET = 10:00 UTC, 6pm ET = 22:00 UTC, during Eastern Daylight Time.)

**The hour range needs manual updating twice a year for DST** (the
weekday restriction itself doesn't shift). When clocks fall back
(EST = UTC-5, typically early November), change it to:

```
0 11-23 * * 1-5
```

and back to `0 10-22 * * 1-5` when clocks spring forward again in March.
Railway has no timezone-aware cron option, so there's no way to avoid
this without running a separate always-on scheduler process.

**Coverage gaps to know about:** `SITE_KEYWORDS` and `CURATED_FEEDS` are
populated for most sites but not exhaustively verified — the curated feed
URLs are researched (based on known outlet patterns) but not all
individually load-tested, so if one comes back empty/errors in the logs,
that feed's URL likely needs correcting. A few sites (Dickens County TX,
Colorado City TX, Wink TX, Andrews TX, Abernathy TX) don't yet have a
curated feed — Texas Tribune covers data center/ERCOT issues well
statewide and would be a good one to add if useful.

## Why Resend instead of Gmail SMTP

Railway blocks outbound SMTP (ports 465/587/2525) entirely on Free, Trial,
and Hobby plans — it's only available on Pro and above. Gmail SMTP will
connect fine when you test locally (your Mac isn't behind that block) but
will fail with `OSError: [Errno 101] Network is unreachable` once deployed
on Railway. Rather than pay for Pro just to unblock SMTP, this uses
[Resend](https://resend.com)'s HTTPS API instead — HTTPS traffic isn't
blocked, and their free tier (3,000 emails/month) is far more than an
hourly alert job needs.

## 1. Resend setup

1. Sign up at https://resend.com (free).
2. **Add and verify a sending domain** at https://resend.com/domains —
   you'll add a few DNS records (TXT/CNAME) at your domain registrar.
   If you don't want to verify a domain yet, Resend also gives you a
   test sending address (`onboarding@resend.dev`) that works immediately,
   but can only send to the email address on your Resend account (not
   arbitrary recipients like your Mizuho address) — fine for an initial
   smoke test, not for the real recipient list.
3. Create an API key at https://resend.com/api-keys — copy it, you'll
   paste it into Railway as `RESEND_API_KEY`.

## 2. Push this to a GitHub repo

Railway deploys from a GitHub repo (or use the Railway CLI to deploy this
folder directly).

## 3. Create the Railway project

1. https://railway.app → New Project → Deploy from GitHub repo.
2. Railway auto-detects Python via `requirements.txt` — no extra build config needed.

## 4. Set environment variables

Service → **Variables**:

- `RESEND_API_KEY`
- `EMAIL_FROM` (e.g. `alerts@yourdomain.com`, must be on the verified domain)
- `ALERT_EMAIL_TO`
- `REVIEW_EMAIL_TO` (optional) — recipient(s) for the broader QC/review
  digest (see below). Defaults to just the first `ALERT_EMAIL_TO` address
  if unset, since this is a tuning tool, not something the full
  distribution needs.
- `ANTHROPIC_API_KEY` — from https://console.anthropic.com/settings/keys.
  Used for the relevance/impact-analysis step. Cost is low at this volume:
  each API call only fires for groups that actually have new candidate
  articles (typically a handful per run, often zero), using Haiku (the
  cheapest current model).
- `XAI_API_KEY` (optional) — from https://console.x.ai. Enables the
  cross-model disagreement report (see below). Omit entirely to skip
  this feature; nothing else changes if it's unset.
- `OPENAI_API_KEY` (optional) — from https://platform.openai.com. Same
  purpose as `XAI_API_KEY`, for GPT instead of Grok. Either, both, or
  neither can be set independently.
- `CROSS_MODEL_REPORT_EMAIL_TO` (optional) — recipient(s) for the
  disagreement report. Defaults to `REVIEW_EMAIL_TO` if unset.
- `SEEN_FILE_PATH` = `/data/seen_articles.json`

## 5. Attach a Volume (important — persists dedupe state)

Cron containers are ephemeral. Without a volume, `seen_articles.json`
resets every run and you'll get repeat alerts.

1. Service → **Settings** → **Volumes** → **New Volume**.
2. Mount path: `/data`.
3. Confirm `SEEN_FILE_PATH` points inside that mount.

## 6. Set the start command

Service → **Settings** → **Deploy** → **Custom Start Command**:

```
python monitor.py
```

## 7. Set the Cron Schedule

Service → **Settings** → **Cron Schedule** — set this in the dashboard, not
in `railway.json` (Railway's config-as-code cron field has had reliability
issues as of late 2025/2026).

Hourly:

```
0 * * * *
```

## 8. Test locally first

```bash
pip install -r requirements.txt
export RESEND_API_KEY="re_xxxxxxxxxxxxxxxxxxxxxxxxxxxx"
export EMAIL_FROM="alerts@yourdomain.com"
export ALERT_EMAIL_TO="you@example.com"
export ANTHROPIC_API_KEY="sk-ant-xxxxxxxxxxxxxxxxxxxxxxxx"
python monitor.py
```

You'll see a log line: "Sent alert with N new item(s)" or "No new items."

## Tuning notes

- **~90 total RSS calls per run** (13 corporate + 20 local + 6 raw ticker +
  19 site-specific + 12 curated feed polls + 20 raw location), spaced 1.5s
  apart between locations/parents — a few minutes total runtime, still
  well within Google News RSS's practical rate limits at hourly cadence.
- If a specific location is too noisy or too quiet, adjust its query
  precision in `LOCAL_KEYWORDS` or add a more specific place name (e.g.
  swap "Austin, Texas" for a more precise sub-area if it's picking up
  unrelated Austin news).
- **Bloomberg / 8-K / ratings actions**: current setup is free,
  web-search-based. If you want ratings actions or primary filings
  specifically, that needs a paid news API or Bloomberg API integration —
  happy to add that layer later.
