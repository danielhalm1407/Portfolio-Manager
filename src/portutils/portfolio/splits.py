"""SPLITS FROM DAILY SNAPSHOTS — find stock splits in a day x instrument book, and
split-adjust its prices for return calculations.

Why this exists
---------------
A book recorded as one broker snapshot a day (the paper portfolio, plan 10-08) holds the
broker's AS-TRADED marks. That is right for VALUE (units x mark is the position's real value
on every day, before and after a split), and wrong for RETURNS: on a 2-for-1 split the mark
halves overnight, so a returns frame built straight from the marks shows a -50% day that
never happened, and a cumulative-return or price chart in pounds steps down at the split.

The personal portfolio gets split-adjusted closes from IBKR / Yahoo bars. A snapshot book has
no bars, only the snapshots, so the split is read from them: on a split day the units
multiply by the ratio r and the mark divides by r, so the position's value barely moves. A
trade changes the units at an unchanged price, and a market move changes the price at
unchanged units, so neither looks like a split.

Pure functions, no I/O: the pipeline (src/pipelines/paper_order_log.py) writes the results.
"""
from __future__ import annotations

import pandas as pd

# The smallest unit ratio read as a split (either way: 1.5 = 3-for-2, 1/1.5 = 2-for-3 reverse).
# Real splits are 3-for-2 or larger; a smaller unit change is a trade, and requiring this
# stops a 10% sale on a 9% down day from passing the value test below.
MIN_RATIO = 1.5
# How far the position's value may move across the split day, as a fraction: units x mark
# before against after. A split leaves value unchanged apart from that day's market move.
VALUE_TOL = 0.15


def snapshot_splits(units: pd.DataFrame, prices: pd.DataFrame, min_ratio: float = MIN_RATIO,
                    value_tol: float = VALUE_TOL) -> pd.DataFrame:
    # ============================================================================
    # FIND SPLITS in a day x instrument snapshot book.
    # Called by the paper log writer after each day's snapshot is appended. For each
    # instrument and each pair of consecutive snapshot days on which it is held on both,
    # a split is recorded when
    #   1. the units changed by a split-sized ratio r = units_t / units_(t-1), and
    #   2. units x mark barely moved, i.e. the mark moved by about 1 / r.
    # Returns one row per split: ticker, timestamp (the first day at the new units), ratio
    # (new units per old unit, the personal corporate_splits.csv convention), source.
    # ============================================================================
    rows = []
    # Align the two frames: only instruments and days both record can be compared.
    cols = [c for c in units.columns if c in prices.columns]
    u = units.reindex(columns=cols).sort_index()
    p = prices.reindex(index=u.index, columns=cols).ffill()
    for c in cols:
        uc, pc = u[c], p[c]
        # Consecutive snapshot days: yesterday's units and mark beside today's.
        prev_u, prev_p = uc.shift(1), pc.shift(1)
        # Held on both days, with a usable mark on both: otherwise there is no ratio to read.
        ok = (prev_u.abs() > 1e-9) & (uc.abs() > 1e-9) & (prev_p > 0) & (pc > 0)
        for day in uc.index[ok.fillna(False)]:
            r = float(uc[day] / prev_u[day])
            # Gate 1: the units moved by a split-sized ratio (up for a split, down for a
            # reverse split). A same-sign check too: a split never flips long to short.
            if r <= 0 or max(r, 1.0 / r) < min_ratio:
                continue
            # Gate 2: the value held still. r x (mark_t / mark_(t-1)) is value_t / value_(t-1).
            value_ratio = r * float(pc[day] / prev_p[day])
            if abs(value_ratio - 1.0) > value_tol:
                continue
            rows.append({"ticker": c, "timestamp": pd.Timestamp(day), "ratio": r,
                         "source": "snapshot: units x ratio, mark / ratio"})
    return pd.DataFrame(rows, columns=["ticker", "timestamp", "ratio", "source"])


def split_adjusted(prices: pd.DataFrame, splits: pd.DataFrame) -> pd.DataFrame:
    # ============================================================================
    # SPLIT-ADJUST the marks: every price BEFORE a split is divided by that split's ratio,
    # so the series reads on today's share basis, as IBKR's and Yahoo's adjusted bars do.
    # Prices on and after the split day are unchanged. Several splits on one instrument
    # compound: a price before both is divided by both ratios.
    # Used for RETURNS and price charts only; values stay on the as-traded marks.
    # ============================================================================
    out = prices.copy()
    if splits is None or splits.empty:
        return out
    for _, s in splits.iterrows():
        c = s["ticker"]
        if c not in out.columns:
            continue
        # Strictly before the split day: the split day's own mark is already post-split.
        # The day is compared without a timezone, as the day x instrument files hold it.
        day = pd.Timestamp(s["timestamp"])
        day = day.tz_localize(None) if day.tzinfo else day
        before = out.index < day
        out.loc[before, c] = out.loc[before, c] / float(s["ratio"])
    return out
