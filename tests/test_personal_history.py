"""History imports must expose incomplete accounting, never manufacture opening fills."""

import pandas as pd
import pytest

from portutils.console.history import audit_history
from portutils.console.history import invested_cash
from portutils.console.portfolios import load_library, to_spec, weight_path


def rows():
    return pd.DataFrame([
        {"Action": action, "Time (UTC)": f"2025-01-0{day} 12:00:00+00:00",
         "Ticker": "ABC", "ISIN": "GB123", "ID": str(i), "No. of shares": qty,
         "Price / share": 120, "Currency (Price / share)": "GBX", "Exchange rate": 100,
         "Notes": "private", "source_file": "example.csv", "source_row": i + 2}
        for i, (action, day, qty) in enumerate([
            ("Market sell", 2, 2), ("Market buy", 3, 5),
            ("Stock split close", 4, 3), ("Stock split open", 4, 6)])
    ])


def test_opening_gap_splits_and_gbx_are_preserved():
    events, changes, report = audit_history(rows(), ["ABC"])
    assert report["executions"] == 2
    assert report["minimum_opening_units_long_only"] == {"GB123:ABC:GBX": 2}
    assert changes.iloc[-1, 0] == 6  # delta, not a claim about the opening balance
    assert not report["performance_ready"]
    assert report["symbols_absent_from_console_prices"] == []
    assert events.iloc[0]["Price / share"] == 120
    assert events.iloc[0]["Exchange rate"] == 100
    assert "Notes" not in events


def test_overlapping_exports_dedupe_and_conflicting_ids_fail():
    frame = rows()
    duplicate = frame.iloc[[0]].assign(source_file="overlap.csv", source_row=8)
    events, _, report = audit_history(pd.concat([frame, duplicate]))
    assert len(events) == 4
    assert report["duplicates_removed"] == 1
    duplicate["No. of shares"] = 10
    with pytest.raises(ValueError, match="execution IDs"):
        audit_history(pd.concat([frame, duplicate]))


def test_incomplete_portfolio_cannot_be_used_as_zero_return_model():
    spec = {"history_file": "transactions.csv", "status": "Opening balances missing"}
    p = load_library({}, {"Personal": spec})["Personal"]
    assert not p.simple
    assert to_spec(p) == spec
    with pytest.raises(ValueError, match="Opening balances missing"):
        weight_path(p, pd.DataFrame())


def test_zero_proceeds_disposal_is_preserved_for_review():
    frame = rows()
    frame.loc[0, "Price / share"] = 0
    frame.loc[0, "Exchange rate"] = float("nan")
    events, _, report = audit_history(frame)
    assert len(events) == 4
    assert report["executions_needing_price_or_fx_review"] == ["0"]


def test_invested_cash_excludes_income_and_preserves_capital_anchor():
    frame = pd.DataFrame({
        "Time (UTC)": ["2025-01-02", "2025-01-03", "2025-01-04", "2025-01-05", "2025-01-06"],
        "Action": ["Deposit", "Market buy", "Market sell", "Withdrawal", "Dividend (Dividend)"],
        "Total": [1000, 800, 100, -200, 12], "Currency (Total)": ["GBP"] * 5,
    })
    cash = invested_cash(frame)
    assert (cash.iloc[0] == 0).all()
    assert cash.iloc[-1]["Net deposits (GBP)"] == 800
    assert cash.iloc[-1]["Net purchases (GBP)"] == 700
    assert cash.iloc[-1]["Deposits (GBP)"] == 1000
    assert cash.iloc[-1]["Withdrawals (GBP)"] == 200
    frame.loc[1, "Currency (Total)"] = "USD"
    cash = invested_cash(frame)
    assert cash.iloc[-1]["Net purchases (USD)"] == 800
    assert cash.iloc[-1]["Net purchases (GBP)"] == -100
    # A USD deposit (the USD cash account in the 2023-24 exports) gets its own column and does
    # not enter the GBP totals; it is never converted with a guessed rate.
    frame.loc[0, "Currency (Total)"] = "USD"
    cash = invested_cash(frame)
    assert cash.iloc[-1]["Net deposits (USD)"] == 1000
    assert cash.iloc[-1]["Net deposits (GBP)"] == -200
    assert cash.iloc[-1]["Deposits (GBP)"] == 0
