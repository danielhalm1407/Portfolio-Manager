"""Offline tests for portutils.analysis.put_price_check (13-04 Task 2)."""

import numpy as np
import pandas as pd
import pytest

from portutils.analysis import put_price_check as ppc
from portutils.strategies.instruments.pricing import black_scholes_put
from portutils.strategies.instruments.vol import synthetic_iv_surface


@pytest.mark.parametrize("spot,strike,tau,vol", [
    (100, 100, 0.25, 0.20), (100, 90, 0.25, 0.35), (100, 80, 0.5, 0.60),
    (440, 440, 0.28, 0.45), (728, 655, 0.30, 0.18),
])
def test_implied_vol_round_trip(spot, strike, tau, vol):
    price = black_scholes_put(spot, strike, tau, vol, rate=0.04, div_yield=0.01)
    iv = ppc.implied_vol_from_put(price, spot, strike, tau, rate=0.04, div_yield=0.01)
    assert abs(black_scholes_put(spot, strike, tau, iv, rate=0.04, div_yield=0.01) - price) < 1e-6


def test_implied_vol_nan_outside_bounds():
    # Below discounted intrinsic: no vol reproduces it.
    assert np.isnan(ppc.implied_vol_from_put(5.0, 80, 100, 0.25))
    # Above the strike bound.
    assert np.isnan(ppc.implied_vol_from_put(150.0, 100, 100, 0.25))
    assert np.isnan(ppc.implied_vol_from_put(np.nan, 100, 100, 0.25))
    assert np.isnan(ppc.implied_vol_from_put(1.0, 100, 100, 0.0))


def test_synthetic_path_tau_and_iv_fed():
    idx = pd.to_datetime(["2026-11-02", "2026-11-03", "2027-03-19", "2027-03-22"])
    spot = pd.Series([700.0, 690.0, 650.0, 640.0], index=idx)
    atm = pd.Series([0.15, 0.20, 0.25, 0.25], index=idx)
    out = ppc.synthetic_put_path(spot, atm, 655.0, "2027-03-19", rate=0.04)
    assert out.loc["2026-11-02", "tau"] == pytest.approx(137 / 365)
    # iv_fed is the surface at the strike, measured against the same day's spot (v2).
    expected = float(synthetic_iv_surface(655.0, 137 / 365, 700.0, base=0.15))
    assert out.loc["2026-11-02", "iv_fed"] == pytest.approx(expected)
    # On and after expiry: not priced.
    assert out.loc["2027-03-19":, "price"].isna().all()


def test_synthetic_path_missing_vol_is_nan():
    idx = pd.to_datetime(["2026-11-02", "2026-11-03"])
    out = ppc.synthetic_put_path(pd.Series([700.0, 690.0], index=idx),
                                 pd.Series([0.15], index=idx[:1]), 655.0, "2027-03-19")
    assert np.isfinite(out["price"].iloc[0]) and np.isnan(out["price"].iloc[1])


def test_daily_close_takes_last_hourly_bar():
    bars = [{"datetime": "20261120 09:30:00 US/Eastern", "close": 1.0},
            {"datetime": "20261120 15:00:00 US/Eastern", "close": 2.0},
            {"datetime": "20261123 10:00:00 US/Eastern", "close": 3.0}]
    d = ppc.daily_close_from_bars(bars)
    assert list(d.index) == list(pd.to_datetime(["2026-11-20", "2026-11-23"]))
    assert list(d) == [2.0, 3.0]
    assert ppc.daily_close_from_bars([]).empty


def test_flag_iv_prints_catches_one_bar_spike_and_cap():
    s = pd.Series([0.24, 0.25, 1.259, 0.247, 0.26, 0.90],
                  index=pd.date_range("2026-11-26", periods=6, freq="B"))
    f = ppc.flag_iv_prints(s)
    assert f.iloc[2] and f.iloc[5]
    assert not f.iloc[[0, 1, 3, 4]].any()
    # A regime change (up and stays up) is not flagged.
    assert not ppc.flag_iv_prints(pd.Series([0.2, 0.2, 0.4, 0.41, 0.42])).any()


def test_window_change_uses_last_value_on_or_before():
    s = pd.Series([10.0, 12.0, 15.0], index=pd.to_datetime(["2026-11-02", "2026-11-04", "2026-11-20"]))
    w = ppc.window_change(s, "2026-11-03", "2026-11-22")
    assert w["start_date"] == pd.Timestamp("2026-11-02") and w["end_date"] == pd.Timestamp("2026-11-20")
    assert w["change"] == pytest.approx(0.5)
    assert np.isnan(ppc.window_change(s, "2026-01-01", "2026-01-02")["change"])


def test_american_put_bounds_and_round_trip():
    # Never below intrinsic, never below the European price, equal to it with no rate or yield.
    am = ppc.american_put(690, 770, 0.33, 0.20, rate=0.0385, div_yield=0.012)
    eu = black_scholes_put(690, 770, 0.33, 0.20, rate=0.0385, div_yield=0.012)
    assert am >= 80.0 - 1e-9 and am >= eu
    assert ppc.american_put(100, 100, 0.25, 0.2, rate=0.0, div_yield=0.0) == pytest.approx(
        black_scholes_put(100, 100, 0.25, 0.2, rate=0.0, div_yield=0.0), abs=0.02)
    # Backing an American vol out of an American price recovers the vol.
    iv = ppc.implied_vol_from_put(am, 690, 770, 0.33, rate=0.0385, div_yield=0.012, american=True)
    assert iv == pytest.approx(0.20, abs=1e-4)
