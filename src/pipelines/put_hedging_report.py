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
from portutils.utils.config import PROJECT_ROOT
from portutils.viz import theme

import pipelines.option_grid_extension as ext
import pipelines.option_grid_figures as gridfig
import pipelines.option_grid_sweep as sweep
from pipelines.build_report import build_report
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
LAST_SCORED = "2026-09-18"
# The strikes the crisis comparison draws.
COMPARED_STRIKES = (0.80, 0.85, 0.90, 0.95)
FRESH_START = "2026-01-02"

# ============================================================================
# THE FOUR PERIODS, one chart each. Crisis and calm are two of the study's six indicative
# windows. Mixed is one of its twenty random windows. The four were fixed before the hedge was
# restarted in each, and are kept so that no period is picked for its new result. Latest runs to the last cached bar (end None).
# ============================================================================
PERIODS = {
    "crisis": ("Crisis: October 2007 to March 2009", "2007-10", "2009-03"),
    "calm": ("Calm: January 2013 to June 2015", "2013-01", "2015-06"),
    "mixed": ("Mixed: June 2020 to June 2021", "2020-06-30", "2021-06-29"),
    "latest": ("Latest: January to December 2026", FRESH_START, None),
}

# Heading phrase -> figure, the same guard as the other pages: a renamed heading fails the build.
FIGURE_AT = {
    "rolling gives back": "roll_or_sell",
    "one window cannot settle": "strikes",
    "balances time decay": "median_spline",
    "surface over strike and trigger": "median_surface",
    "In the crisis": "crisis",
    "In the calm period": "calm",
    "In the mixed period": "mixed",
    "In 2026": "latest",
    "Initial results show that reinvesting": "size",
}


@functools.lru_cache(maxsize=1)
def _spy_window():
    """SPY prices and implied volatility, read once per process rather than once per run."""
    return load_window("SPY")


@functools.lru_cache(maxsize=None)
def fresh_run(strike, trigger, start=None, end=None):
    """One hedge started from nothing on ``start``. ``trigger=None`` holds every put to expiry."""
    spot, iv = _spy_window()
    return sweep.run_config(floor=strike, monetise_drawdown=trigger, spot=spot.loc[start:end],
                            iv=iv.loc[start:end], quiet=True)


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


def fig_median_spline(scores):
    """The median score at each strike under the chosen trigger, with the P-spline through them."""
    med, fit = median_strikes(scores)
    xs = np.linspace(med.index.min(), med.index.max(), 200)
    fig = go.Figure()
    fig.add_hline(y=1.0, line=dict(color=theme.INK, width=1.0, dash="dash"),
                  annotation_text="SPY = 1.0", annotation_position="bottom right")
    fig.add_trace(go.Scatter(x=xs, y=np.asarray(fit.predict(xs), dtype=float), mode="lines",
                             name="Penalised B-spline",
                             line=dict(color=theme.CATEGORICAL[1], width=2.6),
                             hovertemplate="strike %{x:.3f}<br>fitted %{y:.3f}<extra></extra>"))
    fig.add_trace(go.Scatter(x=med.index, y=med.to_numpy(), mode="markers", name="Median score",
                             marker=dict(color=theme.INK, size=11),
                             hovertemplate="strike %{x:.3f}<br>median %{y:.3f}<extra></extra>"))
    # OPTIONAL LAYERS (2026-12-22, user): off until clicked in the legend. The y-axis is left to
    # rescale, because the best scores are several times the medians.
    at = scores[np.isclose(scores["monetise_drawdown"].fillna(-1), TRIGGER)]
    for kind in ("mixed", "calm", scoring.DRAWDOWN):
        grp = at[at["kind"] == kind]
        by = grp.groupby("floor")["score"].median()
        colour, n = gridfig.KIND_COLOUR[kind], grp["window"].nunique()
        fig.add_trace(go.Scatter(
            x=by.index, y=by.to_numpy(), mode="markers", visible="legendonly",
            name=f"Median, {kind} windows ({n})",
            marker=dict(color=colour, size=10, line=dict(color=colour, width=1.6),
                        symbol="circle" if kind == scoring.DRAWDOWN else "circle-open"),
            hovertemplate=f"{kind}<br>strike %{{x:.3f}}<br>median %{{y:.3f}}<extra></extra>"))
    for name, pick in (("Best window", "idxmax"), ("Worst window", "idxmin")):
        row = at.loc[getattr(at.groupby("floor")["score"], pick)()]
        fig.add_trace(go.Scatter(
            x=row["floor"], y=row["score"], mode="markers", visible="legendonly", name=name,
            customdata=row[["start", "kind"]].to_numpy(),
            # A short horizontal white line at each strike, like the end of an error bar.
            marker=dict(symbol="line-ew", size=26, color=theme.INK,
                        line=dict(color=theme.INK, width=2.6)),
            hovertemplate=(f"{name.lower()}<br>strike %{{x:.3f}}<br>score %{{y:.2f}}"
                           "<br>started %{customdata[0]} (%{customdata[1]})<extra></extra>")))
    gridfig._set_title(fig, "Median Score by Strike, with a Fitted Spline",
                       f"Trigger fixed at {TRIGGER:.0%}. Median of {scores['window'].nunique()} "
                       "one-year hedges, one started each month. Click a legend entry to add it.")
    fig.update_layout(xaxis_title="Strike as a Multiple of the SPY Price",
                      yaxis_title="Median Score (SPY = 1)", height=560, hovermode="closest")
    gridfig.apply_bottom_legend(fig, gap=0.18, margin_b=150)
    return gridfig._inline_theme(fig)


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


def _fresh_score(job):
    """Score one fresh hedge. Top level so worker processes can import it."""
    kind, strike, trigger, start, end = job
    spot, iv = _spy_window()
    seg = spot.loc[start:end]
    res = sweep.run_config(floor=strike, monetise_drawdown=trigger, spot=seg, iv=iv.loc[start:end],
                           quiet=True)
    return {"set": kind, "config": sweep.config_label(strike, trigger), "window": f"F {start}",
            "kind": scoring.window_kind(seg), "floor": strike, "monetise_drawdown": trigger,
            "blind_roll": trigger is None, "start": start, "end": end, **_stats(res["series"])}


def _scored(jobs, path):
    # Saved because each file is hundreds or thousands of short simulations; delete it to recompute.
    if not path.exists():
        with ProcessPoolExecutor(4) as pool:
            pd.DataFrame(pool.map(_fresh_score, jobs, chunksize=20)).to_csv(path, index=False)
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
    triggers = sorted(pd.read_csv(ext.EXT_DIR / "scores_random.csv")["monetise_drawdown"]
                      .dropna().unique())
    jobs = [("grid", k, t, *w) for k in ext.EXTENDED_GRID for t in (*triggers, None)
            for w in _starts("M", 252)]
    return _scored(jobs, FRESH_GRID)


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
    label = f"SPY + {STRIKE:.2f}x puts, {TRIGGER:.0%} trigger"
    scores = fresh_grid()
    figs = {}
    # TWO SEPARATE CRISIS FIGURES, because they answer two questions (2026-12-22). The first varies
    # only roll-or-sell at the chosen strike: why monetise. The second varies only the strike at the
    # chosen trigger: why the strike matters. Neither mixes the two.
    _, start, end = PERIODS["crisis"]
    sub = "Hedge started on the first day shown. Modelled put prices, no trading costs."
    # Every put takes its strike's colour from the shared orange-to-yellow ramp
    # (theme.put_strike_colour), so a strike looks the same here as in the appendices. A put rolled
    # at expiry shares that colour and is faded, which is also the appendices' convention.
    rolled, sold = "Rolled at expiry", f"Sold at an {TRIGGER:.0%} fall"
    by_config = gridfig.moneyness_styles([sweep.config_label(STRIKE, None),
                                          sweep.config_label(STRIKE, TRIGGER)])
    pairs = {
        "roll_or_sell": (f"Rolling or Selling a {STRIKE:.2f}x Put, 2007 to 2009",
                         {rolled: fresh_run(STRIKE, None, start, end),
                          sold: fresh_run(STRIKE, TRIGGER, start, end)},
                         dict(zip((rolled, sold), by_config.values()))),
        "strikes": (f"Four Strikes, Sold at an {TRIGGER:.0%} Fall, 2007 to 2009",
                    {f"{k:.2f}x strike": fresh_run(k, TRIGGER, start, end)
                     for k in COMPARED_STRIKES}, None),
    }
    for name, (title, runs, styles) in pairs.items():
        figs[name] = gridfig.fig_moneyness_stack(
            runs, spot.loc[start:end], title=title, reentry_iv=sweep.LADDER_REENTRY_IV,
            styles=styles)
        gridfig._set_title(figs[name], title, sub)
    # The grid of medians the surface is fitted to stays in Appendix C: it is the same data.
    figs["median_spline"] = fig_median_spline(scores)
    figs["median_surface"] = gridfig.fig_pooled_contour(
        *median_surface(scores), trial_count=int(scores["config"].nunique()),
        colourbar_title="Fitted<br>median score", title="Surface Fitted to the Median Score",
        subtitle="Height is the fitted median score of one-year hedges (SPY = 1.0).")
    for key, (title, start, end) in PERIODS.items():
        end = end or spot.index[-1]
        runs = {label: fresh_run(STRIKE, TRIGGER, start, end)}
        sub = "Hedge started on the first day shown. Modelled put prices, no trading costs."
        if key == "latest":
            sub += " Shaded: not used to choose the hedge."
        fig = gridfig.fig_moneyness_stack(runs, spot.loc[start:end], title=title,
                                          reentry_iv=sweep.LADDER_REENTRY_IV)
        if key == "latest":
            for row in (1, 2, 3):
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
    armed = grid[~grid["blind_roll"]]
    by_median = armed.groupby(["floor", "monetise_drawdown"])["score"].median()
    # The report FOLLOWS a hedge near the top of a flat grid; it does not claim the single best cell.
    # With monthly starts the top cell is 0.975x with a 20% trigger, 0.02 ahead, which is far inside
    # the noise of about 17 separate years. A gap past 0.03 stops the build so the text is reread.
    best = by_median.idxmax()
    if by_median.max() - by_median.loc[(STRIKE, TRIGGER)] > 0.03:
        raise ValueError(f"{(STRIKE, TRIGGER)} now trails {best} by more than 0.03")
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
    v["plateau_lo"], v["plateau_hi"] = (f"{f(at_trigger.loc[0.874:0.976]):.2f}" for f in (min, max))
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
    v["length_table"] = ext._md_table(
        ["Length", "Smaller Drawdown", "Score above SPY", "Median Change in Drawdown",
         "Median Change in Return"], rows)
    # The same hedge already running, whose cash flatters it: the reason everything here restarts.
    running = rolling_comparison(full, 252)
    v["running_dd_share"] = f"{(running['dd'] < running['spy_dd']).mean():.0%}"

    # ---- what the twenty random windows would have chosen, restarted ----
    windows = pd.read_csv(ext.EXT_DIR / "random_windows.csv")
    by_strike = fresh[fresh["set"] == "random"].groupby("floor")["score"]
    best = by_strike.median().idxmax()
    v["n_windows"] = str(len(windows))
    v["n_short"] = str(int((windows["window"].str.extract(r"\((\d+)d\)")[0].astype(int) <= 63).sum()))
    v["random85_wins"], v["random_best_wins"] = (
        str(int((by_strike.get_group(k) > 1).sum())) for k in (0.85, best))
    v["random_best_strike"] = f"{best:g}"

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
        v[f"{k}_ret"] = _pct(s["ret"], True)
        for i, (day, mult) in enumerate(sold, 1):
            v[f"{k}_sold{i}"], v[f"{k}_mult{i}"] = f"{day.day} {day:%B}", f"{mult:.1f}"
    v["y26_table"] = ext._md_table(["Strike", "Trigger", "Return", "Max Drawdown", "Score",
                                    "Hedge Sold, as a Multiple of Cost"], rows)

    # ---- rolling against selling, through the crisis ----
    _, start, end = PERIODS["crisis"]
    vol = lambda x: float(x.astype(float).pct_change().std() * np.sqrt(252))  # noqa: E731
    loss = lambda k, t: _pct(-_stats(fresh_run(k, t, start, end)["series"])["ret"])  # noqa: E731
    near = fresh_run(0.95, None, start, end)["series"]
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
    # Appendix D's one figure and its numbers come from its own builder, so the two pages cannot
    # disagree. Imported here because that module imports this one.
    import pipelines.put_hedging_v2_report as v2
    size, d_values = v2.excerpt()
    page = build_report(
        figures={**build_figures(), "size": size}, write_up=WRITE_UP, out_path=out_path, figure_at=FIGURE_AT,
        plotly_src="../assets/plotly.min.js", 
        # The 2026 comparisons in Appendix C are quoted here too, from the same runs.
        values={**ext.page_values(), **robustness_values(), **d_values},
        # Every heading level is a section: the periods are h3s and each carries its own chart.
        section_levels=(2, 3),
        # This page IS the top of the research, so its up-link goes to the project's front door.
        hub_href="../index.html", hub_label="Portfolio Manager",
        header_note=("Figures are fully interactive. Generated from {source_link} by "
                     "<code>python -m pipelines.put_hedging_report</code> on {built}."),
        footer_note=("Portfolio Manager. Put prices are modelled from historic implied "
                     "volatility, with no trading costs except in the results from Appendix D. The "
                     "hedge was chosen in-sample, and only the period after 18 September 2026 "
                     "played no part in the choice."))
    v2._append(page, v2._SIZE_SCRIPT)
    return page


def main():
    path = export_put_hedging_report()
    print(f"wrote {path} ({path.stat().st_size / 1024:.0f} KB)")
    return path


if __name__ == "__main__":
    main()
