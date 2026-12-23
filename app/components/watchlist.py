"""The right-hand watch list: portfolio overview, then one collapsible group per theme.

Pure rendering — takes the metrics frames the page has already computed and returns Dash
components. Every number cell is formatted here and only here, so "—" for missing data and the
%/$ switch behave identically in every row type (overview, theme overall, instrument).

PER-COLUMN SETTINGS (added at the 10-02 checkpoint, second round, 2026-12-06): every header
carries a ⋮ menu (sort, Excel-style min/max or text filter, units, hide) and a resize handle.
Units are chosen per column — "$" or "%" is a property of the P&L column, not of the whole list.

COLUMN VISIBILITY HAS TWO LAYERS (added at the 10-02 checkpoint, 2026-12-06):
  1. Chosen — the ⋮ column menu. A column switched off is simply not rendered.
  2. Responsive — every cell carries a `c-<key>` class. Rows squeeze to a readable minimum,
     then the list scrolls horizontally instead of hiding columns from the right.
     Rows are flex, not a fixed grid, so an explicitly hidden cell frees its width to the others.
     The header remains sticky within the list's own scrolling viewport.
"""

from __future__ import annotations

import math

import pandas as pd
from dash import html

# Column order as asked for on 2026-12-06: total return first, the two P&L columns right after
# it, then drawdown and peak, weight and value, last price, then theme and sub-theme.
COLUMNS = [
    ("total_return", "TR"),
    ("realised_pnl", "Realised"),
    ("unrealised_pnl", "Unrealised"),
    ("max_drawdown", "Max DD"),
    ("peak", "Peak"),
    ("weight", "Weight"),
    ("value", "Value"),
    ("last_price", "Last"),
    ("theme", "Theme"),
    ("sub_theme", "Sub-theme"),
]
COLUMN_KEYS = [k for k, _ in COLUMNS]
LABELS = dict(COLUMNS, symbol="Symbol")
TEXT_COLUMNS = {"theme", "sub_theme"}

# Columns whose unit can be switched, and the choices. Everything else has one natural unit
# (returns and drawdowns are percentages, prices are prices) and its ⋮ menu offers no switch.
# Round 4 (2026-12-06): every NUMERIC column switches between a percentage and an absolute
# dollar figure; only the two price columns (Peak, Last) have a single unit.
UNIT_CHOICES = {
    "total_return": [("pct", "%"), ("usd", "$ P&L on the position")],
    "realised_pnl": [("usd", "$"), ("pct", "% of start value")],
    "unrealised_pnl": [("usd", "$"), ("pct", "% of start value")],
    "max_drawdown": [("pct", "%"), ("usd", "$ on the position")],
    "weight": [("pct", "%"), ("usd", "$ value")],
    "value": [("usd", "$"), ("pct", "% of book")],
}
DEFAULT_UNITS = {k: v[0][0] for k, v in UNIT_CHOICES.items()}
# Columns whose figure carries a sign (a gain or a loss), so it is shown with + / − and coloured.
SIGNED = {"total_return", "realised_pnl", "unrealised_pnl", "max_drawdown"}
# Columns displayed as percentages, so a filter bound of 5 means 5%, not 500%.
PCT_COLUMNS = {"total_return", "max_drawdown", "weight"}

DASH = "—"


def _missing(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x)) or x is pd.NaT


def fmt_pct(x, signed=True) -> str:
    if _missing(x):
        return DASH
    return f"{x * 100:+.2f}%" if signed else f"{x * 100:.2f}%"


def fmt_usd(x, signed=False) -> str:
    if _missing(x):
        return DASH
    s = f"${abs(x):,.0f}"
    if signed:
        return ("+" if x >= 0 else "−") + s
    return ("−" if x < 0 else "") + s


def fmt_price(x) -> str:
    return DASH if _missing(x) else f"{x:,.2f}"


def _sign_class(x) -> str:
    """Green for gains, red for losses, plain for zero or missing."""
    if _missing(x) or x == 0:
        return "num"
    return "num pos" if x > 0 else "num neg"


def _start_value(m: dict):
    """The window-start value: today's value less the period's mark-to-market. The base for
    P&L in % mode, so realised and unrealised read as returns on the capital that was in."""
    value, unreal = m.get("value"), m.get("unrealised_pnl")
    return (value - unreal) if not _missing(value) and not _missing(unreal) else float("nan")


def display_value(key: str, m: dict, units: dict, book_value=None):
    """The number a cell SHOWS, in the unit it shows it in (percentages as percent points).

    One function serves the cell and the filter, so "Unrealised >= 2" filters on exactly the
    figure on screen, whichever unit that column is currently in.
    """
    x = m.get(key)
    if _missing(x):
        return float("nan")
    u = (units or {}).get(key, DEFAULT_UNITS.get(key))
    if key in ("realised_pnl", "unrealised_pnl") and u == "pct":
        sv = _start_value(m)
        return x / sv * 100 if not _missing(sv) and sv else float("nan")
    if key == "value" and u == "pct":
        return x / book_value * 100 if book_value else float("nan")
    if u == "usd":
        # The dollar reading of a percentage column: TR -> the position's total P&L, Max DD ->
        # the worst fall on the quantity held, Weight -> the position's value. A watch-only row
        # holds nothing, so it has no dollar figure and shows "—".
        alt = {"total_return": "total_pnl", "max_drawdown": "max_drawdown_usd",
               "weight": "value"}.get(key)
        if alt:
            y = m.get(alt)
            return float("nan") if _missing(y) else float(y)
    if key in PCT_COLUMNS:
        return x * 100
    return float(x)


def weight_colour(w, w_max=None) -> str | None:
    """The Weight column's text colour: white for no / the smallest weight, rising to a bright
    mid blue (#3b9cff) for the book's largest, so position size reads at a glance (2026-12-07).
    Linear in weight / largest weight; None leaves the default colour (no weight, no scale).

    Reworked the same day (user): the scale is now ABSOLUTE, 0% white to 100% solid blue, and
    it colours every row (the overview at 100%, each theme, each ticker), so a theme's weight
    and a ticker's read on one scale. The position along it is the SQUARE ROOT of the weight:
    linear, a 4% ticker would sit 4% of the way from white and look white; the root puts it a
    fifth of the way (25% half way), so the tint is visible across the weights a book holds.
    ``w_max`` is no longer used; it is kept so existing callers need not change."""
    if w is None or _missing(w) or w <= 0:
        return None
    t = max(0.0, min(1.0, float(w))) ** 0.5
    white, blue = (255, 255, 255), (59, 156, 255)
    r, g, b = (round(a + (c - a) * t) for a, c in zip(white, blue))
    return f"#{r:02x}{g:02x}{b:02x}"


def metric_cell(key: str, m: dict, units: dict, *, peak_date=None, book_value=None,
                weight_max=None) -> html.Span:
    """One numeric cell. Every cell carries `c-<key>`, which the responsive CSS hides by.

    The figure comes from ``display_value`` — the same function the column filters use — so a
    cell and its filter can never disagree about the number or its unit.
    """
    cls = f"c-{key}"
    if key in ("peak", "last_price"):
        x = m.get(key)
        title = (f"peak close {peak_date:%d %b %Y}"
                 if key == "peak" and peak_date is not None and not _missing(peak_date) else None)
        return html.Span(fmt_price(x), className=f"num {cls}", title=title)
    unit = {**DEFAULT_UNITS, **(units or {})}.get(key)
    v = display_value(key, m, units, book_value)
    signed = key in SIGNED
    if _missing(v):
        text = DASH
    elif unit == "usd":
        text = fmt_usd(v, signed=signed)
        if units.get("currency") == "GBP":
            text = text.replace("$", "£")
    else:
        text = f"{v:+.2f}%" if signed else f"{v:.2f}%"
    # Every row's Weight cell is tinted, the theme and overview rows included (absolute scale).
    colour = weight_colour(m.get("weight"), weight_max) if key == "weight" else None
    return html.Span(text, className=f"{_sign_class(v) if signed else 'num'} {cls}",
                     style={"color": colour} if colour else None)


def header_row(visible: list[str], sort: dict | None, filters: dict | None = None) -> html.Div:
    """Column headers. Each cell: the label (click to sort), its ⋮ menu, and a resize handle on
    its right edge (dragged by assets/console_cols.js)."""
    sort, filters = sort or {}, filters or {}
    cells = []
    for key in ["symbol"] + visible:
        num = "" if key in TEXT_COLUMNS or key == "symbol" else " num"
        # A column with a live filter shows a funnel mark, so a short list never reads as
        # missing data.
        funnel = " ⏷" if _filter_active(filters.get(key)) else ""
        cells.append(html.Div([
            html.Button(LABELS[key] + _arrow(key, sort) + funnel, id={"type": "sort", "col": key},
                        className="hdr" + (" filtered" if funnel else ""), title="click to sort"),
            html.Button("⋮", id={"type": "colmenu", "col": key}, className="col-kebab",
                        title="sort, filter, units, hide"),
            html.Span(className="col-resize", title="drag to resize", **{"data-col": key}),
        ], className=f"hdr-cell{num} c-{key}"))
    return html.Div(cells, className="wl-row wl-head")


def _arrow(key, sort) -> str:
    if sort.get("col") != key:
        return ""
    return " ▲" if sort.get("dir") == "asc" else " ▼"


def _attrs(spec: dict) -> dict:
    # ============================================================================
    # A ROW CONTROL'S IDENTITY AS PLAIN data- ATTRIBUTES, not a Dash pattern-matching id.
    # Every row used to carry 3-4 pattern-matching ids (marker, name, theme cell, ⋮): about 650
    # components, which Dash re-indexed on every re-render, blocking the browser for ~4 s per
    # click (measured 2026-12-07). Now one listener (assets/console_sync.js) reads these
    # attributes on click and writes the single "wl-click" Store, which the callbacks read.
    # spec keeps the old id's shape: {"type": ..., "ticker" | "theme": ..., ["part": ...]}.
    # ============================================================================
    out = {"data-act": spec["type"], "data-key": spec.get("ticker", spec.get("theme", ""))}
    if spec.get("part"):
        out["data-part"] = spec["part"]
    return out


def dot(colour: str) -> html.Span:
    return html.Span(className="dot", style={"backgroundColor": colour})


def row_kebab(id_: dict, is_open: bool) -> html.Button:
    """The row's ⋮ button, right of its name: opens the row menu (row_menu) under the row."""
    return html.Button("⋮", **_attrs(id_), className="row-kebab" + (" open" if is_open else ""),
                       title="chart options for this row")


def row_menu(chart_id: dict, part_base: dict, on_chart: bool, off_r: bool, off_u: bool,
             trades: tuple | None = None, mode: str = "pnl", presentation: str = "stack"):
    """The ⋮ menu under a row: three switches, lit = shown.

      On chart    the whole row (ticker, or every held ticker of the theme) on or off the chart
      Realised    its realised band in the "Realised / unrealised" chart
      Unrealised  its unrealised band there
    The part switches carry the part in their id so one callback can tell them apart.
    """
    def chip(label, id_, lit, tip):
        return html.Button(label, **_attrs(id_), className="menu-chip" + (" on" if lit else ""),
                           title=f"{tip}: {'shown, click to hide' if lit else 'hidden, click to show'}")
    mode_label = {"stack": "Stacked contribution", "lines": "Contribution line",
                  "compare": "Compare price return", "pnl": "Realised / unrealised"}.get(mode, mode)
    controls = [html.Div(mode_label, className="row-mode-label"),
                chip("On chart" if on_chart else "Show on chart", chart_id, on_chart, mode_label)]
    if mode == "pnl":
        # Exclusive presets make 'both' a single action, including for an entire theme.
        controls.append(html.Div("P&L components", className="row-menu-label"))
        for label, part, selected in (("Realised", "only-realised", not off_r and off_u),
                                      ("Unrealised", "only-unrealised", off_r and not off_u),
                                      ("Both", "both", not off_r and not off_u)):
            controls.append(html.Button(label, **_attrs({**part_base, "part": part}),
                            className="menu-chip" + (" on" if selected else ""),
                            **{"aria-pressed": str(selected).lower()}, title=f"Show {label.lower()} P&L"))
        controls.append(html.Div("P&L chart display ? all instruments", className="row-menu-label"))
        for label, value in (("Stacked", "stack"), ("Compare lines", "lines")):
            controls.append(html.Button(label, **_attrs({**part_base, "part": value}),
                            className="menu-chip" + (" on" if presentation == value else ""),
                            **{"aria-pressed": str(presentation == value).lower()}))
    if trades:
        controls.append(chip("Trades", trades[0], trades[1], "trade markers on the chart"))
    return html.Div(controls, className="row-menu")



def instrument_row(tk: str, m: dict, theme: str, sub_theme: str, colour: str, units: dict,
                   visible: list[str], also=(), book_value=None, shown=None,
                   chartable: bool = True, name: str = "", name_mode: str = "both",
                   parts: tuple | None = None, menu_open: bool = False,
                   weight_max=None, trades_on=None) -> html.Div:
    """One draggable instrument row. The theme cell is a button that opens the re-theme menu.

    10-02.1 (replacing round 4's fading): a round marker left of the symbol says whether the
    instrument is on the chart — a green circle with a white tick when it is, a "+" circle when
    it is not — and clicking it adds or removes it. Rows always stay at full brightness. The
    symbol NAME is a separate button that focuses the chart on that one instrument.
    """
    on = bool(shown)
    tip = ("on the chart — click to remove" if on else "click to add to the chart")
    name_tip = f"{tk} — {name}" if name and name != tk else tk
    label = (name if name_mode == "name" and name else
             f"{tk} — {name}" if name_mode == "both" and name and name != tk else tk)
    if also:
        name_tip += f" · also touches: {', '.join(also)}"
    cells = [html.Span([
        html.Button("✓" if on else "+", **_attrs({"type": "cmp", "ticker": tk}),
                    className="cmp-box on" if on else "cmp-box", title=tip),
        dot(colour),
        html.Button(label, **_attrs({"type": "focus", "ticker": tk}), className="sym-name",
                    title=name_tip),
    ] + ([row_kebab({"type": "rowmenu", "ticker": tk}, menu_open)] if chartable else []),
        className="sym c-symbol")]
    for key in visible:
        if key == "theme":
            cells.append(html.Button(theme, **_attrs({"type": "theme-cell", "ticker": tk}),
                                     className="theme-cell c-theme",
                                     title="click to change theme, or drag the row onto another group"))
        elif key == "sub_theme":
            cells.append(html.Span(sub_theme or DASH, className="sub c-sub_theme"))
        else:
            cells.append(metric_cell(key, m, units, peak_date=m.get("peak_date"),
                                     book_value=book_value, weight_max=weight_max))
    row = html.Div(cells, className="wl-row wl-item", draggable="true",
                   # draggable + data-ticker are read by assets/console_dnd.js.
                   **{"data-ticker": tk})
    if not (parts and menu_open):
        return row
    # The open ⋮ menu sits directly under its row.
    trades = (({"type": "tradesrow", "ticker": tk}, tk in trades_on)
              if trades_on is not None else None)
    return html.Div([row, row_menu({"type": "rowchart", "ticker": tk},
                                   {"type": "pnlpart", "ticker": tk}, on, *parts, trades=trades)])


def overall_row(label: str, m: dict, units: dict, visible: list[str], colour: str | None = None,
                tip: str | None = None, book_value=None, theme: str | None = None,
                shown=None, parts: tuple | None = None, menu_open: bool = False,
                select_all: bool = False) -> html.Div:
    lead = [dot(colour)] if colour else []
    if theme is None:
        # select_all (user, 2026-12-07): the "Portfolio overview" row carries ONE tick box,
        # the same round marker as every row (first "All" / "None" buttons; the user asked for
        # a tick box like the suggested-orders table's). Ticked while anything is on the chart;
        # a click takes everything off, or puts everything on when nothing is shown. A plain
        # data-act control read by the list's one click listener (see _attrs);
        # portfolio.py's _toggle_marker handles the "allToggle" act, and console_sync.js's
        # applyMarks sets its tick.
        lead = ([html.Button("+", **_attrs({"type": "allToggle"}), className="cmp-box wl-all",
                             title="Select / deselect all")] if select_all else []) + lead
        cells = [html.Span(lead + [label], className="sym c-symbol", title=tip)]
    else:
        # A theme header carries the same marker as a row: it adds or removes the whole theme.
        on = bool(shown)
        cells = [html.Span([
            html.Button("✓" if on else "+", **_attrs({"type": "cmpTheme", "theme": theme}),
                        className="cmp-box on" if on else "cmp-box",
                        title="remove the whole theme from the chart" if on
                        else "add the whole theme to the chart"),
        ] + lead + [html.Span(label, title=label + (" · " + tip if tip else ""), className="sym-label")]
            + ([row_kebab({"type": "rowmenuTheme", "theme": theme}, menu_open)] if parts else []),
            className="sym c-symbol")]
    for key in visible:
        cells.append(html.Span("", className=f"c-{key}") if key in TEXT_COLUMNS
                     else metric_cell(key, m, units, book_value=book_value))
    return html.Div(cells, className="wl-row wl-overall")


def _parts(tk, pnl_parts, held):
    """(realised off, unrealised off) for a held ticker's R / U buttons; None = no buttons."""
    if pnl_parts is None or tk not in (held or ()):
        return None
    return (tk in pnl_parts.get("realised", []), tk in pnl_parts.get("unrealised", []))


def _theme_parts(members, pnl_parts, held):
    """A theme row's R / U state: lit while ANY held member still shows that part."""
    mine = [t for t in members if t in (held or ())]
    if pnl_parts is None or not mine:
        return None
    return (all(t in pnl_parts.get("realised", []) for t in mine),
            all(t in pnl_parts.get("unrealised", []) for t in mine))


def _theme_menu(theme, open_menu, shown_themes, members, pnl_parts, held, trades_on=None):
    """The theme's open ⋮ menu, as the first child under its header, or nothing."""
    parts = _theme_parts(members, pnl_parts, held)
    if not parts or (open_menu or {}) != {"kind": "theme", "key": theme}:
        return []
    on = shown_themes is None or theme in shown_themes
    mine = [t for t in members if t in (held or ())]
    # The theme's Trades switch is lit while any of its held tickers has its trades shown.
    trades = (({"type": "tradesTheme", "theme": theme}, any(t in trades_on for t in mine))
              if trades_on is not None else None)
    return [row_menu({"type": "rowchartTheme", "theme": theme},
                     {"type": "pnlpartTheme", "theme": theme}, on, *parts, trades=trades)]


def _sort_members(members: list[str], metrics: pd.DataFrame, tm: pd.DataFrame, sort: dict) -> list[str]:
    """Order a theme's tickers by the chosen column. Missing values always sink to the bottom,
    whichever the direction — a column of dashes at the top would hide every real number."""
    col, asc = sort.get("col"), sort.get("dir") == "asc"
    if not col:
        return members
    if col == "symbol":
        return sorted(members, reverse=not asc)
    if col in TEXT_COLUMNS:
        key = {t: str(tm.at[t, col]) for t in members}
    else:
        key = {t: (metrics.at[t, col] if t in metrics.index and col in metrics.columns else float("nan"))
               for t in members}
    have = [t for t in members if not _missing(key[t])]
    none = [t for t in members if _missing(key[t])]
    return sorted(have, key=lambda t: key[t], reverse=not asc) + none


def _filter_active(f) -> bool:
    return bool(f) and any(f.get(k) not in (None, "") for k in ("min", "max", "text"))


def _passes(tk: str, row, m: dict, filters: dict, units: dict, book_value) -> bool:
    """Every active column filter must hold (AND across columns, like Excel's autofilter).

    Numeric bounds compare against the DISPLAYED value; a row with no value fails any numeric
    bound, because "—" is neither above nor below 5%.
    """
    for key, f in (filters or {}).items():
        if not _filter_active(f):
            continue
        if key in TEXT_COLUMNS or key == "symbol":
            hay = tk if key == "symbol" else str(row[key])
            if f.get("text") and f["text"].lower() not in hay.lower():
                return False
            continue
        v = display_value(key, m, units, book_value)
        if _missing(v):
            return False
        if f.get("min") not in (None, "") and v < float(f["min"]):
            return False
        if f.get("max") not in (None, "") and v > float(f["max"]):
            return False
    return True


def _matches(tk: str, row, query: str) -> bool:
    q = query.lower()
    return q in tk.lower() or q in str(row["theme"]).lower() or q in str(row["sub_theme"]).lower()


def build_watchlist(metrics: pd.DataFrame, rollup: pd.DataFrame, overview: dict,
                    theme_map: pd.DataFrame, order: list[str], colours: dict,
                    tradable: set[str], visible: list[str] | None = None,
                    sort: dict | None = None, query: str = "", units: dict | None = None,
                    filters: dict | None = None, shown_tickers: set | None = None,
                    shown_themes: set | None = None, chartable: set | None = None,
                    names: dict | None = None, name_mode: str = "both",
                    collapsed: bool = False, shades: dict | None = None,
                    pnl_parts: dict | None = None, held=None, row_menu: dict | None = None,
                    theme_held: dict | None = None, trades_on=None) -> list:
    """The full panel body: overview group, then theme groups in display order.

    collapsed : render every theme group folded (the list's "Collapse all"), so only the
                theme rows show; each group can still be opened on its own
    shades    : ticker -> colour for the row's dot (the chart's per-ticker shade of the theme
                colour, chart.leg_shades); tickers not in it use the theme colour
    pnl_parts : {"realised": [...], "unrealised": [...]} parts switched off, or None for no row
                menus; given, every HELD row (and its theme row) carries a ⋮ menu
    row_menu  : the row whose ⋮ menu is open, {"kind": "ticker"|"theme", "key": ...}
    theme_held: theme -> its held tickers before row filters (what a theme's menu acts on)
    trades_on : tickers whose trades are marked on the chart, or None when the portfolio has no
                fills (then the menus carry no "Trades" switch)

    visible : column keys to render, in COLUMNS order (default all)
    sort    : {"col": key, "dir": "asc"|"desc"} — orders tickers WITHIN each theme; the themes
              themselves keep their configured order, so a group never jumps around the list
    query   : case-insensitive filter on symbol, theme or sub-theme (the quick box)
    units   : column -> unit key, for the columns in UNIT_CHOICES
    filters : column -> {"min", "max"} (numeric, in displayed units) or {"text"} (text columns)
    shown_tickers / shown_themes : what is currently drawn on the chart; everything else fades
    chartable : tickers that CAN be charted (the book's legs plus the benchmark); None = all
    """
    visible = [k for k in COLUMN_KEYS if k in (visible if visible is not None else COLUMN_KEYS)]
    sort = sort or {}
    query = (query or "").strip()
    units, filters = {**DEFAULT_UNITS, **(units or {})}, filters or {}
    any_filter = bool(query) or any(_filter_active(f) for f in filters.values())
    # The book's total value: the denominator for "Value, % of book".
    book_value = overview.get("value") if not _missing(overview.get("value")) else None
    out = [header_row(visible, sort, filters)]
    # The largest single weight in the book: the top of the Weight column's colour scale.
    weights = metrics["weight"] if "weight" in metrics else pd.Series(dtype=float)
    weight_max = float(weights.max()) if len(weights) and weights.notna().any() else None
    out.append(html.Details([
        html.Summary(overall_row("Portfolio overview", overview, units, visible,
                                 book_value=book_value, select_all=True)),
    ], open=True, className="wl-group overview"))

    tm = theme_map.set_index("ticker")
    for theme in order:
        members = tm.index[tm["theme"] == theme].tolist()
        if query:
            members = [t for t in members if _matches(t, tm.loc[t], query)
                       or query.lower() in (names or {}).get(t, "").lower()]
        members = [t for t in members
                   if _passes(t + " " + (names or {}).get(t, ""), tm.loc[t], metrics.loc[t].to_dict() if t in metrics.index else {},
                              filters, units, book_value)]
        # Under a filter, a group with no match is noise; without one, empty groups still
        # render (collapsed) so they stay visible as drop targets.
        if any_filter and not members:
            continue
        members = _sort_members(members, metrics, tm, sort)
        m_theme = rollup.loc[theme].to_dict() if theme in rollup.index else {}
        tip = ("overall: return and drawdown weighted by start value (equal-weighted if the "
               "theme holds nothing); P&L and value summed")
        label = theme + ("" if theme in tradable else "  (reference)")
        rows = [instrument_row(tk, metrics.loc[tk].to_dict() if tk in metrics.index else {},
                               theme, tm.at[tk, "sub_theme"],
                               (shades or {}).get(tk, colours.get(theme, "#888")), units,
                               visible, tm.at[tk, "also"], book_value=book_value,
                               shown=(shown_tickers is None or tk in shown_tickers),
                               chartable=(chartable is None or tk in chartable),
                               name=(names or {}).get(tk, ""), name_mode=name_mode,
                               parts=_parts(tk, pnl_parts, held),
                               menu_open=(row_menu or {}) == {"kind": "ticker", "key": tk},
                               weight_max=weight_max, trades_on=trades_on)
                for tk in members]
        out.append(html.Details(
            # The theme's open ⋮ menu goes INSIDE the header (<summary>), so it shows even
            # while the group is folded, e.g. after "Collapse all".
            [html.Summary([overall_row(label, m_theme, units, visible, colours.get(theme), tip,
                                      book_value=book_value, theme=theme,
                                      shown=(shown_themes is None or theme in shown_themes),
                                      parts=_theme_parts((theme_held or {}).get(theme, members),
                                                         pnl_parts, held),
                                      menu_open=(row_menu or {}) == {"kind": "theme", "key": theme})]
                          + _theme_menu(theme, row_menu, shown_themes,
                                        (theme_held or {}).get(theme, members), pnl_parts, held,
                                        trades_on))]
            + rows,
            open=bool(members) and not collapsed, className="wl-group",
            # data-theme marks the whole group (header and rows) as a drop target.
            **{"data-theme": theme},
        ))
    return out
