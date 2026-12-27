"""
13-02 — FIGURE BUILDERS FOR THE MONEYNESS SWEEP.

THE PATTERN, AND WHY IT IS THIS WAY
-----------------------------------
Copied deliberately from ``option_probe_figures.py`` — read its module docstring first. Every
``fig_*`` function below takes frames and returns a figure with the INLINE theme already applied
(``_inline_theme``, imported from that module so there is one definition of it). A research
script imports the same builders and calls ``.show()``; an export path stamps
``theme.apply_export_theme`` immediately before ``write_html``. One implementation serves the
interactive window and the published page, so the two cannot drift — which is the whole reason
``apply_export_theme`` is a post-hoc stamp rather than a ``theme=`` argument threaded through
every signature.

THE STACKED PANEL IS THE SAME SHAPE AS THE HEDGE-STRUCTURES PROBE'S, ON PURPOSE
-------------------------------------------------------------------------------
``fig_moneyness_stack`` below draws the same three panels as
``research/put_option_hedging/option_hedge_structures_probe.fig_ladder``: equity against the market with
every fill marked, the long leg's value as a multiple of the premium paid, and implied vol with
the re-entry gate and the FLAT stretches. That layout answers the four questions a reader asks
in the order they ask them, and a second layout for the same questions would make two published
pages incomparable at a glance.

It is a SEPARATE function rather than a shared one because the two differ in what COLOUR means.
In the probe, one configuration is drawn and colour distinguishes the EVENT CLASS (a roll is
yellow, a monetisation is red). Here several configurations are drawn at once and colour must
distinguish the MONEYNESS, so the event class has to move onto the marker SHAPE alone. Trying to
serve both off one function would mean a colour argument that silently changes the meaning of
the legend. The SHAPES are shared — see ``EVENT_SYMBOL`` — so a triangle-down means the same
thing on both pages.

WHAT IS NOT HERE YET
--------------------
Task 4's fitted-surface figures (the pooled contour, the 3-D surface) need Task 3's smoothers,
which do not exist. They land beside these when they do.

EVERY FIGURE IS IN-SAMPLE, and says so in its own title. No figure here may be captioned as a
validated, selected or recommended parameter set.
"""

import re
import textwrap

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from portutils.strategies import scoring
from portutils.strategies.attribution import hedge_attribution
from portutils.strategies.blotter import cost_basis
from portutils.strategies.blotter import positions as held_positions
from portutils.strategies.blotter import realised_gains, trade_date
from portutils.strategies.scoring import MONETISE, OPEN, ROLL, STEP, classify_option_events
from portutils.viz import theme
from portutils.viz.legend_filters import enable as legend_filters_on
from portutils.viz.legend_filters import tag

from pipelines.option_probe_figures import _inline_theme

# The no-bid/ask caveat, stated on the face of every figure rather than in a report nobody opens.
# Monetisations fill at the model mark, which flatters the configurations that trade MOST — so a
# ladder figure in which the busiest line wins is not yet evidence that it would.
# Since 13-08 every run these builders draw is self-financed (option_grid_sweep.run_funded).
MARK_CAVEAT = "Modelled puts, 2% on each side, paid for by selling the underlying"

# ============================================================================
# MARKER SHAPE PER LIFECYCLE CLASS. Shape ONLY — no colour, because in this
# module colour is spent on the moneyness and a marker's colour therefore has
# to match the line it sits on.
#
# These are the SAME three shapes `option_hedge_structures_probe._EVENT_STYLE`
# uses, so a triangle-down means "closed" on both published surfaces. They are
# duplicated rather than imported because that module is a research script with
# module-level simulator state at import time: importing it from a pipeline
# would load a parquet and run code as a side effect of drawing a chart.
# ============================================================================
EVENT_SYMBOL = {
    OPEN: "triangle-up",
    ROLL: "diamond",
    MONETISE: "triangle-down",
}
# Kept apart from EVENT_SYMBOL so that figures whose rules never step gain no legend key for it.
STEP_SYMBOL = {STEP: "square"}

# The target variable's name on every axis, colour bar and hover. Since 13-02.1 it is the RELATIVE
# score (relative wealth over relative drawdown, SPY = 1.0), not floored Calmar; named once so a
# figure cannot go on calling it by the old name.
SCORE_LABEL = "Relative score (1.0 = SPY)"


# ============================================================================
# THE SHARED FILL HOVER (13-02.1, AC-5). ONE implementation of "what happened
# on the bar this marker sits on", used by fig_moneyness_stack here AND by
# fig_ladder on the hedge-structures page. The two pages used to describe a
# fill differently: fig_ladder said how many legs were opened or closed and
# for what, and the rule's state, drawdown, multiple and IV on that bar, while
# this module's markers said only "ROLL 0.90x". A reader comparing the two
# pages then had less information on the page that compared MORE strikes.
# Lives here rather than in the research script because a research script runs
# a simulator at import time (see EVENT_SYMBOL's note), so the import has to go
# research -> pipelines and never the other way.
# ============================================================================

# The hover lines, in the order a reader asks: what traded, what it cost or returned, how many
# contracts that was, then the rule's state and the three quantities it decides on.
EVENT_HOVER = ("equity %{y:.3f}<br>"
               "opened %{customdata[0]:.0f} leg(s) for %{customdata[2]:.2f}<br>"
               "closed %{customdata[1]:.0f} leg(s) for %{customdata[3]:.2f}<br>"
               "contracts bought %{customdata[8]:.2f}<br>"
               "state %{customdata[4]}<br>"
               "drawdown %{customdata[5]:.1%}<br>"
               "multiple %{customdata[6]:.2f}x<br>"
               "iv %{customdata[7]:.3f}")

# The same read-out plus what is HELD after the trade (2026-12-23, user). For any strategy that buys
# or sells the underlying, or holds a changing number of options. Drawdown is named as the
# underlying's, because it is what the sale trigger tests and not the portfolio's own.
POSITION_HOVER = ("portfolio %{customdata[13]:.3f}<br>"
                  "%{customdata[12]} drawdown %{customdata[5]:.1%}<br>"
                  "put worth %{customdata[6]:.2f}x its cost<br>"
                  "implied vol %{customdata[7]:.1%}<br>"
                  "options sold %{customdata[14]:.2f} for $%{customdata[3]:.2f} "
                  "(%{customdata[18]:+.2f} points)<br>"
                  "options bought %{customdata[8]:.2f} for $%{customdata[2]:.2f} "
                  "(%{customdata[19]:+.2f} points)<br>"
                  "profit realised on options $%{customdata[20]:+.2f} "
                  "(%{customdata[21]:+.2f} points)<br>"
                  "options held: %{customdata[16]:.2f} before, traded %{customdata[15]:+.2f}, "
                  "%{customdata[9]:.2f} after<br>"
                  "%{customdata[12]} units held: %{customdata[17]:.3f} before, traded "
                  "%{customdata[11]:+.3f}, %{customdata[10]:.3f} after<br>"
                  "state %{customdata[4]}")


def _hover_col(frame, name, index, fill):
    """One per-bar column aligned to ``index``, tolerant of it being absent or entirely null.

    ``iv`` is None under v1 and ``multiple`` is None before any premium has been paid, so a column
    can be missing or empty. A hovertemplate that references a missing customdata slot renders the
    literal "%{customdata[7]}", which looks like a broken figure rather than an absent number, so
    every slot is always present, filled if need be. (Moved here from fig_ladder's ``_col``.)
    """
    if frame is None or name not in frame.columns:
        return np.full(len(index), fill, dtype=object if isinstance(fill, str) else float)
    col = frame[name].reindex(index)
    return col.to_numpy() if isinstance(fill, str) else pd.to_numeric(col, errors="coerce").to_numpy()


def event_customdata(events, frame, blotter, underlying="SPY", positions=False):
    """The customdata matrix ``EVENT_HOVER`` reads, for one configuration's classified events.

    ``frame`` is anything indexed by timestamp that carries the rule's per-bar ``state`` /
    ``drawdown`` / ``multiple`` / ``iv`` (the persisted series frame, or the rule history).
    ``contracts bought`` is summed from the blotter's OPENING option fills on that bar, so under
    budget sizing the hover says how many puts the money actually bought, and under one-per-unit
    sizing it says roughly 1.

    ``positions=True`` appends the columns ``POSITION_HOVER`` also reads: options held, units held and
    units traded after the day's fills, the underlying's name, the rebased portfolio, then options
    sold, the net change in options, the options and units held before the day, and what the options
    sold and bought were worth in points: percent of the portfolio's value on ``frame``'s first day,
    the unit of the attribution charts. The dollar amounts beside them are per starting unit.
    """
    ts = pd.DatetimeIndex(events["ts"])
    contracts = np.zeros(len(ts))
    if blotter is not None and len(blotter):
        fills = scoring.classify_option_fills(blotter, underlying)
        if len(fills):
            # classify_option_fills carries no `qty` (it is 13-01.1's, on the DO NOT CHANGE list),
            # so the opening flag is joined back onto the blotter by (ts, symbol). A leg symbol
            # carries its strike and expiry and opens exactly once, so the pair is unique per
            # opening fill.
            opening = fills[fills["opening"]][["ts", "symbol"]].assign(
                ts=lambda d: pd.to_datetime(d["ts"]))
            blot = blotter.assign(ts=pd.to_datetime(blotter["ts"]))
            opened = (blot.merge(opening, on=["ts", "symbol"])
                      .groupby("ts")["qty"].apply(lambda q: q.abs().sum()))
            contracts = opened.reindex(ts).fillna(0.0).to_numpy()
    columns = [
        events["n_open"].to_numpy(), events["n_close"].to_numpy(),
        events["opened_premium"].to_numpy(), events["closed_value"].to_numpy(),
        _hover_col(frame, "state", ts, ""), _hover_col(frame, "drawdown", ts, np.nan),
        _hover_col(frame, "multiple", ts, np.nan), _hover_col(frame, "iv", ts, np.nan),
        contracts,
    ]
    if positions:
        held = held_positions(blotter, underlying, index=ts)
        columns += [held["contracts"].to_numpy(), held["units"].to_numpy(),
                    held["units_traded"].to_numpy(), np.full(len(ts), underlying, dtype=object),
                    _rebase(frame["equity"]).reindex(ts).to_numpy()]
        net = held["contracts_traded"].to_numpy()
        # Bought less the net change is what was sold. Rounded, so dust does not print as "-0.00".
        columns += [np.round(contracts - net, 6) + 0.0, np.round(net, 6) + 0.0,
                    np.round(held["contracts"].to_numpy() - net, 6) + 0.0,
                    (held["units"] - held["units_traded"]).to_numpy()]
        # Dollars alone were read as points (user, 2026-12-24), so the hover gives both.
        point = float(frame["equity"].astype(float).iloc[0]) / 100.0
        columns += [events["closed_value"].abs().to_numpy() / point,
                    0.0 - events["opened_premium"].abs().to_numpy() / point]
        # What the options sold made against their own cost, which is not what the swap released.
        gain = realised_gains(blotter, underlying)["options"].reindex(ts).fillna(0.0).to_numpy()
        columns += [np.round(gain, 6) + 0.0, np.round(gain / point, 6) + 0.0]
        # Reviewed fills carry event-specific text shared with the detailed blotter.
        if "trade_detail" in frame:
            columns.append(frame["trade_detail"].reindex(ts).to_numpy())
            columns.append([trade_date(day) for day in ts])
    return np.column_stack(columns)


# ============================================================================
# TITLES THAT WRAP (13-02.1, AC-7). Plotly never wraps a title: a long one runs
# straight off the right edge of the figure, which is what the pooled contour
# did on the published page. Every figure in this module now builds its title
# through _set_title, which wraps the headline and the sub-line separately and
# reserves top margin for however many lines that produced, so a long qualifier
# grows the figure DOWNWARD instead of off the side.
# ============================================================================

def _set_title(fig, main, sub="", main_width=90, sub_width=135):
    import textwrap
    head = textwrap.wrap(main, main_width) or [""]
    tail = textwrap.wrap(sub, sub_width) if sub else []
    text = "<br>".join(head) + "".join(f"<br><sub>{line}</sub>" for line in tail)
    # Pinned to the TOP of the figure (yref container, yanchor top) rather than Plotly's default,
    # which centres the title block in the top margin, so a tall block spills downward onto the
    # plot area. Then ~28 px per headline line and ~22 per sub-line, plus a base gap, are reserved
    # above the plot; first measured at 18 px per sub-line, which let the last line sit on the
    # pooled contour's top edge.
    # pad.t keeps the headline's ascenders off the figure's top edge, which y=0.99 alone clipped.
    fig.update_layout(title=dict(text=text, x=0.01, xanchor="left", yref="container", y=1.0,
                                 yanchor="top", pad=dict(t=14)),
                      margin=dict(t=40 + 28 * len(head) + 22 * len(tail)))
    return fig


def apply_bottom_legend(fig, gap=0.16, margin_b=150):
    """Legend horizontally BELOW the x-axis, colour bar left on the right (decision D5).

    For the contour and fit figures, where the legend's marker keys (design points, the optimum,
    the knots) collided with the colour bar's title on the right-hand side. ``gap`` is the distance
    below the plot area as a fraction of its height; ``margin_b`` is the pixel strip reserved for
    the axis title plus the legend, so the legend has comfortable space below the axis title
    rather than sitting on it.
    """
    fig.update_layout(legend=dict(orientation="h", x=0.0, xanchor="left", y=-gap, yanchor="top"),
                      margin=dict(b=margin_b))
    return fig


def moneyness_colours(labels, offset=1):
    """Deterministic label -> colour, stable across every figure in a session.

    ``offset=1`` leaves ``CATEGORICAL[0]`` for the UNDERLYING, which appears on every panel and
    must keep one colour throughout — a strike that borrowed SPY's blue in one figure and not in
    the next would make two panels of the same run look like two different runs.

    Never cycles. CATEGORICAL's order is a measured guarantee about adjacent-pair separation
    (see theme.py), so a ninth series wrapping back to slot 0 would become a twin of the
    underlying rather than a new colour. Past the end the labels go MUTED grey, which reads as
    "not individually tracked" instead of lying about identity.
    """
    # PUT-STRIKE RAMP FIRST (2026-11-13). When every label names a strike ("0.90x/dd10%",
    # "best — 0.85x/dd10% (1.12)") and no two name the SAME strike, colour by strike on the
    # theme's orange-to-yellow ramp: one hue family for every put, darker nearer the money, and
    # the same strike the same colour in every figure regardless of which others it is drawn with.
    # When two labels share a strike (a blind-against-armed comparison, two sizings of one put)
    # the ramp would draw them as twins, so those figures keep the categorical slots below.
    strikes = [re.search(r"(\d+\.\d+)x", str(label)) for label in labels]
    if strikes and all(strikes):
        values = [round(float(m.group(1)), 4) for m in strikes]
        if len(set(values)) == len(values):
            return {label: theme.put_strike_colour(v) for label, v in zip(labels, values)}

    styles = moneyness_styles(labels)
    if styles is not None:
        return {label: s["colour"] for label, s in styles.items()}

    out = {}
    for i, label in enumerate(labels):
        slot = i + offset
        out[label] = theme.CATEGORICAL[slot] if slot < len(theme.CATEGORICAL) else theme.GRID
    return out


# Opacity of a BLIND-roll line drawn beside an armed configuration of the same strike (user
# request, 2026-11-13): same colour, so the strike is read at once, and faded, so the blind roll
# reads as the reference the armed line is compared against.
BLIND_OPACITY = 0.6
# Dash patterns for two or more ARMED triggers on the same strike, deepest trigger first. The
# deepest stays solid because it is the page's long-standing illustration (10%).
TRIGGER_DASHES = ("solid", "dash", "dot", "dashdot")


def moneyness_styles(labels):
    """label -> ``{"colour", "opacity", "dash"}`` on the put-strike ramp, or None.

    Colour is always the strike's ramp colour. Labels that share a strike are told apart by
    something other than hue: a blind roll is faded to ``BLIND_OPACITY``, and armed triggers on
    the same strike take ``TRIGGER_DASHES`` in order of trigger depth. Returns None when a label
    names no strike, or when two labels share both strike AND trigger (two sizings of one put),
    because neither opacity nor dash can then say which is which and the caller should fall back
    to categorical colours.
    """
    parsed = []
    for label in labels:
        strike = re.search(r"(\d+\.\d+)x", str(label))
        if strike is None:
            return None
        trig = re.search(r"/(blind|dd(\d+)%)", str(label))
        depth = None if trig is None or trig.group(1) == "blind" else float(trig.group(2))
        blind = trig is not None and trig.group(1) == "blind"
        parsed.append((label, round(float(strike.group(1)), 4), blind, depth))
    keys = [(s, b, d) for _, s, b, d in parsed]
    if len(set(keys)) != len(keys):
        return None
    out = {}
    for label, strike, blind, depth in parsed:
        same = [p for p in parsed if p[1] == strike]
        style = {"colour": theme.put_strike_colour(strike), "opacity": 1.0, "dash": "solid"}
        if len(same) > 1:
            if blind:
                style["opacity"] = BLIND_OPACITY
            else:
                depths = sorted({p[3] for p in same if not p[2] and p[3] is not None},
                                reverse=True)
                if depth in depths:
                    style["dash"] = TRIGGER_DASHES[min(depths.index(depth),
                                                       len(TRIGGER_DASHES) - 1)]
        out[label] = style
    return out


# Default visibility per event category on the 2026 figures. Categories not listed here start
# hidden (legend click to show), so a figure opens on the events that frame the window.
# "AI and markets" added 2026-12-06 (13-04): the window now runs through the AI sell-off, which
# frames the year's deeper drawdown, so its events open visible like the war's.
# Data notes start hidden since 2026-12-26 (user): they concern the volatility prints, not the market.
EVENT_DEFAULT_VISIBLE = ("War and diplomacy", "AI and markets")
# One line style per category, so categories are told apart without a legend lookup.
EVENT_STYLE = {
    "War and diplomacy": dict(color=theme.INK, dash="dash"),
    "Energy infrastructure": dict(color=theme.CATEGORICAL[7], dash="dot"),
    "Shipping and freight": dict(color=theme.CATEGORICAL[2], dash="dot"),
    "Fuel prices": dict(color=theme.CATEGORICAL[4], dash="dot"),
    "Data notes": dict(color=theme.MUTED, dash="dashdot"),
    # 2026-12-06 (13-04): the autumn events. AI and markets in a light yellow-orange (user request,
    # 2026-12-06): the first choice, CATEGORICAL[1] orange, is also the 0.90x put's colour on the
    # strike ramp and read as part of the hedge lines. #ffd166 sits lighter and yellower than every
    # ramp stop (the brightest, 0.70x, is #f5c22a) and is dashed, where the put lines are solid.
    # Monetary policy dotted like the other context categories.
    "AI and markets": dict(color="#ffd166", dash="dash"),
    "Monetary policy": dict(color=theme.CATEGORICAL[5], dash="dot"),
}


# What a printed event label takes up, in pixels, on a chart about this wide. Labels that would touch
# are put on different rows. (Until 2026-12-26 any two events within 30 days were staggered over four
# rows, whatever their length, so long labels still printed over each other.)
LABEL_CHAR_PX, LABEL_PAD_PX, LABEL_ROW_PX, LABEL_PLOT_PX = 5.2, 14, 25, 1000


def _label_rows(drawn, first, lo, hi):
    """The row each event's label goes on, counted up from the data. ``drawn`` is [(date, label)].

    ``first`` marks the events shown when the chart opens. They are placed before the others, so that
    a hidden category never pushes a visible label higher than it needs to be."""
    per_day = LABEL_PLOT_PX / max((hi - lo).days, 1)
    rows, taken = [0] * len(drawn), []
    for i in sorted(range(len(drawn)), key=lambda i: (not first[i], drawn[i][0])):
        when, label = drawn[i]
        mid = (when - lo).days * per_day
        half = (len(label) * LABEL_CHAR_PX + LABEL_PAD_PX) / 2
        row = next((r for r, used in enumerate(taken)
                    if all(mid + half <= a or mid - half >= b for a, b in used)), len(taken))
        if row == len(taken):
            taken.append([])
        taken[row].append((mid - half, mid + half))
        rows[i] = row
    return rows


def add_event_lines(fig, events, visible=EVENT_DEFAULT_VISIBLE, panel_px=400):
    """Labelled vertical lines for dated events, toggleable by category, with detail on hover.

    ``events`` is a frame with ``date``, ``category``, ``label``, ``detail`` and ``source``. Each
    event is a layout SHAPE spanning every subplot (yref ``paper``), so one line crosses all the
    stacked panels, plus an invisible-line marker at the top of the first panel that carries the
    hover text. Shape and marker share a ``legendgroup`` per category, and one legend entry per
    category toggles every event in it. Events outside the figure's date range are skipped.
    ``panel_px`` is the first panel's height, which sets how far apart the rows of labels are.
    """
    if events is None or not len(events):
        return fig
    # The x range drawn, and the top of the first panel, read from the traces already on it.
    xs, top, bottom = [], [], []
    for tr in fig.data:
        if tr.x is not None and len(tr.x):
            xs.extend(pd.to_datetime(pd.Series(tr.x)).dropna())
        if getattr(tr, "yaxis", None) in (None, "y") and tr.y is not None:
            vals = pd.to_numeric(pd.Series(tr.y), errors="coerce").dropna()
            if len(vals):
                top.append(float(vals.max()))
                bottom.append(float(vals.min()))
    if not xs:
        return fig
    lo, hi = min(xs), max(xs)
    days = pd.DatetimeIndex(sorted(set(xs)))
    y_mark = max(top) if top else 1.0
    span = (y_mark - min(bottom)) if bottom else 1.0
    shown = set()
    # Labels of events close together in time are STAGGERED up from the top of the data, so
    # neighbouring labels (the MoU signed and broken within weeks) do not print over each other or
    # over the lines. The panel's own range grows to hold the rows in use.
    events = events.sort_values("date")
    events = events[events["date"].between(lo, hi)]
    if not len(events):
        return fig
    rows = _label_rows(list(zip(pd.to_datetime(events["date"]), events["label"])),
                       events["category"].isin(visible).tolist(), lo, hi)
    deep = max(r for r, on in zip(rows, events["category"].isin(visible)) if on) + 1 \
        if events["category"].isin(visible).any() else 1
    step = LABEL_ROW_PX / max(panel_px - LABEL_ROW_PX * deep, LABEL_ROW_PX) * span
    for (_, ev), level in zip(events.iterrows(), rows):
        when = pd.Timestamp(ev["date"])
        y_at = y_mark + (level + 0.6) * step
        # An event at a weekend is drawn on the next day shown, as closed days are cut from the axis
        # and take their markers with them. The hover still gives its own date.
        drawn = days[days.searchsorted(when)]
        cat = ev["category"]
        style = EVENT_STYLE.get(cat, dict(color=theme.MUTED, dash="dot"))
        vis = True if cat in visible else "legendonly"
        group = f"event: {cat}"
        fig.add_shape(type="line", xref="x", yref="paper", x0=drawn, x1=drawn, y0=0, y1=1,
                      line=dict(color=style["color"], width=1, dash=style["dash"]),
                      opacity=0.8, layer="below", legendgroup=group, name=cat,
                      showlegend=cat not in shown, visible=vis)
        shown.add(cat)
        fig.add_trace(go.Scatter(
            x=[drawn], y=[y_at], mode="markers+text", text=[ev["label"]],
            # Label text always white (user request, 2026-12-06): in the category's colour it clashed
            # with the orange put lines; the line and marker still carry the category colour.
            textposition="top center", textfont=dict(size=9, color="#ffffff"),
            marker=dict(color=style["color"], symbol="triangle-down", size=8),
            name=ev["label"], legendgroup=group, showlegend=False, visible=vis,
            # Wrapped for the hover box, which does not wrap on its own.
            customdata=[["<br>".join(textwrap.wrap(str(ev["detail"]), 70)), ev["source"],
                         f"{when:%d %b %Y}"]],
            hovertemplate=("<b>%{text}</b>  %{customdata[2]}<br>" + cat + "<br>"
                           "%{customdata[0]}<extra></extra>")), row=1, col=1)
    return fig


def _rebase(series):
    """A series divided by its own first finite value, so every line starts at 1.0.

    Rebasing to the WINDOW's first bar (not to the full history's) is the same convention
    ``scoring.max_drawdown`` uses for its running peak, and for the same reason: a window that
    opens mid-decline must be read on its own terms, or it is not comparable to any other window.
    """
    seg = pd.Series(series).astype(float)
    first = seg.dropna()
    if first.empty or first.iloc[0] == 0:
        return seg
    return seg / float(first.iloc[0])


def _numeric(frame, column):
    """One column as a numeric Series, or None when absent or entirely null.

    ``multiple`` is None before any premium has been paid and ``iv`` is None under v1 pricing, so
    a column can exist and be entirely empty. Returning None lets the caller skip the trace
    rather than draw a flat line at zero, which would read as "the hedge was worthless" instead
    of "there was no hedge".
    """
    if column not in frame.columns:
        return None
    col = pd.to_numeric(frame[column], errors="coerce")
    return col if col.notna().any() else None


def trade_hover(kind, label, series, positions=True):
    """All panels, including premium sales, use the same event header and body."""
    date = "%{x|%Y-%m-%d}"
    body = POSITION_HOVER if positions else EVENT_HOVER
    if positions and "trade_detail" in series:
        date, body = "%{customdata[23]}", "%{customdata[22]}"
    return f"<b>{kind}</b> {label}  {date}<br>{body}<extra></extra>"


def _hover_targets(fig):
    """Make a trade marker's own hover win when the pointer is right on it.

    Plotly ranks targets by size, smallest first, so dead on a marker it is the thin line beneath
    that answers. Each trade gets an invisible 6-pixel twin, the size at which a marker ties with a
    line and the one added last wins. It shares the legend group, so it hides with its trade.
    """
    twins = []
    for tr in fig.data:
        if tr.mode == "markers" and tr.customdata is not None:
            twin = go.Scatter(tr)
            twin.update(marker=dict(size=6), opacity=0, showlegend=False)
            twins.append(twin)
    # The copies carry their own axis references, so no row or column is given.
    fig.add_traces(twins)
    return fig


# The strikes a chart opens on when it compares more than two (2026-12-26, user): one deep and one near
# the market show the difference, and the strikes between them are a click away in the legend.
OPEN_STRIKES = (0.80, 0.95)


def _strike(label, res):
    """A run's strike, from its parameters or else from a label such as ``0.80x/dd10%``."""
    floor = (res.get("params") or {}).get("floor")
    found = re.search(r"\d\.\d+(?=x)", label) if floor is None else None
    return float(floor) if floor is not None else float(found.group()) if found else None


def _open_on_two_strikes(fig, results):
    strikes = {label: _strike(label, res) for label, res in results.items()}
    drawn = {k for k in strikes.values() if k is not None}
    if len(drawn) <= len(OPEN_STRIKES) or not set(OPEN_STRIKES) <= drawn:
        return
    for tr in fig.data:
        if strikes.get(tr.legendgroup, OPEN_STRIKES[0]) not in OPEN_STRIKES:
            tr.visible = "legendonly"


def fig_moneyness_stack(results, spot, title="", reentry_iv=None, underlying="SPY",
                        colours=None, show_events=True, events=None, styles=None,
                        positions=False, opened=None):
    """Three stacked panels, several moneyness levels at once, one shared x-axis.

    Parameters
    ----------
    results : dict
        label -> ``{"series": frame, "blotter": frame}`` (anything ``run_config`` returns works
        directly). ``series`` is ``build_series_frame``'s shape, so it already carries ``equity``
        AND the rule's per-bar ``state`` / ``multiple`` / ``iv`` — one frame feeds all three
        panels and nothing is re-derived from the simulator.
    reentry_iv : float, Series or None
        Drawn as a dotted level on the vol panel ONLY when a configuration armed one. A threshold
        drawn on a run that never tested it invites the reader to explain the path with a rule
        that was not running. A Series draws a level that moves from day to day.
    show_events : bool
        Marker overlay. Left on for monetising configurations and worth turning off for a
        blind-roll panel crowded with rolls and nothing else.
    positions : bool
        For a rule that trades the underlying as well as options (2026-12-23). Adds a fourth panel
        with the units of the underlying held, marks every trade in every panel, and switches the
        markers to ``POSITION_HOVER``. Off by default, so the published pages do not change.
    opened : iterable of str or None
        The labels drawn when the chart opens (2026-12-27). The other runs wait in the legend. None
        keeps the usual rule: every run, or two strikes where more than two are compared.

    THE THREE PANELS, in the order the question is actually asked:

    1. **equity and the market** — what each strike earned, against the thing it hedges, with
       every fill marked. Colour is the MONEYNESS; shape is the lifecycle class.
    2. **long-leg value as a multiple of premium paid** — the panel the moneyness question turns
       on. A blind roll's curve decaying back under 1.0 before every expiry IS finding 7 drawn
       rather than asserted: the hedge was worth more than it cost at some point and the rule
       held it to zero anyway. Colour matches panel 1, so a line is the same strike in both.
    3. **implied vol and the re-entry gate** — one real-IV path (it is the same series for every
       configuration; drawing it per strike would be four identical lines), plus a FLAT band per
       configuration showing when THAT strike sat unhedged.

    The x-axis is shared, so lining a monetisation up with the multiple it fired at and the vol
    that let it back in is a physical act rather than an act of memory.
    """
    labels = list(results)
    # Held under its own name: the loop below rebinds `events` to each run's lifecycle events.
    event_lines = events
    # Opacity and dash per label (2026-11-13): a blind roll beside an armed line on the same
    # strike shares its colour and is faded; two armed triggers on one strike differ by dash.
    # A caller with plain-English labels ("Rolled at expiry") passes the ``styles`` itself, since
    # the strike and trigger cannot be read from those names (2026-12-22).
    if styles is not None:
        colours = {lab: styles[lab]["colour"] for lab in labels}
    else:
        styles = moneyness_styles(labels) if colours is None else None
    colours = moneyness_colours(labels) if colours is None else colours
    opacity = {lab: (styles[lab]["opacity"] if styles else 1.0) for lab in labels}
    dash = {lab: (styles[lab]["dash"] if styles else "solid") for lab in labels}

    n_rows = 4 if positions else 3
    fig = make_subplots(rows=n_rows, cols=1, shared_xaxes=True,
                        row_heights=[0.43, 0.19, 0.19, 0.19] if positions else [0.52, 0.24, 0.24],
                        vertical_spacing=0.045 if positions else 0.05,
                        subplot_titles=("Equity and the market",
                                        "Long-leg value as a multiple of premium paid",
                                        "Implied volatility and reentry gate",
                                        f"Units of {underlying} held")[:n_rows])
    # Which marker shapes this figure needs a key for: a step only where some rule took one.
    symbols = dict(EVENT_SYMBOL)
    # Lower-panel trade markers, held back so that they are drawn on top of every line.
    trade_marks = []

    # ------------------------------------------------------------------------
    # PANEL 1 — THE UNDERLYING FIRST. "Did this beat holding the index" is the question a reader
    # asks before any comparison between strikes, so the benchmark is drawn before the strategies
    # and keeps CATEGORICAL[0] on every figure in the set.
    # ------------------------------------------------------------------------
    spot = pd.Series(spot).astype(float)
    fig.add_trace(go.Scatter(
        x=spot.index, y=_rebase(spot).to_numpy(), name=f"{underlying} only",
        line=dict(color=theme.CATEGORICAL[0], width=2.2),
        hovertemplate="%{x|%Y-%m-%d}<br>" + underlying + " %{y:.3f}<extra></extra>"), row=1, col=1)

    # ------------------------------------------------------------------------
    # THE IV PATH IS SHARED, so it is resolved ONCE here rather than inside the loop. It is the
    # same series for every configuration in a given window — the rule prices off the market, not
    # off its own strike — so drawing it per configuration would be four identical lines implying
    # four different ones.
    #
    # Hoisted ABOVE the loop for a second reason as well: the FLAT bands below need the panel's
    # vertical range to stack themselves against, and the trace itself must be added AFTER every
    # configuration so it lands at the BOTTOM of the legend. Plotly orders legend entries by the
    # order traces were added, and adding this one from inside the loop put "real IV" between the
    # first and second moneyness levels — reading as though it were one of them.
    # ------------------------------------------------------------------------
    iv_ref = None
    for res in results.values():
        iv_ref = _numeric(res["series"], "iv")
        if iv_ref is not None:
            break
    iv_lo = float(np.nanmin(iv_ref)) if iv_ref is not None else 0.0
    iv_hi = float(np.nanmax(iv_ref)) if iv_ref is not None else 1.0

    # The FLAT bands are stacked at descending heights near the top of the vol panel, one per
    # configuration. Computed as a fraction of the panel's own range rather than at fixed levels,
    # because real IV spans 0.07 to 0.80 over the full history and 0.15 to 0.80 over the GFC.
    flat_slot = 0

    for label in labels:
        res = results[label]
        series = res["series"]
        colour = colours[label]
        equity = _rebase(series["equity"])

        fig.add_trace(go.Scatter(
            x=equity.index, y=equity.to_numpy(), name=label, legendgroup=label,
            line=dict(color=colour, width=1.6, dash=dash[label]), opacity=opacity[label],
            hovertemplate="%{x|%Y-%m-%d}<br>" + label + " %{y:.3f}<extra></extra>"), row=1, col=1)

        # --------------------------------------------------------------------
        # THE MARKERS. Classified through scoring.classify_option_events — the SHARED definition,
        # so this figure, the hedge-structures probe and 13-01's tables cannot disagree about
        # what a roll is. Markers sit ON the equity line: the question is "what did equity do at
        # the moment this traded", and an event rug underneath would force the eye to travel.
        # --------------------------------------------------------------------
        events = classify_option_events(res.get("blotter"), underlying) if show_events \
            else pd.DataFrame()
        # The blotter may reach back before this window (slice_result keeps earlier fills so the
        # classifier sees the position a fill is closing). Only events inside the drawn window
        # are marked.
        if len(events):
            ev_ts = pd.to_datetime(events["ts"])
            events = events[(ev_ts >= series.index.min()) & (ev_ts <= series.index.max())]
        if len(events) and (events["event"] == STEP).any():
            symbols.update(STEP_SYMBOL)
        held = held_positions(res["blotter"], underlying, index=series.index) if positions else None
        for kind, symbol in {**EVENT_SYMBOL, **STEP_SYMBOL}.items():
            rows = events[events["event"] == kind] if len(events) else events
            if not len(rows):
                continue
            ts = pd.DatetimeIndex(rows["ts"])
            custom = event_customdata(rows, series, res.get("blotter"), underlying, positions)
            template = trade_hover(kind, label, series, positions)
            fig.add_trace(go.Scatter(
                x=ts, y=equity.reindex(ts).to_numpy(), mode="markers",
                # showlegend=False: with four strikes x three classes the legend would carry
                # twelve entries saying almost nothing. The three SHAPE keys are added once at
                # the end instead, in neutral ink.
                name=f"{label} {kind}", legendgroup=label, showlegend=False,
                opacity=opacity[label],
                marker=dict(color=colour, symbol=symbol, size=9,
                            line=dict(color=theme.INK, width=0.6)),
                # The SHARED fill hover (see EVENT_HOVER): legs and cost, contracts bought, and
                # the rule's state / drawdown / multiple / iv on that bar — the same read-out
                # fig_ladder gives on the hedge-structures page.
                customdata=custom,
                hovertemplate=template), row=1, col=1)
            # The same trade, with the same read-out, on the other panels' own lines. Panel 2 gets
            # its monetise markers below in every figure, so only the other kinds are added there.
            if positions:
                for row, line in ((2, _numeric(series, "multiple")), (3, _numeric(series, "iv")),
                                  (4, held["units"])):
                    if line is None or (row == 2 and kind == MONETISE):
                        continue
                    trade_marks.append((row, go.Scatter(
                        x=ts, y=line.reindex(ts).to_numpy(), mode="markers", showlegend=False,
                        name=f"{label} {kind}", legendgroup=label, opacity=opacity[label],
                        marker=dict(color=colour, symbol=symbol, size=7,
                                    line=dict(color=theme.INK, width=0.6)),
                        customdata=custom,
                        hovertemplate=template)))
        if positions:
            fig.add_trace(go.Scatter(
                x=held.index, y=held["units"].to_numpy(), name=label, legendgroup=label,
                showlegend=False, opacity=opacity[label],
                line=dict(color=colour, width=1.4, dash=dash[label], shape="hv"),
                hovertemplate="%{x|%Y-%m-%d}<br>" + label + " holds %{y:.3f} " + underlying
                              + "<extra></extra>"), row=4, col=1)

        # --------------------------------------------------------------------
        # PANEL 2 — the rule's OWN `multiple` (long value / premium paid), never recomputed here.
        # Recomputing would let the figure and the trigger disagree about the one number the
        # trigger fires on, and a figure that disagrees with the thing it depicts is worse than
        # no figure. It is None while FLAT, which plots as a GAP — the breaks ARE the unhedged
        # stretches, and they line up with the bands in the panel below.
        # --------------------------------------------------------------------
        mult = _numeric(series, "multiple")
        if mult is not None:
            fig.add_trace(go.Scatter(
                x=mult.index, y=mult.to_numpy(), name=label, legendgroup=label, showlegend=False,
                line=dict(color=colour, width=1.4, dash=dash[label]), connectgaps=False,
                opacity=opacity[label],
                hovertemplate="%{x|%Y-%m-%d}<br>" + label
                              + " %{y:.2f}x premium<extra></extra>"), row=2, col=1)
            # The monetise bars marked ON this curve as well as on equity: "how far above its
            # cost was the hedge when the policy took the money" is a point on THIS line.
            mon = events[events["event"] == MONETISE] if len(events) else events
            if len(mon):
                mts = pd.DatetimeIndex(mon["ts"])
                fig.add_trace(go.Scatter(
                    x=mts, y=mult.reindex(mts).to_numpy(), mode="markers",
                    name=f"{label} monetised", legendgroup=label, showlegend=False,
                    marker=dict(color=colour, symbol=EVENT_SYMBOL[MONETISE], size=9,
                                line=dict(color=theme.INK, width=0.6)),
                    customdata=(event_customdata(mon, series, res["blotter"], underlying, True)
                                if positions else None),
                    hovertemplate=trade_hover(MONETISE, label, series) if positions else
                    "monetised " + label
                                  + " %{x|%Y-%m-%d}<br>%{y:.2f}x premium<extra></extra>"),
                    row=2, col=1)

        # --------------------------------------------------------------------
        # PANEL 3 — the FLAT stretches for THIS configuration, as a filled band. A REGION rather
        # than two markers, because the eye reads a shaded span as a duration, which is what a
        # wait is. One masked trace with NaN gaps rather than N shapes: a 5,201-bar run would
        # otherwise add an unbounded number of layout objects.
        #
        # The IV line itself is NOT drawn here — it is shared, and it is added after the loop so
        # it sorts to the bottom of the legend. See the hoist above.
        # --------------------------------------------------------------------
        if iv_ref is not None and "state" in series.columns:
            flat = (series["state"] == "FLAT").to_numpy()
            if flat.any():
                # Stacked downward from the top edge so several configurations' bands are
                # readable at once instead of overprinting into one opaque line.
                level = iv_hi - flat_slot * 0.055 * max(iv_hi - iv_lo, 1e-6)
                fig.add_trace(go.Scatter(
                    x=series.index, y=np.where(flat, level, np.nan),
                    name=f"{label} FLAT", legendgroup=label, showlegend=False,
                    mode="lines", line=dict(color=colour, width=5),
                    opacity=0.45 * opacity[label],
                    connectgaps=False,
                    hovertemplate="%{x|%Y-%m-%d}<br>" + label
                                  + " unhedged<extra></extra>"), row=3, col=1)
                flat_slot += 1

    # ------------------------------------------------------------------------
    # THE SHARED IV PATH, added last so it sorts to the BOTTOM of the legend, under every
    # moneyness entry rather than between two of them.
    #
    # DRAWN IN INK, NOT IN A CATEGORICAL SLOT. It used to take CATEGORICAL[0] — the same blue
    # the UNDERLYING keeps on every figure — so the legend showed two different quantities in one
    # colour. It cannot simply take another slot either: `moneyness_colours` hands out slots 1
    # upwards, so any slot this took would collide with a long enough ladder. Ink says "ambient
    # context, not one of the series", which is exactly what the market's vol is here — and it
    # is unambiguous inside panel 3, where the only other marks are the per-configuration FLAT
    # bands in their own moneyness colours.
    # ------------------------------------------------------------------------
    if iv_ref is not None:
        fig.add_trace(go.Scatter(
            x=iv_ref.index, y=iv_ref.to_numpy(), name="Implied volatility", legendgroup="iv",
            line=dict(color=theme.INK, width=1.3),
            hovertemplate="%{x|%Y-%m-%d}<br>iv %{y:.3f}<extra></extra>"), row=3, col=1)

    for row, marks in trade_marks:
        fig.add_trace(marks, row=row, col=1)

    # BREAK-EVEN on panel 2. Drawn on every figure because it is a property of the ratio, not of
    # any configuration's parameters: above it the legs are worth more than they cost.
    fig.add_hline(y=1.0, row=2, col=1, line=dict(color=theme.INK, width=1.0, dash="dash"),
                  annotation_text="Break-even (1.0x)", annotation_position="top left")
    if isinstance(reentry_iv, pd.Series):
        # A gate that moves with the underlying's own volatility is a line, not one level.
        fig.add_trace(go.Scatter(
            x=reentry_iv.index, y=reentry_iv.to_numpy(), name="Reentry IV", legendgroup="gate",
            line=dict(color=theme.CATEGORICAL[4], width=1.4, dash="dot"),
            hovertemplate="%{x|%Y-%m-%d}<br>reentry at or below %{y:.3f}<extra></extra>"), row=3, col=1)
    elif reentry_iv is not None:
        fig.add_hline(y=float(reentry_iv), row=3, col=1,
                      line=dict(color=theme.CATEGORICAL[4], width=1.2, dash="dot"),
                      annotation_text=f"Reentry IV {float(reentry_iv):.3f}",
                      annotation_position="top left")

    # The three SHAPE keys, once, in neutral ink — the legend entry the per-configuration markers
    # deliberately do not carry. Zero-length traces so they add a key and no data.
    if show_events:
        for kind, symbol in symbols.items():
            fig.add_trace(go.Scatter(
                x=[None], y=[None], mode="markers", name=kind, legendgroup="events",
                marker=dict(color=theme.INK, symbol=symbol, size=9),
                hoverinfo="skip"), row=1, col=1)

    # Dated events (the 2026 window), drawn last so their markers sit above every line.
    add_event_lines(fig, event_lines)

    _set_title(fig, title, f"IN-SAMPLE. Rebased to the window's first bar. Colour = moneyness, "
                           f"shape = lifecycle. {MARK_CAVEAT}.")
    fig.update_layout(
        hovermode="closest",
        # Plotly sizes the FIGURE, not the panels — left unset this 3-row figure renders with
        # each panel squeezed into a third of 450px. theme.STACKED_FIGURE_HEIGHT is the shared
        # table every stacked figure in the repo reads this from.
        height=theme.STACKED_FIGURE_HEIGHT[n_rows])
    # THE LEGEND GOES DOWN THE SIDE, not across the top. This figure originally copied
    # `fig_ladder`'s horizontal top legend, which is right for ITS seven entries and wrong here:
    # one entry per moneyness level plus the underlying, the real-IV path and the three lifecycle
    # shape keys is ten or more, so the legend wrapped onto a second row and rendered straight
    # through the title and its sub-line. A vertical legend grows DOWNWARD into margin reserved
    # for it, so the entry count cannot collide with the title however far the ladder is widened.
    theme.apply_side_legend(fig)
    fig.update_yaxes(title_text="Rebased to window start (1.0)", row=1, col=1)
    fig.update_yaxes(title_text="Multiple of premium paid", row=2, col=1)
    fig.update_yaxes(title_text="Implied volatility", row=3, col=1)
    if positions:
        fig.update_yaxes(title_text=f"{underlying} units", row=4, col=1)
        # Each kind of trade gets its own switch in the legend (2026-12-24, user). A marker's kind is
        # read off its shape. Only here, so the published pages keep the legend they have.
        kinds = {symbol: kind for kind, symbol in symbols.items()}
        for tr in fig.data:
            if tr.legendgroup in results:
                kind = kinds.get(tr.marker.symbol) if tr.mode == "markers" else None
                tag(tr, tr.legendgroup, *([kind] if kind else []),
                    key=tr.legendgroup if tr.showlegend is None else None)
            elif tr.legendgroup == "events":
                tag(tr, key=tr.name)
                tr.name = tr.name.capitalize()
            # The box that lists every series is headed by the date, so no line repeats it.
            if tr.mode != "markers" and tr.hovertemplate:
                tr.hovertemplate = tr.hovertemplate.replace("%{x|%Y-%m-%d}<br>", "")
        legend_filters_on(fig, spot.index)
        _hover_targets(fig)
    if opened is None:
        _open_on_two_strikes(fig, results)
    else:
        for tr in fig.data:
            if tr.legendgroup in results and tr.legendgroup not in opened:
                tr.visible = "legendonly"
    # Subplot titles are annotations, so they inherit neither the axis font nor apply_export_theme's
    # stamp — a label left on Plotly's default near-black vanishes into the dark export surface.
    for ann in fig.layout.annotations:
        ann.font.size = 11
        ann.font.color = theme.INK
    return _inline_theme(fig)


def dates_on_every_panel(fig, gap_px=24):
    """Month and year beneath every panel of a stacked chart, not only the last (2026-12-27, user).

    Each gap between panels grows by ``gap_px`` to hold the labels, and the figure grows by as much, so
    the panels keep their height. Call it LAST: it needs the final margins. A chart with one panel, or
    without dates along the bottom, is returned as it was.
    """
    panels = {tuple(ax.domain) for ax in fig.select_yaxes() if ax.domain and not ax.overlaying}
    if len(panels) < 2 or not any(ax.rangebreaks for ax in fig.select_xaxes()):
        return fig
    margin = fig.layout.margin
    # Plotly's own defaults where a margin was never set.
    old = fig.layout.height - (100 if margin.t is None else margin.t) - (80 if margin.b is None else margin.b)
    # Every panel but the lowest has a gap beneath it. A height on the paper moves up by the gaps below it.
    gaps = sorted(low for low, _ in panels)[1:]
    new = old + gap_px * len(gaps)
    move = lambda y: (y * old + gap_px * sum(y >= g - 1e-9 for g in gaps)) / new  # noqa: E731
    for ax in fig.select_yaxes():
        if ax.domain:
            ax.domain = [move(y) for y in ax.domain]
    for ann in fig.layout.annotations:
        if ann.yref == "paper":
            ann.y = move(ann.y)
    for shape in fig.layout.shapes:
        if shape.yref == "paper":
            shape.y0, shape.y1 = move(shape.y0), move(shape.y1)
    fig.update_layout(height=fig.layout.height + new - old)
    # Days appear only once a reader has zoomed in past a month, where month labels would repeat.
    fig.update_xaxes(showticklabels=True, tickformatstops=[
        dict(dtickrange=["M1", None], value="%b %Y"), dict(dtickrange=[None, "M1"], value="%d %b %Y")])
    return fig


def _trade_markers(res, line, label, colour, underlying, size=8, start=None):
    """One marker trace per kind of trade, sitting on ``line``, with the shared read-out.

    Each is hidden by its strategy OR by its kind in the legend (``viz.legend_filters``).
    """
    events = classify_option_events(res["blotter"], underlying)
    series = res["series"].loc[start:]
    if len(events):
        events = events[pd.to_datetime(events["ts"]) >= series.index[0]]
    out = []
    for kind, symbol in {**EVENT_SYMBOL, **STEP_SYMBOL}.items():
        rows = events[events["event"] == kind]
        if not len(rows):
            continue
        ts = pd.DatetimeIndex(rows["ts"])
        heading = kind
        if kind == MONETISE and res.get("trades") is not None:
            trades = res["trades"]
            if "event" in trades and "EXPIRY" in trades["event"].values:
                heading = "EXPIRY"
        out.append(tag(go.Scatter(
            x=ts, y=line.reindex(ts).to_numpy(), mode="markers", name=f"{label} {kind}",
            showlegend=False,
            marker=dict(color=colour, symbol=symbol, size=size,
                        line=dict(color=theme.INK, width=0.8)),
            customdata=event_customdata(rows, series, res["blotter"], underlying, True),
            hovertemplate=trade_hover(heading, label, series)), label, kind))
    return out


# The parts of an attribution, in the order they stack: realised nearest zero, as in the console.
_BANDS = [(leg, kind) for kind in ("realised", "unrealised") for leg in ("underlying", "options")]


def _attribution_traces(a, held, label, colour, underlying, stack, hatch="/"):
    """One strategy's bands and total line. Colour is the strategy, strength of fill the instrument,
    and texture whether it is banked (``theme.split_fill``). As in the console, a solid line is the
    realised total and a dashed one realised plus unrealised. ``held`` is ``blotter.positions``.

    Every band answers a hover with its own value, under the strategy's name (2026-12-24, user).
    """
    out, group = [], dict(legendgroup=f"return {label}", legendgrouptitle=dict(text=label))
    names = {"underlying": underlying, "options": "Puts"}
    for leg, kind in _BANDS:
        y = a[f"{leg}_{kind}"]
        # Gains stack above zero and losses below it, as in the rebalancing attribution, so two
        # losing legs add up instead of one hiding the other.
        # An empty half would still cost a trace, and slow every click.
        halves = [(side, part) for side, part in
                  (("up", y.clip(lower=0)), ("down", y.clip(upper=0))) if (part.abs() > 1e-9).any()]
        fill = theme.split_fill(colour, kind, theme.INSTRUMENT_STRENGTH[leg], hatch)
        for i, (side, part) in enumerate(halves):
            # The first half drawn carries the band's FULL value, so a band is listed once.
            read = dict(hoverinfo="skip") if i else dict(
                # Rounded first, and 0.0 added, so that dust does not print as "-0.0".
                customdata=(y.round(1) + 0.0).to_numpy(),
                hovertemplate=f"{names[leg]} {kind} %{{customdata:+.1f}}<extra></extra>")
            out.append(tag(go.Scatter(
                x=a.index, y=part.to_numpy(), stackgroup=f"{side}{stack}", mode="lines",
                name=f"{label} {leg} {kind}", showlegend=False, **read, **group,
                line=dict(color=fill["fillcolor"], width=0.5), **fill), label, f"{label}|{leg}|{kind}"))
    out.append(tag(go.Scatter(
        x=a.index, y=a["total"].to_numpy(), name=label, showlegend=False, **group,
        # Listed before its parts, although it is drawn after them.
        legendrank=1, line=dict(color=colour, width=2.2, dash="dash"),
        customdata=np.column_stack([a[["underlying", "options"]].round(1) + 0.0,
                                    held[["units", "contracts"]].reindex(a.index)]),
        # Holdings sit on this line because it stays when the bands are switched off.
        hovertemplate=("<b>Total %{y:+.1f}</b> = " + underlying + " %{customdata[0]:+.1f}, puts "
                       "%{customdata[1]:+.1f}<br>holds %{customdata[2]:.3f} " + underlying
                       + " units, %{customdata[3]:.2f} puts<extra></extra>")),
        label, f"{label}|total"))
    realised = a["underlying_realised"] + a["options_realised"]
    out.append(tag(go.Scatter(
        x=a.index, y=realised.to_numpy(), name=f"{label} realised total", showlegend=False, **group,
        legendrank=2, line=dict(color=colour, width=2.2),
        customdata=(realised.round(1) + 0.0).to_numpy(),
        hovertemplate="Realised total %{customdata:+.1f}<extra></extra>"),
        label, f"{label}|realised total"))
    return out


def _trade_keys(fig, underlying, results):
    """The legend rows for the kinds of trade these strategies made, one switch each."""
    seen = {k for r in results.values()
            for k in classify_option_events(r["blotter"], underlying)["event"]}
    for kind, symbol in {**EVENT_SYMBOL, **STEP_SYMBOL}.items():
        if kind in seen:
            fig.add_trace(tag(go.Scatter(
                x=[None], y=[None], mode="markers", name=kind.capitalize(), legendgroup="trades",
                legendgrouptitle=dict(text="Trades"), hoverinfo="skip",
                marker=dict(color=theme.INK, symbol=symbol, size=9)), key=kind), row=1, col=1)


# What a strategy's legend section can switch, by the name used in each trace's key.
_TOTALS = ("total", "realised total")
_PARTS = tuple(f"{leg}|{kind}" for leg, kind in _BANDS)


def _parts_open(shaded, label):
    """The switches that start on for one strategy (see ``shaded`` below)."""
    if isinstance(shaded, dict):
        return set(shaded.get(label, _TOTALS))
    return {*_TOTALS, *(_PARTS if label in shaded else ())}


def _part_keys(fig, label, colour, underlying, hatch="/", listed=True, on=(*_TOTALS, *_PARTS)):
    """One strategy's own legend section: its two totals, then each instrument's realised and
    unrealised part, every one a switch (2026-12-24, user). ``on`` names the switches that start on,
    so with only the totals in it, the four parts start switched off and only the two total lines
    are drawn."""
    group = dict(legendgroup=f"parts {label}", legendgrouptitle=dict(text=label), showlegend=listed,
                 x=[None], y=[None], mode="lines", hoverinfo="skip")
    for key, name, dash in (("realised total", "Realised total", "solid"),
                            ("total", "Realised + unrealised", "dash")):
        fig.add_trace(tag(go.Scatter(name=name, line=dict(color=colour, width=2.2, dash=dash),
                                     visible=True if key in on else "legendonly",
                                     **group), key=f"{label}|{key}", section=label), row=1, col=1)
    for leg, name in (("underlying", underlying), ("options", "Puts")):
        for kind in ("realised", "unrealised"):
            fill = theme.split_fill(colour, kind, theme.INSTRUMENT_STRENGTH[leg], hatch)
            fig.add_trace(tag(go.Scatter(
                name=f"{name} {kind}", fill="tozeroy",
                visible=True if f"{leg}|{kind}" in on else "legendonly",
                line=dict(color=fill["fillcolor"], width=0.5),
                **fill, **group), key=f"{label}|{leg}|{kind}", section=label), row=1, col=1)


def fig_equity_and_attribution(results, colours, underlying="SPY", opened=None, title="", sub="",
                               start=None, shaded=None):
    """Every strategy on one chart: its value above, and where its return came from below.

    ``results`` is ``fig_moneyness_stack``'s shape and ``colours`` maps each label to its colour.
    ``opened`` names the strategies shown at first; the rest wait in the legend, since more than
    two sets of overlaid areas cannot be read. In the lower panel each strategy stacks on its own,
    so its bands add up to its own dashed line.

    ``start`` opens the chart on a later day of the same runs, with every value and part counted from
    that day: how each strategy, holding what it held by then, did afterwards.

    ``shaded`` names the strategies whose realised and unrealised areas are filled at first
    (2026-12-24, user). The rest open on their two total lines, as overlapping areas are hard to
    read, and their areas wait in the legend. By default every strategy is shaded.
    A mapping ``{strategy: switches}`` names the lines and areas that start on one by one, from
    ``total``, ``realised total``, and ``underlying`` or ``options`` followed by ``|realised`` or
    ``|unrealised`` (2026-12-26, user). A strategy missing from it opens on its two totals.
    """
    opened = list(results) if opened is None else opened
    shaded = list(results) if shaded is None else shaded
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.06,
                        row_heights=[0.45, 0.55],
                        subplot_titles=("Portfolio value", "Return attribution"))
    spot = next(iter(results.values()))["series"]["spot"].loc[start:]
    fig.add_trace(go.Scatter(
        x=spot.index, y=_rebase(spot).to_numpy(), name=f"{underlying} only", legendgroup="rules",
        legendgrouptitle=dict(text="Strategies"),
        line=dict(color=theme.CATEGORICAL[0], width=2),
        hovertemplate=underlying + " only %{y:.3f}<extra></extra>"), row=1, col=1)
    marks = []
    for i, (label, res) in enumerate(results.items()):
        colour, visible = colours[label], True if label in opened else "legendonly"
        a = hedge_attribution(res["series"], res["blotter"], underlying, start)
        held = held_positions(res["blotter"], underlying, index=res["series"].index)
        equity = _rebase(res["series"]["equity"].loc[start:])
        # The value line is the strategy's switch: it hides everything drawn for it, in both panels.
        fig.add_trace(tag(go.Scatter(
            x=equity.index, y=equity.to_numpy(), name=label, legendgroup="rules",
            legendgrouptitle=dict(text="Strategies"), visible=visible,
            line=dict(color=colour, width=2),
            hovertemplate=label + " %{y:.3f}<extra></extra>"),
            label, key=label), row=1, col=1)
        # Neighbouring strategies hatch in different directions, so where they overlap all still show.
        for tr in _attribution_traces(a, held, label, colour, underlying, label, "/\\|"[i % 3]):
            # Only the areas belong to a stack. The two total lines follow the strategy alone, unless
            # ``shaded`` names them. A trace's last key is its own switch, "<strategy>|<part>".
            off = tr.meta["keys"][-1].split("|", 1)[1] not in _parts_open(shaded, label)
            fig.add_trace(tr.update(visible="legendonly" if off else visible), row=2, col=1)
        for row, line in ((1, equity), (2, a["total"])):
            marks += [(row, tr.update(visible=visible))
                      for tr in _trade_markers(res, line, label, colour, underlying, start=start)]
    # Trades last, so that no line or area covers one.
    for row, tr in marks:
        fig.add_trace(tr, row=row, col=1)
    _trade_keys(fig, underlying, results)
    # Only the strategies drawn have their parts listed. Switching one on adds its section.
    for i, label in enumerate(results):
        _part_keys(fig, label, colours[label], underlying, "/\\|"[i % 3], label in opened,
                   _parts_open(shaded, label))
    _hover_targets(fig)
    fig.add_hline(y=0.0, row=2, col=1, line=dict(color=theme.INK, width=1))
    _set_title(fig, title, sub)
    fig.update_layout(height=theme.STACKED_FIGURE_HEIGHT[3])
    theme.apply_side_legend(fig)
    legend_filters_on(fig, spot.index)
    fig.update_yaxes(title_text="Value (Start = 1.0)", row=1, col=1)
    fig.update_yaxes(title_text="Points of Starting Value", row=2, col=1)
    for ann in fig.layout.annotations:
        ann.font.size, ann.font.color = 12, theme.INK
    return _inline_theme(fig)


def fig_cost_basis(results, colours, underlying="SPY", opened=None, title="", sub="", start=None):
    """What each unit of the underlying has cost under each strategy, how many it holds, and its value.

    The first panel answers "is monetising the puts bringing my cost down?", after the Quant Guild
    chart in episode 116. The basis is ``strategies.blotter.cost_basis``: below the underlying's
    price, the portfolio is ahead of where it started even if its puts are worth nothing. The second
    panel separates a basis that fell because units were bought from one that fell because cash was
    kept. ``results``, ``colours``, ``opened`` and ``start`` are as in ``fig_equity_and_attribution``;
    the basis itself always counts from the first day of the run.
    """
    opened = list(results) if opened is None else opened
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.05,
                        row_heights=[0.46, 0.24, 0.30],
                        subplot_titles=(f"{underlying} price and effective cost basis",
                                        f"Units of {underlying} held", "Portfolio value"))
    bought = float(next(iter(results.values()))["series"]["spot"].iloc[0])
    spot = next(iter(results.values()))["series"]["spot"].astype(float).loc[start:]
    group = dict(legendgroup="rules", legendgrouptitle=dict(text="Strategies"))
    # Buying and holding: the price itself, one unit, and a basis that never moves.
    for row, y, text in ((1, spot, "price %{y:.1f}"), (3, _rebase(spot), "only %{y:.3f}")):
        fig.add_trace(tag(go.Scatter(
            x=spot.index, y=y.to_numpy(), name=f"{underlying} only", showlegend=row == 1, **group,
            line=dict(color=theme.CATEGORICAL[0], width=2),
            hovertemplate=f"{underlying} {text}<extra></extra>"),
            underlying, key=underlying if row == 1 else None), row=row, col=1)
    fig.add_hline(y=bought, row=1, col=1,
                  line=dict(color=theme.CATEGORICAL[0], width=1.2, dash="dash"),
                  annotation_text=f"{underlying} bought at the start, {bought:.1f}",
                  annotation_position="bottom right")
    marks = []
    for label, res in results.items():
        colour, visible = colours[label], True if label in opened else "legendonly"
        c = cost_basis(res["series"], res["blotter"], underlying).loc[start:]
        puts = held_positions(res["blotter"], underlying, index=res["series"].index)["contracts"]
        read = np.column_stack([c["cash"], puts.loc[start:]])
        lines = ((1, c["basis"], " effective basis %{y:.1f}, cash %{customdata[0]:.1f}"),
                 (2, c["units"], " %{y:.3f} units, %{customdata[1]:.2f} puts"),
                 (3, _rebase(res["series"]["equity"].loc[start:]), " %{y:.3f}"))
        for row, line, text in lines:
            fig.add_trace(tag(go.Scatter(
                x=line.index, y=line.to_numpy(), name=label, showlegend=row == 1, visible=visible,
                customdata=read, **group,
                # Units change only on a trade, so the first two panels move in steps.
                line=dict(color=colour, width=2, shape="linear" if row == 3 else "hv"),
                hovertemplate=label + text + "<extra></extra>"),
                label, key=label if row == 1 else None), row=row, col=1)
            marks += [(row, tr.update(visible=visible))
                      for tr in _trade_markers(res, line, label, colour, underlying, 7, start)]
    for row, tr in marks:
        fig.add_trace(tr, row=row, col=1)
    _trade_keys(fig, underlying, results)
    _hover_targets(fig)
    _set_title(fig, title, sub)
    fig.update_layout(height=theme.STACKED_FIGURE_HEIGHT[4])
    theme.apply_side_legend(fig)
    legend_filters_on(fig, spot.index)
    for row, text in enumerate(("Price per Unit ($)", f"{underlying} Units", "Value (Start = 1.0)"), 1):
        fig.update_yaxes(title_text=text, row=row, col=1)
    for ann in fig.layout.annotations:
        ann.font.size, ann.font.color = 12, theme.INK
    return _inline_theme(fig)


def fig_hedge_attribution(results, colours, underlying="SPY", title="", sub=""):
    """One panel per strategy: its return split into the underlying it held and its options.

    ``results`` is ``fig_moneyness_stack``'s shape. The bands stack to the total line on every day
    (``strategies.attribution.hedge_attribution``), and are drawn exactly as in
    ``fig_equity_and_attribution``: colour is the strategy, strength the instrument, texture
    realised or unrealised. Every panel shares one scale, so areas can be compared down the page.
    Trades sit on the total line with the shared read-out.
    """
    fig = make_subplots(rows=len(results), cols=1, shared_xaxes=True, shared_yaxes="all",
                        vertical_spacing=0.035, subplot_titles=list(results))
    for row, (label, res) in enumerate(results.items(), start=1):
        a = hedge_attribution(res["series"], res["blotter"], underlying)
        held = held_positions(res["blotter"], underlying, index=res["series"].index)
        for tr in _attribution_traces(a, held, label, colours[label], underlying, row):
            fig.add_trace(tr, row=row, col=1)
        for tr in _trade_markers(res, a["total"], label, colours[label], underlying):
            fig.add_trace(tr, row=row, col=1)
        fig.add_hline(y=0.0, row=row, col=1, line=dict(color=theme.GRID, width=1))
        fig.update_yaxes(title_text="Points", row=row, col=1)
    _trade_keys(fig, underlying, results)
    for label in results:
        _part_keys(fig, label, colours[label], underlying)
    _hover_targets(fig)
    _set_title(fig, title, sub)
    fig.update_layout(height=210 * len(results) + 190)
    theme.apply_side_legend(fig)
    legend_filters_on(fig, next(iter(results.values()))["series"].index)
    for ann in fig.layout.annotations:
        ann.font.size, ann.font.color = 12, theme.INK
    return _inline_theme(fig)


def fig_score_grid(scores, value_col="score", row="config", col="window", title="",
                   trial_count=None, normalise="column", colourbar_title=None,
                   text_format="{:.2f}", midpoint=None, higher_is_better=True, note=None,
                   aggfunc="mean", calibrate=False):
    """The coloured score grid — one cell per (row, col) pair, text the raw value.

    ==========================================================================
    COLOUR IS NORMALISED WITHIN EACH COLUMN BY DEFAULT, AND THAT IS THE POINT.
    A single colour scale across the whole grid compares a GFC cell with a calm
    2017 cell, and those are not comparable: every configuration scores around
    -0.8 through the GFC and around +5 through 2017, so a shared scale paints
    the entire crisis column one shade of red and the entire calm column one
    shade of blue. The grid then shows which REGIME was benign — which nobody
    needs a grid to learn — and hides the only thing it was drawn for, which is
    which configuration did better WITHIN a regime.
    Normalising per column puts each window on its own 0-1 scale, so colour
    answers "best to worst inside this window" and the printed number carries
    the magnitude. ``normalise=None`` restores one shared scale for the cases
    where cross-column magnitude IS the question (the SPY-relative grid, where
    1.0 means the same thing in every column).
    ==========================================================================

    Floor-bound cells are MARKED WITH AN ASTERISK, never with a different colour scale. Changing
    the scale would make a floored cell look like a score — the one thing the flag exists to
    prevent — whereas an asterisk beside the number says "this denominator was set by the floor,
    not by the strategy" without altering the reader's sense of magnitude.

    ``higher_is_better=False`` (13-02.1) flips the colour scale for a quantity where SMALLER is
    better — the max-drawdown grid — so blue means "better" on every grid on the page and a reader
    never has to re-learn the colours between two adjacent figures. ``note`` replaces the
    sub-line's metric description, since the asterisk note only means anything on a ratio with a
    floored denominator.

    ``calibrate`` (2026-12-26, user) runs the shared scale from the lowest cell to the highest, for a
    grid whose cells all lie on one side of any natural midpoint and would otherwise be one colour.
    """
    # ``aggfunc`` (2026-11-14): "median" gives the grid a reader can trust when one window is an
    # outlier, as the March 2020 aftermath is over the random windows.
    pivot = scores.pivot_table(index=row, columns=col, values=value_col, aggfunc=aggfunc,
                               sort=False)
    floored = scores.pivot_table(index=row, columns=col, values="floor_bound", aggfunc="max",
                                 sort=False) if "floor_bound" in scores.columns else None
    # A NUMERIC parameter axis is put in numeric order (2026-11-14). sort=False keeps window
    # columns in their narrative order, but it also kept strikes in the order rows were appended,
    # so the 0.700-0.775 strikes added by 13-02.2 printed to the right of 1.000.
    if pd.api.types.is_numeric_dtype(pivot.columns):
        pivot = pivot.sort_index(axis=1)
        floored = floored.reindex(columns=pivot.columns) if floored is not None else None
    if pd.api.types.is_numeric_dtype(pivot.index):
        pivot = pivot.sort_index()
        floored = floored.reindex(index=pivot.index) if floored is not None else None

    raw = pivot.to_numpy(dtype=float)
    if normalise == "column":
        # Per-column min-max onto 0-1. A column whose values are all equal would divide by zero;
        # it becomes 0.5 (uniform mid-tone), which is the honest rendering of "nothing to choose
        # between these".
        lo = np.nanmin(raw, axis=0)
        hi = np.nanmax(raw, axis=0)
        span = np.where(np.isclose(hi, lo), np.nan, hi - lo)
        z = np.where(np.isnan(span), 0.5, (raw - lo) / span)
        # Lower-is-better quantities are flipped onto the same 0-1 scale, so 1.0 (blue) is the
        # best cell in its column whichever direction the raw number runs.
        if not higher_is_better:
            z = 1.0 - z
        colourscale, zmid = "RdBu", None
        # Kept short: the longer "rank within column (0-1)" ran off the figure's right edge.
        bar_title = colourbar_title or "Rank in<br>window"
    else:
        z = raw
        # RdBu runs red (low) to blue (high); reversed when lower is better, for the reason above.
        colourscale = "RdBu" if higher_is_better else "RdBu_r"
        # Zero is the only meaningful anchor a Calmar has; 1.0 is the anchor for a ratio against
        # the index. Passed explicitly rather than guessed from the column name.
        zmid = None if calibrate else 0.0 if midpoint is None else midpoint
        bar_title = colourbar_title or value_col

    # Cell text: the RAW value in every case, with an asterisk where the floor bound. Built as
    # strings rather than left to `texttemplate`, because the asterisk is conditional per cell and
    # because under column normalisation `z` is no longer the number a reader wants to see.
    text = []
    for i, r in enumerate(pivot.index):
        line = []
        for j, cc in enumerate(pivot.columns):
            v = raw[i, j]
            if not np.isfinite(v):
                line.append("")
                continue
            star = "*" if (floored is not None and bool(floored.loc[r, cc])) else ""
            line.append(text_format.format(v) + star)
        text.append(line)

    fig = go.Figure(go.Heatmap(
        z=z, x=[str(c) for c in pivot.columns], y=[str(r) for r in pivot.index],
        text=text, texttemplate="%{text}",
        # `customdata` carries the RAW value so the hover never shows the normalised one — a
        # tooltip reading "0.73" for a cell printed "-0.86" would look like a bug.
        customdata=raw,
        colorscale=colourscale, zmid=zmid, colorbar=dict(title=bar_title),
        hovertemplate=(f"{row}: %{{y}}<br>{col}: %{{x}}<br>"
                       f"{value_col}: %{{customdata:.3f}}<extra></extra>")))

    trials = f" — {trial_count} trials" if trial_count is not None else ""
    scale = ("colour normalised WITHIN each column, so it ranks inside a window and not across "
             "windows; the printed number is the raw value"
             if normalise == "column" else "one shared colour scale across the whole grid")
    direction = "" if higher_is_better else " Lower is better here, so the colours are flipped."
    floor_note = (f" Floor {scoring.DRAWDOWN_FLOOR:.0%}; * = drawdown set by the floor."
                  if note is None else f" {note}")
    _set_title(fig, title, f"IN-SAMPLE{trials}. {scale}.{direction}{floor_note} {MARK_CAVEAT}.")
    fig.update_layout(height=fig.layout.margin.t + 80 + 42 * max(len(pivot.index), 3))
    return _inline_theme(fig)


# ============================================================================
# TASK 4 — THE SURFACE FIGURES.
#
# All four read the SAME two axes in the same orientation: moneyness across,
# monetisation drawdown down. The raw heatmap and the fitted contour therefore
# sit on identical axes, which is the whole point of drawing both — the
# smoothing has to be legible as a CONTINUATION of the design points rather
# than as a separate object that happens to be nearby.
# ============================================================================

# The two swept parameters, named once. Every figure below and the sweep script read these, so a
# renamed column breaks in one place rather than four.
X_PARAM = "floor"
Y_PARAM = "monetise_drawdown"
X_LABEL = "Moneyness (strike / spot)"
Y_LABEL = "Monetisation drawdown"


def _mesh(fit, xs, ys):
    """Predicted surface on a rectangular mesh, shaped ``(len(ys), len(xs))`` for a heatmap.

    Plotly's ``z`` is row-major with rows on the Y axis, so the transpose matters and is done
    once here rather than at four call sites where three of them would eventually be wrong.
    """
    gx, gy = np.meshgrid(xs, ys, indexing="xy")
    z = np.asarray(fit.predict(gx.ravel(), gy.ravel()), dtype=float)
    return z.reshape(gx.shape)


def fig_grid_heatmap(scores, title="", trial_count=None, aggfunc="mean", calibrate=False, note=None):
    """THE RAW DESIGN POINTS — moneyness across, monetisation drawdown down, colour the score
    pooled over every window. No smoothing anywhere: this is what was actually simulated.

    POOLING ACROSS WINDOWS AVERAGES REGIMES WHOSE LEVELS DIFFER BY A FACTOR OF SIX (around -0.8
    through the GFC against around +5 through 2017), so this figure is dominated by the calm
    windows and should be read as "the pooled design", not as a verdict. The per-window panel
    below is where a moving optimum becomes visible, and it is the more informative figure of
    the two. Both are kept because AC-6 asks for the unsmoothed design points as their own
    object.
    """
    return fig_score_grid(scores, value_col="score", row=Y_PARAM, col=X_PARAM,
                          title=title or f"Raw grid — {SCORE_LABEL}, pooled over all windows",
                          trial_count=trial_count, normalise=None,
                          colourbar_title=f"{aggfunc.capitalize()}<br>relative score",
                          text_format="{:.2f}", aggfunc=aggfunc, calibrate=calibrate, note=note)


def fig_window_surfaces(fits, optima, bounds, title="", trial_count=None, n_mesh=60):
    """ONE PANEL PER INDICATIVE WINDOW, each with its own fitted surface and its own optimum.

    THE MOST INFORMATIVE OUTPUT OF THE PLAN, and the reason pooling alone would be a mistake:
    four windows are four REGIMES, not four replicates of one quantity. The spread between the
    panels is SIGNAL. If the optimum sits in roughly the same place in each, a single parameter
    choice is defensible; if it moves, a single pooled optimum is the wrong object and 13-03
    should be validating a regime-conditional rule instead. Either way it is a finding, and it
    is only visible side by side.

    Each panel carries its OWN colour scale, for the same reason ``fig_score_grid`` normalises
    per column: a shared scale across a crisis panel and a calm panel shows which regime was
    benign and hides where each one's optimum is.
    """
    names = list(fits)
    cols = min(3, max(1, len(names)))
    rows = int(np.ceil(len(names) / cols))
    fig = make_subplots(rows=rows, cols=cols, subplot_titles=names,
                        horizontal_spacing=0.07, vertical_spacing=0.12)

    (lox, hix), (loy, hiy) = bounds
    xs = np.linspace(lox, hix, n_mesh)
    ys = np.linspace(loy, hiy, n_mesh)

    for i, name in enumerate(names):
        r, c = divmod(i, cols)
        fig.add_trace(go.Heatmap(
            z=_mesh(fits[name], xs, ys), x=xs, y=ys, colorscale="RdBu",
            # One colour bar per panel would take half the figure; the scales differ per panel
            # anyway, so a single shared bar would be a lie. Dropped entirely and the optimum
            # marker plus the panel title carry the reading instead.
            showscale=False,
            hovertemplate=(f"{X_LABEL}: %{{x:.3f}}<br>{Y_LABEL}: %{{y:.3f}}"
                           "<br>fitted: %{z:.3f}<extra></extra>")), row=r + 1, col=c + 1)
        opt = optima[name]
        fig.add_trace(go.Scatter(
            x=[opt.point[0]], y=[opt.point[1]], mode="markers",
            marker=dict(color=theme.INK, symbol="x", size=11, line=dict(width=1)),
            showlegend=False,
            hovertemplate=(f"<b>{name} optimum</b><br>{X_LABEL} %{{x:.3f}}"
                           f"<br>{Y_LABEL} %{{y:.3f}}<br>fitted {opt.value:.3f}"
                           f"<br>curvature {opt.curvature:.1f}<extra></extra>")),
            row=r + 1, col=c + 1)

    trials = f" — {trial_count} trials" if trial_count is not None else ""
    _set_title(fig, title or "Fitted surface per indicative window — x marks each optimum",
               f"IN-SAMPLE{trials}. Each panel has its OWN colour scale: a shared one would show "
               f"which regime was benign and hide where each optimum is. {MARK_CAVEAT}.")
    fig.update_layout(height=300 * rows + 160)
    fig.update_xaxes(title_text=X_LABEL)
    fig.update_yaxes(title_text=Y_LABEL)
    for ann in fig.layout.annotations:
        ann.font.size = 11
        ann.font.color = theme.INK
    return _inline_theme(fig)


def fig_pooled_contour(fit, scores, opt, bounds, title="", trial_count=None, n_mesh=80,
                       subtitle="", colourbar_title="Fitted", centre=None, limits=None,
                       values=False, statistic="medians", form=".2f", step=0.02, reverse=False):
    """THE POOLED SURFACE AS A FILLED CONTOUR, WITH THE DESIGN POINTS DRAWN ON TOP.

    Same axes and same orientation as ``fig_grid_heatmap``, deliberately, so the two can be read
    one after the other. The design points are overlaid as open markers rather than left to the
    reader's memory of the previous figure: a contour that bulges where there is no design point
    underneath it is the smoother inventing structure, and that is visible here and nowhere else.

    For surfaces that are compared with one another (2026-12-26, user): ``centre`` is the score drawn
    in white and ``limits`` the lowest and highest colour, so that one colour means one score on all
    of them. ``values`` prints the SIMULATED score at each design point in place of its circle, so
    the smoothing can be checked by eye. ``opt=None`` leaves the cross out, for a surface with no
    single peak to mark. ``statistic`` names what those numbers are when they are not medians, ``form``
    is their format and ``step`` the gap between two colours (13-09). ``reverse`` turns the colours
    round, for a measure where lower is better, such as a drawdown (13-10).
    """
    (lox, hix), (loy, hiy) = bounds
    xs = np.linspace(lox, hix, n_mesh)
    ys = np.linspace(loy, hiy, n_mesh)

    fig = go.Figure(go.Contour(
        z=_mesh(fit, xs, ys), x=xs, y=ys, colorscale="RdBu",
        contours=dict(showlabels=True, labelfont=dict(size=10, color=theme.INK)),
        # Short colour-bar title: the long one wrapped into the legend on the right (D5). The
        # quantity is spelled out in the figure title instead.
        colorbar=dict(title=colourbar_title),
        hovertemplate=(f"{X_LABEL}: %{{x:.3f}}<br>{Y_LABEL}: %{{y:.3f}}"
                       "<br>fitted: %{z:.3f}<extra></extra>")))
    if reverse:
        fig.data[0].reversescale = True
    if limits is not None:
        # Fixed steps as well as fixed ends: left alone, each surface picks its own contour levels.
        fig.data[0].update(zmin=limits[0], zmax=limits[1], zmid=centre, autocontour=False)
        fig.data[0].contours.update(start=limits[0], end=limits[1], size=step)
    if limits is not None and centre is None and limits[0] < 1.0 < limits[1]:
        # The colours run from the lowest score to the highest, so white is only their middle. This
        # line says where SPY's own score lies.
        fig.add_trace(go.Contour(
            z=_mesh(fit, xs, ys), x=xs, y=ys, name="SPY = 1.0", showlegend=True, showscale=False,
            hoverinfo="skip", contours=dict(start=1.0, end=1.0, size=1, coloring="none"),
            line=dict(color=theme.INK, width=2.6, dash="dash")))
    if values:
        # The printed scores take the place of the contour labels, which would run through them.
        fig.data[0].contours.showlabels = False

    pooled = scores.groupby([X_PARAM, Y_PARAM])["score"].mean().reset_index()
    fig.add_trace(go.Scatter(
        x=pooled[X_PARAM], y=pooled[Y_PARAM], mode="markers", name="Design points",
        marker=dict(color=theme.INK, symbol="circle-open", size=7, line=dict(width=1.2)),
        customdata=pooled["score"],
        hovertemplate=(f"{X_LABEL}: %{{x:.3f}}<br>{Y_LABEL}: %{{y:.3f}}"
                       "<br>simulated: %{customdata:.3f}<extra></extra>")))
    if values:
        # Dark text on the pale middle of the scale, white on its two dark ends.
        mid = centre if centre is not None else 0.0 if limits is None else sum(limits) / 2
        half = np.inf if limits is None else max(abs(x - mid) for x in limits)
        pale = (pooled["score"] - mid).abs() < 0.55 * half
        # Numbers on the border are moved inside it, or half of each would fall off the surface.
        place = [f"{'top' if y == loy else 'bottom' if y == hiy else 'middle'} "
                 f"{'right' if x == lox else 'left' if x == hix else 'center'}"
                 for x, y in zip(pooled[X_PARAM], pooled[Y_PARAM])]
        next(t for t in fig.data if t.name == "Design points").update(
            mode="text", textposition=place, text=[format(s, form) for s in pooled["score"]],
                           name=f"Simulated {statistic.removesuffix('s')}",
                           textfont=dict(size=11, color=np.where(pale, theme.PAGE_BG, theme.INK)))
    if opt is not None:
        fig.add_trace(go.Scatter(
            x=[opt.point[0]], y=[opt.point[1]], mode="markers", name="In-sample optimum",
            marker=dict(color=theme.CATEGORICAL[1], symbol="x", size=13, line=dict(width=1)),
            hovertemplate=(f"<b>in-sample optimum</b><br>{X_LABEL} %{{x:.3f}}"
                           f"<br>{Y_LABEL} %{{y:.3f}}<extra></extra>")))

    trials = f" — {trial_count} trials" if trial_count is not None else ""
    _set_title(fig, title or "Pooled fitted surface, on the same axes as the raw grid",
               f"{subtitle + ' ' if subtitle else ''}In-sample{trials}. "
               + (f"Numbers are the simulated {statistic}, and the colour between them is fitted. "
                  if values else
                  "Open circles are the SIMULATED design points; the contour between them is "
                  "fitted. A bulge with no point under it is the smoother inventing structure. ")
               + f"{MARK_CAVEAT}.")
    fig.update_layout(xaxis_title=X_LABEL, yaxis_title=Y_LABEL, height=720)
    # Marker keys BELOW the x-axis, colour bar alone on the right (D5): the two used to share
    # the right-hand strip and their text overprinted.
    apply_bottom_legend(fig)
    return _inline_theme(fig)


def fig_pooled_surface_3d(fit, opt, snap, bounds, title="", trial_count=None, n_mesh=60):
    """THE POOLED SURFACE IN THREE DIMENSIONS, with the continuous optimum and the NEAREST
    TRADEABLE STRIKE both marked.

    The pair of markers is the point of the figure. A surface's optimum is a real number — "0.914
    of spot" — and no exchange lists that strike. If the two markers sit at visibly different
    heights, the surface is too sharp for its own optimum to mean anything deployable, and that
    is the finding rather than a rounding footnote. If they are indistinguishable, the
    recommendation survives being rounded, which is the strongest form this result can take.
    """
    (lox, hix), (loy, hiy) = bounds
    xs = np.linspace(lox, hix, n_mesh)
    ys = np.linspace(loy, hiy, n_mesh)
    z = _mesh(fit, xs, ys)

    fig = go.Figure(go.Surface(
        z=z, x=xs, y=ys, colorscale="RdBu", opacity=0.92,
        colorbar=dict(title="Fitted"),
        hovertemplate=(f"{X_LABEL}: %{{x:.3f}}<br>{Y_LABEL}: %{{y:.3f}}"
                       "<br>fitted: %{z:.3f}<extra></extra>")))

    snapped_value = opt.value - (snap.cost if np.isfinite(snap.cost) else 0.0)
    fig.add_trace(go.Scatter3d(
        x=[opt.point[0], snap.moneyness], y=[opt.point[1], opt.point[1]],
        z=[opt.value, snapped_value], mode="markers+text",
        text=[f"continuous {opt.point[0]:.4f}", f"strike {snap.strike:.0f} ({snap.moneyness:.3f})"],
        textposition="top center", textfont=dict(color=theme.INK, size=10),
        marker=dict(color=[theme.CATEGORICAL[1], theme.CATEGORICAL[3]], size=6,
                    symbol=["x", "diamond"]),
        name="Optimum vs nearest tradeable strike",
        hovertemplate="%{text}<br>fitted %{z:.4f}<extra></extra>"))

    trials = f" — {trial_count} trials" if trial_count is not None else ""
    cost = f"{snap.cost:.4f}" if np.isfinite(snap.cost) else "n/a"
    _set_title(fig, title or "Pooled fitted surface — continuous optimum and nearest strike",
               f"IN-SAMPLE{trials}. Snapping cost {cost} in score units. Curvature at the "
               f"optimum {opt.curvature:.1f}. Drag to rotate. Needs WebGL: open in Chrome or Edge "
               f"if this panel is blank. {MARK_CAVEAT}.")
    fig.update_layout(
        scene=dict(xaxis_title=X_LABEL, yaxis_title=Y_LABEL, zaxis_title="Fitted"),
        height=760)
    return _inline_theme(fig)


def fig_window_paths(window_name, scores, results, spot, reentry_iv=None, underlying="SPY"):
    """THE BEST, SECOND-BEST AND WORST configurations for ONE window, as PATHS.

    A cell in a heatmap is a number; the same cell as an equity path next to SPY through the GFC
    is an argument. This is the figure a human reads first.

    SECOND BEST is included, and not as padding: the gap between first and second IS the
    plateau-versus-spike question in path form. If the two are indistinguishable the surface is
    flat there, and that is readable without consulting a curvature number. If the best is
    visibly apart from the second on one window and not on another, the optimum is sharp in one
    regime and broad in the other — which a single pooled curvature would average away.

    Delegates the drawing to ``fig_moneyness_stack``, so these three paths come with the same
    three panels as every other path figure in the plan: equity with fills marked, value as a
    multiple of premium, and the vol gate. Selecting three configurations and then drawing them
    a DIFFERENT way would make this the one panel in the set that cannot be compared with the
    others.
    """
    rows = scores[(scores["window"] == window_name) & scores["score"].notna()]
    rows = rows.sort_values("score", ascending=False)
    if len(rows) < 2:
        raise ValueError(f"{window_name}: need at least 2 scored configurations, got {len(rows)}")

    picks = [("best", rows.iloc[0]), ("worst", rows.iloc[-1])]
    if len(rows) > 2:
        picks.insert(1, ("2nd", rows.iloc[1]))
    chosen = {f"{rank} — {r['config']} ({r['score']:.2f})": results[r["config"]]
              for rank, r in picks}

    kind = rows.iloc[0].get("kind", "")
    return fig_moneyness_stack(
        chosen, spot, reentry_iv=reentry_iv, underlying=underlying,
        title=f"{window_name} ({kind}) — best, second-best and worst by relative score")


def fig_pooled_spline(fit, scores, bounds, title="", trial_count=None, n_mesh=80):
    """The pooled smooth drawn on the SAME axes and the SAME colour scale as the pooled raw grid.

    Separate from ``fig_pooled_contour`` only in that it is a heatmap rather than a contour, so
    it can be put directly beside ``fig_score_grid``'s pooled output and read as the same object
    with the gaps filled in. That adjacency is the argument: smoothing is a continuation of the
    design points, not a different claim about them.
    """
    (lox, hix), (loy, hiy) = bounds
    xs = np.linspace(lox, hix, n_mesh)
    ys = np.linspace(loy, hiy, n_mesh)
    pooled = scores.groupby([X_PARAM, Y_PARAM])["score"].mean()

    fig = go.Figure(go.Heatmap(
        z=_mesh(fit, xs, ys), x=xs, y=ys, colorscale="RdBu",
        # Pinned to the RANGE OF THE DESIGN POINTS, not to the fitted surface's own range, so
        # this figure and the raw pooled grid share a scale and a colour means one thing across
        # the pair. A fitted surface that overshoots the data then shows as saturated colour,
        # which is the correct signal.
        zmin=float(pooled.min()), zmax=float(pooled.max()),
        colorbar=dict(title="Fitted"),
        hovertemplate=(f"{X_LABEL}: %{{x:.3f}}<br>{Y_LABEL}: %{{y:.3f}}"
                       "<br>fitted: %{z:.3f}<extra></extra>")))

    trials = f" — {trial_count} trials" if trial_count is not None else ""
    _set_title(fig, title or "Pooled spline, on the raw grid’s axes and colour range",
               f"IN-SAMPLE{trials}. Colour range pinned to the SIMULATED points, so saturation "
               f"means the fit overshot the data. {MARK_CAVEAT}.")
    fig.update_layout(xaxis_title=X_LABEL, yaxis_title=Y_LABEL, height=620)
    return _inline_theme(fig)


# ============================================================================
# 13-02.1 — THE FITTING PROCEDURE, BUILT UP IN LAYERS, BEFORE ANY SURFACE.
#
# The page used to jump straight from a grid of numbers to a 2-D tensor smooth.
# These two figures put the 1-D step in front of it, at a FIXED monetisation
# trigger: first the raw observations (one point per strike per window), then
# each fitting layer drawn through them. Only once a reader has seen a curve go
# through points they can count does a surface through 54 of them mean anything.
# ============================================================================

# One colour per market type, shared by every figure that separates windows this way.
KIND_COLOUR = {scoring.DRAWDOWN: theme.CATEGORICAL[7], "calm": theme.CATEGORICAL[2],
               "mixed": theme.CATEGORICAL[6]}


def fig_strike_fit_layers(points, layers, active, title="", subtitle="", trial_count=None,
                          n_mesh=200, colour_by="window", show_median=False):
    """Scatter of the score against moneyness, one point per (strike, window), with fit layers.

    Parameters
    ----------
    points : DataFrame
        ``floor``, ``window``, ``kind`` and ``score`` at ONE monetisation depth. Coloured by
        window, so a reader sees six observations stacked above each strike and can tell which
        regime each came from.
    layers : dict
        name -> ``{"fit": SmoothFit, "knots": array or None, "colour": str, "dash": str}``.
    active : iterable
        The layer names drawn VISIBLE. Every other layer is still added, as ``legendonly``, so a
        click on its legend entry overlays it for comparison. One builder serves the three
        figures the page shows in sequence (polynomial, regression spline, P-spline) by changing
        only this argument, so the three cannot drift apart in scale or styling.

    Knots are drawn as vertical lines in the SAME legend group as their fit, so hiding a fit
    hides its knots and the picture never shows knots belonging to a curve that is not on it.

    ``colour_by="kind"`` (2026-11-14) colours points by regime rather than by window, with one
    legend entry per regime. Twenty random windows as twenty legend entries wrapped into a block
    taller than the space reserved for it and covered the plot. ``show_median`` adds the median
    score across windows at each strike as crosses, the robust centre the section ranks on.
    """
    active = set(active)
    fig = go.Figure()

    # SPY's own score is 1.0 on every window by construction, so the benchmark is a horizontal
    # line rather than a series: above it a configuration beat holding the index.
    fig.add_hline(y=1.0, line=dict(color=theme.INK, width=1.0, dash="dash"),
                  annotation_text="SPY = 1.0", annotation_position="bottom right")

    windows = list(dict.fromkeys(points["window"]))
    kinds_shown = set()
    for i, window in enumerate(windows):
        grp = points[points["window"] == window].sort_values("floor")
        kind = grp["kind"].iloc[0] if "kind" in grp else ""
        if colour_by == "kind":
            # One legend entry per regime: the first window of each kind carries it.
            colour = KIND_COLOUR.get(kind, theme.MUTED)
            extra = dict(legendgroup=f"kind-{kind}", showlegend=kind not in kinds_shown,
                         name=f"{kind} window")
            kinds_shown.add(kind)
        else:
            colour = theme.CATEGORICAL[(i + 1) % len(theme.CATEGORICAL)]
            extra = dict(name=f"{window} ({kind})")
        fig.add_trace(go.Scatter(
            x=grp["floor"], y=grp["score"], mode="markers", **extra,
            # Drawdown windows as filled circles, calm as open ones: the regime is the first
            # thing to read off a point, before which window it was.
            marker=dict(color=colour, size=9,
                        symbol="circle" if kind == scoring.DRAWDOWN else "circle-open",
                        line=dict(color=colour, width=1.6)),
            hovertemplate=(f"{window}<br>{X_LABEL} %{{x:.3f}}<br>score %{{y:.3f}}"
                           "<extra></extra>")))

    if show_median:
        med = points.groupby("floor")["score"].median()
        fig.add_trace(go.Scatter(
            x=med.index, y=med.to_numpy(), mode="markers", name="Median across windows",
            marker=dict(color=theme.INK, symbol="x", size=13, line=dict(width=1)),
            hovertemplate=f"median<br>{X_LABEL} %{{x:.3f}}<br>score %{{y:.3f}}<extra></extra>"))

    lo, hi = float(points["floor"].min()), float(points["floor"].max())
    xs = np.linspace(lo, hi, n_mesh)
    y_lo, y_hi = float(points["score"].min()), float(points["score"].max())
    for name, spec in layers.items():
        visible = True if name in active else "legendonly"
        fit = spec["fit"]
        fig.add_trace(go.Scatter(
            x=xs, y=np.asarray(fit.predict(xs), dtype=float), mode="lines", name=name,
            legendgroup=name, visible=visible,
            line=dict(color=spec["colour"], width=2.6, dash=spec.get("dash", "solid")),
            hovertemplate=(f"{name}<br>{X_LABEL} %{{x:.3f}}<br>fitted %{{y:.3f}}"
                           f"<br>edf {fit.edf:.2f}, R2 {fit.r2:.3f}<extra></extra>")))
        knots = spec.get("knots")
        if knots is not None and len(knots):
            # One trace of vertical segments separated by None gaps, rather than one shape per
            # knot, because shapes cannot join a legend group and so could not be hidden with
            # the fit they belong to.
            kx, ky = [], []
            for k in knots:
                kx += [float(k), float(k), None]
                ky += [y_lo, y_hi, None]
            fig.add_trace(go.Scatter(
                x=kx, y=ky, mode="lines", name=f"{name} — knots", legendgroup=name,
                visible=visible, showlegend=False,
                line=dict(color=spec["colour"], width=1.0, dash="dot"),
                hovertemplate="knot at %{x:.4f}<extra></extra>"))

    trials = f" — {trial_count} trials" if trial_count is not None else ""
    _set_title(fig, title or "Score against moneyness at a fixed trigger, with fitted curves",
               f"{subtitle + ' ' if subtitle else ''}IN-SAMPLE{trials}. Filled = drawdown "
               f"window, open = calm. Dotted verticals are knots; click a legend entry to overlay "
               f"another fit. {MARK_CAVEAT}.")
    fig.update_layout(xaxis_title=X_LABEL, yaxis_title=SCORE_LABEL, height=640,
                      hovermode="closest")
    apply_bottom_legend(fig, gap=0.14, margin_b=170)
    return _inline_theme(fig)


# The types of window, in the order every chart lists them. Texture tells them apart, in one colour
# (2026-12-26, user): solid, a ring, dots and hatching. The last two are drawn by the page script.
KIND_TEXTURE = {"all": None, scoring.DRAWDOWN: "ring", "mixed": "dots", "calm": "hatch"}


# What the strike charts open on: the medians below and the middle of the spread (2026-12-26, user).
STRIKE_OPEN = ("all", scoring.DRAWDOWN, "calm", "90th percentile", "10th percentile")


def fig_strike_medians(scores, layers=None, active=(), kind_fits=None, title="", subtitle=""):
    """The MEDIAN score at each strike, for all windows and for each type, with fitted curves.

    One builder for the main report and for every step of Appendix C's fitting section, so that the
    points never change while the curve through them does. ``scores`` holds one trigger.

    Medians are white and told apart by texture. Short lines give the spread over all windows: the
    widest are the best and worst window, the narrower ones the 90th and 10th percentiles. The legend
    lists the medians first, then the spread, then the curves, and ``STRIKE_OPEN`` names what is shown
    when the chart opens. ``layers`` is
    ``option_grid_sweep.fit_strike_layers``'s shape, with the names in ``active`` drawn and the rest in
    the legend. ``kind_fits`` maps a type to the same procedure's fit on that type's medians, also in
    the legend.
    """
    by = scores.groupby("floor")["score"]
    # The best windows score two to three times the medians. On one axis they would press the medians,
    # which are the point of the chart, into a strip, so they wait in the legend. The axis stretches to
    # hold them once they are switched on. (They had a panel of their own until 2026-12-26, which stood
    # empty whenever they were switched off.)
    fig = go.Figure()
    fig.add_hline(y=1.0, line=dict(color=theme.INK, width=1.0, dash="dash"),
                  annotation_text="SPY = 1.0", annotation_position="bottom right")
    # The legend's order is set apart from the drawing order, in which the medians come last, on top.
    rank = {**{k: 1 + i for i, k in enumerate(KIND_TEXTURE)}, "90th percentile": 11, "10th percentile": 12,
            "Best window": 13, "Worst window": 14, "curve": 20}
    xs = np.linspace(scores["floor"].min(), scores["floor"].max(), 200)
    strike = "Strike %{x:.3f}×"

    def curve(name, fit, colour, dash, on):
        fig.add_trace(go.Scatter(
            x=xs, y=np.asarray(fit.predict(xs), dtype=float), mode="lines", name=name,
            legendgroup=name, visible=True if on else "legendonly",
            line=dict(color=colour, width=2.6, dash=dash), legendrank=rank["curve"],
            hovertemplate=f"{name}<br>{strike}<br>fitted %{{y:.3f}}<extra></extra>"))

    for name, spec in (layers or {}).items():
        curve(name, spec["fit"], spec["colour"], spec.get("dash", "solid"), name in active)
        if spec.get("knots") is not None and len(spec["knots"]):
            # Segments parted by gaps, in the fit's legend group, so that they hide with the fit.
            lo, hi = by.quantile(.1).min(), by.quantile(.9).max()
            fig.add_trace(go.Scatter(
                x=[v for k in spec["knots"] for v in (float(k), float(k), None)],
                y=[v for _ in spec["knots"] for v in (lo, hi, None)], mode="lines",
                name=f"{name}, knots", legendgroup=name, showlegend=False,
                visible=True if name in active else "legendonly",
                line=dict(color=spec["colour"], width=1.0, dash="dot"),
                hovertemplate="knot at %{x:.3f}<extra></extra>"))
    for kind, fit in (kind_fits or {}).items():
        curve(f"Fit to {kind} windows", fit, KIND_COLOUR[kind], "dash", False)

    # The spread over all windows. Each end of the range also says when it happened.
    def level(name, y, width, thick, custom=None, more=""):
        fig.add_trace(go.Scatter(
            x=list(y.index), y=y.to_numpy(), mode="markers", name=name, customdata=custom,
            marker=dict(symbol="line-ew", size=width, color=theme.INK, line=dict(color=theme.INK, width=thick)),
            legendrank=rank[name], visible=True if name in STRIKE_OPEN else "legendonly",
            hovertemplate=f"{name}<br>{strike}<br>score %{{y:.2f}}{more}<extra></extra>"))

    for name, pick in (("Best window", "idxmax"), ("Worst window", "idxmin")):
        row = scores.loc[getattr(by, pick)()].set_index("floor")
        level(name, row["score"], 30, 2.6, row[["start", "kind"]].to_numpy(),
              "<br>started %{customdata[0]} (%{customdata[1]})")
    for name, q in (("90th percentile", .9), ("10th percentile", .1)):
        level(name, by.quantile(q), 16, 1.8)

    for kind, texture in KIND_TEXTURE.items():
        part = scores if kind == "all" else scores[scores["kind"] == kind]
        med = part.groupby("floor")["score"].median()
        name = f"Median, {kind} windows ({part['window'].nunique()})"
        fig.add_trace(go.Scatter(
            x=med.index, y=med.to_numpy(), mode="markers", name=name,
            meta=dict(texture=texture) if texture in ("dots", "hatch") else None,
            legendrank=rank[kind], visible=True if kind in STRIKE_OPEN else "legendonly",
            marker=dict(symbol="circle" if texture is None else "circle-open", size=12 if texture is None else 11,
                        color=theme.INK, line=dict(color=theme.INK, width=1.0 if texture is None else 2.0)),
            hovertemplate=f"{name}<br>{strike}<br>median %{{y:.3f}}<extra></extra>"))

    _set_title(fig, title, f"{subtitle} Medians: filled = all windows, ring = drawdown, dotted = mixed, "
                           "hatched = calm. Short lines = 90th and 10th percentiles over all windows. "
                           "Mixed windows and the best and worst window can be added from the legend. "
                           f"IN-SAMPLE. {MARK_CAVEAT}.")
    fig.update_layout(height=900, hovermode="closest")
    fig.update_xaxes(title_text="Strike as a Multiple of the SPY Price")
    fig.update_yaxes(title_text="Score (SPY = 1)")
    apply_bottom_legend(fig, gap=0.12, margin_b=190)
    return _inline_theme(fig)


# ============================================================================
# LEVELS (2026-12-26, user). A table of numbers across strategies or strikes, drawn as circles in
# stacked panels, one panel per measure. It answers "which is higher, and is it above SPY" at a glance,
# which a table does not. Same look as Appendix D's opening comparison.
# ============================================================================
SPY_DASHES = ("dash", "dot", "dashdot")


def fig_levels(names, panels, title, sub="", colours=None, faded=(), closed=(), lines=False, switch=None,
               axis_title=None, panel_px=225):
    """One stacked panel per measure, with ``names`` along the shared axis.

    ``panels`` is a list of dicts: ``title``, ``axis``, ``tick`` (a Plotly tick format), ``down`` to draw
    the axis downwards so that higher is better, ``bar`` for bars, ``px`` for a height of its own,
    ``right`` to title a second axis on the right, and ``series``. Each series has:

    - ``name`` and ``group``: its legend entry and the heading it stands under. The same pair in two
      panels is one switch. A series without a group is not listed.
    - ``values``: one number per name, None for a gap, or a list of (value, words) pairs where a name
      has several points, such as the sales of one hedge. ``text``: the hover's wording of each value.
    - ``symbol``: ``square`` for a total beside its parts. ``hatch``: a hatched circle, for a reading
      that a ring and a filled circle share. ``bar``: bars for this series alone. ``right``: read on
      the second axis. ``off``: waits in the legend when the chart opens.
    - ``hollow``: a ring, to tell two readings of the same strategy apart. ``colour`` overrides the
      colour of the name, for charts in which the series are the strategies or strikes.
    - ``spy``: what SPY did, as one number (a dashed line across the panel) or one per name (a short
      line at each). ``spy_name`` replaces the word SPY on it. It follows the series' own switch.

    ``colours`` maps a name to its colour. ``switch`` heads a legend section in which each name can be
    switched off, and ``closed`` names start that way. ``faded`` names are drawn like the blind roll.
    """
    colours, spots = colours or {}, list(range(len(names)))
    sizes = [p.get("px", panel_px) for p in panels]
    fig = make_subplots(rows=len(panels), cols=1, shared_xaxes=True, vertical_spacing=34 / sum(sizes),
                        row_heights=sizes, specs=[[{"secondary_y": bool(p.get("right"))}] for p in panels],
                        subplot_titles=[p["title"] for p in panels])
    listed, off = set(), {f"{s.get('group')}|{s['name']}" for p in panels for s in p["series"] if s.get("off")}

    def look(trace, hatch):
        # The page script fills these markers with hatching. Without it they stay rings.
        if hatch:
            trace.meta = {**trace.meta, "texture": "hatch"}
        return trace

    def entry(name, key, group, hatch=False, **marker):
        if key in listed:
            return
        listed.add(key)
        fig.add_trace(look(tag(go.Scatter(
            x=[None], y=[None], mode="markers", name=name, hoverinfo="skip", legendgroup=group,
            legendgrouptitle_text=group, visible="legendonly" if name in closed or key in off else True,
            opacity=BLIND_OPACITY if name in faded else 1.0, marker=marker), key=key), hatch), row=1, col=1)

    def circle(colour, hollow, size=11, symbol="circle"):
        # Size carries no meaning here, so a ring is drawn a little larger than a filled circle. Where
        # the two readings are equal it then shows around the circle and is not hidden beneath it.
        return dict(size=size + (3 if hollow else 0), color=colour, symbol=f"{symbol}-open" if hollow else symbol,
                    line=dict(width=2.0 if hollow else 0.8, color=colour if hollow else theme.GRID))

    if switch:
        for name in names:
            entry(name, name, switch, **circle(colours[name], False))
    for row, panel in enumerate(panels, start=1):
        at, many = dict(row=row, col=1), panel["series"]
        labelled, dodge = set(), panel.get("dodge", 0)
        for i, s in enumerate(many):
            group, hollow, own = s.get("group"), s.get("hollow", False), s.get("colour")
            key = f"{group}|{s['name']}" if group else None
            keys = [key] if key else []
            hatch, bar, shape = s.get("hatch", False), panel.get("bar") or s.get("bar"), s.get("symbol", "circle")
            hollow = hollow or hatch
            shown = "legendonly" if key in off else True
            if panel.get("right"):
                at["secondary_y"] = bool(s.get("right"))
            if key:
                entry(s["name"], key, group, hatch, **circle(own or theme.INK, hollow, symbol="square" if bar else shape))
            shift = (i - (len(many) - 1) / 2) * dodge
            spy = s.get("spy")
            if spy is not None and not np.iterable(spy) and round(spy, 6) not in labelled:
                # Points along the line, so that any part of it answers to the pointer.
                span, word = np.linspace(-0.5, len(names) - 0.5 + 0.09 * len(names), 40), s.get("spy_name", "SPY")
                labelled.add(round(spy, 6))
                fig.add_trace(tag(go.Scatter(
                    x=span, y=np.full(len(span), spy), mode="lines+text", showlegend=False, name=word,
                    text=[""] * (len(span) - 1) + [word], textposition="top left",
                    textfont=dict(size=10, color=theme.INK),
                    line=dict(color=s.get("spy_colour", theme.INK), width=1.0, dash=SPY_DASHES[i % len(SPY_DASHES)]),
                    hovertemplate=f"<b>{word}</b>{'<br>' + s['name'] if s['name'] and not own else ''}"
                                  f"<br>{panel['title']}: {s.get('spy_text', '%{y}')}<extra></extra>"), *keys), **at)
            elif np.iterable(spy) and "SPY" not in labelled:
                labelled.add("SPY")
                entry("SPY", "Reference|SPY", "Reference", size=12, color=theme.CATEGORICAL[0], symbol="line-ew",
                      line=dict(color=theme.CATEGORICAL[0], width=2.4))
                fig.add_trace(tag(go.Scatter(
                    x=spots, y=list(spy), mode="markers", showlegend=False, name="SPY",
                    marker=dict(symbol="line-ew", size=44, line=dict(color=theme.CATEGORICAL[0], width=2.0)),
                    text=[f"<b>{n}</b><br>SPY {t}" for n, t in zip(names, s["spy_text"])],
                    hovertemplate="%{text}<extra></extra>"), "Reference|SPY"), **at)
            words = s.get("text") or [None] * len(names)
            label = f"<br>{s['name']}" if s["name"] else ""
            if lines or bar:
                y = [np.nan if v is None else v for v in s["values"]]
                common = dict(x=[x + shift for x in spots], y=y, showlegend=False, name=s["name"], visible=shown,
                              text=[f"<b>{n}</b>{label}<br>{panel['title']}: {w}" for n, w in zip(names, words)],
                              hovertemplate="%{text}<extra></extra>")
                colour = own or theme.INK
                mark = go.Bar(**common, textposition="none", width=0.55, marker=dict(
                    color=[colours.get(n, colour) for n in names])) if bar else go.Scatter(
                    **common, mode="lines+markers", line=dict(color=colour, width=1.6, dash=s.get("dash", "solid")),
                    marker=circle(colour, hollow, 9, shape))
                fig.add_trace(look(tag(mark, *keys), hatch), **at)
                continue
            # One trace per name, so that a name can be switched off in every panel at once.
            for x, name, value, word in zip(spots, names, s["values"], words):
                points = value if isinstance(value, list) else [] if value is None else [(value, word)]
                if not points:
                    continue
                fig.add_trace(tag(go.Scatter(
                    x=[x + shift] * len(points), y=[p[0] for p in points], mode="markers", showlegend=False,
                    name=name, opacity=BLIND_OPACITY if name in faded else 1.0,
                    visible="legendonly" if name in closed else shown,
                    marker=circle(own or colours.get(name, theme.INK), hollow, symbol=shape),
                    text=[f"<b>{name}</b>{label}<br>{panel['title']}: {p[1]}" for p in points],
                    hovertemplate="%{text}<extra></extra>"), *([name] if switch else []), *keys), **at)
        fig.update_yaxes(title_text=panel.get("axis", panel["title"]), tickformat=panel.get("tick"),
                         zeroline=False, autorange="reversed" if panel.get("down") else None,
                         **{**at, **({"secondary_y": False} if panel.get("right") else {})})
        if panel.get("right"):
            # Its own gridlines would cross the first axis's, so it has none.
            fig.update_yaxes(title_text=panel["right"], showgrid=False, zeroline=False, rangemode="tozero",
                             # Whole numbers of its own, not values lined up with the first axis's grid.
                             tickmode="auto", nticks=4, tickformat=panel.get("tick"),
                             **{**at, "secondary_y": True})
    room = 0.09 * len(names) if any(np.isscalar(s.get("spy")) for p in panels for s in p["series"]) else 0
    width = 11 if len(names) > 5 else 18
    fig.update_xaxes(type="linear", range=[-0.5, len(names) - 0.5 + room], tickvals=spots, tickangle=0, zeroline=False,
                     ticktext=["<br>".join(textwrap.wrap(n, width, break_long_words=False)) for n in names])
    if axis_title:
        fig.update_xaxes(title_text=axis_title, row=len(panels), col=1)
    _set_title(fig, title, sub, sub_width=105)
    fig.update_layout(height=sum(sizes) + 230, hovermode="closest", margin_b=110,
                      # The names are in the legend, so a phone can leave them off the axis.
                      meta=dict(pointComparison=True, dropNames=bool(switch), names=len(names)))
    theme.apply_side_legend(fig)
    fig.update_layout(legend=dict(groupclick="toggleitem", itemdoubleclick=False, tracegroupgap=14))
    if not listed:
        fig.update_layout(showlegend=False, margin_r=40)
    for ann in fig.layout.annotations:
        ann.font.size, ann.font.color = 12, theme.INK
    return _inline_theme(fig)


def fig_snap_slice(fit, opt, snap, bounds, title="", trial_count=None, window_half=0.03,
                   n_mesh=400, what="the window-demeaned pooled fit",
                   axis="Fitted (deviation from window mean)"):
    """The pooled fit SLICED at the optimum's trigger depth, with the continuous optimum and the
    nearest listed strike marked — the 2-D replacement for the 3-D figure at this heading.

    Two panels: the whole moneyness axis, then a zoom of ``window_half`` either side of the
    optimum. The zoom is the argument: if the two markers sit at visibly different heights there,
    the surface is too sharp for its optimum to be deployable; if they coincide, rounding to a
    real strike costs nothing. It needs no WebGL, so it renders in every browser (decision D4).
    """
    (lox, hix), _ = bounds
    dd = float(opt.point[1])
    fig = make_subplots(rows=1, cols=2, column_widths=[0.6, 0.4], horizontal_spacing=0.08,
                        subplot_titles=(f"Whole axis, at a {dd:.1%} trigger",
                                        f"Zoom: ±{window_half:.2f} around the optimum"))
    snapped_value = opt.value - (snap.cost if np.isfinite(snap.cost) else 0.0)
    for col, (a, b) in enumerate([(lox, hix),
                                  (max(lox, opt.point[0] - window_half),
                                   min(hix, opt.point[0] + window_half))], start=1):
        xs = np.linspace(a, b, n_mesh)
        zs = np.asarray(fit.predict(xs, np.full_like(xs, dd)), dtype=float)
        fig.add_trace(go.Scatter(
            x=xs, y=zs, mode="lines", name="Fitted slice", legendgroup="slice",
            showlegend=(col == 1), line=dict(color=theme.CATEGORICAL[1], width=2.4),
            hovertemplate=f"{X_LABEL} %{{x:.4f}}<br>fitted %{{y:.4f}}<extra></extra>"),
            row=1, col=col)
        fig.add_trace(go.Scatter(
            x=[opt.point[0]], y=[opt.value], mode="markers", name="Continuous optimum",
            legendgroup="opt", showlegend=(col == 1),
            marker=dict(color=theme.INK, symbol="x", size=13, line=dict(width=1)),
            hovertemplate=f"continuous optimum {opt.point[0]:.4f}<br>fitted %{{y:.4f}}"
                          "<extra></extra>"), row=1, col=col)
        fig.add_trace(go.Scatter(
            x=[snap.moneyness], y=[snapped_value], mode="markers",
            name=f"Nearest listed strike {snap.strike:.0f}", legendgroup="snap",
            showlegend=(col == 1),
            marker=dict(color=theme.CATEGORICAL[3], symbol="diamond-open", size=14,
                        line=dict(width=2)),
            hovertemplate=(f"strike {snap.strike:.0f} = {snap.moneyness:.4f} of spot"
                           f"<br>fitted %{{y:.4f}}<extra></extra>")), row=1, col=col)

    trials = f" — {trial_count} trials" if trial_count is not None else ""
    cost = f"{snap.cost:.5f}" if np.isfinite(snap.cost) else "n/a"
    _set_title(fig, title or "Snapping the pooled optimum to a tradeable strike",
               f"IN-SAMPLE{trials}. Slice through {what} at the "
               f"optimum's trigger depth. Snapping cost {cost} in score units. {MARK_CAVEAT}.")
    fig.update_layout(height=560, hovermode="closest")
    fig.update_xaxes(title_text=X_LABEL)
    fig.update_yaxes(title_text=axis, row=1, col=1)
    apply_bottom_legend(fig, gap=0.2, margin_b=150)
    for ann in fig.layout.annotations:
        ann.font.size = 11
        ann.font.color = theme.INK
    return _inline_theme(fig)
