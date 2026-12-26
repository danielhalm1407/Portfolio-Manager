"""The self-financed policy behind the main put-hedging report and Appendix C (plan 13-08)."""

import numpy as np
import pandas as pd
import pytest

from pipelines import option_grid_extension as ext
from pipelines import option_grid_sweep as sweep
from pipelines import put_hedging_report as report
from portutils.strategies.blotter import cost_basis, positions
from portutils.utils.config import PROJECT_ROOT

REVIEWED = PROJECT_ROOT / "data" / "outputs" / "put_hedge_v2" / "size_and_steps_13_07.csv"


def _market(prices, iv=0.16):
    idx = pd.bdate_range("2008-01-01", periods=len(prices))
    return pd.Series(prices, index=idx, dtype=float), pd.Series(iv, index=idx)


def test_premium_is_paid_by_selling_spy_and_a_sale_buys_it_back():
    # Flat, then a fall that reaches the 8% trigger with the put well above its cost.
    spot, iv = _market([100.0] * 5 + [96.0, 90.0, 84.0, 84.0, 86.0])
    res = sweep.run_funded(0.95, 0.08, spot=spot, iv=iv, quiet=True)
    held = positions(res["blotter"], "SPY", index=spot.index)["units"]
    cash = cost_basis(res["series"], res["blotter"], "SPY")["cash"]
    # The first premium leaves less than one unit, and the sale takes the holding above one.
    assert held.iloc[4] < 1.0 < held.iloc[-1]
    # The strategy holds no cash after either trade, and never owes any.
    assert np.allclose(cash, 0.0, atol=1e-9)
    assert sweep.lowest_cash(res) >= -1e-9
    assert sweep.early_sales(res)["ts"].nunique() == 1


def test_the_cash_comparison_differs_only_in_where_the_proceeds_go():
    spot, iv = _market([100.0] * 5 + [96.0, 90.0, 92.0, 95.0, 97.0])
    spy, cash = (sweep.run_funded(0.95, 0.08, spot=spot, iv=iv, quiet=True, reinvest=r)
                 for r in (True, False))
    day = sweep.early_sales(spy)["ts"].iloc[0]
    assert day == sweep.early_sales(cash)["ts"].iloc[0]
    # Same path up to and including the sale, then the reinvested one moves more with SPY.
    a, b = (r["series"]["equity"].astype(float) for r in (spy, cash))
    assert np.allclose(a.loc[:day], b.loc[:day])
    assert a.iloc[-1] > b.iloc[-1]


def test_energy_bought_by_selling_the_index_is_worth_nothing_extra_when_they_move_together():
    # With XLE identical to the index, swapping one for the other must change nothing. Paying for it
    # with a free loan, as before 13-08, would have added a second position.
    spot, _ = _market([100.0, 104.0, 98.0, 107.0])
    spend = pd.Series([2.0, 1.0], index=spot.index[[0, 2]])
    assert np.allclose(ext.diversifier_equity(spot, spot, spend), spot)


@pytest.mark.skipif(not (REVIEWED.exists() and report.FRESH_VARIANTS.exists()),
                    reason="needs the saved one-year windows")
def test_the_pages_agree_with_appendix_d_on_every_one_year_window():
    reviewed = pd.read_csv(REVIEWED, low_memory=False)
    reviewed = reviewed[(reviewed["period"] == "window") & (reviewed["size"] == sweep.HEDGE_SIZE)]
    starts, variants = pd.read_csv(report.FRESH_STARTS), pd.read_csv(report.FRESH_VARIANTS)
    at = lambda d, t: d[np.isclose(d["floor"], report.STRIKE)  # noqa: E731
                        & np.isclose(d["monetise_drawdown"], t)]
    ours = {"all at 8%, SPY": starts[starts["set"] == "252"],
            "V1, cash": at(variants[variants["set"] == "cash"], 0.08),
            "step down, SPY": at(variants[variants["set"] == "step"], 0.05),
            "step 8%, SPY": at(variants[variants["set"] == "step"], 0.08)}
    for rule, mine in ours.items():
        theirs = reviewed[reviewed["rule"] == rule].set_index("start")
        mine = mine.set_index("start")
        assert len(mine) == len(theirs) == 237
        for col in ("ret", "dd"):
            assert np.allclose(mine[col], theirs[col].reindex(mine.index), atol=1e-9), (rule, col)


@pytest.mark.skipif(not report.FRESH_GRID.exists(), reason="needs the saved grid")
def test_a_trigger_that_never_fires_leaves_the_deeper_ones_on_the_same_path():
    grid = pd.read_csv(report.FRESH_GRID)
    row = grid[~grid["fired"].astype(bool) & np.isclose(grid["monetise_drawdown"].fillna(-1), 0.15)].iloc[0]
    direct = report._fresh_score(("grid", row["floor"], 0.15, row["start"], row["end"]))
    assert direct["ret"] == pytest.approx(row["ret"]) and direct["dd"] == pytest.approx(row["dd"])


def test_every_strike_spends_the_same_premium():
    # The comparison of strikes rests on this: a deeper put is cheaper, so more of them are bought.
    spot, iv = _market([100.0] * 6)
    spent, held = [], []
    for strike in (0.70, 0.80, 0.90, 0.95):
        buy = sweep.run_funded(strike, 0.08, spot=spot, iv=iv, quiet=True)["blotter"]
        buy = buy[buy["symbol"] != sweep.UNDERLYING].iloc[0]
        spent.append(float(buy["notional"]))
        held.append(float(buy["qty"]))
    assert np.allclose(spent, spent[0])
    assert held == sorted(held, reverse=True)
    assert held[-1] == pytest.approx(sweep.HEDGE_SIZE)


@pytest.mark.skipif(not ext.ENERGY_PATH.exists(), reason="needs prices")
def test_energy_prices_reach_the_last_day_of_the_study():
    energy, spot = ext.load_energy(), sweep.load_full()[0]
    assert energy.index.is_unique and energy.index[-1] >= spot.index[-1]
    # Held flat was the old fault: the later days must move.
    assert energy.loc["2026-09-21":].diff().abs().gt(0).mean() > 0.9


def test_a_chart_of_many_strikes_opens_on_two():
    import pipelines.option_grid_figures as gridfig
    spot, iv = _market([100.0, 101.0, 99.0, 102.0])
    runs = {f"{k:.2f}x strike": sweep.run_funded(k, 0.08, spot=spot, iv=iv, quiet=True)
            for k in (0.80, 0.85, 0.90, 0.95)}
    opened = lambda fig: {t.legendgroup for t in fig.data  # noqa: E731
                          if t.legendgroup in runs and t.visible != "legendonly"}
    assert opened(gridfig.fig_moneyness_stack(runs, spot, positions=True)) == {"0.80x strike", "0.95x strike"}
    # Two strikes are few enough to show together, whichever they are.
    two = {k: runs[k] for k in ("0.85x strike", "0.90x strike")}
    assert opened(gridfig.fig_moneyness_stack(two, spot, positions=True)) == set(two)


@pytest.mark.skipif(not ext.ENERGY_PATH.exists(), reason="needs prices")
def test_smh_puts_follow_smh_and_reopen_on_a_full_year_of_its_volatility():
    from pipelines.option_monetisation_batch import load_window
    spot, iv = load_window("SMH")
    res = ext._run_2026("SMH", 0.90, 0.08)
    sold, bought = sweep.early_sales(res)["ts"].unique(), None
    level = ext.reentry_level("SMH")
    fills = res["blotter"][res["blotter"]["symbol"] != "SMH"]
    opens = fills[fills["side"] > 0]["ts"]
    assert len(sold)
    for day in sold:
        bought = opens[opens < day].max()
        # The trigger is SMH's own fall since these puts were bought, and the hover says so.
        assert spot[day] / spot[bought] - 1 <= -0.08
        detail = res["series"]["trade_detail"][day]
        assert "SMH fall" in detail and "SPY" not in detail
        later = opens[opens > day]
        if len(later):
            again = later.min()
            assert iv[again] <= np.percentile(iv.loc[:again].iloc[-252:], 70) + 1e-12
            assert level[again] == pytest.approx(np.percentile(iv.loc[:again].iloc[-252:], 70))
            # It reopened on the first day the gate allowed, not later.
            waited = level.loc[day:again].iloc[1:-1]
            assert (iv.reindex(waited.index) > waited).all()


@pytest.mark.skipif(not report.FRESH_GRID.exists(), reason="needs the saved one-year windows")
def test_the_strike_chart_shows_medians_by_type_and_the_spread_over_all_windows():
    import pipelines.option_grid_figures as gridfig
    grid = report.fresh_grid()
    at = grid[np.isclose(grid["monetise_drawdown"].fillna(-1), report.TRIGGER)]
    fig = report.fig_median_spline(grid)
    line = lambda start: next(t for t in fig.data if t.name.startswith(start))  # noqa: E731
    by = at.groupby("floor")["score"]
    assert np.allclose(line("Median, all").y, by.median())
    for kind in ("drawdown", "mixed", "calm"):
        assert np.allclose(line(f"Median, {kind}").y, at[at["kind"] == kind].groupby("floor")["score"].median())
    for name, want in (("Best", by.max()), ("Worst", by.min()), ("90th", by.quantile(.9)), ("10th", by.quantile(.1))):
        assert np.allclose(line(name).y, want)
    # The markers are one colour, so texture alone has to tell the types apart.
    medians = [t for t in fig.data if t.name.startswith("Median")]
    assert len({t.marker.color for t in medians}) == 1
    assert len({(t.marker.symbol, (t.meta or {}).get("texture")) for t in medians}) == len(gridfig.KIND_TEXTURE)
    # The legend reads medians, then the spread, then the curves. Mixed and the extremes start hidden.
    points = sorted((t for t in fig.data if t.mode == "markers"), key=lambda t: t.legendrank)
    assert [t.name.split(" (")[0] for t in points] == [
        "Median, all windows", "Median, drawdown windows", "Median, mixed windows", "Median, calm windows",
        "90th percentile", "10th percentile", "Best window", "Worst window"]
    assert [t.name.split()[0] + " " + t.name.split()[1] for t in points if t.visible == "legendonly"] == [
        "Median, mixed", "Best window", "Worst window"]
    assert min(t.legendrank for t in fig.data if t.mode == "lines" and t.showlegend is not False) > 14


def test_event_labels_that_would_touch_are_put_on_different_rows():
    import pipelines.option_grid_figures as gridfig
    day = pd.Timestamp
    lo, hi = day("2026-01-02"), day("2026-12-24")
    drawn = [(day("2026-03-01"), "War begins"), (day("2026-06-14"), "A fairly long label on an event"),
             (day("2026-06-17"), "Another long label"), (day("2026-06-18"), "A hidden one")]
    rows = gridfig._label_rows(drawn, [True, True, True, False], lo, hi)
    assert rows == [0, 0, 1, 2]
    # A hidden category never moves a visible label.
    assert gridfig._label_rows(drawn, [True, False, True, True], lo, hi)[2] == 0


@pytest.mark.skipif(not report.FRESH_GRID.exists(), reason="needs saved prices")
def test_the_named_windows_start_their_own_hedge():
    named = sweep.named_windows()
    for window, (start, _end, _kind) in sweep.scoring.INDICATIVE_WINDOWS.items():
        series = named["runs"][window][0.90]["series"]
        # The first day holds one unit of SPY and no put, and the first put is bought afterwards.
        assert series.index[0] >= pd.Timestamp(start) and series["equity"].iloc[0] == series["spot"].iloc[0]
    # The GFC window is the crisis the main report follows.
    row = named["scores"].query("window == 'GFC 2007-2009' and floor == 0.9").iloc[0]
    crisis = report._stats(report.fresh_run(0.90, 0.08, *report.PERIODS["crisis"][1:])["series"])
    assert row["ret"] == pytest.approx(crisis["ret"]) and row["score"] == pytest.approx(crisis["score"])
