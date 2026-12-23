"""PUT HEDGE V2, STEP 1: V1 restated with premium paid by selling SPY.

V1 paid every premium from a cash balance that starts at zero and may go negative at no charge.
Here each configuration runs twice over the same windows: ``v1`` (free overdraft) and ``funded``
(SPY is sold whenever cash cannot cover the premium). Nothing else differs: same modelled prices,
no trading costs, and sale proceeds sit in cash earning nothing. In-sample.

Windows are the report's own 237 one-year windows, one started each month, plus its named periods
and the full history. About a minute and a half on four cores.

    PYTHONPATH=src:. python research/put_option_hedging/premium_funding_restatement.py out.csv
"""
import sys
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

import pipelines.option_grid_sweep as sweep
import pipelines.put_hedging_report as report


def job(args):
    """One configuration over one window: the report's own statistics plus what funding did."""
    strike, funded, start, end = args
    spot, iv = report._spy_window()
    res = sweep.run_config(floor=strike, monetise_drawdown=report.TRIGGER, spot=spot.loc[start:end],
                           iv=iv.loc[start:end], quiet=True, fund_premium=funded)
    blot, series = res["blotter"], res["series"]
    s0 = series["spot"].iloc[0]
    # Cash after each day's trades, rebuilt from the fills: the overdraft V1 never paid for.
    cash = s0 - blot.groupby("ts")["notional"].sum().cumsum()
    spy = blot[blot["symbol"] == "SPY"]
    puts = blot[blot["symbol"] != "SPY"]
    # A sale by the trigger leaves the rule FLAT that day; an expiry roll does not.
    flat = series["state"].astype(str).eq("FLAT")
    return {"strike": strike, "funding": "funded" if funded else "v1", "start": start, "end": end,
            **report._stats(series), "min_cash": cash.min() / s0,
            "spy_units_end": (spy["side"] * spy["qty"]).sum(),
            "premium": puts.loc[puts["side"] > 0, "notional"].sum() / s0,
            "sold": bool((flat & ~flat.shift(fill_value=False)).any())}


def summary(d):
    """The handoff's headline measures. ``cost`` is SPY's return less the hedge's, in points."""
    cost = (d["spy_ret"] - d["ret"]) * 100
    return pd.Series({
        "windows": len(d), "median_score": d["score"].median(),
        "smaller_drawdown": (d["dd"] < d["spy_dd"]).mean(), "median_cost": cost.median(),
        "mean_cost": cost.mean(), "cost_worst_tenth": cost.quantile(.9),
        "bad_drawdown": d["dd"].quantile(.9), "no_sale_windows": (~d["sold"]).sum(),
        "no_sale_median_cost": cost[~d["sold"]].median(),
        "median_overdraft": -d["min_cash"].median(), "worst_overdraft": -d["min_cash"].min(),
        "median_spy_units_end": d["spy_units_end"].median()})


if __name__ == "__main__":
    windows = report._starts("M", 252)
    named = {k: (a, b) for k, (_, a, b) in report.PERIODS.items()} | {"full": (None, None)}
    jobs = [(k, f, *w) for k in report.ext.EXTENDED_GRID for f in (False, True) for w in windows]
    # The named periods run on the chosen strike only.
    extra = [(report.STRIKE, f, *w) for w in named.values() for f in (False, True)]
    with ProcessPoolExecutor(4) as pool:
        rows = pd.DataFrame(pool.map(job, jobs + extra, chunksize=20))
    grid, periods = rows.iloc[:len(jobs)], rows.iloc[len(jobs):].copy()
    grid.to_csv(sys.argv[1], index=False)

    chosen = grid[grid["strike"] == report.STRIKE]
    print("=== Chosen hedge, 237 one-year windows ===")
    print(chosen.groupby("funding").apply(summary, include_groups=False).T.round(4).to_string())
    print("=== Median score by strike, 8% trigger ===")
    print(grid.pivot_table(index="strike", columns="funding", values="score",
                           aggfunc="median").round(3).to_string())
    print("=== Named periods, chosen hedge ===")
    periods.insert(0, "period", [k for k in named for _ in range(2)])
    print(periods.drop(columns=["strike", "start", "end"]).round(3).to_string(index=False))

    # CONTROL: no puts at all, only the smaller SPY holding the funded hedge ends with, from day
    # one, the rest in cash. The score rewards holding less SPY, so this is the part of any
    # improvement that owes nothing to the puts.
    spot = report._spy_window()[0]
    funded = chosen[chosen["funding"] == "funded"]
    control = []
    for r in funded.itertuples():
        seg = spot.loc[r.start:r.end]
        mix = r.spy_units_end * seg + (1 - r.spy_units_end) * seg.iloc[0]
        control.append(report._stats(pd.DataFrame({"equity": mix, "spot": seg})))
    control = pd.DataFrame(control)
    v1 = chosen[chosen["funding"] == "v1"]
    print("=== Where the higher score comes from ===")
    print(f"median score: v1 {v1['score'].median():.3f}, funded {funded['score'].median():.3f}, "
          f"less SPY and no puts {control['score'].median():.3f}")
    print(f"funded cost less v1 cost, window by window (points): "
          f"{((v1['ret'].to_numpy() - funded['ret'].to_numpy()) * 100).__abs__().mean():.2f} mean absolute, "
          f"{pd.Series((v1['ret'].to_numpy() - funded['ret'].to_numpy()) * 100).median():.2f} median")
