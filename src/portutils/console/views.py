"""Saved chart views (plan 10-02.1): a view is the chart's whole set-up, under a name.

Like a TradingView layout: the console opens on the default view, the user can switch views,
start a new one (from scratch, or from a portfolio), and save or "save as". The DEFAULT view is
defined here in code and never written to disk, so it cannot be overwritten or deleted: edits
to it can only be saved as a new view.

BUILT-IN VIEWS (10-05, 2026-12-06): the default plus one view per put hedge — the hedge_sleeves
book with a SPY, a QQQ or an SMH put programme drawn as its own band. They are protected the same
way as the default (in code, never on disk, Save / Rename / Delete disabled), so the hedge
comparison is always one click away from the view menu and cannot be lost to an edit.

Pure: ``load_views`` takes the parsed YAML; the app reads and writes config/console_views.yaml.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

MODES = ("stack", "lines", "compare", "pnl")
GROUPS = ("theme", "ticker")
# value_gbp / value_usd: a recorded portfolio's holdings value in pounds or dollars (2026-12-07).
UNITS = ("pct", "usd", "index", "value_gbp", "value_usd")


@dataclass
class View:
    name: str
    portfolio: str | None = "hedge_sleeves"   # None = no book: a pure comparison view
    mode: str = "stack"
    group: str = "theme"
    units: str = "pct"
    series: list | None = None                # None = every series of the book
    compare: list = field(default_factory=list)  # instruments drawn as their own return lines
    range: str | dict = "3M"                   # a preset, or {"start": ..., "end": ...}
    # The put hedge band (10-05): None = no hedge, else the underlying whose puts are bought.
    # Part of the view, so a saved view reopens with the same hedge it was saved with.
    hedge: str | None = None
    hedge_budget: float = 0.05                 # annual premium budget, share of the book
    # Tickers unticked in the watch list (2026-12-07): left out of the chart's legs in either
    # grouping, so one ticker can be hidden without hiding its whole theme.
    hidden: list = field(default_factory=list)


DEFAULT_NAME = "Portfolio — return attribution"
DEFAULT_VIEW = View(DEFAULT_NAME)

# The underlyings a hedge view may name: the three with an implied-vol history (11-01). Kept here
# rather than imported from console.hedge so this module stays free of the simulator imports.
HEDGE_UNDERLYINGS = ("SPY", "QQQ", "SMH")

# One built-in view per put hedge on the demo book. "All" range: the whole console history, so
# the April 2025 and November 2026 sell-offs, where the hedge is meant to earn, are both in view.
HEDGE_VIEWS = [View(f"hedge_sleeves with {u} put hedge", portfolio="hedge_sleeves", range="All",
                    hedge=u) for u in HEDGE_UNDERLYINGS]
BUILTIN_VIEWS = [DEFAULT_VIEW] + HEDGE_VIEWS
BUILTIN_NAMES = {v.name for v in BUILTIN_VIEWS}


def is_builtin(name: str) -> bool:
    """A built-in view: defined in code, so Save / Rename / Delete are refused for it."""
    return name in BUILTIN_NAMES


def to_dict(v: View) -> dict:
    return asdict(v)


def from_dict(d: dict) -> View:
    """A View from a dict, ignoring unknown keys and falling back on bad enum values, so a
    view saved by an older console still opens instead of crashing the page."""
    d = dict(d or {})
    v = View(str(d.get("name") or "Untitled"))
    for k in ("portfolio", "series", "range"):
        if k in d:
            setattr(v, k, d[k])
    v.mode = d.get("mode") if d.get("mode") in MODES else v.mode
    v.group = d.get("group") if d.get("group") in GROUPS else v.group
    v.units = d.get("units") if d.get("units") in UNITS else v.units
    v.compare = [str(t) for t in (d.get("compare") or [])]
    v.hidden = [str(t) for t in (d.get("hidden") or [])]
    # A hedge naming an underlying without implied-vol history falls back to no hedge.
    v.hedge = d.get("hedge") if d.get("hedge") in HEDGE_UNDERLYINGS else None
    try:
        v.hedge_budget = float(d.get("hedge_budget", v.hedge_budget))
    except (TypeError, ValueError):
        pass   # keep the default budget rather than fail to open the view
    return v


def load_views(data: dict) -> list[View]:
    """The built-in views + the user's saved views. A duplicate name, or a view claiming a
    built-in's name, is rejected naming it: two views with one name cannot both be selected."""
    out = list(BUILTIN_VIEWS)
    seen = set(BUILTIN_NAMES)
    for d in (data or {}).get("views") or []:
        v = from_dict(d)
        if v.name in seen:
            raise ValueError(f"duplicate or reserved view name {v.name!r}")
        seen.add(v.name)
        out.append(v)
    return out


def user_views_dict(views: list[View]) -> dict:
    """The YAML form: every view except the built-in ones (they live in code, never on disk)."""
    return {"views": [to_dict(v) for v in views if not is_builtin(v.name)]}


def is_modified(saved: View, current: View) -> bool:
    """Has the live chart drifted from the view it was opened as?"""
    a, b = to_dict(saved), to_dict(current)
    a.pop("name"), b.pop("name")
    return a != b
