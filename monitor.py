"""
HY News Monitor (multi-sector; originally HY Datacenter News Monitor)
---------------------------------------------------------------------
Which universe a run covers is set by SECTOR (default "datacenter"); see
sectors/ and the README "Sectors" section. The description below uses the
datacenter sector's terms.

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
# Sector config (added 2026-12-12). WHAT is monitored (bonds, sites, search
# vocabulary, curated feeds, docket sources, Claude's scoring rubric) lives
# in sectors/<SECTOR>.py; everything below is the shared HOW. SECTOR
# defaults to "datacenter" so the existing Railway service needs no change.
# Each sector runs as its own cron service with its own state files and
# recipients — see sectors/__init__.py and the README's "Sectors" section.
# ---------------------------------------------------------------------------
import sectors  # noqa: E402

SECTOR = os.environ.get("SECTOR", "datacenter").strip().lower() or "datacenter"
_SECTOR_CFG = sectors.load(SECTOR)

DISPLAY_NAME = _SECTOR_CFG["DISPLAY_NAME"]
ALERT_INTRO = _SECTOR_CFG["ALERT_INTRO"]
DETAIL_FIELDS = _SECTOR_CFG["DETAIL_FIELDS"]
BONDS = _SECTOR_CFG["BONDS"]
CORPORATE_SEARCH_OVERRIDES = _SECTOR_CFG["CORPORATE_SEARCH_OVERRIDES"]
RAW_TICKER_SEARCH_EXCLUDE = _SECTOR_CFG["RAW_TICKER_SEARCH_EXCLUDE"]
PUBLIC_TICKER_OVERRIDE = _SECTOR_CFG["PUBLIC_TICKER_OVERRIDE"]
SITE_KEYWORDS = _SECTOR_CFG["SITE_KEYWORDS"]
TENANT_KEYWORDS = _SECTOR_CFG["TENANT_KEYWORDS"]
LOCAL_TV_CHANNELS = _SECTOR_CFG["LOCAL_TV_CHANNELS"]
CURATED_FEEDS = _SECTOR_CFG["CURATED_FEEDS"]
BASE_LOCAL_TERMS = _SECTOR_CFG["BASE_LOCAL_TERMS"]
LOCATION_KEEP_FULL_PHRASE = _SECTOR_CFG["LOCATION_KEEP_FULL_PHRASE"]
RAW_LOCATION_SEARCH_EXCLUDE = _SECTOR_CFG["RAW_LOCATION_SEARCH_EXCLUDE"]
PUC_ENTITY_NAMES = _SECTOR_CFG["PUC_ENTITY_NAMES"]
PUC_DOCKET_SOURCES = _SECTOR_CFG["PUC_DOCKET_SOURCES"]
EXTRA_ANCHOR_TERMS = _SECTOR_CFG["EXTRA_ANCHOR_TERMS"]
VIDEO_ANCHOR_TERMS = _SECTOR_CFG["VIDEO_ANCHOR_TERMS"]
YOUTUBE_SEARCH_SUFFIX = _SECTOR_CFG["YOUTUBE_SEARCH_SUFFIX"]
_RELEVANCE_SYSTEM_PROMPT = _SECTOR_CFG["RELEVANCE_SYSTEM_PROMPT"]

# State-file names: the datacenter sector keeps its original names so the
# existing Railway volume carries on untouched; any other sector gets a
# sector suffix so two services sharing a volume can never mix state.
_STATE_SUFFIX = "" if SECTOR == "datacenter" else f"_{SECTOR}"


SEEN_FILE = os.environ.get("SEEN_FILE_PATH", f"seen_articles{_STATE_SUFFIX}.json")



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
    os.path.join(os.path.dirname(SEEN_FILE), f"credit_ledger{_STATE_SUFFIX}.json")
    if os.path.dirname(SEEN_FILE) else f"credit_ledger{_STATE_SUFFIX}.json",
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
    # Added 2026-12-12 from the first midstream dry run: auto-generated
    # quote pages, 13F-holdings mills and automated earthquake feeds. Each
    # would otherwise cost a Claude call to reject, every time it re-appears.
    "mexc",
    "moomoo",
    "stock traders daily",
    "kalkine",
    "volcano discovery", "volcanodiscovery",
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
    # Added 2026-12-12 (cost: these cost an LLM call each, every sector).
    (re.compile(r'\b(holds?|acquires?|buys?|sells?|trims?|boosts?)\b.{0,30}?\b[\d,]{4,}\s+(shares|units)\b',
                re.IGNORECASE), "13F holdings-change filing"),
    (re.compile(r'\bstock\s+(price|quote)s?,?\s+(news|quote)', re.IGNORECASE), "stock quote page"),
    (re.compile(r'\bstock\s+news\s+today\b', re.IGNORECASE), "stock quote page"),
    (re.compile(r'^\s*(weak|minor|light|moderate|strong)?\s*mag\.?\s*\d', re.IGNORECASE),
     "automated earthquake report"),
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
    anchor = _keyword_clause(BASE_LOCAL_TERMS + EXTRA_ANCHOR_TERMS)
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
_CURATED_ANCHOR_TERMS = [t.lower() for t in BASE_LOCAL_TERMS + EXTRA_ANCHOR_TERMS]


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
    anchor_terms = [t.lower() for t in VIDEO_ANCHOR_TERMS]
    if not anchor_terms:
        return []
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
                "description": source.get("description", ""),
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


def build_email(new_corporate, new_local, subject_prefix=None, intro=None):
    subject_prefix = subject_prefix or f"{DISPLAY_NAME} Alert"
    intro = intro or ALERT_INTRO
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
    subject = f"{DISPLAY_NAME} — Cross-Model Disagreement Report — {len(records)} item{'s' if len(records) != 1 else ''}"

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

# _RELEVANCE_SYSTEM_PROMPT comes from the sector config (see the loader near the top).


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
        parts = [
            (f"{label}: " if label else "") + str(info.get(key, "n/a"))
            for key, label in DETAIL_FIELDS
        ]
        lines.append(f"- {t}: " + " | ".join(parts + [f"Site location(s): {loc_str}"]))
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

    print(f"[{datetime.now(timezone.utc).isoformat()}] Starting run (sector={SECTOR}): "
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
                entries = fetch_youtube_search(f"{location} {YOUTUBE_SEARCH_SUFFIX}".strip())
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
            subject_prefix=f"{DISPLAY_NAME} — Broad Review (QC)",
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
