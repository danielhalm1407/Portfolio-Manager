"""The panel under the chart: Suggested orders | Trades | Orders.

SUGGESTED ORDERS (plans 10-08 / 10-09)
--------------------------------------
By default the tab is READ-ONLY: today's orders for the target book (the Trading 212 pie at
95% plus the put hedge), with the run's status ("sent, each at once or at its market's next
open" or "not sent: TWS not connected") and each order's scheduled time. The daily run sends
them on its own whenever paper TWS is reachable (app/main.py starts it). Until 2026-12-07 each
order waited until one hour after its market opened; now it fires at once while its market is
open (the US puts in New York hours) and at the next open otherwise.

THE REBALANCE WORKBENCH (plan 10-10)
------------------------------------
Each rebalance is a SESSION (console.rebalance_sessions), and the menu at the right switches
between them: today's daily run, a "New rebalance" made by hand, yesterday's. The toolbar reads
Edit, Refresh, Send selected orders now, New rebalance:
  * Refresh recomputes the open session against the account (start / end weights, targets,
    reasons), counting every working order as filled at the latest price; nothing is sent
    and rows already sent keep their state;
  * every row has a tick box (all ticked by default; All / None in its header), and "Send
    selected orders now" sends the ticked rows that have an order and are not sent yet;
  * every row has its own Send now, faded to "Sent already" once sent; a rejected order's
    row can be sent again from it;
  * a circled "!" on Start wgt says what is actually held before the working orders fill; on
    End wgt, why it is not the target (minimum / maximum turnover, whole shares); the State
    cell's pop-up gives IBKR's message, what it means and what to do.
All of these run as background jobs, like Save.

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

from portutils.utils import config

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
    # On the view-only website it always refuses (plan 20-01): every order this console can
    # send, the daily rebalance included, starts here, so this one check covers them all.
    # ============================================================================
    if config.CONSOLE_READ_ONLY:
        return False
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


def _tip(content, card_lines, cls="num") -> html.Td:
    # ============================================================================
    # A CELL WITH A CIRCLED "!" (plan 10-10, AC-5..7): the value, and at its top right a small
    # circled exclamation mark drawn by CSS (.info-mark, the same construction as the "+"
    # circle, smaller). Hovering the cell opens the console's hover card with `card_lines`.
    # No lines, no mark: the cell is plain.
    # ============================================================================
    lines = [ln for ln in (card_lines or []) if ln]
    if not lines:
        return html.Td(content, className=cls)
    return html.Td(html.Div([
        html.Span(content),
        html.Span(className="info-mark", **{"aria-label": "details"}),
        html.Div([html.Div(ln) for ln in lines], className="hover-card tip-card"),
    ], className="reason-wrap tip-wrap"), className=cls + " has-tip")


def _state_text(raw, o) -> tuple[str, list[str]]:
    # ============================================================================
    # THE STATE CELL AND ITS POP-UP (AC-7). A sent row shows the order's state from the order
    # log (Working, Filled, Gone ...) or TWS's acknowledgement; its pop-up gives IBKR's
    # message as received, what it means, and what to do (console.ib_messages). A row not
    # sent shows its sizing status (Ready to send, No order: ...), explained the same way.
    # ============================================================================
    from portutils.console import ib_messages as IM
    status = str(raw.get("status", getattr(o, "status", "")) or "")
    if raw.get("order_id"):
        state = str(raw.get("state") or raw.get("ack") or "Sent")
        info = IM.explain(raw.get("reason_ib"), raw.get("ack") or raw.get("state"))
        lines = [f"Order {raw['order_id']}" + (f" (perm {raw['perm_id']})" if raw.get("perm_id") else "")
                 + f": {state}" + (f", acknowledged {raw['ack']}" if raw.get("ack") else "")]
        if info["message"]:
            lines.append(f"Received from IBKR: {info['message']}")
        if info["meaning"]:
            lines.append(info["meaning"])
        if info["action"]:
            lines.append(info["action"])
        return state, lines
    if status.startswith(("OK", "CLOSE")):
        return "Ready to send", ["Not sent yet. Tick it and use Send selected orders now, or "
                                 "use its Send now button."]
    short = status.split("(")[0].replace("SKIP", "No order:").strip()
    # One explanation, not two: the sizing note when there is one, else the raw status.
    return short or "—", [raw.get("end_note") or status]


def suggestion_row(o, names=None, demo=False) -> html.Tr:
    """One suggested order. The reason cell links to /reasoning/<id> and shows a hover card.

    Plan 10-10: a tick box (sent by "Send selected orders now"), the instrument with its full
    name, circled-"!" notes on Start wgt (working orders counted) and End wgt (why it is not
    the target), a "Send now" button (faded "Sent already" once sent), and an explained State.
    """
    from portutils.console import rebalance_sessions as RS
    raw = getattr(o, "raw", None) or {}
    rid = raw.get("id", o.id)
    sent = RS.is_sent(raw)
    status = str(raw.get("status", getattr(o, "status", "")) or "")
    has_order = bool(o.units) and status.startswith(("OK", "CLOSE", "SENT"))
    sendable = has_order and not sent and not demo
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
    # INSTRUMENT: symbol and full name, as the watch list shows them; the tooltip holds the
    # full name when the cell is too narrow (AC-9). An option row's name is already its own.
    name = (names or {}).get(o.symbol, "") if o.sec_type != "OPT" else ""
    label = f"{o.instrument} — {name}" if name and name != o.instrument else o.instrument
    state, state_lines = _state_text(raw, o)
    # SEND NOW (AC-3): one row, at once. Faded and disabled once sent; disabled for a row
    # that needs no order. The id carries the ROW id, which is what suggest_orders sends by.
    send_label = "Sent already" if sent else ("Send now" if has_order else "No order")
    send_btn = html.Button(send_label, id={"type": "osend", "row": rid},
                           className="btn small send-now" + (" sent" if sent else ""),
                           disabled=not sendable,
                           title=("Already sent in this session" if sent else
                                  "Send this order now: at once if its market is open, "
                                  "else at the next open" if has_order else
                                  "Nothing to trade on this row"))
    return html.Tr([
        # The tick box (AC-2): every row ticked by default; "Send selected orders now" sends
        # the ticked rows that have an order and have not been sent.
        html.Td(dcc.Checklist([{"label": "", "value": rid}], [rid],
                              id={"type": "osel", "row": rid}, className="osel"),
                className="tick-cell"),
        html.Td(label, className="sym", title=name or o.instrument),
        _num(f"{o.units:+,.0f}", f"num {side}"),
        _num(fmt_price(o.price)),
        _num(_gbp(o.value, signed=True), f"num {side}"),
        # START WGT, counting the working orders (AC-5): the "!" says what is held now.
        _tip(fmt_pct(o.start_weight, signed=False), [raw.get("start_note", "")]),
        # END WGT (AC-6): the "!" says why it is not the target (turnover gates, rounding).
        _tip(fmt_pct(o.end_weight, signed=False), [raw.get("end_note", "")]),
        _num(fmt_pct(o.suggested_weight, signed=False)),
        html.Td(send_btn, className="send-cell"),
        html.Td(_when(o) if raw.get("order_id") or not raw else "—", className="num"),
        _tip(state, state_lines, cls="muted state"),
        html.Td(reason, className="reason"),
    ], className="sent-row" if sent else "")


def suggestions_table(orders, meta=None) -> html.Div:
    meta = meta or {}
    # Plan 10-10: a tick-box column first and a Send column between Target wgt and Fires.
    head = ["Instrument", "Units", "Price £", "Value", "Start wgt", "End wgt", "Target wgt",
            "Send", "Fires", "State", "Reason"]
    demo = meta.get("demo", any(o.demo for o in orders))
    when = (meta.get("generated_at") or "")[:16].replace("T", " ")
    try:
        names = _data().instrument_names()
    except Exception:  # noqa: BLE001 — a name lookup must never blank the order table
        names = {}
    # Select / deselect all (AC-2): ONE tick box in the column's header, the same square as the
    # rows' (user, 2026-12-07: a tick box, not "All" / "None" buttons). Ticked: every row
    # ticked; unticked: none. It starts ticked, like the rows.
    # Three states since plan 17-10 (skill tick-box-select-all): a dash when only some rows are
    # ticked. The wrapper's data-state drives it through assets/tristate.js; _select_all keeps
    # the state current as rows are ticked.
    tick_head = html.Th(html.Div(
        dcc.Checklist([{"label": "", "value": "all"}], ["all"], id="osel-master",
                      className="osel"),
        id="osel-master-wrap", className="tri", title="Select / deselect all", **{"data-state": "all"}),
        className="tick-cell")
    return html.Div([
        html.Div([
            html.Span(f"Suggested orders · {meta.get('book') or 'demo'}", className="panel-title"),
            html.Span(meta.get("status", ""), className="badge",
                      title=f"daily run of {when}" if when else ""),
            html.Span(f"run {when}", className="muted") if when else None,
            html.Span("demo reasoning", className="badge demo") if demo else None,
        ], className="panel-head"),
        html.Table([
            html.Thead(html.Tr([tick_head] + [
                html.Th(h, className="" if h in ("Instrument", "Reason") else "num")
                for h in head])),
            html.Tbody([suggestion_row(o, names, demo) for o in orders]),
        ], className="orders-table"),
    ])


def _session_label(meta) -> str:
    """The session menu button's text: the open session, or the newest one."""
    from portutils.console import rebalance_sessions as RS
    return (RS.label(meta) if meta and meta.get("id") else "Rebalances") + " ▾"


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
                        # Refresh (plan 10-10, left of the send button): recompute this
                        # session's start / end weights, targets and reasons against the
                        # account, counting working orders. Sends nothing; sent rows keep
                        # their state.
                        html.Button("Refresh", id="orders-refresh-btn", className="btn nav-btn",
                                    title="Recompute this rebalance against the account now "
                                          "(sends nothing)"),
                        # Replaces "Run & send now" (plan 10-10): sends the TICKED rows that
                        # have an order and have not been sent yet, each at once or at its
                        # market's next open.
                        html.Button("Send selected orders now", id="orders-send-sel",
                                    className="btn nav-btn",
                                    title="Send the ticked rows not yet sent, at once or at "
                                          "their market's next open"),
                        # A new session from the account now; the open one is kept as it is.
                        html.Button("New rebalance", id="orders-new-btn", className="btn nav-btn",
                                    title="Start a new rebalance from the account now; earlier "
                                          "ones stay in the menu"),
                        html.Span(id="orders-job", className="muted"),
                        # The session menu, like the chart's view menu (AC-8): which rebalance
                        # the table shows. Its list is built when it opens.
                        html.Button(_session_label(meta), id="orders-session-btn",
                                    className="btn nav-btn session-btn",
                                    title="Switch between saved rebalances"),
                    ], className="row orders-actions"),
                    html.Div([html.Div("Rebalances", className="pop-label"),
                              html.Div(id="orders-session-list")],
                             id="orders-session-pop", className="popover session-pop",
                             style={"display": "none"}),
                    # The open session's id; None means "the newest".
                    dcc.Store(id="orders-session", data=None),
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
               Output("orders-session", "data", allow_duplicate=True),
               Input("edit-save", "n_clicks"), Input("edit-now", "n_clicks"),
               Input("orders-send-sel", "n_clicks"), Input("orders-refresh-btn", "n_clicks"),
               Input("orders-new-btn", "n_clicks"),
               Input({"type": "osend", "row": dash.ALL}, "n_clicks"),
               State("edit-table", "data"),
               State({"type": "osel", "row": dash.ALL}, "value"),
               State("orders-session", "data"), prevent_initial_call=True)
def _launch(_save, _now, _sel, _refresh, _new, _row_clicks, rows, ticked, session_id):
    # ============================================================================
    # Every panel action that talks to TWS runs as ONE background job (start_job), in the
    # open session (plan 10-10). The poll redraws the table when it finishes.
    #   Save          the edited targets, sent in the open session
    #   Execute now   the CHANGED rows only (all if none changed), replacing their working
    #                 orders (10-09)
    #   Send selected the ticked rows that have an order and are not sent yet
    #   Send now      that one row
    #   Refresh       recompute the session against the account; nothing is sent
    #   New rebalance a new session from the account now; the table then shows it
    # ============================================================================
    from portutils.console.order_edits import changed_symbols, edited_targets
    trig = ctx.triggered_id
    # A pattern-matched button fires with n_clicks None when the table is redrawn: only a
    # real click (a number) is an instruction.
    if isinstance(trig, dict) and not (ctx.triggered and ctx.triggered[0].get("value")):
        return no_update, no_update
    # Say why here: start_job's plain "no" below would read as "a run is already going".
    if config.CONSOLE_READ_ONLY:
        return config.READ_ONLY_MESSAGE, no_update
    _, meta = _data().load_live_suggestions(session_id)
    # The session actions apply to: the one open, else the newest (its id is in meta).
    sid = session_id or meta.get("id")
    new_sid = no_update
    if isinstance(trig, dict) and trig.get("type") == "osend":
        ok = start_job(f"Send now {trig['row']}", do_send=True, session_id=sid,
                       send_ids=[trig["row"]])
    elif trig == "orders-send-sel":
        ids = [v for vals in (ticked or []) for v in (vals or [])]
        if not ids:
            return "nothing ticked", no_update
        ok = start_job(f"Send selected ({len(ids)} ticked)", do_send=True, session_id=sid,
                       send_ids=ids)
    elif trig == "orders-refresh-btn":
        ok = start_job("Refresh", session_id=sid)
    elif trig == "orders-new-btn":
        ok = start_job("New rebalance", new_session=True)
        # Show the newest session (the new one) once the job finishes.
        new_sid = None
    else:
        edited = edited_targets(rows or [])
        if trig == "edit-save":
            ok = start_job("Save", do_send=True, targets=edited, session_id=sid)
        else:
            changed = changed_symbols(meta.get("targets") or {}, edited)
            ok = start_job("Execute now", do_send=True, now=True, targets=edited,
                           only=changed or None, session_id=sid)
    return (JOB["message"] if ok else "a run is already going — wait for it to finish"), new_sid


@dash.callback(Output({"type": "osel", "row": dash.ALL}, "value"),
               Output("osel-master", "value"),
               Output("osel-master-wrap", "data-state"),
               Input("osel-master", "value"),
               Input({"type": "osel", "row": dash.ALL}, "value"),
               State({"type": "osel", "row": dash.ALL}, "id"), prevent_initial_call=True)
def _select_all(master, rows, ids):
    # Select / deselect all (AC-2): the header tick box puts every row's tick box on, or off.
    # Since plan 17-10 the rows feed back too (skill tick-box-select-all), in this ONE callback so
    # master and rows never form a circular dependency between two callbacks:
    #   master clicked -> every row on or off, and the master's state follows
    #   a row clicked  -> rows untouched; master ticked only if every row is, a dash if some are
    if ctx.triggered_id == "osel-master":
        on = bool(master)
        return ([[i["row"]] for i in ids] if on else [[] for _ in ids]), master, ("all" if on else "none")
    n = sum(1 for v in rows if v)
    state = "all" if ids and n == len(ids) else ("some" if n else "none")
    return [no_update] * len(ids), (["all"] if state == "all" else []), state


@dash.callback(Output("orders-session-pop", "style"), Output("orders-session-list", "children"),
               Input("orders-session-btn", "n_clicks"), State("orders-session-pop", "style"),
               State("orders-session", "data"), prevent_initial_call=True)
def _toggle_sessions(_n, style, current):
    # The session menu (AC-8): every saved rebalance, newest first; the open one is marked.
    if (style or {}).get("display") == "block":
        return {"display": "none"}, no_update
    items = _data().list_rebalance_sessions()
    newest = items[0]["id"] if items else None
    open_id = current or newest
    buttons = [html.Button(("✓ " if s["id"] == open_id else "") + s["label"],
                           id={"type": "osess", "id": s["id"]}, className="menu-item")
               for s in items] or [html.Div("No rebalance yet", className="muted")]
    return {"display": "block"}, buttons


@dash.callback(Output("orders-session", "data"),
               Output("orders-session-pop", "style", allow_duplicate=True),
               Input({"type": "osess", "id": dash.ALL}, "n_clicks"), prevent_initial_call=True)
def _pick_session(_clicks):
    # Opening a session from the menu shows its rows and states as last known.
    if not (ctx.triggered and ctx.triggered[0].get("value")):
        return no_update, no_update
    return ctx.triggered_id["id"], {"display": "none"}


@dash.callback(Output("sugg-body", "children", allow_duplicate=True),
               Output("orders-session-btn", "children"),
               Input("orders-session", "data"), prevent_initial_call=True)
def _show_session(session_id):
    # The open session changed (picked from the menu, or None for the newest): redraw.
    rows, meta = _data().load_live_suggestions(session_id)
    return suggestions_table(rows, meta), _session_label(meta)


@dash.callback(Output("sugg-body", "children"), Output("orders-ver", "data"),
               Output("orders-job", "children", allow_duplicate=True),
               Output("orders-session-btn", "children", allow_duplicate=True),
               Input("orders-poll", "n_intervals"), State("orders-ver", "data"),
               State("orders-session", "data"), prevent_initial_call=True)
def _poll(_n, seen, session_id):
    # Re-render only when a run has finished since the table was drawn, in the open session.
    if JOB["version"] == (seen or 0):
        return no_update, no_update, (JOB["message"] if JOB["running"] else no_update), no_update
    rows, meta = _data().load_live_suggestions(session_id)
    return suggestions_table(rows, meta), JOB["version"], JOB["message"], _session_label(meta)
