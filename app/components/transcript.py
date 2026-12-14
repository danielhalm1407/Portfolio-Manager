"""Render a call's full cleaned transcript: used by the View-source drawer and the call page.

One function, two callers, so the drawer that opens beside a score and the standalone transcript
page (app/pages/call.py) always show a call the same way:

  * passages in order, with the speaker's NAME where the score ledger lets us resolve
    "Speaker 3" (portutils.research.calls.speaker_names), shown once per change of speaker;
  * the target passage (the quote being viewed) carries the class `src-target`, so
    assets/perspectives.js scrolls it into view, with the quoted words marked;
  * in source-selection mode, every passage gets an "Add as source" toggle.
"""

from __future__ import annotations

from dash import html

import console_data as data
from portutils.research.calls import speaker_names
from portutils.research.scores import latest_scores


def doc_speaker_map(doc_id: str) -> dict[str, str]:
    """'Speaker 3' -> 'Rick Rieder' for one document, from the scores that quote it."""
    rows = [r for r in latest_scores(data.load_theme_scores()).values() if r.doc_id == doc_id]
    labels = {p["passage_id"]: p["speaker"] for p in data.load_passages(doc_id)}
    return speaker_names(rows, labels)


def render_transcript(doc_id: str, target_pid: str | None = None, span: list | None = None,
                      edit_pids: list[str] | None = None, used: dict[str, list[str]] | None = None):
    # ============================================================================
    # DOCUMENT -> LIST OF DASH ELEMENTS.
    # target_pid/span  the passage to scroll to and the quoted words to mark in it.
    # edit_pids        when not None, source-selection mode: each passage gets an
    #                  add/remove toggle, lit if its id is in the list.
    # used             passage_id -> labels of scores that cite it (call page margin tags).
    # ============================================================================
    passages = data.load_passages(doc_id)
    if not passages:
        return [html.Div("This transcript is not on this machine. Run the ingestion pipelines "
                         "(ingest_podcasts.py, then build_passages.py) to view it.", className="src-missing")]
    names = doc_speaker_map(doc_id)
    out, last_speaker = [], None
    for p in passages:
        pid, label = p["passage_id"], p.get("speaker", "")
        speaker = names.get(label, label)
        # Name the speaker once per turn, not on every passage of a long answer.
        if speaker and speaker != last_speaker:
            out.append(html.Div(speaker, className="src-speaker"))
        last_speaker = speaker or last_speaker

        text = p["text"]
        is_target = pid == target_pid
        if is_target and span:
            s, e = span
            body = [text[:s], html.Mark(text[s:e], className="src-mark"), text[e:]]
        else:
            body = text
        children = [html.Span(body, className="src-text")]
        if used and pid in used:
            children.append(html.Div([html.Span(t, className="src-used-tag") for t in used[pid]],
                                     className="src-used"))
        if edit_pids is not None:
            on = pid in edit_pids
            children.append(html.Button("✓ Source" if on else "+ Add as source",
                                        id={"type": "padd", "pid": pid}, n_clicks=0,
                                        className="src-add" + (" src-add-on" if on else "")))
        cls = "src-p" + (" src-target" if is_target else "") + (" src-cited" if used and pid in used else "")
        out.append(html.Div(children, className=cls, id={"type": "srcp", "pid": pid}))
    return out
