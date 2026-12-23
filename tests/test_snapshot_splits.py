"""Splits read from daily snapshots (portutils.portfolio.splits): a split is found, a trade or
a market move is not, and the adjusted marks give the returns a split must not distort."""
import pandas as pd
import pytest

from portutils.portfolio.splits import snapshot_splits, split_adjusted

DAYS = pd.DatetimeIndex(["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"], name="Date")


def _book(units, prices):
    return (pd.DataFrame(units, index=DAYS), pd.DataFrame(prices, index=DAYS))


def test_two_for_one_split_is_found_and_adjusted():
    # 100 shares at 50, then 200 at 25.5: units x2, mark /2 (plus a 2% move), value still.
    units, prices = _book({"ABC": [100, 100, 200, 200]}, {"ABC": [50.0, 50.0, 25.5, 26.0]})
    splits = snapshot_splits(units, prices)
    assert len(splits) == 1
    row = splits.iloc[0]
    assert row.ticker == "ABC" and row.timestamp == DAYS[2] and row.ratio == pytest.approx(2.0)
    adj = split_adjusted(prices, splits)
    # Before the split, marks are restated on the new share basis; on and after, unchanged.
    assert adj["ABC"].tolist() == pytest.approx([25.0, 25.0, 25.5, 26.0])
    # The return on the split day is the market's +2%, not -49%.
    assert adj["ABC"].pct_change().iloc[2] == pytest.approx(0.02)
    # The as-traded marks are left alone: they still value the units.
    assert prices["ABC"].iloc[0] == 50.0


def test_trade_is_not_a_split():
    # Units doubled by a buy at an unchanged price: value doubles, so not a split.
    units, prices = _book({"ABC": [100, 200, 200, 200]}, {"ABC": [50.0, 50.5, 51.0, 51.0]})
    assert snapshot_splits(units, prices).empty


def test_market_move_and_small_trade_are_not_splits():
    # A 30% fall at unchanged units, then a 10% sale on a 9% down day.
    units, prices = _book({"ABC": [100, 100, 90, 90]}, {"ABC": [50.0, 35.0, 31.85, 32.0]})
    assert snapshot_splits(units, prices).empty


def test_reverse_split_and_compounding():
    # 1-for-10 reverse split on day 2 (units /10, mark x10), then 3-for-2 on day 4.
    units, prices = _book({"XYZ": [1000, 100, 100, 150]}, {"XYZ": [2.0, 20.0, 21.0, 14.0]})
    splits = snapshot_splits(units, prices)
    assert splits.ratio.tolist() == pytest.approx([0.1, 1.5])
    adj = split_adjusted(prices, splits)
    # Day 1 is divided by both ratios: 2.0 / 0.1 / 1.5.
    assert adj["XYZ"].tolist() == pytest.approx([2.0 / 0.1 / 1.5, 20.0 / 1.5, 21.0 / 1.5, 14.0])
    assert adj["XYZ"].pct_change().iloc[1:].tolist() == pytest.approx([0.0, 0.05, 0.0])


def test_opened_or_closed_positions_are_ignored():
    # Opening from zero and closing to zero have no ratio to read.
    units, prices = _book({"ABC": [0, 100, 100, 0]}, {"ABC": [50.0, 50.0, 25.0, 25.0]})
    assert snapshot_splits(units, prices).empty
    assert split_adjusted(prices, snapshot_splits(units, prices)).equals(prices)
