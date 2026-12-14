"""One call's full cleaned transcript (path "/call?doc=<doc_id>&p=<passage>").

Opened from the calls tracker (title link) and from the transcript drawer's "Open call ↗".
Shows the call's metadata, then every passage with speaker names resolved. Passages that a score
cites are tinted and tagged with the score ("Semiconductors +60 · Mike Wilson"), so the call
reads as an annotated transcript. With `p=` the page scrolls to that passage.

The transcript itself is rendered by components/transcript.py, the same function the drawer on
the Themes page uses.
"""

from __future__ import annotations

import sys
from pathlib import Path

import dash
from dash import dcc, html

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import console_data as data  # noqa: E402
from components.transcript import render_transcript  # noqa: E402
from portutils.research.scores import latest_scores  # noqa: E402

dash.register_page(__name__, path="/call", name="Call", title="Call transcript")


def _fmt(v: int) -> str:
    return f"{v:+d}" if v else "0"


def layout(doc: str | None = None, p: str | None = None, **_):
    if not doc:
        return html.Div(className="persp-page", children=[
            html.P("No call selected."), dcc.Link("← All calls", href="/calls", className="src-open")])
    meta = data.load_document(doc) or {}
    rows = [r for r in latest_scores(data.load_theme_scores()).values() if r.doc_id == doc]
    sub_name = {s["id"]: s["name"] for t in data.research_themes() for s in t["sub_themes"]}

    # passage_id -> tags of the scores that cite it.
    used: dict[str, list[str]] = {}
    for r in rows:
        for pid in r.passage_ids:
            used.setdefault(pid, []).append(f"{sub_name[r.sub_theme_id]} {_fmt(r.score)} · {r.commentator}")
    target = f"{doc}#{p}" if p else None
    span = None
    if target:
        span = next((r.quote_spans[target] for r in rows if target in r.quote_spans), None)

    when = str(meta.get("published", ""))[:16].replace("T", " ")
    return html.Div(className="persp-page call-page", children=[
        dcc.Link("← All calls", href="/calls", className="src-open"),
        html.Div(className="call-head", children=[
            html.Div(meta.get("show", ""), className="src-show"),
            html.H2(meta.get("title", doc)),
            html.Div(" · ".join(x for x in [
                f"{when} UTC" if when else "",
                f"{round(meta['duration_s'] / 60)} min" if meta.get("duration_s") else "",
                f"{len(rows)} scores from {len({r.commentator for r in rows})} speakers" if rows else "not yet scored",
            ] if x), className="src-when"),
        ]),
        html.Div(render_transcript(doc, target_pid=target, span=span, used=used), className="call-body"),
    ])
