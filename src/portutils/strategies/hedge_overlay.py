"""
HEDGE OVERLAY — the return a rolling put programme adds to (or costs) any portfolio (13-04, 2026-12-06).

WHY THIS MODULE EXISTS
----------------------
The portfolio console (Phase 10) shows a diversified book's return attribution. The question it
must answer next is what a put hedge would have added: the same book with a share of its value
spent each year on rolling puts, on SPY or on SMH. The pricing, rolling, monetisation and budget
logic already exist and are tested in this library (``PortfolioBudgetPutRule`` in
``strategies/rules/options.py``, run through
``PortfolioSimulator``, published on the optimisation page as the "5%-a-year portfolio-budget
hedge"). This module runs that machinery for ONE underlying and returns the hedge's own
contribution, so a caller (the console) can add it to any book without touching option pricing.

HOW THE OVERLAY IS DEFINED
--------------------------
The simulator holds the underlying it hedges, so a run on SMH is an SMH book with SMH puts. Its
equity less the SMH it holds is the put programme's whole gain or loss: premium paid, the marked
value of the live leg, and monetisation proceeds. Divided by the underlying's first close it is
the overlay PER UNIT OF NOTIONAL, a pure number. A book worth V0 at the start, hedged with that
programme, is then ``V_t + V0 * overlay_t``. Same construction as the published cross-hedge
figure (``pipelines/option_grid_extension.cross_hedge_lines``).

Approximation, stated: the 5% budget is 5% of the SIMULATED underlying book's equity each budget
year, not of the diversified book's. Over a year the two differ only by the gap between the
underlying's return and the book's, a second-order effect on a 5% budget.

PRICING: synthetic, from IBKR's real ATM implied vol (the v2 pricer), not listed option prices.
13-04 compared it with listed SPY / QQQ / SMH puts through November 2026: the level is close for
near-the-money puts in calm markets, and it OVER-reacts in a spike (30-day vol applied to 3-month
puts), so payoffs in a crash are likely overstated. Say so wherever the overlay is shown.

Pure apart from computation: no IO, no IBKR.
"""

import pandas as pd

from portutils.portfolio.book import Book
from portutils.portfolio.narrow_ledger import NarrowLedger
from portutils.portfolio.rules import BuyAndHoldRule
from portutils.portfolio.simulator import PortfolioSimulator
from portutils.strategies import scoring
from portutils.strategies.rules.options import PortfolioBudgetPutRule

# THE CANONICAL VALUES (2026-12-06): the published study's pipelines import these rather than keep
# their own copies (option_grid_sweep, option_monetisation_batch, option_probe_figures), so the
# console and the published results always run the same hedge. Defaults are the published study's: 0.90x strike, 63-bar (about one quarter) roll, monetise on a
# 10% drawdown, reopen when implied vol is at or below 0.18 or after 126 bars flat, and a 1.0x
# minimum multiple before a monetisation is allowed (13-02.1's profitable-monetise guard).
DEFAULTS = dict(floor=0.90, budget_pct=0.05, monetise_drawdown=0.10, reentry_iv=0.18,
                reentry_iv_pctile=None, max_flat_bars=126, reset_bars=63,
                monetise_min_multiple=1.0, rate=0.02, div_yield=0.0)

# Per-underlying overrides. SMH's implied vol sits far above 0.18 (it has not printed below 0.275
# since September 2026), so the absolute reopen level would leave an SMH hedge flat after its first
# monetisation. It reopens instead at the 70th percentile of its own trailing 252 bars, which is
# where 0.18 sits in SPY's 2006-2026 IBKR history (decided with the user, 2026-12-06).
UNDERLYING_OVERRIDES = {
    "SMH": dict(reentry_iv=None, reentry_iv_pctile=70.0),
}


def put_hedge_overlay(spot, iv, underlying, **params):
    # ============================================================================
    # ONE ROLLING PUT PROGRAMME ON ONE UNDERLYING -> ITS OVERLAY PER UNIT NOTIONAL.
    # Called by the console once per hedge choice (e.g. SPY puts, SMH puts) over the chart period.
    # Blocks for about a second per year of daily bars (NarrowLedger; see option_grid_sweep).
    #
    # spot : daily closes of the underlying (DatetimeIndex)
    # iv   : IBKR's daily ATM implied vol for the same underlying (decimal), aligned to spot
    # params override DEFAULTS, then UNDERLYING_OVERRIDES[underlying], in that order of strength:
    #   explicit arguments win.
    #
    # Returns a DataFrame indexed like spot:
    #   overlay        cumulative hedge P&L per unit of starting notional (0.0 on the first bar)
    #   premium_paid   cumulative premium paid, same units (positive)
    #   state          the rule's state on the bar (HEDGED / FLAT ...)
    #   multiple       the live leg's value over its premium (NaN while flat)
    #   iv             the implied vol the rule read on the bar
    # ============================================================================
    spot = pd.Series(spot, dtype=float).dropna().sort_index()
    iv = pd.Series(iv, dtype=float).reindex(spot.index).ffill()
    # Layer the settings: study defaults, then the underlying's own, then the caller's.
    cfg = {**DEFAULTS, **UNDERLYING_OVERRIDES.get(underlying, {}), **params}

    # The rule: the same class and arguments the published reference run uses.
    rule = PortfolioBudgetPutRule(
        underlying=underlying, reset_bars=cfg["reset_bars"], rate=cfg["rate"],
        div_yield=cfg["div_yield"], vol_mode="v2", iv_series=iv, floor=cfg["floor"],
        budget_pct=cfg["budget_pct"], monetise_drawdown=cfg["monetise_drawdown"],
        reentry_iv=cfg["reentry_iv"], reentry_iv_pctile=cfg["reentry_iv_pctile"],
        max_flat_bars=cfg["max_flat_bars"], monetise_min_multiple=cfg["monetise_min_multiple"])

    # A fresh Book and NarrowLedger every call (a reused book carries dead legs into the next run,
    # and the default ledger is ~100x slower). Starting capital = the first close, so equity reads
    # in the underlying's price units and is directly comparable with spot.
    start = float(spot.iloc[0])
    sim = PortfolioSimulator(spot.to_frame(underlying),
                             [BuyAndHoldRule({underlying: 1.0}), rule],
                             book=Book(base_equity=start), starting_capital=start,
                             ledger=NarrowLedger())
    state = sim.run()

    # Legs proposed but never filled means the synthetic-marks hook is not wired: the hedged line
    # would silently equal the unhedged one, which looks like a finding and is a bug.
    # The test is scoring.is_option_symbol, the same one every other guard uses.
    if rule.events and not any(scoring.is_option_symbol(f.symbol, underlying) for f in sim.fills):
        raise RuntimeError(f"{underlying}: option legs were proposed but never filled")

    equity = state["equity"].reindex(spot.index).ffill()
    out = pd.DataFrame(index=spot.index)
    # The overlay: equity less the underlying held, per unit of starting notional.
    out["overlay"] = (equity - spot) / start
    # Premium paid on every OPENING option fill, cumulated, in the same units. The opening /
    # closing test is scoring.classify_option_fills, the one the published pages use for the
    # same quantity (option_grid_extension.premium_spend), so the two cannot disagree.
    fills = scoring.classify_option_fills(sim.blotter(), underlying)
    paid = (fills[fills["opening"]].groupby("ts")["notional"].sum().abs()
            if len(fills) else pd.Series(dtype=float))
    paid.index = pd.to_datetime(paid.index)
    out["premium_paid"] = paid.reindex(spot.index).fillna(0.0).cumsum() / start
    # The rule's own per-bar read-outs, for hover text and a "hedged / flat" strip.
    if rule.history:
        hist = pd.DataFrame(list(rule.history.values()))
        hist.index = pd.to_datetime(hist["ts"])
        for col in ("state", "multiple", "iv"):
            if col in hist:
                out[col] = hist[col].reindex(out.index)
    return out


def hedged_book(book_value, overlay):
    """A book's value with an overlay added: ``V_t + V_0 * overlay_t``, aligned to the book's dates.

    ``book_value`` is the unhedged book in currency; ``overlay`` is ``put_hedge_overlay(...)
    ["overlay"]``. The overlay is re-based to zero on the book's first date, so a chart period that
    starts mid-run measures the hedge's contribution over THAT period only.
    """
    v = pd.Series(book_value, dtype=float).dropna()
    ov = pd.Series(overlay, dtype=float).reindex(v.index).ffill().fillna(0.0)
    # Re-base: the hedge's contribution over the shown period starts at zero, like every other leg.
    ov = ov - ov.iloc[0]
    return v + float(v.iloc[0]) * ov
