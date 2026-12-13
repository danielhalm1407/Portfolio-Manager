"""SUGGEST ORDERS (plans 10-08 / 10-09) — today's rebalance of the paper account to the target book.

WHAT ONE RUN DOES
-----------------
  1. Reads the target book (``config/target_books.yaml``): the Trading 212 pie x 0.95 and the
     put hedge's premium budget.
  2. Reads the paper account exactly the way ``rebalance_live`` does (``read_account``): base-
     currency marks, a book on base-currency prices, last closes for targets not yet held.
     Option positions are split off first: they are sized by the hedge, not by a weight.
  3. Sizes the equity sleeve with ``rebalance_live.build_orders`` (the same guards: whole
     shares, min-turnover gate, max order value, skip symbols with someone else's working
     order), and the hedge with the premium budget at each quarterly roll.
  4. Writes ``data/outputs/live/suggested_<date>.json`` for the console's suggested-orders panel,
     with the reason text from the target book.
  5. With ``--send`` and a reachable paper TWS: submits each order as a MARKET order with no
     good-after time, so it executes AT ONCE when its market is open (the US puts during New
     York hours) and at the NEXT OPEN when it is closed (a London ETF sent in the evening);
     records every submission in the paper order log. Without TWS, nothing is sent and the
     panel says so. (Until 2026-12-07 each order waited until one hour after its market's
     next open; the user changed that: an order should not wait once its market is open.)

ONCE A DAY, NEVER DOUBLED
-------------------------
A second run on the same day (console restart, a second scheduled run) reads the order log
first. An order this book already sent today that is still working and has the same size is
left alone; one whose size changed is cancelled and replaced. Only paper accounts trade:
``check_account_allowed`` on the account TWS reports (see rebalance_live).

EDITS (plan 10-09)
------------------
``run(targets=...)`` replaces the equity targets with the user's edited ones (fractions of the
book after rebalancing). ``run(now=True)`` cancels this book's working orders on the same
instruments first and sends again, so "2.5% SMH, replacing what was sent" is one call, and a
top-up after today's rebalance has filled trades only the difference. It also re-sends this
book's put orders from today (``hedge_rows(resend=True)``), so a put sent under the old
one-hour wait can be made to fire at once.

Usage:  python src/pipelines/suggest_orders.py            (suggest only)
        python src/pipelines/suggest_orders.py --send     (suggest and send, timed)
        python src/pipelines/suggest_orders.py --send --now
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys
import time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import yaml

REPO = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "src" / "pipelines"))

from portutils.console import targets as T                                   # noqa: E402
from rebalance_live import (build_orders, check_account_allowed, live_settings,  # noqa: E402
                            read_account)
import paper_order_log as PL                                                  # noqa: E402

CALLER = "src/pipelines/suggest_orders.py"
BOOKS_PATH = REPO / "config" / "target_books.yaml"
MAP_PATH = REPO / "config" / "contract_map.yaml"
OUT_DIR = REPO / "data" / "outputs" / "live"
CLIENT_ID = 152
LONDON = ZoneInfo("Europe/London")


# ----------------------------------------------------------------------------------------
# CONFIG
# ----------------------------------------------------------------------------------------

def load_book(name: str | None = None) -> tuple[str, dict]:
    books = T.load_target_books(BOOKS_PATH)
    name = name or next(iter(books))
    return name, books[name]


def contract_map() -> dict:
    # Trading 212 ticker -> IBKR listing (resolve_pie_contracts.py). The long_name key is for
    # people, not for contract(), so it is dropped here.
    if not MAP_PATH.exists():
        return {}
    raw = (yaml.safe_load(MAP_PATH.read_text(encoding="utf-8")) or {}).get("contracts") or {}
    return {t: {k: v for k, v in spec.items() if k != "long_name"} for t, spec in raw.items()}


# ----------------------------------------------------------------------------------------
# SIZING
# ----------------------------------------------------------------------------------------

def price_missing(app, acct, weights, cmap):
    # ============================================================================
    # TARGETS STILL UNPRICED after read_account (its by-symbol history request is refused
    # for some London lines on this account: error 200, or 2188 for TRADES bars). Ask
    # again by conId, TRADES then MIDPOINT, and apply the line's pence magnifier and FX.
    # A target that still has no price is left out: build_orders reports "SKIP no mark".
    # ============================================================================
    from portutils.ingestion import ibkr_requests as ib
    for sym in [s for s in weights if s not in acct["marks"] and s in cmap]:
        spec = cmap[sym]
        c = ib.contract(sym, exchange="SMART", currency=spec["currency"],
                        primary_exchange=spec.get("primary_exchange"), con_id=spec["con_id"])
        for what in ("TRADES", "MIDPOINT"):
            try:
                bars = ib.get_historical_bars(app, c, "5 D", "1 day", what_to_show=what)
            except Exception:  # noqa: BLE001 — one refusal must not stop the run
                bars = None
            if bars:
                last = float(bars[-1]["close"]) / float(spec.get("price_magnifier", 1) or 1)
                ccy = spec["currency"].upper()
                rate = 1.0 if ccy == acct["base_ccy"].upper() else acct["fx_rates"].get(ccy)
                if rate and np.isfinite(last) and last > 0:
                    acct["marks"][sym] = last * rate
                break

def equity_rows(acct, weights, settings, reason, pending_ok=(), cmap=None, skip_orders=()):
    # ============================================================================
    # THE EQUITY SLEEVE, one row per instrument with a target, a holding or a working order
    # (plan 10-10, AC-4: rows that need no order are shown too).
    # build_orders still supplies each instrument's identity, price and current holding;
    # the SIZE now comes from rebalance_sessions.size_row, which counts the working orders
    # at IBKR (all clients) as if filled at the latest price. So a second rebalance in a day
    # trades only what is still missing, and the start weight shown is the weight once the
    # working orders fill (AC-5). This replaces build_orders' "SKIP already working" guard,
    # which refused any instrument with a working order outright.
    # `skip_orders` are order ids about to be cancelled (Execute now): not counted as pending.
    # `pending_ok` is kept for callers of the old signature; pending is now always counted.
    # ============================================================================
    from portutils.console import rebalance_sessions as RS
    cmap = cmap or {}
    pending_qty = RS.pending_by_symbol(acct.get("working"), exclude_order_ids=skip_orders)
    # pending={}: build_orders' own skip would zero these rows; size_row decides instead.
    orders = build_orders(acct["book"], acct["marks"], weights, acct["net_liq"], settings,
                          detail=acct["detail"], pending={})
    rows = []
    for _, r in orders.iterrows():
        sym = r["symbol"]
        px = r.get("base_price")
        px = float(px) if px is not None and pd.notna(px) else None
        held = float(r.get("current_qty") or 0.0)
        target_w = float(r.get("target_weight") or 0.0)
        sized = RS.size_row(target_w, held, pending_qty.get(sym, 0.0), px, acct["net_liq"],
                            in_target=sym in weights,
                            min_turnover=settings.get("min_turnover_book", RS.MIN_TURNOVER),
                            max_turnover=settings.get("max_turnover", RS.MAX_TURNOVER))
        units, status = sized["units"], sized["status"]
        # The notional ceiling still applies: refuse, never clip (rebalance_live's reasoning).
        if units and px and abs(units * px) > settings["max_order_value"]:
            status = (f"REJECT notional {abs(units * px):,.0f} > max_order_value "
                      f"{settings['max_order_value']:,.0f}")
            sized["end_note"] = "No order: its value is above the per-order ceiling."
            units, sized["end_weight"] = 0, sized["start_weight"]
        start_w = sized["start_weight"] if sized["start_weight"] is not None else 0.0
        end_w = sized["end_weight"] if sized["end_weight"] is not None else start_w
        rows.append({
            "id": RS.row_id(sym, "STK"),
            "symbol": sym, "instrument": sym, "sec_type": "STK", "multiplier": 1.0,
            "units": units, "price": px or 0.0,
            "start_weight": start_w, "suggested_weight": target_w,
            "end_weight": end_w, "reason_short": reason, "status": status,
            # The panel's circled "!" pop-ups (AC-5, AC-6).
            "held_weight": sized["held_weight"],
            "pending_units": pending_qty.get(sym, 0.0),
            "start_note": RS.start_note(sized["held_weight"], sized["start_weight"],
                                        pending_qty.get(sym, 0.0), acct["pending"].get(sym, "")),
            "end_note": sized["end_note"],
            # The listing's own currency: the account snapshot's for a held line, else the
            # contract map's (build_orders defaults an unheld line to USD for display only).
            "currency": (cmap.get(sym, {}).get("currency") if sym in cmap and pd.isna(r.get("conId"))
                         else r.get("currency")),
            "con_id": _int(r.get("conId")) or cmap.get(sym, {}).get("con_id"), "demo": False})
    return rows


def hedge_rows(app, acct, book, today, reason, mine=None, resend=False):
    # ============================================================================
    # THE PUT HEDGE, sized by premium (decision 2026-12-07): at each quarterly roll buy
    # the put at the listed strike nearest 0.85 x spot on the first quarterly expiry more
    # than min_days away, for this roll's share of the yearly budget; sell the put being
    # rolled out of. Between rolls: hold, no order.
    # `mine` maps underlying -> this book's own put order already working from today
    # (order-log metadata): shown as sent, never re-sized or doubled.
    # `resend` (2026-12-07, run(now=True)): that same order is instead marked "OK resend",
    # same contract and size, so send() cancels it and submits it again with no wait.
    # ============================================================================
    mine_orders = mine or {}
    from portutils.ingestion import ibkr_requests as ib
    hedge = book.get("hedge") or {}
    min_days = int(hedge.get("min_days", 30))
    moneyness = float(hedge.get("moneyness", 0.85))
    budgets = T.hedge_budgets(book, acct["net_liq"])
    usd = acct["fx_rates"].get("USD") if acct["base_ccy"] != "USD" else 1.0
    held = acct["excluded_df"]
    rows = []
    for underlying, budget in budgets.items():
        mine = held[(held["symbol"] == underlying) & (held["secType"] == "OPT")
                    & (held.get("right", pd.Series(dtype=str)) == "P")] if len(held) else held
        held_exp = None
        if len(mine):
            held_exp = min(pd.Timestamp(str(x)).date() for x in mine["lastTradeDateOrContractMonth"])
        if underlying in mine_orders:
            m = mine_orders[underlying]["metadata"]
            # Signed like any other row: the log stores the size unsigned beside its action.
            qty = int(m.get("total_qty") or 0) * (-1 if m.get("action") == "SELL" else 1)
            row = _hedge_row(underlying, m.get("local_symbol") or f"{underlying} put", qty,
                             0.0, acct, reason,
                             "OK resend" if resend else "SENT already today",
                             con_id=m.get("con_id"))
            row["fires_at"] = m.get("good_after")
            rows.append(row)
            continue
        if underlying in acct["pending"]:
            rows.append(_hedge_row(underlying, f"{underlying} put", 0, 0.0, acct, reason,
                                   f"SKIP already working: {acct['pending'][underlying]}"))
            continue
        if not T.roll_due(held_exp, today, min_days):
            rows.append(_hedge_row(underlying, f"{underlying} {held_exp:%b%y} put (held)", 0, 0.0,
                                   acct, reason, f"HOLD until roll ({min_days}d before expiry)"))
            continue
        expiry = T.target_expiry(today, min_days)
        bars = ib.get_historical_bars(app, ib.contract(underlying), "5 D", "1 day",
                                      what_to_show="TRADES")
        spot = float(bars[-1]["close"]) if bars else None
        if not spot or usd is None:
            rows.append(_hedge_row(underlying, f"{underlying} put", 0, 0.0, acct, reason,
                                   "SKIP no spot price or USD rate"))
            continue
        chain = ib.select_chain_row(ib.get_option_chain(app, underlying), underlying, "SMART")
        found, _ = ib.find_listed_option(app, underlying, chain, moneyness * spot,
                                         (expiry - today).days, right="P", expiry_rule="nearest")
        if found is None:
            rows.append(_hedge_row(underlying, f"{underlying} put", 0, 0.0, acct, reason,
                                   "SKIP no listed put near the target"))
            continue
        c = found.contract
        premium = ib.last_option_price(app, c)
        mult = float(c.multiplier or 100)
        units = T.put_units(budget, premium or 0.0, mult, usd)
        name = f"{underlying} {c.lastTradeDateOrContractMonth} P{c.strike:g}"
        row = _hedge_row(underlying, name, units, (premium or 0.0) * usd, acct, reason,
                         "OK" if units else "SKIP budget below one contract",
                         con_id=int(c.conId), multiplier=mult)
        row["detail"] = {"spot": spot, "strike": c.strike, "moneyness": c.strike / spot,
                         "expiry": c.lastTradeDateOrContractMonth, "budget_gbp": budget}
        rows.append(row)
        # Roll out of what is held: sell every older put on this underlying.
        for _, h in mine.iterrows():
            if int(h["conId"]) == int(c.conId):
                continue
            rows.append(_hedge_row(underlying, f"{h.get('localSymbol') or underlying} (roll out)",
                                   -int(h["position"]), float(h["marketPrice"]) * usd, acct,
                                   reason, "OK roll", con_id=int(h["conId"]), multiplier=mult))
    return rows


def _hedge_row(underlying, name, units, price_base, acct, reason, status, con_id=None,
               multiplier=100.0):
    value = units * price_base * multiplier
    # Row id: one per underlying's put, stable across refreshes (rebalance_sessions.row_id);
    # a roll-out row is told apart by its own name, which carries the old expiry.
    from portutils.console import rebalance_sessions as RS
    roll = "-roll" if "(roll out)" in name else ""
    return {"id": RS.row_id(underlying, "OPT") + roll,
            "symbol": underlying, "instrument": name, "sec_type": "OPT", "multiplier": multiplier,
            "units": units, "price": price_base, "start_weight": 0.0,
            "suggested_weight": value / acct["net_liq"] if units > 0 else 0.0,
            "end_weight": value / acct["net_liq"] if units > 0 else 0.0,
            "reason_short": reason, "status": status, "currency": "USD", "con_id": con_id,
            "demo": False}


# ----------------------------------------------------------------------------------------
# SENDING
# ----------------------------------------------------------------------------------------

def fire_time(row, specs, now_utc):
    # When this order becomes active: one hour after its own market's next open. Options and
    # US lines follow New York; London ETFs London; Xetra lines Frankfurt.
    # NO LONGER USED BY send() (2026-12-07): orders go with no good-after time, so they fire
    # at once or at the next open. Kept, with console.targets' timing helpers, for a delayed
    # send if one is wanted again.
    if row["sec_type"] == "OPT":
        venue = "US"
    else:
        spec = specs.get(row["symbol"], {})
        venue = T.venue_of(spec.get("exchange"), spec.get("primary_exchange"))
    return T.next_execution_time(venue, now_utc)


def send(app, rows, acct, specs, log, tag, now=False, only=None, ids=None):
    # ============================================================================
    # Submit every tradeable row; record each in the order log with its rationale and
    # activation time. Every order goes with NO good-after time (2026-12-07): a market order
    # executes at once while its market is open and waits for the next open while it is
    # closed. `now`: this book's working orders on the same instruments are cancelled first,
    # so the re-sent order is not doubled.
    # `only` (plan 10-09): send just these symbols — the rows the user changed before
    # pressing "Execute now" — and leave every other order as scheduled.
    # `ids` (plan 10-10): send just these ROW ids, the panel's ticked rows ("Send selected
    # orders now") or the one row whose "Send now" was clicked. A row already sent in this
    # session has status "SENT" and is never sent again, whatever is asked.
    # ============================================================================
    from portutils.ingestion import ibkr_requests as ib
    order_app = ib.OrderApp(app)
    now_utc = dt.datetime.now(dt.timezone.utc)
    sent = []
    for row in rows:
        if not row["units"] or not str(row["status"]).startswith(("OK", "CLOSE")):
            continue
        if only is not None and row["symbol"] not in only:
            continue
        if ids is not None and row["id"] not in ids:
            continue
        if now:
            for key, o in log.working().items():
                m = o["metadata"]
                if m.get("strategy_tag") == tag and (m.get("con_id") == row.get("con_id")
                                                     or m.get("symbol") == row["symbol"]) \
                        and m.get("order_id") is not None:
                    ib.cancel_order(app, int(m["order_id"]))
        # No good-after time: at once if the market is open, else at its next open.
        when = None
        ga = None
        action = "BUY" if row["units"] > 0 else "SELL"
        if row["sec_type"] == "OPT":
            oid = order_app.submit_market_order(row["symbol"], action, abs(int(row["units"])),
                                                sec_type="OPT", exchange="SMART",
                                                currency="USD", con_id=row["con_id"],
                                                good_after=ga)
        else:
            spec = dict(specs.get(row["symbol"], {}))
            spec.setdefault("currency", row.get("currency") or "USD")
            oid = order_app.submit_market_order(row["symbol"], action, abs(int(row["units"])),
                                                good_after=ga, **spec)
        row.update(order_id=oid, fires_at=when.isoformat() if when else "at once / next open",
                   sent_status="sent", sent_at=now_utc.isoformat(timespec="seconds"))
        sent.append(row)
    if not sent:
        return sent
    # TWS answers asynchronously: wait for each order's openOrder, then read the permIds,
    # the key the order log uses for the order's whole life.
    ack = ib.check_orders(app, [r["order_id"] for r in sent], show=False)
    perms = {}
    oo = ib.get_open_orders_data(app)
    for _, r in oo.iterrows():
        perms[int(r["orderId"])] = int(r["permId"])
    for row in sent:
        verdict = ack.loc[ack["orderId"] == row["order_id"]] if len(ack) else ack
        row["ack"] = (verdict["verdict"].iloc[0] if len(verdict) and "verdict" in verdict
                      else "unconfirmed")
        # IBKR's own message for the order, in full (the State pop-up explains it, AC-7).
        reason = (verdict["reason"].iloc[0] if len(verdict) and "reason" in verdict else None)
        row["reason_ib"] = str(reason) if reason is not None and pd.notna(reason) else ""
        perm = perms.get(int(row["order_id"]))
        row["perm_id"] = perm
        log.record_submission(perm or f"pending-{row['order_id']}-{now_utc:%Y%m%d}",
                              row["order_id"], CLIENT_ID, row["symbol"], row["sec_type"],
                              row.get("currency"), "BUY" if row["units"] > 0 else "SELL",
                              abs(row["units"]), good_after=row["fires_at"],
                              con_id=row.get("con_id"), local_symbol=row["instrument"],
                              rationale={"reason": row["reason_short"],
                                         "target_weight": row["suggested_weight"]},
                              strategy_tag=tag)
    return sent


def reconcile_today(rows, log, tag, today):
    # ============================================================================
    # ONCE A DAY (AC-7). For each row, this book's order already sent today and still
    # working: same instrument and size -> leave it ("already sent today"); different
    # size -> mark it for replacement (cancel, then send the new size). Returns the order
    # ids to cancel.
    # ============================================================================
    working = {}
    for o in log.sent_on(today, tag):
        if o["state"].get("status") in ("Filled", "Cancelled", "ApiCancelled", "Gone", "Inactive"):
            continue
        m = o["metadata"]
        working[(m.get("symbol"), m.get("sec_type"))] = o
    cancel = []
    for row in rows:
        o = working.get((row["symbol"], row["sec_type"]))
        if o is None or not row["units"]:
            continue
        m = o["metadata"]
        same = (m.get("action") == ("BUY" if row["units"] > 0 else "SELL")
                and abs(float(m.get("total_qty") or 0) - abs(row["units"])) < 1e-9)
        if same:
            row["status"] = "SENT already today"
            row["fires_at"] = m.get("good_after")
        elif m.get("order_id") is not None:
            cancel.append(int(m["order_id"]))
    return cancel


# ----------------------------------------------------------------------------------------
# ONE RUN
# ----------------------------------------------------------------------------------------

def run(do_send=False, now=False, targets=None, book_name=None, today=None, only=None,
        session_id=None, new_session=False, send_ids=None, kind=None):
    # ============================================================================
    # Everything above in order, inside a REBALANCE SESSION (plan 10-10). Returns the session
    # payload, saved to data/outputs/live/sessions/<id>.json and, as before, to
    # suggested_<date>.json. Never raises for a closed TWS: the payload then carries status
    # "not sent: TWS not connected".
    #
    # WHICH SESSION:
    #   session_id   refresh that session in place (the panel's Refresh, or a send from it)
    #   new_session  start a new one ("New rebalance"); earlier sessions are kept as they are
    #   neither      the daily run: today's daily session if there is one, else a new one
    # WHAT IS SENT (do_send):
    #   send_ids     exactly these row ids (ticked rows, or one row's "Send now")
    #   now          10-09's Execute now: cancel this book's working orders on `only` first
    #   otherwise    every tradeable row not yet sent (the daily run)
    # A row this session already sent is never sent again (rebalance_sessions.keep_sent), and
    # every working order at IBKR counts towards the start weight, so nothing is doubled.
    # ============================================================================
    from portutils.console import rebalance_sessions as RS
    from portutils.ingestion import ibkr_requests as ib
    name, book = load_book(book_name)
    london_now = dt.datetime.now(LONDON)
    today = today or london_now.date()
    old = _pick_session(session_id, new_session, today)
    # EDITS STICK FOR THE DAY (plan 10-09). Targets saved from the panel are written to
    # edits_<date>.json and reused by every later run that day (the 18:00 daily run, a
    # console restart), so the scheduled run never "corrects" an edit back to the pie and
    # cancels the order the user just sent. The next day starts from the book's own targets.
    edits_path = OUT_DIR / f"edits_{today:%Y%m%d}.json"
    if targets:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        edits_path.write_text(json.dumps({"book": book_name or "", "targets": targets},
                                         indent=2) + "\n", encoding="utf-8")
    elif old is not None and old.get("targets"):
        # A refreshed session keeps the targets it was made with.
        targets = old["targets"] if old.get("edited") else None
    if not targets and edits_path.exists():
        targets = json.loads(edits_path.read_text(encoding="utf-8")).get("targets") or None
    weights = dict(targets) if targets else T.target_weights(book)
    reasons = book.get("reasons") or {}
    settings = live_settings()
    settings["max_order_value"] = float(book.get("max_order_value", settings["max_order_value"]))
    # The book's turnover guards (10-10): min_turnover_book so rebalance_live's own
    # min_turnover (used by its CLI) is left as it is.
    settings["min_turnover_book"] = float(book.get("min_turnover", RS.MIN_TURNOVER))
    settings["max_turnover"] = float(book.get("max_turnover", RS.MAX_TURNOVER))
    cmap = contract_map()
    settings["contract_overrides"] = {**cmap, **(settings.get("contract_overrides") or {})}
    payload = {"id": old["id"] if old else RS.new_id(london_now.replace(tzinfo=None)),
               "kind": (old or {}).get("kind") or kind or ("manual" if new_session else "daily"),
               "created_at": (old or {}).get("created_at") or london_now.isoformat(timespec="seconds"),
               "generated_at": london_now.isoformat(timespec="seconds"),
               "book": name, "targets": weights, "reserve": 1.0 - float(book.get("scale", 1.0)),
               "edited": bool(targets), "send_requested": bool(do_send),
               "now": bool(now), "orders": (old or {}).get("orders", []), "status": "",
               "min_turnover": settings["min_turnover_book"],
               "max_turnover": settings["max_turnover"]}
    if not _tws_reachable():
        payload["status"] = "not sent: TWS not connected"
        return _write(payload, today)
    app = ib.IBApp()
    app.start(client_id=CLIENT_ID)
    try:
        PL.wait_for_accounts(app)
        check_account_allowed(app.managed_accounts, CALLER, settings)
        account = app.managed_accounts[0]
        log = PL.load_log(account=account)
        # A target added from the watch list may have no contract yet: resolve it the way the
        # pie was resolved, and keep it. One that resolves nowhere in Europe stays on the
        # STK / SMART / USD default, which is right for a US listing (NVDA, SMH).
        new = [t for t in weights if t not in cmap]
        if new:
            import resolve_pie_contracts as RPC
            for t in new:
                found, _ = RPC.resolve(app, t)
                if found:
                    cmap[t] = {k: v for k, v in found.items() if k != "long_name"}
            settings["contract_overrides"] = {**cmap, **(settings.get("contract_overrides") or {})}
        acct = read_account(app, settings, weights, account, exclude_sec_types=("OPT",))
        price_missing(app, acct, weights, cmap)
        # Execute now cancels this book's working orders on the rows it re-sends, so those
        # orders must not also count as pending when the rows are sized.
        replaced = ([int(o["metadata"]["order_id"]) for o in log.working().values()
                     if o["metadata"].get("strategy_tag") == name
                     and o["metadata"].get("order_id") is not None
                     and (only is None or o["metadata"].get("symbol") in only)]
                    if (do_send and now) else [])
        rows = equity_rows(acct, weights, settings, reasons.get("default", ""), cmap=cmap,
                           skip_orders=replaced)
        mine_puts = {o["metadata"].get("symbol"): o for o in log.sent_on(today, name)
                     if o["metadata"].get("sec_type") == "OPT"
                     and o["state"].get("status") not in ("Filled", "Gone", "Cancelled",
                                                           "ApiCancelled", "Inactive")}
        rows += hedge_rows(app, acct, book, today, reasons.get("hedge", ""), mine=mine_puts,
                           resend=now)
        if old is not None:
            # REFRESH: what this session already sent keeps its row (AC-1).
            rows = RS.keep_sent(old.get("orders") or [], rows)
        payload.update(net_liq=acct["net_liq"], base_ccy=acct["base_ccy"])
        if do_send:
            specs = {**acct["overrides"], **ib.contract_specs_from_portfolio(acct["portfolio_df"])}
            sent = send(app, rows, acct, specs, log, name, now=now, only=only,
                        ids=set(send_ids) if send_ids is not None else None)
            payload["status"] = (f"sent {len(sent)} order(s), each at once or at its market's "
                                 f"next open")
            time.sleep(1.0)
        else:
            payload["status"] = "refreshed (nothing sent)" if old is not None else \
                "suggested only (not sent)"
        # Refresh the paper log and today's book snapshot with what TWS now reports, then
        # read each sent row's state from it (Working, Filled, Gone, ...).
        PL.save_log(log)
        PL.sync(app, fx_rates=acct["fx_rates"], base_ccy=acct["base_ccy"])
        _update_states(rows, PL.load_log(account=account))
        payload["orders"] = [_jsonable(r) for r in rows]
    finally:
        time.sleep(1.0)
        ib.disconnect_ib(app)
    return _write(payload, today)


def _sessions_dir():
    # Read at call time (not import time), so a test that moves OUT_DIR moves the sessions too.
    return OUT_DIR / "sessions"


def _pick_session(session_id, new_session, today):
    # ============================================================================
    # The session a run works on (see run's WHICH SESSION), or None for a new one. A legacy
    # suggested_<date>.json named by id is read as a session (rebalance_sessions.from_payload).
    # ============================================================================
    from portutils.console import rebalance_sessions as RS
    if new_session:
        return None
    if session_id:
        s = RS.load(_sessions_dir(), session_id)
        if s is None:
            for item in RS.list_sessions(_sessions_dir(), OUT_DIR):
                if item["id"] == session_id and item.get("legacy"):
                    s = RS.from_payload(json.loads(pathlib.Path(item["legacy"]).read_text(
                        encoding="utf-8")))
        return s
    # The daily run: today's latest daily session.
    for item in RS.list_sessions(_sessions_dir(), OUT_DIR):
        if item["id"].startswith(f"{today:%Y%m%d}") and item["kind"] == "daily":
            return _pick_session(item["id"], False, today)
    return None


def _update_states(rows, log):
    # ============================================================================
    # EACH SENT ROW'S STATE FROM THE ORDER LOG (AC-7): by permId when the submission got one,
    # else by this client's order id, latest submission first. `state` is the log's status
    # (Sent, PreSubmitted, Submitted, Filled, Gone, ...); the panel shows and explains it.
    # ============================================================================
    by_perm = {str(k): o for k, o in log.orders.items()}
    by_oid = {}
    for o in sorted(log.orders.values(), key=lambda o: str(o["metadata"].get("submitted_at") or "")):
        m = o["metadata"]
        if m.get("order_id") is not None and m.get("client_id") in (CLIENT_ID, None):
            by_oid[int(m["order_id"])] = o
    for r in rows:
        if not r.get("order_id"):
            continue
        o = by_perm.get(str(r.get("perm_id"))) if r.get("perm_id") else None
        o = o or by_oid.get(int(r["order_id"]))
        if o is not None:
            r["state"] = o["state"].get("status") or r.get("state")


def latest_suggestions() -> dict | None:
    """The newest suggestions file, for the console panel; None when there is none yet."""
    files = sorted(OUT_DIR.glob("suggested_*.json"))
    return json.loads(files[-1].read_text(encoding="utf-8")) if files else None


def _write(payload, today):
    # The session file (plan 10-10), then, as before, suggested_<date>.json: the latest run of
    # the day, which tools outside the console still read. It names its session, so the
    # session list does not show the same run twice.
    from portutils.console import rebalance_sessions as RS
    if payload.get("id"):
        RS.save(_sessions_dir(), payload)
        payload["session_id"] = payload["id"]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"suggested_{today:%Y%m%d}.json"
    if path.exists():
        # A run written before sessions existed is kept as a session of its own before the
        # file is overwritten, so it stays in the panel's session menu.
        prev = json.loads(path.read_text(encoding="utf-8"))
        if not prev.get("session_id") and prev.get("id") != payload.get("id"):
            legacy = RS.from_payload(prev, path.stem)
            if RS.load(_sessions_dir(), legacy["id"]) is None:
                RS.save(_sessions_dir(), legacy)
    path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    # Repo-relative for the printout; absolute when the folder is elsewhere (tests).
    payload["path"] = str(path.relative_to(REPO)) if path.is_relative_to(REPO) else str(path)
    return payload


def _tws_reachable(timeout=1.0) -> bool:
    import socket
    try:
        with socket.create_connection(("127.0.0.1", 7497), timeout=timeout):
            return True
    except OSError:
        return False


def _jsonable(row):
    return {k: (None if isinstance(v, float) and not np.isfinite(v) else v) for k, v in row.items()}


def _int(x):
    try:
        return int(x) if x is not None and not pd.isna(x) else None
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--send", action="store_true", help="submit to the paper account")
    ap.add_argument("--now", action="store_true",
                    help="cancel this book's working orders on the same instruments and re-send")
    ap.add_argument("--book", default=None)
    args = ap.parse_args()
    out = run(do_send=args.send, now=args.now, book_name=args.book)
    print(f"{out['status']} -> {out.get('path')}")
    for r in out["orders"]:
        print(f"  {r['instrument']:28s} {r['units']:+7d}  {r['start_weight']:7.2%} -> "
              f"{r['suggested_weight']:7.2%}  {r['status']}")


if __name__ == "__main__":
    main()
