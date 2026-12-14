"""Theme perspectives (path "/themes"): each commentator's view on each theme, scored -100..+100.

============================================================================
LAYOUT AND STATE — plan .claude/plans/theme-scoring-console.md
============================================================================
Modelled on interview trackers such as Junior.ai: the theme is the "question", each
commentator in each call is an "interviewee", the score is their response.

  table     rows are themes (expandable into sub-themes); columns are one commentator in one
            document. Chips run dark red (-100) through white (0) to deep green (+100); a theme
            row shows the commentator's mean over the sub-themes they scored (italic).
  hover     summary plus the exact quote, with "View source →" (assets/perspectives.js keeps
            the box open while the pointer moves into it, and the button reaches the server
            through dash_clientside.set_props on `persp-source-req`).
  panel     click a chip: the question (sub-theme) at the top, a dropdown to flick between
            every interviewee who answered it, then Response (score), Justification (summary)
            and Sources. The gear switches Sources into selection mode: untick to drop a
            source, or add passages from the transcript drawer; Save appends a ledger row.
  drawer    "View source →" slides the full cleaned call in from the right, scrolled to the
            quoted passage with the words marked.

State lives in Stores (expanded, filter, selected, edit, drawer, version). Every click lands in
exactly one controller callback per Store, and every view is drawn from the Stores alone.

Data comes from app/console_data.py and nowhere else.
============================================================================
"""

from __future__ import annotations

import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import dash
from dash import ALL, Input, Output, State, ctx, dcc, html, no_update

# The app directory on the path, so `console_data` and `components` import the same way whether
# the app is started from the repo root or from app/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import console_data as data  # noqa: E402
from components.transcript import render_transcript  # noqa: E402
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
_MISSING = "(quote not available on this machine)"


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _short_date(iso: str) -> str:
    """'2026-12-07' -> '7 Dec'."""
    from datetime import date
    d = date.fromisoformat(str(iso)[:10])
    return f"{d.day} {d.strftime('%b')}"


def _fmt(val: float) -> str:
    """Signed score with no sign on zero: '+45', '-20', '0'."""
    v = round(val)
    return f"{v:+d}" if v else "0"


def _trim(text: str, n: int = 320) -> str:
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def _passage(row, pid: str) -> str:
    return data.load_passage_texts(row.doc_id).get(pid, _MISSING)


def _quoted_words(row, pid: str) -> str:
    """The quoted words inside a passage (stored offsets), else the passage itself, trimmed."""
    text = _passage(row, pid)
    span = row.quote_spans.get(pid)
    if text == _MISSING or not span:
        return _trim(text, 260)
    return text[span[0]:span[1]]


def _taxonomy():
    themes = data.research_themes()
    sub_name = {s["id"]: s["name"] for t in themes for s in t["sub_themes"]}
    theme_of = {s["id"]: t for t in themes for s in t["sub_themes"]}
    return themes, sub_name, theme_of


def _columns(cells: dict) -> list[dict]:
    # One column per (commentator, document), oldest document first, then source and name.
    cols = {}
    for r in cells.values():
        cols.setdefault(r.column_key, {
            "key": r.column_key, "commentator": r.commentator, "house": r.house,
            "date": r.doc_date, "source": _SOURCE_SHORT.get(r.source_label, r.source_label),
            "title": r.doc_title,
        })
    return sorted(cols.values(), key=lambda c: (c["date"], c["source"], c["commentator"]))


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

def layout():
    return html.Div(className="persp-page", children=[
        dcc.Store(id="persp-expanded", data=[]),
        dcc.Store(id="persp-filter", data=None),
        dcc.Store(id="persp-selected", data=None),
        dcc.Store(id="persp-edit", data={"on": False, "pids": []}),
        dcc.Store(id="persp-drawer", data=None),
        dcc.Store(id="persp-version", data=0),
        dcc.Store(id="persp-source-req", data=None),   # written by assets/perspectives.js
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
        html.Div(id="persp-drawer-box", className="src-drawer"),
        # The hover box lives outside the scrolling table; perspectives.js moves and fills it.
        html.Div(id="persp-tip", className="persp-tip"),
    ])


# ---------------------------------------------------------------------------
# Controllers: one callback per Store
# ---------------------------------------------------------------------------

def _real_click() -> bool:
    """True only for a genuine click: redraws re-create buttons with n_clicks 0/None and fire too."""
    return bool(ctx.triggered and ctx.triggered[0]["value"])


@dash.callback(
    Output("persp-expanded", "data"),
    Input({"type": "ptoggle", "theme": ALL}, "n_clicks"),
    State("persp-expanded", "data"),
    prevent_initial_call=True,
)
def toggle_theme(_clicks, expanded):
    if not _real_click():
        return no_update
    theme = ctx.triggered_id["theme"]
    expanded = list(expanded or [])
    expanded.remove(theme) if theme in expanded else expanded.append(theme)
    return expanded


@dash.callback(
    Output("persp-filter", "data"),
    Input({"type": "pfilter", "row": ALL}, "n_clicks"),
    Input("persp-clear-filter", "n_clicks"),
    State("persp-filter", "data"),
    prevent_initial_call=True,
)
def set_filter(_clicks, _clear, current):
    if not _real_click():
        return no_update
    if ctx.triggered_id == "persp-clear-filter":
        return None
    row = ctx.triggered_id["row"]
    return None if row == current else row     # clicking the active funnel again clears it


@dash.callback(
    Output("persp-selected", "data"),
    Input({"type": "pcell", "key": ALL}, "n_clicks"),
    Input({"type": "pwho", "i": ALL}, "value"),
    Input({"type": "pbtn", "name": ALL}, "n_clicks"),
    Input("persp-source-req", "data"),
    State("persp-selected", "data"),
    prevent_initial_call=True,
)
def select_cell(_clicks, who_values, _btns, source_req, current):
    # ============================================================================
    # WHICH QUESTION AND WHICH INTERVIEWEE THE PANEL SHOWS.
    # A chip click selects (sub-theme, column); a theme-row chip selects that
    # commentator's first scored sub-theme in the theme. The dropdown keeps the
    # question and switches the interviewee. "View source" from the hover box also
    # selects its cell, so the panel and the drawer always describe the same score.
    # ============================================================================
    trig = ctx.triggered_id
    if isinstance(trig, dict) and trig.get("type") == "pbtn":
        # Only the panel's × clears the selection; the panel's other buttons are not ours.
        return None if trig["name"] == "close-panel" and _real_click() else no_update
    if isinstance(trig, dict) and trig.get("type") == "pwho":
        who = ctx.triggered[0]["value"]
        if not who or not current or who == current.get("col"):
            return no_update
        return {"sub": current["sub"], "col": who}
    if trig == "persp-source-req":
        if not source_req:
            return no_update
        col, sub = source_req["key"].rsplit("|", 1)
        return {"sub": sub, "col": col}
    if not _real_click():
        return no_update
    col, last = trig["key"].rsplit("|", 1)
    if last.startswith("theme:"):
        _, _, theme_of = _taxonomy()
        cells = latest_scores(data.load_theme_scores())
        theme = theme_of[last[6:]]
        sub = next(s["id"] for s in theme["sub_themes"] if f"{col}|{s['id']}" in cells)
        return {"sub": sub, "col": col}
    return {"sub": last, "col": col}


@dash.callback(
    Output("persp-edit", "data"),
    Output("persp-version", "data"),
    Input({"type": "pbtn", "name": ALL}, "n_clicks"),
    Input({"type": "pkeep", "pid": ALL}, "n_clicks"),
    Input({"type": "padd", "pid": ALL}, "n_clicks"),
    Input("persp-selected", "data"),
    State("persp-edit", "data"),
    State("persp-version", "data"),
    State("persp-selected", "data"),
    prevent_initial_call=True,
)
def edit_sources(_btns, _keep, _add, _sel_in, edit, version, selected):
    # ============================================================================
    # SOURCE SELECTION. The gear starts it with the score's current sources; ticking a
    # source in the panel or "+ Add as source" in the transcript drawer toggles a passage;
    # Save appends an "edited" ledger row (append-only: the old row stays as history).
    # Changing the selected score abandons an unsaved selection.
    # ============================================================================
    trig = ctx.triggered_id
    off = {"on": False, "pids": []}
    if trig == "persp-selected":
        return (off, no_update) if edit.get("on") else (no_update, no_update)
    if not _real_click():
        return no_update, no_update
    name = trig.get("name") if trig.get("type") == "pbtn" else None
    if trig.get("type") == "pbtn" and name not in ("gear", "save", "cancel"):
        return no_update, no_update          # the panel's × and the drawer's × are not ours
    cells = latest_scores(data.load_theme_scores())
    row = cells.get(f"{selected['col']}|{selected['sub']}") if selected else None
    if row is None:
        return off, no_update
    if name == "gear":
        return ({"on": True, "pids": list(row.passage_ids)} if not edit.get("on") else off), no_update
    if name == "cancel":
        return off, no_update
    if name == "save":
        pids = edit.get("pids") or []
        new = replace(
            row,
            passage_ids=pids,
            best_passage_id=row.best_passage_id if row.best_passage_id in pids else (pids[0] if pids else ""),
            quote_spans={p: s for p, s in row.quote_spans.items() if p in pids},
            status="edited", author="user",
            created=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        data.append_score_row(new)
        return off, (version or 0) + 1
    # pkeep / padd: toggle one passage in the working selection.
    pid = trig["pid"]
    pids = list(edit.get("pids") or [])
    pids.remove(pid) if pid in pids else pids.append(pid)
    return {"on": True, "pids": pids}, no_update


@dash.callback(
    Output("persp-drawer", "data"),
    Input("persp-source-req", "data"),
    Input({"type": "psrc", "pid": ALL}, "n_clicks"),
    Input({"type": "pbtn", "name": ALL}, "n_clicks"),
    State("persp-selected", "data"),
    prevent_initial_call=True,
)
def open_source(source_req, _clicks, _btns, selected):
    # ============================================================================
    # WHICH PASSAGE THE TRANSCRIPT DRAWER SHOWS: from the hover box's "View source →",
    # from a source card's "View source →", or closed by the drawer's ×.
    # ============================================================================
    trig = ctx.triggered_id
    cells = latest_scores(data.load_theme_scores())
    if isinstance(trig, dict) and trig.get("type") == "pbtn":
        return None if trig["name"] == "drawer-close" and _real_click() else no_update
    if trig == "persp-source-req":
        if not source_req:
            return no_update
        row = cells.get(source_req["key"])
        if row is None or not row.best_passage_id:
            return no_update
        return {"doc": row.doc_id, "pid": row.best_passage_id,
                "span": row.quote_spans.get(row.best_passage_id)}
    if not _real_click() or not selected:
        return no_update
    row = cells.get(f"{selected['col']}|{selected['sub']}")
    pid = trig["pid"]
    doc = pid.split("#", 1)[0]
    return {"doc": doc, "pid": pid, "span": row.quote_spans.get(pid) if row else None}


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------

@dash.callback(
    Output("persp-table-wrap", "children"),
    Output("persp-stats", "children"),
    Output("persp-filter-banner", "children"),
    Input("persp-expanded", "data"),
    Input("persp-filter", "data"),
    Input("persp-selected", "data"),
    Input("persp-version", "data"),
)
def render_table(expanded, filter_row, selected, _version):
    # ============================================================================
    # THE TABLE, from the ledger and the Stores. Row order is the taxonomy's; a theme
    # row is followed by its sub-themes when expanded. With a filter set, only the
    # columns that scored that row (or any of a theme's sub-themes) are drawn.
    # ============================================================================
    expanded = set(expanded or [])
    cells = latest_scores(data.load_theme_scores())
    themes, sub_name, _ = _taxonomy()
    theme_name = {t["id"]: t["name"] for t in themes}
    subs_of = {t["id"]: [s["id"] for s in t["sub_themes"]] for t in themes}
    all_cols = _columns(cells)
    columns = all_cols
    if filter_row:
        wanted = subs_of.get(filter_row, [filter_row])
        columns = [c for c in columns if any(f"{c['key']}|{s}" in cells for s in wanted)]
    sel_key = f"{selected['col']}|{selected['sub']}" if selected else None

    header = html.Tr([html.Th("Theme", className="persp-corner")] + [
        html.Th(className="persp-colhead", title=c["title"], children=[
            html.Div(c["commentator"], className="persp-who"),
            html.Div(c["house"], className="persp-house"),
            html.Div(f"{c['source']} · {_short_date(c['date'])}", className="persp-when"),
        ]) for c in columns
    ])

    def score_cell(col, sub_ids, is_theme):
        if is_theme:
            val, row = theme_rollup(cells, col["key"], sub_ids), None
        else:
            row = cells.get(f"{col['key']}|{sub_ids[0]}")
            val = row.score if row else None
        # No score: a plain white box with nothing in it.
        if val is None:
            return html.Td(className="persp-cell")
        bg, ink = score_colour(val)
        key = f"{col['key']}|{'theme:' + sub_ids[0] if is_theme else sub_ids[0]}"
        attrs = {}
        if row is not None:
            best = _quoted_words(row, row.best_passage_id) if row.best_passage_id else ""
            attrs = {"data-tip-head": f"{row.commentator} · {sub_name[row.sub_theme_id]} · {_fmt(row.score)}",
                     "data-tip-summary": row.summary,
                     "data-tip-quote": best,
                     "data-cell-key": row.cell_key}
        return html.Td(className="persp-cell", children=html.Div(
            _fmt(val), id={"type": "pcell", "key": key}, n_clicks=0,
            className="persp-chip" + (" persp-rollup" if is_theme else "")
                      + (" persp-chip-selected" if key == sel_key else ""),
            style={"backgroundColor": bg, "color": ink}, **attrs,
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
    docs = {r.doc_id for r in cells.values()}
    dates = sorted(r.doc_date for r in cells.values())
    stats = (f"{len(cells)} scores · {len(all_cols)} commentator-calls · {len(docs)} calls · "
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
    Input("persp-edit", "data"),
    Input("persp-version", "data"),
)
def render_panel(selected, edit, _version):
    # ============================================================================
    # THE QUESTION PANEL (Junior-style): question title, interviewee dropdown, then
    # Response, Justification and Sources. In selection mode (gear on) every candidate
    # source shows a tick box, and Save / Cancel appear.
    # ============================================================================
    if not selected:
        return [], "persp-panel"
    cells = latest_scores(data.load_theme_scores())
    _, sub_name, theme_of = _taxonomy()
    sub = selected["sub"]
    row = cells.get(f"{selected['col']}|{sub}")
    if row is None:
        return [html.Div("This score is no longer in the ledger.", className="qp-empty")], "persp-panel persp-panel-open"

    # Everyone who answered this question, oldest call first: the dropdown's options.
    answered = sorted((r for r in cells.values() if r.sub_theme_id == sub), key=lambda r: (r.doc_date, r.commentator))
    options = [{"label": f"{r.commentator} · {r.house} · {_short_date(r.doc_date)}   ({_fmt(r.score)})",
                "value": r.column_key} for r in answered]
    info = data.commentator_info(row.commentator)
    bg, ink = score_colour(row.score)

    editing = bool(edit and edit.get("on"))
    working = list(edit.get("pids") or []) if editing else list(row.passage_ids)
    # In selection mode show every source that is or was selected, so an unticked one can be re-ticked.
    shown = list(dict.fromkeys(list(row.passage_ids) + working)) if editing else working

    cards = []
    for pid in shown:
        on = pid in working
        quote = _quoted_words(row, pid)
        top = [html.Div(f"“{quote}”", className="qp-quote")]
        if editing:
            top.insert(0, html.Button("✓" if on else "", id={"type": "pkeep", "pid": pid}, n_clicks=0,
                                      className="qp-tick" + (" qp-tick-on" if on else ""),
                                      title="Use this passage as a source"))
        cards.append(html.Div(className="qp-source" + ("" if on else " qp-source-off"), children=[
            html.Div(top, className="qp-source-top"),
            html.Div(className="qp-source-foot", children=[
                html.Span(f"{row.commentator} · {_SOURCE_SHORT.get(row.source_label, row.source_label)} · "
                          f"{_short_date(row.doc_date)}", className="qp-source-meta"),
                html.Button("View source →", id={"type": "psrc", "pid": pid}, n_clicks=0, className="qp-view"),
            ]),
        ]))

    sources_head = html.Div(className="qp-sources-head", children=[
        html.Span(f"Sources ({len(working)})"),
        html.Button("", id={"type": "pbtn", "name": "gear"}, n_clicks=0, title="Select sources",
                    className="qp-gear" + (" qp-gear-on" if editing else "")),
    ])
    edit_bar = html.Div(className="qp-editbar", style={} if editing else {"display": "none"}, children=[
        html.Span("Tick the sources to keep, or open “View source →” and add passages from the call."),
        html.Div([html.Button("Cancel", id={"type": "pbtn", "name": "cancel"}, n_clicks=0, className="qp-btn"),
                  html.Button("Save sources", id={"type": "pbtn", "name": "save"}, n_clicks=0, className="qp-btn qp-btn-primary")]),
    ])

    return [
        html.Div(className="qp-head", children=[
            html.Div([
                html.Div(theme_of[sub]["name"], className="qp-crumb"),
                html.Div(sub_name[sub], className="qp-question"),
            ]),
            html.Button("×", id={"type": "pbtn", "name": "close-panel"}, n_clicks=0, className="qp-close", title="Close"),
        ]),
        html.Div(f"Interviewee ({len(options)} answered)", className="qp-label"),
        dcc.Dropdown(id={"type": "pwho", "i": 0}, options=options, value=row.column_key, clearable=False,
                     searchable=False, className="qp-dropdown"),
        html.Div(className="qp-person", children=[
            html.Div(" · ".join(x for x in [info.get("role", ""), info.get("company") or row.house] if x)),
            html.Div(f"{row.source_label} · {_short_date(row.doc_date)} · {row.doc_title}", className="qp-muted"),
        ]),
        html.Div(className="qp-box", children=[
            html.Div("Response", className="qp-box-title"),
            html.Div(className="qp-response", children=[
                html.Span(_fmt(row.score), className="qp-score", style={"backgroundColor": bg, "color": ink}),
                html.Div([
                    html.Div(f"Horizon: {_HORIZON_LABEL.get(row.horizon, row.horizon)}"),
                    html.Div(f"Extraction confidence: {row.confidence}", className="qp-muted"),
                ]),
            ]),
        ]),
        html.Div(className="qp-box", children=[
            html.Div("Justification", className="qp-box-title"),
            html.P(row.summary, className="qp-justification"),
        ]),
        html.Div(className="qp-box", children=[sources_head, edit_bar, *cards]),
    ], "persp-panel persp-panel-open"


@dash.callback(
    Output("persp-drawer-box", "children"),
    Output("persp-drawer-box", "className"),
    Input("persp-drawer", "data"),
    Input("persp-edit", "data"),
)
def render_drawer(drawer, edit):
    # ============================================================================
    # THE TRANSCRIPT DRAWER: the whole call, scrolled to the quote (perspectives.js
    # scrolls `.src-target` into view whenever a new one is drawn). In selection
    # mode every passage can be added as a source.
    # ============================================================================
    if not drawer:
        return [], "src-drawer"
    doc_id = drawer["doc"]
    meta = data.load_document(doc_id) or {}
    editing = bool(edit and edit.get("on"))
    when = str(meta.get("published", ""))[:16].replace("T", " ")
    return [
        html.Div(className="src-head", children=[
            html.Div([
                html.Div(meta.get("show", ""), className="src-show"),
                html.Div(meta.get("title", doc_id), className="src-title"),
                html.Div(f"{when} UTC" if when else "", className="src-when"),
            ]),
            html.Div([
                dcc.Link("Open call ↗", href=f"/call?doc={doc_id}&p={drawer['pid'].split('#')[-1]}",
                         className="src-open"),
                html.Button("×", id={"type": "pbtn", "name": "drawer-close"}, n_clicks=0, className="qp-close", title="Close"),
            ], className="src-head-actions"),
        ]),
        html.Div(render_transcript(doc_id, target_pid=drawer["pid"], span=drawer.get("span"),
                                   edit_pids=(edit.get("pids") if editing else None)),
                 className="src-body"),
    ], "src-drawer src-drawer-open"
