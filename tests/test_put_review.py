"""Regression tests for the opt-in 13-07 rules and the shared marker text."""
import pandas as pd
import pytest

from pipelines import option_grid_sweep as sweep
from portutils.strategies.rules.options import SteppedPutRule
from portutils.strategies.blotter import put_trade_details


def run(prices, mode="down", iv=.44):
    idx = pd.bdate_range("2008-01-01", periods=len(prices))
    return sweep.run_config(spot=pd.Series(prices, index=idx, dtype=float),
                            iv=pd.Series(iv, index=idx), quiet=True, fund_premium=True,
                            reinvest=True, rule_cls=SteppedPutRule, step_mode=mode,
                            purchase_reference=True, half_spread=.02,
                            monetise_drawdown=.05, monetise_min_multiple=1.)


def test_purchase_reference_survives_rally_and_resets_at_expiry():
    res = run([100]*64 + [96, 94, 105, 93, 89])
    t = put_trade_details(res["series"], res["blotter"], "SPY", .05)
    assert list(t.event) == ["OPEN", "ROLL", "STEP"]
    assert t.iloc[-1].anchor == 96
    assert t.iloc[-1].trigger_fall == pytest.approx(1-89/96)
    assert t.iloc[-1].exit_multiple == pytest.approx(t.iloc[-1].multiple)
    assert "Replacement" in t.iloc[-1].detail and "Replacement" not in t.iloc[0].detail
    assert t.iloc[-1].option_cash > 0 and t.iloc[-1].realised > 0
    assert "0 sessions left" in t.iloc[1].detail


@pytest.mark.parametrize("cheap", [True, False])
def test_final_third_waits_for_gate_or_timeout(cheap):
    iv = [.44]*135
    if cheap:
        iv[70] = .17
    res = run([100, 100, 90, 80]+[70]*131, "slice", iv)
    s = res["series"]
    assert s.state.iloc[4] == "FLAT"
    end = 70 if cheap else 130
    assert s.state.iloc[4:end].eq("FLAT").all()
    assert s.state.iloc[end] == "HEDGED"
    t = put_trade_details(s, res["blotter"], "SPY", .05, True)
    assert "final third" in t.iloc[3].detail
    assert "Reopen" in t.iloc[4].detail


def test_guard_uses_bid_over_ask_and_exercise_has_no_spread():
    rule = run([100]*4)["rule"]
    rule._long_value = lambda spot: rule._long_premium * 1.02
    assert rule._multiple_now(90) == pytest.approx(.98)
    assert rule._monetise_trigger(90) is None
    rule._bar = rule._legs[0]["leg"].expiry_bar
    assert rule._multiple_now(90) == pytest.approx(1.)


def test_equity_drawdown_extremes_keep_the_same_window_and_the_medians_are_separate():
    from pipelines import put_hedging_v2_report as report

    # The worst score occurs in the middle year, although equity is lowest
    # in the first. Independent extremes would create a fictitious observation.
    index = pd.bdate_range("2020-01-01", periods=9)
    spot = pd.Series([100, 85, 100, 100, 96, 105, 100, 93, 102], index=index)
    rows = []
    for rule in report.NAMES:
        for i, (equity, dd) in enumerate([(90, .06), (100, .09), (114, .04)]):
            start, end = index[3*i], index[3*i+2]
            spy_dd = report.scoring.max_drawdown(spot.loc[start:end])
            rows.append(dict(rule=rule, size=.75, start=start, end=end,
                             ret=equity/100-1, dd=dd, spy_ret=spot[end]/100-1, spy_dd=spy_dd,
                             score=equity/spot[end]*spy_dd/dd))
    points = report.equity_drawdown_points(pd.DataFrame(rows), spot)
    assert len(points) == 3*(3*len(report.NAMES)+1)
    sub = points[points.rule == "step down, SPY"]
    assert set(sub[sub.market == "Calm"]["count"]) == {1}
    assert set(sub[sub.market == "Drawdown"]["count"]) == {1}
    all_years = sub[sub.market == "All"].set_index("outcome")
    assert all_years.loc["Worst", "equity"] == 100
    assert all_years.loc["Worst", "dd"] == .09
    assert all_years.loc["Median", "equity"] == 100
    assert all_years.loc["Median", "dd"] == .06
    assert all_years.loc["Best", "equity"] == pytest.approx(90)
    assert set(points[points.rule == "SPY"].outcome) == {"Median"}


def test_guild_explains_the_skipped_low_and_the_cash_reserve():
    from portutils.strategies.ratchet import ratchet_put

    idx = pd.bdate_range("2022-01-03", periods=254)
    spot = pd.Series([100, 99.99] + [90] * 252, index=idx)

    def log(priced):
        res = ratchet_put(spot, pd.Series(.2, index=idx), priced=priced)
        return put_trade_details(res["series"], res["blotter"], "SPY", None, guild_priced=priced)

    formula = log(False)
    assert list(formula.index) == list(idx[:3])
    assert "New closing low" in formula.iloc[1].reason
    assert formula.iloc[1].reinvested == 0
    assert formula.iloc[2].cash_held == pytest.approx(2.5)
    assert formula.iloc[2].reinvested == pytest.approx(7.25)
    assert "zero entry cost" in formula.iloc[2].detail
    assert "sessions left" not in formula.iloc[2].detail
    assert "0.975 x" in formula.iloc[2].options_sold

    model = log(True)
    assert list(model.index) == [idx[0], idx[2], idx[252]]
    assert model.iloc[1].anchor == 100
    assert "bid exceeds replacement ask" in model.iloc[1].reason
    assert model.iloc[1].reinvested == pytest.approx(model.iloc[1].option_cash)
    assert "no replacement" in model.iloc[-1].reason


def test_median_is_middle_sized():
    from pipelines.put_hedging_v2_report import OUTCOMES

    assert OUTCOMES["Worst"] > OUTCOMES["Median"] > OUTCOMES["Best"]


def test_trade_switches_keep_lines_independent_and_blind_roll_filled():
    from pipelines import put_hedging_v2_report as report

    runs = {(rule, "crisis"): run([100, 95, 89, 85, 82]) for rule in report.NAMES}
    fig = report.fig_paths(runs, "crisis", "Test")
    report.strategy_trade_controls(fig)
    report.style_blind_roll(fig)
    blind = report.NAMES["blind roll"]
    switches = {tr.meta["key"]: tr for tr in fig.data if tr.meta and "key" in tr.meta}
    assert switches[blind + "|markers"].showlegend
    assert not switches[report.NAMES["V1, cash"] + "|markers"].showlegend
    assert switches[blind].line.color == switches[report.NAMES["V1, cash"]].line.color
    assert switches[blind].opacity == report.gridfig.BLIND_OPACITY
    markers = [tr for tr in fig.data if tr.legendgroup == blind and tr.mode == "markers"]
    assert markers and any(tr.opacity == 0 for tr in markers)
    for tr in markers:
        assert blind + "|markers" in tr.meta["keys"]
        assert blind + "|" + tr.meta["keys"][1] in tr.meta["keys"]
        assert not tr.marker.symbol.endswith("-open")
    assert all(blind + "|markers" not in tr.meta["keys"] for tr in fig.data
               if tr.legendgroup == blind and tr.mode != "markers")


@pytest.mark.parametrize("mode", ["down", "slice"])
def test_reviewed_trade_templates_match_across_panels(mode):
    from pipelines import put_hedging_v2_report as report
    from portutils.strategies.blotter import trade_date

    grid = report.gridfig
    res = run([100]*64 + [96, 94, 105, 93, 89], mode)
    series = res["series"]
    details = put_trade_details(series, res["blotter"], "SPY", .05, mode == "slice")
    series["trade_detail"] = details.detail
    results, colours = {"Test": res}, {"Test": "#123456"}
    figures = (grid.fig_moneyness_stack(results, series.spot, positions=True),
               grid.fig_equity_and_attribution(results, colours),
               grid.fig_cost_basis(results, colours))
    for fig, panels in zip(figures, (4, 2, 3)):
        report.strategy_trade_controls(fig)
        switches = {t.meta.get("key") for t in fig.data if t.meta}
        assert "Test|markers" in switches
        assert ("Test|ROLL" in switches) == (panels == 4)
        seen = set()
        for t in fig.data:
            if t.mode != "markers" or t.customdata is None:
                continue
            for ts, data in zip(t.x, t.customdata):
                date = pd.Timestamp(ts)
                event = details.at[date, "event"]
                assert t.hovertemplate == grid.trade_hover(event, "Test", series)
                assert "%{customdata[23]}" in t.hovertemplate and "%{customdata[22]}" in t.hovertemplate
                assert data[23] == trade_date(date)
                assert data[22] == details.at[date, "detail"]
                seen.add((date, t.yaxis))
        assert len(seen) == panels * len(details)
    assert trade_date(pd.Timestamp("2018-10-03")) == "3rd Oct 2018"
    assert "2nd Jan 2008" in details.iloc[1].detail


def _three_years():
    from pipelines import put_hedging_v2_report as report

    index = pd.bdate_range("2020-01-01", periods=9)
    spot = pd.Series([100, 85, 100, 100, 96, 105, 100, 93, 102], index=index)
    rows = []
    for rule in report.NAMES:
        for i, (equity, dd) in enumerate([(90, .06), (100, .09), (114, .04)]):
            start, end = index[3*i], index[3*i+2]
            spy_dd = report.scoring.max_drawdown(spot.loc[start:end])
            rows.append(dict(rule=rule, size=.75, start=start, end=end,
                             ret=equity/100-1, dd=dd, spy_ret=spot[end]/100-1, spy_dd=spy_dd,
                             score=equity/spot[end]*spy_dd/dd))
    return report, pd.DataFrame(rows), spot


def test_each_measure_picks_its_own_worst_and_best_year():
    report, rows, spot = _three_years()
    at = report.measure_outcomes(rows, spot).set_index(["rule", "market", "measure", "outcome"])["value"]
    rule = at["step down, SPY", "All"]
    # The lowest equity is in the first year and the deepest drawdown in the second.
    assert rule["equity", "Worst"] == pytest.approx(90) and rule["dd", "Worst"] == .09
    assert rule["equity", "Best"] == pytest.approx(114) and rule["dd", "Best"] == .04
    assert rule["equity", "Median"] == pytest.approx(100) and rule["dd", "Median"] == .06
    assert rule["score", "Worst"] < rule["score", "Median"] < rule["score", "Best"]
    # A tenth lies between the median and the extreme, on the worse side of each measure.
    assert 90 < rule["equity", "Worst 10%"] < rule["equity", "Worst 20%"] < 100 < rule["equity", "Best 10%"] < 114
    assert .06 < rule["dd", "Worst 20%"] < rule["dd", "Worst 10%"] < .09 and .04 < rule["dd", "Best 10%"] < .06
    # SPY has a worst drawdown and equity, but always scores one against itself.
    assert ("SPY", "All", "dd", "Worst") in at.index and ("SPY", "All", "score", "Worst") not in at.index


def _outer(trace):
    return trace.marker.size + trace.marker.line.width


def test_a_circle_has_one_size_per_outcome_whatever_the_window():
    report, rows, spot = _three_years()
    # The three-panel comparison shows its extremes as lines, so only this chart has circles of three sizes.
    for fig in (report.fig_equity_drawdown(report.equity_drawdown_points(rows, spot)),):
        sizes = {}
        for t in fig.data:
            keys = t.meta["keys"]
            if keys and t.mode == "markers":
                sizes.setdefault(keys[-1].split("|")[-1], set()).add(round(_outer(t), 6))
        assert set(sizes) == {"Worst", "Median", "Best"}
        assert all(len(s) == 1 for s in sizes.values())
        assert max(sizes["Best"]) < max(sizes["Median"]) < max(sizes["Worst"])


def test_the_comparisons_open_on_the_chosen_circles():
    report, rows, spot = _three_years()
    shown = lambda fig: {tuple(t.meta["keys"][1:]) for t in fig.data  # noqa: E731
                         if t.meta["keys"] and t.mode == "markers" and t.visible != "legendonly"}
    first = report.fig_equity_drawdown(report.equity_drawdown_points(rows, spot))
    assert shown(first) == {("All", "Median"), ("Drawdown", "Median")}
    second = report.fig_measures(report.measure_outcomes(rows, spot))
    assert shown(second) == {("All", "All|Median"), ("Drawdown", "Drawdown|Median")}
    # Everything but the medians is a short line, wider for the single best and worst year.
    marks = [t for t in second.data if t.mode == "lines" and t.meta["keys"]]
    opened = {t.meta["keys"][-1] for t in marks if t.visible is True}
    assert opened == {"All|Worst 10%"}
    width = {t.meta["keys"][-1].split("|")[1]: round(max(t.x) - min(t.x), 6) for t in marks}
    assert width["Worst"] == width["Best"] > width["Worst 10%"] == width["Best 10%"] > width["Worst 20%"] > 0
    # The main report's version holds every strategy, and opens on three of them and on all windows alone.
    lead = report.fig_measures(report.measure_outcomes(rows, spot), opened=report.LEAD_RULES, markets=("All",))
    circles = [t for t in lead.data if t.mode == "markers" and t.meta["keys"]]
    assert {t.name for t in circles if t.visible is True} == {"SPY only", "Blind roll", "Sell all at 8%, into SPY"}
    assert {t.name for t in circles} == {t.name for t in second.data if t.mode == "markers" and t.meta["keys"]}
    assert shown(lead) == {("All", "All|Median")}
    # The three stand side by side, and every other strategy waits outside the range shown.
    first_axis = next(lead.select_xaxes())
    assert {t.x[0] for t in circles if t.visible is True} == {0, 1, 2} and len(first_axis.ticktext) == 3
    assert min(t.x[0] for t in circles if t.name not in {"SPY only", "Blind roll", "Sell all at 8%, into SPY"}) == 3
    assert all(axis.type == "linear" for axis in second.select_xaxes())
    # SPY has a line for every set of circles that is on, in the two panels where it is not 1 by definition.
    lines = [t for t in second.data if t.mode == "lines+text"]
    assert {tuple(t.meta["keys"]) for t in lines if t.visible is True} == {
        ("All", "All|Worst 10%"), ("All", "All|Median"), ("Drawdown", "Drawdown|Median")}
    assert {t.yaxis for t in lines} == {"y2", "y3"}
    # Each row of the legend agrees with the circles it switches.
    for fig in (first, second, lead):
        on = {t.meta["key"]: t.visible != "legendonly" for t in fig.data if "key" in t.meta}
        for t in fig.data:
            if t.meta["keys"]:
                assert (t.visible != "legendonly") == all(on[k] for k in t.meta["keys"])
