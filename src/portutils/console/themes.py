"""Theme map for the console: which theme and sub-theme each ticker sits under.

The defaults come from ``config/themes.yaml`` (hand-written); edits made from the page come
from ``config/theme_overrides.yaml`` (machine-written). This module only MERGES the two dicts
it is given. Reading and writing those files is the caller's job — ``portutils.utils.config``
reads, the app writes — so the merge stays pure and testable without touching disk.
"""

from __future__ import annotations

import pandas as pd

# The group a ticker falls into when neither file mentions it. Rendered last, in a neutral
# grey, so an uncatalogued holding is visible rather than silently dropped from the list.
UNCLASSIFIED = "Unclassified"
UNCLASSIFIED_COLOUR = "#6e7681"


def theme_order(themes_cfg: dict) -> list[str]:
    """Theme names in display order, with Unclassified appended at the end."""
    names = [t["name"] for t in (themes_cfg.get("themes") or [])]
    # Unclassified is always available as a target, even when nothing is in it yet, so a
    # ticker can be parked there from the page.
    return names + ([UNCLASSIFIED] if UNCLASSIFIED not in names else [])


def theme_colours(themes_cfg: dict, colour_overrides: dict | None = None) -> dict[str, str]:
    """Theme name -> hex colour, Unclassified included.

    ``colour_overrides`` (theme -> hex, from the console's 🎨 menu) win over the file's colours.
    An override for a theme that no longer exists is ignored rather than resurrecting it.
    """
    out = {t["name"]: t.get("colour", UNCLASSIFIED_COLOUR) for t in (themes_cfg.get("themes") or [])}
    out.setdefault(UNCLASSIFIED, UNCLASSIFIED_COLOUR)
    for theme, hexcol in (colour_overrides or {}).items():
        if theme in out and is_hex_colour(hexcol):
            out[theme] = hexcol
    return out


def is_hex_colour(x) -> bool:
    """'#rrggbb' only. A malformed value from a hand-edited file must not reach the CSS."""
    return (isinstance(x, str) and len(x) == 7 and x[0] == "#"
            and all(c in "0123456789abcdefABCDEF" for c in x[1:]))


def sub_themes(themes_cfg: dict) -> dict[str, list[str]]:
    """Theme name -> its declared sub-themes (the choices offered in the re-theme menu)."""
    out = {t["name"]: list(t.get("sub_themes") or []) for t in (themes_cfg.get("themes") or [])}
    out.setdefault(UNCLASSIFIED, [])
    return out


def tradable_themes(themes_cfg: dict) -> set[str]:
    """Themes whose members can carry weight. Benchmarks are reference-only."""
    return {t["name"] for t in (themes_cfg.get("themes") or []) if t.get("tradable", True)} | {UNCLASSIFIED}


def effective_theme_map(themes_cfg: dict, overrides: dict | None = None,
                        extra_tickers=(), colour_overrides: dict | None = None) -> pd.DataFrame:
    """One row per ticker: ticker, theme, sub_theme, colour, order, also.

    Parameters
    ----------
    themes_cfg : dict
        The parsed themes.yaml (``config.THEMES``).
    overrides : dict, optional
        ticker -> {theme, sub_theme}, from ``config.theme_overrides()``. An override WINS over
        the default, field by field: overriding only the theme resets the sub-theme to blank
        rather than keeping a sub-theme that belongs to the old theme.
    extra_tickers : iterable of str
        Tickers to include even if neither file names them (e.g. a held position nobody has
        catalogued). They land in Unclassified.
    colour_overrides : dict, optional
        theme -> hex, applied to the `colour` column (see ``theme_colours``).
    """
    overrides = overrides or {}
    defaults = themes_cfg.get("tickers") or {}
    order = theme_order(themes_cfg)
    colours = theme_colours(themes_cfg, colour_overrides)

    # Union of everything we know about, in a stable order: defaults first (file order), then
    # override-only tickers, then the caller's extras.
    tickers = list(defaults)
    tickers += [t for t in overrides if t not in tickers]
    tickers += [t for t in extra_tickers if t not in tickers]

    rows = []
    for tk in tickers:
        base = dict(defaults.get(tk) or {})
        ov = overrides.get(tk) or {}
        if ov.get("theme"):
            # A moved ticker takes the NEW theme's sub-theme (or none), never the old one —
            # "European banks" under Hyperscalers would be nonsense.
            base["theme"] = ov["theme"]
            base["sub_theme"] = ov.get("sub_theme") or ""
        elif ov.get("sub_theme"):
            base["sub_theme"] = ov["sub_theme"]
        theme = base.get("theme") or UNCLASSIFIED
        # A theme name that is not declared (a typo, or a theme since removed from the file)
        # falls back to Unclassified rather than creating an orphan group with no colour.
        if theme not in order:
            theme = UNCLASSIFIED
        rows.append({
            "ticker": tk,
            "theme": theme,
            "sub_theme": base.get("sub_theme") or "",
            "colour": colours[theme],
            "order": order.index(theme),
            "also": list(base.get("also") or []),
        })
    return pd.DataFrame(rows, columns=["ticker", "theme", "sub_theme", "colour", "order", "also"])


def group_map(theme_map: pd.DataFrame) -> dict[str, list[str]]:
    """Theme -> member tickers, in display order — the shape ``ReturnAttribution`` takes."""
    out: dict[str, list[str]] = {}
    for _, r in theme_map.sort_values("order", kind="stable").iterrows():
        out.setdefault(r["theme"], []).append(r["ticker"])
    return out


def apply_colour(colour_overrides: dict, theme: str, hexcol: str) -> dict:
    """Return a NEW colour-overrides dict with ``theme`` set to ``hexcol``. Raises on a bad hex."""
    if not is_hex_colour(hexcol):
        raise ValueError(f"not a #rrggbb colour: {hexcol!r}")
    out = dict(colour_overrides or {})
    out[theme] = hexcol.lower()
    return out


def apply_override(overrides: dict, ticker: str, theme: str, sub_theme: str = "") -> dict:
    """Return a NEW overrides dict with ``ticker`` moved to (theme, sub_theme).

    Returns a copy rather than mutating, so a callback can compare before and after and so a
    failed write leaves the caller's state untouched.
    """
    out = {k: dict(v) for k, v in (overrides or {}).items()}
    out[ticker] = {"theme": theme, "sub_theme": sub_theme or ""}
    return out
