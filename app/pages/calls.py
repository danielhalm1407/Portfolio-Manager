"""Calls tracker (path "/calls"): every call, and every speaker in it, with their metadata.

============================================================================
LAYOUT — plan .claude/plans/theme-scoring-console.md
============================================================================
Modelled on an interview tracker: one row per call (podcast episode or newsletter), expandable
into one row per speaker. By default every call is open, so the list reads speaker by speaker
under their call; "Calls only" collapses it to one row per call.

  call row     date & time (ET), show, title, duration, speakers, scores, transcript method.
               The title opens the cleaned transcript (/call?doc=...).
  speaker row  name, role, company, the segments (themes) they spoke to, and their score count.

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

dash.register_page(__name__, path="/calls", name="Calls", title="Calls tracker")

_ET = ZoneInfo("America/New_York")
_METHOD = {"feed_tag": "Feed transcript", "show_notes": "Show-notes transcript",
           "whisper": "Whisper (local)", "gmail_connector": "Newsletter (Gmail)"}


def _when(published) -> str:
    """'Thu 10 Dec 2026 · 12:45 ET' from the stored ISO timestamp (UTC unless it says otherwise)."""
    try:
        dt = datetime.fromisoformat(str(published))
    except ValueError:
        return str(published)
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
    for d in data.list_documents():
        rows = by_doc.get(d["doc_id"], [])
        speakers = {}
        for r in rows:
            sp = speakers.setdefault(r.commentator, {
                "name": r.commentator, **{"role": "", "company": r.house},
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
        calls.append({**d, "speakers": list(speakers.values()), "n_scores": len(rows)})
    return calls


def layout():
    return html.Div(className="persp-page calls-page", children=[
        dcc.Store(id="calls-collapsed", data=[]),
        html.Div(className="persp-head", children=[
            html.Div([html.H2("Calls"), html.Div(id="calls-stats", className="persp-stats")]),
            dcc.RadioItems(id="calls-mode", value="speakers", inline=True, className="calls-mode",
                           options=[{"label": "Calls and speakers", "value": "speakers"},
                                    {"label": "Calls only", "value": "calls"}]),
        ]),
        html.Div(id="calls-table-wrap", className="persp-table-wrap calls-wrap"),
    ])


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


@dash.callback(
    Output("calls-table-wrap", "children"),
    Output("calls-stats", "children"),
    Input("calls-collapsed", "data"),
    Input("calls-mode", "value"),
)
def render_calls(collapsed, mode):
    collapsed = set(collapsed or [])
    calls = _calls()
    head = html.Tr([html.Th(h) for h in
                    ["", "Date & time", "Show", "Call / speaker", "Role", "Company", "Segments",
                     "Scores", "Length", "Transcript"]])
    body = []
    for c in calls:
        open_ = mode == "speakers" and c["doc_id"] not in collapsed
        mins = f"{round(c['duration_s'] / 60)} min" if c.get("duration_s") else "—"
        body.append(html.Tr(className="calls-call-row", children=[
            html.Td(html.Button("▾" if open_ else "▸", id={"type": "ctoggle", "doc": c["doc_id"]}, n_clicks=0,
                                className="persp-toggle", disabled=mode != "speakers")),
            html.Td(_when(c.get("published", "")), className="calls-when"),
            html.Td(c.get("show", "")),
            html.Td(dcc.Link(c.get("title", c["doc_id"]), href=f"/call?doc={c['doc_id']}", className="calls-title")),
            html.Td(f"{len(c['speakers'])} speaker{'s' if len(c['speakers']) != 1 else ''}", className="calls-muted"),
            html.Td(""), html.Td(""),
            html.Td(str(c["n_scores"]) if c["n_scores"] else "—", className="calls-num"),
            html.Td(mins, className="calls-num"),
            html.Td(_METHOD.get(c.get("transcript_method", ""), c.get("transcript_method", "")), className="calls-muted"),
        ]))
        if not open_:
            continue
        for sp in c["speakers"]:
            segs = sorted(sp["segments"])
            body.append(html.Tr(className="calls-speaker-row", children=[
                html.Td(""), html.Td(""), html.Td(""),
                html.Td(html.Span(sp["name"], className="calls-name")),
                html.Td(sp.get("role", "")),
                html.Td(sp.get("company", "")),
                html.Td([html.Span(s, className="calls-seg") for s in segs] or "—"),
                html.Td(str(sp["scores"]) if sp["scores"] else "—", className="calls-num"),
                html.Td(""), html.Td(""),
            ]))
    table = html.Table(className="calls-table", children=[html.Thead(head), html.Tbody(body)])
    n_sp = sum(len(c["speakers"]) for c in calls)
    scored = sum(1 for c in calls if c["n_scores"])
    stats = f"{len(calls)} calls · {n_sp} speakers · {scored} calls scored"
    return table, stats
