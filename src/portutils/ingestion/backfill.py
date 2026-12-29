"""BACK-FILLING ONE SERIES WITH ANOTHER, THROUGH DAILY RETURNS (11-03, 2026-12-26).

THE RULE (user): where the preferred source stops, keep its level and trace it backwards with the
daily returns of the next source. The preferred source's own values are never changed.

    level[t] = level[join] x older[t] / older[join]        for every day before the join

``join`` is the first day of the newer series that the older one also has. Every day records which
source it came from.

WHAT THIS CANNOT FIX. The whole earlier stretch takes its height from the ONE day of the join. If the
two sources measure slightly different things (VIX and VXO, or VIX and SPY's own implied volatility),
an unusual gap on that day shifts every earlier value by the same factor. ``chain_back`` therefore
reports the ratio on the join day beside the median ratio over the days they share.

Pure: no IO and no network.
"""

import numpy as np
import pandas as pd


def compare(a, b):
    """How two sources agree on the days they share: levels, and daily returns."""
    both = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    if len(both) < 3:
        return {"days": len(both)}
    # Returns between shared days, so that a day missing from one source is spanned in both.
    r = np.log(both).diff().dropna()
    gap = (both["a"] / both["b"] - 1).abs()
    miss = (r["a"] - r["b"]).abs()
    return {"days": len(both), "first": str(both.index[0].date()), "last": str(both.index[-1].date()),
            "median_ratio": float((both["a"] / both["b"]).median()),
            "median_gap": float(gap.median()), "max_gap": float(gap.max()), "max_gap_day": str(gap.idxmax().date()),
            "return_correlation": float(r["a"].corr(r["b"])),
            "median_return_gap": float(miss.median()), "max_return_gap": float(miss.max()),
            "max_return_gap_day": str(miss.idxmax().date())}


def chain_back(newer, older, newer_name, older_name):
    """``(level, source, record)``: ``newer`` as it is, continued before its first day by ``older``.

    ``older`` may itself be a chained series: pass its per-day labels as ``older_name`` and they are
    carried through."""
    newer, older = newer.dropna().sort_index(), older.dropna().sort_index()
    for name, s in (("newer", newer), ("older", older)):
        if s.index.has_duplicates:
            raise ValueError(f"the {name} series has two values on one day")
        if (s <= 0).any():
            raise ValueError(f"the {name} series has a value at or below zero, which has no return")
    label = lambda s, name: name.reindex(s.index) if isinstance(name, pd.Series) else pd.Series(name, index=s.index)  # noqa: E731
    if older.index[0] >= newer.index[0]:
        return newer, label(newer, newer_name), {"join": None}
    shared = newer.index.intersection(older.index)
    if not len(shared):
        raise ValueError(f"no shared day to join {newer_name} and {older_name}")
    join = shared[0]
    # A join later than the newer series' first day would leave its own first days unexplained.
    if join != newer.index[0]:
        raise ValueError(f"the older series lacks {newer.index[0].date()}, the first day of the newer one")
    factor = newer[join] / older[join]
    before = older[older.index < join]
    level = pd.concat([before * factor, newer])
    source = pd.concat([label(before, older_name), label(newer, newer_name)])
    usual = (newer[shared[:252]] / older[shared[:252]]).median()
    record = {"join": str(join.date()), "join_ratio": float(factor),
              # How much higher the earlier stretch stands than the first shared year would have put it.
              "join_against_first_year": float(factor / usual - 1), "days_added": len(before),
              "first": str(level.index[0].date()), "overlap": compare(newer, older)}
    return level, source, record
