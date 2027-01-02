"""Side-effecting data layer for the console: reads price files, pulls fresh ones, writes theme edits.

Every panel reads through the functions here, never through a file path of its own. That is the
seam plan 10-02 promises: the day the watch list reads the live IBKR account instead of the demo
book, only this module changes — the layout and the pure maths in ``portutils.console`` do not.

Lives in ``app/`` rather than ``portutils`` because it touches disk and the network, and the repo
rule is that ``portutils`` stays import-safe.
"""

from __future__ import annotations

import functools
import json
import socket
from datetime import datetime
from pathlib import Path

import pandas as pd
import yaml

from portutils.console.suggestions import load_suggestions
from portutils.utils import config

ROOT = config.PROJECT_ROOT
MARKET_DIR = ROOT / "data" / "raw" / "market"
# The last hedge-sleeve pull (hedge_sleeves.py writes it). The default source until a Refresh
# has produced a newer console_prices_<stamp>.csv.
BASE_PRICES = MARKET_DIR / "portfolio_prices.csv"
XLE_PRICES = MARKET_DIR / "yfinance_XLE_daily.csv"
# The shared price store (plan shared-price-store.md): the console's default price source
# since 2026-12-13. combined_close is IBKR where it agrees with Yahoo, Yahoo elsewhere.
STORE_DIR = ROOT / "data" / "processed" / "price_store"
STORE_CLOSE = STORE_DIR / "combined_close.parquet"
DEMO_ORDERS = Path(__file__).resolve().parent / "demo" / "suggested_orders.yaml"

# Demo book: the hedge-sleeve weights on this notional, in USD.
DEMO_NOTIONAL = 1_000_000.0
DEMO_PORTFOLIO = "hedge_sleeves"

# TWS paper port and a client id no other script uses (rebalance_live 151, debug 161,
# log_positions 131), so a Refresh can run alongside them.
TWS_HOST, TWS_PORT, REFRESH_CLIENT_ID = "127.0.0.1", 7497, 171

# Lines that need a contract spec (non-US listing, or no market-data subscription) and so are
# left out of the quick Refresh pull. They keep showing "—" until the live account feed lands.
NON_US = {"BARC", "HSBA", "5MVL", "AINF", "CSPX"}


def _writer(refusal=None):
    # ============================================================================
    # MARKS A FUNCTION THAT WRITES A FILE OR STARTS A JOB (plan 20-01). With
    # config.CONSOLE_READ_ONLY on, the function body never runs:
    #   refusal given   its caller already shows a message, so return the refusal in
    #                   the shape that caller expects, e.g. (False, message)
    #   no refusal      a save whose caller assumes success: raise ReadOnlyError, which
    #                   app/main.py turns into a "View only" pop-up. Returning quietly
    #                   would let the page say "Saved" when nothing was.
    # With the switch off this only passes the call through.
    # tests/test_read_only_console.py fails if a function here writes without this mark.
    # ============================================================================
    def mark(fn):
        @functools.wraps(fn)
        def guarded(*args, **kwargs):
            # Read at call time, so the switch has one home and tests can turn it on.
            if config.CONSOLE_READ_ONLY:
                if refusal is None:
                    raise config.ReadOnlyError()
                return refusal(config.READ_ONLY_MESSAGE)
            return fn(*args, **kwargs)
        return guarded
    return mark


# Parsed CSVs, keyed by (path, modification time): a watch-list or chart redraw re-read the same
# five or six files every time (about half a second of every click, measured 2026-12-07). A
# rebuild rewrites a file, which changes its time, so a stale copy can never be served.
_CSV_CACHE: dict = {}


def _read_wide_csv(path: Path) -> pd.DataFrame:
    """A Date + one-column-per-ticker CSV as a DatetimeIndex frame (cached; see _CSV_CACHE)."""
    key = (str(path), path.stat().st_mtime_ns)
    if key not in _CSV_CACHE:
        df = pd.read_csv(path)
        df["Date"] = pd.to_datetime(df["Date"])
        _CSV_CACHE[key] = df.set_index("Date").sort_index().astype(float)
    # A copy: callers add and drop columns, which must never reach the cached frame.
    return _CSV_CACHE[key].copy()


def _read_yfinance_close(path: Path, ticker: str) -> pd.Series:
    """The Close column of a yfinance download, which carries two extra header rows."""
    df = pd.read_csv(path, header=0, skiprows=[1, 2])
    df = df.rename(columns={"Price": "Date"})
    df["Date"] = pd.to_datetime(df["Date"])
    return df.set_index("Date")["Close"].astype(float).rename(ticker)


def latest_price_file() -> Path:
    """The newest console_prices_<stamp>.csv, else the base hedge-sleeve file."""
    pulls = sorted(MARKET_DIR.glob("console_prices_*.csv"))
    return pulls[-1] if pulls else BASE_PRICES


def needed_tickers() -> set[str]:
    # ============================================================================
    # EVERY TICKER THE CONSOLE CAN SHOW (2026-12-13): the watch list lists all of these, the
    # chart draws only the active portfolio's. The theme map's tickers (themes.yaml plus the
    # page's moves), every portfolio's holdings (model targets and recorded weight files), and
    # the benchmark / hedge underlyings the chart draws even when no book holds them.
    # ============================================================================
    # Imported here: hedge pulls in the option-pricing stack, needed for this one constant.
    from portutils.console.hedge import HEDGE_UNDERLYINGS
    need = set((config.THEMES.get("tickers") or {})) | set(load_theme_overrides())
    need |= set(demo_weights()) | set(portfolio_tickers())
    for p in load_library().values():
        need |= set(p.targets)
    # SPY / QQQ / SMH: the benchmark and the put-hedge underlyings. XLE: the energy benchmark
    # the old loader joined from its own cache.
    return need | set(HEDGE_UNDERLYINGS) | {"XLE"}


def _store_data_end(prices: pd.DataFrame) -> pd.Timestamp:
    # The last day on which at least half the loaded tickers have a close. The store's last row
    # can be a partial pull (8 Dec 2026: 71 of 177 tickers), and a window ending there would
    # read every missing ticker as flat on a day the market moved.
    counts = prices.notna().sum(axis=1)
    return counts[counts >= 0.5 * counts.max()].index.max()


def load_prices() -> tuple[pd.DataFrame, pd.Timestamp, str]:
    """(wide prices, last date the windows run to, source label for the badge).

    SOURCE (user, 2026-12-13): the shared price store's ``combined_close`` panel, read for the
    console's tickers only (``needed_tickers``), over its whole history. The newest Refresh
    pull (console_prices_<stamp>.csv) only fills what the store lacks: tickers it does not
    carry, and days after its last full day. Without a store, the newest pull alone, as before.
    """
    pull_path = latest_price_file()
    pull = _read_wide_csv(pull_path) if pull_path.exists() else None
    if not STORE_CLOSE.exists():
        return _load_pull_only(pull_path, pull)

    # Parquet reads columns independently, so naming them reads only the console's tickers.
    with_store = [t for t in sorted(needed_tickers()) if t in _store_columns()]
    prices = pd.read_parquet(STORE_CLOSE, columns=with_store).sort_index().astype(float)
    # Drop days none of these tickers traded (the store's other instruments' days).
    prices = prices.dropna(how="all")
    data_end = _store_data_end(prices)
    used_pull = False
    if pull is not None:
        # Tickers the store does not carry (XLB, 2026-12-13): the pull's series as they are.
        missing = [c for c in pull.columns if c not in prices.columns]
        if missing:
            prices = prices.join(pull[missing], how="outer")
            used_pull = True
        # A Refresh newer than the store: its days after the store's last full day extend it.
        # Earlier days stay the store's, so a pull can never overwrite the merged history.
        later = pull.loc[pull.index > data_end]
        if not later.empty:
            prices = prices.combine_first(later).sort_index()
            data_end = later.index.max()
            used_pull = True
    # ONE CALENDAR FOR EVERY MARKET. The store's days are the union of every listing's (US and
    # London), so a US ticker is blank on a London-only day: 7 Sep 2026 (Labor Day) opened the
    # 3M window, and the model book valued itself on that row with every US line missing.
    # Each ticker carries its last close over another market's days, but only INSIDE its own
    # life: nothing before its first close (bfill().notna() is False there) or after its last.
    # The return maths already treated a gap this way (ffill then pct_change), so returns do
    # not move.
    prices = prices.ffill().where(prices.bfill().notna())
    built = _store_built()
    label = (f"price store{f' (built {built})' if built else ''}"
             f"{f' + {pull_path.name}' if used_pull else ''} · prices to {data_end:%Y-%m-%d}")
    return prices, data_end, label


def _load_pull_only(path: Path, prices: pd.DataFrame | None):
    """The loader before the price store: the newest console pull, plus XLE's own cache."""
    # The data end is the main file's own last bar. XLE's cache runs later; letting it set the
    # end would put every window's last bar on a date the rest of the book has no price for.
    data_end = prices.index.max()
    if XLE_PRICES.exists() and "XLE" not in prices.columns:
        xle = _read_yfinance_close(XLE_PRICES, "XLE")
        prices = prices.join(xle, how="left")
    label = f"{path.name} · prices to {data_end:%Y-%m-%d}"
    return prices, data_end, label


def _store_columns() -> set[str]:
    # The store's ticker list from the parquet schema alone, without reading any prices.
    import pyarrow.parquet as pq
    return set(pq.read_schema(STORE_CLOSE).names)


def _store_built() -> str:
    """The store's build date from its manifest, for the source badge ('' if unreadable)."""
    try:
        return json.loads((STORE_DIR / "manifest.json").read_text(encoding="utf-8"))["built"][:10]
    except (OSError, ValueError, KeyError):
        return ""


def demo_weights() -> dict:
    """The demo book's weight vector (hedge_sleeves, gross ~1.6)."""
    return config.portfolio_weights(DEMO_PORTFOLIO)


def demo_quantities(prices: pd.DataFrame, start, weights: dict | None = None) -> dict:
    """Units for the demo book: weight x notional / price on the window's first bar.

    Held constant across the window, so unrealised P&L is the whole period's mark-to-market and
    realised P&L is zero — the demo book has no fills. Recomputed per window, so the book always
    "starts" at the notional on the chosen start date. ``weights`` (10-02.2) values another
    portfolio's starting weights instead of the demo vector.
    """
    w = demo_weights() if weights is None else weights
    first = prices.loc[prices.index >= pd.Timestamp(start)].ffill().iloc[0]
    return {t: wt * DEMO_NOTIONAL / first[t] for t, wt in w.items()
            if t in first.index and pd.notna(first[t]) and first[t] > 0}


def load_theme_overrides() -> dict:
    return config.theme_overrides()


def load_colour_overrides() -> dict:
    return config.theme_colour_overrides()


@_writer()
def save_theme_overrides(overrides: dict | None = None, colours: dict | None = None) -> None:
    """Write the machine-owned overrides file. themes.yaml is never touched.

    Either half may be omitted, in which case the half already on disk is kept — a colour edit
    must not wipe the ticker moves, nor the reverse.
    """
    overrides = load_theme_overrides() if overrides is None else overrides
    colours = load_colour_overrides() if colours is None else colours
    header = ("# MACHINE-WRITTEN by the portfolio console (app/console_data.py) whenever a ticker\n"
              "# is re-themed or a theme re-coloured from the page. Laid over config/themes.yaml.\n"
              "# Delete this file to return every ticker and colour to its default.\n")
    body = yaml.safe_dump({"tickers": overrides, "colours": colours}, sort_keys=True,
                          allow_unicode=True)
    config.THEME_OVERRIDES_PATH.write_text(header + body, encoding="utf-8")


def load_demo_suggestions():
    with open(DEMO_ORDERS, encoding="utf-8") as f:
        return load_suggestions(yaml.safe_load(f) or {})


LIVE_DIR = ROOT / "data" / "outputs" / "live"


SESSIONS_DIR = LIVE_DIR / "sessions"


def list_rebalance_sessions() -> list[dict]:
    """Every rebalance session, newest first ({"id", "label", "kind"}), for the panel's session
    menu (plan 10-10). Runs written before sessions existed are listed from their
    suggested_<date>.json files."""
    from portutils.console import rebalance_sessions as RS
    return RS.list_sessions(SESSIONS_DIR, LIVE_DIR)


def load_live_payload(session_id: str | None = None) -> dict | None:
    """One rebalance session's payload (plan 10-10), the newest when `session_id` is None, or
    None before the first run. A session and a legacy suggested_<date>.json share one shape."""
    import json
    from portutils.console import rebalance_sessions as RS
    for item in list_rebalance_sessions():
        if session_id not in (None, item["id"]):
            continue
        if item.get("legacy"):
            return RS.from_payload(json.loads(Path(item["legacy"]).read_text(encoding="utf-8")))
        return RS.load(SESSIONS_DIR, item["id"])
    return None


def load_live_suggestions(session_id: str | None = None):
    """(rows, meta) for the suggested-orders panel (plan 10-08).

    Rows come from the newest daily run of the target book, with the reason text from
    config/target_books.yaml; meta carries the book, the run's status ("sent ... active one
    hour after its market opens" / "not sent: TWS not connected"), when it ran, and the
    targets the editor starts from. Before the first run, the demo fixture is shown, with
    its demo badge, so an empty panel never looks like "nothing to do".
    """
    payload = load_live_payload(session_id)
    if not payload or not payload.get("orders"):
        meta = {"demo": True, "status": (payload or {}).get("status", "no daily run yet"),
                "book": (payload or {}).get("book", ""), "generated_at": (payload or {}).get("generated_at", ""),
                "targets": (payload or {}).get("targets", {}), "reserve": (payload or {}).get("reserve", 0.0)}
        return load_demo_suggestions(), meta
    rows = load_suggestions({"orders": [
        {**r, "id": f"{r['id']}-{i}", "theme": r.get("theme", ""),
         "summary": {"thesis": r["reason_short"], "risk": "", "trigger": r.get("status", "")}}
        for i, r in enumerate(payload["orders"])]})
    for row, raw in zip(rows, payload["orders"]):
        # Run-time facts the panel shows per row (not part of the SuggestedOrder schema).
        row.status = raw.get("status", "")
        row.fires_at = raw.get("fires_at") or ""
        row.ack = raw.get("ack") or ""
        # The whole stored row (plan 10-10): the panel reads its row id, sent state, IBKR
        # message and the start / end weight notes from it.
        row.raw = raw
    meta = {k: payload.get(k) for k in ("book", "status", "generated_at", "targets", "reserve",
                                         "edited", "net_liq", "base_ccy", "id", "kind",
                                         "min_turnover", "max_turnover")}
    if meta.get("reserve") is None:
        # Runs before the reserve was recorded: whatever the targets leave unallocated.
        meta["reserve"] = max(0.0, 1.0 - sum((meta.get("targets") or {}).values()))
    meta["demo"] = False
    return rows, meta


def tws_reachable(timeout: float = 1.0) -> bool:
    """Is anything listening on the TWS port? Checked before a pull so a closed TWS fails in a
    second with a clear message, instead of hanging the callback on a connect timeout."""
    try:
        with socket.create_connection((TWS_HOST, TWS_PORT), timeout=timeout):
            return True
    except OSError:
        return False


def ib_window(start, end, today=None) -> tuple[str, str]:
    """(duration, end_date) for reqHistoricalData covering [start, end].

    IB asks for a duration counted BACK from an end time, not a start date, so the start is
    turned into a duration. Spans over a year go in whole years ("2 Y"), because IB's day
    durations are meant for short windows; the extra bars are trimmed after the pull. The end
    is '' (now) when it is today or later, else the UTC dash form this repo standardised on
    (`yyyymmdd-HH:MM:SS`, no timezone suffix — see PROJECT.md's constraints).
    """
    today = pd.Timestamp(today or pd.Timestamp.today()).normalize()
    s, e = pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize()
    days = max(1, (e - s).days + 1)
    duration = f"{-(-days // 365)} Y" if days > 365 else f"{days} D"
    end_date = "" if e >= today else f"{e:%Y%m%d}-23:59:59"
    return duration, end_date


@_writer(lambda msg: (False, msg))
def refresh_prices(symbols, start=None, end=None, sources=("ibkr", "yahoo")) -> tuple[bool, str]:
    """Pull daily closes for [start, end] into a NEW stamped file. Returns (ok, message).

    Never overwrites: data/raw/ is append-only, so each pull is its own file and the loader
    picks the newest. On any failure the previous file stays the source.

    SOURCES (user, 2026-12-19): the Refresh menu's tick boxes, both ticked by default.
      ibkr          daily closes from TWS (the first choice)
      yahoo         Yahoo closes; with IBKR ticked too, Yahoo only FILLS what IBKR lacks
                    (tickers TWS cannot price, days it returned nothing). IBKR is never
                    replaced where it has a close. Yahoo also refreshes the rate and index
                    levels behind the themes page's implied returns.
    With IBKR ticked and TWS closed, Yahoo alone still refreshes, and the message says so.
    """
    sources = set(sources or ())
    if not sources:
        return False, "no source ticked; nothing refreshed"
    today = pd.Timestamp.today().normalize()
    start = pd.Timestamp(start) if start else pd.Timestamp(year=today.year - 1, month=1, day=1)
    end = pd.Timestamp(end) if end else today
    name = f"console_prices_{datetime.now():%Y%m%d_%H%M%S}.csv"
    notes = []

    ib = None
    if "ibkr" in sources:
        ib, msg = _pull_ibkr(symbols, start, end, today)
        if ib is None:
            notes.append(msg)
    yh = None
    if "yahoo" in sources:
        yh, msg = _pull_yahoo(symbols, start, end)
        if yh is None:
            notes.append(msg)
        # The rate and index levels (^TNX, KOSPI, ...) behind implied returns: Yahoo is their
        # only source, so a Yahoo refresh brings them up to date too.
        notes.append(refresh_reference_levels())

    if ib is None and yh is None:
        return False, "; ".join(notes) + "; showing the last pull"
    # IBKR FIRST: every IBKR close stays; Yahoo only fills the cells IBKR left empty.
    if ib is not None and yh is not None:
        merged = ib.combine_first(yh)
        filled = int(merged.notna().sum().sum() - ib.notna().sum().sum())
        how = f"IBKR + Yahoo fallback ({filled} closes filled)"
    else:
        merged = ib if ib is not None else yh
        how = "IBKR" if ib is not None else "Yahoo only"
    # Trim to the window asked for, then write, so the file on disk holds exactly that window.
    merged = merged[(merged.index >= start) & (merged.index <= end + pd.Timedelta(days=1))].sort_index()
    if merged.empty:
        return False, "refresh returned no bars inside the chosen window"
    MARKET_DIR.mkdir(parents=True, exist_ok=True)
    merged.rename_axis("Date").reset_index().assign(Date=lambda d: d["Date"].dt.strftime("%Y-%m-%d")) \
        .to_csv(MARKET_DIR / name, index=False)
    text = (f"{how}: {merged.shape[1]} symbols, {start:%d %b %y} → {end:%d %b %y}, into {name}")
    return True, "; ".join([text] + [n for n in notes if n])


def _pull_ibkr(symbols, start, end, today) -> tuple[pd.DataFrame | None, str]:
    # ============================================================================
    # THE TWS PULL (the Refresh button's only source before 2026-12-19). Returns a
    # Date-indexed wide frame of closes, or (None, why) so the caller can fall back.
    # ============================================================================
    if not tws_reachable():
        return None, f"TWS not reachable on {TWS_HOST}:{TWS_PORT}"
    # Imported here, not at module top: ibapi is heavy and only a Refresh needs it.
    from portutils.ingestion.ibkr_requests import get_equity_data
    duration, end_date = ib_window(start, end, today)
    syms = sorted(s for s in set(symbols) if s not in NON_US)
    try:
        # output_dir=None: the rows are trimmed to [start, end] by the caller and THEN written,
        # so the file on disk holds exactly the window asked for.
        df = get_equity_data(symbols=syms, host=TWS_HOST, port=TWS_PORT, duration=duration,
                             end_date=end_date, client_id=REFRESH_CLIENT_ID, output_dir=None,
                             output_format="combined")
    except Exception as exc:  # a failed pull must leave the page usable
        return None, f"IBKR refresh failed: {exc}"
    if df is None or len(df) == 0:
        return None, "IBKR returned no bars"
    df = df.copy()
    df["Date"] = pd.to_datetime(df["Date"]).dt.normalize()
    out = df.set_index("Date").sort_index().astype(float)
    # Tickers whose IBKR contract is another security count as no IBKR data (the store's
    # IBKR_WRONG_LISTING, 2026-12-19), so Yahoo fills them here too.
    from portutils.ingestion.price_store import IBKR_WRONG_LISTING
    return out.drop(columns=[c for c in out.columns if c in IBKR_WRONG_LISTING]), ""


def _yahoo_symbols(symbols) -> dict[str, str]:
    # Ticker -> Yahoo symbol. The price store's manifest knows each listing's Yahoo symbol
    # (BARC -> BARC.L, 5MVL -> 5MVL.DE), so London and European lines price in the same units
    # as the store; anything it does not know is asked for under its own name.
    known = {}
    try:
        inst = json.loads((STORE_DIR / "manifest.json").read_text(encoding="utf-8"))["instruments"]
        known = {k: v.get("yahoo_symbol") for k, v in inst.items()}
    except (OSError, ValueError, KeyError):
        pass
    out = {}
    for t in sorted(set(symbols)):
        y = known.get(t) or t
        # Entries such as "personal cache (currency-normalised)" are notes, not symbols.
        out[t] = y if " " not in y else t
    return out


def _pull_yahoo(symbols, start, end) -> tuple[pd.DataFrame | None, str]:
    # ============================================================================
    # THE YAHOO PULL: unadjusted daily closes for every symbol in one download.
    # Returns a Date-indexed wide frame named by OUR tickers, or (None, why).
    # ============================================================================
    try:
        import yfinance as yf
    except ImportError:
        return None, "yfinance is not installed"
    mapping = _yahoo_symbols(symbols)
    try:
        raw = yf.download(sorted(set(mapping.values())), start=f"{start:%Y-%m-%d}",
                          end=f"{end + pd.Timedelta(days=1):%Y-%m-%d}", progress=False,
                          auto_adjust=False, group_by="column", threads=True)
    except Exception as exc:  # a failed pull must leave the page usable
        return None, f"Yahoo refresh failed: {exc}"
    if raw is None or raw.empty or "Close" not in raw:
        return None, "Yahoo returned no bars"
    close = raw["Close"]
    if isinstance(close, pd.Series):
        close = close.to_frame(next(iter(mapping.values())))
    back = {}
    for t, y in mapping.items():
        if y in close.columns:
            back[t] = close[y]
    if not back:
        return None, "Yahoo returned no bars"
    out = pd.DataFrame(back)
    out.index = pd.to_datetime(out.index).tz_localize(None).normalize()
    return out.dropna(how="all").astype(float), ""


@_writer(lambda msg: msg)
def refresh_reference_levels() -> str:
    """Re-run fetch_reference_levels.py (Yahoo closes for the themes page's targets); a one-line note."""
    import subprocess
    import sys
    script = ROOT / "src" / "pipelines" / "fetch_reference_levels.py"
    try:
        done = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"rate and index levels not refreshed: {exc}"
    if done.returncode != 0:
        return "rate and index levels not refreshed: " + (done.stderr.strip().splitlines() or ["error"])[-1]
    return "rate and index levels refreshed"


# ---- Saved views and the portfolio library (plans 10-02.1 / 10-02.2) -----------------------
# Readers go through portutils.utils.config; the writers are here because they touch disk.

from portutils.console import portfolios as _pf  # noqa: E402
from portutils.console import views as _views  # noqa: E402

_MACHINE_HEADER = ("# MACHINE-WRITTEN by the portfolio console (app/console_data.py).\n"
                   "# {what}\n")


def load_views() -> list:
    """[default view] + saved views. A broken file falls back to the default alone, so a bad
    hand edit can never stop the console opening."""
    try:
        return _views.load_views(config.console_views())
    except ValueError:
        return [_views.DEFAULT_VIEW]


@_writer()
def save_views(views: list) -> None:
    body = yaml.safe_dump(_views.user_views_dict(views), sort_keys=False, allow_unicode=True)
    config.CONSOLE_VIEWS_PATH.write_text(
        _MACHINE_HEADER.format(what="Saved chart views; the default view lives in code, not here.")
        + body, encoding="utf-8")


def load_library() -> dict:
    """name -> Portfolio: asset_universe.yaml's portfolios (built-in, read-only) + the user's."""
    builtin = (config.ASSET_UNIVERSE.get("portfolios") or {})
    user = (config.console_portfolios().get("portfolios") or {})
    return _pf.load_library(builtin, user)


@_writer()
def save_user_portfolio(p) -> None:
    """Add or replace one USER portfolio. Built-ins are never written here."""
    user = dict(config.console_portfolios().get("portfolios") or {})
    user[p.name] = _pf.to_spec(p)
    body = yaml.safe_dump({"portfolios": user}, sort_keys=False, allow_unicode=True)
    config.CONSOLE_PORTFOLIOS_PATH.write_text(
        _MACHINE_HEADER.format(what="User portfolios: {targets, rebalance} or {weights_file}. "
                                    "Built-ins stay in asset_universe.yaml.") + body,
        encoding="utf-8")


def load_weight_file(path: str) -> pd.DataFrame | None:
    """A recorded weight path: CSV with a Date column and one column per ticker (fractions).
    Relative paths resolve from the repo root. Returns None if the file is missing."""
    p = Path(path)
    p = p if p.is_absolute() else ROOT / p
    if not p.exists():
        return None
    return _read_wide_csv(p)


def portfolio_available(p) -> bool:
    # ============================================================================
    # CAN THIS PORTFOLIO BE DRAWN ON THIS MACHINE? (user, 2026-12-13)
    # A portfolio listed in the library is not necessarily present: the personal book's files
    # are gitignored, so a fresh checkout (or a cloud session) lists "Personal portfolio" but
    # has none of its weights / prices / quantities / transactions. Opening on it there drew an
    # empty chart and raised in several callbacks. Every file the portfolio NAMES must exist;
    # a constant_mix book names none and is always available.
    # ============================================================================
    if p is None:
        return False
    for f in (p.weights_file, p.prices_file, p.holdings_file, p.history_file):
        if not f:
            continue
        # Relative paths resolve from the repo root, as every other loader here does.
        path = Path(f)
        if not (path if path.is_absolute() else ROOT / path).exists():
            return False
    return True


def load_invested_cash(history_file: str) -> pd.DataFrame | None:
    """Read the audited cash-deployment series beside an imported transaction history."""
    path = Path(history_file).with_name("invested_cash.csv")
    path = path if path.is_absolute() else ROOT / path
    return _read_wide_csv(path) if path.exists() else None


def portfolio_tickers() -> list[str]:
    """Include recorded holdings in theme/series pickers even when absent from demo prices."""
    tickers = set()
    for p in load_library().values():
        if p.weights_file:
            path = Path(p.weights_file)
            path = path if path.is_absolute() else ROOT / path
            if path.exists():
                tickers.update(c for c in pd.read_csv(path, nrows=0).columns if c != "Date")
    return sorted(tickers)


def load_recorded_table(p, filename: str, numeric=True) -> pd.DataFrame | None:
    """Read one derived table next to a recorded portfolio, through the app data layer."""
    if not p.holdings_file:
        return None
    if not numeric:
        path = Path(p.holdings_file).with_name(filename)
        path = path if path.is_absolute() else ROOT / path
        return pd.read_csv(path, index_col="Date", parse_dates=["Date"]) if path.exists() else None
    return load_weight_file(str(Path(p.holdings_file).with_name(filename)))


def load_trade_history(p) -> pd.DataFrame:
    """Original executed trade fields, retained alongside the replay for inspection."""
    if not p or not p.history_file:
        return pd.DataFrame()
    path = Path(p.history_file)
    path = path if path.is_absolute() else ROOT / path
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


def config_stamp() -> tuple:
    """Modification times of the files the theme map and the portfolio library come from: a
    cache keyed on this is refreshed the moment any of them is rewritten (2026-12-07)."""
    paths = [config.THEME_OVERRIDES_PATH, config.CONSOLE_PORTFOLIOS_PATH,
             ROOT / "config" / "themes.yaml", ROOT / "config" / "asset_universe.yaml",
             ROOT / "data/processed/saved_portfolios/personal/transactions.csv",
             ROOT / "data/processed/saved_portfolios/personal/weights.csv"]
    return tuple(q.stat().st_mtime_ns if q.exists() else 0 for q in paths)


_NAMES_CACHE: dict = {}


def instrument_names() -> dict[str, str]:
    """Names from the configured universe, with broker export names taking precedence.

    Cached on config_stamp(): every callback of a click used to rebuild this (about 50 ms each),
    and a click fires a dozen callbacks."""
    key = config_stamp()
    if key not in _NAMES_CACHE:
        _NAMES_CACHE.clear()
        _NAMES_CACHE[key] = _instrument_names()
    return dict(_NAMES_CACHE[key])


def _instrument_names() -> dict[str, str]:
    names = {t: spec.get("name", t) for t, spec in config.ASSET_UNIVERSE.get("universe", {}).items()}
    names.setdefault("XLE", "Energy Select Sector SPDR Fund")
    names.setdefault("XLB", "Materials Select Sector SPDR Fund")
    for portfolio in load_library().values():
        rows = load_trade_history(portfolio)
        if {"Ticker", "Name"}.issubset(rows.columns):
            valid = rows[["Ticker", "Name"]].dropna().drop_duplicates("Ticker", keep="last")
            names.update(dict(zip(valid.Ticker, valid.Name)))
    return names


# ---- Put hedge inputs (10-05) ----------------------------------------------------------------
# The long daily histories 11-01 built from IBKR: closes and ATM implied vol for SPY, QQQ and SMH.
# Read-only here; the put programme in portutils.console.hedge prices its puts from them.
HEDGE_PRICES = ROOT / "data" / "processed" / "prices_long_history.parquet"
HEDGE_IV = ROOT / "data" / "processed" / "iv_long_history.parquet"
# The programme starts a year before the console's price history (January 2025), so every chart
# window opens on a hedge already running: rolled, monetised or flat as it really stood then.
HEDGE_RUN_START = pd.Timestamp("2024-01-02")


def load_hedge_inputs() -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """(spot closes, ATM implied vol), one column per hedge underlying; None if either is missing.

    A missing file leaves the console exactly as it was: the hedge selector says why instead.
    """
    if not (HEDGE_PRICES.exists() and HEDGE_IV.exists()):
        return None
    spot = pd.read_parquet(HEDGE_PRICES)
    iv = pd.read_parquet(HEDGE_IV)
    # Both carry a "ts" DatetimeIndex; normalise so slicing by chart dates works on either.
    spot.index, iv.index = pd.to_datetime(spot.index), pd.to_datetime(iv.index)
    return spot.sort_index(), iv.sort_index()


def load_fills(p) -> pd.DataFrame:
    """The personal book's fills (fills.csv beside its holdings): one row per execution, with
    its GBP price and the realised P&L it booked. Empty for a portfolio without a ledger."""
    if not p or not p.holdings_file:
        return pd.DataFrame()
    path = Path(p.holdings_file).with_name("fills.csv")
    path = path if path.is_absolute() else ROOT / path
    if not path.exists():
        return pd.DataFrame()
    key = (str(path), path.stat().st_mtime_ns)
    if key not in _CSV_CACHE:
        fills = pd.read_csv(path)
        fills["Date"] = pd.to_datetime(fills["ts"], utc=True).dt.tz_convert(None).dt.normalize()
        _CSV_CACHE[key] = fills
    return _CSV_CACHE[key].copy()


def load_cash_moves(p) -> pd.DataFrame:
    """Daily cash movements of a recorded book in GBP, one positive column per kind (2026-12-29):
    Deposits, Withdrawals, All purchases, All sales.

    Deposits and withdrawals come from the broker's own export (``history_file``), with dollar rows
    at the day's rate. Purchases and sales come from fills.csv, the source of the per-ticker trade
    markers, so the two always agree. Empty for a book without an export.
    """
    history, fills = load_trade_history(p), load_fills(p)
    if history.empty or fills.empty:
        return pd.DataFrame()
    moved = history[history["Action"].isin(["Deposit", "Withdrawal"])]
    days = pd.to_datetime(moved["Time (UTC)"], utc=True, format="mixed").dt.tz_convert(None).dt.normalize()
    amount = moved["Total"].astype(float).abs()
    usd = moved["Currency (Total)"] == "USD"
    rate = load_gbpusd()
    if usd.any() and rate is not None:
        # The last known rate on or before the day: a transfer can land on a weekend.
        rate = rate.sort_index()
        amount = amount.where(~usd, amount / rate.reindex(rate.index.union(days.unique())).ffill()
                              .reindex(days).to_numpy())
    kind = moved["Action"].map({"Deposit": "Deposits", "Withdrawal": "Withdrawals"})
    side = fills.side.map({1: "All purchases", -1: "All sales"})
    rows = pd.concat([pd.DataFrame({"day": days, "kind": kind, "gbp": amount}),
                      pd.DataFrame({"day": fills.Date, "kind": side,
                                    "gbp": (fills.qty * fills.price_gbp).abs()})])
    return rows.pivot_table(index="day", columns="kind", values="gbp", aggfunc="sum").fillna(0.0)


def load_book_records(p) -> dict | None:
    """The recorded book's own accounting, for P&L and money-weighted returns (plan 10-07).

    Read from the files the rebuild writes beside the holdings, never from the weight path:
      value       day -> market value of the holdings (book_ledger.csv)
      flows       day -> money put into the holdings: purchases +, sale proceeds - (the
                  ledger's "Net flow (GBP)" column, or the same sum from fills.csv when the
                  folder predates that column)
      realised    day x ticker cumulative realised P&L (realised_gbp.csv)
      unrealised  day x ticker unrealised P&L at the day's mark (unrealised_gbp.csv); a held
                  day with no mark reads as 0 here, the same as the ledger's totals treat it
    None for a portfolio without a ledger (a model book): its weight changes are its trades.
    """
    if not p or not p.holdings_file:
        return None
    book = load_recorded_table(p, "book_ledger.csv", numeric=False)
    realised = load_recorded_table(p, "realised_gbp.csv", numeric=False)
    unrealised = load_recorded_table(p, "unrealised_gbp.csv", numeric=False)
    if book is None or realised is None or unrealised is None:
        return None
    if "Net flow (GBP)" in book.columns:
        flows = book["Net flow (GBP)"].astype(float)
    else:
        # A folder rebuilt before 10-07: the same flows, summed from the fills themselves.
        from portutils.portfolio.run_records import net_flows
        fills = load_fills(p)
        fills = fills.assign(price=fills.price_gbp) if len(fills) else fills
        flows = net_flows(fills, book.index)
    return {"value": book["Market value (GBP)"].astype(float), "flows": flows,
            "realised": realised.astype(float), "unrealised": unrealised.astype(float).fillna(0.0)}


def load_gbpusd() -> pd.Series | None:
    """USD per GBP by day, from the newest personal price cache (for values shown in $)."""
    caches = sorted((MARKET_DIR).glob("personal_*/GBPUSD=X.csv"))
    if not caches:
        return None
    df = pd.read_csv(caches[-1], index_col="Date", parse_dates=True)
    return df["Close"].astype(float)


# ---- Theme perspectives page (PAUL phase 17: .paul/phases/17-theme-scoring-console/CONTEXT.md) ----
# The score ledger is tracked in git and holds passage IDS; the passages themselves (and the
# transcripts they come from) are local only, because the repo is public and the text is
# third-party copyright. On a machine without them, quotes degrade to "(quote not available
# on this machine)" and the page still shows every score and summary.

THEME_SCORES = ROOT / "data" / "processed" / "theme_scores" / "scores.jsonl"
PASSAGES_DIR = ROOT / "data" / "processed" / "commentary" / "passages"


def load_theme_scores():
    """Every ledger row as a ScoreRow, in file order. Empty list when there is no ledger yet."""
    import json
    from portutils.research.scores import ScoreRow
    if not THEME_SCORES.exists():
        return []
    with THEME_SCORES.open(encoding="utf-8") as f:
        return [ScoreRow.from_json(json.loads(line)) for line in f if line.strip()]


_PASSAGE_CACHE: dict[str, dict[str, str]] = {}


def load_passage_texts(doc_id: str) -> dict[str, str]:
    """passage_id -> text for one document; {} if its passage file is not on this machine.

    Cached per document: a hover or a click reads a handful of passages from one transcript,
    and re-reading a 300-passage JSONL for each would be wasteful.
    """
    import json
    if doc_id not in _PASSAGE_CACHE:
        path = PASSAGES_DIR / (doc_id + ".jsonl")
        texts = {}
        if path.exists():
            with path.open(encoding="utf-8") as f:
                for line in f:
                    p = json.loads(line)
                    texts[p["passage_id"]] = p["text"]
        _PASSAGE_CACHE[doc_id] = texts
    return _PASSAGE_CACHE[doc_id]


REFERENCE_LEVELS = ROOT / "data" / "processed" / "theme_scores" / "reference_levels.csv"


def load_reference_levels() -> dict[str, list[tuple[str, float]]]:
    """ticker -> date-sorted [(iso date, close)] from fetch_reference_levels.py's cache; {} if absent."""
    import csv
    out: dict[str, list[tuple[str, float]]] = {}
    if REFERENCE_LEVELS.exists():
        with REFERENCE_LEVELS.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                out.setdefault(row["ticker"], []).append((row["date"], float(row["close"])))
    return {k: sorted(v) for k, v in out.items()}


def with_implied_returns(rows):
    """Display copies of ledger rows with level targets converted (portutils.research.targets).

    For the page's charts and text only: the copies carry outcome["implied"], which must never be
    written back to the ledger, so callers keep using the plain rows for every write.
    """
    from portutils.research.targets import enrich
    return enrich(rows, config.OUTCOME_REFERENCES, load_reference_levels())


def research_themes() -> list[dict]:
    """The perspectives page's rows: themes with their sub-themes (config/research_themes.yaml)."""
    return config.RESEARCH_THEMES


# ---- Calls tracker and transcript views (PAUL phase 17) ----
RAW_COMMENTARY = ROOT / "data" / "raw" / "commentary"

_PASSAGE_LIST_CACHE: dict[str, list[dict]] = {}


def load_passages(doc_id: str) -> list[dict]:
    """Every passage of one document, in order ({passage_id, speaker, text, ...}); [] if absent."""
    import json
    if doc_id not in _PASSAGE_LIST_CACHE:
        path = PASSAGES_DIR / (doc_id + ".jsonl")
        rows = []
        if path.exists():
            with path.open(encoding="utf-8") as f:
                rows = [json.loads(line) for line in f if line.strip()]
        _PASSAGE_LIST_CACHE[doc_id] = rows
    return _PASSAGE_LIST_CACHE[doc_id]


def _split_front(text: str) -> tuple[dict, str]:
    """(front matter dict, the rest) for a raw commentary Markdown file."""
    if text.startswith("---"):
        _, fm, rest = text.split("---", 2)
        return yaml.safe_load(fm) or {}, rest
    return {}, text


# doc_id -> (file modification time, parsed document). The Calls and Themes pages list every call on
# each redraw; parsing several hundred front matters took over two seconds (2026-12-24).
_DOCUMENT_CACHE: dict[str, tuple[int, dict]] = {}


def load_document(doc_id: str) -> dict | None:
    """Front matter plus show notes for one raw document, or None if it is not on this machine."""
    path = RAW_COMMENTARY / (doc_id + ".md")
    if not path.exists():
        return None
    mtime = path.stat().st_mtime_ns
    if doc_id in _DOCUMENT_CACHE and _DOCUMENT_CACHE[doc_id][0] == mtime:
        # A copy, so a caller that adds keys cannot change what the next caller sees.
        return dict(_DOCUMENT_CACHE[doc_id][1])
    fm, rest = _split_front(path.read_text(encoding="utf-8"))
    notes = ""
    if "## Show notes" in rest:
        notes = rest.split("## Show notes", 1)[1].split("## Transcript", 1)[0].strip()
    doc = {**fm, "doc_id": doc_id, "show_notes": notes}
    _DOCUMENT_CACHE[doc_id] = (mtime, doc)
    return dict(doc)


def no_view_documents() -> set[str]:
    # ============================================================================
    # CALLS THAT WERE SCORED AND HELD NO VIEW. The ledger has no row for them, so
    # without this they would look unscored forever and be sent to Claude again.
    # The evidence is the scorer's own output: a whole-call proposals file with an
    # empty list. A targeted refresh that found nothing says so only about its scope,
    # so jobs whose spec limits speakers or questions do not count.
    # ============================================================================
    out = set()
    for f in PROPOSALS_DIR.glob("*/*.json"):
        if f in _NO_VIEW_CACHE:
            doc = _NO_VIEW_CACHE[f]
        else:
            try:
                payload = json.loads(f.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue        # still being written: look again next time
            doc = payload.get("doc_id", "") if not payload.get("proposals") else ""
            if doc:
                spec = JOBS_DIR / f"{f.parent.name.split('-b')[0]}.spec.json"
                try:
                    limits = json.loads(spec.read_text(encoding="utf-8"))
                    if any(limits.get(k) for k in ("commentators", "sub_themes", "passages")):
                        doc = ""
                except (json.JSONDecodeError, OSError):
                    pass        # a batch run by hand has no spec and covers the whole call
            _NO_VIEW_CACHE[f] = doc
        if doc:
            out.add(doc)
    return out


PROPOSALS_DIR = ROOT / "data" / "processed" / "commentary" / "proposals"
_NO_VIEW_CACHE: dict = {}


def unscored_documents(scored: set[str]) -> list[dict]:
    """Documents on this machine with no score yet, newest first; `no_view` marks those already tried."""
    tried = no_view_documents()
    return [{**d, "no_view": d["doc_id"] in tried} for d in list_documents() if d["doc_id"] not in scored]


def list_documents() -> list[dict]:
    """Every raw commentary document's metadata, newest first.

    Documents named in the score ledger but absent from disk (e.g. on the Render deployment,
    where transcripts are not shipped) are included from the ledger's own metadata, so the
    tracker never hides a scored call.
    """
    docs = {}
    if RAW_COMMENTARY.exists():
        for md in RAW_COMMENTARY.rglob("*.md"):
            doc_id = md.relative_to(RAW_COMMENTARY).with_suffix("").as_posix()
            docs[doc_id] = load_document(doc_id)
    for r in load_theme_scores():
        docs.setdefault(r.doc_id, {"doc_id": r.doc_id, "title": r.doc_title, "show": r.source_label,
                                   "market_date": r.doc_date, "published": r.doc_date, "show_notes": ""})
    return sorted(docs.values(), key=lambda d: str(d.get("published", "")), reverse=True)


def call_meta(doc_id: str) -> dict | None:
    """{doc_id, doc_date, doc_title, source_label} for a call, as a ledger row records it.

    The source label follows what the ledger already uses for that show (so new rows group with
    old ones on the Calls page), falling back to the show name in the document's front matter.
    """
    doc = load_document(doc_id)
    if doc is None:
        return None
    labels = {r.doc_id.split("/")[1]: r.source_label for r in load_theme_scores() if "/" in r.doc_id}
    key = doc_id.split("/")[1] if "/" in doc_id else ""
    return {"doc_id": doc_id, "doc_date": str(doc.get("market_date") or doc.get("published", ""))[:10],
            "doc_title": doc.get("title", ""), "source_label": labels.get(key) or doc.get("show", key)}


@_writer()
def append_score_row(row) -> None:
    """Append one ScoreRow to the ledger. Never rewrites: the newest row for a cell wins on read."""
    import json
    THEME_SCORES.parent.mkdir(parents=True, exist_ok=True)
    with THEME_SCORES.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row.to_json(), ensure_ascii=False) + "\n")


def commentator_info(name: str) -> dict:
    """{role, company} for a commentator from config/commentators.yaml, or {} if unknown."""
    return config.COMMENTATORS.get(name, {}) or {}


# ---------------------------------------------------------------------------
# Scoring jobs and podcast sources (PAUL plan 17-10): the Add calls page and the refresh buttons.
# The work runs in src/pipelines/regenerate_job.py as its own process; these helpers only write
# its spec, start it, and read its status file.
# ---------------------------------------------------------------------------

JOBS_DIR = ROOT / "data" / "processed" / "jobs"
_PIPELINES = ROOT / "src" / "pipelines"
# Feed checks take a few seconds per show, so the Add calls page reuses one for this long.
_SOURCE_CHECK_TTL = 600
_source_cache: dict = {"at": 0.0, "results": None}


def claude_available() -> bool:
    """True where Claude Code is installed (the laptop); False on Render, where scoring is disabled."""
    import shutil
    return shutil.which("claude") is not None


def latest_job_status() -> dict | None:
    """The newest job's status dict (data/processed/jobs/job-*.json), or None if no job has run."""
    if not JOBS_DIR.exists():
        return None
    # Newest by modification time, not by name: a hand-run job with a custom id (job-test-…) would
    # otherwise sort after every dated id. A live job rewrites its file every few seconds, so it
    # is always the newest while it runs.
    files = sorted((p for p in JOBS_DIR.glob("job-*.json") if not p.name.endswith(".spec.json")),
                   key=lambda p: p.stat().st_mtime)
    for path in reversed(files):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            # A status file is replaced atomically, so this is a half-deleted or foreign file; skip it.
            continue
    return None


@_writer(lambda msg: (False, msg))
def start_scoring_job(spec) -> tuple[bool, str]:
    # ============================================================================
    # START ONE JOB as a detached background process. Returns (started, message).
    # Refuses while another job is live (portutils.research.jobs.is_live), so two
    # jobs never append to the ledger at once. Detached on Windows (new process
    # group, no console window) so a page reload or a console restart does not
    # kill a scoring run halfway; its output goes to <job id>.log beside the status.
    # ============================================================================
    import subprocess
    import sys
    from portutils.research import jobs
    if jobs.is_live(latest_job_status()):
        return False, "A job is already running; wait for it to finish."
    if spec.kind == "regenerate" and not claude_available():
        return False, "Claude Code is not installed here, so scoring is off."
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    spec_path = JOBS_DIR / f"{spec.job_id}.spec.json"
    spec_path.write_text(spec.to_json(), encoding="utf-8")
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    log = (JOBS_DIR / f"{spec.job_id}.log").open("w", encoding="utf-8")
    subprocess.Popen([sys.executable, str(_PIPELINES / "regenerate_job.py"), "--spec", str(spec_path)],
                     cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, creationflags=flags,
                     close_fds=True)
    return True, f"Started: {spec.label or spec.job_id}"


@_writer(lambda msg: (None, msg))
def ask_to_score(spec, n_calls: int) -> tuple[dict | None, str]:
    # ============================================================================
    # WHAT THE START BOX NEEDS (components/score_dialog.py): the job, and its rough
    # calls, minutes and tokens. Returns (request, "") or (None, why not), so a job that
    # cannot start is refused before the box opens. start_scoring_job checks again.
    # ============================================================================
    from dataclasses import asdict
    from portutils.research import jobs
    if jobs.is_live(latest_job_status()):
        return None, "A job is already running; wait for it to finish."
    if not claude_available():
        return None, "Claude Code is not installed here, so scoring is off."
    scope = len(spec.sub_themes)
    return {"spec": asdict(spec), "calls": n_calls, "minutes": jobs.estimate_minutes(n_calls, scope),
            "tokens": jobs.estimate_tokens(n_calls, scope)}, ""


def score_calls(doc_ids: list[str]) -> tuple[dict | None, str]:
    # ============================================================================
    # SCORE WHOLE CALLS that have no score yet: every speaker, every question. One
    # job; its answers land as `proposed`. replace_approved stays False, because a
    # first scoring has nothing to replace. Returns what ask_to_score returns.
    # ============================================================================
    from portutils.research import jobs
    if not doc_ids:
        return None, "No unscored call to score."
    n = len(doc_ids)
    what = (load_document(doc_ids[0]) or {}).get("title", doc_ids[0]) if n == 1 else f"{n} calls"
    spec = jobs.JobSpec(job_id=jobs.new_job_id(), kind="regenerate", docs=list(doc_ids), label=f"Score: {what}")
    return ask_to_score(spec, n)


def podcast_sources() -> list[dict]:
    """Every podcast in config/sources.yaml as {key, name, on_disk_latest}: fast, no network."""
    out = []
    for key, cfg in config.PODCAST_SOURCES.items():
        folder = RAW_COMMENTARY / "podcasts" / key
        names = sorted(p.name[:10] for p in folder.glob("*.md")) if folder.exists() else []
        out.append({"key": key, "name": cfg.get("name", key), "on_disk_latest": names[-1] if names else ""})
    return out


def check_podcast_sources(force: bool = False) -> list[dict]:
    # ============================================================================
    # FEED CHECK for the Add calls page: src/pipelines/check_sources.check_source
    # for every source, in parallel threads (each is mostly network wait). Cached
    # for _SOURCE_CHECK_TTL seconds so reopening the page is instant; `force`
    # re-checks. Read-only: nothing is written to data/raw.
    # ============================================================================
    import sys
    import time
    from concurrent.futures import ThreadPoolExecutor
    if not force and _source_cache["results"] is not None and time.time() - _source_cache["at"] < _SOURCE_CHECK_TTL:
        return _source_cache["results"]
    if str(_PIPELINES) not in sys.path:
        sys.path.insert(0, str(_PIPELINES))
    import check_sources
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(check_sources.check_source, list(config.PODCAST_SOURCES)))
    _source_cache.update(at=time.time(), results=results)
    return results


# ---------------------------------------------------------------------------
# Question summaries: model syntheses and the user's saved versions (plan 17-11).
# ---------------------------------------------------------------------------

SYNTHESES = ROOT / "data" / "processed" / "theme_scores" / "syntheses.jsonl"
# The user's summary versions, append-only like the ledger: a "replace" appends a row with the same
# name and replaces=<name>, so the replaced text stays in the file as history. No transcript text
# (the user's own words and the model's), so it is tracked in git like the syntheses.
SUMMARY_VERSIONS = ROOT / "data" / "processed" / "theme_scores" / "summary_versions.jsonl"


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def synthesis_text(row: dict) -> str:
    """One model synthesis as plain text: the read, the split, what would change it."""
    parts = [row.get("read", ""), row.get("disagreement", ""), row.get("would_change", "")]
    return "\n\n".join(p.strip() for p in parts if p and p.strip())


def summary_versions(row_id: str) -> list[dict]:
    # ============================================================================
    # EVERY VERSION OF ONE QUESTION'S SUMMARY, newest first, as
    # {name, text, author, created, kind: "user" | "model", replaced: bool}.
    # Model syntheses (syntheses.jsonl) appear as "AI synthesis · <batch>"; user
    # versions keep their "Summary N" name. A user name saved again with "replace"
    # shows its newest text as current and the older rows as replaced.
    # ============================================================================
    rows = []
    for s in _read_jsonl(SYNTHESES):
        if s.get("sub_theme_id") == row_id:
            rows.append({"name": f"AI synthesis · {s.get('batch', '')}", "text": synthesis_text(s),
                         "author": "model", "created": s.get("created", ""), "kind": "model", "replaced": False})
    user = [v for v in _read_jsonl(SUMMARY_VERSIONS) if v.get("row") == row_id]
    newest = {}
    for v in user:
        newest[v["name"]] = v["created"]
    for v in user:
        rows.append({"name": v["name"], "text": v.get("text", ""), "author": v.get("author", "user"),
                     "created": v.get("created", ""), "kind": "user",
                     "replaced": v["created"] != newest[v["name"]]})
    return sorted(rows, key=lambda r: r["created"], reverse=True)


@_writer()
def save_summary_version(row_id: str, text: str, replace: str | None = None) -> str:
    """Append one user summary version; returns its name ("Summary N", or `replace` when replacing)."""
    from datetime import timezone
    names = {v["name"] for v in _read_jsonl(SUMMARY_VERSIONS) if v.get("row") == row_id}
    name = replace or f"Summary {len(names) + 1}"
    row = {"row": row_id, "name": name, "text": text, "author": "user",
           "created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "replaces": replace or ""}
    SUMMARY_VERSIONS.parent.mkdir(parents=True, exist_ok=True)
    with SUMMARY_VERSIONS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return name


# ---- Approvals and edited justifications (17-12 backlog, user 2026-12-19) -------------------
# Both append-only beside the summary versions, with no transcript text (the user's and the
# model's own words), so tracked in git like them. An approval is tied to the exact TEXT it
# approved: once the text is edited, the old approval no longer applies, and the new text
# can be approved before or after any further edit.
APPROVALS = ROOT / "data" / "processed" / "theme_scores" / "approvals.jsonl"
# A user's edit of one answer's justification. The ledger row's own summary stays as the model
# wrote it; the page shows the newest edit, and approving the justification never approves the
# response's score (that stays the ledger's status).
JUSTIFICATIONS = ROOT / "data" / "processed" / "theme_scores" / "justification_versions.jsonl"


@_writer()
def _append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _utc_now() -> str:
    from datetime import timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def text_approved(kind: str, key: str, text: str) -> bool:
    """Is this exact text approved? kind 'summary' (key = sub-theme id) or 'justification' (cell key)."""
    last = None
    for a in _read_jsonl(APPROVALS):
        if a.get("kind") == kind and a.get("key") == key and a.get("text") == text:
            last = a
    return bool(last and last.get("approved"))


@_writer()
def set_text_approved(kind: str, key: str, text: str, approved: bool) -> None:
    """Append an approval (or its withdrawal) for this exact text."""
    _append_jsonl(APPROVALS, {"kind": kind, "key": key, "text": text, "approved": bool(approved),
                              "author": "user", "created": _utc_now()})


def justification_text(key: str, model_text: str) -> tuple[str, bool]:
    """(text shown, edited?): the newest user edit of this answer's justification, else the model's."""
    edits = [j for j in _read_jsonl(JUSTIFICATIONS) if j.get("key") == key]
    return (edits[-1]["text"], True) if edits else (model_text, False)


@_writer()
def save_justification(key: str, text: str) -> None:
    """Append the user's edited justification for one answer (cell key)."""
    _append_jsonl(JUSTIFICATIONS, {"key": key, "text": text, "author": "user", "created": _utc_now()})
