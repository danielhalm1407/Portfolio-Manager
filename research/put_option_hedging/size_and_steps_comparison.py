"""PUT HEDGE V2, PLAN 13-06: how big the hedge should be, and selling it in steps into SPY.

Every case funds premium by selling SPY, takes the full volatility-spike haircut and pays a 2%
spread on options (steps 1 and 2). SPY trades are free. The rules and sizes were written down in
``.paul/phases/13-walk-forward-validation/13-06-PLAN.md`` before any result was seen. In-sample.

    PYTHONPATH=src:. python research/put_option_hedging/size_and_steps_comparison.py out.csv

About two minutes on four cores.
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

import pipelines.option_grid_sweep as sweep
import pipelines.put_hedging_report as report
from portutils.strategies.instruments.vol import SPIKE_SPEED
from portutils.strategies.rules.options import PortfolioBudgetPutRule, SteppedPutRule

sys.path.insert(0, str(Path(__file__).resolve().parent))
from premium_funding_restatement import summary  # noqa: E402

SIZES = (0.5, 0.75, 1.0)
STEP = 0.05
# run_config only hands the worth-its-cost guard to the two rules it knows, so it is passed here.
STEPPED = dict(rule_cls=SteppedPutRule, monetise_drawdown=STEP, reinvest=True,
               monetise_min_multiple=sweep.MONETISE_MIN_MULTIPLE)
RULES = {"V1, cash": dict(monetise_drawdown=report.TRIGGER),
         "all at 8%, SPY": dict(monetise_drawdown=report.TRIGGER, reinvest=True),
         "all at 5%, SPY": dict(monetise_drawdown=STEP, reinvest=True),
         "thirds, SPY": dict(step_mode="slice", **STEPPED),
         "step down, SPY": dict(step_mode="down", **STEPPED)}
# Appendix D now tests the later 8% step alongside blind quarterly renewal.
# Keep the earlier cases available for reproducing the original main-page excerpt.
LEGACY = RULES.copy()
RULES.update({"step 8%, SPY": dict(STEPPED, monetise_drawdown=.08),
              "blind roll": dict(monetise_drawdown=None)})
CASES = {(name, size): dict(hedge_ratio=size, purchase_reference=True, **kw) for name, kw in RULES.items() for size in SIZES}
# The cap sets its own spend, so a size does not apply to it.
CASES[("V1, 5% yearly cap", 1.0)] = dict(monetise_drawdown=report.TRIGGER, budget_pct=0.05, purchase_reference=True,
                                         rule_cls=PortfolioBudgetPutRule)


def job(args):
    """One case over one window: the report's statistics, plus premium, sales and lowest cash."""
    case, start, end = args
    spot, iv = report._spy_window()
    res = sweep.run_config(floor=report.STRIKE, spot=spot.loc[start:end], iv=iv.loc[start:end],
                           quiet=True, fund_premium=True, spike_speed=SPIKE_SPEED,
                           half_spread=0.02, **CASES[case])
    blot, series, events = res["blotter"], res["series"], res["rule"].events_frame()
    s0 = series["spot"].iloc[0]
    spy, puts = blot[blot["symbol"] == "SPY"], blot[blot["symbol"] != "SPY"]
    # An early sale is one the trigger made. Settling at expiry is logged as a roll.
    early = events[(events["action"] == "close") & events["reason"].isin(["monetise", "step"])]
    # A trigger on the settlement date can start the wait, but the cash is
    # intrinsic value. Count only closes strictly before expiry as early sales.
    early = early[early["bar"] < early["symbol"].str.extract(r"@b(\d+)")[0].astype(int)]
    # New money only: a step down swaps one put for a cheaper one and spends nothing extra.
    swapped = events[(events["action"] == "open") & (events["reason"] == "step")]["symbol"]
    new = puts[(puts["side"] > 0) & ~puts["symbol"].isin(swapped)]
    return {"rule": case[0], "size": case[1], "start": start, "end": end, **report._stats(series),
            "min_cash": (s0 - blot.groupby("ts")["notional"].sum().cumsum()).min() / s0,
            "spy_units_end": (spy["side"] * spy["qty"]).sum(),
            "premium": new["notional"].sum() / s0, "sales": early["ts"].nunique(),
            "sold": len(early) > 0}


if __name__ == "__main__":
    windows = report._starts("M", 252)
    named = {k: (a, b) for k, (_, a, b) in report.PERIODS.items()} | {"full": (None, None)}
    jobs = [(c, *w) for c in CASES for w in windows]
    extra = [(c, *w) for w in named.values() for c in CASES]
    with ProcessPoolExecutor(4) as pool:
        rows = pd.DataFrame(pool.map(job, jobs + extra, chunksize=20))
    grid, periods = rows.iloc[:len(jobs)], rows.iloc[len(jobs):].copy()
    periods.insert(0, "period", [k for k in named for _ in CASES])
    pd.concat([grid.assign(period="window"), periods]).to_csv(sys.argv[1], index=False)
    assert rows["min_cash"].min() > -1e-9, "a run borrowed"

    by = grid.groupby(["rule", "size"], sort=False)
    table = by.apply(summary, include_groups=False).astype(float)
    table["mean_premium"] = by["premium"].mean() * 100
    # How MUCH smaller the drawdown is, which "how often" cannot show.
    table["median_dd_cut"] = by.apply(lambda d: ((d["spy_dd"] - d["dd"]) * 100).median(),
                                      include_groups=False)
    print("SPY 90th percentile drawdown", round(grid["spy_dd"].quantile(.9), 3))
    print(table[["median_score", "smaller_drawdown", "median_dd_cut", "bad_drawdown", "median_cost",
                 "mean_cost", "cost_worst_tenth", "no_sale_windows", "no_sale_median_cost",
                 "mean_premium"]].round(3).to_string())
    for col in ("ret", "dd"):
        print(f"=== {col} by period, SPY first ===")
        wide = periods.pivot_table(index=["rule", "size"], columns="period", values=col, sort=False)
        wide.loc[("SPY", 1.0), :] = periods.groupby("period")["spy_" + col].first()
        print((wide * 100).round(1).to_string())
    print(periods.pivot_table(index=["rule", "size"], columns="period", values="sales",
                              sort=False).to_string())
