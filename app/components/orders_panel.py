"""The panel under the chart: Suggested orders | Trades | Orders.

SUGGESTED ORDERS (plans 10-08 / 10-09)
--------------------------------------
By default the tab is READ-ONLY: today's orders for the target book (the Trading 212 pie at
95% plus the put hedge), with the run's status ("sent, each at once or at its market's next
open" or "not sent: TWS not connected") and each order's scheduled time. The daily run sends
them on its own whenever paper TWS is reachable (app/main.py starts it). Until 2026-12-07 each
order waited until one hour after its market opened; now it fires at once while its market is
open (the US puts in New York hours) and at the next open otherwise. Refresh re-reads the
newest run's file, so the table can be brought up to date without waiting for the poll.

Edit turns the tab into an editor:
  * one row per holding, its input the % of the book AFTER rebalancing;
  * delete a row (x) to cancel it: target 0, so a holding is sold;
  * add any ticker from the watch list on the right (nothing outside it);
  * a line under the table says how much weight is left to allocate, or by how much it is
    over, counting the hedge-and-cash reserve the book keeps outside the pie;
  * Save (only at 100%) replaces the working orders, keeping their scheduled time;
  * Execute now sends the rows you changed (all rows if none changed), cancelling their
    working orders first: "2.5% SMH, replacing what was sent", or a top-up after today's
    rebalance has filled, which buys only the difference.
Save and Execute now run in a background thread (a run talks to TWS for up to a couple of
minutes); a poll refreshes the table and the status line when it finishes.

Only the paper account trades: suggest_orders checks the account TWS reports.
"""

from __future__ import annotations

import datetime as dt
import sys
import threading
from pathlib import Path

import dash
from dash import Input, Output, State, ctx, dash_table, dcc, html, no_update

from .watchlist import fmt_pct, fmt_price

# The pipelines folder, for the run itself (suggest_orders imports rebalance_live and the
# paper log from beside it).
_REPO = Path(__file__).resolve().parents[2]
for p in (_REPO / "src", _REPO / "src" / "pipelines"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

# ----------------------------------------------------------------------------------------
# BACKGROUND JOB: one run at a time, its outcome read by the poll.
# ----------------------------------------------------------------------------------------
JOB = {"running": False, "message": "", "version": 0}
_JOB_LOCK = threading.Lock()


def start_job(label: str, **kwargs) -> bool:
    # ============================================================================
    # Run suggest_orders.run(**kwargs) on a worker thread. Refuses (returns False) while a
    # run is already going: two runs at once would read the same working orders and both
    # decide to send. The message and version are what the panel's poll shows.
    # ============================================================================
    with _JOB_LOCK:
        if JOB["running"]:
            return False
        JOB.update(running=True, message=f"{label}: running…")

    def work():
        try:
            import suggest_orders as S
            out = S.run(**kwargs)
            msg = f"{label}: {out['status']}"
        except SystemExit as exc:          # check_account_allowed refuses with SystemExit
            msg = f"{label}: refused: {exc}"
        except Exception as exc:  # noqa: BLE001 — the panel must say what failed, not die
            msg = f"{label}: failed: {exc}"
        with _JOB_LOCK:
            JOB.update(running=False, message=f"{msg} ({dt.datetime.now():%H:%M})",
                       version=JOB["version"] + 1)

    threading.Thread(target=work, daemon=True).start()
    return True


# ----------------------------------------------------------------------------------------
# READ-ONLY TABLE
# ----------------------------------------------------------------------------------------

def _num(text, cls="num"):
    return html.Td(text, className=cls)


def _gbp(x, signed=False):
    if x is None:
        return "—"
    s = f"£{abs(x):,.0f}"
    return (("+" if x >= 0 else "−") + s) if signed else s


def _when(row) -> str:
    # "09:00 Tue" from the ISO time a row will fire at; "now" / status for the rest.
    fires = getattr(row, "fires_at", "") or ""
    if fires and fires != "now":
        try:
            t = dt.datetime.fromisoformat(fires)
            return f"{t:%a %H:%M} {t.tzname() or ''}".strip()
        except ValueError:
            return fires
    return fires or getattr(row, "status", "")


def suggestion_row(o) -> html.Tr:
    """One suggested order. The reason cell links to /reasoning/<id> and shows a hover card."""
    reason = html.Div([
        # target=_blank: the reasoning page opens beside the console, not over it.
        html.A(o.reason_short, href=f"/reasoning/{o.id}", target="_blank", className="reason-link"),
        html.Div([
            html.Div(o.instrument, className="card-title"),
            html.Div([html.B("Thesis "), o.thesis]),
            html.Div([html.B("Risk "), o.risk]),
            html.Div([html.B("Trigger "), o.trigger]),
            html.Div("click for the full case ↗", className="card-foot"),
        ], className="hover-card"),
    ], className="reason-wrap")
    side = "pos" if o.units > 0 else "neg"
    return html.Tr([
        html.Td(o.instrument, className="sym"),
        _num(f"{o.units:+,.0f}", f"num {side}"),
        _num(fmt_price(o.price)),
        _num(_gbp(o.value, signed=True), f"num {side}"),
        _num(fmt_pct(o.start_weight, signed=False)),
        _num(fmt_pct(o.end_weight, signed=False)),
        _num(fmt_pct(o.suggested_weight, signed=False)),
        html.Td(_when(o), className="num"),
        html.Td(getattr(o, "ack", "") or getattr(o, "status", ""), className="muted"),
        html.Td(reason, className="reason"),
    ])


def suggestions_table(orders, meta=None) -> html.Div:
    meta = meta or {}
    head = ["Instrument", "Units", "Price £", "Value", "Start wgt", "End wgt", "Target wgt",
            "Fires", "State", "Reason"]
    demo = meta.get("demo", any(o.demo for o in orders))
    when = (meta.get("generated_at") or "")[:16].replace("T", " ")
    return html.Div([
        html.Div([
            html.Span(f"Suggested orders · {meta.get('book') or 'demo'}", className="panel-title"),
            html.Span(meta.get("status", ""), className="badge",
                      title=f"daily run of {when}" if when else ""),
            html.Span(f"run {when}", className="muted") if when else None,
            html.Span("demo reasoning", className="badge demo") if demo else None,
        ], className="panel-head"),
        html.Table([
            html.Thead(html.Tr([html.Th(h, className="" if h in ("Instrument", "Reason") else "num")
                                for h in head])),
            html.Tbody([suggestion_row(o) for o in orders]),
        ], className="orders-table"),
    ])


# ----------------------------------------------------------------------------------------
# EDITOR
# ----------------------------------------------------------------------------------------

def editor() -> html.Div:
    return html.Div([
        html.Div("Targets after rebalancing (% of the book). Delete a row to cancel it; puts "
                 "and cash keep their reserve.", className="muted"),
        dash_table.DataTable(
            id="edit-table", row_deletable=True, sort_action="native", page_size=60,
            columns=[{"name": "Instrument", "id": "symbol", "editable": False},
                     {"name": "Now %", "id": "current_pct", "type": "numeric", "editable": False,
                      "format": {"specifier": ".2f"}},
                     {"name": "Target % after", "id": "target_pct", "type": "numeric",
                      "editable": True, "format": {"specifier": ".2f"}}],
            style_table={"maxHeight": "320px", "overflowY": "auto"},
            style_cell={"backgroundColor": "#111", "color": "#ddd", "border": "1px solid #2a2f36",
                        "fontSize": 11, "padding": "4px"},
            style_header={"backgroundColor": "#1f2a37", "fontWeight": "bold"},
            style_data_conditional=[{"if": {"column_id": "target_pct"},
                                     "backgroundColor": "#18222e"}]),
        html.Div([
            dcc.Dropdown(id="edit-add", placeholder="add a watch-list ticker…", className="dd",
                         style={"minWidth": "220px"}),
            html.Button("Add", id="edit-add-btn", className="btn small"),
            html.Span(id="edit-alloc", className="badge"),
        ], className="row"),
        html.Div([
            html.Button("Save", id="edit-save", className="btn primary", disabled=True,
                        title="Replace the working orders with these targets (same scheduled time)"),
            html.Button("Execute now", id="edit-now", className="btn",
                        title="Send the changed rows (all rows if none changed) at once"),
            html.Button("Cancel edit", id="edit-cancel", className="btn"),
        ], className="row"),
    ], id="sugg-editor", style={"display": "none"})


def orders_panel(orders, meta=None) -> dcc.Tabs:
    return dcc.Tabs(value="suggested", className="tabs", children=[
        dcc.Tab(label="Suggested orders", value="suggested", className="tab",
                selected_className="tab--selected", children=html.Div([
                    # The two actions are styled like the page tabs at the top (Console / Themes /
                    # Conviction): blue lettering in a bordered rectangle (user, 2026-12-07), and
                    # spaced apart by .orders-actions so one is not clicked for the other.
                    html.Div([
                        html.Button("Edit", id="orders-edit-btn", className="btn nav-btn"),
                        html.Button("Run & send now", id="orders-run-btn", className="btn nav-btn",
                                    title="Recompute today's rebalance and send it, each order "
                                          "at once, or at its market's next open"),
                        # Refresh (user, 2026-12-07): redraw the table from the newest run's
                        # file at once. It sends nothing and does not talk to TWS.
                        html.Button("Refresh", id="orders-refresh-btn", className="btn nav-btn",
                                    title="Reload the newest suggested orders (sends nothing)"),
                        html.Span(id="orders-job", className="muted"),
                    ], className="row orders-actions"),
                    html.Div(suggestions_table(orders, meta), id="sugg-body"),
                    editor(),
                    dcc.Interval(id="orders-poll", interval=3000),
                    dcc.Store(id="orders-ver", data=0),
                ])),
        dcc.Tab(label="Trades", value="trades", className="tab", selected_className="tab--selected",
                children=html.Div(id="trade-history", children=placeholder(
                    "Not wired yet. Will show executed trades: filled rows of "
                    "data/outputs/live/orders_*.csv plus today's reqExecutions (IB serves only the "
                    "current day; Flex Web Service is the full-history route)."))),
        dcc.Tab(label="Orders", value="orders", className="tab", selected_className="tab--selected",
                children=placeholder(
                    "Paper orders and their history: data/processed/saved_portfolios/paper/"
                    "orders.json (append-only order log, plan 10-08).")),
    ])


def placeholder(text: str) -> html.Div:
    return html.Div(text, className="placeholder")


# ----------------------------------------------------------------------------------------
# CALLBACKS
# ----------------------------------------------------------------------------------------

def _data():
    import console_data as data
    return data


def _editor_rows():
    # The editor starts from the newest run's equity targets and the current weights.
    data = _data()
    rows, meta = data.load_live_suggestions()
    targets = dict(meta.get("targets") or {})
    current = {o.symbol: o.start_weight for o in rows if o.sec_type == "STK"}
    syms = sorted(set(targets) | {s for s, w in current.items() if w})
    return [{"symbol": s, "current_pct": round(100 * current.get(s, 0.0), 4),
             "target_pct": round(100 * targets.get(s, 0.0), 4)} for s in syms], meta


@dash.callback(Output("sugg-editor", "style"), Output("sugg-body", "style"),
               Output("edit-table", "data"),
               Input("orders-edit-btn", "n_clicks"), Input("edit-cancel", "n_clicks"),
               Input("orders-ver", "data"), prevent_initial_call=True)
def _toggle_editor(_edit, _cancel, _ver):
    # Edit opens the editor filled from the newest run; Cancel edit, or a finished Save /
    # Execute now (orders-ver moves), closes it and shows the refreshed read-only table.
    if ctx.triggered_id == "orders-edit-btn":
        rows, _ = _editor_rows()
        return {}, {"display": "none"}, rows
    return {"display": "none"}, {}, no_update


@dash.callback(Output("edit-add", "options"), Input("edit-table", "data"))
def _addable(rows):
    # Only tickers on the watch list (the theme map the list draws from), not already rows.
    from portutils.console import themes as T
    from portutils.console.order_edits import addable
    from portutils.utils import config
    data = _data()
    tm = T.effective_theme_map(config.THEMES, data.load_theme_overrides(),
                               extra_tickers=list(data.demo_weights()) + data.portfolio_tickers())
    return addable(set(tm["ticker"]), [r["symbol"] for r in rows or []])


@dash.callback(Output("edit-table", "data", allow_duplicate=True),
               Input("edit-add-btn", "n_clicks"), State("edit-add", "value"),
               State("edit-table", "data"), prevent_initial_call=True)
def _add_row(_n, ticker, rows):
    if not ticker or any(r["symbol"] == ticker for r in rows or []):
        return no_update
    return (rows or []) + [{"symbol": ticker, "current_pct": 0.0, "target_pct": 0.0}]


@dash.callback(Output("edit-alloc", "children"), Output("edit-save", "disabled"),
               Output("edit-now", "disabled"), Input("edit-table", "data"))
def _allocation(rows):
    from portutils.console.order_edits import allocation_status, edited_targets
    _, meta = _data().load_live_suggestions()
    reserve = float(meta.get("reserve") or 0.0)
    msg, _, full = allocation_status(edited_targets(rows or []), reserve=reserve)
    # Both Save and Execute now need the book fully allocated: "the final weights add to
    # 100" (user, 2026-12-07). A top-up is made room for by lowering another row.
    return f"{msg} · puts and cash {reserve:.2%}", not full, not full


@dash.callback(Output("orders-job", "children"),
               Input("edit-save", "n_clicks"), Input("edit-now", "n_clicks"),
               Input("orders-run-btn", "n_clicks"),
               State("edit-table", "data"), prevent_initial_call=True)
def _launch(_save, _now, _run, rows):
    # ============================================================================
    # Save: the edited targets, sent with each market's scheduled time (working orders
    # whose size changed are replaced). Execute now: the CHANGED rows only (all if none
    # changed), sent at once. Run & send now: today's rebalance from the book's own
    # targets, as the daily run does.
    # ============================================================================
    from portutils.console.order_edits import changed_symbols, edited_targets
    _, meta = _data().load_live_suggestions()
    if ctx.triggered_id == "orders-run-btn":
        ok = start_job("Run & send", do_send=True)
    else:
        edited = edited_targets(rows or [])
        if ctx.triggered_id == "edit-save":
            ok = start_job("Save", do_send=True, targets=edited)
        else:
            changed = changed_symbols(meta.get("targets") or {}, edited)
            ok = start_job("Execute now", do_send=True, now=True, targets=edited,
                           only=changed or None)
    return JOB["message"] if ok else "a run is already going — wait for it to finish"


@dash.callback(Output("sugg-body", "children", allow_duplicate=True),
               Input("orders-refresh-btn", "n_clicks"), prevent_initial_call=True)
def _refresh(_n):
    # The Refresh button: the newest suggestions file, read again and drawn. No run, no TWS:
    # what the daily run, a Save or an Execute now last wrote is what is shown.
    rows, meta = _data().load_live_suggestions()
    return suggestions_table(rows, meta)


@dash.callback(Output("sugg-body", "children"), Output("orders-ver", "data"),
               Output("orders-job", "children", allow_duplicate=True),
               Input("orders-poll", "n_intervals"), State("orders-ver", "data"),
               prevent_initial_call=True)
def _poll(_n, seen):
    # Re-render only when a run has finished since the table was drawn.
    if JOB["version"] == (seen or 0):
        return no_update, no_update, (JOB["message"] if JOB["running"] else no_update)
    rows, meta = _data().load_live_suggestions()
    return suggestions_table(rows, meta), JOB["version"], JOB["message"]
