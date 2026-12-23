"""Offline tests for portutils.console.hedge and the hedge band in sleeve_figure (10-05)."""

import numpy as np
import pandas as pd
import pytest

from portutils.console.chart import sleeve_figure
from portutils.console.hedge import hedge_band, run_overlay


def _path(n=320, seed=3, crash_at=230):
    # A gentle walk then a 20% fall with vol doubling into it: the programme pays premium in the
    # calm part and gets a chance to gain in the fall.
    rng = np.random.default_rng(seed)
    r = rng.normal(0.0004, 0.008, n)
    r[crash_at:crash_at + 15] = -0.015
    idx = pd.bdate_range("2024-01-02", periods=n)
    spot = pd.Series(400 * np.exp(np.cumsum(r)), index=idx)
    iv = pd.Series(0.15, index=idx)
    iv.iloc[crash_at:crash_at + 30] = 0.30
    return spot, iv


@pytest.fixture(scope="module")
def overlay():
    spot, iv = _path()
    return run_overlay(spot, iv, "SPY", 0.05, run_start="2024-01-02")


def test_band_starts_at_zero_in_every_window(overlay):
    for start in (overlay.index[0], overlay.index[100], overlay.index[200]):
        band = hedge_band(overlay, start, overlay.index[-1])
        assert band["pct"].iloc[0] == pytest.approx(0.0, abs=1e-12)
        assert band["premium"].iloc[0] == pytest.approx(0.0, abs=1e-12)
        assert (band["premium"].diff().dropna() >= -1e-12).all()   # premium only accumulates


def test_band_is_a_share_of_the_window_start_value(overlay):
    # hedged_book's definition: the hedge adds V_ws * (ov_t - ov_ws) / equity_ws per V_ws.
    ws = overlay.index[150]
    band = hedge_band(overlay, ws, overlay.index[-1])
    expect = (overlay["overlay"].iloc[-1] - overlay.loc[ws, "overlay"]) / overlay.loc[ws, "equity"]
    assert band["pct"].iloc[-1] == pytest.approx(expect * 100.0)


def test_unknown_underlying_is_refused():
    spot, iv = _path(60)
    with pytest.raises(ValueError, match="implied-vol"):
        run_overlay(spot, iv, "XLE", 0.05, run_start="2024-01-02")


def test_hedged_total_is_unhedged_total_plus_band(overlay):
    # A one-ticker book on the same underlying: the white total line must equal the dashed
    # unhedged line plus the gold band, bar by bar.
    prices = pd.DataFrame({"SPY": _path()[0]})
    tm = pd.DataFrame({"ticker": ["SPY"], "theme": ["Benchmarks"], "order": [0]})
    start, end = prices.index[120], prices.index[-1]
    band = hedge_band(overlay, start, end)
    fig = sleeve_figure(prices, {"SPY": 1.0}, tm, start, end, mode="stack", benchmark=None,
                        hedge=band, hedge_label="SPY puts", total_label="Book total")
    by_name = {}
    for tr in fig.data:
        by_name.setdefault(tr.name, tr)
    hedged = np.asarray(by_name["Book total"].y, dtype=float)
    unhedged = np.asarray(by_name["Book total (unhedged)"].y, dtype=float)
    assert np.allclose(hedged - unhedged, band["pct"].reindex(fig.data[0].x).ffill().fillna(0.0))


def test_no_hedge_leaves_the_figure_unchanged():
    prices = pd.DataFrame({"SPY": _path()[0]})
    tm = pd.DataFrame({"ticker": ["SPY"], "theme": ["Benchmarks"], "order": [0]})
    a = sleeve_figure(prices, {"SPY": 1.0}, tm, prices.index[0], prices.index[-1], mode="stack")
    b = sleeve_figure(prices, {"SPY": 1.0}, tm, prices.index[0], prices.index[-1], mode="stack",
                      hedge=None)
    assert [t.name for t in a.data] == [t.name for t in b.data]
    assert not any("unhedged" in (t.name or "") for t in a.data)


# ---- Built-in hedge views (10-05) -------------------------------------------------------------

def test_three_builtin_hedge_views_are_listed_and_protected():
    from portutils.console import views as V
    names = [v.name for v in V.load_views({})]
    for u in ("SPY", "QQQ", "SMH"):
        name = f"hedge_sleeves with {u} put hedge"
        assert name in names and V.is_builtin(name)
        v = {x.name: x for x in V.load_views({})}[name]
        assert (v.portfolio, v.hedge, v.mode) == ("hedge_sleeves", u, "stack")
    # Built-ins never reach the YAML, and a user view cannot take a built-in's name.
    assert V.user_views_dict(V.load_views({}))["views"] == []
    with pytest.raises(ValueError):
        V.load_views({"views": [{"name": "hedge_sleeves with SPY put hedge"}]})


def test_a_saved_view_round_trips_its_hedge_and_old_views_open_unhedged():
    from portutils.console import views as V
    v = V.View("mine", hedge="SMH", hedge_budget=0.10)
    back = V.from_dict(V.to_dict(v))
    assert (back.hedge, back.hedge_budget) == ("SMH", 0.10)
    assert V.from_dict({"name": "old"}).hedge is None          # saved before 10-05
    assert V.from_dict({"name": "bad", "hedge": "XLE"}).hedge is None
