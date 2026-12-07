"""Cache listing-specific daily closes for the personal trade replay (read-only public data).

Prices retain their quote units. Yahoo closes are split-adjusted even with auto_adjust=False;
undo subsequent splits to match the actual historical quantities in the broker export.
Every candidate must match quote currency and the scale of observed execution prices.
"""
from concurrent.futures import ThreadPoolExecutor
import argparse
from datetime import datetime
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

from portutils.utils.config import PROJECT_ROOT

# The download window. Set in main() from the exports themselves: from a week before the FIRST
# broker event (the account opened in August 2022) to the day after the last, so every held day
# of the whole history has a close. Was fixed at 2025-01-01 while only 2025-26 exports existed.
START, END = "2025-01-01", "2026-12-05"


OVERRIDES = {"5MVL": "5MVL.DE", "8PSB": "8PSB.DE", "AIAA": "AIAA.DE",
             "CBUK": "CBUK.DE", "SDG9": "SDG9.DE", "SPFD": "SPFD.DE",
             "ASML": "ASML.AS", "GOLD": "GLDA.DE", "L": "L.TO",
             "MUV2": "MUV2.DE", "VER": "VER.VI", "URW": "URW.AS",
             "S2HGBA": "S2HGBA.SW"}


ALTERNATES = {
    # Verified SAME ISIN listings, not return proxies. Their currencies are converted to
    # the broker quote units using daily FX before execution-price scale validation.
    "3SOI": ("3SOI.DE", "https://finance.yahoo.com/news/restrike-wisdomtree-wti-crude-oil-083700622.html"),
    "LPLA": ("LPLA.MI", "https://www.wisdomtree.com/gb/products/commodities/wisdomtree-platinum-2x-daily-leveraged"),
    "ALAG": ("ALAU.SW", "https://www.justetf.com/uk/etf-profile.html?isin=LU1681045297"),
}


def fetch_one(item, folder, alternate=False):
    symbol, rows = item
    row = rows.iloc[0]
    isin, currency, name = row.ISIN, row["Currency (Price / share)"], row.Name
    fund = "(Acc)" in name or "(Dist)" in name or "Leveraged" in name or "WisdomTree" in name
    candidate = OVERRIDES.get(symbol, symbol + ".L" if fund or currency in {"GBP", "GBX"} else symbol)
    if alternate and symbol in ALTERNATES:
        candidate = ALTERNATES[symbol][0]
    candidates = [candidate]
    if currency == "EUR":
        candidates += [symbol + suffix for suffix in [".DE", ".PA", ".AS", ".VI"]]
    failures = []
    # Direct broker ticker + known exchange is preferred. ISIN search supplies alternatives
    # only after that fails; never replace an unavailable ETF with a similarly named US fund.
    for attempt in range(2):
        for ticker in dict.fromkeys(candidates):
            try:
                tk = yf.Ticker(ticker)
                bars = tk.history(start=START, end=END, auto_adjust=False,
                                  actions=True, raise_errors=True, timeout=15)
                if bars.empty:
                    raise ValueError("no daily bars")
                meta = tk.history_metadata
                observed_currency = meta.get("currency")
                normal = lambda c: "GBX" if c in {"GBp", "GBX"} else c
                verified_alternate = alternate and symbol in ALTERNATES and ticker == ALTERNATES[symbol][0]
                if normal(observed_currency) != normal(currency) and not verified_alternate:
                    raise ValueError(f"currency {observed_currency} != {currency}")
                bars.index = bars.index.tz_localize(None).normalize()
                def currency_units(code):
                    code = normal(code)
                    if code == "GBP":
                        return 1.0
                    if code == "GBX":
                        return 100.0
                    fx = pd.read_csv(folder / f"GBP{code}=X.csv", index_col="Date", parse_dates=True).Close
                    return fx.reindex(fx.index.union(bars.index)).sort_index().ffill().reindex(bars.index)
                conversion = currency_units(currency) / currency_units(observed_currency)
                # Split ratio at date d affects dates strictly BEFORE d, not the split day.
                splits = bars["Stock Splits"].replace(0, 1)
                future = splits.iloc[::-1].cumprod().iloc[::-1] / splits
                dates = pd.to_datetime(rows["Time (UTC)"], utc=True).dt.tz_convert(None).dt.normalize()
                fills = rows["Price / share"].to_numpy()
                choices = []
                for convention, candidate_close in [("split-adjusted", bars.Close * future * conversion),
                                                     ("as-traded", bars.Close * conversion)]:
                    observed = candidate_close.reindex(pd.DatetimeIndex(dates), method="ffill").to_numpy()
                    ratios = observed / np.where(fills > 0, fills, np.nan)
                    valid = ratios[np.isfinite(ratios) & (ratios > 0)]
                    ratio = float(np.median(valid)) if len(valid) else None
                    choices.append((abs(np.log(ratio)) if ratio else float("inf"),
                                    convention, candidate_close, ratio))
                _, convention, close, ratio = min(choices, key=lambda x: x[0])
                # Daily close and intraday execution need not match. A factor-of-100 unit
                # mistake or wrong listing does: reject scale errors rather than hiding them.
                if ratio is not None and not 0.65 < ratio < 1.5:
                    raise ValueError(f"close/fill median {ratio:.4f} outside scale check")
                out = bars.copy()
                out["As traded close"] = close
                out["Split adjusted close"] = close / future
                out.index.name = "Date"
                out.to_csv(folder / f"{symbol}.csv")
                record = {"symbol": symbol, "isin": isin, "source_symbol": ticker,
                          "quote_currency": currency, "source_currency": observed_currency,
                          "source_name": meta.get("longName", meta.get("shortName")),
                          "rows": len(bars), "close_to_fill_median": ratio,
                          "source_price_convention": convention,
                          "first": str(close.index.min().date()), "last": str(close.index.max().date()),
                          "validation": "broker ticker/listing, currency and execution-price scale"}
                if verified_alternate:
                    record["alternate_listing_evidence"] = ALTERNATES[symbol][1]
                    record["normalised_to_broker_currency"] = True
                print(f"OK {symbol} -> {ticker}: {len(bars)} bars", flush=True)
                return symbol, record
            except Exception as exc:
                failures.append(f"{ticker}: {type(exc).__name__}: {str(exc)[:180]}")
        if attempt == 0:
            try:
                candidates = [q["symbol"] for q in yf.Search(isin, max_results=8).quotes]
            except Exception as exc:
                failures.append(f"ISIN search: {exc}")
                candidates = []
    print(f"MISSING {symbol}", flush=True)
    return symbol, {"symbol": symbol, "isin": isin, "quote_currency": currency, "errors": failures}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--retry", help="Comma-separated tickers to retry using the previous cache for others")
    parser.add_argument("--alternate", action="store_true", help="Use verified same-ISIN alternate listings")
    args = parser.parse_args()
    root = Path(PROJECT_ROOT)
    yf.set_tz_cache_location(str(root / "sandbox/yfinance-cache"))
    files = sorted((root / "data/raw/portfolio history").glob("*.csv"))
    events = pd.concat([pd.read_csv(p) for p in files], ignore_index=True)
    # The window follows the exports (see START / END above).
    global START, END
    times = pd.to_datetime(events["Time (UTC)"], utc=True).dt.tz_convert(None)
    START = str((times.min() - pd.Timedelta(days=7)).date())
    END = str((times.max() + pd.Timedelta(days=1)).date())
    trades = events[events.Action.isin(["Market buy", "Market sell", "Limit buy", "Limit sell"])]
    folder = root / "data/raw/market" / f"personal_{datetime.now():%Y%m%d_%H%M%S}"
    folder.mkdir(parents=True)
    records = {}
    if args.retry:
        previous = sorted(p.parent for p in (root / "data/raw/market").glob("personal_*/manifest.json"))[-1]
        for path in previous.glob("*.csv"):
            shutil.copy2(path, folder / path.name)
        records = json.loads((previous / "manifest.json").read_text(encoding="utf-8"))
        trades = trades[trades.Ticker.isin(args.retry.split(","))]
    for ticker in ["GBPUSD=X", "GBPEUR=X", "GBPCAD=X", "SPY"]:
        tk = yf.Ticker(ticker)
        bars = tk.history(start=START, end=END, auto_adjust=False,
                          actions=True, raise_errors=True, timeout=20)
        bars.index = bars.index.tz_localize(None).normalize()
        bars.index.name = "Date"
        bars.to_csv(folder / f"{ticker}.csv")
    # Concurrent independent public requests keep the 113-instrument download manageable.
    with ThreadPoolExecutor(max_workers=5) as pool:
        records.update(dict(pool.map(lambda item: fetch_one(item, folder, args.alternate), trades.groupby("Ticker"))))
    (folder / "manifest.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    print("CACHE", folder, flush=True)
    print("COVERAGE", sum("rows" in r for r in records.values()), "/", len(records), flush=True)


if __name__ == "__main__":
    main()
