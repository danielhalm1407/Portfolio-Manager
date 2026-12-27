"""The box that opens before any scoring job: what it will use, and which model (PAUL plan 17-15).

    from components.score_dialog import score_dialog      # once, in app/main.py's layout
    Output("score-request", "data", allow_duplicate=True)  # in a page: ask instead of starting

HOW A PAGE USES IT
------------------
A Score, refresh or Add calls button builds a JobSpec and passes it to console_data.ask_to_score,
which returns (request, message). The page writes the request to the `score-request` store; this box
opens on it, shows the calls, minutes and rough tokens, and starts the job only when the user presses
Start scoring. One box for every page, so no button can start Claude without the figures being shown.

THE MODEL
---------
The choice is reset to the default (config/settings.yaml, scoring.default_model) each time the box
opens. It is deliberately not remembered: another model is used only for the job it was chosen for.
"""

from __future__ import annotations

from dash import Input, Output, State, callback, ctx, dcc, html, no_update

import console_data as data
from portutils.research import jobs
from portutils.utils import config


def score_dialog():
    default = config.default_scoring_model()
    return html.Div([
        # What a page asked for (console_data.ask_to_score), or None while the box is closed.
        dcc.Store(id="score-request", data=None),
        html.Div(id="score-dialog", className="score-dialog", children=html.Div(
            className="score-box", role="dialog", **{"aria-modal": "true", "aria-label": "Start scoring"}, children=[
                html.Div(id="score-dialog-body"),
                dcc.RadioItems(id="score-model", className="score-models", value=default, options=[
                    {"value": m["id"], "label": html.Div([
                        html.B(m["name"]),
                        " · default" if m["id"] == default else "",
                        html.Div(m.get("note", ""), className="score-note"),
                    ])} for m in config.scoring_models()]),
                html.Div(className="score-actions", children=[
                    html.Span(id="score-dialog-msg", className="score-msg"),
                    html.Button("Cancel", id="score-cancel", n_clicks=0, className="tb-btn"),
                    html.Button("Start scoring", id="score-start", n_clicks=0, className="qp-btn qp-btn-primary"),
                ]),
            ])),
    ])


def usage_text(calls: int, minutes: int, tokens: int) -> str:
    """'3 calls · about 4 minutes · roughly 450,000 tokens'."""
    took = f"{minutes} minute{'s' * (minutes != 1)}" if minutes < 90 else f"{minutes / 60:.1f} hours"
    return f"{calls} call{'s' * (calls != 1)} · about {took} · roughly {tokens:,} tokens"


@callback(
    Output("score-dialog-body", "children"),
    Output("score-dialog", "className"),
    Output("score-model", "value"),
    Input("score-request", "data"),
)
def show(req):
    # Opens on a request, closes on None. The model goes back to the default either way.
    if not req:
        return [], "score-dialog", config.default_scoring_model()
    spec = req["spec"]
    replaces = " New ones take the place of any approved answers in this scope, which stay in the history."
    lines = [html.Div(spec["label"], className="score-title"),
             html.Div(usage_text(req["calls"], req["minutes"], req["tokens"]), className="score-usage"),
             html.Div("Rough figures from earlier jobs. The tokens count towards your Claude plan's limits.",
                      className="score-note"),
             html.Div("Answers arrive as proposed, for you to approve."
                      + (replaces if spec.get("replace_approved") else ""), className="score-note")]
    return lines, "score-dialog score-dialog-open", config.default_scoring_model()


@callback(
    Output("score-request", "data", allow_duplicate=True),
    Output("score-dialog-msg", "children"),
    Input("score-start", "n_clicks"),
    Input("score-cancel", "n_clicks"),
    State("score-request", "data"),
    State("score-model", "value"),
    prevent_initial_call=True,
    # Off while the job is being started, so a double click cannot start two.
    running=[(Output("score-start", "disabled"), True, False)],
)
def decide(_start, _cancel, req, model):
    # ============================================================================
    # START OR CANCEL. The job id is made here rather than when the box opened, so it
    # carries the time the job really started. If the job cannot start (another one is
    # running), the box stays open and says why.
    # ============================================================================
    if ctx.triggered_id == "score-cancel" or not req:
        return None, ""
    spec = jobs.JobSpec(**{**req["spec"], "job_id": jobs.new_job_id(), "model": model})
    ok, msg = data.start_scoring_job(spec)
    return (None, "") if ok else (no_update, msg)
