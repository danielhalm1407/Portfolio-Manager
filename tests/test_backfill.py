"""Back-filling through daily returns (11-03): the newer source is untouched and the returns are the older one's."""

import numpy as np
import pandas as pd
import pytest

from portutils.ingestion.backfill import chain_back, compare

DAYS = pd.bdate_range("2020-01-01", periods=8)
OLD = pd.Series([10.0, 11, 9, 12, 12, 15, 14, 16], index=DAYS)
NEW = pd.Series([120.0, 121, 149, 141, 162], index=DAYS[3:])


def test_the_newer_source_keeps_its_values_and_the_older_one_gives_the_returns():
    level, source, record = chain_back(NEW, OLD, "new", "old")
    pd.testing.assert_series_equal(level[DAYS[3]:], NEW, check_names=False, check_freq=False)
    np.testing.assert_allclose(level[:DAYS[3]].pct_change().dropna(), OLD[:DAYS[3]].pct_change().dropna())
    assert list(source) == ["old"] * 3 + ["new"] * 5
    assert record["join_ratio"] == 10 and record["days_added"] == 3


def test_a_chain_of_three_keeps_every_label():
    older = pd.Series([1.0, 2, 4, 5], index=pd.bdate_range("2019-12-27", periods=4))
    first, labels, _ = chain_back(OLD, older, "old", "oldest")
    level, source, _ = chain_back(NEW, first, "new", labels)
    assert list(source) == ["oldest"] * 3 + ["old"] * 3 + ["new"] * 5
    np.testing.assert_allclose(level.iloc[1] / level.iloc[0], 2)


def test_a_join_that_is_not_there_stops_instead_of_guessing():
    with pytest.raises(ValueError, match="lacks"):
        chain_back(NEW, OLD.drop(DAYS[3]), "new", "old")
    with pytest.raises(ValueError, match="at or below zero"):
        chain_back(NEW, OLD * 0, "new", "old")


def test_compare_spans_a_day_that_one_source_misses():
    c = compare(OLD * 2, OLD.drop(DAYS[4]))
    assert c["days"] == 7 and c["median_ratio"] == 2
    assert c["max_return_gap"] == pytest.approx(0) and c["return_correlation"] == pytest.approx(1)


def test_a_saved_value_that_is_no_close_is_replaced_and_a_missing_day_filled():
    from pipelines.build_long_history import spy_closes
    yahoo = pd.Series([43.94, 44.25, 44.34, 44.8], index=DAYS[:4])
    closes, source = spy_closes(pd.Series([24.05, 44.26, 44.8], index=DAYS[[0, 1, 3]]), yahoo)
    assert list(closes) == [43.94, 44.26, 44.34, 44.8]
    assert list(source) == ["yahoo SPY", "ibkr SPY", "yahoo SPY", "ibkr SPY"]


def test_a_volatility_print_far_from_its_index_is_listed():
    from pipelines.build_long_history import suspect_days
    days = pd.bdate_range("2026-01-01", periods=60)
    iv = pd.Series(0.15, index=days)
    iv.iloc[30] = 0.30
    found = suspect_days(iv, pd.Series(18.0, index=days))
    assert [d["day"] for d in found] == [str(days[30].date())]
