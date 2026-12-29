"""STANDING ONE VOLATILITY MEASURE IN FOR ANOTHER (11-04, AC-2, 2026-12-26).

SPY's own implied volatility starts in 2006 and VIX in 1990. VIX averages options of every strike and
so stands above SPY's at-the-money volatility. Before it can price earlier puts it has to be brought
to SPY's level, and that step has to be tested where both exist.

THE TEST IS CROSS-FITTED: each half of the dates is mapped with numbers fitted only on the other half,
so no day is judged by a fit that has seen it.

Both series are in the same unit here (decimals, 0.18). Pure: no IO.
"""

import numpy as np
import pandas as pd

METHODS = ("ratio", "line", "join")


def _shared(target, proxy):
    return pd.concat([target.rename("t"), proxy.rename("p")], axis=1, join="inner").dropna().sort_index()


def fit(target, proxy, method, towards="before"):
    """``(intercept, slope)`` such that ``intercept + slope * proxy`` stands in for ``target``.

    ratio  the median of target / proxy, with no intercept
    line   least squares
    join   the ratio on ONE day, the fitted stretch's day nearest to the days it will be applied to:
           its first when they come ``before`` it, as ``ingestion.backfill.chain_back`` does, else its last
    """
    both = _shared(target, proxy)
    if len(both) < 3:
        raise ValueError("too few shared days to fit a mapping")
    ratio = both["t"] / both["p"]
    if method == "ratio":
        return 0.0, float(ratio.median())
    if method == "line":
        slope, intercept = np.polyfit(both["p"], both["t"], 1)
        return float(intercept), float(slope)
    if method == "join":
        return 0.0, float(ratio.iloc[0 if towards == "before" else -1])
    raise ValueError(f"unknown method {method!r}")


def cross_fit(target, proxy, method, leave_out=()):
    """``(mapped, fits)``: ``proxy`` brought to ``target``'s level on every shared day, each half of the
    days using the other half's fit. ``leave_out`` days are ignored in fitting and still mapped."""
    both = _shared(target, proxy)
    middle = len(both) // 2
    halves = {"first": both.iloc[:middle], "second": both.iloc[middle:]}
    parts, fits = [], {}
    for name, other, towards in (("first", "second", "before"), ("second", "first", "after")):
        seen = halves[other].drop(index=pd.DatetimeIndex(leave_out), errors="ignore")
        a, b = fit(seen["t"], seen["p"], method, towards)
        applied = halves[name]["p"]
        parts.append(a + b * applied)
        fits[name] = {"intercept": a, "slope": b,
                      "from": str(applied.index[0].date()), "to": str(applied.index[-1].date())}
    return pd.concat(parts).rename(target.name), fits


def replace_days(target, proxy, days, span=41):
    """``target`` with ``days`` replaced by ``proxy`` at the usual ratio of the ``span`` days around each,
    the same yardstick that flags a day as suspect."""
    proxy = proxy.reindex(target.index)
    ratio = (target / proxy).rolling(span, center=True, min_periods=10).median()
    days = target.index.intersection(pd.DatetimeIndex(days))
    out = target.copy()
    out[days] = (proxy * ratio)[days]
    return out


def errors(target, mapped):
    """How far the stand-in is from the real thing, in volatility points."""
    gap = (mapped - target).dropna() * 100
    return {"mean_error": float(gap.mean()), "mean_abs_error": float(gap.abs().mean()),
            "abs_error_90": float(gap.abs().quantile(.9))}
