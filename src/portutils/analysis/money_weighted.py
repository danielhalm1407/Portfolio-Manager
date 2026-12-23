"""
MONEY-WEIGHTED AND GROSS RETURNS, WITH ADDITIVE LEG CONTRIBUTIONS (plan 10-07).

WHY THIS MODULE EXISTS
----------------------
Every % on the console used to be TIME-WEIGHTED (``ReturnAttribution`` chains weighted leg
returns bar by bar), so money added or withdrawn never moved it. That answers "how did the
holdings perform", not "how did my money do", and it is not the "rate of return" a broker app
shows. Trading 212 quotes the MONEY-WEIGHTED rate of return (MWRR): older and larger amounts
count for more than recent or smaller ones. This module adds that basis and a gross one, and
splits each across legs so the stacked chart still adds up.

THE THREE BASES, FOR ONE WINDOW [s, T]
--------------------------------------
  V0 = holdings value at the window's start (after that bar's trades), VT at its end,
  F_t = money put into the holdings on bar t (purchases +, sale proceeds -), s < t <= T,
  P&L = VT - V0 - sum(F_t): the gain that is not just money moved in.

  money-weighted  Modified Dietz:  R = P&L / D,  D = V0 + sum(w_t F_t),
                  w_t = (T - t) / (T - s), the fraction of the window left after the flow.
                  The standard closed-form approximation to the MWRR (an internal rate of
                  return); ``irr`` solves the exact rate for a headline figure.
  gross           R = P&L / V0. A large buy-in raises P&L but not V0, so it can blow up.
  time-weighted   chain of (V_t - F_t) / V_(t-1) - 1. Flows have no effect.

With no flows after the start all three are equal, which is the case for every model book.

WHY MODIFIED DIETZ AND NOT THE EXACT RATE FOR THE PATH
------------------------------------------------------
The exact MWRR is not additive across legs: no split of it sums to the total. Modified Dietz
divides every leg's P&L by the SAME denominator D, so leg contributions P&L_k / D sum exactly
to R on every bar. It also has a closed form, so the whole path is O(bars) with cumulative
sums rather than one root-solve per end date.

Pure: no IO.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# The bases by their console names (plan 10-07, renamed 2026-12-07):
#   start  RETURN ON START VALUE: P&L / V0 ("gross" is the old name, still accepted)
#   mwrr   MONEY-WEIGHTED RATE OF RETURN (Modified Dietz path, exact IRR for the window)
#   twr    TIME-WEIGHTED RETURN
BASES = ("start", "mwrr", "twr")


def _days(index: pd.Index) -> np.ndarray:
    # Calendar days since the first bar: the time axis the Dietz weights are measured on.
    # A non-date index (bar numbers) is used as it is.
    if isinstance(index, pd.DatetimeIndex):
        return ((index - index[0]) / pd.Timedelta(days=1)).to_numpy(dtype=float)
    return np.arange(len(index), dtype=float)


def _window(value: pd.Series, flows: pd.Series, pnl_by_leg: pd.DataFrame | None, start):
    # Slice every input to [start, end] on the value index. The start bar's own flow is NOT
    # counted: it happened at the close V0 is measured at, so it is already inside V0.
    v = value.loc[start:] if start is not None else value
    f = flows.reindex(v.index, fill_value=0.0).astype(float).copy()
    f.iloc[0] = 0.0
    legs = None
    if pnl_by_leg is not None:
        legs = pnl_by_leg.reindex(v.index).astype(float)
        # Leg P&L inside the window: the change since the window's first bar.
        legs = legs - legs.iloc[0]
    return v.astype(float), f, legs


def modified_dietz_path(value: pd.Series, flows: pd.Series, pnl_by_leg: pd.DataFrame | None = None,
                        start=None):
    # ============================================================================
    # MONEY-WEIGHTED PATH. For every end bar T in the window, R_T = P&L_T / D_T with
    # D_T = V0 + sum_{t<=T} F_t (T - t) / (T - s). Expanding the weight gives
    #   D_T = V0 + (T * C1_T - C2_T) / (T - s),  C1 = cumsum(F),  C2 = cumsum(F * t)
    # so the whole path is two cumulative sums. Returns (total, contributions); the
    # contributions frame is None without legs. A non-positive denominator (more money
    # withdrawn than was ever in) is NaN, never a number with a flipped sign.
    # ============================================================================
    v, f, legs = _window(value, flows, pnl_by_leg, start)
    t = _days(v.index)
    v0 = float(v.iloc[0])
    c1 = f.cumsum().to_numpy()
    c2 = (f.to_numpy() * t).cumsum()
    span = t - t[0]
    with np.errstate(divide="ignore", invalid="ignore"):
        denom = v0 + np.where(span > 0, (t * c1 - c2) / np.where(span > 0, span, 1.0), 0.0)
    denom = np.where(denom > 0, denom, np.nan)
    pnl = v.to_numpy() - v0 - c1
    total = pd.Series(pnl / denom, index=v.index, name="mwrr")
    # The window's first bar is the base: zero by definition, even when V0 is zero.
    total.iloc[0] = 0.0
    contrib = None
    if legs is not None:
        contrib = legs.div(pd.Series(denom, index=v.index), axis=0)
        contrib.iloc[0] = 0.0
    return total, contrib


def dietz_denominator(value: pd.Series, flows: pd.Series, start=None) -> pd.Series:
    """D_T for every end bar T: the capital the money-weighted return divides by (NaN if <= 0)."""
    v, f, _ = _window(value, flows, None, start)
    t = _days(v.index)
    c1 = f.cumsum().to_numpy()
    c2 = (f.to_numpy() * t).cumsum()
    span = t - t[0]
    with np.errstate(divide="ignore", invalid="ignore"):
        d = float(v.iloc[0]) + np.where(span > 0, (t * c1 - c2) / np.where(span > 0, span, 1.0), 0.0)
    return pd.Series(np.where(d > 0, d, np.nan), index=v.index, name="dietz_denominator")


def gross_path(value: pd.Series, flows: pd.Series, pnl_by_leg: pd.DataFrame | None = None,
               start=None):
    # ============================================================================
    # GROSS ON START VALUE: P&L_T / V0, and P&L_k,T / V0 per leg. Undefined (NaN) when
    # the window starts with nothing held — there is no amount to measure against.
    # ============================================================================
    v, f, legs = _window(value, flows, pnl_by_leg, start)
    v0 = float(v.iloc[0])
    if not np.isfinite(v0) or v0 <= 0:
        nan = pd.Series(np.nan, index=v.index, name="gross")
        return nan, (legs * np.nan if legs is not None else None)
    pnl = v - v0 - f.cumsum()
    contrib = legs / v0 if legs is not None else None
    return (pnl / v0).rename("gross"), contrib


def twr_path(value: pd.Series, flows: pd.Series, start=None, floor: float = 1e-6) -> pd.Series:
    # ============================================================================
    # TIME-WEIGHTED, from values and flows: chain (V_t - F_t) / V_(t-1) - 1. The console's
    # attributed TWR still comes from ReturnAttribution; this total is here so the three
    # bases can be compared, and tested equal on a book with no flows.
    # ============================================================================
    v, f, _ = _window(value, flows, None, start)
    prev = v.shift(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = (v - f) / prev - 1.0
    # A bar after an empty (or dust-sized) book has no meaningful return: treat it as flat
    # rather than dividing by ~zero, which produced +/-inf on the personal book's
    # near-empty spells. `floor` sets what counts as dust: the personal book's last GBP 0.93
    # was written off on 6 Jun 2025, and chaining that -100% zeroed the whole path for good.
    r = r.where(prev > floor, 0.0)
    r.iloc[0] = 0.0
    return ((1.0 + r).cumprod() - 1.0).rename("twr")


def irr(value: pd.Series, flows: pd.Series, start=None, end=None) -> float:
    # ============================================================================
    # EXACT MONEY-WEIGHTED RETURN over [start, end], as a cumulative rate for the window
    # (not annualised). Solves for the daily rate r in
    #     V0 (1+r)^(T-s) + sum F_t (1+r)^(T-t) = VT
    # by bisection: numpy only, no solver dependency. The left side rises with r whenever
    # V0 and the flows are non-negative, which is the case bisection needs; NaN when no
    # sign change is found (e.g. nothing ever invested).
    # ============================================================================
    v, f, _ = _window(value, flows, None, start)
    if end is not None:
        v, f = v.loc[:end], f.loc[:end]
    t = _days(v.index)
    n = t[-1] - t[0]
    v0, vt = float(v.iloc[0]), float(v.iloc[-1])
    if n <= 0 or not np.isfinite(v0) or not np.isfinite(vt):
        return np.nan
    remaining = t[-1] - t
    amounts = f.to_numpy()

    def gap(r):
        # Future value at T of everything put in, minus what it is worth at T.
        return v0 * (1 + r) ** n + float((amounts * (1 + r) ** remaining).sum()) - vt

    lo, hi = -0.5, 0.5
    g_lo, g_hi = gap(lo), gap(hi)
    if not (np.isfinite(g_lo) and np.isfinite(g_hi)) or g_lo * g_hi > 0:
        return np.nan
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        g_mid = gap(mid)
        if g_lo * g_mid <= 0:
            hi = mid
        else:
            lo, g_lo = mid, g_mid
        if hi - lo < 1e-14:
            break
    return (1 + 0.5 * (lo + hi)) ** n - 1


def return_paths(value: pd.Series, flows: pd.Series, pnl_by_leg: pd.DataFrame | None = None,
                 start=None, basis: str = "mwrr"):
    # ============================================================================
    # One entry point for the console: (total, contributions) on the chosen basis.
    # "twr" returns contributions None: the caller keeps ReturnAttribution for those.
    # ============================================================================
    if basis == "mwrr":
        return modified_dietz_path(value, flows, pnl_by_leg, start)
    if basis in ("start", "gross"):
        return gross_path(value, flows, pnl_by_leg, start)
    if basis == "twr":
        return twr_path(value, flows, start), None
    raise ValueError(f"basis must be one of {BASES}, not {basis!r}")
