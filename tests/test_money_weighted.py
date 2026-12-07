"""
Money-weighted / gross return tests (plan 10-07).

Hand-worked numbers first, then the identities the console relies on: contributions add up to
the total on every bar, and a book with no flows gives the same answer on all three bases.
"""

import numpy as np
import pandas as pd
import pytest

from portutils.analysis.money_weighted import (
    gross_path, irr, modified_dietz_path, return_paths, twr_path,
)
from portutils.portfolio import ConstantMixRule, PortfolioSimulator
from portutils.portfolio.run_records import records_from_simulator

IDX = pd.date_range("2026-01-01", periods=11, freq="D")


def _two_flow_case():
    # Day 0: 100 held. Day 5: 100 more bought. Day 10: worth 220. P&L = 220 - 100 - 100 = 20.
    value = pd.Series(np.linspace(100, 110, 11), index=IDX)
    value.iloc[5:] += 100
    value.iloc[-1] = 220.0
    flows = pd.Series(0.0, index=IDX)
    flows.iloc[5] = 100.0
    # Two legs whose cumulative P&L ends at 12 and 8 (sum 20), moving with the book.
    pnl_total = value - 100 - flows.cumsum()
    legs = pd.DataFrame({"A": 0.6 * pnl_total, "B": 0.4 * pnl_total})
    return value, flows, legs


def test_modified_dietz_hand_worked():
    value, flows, legs = _two_flow_case()
    total, contrib = modified_dietz_path(value, flows, legs)
    # D = 100 + 100 * (10 - 5) / 10 = 150, so R = 20 / 150.
    assert total.iloc[-1] == pytest.approx(20 / 150)
    assert contrib.iloc[-1].sum() == pytest.approx(20 / 150)
    assert contrib.iloc[-1]["A"] == pytest.approx(12 / 150)


def test_gross_is_pnl_over_start_value_and_exceeds_mwrr_after_a_buy_in():
    value, flows, legs = _two_flow_case()
    gross, contrib = gross_path(value, flows, legs)
    assert gross.iloc[-1] == pytest.approx(0.20)
    assert contrib.iloc[-1].sum() == pytest.approx(0.20)
    mwrr, _ = modified_dietz_path(value, flows, legs)
    # The buy-in raised P&L without raising V0: gross overstates against money-weighted.
    assert gross.iloc[-1] > mwrr.iloc[-1]


def test_contributions_sum_to_total_every_bar():
    value, flows, legs = _two_flow_case()
    for basis in ("mwrr", "gross"):
        total, contrib = return_paths(value, flows, legs, basis=basis)
        np.testing.assert_allclose(contrib.sum(axis=1), total, atol=1e-12)


def test_exact_irr_is_close_to_modified_dietz():
    value, flows, _ = _two_flow_case()
    md, _ = modified_dietz_path(value, flows)
    assert irr(value, flows) == pytest.approx(md.iloc[-1], abs=2e-3)


def test_window_start_rebases():
    value, flows, legs = _two_flow_case()
    total, contrib = modified_dietz_path(value, flows, legs, start=IDX[5])
    # From day 5 (after the buy, worth 207.5) to day 10 (220) with no flows in between.
    assert total.iloc[0] == 0.0
    assert total.iloc[-1] == pytest.approx(220 / value.iloc[5] - 1)


def test_gross_undefined_when_window_starts_empty():
    value = pd.Series([0.0, 100.0, 110.0], index=IDX[:3])
    flows = pd.Series([0.0, 100.0, 0.0], index=IDX[:3])
    gross, _ = gross_path(value, flows)
    assert gross.isna().all()


def test_no_flow_book_agrees_on_all_three_bases():
    # A daily-rebalanced constant mix: self-financing after its opening purchase, so a window
    # starting after bar 0 has no external flows and the three bases must agree.
    idx = pd.date_range("2026-01-01", periods=60, freq="D")
    a = 100 * np.cumprod(1 + 0.01 * np.sin(np.arange(60) / 3))
    b = 50 * np.cumprod(1 + 0.008 * np.cos(np.arange(60) / 4))
    sim = PortfolioSimulator(pd.DataFrame({"SPY": a, "KMLM": b}, index=idx),
                             [ConstantMixRule({"SPY": 0.6, "KMLM": 0.4}, every=1)],
                             starting_capital=1_000_000.0)
    sim.run()
    rec = records_from_simulator(sim, {"name": "mix"})
    value = rec["totals"]["mark_value"]
    flows = rec["totals"]["net_flow"]
    # Self-financing up to float dust.
    assert flows.iloc[1:].abs().max() < 1e-6 * value.iloc[0]
    start = idx[1]
    mw, _ = modified_dietz_path(value, flows, start=start)
    gr, _ = gross_path(value, flows, start=start)
    tw = twr_path(value, flows, start=start)
    np.testing.assert_allclose(mw, tw, atol=1e-9)
    np.testing.assert_allclose(gr, tw, atol=1e-9)


def test_copper_example_from_the_docs():
    # $100 at the start, +10% to $110, $40 added at mid-year, +20% to $180.
    idx = pd.to_datetime(["2026-01-01", "2026-07-02", "2027-01-01"])
    value = pd.Series([100.0, 150.0, 180.0], index=idx)
    flows = pd.Series([0.0, 40.0, 0.0], index=idx)
    gross, _ = gross_path(value, flows)
    md, _ = modified_dietz_path(value, flows)
    assert gross.iloc[-1] == pytest.approx(0.40)                  # return on start value
    assert md.iloc[-1] == pytest.approx(40 / 120, abs=1e-3)        # Modified Dietz 33.3%
    assert irr(value, flows) == pytest.approx(0.3374, abs=2e-3)    # exact MWRR 33.7%
    # Time-weighted: 1.10 x 1.20 - 1 = 32%, with the mid-year bar's value taken after the buy.
    tw_value = pd.Series([100.0, 110.0, 110.0 + 40.0, 180.0],
                         index=pd.to_datetime(["2026-01-01", "2026-07-01", "2026-07-02", "2027-01-01"]))
    tw_flows = pd.Series([0.0, 0.0, 40.0, 0.0], index=tw_value.index)
    assert twr_path(tw_value, tw_flows).iloc[-1] == pytest.approx(0.32)


def test_twr_floor_stops_an_empty_book_zeroing_the_path():
    # A book written down to nothing, then started again with fresh money: the day after the
    # empty spell must not chain a -100% into the rest of the path.
    idx = pd.date_range("2026-01-01", periods=6, freq="D")
    value = pd.Series([100.0, 0.93, 0.0, 0.0, 500.0, 550.0], index=idx)
    flows = pd.Series([0.0, -99.0, 0.0, 0.0, 500.0, 0.0], index=idx)
    floor_path = twr_path(value, flows, floor=10.0)
    assert floor_path.iloc[-1] > -0.5
    assert floor_path.iloc[-1] == pytest.approx((1 + (0.93 + 99.0) / 100 - 1) * 1.1 - 1, abs=1e-9)
