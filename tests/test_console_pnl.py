"""Offline tests for the realised / unrealised split and ticker-level hiding (2026-12-07)."""

import numpy as np
import pandas as pd
import pytest

from portutils.analysis.performance import ReturnAttribution, drift_weights
from portutils.console.chart import leg_shades, sleeve_figure
from portutils.console.pnl_split import realised_unrealised


def _prices(n=160, seed=11):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2026-01-02", periods=n)
    r = rng.normal(0.0005, 0.012, (n, 3))
    return pd.DataFrame(100 * np.exp(np.cumsum(r, axis=0)), index=idx, columns=["A", "B", "C"])


def _tm():
    return pd.DataFrame({"ticker": ["A", "B", "C"], "theme": ["X", "X", "Y"], "order": [0, 1, 2]})


@pytest.mark.parametrize("rebal", ["D", "QE", None])
def test_realised_plus_unrealised_is_each_legs_contribution(rebal):
    p = _prices()
    rets = p.pct_change(fill_method=None).fillna(0.0)
    targets = {"A": 0.5, "B": 0.3, "C": 0.4}   # gross 1.2: leverage is kept, as in the console
    w = (pd.DataFrame(targets, index=p.index) if rebal == "D"
         else drift_weights(rets, targets, rebal))
    cum = ReturnAttribution(w, rets).run().cum_col
    real, unreal = realised_unrealised(p, w)
    assert np.allclose((real + unreal).values, cum[["A", "B", "C"]].values, atol=1e-9)
    assert (real.iloc[0] == 0).all() and (unreal.iloc[0] == 0).all()
    if rebal is None:
        # Buy and hold never sells inside the window: nothing is realised.
        assert np.allclose(real.values, 0.0)
    else:
        assert np.abs(real.iloc[-1]).sum() > 0


def test_a_full_sale_banks_the_whole_gain():
    idx = pd.bdate_range("2026-01-02", periods=4)
    p = pd.DataFrame({"A": [100.0, 110.0, 120.0, 130.0]}, index=idx)
    w = pd.DataFrame({"A": [1.0, 1.0, 1.0, 0.0]}, index=idx)   # sold at the close of bar 2
    real, unreal = realised_unrealised(p, w)
    # 1 unit bought at 100 (book 100), held through 120, sold there: +20 realised, nothing held.
    assert real["A"].iloc[-1] == pytest.approx(20.0)
    assert unreal["A"].iloc[-1] == pytest.approx(0.0)
    # The sale is drawn ON the bar whose close it trades at (bar 2), not one bar later.
    assert real["A"].iloc[1] == pytest.approx(0.0)
    assert real["A"].iloc[2] == pytest.approx(20.0)


def test_recorded_book_realises_only_on_a_real_fill():
    # A's weight halves on bar 2 because money went into B (no A fill); A is really sold on bar 4.
    # Post-trade weights (shift_weights=True), as a personal book records them.
    idx = pd.bdate_range("2026-01-02", periods=6)
    p = pd.DataFrame({"A": [100.0, 110.0, 120.0, 125.0, 130.0, 130.0],
                      "B": [50.0] * 6}, index=idx)
    w = pd.DataFrame({"A": [1.0, 1.0, 0.5, 0.5, 0.0, 0.0],
                      "B": [0.0, 0.0, 0.5, 0.5, 1.0, 1.0]}, index=idx)
    fills = pd.DataFrame({"Date": [idx[2], idx[4]], "symbol": ["B", "A"]})
    from portutils.console.pnl_split import trade_day_mask
    td = trade_day_mask(fills, idx, ["A", "B"])
    naive_r, naive_u = realised_unrealised(p, w, shift_weights=True)
    real, unreal = realised_unrealised(p, w, shift_weights=True, trade_days=td)
    # Without fills, the bar-2 shrink is booked as a sale; with them, nothing is realised before
    # A's real sale on bar 4, which then banks everything (pending included).
    assert naive_r["A"].iloc[2] > 0
    assert np.allclose(real["A"].iloc[:4], 0.0)
    assert real["A"].iloc[4] == pytest.approx(naive_r["A"].iloc[4])
    # The two parts still add up to the same contribution, bar by bar.
    assert np.allclose((real + unreal).values, (naive_r + naive_u).values)


def test_pnl_mode_draws_two_stacks_and_two_total_lines():
    p = _prices()
    fig = sleeve_figure(p, {"A": 0.5, "B": 0.3, "C": 0.4}, _tm(), p.index[0], p.index[-1],
                        mode="pnl", benchmark=None)
    names = [t.name for t in fig.data if t.showlegend is not False]
    # Legend: one group per leg, titled with the leg, holding a "realised" and an "unrealised"
    # item; each part's positive and negative halves share meta.pair (toggled together in JS).
    x = [t for t in fig.data if t.legendgroup == "X"]
    assert {t.name for t in x} == {"realised", "unrealised"}
    assert any(t.legendgrouptitle and t.legendgrouptitle.text == "X" for t in x)
    for part in ("realised", "unrealised"):
        halves = [t for t in x if t.meta and t.meta.get("pair") == f"X|{part}"]
        assert len(halves) == 2 and {t.stackgroup for t in halves} == {"pos", "neg"}
    assert fig.layout.legend.groupclick == "toggleitem"
    # Every realised band is added before any unrealised one, so it stacks nearest zero.
    first_unreal = min(i for i, t in enumerate(fig.data) if t.name == "unrealised")
    last_real = max(i for i, t in enumerate(fig.data) if t.name == "realised")
    assert last_real < first_unreal
    assert {"Realised total", "Realised + unrealised"} <= set(names)


def test_hiding_one_ticker_keeps_the_rest_of_its_theme():
    p = _prices()
    w = {"A": 0.5, "B": 0.3, "C": 0.4}
    full = sleeve_figure(p, w, _tm(), p.index[0], p.index[-1], mode="lines", benchmark=None)
    part = sleeve_figure(p, w, _tm(), p.index[0], p.index[-1], mode="lines", benchmark=None,
                         hidden=["A"])
    y = lambda f, n: np.asarray(next(t for t in f.data if t.name == n).y, dtype=float)  # noqa: E731
    cum = ReturnAttribution(pd.DataFrame(w, index=p.index),
                            p.pct_change(fill_method=None).fillna(0.0)).run().cum_col
    # Theme X is still drawn, now as B alone; the book total line is unchanged.
    assert np.allclose(y(part, "X"), cum["B"].values)
    assert np.allclose(y(full, "Book total"), y(part, "Book total"))
    # Hiding every member of a theme removes that theme's line.
    none_x = sleeve_figure(p, w, _tm(), p.index[0], p.index[-1], mode="lines", benchmark=None,
                           hidden=["A", "B"])
    assert "X" not in [t.name for t in none_x.data]


def test_leg_shades_give_each_held_ticker_its_own_shade():
    shades = leg_shades(_tm(), {"X": "#2ca02c", "Y": "#1f77b4"}, ["A", "B", "C"])
    assert shades["A"] != shades["B"]          # two members of X: two shades
    assert shades["C"] == "#1f77b4"            # a lone member keeps the theme colour


def test_switched_off_parts_drop_out_of_the_bands_and_totals():
    p = _prices()
    w = {"A": 0.5, "B": 0.3, "C": 0.4}
    args = (p, w, _tm(), p.index[0], p.index[-1])
    y = lambda f, n: np.asarray(next(t for t in f.data if t.name == n).y, dtype=float)  # noqa: E731
    full = sleeve_figure(*args, mode="pnl", benchmark=None)
    cut = sleeve_figure(*args, mode="pnl", benchmark=None,
                        pnl_hidden={"realised": ["A", "B", "C"], "unrealised": []})
    # Every realised part off: the realised total is flat at zero, the dashed total = unrealised.
    assert np.allclose(y(cut, "Realised total"), 0.0)
    real, unreal = realised_unrealised(p, pd.DataFrame(w, index=p.index))
    assert np.allclose(y(cut, "Realised + unrealised"), unreal.sum(axis=1).values)
    assert not np.allclose(y(full, "Realised total"), 0.0)


@pytest.mark.parametrize("units,base", [("pct", 0), ("index", 100), ("usd", 0)])
def test_pnl_lines_match_stacked_totals_and_selected_parts(units, base):
    p = _prices()
    args = (p, {"A": 0.5, "B": 0.3, "C": 0.4}, _tm(), p.index[0], p.index[-1])
    hidden = {"realised": ["A", "B"], "unrealised": []}
    stack = sleeve_figure(*args, mode="pnl", units=units, benchmark=None, pnl_hidden=hidden)
    lines = sleeve_figure(*args, mode="pnl", units=units, benchmark=None,
                          pnl_hidden={**hidden, "presentation": "lines"})
    assert all(not t.stackgroup for t in lines.data)
    x = [t for t in lines.data if t.legendgroup == "X"]
    assert [t.name for t in x] == ["unrealised"]
    assert x[0].line.dash == "dash"
    assert x[0].y[0] == pytest.approx(base)
    for name in ("Realised total", "Realised + unrealised"):
        a = next(t for t in stack.data if t.name == name)
        b = next(t for t in lines.data if t.name == name)
        assert np.allclose(a.y, b.y)


# ---------------------------------------------------------------------------
# Plan 10-07: a book with its own ledger draws ITS figures, not the weight path's.
# ---------------------------------------------------------------------------
def _book_returns(p):
    # A hand-made book_returns dict, in percent points, as the page's _book_returns builds it:
    # A sells (realised) on day 50; B and C never sell (realised stays zero all window).
    idx = p.index
    real = pd.DataFrame(0.0, index=idx, columns=["A", "B", "C"])
    real.loc[idx[50]:, "A"] = 2.0
    unreal = pd.DataFrame({"A": np.linspace(0, 1, len(idx)), "B": np.linspace(0, 3, len(idx)),
                           "C": np.linspace(0, -1, len(idx))}, index=idx)
    contrib = real + unreal
    return {"pnl_real": real, "pnl_unreal": unreal, "contrib": contrib,
            "total": contrib.sum(axis=1), "label": "money-weighted %"}


def _trace(fig, name):
    return next(t for t in fig.data if t.name == name)


def test_book_returns_replace_the_weight_path_total_and_legs():
    p = _prices()
    w = {"A": 0.5, "B": 0.3, "C": 0.2}
    own = _book_returns(p)
    base = sleeve_figure(p, w, _tm(), p.index[0], p.index[-1], mode="lines", group="ticker")
    fig = sleeve_figure(p, w, _tm(), p.index[0], p.index[-1], mode="lines", group="ticker",
                        book_returns=own)
    total = np.asarray(_trace(fig, "Book total").y, dtype=float)
    assert np.allclose(total, own["total"].values)
    assert not np.allclose(total, np.asarray(_trace(base, "Book total").y, dtype=float))
    assert np.allclose(np.asarray(_trace(fig, "B").y, dtype=float), own["contrib"]["B"].values)


def test_time_weighted_basis_keeps_the_attribution():
    # contrib None (the time-weighted basis): the figure is the weight-path attribution.
    p = _prices()
    w = {"A": 0.5, "B": 0.3, "C": 0.2}
    own = dict(_book_returns(p), contrib=None, total=None)
    base = sleeve_figure(p, w, _tm(), p.index[0], p.index[-1], mode="lines", group="ticker")
    fig = sleeve_figure(p, w, _tm(), p.index[0], p.index[-1], mode="lines", group="ticker",
                        book_returns=own)
    assert np.allclose(np.asarray(_trace(fig, "Book total").y, dtype=float),
                       np.asarray(_trace(base, "Book total").y, dtype=float))


def test_pnl_mode_realises_only_what_the_ledger_realised():
    p = _prices()
    w = {"A": 0.5, "B": 0.3, "C": 0.2}
    own = _book_returns(p)
    fig = sleeve_figure(p, w, _tm(), p.index[0], p.index[-1], mode="pnl", group="ticker",
                        book_returns=own)
    realised_total = np.asarray(_trace(fig, "Realised total").y, dtype=float)
    # Zero until A's sale on day 50, then A's 2 points; B and C never realise anything,
    # whatever their weights did.
    assert np.allclose(realised_total[:50], 0.0) and np.allclose(realised_total[50:], 2.0)


def test_start_value_basis_draws_money_put_in_and_change_in_value():
    # "The book is 5k larger: 3k put in, 2k returns": the money-put-in band plus the returns
    # must equal the change-in-value line, in % and (with a scale) in pounds.
    p = _prices()
    w = {"A": 0.5, "B": 0.3, "C": 0.2}
    own = _book_returns(p)
    own["invested"] = pd.Series(np.linspace(0, 30, len(p)), index=p.index)
    own["scale"] = pd.Series(100.0, index=p.index)        # start value 10,000 -> 1 pt = 100
    fig = sleeve_figure(p, w, _tm(), p.index[0], p.index[-1], mode="stack", group="ticker",
                        book_returns=own)
    change = np.asarray(_trace(fig, "Change in value").y, dtype=float)
    assert np.allclose(change, own["total"].values + own["invested"].values)
    gbp = sleeve_figure(p, w, _tm(), p.index[0], p.index[-1], mode="stack", group="ticker",
                        book_returns=own, units="gbp")
    assert np.allclose(np.asarray(_trace(gbp, "Change in value").y, dtype=float), change * 100.0)
    assert gbp.layout.yaxis.tickprefix == "£"


def test_gbp_units_fall_back_to_percent_without_a_book():
    p = _prices()
    fig = sleeve_figure(p, {"A": 0.5, "B": 0.5}, _tm(), p.index[0], p.index[-1], units="gbp")
    assert fig.layout.yaxis.ticksuffix == "%"
