"""CAN VIX STAND IN FOR SPY'S IMPLIED VOLATILITY? (11-04, AC-2, 2026-12-26)

    python -m pipelines.vol_mapping_check

Prices the published put hedges again from 2006, on VIX brought to SPY's level by a mapping fitted on
the OTHER half of the dates, and compares the 237 one-year windows with the published ones. If they do
not agree here, where the answer is known, VIX cannot be trusted before 2006.

NOTHING BEFORE 2006 IS RUN. That period is kept for one test, and ``inputs`` stops if a day of it appears.

The limits, the mapping that decides and the readings were written in 11-04-PLAN.md before the run.
Hedges, windows and scores are ``put_hedging_report``'s own. Only the volatility series changes.
Writes ``data/outputs/vol_mapping_check/``: scores and errors, and never the source series.
"""

import json
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

import pipelines.option_grid_sweep as sweep
import pipelines.put_hedging_report as report
from pipelines.build_long_history import STORE
from portutils.analysis import vol_mapping as vm
from portutils.strategies.blotter import trade_log
from portutils.utils.config import PROJECT_ROOT

OUT = PROJECT_ROOT / "data" / "outputs" / "vol_mapping_check"
SCORE_LIMIT, DRAWDOWN_LIMIT = 0.02, 0.01
FIRST_DAY = pd.Timestamp("2006-01-09")

# name: (trigger, variant, size). The strike is 0.90x for all four.
HEDGES = {"Blind roll": (None, "spy", .75), "Sell all at 8%, 75%": (.08, "spy", .75),
          "Step down at 8%, 75%": (.08, "step", .75), "Step down at 8%, 50%": (.08, "step", .50)}
# The same without the limit on volatility spikes.
UNDAMPED = {"spy": "undamped", "step": "step undamped"}


# ============================================================================
# THE SERIES
# ============================================================================
def inputs():
    """``(measured, vix, suspect days, the saved file's factor)``, volatilities in decimals, over the
    scored days."""
    measured = report._spy_window()[1].loc[:sweep.LAST_SCORED]
    vix = pd.read_parquet(STORE / "long_history_close.parquet", columns=["VIX"])["VIX"]
    vix = vix.reindex(measured.index) / 100
    if vix.isna().any():
        raise ValueError(f"VIX lacks {int(vix.isna().sum())} days of the study")
    if measured.index[0] < FIRST_DAY:
        raise ValueError("a day before 2006 is in the series, and that period is reserved")
    saved = json.loads((STORE / "long_history_manifest.json").read_text(encoding="utf-8"))
    suspect = [d["day"] for d in saved["suspect_days"]["SPY implied volatility"]]
    return measured, vix, pd.DatetimeIndex(suspect), 100 * saved["joins"]["SPY_IV_LONG"][-1]["join_ratio"]


def series_to_run():
    """``({name: volatility}, {name: fits})``."""
    measured, vix, suspect, factor = inputs()
    # The measured series runs too: it must give the published numbers back, or the comparison is void.
    runs, fits = {"measured": measured, "measured, days replaced": vm.replace_days(measured, vix, suspect)}, {}
    for m in vm.METHODS:
        runs[m], fits[m] = vm.cross_fit(measured, vix, m)
    for m in ("ratio", "line"):
        name = f"{m}, days left out"
        runs[name], fits[name] = vm.cross_fit(measured, vix, m, suspect)
    runs["saved factor"], fits["saved factor"] = factor * vix, {"all": {"intercept": 0.0, "slope": factor}}
    return runs, fits


# ============================================================================
# THE RUNS
# ============================================================================
def _start(series):
    # Each worker is handed the series once, instead of with every one of several thousand windows.
    global _SERIES
    _SERIES = series


def _run(job):
    name, hedge, damped, start, end = job
    trigger, variant, size = HEDGES[hedge]
    variant = variant if damped else UNDAMPED[variant]
    row = report._fresh_score((hedge, report.STRIKE, trigger, start, end, variant, size), iv=_SERIES[name])
    return {"series": name, "hedge": hedge, "damped": damped, **row}


def windows(runs):
    """Every hedge on every series and window. Saved: delete the file to run again."""
    path = OUT / "windows.csv"
    if not path.exists():
        # Without the limit on spikes, only what that reading needs.
        jobs = [(s, h, d, *w) for d in (True, False) for s in runs for h in HEDGES
                for w in report._starts("M", 252) if d or s in ("measured", *vm.METHODS)]
        OUT.mkdir(parents=True, exist_ok=True)
        # Twice the usual workers, as ``fresh_sizes``: short runs with little memory each.
        with ProcessPoolExecutor(2 * sweep.WORKERS, initializer=_start, initargs=(runs,)) as pool:
            pd.DataFrame(pool.map(_run, jobs, chunksize=20)).to_csv(path, index=False)
    return pd.read_csv(path)


def published():
    """The same four hedges from the files behind the published pages."""
    size = pd.read_csv(report.FRESH_SIZES)
    full = {"spy": pd.read_csv(report.FRESH_GRID), "step": pd.read_csv(report.FRESH_STEPS)}
    out = []
    for hedge, (trigger, variant, share) in HEDGES.items():
        d = full[variant] if share == .75 else size[(size["size"] == share) & (size["variant"] == variant)]
        at = d["monetise_drawdown"].isna() if trigger is None else d["monetise_drawdown"].eq(trigger)
        out.append(d[(d["floor"] == report.STRIKE) & at].assign(hedge=hedge))
    return pd.concat(out)


# ============================================================================
# THE VERDICT
# ============================================================================
def levels(d):
    """Median score and bad drawdown of the five portfolios, SPY's read from the same windows."""
    by = d.groupby("hedge", sort=False)
    out = pd.DataFrame({"score": by["score"].median(), "bad_dd": by["dd"].quantile(.9)})
    out.loc["SPY alone"] = [1.0, d.drop_duplicates("start")["spy_dd"].quantile(.9)]
    return out


def judge(new, old):
    """``(table, verdicts)`` against the plan's limits."""
    t = new.join(old, rsuffix="_ref")
    t["score_gap"], t["dd_gap"] = t["score"] - t["score_ref"], t["bad_dd"] - t["bad_dd_ref"]
    same = lambda c: list(t[c].sort_values().index) == list(t[f"{c}_ref"].sort_values().index)  # noqa: E731
    v = {"score": bool((t["score_gap"].abs() <= SCORE_LIMIT).all()),
         "drawdown": bool((t["dd_gap"].abs() <= DRAWDOWN_LIMIT).all()),
         "order": same("score") and same("bad_dd")}
    return t, {**v, "pass": all(v.values())}


def half_cases(of, fits):
    """Each half on its own, on the windows that lie wholly inside it. Added after the first result
    (2026-12-26), so it qualifies the verdict and does not decide it."""
    out = {}
    for half in ("first", "second"):
        inside = lambda d: d[(d["start"] >= fits["line"][half]["from"]) & (d["end"] <= fits["line"][half]["to"])]  # noqa: E731, B023
        old = levels(inside(of("measured")))
        out |= {f"{s}, {half} half": (levels(inside(of(s))), old) for s in vm.METHODS}
    return out


def worst_blotters(d, runs, chosen):
    """The trades behind the largest differences in score, on both series, so that a gap can be traced."""
    both = d[d["damped"] & d["series"].isin(["measured", chosen])]
    gap = both.pivot_table(index=["hedge", "start", "end"], columns="series", values="score")
    gap = (gap[chosen] - gap["measured"]).loc["Sell all at 8%, 75%"]
    (OUT / "blotter").mkdir(exist_ok=True)
    spot = report._spy_window()[0]
    for start, end in (gap.idxmin(), gap.idxmax()):
        for name in ("measured", chosen):
            res = sweep.run_funded(report.STRIKE, .08, spot=spot.loc[start:end], iv=runs[name].loc[start:end], quiet=True)
            trade_log(res["series"], res["blotter"], sweep.UNDERLYING).to_csv(
                OUT / "blotter" / f"sell_all_{start}_{name}.csv", index=False)
    return gap


def main():
    runs, fits = series_to_run()
    measured = runs["measured"]
    error = pd.DataFrame({k: vm.errors(measured, s) for k, s in runs.items() if k != "measured"}).T
    # Chosen on volatility alone, before any portfolio is looked at.
    chosen = error.loc[["ratio", "line"], "mean_abs_error"].idxmin()
    d, ref = windows(runs), levels(published())
    of = lambda s, damped=True: d[(d["series"] == s) & (d["damped"] == damped)]  # noqa: E731
    again = levels(of("measured"))
    if (again - ref).abs().max().max() > 1e-9:
        raise RuntimeError(f"the measured series does not reproduce the published results\n{again - ref}")
    cases = {s: (levels(of(s)), ref) for s in runs if s != "measured"}
    # Against the repaired benchmark: is a gap the mapping's fault, or that of the bad prints?
    clean = levels(of("measured, days replaced"))
    cases |= {f"{s} vs repaired": (levels(of(s)), clean) for s in ("ratio, days left out", "line, days left out")}
    bare = levels(of("measured", False))
    cases |= {f"{s}, no spike limit": (levels(of(s, False)), bare) for s in vm.METHODS}
    cases |= half_cases(of, fits)
    judged = {name: judge(*pair) for name, pair in cases.items()}
    verdicts = {name: v for name, (_, v) in judged.items()}
    table = pd.concat({name: t for name, (t, _) in judged.items()}, names=["case", "portfolio"])
    table.to_csv(OUT / "levels.csv")
    worst_blotters(d, runs, chosen)
    error.to_csv(OUT / "volatility_errors.csv")
    (OUT / "summary.json").write_text(json.dumps(
        {"main_mapping": chosen, "verdict": verdicts[chosen], "all": verdicts, "fits": fits,
         "windows": int(d["start"].nunique()), "first_day": str(measured.index[0].date()),
         "last_day": str(measured.index[-1].date())}, indent=1), encoding="utf-8")
    print(json.dumps(fits), error.round(3).to_string(), table.round(4).to_string(),
          pd.DataFrame(verdicts).T.to_string(), f"MAIN: {chosen} {verdicts[chosen]}", sep="\n\n")


if __name__ == "__main__":
    main()
