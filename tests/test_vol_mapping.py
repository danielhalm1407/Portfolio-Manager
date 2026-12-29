"""VIX standing in for SPY's implied volatility: fitted honestly, judged on the plan's limits (11-04, AC-2)."""

import numpy as np
import pandas as pd
import pytest

from pipelines import put_hedging_report as report
from pipelines import vol_mapping_check as check
from portutils.analysis import vol_mapping as vm

DAYS = pd.bdate_range("2010-01-01", periods=400)
PROXY = pd.Series(.20 + .05 * np.sin(np.arange(400) / 9), index=DAYS)


@pytest.mark.parametrize("method, target", [("ratio", .85 * PROXY), ("join", .85 * PROXY), ("line", .01 + .8 * PROXY)])
def test_an_exact_relation_is_recovered(method, target):
    mapped, _ = vm.cross_fit(target, PROXY, method)
    pd.testing.assert_series_equal(mapped, target, check_names=False, check_freq=False)


@pytest.mark.parametrize("method", vm.METHODS)
def test_each_half_uses_only_the_other(method):
    target = .85 * PROXY
    changed = target.copy()
    changed.iloc[:200] *= 1.3
    before, after = (vm.cross_fit(t, PROXY, method)[0] for t in (target, changed))
    # A change in the first half moves the second half's mapping, and never its own.
    pd.testing.assert_series_equal(before.iloc[:200], after.iloc[:200])
    assert (after.iloc[200:] > before.iloc[200:]).all()


def test_the_join_takes_the_nearest_day():
    target = PROXY * np.linspace(.8, .9, 400)
    _, fits = vm.cross_fit(target, PROXY, "join")
    ratio = target / PROXY
    assert fits["first"]["slope"] == pytest.approx(ratio.iloc[200])
    assert fits["second"]["slope"] == pytest.approx(ratio.iloc[199])


def test_days_left_out_do_not_touch_the_fit_and_are_still_mapped():
    target = .01 + .8 * PROXY
    bad = target.copy()
    bad.iloc[[50, 300]] = 1.0
    mapped, _ = vm.cross_fit(bad, PROXY, "line", DAYS[[50, 300]])
    pd.testing.assert_series_equal(mapped, target, check_names=False, check_freq=False)


def test_only_the_named_days_are_replaced():
    bad = .85 * PROXY
    bad.iloc[50] = .9
    fixed = vm.replace_days(bad, PROXY, [DAYS[50]])
    assert fixed.iloc[50] == pytest.approx(.85 * PROXY.iloc[50]) and bad.iloc[50] == .9
    pd.testing.assert_series_equal(fixed.drop(DAYS[50]), bad.drop(DAYS[50]))


def test_the_limits_are_the_plans():
    ref = pd.DataFrame({"score": [1.0, 1.1, 1.2], "bad_dd": [.30, .20, .25]}, index=list("abc"))
    assert check.judge(ref + [.019, .009], ref)[1]["pass"]
    assert not check.judge(ref + [.021, 0], ref)[1]["score"]
    assert not check.judge(ref + [0, .011], ref)[1]["drawdown"]
    assert not check.judge(ref.assign(score=[1.0, 1.2, 1.1]), ref)[1]["order"]


@pytest.mark.skipif(not (check.STORE / "long_history_close.parquet").exists(), reason="the long history is not built")
def test_no_day_before_2006_and_the_measured_series_is_the_default():
    measured, vix, suspect, factor = check.inputs()
    assert measured.index[0] == check.FIRST_DAY == vix.index[0] and len(suspect) == 11
    assert factor == pytest.approx(.927, abs=.001)
    job = ("x", .9, .08, "2008-03-03", "2009-03-02", "step")
    assert report._fresh_score(job) == report._fresh_score(job, iv=measured)
    assert report._fresh_score(job, iv=1.2 * measured)["ret"] != report._fresh_score(job)["ret"]
