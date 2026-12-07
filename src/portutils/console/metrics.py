"""Period statistics for the console's watch list.

Every function takes a WIDE price frame (DatetimeIndex x one column per ticker) and a
[start, end] window, and returns a per-ticker frame. Missing data stays NaN all the way through:
a ticker with no prices in the window must render as "—", and a 0.0 here would read as "flat",
which is a claim about the market rather than an admission of no data.

Definitions (all over the window, not since inception):
  total_return   last / first - 1, first and last being the first and last valid prices
  max_drawdown   worst fall from the running peak, with the peak RESET at the window start —
                 the same convention 13-02 uses, so a window does not inherit a drawdown that
                 began before it
  peak / peak_date  the highest close inside the window
  unrealised_pnl qty x (last - first): the mark-to-market gain on the quantity held across the
                 period. On the demo book qty is constant, so this is the whole period P&L
  realised_pnl   passed in, never derived: it needs fills, which only the caller has
"""

from __future__ import annotations

import numpy as np
import pandas as pd

METRIC_COLUMNS = ["total_return", "realised_pnl", "unrealised_pnl", "max_drawdown",
                  "peak", "peak_date", "weight", "value", "last_price", "pnl_return"]


def window(prices: pd.DataFrame, start, end) -> pd.DataFrame:
    """Rows of ``prices`` inside [start, end], inclusive at both ends."""
    idx = prices.index
    return prices.loc[(idx >= pd.Timestamp(start)) & (idx <= pd.Timestamp(end))]


def period_metrics(prices: pd.DataFrame, start, end) -> pd.DataFrame:
    """Per-ticker total return, max drawdown, peak, peak date and last price over the window."""
    w = window(prices, start, end)
    rows = {}
    for col in prices.columns:
        s = w[col].dropna().astype(float)
        if s.empty:
            # No prices at all in the window: every field NaN, so the row renders as dashes.
            rows[col] = {"total_return": np.nan, "max_drawdown": np.nan, "peak": np.nan,
                         "peak_date": pd.NaT, "last_price": np.nan, "first_price": np.nan,
                         "max_drawdown_px": np.nan}
            continue
        # Running peak from the window start; drawdown is the gap below it, most negative wins.
        running_peak = s.cummax()
        dd = s / running_peak - 1.0
        rows[col] = {
            "total_return": s.iloc[-1] / s.iloc[0] - 1.0,
            "max_drawdown": float(dd.min()),
            "peak": float(s.max()),
            "peak_date": s.idxmax(),
            "last_price": float(s.iloc[-1]),
            "first_price": float(s.iloc[0]),
            # The same worst fall in PRICE units (trough minus its running peak), so a position's
            # drawdown in dollars is simply qty times this.
            "max_drawdown_px": float((s - running_peak).min()),
        }
    return pd.DataFrame.from_dict(rows, orient="index")


def book_metrics(prices: pd.DataFrame, qty: dict, start, end,
                 realised: dict | None = None) -> pd.DataFrame:
    """Period metrics plus value, weight and P&L for a book of quantities.

    ``qty`` maps ticker -> units held across the window (the demo book holds them constant).
    Tickers outside ``qty`` are watch-only: weight, value and P&L stay NaN. ``weight`` is value
    over the book's total value at the window END, so weights sum to 1 over the priced holdings.
    """
    realised = realised or {}
    m = period_metrics(prices, start, end)
    held = {t: float(q) for t, q in qty.items() if t in m.index}
    m["value"] = np.nan
    m["unrealised_pnl"] = np.nan
    m["realised_pnl"] = np.nan
    m["max_drawdown_usd"] = np.nan
    for t, q in held.items():
        if pd.isna(m.at[t, "last_price"]):
            continue
        m.at[t, "value"] = q * m.at[t, "last_price"]
        # Mark-to-market over the window on the quantity held across it.
        m.at[t, "unrealised_pnl"] = q * (m.at[t, "last_price"] - m.at[t, "first_price"])
        m.at[t, "realised_pnl"] = float(realised.get(t, 0.0))
        # Drawdown in dollars on the quantity held (qty x worst fall in price).
        m.at[t, "max_drawdown_usd"] = q * m.at[t, "max_drawdown_px"]
    total_value = m["value"].sum(min_count=1)
    m["weight"] = m["value"] / total_value if total_value and np.isfinite(total_value) else np.nan
    # The P&L return: (realised + unrealised) over the value the position STARTED the window
    # at. Distinct from total_return, which is the instrument's price move with no position.
    start_value = pd.Series({t: q * m.at[t, "first_price"] for t, q in held.items()}, dtype=float)
    pnl = m["realised_pnl"].fillna(0.0) + m["unrealised_pnl"]
    m["pnl_return"] = pnl / start_value.reindex(m.index)
    # Total P&L in dollars: what "TR" means when its column is switched to $.
    m["total_pnl"] = pnl
    return m


def theme_rollup(metrics: pd.DataFrame, theme_map: pd.DataFrame) -> pd.DataFrame:
    """One 'overall' row per theme.

    Weighted by each member's window-start value where the theme has holdings; equal-weighted
    across priced members where it has none (a watch-only theme like Hyperscalers still gets an
    overall return line). P&L and value SUM. The basket's true drawdown would need its combined
    value path, which this per-ticker frame does not carry, so the overall drawdown here is the
    same weighted mean of member drawdowns — the UI tooltip says so, rather than passing it off
    as the basket's own drawdown.
    """
    out = {}
    tm = theme_map.set_index("ticker")
    for theme, members in tm.groupby("theme").groups.items():
        sub = metrics.reindex([t for t in members if t in metrics.index])
        priced = sub.dropna(subset=["total_return"])
        if priced.empty:
            out[theme] = {c: np.nan for c in METRIC_COLUMNS}
            continue
        start_val = (priced["value"] / (1.0 + priced["total_return"])) if "value" in priced else None
        if start_val is not None and start_val.notna().any() and start_val.sum() > 0:
            wts = start_val.fillna(0.0) / start_val.sum()
        else:
            wts = pd.Series(1.0 / len(priced), index=priced.index)
        out[theme] = {
            "total_return": float((wts * priced["total_return"]).sum()),
            "max_drawdown": float((wts * priced["max_drawdown"]).sum()),
            "realised_pnl": sub["realised_pnl"].sum(min_count=1),
            "unrealised_pnl": sub["unrealised_pnl"].sum(min_count=1),
            "value": sub["value"].sum(min_count=1),
            "total_pnl": sub["total_pnl"].sum(min_count=1) if "total_pnl" in sub else np.nan,
            # Sum of member dollar drawdowns: an upper bound on the basket's own, since members'
            # troughs need not coincide. Labelled as such by the same tooltip as the % figure.
            "max_drawdown_usd": (sub["max_drawdown_usd"].sum(min_count=1)
                                 if "max_drawdown_usd" in sub else np.nan),
            "weight": sub["weight"].sum(min_count=1),
            "peak": np.nan, "peak_date": pd.NaT, "last_price": np.nan,
        }
        pnl = (out[theme]["realised_pnl"] if pd.notna(out[theme]["realised_pnl"]) else 0.0) \
            + (out[theme]["unrealised_pnl"] if pd.notna(out[theme]["unrealised_pnl"]) else np.nan)
        sv = start_val.sum() if start_val is not None else np.nan
        out[theme]["pnl_return"] = pnl / sv if sv and np.isfinite(sv) and sv > 0 else np.nan
    return pd.DataFrame.from_dict(out, orient="index")


def portfolio_overview(metrics: pd.DataFrame) -> dict:
    """The single top row: the whole book's P&L, value and return over the window."""
    held = metrics.dropna(subset=["value"])
    if held.empty:
        return {c: np.nan for c in METRIC_COLUMNS}
    start_val = (held["value"] - held["unrealised_pnl"]).sum()
    pnl = held["realised_pnl"].fillna(0.0).sum() + held["unrealised_pnl"].sum()
    return {
        "total_return": pnl / start_val if start_val > 0 else np.nan,
        "realised_pnl": held["realised_pnl"].sum(),
        "unrealised_pnl": held["unrealised_pnl"].sum(),
        "max_drawdown": np.nan, "peak": np.nan, "peak_date": pd.NaT,
        "weight": 1.0, "value": held["value"].sum(), "last_price": np.nan,
        "pnl_return": pnl / start_val if start_val > 0 else np.nan,
        "total_pnl": pnl,
    }


def portfolio_drawdown(prices: pd.DataFrame, qty: dict, start, end, usd: bool = False) -> float:
    """Max drawdown of the book's own value path over the window (peak reset at start).

    ``usd=True`` gives the same worst fall in dollars rather than as a fraction.
    """
    w = window(prices, start, end)
    cols = [t for t in qty if t in w.columns]
    if not cols:
        return np.nan
    # Forward-fill so a ticker with a holiday gap does not drop the whole book to NaN that bar.
    val = (w[cols].ffill() * pd.Series({t: float(qty[t]) for t in cols})).sum(axis=1, min_count=1).dropna()
    if val.empty:
        return np.nan
    if usd:
        return float((val - val.cummax()).min())
    return float((val / val.cummax() - 1.0).min())
