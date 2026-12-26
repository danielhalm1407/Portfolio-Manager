"""The worked example in Appendix A, and the split of the January 2026 puts in Appendix C."""

import re

import numpy as np
import pytest

import pipelines.option_grid_extension as ext
from pipelines.site_paths import RESEARCH_WRITEUPS
from portutils.strategies.attribution import put_value, shapley_put_attribution

START, END, STRIKE = dict(spot=100, base=.16, tau=.25), dict(spot=92, base=.25, tau=.10), 90


def _value(spot=100, base=.16, tau=.25, ref=100):
    return put_value(spot, STRIKE, tau, base, ref)[0]


def test_the_table_in_appendix_a_is_what_the_pricer_gives():
    text = (RESEARCH_WRITEUPS / "option_ladder_prices_probe.md").read_text(encoding="utf-8")
    before, after = _value(), _value(92, .25, .10, 92)
    assert f"from ${before:.2f} to ${after:.2f}, a gain of ${after - before:.2f}" in text
    alone = {"SPY price": _value(spot=92), "Implied volatility level": _value(base=.25),
             "Skew slide": _value(ref=92), "Time decay": _value(tau=.10)}
    alone = {k: v - before for k, v in alone.items()}
    split = dict(zip(("SPY price", "Skew slide", "Implied volatility level", "Time decay"),
                     shapley_put_attribution(START, END, STRIKE).values()))
    for name in alone:
        row = re.search(rf"\| {name} \| ([+−][\d.]+) \| ([+−][\d.]+) \|", text)
        shown = [float(x.replace("−", "-")) for x in row.groups()]
        assert shown == [round(alone[name], 2), round(split[name], 2)], name
    # The point of the example: only the average over every order adds up to the change.
    assert sum(split.values()) == pytest.approx(after - before)
    assert sum(alone.values()) - (after - before) > 0.5


@pytest.mark.parametrize("strike", (0.70, 0.95))
def test_the_split_uses_the_prices_the_hedge_was_run_on(strike):
    a = ext.first_leg_attribution("SPY", strike)
    assert np.allclose(1 + a[["spot", "skew_slide", "vol_level", "time"]].sum(axis=1), a["multiple"])
    run = ext._run_2026("SPY", strike, 0.08)["series"]["multiple"].astype(float).reindex(a.index)
    # Until the first sale the two differ only by the 2% paid on each side of a trade.
    ratio = (a["multiple"] / run)[:"2026-03-13"]
    assert np.allclose(ratio, 1.02 / 0.98, rtol=1e-3)
    # Whether SPY helps or hurts a put follows where it stands against its price at purchase.
    moved = a["spot_px"] - a["spot_px"].iloc[0]
    assert ((a["spot"] > 0) == (moved < 0))[moved.abs() > 1e-9].all()
