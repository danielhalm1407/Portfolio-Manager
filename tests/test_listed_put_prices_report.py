"""Appendix A.2: the page prices puts as the report does, and its sentences match the saved data (13-10)."""

import pytest

from pipelines import listed_put_prices_report as page
from pipelines import option_grid_sweep as sweep
from portutils.strategies.attribution import put_value
from portutils.strategies.instruments.vol import SPIKE_SPEED


def test_model_is_the_reports_own_pricer():
    # Recomputed from the raw inputs, so the page cannot drift from the pricer behind the results.
    d = page.paths("SPY 0.90×")
    day = page.pd.Timestamp(page.END)
    atm = page.pd.read_parquet(page.PROCESSED / "iv_long_history.parquet")["SPY"].loc[day]
    spot, tau = d.loc[day, "spot"], (page.EXPIRY - day).days / 365
    price, iv = put_value(spot, 695, tau, atm, spot, rate=sweep.RATE, div_yield=sweep.DIV_YIELD,
                          spike_speed=SPIKE_SPEED)
    assert d.loc[day, "model"] == pytest.approx(price) and d.loc[day, "iv_model"] == pytest.approx(iv)


def test_strikes_match_the_recorded_listed_changes():
    # The probe's note recorded these changes with each strike, which ties each contract id to its put.
    v = page.values()
    assert [v[f"{k}_listed"] for k in ("spy_090", "spy_100", "qqq_090", "smh_090")] == [
        "186%", "153%", "168%", "188%"]


def test_qqq_error_day_has_no_modelled_price_and_keeps_the_listed_one():
    row = page.paths("QQQ 0.90×").loc["2026-11-30"]
    assert page.pd.isna(row["model"]) and row["listed"] > 0


def test_every_line_has_one_working_switch():
    fig = page.fig_put("SMH 0.90×")
    keys = [t.meta["key"] for t in fig.data if "key" in t.meta]
    assert sorted(keys) == sorted(page.LINES)
    assert all(set(t.meta["keys"]) <= set(keys) for t in fig.data)
