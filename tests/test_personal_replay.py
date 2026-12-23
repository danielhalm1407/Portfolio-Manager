"""Execution replay protects quantities, split semantics and valuation completeness."""
import pandas as pd
import pytest
from portutils.console.replay import replay_purchases, value_holdings
from portutils.console.portfolios import load_library, to_spec, weight_path, start_weights


def history():
    return pd.DataFrame([
        {"Action": a, "Ticker": "ABC", "ISIN": "GB123", "Currency (Price / share)": "GBX",
         "Time (UTC)": f"2025-01-0{d}T10:00:00Z", "No. of shares": q, "ID": str(i)}
        for i, (a, d, q) in enumerate([
            ("Market sell", 2, 3), ("Limit buy", 3, 10), ("Market sell", 4, 2),
            ("Stock split close", 5, 8), ("Stock split open", 5, 80), ("Limit sell", 6, 20)])
    ])


def test_real_trades_replay_without_fabricating_opening_shorts():
    # Explicit start: the default is now the first event (the account's opening), and this
    # test's opening sale needs a cohort that starts before it.
    units, fills, excluded = replay_purchases(history(), start="2025-01-01")
    assert units.ABC.tolist() == [0, 0, 10, 8, 80, 60]
    assert len(excluded) == 1 and excluded[0]["excluded_units"] == 3
    assert len(fills) == 6


def test_split_preserves_value_and_missing_held_price_is_not_zero():
    units, _, _ = replay_purchases(history(), start="2025-01-01")
    prices = pd.DataFrame({"ABC": [1, 1, 1, 1, .1, .1]}, index=units.index)
    values, weights, total, missing = value_holdings(units, prices)
    assert total.tolist() == [0, 0, 10, 8, 8, 6]
    assert weights.iloc[-1, 0] == 1
    _, weights, total, missing = value_holdings(units, prices * float("nan"))
    assert total.iloc[-1] != total.iloc[-1]
    assert weights.iloc[-1].isna().all()
    assert missing.iloc[-1].all()


def test_unpaired_split_fails():
    with pytest.raises(ValueError, match="Unpaired"):
        replay_purchases(history().iloc[:-2])


def test_recorded_portfolio_keeps_prices_and_pre_window_weights():
    spec = {"weights_file": "weights.csv", "prices_file": "prices.csv",
            "holdings_file": "quantities.csv", "history_file": "transactions.csv",
            "currency": "GBP", "status": "Purchased securities"}
    p = load_library({}, {"Personal": spec})["Personal"]
    assert p.kind == "weight_path"  # A history file must not override completed valuation.
    assert to_spec(p) == spec
    recorded = pd.DataFrame({"ABC": [.8]}, index=pd.to_datetime(["2025-01-04"]))
    rets = pd.DataFrame({"ABC": [0, .1]}, index=pd.to_datetime(["2025-01-06", "2025-01-07"]))
    weights, shift = weight_path(p, rets, recorded)
    assert shift and weights.ABC.tolist() == [.8, .8]
    before = rets.copy()
    before.index = pd.to_datetime(["2025-01-01", "2025-01-02"])
    assert start_weights(p, before, recorded) == {}
