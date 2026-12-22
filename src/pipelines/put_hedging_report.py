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

NOTHING HERE IS A NEW SELECTION. The strike and trigger are the robust choice the optimisation
study already made (0.85x, 8%), read on the twenty random windows. This module only illustrates it.

Run as a script:  ``python -m pipelines.put_hedging_report``  (about ten seconds)
"""

import functools
import re

import numpy as np
import pandas as pd

from portutils.strategies import scoring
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

# The robust choice from the optimisation study: the best MEDIAN score over the random windows.
STRIKE = 0.85
TRIGGER = ext.ROBUST_TRIGGER

# The last bar any configuration was scored on. Everything after it played no part in the choice,
# so it is the only out-of-sample evidence there is, and the latest chart shades it.
LAST_SCORED = "2026-09-18"
FRESH_START = "2026-01-02"

# ============================================================================
# THE FOUR PERIODS, one chart each. Crisis and calm are two of the study's six indicative
# windows. Mixed is one of its twenty random windows: of the one-year mixed ones, the window whose
# score for the chosen hedge sits closest to the overall median, so it is typical rather than
# flattering. Latest runs to the last cached bar (end None).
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
    "median score identifies": "median_grid",
    "In the crisis": "crisis",
    "In the calm period": "calm",
    "In the mixed period": "mixed",
    "In 2026": "latest",
}


@functools.lru_cache(maxsize=None)
def standing_run():
    """The chosen hedge over the full history, extended past the persisted sweep to the last
    cached bar. Cached so the figures and the tokens read one run."""
    spot, iv = load_window(sweep.UNDERLYING)
    return sweep.run_config(floor=STRIKE, monetise_drawdown=TRIGGER, spot=spot, iv=iv, quiet=True)


@functools.lru_cache(maxsize=None)
def rolled_run(strike):
    """The same budget at ``strike``, held to expiry and replaced, never sold early."""
    spot, iv = load_window(sweep.UNDERLYING)
    return sweep.run_config(floor=strike, monetise_drawdown=None, spot=spot, iv=iv, quiet=True)


def entry_volatility_legs(min_fall=0.05):
    """One row per put of the 0.85x roll held through a fall of more than ``min_fall``: implied vol
    at purchase, and the highest multiple of its premium the put reached. Read on the ROLL so the
    answer is about the purchase date alone, not about when the policy happened to sell."""
    run = rolled_run(STRIKE)
    spot, iv = load_window(sweep.UNDERLYING)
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
    full, spot = standing_run(), standing_run()["series"]["spot"]
    first, second = theme.CATEGORICAL[1], theme.CATEGORICAL[2]
    label = f"SPY + {STRIKE:.2f}x puts, {TRIGGER:.0%} trigger"
    scores = pd.read_csv(ext.EXT_DIR / "scores_random.csv")
    figs = {"median_grid": gridfig.fig_grid_heatmap(
        scores, trial_count=int(scores["config"].nunique()), aggfunc="median",
        title=f"Median Relative Score over {scores['window'].nunique()} Random Windows, "
              "by Strike and Trigger")}
    # Rolling against selling, through the crisis. The near strike shows how smooth a roll can be,
    # and the chosen strike shows why it cannot be left to expire.
    _, start, end = PERIODS["crisis"]
    runs = {"0.95x puts, rolled": sweep.slice_result(rolled_run(0.95), start, end),
            f"{STRIKE:.2f}x puts, rolled": sweep.slice_result(rolled_run(STRIKE), start, end),
            f"{STRIKE:.2f}x puts, sold at {TRIGGER:.0%}": sweep.slice_result(full, start, end)}
    title = "Rolling a Put against Selling It: October 2007 to March 2009"
    figs["roll_or_sell"] = gridfig.fig_moneyness_stack(
        runs, spot.loc[start:end], title=title, reentry_iv=sweep.LADDER_REENTRY_IV,
        colours=dict(zip(runs, (second, theme.CATEGORICAL[3], first))))
    gridfig._set_title(figs["roll_or_sell"], title,
                       "Rebased to the first day shown. Modelled put prices, no trading costs.")
    for key, (title, start, end) in PERIODS.items():
        end = end or full["series"].index[-1]
        cut = sweep.slice_result(full, start, end)
        runs, colours = {label: cut}, {label: first}
        sub = "Rebased to the first day shown. Modelled put prices, no trading costs."
        if key == "latest":
            # The same rules started fresh, beside the hedge already running: the start-date
            # dependence is the point of this chart.
            runs = {"Running since 2006": cut,
                    "Started 2 January 2026": ext._run_2026(sweep.UNDERLYING, STRIKE, TRIGGER)}
            colours = dict(zip(runs, (first, second)))
            sub += " Shaded: not used to choose the hedge."
        fig = gridfig.fig_moneyness_stack(runs, spot.loc[start:end], title=title, colours=colours,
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

    # ---- the period table ----
    rows = []
    spans = {**PERIODS, "full": ("Full history: 2006 to 2026", None, None)}
    for key, (title, start, end) in spans.items():
        s = _stats(full.loc[start:end])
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

    # ---- the random windows: how often each half of the score is won ----
    # Recomputed from the standing run rather than read from the scores table, so a window's
    # return and drawdown are measured exactly as the period table above measures them.
    windows = pd.read_csv(ext.EXT_DIR / "random_windows.csv")
    each = pd.DataFrame([_stats(full.loc[w.start:w.end]) for w in windows.itertuples()])
    v["n_windows"] = str(len(each))
    v["n_dd_smaller"] = str(int((each["dd"] < each["spy_dd"]).sum()))
    v["n_ret_higher"] = str(int((each["ret"] > each["spy_ret"]).sum()))
    v["n_score_better"] = str(int((each["score"] > 1).sum()))
    v["median_score"] = f"{each['score'].median():.2f}"
    v["median_ret_diff"] = f"{abs((each['ret'] - each['spy_ret']).median()) * 100:.1f}"
    v["median_dd_diff"] = f"{abs((each['dd'] - each['spy_dd']).median()) * 100:.1f}"

    # ---- how few days carry the long-run lead ----
    rel = _relative_log(full)
    lead = lambda k: float(np.exp(rel.sum() - rel.nlargest(k).sum()) - 1)  # noqa: E731
    v["lead_all"] = f"{lead(0):.0%}"
    v["lead_ex3_behind"] = f"{-lead(3):.0%}"
    v["best_days"] = ", ".join(f"{d.day} {d:%B %Y}" for d in sorted(rel.nlargest(3).index))
    v["days_table"] = ext._md_table(
        ["Best Days Removed", "Final Value Relative to SPY"],
        [["None" if k == 0 else str(k), _pct(lead(k), True)] for k in (0, 1, 3, 5, 10)])

    # ---- the same rules started on 2 January 2026, by trigger ----
    rows = []
    for trig in (0.06, 0.08, 0.10, 0.12):
        run = ext._run_2026(sweep.UNDERLYING, STRIKE, trig)
        s = _stats(run["series"])
        sold = ext.monetisations(run, sweep.UNDERLYING)
        rows.append([f"{trig:.0%}", _pct(s["ret"], True), _pct(s["dd"]), f"{s['score']:.2f}",
                     ", ".join(f"{d.day} {d:%B} at {m:.1f}×" for d, m in sold) or "Not sold"])
        k = f"fresh{int(round(trig * 100)):02d}"
        v.update({f"{k}_ret": _pct(s["ret"], True), f"{k}_dd": _pct(s["dd"]),
                  f"{k}_score": f"{s['score']:.2f}"})
        if sold:
            v[f"{k}_sold"] = f"{sold[-1][0].day} {sold[-1][0]:%B}"
            v[f"{k}_mult"] = f"{sold[-1][1]:.1f}"
    v["fresh_table"] = ext._md_table(["Trigger", "Return", "Max Drawdown", "Score",
                                      "Hedge Sold, as a Multiple of Cost"], rows)
    fresh = ext._run_2026(sweep.UNDERLYING, STRIKE, TRIGGER)["series"]
    # Three suspect implied-vol prints set the fresh hedge's running peak, so its drawdown is
    # also quoted without them, as the optimisation page does for every 2026 row.
    clean = fresh["equity"].astype(float).drop(pd.DatetimeIndex(ext.IV_ANOMALY_DAYS),
                                               errors="ignore")
    v["fresh_dd_clean"] = _pct(scoring.max_drawdown(clean))
    march = [m for d, m in ext.monetisations(standing_run(), sweep.UNDERLYING)
             if d.year == 2026 and d.month == 3]
    v["march_mult"] = f"{march[0]:.1f}"

    # ---- rolling against selling, through the crisis ----
    _, start, end = PERIODS["crisis"]
    vol = lambda s: float(s.astype(float).pct_change().std() * np.sqrt(252))  # noqa: E731
    near, same = rolled_run(0.95)["series"], rolled_run(STRIKE)["series"]
    v["roll_spy_vol"] = f"{vol(full['spot'].loc[start:end]):.0%}"
    v["roll95_vol"] = f"{vol(near['equity'].loc[start:end]):.0%}"
    v["roll95_loss"] = _pct(-_stats(near.loc[start:end])["ret"])
    v["roll95_full_ret"] = _pct(_stats(near)["ret"], True)
    v["roll85_loss"] = _pct(-_stats(same.loc[start:end])["ret"])
    v["sell85_loss"] = _pct(-_stats(full.loc[start:end])["ret"])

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
    seen = _stats(full.loc[LAST_SCORED:])
    v["unseen_spy"], v["unseen_ret"] = _pct(seen["spy_ret"], True), _pct(seen["ret"], True)
    v["unseen_fresh"] = _pct(_stats(fresh.loc[LAST_SCORED:])["ret"], True)
    return v


def export_put_hedging_report(out_path=OUT_PATH):
    """Render the report. Returns the path."""
    return build_report(
        figures=build_figures(), write_up=WRITE_UP, out_path=out_path, figure_at=FIGURE_AT,
        plotly_src="../assets/plotly.min.js", values=robustness_values(),
        # Every heading level is a section: the periods are h3s and each carries its own chart.
        section_levels=(2, 3),
        # This page IS the top of the research, so its up-link goes to the project's front door.
        hub_href="../index.html", hub_label="Portfolio Manager",
        header_note=("Figures are fully interactive. Generated from {source_link} by "
                     "<code>python -m pipelines.put_hedging_report</code> on {built}."),
        footer_note=("Portfolio Manager. Put prices are modelled from historic implied "
                     "volatility, with no trading costs. The hedge was chosen in-sample, and only "
                     "the period after 18 September 2026 played no part in the choice."))


def main():
    path = export_put_hedging_report()
    print(f"wrote {path} ({path.stat().st_size / 1024:.0f} KB)")
    return path


if __name__ == "__main__":
    main()
