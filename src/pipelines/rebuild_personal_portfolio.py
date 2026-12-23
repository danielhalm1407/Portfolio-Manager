"""Rebuild the personal portfolio from executions and cached daily prices, from the account's start.

    python -m pipelines.import_personal_history      # exports -> transactions.csv (first)
    python -m pipelines.cache_personal_prices --alternate   # Yahoo closes (only when new tickers)
    python -m pipelines.rebuild_personal_portfolio   # this file

Since the 2022-24 exports were added (2026-12-07) the replay starts at the account's FIRST event
(31 Aug 2022), so holdings are the actual holdings, not a January-2025 purchase cohort. Price
return attribution uses split-adjusted closes; market values use as-traded closes with the
actual post-split share counts.

PRICE SOURCES, IN ORDER (2026-12-07, user's rule: IBKR first, Yahoo only to plug the gaps):
  1. ibkr       the instrument's PRICE PACKET (data/processed/price_packets/<TICKER>.csv, built by
                pipelines/cache_ibkr_personal.py from a TWS pull of the SAME listing, found by ISIN,
                and checked against Yahoo) wherever its IBKR part passed the check. Without a
                packet: the closes already pulled from TWS and kept in the repo: the console's latest
                data/raw/market/console_prices_*.csv (US listings, 2025-26) and
                data/processed/prices_long_history.parquet (SPY, QQQ, SMH from 1993). Used only
                for a US-listed USD instrument whose Yahoo listing is the same plain ticker, and
                only when the two agree within 1% (median), so a ticker collision such as "L"
                (Loews in TWS, Loblaw in the account) can never swap instruments.
  2. yahoo      the listing-verified cache from cache_personal_prices.py, for every other day.
  3. execution  instruments with no usable public history (fewer than MIN_BARS Yahoo bars: the
                delisted AIRC, ATVI, VWESQ, and ATKR, for which Yahoo returns a single bar): marked
                at their own latest broker fill price while held. Labelled, small, never hidden.
  4. stale      ALAG's last close carried forward over its November gap (as before).
Every price's source is written to price_sources.csv (same shape as the prices).

LEDGER (2026-12-07): every execution becomes a project-standard Order (orders.json) and is run
through portutils.portfolio.Book in GBP (fills.csv, book_ledger.csv, realised_gbp.csv,
unrealised_gbp.csv). See portutils/console/broker_ledger.py and app/app.md.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from portutils.console.broker_ledger import build_orders, replay_book
from portutils.console.replay import replay_purchases, value_holdings
from portutils.utils.config import PROJECT_ROOT

# A cached history shorter than this is not a history (ATKR: Yahoo returns one bar): the
# instrument is marked at its own fills instead (see above).
MIN_BARS = 20
# IBKR and Yahoo must agree this closely (median absolute relative gap) before IBKR is used.
IBKR_AGREEMENT = 0.01


def read_bars(path):
    return pd.read_csv(path, index_col="Date", parse_dates=True)


def ibkr_closes(root):
    # ============================================================================
    # EVERY IBKR CLOSE ALREADY IN THE REPO, one column per ticker, USD, split-adjusted (IBKR's
    # historical bars are adjusted for splits). TWS is not contacted here; a Refresh in the
    # console or 11-01's cache_prices pipeline is what adds to these files.
    # ============================================================================
    frames = []
    pulls = sorted((root / "data/raw/market").glob("console_prices_*.csv"))
    if pulls:
        frames.append(read_bars(pulls[-1]))
    long_history = root / "data/processed/prices_long_history.parquet"
    if long_history.exists():
        lh = pd.read_parquet(long_history)
        lh.index = pd.to_datetime(lh.index)
        frames.append(lh)
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, axis=1)
    # A ticker in both files: the console pull (newer) first, the long history behind it.
    return out.T.groupby(level=0).first().T.sort_index()


def yahoo_splits(source_manifests, events):
    # ============================================================================
    # SPLITS THE EXPORT DOES NOT RECORD, from the price source's corporate-action column.
    # A Yahoo split within 10 days of an export split pair for the same ticker is the same
    # event and is skipped (the export's own rows win). Returns ticker, timestamp, ratio, source.
    # ============================================================================
    recorded = events[events.Action.eq("Stock split open")]
    recorded = {(r.Ticker, pd.Timestamp(r["Time (UTC)"]).tz_convert(None).normalize())
                for _, r in recorded.iterrows()}
    out = []
    for folder, manifest in source_manifests.items():
        for symbol, info in manifest.items():
            path = folder / f"{symbol}.csv"
            if "rows" not in info or not path.exists():
                continue
            bars = read_bars(path)
            if "Stock Splits" not in bars:
                continue
            for day, ratio in bars["Stock Splits"][bars["Stock Splits"].fillna(0) > 0].items():
                if any(t == symbol and abs((d - day).days) <= 10 for t, d in recorded):
                    continue
                out.append({"ticker": symbol, "timestamp": day.tz_localize("UTC"),
                            "ratio": float(ratio), "source": f"yahoo:{info['source_symbol']}"})
    frame = pd.DataFrame(out, columns=["ticker", "timestamp", "ratio", "source"])
    # The newest cache folders repeat the same split: keep one per ticker and day.
    return frame.drop_duplicates(["ticker", "timestamp"]).reset_index(drop=True)


def main():
    root = Path(PROJECT_ROOT)
    out = root / "data/processed/saved_portfolios/personal"
    events = pd.read_csv(out / "transactions.csv")
    caches = sorted(p.parent for p in (root / "data/raw/market").glob("personal_*/manifest.json"))
    if not caches:
        raise ValueError("Run pipelines.cache_personal_prices first: no price cache found.")
    cache = caches[-1]
    source_manifests = {p: json.loads((p / "manifest.json").read_text(encoding="utf-8")) for p in caches}

    # Splits the export lacks (DECK, SMCI, PGY), then the replay from the account's first event.
    # The price source lists every split of every instrument ever traded; only those on a day
    # the account HELD the instrument change anything, so only those are kept and reported.
    # Each kept one is checked by the replay itself: a wrong ratio would leave a later sale
    # exceeding the units held, which opening_sales_excluded would show.
    candidates = yahoo_splits({cache: source_manifests[cache]}, events)
    probe, _, _ = replay_purchases(events, start=None)
    def held_before(r):
        day = r.timestamp.tz_convert(None).normalize()
        before = probe.loc[:day - pd.Timedelta(days=1), r.ticker] if r.ticker in probe else []
        return len(before) > 0 and before.iloc[-1] > 1e-9
    splits = candidates[[held_before(r) for _, r in candidates.iterrows()]].reset_index(drop=True)
    units, replay, opening_sales = replay_purchases(events, start=None, splits=splits)
    units.to_csv(out / "quantities.csv")
    replay.to_csv(out / "replayed_trades.csv", index=False)
    splits.to_csv(out / "corporate_splits.csv", index=False)

    fx = {c: read_bars(cache / f"GBP{c}=X.csv").Close.reindex(units.index).ffill(limit=7)
          for c in ["USD", "EUR", "CAD"]}
    ibkr = ibkr_closes(root).reindex(units.index)
    # Price packets: the per-instrument IBKR series, already on the broker's quote units and
    # already checked against Yahoo (see cache_ibkr_personal.py). Used first where present.
    packet_dir = root / "data/processed/price_packets"
    packets = (json.loads((packet_dir / "manifest.json").read_text(encoding="utf-8"))["instruments"]
               if (packet_dir / "manifest.json").exists() else {})
    prices, adjusted, sources, selected_sources, ibkr_report = {}, {}, {}, {}, {}
    for symbol in units:
        available = [(m[symbol].get("rows", 0), str(folder), folder, m[symbol])
                     for folder, m in source_manifests.items()
                     if m.get(symbol, {}).get("rows", 0) >= MIN_BARS]
        if not available:
            continue
        # Retrying a listing must not discard the longer history already cached for the
        # same verified instrument. Prefer coverage; newer cache wins ties (split repairs).
        _, _, folder, info = max(available, key=lambda x: (x[0], x[1]))
        selected_sources[symbol] = {**info, "file": (folder / f"{symbol}.csv").relative_to(root).as_posix()}
        bars = read_bars(folder / f"{symbol}.csv").reindex(units.index)
        currency = info["quote_currency"]
        divisor = 100.0 if currency == "GBX" else 1.0 if currency == "GBP" else fx[currency]
        y_traded = bars["As traded close"]
        y_adj = bars.get("Split adjusted close", bars.Close)
        traded, adj = y_traded.copy(), y_adj.copy()
        src = pd.Series(np.where(y_adj.notna(), "yahoo", ""), index=units.index, dtype=object)
        # IBKR first: the instrument's packet if its IBKR part passed the check there.
        pk = packets.get(symbol, {})
        if pk.get("ibkr_used") and pk.get("days_ibkr") and (packet_dir / f"{symbol}.csv").exists():
            ib = pd.read_csv(packet_dir / f"{symbol}.csv", index_col="Date",
                             parse_dates=True)["ibkr_close"].reindex(units.index)
            factor = (y_traded / y_adj).ffill().bfill().fillna(1.0)
            adj = ib.combine_first(y_adj)
            traded = (ib * factor).combine_first(y_traded)
            src = src.where(ib.isna(), "ibkr")
            ibkr_report[symbol] = {"days": int(ib.notna().sum()), "used": True,
                                   "median_gap": pk.get("median_gap"), "source": "price packet"}
        # Without a packet: the repo's TWS pulls, for the same plain US listing only, and only
        # if they agree with Yahoo.
        elif (currency == "USD" and info.get("source_symbol") == symbol and symbol in ibkr
                and ibkr[symbol].notna().any()):
            ib = ibkr[symbol]
            gap = (ib / y_adj - 1).abs().dropna()
            ibkr_report[symbol] = {"days": int(ib.notna().sum()),
                                   "median_gap": float(gap.median()) if len(gap) else None,
                                   "max_gap": float(gap.max()) if len(gap) else None}
            if len(gap) and gap.median() < IBKR_AGREEMENT:
                # IBKR's bars are split-adjusted; the as-traded close re-applies the split
                # factor Yahoo's two columns imply for that day (1.0 on most days).
                factor = (y_traded / y_adj).ffill().bfill().fillna(1.0)
                adj = ib.combine_first(y_adj)
                traded = (ib * factor).combine_first(y_traded)
                src = src.where(ib.isna(), "ibkr")
                ibkr_report[symbol]["used"] = True
            else:
                ibkr_report[symbol]["used"] = False
        prices[symbol] = traded / divisor
        adjusted[symbol] = adj / divisor
        sources[symbol] = src
    # Delisted instruments: their own latest fill price, converted to GBP, while held.
    trades = events[events.Action.isin(["Market buy", "Limit buy", "Market sell", "Limit sell"])].copy()
    trades["Date"] = pd.to_datetime(trades["Time (UTC)"], utc=True).dt.tz_convert(None).dt.normalize()
    execution_marked = [s for s in units if s not in prices]
    for symbol in execution_marked:
        t = trades[trades.Ticker.eq(symbol)]
        last_fill = t.groupby("Date")["Price / share"].last().reindex(units.index).ffill()
        currency = t["Currency (Price / share)"].iloc[0]
        divisor = 100.0 if currency == "GBX" else 1.0 if currency == "GBP" else fx[currency]
        prices[symbol] = adjusted[symbol] = last_fill / divisor
        sources[symbol] = pd.Series(np.where(last_fill.notna(), "execution", ""), index=units.index,
                                    dtype=object)
    prices = pd.DataFrame(prices, index=units.index)
    adjusted = pd.DataFrame(adjusted, index=units.index)
    sources = pd.DataFrame(sources, index=units.index)
    # The benchmark is converted to the SAME base currency as the personal portfolio. IBKR's
    # SPY first, the cache's Yahoo SPY for any gap, like every other instrument.
    spy = read_bars(cache / "SPY.csv").Close.reindex(units.index)
    if "SPY" in ibkr:
        spy = ibkr["SPY"].combine_first(spy)
    adjusted["SPY"] = spy.ffill(limit=7) / fx["USD"]
    _, _, _, original_gaps = value_holdings(units, prices)
    # ALAG has the same November data gap in its London, Paris and Swiss listings. Preserve
    # the actual position with an EXPLICIT stale last-close mark; do not drop it from weights
    # or replace it with another fund. All other unpriced holdings still fail validation.
    stale = {}
    valuation_prices = prices.copy()
    for symbol in ["ALAG"]:
        if symbol in prices and original_gaps[symbol].any() and prices[symbol].notna().any():
            last = prices[symbol].last_valid_index()
            stale[symbol] = {"last_close": str(last.date()), "days_carried": int((units.index[-1] - last).days),
                             "affected_days": int(original_gaps[symbol].sum())}
            valuation_prices[symbol] = prices[symbol].ffill()
            sources[symbol] = sources[symbol].where(prices[symbol].notna(), "stale")
    values, weights, total, missing = value_holdings(units, valuation_prices)
    prices.to_csv(out / "prices_gbp.csv")
    adjusted.to_csv(out / "return_prices_gbp.csv")
    sources.to_csv(out / "price_sources.csv")
    values.to_csv(out / "values_gbp.csv")
    weights.to_csv(out / "weights.csv")
    summary = pd.DataFrame({"Holdings value (GBP)": total,
                            "Unpriced holdings": missing.sum(axis=1),
                            "Holdings": units.gt(1e-8).sum(axis=1)})
    summary.to_csv(out / "portfolio_summary.csv")
    source_dates = pd.DataFrame({symbol: pd.Series(prices.index.where(prices[symbol].notna()),
                                                  index=prices.index).ffill()
                                for symbol in prices})
    source_dates.to_csv(out / "price_dates.csv")

    # ---- The order and book ledger (project-standard Order / Fill / Book) ------------------
    fx_rates = {c: read_bars(cache / f"GBP{c}=X.csv").Close for c in ["USD", "EUR", "CAD"]}
    orders = build_orders(events, fx_rates=fx_rates)
    (out / "orders.json").write_text(json.dumps(orders, indent=2) + "\n", encoding="utf-8")
    # The ledger applies EVERY split: the export's own close/open pairs (ratio = open / close
    # units) and the ones added from the price source above.
    pairs = events[events.Action.isin(["Stock split close", "Stock split open"])].copy()
    pairs["timestamp"] = pd.to_datetime(pairs["Time (UTC)"], utc=True)
    pivot = pairs.pivot_table(index=["Ticker", "timestamp"], columns="Action",
                              values="No. of shares", aggfunc="sum").reset_index()
    export_splits = pd.DataFrame({"ticker": pivot.Ticker, "timestamp": pivot.timestamp,
                                  "ratio": pivot["Stock split open"] / pivot["Stock split close"],
                                  "source": "broker export"})
    ledger = replay_book(events, valuation_prices.ffill(limit=7), units.index,
                         splits=pd.concat([export_splits, splits], ignore_index=True),
                         fx_rates=fx_rates)
    ledger["fills"].to_csv(out / "fills.csv", index=False)
    ledger["book"].to_csv(out / "book_ledger.csv")
    ledger["realised"].to_csv(out / "realised_gbp.csv")
    ledger["unrealised"].to_csv(out / "unrealised_gbp.csv")
    ledger["avg_cost"].to_csv(out / "avg_cost_gbp.csv")
    # run.json (plan 10-07): the same "what produced this run" record every saved run carries,
    # so the personal folder reads like any simulator run's folder.
    (out / "run.json").write_text(json.dumps({
        "name": "Personal portfolio", "source": "broker CSV exports, data/raw/portfolio history/",
        "base_currency": "GBP", "first_bar": str(ledger["book"].index[0].date()),
        "last_bar": str(ledger["book"].index[-1].date()), "bars": int(len(ledger["book"])),
        "fills": int(len(ledger["fills"])),
        "files": {"orders": "orders.json", "fills": "fills.csv", "totals": "book_ledger.csv",
                  "units": "quantities.csv", "avg_cost": "avg_cost_gbp.csv",
                  "price": "prices_gbp.csv", "value": "values_gbp.csv",
                  "realised": "realised_gbp.csv", "unrealised": "unrealised_gbp.csv"}},
        indent=2) + "
", encoding="utf-8")

    # Count each source over HELD days only: a price on a day nothing was held values nothing.
    held_mask = units.reindex(columns=sources.columns).fillna(0).gt(1e-9)
    used = sources.where(held_mask).stack()
    used = used[used.ne("")]
    report = {"scope": "Every execution from the account's first event; cash excluded",
              "first_day": str(units.index[0].date()), "base_currency": "GBP",
              "price_cache": cache.relative_to(root).as_posix(),
              "return_method": "Previous-day post-trade invested-asset weights times split-adjusted GBP price returns; excludes cash, dividends, fees and intraday execution effects.",
              "price_source_rule": "ibkr first (same plain US listing, median gap < 1%), yahoo for every other day, execution-price marks where no usable public history exists, ALAG stale carry",
              "price_source_counts": {str(k): int(v) for k, v in used.value_counts().items()},
              "ibkr_checks": ibkr_report,
              "execution_price_marked": execution_marked,
              "splits_added_from_price_source": splits.assign(timestamp=splits.timestamp.astype(str)).to_dict("records"),
              "opening_sales_excluded": opening_sales,
              "ledger_excess_sales": ledger["excluded"],
              "realised_pnl_gbp": float(ledger["book"]["Realised P&L (GBP)"].iloc[-1]),
              "unrealised_pnl_gbp": float(ledger["book"]["Unrealised P&L (GBP)"].iloc[-1]),
              "orders": len(orders["orders"]),
              "unpriced_held_days": int(missing.any(axis=1).sum()),
              "unpriced_symbols": missing.columns[missing.any()].tolist(),
              "last_holdings": int(units.iloc[-1].gt(1e-8).sum()),
              "last_value_gbp": None if pd.isna(total.iloc[-1]) else float(total.iloc[-1]),
              "stale_prices": stale,
              "all_prices_complete": not bool(original_gaps.any().any()),
              "sources": selected_sources}
    (out / "rebuild_report.json").write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    if missing.any().any():
        print(json.dumps({k: v for k, v in report.items() if k != "sources"}, indent=2, default=str))
        raise ValueError("Replayed holdings saved, but held-price gaps must be resolved before registering performance")
    path = root / "config/console_portfolios.yaml"
    original = path.read_text(encoding="utf-8")
    saved = yaml.safe_load(original)
    rel = out.relative_to(root).as_posix()
    status = (f"Actual buys/sells since the account opened ({units.index[0]:%d %b %Y}). Cash excluded. "
              "Chart shows holdings-weighted price return; realised/unrealised are GBP average-cost book P&L.")
    if stale:
        status += " Stale price: " + "; ".join(f"{s} last close {v['last_close']}" for s, v in stale.items()) + ". Recent valuation is estimated."
    saved["portfolios"]["Personal portfolio"] = {
        "weights_file": f"{rel}/weights.csv", "prices_file": f"{rel}/return_prices_gbp.csv",
        "holdings_file": f"{rel}/quantities.csv", "history_file": f"{rel}/transactions.csv",
        "currency": "GBP", "status": status}
    header = "\n".join(line for line in original.splitlines() if line.startswith("#")) + "\n"
    path.write_text(header + yaml.safe_dump(saved, sort_keys=False), encoding="utf-8")
    path = root / "config/console_views.yaml"
    original = path.read_text(encoding="utf-8")
    saved = yaml.safe_load(original)
    for view in saved["views"]:
        if view["name"] == "Personal portfolio":
            view.update(mode="compare", group="ticker", units="pct", series=None, compare=["SPY"], range="All")
    header = "\n".join(line for line in original.splitlines() if line.startswith("#")) + "\n"
    path.write_text(header + yaml.safe_dump(saved, sort_keys=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("sources", "ibkr_checks")}, indent=2, default=str))


if __name__ == "__main__":
    main()
