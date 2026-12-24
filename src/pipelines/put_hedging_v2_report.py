"""
PUT HEDGING V2 — Appendix D of the put-hedging report, docs/put-hedging-v2/index.html (plan 13-06).

WHY A SEPARATE PAGE (2026-12-23)
--------------------------------
The user wants to see the V2 results as they would look once deployed. V2 has not passed an
out-of-sample test, so V1 stays the strategy of the main report. It is built by the same
``build_report`` as every other page, so it carries the same layout and theme.

PUBLISHED AS APPENDIX D (2026-12-24, user). The main report shows one figure and a paragraph from
here (``excerpt``) under its next steps, and links to this page for the rest. The per-rule panels
and trade tables are Appendix D.1.

NOTHING IS TESTED HERE
----------------------
The cases come from ``research/put_option_hedging/size_and_steps_comparison.py``. The one-year
windows are read from the CSV that script saved. Only the daily paths the charts need are run
again, with the same settings, because the CSV holds one row per run and no paths.

Run as a script:  ``python -m pipelines.put_hedging_v2_report``  (about a minute on four cores)
"""

from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from portutils.strategies.attribution import hedge_attribution
from portutils.strategies.blotter import cost_basis, positions, trade_log
from portutils.strategies.instruments.vol import SPIKE_SPEED
from portutils.strategies.ratchet import ratchet_put
from portutils.utils.config import PROJECT_ROOT
from portutils.viz import theme
from portutils.viz.legend_filters import FILTER_SCRIPT

import pipelines.option_grid_extension as ext
import pipelines.option_grid_figures as gridfig
import pipelines.option_grid_sweep as sweep
import pipelines.put_hedging_report as report
from pipelines.build_report import build_report
from pipelines.site_paths import RESEARCH_WRITEUPS
from research.put_option_hedging.size_and_steps_comparison import CASES, SIZES

WRITE_UP = RESEARCH_WRITEUPS / "put_hedging_v2_report.md"
OUT_PATH = PROJECT_ROOT / "docs" / "put-hedging-v2" / "index.html"
# The per-rule attribution panels and trade tables (2026-12-24, user): detail behind one section.
APPENDIX_WRITE_UP = RESEARCH_WRITEUPS / "put_hedging_v2_appendix.md"
APPENDIX_PATH = PROJECT_ROOT / "docs" / "put-hedging-v2-appendix" / "index.html"
OUT_DIR = PROJECT_ROOT / "data" / "outputs" / "put_hedge_v2"
WINDOWS_CSV = OUT_DIR / "size_and_steps.csv"
# One readable trade log per rule and period, saved beside the page that shows them.
BLOTTER_DIR = OUT_DIR / "blotter"

# The size every selling rule is compared at.
SIZE = 0.75
# The limits the user agreed on 2026-12-23, in points of return a year.
COST_LIMIT, NO_SALE_LIMIT = 2.0, 5.0
# Reader-facing names, and one fixed colour each, in the validated slot order after SPY's blue.
NAMES = {"V1, cash": "V1, proceeds in cash", "step down, SPY": "Step down, into SPY",
         "thirds, SPY": "Sell in thirds, into SPY", "all at 8%, SPY": "Sell all at 8%, into SPY",
         "all at 5%, SPY": "Sell all at 5%, into SPY"}
COLOUR = dict(zip(NAMES, theme.CATEGORICAL[1:6]))
# The lecture's rule, as taught and at modelled prices (strategies/ratchet.py). Kept apart from NAMES
# because it is a comparison, not a candidate: it is in no table of one-year periods.
GUILD, GUILD_PRICED = "Quant Guild rule", "Quant Guild rule, puts at modelled prices"
GUILD_COLOUR = {GUILD: theme.CATEGORICAL[6], GUILD_PRICED: theme.CATEGORICAL[7]}
# Shown when a path chart opens. The other two are one click away in the legend, so the chart opens
# on the comparison that matters instead of on six overlapping lines.
OPEN = ("V1, cash", "step down, SPY", "all at 8%, SPY")
# The one rule whose attribution areas are filled when a chart opens (2026-12-24, user). The
# others open on their total lines, and their areas are one click away.
SHADED = ("step down, SPY",)
# The crisis charts stop near the low, which hides what SPY bought on the way down went on to earn.
# The attribution therefore follows the same hedges, started the same day, to the end of 2010.
PERIODS = {"crisis": report.PERIODS["crisis"][1:],
           "recovery": (report.PERIODS["crisis"][1], "2010-12"), "latest": report.PERIODS["latest"][1:],
           # The Quant Guild chart's own dates: bought on the peak before the 2022 fall.
           "y2022": ("2022-01-03", None), "full": (None, None)}

FIGURE_AT = {"three quarters of the size": "size",
             "protects best against the worst falls": "windows",
             "through the 2007 to 2009 crisis": "crisis",
             "Value and return attribution of each rule": "attribution",
             "Effective cost basis of each rule, October 2007": "basis",
             "Value and return attribution from the low": "attribution-low",
             "Effective cost basis from the low": "basis-low",
             "Value and return attribution from January 2022": "attribution-2022",
             "Effective cost basis from January 2022": "basis-2022",
             "ends behind SPY over twenty years": "relative",
             "In 2026": "latest"}
APPENDIX_FIGURE_AT = {"Return attribution rule by rule": "attribution-by-rule"}


# ============================================================================
# DATA
# ============================================================================
def path(args):
    """One rule over one period: its daily path, its early sales, and where the premium went."""
    rule, period = args
    start, end = PERIODS[period]
    spot, iv = report._spy_window()
    res = sweep.run_config(floor=report.STRIKE, spot=spot.loc[start:end], iv=iv.loc[start:end],
                           quiet=True, fund_premium=True, spike_speed=SPIKE_SPEED,
                           half_spread=0.02, **CASES[(rule, SIZE)])
    s, blot, events = res["series"], res["blotter"], res["rule"].events_frame()
    puts = blot[blot["symbol"] != "SPY"]
    early = events[(events["action"] == "close") & events["reason"].isin(["monetise", "step"])]
    # A step down swaps one put for a cheaper one, so its purchase is netted off what it raised.
    swaps = events[(events["action"] == "open") & (events["reason"] == "step")]["symbol"]
    paid = puts[(puts["side"] > 0) & ~puts["symbol"].isin(swaps)]["notional"].sum()
    got = -puts[(puts["side"] < 0) | puts["symbol"].isin(swaps)]["notional"].sum()
    # ``series`` and ``blotter`` are the shape every shared figure and read-out takes.
    return {"rule": rule, "period": period, "series": s, "blotter": blot,
            "sales": early.groupby("ts")["multiple"].first(), "won_back": got / paid,
            **report._stats(s)}


def paths():
    jobs = [(r, p) for r in NAMES for p in PERIODS]
    with ProcessPoolExecutor(4) as pool:
        return {(o["rule"], o["period"]): o for o in pool.map(path, jobs)}


def guild(period, priced=False):
    """The Quant Guild rule over one of PERIODS, in the shape ``path`` returns."""
    spot, iv = report._spy_window()
    start, end = PERIODS[period]
    res = ratchet_put(spot.loc[start:end], iv.loc[start:end], sweep.UNDERLYING, priced=priced,
                      rate=sweep.RATE, div_yield=sweep.DIV_YIELD)
    return {**res, **report._stats(res["series"])}


def window_table():
    """The saved one-year windows, with cost and drawdown saved in points."""
    d = pd.read_csv(WINDOWS_CSV, low_memory=False)
    d = d[d["period"] == "window"].copy()
    # Parsed after the filter: the named periods in the same file give months, not days.
    d["start"] = pd.to_datetime(d["start"])
    d["cost"], d["saved"] = (d["spy_ret"] - d["ret"]) * 100, (d["spy_dd"] - d["dd"]) * 100
    return d


def measures(d):
    return pd.Series({"cost": d["cost"].median(),
                      "no_sale": d.loc[~d["sold"].astype(bool), "cost"].median(),
                      "n_no_sale": (~d["sold"].astype(bool)).sum(), "saved": d["saved"].median(),
                      "bad": d["dd"].quantile(.9) * 100, "premium": d["premium"].mean() * 100})


# ============================================================================
# FIGURES
# ============================================================================
def _finish(fig, title, sub, height, bottom=False):
    fig.update_layout(height=height, hovermode="closest")
    gridfig._set_title(fig, title, sub)
    if bottom:
        gridfig.apply_bottom_legend(fig, gap=0.16, margin_b=140)
    else:
        theme.apply_side_legend(fig)
    return gridfig._inline_theme(fig)


# Marker diameter in pixels for each size. Plotly caps a legend's markers at 16 pixels, so the
# largest stays there and the size row under the chart shows all three at their true scale.
MARKER = dict(zip(SIZES, (7, 11, 16)))

# Plotly can tie a trace to one legend entry only, and each rule's line already belongs to its rule.
# So the size row holds three empty traces, and this reads which of them are on: a size switched off
# drops that point from every rule's line. It listens to the restyle Plotly makes on a legend click.
# Trade blotters are wider than the text column, so they break out of it as the figures do.
_BLOTTER_CSS = """
<style>
  details { margin: .75rem 0; }
  details summary { cursor: pointer; }
  details .table-wrap { width: min(94vw, 1180px); margin-left: calc(50% - min(47vw, 590px)); }
</style>"""

_SIZE_SCRIPT = """
<script>
window.addEventListener("load", function () {
  var gd = document.getElementById("fig-size");
  if (!gd || !gd.on) return;
  // On a phone the size row wraps onto a second line, so the rules below it start lower.
  if (window.innerWidth < 700) {
    var h = gd._fullLayout.height + 45, b = gd._fullLayout.margin.b + 45;
    gd.parentElement.style.height = h + "px";
    Plotly.relayout(gd, {"height": h, "margin.b": b, "legend.y": -0.32});
  }
  var full = gd.data.map(function (t) { return t.meta === "rule" ? Array.from(t.x) : null; });
  var last = "111";
  gd.on("plotly_restyle", function () {
    var on = gd.data.filter(function (t) { return t.meta === "size"; })
                    .map(function (t) { return t.visible !== "legendonly"; });
    var now = on.map(Number).join("");
    // Our own restyle below fires this event again: stop once nothing has changed.
    if (now === last) return;
    last = now;
    var xs = [], which = [];
    full.forEach(function (x, i) {
      if (!x) return;
      which.push(i);
      xs.push(x.map(function (v, k) { return on[k] ? v : null; }));
    });
    Plotly.restyle(gd, {x: xs}, which);
  });
});
</script>"""


def fig_size(table, spy_bad):
    """Cost against protection: one line per rule, one point per size."""
    fig = go.Figure()
    # The region both axes want is bottom left. The limit is a line, not a verdict on any rule.
    fig.add_vline(x=COST_LIMIT, line=dict(color=theme.INK, width=1.2, dash="dash"),
                  annotation_text="Cost limit", annotation_position="top right")
    fig.add_trace(go.Scatter(x=[0], y=[spy_bad], mode="markers+text", name="SPY only",
                             text=["SPY"], textposition="middle right",
                             marker=dict(color=theme.CATEGORICAL[0], size=13),
                             hovertemplate="SPY only<br>bad drawdown %{y:.1f}%<extra></extra>"))
    for rule, name in NAMES.items():
        t = table.loc[rule].loc[list(SIZES)]
        fig.add_trace(go.Scatter(
            x=t["cost"].tolist(), y=t["bad"].tolist(), name=name,
            # A hidden size leaves a gap in the data, and the line then joins the sizes still shown.
            mode="lines+markers", connectgaps=True, meta="rule",
            line=dict(color=COLOUR[rule], width=2),
            # Bigger marker, bigger hedge.
            marker=dict(size=[MARKER[s] for s in SIZES], color=COLOUR[rule], opacity=1,
                        line=dict(color="#111", width=1)),
            customdata=np.column_stack([[f"{s:.0%}" for s in SIZES], t["no_sale"], t["saved"]]),
            hovertemplate="<b>" + name + "</b>, %{customdata[0]} size<br>median cost %{x:.1f} points"
                          "<br>bad drawdown %{y:.1f}%<br>cost with no sale %{customdata[1]:.1f} points"
                          "<br>median drawdown saved %{customdata[2]:.1f} points<extra></extra>"))
    for s in SIZES:
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", name=f"{s:.0%}", meta="size",
                                 legend="legend2", hoverinfo="skip",
                                 marker=dict(size=MARKER[s], color="#9aa4b0")))
    fig.update_xaxes(title_text="Median Cost (Points of Return a Year)", range=[-0.1, 2.8])
    # Fixed, so the chart does not jump when a rule or a size is switched off.
    fig.update_yaxes(title_text="Bad Drawdown (%), Exceeded in One Period in Ten",
                     range=[18, 33.2])
    _finish(fig, "Cost and Protection by Rule and Size",
            "Marker size is the hedge size, as a share of V1's budget. Lower and further left is "
            "better.", 640, bottom=True)
    # Two rows under the chart: sizes first, then the rules. Click an entry in either to hide it.
    fig.update_layout(
        legend2=dict(orientation="h", x=0, xanchor="left", y=-0.17, yanchor="top",
                     title=dict(text="Hedge Size  ", side="left"), font=dict(color=theme.INK),
                     bgcolor="rgba(0,0,0,0)", itemdoubleclick=False),
        legend=dict(y=-0.25), margin=dict(b=170))
    return fig


def fig_windows(d):
    """Drawdown saved in every one-year window, by its start: which periods carry the result."""
    fig = go.Figure()
    fig.add_hline(y=0, line=dict(color=theme.INK, width=1.0, dash="dash"))
    for rule, name in NAMES.items():
        w = d[(d["rule"] == rule) & (d["size"] == SIZE)].sort_values("start")
        fig.add_trace(go.Scatter(
            x=w["start"], y=w["saved"], name=name, mode="lines+markers",
            visible=True if rule in OPEN[:2] else "legendonly",
            line=dict(color=COLOUR[rule], width=1.6), marker=dict(size=4),
            customdata=np.column_stack([w["cost"], w["spy_dd"] * 100]),
            hovertemplate="<b>" + name + "</b><br>year from %{x|%b %Y}<br>saved %{y:.1f} points"
                          "<br>SPY drawdown %{customdata[1]:.1f}%<br>cost %{customdata[0]:.1f} points"
                          "<extra></extra>"))
    fig.update_xaxes(title_text="Start of the One-Year Period")
    fig.update_yaxes(title_text="Drawdown Saved against SPY (Points)")
    return _finish(fig, "Drawdown Saved in Each One-Year Period",
                   f"{SIZE:.0%} size. Below zero, the hedged portfolio fell further than SPY.",
                   560, bottom=True)


def by_name(runs, period, rules=NAMES):
    """``{reader-facing name: run}`` for one period, the shape the shared figures take."""
    return {NAMES[r]: runs[(r, period)] for r in rules}


def fig_paths(runs, period, title):
    """The site's own stacked figure, with the holdings panel this rule set needs."""
    res = by_name(runs, period)
    styles = {NAMES[r]: dict(colour=COLOUR[r], opacity=1.0, dash="solid") for r in NAMES}
    spot = next(iter(res.values()))["series"]["spot"]
    fig = gridfig.fig_moneyness_stack(res, spot, title=title, styles=styles, positions=True,
                                      reentry_iv=sweep.LADDER_REENTRY_IV)
    opened = {NAMES[r] for r in OPEN}
    for tr in fig.data:
        if tr.legendgroup in res:
            # Three rules open and two a click away, so the chart does not start with 80 markers.
            tr.visible = True if tr.legendgroup in opened else "legendonly"
            # V1 is wider, so it still shows where "sell all at 8%" lies on top of it.
            if tr.legendgroup == NAMES["V1, cash"] and tr.mode != "markers" and tr.line.width < 4:
                tr.line.width = 3.4
    # The stack's own sub-line says fills carry no bid/ask, which is not true of these runs.
    gridfig._set_title(fig, title, f"{SIZE:.0%} size. IN-SAMPLE. Rebased to the first day. Colour = "
                       "selling rule, shape = trade. Modelled put prices with a 2% spread. In the "
                       "hovers, a point is 1% of the starting value.")
    return fig


def fig_relative(runs):
    """Each rule's wealth over SPY's since 2006: when it gained on SPY and when it bled."""
    fig = go.Figure()
    fig.add_hline(y=1, line=dict(color=theme.CATEGORICAL[0], width=2),
                  annotation_text="SPY", annotation_position="bottom right")
    for rule, name in NAMES.items():
        f = runs[(rule, "full")]["series"].astype({"equity": float, "spot": float})
        rel = (f["equity"] / f["equity"].iloc[0]) / (f["spot"] / f["spot"].iloc[0])
        fig.add_trace(go.Scatter(x=rel.index, y=rel, name=name,
                                 line=dict(color=COLOUR[rule], width=1.8),
                                 hovertemplate="%{x|%d %b %Y}<br>" + name
                                               + " %{y:.2f} times SPY<extra></extra>"))
    fig.update_yaxes(title_text="Value Relative to SPY (SPY = 1)")
    return _finish(fig, "Long-Run Value Relative to SPY, 2006 to 2026",
                   f"{SIZE:.0%} size, one hedge started in January 2006 and never restarted.", 560,
                   bottom=True)


# ============================================================================
# VALUES
# ============================================================================
def blotter_table(log):
    """``trade_log`` as a published table: the trigger, the trade, and what is held after it."""
    number = lambda x, f: "" if pd.isna(x) else format(x, f)  # noqa: E731
    return ext._md_table(
        ["Date", "Trade", "SPY Drawdown", "Put Value over Cost", "Implied Volatility",
         "Puts Sold (Number × Strike at Price)", "Puts Bought", "Puts Held After",
         "SPY Units Traded", "SPY Units Held After"],
        [[f"{x.date:%d %b %Y}", x.event.capitalize(), number(x.drawdown, ".1%"),
          number(x.multiple, ".2f"), number(x.iv, ".1%"), x.options_sold.replace(" x ", " × "),
          x.options_bought.replace(" x ", " × "), f"{x.contracts_held:.2f}",
          f"{x.units_traded:+.3f}".replace("-", "−"), f"{x.units_held:.3f}"]
         for x in log.itertuples()])


def basis_table(cases, low):
    """Cost basis, units and return on two days: the low of SPY, and the last day."""
    rows = []
    for name, r in cases.items():
        c = cost_basis(r["series"], r["blotter"], sweep.UNDERLYING)
        equity = r["series"]["equity"].astype(float)
        rows.append([name] + [x for day in (low, c.index[-1]) for x in (
            f"{c.basis[day]:.0f}", f"{c.units[day]:.2f}",
            report._pct(equity[day] / equity.iloc[0] - 1, True))] + [report._pct(r["dd"])])
    spy = next(iter(cases.values()))["series"]["spot"].astype(float)
    rows.append(["SPY only"] + [x for day in (low, spy.index[-1]) for x in (
        f"{spy.iloc[0]:.0f}", "1.00", report._pct(spy[day] / spy.iloc[0] - 1, True))]
        + [report._pct(next(iter(cases.values()))["spy_dd"])])
    day = lambda x: f"{x.day} {x:%b %Y}"  # noqa: E731
    a, b = day(low), day(spy.index[-1])
    return ext._md_table(["Rule", f"Effective Cost Basis, {a}", "Units", "Return", f"Effective Cost Basis, {b}", "Units",
                          "Return", "Maximum Drawdown"], rows)


def recovery_table(cases, low):
    """What each rule did from the low of SPY, holding what it held by then."""
    rows, out = [], {}
    spot = next(iter(cases.values()))["series"]["spot"].astype(float)
    spy = pd.DataFrame({"equity": spot, "spot": spot})
    for name, r in {**cases, "SPY only": None}.items():
        equity = (spy if r is None else r["series"])["equity"].astype(float)
        # Half of the loss since the start, measured at the low, had been won back.
        half = (equity.iloc[0] + equity[low]) / 2
        back = equity.loc[low:][equity.loc[low:] >= half]
        gain, share = equity.iloc[-1] / equity[low] - 1, (
            (equity.iloc[-1] - equity[low]) / (equity.iloc[0] - equity[low]))
        out[name] = {"gain": gain, "share": share, "half": back.index[0] if len(back) else None}
        if r is None:
            parts = ["1.00", "", points_text(gain * 100), ""]
        else:
            held = positions(r["blotter"], sweep.UNDERLYING, index=equity.index).loc[low]
            a = hedge_attribution(r["series"], r["blotter"], sweep.UNDERLYING, low).iloc[-1]
            parts = [f"{held['units']:.2f}", f"{held['contracts']:.2f}",
                     points_text(a["underlying"]), points_text(a["options"])]
        day = out[name]["half"]
        rows.append([name] + parts + [report._pct(gain, True), f"{share:.0%}",
                                      "Not by then" if day is None else f"{day.day} {day:%b %Y}"])
    return ext._md_table(
        ["Rule", "SPY Units at the Low", "Puts at the Low", "Return from SPY", "Return from Puts",
         "Total Return", "Share of the Loss Recovered", "Half Recovered By"], rows), out


def points_text(x):
    return f"{x:+.1f}".replace("-", "−")


def values(runs, d, table):
    pct = report._pct
    v = {"last_day": report._last_day(), "spy_bad": f"{d['spy_dd'].quantile(.9) * 100:.1f}%"}
    t = table.xs(SIZE, level="size")
    key = {"V1, cash": "v1", "step down, SPY": "down", "thirds, SPY": "thirds",
           "all at 8%, SPY": "all8", "all at 5%, SPY": "all5"}
    for rule, k in key.items():
        v.update({f"{k}_{c}": f"{t.loc[rule, c]:.1f}" for c in t.columns})
        v[f"{k}_n_no_sale"] = f"{t.loc[rule, 'n_no_sale']:.0f}"
        for p in PERIODS:
            r = runs[(rule, p)]
            v[f"{k}_{p}_ret"], v[f"{k}_{p}_dd"] = pct(r["ret"], True), pct(r["dd"])
            v[f"spy_{p}_ret"], v[f"spy_{p}_dd"] = pct(r["spy_ret"], True), pct(r["spy_dd"])
        full = runs[(rule, "full")]
        v[f"{k}_sales"], v[f"{k}_mult"] = str(len(full["sales"])), f"{full['sales'].median():.1f}"
        v[f"{k}_back"] = f"{full['won_back']:.0%}"
        long = runs[(rule, "recovery")]
        a = hedge_attribution(long["series"], long["blotter"], sweep.UNDERLYING)
        # One run read on two dates: the end of the crisis window, and the end of the recovery.
        for tag, row in (("attr", a.loc[:PERIODS["crisis"][1]].iloc[-1]), ("rec", a.iloc[-1])):
            for c in a.columns:
                v[f"{k}_{tag}_{c}"] = f"{row[c]:+.1f}".replace("-", "−")
            # The first day's SPY, the same under every rule, quoted in the text as a loss.
            v[f"held_{tag}"] = f"{-row['start_units']:.1f}"
        v[f"{k}_blotter"] = blotter_table(trade_log(long["series"], long["blotter"],
                                                    sweep.UNDERLYING))
        crisis = runs[(rule, "crisis")]
        v[f"{k}_units"] = f"{positions(crisis['blotter'], sweep.UNDERLYING)['units'].iloc[-1]:.2f}"
    rows = []
    for size in SIZES:
        r = table.loc[("V1, cash", size)]
        rows.append([f"{size:.0%}", f"{r['cost']:.1f}", f"{r['no_sale']:.1f}",
                     f"{r['saved']:.1f}", f"{r['bad']:.1f}%"])
    r = table.loc[("V1, 5% yearly cap", 1.0)]
    rows.append(["5% yearly cap", f"{r['cost']:.1f}", f"{r['no_sale']:.1f}", f"{r['saved']:.1f}",
                 f"{r['bad']:.1f}%"])
    v["size_table"] = ext._md_table(["Size", "Median Cost", "Median Cost with No Sale",
                                     "Median Drawdown Saved", "Bad Drawdown"], rows)
    v["rule_table"] = ext._md_table(
        ["Rule", "Median Cost", "Median Cost with No Sale", "Bad Drawdown", "2007 to 2009 Drawdown",
         "2006 to 2026 Return"],
        [[NAMES[r], v[f"{k}_cost"], v[f"{k}_no_sale"], v[f"{k}_bad"] + "%", v[f"{k}_crisis_dd"],
          v[f"{k}_full_ret"]] for r, k in key.items()]
        + [["SPY only", "", "", v["spy_bad"], v["spy_crisis_dd"], v["spy_full_ret"]]])
    v["why_table"] = ext._md_table(
        ["Rule", "Early Sales", "Median Value at Sale, as a Multiple of Cost",
         "Share of Premium Won Back"],
        [[NAMES[r], v[f"{k}_sales"], v[f"{k}_mult"] + "×", v[f"{k}_back"]] for r, k in key.items()])
    split = ("traded_units", "options", "total")
    v["attribution_table"] = ext._md_table(
        ["Rule", "SPY Bought and Sold, to March 2009", "Puts", "Total Return",
         "SPY Bought and Sold, to December 2010", "Puts", "Total Return"],
        [[NAMES[r]] + [v[f"{k}_{tag}_{c}"] for tag in ("attr", "rec") for c in split]
         for r, k in key.items()])
    low = runs[("V1, cash", "recovery")]["series"]["spot"].astype(float).idxmin()
    v["low_day"] = f"{low.day} {low:%B %Y}"
    # ---- cost basis, and the lecture's rule beside ours ----
    crisis = {NAMES[r]: runs[(r, "recovery")] for r in key} | {GUILD: runs[(GUILD, "recovery")]}
    v["basis_table"] = basis_table(crisis, low)
    v["recovery_table"], back = recovery_table(crisis, low)
    for name, k in {**{NAMES[r]: k for r, k in key.items()}, "SPY only": "spy"}.items():
        v[f"{k}_low_gain"] = report._pct(back[name]["gain"], True)
        v[f"{k}_low_share"] = f"{back[name]['share']:.0%}"
    since = {NAMES[r]: runs[(r, "y2022")] for r in key} | {
        g: runs[(g, "y2022")] for g in (GUILD, GUILD_PRICED)}
    spot22 = runs[(GUILD, "y2022")]["series"]["spot"].astype(float)
    low22 = spot22.loc[:"2022-12"].idxmin()
    v["low_day_2022"], v["spy_fall_2022"] = f"{low22.day} {low22:%B %Y}", report._pct(
        1 - spot22[low22] / spot22.iloc[0])
    v["basis_table_2022"] = basis_table(since, low22)
    names = {**{NAMES[r]: k for r, k in key.items()}, GUILD: "guild", GUILD_PRICED: "guildp"}
    for name, r in since.items():
        k, puts = names[name], r["blotter"][r["blotter"]["symbol"] != sweep.UNDERLYING]
        c = cost_basis(r["series"], r["blotter"], sweep.UNDERLYING)
        v[f"{k}_y2022_ret"] = report._pct(r["ret"], True)
        v[f"{k}_basis22_low"], v[f"{k}_basis22_end"] = (f"{c.basis[low22]:.0f}", f"{c.basis.iloc[-1]:.0f}")
        v[f"{k}_units22_low"], v[f"{k}_units22_end"] = (f"{c.units[low22]:.2f}", f"{c.units.iloc[-1]:.2f}")
        # Net cash from puts, in points of starting value: the fall itself, then everything since.
        after = puts["ts"] >= "2023"
        for tag, rows in (("in22", puts[~after]), ("since", puts[after])):
            v[f"{k}_putcash_{tag}"] = (f"{-rows['notional'].sum() / spot22.iloc[0] * 100:+.1f}"
                                       .replace("-", "−"))
        v[f"{k}_blotter22"] = blotter_table(trade_log(r["series"], r["blotter"], sweep.UNDERLYING))
    # The lecture's own total, which leaves the withheld cash out.
    taught = runs[(GUILD, "y2022")]
    c = cost_basis(taught["series"], taught["blotter"], sweep.UNDERLYING)
    v["guild_own_ret"] = report._pct(c.units.iloc[-1] * spot22.iloc[-1] / spot22.iloc[0] - 1, True)
    v["guild_own_basis"] = f"{spot22.iloc[0] / c.units.iloc[-1]:.0f}"
    first_put = runs[(GUILD_PRICED, "y2022")]["blotter"].iloc[1]
    v["guild_put_price"] = f"{first_put['price'] / spot22.iloc[0]:.1%}"
    crisis_basis = cost_basis(*(runs[("step down, SPY", "recovery")][x] for x in ("series", "blotter")),
                              sweep.UNDERLYING)
    v["down_basis07_min"] = f"{crisis_basis.basis.min():.0f}"
    v["v1_units07"] = f"{positions(runs[('V1, cash', 'recovery')]['blotter'], sweep.UNDERLYING)['units'].iloc[-1]:.3f}"
    v["down_units07_max"] = f"{crisis_basis.units.max():.2f}"
    v["v1_basis07_start"] = f"{runs[('V1, cash', 'recovery')]['series']['spot'].iloc[0]:.0f}"
    down22 = since[NAMES["step down, SPY"]]
    v["down_basis22_min"] = f"{cost_basis(down22['series'], down22['blotter'], sweep.UNDERLYING).basis.min():.0f}"
    # Quoted in sentences that already say which way the money went.
    for k in ("down", "v1"):
        v[f"{k}_putcash_since_abs"] = v[f"{k}_putcash_since"].lstrip("+−")
    # Which windows carry the step-down rule's better worst case.
    wide = d[d["size"] == SIZE].pivot_table(index="start", columns="rule", values="dd") * 100
    gap = wide["V1, cash"] - wide["step down, SPY"]
    v["down_better"], v["down_worse"] = str(int((gap > 1).sum())), str(int((gap < -1).sum()))
    big = gap[gap > 5]
    v["down_big"] = str(len(big))
    v["down_big_years"] = ", ".join(f"{y} ({n})" for y, n in big.index.year.value_counts()
                                    .sort_index().items())
    return v


def build(show_values=False):
    runs, d = paths(), window_table()
    for name, period, priced in ((GUILD, "recovery", False), (GUILD, "y2022", False),
                                 (GUILD_PRICED, "y2022", True)):
        runs[(name, period)] = guild(period, priced)
    table = d.groupby(["rule", "size"]).apply(measures, include_groups=False)
    v = values(runs, d, table)
    if show_values:
        for k, x in v.items():
            print(k, "=", x)
        return None
    BLOTTER_DIR.mkdir(parents=True, exist_ok=True)
    for (rule, period), run in runs.items():
        name = NAMES.get(rule, rule).lower().replace("%", "pct").replace(",", "").replace(" ", "_")
        trade_log(run["series"], run["blotter"], sweep.UNDERLYING).to_csv(
            BLOTTER_DIR / f"{period}_{name}.csv", index=False)
    colours = {NAMES[r]: COLOUR[r] for r in NAMES}
    sub = (f"{SIZE:.0%} size. IN-SAMPLE. Colour = selling rule. Areas: stronger = SPY, lighter = "
           "puts, solid = realised, hatched = unrealised. Lines: solid = realised total, dashed = "
           "realised + unrealised. "
           "START"
           f"Dashed upright: the low of SPY, {v['low_day']}.")
    # What a point is worth in the dollars the trade hovers quote.
    worth = lambda r: (f"A point is 1% of the starting value of "  # noqa: E731
                       f"${r['series']['equity'].iloc[0]:.2f}, the price of one unit of SPY. ")
    raw_sub = sub
    sub = raw_sub.replace("START", worth(runs[("V1, cash", "recovery")]))
    shaded = [NAMES[r] for r in SHADED]
    split = gridfig.fig_equity_and_attribution(
        by_name(runs, "recovery"), colours, sweep.UNDERLYING, opened=[NAMES[r] for r in OPEN[:2]],
        shaded=shaded, title="Value and Return Attribution, October 2007 to December 2010", sub=sub)
    # The lecture's rule sits beside ours on its own dates, and one click away in the crisis.
    start = [NAMES[r] for r in OPEN[:2]]
    colours |= GUILD_COLOUR
    crisis = by_name(runs, "recovery") | {GUILD: runs[(GUILD, "recovery")]}
    since = by_name(runs, "y2022") | {g: runs[(g, "y2022")] for g in (GUILD, GUILD_PRICED)}
    size = f"{SIZE:.0%} size. IN-SAMPLE. "
    basis_sub = (size + "Effective cost basis = (starting capital less cash in hand) / SPY units held, with "
                 "open puts counted as nothing. Starting capital is one unit of SPY. ")
    basis = gridfig.fig_cost_basis(
        crisis, colours, sweep.UNDERLYING, opened=start,
        title="Effective Cost Basis of SPY, October 2007 to December 2010",
        sub=basis_sub + f"Dashed upright: the low of SPY, {v['low_day']}.")
    # The same runs from the low on, so that the pace of each recovery can be read directly.
    low = pd.Timestamp(v["low_day"])
    from_low = gridfig.fig_equity_and_attribution(
        crisis, colours, sweep.UNDERLYING, opened=start, start=low,
        shaded=shaded, title="Value and Return Attribution, March 2009 to December 2010",
        sub=raw_sub.split("START")[0] + f"Counted from the low of SPY, {v['low_day']}, with each "
            "rule holding what it held by then. A point is 1% of each portfolio's value that day.")
    basis_low = gridfig.fig_cost_basis(
        crisis, colours, sweep.UNDERLYING, opened=start, start=low,
        title="Effective Cost Basis of SPY, March 2009 to December 2010",
        sub=basis_sub + "The basis still counts from October 2007. Value counts from the low.")
    basis22 = gridfig.fig_cost_basis(
        since, colours, sweep.UNDERLYING, opened=start + [GUILD],
        title="Effective Cost Basis of SPY, January 2022 to December 2026",
        sub=basis_sub + f"Dashed upright: the low of 2022, {v['low_day_2022']}.")
    split22 = gridfig.fig_equity_and_attribution(
        since, colours, sweep.UNDERLYING, opened=start + [GUILD],
        shaded=shaded, title="Value and Return Attribution, January 2022 to December 2026",
        sub=raw_sub.replace("START", worth(runs[("V1, cash", "y2022")])).replace(
            f"the low of SPY, {v['low_day']}", f"the low of 2022, {v['low_day_2022']}"))
    for fig in (basis22, split22):
        fig.add_vline(x=pd.Timestamp(v["low_day_2022"]), row="all", col=1,
                      line=dict(color=theme.INK, width=1.2, dash="dash"))
    by_rule = gridfig.fig_hedge_attribution(
        by_name(runs, "recovery"), colours, sweep.UNDERLYING,
        title="Return Attribution by Rule, October 2007 to December 2010", sub=sub)
    for fig in (split, by_rule, basis):
        fig.add_vline(x=pd.Timestamp(v["low_day"]), row="all", col=1,
                      line=dict(color=theme.INK, width=1.2, dash="dash"))
    figures = {"size": fig_size(table, d["spy_dd"].quantile(.9) * 100), "windows": fig_windows(d),
               "crisis": fig_paths(runs, "crisis", "Selling Rules, October 2007 to March 2009"),
               "attribution": split, "basis": basis, "attribution-low": from_low,
               "basis-low": basis_low, "attribution-2022": split22,
               "basis-2022": basis22,
               "relative": fig_relative(runs),
               "latest": fig_paths(runs, "latest", "Selling Rules, January to December 2026")}
    shared = dict(
        values=v, plotly_src="../assets/plotly.min.js", section_levels=(2, 3),
        header_note=("Figures are fully interactive. Generated from "
                     "{source_link} by <code>python -m pipelines.put_hedging_v2_report</code> on "
                     "{built}."),
        footer_note=("Portfolio Manager. Put prices are modelled from historic implied volatility, "
                     "with an assumed 2% spread on puts and no cost on SPY trades. All results are "
                     "in-sample."))
    out = build_report(
        figures=figures, write_up=WRITE_UP, out_path=OUT_PATH, figure_at=FIGURE_AT,
        appendix="Appendix D", hub_href="../put-hedging/index.html", hub_label="Hedging an equity portfolio with put options",
        **shared)
    extra = build_report(
        figures={"attribution-by-rule": by_rule}, write_up=APPENDIX_WRITE_UP,
        out_path=APPENDIX_PATH, figure_at=APPENDIX_FIGURE_AT, appendix="Appendix D.1",
        hub_href="../put-hedging-v2/index.html",
        hub_label="Appendix D, Making the put hedge affordable",
        **shared)
    # The clickable size row belongs to this page's chart alone, so it is added here rather than to
    # the builder every page shares.
    _append(out, _SIZE_SCRIPT + FILTER_SCRIPT)
    _append(extra, _BLOTTER_CSS + FILTER_SCRIPT)
    return out


def excerpt():
    """The one figure and the few numbers the main report quotes from this page."""
    d = window_table()
    table = d.groupby(["rule", "size"]).apply(measures, include_groups=False)
    key = {"V1, cash": "v1", "step down, SPY": "down", "all at 8%, SPY": "all8"}
    jobs = [(r, p) for r in key for p in ("crisis", "full")]
    with ProcessPoolExecutor(4) as pool:
        runs = list(pool.map(path, jobs))
    v = {"d_n": str(d["start"].nunique())}
    for o in runs:
        k, p = key[o["rule"]], o["period"]
        v[f"d_{k}_{p}_ret"], v[f"d_{k}_{p}_dd"] = report._pct(o["ret"], True), report._pct(o["dd"])
        v[f"d_spy_{p}_ret"] = report._pct(o["spy_ret"], True)
    return fig_size(table, d["spy_dd"].quantile(.9) * 100), v


def _append(page, html):
    """Add styles and scripts to one built page."""
    text = page.read_text(encoding="utf-8")
    if text.count("</body>") != 1:
        raise ValueError(f"expected one </body> in {page.name} to put the scripts before")
    # Plotly writes every daily date down to the nanosecond, which was half the size of the page.
    text = text.replace('T00:00:00.000000000"', '"')
    page.write_text(text.replace("</body>", html + "\n</body>"), encoding="utf-8")


if __name__ == "__main__":
    import sys
    out = build(show_values="--values" in sys.argv)
    if out:
        print(f"wrote {out} ({out.stat().st_size / 1024:.0f} KB)")
