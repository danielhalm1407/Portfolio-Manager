"""merge_closes: IBKR wins every day it has a close (user, 2026-12-19); the checks only report."""

import numpy as np
import pandas as pd

from portutils.ingestion.price_store import merge_closes


def _s(values, start="2026-12-01"):
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq="D"), dtype=float)


def test_ibkr_kept_on_a_day_yahoo_disagrees():
    ib = _s([100, 101, 150, 103])           # day 3: IBKR 50% off Yahoo
    yh = _s([100, 101, 102, 103, 104])      # Yahoo has one more day
    frame, entry = merge_closes(ib, yh)
    assert frame["combined_close"].iloc[2] == 150
    assert frame["source"].iloc[2] == "ibkr"
    # The day IBKR lacks still comes from Yahoo.
    assert frame["combined_close"].iloc[4] == 104 and frame["source"].iloc[4] == "yahoo"
    assert entry["ibkr_days_flagged"] == 1 and entry["days_disputed"] == 1


def test_ibkr_kept_when_whole_series_disagrees():
    ib = _s([200, 202, 204])                 # 2x Yahoo throughout (a missed split)
    yh = _s([100, 101, 102])
    frame, entry = merge_closes(ib, yh)
    assert list(frame["combined_close"]) == [200, 202, 204]
    assert "kept: IBKR always" in entry["ibkr_rejected"] and entry["ibkr_used"] is True


def test_old_overruling_rule_still_available():
    ib = _s([100, 101, 150, 103])
    yh = _s([100, 101, 102, 103])
    frame, entry = merge_closes(ib, yh, ibkr_always=False)
    assert frame["combined_close"].iloc[2] == 102 and entry["ibkr_days_overruled"] == 1


def test_units_still_matched_to_yahoo():
    ib = _s([1.0, 1.01, 1.02])               # pounds
    yh = _s([100.0, 101.0, 102.0])           # pence
    frame, entry = merge_closes(ib, yh)
    assert entry["unit_factor"] == 100.0
    assert np.allclose(frame["combined_close"], [100, 101, 102])


def test_wrong_listing_counts_as_no_ibkr_data():
    ib = _s([300, 303, 306])                 # another security's prices
    yh = _s([100, 101, 102])
    frame, entry = merge_closes(ib, yh, ibkr_listing_ok=False)
    assert list(frame["combined_close"]) == [100, 101, 102]
    assert set(frame["source"]) == {"yahoo"} and "wrong listing" in entry["ibkr_rejected"]
    # The IBKR series is kept beside it for inspection.
    assert frame["ibkr_close"].notna().all()
