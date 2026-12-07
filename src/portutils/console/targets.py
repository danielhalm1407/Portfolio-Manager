"""TARGET BOOK (plan 10-08) — the weights the daily rebalance aims for, and when its orders fire.

WHAT A TARGET BOOK IS
---------------------
``config/target_books.yaml`` holds one or more books. The first one is the Trading 212 pie the
user runs (35 holdings, 100%) plus a put hedge:

  pie      {ticker: weight}, summing to 1 — the user's own allocation
  scale    0.95 — the pie's share of the book; each holding's target is pie weight x scale
  hedge    put legs on SPY, QQQ and SMH, each with a SHARE of a yearly PREMIUM BUDGET
           (decision 2026-12-07: 5% a year, spent a quarter at a time at each roll, held
           until the next roll — not a market-value weight rebalanced daily, which would
           sell protection into every sell-off)
  reasons  the text the suggested-orders panel shows in its reason column

WHY THE PUTS ARE NOT IN THE WEIGHTS
-----------------------------------
A put's value swings many times faster than its underlying, so a weight target on it would
trade it every day. The equity sleeve is rebalanced daily to its 95%; the puts are bought at
a roll with a fixed premium and then left alone. The remaining ~5% is cash that funds them.

WHEN ORDERS FIRE
----------------
Orders are market orders that become active ONE HOUR after their own market's next regular
open (user, 2026-12-07): a run in the evening sends them and IBKR holds them until then, via
the order's good-after time. ``next_execution_time`` works that time out per venue.

Pure: no IO except ``load_target_books``, which only reads the yaml it is given.
"""

from __future__ import annotations

import datetime as dt
import math
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from dateutil.easter import easter

# ----------------------------------------------------------------------------------------
# TARGET WEIGHTS
# ----------------------------------------------------------------------------------------


def load_target_books(path) -> dict:
    """Every book in the yaml, keyed by name. Refuses a pie that does not sum to 100%."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    books = raw.get("books") or {}
    for name, book in books.items():
        total = sum(float(w) for w in (book.get("pie") or {}).values())
        # A pie that does not add up is a typo in the yaml, not a choice: refusing here stops
        # a 99.5% pie from quietly leaving half a percent in cash on every rebalance.
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"target book {name!r}: pie sums to {total:.4%}, not 100%")
    return books


def target_weights(book: dict) -> dict[str, float]:
    # ============================================================================
    # THE EQUITY SLEEVE'S TARGETS: each pie weight times the book's scale.
    # "2% of 100% becomes 2% of 95%" (user, 2026-12-07). The hedge legs are not in here:
    # see WHY THE PUTS ARE NOT IN THE WEIGHTS above.
    # ============================================================================
    scale = float(book.get("scale", 1.0))
    return {t: float(w) * scale for t, w in (book.get("pie") or {}).items()}


def hedge_budgets(book: dict, net_liq: float) -> dict[str, float]:
    # ============================================================================
    # PREMIUM PER ROLL, per underlying, in the account's base currency:
    #   net_liq x annual budget / rolls a year x the leg's share of the budget.
    # 5% a year, four rolls, SPY 1 / QQQ 2 / SMH 2 -> 0.25%, 0.5%, 0.5% of NAV a quarter.
    # ============================================================================
    hedge = book.get("hedge") or {}
    annual = float(hedge.get("annual_budget", 0.0))
    rolls = float(hedge.get("rolls_per_year", 4))
    legs = hedge.get("legs") or []
    total = sum(float(leg["weight"]) for leg in legs) or 1.0
    return {leg["underlying"]: net_liq * annual / rolls * float(leg["weight"]) / total
            for leg in legs}


def theme_targets(weights: dict[str, float], theme_of: dict[str, str]) -> dict[str, float]:
    """Each theme's target: the sum of its holdings' targets (ticker without a theme: "Other")."""
    out: dict[str, float] = {}
    for t, w in weights.items():
        out[theme_of.get(t, "Other")] = out.get(theme_of.get(t, "Other"), 0.0) + w
    return out


# ----------------------------------------------------------------------------------------
# QUARTERLY EXPIRIES AND ROLLS
# ----------------------------------------------------------------------------------------


def third_friday(year: int, month: int) -> dt.date:
    # Standard monthly equity-option expiry: the third Friday of the month.
    first = dt.date(year, month, 1)
    offset = (4 - first.weekday()) % 7        # Friday is weekday 4
    return first + dt.timedelta(days=offset + 14)


def quarterly_expiries(start: dt.date, n: int = 6) -> list[dt.date]:
    """The next `n` quarterly expiries (third Friday of Mar / Jun / Sep / Dec) on or after start."""
    out = []
    year, month = start.year, ((start.month - 1) // 3) * 3 + 3
    while len(out) < n:
        d = third_friday(year, month)
        if d >= start:
            out.append(d)
        month += 3
        if month > 12:
            month, year = month - 12, year + 1
    return out


def target_expiry(today: dt.date, min_days: int) -> dt.date:
    # ============================================================================
    # THE EXPIRY TO HOLD: the first quarterly expiry more than `min_days` away. With
    # min_days = 30 a put bought in early December is the March one, not the December one
    # eleven days out, which would be rolled again almost at once.
    # ============================================================================
    return next(d for d in quarterly_expiries(today, 8) if (d - today).days > min_days)


def roll_due(held_expiry: dt.date | None, today: dt.date, min_days: int) -> bool:
    """True when there is no put held, or the one held has `min_days` or fewer left."""
    return held_expiry is None or (held_expiry - today).days <= min_days


def nearest_strike(strikes, spot: float, moneyness: float) -> float:
    """The listed strike nearest moneyness x spot; a tie goes to the LOWER (cheaper) put."""
    target = moneyness * spot
    return min(strikes, key=lambda k: (abs(k - target), k))


def put_units(budget: float, premium: float, multiplier: float, fx_to_base: float) -> int:
    """Whole contracts the roll's premium budget buys; 0 when it cannot buy even one."""
    cost = premium * multiplier * fx_to_base
    return int(math.floor(budget / cost)) if cost > 0 else 0


# ----------------------------------------------------------------------------------------
# WHEN AN ORDER FIRES: one hour after its market's next regular open.
# ----------------------------------------------------------------------------------------

# Regular-session open per venue family, in the venue's own time zone.
VENUES = {
    "LSE": ("Europe/London", dt.time(8, 0)),
    "XETRA": ("Europe/Berlin", dt.time(9, 0)),
    "US": ("America/New_York", dt.time(9, 30)),
}
# Exchange codes as IBKR writes them, mapped to a venue family. Anything unknown is treated
# as US, which is where SMART routes a bare ticker by default.
EXCHANGE_VENUE = {"LSE": "LSE", "LSEETF": "LSE", "IBIS": "XETRA", "IBIS2": "XETRA",
                  "GETTEX": "XETRA", "FWB": "XETRA"}


def venue_of(exchange: str | None, primary_exchange: str | None = None) -> str:
    """The venue family whose clock an order follows: primary listing first, then the route."""
    for code in (primary_exchange, exchange):
        if code and code.upper() in EXCHANGE_VENUE:
            return EXCHANGE_VENUE[code.upper()]
    return "US"


def _nth_weekday(year, month, weekday, n):
    # n-th given weekday of a month (n = -1 for the last one).
    if n > 0:
        first = dt.date(year, month, 1)
        return first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    last = dt.date(year + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)
    return last - dt.timedelta(days=(last.weekday() - weekday) % 7)


def _observed(d: dt.date) -> dt.date:
    # A fixed-date holiday on a weekend is observed on the next weekday (UK and US alike).
    return d + dt.timedelta(days={5: 2, 6: 1}.get(d.weekday(), 0))


def holidays(venue: str, year: int) -> set[dt.date]:
    # ============================================================================
    # MAIN MARKET HOLIDAYS. Not a full exchange calendar: the days that close each venue
    # every year. A day missed here only means an order waits for the following open
    # instead, since IBKR holds it until the market trades.
    # ============================================================================
    gf = easter(year) - dt.timedelta(days=2)
    days = {_observed(dt.date(year, 1, 1)), gf}
    if venue == "LSE":
        xmas = _observed(dt.date(year, 12, 25))
        boxing = xmas + dt.timedelta(days=1)
        boxing = boxing + dt.timedelta(days=2) if boxing.weekday() >= 5 else boxing
        days |= {easter(year) + dt.timedelta(days=1), _nth_weekday(year, 5, 0, 1),
                 _nth_weekday(year, 5, 0, -1), _nth_weekday(year, 8, 0, -1), xmas, boxing}
    elif venue == "XETRA":
        days |= {easter(year) + dt.timedelta(days=1), dt.date(year, 5, 1),
                 dt.date(year, 12, 24), dt.date(year, 12, 25), dt.date(year, 12, 26),
                 dt.date(year, 12, 31)}
    else:
        days |= {_nth_weekday(year, 1, 0, 3), _nth_weekday(year, 2, 0, 3),
                 _nth_weekday(year, 5, 0, -1), _observed(dt.date(year, 6, 19)),
                 _observed(dt.date(year, 7, 4)), _nth_weekday(year, 9, 0, 1),
                 _nth_weekday(year, 11, 3, 4), _observed(dt.date(year, 12, 25))}
    return days


def is_trading_day(venue: str, d: dt.date) -> bool:
    return d.weekday() < 5 and d not in holidays(venue, d.year)


def next_execution_time(venue: str, now: dt.datetime, delay: dt.timedelta = dt.timedelta(hours=1)):
    # ============================================================================
    # THE NEXT "OPEN + DELAY" AT THIS VENUE, as an aware datetime in the venue's zone.
    # Today's, if today trades and that moment is still ahead; otherwise the next trading
    # day's. `now` may be naive (read as UTC) or aware in any zone.
    # ============================================================================
    tz_name, open_t = VENUES[venue]
    tz = ZoneInfo(tz_name)
    now = (now.replace(tzinfo=dt.timezone.utc) if now.tzinfo is None else now).astimezone(tz)
    day = now.date()
    for _ in range(15):
        fire = dt.datetime.combine(day, open_t, tzinfo=tz) + delay
        if is_trading_day(venue, day) and fire > now:
            return fire
        day += dt.timedelta(days=1)
    raise RuntimeError(f"no trading day for {venue} in the next two weeks from {now}")


def good_after_string(when: dt.datetime) -> str:
    """IBKR's goodAfterTime, in UTC: 'YYYYMMDD-HH:MM:SS'.

    UTC, not the venue's zone: measured 2026-12-07 on paper TWS, 'Europe/London' was accepted
    but 'Europe/Berlin' and 'America/New_York' were REJECTED, while the dash form is IBKR's
    documented UTC notation and works for every venue.
    """
    return when.astimezone(dt.timezone.utc).strftime("%Y%m%d-%H:%M:%S")
