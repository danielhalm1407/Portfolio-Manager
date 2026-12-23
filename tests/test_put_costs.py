"""Spike damping and bid/ask on the put hedge (put hedge V2, step 2)."""

import numpy as np
import pytest

import pipelines.option_grid_sweep as sweep
from portutils.strategies.instruments.vol import (SPIKE_LEVEL, SPIKE_SPEED, damp_spike,
                                                  synthetic_iv_surface)
from test_premium_funding import _cash_path, _market


def _run(**kw):
    spot, iv = _market()
    return sweep.run_config(floor=0.90, monetise_drawdown=0.08, spot=spot, iv=iv, quiet=True,
                            fund_premium=True, **kw)


def _puts(res):
    return res["blotter"][res["blotter"]["symbol"] != "SPY"].reset_index(drop=True)


def test_damping_leaves_calm_and_short_options_alone():
    assert damp_spike(0.12, 0.25) == 0.12
    assert damp_spike(SPIKE_LEVEL, 0.25) == SPIKE_LEVEL
    assert damp_spike(0.40, 1 / 12) == pytest.approx(0.40)
    # Longer options are lifted by less, but still lifted.
    assert SPIKE_LEVEL < damp_spike(0.40, 0.35) < damp_spike(0.40, 0.20) < 0.40


def test_damping_matches_the_listed_put_at_the_november_trough():
    # SPY 695 put, 20 Nov 2026: spot 689.81, 30-day vol 0.3039. The listed price implied 0.2265.
    fed = lambda base: float(synthetic_iv_surface(695, 0.3260, 689.81, base=base))  # noqa: E731
    assert fed(0.3039) == pytest.approx(0.336, abs=0.001)
    assert fed(damp_spike(0.3039, 0.3260)) == pytest.approx(0.2265, abs=0.02)


def test_spread_is_paid_on_buys_and_early_sales_only():
    mid, cost = _run(), _run(half_spread=0.02)
    a, b = _puts(mid), _puts(cost)
    assert list(a["symbol"]) == list(b["symbol"]) and list(a["ts"]) == list(b["ts"])
    ratio = b["price"] / a["price"]
    np.testing.assert_allclose(ratio[a["side"] > 0], 1.02)
    # An early sale turns the rule flat that day; every other sale is a settlement at expiry.
    state = mid["series"]["state"].astype(str)
    early = (a["side"] < 0) & (a["ts"].map(state) == "FLAT")
    settled = (a["side"] < 0) & ~early & (a["price"] > 0)
    assert early.any()
    np.testing.assert_allclose(ratio[early], 0.98)
    np.testing.assert_allclose(ratio[settled], 1.0)
    # The funding sale covers the dearer price: still no borrowing, and the hedge is worth less.
    assert _cash_path(cost).min() >= -1e-6
    assert cost["series"]["equity"].iloc[-1] < mid["series"]["equity"].iloc[-1]


def test_damping_lowers_only_sales_made_in_a_spike():
    def early_sales(res):
        # Settlements at expiry are left out: they are worth their exercise value whatever the vol.
        puts, state = _puts(res), res["series"]["state"].astype(str)
        sales = puts[(puts["side"] < 0) & (puts["ts"].map(state) == "FLAT")].set_index("ts")
        return sales["price"], res["series"]["iv"].astype(float).reindex(sales.index)

    (plain, iv), (damped, _) = early_sales(_run()), early_sales(_run(spike_speed=SPIKE_SPEED))
    assert list(plain.index) == list(damped.index)
    spike = iv > SPIKE_LEVEL
    # The test market sells both in the spike and outside it, so each half checks something.
    assert spike.any() and (~spike).any()
    assert (damped[spike] < plain[spike]).all()
    np.testing.assert_allclose(damped[~spike], plain[~spike])


def test_defaults_are_off():
    rule = _run()["rule"]
    assert rule.spike_speed is None and rule.half_spread == 0.0
