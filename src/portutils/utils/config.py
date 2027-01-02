"""Centralised config loader for the project.

Reads secrets from .env and project settings from config/settings.yaml.
All other modules should import config values from here rather than
calling os.getenv() or reading YAML directly.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
import yaml

# Load .env from project root
load_dotenv()

# Project root is three levels up from this file: src/portutils/utils/config.py
PROJECT_ROOT = Path(__file__).resolve().parents[3]

# --- Secrets (from .env) ---
EIA_API_KEY = os.getenv("EIA_API_KEY")
FRED_API_KEY = os.getenv("FRED_API_KEY")

# --- View-only switch for the hosted console (plan 20-01) ---
# Set CONSOLE_READ_ONLY=1 where the console is hosted: nothing can then be saved, no job can start
# and no order can be sent. Off when unset, which is how the console runs on the PC. Any value
# except a plain "off" word counts as on, so a typing mistake on the host locks the site rather
# than opening it. Read through this module at call time, so one switch covers every writer.
CONSOLE_READ_ONLY = (os.getenv("CONSOLE_READ_ONLY") or "").strip().lower() not in ("", "0", "false", "no", "off")
# The one sentence every refused button answers with.
READ_ONLY_MESSAGE = "View only on the website"


class ReadOnlyError(RuntimeError):
    """A save was refused because CONSOLE_READ_ONLY is on.

    Lives here, not in app/, because the console's data module can be imported under two names
    (`console_data` and `app.console_data`), and each copy would then have a class of its own.
    """

    def __init__(self):
        super().__init__(READ_ONLY_MESSAGE)

# --- Project settings (from config/settings.yaml) ---
_settings_path = PROJECT_ROOT / "config" / "settings.yaml"
if _settings_path.exists():
    # encoding is explicit: Python defaults to the platform encoding, which is cp1252 on
    # Windows, and any non-Latin-1 character in a config comment then raises
    # UnicodeDecodeError at import time — taking every module that imports config with it.
    with open(_settings_path, encoding="utf-8") as f:
        SETTINGS = yaml.safe_load(f) or {}
else:
    SETTINGS = {}


def scoring_models() -> list[dict]:
    """The models a scoring job may use, as [{key, id, name, note}], in file order (settings `scoring:`)."""
    models = (SETTINGS.get("scoring") or {}).get("models") or {}
    return [{"key": key, **m} for key, m in models.items()]


def default_scoring_model() -> str:
    """The default scoring model's id; "" (Claude Code's own default) when none is configured."""
    key = (SETTINGS.get("scoring") or {}).get("default_model")
    return next((m["id"] for m in scoring_models() if m["key"] == key), "")


# --- Investable universe (from config/asset_universe.yaml) ---
# The single source of truth for ticker -> role (hedge / beta / core), sleeve grouping and
# named weight vectors. Loaded once here so no pipeline, study or chart ever opens the YAML
# itself — same rule as SETTINGS above.
_universe_path = PROJECT_ROOT / "config" / "asset_universe.yaml"
if _universe_path.exists():
    # Same explicit encoding as SETTINGS above, for the same reason.
    with open(_universe_path, encoding="utf-8") as f:
        ASSET_UNIVERSE = yaml.safe_load(f) or {}
else:
    ASSET_UNIVERSE = {}

# --- Console theme taxonomy (from config/themes.yaml) ---
# Ticker -> (theme, sub_theme) for the local portfolio console (plan 10-02). A separate axis
# from the universe's `sleeve`, kept in its own file so re-theming a ticker in the console
# cannot move a number in an attribution study. Loaded with the same tolerant pattern.
_themes_path = PROJECT_ROOT / "config" / "themes.yaml"
if _themes_path.exists():
    with open(_themes_path, encoding="utf-8") as f:
        THEMES = yaml.safe_load(f) or {}
else:
    THEMES = {}

# --- Commentary sources (from config/sources.yaml) ---
# Podcast feeds the research half ingests (Phase 9): where each feed is, which episodes to
# take, and the ordered list of transcript methods to try. Same tolerant pattern as above, so
# a checkout without the file still imports. WHISPER_SETTINGS holds the local-transcription
# model choice that the `whisper` method reads.
_sources_path = PROJECT_ROOT / "config" / "sources.yaml"
if _sources_path.exists():
    with open(_sources_path, encoding="utf-8") as f:
        _sources = yaml.safe_load(f) or {}
else:
    _sources = {}
PODCAST_SOURCES = _sources.get("podcasts") or {}
WHISPER_SETTINGS = _sources.get("whisper") or {}

# --- Research taxonomy (from config/research_themes.yaml) ---
# Themes and sub-themes for the theme perspectives page: a superset of the console's themes that
# also covers research-only exposures (housing, neoclouds, the dollar). Kept apart from THEMES so
# adding a research row can never move the watch list. Same tolerant load as above.
_research_themes_path = PROJECT_ROOT / "config" / "research_themes.yaml"
if _research_themes_path.exists():
    with open(_research_themes_path, encoding="utf-8") as f:
        RESEARCH_THEMES = (yaml.safe_load(f) or {}).get("themes") or []
else:
    RESEARCH_THEMES = []

# --- Commentator roster (from config/commentators.yaml) ---
# Name -> {role, company} for the calls tracker. Hand-written; guests found only in show notes
# are parsed at read time and need no entry.
_commentators_path = PROJECT_ROOT / "config" / "commentators.yaml"
if _commentators_path.exists():
    with open(_commentators_path, encoding="utf-8") as f:
        COMMENTATORS = (yaml.safe_load(f) or {}).get("commentators") or {}
else:
    COMMENTATORS = {}

# --- Reference series for level targets (from config/outcome_references.yaml) ---
# Unit text -> Yahoo ticker, so a stated index or commodity target can be converted into the
# return it implies from the call date and from today (portutils.research.targets).
_outcome_refs_path = PROJECT_ROOT / "config" / "outcome_references.yaml"
if _outcome_refs_path.exists():
    with open(_outcome_refs_path, encoding="utf-8") as f:
        OUTCOME_REFERENCES = (yaml.safe_load(f) or {}).get("references") or []
else:
    OUTCOME_REFERENCES = []

# Machine-written overrides laid over THEMES["tickers"]. The console writes this file when a
# ticker is re-themed from the page; themes.yaml itself is never rewritten, because a YAML
# dump would strip its comments. Exposed as a path because the WRITER lives in app/ (side
# effects stay out of portutils) while the reader below lives here.
THEME_OVERRIDES_PATH = PROJECT_ROOT / "config" / "theme_overrides.yaml"


def asset_meta(ticker):
    """Metadata dict for one ticker (name / role / sleeve / note), or {} if unknown.

    Returns empty rather than raising: a ticker that is priced but not yet catalogued
    should degrade to "no role" in a report, not crash the run that produced it.
    """
    return (ASSET_UNIVERSE.get("universe") or {}).get(ticker, {})


def asset_role(ticker, default="unclassified"):
    """The 'hedge' / 'beta' / 'core' role for one ticker.

    This is the axis realised P&L gets attributed along — "did the hedge sleeve bank gains
    while beta fell?" is a question about roles, not about individual tickers.
    """
    return asset_meta(ticker).get("role", default)


def tickers_by_role(role):
    """Every ticker carrying the given role, in file order."""
    return [t for t, m in (ASSET_UNIVERSE.get("universe") or {}).items()
            if m.get("role") == role]


def portfolio_weights(name):
    """A named weight vector from the `portfolios:` block, e.g. 'spy_kmlm'.

    Raises on an unknown name — unlike the metadata lookups above, silently returning an
    empty book would produce a study that runs, reports zeros, and looks plausible.
    """
    portfolios = ASSET_UNIVERSE.get("portfolios") or {}
    if name not in portfolios:
        raise KeyError(
            f"portfolio '{name}' not in config/asset_universe.yaml; "
            f"available: {sorted(portfolios)}"
        )
    return dict(portfolios[name])


def theme_overrides():
    """The console's machine-written theme overrides, or {} when none have been made.

    Read FRESH on every call rather than cached at import like THEMES: the file changes while
    the console is running (each re-theme rewrites it), and a stale copy would snap a dragged
    row back to its old group on the next render. Keyed by ticker, each value a
    {theme, sub_theme} dict — the same shape as THEMES["tickers"] entries, so the merge is a
    plain overlay.
    """
    if not THEME_OVERRIDES_PATH.exists():
        return {}
    with open(THEME_OVERRIDES_PATH, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    # The file carries a `tickers:` block under a header comment; tolerate a bare map too, in
    # case someone hand-edits it into the simpler shape.
    return dict(data.get("tickers", data) or {})


def theme_colour_overrides():
    """Theme -> hex colour chosen from the console's 🎨 menu, or {} when none.

    Stored in the same machine-written file as the ticker overrides, under `colours:`, so one
    file holds every edit the page has made and deleting it resets the lot. Read fresh, for the
    same reason as ``theme_overrides``.
    """
    if not THEME_OVERRIDES_PATH.exists():
        return {}
    with open(THEME_OVERRIDES_PATH, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return dict(data.get("colours") or {})


# --- Console views and portfolio library (plans 10-02.1 / 10-02.2) ---
# Both machine-written by the console (the writers live in app/console_data.py); read here so
# all config access stays in this module. Read fresh on each call, like theme_overrides, because
# the console rewrites them while it runs.
CONSOLE_VIEWS_PATH = PROJECT_ROOT / "config" / "console_views.yaml"
CONSOLE_PORTFOLIOS_PATH = PROJECT_ROOT / "config" / "console_portfolios.yaml"


def _read_yaml(path):
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def console_views():
    """The saved chart views ({"views": [...]}), or {} when none have been saved."""
    return _read_yaml(CONSOLE_VIEWS_PATH)


def console_portfolios():
    """The user's portfolio library ({"portfolios": {name: spec}}), or {}."""
    return _read_yaml(CONSOLE_PORTFOLIOS_PATH)
