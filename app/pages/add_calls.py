"""Add calls (path "/calls/add"): pull new episodes from chosen shows, then score them (PAUL plan 17-10).

============================================================================
LAYOUT AND STATE — spec: app/research_pages.md · plan: .paul/phases/17-theme-scoring-console/17-10-PLAN.md
============================================================================
Opened from "+ Add calls" on the Themes and Calls toolbars.

  table     one row per podcast in config/sources.yaml: a tick box, the show, what is on this
            machine already, how many new episodes the feed has, what the feed publishes (with a
            link to it), and how the text is got. The feed check (src/pipelines/check_sources.py)
            fills the last four columns after the page opens; a show whose check fails is greyed out
            with the reason.
  newsletters  a last, always-disabled row: they come in through Claude with the Gmail connector
            (plan 09-03), not a script.
  select all   one tick box in the tick column's header, three states (skill tick-box-select-all):
            ticked = every enabled show, empty = none, a dash = some. Rows start UNTICKED: pulling is
            an action the user opts into per show.
  individual   (2026-12-24) a show, then a searchable list of its episodes not on this machine: only
            those are pulled, whatever is ticked above. Picks from several shows add up.
  start     "Score after pulling" (on by default) and Start. With scoring on, the start box shows the
            size and the model choice first (components/score_dialog.py). The job runs as its own process
            (src/pipelines/regenerate_job.py); the log below follows its status file every 2 s.

Without Claude Code on the machine (the Render copy), pulling still works and scoring is off.
============================================================================
"""

from __future__ import annotations

import sys
from pathlib import Path

import dash
from dash import ALL, Input, Output, State, ctx, dcc, html, no_update

# The app directory on the path, so `console_data` imports the same way whether the app is
# started from the repo root or from app/ (as in the other pages).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import console_data as data  # noqa: E402
from portutils.research import jobs  # noqa: E402

dash.register_page(__name__, path="/calls/add", name="Add calls", title="Add calls")

# How each transcript method reads on the page.
_METHOD_LABEL = {"feed_tag": "Transcript file in the feed", "show_notes": "Copied from the show notes",
                 "whisper": "Transcribed here from audio"}
# The same three in full, under the table.
_METHOD_HELP = [
    ("feed_tag", "the publisher attaches a transcript to each episode, so it is quick."),
    ("show_notes", "the publisher pastes the transcript into the episode description, so it is quick."),
    ("whisper", "the feed has audio only, so this computer downloads it and turns speech into text with "
                "Whisper. Slower, and names can be misspelt. Needs Whisper and ffmpeg installed."),
]
_SCORE_LABEL = " Score the new calls after pulling (Claude Code)"
_NO_CLAUDE = (" Score the new calls after pulling: needs the Claude Code command-line tool. Install it, run "
              "claude once to sign in, then restart this console.")


def layout():
    claude = data.claude_available()
    return html.Div(className="persp-page calls-page addc-page", children=[
        # The ticked source keys; the one Store the select-all controller writes.
        dcc.Store(id="addc-checks", data=None),
        # Polls the newest job's status while the page is open (cheap: one small JSON read).
        dcc.Interval(id="addc-poll", interval=2000),
        html.Div(className="persp-toolbar", children=[
            html.Div(className="tb-left", children=[
                dcc.Link("← Calls", href="/calls", className="tb-btn"),
                html.Span("Add calls", className="tb-title"),
                html.Span("Pull new episodes from the shows you tick, then score them.", className="tb-stats"),
            ]),
            html.Button("Re-check feeds", id="addc-recheck", n_clicks=0, className="tb-btn"),
        ]),
        html.Div(className="addc-body", children=[
            dcc.Loading(html.Div(id="addc-table"), type="dot", color="#2f6fde"),
            html.Ul(className="addc-help", children=[
                html.Li([html.B(_METHOD_LABEL[m]), ": " + text]) for m, text in _METHOD_HELP]),
            html.Div(className="addc-single", children=[
                html.B("Or choose individual calls"),
                # Sized through their wrappers: the dropdown's own class lands on an inner element.
                html.Div(className="addc-dd-show", children=dcc.Dropdown(
                    id="addc-show", placeholder="Any show",
                    options=[{"label": s["name"], "value": s["key"]} for s in data.podcast_sources()])),
                html.Div(className="addc-dd-eps", children=dcc.Dropdown(
                    id="addc-episodes", multi=True, placeholder="Search by title or date…", options=[])),
            ]),
            html.Div(className="addc-actions", children=[
                dcc.Checklist(id="addc-score", className="addc-score",
                              options=[{"label": _SCORE_LABEL if claude else _NO_CLAUDE,
                                        "value": "on", "disabled": not claude}],
                              value=["on"] if claude else []),
                html.Button("Start", id="addc-start", n_clicks=0, className="qp-btn qp-btn-primary addc-start"),
                html.Span(id="addc-msg", className="addc-msg"),
            ]),
            html.Div(id="addc-status", className="addc-status"),
        ]),
    ])


def _row_state(res: dict | None) -> tuple[bool, str, str, str]:
    # One show's feed-check result -> (enabled, new, transcript, note) for its row.
    if res is None:
        return False, "…", "…", "checking feed"
    if not res.get("ok"):
        return False, str(res.get("new", "")) if res.get("episodes") else "—", "—", res.get("error", "check failed")
    method = res.get("working_method", "")
    note = f"newest {res['newest_date']}: {res['newest'][:60]}" if res.get("newest") else ""
    return True, str(res.get("new", 0)), _METHOD_LABEL.get(method, method), note


def _feed_cell(res: dict | None):
    # What the feed publishes, and a link to the public RSS feed itself.
    if res is None:
        return "…"
    link = html.A("RSS", href=res["feed_url"], target="_blank", rel="noreferrer", className="qp-link")
    return [res["carries"] + " · ", link] if res.get("carries") else link


@dash.callback(
    Output("addc-table", "children"),
    Input("addc-recheck", "n_clicks"),
    Input("addc-checks", "data"),
)
def render_table(_recheck, checks):
    # ============================================================================
    # THE SOURCE TABLE. The feed check runs here (cached 10 min in console_data);
    # "Re-check feeds" forces a fresh one. The master tick box's three states are
    # computed from the enabled rows only, so a greyed-out show never blocks "all".
    # ============================================================================
    force = ctx.triggered_id == "addc-recheck"
    results = {r["key"]: r for r in data.check_podcast_sources(force=force)}
    sources = data.podcast_sources()
    checks = set(checks or [])
    enabled = {s["key"] for s in sources if _row_state(results.get(s["key"]))[0]}
    ticked = checks & enabled
    state = "all" if enabled and ticked == enabled else ("some" if ticked else "none")

    head = html.Tr([
        # The master: one tick box in the tick column's header (skill tick-box-select-all).
        html.Th(html.Div(dcc.Checklist([{"label": "", "value": "all"}], ["all"] if state == "all" else [],
                                       id="addc-master", className="osel"),
                         className="tri", title="Select / deselect all", **{"data-state": state}),
                className="tick-cell"),
        html.Th("Show"), html.Th("On this machine to"), html.Th("New in feed", className="num"),
        html.Th("Feed"), html.Th("How we get the text"), html.Th("Newest episode, or what is missing"),
    ])
    rows = []
    for s in sources:
        on, new, method, note = _row_state(results.get(s["key"]))
        rows.append(html.Tr(className="" if on else "addc-off", children=[
            html.Td(dcc.Checklist([{"label": "", "value": s["key"], "disabled": not on}],
                                  [s["key"]] if s["key"] in ticked else [],
                                  id={"type": "addc-row", "key": s["key"]}, className="osel"), className="tick-cell"),
            html.Td(s["name"], className="addc-name"),
            html.Td(s["on_disk_latest"] or "nothing yet"),
            html.Td(new, className="num"),
            html.Td(_feed_cell(results.get(s["key"])), className="addc-feed"),
            html.Td(method),
            html.Td(note, className="addc-note", title=note),
        ]))
    # Newsletters: never a script source, so always disabled, with the reason in place.
    rows.append(html.Tr(className="addc-off", children=[
        html.Td(dcc.Checklist([{"label": "", "value": "gmail", "disabled": True}], [],
                              id={"type": "addc-row", "key": "gmail"}, className="osel"), className="tick-cell"),
        html.Td("Newsletters (Gmail)", className="addc-name"), html.Td("—"), html.Td("—", className="num"),
        html.Td("Email"), html.Td("Claude + Gmail connector"),
        html.Td("Not scriptable: comes in through Claude with Gmail (plan 09-03)", className="addc-note"),
    ]))
    return html.Table([html.Thead(head), html.Tbody(rows)], className="addc-table")


@dash.callback(
    Output("addc-checks", "data"),
    Input("addc-master", "value"),
    Input({"type": "addc-row", "key": ALL}, "value"),
    State({"type": "addc-row", "key": ALL}, "id"),
    State({"type": "addc-row", "key": ALL}, "options"),
    prevent_initial_call=True,
)
def select(master, rows, ids, options):
    # ============================================================================
    # THE ONE CONTROLLER for the ticks (skill tick-box-select-all): the master and
    # the rows both feed it, so there is no circular callback between them.
    #   master clicked -> every enabled row on (ticked) or off (cleared)
    #   a row clicked  -> just that row; the master's state is recomputed on redraw
    # ============================================================================
    enabled = [i["key"] for i, opt in zip(ids, options) if not opt[0].get("disabled")]
    if ctx.triggered_id == "addc-master":
        return enabled if master else []
    return [k for v in rows for k in (v or []) if k in enabled]


@dash.callback(
    Output("addc-episodes", "options"),
    Input("addc-show", "value"),
    # The table redraws once the feed check is in, which is when the episode lists exist.
    Input("addc-table", "children"),
    State("addc-episodes", "value"),
)
def episode_options(show, _table, picked):
    # ============================================================================
    # THE INDIVIDUAL EPISODES: each show's newest ones not on this machine, from the
    # same cached feed check as the table. An option's value is "source|guid".
    # Episodes already picked stay listed when the show changes: a dropdown drops a
    # chosen value that is no longer among its options.
    # ============================================================================
    if not _table:
        return []       # the page is still on its first feed check; a second one here would double it
    names = {s["key"]: s["name"] for s in data.podcast_sources()}
    keep = set(picked or [])
    options = []
    for res in data.check_podcast_sources():
        for ep in res.get("recent", []):
            value = f"{res['key']}|{ep['guid']}"
            if show in (None, res["key"]) or value in keep:
                options.append((ep["date"], {"label": f"{ep['date']} · {ep['title']} · {names[res['key']]}", "value": value}))
    return [o for _, o in sorted(options, key=lambda x: x[0], reverse=True)]


@dash.callback(
    Output("score-request", "data", allow_duplicate=True),
    Output("addc-msg", "children"),
    Input("addc-start", "n_clicks"),
    State("addc-checks", "data"),
    State("addc-score", "value"),
    State("addc-episodes", "value"),
    prevent_initial_call=True,
)
def start(_n, checks, score, picked=None):
    # Start one add-calls job; console_data refuses while another job runs. Individual picks win over
    # the ticked shows, so a tick left on by accident cannot pull a whole show as well.
    episodes: dict[str, list[str]] = {}
    for value in picked or []:
        source, guid = value.split("|", 1)
        episodes.setdefault(source, []).append(guid)
    if not checks and not episodes:
        return no_update, "Tick a show or choose a call first."
    sources = sorted(episodes or checks)
    label = (f"Add {len(picked)} call{'s' * (len(picked) != 1)}" if episodes
             else f"Add calls: {len(sources)} show{'s' * (len(sources) != 1)}")
    spec = jobs.JobSpec(job_id=jobs.new_job_id(), kind="add-calls", sources=sources,
                        score=bool(score), label=label, episodes=episodes)
    if not score:
        # Pulling alone uses no Claude, so it starts at once.
        _ok, msg = data.start_scoring_job(spec)
        return no_update, msg
    # The calls to come: the picks, or what the feed check says each ticked show would pull.
    n = len(picked) if episodes else sum(r["new"] for r in data.check_podcast_sources() if r["key"] in sources)
    if not n:
        return no_update, "Nothing new to pull from these shows."
    return data.ask_to_score(spec, n)


@dash.callback(
    Output("addc-status", "children"),
    Output("addc-start", "disabled"),
    Input("addc-poll", "n_intervals"),
)
def poll(_n):
    # The newest job's progress line and the tail of its log; Start is off while a job runs.
    st = data.latest_job_status()
    if not st:
        return html.Div("No job has run yet.", className="qp-muted"), False
    live = jobs.is_live(st)
    return html.Div([
        html.Div([html.B(st.get("label") or st["job_id"]), html.Span(" · " + jobs.progress_text(st))],
                 className="addc-status-head"),
        html.Pre("\n".join(st.get("log", [])[-14:]), className="addc-log"),
        dcc.Link("Open Themes →", href="/themes", className="qp-link") if st.get("state") == "done" else None,
    ]), live
