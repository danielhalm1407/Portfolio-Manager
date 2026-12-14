"""One call's full cleaned transcript (path "/call?doc=<doc_id>[&who=<name>][&p=<passage>]").

Opened from the calls tracker (a call title, or an expert's ↗), from the sidebar's "View call ↗",
and from the call view's "View call ↗". The whole call takes the page:

  header     show, title, time, length, how many scores it carries.
  person     with `who=`: that expert's card (role, company, their scores in this call) and a
             toggle "Only <who>'s sections": the call reduced to their turns, each preceded by
             the question put to them. Off by default; their turns are emphasised either way.
  body       every passage with speakers named where the score ledger resolves them; passages
             a score cites are tagged ("Nvidia -70 · Ted Mortonson"). With `p=`, or `who=`
             alone, the page scrolls to that passage / their first turn.

The transcript itself is rendered by components/transcript.py, the same function the call view on
the Themes page uses.
"""

from __future__ import annotations

import sys
from pathlib import Path

import dash
from dash import Input, Output, State, dcc, html

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import console_data as data  # noqa: E402
from components.transcript import doc_speaker_map, render_transcript  # noqa: E402
from portutils.research.scores import latest_scores, score_colour  # noqa: E402

dash.register_page(__name__, path="/call", name="Call", title="Call transcript")


def _fmt(v: int) -> str:
    return f"{v:+d}" if v else "0"


def _body(doc: str, who: str | None, p: str | None, only: bool):
    # ============================================================================
    # THE TRANSCRIPT for the page. The scroll target is the requested passage, else
    # the expert's first turn, so arriving "at" a person lands on them.
    # ============================================================================
    rows = [r for r in latest_scores(data.load_theme_scores()).values() if r.doc_id == doc]
    sub_name = {s["id"]: s["name"] for t in data.research_themes() for s in t["sub_themes"]}
    used: dict[str, list[str]] = {}
    for r in rows:
        for pid in r.passage_ids:
            used.setdefault(pid, []).append(f"{sub_name[r.sub_theme_id]} {_fmt(r.score)} · {r.commentator}")
    target = f"{doc}#{p}" if p else None
    if target is None and who:
        names = doc_speaker_map(doc)
        target = next((x["passage_id"] for x in data.load_passages(doc)
                       if names.get(x.get("speaker", ""), x.get("speaker", "")) == who), None)
    span = next((r.quote_spans[target] for r in rows if target and target in r.quote_spans), None)
    return render_transcript(doc, target_pid=target, span=span, used=used, focus=who or None, only_focus=only)


def layout(doc: str | None = None, who: str | None = None, p: str | None = None, **_):
    if not doc:
        return html.Div(className="persp-page call-page", children=[
            html.P("No call selected."), dcc.Link("← All calls", href="/calls", className="src-open")])
    meta = data.load_document(doc) or {}
    rows = [r for r in latest_scores(data.load_theme_scores()).values() if r.doc_id == doc]
    when = str(meta.get("published", ""))[:16].replace("T", " ")

    person = None
    if who:
        info = data.commentator_info(who)
        mine = [r for r in rows if r.commentator == who]
        sub_name = {x["id"]: x["name"] for t in data.research_themes() for x in t["sub_themes"]}
        tags = []
        for r in mine:
            bg, ink = score_colour(r.score)
            tags.append(html.Span(f"{sub_name[r.sub_theme_id]} {_fmt(r.score)}", className="qp-badge",
                                  style={"backgroundColor": bg, "color": ink}))
        person = html.Div(className="call-person", children=[
            html.Div([
                html.Div(who, className="call-person-name"),
                html.Div(" · ".join(x for x in [info.get("role", ""), info.get("company", "")] if x), className="qp-muted"),
                html.Div(tags, className="call-tags") if tags else None,
            ]),
            dcc.Checklist(id="call-only", options=[{"label": f"Only {who}'s sections", "value": "only"}],
                          value=[], className="call-only"),
        ])

    return html.Div(className="persp-page call-page", children=[
        dcc.Store(id="call-args", data={"doc": doc, "who": who, "p": p}),
        dcc.Link("← All calls", href="/calls", className="src-open"),
        html.Div(className="call-head", children=[
            html.Div(meta.get("show", ""), className="src-show"),
            html.H2(meta.get("title", doc)),
            html.Div(" · ".join(x for x in [
                f"{when} UTC" if when else "",
                f"{round(meta['duration_s'] / 60)} min" if meta.get("duration_s") else "",
                f"{len(rows)} scores from {len({r.commentator for r in rows})} experts" if rows else "not yet scored",
            ] if x), className="src-when"),
            person,
        ]),
        html.Div(_body(doc, who, p, False), id="call-body", className="call-body"),
    ])


@dash.callback(
    Output("call-body", "children"),
    Input("call-only", "value"),
    State("call-args", "data"),
    prevent_initial_call=True,
)
def toggle_only(value, args):
    # "Only <who>'s sections": redraw the call reduced to their turns (with the questions put to them).
    return _body(args["doc"], args.get("who"), args.get("p"), bool(value))
