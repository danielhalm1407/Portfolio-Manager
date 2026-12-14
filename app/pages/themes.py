"""Theme perspectives (path "/themes"): each commentator's view on each theme, scored -100..+100.

============================================================================
LAYOUT AND STATE — plan .claude/plans/theme-scoring-console.md
============================================================================
A table. Rows are themes from config/research_themes.yaml, each expandable into its
sub-themes. Columns are one commentator in one document ("Mike Wilson · MS · 7 Dec"):
different speakers are different opinions even within one firm, so columns are never merged.

  cell      the commentator's score on that sub-theme, coloured dark red (-100) through white (0)
            to deep green (+100). On a theme row, the mean of their scored sub-themes (italic).
  hover     the summary and the best supporting quote (assets/perspectives.js draws the tooltip
            as a fixed-position box, so the table's scroll container cannot clip it).
  click     opens the side panel: score, horizon, confidence, summary, every supporting quote.
  filter    the funnel on a row shows only the commentators who scored that row.

Three Stores hold the state (expanded themes, the filtered row, the selected cell). Every click
ends in one of them, and the table and the panel are drawn from the Stores alone, so a redraw
never depends on which button happened to be pressed.

Read-only for now: scores are edited in the ledger (data/processed/theme_scores/scores.jsonl).
Editing from the panel is step 4 of the plan.

Data comes from app/console_data.py and nowhere else.
============================================================================
"""

from __future__ import annotations

import sys
from pathlib import Path

import dash
from dash import ALL, Input, Output, State, ctx, dcc, html, no_update

# The app directory on the path, so `console_data` imports the same way whether the app is
# started from the repo root or from app/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import console_data as data  # noqa: E402
from portutils.research.scores import latest_scores, score_colour, theme_rollup  # noqa: E402

dash.register_page(__name__, path="/themes", name="Themes", title="Theme perspectives")

# Short labels for the column headers, keyed by the document's show name.
_SOURCE_SHORT = {
    "Bloomberg Surveillance": "BBG Surveillance",
    "Thoughts on the Market (Morgan Stanley)": "MS Thoughts",
    "The Markets (Goldman Sachs)": "GS The Markets",
    "Reuters Morning Bid Europe": "Morning Bid",
    "Reuters Daily Briefing": "Daily Briefing",
}

_HORIZON_LABEL = {"<=3m": "≤ 3 months", "3-12m": "3–12 months", "1-3y": "1–3 years",
                  "structural": "Structural"}


def _short_date(iso: str) -> str:
    """'2026-12-07' -> '7 Dec'."""
    from datetime import date
    d = date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%b')}"


def _columns(cells: dict) -> list[dict]:
    # ============================================================================
    # ONE COLUMN PER (commentator, document), oldest document first, then by source
    # and name, so a reader scans left to right through time.
    # ============================================================================
    cols = {}
    for r in cells.values():
        cols.setdefault(r.column_key, {
            "key": r.column_key, "commentator": r.commentator, "house": r.house,
            "date": r.doc_date, "source": _SOURCE_SHORT.get(r.source_label, r.source_label),
            "title": r.doc_title,
        })
    return sorted(cols.values(), key=lambda c: (c["date"], c["source"], c["commentator"]))


_MISSING = "(quote not available on this machine)"


def _quote(row, pid: str) -> str:
    """The text of one supporting passage, or a placeholder where passages are not on disk."""
    return data.load_passage_texts(row.doc_id).get(pid, _MISSING)


def _quoted_words(row, pid: str) -> str:
    """Just the quoted words inside a passage (from the stored offsets), else the whole passage."""
    text = _quote(row, pid)
    span = row.quote_spans.get(pid)
    if text == _MISSING or not span:
        return text
    return text[span[0]:span[1]]


def _highlighted(row, pid: str):
    """The passage as Dash children with the quoted words marked, for the side panel."""
    text = _quote(row, pid)
    span = row.quote_spans.get(pid)
    if text == _MISSING or not span:
        return text
    s, e = span
    return [text[:s], html.Mark(text[s:e], className="persp-mark"), text[e:]]


def _fmt(val: float) -> str:
    """Signed score with no sign on zero: '+45', '-20', '0'."""
    v = round(val)
    return f"{v:+d}" if v else "0"


def _trim(text: str, n: int = 320) -> str:
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def layout():
    return html.Div(className="persp-page", children=[
        dcc.Store(id="persp-expanded", data=[]),
        dcc.Store(id="persp-filter", data=None),
        dcc.Store(id="persp-selected", data=None),
        html.Div(className="persp-head", children=[
            html.Div([
                html.H2("Theme perspectives"),
                html.Div(id="persp-stats", className="persp-stats"),
            ]),
            html.Div(className="persp-legend", children=[
                html.Span("−100", className="persp-legend-end"),
                html.Div(className="persp-legend-bar"),
                html.Span("+100", className="persp-legend-end"),
            ]),
        ]),
        html.Div(id="persp-filter-banner"),
        html.Div(className="persp-body", children=[
            html.Div(id="persp-table-wrap", className="persp-table-wrap"),
            html.Div(id="persp-panel", className="persp-panel"),
        ]),
        # The hover box lives outside the scrolling table; perspectives.js moves and fills it.
        html.Div(id="persp-tip", className="persp-tip"),
    ])


@dash.callback(
    Output("persp-expanded", "data"),
    Input({"type": "ptoggle", "theme": ALL}, "n_clicks"),
    State("persp-expanded", "data"),
    prevent_initial_call=True,
)
def toggle_theme(_clicks, expanded):
    # A redraw re-creates every toggle with n_clicks=None, which also fires this callback:
    # only a real click (a positive count) changes anything.
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update
    theme = ctx.triggered_id["theme"]
    expanded = list(expanded or [])
    if theme in expanded:
        expanded.remove(theme)
    else:
        expanded.append(theme)
    return expanded


@dash.callback(
    Output("persp-filter", "data"),
    Input({"type": "pfilter", "row": ALL}, "n_clicks"),
    Input("persp-clear-filter", "n_clicks"),
    State("persp-filter", "data"),
    prevent_initial_call=True,
)
def set_filter(_clicks, _clear, current):
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update
    if ctx.triggered_id == "persp-clear-filter":
        return None
    row = ctx.triggered_id["row"]
    # Clicking the active filter again clears it, like a toggle.
    return None if row == current else row


@dash.callback(
    Output("persp-selected", "data"),
    Input({"type": "pcell", "key": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def select_cell(_clicks):
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update
    return ctx.triggered_id["key"]


@dash.callback(
    Output("persp-table-wrap", "children"),
    Output("persp-stats", "children"),
    Output("persp-filter-banner", "children"),
    Input("persp-expanded", "data"),
    Input("persp-filter", "data"),
    Input("persp-selected", "data"),
)
def render_table(expanded, filter_row, selected):
    # ============================================================================
    # DRAW THE TABLE from the ledger and the three Stores.
    # Row order is the taxonomy's; a theme row is followed by its sub-themes when
    # expanded. With a filter set, only columns that scored the filtered row (or,
    # for a theme row, any of its sub-themes) are drawn.
    # ============================================================================
    expanded = set(expanded or [])
    cells = latest_scores(data.load_theme_scores())
    themes = data.research_themes()
    columns = _columns(cells)

    # Which sub-themes a filter row stands for: itself, or all of a theme's sub-themes.
    subs_of = {t["id"]: [s["id"] for s in t["sub_themes"]] for t in themes}
    sub_name = {s["id"]: s["name"] for t in themes for s in t["sub_themes"]}
    theme_name = {t["id"]: t["name"] for t in themes}
    if filter_row:
        wanted = subs_of.get(filter_row, [filter_row])
        columns = [c for c in columns if any(f"{c['key']}|{s}" in cells for s in wanted)]

    header = html.Tr([html.Th("Theme", className="persp-corner")] + [
        html.Th(className="persp-colhead", title=c["title"], children=[
            html.Div(c["commentator"], className="persp-who"),
            html.Div(c["house"], className="persp-house"),
            html.Div(f"{c['source']} · {_short_date(c['date'])}", className="persp-when"),
        ]) for c in columns
    ])

    def score_cell(col, sub_ids, is_theme):
        # A theme row shows the commentator's mean over the sub-themes they scored.
        if is_theme:
            val = theme_rollup(cells, col["key"], sub_ids)
            row = None
        else:
            row = cells.get(f"{col['key']}|{sub_ids[0]}")
            val = row.score if row else None
        if val is None:
            return html.Td(className="persp-cell persp-empty")
        bg, ink = score_colour(val)
        key = f"{col['key']}|{'theme:' + sub_ids[0] if is_theme else sub_ids[0]}"
        attrs = {}
        if row is not None:
            best = _quoted_words(row, row.best_passage_id) if row.best_passage_id else ""
            attrs = {"data-tip-head": f"{row.commentator} · {sub_name[row.sub_theme_id]} · {_fmt(row.score)}",
                     "data-tip-summary": row.summary,
                     "data-tip-quote": _trim(best)}
        return html.Td(className="persp-cell", children=html.Div(
            _fmt(val),
            id={"type": "pcell", "key": key},
            n_clicks=0,
            className="persp-chip" + (" persp-rollup" if is_theme else "")
                      + (" persp-chip-selected" if key == selected else ""),
            style={"backgroundColor": bg, "color": ink},
            **attrs,
        ))

    def filter_button(row_id):
        return html.Button("", id={"type": "pfilter", "row": row_id}, n_clicks=0,
                           title="Show only commentators who scored this row",
                           className="persp-filter" + (" persp-filter-on" if row_id == filter_row else ""))

    body = []
    for t in themes:
        tid, sub_ids = t["id"], subs_of[t["id"]]
        open_ = tid in expanded
        body.append(html.Tr(className="persp-theme-row", children=[
            html.Th(className="persp-rowhead persp-theme", children=[
                html.Button("▾" if open_ else "▸", id={"type": "ptoggle", "theme": tid}, n_clicks=0,
                            className="persp-toggle"),
                html.Span(t["name"], className="persp-label"),
                filter_button(tid),
            ]),
        ] + [score_cell(c, sub_ids, True) for c in columns]))
        if open_:
            for s in t["sub_themes"]:
                body.append(html.Tr(className="persp-sub-row", children=[
                    html.Th(className="persp-rowhead persp-sub", children=[
                        html.Span(s["name"], className="persp-label"),
                        filter_button(s["id"]),
                    ]),
                ] + [score_cell(c, [s["id"]], False) for c in columns]))

    table = html.Table(className="persp-table", children=[html.Thead(header), html.Tbody(body)])

    all_cols = _columns(cells)
    docs = {r.doc_id for r in cells.values()}
    dates = sorted(r.doc_date for r in cells.values())
    stats = (f"{len(cells)} scores · {len(all_cols)} commentator-episodes · {len(docs)} documents · "
             f"{_short_date(dates[0])} – {_short_date(dates[-1])}") if dates else "No scores yet"

    banner = html.Div(className="persp-banner", style={} if filter_row else {"display": "none"}, children=[
        html.Span(f"Showing {len(columns)} of {len(all_cols)} columns: commentators who scored "
                  f"“{theme_name.get(filter_row) or sub_name.get(filter_row, '')}”"),
        html.Button("Clear filter", id="persp-clear-filter", n_clicks=0, className="persp-clear"),
    ])
    return table, stats, banner


@dash.callback(
    Output("persp-panel", "children"),
    Output("persp-panel", "className"),
    Input("persp-selected", "data"),
)
def render_panel(selected):
    # ============================================================================
    # THE SIDE PANEL for the clicked cell. A sub-theme cell shows one judgement in full;
    # a theme cell lists that commentator's sub-theme scores within the theme.
    # ============================================================================
    if not selected:
        return html.Div("Click a score to see the supporting quotes.", className="persp-panel-empty"), \
            "persp-panel"
    cells = latest_scores(data.load_theme_scores())
    themes = data.research_themes()
    sub_name = {s["id"]: s["name"] for t in themes for s in t["sub_themes"]}
    commentator, doc_id, last = selected.split("|", 2)
    col_key = f"{commentator}|{doc_id}"

    if last.startswith("theme:"):
        tid = next(t["id"] for t in themes if any(s["id"] == last[6:] for s in t["sub_themes"]))
        theme = next(t for t in themes if t["id"] == tid)
        rows = [cells[f"{col_key}|{s['id']}"] for s in theme["sub_themes"] if f"{col_key}|{s['id']}" in cells]
        first = rows[0]
        items = []
        for r in rows:
            bg, ink = score_colour(r.score)
            items.append(html.Div(className="persp-panel-item", children=[
                html.Span(_fmt(r.score), className="persp-badge", style={"backgroundColor": bg, "color": ink}),
                html.Span(sub_name[r.sub_theme_id], className="persp-panel-sub"),
                html.P(r.summary),
            ]))
        return html.Div([
            html.Div(f"{first.commentator} · {first.house}", className="persp-panel-who"),
            html.Div(f"{first.source_label} · {_short_date(first.doc_date)} · {first.doc_title}",
                     className="persp-panel-src"),
            html.H3(theme["name"]),
            *items,
        ]), "persp-panel persp-panel-open"

    r = cells.get(selected)
    if r is None:
        return html.Div("This score is no longer in the ledger.", className="persp-panel-empty"), "persp-panel"
    bg, ink = score_colour(r.score)
    quotes = []
    for pid in r.passage_ids:
        quotes.append(html.Blockquote(
            _highlighted(r, pid),
            className="persp-quote" + (" persp-quote-best" if pid == r.best_passage_id else ""),
        ))
    return html.Div([
        html.Div(f"{r.commentator} · {r.house}", className="persp-panel-who"),
        html.Div(f"{r.source_label} · {_short_date(r.doc_date)} · {r.doc_title}", className="persp-panel-src"),
        html.Div(className="persp-panel-score", children=[
            html.Span(_fmt(r.score), className="persp-badge persp-badge-lg",
                      style={"backgroundColor": bg, "color": ink}),
            html.Div([
                html.Div(sub_name[r.sub_theme_id], className="persp-panel-sub"),
                html.Div(f"Horizon {_HORIZON_LABEL.get(r.horizon, r.horizon)} · "
                         f"extraction confidence {r.confidence}", className="persp-panel-meta"),
            ]),
        ]),
        html.H4("Summary"),
        html.P(r.summary),
        html.H4(f"Supporting quotes ({len(quotes)})"),
        *quotes,
        html.Div(f"Document: data/raw/commentary/{r.doc_id}.md", className="persp-panel-doc"),
    ]), "persp-panel persp-panel-open"
