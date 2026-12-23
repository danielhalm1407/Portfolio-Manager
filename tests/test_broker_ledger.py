"""Offline tests for portutils.console.broker_ledger and replay splits (2026-12-07)."""

import numpy as np
import pandas as pd
import pytest

from portutils.console.broker_ledger import build_orders, replay_book
from portutils.console.replay import replay_purchases


def _events():
    # Two buys of A (one settled in USD), a split of A the export does NOT record, a sale
    # after it, and one GBP buy of B. Totals are the broker's GBP (or USD) amounts.
    return pd.DataFrame({
        "Action": ["Market buy", "Limit buy", "Market sell", "Market buy"],
        "Time (UTC)": ["2024-01-02 15:00:00+00:00", "2024-01-03 15:00:00+00:00",
                       "2024-01-08 15:00:00+00:00", "2024-01-04 10:00:00+00:00"],
        "Ticker": ["A", "A", "A", "B"], "ISIN": ["US1", "US1", "US1", "GB1"], "Name": "x",
        "ID": ["e1", "e2", "e3", "e4"],
        "No. of shares": [1.0, 1.0, 4.0, 10.0], "Price / share": [100.0, 110.0, 60.0, 2.0],
        "Currency (Price / share)": ["USD", "USD", "USD", "GBP"], "Exchange rate": [1.25] * 4,
        "Total": [80.0, 137.5, 192.0, 20.5], "Currency (Total)": ["GBP", "USD", "GBP", "GBP"],
        "Currency conversion fee": [0.12, np.nan, 0.29, np.nan],
        "source_file": "f.csv", "source_row": [2, 3, 4, 5],
    })


FX = {"USD": pd.Series([1.25], index=pd.to_datetime(["2024-01-01"]))}
SPLIT = pd.DataFrame({"ticker": ["A"], "timestamp": pd.to_datetime(["2024-01-05"], utc=True),
                      "ratio": [2.0], "source": ["yahoo:A"]})


def test_orders_follow_the_project_schema_and_keep_unknowns_null():
    env = build_orders(_events(), fx_rates=FX)
    assert env["schema_version"] == 1 and env["base_currency"] == "GBP"
    first = env["orders"]["1"]
    assert set(first) == {"metadata", "state", "history", "source"}
    meta = first["metadata"]
    # Not in an execution export: null, never back-filled with the fill.
    assert meta["submitted_at"] is None and meta["limit_price"] is None
    assert meta["market_price_at_submit"] is None
    assert meta["contract"]["symbol"] == "A" and meta["action"] == "BUY"
    assert first["source"]["execution_id"] == "e1" and first["source"]["row"] == 2
    assert [h["event"] for h in first["history"]] == ["EXECUTION"]
    assert env["orders"]["2"]["metadata"]["order_type"] == "LMT"
    # GBP price: GBP total / units; a USD total converted at the day's rate (137.5 / 1.25).
    assert first["state"]["avg_fill_price_gbp"] == pytest.approx(80.0)
    assert env["orders"]["2"]["state"]["avg_fill_price_gbp"] == pytest.approx(110.0)
    # Time order: B (4 Jan) is order 3, A's sale (8 Jan) order 4.
    assert env["orders"]["3"]["metadata"]["contract"]["symbol"] == "B"


def test_book_replay_applies_splits_and_realises_at_average_cost():
    days = pd.date_range("2024-01-02", "2024-01-09")
    marks = pd.DataFrame({"A": 50.0, "B": 2.5}, index=days)
    led = replay_book(_events(), marks, days, splits=SPLIT, fx_rates=FX)
    assert led["excluded"] == []                       # the split makes 4 units available
    # Cost 80 + 110 = 190 for 2 units -> 4 units at 47.5 after the split; sold 4 at 48.
    assert led["realised"].loc["2024-01-09", "A"] == pytest.approx(4 * (48.0 - 47.5))
    assert led["units"].loc["2024-01-09", "A"] == pytest.approx(0.0)
    assert led["unrealised"].loc["2024-01-09", "B"] == pytest.approx(10 * (2.5 - 2.05))
    book = led["book"]
    assert np.allclose(book["Market value (GBP)"] - book["Cost basis (GBP)"],
                       book["Unrealised P&L (GBP)"])
    # Net flow (plan 10-07): GBP bought minus GBP sold, summed over the days, equals the same
    # sum over the fills, and is zero on a day with no fill.
    fills = led["fills"]
    assert book["Net flow (GBP)"].sum() == pytest.approx((fills.side * fills.qty * fills.price_gbp).sum())
    traded = pd.to_datetime(fills.ts, utc=True).dt.tz_convert(None).dt.normalize().unique()
    assert (book.loc[~book.index.isin(traded), "Net flow (GBP)"] == 0).all()


def test_without_the_split_the_sale_is_flagged_not_shorted():
    days = pd.date_range("2024-01-02", "2024-01-09")
    led = replay_book(_events(), pd.DataFrame({"A": 50.0, "B": 2.5}, index=days), days, fx_rates=FX)
    assert led["excluded"] and led["excluded"][0]["ticker"] == "A"
    assert led["units"].loc["2024-01-09", "A"] == pytest.approx(0.0)   # never negative


def test_replay_starts_at_the_first_event_and_takes_extra_splits():
    units, audit, opening = replay_purchases(_events(), splits=SPLIT)
    assert units.index[0] == pd.Timestamp("2024-01-02")
    assert opening == []
    assert units.loc["2024-01-05", "A"] == pytest.approx(4.0)
    assert "Corporate split" in set(audit.action)
