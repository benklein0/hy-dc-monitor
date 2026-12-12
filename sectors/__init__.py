"""
Sector configs for monitor.py.

One codebase, one sector per run: set SECTOR=<name> (default "datacenter")
and monitor.py loads sectors/<name>.py. Each Railway cron service runs one
sector, with its own SEEN_FILE_PATH / recipients.

To add a sector, copy an existing module and fill in the names below.
"""

import importlib

# Must be defined by every sector module.
REQUIRED = [
    "DISPLAY_NAME",            # email subject prefix, e.g. "HY Datacenter News"
    "ALERT_INTRO",             # first line of the main alert email
    "DETAIL_FIELDS",           # [(BONDS key, label or None), ...] for the Claude prompt
    "BONDS",                   # ticker -> {name, parent, locations, ...DETAIL_FIELDS keys}
    "BASE_LOCAL_TERMS",        # anchor vocabulary for local/site searches
    "RELEVANCE_SYSTEM_PROMPT", # Claude's scoring rubric for this sector
]

# Optional, with the default used when a sector leaves it out.
OPTIONAL = {
    "CORPORATE_SEARCH_OVERRIDES": {},
    "RAW_TICKER_SEARCH_EXCLUDE": set(),
    "PUBLIC_TICKER_OVERRIDE": {},
    "SITE_KEYWORDS": {},
    "TENANT_KEYWORDS": {},
    "LOCAL_TV_CHANNELS": {},
    "CURATED_FEEDS": {},
    "LOCATION_KEEP_FULL_PHRASE": set(),
    "RAW_LOCATION_SEARCH_EXCLUDE": set(),
    "PUC_ENTITY_NAMES": {},
    "PUC_DOCKET_SOURCES": {},
    "EXTRA_ANCHOR_TERMS": [],
    "VIDEO_ANCHOR_TERMS": [],
    "YOUTUBE_SEARCH_SUFFIX": "",
}


def load(name):
    """Import sectors/<name>.py and return a dict of every config name,
    with OPTIONAL defaults filled in. Fails loudly on a missing module or
    missing required name rather than running half-configured."""
    try:
        mod = importlib.import_module(f"sectors.{name}")
    except ModuleNotFoundError as e:
        raise SystemExit(f"[config error] SECTOR={name!r}: no module sectors/{name}.py ({e})")
    missing = [k for k in REQUIRED if not hasattr(mod, k)]
    if missing:
        raise SystemExit(f"[config error] sectors/{name}.py is missing required name(s): {', '.join(missing)}")
    cfg = {k: getattr(mod, k) for k in REQUIRED}
    for k, default in OPTIONAL.items():
        cfg[k] = getattr(mod, k, default)
    for ticker, info in cfg["BONDS"].items():
        for key in ("name", "parent", "locations"):
            if key not in info:
                raise SystemExit(f"[config error] sectors/{name}.py: BONDS[{ticker!r}] has no {key!r}")
    return cfg
