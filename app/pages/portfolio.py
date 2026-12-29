"""The console page (path "/"): sleeve chart top left, orders panel under it, watch list right.

============================================================================
LAYOUT AND STATE — plan 10-02, drawn from the user's sketch of 2026-12-06
============================================================================
Three panels, two independent periods:

  chart-range  set by the chart's date picker / range buttons. Drives the chart ONLY.
  list-range   set by the watch list's own period buttons (3M default). Drives the watch list
               ONLY — unless "match chart period" is ticked, in which case it copies
               chart-range for as long as the tick stays on.

Keeping them as two Stores, with exactly one callback allowed to copy one into the other, is
what makes "changing the chart does not change the list" a property of the wiring rather than
something each callback has to remember.

Theme edits (click the theme cell, or drag a row onto another group) both end in the same
server callback, which writes config/theme_overrides.yaml and bumps `theme-version`; the chart
and the list both listen to that, so a moved ticker re-colours and re-groups everywhere at once.

Data comes from app/console_data.py and nowhere else — see that module for why.
============================================================================
"""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

import dash
import numpy as np
import pandas as pd
from dash import ALL, ClientsideFunction, Input, Output, State, ctx, dash_table, dcc, html, no_update

# The app directory on the path, so `components` and `console_data` import the same way whether
# the app is started as `python app/main.py` or imported by a test.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import console_data as data  # noqa: E402
from components.orders_panel import orders_panel  # noqa: E402
from components.watchlist import (COLUMNS, COLUMN_KEYS, LABELS, PCT_COLUMNS,  # noqa: E402
                                  TEXT_COLUMNS, UNIT_CHOICES, build_watchlist)
from portutils.console import metrics as M  # noqa: E402
from portutils.console import themes as T  # noqa: E402
from portutils.console.chart import (CASH_MOVES, HOVER_DATE, compare_figure, focus_figure,  # noqa: E402
                                     holdings_value_figure, invested_cash_figure, leg_shades, series_names,
                                     sleeve_figure)
from portutils.console import hedge as H  # noqa: E402
from portutils.console import portfolios as PF  # noqa: E402
from portutils.console.pnl_split import realised_unrealised, trade_day_mask  # noqa: E402
from portutils.console import views as V  # noqa: E402
from portutils.analysis.performance import ReturnAttribution  # noqa: E402
from portutils.utils import config  # noqa: E402

dash.register_page(__name__, path="/", name="Console", title="Portfolio console")

# ---- Server-side cache --------------------------------------------------------------------
# One local user, so a module-level dict is enough: loaded once at import, replaced on Refresh.
# A multi-user deployment would need per-session state; this console is bound to 127.0.0.1.
_STATE: dict = {}


def _load():
    prices, end, label = data.load_prices()
    _STATE.update(prices=prices, data_end=end, label=label)


_load()

PRESETS = ["1M", "3M", "4M", "6M", "YTD", "1Y", "All"]
LIST_PRESETS = ["1M", "3M", "4M", "6M", "YTD", "1Y"]


def preset_range(preset: str, end: pd.Timestamp, first: pd.Timestamp):
    """(start, end) for a range button, counted back from the data's last bar, not today:
    the cached prices end 2026-07-24, and a window ending on a day with no data is empty."""
    if preset == "YTD":
        start = pd.Timestamp(year=end.year, month=1, day=1)
    elif preset == "All":
        start = first
    elif preset == "1Y":
        start = end - pd.DateOffset(years=1)
    else:
        start = end - pd.DateOffset(months=int(preset[:-1]))
    return max(start, first), end


_THEME_CACHE: dict = {}


def _theme_state():
    # Cached on the config files' modification times (data.config_stamp): about 45 ms to rebuild,
    # called by most callbacks of every click. A theme edit rewrites theme_overrides.yaml, which
    # changes the stamp, so an edit is seen at once. Callers get a copy of the map.
    key = data.config_stamp()
    if key not in _THEME_CACHE:
        _THEME_CACHE.clear()
        _THEME_CACHE[key] = _theme_state_uncached()
    cfg, tm = _THEME_CACHE[key]
    return cfg, tm.copy()


def _theme_state_uncached():
    cfg = config.THEMES
    tm = T.effective_theme_map(cfg, data.load_theme_overrides(),
                               extra_tickers=list(data.demo_weights()) + data.portfolio_tickers(),
                               colour_overrides=data.load_colour_overrides())
    return cfg, tm


def _colours(cfg):
    """Theme colours with the 🎨 menu's edits applied — the one place both are combined."""
    return T.theme_colours(cfg, data.load_colour_overrides())


# ---- Layout -------------------------------------------------------------------------------

def _column_popover():
    """The per-column ⋮ menu: ONE popover, re-pointed at whichever column's ⋮ was clicked.

    It sits outside #watchlist on purpose: the list re-renders on every change, and a menu inside
    it would be torn down (and lose what was typed) each time a filter applied.
    """
    return html.Div([
        html.Div(id="colpop-title", className="card-title"),
        html.Div([
            html.Button("Sort ↑", id="colpop-asc", className="btn"),
            html.Button("Sort ↓", id="colpop-desc", className="btn"),
            html.Button("No sort", id="colpop-nosort", className="btn"),
        ], className="row left"),
        html.Div("Filter", className="pop-label"),
        # Numeric columns: Excel-style bounds, typed in the unit the column currently shows.
        html.Div([
            dcc.Input(id="colpop-min", type="number", placeholder="min", className="filter num-in"),
            dcc.Input(id="colpop-max", type="number", placeholder="max", className="filter num-in"),
            html.Span(id="colpop-hint", className="muted"),
        ], id="colpop-numeric", className="row left"),
        # Text columns (symbol, theme, sub-theme): "contains".
        html.Div(dcc.Input(id="colpop-text", type="text", placeholder="contains…",
                           className="filter"), id="colpop-textwrap", className="row left"),
        html.Div([
            html.Div("Units", className="pop-label"),
            dcc.RadioItems([], id="colpop-units", className="seg"),
        ], id="colpop-unitswrap"),
        html.Div([
            html.Div("Instrument label", className="pop-label"),
            dcc.RadioItems([{"label": " Symbol", "value": "symbol"},
                            {"label": " Symbol — full name", "value": "both"},
                            {"label": " Full name", "value": "name"}], "both",
                           id="symbol-label-mode", persistence=True, persistence_type="local"),
        ], id="symbol-label-settings", style={"display": "none"}),
        html.Div([
            html.Button("Apply filter", id="colpop-apply", className="btn primary"),
            html.Button("Clear filter", id="colpop-clear", className="btn"),
            html.Button("Hide column", id="colpop-hide", className="btn"),
            html.Button("✕", id="colpop-close", className="btn"),
        ], className="row"),
    ], id="col-pop", className="popover colpop")


def _all_tickers():
    """Every instrument the console knows: the theme map plus every priced column."""
    _, tm = _theme_state()
    return sorted(set(tm["ticker"]) | set(_STATE["prices"].columns))


def _add_cmp_popover():
    return html.Div([
        html.Div("Compare or add symbol", className="card-title"),
        dcc.Dropdown(id="add-cmp-dd", multi=True, placeholder="search symbols…", className="dd"),
        html.Div([html.Button("Add", id="add-cmp-go", className="btn primary"),
                  html.Button("✕", id="add-cmp-close", className="btn")], className="row"),
    ], id="add-cmp-pop", className="popover chart-pop left", style={"display": "none"})


def _view_menu():
    """The view ▾ menu: save / save as / rename / delete, new view, open view."""
    return html.Div([
        html.Button("Save view", id="view-save", className="menu-item"),
        html.Div([dcc.Input(id="view-saveas-name", placeholder="new view name", className="filter"),
                  html.Button("Save as", id="view-saveas", className="btn")], className="row left"),
        html.Div([dcc.Input(id="view-rename-name", placeholder="rename to", className="filter"),
                  html.Button("Rename", id="view-rename", className="btn")], className="row left"),
        html.Button("Delete view", id="view-delete", className="menu-item"),
        html.Hr(),
        html.Div("New view", className="pop-label"),
        html.Button("From scratch (comparison only)", id="view-new-scratch", className="menu-item"),
        html.Div([dcc.Dropdown(id="view-new-pf", placeholder="from portfolio…", className="dd"),
                  html.Button("Open", id="view-new-frompf", className="btn")], className="row left"),
        html.Div("New equal-weight portfolio", className="pop-label"),
        dcc.Dropdown(id="view-new-eq-tickers", multi=True, placeholder="instruments…",
                     className="dd"),
        html.Div([dcc.Input(id="view-new-eq-name", placeholder="portfolio name", className="filter"),
                  html.Button("Create", id="view-new-eq", className="btn primary")],
                 className="row left"),
        html.Hr(),
        html.Div("Open view", className="pop-label"),
        html.Div(id="view-open-list"),
        html.Div(id="view-msg", className="muted"),
    ], id="view-pop", className="popover chart-pop right view-pop", style={"display": "none"})


def _hedge_controls(v0=None):
    """Put hedge (10-05): a rolling put programme's own contribution, added to the stack as a gold
    band. Off by default. Lives in the ⚙ strategy panel (user, 2026-12-07): it is a choice about
    the strategy, not a chart display setting. It applies at once, like the chart controls."""
    return html.Div([
        html.Div("Put hedge", className="pop-label"),
        dcc.RadioItems([{"label": "Off", "value": "off"}]
                       + [{"label": f"{u} puts", "value": u} for u in H.HEDGE_UNDERLYINGS],
                       # No persistence: the hedge belongs to the VIEW (saved with it and
                       # restored on opening it), and browser memory would fight that.
                       (v0.hedge if v0 and v0.hedge else "off"), id="hedge-under", inline=True,
                       className="seg"),
        html.Div([html.Span("budget / yr ", className="muted"),
                  dcc.RadioItems([{"label": f"{b:.0%}", "value": b} for b in H.HEDGE_BUDGETS],
                                 (v0.hedge_budget if v0 else 0.05), id="hedge-budget",
                                 inline=True, className="seg")],
                 className="row left"),
        html.Div(id="hedge-note", className="muted hedge-note"),
    ], id="hedge-tools", className="hedge-tools")


def _strategy_popover(v0=None):
    """⚙ Strategy settings: which portfolio, what rule, and (for a simple one) its weights."""
    return html.Div([
        html.Div("Strategy settings", className="card-title"),
        dcc.Dropdown(id="pf-select", clearable=False, className="dd"),
        _hedge_controls(v0),
        # Trade markers, also here (user, 2026-12-07): the same store as the chart's button.
        html.Div([html.Div("Trade markers", className="pop-label"),
                  html.Button("Trades: all", id="trades-all-strat", className="btn small",
                              title="Mark every trade of the tickers on the chart")],
                 className="row left"),
        html.Div(id="strat-body"),
        html.Div([dcc.Input(id="strat-saveas-name", placeholder="save as portfolio…",
                            className="filter"),
                  html.Button("Save as portfolio", id="strat-saveas", className="btn")],
                 id="strat-save-row", className="row left"),
        html.Div([html.Button("Run", id="strat-run", className="btn primary"),
                  html.Button("Reset", id="strat-reset", className="btn"),
                  html.Button("✕", id="strat-close", className="btn")], className="row"),
        html.Div("Costs, slippage and financing are not modelled.", className="muted"),
    ], id="strat-pop", className="popover chart-pop right strat-pop", style={"display": "none"})


def _more_popover(v0=None):
    # ============================================================================
    # "MORE ▾" PLOT SETTINGS (user, 2026-12-07). Holds what used to crowd the chart's control
    # row: By theme / By ticker, the "Trades: all" switch, and the new hover choice.
    # The components keep their old ids (chart-group, trades-all-btn), so the chart, the views
    # and the ⚙ panel's own "Trades: all" button read and write them exactly as before; only
    # their place on the page changed. Opened and closed by _toggle_more.
    # ============================================================================
    return html.Div([
        html.Div("More plot settings", className="card-title"),
        html.Div("Group", className="pop-label"),
        dcc.RadioItems([{"label": "By theme", "value": "theme"},
                        {"label": "By ticker", "value": "ticker"}],
                       (v0.group if v0 else "theme"), id="chart-group", inline=True,
                       className="seg"),
        html.Div("Trade markers", className="pop-label"),
        # Every fill of every ticker drawn, in one click (the ⋮ menus pick them one by one).
        html.Button("Trades: all", id="trades-all-btn", className="btn small",
                    title="Mark every trade of the tickers on the chart; click again to clear"),
        html.Button("Cash movements", id="cash-moves-btn", className="btn small",
                    title="Mark deposits and withdrawals. Total purchases and sales are in the legend"),
        html.Div("Hover", className="pop-label"),
        # Per series: one label for the band, line or trade under the cursor ("closest").
        # All series: one box listing every series at that date ("x unified"), so a band's value
        # can be read anywhere along it, not only at its edge; the default since 2026-12-29 (user).
        # persistence: the choice is a reading preference, kept in the browser across reloads
        # (and shared with the pop-out window, which reads the same storage).
        dcc.RadioItems([{"label": "Per series", "value": "closest"},
                        {"label": "All series", "value": "x unified"}], "x unified",
                       id="chart-hover", inline=True, className="seg", persistence=True,
                       persistence_type="local"),
        html.Div(html.Button("✕", id="chart-more-close", className="btn"), className="row"),
    ], id="chart-more-pop", className="popover chart-pop right more-pop",
        style={"display": "none"})


def _colour_popover(cfg):
    """🎨 menu: one native colour picker per theme. Applied on "Apply", saved to
    theme_overrides.yaml, and picked up by the chart and the list alike."""
    colours = _colours(cfg)
    rows = [html.Div([
        # type="color" is outside dcc.Input's declared type list, but React renders it as the
        # browser's own picker and the value flows back like any text input. Prop validation
        # only runs in debug mode, which this console never uses (see main.py).
        dcc.Input(id={"type": "theme-colour", "theme": t}, type="color", value=colours[t],
                  className="colour-in"),
        html.Span(t),
    ], className="colour-row") for t in T.theme_order(cfg)]
    return html.Div([
        html.Div("Theme colours", className="card-title"),
        html.Div(rows),
        html.Div([
            html.Button("Apply", id="colour-apply", className="btn primary"),
            html.Button("Reset to file", id="colour-reset", className="btn"),
            html.Button("✕", id="colour-close", className="btn"),
        ], className="row"),
    ], id="colour-pop", className="popover colourpop", style={"display": "none"})



def _view_from_state(state):
    """The View a pop-out window was opened with: base64 JSON in its ?state= query, written by
    console_chart_layout.js from the main page's live snapshot. Anything unreadable opens the
    default view rather than an error page."""
    if not state:
        return V.DEFAULT_VIEW
    try:
        return V.from_dict(json.loads(base64.b64decode(state).decode("utf-8")))
    except (ValueError, TypeError):
        return V.DEFAULT_VIEW


# The view the console opens on (user, 2026-12-07): the personal book by theme, not the
# hedge_sleeves template.
START_VIEW_NAME = "Personal portfolio by theme"
START_PORTFOLIO = "Personal portfolio"


def _start_view():
    # ============================================================================
    # WHICH VIEW THE CONSOLE OPENS ON. In order:
    #   1. the saved view "Personal portfolio by theme", as the user last saved it;
    #   2. failing that, the same view built here (the personal book, stacked, by theme),
    #      when the library has a "Personal portfolio";
    #   3. failing that, the built-in default (the hedge_sleeves template), so a fresh
    #      checkout without a personal book still opens on something drawable.
    # Steps 1 and 2 need the book's files ON DISK, not just its library entry
    # (user, 2026-12-13): the entry lives in config and is committed, the files are gitignored,
    # so a checkout without them used to open on an empty, erroring personal chart.
    # ============================================================================
    lib = _library()
    for v in data.load_views():
        if v.name == START_VIEW_NAME and data.portfolio_available(lib.get(v.portfolio)):
            return v
    if data.portfolio_available(lib.get(START_PORTFOLIO)):
        return V.View(START_VIEW_NAME, portfolio=START_PORTFOLIO, mode="stack", group="theme")
    return V.DEFAULT_VIEW


def popout_layout(state=None, **_query):
    # The separate chart window (path /chart): the SAME page layout, opened on the main page's
    # live chart state, with every panel but the chart hidden by CSS (.console.popout). Keeping
    # the whole layout means every callback the chart's controls drive works unchanged.
    return layout(popout=True, state=state)


def layout(popout: bool = False, state=None, **_query):
    prices, end = _STATE["prices"], _STATE["data_end"]
    first = prices.index.min()
    # The view the page opens on: the start view for the console, the live state for a pop-out.
    v0 = _view_from_state(state) if popout else _start_view()
    if isinstance(v0.range, dict):
        preset0 = None
        s3 = max(pd.Timestamp(v0.range.get("start") or first), first)
        e3 = min(pd.Timestamp(v0.range.get("end") or end), end)
    else:
        preset0 = v0.range if v0.range in PRESETS else "3M"
        # "All" opens from the view's book's first priceable day, as the button does.
        book_first = _book_first_day(_active_portfolio(v0.portfolio, None)) if preset0 == "All" else None
        s3, e3 = preset_range(preset0, end, book_first or first)
    days = _trading_days()
    cfg = config.THEMES
    order = T.theme_order(cfg)

    chart_panel = html.Div([
        html.Div([
            # ⊕ Compare or add symbol — top left, as in TradingView / TWS advanced charts.
            # Drawn by CSS (an SVG plus inside a circle), not the ⊕ glyph: font glyphs sit off-centre.
            html.Button("", id="add-cmp-btn", className="btn add-cmp-icon", title="Compare or add symbol",
                        **{"aria-label": "Compare or add symbol"}),
            html.Span(id="chart-title", className="panel-title"),
            html.Button("← back", id="focus-back", className="btn", style={"display": "none"}),
            # The view menu and settings — top right, like a layout name with its ▾ menu.
            html.Button(id="view-btn", className="btn view-btn", title="Manage views"),
            html.Button("⚙", id="settings-btn", className="btn icon", title="Strategy settings"),
            # Shows / hides every control row under this head (range, dates, mode, units, hedge),
            # so the plot can have the panel's full height. console_chart_layout.js does the
            # toggling and remembers the choice in localStorage; no server round trip.
            html.Button("Controls ▴", id="chart-controls-toggle", className="btn small",
                        title="Show or hide the chart controls",
                        **{"aria-expanded": "true", "aria-controls": "chart-controls"}),
            # Shows / hides the plot's legend, which can take a third of the panel. Series are
            # chosen from the watch list either way, so the legend is optional.
            html.Button("Legend ▴", id="chart-legend-toggle", className="btn small",
                        title="Show or hide the chart legend"),
            html.Button("Expand", id="chart-expand", className="btn",
                        title="Open this chart in a separate window",
                        **{"aria-haspopup": "true"}),
        ], className="panel-head chart-head"),
        # Every control row lives in this one container: it wraps the rows side by side when the
        # panel is wide (compact), and collapses as a whole from the head row's "Controls" button.
        html.Div([
        html.Div([
            dcc.RadioItems(PRESETS, preset0, id="chart-preset", inline=True, className="seg"),
            # TWO single pickers, not a DatePickerRange: the range picker opens BOTH calendars
            # on the start month, so changing the end date meant paging forward from the start
            # every time. Each single picker opens on its own date's month.
            dcc.DatePickerSingle(id="chart-start", date=s3.date(), initial_visible_month=s3.date(),
                                 min_date_allowed=first.date(), max_date_allowed=end.date(),
                                 display_format="DD MMM YY", className="dates"),
            html.Span("→", className="muted"),
            dcc.DatePickerSingle(id="chart-end", date=e3.date(), initial_visible_month=e3.date(),
                                 min_date_allowed=first.date(), max_date_allowed=end.date(),
                                 display_format="DD MMM YY", className="dates"),
        ], className="panel-head wrap"),
        html.Div([
            # Stacked is the default view: the hedge_sleeves.py return-attribution picture.
            dcc.RadioItems([{"label": "Stacked", "value": "stack"},
                            {"label": "Lines", "value": "lines"},
                            {"label": "Compare", "value": "compare"},
                            # Each leg split into banked (realised) and still-marked (unrealised).
                            {"label": "Realised / unrealised", "value": "pnl"}],
                           v0.mode, id="chart-mode",
                           inline=True, className="seg"),
            # "By theme / By ticker" moved into the "More ▾" menu (user, 2026-12-07): the row was
            # crowded. Its id is unchanged, so every callback that reads or sets it still works.
            dcc.RadioItems([{"label": "%", "value": "pct"}, {"label": "$", "value": "usd"},
                            {"label": "Index", "value": "index"}], v0.units, id="chart-units",
                           inline=True, className="seg"),
            # RETURN BASIS (plan 10-07, reworked 2026-12-07 at the user's request): how % and
            # Index are measured when money moves in and out. The DEFAULT is "Start value":
            # P&L over the window's starting value, with the money put in drawn as its own
            # band under the returns, so the stack explains the change in value (money in vs
            # returns) and splits the returns by theme. "Money-wtd" is the broker's rate of
            # return (Modified Dietz), "Time-wtd" ignores flows entirely. Shown for every book:
            # a model book has no flows, so its three answers coincide, which is worth seeing.
            # The tooltip sits on a wrapping Div: dcc.RadioItems takes no `title` (passing one
            # made the whole page fail to build). The Div is also what is shown or hidden.
            html.Div(dcc.RadioItems([{"label": "Start value", "value": "start"},
                                     {"label": "Money-wtd", "value": "mwrr"},
                                     {"label": "Time-wtd", "value": "twr"}], "start",
                                    id="chart-basis", inline=True, className="seg"),
                     id="chart-basis-wrap", style={"display": "none"},
                     # Tooltip carries the definitions, so the short labels stay readable.
                     title="Start value: P&L over the value at the window's start, with money "
                           "put in shown as its own band. Money-weighted: P&L over the money "
                           "invested, each amount weighted by how long it was in (Modified "
                           "Dietz). Time-weighted: the holdings' own performance; flows have "
                           "no effect."),
            # MORE PLOT SETTINGS (user, 2026-12-07): the grouping, the "Trades: all" switch and
            # the hover style live in one menu after the return basis, so the control row stays
            # one line. The menu itself is _more_popover, placed beside the other chart popovers.
            html.Button("More ▾", id="chart-more-btn", className="btn small",
                        title="More plot settings: grouping, trade markers, hover"),
            # The series picker is still the chart's series STATE: the watch list's ✓ / + markers
            # write it and the chart, list and view callbacks read it. Its chip box is hidden
            # (user, 2026-12-06): series are toggled from the watch list or the plot's legend.
            html.Div(dcc.Dropdown(id="chart-series", multi=True,
                                  placeholder="series to show (all)", className="series-dd"),
                     style={"display": "none"}),
        ], className="panel-head wrap chart-tools", id="chart-tools"),
        ], id="chart-controls", className="chart-controls"),
        html.Div(dcc.RadioItems([{"label": "Price return", "value": "return"},
                                 {"label": "Holdings value (GBP)", "value": "value"}],
                                "return", id="recorded-metric", inline=True, className="seg"),
                 id="recorded-controls", style={"display": "none"}),
        dcc.Graph(id="chart", config={"displaylogo": False}, responsive=True,
                  className="chart-graph"),
        _add_cmp_popover(),
        _view_menu(),
        _strategy_popover(v0),
        _more_popover(v0),
        # Date slider under the chart, one step per trading day, monthly labels. Kept in step
        # with the two date pickers and the range buttons by one callback (_sync_chart_dates).
        # Its SPAN (min..max) defaults to 2015 onwards, not the whole price store back to the
        # 1960s (user, 2026-12-19); the ☰ button beside it changes the span (_slider_span).
        html.Div(className="slider-row", children=[
            html.Button("", id="slider-span-btn", className="btn slider-span-btn",
                        title="Toggle slider date range"),
            html.Div(dcc.RangeSlider(id="chart-slider", min=_span_bounds(days, [_pos(days, s3), _pos(days, e3)])[0],
                                     max=_span_bounds(days, [_pos(days, s3), _pos(days, e3)])[1], step=1,
                                     value=[_pos(days, s3), _pos(days, e3)],
                                     marks=_slider_marks(days, *_span_bounds(days, [_pos(days, s3), _pos(days, e3)])),
                                     # allowCross (2026-12-19): with a short window the two handles
                                     # overlap and a grab lands on the END handle, which could not pass
                                     # the start one, so the slider would not move at all. Crossing is
                                     # harmless: _sync_chart_dates sorts the two positions.
                                     allowCross=True, updatemode="mouseup", className="chart-slider"),
                     className="slider-wrap"),
        ]),
        # The span menu: From / To years, Apply and Reset (back to 2015 onwards).
        html.Div(id="slider-span-pop", className="popover slider-span-pop", style={"display": "none"}, children=[
            html.Div("Slider date range", className="pop-title"),
            html.Div([html.Span("From", className="muted"),
                      dcc.Dropdown(id="slider-span-from", options=_year_options(days), value=_SPAN_DEFAULT_FROM,
                                   clearable=False, className="year-dd"),
                      html.Span("to", className="muted"),
                      dcc.Dropdown(id="slider-span-to", options=_year_options(days), value=int(days[-1].year),
                                   clearable=False, className="year-dd")], className="row left"),
            html.Div([html.Button("Apply", id="slider-span-apply", className="btn primary"),
                      html.Button("Reset", id="slider-span-reset", className="btn"),
                      html.Button("✕", id="slider-span-close", className="btn")], className="row"),
        ]),
        dcc.Store(id="slider-extent", storage_type="local", data={"from": _SPAN_DEFAULT_FROM, "to": None}),
    ], className="panel chart-panel")

    watch_panel = html.Div([
        html.Div([
            html.Span("Watchlist", className="panel-title"),
            dcc.RadioItems(LIST_PRESETS, "3M", id="list-preset", inline=True, className="seg"),
            dcc.Checklist([{"label": " Match Chart Period", "value": "on"}], [], id="match",
                          className="match"),
        ], className="panel-head wrap"),
        html.Div([
            html.Span(id="list-period"),
            dcc.Input(id="wl-filter", type="text", placeholder="filter symbol / theme",
                      debounce=True, className="filter"),
            # Theme colours, edited in the app and saved to theme_overrides.yaml.
            html.Button("🎨", id="colour-btn", className="btn kebab", title="theme colours"),
            # The column chooser. Its checklist persists in the browser's local storage, so the
            # chosen columns survive a reload and a server restart. (Each column ALSO has its own
            # ⋮ menu in the header, for sort / filter / units / hide.)
            html.Button("☰", id="col-menu-btn", className="btn kebab", title="choose columns"),
            # Fold or unfold every theme group at once, to work with the theme rows alone.
            html.Button("Collapse all", id="wl-collapse-btn", className="btn small",
                        title="Fold or unfold every theme group"),
        ], className="sub-head"),
        html.Div([
            # Which rows the list shows (moved here from under the period, 2026-12-07, so they
            # no longer take a line of the panel). Kept in the browser like the columns.
            html.Div("Rows", className="pop-label"),
            dcc.Checklist([{"label": " Held only (weight > 0)", "value": "held"},
                           {"label": " Broker history only", "value": "imported"}], [],
                          id="wl-held", className="col-list", persistence=True,
                          persistence_type="local"),
            html.Div("Columns", className="pop-label"),
            dcc.Checklist(
                [{"label": " " + lbl, "value": k} for k, lbl in COLUMNS], COLUMN_KEYS,
                id="col-visible", persistence=True, persistence_type="local", className="col-list",
            ),
        ], id="col-menu", className="popover col-menu", style={"display": "none"}),
        html.Div(id="watchlist", className="watchlist"),
        # The ⋮ menu of whichever row was clicked: ONE popover, filled by _row_pop and placed
        # beside the clicked ⋮ by console_sync.js, so opening it never rebuilds the list.
        html.Div(id="row-pop", className="popover row-pop", style={"display": "none"}),
        _column_popover(),
        _colour_popover(cfg),
        # The re-theme menu: one shared popover, positioned in the panel, opened by any theme cell.
        html.Div([
            html.Div(id="retheme-title", className="card-title"),
            dcc.Dropdown(order, id="retheme-theme", clearable=False, className="dd"),
            dcc.Dropdown([], id="retheme-sub", placeholder="sub-theme (optional)", className="dd"),
            html.Div([html.Button("Apply", id="retheme-apply", className="btn primary"),
                      html.Button("Cancel", id="retheme-cancel", className="btn")], className="row"),
        ], id="retheme-pop", className="popover", style={"display": "none"}),
    ], className="panel watch-panel")

    # The daily target-book run's orders (plan 10-08), editable (10-09); the demo fixture
    # until the first run exists.
    orders = html.Div(orders_panel(*data.load_live_suggestions()), className="panel orders-panel")

    return html.Div([
        html.Div([
            html.Span(id="source-badge", className="badge", children=_badge_text()),
            html.Span("model books $1M notional · personal in GBP", className="badge demo",
                      title="model portfolios: $1,000,000 notional; personal portfolio: traded "
                            "holdings in GBP"),
            html.Button("Refresh data ▾", id="refresh", className="btn"),
            # The refresh menu: choose the window to pull, then pull. Default is the start of
            # LAST year to today, enough for a 1Y view and a YTD view of last year.
            html.Div([
                html.Div("Pull prices", className="card-title"),
                # SOURCES (user, 2026-12-19): both ticked by default. With both, IBKR is the
                # first choice and Yahoo only fills what IBKR lacks. The dot beside IBKR is the
                # TWS check, run each time the menu opens.
                html.Div([
                    dcc.Checklist(id="refresh-src", value=["ibkr", "yahoo"], className="refresh-src",
                                  # The TWS flag sits inside IBKR's own label, right next to it.
                                  options=[{"label": html.Span(["IBKR ", html.Span(id="refresh-tws",
                                                                               className="refresh-tws")]),
                                            "value": "ibkr"},
                                           {"label": "Yahoo (fallback if no IBKR data)", "value": "yahoo"}],
                                  labelStyle={"display": "block"}),
                ], className="refresh-src-wrap"),
                html.Div([
                    dcc.DatePickerSingle(id="refresh-start", date=_refresh_default()[0],
                                         initial_visible_month=_refresh_default()[0],
                                         display_format="DD MMM YY", className="dates"),
                    html.Span("→", className="muted"),
                    dcc.DatePickerSingle(id="refresh-end", date=_refresh_default()[1],
                                         initial_visible_month=_refresh_default()[1],
                                         display_format="DD MMM YY", className="dates"),
                ], className="row left"),
                html.Div([html.Button("Pull", id="refresh-go", className="btn primary"),
                          html.Button("✕", id="refresh-close", className="btn")], className="row"),
            ], id="refresh-pop", className="popover refreshpop", style={"display": "none"}),
        ], className="topbar"),
        # The splitter between the two columns: dragged by assets/console_split.js, which
        # rewrites the grid's left-column width and remembers it in local storage.
        html.Div([chart_panel, html.Div(className="splitter", title="drag to resize"),
                  watch_panel, html.Div(className="row-splitter", role="separator",
                                        tabIndex=0, title="Drag up/down to resize chart and orders",
                                        **{"aria-label": "Chart and orders height",
                                           "aria-orientation": "horizontal"}),
                  orders], className="console-grid", id="console-grid"),
        dcc.Store(id="chart-range"),
        dcc.Store(id="list-range"),
        dcc.Store(id="theme-version", data=0),
        dcc.Store(id="data-version", data=0),
        dcc.Store(id="retheme-ticker"),
        dcc.Store(id="wl-sort", data={}),
        # ---- 10-02.1 / 10-02.2 state ----
        # The active view. {"name", "ts"}: ts makes re-opening the SAME view a new value, so it
        # re-applies (reverting unsaved edits) instead of being ignored as unchanged.
        dcc.Store(id="view-name", data={"name": v0.name, "ts": 0}),
        dcc.Store(id="views-version", data=0),
        dcc.Store(id="portfolio-name", data=v0.portfolio),
        dcc.Store(id="compare", data=list(v0.compare)),
        # Tickers unticked in the watch list: hidden from the chart's legs (saved with the view).
        dcc.Store(id="hidden", data=list(v0.hidden)),
        # Realised / unrealised parts switched off per ticker from the watch list's R / U buttons
        # ("pnl" mode only): {"realised": [tickers], "unrealised": [tickers]}.
        dcc.Store(id="pnl-hide", data={"realised": [], "unrealised": []}),
        # Whether the plot draws its legend (the head row's "Legend" button), kept in the browser.
        dcc.Store(id="legend-on", storage_type="local", data=True),
        # The live chart state as JSON, read by console_chart_layout.js when Expand opens the
        # separate chart window, so the window opens exactly as the chart looks now.
        html.Div(id="popout-snapshot", style={"display": "none"}),
        # LIVE LINK between the dashboard and its pop-out chart window (2026-12-07). "sync" is
        # in localStorage, which every window of the console shares: each window writes its live
        # state there (console_sync.js) and the other window's Store picks the change up through
        # the browser's storage event and applies it ("sync-apply" -> _apply_sync).
        dcc.Store(id="sync", storage_type="local"),
        dcc.Store(id="sync-apply"),
        # The watch-list row whose ⋮ menu is open: {"kind": "ticker"|"theme", "key": ...} or None.
        dcc.Store(id="row-menu"),
        # EVERY watch-list row click: {act, key, part, ts}, written by console_sync.js from the
        # clicked control's data- attributes (see components/watchlist.py _attrs).
        dcc.Store(id="wl-click"),
        # Which ticks are on: {"tickers": [...], "themes": [...]}, from _wl_marks; applied to the
        # list's markers in the browser (consoleSync.applyMarks).
        dcc.Store(id="wl-marks"),
        dcc.Store(id="wl-marks-applied"),
        # Tickers whose trades are marked on the chart (the ⋮ menus' Trades switch).
        dcc.Store(id="trades-on", data=[]),
        # The watch list's "Collapse all": every theme group folded, only theme rows showing.
        dcc.Store(id="wl-collapsed", storage_type="local", data=False),
        dcc.Store(id="focus"),
        dcc.Store(id="cf"),                 # counterfactual {targets, rebalance}, never on disk
        dcc.Store(id="lib-version", data=0),
        # A loaded view's series, applied once options exist (a pop-out opens with its own, and
        # so does the saved start view, _start_view).
        dcc.Store(id="pending-series",
                  data=v0.series if (popout or v0 is not V.DEFAULT_VIEW) else None),
        # Per-column units and filters, kept in the browser so they survive a reload.
        dcc.Store(id="col-settings", storage_type="local", data={"units": {}, "filters": {}}),
        dcc.Store(id="colpop-col"),
        # Written by assets/console_dnd.js on a drop: {ticker, theme, ts}.
        dcc.Store(id="theme-drop"),
    ], className="console popout" if popout else "console")


# The separate chart window: same callbacks, its own path. Registered after layout() exists.
dash.register_page("popout_chart", path="/chart", name="Chart", title="Portfolio chart",
                   layout=popout_layout)


def _refresh_default():
    """(1 Jan of last year, today), as dates."""
    today = pd.Timestamp.today().normalize()
    return pd.Timestamp(year=today.year - 1, month=1, day=1).date(), today.date()


def _badge_text(extra: str = "") -> str:
    return f"source: {_STATE['label']}" + (f" · {extra}" if extra else "")


# ---- Callbacks: chart ---------------------------------------------------------------------

def _trading_days() -> pd.DatetimeIndex:
    """The slider's steps: every bar of the price file up to the data end."""
    idx = _STATE["prices"].index
    return idx[idx <= _STATE["data_end"]]


def _pos(days: pd.DatetimeIndex, d) -> int:
    """Slider position of a date: the first trading day on or after it."""
    return int(min(days.searchsorted(pd.Timestamp(d)), len(days) - 1))


# The slider's default span starts here (user, 2026-12-19): decades of history on one slider made
# every handle move jump months at a time.
_SPAN_DEFAULT_FROM = 2015


def _year_options(days: pd.DatetimeIndex) -> list[dict]:
    """Every calendar year the price store covers, newest first, for the span menu."""
    return [{"label": str(y), "value": int(y)} for y in sorted({d.year for d in days}, reverse=True)]


def _span_bounds(days: pd.DatetimeIndex, value, extent: dict | None = None) -> tuple[int, int]:
    # ============================================================================
    # THE SLIDER'S SPAN as (min, max) trading-day positions: from the start of the
    # chosen From year to the end of the chosen To year (default 2015 to the data
    # end), WIDENED to include the current window `value`, so a range button such
    # as "All" or "10Y" that starts before the span moves the span rather than
    # pinning both handles to one end. Positions stay global indices into `days`.
    # ============================================================================
    extent = extent or {}
    y0 = int(extent.get("from") or _SPAN_DEFAULT_FROM)
    y1 = extent.get("to")
    lo = _pos(days, pd.Timestamp(year=y0, month=1, day=1))
    hi = len(days) - 1 if not y1 else min(int(days.searchsorted(pd.Timestamp(year=int(y1) + 1, month=1, day=1))) - 1,
                                            len(days) - 1)
    if value:
        lo, hi = min(lo, int(min(value))), max(hi, int(max(value)))   # handles may cross
    return lo, max(hi, lo + 1)


def _slider_marks(days: pd.DatetimeIndex, lo: int = 0, hi: int | None = None) -> dict:
    # One label per month start, "Jan 26" — readable at any window length up to a few years;
    # beyond ~3 years only every third month is labelled so the labels do not collide.
    # lo..hi (17-12 span menu, 2026-12-19): label only the slider's current span; marks stay keyed
    # by global trading-day position, so they line up with the slider's min..max.
    hi = len(days) - 1 if hi is None else hi
    starts = [i for i in range(lo, hi + 1) if i == lo or days[i].month != days[i - 1].month]
    if len(starts) <= 36:
        fmt = "%b %y"
    elif len(starts) <= 96:
        starts = starts[::3]
        fmt = "%b %y"
    else:
        # Decades of history (the price store reaches back to 1972, 2026-12-13): every third
        # month would still be hundreds of labels, so label year starts only, as "2009", and
        # thin those to at most ~20 so the row stays readable.
        starts = [i for i in starts if i == lo or days[i].year != days[i - 1].year]
        starts = starts[::-(-len(starts) // 20)]
        fmt = "%Y"
    return {i: {"label": f"{days[i]:{fmt}}", "style": {"color": "#8b949e", "fontSize": "10px"}}
            for i in starts}


@dash.callback(Output("chart-slider", "min"), Output("chart-slider", "max"), Output("chart-slider", "marks"),
               Input("data-version", "data"), Input("slider-extent", "data"), Input("chart-slider", "value"))
# Runs on page load too: the span the user chose last time is in local storage, and the layout
# can only build the default one.
def _slider_scale(_v, extent, value):
    # After a Refresh, a new span from the ☰ menu, or a window that moved outside the span. The
    # first scale is built into the layout itself, because a value set before the slider knows
    # its max is clamped into [0, 1] and both handles end up at the ends. The span follows
    # _span_bounds: the chosen years, widened to include the current window (2026-12-19).
    days = _trading_days()
    lo, hi = _span_bounds(days, value, extent)
    return lo, hi, _slider_marks(days, lo, hi)


@dash.callback(Output("slider-extent", "data"), Output("slider-span-pop", "style"),
               Input("slider-span-btn", "n_clicks"), Input("slider-span-apply", "n_clicks"),
               Input("slider-span-reset", "n_clicks"), Input("slider-span-close", "n_clicks"),
               State("slider-span-from", "value"), State("slider-span-to", "value"),
               State("slider-span-pop", "style"), prevent_initial_call=True)
def _slider_span(_btn, _apply, _reset, _close, y0, y1, style):
    # ============================================================================
    # THE ☰ SPAN MENU. The button toggles the popover; Apply stores the From / To
    # years (To at the latest year means "to the data end", so new data extends it);
    # Reset goes back to 2015 onwards. The one writer of slider-extent.
    # ============================================================================
    trig = ctx.triggered_id
    hidden, shown = {"display": "none"}, {"display": "block"}
    if trig == "slider-span-btn":
        return no_update, (hidden if (style or {}).get("display") == "block" else shown)
    if trig == "slider-span-close":
        return no_update, hidden
    if trig == "slider-span-reset":
        return {"from": _SPAN_DEFAULT_FROM, "to": None}, hidden
    days = _trading_days()
    y0, y1 = int(y0), int(y1)
    if y0 > y1:
        y0, y1 = y1, y0
    return {"from": y0, "to": None if y1 >= days[-1].year else y1}, hidden


@dash.callback(Output("chart-slider", "value"), Output("chart-start", "date"),
               Output("chart-end", "date"), Output("chart-start", "initial_visible_month"),
               Output("chart-end", "initial_visible_month"), Output("chart-preset", "value"),
               Input("chart-preset", "value"), Input("chart-slider", "value"),
               Input("chart-start", "date"), Input("chart-end", "date"),
               Input("data-version", "data"),
               # The book on show, as context only: "All" starts where IT can be priced.
               State("portfolio-name", "data"), State("cf", "data"))
def _sync_chart_dates(preset, slider, start, end, _v, pf_name=None, cf=None):
    # ONE callback owns the chart range, so the slider, the two pickers and the range buttons
    # can each drive it without a circular chain between separate callbacks: whichever moved
    # last wins, and the other two are written to match.
    days = _trading_days()
    trig = ctx.triggered_id
    if trig == "chart-slider" and slider:
        # Sorted: the handles may cross (allowCross), so either can end up first.
        lo, hi = sorted(slider)
        s, e = days[lo], days[hi]
    elif trig in ("chart-start", "chart-end") and start and end:
        s, e = pd.Timestamp(start), pd.Timestamp(end)
        if s > e:
            # Picking a start after the end (or the reverse) moves the other bound with it,
            # rather than producing an empty window.
            s, e = (s, s) if trig == "chart-start" else (e, e)
    else:
        first = _book_first_day(_active_portfolio(pf_name, cf)) if preset == "All" else None
        s, e = preset_range(preset or "3M", _STATE["data_end"], first or days.min())
    i, j = _pos(days, s), _pos(days, e)
    # A range button stays lit only while it is what set the range; dragging the slider or
    # picking a date makes the window custom, so the button is cleared rather than left lying.
    lit = no_update if trig in (None, "chart-preset", "data-version") else None
    return [i, j], days[i].date(), days[j].date(), days[i].date(), days[j].date(), lit


@dash.callback(Output("chart-series", "options"), Output("chart-series", "value"),
               Output("pending-series", "data"),
               Input("chart-group", "value"), Input("theme-version", "data"),
               Input("portfolio-name", "data"), Input("cf", "data"), Input("lib-version", "data"),
               Input("pending-series", "data"), State("chart-series", "value"))
def _series_options(group, _tv, pf_name, cf, _lv, pending, current):
    # The series that exist depend on the grouping AND on the active portfolio's legs.
    _, tm = _theme_state()
    p = _active_portfolio(pf_name, cf)
    recorded = _recorded(p)
    weights = (recorded.abs().max().to_dict() if recorded is not None else
               PF.start_weights(p, _window_rets(*_chart_window()))) if p else {}
    names = series_names(weights, tm, group or "theme") if p else []
    trig = ctx.triggered_id
    if pending is not None:
        # A view was just opened: restore the series it was saved with (where they still exist).
        keep = [n for n in names if n in pending]
        return names, (keep or names), None
    if trig == "chart-group" and current:
        # SAME BOOK, OTHER GROUPING (2026-12-07, user): carry the selection across instead of
        # bringing every leg back. Metals alone, switched to "By ticker", shows Metals' tickers
        # alone (not the benchmarks and AI enablers again); the reverse shows each theme with
        # any ticker chosen. Non-leg series (the total, the benchmark) keep their own choice.
        theme_of = dict(zip(tm["ticker"], tm["theme"]))
        chosen = set(current)
        if (group or "theme") == "ticker":
            keep = [n for n in names if n in chosen or theme_of.get(n) in chosen]
        else:
            keep = [n for n in names if n in chosen
                    or any(theme_of.get(t) == n for t in chosen)]
        return names, (keep or names), no_update
    if trig in ("chart-group", "portfolio-name", "cf", "lib-version"):
        # A different grouping or a different BOOK has different legs: start with all of them.
        # Keeping the old selection would leave a new portfolio with no bands drawn at all.
        return names, names, no_update
    keep = [n for n in names if n in (current or [])]
    return names, (keep or names), no_update


def _library():
    try:
        return data.load_library()
    except ValueError:
        # A malformed user entry must not take the page down; built-ins still load.
        return PF.load_library(config.ASSET_UNIVERSE.get("portfolios") or {}, {})


def _active_portfolio(name, cf):
    """The portfolio the view is on, with an unsaved counterfactual applied if one is live."""
    if not name:
        return None
    p = _library().get(name)
    if p is None:
        return None
    if cf and p.simple:
        return PF.Portfolio(f"{p.name}*", targets=dict(cf.get("targets") or {}),
                            rebalance=cf.get("rebalance"))
    return p


def _book_first_day(p):
    # ============================================================================
    # WHERE "All" STARTS FOR A BOOK (2026-12-13). The price store reaches back to 1972, and an
    # "All" window from there valued a model book with most of its holdings not yet listed
    # (no units, zero return) and drew the personal book flat for fifty years before its first
    # trade. So "All" runs from the first day the book can be priced:
    #   - a recorded book (weights file): its first recorded day;
    #   - a model book: the day its LAST holding starts trading, so every target is priced;
    #   - anything else (no book, a comparison view): None, i.e. the whole price history.
    # ============================================================================
    if p is None or p.kind == "transaction_history":
        return None
    recorded = _recorded(p)
    if recorded is not None and not recorded.empty:
        return recorded.index.min()
    prices = _STATE["prices"]
    firsts = [prices[t].first_valid_index() for t in p.targets if t in prices.columns]
    firsts = [d for d in firsts if d is not None]
    return max(firsts) if firsts else None


_CHART_WINDOW: dict = {}


def _chart_window():
    """The chart's last-drawn window (start, end), for callbacks that need it as context."""
    days = _trading_days()
    s, e = preset_range("3M", _STATE["data_end"], days.min())
    return _CHART_WINDOW.get("start", s), _CHART_WINDOW.get("end", e)


def _window_rets(start, end, prices=None):
    prices = _STATE["prices"] if prices is None else prices
    w = prices[(prices.index >= pd.Timestamp(start)) & (prices.index <= pd.Timestamp(end))]
    return w.ffill().pct_change(fill_method=None).fillna(0.0)


def _prices_for(p):
    """Personal GBP marks stay separate from the demo USD cache and ticker collisions."""
    if p is not None and p.prices_file:
        prices = data.load_weight_file(p.prices_file)
        if prices is not None:
            return prices
    return _STATE["prices"]


def _recorded(p):
    return data.load_weight_file(p.weights_file) if p is not None and p.kind == "weight_path" else None


def _book_total(p, rets):
    """The portfolio's own cumulative return path (percent points), for Compare mode."""
    if p.kind == "transaction_history":
        return None
    wf, shift = PF.weight_path(p, rets, _recorded(p))
    cols = [c for c in wf.columns if c in rets.columns]
    if not cols:
        return None
    return ReturnAttribution(wf[cols], rets[cols], shift_weights=shift).run().wealth_change


@dash.callback(Output("chart-tools", "style"), Output("add-cmp-btn", "disabled"),
               Output("recorded-controls", "style"), Output("chart-units", "options"),
               Output("hedge-tools", "style"), Output("chart-basis-wrap", "style"),
               Input("portfolio-name", "data"),
               Input("lib-version", "data"))
def _cash_chart_controls(name, _version):
    # Return units and attribution grouping do not apply to actual invested-cash amounts.
    p = _library().get(name)
    cash_only = bool(p and p.kind == "transaction_history")
    units = [{"label": "%", "value": "pct"}, {"label": "Index", "value": "index"}]
    if not (p and p.holdings_file):
        units.insert(1, {"label": "$", "value": "usd"})
    else:
        # A recorded portfolio: its holdings value in pounds or dollars sits in the SAME
        # selector as % and Index (2026-12-07), so the old "Price return / Holdings value (GBP)"
        # row is never shown.
        # "P&L £" (2026-12-07): the same attribution in pounds, so the stack reads "the book is
        # £5k larger: £3k money in, £2k returns, split by theme".
        units[1:1] = [{"label": "P&L £", "value": "gbp"},
                      {"label": "Value £", "value": "value_gbp"},
                      {"label": "Value $", "value": "value_usd"}]
    # The put hedge is a return band, so it is hidden with the other return controls when the
    # chart shows cash amounts instead.
    # The return-basis selector shows for every book with returns (user, 2026-12-07): for a
    # model book the three bases coincide, and seeing that is the point.
    return (({"display": "none"} if cash_only else {}), cash_only, {"display": "none"}, units,
            ({"display": "none"} if cash_only else {}),
            ({"display": "none"} if cash_only else {}))


def _book_tickers(p, start, end) -> set:
    # ============================================================================
    # THE BOOK'S TICKERS FOR A WINDOW: every ticker with a non-zero weight on ANY day of it.
    # The watch list's ticks used the weights of the window's FIRST day only, so a ticker the
    # personal portfolio bought later in the window (89 of 101 in its YTD window, the whole of
    # Materials among them) counted as "not held": its tick added a comparison line instead of
    # hiding its bands, and looked dead (fixed 2026-12-07). The chart draws every ticker of the
    # weight path, so this is the set the ticks must act on.
    # ============================================================================
    if p is None or p.kind == "transaction_history":
        return set()
    rets = _window_rets(start, end, _prices_for(p))
    wf, _ = PF.weight_path(p, rets, _recorded(p))
    if wf is None or wf.empty:
        return set(PF.start_weights(p, rets, _recorded(p)))
    held = set(wf.columns[(wf.fillna(0).abs() > 1e-12).any()])
    # SAME-DAY ROUND TRIPS (2026-12-07): a ticker bought and sold on one day has a zero end-of-
    # day weight throughout, yet a book with a fills ledger still draws its realised P&L (SDHG
    # on 2 Jun 2026: -£0.54 in Fixed income). Left out of this set, its tick could not hide
    # it: unticking Fixed income left that band on the chart. So any ticker whose realised or
    # unrealised P&L moves inside the window counts too, the same test the chart's bands use
    # (both are rebased to the window's first day in _book_returns).
    rec = data.load_book_records(p)
    if rec is not None:
        for frame in (rec["realised"], rec["unrealised"]):
            part = frame.loc[pd.Timestamp(start):pd.Timestamp(end)]
            if len(part):
                moved = (part - part.iloc[0]).abs().gt(1e-9).any()
                held |= {t for t in part.columns[moved] if t in wf.columns}
    return held


def _recorded_grid(frame, table_id):
    """Read-only, sortable/filterable tables for observed holdings and broker executions."""
    return dash_table.DataTable(
        id=table_id, columns=[{"name": c, "id": c} for c in frame.columns],
        data=frame.where(pd.notna(frame), None).to_dict("records"), page_size=20,
        sort_action="native", filter_action="native", style_table={"overflowX": "auto"},
        style_cell={"backgroundColor": "#111", "color": "#ddd", "border": "1px solid #2a2f36",
                    "fontSize": 11, "padding": "5px", "textAlign": "left"},
        style_header={"backgroundColor": "#1f2a37", "fontWeight": "bold"},
        style_filter={"backgroundColor": "#1f2a37", "color": "#ddd"})


def _recorded_chart_note(fig, p, value=False):
    """Formerly drew the GBP-price-return / stale-price caveat as an annotation on the figure.

    Removed from the figure at the user's request (2026-12-07): the annotation sat on top of the
    legend and hid it. The caveats are still recorded in the portfolio's status text and its
    rebuild report; this function is kept, as a no-op, so every caller stays unchanged.
    """
    return fig
    if p is not None and p.holdings_file:  # noqa: unreachable — the old annotation, kept for reference
        text = ("Purchased securities · GBP · value changes include buys and sells" if value else
                "GBP price return · excludes cash, dividends and trading costs")
        if "Stale price:" in p.status:
            text += "<br>" + p.status.split("Stale price:", 1)[1]
        fig.add_annotation(text=text, x=0, y=1.08, xref="paper", yref="paper",
                           showarrow=False, xanchor="left", align="left", font={"size": 10, "color": "#d29922"})
        fig.update_layout(margin={"t": 75})
    return fig


@dash.callback(Output("trade-history", "children"), Input("portfolio-name", "data"),
               Input("lib-version", "data"), Input("trades-on", "data"),
               Input("chart-range", "data"))
def _recorded_trades(name, _version, trades_on, rng):
    # ============================================================================
    # THE TRADE BLOTTER (Trades tab, 2026-12-07): every fill of the book's ledger (fills.csv),
    # newest first: date, side, ticker, name, units, price, GBP value and the realised P&L the
    # fill booked. Filtered to the tickers whose trades are switched on in the watch list's ⋮
    # menu (all fills when none are), and to the chart's window, so the blotter lists exactly
    # the trades marked on the chart, e.g. the sales that built Metals' realised profit.
    # ============================================================================
    p = _library().get(name)
    fills = data.load_fills(p)
    if fills.empty:
        return html.P("No recorded fills for this portfolio (model portfolios have none).",
                      className="muted")
    scope = "all tickers"
    trades_on = [t for t in trades_on or [] if t != CASH_MARKS]   # cash marks pick no ticker
    # "*" (the "Trades: all" switch) lists every ticker, like an empty selection.
    if trades_on and ALL_TRADES not in trades_on:
        fills = fills[fills.symbol.isin(trades_on)]
        scope = ", ".join(sorted(trades_on))
    if rng:
        fills = fills[(fills.Date >= pd.Timestamp(rng["start"])) & (fills.Date <= pd.Timestamp(rng["end"]))]
    names = data.instrument_names()
    fills = fills.sort_values("ts", ascending=False)
    value = (fills.qty * fills.price_gbp).abs()
    table = pd.DataFrame({
        "Date": fills.Date.dt.strftime("%Y-%m-%d"),
        "Side": fills.side.map({1: "BUY", -1: "SELL"}),
        "Ticker": fills.symbol,
        "Name": fills.symbol.map(lambda t: names.get(t, t)),
        "Units": fills.qty.round(6),
        "Price": fills.price.round(4),
        "Ccy": fills.price_currency,
        "Value (GBP)": value.round(2),
        "Realised (GBP)": fills.realised_gbp.where(fills.side < 0).round(2),
    })
    sold = fills.side < 0
    summary = (f"{len(table)} fills · {scope} · bought £{value[~sold].sum():,.0f} · "
               f"sold £{value[sold].sum():,.0f} · realised £{fills.realised_gbp.sum():+,.2f}")
    return html.Div([html.P(summary), _recorded_grid(table, "recorded-trades-table")])


@dash.callback(Output("chart", "figure"), Output("chart-range", "data"),
               Output("chart-title", "children"), Output("focus-back", "style"),
               Input("chart-start", "date"), Input("chart-end", "date"),
               Input("chart-mode", "value"), Input("chart-group", "value"),
               Input("chart-units", "value"), Input("chart-series", "value"),
               Input("theme-version", "data"), Input("data-version", "data"),
               Input("compare", "data"), Input("portfolio-name", "data"),
               Input("cf", "data"), Input("focus", "data"), Input("lib-version", "data"),
               Input("recorded-metric", "value"), Input("hedge-under", "value"),
               Input("hedge-budget", "value"), Input("hidden", "data"),
               Input("legend-on", "data"), Input("pnl-hide", "data"),
               Input("trades-on", "data"), Input("chart-basis", "value"),
               Input("chart-hover", "value"))
def _draw_chart(*args):
    # The legend switch and the trade markers apply to every figure this callback returns, so
    # both are done once here, after the figure is built. So does the hover style (2026-12-07).
    *core, legend_on, pnl_hide, trades_on, basis, hover = args
    fig, *rest = _build_chart(*core, pnl_hide=pnl_hide, basis=basis or "start")
    if fig is not no_update:
        fig.update_layout(showlegend=bool(legend_on if legend_on is not None else True))
        # "More ▾" → Hover: per series ("closest", each figure's own default) or one box with
        # every series at the cursor's date ("x unified"). Set last, so it wins over the
        # figure builders' own hovermode.
        fig.update_layout(hovermode=hover if hover in ("closest", "x unified") else "closest")
        # core: start, end, ..., pf_name (index 9), cf (10), ..., hidden (17)
        book = _active_portfolio(core[9], core[10])
        if hover == "x unified":
            _one_box_hover(fig)         # before the markers, whose labels keep their date
        _add_trade_markers(fig, book, trades_on,
                           core[17] if len(core) > 17 else None, core[0], core[1])
        _add_cash_markers(fig, book, trades_on, core[0], core[1])
    return (fig, *rest)


# The "every ticker" token in the trades-on store (2026-12-07). The chart's and the ⚙ panel's
# "Trades: all" buttons add or remove it; views and the pop-out sync carry it like any ticker, so
# no View field had to be added for it.
ALL_TRADES = "*"
# The "cash movements" token (2026-12-29), carried in the same store for the same reason. It names
# no ticker, so everything that reads the store as tickers drops it (_trades_set).
CASH_MARKS = "$cash"


def _reference_line(fig):
    # The line markers sit on when their leg has no line of its own: the realised total in the
    # realised / unrealised chart, the holdings value in a value chart, the book total otherwise.
    names = [tr.name or "" for tr in fig.data]
    return next((fig.data[i] for i, n in enumerate(names) if n == "Realised total"), None) \
        or next((fig.data[i] for i, n in enumerate(names) if n == "Holdings value"), None) \
        or next((fig.data[i] for i, n in enumerate(names) if n.endswith(" total")), None)


def _line_values(trace) -> pd.Series:
    # A trace's values by date, one value per date (a line can repeat a date).
    s = pd.Series(np.asarray(trace.y, dtype=float), index=pd.to_datetime(list(trace.x)))
    s = s.sort_index()
    return s[~s.index.duplicated(keep="last")]


def _on_line(line: pd.Series, dates) -> np.ndarray:
    # The line's value on each day, or the last one before it (a weekend sits on Friday's level).
    days = pd.DatetimeIndex(dates)
    return line.reindex(line.index.union(days.unique())).ffill().reindex(days).to_numpy()


def _add_cash_markers(fig, p, trades_on, start, end):
    # ============================================================================
    # CASH MOVEMENTS (2026-12-29, user): why the account's cash rose or fell, one marker per day and
    # kind, on the chart's reference line. Deposits and withdrawals show at once. The day's total
    # purchases and sales start switched off in the legend: "Trades: all" already marks the single
    # trades, and both together crowd the line.
    # ============================================================================
    ref = _reference_line(fig)
    if CASH_MARKS not in set(trades_on or []) or p is None or ref is None or ref.x is None:
        return
    moves = data.load_cash_moves(p)
    if moves.empty:
        return
    moves = moves.loc[pd.Timestamp(start):pd.Timestamp(end)]
    line = _line_values(ref)
    import plotly.graph_objects as go
    from portutils.viz.theme import INK
    for kind, (symbol, colour) in CASH_MOVES.items():
        # A sale worth pennies is not worth a marker.
        amount = moves[kind][moves[kind] >= 0.5] if kind in moves else pd.Series(dtype=float)
        if amount.empty:
            continue
        hollow = symbol.endswith("open")     # drawn by its outline, so the outline takes the colour
        shown = kind in ("Deposits", "Withdrawals")
        text = [f"<b>{kind}: £{v:,.0f}</b>" for v in amount]
        fig.add_trace(go.Scatter(
            x=amount.index, y=_on_line(line, amount.index), mode="markers", name=kind,
            legendgroup=f"cash {kind}", meta={"trade": f"cash|{kind}"},
            visible=True if shown else "legendonly",
            marker=dict(symbol=symbol, color=colour, size=11,
                        line=dict(color=colour if hollow else INK, width=2 if hollow else 0.6)),
            text=text, customdata=amount.tolist(), hovertemplate=HOVER_DATE + "%{text}<extra></extra>",
            hoverlabel=dict(bordercolor=colour)))


def _one_box_hover(fig):
    # ============================================================================
    # "ALL SERIES" HOVER (2026-12-29, user): one date, at the top of the box, and only the series
    # under it. So the date each label opens with (chart.HOVER_DATE) is dropped, and the heading is
    # written out in full, which Plotly would otherwise shorten when zoomed out. The trades are not
    # in this box: console_sync.js shows them alone while the pointer is on a marker.
    # ============================================================================
    for tr in fig.data:
        if tr.hovertemplate:
            tr.hovertemplate = tr.hovertemplate.replace(HOVER_DATE, "")
    fig.update_xaxes(hoverformat="%d %b %Y")


def _add_trade_markers(fig, p, trades_on, hidden, start, end):
    # ============================================================================
    # TRADE MARKERS: the chosen tickers' fills on the chart (2026-12-07, restyled the same day).
    # Each fill is a triangle. It was first green (buy) / red (sell) and sized by GBP value; it now
    # follows the repo's marker convention (option_grid_figures' EVENT_SYMBOL, fig_moneyness_stack):
    # SHAPE says what happened (triangle-up = buy, triangle-down = sell), COLOUR is the colour of
    # the leg the fill belongs to (the ticker's shade in a by-ticker chart, its theme's colour in
    # a by-theme chart), one fixed size, a thin ink outline, and no transparency. Size by value
    # was dropped (user): the value is in the hover, which gives the ticker, side, units, price,
    # GBP value and, for a sale, the realised P&L it booked.
    #
    # Legend: each leg gets "buys" and "sells" items in ITS OWN legend group, under the leg's
    # title beside "realised" / "unrealised", so clicking the leg's title hides its trades too.
    # Only legs DRAWN on the chart get markers: a ticker unticked in the watch list (or a theme
    # whose band is off) loses its trades with its band. A chart with no book legs at all (the
    # holdings-value chart) shows the chosen fills in their theme colours instead.
    #
    # A click on a leg's "buys" or "sells" switches that one off and leaves the band and the other
    # alone (2026-12-29, user; `meta.trade` marks them for console_sync.js). On a marker, the same
    # script lists every visible trade of that day, largest first (`customdata` is the GBP value).
    #
    # Hover: each marker has its OWN label (the console's hovermode is "closest", see
    # chart._style), never merged into the series read-out, edged in the leg's colour.
    # ============================================================================
    trades_on = set(trades_on or []) - {CASH_MARKS}
    if not trades_on or p is None:
        return
    fills = data.load_fills(p)
    if fills.empty:
        return
    # "*" = every ticker's fills; otherwise only the tickers switched on.
    if ALL_TRADES not in trades_on:
        fills = fills[fills.symbol.isin(trades_on)]
    fills = fills[~fills.symbol.isin(set(hidden or []))]
    fills = fills[(fills.Date >= pd.Timestamp(start)) & (fills.Date <= pd.Timestamp(end))]
    if fills.empty:
        return
    cfg, tm = _theme_state()
    theme_of = dict(zip(tm["ticker"], tm["theme"]))
    # The legs drawn: legend group (bands, pnl parts) or trace name (plain lines) -> its colour.
    # The first trace seen per leg wins, which is the leg's realised / main trace.
    legs: dict[str, str] = {}
    for tr in fig.data:
        key = tr.legendgroup or tr.name
        colour = tr.line.color if tr.line is not None else None
        if key and colour and key not in legs:
            legs[key] = colour
    book_legs = {theme_of.get(s) for s in fills.symbol} | set(fills.symbol)
    fallback = not (book_legs & set(legs))
    if fallback:
        # No leg of the book is drawn (a holdings-value chart): group and colour by theme.
        theme_colours = _colours(cfg)
        leg_of = {s: theme_of.get(s, "Other") for s in fills.symbol.unique()}
        colour_of = {g: theme_colours.get(g, "#888888") for g in set(leg_of.values())}
    else:
        # A ticker leg beats its theme's leg; a fill whose leg is not drawn is left out.
        leg_of = {s: (s if s in legs else theme_of.get(s)) for s in fills.symbol.unique()}
        leg_of = {s: g for s, g in leg_of.items() if g in legs}
        colour_of = legs
    fills = fills[fills.symbol.isin(set(leg_of))]
    if fills.empty:
        return
    fills = fills.assign(leg=fills.symbol.map(leg_of))

    # Where a marker sits. On the leg's own plain line when there is one (lines mode, or the
    # pnl "lines" presentation's solid realised line), so the marker shares its line's colour;
    # otherwise on the chart's reference line: the realised total in the realised / unrealised
    # chart, the holdings value in a value chart, the book total otherwise.
    ref = _reference_line(fig)
    own_line = {}
    for tr in fig.data:
        if tr.stackgroup or tr.x is None or (tr.mode or "") != "lines":
            continue
        if tr.legendgroup and tr.name == "realised":
            own_line.setdefault(tr.legendgroup, tr)
        elif not tr.legendgroup and tr.name in legs:
            own_line.setdefault(tr.name, tr)
    names_full = data.instrument_names()
    import plotly.graph_objects as go
    from portutils.viz.theme import INK
    for leg, rows in fills.groupby("leg", sort=False):
        host = own_line.get(leg, ref)
        if host is None or host.x is None:
            continue
        # Each fill takes the line's value on its day (_on_line).
        y = _on_line(_line_values(host), rows.Date)
        value = (rows.qty * rows.price_gbp).abs()
        text = [f"<b>{'BUY' if s > 0 else 'SELL'} {sym}</b> · {leg}"
                f"<br>{names_full.get(sym, sym)}"
                f"<br>{q:.4g} units @ {px:,.2f} {ccy} · £{v:,.0f}"
                + (f"<br>realised £{r:+,.2f}" if s < 0 else "")
                for s, sym, q, px, ccy, v, r in zip(rows.side, rows.symbol, rows.qty,
                                                       rows.price, rows.price_currency, value,
                                                       rows.realised_gbp)]
        buy = (rows.side > 0).to_numpy()
        colour = colour_of.get(leg, "#888888")
        for mask, label, symbol in ((buy, "buys", "triangle-up"), (~buy, "sells", "triangle-down")):
            if not mask.any():
                continue
            fig.add_trace(go.Scatter(
                x=rows.Date[mask], y=y[mask], mode="markers",
                # A fallback chart has no leg title of its own, so the item names the leg.
                name=f"{leg} {label}" if fallback else label, legendgroup=leg,
                meta={"trade": f"{leg}|{label}"},
                marker=dict(symbol=symbol, color=colour, size=9, line=dict(color=INK, width=0.6)),
                text=[t for t, m in zip(text, mask) if m], customdata=value[mask].tolist(),
                hovertemplate=HOVER_DATE + "%{text}<extra></extra>",
                # The trade's own hover box: the console's dark label, edged in the leg's colour.
                hoverlabel=dict(bordercolor=colour)))


BASIS_LABELS = {"start": "return on start value", "mwrr": "money-weighted return (MWRR)",
                "twr": "time-weighted return (TWR)"}


def dust_floor(value: pd.Series) -> float:
    # ============================================================================
    # WHAT COUNTS AS AN EMPTY BOOK: GBP 10, or 1% of the largest value in the window if
    # that is more. A day after the book was worth less than this carries no return under
    # time-weighting. Without it, the personal book's last GBP 0.93 of VWESQ, written off at
    # zero on 6 Jun 2025, chained a -100% day into the path and held it at -100% for good
    # (the book then sat empty until 8 Aug 2025, when buying started again).
    # ============================================================================
    top = float(value.max()) if len(value) and np.isfinite(value.max()) else 0.0
    return max(10.0, 0.01 * top)


def _book_returns(p, index, basis, model=None):
    # ============================================================================
    # THE BOOK'S OWN FIGURES FOR THIS WINDOW (plan 10-07, reworked 2026-12-07), in percent
    # points, on the chosen basis:
    #   start  RETURN ON START VALUE (default): P&L / V0. With "invested" (cumulative money put
    #          in, / V0) stacked under the returns, the stack reads as the change in value:
    #          "the account is 5k larger: 3k money in, 2k returns, split across themes".
    #   mwrr   MONEY-WEIGHTED: P&L / D_T, Modified Dietz, exact IRR for the window in the label
    #   twr    TIME-WEIGHTED: contributions stay with ReturnAttribution (contrib None here)
    # Returned keys:
    #   contrib / total        day x ticker contribution and the book's return on the basis
    #   invested               money in since the start, on the same denominator (start only)
    #   pnl_real / pnl_unreal  realised / unrealised change since the window's first day, on the
    #                          basis denominator (books with a fills ledger only)
    #   scale                  denominator / 100 per day: percent points x scale = GBP, which is
    #                          how the "P&L £" units read the same figures in pounds
    #   value, floor           the value path and the empty-book floor (time-weighted fix)
    #   label                  the basis as named on the chart title
    # A recorded book reads its ledger files. A model book (`model` = (value, pnl) from its
    # weight-path attribution, on a base of 100) has no flows, so all three bases give the same
    # numbers: the selector shows that equivalence rather than hiding it.
    # ============================================================================
    from portutils.analysis.money_weighted import dietz_denominator, irr
    basis = "start" if basis in (None, "gross") else basis
    idx = pd.DatetimeIndex(index)
    rec = data.load_book_records(p) if p is not None and p.kind != "transaction_history" else None
    if rec is not None and len(idx):
        value = rec["value"].reindex(rec["value"].index.union(idx)).sort_index().ffill().reindex(idx)
        if value.isna().all():
            return None
        flows = rec["flows"].reindex(idx, fill_value=0.0)
        real = rec["realised"].reindex(idx).ffill().fillna(0.0)
        unreal = rec["unrealised"].reindex(idx).ffill().fillna(0.0)
        # Window rebase: P&L since the first day, so the chart starts at zero like every other.
        real, unreal = real - real.iloc[0], unreal - unreal.iloc[0]
        pnl = real + unreal
    elif model is not None:
        value, pnl = model
        value, pnl = value.reindex(idx), pnl.reindex(idx)
        flows = pd.Series(0.0, index=idx)
        real = unreal = None
    else:
        return None
    flows = flows.copy()
    flows.iloc[0] = 0.0          # the first day's trades are already inside V0
    v0 = float(value.iloc[0])
    floor = dust_floor(value)
    if basis == "mwrr":
        denom = dietz_denominator(value, flows)
    else:
        # Start value for "start", and for the realised / unrealised split under time-
        # weighting (TWR has no per-day capital of its own). An empty start leaves it undefined.
        denom = pd.Series(v0 if v0 > floor else np.nan, index=idx)
    scale = denom / 100.0
    out = {"contrib": None, "total": None, "invested": None, "scale": scale, "value": value,
           "floor": floor, "label": BASIS_LABELS.get(basis, basis), "basis": basis,
           "pnl_real": real.div(scale, axis=0) if real is not None else None,
           "pnl_unreal": unreal.div(scale, axis=0) if unreal is not None else None}
    if basis in ("start", "mwrr"):
        out["contrib"] = pnl.div(scale, axis=0)
        out["total"] = pnl.sum(axis=1) / scale
        out["total"].iloc[0] = 0.0
    if basis == "start":
        if not np.isfinite(denom.iloc[0]):
            out["label"] += f" (undefined: the window starts with under £{floor:,.0f} held)"
        elif flows.abs().sum() > 0:
            out["invested"] = flows.cumsum() / scale
    if basis == "mwrr" and rec is not None:
        exact = irr(value, flows)
        if np.isfinite(exact):
            out["label"] += f" · window {exact:+.2%} exact"
    return out


def _model_book(p, rets):
    # A model book's value path and leg P&L on a base of 100, from its weight-path attribution:
    # what _book_returns needs to show every basis for it too (they coincide: no flows).
    if p is None or p.kind == "transaction_history" or len(rets) == 0:
        return None
    if data.load_book_records(p) is not None:
        return None
    wf, shift = PF.weight_path(p, rets, _recorded(p))
    cols = [c for c in wf.columns if c in rets.columns]
    if not cols:
        return None
    res = ReturnAttribution(wf[cols], rets[cols], shift_weights=shift).run()
    return 100.0 + res.wealth_change, res.cum_col[cols]


def _trade_days(p, index, columns):
    # The (date, ticker) cells with a real fill, for pnl_split's "realise only on a real sale"
    # rule. None for a book without a ledger (a model book), whose weight changes ARE its trades.
    fills = data.load_fills(p)
    if fills.empty:
        return None
    return trade_day_mask(fills, pd.DatetimeIndex(index), list(columns))


def _build_chart(start, end, mode, group, units, series, _tv, _dv, compare, pf_name, cf, focus,
                 _lv, recorded_metric="return", hedge_under="off", hedge_budget=0.05,
                 hidden_tickers=None, pnl_hide=None, basis="start"):
    # `hidden_tickers`, not `hidden`: this function already uses `hidden` for the "← back"
    # button's display style below, and the two names once collided (the list was overwritten).
    if not start or not end:
        return no_update, no_update, no_update, no_update
    _CHART_WINDOW.update(start=pd.Timestamp(start), end=pd.Timestamp(end))
    cfg, tm = _theme_state()
    colours, units = _colours(cfg), units or "pct"
    p = _active_portfolio(pf_name, cf)
    prices, notional = _prices_for(p), data.DEMO_NOTIONAL
    if p and p.holdings_file and units == "usd":
        units = "pct"  # A saved model-$ preference must not relabel personal GBP as USD.
    # Holdings value in £ / $ is a recorded portfolio's own chart; every other chart (and a
    # model book) reads it as percent.
    value_units = units if units in ("value_gbp", "value_usd") and p and p.holdings_file else None
    if units in ("value_gbp", "value_usd"):
        units = "pct"
    rng = {"start": str(start), "end": str(end)}
    if focus:
        # Symbol focus: one instrument alone, with a way back to the view underneath.
        fig = focus_figure(prices, focus, tm, start, end, colours=colours, units=units,
                           notional=notional)
        full_name = data.instrument_names().get(focus, focus)
        fig.update_layout(title=f"{focus} — {full_name}")
        for trace in fig.data:
            if trace.name == focus:
                trace.name = f"{focus} — {full_name}"
        return fig, rng, f"{focus} — {full_name}", {"display": "inline-block"}
    hidden = {"display": "none"}
    p = _active_portfolio(pf_name, cf)
    if value_units:
        # The units selector's "Value £" / "Value $" (2026-12-07; replaces the separate
        # "Price return / Holdings value" switch): the holdings' market value, in pounds or in
        # dollars at each day's GBP/USD rate.
        # Split by theme or ticker since 2026-12-29 (user: "how much money is in this asset").
        summary = data.load_recorded_table(p, "portfolio_summary.csv")
        window = slice(pd.Timestamp(start), pd.Timestamp(end))
        visible = summary.loc[window, "Holdings value (GBP)"]
        # Older recorded folders may lack the per-ticker file; they still show the total line.
        by_ticker = data.load_recorded_table(p, "values_gbp.csv", numeric=False)
        by_ticker = (pd.DataFrame(index=visible.index) if by_ticker is None
                     else by_ticker.loc[window].reindex(visible.index).fillna(0.0))
        sign, label = "£", "GBP"
        if value_units == "value_usd":
            usd_per_gbp = data.load_gbpusd()
            if usd_per_gbp is not None:
                rate = usd_per_gbp.reindex(usd_per_gbp.index.union(visible.index)).sort_index().ffill()
                rate = rate.reindex(visible.index)
                visible, by_ticker = visible * rate, by_ticker.mul(rate, axis=0)
                sign, label = "$", "USD"
        # The console's own hover (one dark label per thing hovered) comes from chart._style.
        fig = holdings_value_figure(by_ticker, visible, tm, colours=colours, mode=mode or "stack",
                                    group=group or "theme", series=series or None,
                                    hidden=hidden_tickers or [], sign=sign, label=label)
        return fig, rng, f"{p.name} · holdings value ({label})", hidden
    rets = _window_rets(start, end, prices)
    compare = list(compare or [])
    if p is not None and p.kind == "transaction_history":
        # Execution history alone cannot supply weights: show the data gap, not a zero or
        # partial portfolio return. Benchmark lines remain available for inspection.
        # The user chose invested cash since January 2025 as the immediate scope. Benchmark
        # focus is still available separately; combining it with GBP cash would imply returns.
        fig = invested_cash_figure(data.load_invested_cash(p.history_file), start, end)
        return fig, rng, f"{p.name} · cash invested (GBP)", hidden
    # The book's own accounting (plan 10-07): realised / unrealised from its real fills and
    # money-weighted or gross returns from its flows. None for a model book.
    book = _book_returns(p, rets.index, basis, model=_model_book(p, rets))
    if p is None or mode == "compare":
        total = _book_total(p, rets) if p is not None else None
        if book is not None and book.get("total") is not None:
            total = book["total"]
        title = ("Comparison" if p is None else f"Comparison · {p.name}")
        fig = compare_figure(prices, compare, tm, start, end, colours=colours, units=units,
                             notional=notional, total=total,
                             total_label=f"{p.name} total" if p else "Book total")
        return _recorded_chart_note(fig, p), rng, title, hidden
    wf, shift = PF.weight_path(p, rets, _recorded(p))
    if book is not None and book.get("value") is not None and data.load_book_records(p) is not None:
        # TIME-WEIGHTED, EMPTY-BOOK FIX: no weight (so no return) on a day after the book was
        # worth less than the dust floor. Post-trade weights act on the NEXT bar's return, so
        # the day the value is read is the day whose weights are zeroed.
        empty = book["value"].reindex(wf.index).fillna(0.0) < book["floor"]
        wf = wf.mul((~empty).astype(float), axis=0)
    held = set(wf.columns)
    fig = sleeve_figure(prices, PF.start_weights(p, rets, _recorded(p)), tm, start, end,
                        colours=colours, mode=mode or "stack", group=group or "theme",
                        units=units, notional=notional,
                        # An emptied picker means "nothing chosen yet", not "draw nothing".
                        series=series or None, weights_frame=wf, shift_weights=shift,
                        # Instruments added from the list are drawn as LINES, never bands.
                        overlays=[t for t in compare if t not in held],
                        total_label=f"{p.name} total",
                        hedge=_hedge_band(hedge_under, hedge_budget, start, end),
                        # "synthetic" in the legend name itself, so the pricing caveat travels with
                        # the band into the pop-out window and any exported image.
                        hedge_label=f"{hedge_under} puts ({float(hedge_budget or 0.05):.0%}/yr, synthetic)",
                        # Tickers unticked in the watch list stay off the chart in either grouping.
                        hidden=hidden_tickers or [],
                        # Realised / unrealised parts switched off from the watch list's R / U.
                        pnl_hidden=pnl_hide,
                        # A book with a fills ledger realises only on its real sales, never on a
                        # weight that shrank because money went into another holding.
                        trade_days=_trade_days(p, rets.index, wf.columns),
                        # Its own P&L and money-weighted / gross returns (plan 10-07), when it
                        # has a ledger; the weight-path figures otherwise.
                        book_returns=book)
    title = (f"Realised / unrealised · {p.name} · {'solid realised, dashed unrealised' if (pnl_hide or {}).get('presentation') == 'lines' else 'solid realised, hatched unrealised'}"
             if mode == "pnl" else f"Return attribution · {p.name}") + (
        "  (counterfactual)" if cf else "")
    if hedge_under and hedge_under != "off":
        title += f" · hedged with {hedge_under} puts"
    if book is not None:
        title += " · " + book["label"]
    return _recorded_chart_note(fig, p), rng, title, hidden


# ---- Put hedge (10-05) ---------------------------------------------------------------------
# One run of the put programme per (underlying, budget), over the whole console history, kept for
# the life of the process: a run costs a few seconds, a window slice of it costs nothing.
_HEDGE_RUNS: dict = {}


def _hedge_band(under, budget, start, end):
    """The hedge band for this chart window, or None when the hedge is off or cannot be priced."""
    if not under or under == "off":
        return None
    budget = float(budget or 0.05)
    key = (under, budget)
    if key not in _HEDGE_RUNS:
        inputs = data.load_hedge_inputs()
        if inputs is None or under not in inputs[0] or under not in inputs[1]:
            return None
        spot, iv = inputs
        _HEDGE_RUNS[key] = H.run_overlay(spot[under], iv[under], under, budget,
                                         run_start=data.HEDGE_RUN_START)
    return H.hedge_band(_HEDGE_RUNS[key], start, end)


@dash.callback(Output("hedge-note", "children"), Input("hedge-under", "value"),
               Input("hedge-budget", "value"), Input("chart-range", "data"))
def _hedge_note(under, budget, rng):
    # The hedge's headline for the window: what it returned and what it cost, in % of the book.
    if not under or under == "off" or not rng:
        return ""
    band = _hedge_band(under, budget, rng["start"], rng["end"])
    if band is None:
        # None here means the inputs are missing, not that the hedge did nothing.
        return "no price / implied-vol history in data/processed/ for this underlying"
    if band.empty:
        return "no hedge data in this window"
    net, prem = float(band["pct"].iloc[-1]), float(band["premium"].iloc[-1])
    # The 13-04 pricing caveat sits next to the headline number it qualifies.
    return (f"net {net:+.2f}% of book · premium paid {prem:.2f}% · synthetic marks from IBKR ATM "
            f"implied vol: likely overstated in a vol spike")


# ---- Callbacks: watch list ----------------------------------------------------------------

def _wl_trigger(click, acts):
    """The watch-list click as the old pattern-id dict ({"type", "ticker"|"theme", "part"}), or
    None when the click is for another callback. One Store serves every row control."""
    if not click or click.get("act") not in acts:
        return None
    act = click["act"]
    trig = {"type": act, ("theme" if act.endswith("Theme") else "ticker"): click.get("key")}
    if click.get("part"):
        trig["part"] = click["part"]
    return trig


BENCH = "SPY"
BENCH_SERIES = f"{BENCH} (benchmark)"


def _shown_sets(tm, series, options, group, held=None, compare=(), mode="stack", hidden=()):
    """(tickers drawn, themes drawn, tickers that CAN be drawn) for the watch list's markers.

    The chart's series picker is the single source of truth for which of the BOOK's legs are
    drawn; the compare list says which other instruments are. An empty picker means "all", the
    same rule the chart uses.
    """
    compare = set(compare or [])
    if mode == "compare" or held is None:
        # Compare mode (or no book): exactly the compare list is on the chart.
        theme_of = dict(zip(tm["ticker"], tm["theme"]))
        return compare, {theme_of.get(t) for t in compare}, None
    shown = set(series or options or [])
    chartable = set(held) | {BENCH}
    theme_of = dict(zip(tm["ticker"], tm["theme"]))
    hidden = set(hidden or ())
    if (group or "theme") == "ticker":
        tickers = {t for t in shown if t in chartable and t not in hidden}
    else:
        tickers = {t for t in chartable if theme_of.get(t) in shown and t != BENCH
                   and t not in hidden}
    # A theme is ticked while any of its tickers is on the chart.
    themes = {theme_of.get(t) for t in tickers}
    if BENCH_SERIES in shown:
        tickers.add(BENCH)
        themes.add(theme_of.get(BENCH, "Benchmarks"))
    tickers |= compare
    themes |= {theme_of.get(t) for t in compare}
    return tickers, themes, chartable


@dash.callback(Output("chart-series", "value", allow_duplicate=True),
               Output("compare", "data", allow_duplicate=True),
               Output("hidden", "data", allow_duplicate=True),
               # The row's marker, a theme's marker, and the ⋮ menu's "On chart" chip.
               Input("wl-click", "data"),
               State("chart-series", "value"), State("chart-series", "options"),
               State("chart-group", "value"), State("chart-mode", "value"),
               State("compare", "data"), State("portfolio-name", "data"), State("cf", "data"),
               State("hidden", "data"), prevent_initial_call=True)
def _toggle_marker(click, series, options, group, mode, compare, pf_name, cf, hidden):
    # The ✓ / + marker beside a symbol (or a theme header) adds or removes it from the chart.
    # A leg of the attributed book, in Stacked or Lines mode, is shown or hidden through the
    # series picker; anything else is added to or removed from the COMPARE list, where it is
    # drawn as its own return line (never a band: an unheld instrument contributes nothing).
    # 2026-12-07: a held ticker's marker hides or shows THAT TICKER (the "hidden" list), in
    # either grouping. It used to toggle its whole theme in "By theme", which made it impossible
    # to untick one ticker of a theme. A theme's marker hides or shows all its held tickers.
    # SELECT ALL / DESELECT ALL (user, 2026-12-07): the two buttons on the "Portfolio overview"
    # row. "All" clears the hidden list and picks every series; "None" hides every leg of the
    # book, drops the benchmark and the comparison lines, and keeps only the book's total
    # line: an EMPTY picker means "draw everything", so it cannot be used for "nothing".
    if click and click.get("act") in ("allOn", "allOff", "allToggle"):
        opts = list(options or [])
        p = _active_portfolio(pf_name, cf)
        held = _book_tickers(p, *_chart_window()) if p else set()
        act = click["act"]
        if act == "allToggle":
            # The overview row's one tick box (2026-12-07): off when anything is on the chart
            # (a leg not hidden, the benchmark, a comparison line), else on. The same test the
            # box's own tick uses (any marked ticker or theme), in server terms.
            shown = set(series or opts)
            legs_on = any(o in shown for o in opts if o != BENCH_SERIES and not o.endswith("total"))
            anything = (bool(compare) or BENCH_SERIES in shown
                        or (legs_on and bool(set(held) - set(hidden or []))))
            act = "allOff" if anything else "allOn"
        if act == "allOn":
            return opts, no_update, []
        # Leg series are the themes or tickers; what is left (the total) is kept on.
        keep = [o for o in opts if o != BENCH_SERIES and o.endswith("total")] or opts[-1:]
        return keep, [], sorted(held)
    trig = _wl_trigger(click, ("cmp", "cmpTheme", "rowchart", "rowchartTheme", "pnlpart", "pnlpartTheme"))
    if trig is None:
        return no_update, no_update, no_update  # a click meant for another row control
    selecting_part = trig["type"] in ("pnlpart", "pnlpartTheme")
    if selecting_part and (mode != "pnl" or trig.get("part") not in
                           ("only-realised", "only-unrealised", "both")):
        return no_update, no_update, no_update
    _, tm = _theme_state()
    theme_of = dict(zip(tm["ticker"], tm["theme"]))
    p = _active_portfolio(pf_name, cf)
    held = _book_tickers(p, *_chart_window()) if p else set()
    attributing = p is not None and mode in ("stack", "lines", "pnl")
    hidden = list(hidden or [])
    tickers = ([trig["ticker"]] if trig["type"] in ("cmp", "rowchart", "pnlpart")
               else [t for t in tm["ticker"] if theme_of.get(t) == trig["theme"]])
    if selecting_part:
        tickers = [t for t in tickers if t in held]
    opts = list(options or [])
    shown = set(series or opts)
    compare = list(compare or [])
    by_ticker = (group or "theme") == "ticker"
    series_targets, cmp_targets, legs = set(), [], []
    for tk in tickers:
        if attributing and tk == BENCH:
            series_targets.add(BENCH_SERIES)
        elif attributing and tk in held:
            legs.append(tk)   # a leg of the book: hidden / shown by ticker
        else:
            cmp_targets.append(tk)
    series_targets &= set(opts)

    def leg_visible(tk):
        # On the chart = not unticked AND its series (its theme, or itself) still picked.
        return tk not in hidden and (tk if by_ticker else theme_of.get(tk)) in shown

    # One click flips the row: if ANY part of it is on the chart, take all of it off.
    on = (bool(shown & series_targets) or any(t in compare for t in cmp_targets)
          or any(leg_visible(t) for t in legs))
    # Choosing a P&L preset also reveals a hidden row, but never toggles a visible row off.
    if selecting_part:
        on = False
    if series_targets:
        shown = shown - series_targets if on else shown | series_targets
    if legs:
        if on:
            hidden += [t for t in legs if t not in hidden]
        else:
            hidden = [t for t in hidden if t not in legs]
            # Showing a leg also re-picks its series, else it would stay off for another reason.
            shown |= {(t if by_ticker else theme_of.get(t)) for t in legs} & set(opts)
    if on:
        compare = [t for t in compare if t not in cmp_targets]
    else:
        compare += [t for t in cmp_targets if t not in compare]
    new_series = [o for o in opts if o in shown] if (series_targets or legs) else no_update
    return new_series, compare, (hidden if legs else no_update)


@dash.callback(Output("wl-marks", "data"),
               Input("chart-series", "value"), Input("chart-series", "options"),
               Input("chart-group", "value"), Input("compare", "data"),
               Input("chart-mode", "value"), Input("portfolio-name", "data"), Input("cf", "data"),
               Input("lib-version", "data"), Input("hidden", "data"), Input("chart-range", "data"),
               Input("theme-version", "data"))
def _wl_marks(series, options, group, compare, mode, pf_name, cf, _lv, hidden, rng, _tv):
    # ============================================================================
    # WHICH WATCH-LIST TICKS ARE ON — a few dozen names, not a rebuilt list. Same rule as
    # before (_shown_sets over the FULL theme map and the chart window's book), so a tick
    # always says what the chart draws.
    # ============================================================================
    _, tm = _theme_state()
    p = _active_portfolio(pf_name, cf)
    window = (rng["start"], rng["end"]) if rng else _chart_window()
    book = _book_tickers(p, *window) if p is not None else set()
    tickers, themes, _ = _shown_sets(tm, series, options, group, held=book if p else None,
                                     compare=compare, mode=mode or "stack", hidden=hidden)
    return {"tickers": sorted(t for t in tickers if t), "themes": sorted(t for t in themes if t)}


dash.clientside_callback(ClientsideFunction("consoleSync", "applyMarks"),
                         Output("wl-marks-applied", "data"),
                         Input("wl-marks", "data"), Input("watchlist", "children"))


@dash.callback(Output("row-pop", "children"), Output("row-pop", "style"),
               Input("row-menu", "data"), Input("wl-marks", "data"), Input("pnl-hide", "data"),
               Input("trades-on", "data"), Input("chart-mode", "value"),
               Input("portfolio-name", "data"), Input("cf", "data"))
def _row_pop(menu, marks, pnl_hide, trades_on, mode, pf_name, cf):
    # ============================================================================
    # THE ⋮ MENU's CONTENT for the row it was opened on: On chart / Realised / Unrealised
    # (/ Trades, for a portfolio with recorded fills), each lit when shown.
    # ============================================================================
    if not menu:
        return [], {"display": "none"}
    from components.watchlist import row_menu as menu_row
    p = _active_portfolio(pf_name, cf)
    marks = marks or {"tickers": [], "themes": []}
    hide = pnl_hide or {"realised": [], "unrealised": []}
    has_fills = p is not None and not data.load_fills(p).empty
    # "*" lights every ticker's Trades switch (see _trades_set).
    trades_on = _trades_set(trades_on, p) if has_fills else set()
    key = menu["key"]
    if menu["kind"] == "ticker":
        members = [key]
        on = key in marks["tickers"]
        chart_id, part_base = {"type": "rowchart", "ticker": key}, {"type": "pnlpart", "ticker": key}
        trades = ({"type": "tradesrow", "ticker": key}, key in trades_on) if has_fills else None
    else:
        _, tm = _theme_state()
        book = _book_tickers(p, *_chart_window()) if p is not None else set()
        members = [t for t in tm.loc[tm["theme"] == key, "ticker"] if t in book] or [key]
        on = key in marks["themes"]
        chart_id = {"type": "rowchartTheme", "theme": key}
        part_base = {"type": "pnlpartTheme", "theme": key}
        trades = (({"type": "tradesTheme", "theme": key}, any(t in trades_on for t in members))
                  if has_fills else None)
    book = _book_tickers(p, *_chart_window()) if p is not None else set()
    row_mode = mode if any(t in book for t in members) else "compare"
    off_r = all(t in hide.get("realised", []) for t in members)
    off_u = all(t in hide.get("unrealised", []) for t in members)
    body = [html.Div([html.Span(key, className="row-pop-title"),
                      html.Button("✕", **{"data-act": "rowmenuClose", "data-key": key},
                                  className="row-pop-close", title="close")],
                     className="row-pop-head"),
            menu_row(chart_id, part_base, on, off_r, off_u, trades=trades,
                     mode=row_mode, presentation=hide.get("presentation", "stack"))]
    return body, {"display": "block"}


@dash.callback(Output("focus", "data"),
               Input("wl-click", "data"), Input("focus-back", "n_clicks"),
               prevent_initial_call=True)
def _focus(click, _back):
    # Clicking a symbol's NAME charts that instrument alone; "← back" returns to the view.
    if ctx.triggered_id == "focus-back":
        return None
    trig = _wl_trigger(click, ("focus",))
    return trig["ticker"] if trig else no_update


@dash.callback(Output("list-range", "data"), Output("list-preset", "value"),
               Output("match", "value"),
               Input("list-preset", "value"), Input("match", "value"),
               Input("chart-range", "data"), Input("data-version", "data"),
               State("list-range", "data"), State("chart-preset", "value"))
def _list_range(preset, match, chart_range, _dv, current, chart_preset):
    # THE ONLY PLACE the two periods meet. With "match" off, a chart change is ignored here,
    # which is what keeps the list still while the chart is re-periodised.
    trig = ctx.triggered_id
    matched = bool(match and "on" in match)
    if matched and trig == "list-preset" and preset:
        # Picking one of the list's own periods while matched is a request to UNLINK: the
        # list takes that period and the match tick clears, rather than ignoring the click.
        s, e = preset_range(preset, _STATE["data_end"], _STATE["prices"].index.min())
        return {"start": str(s.date()), "end": str(e.date())}, no_update, []
    if matched and chart_range:
        # While matched, the list's period buttons show the CHART's period: the same button if
        # the chart is on one the list also has, none if the chart window is custom (slider,
        # pickers) — never a stale button left lit from before the match.
        lit = chart_preset if chart_preset in LIST_PRESETS else None
        return chart_range, lit, no_update
    # `current` guards page load: Dash waits for the chart callback (which writes chart-range)
    # and then fires this one ONCE, reporting chart-range as the trigger. Ignoring that would
    # leave the list with no range at all, so an empty list always takes its own preset.
    if trig == "chart-range" and current:
        return no_update, no_update, no_update
    if trig == "match" and not preset:
        preset = "3M"  # unticking match with no button lit: fall back to the default period
    s, e = preset_range(preset or "3M", _STATE["data_end"], _STATE["prices"].index.min())
    return ({"start": str(s.date()), "end": str(e.date())},
            preset if trig == "match" else no_update, no_update)


@dash.callback(Output("watchlist", "children"), Output("list-period", "children"),
               Input("list-range", "data"), Input("col-settings", "data"),
               Input("theme-version", "data"), Input("data-version", "data"),
               Input("col-visible", "value"), Input("wl-sort", "data"),
               # What is ON THE CHART (series, grouping, compare, hidden, parts, trades, the open
               # ⋮ menu) is read as State, not Input (2026-12-07): rebuilding the 161-row list on
               # every tick click cost seconds in Dash's renderer. The ticks are set in the
               # browser from the small "wl-marks" Store instead (_wl_marks / applyMarks).
               Input("wl-filter", "value"), Input("chart-mode", "value"),
               Input("portfolio-name", "data"), Input("cf", "data"),
               Input("lib-version", "data"), Input("wl-held", "value"),
               Input("symbol-label-mode", "value"), Input("wl-collapsed", "data"),
               # Dash passes every Input before every State, so the States come last, in the
               # order the function below lists them.
               State("chart-series", "value"), State("chart-series", "options"),
               State("chart-group", "value"), State("compare", "data"),
               State("hidden", "data"), State("pnl-hide", "data"),
               State("row-menu", "data"), State("trades-on", "data"))
def _render_watchlist(rng, settings, _tv, _dv, visible, sort, query, mode, pf_name, cf, _lv,
                      held_only=None, name_mode="both", collapsed=False, series=None,
                      options=None, group=None, compare=None, hidden=None, pnl_hide=None,
                      row_menu=None, trades_on=None):
    if not rng:
        return no_update, no_update
    prices = _STATE["prices"]
    start, end = pd.Timestamp(rng["start"]), pd.Timestamp(rng["end"])
    cfg, tm = _theme_state()
    # Price columns for every mapped ticker; ones with no data become all-NaN columns, which the
    # metrics carry through as NaN and the formatter shows as "—".
    px = prices.reindex(columns=sorted(set(prices.columns) | set(tm["ticker"])))
    # The book is the ACTIVE VIEW's portfolio, valued from its weights on the window's first bar.
    p = _active_portfolio(pf_name, cf)
    # Keep the complete watch universe for every view, including saved portfolio symbols.
    # Cached personal closes fill missing watch symbols even when another book is selected.
    for saved in _library().values():
        if saved.prices_file:
            cached = _prices_for(saved)
            px = px.combine_first(cached)
    personal = p is not None and bool(p.holdings_file)
    if personal:
        # Use actual replayed units at the selected end, never $1M demo quantities. The
        # price-return chart and this GBP valuation share instruments but different measures.
        cached = _prices_for(p)
        px = cached.combine_first(px.drop(columns=cached.columns, errors="ignore"))
        quantities = data.load_recorded_table(p, "quantities.csv").loc[:end]
        values = data.load_recorded_table(p, "values_gbp.csv").loc[:end]
        met = M.book_metrics(px, {}, start, end)
        q = quantities.iloc[-1] if not quantities.empty else pd.Series(dtype=float)
        v = values.iloc[-1] if not values.empty else pd.Series(dtype=float)
        total = v.sum(min_count=1)
        met["weight"] = (v / total).reindex(met.index).fillna(0) if total > 0 else 0.0
        met["value"] = v.reindex(met.index).fillna(0)
        weights = met.loc[met.weight > 0, "weight"].to_dict()
        # Execution history alone did not establish opening cost basis while only 2025-26
        # exports existed, so P&L stayed unknown. With every export from the account's opening
        # (2022-24 added 2026-12-07) the rebuild replays every fill through Book at GBP average
        # cost (realised_gbp.csv / unrealised_gbp.csv): the columns show the CHANGE in each over
        # the list's window, so realised + unrealised is the P&L made inside the window.
        ov = {k: float("nan") for k in M.METRIC_COLUMNS}
        ov.update(weight=1.0 if total > 0 else 0.0, value=total)
        real = data.load_recorded_table(p, "realised_gbp.csv")
        unreal = data.load_recorded_table(p, "unrealised_gbp.csv")
        if real is not None and unreal is not None and not real.empty:
            def window_change(frame):
                # The book at the close before the window opens, to the close it ends on.
                before = frame.loc[:start - pd.Timedelta(days=1)]
                base = before.iloc[-1] if len(before) else frame.iloc[0] * 0
                return frame.loc[:end].iloc[-1] - base
            r_chg, u_chg = window_change(real), window_change(unreal)
            met["realised_pnl"] = r_chg.reindex(met.index)
            met["unrealised_pnl"] = u_chg.reindex(met.index)
            met["total_pnl"] = met["realised_pnl"].fillna(0) + met["unrealised_pnl"].fillna(0)
            ov.update(realised_pnl=float(r_chg.sum()), unrealised_pnl=float(u_chg.sum()),
                      total_pnl=float(r_chg.sum() + u_chg.sum()))
    else:
        weights = PF.start_weights(p, _window_rets(start, end), _recorded(p)) if p and p.kind != "transaction_history" else {}
        qty = data.demo_quantities(px, start, weights)
        met = M.book_metrics(px, qty, start, end)
        met["weight"] = met["weight"].fillna(0)
        if p is not None and p.kind != "transaction_history":
            _realised_columns(met, p, px, qty, start, end)
        ov = M.portfolio_overview(met)
        ov["max_drawdown"] = M.portfolio_drawdown(px, qty, start, end)
        ov["max_drawdown_usd"] = M.portfolio_drawdown(px, qty, start, end, usd=True)
    roll = M.theme_rollup(met, tm)
    # Each theme's held tickers BEFORE the row filters below: a theme's ⋮ menu acts on all of
    # them even when "Broker history only" hides some of its rows.
    # The ticks and ⋮ menus act on the CHART's book (every ticker with weight in the chart's
    # window, see _book_tickers), not on the list window's end weights.
    book = _book_tickers(p, *_chart_window()) if p is not None else set()
    theme_held = {th: [t for t in tm.loc[tm["theme"] == th, "ticker"] if t in book]
                  for th in tm["theme"].unique()}
    # What is ON THE CHART is decided from the full theme map: the row filters below only choose
    # which rows are listed. (Using the filtered map made every theme whose rows "Broker history
    # only" hides show as off the chart while its band was drawn.)
    tm_all = tm
    if held_only and "held" in held_only:
        tm = tm[tm.ticker.isin(met.index[met.weight > 0])]
    if held_only and "imported" in held_only:
        tm = tm[tm.ticker.isin(data.portfolio_tickers())]
    shown_t, shown_th, chartable = _shown_sets(tm_all, series, options, group,
                                               held=book if p else None,
                                               compare=compare, mode=mode or "stack",
                                               hidden=hidden)
    body = build_watchlist(met, roll, ov, tm, T.theme_order(cfg), _colours(cfg),
                           T.tradable_themes(cfg),
                           visible=visible if visible is not None else COLUMN_KEYS,
                           sort=sort, query=query or "",
                           units={**((settings or {}).get("units") or {}), "currency": "GBP" if personal else "USD"},
                           filters=(settings or {}).get("filters"),
                           shown_tickers=shown_t, shown_themes=shown_th, chartable=chartable,
                           names=data.instrument_names(), name_mode=name_mode or "both",
                           collapsed=bool(collapsed),
                           # R / U part buttons on the book's rows, in "Realised / unrealised" only.
                           # ⋮ row menus (On chart / Realised / Unrealised) on the book's rows,
                           # in every chart mode; the part chips switch the chart to "pnl".
                           pnl_parts=(pnl_hide or {"realised": [], "unrealised": []})
                           if p is not None else None,
                           # The ⋮ menu is one floating popover now (#row-pop), never inline.
                           held=book, row_menu=None, theme_held=theme_held,
                           # The ⋮ menus' Trades switch, for a portfolio with recorded fills.
                           trades_on=(_trades_set(trades_on, p) if not data.load_fills(p).empty
                                      else None) if p is not None else None,
                           # Row dots in the chart's per-ticker shades, so rows map onto bands.
                           shades=leg_shades(tm, _colours(cfg), weights))
    # No unit claim here any more: units are chosen per column, so the header cannot say one.
    period = f"{start:%d %b %Y} → {end:%d %b %Y}" + (" · values GBP; prices in cache currency" if personal else "")
    return body, period


def _realised_columns(met, p, px, qty, start, end):
    # ============================================================================
    # REALISED / UNREALISED COLUMNS FOR A MODEL BOOK (2026-12-07).
    # A model book has no broker fills, so book_metrics' Realised was always $0. Its own
    # rebalancing trades are implied by its weight path; console.pnl_split books them at average
    # cost, the same split the chart's "Realised / unrealised" mode draws. Written in $ on the
    # book's notional, in place of book_metrics' buy-and-hold mark-to-market, so the two P&L
    # columns, the theme roll-ups and the overview all describe the rebalanced book.
    # ============================================================================
    rets = _window_rets(start, end, px)
    wf, shift = PF.weight_path(p, rets, _recorded(p))
    cols = [c for c in wf.columns if c in px.columns and c in met.index]
    if not cols or rets.empty:
        return
    real, unreal = realised_unrealised(px[cols].loc[rets.index], wf[cols].reindex(rets.index),
                                       shift_weights=shift)
    # pnl_split works in percent points of the book's start (base 100): scale to dollars.
    scale = data.DEMO_NOTIONAL / 100.0
    met.loc[cols, "realised_pnl"] = real.iloc[-1] * scale
    met.loc[cols, "unrealised_pnl"] = unreal.iloc[-1] * scale
    pnl = met.loc[cols, "realised_pnl"] + met.loc[cols, "unrealised_pnl"]
    met.loc[cols, "total_pnl"] = pnl
    # The P&L return keeps book_metrics' denominator: the position's value at the window start.
    start_value = pd.Series({t: qty.get(t, 0.0) * met.at[t, "first_price"] for t in cols})
    met.loc[cols, "pnl_return"] = pnl / start_value.where(start_value != 0)


@dash.callback(Output("legend-on", "data"), Output("chart-legend-toggle", "children"),
               Input("chart-legend-toggle", "n_clicks"), State("legend-on", "data"))
def _legend_toggle(n, on):
    # The button flips the switch; on page load (n is None) it only labels itself to match.
    on = True if on is None else bool(on)
    if n:
        on = not on
    return on, ("Legend ▴" if on else "Legend ▾")


@dash.callback(Output("row-menu", "data"),
               Input("wl-click", "data"), State("row-menu", "data"), prevent_initial_call=True)
def _toggle_row_menu(click, current):
    # A row's ⋮ opens its menu under the row; the same ⋮ again (or another row's) closes it.
    trig = _wl_trigger(click, ("rowmenu", "rowmenuTheme", "rowmenuClose"))
    if trig is None:
        return no_update
    if trig["type"] == "rowmenuClose":
        return None
    want = ({"kind": "ticker", "key": trig["ticker"]} if trig["type"] == "rowmenu"
            else {"kind": "theme", "key": trig["theme"]})
    return None if current == want else want


@dash.callback(Output("trades-on", "data", allow_duplicate=True),
               Input("wl-click", "data"),
               State("trades-on", "data"), State("portfolio-name", "data"), State("cf", "data"),
               prevent_initial_call=True)
def _toggle_trades(click, on, pf_name, cf):
    # A row's Trades switch marks that ticker's fills on the chart; a theme's, all its book
    # tickers at once (one click flips the theme: any shown -> all off, else all on).
    trig = _wl_trigger(click, ("tradesrow", "tradesTheme"))
    if trig is None:
        return no_update
    p = _active_portfolio(pf_name, cf)
    # Under "Trades: all", switching one ticker off means "all but this one": "*" becomes the
    # explicit ticker list, and the flip below removes the one clicked.
    cash = {CASH_MARKS} & set(on or [])      # the cash switch is not a ticker: kept as it is
    on = _trades_set(on, p)
    if trig["type"] == "tradesrow":
        tickers = {trig["ticker"]}
    else:
        _, tm = _theme_state()
        book = _book_tickers(p, *_chart_window())
        tickers = set(tm.loc[tm["theme"] == trig["theme"], "ticker"]) & book
    on = on - tickers if on & tickers else on | tickers
    return sorted(on | cash)


def _trades_set(trades_on, p) -> set:
    # The trades-on store as a plain ticker set: "*" (ALL_TRADES) stands for every ticker with a
    # fill in the book's ledger, so the ⋮ menus and the watch list can light each one.
    on = set(trades_on or []) - {CASH_MARKS}
    if ALL_TRADES in on:
        on = (on - {ALL_TRADES}) | set(data.load_fills(p).get("symbol", pd.Series(dtype=str)))
    return on


@dash.callback(Output("trades-on", "data", allow_duplicate=True),
               Input("trades-all-btn", "n_clicks"), Input("trades-all-strat", "n_clicks"),
               State("trades-on", "data"), prevent_initial_call=True)
def _toggle_all_trades(_chart, _strat, on):
    # ============================================================================
    # "TRADES: ALL" (2026-12-07, user): one click marks every ticker's fills for the whole window,
    # from the chart's own controls or from the ⚙ panel, without opening any ⋮ menu. A second
    # click clears every trade marker (all, and any picked one by one), so the switch is also
    # the quick "off". Only tickers DRAWN on the chart get markers (_add_trade_markers).
    # ============================================================================
    on = set(on or [])
    return sorted(on & {CASH_MARKS}) if ALL_TRADES in on else sorted(on | {ALL_TRADES})


@dash.callback(Output("trades-on", "data", allow_duplicate=True),
               Input("cash-moves-btn", "n_clicks"), State("trades-on", "data"),
               prevent_initial_call=True)
def _toggle_cash_moves(_clicks, on):
    return sorted(set(on or []) ^ {CASH_MARKS})


@dash.callback(Output("cash-moves-btn", "children"), Output("cash-moves-btn", "className"),
               Input("trades-on", "data"))
def _cash_moves_label(on):
    lit = CASH_MARKS in set(on or [])
    return "Cash movements" + (" ✓" if lit else ""), "btn small" + (" on" if lit else "")


@dash.callback(Output("trades-all-btn", "children"), Output("trades-all-btn", "className"),
               Output("trades-all-strat", "children"), Output("trades-all-strat", "className"),
               Input("trades-on", "data"))
def _all_trades_label(on):
    # Both "Trades: all" buttons show the same state: lit while every trade is marked.
    lit = ALL_TRADES in set(on or [])
    label = "Trades: all ✓" if lit else "Trades: all"
    cls = "btn small" + (" on" if lit else "")
    return label, cls, label, cls


@dash.callback(Output("pnl-hide", "data"),
               Output("chart-mode", "value", allow_duplicate=True),
               Input("wl-click", "data"),
               State("pnl-hide", "data"), State("chart-mode", "value"),
               prevent_initial_call=True)
def _toggle_pnl_part(click, hide, mode):
    # The R / U buttons on a watch-list row switch that ticker's realised or unrealised band
    # off and on in the "Realised / unrealised" chart; on a theme row, all its tickers at once.
    trig = _wl_trigger(click, ("pnlpart", "pnlpartTheme"))
    if trig is None:
        return no_update, no_update   # a click meant for another row control
    # Ignore stale menu events after the left-hand mode has changed.
    if mode != "pnl":
        return no_update, no_update
    hide = dict(hide or {"realised": [], "unrealised": []})
    part = trig["part"]
    if part in ("stack", "lines"):
        hide["presentation"] = part
        return hide, no_update
    if trig["type"] == "pnlpart":
        tickers = [trig["ticker"]]
    else:
        _, tm = _theme_state()
        tickers = tm.loc[tm["theme"] == trig["theme"], "ticker"].tolist()
    if part in ("only-realised", "only-unrealised", "both"):
        for component in ("realised", "unrealised"):
            off = set(hide.get(component, []))
            hide[component] = sorted(off - set(tickers) if part in ("both", "only-" + component)
                                     else off | set(tickers))
        return hide, no_update
    off = set(hide.get(part, []))
    # One click flips the row: if any of its tickers still shows this part, switch all off.
    if any(t not in off for t in tickers):
        off |= set(tickers)
    else:
        off -= set(tickers)
    hide[part] = sorted(off)
    # The parts only exist in the "Realised / unrealised" chart: the mode guard above
    # ensures the click has a visible effect without changing the selected chart mode.
    return hide, no_update


@dash.callback(Output("wl-collapsed", "data"), Output("wl-collapse-btn", "children"),
               Input("wl-collapse-btn", "n_clicks"), State("wl-collapsed", "data"))
def _collapse_all(n, collapsed):
    # The button flips the state; on page load (n is None) it only labels itself to match.
    if n:
        collapsed = not collapsed
    return bool(collapsed), ("Expand all" if collapsed else "Collapse all")


@dash.callback(Output("symbol-label-settings", "style"), Input("colpop-col", "data"))
def _symbol_label_settings(col):
    return {"display": "block" if col == "symbol" else "none"}


@dash.callback(Output("wl-sort", "data"),
               Input({"type": "sort", "col": ALL}, "n_clicks"), State("wl-sort", "data"),
               prevent_initial_call=True)
def _sort(_clicks, current):
    # Same guard as the theme cells: a re-render recreates the headers with n_clicks=None.
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update
    col = ctx.triggered_id["col"]
    current = current or {}
    # Click cycle per column: descending (largest first, the usual question), ascending, off.
    if current.get("col") != col:
        return {"col": col, "dir": "desc"}
    if current.get("dir") == "desc":
        return {"col": col, "dir": "asc"}
    return {}


@dash.callback(Output("col-menu", "style"), Input("col-menu-btn", "n_clicks"),
               State("col-menu", "style"), prevent_initial_call=True)
def _toggle_col_menu(_n, style):
    shown = (style or {}).get("display") == "block"
    return {"display": "none" if shown else "block"}


# ---- Callbacks: per-column ⋮ menu ---------------------------------------------------------

_POP_CLOSERS = ("colpop-close", "colpop-apply", "colpop-clear", "colpop-hide",
                "colpop-asc", "colpop-desc", "colpop-nosort")


@dash.callback(Output("col-pop", "className"), Output("colpop-col", "data"),
               Output("colpop-title", "children"), Output("colpop-min", "value"),
               Output("colpop-max", "value"), Output("colpop-text", "value"),
               Output("colpop-numeric", "style"), Output("colpop-textwrap", "style"),
               Output("colpop-unitswrap", "style"), Output("colpop-units", "options"),
               Output("colpop-units", "value"), Output("colpop-hint", "children"),
               Input({"type": "colmenu", "col": ALL}, "n_clicks"),
               *[Input(i, "n_clicks") for i in _POP_CLOSERS],
               State("col-settings", "data"), prevent_initial_call=True)
def _open_colpop(*args):
    settings = args[-1] or {}
    nothing = (no_update,) * 11
    trig = ctx.triggered_id
    if trig in _POP_CLOSERS:
        return ("popover colpop",) + nothing
    # A re-render recreates every ⋮ with n_clicks=None; only a truthy value is a click.
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return (no_update,) * 12
    col = trig["col"]
    f = (settings.get("filters") or {}).get(col, {})
    is_text = col in TEXT_COLUMNS or col == "symbol"
    choices = UNIT_CHOICES.get(col, [])
    unit = (settings.get("units") or {}).get(col, choices[0][0] if choices else None)
    # The hint says what a bound MEANS for this column right now, so "5" is unambiguous.
    hint = ("in %" if col in PCT_COLUMNS or unit == "pct"
            else "in $" if col in ("realised_pnl", "unrealised_pnl", "value") else "in price")
    show, hide = {"display": "flex"}, {"display": "none"}
    return ("popover colpop open", col, LABELS[col], f.get("min"), f.get("max"), f.get("text"),
            hide if is_text else show, show if is_text else hide,
            {"display": "block"} if choices else hide,
            [{"label": lbl, "value": v} for v, lbl in choices], unit, hint)


# Position the menu under the ⋮ that opened it. Client-side, because only the browser knows
# where that button is on screen; see assets/console_cols.js.
dash.clientside_callback(
    ClientsideFunction(namespace="console", function_name="placeColPop"),
    Output("col-pop", "style"),
    Input({"type": "colmenu", "col": ALL}, "n_clicks"),
    prevent_initial_call=True,
)


@dash.callback(Output("col-settings", "data"), Output("col-visible", "value", allow_duplicate=True),
               Input("colpop-apply", "n_clicks"), Input("colpop-clear", "n_clicks"),
               Input("colpop-hide", "n_clicks"), Input("colpop-units", "value"),
               State("colpop-col", "data"), State("colpop-min", "value"),
               State("colpop-max", "value"), State("colpop-text", "value"),
               State("col-settings", "data"), State("col-visible", "value"),
               prevent_initial_call=True)
def _colpop_action(_a, _c, _h, unit, col, lo, hi, text, settings, visible):
    if not col:
        return no_update, no_update
    settings = {"units": dict((settings or {}).get("units") or {}),
                "filters": dict((settings or {}).get("filters") or {})}
    trig = ctx.triggered_id
    if trig == "colpop-apply":
        settings["filters"][col] = {"min": lo, "max": hi, "text": text}
    elif trig == "colpop-clear":
        settings["filters"].pop(col, None)
    elif trig == "colpop-hide":
        if col == "symbol":
            return no_update, no_update  # the symbol column is the row's identity; never hidden
        return no_update, [k for k in (visible or COLUMN_KEYS) if k != col]
    elif trig == "colpop-units":
        if unit is None or settings["units"].get(col, (UNIT_CHOICES.get(col) or [[None]])[0][0]) == unit:
            return no_update, no_update  # the menu opening set the radio; not a change
        settings["units"][col] = unit
        # Bounds were typed in the OLD unit and mean nothing in the new one, so they go.
        settings["filters"].pop(col, None)
    return settings, no_update


@dash.callback(Output("wl-sort", "data", allow_duplicate=True),
               Input("colpop-asc", "n_clicks"), Input("colpop-desc", "n_clicks"),
               Input("colpop-nosort", "n_clicks"), State("colpop-col", "data"),
               prevent_initial_call=True)
def _colpop_sort(_a, _d, _n, col):
    if not col:
        return no_update
    trig = ctx.triggered_id
    return {} if trig == "colpop-nosort" else {"col": col, "dir": "asc" if trig == "colpop-asc" else "desc"}


# ---- Callbacks: theme colours -------------------------------------------------------------

@dash.callback(Output("colour-pop", "style"),
               Input("colour-btn", "n_clicks"), Input("colour-close", "n_clicks"),
               Input("colour-apply", "n_clicks"), State("colour-pop", "style"),
               prevent_initial_call=True)
def _toggle_colours(_o, _c, _a, style):
    if ctx.triggered_id == "colour-btn":
        shown = (style or {}).get("display") == "block"
        return {"display": "none" if shown else "block"}
    return {"display": "none"}


@dash.callback(Output("theme-version", "data", allow_duplicate=True),
               Output({"type": "theme-colour", "theme": ALL}, "value"),
               Input("colour-apply", "n_clicks"), Input("colour-reset", "n_clicks"),
               State({"type": "theme-colour", "theme": ALL}, "value"),
               State({"type": "theme-colour", "theme": ALL}, "id"),
               State("theme-version", "data"), prevent_initial_call=True)
def _apply_colours(_a, _r, values, ids, version):
    cfg = config.THEMES
    if ctx.triggered_id == "colour-reset":
        data.save_theme_overrides(colours={})
        base = T.theme_colours(cfg)
        return (version or 0) + 1, [base.get(i["theme"], "#888888") for i in ids]
    base = T.theme_colours(cfg)
    # Store only the colours that DIFFER from themes.yaml, so a later edit to the file still
    # shows through for every theme the user has not touched.
    chosen = {i["theme"]: v.lower() for i, v in zip(ids, values)
              if T.is_hex_colour(v) and v.lower() != base.get(i["theme"], "").lower()}
    data.save_theme_overrides(colours=chosen)
    # A wildcard (ALL) output needs a LIST, one entry per matched component — a bare no_update
    # is rejected — so leave each picker as it is, one by one.
    return (version or 0) + 1, [no_update] * len(ids)


# ---- Callbacks: re-theming ----------------------------------------------------------------

@dash.callback(Output("retheme-pop", "style"), Output("retheme-ticker", "data"),
               Output("retheme-theme", "value"), Output("retheme-title", "children"),
               Input("wl-click", "data"),
               Input("retheme-cancel", "n_clicks"), Input("retheme-apply", "n_clicks"),
               prevent_initial_call=True)
def _open_menu(click, _cancel, _apply):
    if ctx.triggered_id in ("retheme-cancel", "retheme-apply"):
        return {"display": "none"}, no_update, no_update, no_update
    # A theme cell's click arrives through the shared watch-list click Store.
    trig = _wl_trigger(click, ("theme-cell",))
    if trig is None:
        return no_update, no_update, no_update, no_update
    tk = trig["ticker"]
    _, tm = _theme_state()
    current = tm.set_index("ticker").at[tk, "theme"] if tk in set(tm["ticker"]) else T.UNCLASSIFIED
    return {"display": "block"}, tk, current, f"Re-theme {tk}"


@dash.callback(Output("retheme-sub", "options"), Output("retheme-sub", "value"),
               Input("retheme-theme", "value"))
def _sub_options(theme):
    return T.sub_themes(config.THEMES).get(theme, []), None


@dash.callback(Output("theme-version", "data"),
               Input("retheme-apply", "n_clicks"), Input("theme-drop", "data"),
               State("retheme-ticker", "data"), State("retheme-theme", "value"),
               State("retheme-sub", "value"), State("theme-version", "data"),
               prevent_initial_call=True)
def _apply_theme(_n, drop, tk, theme, sub, version):
    # Both edit paths land here so there is exactly one writer of theme_overrides.yaml.
    if ctx.triggered_id == "theme-drop":
        if not drop:
            return no_update
        tk, theme, sub = drop.get("ticker"), drop.get("theme"), ""
    if not tk or not theme:
        return no_update
    _, tm = _theme_state()
    cur = tm.set_index("ticker")
    if tk in cur.index and cur.at[tk, "theme"] == theme and not sub:
        # Dropped back onto its own group: nothing to write.
        return no_update
    data.save_theme_overrides(T.apply_override(data.load_theme_overrides(), tk, theme, sub or ""))
    return (version or 0) + 1


# ---- Callbacks: refresh -------------------------------------------------------------------

@dash.callback(Output("refresh-pop", "style"),
               Input("refresh", "n_clicks"), Input("refresh-close", "n_clicks"),
               Input("refresh-go", "n_clicks"), State("refresh-pop", "style"),
               prevent_initial_call=True)
def _toggle_refresh(_o, _c, _g, style):
    if ctx.triggered_id == "refresh":
        shown = (style or {}).get("display") == "block"
        return {"display": "none" if shown else "block"}
    return {"display": "none"}


@dash.callback(Output("refresh-tws", "children"), Output("refresh-tws", "className"),
               Input("refresh", "n_clicks"), prevent_initial_call=True)
def _tws_flag(_n):
    # Is TWS open? Checked each time the Refresh menu opens (a one-second socket check), so
    # the flag beside IBKR says before the pull whether IBKR can answer (user, 2026-12-19).
    if data.tws_reachable():
        return "● TWS connected", "refresh-tws ok"
    return "○ no TWS connection: Yahoo only", "refresh-tws off"


@dash.callback(Output("data-version", "data"), Output("source-badge", "children"),
               Input("refresh-go", "n_clicks"), State("refresh-start", "date"),
               State("refresh-end", "date"), State("refresh-src", "value"),
               State("data-version", "data"), prevent_initial_call=True)
def _refresh(_n, start, end, sources, version):
    _, tm = _theme_state()
    symbols = set(tm["ticker"]) | set(data.demo_weights()) | {"SPY"}
    d0, d1 = _refresh_default()
    # The ticked sources: IBKR first, Yahoo filling only what IBKR lacks (console_data).
    ok, msg = data.refresh_prices(symbols, start or d0, end or d1, sources=sources or [])
    if not ok:
        # Keep the old data and say why, rather than blanking the page.
        return no_update, _badge_text(msg)
    _load()
    return (version or 0) + 1, _badge_text(msg)


# ---- Callbacks: ⊕ compare / add symbol ----------------------------------------------------

@dash.callback(Output("add-cmp-pop", "style"), Output("add-cmp-dd", "options"),
               Input("add-cmp-btn", "n_clicks"), Input("add-cmp-close", "n_clicks"),
               Input("add-cmp-go", "n_clicks"), State("add-cmp-pop", "style"),
               prevent_initial_call=True)
def _toggle_add_cmp(_o, _c, _g, style):
    if ctx.triggered_id == "add-cmp-btn" and (style or {}).get("display") != "block":
        return {"display": "block"}, _all_tickers()
    return {"display": "none"}, no_update


@dash.callback(Output("compare", "data", allow_duplicate=True), Output("add-cmp-dd", "value"),
               Input("add-cmp-go", "n_clicks"), State("add-cmp-dd", "value"),
               State("compare", "data"), prevent_initial_call=True)
def _add_cmp(_n, picked, compare):
    compare = list(compare or [])
    compare += [t for t in (picked or []) if t not in compare]
    return compare, []


# ---- Callbacks: views ---------------------------------------------------------------------

def _snapshot(name, pf_name, mode, group, units, series, compare, preset, start, end,
              hedge=None, hedge_budget=0.05, hidden=None):
    """The live chart as a View (what Save writes, and what "modified" compares against)."""
    rng = preset if preset else {"start": str(start), "end": str(end)}
    return V.View(name, portfolio=pf_name, mode=mode, group=group, units=units,
                  series=series, compare=list(compare or []), range=rng,
                  # The hedge selector's "off" is stored as None, the View's "no hedge".
                  hedge=None if not hedge or hedge == "off" else hedge,
                  hedge_budget=float(hedge_budget or 0.05), hidden=list(hidden or []))


def _unique(name, taken):
    base, n, out = name, 2, name
    while out in taken:
        out, n = f"{base} ({n})", n + 1
    return out


@dash.callback(Output("view-pop", "style"), Output("view-new-pf", "options"),
               Output("view-new-eq-tickers", "options"),
               Input("view-btn", "n_clicks"), Input("view-name", "data"),
               State("view-pop", "style"), prevent_initial_call=True)
def _toggle_view_menu(_n, _vn, style):
    if ctx.triggered_id == "view-btn" and (style or {}).get("display") != "block":
        lib = _library()
        opts = [{"label": f"{n}  ({'built-in' if p.builtin else 'mine'})", "value": n}
                for n, p in lib.items()]
        return {"display": "block"}, opts, _all_tickers()
    return {"display": "none"}, no_update, no_update


@dash.callback(Output("view-open-list", "children"), Output("view-btn", "children"),
               Output("view-save", "disabled"), Output("view-rename", "disabled"),
               Output("view-delete", "disabled"), Output("popout-snapshot", "children"),
               Input("view-name", "data"), Input("views-version", "data"),
               Input("portfolio-name", "data"), Input("chart-mode", "value"),
               Input("chart-group", "value"), Input("chart-units", "value"),
               Input("chart-series", "value"), Input("compare", "data"),
               Input("chart-preset", "value"), Input("chart-start", "date"),
               Input("chart-end", "date"), Input("hedge-under", "value"),
               Input("hedge-budget", "value"), Input("hidden", "data"),
               Input("pnl-hide", "data"), Input("trades-on", "data"))
def _view_menu_state(vn, _vv, pf_name, mode, group, units, series, compare, preset, start, end,
                     hedge, hedge_budget, hidden, pnl_hide=None, trades_on=None):
    name = (vn or {}).get("name", V.DEFAULT_NAME)
    views = {v.name: v for v in data.load_views()}
    saved = views.get(name, V.DEFAULT_VIEW)
    live = _snapshot(name, pf_name, mode, group, units,
                     # Series equal to "all" are stored as None, so they compare equal.
                     series if saved.series is not None else None, compare, preset, start, end,
                     hedge, hedge_budget, hidden)
    dirty = V.is_modified(saved, live)
    # Every built-in view (the default and the three hedge views) is protected alike.
    is_default = V.is_builtin(name)
    # Keyed by POSITION, not by name: a view name may hold non-ASCII text (the default's "—"),
    # and Dash drops the click value of a pattern id containing it — measured, n_clicks arrived
    # as None. _view_action maps the position back to the name from the same ordered list.
    # Built-in views are labelled as such, the same way the portfolio pickers label built-ins.
    items = [html.Button(("✓ " if n == name else "   ") + n
                         + ("  (built-in)" if V.is_builtin(n) else ""),
                         id={"type": "openview", "i": i},
                         className="menu-item") for i, n in enumerate(views)]
    label = [name, html.Span(" ●", className="dirty", title="unsaved changes") if dirty else "",
             " ▾"]
    # The pop-out's starting state: the live chart with its ACTUAL series (not the "all = None"
    # form used for the modified check), so the window draws exactly what is on screen.
    snap = _snapshot(name, pf_name, mode, group, units, series, compare, preset, start, end,
                     hedge, hedge_budget, hidden)
    # The R / U state rides along outside the View fields (views do not save it); from_dict
    # ignores the extra key, so a pop-out still opens from this same JSON.
    live_state = {**V.to_dict(snap), "pnl_hide": pnl_hide or {"realised": [], "unrealised": []},
                  "trades_on": sorted(trades_on or [])}
    return items, label, is_default, is_default, is_default, json.dumps(live_state, sort_keys=True)


@dash.callback(Output("views-version", "data"), Output("view-name", "data"),
               Output("view-msg", "children"), Output("lib-version", "data", allow_duplicate=True),
               Input("view-save", "n_clicks"), Input("view-saveas", "n_clicks"),
               Input("view-rename", "n_clicks"), Input("view-delete", "n_clicks"),
               Input("view-new-scratch", "n_clicks"), Input("view-new-frompf", "n_clicks"),
               Input("view-new-eq", "n_clicks"),
               Input({"type": "openview", "i": ALL}, "n_clicks"),
               State("view-name", "data"), State("views-version", "data"),
               State("portfolio-name", "data"), State("chart-mode", "value"),
               State("chart-group", "value"), State("chart-units", "value"),
               State("chart-series", "value"), State("compare", "data"),
               State("chart-preset", "value"), State("chart-start", "date"),
               State("chart-end", "date"), State("view-saveas-name", "value"),
               State("view-rename-name", "value"), State("view-new-pf", "value"),
               State("view-new-eq-tickers", "value"), State("view-new-eq-name", "value"),
               State("lib-version", "data"), State("hedge-under", "value"),
               State("hedge-budget", "value"), State("hidden", "data"),
               prevent_initial_call=True)
def _view_action(*args):
    (vn, vv, pf_name, mode, group, units, series, compare, preset, start, end,
     saveas, rename, new_pf, eq_tickers, eq_name, lv, hedge, hedge_budget, hidden) = args[8:]
    trig = ctx.triggered_id
    if isinstance(trig, dict) and not (ctx.triggered and ctx.triggered[0]["value"]):
        return no_update, no_update, no_update, no_update  # menu re-render, not a click
    name = (vn or {}).get("name", V.DEFAULT_NAME)
    views = data.load_views()
    names = [v.name for v in views]
    ts = (vn or {}).get("ts", 0) + 1
    bump = (vv or 0) + 1

    def opened(n):
        return {"name": n, "ts": ts}

    if isinstance(trig, dict) and trig.get("type") == "openview":
        # Opening a view (even the current one) re-applies it, discarding unsaved edits.
        idx = trig["i"]
        if not 0 <= idx < len(names):
            return no_update, no_update, no_update, no_update
        return no_update, opened(names[idx]), "", no_update
    snap = _snapshot(name, pf_name, mode, group, units, series, compare, preset, start, end,
                     hedge, hedge_budget, hidden)
    if trig == "view-save":
        if V.is_builtin(name):
            return no_update, no_update, "Built-in views are protected: use Save as.", no_update
        views = [snap if v.name == name else v for v in views]
        data.save_views(views)
        return bump, no_update, f"Saved “{name}”.", no_update
    if trig == "view-saveas":
        new = (saveas or "").strip()
        if not new:
            return no_update, no_update, "Type a name to save as.", no_update
        new = _unique(new, names)
        snap.name = new
        data.save_views(views + [snap])
        return bump, opened(new), f"Saved as “{new}”.", no_update
    if trig == "view-rename":
        new = (rename or "").strip()
        if V.is_builtin(name) or not new:
            return no_update, no_update, "Nothing to rename.", no_update
        new = _unique(new, [n for n in names if n != name])
        for v in views:
            if v.name == name:
                v.name = new
        data.save_views(views)
        return bump, opened(new), f"Renamed to “{new}”.", no_update
    if trig == "view-delete":
        if V.is_builtin(name):
            return no_update, no_update, "Built-in views cannot be deleted.", no_update
        data.save_views([v for v in views if v.name != name])
        return bump, opened(V.DEFAULT_NAME), f"Deleted “{name}”.", no_update
    if trig == "view-new-scratch":
        # A blank comparison: no book, nothing compared yet — add symbols with ⊕ or the list.
        new = _unique("Untitled", names)
        data.save_views(views + [V.View(new, portfolio=None, mode="compare", compare=[])])
        return bump, opened(new), f"Created “{new}”.", no_update
    if trig == "view-new-frompf":
        if not new_pf:
            return no_update, no_update, "Pick a portfolio first.", no_update
        new = _unique(new_pf, names)
        data.save_views(views + [V.View(new, portfolio=new_pf)])
        return bump, opened(new), f"Created “{new}”.", no_update
    if trig == "view-new-eq":
        nm = (eq_name or "").strip()
        if not nm or not eq_tickers:
            return no_update, no_update, "Pick instruments and a name.", no_update
        lib = _library()
        if nm in lib:
            return no_update, no_update, f"A portfolio called “{nm}” already exists.", no_update
        data.save_user_portfolio(PF.equal_weight(nm, eq_tickers))
        new = _unique(nm, names)
        data.save_views(views + [V.View(new, portfolio=nm)])
        return bump, opened(new), f"Created portfolio and view “{nm}”.", (lv or 0) + 1
    return no_update, no_update, no_update, no_update


@dash.callback(Output("portfolio-name", "data"), Output("chart-mode", "value"),
               Output("chart-group", "value"), Output("chart-units", "value"),
               Output("compare", "data"), Output("pending-series", "data", allow_duplicate=True),
               Output("chart-preset", "value", allow_duplicate=True),
               Output("chart-start", "date", allow_duplicate=True),
               Output("chart-end", "date", allow_duplicate=True),
               Output("cf", "data"), Output("focus", "data", allow_duplicate=True),
               Output("hedge-under", "value"), Output("hedge-budget", "value"),
               Output("hidden", "data"),
               Input("view-name", "data"), prevent_initial_call=True)
def _load_view(vn):
    # Opening a view writes every chart control in one go. A counterfactual or a symbol focus
    # belongs to no view, so both are cleared.
    if (vn or {}).get("sync"):
        # Set by _apply_sync: the other window's live state has already been applied control by
        # control; reloading the SAVED view here would throw that state away.
        return (no_update,) * 14
    name = (vn or {}).get("name", V.DEFAULT_NAME)
    v = {x.name: x for x in data.load_views()}.get(name, V.DEFAULT_VIEW)
    if isinstance(v.range, dict):
        preset, s0, e0 = None, v.range.get("start"), v.range.get("end")
    else:
        preset, s0, e0 = v.range or "3M", no_update, no_update
    # The view's hedge (10-05) goes back into the selector; no hedge is the selector's "off".
    return (v.portfolio, v.mode, v.group, v.units, list(v.compare),
            (v.series if v.series is not None else None), preset, s0, e0, None, None,
            v.hedge or "off", v.hedge_budget, list(v.hidden))


# ---- Callbacks: live link between the dashboard and the pop-out window (2026-12-07) ----------
# Writer and reader run in the browser (console_sync.js): the writer copies this window's live
# state into the shared "sync" Store; the reader passes another window's state to _apply_sync.
dash.clientside_callback(ClientsideFunction("consoleSync", "write"),
                         Output("sync", "data"), Input("popout-snapshot", "children"))
dash.clientside_callback(ClientsideFunction("consoleSync", "read"),
                         Output("sync-apply", "data"), Input("sync", "data"))


@dash.callback(Output("portfolio-name", "data", allow_duplicate=True),
               Output("chart-mode", "value", allow_duplicate=True),
               Output("chart-group", "value", allow_duplicate=True),
               Output("chart-units", "value", allow_duplicate=True),
               Output("compare", "data", allow_duplicate=True),
               Output("pending-series", "data", allow_duplicate=True),
               Output("chart-preset", "value", allow_duplicate=True),
               Output("chart-start", "date", allow_duplicate=True),
               Output("chart-end", "date", allow_duplicate=True),
               Output("hedge-under", "value", allow_duplicate=True),
               Output("hedge-budget", "value", allow_duplicate=True),
               Output("hidden", "data", allow_duplicate=True),
               Output("pnl-hide", "data", allow_duplicate=True),
               Output("view-name", "data", allow_duplicate=True),
               Output("trades-on", "data", allow_duplicate=True),
               Input("sync-apply", "data"), State("view-name", "data"),
               prevent_initial_call=True)
def _apply_sync(state_json, vn):
    # ============================================================================
    # APPLY THE OTHER WINDOW'S LIVE STATE to every chart control of this window, in one go.
    # Fired by console_sync.js's reader when the other window wrote a state that differs from
    # this one's. The view name is set with a "sync" flag so _load_view does not reload the saved
    # view on top of it; the series go through pending-series, as when a view opens.
    # ============================================================================
    if not state_json:
        return (no_update,) * 15
    raw = json.loads(state_json)
    v = V.from_dict(raw)
    if isinstance(v.range, dict):
        preset, s0, e0 = None, v.range.get("start"), v.range.get("end")
    else:
        preset, s0, e0 = v.range or "3M", no_update, no_update
    ts = (vn or {}).get("ts", 0) + 1
    return (v.portfolio, v.mode, v.group, v.units, list(v.compare),
            (v.series if v.series is not None else None), preset, s0, e0,
            v.hedge or "off", v.hedge_budget, list(v.hidden),
            raw.get("pnl_hide") or {"realised": [], "unrealised": []},
            {"name": v.name, "ts": ts, "sync": True}, raw.get("trades_on") or [])


# ---- Callbacks: ⚙ strategy settings (10-02.2) ---------------------------------------------

@dash.callback(Output("strat-pop", "style"), Output("pf-select", "options"),
               Output("pf-select", "value"),
               Input("settings-btn", "n_clicks"), Input("strat-close", "n_clicks"),
               State("strat-pop", "style"), State("portfolio-name", "data"),
               prevent_initial_call=True)
def _toggle_strategy(_o, _c, style, pf_name):
    if ctx.triggered_id == "settings-btn" and (style or {}).get("display") != "block":
        lib = _library()
        opts = [{"label": f"{n}  ({'built-in' if p.builtin else 'mine'})", "value": n}
                for n, p in lib.items()]
        return {"display": "block"}, opts, pf_name
    return {"display": "none"}, no_update, no_update


@dash.callback(Output("chart-more-pop", "style"),
               Input("chart-more-btn", "n_clicks"), Input("chart-more-close", "n_clicks"),
               State("chart-more-pop", "style"), prevent_initial_call=True)
def _toggle_more(_o, _c, style):
    # "More ▾" opens or closes the plot-settings menu; its ✕ closes it. Same pattern as the ⚙
    # panel: the button flips the menu, the close button only ever hides it.
    if ctx.triggered_id == "chart-more-btn" and (style or {}).get("display") != "block":
        return {"display": "block"}
    return {"display": "none"}


@dash.callback(Output("portfolio-name", "data", allow_duplicate=True),
               Output("cf", "data", allow_duplicate=True),
               Input("pf-select", "value"), State("portfolio-name", "data"),
               prevent_initial_call=True)
def _select_portfolio(value, current):
    # Switching portfolio from the settings panel re-points the current view (unsaved until Save).
    if not value or value == current:
        return no_update, no_update
    return value, None


@dash.callback(Output("strat-body", "children"), Output("strat-save-row", "style"),
               Input("portfolio-name", "data"), Input("cf", "data"),
               Input("lib-version", "data"))
def _strategy_body(pf_name, cf, _lv):
    """What the strategy IS, and — for a simple one — its editable weights and rule."""
    lib = _library()
    base = lib.get(pf_name) if pf_name else None
    if base is None:
        return html.P("No portfolio on this view: it is a pure comparison. Pick one above.",
                      className="muted"), {"display": "none"}
    if base.kind == "transaction_history":
        return html.Div([html.P(base.describe()), html.P(base.history_file)]), {"display": "none"}
    if not base.simple:
        # A recorded weight path is a record, not a rule: nothing to re-run.
        return html.Div([
            html.P(base.describe()),
            html.P("Read-only: this portfolio is a recorded weight path, not a rule, so there are "
                   "no parameters to change.", className="muted"),
        ]), {"display": "none"}
    p = _active_portfolio(pf_name, cf)
    rows = [html.Div([
        html.Span(t, className="strat-tk"),
        dcc.Input(id={"type": "strat-w", "ticker": t}, type="number", value=round(w, 4),
                  step=0.01, className="filter num-in"),
        html.Button("✕", id={"type": "strat-del", "ticker": t}, className="btn mini",
                    title="remove from the strategy"),
    ], className="strat-row") for t, w in p.targets.items()]
    gross = sum(p.targets.values())
    return html.Div([
        html.P(p.describe() + ("  — unsaved counterfactual" if cf else "")),
        dcc.RadioItems([{"label": lbl, "value": k if k is not None else "none"}
                        for k, lbl in PF.REBALANCE_CHOICES],
                       p.rebalance if p.rebalance is not None else "none", id="strat-rb",
                       className="seg", inline=True),
        html.Div(rows, className="strat-table"),
        html.Div(f"gross {gross:.0%}", className="muted"),
        html.Div([dcc.Dropdown(_all_tickers(), id="strat-add-tk", placeholder="add instrument…",
                               className="dd"),
                  html.Button("Add", id="strat-add", className="btn")], className="row left"),
    ]), {"display": "flex"}


def _table(values, ids):
    """The weight table as {ticker: weight}, skipping cleared cells."""
    return {i["ticker"]: float(v) for i, v in zip(ids, values) if v not in (None, "")}


@dash.callback(Output("cf", "data", allow_duplicate=True),
               Input("strat-run", "n_clicks"), Input("strat-reset", "n_clicks"),
               Input({"type": "strat-del", "ticker": ALL}, "n_clicks"),
               Input("strat-add", "n_clicks"),
               State({"type": "strat-w", "ticker": ALL}, "value"),
               State({"type": "strat-w", "ticker": ALL}, "id"),
               State("strat-rb", "value"), State("strat-add-tk", "value"),
               prevent_initial_call=True)
def _strategy_action(_run, _reset, _dels, _add, values, ids, rb, add_tk):
    # Run, add and remove all produce a COUNTERFACTUAL: the saved portfolio never changes here.
    trig = ctx.triggered_id
    if trig == "strat-reset":
        return None
    if isinstance(trig, dict) and not (ctx.triggered and ctx.triggered[0]["value"]):
        return no_update  # the table re-rendered; not a click
    targets = _table(values, ids)
    if isinstance(trig, dict) and trig.get("type") == "strat-del":
        targets.pop(trig["ticker"], None)
    if trig == "strat-add" and add_tk and add_tk not in targets:
        targets[add_tk] = 0.0
    if not targets:
        return no_update
    return {"targets": targets, "rebalance": None if rb in (None, "none") else rb}


@dash.callback(Output("lib-version", "data", allow_duplicate=True),
               Output("portfolio-name", "data", allow_duplicate=True),
               Output("cf", "data", allow_duplicate=True),
               Input("strat-saveas", "n_clicks"),
               State({"type": "strat-w", "ticker": ALL}, "value"),
               State({"type": "strat-w", "ticker": ALL}, "id"),
               State("strat-rb", "value"), State("strat-saveas-name", "value"),
               State("lib-version", "data"), prevent_initial_call=True)
def _strategy_saveas(_n, values, ids, rb, name, lv):
    name = (name or "").strip()
    targets = _table(values, ids)
    if not name or not targets or name in _library():
        return no_update, no_update, no_update
    data.save_user_portfolio(PF.Portfolio(name, targets=targets,
                                          rebalance=None if rb in (None, "none") else rb))
    # The view now shows the saved portfolio itself, no longer a counterfactual of the old one.
    return (lv or 0) + 1, name, None
