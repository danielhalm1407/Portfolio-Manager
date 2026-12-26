"""
13-04 Task 0 — EXTEND THE LONG PRICE AND IV CACHES, APPEND-ONLY.

WHY THIS EXISTS
---------------
`data/processed/prices_long_history.parquet` and `iv_long_history.parquet` (Phase 11, 11-01) stop
at 2026-09-18, so the published 2026 window stopped there too and missed the autumn AI sell-off.
Re-running the 11-01 cache from scratch would re-pull thirty years and could quietly change rows the
persisted full-history sweep was simulated on. This script only APPENDS: for each existing column it
adds the dates after the cache's last date, and it adds new columns (SMH) for every date already in
the cache. Rows that existed before are never rewritten, and the overlap between the cache and a
fresh pull is printed, so a vendor revision would be visible rather than silently absorbed.

Both caches are pulled from IBKR the same way the 11-01 cache was: an ordinary historical-data
request per ETF, `whatToShow="TRADES"` for prices and `whatToShow="OPTION_IMPLIED_VOLATILITY"` for
IBKR's own 30-day at-the-money implied vol (daily bars).

Run (paper TWS on 127.0.0.1:7497, API enabled):
    python -m pipelines.extend_long_history                 # SPY, QQQ, SMH
    python -m pipelines.extend_long_history --symbols SOXX  # add another column
"""

import argparse
import shutil
from pathlib import Path

import pandas as pd

from portutils.ingestion.history import fetch_ibkr_long_history
from portutils.ingestion.ibkr_requests import (IBApp, connect_ib, contract, disconnect_ib,
                                               get_historical_bars)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PRICES = PROJECT_ROOT / "data" / "processed" / "prices_long_history.parquet"
RAW = PROJECT_ROOT / "data" / "raw" / "market"
IV = PROJECT_ROOT / "data" / "processed" / "iv_long_history.parquet"

# Research pulls connect as 141, distinct from the live pipeline (151) and the debug harness (161).
CLIENT_ID = 141
DEFAULT_SYMBOLS = ("SPY", "QQQ", "SMH")
# How many recent overlapping bars to compare between the cache and the fresh pull.
OVERLAP_CHECK_BARS = 60


def _fresh(app, symbol, what_to_show):
    # ============================================================================
    # ONE SYMBOL, ONE BASIS — the same paginated IBKR fetch 11-01 used.
    # Returns a float Series indexed by date (normalised to midnight, like the cache),
    # or an empty Series when IBKR served nothing.
    # ============================================================================
    df = fetch_ibkr_long_history(symbol, app, bar_size="1 day", what_to_show=what_to_show)
    # One retry: measured 2026-12-06, the first OPTION_IMPLIED_VOLATILITY request of a session
    # timed out at 30 s for SPY and the identical request succeeded straight after.
    if df.empty:
        df = fetch_ibkr_long_history(symbol, app, bar_size="1 day", what_to_show=what_to_show)
    if df.empty:
        return pd.Series(dtype=float, name=symbol)
    s = df[symbol].astype(float)
    # The cache is indexed by plain dates at midnight ('ts'); match it so the append aligns.
    s.index = pd.to_datetime(s.index).normalize()
    s.index.name = "ts"
    return s.sort_index()


def extend(cache_path, app, symbols, what_to_show):
    # ============================================================================
    # APPEND-ONLY EXTENSION OF ONE CACHE.
    # Existing columns gain only the dates after the cache's last date; new columns are filled on
    # the cache's existing dates plus the appended ones. Every pre-existing cell is left as it was,
    # and that is checked before the file is written.
    # ============================================================================
    cache = pd.read_parquet(cache_path)
    last = cache.index.max()
    print(f"\n=== {cache_path.name}: {len(cache):,} rows to {last.date()}, columns {list(cache.columns)} ===")

    fresh = {sym: _fresh(app, sym, what_to_show) for sym in symbols}

    # The new dates: anything after the last cached bar that ANY symbol's fresh pull carries.
    # Empty pulls are skipped here: their index is not a DatetimeIndex and cannot be compared.
    new_dates = sorted(set().union(*[set(s.index[s.index > last]) for s in fresh.values()
                                     if not s.empty]))
    out = cache.reindex(cache.index.append(pd.DatetimeIndex(new_dates, name="ts")))

    for sym, s in fresh.items():
        if s.empty:
            print(f"  {sym}: IBKR returned nothing for {what_to_show}, column left as it was")
            continue
        if sym in cache.columns:
            # Existing column: report the overlap, then write ONLY the new dates.
            overlap = cache[sym].dropna().index.intersection(s.index)[-OVERLAP_CHECK_BARS:]
            gap = (cache.loc[overlap, sym] - s.loc[overlap]).abs().max() if len(overlap) else float("nan")
            print(f"  {sym}: overlap {len(overlap)} bars, max |cache - fresh| = {gap:.6g}")
            out.loc[new_dates, sym] = s.reindex(new_dates).values
        else:
            # New column: every date the frame now holds, from the fresh pull.
            out[sym] = s.reindex(out.index).values
            print(f"  {sym}: NEW column, {s.notna().sum():,} bars {s.index.min().date()} -> {s.index.max().date()}")
        print(f"  {sym}: +{s.reindex(new_dates).notna().sum()} new bars, last {s.index.max().date()}")

    # The guarantee this script exists for: every pre-existing cell unchanged.
    if not out.loc[cache.index, cache.columns].equals(cache):
        raise RuntimeError(f"{cache_path.name}: a pre-existing row would change; nothing written")

    # Keep the previous file beside it once, so the append can be undone by hand if needed.
    backup = cache_path.with_suffix(f".before_{pd.Timestamp.today():%Y%m%d}.parquet")
    if not backup.exists():
        shutil.copy2(cache_path, backup)
    out.to_parquet(cache_path)
    print(f"  wrote {len(out):,} rows to {out.index.max().date()} (backup: {backup.name})")
    return out


def save_adjusted(app, symbol):
    # ============================================================================
    # A HELD FUND'S CLOSES, ADJUSTED FOR DIVIDENDS (XLE, 2026-12-26). Saved as a new dated raw file and
    # never merged into the caches above, whose prices carry no dividends. The study joins it to its
    # own series by return (``option_grid_extension.load_energy``).
    # ============================================================================
    bars = get_historical_bars(app, contract(symbol), "2 Y", "1 day", what_to_show="ADJUSTED_LAST",
                               use_rth=1, end="", timeout=60)
    df = pd.DataFrame(bars)
    if df.empty:
        print(f"  {symbol}: IBKR returned no adjusted closes, nothing saved")
        return
    df["Date"] = pd.to_datetime(df["datetime"].astype(str).str[:8])
    df = df.drop(columns="datetime").set_index("Date").sort_index()
    out = RAW / f"ibkr_{symbol}_adjusted_{pd.Timestamp.today():%Y%m%d}.csv"
    df.to_csv(out)
    print(f"  {symbol}: {len(df)} adjusted closes to {df.index[-1].date()} -> {out.name}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--symbols", nargs="*", default=list(DEFAULT_SYMBOLS))
    ap.add_argument("--port", type=int, default=7497)
    # Override when another research connection (a kernel on 141) is already open.
    ap.add_argument("--client-id", type=int, default=CLIENT_ID)
    args = ap.parse_args()

    app = IBApp()
    connect_ib(app, port=args.port, client_id=args.client_id)
    try:
        extend(PRICES, app, args.symbols, "TRADES")
        extend(IV, app, args.symbols, "OPTION_IMPLIED_VOLATILITY")
        save_adjusted(app, "XLE")
    finally:
        disconnect_ib(app)


if __name__ == "__main__":
    main()
