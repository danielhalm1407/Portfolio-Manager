"""
RUN RECORDS (plan 10-07) — one standard set of saved records for every run, simulated or imported.

WHY THIS MODULE EXISTS
----------------------
Before 10-07 each producer of trades saved them its own way: the personal rebuild wrote
``orders.json``, ``fills.csv``, a totals file and one day x ticker matrix per measure; the
rebalance studies wrote a blotter CSV and the whole wide ``StateLedger`` as one state CSV; the
probes saved nothing. A chart that wanted to plot "any saved run" had to know which layout it
was reading. This module builds the personal layout from ANY ``PortfolioSimulator`` run, so
every run can be saved the same way:

  orders     one ``Order`` per fill, ``Order.to_dict()`` shape, Submitted -> Filled history
  fills      one row per FILL (not per day): ts, symbol, side, qty, price, notional, realised
  totals     one row per bar: the ``TOTAL_*`` ledger columns plus the day's net flow
  matrices   one day x symbol frame per measure: units, avg_cost, price, value, realised,
             unrealised (the per-symbol half of the wide ledger, pivoted)
  run        what produced the run: source, parameters, price source, window

WHY MATRICES AND NOT ONE WIDE FILE
----------------------------------
``StateLedger`` stays the IN-MEMORY recorder (one wide row per bar, which is the shape the
plotting helpers take). On disk, one file per measure is easier to read, stays narrow however
many symbols the run trades, and matches the personal portfolio's files. Nothing is lost: the
matrices are the ledger's ``<SYM>_<field>`` columns pivoted, and a test pins that cell for cell.

FILLS ARE THE SOURCE OF TRUTH
-----------------------------
The matrices and totals are a cache of what the fills imply against the prices. The realised
P&L each fill booked is not stored on a ``Fill``, so ``fills_frame`` replays the fills through a
FRESH ``Book`` to recover it; the same replay is how a test proves the cache matches its source.

Pure: no IO. ``src/pipelines/save_run_records.py`` writes the files.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .book import Book
from .fills import Fill, Order, _iso

# The per-symbol fields ``Position.snapshot`` writes, and the measure name each is saved
# under. Longest suffix first, so "X_unrealised_pnl" is never read as symbol "X_un" with
# field "realised_pnl" (the leading "_" check already prevents that, but order makes it
# robust to any future field that is a suffix of another).
LEDGER_FIELDS = sorted(["position", "avg_entry_price", "entry_cost", "last_price",
                        "mark_value", "unrealised_pnl", "realised_pnl", "total_pnl",
                        "closed_units"], key=len, reverse=True)
# Saved measure name for each ledger field. entry_cost, total_pnl and closed_units are
# derivable (units x avg_cost, realised + unrealised) or per-bar only, so they are not saved
# as their own matrix; they stay in the in-memory ledger.
MEASURES = {"units": "position", "avg_cost": "avg_entry_price", "price": "last_price",
            "value": "mark_value", "realised": "realised_pnl", "unrealised": "unrealised_pnl"}


def split_ledger_column(col: str):
    # ============================================================================
    # "<SYM>_<field>" -> (SYM, field), or None for a column that is not a per-symbol
    # accounting field (TOTAL_*, equity, drawdown, the caller's extras).
    # Symbols may contain "_" (option legs do), so the split is on the KNOWN field
    # suffix, never on the first or last underscore.
    # ============================================================================
    for field in LEDGER_FIELDS:
        suffix = "_" + field
        if col.endswith(suffix) and len(col) > len(suffix):
            sym = col[: -len(suffix)]
            # TOTAL_* is the book aggregate, not a symbol.
            return None if sym == "TOTAL" else (sym, field)
    return None


def matrices_from_ledger(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    # ============================================================================
    # The wide StateLedger frame pivoted into one day x symbol frame per measure.
    # Raises on a ledger with no per-symbol columns (a NarrowLedger): that run cannot
    # explain itself per symbol, and an empty matrix would look like "held nothing".
    # ============================================================================
    by_field: dict[str, dict[str, pd.Series]] = {}
    for col in df.columns:
        parts = split_ledger_column(col)
        if parts is None:
            continue
        sym, field = parts
        by_field.setdefault(field, {})[sym] = pd.to_numeric(df[col], errors="coerce")
    if not by_field:
        raise ValueError("ledger has no <SYM>_<field> columns (a NarrowLedger?): "
                         "per-symbol matrices cannot be built from totals")
    out = {}
    for measure, field in MEASURES.items():
        cols = by_field.get(field, {})
        frame = pd.DataFrame(cols, index=df.index).sort_index(axis=1)
        frame.index.name = "Date"
        out[measure] = frame
    return out


def net_flows(fills: pd.DataFrame, index: pd.Index) -> pd.Series:
    # ============================================================================
    # Money put INTO the holdings each bar: purchases positive, sale proceeds negative,
    # at the fill price. This is the external flow a money-weighted return needs for a
    # securities-only book (the book holds no cash, so every purchase is money arriving
    # and every sale is money leaving). Zero on a bar with no fill.
    # ============================================================================
    if fills is None or len(fills) == 0:
        return pd.Series(0.0, index=index, name="net_flow")
    amount = fills["side"].astype(float) * fills["qty"].astype(float) * fills["price"].astype(float)
    # Group on the bar the fill belongs to. Simulator fills carry the bar timestamp itself;
    # broker fills carry an intraday time, which is normalised to its day when the index
    # is daily (tz-naive midnight stamps).
    ts = pd.to_datetime(fills["ts"])
    if getattr(ts.dt, "tz", None) is not None:
        ts = ts.dt.tz_convert(None)
    if isinstance(index, pd.DatetimeIndex) and (index == index.normalize()).all():
        ts = ts.dt.normalize()
    flow = amount.groupby(ts.values).sum()
    return flow.reindex(index, fill_value=0.0).astype(float).rename("net_flow")


def totals_from_ledger(df: pd.DataFrame, flows: pd.Series | None = None) -> pd.DataFrame:
    # ============================================================================
    # One row per bar: the TOTAL_* block with its prefix dropped, the portfolio-level
    # extras the simulator stamps (equity, gross exposure, turnover, drawdown), the
    # number of symbols held, and the bar's net flow.
    # ============================================================================
    tot = df[[c for c in df.columns if c.startswith("TOTAL_")]].copy()
    tot.columns = [c[len("TOTAL_"):] for c in tot.columns]
    for extra in ("equity", "gross_exposure", "n_trades", "turnover_notional", "drawdown"):
        if extra in df.columns:
            tot[extra] = df[extra]
    # Holdings = how many symbols have non-zero units on the bar (a count, not an amount),
    # the same meaning as the personal book_ledger.csv column.
    pos_cols = [c for c in df.columns if (p := split_ledger_column(c)) and p[1] == "position"]
    if pos_cols:
        tot["holdings"] = (df[pos_cols].astype(float).abs() > 1e-9).sum(axis=1)
    if flows is not None:
        tot["net_flow"] = flows.reindex(tot.index, fill_value=0.0)
    tot.index.name = "Date"
    return tot


def fills_frame(fills) -> pd.DataFrame:
    # ============================================================================
    # Fill objects -> one row per fill, with the realised P&L each fill booked.
    # The realised figure is recovered by replaying the fills, in order, through a FRESH
    # Book: apply_fill returns what each fill crystallised. Assumes the run's book
    # started flat, which every simulator run in this repo does (positions are opened by
    # the rules' first-bar fills); a run started from a pre-loaded book would need its
    # opening positions passed in, and is not supported here.
    # ============================================================================
    book = Book(base_equity=0.0)
    rows = []
    for f in fills:
        booked = book.apply_fill(f)
        rows.append({"order_id": f.order_id, "ts": _iso(f.ts), "symbol": f.symbol,
                     "side": int(f.side), "qty": float(f.qty), "price": float(f.price),
                     "notional": float(f.side) * float(f.qty) * float(f.price),
                     "realised": float(booked), "source": f.source})
    return pd.DataFrame(rows, columns=["order_id", "ts", "symbol", "side", "qty", "price",
                                       "notional", "realised", "source"])


def orders_from_fills(fills, strategy_tag: str, rationale: dict | None = None,
                      sec_type: str = "STK", currency: str = "USD") -> dict:
    # ============================================================================
    # One Order per simulated fill, in the kts.py shape: a simulated order fills
    # instantly and completely, so its history is Submitted then Filled at the same
    # timestamp. `rationale` maps symbol -> the reason dict stamped on that symbol's
    # orders (e.g. the source a target weight came from); symbols not in it get {}.
    # Returns the same envelope as the personal orders.json, keyed by str(order_id).
    # ============================================================================
    rationale = rationale or {}
    orders = {}
    for f in fills:
        ts = _iso(f.ts)
        fill_rec = {"side": int(f.side), "qty": float(f.qty), "price": float(f.price),
                    "source": f.source}
        order = Order(
            order_id=f.order_id, submitted_at=f.ts, symbol=f.symbol, sec_type=sec_type,
            exchange="SIM", currency=currency, action="BUY" if f.side > 0 else "SELL",
            order_type="MKT", total_qty=float(f.qty), market_price_at_submit=float(f.price),
            strategy_tag=strategy_tag, rationale=dict(rationale.get(f.symbol, {})),
            state={"as_of": ts, "status": "Filled", "qty_filled": float(f.qty),
                   "qty_outstanding": 0.0, "lifecycle": "SIM_FILLED"},
            history=[
                # Submitted: the order entered the book (no fill yet).
                {"ts": ts, "event": "ORDER_UPDATE", "status": "Submitted", "qty_filled": 0.0,
                 "qty_outstanding": float(f.qty), "avg_fill_price": None, "fill": None},
                # Filled: the single simulated fill completes the order in one shot.
                {"ts": ts, "event": "ORDER_UPDATE", "status": "Filled",
                 "qty_filled": float(f.qty), "qty_outstanding": 0.0,
                 "avg_fill_price": float(f.price), "fill": fill_rec},
            ],
        )
        orders[str(f.order_id)] = order.to_dict()
    return {"schema_version": 1, "source": "PortfolioSimulator", "strategy_tag": strategy_tag,
            "record_format": "portutils.portfolio.fills.Order.to_dict()", "orders": orders}


def records_from_simulator(sim, run: dict, rationale: dict | None = None,
                           strategy_tag: str | None = None) -> dict:
    # ============================================================================
    # Everything one finished PortfolioSimulator run saves, as plain objects.
    # `run` describes what produced it (source, parameters, price source); the window
    # is added here from the ledger so it can never disagree with the data.
    # ============================================================================
    df = sim.ledger.df
    if len(df) == 0:
        raise ValueError("simulator has not been run: its ledger is empty")
    fills = fills_frame(sim.fills)
    flows = net_flows(fills, df.index)
    tag = strategy_tag or run.get("name", "simulation")
    run = dict(run)
    run.update(first_bar=_iso(df.index[0]), last_bar=_iso(df.index[-1]), bars=int(len(df)),
               fills=int(len(fills)))
    return {"orders": orders_from_fills(sim.fills, tag, rationale), "fills": fills,
            "totals": totals_from_ledger(df, flows), "matrices": matrices_from_ledger(df),
            "run": run}


def replay_matrices(fills: pd.DataFrame, prices: pd.DataFrame) -> dict[str, pd.DataFrame]:
    # ============================================================================
    # Rebuild units / avg_cost / realised / unrealised / value from a saved fills.csv
    # and a price matrix, with no strategy logic: apply each bar's fills, then mark.
    # This is the "fills are the source of truth" check, and what a chart can use when a
    # run saved its fills but not its matrices.
    # ============================================================================
    book = Book(base_equity=0.0)
    # Fills in time order (stable, so same-bar fills keep their saved order).
    rows = fills.assign(_ts=pd.to_datetime(fills["ts"])).sort_values("_ts", kind="stable")
    rows = rows.reset_index(drop=True)
    syms = sorted(set(prices.columns) | set(rows["symbol"]))
    out = {m: {} for m in ("units", "avg_cost", "realised", "unrealised", "value")}
    k = 0
    for bar, marks in prices.iterrows():
        # Apply every fill stamped at or before this bar, then mark the book at its close.
        while k < len(rows) and rows["_ts"].iloc[k] <= bar:
            r = rows.iloc[k]
            book.apply_fill(Fill(order_id=int(r.order_id), ts=r._ts, side=int(r.side),
                                 qty=float(r.qty), price=float(r.price), symbol=str(r.symbol)))
            k += 1
        for m in out:
            out[m][bar] = {}
        for s in syms:
            px = marks.get(s, np.nan)
            # Position.snapshot is the same marking the ledger used, including its fallback
            # to the entry price on a bar with no usable mark, so the two cannot disagree.
            snap = book.position(s).snapshot(float(px) if pd.notna(px) else None)
            out["units"][bar][s] = snap["position"]
            out["avg_cost"][bar][s] = snap["avg_entry_price"]
            out["realised"][bar][s] = snap["realised_pnl"]
            out["unrealised"][bar][s] = snap["unrealised_pnl"]
            out["value"][bar][s] = snap["mark_value"]
    return {m: pd.DataFrame.from_dict(v, orient="index").reindex(columns=syms)
            for m, v in out.items()}
