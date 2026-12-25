"""Calls tracker (path "/calls"): every call, and every speaker in it, with their metadata.

============================================================================
LAYOUT — PAUL phase 17: .paul/phases/17-theme-scoring-console/CONTEXT.md
============================================================================
Modelled on an interview tracker: one row per call (podcast episode or newsletter), expandable
into one row per expert (as Junior.ai's All Calls lists one row per interview). By default every
call is open, so the list reads expert by expert under their call.

  call row     title (opens /call?doc=...), experts, length, transcript method, show, date &
               time (ET), scores.
  expert row   name, segment chips (themes they were scored on), type chip (Podcast /
               Newsletter), title (role), company, call, date, scores, and ↗ to the call page
               centred on them (/call?doc=...&who=...).
  toolbar      search (name, role, company, segment, call, show, date), which calls (all /
               scored / not scored), and the grouping switch: group by call / one row per
               expert / calls only.
  In table     the tick column after Name (2026-12-24): whether a call or speaker is a column in
               the Themes table. All ticked by default. The header tick follows the skill
               tick-box-select-all: three states, over the rows shown. The ticks are drawn and
               clicked in the browser (assets/table_ticks.js) against the `persp-hidden` store in
               app/main.py, so a click never redraws several hundred rows.
  Score        on each call with no scores yet, and "Score these" for all those shown and ticked.

Speakers come from two places: commentators the score ledger names (role and company from
config/commentators.yaml), and guests listed in the show notes (parsed), so unscored calls
still list who was on. Hosts are not listed.

Data comes from app/console_data.py and nowhere else.
============================================================================
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import dash
from dash import ALL, Input, Output, State, ctx, dcc, html, no_update

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import console_data as data  # noqa: E402
from portutils.research.calls import parse_guests, same_person  # noqa: E402
from portutils.research.scores import latest_scores, score_colour  # noqa: E402
from components.job_chip import job_chip, register_job_chip  # noqa: E402
from components import table_view as tv  # noqa: E402
from portutils.research import jobs  # noqa: E402

dash.register_page(__name__, path="/calls", name="Calls", title="Calls tracker")
# The toolbar's scoring-job chip polls under the "calls" prefix (components/job_chip.py).
register_job_chip("calls")

_ET = ZoneInfo("America/New_York")
_METHOD = {"feed_tag": "Feed transcript", "show_notes": "Show-notes transcript",
           "whisper": "Whisper (local)", "gmail_connector": "Newsletter (Gmail)",
           "vault_article": "Summary and quotes"}


def _when(published) -> str:
    """'Thu 10 Dec 2026 · 12:45 ET' from the stored ISO timestamp (UTC unless it says otherwise)."""
    try:
        dt = datetime.fromisoformat(str(published))
    except ValueError:
        return str(published)
    if len(str(published)) == 10:
        # A date with no time (an article): shown as it is. Read as midnight UTC, it would
        # become the evening before in New York.
        return dt.strftime("%a %d %b %Y")
    if dt.tzinfo is None:
        # Feeds write "-0000" ("zone unknown") and older files stored those times without a
        # zone; they are UTC in practice, the same rule portutils.research.podcasts applies.
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(_ET).strftime("%a %d %b %Y · %H:%M ET")


def _calls():
    # ============================================================================
    # EVERY CALL WITH ITS SPEAKERS. Scored commentators come first (they have
    # segments); show-notes guests not already scored follow, matched on surname so
    # "Bob" and "Robert" Hormats are one person.
    # ============================================================================
    cells = latest_scores(data.load_theme_scores())
    themes = data.research_themes()
    theme_name = {s["id"]: t["name"] for t in themes for s in t["sub_themes"]}
    by_doc: dict[str, list] = {}
    for r in cells.values():
        by_doc.setdefault(r.doc_id, []).append(r)

    calls = []
    tried = data.no_view_documents()
    for d in data.list_documents():
        rows = by_doc.get(d["doc_id"], [])
        speakers = {}
        for r in rows:
            sp = speakers.setdefault(r.commentator, {
                "name": r.commentator, "key": r.column_key, **{"role": "", "company": r.house},
                **data.commentator_info(r.commentator), "segments": set(), "scores": 0})
            sp["segments"].add(theme_name[r.sub_theme_id])
            sp["scores"] += 1
        for g in parse_guests(d.get("show_notes", "")):
            if not any(same_person(g["name"], n) for n in speakers):
                # The roster wins over the parse, matched on surname ("Bob" / "Robert" Hormats):
                # show notes sometimes run two guests into one line and garble the role.
                known = data.commentator_info(g["name"]) or next(
                    (info for n, info in data.config.COMMENTATORS.items() if same_person(n, g["name"])), {})
                speakers[g["name"]] = {**g, **known, "segments": set(), "scores": 0}
        # The Themes columns this call stands for: its scored speakers, or the call itself while
        # unscored (components/table_view.py). A guest nobody scored has no column of their own.
        keys = sorted({r.column_key for r in rows}) or [tv.call_key(d["doc_id"])]
        calls.append({**d, "speakers": list(speakers.values()), "n_scores": len(rows), "keys": keys,
                      "no_view": not rows and d["doc_id"] in tried})
    return calls


_TYPE = {"podcasts": "Podcast", "newsletters": "Newsletter", "articles": "Article"}


def _tick(keys: list[str], row_id: str):
    # One "In table" tick. Its columns travel in data-keys; table_ticks.js draws and handles it.
    return html.Button("", id=row_id, className="pick-tick pick-on table-tick", title="Include in the Themes table",
                       **{"data-keys": "\u0002".join(keys)})


def layout():
    return html.Div(className="persp-page calls-page", children=[
        dcc.Store(id="calls-collapsed", data=[]),
        html.Div(className="persp-toolbar", children=[
            html.Div(className="tb-left", children=[
                dcc.Input(id="calls-search", type="text", placeholder="Search calls, people, companies…",
                          debounce=True, className="calls-search"),
                dcc.RadioItems(id="calls-status", value="all", inline=True, className="calls-mode",
                               options=[{"label": "All", "value": "all"}, {"label": "Scored", "value": "scored"},
                                        {"label": "Not scored", "value": "unscored"}]),
                html.Span(id="calls-stats", className="tb-stats"),
            ]),
            dcc.RadioItems(id="calls-mode", value="grouped", inline=True, className="calls-mode",
                           options=[{"label": "Group by call", "value": "grouped"},
                                    {"label": "One row per expert", "value": "flat"},
                                    {"label": "Calls only", "value": "calls"}]),
            html.Button("Score these…", id="calls-score-all", n_clicks=0, className="tb-btn",
                        title="Score every unscored call that is listed below and ticked",
                        disabled=not data.claude_available()),
            html.Span(id="calls-score-note", className="tb-stats persp-refresh-note"),
            # "+ Add calls" and the scoring-job chip (plan 17-10), shared with the Themes toolbar.
            job_chip("calls"),
        ]),
        html.Div(id="calls-table-wrap", className="calls-wrap"),
        # Asks before a bulk score, with the number of calls and the time it should take.
        dcc.ConfirmDialog(id="calls-score-confirm"),
        dcc.Store(id="calls-score-docs", data=[]),
        # Never filled: gives the browser-side tick painter below an output.
        dcc.Store(id="calls-tick-paint", data=None),
    ])


# Repaint the ticks when the hidden set or the list changes (assets/table_ticks.js).
dash.clientside_callback(
    "function(hidden, _table) { window.tableTicks.paint(hidden); return window.dash_clientside.no_update; }",
    Output("calls-tick-paint", "data"),
    Input("persp-hidden", "data"),
    Input("calls-table-wrap", "children"),
)


@dash.callback(
    Output("calls-collapsed", "data"),
    Input({"type": "ctoggle", "doc": ALL}, "n_clicks"),
    State("calls-collapsed", "data"),
    prevent_initial_call=True,
)
def toggle_call(_clicks, collapsed):
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update
    doc = ctx.triggered_id["doc"]
    collapsed = list(collapsed or [])
    collapsed.remove(doc) if doc in collapsed else collapsed.append(doc)
    return collapsed


def _matches(q: str, *fields) -> bool:
    return not q or any(q in str(f).lower() for f in fields if f)


def _listed(search, status) -> list[tuple[dict, list, str]]:
    # ============================================================================
    # THE CALLS THE LIST SHOWS: (call, its speakers that match, date text). Shared by
    # the table and "Score these", so the button acts on exactly what is listed.
    # The date is searchable, so "Dec 2026" lists that month.
    # ============================================================================
    q = (search or "").strip().lower()
    out = []
    for c in _calls():
        if status in ("scored", "unscored") and bool(c["n_scores"]) != (status == "scored"):
            continue
        when = _when(c.get("published", ""))
        call_hit = _matches(q, c.get("title"), c.get("show"), when)
        speakers = [sp for sp in c["speakers"]
                    if call_hit or _matches(q, sp["name"], sp.get("role"), sp.get("company"), *sp["segments"])]
        if call_hit or speakers:
            out.append((c, speakers, when))
    return out


@dash.callback(
    Output("calls-score-confirm", "message"),
    Output("calls-score-confirm", "displayed"),
    Output("calls-score-docs", "data"),
    Output("calls-score-note", "children"),
    Input("calls-score-all", "n_clicks"),
    Input({"type": "cscore", "doc": ALL}, "n_clicks"),
    Input("calls-score-confirm", "submit_n_clicks"),
    State("calls-score-docs", "data"),
    State("calls-search", "value"),
    State("calls-status", "value"),
    State("persp-hidden", "data"),
    prevent_initial_call=True,
)
def score(_all, _one, _ok, docs, search, status, hidden):
    # ============================================================================
    # SCORING FROM THE LIST. One call's button starts at once. "Score these" first
    # asks, because it can mean hundreds of Claude runs; the calls it counted are
    # stored, so what starts is what was agreed to.
    # ============================================================================
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        return no_update, no_update, no_update, no_update
    trig = ctx.triggered_id
    if trig == "calls-score-confirm":
        return no_update, no_update, [], data.score_calls(docs or [])
    if trig != "calls-score-all":
        return no_update, no_update, no_update, data.score_calls([trig["doc"]])
    gone = set((hidden or {}).get("cols") or [])
    docs = [c["doc_id"] for c, _, _ in _listed(search, status)
            if not c["n_scores"] and not c["no_view"] and not tv.is_hidden(tv.call_key(c["doc_id"]), gone)]
    if not docs:
        return no_update, no_update, [], "No unscored, ticked call in this list."
    mins = jobs.estimate_minutes(len(docs))
    took = f"{mins} minutes" if mins < 90 else f"{mins / 60:.1f} hours"
    return (f"Score {len(docs)} call{'s' * (len(docs) != 1)}? About {took}, with three Claude agents at a time on "
            "your subscription. Answers arrive as proposed, for you to approve.", True, docs, "")


@dash.callback(
    Output("calls-table-wrap", "children"),
    Output("calls-stats", "children"),
    Input("calls-collapsed", "data"),
    Input("calls-mode", "value"),
    Input("calls-search", "value"),
    # A finished scoring job (plan 17-10) redraws the list, so new calls appear without a reload.
    Input("calls-job-done", "data"),
    Input("calls-status", "value"),
)
def render_calls(collapsed, mode, search, _job_done=None, status="all"):
    # ============================================================================
    # THE CALLS TABLE. "Group by call": a header row per call, its experts beneath
    # (collapsible). "One row per expert": the experts only, each carrying its call.
    # "Calls only": the header rows. Search matches name, role, company, segment,
    # call title and show.
    # ============================================================================
    collapsed = set(collapsed or [])
    calls = _listed(search, status)
    can_score = data.claude_available()
    # The master tick covers the rows shown: its keys are theirs, gathered by table_ticks.js.
    head = html.Tr([html.Th("Name"),
                    html.Th([html.Button("", id="calls-tick-all", className="pick-tick pick-on table-tick-all",
                                         title="Select / deselect all"), " In table"], className="calls-tick")]
                   + [html.Th(h) for h in
                      ["Segment", "Type", "Title", "Company", "Call", "Date & time", "Scores", ""]])
    body, n_rows = [], 0
    for c, speakers, when in calls:
        kind = _TYPE.get(c["doc_id"].split("/", 1)[0], "Call")
        mins = f" · {round(c['duration_s'] / 60)} min" if c.get("duration_s") else ""
        if mode in ("grouped", "calls"):
            open_ = mode == "grouped" and c["doc_id"] not in collapsed
            body.append(html.Tr(className="calls-call-row", children=[
                html.Td(className="calls-callname", children=[
                    html.Button("▾" if open_ else "▸", id={"type": "ctoggle", "doc": c["doc_id"]}, n_clicks=0,
                                className="persp-toggle", disabled=mode != "grouped"),
                    dcc.Link(c.get("title", c["doc_id"]), href=f"/call?doc={c['doc_id']}", className="calls-title"),
                ]),
                html.Td(_tick(c["keys"], f"ct-{c['doc_id'].replace('.', '_')}"), className="calls-tick"),
                html.Td(f"{len(c['speakers'])} expert{'s' if len(c['speakers']) != 1 else ''}"
                        f"{mins} · {_METHOD.get(c.get('transcript_method', ''), '')}", colSpan=4, className="calls-muted"),
                html.Td(c.get("show", ""), className="calls-muted"),
                html.Td(when, className="calls-when"),
                html.Td(str(c["n_scores"]) if c["n_scores"]
                        else html.Span("No view", title="Scored: no view found on any question") if c["no_view"]
                        else html.Button("Score", id={"type": "cscore", "doc": c["doc_id"]}, n_clicks=0,
                                         className="tb-btn calls-score", title="Score this call now") if can_score
                        else "—", className="calls-num"),
                html.Td(dcc.Link("↗", href=f"/call?doc={c['doc_id']}", className="calls-open", title="Open call")),
            ]))
            n_rows += 1
            if not open_:
                continue
        for sp in speakers:
            segs = sorted(sp["segments"])
            body.append(html.Tr(className="calls-speaker-row", children=[
                html.Td(html.Span(sp["name"], className="calls-name"), className="calls-indent" if mode == "grouped" else ""),
                # A show-notes guest of a scored call who was never scored has no column to tick; in an
                # unscored call every guest shares the call's one column.
                html.Td(_tick([k], f"cs-{k.replace('.', '_')}-{sp['name'].replace('.', '_')}")
                        if (k := sp.get("key") or (None if c["n_scores"] else c["keys"][0])) else None,
                        className="calls-tick"),
                html.Td([html.Span(s, className="calls-seg") for s in segs] or html.Span("—", className="calls-muted")),
                html.Td(html.Span(["💬 ", kind], className="calls-type")),
                html.Td(sp.get("role", "")),
                html.Td(sp.get("company", "")),
                html.Td(c.get("title", ""), className="calls-muted"),
                html.Td(when, className="calls-when calls-muted"),
                html.Td(str(sp["scores"]) if sp["scores"] else "—", className="calls-num"),
                html.Td(dcc.Link("↗", href=f"/call?doc={c['doc_id']}&who={sp['name']}", className="calls-open",
                                 title=f"Open the call at {sp['name']}")),
            ]))
            n_rows += 1
    table = html.Table(className="calls-table", children=[html.Thead(head), html.Tbody(body)])
    n_sp = sum(len(c["speakers"]) for c, _, _ in calls)
    stats = f"{len(calls)} calls · {n_sp} experts · {sum(1 for c, _, _ in calls if c['n_scores'])} scored"
    return table, stats
