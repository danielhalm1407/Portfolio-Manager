"""
13-02.2 — MORE OBSERVATIONS FOR THE MONEYNESS OPTIMISATION, AND A 2026 ILLUSTRATION.

WHAT THIS ADDS TO 13-02.1 (approved by the user 2026-11-12, a subset of 13-02.2-PLAN.md)
-------------------------------------------------------------------------------------------
* ROUTE B — the strike axis extended below 0.80x, down to 0.70x. Only the 28 new combinations
  (four strikes x seven triggers) are simulated; the 63 persisted runs in
  ``data/outputs/option_grid_budget_guarded/`` are reused unchanged.
* ROUTE A — twenty RANDOM windows, overlap allowed, scored on all 91 combinations by slicing the
  persisted full-history runs. No window is re-simulated. The six indicative windows stay as the
  narrative set of the published page; the random set is its own section and its own fits.
* A 2026 ILLUSTRATIVE WINDOW, from the first trading day of 2026 to the last cached bar, which
  covers the drawdown after the Iran war began in February. Run FRESH from the window's first bar
  (a hedge opened on day one), for SPY and for QQQ as the tech underlying, at four strikes only
  (0.95x, 0.90x, 0.80x, 0.70x) so the figure stays legible.
* AN ENERGY DIVERSIFIER on the same window: the premium the put programme spends at each opening
  is instead used to buy XLE (the S&P 500 energy sector ETF). Same budget, spent on a diversifying
  leg rather than on insurance. A refiners ETF is the intended diversifier and is parked in the plan.

EVERYTHING HERE IS IN-SAMPLE, and every fill is at the model mark (no bid/ask), exactly as in
option_grid_sweep.py. The diversifier comparison is illustrative over one window, not a result.

Run as a script:  ``python -m pipelines.option_grid_extension``  (simulate, score, persist)
The published page reads what this persists:  ``python -m pipelines.option_grid_sweep --publish-only``
"""

import functools
import json
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from portutils.strategies import attribution, scoring, surface
from portutils.strategies.blotter import cost_basis, positions
from portutils.viz import theme

import pipelines.option_grid_figures as gridfig
import pipelines.option_grid_sweep as sweep
from pipelines.option_monetisation_batch import load_window

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# ============================================================================
# THE DESIGN
# ============================================================================

# Route B: the four strikes below the published grid's 0.80x edge, a 0.025 step like the rest of it.
EXTENDED_STRIKES = (0.700, 0.725, 0.750, 0.775)
# The full 13-strike axis the random windows are scored on.
EXTENDED_GRID = EXTENDED_STRIKES + tuple(sweep.MONEYNESS_GRID)

# Route A: twenty windows, overlap allowed (the user's choice for this first pass).
N_RANDOM_WINDOWS = 20

# The 2026 window. The end is the last cached bar rather than a fixed date, so a later data refresh
# extends it without an edit here.
WINDOW_2026_START = "2026-01-02"
# Four strikes at most on an illustrative figure, so a reader is not faced with a wall of lines:
# the budget strike, the old edge of the grid and the new one, plus 0.90x (added 2026-11-13 at the
# user's request) so the step from the one strike that paid in March to the ones that decayed to
# nothing is visible, rather than a jump from 0.95x straight to 0.80x.
ILLUSTRATIVE_STRIKES = (0.95, 0.90, 0.80, 0.70)
# The fixed energy weight compared against the budget-funded diversifier (2026-11-13). The put
# budget only ever moves about 5% of the book into XLE, so a fixed 20% shows what a deliberate
# allocation to the diversifier does, rather than one sized by what a put happens to cost.
MIX_WEIGHT = 0.20
# The tech underlying. QQQ prices and IBKR QQQ implied vol are already cached beside SPY's.
TECH_UNDERLYING = "QQQ"
# The semiconductor underlying (13-04, 2026-12-06, user request): the AI-enabler sell-off of
# October-November 2026 hit semis far harder than broad tech (SMH fell about 37% from its October
# peak to 20 November, QQQ about 20%), so SMH is the third 2026 pass. Its prices and IBKR implied
# vol were appended to the long caches by pipelines/extend_long_history.py.
SEMIS_UNDERLYING = "SMH"
# Every underlying the 2026 window is run on, in page order.
UNDERLYINGS_2026 = ("SPY", TECH_UNDERLYING, SEMIS_UNDERLYING)

# THE RE-ENTRY GATE PER UNDERLYING (13-04, 2026-12-06, decided with the user). The ladder's gate
# reopens a hedge only when implied vol is at or below 0.18, a level set on SPY. SMH's implied vol
# has not printed below 0.275 since September 2026, so under that absolute gate the SMH hedge
# monetised on 16 July and then stayed flat through the whole AI sell-off: the gate, not the hedge,
# decided the result. SMH therefore uses the SAME INTENT scaled to its own vol: reopen when IV is at
# or below the 70th percentile of its trailing 252 bars, 70 being where 0.18 sits in SPY's full
# 2006-2026 IBKR history (69.9% of days at or below it). SPY and QQQ keep the absolute 0.18, so
# their published 2026 results do not move.
REENTRY_BY_UNDERLYING = {
    SEMIS_UNDERLYING: dict(reentry_iv=None, reentry_iv_pctile=70.0),
}

# THE CROSS-HEDGE COMPARISON (13-04, 2026-12-06, user request). One long SPY book, hedged in turn
# with 0.90x puts on SPY, on QQQ and on SMH, so the figure asks whether the choice of UNDERLYING for
# the puts matters as much as the strike or the trigger. 0.90x is the one strike shown, at the
# page's illustration trigger, to keep the figure to four lines.
CROSS_BOOK = "SPY"
CROSS_STRIKE = 0.90
# Colours per hedge underlying, away from the orange-yellow put ramp so a hedge line is never
# mistaken for a strike. One blue family (user request, 2026-12-06): every line is the SAME SPY
# book, so they share a hue and differ in shade. SPY's own puts keep the page's blue
# (CATEGORICAL[0], the middle shade), QQQ is a lighter blue and SMH a darker one. The dark shade is
# the darkest that still reads on the near-black plot background.
CROSS_COLOURS = {"SPY": theme.CATEGORICAL[0], "QQQ": "#9cc8f7", "SMH": "#2458b8"}

# THE TWO 2026 EPISODES (13-04, 2026-12-06). The window now runs to the last cached bar, and since
# the 2026-12-06 refresh it holds two drawdowns: the sell-off after the Iran war began (trough
# late March) and the AI sell-off (peak 6 October, trough 20 November), which is the deeper one.
# The page's peak / trough / fall numbers are reported PER EPISODE, so the sentences written about
# the Iran war still describe the Iran war. The Iran episode ends on 18 September, the last bar of
# the window as it was first published.
EPISODES_2026 = {
    "iran": ("2026-01-02", "2026-09-18"),
    "ai": ("2026-09-19", None),
}

# The diversifier. XLE is the S&P 500 energy sector ETF, the most widely held energy benchmark.
# A refiners ETF (CRAK) is the intended comparison and is parked in 13-02.2-PLAN.md.
DIVERSIFIER = "XLE"
ENERGY_RAW = PROJECT_ROOT / "data" / "raw" / "market" / "yfinance_XLE_daily.csv"
ENERGY_PATH = PROJECT_ROOT / "data" / "processed" / "prices_energy.parquet"

# Where this plan's runs land. Its OWN directory, so 13-02.1's guarded sweep stays byte-identical.
# 13-08 (2026-12-25): the self-financed rerun has its own directory. The runs that borrowed at no
# charge stay in data/outputs/option_grid_extended/ for comparison.
EXT_DIR = PROJECT_ROOT / "data" / "outputs" / "option_grid_extended_funded"
# Dated events drawn on the 2026 figures (2026-11-13): reference data with a source per row.
EVENTS_PATH = PROJECT_ROOT / "data" / "reference" / "events_2026_iran_war.csv"
# The two triggers compared over 2026. 8% is the trigger the six-window analysis carries
# forward, and since 2026-12-26 the one every other chart uses; 10% was the page's long-standing
# illustration, kept as the comparison.
TRIGGERS_2026 = (0.08, 0.10)
# The trigger the robustness analysis concludes on: the best median score over the random windows
# (0.85x / 8%, median 1.22) and the trigger the six-window analysis carries forward.
ROBUST_TRIGGER = 0.08
# The two strikes the trigger comparison draws: the budget strike and the next one down.
TRIGGER_STRIKES = (0.95, 0.90)
# The three bars on which IBKR's SPY implied vol prints about twelve points out of line with the
# VIX (9-10 Feb: 0.257 / 0.262 against 17.4 / 17.8; 17 Aug: 0.244 against 15.2; checked against
# Yahoo's ^VIX 2026-11-13). Not removed from the data; the 2026 table reports drawdown with and
# without them, because 9 February is every hedged programme's running peak.
IV_ANOMALY_DAYS = ("2026-02-09", "2026-02-10", "2026-08-17")
# Anomalous IV bars PER UNDERLYING (13-04, 2026-12-06). SPY's are the three above. QQQ prints 1.259
# on 30 November 2026 between 0.247 the day after and about 0.25 the days before, five times its
# neighbours, which no QQQ option market printed; the pricer's 0.85 cap still leaves that bar badly
# inflated. Same treatment as SPY's: kept in the data, excluded in the "excluding anomalous IV days"
# column. An underlying with no entry has none flagged.
IV_ANOMALY_DAYS_BY_SYMBOL = {
    "SPY": IV_ANOMALY_DAYS,
    "QQQ": ("2026-11-30",),
}


# ============================================================================
# DATA — the energy series
# ============================================================================

def cache_energy(start="2005-12-01", end="2026-09-19"):
    """Download XLE daily closes from Yahoo Finance and cache them.

    Total-return closes (``auto_adjust=True``), because the diversifier is held through dividends
    and a price-only series would understate it by roughly the ETF's yield. The raw download is
    written to ``data/raw/`` as received and the tidy series to ``data/processed/``, keeping raw
    data append-only.
    """
    import yfinance as yf
    raw = yf.download(DIVERSIFIER, start=start, end=end, auto_adjust=True, progress=False)
    ENERGY_RAW.parent.mkdir(parents=True, exist_ok=True)
    raw.to_csv(ENERGY_RAW)
    close = raw["Close"]
    # yfinance returns a one-column frame keyed by ticker; reduce it to a named series.
    close = close[DIVERSIFIER] if isinstance(close, pd.DataFrame) else close
    out = close.rename(DIVERSIFIER).to_frame()
    out.index = pd.to_datetime(out.index).tz_localize(None)
    ENERGY_PATH.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(ENERGY_PATH)
    return out[DIVERSIFIER]


def load_energy():
    """The cached XLE series, downloading it once if it is not there yet, brought up to the last day
    of a dividend-adjusted pull from IBKR (2026-12-26).

    The cached file ends on 18 September 2026, and until then the page held that price flat through
    the autumn. ``pipelines.extend_long_history`` saves IBKR's ``ADJUSTED_LAST`` closes, which count
    dividends as the cached series does. Its daily returns carry the cached series forward, so no
    earlier value moves. Over the 488 days both cover, they never differ by more than 0.02% a day.
    """
    old = (pd.read_parquet(ENERGY_PATH)[DIVERSIFIER] if ENERGY_PATH.exists() else cache_energy())
    pulls = sorted(ENERGY_RAW.parent.glob(f"ibkr_{DIVERSIFIER}_adjusted_*.csv"))
    if not pulls:
        return old
    close = pd.read_csv(pulls[-1], index_col=0, parse_dates=True)["close"].loc[old.index[-1]:]
    growth = close.iloc[1:] / close.iloc[0]
    return pd.concat([old, (old.iloc[-1] * growth).rename(DIVERSIFIER)])


# ============================================================================
# ROUTE B — the 28 new strikes, simulated once over the full history
# ============================================================================

def sweep_new_strikes(persist=True):
    """Run the four new strikes against every trigger, persisting the same three artefacts as
    13-02.1. Returns ``{label: run_config result}``."""
    combos = sweep.grid_combinations(moneyness=EXTENDED_STRIKES)
    results = {}
    for d in ("series", "blotter", "rule_history"):
        (EXT_DIR / d).mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(sweep.WORKERS) as pool:
        runs = list(pool.map(sweep._sweep_job, [(f, d, sweep.LAST_SCORED) for f, d in combos]))
    for (floor, dd), res in zip(combos, runs):
        label = sweep.config_label(floor, dd)
        results[label] = res
        if persist:
            slug = sweep.config_slug(floor, dd)
            res["series"].to_parquet(EXT_DIR / "series" / f"{slug}.parquet")
            res["blotter"].to_csv(EXT_DIR / "blotter" / f"{slug}.csv", index=False)
            res["history"].to_csv(EXT_DIR / "rule_history" / f"{slug}.csv")
    if persist:
        # The config index, so a reload needs no filename parsing (same rule as load_sweep).
        pd.DataFrame([{"config": sweep.config_label(f, d), "floor": f, "monetise_drawdown": d}
                      for f, d in combos]).to_csv(EXT_DIR / "configs.csv", index=False)
    return results


def load_extended():
    """All 91 configurations from disk: 13-02.1's 63 plus this plan's 28. No simulator."""
    results, _ = sweep.load_sweep()
    configs = pd.read_csv(EXT_DIR / "configs.csv")
    for _, row in configs.iterrows():
        dd = None if pd.isna(row["monetise_drawdown"]) else float(row["monetise_drawdown"])
        slug = sweep.config_slug(float(row["floor"]), dd)
        results[row["config"]] = {
            "series": pd.read_parquet(EXT_DIR / "series" / f"{slug}.parquet"),
            "blotter": pd.read_csv(EXT_DIR / "blotter" / f"{slug}.csv", parse_dates=["ts"]),
            "params": {"floor": float(row["floor"]), "monetise_drawdown": dd}}
    return results


# ============================================================================
# ROUTE A — twenty random windows, scored by slicing
# ============================================================================

def score_random(results, spot, n=N_RANDOM_WINDOWS):
    """Draw the random windows and score every configuration on them. Returns
    ``(windows, scores)``."""
    windows = scoring.random_windows(spot, n=n)
    scores = sweep.tidy_scores(results, spot, windows=windows)
    return windows, scores


def fit_median_surface(scores):
    """The pooled surface fitted to the MEDIAN score of each configuration across the random
    windows (2026-11-14), replacing the window-demeaned mean surface on the page.

    The mean surface was pulled to the 0.70x / 20% corner by one window's aftermath (March 2020).
    The median is the robust centre the section ranks on, so the surface is fitted to it: one
    observation per (strike, trigger), blind rolls excluded. Because the medians are a fixed grid
    with no noise, cross-validation fits close to interpolation; the optimum's position is the
    reading, as with the per-window surfaces.
    """
    df = scores.dropna(subset=["score"])
    df = df[~df["blind_roll"]]
    med = (df.groupby(["floor", "monetise_drawdown"])["score"].median()
           .rename("score").reset_index())
    bounds = ((float(med["floor"].min()), float(med["floor"].max())),
              (float(med["monetise_drawdown"].min()), float(med["monetise_drawdown"].max())))
    fit = surface.fit_2d(med["floor"], med["monetise_drawdown"], med["score"])
    return fit, surface.optimum(fit, bounds), bounds, med


def fit_random(scores, trigger=sweep.LADDER_MONETISE_DRAWDOWN):
    """The pooled fits on the random set: the window-demeaned 2-D surface and the 1-D strike layers
    at a fixed trigger.

    Only the POOLED surface is fitted, not one per window: a two-month window can leave a strike's
    score flat across the trigger axis, and twenty per-window surfaces would add nothing the pooled
    demeaned surface does not already say. Blind-roll rows are dropped, as in fit_surfaces.
    """
    df = scores.dropna(subset=["score"])
    df = df[~df["blind_roll"]]
    bounds = ((float(df["floor"].min()), float(df["floor"].max())),
              (float(df["monetise_drawdown"].min()), float(df["monetise_drawdown"].max())))
    demeaned = df["score"] - df.groupby("window")["score"].transform("mean")
    fit = surface.fit_2d(df["floor"], df["monetise_drawdown"], demeaned)
    opt = surface.optimum(fit, bounds)
    points, layers = sweep.fit_strike_layers(scores, trigger)
    return fit, opt, bounds, points, layers


# ============================================================================
# THE 2026 WINDOW — fresh runs, SPY and QQQ, four strikes
# ============================================================================

def window_2026(symbol):
    """``(spot, iv)`` for ``symbol`` from the first 2026 bar to the last cached bar."""
    spot, iv = load_window(symbol)
    return spot.loc[WINDOW_2026_START:], iv.loc[WINDOW_2026_START:]


@functools.lru_cache(maxsize=None)
def _run_2026(symbol, floor, trigger):
    # One fresh 2026 run per (underlying, strike, trigger), cached for the life of the process:
    # the figures, the persisted tables and the write-up's generated values all read the same
    # runs, so a publish simulates each one once and the three can never disagree.
    spot, iv = window_2026(symbol)
    # The re-entry gate is per underlying (REENTRY_BY_UNDERLYING): SMH reopens on its own-vol
    # percentile, SPY and QQQ on the absolute 0.18 the published runs always used.
    gate = REENTRY_BY_UNDERLYING.get(symbol, {})
    if gate:
        # The percentile looks back 252 bars from the day it is tested, so it needs the volatility
        # from BEFORE the window. Until 2026-12-26 it saw only 2026, which set SMH's gate too high
        # (48% in place of 41% on 6 August). No bar after the tested day is read either way.
        iv = load_window(symbol)[1]
    res = sweep.run_funded(floor, trigger, spot=spot, iv=iv,
                           underlying=symbol, quiet=True, **gate)
    if sweep.lowest_cash(res) < -1e-9:
        raise RuntimeError(f"{symbol} {floor} / {trigger} borrowed")
    level = reentry_level(symbol)
    return sweep.explain(res, gate="IV ≤ 18%" if not gate else level.map(
        lambda x: f"IV ≤ {x:.1%}, its 70th percentile over a year"))


def reentry_level(symbol):
    """The implied volatility at or below which ``symbol``'s hedge may reopen: a fixed level, or for
    SMH its own trailing percentile day by day, computed as the rule computes it."""
    gate = REENTRY_BY_UNDERLYING.get(symbol)
    if not gate:
        return sweep.LADDER_REENTRY_IV
    level = load_window(symbol)[1].rolling(252).quantile(gate["reentry_iv_pctile"] / 100)
    return level.loc[WINDOW_2026_START:]


def illustrative_runs(symbol, trigger=sweep.LADDER_MONETISE_DRAWDOWN, strikes=None):
    """The illustrative strikes over the 2026 window, opened on its first bar."""
    strikes = ILLUSTRATIVE_STRIKES if strikes is None else strikes
    return {sweep.config_label(f, trigger): _run_2026(symbol, f, trigger) for f in strikes}


def load_events():
    """The dated 2026 events drawn as vertical lines, with their sources (data/reference)."""
    if not EVENTS_PATH.exists():
        return None
    return pd.read_csv(EVENTS_PATH, parse_dates=["date"])


def monetisations(res, symbol):
    """``[(date, multiple)]`` for every monetisation in a run: the bar the policy sold the hedge
    and the rule's own value-over-premium multiple on that bar."""
    events = scoring.classify_option_events(res["blotter"], symbol)
    if not len(events):
        return []
    mon = events[events["event"] == scoring.MONETISE]
    mult = pd.to_numeric(res["series"]["multiple"], errors="coerce")
    # The multiple is recorded on the bar BEFORE the sale goes flat, so read the last value at or
    # before the monetisation bar.
    return [(pd.Timestamp(ts), float(mult.loc[:ts].dropna().iloc[-1])) for ts in mon["ts"]]


def first_leg_attribution(symbol, floor, trigger=sweep.LADDER_MONETISE_DRAWDOWN):
    """Per-bar attribution of the FIRST put leg a 2026 run bought (opened in January), through
    to the bar before its expiry, whether or not the policy sold it earlier: the question is what
    the leg was worth, not what the policy did with it."""
    res = _run_2026(symbol, floor, trigger)
    spot, iv = window_2026(symbol)
    blot = res["blotter"]
    leg = blot[blot["symbol"].str.contains(" P ")].iloc[0]
    strike = float(re.search(r" P ([\d.]+)", leg["symbol"]).group(1))
    expiry_bar = int(re.search(r"@b(\d+)", leg["symbol"]).group(1))
    out = attribution.attribute_leg(spot, iv, strike, pd.Timestamp(leg["ts"]), expiry_bar,
                                    rate=sweep.RATE, div_yield=sweep.DIV_YIELD,
                                    # As the run itself was priced, so the lines match its marks.
                                    spike_speed=sweep.SPIKE_SPEED)
    out.attrs.update(strike=strike, expiry=spot.index[min(expiry_bar, len(spot) - 1)],
                     opened=pd.Timestamp(leg["ts"]))
    return out


def premium_spend(res, symbol):
    """Premium paid on each OPENING option fill of a run, summed per bar, as a positive amount in
    the run's price units. This is the hedging budget the diversifier spends instead."""
    fills = scoring.classify_option_fills(res["blotter"], symbol)
    opens = fills[fills["opening"]]
    return opens.groupby("ts")["notional"].sum().abs()


def diversifier_equity(spot, energy, spend):
    """The underlying, less what is sold on each date to buy XLE worth the put premium of that date.

    Funded exactly as the put programme is: the same cash leaves on the same bars. The XLE bought
    is then held to the end of the window, because a diversifier is a position, not a policy with
    an exit. Returns the equity series in the underlying's price units, comparable to a put run's.
    Since 13-08 the underlying is sold to pay for it, where a free loan used to.
    """
    xle = energy.reindex(spot.index).ffill()
    spend = spend.reindex(spot.index).fillna(0.0)
    units = (spend / xle).cumsum()
    held = 1.0 - (spend / spot).cumsum()
    return held * spot + units * xle


def diversifier_blotter(spot, energy, spend, symbol):
    """One row per XLE purchase made with the put budget: what was spent and what it bought.

    Added 2026-11-13 at the user's request, because the diversifier line on the 2026 figure barely
    moves off the index and the only way to see why is to see the trades. Each row states the
    premium as a share of the index's price on that bar (what one 0.95x put costs relative to one
    unit of the underlying), the XLE units that cash bought, and XLE's resulting weight in the
    portfolio. Same funding arithmetic as ``diversifier_equity``, so the two cannot disagree.
    """
    xle = energy.reindex(spot.index).ffill()
    equity = diversifier_equity(spot, energy, spend)
    # Cumulative XLE units on every bar, so a row can report the weight AFTER that day's purchase.
    units = (spend.reindex(spot.index).fillna(0.0) / xle).cumsum()
    rows = []
    for ts, amount in spend.items():
        held = float(units.loc[ts] * xle.loc[ts])
        rows.append({"underlying": symbol, "date": ts.date(), "spot": float(spot.loc[ts]),
                     "premium": float(amount),
                     "premium_pct_of_spot": float(amount / spot.loc[ts]),
                     "xle_price": float(xle.loc[ts]),
                     "xle_units_bought": float(amount / xle.loc[ts]),
                     "xle_value_held": held,
                     "xle_weight_after": held / float(equity.loc[ts])})
    return pd.DataFrame(rows)


def fixed_mix_equity(spot, energy, weight=MIX_WEIGHT):
    """The index and XLE bought in a fixed split on the first bar and then held, in the index's
    price units so the line is comparable to the put runs and the budget diversifier.

    Buy-and-hold rather than rebalanced: over the windows on the page the two differ by under a
    percentage point (measured 2026-11-13), and holding needs no rebalancing rule to describe.
    """
    xle = energy.reindex(spot.index).ffill()
    start = float(spot.iloc[0])
    return start * ((1.0 - weight) * spot / spot.iloc[0] + weight * xle / xle.iloc[0])


def _drawdown(series):
    # Fall from the running peak, as a negative fraction, for the drawdown panel.
    s = pd.Series(series).astype(float)
    return s / s.cummax() - 1.0


def fig_diversifier(symbol, spot, energy, runs, div_equity, budget_label, title="",
                    blotter=None, mix_equity=None, events=None):
    """Three stacked panels: equity, drawdown, and the diversifier's own path.

    Panel 1 compares holding the index alone, the put programme at each illustrative strike and the
    index plus the energy leg bought with the same budget. Only the budget strike is visible by
    default; the deeper ones are a legend click away, so the figure opens on three lines.
    Panel 2 is each visible line's fall from its own running peak, which is the quantity the hedge
    exists to reduce. Panel 3 is XLE against the index, both rebased, which is what drives the
    diversifier line.

    ``blotter`` (from ``diversifier_blotter``) marks each XLE purchase on the diversifier line,
    with the premium as a share of the index and XLE's weight after the buy in the hover, so a
    reader can see how little energy the put budget actually buys. ``mix_equity`` adds the fixed
    split from ``fixed_mix_equity`` as a further line, for a deliberate allocation to compare.
    """
    labels = list(runs)
    colours = gridfig.moneyness_colours(labels)
    div_colour = theme.CATEGORICAL[6]
    div_name = f"{symbol} + {DIVERSIFIER} (same budget)"
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, row_heights=[0.5, 0.25, 0.25],
                        vertical_spacing=0.05,
                        subplot_titles=("Equity, Rebased to the First Bar",
                                        "Drawdown from Running Peak",
                                        f"{DIVERSIFIER} against {symbol}, Rebased"))
    lines = [(f"{symbol} only", spot, theme.CATEGORICAL[0], True)]
    lines += [(lab, runs[lab]["series"]["equity"], colours[lab],
               True if lab == budget_label else "legendonly") for lab in labels]
    lines += [(div_name, div_equity, div_colour, True)]
    # The fixed split, in aqua: no put strike uses it now that strikes sit on the orange ramp.
    if mix_equity is not None:
        mix_name = (f"{1 - MIX_WEIGHT:.0%} {symbol} / {MIX_WEIGHT:.0%} {DIVERSIFIER} "
                    f"(fixed, held)")
        lines += [(mix_name, mix_equity, theme.CATEGORICAL[2], True)]
    for name, series, colour, visible in lines:
        eq = gridfig._rebase(series)
        fig.add_trace(go.Scatter(x=eq.index, y=eq.to_numpy(), name=name, legendgroup=name,
                                 visible=visible, line=dict(color=colour, width=1.8),
                                 hovertemplate="%{x|%Y-%m-%d}<br>" + name +
                                 " %{y:.3f}<extra></extra>"), row=1, col=1)
        dd = _drawdown(series)
        fig.add_trace(go.Scatter(x=dd.index, y=dd.to_numpy(), name=name, legendgroup=name,
                                 visible=visible, showlegend=False,
                                 line=dict(color=colour, width=1.4),
                                 hovertemplate="%{x|%Y-%m-%d}<br>" + name +
                                 " drawdown %{y:.1%}<extra></extra>"), row=2, col=1)

    # THE PUT PROGRAMMES' BLOTTERS (user request, 2026-11-14), as markers on each strike's equity
    # line, classified OPEN / ROLL / MONETISE by the SHARED scoring.classify_option_events and
    # carrying the SAME hover as the stacked figures (legs traded, cost or proceeds, contracts,
    # and the rule's state, drawdown, multiple and iv on that bar), so a trade reads the same on
    # every figure. Each set shares its strike's legend group and visibility, so a strike that is
    # a legend click away brings its trades with it.
    for lab in labels:
        res = runs[lab]
        # Named put_events, not events: `events` is this function's dated-event-lines argument.
        put_events = scoring.classify_option_events(res.get("blotter"), symbol)
        if not len(put_events):
            continue
        eq = gridfig._rebase(res["series"]["equity"])
        for kind, marker in gridfig.EVENT_SYMBOL.items():
            rows = put_events[put_events["event"] == kind]
            if not len(rows):
                continue
            ts = pd.DatetimeIndex(rows["ts"])
            fig.add_trace(go.Scatter(
                x=ts, y=eq.reindex(ts).to_numpy(), mode="markers", name=f"{lab} {kind}",
                legendgroup=lab, showlegend=False,
                visible=True if lab == budget_label else "legendonly",
                marker=dict(color=colours[lab], symbol=marker, size=10,
                            line=dict(color=theme.INK, width=0.8)),
                customdata=gridfig.event_customdata(rows, res["series"], res.get("blotter"),
                                                    symbol),
                hovertemplate=("<b>" + kind + "</b> " + lab + "  %{x|%Y-%m-%d}<br>"
                               + gridfig.EVENT_HOVER + "<extra></extra>")), row=1, col=1)
    # The three shape keys, once, in neutral ink, as on the stacked figures.
    for kind, marker in gridfig.EVENT_SYMBOL.items():
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", name=f"Put {kind}",
                                 legendgroup="put-events",
                                 marker=dict(color=theme.INK, symbol=marker, size=9),
                                 hoverinfo="skip"), row=1, col=1)

    # The fixed split is bought once, on the first bar, and never traded again: one marker says so.
    if mix_equity is not None:
        first = mix_equity.index[0]
        fig.add_trace(go.Scatter(
            x=[first], y=[1.0], mode="markers", name=f"{mix_name} buy", legendgroup=mix_name,
            showlegend=False, marker=dict(color=theme.CATEGORICAL[2], symbol="triangle-up",
                                          size=11, line=dict(color=theme.INK, width=1)),
            hovertemplate=("%{x|%Y-%m-%d}<br>bought " + f"{1 - MIX_WEIGHT:.0%} {symbol} and "
                           f"{MIX_WEIGHT:.0%} {DIVERSIFIER}" + ", held to the end of the window"
                           "<extra></extra>")), row=1, col=1)

    # THE DIVERSIFIER'S BLOTTER, as markers on its own equity line. Same legend group as the line,
    # so hiding the diversifier hides its trades too. customdata carries the row so the hover can
    # state the purchase in full rather than only its date.
    if blotter is not None and len(blotter):
        eq = gridfig._rebase(div_equity)
        dates = pd.to_datetime(blotter["date"])
        custom = blotter[["premium", "premium_pct_of_spot", "xle_units_bought",
                          "xle_weight_after"]].to_numpy()
        fig.add_trace(go.Scatter(
            x=dates, y=eq.reindex(dates).to_numpy(), mode="markers", name=f"{DIVERSIFIER} buys",
            legendgroup=div_name, showlegend=False,
            marker=dict(color=div_colour, symbol="triangle-up", size=11,
                        line=dict(color=theme.INK, width=1)),
            customdata=custom,
            hovertemplate=("%{x|%Y-%m-%d}<br>" + DIVERSIFIER + " bought with the put budget"
                           "<br>spent %{customdata[0]:.2f} (%{customdata[1]:.2%} of " + symbol +
                           ")<br>units %{customdata[2]:.3f}<br>" + DIVERSIFIER +
                           " weight after %{customdata[3]:.1%}<extra></extra>")), row=1, col=1)
    seg = energy.reindex(spot.index).ffill()
    for name, series, colour in ((symbol, spot, theme.CATEGORICAL[0]),
                                 (DIVERSIFIER, seg, div_colour)):
        eq = gridfig._rebase(series)
        fig.add_trace(go.Scatter(x=eq.index, y=eq.to_numpy(), name=f"{name} (rebased)",
                                 showlegend=False, line=dict(color=colour, width=1.4,
                                                             dash="dot"),
                                 hovertemplate="%{x|%Y-%m-%d}<br>" + name +
                                 " %{y:.3f}<extra></extra>"), row=3, col=1)
    fig.update_yaxes(tickformat=".0%", row=2, col=1)
    gridfig.add_event_lines(fig, events)
    gridfig._set_title(fig, title or f"Put Hedge against an Energy Diversifier, {symbol}, 2026",
                       f"Same premium budget each time the hedge opens; triangles mark each "
                       f"{DIVERSIFIER} purchase. Deeper strikes are a legend click away. "
                       f"IN-SAMPLE, one window; {gridfig.MARK_CAVEAT}.")
    fig.update_layout(height=820, hovermode="x unified")
    gridfig.apply_bottom_legend(fig, gap=0.08, margin_b=140)
    return gridfig._inline_theme(fig)


def mix_window_stats(energy, weight=MIX_WEIGHT):
    """Return and maximum drawdown for SPY alone, XLE alone and the fixed split, over each of the
    six indicative windows and the 2026 window.

    Added 2026-11-13 because the 2026 window is an oil shock, which is the one kind of fall an
    energy position is most likely to offset. The indicative windows include crashes with other
    causes, so the same split over them shows whether the 2026 result travels.
    """
    spot_full, _iv = sweep.load_full()
    windows = {name: (start, end, kind)
               for name, (start, end, kind) in scoring.INDICATIVE_WINDOWS.items()}
    windows["2026 to date"] = (WINDOW_2026_START, str(spot_full.index[-1].date()), "illustrative")
    xle_full = energy.reindex(spot_full.index).ffill()
    rows = []
    for name, (start, end, kind) in windows.items():
        spot = spot_full.loc[start:end]
        lines = {"SPY only": spot, f"{DIVERSIFIER} only": xle_full.loc[start:end],
                 f"{1 - weight:.0%} SPY / {weight:.0%} {DIVERSIFIER}":
                     fixed_mix_equity(spot, energy, weight)}
        for line, s in lines.items():
            rows.append({"window": name, "kind": kind, "line": line,
                         "return": scoring.window_return(s), "max_dd": scoring.max_drawdown(s)})
    return pd.DataFrame(rows)


def fig_mix_windows(stats, title=""):
    """Two panels of grouped bars, one group per window: maximum drawdown above, return below.

    SPY keeps its blue, XLE the diversifier's violet and the fixed split the aqua it has on the
    2026 figure, so the three read as the same lines across both figures.
    """
    colours = {"SPY only": theme.CATEGORICAL[0], f"{DIVERSIFIER} only": theme.CATEGORICAL[6]}
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08,
                        subplot_titles=("Maximum Drawdown", "Return over the Window"))
    windows = list(dict.fromkeys(stats["window"]))
    for line in dict.fromkeys(stats["line"]):
        sub = stats[stats["line"] == line].set_index("window").loc[windows]
        colour = colours.get(line, theme.CATEGORICAL[2])
        for row, col in ((1, "max_dd"), (2, "return")):
            fig.add_trace(go.Bar(
                x=windows, y=sub[col].to_numpy(), name=line, legendgroup=line,
                showlegend=(row == 1), marker=dict(color=colour),
                hovertemplate="%{x}<br>" + line + (" max drawdown " if row == 1 else " return ")
                              + "%{y:.1%}<extra></extra>"), row=row, col=1)
    fig.update_yaxes(tickformat=".0%")
    fig.update_layout(barmode="group", height=640)
    gridfig._set_title(fig, title or f"SPY, {DIVERSIFIER} and a Fixed "
                                     f"{1 - MIX_WEIGHT:.0%}/{MIX_WEIGHT:.0%} Split, by Window",
                       f"Each split is bought on the window's first day and held. IN-SAMPLE.")
    gridfig.apply_bottom_legend(fig, gap=0.08, margin_b=120)
    return gridfig._inline_theme(fig)


# Factor colours for the attribution figure. Spot keeps the underlying's blue; the other three
# take categorical slots no put line uses now that strikes sit on the orange ramp.
# Every put in this figure is one orange (2026-12-26, user): each strike has its own panel, so its
# colour said nothing, and time decay moves from red to aqua to stand clear of that orange.
FACTOR_STYLE = {
    "spot": ("SPY price", theme.CATEGORICAL[0]),
    "vol_level": ("Implied volatility level", theme.CATEGORICAL[6]),
    "skew_slide": ("Skew slide", theme.CATEGORICAL[4]),
    "time": ("Time decay", theme.CATEGORICAL[2]),
}


def fig_attribution(symbol="SPY", strikes=ILLUSTRATIVE_STRIKES, events=None, title=""):
    """One panel per strike: the January leg's value split into its four drivers, bar by bar.

    Every line is a multiple of the leg's entry price. The four driver lines are Shapley
    contributions (``portutils.strategies.attribution``), so on every bar 1 plus their sum is
    the leg's value multiple, drawn in orange for every strike. The dashed line reprices the same
    spot and vol with the leg's full original time to expiry, which shows what the fall would
    have been worth to a leg that was not about to expire.

    The legend has three rows: the value itself, the four contributions to it, and the dated events.
    """
    legs = {f: first_leg_attribution(symbol, f) for f in strikes}
    fig = make_subplots(rows=len(strikes), cols=1, shared_xaxes=True, vertical_spacing=0.04,
                        subplot_titles=[f"{f:.2f}x put, strike {legs[f].attrs['strike']:.2f}"
                                        for f in strikes])
    for row, f in enumerate(strikes, start=1):
        a = legs[f]
        colour = theme.CATEGORICAL[1]
        for factor, (name, fcol) in FACTOR_STYLE.items():
            fig.add_trace(go.Scatter(
                x=a.index, y=a[factor].to_numpy(), name=name, legendgroup=factor,
                showlegend=(row == 1), line=dict(color=fcol, width=1.4), legend="legend2",
                customdata=(np.column_stack([a["spot_px"], a["spot_px"] / a["spot_px"].iloc[0] - 1])
                            if factor == "spot" else None),
                hovertemplate="%{x|%Y-%m-%d}<br>" + name + " %{y:+.2f}x premium"
                # The sign follows where SPY stands against its price at purchase, so say where.
                + ("<br>" + symbol + " at %{customdata[0]:.2f}, %{customdata[1]:+.1%} since purchase"
                   if factor == "spot" else "") + "<extra></extra>"),
                row=row, col=1)
        fig.add_trace(go.Scatter(
            x=a.index, y=a["multiple"].to_numpy(), name="Overall put value / premium paid", legendgroup="mult",
            showlegend=(row == 1), line=dict(color=colour, width=2.6),
            customdata=a[["bars_left", "base_iv", "strike_iv"]].to_numpy(),
            hovertemplate=("%{x|%Y-%m-%d}<br>put worth %{y:.2f}x its premium<br>%{customdata[0]} "
                           "trading days left<br>implied volatility %{customdata[1]:.1%} at the "
                           "money, %{customdata[2]:.1%} at this strike"
                           "<extra>" + f"{f:.2f}x" + "</extra>")), row=row, col=1)
        fig.add_trace(go.Scatter(
            x=a.index, y=a["multiple_full_tenor"].to_numpy(),
            name="Overall value had the full tenor been left", legendgroup="full",
            showlegend=(row == 1), line=dict(color=colour, width=1.6, dash="dash"),
            hovertemplate=("%{x|%Y-%m-%d}<br>with full tenor %{y:.2f}x premium"
                           "<extra>" + f"{f:.2f}x" + "</extra>")), row=row, col=1)
        fig.add_hline(y=0.0, row=row, col=1, line=dict(color=theme.GRID, width=1))
        fig.update_yaxes(title_text="x premium", row=row, col=1)
    gridfig.add_event_lines(fig, events, panel_px=215)
    # The events follow on a legend row of their own, lines and markers together.
    for item in (*fig.data, *fig.layout.shapes):
        if str(item.legendgroup or "").startswith("event: "):
            item.legend = "legend3"
    first = next(iter(legs.values()))
    gridfig._set_title(
        fig, title or f"What Moved the Value of the January Put, {symbol}, 2026",
        f"Each leg opened {first.attrs['opened']:%d %b} and expired {first.attrs['expiry']:%d %b}. "
        f"Thick line: overall put value / premium paid = 1 + the four contributions. IN-SAMPLE, model marks.")
    fig.update_layout(height=260 * len(strikes) + 200, hovermode="closest")
    gridfig.apply_bottom_legend(fig, gap=0.06, margin_b=170)
    # One legend per row, each headed by what it lists. The page script moves the lower rows down
    # where a narrow screen wraps the ones above them.
    below = dict(orientation="h", x=0.0, xanchor="left", yanchor="top")
    fig.update_layout(legend2=dict(**below, y=-0.092, title=dict(text="Contribution from:  ", side="left")),
                      legend3=dict(**below, y=-0.124, title=dict(text="Events:  ", side="left")))
    return gridfig._inline_theme(fig)


# ============================================================================
# THE CROSS-HEDGE — one SPY book, puts on SPY, QQQ or SMH (13-04, 2026-12-06)
# ============================================================================

def replay_on_book(res, symbol, book, scale):
    """One put programme's trades, replayed as the hedge of ``book`` instead of its own underlying.

    The simulator holds what it hedges, so the QQQ run's equity is a QQQ portfolio, and since 13-08
    it also buys and sells QQQ as puts are paid for and sold. Here each option trade is resized to
    the book's own value on the day, and the money goes into or out of the BOOK. Returns the book's
    daily value and the premium spent, in the book's price units. Replaying SPY's own programme at a
    scale of 1 gives that run's equity back, which ``cross_hedge_lines`` checks.
    """
    series, blot, spot = res["series"], res["blotter"], res["spot"]
    held = positions(blot, symbol, index=spot.index)
    own_cash = cost_basis(series, blot, symbol)["cash"]
    # What one put is worth each day, read from the run's own accounts.
    mark = ((series["equity"].astype(float) - held["units"] * spot - own_cash)
            / held["contracts"].where(held["contracts"] > 0)).fillna(0.0)
    fills = blot[blot["symbol"].apply(scoring.is_option_symbol, underlying=symbol)]
    by_day = dict(list(fills.assign(ts=pd.to_datetime(fills["ts"])).groupby("ts")))
    units, puts, cash, spent, out = 1.0, {}, 0.0, 0.0, []
    for ts in spot.index:
        if ts in by_day:
            before = held["units"].at[ts] - held["units_traded"].at[ts]
            # Units of the hedged underlying that the book's holding is worth today.
            size = scale * units * book.at[ts] / spot.at[ts]
            for f in by_day[ts].itertuples():
                if f.side > 0:
                    qty = f.qty / before * size
                    puts[f.symbol] = puts.get(f.symbol, 0.0) + qty
                    spent += qty * f.price
                else:
                    # The rule always sells the whole holding of a put.
                    qty = puts.pop(f.symbol)
                cash -= f.side * qty * f.price
            # A shortfall sells the book, and a surplus buys it: no cash is left either way.
            units, cash = units + cash / book.at[ts], 0.0
        out.append(units * book.at[ts] + sum(puts.values()) * mark.at[ts])
    return pd.Series(out, index=spot.index), spent


def cross_hedge_lines(trigger=sweep.LADDER_MONETISE_DRAWDOWN, strike=CROSS_STRIKE):
    # ============================================================================
    # THE SPY BOOK UNDER EACH HEDGE UNDERLYING, AT AN EQUAL PREMIUM BUDGET.
    # Called by the figure and the page values, so both read the same numbers.
    #
    # The simulator holds the underlying it hedges, so a QQQ-put run is a QQQ book. Its option trades
    # are therefore replayed on the SPY book (replay_on_book), which pays for every put by selling
    # SPY and buys SPY with every surplus. Until 13-08 this was the run's equity less the QQQ it held,
    # which only works while the holding never changes.
    #
    # EQUAL BUDGET. Each programme is sized to its own underlying's put price, so over 2026 at
    # 0.90x SPY's spends 8.8% of starting value on premium, QQQ's 4.4% and SMH's 63.1% (measured
    # 2026-12-06, before the 75% size). Compared raw, the SMH line would mostly show seven times the
    # spending. Each programme is therefore scaled so that its TOTAL premium over the window equals
    # the SPY programme's: a fixed hedge budget spent on different puts, which is the question asked.
    # Returns {underlying: dict(res, equity, scale, spend_pct)} in SPY price units.
    # ============================================================================
    book = window_2026(CROSS_BOOK)[0]
    out = {}
    ref_spend = None
    # The book's own programme comes first: it is the reference, so its scale is exactly 1.
    for sym in UNDERLYINGS_2026:
        res = _run_2026(sym, strike, trigger)
        prices = book.reindex(res["spot"].index).ffill()
        scale = 1.0
        equity, spent = replay_on_book(res, sym, prices, scale)
        if sym == CROSS_BOOK:
            ref_spend = spent
            if not np.allclose(equity, res["series"]["equity"].astype(float), rtol=1e-6):
                raise ValueError("the replayed SPY programme differs from its own run")
        # The scale changes how much of the book is left to hedge, so it is found by repetition.
        while abs(spent / ref_spend - 1) > 1e-6:
            scale *= ref_spend / spent
            equity, spent = replay_on_book(res, sym, prices, scale)
        out[sym] = dict(res=res, spend_pct=spent / float(book.iloc[0]), spot=res["spot"],
                        scale=scale, equity=equity)
    return book, out


def fig_cross_hedge(trigger=sweep.LADDER_MONETISE_DRAWDOWN, events=None, title=""):
    """Three stacked panels: the SPY book under each hedge, each hedge's put value against its
    premium, and each underlying's implied vol, with monetisations marked on the first panel."""
    book, lines = cross_hedge_lines(trigger)
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, row_heights=[0.5, 0.25, 0.25],
                        vertical_spacing=0.05,
                        subplot_titles=("SPY Book, Rebased to the First Bar",
                                        "Put Value as a Multiple of Premium Paid",
                                        "Implied Volatility of Each Underlying"))
    # Panel 1: the unhedged book first, in muted ink, so the three hedged lines read against it.
    eq0 = gridfig._rebase(book)
    fig.add_trace(go.Scatter(x=eq0.index, y=eq0.to_numpy(), name="SPY only",
                             line=dict(color=theme.MUTED, width=1.6, dash="dot"),
                             hovertemplate="%{x|%Y-%m-%d}<br>SPY only %{y:.3f}<extra></extra>"),
                  row=1, col=1)
    for sym, d in lines.items():
        colour = CROSS_COLOURS[sym]
        name = f"SPY + {sym} {CROSS_STRIKE:.2f}× puts"
        eq = gridfig._rebase(d["equity"])
        fig.add_trace(go.Scatter(x=eq.index, y=eq.to_numpy(), name=name, legendgroup=sym,
                                 line=dict(color=colour, width=1.8),
                                 hovertemplate="%{x|%Y-%m-%d}<br>" + name +
                                 " %{y:.3f}<extra></extra>"), row=1, col=1)
        # No monetisation markers on this figure (user request, 2026-12-06): with three hedges
        # they crowded the lines. The sale dates and multiples are in the table above it, and the
        # second panel shows where each put's value peaked before it was sold.
        # Panel 2: the live leg's value over its premium, the rise the trigger sells into.
        mult = pd.to_numeric(d["res"]["series"]["multiple"], errors="coerce")
        fig.add_trace(go.Scatter(x=mult.index, y=mult.to_numpy(), name=name, legendgroup=sym,
                                 showlegend=False, line=dict(color=colour, width=1.4),
                                 hovertemplate="%{x|%Y-%m-%d}<br>" + sym +
                                 " put %{y:.2f}× premium<extra></extra>"), row=2, col=1)
        # Panel 3: the underlying's real ATM implied vol, the base the pricer builds on.
        iv = window_2026(sym)[1]
        fig.add_trace(go.Scatter(x=iv.index, y=iv.to_numpy(), name=name, legendgroup=sym,
                                 showlegend=False, line=dict(color=colour, width=1.4),
                                 hovertemplate="%{x|%Y-%m-%d}<br>" + sym +
                                 " implied vol %{y:.3f}<extra></extra>"), row=3, col=1)
    # 1.0x on panel 2: above it the hedge is worth more than it cost.
    fig.add_hline(y=1.0, line=dict(color=theme.MUTED, width=1, dash="dot"), row=2, col=1)
    if events is not None:
        gridfig.add_event_lines(fig, events)
    fig.update_yaxes(title_text="Rebased", row=1, col=1)
    fig.update_yaxes(title_text="× Premium", row=2, col=1)
    fig.update_yaxes(title_text="Implied Vol", row=3, col=1)
    fig.update_layout(title=title, height=900, hovermode="x unified")
    theme.apply_export_theme(fig)
    return fig


# ============================================================================
# FIGURES FOR THE PUBLISHED PAGE
# ============================================================================

# Heading phrase -> figure stem(s), merged into option_grid_sweep.FIGURE_AT. Each phrase must be
# unique to one h2 of the write-up, or the build fails (build_report._split_sections).
FIGURE_AT = {
    # The restarted grid behind the main report's surface (2026-12-22), and since 2026-12-26 the only
    # grid of strikes and triggers on the page: the twenty random windows are gone (user).
    "median score of every strike and trigger": "ext_fresh_median",
    # The same grid for each type of window, one below the other on one colour scale (2026-12-26).
    "fitted optimum differs between types of window": [
        "ext_fresh_all", "ext_fresh_drawdown", "ext_fresh_mixed", "ext_fresh_calm"],
    # Not "Iran war": since 2026-11-14 that phrase is also in the parent section's heading.
    # Heading phrase updated 2026-12-06 with the section's rewrite for the AI sell-off (13-04);
    # SMH added as the third figure of each 2026 set.
    # 2026-12-06 (user): SPY's four strikes, then the cross-hedge comparison, then QQQ and SMH
    # at the 0.90x strike alone, so the section opens on fewer lines.
    # 2026-12-22 (user): the strike, the comparison across underlyings and each underlying have a
    # heading each, so the main report can link to the one it means.
    "Altering the strike of the SPY hedge": "y2026_spy",
    "Summary comparison": "y2026_cross",
    # SPY's own 0.90x chart is gone since 2026-12-26 (user): it repeated the four-strike chart above.
    "QQQ hedged with QQQ puts": "y2026_qqq",
    "SMH hedged with SMH puts": "y2026_smh",
    "energy diversifier funded by": ["y2026_energy_spy", "y2026_energy_qqq", "y2026_energy_smh"],
    "fixed allocation to energy": ["energy_mix_windows"],
    "decayed by the March trough": ["y2026_attribution"],
    # Not "8% trigger": the random-window heading also carries that phrase, which inserted these
    # two figures a second time with duplicate ids and left two empty boxes (fixed 2026-11-14).
    "would have monetised the SPY hedge": ["y2026_trigger_spy", "y2026_trigger_qqq",
                                           "y2026_trigger_smh"],
}


def _median_contour_args(scores):
    # (fit, design points, optimum, bounds) in the order fig_pooled_contour takes them.
    fit, opt, bounds, med = fit_median_surface(scores)
    return fit, med, opt, bounds


def build_extension_figures(trigger=sweep.LADDER_MONETISE_DRAWDOWN):
    """Every figure this plan adds to the page, from persisted runs plus six short fresh ones."""
    figs = {}
    # Deferred: that module imports this one. It owns the restarted grid because it owns the choice.
    from pipelines.put_hedging_report import fresh_grid, median_surface
    fresh = fresh_grid()
    figs["ext_fresh_median"] = gridfig.fig_grid_heatmap(
        fresh, trial_count=int(fresh["config"].nunique()), aggfunc="median", calibrate=True,
        note="Colours run from the lowest median to the highest.",
        title=f"Median Relative Score of {fresh['window'].nunique()} One-Year Hedges, by Strike and Trigger")
    # THE MAIN REPORT'S SURFACE, SPLIT BY TYPE OF WINDOW (2026-12-26, user). One scale serves all
    # four, so a colour means the same score on each. It runs from the lowest median tested in any of
    # them to the highest, so that the full range of colour is used, and a dashed line marks SPY's
    # score. The tested medians are printed on
    # top, because the smooth surface alone suggested a best trigger that no single cell supports.
    split = {"all": fresh, **{k: fresh[fresh["kind"] == k] for k in
                              (scoring.DRAWDOWN, scoring.MIXED, scoring.CALM)}}
    tested = [part[~part["blind_roll"]].groupby(["floor", "monetise_drawdown"])["score"].median()
              for part in split.values()]
    span = (np.floor(min(m.min() for m in tested) * 50) / 50, np.ceil(max(m.max() for m in tested) * 50) / 50)
    for kind, part in split.items():
        fit, med, opt, bounds = median_surface(part)
        name = "All" if kind == "all" else kind.capitalize()
        figs[f"ext_fresh_{kind}"] = gridfig.fig_pooled_contour(
            fit, med, opt, bounds,
            trial_count=int(fresh["config"].nunique()), limits=span, values=True,
            colourbar_title="Fitted<br>median score",
            title=f"Median Score by Strike and Trigger, {name} Windows ({part['window'].nunique()})",
            subtitle="One-year hedges, each started afresh. One colour scale for all four charts, "
                     "from their lowest median to their highest. Dashed line = SPY's score of 1.0.")
    energy = load_energy()
    events = load_events()
    budget_label = sweep.config_label(sweep.BUDGET_MONEYNESS, trigger)
    for symbol in UNDERLYINGS_2026:
        key = symbol.lower()
        runs = illustrative_runs(symbol, trigger)
        spot = next(iter(runs.values()))["spot"]
        # SPY keeps its four strikes; QQQ and SMH show the cross-hedge strike alone (2026-12-06),
        # since the strike question is already answered on SPY's figure above them.
        stack_runs = runs if symbol == CROSS_BOOK else illustrative_runs(
            symbol, trigger, strikes=(CROSS_STRIKE,))
        strikes_txt = ("Four Strikes" if symbol == CROSS_BOOK else
                       f"the {CROSS_STRIKE:.2f}x Strike")
        figs[f"y2026_{key}"] = gridfig.fig_moneyness_stack(
            stack_runs, spot, reentry_iv=reentry_level(symbol), underlying=symbol,
            events=events, positions=True,
            title=(f"{symbol}, 2026 to Date: Monetise at the {trigger:.0%} Trigger, {strikes_txt} "
                   f"Sized to {sweep.HEDGE_SIZE:.0%} of the {sweep.BUDGET_MONEYNESS:.2f}x Premium"))
        # The 8% against the 10% trigger on the two nearest strikes. Same strike, same colour;
        # the shallower trigger is dashed (option_grid_figures.moneyness_styles).
        pair = {}
        for f in TRIGGER_STRIKES:
            for trig in sorted(TRIGGERS_2026, reverse=True):
                pair[sweep.config_label(f, trig)] = _run_2026(symbol, f, trig)
        figs[f"y2026_trigger_{key}"] = gridfig.fig_moneyness_stack(
            pair, spot, reentry_iv=reentry_level(symbol), underlying=symbol, events=events,
            positions=True,
            title=(f"{symbol}, 2026 to Date: an {min(TRIGGERS_2026):.0%} against a "
                   f"{max(TRIGGERS_2026):.0%} Drawdown Trigger"))
        spend = premium_spend(runs[budget_label], symbol)
        div = diversifier_equity(spot, energy, spend)
        figs[f"y2026_energy_{key}"] = fig_diversifier(
            symbol, spot, energy, runs, div, budget_label,
            blotter=diversifier_blotter(spot, energy, spend, symbol),
            mix_equity=fixed_mix_equity(spot, energy), events=events)
    figs["y2026_cross"] = fig_cross_hedge(
        trigger, events=events,
        title=(f"SPY Hedged with {CROSS_STRIKE:.2f}x Puts on SPY, QQQ or SMH, 2026 to Date, "
               f"at an Equal Premium Budget"))
    figs["y2026_attribution"] = fig_attribution("SPY", events=events)
    figs["energy_mix_windows"] = fig_mix_windows(mix_window_stats(energy))
    return figs


# ============================================================================
# GENERATED VALUES FOR THE WRITE-UP (2026-11-13)
# Every number and table the 2026 sections quote, computed from the same cached runs the figures
# draw. build_report substitutes them for {{name}} tokens in the Markdown and raises on any token
# left unresolved, so the commentary cannot fall behind the results it describes.
# ============================================================================

def _pct(x, signed=False, places=1):
    # Percent with a typographic minus, the form the write-up's tables already use.
    s = f"{x:+.{places}%}" if signed else f"{x:.{places}%}"
    return s.replace("-", "−")


def _day(ts):
    # "27 March": the write-up's date style, no year (every date here is 2026).
    ts = pd.Timestamp(ts)
    return f"{ts.day} {ts:%B}"


def _sgn(x, places=1):
    # A signed number with a typographic minus, for the attribution's contributions.
    return f"{x:+.{places}f}".replace("-", "−")


def _mult(x):
    return f"{x:.2f}"


def _md_table(header, rows):
    # A Markdown table from a header list and row lists, for a {{token}} that stands for a table.
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def _peak_trough(series):
    # The deepest fall from a running peak: (peak date, trough date, fall, recovery date or None).
    s = pd.Series(series).astype(float)
    trough = (s / s.cummax()).idxmin()
    peak = s.loc[:trough].idxmax()
    after = s.loc[trough:]
    recovered = after[after >= s.loc[peak]]
    return peak, trough, float(s.loc[trough] / s.loc[peak] - 1.0), (
        recovered.index[0] if len(recovered) else None)


def page_values(trigger=sweep.LADDER_MONETISE_DRAWDOWN):
    """``{token: text}`` for every ``{{token}}`` in the write-up's 2026 sections."""
    v = {}
    energy = load_energy()
    budget_label = sweep.config_label(sweep.BUDGET_MONEYNESS, trigger)
    v["trigger"] = f"{trigger:.0%}"

    # ---- the window and the fall ----
    # Per EPISODE (EPISODES_2026): the unprefixed tokens ({{spy_fall}}, {{spy_trough}}, ...) are the
    # Iran-war episode, exactly as first published; {{spy_ai_fall}} etc. are the AI sell-off, and
    # {{spy_year_fall}} the deepest fall over the whole window. Recovery is looked for to the end
    # of the WHOLE window, since a recovery can come after an episode's own end date.
    spot_by = {}
    for symbol in UNDERLYINGS_2026:
        spot, _iv = window_2026(symbol)
        spot_by[symbol] = spot
        k = symbol.lower()
        for ep, (start, end) in EPISODES_2026.items():
            seg = spot.loc[start:end]
            peak, trough, fall, _rec = _peak_trough(seg)
            after = spot.loc[trough:]
            rec = after[after >= spot.loc[peak]]
            pre = k if ep == "iran" else f"{k}_{ep}"
            v[f"{pre}_peak"], v[f"{pre}_trough"], v[f"{pre}_fall"] = (
                _day(peak), _day(trough), _pct(-fall))
            v[f"{pre}_recovered"] = (_day(rec.index[0]) if len(rec) else
                                     "the end of the window")
        _p, _t, year_fall, _r = _peak_trough(spot)
        v[f"{k}_year_fall"] = _pct(-year_fall)
    v["window_end"] = _day(spot_by["SPY"].index[-1])

    # ---- the four-strike results table at the illustration trigger ----
    # The last column drops the two anomalous IV bars before measuring the drawdown, since both
    # are the hedged equity's running peak and would otherwise set the depth of every fall after.
    # Per underlying since 2026-12-06: each drops only its OWN anomalous bars
    # (IV_ANOMALY_DAYS_BY_SYMBOL), so QQQ's 30 November print no longer touches SPY's column.
    def _dd_excl(s, symbol):
        s = pd.Series(s).astype(float)
        days = pd.DatetimeIndex(IV_ANOMALY_DAYS_BY_SYMBOL.get(symbol, ()))
        return scoring.max_drawdown(s.drop(days, errors="ignore"))
    rows = []
    for symbol in UNDERLYINGS_2026:
        spot = spot_by[symbol]
        rows.append([symbol, "unhedged", _pct(scoring.window_return(spot), True),
                     _pct(scoring.max_drawdown(spot)), _pct(_dd_excl(spot, symbol))])
        for lab, res in illustrative_runs(symbol, trigger).items():
            eq = res["series"]["equity"]
            rows.append([symbol, f"{res['params']['floor']:.2f}×",
                         _pct(scoring.window_return(eq), True), _pct(scoring.max_drawdown(eq)),
                         _pct(_dd_excl(eq, symbol))])
            # Every underlying gets its tokens now (was SPY only), so the prose can quote any.
            key = f"{symbol.lower()}_{int(round(res['params']['floor'] * 100)):03d}"
            v[f"{key}_ret"] = _pct(scoring.window_return(eq), True)
            v[f"{key}_dd_all"] = _pct(scoring.max_drawdown(eq))
            v[f"{key}_dd_excl"] = _pct(_dd_excl(eq, symbol))
    v["y2026_table"] = _md_table(["underlying", "strategy", "return", "max drawdown",
                                  "max drawdown, excluding anomalous IV days"], rows)

    # ---- the cross-hedge comparison (2026-12-06) ----
    book, cross = cross_hedge_lines(trigger)
    rows = [["SPY only", "", _pct(scoring.window_return(book), True),
             _pct(scoring.max_drawdown(book)), ""]]
    for sym, d in cross.items():
        mons = monetisations(d["res"], sym)
        k = f"cross_{sym.lower()}"
        v[f"{k}_ret"] = _pct(scoring.window_return(d["equity"]), True)
        v[f"{k}_dd"] = _pct(scoring.max_drawdown(d["equity"]))
        v[f"{k}_scale"] = f"{d['scale']:.2f}"
        v[f"{k}_n_mon"] = str(len(mons))
        v[f"{k}_peak_mult"] = _mult(float(pd.to_numeric(d["res"]["series"]["multiple"],
                                                        errors="coerce").max()))
        rows.append([f"SPY + {sym} {CROSS_STRIKE:.2f}× puts", f"{d['scale']:.2f}",
                     v[f"{k}_ret"], v[f"{k}_dd"],
                     ", ".join(f"{_day(t)} at {_mult(m)}×" for t, m in mons) or "not monetised"])
    v["cross_table"] = _md_table(["portfolio", "budget scale", "return", "max drawdown",
                                  "monetised"], rows)

    # ---- premium spent, and each strike's monetisations, by underlying ----
    for symbol in UNDERLYINGS_2026:
        k = symbol.lower()
        runs = illustrative_runs(symbol, trigger)
        spend = premium_spend(runs[budget_label], symbol)
        v[f"{k}_premium_pct"] = _pct(float(spend.sum() / spot_by[symbol].iloc[0]))
        for f in ILLUSTRATIVE_STRIKES:
            mons = monetisations(runs[sweep.config_label(f, trigger)], symbol)
            key = f"{k}_{int(round(f * 100)):03d}"
            v[f"{key}_mon"] = ("was not monetised" if not mons else
                               "was monetised on " + " and ".join(
                                   f"{_day(d)} at {_mult(m)} times its premium" for d, m in mons))

    # ---- attribution of the January SPY leg at the SPY trough ----
    rows = []
    # The Iran-war trough (EPISODES_2026["iran"]), not the window's deepest point: the January leg
    # this table decomposes expired long before the AI sell-off.
    trough = pd.Timestamp(_peak_trough(spot_by["SPY"].loc[slice(*EPISODES_2026["iran"])])[1])
    for f in ILLUSTRATIVE_STRIKES:
        a = first_leg_attribution("SPY", f, trigger)
        at = a.loc[:trough].iloc[-1]
        rows.append([f"{f:.2f}×", f"{at['multiple']:.2f}", _sgn(at['spot'], 2),
                     _sgn(at['vol_level'], 2), _sgn(at['skew_slide'], 2), _sgn(at['time'], 2),
                     f"{at['multiple_full_tenor']:.2f}"])
        if f == ILLUSTRATIVE_STRIKES[0]:
            v["att_opened"], v["att_expiry"] = _day(a.attrs["opened"]), _day(a.attrs["expiry"])
            v["att_bars_left"] = str(int(at["bars_left"]))
            v["att_iv_open"] = f"{a['base_iv'].iloc[0]:.2f}"
            px = a["spot_px"]
            v["att_open_px"], v["att_feb_px"] = f"{px.iloc[0]:.2f}", f"{px['2026-02-09']:.2f}"
            v["att_trough_px"] = f"{px[trough]:.2f}"
            v["att_above"] = f"{int((px.iloc[1:] > px.iloc[0]).sum())} of the {len(px) - 1}"
            v["att_iv_trough"] = f"{at['base_iv']:.2f}"
        v[f"att_{int(round(f * 100)):03d}_mult"] = f"{at['multiple']:.2f}"
        v[f"att_{int(round(f * 100)):03d}_feb"] = f"{-a.loc['2026-02-09', 'spot']:.1f}"
        v[f"att_{int(round(f * 100)):03d}_full"] = f"{at['multiple_full_tenor']:.1f}"
        v[f"att_{int(round(f * 100)):03d}_spot"] = _sgn(at['spot'], 1)
        v[f"att_{int(round(f * 100)):03d}_vol"] = _sgn(at['vol_level'], 1)
        v[f"att_{int(round(f * 100)):03d}_skew"] = _sgn(at['skew_slide'], 1)
        v[f"att_{int(round(f * 100)):03d}_time"] = _sgn(at['time'], 1)
    v["attribution_table"] = _md_table(
        ["strike", "value, × premium", "spot", "vol level", "skew slide", "time",
         "value with full tenor"], rows)

    # ---- the 8% against the 10% trigger ----
    rows = []
    for symbol in UNDERLYINGS_2026:
        k = symbol.lower()
        for f in TRIGGER_STRIKES:
            for trig in sorted(TRIGGERS_2026):
                res = _run_2026(symbol, f, trig)
                eq = res["series"]["equity"]
                mons = monetisations(res, symbol)
                fired = ("not fired" if not mons else
                         ", ".join(f"{_day(d)} at {_mult(m)}×" for d, m in mons))
                rows.append([symbol, f"{f:.2f}×", f"{trig:.0%}",
                             _pct(scoring.window_return(eq), True),
                             _pct(scoring.max_drawdown(eq)), fired])
                key = f"{k}_{int(round(f * 100)):03d}_t{int(round(trig * 100)):02d}"
                v[f"{key}_ret"] = _pct(scoring.window_return(eq), True)
                v[f"{key}_dd"] = _pct(scoring.max_drawdown(eq))
                v[f"{key}_fired"] = fired
    v["trigger_table"] = _md_table(["underlying", "strike", "trigger", "return",
                                    "max drawdown", "monetised"], rows)
    # How often the shallower trigger outscored the deeper one over the one-year windows, per
    # (window, strike) cell. Deferred import, as that module imports this one.
    from pipelines.put_hedging_report import fresh_grid
    lo, hi = sorted(TRIGGERS_2026)
    sc = fresh_grid().pivot_table(index=["window", "floor"], columns="monetise_drawdown", values="score")
    ahead = (sc[lo] - sc[hi]).round(9)
    v["t_cells"], v["t_same"] = f"{len(ahead):,}", f"{int((ahead == 0).sum()):,}"
    v["t_lo"], v["t_hi"] = f"{int((ahead > 0).sum()):,}", f"{int((ahead < 0).sum()):,}"

    # ---- the energy diversifier ----
    rows, brows = [], []
    for symbol in UNDERLYINGS_2026:
        k = symbol.lower()
        runs = illustrative_runs(symbol, trigger)
        spot = spot_by[symbol]
        spend = premium_spend(runs[budget_label], symbol)
        div = diversifier_equity(spot, energy, spend)
        mix = fixed_mix_equity(spot, energy)
        put = runs[budget_label]["series"]["equity"]
        for name, s in (("unhedged", spot), (f"{sweep.BUDGET_MONEYNESS:.2f}× put hedge", put),
                        ("energy diversifier", div),
                        (f"{1 - MIX_WEIGHT:.0%} {symbol} / {MIX_WEIGHT:.0%} {DIVERSIFIER}, fixed",
                         mix)):
            rows.append([symbol, name, _pct(scoring.window_return(s), True),
                         _pct(scoring.max_drawdown(s))])
        v[f"{k}_div_ret"] = _pct(scoring.window_return(div), True)
        v[f"{k}_div_dd"] = _pct(scoring.max_drawdown(div))
        v[f"{k}_mix_ret"] = _pct(scoring.window_return(mix), True)
        v[f"{k}_mix_dd"] = _pct(scoring.max_drawdown(mix))
        v[f"{k}_ret"] = _pct(scoring.window_return(spot), True)
        v[f"{k}_dd"] = _pct(scoring.max_drawdown(spot))
        b = diversifier_blotter(spot, energy, spend, symbol)
        for _, r in b.iterrows():
            brows.append([symbol, _day(r["date"]), _pct(r["premium_pct_of_spot"], places=2),
                          f"{r['xle_units_bought']:.3f}", _pct(r["xle_weight_after"])])
        if symbol == "SPY":
            at_trough = b[pd.to_datetime(b["date"]) <= trough]
            v["xle_weight_at_trough"] = _pct(at_trough["xle_weight_after"].iloc[-1]
                                             if len(at_trough) else 0.0)
            v["xle_weight_max"] = _pct(b["xle_weight_after"].max())
            v["premium_pct_lo"] = _pct(b["premium_pct_of_spot"].min())
            v["premium_pct_hi"] = _pct(b["premium_pct_of_spot"].max())
    v["energy_table"] = _md_table(["underlying", "strategy", "return", "max drawdown"], rows)
    v["blotter_table"] = _md_table(["underlying", "date", "premium, % of index",
                                    "XLE units bought", "XLE weight after"], brows)
    xle = energy.reindex(spot_by["SPY"].index).ffill()
    spy_peak = pd.Timestamp(_peak_trough(spot_by["SPY"].loc[slice(*EPISODES_2026["iran"])])[0])
    v["xle_to_trough"] = _pct(float(xle.loc[trough] / xle.iloc[0] - 1.0))
    v["xle_peak_to_trough"] = _pct(float(xle.loc[trough] / xle.loc[spy_peak] - 1.0), True)
    v["xle_window"] = _pct(scoring.window_return(xle))
    v["mix_weight"] = f"{MIX_WEIGHT:.0%}"
    v["mix_core"] = f"{1 - MIX_WEIGHT:.0%}"

    # ---- the fixed split across the indicative windows ----
    mix = mix_window_stats(energy)
    mrows = []
    for window, grp in mix.groupby("window", sort=False):
        g = grp.set_index("line")
        spy_l, xle_l = "SPY only", f"{DIVERSIFIER} only"
        mix_l = [x for x in g.index if x not in (spy_l, xle_l)][0]
        mrows.append([window, _pct(g.loc[xle_l, "return"], True),
                      _pct(g.loc[spy_l, "return"], True), _pct(g.loc[mix_l, "return"], True),
                      _pct(g.loc[spy_l, "max_dd"]), _pct(g.loc[mix_l, "max_dd"])])
    v["mix_windows_table"] = _md_table(
        ["window", "XLE return", "SPY return", "split return", "SPY max drawdown",
         "split max drawdown"], mrows)
    return v


def window_stats(trigger=sweep.LADDER_MONETISE_DRAWDOWN):
    """Return and maximum drawdown for every line on the 2026 figures, for the write-up."""
    energy = load_energy()
    budget_label = sweep.config_label(sweep.BUDGET_MONEYNESS, trigger)
    rows = []
    for symbol in UNDERLYINGS_2026:
        runs = illustrative_runs(symbol, trigger)
        spot = next(iter(runs.values()))["spot"]
        lines = {f"{symbol} only": spot}
        lines.update({lab: r["series"]["equity"] for lab, r in runs.items()})
        spend = premium_spend(runs[budget_label], symbol)
        lines[f"{symbol} + {DIVERSIFIER}"] = diversifier_equity(spot, energy, spend)
        lines[f"{1 - MIX_WEIGHT:.0%}/{MIX_WEIGHT:.0%} fixed"] = fixed_mix_equity(spot, energy)
        for name, s in lines.items():
            rows.append({"underlying": symbol, "line": name,
                         "return": scoring.window_return(s), "max_dd": scoring.max_drawdown(s),
                         "trough": pd.Series(s).div(pd.Series(s).cummax()).idxmin().date()})
        rows.append({"underlying": symbol, "line": "premium spent / start",
                     "return": float(spend.sum() / spot.iloc[0]), "max_dd": np.nan,
                     "trough": None})
    xle = energy.loc[WINDOW_2026_START:]
    rows.append({"underlying": DIVERSIFIER, "line": f"{DIVERSIFIER} only",
                 "return": scoring.window_return(xle), "max_dd": scoring.max_drawdown(xle),
                 "trough": None})
    return pd.DataFrame(rows)


# ============================================================================
# MAIN
# ============================================================================

def main():
    print("=" * 78)
    print("13-02.2 — deeper strikes, random windows, the 2026 window.  IN-SAMPLE.")
    print("=" * 78)
    load_energy()
    sweep_new_strikes(persist=True)
    results = load_extended()
    spot = sweep.load_full()[0].loc[:sweep.LAST_SCORED]
    windows, scores = score_random(results, spot)
    EXT_DIR.mkdir(parents=True, exist_ok=True)
    scores.to_csv(EXT_DIR / "scores_random.csv", index=False)
    pd.DataFrame([{"window": k, "start": s, "end": e, "kind": kd}
                  for k, (s, e, kd) in windows.items()]).to_csv(EXT_DIR / "random_windows.csv",
                                                                index=False)

    # The read-outs the write-up quotes, printed and persisted.
    kinds = pd.Series([k for _, _, k in windows.values()]).value_counts().to_dict()
    eff = scoring.effective_window_count(windows)
    fit, opt, bounds, points, layers = fit_random(scores)
    armed = scores[~scores["blind_roll"]].dropna(subset=["score"])
    mean_grid = armed.groupby(["floor", "monetise_drawdown"])["score"].mean()
    best = mean_grid.idxmax()
    at10 = armed[np.isclose(armed["monetise_drawdown"], sweep.LADDER_MONETISE_DRAWDOWN)]
    by_strike = at10.groupby(["floor", "kind"])["score"].mean().unstack()
    summary = {
        "n_windows": len(windows), "effective_non_overlapping": eff, "kinds": kinds,
        "trials": int(scores["config"].nunique()),
        "pooled_demeaned_optimum": {"floor": float(opt.point[0]), "dd": float(opt.point[1])},
        "raw_mean_argmax": {"floor": float(best[0]), "dd": float(best[1]),
                            "score": float(mean_grid.max())},
        "pspline_r2": float(list(layers.values())[2]["fit"].r2),
        "surface_r2": float(fit.r2),
    }
    (EXT_DIR / "summary.json").write_text(json.dumps(summary, indent=1, default=str))
    print(json.dumps(summary, indent=1, default=str))
    print("\nwindows:")
    for k, (s, e, kd) in windows.items():
        print(f"  {k:28s} {s} -> {e}  {kd}")
    print("\nmean score at the 10% trigger, by strike and window kind:")
    print(by_strike.round(3).to_string())
    stats = window_stats()
    stats.to_csv(EXT_DIR / "window_2026.csv", index=False)
    print("\n2026 window:")
    print(stats.round(4).to_string(index=False))
    write_diversifier_tables()
    return scores, summary, stats


def write_diversifier_tables(trigger=sweep.LADDER_MONETISE_DRAWDOWN):
    """Persist the XLE blotter for both underlyings and the fixed-split table across windows, the
    numbers the write-up's diversifier sections quote. Cheap (two short runs and some slicing), so
    callable on its own without re-running the sweep."""
    energy = load_energy()
    budget_label = sweep.config_label(sweep.BUDGET_MONEYNESS, trigger)
    blotters = []
    for symbol in UNDERLYINGS_2026:
        runs = illustrative_runs(symbol, trigger)
        spot = runs[budget_label]["spot"]
        blotters.append(diversifier_blotter(spot, energy,
                                            premium_spend(runs[budget_label], symbol), symbol))
    blotter = pd.concat(blotters, ignore_index=True)
    mix = mix_window_stats(energy)
    EXT_DIR.mkdir(parents=True, exist_ok=True)
    blotter.to_csv(EXT_DIR / "diversifier_blotter_2026.csv", index=False)
    mix.to_csv(EXT_DIR / "energy_mix_windows.csv", index=False)
    print("\ndiversifier blotter:")
    print(blotter.round(4).to_string(index=False))
    print("\nfixed split by window:")
    print(mix.round(4).to_string(index=False))
    return blotter, mix


if __name__ == "__main__":
    main()
