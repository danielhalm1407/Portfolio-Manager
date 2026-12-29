"""LONG HISTORY (11-03, 2026-12-26) — SPY and implied volatility as far back as free sources go.

    python -m pipelines.build_long_history --fetch      # pull every source into a new raw folder
    python -m pipelines.build_long_history              # rebuild the panels from the newest folder
    <env with OpenBB>/python src/pipelines/build_long_history.py --openbb <raw folder>

WHY A SEPARATE FILE
-------------------
The shared price store holds real instruments, each from IBKR with Yahoo filling the gaps. The series
here are longer, and part of each comes from a RELATED index and not from the instrument itself. They
sit in the same folder as their own instruments, so nothing that reads the store can pick one up by
accident. The store's own files are never touched.

WHAT IT WRITES, beside the store in ``data/processed/price_store/``
  long_history_close.parquet      Date x series
  long_history_source.parquet     Date x series: where that day's value came from
  long_history_manifest.json      per series: joins, and how the sources agree where they overlap

THE CHAINED SERIES (``*_LONG``), each traced backwards by daily returns (``ingestion.backfill``)
  SPY_LONG     IBKR's SPY, then Yahoo's S&P 500 index to July 1962, then Schwert's daily series
  VIX_LONG     Cboe's VIX, then VXO, the original index on the S&P 100
  SPY_IV_LONG  IBKR's implied volatility for SPY, then VIX_LONG
  QQQ_IV_LONG  IBKR's implied volatility for QQQ, then VXN, the Nasdaq-100 index

CHOICES MADE ON WHAT THE CHECKS SHOWED (2026-12-26)
  - Yahoo's index has bad prints before 1962: 97 days between 1928 and 1962 move at least half a point
    differently from Schwert, the worst by 11 points in April 1935 and back again the next day.
    Schwert is therefore used up to the day his series ends.
  - FRED's VXO runs a day late through most of February 1993. Cboe's own files are used, and FRED only
    after they stop in January 2021.
  - The first SPY close in ``prices_long_history.parquet`` (29 January 1993) is Yahoo's
    dividend-adjusted 24.05 and not 43.94. It is replaced here, and two days IBKR never served are filled.
  - The IBKR implied volatilities hold a few bad prints. They are listed in the manifest and not changed.

VOLATILITY IS IN POINTS (18.0) FOR THE INDICES AND IN DECIMALS (0.18) FOR THE IBKR SERIES, as each
source quotes it. A chained series follows its newest source.

NOT FOR GIT. Schwert asks that his file is not passed on, and this repository is public. The raw
folder's ``schwert*`` files and every ``long_history_*`` output are listed in ``.gitignore``.

OpenBB collects from Cboe, FRED and others. It is pulled only as a check, and from an environment of
its own, so that its many dependencies cannot change the one the project runs in.
"""

import argparse
import io
import json
import sys
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
MARKET = ROOT / "data" / "raw" / "market"
STORE = ROOT / "data" / "processed" / "price_store"
PRICES = ROOT / "data" / "processed" / "prices_long_history.parquet"
IV = ROOT / "data" / "processed" / "iv_long_history.parquet"

CBOE = "https://cdn.cboe.com/api/global/us_indices/daily_prices/{}_History.csv"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"
FILES = {
    **{f"cboe_{s}.csv": CBOE.format(s) for s in ("VIX", "VIX3M", "SKEW", "VXN")},
    "cboe_VXO_1986_2003.xls": "https://cdn.cboe.com/resources/us/indices/vxoarchive.xls",
    "cboe_VXO_2004_2021.csv": "https://cdn.cboe.com/resources/us/indices/vxocurrent.csv",
    **{f"fred_{s}.csv": FRED.format(s) for s in ("VIXCLS", "VXOCLS", "VXNCLS", "VXVCLS", "DTB3")},
    "schwert_daily_1885_1962.zip": "https://www.billschwert.com/stkdatd.zip",
}
YAHOO = {"GSPC": "^GSPC", "VIX": "^VIX", "VXO": "^VXO", "SPY": "SPY"}


# ============================================================================
# FETCH — raw files, one new folder per pull
# ============================================================================
def fetch(folder=None):
    """Pull every source. ``folder`` completes an interrupted pull: files already there are kept."""
    folder = folder or MARKET / f"long_history_{datetime.now():%Y%m%d_%H%M%S}"
    folder.mkdir(parents=True, exist_ok=True)
    done = folder / "manifest.json"
    log = json.loads(done.read_text(encoding="utf-8"))["files"] if done.exists() else {}

    def get(item):
        name, url = item
        try:
            # A generic client name and no contact details. FRED drops a request that claims to be a browser.
            req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
            data = urllib.request.urlopen(req, timeout=60).read()
            (folder / name).write_bytes(data)
            return name, {"url": url, "bytes": len(data)}
        except Exception as e:  # noqa: BLE001  one missing source must not lose the others
            return name, {"url": url, "error": str(e)}
    with ThreadPoolExecutor(4) as pool:
        log.update(pool.map(get, [x for x in FILES.items() if not (folder / x[0]).exists()]))
    import yfinance as yf
    for name, symbol in YAHOO.items():
        if (folder / f"yahoo_{name}.csv").exists():
            continue
        # auto_adjust off: closes without dividends, the same basis as IBKR's TRADES bars.
        bars = yf.Ticker(symbol).history(period="max", auto_adjust=False)
        if len(bars):
            bars.to_csv(folder / f"yahoo_{name}.csv")
        log[f"yahoo_{name}.csv"] = {"symbol": symbol, "rows": len(bars)}
    (folder / "manifest.json").write_text(json.dumps(
        {"pulled": datetime.now().isoformat(timespec="seconds"), "files": log}, indent=1), encoding="utf-8")
    for name, entry in log.items():
        print(name, entry.get("error") or entry.get("bytes") or f"{entry.get('rows')} rows")
    return folder


def fetch_openbb(folder):
    """The volatility indices again, as OpenBB serves them. Needs OpenBB, so it runs elsewhere."""
    from openbb import obb
    folder = Path(folder)
    for provider, symbols in {"cboe": ("VIX", "VXO", "VXN", "SKEW"), "yfinance": ("^VIX", "^VXO", "^GSPC")}.items():
        for s in symbols:
            try:
                d = obb.index.price.historical(s, provider=provider, start_date="1885-01-01").to_df()
                d.to_csv(folder / f"openbb_{provider}_{s.strip('^')}.csv")
                print(provider, s, len(d), d.index[0], d.index[-1])
            except Exception as e:  # noqa: BLE001  a refusal is itself the answer
                print(provider, s, "FAILED:", str(e).splitlines()[0][:160])


# ============================================================================
# READ — each source as one clean series of closes
# ============================================================================
def _clean(s):
    s = pd.to_numeric(s, errors="coerce")
    s.index = pd.DatetimeIndex(pd.to_datetime(s.index, errors="coerce")).normalize()
    s = s[s.index.notna()].dropna().sort_index()
    return s[~s.index.duplicated(keep="last")]


def read_cboe(path):
    d = pd.read_csv(path)
    return _clean(d.set_index("DATE").iloc[:, -1])


def read_fred(path):
    return _clean(pd.read_csv(path, index_col=0).iloc[:, 0])


def read_yahoo(path):
    d = pd.read_csv(path, index_col=0)
    # The first ten characters are the exchange's own date, before any time zone can move it.
    d.index = d.index.astype(str).str[:10]
    return _clean(d["Close"])


def read_openbb(path):
    return _clean(pd.read_csv(path, index_col=0)["close"])


def read_vxo_cboe(folder):
    """Cboe's two VXO files joined: a workbook to 2003 and a CSV from 2004 to January 2021."""
    new = pd.read_csv(folder / "cboe_VXO_2004_2021.csv", header=None, names=list("dohlc"), skiprows=1, on_bad_lines="skip")
    new = _clean(new.set_index("d")["c"])
    try:
        old = pd.read_excel(folder / "cboe_VXO_1986_2003.xls", header=None)
    except ImportError:
        print("xlrd is not installed, so Cboe's VXO workbook to 2003 is not compared")
        return new
    old = old.dropna(subset=[0])
    return _clean(pd.concat([_clean(old.set_index(0)[4]), new]))


def read_schwert(path):
    """Capital gain returns, compounded to an index. The file also has returns with dividends, which are
    not used: SPY's and the index's closes leave dividends out."""
    with zipfile.ZipFile(path) as z:
        text = z.read(z.namelist()[0]).decode("latin-1")
    d = pd.read_fwf(io.StringIO(text), widths=[8, 10, 10, 10], header=None, names=["date", "total", "gain", "yield"])
    d.index = pd.to_datetime(d["date"].astype(str), format="%Y%m%d")
    return 100 * (1 + d["gain"].astype(float)).cumprod()


def spy_closes(saved, yahoo):
    """IBKR's SPY with Yahoo's plain close where IBKR has no day, or where the saved value is no close
    at all (more than 5% away). ``(closes, source)``."""
    both = pd.concat([saved.rename("ibkr"), yahoo.rename("yahoo")], axis=1)
    take = both["ibkr"].isna() | ((both["ibkr"] / both["yahoo"] - 1).abs() > 0.05)
    closes = both["ibkr"].where(~take, both["yahoo"])
    return closes, pd.Series("ibkr SPY", index=closes.index).mask(take, "yahoo SPY")


def suspect_days(iv, index, limit=0.25):
    """Days on which a ticker's implied volatility sits far from its own usual ratio to the index: more
    than ``limit`` away from the median of the forty days around it."""
    ratio = (iv * 100 / index).dropna()
    gap = ratio / ratio.rolling(41, center=True, min_periods=10).median() - 1
    return [{"day": str(d.date()), "iv": round(float(iv[d] * 100), 1), "index": round(float(index[d]), 1),
             "gap": round(float(g), 2)} for d, g in gap[gap.abs() > limit].items()]


# ============================================================================
# BUILD
# ============================================================================
def build(folder=None):
    from portutils.ingestion.backfill import chain_back, compare
    folder = folder or sorted(MARKET.glob("long_history_*"))[-1]
    iv = pd.read_parquet(IV)
    spy, spy_from = spy_closes(pd.read_parquet(PRICES)["SPY"].dropna(), read_yahoo(folder / "yahoo_SPY.csv"))
    gspc, schwert = read_yahoo(folder / "yahoo_GSPC.csv"), read_schwert(folder / "schwert_daily_1885_1962.zip")
    vix, vxn_cboe = read_cboe(folder / "cboe_VIX.csv"), read_cboe(folder / "cboe_VXN.csv")
    # Cboe's VXN file starts in 2009, so FRED's copy of it, from 2001, is used. They never differ.
    vxo_fred, vxn = read_fred(folder / "fred_VXOCLS.csv"), read_fred(folder / "fred_VXNCLS.csv")
    vxo = read_vxo_cboe(folder)
    late = vxo_fred[vxo_fred.index > vxo.index[-1]]
    vxo_from = pd.concat([pd.Series("cboe VXO", index=vxo.index), pd.Series("fred VXOCLS", index=late.index)])
    vxo_cboe, vxo = vxo, pd.concat([vxo, late])

    checks = {"SPY: IBKR against the S&P 500 index (Yahoo)": compare(spy, gspc),
              "S&P 500: Yahoo against Schwert": compare(gspc, schwert),
              "VIX: Cboe against FRED": compare(vix, read_fred(folder / "fred_VIXCLS.csv")),
              "VIX: Cboe against Yahoo": compare(vix, read_yahoo(folder / "yahoo_VIX.csv")),
              "VXO: FRED against Cboe": compare(vxo_fred, vxo_cboe),
              "VXN: FRED against Cboe": compare(vxn, vxn_cboe),
              "VXO against VIX, 1990 to 2021": compare(vxo, vix),
              "SPY implied volatility (IBKR) against VIX": compare(iv["SPY"].dropna() * 100, vix),
              "QQQ implied volatility (IBKR) against VXN": compare(iv["QQQ"].dropna() * 100, vxn)}
    ours = {"VIX": vix, "VXO": vxo, "VXN": vxn_cboe, "GSPC": gspc, "SKEW": read_cboe(folder / "cboe_SKEW.csv")}
    for path in sorted(folder.glob("openbb_*.csv")):
        checks[f"{path.stem.split('_')[-1]}: direct against {path.stem}"] = compare(ours[path.stem.split("_")[-1]], read_openbb(path))
    if (folder / "yahoo_VXO.csv").exists():
        checks["VXO: Cboe against Yahoo"] = compare(vxo, read_yahoo(folder / "yahoo_VXO.csv"))

    close, source, joins = {}, {}, {}

    def keep(name, series, label):
        close[name], source[name] = series, label if isinstance(label, pd.Series) else pd.Series(label, index=series.index)

    keep("SPX", gspc, "yahoo ^GSPC")
    keep("VIX", vix, "cboe VIX")
    keep("VXO", vxo, vxo_from)
    keep("VXN", vxn, "fred VXNCLS")
    keep("SKEW", ours["SKEW"], "cboe SKEW")
    keep("VIX3M", read_fred(folder / "fred_VXVCLS.csv"), "fred VXVCLS")
    keep("TBILL_3M", read_fred(folder / "fred_DTB3.csv"), "fred DTB3")

    def chain(name, newest, label, *older):
        # Oldest pair first, so that every label travels with its days.
        series, tag = older[-1]
        joins[name] = []
        for s, t in [*reversed(older[:-1]), (newest, label)]:
            series, tag, record = chain_back(s, series, t, tag)
            joins[name].append({"to": t if isinstance(t, str) else t.iloc[-1], **record})
        keep(name, series, tag)

    chain("SPY_LONG", spy, spy_from, (gspc[schwert.index[-1]:], "yahoo ^GSPC"), (schwert, "schwert"))
    chain("VIX_LONG", vix, "cboe VIX", (vxo, vxo_from))
    chain("SPY_IV_LONG", iv["SPY"].dropna(), "ibkr SPY IV", (vix, "cboe VIX"), (vxo, vxo_from))
    chain("QQQ_IV_LONG", iv["QQQ"].dropna(), "ibkr QQQ IV", (vxn, "fred VXNCLS"))

    panel, tags = pd.DataFrame(close).sort_index(), pd.DataFrame(source).sort_index()
    panel.index.name = tags.index.name = "Date"
    STORE.mkdir(parents=True, exist_ok=True)
    panel.to_parquet(STORE / "long_history_close.parquet")
    tags.to_parquet(STORE / "long_history_source.parquet")
    spans = {c: {"first": str(panel[c].first_valid_index().date()), "last": str(panel[c].last_valid_index().date()),
                 "days": int(panel[c].notna().sum()), "days_by_source": tags[c].value_counts().to_dict()} for c in panel}
    (STORE / "long_history_manifest.json").write_text(json.dumps(
        {"pull": folder.relative_to(ROOT).as_posix(), "built": datetime.now().isoformat(timespec="seconds"),
         "rule": "newest source kept as it is; earlier days traced back by the older source's daily returns",
         "series": spans, "joins": joins, "checks": checks,
         "suspect_days": {"SPY implied volatility": suspect_days(iv["SPY"], vix),
                          "QQQ implied volatility": suspect_days(iv["QQQ"], vxn)}}, indent=1), encoding="utf-8")
    return panel, tags, joins, checks


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--resume", action="store_true", help="fetch only what the newest raw folder lacks")
    ap.add_argument("--openbb", metavar="FOLDER")
    a = ap.parse_args()
    if a.openbb:
        fetch_openbb(a.openbb)
        sys.exit()
    panel, tags, joins, checks = build(fetch() if a.fetch else fetch(sorted(MARKET.glob("long_history_*"))[-1]) if a.resume else None)
    for c in panel:
        print(f"{c:12s} {panel[c].first_valid_index().date()} to {panel[c].last_valid_index().date()}  {panel[c].notna().sum():,} days")
    for name, c in checks.items():
        print(f"\n{name}\n  " + "  ".join(f"{k}={round(v, 5) if isinstance(v, float) else v}" for k, v in c.items()))
    for name, js in joins.items():
        for j in js:
            print(name, {k: v for k, v in j.items() if k != "overlap"})
