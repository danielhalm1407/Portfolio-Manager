"""
PUT HEDGING V2 — Appendix D of the put-hedging report, docs/put-hedging-v2/index.html (plan 13-06).

WHY A SEPARATE PAGE (2026-12-23)
--------------------------------
The user wants to see the V2 results as they would look once deployed. V2 has not passed an
out-of-sample test, so V1 stays the strategy of the main report. It is built by the same
``build_report`` as every other page, so it carries the same layout and theme.

PUBLISHED AS APPENDIX D (2026-12-24, user). The main report shows one figure and a paragraph from
here (``excerpt``) under its next steps, and links to this page for the rest. Since 13-08 it also
opens on three charts drawn here (``motivation``), which Appendix C repeats. The per-rule panels
and trade tables are Appendix D.1.

NOTHING IS TESTED HERE
----------------------
The cases come from ``research/put_option_hedging/size_and_steps_comparison.py``. The one-year
windows are read from the CSV that script saved. Only the daily paths the charts need are run
again, with the same settings, because the CSV holds one row per run and no paths.

Run as a script:  ``python -m pipelines.put_hedging_v2_report``  (about a minute on four cores)
"""

import functools
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from portutils.strategies import scoring
from portutils.strategies.attribution import hedge_attribution
from portutils.strategies.blotter import cost_basis, positions, trade_log, put_trade_details
from portutils.strategies.instruments.vol import SPIKE_SPEED
from portutils.strategies.ratchet import ratchet_put
from portutils.utils.config import PROJECT_ROOT
from portutils.viz import theme
from portutils.viz.legend_filters import FILTER_SCRIPT, ORDINAL_DATES, as_tab, tag

import pipelines.option_grid_extension as ext
import pipelines.option_grid_figures as gridfig
import pipelines.option_grid_sweep as sweep
import pipelines.put_hedging_report as report
from pipelines.build_report import build_report, NARROW_TITLES
from pipelines.site_paths import RESEARCH_WRITEUPS
from research.put_option_hedging.size_and_steps_comparison import CASES, SIZES

WRITE_UP = RESEARCH_WRITEUPS / "put_hedging_v2_report.md"
OUT_PATH = PROJECT_ROOT / "docs" / "put-hedging-v2" / "index.html"
# The per-rule attribution panels and trade tables (2026-12-24, user): detail behind one section.
APPENDIX_WRITE_UP = RESEARCH_WRITEUPS / "put_hedging_v2_appendix.md"
APPENDIX_PATH = PROJECT_ROOT / "docs" / "put-hedging-v2-appendix" / "index.html"
OUT_DIR = PROJECT_ROOT / "data" / "outputs" / "put_hedge_v2"
WINDOWS_CSV = OUT_DIR / "size_and_steps_13_07.csv"
# One readable trade log per rule and period, saved beside the page that shows them.
BLOTTER_DIR = OUT_DIR / "blotter"

# The size every selling rule is compared at.
SIZE = 0.75
# The limits the user agreed on 2026-12-23, in points of return a year.
COST_LIMIT, NO_SALE_LIMIT = 2.0, 5.0
# Reader-facing names, and one fixed colour each, in the validated slot order after SPY's blue.
NAMES = {rule: label for rule, (label, _) in theme.PUT_HEDGES.items()}
COLOUR = {rule: colour for rule, (_, colour) in theme.PUT_HEDGES.items()}
# The lecture's rule, as taught and at modelled prices (strategies/ratchet.py). Kept apart from NAMES
# because it is a comparison, not a candidate: it is in no table of one-year periods.
GUILD, GUILD_PRICED = "Quant Guild rule", "Quant Guild rule, puts at modelled prices"
GUILD_COLOUR = dict(zip((GUILD, GUILD_PRICED), theme.QUANT_GUILD_COLOURS))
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

# Exact 252-session observations from the monthly grid. The two calm starts
# are as far apart as the sample permits and still overlap.
EXAMPLES = {
    "drawdown-2018": ("2018-01-02", "2019-01-02", "Drawdown, January 2018"),
    "drawdown-2020": ("2020-01-02", "2020-12-30", "Drawdown, January 2020"),
    "calm-2016": ("2016-07-01", "2017-06-30", "Calm, July 2016"),
    "calm-2017": ("2017-02-01", "2018-01-31", "Calm, February 2017"),
    "mixed-2014": ("2014-01-02", "2015-01-02", "Mixed, January 2014"),
    "mixed-2021": ("2021-01-04", "2021-12-31", "Mixed, January 2021"),
}
PERIODS.update({key: (a, b) for key, (a, b, _) in EXAMPLES.items()})

# The three-panel comparison opens the page (2026-12-26, user). The write-up places it itself, right
# under the sub-heading the main report links to, so it is not in this map.
FIGURE_AT = {**{title: key for key, (_, _, title) in EXAMPLES.items()},
             "size of the hedge": "size",
             "can reduce the worst drawdowns": "windows",
             "during the Great Financial Crisis": "crisis",
             "Value and return attribution of each rule": "attribution",
             "Effective cost basis of each rule, October 2007": "basis",
             "Value and return attribution from the low": "attribution-low",
             "Effective cost basis from the low": "basis-low",
             "Value and return attribution from January 2022": "attribution-2022",
             "Effective cost basis from January 2022": "basis-2022",
             "over twenty years": "relative",
             "In 2026": "latest"}
APPENDIX_FIGURE_AT = {"Return attribution rule by rule": "attribution-by-rule"}


# ============================================================================
# DATA
# ============================================================================
def path(args):
    """One rule over one period: its daily path, its early sales, and where the premium went."""
    rule, period = args
    # The condensed page used its original methodology here until its restatement in 13-08.
    policy = CASES[(rule, SIZE)]
    start, end = PERIODS[period]
    spot, iv = report._spy_window()
    res = sweep.run_config(floor=report.STRIKE, spot=spot.loc[start:end], iv=iv.loc[start:end],
                           quiet=True, fund_premium=True, spike_speed=SPIKE_SPEED,
                           half_spread=0.02, **policy)
    s, blot, events = res["series"], res["blotter"], res["rule"].events_frame()
    # Prepare the full trade record once. Recovery figures can start after
    # the original purchase without losing its cost, date or trigger reference.
    details = put_trade_details(s, blot, "SPY", policy["monetise_drawdown"], rule == "thirds, SPY")
    s["trade_detail"] = details["detail"]
    puts = blot[blot["symbol"] != "SPY"]
    early = events[(events["action"] == "close") & events["reason"].isin(["monetise", "step"])]
    # A trigger on the settlement date can start the wait, but the cash is
    # intrinsic value. Count only closes strictly before expiry as early sales.
    early = early[early["bar"] < early["symbol"].str.extract(r"@b(\d+)")[0].astype(int)]
    # A step down swaps one put for a cheaper one, so its purchase is netted off what it raised.
    swaps = events[(events["action"] == "open") & (events["reason"] == "step")]["symbol"]
    paid = puts[(puts["side"] > 0) & ~puts["symbol"].isin(swaps)]["notional"].sum()
    got = -puts[(puts["side"] < 0) | puts["symbol"].isin(swaps)]["notional"].sum()
    # ``series`` and ``blotter`` are the shape every shared figure and read-out takes.
    return {"trades": details.reset_index(), "rule": rule, "period": period, "series": s, "blotter": blot,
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
    # Carry the same per-trade explanation into every figure and the published table.
    s = res["series"]
    details = put_trade_details(s, res["blotter"], sweep.UNDERLYING, None, guild_priced=priced)
    details.loc[details.event == "MONETISE", "event"] = "EXPIRY"
    s["trade_detail"] = details.detail
    return {**res, "trades": details.reset_index(), **report._stats(s)}


def window_table(source=WINDOWS_CSV):
    """The saved one-year windows, with cost and drawdown saved in points."""
    d = pd.read_csv(source, low_memory=False)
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
  // Eight strategy names cannot sit side by side on a phone. Their colours are in the legend below.
  // The main report carries the comparison twice, once for three strategies and once for all of them.
  ["fig-measures", "fig-rules-measures"].forEach(function (id) {
    var levels = document.getElementById(id);
    if (!levels || !levels.on || window.innerWidth >= 700) return;
    Plotly.relayout(levels, {"xaxis3.showticklabels": false});
    // Nor is there room for the names of SPY's lines beside the last strategy. A tap still names them.
    var named = [];
    levels.data.forEach(function (t, i) { if (t.mode === "lines+text") named.push(i); });
    Plotly.restyle(levels, {mode: "lines"}, named);
  });
  // A comparison that opens on some of its strategies closes the gaps as others are switched on or off.
  document.querySelectorAll(".plotly-graph-div").forEach(function (gd) {
    var pack = gd.layout && gd.layout.meta && gd.layout.meta.pack, before = null;
    if (!pack || !gd.on) return;
    function line(from, to, n) {
      return Array.from({length: n}, function (_, i) { return from + (to - from) * i / (n - 1); });
    }
    function arrange() {
      var on = pack.names.filter(function (name) {
        return gd.data.some(function (t) { return t.meta && t.meta.key === name && t.visible !== "legendonly"; });
      });
      var now = on.join("|"), opening = before === null;
      // Moving the marks fires this event again: stop once the strategies are the same.
      if (now === before || !on.length) return;
      before = now;
      if (opening) return;
      var unit = on.length / 8, end = on.length - 0.5 + 1.5 * unit, xs = [], which = [], axes = {};
      gd.data.forEach(function (t, i) {
        if (!t.meta || !t.meta.keys || !t.meta.keys.length || t.meta.key) return;
        var name = t.meta.keys[0], at = on.indexOf(name);
        if (pack.names.indexOf(name) < 0) xs.push(line(-0.5, end, 40));
        else if (at < 0) return;
        else xs.push(t.meta.half ? line(at - t.meta.half * unit, at + t.meta.half * unit, 7) : [at]);
        which.push(i);
      });
      gd._fullLayout._subplots.xaxis.forEach(function (id) {
        var axis = "xaxis" + id.slice(1);
        axes[axis + ".range"] = [-0.5, end];
        axes[axis + ".tickvals"] = on.map(function (_, i) { return i; });
        axes[axis + ".ticktext"] = on.map(function (name) { return pack.ticks[pack.names.indexOf(name)]; });
      });
      Plotly.update(gd, {x: xs}, axes, which);
    }
    gd.on("plotly_restyle", arrange);
    arrange();
  });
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


def style_blind_roll(fig):
    """Distinguish the expiry control without changing trade shapes or attribution dashes."""
    label = NAMES["blind roll"]
    for tr in fig.data:
        # A trade, ribbon or attribution component follows its rule's legend switch.
        # Standalone comparison figures identify the series directly by its name.
        meta = tr.meta if isinstance(tr.meta, dict) else {}
        if not (tr.name == label or tr.legendgroup == label or label in meta.get("keys", [])
                or meta.get("section") == label):
            continue
        if tr.opacity == 0:
            continue
        tr.opacity = gridfig.BLIND_OPACITY
    return fig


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
        if rule not in table.index.get_level_values("rule"):
            continue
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
    fig.update_xaxes(title_text="Median Cost (Points of Return a Year)", range=[-0.1, max(2.8, table.cost.max() + .4)])
    # Fixed, so the chart does not jump when a rule or a size is switched off.
    fig.update_yaxes(title_text="Bad Drawdown (%), Exceeded in One Period in Ten",
                     range=[min(18, table.bad.min() - 1), max(33.2, table.bad.max() + 1)])
    _finish(fig, "Cost and Protection by Rule and Size",
            "Marker size is the hedge size, as a share of the original budget. Lower and further left is "
            "better.", 640, bottom=True)
    # Two rows under the chart: sizes first, then the rules. Click an entry in either to hide it.
    fig.update_layout(
        legend2=dict(orientation="h", x=0, xanchor="left", y=-0.17, yanchor="top",
                     title=dict(text="Hedge Size  ", side="left"), font=dict(color=theme.INK),
                     bgcolor="rgba(0,0,0,0)", itemdoubleclick=False),
        legend=dict(y=-0.25), margin=dict(b=170))
    return fig


# The endpoints are actual windows, ranked by the main report's score.
# Component medians can come from different years, so they carry no trade date.
# Diameters in pixels, a third smaller since 2026-12-26 (user), so that a circle's side of a line is clear.
OUTCOMES = {"Worst": 17, "Median": 12, "Best": 7}
ENVIRONMENTS = ("All", "Drawdown", "Calm")
# What the comparison of equity with drawdown opens on (2026-12-26, user). The rest wait in the legend.
OUTCOMES_OPEN = {"All", "Drawdown", "Median"}
# And the three-panel comparison, where each type of window has its own choice of outcomes. Calm
# windows wait in the legend, and show their median once they are switched on.
# Since later that day the lines of the worst tenth open instead of the single worst year, which one
# exceptional period decides, and only over all windows (user).
LEVELS_OPEN = {"All": ("Median", "Worst 10%"), "Drawdown": ("Median",), "Calm": ("Median",)}
# What that comparison draws beside its median circles, as (half-width, thickness) of a short line:
# wide for the one best and worst year, narrow for the level that one window in ten lies beyond, and
# narrower still for one in five. The same marks as the strike charts, in place of circles of three
# sizes. In the legend's order.
LEVEL_MARKS = {"Median": None, "Best 10%": (.19, 2.0), "Worst 20%": (.12, 2.0), "Worst 10%": (.19, 2.0),
               "Best": (.34, 3.2), "Worst": (.34, 3.2)}
# The strategies of the main report's lead chart: the one followed, beside the blind roll and SPY.
LEAD_RULES = ("SPY", "blind roll", "all at 8%, SPY")
# The type of window, for a line that cannot be hollow or hatched.
MARK_DASH = {"All": "solid", "Drawdown": "2px,2px", "Calm": "6px,2px,2px,2px"}
LEVELS_MARKETS_OPEN = ("All", "Drawdown")


def outcome_marker(outcome, market, colour):
    """One circle of the outcome's size. Every type of window has the SAME outer diameter, so that
    size means the outcome and nothing else (2026-12-26, user).

    Plotly draws half of a marker's outline outside its nominal size. A ring's outline is thicker
    than a filled circle's, so its nominal size is smaller by the difference."""
    ring, edge, thick = market == "Drawdown", 0.8, 2.0
    return dict(size=OUTCOMES[outcome] - (thick - edge if ring else 0), color=colour,
                symbol="circle-open" if ring else "circle",
                opacity=.45 if market == "Calm" else .92,
                line=dict(width=thick if ring else edge, color=colour if ring else theme.GRID))


def labelled_windows(windows, spot):
    """The published size's one-year windows, with each one's type and its value per $100."""
    sample = windows[windows["size"] == SIZE].copy()
    # Label SPY once per start. Mixed markets contribute to the full sample only.
    dates = sample[["start", "end"]].drop_duplicates()
    kinds = {a: scoring.window_kind(spot.loc[a:b]) for a, b in dates.itertuples(index=False)}
    sample["market"] = sample.start.map(kinds)
    sample["equity"] = 100 * (1 + sample.ret)
    sample["benchmark"] = 100 * (1 + sample.spy_ret)
    sample["wealth_ratio"] = sample.equity / sample.benchmark
    sample["risk_ratio"] = (sample.dd.clip(lower=scoring.DRAWDOWN_FLOOR)
                            / sample.spy_dd.clip(lower=scoring.DRAWDOWN_FLOOR))
    if not np.allclose(sample.wealth_ratio / sample.risk_ratio, sample.score):
        raise ValueError("Saved scores and comparison coordinates disagree")
    return sample


def equity_drawdown_points(windows, spot):
    """Three summaries per rule and environment, retaining both sides of each comparison."""
    sample = labelled_windows(windows, spot)
    rows = []
    for market in ENVIRONMENTS:
        group = sample if market == "All" else sample[sample.market == market.lower()]
        if group.empty:
            continue
        # SPY scores one against itself every year. Its median is meaningful,
        # whereas choosing a best or worst observation would break an arbitrary tie.
        spy = group.drop_duplicates("start").copy()
        spy["equity"], spy["dd"] = spy.benchmark, spy.spy_dd
        spy[["wealth_ratio", "risk_ratio", "score"]] = 1.
        for rule in ["SPY", *NAMES]:
            part = spy if rule == "SPY" else group[group.rule == rule].sort_values("start")
            for outcome in (["Median"] if rule == "SPY" else OUTCOMES):
                if outcome == "Median":
                    row = part.median(numeric_only=True)
                    period = f"Separate medians · {len(part)} windows"
                else:
                    idx = part.score.idxmin() if outcome == "Worst" else part.score.idxmax()
                    row = part.loc[idx]
                    period = f"{row.start:%d %b %Y} to {pd.Timestamp(row.end):%d %b %Y}"
                rows.append(dict(rule=rule, market=market, outcome=outcome, period=period,
                                 count=len(part), equity=row.equity, dd=row.dd,
                                 spy_equity=row.benchmark, spy_dd=row.spy_dd, score=row.score,
                                 wealth_ratio=row.wealth_ratio, risk_ratio=row.risk_ratio))
    return pd.DataFrame(rows)


def fig_equity_drawdown(points):
    """The two axes can be read in portfolio units or relative to the same year's SPY."""
    fig = go.Figure()
    colours = {"SPY": theme.CATEGORICAL[0], **COLOUR}
    labels = {"SPY": "SPY only", **NAMES}
    markets = {m: f"{m} ({points.loc[points.market == m, 'count'].iloc[0]})"
               for m in ENVIRONMENTS if m in points.market.values}

    # Legend-only keys let a reader remove, for example, every best case while
    # retaining the selected strategies. The shared filter script combines all keys.
    def switch(label, key, colour, section, diameter=12, hollow=False):
        fig.add_trace(tag(go.Scatter(
            x=[None], y=[None], name=label, mode="markers", hoverinfo="skip",
            visible=True if section == "Strategy" or key in OUTCOMES_OPEN else "legendonly",
            legendgroup=section, legendgrouptitle_text=section,
            marker=dict(size=diameter, color=colour, symbol="circle-open" if hollow else "circle",
                        line=dict(width=2, color=colour))), key=key))

    for rule, name in labels.items():
        switch(name, name, colours[rule], "Strategy")
    for market, label in markets.items():
        switch(label, market, theme.INK, "Windows", hollow=market == "Drawdown")
    for outcome, diameter in OUTCOMES.items():
        # Plotly caps legend glyphs at 16 px, so scale all three together.
        switch(outcome, outcome, theme.INK, "Score", round(diameter * 16 / max(OUTCOMES.values())))

    # Keep the same trace indices when changing units so legend choices survive.
    raw_x, raw_y, rel_x, rel_y = [], [], [], []
    first = len(fig.data)
    for p in points.itertuples():
        label = labels[p.rule]
        colour = colours[p.rule]
        raw_x.append([p.dd])
        raw_y.append([p.equity])
        rel_x.append([p.risk_ratio])
        rel_y.append([p.wealth_ratio])
        median = p.outcome == "Median"
        same = points[(points.market == p.market) & (points.outcome == p.outcome)
                      & (points.dd == p.dd) & (points.equity == p.equity)]
        shared = [labels[r] for r in same.rule if r != p.rule]
        note = ("<br>Same result for all seven hedges" if len(shared) == 6
                else "".join("<br>Also " + name for name in shared))
        text = (f"<b>{label}</b><br>{p.market} · {p.outcome}<br>{p.period}"
                f"<br>Ending equity ${p.equity:.2f} · SPY ${p.spy_equity:.2f}"
                f"<br>Maximum drawdown {p.dd:.2%} · SPY {p.spy_dd:.2%}"
                f"<br>Relative equity {p.wealth_ratio:.3f}× · drawdown {p.risk_ratio:.3f}×"
                f"<br>{'Median score' if median else 'Score'} {p.score:.3f}{note}")
        trace = tag(go.Scatter(
            x=raw_x[-1], y=raw_y[-1], name=label, mode="markers", showlegend=False,
            visible=True if {p.market, p.outcome} <= OUTCOMES_OPEN else "legendonly",
            marker=outcome_marker(p.outcome, p.market, colour),
            hovertemplate=text + "<extra></extra>"), label, p.market, p.outcome)
        if p.market == "Calm" and len(shared) == len(NAMES) - 1:
            trace.meta = {**trace.meta, "sharedCalm": True}
        fig.add_trace(trace)

    def units(relative):
        # The ratios use paired observations before taking either median.
        x, y = (rel_x, rel_y) if relative else (raw_x, raw_y)
        axes = {"xaxis.title.text": "Maximum Drawdown Relative to SPY" if relative else "Maximum Drawdown",
                "yaxis.title.text": "Ending Equity Relative to SPY" if relative else "Ending Equity per $100",
                "xaxis.tickformat": ".2f" if relative else ".0%",
                "yaxis.tickprefix": "" if relative else "$",
                "yaxis.tickformat": ".2f" if relative else ".0f",
                "xaxis.autorange": True, "yaxis.autorange": True,
                "shapes": [dict(type="line", xref="x", yref="paper", x0=1, x1=1, y0=0, y1=1,
                                line=dict(color=theme.MUTED, dash="dash", width=1), layer="below"),
                           dict(type="line", xref="paper", yref="y", x0=0, x1=1, y0=1, y1=1,
                                line=dict(color=theme.MUTED, dash="dash", width=1), layer="below")]
                         if relative else []}
        return dict(label="Relative to SPY" if relative else "Portfolio", method="update",
                    args=[dict(x=x, y=y), axes, list(range(first, len(fig.data)))])

    fig.update_xaxes(title_text="Maximum Drawdown", tickformat=".0%")
    fig.update_yaxes(title_text="Ending Equity per $100", tickprefix="$", tickformat=".0f")
    _finish(fig, "Ending Equity and Maximum Drawdown by Market Environment",
            "75% budget. Colour identifies the strategy. Filled circles show all windows, rings drawdowns "
            "and hatching calm markets. From largest to smallest, the circles show the worst, median and best outcomes.", 830)
    fig.update_layout(meta=dict(pointComparison=True), legend=dict(groupclick="toggleitem",
                      itemdoubleclick=False, tracegroupgap=14), margin_t=190,
                      updatemenus=[dict(type="buttons", direction="right", x=0, y=1,
                                        xanchor="left", yanchor="bottom", pad=dict(b=14, l=offset),
                                        showactive=False, bgcolor="white", borderwidth=1,
                                        bordercolor="#cccccc", font=dict(color="black", size=14),
                                        buttons=[units(relative)])
                                   for relative, offset in ((False, 0), (True, 88))])
    return fig


# The three measures, in order of importance: the balance, then its two sides. ``high`` says whether
# a higher value is the better one.
LEVELS = {"score": dict(title="Score", axis="Score (SPY = 1)", high=True, form="{:.2f}"),
          "dd": dict(title="Maximum drawdown", axis="Maximum Drawdown", high=False, form="{:.1%}"),
          "equity": dict(title="Ending equity", axis="Ending Equity per $100", high=True, form="${:.2f}")}


def part_outcomes(part, rule, market):
    """``measure_outcomes`` for one hedge over one set of windows. ``part`` has one row per window.
    Shared with Appendix D.2, where a hedge is a trigger and a strike (13-09)."""
    rows = []
    for measure, how in LEVELS.items():
        versus = {"score": pd.Series(1.0, index=part.index), "dd": part.spy_dd,
                  "equity": part.benchmark}[measure]
        for outcome in LEVEL_MARKS:
            if outcome == "Median":
                value, other = part[measure].median(), versus.median()
                period = f"Median of {len(part)} windows"
            elif outcome.endswith("%") and not (rule == "SPY" and measure == "score"):
                # SPY's own tenth, not SPY in the hedge's, so that it matches SPY's line.
                side, share = outcome.split()
                q = float(share.rstrip("%")) / 100
                q = q if (side == "Worst") == how["high"] else 1 - q
                value, other = part[measure].quantile(q), versus.quantile(q)
                period = (f"One window in {'ten' if share == '10%' else 'five'} was "
                          f"{'worse' if side == 'Worst' else 'better'}")
            # SPY scores one against itself in every year, so it has no worst or best score.
            elif rule == "SPY" and measure == "score":
                continue
            else:
                low = (outcome == "Worst") == how["high"]
                at = part[measure].idxmin() if low else part[measure].idxmax()
                value, other, row = part.at[at, measure], versus[at], part.loc[at]
                period = f"{row.start:%d %b %Y} to {pd.Timestamp(row.end):%d %b %Y}"
            rows.append(dict(rule=rule, market=market, measure=measure, outcome=outcome,
                             value=value, spy=other, period=period, count=len(part)))
    return rows


def measure_outcomes(windows, spot):
    """The median, the best and worst tenth, and the best and worst year of EACH measure on its own,
    by rule and type of window. A tenth is the level that one window in ten lies beyond, and a fifth
    the level that one in five does.

    The year with the worst drawdown need not be the year with the worst score, so every measure
    picks its own (2026-12-26, user). ``equity_drawdown_points`` instead keeps both sides of one year."""
    sample = labelled_windows(windows, spot)
    rows = []
    for market in ENVIRONMENTS:
        group = sample if market == "All" else sample[sample.market == market.lower()]
        if group.empty:
            continue
        spy = group.drop_duplicates("start").assign(
            equity=lambda x: x.benchmark, dd=lambda x: x.spy_dd, score=1.0)
        for rule in ["SPY", *NAMES]:
            part = (spy if rule == "SPY" else group[group.rule == rule]).sort_values("start")
            rows += part_outcomes(part, rule, market)
    return pd.DataFrame(rows)


def measure_values(levels):
    """The numbers quoted beside ``fig_measures``, over all windows."""
    at = levels[levels.market == "All"].set_index(["rule", "measure", "outcome"])["value"]
    names = {"SPY": "spy", "blind roll": "blind", "V1, cash": "v1", "all at 8%, SPY": "all8",
             "step down, SPY": "down", "step 8%, SPY": "down8"}
    v = {f"lv_{k}_{m}_{o.lower().replace(' ', '').rstrip('%')}": LEVELS[m]["form"].format(at[rule, m, o])
         for rule, k in names.items() for m in LEVELS for o in LEVEL_MARKS if (rule, m, o) in at.index}
    hedges = at.drop("SPY", level="rule")
    spread = lambda m, o, s: [LEVELS[m]["form"].format(f(s.xs((m, o), level=(1, 2)))) for f in (min, max)]  # noqa: E731
    v["lv_dd_lo"], v["lv_dd_hi"] = spread("dd", "Median", hedges)
    v["lv_eq_lo"], v["lv_eq_hi"] = spread("equity", "Median", hedges)
    # Against SPY's lines: every rule falls less than SPY in the median year and ends below it, whereas
    # over drawdown windows every rule but the blind roll also ends above it.
    falls = levels[levels.market == "Drawdown"].set_index(["rule", "measure", "outcome"])["value"]
    v["lv_spy_equity_falls"] = LEVELS["equity"]["form"].format(falls["SPY", "equity", "Median"])
    in_falls = falls.drop("SPY", level="rule").xs(("equity", "Median"), level=(1, 2))
    early = in_falls.drop("blind roll")
    v["lv_eq_falls_lo"], v["lv_eq_falls_hi"] = (LEVELS["equity"]["form"].format(x) for x in (early.min(), early.max()))
    v["lv_blind_eq_falls"] = LEVELS["equity"]["form"].format(in_falls["blind roll"])
    if (early.min() <= falls["SPY", "equity", "Median"] or in_falls["blind roll"] >= falls["SPY", "equity", "Median"]
            or hedges.xs(("equity", "Median"), level=(1, 2)).max() >= at["SPY", "equity", "Median"]
            or hedges.xs(("dd", "Median"), level=(1, 2)).max() >= at["SPY", "dd", "Median"]):
        raise ValueError("a rule has crossed SPY's line: reread the text beside fig_measures")
    # At the worst tenth every rule is ahead of SPY on both sides, over all windows and in drawdowns.
    v["lv_dd10_lo"], v["lv_dd10_hi"] = spread("dd", "Worst 10%", hedges)
    v["lv_eq10_lo"], v["lv_eq10_hi"] = spread("equity", "Worst 10%", hedges)
    v["lv_score10_lo"], v["lv_score10_hi"] = spread("score", "Worst 10%", hedges)
    for some in (at, falls):
        tenth = some.xs("Worst 10%", level=2).unstack()
        rules = tenth.drop("SPY")
        if (rules["dd"].max() >= tenth.loc["SPY", "dd"] or rules["equity"].min() <= tenth.loc["SPY", "equity"]
                or (some is at and rules["score"].max() >= 1)):
            raise ValueError("a rule is no longer ahead of SPY at the worst tenth: reread the text beside fig_measures")
    # The three that keep a put throughout against the four that sell without a full replacement.
    keep = ["blind roll", "step down, SPY", "step 8%, SPY"]
    held, sold = hedges.loc[keep], hedges.drop(keep, level="rule")
    v["lv_keep_dd_lo"], v["lv_keep_dd_hi"] = spread("dd", "Worst", held)
    v["lv_sell_dd_lo"], v["lv_sell_dd_hi"] = spread("dd", "Worst", sold)
    v["lv_keep_eq_lo"], v["lv_keep_eq_hi"] = spread("equity", "Worst", held)
    v["lv_sell_eq_lo"], v["lv_sell_eq_hi"] = spread("equity", "Worst", sold)
    # The write-up says that the first group did better in the worst year on both, and that the 8%
    # step has the highest median score. Neither may change unnoticed.
    worst = {m: (held.xs((m, "Worst"), level=(1, 2)), sold.xs((m, "Worst"), level=(1, 2))) for m in ("dd", "equity")}
    if (worst["dd"][0].max() >= worst["dd"][1].min() or worst["equity"][0].min() <= worst["equity"][1].max()
            or hedges.xs(("score", "Median"), level=(1, 2)).idxmax() != "step 8%, SPY"):
        raise ValueError("the order of the rules has changed: reread the text beside fig_measures")
    return v


# SPY's own result, the line each circle has to beat. The dash says which windows it belongs to.
SPY_DASH = {"All": "dash", "Drawdown": "dot", "Calm": "dashdot"}


def fig_measures(levels, opened=None, markets=LEVELS_MARKETS_OPEN, height=None,
                 title="Score, Drawdown and Ending Equity by Strategy"):
    """Every rule side by side on the score, the drawdown and the ending equity.

    Two layers of switches: a type of window, and under it the outcomes drawn for that type. Both
    apply to every rule and every panel. Calm windows are hatched by the shared page script.
    Medians are circles and the rest are short lines (``LEVEL_MARKS``).

    Under the score, a line marks SPY's result for every set of circles shown, and shares that set's
    switches (2026-12-26, user).

    ``opened`` are the strategies drawn when it opens, all by default, and ``markets`` the types of
    window. The others wait in the legend (2026-12-27, user), and the page script closes the gaps, so
    that the strategies drawn always stand side by side in their usual order."""
    labels, colours = {"SPY": "SPY only", **NAMES}, {"SPY": theme.CATEGORICAL[0], **COLOUR}
    drawn = [name for rule, name in labels.items() if opened is None or rule in opened]
    fig = make_subplots(rows=len(LEVELS), cols=1, shared_xaxes=True, vertical_spacing=0.05,
                        subplot_titles=[how["title"] for how in LEVELS.values()])

    def switch(name, key, section, glyph, on=True, listed=True, under=None):
        fig.add_trace(tag(go.Scatter(
            x=[None], y=[None], name=name, hoverinfo="skip", showlegend=listed,
            visible=True if on else "legendonly", legendgroup=section,
            legendgrouptitle_text=section, **glyph), key=key, section=under), row=1, col=1)

    def glyph(market, outcome="Median", colour=theme.INK):
        if LEVEL_MARKS[outcome] is None:
            return dict(mode="markers", marker=outcome_marker("Median", market, colour))
        return dict(mode="lines", line=dict(color=colour, width=LEVEL_MARKS[outcome][1], dash=MARK_DASH[market]),
                    opacity=.6 if market == "Calm" else 1.0)

    for rule, name in labels.items():
        switch(name, name, "Strategy", glyph("All", colour=colours[rule]), name in drawn)
    counts = levels.drop_duplicates("market").set_index("market")["count"]
    for market, n in counts.items():
        switch(f"{market} ({n})", market, "Windows", glyph(market), market in markets)
    for market in counts.index:
        for outcome in LEVEL_MARKS:
            switch(outcome, f"{market}|{outcome}", f"{market} windows", glyph(market, outcome),
                   outcome in LEVELS_OPEN[market], market in markets, under=market)

    # Strategies stand at whole numbers, so that the lines can run past the first and the last of them.
    names = list(labels.values())
    # SPY's lines come first and so lie under the circles. Points along each let any part of it answer.
    # Fewer strategies stand further apart, so the marks and that room shrink to keep their size.
    unit = len(drawn) / 8
    end = len(drawn) - 0.5 + 1.5 * unit
    place = {name: i for i, name in enumerate(drawn + [n for n in names if n not in drawn])}
    span = np.linspace(-0.5, end, 40)
    for p in levels[(levels.rule == "SPY") & (levels.measure != "score")].itertuples():
        how = LEVELS[p.measure]
        shown = p.market in markets and p.outcome in LEVELS_OPEN[p.market]
        fig.add_trace(tag(go.Scatter(
            x=span, y=np.full(len(span), p.value), mode="lines+text", showlegend=False,
            name=f"SPY, {p.market.lower()} windows, {p.outcome.lower()}",
            # Kept short, so that it fits beside the last strategy. A line without an outcome is a median.
            text=[""] * (len(span) - 1) + [("SPY" if p.outcome == "Median" else f"SPY {p.outcome.lower()}")
                                           + f", {p.market.lower()}"],
            textposition="top left", textfont=dict(size=10, color=theme.INK),
            visible=True if shown else "legendonly",
            line=dict(color=theme.INK, width=1.0, dash=SPY_DASH[p.market]),
            hovertemplate=(f"<b>SPY only</b><br>{p.market} windows · {p.outcome} {how['title'].lower()}"
                           f"<br>{how['form'].format(p.value)}<br>{p.period}<extra></extra>")),
            p.market, f"{p.market}|{p.outcome}"), row=list(LEVELS).index(p.measure) + 1, col=1)

    # The median circles come last, so that no line crosses them.
    for outcome in sorted(LEVEL_MARKS, key=lambda o: LEVEL_MARKS[o] is None):
        for p in levels[levels.outcome == outcome].itertuples():
            how, name = LEVELS[p.measure], labels[p.rule]
            shown = p.market in markets and outcome in LEVELS_OPEN[p.market]
            against = "" if p.rule == "SPY" else f"<br>SPY {how['form'].format(p.spy)}"
            half = (LEVEL_MARKS[outcome] or (0,))[0] * unit
            # Several points along a line, so that any part of it answers to the pointer.
            x = place[name] + (np.linspace(-half, half, 7) if half else np.zeros(1))
            fig.add_trace(tag(go.Scatter(
                x=x, y=np.full(len(x), p.value), name=name, showlegend=False,
                visible=True if shown and name in drawn else "legendonly", **glyph(p.market, outcome, colours[p.rule]),
                hovertemplate=(f"<b>{name}</b><br>{p.market} windows · {outcome} {how['title'].lower()}"
                               f"<br>{how['form'].format(p.value)}{against}<br>{p.period}<extra></extra>")),
                name, p.market, f"{p.market}|{outcome}"), row=list(LEVELS).index(p.measure) + 1, col=1)
            if opened:
                # Half the mark's width at eight strategies, for the script that moves it.
                fig.data[-1].meta = {**fig.data[-1].meta, "half": (LEVEL_MARKS[outcome] or (0,))[0]}

    fig.add_hline(y=1.0, row=1, col=1, line=dict(color=theme.INK, width=1.0, dash="dash"))
    for i, how in enumerate(LEVELS.values(), start=1):
        fig.update_yaxes(title_text=how["axis"], row=i, col=1)
    # Drawn downwards, as a drawdown usually is, so that higher is better in all three panels.
    fig.update_yaxes(autorange="reversed", tickformat=".0%", row=2, col=1)
    fig.update_yaxes(tickprefix="$", tickformat=".0f", row=3, col=1)
    # A fixed order, whichever strategies are switched off, and names short enough to sit side by side.
    # The type is stated, because the empty legend entries make Plotly guess the axis of the first panel.
    # The room to the right of the last strategy is for the names of SPY's lines.
    short = [n.replace(", into ", ",<br>into ").replace(" at ", "<br>at ").replace("Step down", "Step<br>down")
             .replace("in thirds", "in<br>thirds") for n in names]
    fig.update_xaxes(type="linear", range=[-0.5, end], tickvals=list(range(len(drawn))),
                     ticktext=[t for n, t in zip(names, short) if n in drawn], tickangle=0, zeroline=False)
    _finish(fig, title, "", height or theme.STACKED_FIGURE_HEIGHT[4])
    # Shorter lines than elsewhere, as the text column beside a side legend is where this chart is read.
    gridfig._set_title(
        fig, title,
        f"0.90× strike, {SIZE:.0%} budget. In-sample. Circles = medians: filled for all windows, rings for drawdowns, "
        "hatched for calm markets. Short lines = the worst 10%, the level that one window in ten falls beyond. "
        "Lines across = SPY. Higher is better in every panel. The best and worst windows, and the worst 20%, "
        "are in the legend" + (", as are the other selling rules." if opened else "."), sub_width=105)
    fig.update_layout(meta=dict(pointComparison=True, **({"pack": dict(names=names, ticks=short)} if opened else {})), legend=dict(
        groupclick="toggleitem", itemdoubleclick=False, tracegroupgap=14))
    for ann in fig.layout.annotations:
        ann.font.size, ann.font.color = 12, theme.INK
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


def strategy_trade_controls(fig):
    """Give each visible programme its own trade switches, including the hover targets."""
    individual = "yaxis4" in fig.layout
    symbols = {**gridfig.EVENT_SYMBOL, **gridfig.STEP_SYMBOL}
    groups = {}
    for tr in fig.data:
        meta = tr.meta if isinstance(tr.meta, dict) else {}
        keys = meta.get("keys", [])
        if tr.mode != "markers" or len(keys) != 2 or keys[1] not in symbols:
            continue
        label, kind = keys
        groups.setdefault(label, (tr.marker.color, tr.visible != "legendonly", set()))[2].add(kind)
        # Global trade-type keys stay available. Only the four-panel stack
        # repeats those switches inside each strategy section.
        tag(tr, label, kind, f"{label}|markers", *([f"{label}|{kind}"] if individual else []))
    for label, (colour, listed, kinds) in groups.items():
        group = dict(legendgroup=f"parts {label}", legendgrouptitle_text=label,
                     x=[None], y=[None], showlegend=listed, hoverinfo="skip", mode="markers")
        for key, symbol in {"markers": "circle", **symbols}.items():
            if key != "markers" and (not individual or key not in kinds):
                continue
            name = "Trade markers" if key == "markers" else key.capitalize()
            fig.add_trace(tag(go.Scatter(name=name, marker=dict(symbol=symbol, color=colour, size=9),
                                         **group), key=f"{label}|{key}", section=label))


def fig_paths(runs, period, title, visible=None):
    """The site's own stacked figure, with the holdings panel this rule set needs.

    ``visible`` names the rules shown when the chart opens. The rest wait in the legend."""
    res = by_name(runs, period)
    styles = {NAMES[r]: dict(colour=COLOUR[r], opacity=1.0, dash="solid") for r in NAMES}
    spot = next(iter(res.values()))["series"]["spot"]
    fig = gridfig.fig_moneyness_stack(res, spot, title=title, styles=styles, positions=True,
                                      reentry_iv=sweep.LADDER_REENTRY_IV)
    if visible is None:
        visible = ("step down, SPY", "step 8%, SPY", "blind roll") if period == "crisis" else OPEN
    opened = {NAMES[r] for r in visible}
    for tr in fig.data:
        if tr.legendgroup in res:
            # Three rules open and two a click away, so the chart does not start with 80 markers.
            tr.visible = True if tr.legendgroup in opened else "legendonly"
            # V1 is wider, so it still shows where "sell all at 8%" lies on top of it.
            if tr.legendgroup == NAMES["V1, cash"] and tr.mode != "markers" and tr.line.width < 4:
                tr.line.width = 3.4
    # The stack's own sub-line says fills carry no bid/ask, which is not true of these runs.
    gridfig._set_title(fig, title, f"{SIZE:.0%} size. In-sample. Rebased to the first day. Colour = "
                       "selling rule, shape = trade. Modelled puts, 2% each side. "
                       "Turn off Trade markers under a rule to keep its lines. One point is 1% of initial capital.")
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
                                 visible=True if rule in OPEN else "legendonly",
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
def run_log(run):
    # Classroom replicates have their own pricing conventions and no drawdown gate.
    if run.get("trades") is not None:
        return run["trades"]
    return trade_log(run["series"], run["blotter"], sweep.UNDERLYING)


def blotter_table(log):
    """``trade_log`` as a published table: the trigger, the trade, and what is held after it."""
    if "cash_held" in log:
        # Small purchases would often round to zero at the usual three decimals.
        return ext._md_table(
            ["Date", "Reason", "SPY", "Sold or Settled", "Bought", "Realised P&L",
             "Net Put Cash", "Cash Held", "Reinvested", "Puts Held", "SPY Bought", "SPY Held"],
            [[f"{x.date:%d %b %Y}", x.reason, f"{x.underlying_price:.2f}",
              x.options_sold.replace(" x ", " × ") or "–", x.options_bought.replace(" x ", " × ") or "–",
              f"{x.realised:+.2f}" if x.options_sold else "–", f"{x.option_cash:+.2f}",
              f"{x.cash_held:.2f}", f"{x.reinvested:.2f}", f"{x.contracts_held:.3f}",
              f"{x.units_traded:.6f}", f"{x.units_held:.6f}"] for x in log.itertuples()])
    if "detail" in log:
        return ext._md_table(
            ["Date", "Trade", "SPY Fall", "From Peak", "IV", "Sold", "Bought", "Realised P&L",
             "Net Put Cash", "Puts Held", "SPY Traded", "SPY Held"],
            [[f"{x.date:%d %b %Y}", x.event.capitalize(),
              f"{x.trigger_fall:.1%}" if x.event in ("STEP", "MONETISE") else "–",
              f"{1-x.underlying_price/x.market_peak:.1%}", f"{x.iv:.1%}",
              x.options_sold.replace(" x ", " × "), x.options_bought.replace(" x ", " × "),
              f"{x.realised:+.2f}" if x.options_sold else "–", f"{x.option_cash:+.2f}",
              f"{x.contracts_held:.2f}", f"{x.units_traded:+.3f}", f"{x.units_held:.3f}"]
             for x in log.itertuples()])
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
    rows.insert(0, ["SPY only"] + [x for day in (low, spy.index[-1]) for x in (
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
    for name, r in {"SPY only": None, **cases}.items():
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
        day, after = out[name]["half"], equity.loc[low:].index
        # Counted in trading days, so that strategies can be compared at a glance (2026-12-26, user).
        rows.append([name] + parts + [report._pct(gain, True), f"{share:.0%}",
                                      f"Not by then ({len(after) - 1})" if day is None else
                                      f"{after.get_loc(day)} trading days, by {day.day} {day:%b %Y}"])
    return ext._md_table(
        ["Rule", "SPY Units at the Low", "Puts at the Low", "Return from SPY", "Return from Puts",
         "Total Return", "Share of the Loss Recovered", "Trading Days to Recover Half"], rows), out


def points_text(x):
    return f"{x:+.1f}".replace("-", "−")


def crisis_sales(runs):
    """Count changes from the August close without discarding the hedge held that day."""
    rows = []
    for rule, label in NAMES.items():
        run = runs[rule, "recovery"]
        s = run["series"]
        a = hedge_attribution(s, run["blotter"], sweep.UNDERLYING)
        # Profit booked on exit includes any gain already present at the August close.
        # The change in the marked position reconciles that amount to the period return.
        first = a.loc["2008-08-29"]
        nov = a.loc["2008-11-20"] - first
        jan = a.loc["2009-01-02"] - first
        daily = s.equity.loc["2008-08-29":"2008-11-20"].pct_change().std()
        trades = run["trades"].set_index("date").loc["2008-09":"2008-11-20"]
        count = trades.event.isin(["STEP", "MONETISE"]).sum()
        rows.append([label, str(count), f"{daily:.2%}", f"{nov.options_realised:+.2f}",
                     f"{jan.options_realised:+.2f}", f"{jan.options:+.2f}", f"{jan.total:+.2f}"])
    return ext._md_table(["Rule", "Early Sales to 20 Nov", "Daily Volatility to 20 Nov",
                          "Realised on Puts to 20 Nov", "Realised on Puts to 2 Jan",
                          "Total on Puts to 2 Jan", "Portfolio to 2 Jan"], rows)


def values(runs, d, table):
    pct = report._pct
    v = {"last_day": report._last_day(), "spy_bad": f"{d.drop_duplicates('start')['spy_dd'].quantile(.9) * 100:.1f}%"}
    v["crisis_sales"] = crisis_sales(runs)
    t = table.xs(SIZE, level="size")
    key = {"V1, cash": "v1", "step down, SPY": "down", "thirds, SPY": "thirds",
           "all at 8%, SPY": "all8", "all at 5%, SPY": "all5", "step 8%, SPY": "down8", "blind roll": "blind"}
    # All comparative tables follow the same order as the figures.
    key = {rule: key[rule] for rule in NAMES}
    for rule, k in key.items():
        v.update({f"{k}_{c}": f"{t.loc[rule, c]:.1f}" for c in t.columns})
        # At two points the second decimal determines whether V1 meets the limit.
        for col in ("cost", "no_sale"):
            v[f"{k}_{col}"] = f"{t.loc[rule, col]:.2f}"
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
        v[f"{k}_blotter"] = blotter_table(run_log(long))
        crisis = runs[(rule, "crisis")]
        v[f"{k}_units"] = f"{positions(crisis['blotter'], sweep.UNDERLYING)['units'].iloc[-1]:.2f}"
    rows = []
    for size in SIZES:
        r = table.loc[("V1, cash", size)]
        rows.append([f"{size:.0%}", f"{r['cost']:.2f}", f"{r['no_sale']:.2f}",
                     f"{r['saved']:.1f}", f"{r['bad']:.1f}%"])
    r = table.loc[("V1, 5% yearly cap", 1.0)]
    rows.append(["5% yearly cap", f"{r['cost']:.2f}", f"{r['no_sale']:.2f}", f"{r['saved']:.1f}",
                 f"{r['bad']:.1f}%"])
    v["size_table"] = ext._md_table(["Size", "Median Cost", "Median Cost with No Sale",
                                     "Median Drawdown Saved", "Bad Drawdown"], rows)
    v["rule_table"] = ext._md_table(
        ["Rule", "Median Cost", "Median Cost with No Sale", "Bad Drawdown", "2007 to 2009 Drawdown",
         "2006 to 2026 Return"],
        [["SPY only", "", "", v["spy_bad"], v["spy_crisis_dd"], v["spy_full_ret"]]]
        + [[NAMES[r], v[f"{k}_cost"], v[f"{k}_no_sale"], v[f"{k}_bad"] + "%", v[f"{k}_crisis_dd"],
            v[f"{k}_full_ret"]] for r, k in key.items()])
    v["why_table"] = ext._md_table(
        ["Rule", "Early Sales", "Median Value at Sale, as a Multiple of Cost",
         "Share of Premium Won Back"],
        [[NAMES[r], v[f"{k}_sales"], v[f"{k}_mult"] + "×" if r != "blind roll" else "–", v[f"{k}_back"]] for r, k in key.items()])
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
        v[f"{k}_blotter22"] = blotter_table(run_log(r))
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
    levels = measure_outcomes(d, runs[("blind roll", "full")]["series"]["spot"])
    v.update(measure_values(levels))
    if show_values:
        for k, x in v.items():
            print(k, "=", x)
        return None
    BLOTTER_DIR.mkdir(parents=True, exist_ok=True)
    # Existing CSV names are stable identifiers used by earlier analyses.
    stem = {"V1, cash": "V1, proceeds in cash", "step down, SPY": "Step down, into SPY"}
    for (rule, period), run in runs.items():
        name = stem.get(rule, NAMES.get(rule, rule)).lower().replace("%", "pct").replace(",", "").replace(" ", "_")
        run_log(run).to_csv(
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
    figures = {"measures": fig_measures(levels), "size": fig_size(table, d.drop_duplicates("start")["spy_dd"].quantile(.9) * 100), "windows": fig_windows(d),
               "crisis": fig_paths(runs, "crisis", "Selling Rules, October 2007 to March 2009"),
               "attribution": split, "basis": basis, "attribution-low": from_low,
               "basis-low": basis_low, "attribution-2022": split22,
               "basis-2022": basis22,
               "relative": fig_relative(runs),
               "latest": fig_paths(runs, "latest", "Selling Rules, January to December 2026")}
    for key, (a, b, title) in EXAMPLES.items():
        sample = d[(d["size"] == SIZE) & (d.start == pd.Timestamp(a))].set_index("rule")
        for rule in NAMES:
            series = runs[rule, key]["series"]
            eq = series.equity.astype(float)
            if (len(eq) != 252 or scoring.window_kind(series.spot) != key.split("-")[0]
                    or pd.Timestamp(sample.loc[rule, "end"]) != pd.Timestamp(b)
                    or not np.allclose([eq.iloc[-1]/eq.iloc[0]-1, (1-eq/eq.cummax()).max()],
                                       sample.loc[rule, ["ret", "dd"]].to_numpy(float))):
                raise ValueError(f"{rule} in {key} disagrees with the window comparison")
        figures[key] = fig_paths(runs, key, f"{title} start, 252 trading sessions")
    for fig in [*figures.values(), by_rule]:
        strategy_trade_controls(fig)
        style_blind_roll(fig)
    # The comparison tables, drawn. Deferred, as that module imports this one's neighbours.
    from pipelines.put_hedge_levels import appendix_d
    figures.update(appendix_d(v))
    shared = dict(
        values=v, plotly_src="../assets/plotly.min.js", section_levels=(2, 3), sentence_titles=True,
        header_note=("Figures are fully interactive. Generated from "
                     "{source_link} by <code>python -m pipelines.put_hedging_v2_report</code> on "
                     "{built}."),
        footer_note=("Portfolio Manager. Put prices are modelled from historic implied volatility, "
                     "with a 2% cost on each purchase and early sale and no cost on SPY trades. All results are "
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
    _append(out, _SIZE_SCRIPT + FILTER_SCRIPT + ORDINAL_DATES + NARROW_TITLES)
    _append(extra, _BLOTTER_CSS + FILTER_SCRIPT + ORDINAL_DATES + NARROW_TITLES)
    return out


# ============================================================================
# SHARED WITH THE MAIN REPORT AND APPENDIX C (13-08, 2026-12-25). The case for selling a put early
# and buying SPY with the proceeds: what each rule traded in the crisis, what each unit of SPY then
# cost, and how each portfolio did from the low. Drawn once here, from the runs this page uses, so
# that three pages cannot show three versions. The Quant Guild rule stays on this page only.
# ============================================================================
# What the charts open on. The blind roll beside the 8% sale kept in cash isolates selling early. The
# cost basis adds the same sale reinvested, which is the strategy itself.
# Since 2026-12-26 (user) the first chart opens on the sale reinvested in SPY, the strategy followed,
# and the version kept in cash waits in the legend.
MOTIVATION_OPEN = ("blind roll", "all at 8%, SPY")
BASIS_OPEN = ("V1, cash", "all at 8%, SPY")
# The attribution opens on all three (2026-12-26, user). The strategy itself is drawn in full. Beside
# it stands the unrealised gain on SPY of the same sale kept in cash, which is smaller because no SPY
# was bought. The blind roll shows its total alone.
RETURN_OPEN = {"blind roll": ("total",), "V1, cash": ("total", "underlying|unrealised"),
               "all at 8%, SPY": ("total", "realised total", "underlying|realised",
                                  "underlying|unrealised", "options|realised", "options|unrealised")}


@functools.lru_cache(maxsize=1)
def motivation():
    """``(figures, values)``: ``rules``, ``basis``, the attribution over ``recovery``, ``decline`` and
    ``whole``, and the numbers quoted with them."""
    # Fourteen short runs, quicker one after another than starting worker processes.
    runs = {(r, p): path((r, p)) for r in NAMES for p in ("crisis", "recovery")}
    colours = {NAMES[r]: COLOUR[r] for r in NAMES}
    named = by_name(runs, "recovery")
    low = named[NAMES["blind roll"]]["series"]["spot"].astype(float).idxmin()
    size = f"{SIZE:.0%} size. In-sample. "
    figs = {"rules": fig_paths(runs, "crisis", "Selling Rules, October 2007 to March 2009",
                               visible=MOTIVATION_OPEN),
            "basis": gridfig.fig_cost_basis(
                named, colours, sweep.UNDERLYING, opened=[NAMES[r] for r in BASIS_OPEN],
                title="Effective Cost Basis of SPY, October 2007 to December 2010",
                sub=(size + "Effective cost basis = (starting capital less cash in hand) / SPY units "
                     "held, with open puts counted as nothing. Dashed upright: the low of SPY, "
                     f"{low.day} {low:%B %Y}."))}
    # ONE ATTRIBUTION OVER THREE PERIODS (2026-12-26, user), each its own figure behind a button.
    # Every one counts from its own first day, so all portfolios start at 1.0 and at no return. The
    # decline is the start of the whole period. The recovery cannot be cut from it, as each part has
    # to be restated in points of the value held at the low.
    day = f"{low.day} {low:%B %Y}"
    to_low = {n: sweep.slice_result(r, None, low) for n, r in named.items()}
    begun = "Counted from October 2007, when every portfolio held one unit of SPY{}. A point is 1% of that value."
    for key, button, cases, start, span, counted in (
            ("recovery", "Recovery, 2009 to 2010", named, low, "March 2009 to December 2010",
             "Counted from the low of SPY, with each rule holding what it held by then. A point is "
             "1% of each portfolio's value that day."),
            ("decline", "Decline, 2007 to 2009", to_low, None, "October 2007 to March 2009",
             begun.format(f", to the low on {day}")),
            ("whole", "Whole Period, 2007 to 2010", named, None, "October 2007 to December 2010",
             begun.format("") + f" Dashed upright: the low, {day}.")):
        figs[key] = as_tab(gridfig.fig_equity_and_attribution(
            cases, colours, sweep.UNDERLYING, opened=[NAMES[r] for r in RETURN_OPEN], start=start,
            shaded={NAMES[r]: parts for r, parts in RETURN_OPEN.items()},
            title=f"Value and Return Attribution, {span}",
            sub=(size + "Colour = selling rule. Areas: stronger = SPY, lighter = puts, solid = "
                 "realised, hatched = unrealised. " + counted)), "attribution", button)
    for key in ("basis", "whole"):
        figs[key].add_vline(x=low, row="all", col=1,
                            line=dict(color=theme.INK, width=1.2, dash="dash"))
    for fig in figs.values():
        strategy_trade_controls(fig)
        style_blind_roll(fig)

    v = {"m_low_day": f"{low.day} {low:%B %Y}"}
    v["m_recovery_table"], back = recovery_table(named, low)
    v["m_basis_table"] = basis_table(named, low)
    keys = {"blind roll": "blind", "V1, cash": "cash", "all at 8%, SPY": "spy8",
            "all at 5%, SPY": "spy5", "step down, SPY": "down"}
    for rule, k in keys.items():
        crisis, long = runs[(rule, "crisis")], runs[(rule, "recovery")]
        c = cost_basis(long["series"], long["blotter"], sweep.UNDERLYING)
        v.update({f"m_{k}_crisis_ret": report._pct(crisis["ret"], True),
                  f"m_{k}_crisis_loss": report._pct(-crisis["ret"]),
                  f"m_{k}_crisis_dd": report._pct(crisis["dd"]),
                  f"m_{k}_units_max": f"{c.units.max():.2f}", f"m_{k}_units_low": f"{c.units[low]:.2f}",
                  f"m_{k}_units_end": f"{c.units.iloc[-1]:.2f}",
                  f"m_{k}_basis_low": f"{c.basis[low]:.0f}", f"m_{k}_basis_min": f"{c.basis.min():.0f}",
                  f"m_{k}_basis_end": f"{c.basis.iloc[-1]:.0f}",
                  f"m_{k}_long_ret": report._pct(long["ret"], True),
                  # Quoted after "gained" and "cost", so without their signs.
                  f"m_{k}_low_gain": report._pct(back[NAMES[rule]]["gain"])})
        puts = hedge_attribution(long["series"], long["blotter"], sweep.UNDERLYING, low).iloc[-1]
        v[f"m_{k}_low_puts"] = f"{-puts['options']:.1f}"
    any_run = runs[("blind roll", "recovery")]
    v.update({"m_spy_crisis_loss": report._pct(-runs[("blind roll", "crisis")]["spy_ret"]),
              "m_spy_crisis_dd": report._pct(runs[("blind roll", "crisis")]["spy_dd"]),
              "m_spy_long_ret": report._pct(any_run["spy_ret"], True),
              "m_spy_start": f"{any_run['series']['spot'].iloc[0]:.0f}",
              "m_spy_low_gain": report._pct(back["SPY only"]["gain"])})
    return figs, v


def lead():
    """The main report's first chart, which is the comparison that opens this page, opened on
    ``LEAD_RULES``. Then that comparison whole, for its limitations, and the numbers quoted beside them."""
    levels = measure_outcomes(window_table(), report._spy_window()[0])
    at = levels[(levels.market == "All") & (levels.rule == "all at 8%, SPY")].set_index(["measure", "outcome"])
    ahead = lambda m, o: (at.value[m, o] > at.spy[m, o]) == LEVELS[m]["high"]  # noqa: E731
    # What the write-up says of the strategy followed: ahead of SPY at the median on all but ending
    # equity, and at the worst tenth on all but the score.
    if [ahead(m, o) for o in ("Median", "Worst 10%") for m in ("score", "dd", "equity")] != [
            True, True, False, False, True, True]:
        raise ValueError("the strategy followed has crossed one of SPY's lines: reread the primary results")
    fig = fig_measures(levels, opened=LEAD_RULES, markets=("All",), height=theme.STACKED_FIGURE_HEIGHT[3],
                       title="The Strategy Followed against SPY and a Blind Roll, over One Year")
    return style_blind_roll(fig), style_blind_roll(fig_measures(levels)), measure_values(levels)


def excerpt():
    """The few numbers the main report quotes from this page."""
    d = window_table()
    table = d.groupby(["rule", "size"]).apply(measures, include_groups=False)
    key = {"V1, cash": "v1", "step down, SPY": "down", "all at 8%, SPY": "all8",
           "step 8%, SPY": "down8", "blind roll": "blind"}
    jobs = [(r, p) for r in key for p in ("crisis", "full")]
    runs = list(map(path, jobs))
    spy_bad = d.drop_duplicates("start")["spy_dd"].quantile(.9) * 100
    v = {"d_n": str(d["start"].nunique()), "d_spy_bad": f"{spy_bad:.1f}%"}
    for rule, k in key.items():
        v[f"d_{k}_bad"] = f"{table.loc[(rule, SIZE), 'bad']:.1f}%"
        v[f"d_{k}_cost"] = f"{table.loc[(rule, SIZE), 'cost']:.1f}"
    for o in runs:
        k, p = key[o["rule"]], o["period"]
        v[f"d_{k}_{p}_ret"], v[f"d_{k}_{p}_dd"] = report._pct(o["ret"], True), report._pct(o["dd"])
        v[f"d_spy_{p}_ret"] = report._pct(o["spy_ret"], True)
    return v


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
