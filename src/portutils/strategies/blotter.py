"""
BLOTTER — what a simulated option strategy held and traded, read back from its fills.

WHY THIS MODULE EXISTS (2026-12-23)
-----------------------------------
``PortfolioSimulator.blotter()`` lists fills, and ``scoring.classify_option_events`` names what each
day was (open, roll, step, monetise). Neither says what was still HELD afterwards, or puts the
trade beside the drawdown and the multiple that caused it. Each figure was left to work that out
for itself, so new pages kept shipping with less detail than old ones. Positions and the readable
trade log are therefore built here once, for the hovers, the published tables and the saved CSVs.

THE FILLS ARE THE SOURCE OF TRUTH, as in ``portfolio/run_records.py``: nothing here asks the rule
what it thinks it holds. The rule's per-day read-outs (drawdown, multiple, iv) are only joined on.

Pure: no IO, no simulator, no plotting.
"""

import re

import numpy as np
import pandas as pd

from ..portfolio.book import Position
from .scoring import classify_option_events, is_option_symbol

# "SPY P 625.94 @b63" -> right, strike, expiry bar. The format is OptionLeg.symbol's.
_LEG = re.compile(r" ([PC]) ([\d.]+) @b(\d+)$")


def leg_terms(symbol):
    """``(right, strike, expiry_bar)`` of an option symbol, or None for anything else."""
    hit = _LEG.search(symbol)
    return None if hit is None else (hit.group(1), float(hit.group(2)), int(hit.group(3)))


def positions(blotter, underlying, index=None):
    """Holdings AFTER each day's fills: ``units`` of the underlying, ``contracts`` of options net of
    any short legs, with ``units_traded`` and ``contracts_traded`` on the day. On ``index`` when given, else trade days only.
    """
    blot = blotter.assign(ts=pd.to_datetime(blotter["ts"]),
                          signed=blotter["side"] * blotter["qty"])
    option = blot["symbol"].apply(is_option_symbol, underlying=underlying)
    # Summed per day first: a roll sells one leg and buys another at the same timestamp.
    traded = pd.DataFrame({
        "units_traded": blot[blot["symbol"] == underlying].groupby("ts")["signed"].sum(),
        "contracts_traded": blot[option].groupby("ts")["signed"].sum()}).fillna(0.0).sort_index()
    out = pd.DataFrame({"units": traded["units_traded"].cumsum(),
                        "contracts": traded["contracts_traded"].cumsum(),
                        "units_traded": traded["units_traded"],
                        "contracts_traded": traded["contracts_traded"]})
    # Selling in slices leaves float dust, which would print as "-0.00 contracts held".
    out["contracts"] = out["contracts"].where(out["contracts"].abs() > 1e-9, 0.0)
    if index is not None:
        full = out.reindex(pd.DatetimeIndex(index))
        full[["units", "contracts"]] = full[["units", "contracts"]].ffill().fillna(0.0)
        both = ["units_traded", "contracts_traded"]
        full[both] = full[both].fillna(0.0)
        return full
    return out


def realised_gains(blotter, underlying):
    """Profit banked on each trade day at average cost, as columns ``underlying`` and ``options``.

    Through the same ``Position`` the simulator and the live book use. A sale for more than its
    replacement costs releases cash without necessarily making a profit: the profit is the sale
    against what THAT option cost, bid/ask included.
    """
    held, rows = {}, []
    for f in blotter.itertuples():
        gain = held.setdefault(f.symbol, Position(f.symbol)).apply_fill(f)
        rows.append((pd.Timestamp(f.ts), "underlying" if f.symbol == underlying else "options", gain))
    out = pd.DataFrame(rows, columns=["ts", "leg", "gain"])
    return (out.pivot_table(index="ts", columns="leg", values="gain", aggfunc="sum")
            .reindex(columns=["underlying", "options"]).fillna(0.0).astype(float))


def cost_basis(series, blotter, underlying):
    """What each unit of the underlying still held has cost, net of cash, on every day (2026-12-24).

    ``basis`` = (starting capital - cash in hand) / units held. It is the price of the underlying at
    which the portfolio is worth exactly what it started with, counting any options held as nothing.
    Premium therefore raises it, and money taken from options lowers it, whether that money buys
    units or stays in cash. With no cash it is the lecture's "effective basis": capital / units.

    Returns ``basis``, ``units`` and ``cash`` per day, in the units of ``series``.
    """
    capital = float(series["equity"].astype(float).iloc[0])
    spent = blotter.assign(ts=pd.to_datetime(blotter["ts"])).groupby("ts")["notional"].sum()
    cash = capital - spent.cumsum().reindex(series.index, method="ffill").fillna(0.0)
    # Float dust, which would print as "-0.00".
    cash = cash.where(cash.abs() > 1e-9, 0.0)
    units = positions(blotter, underlying, index=series.index)["units"]
    return pd.DataFrame({"basis": (capital - cash) / units, "units": units, "cash": cash})


def trade_log(series, blotter, underlying):
    """One readable row per day the options traded: what happened, why, and what was left.

    ``series`` is ``build_series_frame``'s per-day frame. ``drawdown`` is the UNDERLYING's fall from
    the rule's reference high, the number the sale trigger tests, and ``multiple`` is the put's
    value over its cost on that day. Prices are the fills', so any bid/ask cost is in them.
    """
    events = classify_option_events(blotter, underlying)
    if not len(events):
        return pd.DataFrame()
    blot = blotter.assign(ts=pd.to_datetime(blotter["ts"]))
    held = positions(blotter, underlying)
    read = series.reindex(pd.DatetimeIndex(events["ts"]))

    def legs(ts, side):
        # "2.40 x 142.10 at 3.05": contracts, strike, price paid or received.
        day = blot[(blot["ts"] == ts) & (blot["side"] == side)]
        parts = [(leg_terms(r.symbol), r) for r in day.itertuples()]
        return ", ".join(f"{r.qty:.2f} x {t[1]:.2f} at {r.price:.2f}" for t, r in parts if t)

    column = lambda name: (pd.to_numeric(read[name], errors="coerce").to_numpy()  # noqa: E731
                           if name in read else np.full(len(events), np.nan))
    at = held.reindex(pd.DatetimeIndex(events["ts"]))
    return pd.DataFrame({
        "date": pd.DatetimeIndex(events["ts"]), "event": events["event"].to_numpy(),
        "underlying_price": column("spot"), "drawdown": column("drawdown"),
        "multiple": column("multiple"), "iv": column("iv"),
        "options_sold": [legs(pd.Timestamp(t), -1) for t in events["ts"]],
        "options_bought": [legs(pd.Timestamp(t), 1) for t in events["ts"]],
        "contracts_held": at["contracts"].to_numpy(),
        "units_traded": at["units_traded"].to_numpy(), "units_held": at["units"].to_numpy(),
        "equity": column("equity")})
