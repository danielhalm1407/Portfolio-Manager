"""The console's main chart: cumulative return attribution, rebased at a chosen start date.

Built on ``analysis.performance.ReturnAttribution`` rather than re-deriving the maths: the
weights x returns identity, the wealth scaling that makes legs sum to the book's change, and
the group roll-up all live there already. This module only slices the window, maps tickers to
themes and draws.

REBASING. The window is sliced BEFORE returns are computed, so the first bar inside [start, end]
has no return and every series starts at exactly 0. Moving the start date therefore re-anchors
every line, which is what the date controls on the page are for.

THREE DRAWING MODES (stacked added at the 10-02 checkpoint 2026-12-06; pnl added 2026-12-07):
  stack  the hedge_sleeves.py picture — each leg's cumulative contribution as a FILLED band,
         positive contributions stacked upwards from zero and negative ones downwards
         (make_level_figure's 'stack_split_sign'), with the book's total as a line on top.
         Re-implemented here on a real date axis: make_level_figure plots against an integer
         row axis (see STATE.md's deferred plotting issue), which a re-periodable chart cannot use.
  lines  one line per leg, plus the total and the benchmark.
  pnl    each leg split into REALISED (solid fill, stacked first, nearest zero) and UNREALISED
         (a lighter fill of the same colour, stacked outside it), from console.pnl_split; a solid
         line at the realised total and a dashed line at realised + unrealised.

HIDDEN TICKERS (2026-12-07): ``hidden`` removes single tickers from the drawn legs in either
grouping. A theme band is then the sum of its VISIBLE members' contributions (cum_col is additive,
so with nothing hidden it equals cum_grouped exactly). The book total line is still the WHOLE
book: hiding a ticker changes what is shown, not what the book did.

UNITS: "pct" (percent of starting value), "usd" (the same on the book's notional), "index"
(base 100). Index is percent shifted by 100, so in stack mode the bands are stacked on an
invisible base series at 100 rather than at zero.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from portutils.analysis.performance import ReturnAttribution
from portutils.viz.theme import INK, GRID, PAPER_BG, PLOT_BG, split_fill

from .hedge import HEDGE_COLOUR
from .metrics import window
from .pnl_split import realised_unrealised
from .themes import group_map

TOTAL = "Book total"
# The "money put in" band (2026-12-07): a neutral grey, so it never reads as a theme's return.
INVESTED_COLOUR = "#8b949e"

# The cash movement markers (user, 2026-12-29): legend name -> (symbol, colour). The same shapes and
# colours as the finance dashboard's Trading 212 chart, so the two pages read alike: diamonds for
# money crossing the account's edge (hollow = out), triangles for cash swapped with investments.
CASH_MOVES = {"Deposits": ("diamond", "#1a7f37"), "Withdrawals": ("diamond-open", "#9b51e0"),
              "All purchases": ("triangle-up", "#3987e5"), "All sales": ("triangle-down", "#ee7fb4")}

# The console's hover labels: near-black box, light text (user, 2026-12-07). Console-only; the
# published figures keep theme.HOVER_BG / HOVER_FG (white box, dark text).
CONSOLE_HOVER_BG = "#0d1117"
CONSOLE_HOVER_FG = "#f0f0f0"

# The date line every console hover label opens with (user, 2026-12-13): with hovermode
# "closest" each label stands alone, so the spike line was the only cue to the day being read.
# Same "%d %b %Y" form as the cash chart and the trade markers already use.
HOVER_DATE = "%{x|%d %b %Y}<br>"


def invested_cash_figure(cash: pd.DataFrame | None, start, end) -> go.Figure:
    """Cash deployed since January 2025, retaining that anchor when the window changes.

    The console's return/%/$ controls do not convert this into performance: these are actual
    GBP cash amounts, not the model book's $1M notional. Keep the axis and hover explicit.
    """
    fig = go.Figure()
    if cash is not None:
        visible = cash.loc[pd.Timestamp(start):pd.Timestamp(end)]
        for column, colour in zip(["Net deposits (GBP)", "Deposits (GBP)", "Withdrawals (GBP)"],
                                  ["#7eb8f7", "#3fb950", "#f85149"]):
            fig.add_trace(go.Scatter(x=visible.index, y=visible[column], name=column,
                                    mode="lines", line={"color": colour, "shape": "hv"},
                                    hovertemplate="%{x|%d %b %Y}<br>£%{y:,.2f}<extra>%{fullData.name}</extra>"))
    fig.update_layout(template="plotly_dark", paper_bgcolor=PAPER_BG, plot_bgcolor=PLOT_BG,
                      margin={"l": 65, "r": 20, "t": 50, "b": 35},
                      yaxis_title="Cash invested (GBP)",
                      legend={"orientation": "h", "y": 1.14}, hovermode="x unified")
    fig.add_annotation(text="Cash invested, not market value or P&L", x=0.5, y=1.02,
                       xref="paper", yref="paper", showarrow=False, font={"color": "#d29922"})
    return fig


def _rgb(hexcol: str) -> tuple[int, int, int]:
    h = hexcol.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def shade(hexcol: str, i: int, n: int) -> str:
    """The i-th of n shades of one theme colour, for per-ticker series inside a theme.

    Spread from darker to lighter around the theme colour, so tickers of one theme read as a
    family yet stay distinguishable. One ticker gets the theme colour itself.
    """
    if n <= 1:
        return hexcol
    t = -0.35 + 0.7 * i / (n - 1)          # -0.35 (darker) .. +0.35 (lighter)
    r, g, b = _rgb(hexcol)
    target = 255 if t > 0 else 0
    mix = lambda c: int(round(c + (target - c) * abs(t)))  # noqa: E731
    return "#{:02x}{:02x}{:02x}".format(mix(r), mix(g), mix(b))


def _rgba(hexcol: str, alpha: float) -> str:
    r, g, b = _rgb(hexcol)
    return f"rgba({r},{g},{b},{alpha})"


def leg_shades(theme_map: pd.DataFrame, colours: dict, held) -> dict[str, str]:
    """Ticker -> its shade of its theme colour, for the tickers of a book.

    The i-th held member of a theme (in the theme map's display order) gets shade i of n. Shared
    by the chart's "By ticker" bands and the watch list's colour dots, so they always agree.
    """
    held = set(held)
    out = {}
    for g, m in group_map(theme_map).items():
        m = [t for t in m if t in held]
        for i, t in enumerate(m):
            out[t] = shade(colours.get(g, "#888888"), i, len(m))
    return out


def series_names(weights: dict, theme_map: pd.DataFrame, group: str = "theme",
                 benchmark: str | None = "SPY") -> list[str]:
    """Every series the chart can draw, for the series picker: legs, the total, the benchmark."""
    held = [t for t in weights]
    if group == "ticker":
        legs = held
    else:
        legs = [g for g, m in group_map(theme_map).items() if any(t in held for t in m)]
    return legs + [TOTAL] + ([f"{benchmark} (benchmark)"] if benchmark else [])


def holdings_value_figure(values: pd.DataFrame, total: pd.Series, theme_map: pd.DataFrame, *,
                          colours: dict[str, str] | None = None, mode: str = "stack",
                          group: str = "theme", series: list[str] | None = None, hidden=None,
                          sign: str = "£", label: str = "GBP") -> go.Figure:
    """What each theme (or ticker) is worth by day, and the whole book's value (user, 2026-12-29).

    The "Value £" / "Value $" companion of ``sleeve_figure``: the same legs, colours, series picker
    and unticked tickers, so switching units changes the measure and nothing else. ``values`` is
    day x ticker market value (the rebuild's values_gbp.csv, already converted for dollars) and
    ``total`` the recorded holdings value. The bands need no attribution: a holding's value is its
    units x price, so with nothing hidden they add up to the total exactly.

    ``mode``: "stack" (and "pnl", which has no meaning for a value) fills bands, "lines" draws one
    line per leg, "compare" draws the total alone, as the page did before.
    """
    colours, hidden = colours or {}, set(hidden or ())
    want = (lambda name: True) if series is None else (lambda name: name in series)
    # A ticker sold before the window, or bought after it, is worth nothing on every day here.
    held = [t for t in values.columns if values[t].abs().max() > 0]
    groups = {g: [t for t in m if t in held] for g, m in group_map(theme_map).items()}
    groups = {g: m for g, m in groups.items() if m}
    if group == "ticker":
        # In theme order, so a theme's shades sit together in the stack.
        legs = {t: values[t] for m in groups.values() for t in m if t not in hidden}
        leg_colour = leg_shades(theme_map, colours, held)
    else:
        members = {g: [t for t in m if t not in hidden] for g, m in groups.items()}
        legs = {g: values[m].sum(axis=1) for g, m in members.items() if m}
        leg_colour = {g: colours.get(g, "#888888") for g in legs}
    fig = go.Figure()
    for name, v in legs.items():
        if mode == "compare" or not want(name):
            continue
        # Hover: the leg's value and its share of the book on that day.
        share = (100.0 * v / total.where(total > 0)).fillna(0.0)
        colour = leg_colour.get(name, "#888888")
        hover = dict(customdata=pd.DataFrame({"v": v, "s": share}).to_numpy(),
                     hovertemplate=name + ": " + sign + "%{customdata[0]:,.0f}"
                                   " (%{customdata[1]:.1f}% of holdings)<extra></extra>")
        if mode == "lines":
            fig.add_trace(go.Scatter(x=v.index, y=v, name=name, mode="lines",
                                     line=dict(color=colour, width=2), **hover))
        else:
            _add_split_band(fig, v, dict(name=name, legendgroup=name, mode="lines",
                                         line=dict(width=0.5, color=colour),
                                         fillcolor=_rgba(colour, 0.75)), lead=hover)
    # Always drawn, and always called "Holdings value": the trade markers sit on this line.
    fig.add_trace(go.Scatter(x=total.index, y=total, name="Holdings value", mode="lines",
                             line=dict(color=INK, width=2.5),
                             hovertemplate="Holdings value: " + sign + "%{y:,.0f}<extra></extra>"))
    _style(fig, "gbp", 0.0, "", "Holdings Value")
    # _style only knows the pound here, so the axis takes the currency the page asked for.
    return fig.update_yaxes(title_text=f"Holdings Value ({label})", tickprefix=sign)


def sleeve_figure(prices: pd.DataFrame, weights: dict, theme_map: pd.DataFrame,
                  start, end, *, colours: dict[str, str] | None = None,
                  benchmark: str | None = "SPY", title: str = "", mode: str = "lines",
                  group: str = "theme", units: str = "pct", notional: float = 1_000_000.0,
                  series: list[str] | None = None, weights_frame: pd.DataFrame | None = None,
                  shift_weights: bool = False, overlays: list[str] | None = None,
                  total_label: str = "Book total", hedge: pd.DataFrame | None = None,
                  hedge_label: str = "Put hedge", hidden=None,
                  pnl_hidden: dict | None = None,
                  trade_days: pd.DataFrame | None = None,
                  book_returns: dict | None = None) -> go.Figure:
    """Cumulative contribution per leg (theme or ticker), the book total, and a benchmark.

    ``weights`` is a constant weight vector (beginning-of-period model weights, so no shift).
    ``weights_frame`` (10-02.2), when given, REPLACES it with a full weight path — a drifting
    buy-and-hold or periodically rebalanced book from ``drift_weights``, or a recorded path
    (pass ``shift_weights=True`` for that: recorded weights are post-trade).
    ``series`` restricts which series are drawn (None = all); names as ``series_names`` gives.
    ``overlays`` (10-02.1) are instruments drawn as their OWN return line over the attribution,
    never as a band: an instrument the book does not hold contributes nothing to it.
    ``hedge`` (10-05) is ``console.hedge.hedge_band``'s frame for this window: the put programme's
    cumulative contribution in percent points. It is drawn as one more band (stack) or line
    (lines), the book total INCLUDES it, and the unhedged total is drawn dashed beside it.
    ``trade_days`` (2026-12-07) is ``pnl_split.trade_day_mask`` for a book with real fills: the
    "pnl" mode then realises only on a recorded sale (see pnl_split's RECORDED BOOKS note).
    ``book_returns`` (plan 10-07) is the page's ``_book_returns`` dict for a book with its own
    fills ledger. Its ``contrib`` / ``total`` (money-weighted or gross, percent points) REPLACE the
    weight-path attribution, and its ``pnl_real`` / ``pnl_unreal`` replace the weight-path
    realised / unrealised split, so both come from the actual fills. Time-weighted leaves
    ``contrib`` None and the attribution unchanged.
    """
    colours = colours or {}
    w = window(prices, start, end)
    # fill_method=None: the explicit ffill states the choice (carry a holiday gap's last
    # close) instead of leaning on pandas' deprecated implicit pad.
    rets = w.ffill().pct_change(fill_method=None).fillna(0.0)

    if weights_frame is not None:
        wf = weights_frame.reindex(rets.index).fillna(0.0)
        held = [t for t in wf.columns if t in rets.columns]
        wts = wf[held]
    else:
        held = [t for t in weights if t in rets.columns]
        wts = pd.DataFrame({t: float(weights[t]) for t in held}, index=rets.index)
    groups = {g: [t for t in m if t in held] for g, m in group_map(theme_map).items()}
    groups = {g: m for g, m in groups.items() if m}
    want = (lambda name: True) if series is None else (lambda name: name in series)

    # "P&L £" (2026-12-07) needs the book's own per-day denominator: percent points x scale
    # is pounds, exactly the P&L (or money put in) each band stands for. Without the book's
    # figures there is nothing to scale by, so the chart falls back to percent.
    scale = book_returns.get("scale") if book_returns else None
    if units == "gbp" and scale is None:
        units = "pct"

    # Unit conversion of a cumulative-contribution series that is in percent points.
    def conv(s: pd.Series, level: bool) -> pd.Series:
        if units == "usd":
            return s / 100.0 * notional
        if units == "gbp":
            return s * scale.reindex(s.index).ffill().bfill()
        if units == "index" and level:
            return s + 100.0
        return s

    fig = go.Figure()
    if held and groups:
        res = ReturnAttribution(wts, rets[held], group_map=groups,
                                shift_weights=shift_weights).run()
        # cum_* are in wealth-index units on a base of 100, i.e. already percent points.
        # Tickers the watch list has unticked are left out of the drawn legs (see HIDDEN TICKERS).
        hidden = set(hidden or ())
        visible = [t for t in held if t not in hidden]
        members = {g: [t for t in m if t not in hidden] for g, m in groups.items()}
        members = {g: m for g, m in members.items() if m}

        def by_leg(per_ticker: pd.DataFrame) -> pd.DataFrame:
            # A per-ticker frame regrouped into the drawn legs: the visible tickers themselves,
            # or each theme's visible members summed. Used for contribution AND for the pnl split,
            # so the two always describe the same legs.
            if group == "ticker":
                return per_ticker[visible]
            return pd.DataFrame({g: per_ticker[m].sum(axis=1) for g, m in members.items()},
                                index=per_ticker.index)

        # The book's own money-weighted / gross contributions when given (plan 10-07), else the
        # time-weighted attribution of the weight path. Both are percent points per ticker.
        own = book_returns if book_returns and book_returns.get("contrib") is not None else None
        cum_col = (own["contrib"].reindex(index=res.cum_col.index, columns=res.cum_col.columns)
                   .ffill().fillna(0.0) if own else res.cum_col)
        book_total = (own["total"].reindex(res.wealth_change.index).ffill().fillna(0.0)
                      if own else res.wealth_change)
        legs = by_leg(cum_col)
        if group == "ticker":
            # Each ticker in its own shade of its theme's colour, so a theme reads as a family.
            # The same function colours the watch list's dots, so a row maps onto its band.
            leg_colour = leg_shades(theme_map, colours, held)
        else:
            leg_colour = {g: colours.get(g, "#888888") for g in groups}
        legs = legs[[c for c in legs.columns if want(c)]]
        fmt = _hover_fmt(units)

        if mode in ("stack", "pnl"):
            base = 100.0 if units == "index" else 0.0
            for grp in ("pos", "neg"):
                if base and (mode != "pnl" or (pnl_hidden or {}).get("presentation") != "lines"):
                    # Invisible floor at 100 for each stack, so the bands rise and fall from
                    # the index base rather than from zero.
                    fig.add_trace(go.Scatter(x=legs.index, y=[base] * len(legs), stackgroup=grp,
                                             line=dict(width=0), fillcolor="rgba(0,0,0,0)",
                                             hoverinfo="skip", showlegend=False))
            for c in (legs.columns if mode == "stack" else []):
                v = conv(legs[c], level=False)
                col = leg_colour.get(c, "#888888")
                # Split by sign each bar: the positive part stacks up, the negative part down.
                # Hover sits on the first half drawn and reports the leg's FULL value.
                _add_split_band(fig, v, dict(name=c, legendgroup=c, mode="lines",
                                             line=dict(width=0.5, color=col),
                                             fillcolor=_rgba(col, 0.75)),
                                lead=dict(customdata=v.values,
                                          hovertemplate=c + ": " + fmt + "<extra></extra>"))
        else:
            for c in legs.columns:
                v = conv(legs[c], level=True)
                fig.add_trace(go.Scatter(
                    x=v.index, y=v, name=c, mode="lines",
                    line=dict(color=leg_colour.get(c), width=2), customdata=v.values,
                    hovertemplate=c + ": " + fmt + "<extra></extra>",
                ))
        # The put hedge (10-05): one more leg. Aligned to the attribution's dates and carried
        # forward over any date the underlying did not trade, so it adds bar by bar to the total.
        hedge_pct = None
        if hedge is not None and len(hedge) and mode != "pnl":
            hedge_pct = hedge["pct"].reindex(legs.index).ffill().fillna(0.0)
            # Hover: the hedge's value, the rule's state (hedged / flat) and the premium spent so
            # far in the window, so a negative band reads as "premium paid" rather than a loss.
            state = hedge["state"].reindex(legs.index).ffill().fillna("—")
            prem = hedge["premium"].reindex(legs.index).ffill().fillna(0.0)
            v = conv(hedge_pct, level=(mode != "stack"))
            hover = [f"{hedge_label}: {_fmt_value(x, units)} · {st} · premium "
                     f"{_fmt_value(-pm / 100.0 * notional if units == 'usd' else -pm, units)}"
                     for x, st, pm in zip(v.values, state.values, prem.values)]
            if mode == "stack":
                # Same sign split as the theme bands, so the hedge lifts the stack in a sell-off
                # and sits below zero while it is only costing premium.
                fig.add_trace(go.Scatter(
                    x=v.index, y=v.clip(lower=0), name=hedge_label, legendgroup="hedge",
                    stackgroup="pos", mode="lines", line=dict(width=0.5, color=HEDGE_COLOUR),
                    fillcolor=_rgba(HEDGE_COLOUR, 0.85), text=hover,
                    hovertemplate="%{text}<extra></extra>"))
                fig.add_trace(go.Scatter(
                    x=v.index, y=v.clip(upper=0), name=hedge_label, legendgroup="hedge",
                    stackgroup="neg", mode="lines", line=dict(width=0.5, color=HEDGE_COLOUR),
                    fillcolor=_rgba(HEDGE_COLOUR, 0.85), showlegend=False, hoverinfo="skip"))
            else:
                fig.add_trace(go.Scatter(
                    x=v.index, y=v, name=hedge_label, mode="lines",
                    line=dict(color=HEDGE_COLOUR, width=2), text=hover,
                    hovertemplate="%{text}<extra></extra>"))
        if mode == "pnl":
            _add_pnl_split(fig, w[held], wts, shift_weights, by_leg, list(legs.columns),
                           leg_colour, conv, units, notional, pnl_hidden, trade_days,
                           book_pnl=(book_returns if book_returns else None))
        # MONEY PUT IN (2026-12-07, "Start value" basis): its own grey band beneath the
        # returns, and a dashed line for the whole change in value, so "the book is 5k larger"
        # reads as "3k put in, 2k returns" with the returns split by leg above it.
        # Drawn in "pnl" mode too (user, 2026-12-07): the realised / unrealised split explains
        # the returns, and without this band the picture left out the money that moved the
        # value. There it stacks outside the realised and unrealised bands (Plotly stacks in
        # the order traces are added), or, with the "Compare lines" presentation, is a line.
        invested = book_returns.get("invested") if book_returns else None
        pnl_lines = mode == "pnl" and (pnl_hidden or {}).get("presentation") == "lines"
        if invested is not None:
            as_band = mode == "stack" or (mode == "pnl" and not pnl_lines)
            inv = conv(invested.reindex(legs.index).ffill().fillna(0.0), level=not as_band)
            text = [f"Money put in: {_fmt_value(x, units)}" for x in inv.values]
            if as_band:
                _add_split_band(fig, inv, dict(name="Money put in (buys − sales)",
                                               legendgroup="invested", mode="lines",
                                               line=dict(width=0.5, color=INVESTED_COLOUR),
                                               fillcolor=_rgba(INVESTED_COLOUR, 0.55)),
                                lead=dict(text=text, hovertemplate="%{text}<extra></extra>"))
            else:
                fig.add_trace(go.Scatter(x=inv.index, y=inv, name="Money put in (buys − sales)",
                                         mode="lines", line=dict(color=INVESTED_COLOUR, width=2),
                                         text=text, hovertemplate="%{text}<extra></extra>"))
            change = conv(book_total + invested.reindex(book_total.index).ffill().fillna(0.0),
                          level=True)
            fig.add_trace(go.Scatter(
                x=change.index, y=change, name="Change in value", mode="lines",
                line=dict(color=INK, width=1.5, dash="dot"),
                text=[f"Change in value: {_fmt_value(x, units)}" for x in change.values],
                hovertemplate="%{text}<extra></extra>"))
        if want(TOTAL) and mode != "pnl":
            if hedge_pct is not None:
                # The unhedged book, dashed, so the hedge's effect is the gap between two lines.
                v = conv(book_total, level=True)
                fig.add_trace(go.Scatter(
                    x=v.index, y=v, name=f"{total_label} (unhedged)", mode="lines",
                    line=dict(color=INK, width=1.5, dash="dash"), customdata=v.values,
                    hovertemplate="Unhedged: " + _hover_fmt(units) + "<extra></extra>",
                ))
            # The book's own total, so the stack can be read against it. With a hedge on, this is
            # the HEDGED book: the unhedged return plus the hedge band, as hedged_book defines it.
            v = conv(book_total + (hedge_pct if hedge_pct is not None else 0.0), level=True)
            fig.add_trace(go.Scatter(
                x=v.index, y=v, name=total_label, mode="lines", line=dict(color=INK, width=3),
                customdata=v.values, hovertemplate="Book: " + _hover_fmt(units) + "<extra></extra>",
            ))
    # Overlays: each a thin dotted return line in its theme's colour.
    _add_return_lines(fig, w, overlays or [], theme_map, colours, units, notional, dotted=True)
    bname = f"{benchmark} (benchmark)" if benchmark else None
    if benchmark and benchmark in w.columns and want(bname):
        b = w[benchmark].dropna()
        if not b.empty:
            v = conv((b / b.iloc[0] - 1.0) * 100.0, level=True)
            fig.add_trace(go.Scatter(
                x=v.index, y=v, name=bname, mode="lines",
                line=dict(color=colours.get("Benchmarks", "#9aa4b2"), width=1.5, dash="dash"),
                customdata=v.values,
                hovertemplate=benchmark + ": " + _hover_fmt(units) + "<extra></extra>",
            ))

    # Hover text is FORMATTED HERE, in Python, rather than by a d3 format inside the template:
    # on stacked (stackgroup) traces in unified hover, Plotly ignored "%{customdata:+.2f}" and
    # printed the raw float (6.0387965002...%). A pre-formatted string cannot be re-formatted.
    for tr in fig.data:
        if tr.customdata is not None and tr.hovertemplate:
            tr.text = [_fmt_value(x, units) for x in tr.customdata]
            tr.hovertemplate = tr.hovertemplate.replace(_hover_fmt(units), "%{text}")
            tr.customdata = None

    return _style(fig, units, notional, title, "cumulative contribution")


def _add_split_band(fig, v: pd.Series, common: dict, lead: dict) -> None:
    # ============================================================================
    # ONE BAND, SPLIT BY SIGN: the positive half stacks upward ("pos"), the negative half
    # downward ("neg"). A half with no non-zero value is NOT drawn (2026-12-07): the personal
    # portfolio's ticker chart had 628 traces, 278 of them all-zero halves of tickers not held in
    # the window, and drawing them made every click slow. A band that is zero throughout draws
    # nothing at all. `lead` (legend entry, hover text, group title) goes on the first half drawn.
    # ============================================================================
    halves = [(stack, part) for stack, part in (("pos", v.clip(lower=0)), ("neg", v.clip(upper=0)))
              if (part.abs() > 1e-12).any()]
    for i, (stack, part) in enumerate(halves):
        extra = lead if i == 0 else dict(showlegend=False, hoverinfo="skip")
        if i == 0 and "legendgrouptitle" in lead and common.get("name") != "realised":
            # Only one part of a leg carries the group title; realised does when it is drawn.
            extra = {k: val for k, val in lead.items() if k != "legendgrouptitle"}
        fig.add_trace(go.Scatter(x=part.index, y=part, stackgroup=stack, **common, **extra))


def _add_pnl_split(fig, prices, wts, shift_weights, by_leg, legs, leg_colour, conv, units,
                   notional, pnl_hidden=None, trade_days=None, book_pnl=None) -> None:
    # ============================================================================
    # THE REALISED / UNREALISED PICTURE ("pnl" mode).
    # Two stacks of the same leg colours: every leg's REALISED band first (solid fill, nearest
    # zero), then every leg's UNREALISED band (a lighter fill) outside it. Plotly stacks traces
    # in the order they are added, which is what puts all realised bands beneath all unrealised
    # ones. A solid white line marks the realised total, a dashed one realised + unrealised.
    # ============================================================================
    # trade_days: a recorded book realises only on its real fills (None = every weight change).
    if book_pnl is not None:
        # The book's OWN realised / unrealised (plan 10-07), from its actual fills: a weight
        # that fell because money went into another holding realises nothing here at all.
        cols = list(wts.columns)
        real_t = book_pnl["pnl_real"].reindex(index=wts.index, columns=cols).ffill().fillna(0.0)
        unreal_t = book_pnl["pnl_unreal"].reindex(index=wts.index, columns=cols).ffill().fillna(0.0)
    else:
        real_t, unreal_t = realised_unrealised(prices, wts, shift_weights=shift_weights,
                                               trade_days=trade_days)
    # Parts switched off from the watch list's R / U buttons count as zero: a theme band is then
    # the sum of the parts still shown, and the total lines move with them.
    for frame, part in ((real_t, "realised"), (unreal_t, "unrealised")):
        off = [t for t in (pnl_hidden or {}).get(part, []) if t in frame.columns]
        frame[off] = 0.0
    # Regroup into the drawn legs (themes, or visible tickers) and keep the picker's choice.
    real, unreal = by_leg(real_t)[legs], by_leg(unreal_t)[legs]
    for kind, frame in (("realised", real), ("unrealised", unreal)):
        for c in frame.columns:
            v = conv(frame[c], level=False)
            col = leg_colour.get(c, "#888888")
            text = [f"{c} {kind}: {_fmt_value(x, units)}" for x in v.values]
            # Realised: a solid fill. Unrealised: the SAME colour as a diagonal hatch over a faint
            # tint, so the two read apart even for a dark shade on the dark background, where a
            # lower opacity alone looked almost identical.
            # (The recipe is theme.split_fill, shared with the strategy attributions.)
            fill = split_fill(col, kind)
            # Same sign split as the stacked mode; hover on the positive trace with the full value.
            # Legend: one GROUP per leg, titled with the leg's name, holding two items,
            # "realised" and "unrealised". Clicking the title toggles the whole leg; clicking an
            # item toggles that part only (legend.groupclick = "toggleitem", set below). Each part
            # is drawn as two traces (its positive and negative halves); `meta` names the pair so
            # console_chart_layout.js toggles both halves together.
            key = f"{c}|{kind}"
            if (pnl_hidden or {}).get("presentation") == "lines":
                # Lines compare each part directly; index units share the same base as totals.
                if not frame[c].any():
                    continue
                line_v = conv(frame[c], level=True)
                fig.add_trace(go.Scatter(
                    x=line_v.index, y=line_v, name=kind, legendgroup=c,
                    legendgrouptitle=dict(text=c), mode="lines",
                    line=dict(color=col, width=2, dash="solid" if kind == "realised" else "dash"),
                    text=[f"{c} {kind}: {_fmt_value(x, units)}" for x in line_v.values],
                    hovertemplate="%{text}<extra></extra>"))
                continue
            _add_split_band(fig, v, dict(name=kind, legendgroup=c, meta={"pair": key}, mode="lines",
                                         line=dict(width=0.5, color=col), **fill),
                            lead=dict(text=text, hovertemplate="%{text}<extra></extra>",
                                      legendgrouptitle=dict(text=c)))
    # Item clicks toggle one part, title clicks the whole leg (see above).
    fig.update_layout(legend=dict(groupclick="toggleitem"))
    # The two total lines, over the legs SHOWN (with nothing hidden: the whole book).
    total_real = real.sum(axis=1)
    for name, series, dash in (("Realised total", total_real, None),
                               ("Realised + unrealised", total_real + unreal.sum(axis=1), "dash")):
        v = conv(series, level=True)
        fig.add_trace(go.Scatter(
            x=v.index, y=v, name=name, mode="lines", line=dict(color=INK, width=2.5, dash=dash),
            text=[f"{name}: {_fmt_value(x, units)}" for x in v.values],
            hovertemplate="%{text}<extra></extra>"))


def _style(fig: go.Figure, units: str, notional: float, title: str, what: str) -> go.Figure:
    """Shared dark styling + axis units for every console figure."""
    # Axis titles in Title Case, at a smaller size than the ticks' panel text (user, 2026-12-07).
    what = what.title()
    small = dict(font=dict(size=11))
    yaxis = {"pct": dict(title=dict(text=f"{what} (% of Start)", **small), ticksuffix="%"),
             "gbp": dict(title=dict(text=f"{what} (£)", **small), tickprefix="£",
                         tickformat=",.0f"),
             "usd": dict(title=dict(text=f"{what} ($, on {notional:,.0f})", **small),
                         tickprefix="$", tickformat=",.0f"),
             "index": dict(title=dict(text="Index (Start = 100)", **small))}[units]
    # Dark theme stamped inside the builder, the same as the published figures, so the page and
    # any exported copy cannot drift apart.
    fig.update_layout(
        title=dict(text=title, font=dict(color=INK, size=14)) if title else None,
        # Base font one size down from the page default, so the legend and ticks take less room.
        paper_bgcolor=PAPER_BG, plot_bgcolor=PLOT_BG, font=dict(color=INK, size=10),
        margin=dict(l=60, r=10, t=30 if title else 10, b=30),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, font=dict(size=10),
                    itemwidth=30, tracegroupgap=2),
        # Hover (2026-12-07, user): ONE label per thing hovered, not "x unified". The unified box
        # lumped every band, both total lines and the trade markers into one list; now a line, a
        # band and a trade each show their own template. A spike line down from the cursor keeps
        # the date easy to read across series.
        hovermode="closest",
        # The console's labels are dark with light text (user, 2026-12-07), unlike the published
        # figures' white boxes (theme.HOVER_BG). The edge takes the series' own colour, which is
        # what keeps a dark box from vanishing into the dark plot (theme.py's reason for white).
        hoverlabel=dict(bgcolor=CONSOLE_HOVER_BG, font=dict(color=CONSOLE_HOVER_FG)),
        yaxis=dict(gridcolor=GRID, zerolinecolor=GRID, **yaxis),
        xaxis=dict(gridcolor=GRID, showspikes=True, spikemode="across", spikesnap="cursor",
                   spikethickness=1, spikedash="dot", spikecolor=GRID),
    )
    # Each trace's label is edged in its own colour (the series it reads out), unless the trace
    # already chose an edge (the trade markers set their leg's colour themselves).
    for tr in fig.data:
        # Open every label with its date, unless the template already shows x itself (the
        # hover-skipped halves of split bands have no template and are left alone).
        if tr.hovertemplate and "%{x" not in tr.hovertemplate:
            tr.hovertemplate = HOVER_DATE + tr.hovertemplate
        colour = tr.line.color if tr.line is not None else None
        if colour and not (tr.hoverlabel and tr.hoverlabel.bordercolor):
            tr.hoverlabel = dict(bordercolor=colour)
    return fig


def _hover_fmt(units: str) -> str:
    return {"pct": "%{customdata:+.2f}%", "usd": "$%{customdata:,.0f}",
            "gbp": "£%{customdata:,.0f}",
            "index": "%{customdata:.2f}"}[units]


def _fmt_value(x, units: str) -> str:
    """One hover value, in the chart's units."""
    if x is None or x != x:  # NaN
        return "—"
    if units == "usd":
        return ("+" if x >= 0 else "−") + f"${abs(x):,.0f}"
    if units == "gbp":
        return ("+" if x >= 0 else "−") + f"£{abs(x):,.0f}"
    if units == "index":
        return f"{x:.2f}"
    return f"{x:+.2f}%"


def _ticker_colours(theme_map: pd.DataFrame, colours: dict, tickers) -> dict:
    """Each ticker in its theme's colour, shaded apart within a theme."""
    theme_of = dict(zip(theme_map["ticker"], theme_map["theme"])) if len(theme_map) else {}
    by_theme: dict = {}
    for t in tickers:
        by_theme.setdefault(theme_of.get(t), []).append(t)
    out = {}
    for th, members in by_theme.items():
        for i, t in enumerate(members):
            out[t] = shade(colours.get(th, "#9aa4b2"), i, len(members))
    return out


def _add_return_lines(fig, w: pd.DataFrame, tickers, theme_map, colours, units, notional,
                      dotted: bool) -> None:
    """One cumulative-return line per ticker, rebased to 0 at the window start."""
    cols = _ticker_colours(theme_map, colours, tickers)
    for t in tickers:
        if t not in w.columns:
            continue
        s = w[t].ffill().dropna()
        if s.empty:
            continue
        pct = (s / s.iloc[0] - 1.0) * 100.0
        v = pct / 100.0 * notional if units == "usd" else (pct + 100.0 if units == "index" else pct)
        fig.add_trace(go.Scatter(
            x=v.index, y=v, name=t, mode="lines",
            line=dict(color=cols.get(t), width=1.5 if dotted else 2,
                      dash="dot" if dotted else None),
            customdata=v.values, hovertemplate=t + ": " + _hover_fmt(units) + "<extra></extra>",
        ))


def _finish_hover(fig, units):
    for tr in fig.data:
        if tr.customdata is not None and tr.hovertemplate:
            tr.text = [_fmt_value(x, units) for x in tr.customdata]
            tr.hovertemplate = tr.hovertemplate.replace(_hover_fmt(units), "%{text}")
            tr.customdata = None


def compare_figure(prices: pd.DataFrame, tickers, theme_map: pd.DataFrame, start, end, *,
                   colours: dict | None = None, units: str = "pct",
                   notional: float = 1_000_000.0, total: pd.Series | None = None,
                   total_label: str = "Book total", title: str = "") -> go.Figure:
    """Compare mode (10-02.1): each instrument's own cumulative return from the window start.

    ``total`` optionally adds the book's own return path (percent points) as a white line, so
    instruments can be read against the portfolio. In $ units every line is the gain on the
    same notional, which keeps instruments of very different prices comparable.
    """
    colours = colours or {}
    w = window(prices, start, end)
    fig = go.Figure()
    _add_return_lines(fig, w, list(tickers), theme_map, colours, units, notional, dotted=False)
    if total is not None and len(total):
        v = total / 100.0 * notional if units == "usd" else (total + 100.0 if units == "index" else total)
        fig.add_trace(go.Scatter(x=v.index, y=v, name=total_label, mode="lines",
                                 line=dict(color=INK, width=3), customdata=v.values,
                                 hovertemplate="Book: " + _hover_fmt(units) + "<extra></extra>"))
    _finish_hover(fig, units)
    return _style(fig, units, notional, title, "cumulative return")


def focus_figure(prices: pd.DataFrame, ticker: str, theme_map: pd.DataFrame, start, end, *,
                 colours: dict | None = None, units: str = "pct",
                 notional: float = 1_000_000.0) -> go.Figure:
    """Symbol focus (10-02.1): one instrument alone, its price on hover alongside the return."""
    fig = compare_figure(prices, [ticker], theme_map, start, end, colours=colours, units=units,
                         notional=notional, title=f"{ticker} · focus")
    w = window(prices, start, end)
    if ticker in w.columns and fig.data:
        px_ = w[ticker].ffill().dropna()
        # Rewritten after _style has run, so the date line is put back here explicitly.
        fig.data[0].hovertemplate = (HOVER_DATE + ticker
                                     + ": %{text} · price %{customdata:,.2f}<extra></extra>")
        fig.data[0].customdata = px_.values
    return fig
