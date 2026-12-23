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


def question_before(doc_id: str, pid: str, limit: int = 260) -> str:
    """The question put to the speaker of passage `pid`: the nearest earlier passage by someone else.

    Interview trackers show the question above each quoted answer; a podcast has no question
    list, but the host's line just before the answer plays that role. Returns "" when the
    passage opens the call or the transcript has no speaker labels (Whisper).
    """
    passages = data.load_passages(doc_id)
    idx = next((i for i, p in enumerate(passages) if p["passage_id"] == pid), None)
    if idx is None or not passages[idx].get("speaker"):
        return ""
    me = passages[idx]["speaker"]
    for p in reversed(passages[:idx]):
        if p.get("speaker") and p["speaker"] != me:
            text = p["text"]
            return text if len(text) <= limit else "…" + text[-(limit - 1):].split(" ", 1)[-1]
    return ""


def render_transcript(doc_id: str, target_pid: str | None = None, span: list | None = None,
                      edit_pids: list[str] | None = None, used: dict[str, list[str]] | None = None,
                      focus: str | None = None, only_focus: bool = False):
    # ============================================================================
    # DOCUMENT -> LIST OF DASH ELEMENTS.
    # target_pid/span  the passage to scroll to and the quoted words to mark in it.
    # edit_pids        when not None, source-selection mode: each passage gets an
    #                  add/remove toggle, lit if its id is in the list.
    # used             passage_id -> labels of scores that cite it (call page margin tags).
    # focus            a speaker's name: their passages are emphasised; with only_focus,
    #                  just their turns are shown, each with the question put to them.
    # ============================================================================
    passages = data.load_passages(doc_id)
    if not passages:
        return [html.Div("This transcript is not on this machine. Run the ingestion pipelines "
                         "(ingest_podcasts.py, then build_passages.py) to view it.", className="src-missing")]
    names = doc_speaker_map(doc_id)
    if focus and only_focus:
        # Keep the focus speaker's passages, plus the other speaker's line just before each of
        # their turns (the question), with a gap marker where the transcript skips ahead.
        keep, prev_name = set(), None
        for i, p in enumerate(passages):
            name = names.get(p.get("speaker", ""), p.get("speaker", ""))
            if name == focus:
                keep.add(i)
                if prev_name != focus and i > 0:
                    keep.add(i - 1)
            prev_name = name
        shown = [(i, passages[i]) for i in sorted(keep)]
    else:
        shown = list(enumerate(passages))
    out, last_speaker, last_i = [], None, None
    for i, p in shown:
        if last_i is not None and i != last_i + 1:
            out.append(html.Div("· · ·", className="src-gap"))
            last_speaker = None
        last_i = i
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
        on = edit_pids is not None and pid in edit_pids
        if edit_pids is not None:
            # The label says what a click DOES (17-12, user 2026-12-19): "Remove from source" on a
            # chosen passage, which stays lit blue so it reads as a current source.
            children.append(html.Button("Remove from source" if on else "+ Add as source",
                                        id={"type": "padd", "pid": pid}, n_clicks=0,
                                        className="src-add" + (" src-add-on" if on else "")))
        is_focus = bool(focus) and speaker == focus
        cls = ("src-p" + (" src-target" if is_target else "") + (" src-cited" if used and pid in used else "")
               + (" src-focus" if is_focus else "") + (" src-dim" if focus and not is_focus and not is_target else "")
               + (" src-chosen" if on else ""))
        # data-speaker / data-pid: read by the call view's search bar (assets/perspectives.js), which
        # filters passages by their words or their speaker without a server round trip.
        out.append(html.Div(children, className=cls, id={"type": "srcp", "pid": pid},
                            **{"data-speaker": speaker or "", "data-pid": pid}))
    return out
