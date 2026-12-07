"""Pull IBKR daily history for every instrument the personal account ever traded, and build one
price PACKET per instrument: the IBKR part, the Yahoo part, and the combined series (2026-12-07).

    python -m pipelines.cache_ibkr_personal            # needs TWS (paper 7497) running
    python -m pipelines.cache_ibkr_personal --packets  # rebuild packets only, no TWS
    python -m pipelines.cache_ibkr_personal --resume   # finish the newest interrupted pull

WHAT IT WRITES
--------------
  data/raw/market/ibkr_personal_<stamp>/<TICKER>.csv   raw IBKR daily bars, as IBKR sent them
  data/raw/market/ibkr_personal_<stamp>/manifest.json  per ticker: the listing IBKR resolved
                                                       (conId, exchange, currency), rows, span,
                                                       or the reason it could not be pulled
  data/processed/price_packets/<TICKER>.csv            Date, ibkr_close, yahoo_close,
                                                       combined_close, source
  data/processed/price_packets/manifest.json           per ticker: listing, days from each
                                                       source, the IBKR / Yahoo agreement check

data/raw stays append-only: every pull is a new stamped folder; packets read the newest.

HOW AN INSTRUMENT IS FOUND
--------------------------
By ISIN and the broker's quote currency (GBX is GBP at IBKR), on the exchange of the listing the
Yahoo cache verified (".L" -> LSE, ".DE" -> IBIS, ...), so the IBKR series is the SAME listing the
account traded. No ISIN match = no IBKR series; the packet is then Yahoo only, and says so.

UNITS AND THE AGREEMENT CHECK
-----------------------------
IBKR quotes some London listings in pence and some in pounds. Each IBKR series is scaled by the
factor (1, 100 or 1/100) that puts it on the Yahoo series' quote units, then the two are compared:
IBKR is used for the combined close only if the median gap is under 1%. A failed check keeps the
IBKR part in the packet (for inspection) but the combined close uses Yahoo, and the manifest says
why. Both are split-adjusted closes in the broker's quote units.

COMBINED CLOSE: IBKR where IBKR has a close, Yahoo for every other day (the user's rule).

Side effects (TWS, files) are why this is a pipeline; nothing here places or touches an order.
"""

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from portutils.utils.config import PROJECT_ROOT

ROOT = Path(PROJECT_ROOT)
MARKET = ROOT / "data/raw/market"
PACKETS = ROOT / "data/processed/price_packets"
# Port 7497 = paper TWS; a client id no other script uses (refresh 171, rebalance 151 ...).
HOST, PORT, CLIENT_ID = "127.0.0.1", 7497, 173
# Yahoo listing suffix -> IBKR exchange code, to pick the same listing the account traded.
SUFFIX_EXCHANGE = {".L": "LSE", ".DE": "IBIS", ".AS": "AEB", ".PA": "SBF", ".SW": "EBS",
                   ".MI": "BVME", ".TO": "TSE", ".VI": "VSE"}
AGREEMENT = 0.01


def latest(pattern):
    found = sorted(MARKET.glob(pattern))
    return found[-1].parent if found else None


def instruments():
    # Every traded instrument: ticker, ISIN, broker quote currency, from the imported history.
    events = pd.read_csv(ROOT / "data/processed/saved_portfolios/personal/transactions.csv")
    trades = events[events.Action.isin(["Market buy", "Market sell", "Limit buy", "Limit sell"])]
    return (trades.groupby("Ticker")[["ISIN", "Currency (Price / share)"]].first()
            .rename(columns={"Currency (Price / share)": "currency"}))


def pull(folder):
    # ============================================================================
    # ONE TWS SESSION: resolve each instrument by ISIN, then pull 5 years of daily TRADES bars.
    # Paced (0.5 s between requests) to stay inside IBKR's historical-data limits. A failure
    # for one instrument is recorded in the manifest and the loop goes on.
    # ============================================================================
    from ibapi.contract import Contract
    from portutils.ingestion.ibkr_requests import (IBApp, connect_ib, disconnect_ib,
                                                   get_contract_details, get_historical_bars)
    yahoo = latest("personal_*/manifest.json")
    ymeta = json.loads((yahoo / "manifest.json").read_text(encoding="utf-8")) if yahoo else {}
    # The manifest is written after EVERY instrument, so an interrupted pull (a closed session,
    # TWS restarting) keeps what it got; --resume reopens the folder and skips those tickers.
    path = folder / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    app = IBApp()
    connect_ib(app, host=HOST, port=PORT, client_id=CLIENT_ID)
    try:
        for ticker, row in instruments().iterrows():
            if "rows" in manifest.get(ticker, {}):
                continue   # pulled in an earlier, interrupted run of this folder
            currency = "GBP" if row.currency == "GBX" else row.currency
            want_exchange = next((ex for sfx, ex in SUFFIX_EXCHANGE.items()
                                  if str(ymeta.get(ticker, {}).get("source_symbol", "")).endswith(sfx)), None)
            try:
                c = Contract()
                c.secIdType, c.secId, c.secType = "ISIN", row.ISIN, "STK"
                c.exchange, c.currency = "SMART", currency
                details = get_contract_details(app, c, timeout=15)
                if not details:
                    raise LookupError("no IBKR listing for this ISIN and currency")
                # The listing on the exchange the account traded, else the first match.
                pick = next((d for d in details if d.contract.primaryExchange == want_exchange), details[0])
                con = pick.contract
                con.exchange = "SMART"
                time.sleep(0.5)
                bars = get_historical_bars(app, con, "5 Y", "1 day", what_to_show="TRADES",
                                           use_rth=1, end="", timeout=90)
                if not bars:
                    raise LookupError("IBKR returned no daily bars")
                frame = pd.DataFrame(bars)
                frame["Date"] = pd.to_datetime(frame["datetime"].astype(str).str[:8], format="%Y%m%d")
                frame = frame.drop(columns=["datetime"]).set_index("Date").sort_index()
                frame.to_csv(folder / f"{ticker}.csv")
                manifest[ticker] = {"isin": row.ISIN, "con_id": con.conId, "symbol": con.symbol,
                                    "primary_exchange": con.primaryExchange,
                                    "currency": con.currency, "rows": len(frame),
                                    "first": str(frame.index.min().date()),
                                    "last": str(frame.index.max().date())}
                print(f"OK {ticker}: {len(frame)} bars {con.primaryExchange}", flush=True)
            except Exception as exc:
                manifest[ticker] = {"isin": row.ISIN, "currency": currency,
                                    "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
                print(f"MISSING {ticker}: {manifest[ticker]['error']}", flush=True)
            path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            time.sleep(0.5)
    finally:
        disconnect_ib(app)
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def build_packets():
    # ============================================================================
    # ONE PACKET PER INSTRUMENT: the IBKR part, the Yahoo part, the combined close.
    # Reads the newest IBKR pull and the newest Yahoo cache; writes data/processed/price_packets.
    # ============================================================================
    ib_dir, y_dir = latest("ibkr_personal_*/manifest.json"), latest("personal_*/manifest.json")
    ib_meta = json.loads((ib_dir / "manifest.json").read_text(encoding="utf-8")) if ib_dir else {}
    y_meta = json.loads((y_dir / "manifest.json").read_text(encoding="utf-8")) if y_dir else {}
    PACKETS.mkdir(parents=True, exist_ok=True)
    index = {}
    for ticker in sorted(set(ib_meta) | set(y_meta)):
        ib = yh = None
        if ib_dir and (ib_dir / f"{ticker}.csv").exists():
            ib = pd.read_csv(ib_dir / f"{ticker}.csv", index_col="Date", parse_dates=True)["close"]
        ymeta = y_meta.get(ticker, {})
        if y_dir and ymeta.get("rows", 0) >= 20 and (y_dir / f"{ticker}.csv").exists():
            bars = pd.read_csv(y_dir / f"{ticker}.csv", index_col="Date", parse_dates=True)
            yh = bars.get("Split adjusted close", bars.get("Close"))
        entry = {"isin": (ib_meta.get(ticker) or ymeta).get("isin"),
                 "ibkr_listing": {k: ib_meta.get(ticker, {}).get(k) for k in
                                  ("con_id", "primary_exchange", "currency")},
                 "yahoo_listing": ymeta.get("source_symbol"),
                 "quote_currency": ymeta.get("quote_currency"),
                 "ibkr_error": ib_meta.get(ticker, {}).get("error")}
        used_ib = None
        if ib is not None and yh is not None:
            both = pd.concat([ib, yh], axis=1, keys=["ib", "y"]).dropna()
            if len(both):
                # The unit factor (1, 100, 1/100) that best matches IBKR to Yahoo's quote units.
                k = min((1.0, 100.0, 0.01), key=lambda f: abs(np.log((both.ib * f / both.y).median())))
                ib = ib * k
                gap = (both.ib * k / both.y - 1).abs()
                entry.update(unit_factor=k, median_gap=float(gap.median()), max_gap=float(gap.max()),
                             overlap_days=len(both))
                used_ib = bool(gap.median() < AGREEMENT)
                if not used_ib:
                    entry["ibkr_rejected"] = f"median gap {gap.median():.2%} vs Yahoo exceeds {AGREEMENT:.0%}"
        elif ib is not None:
            used_ib = True   # no Yahoo series to check against: IBKR alone
        days = sorted(set(ib.index if ib is not None else []) | set(yh.index if yh is not None else []))
        packet = pd.DataFrame(index=pd.DatetimeIndex(days, name="Date"))
        packet["ibkr_close"] = ib.reindex(packet.index) if ib is not None else np.nan
        packet["yahoo_close"] = yh.reindex(packet.index) if yh is not None else np.nan
        ib_ok = packet["ibkr_close"] if used_ib else packet["ibkr_close"] * np.nan
        packet["combined_close"] = ib_ok.combine_first(packet["yahoo_close"])
        packet["source"] = np.where(ib_ok.notna(), "ibkr",
                                    np.where(packet["yahoo_close"].notna(), "yahoo", ""))
        packet.to_csv(PACKETS / f"{ticker}.csv")
        entry.update(ibkr_used=used_ib, days_ibkr=int((packet.source == "ibkr").sum()),
                     days_yahoo=int((packet.source == "yahoo").sum()),
                     first=str(packet.index.min().date()) if len(packet) else None,
                     last=str(packet.index.max().date()) if len(packet) else None)
        index[ticker] = entry
    summary = {"ibkr_pull": ib_dir.relative_to(ROOT).as_posix() if ib_dir else None,
               "yahoo_cache": y_dir.relative_to(ROOT).as_posix() if y_dir else None,
               "rule": "combined_close = ibkr_close where IBKR has a close and agrees with Yahoo "
                       "(median gap < 1%), else yahoo_close; both split-adjusted, broker quote units",
               "instruments": index}
    (PACKETS / "manifest.json").write_text(json.dumps(summary, indent=2, default=str) + "\n",
                                           encoding="utf-8")
    used = sum(1 for e in index.values() if e.get("ibkr_used") and e.get("days_ibkr"))
    print(f"PACKETS {len(index)} instruments, IBKR used for {used}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--packets", action="store_true", help="rebuild packets only (no TWS)")
    parser.add_argument("--resume", action="store_true",
                        help="continue the newest ibkr_personal_* folder instead of a new one")
    args = parser.parse_args()
    if not args.packets:
        pulls = sorted(MARKET.glob("ibkr_personal_*"))
        if args.resume and pulls:
            folder = pulls[-1]
        else:
            folder = MARKET / f"ibkr_personal_{datetime.now():%Y%m%d_%H%M%S}"
            folder.mkdir(parents=True)
        manifest = pull(folder)
        print("IBKR", folder, sum("rows" in m for m in manifest.values()), "/", len(manifest), flush=True)
    build_packets()


if __name__ == "__main__":
    main()
