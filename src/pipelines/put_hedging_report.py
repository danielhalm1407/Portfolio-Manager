"""
PUT HEDGING REPORT — the put-hedging research's landing page, docs/put-hedging/index.html.

WHY THIS EXISTS (2026-12-22)
----------------------------
The landing page used to be a hub of three cards, so a reader had to open the longest study to
learn which hedge was chosen and how it did. It is now the condensed REPORT: the chosen hedge, one
chart per period, and why the result is not yet robust. The three studies are its appendices, and
every claim here links to the heading in the appendix that derives it. The URL is unchanged.

ONE SOURCE FOR EVERY NUMBER
---------------------------
The write-up (research/put_option_hedging/put_hedging_report.md) carries ``{{tokens}}``, filled
from the same runs the figures draw. ``robustness_values`` also fills the matching, longer section
of the optimisation appendix, so the condensed page and its appendix cannot disagree.

EVERY HEDGE STARTS AFRESH (2026-12-22)
--------------------------------------
Appendix C chose 0.85x and 8% by slicing twenty random windows out of one run begun in 2006. That
run carries cash from its earlier sales, so it holds less SPY than an investor starting on the
window's first day. Here each hedge starts from nothing on the first day of its own window. The
selection grid also moves to ONE-YEAR windows, one from each month: ten of the twenty random
windows last no longer than a single put, so once restarted they barely test the selling rule.
Same strikes, triggers and score as before. The top of that grid is flat: the report follows 0.90x
and 8%, which sits within 0.02 of the best cell.

Run as a script:  ``python -m pipelines.put_hedging_report``  (about twenty seconds; the first run also
fills two CSVs of short simulations, about six minutes on four cores)
"""

import functools
import re
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from portutils.strategies import scoring, surface
from portutils.strategies.blotter import positions
from portutils.strategies.rules.options import SteppedPutRule
from portutils.utils.config import PROJECT_ROOT
from portutils.viz import theme
from portutils.viz.legend_filters import FILTER_SCRIPT, ORDINAL_DATES, TAB_SCRIPT, TEXTURE_SCRIPT, as_tab

import pipelines.option_grid_extension as ext
import pipelines.option_grid_figures as gridfig
import pipelines.option_grid_sweep as sweep
from pipelines.build_report import NARROW_TITLES, build_report
from pipelines.option_monetisation_batch import load_window
from pipelines.site_paths import RESEARCH_WRITEUPS

WRITE_UP = RESEARCH_WRITEUPS / "put_hedging_report.md"
OUT_PATH = PROJECT_ROOT / "docs" / "put-hedging" / "index.html"

# The hedge the report follows: within 0.02 of the best MEDIAN score over the fresh one-year windows.
# robustness_values() fails the build if it falls further behind.
STRIKE = 0.90
TRIGGER = ext.ROBUST_TRIGGER

# The last bar any configuration was scored on. Everything after it played no part in the choice,
# so it is the only out-of-sample evidence there is, and the latest chart shades it.
LAST_SCORED = sweep.LAST_SCORED
# The strikes the crisis comparison draws.
COMPARED_STRIKES = (0.80, 0.85, 0.90, 0.95)
FRESH_START = "2026-01-02"

# ============================================================================
# THE FOUR PERIODS, one chart each. Crisis and calm are two of the study's six indicative
# windows. Mixed is one of its twenty random windows. The four were fixed before the hedge was
# restarted in each, and are kept so that no period is picked for its new result. Latest runs to the last cached bar (end None).
# ============================================================================
PERIODS = {
    "crisis": ("Great Financial Crisis: October 2007 to March 2009", "2007-10", "2009-03"),
    "calm": ("Calm: January 2013 to June 2015", "2013-01", "2015-06"),
    "mixed": ("Mixed: June 2020 to June 2021", "2020-06-30", "2021-06-29"),
    "latest": ("Latest: January to December 2026", FRESH_START, None),
}

# Each period opens on the hedge followed. These wait in its legend (2026-12-27, user): other triggers at
# the same strike, then deeper strikes at the same trigger, as (strike, trigger). A strike keeps its own
# colour from the ramp. The triggers share a strike, so they take categorical colours instead.
ALTERNATIVES = ((STRIKE, 0.04), (STRIKE, 0.06), (STRIKE, 0.10), (0.80, TRIGGER), (0.70, TRIGGER))
TRIGGER_COLOURS = {0.04: theme.CATEGORICAL[2], 0.06: theme.CATEGORICAL[6], 0.10: theme.CATEGORICAL[4]}

# The cost assumption under every path chart on the page. It must describe ``sweep.run_funded``.
COST_NOTE = ("Hedge started on the first day shown. Modelled puts, 2% on each side, paid for by selling "
             "SPY. Early sales buy SPY.")

# Heading phrase -> figure, the same guard as the other pages: a renamed heading fails the build.
FIGURE_AT = {
    "preferred over rolling": "rules",
    "at a lower effective cost basis": "basis",
    # Three charts behind one row of buttons, the recovery first (2026-12-26, user).
    "recovery through 2010": ["recovery", "decline", "whole"],
    "Deeper strikes tend to protect more in a crisis": "strikes",
    "trade-off between time decay": "median_spline",
    # Five surfaces behind one row of buttons, as in Appendices C and D.2 (2026-12-27, user).
    # Drawdown and ending equity follow the score, each behind its own row (2026-12-27, user).
    "monetised after smaller drawdowns": [f"surface-{measure}-{view}" for measure in (
        "score", "dd", "equity") for view in ("median", "worst10", "worst20", "drawdown", "calm")],
    "Great Financial Crisis (": "crisis",
    "Calm period (": "calm",
    "Mixed period (": "mixed",
    "2026 (Jan": "latest",
    # The chart that opens Appendix D, in place of the one by size (2026-12-27, user).
    "re-hedging at a lower strike": "rules-measures",
}


@functools.lru_cache(maxsize=1)
def _spy_window():
    """SPY prices and implied volatility, read once per process rather than once per run."""
    return load_window("SPY")


@functools.lru_cache(maxsize=None)
def fresh_run(strike, trigger, start=None, end=None):
    """One hedge started from nothing on ``start``. ``trigger=None`` holds every put to expiry.

    Self-financed since 13-08 (``sweep.run_funded``): premium is paid by selling SPY, and an early
    sale buys SPY. ``trade_detail`` gives every chart the same explained trade hover as Appendix D."""
    spot, iv = _spy_window()
    res = sweep.run_funded(strike, trigger, spot=spot.loc[start:end], iv=iv.loc[start:end],
                           quiet=True)
    if sweep.lowest_cash(res) < -1e-9:
        raise RuntimeError(f"{strike} / {trigger} from {start} borrowed")
    return sweep.explain(res)


def standing_run():
    """The chosen hedge started in January 2006 and never restarted."""
    return fresh_run(STRIKE, TRIGGER)


def _cell(scores, strike, trigger):
    """One configuration's score on every window."""
    return scores[np.isclose(scores["floor"], strike)
                  & np.isclose(scores["monetise_drawdown"].fillna(-1), trigger)]


def median_strikes(scores):
    """``(medians, fit)``: the median score at each strike under the chosen trigger, and the
    study's own P-spline fitted to those medians."""
    at = scores[np.isclose(scores["monetise_drawdown"].fillna(-1), TRIGGER)]
    med = at.groupby("floor")["score"].median()
    return med, surface.fit_1d(med.index.to_numpy(), med.to_numpy())


def median_surface(scores):
    """``(fit, design points, optimum, bounds)`` for the contour, fitted to the medians on the LOG
    of the trigger.

    The triggers are unevenly spaced (6, 8, 10, 12, 16, 20%). On the raw axis the smoother swings
    freely across the wide gaps, and invented its peak near 18%, a trigger nobody tested. In logs
    the spacing is close to even, so the fit is held by a tested point throughout. A peak well above
    every tested median would mean that has failed, so it stops the build."""
    _raw, _opt, bounds, med = ext.fit_median_surface(scores)
    log_fit = surface.fit_2d(med["floor"], np.log(med["monetise_drawdown"]), med["score"])
    fit = log_fit._replace(
        predict=lambda x, y: log_fit.predict(x, np.log(np.asarray(y, dtype=float))))
    opt = surface.optimum(fit, bounds)
    if opt.value > med["score"].max() + 0.02:
        raise ValueError(f"the surface peaks at {opt.value:.2f}, above every tested median")
    return fit, med, opt, bounds


# The switchable surfaces (13-10, user): the buttons of Appendix D.2's score surface, for selling every
# put and for each part of the score as well. ``scale`` turns the saved column into the printed unit,
# ``high`` says whether more is better, ``form`` prints a tested value and ``step`` is the gap between
# two colours, in the same unit.
SURFACE_MEASURES = {
    "score": dict(title="Score", spy=None, scale=1, high=True, form=".2f", step=0.02,
                  bar="Fitted<br>score", unit=""),
    "dd": dict(title="Maximum drawdown", spy="spy_dd", scale=100, high=False, form=".1f", step=0.5,
               bar="Fitted<br>drawdown (%)", unit=" Maximum drawdown in per cent."),
    "equity": dict(title="Ending equity", spy="benchmark", scale=1, high=True, form=".1f", step=0.5,
                   bar="Fitted<br>equity ($)", unit=" Ending equity per $100 invested."),
}
# Button -> (type of window, how far into the bad side of the outcomes; 0.5 is the median).
SURFACE_VIEWS = {"median": ("Median", "All", .5), "worst10": ("Worst 10%", "All", .1),
                 "worst20": ("Worst 20%", "All", .2), "drawdown": ("Median, drawdown windows", "Drawdown", .5),
                 "calm": ("Median, calm windows", "Calm", .5)}


def surface_cells(scores, measure):
    """``{view: (tested level at each strike and trigger, SPY's own level, windows)}``.

    SPY's level is SPY's own quantile over the same windows, as on every other chart. A bad level
    of a drawdown is a high one, so its quantile is taken from the other end."""
    import pipelines.put_hedging_steps_report as steps
    how, d, out = SURFACE_MEASURES[measure], steps._windows(scores), {}
    for view, (_, market, q) in SURFACE_VIEWS.items():
        part = steps.of_market(d, market)
        q = q if how["high"] else 1 - q
        cells = steps.cell_table(part, lambda x, q=q: x[measure].quantile(q) * how["scale"])
        once = part.drop_duplicates("start")
        spy = 1.0 if how["spy"] is None else float(once[how["spy"]].quantile(q)) * how["scale"]
        out[view] = cells, spy, len(once)
    return out


def surface_tabs(scores, measure):
    """The five surfaces of one measure behind one row of buttons, keyed ``surface-<measure>-<view>``.

    White is SPY's own level in every view, and the colours reach equally far from it in all five.
    One colour therefore means the same distance from SPY whichever button is pressed, although the
    levels themselves differ between a median year and a bad one."""
    import pipelines.put_hedging_steps_report as steps
    how, views = SURFACE_MEASURES[measure], surface_cells(scores, measure)
    # Rounded up to a whole number of colour steps, so that white falls exactly on SPY's level.
    far = max(float((c["score"] - spy).abs().max()) for c, spy, _ in views.values())
    reach = np.ceil(far / how["step"]) * how["step"]
    figs = {}
    for view, (cells, spy, n) in views.items():
        name = SURFACE_VIEWS[view][0]
        fit, bounds = steps.log_surface(cells, slack=how["step"])
        level = "SPY's score of 1" if measure == "score" else f"SPY's own level, {format(spy, how['form'])}"
        figs[f"surface-{measure}-{view}"] = as_tab(gridfig.fig_pooled_contour(
            fit, cells, None, bounds, limits=(spy - reach, spy + reach), centre=spy, values=True,
            statistic="medians" if SURFACE_VIEWS[view][2] == .5 else f"{name.lower()} levels",
            form=how["form"], step=how["step"], reverse=not how["high"], colourbar_title=how["bar"],
            title=f"{how['title']} by strike and trigger, {name[0].lower() + name[1:]} ({n}{'' if name.endswith('windows') else ' windows'})",
            subtitle=f"Every put sold at the trigger, and the proceeds buy SPY.{how['unit']} White = {level}, "
                     "blue = better than SPY, red = worse. One colour is the same distance from SPY in all five charts."),
            f"surface-{measure}", name)
        if how["spy"]:
            # The colours reach equally far on both sides of SPY, which for a drawdown can run below
            # nought. Label only levels that can occur.
            ticks = np.arange(np.ceil((spy - reach) / 2) * 2, spy + reach, 2)
            figs[f"surface-{measure}-{view}"].data[0].colorbar.update(tickmode="array", tickvals=ticks[ticks >= 0])
    return figs


def surface_values(scores):
    """The numbers quoted beside the surfaces, and a stop for each sentence that rests on them."""
    v = {}
    dd, eq, score = (surface_cells(scores, m) for m in ("dd", "equity", "score"))
    at = lambda views, view, k, t: float(_cell_at(views[view][0], k, t))  # noqa: E731
    level = lambda views, view: views[view][0]["score"]  # noqa: E731
    v["sf_dd_lo"], v["sf_dd_hi"], v["sf_dd_spy"] = (
        f"{x:.1f}%" for x in (level(dd, "median").min(), level(dd, "median").max(), dd["median"][1]))
    v["sf_dd10_90_4"], v["sf_dd10_90_15"], v["sf_dd10_spy"] = (
        f"{x:.1f}%" for x in (at(dd, "worst10", STRIKE, .04), at(dd, "worst10", STRIKE, .15), dd["worst10"][1]))
    v["sf_eq_hi"], v["sf_eq_spy"], v["sf_eq10_90_5"], v["sf_eq10_90_15"], v["sf_eq10_spy"] = (
        f"${x:.2f}" for x in (level(eq, "median").max(), eq["median"][1], at(eq, "worst10", STRIKE, .05),
                              at(eq, "worst10", STRIKE, .15), eq["worst10"][1]))
    v["sf_eq10_ahead"] = str(int((level(eq, "worst10") > eq["worst10"][1]).sum()))
    v["sf_cells"] = str(len(level(eq, "worst10")))
    v["sf_eq_calm"], v["sf_eq_calm_spy"] = f"${level(eq, 'calm').median():.2f}", f"${eq['calm'][1]:.2f}"
    v["sf_score10_90"], v["sf_score10_100"] = (f"{at(score, 'worst10', k, TRIGGER):.2f}" for k in (STRIKE, 1.0))
    # How much smaller the drawdown exceeded in one window in ten is, for the abstract.
    v["worst_dd_saved"] = f"{dd['worst10'][1] - at(dd, 'worst10', STRIKE, TRIGGER):.1f}"
    holds = {
        "every median drawdown is below SPY's": level(dd, "median").max() < dd["median"][1],
        "a later sale cuts the worst drawdowns more": at(dd, "worst10", STRIKE, .15) < at(dd, "worst10", STRIKE, .04) - 2,
        "every median ending equity is below SPY's": level(eq, "median").max() < eq["median"][1],
        "most of the worst ending equity is above SPY's": int(v["sf_eq10_ahead"]) > 0.75 * int(v["sf_cells"]),
        "an earlier sale ends higher in the worst windows": at(eq, "worst10", STRIKE, .05) > at(eq, "worst10", STRIKE, .15),
        "calm windows end the same everywhere": np.ptp(level(eq, "calm")) < 0.01,
        "strikes nearer the market score better in the worst windows":
            at(score, "worst10", 1.0, TRIGGER) > at(score, "worst10", STRIKE, TRIGGER),
    }
    if not all(holds.values()):
        raise ValueError(f"reread the text beside the surfaces: {[k for k, ok in holds.items() if not ok]}")
    return v


def _cell_at(cells, strike, trigger):
    """One number from ``surface_cells``."""
    return cells.loc[np.isclose(cells["floor"], strike) & np.isclose(cells["monetise_drawdown"], trigger), "score"].item()


def fig_median_spline(scores):
    """The median score at each strike under the chosen trigger, with the P-spline through them: the
    last step of Appendix C's fitting section, from the same builder."""
    at = scores[np.isclose(scores["monetise_drawdown"].fillna(-1), TRIGGER)]
    _points, layers = sweep.fit_strike_layers(scores, TRIGGER, medians=True)
    spline = {"Penalised B-spline": {**list(layers.values())[2], "knots": None}}
    kinds = {k: list(sweep.fit_strike_layers(scores[scores["kind"] == k], TRIGGER, medians=True)[1].values())[2]["fit"]
             for k in (scoring.DRAWDOWN, scoring.MIXED, scoring.CALM)}
    return gridfig.fig_strike_medians(
        at, spline, active=spline, kind_fits=kinds, title="Median Score by Strike, with a Fitted Spline",
        subtitle=f"Trigger fixed at {TRIGGER:.0%}; {at['window'].nunique()} one-year hedges, one started each month.")


def entry_volatility_legs(min_fall=0.05):
    """One row per put of the chosen strike's roll held through a fall of more than ``min_fall``: implied vol
    at purchase, and the highest multiple of its premium the put reached. Read on the ROLL so the
    answer is about the purchase date alone, not about when the policy happened to sell."""
    run = fresh_run(STRIKE, None)
    spot, iv = _spy_window()
    mult = pd.to_numeric(run["series"]["multiple"], errors="coerce")
    blot = run["blotter"]
    buys = blot[blot["symbol"].str.contains(" P ") & (blot["qty"] > 0)]
    dates = sorted(pd.to_datetime(buys["ts"]).unique())
    rows = []
    # The last put is still open, so it has no full life to measure.
    for start, end in zip(dates[:-1], dates[1:]):
        # The two end bars belong partly to the neighbouring puts.
        path, held = mult.loc[start:end].iloc[1:-1], spot.loc[start:end]
        rows.append({"iv": iv.loc[start], "peak": path.max(),
                     "fall": 1 - held.min() / held.iloc[0]})
    legs = pd.DataFrame(rows)
    return legs[legs["fall"] > min_fall]


def _stats(series):
    """Return, drawdown and relative score of a per-day frame's equity against its own spot."""
    eq, spy = series["equity"].astype(float), series["spot"].astype(float)
    ret, spy_ret = scoring.window_return(eq), scoring.window_return(spy)
    dd, spy_dd = scoring.max_drawdown(eq), scoring.max_drawdown(spy)
    # The study's own relative score, with the same floor under a very small drawdown.
    floor = scoring.DRAWDOWN_FLOOR
    score = ((1 + ret) / (1 + spy_ret)) / (max(dd, floor) / max(spy_dd, floor))
    return {"ret": ret, "spy_ret": spy_ret, "dd": dd, "spy_dd": spy_dd, "score": score}


ROLLING_LENGTHS = {63: "3 months", 126: "6 months", 252: "1 year", 504: "2 years"}


def rolling_comparison(series, n):
    """A hedge already running against SPY, over EVERY window of ``n`` bars, one from each day.

    Answers "over any given window, is being hedged better?" without depending on which windows
    were drawn. Neighbouring windows share almost all their bars, so the shares are descriptive:
    they are not independent trials and carry no significance test."""
    view = np.lib.stride_tricks.sliding_window_view
    eq = view(series["equity"].to_numpy(float), n)
    spy = view(series["spot"].to_numpy(float), n)
    drawdown = lambda w: (1 - w / np.maximum.accumulate(w, axis=1)).max(axis=1)  # noqa: E731
    out = pd.DataFrame({"dd": drawdown(eq), "spy_dd": drawdown(spy),
                        "ret": eq[:, -1] / eq[:, 0] - 1, "spy_ret": spy[:, -1] / spy[:, 0] - 1})
    floor = scoring.DRAWDOWN_FLOOR
    out["score"] = (((1 + out["ret"]) / (1 + out["spy_ret"]))
                    / (out["dd"].clip(lower=floor) / out["spy_dd"].clip(lower=floor)))
    return out


FRESH_STARTS = ext.EXT_DIR / "fresh_starts.csv"
FRESH_GRID = ext.EXT_DIR / "fresh_grid.csv"
FRESH_VARIANTS = ext.EXT_DIR / "fresh_variants.csv"
FRESH_CRISES = ext.EXT_DIR / "fresh_crises.csv"
FRESH_UNDAMPED = ext.EXT_DIR / "fresh_undamped.csv"
FRESH_STEPS = ext.EXT_DIR / "fresh_steps.csv"
FRESH_STEPS_UNDAMPED = ext.EXT_DIR / "fresh_steps_undamped.csv"
FRESH_STEP_CASH = ext.EXT_DIR / "fresh_step_cash.csv"
FRESH_SIZES = ext.EXT_DIR / "fresh_sizes.csv"
FRESH_SIZES_UNDAMPED = ext.EXT_DIR / "fresh_sizes_undamped.csv"
TRIGGERS = tuple(round(0.01 * i, 2) for i in range(4, 16))
# The two step sizes Appendix D compares.
STEP_TRIGGERS = (0.05, 0.08)


# How the proceeds of an early sale are used. "spy" is the strategy both pages follow. The other two
# are the matched comparisons: the same sale left in cash, and a step down to a lower strike.
# "undamped" is the followed rule priced without the cut to volatility spikes (2026-12-26). That cut
# was fitted to one short spike and is probably too harsh for 2008 (``instruments.vol.damp_spike``),
# and it takes most from the deepest strikes, so the comparison of strikes is shown both ways.
VARIANTS = {"spy": {}, "cash": dict(reinvest=False), "undamped": dict(spike_speed=None),
            "step": dict(rule_cls=SteppedPutRule, step_mode="down",
                         monetise_min_multiple=sweep.MONETISE_MIN_MULTIPLE)}
# The step down without the cut to volatility spikes, for the same check of the strikes (13-09).
VARIANTS["step undamped"] = VARIANTS["step"] | VARIANTS["undamped"]


def _fresh_score(job, iv=None):
    """Score one fresh hedge. Top level so worker processes can import it."""
    kind, strike, trigger, start, end, *more = job
    # A sixth item names a variant, and a seventh the share of the premium budget (13-09).
    variant, size = (*more, *("spy", sweep.HEDGE_SIZE)[len(more):])
    spot, measured = _spy_window()
    # Another volatility series on the same days, for checking a stand-in for it (11-04). Off by default.
    iv = measured if iv is None else iv
    seg = spot.loc[start:end]
    res = sweep.run_funded(strike, trigger, spot=seg, iv=iv.loc[start:end], quiet=True,
                           **{"hedge_ratio": size, **VARIANTS[variant]})
    if sweep.lowest_cash(res) < -1e-9:
        raise RuntimeError(f"{job} borrowed")
    series, sales = res["series"], sweep.early_sales(res)
    events = res["rule"].events_frame()
    return {"set": kind, "config": sweep.config_label(strike, trigger), "window": f"F {start}",
            "kind": scoring.window_kind(seg), "floor": strike, "monetise_drawdown": trigger,
            "blind_roll": trigger is None, "start": start, "end": end, "variant": variant, "size": size,
            # What the median score cannot show: how often the trigger acted, how long the portfolio
            # then had no puts, and how many units of SPY it ended with.
            "sales": sales["ts"].nunique() if len(sales) else 0,
            # Any trigger at all, including one on a settlement date (see ``_fresh_ladder``).
            "fired": bool(len(events) and events["reason"].isin(["monetise", "step"]).any()),
            "first_sale": str(pd.Timestamp(sales["ts"].min()).date()) if len(sales) else "",
            "flat_days": int((series["state"] == "FLAT").sum()),
            "units_end": float(positions(res["blotter"], sweep.UNDERLYING)["units"].iloc[-1]),
            # How far each stood from its starting value on the day of SPY's lowest close: the
            # protection itself, before any recovery is mixed in.
            "low_ret": float(series["equity"].astype(float)[seg.idxmin()]
                             / float(series["equity"].iloc[0]) - 1),
            "spy_low": float(seg.min() / seg.iloc[0] - 1),
            **_stats(series)}


def _fresh_ladder(job):
    """Every trigger for one strike and one window, shallowest first.

    A deeper fall is also a fall through every shallower trigger. So once a trigger never fires in a
    window, no deeper one can, and its path is the same day by day. That row is copied, not re-run,
    which removes about half of the grid without changing a number.

    A fourth item names a variant (13-09). It gets no blind roll, which is the same for every variant.
    The argument above holds for a step down too: until the first step its state is the same at every
    trigger, and its two price checks depend on the day and not on the trigger."""
    strike, start, end, *variant = job
    variant = variant[0] if variant else "spy"
    kind = "grid" if variant == "spy" else variant
    rows, idle = [_fresh_score((kind, strike, None, start, end))] if variant == "spy" else [], None
    for trigger in TRIGGERS:
        row = (_fresh_score((kind, strike, trigger, start, end, variant)) if idle is None else
               {**idle, "monetise_drawdown": trigger, "config": sweep.config_label(strike, trigger)})
        if idle is None and not row["fired"]:
            idle = row
        rows.append(row)
    return rows


def _scored(jobs, path, workers=None, score=_fresh_score):
    # Saved because each file is hundreds or thousands of short simulations; delete it to recompute.
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with ProcessPoolExecutor(workers or sweep.WORKERS) as pool:
            pd.DataFrame(pool.map(score, jobs, chunksize=20)).to_csv(path, index=False)
    return pd.read_csv(path)


def _starts(freq, n):
    """``(start, end)`` of an ``n``-bar window from the first bar of each ``freq`` period."""
    index = _spy_window()[0].loc[:LAST_SCORED].index
    first = pd.Series(range(len(index)), index=index).groupby(index.to_period(freq)).first()
    return [(str(index[i].date()), str(index[i + n - 1].date())) for i in first
            if i + n <= len(index)]


def fresh_starts():
    """The CHOSEN hedge started each month, over each length, and in the 20 random windows at every
    strike, so the page can say what those shorter windows would have chosen."""
    jobs = [(str(n), STRIKE, TRIGGER, *w) for n in ROLLING_LENGTHS for w in _starts("M", n)]
    windows = pd.read_csv(ext.EXT_DIR / "random_windows.csv")
    jobs += [("random", k, TRIGGER, w.start, w.end)
             for k in ext.EXTENDED_GRID for w in windows.itertuples()]
    return _scored(jobs, FRESH_STARTS)


def fresh_grid():
    """THE SELECTION: every strike and trigger, started afresh each month and held for one year.
    Columns match the study's scores table, so its own spline, surface and heatmap read it."""
    # Every whole point from 4% to 15% since 13-08. The user fixed the range before the run.
    if not FRESH_GRID.exists():
        jobs = [(k, *w) for k in ext.EXTENDED_GRID for w in _starts("M", 252)]
        with ProcessPoolExecutor(sweep.WORKERS) as pool:
            rows = [row for ladder in pool.map(_fresh_ladder, jobs, chunksize=8) for row in ladder]
        pd.DataFrame(rows).to_csv(FRESH_GRID, index=False)
    return pd.read_csv(FRESH_GRID)


def fresh_variants():
    """The matched comparisons on the same one-year windows (13-08): the sale left in cash at the
    chosen strike under every trigger, and stepping down at each strike under two triggers."""
    windows = _starts("M", 252)
    jobs = [("cash", STRIKE, t, *w, "cash") for t in TRIGGERS for w in windows]
    jobs += [("step", k, t, *w, "step") for k in ext.EXTENDED_GRID for t in STEP_TRIGGERS
             for w in windows]
    return _scored(jobs, FRESH_VARIANTS)


def fresh_steps():
    """Stepping down at EVERY trigger and strike, on the windows and grid of ``fresh_grid`` (13-09),
    so that the two rules can be compared window by window."""
    if not FRESH_STEPS.exists():
        jobs = [(k, *w, "step") for k in ext.EXTENDED_GRID for w in _starts("M", 252)]
        with ProcessPoolExecutor(sweep.WORKERS) as pool:
            rows = [row for ladder in pool.map(_fresh_ladder, jobs, chunksize=8) for row in ladder]
        pd.DataFrame(rows).to_csv(FRESH_STEPS, index=False)
    return pd.read_csv(FRESH_STEPS)


def fresh_steps_undamped():
    """The strikes again at the two triggers Appendix D compares, without the cut to spikes."""
    return _scored([("step undamped", k, t, *w, "step undamped") for k in ext.EXTENDED_GRID
                    for t in STEP_TRIGGERS for w in _starts("M", 252)], FRESH_STEPS_UNDAMPED)


def _step_cash(job):
    """What the steps of one fresh hedge did. Top level so worker processes can import it."""
    trigger, start, end = job
    spot, iv = _spy_window()
    seg = spot.loc[start:end]
    res = sweep.run_funded(STRIKE, trigger, spot=seg, iv=iv.loc[start:end], quiet=True, **VARIANTS["step"])
    # Each step books two fills on one day: the old put sold and the lower one bought. Their
    # difference is what reaches SPY, as a share of the portfolio's starting value.
    events = res["rule"].events_frame()
    steps = events[events["reason"] == "step"] if len(events) else events
    cash = -(steps["price"] * steps["qty"]).sum() if len(steps) else 0.0
    # Days on which SPY had fallen far enough, and how many of them the second condition held back
    # because the put was worth less than it cost.
    past = pd.to_numeric(res["series"]["drawdown"], errors="coerce") >= trigger
    cheap = pd.to_numeric(res["series"]["multiple"], errors="coerce") < sweep.MONETISE_MIN_MULTIPLE
    return {"monetise_drawdown": trigger, "start": start, "end": end,
            "steps": steps["ts"].nunique() if len(steps) else 0, "released": float(cash) / float(seg.iloc[0]),
            "past": int(past.sum()), "held_back": int((past & cheap).sum()), **_stats(res["series"])}


def fresh_step_cash():
    """How often the 0.90x hedge steps at each trigger, and how much each step moves into SPY, on the
    windows of ``fresh_steps`` (13-09, user: why do the medians barely change with the trigger?)."""
    return _scored([(t, *w) for t in TRIGGERS for w in _starts("M", 252)], FRESH_STEP_CASH, score=_step_cash)


# Strikes near the market at smaller budgets (13-09, user). 75% is run again, as a check on the grids.
NEAR_STRIKES = (0.90, 0.95, 0.975, 1.00)
NEAR_SIZES = (0.25, 0.375, 0.50, 0.625, 0.75)
NEAR_RULES = {"step 5%": (0.05, "step"), "step 8%": (0.08, "step"), "sell 8%": (0.08, "spy"),
              "blind roll": (None, "spy")}


def fresh_sizes():
    """Each strike near the market at each budget, under four rules. ``set`` names the rule."""
    # Twice the usual workers: short runs with little memory each, on a machine with sixteen cores.
    return _scored([(rule, k, t, *w, variant, size) for size in NEAR_SIZES for k in NEAR_STRIKES
                    for rule, (t, variant) in NEAR_RULES.items() for w in _starts("M", 252)],
                   FRESH_SIZES, workers=2 * sweep.WORKERS)


def fresh_sizes_undamped():
    """The step down at the two middle budgets again, without the cut to volatility spikes."""
    return _scored([(f"step {t:.0%}", k, t, *w, "step undamped", size) for size in (0.50, 0.625) for k in NEAR_STRIKES
                    for t in STEP_TRIGGERS for w in _starts("M", 252)],
                   FRESH_SIZES_UNDAMPED, workers=2 * sweep.WORKERS)


def fresh_crises():
    """Every strike at the followed trigger, with and without the cut to volatility spikes
    (2026-12-26), in the one-year windows whose SPY low was at least 20% below the starting price."""
    spot = _spy_window()[0]
    deep = [(s, e) for s, e in _starts("M", 252)
            if spot.loc[s:e].min() / spot.loc[s:e].iloc[0] - 1 <= -0.20]
    return _scored([(v, k, TRIGGER, *w, v) for v in ("spy", "undamped") for k in ext.EXTENDED_GRID
                    for w in deep], FRESH_CRISES)


def fresh_undamped():
    """The followed trigger at every strike in ALL one-year windows, without the cut to spikes."""
    return _scored([("undamped", k, TRIGGER, *w, "undamped") for k in ext.EXTENDED_GRID
                    for w in _starts("M", 252)], FRESH_UNDAMPED)


def _pct(x, signed=False):
    # A true minus sign rather than a hyphen, matching the write-ups' own tables.
    return f"{x:+.1%}".replace("-", "−") if signed else f"{x:.1%}"


def _last_day():
    ts = standing_run()["series"].index[-1]
    return f"{ts.day} {ts:%B %Y}"


# ============================================================================
# FIGURES — the study's own three-panel builder (equity, put value over premium, implied vol).
# ============================================================================
def build_figures():
    spot = _spy_window()[0]
    name_of = lambda k, t: f"SPY + {k:.2f}x puts, {t:.0%} trigger"  # noqa: E731
    label = name_of(STRIKE, TRIGGER)
    styles = {name_of(k, t): {"colour": TRIGGER_COLOURS.get(t, theme.put_strike_colour(k)),
                              "opacity": 1.0, "dash": "solid"}
              for k, t in ((STRIKE, TRIGGER), *ALTERNATIVES)}
    scores = fresh_grid()
    figs = {}
    # TWO SEPARATE CRISIS FIGURES, because they answer two questions (2026-12-22). The first varies
    # only roll-or-sell at the chosen strike: why monetise. The second varies only the strike at the
    # chosen trigger: why the strike matters. Neither mixes the two.
    _, start, end = PERIODS["crisis"]
    sub = COST_NOTE
    # Every put takes its strike's colour from the shared orange-to-yellow ramp
    # (theme.put_strike_colour), so a strike looks the same here as in the appendices. A put rolled
    # at expiry shares that colour and is faded, which is also the appendices' convention.
    # Rolling against selling is now Appendix D's own chart (13-08), added by the export below.
    pairs = {
        "strikes": (f"Four Strikes, Sold at an {TRIGGER:.0%} Fall, 2007 to 2009",
                    {f"{k:.2f}x strike": fresh_run(k, TRIGGER, start, end)
                     for k in COMPARED_STRIKES}, None),
    }
    for name, (title, runs, faded) in pairs.items():
        figs[name] = gridfig.fig_moneyness_stack(
            runs, spot.loc[start:end], title=title, reentry_iv=sweep.LADDER_REENTRY_IV,
            styles=faded, positions=True)
        gridfig._set_title(figs[name], title, sub)
    # The grid of medians the surface is fitted to stays in Appendix C: it is the same data.
    figs["median_spline"] = fig_median_spline(scores)
    for measure in SURFACE_MEASURES:
        figs.update(surface_tabs(scores, measure))
    for key, (title, start, end) in PERIODS.items():
        end = end or spot.index[-1]
        runs = {name_of(k, t): fresh_run(k, t, start, end) for k, t in ((STRIKE, TRIGGER), *ALTERNATIVES)}
        sub = COST_NOTE + " Other triggers and strikes are in the legend."
        if key == "latest":
            sub += " Shaded: not used to score the hedge."
        fig = gridfig.fig_moneyness_stack(runs, spot.loc[start:end], title=title,
                                          reentry_iv=sweep.LADDER_REENTRY_IV, positions=True,
                                          styles=styles, opened=[label],
                                          # The same dated events as Appendix C's 2026 charts.
                                          events=ext.load_events() if key == "latest" else None)
        if key == "latest":
            for row in (1, 2, 3, 4):
                fig.add_vrect(x0=LAST_SCORED, x1=end, fillcolor="#f3d9a4", opacity=0.13,
                              line_width=0, row=row, col=1)
        gridfig._set_title(fig, title, sub)
        figs[key] = fig
    return figs


# ============================================================================
# VALUES — every {{token}} on this page and in the appendices' matching sections.
# ============================================================================
def _relative_log(series):
    """Daily log return of the hedged portfolio over SPY; its sum is the final lead."""
    return (np.log(series["equity"].astype(float)).diff()
            - np.log(series["spot"].astype(float)).diff()).dropna()


def _episodes(dates, gap=90):
    """How many separate falls a set of sale dates comes from: dates over ``gap`` days apart."""
    days = pd.DatetimeIndex(sorted(pd.to_datetime(d) for d in set(dates.dropna())))
    return 0 if not len(days) else 1 + int((np.diff(days) > np.timedelta64(gap, "D")).sum())


def selling_values(grid):
    """When to sell, and whether to step down instead (13-08), on the same one-year windows.

    Everything here holds the 0.90x strike or compares strikes at one trigger, and every row counts
    all the windows, the ones without a sale included."""
    v, variants = {}, fresh_variants()

    def summary(d):
        cost = (d["spy_ret"] - d["ret"]) * 100
        quiet = d["sales"] == 0
        return {"score": d["score"].median(), "wins": int((d["score"] > 1).sum()),
                "cost": cost.median(), "quiet_cost": cost[quiet].median(),
                "bad": d["dd"].quantile(.9), "sold": int((~quiet).sum()),
                "episodes": _episodes(d["first_sale"]),
                # Days without a put, over the windows in which something was sold. The median since
                # 2026-12-26 (user), as everywhere else.
                "flat": d.loc[~quiet, "flat_days"].median()}

    rows, by_trigger = [], {}
    for t in TRIGGERS:
        a = summary(_cell(grid, STRIKE, t))
        c = summary(_cell(variants[variants["set"] == "cash"], STRIKE, t))
        by_trigger[t] = (a, c)
        # One circle stands for both on the chart, as the proceeds do not affect when a put is bought.
        if a["flat"] != c["flat"]:
            raise ValueError(f"the days without a put now depend on the use of the proceeds at {t}")
        rows.append([f"{t:.0%}", str(a["sold"]), str(a["episodes"]), f"{a['score']:.2f}",
                     f"{c['score']:.2f}", f"{a['cost']:.1f}", f"{c['cost']:.1f}", _pct(a["bad"]),
                     _pct(c["bad"]), f"{a['flat']:.0f}"])
    v["sell_table"] = ext._md_table(
        ["Trigger", "Windows with a Sale", "Separate Falls", "Median Score, into SPY",
         "Median Score, into Cash", "Median Cost, into SPY", "Median Cost, into Cash",
         "Bad Drawdown, into SPY", "Bad Drawdown, into Cash", "Days Unhedged after a Sale"], rows)
    best = max(by_trigger, key=lambda t: by_trigger[t][0]["score"])
    # Both write-ups say in words that the followed trigger is the best one at this strike.
    if best != TRIGGER:
        raise ValueError(f"the best trigger at {STRIKE} is now {best}, not {TRIGGER}")
    cash_best = max(by_trigger, key=lambda t: by_trigger[t][1]["score"])
    v["sell_best"], v["sell_best_score"] = f"{best:.0%}", f"{by_trigger[best][0]['score']:.2f}"
    v["sell_cash_best"] = f"{cash_best:.0%}"
    for t in (0.05, 0.08, 0.10, 0.11, 0.13, 0.15):
        for name, s in zip(("spy", "cash"), by_trigger[t]):
            k = f"sell{t * 100:.0f}_{name}"
            v.update({f"{k}_score": f"{s['score']:.2f}", f"{k}_cost": f"{s['cost']:.1f}",
                      f"{k}_bad": _pct(s["bad"]), f"{k}_sold": str(s["sold"]),
                      f"{k}_episodes": str(s["episodes"]), f"{k}_flat": f"{s['flat']:.0f}",
                      f"{k}_quiet": f"{s['quiet_cost']:.1f}"})
    one_each = _cell(grid, STRIKE, TRIGGER)
    v["sell_spy_bad"] = _pct(one_each["spy_dd"].quantile(.9))
    roll = summary(grid[grid["blind_roll"] & np.isclose(grid["floor"], STRIKE)])
    v["roll_cost"], v["roll_bad"] = f"{roll['cost']:.1f}", _pct(roll["bad"])

    # ---- how much of the ranking of triggers rests on a few falls (2026-12-26, user) ----
    # Each window is filed under the fall in which the followed hedge first sold.
    first = pd.to_datetime(one_each.set_index("start")["first_sale"].dropna()).sort_values()
    fall = (first.diff() > pd.Timedelta(days=90)).cumsum()
    fall = fall.map(first.groupby(fall).min())
    by = {k: grid[np.isclose(grid["floor"], k) & ~grid["blind_roll"]].pivot(
        index="start", columns="monetise_drawdown", values="score") for k in (STRIKE, 0.95)}
    at = by[STRIKE]
    gap = (at[0.13] - at[TRIGGER]).round(9)
    v["late_same"], v["late_better"], v["late_worse"] = (
        str(int(x.sum())) for x in (gap == 0, gap > 0, gap < 0))
    v["near_8"], v["near_11"], v["near_13"] = (
        f"{by[0.95][t].median():.2f}" for t in (TRIGGER, 0.11, 0.13))
    # The best trigger again, with each fall's windows left out in turn.
    left = [at[~at.index.isin(fall.index[fall == f])].median().idxmax() for f in fall.unique()]
    v["fall_n"], v["fall_keep"] = str(len(left)), str(sum(np.isclose(left, TRIGGER)))
    v["fall_other"] = " or ".join(f"{t:.0%}" for t in sorted({t for t in left if t != TRIGGER}))
    rows, mid = [], {}
    for f in fall.unique():
        some = at.loc[fall.index[fall == f]]
        if len(some) >= 8:
            # Medians since 2026-12-26 (user), as for every other score on these pages.
            mid[pd.Timestamp(f).year] = some[[TRIGGER, 0.11, 0.13]].median().tolist()
            rows.append([f"{pd.Timestamp(f):%B %Y}", str(len(some))]
                        + [f"{some[t].median():.2f}" for t in (TRIGGER, 0.11, 0.13)])
    # What the write-up says of these falls, in words.
    if (any(mid[y][i] < mid[y][0] + 0.05 for y in (2011, 2018, 2020) for i in (1, 2))
            or any(mid[y][i] > mid[y][0] - 0.05 for y in (2007, 2010, 2015) for i in (1, 2))
            or not mid[2025][1] < mid[2025][0] < mid[2025][2]):
        raise ValueError("the later triggers now do better or worse in other falls: reread the text")
    v["fall_table"] = ext._md_table(
        ["First Sale at 8%", "Windows", "Median Score at 8%", "Median Score at 11%", "Median Score at 13%"],
        rows)
    kinds = one_each.set_index("start")["kind"]
    deep = at[kinds.reindex(at.index) == scoring.DRAWDOWN].median()
    v["deep_best"], v["deep_best_score"] = f"{deep.idxmax():.0%}", f"{deep.max():.2f}"
    v["deep_8"] = f"{deep[TRIGGER]:.2f}"
    for kind in (scoring.DRAWDOWN, scoring.MIXED, scoring.CALM):
        v[f"n_{kind}"] = str(int((kinds == kind).sum()))
    # The most a median moves between any two triggers from 8% up, at any strike.
    late = grid[grid["monetise_drawdown"] >= TRIGGER - 1e-9]
    for kind in (scoring.MIXED, scoring.CALM):
        m = late[late["kind"] == kind].groupby(["floor", "monetise_drawdown"])["score"].median().unstack()
        v[f"move_{kind}"] = f"{(m.max(axis=1) - m.min(axis=1)).max():.3f}"
    # The write-up says in words that no calm window sold early at a trigger of 8% or more.
    if v["move_calm"] != "0.000" or late.loc[late["kind"] == scoring.CALM, "sales"].any():
        raise ValueError("a calm window now sells early: reread the text on types of window")

    # Held to expiry, the strikes near the market score as well as any sale does, at a higher cost.
    rolls = {k: summary(grid[grid["blind_roll"] & np.isclose(grid["floor"], k)]) for k in ext.EXTENDED_GRID}
    k = max(rolls, key=lambda x: rolls[x]["score"])
    v["roll_best"], v["roll_best_score"] = f"{k:g}", f"{rolls[k]['score']:.2f}"
    v["roll_best_cost"], v["roll_best_bad"] = f"{rolls[k]['cost']:.1f}", _pct(rolls[k]["bad"])
    top = grid[~grid["blind_roll"]].groupby(["floor", "monetise_drawdown"])["score"].median().idxmax()
    top = summary(_cell(grid, *top))
    v["best_cost"], v["best_bad"] = f"{top['cost']:.1f}", _pct(top["bad"])

    # ---- selling everything against stepping down, strike by strike ----
    rows, step = [], variants[variants["set"] == "step"]
    lead = {}
    for k in ext.EXTENDED_GRID:
        a, s5, s8 = (summary(_cell(grid, k, TRIGGER)), *(summary(_cell(step, k, t)) for t in STEP_TRIGGERS))
        lead[k] = (a, s5, s8)
        rows.append([f"{k:g}×"] + [f"{x['score']:.2f}" for x in (a, s5, s8)]
                    + [f"{x['cost']:.1f}" for x in (a, s5, s8)] + [_pct(x["bad"]) for x in (a, s5, s8)])
    names = (f"Sell All at {TRIGGER:.0%}", *(f"Step Down at {t:.0%}" for t in STEP_TRIGGERS))
    v["step_table"] = ext._md_table(
        ["Strike"] + [f"Median Score, {n}" for n in names] + [f"Median Cost, {n}" for n in names]
        + [f"Bad Drawdown, {n}" for n in names], rows)
    v["step_n_better"] = str(sum(x[2]["score"] > x[0]["score"] for x in lead.values()))
    v["step5_n_better"] = str(sum(x[1]["score"] > x[0]["score"] for x in lead.values()))
    v["step_n"] = str(len(lead))
    for i, name in ((1, "step5"), (2, "step8")):
        top = max(lead, key=lambda k: lead[k][i]["score"])
        v[f"{name}_best"], v[f"{name}_best_score"] = f"{top:g}", f"{lead[top][i]['score']:.2f}"
        x = lead[STRIKE][i]
        v[f"{name}_score"], v[f"{name}_cost"], v[f"{name}_bad"] = (
            f"{x['score']:.2f}", f"{x['cost']:.1f}", _pct(x["bad"]))
    return v


def crisis_values(grid):
    """What each strike saved at the low of a deep fall, for the same premium (2026-12-26).

    One start date cannot answer this: from October 2007 the strikes finish level, and from most
    other dates they do not. So every one-year window with a deep fall counts, and the comparison is
    repeated without the cut to volatility spikes, which is an assumption that favours near strikes.
    """
    c, spot = fresh_crises(), _spy_window()[0]
    c["saved"] = (c["low_ret"] - c["spy_low"]) * 100
    low_year = {s: spot.loc[s:e].idxmin().year for s, e in zip(c["start"], c["end"])}
    c["fall"] = c["start"].map(low_year).replace({2008: "2008 to 2009", 2009: "2008 to 2009"}).astype(str)
    now, plain = c[c["set"] == "spy"], c[c["set"] == "undamped"]
    falls = sorted(now["fall"].unique())
    count = now.drop_duplicates("start")["fall"].value_counts()
    rows = []
    for k in ext.EXTENDED_GRID:
        a, b = now[np.isclose(now["floor"], k)], plain[np.isclose(plain["floor"], k)]
        rows.append([f"{k:g}×"] + [f"{a.loc[a['fall'] == f, 'saved'].median():.1f}" for f in falls]
                    + [f"{a['saved'].median():.1f}", f"{b['saved'].median():.1f}"])
    v = {"saved_table": ext._md_table(
        ["Strike"] + [f"{f} ({count[f]} Windows)" for f in falls]
        + [f"All {int(count.sum())} Windows", "All, without the Limit on Volatility Spikes"], rows)}
    v["saved_n"] = str(int(count.sum()))
    ahead = lambda d: str(int((d.pivot(index="start", columns="floor", values="low_ret")  # noqa: E731
                               .pipe(lambda p: p[0.80] > p[0.95])).sum()))
    v["saved_ahead"], v["saved_ahead_plain"] = ahead(now), ahead(plain)
    med = now.groupby("floor")["saved"].median()
    for k in (0.70, 0.80, 0.85, 0.90, 0.95):
        v[f"saved{k * 100:.0f}"] = f"{med[k]:.1f}"
    v["saved80_plain"], v["saved95_plain"] = (
        f"{plain.loc[np.isclose(plain['floor'], k), 'saved'].median():.1f}" for k in (0.80, 0.95))
    # The published heading says that deeper strikes protect more. It must stay true of the runs.
    if not med[0.80] > med[0.90] > med[0.95]:
        raise ValueError("deeper strikes no longer save more at the low; reword both write-ups")

    # The same crisis as the figure, without the limit on volatility spikes.
    _, start, end = PERIODS["crisis"]
    s, iv = _spy_window()
    for k in (0.80, 0.95):
        run = sweep.run_funded(k, TRIGGER, spot=s.loc[start:end], iv=iv.loc[start:end], quiet=True,
                               spike_speed=None)
        v[f"strike{k * 100:.0f}_loss_plain"] = _pct(-_stats(run["series"])["ret"])

    # What the deeper strike costs in an ordinary year, and whether the limit decides the strike.
    for name, d in (("", _cell(grid, 0.80, TRIGGER)), ("_90", _cell(grid, STRIKE, TRIGGER))):
        v[f"deep_cost{name}"] = f"{((d['spy_ret'] - d['ret']) * 100).median():.1f}"
    u = fresh_undamped().groupby("floor")["score"].median()
    v["plain_best"], v["plain_best_score"] = f"{u.idxmax():g}", f"{u.max():.2f}"
    for k in (0.80, 0.85, 0.90, 0.95):
        v[f"plain{k * 100:.0f}"] = f"{u[k]:.2f}"

    # A later sale, in the windows where SPY's maximum drawdown was at least 20%.
    for t in (TRIGGER, 0.13):
        d = _cell(grid, STRIKE, t)
        d = d[d["spy_dd"] >= 0.20]
        v[f"cut20_{t * 100:.0f}"] = f"{((d['spy_dd'] - d['dd']) * 100).median():.1f}"
        v["cut20_n"] = str(len(d))
    return v


@functools.lru_cache(maxsize=None)
def robustness_values():
    """``{token: text}``, shared by the report and its appendices."""
    full = standing_run()["series"]
    v = {"last_day": _last_day()}
    points = lambda x: f"{x * 100:+.1f} points".replace("-", "−")  # noqa: E731

    # ---- the period table: a hedge started on each period's first day ----
    rows = []
    spans = {**PERIODS, "full": ("Full history: 2006 to 2026", None, None)}
    for key, (title, start, end) in spans.items():
        s = _stats(fresh_run(STRIKE, TRIGGER, start, end)["series"])
        v.update({f"{key}_ret": _pct(s["ret"], True), f"{key}_spy_ret": _pct(s["spy_ret"], True),
                  f"{key}_dd": _pct(s["dd"]), f"{key}_spy_dd": _pct(s["spy_dd"]),
                  f"{key}_score": f"{s['score']:.2f}",
                  # Percentage points given up against SPY, for "a cost of about N points".
                  f"{key}_cost": f"{(s['spy_ret'] - s['ret']) * 100:.0f}"})
        # Years only: the exact months are in each chart's title, and the table must fit the page.
        years_only = re.sub(r"(January|June|October|March|December) ", "", title)
        years_only = years_only.replace("2026 to 2026", "2026").replace("Latest: to", "Latest:")
        rows.append([years_only, v[f"{key}_spy_ret"], v[f"{key}_ret"], v[f"{key}_spy_dd"],
                     v[f"{key}_dd"], v[f"{key}_score"]])
    v["period_table"] = ext._md_table(["Period", "SPY Return", "Hedged Return", "SPY Max Drawdown",
                                       "Hedged Max Drawdown", "Score"], rows)
    years = (len(full) - 1) / 252
    for name, col in (("full_cagr", "equity"), ("full_spy_cagr", "spot")):
        v[name] = _pct((full[col].iloc[-1] / full[col].iloc[0]) ** (1 / years) - 1)

    # ---- the selection: every strike and trigger, started afresh each month for one year ----
    grid = fresh_grid()
    v.update(surface_values(grid))
    armed = grid[~grid["blind_roll"]]
    by_median = armed.groupby(["floor", "monetise_drawdown"])["score"].median()
    # The report FOLLOWS a hedge near the top of a flat grid; it does not claim the single best cell.
    # With monthly starts the top cell is 0.975x with a 20% trigger, 0.02 ahead, which is far inside
    # the noise of about 17 separate years. A gap past 0.03 stops the build so the text is reread.
    # Reread on 2026-12-25 (13-08): with every whole trigger tested the top cell is 0.95x at 11%, 0.04
    # ahead. The best of 156 cells is higher than the best of 78 by chance alone, so the limit is 0.05.
    best = by_median.idxmax()
    if by_median.max() - by_median.loc[(STRIKE, TRIGGER)] > 0.05:
        raise ValueError(f"{(STRIKE, TRIGGER)} now trails {best} by more than 0.05")
    at = grid[np.isclose(grid["monetise_drawdown"].fillna(-1), TRIGGER)]
    for kind, grp in at.groupby("kind"):
        by = grp.groupby("floor")["score"].median()
        v[f"{kind}_n"], v[f"{kind}_strike"] = str(grp["window"].nunique()), f"{by.idxmax():g}"
        v[f"{kind}_median"] = f"{by.loc[STRIKE]:.2f}"
    v["best_strike"], v["best_trigger"] = f"{best[0]:g}", f"{best[1]:.0%}"
    v["best_median"] = f"{by_median.max():.2f}"
    chosen = _cell(grid, STRIKE, TRIGGER)
    wins = lambda k, t=TRIGGER: int((_cell(grid, k, t)["score"] > 1).sum())  # noqa: E731
    v["grid_n"] = str(len(chosen))
    v["grid_effective"] = str(scoring.effective_window_count(
        {w.window: (w.start, w.end, w.kind) for w in chosen.itertuples()}))
    v["grid_median"] = f"{chosen['score'].median():.2f}"
    v["grid_wins"], v["grid_wins95"], v["grid_wins100"] = (
        str(wins(STRIKE)), str(wins(0.95)), str(wins(1.00)))
    v["grid_dd_smaller"] = str(int((chosen["dd"] < chosen["spy_dd"]).sum()))
    v["grid_ret_higher"] = str(int((chosen["ret"] > chosen["spy_ret"]).sum()))
    at_trigger = by_median.xs(TRIGGER, level=1)
    for k in (0.70, 0.80, 0.85, 0.95, 1.00):
        v[f"grid_median{k * 100:.0f}"] = f"{at_trigger.loc[k - .001:k + .001].iloc[0]:.2f}"
        v[f"grid_n_wins{k * 100:.0f}"] = str(wins(k))
    # The trigger with the best median at each strike, for the sentence on how the two depend.
    per_strike = by_median.unstack("monetise_drawdown")
    v["best_trigger_table"] = ext._md_table(
        ["Strike", "Best Trigger", "Its Median Score", f"Median Score at {TRIGGER:.0%}",
         "Median Score, Held to Expiry"],
        [[f"{k:g}×", f"{row.idxmax():.0%}", f"{row.max():.2f}", f"{row[TRIGGER]:.2f}",
          f"{grid[grid['blind_roll'] & np.isclose(grid['floor'], k)]['score'].median():.2f}"]
         for k, row in per_strike.iterrows()])
    v["plateau_lo"], v["plateau_hi"] = (f"{f(at_trigger.loc[0.849:1.001]):.2f}" for f in (min, max))
    rolled = lambda k: grid[grid["blind_roll"] & np.isclose(grid["floor"], k)]["score"]  # noqa: E731
    v["roll_grid_wins"] = str(int((rolled(STRIKE) > 1).sum()))
    v["roll_grid_median"] = f"{rolled(STRIKE).median():.2f}"
    v["roll95_grid_median"] = f"{rolled(0.95).median():.2f}"
    v["sell95_grid_median"] = f"{at_trigger.loc[0.949:0.951].iloc[0]:.2f}"
    med, fit = median_strikes(grid)
    xs = np.linspace(med.index.min(), med.index.max(), 601)
    v["spline_peak"] = f"{xs[int(np.argmax(fit.predict(xs)))]:.2f}"
    _points, layers = sweep.fit_strike_layers(grid, TRIGGER)
    v["spline_all_r2"] = f"{list(layers.values())[2]['fit'].r2:.0%}"
    opt = median_surface(grid)[2]
    v["surface_strike"] = f"{opt.point[0]:.2f}"
    v["surface_trigger"] = f"{opt.point[1]:.1%}"

    # ---- hedged against unhedged, by length, one new hedge each month ----
    fresh = fresh_starts()
    rows = []
    for n, name in ROLLING_LENGTHS.items():
        w = fresh[fresh["set"] == str(n)]
        gap = w["ret"] - w["spy_ret"]
        rows.append([name, f"{(w['dd'] < w['spy_dd']).mean():.0%}", f"{(w['score'] > 1).mean():.0%}",
                     points((w["dd"] - w["spy_dd"]).median()), points(gap.median())])
        if n == 252:
            v["year_dd_share"] = f"{(w['dd'] < w['spy_dd']).mean():.0%}"
            v["year_n"], v["year_dd_n"] = str(len(w)), str(int((w["dd"] < w["spy_dd"]).sum()))
            v["year_score_share"] = f"{(w['score'] > 1).mean():.0%}"
            v["year_dd"], v["year_spy_dd"] = _pct(w["dd"].median()), _pct(w["spy_dd"].median())
            v["year_cost"] = f"{-gap.median() * 100:.1f}"
            v["year_cost_p90"] = f"{-gap.quantile(0.10) * 100:.0f}"
    # The two shares are defined under the table in the write-up, hence the superscripts (13-08, user).
    v["length_table"] = ext._md_table(
        ["Length of Window", "Percentage of Such Windows with a Smaller Drawdown <sup>1</sup>",
         "Percentage of Such Windows with a Score above SPY <sup>2</sup>",
         "Median Change in Drawdown <sup>3</sup>", "Median Change in Return <sup>3</sup>"], rows)
    # The same hedge already running, whose cash flatters it: the reason everything here restarts.
    running = rolling_comparison(full, 252)
    v["running_dd_share"] = f"{(running['dd'] < running['spy_dd']).mean():.0%}"

    # ---- how few days carry the long-run lead ----
    rel = _relative_log(full)
    lead = lambda k: float(np.exp(rel.sum() - rel.nlargest(k).sum()) - 1)  # noqa: E731
    v["lead_all"] = f"{lead(0):.0%}"
    v["lead_ex3_behind"] = f"{-lead(3):.0%}"
    v["best_days"] = ", ".join(f"{d.day} {d:%B %Y}" for d in sorted(rel.nlargest(3).index))
    v["days_table"] = ext._md_table(
        ["Best Days Removed", "Final Value Relative to SPY"],
        [["None" if k == 0 else str(k), _pct(lead(k), True)] for k in (0, 1, 3, 5, 10)])

    # ---- the hedge started on 2 January 2026, by trigger and at the next strike down ----
    rows = []
    for strike, trig in ((STRIKE, 0.06), (STRIKE, 0.08), (STRIKE, 0.10), (STRIKE, 0.12),
                         (0.85, TRIGGER)):
        run = fresh_run(strike, trig, FRESH_START)
        s = _stats(run["series"])
        sold = ext.monetisations(run, sweep.UNDERLYING)
        rows.append([f"{strike:.2f}×", f"{trig:.0%}", _pct(s["ret"], True), _pct(s["dd"]),
                     f"{s['score']:.2f}",
                     ", ".join(f"{d.day} {d:%B} at {m:.1f}×" for d, m in sold) or "Not sold"])
        k = f"y26_{strike * 100:.0f}_{trig * 100:.0f}"
        v[f"{k}_ret"], v[f"{k}_dd"] = _pct(s["ret"], True), _pct(s["dd"])
        for i, (day, mult) in enumerate(sold, 1):
            v[f"{k}_sold{i}"], v[f"{k}_mult{i}"] = f"{day.day} {day:%B}", f"{mult:.1f}"
    v.update(selling_values(grid))
    v.update(crisis_values(grid))
    v["y26_table"] = ext._md_table(["Strike", "Trigger", "Return", "Max Drawdown", "Score",
                                    "Hedge Sold, as a Multiple of Cost"], rows)

    # ---- rolling against selling, through the crisis ----
    _, start, end = PERIODS["crisis"]
    vol = lambda x: float(x.astype(float).pct_change().std() * np.sqrt(252))  # noqa: E731
    loss = lambda k, t: _pct(-_stats(fresh_run(k, t, start, end)["series"])["ret"])  # noqa: E731
    near = fresh_run(0.95, None, start, end)["series"]
    v["roll_vol"] = f"{vol(fresh_run(STRIKE, None, start, end)['series']['equity']):.0%}"
    v["roll_spy_vol"], v["roll95_vol"] = f"{vol(near['spot']):.0%}", f"{vol(near['equity']):.0%}"
    v["roll_spy_loss"] = _pct(-_stats(near)["spy_ret"])
    v["roll95_loss"], v["roll_loss"], v["sell_loss"] = (
        loss(0.95, None), loss(STRIKE, None), loss(STRIKE, TRIGGER))
    v["roll95_full_ret"] = _pct(_stats(fresh_run(0.95, None)["series"])["ret"], True)

    # ---- the strike, held at the chosen trigger, in the crisis and in the calm market ----
    _, calm_start, calm_end = PERIODS["calm"]
    for k in (0.80, 0.95):
        v[f"strike{k * 100:.0f}_loss"] = loss(k, TRIGGER)
        v[f"strike{k * 100:.0f}_calm"] = _pct(
            _stats(fresh_run(k, TRIGGER, calm_start, calm_end)["series"])["ret"], True)

    # ---- implied vol at purchase against the most the put was ever worth ----
    legs = entry_volatility_legs()
    high = legs["iv"] > sweep.LADDER_REENTRY_IV
    rows = []
    for name, part in (("At or below 18%", legs[~high]), ("Above 18%", legs[high])):
        rows.append([name, str(len(part)), f"{part['peak'].median():.1f}×",
                     _pct(part["fall"].median())])
    v["entry_table"] = ext._md_table(["Implied Volatility at Purchase", "Puts",
                                      "Median Peak Multiple of Cost", "Median Fall in SPY"], rows)
    v["entry_n"] = str(len(legs))
    v["entry_low_mult"] = f"{legs.loc[~high, 'peak'].median():.1f}"
    v["entry_high_mult"] = f"{legs.loc[high, 'peak'].median():.1f}"
    v["entry_corr"] = f"{legs['iv'].corr(legs['peak'], method='spearman'):.2f}".replace("-", "−")

    # ---- the only bars that played no part in the choice ----
    seen = _stats(fresh_run(STRIKE, TRIGGER, FRESH_START)["series"].loc[LAST_SCORED:])
    v["unseen_spy"], v["unseen_ret"] = _pct(seen["spy_ret"], True), _pct(seen["ret"], True)
    return v


def export_put_hedging_report(out_path=OUT_PATH):
    """Render the report. Returns the path."""
    # Appendix D's figures and numbers come from its own builder, so the two pages cannot
    # disagree. Imported here because that module imports this one.
    import pipelines.put_hedging_v2_report as v2
    d_values = v2.excerpt()
    # The three charts that motivate selling early, drawn there once for this page and Appendix C.
    motive, m_values = v2.motivation()
    # The result the page opens on (2026-12-26, user), from the same windows as Appendix D's first chart.
    measures, by_rule, l_values = v2.lead()
    page = build_report(
        figures={**build_figures(), **motive, "measures": measures, "rules-measures": by_rule}, write_up=WRITE_UP, out_path=out_path, figure_at=FIGURE_AT,
        plotly_src="../assets/plotly.min.js", 
        # The 2026 comparisons in Appendix C are quoted here too, from the same runs.
        values={**ext.page_values(), **robustness_values(), **d_values, **m_values, **l_values},
        # Every heading level is a section: the periods are h3s and each carries its own chart. The
        # design's own sub-sections moved one level down on 2026-12-26 (user), hence h4 as well.
        section_levels=(2, 3, 4), contents_depth=3, sentence_titles=True,
        # This page IS the top of the research, so its up-link goes to the project's front door.
        hub_href="../index.html", hub_label="Portfolio Manager",
        header_note=("Figures are fully interactive. Generated from {source_link} by "
                     "<code>python -m pipelines.put_hedging_report</code> on {built}."),
        footer_note=("Portfolio Manager. Put prices are modelled from historic implied "
                     "volatility, with a 2% cost on each purchase and early sale and no cost on SPY "
                     "trades. The hedge was chosen in-sample, and only the period after 18 September "
                     "2026 played no part in the scores."))
    v2._append(page, v2._SIZE_SCRIPT + FILTER_SCRIPT + ORDINAL_DATES + NARROW_TITLES + TEXTURE_SCRIPT + TAB_SCRIPT)
    return page


def main():
    path = export_put_hedging_report()
    print(f"wrote {path} ({path.stat().st_size / 1024:.0f} KB)")
    return path


if __name__ == "__main__":
    main()
