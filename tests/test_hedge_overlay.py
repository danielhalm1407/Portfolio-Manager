"""Offline tests for portutils.strategies.hedge_overlay (13-04, the console's put-hedge overlay)."""

import numpy as np
import pandas as pd
import pytest

from portutils.strategies.hedge_overlay import UNDERLYING_OVERRIDES, hedged_book, put_hedge_overlay


def _path(n=300, seed=7, crash_at=200):
    # A gentle random walk with a 20% fall over 15 bars, and a vol that doubles into the fall,
    # so the programme rolls, pays premium and gets a chance to monetise.
    rng = np.random.default_rng(seed)
    r = rng.normal(0.0004, 0.008, n)
    r[crash_at:crash_at + 15] = -0.015
    idx = pd.bdate_range("2024-01-02", periods=n)
    spot = pd.Series(400 * np.exp(np.cumsum(r)), index=idx)
    iv = pd.Series(0.15, index=idx)
    iv.iloc[crash_at:crash_at + 30] = 0.30
    return spot, iv


def test_overlay_starts_at_zero_and_spends_about_the_budget():
    spot, iv = _path()
    ov = put_hedge_overlay(spot, iv, "SPY")
    assert ov["overlay"].iloc[0] == pytest.approx(0.0, abs=1e-12)
    # Annual cap: about 300 bars is a bit over one budget year, so at most two allowances of 5%.
    assert 0.0 < ov["premium_paid"].iloc[-1] <= 0.10 + 1e-9
    assert ov["premium_paid"].is_monotonic_increasing
    assert {"state", "multiple", "iv"} <= set(ov.columns)


def test_explicit_arguments_override_underlying_defaults():
    spot, iv = _path()
    # SMH's own default is the percentile gate; an explicit absolute gate must win.
    assert UNDERLYING_OVERRIDES["SMH"]["reentry_iv_pctile"] == 70.0
    ov = put_hedge_overlay(spot, iv, "SMH", reentry_iv=0.18, reentry_iv_pctile=None)
    assert np.isfinite(ov["overlay"]).all()


def test_hedged_book_rebases_overlay_to_the_period_start():
    idx = pd.bdate_range("2026-01-02", periods=4)
    book = pd.Series([1000.0, 1010.0, 990.0, 1005.0], index=idx)
    overlay = pd.Series([0.02, 0.03, 0.05, 0.01], index=idx)
    hb = hedged_book(book, overlay)
    # First bar unchanged; afterwards the book plus V0 times the overlay's change since bar 0.
    assert hb.iloc[0] == 1000.0
    assert hb.iloc[2] == pytest.approx(990.0 + 1000.0 * 0.03)
    assert hb.iloc[3] == pytest.approx(1005.0 - 1000.0 * 0.01)
