"""PLAN 13-08: from the hedge as first published to the self-financed one, one change at a time.

The main report and Appendix C changed six assumptions at once. This applies them in order, at three
strikes and the 8% trigger, so that no single change is credited with the work of another. Appendix C
prints the result (``option_grid_sweep.study_values``). In-sample.

    PYTHONPATH=src:. python research/put_option_hedging/self_financing_restatement.py

About five minutes on four cores. The result is saved to data/outputs/option_grid_extended_funded/.
"""

from concurrent.futures import ProcessPoolExecutor

import pandas as pd

import pipelines.option_grid_extension as ext
import pipelines.option_grid_sweep as sweep
import pipelines.put_hedging_report as report
from portutils.strategies.instruments.vol import SPIKE_SPEED

OUT = ext.EXT_DIR / "restatement_steps.csv"
STRIKES = (0.80, 0.90, 0.95)
# Each step adds its settings to those above it. The first is the page as published on 22 December,
# and the last is ``sweep.run_funded``.
STEPS = {
    "As first published": {},
    "Fall measured from the price at purchase": dict(purchase_reference=True),
    "Premiums paid by selling SPY": dict(fund_premium=True),
    "Three quarters of the budget": dict(hedge_ratio=sweep.HEDGE_SIZE),
    "Smaller response to volatility spikes": dict(spike_speed=SPIKE_SPEED),
    "2% cost on each side": dict(half_spread=sweep.HALF_SPREAD),
    "Proceeds buy SPY": dict(reinvest=True),
}


def job(args):
    step, strike, period, start, end = args
    settings = {}
    for name, extra in STEPS.items():
        settings.update(extra)
        if name == step:
            break
    spot, iv = report._spy_window()
    res = sweep.run_config(floor=strike, monetise_drawdown=report.TRIGGER, spot=spot.loc[start:end],
                           iv=iv.loc[start:end], quiet=True, **settings)
    return {"step": step, "strike": strike, "period": period, "start": start,
            "min_cash": sweep.lowest_cash(res), **report._stats(res["series"])}


def main():
    windows = [("window", *w) for w in report._starts("M", 252)]
    windows.append(("crisis", *report.PERIODS["crisis"][1:]))
    jobs = [(s, k, *w) for s in STEPS for k in STRIKES for w in windows]
    with ProcessPoolExecutor(sweep.WORKERS) as pool:
        rows = pd.DataFrame(pool.map(job, jobs, chunksize=20))
    rows.to_csv(OUT, index=False)
    # The last step must be the runs behind the pages, or the bridge ends somewhere else.
    last = rows[(rows["step"] == list(STEPS)[-1]) & (rows["strike"] == report.STRIKE)]
    direct = report._stats(report.fresh_run(report.STRIKE, report.TRIGGER,
                                            *report.PERIODS["crisis"][1:])["series"])
    assert abs(last[last["period"] == "crisis"]["ret"].iloc[0] - direct["ret"]) < 1e-12
    for period in ("crisis", "window"):
        part = rows[rows["period"] == period]
        for col in ("ret", "score", "dd", "min_cash"):
            print(period, col)
            print(part.pivot_table(index="step", columns="strike", values=col, aggfunc="median",
                                   sort=False).round(3).to_string())


if __name__ == "__main__":
    main()
