"""PUT HEDGE ON THE CONSOLE — the return a rolling put programme adds to the book (10-05, 2026-12-06).

WHY THIS MODULE EXISTS
----------------------
The console's stacked chart shows what each theme contributed to the book. The question it now
answers is the user's: in a period where every theme loses, does a put hedge add a POSITIVE band
of its own? The hedge's whole P&L — premium paid, the marked value of the live put, and
monetisation proceeds — comes from ``strategies.hedge_overlay.put_hedge_overlay`` (13-04), which
runs the published "5%-a-year portfolio-budget" put rule through the simulator. This module only
turns that per-unit-notional overlay into the chart's units for the chosen window.

HOW THE BAND IS DEFINED
-----------------------
``hedge_overlay.hedged_book`` defines the hedged book as ``V_t + V_0 * (overlay_t - overlay_start)``.
As a share of the starting value V_0 that is the unhedged cumulative return PLUS
``(overlay_t - overlay_start) * 100`` percent points. That second term is the band: it adds to the
theme bands exactly the way one more leg would, so the book total line on the chart is the hedged
book, and the unhedged total can be drawn beside it.

WARM-UP. The programme is run from a fixed early start (the caller's ``run_start``), not from the
chart's start date. A run started on the chart's first day would buy a fresh put on that day, so
every window would show a hedge that had just been bought; a run already in progress shows the
put programme as it actually stood (rolled, monetised or flat) when the window opens. Rebasing
the overlay to zero at the window start keeps "contribution over the shown period" honest.

PRICING CAVEAT (13-04): marks are synthetic, from IBKR's real ATM implied vol, not listed option
prices. In a vol spike they OVER-react (30-day vol applied to 3-month puts), so a crash payoff is
likely overstated. The page says so on the chart.

Pure: no IO. The caller supplies spot and implied vol and keeps any cache.
"""

from __future__ import annotations

import pandas as pd

from portutils.strategies.hedge_overlay import put_hedge_overlay

# The underlyings the console offers, with the implied-vol history 11-01 cached for each.
HEDGE_UNDERLYINGS = ("SPY", "QQQ", "SMH")
# Annual premium budgets offered on the page, as a share of the hedged book (the study used 5%).
HEDGE_BUDGETS = (0.02, 0.05, 0.10)
# The band's colour: gold, which no theme uses, so the hedge never reads as one of the themes.
HEDGE_COLOUR = "#e3b341"


def run_overlay(spot: pd.Series, iv: pd.Series, underlying: str, budget_pct: float,
                run_start, run_end=None) -> pd.DataFrame:
    # ============================================================================
    # ONE PUT PROGRAMME, RUN ONCE OVER THE WHOLE CONSOLE HISTORY.
    # Called by the console when a hedge is first switched on (about a second per year of bars,
    # so the caller caches the result per (underlying, budget) and slices windows from it).
    #
    # spot, iv  : the underlying's daily closes and IBKR ATM implied vol (decimal)
    # run_start : the programme's first day. Earlier than any chart window, so every window
    #             opens on a programme already running (see WARM-UP above).
    # Returns put_hedge_overlay's frame (overlay / premium_paid per unit notional, state, ...)
    # plus "equity": the hedged programme's value per unit of starting notional, which
    # hedge_band needs to re-express a later window per unit of THAT window's starting value.
    # ============================================================================
    if underlying not in HEDGE_UNDERLYINGS:
        raise ValueError(f"no implied-vol history for {underlying!r}; choose one of {HEDGE_UNDERLYINGS}")
    # Slice BEFORE running: the simulator's cost is linear in bars, and 1993-onwards SPY history
    # would cost half a minute for a chart that starts in 2025.
    s = pd.Series(spot, dtype=float).dropna().sort_index().loc[pd.Timestamp(run_start):run_end]
    # The implied vol keeps its earlier history: SMH's reopen gate reads a trailing 252-bar
    # percentile, which put_hedge_overlay takes from the series it is given, aligned to spot.
    v = pd.Series(iv, dtype=float).sort_index()
    if len(s) < 2:
        raise ValueError(f"{underlying}: fewer than two prices from {run_start}")
    out = put_hedge_overlay(s, v, underlying, budget_pct=float(budget_pct))
    # Equity per unit of the run's starting notional: the underlying held (spot / first spot)
    # plus the put programme's overlay. The budget is a share of THIS equity, so a window that
    # opens after the underlying has risen 50% sees premiums 50% larger in starting-notional
    # units; dividing by equity at the window start undoes that.
    out["equity"] = s / float(s.iloc[0]) + out["overlay"]
    return out


def hedge_band(overlay: pd.DataFrame, start, end) -> pd.DataFrame:
    # ============================================================================
    # THE BAND FOR ONE CHART WINDOW, in percent points of the book's starting value.
    # Called on every chart redraw with the cached overlay; cheap (a slice and a subtraction).
    #
    # Returns, indexed by the overlay's dates inside [start, end]:
    #   pct       cumulative hedge contribution, 0.0 on the first bar of the window
    #   premium   cumulative premium paid inside the window, same units (positive = cost)
    #   state     the rule's state on the bar (HEDGED / FLAT ...), for the hover
    # ============================================================================
    w = overlay.loc[pd.Timestamp(start):pd.Timestamp(end)]
    out = pd.DataFrame(index=w.index)
    if w.empty:
        return out.assign(pct=[], premium=[], state=[])
    # Rebase to the window's first bar, exactly as hedged_book does, and express it per 100 of the
    # programme's value AT THE WINDOW START (not at the run's start in 2024): the band is then a
    # share of the book's starting value for the shown period, like every theme band beside it.
    scale = float(w["equity"].iloc[0]) if "equity" in w else 1.0
    out["pct"] = (w["overlay"] - w["overlay"].iloc[0]) / scale * 100.0
    out["premium"] = (w["premium_paid"] - w["premium_paid"].iloc[0]) / scale * 100.0
    # The state column exists only when the rule recorded a history; default to unknown.
    out["state"] = w["state"].astype(object).where(w["state"].notna(), "—") if "state" in w else "—"
    return out
