"""Selling the put hedge in steps, with the proceeds put into SPY (plan 13-06)."""

import numpy as np
import pytest

import pipelines.option_grid_sweep as sweep
from portutils.strategies.rules.options import SteppedPutRule
from test_premium_funding import _cash_path, _market

STEP = 0.05


def _run(mode=None, spread=0.0, **kw):
    spot, iv = _market()
    if mode:
        kw.update(rule_cls=SteppedPutRule, step_mode=mode, monetise_min_multiple=1.0)
    return sweep.run_config(floor=0.90, monetise_drawdown=STEP, spot=spot, iv=iv, quiet=True,
                            fund_premium=True, reinvest=True, half_spread=spread, **kw)


def _steps(res, action="close"):
    events = res["rule"].events_frame()
    return events[(events["reason"] == "step") & (events["action"] == action)]


@pytest.mark.parametrize("mode", ["slice", "down"])
def test_each_step_needs_a_further_fall_and_a_put_worth_its_cost(mode):
    res = _run(mode)
    steps, spot = _steps(res), res["spot"]
    assert len(steps) >= 3
    assert (steps["multiple"] >= 1.0).all() and (steps["drawdown"] >= STEP).all()
    # Between two steps the reference is the highest close since the earlier one.
    for a, b in zip(steps["ts"], steps["ts"].iloc[1:]):
        assert spot[b] <= (1 - STEP) * spot[a:b].max() + 1e-9
    # Daily checking: the crash produces steps closer together than one 63-day period.
    assert steps["bar"].diff().min() < 63


def test_slices_are_thirds_of_what_was_bought_and_nothing_is_bought_back():
    res = _run("slice")
    assert len(_steps(res, "open")) == 0
    events = res["rule"].events_frame()
    for symbol, sold in _steps(res).groupby("symbol"):
        bought = events[(events["symbol"] == symbol) & (events["action"] == "open")]["qty"].sum()
        np.testing.assert_allclose(sold["qty"], -bought / 3)
        assert len(sold) <= 3


def test_step_down_lowers_the_strike_keeps_the_expiry_and_releases_money():
    res = _run("down", spread=0.02)
    sold, bought = _steps(res), _steps(res, "open")
    assert list(sold["bar"]) == list(bought["bar"])
    assert (bought["strike"].to_numpy() < sold["strike"].to_numpy()).all()
    assert (bought["price"].to_numpy() < sold["price"].to_numpy()).all()
    np.testing.assert_allclose(bought["qty"], -sold["qty"])
    expiry = lambda s: s.str.split("@b").str[1].tolist()  # noqa: E731
    assert expiry(sold["symbol"]) == expiry(bought["symbol"])


@pytest.mark.parametrize("mode", [None, "slice", "down"])
def test_no_borrowing_and_no_idle_cash(mode):
    # Rebuilt from the fills. Cash is zero after every trade, once SPY is bought on the first day.
    cash = _cash_path(_run(mode, spread=0.02))
    np.testing.assert_allclose(cash, 0.0, atol=1e-6)


@pytest.mark.parametrize("mode", ["slice", "down"])
def test_equity_equals_holdings(mode):
    res = _run(mode, spread=0.02)
    spy = res["blotter"][res["blotter"]["symbol"] == "SPY"]
    last, rule = res["spot"].iloc[-1], res["rule"]
    puts = sum(e["qty"] * rule._price(e, last) for e in rule._legs)
    assert res["series"]["equity"].iloc[-1] == pytest.approx(
        (spy["side"] * spy["qty"]).sum() * last + puts, abs=1e-6)


def test_reinvesting_is_off_by_default_and_needs_funding():
    spot, iv = _market()
    kw = dict(floor=0.90, monetise_drawdown=0.08, spot=spot, iv=iv, quiet=True)
    assert _cash_path(sweep.run_config(fund_premium=True, **kw)).max() > 1.0
    with pytest.raises(ValueError):
        sweep.run_config(reinvest=True, **kw)
