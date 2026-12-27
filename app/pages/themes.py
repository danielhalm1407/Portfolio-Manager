"""Theme perspectives (path "/themes"): each commentator's view on each theme, scored -100..+100.

============================================================================
LAYOUT AND STATE — spec: app/research_pages.md · PAUL phase 17: .paul/phases/17-theme-scoring-console/CONTEXT.md
============================================================================
An interview-tracker grid (modelled on Junior.ai), transposed: the QUESTIONS are rows and the
INTERVIEWEES are columns.

  rows        themes from config/research_themes.yaml, each expandable (▸) into sub-themes.
  summary     an Overall column before the commentators: mean score, n, and a range bar.
  cases       each sub-theme drops down (second ▸) into Bear / Base / Bull case rows: every
              number an expert stated for that question, by bound, with Avg · range when the
              units agree (as an interview tracker's numeric sub-questions).
  columns     one commentator in one call. Chips run dark red (-100) through white to deep
              green (+100); a theme row shows the commentator's mean over their sub-themes.
  hover       summary and exact quote, with "View source →".
  sidebar     right-docked. Tabs: Summary (computed summary, confidence, approvals, distribution,
              stated numbers, quote bank) and the interviewee pill ("✓ Name ⌄", a searchable
              picker card), ↑ ↓, then response with Approve and flag, justification, sources
              with the question in bold, Edit sources.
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
from itertools import groupby
from pathlib import Path

import dash
from dash import ALL, MATCH, Input, Output, State, ctx, dcc, html, no_update

# The app directory on the path, so `console_data` and `components` import the same way whether
# the app is started from the repo root or from app/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import console_data as data  # noqa: E402
from components.transcript import question_before, render_transcript  # noqa: E402
from portutils.research.imputation import anchors, impute, kde  # noqa: E402
from portutils.research.targets import case_value, implied_text  # noqa: E402
from portutils.research.scores import is_approved, latest_scores, score_colour, theme_rollup  # noqa: E402
from portutils.research import jobs  # noqa: E402
from components.job_chip import job_chip, register_job_chip  # noqa: E402
from components import table_view as tv  # noqa: E402
import plotly.graph_objects as go  # noqa: E402

dash.register_page(__name__, path="/themes", name="Themes", title="Theme perspectives")
# The toolbar's scoring-job chip polls under the "persp" prefix; its done store redraws the grid
# when a refresh or an Add calls job lands (components/job_chip.py, plan 17-10).
register_job_chip("persp")

# Short labels for the column headers, keyed by the document's show name.
_SOURCE_SHORT = {
    "Bloomberg Surveillance": "BBG Surveillance",
    "Thoughts on the Market (Morgan Stanley)": "MS Thoughts",
    "The Markets (Goldman Sachs)": "GS The Markets",
    "Reuters Morning Bid Europe": "Morning Bid",
    "Reuters Daily Briefing": "Daily Briefing",
    "Bloomberg Daybreak Europe": "Daybreak Europe",
    "Bloomberg Daybreak Asia": "Daybreak Asia",
}
_HORIZON_LABEL = {"<=3m": "≤ 3 months", "3-12m": "3–12 months", "1-3y": "1–3 years",
                  "structural": "Structural"}
_MISSING = "(quote not available on this machine)"
_CONF_DOTS = {"high": "●●●", "medium": "●●○", "low": "●○○"}


def _dots(conf: str) -> html.Span:
    # Three drawn circles, filled per _CONF_DOTS (17-12 backlog, user 2026-12-19): the ● and ○
    # glyphs render at different sizes in most fonts, so a filled dot looked smaller than a
    # hollow one. CSS circles of one size, filled or outlined, read as three equal dots.
    return html.Span([html.Span(className="qp-dot" + (" qp-dot-on" if ch == "●" else ""))
                      for ch in _CONF_DOTS.get(conf, "")], className=f"qp-dots qp-dots-{conf}")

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


def _model_name(model_id: str) -> str:
    """'Opus 5.5' for a configured model id; the id itself for one no longer in the settings."""
    return next((m["name"] for m in data.config.scoring_models() if m["id"] == model_id), model_id)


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


_CASES = [("bear", "Bear case", "low"), ("base", "Base case", "mid"), ("bull", "Bull case", "high")]


def _num(x) -> str:
    return f"{x:,.0f}" if abs(x) >= 1000 else f"{x:g}"


def _case_value(o: dict, bound: str):
    """The stated number for one bound ('low' / 'mid' / 'high'), or None."""
    return (o or {}).get(bound)


def _case_label(o: dict, bound: str) -> str:
    """Cell text: '12.5%' for percentage units, else the bare number ('75', '10,000')."""
    v = _case_value(o, bound)
    if v is None:
        return ""
    return f"{_num(v)}%" if o.get("unit", "").startswith("%") else _num(v)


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
    # One column per (commentator, document), oldest document first, then source and name. A call
    # with no score yet is one column under the "*" key (components/table_view.py), headed by its
    # title because its speakers are only known once it is scored.
    cols = {}
    for r in cells.values():
        cols.setdefault(r.column_key, {
            "key": r.column_key, "commentator": r.commentator, "house": r.house,
            "date": r.doc_date, "source": _SOURCE_SHORT.get(r.source_label, r.source_label),
            "title": r.doc_title, "scored": True,
        })
    for d in data.unscored_documents({r.doc_id for r in cells.values()}):
        key, show = tv.call_key(d["doc_id"]), str(d.get("show", ""))
        cols[key] = {"key": key, "commentator": d.get("title", ""),
                     "house": "No view found" if d["no_view"] else "Not scored yet",
                     "date": str(d.get("market_date") or d.get("published", ""))[:10],
                     "source": _SOURCE_SHORT.get(show, show), "title": d.get("title", ""), "scored": False}
    return sorted(cols.values(), key=lambda c: (c["date"], c["source"], c["commentator"]))


# ---- Per-row sort and filter (user, 2026-12-14) ----
# Every row (theme, sub-question, Bear / Base / Bull) has a menu that reorders or narrows the
# COMMENTATOR COLUMNS by that row's values, like sorting a spreadsheet by one row. One row drives
# the view at a time; the store holds {row, case, sort, filter}.
_VIEW_SORTS = [("score_desc", "High → low"), ("score_asc", "Low → high"),
               ("date_desc", "Newest call first"), ("date_asc", "Oldest call first")]
_VIEW_FILTERS = [("answered", "Answered only"), ("bull", "Bullish (≥ +20)"), ("bear", "Bearish (≤ −20)"),
                 ("approved", "Approved only"), ("proposed", "Proposed only")]
_CASE_FILTERS = [("answered", "Stated a number")]
_VIEW_LABEL = dict(_VIEW_SORTS + _VIEW_FILTERS)


def _as_view(stored) -> dict | None:
    """The view store as a dict; an older plain row id still means "answered only" on that row."""
    if not stored:
        return None
    if isinstance(stored, str):
        return {"row": stored, "case": "overall", "sort": None, "filter": "answered"}
    return stored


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
        # The call view's "select all shown" tick (17-12): {pids, on, t}, written by perspectives.js.
        dcc.Store(id="persp-src-bulk", data=None),
        dcc.Store(id="persp-hover-pick", data=None),   # a name clicked in a chart hover box (perspectives.js)
        # ---- Column and question pickers (plan 17-10, as in Junior.ai). What they hide lives in
        # `persp-hidden`, in app/main.py since 2026-12-24 because the Calls page writes it too.
        # The table's own view (2026-12-24): which calls, their order, and the most columns to draw.
        dcc.Store(id="persp-table-view", data=dict(tv.DEFAULT_VIEW), storage_type="local"),
        # The refresh button of an EMPTY cell, written by perspectives.js: {key, t}. One moving button
        # serves every empty cell; a Dash button in each would mean thousands of components.
        dcc.Store(id="persp-refresh-req", data=None),
        dcc.Store(id="persp-pick-open", data=None),     # "cols" | "qs" | None: which card is open
        dcc.Store(id="persp-pick-exp", data=[]),        # tree nodes expanded inside the cards
        # Summary saving (plan 17-11): {row, ask, msg, v}; written only by save_summary().
        dcc.Store(id="persp-sum-state", data=None),
        # The justification editor's state (17-12): {key, edit, msg, v}; written by save_justification.
        dcc.Store(id="persp-just-state", data=None),
        # The response editor's state (user, 2026-12-19): {key, edit, msg, v}; written by save_response.
        dcc.Store(id="persp-resp-state", data=None),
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
                # The pickers: a three-rounded-squares icon, then the word (plan 17-10).
                html.Button([html.Span(className="tb-pick-icon"), "Columns"], id={"type": "ppickbtn", "name": "cols"},
                            n_clicks=0, className="tb-btn tb-pick", title="Choose which podcasts, calls and speakers to show"),
                html.Button([html.Span(className="tb-pick-icon"), "Questions"], id={"type": "ppickbtn", "name": "qs"},
                            n_clicks=0, className="tb-btn tb-pick", title="Choose which themes and questions to show"),
                html.Div(id="persp-pick-chip", className="tb-filter"),
                html.Div(id="persp-filter-banner", className="tb-filter"),
            ]),
            # "+ Add calls" and the scoring-job chip, shared with the Calls toolbar; beside them,
            # what the last refresh click did ("Started: …" or why it did not start).
            html.Span(id="persp-refresh-note", className="tb-stats persp-refresh-note"),
            job_chip("persp"),
            html.Div(className="persp-legend", children=[
                html.Span("−100"), html.Div(className="persp-legend-bar"), html.Span("+100"),
            ]),
        ]),
        # The picker card: one at a time, drawn by render_picker under the toolbar.
        html.Div(id="persp-pick-card", className="pick-card"),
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
    Input({"type": "pcase", "sub": ALL}, "n_clicks"),
    Input({"type": "ptool", "name": ALL}, "n_clicks"),
    State("persp-expanded", "data"),
    State("persp-density", "data"),
    prevent_initial_call=True,
)
def toolbar(_toggles, _cases, _tools, expanded, density):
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
    # A theme toggle opens its sub-themes; a case toggle ("cases:<sub>") opens Bear / Base / Bull.
    key = trig["theme"] if trig["type"] == "ptoggle" else f"cases:{trig['sub']}"
    expanded = list(expanded or [])
    expanded.remove(key) if key in expanded else expanded.append(key)
    return expanded, no_update


@dash.callback(
    Output("persp-filter", "data"),
    Input({"type": "pview", "row": ALL, "case": ALL, "op": ALL}, "n_clicks"),
    Input({"type": "ptool", "name": ALL}, "n_clicks"),
    State("persp-filter", "data"),
    prevent_initial_call=True,
)
def set_filter(_clicks, _tools, current):
    # ============================================================================
    # A ROW'S SORT / FILTER MENU. A sort or filter on the row already driving the
    # view combines with what is set there; on another row it starts afresh.
    # Choosing the active option again turns it off; "clear" resets everything.
    # ============================================================================
    if not _real_click():
        return no_update
    trig = ctx.triggered_id
    if trig["type"] == "ptool":
        return None if trig["name"] == "clear-filter" else no_update
    op, cur = trig["op"], _as_view(current)
    if op == "clear":
        return None
    same = cur and cur["row"] == trig["row"] and cur.get("case", "overall") == trig["case"]
    view = dict(cur) if same else {"row": trig["row"], "case": trig["case"], "sort": None, "filter": None}
    key = "sort" if op in dict(_VIEW_SORTS) else "filter"
    view[key] = None if view.get(key) == op else op
    return view if (view["sort"] or view["filter"]) else None


@dash.callback(
    Output("persp-selected", "data"),
    Input({"type": "pcell", "key": ALL}, "n_clicks"),
    Input({"type": "psum", "row": ALL, "case": ALL}, "n_clicks"),
    Input({"type": "pqb", "key": ALL}, "n_clicks"),
    # The chart "who said what" lists and the tick link (2026-12-19): same behaviour as pqb.
    Input({"type": "plist", "list": ALL, "key": ALL}, "n_clicks"),
    Input({"type": "pwho", "key": ALL}, "n_clicks"),
    Input({"type": "pbtn", "name": ALL}, "n_clicks"),
    Input("persp-source-req", "data"),
    # A name clicked inside a chart's hover box (plan 17-11; assets/perspectives.js writes it).
    Input("persp-hover-pick", "data"),
    State("persp-selected", "data"),
    prevent_initial_call=True,
)
def select(_cells, _sums, _qb, _lists, _who, _btns, source_req, hover_pick, current):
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

    if trig == "persp-hover-pick":
        # A name in a chart's hover box: that interviewee's answer, as clicking their cell does.
        key = (hover_pick or {}).get("key")
        if not key or key not in cells:
            return no_update
        return {"row": (current or {}).get("row") or key.rsplit("|", 1)[1], "key": key, "tab": "who"}
    if trig == "persp-source-req":
        if not source_req or source_req["key"] not in cells:
            return no_update
        sub = source_req["key"].rsplit("|", 1)[1]
        return {"row": sub, "key": source_req["key"], "tab": "who"}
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
    if t in ("pqb", "pwho", "plist"):
        # A quote-bank entry or a picker row: the same question, that interviewee.
        return {**current, "key": trig["key"], "tab": "who"}
    if t == "psum":
        # The Overall cell of a question (or of one of its case rows): its Summary tab.
        answers = _answers(cells, trig["row"])
        if not answers:
            return no_update
        # A Bear / Base / Bull cell opens the same Summary focused on its implied returns.
        focus = "returns" if trig.get("case") not in (None, "overall") else None
        return {"row": trig["row"], "key": answers[0].cell_key, "tab": "summary", "focus": focus}
    # pcell: a commentator chip. A case-row value's key is its score cell's key plus "|bound".
    key = trig["key"]
    if key.rsplit("|", 1)[1] in ("low", "mid", "high"):
        key = key.rsplit("|", 1)[0]
        col, sub = key.rsplit("|", 1)
        return {"row": sub, "key": key, "tab": "who"}
    col, last = key.rsplit("|", 1)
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
    # The call view's select-all over the passages its search shows (17-12).
    Input("persp-src-bulk", "data"),
    State("persp-edit", "data"),
    State("persp-version", "data"),
    State("persp-selected", "data"),
    prevent_initial_call=True,
)
def write_controller(_btns, _keep, _add, _sel_in, bulk, edit, version, selected):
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
    if trig == "persp-src-bulk":
        # Select all shown / none shown: add or remove every passage the search left visible.
        if not (edit or {}).get("on") or not bulk:
            return no_update, no_update
        pids = list(edit.get("pids") or [])
        for pid in bulk.get("pids") or []:
            if bulk.get("on") and pid not in pids:
                pids.append(pid)
            elif not bulk.get("on") and pid in pids:
                pids.remove(pid)
        return {"on": True, "pids": pids}, no_update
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
    State("persp-edit", "data"),
    prevent_initial_call=True,
)
def open_source(source_req, _clicks, _btns, selected, edit=None):
    # Which passage the call view shows: hover box or source card "View source", or closed by ×.
    # Edit sources (17-12, user 2026-12-19) also opens the call, at the answer's best passage,
    # so passages can be added from the call straight away.
    trig = ctx.triggered_id
    cells = latest_scores(data.load_theme_scores())
    if isinstance(trig, dict) and trig.get("type") == "pbtn":
        if trig["name"] == "gear" and _real_click() and not (edit or {}).get("on") and selected:
            row = cells.get(selected.get("key"))
            pid = (row.best_passage_id or (row.passage_ids[0] if row.passage_ids else "")) if row else ""
            if pid:
                return {"doc": row.doc_id, "pid": pid, "span": row.quote_spans.get(pid), "who": row.commentator}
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
    Output("persp-pick-chip", "children"),
    Input("persp-expanded", "data"),
    Input("persp-filter", "data"),
    Input("persp-selected", "data"),
    Input("persp-version", "data"),
    Input("persp-density", "data"),
    Input("persp-hidden", "data"),
    # A finished scoring job (Add calls or a refresh) redraws the grid with its new rows.
    Input("persp-job-done", "data"),
    Input("persp-table-view", "data"),
)
def render_table(expanded, filter_row, selected, _version, density, hidden, _job_done, table_view=None):
    # ============================================================================
    # THE GRID. Column groups: the question, the Summary block (Overall, Bear, Base,
    # Bull), then one column per commentator-call. With a filter set, only the
    # commentators who scored that row (or any of a theme's sub-themes) are drawn.
    # ============================================================================
    expanded = set(expanded or [])
    cells = latest_scores(data.load_theme_scores())
    themes, sub_name, _, subs_of = _taxonomy()
    theme_name = {t["id"]: t["name"] for t in themes}
    view = _as_view(filter_row)
    # The columns and questions left visible by the row's sort / filter and the two pickers; the
    # refresh buttons use the same helper, so they act on exactly what is drawn (plan 17-10).
    all_cols, columns, ecells = _view_columns(cells, view, hidden, table_view)
    shown_subs = _shown_subs(hidden)
    sel_key = selected.get("key") if selected else None
    sel_row = selected.get("row") if selected else None
    return _draw_table(cells, ecells, themes, sub_name, subs_of, theme_name, view, expanded, all_cols,
                       columns, shown_subs, sel_key, sel_row, density, hidden, tv.as_view(table_view))


def _shown_subs(hidden) -> list[str]:
    """Sub-theme ids the Questions picker leaves visible, in taxonomy order."""
    gone = set((hidden or {}).get("subs") or [])
    return [s["id"] for t in data.research_themes() for s in t["sub_themes"] if s["id"] not in gone]


def _view_columns(cells: dict, view, hidden, table_view=None):
    # ============================================================================
    # WHICH COMMENTATOR COLUMNS ARE DRAWN: (all columns, shown columns, ecells).
    # First the Columns picker drops hidden columns (plan 17-10); then the active
    # row's filter narrows and its sort orders what is left (2026-12-14).
    # The table's own view (2026-12-24) comes around that: which calls (all, scored,
    # not scored), then the newest N of what is left, in date order unless a row's
    # sort is set.
    # ============================================================================
    tview = tv.as_view(table_view)
    _, _, _, subs_of = _taxonomy()
    all_cols = _columns(cells)
    gone = set((hidden or {}).get("cols") or [])
    columns = [c for c in all_cols if not tv.is_hidden(c["key"], gone)
               and tview["show"] in ("all", "scored" if c["scored"] else "unscored")]
    if tview["order"] == "new":
        columns.reverse()
    # Display copies with level targets converted, for the Bear / Base / Bull rows only:
    # a KOSPI 10,000 floor shows as "+97% (+97%)", its return from today (from the call).
    ecells = {r.cell_key: r for r in data.with_implied_returns(list(cells.values()))}

    def row_value(c, row_id, case):
        # The number a commentator column holds on one row: a stated bound on a case row, the
        # mean of their sub-question scores on a theme row, else their score.
        if case != "overall":
            r = ecells.get(f"{c['key']}|{row_id}")
            return case_value(r.outcome, case)[0] if r else None
        if row_id in subs_of:
            return theme_rollup(cells, c["key"], subs_of[row_id])
        r = cells.get(f"{c['key']}|{row_id}")
        return r.score if r else None

    def row_rows(c, row_id):
        return [cells[k] for s in subs_of.get(row_id, [row_id]) if (k := f"{c['key']}|{s}") in cells]

    if view:
        vr, vc, flt, srt = view["row"], view.get("case", "overall"), view.get("filter"), view.get("sort")
        keep = {
            "answered": lambda c: row_value(c, vr, vc) is not None,
            "bull": lambda c: (v := row_value(c, vr, vc)) is not None and v >= 20,
            "bear": lambda c: (v := row_value(c, vr, vc)) is not None and v <= -20,
            "approved": lambda c: bool(rs := row_rows(c, vr)) and all(is_approved(r) for r in rs),
            "proposed": lambda c: any(not is_approved(r) for r in row_rows(c, vr)),
        }.get(flt)
        if keep:
            columns = [c for c in columns if keep(c)]
        if srt in ("score_desc", "score_asc"):
            # Columns without a value on this row go last whichever way the sort runs.
            has = [c for c in columns if row_value(c, vr, vc) is not None]
            columns = (sorted(has, key=lambda c: row_value(c, vr, vc), reverse=srt == "score_desc")
                       + [c for c in columns if row_value(c, vr, vc) is None])
        elif srt in ("date_desc", "date_asc"):
            columns = sorted(columns, key=lambda c: (c["date"], c["source"], c["commentator"]), reverse=srt == "date_desc")
    # Last, so a row's filter picks from every call and the limit only trims what it found.
    return all_cols, tv.newest(columns, tview["limit"]), ecells


def _refresh_btn(scope: str, **ids):
    # ============================================================================
    # THE REFRESH BUTTON (plan 17-10): a small white rounded square with a two-arrow
    # refresh icon (CSS mask, assets/perspectives.css). Shown on hover, like the
    # row filter button. Its id carries the scope; refresh() turns that into a job.
    # ============================================================================
    titles = {"row": "Re-score this question for every scored column shown",
              "theme": "Re-score this theme's questions for every scored column shown",
              "col": "Re-score this speaker on every question shown",
              "cell": "Re-score this answer",
              "tcell": "Re-score this speaker on this theme's questions"}
    return html.Button("", id={"type": "prefresh", "scope": scope, **ids}, n_clicks=0,
                       className=f"persp-refresh persp-refresh-{scope}", title=titles.get(scope, "Re-score"))


def _table_menu(tview: dict):
    # ============================================================================
    # THE WHOLE TABLE'S MENU, in the "Question" header cell (user, 2026-12-24): the
    # same three-line button and card as a row's sort and filter menu, but about the
    # calls rather than one question. "Individual calls" goes to the Calls page,
    # whose tick boxes choose what is in this table.
    # ============================================================================
    def item(op, value, label):
        on = tview[op] == value
        return html.Button(("✓ " if on else "") + label, id={"type": "ptview", "op": op, "value": value},
                           n_clicks=0, className="persp-view-item" + (" on" if on else ""))
    changed = tview != tv.DEFAULT_VIEW
    return html.Div(className="persp-view persp-view-table" + (" persp-view-on" if changed else ""), children=[
        html.Button("", className="persp-view-btn", title="Choose which calls this table shows"),
        html.Div(className="persp-view-menu", children=[
            html.Div("Calls", className="persp-view-h"),
            item("show", "all", "All calls"), item("show", "scored", "Scored only"),
            item("show", "unscored", "Not scored yet"),
            html.Div("Order", className="persp-view-h"),
            item("order", "new", "Newest first"), item("order", "old", "Oldest first"),
            html.Div("Most columns", className="persp-view-h"),
            *[item("limit", n, f"Newest {n}") for n in tv.LIMITS],
            html.Div("Choose", className="persp-view-h"),
            html.Button("Shows and speakers…", id={"type": "ppickbtn", "name": "cols-menu"}, n_clicks=0,
                        className="persp-view-item"),
            dcc.Link("Individual calls…", href="/calls", className="persp-view-item"),
            html.Button("Back to the default view", id={"type": "ppickbtn", "name": "reset"}, n_clicks=0,
                        className="persp-view-item persp-view-clear"),
        ]),
    ])


@dash.callback(
    Output("persp-table-view", "data"),
    Input({"type": "ptview", "op": ALL, "value": ALL}, "n_clicks"),
    Input({"type": "ppickbtn", "name": ALL}, "n_clicks"),
    State("persp-table-view", "data"),
    prevent_initial_call=True,
)
def set_table_view(_clicks, _btns, current):
    # The one writer of the table's view. "reset" also clears the pickers, in pick_toggle.
    if not _real_click():
        return no_update
    trig = ctx.triggered_id
    if trig["type"] == "ppickbtn":
        return dict(tv.DEFAULT_VIEW) if trig["name"] == "reset" else no_update
    return {**tv.as_view(current), trig["op"]: trig["value"]}


def _draw_table(cells, ecells, themes, sub_name, subs_of, theme_name, view, expanded, all_cols, columns,
                shown_subs, sel_key, sel_row, density, hidden, tview):
    # The grid itself, drawn from the stores' values (render_table resolves them first).
    shown = set(shown_subs)
    can_refresh = data.claude_available()
    # What the header says about the columns: speakers with scores, calls without, and the limit.
    n_new = sum(1 for c in columns if not c["scored"])
    heading = f"Commentators ({len(columns) - n_new})" + (f" · {n_new} calls not scored" if n_new else "")
    if len(columns) == tview["limit"]:
        heading += f" · newest {tview['limit']} columns"

    group = html.Tr(className="persp-group-row", children=[
        html.Th("", className="persp-corner persp-group"),
        html.Th("Summary", colSpan=1, className="persp-group persp-sumgroup"),
        html.Th(heading, colSpan=max(len(columns), 1), className="persp-group"),
    ])
    header = html.Tr([html.Th(["Question", _table_menu(tview)], className="persp-corner")]
                     + [html.Th(["Overall", html.Div("median", className="persp-when")], className="persp-sumhead persp-sumhead-first")]
                     + [html.Th(className="persp-colhead" + ("" if c["scored"] else " persp-colhead-new"),
                                title=c["title"], **{"data-col": c["key"]}, children=[
                         html.Div(c["commentator"], className="persp-who"),
                         html.Div(c["house"], className="persp-house"),
                         html.Div(f"{c['source']} · {_short_date(c['date'])}", className="persp-when"),
                         # Refresh this speaker in this call on every question shown (plan 17-10).
                         # A call not scored yet gets a plain button that perspectives.js reports, not a
                         # Dash id: several hundred of those slow every redraw.
                         None if not can_refresh else _refresh_btn("col", key=c["key"]) if c["scored"]
                         else html.Button("", className="persp-refresh persp-refresh-col", title="Score this call",
                                          **{"data-key": c["key"]}),
                     ]) for c in columns])

    def summary_cells(row_id):
        answers = _answers(cells, row_id)
        if not answers:
            return [html.Td(className="persp-sumcell persp-sumcell-first")]
        scores = [r.score for r in answers]
        # MEDIAN, not mean (user, 2026-12-14): one loud outlier should not move the headline.
        mid = statistics.median(scores)
        lo, hi = min(scores), max(scores)
        # The range bar spans -100..+100; the filled part is min..max, the tick is the median.
        left, width = (lo + 100) / 2, max((hi - lo) / 2, 1)
        overall = html.Td(className="persp-sumcell persp-sumcell-first", children=html.Div(
            id={"type": "psum", "row": row_id, "case": "overall"}, n_clicks=0, className="persp-sum", children=[
                html.Div([_chip(mid, "persp-chip-inline"), html.Span(f"n={len(scores)}", className="persp-sum-n")],
                         className="persp-sum-top"),
                html.Div(className="persp-range", children=[
                    html.Div(className="persp-range-fill", style={"left": f"{left}%", "width": f"{width}%"}),
                    html.Div(className="persp-range-mean", style={"left": f"{(mid + 100) / 2}%"}),
                ]),
                html.Div(f"{_fmt(lo)} to {_fmt(hi)}", className="persp-sum-sub"),
            ]))
        return [overall]

    def case_summary(sub_id, bound):
        # Numeric sub-question summary: median and a min..max bar when every stated number shares a
        # unit (e.g. "% equity return"); otherwise just how many experts put a number on it.
        vals = [(r, case_value(ecells[r.cell_key].outcome, bound)) for r in _answers(cells, sub_id)]
        vals = [(r, cv) for r, cv in vals if cv[0] is not None]
        if not vals:
            return html.Td(html.Div("—", className="persp-sum-sub"), className="persp-sumcell persp-sumcell-first")
        units = {cv[2] for _, cv in vals}
        nums = [cv[0] for _, cv in vals]
        if len(units) == 1:
            lo, hi, avg = min(nums), max(nums), statistics.median(nums)   # median, as in Overall
            span = (hi - lo) or 1
            unit = next(iter(units))
            # Converted targets are returns: show them as signed percentages, not 97.46.
            f = (lambda v: f"{v:+.0f}%" if abs(v) >= 10 else f"{v:+.1f}%") if unit.startswith("% to") else _num
            body = [
                html.Div([html.Span(f"Med {f(avg)}", className="persp-case-avg"),
                          html.Span(f"n={len(nums)}", className="persp-sum-n")], className="persp-sum-top"),
                html.Div(className="persp-range", children=[
                    html.Div(className="persp-range-fill persp-range-case", style={"left": "0%", "width": "100%"}),
                    html.Div(className="persp-range-mean", style={"left": f"{100 * (avg - lo) / span}%"}),
                ]),
                html.Div(f"{f(lo)}–{f(hi)} · {unit}", className="persp-sum-sub", title=unit),
            ]
        else:
            body = [html.Div(f"n={len(nums)} stated", className="persp-case-avg"),
                    html.Div("mixed units", className="persp-sum-sub", title=" | ".join(sorted(units)))]
        return html.Td(className="persp-sumcell persp-sumcell-first", children=html.Div(
            body, id={"type": "psum", "row": sub_id, "case": bound}, n_clicks=0, className="persp-sum"))

    def case_cell(col, sub_id, bound):
        row = ecells.get(f"{col['key']}|{sub_id}")
        text = case_value(row.outcome, bound)[1] if row else ""
        if not text:
            return html.Td(className="persp-cell")
        return html.Td(className="persp-cell", children=html.Div(
            text, id={"type": "pcell", "key": f"{row.cell_key}|{bound}"}, n_clicks=0, className="persp-case-chip",
            title=f"{row.commentator}: {_outcome_text(row.outcome)}"
                  + (f" · {implied_text(row.outcome['implied'])}" if row.outcome.get("implied") else "")))

    # Neighbouring columns as (scored?, [columns]) runs. A run of calls not scored yet is drawn as ONE
    # wide cell per row: with 300 such calls and every theme open that is thousands fewer cells.
    runs = [(scored, list(group)) for scored, group in groupby(columns, key=lambda c: c["scored"])]

    def across(cell):
        # One row's cells over every column: `cell(column)` for scored ones. The unscored runs are
        # tinted, so "nobody has scored this call" never reads as "this speaker has no view".
        out = []
        for scored, cols in runs:
            out += [cell(c) for c in cols] if scored else [html.Td(colSpan=len(cols), className="persp-cell persp-cell-new")]
        return out

    def score_cell(col, sub_ids, is_theme):
        if is_theme:
            # A theme row's chip is the mean over the sub-themes the Questions picker shows.
            sub_ids = [s for s in sub_ids if s in shown] or sub_ids
            val, row = theme_rollup(cells, col["key"], sub_ids), None
        else:
            row = cells.get(f"{col['key']}|{sub_ids[0]}")
            val = row.score if row else None
        if val is None:
            # No score: a plain white box. perspectives.js puts a refresh button in it on hover.
            return html.Td(className="persp-cell")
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
        # Refresh this answer (sub-theme cell) or this speaker on the theme (theme-row cell).
        if can_refresh:
            marks.append(_refresh_btn("tcell" if is_theme else "cell", key=key))
        return html.Td(className="persp-cell", children=[
            _chip(val, ("persp-rollup" if is_theme else "") + (" persp-chip-selected" if selected_here else ""),
                  id={"type": "pcell", "key": key}, n_clicks=0, **attrs),
            *marks,
        ])

    def filter_button(row_id, case="overall"):
        # The row's sort / filter menu: a small button that opens a card of options
        # (assets/perspectives.js toggles it); the active options are ticked.
        active = view and view["row"] == row_id and view.get("case", "overall") == case
        filters = _CASE_FILTERS if case != "overall" else _VIEW_FILTERS
        sorts = _VIEW_SORTS if case == "overall" else [("score_desc", "Number: high → low"), ("score_asc", "Number: low → high")] + _VIEW_SORTS[2:]

        def item(op, label):
            on = active and op in (view.get("sort"), view.get("filter"))
            return html.Button(("✓ " if on else "") + label, id={"type": "pview", "row": row_id, "case": case, "op": op},
                               n_clicks=0, className="persp-view-item" + (" on" if on else ""))
        return html.Div(className="persp-view" + (" persp-view-on" if active else ""), children=[
            html.Button("", className="persp-view-btn", title="Sort and filter the commentators by this row"),
            html.Div(className="persp-view-menu", children=[
                html.Div("Sort", className="persp-view-h"), *[item(o, l) for o, l in sorts],
                html.Div("Filter", className="persp-view-h"), *[item(o, l) for o, l in filters],
                html.Button("Clear", id={"type": "pview", "row": row_id, "case": case, "op": "clear"}, n_clicks=0,
                            className="persp-view-item persp-view-clear"),
            ]),
        ])

    body = []
    for t in themes:
        tid, sub_ids = t["id"], subs_of[t["id"]]
        # The Questions picker: a theme with every sub-theme hidden is not drawn at all.
        if not any(s in shown for s in sub_ids):
            continue
        open_ = tid in expanded
        # data-row: the second half of a cell's key, which an empty cell cannot carry itself.
        body.append(html.Tr(className="persp-theme-row" + (" persp-row-selected" if sel_row == tid else ""),
                            **{"data-row": f"theme:{sub_ids[0]}"}, children=[
            html.Th(className="persp-rowhead persp-theme", children=[
                html.Button("▾" if open_ else "▸", id={"type": "ptoggle", "theme": tid}, n_clicks=0,
                            className="persp-toggle"),
                html.Span(t["name"], className="persp-label"),
                html.Span(str(len(_answers(cells, tid))), className="persp-count", title="Answers"),
                # Refresh the theme's shown questions for every column shown (plan 17-10).
                _refresh_btn("theme", row=tid) if can_refresh else None,
                filter_button(tid),
            ]),
            *summary_cells(tid),
        ] + across(lambda c: score_cell(c, sub_ids, True))))
        if open_:
            for s in t["sub_themes"]:
                if s["id"] not in shown:
                    continue
                cases_open = f"cases:{s['id']}" in expanded
                n_stated = sum(1 for r in _answers(cells, s["id"]) if r.outcome)
                body.append(html.Tr(className="persp-sub-row" + (" persp-row-selected" if sel_row == s["id"] else ""),
                                    **{"data-row": s["id"]}, children=[
                    html.Th(className="persp-rowhead persp-sub", children=[
                        html.Button("▾" if cases_open else "▸", id={"type": "pcase", "sub": s["id"]}, n_clicks=0,
                                    className="persp-toggle persp-case-toggle",
                                    title="Bear / Base / Bull cases: the numbers experts stated"),
                        html.Span(s["name"], className="persp-label"),
                        html.Span(f"# {n_stated}", className="persp-num-badge", title="Experts who stated a number")
                        if n_stated else None,
                        # Refresh this question for every column shown (plan 17-10).
                        _refresh_btn("row", row=s["id"]) if can_refresh else None,
                        filter_button(s["id"]),
                    ]),
                    *summary_cells(s["id"]),
                ] + across(lambda c, sid=s["id"]: score_cell(c, [sid], False))))
                if cases_open:
                    for case, label, bound in _CASES:
                        body.append(html.Tr(className="persp-case-row", children=[
                            html.Th([html.Span(label, className="persp-label"), filter_button(s["id"], bound)],
                                    className="persp-rowhead persp-case"),
                            case_summary(s["id"], bound),
                        ] + across(lambda c, sid=s["id"], b=bound: case_cell(c, sid, b))))

    table = html.Table(className="persp-table" + (" persp-can-refresh" if can_refresh else ""), children=[html.Thead([group, header]), html.Tbody(body)])
    docs = {r.doc_id for r in cells.values()}
    dates = sorted(r.doc_date for r in cells.values())
    waiting = sum(1 for c in all_cols if not c["scored"])
    stats = (f"{len(cells)} answers · {len(all_cols) - waiting} commentator-calls · {len(docs)} calls scored · "
             f"{waiting} not scored · "
             f"{_short_date(dates[0])} – {_short_date(dates[-1])}") if dates else "No scores yet"
    if view:
        case_word = {"low": " · Bear case", "mid": " · Base case", "high": " · Bull case"}.get(view.get("case"), "")
        what = " · ".join(_VIEW_LABEL[x] for x in (view.get("sort"), view.get("filter")) if x)
        banner_text = (f"{theme_name.get(view['row']) or sub_name.get(view['row'], '')}{case_word}: {what} "
                       f"· {len(columns)}/{len(all_cols)}")
    else:
        banner_text = ""
    banner = html.Div(className="tb-chip", style={} if view else {"display": "none"}, children=[
        html.Span(banner_text),
        html.Button("×", id={"type": "ptool", "name": "clear-filter"}, n_clicks=0, className="tb-chip-x"),
    ])
    # The pickers' chip: how much is shown, with × to show everything again (plan 17-10).
    hidden = hidden or {}
    n_subs = sum(len(v) for v in subs_of.values())
    gone_cols = set(hidden.get("cols") or [])
    hid_cols = sum(1 for c in all_cols if tv.is_hidden(c["key"], gone_cols))
    picked = hid_cols or len(shown) < n_subs
    pick_chip = html.Div(className="tb-chip", style={} if picked else {"display": "none"}, children=[
        html.Span(f"{len(all_cols) - hid_cols}/{len(all_cols)} columns · {len(shown)}/{n_subs} questions"),
        html.Button("×", id={"type": "ppickbtn", "name": "clear"}, n_clicks=0, className="tb-chip-x",
                    title="Show every column and question"),
    ])
    return table, f"persp-table-wrap density-{density}", stats, banner, pick_chip


def _tabs(selected, answers, cells):
    # ============================================================================
    # TAB BAR, as in an interview tracker: [Summary] [✓ Name ⌄] ... ↑ ↓.
    # The pill opens a rounded picker card (search + every interviewee who answered
    # this question, with confidence dots, house, date and score; a tick on the
    # current one). assets/perspectives.js opens, closes and filters it in the
    # browser; picking a row is a normal click that selects that answer.
    # ============================================================================
    sub_name = _taxonomy()[1]
    tab = selected.get("tab", "who")
    current = cells.get(selected.get("key"))
    many_subs = len({r.sub_theme_id for r in answers}) > 1
    pill_text = (f"✓ {current.commentator}" if tab == "who" and current else "Interviewee")
    items = []
    for r in answers:
        bg, ink = score_colour(r.score)
        on = current is not None and r.cell_key == current.cell_key
        items.append(html.Div(
            id={"type": "pwho", "key": r.cell_key}, n_clicks=0,
            className="qp-pop-item" + (" qp-pop-item-on" if on else ""),
            **{"data-search": f"{r.commentator} {r.house} {r.doc_date} {sub_name[r.sub_theme_id]}".lower()},
            children=[
                html.Span("✓" if on else _dots(r.confidence), className="qp-pop-mark"),
                html.Div([
                    html.Div(r.commentator, className="qp-pop-name"),
                    html.Div(f"{r.house} · {_short_date(r.doc_date)}"
                             + (f" · {sub_name[r.sub_theme_id]}" if many_subs else ""), className="qp-pop-meta"),
                ], className="qp-pop-text"),
                html.Span(_fmt(r.score), className="qp-badge", style={"backgroundColor": bg, "color": ink}),
            ]))
    return html.Div(className="qp-tabs", children=[
        html.Button("Summary", id={"type": "pbtn", "name": "tab-summary"}, n_clicks=0,
                    className="qp-tab" + (" qp-tab-on" if tab == "summary" else "")),
        html.Div(className="qp-pick", children=[
            html.Button([html.Span(pill_text), html.Span("⌄", className="qp-caret")],
                        className="qp-tab qp-who-pill" + (" qp-tab-on" if tab == "who" else "")),
            html.Div(className="qp-pop", children=[
                html.Div(className="qp-pop-search", children=[
                    html.Span("⌕", className="qp-pop-icon"),
                    dcc.Input(type="text", placeholder="Search name, company, date…", className="qp-pop-input",
                              debounce=False, autoComplete="off"),
                ]),
                html.Div(f"{len(answers)} interviewee{'s' if len(answers) != 1 else ''} answered", className="qp-pop-count"),
                html.Div(items, className="qp-pop-list"),
            ]),
        ]),
        html.Div(className="qp-tabs-right", children=[
            html.Button("↑", id={"type": "pbtn", "name": "prev"}, n_clicks=0, className="qp-arrow", title="Previous interviewee"),
            html.Button("↓", id={"type": "pbtn", "name": "next"}, n_clicks=0, className="qp-arrow", title="Next interviewee"),
        ]),
    ])


# KDE weights by extraction confidence: an answer we are less sure we read correctly counts less.
_CONF_WEIGHT = {"high": 1.0, "medium": 0.7, "low": 0.4}


def _chart_layout(fig, x_title, top=6):
    # Navy, frameless and small: a sidebar chart, styled like the rest of the panel.
    fig.update_layout(
        height=190 + top, margin=dict(l=8, r=8, t=top, b=30), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#c7d2df", size=10.5), showlegend=False, bargap=0.08,
        xaxis=dict(title=dict(text=x_title, font=dict(size=10.5)), gridcolor="#243246", zeroline=False),
        yaxis=dict(title=None, gridcolor="#243246", zeroline=False, rangemode="tozero", dtick=1),
    )
    return dcc.Graph(figure=fig, config={"displayModeBar": False}, className="qp-chart")


def _count_ticks(graph, top_count: int) -> None:
    # One y label per count crowds the axis once bars pass ~8 (user, 2026-12-19: "a little bit
    # tight"); keep about five labels instead, on whole numbers.
    if top_count > 8:
        graph.figure.update_yaxes(dtick=max(1, round(top_count / 5)))


def _who_list(rows, list_name: str) -> html.Div:
    # ============================================================================
    # "WHO GAVE THIS RESPONSE" under a sidebar chart (user, 2026-12-19): one line per
    # answer, sorted by value, each a `pqb` item (the quote bank's id) so a click
    # opens that answer exactly as clicking its grid cell does. `rows` holds
    # (row, value text, tag) tuples. Ids are {"type": "plist", "list": ..., "key": ...}, not
    # the quote bank's "pqb": the same answer sits in several lists, and duplicate ids make
    # Dash drop the clicks.
    # ============================================================================
    # Folded away by default behind ▸ / ▾ (user, 2026-12-19): the full list is long; a click on a
    # bar, tick or dot shows just the speakers it stands for, above this.
    return html.Details(className="qp-who-fold", children=[
        html.Summary(f"Who said what ({len(rows)})", className="qp-sub-title qp-who-sum"),
        html.Div(className="qp-imp-list", children=[
        html.Div(id={"type": "plist", "list": list_name, "key": r.cell_key}, n_clicks=0, className="qp-imp-row qp-who-row",
                 title="Open this answer", children=[
                     html.Span(f"{r.commentator} · {_short_date(r.doc_date)}", className="qp-imp-who"),
                     html.Span(value, className="qp-imp-num"),
                     html.Span(tag, className=f"qp-imp-how qp-imp-{tag}" if tag else "qp-imp-how")])
        for r, value, tag in rows])])


def _score_stats(answers) -> dict:
    # ============================================================================
    # THE NUMBERS UNDER THE SCORE CHART (user, 2026-12-14: few experts give returns,
    # so the score distribution is the main read of a question).
    #   mean / median      where the room sits
    #   weighted mean      the same, high-confidence reads counting more (1 / 0.7 / 0.4)
    #   spread (sd)        how much they disagree; read as consensus < 25 <= split < 50 <= polarised
    #   bull / neutral / bear shares, with +/-20 as the neutral band (the page's buckets)
    # ============================================================================
    scores = [r.score for r in answers]
    w = [_CONF_WEIGHT.get(r.confidence, 0.7) for r in answers]
    n = len(scores)
    mean = sum(scores) / n
    sd = statistics.stdev(scores) if n > 1 else 0.0
    return {
        "n": n, "mean": mean, "median": statistics.median(scores),
        "wmean": sum(s * x for s, x in zip(scores, w)) / sum(w), "sd": sd,
        "agreement": "one view" if n == 1 else "consensus" if sd < 25 else "split" if sd < 50 else "polarised",
        "bull": sum(1 for v in scores if v >= 20) / n, "neutral": sum(1 for v in scores if -20 < v < 20) / n,
        "bear": sum(1 for v in scores if v <= -20) / n,
    }


def _score_chart(answers):
    # ============================================================================
    # SCORES: a count histogram in 20-point bins across -100..+100, each bar coloured
    # by the score scale, with a confidence-weighted Gaussian KDE laid over it.
    # Bars are STACKED: approved answers solid, proposed (not yet reviewed) hatched,
    # so the shape that rests on unreviewed reads is visible at a glance. A rug of
    # ticks under the axis marks each answer; hover names it.
    # ============================================================================
    scores = [r.score for r in answers]
    edges = list(range(-100, 101, 20))
    centres = [(a + b) / 2 for a, b in zip(edges, edges[1:])]

    def in_bin(r, a, b):
        return a <= r.score < b or (b == 100 and r.score == 100)

    def count(rows):
        return [sum(1 for r in rows if in_bin(r, a, b)) for a, b in zip(edges, edges[1:])]

    def names(rows):
        # Hover / tap on a bar lists who is in it (user, 2026-12-14), one per line. Each bar also
        # carries the cell keys of EVERYONE in its bin (approved and proposed), which a click pins
        # under the chart as links (plan 17-11, pin_names).
        return [["<br>".join(f"{r.commentator} {_fmt(r.score)} · {_short_date(r.doc_date)}" for r in rows if in_bin(r, a, b)),
                 # Only THIS trace's rows (approved or proposed), so a click on the solid part
                 # lists the approved speakers and a click on the hatched part the proposed ones.
                 "\u0002".join(r.cell_key + "\t" + f"{r.commentator} {_fmt(r.score)} · {_short_date(r.doc_date)}"
                          for r in rows if in_bin(r, a, b)).replace("\t", "\u0001")]
                for a, b in zip(edges, edges[1:])]

    approved = [r for r in answers if is_approved(r)]
    proposed = [r for r in answers if not is_approved(r)]
    colours = [score_colour(c)[0] for c in centres]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=centres, y=count(approved), width=[19] * len(centres), name="approved",
                         marker=dict(color=colours, line=dict(color="#0e1621", width=1)),
                         customdata=names(approved),
                         hovertemplate="<b>%{x:+.0f} ± 10 · %{y} approved</b><br>%{customdata[0]}<extra></extra>"))
    if proposed:
        fig.add_trace(go.Bar(x=centres, y=count(proposed), width=[19] * len(centres), name="proposed",
                             marker=dict(color=colours, opacity=0.55, pattern=dict(shape="/", fgcolor="#0e1621", size=5),
                                         line=dict(color="#0e1621", width=1)),
                             customdata=names(proposed),
                             hovertemplate="<b>%{x:+.0f} ± 10 · %{y} proposed</b><br>%{customdata[0]}<extra></extra>"))
    grid = [x / 2 for x in range(-220, 221)]
    dens = kde(scores, grid, weights=[_CONF_WEIGHT.get(r.confidence, 0.7) for r in answers], bandwidth=15)
    fig.add_trace(go.Scatter(x=grid, y=[d * 20 for d in dens], mode="lines", line=dict(color="#7eb8f7", width=2),
                             hoverinfo="skip"))
    # Rug: one tick per answer just below zero, so single views are never lost inside a bar.
    fig.add_trace(go.Scatter(x=scores, y=[-0.18] * len(scores), mode="markers",
                             marker=dict(symbol="line-ns-open", size=10, line=dict(width=2),
                                         color=[score_colour(v)[0] for v in scores]),
                             text=[f"{r.commentator} · {_short_date(r.doc_date)}" for r in answers],
                             # A click on one tick links to that call (pin_names); bars carry lists.
                             customdata=[["tick", r.cell_key] for r in answers],
                             hovertemplate="%{text}: %{x:+.0f}<extra></extra>"))
    fig.update_layout(barmode="stack")
    fig.update_xaxes(range=[-105, 105], tickvals=[-100, -50, 0, 50, 100])
    graph = _chart_layout(fig, "Score")
    graph.figure.update_yaxes(range=[-0.4, max(max(count(answers)), 1) * 1.15])
    _count_ticks(graph, max(count(answers)))
    # A click on one answer's tick links to that call (pin_names, plan 17-11).
    graph.id = {"type": "pchart", "name": "score"}
    return graph


def _score_timeline(answers):
    # ============================================================================
    # SCORES OVER TIME: one dot per answer at its call date, coloured by the score,
    # with the running mean of everything said up to each date. Shows whether a
    # question's room is drifting, not just where it sits.
    # ============================================================================
    rows = sorted(answers, key=lambda r: r.doc_date)
    dates = sorted({r.doc_date for r in rows})
    running, seen = [], []
    for d in dates:
        seen += [r.score for r in rows if r.doc_date == d]
        running.append(sum(seen) / len(seen))
    fig = go.Figure()
    fig.add_hline(y=0, line=dict(color="#3a4b63", width=1))
    fig.add_trace(go.Scatter(x=dates, y=running, mode="lines", line=dict(color="#7eb8f7", width=2, shape="hv"),
                             hovertemplate="%{x}: running mean %{y:+.0f}<extra></extra>"))
    fig.add_trace(go.Scatter(x=[r.doc_date for r in rows], y=[r.score for r in rows], mode="markers",
                             marker=dict(size=9, color=[score_colour(r.score)[0] for r in rows], line=dict(color="#0e1621", width=1)),
                             text=[r.commentator for r in rows], hovertemplate="%{text} · %{x}: %{y:+.0f}<extra></extra>",
                             # A click on a dot shows that speaker's call and answer below (pin_names).
                             customdata=[["tick", r.cell_key] for r in rows]))
    graph = _chart_layout(fig, "Call date")
    graph.figure.update_layout(height=150)
    graph.figure.update_yaxes(range=[-110, 110], tickvals=[-100, 0, 100], dtick=None)
    graph.figure.update_xaxes(type="date", tickformat="%-d %b")
    graph.id = {"type": "pchart", "name": "time"}
    return graph


def _return_chart(answers, a):
    # ============================================================================
    # IMPLIED RETURNS: every answer mapped to a return interval (stated numbers as
    # given; scores imputed quantile-wise through the bear / base / bull split-normal),
    # shown as a histogram of the interval mid-points with a KDE over them, the
    # anchors as dashed lines, and one line per answer underneath.
    # ============================================================================
    rows = [(r, *impute(r, a)) for r in answers]
    mids = [m for _, _, m, _, _ in rows]
    lo_x = min([a["bear"]] + [lo for _, lo, _, _, _ in rows])
    hi_x = max([a["bull"]] + [hi for _, _, _, hi, _ in rows])
    # 20% padding (was 15%): the last bar and the Bull label were squeezed on the right (2026-12-19).
    pad = (hi_x - lo_x) * 0.2 or 1
    lo_x, hi_x = lo_x - pad, hi_x + pad
    nbins = 8
    width = (hi_x - lo_x) / nbins
    edges = [lo_x + i * width for i in range(nbins + 1)]
    centres = [(x + y) / 2 for x, y in zip(edges, edges[1:])]
    counts = [sum(1 for m in mids if x <= m < y) for x, y in zip(edges, edges[1:])]
    # Who sits in each bar, for hover / tap.
    # Each bar also carries the cell keys, for the click-to-pin list (plan 17-11).
    who = [["<br>".join(f"{r.commentator} {lo:.1f}–{hi:.1f}% ({how})" for r, lo, m, hi, how in rows if x <= m < y),
            # key \u0001 label \u0001 how: the third field ("stated" / "target" / "imputed") tags
            # each speaker in the pinned list and drives its filter (user, 2026-12-19).
            # The label is the number alone since 17-12: the pinned table gives the name its own column.
            "\u0002".join(f"{r.cell_key}\u0001" + (f"{lo:.1f}–{hi:.1f}%" if hi - lo > 0.05 else f"{m:.1f}%")
                     + f"\u0001{how}"
                     for r, lo, m, hi, how in rows if x <= m < y)]
           for x, y in zip(edges, edges[1:])]
    fig = go.Figure(go.Bar(x=centres, y=counts, width=[width * 0.92] * nbins, customdata=who,
                           marker=dict(color="#3b5f8a", line=dict(color="#0e1621", width=1)),
                           hovertemplate="<b>%{x:.1f}% · %{y}</b><br>%{customdata[0]}<extra></extra>"))
    grid = [lo_x + (hi_x - lo_x) * i / 200 for i in range(201)]
    dens = kde(mids, grid, weights=[_CONF_WEIGHT.get(r.confidence, 0.7) for r, *_ in rows])
    fig.add_trace(go.Scatter(x=grid, y=[d * width for d in dens], mode="lines", line=dict(color="#7eb8f7", width=2),
                             hoverinfo="skip"))
    for name, colour in (("bear", "#e8837a"), ("base", "#dbe4ee"), ("bull", "#9ed4a4")):
        fig.add_vline(x=a[name], line=dict(color=colour, width=1, dash="dash"),
                      annotation=dict(text=name.title(), font=dict(size=9.5, color=colour), yanchor="bottom"),
                      annotation_position="top")
    # One line per answer underneath, each clickable to open that answer (_who_list, 2026-12-19).
    lines = [(r, f"{lo:.1f}–{hi:.1f}%" if hi - lo > 0.05 else f"{mid:.1f}%", how)
             for r, lo, mid, hi, how in sorted(rows, key=lambda t: t[2])]
    # Extra headroom so the Bear / Base / Bull labels above the plot are not clipped.
    ret_graph = _chart_layout(fig, "Implied return, %", top=22)
    ret_graph.figure.update_layout(margin=dict(r=18))
    _count_ticks(ret_graph, max(counts) if counts else 0)
    # A click on a bar lists the speakers it stands for, just under the chart (pin_names).
    ret_graph.id = {"type": "pchart", "name": "ret"}
    return [ret_graph, html.Div(id={"type": "ppin", "name": "ret"}, className="qp-pin"),
            html.Div(f"Anchors from stated numbers: bear {a['bear']:.1f}% · base {a['base']:.1f}% · bull {a['bull']:.1f}%. "
                     "Scores map −100 → bear (10th pct), 0 → base, +100 → bull (90th pct), quantile-wise.",
                     className="qp-muted qp-small"),
            _who_list(lines, "ret")]


def _current_summary(row_id: str, computed: str) -> tuple[str, str, str]:
    """(text, name, kind) shown as the question's summary: newest saved or model version, else computed."""
    live = [v for v in data.summary_versions(row_id) if not v["replaced"]]
    if live:
        return live[0]["text"], live[0]["name"], live[0]["kind"]
    return computed, "", "computed"


def _summary_box(row_id: str, computed: str, sum_state):
    # ============================================================================
    # THE SUMMARY BOX (plan 17-11): editable text, a save icon top right, and "See
    # previous summaries" bottom left. Shows the newest version: a saved user
    # summary, else the newest model synthesis, else the summary computed from the
    # scores. Saving goes through save_summary(); when the shown text is a saved
    # user version and was changed, it asks "Save as new" or "Save and replace".
    # 17-12 (user, 2026-12-19): the text reads as plain text until the PENCIL opens
    # it for editing; the save icon is larger and lit; and APPROVE marks the shown
    # text reviewed (before or after an edit). An approval belongs to that exact
    # text, so editing it afterwards needs a fresh approval.
    # ============================================================================
    text, name, kind = _current_summary(row_id, computed)
    st = sum_state or {}
    asking = st.get("ask") and st.get("row") == row_id
    # Editing while the pencil is on, and while a Save as new / replace question is open.
    editing = st.get("row") == row_id and (st.get("edit") or asking)
    approved = data.text_approved("summary", row_id, text)
    label = {"user": name, "model": name, "computed": "Computed from the scores"}[kind]
    versions = data.summary_versions(row_id)
    return html.Div(className="qp-box qp-summary-box", children=[
        html.Div(className="qp-box-head", children=[
            html.Span(["Summary", html.Span(f" · {label}", className="qp-muted qp-small")], className="qp-box-title"),
            html.Div(className="qp-box-actions", children=[
                # Pencil to the LEFT of save: open the text for editing (again: close it).
                html.Button("✎", id={"type": "psumv", "op": "edit", "row": row_id}, n_clicks=0,
                            className="qp-icon-btn" + (" qp-icon-on" if editing else ""),
                            title="Stop editing" if editing else "Edit this summary"),
                html.Button("", id={"type": "psumv", "op": "save", "row": row_id}, n_clicks=0,
                            className="qp-save-icon", title="Save this summary", disabled=not editing),
                html.Button("✓ Approved" if approved else "Approve",
                            id={"type": "psumv", "op": "approve", "row": row_id}, n_clicks=0,
                            className="qp-btn" + (" qp-approved" if approved else " qp-btn-primary"),
                            title="Mark this summary reviewed (click again to withdraw)"),
            ]),
        ]),
        # Plain text until the pencil is pressed; then editable in place, saved with the save icon.
        (dcc.Textarea(id={"type": "psumtext", "row": row_id}, value=st.get("pending") or text,
                      className="qp-summary-edit")
         if editing else html.P(text, className="qp-summary-text qp-summary-read")),
        # The text the box shows, kept for Approve (the computed summary is stored nowhere else).
        html.Div(text, id={"type": "psumshown", "row": row_id}, style={"display": "none"}),
        html.Div(className="qp-sum-ask", style={} if asking else {"display": "none"}, children=[
            html.Span(f"You changed {name}."),
            html.Button("Save as new", id={"type": "psumv", "op": "new", "row": row_id}, n_clicks=0, className="qp-btn"),
            html.Button("Save and replace", id={"type": "psumv", "op": "replace", "row": row_id}, n_clicks=0,
                        className="qp-btn qp-btn-primary"),
        ]),
        html.Div(st.get("msg", "") if st.get("row") == row_id and not asking else "", className="qp-muted qp-small"),
        # Every earlier version, model and user, newest first; replaced texts are marked, never lost.
        html.Details(className="qp-sum-versions", children=[
            html.Summary(f"See previous summaries ({len(versions)})"),
            *([html.Div(className="qp-sum-version", children=[
                html.Div([html.B(v["name"]), html.Span(f" · {v['author']} · {v['created'][:16].replace('T', ' ')}"
                                                       + (" · replaced" if v["replaced"] else ""), className="qp-muted")]),
                html.Div(v["text"], className="qp-sum-version-text"),
            ]) for v in versions] or [html.Div("No saved or model summaries yet.", className="qp-muted")]),
        ]),
    ])


@dash.callback(
    Output("persp-sum-state", "data"),
    Input({"type": "psumv", "op": ALL, "row": ALL}, "n_clicks"),
    State({"type": "psumtext", "row": ALL}, "value"),
    State({"type": "psumtext", "row": ALL}, "id"),
    State({"type": "psumshown", "row": ALL}, "children"),
    State("persp-sum-state", "data"),
    prevent_initial_call=True,
)
def save_summary(_clicks, texts, ids, shown_texts, st):
    # ============================================================================
    # THE ONE WRITER OF persp-sum-state ({row, ask, msg, v, edit}): the pencil, the
    # save icon, the two answers to its question, and Approve. Writes append to
    # summary_versions.jsonl / approvals.jsonl; a bump of `v` redraws the panel
    # (render_panel lists this store as an input).
    # ============================================================================
    if not _real_click():
        return no_update
    op, row_id = ctx.triggered_id["op"], ctx.triggered_id["row"]
    # The text box exists only while editing; otherwise the shown text is the current one.
    text = (texts[0] or "").strip() if ids else None
    st = dict(st or {})
    v = (st.get("v") or 0) + 1
    cur_text, cur_name, kind = _current_summary(row_id, "")
    if op == "edit":
        # Toggle the editor; closing it drops an unsaved change and an open question.
        return {"row": row_id, "edit": not (st.get("row") == row_id and st.get("edit")), "ask": False, "msg": "", "v": v}
    if op == "approve":
        # The computed summary has no stored text, so approve what the box shows.
        shown = (shown_texts or [""])[0] or cur_text
        on = not data.text_approved("summary", row_id, shown)
        data.set_text_approved("summary", row_id, shown, on)
        return {**st, "row": row_id, "msg": "Summary approved." if on else "Approval withdrawn.", "v": v}
    if op == "save":
        if text is None or text == (cur_text or "").strip():
            return {"row": row_id, "edit": text is not None, "ask": False, "msg": "No changes to save.", "v": v}
        if kind == "user":
            # A saved version was edited: ask before deciding to overwrite it.
            return {"row": row_id, "edit": True, "ask": True, "msg": "", "v": v, "pending": text}
        name = data.save_summary_version(row_id, text)
        return {"row": row_id, "edit": False, "ask": False, "msg": f"Saved as {name}.", "v": v}
    pending = st.get("pending") or text or ""
    if op == "replace":
        name = data.save_summary_version(row_id, pending, replace=cur_name)
        return {"row": row_id, "edit": False, "ask": False,
                "msg": f"Replaced {name}; the old text is under previous summaries.", "v": v}
    name = data.save_summary_version(row_id, pending)
    return {"row": row_id, "edit": False, "ask": False, "msg": f"Saved as {name}.", "v": v}


def _summary_tab(cells, row_id, answers, focus=None, sum_state=None):
    # ============================================================================
    # THE QUESTION'S SUMMARY: confidence, approvals, a computed summary, the score
    # distribution, stated numbers, and the quote bank (one best quote per answer).
    # ============================================================================
    sub_name = _taxonomy()[1]
    # Display copies with level targets converted to returns (from the call date and from
    # today). Read-only: nothing below writes these back to the ledger.
    shown = data.with_implied_returns(answers)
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

    stated = [r for r in shown if r.outcome]
    st = _score_stats(answers)
    a = anchors(shown)
    n_numbers = sum(1 for r in shown if impute(r, a)[3] != "imputed") if a else 0
    stats_grid = html.Div(className="qp-stats", children=[
        html.Div([html.Span(label, className="qp-stat-k"), html.Span(value, className="qp-stat-v")])
        for label, value in (("Mean", _fmt(st["mean"])), ("Weighted", _fmt(st["wmean"])),
                             ("Median", _fmt(st["median"])), ("Spread", f"{st['sd']:.0f} · {st['agreement']}"),
                             ("Bull / neutral / bear", f"{st['bull']:.0%} / {st['neutral']:.0%} / {st['bear']:.0%}"))])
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
                html.Span([_dots(c), f" {c.title()} ({conf[c]})"],
                          className="qp-pill") for c in ("high", "medium", "low") if conf[c]]),
            html.Div(className="qp-approve-row", children=[
                html.Button("✓ Approve all", id={"type": "pbtn", "name": "approve-all"}, n_clicks=0,
                            className="qp-btn qp-btn-primary", disabled=approved == len(answers)),
                html.Span(f"{approved}/{len(answers)} approved", className="qp-muted"),
            ]),
        ]),
        _summary_box(row_id, summary, sum_state),
        html.Div(className="qp-box", children=[
            html.Div("Distribution of scores", className="qp-box-title"), stats_grid,
            _score_chart(answers),
            # Click one answer's tick under the axis: a link to just that call (plan 17-11).
            html.Div(id={"type": "ppin", "name": "score"}, className="qp-pin"),
            html.Div("Bars: answers per 20 points (hatched = proposed, not yet approved). Line: KDE weighted by "
                     "confidence. Ticks: one per answer.", className="qp-muted qp-small"),
            *dist,
            # Who gave each response, highest score first; a click opens that answer (2026-12-19).
            _who_list([(r, _fmt(r.score), "") for r in sorted(answers, key=lambda r: -r.score)], "dist"),
            *([html.Div("Over time", className="qp-sub-title"), _score_timeline(answers)]
              if len({r.doc_date for r in answers}) > 1 else []),
            # Click a dot in the chart above: that speaker's call and answer (2026-12-19).
            html.Div(id={"type": "ppin", "name": "time"}, className="qp-pin"),
        ]),
        # Implied returns: secondary, folded away, because few experts give a number.
        # Open whenever there is a scale to show; a Bear / Base / Bull click also scrolls to it.
        html.Details(className="qp-box qp-fold" + (" qp-focus" if focus == "returns" else ""), open=bool(a), children=[
            html.Summary(f"Implied returns · {n_numbers} number{'s' if n_numbers != 1 else ''} to anchor on"
                         if a else "Implied returns · needs two stated returns or targets", className="qp-box-title"),
            *(_return_chart(shown, a) if a else
              [html.Div("A question gets a return scale once two answers give a return or a level target "
                        "(converted from the level on the call date).", className="qp-muted qp-small")]),
        ]),
        # Stated numbers as a collapsible table (17-12): the number as said, and for a level
        # target the return to it from today's level (from the level at the call) underneath.
        html.Details(className="qp-box qp-fold", open=True, children=[
            html.Summary(f"Stated numbers ({len(stated)})", className="qp-box-title"),
            *([_speaker_table(stated, {}, {r.cell_key: _outcome_text(r.outcome) for r in stated}, "stated",
                              notes={r.cell_key: implied_text(r.outcome["implied"])
                                     for r in stated if r.outcome.get("implied")})]
              if stated else [html.Div("No one put a number on this yet.", className="qp-muted")]),
        ]),
        html.Div(className="qp-box", children=[
            html.Div(f"Quote bank ({len(quote_bank)})", className="qp-box-title"), *quote_bank]),
    ]


def _who_tab(cells, selected, answers, edit, just_state=None, resp_state=None):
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
    rs = resp_state or {}
    resp_editing = rs.get("key") == row.cell_key and rs.get("edit")
    return [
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
                    # Edit the response itself (user, 2026-12-19: "he's quite negative, I agree, but I
                    # think it's only -30"): score, horizon and confidence (save_response).
                    html.Button("✎", id={"type": "presp", "op": "edit"}, n_clicks=0,
                                className="qp-icon-btn" + (" qp-icon-on" if resp_editing else ""),
                                title="Stop editing" if resp_editing else "Edit this response"),
                    html.Button("⚑", id={"type": "pbtn", "name": "flag"}, n_clicks=0,
                                className="qp-flag" + (" qp-flag-on" if row.flagged else ""), title="Flag for review"),
                    html.Button("✓ Approved" if approved else "Approve", id={"type": "pbtn", "name": "approve"},
                                n_clicks=0, className="qp-btn" + (" qp-approved" if approved else " qp-btn-primary")),
                ], className="qp-box-actions"),
            ]),
            *([_response_editor(row)] if resp_editing else []),
            html.Div(className="qp-response", style={"display": "none"} if resp_editing else {}, children=[
                html.Span(_fmt(row.score), className="qp-score", style={"backgroundColor": bg, "color": ink}),
                html.Div([
                    html.Div(f"Horizon: {_HORIZON_LABEL.get(row.horizon, row.horizon)}"),
                    html.Div([_dots(row.confidence),
                              f" {row.confidence.title()} confidence"], className="qp-muted"),
                    # Which model proposed it: Sonnet tends to score more strongly than Opus.
                    html.Div(f"Scored by {_model_name(row.model)}", className="qp-muted") if row.model else None,
                    html.Div(f"Stated: {_outcome_text(row.outcome)}", className="qp-stated-num") if row.outcome else None,
                    *([html.Div(implied_text(o["implied"]), className="qp-implied")]
                      if (o := data.with_implied_returns([row])[0].outcome or {}).get("implied") else []),
                ]),
            ]),
        ]),
        _justification_box(row, just_state),
        html.Div(className="qp-sources-head", children=[
            html.Span(f"Used {len(working)} source{'s' if len(working) != 1 else ''}"),
            html.Button([html.Span(className="qp-gear-icon"), "Done" if editing else "Edit sources"],
                        id={"type": "pbtn", "name": "gear"}, n_clicks=0,
                        className="qp-edit-sources" + (" qp-edit-on" if editing else "")),
        ]),
        html.Div(className="qp-editbar", style={} if editing else {"display": "none"}, children=[
            html.Span("Tick the sources to keep, or open a source (eye) and add passages from the call."),
            html.Div([html.Button("Cancel", id={"type": "pbtn", "name": "cancel"}, n_clicks=0, className="qp-btn"),
                      # Plan 17-10: re-score this answer from only the ticked passages (a job;
                      # the toolbar chip shows its progress). Only where Claude Code is installed.
                      html.Button("↻ Re-score from these", id={"type": "pbtn", "name": "rescore"}, n_clicks=0,
                                  className="qp-btn", title="Re-score this answer using only the ticked sources")
                      if data.claude_available() else None,
                      html.Button("Save sources", id={"type": "pbtn", "name": "save"}, n_clicks=0,
                                  className="qp-btn qp-btn-primary")]),
        ]),
        *cards,
    ]


def _response_editor(row):
    # ============================================================================
    # EDIT THE RESPONSE (user, 2026-12-19): the score (-100..+100, steps of 5 as the
    # scorer uses), the horizon and the confidence, then Save. Saving appends a
    # ledger row with status "edited" by the user (the old row stays as history),
    # which counts as reviewed like any hand edit.
    # ============================================================================
    return html.Div(className="qp-resp-edit", children=[
        html.Label(["Score", dcc.Input(id={"type": "prespval", "f": "score"}, type="number", min=-100, max=100,
                                       step=5, value=row.score, className="qp-resp-score")]),
        html.Label(["Horizon", dcc.Dropdown(id={"type": "prespval", "f": "horizon"}, value=row.horizon, clearable=False,
                                            options=[{"label": v, "value": k} for k, v in _HORIZON_LABEL.items()],
                                            className="qp-resp-dd")]),
        html.Label(["Confidence", dcc.Dropdown(id={"type": "prespval", "f": "confidence"}, value=row.confidence,
                                               clearable=False, className="qp-resp-dd",
                                               options=[{"label": c.title(), "value": c} for c in ("high", "medium", "low")])]),
        html.Div([html.Button("Cancel", id={"type": "presp", "op": "edit"}, n_clicks=0, className="qp-btn"),
                  html.Button("Save response", id={"type": "presp", "op": "save"}, n_clicks=0,
                              className="qp-btn qp-btn-primary")], className="qp-resp-btns"),
    ])


@dash.callback(
    Output("persp-resp-state", "data"),
    Output("persp-version", "data", allow_duplicate=True),
    Input({"type": "presp", "op": ALL}, "n_clicks"),
    State({"type": "prespval", "f": ALL}, "value"),
    State({"type": "prespval", "f": ALL}, "id"),
    State("persp-selected", "data"),
    State("persp-resp-state", "data"),
    State("persp-version", "data"),
    prevent_initial_call=True,
)
def save_response(_clicks, values, ids, selected, st, version):
    # ============================================================================
    # THE ONE WRITER OF persp-resp-state: the response's pencil / Cancel and Save.
    # A save appends the edited row to the ledger and bumps persp-version, so the
    # grid's cell and the sidebar's charts redraw with the new score.
    # ============================================================================
    if not _real_click() or not selected or not selected.get("key"):
        return no_update, no_update
    key, op = selected["key"], ctx.triggered_id["op"]
    st = dict(st or {})
    v = (st.get("v") or 0) + 1
    if op == "edit":
        return {"key": key, "edit": not (st.get("key") == key and st.get("edit")), "v": v}, no_update
    row = latest_scores(data.load_theme_scores()).get(key)
    if row is None:
        return no_update, no_update
    got = {i["f"]: val for i, val in zip(ids or [], values or [])}
    try:
        # Clamp to the scale; a blank box keeps the old score.
        score = max(-100, min(100, int(round(float(got.get("score"))))))
    except (TypeError, ValueError):
        score = row.score
    horizon = got.get("horizon") or row.horizon
    confidence = got.get("confidence") or row.confidence
    if (score, horizon, confidence) == (row.score, row.horizon, row.confidence):
        return {"key": key, "edit": False, "v": v}, no_update
    data.append_score_row(replace(row, score=score, horizon=horizon, confidence=confidence,
                                  status="edited", author="user", created=_now()))
    return {"key": key, "edit": False, "v": v}, (version or 0) + 1


def _justification_box(row, just_state):
    # ============================================================================
    # ONE ANSWER'S JUSTIFICATION (17-12 backlog, user 2026-12-19): plain text, with
    # its own pencil, save and Approve, separate from the response's Approve above.
    # An edit is appended to justification_versions.jsonl (the ledger keeps the
    # model's words); an approval belongs to the exact text shown, so it can be
    # given before or after an edit, and approving it never approves the score.
    # ============================================================================
    text, edited = data.justification_text(row.cell_key, row.summary)
    st = just_state or {}
    editing = st.get("key") == row.cell_key and st.get("edit")
    approved = data.text_approved("justification", row.cell_key, text)
    return html.Div(className="qp-box", children=[
        html.Div(className="qp-box-head", children=[
            html.Span(["Justification", html.Span(" · edited" if edited else "", className="qp-muted qp-small")],
                      className="qp-box-title"),
            html.Div(className="qp-box-actions", children=[
                html.Button("✎", id={"type": "pjust", "op": "edit"}, n_clicks=0,
                            className="qp-icon-btn" + (" qp-icon-on" if editing else ""),
                            title="Stop editing" if editing else "Edit this justification"),
                html.Button("", id={"type": "pjust", "op": "save"}, n_clicks=0, className="qp-save-icon",
                            title="Save this justification", disabled=not editing),
                html.Button("✓ Approved" if approved else "Approve", id={"type": "pjust", "op": "approve"}, n_clicks=0,
                            className="qp-btn" + (" qp-approved" if approved else " qp-btn-primary"),
                            title="Approve this justification only (the score has its own Approve)"),
            ]),
        ]),
        (dcc.Textarea(id={"type": "pjusttext", "key": row.cell_key}, value=text, className="qp-summary-edit")
         if editing else html.P(text, className="qp-justification")),
        html.Div(st.get("msg", "") if st.get("key") == row.cell_key else "", className="qp-muted qp-small"),
    ])


@dash.callback(
    Output("persp-just-state", "data"),
    Input({"type": "pjust", "op": ALL}, "n_clicks"),
    State({"type": "pjusttext", "key": ALL}, "value"),
    State("persp-selected", "data"),
    State("persp-just-state", "data"),
    prevent_initial_call=True,
)
def save_justification(_clicks, texts, selected, st):
    # ============================================================================
    # THE ONE WRITER OF persp-just-state: the justification's pencil, save and
    # Approve (17-12). Writes append to justification_versions.jsonl / approvals.jsonl.
    # ============================================================================
    if not _real_click() or not selected or not selected.get("key"):
        return no_update
    key, op = selected["key"], ctx.triggered_id["op"]
    st = dict(st or {})
    v = (st.get("v") or 0) + 1
    row = latest_scores(data.load_theme_scores()).get(key)
    if row is None:
        return no_update
    cur, _ = data.justification_text(key, row.summary)
    if op == "edit":
        return {"key": key, "edit": not (st.get("key") == key and st.get("edit")), "msg": "", "v": v}
    if op == "approve":
        on = not data.text_approved("justification", key, cur)
        data.set_text_approved("justification", key, cur, on)
        return {**st, "key": key, "msg": "Justification approved." if on else "Approval withdrawn.", "v": v}
    text = (texts[0] or "").strip() if texts else ""
    if not text or text == cur.strip():
        return {"key": key, "edit": True, "msg": "No changes to save.", "v": v}
    data.save_justification(key, text)
    return {"key": key, "edit": False, "msg": "Saved. Approve it when it reads right.", "v": v}


@dash.callback(
    Output("persp-panel", "children"),
    Output("persp-panel", "className"),
    Input("persp-selected", "data"),
    Input("persp-edit", "data"),
    Input("persp-version", "data"),
    # A saved summary version (plan 17-11) redraws the panel.
    Input("persp-sum-state", "data"),
    # So does an edited or approved justification (17-12).
    Input("persp-just-state", "data"),
    # And an edited response (score, horizon, confidence).
    Input("persp-resp-state", "data"),
)
def render_panel(selected, edit, _version, sum_state=None, just_state=None, resp_state=None):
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
    body = (_summary_tab(cells, selected["row"], answers, selected.get("focus"), sum_state) if selected.get("tab") == "summary"
            else _who_tab(cells, selected, answers, edit, just_state, resp_state))
    return [head, _tabs(selected, answers, cells), *body], "persp-panel persp-panel-open"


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
        # FIND (17-12, user 2026-12-19): filters the passages below to those whose words or speaker
        # match, as you type (assets/perspectives.js; no server round trip). While picking sources,
        # a three-state tick selects or clears every passage the search leaves shown.
        html.Div(className="src-find", children=[
            dcc.Input(id="src-search", type="search", placeholder="Find in the call (words or a speaker)…",
                      debounce=False, className="src-search"),
            html.Span(id="src-find-count", className="qp-muted qp-small"),
            # The pickers' drawn three-state tick (pick-on / pick-some / pick-off); perspectives.js
            # sets its state from the shown passages and sends the click to persp-src-bulk.
            *([html.Label([html.Button("", id="src-selall", className="pick-tick pick-off",
                                       title="Select or clear every passage shown"),
                           " Select all shown"], className="src-selall")]
              if editing else []),
        ]),
        html.Div(render_transcript(doc_id, target_pid=drawer["pid"], span=drawer.get("span"),
                                   edit_pids=(edit.get("pids") if editing else None), focus=who),
                 className="src-body"),
    ], "src-drawer src-drawer-open"


# ---------------------------------------------------------------------------
# Column and question pickers (plan 17-10, as in Junior.ai)
# ---------------------------------------------------------------------------
# Two trees of tick boxes. Columns: podcast ▸ call ▸ speaker. Questions: theme ▸ sub-theme.
# Each node's tick shows three states (skill tick-box-select-all): ticked when every leaf under it
# is shown, empty when none is, a dash when some are. Clicking a node shows all its leaves, or
# hides them all when they were all shown. A select-all row sits on top of each tree.
# The ticks are drawn buttons, not dcc.Checklist: one store (persp-hidden) holds the whole state,
# so a tree of any size needs one controller, and the dash is pure CSS.

def _col_tree(cells) -> list[tuple[str, str, list]]:
    """[(show label, show node, [(doc node, call label, [(col node, speaker, col key)])])], oldest call first."""
    shows: dict[str, dict[str, list]] = {}
    titles = {}
    for c in _columns(cells):
        doc = c["key"].split("|", 1)[1]
        titles[doc] = f"{_short_date(c['date'])} · {c['title']}"
        who = c["commentator"] if c["scored"] else c["house"]        # an unscored call: "Not scored yet"
        shows.setdefault(c["source"], {}).setdefault(doc, []).append((f"col:{c['key']}", who, c["key"]))
    return [(src, f"show:{src}", [(f"doc:{d}", titles[d], cols) for d, cols in docs.items()])
            for src, docs in shows.items()]


def _pick_leaves(kind: str, node: str, cells, columns=None) -> list[str]:
    # ============================================================================
    # THE LEAVES UNDER ONE NODE: column keys for the Columns tree, sub-theme ids for
    # the Questions tree. "all" is the select-all row on top of each tree. `columns`
    # saves rebuilding the column list for every line when drawing a whole tree.
    # ============================================================================
    if kind == "cols":
        columns = _columns(cells) if columns is None else columns
        keys = [c["key"] for c in columns]
        if node == "all":
            return keys
        level, _, val = node.partition(":")
        if level == "col":
            return [val]
        if level == "doc":
            return [k for k in keys if k.split("|", 1)[1] == val]
        if level == "show":
            return [c["key"] for c in columns if c["source"] == val]
        return []
    _, _, _, subs_of = _taxonomy()
    if node == "all":
        return [s for subs in subs_of.values() for s in subs]
    level, _, val = node.partition(":")
    return subs_of.get(val, []) if level == "theme" else [val]


def _tick(kind: str, node: str, leaves: list[str], gone: set[str]):
    # One three-state tick: on (all shown), some (a dash), off (none shown).
    n = sum(1 for x in leaves if not (tv.is_hidden(x, gone) if kind == "cols" else x in gone))
    state = "on" if leaves and n == len(leaves) else ("some" if n else "off")
    return html.Button("", id={"type": "ppick", "kind": kind, "node": node}, n_clicks=0,
                       className=f"pick-tick pick-{state}", title="Show / hide")


@dash.callback(
    Output("persp-pick-open", "data"),
    Input({"type": "ppickbtn", "name": ALL}, "n_clicks"),
    State("persp-pick-open", "data"),
    prevent_initial_call=True,
)
def pick_open(_clicks, current):
    # Which picker card is open: a toolbar button toggles its own card; "close" shuts it.
    if not _real_click():
        return no_update
    name = ctx.triggered_id["name"]
    if name == "close":
        return None
    if name == "cols-menu":
        return "cols"       # from the table's menu: always opens
    if name in ("cols", "qs"):
        return None if current == name else name
    return no_update


@dash.callback(
    Output("persp-hidden", "data"),
    Input({"type": "ppick", "kind": ALL, "node": ALL}, "n_clicks"),
    Input({"type": "ppickbtn", "name": ALL}, "n_clicks"),
    State("persp-hidden", "data"),
    prevent_initial_call=True,
)
def pick_toggle(_ticks, _btns, hidden):
    # ============================================================================
    # THE ONE WRITER OF persp-hidden. A node click shows every leaf under it, or
    # hides them all if they were all shown (so a dash becomes a tick first, as a
    # select-all does). The chip's × shows everything again.
    # ============================================================================
    if not _real_click():
        return no_update
    trig = ctx.triggered_id
    hidden = {"cols": list((hidden or {}).get("cols") or []), "subs": list((hidden or {}).get("subs") or [])}
    if trig["type"] == "ppickbtn":
        return {"cols": [], "subs": []} if trig["name"] in ("clear", "reset") else no_update
    kind = trig["kind"]
    bucket = "cols" if kind == "cols" else "subs"
    cells = latest_scores(data.load_theme_scores())
    leaves = _pick_leaves(kind, trig["node"], cells)
    gone = set(hidden[bucket])
    if bucket == "cols":
        # Columns follow the whole-call rule shared with the Calls page (components/table_view.py).
        all_shown = bool(leaves) and not any(tv.is_hidden(x, gone) for x in leaves)
        hidden["cols"] = sorted(tv.set_shown(leaves, not all_shown, gone, [c["key"] for c in _columns(cells)]))
        return hidden
    if leaves and all(x not in gone for x in leaves):
        gone |= set(leaves)
    else:
        gone -= set(leaves)
    hidden[bucket] = sorted(gone)
    return hidden


@dash.callback(
    Output("persp-pick-exp", "data"),
    Input({"type": "ppickx", "node": ALL}, "n_clicks"),
    State("persp-pick-exp", "data"),
    prevent_initial_call=True,
)
def pick_expand(_clicks, expanded):
    # ▸ / ▾ inside a picker card: open or close one group (a podcast, a call or a theme).
    if not _real_click():
        return no_update
    node = ctx.triggered_id["node"]
    expanded = list(expanded or [])
    expanded.remove(node) if node in expanded else expanded.append(node)
    return expanded


@dash.callback(
    Output("persp-pick-card", "children"),
    Output("persp-pick-card", "className"),
    Input("persp-pick-open", "data"),
    Input("persp-hidden", "data"),
    Input("persp-pick-exp", "data"),
)
def render_picker(open_, hidden, expanded):
    # ============================================================================
    # THE OPEN PICKER CARD, drawn from the three picker stores. Groups start closed
    # so a long list of calls stays one line per podcast until opened.
    # ============================================================================
    if not open_:
        return [], "pick-card"
    expanded = set(expanded or [])
    cells = latest_scores(data.load_theme_scores())
    kind = open_
    gone = set((hidden or {}).get("cols" if kind == "cols" else "subs") or [])
    columns = _columns(cells) if kind == "cols" else None

    def line(node, label, depth, children=None, extra=""):
        # One tree row: indent, ▸ / ▾ when it has children, the tick, the label.
        has = children is not None
        toggle = (html.Button("▾" if node in expanded else "▸", id={"type": "ppickx", "node": node}, n_clicks=0,
                              className="pick-x") if has else html.Span(className="pick-x-pad"))
        return html.Div(className=f"pick-line pick-d{depth}", children=[
            toggle, _tick(kind, node, _pick_leaves(kind, node, cells, columns), gone),
            html.Span(label, className="pick-label", title=label), html.Span(extra, className="pick-extra")])

    rows = [line("all", "Select all", 0)]
    if kind == "cols":
        title = "Columns: podcast ▸ call ▸ speaker"
        for src, snode, docs in _col_tree(cells):
            n = sum(len(cols) for _, _, cols in docs)
            rows.append(line(snode, src, 0, docs, f"{len(docs)} calls · {n}"))
            if snode in expanded:
                for dnode, dlabel, cols in docs:
                    rows.append(line(dnode, dlabel, 1, cols, str(len(cols))))
                    if dnode in expanded:
                        rows += [line(cnode, who, 2) for cnode, who, _ in cols]
    else:
        title = "Questions: theme ▸ question"
        for t in data.research_themes():
            tnode = f"theme:{t['id']}"
            rows.append(line(tnode, t["name"], 0, t["sub_themes"], str(len(t["sub_themes"]))))
            if tnode in expanded:
                rows += [line(f"sub:{s['id']}", s["name"], 1) for s in t["sub_themes"]]
    # The card is a box inside a zero-height anchor (see .pick-card-open in perspectives.css), so it
    # floats just under the toolbar over the grid.
    return [html.Div(className="pick-box", children=[
        html.Div(className="pick-head", children=[
            html.Span(title, className="pick-title"),
            html.Button("×", id={"type": "ppickbtn", "name": "close"}, n_clicks=0, className="qp-close", title="Close"),
        ]),
        html.Div(rows, className="pick-body"),
    ])], f"pick-card pick-card-open pick-card-{kind}"


# ---------------------------------------------------------------------------
# Refresh buttons (plan 17-10)
# ---------------------------------------------------------------------------

@dash.callback(
    Output("score-request", "data", allow_duplicate=True),
    Output("persp-refresh-note", "children"),
    Input({"type": "prefresh", "scope": ALL, "row": ALL}, "n_clicks"),
    Input({"type": "prefresh", "scope": ALL, "key": ALL}, "n_clicks"),
    Input({"type": "pbtn", "name": ALL}, "n_clicks"),
    Input("persp-refresh-req", "data"),
    State("persp-filter", "data"),
    State("persp-hidden", "data"),
    State("persp-edit", "data"),
    State("persp-selected", "data"),
    State("persp-table-view", "data"),
    prevent_initial_call=True,
)
def refresh(_rows, _keys, _btns, empty_req, filter_row, hidden, edit, selected, table_view=None):
    # ============================================================================
    # A REFRESH CLICK -> ONE REGENERATE JOB. The scope is the clicked row, column or
    # cell INTERSECTED with what is drawn (the same _view_columns / _shown_subs the
    # grid uses), resolved here into explicit calls, columns and questions, so the
    # runner never needs to know what the page showed.
    #   row     one question  x every shown column
    #   theme   the theme's shown questions x every shown column
    #   col     one speaker in one call x every shown question
    #   cell    one answer
    #   tcell   one speaker in one call x the theme's shown questions
    #   sources (sidebar) one answer, evidence limited to the ticked passages
    # An EMPTY cell (2026-12-24) is a cell or tcell too: the scorer looks for a view
    # and leaves the cell empty if there is none. Any button on a call not scored
    # yet scores the whole call: every speaker, every question. A row or theme
    # button skips those calls, or one click could start hundreds.
    # Every user refresh may supersede an approved answer (kept in history).
    # Nothing starts here (2026-12-25): the job goes to the start box, which shows its
    # size and the model choice first (components/score_dialog.py).
    # ============================================================================
    if not _real_click():
        return no_update, no_update
    trig = ctx.triggered_id
    if trig == "persp-refresh-req":
        trig = {"type": "prefresh", "scope": "cell", "key": empty_req["key"]}
    if trig["type"] == "pbtn" and trig["name"] != "rescore":
        return no_update, no_update
    if str(trig.get("key", "")).startswith(tv.ANY + "|"):
        return data.score_calls([trig["key"].split("|")[1]])
    cells = latest_scores(data.load_theme_scores())
    themes, sub_name, theme_of, subs_of = _taxonomy()
    _, columns, _ = _view_columns(cells, _as_view(filter_row), hidden, table_view)
    shown = _shown_subs(hidden)
    scope = "sources" if trig["type"] == "pbtn" else trig["scope"]
    passages: list[str] = []

    if scope in ("row", "theme"):
        rid = trig["row"]
        subs = [rid] if scope == "row" else [s for s in subs_of[rid] if s in shown]
        cols = [c["key"] for c in columns if c["scored"]]
        what = sub_name.get(rid) or next(t["name"] for t in themes if t["id"] == rid)
        label = f"Refresh: {what} · {len(cols)} column{'s' * (len(cols) != 1)}"
    elif scope == "col":
        cols, subs = [trig["key"]], shown
        label = f"Refresh: {trig['key'].split('|')[0]} · {len(subs)} questions"
    elif scope in ("cell", "tcell"):
        col, last = trig["key"].rsplit("|", 1)
        if last.startswith("theme:"):
            theme_id = theme_of[last[6:]]["id"]
            subs = [s for s in subs_of[theme_id] if s in shown]
        else:
            subs = [last]
        cols = [col]
        label = f"Refresh: {col.split('|')[0]} · {sub_name.get(subs[0], '') if len(subs) == 1 else f'{len(subs)} questions'}"
    else:
        # The sidebar's "Re-score from these sources": the selected answer, ticked passages only.
        row = cells.get((selected or {}).get("key"))
        passages = list((edit or {}).get("pids") or [])
        if row is None or not passages:
            return None, "Tick at least one source first."
        cols, subs = [row.column_key], [row.sub_theme_id]
        label = f"Re-score from {len(passages)} source{'s' * (len(passages) != 1)}: {row.commentator}"

    if not cols or not subs:
        return None, "Nothing shown to refresh."
    docs = sorted({c.split("|", 1)[1] for c in cols})
    spec = jobs.JobSpec(job_id=jobs.new_job_id(), kind="regenerate", label=label, docs=docs,
                        commentators=sorted({c.split("|", 1)[0] for c in cols}), columns=cols,
                        sub_themes=subs, passages=passages, replace_approved=True)
    return data.ask_to_score(spec, len(docs))



@dash.callback(
    Output({"type": "ppin", "name": MATCH}, "children"),
    Input({"type": "pchart", "name": MATCH}, "clickData"),
    prevent_initial_call=True,
)
def pin_names(click):
    # ============================================================================
    # WHAT A CLICK ON A SIDEBAR CHART SHOWS, just under that chart (user, 2026-12-19):
    #   a tick (score chart) or a dot (over time) -> that one speaker
    #   a bar (score chart: its solid or hatched part; implied returns) -> every
    #       speaker that part of the bar stands for
    # Each line: name, score, show and date, then "View call ↗" (the call page at
    # that speaker) and "Open answer" (the sidebar, as clicking their cell does).
    # Since 17-12 the lines are a table (_speaker_table): name, show, date, how,
    # number, then the two links, each in its own column.
    # Hover boxes stay Dash's own; the full list sits folded in "Who said what".
    # Implied-return bars also tag each speaker stated / target / imputed, with a
    # filter over the tags, and a level target shows the target beside today's level
    # (user, 2026-12-19: a rate view should make its target and current rate clear).
    # ============================================================================
    pts = (click or {}).get("points") or []
    cd = pts[0].get("customdata") if pts else None
    if not cd or len(cd) < 2 or not cd[1]:
        return []
    # Which chart was clicked: names the filter's ids so each chart's list filters on its own.
    name = (dash.ctx.triggered_id or {}).get("name", "")
    if cd[0] == "tick":
        keys, hows = [cd[1]], {}
    else:
        # Each part is key \u0001 label [\u0001 how]; only implied-return bars carry the how.
        parts = [part.split("\u0001") for part in cd[1].split("\u0002")]
        keys = [p[0] for p in parts]
        hows = {p[0]: p[2] for p in parts if len(p) > 2}
    cells = latest_scores(data.load_theme_scores())
    # Display copies with level targets converted, so the line can show target and today's level.
    rows = data.with_implied_returns([cells[k] for k in keys if k in cells])
    if not rows:
        return []
    # The number each speaker stands for: the implied return carried by the bar, else the score.
    nums = {p[0]: p[1] for p in parts} if cd[0] != "tick" and hows else {}
    head = [] if len(rows) == 1 else [html.Div(f"{len(rows)} speakers in this bar", className="qp-muted qp-small")]
    # A filter only when the bar mixes tags: one chip per tag, with its count, plus All.
    tags = [t for t in ("stated", "target", "imputed") if any(hows.get(r.cell_key) == t for r in rows)]
    if len(tags) > 1:
        counts = {t: sum(1 for r in rows if hows.get(r.cell_key) == t) for t in tags}
        head.append(dcc.RadioItems(
            id={"type": "pfilt", "name": name}, value="all", inline=True, className="qp-pin-filt",
            options=[{"label": f"All {len(rows)}", "value": "all"}]
                    + [{"label": f"{t.title()} {counts[t]}", "value": t} for t in tags]))
    table = _speaker_table(rows, hows, nums, list_id=f"pin-{name}")
    # The rows sit in their own box so the filter can hide them by class, without a redraw.
    return head + [html.Div(table, id={"type": "ppinlist", "name": name}, className="qp-pin-list")]


def _speaker_table(rows, hows: dict, nums: dict, list_id: str, notes: dict | None = None):
    # ============================================================================
    # SPEAKERS AS A TABLE (17-12 backlog, user 2026-12-19), for a clicked bar and for
    # Stated numbers. Columns: Name · Show · Date · How · Number · View call · Open
    # answer. Hovering the name shows the answer (score and justification); clicking
    # it opens the call at that speaker. View call and Open answer stay at the right
    # edge; the wrapper scrolls sideways when the sidebar is narrow.
    # hows: cell key -> stated / target / imputed; nums: cell key -> number text
    # (else the score); notes: cell key -> a second line under the number (a level
    # target beside today's level).
    # ============================================================================
    notes = notes or {}
    show_how = any(hows.get(r.cell_key) for r in rows)
    head = ["Name", "Show", "Date"] + (["How"] if show_how else []) + ["Number", "", ""]
    body = []
    for i, r in enumerate(rows):
        how = hows.get(r.cell_key, "")
        just, _ = data.justification_text(r.cell_key, r.summary)
        call = f"/call?doc={r.doc_id}&who={r.commentator}"
        note = notes.get(r.cell_key) or _level_note(r)
        body.append(html.Tr(className="qp-st-row" + (f" qp-how-{how}" if how else ""), children=[
            # Name: hover shows the answer, click opens the call.
            html.Td(dcc.Link(r.commentator, href=call, className="qp-st-name", title=f"{_fmt(r.score)} · {just}")),
            html.Td(r.source_label, className="qp-st-show"),
            html.Td(_short_date(r.doc_date), className="qp-st-date"),
            # The tag that says where this speaker's return came from (as in "Who said what").
            *([html.Td(html.Span(how, className=f"qp-imp-how qp-imp-{how}") if how else "")] if show_how else []),
            html.Td([html.Div(nums.get(r.cell_key) or _fmt(r.score), className="qp-st-num"),
                     *([html.Div(note, className="qp-pin-level")] if note else [])]),
            html.Td(dcc.Link("View call ↗", href=call, className="qp-link"), className="qp-st-act"),
            # Unique per list and answer: the same answer also sits in the folded lists.
            html.Td(html.Span("Open answer", id={"type": "plist", "list": f"{list_id}-{i}", "key": r.cell_key},
                              n_clicks=0, className="qp-pin-item"), className="qp-st-act"),
        ]))
    return html.Div(className="qp-st-wrap", children=html.Table(className="qp-st", children=[
        html.Thead(html.Tr([html.Th(h) for h in head])), html.Tbody(body)]))


def _level_note(r) -> str:
    # ============================================================================
    # A LEVEL TARGET'S NUMBERS for a pinned line: "target 3.50% · now 4.15%" for a
    # rate, "target 10,000 · now 5,064" for an index; "" when the answer has no
    # converted target. The return it implies is already the chart's number.
    # ============================================================================
    imp = (r.outcome or {}).get("implied") or {}
    tgt = imp.get("target") or {}
    k = "mid" if "mid" in tgt else next(iter(tgt), None)
    if k is None or imp.get("level_now") is None:
        return ""
    if imp.get("kind") == "yield":
        return f"{imp['name']} target {tgt[k]:.2f}% · now {imp['level_now']:.2f}%"

    def n(x):
        return f"{x:,.0f}" if abs(x) >= 1000 else f"{x:,.2f}".rstrip("0").rstrip(".")
    return f"{imp['name']} target {n(tgt[k])} · now {n(imp['level_now'])}"


@dash.callback(
    Output({"type": "ppinlist", "name": MATCH}, "className"),
    Input({"type": "pfilt", "name": MATCH}, "value"),
    prevent_initial_call=True,
)
def filter_pin(how):
    # Show only one tag's speakers in a pinned list; CSS hides the other lines by class.
    return "qp-pin-list" + (f" only-{how}" if how and how != "all" else "")
