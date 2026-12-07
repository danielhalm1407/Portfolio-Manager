"""REALISED vs UNREALISED — splitting each leg's contribution by what has been banked (2026-12-07).

WHY THIS MODULE EXISTS
----------------------
The console's stacked chart shows each leg's cumulative contribution to the book. The user's
next question is how much of that is BANKED (realised by the book's own rebalancing sales) and how
much is still only marked (unrealised, on the units still held). The watch list's Realised column
was always "+$0" for the model books because they have no fills; but a rebalanced book does trade:
every rebalance sells some of what has risen and buys what has fallen, and each sale realises.

HOW THE SPLIT IS DONE
---------------------
The weight path IS the trade list. Holding during bar t is ``w_t * V_{t-1} / P_{t-1}`` units,
bought or sold at the close of bar t-1, exactly the holding ``ReturnAttribution`` implies (its
contribution ``w_t * r_t * V_{t-1}`` is these units times the price change). Each change of units
is a trade at that close, booked with AVERAGE COST:
  - a sale (or a flip through zero) realises ``closed units x (price - average cost)``;
  - a purchase moves the average cost and realises nothing.
Unrealised is ``units held x (price - average cost)``. Per leg, realised + unrealised equals the
leg's cumulative contribution EXACTLY, so the two stacks always add up to the stacked chart.

WINDOW. Like every console figure, the window is rebased: positions are opened at the first bar's
close, so realised starts at zero and only trades INSIDE the window realise anything.

Caveats, stated: no costs, no financing on leverage (the attribution's own convention), and for a
recorded (personal) weight path these are the weights' implied trades, not the broker's fills.

RECORDED BOOKS: REALISE ONLY ON A REAL SALE (2026-12-07). A personal book's weights move for
reasons other than trading that ticker: buying SLVP adds money to the book, so COPG's weight (and
its implied units, in book-percent terms) falls although no COPG was sold. Booking that fall as a
sale made COPG's realised P&L jump on 3 February, six days before its first actual sale on
9 February. With ``trade_days`` given, a shrink on a bar with no recorded fill for that ticker is
NOT realised: its gain is parked as PENDING, which stays in unrealised. The next real sale
releases the share of pending equal to the share of the position it sells. Realised + unrealised
still equals the leg's contribution exactly; only the timing of "banked" changes.


Pure: no IO.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def trade_day_mask(fills: pd.DataFrame, index: pd.DatetimeIndex, columns) -> pd.DataFrame:
    # ============================================================================
    # WHICH (date, ticker) CELLS HAD A REAL FILL, on the weight path's own dates.
    # A fill on a non-price date (a weekend, a holiday) lands on the next price date on or after
    # it: that is the first date whose recorded weights can reflect it. Fills after the last
    # date are dropped. `fills` needs `Date` and `symbol` columns (console_data.load_fills).
    # ============================================================================
    mask = pd.DataFrame(False, index=index, columns=columns)
    if fills is None or fills.empty or not len(index):
        return mask
    rows = fills[fills.symbol.isin(set(columns))]
    # searchsorted(side="left"): the first index date >= the fill date.
    pos = index.searchsorted(pd.DatetimeIndex(rows.Date), side="left")
    for p, sym in zip(pos, rows.symbol):
        if p < len(index):
            mask.iat[p, mask.columns.get_loc(sym)] = True
    return mask


def realised_unrealised(prices: pd.DataFrame, weights: pd.DataFrame, *, shift_weights: bool = False,
                        base: float = 100.0,
                        trade_days: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    # ============================================================================
    # PER-TICKER CUMULATIVE REALISED AND UNREALISED P&L, in units of `base` (100 = percent points
    # of the book's starting value, the same units as ReturnAttribution's cum_col).
    # Called by chart.sleeve_figure in its "pnl" mode, once per redraw (one pass over the bars).
    #
    # prices        : window closes, one column per ticker (forward-filled here)
    # weights       : beginning-of-bar weights on the same index and columns (the attribution's
    #                 input); pass shift_weights=True for a recorded POST-trade path, as there
    # trade_days    : optional bool frame (trade_day_mask), True where the ticker really traded on
    #                 that date. None = every weight change is a trade (the model books).
    # Returns (realised, unrealised), both T x N, 0.0 on the first bar.
    # ============================================================================
    px = prices.ffill()
    w = weights.reindex(index=px.index, columns=px.columns).fillna(0.0)
    # A post-trade path describes the holding from the NEXT bar on: the same shift the
    # attribution applies, so both see one set of holdings.
    if shift_weights:
        w = w.shift(1).fillna(0.0)
    # The fill mask gets the SAME shift, so row t says "the trade booked at bar t (at the close
    # of t-1) was a real fill". Without a mask every bar is a trading bar.
    if trade_days is not None:
        # fill_value rather than fillna: no object-dtype downcast warning from pandas.
        td = trade_days.reindex(index=px.index, columns=px.columns, fill_value=False).astype(bool)
        if shift_weights:
            td = td.shift(1, fill_value=False)
        T = td.to_numpy()
    else:
        T = np.ones(px.shape, dtype=bool)
    P = px.to_numpy(dtype=float)
    W = w.to_numpy(dtype=float)
    n, k = P.shape
    real = np.zeros((n, k))
    unreal = np.zeros((n, k))
    qty = np.zeros(k)        # units held
    avg = np.zeros(k)        # average cost of those units
    banked = np.zeros(k)     # cumulative realised
    pending = np.zeros(k)    # gains of units shed WITHOUT a real fill, held back from realised
    value = base             # book value, V
    for t in range(1, n):
        prev = P[t - 1]
        # A ticker with no price at the trade close cannot be traded: hold nothing in it.
        ok = np.isfinite(prev) & (prev > 0)
        target = np.where(ok, W[t] * value / np.where(ok, prev, 1.0), 0.0)
        # --- Book the trade at the previous close, average cost --------------------------
        same_side = np.sign(target) == np.sign(qty)
        # Units of the OLD position closed: part of it when shrinking on the same side, all of
        # it when the target is flat or on the other side; signed like the old position.
        closed = np.where(same_side, np.where(np.abs(target) < np.abs(qty), qty - target, 0.0), qty)
        price_now = np.where(ok, prev, avg)
        gain = closed * (price_now - avg)
        real_fill = T[t]
        # A real sale banks its own gain plus the matching share of pending: selling half the
        # position releases half of what earlier non-trade shrinks parked.
        frac = np.where(qty != 0, np.abs(closed) / np.where(qty != 0, np.abs(qty), 1.0), 0.0)
        release = np.where(real_fill, pending * np.clip(frac, 0.0, 1.0), 0.0)
        banked += np.where(real_fill, gain, 0.0) + release
        # A shrink with no fill behind it (the book grew elsewhere) is parked, not banked.
        pending += np.where(real_fill, 0.0, gain) - release
        kept = qty - closed
        # New units bought (or sold short) beyond what was kept; their cost moves the average.
        opened = target - kept
        avg = np.where(target != 0, (kept * avg + opened * price_now) / np.where(target != 0, target, 1.0), 0.0)
        qty = target
        # The trade happened AT THE CLOSE OF t-1, so bar t-1 is restated post-trade (2026-12-07).
        # Booking it on bar t drew COPG's 3 February sale as a step on 4 February, one bar after
        # its marker. A trade at the closing price moves nothing between the two parts' sum, so
        # the restated row still adds up to the contribution at t-1.
        real[t - 1] = banked
        unreal[t - 1] = np.where(qty != 0, qty * (price_now - avg), 0.0) + pending
        # --- Mark the bar ------------------------------------------------------------------
        cur = P[t]
        move = np.where(np.isfinite(cur) & ok, cur - prev, 0.0)
        value += float(np.sum(qty * move))
        mark = np.where(np.isfinite(cur), cur, prev)
        real[t] = banked
        # Pending stays in unrealised until a real sale banks it, so the two still sum to the
        # contribution. A fully exited ticker (qty 0, no fill) keeps its pending there too.
        unreal[t] = np.where(qty != 0, qty * (mark - avg), 0.0) + pending
    cols, idx = px.columns, px.index
    return pd.DataFrame(real, index=idx, columns=cols), pd.DataFrame(unreal, index=idx, columns=cols)
