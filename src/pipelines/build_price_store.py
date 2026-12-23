"""SHARED PRICE STORE (plan .claude/plans/shared-price-store.md) — one date x ticker panel per source.

    python -m pipelines.build_price_store            # needs TWS (paper 7497) running
    python -m pipelines.build_price_store --resume   # finish the newest interrupted pull
    python -m pipelines.build_price_store --panels   # rebuild the panels only, no network

WHY
---
Until 2026-12-08 every study and console view kept its own price panel (prices_energy,
prices_hedge_rotation, console_prices_*, ...) and the personal-account packets stopped at IBKR's
5-year pull. This pulls EVERY instrument the project uses, once, as far back as each source
serves it, into one place any portfolio can read.

WHAT IT WRITES
--------------
  data/raw/market/price_store_<stamp>/ibkr/<TICKER>.csv    raw IBKR daily bars, as IBKR sent them
  data/raw/market/price_store_<stamp>/yahoo/<TICKER>.csv   raw Yahoo daily bars (period="max")
  data/raw/market/price_store_<stamp>/manifest.json        per ticker: listing, rows, span, errors
  data/processed/price_store/ibkr_close.parquet            Date x ticker
  data/processed/price_store/yahoo_close.parquet           Date x ticker
  data/processed/price_store/combined_close.parquet        Date x ticker (the series to use)
  data/processed/price_store/source.parquet                Date x ticker: ibkr / yahoo / ""
  data/processed/price_store/manifest.json                 per ticker: listing + merge check

data/raw stays append-only: every pull is a new stamped folder; the panels read the newest.

UNIVERSE
--------
The union of the personal-account instruments (price packet manifest), the Trading 212 pie
(config/contract_map.yaml), config/asset_universe.yaml (universe and portfolios), the console's
saved portfolios (config/console_portfolios.yaml) and the long-history / energy study legs.
A ticker known to the personal account keeps THAT listing (its conId and Yahoo symbol), so
"GOLD" here is the gold ETC the account traded, not the US miner.

MERGE: portutils.ingestion.price_store.merge_closes, the same rule as the price packets.

Side effects (TWS, network, files) are why this is a pipeline; nothing here touches an order.
"""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from portutils.ingestion.price_store import IBKR_ALWAYS, IBKR_WRONG_LISTING, drop_spikes, merge_closes, wide, yahoo_split_adjusted
from portutils.utils.config import PROJECT_ROOT

ROOT = Path(PROJECT_ROOT)
MARKET = ROOT / "data/raw/market"
STORE = ROOT / "data/processed/price_store"
# Port 7497 = paper TWS; a client id no other script uses (refresh 171, packets 173 ...).
HOST, PORT, CLIENT_ID = "127.0.0.1", 7497, 174
# Durations tried in turn: IBKR serves a whole daily history in one request for most listings
# (history.py's probe: SPY back to 1993 in one "25 Y" page); a listing that refuses the long
# window is retried shorter rather than lost.
DURATIONS = ("25 Y", "10 Y", "5 Y")
# Legs of the long-history and energy studies that no config file lists as a ticker.
EXTRA = {"SMH": {}, "XLE": {}}
# IBKR primary exchange -> Yahoo suffix, for a ticker the personal account never traded.
EXCHANGE_SUFFIX = {"LSE": ".L", "LSEETF": ".L", "IBIS": ".DE", "IBIS2": ".DE", "GETTEX": ".DE",
                   "FWB": ".DE", "AEB": ".AS", "SBF": ".PA", "EBS": ".SW", "BVME": ".MI"}


def _yaml(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def universe() -> dict:
    # ============================================================================
    # EVERY TICKER THE PROJECT USES, with what is known about its listing:
    #   con_id / primary_exchange / currency  the IBKR listing, when already resolved
    #   yahoo                                 the Yahoo symbol, when already verified
    #   yahoo_cache                           a currency-normalised Yahoo series to reuse
    # Later sources never overwrite a listing an earlier one already knows: the personal
    # account's own listing comes first because it is the one actually traded.
    # ============================================================================
    out: dict[str, dict] = {}

    def put(ticker, **info):
        # Keep what is known; fill only the gaps from this source.
        cur = out.setdefault(str(ticker), {})
        for k, v in info.items():
            if v is not None and cur.get(k) is None:
                cur[k] = v

    # 1. Personal-account instruments: the packets' resolved IBKR listing and Yahoo symbol.
    packets = json.loads((ROOT / "data/processed/price_packets/manifest.json").read_text(encoding="utf-8"))
    ycache = Path(ROOT / packets["yahoo_cache"]) if packets.get("yahoo_cache") else None
    ymeta = json.loads((ycache / "manifest.json").read_text(encoding="utf-8")) if ycache else {}
    for t, e in packets["instruments"].items():
        lst = e.get("ibkr_listing") or {}
        # A Yahoo series the cache CONVERTED into the broker's currency (an alternate listing)
        # cannot be re-pulled in those units, so the cache's own series is reused for it.
        normalised = (ymeta.get(t) or {}).get("normalised_to_broker_currency")
        put(t, con_id=lst.get("con_id"), primary_exchange=lst.get("primary_exchange"),
            currency=lst.get("currency"), yahoo=e.get("yahoo_listing"), isin=e.get("isin"),
            yahoo_cache=str(ycache / f"{t}.csv") if normalised else None, origin="personal account")
    # 2. The Trading 212 pie's resolved IBKR listings.
    for t, c in (_yaml(ROOT / "config/contract_map.yaml").get("contracts") or {}).items():
        put(t, con_id=c.get("con_id"), primary_exchange=c.get("primary_exchange"),
            currency=c.get("currency"), origin="T212 pie")
    # 2b. Listings the paper account has actually sent orders for (BARC, HSBA, CSPX, LNG ...):
    # their conId is the exact listing IBKR accepted, where the configs give only a symbol.
    paper = ROOT / "data/processed/saved_portfolios/paper/orders.json"
    if paper.exists():
        for o in json.loads(paper.read_text(encoding="utf-8")).get("orders", {}).values():
            m = o.get("metadata") or {}
            if m.get("sec_type") == "STK" and m.get("con_id"):
                put(m["symbol"], con_id=m["con_id"], currency=m.get("currency"), origin="paper orders")
    # 3. The asset universe and its portfolios, with any hand-set contract override.
    au = _yaml(ROOT / "config/asset_universe.yaml")
    overrides = (_yaml(ROOT / "config/settings.yaml").get("live_trading") or {}).get("contract_overrides") or {}
    for t in list((au.get("universe") or {})) + [t for w in (au.get("portfolios") or {}).values()
                                                 for t in (w or {})]:
        o = overrides.get(t, {})
        put(t, primary_exchange=o.get("primary_exchange"), currency=o.get("currency"),
            origin="asset_universe.yaml")
    # 4. The console's saved portfolios (target weights only; weights files are book exports).
    for p in (_yaml(ROOT / "config/console_portfolios.yaml").get("portfolios") or {}).values():
        for t in (p.get("targets") or {}):
            put(t, origin="console_portfolios.yaml")
    # 5. Study legs no config lists.
    for t in EXTRA:
        put(t, origin="long-history / energy studies")
    return dict(sorted(out.items()))


def ibkr_contract(t, info):
    # ============================================================================
    # THE IBKR CONTRACT for a ticker: by conId when the listing is already resolved (exact,
    # whatever the symbol clashes), else symbol + currency + primary exchange, defaulting to
    # a US stock on SMART, which is what a bare ticker in the configs means.
    # ============================================================================
    from ibapi.contract import Contract
    c = Contract()
    c.exchange = "SMART"
    if info.get("con_id"):
        c.conId = int(info["con_id"])
        return c
    c.symbol, c.secType = t, "STK"
    c.currency = info.get("currency") or "USD"
    if info.get("primary_exchange"):
        c.primaryExchange = info["primary_exchange"]
    return c


def pull_ibkr(folder, uni, manifest, path):
    # ============================================================================
    # ONE TWS SESSION: each ticker's longest daily TRADES history, paced (0.5 s) to stay
    # inside IBKR's historical-data limits. A failure is recorded and the loop goes on; the
    # manifest is written after every ticker so --resume can finish an interrupted pull.
    # ============================================================================
    from portutils.ingestion.ibkr_requests import IBApp, connect_ib, disconnect_ib, get_historical_bars
    (folder / "ibkr").mkdir(parents=True, exist_ok=True)
    app = IBApp()
    connect_ib(app, host=HOST, port=PORT, client_id=CLIENT_ID)
    try:
        for t, info in uni.items():
            entry = manifest.setdefault(t, {})
            if "ibkr_rows" in entry:
                continue   # pulled in an earlier, interrupted run of this folder
            errors = []
            for duration in DURATIONS:
                try:
                    bars = get_historical_bars(app, ibkr_contract(t, info), duration, "1 day",
                                               what_to_show="TRADES", use_rth=1, end="", timeout=120)
                    if not bars:
                        raise LookupError("IBKR returned no daily bars")
                    frame = pd.DataFrame(bars)
                    frame["Date"] = pd.to_datetime(frame["datetime"].astype(str).str[:8], format="%Y%m%d")
                    frame = frame.drop(columns=["datetime"]).set_index("Date").sort_index()
                    frame.to_csv(folder / "ibkr" / f"{t}.csv")
                    entry.update(ibkr_rows=len(frame), ibkr_first=str(frame.index.min().date()),
                                 ibkr_last=str(frame.index.max().date()), ibkr_duration=duration)
                    entry.pop("ibkr_error", None)
                    print(f"IBKR OK {t}: {len(frame)} bars from {entry['ibkr_first']} ({duration})", flush=True)
                    break
                except Exception as exc:
                    errors.append(f"{duration}: {type(exc).__name__}: {str(exc)[:160]}")
                    time.sleep(0.5)
            else:
                # Every duration failed: record why, and mark it done so --resume skips it.
                entry.update(ibkr_rows=0, ibkr_error=" | ".join(errors))
                print(f"IBKR MISSING {t}: {errors[-1]}", flush=True)
            path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            time.sleep(0.5)
    finally:
        disconnect_ib(app)


def pull_ibkr_older(folder, uni, manifest, path):
    # ============================================================================
    # PAST IBKR'S 25-YEAR WINDOW. A "25 Y" request that comes back starting right at the window's
    # edge (53 tickers on 2026-12-08 all began 2001-12-14) means IBKR may hold more: ask again
    # for the 25 years ENDING at that first bar, and repeat until a page brings nothing new.
    # Each older page is its own raw file, <TICKER>__to_<date>.csv, so the first pull's file
    # is never rewritten (data/raw is append-only); build_panels stitches them.
    # ============================================================================
    from portutils.ingestion.ibkr_requests import IBApp, connect_ib, disconnect_ib, get_historical_bars
    edge = pd.Timestamp(datetime.now()) - pd.DateOffset(years=25) + pd.Timedelta(days=40)
    todo = [t for t, e in manifest.items() if e.get("ibkr_duration") == "25 Y"
            and e.get("ibkr_first") and pd.Timestamp(e["ibkr_first"]) <= edge
            and not e.get("ibkr_older_done") and t in uni]
    if not todo:
        return
    app = IBApp()
    connect_ib(app, host=HOST, port=PORT, client_id=CLIENT_ID)
    try:
        for t in todo:
            entry = manifest[t]
            first = pd.Timestamp(entry["ibkr_first"])
            for _ in range(4):
                try:
                    # End the request at the first bar already held (UTC dash form).
                    bars = get_historical_bars(app, ibkr_contract(t, uni[t]), "25 Y", "1 day",
                                               what_to_show="TRADES", use_rth=1,
                                               end=first.strftime("%Y%m%d-00:00:00"), timeout=120)
                except Exception as exc:
                    entry["ibkr_older_error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
                    break
                if not bars:
                    break
                frame = pd.DataFrame(bars)
                frame["Date"] = pd.to_datetime(frame["datetime"].astype(str).str[:8], format="%Y%m%d")
                frame = frame.drop(columns=["datetime"]).set_index("Date").sort_index()
                frame = frame[frame.index < first]
                if frame.empty:
                    break   # nothing before what is already held: IBKR's history starts here
                frame.to_csv(folder / "ibkr" / f"{t}__to_{first.date()}.csv")
                first = frame.index.min()
                entry["ibkr_first"] = str(first.date())
                entry["ibkr_rows"] = int(entry.get("ibkr_rows", 0)) + len(frame)
                print(f"IBKR OLDER {t}: +{len(frame)} bars, now from {first.date()}", flush=True)
                time.sleep(0.5)
            entry["ibkr_older_done"] = True
            path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            time.sleep(0.5)
    finally:
        disconnect_ib(app)


def yahoo_symbol(t, info):
    """The Yahoo symbol: the verified one when known, else ticker + the listing's suffix."""
    if info.get("yahoo"):
        return info["yahoo"]
    suffix = EXCHANGE_SUFFIX.get(info.get("primary_exchange") or "")
    # A GBP line with no known exchange is a London listing (BARC, HSBA): Yahoo's ".L".
    if suffix is None and info.get("currency") == "GBP":
        suffix = ".L"
    return t + (suffix or "")


def pull_yahoo_one(t, info, folder):
    # ============================================================================
    # ONE TICKER'S YAHOO HISTORY, period="max". Close with auto_adjust=False is split-
    # adjusted but not dividend-adjusted, matching IBKR's TRADES bars. A series the personal
    # cache converted into the broker's currency is copied from the cache instead.
    # ============================================================================
    import yfinance as yf
    out = folder / "yahoo" / f"{t}.csv"
    if info.get("yahoo_cache") and Path(info["yahoo_cache"]).exists():
        bars = pd.read_csv(info["yahoo_cache"], index_col="Date", parse_dates=True)
        close = bars.get("Split adjusted close", bars.get("Close"))
        close.rename("Close").to_frame().to_csv(out)
        return t, {"yahoo_symbol": "personal cache (currency-normalised)", "yahoo_rows": len(close),
                   "yahoo_first": str(close.index.min().date()), "yahoo_last": str(close.index.max().date())}
    sym = yahoo_symbol(t, info)
    try:
        bars = yf.Ticker(sym).history(period="max", auto_adjust=False)
        if bars is None or bars.empty:
            raise LookupError("Yahoo returned no bars")
        # Yahoo stamps daily bars at the exchange's midnight; keep the calendar date only.
        bars.index = pd.DatetimeIndex(bars.index.tz_localize(None).normalize(), name="Date")
        bars.to_csv(out)
        return t, {"yahoo_symbol": sym, "yahoo_rows": len(bars),
                   "yahoo_first": str(bars.index.min().date()), "yahoo_last": str(bars.index.max().date())}
    except Exception as exc:
        return t, {"yahoo_symbol": sym, "yahoo_rows": 0,
                   "yahoo_error": f"{type(exc).__name__}: {str(exc)[:160]}"}


def pull_yahoo(folder, uni, manifest, path):
    # Eight at a time: Yahoo is HTTP, so threads overlap the waiting; more invites throttling.
    (folder / "yahoo").mkdir(parents=True, exist_ok=True)
    todo = {t: i for t, i in uni.items() if "yahoo_rows" not in manifest.get(t, {})}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for t, entry in pool.map(lambda kv: pull_yahoo_one(kv[0], kv[1], folder), todo.items()):
            manifest.setdefault(t, {}).update(entry)
            print(f"YAHOO {'OK' if entry['yahoo_rows'] else 'MISSING'} {t}: "
                  f"{entry.get('yahoo_first', entry.get('yahoo_error'))}", flush=True)
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def build_panels():
    # ============================================================================
    # THE FOUR PANELS from the newest pull: each ticker merged by merge_closes (the packets'
    # rule), then laid side by side as Date x ticker.
    # ============================================================================
    pulls = sorted(MARKET.glob("price_store_*/manifest.json"))
    if not pulls:
        raise SystemExit("no price_store_* pull yet: run without --panels first")
    folder = pulls[-1].parent
    raw = json.loads(pulls[-1].read_text(encoding="utf-8"))
    uni = universe()
    frames, index = {}, {}
    for t in sorted(raw):
        ib_path, y_path = folder / "ibkr" / f"{t}.csv", folder / "yahoo" / f"{t}.csv"
        ib, ib_spikes = None, 0
        if ib_path.exists():
            # The first pull's file plus any older pages (pull_ibkr_older); where two overlap,
            # the first pull's bar is kept.
            parts = [ib_path] + sorted((folder / "ibkr").glob(f"{t}__to_*.csv"))
            ib = pd.concat([pd.read_csv(f, index_col="Date", parse_dates=True)["close"] for f in parts])
            ib = ib[~ib.index.duplicated(keep="first")].sort_index()
            # IBKR can carry a lone bar on a day Yahoo has none (a US holiday: AAPL, ORLY and SBUX
            # on 2005-02-21, at the pre-split price), which no day check can catch: drop it.
            ib, ib_spikes = drop_spikes(ib)
        yh, split_log, spikes = None, [], 0
        if y_path.exists():
            # Raw Yahoo bars stay as sent; the split adjustment Yahoo skipped is applied here.
            yh, split_log = yahoo_split_adjusted(pd.read_csv(y_path, index_col="Date", parse_dates=True))
            # Then the one-day bad prints old Yahoo history carries (see drop_spikes).
            yh, spikes = drop_spikes(yh)
        # A ticker whose IBKR contract is another security counts as no IBKR data (2026-12-19).
        frame, check = merge_closes(ib, yh, ibkr_listing_ok=t not in IBKR_WRONG_LISTING)
        # A last pass over the merged series: a lone close both neighbours disagree with is a
        # bad print whichever source gave it (AAPL's IBKR-only bar on the 2005-02-21 holiday).
        cleaned, merged_spikes = drop_spikes(frame["combined_close"])
        if merged_spikes:
            gone = frame.index.difference(cleaned.index)
            frame.loc[gone, "combined_close"] = np.nan
            frame.loc[gone, "source"] = ""
            check["combined_spikes_dropped"] = merged_spikes
        frames[t] = frame
        index[t] = {**{k: uni.get(t, {}).get(k) for k in ("origin", "isin", "con_id", "primary_exchange",
                                                         "currency")},
                    **raw[t], **check}
        if split_log:
            index[t]["yahoo_splits"] = split_log
        if spikes:
            index[t]["yahoo_spikes_dropped"] = spikes
        if ib_spikes:
            index[t]["ibkr_spikes_dropped"] = ib_spikes
    STORE.mkdir(parents=True, exist_ok=True)
    for column in ("ibkr_close", "yahoo_close", "combined_close", "source"):
        panel = wide(frames, column)
        if column == "source":
            # Empty string where a ticker has no close that day, so every cell is a string.
            panel = panel.fillna("")
        panel.to_parquet(STORE / f"{column}.parquet")
    summary = {"pull": folder.relative_to(ROOT).as_posix(),
               "built": datetime.now().isoformat(timespec="seconds"),
               # The rule text follows merge_closes: IBKR always since 2026-12-19 (user).
               "rule": ("combined_close = ibkr_close wherever IBKR has a close (disagreements with "
                        "Yahoo are flagged, not overruled), else yahoo_close; Yahoo's quote units"
                        if IBKR_ALWAYS else
                        "combined_close = ibkr_close where IBKR has a close and agrees with Yahoo "
                        "(median gap < 1%), else yahoo_close; both split-adjusted, Yahoo's quote units"),
               "instruments": index}
    (STORE / "manifest.json").write_text(json.dumps(summary, indent=2, default=str) + "\n", encoding="utf-8")
    combined = pd.read_parquet(STORE / "combined_close.parquet")
    print(f"STORE {combined.shape[1]} tickers x {combined.shape[0]} days, "
          f"{combined.index.min().date()} to {combined.index.max().date()}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--panels", action="store_true", help="rebuild the panels only (no network)")
    parser.add_argument("--resume", action="store_true",
                        help="continue the newest price_store_* folder instead of a new one")
    args = parser.parse_args()
    if not args.panels:
        pulls = sorted(MARKET.glob("price_store_*"))
        if args.resume and pulls:
            folder = pulls[-1]
        else:
            folder = MARKET / f"price_store_{datetime.now():%Y%m%d_%H%M%S}"
            folder.mkdir(parents=True)
        path = folder / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        uni = universe()
        print(f"UNIVERSE {len(uni)} tickers", flush=True)
        pull_yahoo(folder, uni, manifest, path)
        pull_ibkr(folder, uni, manifest, path)
        pull_ibkr_older(folder, uni, manifest, path)
    build_panels()


if __name__ == "__main__":
    main()
