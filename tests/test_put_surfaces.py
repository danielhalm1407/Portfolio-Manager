"""The switchable surfaces and the sentence-case titles of the put-hedge pages (13-10)."""
import re

import numpy as np
import plotly.graph_objects as go
import pytest

from pipelines import put_hedging_report as report
from portutils.viz import theme

if not report.FRESH_GRID.exists():
    pytest.skip("the saved one-year windows are not on this machine", allow_module_level=True)


@pytest.fixture(scope="module")
def grid():
    return report.fresh_grid()


@pytest.mark.parametrize("measure, column, spy, sign", [
    ("score", "score", None, 1), ("dd", "dd", "spy_dd", -1), ("equity", "ret", "spy_ret", 1)])
@pytest.mark.parametrize("view, kind, q", [
    ("median", None, .5), ("worst10", None, .1), ("worst20", None, .2),
    ("drawdown", "drawdown", .5), ("calm", "calm", .5)])
def test_every_view_prints_the_quantile_of_its_own_windows(grid, measure, column, spy, sign, view, kind, q):
    # Counted again here from the saved file, without the page's own helpers.
    d = grid[~grid["blind_roll"].astype(bool)]
    d = d if kind is None else d[d["kind"] == kind]
    q = q if sign == 1 else 1 - q
    unit = {"score": lambda x: x, "dd": lambda x: 100 * x, "equity": lambda x: 100 * (1 + x)}[measure]
    cells, level, n = report.surface_cells(grid, measure)[view]
    assert n == d["window"].nunique()
    assert len(cells) == 13 * 12
    for strike, trigger in ((0.70, 0.04), (0.90, 0.08), (1.00, 0.15)):
        part = d[np.isclose(d["floor"], strike) & np.isclose(d["monetise_drawdown"], trigger)]
        assert len(part) == n
        assert report._cell_at(cells, strike, trigger) == pytest.approx(unit(part[column].quantile(q)))
        expected = 1.0 if spy is None else unit(part[spy].quantile(q))
        assert level == pytest.approx(expected)


@pytest.mark.parametrize("measure", ["score", "dd", "equity"])
def test_white_is_spy_and_blue_is_better(grid, measure):
    figs = report.surface_tabs(grid, measure)
    assert [f.layout.meta["tab"] for f in figs.values()] == [name for name, *_ in report.SURFACE_VIEWS.values()]
    reaches = set()
    for (view, (cells, spy, _)), fig in zip(report.surface_cells(grid, measure).items(), figs.values()):
        surface = fig.data[0]
        assert surface.zmid == pytest.approx(spy)
        assert surface.zmax - spy == pytest.approx(spy - surface.zmin)
        assert cells["score"].between(surface.zmin, surface.zmax).all(), view
        reaches.add(round(surface.zmax - surface.zmin, 6))
        # RdBu runs from red to blue, so a measure where lower is better has it turned round.
        assert bool(surface.reversescale) == (measure == "dd")
    assert len(reaches) == 1


@pytest.mark.parametrize("before, after", [
    ("Maximum Drawdown", "Maximum drawdown"),
    ("SPY Units", "SPY units"),
    ("Crisis: October 2007 to March 2009", "Crisis: October 2007 to March 2009"),
    ("Four Strikes, Sold at an 8% Fall, 2007 to 2009", "Four strikes, sold at an 8% fall, 2007 to 2009"),
    ("Layer 3 — the Penalised B-spline, Smoothing Chosen by GCV", "Layer 3 — the penalised B-spline, smoothing chosen by GCV"),
    ("Quant Guild rule", "Quant Guild rule"),
    ("The Long-Run Lead<br>without Its Best Days", "The long-run lead<br>without its best days"),
    ("<b>Median Score</b>", "<b>Median score</b>"),
])
def test_sentence_case(before, after):
    assert theme.sentence_case(before) == after


def test_sentence_case_leaves_the_subtitle_and_dated_events_alone():
    fig = go.Figure([go.Scatter(x=[1], y=[1], name="Fed Chair Powell", legendgroup="event: rates"),
                     go.Scatter(x=[1], y=[1], name="All Windows")])
    fig.update_layout(title="A Long Title<br>on Two Lines<br><sub>Prose about Iran and Israel.</sub>")
    fig.add_annotation(text="Fed Chair Powell", x=1, y=1, xref="x", yref="y")
    theme.apply_sentence_case(fig)
    assert fig.layout.title.text == "A long title<br>on two lines<br><sub>Prose about Iran and Israel.</sub>"
    assert [t.name for t in fig.data] == ["Fed Chair Powell", "All windows"]
    assert fig.layout.annotations[0].text == "Fed Chair Powell"


def test_the_write_ups_ask_for_no_scatter_and_no_about():
    folder = report.WRITE_UP.parent
    text = report.WRITE_UP.read_text(encoding="utf-8")
    assert not re.search(r"\babout (\{\{|\d)", text)
    assert "FIGURE:outcomes" not in (folder / "put_hedging_v2_report.md").read_text(encoding="utf-8")
