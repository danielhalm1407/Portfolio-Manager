"""
ORDER LOG (plan 10-08) — the paper account's orders and fills, kept for good.

WHY THIS EXISTS
---------------
IBKR only serves what is live: ``reqOpenOrders`` lists orders still working, and
``reqExecutions`` lists fills since MIDNIGHT (see ``get_executions_data``). An order that
filled yesterday, or one cancelled this morning, is gone from both. Live orders are also the
one place an order's life carries real information — they can wait for the open, fill in
parts or be cancelled — so this log records every status change and every fill as it is
seen, and never forgets one.

THE RECORD
----------
``orders`` is keyed by IBKR's ``permId`` (stable for the order's whole life, across client
ids and restarts; ``orderId`` is reused). Each entry is ``Order.to_dict()`` shaped, exactly as
the personal and simulated ``orders.json`` are:
  metadata   contract, action, type, quantity, good-after time, strategy tag, rationale
  state      the latest status, filled / remaining, average fill price
  history    APPEND-ONLY: one ORDER_UPDATE per status change seen, one FILL per execution
``fills`` is the flat list of executions, keyed by ``execId``. Feeding the same snapshot
twice adds nothing: an update is appended only when status or filled quantity changed, and
a fill only once per execId.

Pure: no IO, no IBKR calls. ``src/pipelines/paper_order_log.py`` feeds it and saves it.
"""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

# Statuses after which an order can no longer change.
FINAL = {"Filled", "Cancelled", "ApiCancelled", "Inactive", "Gone"}


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _num(x, default=None):
    # IBKR marks "no value" with Double.MAX (1.797e308), e.g. realizedPNL on an opening fill
    # or an unset strike, so anything that large is treated as absent, not as a number.
    try:
        x = float(x)
        return x if np.isfinite(x) and abs(x) < 1e300 else default
    except (TypeError, ValueError):
        return default


class OrderLog:
    def __init__(self, payload: dict | None = None, account: str = ""):
        # Loaded from a previous orders.json, or empty. The envelope matches the personal
        # orders.json so the console reads all of them the same way.
        payload = payload or {}
        self.account = payload.get("account", account)
        self.orders: dict[str, dict] = dict(payload.get("orders") or {})
        self.fills: list[dict] = list(payload.get("fills") or [])
        self._exec_ids = {f["exec_id"] for f in self.fills}

    # ------------------------------------------------------------------
    # RECORDING
    # ------------------------------------------------------------------
    def _entry(self, key: str, meta: dict) -> dict:
        # Create the order's record the first time it is seen, from whichever source saw it
        # first (our own submission, an openOrder row, or an execution).
        if key not in self.orders:
            self.orders[key] = {"metadata": meta, "state": {}, "history": []}
        else:
            # Later sources fill in what an earlier one did not know (e.g. the permId-keyed
            # openOrder row brings the conId our submission record lacked). Never overwrite.
            for k, v in meta.items():
                if self.orders[key]["metadata"].get(k) in (None, "", {}) and v not in (None, ""):
                    self.orders[key]["metadata"][k] = v
        return self.orders[key]

    def record_submission(self, perm_id, order_id, client_id, symbol, sec_type, currency,
                          action, quantity, order_type="MKT", good_after=None, con_id=None,
                          local_symbol=None, rationale=None, strategy_tag="", ts=None):
        # ============================================================================
        # OUR OWN SUBMISSION, with what only we know: why (rationale), which book
        # (strategy_tag) and when it is meant to fire (good_after). Recorded as a
        # "Sent" event before IBKR's own statuses arrive.
        # ============================================================================
        entry = self._entry(str(perm_id), {
            "perm_id": perm_id, "order_id": order_id, "client_id": client_id,
            "submitted_at": ts or _now_iso(), "symbol": symbol, "local_symbol": local_symbol,
            "sec_type": sec_type, "currency": currency, "con_id": con_id, "action": action,
            "order_type": order_type, "total_qty": float(quantity), "good_after": good_after,
            "strategy_tag": strategy_tag, "rationale": rationale or {}})
        if not any(e["event"] == "SENT" for e in entry["history"]):
            entry["history"].append({"ts": ts or _now_iso(), "event": "SENT",
                                     "status": "Sent", "good_after": good_after})
            entry["state"] = {"as_of": ts or _now_iso(), "status": "Sent", "qty_filled": 0.0,
                              "qty_outstanding": float(quantity)}

    def on_open_orders(self, open_orders: pd.DataFrame, ts=None):
        # ============================================================================
        # A get_open_orders_data snapshot. Each row's status is appended to its order's
        # history when it differs from the last one recorded. An order we logged as still
        # working that is ABSENT from the snapshot has left the book (cancelled, expired, or
        # filled before we looked): it gets a "Gone" event unless its fills already show it
        # filled, so the log never claims an order is still working when IBKR has forgotten it.
        # ============================================================================
        ts = ts or _now_iso()
        seen = set()
        for _, r in (open_orders if open_orders is not None else pd.DataFrame()).iterrows():
            perm = r.get("permId")
            if perm in (None, 0) or pd.isna(perm):
                continue
            key = str(int(perm))
            seen.add(key)
            entry = self._entry(key, {
                "perm_id": int(perm), "order_id": _int(r.get("orderId")),
                "client_id": _int(r.get("clientId")), "symbol": r.get("symbol"),
                "sec_type": r.get("secType"), "currency": r.get("currency"),
                "con_id": _int(r.get("conId")), "action": r.get("action"),
                "order_type": r.get("orderType"), "total_qty": _num(r.get("totalQuantity")),
                "limit_price": _num(r.get("lmtPrice")), "tif": r.get("tif"),
                "submitted_at": ts, "strategy_tag": "", "rationale": {}})
            filled = _num(r.get("filled"), 0.0)
            status = str(r.get("status") or "")
            # NEVER BACKWARDS. A snapshot taken before a fill can be read after the fill was
            # logged (the two requests are separate); it must not move a filled order back to
            # "Submitted" or reduce the filled quantity the executions already proved.
            if entry["state"].get("status") in FINAL or filled < (entry["state"].get("qty_filled") or 0.0) - 1e-9:
                continue
            self._status(entry, ts, status, filled, _num(r.get("remaining"), None),
                         _num(r.get("avgFillPrice")))
        for key, entry in self.orders.items():
            if key in seen or entry["state"].get("status") in FINAL:
                continue
            # Never sent to IBKR from this log's point of view yet (no permId) -> skip.
            if not entry["metadata"].get("perm_id"):
                continue
            total = _num(entry["metadata"].get("total_qty"), 0.0)
            done = sum(f["qty"] for f in self.fills if f["perm_id"] == entry["metadata"]["perm_id"])
            if total and done >= total - 1e-9:
                self._status(entry, ts, "Filled", done, 0.0, entry["state"].get("avg_fill_price"))
            else:
                self._status(entry, ts, "Gone", done, None, entry["state"].get("avg_fill_price"))

    def on_executions(self, executions: pd.DataFrame, fx_to_base=None, multipliers=None):
        # ============================================================================
        # A get_executions_data snapshot. Each new execId becomes one FILL event on its
        # order and one row in `fills`. `fx_to_base` maps currency -> base-currency rate
        # (quote currency units -> base), so every fill also carries its base value;
        # `multipliers` maps conId -> contract multiplier (100 for an equity option).
        # ============================================================================
        fx_to_base = fx_to_base or {}
        multipliers = multipliers or {}
        for _, r in (executions if executions is not None else pd.DataFrame()).iterrows():
            exec_id = r.get("execId")
            if not exec_id or exec_id in self._exec_ids:
                continue
            perm = _int(r.get("permId"))
            side = 1 if str(r.get("side", "")).upper() in ("BOT", "BUY") else -1
            qty = _num(r.get("shares"), 0.0)
            price = _num(r.get("price"), 0.0)
            ccy = str(r.get("currency") or "")
            mult = float(multipliers.get(_int(r.get("conId")), 1.0) or 1.0)
            rate = fx_to_base.get(ccy)
            ts = _exec_time(r.get("time"))
            fill = {"exec_id": exec_id, "perm_id": perm, "order_id": _int(r.get("orderId")),
                    "ts": ts, "symbol": r.get("symbol"), "local_symbol": r.get("localSymbol"),
                    "sec_type": r.get("secType"), "con_id": _int(r.get("conId")),
                    "side": side, "qty": qty, "price": price, "price_currency": ccy,
                    "multiplier": mult,
                    # Base value per unit: price x multiplier x FX, so qty x price_base is
                    # the fill's value in the account's base currency.
                    "price_base": price * mult * rate if rate is not None else None,
                    "commission": _num(r.get("commission")),
                    # IBKR's own average-cost realised figure for the closing part, in the
                    # contract's currency; kept for comparison, as ibkr_requests notes.
                    "ib_realised": _num(r.get("realizedPNL")),
                    "ib_realised_base": (_num(r.get("realizedPNL"), 0.0) * rate
                                         if rate is not None else None)}
            self.fills.append(fill)
            self._exec_ids.add(exec_id)
            key = str(perm) if perm else f"exec-{exec_id}"
            entry = self._entry(key, {"perm_id": perm, "order_id": fill["order_id"],
                                      "symbol": fill["symbol"], "sec_type": fill["sec_type"],
                                      "currency": ccy, "con_id": fill["con_id"],
                                      "action": "BUY" if side > 0 else "SELL",
                                      "submitted_at": ts, "strategy_tag": "", "rationale": {}})
            entry["history"].append({"ts": ts, "event": "FILL", "exec_id": exec_id,
                                     "qty": qty, "price": price, "fill": fill})
            done = sum(f["qty"] for f in self.fills if f["perm_id"] == perm)
            total = _num(entry["metadata"].get("total_qty"), done)
            st = "Filled" if done >= (total or 0) - 1e-9 else "PartiallyFilled"
            self._status(entry, ts, st, done, max((total or done) - done, 0.0), price)

    def _status(self, entry, ts, status, filled, remaining, avg_price):
        # Append an ORDER_UPDATE only on a real change (status or filled quantity), so
        # polling the same open orders every minute does not grow the history.
        last = entry["state"]
        if last.get("status") == status and abs((last.get("qty_filled") or 0.0) - filled) < 1e-9:
            return
        entry["history"].append({"ts": ts, "event": "ORDER_UPDATE", "status": status,
                                 "qty_filled": filled, "qty_outstanding": remaining,
                                 "avg_fill_price": avg_price})
        entry["state"] = {"as_of": ts, "status": status, "qty_filled": filled,
                          "qty_outstanding": remaining, "avg_fill_price": avg_price}

    # ------------------------------------------------------------------
    # READING
    # ------------------------------------------------------------------
    def working(self) -> dict[str, dict]:
        """Orders not yet in a final state, keyed by permId."""
        return {k: o for k, o in self.orders.items() if o["state"].get("status") not in FINAL}

    def sent_on(self, day: dt.date, strategy_tag: str) -> list[dict]:
        """This book's orders submitted on `day` (London date), for the once-a-day check."""
        out = []
        for o in self.orders.values():
            m = o["metadata"]
            if m.get("strategy_tag") != strategy_tag or not m.get("submitted_at"):
                continue
            if pd.Timestamp(m["submitted_at"]).tz_convert("Europe/London").date() == day:
                out.append(o)
        return out

    def payload(self) -> dict:
        return {"schema_version": 1, "account": self.account, "base_currency": "GBP",
                "source": "IBKR paper account: our submissions, reqOpenOrders, reqExecutions",
                "record_format": "Order.to_dict() shape keyed by permId; history append-only",
                "orders": self.orders, "fills": self.fills}

    def fills_frame(self) -> pd.DataFrame:
        # The console's fills.csv columns (load_fills): one row per execution, base values
        # under the personal portfolio's *_gbp names so the same chart code reads both.
        cols = ["order_id", "perm_id", "exec_id", "ts", "symbol", "local_symbol", "sec_type",
                "side", "qty", "price", "price_currency", "price_gbp", "realised_gbp",
                "commission", "source"]
        rows = [{**f, "order_id": f["perm_id"], "price_gbp": f["price_base"],
                 "realised_gbp": f["ib_realised_base"] or 0.0, "source": "ibkr_paper"}
                for f in self.fills]
        return pd.DataFrame(rows, columns=cols)


def snapshot_row(portfolio_df: pd.DataFrame, fx_to_base: dict, base_ccy: str = "GBP") -> pd.DataFrame:
    # ============================================================================
    # ONE DAY OF THE PAPER BOOK, per instrument, in the base currency: units, mark,
    # value, average cost, unrealised and IBKR's realised. Appended once per day by the
    # pipeline, this builds the same day x ticker files the personal portfolio has
    # (quantities, prices, values, average cost, realised, unrealised), so the console reads
    # the paper portfolio with the same code. Options are keyed by their own description
    # ("SPY 20270319 P655"), never by the underlying's ticker.
    # ============================================================================
    rows = []
    for _, r in portfolio_df.iterrows():
        ccy = str(r.get("currency") or "").upper()
        rate = 1.0 if ccy == base_ccy.upper() else fx_to_base.get(ccy)
        if rate is None:
            continue
        mult = _num(r.get("multiplier"), 1.0) or 1.0
        sec = str(r.get("secType") or "STK")
        key = instrument_key(r.get("symbol"), sec, r.get("lastTradeDateOrContractMonth"),
                             r.get("right"), r.get("strike"))
        qty = _num(r.get("position"), 0.0)
        # averageCost is per CONTRACT for options (already x multiplier); marketPrice per unit.
        price = (_num(r.get("marketPrice"), np.nan) or np.nan) * mult * rate
        avg = (_num(r.get("averageCost"), np.nan) or np.nan) * rate
        rows.append({"key": key, "units": qty, "price": price, "value": qty * price,
                     "avg_cost": avg, "unrealised": qty * (price - avg),
                     "realised": (_num(r.get("realizedPnL"), 0.0) or 0.0) * rate})
    return pd.DataFrame(rows).set_index("key") if rows else pd.DataFrame(
        columns=["units", "price", "value", "avg_cost", "unrealised", "realised"])


def instrument_key(symbol, sec_type, expiry=None, right=None, strike=None) -> str:
    """The column name an instrument is stored under: the ticker, or a readable option name."""
    if str(sec_type) in ("OPT", "FOP") and expiry:
        k = _num(strike, 0.0)
        return f"{symbol} {expiry} {right or ''}{k:g}"
    return str(symbol)


def _int(x):
    try:
        return int(x) if x is not None and not (isinstance(x, float) and np.isnan(x)) else None
    except (TypeError, ValueError):
        return None


def _exec_time(t) -> str:
    # IBKR execution times look like "20261208 09:00:02 Europe/London" or
    # "20261208-09:00:02"; anything unparseable is kept as given rather than dropped.
    if t is None:
        return _now_iso()
    s = str(t).strip()
    try:
        parts = s.replace("-", " ").split(" ")
        stamp = pd.Timestamp(parts[0] + " " + parts[1])
        tz = parts[2] if len(parts) > 2 else "UTC"
        return stamp.tz_localize(tz).tz_convert("UTC").isoformat()
    except Exception:  # noqa: BLE001 — keep the raw string; never lose a fill over its time
        return s
