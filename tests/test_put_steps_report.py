"""Appendix D.2: the step-down grid is the same rule as before, honestly run, and drawn as tested (13-09)."""

import numpy as np
import pandas as pd
import pytest

from pipelines import put_hedging_report as report
from pipelines import put_hedging_steps_report as steps

pytestmark = pytest.mark.skipif(not report.FRESH_STEPS.exists(), reason="the grid has not been run")
KEY = ["floor", "monetise_drawdown", "start"]
NUMBERS = ["ret", "dd", "spy_ret", "spy_dd", "score", "sales", "units_end"]


@pytest.fixture(scope="module")
def grid():
    return pd.read_csv(report.FRESH_STEPS)


def test_the_two_triggers_already_reviewed_are_unchanged(grid):
    old = pd.read_csv(report.FRESH_VARIANTS)
    old = old[old["set"] == "step"].set_index(KEY)[NUMBERS].sort_index()
    new = grid[grid["monetise_drawdown"].isin(report.STEP_TRIGGERS)].set_index(KEY)[NUMBERS].sort_index()
    assert len(old) == 2 * 13 * 237
    pd.testing.assert_frame_equal(new, old, check_exact=False, rtol=1e-9)


def test_every_strike_trigger_and_window_is_there_once(grid):
    assert len(grid) == 13 * 12 * 237 and not grid.duplicated(KEY).any()
    assert set(grid["variant"]) == {"step"} and not grid["blind_roll"].any()
    # A step always buys the next put on the same day, so there is never a day without one.
    assert (grid["flat_days"] == 0).all()


def test_rows_copied_from_a_shallower_trigger_equal_a_rerun(grid):
    idle = grid[~grid["fired"]].sample(6, random_state=1)
    for row in idle.itertuples():
        again = report._fresh_score(("step", row.floor, row.monetise_drawdown, row.start, row.end, "step"))
        assert not again["fired"]
        np.testing.assert_allclose([again[c] for c in NUMBERS], [getattr(row, c) for c in NUMBERS])


def test_outcomes_are_the_levels_of_the_windows_themselves():
    d = steps.grids()["step"]
    part = d[np.isclose(d[steps.X], .90) & np.isclose(d[steps.Y], .05)]
    levels = steps.slice_levels({"Step": part}, steps.Y)
    at = levels[(levels.rule == "Step") & (levels.market == "All")].set_index(["measure", "outcome"])["value"]
    # One window in ten is worse: a low score and equity, a high drawdown.
    assert at["score", "Worst 10%"] == pytest.approx(np.quantile(part["score"], .1))
    assert at["dd", "Worst 20%"] == pytest.approx(np.quantile(part["dd"], .8))
    assert at["equity", "Worst"] == pytest.approx(100 * (1 + part["ret"].min()))
    spy = levels[(levels.rule == "SPY") & (levels.market == "All")].set_index(["measure", "outcome"])["value"]
    assert spy["dd", "Worst 10%"] == pytest.approx(np.quantile(part["spy_dd"], .9))


def test_the_curves_and_surfaces_stay_close_to_what_was_tested():
    d = steps.grids()["step"]
    cells, _ = steps.surfaces(d)
    for c in cells.values():
        assert len(c) == 13 * 12
        fit, _ = steps.log_surface(c)
        miss = np.abs(fit.predict(c[steps.X], c[steps.Y]) - c["score"])
        assert miss.max() < 0.08 and miss.mean() < 0.02


@pytest.mark.skipif(not report.FRESH_STEP_CASH.exists(), reason="the steps have not been counted")
def test_the_step_counts_describe_the_same_runs(grid):
    cash = pd.read_csv(report.FRESH_STEP_CASH).set_index(["monetise_drawdown", "start"]).sort_index()
    same = grid[grid["floor"] == report.STRIKE].set_index(["monetise_drawdown", "start"]).sort_index()
    assert len(cash) == 12 * 237
    pd.testing.assert_series_equal(cash["score"], same["score"])
    # A window has cash moved into SPY only if it has a step, and a step never takes cash out.
    assert ((cash["released"] > 0) == (cash["steps"] > 0)).all()
    assert (cash["held_back"] <= cash["past"]).all()


@pytest.mark.skipif(not report.FRESH_SIZES.exists(), reason="the budgets have not been run")
def test_the_full_budget_equals_the_earlier_grids(grid):
    sizes = pd.read_csv(report.FRESH_SIZES)
    assert len(sizes) == len(report.NEAR_SIZES) * len(report.NEAR_STRIKES) * len(report.NEAR_RULES) * 237
    earlier = {"step": grid, "spy": pd.read_csv(report.FRESH_GRID)}
    for rule, (trigger, variant) in report.NEAR_RULES.items():
        new = sizes[(sizes["set"] == rule) & (sizes["size"] == 0.75)]
        old = earlier[variant]
        old = old[old["floor"].isin(report.NEAR_STRIKES)
                  & (old["monetise_drawdown"].isna() if trigger is None else old["monetise_drawdown"].eq(trigger))]
        at = ["floor", "start"]
        pd.testing.assert_frame_equal(new.set_index(at)[NUMBERS].sort_index(), old.set_index(at)[NUMBERS].sort_index())


def test_a_smaller_budget_buys_a_smaller_hedge():
    window = ("2017-02-01", "2018-01-31")
    # A calm year, so that every put expires and the cost is the premium alone.
    cost = [(lambda r: r["spy_ret"] - r["ret"])(report._fresh_score(("step 8%", 1.0, .08, *window, "step", size)))
            for size in (.25, .5, .75)]
    assert 0 < cost[0] < cost[1] < cost[2]
