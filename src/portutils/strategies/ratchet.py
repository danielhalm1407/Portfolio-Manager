"""
RATCHET PUT — the Quant Guild classroom rule (episode 116, ``haqep.ipynb``), booked as fills.

WHY THIS MODULE EXISTS (2026-12-24, user)
-----------------------------------------
The lecture buys one put, takes each new high in its value as cash, and buys SPY with that cash. Its
"effective basis" chart shows the cost of each share falling through 2022. The user wants that rule
beside our own, on the same dates, with the same read-outs.

WHAT THE LECTURE ASSUMES, READ AS TRADES
----------------------------------------
2.5% of the capital buys a put struck at the first close, covering every share, with no expiry. It
is worth ``max(strike - price, 0)``. On each new low the rise in that value becomes cash, and the
holder still has the protection. The only trade that does this is selling the put and buying one
struck at today's price FOR NOTHING, so that is what is booked here. It is the same shape as our own
step-down rule, which makes the two comparable: ours pays a market price for the lower put.

The lecture also withholds the first 2.5% it harvests, as "repaying the premium", and buys no shares
with it. It then values the portfolio as shares times price, so that cash is in no total, although
the premium had already been paid from the capital: the premium is charged twice. Here every sale is
booked at the full gain and the withheld part stays in the portfolio as cash. The shares bought are
the lecture's to the last decimal, and the value is the lecture's plus that cash.

CORRECTED 2026-12-24 (user). Those first sales used to be booked at zero, to match the lecture's
value line. Realised profit then sat at -2.5 points through several harvests, while the lecture's
own ``net_put_profit_realized`` was climbing back to zero.

``priced=True`` runs the same rule with market-style prices instead: a one-year put bought at the
modelled price for every share, each swap at modelled prices with the bid/ask, settled at expiry.
It withholds nothing: whatever a swap releases buys shares.

This is a replication written as one loop, not a rule for ``PortfolioSimulator``: the lecture's put
has no price the simulator could mark. It returns the same ``series`` and ``blotter`` shapes, so
every shared figure, trade log and attribution reads it like any other run.

Pure: no IO, no plotting.
"""

import numpy as np
import pandas as pd

from .attribution import BARS_PER_YEAR, put_value
from .instruments.vol import SPIKE_SPEED, damp_spike

# The lecture's own settings: share of capital spent on the put, and strike over the first close.
PREMIUM_PCT = 0.025


def ratchet_put(spot, iv, underlying="SPY", priced=False, half_spread=0.02, rate=0.02,
                div_yield=0.0):
    """Run the rule from the first bar of ``spot``. Returns ``{"series", "blotter"}``.

    Starting capital is the first close, the convention of ``run_config``, so its values and units
    can be read beside ours. ``iv`` prices the puts when ``priced`` and is otherwise only reported.
    """
    spot, iv = spot.astype(float), iv.astype(float)
    capital = first = float(spot.iloc[0])
    # The lecture's put never expires; the label needs a bar, and the last one is never reached.
    expiry = int(BARS_PER_YEAR) if priced else len(spot)

    def value(t, strike):
        # One put, at the mid. Intrinsic only in the lecture's version.
        intrinsic = max(strike - spot.iloc[t], 0.0)
        if not priced or t >= expiry:
            return intrinsic
        tau = (expiry - t) / BARS_PER_YEAR
        # The same damped volatility level our own rules are priced with.
        base = damp_spike(float(iv.iloc[t]), tau, speed=SPIKE_SPEED)
        return put_value(spot.iloc[t], strike, tau, base, spot.iloc[t], rate=rate,
                         div_yield=div_yield)[0]

    if priced:
        # Every share is covered, so the price of the put decides how many shares are affordable.
        ask = value(0, first) * (1 + half_spread)
        units = capital / (first + ask)
        premium = units * ask
    else:
        premium = capital * PREMIUM_PCT
        units = (capital - premium) / first
        ask = premium / units
    puts, strike, taken, aside = units, first, 0.0, 0.0
    fills, rows = [], []

    def book(t, symbol, side, qty, price):
        fills.append({"ts": spot.index[t], "symbol": symbol, "side": side, "qty": qty,
                      "price": price, "notional": side * qty * price})

    leg = lambda k: f"{underlying} P {k:.2f} @b{expiry}"  # noqa: E731
    book(0, underlying, 1, units, first)
    book(0, leg(strike), 1, puts, ask)
    for t, px in enumerate(spot):
        cash = 0.0
        if priced and t == expiry and puts:
            # Settled at its exercise value, with nothing bought in its place.
            cash = puts * value(t, strike)
            book(t, leg(strike), -1, puts, value(t, strike))
            puts = 0.0
        elif puts and px < strike and not priced:
            gain = puts * (strike - px)
            # Only what is harvested beyond the premium buys shares. The rest is held as cash (see
            # the module note).
            cash = max(taken + gain - premium, 0.0) - max(taken - premium, 0.0)
            aside += gain - cash
            taken += gain
            book(t, leg(strike), -1, puts, strike - px)
            book(t, leg(px), 1, puts, 0.0)
            strike = px
        elif puts and t and px < strike:
            bid, new = value(t, strike) * (1 - half_spread), value(t, px) * (1 + half_spread)
            # A new low by a few cents would cost more in bid/ask than the lower strike releases.
            if bid > new:
                cash = puts * (bid - new)
                taken += cash
                book(t, leg(strike), -1, puts, bid)
                book(t, leg(px), 1, puts, new)
                strike = px
        if cash > 0:
            book(t, underlying, 1, cash / px, px)
            units += cash / px
        mark = puts * value(t, strike) if priced else 0.0
        # The first day is the capital itself, before the premium, as in ``run_config``. The
        # lecture's own value line starts 2.5% lower.
        rows.append({"equity": capital if t == 0 else units * px + aside + mark, "spot": px,
                     "state": "HEDGED" if puts else "FLAT", "drawdown": 1 - px / spot.iloc[:t + 1].max(),
                     # What the put has returned so far over what it cost.
                     "multiple": (taken + mark) / premium if puts else np.nan,
                     "iv": iv.iloc[t]})
    return {"series": pd.DataFrame(rows, index=spot.index), "blotter": pd.DataFrame(fills)}
