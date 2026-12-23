"""Reconstruct the securities bought since the export start, independently of deposits.

The broker rows contain actual fills. Starting at zero is exact from the account's first
event (August 2022, now that the 2022-24 exports are in); with a later start it becomes a
purchase cohort from that date, not a claim about unknown earlier holdings. A sell can close the known cohort only;
excess units are recorded separately as sales of opening holdings, never invented shorts.
Cash, tax accounting and realised/unrealised P&L remain separate from price attribution.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .history import TRADE_ACTIONS


def replay_purchases(events: pd.DataFrame, start=None, end=None, splits=None):
    """Return daily post-trade units, replay audit rows, and excluded opening-position sales.

    Split close/open pairs change units by their recorded ratio. They are not a sale/buy and
    do not reset the cohort. Instrument ISIN and quote currency must be unique per ticker.

    start   : first day (None = the day of the first event, i.e. the account's opening)
    splits  : extra splits the export LACKS (ticker, timestamp UTC, ratio, source), from the
              price source's corporate-action records; each multiplies units by its ratio.
              DECK 6:1 (2024-09) and SMCI 10:1 (2024-10) are the cases: their sells after the
              split exceed the pre-split buys by exactly the ratio.
    """
    rows = events.copy()
    rows["timestamp"] = pd.to_datetime(rows["Time (UTC)"], utc=True)
    if splits is not None and len(splits):
        extra = pd.DataFrame({"Action": "Corporate split", "Ticker": splits["ticker"],
                              "timestamp": pd.to_datetime(splits["timestamp"], utc=True),
                              "ratio": splits["ratio"].astype(float),
                              "ID": "split:" + splits.get("source", "corporate action").astype(str)})
        rows = pd.concat([rows, extra], ignore_index=True)
    rows = rows.sort_values("timestamp", kind="stable")
    start = (rows.timestamp.min().tz_convert(None).normalize() if start is None
             else pd.Timestamp(start))
    end = pd.Timestamp(end) if end is not None else rows.timestamp.max().tz_localize(None).normalize()
    rows = rows[rows.timestamp.dt.tz_localize(None).between(start, end + pd.Timedelta(days=1), inclusive="left")]
    trade_rows = rows[rows.Action.isin(TRADE_ACTIONS)]
    for symbol, block in trade_rows.groupby("Ticker"):
        if len(block[["ISIN", "Currency (Price / share)"]].drop_duplicates()) != 1:
            raise ValueError(f"Ambiguous listing for {symbol}")
    symbols = sorted(trade_rows.Ticker.unique())
    quantities = dict.fromkeys(symbols, 0.0)
    split_closes, snapshots, audit, opening_sales = {}, {}, [], []
    for _, row in rows.iterrows():
        action, symbol, ts = row.Action, row.Ticker, row.timestamp
        if action == "Corporate split":
            # A split the export does not record: units scale by the ratio, nothing trades.
            before = quantities.get(symbol, 0.0)
            quantities[symbol] = before * float(row["ratio"])
            audit.append({"timestamp": ts.isoformat(), "ticker": symbol, "action": action,
                          "execution_id": str(row.ID), "quantity": float(row["ratio"]),
                          "matched_units": 0.0, "opening_units_excluded": 0.0,
                          "units_after": quantities[symbol], "source_file": "", "source_row": None})
            snapshots[ts.tz_localize(None).normalize()] = dict(quantities)
            continue
        if action not in TRADE_ACTIONS and action not in {"Stock split close", "Stock split open"}:
            continue
        qty = float(row["No. of shares"])
        before = quantities.get(symbol, 0.0)
        matched, excluded = 0.0, 0.0
        if action in {"Market buy", "Limit buy"}:
            matched = qty
            quantities[symbol] = before + qty
        elif action in {"Market sell", "Limit sell"}:
            matched = min(qty, before)
            excluded = max(0.0, qty - before)
            quantities[symbol] = max(0.0, before - qty)
            if excluded > 1e-8:
                opening_sales.append({"timestamp": ts.isoformat(), "ticker": symbol,
                                      "execution_id": str(row.ID), "excluded_units": excluded})
        elif action == "Stock split close":
            split_closes[(symbol, ts)] = qty
        else:
            old = split_closes.pop((symbol, ts), None)
            if old is None or old <= 0:
                raise ValueError(f"Unpaired stock split: {symbol} at {ts}")
            quantities[symbol] = before * qty / old
        if quantities.get(symbol, 0) < 1e-8:
            quantities[symbol] = 0.0
        audit.append({"timestamp": ts.isoformat(), "ticker": symbol, "action": action,
                      "execution_id": str(row.ID), "quantity": qty, "matched_units": matched,
                      "opening_units_excluded": excluded, "units_after": quantities[symbol],
                      "source_file": row.get("source_file", ""), "source_row": row.get("source_row", None)})
        snapshots[ts.tz_localize(None).normalize()] = dict(quantities)
    if split_closes:
        raise ValueError(f"Unpaired stock split closes: {list(split_closes)}")
    frame = pd.DataFrame.from_dict(snapshots, orient="index").sort_index()
    days = pd.date_range(start, end, name="Date")
    frame = frame.reindex(frame.index.union(days)).sort_index().ffill().reindex(days).fillna(0)
    return frame, pd.DataFrame(audit), opening_sales


def value_holdings(quantities: pd.DataFrame, prices_gbp: pd.DataFrame):
    """Daily holdings values and invested-assets weights; unpriced held units stay unknown.

    Cash is excluded: weights sum to one across the purchased securities. Daily closes may
    carry for exchange holidays, at most seven calendar days. A missing held price makes
    that day's total/weights unavailable rather than silently dropping the instrument.
    """
    quotes = prices_gbp.reindex(index=quantities.index, columns=quantities.columns).ffill(limit=7)
    missing = quantities.gt(1e-8) & (quotes.isna() | quotes.le(0))
    values = (quantities * quotes).where(quantities.gt(1e-8), 0.0)
    total = values.sum(axis=1).mask(missing.any(axis=1))
    weights = values.div(total.replace(0, np.nan), axis=0)
    weights.loc[total.eq(0)] = 0
    # A partially valued row is not a portfolio. All its weights are unknown together.
    weights.loc[total.isna()] = np.nan
    return values, weights, total.rename("Holdings value (GBP)"), missing
