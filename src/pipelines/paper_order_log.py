"""PAPER ORDER LOG (plan 10-08) — keep the paper account's orders, fills and daily book on disk.

WHAT IT DOES
------------
Each run, with TWS open on the paper account:
  1. loads ``orders.json`` from the paper folder (``data/processed/saved_portfolios/paper/``);
  2. feeds IBKR's open orders and today's executions to ``portfolio.order_log.OrderLog``,
     which appends every new status and fill to each order's history and never forgets one;
  3. appends TODAY's snapshot of the book (units, mark, value, average cost, realised,
     unrealised per instrument, all in GBP) to the day x instrument files;
  4. writes everything back, in the same file names as the personal portfolio, so the
     console reads "Paper portfolio" with the same code.

IBKR serves executions only since midnight, so a day this does not run loses that day's
fills from IBKR's side: the daily rebalance calls ``sync`` after sending, and the console
calls it whenever it refreshes, so in practice every trading day is covered.

Run on demand:  python src/pipelines/paper_order_log.py
"""

from __future__ import annotations

import datetime as dt
import json
import pathlib
import sys

import pandas as pd

REPO = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "src" / "pipelines"))

from portutils.portfolio.order_log import OrderLog, snapshot_row  # noqa: E402
from portutils.portfolio.splits import snapshot_splits, split_adjusted  # noqa: E402

PAPER_DIR = REPO / "data" / "processed" / "saved_portfolios" / "paper"
CALLER = "src/pipelines/paper_order_log.py"
# Day x instrument files, one per measure, in the personal portfolio's names.
MEASURE_FILES = {"units": "quantities.csv", "price": "prices_gbp.csv", "value": "values_gbp.csv",
                 "avg_cost": "avg_cost_gbp.csv", "realised": "realised_gbp.csv",
                 "unrealised": "unrealised_gbp.csv"}


def load_log(folder=PAPER_DIR, account="") -> OrderLog:
    path = pathlib.Path(folder) / "orders.json"
    payload = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    return OrderLog(payload, account=account)


def _read(path) -> pd.DataFrame:
    return (pd.read_csv(path, index_col="Date", parse_dates=["Date"]) if path.exists()
            else pd.DataFrame(index=pd.DatetimeIndex([], name="Date")))


def append_snapshot(folder, day, snap: pd.DataFrame, net_flow: float):
    # ============================================================================
    # TODAY'S ROW in each day x instrument file, replacing a row already written today (a
    # second run the same day refreshes it), plus the totals file (book_ledger.csv), the
    # weights and prices the console's return chart reads, and the holdings value.
    # Instruments held earlier and not today get 0 units today, so a closed position is
    # visibly closed rather than carried forward.
    # ============================================================================
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    day = pd.Timestamp(day).normalize()
    frames = {}
    for measure, name in MEASURE_FILES.items():
        f = _read(folder / name)
        row = snap[measure] if measure in snap else pd.Series(dtype=float)
        f = f.drop(index=day, errors="ignore")
        new = pd.DataFrame([row.to_dict()], index=pd.DatetimeIndex([day], name="Date"))
        f = pd.concat([f, new]).sort_index()
        if measure in ("units", "value", "unrealised"):
            # Not held today -> zero today (realised and prices keep their last value).
            f.loc[day] = f.loc[day].fillna(0.0)
        frames[measure] = f
        f.to_csv(folder / name)
    # Totals, under the personal book_ledger.csv column names (load_book_records reads them).
    led = _read(folder / "book_ledger.csv").drop(index=day, errors="ignore")
    units = frames["units"].loc[day]
    held = units.abs() > 1e-9
    total = pd.DataFrame([{
        "Realised P&L (GBP)": frames["realised"].loc[day].fillna(0).sum(),
        "Unrealised P&L (GBP)": frames["unrealised"].loc[day].sum(),
        "Cost basis (GBP)": (frames["avg_cost"].loc[day] * units).where(held, 0.0).sum(),
        "Market value (GBP)": frames["value"].loc[day].sum(),
        "Holdings": int(held.sum()), "Unmarked holdings": 0,
        "Net flow (GBP)": float(net_flow)}], index=pd.DatetimeIndex([day], name="Date"))
    pd.concat([led, total]).sort_index().to_csv(folder / "book_ledger.csv")
    # The return chart's inputs: post-trade weights of the holdings, and per-unit prices.
    # Two price files, as in the personal book (2026-12-07): prices_gbp.csv (above) holds
    # IBKR's as-traded marks, which VALUE the units; return_prices_gbp.csv holds the same marks
    # SPLIT-ADJUSTED, which the return chart, the attribution and price comparisons compound
    # (it is the paper book's prices_file in config/console_portfolios.yaml). Without the
    # adjustment a 2-for-1 split reads as a -50% day. A snapshot book has no adjusted bars, so
    # the splits are read from the snapshots themselves (portfolio.splits) and kept, for
    # audit, in corporate_splits.csv under the personal book's column names.
    splits = snapshot_splits(frames["units"], frames["price"])
    splits.to_csv(folder / "corporate_splits.csv", index=False)
    split_adjusted(frames["price"].ffill(), splits).to_csv(folder / "return_prices_gbp.csv")
    value = frames["value"]
    weights = value.div(value.sum(axis=1).where(lambda s: s != 0), axis=0).fillna(0.0)
    weights.to_csv(folder / "weights.csv")
    pd.DataFrame({"Holdings value (GBP)": value.sum(axis=1)}).to_csv(folder / "portfolio_summary.csv")


def sync(app, folder=PAPER_DIR, fx_rates=None, portfolio_df=None, base_ccy="GBP", today=None):
    # ============================================================================
    # One pass: IBKR's open orders and today's executions into the log, today's book
    # snapshot into the day files, all saved. Returns the OrderLog. Passing fx_rates and
    # portfolio_df (already read by the caller) avoids asking IBKR twice.
    # ============================================================================
    from portutils.ingestion import ibkr_requests as ib
    account = (app.managed_accounts or [""])[0]
    log = load_log(folder, account)
    fx = dict(fx_rates if fx_rates is not None else ib.get_exchange_rates(app))
    fx[base_ccy] = 1.0
    if portfolio_df is None:
        portfolio_df = ib.get_account_updates(app=app, account=account)
    # Contract multipliers by conId, for option fills (an option execution's price is per
    # unit; its value is x100). Options no longer held default to 100, the equity-option norm.
    mult = {}
    for _, r in portfolio_df.iterrows():
        m = r.get("multiplier")
        try:
            mult[int(r["conId"])] = float(m) if m not in (None, "") else 1.0
        except (TypeError, ValueError, KeyError):
            continue
    execs = ib.get_executions_data(app)
    if len(execs):
        for cid in execs.loc[execs["secType"] == "OPT", "conId"].dropna().astype(int):
            mult.setdefault(cid, 100.0)
    log.on_open_orders(ib.get_open_orders_data(app, all_clients=True))
    log.on_executions(execs, fx_to_base=fx, multipliers=mult)
    save_log(log, folder)
    # Today's net flow into the holdings, in GBP, from today's fills.
    day = pd.Timestamp(today or dt.date.today())
    fills = log.fills_frame()
    flow = 0.0
    if len(fills):
        d = pd.to_datetime(fills.ts, utc=True, errors="coerce").dt.tz_convert("Europe/London").dt.date
        today_rows = fills[d == day.date()]
        flow = float((today_rows.side * today_rows.qty * today_rows.price_gbp.fillna(0.0)).sum())
    append_snapshot(folder, day, snapshot_row(portfolio_df, fx, base_ccy), flow)
    return log


def save_log(log: OrderLog, folder=PAPER_DIR):
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "orders.json").write_text(json.dumps(log.payload(), indent=2, default=str) + "\n",
                                        encoding="utf-8")
    log.fills_frame().to_csv(folder / "fills.csv", index=False)
    (folder / "run.json").write_text(json.dumps({
        "name": "Paper portfolio", "source": "IBKR paper account " + (log.account or ""),
        "base_currency": "GBP", "orders": len(log.orders), "fills": len(log.fills),
        "updated": dt.datetime.now().isoformat(timespec="seconds"),
        "files": {"orders": "orders.json", "fills": "fills.csv", "totals": "book_ledger.csv",
                  **MEASURE_FILES}}, indent=2) + "\n", encoding="utf-8")


def wait_for_accounts(app, timeout=5.0):
    # managedAccounts arrives a moment AFTER the connection is up; checking at once reads an
    # empty list and refuses a perfectly good paper session. Wait for it, briefly.
    import time
    deadline = time.time() + timeout
    while not app.managed_accounts and time.time() < deadline:
        time.sleep(0.1)


def main():
    from portutils.ingestion import ibkr_requests as ib
    from rebalance_live import check_account_allowed, live_settings
    settings = live_settings()
    app = ib.IBApp()
    app.start(client_id=155)
    try:
        wait_for_accounts(app)
        # Reading is harmless, but the log is the PAPER account's: refuse any other.
        check_account_allowed(app.managed_accounts, CALLER, settings)
        log = sync(app)
        print(f"paper log: {len(log.orders)} orders ({len(log.working())} working), "
              f"{len(log.fills)} fills -> {PAPER_DIR.relative_to(REPO)}")
    finally:
        ib.disconnect_ib(app)


if __name__ == "__main__":
    main()
