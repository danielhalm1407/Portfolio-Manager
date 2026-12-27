"""
MODELLED AGAINST LISTED PUTS — Appendix A.2 of the put-hedging report, docs/listed-put-prices/index.html (13-10).

THE QUESTION (2026-12-27, user)
-------------------------------
Every hedge result prices modelled puts. How closely does that model follow puts that were actually
listed? The cell script ``research/put_option_hedging/synthetic_vs_listed_put_prices.py`` pulled the
listed prices from IBKR. This page publishes the comparison, with the pricer as the report now uses it.

NOTHING IS FETCHED HERE
-----------------------
The listed prices are the daily closes that script saved on 7 December 2026, so the page rebuilds
without TWS. IBKR drops the history of an expired contract, so that file cannot be pulled again after
March 2027. The ES and NQ puts in it are left out, as the futures' own closes were never saved.

Run as a script:  ``python -m pipelines.listed_put_prices_report``
"""

import functools

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import pipelines.option_grid_figures as gridfig
import pipelines.option_grid_sweep as sweep
from pipelines.build_report import NARROW_TITLES, build_report
from pipelines.option_grid_extension import _md_table
from pipelines.site_paths import PROJECT_ROOT, RESEARCH_WRITEUPS
from portutils.analysis import put_price_check as ppc
from portutils.strategies.instruments.vol import SPIKE_SPEED
from portutils.viz import theme
from portutils.viz.legend_filters import FILTER_SCRIPT, TAB_SCRIPT, as_tab, enable, tag

WRITE_UP = RESEARCH_WRITEUPS / "listed_put_prices_report.md"
OUT_PATH = PROJECT_ROOT / "docs" / "listed-put-prices" / "index.html"
PROCESSED = PROJECT_ROOT / "data" / "processed"
LISTED = PROCESSED / "listed_put_bars_20261207.parquet"

# (underlying, multiple of its price on 27 October, strike, IBKR contract id). Strikes as recorded in
# research/data_inspection/ibkr_options_probe.md. The at-the-money QQQ and SMH puts are in the file too,
# but their strikes were not written down, so they are not used.
PUTS = {"SPY 0.90×": ("SPY", 0.90, 695, 827057610), "SPY 1.00×": ("SPY", 1.00, 770, 826254591),
        "QQQ 0.90×": ("QQQ", 0.90, 650, 854763149), "SMH 0.90×": ("SMH", 0.90, 500, 869081082)}
EXPIRY = pd.Timestamp("2027-03-19")
# The sell-off, from just before the midterms to 20 November. The cell script's own window.
START, END = "2026-10-30", "2026-11-20"
# Only for backing a volatility out of a LISTED price: the market's rate and each ETF's approximate
# dividend yield, on an American tree. The model keeps the report's own rate and yield.
MARKET_RATE, MARKET_YIELD = 0.0385, {"SPY": 0.012, "QQQ": 0.006, "SMH": 0.004}
LINES = {"listed": "Listed put", "model": "Model used in this research",
         "plain": "Model without the limit on spikes"}


@functools.lru_cache(maxsize=None)
def paths(name):
    """One put, day by day: listed and modelled price, and the implied volatility behind each."""
    symbol, _multiple, strike, con_id = PUTS[name]
    listed = pd.read_parquet(LISTED)[f"{con_id}_MIDPOINT"].dropna()
    spot = pd.read_parquet(PROCESSED / "prices_long_history.parquet")[symbol]
    atm = pd.read_parquet(PROCESSED / "iv_long_history.parquet")[symbol].dropna()
    # A one-day error in IBKR's series (QQQ at 126% on 30 November) says nothing about the model, so
    # the model has no price that day. The published hedge is priced on SPY and is not affected.
    suspect = ppc.flag_iv_prints(atm.loc["2026-06-01":])
    atm = atm.drop(suspect.index[suspect])
    out = pd.DataFrame({"spot": spot, "listed": listed}).dropna()
    for key, speed in (("model", SPIKE_SPEED), ("plain", None)):
        path = ppc.synthetic_put_path(out["spot"], atm, strike, EXPIRY, rate=sweep.RATE,
                                      div_yield=sweep.DIV_YIELD, spike_speed=speed)
        out[key], out[f"iv_{key}"] = path["price"], path["iv_fed"]
    tau = path["tau"]
    out["iv_listed"] = [ppc.implied_vol_from_put(r.listed, r.spot, strike, tau.loc[t], rate=MARKET_RATE,
                                                 div_yield=MARKET_YIELD[symbol], american=True)
                        for t, r in out.iterrows()]
    return out


def fig_put(name):
    """Price above, implied volatility at the strike below, listed against modelled."""
    d = paths(name)
    symbol, multiple, strike, _ = PUTS[name]
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[.58, .42], vertical_spacing=.08,
                        subplot_titles=("Price of the put", "Implied volatility at its strike"))
    # Orange is a put, as elsewhere. The listed price is what both models are measured against, so it
    # takes the reference colour. Blue is left for the underlying, which is not drawn.
    look = {"listed": dict(color=theme.INK, width=2.4), "model": dict(color=theme.CATEGORICAL[1], width=2.2),
            "plain": dict(color=theme.CATEGORICAL[1], width=1.5, dash="dot")}
    for key, label in LINES.items():
        for row, col, fmt in ((1, key, "$%{y:.2f}"), (2, f"iv_{key}", "%{y:.1%}")):
            fig.add_trace(tag(go.Scatter(
                x=d.index, y=d[col], name=label, mode="lines", line=look[key], showlegend=row == 1,
                hovertemplate=f"{label}: {fmt}<extra></extra>"), key, key=key if row == 1 else None),
                row=row, col=1)
    fig.add_vrect(x0=START, x1=END, fillcolor=theme.MUTED, opacity=.15, line_width=0)
    fig.update_yaxes(tickprefix="$", row=1, col=1)
    fig.update_yaxes(tickformat=".0%", row=2, col=1)
    fig.update_layout(height=640)
    gridfig._set_title(fig, f"{symbol} put struck at {multiple:.2f}×, listed and modelled",
                       f"Strike ${strike}, expiring 19 March 2027. The shaded band is the sell-off from 30 October "
                       "to 20 November 2026. Listed prices are quote midpoints, before any bid/ask cost.")
    gridfig.apply_bottom_legend(fig, gap=.1, margin_b=90)
    enable(fig, d.index)
    return as_tab(fig, "listed-put", name)


def values():
    """Every number in the write-up, and a check that its sentences still hold."""
    v, change, rows = {}, {}, []
    for name in PUTS:
        d = paths(name)
        c = {k: ppc.window_change(d[k], START, END) for k in LINES}
        change[name] = {k: x["change"] for k, x in c.items()}
        slug = name.lower().replace("×", "").replace(".", "").replace(" ", "_")
        for k, x in c.items():
            v[f"{slug}_{k}"] = f"{x['change']:.0%}"
        ratio = (d["model"] / d["listed"]).dropna()
        v[f"{slug}_ratio"] = f"{ratio.median():.2f}"
        v[f"{slug}_error"] = f"{(ratio - 1).abs().mean():.0%}"
        rows.append([name, *(f"${c[k][e]:.2f}" for k in ("listed", "model") for e in ("start", "end")),
                     *(f"{c[k]['change']:+.0%}" for k in LINES)])
    v["table"] = _md_table(
        ["Put", "Listed, 30 October", "Listed, 20 November", "Modelled, 30 October", "Modelled, 20 November",
         "Listed Change", "Modelled Change", "Modelled Change without the Limit"], rows)
    v["days"] = str(len(paths("SPY 0.90×")))
    gap = lambda n, k="model": abs(change[n][k] - change[n]["listed"])  # noqa: E731
    spy, atm, qqq, smh = (change[n] for n in PUTS)
    claims = {
        "the fitted put is matched closely": gap("SPY 0.90×") < .10,
        "the limit improves the fitted put": gap("SPY 0.90×") < gap("SPY 0.90×", "plain"),
        "the at-the-money put is understated, more so with the limit": atm["model"] < atm["plain"] < atm["listed"],
        "QQQ is overstated, less so with the limit": qqq["listed"] < qqq["model"] < qqq["plain"],
        "SMH is overstated, more so with the limit": smh["listed"] < smh["plain"] < smh["model"],
        "SMH is priced too low every day": (paths("SMH 0.90×")["model"] < paths("SMH 0.90×")["listed"]).all()}
    wrong = [k for k, ok in claims.items() if not ok]
    if wrong:
        raise ValueError(f"reread the write-up, no longer true: {wrong}")
    return v


def build(show_values=False):
    v = values()
    if show_values:
        print("\n".join(f"{k} = {x}" for k, x in v.items()))
        return None
    figures = {f"put-{i}": fig_put(name) for i, name in enumerate(PUTS)}
    out = build_report(
        figures=figures, write_up=WRITE_UP, out_path=OUT_PATH, figure_at={}, values=v, sentence_titles=True,
        plotly_src="../assets/plotly.min.js", section_levels=(2, 3), appendix="Appendix A.2",
        hub_href="../probing/index.html",
        hub_label="Appendix A, Testing option price dynamics over recent drawdowns",
        header_note=("Figures are fully interactive. Generated from {source_link} by "
                     "<code>python -m pipelines.listed_put_prices_report</code> on {built}."),
        footer_note=("Portfolio Manager. Listed prices are daily quote midpoints from IBKR, and modelled prices "
                     "use its implied volatility for each underlying."))
    page = out.read_text(encoding="utf-8")
    out.write_text(page.replace("</body>", FILTER_SCRIPT + NARROW_TITLES + TAB_SCRIPT + "</body>"),
                   encoding="utf-8")
    return out


if __name__ == "__main__":
    import sys
    built = build(show_values="--values" in sys.argv)
    if built:
        print(f"wrote {built} ({built.stat().st_size / 1024:.0f} KB)")
