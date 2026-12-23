"""PUT HEDGE V2, STEP 2: the hedge with a volatility-spike haircut and bid/ask costs.

Every case funds premium by selling SPY (step 1). The haircut is ``damp_spike``: full strength is
the calibration to one listed SPY put, half strength is a sensitivity, because that calibration
rests on one short-lived spike and is probably too harsh for a long crisis. The spread is a share
of the option's mid price, on every purchase and early sale. 2% is an ASSUMPTION: the listed SPY
puts' last trades sat a median 1.5% from the midpoint, 5% or more in the worst tenth, hence 5% as
the stress. No quoted bid/ask history was available. In-sample.

    PYTHONPATH=src:. python research/put_option_hedging/spike_and_spread_restatement.py out.csv [strikes]

About 40 seconds on four cores. ``strikes`` instead runs all 13 strikes on the central case.
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

import pipelines.option_grid_sweep as sweep
import pipelines.put_hedging_report as report
from portutils.strategies import scoring
from portutils.strategies.instruments.vol import SPIKE_SPEED

sys.path.insert(0, str(Path(__file__).resolve().parent))
from premium_funding_restatement import summary  # noqa: E402

# Takes off about half as much as the full calibration does at three months.
HALF_SPEED = 4.2
CASES = {"step 1": {}, "spread 2%": dict(half_spread=0.02),
         "half haircut": dict(spike_speed=HALF_SPEED), "full haircut": dict(spike_speed=SPIKE_SPEED),
         "half + 2%": dict(spike_speed=HALF_SPEED, half_spread=0.02),
         "full + 2%": dict(spike_speed=SPIKE_SPEED, half_spread=0.02),
         "full + 5%": dict(spike_speed=SPIKE_SPEED, half_spread=0.05)}
CENTRAL = "full + 2%"


def job(args):
    """One case over one window: the report's statistics, plus what the sales raised."""
    strike, case, start, end = args
    spot, iv = report._spy_window()
    res = sweep.run_config(floor=strike, monetise_drawdown=report.TRIGGER, spot=spot.loc[start:end],
                           iv=iv.loc[start:end], quiet=True, fund_premium=True, **CASES[case])
    blot, series = res["blotter"], res["series"]
    s0 = series["spot"].iloc[0]
    spy, puts = blot[blot["symbol"] == "SPY"], blot[blot["symbol"] != "SPY"]
    # The first flat day of each spell is the day the trigger sold.
    flat = series["state"].astype(str).eq("FLAT")
    sales = flat.index[flat & ~flat.shift(fill_value=False)]
    early = puts[(puts["side"] < 0) & puts["ts"].isin(sales)]
    paid = puts[puts["side"] > 0].set_index("symbol")["price"]
    return {"strike": strike, "case": case, "start": start, "end": end, **report._stats(series),
            "kind": scoring.window_kind(series["spot"]),
            "min_cash": (s0 - blot.groupby("ts")["notional"].sum().cumsum()).min() / s0,
            "spy_units_end": (spy["side"] * spy["qty"]).sum(),
            "premium": puts.loc[puts["side"] > 0, "notional"].sum() / s0,
            "sale_multiple": (early["price"] / early["symbol"].map(paid)).mean(),
            "sold": len(sales) > 0}


if __name__ == "__main__":
    strikes_only = "strikes" in sys.argv[2:]
    windows = report._starts("M", 252)
    extra = []
    if strikes_only:
        jobs = [(k, CENTRAL, *w) for k in report.ext.EXTENDED_GRID for w in windows]
    else:
        named = {k: (a, b) for k, (_, a, b) in report.PERIODS.items()} | {"full": (None, None)}
        jobs = [(report.STRIKE, c, *w) for c in CASES for w in windows]
        extra = [(report.STRIKE, c, *w) for w in named.values()
                 for c in ("step 1", "half + 2%", CENTRAL)]
    with ProcessPoolExecutor(4) as pool:
        rows = pd.DataFrame(pool.map(job, jobs + extra, chunksize=20))
    grid = rows.iloc[:len(jobs)]
    grid.to_csv(sys.argv[1], index=False)
    if strikes_only:
        print("=== By strike, 8% trigger, " + CENTRAL + " ===")
        print(grid.groupby("strike").apply(summary, include_groups=False)[
            ["median_score", "smaller_drawdown", "median_cost",
             "no_sale_median_cost"]].astype(float).round(3).to_string())
    else:
        table = grid.groupby("case", sort=False).apply(summary, include_groups=False)
        table["sale_multiple"] = grid.groupby("case")["sale_multiple"].median()
        print("=== 0.90x, 8% trigger, 237 one-year windows ===")
        print(table.drop(columns=["windows", "median_overdraft"]).astype(float).T.round(3).to_string())
        print("=== Share of windows with a smaller drawdown than SPY, by market type ===")
        print(grid.assign(less=(grid["dd"] < grid["spy_dd"]).astype(float)).pivot_table(
            index="kind", columns="case", values="less", sort=False).round(3).to_string())
        periods = rows.iloc[len(jobs):].copy()
        periods.insert(0, "period", [k for k in named for _ in range(3)])
        print("=== Named periods ===")
        print(periods[["period", "case", "ret", "spy_ret", "dd", "spy_dd", "score",
                       "sale_multiple"]].round(3).to_string(index=False))
