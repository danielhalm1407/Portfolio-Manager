"""
PUT PRICE CHECK — our synthetic put price set beside a real listed put's price (13-04).

WHY THIS MODULE EXISTS
----------------------
Every hedge result on the published pages prices SYNTHETIC puts: IBKR's real 30-day ATM implied
vol for the underlying is the ``base`` of a synthetic smirk surface (``instruments/vol.py``), and
Black-Scholes-Merton prices the leg (``attribution.put_value``, the v2 pricer). In November 2026
real SPY and SMH puts at IBKR spiked visibly, and the question is whether our prices would have
spiked as much. These helpers price a REAL listed contract (fixed strike and expiry) with the v2
pricer day by day, back the implied vol out of the real price, and turn IBKR's hourly option bars
into daily closes, so the comparison script can separate two possible causes of a gap:

    level   the ATM vol we feed in is wrong (IBKR's series, or a bad print in it)
    shape   the vol is right at the money but the surface's skew / term terms are wrong for this
            strike and tenor

Pure: no IO, no IBKR, no plotting. The cell script that uses it lives in
``research/put_option_hedging/`` (13-04 Task 3).
"""

import numpy as np
import pandas as pd

from portutils.strategies.attribution import put_value
from portutils.strategies.instruments.pricing import black_scholes_put

# Calendar-day year for a LISTED contract's time to expiry. The simulator counts trading bars over
# 252; a listed contract has a calendar expiry date, and days/365 is the market convention for it.
DAYS_PER_YEAR = 365.0


def synthetic_put_path(spot, atm_iv, strike, expiry, rate=0.02, div_yield=0.0, **vol_kwargs):
    # ============================================================================
    # SYNTHETIC PRICE PATH FOR ONE LISTED CONTRACT.
    # Called by the comparison script once per contract. For each date in `spot`, prices the put
    # with the v2 convention the published study uses: base = that date's real ATM implied vol and
    # spot_ref = that date's spot, so the strike's moneyness (and its place on the smirk) moves
    # with the market. Returns a DataFrame indexed like `spot`:
    #   price   the v2 put price
    #   iv_fed  the vol the pricer actually used AT THIS STRIKE (base + term + skew + smile, clipped)
    #   tau     years to expiry, calendar days / 365
    # Dates on or after expiry, and dates with no ATM vol, are left as NaN rather than priced.
    # ============================================================================
    spot = pd.Series(spot, dtype=float)
    # Align the vol to the spot dates; a missing vol is a missing price, never a guessed one.
    atm = pd.Series(atm_iv, dtype=float).reindex(spot.index)
    expiry = pd.Timestamp(expiry)
    rows = []
    for ts, s in spot.items():
        # Calendar days to expiry from the close of this date.
        tau = (expiry - pd.Timestamp(ts).normalize()).days / DAYS_PER_YEAR
        base = atm.loc[ts]
        if tau <= 0 or not np.isfinite(base) or not np.isfinite(s):
            rows.append((np.nan, np.nan, tau))
            continue
        # The same call the rule and the attribution make, so this path is the study's own price.
        price, iv = put_value(s, strike, tau, base, s, rate=rate, div_yield=div_yield,
                              **vol_kwargs)
        rows.append((price, iv, tau))
    return pd.DataFrame(rows, index=spot.index, columns=["price", "iv_fed", "tau"])


def american_put(spot, strike, tau, vol, rate=0.02, div_yield=0.0, steps=200):
    # ============================================================================
    # AMERICAN PUT — Cox-Ross-Rubinstein binomial tree with a continuous dividend yield.
    # Listed SPY / QQQ / SMH options are American: the holder may exercise at any time, so a deep
    # in-the-money put never trades below its intrinsic value, where a European put can (measured
    # 2026-12-06: SPY 770P was ~80 points in the money at the 20 November trough, and backing a
    # European vol out of its price gave 0.186, far too low). Used to back IMPLIED vol out of real
    # prices on the same footing the market prices them, and to show how much early exercise is
    # worth against the European pricer the study uses. Scalar inputs; ~1 ms at 200 steps.
    # ============================================================================
    if not all(np.isfinite(x) for x in (spot, strike, tau, vol)) or tau <= 0 or vol <= 0:
        # Expired or degenerate: the exercise value, available now.
        return max(strike - spot, 0.0)
    dt = tau / steps
    # CRR up / down factors and the risk-neutral up probability under rate and dividend yield.
    u = np.exp(vol * np.sqrt(dt))
    d = 1.0 / u
    q = (np.exp((rate - div_yield) * dt) - d) / (u - d)
    disc = np.exp(-rate * dt)
    # Spot at every terminal node, highest first, and the payoff there.
    j = np.arange(steps + 1)
    s_nodes = spot * u ** (steps - j) * d ** j
    value = np.maximum(strike - s_nodes, 0.0)
    # Step back through the tree: at each node take the larger of holding (discounted expectation)
    # and exercising now. That max is the whole difference from a European put.
    for n in range(steps - 1, -1, -1):
        s_nodes = s_nodes[:-1] / u
        hold = disc * (q * value[:-1] + (1.0 - q) * value[1:])
        value = np.maximum(hold, strike - s_nodes)
    return float(value[0])


def implied_vol_from_put(price, spot, strike, tau, rate=0.02, div_yield=0.0,
                         lo=1e-4, hi=5.0, tol=1e-10, max_iter=200, american=False):
    # ============================================================================
    # IMPLIED VOL BACKED OUT OF A REAL PUT PRICE (European BSM, or American with american=True).
    # Bisection on black_scholes_put, which is monotone increasing in vol, so a bracketed search
    # always converges. Returns NaN, never raises, when no vol in [lo, hi] can reproduce the price:
    # below the discounted intrinsic (a real American put can trade there) or above the price at
    # `hi`. Bisection rather than Newton because deep out-of-the-money puts have tiny vega, where
    # Newton steps overshoot.
    # ============================================================================
    if not all(np.isfinite(x) for x in (price, spot, strike, tau)) or tau <= 0 or price <= 0:
        return float("nan")
    # One pricing function for the whole search, so the bracket test and the bisection agree. The
    # American tree is slower, so its search stops at a looser tolerance (1e-6 in vol is far below
    # anything the comparison can resolve).
    if american:
        price_at = lambda v: american_put(spot, strike, tau, v, rate=rate, div_yield=div_yield)
        tol = max(tol, 1e-6)
    else:
        price_at = lambda v: black_scholes_put(spot, strike, tau, v, rate=rate,
                                               div_yield=div_yield)
    f_lo = price_at(lo) - price
    f_hi = price_at(hi) - price
    # No sign change: the price is outside what any vol in the bracket can produce.
    if f_lo > 0 or f_hi < 0:
        return float("nan")
    a, b = lo, hi
    for _ in range(max_iter):
        mid = 0.5 * (a + b)
        f_mid = price_at(mid) - price
        # Keep the half of the bracket that still contains the root.
        if f_mid > 0:
            b = mid
        else:
            a = mid
        if b - a < tol:
            break
    return 0.5 * (a + b)


def daily_close_from_bars(bars):
    # ============================================================================
    # HOURLY OPTION BARS -> ONE CLOSE PER TRADING DATE.
    # IBKR serves options only as intraday bars (daily option bars are refused, measured
    # 2026-12-06), stamped "YYYYMMDD HH:MM:SS US/Eastern". The daily close is the LAST bar of each
    # US/Eastern date, comparable with the daily synthetic price built from closing spot and vol.
    # `bars` is a list of dicts or a DataFrame with `datetime` and `close`.
    # ============================================================================
    df = pd.DataFrame(bars)
    if df.empty:
        return pd.Series(dtype=float, name="close")
    # The timezone suffix is the same on every bar; the date is the first token either way.
    stamp = df["datetime"].astype(str).str.split(" ").str[:2].str.join(" ")
    ts = pd.to_datetime(stamp, format="mixed")
    out = pd.Series(df["close"].astype(float).to_numpy(), index=ts).sort_index()
    # Last bar of each date: the close of that date's trading.
    daily = out.groupby(out.index.normalize()).last()
    daily.index.name = "ts"
    return daily.rename("close")


def flag_iv_prints(series, cap=0.85, jump=0.5):
    # ============================================================================
    # FLAG SUSPECT IV PRINTS (never drop them).
    # A bar is flagged when it is above `cap` (the surface's own iv_cap: no market the pricer is
    # meant for has printed above it), or when it jumps by more than `jump` (relative) from the bar
    # before AND reverts by more than `jump` on the bar after, the signature of a one-bar error
    # rather than a regime change. QQQ's 1.259 on 2026-11-30 trips both.
    # ============================================================================
    s = pd.Series(series, dtype=float)
    up = s / s.shift(1) - 1.0
    back = s.shift(-1) / s - 1.0
    spike = (up.abs() > jump) & (back.abs() > jump / (1.0 + jump)) & (np.sign(up) != np.sign(back))
    return ((s > cap) | spike).fillna(False)


def window_change(series, start, end):
    # ============================================================================
    # LEVEL AT BOTH ENDS OF A WINDOW AND THE CHANGE, WITH THE DATES ACTUALLY USED.
    # Each end takes the last valid value on or before the requested date, so a weekend or a missing
    # bar does not silently shift the comparison; the dates used are returned so the script can
    # print them. Returns dict(start_date, start, end_date, end, change) or NaNs when empty.
    # ============================================================================
    s = pd.Series(series, dtype=float).dropna().sort_index()
    a = s.loc[:pd.Timestamp(start)]
    b = s.loc[:pd.Timestamp(end)]
    if a.empty or b.empty:
        return dict(start_date=None, start=np.nan, end_date=None, end=np.nan, change=np.nan)
    v0, v1 = float(a.iloc[-1]), float(b.iloc[-1])
    return dict(start_date=a.index[-1], start=v0, end_date=b.index[-1], end=v1,
                change=v1 / v0 - 1.0 if v0 else np.nan)
