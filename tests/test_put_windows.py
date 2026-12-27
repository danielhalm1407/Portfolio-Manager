"""The four window charts of the main report: optional puts, dated panels, and what the text says (13-10)."""

import pytest

from pipelines import option_grid_figures as gridfig
from pipelines import put_hedging_report as report
from portutils.strategies.scoring import classify_option_events
from portutils.viz import theme


def _run(period, strike, trigger):
    _, start, end = report.PERIODS[period]
    return report.fresh_run(strike, trigger, start, end or report._spy_window()[0].index[-1])


def _sales(period, strike, trigger):
    events = classify_option_events(_run(period, strike, trigger)["blotter"], "SPY")
    return int((events["event"] == gridfig.MONETISE).sum())


def _stack(period="calm"):
    runs = {f"{k:.2f}x, {t:.0%}": _run(period, k, t)
            for k, t in ((report.STRIKE, report.TRIGGER), *report.ALTERNATIVES[:2])}
    spot = next(iter(runs.values()))["series"]["spot"]
    styles = {name: {"colour": theme.CATEGORICAL[i + 1], "opacity": 1.0, "dash": "solid"}
              for i, name in enumerate(runs)}
    return runs, gridfig.fig_moneyness_stack(runs, spot, positions=True, styles=styles, opened=[next(iter(runs))])


@pytest.mark.parametrize("period,sales", [("crisis", 4), ("calm", 0), ("mixed", 0), ("latest", 2)])
def test_headings_count_the_sales_of_the_hedge_followed(period, sales):
    assert _sales(period, report.STRIKE, report.TRIGGER) == sales


def test_text_on_the_alternatives_holds():
    # Calm: only the 4% trigger sold. Mixed: nothing did.
    calm = {(k, t): _sales("calm", k, t) for k, t in report.ALTERNATIVES}
    assert [key for key, n in calm.items() if n] == [(report.STRIKE, 0.04)]
    assert not any(_sales("mixed", k, t) for k, t in report.ALTERNATIVES)


def test_a_stack_opens_on_the_chosen_run_only():
    runs, fig = _stack()
    first = next(iter(runs))
    for tr in fig.data:
        if tr.legendgroup in runs:
            assert (tr.visible == "legendonly") == (tr.legendgroup != first)
    assert "Implied volatility" in {tr.name for tr in fig.data}


def test_every_panel_gets_dates_and_keeps_its_height():
    _, fig = _stack()
    gridfig._set_title(fig, "Title", "Sub-title")

    def heights():
        plot = fig.layout.height - fig.layout.margin.t - (80 if fig.layout.margin.b is None else fig.layout.margin.b)
        return [(ax.domain[1] - ax.domain[0]) * plot for ax in fig.select_yaxes()]

    before, tall = heights(), fig.layout.height
    gridfig.dates_on_every_panel(fig)
    assert heights() == pytest.approx(before) and fig.layout.height == tall + 3 * 24
    assert all(ax.showticklabels and ax.tickformatstops[0].value == "%b %Y" for ax in fig.select_xaxes())


def test_the_name_of_the_crisis_keeps_its_capitals():
    assert theme.sentence_case("Great Financial Crisis: Maximum Drawdown") == "Great Financial Crisis: maximum drawdown"
    assert theme.sentence_case("Losses in a Crisis") == "Losses in a crisis"
