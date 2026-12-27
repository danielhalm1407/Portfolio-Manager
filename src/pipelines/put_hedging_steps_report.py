"""
STEPPING DOWN — Appendix D.2 of the put-hedging report, docs/put-hedging-v2-steps/index.html (13-09).

THE QUESTION (2026-12-26, user)
-------------------------------
Is stepping down more sustainable than selling every put, that is, are its outcomes less spread out?
Appendix D tested two triggers at one strike. This page has every trigger from 4% to 15% and every
strike from 0.70x to 1.00x, on the same 237 one-year windows, and looks at the bad outcomes as well as
the medians.

NOTHING IS SIMULATED HERE
-------------------------
``put_hedging_report.fresh_steps`` runs the grid and saves it. The matching grid for selling every put is
``fresh_grid``, which the main report uses. The outcomes, their marks and SPY's lines are Appendix D's.

Run as a script:  ``python -m pipelines.put_hedging_steps_report``
"""

import functools

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import pipelines.option_grid_figures as gridfig
import pipelines.option_grid_sweep as sweep
import pipelines.put_hedging_report as report
import pipelines.put_hedging_v2_report as v2
from pipelines.build_report import NARROW_TITLES, build_report
from pipelines.site_paths import RESEARCH_WRITEUPS
from portutils.strategies import surface
from portutils.utils.config import PROJECT_ROOT
from portutils.viz import theme
from portutils.viz.legend_filters import FILTER_SCRIPT, TAB_SCRIPT, TEXTURE_SCRIPT, as_tab, tag

WRITE_UP = RESEARCH_WRITEUPS / "put_hedging_steps_report.md"
OUT_PATH = PROJECT_ROOT / "docs" / "put-hedging-v2-steps" / "index.html"

# The step Appendix D follows, and the one with its highest median score. Fixed in the plan.
STEP, LATE_STEP = report.STEP_TRIGGERS
X, Y = gridfig.X_PARAM, gridfig.Y_PARAM

# What the three-panel charts draw, in the legend's order. The line of each fitted curve says which
# outcome it runs through, and a longer mark is a rarer outcome, as in Appendix D's opening chart.
OUTCOMES = {"Median": ("solid", None), "Best 10%": ("dash", 13), "Worst 20%": ("dash", 9),
            "Worst 10%": ("dot", 13), "Best": ("dashdot", 22), "Worst": ("dashdot", 22)}
OPEN = {"All": ("Median", "Worst 20%", "Worst 10%"), "Drawdown": ("Median",), "Calm": ("Median",)}


# ============================================================================
# DATA
# ============================================================================
def _windows(grid):
    """One saved grid with the columns Appendix D's outcomes read."""
    d = grid[~grid["blind_roll"].astype(bool)].copy()
    d["start"] = pd.to_datetime(d["start"])
    d["equity"], d["benchmark"] = 100 * (1 + d["ret"]), 100 * (1 + d["spy_ret"])
    d["cost"] = (d["spy_ret"] - d["ret"]) * 100
    d[[X, Y]] = d[[X, Y]].round(4)
    return d


@functools.lru_cache(maxsize=1)
def grids():
    """``{"step": ..., "sell": ...}``: stepping down, and selling every put, on identical windows."""
    out = {"step": _windows(report.fresh_steps()), "sell": _windows(report.fresh_grid())}
    keys = [set(map(tuple, d[[X, Y, "window"]].to_numpy())) for d in out.values()]
    if keys[0] != keys[1]:
        raise ValueError("the two grids do not cover the same strikes, triggers and windows")
    return out


def of_market(d, market):
    return d if market == "All" else d[d["kind"] == market.lower()]


def slice_levels(cases, axis):
    """Every outcome along one axis. ``cases`` is ``{name: windows with the other axis fixed}``."""
    rows = []
    for market in v2.ENVIRONMENTS:
        any_case = of_market(next(iter(cases.values())), market)
        # SPY once per window: the same whichever hedge it is read from.
        spy = any_case.drop_duplicates("start").assign(
            equity=lambda x: x.benchmark, dd=lambda x: x.spy_dd, score=1.0)
        rows += [{**r, axis: np.nan} for r in v2.part_outcomes(spy, "SPY", market)]
        for name, d in cases.items():
            for x, part in of_market(d, market).groupby(axis):
                rows += [{**r, axis: x} for r in v2.part_outcomes(part.sort_values("start"), name, market)]
    return pd.DataFrame(rows)


def cell_table(d, pick):
    """One number per strike and trigger, in the column the shared surface reads."""
    return d.groupby([X, Y]).apply(pick, include_groups=False).rename("score").reset_index()


# ============================================================================
# FIGURES
# ============================================================================
def spline(x, y, logged):
    """The study's own penalised B-spline through the tested levels, as ``(xs, fitted)``.

    The trigger is fitted in logs, as on the main report. The curve is drawn between tested points
    only, so it never extends past the range that was run."""
    f = np.log if logged else np.asarray
    fit = surface.fit_1d(f(x), y)
    xs = np.linspace(min(x), max(x), 120)
    return xs, np.asarray(fit.predict(f(xs)), dtype=float)


def fig_curves(levels, axis, colours, opened, title, sub):
    """Score, drawdown and ending equity along one parameter: the tested levels, a spline through each,
    and SPY's own level as a line across."""
    trigger = axis == Y
    shown = lambda r, m, o: r in opened and m == "All" and o in OPEN[m]  # noqa: E731
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.05,
                        subplot_titles=[how["title"] for how in v2.LEVELS.values()])

    def switch(name, key, section, on, under=None, listed=True, **glyph):
        fig.add_trace(tag(go.Scatter(
            x=[None], y=[None], name=name, hoverinfo="skip", showlegend=listed,
            visible=True if on else "legendonly", legendgroup=section, legendgrouptitle_text=section,
            **glyph), key=key, section=under), row=1, col=1)

    def mark(market, outcome, colour):
        size = OUTCOMES[outcome][1]
        if size is None:
            return dict(marker=v2.outcome_marker("Median", market, colour))
        return dict(marker=dict(symbol="line-ew", size=size, color=colour,
                                line=dict(color=colour, width=3.0 if outcome in ("Best", "Worst") else 2.0)),
                    opacity=1.0 if market == "All" else .6)

    for name, colour in colours.items():
        switch(name, name, "Strategy", name in opened, mode="markers", **mark("All", "Median", colour))
    counts = levels.drop_duplicates("market").set_index("market")["count"]
    for market, n in counts.items():
        switch(f"{market} ({n})", market, "Windows", market == "All", mode="markers",
               **mark(market, "Median", theme.INK))
    for market in counts.index:
        for outcome, (dash, _size) in OUTCOMES.items():
            switch(outcome, f"{market}|{outcome}", f"{market} windows", outcome in OPEN[market],
                   under=market, listed=market == "All", mode="lines+markers",
                   line=dict(color=theme.INK, width=1.6, dash=dash), **mark(market, outcome, theme.INK))
    switch("Penalised B-spline", "spline", "Fit", True, mode="lines", line=dict(color=theme.INK, width=2.0))

    lo, hi = levels[axis].min(), levels[axis].max()
    pad = (hi - lo) * 0.03
    say = "Trigger %{x:.0%}" if trigger else "Strike %{x:.3f}×"
    for p in levels[(levels.rule == "SPY") & (levels.measure != "score")].itertuples():
        how, xs = v2.LEVELS[p.measure], np.linspace(lo - pad, hi + pad, 40)
        word = "SPY" if p.outcome == "Median" else f"SPY {p.outcome.lower()}"
        fig.add_trace(tag(go.Scatter(
            x=xs, y=np.full(len(xs), p.value), mode="lines+text", showlegend=False,
            name=f"SPY, {p.market.lower()} windows, {p.outcome.lower()}",
            text=[""] * (len(xs) - 1) + [f"{word}, {p.market.lower()}"], textposition="top left",
            textfont=dict(size=10, color=theme.INK),
            visible=True if p.market == "All" and p.outcome in OPEN["All"] else "legendonly",
            line=dict(color=theme.INK, width=1.0, dash=v2.SPY_DASH[p.market]),
            hovertemplate=(f"<b>SPY only</b><br>{p.market} windows · {p.outcome} {how['title'].lower()}"
                           f"<br>{how['form'].format(p.value)}<br>{p.period}<extra></extra>")),
            p.market, f"{p.market}|{p.outcome}"), row=list(v2.LEVELS).index(p.measure) + 1, col=1)

    ours = levels[levels.rule != "SPY"]
    for (rule, market, measure, outcome), part in ours.groupby(["rule", "market", "measure", "outcome"], sort=False):
        part = part.sort_values(axis)
        how, row, colour = v2.LEVELS[measure], list(v2.LEVELS).index(measure) + 1, colours[rule]
        on = True if shown(rule, market, outcome) else "legendonly"
        xs, ys = spline(part[axis].to_numpy(), part["value"].to_numpy(), trigger)
        fig.add_trace(tag(go.Scatter(
            x=xs, y=ys, mode="lines", showlegend=False, visible=on, hoverinfo="skip", name=rule,
            opacity=.85 if market == "All" else .5,
            line=dict(color=colour, width=2.0 if outcome == "Median" else 1.5, dash=OUTCOMES[outcome][0])),
            rule, market, f"{market}|{outcome}", "spline"), row=row, col=1)
        fig.add_trace(tag(go.Scatter(
            x=part[axis], y=part["value"], mode="markers", showlegend=False, visible=on, name=rule,
            customdata=[[how["form"].format(a), how["form"].format(b), c]
                        for a, b, c in zip(part["value"], part["spy"], part["period"])],
            hovertemplate=(f"<b>{rule}</b><br>{say}<br>{market} windows · {outcome} {how['title'].lower()}"
                           "<br>%{customdata[0]}<br>SPY %{customdata[1]}<br>%{customdata[2]}<extra></extra>"),
            **mark(market, outcome, colour)), rule, market, f"{market}|{outcome}"), row=row, col=1)

    fig.add_hline(y=1.0, row=1, col=1, line=dict(color=theme.INK, width=1.0, dash="dash"))
    for i, how in enumerate(v2.LEVELS.values(), start=1):
        fig.update_yaxes(title_text=how["axis"], row=i, col=1)
    fig.update_yaxes(autorange="reversed", tickformat=".0%", row=2, col=1)
    fig.update_yaxes(tickprefix="$", tickformat=".0f", row=3, col=1)
    fig.update_xaxes(range=[lo - pad, hi + pad], zeroline=False,
                     **(dict(tickvals=list(report.TRIGGERS), tickformat=".0%") if trigger else
                        dict(tickvals=list(np.arange(.70, 1.001, .05).round(2)), tickformat=".2f", ticksuffix="×")))
    fig.update_xaxes(title_text="Fall in SPY That Triggers Each Step" if trigger else
                     "Strike as a Multiple of the SPY Price", row=3, col=1)
    v2._finish(fig, title, "", theme.STACKED_FIGURE_HEIGHT[4])
    gridfig._set_title(
        fig, title, f"{sub} {v2.SIZE:.0%} budget. In-sample. Circles = medians. Short lines = the worst 20% and, longer, "
        "the worst 10%, the levels that one window in five and one in ten fall beyond. Curves = penalised B-splines "
        "through the tested levels. Lines across = SPY. Higher is better in every panel.", sub_width=105)
    fig.update_layout(meta=dict(pointComparison=True), legend=dict(
        groupclick="toggleitem", itemdoubleclick=False, tracegroupgap=14))
    for ann in fig.layout.annotations:
        ann.font.size, ann.font.color = 12, theme.INK
    return fig


# The five surfaces, in button order: which windows, which statistic of the score, and its words.
SURFACES = {
    "median": ("Median", "All", lambda d: d["score"].median(), "medians"),
    "worst10": ("Worst 10%", "All", lambda d: d["score"].quantile(.1), "worst-10% levels"),
    "worst20": ("Worst 20%", "All", lambda d: d["score"].quantile(.2), "worst-20% levels"),
    "drawdown": ("Median, Drawdown Windows", "Drawdown", lambda d: d["score"].median(), "medians"),
    "calm": ("Median, Calm Windows", "Calm", lambda d: d["score"].median(), "medians"),
}


def log_surface(cells, slack=0.02):
    """The tensor-product P-spline over strike and the log of the trigger, as ``report.median_surface``,
    for cells already reduced to one number. Stops if it rises well above every tested cell."""
    raw = surface.fit_2d(cells[X], np.log(cells[Y]), cells["score"])
    fit = raw._replace(predict=lambda x, y: raw.predict(x, np.log(np.asarray(y, dtype=float))))
    bounds = tuple((float(cells[c].min()), float(cells[c].max())) for c in (X, Y))
    if surface.optimum(fit, bounds).value > cells["score"].max() + slack:
        raise ValueError("the surface rises above every tested cell")
    return fit, bounds


def surfaces(d):
    """``({key: cells}, {key: figure})`` for the score."""
    cells = {k: cell_table(of_market(d, m), pick) for k, (_, m, pick, _) in SURFACES.items()}
    every = pd.concat(cells.values())["score"]
    # One scale for all five, white at SPY's own score, so that blue is ahead of SPY on every one.
    reach = np.ceil((every - 1).abs().max() * 20) / 20
    figs = {}
    for k, (name, market, _, words) in SURFACES.items():
        fit, bounds = log_surface(cells[k])
        figs[f"surface-{k}"] = as_tab(gridfig.fig_pooled_contour(
            fit, cells[k], None, bounds, limits=(1 - reach, 1 + reach), centre=1.0, values=True,
            statistic=words, colourbar_title="Fitted<br>score",
            title=f"Stepping Down: Score by Strike and Trigger, {name} ({of_market(d, market)['window'].nunique()} Windows)",
            subtitle="One scale for all five charts. White = SPY's score of 1, blue = ahead of SPY, red = behind."),
            "steps-score", name)
    return cells, figs


def tail_surfaces(d):
    """The same for the worst 10% of each side of the score, against SPY's own worst 10%, in points."""
    spy = d.drop_duplicates("start")
    dd, eq = spy["spy_dd"].quantile(.9), spy["benchmark"].quantile(.1)
    # Dollars per $100 are points of starting value, so both charts share one unit and one scale.
    cells = {"dd": cell_table(d, lambda x: (dd - x["dd"].quantile(.9)) * 100),
             "equity": cell_table(d, lambda x: x["equity"].quantile(.1) - eq)}
    reach = float(np.ceil(max(c["score"].abs().max() for c in cells.values())))
    words = {"dd": ("Maximum Drawdown", f"Points of drawdown saved against the {dd:.1%} of SPY."),
             "equity": ("Ending Equity", f"Points of ending equity gained against the ${eq:.2f} of SPY.")}
    figs = {}
    for k, (name, sub) in words.items():
        fit, bounds = log_surface(cells[k], slack=0.5)
        figs[f"tail-{k}"] = as_tab(gridfig.fig_pooled_contour(
            fit, cells[k], None, bounds, limits=(-reach, reach), centre=0.0, values=True, form=".1f",
            step=reach / 15, statistic="differences", colourbar_title="Fitted<br>points",
            title=f"Stepping Down: {name} in the Worst 10%, against SPY",
            subtitle=sub + " White = level with SPY, blue = better."), "steps-tail", name)
    return cells, figs


# ============================================================================
# THE COMPARISON WITH SELLING EVERY PUT, AND THE NUMBERS QUOTED
# ============================================================================
STEP_DOWN, SELL_ALL = "Step down", "Sell all"
# How spread out one set of windows is. Dollars per $100, points, and a share.
SPREADS = {
    "gap": lambda d: d["equity"].quantile(.9) - d["equity"].quantile(.1),
    "dd90": lambda d: d["dd"].quantile(.9),
    "eq10": lambda d: d["equity"].quantile(.1),
    "score10": lambda d: d["score"].quantile(.1),
    "score50": lambda d: d["score"].median(),
}


def at(d, strike=None, trigger=None):
    keep = np.ones(len(d), dtype=bool)
    if strike is not None:
        keep &= np.isclose(d[X], strike)
    if trigger is not None:
        keep &= np.isclose(d[Y], trigger)
    return d[keep]


def fig_spread(g, colours):
    """Both rules at each trigger: the drawdown and the ending equity of the bad windows, and how far
    apart the good and the bad ones ended."""
    names = [f"{t:.0%}" for t in report.TRIGGERS]
    spy = at(g["step"], report.STRIKE, STEP).assign(equity=lambda x: x.benchmark, dd=lambda x: x.spy_dd)

    def both(key, form):
        s = SPREADS[key](spy)
        out = []
        for rule, name in (("step", STEP_DOWN), ("sell", SELL_ALL)):
            v = [float(SPREADS[key](at(g[rule], report.STRIKE, t))) for t in report.TRIGGERS]
            out.append(dict(name=name, group="Strategy", values=v, text=[form.format(x) for x in v],
                            colour=colours[name], spy=float(s), spy_text=form.format(s)))
        return out
    return gridfig.fig_levels(names, [
        dict(title="Maximum drawdown, worst 10%", axis="Maximum Drawdown", tick=".0%", down=True,
             series=both("dd90", "{:.1%}")),
        dict(title="Ending equity, worst 10%", axis="Ending Equity per $100", tick="$.0f", series=both("eq10", "${:.2f}")),
        dict(title="Range of ending equity, from the worst 10% to the best 10%", axis="Dollars per $100", tick="$.0f",
             down=True, series=both("gap", "${:.2f}"))],
        "Stepping Down against Selling Every Put, by Trigger",
        f"0.90× strike, {v2.SIZE:.0%} budget. In-sample. The worst 10% is the level that one window in ten falls beyond. "
        "Dashed lines = SPY held alone. Higher is better in every panel, so a narrower range is drawn higher.",
        lines=True, axis_title="Fall in SPY That Triggers a Sale", panel_px=270)


@functools.lru_cache(maxsize=1)
def step_cash():
    """How often the 0.90x hedge steps at each trigger, and what that moves into SPY, in points of
    starting value. Every window is 252 sessions, so an average per window is an average per year."""
    by = report.fresh_step_cash().groupby("monetise_drawdown")
    total = by[["steps", "released", "past", "held_back"]].sum()
    return pd.DataFrame({"steps": by["steps"].mean(), "each": 100 * total["released"] / total["steps"],
                         "year": 100 * by["released"].mean(), "held": total["held_back"] / total["past"]})


def fig_step_cash(colour):
    """Why the medians move little with the trigger: more steps, each moving less into SPY (2026-12-27, user)."""
    t = step_cash()
    one = lambda key, form: [dict(name=STEP_DOWN, group="Strategy", values=t[key].tolist(),  # noqa: E731
                                  text=[form.format(x) for x in t[key]], colour=colour)]
    return gridfig.fig_levels([f"{x:.0%}" for x in t.index], [
        dict(title="Average steps in a year", axis="Steps", tick=".1f", series=one("steps", "{:.1f} steps")),
        dict(title="Average moved into SPY at each step", axis="Points", tick=".0f", series=one("each", "{:.1f} points")),
        dict(title="Average moved into SPY in a year", axis="Points", tick=".1f", series=one("year", "{:.1f} points"))],
        "Steps Taken and Cash Moved into SPY, by Trigger",
        f"0.90× strike, {v2.SIZE:.0%} budget. In-sample. Averages over all {report.fresh_step_cash()['start'].nunique()} windows. "
        "Points are percentages of the portfolio's starting value.",
        lines=True, axis_title="Fall in SPY That Triggers Each Step", panel_px=200)


def crisis_windows(d):
    """Windows holding any part of the fall from October 2007 to March 2009."""
    return (d["start"] <= "2009-03-09") & (pd.to_datetime(d["end"]) >= "2007-10-09")


# ============================================================================
# STRIKES NEAR THE MARKET AT SMALLER BUDGETS (2026-12-26, user)
# ============================================================================
# Reader-facing names for the four rules, in button order.
NEAR = {"step 8%": "Step Down at 8%", "step 5%": "Step Down at 5%", "sell 8%": "Sell All at 8%",
        "blind roll": "Held to Expiry"}
NEAR_LEVELS = {"score50": SPREADS["score50"], "score10": SPREADS["score10"], "dd90": SPREADS["dd90"],
               "eq10": SPREADS["eq10"], "cost": lambda d: d["cost"].median()}


def near_windows(grid):
    d = _windows(grid.assign(blind_roll=False))
    return d.assign(size=d["size"].round(4))


@functools.lru_cache(maxsize=1)
def near_table():
    """``NEAR_LEVELS`` by rule, strike and budget, for all windows and for those outside 2007 to 2009."""
    d = near_windows(report.fresh_sizes())
    by = lambda x: x.groupby(["set", X, "size"]).apply(  # noqa: E731
        lambda p: pd.Series({k: f(p) for k, f in NEAR_LEVELS.items()}), include_groups=False)
    return by(d).join(by(d[~crisis_windows(d)]).add_suffix("_ex"))


def passes(t, bench):
    """The test written in the plan beforehand: a higher worst 10% of scores and a bad drawdown no
    deeper than the strategy followed, at a median cost no higher."""
    return t[(t.cost <= bench.cost) & (t.score10 > bench.score10) & (t.dd90 <= bench.dd90)]


def fig_near():
    """One figure per rule: each strike across the budgets, beside the strategy followed."""
    t = near_table()
    bench = t.loc[("sell 8%", report.STRIKE, v2.SIZE)]
    names = [f"{s:.1%}".replace(".0%", "%") for s in report.NEAR_SIZES]
    figs = {}
    for rule, title in NEAR.items():
        def lines(key, form, **spy):
            out = []
            for k in report.NEAR_STRIKES:
                y = [float(t.loc[(rule, k, s), key]) for s in report.NEAR_SIZES]
                out.append(dict(name=f"{k:.3f}".rstrip("0").ljust(4, "0") + "×", group="Strike", values=y,
                                text=[form.format(x) for x in y], colour=theme.CATEGORICAL[2] if k == report.STRIKE
                                else theme.BLUE_STEPS[report.NEAR_STRIKES.index(k) - 1], **spy))
            out.append(dict(name="0.90×, 75%, sell all at 8%", group="Strategy followed", values=[float(bench[key])] * len(names),
                            text=[form.format(bench[key])] * len(names), colour=v2.COLOUR["all at 8%, SPY"]))
            return out
        spy_dd = report.fresh_sizes().drop_duplicates("start")["spy_dd"].quantile(.9)
        figs[f"near-{rule.split()[0]}-{rule.split()[1].rstrip('%')}"] = as_tab(gridfig.fig_levels(names, [
            dict(title="Score, median", axis="Score (SPY = 1)", tick=".2f", series=lines("score50", "{:.2f}")),
            dict(title="Score, worst 10%", axis="Score (SPY = 1)", tick=".2f",
                 series=lines("score10", "{:.2f}", spy=1.0, spy_text="1.00")),
            dict(title="Maximum drawdown, worst 10%", axis="Maximum Drawdown", tick=".0%", down=True,
                 series=lines("dd90", "{:.1%}", spy=float(spy_dd), spy_text=f"{spy_dd:.1%}")),
            dict(title="Median cost in a year", axis="Points a Year", tick=".1f", down=True, series=lines("cost", "{:.1f}"))],
            f"Strikes near the Market at Smaller Budgets, {title}",
            "Budget as a share of one 0.95× premium per unit of SPY. In-sample. Dashed lines = SPY held alone. "
            "Higher is better in every panel.", lines=True, axis_title="Premium Budget", panel_px=240), "near", title)
    return figs


def near_values(claims):
    t = near_table()
    bench = t.loc[("sell 8%", report.STRIKE, v2.SIZE)]
    good = passes(t, bench)
    v = {"near_n": str(len(t[t.index.get_level_values(X) > report.STRIKE])), "near_pass": str(len(good))}
    claims["no strike nearer the market passes"] = (good.index.get_level_values(X) == report.STRIKE).all()
    rows = {"near95": ("step 8%", .95, .5), "near100": ("step 8%", 1.0, .5), "small90": ("step 8%", .90, .5),
            "hold95": ("blind roll", .95, .625), "full100": ("step 8%", 1.0, .75), "tiny100": ("step 8%", 1.0, .25),
            "bench": ("sell 8%", report.STRIKE, v2.SIZE)}
    form = {"score50": "{:.2f}", "score10": "{:.2f}", "dd90": "{:.1%}", "eq10": "${:.2f}", "cost": "{:.1f}"}
    for tag, key in rows.items():
        for k, f in form.items():
            v[f"{tag}_{k}"], v[f"{tag}_{k}_ex"] = f.format(t.loc[key, k]), f.format(t.loc[key, f"{k}_ex"])
    small = t.loc[("step 8%", report.STRIKE, .5)]
    claims["the smaller 0.90x step passes, but trails outside the crisis"] = (
        ("step 8%", report.STRIKE, .5) in good.index and small.dd90_ex > bench.dd90_ex and small.eq10 < bench.eq10)
    # Without the limit on spikes, against the same strategy priced the same way.
    raw = near_windows(report.fresh_sizes_undamped()).groupby(["set", X, "size"]).apply(
        lambda p: pd.Series({k: f(p) for k, f in NEAR_LEVELS.items()}), include_groups=False)
    b = at(_windows(pd.read_csv(report.FRESH_UNDAMPED)), report.STRIKE)
    raw_bench = pd.Series({k: f(b) for k, f in NEAR_LEVELS.items()})
    raw_good = passes(raw, raw_bench)
    claims["nor without the limit on spikes"] = (raw_good.index.get_level_values(X) == report.STRIKE).all()
    claims["and the smaller 0.90x step passes there too"] = ("step 8%", report.STRIKE, .5) in raw_good.index
    return v


def values(g, cells):
    """Every number the write-up quotes. A claim that stops being true stops the build."""
    step, sell = g["step"], g["sell"]
    v, claims = {"n": str(step["start"].nunique())}, {}
    for k, m in (("n_drawdown", "Drawdown"), ("n_calm", "Calm")):
        v[k] = str(of_market(step, m)["start"].nunique())
    one = step.drop_duplicates("start")
    spy = one.assign(equity=one.benchmark, dd=one.spy_dd, score=1.0)
    pct, usd = "{:.1%}".format, "${:.2f}".format

    def describe(tag, d):
        v.update({f"{tag}_score": f"{d.score.median():.2f}", f"{tag}_score10": f"{d.score.quantile(.1):.2f}",
                  f"{tag}_score20": f"{d.score.quantile(.2):.2f}",
                  f"{tag}_dd": pct(d.dd.median()), f"{tag}_dd10": pct(d.dd.quantile(.9)), f"{tag}_ddmax": pct(d.dd.max()),
                  f"{tag}_eq": usd(d.equity.median()), f"{tag}_eq10": usd(d.equity.quantile(.1)),
                  f"{tag}_eqmin": usd(d.equity.min()), f"{tag}_eq90": usd(d.equity.quantile(.9)),
                  f"{tag}_gap": usd(SPREADS["gap"](d)), f"{tag}_cost": f"{d.cost.median():.1f}",
                  f"{tag}_fell": f"{(d.sales > 0).mean():.0%}"})
    spy = spy.assign(cost=0.0)
    chosen = {"spy": spy, "late": at(step, report.STRIKE, LATE_STEP), "early": at(step, report.STRIKE, STEP),
              "sell": at(sell, report.STRIKE, LATE_STEP), "far": at(step, report.STRIKE, .15)}
    for tag, d in chosen.items():
        describe(tag, d)
        if tag != "far":
            describe(f"{tag}_ex", d[~crisis_windows(d)])
    v["n_ex"] = str(int((~crisis_windows(one)).sum()))
    late, all8 = (chosen[k].set_index("start").sort_index() for k in ("late", "sell"))

    # ---- window by window at 8% ----
    saved, gained = (all8.dd - late.dd) * 100, late.equity - all8.equity
    for name, s in (("dd", saved), ("eq", gained)):
        v[f"{name}_better"], v[f"{name}_worse"] = str(int((s > 1).sum())), str(int((s < -1).sum()))
    v["same"] = str(int(np.isclose(late.score, all8.score).sum()))
    low = all8.score <= all8.score.quantile(.1)
    v["low_n"], v["low_quiet"] = str(int(low.sum())), str(int((all8.sales[low] == 0).sum()))
    claims["the lowest scores are windows without a sale"] = v["low_n"] == v["low_quiet"]

    # ---- over the whole grid ----
    grid = {k: {r: d.groupby([X, Y]).apply(f, include_groups=False) for r, d in g.items()} for k, f in SPREADS.items()}
    v["cells"] = str(len(grid["dd90"]["step"]))
    better = {"gap": -1, "dd90": -1, "eq10": 1, "score10": 1, "score50": 1}
    wins = {k: int((sign * (grid[k]["step"] - grid[k]["sell"]) > 1e-9).sum()) for k, sign in better.items()}
    v.update({f"wins_{k}": str(n) for k, n in wins.items()})
    claims["drawdowns narrower almost everywhere"] = wins["dd90"] > 0.9 * len(grid["dd90"]["step"])
    claims["ending equity not"] = wins["eq10"] < 0.5 * len(grid["eq10"]["step"]) and wins["gap"] < 0.5 * len(grid["gap"]["step"])

    # ---- why the medians move little with the trigger, at 0.90x ----
    moved, along = step_cash(), at(step, report.STRIKE).groupby(Y)
    for k in (.04, .08, .12, .15):
        for name, form in (("steps", "{:.1f}"), ("each", "{:.1f}"), ("year", "{:.1f}"), ("held", "{:.0%}")):
            v[f"t{k * 100:.0f}_{name}"] = form.format(moved.loc[k, name])
        v[f"t{k * 100:.0f}_cost"] = f"{along['cost'].median()[k]:.1f}"
    mid = {"score": along["score"].median(), "dd": along["dd"].median() * 100, "eq": along["equity"].median()}
    for k, form in (("score", "{:.2f}"), ("dd", "{:.1f}%"), ("eq", "${:.2f}")):
        v[f"mid_{k}_lo"], v[f"mid_{k}_hi"] = form.format(mid[k].min()), form.format(mid[k].max())
    wide = at(step, report.STRIKE).pivot(index="start", columns=Y, values="score")
    reach = wide.max(axis=1) - wide.min(axis=1)
    v["reach"], v["no_step_n"] = f"{reach.median():.2f}", str(int((reach < 1e-9).sum()))
    # How often each trigger is the best one, among the windows in which the trigger matters at all.
    best_by = wide[reach >= 1e-9].idxmax(axis=1).value_counts(normalize=True)
    v["best_share"] = f"{best_by.max():.0%}"
    claims["a later trigger steps less and moves more each time"] = (
        moved["steps"].is_monotonic_decreasing and moved["each"].is_monotonic_increasing)
    claims["about the same moved in a year up to 12%"] = moved.loc[:.121, "year"].between(4.35, 4.8).all()
    claims["no trigger is best in many windows"] = len(best_by) == len(report.TRIGGERS) and best_by.max() < .2
    claims["the cost rises with the trigger"] = along["cost"].median().is_monotonic_increasing

    # ---- the best tested cell of each statistic, never the fitted peak ----
    for k, c in cells.items():
        top = c.loc[c["score"].idxmax()]
        v[f"best_{k}"], v[f"best_{k}_strike"], v[f"best_{k}_trigger"] = (
            f"{top['score']:.2f}", f"{top[X]:.3f}".rstrip("0").ljust(4, "0"), f"{top[Y]:.0%}")
    near = lambda c: c[c[X].between(.85, 1.0) & c[Y].between(.05, .12)]["score"]  # noqa: E731
    v["plateau_lo"], v["plateau_hi"] = (f"{f(near(cells['median'])):.2f}" for f in (min, max))
    # The nearest strike whose worst tenth still beats SPY, at every trigger.
    tenth = cells["worst10"].groupby(X)["score"]
    ahead = [k for k, s in tenth.min().items() if s > 1]
    v["tenth_ahead"] = f"{min(ahead):.3f}".rstrip("0").ljust(4, "0")

    # ---- strikes at the 8% step ----
    for k in (.80, .90, .95, 1.0):
        d, t = at(step, k, LATE_STEP), f"k{k * 100:.0f}"
        describe(t, d)
    ladder = [at(step, k, LATE_STEP) for k in sorted(step[X].unique())]
    claims["the worst tenth of scores improves towards the market"] = (
        ladder[-1].score.quantile(.1) > ladder[8].score.quantile(.1) > ladder[4].score.quantile(.1) > ladder[0].score.quantile(.1))
    claims["the worst tenth of drawdowns does not"] = ladder[-1].dd.quantile(.9) > ladder[8].dd.quantile(.9) + .03

    # ---- without the limit on volatility spikes ----
    raw = _windows(report.fresh_steps_undamped())
    raw_sell = _windows(pd.read_csv(report.FRESH_UNDAMPED))
    for tag, d in (("raw_late", at(raw, report.STRIKE, LATE_STEP)), ("raw_early", at(raw, report.STRIKE, STEP)),
                   ("raw_sell", at(raw_sell, report.STRIKE)), ("raw_k80", at(raw, .80, LATE_STEP)),
                   ("raw_k100", at(raw, 1.0, LATE_STEP))):
        describe(tag, d)
    by = at(raw, trigger=LATE_STEP).groupby(X)["score"].median()
    v["raw_best_strike"], v["raw_best_score"] = f"{by.idxmax():.3f}".rstrip("0").ljust(4, "0"), f"{by.max():.2f}"

    v.update(near_values(claims))

    # ---- what the text says of 8% against SPY and against selling every put ----
    q = {k: {m: f(d) for m, f in SPREADS.items()} for k, d in chosen.items()}
    claims["narrower than SPY on both"] = q["late"]["dd90"] < q["spy"]["dd90"] and q["late"]["gap"] < q["spy"]["gap"]
    claims["smaller drawdowns than selling"] = q["late"]["dd90"] < q["sell"]["dd90"]
    claims["wider ending equity than selling"] = q["late"]["gap"] > q["sell"]["gap"] and q["late"]["eq10"] < q["sell"]["eq10"]
    k90, k80, k100 = (at(step, k, LATE_STEP).score.median() for k in (.90, .80, 1.0))
    claims["0.90x has the best median at the 8% step"] = (
        at(step, trigger=LATE_STEP).groupby(X)["score"].median().idxmax() == report.STRIKE and k90 > max(k80, k100))
    claims["8% has the best median at 0.90x"] = at(step, report.STRIKE).groupby(Y)["score"].median().idxmax() == LATE_STEP
    claims["no trigger lifts the worst tenth to SPY at 0.90x"] = (
        at(step, report.STRIKE).groupby(Y)["score"].quantile(.1).max() < 1)
    thirds = at(step, report.STRIKE).groupby(Y)["dd"].quantile(.9) / q["spy"]["dd90"]
    claims["bad drawdowns about a third smaller at every trigger"] = thirds.between(.60, .70).all()
    claims["and at the 5% step the strikes keep that order"] = (
        at(step, .80, STEP).score.quantile(.1) < q["early"]["score10"] < at(step, 1.0, STEP).score.quantile(.1)
        and at(step, 1.0, STEP).dd.quantile(.9) > q["early"]["dd90"])
    saves = (q["spy"]["dd90"] - grid["dd90"]["step"]) * 100
    best = saves.groupby(level=0).mean()
    claims["every combination saves drawdown, the middle strikes most"] = saves.min() > 0 and .80 <= best.idxmax() <= .90
    claims["same median without the limit on spikes"] = v["raw_late_score"] == v["raw_sell_score"]
    wrong = [k for k, ok in claims.items() if not ok]
    if wrong:
        raise ValueError(f"reread the write-up, no longer true: {wrong}")
    return v


def build(show_values=False):
    g = grids()
    cells, score = surfaces(g["step"])
    v = values(g, cells)
    if show_values:
        print("\n".join(f"{k} = {x}" for k, x in v.items()))
        return None
    green, light, amber = (v2.COLOUR[k] for k in ("step down, SPY", "step 8%, SPY", "all at 8%, SPY"))
    along = slice_levels({STEP_DOWN: at(g["step"], report.STRIKE), SELL_ALL: at(g["sell"], report.STRIKE)}, Y)
    names = (f"Step down at {STEP:.0%}", f"Step down at {LATE_STEP:.0%}", f"Sell all at {LATE_STEP:.0%}")
    across = slice_levels({names[0]: at(g["step"], trigger=STEP), names[1]: at(g["step"], trigger=LATE_STEP),
                           names[2]: at(g["sell"], trigger=LATE_STEP)}, X)
    figures = {
        "steps-trigger": fig_curves(along, Y, {STEP_DOWN: green, SELL_ALL: amber}, (STEP_DOWN,),
                                    "Stepping Down by Trigger, over One Year", f"{report.STRIKE:.2f}× strike."),
        "steps-strike": fig_curves(across, X, dict(zip(names, (green, light, amber))), names[:1],
                                   "Stepping Down by Strike, over One Year", f"{STEP:.0%} trigger, with {LATE_STEP:.0%} in the legend."),
        "steps-cash": fig_step_cash(green),
        "steps-spread": fig_spread(g, {STEP_DOWN: green, SELL_ALL: amber}),
        **score, **tail_surfaces(g["step"])[1], **fig_near()}
    out = build_report(
        figures=figures, write_up=WRITE_UP, out_path=OUT_PATH, figure_at={}, values=v, sentence_titles=True,
        plotly_src="../assets/plotly.min.js", section_levels=(2, 3), appendix="Appendix D.2",
        hub_href="../put-hedging-v2/index.html", hub_label="Appendix D, Making the put hedge affordable",
        header_note=("Figures are fully interactive. Generated from {source_link} by "
                     "<code>python -m pipelines.put_hedging_steps_report</code> on {built}."),
        footer_note=("Portfolio Manager. Put prices are modelled from historic implied volatility, with a 2% cost on "
                     "each purchase and early sale and no cost on SPY trades. All results are in-sample."))
    v2._append(out, FILTER_SCRIPT + NARROW_TITLES + TEXTURE_SCRIPT + TAB_SCRIPT)
    return out


if __name__ == "__main__":
    import sys
    page = build(show_values="--values" in sys.argv)
    if page:
        print(f"wrote {page} ({page.stat().st_size / 1024:.0f} KB)")
