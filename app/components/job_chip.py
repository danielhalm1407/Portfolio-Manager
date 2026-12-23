"""The scoring-job chip on the Themes and Calls toolbars, and the "+ Add calls" link (plan 17-10).

    from components.job_chip import job_chip, register_job_chip
    register_job_chip("persp")            # once, at the page module's import
    ... job_chip("persp") ...              # inside the page's toolbar

WHAT IT SHOWS
-------------
"↻ Scoring 1/3 calls…" while a job runs, "Done: 4 proposed" or "Failed: …" after, nothing when no
job has run. It polls the newest status file (console_data.latest_job_status) every 3 s.

WHY A "DONE" STORE
------------------
`<prefix>-job-done` holds the id of the last FINISHED job. A page that draws scores (Themes) lists
it as an Input of its renderer, so the grid redraws once when a job lands, without polling the
ledger itself. The chip callback is that Store's only writer (one controller per Store).
"""

from __future__ import annotations

import dash
from dash import Input, Output, State, dcc, html, no_update

import console_data as data
from portutils.research import jobs


def job_chip(prefix: str):
    # The toolbar pieces: the Add calls link, the status chip, its poll timer and the done store.
    return html.Div(className="job-tools", children=[
        dcc.Link("+ Add calls", href="/calls/add", className="tb-btn tb-add"),
        html.Span(id=f"{prefix}-job-chip", className="job-chip"),
        dcc.Interval(id=f"{prefix}-job-poll", interval=3000),
        dcc.Store(id=f"{prefix}-job-done", data=None),
    ])


def register_job_chip(prefix: str) -> None:
    @dash.callback(
        Output(f"{prefix}-job-chip", "children"),
        Output(f"{prefix}-job-chip", "className"),
        Output(f"{prefix}-job-done", "data"),
        Input(f"{prefix}-job-poll", "n_intervals"),
        State(f"{prefix}-job-done", "data"),
    )
    def _poll(_n, done):
        # ============================================================================
        # ONE STATUS READ per tick. Running -> spinner chip; finished -> result chip,
        # and the done store moves to this job's id the first time it is seen
        # finished (that change is what redraws the Themes grid).
        # ============================================================================
        st = data.latest_job_status()
        if not st:
            return "", "job-chip", no_update
        live = jobs.is_live(st)
        cls = "job-chip " + ("job-run" if live else ("job-fail" if st.get("state") == "failed" else "job-done"))
        text = ("↻ " if live else "") + jobs.progress_text(st)
        finished = st["job_id"] if st.get("state") in ("done", "failed") else None
        return (html.Span(text, title=st.get("label", "")), cls,
                finished if finished and finished != done else no_update)
