"""The comparison tables of the put-hedge pages, drawn as charts (pipelines/put_hedge_levels.py)."""

import re
from pathlib import Path

import pytest

import pipelines.option_grid_figures as gridfig
import pipelines.put_hedge_levels as levels

BASIS = """| Rule | Effective Cost Basis, 9 Mar 2009 | Units | Return | Effective Cost Basis, 31 Dec 2010 | Units | Return | Maximum Drawdown |
|---|---|---|---|---|---|---|---|
| SPY only | 154 | 1.00 | −55.9% | 154 | 1.00 | −18.5% | 56.5% |
| Blind roll | 160 | 0.93 | −43.1% | 174 | 0.89 | −27.8% | 46.9% |
| Sell all at 8%, into SPY | 133 | 1.16 | −48.8% | 144 | 1.07 | −11.9% | 49.7% |"""

RECOVERY = """| Rule | SPY Units at the Low | Puts at the Low | Return from SPY | Return from Puts | Total Return | Share of the Loss Recovered | Trading Days to Recover Half |
|---|---|---|---|---|---|---|---|
| SPY only | 1.00 |  | +84.7 |  | +84.7% | 67% | 175 trading days, by 16 Nov 2009 |
| Blind roll | 0.93 | 1.17 | +60.4 | −33.4 | +27.0% | 36% | Not by then (458) |
| Sell all at 8%, into SPY | 1.16 | 0.00 | +81.6 | −9.4 | +72.2% | 76% | 132 trading days, by 15 Sep 2009 |"""


def _points(fig, name, axis):
    """{ring or filled: height} of one strategy in one panel."""
    return {t.marker.symbol: t.y[0] for t in fig.data
            if t.mode == "markers" and t.name == name and t.x[0] is not None and (t.yaxis or "y") == axis}


def test_table_cells_are_read_with_their_sign_and_unit():
    assert levels.num("−27.8%") == pytest.approx(-.278) and levels.num("+84.7") == 84.7
    assert levels.num("8.62×") == 8.62 and levels.num("**1.33**") == 1.33
    assert levels.num("") is None and levels.num("Not by then (458)") is None and levels.num("–") is None
    assert levels.sales("30 March at 1.25×, 20 November at 8.62×") == [
        (1.25, "1.25× cost on 30 March"), (8.62, "8.62× cost on 20 November")]
    assert levels.sales("Not sold") == []


def test_cost_basis_is_a_ring_at_the_low_and_a_circle_at_the_end_with_spy_as_the_line():
    fig = levels.cost_basis_levels(BASIS, "x")
    rule = "Sell all at 8%, into SPY"
    assert _points(fig, rule, "y") == {"circle-open": 133, "circle": 144}
    assert _points(fig, rule, "y2") == pytest.approx({"circle-open": -.488, "circle": -.119})
    assert _points(fig, rule, "y3") == pytest.approx({"circle": .497})
    lines = {(t.yaxis or "y", round(t.y[0], 3)) for t in fig.data if t.mode == "lines+text"}
    # SPY's basis never moves, so its two readings share one line.
    assert lines == {("y", 154), ("y2", -.559), ("y2", -.185), ("y3", .565)}


def test_the_recovery_counts_trading_days_and_says_when_half_was_not_recovered():
    fig = levels.recovery_levels(RECOVERY)
    assert _points(fig, "Sell all at 8%, into SPY", "y4") == {"circle": 132}
    assert _points(fig, "Blind roll", "y4") == {"circle-open": 458}
    words = [t.text[0] for t in fig.data if t.name == "Sell all at 8%, into SPY" and t.yaxis == "y4"]
    assert "132 trading days, by 15 Sep 2009" in words[0]
    assert _points(fig, "Sell all at 8%, into SPY", "y2") == {"circle-open": 81.6, "circle": -9.4}


def test_every_legend_switch_controls_something_and_a_closed_name_starts_hidden():
    fig = levels.recovery_levels(RECOVERY, closed=("Blind roll",))
    switches = {t.meta["key"] for t in fig.data if "key" in t.meta}
    used = {k for t in fig.data for k in t.meta["keys"]}
    assert switches == used
    assert all(t.visible == "legendonly" for t in fig.data if t.name == "Blind roll")


def test_a_series_can_have_its_own_shape_axis_and_wait_in_the_legend():
    fig = gridfig.fig_levels(["4%", "5%"], [
        dict(title="Sales", right="Falls", px=100, series=[
            levels.ser(["195", "174"], "Windows", group="Sales", bar=True, colour="#888888"),
            levels.ser(["28", "26"], "Falls", group="Sales", right=True, colour="#ffffff")]),
        dict(title="Days", series=[levels.ser(["58", "60"], "Either", group="Use", hatch=True, colour="#f39335"),
                                   levels.ser(["1", "2"], "Total", group="Use", symbol="square", off=True)])], "x", lines=True)
    drawn = {t.name: t for t in fig.data if t.x[0] is not None}
    assert drawn["Windows"].type == "bar" and drawn["Windows"].yaxis != drawn["Falls"].yaxis
    assert drawn["Either"].meta["texture"] == "hatch" and drawn["Total"].marker.symbol == "square"
    waiting = {t.name for t in fig.data if t.visible == "legendonly"}
    assert waiting == {"Total"}
    assert fig.layout.yaxis.domain[1] - fig.layout.yaxis.domain[0] < fig.layout.yaxis3.domain[1] - fig.layout.yaxis3.domain[0]


def test_a_write_up_places_only_figures_that_exist():
    """The placeholder is a comment, so a misspelt one would leave no trace on the page."""
    source = Path(levels.__file__).read_text(encoding="utf-8")
    built = set(re.findall(r'"(levels-[\w-]+)"', source))
    for name in ("option_moneyness_optimisation", "put_hedging_v2_report"):
        text = (Path(__file__).parents[1] / "research/put_option_hedging" / f"{name}.md").read_text(encoding="utf-8")
        placed = re.findall(r"<!--FIGURE:([\w-]+)-->", text)
        assert placed and len(placed) == len(set(placed))
        assert {p for p in placed if p.startswith("levels-")} <= built
    assert hasattr(gridfig, "fig_levels")
