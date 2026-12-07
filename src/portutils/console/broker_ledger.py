"""BROKER LEDGER — the personal account's orders and book, rebuilt from its own exports (2026-12-07).

WHY THIS MODULE EXISTS
----------------------
The project's standard trade records are ``portfolio.fills.Order`` (serialised by ``to_dict()``
into the metadata / state / history shape of ``orders/dummy_orders.json``) and
``portfolio.fills.Fill`` applied to a ``portfolio.book.Book``, whose ``Position.apply_fill`` is the
one place realised and unrealised P&L are computed. The personal account's broker exports
(``data/raw/portfolio history/*.csv``) are executions, so they are converted into exactly those
records rather than into a parallel format:

  build_orders(events, ...)  -> one Order per execution, in a versioned envelope
  replay_book(events, ...)   -> the fills, run through Book in GBP, marked daily

WHAT IS KNOWN AND WHAT IS NOT
-----------------------------
A broker export row is an EXECUTION: time, quantity, price, FX rate, total and fees. It is not the
order's life. Submission time, limit price, time-in-force, partial fills and the reason for the
trade are NOT in the export, so they stay null (never invented); the history holds one
"EXECUTION" event per order. Each order keeps the export's own execution ID, file and row.

GBP COST BASIS
--------------
A fill's GBP price is the export's GBP Total divided by its units, so it INCLUDES the FX fee and
stamp duty paid on a buy and is NET of them on a sale (UK average-cost practice). A Total settled
in another currency (the USD cash account of 2023-24) is converted at that day's GBP rate from the
price cache. Splits rescale units and average cost and realise nothing.

Pure: no IO. The caller (pipelines/rebuild_personal_portfolio.py) reads and writes the files.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from portutils.portfolio.book import Book
from portutils.portfolio.fills import Fill, Order

from .history import TRADE_ACTIONS

SCHEMA_VERSION = 1
# Fee and tax columns the exports carry (each year's export has a different subset).
FEE_COLUMNS = ["Currency conversion fee", "Stamp duty reserve tax", "French transaction tax",
               "Withholding tax", "Transaction fee", "Finra fee"]


def _gbp_amount(row, fx_rates) -> float | None:
    # The row's Total in GBP: as given when settled in GBP, else converted at the day's rate
    # (fx_rates[currency] is a Series of currency units per 1 GBP). None when it cannot be done.
    total, currency = row.get("Total"), row.get("Currency (Total)")
    if total is None or not np.isfinite(float(total)):
        return None
    total = abs(float(total))
    if currency == "GBP":
        return total
    rates = (fx_rates or {}).get(currency)
    if rates is None:
        return None
    day = pd.Timestamp(row["timestamp"]).tz_convert(None).normalize()
    rate = rates.reindex(rates.index.union([day])).sort_index().ffill().get(day)
    return total / float(rate) if rate and np.isfinite(rate) and rate > 0 else None


def _executions(events: pd.DataFrame) -> pd.DataFrame:
    # The trade rows, in time order, with a UTC timestamp. Shared by both builders so the order
    # numbering and the fill order can never disagree.
    rows = events.copy()
    rows["timestamp"] = pd.to_datetime(rows["Time (UTC)"], utc=True)
    rows = rows[rows.Action.isin(TRADE_ACTIONS)].sort_values("timestamp", kind="stable")
    return rows.reset_index(drop=True)


def build_orders(events: pd.DataFrame, fx_rates=None, account: str = "personal",
                 strategy_tag: str = "personal_manual") -> dict:
    # ============================================================================
    # ONE Order PER BROKER EXECUTION, as the project's standard Order JSON, in an envelope.
    # Called once per rebuild. Order ids are 1, 2, 3 ... in execution time order; the export's
    # own string ID is kept under "source" so every order traces back to its row.
    # ============================================================================
    orders = {}
    for i, row in _executions(events).iterrows():
        oid = i + 1
        side = TRADE_ACTIONS[row.Action]
        qty = float(row["No. of shares"])
        price = float(row["Price / share"])
        gbp_total = _gbp_amount(row, fx_rates)
        price_gbp = gbp_total / qty if gbp_total is not None and qty > 0 else None
        ts = row.timestamp.isoformat()
        order = Order(
            order_id=oid, submitted_at=None, symbol=row.Ticker, sec_type="STK", exchange=None,
            currency=row["Currency (Price / share)"], action="BUY" if side > 0 else "SELL",
            order_type="LMT" if row.Action.startswith("Limit") else "MKT", total_qty=qty,
            # Unknown from an execution export: left null, never back-filled with the fill price.
            market_price_at_submit=None, limit_price=None, tif=None, strategy_tag=strategy_tag,
            rationale={},
        )
        fees = {c: float(row[c]) for c in FEE_COLUMNS
                if c in row and pd.notna(row[c]) and float(row[c]) != 0}
        fill = {"side": side, "qty": qty, "price": price, "price_currency": order.currency,
                "price_gbp": price_gbp, "exchange_rate": _num(row.get("Exchange rate")),
                "total": _num(row.get("Total")), "total_currency": row.get("Currency (Total)"),
                "fees": fees}
        order.state = {"as_of": ts, "status": "Filled", "qty_filled": qty, "qty_outstanding": 0.0,
                       "avg_fill_price": price, "avg_fill_price_gbp": price_gbp}
        order.history = [{"ts": ts, "event": "EXECUTION", "status": "Filled", "qty_filled": qty,
                          "qty_outstanding": 0.0, "avg_fill_price": price, "fill": fill}]
        record = order.to_dict()
        record["source"] = {"execution_id": str(row.ID), "isin": row.get("ISIN"),
                            "name": row.get("Name"), "file": row.get("source_file"),
                            "row": _int(row.get("source_row"))}
        orders[str(oid)] = record
    return {
        "schema_version": SCHEMA_VERSION, "account": account, "base_currency": "GBP",
        "source": "broker CSV exports, data/raw/portfolio history/",
        "record_format": "portutils.portfolio.fills.Order.to_dict(), plus a 'source' block",
        "unknown_fields": ["submitted_at", "limit_price", "tif", "market_price_at_submit",
                           "exchange", "rationale"],
        "orders": orders,
    }


def replay_book(events: pd.DataFrame, marks_gbp: pd.DataFrame, days: pd.DatetimeIndex,
                splits: pd.DataFrame | None = None, fx_rates=None):
    # ============================================================================
    # EVERY EXECUTION THROUGH A Book, IN GBP, MARKED AT EACH DAY'S CLOSE.
    # marks_gbp : day x ticker GBP closes (as traded, matching the actual units held)
    # splits    : ticker, timestamp (UTC), ratio: every split, from the export AND from the
    #             corporate-action records it lacks (the caller merges them)
    # Returns:
    #   fills      one row per execution: the Fill fields, GBP price, realised on that fill
    #   realised   day x ticker cumulative realised P&L, GBP
    #   unrealised day x ticker unrealised P&L at the day's mark, GBP (NaN = held, no mark)
    #   positions  day x ticker units held / average GBP cost (two frames in a dict)
    #   book       day x {realised, unrealised, cost_basis, market_value, holdings,
    #              unmarked holdings, net flow (GBP into the holdings that day)}
    #   excluded   sales of units the replay does not hold (should be empty from inception)
    # ============================================================================
    execs = _executions(events)
    rows = [("trade", r.timestamp, r) for _, r in execs.iterrows()]
    if splits is not None and len(splits):
        rows += [("split", pd.Timestamp(r.timestamp), r) for _, r in splits.iterrows()]
    # Same instant: a split is applied before a trade (the export's split rows come first too).
    rows.sort(key=lambda x: (x[1], 0 if x[0] == "split" else 1))
    book = Book(base_equity=0.0)
    fills, excluded = [], []
    real, qty, cost = {}, {}, {}
    marks = marks_gbp.reindex(days)
    tickers = sorted(set(execs.Ticker))
    day_iter = iter(days)
    pending = list(rows)

    def snapshot(day):
        # The book at this day's close: per-ticker realised, units, average cost.
        real[day] = {t: book.position(t).realised for t in tickers}
        qty[day] = {t: book.position(t).qty for t in tickers}
        cost[day] = {t: book.position(t).avg_entry for t in tickers}

    k = 0
    for day in day_iter:
        end_of_day = day + pd.Timedelta(days=1)
        while k < len(pending) and pending[k][1].tz_convert(None) < end_of_day:
            kind, ts, r = pending[k]
            k += 1
            if kind == "split":
                pos = book.position(r.ticker)
                ratio = float(r.ratio)
                # A split multiplies units and divides average cost; nothing is realised.
                pos.restore(pos.qty * ratio, pos.avg_entry / ratio if ratio else 0.0, pos.realised)
                continue
            side = TRADE_ACTIONS[r.Action]
            units = float(r["No. of shares"])
            gbp_total = _gbp_amount(r, fx_rates)
            price_gbp = gbp_total / units if gbp_total is not None and units > 0 else np.nan
            pos = book.position(r.Ticker)
            if side < 0 and units > pos.qty + 1e-9:
                # Selling more than is held means an opening position the history lacks: the
                # excess is recorded, never turned into a short.
                excluded.append({"timestamp": ts.isoformat(), "ticker": r.Ticker,
                                 "execution_id": str(r.ID), "excess_units": units - pos.qty})
                units = max(pos.qty, 0.0)
            booked = 0.0
            if units > 0 and np.isfinite(price_gbp):
                booked = book.apply_fill(Fill(order_id=len(fills) + 1, ts=ts.to_pydatetime(),
                                              side=side, qty=units, price=float(price_gbp),
                                              source="broker_export", symbol=r.Ticker))
            fills.append({"order_id": len(fills) + 1, "ts": ts.isoformat(), "symbol": r.Ticker,
                          "side": side, "qty": units, "price": float(r["Price / share"]),
                          "price_currency": r["Currency (Price / share)"], "price_gbp": price_gbp,
                          "realised_gbp": booked, "execution_id": str(r.ID), "source": "broker_export"})
        snapshot(day)
    realised = pd.DataFrame.from_dict(real, orient="index").reindex(columns=tickers)
    units = pd.DataFrame.from_dict(qty, orient="index").reindex(columns=tickers)
    avg = pd.DataFrame.from_dict(cost, orient="index").reindex(columns=tickers)
    held = units.abs() > 1e-9
    mark = marks.reindex(columns=tickers)
    # Unrealised at the day's mark; NaN (not zero) for a held day without a mark.
    unrealised = ((mark - avg) * units).where(held, 0.0)
    cost_basis = (avg * units).where(held, 0.0)
    value = (mark * units).where(held, 0.0)
    book_daily = pd.DataFrame({
        "Realised P&L (GBP)": realised.sum(axis=1),
        "Unrealised P&L (GBP)": unrealised.sum(axis=1, min_count=1),
        "Cost basis (GBP)": cost_basis.sum(axis=1),
        "Market value (GBP)": value.sum(axis=1, min_count=1),
        "Holdings": held.sum(axis=1),
        "Unmarked holdings": (held & mark.isna()).sum(axis=1),
    })
    # NET FLOW (plan 10-07): GBP put into the holdings each day, purchases positive and sale
    # proceeds negative, at each fill's GBP price. The book holds no cash, so this is the
    # external flow a money-weighted return needs. A fill with no GBP price adds nothing.
    fills_df = pd.DataFrame(fills)
    if len(fills_df):
        day = pd.to_datetime(fills_df.ts, utc=True).dt.tz_convert(None).dt.normalize()
        amount = (fills_df.side * fills_df.qty * fills_df.price_gbp).fillna(0.0)
        book_daily["Net flow (GBP)"] = amount.groupby(day.values).sum().reindex(
            book_daily.index, fill_value=0.0)
    else:
        book_daily["Net flow (GBP)"] = 0.0
    for frame in (realised, units, avg, unrealised, book_daily):
        frame.index.name = "Date"
    return {"fills": pd.DataFrame(fills), "realised": realised, "unrealised": unrealised,
            "units": units, "avg_cost": avg, "book": book_daily, "excluded": excluded}


def _num(x):
    try:
        x = float(x)
        return x if np.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def _int(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None
