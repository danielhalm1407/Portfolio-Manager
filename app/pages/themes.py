"""Theme perspectives (path "/themes"): each commentator's view on each theme, scored -100..+100.

============================================================================
LAYOUT AND STATE — spec: app/research_pages.md · plan: .claude/plans/theme-scoring-console.md
============================================================================
An interview-tracker grid (modelled on Junior.ai), transposed: the QUESTIONS are rows and the
INTERVIEWEES are columns.

  rows        themes from config/research_themes.yaml, each expandable (▸) into sub-themes.
  summary     four columns before the commentators: Overall (mean, n, range), Bear / Base /
              Bull (the most negative, median and most positive view; stated numbers shown).
  columns     one commentator in one call. Chips run dark red (-100) through white to deep
              green (+100); a theme row shows the commentator's mean over their sub-themes.
  hover       summary and exact quote, with "View source →".
  sidebar     right-docked. Tabs: Summary (computed summary, confidence, approvals, distribution,
              stated numbers, quote bank) and Interviewee (searchable dropdown, ↑ ↓, response
              with Approve and flag, justification, sources with the question in bold, Edit
              sources).
  call view   "View source" opens the whole call at the far right, scrolled to the quote; the
              sidebar moves to its left so both stay visible.

The grid fills the page under the nav bar; only the nav and the two sidebars are navy.

State lives in Stores; each Store has exactly one controller callback, and every view is drawn
from the Stores alone. Every write appends to the ledger (data/processed/theme_scores/), never
rewrites it. Data comes from app/console_data.py and nowhere else.
============================================================================
"""

from __future__ import annotations

import statistics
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
from components.transcript import question_before, render_transcript  # noqa: E402
from portutils.research.scores import is_approved, latest_scores, score_colour, theme_rollup  # noqa: E402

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
_CONF_DOTS = {"high": "●●●", "medium": "●●○", "low": "●○○"}

# Score buckets for the distribution chart: (label, low, high, colour score used for the bar).
_BUCKETS = [("Strong bull", 60, 100, 80), ("Bull", 20, 59, 40), ("Neutral", -19, 19, 0),
            ("Bear", -59, -20, -40), ("Strong bear", -100, -60, -80)]


# ---------------------------------------------------------------------------
# Helpers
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


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _passage(row, pid: str) -> str:
    return data.load_passage_texts(row.doc_id).get(pid, _MISSING)


def _quoted_words(row, pid: str) -> str:
    """The quoted words inside a passage (stored offsets), else the passage itself, trimmed."""
    text = _passage(row, pid)
    span = row.quote_spans.get(pid)
    if text == _MISSING or not span:
        return _trim(text, 260)
    return text[span[0]:span[1]]


def _highlighted(row, pid: str):
    """The passage with the quoted words marked, for a source card."""
    text = _passage(row, pid)
    span = row.quote_spans.get(pid)
    if text == _MISSING or not span:
        return text
    s, e = span
    return [text[:s], html.Mark(text[s:e], className="src-mark"), text[e:]]


def _outcome_text(o: dict) -> str:
    """'10–15 % equity return, 2027' / '7.25 % yield' / '≥ 10,000 KOSPI level'."""
    if not o:
        return ""

    def n(x):
        return f"{x:,.0f}" if abs(x) >= 1000 else f"{x:g}"

    lo, mid, hi, unit = o.get("low"), o.get("mid"), o.get("high"), o.get("unit", "")
    if lo is not None and hi is not None:
        core = f"{n(lo)}–{n(hi)}"
    elif mid is not None:
        core = n(mid)
    elif lo is not None:
        core = f"≥ {n(lo)}"
    else:
        core = f"≤ {n(hi)}"
    return f"{core} {unit}".strip()


def _taxonomy():
    themes = data.research_themes()
    sub_name = {s["id"]: s["name"] for t in themes for s in t["sub_themes"]}
    theme_of = {s["id"]: t for t in themes for s in t["sub_themes"]}
    subs_of = {t["id"]: [s["id"] for s in t["sub_themes"]] for t in themes}
    return themes, sub_name, theme_of, subs_of


def _row_name(row_id: str) -> tuple[str, str]:
    """(crumb, question) for a theme or sub-theme row id."""
    themes, sub_name, theme_of, _ = _taxonomy()
    if row_id in sub_name:
        return theme_of[row_id]["name"], sub_name[row_id]
    t = next(t for t in themes if t["id"] == row_id)
    return "Theme", t["name"]


def _answers(cells: dict, row_id: str) -> list:
    """Every score answering a row, oldest call first: one sub-theme, or all of a theme's."""
    _, _, _, subs_of = _taxonomy()
    subs = subs_of.get(row_id, [row_id])
    return sorted((r for r in cells.values() if r.sub_theme_id in subs),
                  key=lambda r: (r.doc_date, r.commentator, r.sub_theme_id))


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


def _chip(val, extra_cls="", **kw):
    bg, ink = score_colour(val)
    return html.Div(_fmt(val), className="persp-chip " + extra_cls, style={"backgroundColor": bg, "color": ink}, **kw)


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
        dcc.Store(id="persp-density", data="comfortable"),
        dcc.Store(id="persp-source-req", data=None),   # written by assets/perspectives.js
        # Toolbar: the grid's own first row, like an interview tracker's view bar.
        html.Div(className="persp-toolbar", children=[
            html.Div(className="tb-left", children=[
                html.Span("Theme perspectives", className="tb-title"),
                html.Span(id="persp-stats", className="tb-stats"),
            ]),
            html.Div(className="tb-mid", children=[
                html.Button("Expand all", id={"type": "ptool", "name": "expand"}, n_clicks=0, className="tb-btn"),
                html.Button("Collapse all", id={"type": "ptool", "name": "collapse"}, n_clicks=0, className="tb-btn"),
                html.Button("Density", id={"type": "ptool", "name": "density"}, n_clicks=0, className="tb-btn tb-density"),
                html.Div(id="persp-filter-banner", className="tb-filter"),
            ]),
            html.Div(className="persp-legend", children=[
                html.Span("−100"), html.Div(className="persp-legend-bar"), html.Span("+100"),
            ]),
        ]),
        html.Div(id="persp-table-wrap", className="persp-table-wrap"),
        html.Div(id="persp-panel", className="persp-panel"),
        html.Div(id="persp-drawer-box", className="src-drawer"),
        # The hover box lives outside the scrolling grid; perspectives.js moves and fills it.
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
    Output("persp-density", "data"),
    Input({"type": "ptoggle", "theme": ALL}, "n_clicks"),
    Input({"type": "ptool", "name": ALL}, "n_clicks"),
    State("persp-expanded", "data"),
    State("persp-density", "data"),
    prevent_initial_call=True,
)
def toolbar(_toggles, _tools, expanded, density):
    # Row expansion (one theme, or all / none from the toolbar) and the density switch.
    if not _real_click():
        return no_update, no_update
    trig = ctx.triggered_id
    if trig["type"] == "ptool":
        if trig["name"] == "expand":
            return [t["id"] for t in data.research_themes()], no_update
        if trig["name"] == "collapse":
            return [], no_update
        return no_update, ("compact" if density == "comfortable" else "comfortable")
    theme = trig["theme"]
    expanded = list(expanded or [])
    expanded.remove(theme) if theme in expanded else expanded.append(theme)
    return expanded, no_update


@dash.callback(
    Output("persp-filter", "data"),
    Input({"type": "pfilter", "row": ALL}, "n_clicks"),
    Input({"type": "ptool", "name": ALL}, "n_clicks"),
    State("persp-filter", "data"),
    prevent_initial_call=True,
)
def set_filter(_clicks, _tools, current):
    if not _real_click():
        return no_update
    trig = ctx.triggered_id
    if trig["type"] == "ptool":
        return None if trig["name"] == "clear-filter" else no_update
    row = trig["row"]
    return None if row == current else row     # clicking the active funnel again clears it


@dash.callback(
    Output("persp-selected", "data"),
    Input({"type": "pcell", "key": ALL}, "n_clicks"),
    Input({"type": "psum", "row": ALL, "case": ALL}, "n_clicks"),
    Input({"type": "pqb", "key": ALL}, "n_clicks"),
    Input({"type": "pwho", "i": ALL}, "value"),
    Input({"type": "pbtn", "name": ALL}, "n_clicks"),
    Input("persp-source-req", "data"),
    State("persp-selected", "data"),
    prevent_initial_call=True,
)
def select(_cells, _sums, _qb, _who, _btns, source_req, current):
    # ============================================================================
    # WHAT THE SIDEBAR SHOWS: {"row": question id, "key": "col|sub", "tab": summary|who}.
    #   commentator chip   -> that answer (a theme-row chip: their first sub-theme answer)
    #   Overall cell       -> the question's Summary tab
    #   Bear / Base / Bull -> the Interviewee tab on that view
    #   dropdown, ↑ ↓      -> another answer to the same question
    #   quote bank item    -> the Interviewee tab on that answer
    # ============================================================================
    trig = ctx.triggered_id
    cells = latest_scores(data.load_theme_scores())
    _, _, theme_of, subs_of = _taxonomy()

    if trig == "persp-source-req":
        if not source_req or source_req["key"] not in cells:
            return no_update
        sub = source_req["key"].rsplit("|", 1)[1]
        return {"row": sub, "key": source_req["key"], "tab": "who"}
    if trig.get("type") == "pwho":
        key = ctx.triggered[0]["value"]
        if not key or not current or key == current.get("key"):
            return no_update
        return {**current, "key": key, "tab": "who"}
    if not _real_click():
        return no_update
    t = trig["type"]
    if t == "pbtn":
        name = trig["name"]
        if name == "close-panel":
            return None
        if not current:
            return no_update
        if name in ("tab-summary", "tab-who"):
            return {**current, "tab": "summary" if name == "tab-summary" else "who"}
        if name in ("prev", "next"):
            answers = [r.cell_key for r in _answers(cells, current["row"])]
            if not answers:
                return no_update
            i = answers.index(current["key"]) if current.get("key") in answers else -1
            i = (i + (1 if name == "next" else -1)) % len(answers)
            return {**current, "key": answers[i], "tab": "who"}
        return no_update
    if t == "pqb":
        return {**current, "key": trig["key"], "tab": "who"}
    if t == "psum":
        answers = _answers(cells, trig["row"])
        if not answers:
            return no_update
        if trig["case"] == "overall":
            return {"row": trig["row"], "key": answers[0].cell_key, "tab": "summary"}
        pick = {"bear": min(answers, key=lambda r: r.score), "bull": max(answers, key=lambda r: r.score),
                "base": sorted(answers, key=lambda r: r.score)[(len(answers) - 1) // 2]}[trig["case"]]
        return {"row": trig["row"], "key": pick.cell_key, "tab": "who"}
    # pcell: a commentator chip.
    col, last = trig["key"].rsplit("|", 1)
    if last.startswith("theme:"):
        theme = theme_of[last[6:]]
        sub = next(s for s in subs_of[theme["id"]] if f"{col}|{s}" in cells)
        return {"row": theme["id"], "key": f"{col}|{sub}", "tab": "who"}
    return {"row": last, "key": trig["key"], "tab": "who"}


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
def write_controller(_btns, _keep, _add, _sel_in, edit, version, selected):
    # ============================================================================
    # EVERY WRITE: source selection (gear / tick / add / save / cancel), Approve,
    # Approve all, and the flag. Writes append a ledger row (status or sources
    # changed, created now); the old row stays as history. Changing the selected
    # answer abandons an unsaved source selection.
    # ============================================================================
    trig = ctx.triggered_id
    off = {"on": False, "pids": []}
    if trig == "persp-selected":
        return (off, no_update) if edit.get("on") else (no_update, no_update)
    if not _real_click():
        return no_update, no_update
    cells = latest_scores(data.load_theme_scores())
    name = trig.get("name") if trig.get("type") == "pbtn" else None
    if trig.get("type") == "pbtn" and name not in ("gear", "save", "cancel", "approve", "approve-all", "flag"):
        return no_update, no_update          # navigation buttons belong to select()
    if name == "approve-all":
        for r in _answers(cells, selected["row"]):
            if not is_approved(r):
                data.append_score_row(replace(r, status="accepted", author="user", created=_now()))
        return no_update, (version or 0) + 1
    row = cells.get(selected["key"]) if selected else None
    if row is None:
        return off, no_update
    if name == "approve":
        data.append_score_row(replace(row, status="proposed" if is_approved(row) else "accepted",
                                      author="user", created=_now()))
        return no_update, (version or 0) + 1
    if name == "flag":
        data.append_score_row(replace(row, flagged=not row.flagged, created=_now()))
        return no_update, (version or 0) + 1
    if name == "gear":
        return ({"on": True, "pids": list(row.passage_ids)} if not edit.get("on") else off), no_update
    if name == "cancel":
        return off, no_update
    if name == "save":
        pids = edit.get("pids") or []
        data.append_score_row(replace(
            row, passage_ids=pids,
            best_passage_id=row.best_passage_id if row.best_passage_id in pids else (pids[0] if pids else ""),
            quote_spans={p: s for p, s in row.quote_spans.items() if p in pids},
            status="edited", author="user", created=_now()))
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
    # Which passage the call view shows: hover box or source card "View source", or closed by ×.
    trig = ctx.triggered_id
    cells = latest_scores(data.load_theme_scores())
    if isinstance(trig, dict) and trig.get("type") == "pbtn":
        return None if trig["name"] in ("drawer-close", "close-panel") and _real_click() else no_update
    if trig == "persp-source-req":
        row = cells.get((source_req or {}).get("key"))
        if row is None or not row.best_passage_id:
            return no_update
        return {"doc": row.doc_id, "pid": row.best_passage_id, "span": row.quote_spans.get(row.best_passage_id),
                "who": row.commentator}
    if not _real_click() or not selected:
        return no_update
    row = cells.get(selected["key"])
    pid = trig["pid"]
    return {"doc": pid.split("#", 1)[0], "pid": pid, "span": row.quote_spans.get(pid) if row else None,
            "who": row.commentator if row else None}


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------

@dash.callback(
    Output("persp-table-wrap", "children"),
    Output("persp-table-wrap", "className"),
    Output("persp-stats", "children"),
    Output("persp-filter-banner", "children"),
    Input("persp-expanded", "data"),
    Input("persp-filter", "data"),
    Input("persp-selected", "data"),
    Input("persp-version", "data"),
    Input("persp-density", "data"),
)
def render_table(expanded, filter_row, selected, _version, density):
    # ============================================================================
    # THE GRID. Column groups: the question, the Summary block (Overall, Bear, Base,
    # Bull), then one column per commentator-call. With a filter set, only the
    # commentators who scored that row (or any of a theme's sub-themes) are drawn.
    # ============================================================================
    expanded = set(expanded or [])
    cells = latest_scores(data.load_theme_scores())
    themes, sub_name, _, subs_of = _taxonomy()
    theme_name = {t["id"]: t["name"] for t in themes}
    all_cols = _columns(cells)
    columns = all_cols
    if filter_row:
        wanted = subs_of.get(filter_row, [filter_row])
        columns = [c for c in columns if any(f"{c['key']}|{s}" in cells for s in wanted)]
    sel_key = selected.get("key") if selected else None
    sel_row = selected.get("row") if selected else None

    group = html.Tr(className="persp-group-row", children=[
        html.Th("", className="persp-corner persp-group"),
        html.Th("Summary", colSpan=4, className="persp-group persp-sumgroup"),
        html.Th(f"Commentators ({len(columns)})", colSpan=max(len(columns), 1), className="persp-group"),
    ])
    header = html.Tr([html.Th("Question", className="persp-corner")]
                     + [html.Th(h, className="persp-sumhead" + (" persp-sumhead-first" if h == "Overall" else ""))
                        for h in ("Overall", "Bear", "Base", "Bull")]
                     + [html.Th(className="persp-colhead", title=c["title"], children=[
                         html.Div(c["commentator"], className="persp-who"),
                         html.Div(c["house"], className="persp-house"),
                         html.Div(f"{c['source']} · {_short_date(c['date'])}", className="persp-when"),
                     ]) for c in columns])

    def summary_cells(row_id):
        answers = _answers(cells, row_id)
        if not answers:
            return [html.Td(className="persp-sumcell" + (" persp-sumcell-first" if i == 0 else "")) for i in range(4)]
        scores = [r.score for r in answers]
        mean = sum(scores) / len(scores)
        lo, hi = min(scores), max(scores)
        # The range bar spans -100..+100; the filled part is min..max, the tick is the mean.
        left, width = (lo + 100) / 2, max((hi - lo) / 2, 1)
        overall = html.Td(className="persp-sumcell persp-sumcell-first", children=html.Div(
            id={"type": "psum", "row": row_id, "case": "overall"}, n_clicks=0, className="persp-sum", children=[
                html.Div([_chip(mean, "persp-chip-inline"), html.Span(f"n={len(scores)}", className="persp-sum-n")],
                         className="persp-sum-top"),
                html.Div(className="persp-range", children=[
                    html.Div(className="persp-range-fill", style={"left": f"{left}%", "width": f"{width}%"}),
                    html.Div(className="persp-range-mean", style={"left": f"{(mean + 100) / 2}%"}),
                ]),
                html.Div(f"{_fmt(lo)} to {_fmt(hi)}", className="persp-sum-sub"),
            ]))
        ordered = sorted(answers, key=lambda r: r.score)
        picks = {"bear": ordered[0], "base": ordered[(len(ordered) - 1) // 2], "bull": ordered[-1]}
        out = [overall]
        for case in ("bear", "base", "bull"):
            r = picks[case]
            stated = _outcome_text(r.outcome)
            out.append(html.Td(className="persp-sumcell", children=html.Div(
                id={"type": "psum", "row": row_id, "case": case}, n_clicks=0, className="persp-sum", children=[
                    html.Div([_chip(r.score, "persp-chip-inline")], className="persp-sum-top"),
                    html.Div(r.commentator, className="persp-sum-sub"),
                    html.Div(stated, className="persp-sum-num") if stated else None,
                ])))
        return out

    def score_cell(col, sub_ids, is_theme):
        if is_theme:
            val, row = theme_rollup(cells, col["key"], sub_ids), None
        else:
            row = cells.get(f"{col['key']}|{sub_ids[0]}")
            val = row.score if row else None
        if val is None:
            return html.Td(className="persp-cell")      # no score: a plain white box
        key = f"{col['key']}|{'theme:' + sub_ids[0] if is_theme else sub_ids[0]}"
        attrs = {}
        if row is not None:
            best = _quoted_words(row, row.best_passage_id) if row.best_passage_id else ""
            attrs = {"data-tip-head": f"{row.commentator} · {sub_name[row.sub_theme_id]} · {_fmt(row.score)}",
                     "data-tip-summary": row.summary, "data-tip-quote": best, "data-cell-key": row.cell_key}
        selected_here = (row is not None and key == sel_key) or (is_theme and sel_row == sub_ids and False)
        marks = []
        if row is not None and row.flagged:
            marks.append(html.Span("⚑", className="persp-flag-mark"))
        if row is not None and not is_approved(row):
            marks.append(html.Span("●", className="persp-unapproved-mark", title="Not yet approved"))
        return html.Td(className="persp-cell", children=[
            _chip(val, ("persp-rollup" if is_theme else "") + (" persp-chip-selected" if selected_here else ""),
                  id={"type": "pcell", "key": key}, n_clicks=0, **attrs),
            *marks,
        ])

    def filter_button(row_id):
        return html.Button("", id={"type": "pfilter", "row": row_id}, n_clicks=0,
                           title="Show only commentators who answered this question",
                           className="persp-filter" + (" persp-filter-on" if row_id == filter_row else ""))

    body = []
    for t in themes:
        tid, sub_ids = t["id"], subs_of[t["id"]]
        open_ = tid in expanded
        body.append(html.Tr(className="persp-theme-row" + (" persp-row-selected" if sel_row == tid else ""), children=[
            html.Th(className="persp-rowhead persp-theme", children=[
                html.Button("▾" if open_ else "▸", id={"type": "ptoggle", "theme": tid}, n_clicks=0,
                            className="persp-toggle"),
                html.Span(t["name"], className="persp-label"),
                html.Span(str(len(_answers(cells, tid))), className="persp-count", title="Answers"),
                filter_button(tid),
            ]),
            *summary_cells(tid),
        ] + [score_cell(c, sub_ids, True) for c in columns]))
        if open_:
            for s in t["sub_themes"]:
                body.append(html.Tr(className="persp-sub-row" + (" persp-row-selected" if sel_row == s["id"] else ""), children=[
                    html.Th(className="persp-rowhead persp-sub", children=[
                        html.Span(s["name"], className="persp-label"),
                        filter_button(s["id"]),
                    ]),
                    *summary_cells(s["id"]),
                ] + [score_cell(c, [s["id"]], False) for c in columns]))

    table = html.Table(className="persp-table", children=[html.Thead([group, header]), html.Tbody(body)])
    docs = {r.doc_id for r in cells.values()}
    dates = sorted(r.doc_date for r in cells.values())
    stats = (f"{len(cells)} answers · {len(all_cols)} commentator-calls · {len(docs)} calls · "
             f"{_short_date(dates[0])} – {_short_date(dates[-1])}") if dates else "No scores yet"
    banner = html.Div(className="tb-chip", style={} if filter_row else {"display": "none"}, children=[
        html.Span(f"Filter: {theme_name.get(filter_row) or sub_name.get(filter_row, '')} "
                  f"· {len(columns)}/{len(all_cols)}"),
        html.Button("×", id={"type": "ptool", "name": "clear-filter"}, n_clicks=0, className="tb-chip-x"),
    ])
    return table, f"persp-table-wrap density-{density}", stats, banner


def _tabs(selected, n_answers):
    # Summary | Interviewee ▾-style tab bar with ↑ ↓ to step through the answers, and the flag.
    tab = selected.get("tab", "who")
    return html.Div(className="qp-tabs", children=[
        html.Button("Summary", id={"type": "pbtn", "name": "tab-summary"}, n_clicks=0,
                    className="qp-tab" + (" qp-tab-on" if tab == "summary" else "")),
        html.Button(f"Interviewee ({n_answers})", id={"type": "pbtn", "name": "tab-who"}, n_clicks=0,
                    className="qp-tab" + (" qp-tab-on" if tab == "who" else "")),
        html.Div(className="qp-tabs-right", children=[
            html.Button("↑", id={"type": "pbtn", "name": "prev"}, n_clicks=0, className="qp-arrow", title="Previous interviewee"),
            html.Button("↓", id={"type": "pbtn", "name": "next"}, n_clicks=0, className="qp-arrow", title="Next interviewee"),
        ]),
    ])


def _summary_tab(cells, row_id, answers):
    # ============================================================================
    # THE QUESTION'S SUMMARY: confidence, approvals, a computed summary, the score
    # distribution, stated numbers, and the quote bank (one best quote per answer).
    # ============================================================================
    sub_name = _taxonomy()[1]
    scores = [r.score for r in answers]
    mean = sum(scores) / len(scores)
    approved = sum(1 for r in answers if is_approved(r))
    conf = {c: sum(1 for r in answers if r.confidence == c) for c in ("high", "medium", "low")}
    bull, bear = max(answers, key=lambda r: r.score), min(answers, key=lambda r: r.score)
    houses = len({r.house for r in answers})
    lean = "bullish" if mean >= 20 else "bearish" if mean <= -20 else "mixed"
    summary = (f"{len(answers)} views from {len({r.commentator for r in answers})} commentators at {houses} "
               f"firms; on balance {lean} (mean {_fmt(mean)}, median {_fmt(statistics.median(scores))}). "
               f"Most bullish: {bull.commentator} ({_fmt(bull.score)}), {bull.summary[0].lower() + bull.summary[1:]} "
               f"Most bearish: {bear.commentator} ({_fmt(bear.score)}), {bear.summary[0].lower() + bear.summary[1:]}")
    if len(answers) == 1:
        summary = f"One view so far: {bull.commentator} ({_fmt(bull.score)}). {bull.summary}"

    dist = []
    for label, lo, hi, colour_at in _BUCKETS:
        n = sum(1 for s in scores if lo <= s <= hi)
        bg, _ = score_colour(colour_at)
        dist.append(html.Div(className="qp-dist-row", children=[
            html.Span(label, className="qp-dist-label"),
            html.Div(className="qp-dist-track", children=html.Div(
                className="qp-dist-bar", style={"width": f"{100 * n / len(scores)}%", "backgroundColor": bg})),
            html.Span(str(n), className="qp-dist-n"),
        ]))

    stated = [r for r in answers if r.outcome]
    quote_bank = []
    for r in answers:
        if not r.best_passage_id:
            continue
        bg, ink = score_colour(r.score)
        quote_bank.append(html.Div(id={"type": "pqb", "key": r.cell_key}, n_clicks=0, className="qp-qb-item", children=[
            html.Div([html.Span(_fmt(r.score), className="qp-badge", style={"backgroundColor": bg, "color": ink}),
                      html.Span(f"{r.commentator} · {_short_date(r.doc_date)}", className="qp-qb-who"),
                      html.Span(sub_name[r.sub_theme_id], className="qp-muted qp-qb-sub")]),
            html.Div(f"“{_quoted_words(r, r.best_passage_id)}”", className="qp-quote"),
        ]))

    return [
        html.Div(className="qp-box", children=[
            html.Div("Confidence", className="qp-box-title"),
            html.Div(className="qp-conf", children=[
                html.Span([html.Span(_CONF_DOTS[c], className=f"qp-dots qp-dots-{c}"), f" {c.title()} ({conf[c]})"],
                          className="qp-pill") for c in ("high", "medium", "low") if conf[c]]),
            html.Div(className="qp-approve-row", children=[
                html.Button("✓ Approve all", id={"type": "pbtn", "name": "approve-all"}, n_clicks=0,
                            className="qp-btn qp-btn-primary", disabled=approved == len(answers)),
                html.Span(f"{approved}/{len(answers)} approved", className="qp-muted"),
            ]),
        ]),
        html.Div(className="qp-box", children=[
            html.Div("Summary", className="qp-box-title"),
            html.P(summary, className="qp-summary-text"),
            html.Div("Computed from the scores; not model-written.", className="qp-muted qp-small"),
        ]),
        html.Div(className="qp-box", children=[html.Div("Distribution", className="qp-box-title"), *dist]),
        html.Div(className="qp-box", children=[
            html.Div("Stated numbers", className="qp-box-title"),
            *([html.Div(className="qp-stated", children=[
                html.Span(_outcome_text(r.outcome), className="qp-stated-num"),
                html.Span(f"{r.commentator} · {_short_date(r.doc_date)}", className="qp-muted")]) for r in stated]
              or [html.Div("No one put a number on this yet.", className="qp-muted")]),
        ]),
        html.Div(className="qp-box", children=[
            html.Div(f"Quote bank ({len(quote_bank)})", className="qp-box-title"), *quote_bank]),
    ]


def _who_tab(cells, selected, answers, edit):
    # ============================================================================
    # ONE INTERVIEWEE'S ANSWER: dropdown (searchable), person, Response with Approve
    # and flag, Justification, then "Used N sources" with Edit sources and the
    # source cards (the question put to them in bold, their answer with the quote
    # marked, and "View source").
    # ============================================================================
    sub_name = _taxonomy()[1]
    row = cells.get(selected.get("key"))
    if row is None:
        return [html.Div("This answer is no longer in the ledger.", className="qp-muted")]
    many_subs = len({r.sub_theme_id for r in answers}) > 1
    options = [{"label": f"{r.commentator} · {r.house} · {_short_date(r.doc_date)}"
                         + (f" · {sub_name[r.sub_theme_id]}" if many_subs else "") + f"   ({_fmt(r.score)})",
                "value": r.cell_key} for r in answers]
    info = data.commentator_info(row.commentator)
    bg, ink = score_colour(row.score)
    editing = bool(edit and edit.get("on"))
    working = list(edit.get("pids") or []) if editing else list(row.passage_ids)
    shown = list(dict.fromkeys(list(row.passage_ids) + working)) if editing else working

    cards = []
    for pid in shown:
        on = pid in working
        question = question_before(row.doc_id, pid)
        head = [html.Div(question, className="qp-card-q")] if question else []
        tick = [html.Button("✓" if on else "", id={"type": "pkeep", "pid": pid}, n_clicks=0,
                            className="qp-tick" + (" qp-tick-on" if on else ""),
                            title="Use this passage as a source")] if editing else []
        cards.append(html.Div(className="qp-card" + ("" if on else " qp-source-off"), children=[
            html.Div(className="qp-card-top", children=[
                *tick,
                html.Div(head + [html.Div(_highlighted(row, pid), className="qp-card-a")], className="qp-card-body"),
                html.Button("", id={"type": "psrc", "pid": pid}, n_clicks=0, className="qp-eye", title="View source"),
            ]),
        ]))

    approved = is_approved(row)
    return [
        dcc.Dropdown(id={"type": "pwho", "i": 0}, options=options, value=row.cell_key, clearable=False,
                     searchable=True, placeholder="Search name, company, title…", className="qp-dropdown"),
        html.Div(className="qp-person", children=[
            html.Div(row.commentator, className="qp-person-name"),
            html.Div(" · ".join(x for x in [info.get("role", ""), info.get("company") or row.house] if x)),
            html.Div([f"{row.source_label} · {_short_date(row.doc_date)} · ",
                      dcc.Link("View call ↗", href=f"/call?doc={row.doc_id}&who={row.commentator}", className="qp-link")],
                     className="qp-muted"),
        ]),
        html.Div(className="qp-box", children=[
            html.Div(className="qp-box-head", children=[
                html.Span(f"Response · {sub_name[row.sub_theme_id]}", className="qp-box-title"),
                html.Div([
                    html.Button("⚑", id={"type": "pbtn", "name": "flag"}, n_clicks=0,
                                className="qp-flag" + (" qp-flag-on" if row.flagged else ""), title="Flag for review"),
                    html.Button("✓ Approved" if approved else "Approve", id={"type": "pbtn", "name": "approve"},
                                n_clicks=0, className="qp-btn" + (" qp-approved" if approved else " qp-btn-primary")),
                ], className="qp-box-actions"),
            ]),
            html.Div(className="qp-response", children=[
                html.Span(_fmt(row.score), className="qp-score", style={"backgroundColor": bg, "color": ink}),
                html.Div([
                    html.Div(f"Horizon: {_HORIZON_LABEL.get(row.horizon, row.horizon)}"),
                    html.Div([html.Span(_CONF_DOTS.get(row.confidence, ""), className=f"qp-dots qp-dots-{row.confidence}"),
                              f" {row.confidence.title()} confidence"], className="qp-muted"),
                    html.Div(f"Stated: {_outcome_text(row.outcome)}", className="qp-stated-num") if row.outcome else None,
                ]),
            ]),
        ]),
        html.Div(className="qp-box", children=[
            html.Div("Justification", className="qp-box-title"),
            html.P(row.summary, className="qp-justification"),
        ]),
        html.Div(className="qp-sources-head", children=[
            html.Span(f"Used {len(working)} source{'s' if len(working) != 1 else ''}"),
            html.Button([html.Span(className="qp-gear-icon"), "Done" if editing else "Edit sources"],
                        id={"type": "pbtn", "name": "gear"}, n_clicks=0,
                        className="qp-edit-sources" + (" qp-edit-on" if editing else "")),
        ]),
        html.Div(className="qp-editbar", style={} if editing else {"display": "none"}, children=[
            html.Span("Tick the sources to keep, or open a source (eye) and add passages from the call."),
            html.Div([html.Button("Cancel", id={"type": "pbtn", "name": "cancel"}, n_clicks=0, className="qp-btn"),
                      html.Button("Save sources", id={"type": "pbtn", "name": "save"}, n_clicks=0,
                                  className="qp-btn qp-btn-primary")]),
        ]),
        *cards,
    ]


@dash.callback(
    Output("persp-panel", "children"),
    Output("persp-panel", "className"),
    Input("persp-selected", "data"),
    Input("persp-edit", "data"),
    Input("persp-version", "data"),
)
def render_panel(selected, edit, _version):
    if not selected:
        return [], "persp-panel"
    cells = latest_scores(data.load_theme_scores())
    answers = _answers(cells, selected["row"])
    crumb, question = _row_name(selected["row"])
    head = html.Div(className="qp-head", children=[
        html.Div([html.Div(crumb, className="qp-crumb"), html.Div(question, className="qp-question")]),
        html.Button("×", id={"type": "pbtn", "name": "close-panel"}, n_clicks=0, className="qp-close", title="Close"),
    ])
    if not answers:
        return [head, html.Div("No answers to this question yet.", className="qp-muted")], "persp-panel persp-panel-open"
    body = (_summary_tab(cells, selected["row"], answers) if selected.get("tab") == "summary"
            else _who_tab(cells, selected, answers, edit))
    return [head, _tabs(selected, len(answers)), *body], "persp-panel persp-panel-open"


@dash.callback(
    Output("persp-drawer-box", "children"),
    Output("persp-drawer-box", "className"),
    Input("persp-drawer", "data"),
    Input("persp-edit", "data"),
)
def render_drawer(drawer, edit):
    # The call view: the whole call, scrolled to the quote, the interviewee's turns emphasised.
    if not drawer:
        return [], "src-drawer"
    doc_id = drawer["doc"]
    meta = data.load_document(doc_id) or {}
    editing = bool(edit and edit.get("on"))
    when = str(meta.get("published", ""))[:16].replace("T", " ")
    who = drawer.get("who")
    info = data.commentator_info(who) if who else {}
    return [
        html.Div(className="src-head", children=[
            html.Div([
                html.Div(f"Call notes · {when} UTC" if when else "Call notes", className="src-show"),
                html.Div(who or meta.get("title", doc_id), className="src-title"),
                html.Div(" · ".join(x for x in [info.get("role", ""), info.get("company", "")] if x), className="src-when"),
                html.Div(f"{meta.get('show', '')} · {meta.get('title', '')}", className="src-when"),
            ]),
            html.Div([
                dcc.Link("View call ↗", href=f"/call?doc={doc_id}&who={who or ''}&p={drawer['pid'].split('#')[-1]}",
                         className="src-open"),
                html.Button("×", id={"type": "pbtn", "name": "drawer-close"}, n_clicks=0, className="qp-close", title="Close"),
            ], className="src-head-actions"),
        ]),
        html.Div(render_transcript(doc_id, target_pid=drawer["pid"], span=drawer.get("span"),
                                   edit_pids=(edit.get("pids") if editing else None), focus=who),
                 className="src-body"),
    ], "src-drawer src-drawer-open"
