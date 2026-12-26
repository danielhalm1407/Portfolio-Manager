"""The shared read-back of an option strategy: events, holdings, trade log, attribution, hovers."""

import re

import numpy as np
import pytest

import pipelines.option_grid_figures as gridfig
from portutils.strategies.attribution import hedge_attribution
from portutils.strategies.blotter import cost_basis, leg_terms, positions, trade_log
from portutils.strategies.ratchet import ratchet_put
from portutils.strategies.scoring import MONETISE, ROLL, STEP, classify_option_events
from test_put_steps import _run, _steps


def test_a_step_down_is_not_mistaken_for_a_roll():
    res = _run("down", spread=0.02)
    events = classify_option_events(res["blotter"], "SPY").set_index("ts")["event"]
    assert list(events.index[events == STEP]) == list(_steps(res)["ts"])
    assert (events == ROLL).any()


def test_rules_that_never_step_classify_as_before():
    assert STEP not in set(classify_option_events(_run().get("blotter"), "SPY")["event"])


@pytest.mark.parametrize("mode", [None, "slice", "down"])
def test_holdings_agree_with_the_rule_and_explain_equity(mode):
    res = _run(mode, spread=0.02)
    held = positions(res["blotter"], "SPY", index=res["series"].index)
    rule = res["rule"]
    assert held["contracts"].iloc[-1] == pytest.approx(sum(e["qty"] for e in rule._legs))
    # On a day with no puts and no cash, SPY held is the whole portfolio.
    bare = held["contracts"] == 0
    np.testing.assert_allclose((held["units"] * res["series"]["spot"])[bare],
                               res["series"]["equity"][bare].astype(float))


@pytest.mark.parametrize("mode", [None, "slice", "down"])
def test_attribution_adds_up_every_day(mode):
    res = _run(mode, spread=0.02)
    a = hedge_attribution(res["series"], res["blotter"], "SPY")
    np.testing.assert_allclose(a["underlying"] + a["options"], a["total"], atol=1e-9)
    np.testing.assert_allclose(a["start_units"] + a["traded_units"], a["underlying"], atol=1e-9)
    equity = res["series"]["equity"].astype(float)
    np.testing.assert_allclose(a["total"], (equity / equity.iloc[0] - 1) * 100, atol=1e-9)
    # The options leg is the puts' cash flows plus what is still held, counted from the fills.
    puts = res["blotter"][res["blotter"]["symbol"] != "SPY"]
    rule = res["rule"]
    open_value = sum(e["qty"] * rule._price(e, res["spot"].iloc[-1]) for e in rule._legs)
    expected = (open_value - puts["notional"].sum()) / equity.iloc[0] * 100
    assert a["options"].iloc[-1] == pytest.approx(expected)


def test_trade_log_says_why_and_what_is_left():
    res = _run("slice", spread=0.02)
    log = trade_log(res["series"], res["blotter"], "SPY")
    sales = log[log["event"] == MONETISE]
    assert len(sales) == len(_steps(res))
    assert (sales["drawdown"] >= 0.05).all() and (sales["multiple"] >= 1).all()
    assert (sales["units_traded"] > 0).all() and (sales["options_sold"] != "").all()
    assert leg_terms("SPY P 625.94 @b63") == ("P", 625.94, 63) and leg_terms("SPY") is None


def test_every_trade_is_marked_with_the_full_read_out_in_every_panel():
    res = _run("down", spread=0.02)
    fig = gridfig.fig_moneyness_stack({"Step": res}, res["spot"], positions=True)
    n = len(classify_option_events(res["blotter"], "SPY"))
    trades = [t for t in fig.data if t.mode == "markers" and t.customdata is not None]
    # Each visible marker has an invisible twin that makes its hover win over the line below it.
    marked, twins = [t for t in trades if t.opacity != 0], [t for t in trades if t.opacity == 0]
    assert len(twins) == len(marked) and all(t.marker.size == 6 for t in twins)
    assert fig.data[-len(twins):] == tuple(twins)
    for axis in ("y", "y2", "y3", "y4"):
        assert sum(len(t.x) for t in marked if (t.yaxis or "y") == axis) == n
    # A slot the hover names but the data lacks prints as raw "%{customdata[..]}" on the page.
    slots = {int(i) for i in re.findall(r"customdata\[(\d+)\]", gridfig.POSITION_HOVER)}
    assert all(len(t.customdata[0]) > max(slots) for t in marked)


def test_figures_without_positions_are_unchanged():
    res = _run()
    fig = gridfig.fig_moneyness_stack({"V1": res}, res["spot"])
    assert "yaxis4" not in fig.to_plotly_json()["layout"]
    assert STEP not in {t.name for t in fig.data}
    assert all("held after" not in (t.hovertemplate or "") for t in fig.data)


@pytest.mark.parametrize("mode", [None, "slice", "down"])
def test_realised_and_unrealised_add_up_and_follow_the_fills(mode):
    res = _run(mode, spread=0.02)
    a = hedge_attribution(res["series"], res["blotter"], "SPY")
    for leg in ("underlying", "options"):
        np.testing.assert_allclose(a[f"{leg}_realised"] + a[f"{leg}_unrealised"], a[leg], atol=1e-9)
    held = positions(res["blotter"], "SPY", index=a.index)
    # With no puts held there is nothing left to mark, so the whole of their return is realised.
    np.testing.assert_allclose(a["options_unrealised"][held["contracts"] == 0], 0.0, atol=1e-6)
    # Realised moves only on a day with a sale or an expiry.
    blot = res["blotter"]
    sold = set(blot[(blot["symbol"] != "SPY") & (blot["side"] < 0)]["ts"])
    moved = a.index[a["options_realised"].diff().abs() > 1e-9]
    assert len(moved) and set(moved) <= sold


def _both():
    runs = {"V1": _run(spread=0.02), "Step": _run("down", spread=0.02)}
    colours = {"V1": "#d95926", "Step": "#199e70"}
    return runs, colours


def test_one_chart_opens_on_the_chosen_strategies_and_every_trace_has_its_switches():
    runs, colours = _both()
    fig = gridfig.fig_equity_and_attribution(runs, colours, opened=["V1"])
    switches = {t.meta["key"] for t in fig.data if t.meta and "key" in t.meta}
    parts = {"total", "realised total"} | {f"{leg}|{kind}" for leg in ("underlying", "options")
                                           for kind in ("realised", "unrealised")}
    assert {"V1", "Step", STEP} | {f"{r}|{p}" for r in runs for p in parts} <= switches
    # The detailed rows are listed only for a strategy that is drawn.
    for t in fig.data:
        if t.meta and "section" in t.meta:
            assert t.showlegend == (t.meta["section"] == "V1")
    for t in fig.data:
        keys = t.meta["keys"] if t.meta else []
        # A key with no switch could never be turned off, which is the fault this replaced.
        assert set(keys) <= switches
        if "Step" in keys:
            assert t.visible == "legendonly"
    assert {t.meta["keys"][1] for t in fig.data if t.mode == "markers" and t.meta["keys"]} <= switches


def test_hover_gives_each_part_once_and_colour_is_the_strategy():
    runs, colours = _both()
    for fig in (gridfig.fig_equity_and_attribution(runs, colours),
                gridfig.fig_hedge_attribution(runs, colours)):
        for label, res in runs.items():
            a = hedge_attribution(res["series"], res["blotter"], "SPY")
            bands = [t for t in fig.data if t.stackgroup and t.meta["keys"][0] == label]
            told = [t for t in bands if t.hoverinfo != "skip"]
            assert sorted(t.name for t in told) == sorted({t.name for t in bands})
            for t in told:
                _, leg, kind = t.meta["keys"][1].split("|")
                np.testing.assert_allclose(t.customdata, a[f"{leg}_{kind}"], atol=0.051)
                assert (t.fillpattern.shape is None) == (kind == "realised")
            # Stacked bands reach the total line.
            np.testing.assert_allclose(sum(np.asarray(t.y) for t in bands), a["total"], atol=1e-6)
            total = [t for t in fig.data if t.name == label and t.legendgroup == f"return {label}"]
            assert len(total) == 1 and total[0].line.color == colours[label]
            assert total[0].line.dash == "dash"
            banked = [t for t in fig.data if t.name == f"{label} realised total"]
            np.testing.assert_allclose(banked[0].y, a["underlying_realised"] + a["options_realised"])
            held = positions(res["blotter"], "SPY", index=a.index)
            np.testing.assert_allclose(total[0].customdata[:, 2:], held[["units", "contracts"]])


def test_trade_hover_reconciles_before_traded_and_after():
    res = _run("down", spread=0.02)
    events = classify_option_events(res["blotter"], "SPY")
    d = gridfig.event_customdata(events, res["series"], res["blotter"], positions=True)
    num = lambda i: d[:, i].astype(float)  # noqa: E731
    np.testing.assert_allclose(num(16) + num(15), num(9), atol=1e-5)
    np.testing.assert_allclose(num(17) + num(11), num(10), atol=1e-9)
    np.testing.assert_allclose(num(8) - num(14), num(15), atol=1e-5)
    # Dollars and points are the same money: a point is 1% of the starting value.
    start = float(res["series"]["equity"].iloc[0])
    np.testing.assert_allclose(num(18) * start / 100, num(3))
    np.testing.assert_allclose(num(19) * start / 100, -num(2))
    # Profit on the trades adds up to the realised line, and is not the cash a swap released.
    a = hedge_attribution(res["series"], res["blotter"], "SPY")
    assert num(21).sum() == pytest.approx(a["options_realised"].iloc[-1], abs=1e-4)
    assert not np.allclose(num(20), num(3) - num(2))
    # A step sells and buys the same number, so the count held does not move.
    step = (events["event"] == STEP).to_numpy()
    np.testing.assert_allclose(num(15)[step], 0.0, atol=1e-5)
    assert (num(14)[step] > 0).all()


def test_attribution_from_a_later_day_is_the_change_since_then():
    res = _run("down", spread=0.02)
    day = res["series"].index[len(res["series"]) // 2]
    a = hedge_attribution(res["series"], res["blotter"], "SPY", start=day)
    equity = res["series"]["equity"].astype(float).loc[day:]
    np.testing.assert_allclose(a["total"], (equity / equity.iloc[0] - 1) * 100, atol=1e-9)
    parts = [f"{leg}_{k}" for leg in ("underlying", "options") for k in ("realised", "unrealised")]
    np.testing.assert_allclose(a[parts].sum(axis=1), a["total"], atol=1e-9)
    runs, colours = _both()
    fig = gridfig.fig_equity_and_attribution(runs, colours, start=day)
    assert all(np.datetime64(t.x[0]) >= np.datetime64(day) for t in fig.data
               if t.x is not None and len(t.x) and t.x[0] is not None)


@pytest.mark.parametrize("mode", [None, "slice", "down"])
def test_cost_basis_is_the_price_that_returns_the_starting_capital(mode):
    res = _run(mode, spread=0.02)
    c = cost_basis(res["series"], res["blotter"], "SPY")
    equity, spot = res["series"]["equity"].astype(float), res["series"]["spot"].astype(float)
    assert (c["cash"] >= -1e-9).all()
    bare = positions(res["blotter"], "SPY", index=c.index)["contracts"] == 0
    # With no puts held, the portfolio is ahead of its start by units x (price - basis) exactly.
    np.testing.assert_allclose((equity - equity.iloc[0])[bare],
                               (c["units"] * (spot - c["basis"]))[bare], atol=1e-6)


def _falling():
    res = _run()
    return res["series"]["spot"].astype(float), res["series"]["iv"].astype(float)


def test_ratchet_reproduces_the_lecture_accounting():
    spot, iv = _falling()
    res = ratchet_put(spot, iv)
    # The lecture's own arithmetic (haqep.py, lines 1318 to 1422), written out independently.
    start, premium = 100_000.0, 2_500.0
    shares0 = (start - premium) / spot.iloc[0]
    harvested = (np.maximum(spot.iloc[0] - spot, 0) * shares0).cummax()
    bought = np.maximum(harvested - premium, 0).diff().fillna(0) / spot
    shares = shares0 + bought.cumsum()
    assert bought.sum() > 0
    c = cost_basis(res["series"], res["blotter"], "SPY")
    scale = start / spot.iloc[0]
    np.testing.assert_allclose(c["units"] * scale, shares)
    # The lecture leaves the first 2,500 harvested out of every total. Here it is cash.
    withheld = np.minimum(harvested, premium)
    np.testing.assert_allclose(c["cash"] * scale, withheld, atol=1e-6)
    np.testing.assert_allclose((res["series"]["equity"] * scale).iloc[1:],
                               (shares * spot + withheld).iloc[1:])
    # Its own profit line, gross harvest less premium, is our realised profit on the puts: it must
    # move at every new low, not only once the premium is repaid.
    a = hedge_attribution(res["series"], res["blotter"], "SPY")
    after = a.index > a.index[0]
    sold = harvested.gt(0) & after
    np.testing.assert_allclose(a["options_realised"][sold], ((harvested - premium) / start * 100)[sold])


@pytest.mark.parametrize("priced", [False, True])
def test_ratchet_books_every_trade_and_never_borrows(priced):
    spot, iv = _falling()
    res = ratchet_put(spot, iv, priced=priced)
    c = cost_basis(res["series"], res["blotter"], "SPY")
    assert (c["cash"] >= -1e-9).all()
    a = hedge_attribution(res["series"], res["blotter"], "SPY")
    np.testing.assert_allclose(a["underlying"] + a["options"], a["total"], atol=1e-9)
    assert (classify_option_events(res["blotter"], "SPY")["event"] == STEP).any()


def test_a_market_price_for_the_put_buys_less_spy():
    spot, iv = _falling()
    free, paid = (ratchet_put(spot, iv, priced=p) for p in (False, True))
    units = [cost_basis(r["series"], r["blotter"], "SPY")["units"].iloc[-1] for r in (free, paid)]
    assert units[1] < units[0]


def test_cost_basis_figure_has_a_switch_for_everything_it_draws():
    runs, colours = _both()
    fig = gridfig.fig_cost_basis(runs, colours, opened=["V1"])
    switches = {t.meta["key"] for t in fig.data if t.meta and "key" in t.meta}
    assert {"SPY", "V1", "Step", STEP} <= switches
    for t in fig.data:
        assert set(t.meta["keys"]) <= switches
        assert ("Step" in t.meta["keys"]) == (t.visible == "legendonly")
    basis = next(t for t in fig.data if t.name == "V1" and t.showlegend)
    np.testing.assert_allclose(basis.y, cost_basis(runs["V1"]["series"], runs["V1"]["blotter"], "SPY")["basis"])


def test_only_the_shaded_strategy_opens_with_its_areas():
    runs, colours = _both()
    fig = gridfig.fig_equity_and_attribution(runs, colours, shaded=["Step"])
    areas = [t for t in fig.data if t.stackgroup]
    assert {t.meta["keys"][0] for t in areas} == {"V1", "Step"}
    for t in areas:
        assert t.visible == (True if t.meta["keys"][0] == "Step" else "legendonly")
    for t in fig.data:
        meta = t.meta or {}
        key = meta.get("key", "")
        # Both totals stay drawn for every strategy, so an unshaded one still shows its split.
        if key.endswith("total") or any(k.endswith("total") for k in meta.get("keys", ())):
            assert t.visible in (None, True)
        # The legend row must agree with the areas it switches, or the first click does nothing.
        if key.endswith("realised"):
            assert (t.visible == "legendonly") == key.startswith("V1")


def test_daily_charts_cut_only_the_days_with_no_trading():
    runs, colours = _both()
    for fig in (gridfig.fig_equity_and_attribution(runs, colours), gridfig.fig_cost_basis(runs, colours),
                gridfig.fig_hedge_attribution(runs, colours)):
        days = runs["V1"]["series"].index
        weekend, closed = fig.layout.xaxis.rangebreaks
        assert tuple(weekend.bounds) == ("sat", "mon")
        # A trading day cut from the axis would vanish without an error.
        assert not set(closed["values"] or ()) & set(days.strftime("%Y-%m-%d"))


def test_the_lines_and_areas_that_open_can_be_named_one_by_one():
    runs, colours = _both()
    chosen = {"V1": ("total", "underlying|unrealised")}
    fig = gridfig.fig_equity_and_attribution(runs, colours, shaded=chosen)
    parts = ("total", "realised total", *gridfig._PARTS)
    for label, want in (("V1", chosen["V1"]), ("Step", ("total", "realised total"))):
        for part in parts:
            key = f"{label}|{part}"
            # The legend row and everything it switches must open in the same state.
            drawn = [t for t in fig.data if t.meta and (t.meta.get("key") == key or key in t.meta["keys"])]
            assert drawn and all((t.visible in (None, True)) == (part in want) for t in drawn), key


def test_each_period_of_an_attribution_counts_from_its_own_first_day():
    from pipelines.option_grid_sweep import slice_result
    runs, colours = _both()
    index = runs["V1"]["series"].index
    day = index[len(index) // 2]
    decline = {k: slice_result(r, None, day) for k, r in runs.items()}
    whole, first, second = (gridfig.fig_equity_and_attribution(r, colours, start=s)
                            for r, s in ((runs, None), (decline, None), (runs, day)))
    line = lambda fig, name: next(t for t in fig.data if t.meta and t.meta.get("key") == name)  # noqa: E731
    for name in runs:
        a, b, c = (np.asarray(line(f, name).y, dtype=float) for f in (whole, first, second))
        assert a[0] == b[0] == c[0] == 1.0
        # The two parts compound to the whole, so no view restarts or loses anything.
        assert b[-1] * c[-1] == pytest.approx(a[-1])
        assert np.allclose(a[:len(b)], b)
