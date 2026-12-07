"""Audit broker transaction exports without guessing opening positions or daily prices.

These exports record executions, not portfolio weight observations. Quantity changes can be
replayed exactly, including split close/open rows, but their cumulative sum is only a change
since the export started. A negative running balance identifies a minimum missing opening
holding under a long-only assumption; it is not an instruction to insert a fictitious buy.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


TRADE_ACTIONS = {"Market buy": 1, "Limit buy": 1, "Market sell": -1, "Limit sell": -1}
QUANTITY_ACTIONS = {**TRADE_ACTIONS, "Stock split open": 1, "Stock split close": -1}


def invested_cash(events: pd.DataFrame, start="2025-01-01", end=None) -> pd.DataFrame:
    """GBP cash invested since start, NOT market value or investment performance.

    Net deposits are external contributions less withdrawals. Net purchases are amounts paid
    for buys less sale proceeds (the broker Total already contains transaction costs). Sales
    can include pre-window holdings, so this second series is cash deployment, not cost basis.
    Interest/dividends/corporate actions are deliberately absent from both measures.
    """
    ts = pd.to_datetime(events["Time (UTC)"], utc=True).dt.tz_convert(None).dt.normalize()
    start = pd.Timestamp(start)
    finish = pd.Timestamp(end) if end is not None else ts.max()
    rows = events.loc[(ts >= start) & (ts <= finish)].copy()
    rows["Date"] = ts.loc[rows.index]
    relevant = rows.Action.isin([*TRADE_ACTIONS, "Deposit", "Withdrawal"])
    external = rows.Action.isin(["Deposit", "Withdrawal"])
    total = pd.to_numeric(rows.Total, errors="raise")
    if not np.isfinite(total.loc[relevant]).all():
        raise ValueError("Missing cash amount in an investment transaction")
    if rows.loc[external, "Currency (Total)"].isna().any():
        raise ValueError("External cash movement without a currency")
    # Broker exports use positive sales and negative withdrawals. abs also tolerates signed
    # buys; action determines cash direction, never an incidental export sign convention.
    # The GBP columns count GBP movements only. The 2023-24 exports also hold USD deposits and
    # withdrawals (a USD cash account): those get their own "Net deposits (USD)" column, the
    # same rule as purchases below, never converted with a guessed rate (2026-12-07; this used
    # to raise, when only GBP movements had been seen).
    gbp = rows["Currency (Total)"].eq("GBP")
    direction = rows.Action.map({"Deposit": 1, "Withdrawal": -1}).fillna(0)
    rows["Net deposits (GBP)"] = (total.abs() * direction).where(gbp, 0)
    rows["Deposits (GBP)"] = total.abs().where(rows.Action.eq("Deposit") & gbp, 0)
    rows["Withdrawals (GBP)"] = total.abs().where(rows.Action.eq("Withdrawal") & gbp, 0)
    columns = ["Net deposits (GBP)", "Deposits (GBP)", "Withdrawals (GBP)"]
    for currency in sorted(rows.loc[external & ~gbp, "Currency (Total)"].unique()):
        name = f"Net deposits ({currency})"
        rows[name] = (total.abs() * direction).where(rows["Currency (Total)"].eq(currency), 0)
        columns.append(name)
    # One NVDA disposal settles in USD. Keep purchase cash flows in their original settlement
    # currencies; a later FX conversion is not evidence of the execution-time GBP value.
    for currency in sorted(rows.loc[rows.Action.isin(TRADE_ACTIONS), "Currency (Total)"].dropna().unique()):
        name = f"Net purchases ({currency})"
        rows[name] = (total.abs() * rows.Action.map(TRADE_ACTIONS).fillna(0)).where(
            rows["Currency (Total)"].eq(currency), 0)
        columns.append(name)
    daily = rows.groupby("Date")[columns].sum()
    days = pd.date_range(start, finish, name="Date")
    return daily.reindex(days, fill_value=0).cumsum()


def audit_history(frame: pd.DataFrame, price_symbols=()):
    """Return normalized events, daily quantity DELTAS, and an import-quality report.

    Caller supplies source_file/source_row for traceability. No disk access or inferred fills.
    IDs are not globally unique for cash/split events, so deduplication uses complete broker
    rows; conflicting trade IDs fail rather than silently choosing an execution.
    """
    required = {"Action", "Time (UTC)", "Ticker", "ISIN", "ID", "No. of shares",
                "Price / share", "Currency (Price / share)", "Exchange rate"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"History export missing columns: {sorted(missing)}")
    df = frame.copy()
    broker_columns = [c for c in df if c not in {"source_file", "source_row"}]
    duplicate = df.duplicated(subset=broker_columns)
    duplicates_removed = int(duplicate.sum())
    df = df.loc[~duplicate].copy()
    df["timestamp"] = pd.to_datetime(df["Time (UTC)"], utc=True, errors="raise")
    df = df.sort_values("timestamp", kind="stable")
    trades = df.Action.isin(TRADE_ACTIONS)
    quantity_events = df.Action.isin(QUANTITY_ACTIONS)
    if df.loc[trades, "ID"].isna().any() or df.loc[trades, "ID"].duplicated().any():
        raise ValueError("Missing or conflicting execution IDs in history export")
    for col in ("No. of shares", "Price / share", "Exchange rate"):
        df[col] = pd.to_numeric(df[col], errors="raise")
    if (df.loc[quantity_events, ["Ticker", "ISIN"]].isna().any().any()
            or not np.isfinite(df.loc[quantity_events, "No. of shares"]).all()
            or (df.loc[quantity_events, "No. of shares"] <= 0).any()):
        raise ValueError("Quantity events need an instrument and positive finite shares")
    if (not np.isfinite(df.loc[trades, "Price / share"]).all()
            or (df.loc[trades, "Price / share"] < 0).any()):
        raise ValueError("Executions need nonnegative finite prices")
    # A broker can report a zero-proceeds disposal with no FX rate. Preserve the execution
    # and flag it for reconciliation rather than dropping it or inventing a price/rate.
    unresolved = trades & ((df["Price / share"] == 0)
                           | ~np.isfinite(df["Exchange rate"]) | (df["Exchange rate"] <= 0))

    # Instrument identity includes ISIN AND quote currency: ticker alone can join unrelated
    # listings. Keep broker prices as quoted (GBX remains pence) until a verified FX mapping.
    df["instrument"] = (df.ISIN.fillna("") + ":" + df.Ticker.fillna("") + ":"
                         + df["Currency (Price / share)"].fillna(""))
    df["quantity_delta"] = df.Action.map(QUANTITY_ACTIONS).fillna(0) * df["No. of shares"].fillna(0)
    df["event_kind"] = np.where(trades, "execution", np.where(quantity_events, "corporate_action", "cash"))
    quantities = df.loc[quantity_events].copy()
    quantities["Date"] = quantities.timestamp.dt.tz_convert(None).dt.normalize()
    quantities["running_delta"] = quantities.groupby("instrument").quantity_delta.cumsum()
    minima = quantities.groupby("instrument").running_delta.min()
    opening = {k: float(-v) for k, v in minima.items() if v < -1e-8}
    daily = quantities.pivot_table(index="Date", columns="instrument", values="quantity_delta",
                                   aggfunc="sum", fill_value=0).cumsum()
    symbols = sorted(df.loc[trades, "Ticker"].unique())
    report = {
        "status": "incomplete", "base_currency": "GBP", "performance_ready": False,
        "source_rows": len(frame), "events": len(df), "executions": int(trades.sum()),
        "duplicates_removed": duplicates_removed, "tickers": len(symbols),
        "executions_needing_price_or_fx_review": df.loc[unresolved, "ID"].astype(str).tolist(),
        "first_event": df.timestamp.min().isoformat(), "last_event": df.timestamp.max().isoformat(),
        "actions": {str(k): int(v) for k, v in df.Action.value_counts().items()},
        "minimum_opening_units_long_only": opening,
        "symbols_absent_from_console_prices": sorted(set(symbols) - set(price_symbols)),
        "blockers": ["Opening holdings and cash before the first event are not supplied.",
                     "Verified listing-specific daily prices and GBP FX are required.",
                     "Opening cost basis is required for realised/unrealised P&L."],
        "quantity_semantics": "Cumulative changes only, NOT confirmed holdings or weights.",
    }
    # Notes can contain bank details. Source row references preserve auditability without
    # duplicating those free-text details in derived console artifacts.
    events = df.drop(columns=["Notes"], errors="ignore")
    return events, daily, report
